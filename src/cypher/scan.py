"""Looks at a path before anything is written: what is it, how big is it, and is it safe to work on?

Nothing in this module changes the disk.
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import crypto

LARGE_BYTES = 500 * 1024 * 1024
SPACE_MARGIN = 50 * 1024 * 1024
ENC_SUFFIX = ".enc"
INCOMPLETE = " (incomplete)"

LABELS = {
    "Archive": ".zip .7z .rar .tar .gz .tgz .bz2 .xz .zst .iso .cab",
    "PDF document": ".pdf",
    "Image": ".jpg .jpeg .png .gif .bmp .webp .tif .tiff .svg .heic .ico .raw .cr2 .nef",
    "Audio": ".mp3 .wav .flac .m4a .aac .ogg .opus .wma",
    "Video": ".mp4 .mkv .mov .avi .webm .wmv .m4v",
    "Document": ".doc .docx .odt .rtf .ppt .pptx .odp .epub",
    "Spreadsheet": ".xls .xlsx .xlsm .ods .csv .tsv",
    "Text": ".txt .md .log .json .xml .yaml .yml .toml .ini .html",
    "Code": ".py .ipynb .js .ts .c .h .cpp .cs .java .go .rs .sql .ps1 .sh .bat .css",
}
_LABEL_BY_SUFFIX = {suffix: label for label, suffixes in LABELS.items() for suffix in suffixes.split()}


class Refused(crypto.CypherError):
    """Cypher will not work on this path; the message says why."""


@dataclass(frozen=True)
class Entry:
    rel: str  # relative to the source folder, or the file name
    size: int
    kind: str  # "plain", "cypher" or "notebook"


@dataclass
class Inspection:
    source: Path
    kind: str  # "file" or "folder"
    label: str
    files: list[Entry] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    skipped_links: list[str] = field(default_factory=list)
    unreadable: list[tuple[str, str]] = field(default_factory=list)
    total_bytes: int = 0
    notebook_salt: bytes | None = None

    @property
    def encrypted(self) -> list[Entry]:
        return [entry for entry in self.files if entry.kind != "plain"]

    @property
    def is_large(self) -> bool:
        return self.total_bytes > LARGE_BYTES

    @property
    def suggested_mode(self) -> str:
        return "decrypt" if self.encrypted else "encrypt"

    def work(self, mode: str) -> list[Entry]:
        return self.files if mode == "encrypt" else self.encrypted

    def output(self, mode: str, incomplete: bool = False) -> Path:
        """The first free name next to the source. Existing files and folders are never reused."""
        stem, tail = output_name(self.source.name, self.kind, mode)
        return free_path(self.source.parent, stem, tail + (INCOMPLETE if incomplete else ""))

    def space_needed(self, mode: str) -> int:
        sizes = (entry.size for entry in self.work(mode))
        return sum(crypto.encrypted_size(size) for size in sizes) if mode == "encrypt" else sum(sizes)

    def check(self, mode: str) -> None:
        if mode not in ("encrypt", "decrypt"):
            raise Refused("Choose Encrypt or Decrypt.")
        if not self.work(mode):
            if mode == "decrypt":
                raise Refused("Nothing here was encrypted by Cypher, so there is nothing to decrypt.")
            raise Refused("This folder has no files in it, so there is nothing to encrypt.")
        needed = self.space_needed(mode) + SPACE_MARGIN
        free = shutil.disk_usage(io_path(self.source.parent)).free
        if free < needed:
            raise Refused(
                f"Not enough disk space: this needs {human_size(needed)} and {human_size(free)} is free. "
                "Cypher keeps your original and writes a second copy."
            )


def human_size(size: float) -> str:
    """Same units as Windows Explorer (1 KB = 1024 bytes)."""
    if size < 1024:
        return f"{int(size)} bytes" if size != 1 else "1 byte"
    for unit in ("KB", "MB", "GB", "TB"):
        size /= 1024
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if size >= 100 else f"{size:.1f} {unit}"
    raise AssertionError("unreachable")


def io_path(path: Path) -> Path:
    """The form of a path that Windows accepts beyond 260 characters. Never show it to the user."""
    text = str(path)
    if sys.platform != "win32" or text.startswith("\\\\?\\"):
        return path
    if text.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + text[2:])
    return Path("\\\\?\\" + text)


def _split_extension(name: str) -> tuple[str, str]:
    path = Path(name)
    if path.stem.lower().endswith(".tar"):
        return path.stem[:-4], path.stem[-4:] + path.suffix
    return path.stem, path.suffix


def output_name(name: str, kind: str, mode: str) -> tuple[str, str]:
    """(stem, tail) of the result; a counter goes between them when the plain name is taken."""
    if kind == "folder":
        if mode == "encrypt":
            return f"{name}_encrypted", ""
        match = re.fullmatch(r"(.+?)_encrypted(?: \(\d+\))?(?: \(incomplete\))?", name)
        return f"{match[1] if match else name}_decrypted", ""
    if mode == "encrypt":
        stem, extension = _split_extension(name)
        return stem, extension + ENC_SUFFIX
    stem, extension = _split_extension(without_enc(name))
    return f"{stem}_decrypted", extension


def without_enc(name: str) -> str:
    has_suffix = name.lower().endswith(ENC_SUFFIX) and len(name) > len(ENC_SUFFIX)
    return name[: -len(ENC_SUFFIX)] if has_suffix else name


def free_path(parent: Path, stem: str, tail: str) -> Path:
    number = 1
    while True:
        candidate = parent / (f"{stem}{tail}" if number == 1 else f"{stem} ({number}){tail}")
        if not os.path.lexists(io_path(candidate)):
            return candidate
        number += 1


def _protected_reason(path: Path) -> str | None:
    if path == path.parent:
        return "This is a whole drive. Choose a folder or a file on it instead."
    for variable in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        value = os.environ.get(variable) if sys.platform == "win32" else None
        if value and (path.is_relative_to(value) or Path(value).is_relative_to(path)):
            return f"{path} belongs to Windows or to installed programs. Cypher does not touch system folders."
    if Path.home().is_relative_to(path):
        return "This is your whole user folder. Choose a folder inside it, for example one in Documents."
    return None


def _is_link(path: str) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def _kind(path: Path) -> str:
    with open(path, "rb") as file:
        start = file.read(8)
    if crypto.is_cypher_file(start):
        return "cypher"
    return "notebook" if crypto.is_notebook_token(start) else "plain"


def _parse(text: str) -> Path:
    text = text.strip().strip('"').strip()
    if not text:
        raise Refused("Choose a file or a folder first.")
    if not os.path.isabs(text):
        raise Refused("Enter the full path, for example C:\\Users\\you\\Documents\\photos.")
    return Path(os.path.abspath(text))


def inspect(text: str) -> Inspection:
    source = _parse(text)
    disk = io_path(source)
    if not os.path.lexists(disk):
        raise Refused(f"There is no file or folder at {source}.")
    if _is_link(str(disk)):
        raise Refused("This is a link to another place. Choose the real file or folder.")
    reason = _protected_reason(source) or _protected_reason(source.resolve())
    if reason:
        raise Refused(reason)
    try:
        return _inspect_file(source, disk) if os.path.isfile(disk) else _inspect_folder(source, disk)
    except OSError as error:
        raise Refused(f"Cypher cannot read this: {explain(error)}") from error


def _inspect_file(source: Path, disk: Path) -> Inspection:
    kind = _kind(disk)
    salt = crypto.find_notebook_salt(source.parent) if kind == "notebook" else None
    if kind == "notebook" and salt is None:
        # Any text can start with these letters. Without a salt it could not be decrypted anyway.
        kind = "plain"
    size = disk.stat().st_size
    label = "Encrypted file" if kind != "plain" else _LABEL_BY_SUFFIX.get(source.suffix.lower(), "File")
    return Inspection(
        source, "file", label, [Entry(source.name, size, kind)], total_bytes=size, notebook_salt=salt
    )


def _inspect_folder(source: Path, disk: Path) -> Inspection:
    found = Inspection(source, "folder", "Folder", notebook_salt=crypto.find_notebook_salt(source))

    def relative(path: str) -> str:
        return os.path.relpath(path, disk)

    def unreadable_folder(error: OSError) -> None:
        found.unreadable.append((relative(error.filename), explain(error)))

    for current, folders, names in os.walk(disk, onerror=unreadable_folder):
        for name in folders[:]:
            path = os.path.join(current, name)
            if _is_link(path):
                folders.remove(name)
                found.skipped_links.append(relative(path))
            else:
                found.folders.append(relative(path))
        folders.sort(key=str.lower)
        for name in sorted(names, key=str.lower):
            path = os.path.join(current, name)
            rel = relative(path)
            try:
                info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode):
                    found.skipped_links.append(rel)
                    continue
                # Reading the start of every file would be slow in big folders; encrypted ones end in .enc.
                kind = _kind(Path(path)) if name.lower().endswith(ENC_SUFFIX) else "plain"
            except OSError as error:
                found.unreadable.append((rel, explain(error)))
                continue
            if kind == "notebook" and found.notebook_salt is None:
                kind = "plain"
            found.files.append(Entry(rel, info.st_size, kind))
            found.total_bytes += info.st_size
    if found.encrypted:
        found.label = "Encrypted folder"
    return found


def explain(error: OSError) -> str:
    """The usual Windows file errors in words that say what to do."""
    code = getattr(error, "winerror", None)
    if code in (32, 33):
        return "another program is using it. Close that program and try again."
    if isinstance(error, PermissionError):
        return "Windows does not allow access to it."
    if isinstance(error, FileNotFoundError):
        return "it is no longer there."
    if code in (206, 123):
        return "the file name would become too long or is not allowed."
    return error.strerror or str(error)
