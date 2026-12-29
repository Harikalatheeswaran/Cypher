# 07 · Themes and interface: three colour sets and a moving tape

> Prerequisites: [02 · pywebview explained](02_pywebview_Explained.md) (the window shows a web page).

**The question:** How does one click recolour everything, and what do the scrambled letters mean?

**The short answer:** Every colour is a named variable, and a theme is one list of values for those names. The
letters are the progress bar: your file names turning into cipher text, or back.

## Index

- [The picture](#the-picture)
- [How a theme works](#how-a-theme-works)
- [The three themes](#the-three-themes)
- [Is the text readable](#is-the-text-readable)
- [The tape](#the-tape)
- [What the percentage counts](#what-the-percentage-counts)
- [Made for everyone](#made-for-everyone)
- [An analogy](#an-analogy)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```text
 before    budget.xlsx  notes.txt  vacation.jpg  budget.xlsx  notes.txt
 at 50 %   cC1ur+=wPCkLwYpLL2gK/K92cEmwzC5  vacation.jpg  budget.xlsx
 done      cC1ur+=wPCkLwYpLL2gK/K92cEmwzC5fngrT+GU%eh0lM85aIt+RGHlubEd8
           |<------- encrypted -------->|<------ still readable ------>|
```

## How a theme works

1. A CSS **variable** is a named value: `--accent: #7FA7FF;`. A rule uses it with `color: var(--accent);`.
2. [themes.css](../src/cypher/gui/web/themes.css) has one block per theme. All three define the same names.
3. [style.css](../src/cypher/gui/web/style.css) uses only the names. It does not know which theme is active.
4. Switching is one line of JavaScript: `document.documentElement.dataset.theme = name;`.
5. Python saves the choice in `%LOCALAPPDATA%\Cypher\settings.json`, so it is remembered.

The window itself gets the background colour of the theme before the page has loaded. Otherwise a dark theme would
flash white for a moment. A test checks that the two colours are the same.

## The three themes

| Theme | Background | Text | Buttons | Cipher text |
|---|---|---|---|---|
| Light | `#F4F6F8` | `#14171C` | `#1747C9` | `#00687A` |
| **Dark** (default) | `#000000` | `#EDEDED` | `#7FA7FF` | `#4DD0E1` |
| Joker | `#0D0A12` | `#ECE6F5` | `#39FF14` | `#00E5FF` |

Joker adds neon purple outlines, `#9D00FF`. The colours are the same as in AUTT, so the two tools look related.

## Is the text readable

**Contrast** is the ratio between the brightness of two colours, from 1:1 (invisible) to 21:1 (black on white).
The common minimum for text is 4.5:1, level AA of
[WCAG 2.2](https://www.w3.org/TR/WCAG22/#contrast-minimum). [test_web.py](../tests/test_web.py) calculates it for
every text colour on every background in all three themes.

## The tape

The characters at the top of the file list are the names of your own files. While Cypher works, they turn into
cipher text from left to right. When decrypting, cipher text turns back into names. Only the characters at the edge
flicker, because that is where the work is happening.

The tape is a picture, not data. The real encrypted bytes look different, and **file names are not encrypted**. The
list below the tape shows the true names, for example `vacation.jpg.enc`.

## What the percentage counts

It counts bytes, not files. With 99 tiny notes and one large video, counting files would jump to 99 % and then
appear to hang.

With the check switched on, every byte is counted twice, once for writing and once for reading back. The speed on
screen includes both.

## Made for everyone

- Meaning is never colour alone: the list says "Done" or "Failed", and the meter says "Weak" or "Strong".
- Everything works with the keyboard, and the focused element has a visible outline.
- If Windows is set to show no animations, the letters do not flicker.

## An analogy

A theatre with labelled light switches. The script says "night", not "blue". Change the lighting plan, and every
night scene changes at once.

## What can go wrong

- **The theme is not remembered.** The settings file could not be written. Cypher keeps working, in Dark.
- **The settings file is damaged.** Cypher ignores it and starts in Dark.

## Try it

Choose Joker in the window, close it, then:

```powershell
Get-Content "$env:LOCALAPPDATA\Cypher\settings.json"
```

## Recap

- A theme is a list of values. The page only knows the names.
- The tape is a progress bar made of your own file names.
- Progress counts bytes, so large files do not look stuck.

**Explain it back:** Why would a progress bar that counts files be misleading?

Next: [08 · Troubleshooting](08_Troubleshooting.md)
