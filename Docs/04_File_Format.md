# 04 · File format: what is inside an .enc file

> Prerequisites: [03 · Encryption explained](03_Encryption_Explained.md).

**The question:** What exactly is inside an encrypted file, and where did `salt.txt` go?

**The short answer:** A header of 76 bytes, then the encrypted chunks. The salt is in the header, so every file
carries everything it needs except the password.

## Index

- [The picture](#the-picture)
- [The header byte by byte](#the-header-byte-by-byte)
- [The chunks](#the-chunks)
- [Why the salt moved into the header](#why-the-salt-moved-into-the-header)
- [How a wrong password is recognised](#how-a-wrong-password-is-recognised)
- [Why the settings are stored](#why-the-settings-are-stored)
- [Files from the notebook](#files-from-the-notebook)
- [An analogy](#an-analogy)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```text
 vacation.jpg.enc
+----------------------+----------------+-------------------+------+-------------------+------+
| settings, salt, id   | password check | chunk 0           | seal | chunk 1 (last)    | seal |
| 44 bytes             | 32 bytes       | 1 MB              | 16   | the rest          | 16   |
+----------------------+----------------+-------------------+------+-------------------+------+
|<------------ header, 76 bytes ------->|<------------------ encrypted content -------------->|
```

## The header byte by byte

| Offset | Size | Field | Value |
|---|---|---|---|
| 0 | 6 | Magic | The letters `CYPHER` |
| 6 | 1 | Format version | 1 |
| 7 | 1 | Key recipe | 1 = scrypt |
| 8 | 1 | scrypt memory setting, log2(N) | 17 |
| 9 | 1 | scrypt block size, r | 8 |
| 10 | 1 | scrypt parallelism, p | 1 |
| 11 | 1 | Chunk size, log2 | 20 = 1 MB |
| 12 | 16 | Salt | Random, the same for all files of one run |
| 28 | 16 | File id | Random, different for every file |
| 44 | 32 | Password check | HMAC-SHA256 over bytes 0 to 43 |

The code is `_FIELDS` and `read_header()` in [crypto.py](../src/cypher/crypto.py).

## The chunks

Every chunk is up to 1 MB of ciphertext followed by its 16-byte seal. The first 44 bytes of the header are
included in the calculation of every seal, so a header from another file does not fit.

An empty file still gets one empty chunk with a seal. Otherwise nobody could tell an empty file from one whose
content was cut off.

## Why the salt moved into the header

With one `salt.txt` per folder, that small text file decides about everything. Lose it, and no file in the folder
can ever be opened again, even with the right password. It is also easy to forget when you copy a single file to a
USB stick.

In the header, the salt goes wherever the file goes. It costs 16 bytes per file.

## How a wrong password is recognised

The password check is a fingerprint of the header, calculated with a key that comes from the password. Cypher
calculates it again and compares:

- **It fits:** the password is right. If a chunk fails after this, the file is damaged.
- **It does not fit:** the password is wrong, and nothing has been written yet.

The check does not help an attacker. Each guess still needs the slow scrypt step.

## Why the settings are stored

Computers get faster, so a later version may use more memory. Old files must still open, so each file says which
settings it was made with.

The settings are read before they can be verified, so a manipulated file could ask for an absurd amount of memory.
`KdfParams.is_sane()` refuses values outside a fixed range first.

## Files from the notebook

Files made by `Cypher.ipynb` have no header. They are Fernet tokens: text that starts with `gAAAA`. If Cypher
finds a valid `salt.txt` in the same folder or in one above it, it uses the notebook's recipe: PBKDF2 with 480,000
rounds, and spaces around the password removed.

Fernet has one seal for the whole file, so these files must fit into memory while they are decrypted. Decrypting
and encrypting again converts them to the new format.

## An analogy

A parcel with the instructions printed on the box: "turn this lock 17 times, starting at this number". Reading the
box does not open it. You still need the word that only you know.

## What can go wrong

| What happened to the file | What you see |
|---|---|
| Wrong password | "That password does not open this." |
| One bit changed, or the end is missing | "The file is damaged or was changed after it was encrypted." |
| Chunks swapped, or bytes added | The same |
| Not made by Cypher | It is treated as a normal file, and only Encrypt is offered |
| Made by a later version | "This file was made by a newer version of Cypher." |

[test_crypto.py](../tests/test_crypto.py) does each of these things to a file and checks the answer.

## Try it

Make a small file, encrypt it in the window as `demo.txt.enc`, then look at its header:

```powershell
"hello" | Set-Content demo.txt
uv run cypher demo.txt
uv run python -c "d = open('demo.txt.enc', 'rb').read(76); print(d[:6], 'version', d[6]); print('salt', d[12:28].hex()); print('file id', d[28:44].hex())"
```

## Recap

- 76 bytes of header, then sealed chunks.
- The salt travels inside the file. There is no `salt.txt` to lose.
- Wrong password and damaged file are two different messages, because the header can tell them apart.

**Explain it back:** Why does an empty file still need a chunk?

Next: [05 · Passwords and strength](05_Passwords_and_Strength.md)
