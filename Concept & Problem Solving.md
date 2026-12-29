# Concept & Problem Solving: How Cypher Locks a File With a Password

> This document explains, from first principles, how this project solves the problem
> **"keep my files private with nothing but a password"**. It uses the **Feynman technique**: explain it simply
> enough that you could teach it to someone else, with an everyday picture before the technical detail. It covers:
>
> - what the problem really is, broken into small pieces
> - which tool solves each piece, and why that one
> - how the code is structured and how data flows through it
> - what you need to learn to build something like this yourself
>
> **Goal:** after reading this, you can explain the whole program in your own words.

## Index

- [Introduction](#introduction)
- [The problem from first principles](#the-problem-from-first-principles)
- [The toolbox](#the-toolbox)
- [Bits bytes and XOR](#bits-bytes-and-xor)
- [From XOR to AES](#from-xor-to-aes)
- [Turning a password into a key](#turning-a-password-into-a-key)
- [Why there is a salt](#why-there-is-a-salt)
- [Noticing changes](#noticing-changes)
- [Files larger than memory](#files-larger-than-memory)
- [Designing the file format](#designing-the-file-format)
- [Architecture and data flow](#architecture-and-data-flow)
- [Doing two things at once](#doing-two-things-at-once)
- [Never losing a file](#never-losing-a-file)
- [Lessons from the notebook](#lessons-from-the-notebook)
- [Walking through the code](#walking-through-the-code)
- [Design decisions and trade-offs](#design-decisions-and-trade-offs)
- [Testing a program that must not fail](#testing-a-program-that-must-not-fail)
- [Concepts to learn](#concepts-to-learn)
- [A suggested learning path](#a-suggested-learning-path)
- [One paragraph summary](#one-paragraph-summary)

---

## Introduction

Strip away all the code, and the problem is this:

> **I have a file. Only someone who knows my password should be able to read it.**

Everything in this repository answers one of five questions:

```text
  "What did the user give me, and is it safe?"     -> src/cypher/scan.py
  "Is this password any good?"                      -> src/cypher/strength.py
  "How do I scramble bytes so only we can undo it?" -> src/cypher/crypto.py
  "How do I do that to 10,000 files safely?"        -> src/cypher/jobs.py
  "How do I show it nicely?"                        -> src/cypher/gui/
```

If you understand the five questions, you understand the project. The rest is detail.

---

## The problem from first principles

Start from what must be true, not from which libraries exist.

**Truth 1: A file is only a row of numbers.** A photo, a song and a zip archive are all bytes, numbers from 0 to
255. So one method that scrambles numbers works for every kind of file.

**Truth 2: Scrambling must be reversible, but only with a secret.** That needs a rule everybody may know and a key
nobody else knows. If the rule itself had to be secret, one leak would ruin everything.

**Truth 3: People cannot remember good keys.** A key is 32 random bytes. People remember `pizza123`. Something has
to bridge that gap, and it must not make guessing easy.

**Truth 4: The attacker has a copy and unlimited time.** A website can block someone after ten wrong passwords. A
file cannot. The only defence is to make each guess expensive.

**Truth 5: Hidden is not the same as unchanged.** Someone may flip bits without being able to read them. We want to
notice.

**Truth 6: A tool that loses files is worse than no tool.** Whatever happens, the original must survive.

Together they give the pipeline:

```text
+----------+    +----------+    +-----------+    +-----------+    +-----------+
| 1. LOOK  | -> | 2. ASK   | -> | 3. DERIVE | -> | 4. SEAL   | -> | 5. PUBLISH|
| file or  |    | password |    | password  |    | encrypt   |    | check,    |
| folder?  |    | strength |    | + salt    |    | chunk by  |    | then give |
| safe?    |    | size ok? |    | -> key    |    | chunk     |    | real name |
+----------+    +----------+    +-----------+    +-----------+    +-----------+
```

---

## The toolbox

Each tool was chosen for one piece of the problem.

| Need | Tool | What it gives us |
|---|---|---|
| Cipher and key derivation | [`cryptography`](https://cryptography.io/) | AES-256-GCM, scrypt, HKDF, and Fernet for the notebook's files |
| True randomness | `os.urandom`, `secrets` | Random bytes from Windows, fit for keys. The `random` module is not |
| Judging passwords | [`zxcvbn`](https://github.com/dropbox/zxcvbn) | Estimates guesses the way an attacker works |
| The window | [`pywebview`](https://pywebview.flowrl.com/) | A desktop window with a web page inside, connected to Python |
| Working in the background | `threading` | The window stays responsive during a long job |
| Packing a header | `struct` | Turns numbers into an exact byte layout, and back |
| Paths and disk space | `pathlib`, `os`, `shutil` | Walking folders, free space, safe renaming |
| Running and installing | [`uv`](https://docs.astral.sh/uv/) | One command to install, one to start |

**The pattern to notice:** we did not write a cipher. The most important rule of cryptography is *do not invent your
own*. Our work is to put trusted pieces together correctly, and to be careful with files.

---

## Bits bytes and XOR

A **bit** is 0 or 1. Eight bits are a **byte**. The letter `A` is the number 65, which is `01000001`.

The basic operation of encryption is **XOR**: compare two bits, and answer 1 if they differ.

```text
   letter A     0 1 0 0 0 0 0 1
   key byte     1 0 1 1 0 1 1 0
   -------------------------------  XOR
   scrambled    1 1 1 1 0 1 1 1
   key byte     1 0 1 1 0 1 1 0
   -------------------------------  XOR again
   letter A     0 1 0 0 0 0 0 1
```

Doing it twice with the same key gives back the original. That is encryption and decryption in one operation. Try
it:

```powershell
uv run python -c "key = 0b10110110; s = ord('A') ^ key; print(s, chr(s ^ key))"
```

If the key is truly random, as long as the message and used only once, this is unbreakable. It is called a
**one-time pad**. The catch: for a 1 GB file you would need a 1 GB key.

---

## From XOR to AES

**AES** solves the catch. It takes a short key of 32 bytes and a counter, and turns them into an endless row of
bytes that looks random. The file is XORed with that row.

```text
   key + counter 0  --AES-->  random-looking block 0  --XOR-- file bytes  0 to 15
   key + counter 1  --AES-->  random-looking block 1  --XOR-- file bytes 16 to 31
   key + counter 2  --AES-->  random-looking block 2  --XOR-- file bytes 32 to 47
```

Inside, AES repeats a few simple steps 14 times: replace every byte using a table, shift rows, mix columns, XOR with
a part of the key. After that, changing one input bit changes about half of the output bits.

**The one rule you must not break:** never use the same key with the same counter twice. If you do, the two random
rows are equal and cancel each other out, and both files start to leak. This is why Cypher gives every file its own
key and every chunk its own number.

---

## Turning a password into a key

Imagine a door that opens for the right word. A guard who answers at once lets a visitor try a thousand words a
minute. A guard who first walks around the building allows only a few. You try once, so you hardly notice.

A **key derivation function** is that walk. There are two generations:

| | PBKDF2 (the notebook) | scrypt (Cypher) |
|---|---|---|
| Slow because of | Many rounds of hashing | Many steps **and** 128 MB of memory |
| On a graphics card | Thousands of guesses side by side | Each guess needs its own 128 MB |

On the development laptop, scrypt with these settings takes 0.25 s. Details are in
[03 · Encryption explained](Docs/03_Encryption_Explained.md#why-a-password-is-not-a-key).

This makes a decent password much stronger. It does not rescue a bad one: `password123` is among the first guesses.
So there is also a [strength meter](Docs/05_Passwords_and_Strength.md).

---

## Why there is a salt

Without a salt, the same password always gives the same key. Somebody could prepare the keys of a billion passwords
once and use the list against everybody.

The **salt** is 16 random bytes mixed into the password. It is not secret. Its job is to be different every time, so
that prepared lists are useless.

```text
   "pizza123" + salt 7f3a...  -> scrypt -> key A
   "pizza123" + salt 09c1...  -> scrypt -> key B      same password, unrelated keys
```

The salt is needed again for decrypting. So the question is where to keep it. The notebook used `salt.txt` in the
encrypted folder. Cypher puts it into every file. The reasons are in
[04 · File format](Docs/04_File_Format.md#why-the-salt-moved-into-the-header).

---

## Noticing changes

With XOR, flipping a bit in the scrambled file flips the same bit in the readable file. An attacker can change
things without reading them.

The answer is a **seal**, properly called an authentication tag: 16 bytes calculated from the ciphertext and the key.
Change anything, and the seal no longer fits. Without the key, nobody can calculate a new one. AES-**GCM** is AES
with such a seal built in.

It helps against accidents too. If a disk or a download damages a file, Cypher says so. It never hands you a broken
photo and calls it decrypted.

---

## Files larger than memory

`f.read()` loads everything. For a 10 GB video that fails. The solution is to work in **chunks** of 1 MB: read,
encrypt, write, repeat.

But now there are many seals, and each covers only its own chunk. Somebody could swap two chunks, or leave out the
last ones, and every remaining seal would still fit. So each chunk is encrypted together with two facts:

1. its position: 0, 1, 2, ...
2. whether it is the last one

```text
   chunk 0   number 0, not last   seal
   chunk 1   number 1, not last   seal
   chunk 2   number 2, LAST       seal      cut this one off, and chunk 1 claims to be last: refused
```

This idea is called **STREAM**. It is used by several modern encryption tools.

---

## Designing the file format

A format is a promise to the future: what is written today must open in ten years. Three habits help:

- **Begin with a name.** The first six bytes are `CYPHER`. The program recognises its files even after renaming.
- **Add a version number.** A later format can be different, and today's program can say "I am too old for this"
  instead of failing strangely.
- **Write down the settings.** The scrypt settings are stored in the file. Later versions may use stronger ones, and
  old files still open.

The complete layout is in [04 · File format](Docs/04_File_Format.md#the-header-byte-by-byte).

---

## Architecture and data flow

```mermaid
flowchart TD
    U["You"] --> W["Window: HTML, CSS, JavaScript"]
    W -->|"path"| A["gui/api.py: the only door"]
    A -->|"look"| S["scan.py"]
    A -->|"rate"| T["strength.py"]
    A -->|"start"| J["jobs.py: background thread"]
    J -->|"bytes"| C["crypto.py"]
    J -->|"read only"| O["Original"]
    J -->|"new files"| N["Result next to it"]
    W -.->|"how far?"| A
```

Text version: the window talks only to `gui/api.py`. That asks `scan.py` what a path is, `strength.py` how good a
password is, and starts a job in `jobs.py`. The job reads the original, sends the bytes through `crypto.py` and
writes the result next to it. The window keeps asking how far it is.

The arrows point in one direction. `crypto.py` knows nothing about files or windows, so it can be tested alone.
`jobs.py` knows nothing about the window, so a command line version could use it unchanged.

---

## Doing two things at once

Encrypting a large folder takes minutes. If the window waited, Windows would call it "not responding".

So the job runs on a second **thread**. Two threads share the same memory, which brings two problems:

- **Reading half-updated numbers.** A **lock** makes sure that only one thread touches the progress numbers at a time.
- **Stopping.** You cannot safely kill a thread. Instead, the window raises a flag (`threading.Event`), and the job
  looks at it after every chunk. It then stops at a moment where it can tidy up.

---

## Never losing a file

Most of the work in this project is not cryptography. It is making sure that nothing bad happens to your files.

| Danger | Answer |
|---|---|
| The original gets damaged | It is only opened for reading |
| An older result is overwritten | A new name, and a rename that fails if the name is taken |
| A half-written file looks finished | Temporary name until it is complete and checked |
| A half-finished folder looks finished | "(incomplete)" in its name until the end |
| Cleaning up removes the wrong file | One delete function, which only accepts this job's own temporary files |
| A wrong password creates junk | The password is tried first |
| A power cut right after "done" | Windows is told to write the data to the disk before the rename |

Each line is explained in [06 · Safety guard rails](Docs/06_Safety_Guard_Rails.md).

---

## Lessons from the notebook

`Cypher.ipynb` is where this began, and its idea was right: PBKDF2, a random salt, a proper cipher, folders kept in
shape. Turning it into a program showed what still had to change:

| In the notebook | What could happen | Now |
|---|---|---|
| Failed files are copied unencrypted, and counted as successful | You believe that a readable file is encrypted | Listed as failed, folder marked incomplete |
| "Keep source files?" can be answered with no | Originals are deleted, even if the result is bad | The option does not exist |
| An existing output folder is reused | Old and new files are mixed, older ones overwritten | Always a new name |
| `name.replace("_encrypted", "")` | Changes the name in the wrong place: `my_encrypted_notes_encrypted` | Only removed at the end |
| Whole file in memory | Large videos fail | Chunks of 1 MB |
| Default password `369` | Everybody knows it | No default, and a strength meter |
| Empty folders are skipped | The decrypted copy is not the same | Kept |

This is normal. The first version proves that the idea works. The second version asks "what if?"

---

## Walking through the code

Read the files in this order. Each needs only the ones before it.

1. **[crypto.py](src/cypher/crypto.py)**: bytes in, bytes out. Start with the comment at the top, then
   `encrypt_stream` and `decrypt_stream`. They mirror each other. Both read one chunk ahead, because only then do they
   know whether the current chunk is the last.
2. **[scan.py](src/cypher/scan.py)**: `inspect()` returns an `Inspection`, a complete description of what is there.
   `check()` decides whether work may start.
3. **[strength.py](src/cypher/strength.py)**: a short layer on top of zxcvbn.
4. **[jobs.py](src/cypher/jobs.py)**: read the five rules at the top, then `_transform()`. It is the heart of the
   program: open, encrypt, compare, rename, and tidy up if anything fails.
5. **[gui/api.py](src/cypher/gui/api.py)**: every public method is a button or a question in the window.
6. **[gui/web/app.js](src/cypher/gui/web/app.js)**: `showReady`, `askPassword`, `watchJob` and `showResult` are the
   four screens.

---

## Design decisions and trade-offs

| Decision | Alternative | Why |
|---|---|---|
| Salt in every file | `salt.txt` in the folder | Nothing to lose, and single files can be moved. Costs 16 bytes per file |
| One output file per input file | One big container | You can take out one file. Names and sizes stay visible |
| scrypt | Argon2id | Both are good. scrypt has been in the library for many years and runs everywhere |
| Check on by default | Off | You may delete the original afterwards. About a third more time for a 1 GB file |
| The window asks for progress | Python pushes it | Thousands of tiny files cannot flood the window |
| pywebview | Tkinter, Qt, Electron | A modern look with plain HTML, and no second browser to install |
| No delete option at all | A checkbox | A tool that cannot delete cannot delete by mistake |

---

## Testing a program that must not fail

"I tried it and it worked" says nothing about the day the disk is full. Tests create that day on purpose:

- Encrypt a folder, decrypt it, and compare every byte.
- Flip one bit, cut off the end, swap two chunks: each must be refused.
- Pretend that the disk is full, or that it wrote a wrong byte.
- Let the original change while it is being read.
- Build a folder exactly as the notebook did, and open it.

A good test names the mistake it would catch. All tests work in `.test_tmp` inside this repository, so they can never
touch your own files:

```powershell
uv run pytest
```

---

## Concepts to learn

| Concept | Why it matters here | Where to see it |
|---|---|---|
| Bytes and files in binary mode | Everything is bytes | `crypto.py` |
| Hash functions | Fingerprints for the check | `_check_result` in `jobs.py` |
| Key derivation and salts | From password to key | `_derive` in `crypto.py` |
| Authenticated encryption | Secret and unchanged | `encrypt_stream` |
| Binary formats with `struct` | The header | `read_header` |
| Threads, locks and events | Working in the background | `Job` in `jobs.py` |
| Atomic rename | All or nothing | `publish` in `jobs.py` |
| Promises and `await` | Talking to Python from the page | `app.js` |
| Tests with `pytest` | Proof instead of hope | [tests](tests) |

---

## A suggested learning path

1. **Copy a file in chunks.** Open one file with `"rb"` and another with `"xb"`, and copy 1 MB at a time.
2. **XOR it with one byte** while copying. Run it twice and get the original back. You have built a toy cipher. Never
   use it for anything real.
3. **Replace the toy** with `AESGCM` from `cryptography`, for one small file and a random key.
4. **Add the password**: a salt, scrypt, and a header that stores the salt.
5. **Break it.** Change a byte in the result and watch the seal fail.
6. **Handle a folder.** Then ask what happens if file 7 of 10 fails.
7. **Add a window** with pywebview: one button, one Python function, one answer.
8. **Read** [Crypto 101](https://www.crypto101.io/), a free introductory course, to understand why each step is there.

---

## One paragraph summary

Cypher looks at what you give it and refuses anything risky. It stirs your password with a pinch of randomness, the
salt, in a slow and memory-hungry way, so that guessing is expensive, and gets a key. It cuts each file into pieces,
scrambles every piece with a key that is used for this file only, and puts a seal on each, numbered so that none can
be moved or removed. The salt travels at the front of every file, so only the password is missing. Each result gets
its real name after it has been read back and compared, and your original is never touched. If you can explain why
each of these sentences is needed, you understand the project.

Continue with: [Docs · Start here](Docs/00_Start_Here.md)
