------

```
                                 ⊱ ────────────────── {༺ ❁ ༻} ────────────────── ⊰

                                    ..|'''.|                   '||                      
                                 .|'     '  .... ... ... ...   || ..     ....  ... ..  
                                 ||          '|.  |   ||'  ||  ||' ||  .|...||  ||' '' 
                                 '|.      .   '|.|    ||    |  ||  ||  ||       ||     
                                  ''|....'     '|     ||...'  .||. ||.  '|...' .||.    
                                            .. |      ||                               
                                             ''      ''''

                                  ⊱ ────────────────── {༺ ★ ༻} ────────────────── ⊰
```

---

Encrypt files and folders with a password, in a desktop window. Drop something in, choose a password, and Cypher
saves an encrypted copy next to it. Drop the encrypted copy in, and it turns it back.

**Your originals are only read. Cypher never changes, overwrites or deletes them.**

## Index

- [Quick start](#quick-start)
- [What it does](#what-it-does)
- [Folder structure example](#folder-structure-example)
- [Using it](#using-it)
- [Guard rails](#guard-rails)
- [Good to know before you rely on it](#good-to-know-before-you-rely-on-it)
- [Folders from the notebook](#folders-from-the-notebook)
- [Documentation](#documentation)
- [Development](#development)
- [License](#license)

## Quick start

You need Windows 10 or 11 and [uv](https://docs.astral.sh/uv/).

```powershell
git clone https://github.com/Harikalatheeswaran/Cypher
cd Cypher
uv sync
uv run cypher
```

To open the window with something already chosen, add its path:

```powershell
uv run cypher C:\Users\you\Documents\my_photos
```

## What it does

- **Files and folders.** It detects which one you gave it, and whether it is already encrypted.
- **Every file type.** PDF, images, MP3, video, .zip, .7z: to Cypher they are all bytes.
- **Large files.** It works in pieces of 1 MB. A 1 GB file used about 33 MB of memory in our test.
- **Live progress.** Percentage, speed, time left, and every file as it finishes. You can stop at any time.
- **Password meter.** Shows how strong the password is and what would improve it, or makes a strong one for you.
- **Three themes.** Dark (default), Light and Joker.
- **Strong, standard cryptography.** AES-256-GCM with a key made by scrypt.

## Folder structure example

```text
Documents/
├── my_photos/                     the original, untouched
│   ├── vacation.jpg
│   ├── notes.txt
│   └── budget.xlsx
├── my_photos_encrypted/           after Encrypt
│   ├── vacation.jpg.enc
│   ├── notes.txt.enc
│   └── budget.xlsx.enc
└── my_photos_decrypted/           after Decrypt
    ├── vacation.jpg
    ├── notes.txt
    └── budget.xlsx
```

There is no `salt.txt`. The salt is inside each encrypted file, so it cannot get lost, and a single file can be moved
anywhere and still be opened.

A single file `report.pdf` becomes `report.pdf.enc`, and later `report_decrypted.pdf`, in the same folder.

## Using it

1. Drop a file or folder on the window, choose it with a button, or paste its path.
2. Look at the plan: what will be done, and the name of the result.
3. Press **Encrypt** or **Decrypt** and enter the password.
4. When it is finished, press **Show in folder**.

Try decrypting once before you delete an original.

## Guard rails

- Existing files are never overwritten. The result gets a new name, such as `my_photos_encrypted (2)`.
- Above 500 MB, Cypher asks whether you really want to encrypt that much.
- It checks the free disk space before it starts.
- Every encrypted file is read back and compared with the original. You can switch this off.
- If something fails or you stop, the folder keeps `(incomplete)` in its name.
- A wrong password creates nothing. A damaged file is reported, not decrypted into garbage.
- Drives, your whole user folder, Windows and Program Files are refused.

How each of these works, and which test proves it: [Safety guard rails](Docs/06_Safety_Guard_Rails.md).

## Good to know before you rely on it

- **A forgotten password cannot be recovered.** Use a password manager.
- **File names, folder names, dates and sizes stay visible.** Zip the folder first if they are private.
- **The original stays readable** until you delete it yourself.
- Cypher uses well-known building blocks, but it has not been audited by a security expert.

## Folders from the notebook

Folders encrypted with `Cypher.ipynb` can still be decrypted. Keep `salt.txt` in the folder and use the same password.
The notebook stays in this repository as a reference.

## Documentation

- [Concept & Problem Solving](Concept%20%26%20Problem%20Solving.md): the whole idea, from first principles
- [Docs](Docs/00_Start_Here.md): one page per question, from the file format to troubleshooting

## Development

```powershell
uv run pytest
```

The tests create and encrypt files only in `.test_tmp`, inside this repository.

| Folder | Content |
|---|---|
| [src/cypher](src/cypher) | The program |
| [src/cypher/gui/web](src/cypher/gui/web) | The window: HTML, CSS, JavaScript |
| [tests](tests) | Tests, including one for the links in these documents |
| [Docs](Docs) | The documentation |
| [.github/skills](.github/skills/THIRD_PARTY_NOTICES.md) | Skills for AI coding agents, with their sources and licences |

## License

MIT. See [LICENSE](LICENSE).
