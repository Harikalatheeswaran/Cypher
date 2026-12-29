"""Runs one encryption or decryption in the background and reports how far it is.

Safety rules, all enforced here:

* The source is only ever opened for reading.
* Results get a new name. ``publish`` fails instead of replacing something that already exists.
* A file is written under a temporary name and gets its real name only once it is complete and checked.
* ``_discard`` is the only place in Cypher that removes anything, and it only accepts temporary files that this
  job created itself.
* A folder is called "... (incomplete)" until every file in it succeeded.
"""
from __future__ import annotations

import errno
import logging
import os
import secrets
import sys
import threading
import time
from pathlib import Path
from typing import Any

from . import crypto, scan

log = logging.getLogger(__name__)

PART_SUFFIX = ".cypher-part"
MAX_EVENTS_PER_STATUS = 500


class Cancelled(Exception):
    pass


def publish(part: Path, final: Path) -> None:
    """Give a finished temporary file its real name. Raises FileExistsError if that name is taken."""
    if sys.platform == "win32":
        os.rename(part, final)  # on Windows this never replaces an existing file
    else:
        os.link(part, final)
        os.unlink(part)


class Job:
    def __init__(
        self,
        found: scan.Inspection,
        mode: str,
        password: str,
        *,
        verify: bool = True,
        kdf: crypto.KdfParams | None = None,
    ) -> None:
        self.found = found
        self.mode = mode
        self.verify = verify and mode == "encrypt"
        self._password = password
        self._kdf = kdf
        self._work = found.work(mode)

        self.state = "running"  # then "finished", "cancelled" or "failed"
        self.phase = "key"  # then "files"
        self.code = ""
        self.message = ""
        self.output = ""
        self.current = ""
        self.files_done = 0
        self.failures: list[dict[str, str]] = []
        self.bytes_total = sum(entry.size for entry in self._work) * (2 if self.verify else 1)
        self._bytes_before = 0
        self._bytes_in_file = 0
        self._events: list[dict[str, Any]] = []
        self._own_parts: set[Path] = set()
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._started = time.monotonic()
        self._files_started: float | None = None
        self._ended: float | None = None
        self._thread = threading.Thread(target=self._run, name="cypher-job", daemon=True)

    # ---- for the window ------------------------------------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self.state == "running"

    @property
    def complete(self) -> bool:
        return self.state == "finished" and not self.failures

    def start(self) -> None:
        self._thread.start()

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout: float | None = None) -> bool:
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def status(self, since: int = 0) -> dict[str, Any]:
        with self._lock:
            now = self._ended or time.monotonic()
            done = self._bytes_before + self._bytes_in_file
            working = now - self._files_started if self._files_started else 0.0
            speed = done / working if working > 0.2 else 0.0
            return {
                "state": self.state,
                "phase": self.phase,
                "mode": self.mode,
                "code": self.code,
                "message": self.message,
                "complete": self.complete,
                "cancelling": self.running and self._cancel.is_set(),
                "output": self.output,
                "current": self.current,
                "files_done": self.files_done,
                "files_total": len(self._work),
                "bytes_done": done,
                "bytes_total": self.bytes_total,
                "seconds": now - self._started,
                "bytes_per_second": speed,
                "seconds_left": (self.bytes_total - done) / speed if speed else None,
                "verified": self.verify,
                "failures": list(self.failures) if not self.running else [],
                "events": self._events[since:since + MAX_EVENTS_PER_STATUS],
            }

    # ---- the work ------------------------------------------------------------------------------------------------

    def _run(self) -> None:
        state, code, message = "finished", "", ""
        try:
            if self.mode == "encrypt":
                self._master = crypto.new_master_key(self._password, self._kdf)
            else:
                self._keyring = crypto.Keyring(self._password)
                self._check_password()
            self._stop_if_cancelled()
            with self._lock:
                self.phase = "files"
                self._files_started = time.monotonic()
            if self.found.kind == "folder":
                self._run_folder()
            else:
                self._run_single_file()
        except Cancelled:
            state = "cancelled"
        except crypto.WrongPassword as error:
            state, code, message = "failed", "wrong_password", str(error)
        except crypto.CypherError as error:
            state, code, message = "failed", "refused", str(error)
        except OSError as error:
            full = error.errno == errno.ENOSPC
            state, code = "failed", "disk_full" if full else "error"
            message = "The disk is full." if full else f"Cypher had to stop: {scan.explain(error)}"
        except MemoryError:
            state, code, message = "failed", "error", "This PC ran out of memory."
        except Exception as error:  # the window must always learn that the job ended
            log.exception("Job failed")
            state, code, message = "failed", "error", f"Cypher had to stop: {error}"
        finally:
            self._password = ""
            self._master = self._keyring = None
            with self._lock:
                self._ended = time.monotonic()
                self.current = ""
                self.code, self.message, self.state = code, message, state

    def _check_password(self) -> None:
        """Try the password before creating anything, so a typo leaves no half-empty folder behind.

        A folder may hold files from several passwords; it is enough that this one opens something. A few files
        per salt are tried in case the first is damaged.
        """
        tried: dict[bytes, int] = {}
        wrong: crypto.CypherError | None = None
        other: crypto.CypherError | None = None
        for entry in sorted(self._work, key=lambda item: item.size):
            self._stop_if_cancelled()
            try:
                with open(self._source_of(entry), "rb") as file:
                    if entry.kind == "notebook":
                        salt = self.found.notebook_salt
                        if tried.get(salt, 0) < 3:
                            tried[salt] = tried.get(salt, 0) + 1
                            crypto.decrypt_notebook_file(file, None, self._keyring, salt)
                            return
                    else:
                        header = crypto.read_header(file)
                        if tried.get(header.salt, 0) < 3:
                            tried[header.salt] = tried.get(header.salt, 0) + 1
                            crypto.unlock(header, self._keyring)
                            return
            except crypto.WrongPassword as error:
                wrong = error
            except crypto.CypherError as error:
                other = error
            except OSError as error:
                other = crypto.CypherError(f"Cypher cannot read {entry.rel}: {scan.explain(error)}")
        if wrong is not None:
            raise crypto.WrongPassword("That password does not open this.")
        raise other or crypto.CypherError("There is nothing to decrypt.")

    def _run_folder(self) -> None:
        root = self._new_folder()
        for rel, reason in self.found.unreadable:
            self._fail(rel, reason)
        for folder in self.found.folders:
            os.makedirs(root / folder, exist_ok=True)
        for index, entry in enumerate(self._work):
            rel = entry.rel + scan.ENC_SUFFIX if self.mode == "encrypt" else scan.without_enc(entry.rel)
            self._process(index, entry, lambda rel=rel: root / rel)
        if not self.failures:
            self._drop_incomplete_mark(root)

    def _run_single_file(self) -> None:
        self._process(0, self._work[0], lambda: scan.io_path(self.found.output(self.mode)))

    def _new_folder(self) -> Path:
        while True:
            shown = self.found.output(self.mode, incomplete=True)
            try:
                os.mkdir(scan.io_path(shown))
            except FileExistsError:
                continue
            self.output = str(shown)
            return scan.io_path(shown)

    def _drop_incomplete_mark(self, root: Path) -> None:
        for _ in range(20):
            shown = self.found.output(self.mode)
            try:
                publish_folder(root, scan.io_path(shown))
            except FileExistsError:
                continue
            except OSError:
                time.sleep(0.15)  # a virus scanner or Explorer may be looking at the new files
            else:
                self.output = str(shown)
                return
        with self._lock:
            self.message = (
                'Every file succeeded, but another program is using the folder, so it kept "(incomplete)" in its '
                "name. You can rename it."
            )

    def _process(self, index: int, entry: scan.Entry, target) -> None:
        self._stop_if_cancelled()
        with self._lock:
            self.current = entry.rel
            self._bytes_in_file = 0
        reason = ""
        try:
            final = self._transform(entry, target)
            if self.found.kind == "file":
                self.output = _shown(final)
        except crypto.CypherError as error:
            reason = str(error)
        except OSError as error:
            if error.errno == errno.ENOSPC:
                raise
            reason = scan.explain(error)
        except MemoryError:
            reason = "it is too large for this PC's memory (files from the notebook must fit in memory)."
        if reason:
            self._fail(entry.rel, reason)
        with self._lock:
            self._bytes_before += entry.size * (2 if self.verify else 1)
            self._bytes_in_file = 0
            self.files_done += 1
            self._events.append({"index": index, "ok": not reason})

    def _transform(self, entry: scan.Entry, target) -> Path:
        source = self._source_of(entry)
        part = target().parent / f".{secrets.token_hex(6)}{PART_SUFFIX}"
        try:
            with open(source, "rb") as src, open(part, "x+b") as dst:
                self._own_parts.add(part)
                before = os.fstat(src.fileno())
                if self.mode == "encrypt":
                    digest = crypto.encrypt_stream(src, dst, self._master, self._advance)
                    after = os.stat(source)
                    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                        raise crypto.CypherError("it changed while Cypher was reading it. Close the program using it.")
                elif entry.kind == "notebook":
                    crypto.decrypt_notebook_file(src, dst, self._keyring, self.found.notebook_salt, self._advance)
                else:
                    crypto.decrypt_stream(src, dst, self._keyring, self._advance)
                dst.flush()
                os.fsync(dst.fileno())  # really on the disk, in case the user deletes the original next
                if self.verify:
                    self._check_result(dst, digest)
            try:
                os.utime(part, ns=(before.st_atime_ns, before.st_mtime_ns))
            except OSError:
                log.info("Could not keep the date of %s", entry.rel)
            while True:
                final = target()
                try:
                    publish(part, final)
                except FileExistsError:
                    if self.found.kind == "folder":
                        raise crypto.CypherError("a file with that name already exists in the result.") from None
                else:
                    self._own_parts.discard(part)
                    return final
        except BaseException:
            self._discard(part)
            raise

    def _check_result(self, dst, digest: bytes) -> None:
        dst.seek(0)
        try:
            matches = crypto.decrypt_stream(dst, None, _Unlocked(self._master), self._advance) == digest
        except crypto.CypherError:
            matches = False
        if not matches:
            raise crypto.CypherError("the check after encrypting failed, so the result was not kept.")

    def _discard(self, part: Path) -> None:
        if part not in self._own_parts or not part.name.endswith(PART_SUFFIX):
            return
        try:
            os.unlink(part)
        except OSError:
            log.warning("Could not remove the temporary file %s", part)
        self._own_parts.discard(part)

    def _source_of(self, entry: scan.Entry) -> Path:
        root = scan.io_path(self.found.source)
        return root if self.found.kind == "file" else root / entry.rel

    def _fail(self, rel: str, reason: str) -> None:
        with self._lock:
            self.failures.append({"path": rel, "reason": reason[:1].upper() + reason[1:]})

    def _advance(self, count: int) -> None:
        self._stop_if_cancelled()
        with self._lock:
            self._bytes_in_file += count

    def _stop_if_cancelled(self) -> None:
        if self._cancel.is_set():
            raise Cancelled


class _Unlocked:
    """Stands in for a Keyring during the check: the key was just made, so the slow step is not repeated."""

    def __init__(self, master: crypto.MasterKey) -> None:
        self._master = master

    def master(self, header: crypto.Header) -> crypto.MasterKey:
        return self._master


def publish_folder(source: Path, target: Path) -> None:
    if sys.platform != "win32" and os.path.lexists(target):
        raise FileExistsError(target)  # elsewhere, rename would replace an empty folder
    os.rename(source, target)


def _shown(path: Path) -> str:
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return "\\\\" + text[8:]
    return text.removeprefix("\\\\?\\")
