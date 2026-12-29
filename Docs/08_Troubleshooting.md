# 08 · Troubleshooting

> Prerequisites: none.

**The question:** Something is wrong. Where do I look first?

**The short answer:** Find the message you see below. In every case your original is still where it was.

## Index

- [The window does not open](#the-window-does-not-open)
- [The password does not work](#the-password-does-not-work)
- [The file is damaged](#the-file-is-damaged)
- [The result says incomplete](#the-result-says-incomplete)
- [Cypher refuses the folder](#cypher-refuses-the-folder)
- [Decrypt cannot be selected](#decrypt-cannot-be-selected)
- [Folders from the notebook](#folders-from-the-notebook)
- [It is slow](#it-is-slow)
- [Drag and drop does nothing](#drag-and-drop-does-nothing)
- [Leftover temporary files](#leftover-temporary-files)
- [Reporting a problem](#reporting-a-problem)

## The window does not open

Start it from PowerShell and read the message:

```powershell
uv run cypher
```

If WebView2 is missing, install it and try again:

```powershell
winget install --id Microsoft.EdgeWebView2Runtime -e
```

If a package is missing, run `uv sync` first.

## The password does not work

"That password does not open this" means the password is wrong. It never means that the file is damaged. Check:

- Caps Lock and the keyboard layout. On another layout, `z` and `y` or `@` and `"` may be swapped.
- Press **Show** and read what you typed.
- A space at the start or the end counts as a character.
- Files from different runs can have different passwords.

If you have forgotten it, nobody can recover the file. That is what encryption means.

## The file is damaged

"The file is damaged or was changed after it was encrypted" means the password is right, but the content is not
what Cypher wrote. The usual reasons are an interrupted copy, a sync conflict or a failing disk. Copy the file
again from where it came from. Other files in the folder are not affected.

## The result says incomplete

Not everything succeeded, or the job was stopped. The window lists each problem with its reason. Fix the reason,
for example by closing the program that has the file open, and run it again. Then delete the incomplete folder
yourself. Do not delete the original before that.

## Cypher refuses the folder

Drives, your whole user folder and system folders are refused. Choose a folder inside. The full list with reasons
is in [06 · Safety guard rails](06_Safety_Guard_Rails.md#places-cypher-refuses).

## Decrypt cannot be selected

Cypher found nothing here that it can decrypt. In a folder it looks at names ending in `.enc`. If you renamed the
files inside the folder, add `.enc` again. A single renamed file is recognised without it.

## Folders from the notebook

They need their `salt.txt`, in the same folder as the files or in a folder above. The very first notebook version
wrote `salt.txt` to the folder where the notebook ran, not to the encrypted folder. Copy it into the encrypted
folder.

If one file fails and the others work, the notebook may have copied it without encrypting it. It did that when
encryption failed. Open the file directly, without `.enc`.

## It is slow

- Thousands of small files take longer than one large file of the same size. Put them in a .zip first.
- The check after encrypting reads everything a second time. You can switch it off.
- Network drives and USB sticks are usually slower than the encryption.

## Drag and drop does nothing

Windows blocks dropping from a normal window onto a program started as administrator. Start Cypher normally, or
paste the path into the window. Drop one file or folder at a time.

## Leftover temporary files

After a crash or a power cut you may find a file ending in `.cypher-part`. If Cypher is not running, you can delete
it.

## Reporting a problem

Include the message from the window, your Windows version and the version from the About tab. Never include a
password or a private file.

Back to: [00 · Start here](00_Start_Here.md)
