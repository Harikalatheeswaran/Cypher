"""The bridge between the window (JavaScript) and Python.

The page calls ``window.pywebview.api.<method>(...)``; pywebview runs the method with that name on a new thread
and hands the result back as a Promise. While a job runs, the page asks ``job_status`` a few times a second.

Every rule the page shows (password length, the 500 MB question, one job at a time) is checked again here, so a
mistake in the page can never skip it. pywebview exposes every public attribute, so all state is private.
"""
from __future__ import annotations

import importlib.metadata
import json
import logging
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

from .. import crypto, jobs, scan, strength
from ..settings import THEMES, Settings

log = logging.getLogger(__name__)

MAX_LISTED_FILES = 500


def _version() -> str:
    try:
        return importlib.metadata.version("cypher")
    except importlib.metadata.PackageNotFoundError:
        return "dev"


def _refuse(message: str, code: str = "refused") -> dict[str, Any]:
    return {"ok": False, "code": code, "message": message}


class Api:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        settings_path: Path | None = None,
        first_path: str = "",
        kdf: crypto.KdfParams | None = None,
    ) -> None:
        self._settings_path = settings_path
        self._settings = settings or Settings.load(settings_path)
        self._first_path = first_path
        self._kdf = kdf
        self._window = None
        self._job: jobs.Job | None = None
        self._lock = threading.Lock()
        self._closing = False

    # ---- called from app.py, not from the page -------------------------------------------------------------------

    def _attach(self, window) -> None:
        self._window = window

    def _tell_page(self, function: str, *args: Any) -> None:
        if self._window is not None:
            values = ", ".join(json.dumps(arg) for arg in args)
            self._window.evaluate_js(f"window.cypher && window.cypher.{function}({values})")

    def _on_drop(self, event: dict) -> None:
        files = event.get("dataTransfer", {}).get("files", [])
        paths = [file["pywebviewFullPath"] for file in files if file.get("pywebviewFullPath")]
        self._tell_page("dropped", paths)

    def _on_closing(self) -> bool | None:
        """Returning False keeps the window open. It runs on the window's own thread, which must not wait."""
        if self._closing or self._job is None or not self._job.running:
            return None
        threading.Thread(target=self._tell_page, args=("askBeforeClosing",), daemon=True).start()
        return False

    def _shutdown(self) -> None:
        if self._job is not None and self._job.running:
            self._job.cancel()
            self._job.wait(30)  # lets it remove its unfinished temporary file

    # ---- called from the page ------------------------------------------------------------------------------------

    def bootstrap(self) -> dict[str, Any]:
        return {
            "ok": True,
            "version": _version(),
            "theme": self._settings.theme,
            "verify": self._settings.verify,
            "min_length": strength.MIN_LENGTH,
            "first_path": self._first_path,
        }

    def set_theme(self, name: str) -> dict[str, Any]:
        if name not in THEMES:
            return _refuse(f"There is no theme called {name}.")
        self._settings.theme = name
        self._settings.save(self._settings_path)
        return {"ok": True}

    def set_verify(self, on: bool) -> dict[str, Any]:
        self._settings.verify = bool(on)
        self._settings.save(self._settings_path)
        return {"ok": True}

    def choose_file(self) -> dict[str, Any]:
        return self._choose("OPEN")

    def choose_folder(self) -> dict[str, Any]:
        return self._choose("FOLDER")

    def _choose(self, kind: str) -> dict[str, Any]:
        import webview

        picked = self._window.create_file_dialog(webview.FileDialog[kind])
        if not picked:
            return {"ok": True, "path": ""}
        return {"ok": True, "path": picked if isinstance(picked, str) else picked[0]}

    def inspect(self, path: str) -> dict[str, Any]:
        """What is at this path, and what would happen to it? Reads only."""
        try:
            found = scan.inspect(path)
            if not found.files:
                found.check("encrypt")
        except crypto.CypherError as error:
            return _refuse(str(error))
        return {
            "ok": True,
            "path": str(found.source),
            "name": found.source.name,
            "kind": found.kind,
            "label": found.label,
            "size": scan.human_size(found.total_bytes),
            "is_large": found.is_large,
            "suggested_mode": found.suggested_mode,
            "from_notebook": any(entry.kind == "notebook" for entry in found.files),
            "skipped_links": len(found.skipped_links),
            "unreadable": len(found.unreadable),
            "modes": {mode: self._describe(found, mode) for mode in ("encrypt", "decrypt")},
        }

    def _describe(self, found: scan.Inspection, mode: str) -> dict[str, Any]:
        work = found.work(mode)
        problem = ""
        try:
            found.check(mode)
        except crypto.CypherError as error:
            problem = str(error)
        return {
            "problem": problem,
            "output": str(found.output(mode)),
            "count": len(work),
            "left_out": len(found.files) - len(work),
            "already_encrypted": len(found.encrypted) if mode == "encrypt" else 0,
            "files": [[entry.rel, scan.human_size(entry.size)] for entry in work[:MAX_LISTED_FILES]],
        }

    def check_password(self, password: str, name: str = "") -> dict[str, Any]:
        return {"ok": True, **strength.assess(password, name)}

    def generate_password(self) -> dict[str, Any]:
        return {"ok": True, "password": strength.generate()}

    def start(self, path: str, mode: str, password: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
        """Look at the path again (it may have changed since it was shown), check every rule, then begin."""
        options = options or {}
        if not self._lock.acquire(blocking=False):
            return _refuse("Cypher is already starting.", "busy")
        try:
            if self._job is not None and self._job.running:
                return _refuse("Cypher is still working on the previous one.", "busy")
            if not isinstance(password, str) or not password:
                return _refuse("Enter a password.", "password")
            found = scan.inspect(path)
            found.check(mode)
            if mode == "encrypt":
                rating = strength.assess(password, found.source.name)
                if not rating["long_enough"]:
                    return _refuse(f"Use at least {strength.MIN_LENGTH} characters.", "password")
                if rating["weak"] and options.get("accept_weak") is not True:
                    return _refuse("This password is easy to guess.", "weak")
                if found.is_large and options.get("accept_large") is not True:
                    return _refuse(f"This is {scan.human_size(found.total_bytes)}.", "large")
            self._job = jobs.Job(found, mode, password, verify=self._settings.verify, kdf=self._kdf)
            self._job.start()
            return {"ok": True}
        except crypto.CypherError as error:
            return _refuse(str(error))
        except OSError as error:
            return _refuse(f"Cypher cannot start: {scan.explain(error)}")
        finally:
            self._lock.release()

    def job_status(self, since: int = 0) -> dict[str, Any]:
        if self._job is None:
            return _refuse("Nothing is running.")
        return {"ok": True, **self._job.status(max(0, int(since)))}

    def cancel(self) -> dict[str, Any]:
        if self._job is not None:
            self._job.cancel()
        return {"ok": True}

    def show_result(self) -> dict[str, Any]:
        """Open Explorer at the last result. The page cannot choose the path."""
        output = self._job.output if self._job is not None else ""
        if not output or not scan.io_path(Path(output)).exists():
            return _refuse("The result is no longer there.")
        if sys.platform != "win32":
            return _refuse(f"The result is at {output}")
        subprocess.Popen(f'explorer /select,"{output}"')
        return {"ok": True}

    def stop_and_close(self) -> dict[str, Any]:
        self._closing = True
        self._shutdown()
        if self._window is not None:
            self._window.destroy()
        return {"ok": True}
