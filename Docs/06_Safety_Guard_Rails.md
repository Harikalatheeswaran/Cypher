# 06 · Safety guard rails: how Cypher avoids losing your files

> Prerequisites: [01 · How it works](01_How_It_Works.md).

**The question:** How do I know that Cypher will not delete, overwrite or damage something?

**The short answer:** It opens originals for reading only, it never reuses a name that exists, and there is one
single place in the code that removes a file. That place only accepts Cypher's own temporary files.

## Index

- [The picture](#the-picture)
- [The promises and what keeps them](#the-promises-and-what-keeps-them)
- [Names that are never reused](#names-that-are-never-reused)
- [The one place that deletes](#the-one-place-that-deletes)
- [The incomplete mark](#the-incomplete-mark)
- [Places Cypher refuses](#places-cypher-refuses)
- [The question above 500 MB](#the-question-above-500-mb)
- [The check after encrypting](#the-check-after-encrypting)
- [An analogy](#an-analogy)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
stateDiagram-v2
    [*] --> Temporary: create .cypher-part
    Temporary --> Checked: complete and identical
    Temporary --> Removed: error or Stop
    Checked --> Final: rename, only if the name is free
    Final --> [*]
    Removed --> [*]
```

Text version: every result starts as a temporary file. Either it is complete, checked and renamed, or it is
removed. Your original does not appear in this picture, because nothing ever happens to it.

## The promises and what keeps them

Each promise has a test that fails if the promise is broken.

| Promise | Kept by | Tested in |
|---|---|---|
| Originals are never changed | Opened with `"rb"`, read-only | [test_jobs.py](../tests/test_jobs.py), whole folder compared before and after |
| Nothing is deleted | One guarded `unlink` in [jobs.py](../src/cypher/jobs.py) | A test that searches all the code for deleting functions |
| Nothing is overwritten | `free_path()` and `publish()` | Tests with existing files and folders |
| Damaged data never looks fine | Seals, and the temporary name | [test_crypto.py](../tests/test_crypto.py) |
| A wrong password creates nothing | Password tried before the first write | [test_jobs.py](../tests/test_jobs.py) |

## Names that are never reused

If `my_photos_encrypted` exists, the result is called `my_photos_encrypted (2)`. For files, `report.pdf.enc` becomes
`report (2).pdf.enc`.

A name could also be taken in the short time between choosing and using it. So the final rename is the kind that
fails when the target exists, instead of replacing it.

## The one place that deletes

When a file fails or you press Stop, its unfinished temporary file is removed, because an unfinished file is useless
and may contain decrypted data. `_discard()` refuses unless both are true:

1. this job created the file itself, in this run;
2. the name ends in `.cypher-part`.

There is no option to delete originals. The notebook had one. Removing originals is your decision, made in Explorer.

## The incomplete mark

A folder is created as `my_photos_encrypted (incomplete)`. The mark goes away only when every file succeeded. It
stays if a file failed, if you pressed Stop, or if the PC lost power.

The rule for you is simple: **never delete an original while the result says (incomplete).**

## Places Cypher refuses

| Place | Why |
|---|---|
| A whole drive, such as `C:\` | Almost always a mistake, and there is no "next to it" for the result |
| Your whole user folder, or a folder above it | Contains the settings of every program |
| Windows, Program Files, ProgramData | Not your files, and a copy of them is useless |
| A link to another place | It is unclear which of the two you mean |

Links inside a folder are not followed. They are counted and mentioned before you start, because a link can lead
anywhere, even back into the same folder.

## The question above 500 MB

Above 500 MB, counted like Explorer does (1 MB = 1,048,576 bytes), Cypher asks whether you really want this. Not
because it is dangerous, but because it takes time and the disk needs the same space again.

The free space is checked separately, for every size: size of the result plus 50 MB in reserve.

## The check after encrypting

With "Check every file after encrypting" on, Cypher reads each finished file again, decrypts it in memory and
compares its SHA-256 **fingerprint** with that of the original. For a 1 GB file this took 4.3 s instead of 3.2 s.

It proves that the file can be decrypted with this password. It does not prove that the disk will still be healthy
next year, so keep a backup.

## An analogy

A surgeon's checklist. No single line is clever. Together they make the common mistakes very hard to make.

## What can go wrong

- **A virus scanner holds the new folder.** The final rename is tried for about three seconds. If it still fails,
  the folder keeps `(incomplete)` and Cypher tells you that every file did succeed.
- **The original changes while it is read**, for example a log file. It is reported as failed, because the result
  would be a mixture of old and new.
- **Power loss.** You may find a `.cypher-part` file afterwards. It is safe to delete by hand.

## Try it

Run the tests. They encrypt small files in `.test_tmp`, inside this repository and nowhere else:

```powershell
uv run pytest
```

## Recap

- Read-only originals, new names only, one guarded delete.
- "(incomplete)" means the result cannot replace the original.
- Every promise on this page has a test.

**Explain it back:** Why is choosing a free name not enough to prevent overwriting?

Next: [07 · Themes and interface](07_Themes_and_Interface.md)
