# 02 · pywebview explained: a web page that can run Python

> Prerequisites: [01 · How it works](01_How_It_Works.md).

**The question:** How does a Python program get a modern window, and how do the two halves talk?

**The short answer:** pywebview opens a normal Windows window and puts a browser view in it. The page draws the
interface; Python does the encryption. The page calls Python functions as if they were JavaScript.

## Index

- [The picture](#the-picture)
- [Walk-through](#walk-through)
- [From the page to Python](#from-the-page-to-python)
- [From Python to the page](#from-python-to-the-page)
- [Why the page asks for progress](#why-the-page-asks-for-progress)
- [How drag and drop finds the real path](#how-drag-and-drop-finds-the-real-path)
- [Keeping the page locked down](#keeping-the-page-locked-down)
- [An analogy](#an-analogy)
- [What can go wrong](#what-can-go-wrong)
- [Try it](#try-it)
- [Recap](#recap)

## The picture

```mermaid
sequenceDiagram
    participant U as You
    participant J as Page (JavaScript)
    participant P as Python
    U->>J: press Encrypt
    J->>P: start(path, mode, password)
    P-->>J: ok, a job is running
    loop every 120 ms
        J->>P: job_status(events seen so far)
        P-->>J: percent, speed, finished files
    end
    J->>U: Encrypted
```

Text version: you press a button → the page calls `start` → Python answers at once and works in the background →
the page asks "how far?" about eight times a second → the page shows the result.

## Walk-through

1. **A browser engine without a browser.** Windows includes Microsoft Edge **WebView2**: the part of Edge that
   draws pages, without tabs or an address bar.
2. **pywebview** creates a window, puts WebView2 in it and loads
   [index.html](../src/cypher/gui/web/index.html) from this repository. See `create_window()` in
   [app.py](../src/cypher/gui/app.py).
3. **The bridge.** pywebview is given one Python object, `Api`. Each public method of it appears in the page as
   `window.pywebview.api.<name>()`.

## From the page to Python

```javascript
const found = await window.pywebview.api.inspect("C:\\Users\\you\\my_photos");
```

pywebview runs `Api.inspect` on a new thread and returns its dictionary as a JavaScript object. The page must
`await` it, because the answer comes later.

Everything public is reachable from the page, so every private thing in `Api` starts with an underscore. A test
in [test_api.py](../tests/test_api.py) holds the exact list of public names and fails if one is added by
accident.

## From Python to the page

Python can run a line of JavaScript with `window.evaluate_js(...)`. Cypher needs this only twice: when something
was dropped on the window, and when you try to close it during a job.

## Why the page asks for progress

Python could push every step to the page. Cypher does it the other way round: the page asks. With 10,000 tiny
files, pushing would mean 10,000 messages. Asking means about eight per second, whatever the number of files, and
a busy page can never slow the encryption down.

`job_status(since)` returns the totals plus the files finished after number `since`. Nothing is sent twice and
nothing is missed.

## How drag and drop finds the real path

A web page is not allowed to know where a dropped file is on your disk. It only sees the name. pywebview gets the
full path from WebView2 on the Python side, so the drop is handled in Python (`_on_drop`), which then tells the
page what was dropped.

## Keeping the page locked down

- A **content security policy** in `index.html` allows only files that ship with Cypher. The page cannot load
  from, or send to, another website.
- File names are placed as text, never as HTML. A file called `<b>x</b>.txt` is only a file with a silly name.
- `show_result` opens the last result. The page cannot hand it another path.

## An analogy

A restaurant. The page is the dining room, Python is the kitchen, and `Api` is the serving hatch. Guests order
through the hatch from a fixed menu and cannot walk into the kitchen.

Where the analogy breaks: both rooms are one program on your PC. No order leaves the building.

## What can go wrong

- **WebView2 is missing.** Cypher prints the install command and stops. Windows 11 includes it.
- **The page shows nothing.** Start with the developer tools, as below, and read the console.

## Try it

```powershell
$env:CYPHER_GUI_DEBUG = "1"
uv run cypher
Remove-Item Env:CYPHER_GUI_DEBUG
```

## Recap

- The page draws, Python works, `Api` is the only door between them.
- The page asks for progress, so many files cannot flood it.
- Only Python learns the full path of a dropped file.

**Explain it back:** Why is a public method in `Api` a security decision?

Next: [03 · Encryption explained](03_Encryption_Explained.md)
