from __future__ import annotations

import base64
import inspect
import os
import re
from pathlib import Path

import pytest
from conftest import snapshot
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from cypher import jobs, scan

PASSWORD = "correct horse battery staple"


def run(path: Path, mode: str, kdf, password: str = PASSWORD, **options) -> jobs.Job:
    job = jobs.Job(scan.inspect(str(path)), mode, password, kdf=kdf, **options)
    job.start()
    job.wait(60)
    return job


def test_folder_round_trip_keeps_every_file_and_leaves_the_original_alone(photos, kdf):
    before = snapshot(photos)

    encrypted = run(photos, "encrypt", kdf)
    assert encrypted.state == "finished" and encrypted.complete
    assert Path(encrypted.output) == photos.parent / "my_photos_encrypted"
    assert (photos.parent / "my_photos_encrypted" / "trip" / "vacation.jpg.enc").is_file()

    decrypted = run(Path(encrypted.output), "decrypt", kdf)
    assert Path(decrypted.output) == photos.parent / "my_photos_decrypted"
    assert snapshot(Path(decrypted.output)) == before
    assert snapshot(photos) == before


def test_no_temporary_files_are_left_behind(photos, kdf):
    run(photos, "encrypt", kdf)
    assert not [path for path in photos.parent.rglob("*") if path.name.endswith(jobs.PART_SUFFIX)]


@pytest.mark.parametrize("name, encrypted_name, decrypted_name", [
    ("song.mp3", "song.mp3.enc", "song_decrypted.mp3"),
    ("backup.zip", "backup.zip.enc", "backup_decrypted.zip"),
    ("backup.tar.gz", "backup.tar.gz.enc", "backup_decrypted.tar.gz"),
    (".env", ".env.enc", ".env_decrypted"),
])
def test_single_file_lands_next_to_the_original(tmp_path, kdf, name, encrypted_name, decrypted_name):
    source = tmp_path / name
    source.write_bytes(b"content")
    encrypted = run(source, "encrypt", kdf)
    assert Path(encrypted.output) == tmp_path / encrypted_name
    decrypted = run(tmp_path / encrypted_name, "decrypt", kdf)
    assert Path(decrypted.output) == tmp_path / decrypted_name
    assert (tmp_path / decrypted_name).read_bytes() == source.read_bytes() == b"content"


def test_one_file_taken_out_of_an_encrypted_folder_still_opens(photos, kdf, tmp_path):
    out = Path(run(photos, "encrypt", kdf).output)
    elsewhere = tmp_path / "usb stick"
    elsewhere.mkdir()
    moved = elsewhere / "notes.txt.enc"
    moved.write_bytes((out / "notes.txt.enc").read_bytes())
    job = run(moved, "decrypt", kdf)
    assert Path(job.output).read_bytes() == (photos / "notes.txt").read_bytes()


def test_existing_results_are_never_overwritten(photos, kdf):
    taken = photos.parent / "my_photos_encrypted"
    taken.mkdir()
    (taken / "keep.txt").write_text("mine")
    job = run(photos, "encrypt", kdf)
    assert Path(job.output).name == "my_photos_encrypted (2)"
    assert snapshot(taken).keys() == {"keep.txt"}


def test_existing_file_is_never_overwritten(tmp_path, kdf):
    source = tmp_path / "a.pdf"
    source.write_bytes(b"new")
    (tmp_path / "a.pdf.enc").write_bytes(b"older")
    job = run(source, "encrypt", kdf)
    assert Path(job.output).name == "a (2).pdf.enc"
    assert (tmp_path / "a.pdf.enc").read_bytes() == b"older"


def test_file_that_appears_after_the_name_was_chosen_survives(tmp_path):
    part, final = tmp_path / f".cypher-1{jobs.PART_SUFFIX}", tmp_path / "a.enc"
    part.write_bytes(b"new")
    final.write_bytes(b"someone else's")
    with pytest.raises(FileExistsError):
        jobs.publish(part, final)
    assert final.read_bytes() == b"someone else's"


def test_wrong_password_creates_nothing(photos, kdf):
    out = Path(run(photos, "encrypt", kdf).output)
    before = sorted(photos.parent.iterdir())
    job = run(out, "decrypt", kdf, password="not the password")
    assert (job.state, job.code) == ("failed", "wrong_password")
    assert sorted(photos.parent.iterdir()) == before


def test_damaged_file_is_reported_and_the_folder_is_marked_incomplete(photos, kdf):
    out = Path(run(photos, "encrypt", kdf).output)
    victim = out / "trip" / "vacation.jpg.enc"
    data = bytearray(victim.read_bytes())
    data[-1] ^= 1
    victim.write_bytes(data)

    job = run(out, "decrypt", kdf)
    assert job.state == "finished" and not job.complete
    assert [failure["path"] for failure in job.failures] == [str(Path("trip") / "vacation.jpg.enc")]
    result = Path(job.output)
    assert result.name == "my_photos_decrypted (incomplete)"
    assert not (result / "trip" / "vacation.jpg").exists(), "unverified data must not look like a good file"
    assert (result / "notes.txt").read_bytes() == (photos / "notes.txt").read_bytes()


