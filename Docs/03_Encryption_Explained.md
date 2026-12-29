# 03 · Encryption explained: salt, key and seal

> Prerequisites: [00 · Start here](00_Start_Here.md) (the word list).

**The question:** What are a salt, a key and a seal, and why are all three needed?

**The short answer:** The key locks the file. The salt makes sure nobody can prepare keys in advance. The seal
proves that nothing was changed.

## Index

- [The picture](#the-picture)
- [Bytes and keys](#bytes-and-keys)
- [Why a password is not a key](#why-a-password-is-not-a-key)
- [What the salt is for](#what-the-salt-is-for)
- [Why every file gets its own key](#why-every-file-gets-its-own-key)
- [What AES-GCM does](#what-aes-gcm-does)
- [Why files are cut into chunks](#why-files-are-cut-into-chunks)
- [How this differs from the notebook](#how-this-differs-from-the-notebook)
- [An analogy](#an-analogy)
- [Real numbers](#real-numbers)
- [What encryption does not do](#what-encryption-does-not-do)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
flowchart TD
    P["password"] --> S["scrypt: slow, 128 MB of memory"]
    R["salt: 16 random bytes"] --> S
    S --> M["master key"]
    M --> H["HKDF: quick"]
    F["file id: 16 random bytes"] --> H
    H --> E["encryption key of this file"]
    H --> C["check key of this file"]
    E --> A["AES-256-GCM on each chunk"]
```

Text version: password + salt → scrypt → master key. Master key + file id → HKDF → two keys for this one file:
one encrypts the chunks, the other makes the password check in the header.

## Bytes and keys

A file is a row of numbers from 0 to 255, called **bytes**. Encryption mixes those numbers with a **key** so
that the result looks random. With the same key, the mixing can be undone. AES-256 uses a key of 32 bytes, so
there are 2 to the power of 256 possible keys. Trying them all is not possible with any computer.

So nobody attacks the key. They attack the password.

## Why a password is not a key

People choose from a small set: words, names, dates. A program can try the likely ones quickly. The defence is to
make each try expensive.

**scrypt** does that. It fills 128 MB of memory with intermediate results and keeps jumping around in them. You
pay this once per run, about a quarter of a second. An attacker pays it for every guess. The memory is the clever
part: graphics cards have thousands of small processors, but not 128 MB for each of them.

## What the salt is for

Without a salt, `pizza123` would give the same key everywhere. An attacker could calculate keys for a billion
common passwords once and use the list forever.

The **salt** is 16 random bytes mixed in before scrypt. The list would have to be made again for every salt. The
salt does not need to be secret, only different each time. Cypher makes a new one for every run and stores it in
the header of each file. See [04 · File format](04_File_Format.md).

## Why every file gets its own key

scrypt is slow on purpose, so it runs once per folder. A second, quick step called **HKDF** then makes a separate
key for each file from the master key and a random file id. Two identical files therefore look completely
different after encryption, and no key is used for more than one file.

## What AES-GCM does

**AES-256-GCM** does two jobs in one step:

1. It scrambles the chunk.
2. It calculates a **seal** (tag) of 16 bytes over the result. Without the key nobody can calculate a fitting
   seal.

When decrypting, the seal is checked first. If one bit is different, the chunk is refused.

Every chunk also needs a **nonce**, a number that is never repeated with the same key. Cypher uses the chunk's
position, plus one byte that says "this is the last one". If chunks are swapped, removed or added, the position no
longer matches and the seal does not fit.

## Why files are cut into chunks

The notebook loaded a whole file into memory. A 10 GB video would need more than 10 GB of RAM. With chunks of
1 MB, memory use stays the same for every file size, the progress bar can move inside a file, and Stop reacts
quickly.

## How this differs from the notebook

| | Cypher.ipynb | Cypher |
|---|---|---|
| Cipher | Fernet: AES-128-CBC with HMAC | AES-256-GCM |
| Password to key | PBKDF2, 480,000 rounds, very little memory | scrypt, 128 MB |
| Salt | `salt.txt` in the folder | In the header of every file |
| Memory | The whole file | A few chunks |
| Size of the result | About a third larger (Base64 text) | 76 bytes, plus 16 per MB |
| Wrong password | Copies the encrypted files to the output | Creates nothing |

Fernet and PBKDF2 are not broken, and the notebook's folders still open in Cypher. The new choices make guessing
more expensive and large files practical.

## An analogy

A bank vault with a slow door. The password starts the door, and the door takes a while however sure you are. The
salt is a random twist in the lock, so a key cut for one vault never fits another. The seal is wax on the
envelope: you may not be able to read it, but you can see that somebody opened it.

Where the analogy breaks: a vault can be drilled. Here the only practical way in is the password.

## Real numbers

- scrypt with Cypher's settings: 0.25 s per try on the development laptop.
- A 1 GB file grew by 16,460 bytes: 76 for the header and 16 for each of its 1,024 chunks.
- Decrypting 1 GB took 2.8 s.

## What encryption does not do

- It does not hide **file names, folder names, dates or sizes**. Zip the folder first if those are private.
- It does not protect the **original**, which is still there, unencrypted, until you delete it. Even then the data
  can sometimes be recovered from the disk.
- It does not help if the PC has **malware** that watches you type.
- It does not notice if a **whole file** is missing from a folder, or if two encrypted files swapped names. The
  content of each file is protected, the folder listing is not.
- Cypher uses well-known building blocks, but nobody has audited how it combines them. For something your life or
  company depends on, use an audited tool.

## Try it

Measure the slow step on your PC:

```powershell
uv run python -c "import time; from cypher import crypto; t = time.perf_counter(); crypto.new_master_key('test'); print(round(time.perf_counter() - t, 2), 'seconds')"
```

## Recap

- scrypt makes guessing slow. The salt makes preparing impossible. The seal makes changes visible.
- One slow step per run, then one quick key per file.
- The password is the weak point, so choose it well.

**Explain it back:** If two people encrypt the same file with the same password, why are the results different?

Next: [04 · File format](04_File_Format.md)
