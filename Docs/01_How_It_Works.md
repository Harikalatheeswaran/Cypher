# 01 · How it works: from a dropped folder to an encrypted copy

> Prerequisites: [00 · Start here](00_Start_Here.md) (the word list).

**The question:** What happens between dropping a folder and seeing "Encrypted"?

**The short answer:** Cypher looks first, asks second and writes last. Nothing is created until the path is
judged safe, the password is accepted and there is enough disk space.

## Index

- [The picture](#the-picture)
- [Step one looking](#step-one-looking)
- [Step two asking](#step-two-asking)
- [Step three working](#step-three-working)
- [How decrypting differs](#how-decrypting-differs)
- [Which file does what](#which-file-does-what)
- [An analogy](#an-analogy)
- [Real numbers](#real-numbers)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
flowchart TD
    A["Path: dropped, picked or pasted"] --> B["Look: file or folder, size, already encrypted?"]
    B -->|"system folder, link, missing"| X["Refuse and say why"]
    B --> C["Show the plan"]
    C -->|"over 500 MB"| D["Ask: really?"]
    C --> E["Ask for the password"]
    D --> E
    E --> F["Make the key"]
    F --> G["Encrypt each file under a temporary name"]
    G --> H["Read it back and compare"]
    H --> I["Give it its real name"]
    I --> J["All good: remove the incomplete mark from the folder"]
```

Text version: path → look → (refuse, or show the plan) → size question if large → password → key → for each
file: encrypt, check, rename → finished folder.

## Step one looking

`inspect()` in [scan.py](../src/cypher/scan.py) only reads. It works out:

1. **Is it a file or a folder?** Windows knows; Cypher asks it. You never have to say.
2. **Is it already encrypted?** For a single file, Cypher reads the first bytes. Files it made begin with the
   six letters `CYPHER`, so a renamed file is still recognised. In a folder it does this for every name ending
   in `.enc`. If it finds any, it suggests Decrypt.
3. **What kind of file is it?** Only for the label on screen. A PDF, a photo, an MP3 and a .7z archive are all
   just bytes to the cipher, so every type works, including ones that do not exist yet.
4. **Where will the result go?** Next to the source, under a name that is free.

## Step two asking

The window shows the plan: the name, the number of files, the total size and the name of the result. Then:

- Above 500 MB it asks whether you really want to encrypt that much.
- A pop-up asks for the password, shows how strong it is, and asks you to type it twice.

Python checks both rules again in `start()` in [api.py](../src/cypher/gui/api.py). The page is only the polite
version of the rule. Python is the rule.

## Step three working

[jobs.py](../src/cypher/jobs.py) runs the work on its own **thread**, a second line of work inside the same
program, so the window stays responsive. For each file it:

1. opens the original for reading only;
2. writes the encrypted version under a temporary name such as `.3f9a1c0b77de.cypher-part`;
3. makes sure the original did not change in the meantime;
4. tells Windows to put the bytes on the disk now, not later;
5. reads the result back, decrypts it in memory and compares fingerprints (you can switch this off);
6. renames it to the real name.

A crash or a power cut can only ever leave a `.cypher-part` file, never a half-written `vacation.jpg.enc` that
looks finished. The folder itself is called `my_photos_encrypted (incomplete)` until the last file succeeded.

## How decrypting differs

- The password is tried on one file before anything is created. A wrong password leaves nothing behind.
- Only encrypted files are processed. Others in the folder are counted and mentioned on screen.
- No check afterwards: decryption already proves every piece, because each one has a seal.
- A decrypted single file is called `report_decrypted.pdf`, so it cannot collide with the original.

## Which file does what

| File | Its one job |
|---|---|
| [main.py](../src/cypher/main.py) | Reads the command line and opens the window |
| [scan.py](../src/cypher/scan.py) | Looks at a path and decides whether it is safe |
| [strength.py](../src/cypher/strength.py) | Rates passwords and makes strong ones |
| [crypto.py](../src/cypher/crypto.py) | Turns bytes into other bytes. Knows nothing about folders |
| [jobs.py](../src/cypher/jobs.py) | Walks the files, reports progress, keeps the safety rules |
| [gui/api.py](../src/cypher/gui/api.py) | What the window may ask Python to do |
| [gui/app.py](../src/cypher/gui/app.py) | Creates the window |
| [gui/web](../src/cypher/gui/web) | The window itself: HTML, CSS and JavaScript |

## An analogy

A careful photocopier in a records office. It checks that you are allowed to copy this cabinet, copies each
page into code, holds the copy against the original, and only then files it. The cabinet is never emptied.

Where the analogy breaks: anyone can read a photocopy. This copy is useless without the password.

## Real numbers

| What | Measured |
|---|---|
| Making the key from the password | 0.25 s |
| 1 GB file, encrypt without the check | 3.2 s |
| 1 GB file, encrypt with the check | 4.3 s |
| 1 GB file, decrypt | 2.8 s |
| Memory used while working on the 1 GB file | about 33 MB |
| 2,000 files of 4 KB, encrypt with the check | 11 s |

Many small files are slower than one large file, because opening, flushing and renaming cost the same for a
small file as for a large one. The flush in step 4 is about 4 of those 11 seconds.

## What can go wrong

- **One file is locked by another program.** The others continue. The locked one is listed with the reason, and
  the folder keeps `(incomplete)` in its name.
- **The disk fills up.** Cypher checks the space first. If it still runs out, the job stops and says so.
- **You press Stop.** The unfinished temporary file is removed. Files already finished stay, in the folder
  marked `(incomplete)`.

## Try it

Open the window with a folder already chosen:

```powershell
uv run cypher C:\path\to\a\test\folder
```

## Recap

- Look, ask, write. Always in that order.
- A file gets its real name only after it is complete and checked.
- "(incomplete)" on a folder means: do not rely on this, and do not delete the original.

**Explain it back:** Why does Cypher write to a temporary name first?

Next: [02 · pywebview explained](02_pywebview_Explained.md)