def test_cancelling_keeps_the_original_and_marks_the_result(photos, kdf, monkeypatch):
    before = snapshot(photos)
    job = jobs.Job(scan.inspect(str(photos)), "encrypt", PASSWORD, kdf=kdf)
    real = jobs.crypto.encrypt_stream

    def cancel_during_second_file(*args, **kwargs):
        if job.files_done == 1:
            job.cancel()
        return real(*args, **kwargs)

    monkeypatch.setattr(jobs.crypto, "encrypt_stream", cancel_during_second_file)
    job.start()
    job.wait(60)
    assert job.state == "cancelled"
    assert snapshot(photos) == before
    assert Path(job.output).name == "my_photos_encrypted (incomplete)"
    assert not list(Path(job.output).rglob(f"*{jobs.PART_SUFFIX}"))


def test_check_catches_a_bad_write(tmp_path, kdf, monkeypatch):
    source = tmp_path / "a.txt"
    source.write_bytes(b"content")
    real = jobs.crypto.encrypt_stream

    def bad_disk(src, dst, *args, **kwargs):
        digest = real(src, dst, *args, **kwargs)
        dst.seek(-1, os.SEEK_END)
        last = dst.read(1)
        dst.seek(-1, os.SEEK_END)
        dst.write(bytes([last[0] ^ 1]))
        return digest

    monkeypatch.setattr(jobs.crypto, "encrypt_stream", bad_disk)
    job = run(source, "encrypt", kdf, verify=True)
    assert not job.complete and "check" in job.failures[0]["reason"].lower()
    assert [path.name for path in tmp_path.iterdir()] == ["a.txt"]


def test_file_that_changes_while_being_read_is_not_called_encrypted(tmp_path, kdf, monkeypatch):
    source = tmp_path / "live.log"
    source.write_bytes(b"line 1\n")
    real = jobs.crypto.encrypt_stream

    def append_meanwhile(*args, **kwargs):
        digest = real(*args, **kwargs)
        with open(source, "ab") as log:
            log.write(b"line 2\n")
        return digest

    monkeypatch.setattr(jobs.crypto, "encrypt_stream", append_meanwhile)
    job = run(source, "encrypt", kdf)
    assert "changed" in job.failures[0]["reason"]
    assert not (tmp_path / "live.log.enc").exists()


def test_full_disk_stops_the_job(photos, kdf, monkeypatch):
    def no_space(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(jobs.crypto, "encrypt_stream", no_space)
    job = run(photos, "encrypt", kdf)
    assert (job.state, job.code) == ("failed", "disk_full")


def test_progress_reaches_exactly_one_hundred_percent(photos, kdf):
    job = run(photos, "encrypt", kdf, verify=True)
    status = job.status()
    assert status["bytes_done"] == status["bytes_total"] > 0
    assert status["files_done"] == status["files_total"] == 5
    assert len(status["events"]) == 5
    assert job.status(since=5)["events"] == []


def notebook_folder(root: Path, files: dict[str, bytes], password: str) -> Path:
    """What Cypher.ipynb writes: one salt.txt, PBKDF2 with 480,000 rounds, whole-file Fernet tokens."""
    root.mkdir()
    salt = os.urandom(16)
    (root / "salt.txt").write_text(base64.urlsafe_b64encode(salt).decode())
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480_000)
    fernet = Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode())))
    for name, data in files.items():
        (root / f"{name}.enc").write_bytes(fernet.encrypt(data))
    return root


def test_folder_made_by_the_notebook_can_be_decrypted(tmp_path, kdf):
    root = notebook_folder(tmp_path / "old_encrypted", {"a.txt": b"from the notebook", "b.bin": b"\0" * 999}, "pizza123")
    assert run(root, "decrypt", kdf, password="wrong").code == "wrong_password"
    # The notebook removed spaces around the password before using it.
    job = run(root, "decrypt", kdf, password=" pizza123 ")
    assert job.complete and Path(job.output).name == "old_decrypted"
    assert (Path(job.output) / "a.txt").read_bytes() == b"from the notebook"
    assert (Path(job.output) / "b.bin").read_bytes() == b"\0" * 999
    assert not (Path(job.output) / "salt.txt").exists()


def test_single_notebook_file_finds_the_salt_beside_it(tmp_path, kdf):
    root = notebook_folder(tmp_path / "old_encrypted", {"a.txt": b"hello"}, "pizza123")
    job = run(root / "a.txt.enc", "decrypt", kdf, password="pizza123")
    assert Path(job.output).read_bytes() == b"hello"


def test_nothing_in_cypher_can_delete_except_its_own_temporary_file():
    package = Path(jobs.__file__).parent
    calls = [
        (path.name, match.group())
        for path in package.rglob("*.py")
        for match in re.finditer(r"\b(?:unlink|rmtree|rmdir|removedirs|os\.remove|os\.replace|send2trash)\(", path.read_text("utf-8"))
    ]
    in_publish = inspect.getsource(jobs.publish).count("unlink(")
    in_discard = inspect.getsource(jobs.Job._discard).count("unlink(")
    assert (in_publish, in_discard) == (1, 1)
    assert calls == [("jobs.py", "unlink(")] * 2


def test_discard_refuses_files_the_job_did_not_create(photos, kdf):
    job = jobs.Job(scan.inspect(str(photos)), "encrypt", PASSWORD, kdf=kdf)
    stranger = photos / f"mine{jobs.PART_SUFFIX}"
    stranger.write_text("keep")
    job._discard(stranger)
    job._discard(photos / "notes.txt")
    assert stranger.exists() and (photos / "notes.txt").exists()