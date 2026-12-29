from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from cypher import jobs, scan


def test_folder_and_file_are_told_apart(photos):
    folder = scan.inspect(str(photos))
    assert (folder.kind, folder.suggested_mode, len(folder.files)) == ("folder", "encrypt", 5)
    file = scan.inspect(str(photos / "trip" / "day 1" / "backup.7z"))
    assert (file.kind, file.suggested_mode, file.label) == ("file", "encrypt", "Archive")


def test_encrypted_content_suggests_decrypting(photos, kdf):
    job = jobs.Job(scan.inspect(str(photos)), "encrypt", "correct horse battery", kdf=kdf)
    job.start()
    job.wait(60)
    assert scan.inspect(job.output).suggested_mode == "decrypt"
    renamed = Path(job.output) / "notes.txt.enc"
    copy = photos.parent / "renamed.dat"
    copy.write_bytes(renamed.read_bytes())
    assert scan.inspect(str(copy)).suggested_mode == "decrypt", "content decides, not the file name"


def test_path_copied_from_explorer_with_quotes_is_accepted(photos):
    assert scan.inspect(f'  "{photos}"  ').source == photos


@pytest.mark.parametrize("text", ["", "   ", "notes.txt", "C:\\definitely\\not\\here\\at all"])
def test_unusable_path_gets_a_message(text):
    with pytest.raises(scan.Refused):
        scan.inspect(text)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows locations")
@pytest.mark.parametrize("path", [
    "C:\\",
    os.environ.get("SystemRoot", "C:\\Windows"),
    os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32"),
    os.environ.get("ProgramFiles", "C:\\Program Files"),
    str(Path.home()),
    str(Path.home().parent),
])
def test_system_locations_are_refused_without_being_scanned(path, monkeypatch):
    monkeypatch.setattr(scan.os, "walk", lambda *a, **k: pytest.fail("must refuse before reading the folder"))
    with pytest.raises(scan.Refused):
        scan.inspect(path)


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows feature")
def test_links_are_not_followed_and_are_reported(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("not part of the folder")
    root = tmp_path / "root"
    root.mkdir()
    (root / "a.txt").write_text("a")
    subprocess.run(["cmd", "/c", "mklink", "/J", str(root / "link"), str(outside)], check=True, capture_output=True)
    found = scan.inspect(str(root))
    assert [entry.rel for entry in found.files] == ["a.txt"]
    assert found.skipped_links == ["link"]


def test_large_input_needs_confirmation_only_above_500_mb(photos):
    found = scan.inspect(str(photos))
    found.total_bytes = scan.LARGE_BYTES
    assert not found.is_large
    found.total_bytes += 1
    assert found.is_large


def test_folder_without_encrypted_files_cannot_be_decrypted(photos):
    with pytest.raises(scan.Refused):
        scan.inspect(str(photos)).check("decrypt")


def test_not_enough_disk_space_is_refused_up_front(photos, monkeypatch):
    monkeypatch.setattr(scan.shutil, "disk_usage", lambda path: SimpleNamespace(free=1000))
    with pytest.raises(scan.Refused, match="space"):
        scan.inspect(str(photos)).check("encrypt")


@pytest.mark.skipif(sys.platform != "win32", reason="260-character limit is a Windows rule")
def test_paths_longer_than_260_characters_work(tmp_path, kdf):
    root = tmp_path / "deep"
    folder = root
    while len(str(folder)) < 270:
        folder = folder / ("d" * 40)
    os.makedirs(scan.io_path(folder))
    with open(scan.io_path(folder / "deep.txt"), "wb") as file:
        file.write(b"deep")
    job = jobs.Job(scan.inspect(str(root)), "encrypt", "correct horse battery", kdf=kdf)
    job.start()
    job.wait(60)
    assert job.complete, job.failures
    assert not job.output.startswith("\\\\?\\"), "the user must see a normal path"
