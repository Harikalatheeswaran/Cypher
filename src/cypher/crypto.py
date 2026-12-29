"""The Cypher file format: how one stream of bytes is locked and unlocked with a password.

An encrypted file is a 76-byte header followed by chunks. Each chunk is encrypted and signed on its own
(AES-256-GCM), so a file of any size needs only a couple of chunks of memory::

    offset  size  field
    0       6     b"CYPHER"
    6       1     format version (1)
    7       1     key derivation (1 = scrypt)
    8       3     scrypt settings: log2(N), r, p
    11      1     log2 of the chunk size
    12      16    salt        random, one per run
    28      16    file id     random, one per file
    44      32    HMAC-SHA256 over bytes 0..43, made with a key that needs the password

    then for every chunk:  ciphertext (chunk size, the last may be shorter) + 16-byte tag

Keys: password + salt --scrypt--> master key; master key + file id --HKDF--> this file's two keys.
The nonce of a chunk is its number plus a "this is the last one" byte, so chunks cannot be reordered, removed
or added without the tags failing.
"""
from __future__ import annotations

import base64
import hashlib
import os
import struct
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"CYPHER"
VERSION = 1
KDF_SCRYPT = 1
CHUNK_LOG2 = 20  # 1 MiB
TAG_SIZE = 16
SALT_SIZE = 16
_FIELDS = struct.Struct(">6sBBBBBB16s16s")
_MAC_SIZE = 32
HEADER_SIZE = _FIELDS.size + _MAC_SIZE

NOTEBOOK_SALT_FILE = "salt.txt"
NOTEBOOK_ITERATIONS = 480_000
_FERNET_START = b"gAAAA"

OnBytes = Callable[[int], None]


class CypherError(Exception):
    """Something the user can be told in plain words."""


class NotEncrypted(CypherError):
    pass


class WrongPassword(CypherError):
    pass


class Damaged(CypherError):
    pass


@dataclass(frozen=True)
class KdfParams:
    """scrypt settings. The defaults need 128 MiB of memory for every guess an attacker makes."""

    log2_n: int = 17
    r: int = 8
    p: int = 1

    def is_sane(self) -> bool:
        # The numbers come from the file, so a malicious one could otherwise ask for terabytes of memory.
        return 14 <= self.log2_n <= 20 and self.r == 8 and 1 <= self.p <= 4


@dataclass(frozen=True)
class MasterKey:
    key: bytes
    salt: bytes
    params: KdfParams


@dataclass(frozen=True)
class Header:
    raw: bytes
    mac: bytes
    params: KdfParams
    chunk_size: int
    salt: bytes
    file_id: bytes


def _derive(password: str, salt: bytes, params: KdfParams) -> MasterKey:
    # The same accented letter can be typed as one or two code points; NFC makes both the same bytes.
    secret = unicodedata.normalize("NFC", password).encode("utf-8")
    key = Scrypt(salt=salt, length=32, n=1 << params.log2_n, r=params.r, p=params.p).derive(secret)
    return MasterKey(key, salt, params)


def new_master_key(password: str, params: KdfParams | None = None) -> MasterKey:
    return _derive(password, os.urandom(SALT_SIZE), params or KdfParams())


class Keyring:
    """One password and every key already derived from it, so each salt costs its slow step only once."""

    def __init__(self, password: str) -> None:
        self._password = password
        self._masters: dict[tuple[bytes, KdfParams], MasterKey] = {}
        self._fernets: dict[bytes, Fernet] = {}

    def master(self, header: Header) -> MasterKey:
        slot = (header.salt, header.params)
        if slot not in self._masters:
            self._masters[slot] = _derive(self._password, header.salt, header.params)
        return self._masters[slot]

    def fernet(self, salt: bytes) -> Fernet:
        """The key exactly as Cypher.ipynb made it, including the strip() it applied to the password."""
        if salt not in self._fernets:
            kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=NOTEBOOK_ITERATIONS)
            self._fernets[salt] = Fernet(base64.urlsafe_b64encode(kdf.derive(self._password.strip().encode())))
        return self._fernets[salt]


def _file_keys(master: MasterKey, file_id: bytes) -> tuple[bytes, bytes]:
    keys = HKDF(algorithm=hashes.SHA256(), length=64, salt=file_id, info=b"cypher v1 file keys").derive(master.key)
    return keys[:32], keys[32:]


def _header_mac(mac_key: bytes, raw: bytes) -> hmac.HMAC:
    mac = hmac.HMAC(mac_key, hashes.SHA256())
    mac.update(raw)
    return mac


def _nonce(index: int, last: bool) -> bytes:
    return index.to_bytes(11, "big") + (b"\x01" if last else b"\x00")


def encrypted_size(size: int, chunk_log2: int = CHUNK_LOG2) -> int:
    chunks = max(1, -(-size >> chunk_log2))
    return HEADER_SIZE + size + chunks * TAG_SIZE


