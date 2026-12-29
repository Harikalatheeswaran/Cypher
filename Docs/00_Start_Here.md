# 00 · Start here

> Prerequisites: none. Every page explains its own terms.

**The question:** How does Cypher work, and in which order should I read about it?

**The short answer:** Cypher turns your password into a key, uses the key to scramble a copy of your file or
folder, and never touches the original. These pages explain each step from the ground up.

## Index

- [The picture](#the-picture)
- [Reading map](#reading-map)
- [How every page is built](#how-every-page-is-built)
- [Words used on every page](#words-used-on-every-page)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
flowchart LR
    P["Your password"] -->|"slow mixing with a random salt"| K["Key"]
    O["my_photos (only read)"] -->|"pieces of 1 MB"| E["Encrypt and seal"]
    K --> E
    E -->|"new files"| R["my_photos_encrypted"]
    R -->|"same password"| D["my_photos_decrypted"]
```

Text version: password + salt → key. Original + key → encrypted copy next to it. Encrypted copy + the same
password → decrypted copy next to that. Three separate folders, and the first one is never written to.

## Reading map

Each page answers one question. Read them in order the first time.

| Page | The question it answers |
|---|---|
| [01 · How it works](01_How_It_Works.md) | What happens between pressing Encrypt and seeing "Encrypted"? |
| [02 · pywebview explained](02_pywebview_Explained.md) | How does a Python program get a window made of a web page? |
| [03 · Encryption explained](03_Encryption_Explained.md) | What are a salt, a key and a seal, and why are all three needed? |
| [04 · File format](04_File_Format.md) | What exactly is inside an .enc file? |
| [05 · Passwords and strength](05_Passwords_and_Strength.md) | How does the meter know my password is weak? |
| [06 · Safety guard rails](06_Safety_Guard_Rails.md) | How do I know Cypher will not lose or delete my files? |
| [07 · Themes and interface](07_Themes_and_Interface.md) | How do the three themes and the progress view work? |
| [08 · Troubleshooting](08_Troubleshooting.md) | Something is wrong. Where do I look first? |

For one long read instead, open [Concept & Problem Solving](../Concept%20%26%20Problem%20Solving.md).

## How every page is built

```text
the question -> short answer -> picture -> walk-through -> analogy
-> real numbers -> what can go wrong -> try it -> recap
```

- **Real numbers** come from commands that were run on the development laptop: an 8-core, 16-thread Intel
  laptop processor, Windows 11, Python 3.12.13, on 2026-12-29. Other computers will differ.
- **Try it** blocks are PowerShell commands, run from the folder that contains `pyproject.toml`.

## Words used on every page

| Word | Meaning |
|---|---|
| **plaintext** | The readable content, before encryption or after decryption. |
| **ciphertext** | The scrambled content. Without the key it looks like random bytes. |
| **key** | 32 random-looking bytes that lock and unlock. Made from your password, never saved. |
| **salt** | 16 random bytes mixed into the password. Not secret. Saved inside each encrypted file. |
| **scrypt** | The slow, memory-hungry recipe that turns password + salt into the key. |
| **AES-256-GCM** | The cipher. It scrambles a piece of data and adds a seal. |
| **seal** (tag) | 16 bytes that only fit if nothing was changed. |
| **header** | The first 76 bytes of an encrypted file: settings, salt and a password check. |
| **chunk** | One piece of a file, up to 1 MB, encrypted on its own. |

## Try it

```powershell
uv sync
uv run cypher
```

The first command installs what Cypher needs. The second opens the window.

## Recap

- Cypher always makes a new copy. The original is only read.
- Your password is never saved. The salt is, inside each encrypted file.
- Forgetting the password means losing the encrypted data. There is no way around it.

**Explain it back:** Why is it fine for the salt to be visible, but not the key?

Next: [01 · How it works](01_How_It_Works.md)
