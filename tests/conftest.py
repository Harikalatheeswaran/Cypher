from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from cypher import crypto

REPO = Path(__file__).resolve().parents[1]

# The real setting needs about 128 MB and a noticeable part of a second per key. This one is quick.
FAST_KDF = crypto.KdfParams(log2_n=14)


@pytest.fixture(autouse=True)
def stay_inside_the_repository(tmp_path):
    assert tmp_path.resolve().is_relative_to(REPO), "tests must only encrypt files inside this repository"


@pytest.fixture
def kdf():
    return FAST_KDF


@pytest.fixture
def photos(tmp_path) -> Path:
    """A folder with text, binary, empty, nested, already zipped and oddly named content."""
    root = tmp_path / "my_photos"
    (root / "trip" / "day 1").mkdir(parents=True)
    (root / "empty folder").mkdir()
    (root / "notes.txt").write_text("remember the milk\n" * 50, encoding="utf-8")
    (root / "nothing.txt").write_bytes(b"")
    (root / "trip" / "vacation.jpg").write_bytes(os.urandom(200_000))
    (root / "trip" / "day 1" / "backup.7z").write_bytes(b"7z\xbc\xaf\x27\x1c" + os.urandom(5_000))
    (root / "trip" / "படம் ü.txt").write_text("unicode name", encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, str]:
    """Every path below ``root`` with a hash of its content, so two trees can be compared exactly."""
    return {
        str(path.relative_to(root)): "dir" if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
    }
