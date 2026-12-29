from __future__ import annotations

import io
import os

import pytest

from cypher import crypto

PASSWORD = "correct horse battery staple"
CHUNK = 1 << 16


def encrypt(data: bytes, kdf, password: str = PASSWORD) -> bytes:
    out = io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(data), out, crypto.new_master_key(password, kdf), chunk_log2=16)
    return out.getvalue()


def decrypt(blob: bytes, password: str = PASSWORD) -> bytes:
    out = io.BytesIO()
    crypto.decrypt_stream(io.BytesIO(blob), out, crypto.Keyring(password))
    return out.getvalue()


@pytest.mark.parametrize("size", [0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 3 * CHUNK])
def test_round_trip_at_every_chunk_boundary(size, kdf):
    data = os.urandom(size)
    blob = encrypt(data, kdf)
    assert decrypt(blob) == data
    assert len(blob) == crypto.encrypted_size(size, chunk_log2=16)


def test_plaintext_does_not_appear_in_the_output(kdf):
    assert b"attack at dawn" not in encrypt(b"attack at dawn" * 100, kdf)


def test_same_file_and_key_never_produce_the_same_bytes_twice(kdf):
    master = crypto.new_master_key(PASSWORD, kdf)
    first, second = io.BytesIO(), io.BytesIO()
    crypto.encrypt_stream(io.BytesIO(b"same"), first, master)
    crypto.encrypt_stream(io.BytesIO(b"same"), second, master)
    assert first.getvalue()[crypto.HEADER_SIZE:] != second.getvalue()[crypto.HEADER_SIZE:]


def test_wrong_password_is_reported_as_such_and_writes_nothing(kdf):
    out = io.BytesIO()
    with pytest.raises(crypto.WrongPassword):
        crypto.decrypt_stream(io.BytesIO(encrypt(b"secret", kdf)), out, crypto.Keyring("wrong"))
    assert out.getvalue() == b""


def test_accented_password_works_however_the_keyboard_composed_it(kdf):
    assert decrypt(encrypt(b"x", kdf, "caf\u00e9 au lait"), "cafe\u0301 au lait") == b"x"


def _swap_first_two_chunks(blob: bytes) -> bytes:
    size = CHUNK + crypto.TAG_SIZE
    start = crypto.HEADER_SIZE
    return blob[:start] + blob[start + size:start + 2 * size] + blob[start:start + size] + blob[start + 2 * size:]


@pytest.mark.parametrize("damage", [
    pytest.param(lambda b: b[:-1] + bytes([b[-1] ^ 1]), id="one bit flipped"),
    pytest.param(lambda b: b[:-5], id="end cut off"),
    pytest.param(lambda b: b[:crypto.HEADER_SIZE + 2 * (CHUNK + crypto.TAG_SIZE)], id="last chunk missing"),
    pytest.param(lambda b: b[:crypto.HEADER_SIZE], id="only the header left"),
    pytest.param(lambda b: b + b"extra", id="bytes added"),
    pytest.param(_swap_first_two_chunks, id="chunks swapped"),
])
def test_damaged_file_is_rejected(damage, kdf):
    blob = encrypt(os.urandom(2 * CHUNK + 100), kdf)
    with pytest.raises(crypto.Damaged):
        decrypt(damage(blob))


def test_header_asking_for_absurd_memory_is_refused_before_deriving_a_key(kdf):
    blob = bytearray(encrypt(b"x", kdf))
    blob[8] = 40  # log2(N): 2**40 would need about a petabyte
    with pytest.raises(crypto.Damaged):
        decrypt(bytes(blob))


def test_file_from_a_newer_version_says_so(kdf):
    blob = bytearray(encrypt(b"x", kdf))
    blob[6] = 99
    with pytest.raises(crypto.CypherError, match="newer version"):
        decrypt(bytes(blob))


def test_file_that_cypher_did_not_make_is_named_as_such():
    with pytest.raises(crypto.NotEncrypted):
        decrypt(b"%PDF-1.7 just a document" * 20)