def encrypt_stream(
    src: BinaryIO, dst: BinaryIO, master: MasterKey, on_bytes: OnBytes | None = None, chunk_log2: int = CHUNK_LOG2
) -> bytes:
    """Write ``src`` encrypted to ``dst``; returns the SHA-256 of what was read, for checking the result."""
    file_id = os.urandom(16)
    params = master.params
    raw = _FIELDS.pack(
        MAGIC, VERSION, KDF_SCRYPT, params.log2_n, params.r, params.p, chunk_log2, master.salt, file_id
    )
    enc_key, mac_key = _file_keys(master, file_id)
    dst.write(raw + _header_mac(mac_key, raw).finalize())

    aes = AESGCM(enc_key)
    digest = hashlib.sha256()
    chunk_size = 1 << chunk_log2
    index = 0
    chunk = src.read(chunk_size)
    while True:
        following = src.read(chunk_size) if len(chunk) == chunk_size else b""
        digest.update(chunk)
        dst.write(aes.encrypt(_nonce(index, not following), chunk, raw))
        if on_bytes:
            on_bytes(len(chunk))
        if not following:
            return digest.digest()
        chunk, index = following, index + 1


def is_cypher_file(start: bytes) -> bool:
    return start.startswith(MAGIC)


def is_notebook_token(start: bytes) -> bool:
    return start.startswith(_FERNET_START)


def read_header(src: BinaryIO) -> Header:
    data = src.read(HEADER_SIZE)
    if not is_cypher_file(data):
        raise NotEncrypted("Cypher did not make this file, so it cannot decrypt it.")
    if len(data) < HEADER_SIZE:
        raise Damaged("The file is damaged: its beginning is incomplete.")
    raw = data[:_FIELDS.size]
    _, version, kdf, log2_n, r, p, chunk_log2, salt, file_id = _FIELDS.unpack(raw)
    if version != VERSION or kdf != KDF_SCRYPT:
        raise CypherError("This file was made by a newer version of Cypher. Update Cypher to open it.")
    params = KdfParams(log2_n, r, p)
    if not params.is_sane() or not 16 <= chunk_log2 <= 24:
        raise Damaged("The file is damaged: its header holds impossible settings.")
    return Header(raw, data[_FIELDS.size:], params, 1 << chunk_log2, salt, file_id)


def unlock(header: Header, keyring: Keyring) -> bytes:
    """The file's encryption key, or WrongPassword when the header's signature does not match."""
    enc_key, mac_key = _file_keys(keyring.master(header), header.file_id)
    try:
        _header_mac(mac_key, header.raw).verify(header.mac)
    except InvalidSignature:
        raise WrongPassword("That password does not open this.") from None
    return enc_key


def decrypt_stream(src: BinaryIO, dst: BinaryIO | None, keyring: Keyring, on_bytes: OnBytes | None = None) -> bytes:
    """Write ``src`` decrypted to ``dst`` (``None`` only checks it); returns the SHA-256 of the content.

    Bytes reach ``dst`` before the end of the file has been checked. If this raises, throw ``dst`` away.
    """
    header = read_header(src)
    aes = AESGCM(unlock(header, keyring))
    digest = hashlib.sha256()
    size = header.chunk_size + TAG_SIZE
    index = 0
    chunk = src.read(size)
    while True:
        following = src.read(size) if len(chunk) == size else b""
        try:
            plain = aes.decrypt(_nonce(index, not following), chunk, header.raw)
        except (InvalidTag, ValueError):
            raise Damaged("The file is damaged or was changed after it was encrypted.") from None
        digest.update(plain)
        if dst is not None:
            dst.write(plain)
        if on_bytes:
            on_bytes(len(plain))
        if not following:
            return digest.digest()
        chunk, index = following, index + 1


# ---- files made by Cypher.ipynb --------------------------------------------------------------------------------


def find_notebook_salt(folder: Path) -> bytes | None:
    """The notebook kept its salt in salt.txt at the top of the encrypted folder, so look here and above."""
    for candidate in (folder, *folder.parents):
        try:
            salt = base64.urlsafe_b64decode((candidate / NOTEBOOK_SALT_FILE).read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            continue
        if len(salt) == SALT_SIZE:
            return salt
    return None


def decrypt_notebook_file(
    src: BinaryIO, dst: BinaryIO | None, keyring: Keyring, salt: bytes, on_bytes: OnBytes | None = None
) -> None:
    """Fernet signs the file as a whole, so unlike the format above this holds all of it in memory."""
    token = src.read()
    if not is_notebook_token(token):
        raise NotEncrypted("This file is not encrypted. The notebook copied files it could not encrypt.")
    try:
        plain = keyring.fernet(salt).decrypt(token)
    except InvalidToken:
        raise WrongPassword("The password is wrong, or the file is damaged.") from None
    if dst is not None:
        dst.write(plain)
    if on_bytes:
        on_bytes(len(plain))
