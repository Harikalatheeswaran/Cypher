"""Opens the Cypher window: pywebview shows ``web/index.html`` with Microsoft Edge WebView2, Python does the work."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from ..settings import DEFAULT_THEME, Settings
from .api import Api

WEB_DIR = Path(__file__).resolve().parent / "web"
# The window's own colour before the page has painted, so a dark theme never flashes white.
# tests/test_web.py checks these against --bg in web/themes.css.
BACKGROUNDS = {"light": "#F4F6F8", "dark": "#000000", "joker": "#0D0A12"}
_WEBVIEW2_KEY = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def webview2_version() -> str | None:
    """The installed WebView2 Runtime, looked up where Microsoft documents it."""
    import winreg

    for hive, prefix in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"),
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
        (winreg.HKEY_CURRENT_USER, "Software"),
    ):
        try:
            with winreg.OpenKey(hive, rf"{prefix}\{_WEBVIEW2_KEY}") as key:
                version = winreg.QueryValueEx(key, "pv")[0]
        except OSError:
            continue
        if version and version != "0.0.0.0":
            return version
    return None


def create_window(api: Api, *, hidden: bool = False):
    import webview
    from webview.dom import DOMEventHandler

    window = webview.create_window(
        "Cypher",
        url=str(WEB_DIR / "index.html"),
        js_api=api,
        width=1080,
        height=740,
        min_size=(620, 600),
        background_color=BACKGROUNDS.get(api._settings.theme, BACKGROUNDS[DEFAULT_THEME]),
        text_select=True,
        hidden=hidden,
    )
    api._attach(window)

    def on_loaded() -> None:
        # Only Python learns the full path of a dropped file; a web page never does.
        window.dom.document.events.drop += DOMEventHandler(api._on_drop, prevent_default=True)

    window.events.loaded += on_loaded
    window.events.closing += api._on_closing
    return window


def run(first_path: str = "") -> int:
    if sys.platform == "win32" and webview2_version() is None:
        print(
            "Cypher needs the Microsoft Edge WebView2 Runtime, which is missing on this PC.\n"
            "Install it with: winget install --id Microsoft.EdgeWebView2Runtime -e",
            file=sys.stderr,
        )
        return 1

    import webview

    api = Api(Settings.load(), first_path=first_path)
    create_window(api)
    gui = "edgechromium" if sys.platform == "win32" else None
    try:
        webview.start(gui=gui, private_mode=True, debug=bool(os.environ.get("CYPHER_GUI_DEBUG")))
    finally:
        api._shutdown()
    return 0
