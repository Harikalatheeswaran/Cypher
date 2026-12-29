from __future__ import annotations

import re
from pathlib import Path

import pytest

from cypher.gui.api import Api
from cypher.gui.app import BACKGROUNDS, WEB_DIR
from cypher.settings import THEMES

HTML = (WEB_DIR / "index.html").read_text(encoding="utf-8")
JS = (WEB_DIR / "app.js").read_text(encoding="utf-8")
CSS = (WEB_DIR / "style.css").read_text(encoding="utf-8")


def themes() -> dict[str, dict[str, str]]:
    text = (WEB_DIR / "themes.css").read_text(encoding="utf-8")
    return {
        name: dict(re.findall(r"--([\w-]+):\s*([^;]+);", body))
        for name, body in re.findall(r':root\[data-theme="(\w+)"\]\s*\{(.*?)\}', text, re.DOTALL)
    }


def luminance(colour: str) -> float:
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("name", THEMES)
def test_text_is_readable_in_every_theme(name):
    theme = themes()[name]
    pairs = [(front, back) for front in ("text", "muted", "danger", "ok", "warn", "cipher")
             for back in ("bg", "surface", "surface-2")] + [("on-accent", "accent")]
    for front, back in pairs:
        assert contrast(theme[front], theme[back]) >= 4.5, f"{front} on {back} in {name}"


def test_themes_define_every_colour_the_page_uses():
    defined = themes()
    assert set(defined) == set(THEMES) == set(BACKGROUNDS)
    used = set(re.findall(r"var\(--([\w-]+)\)", CSS)) - {"font-ui", "font-mono", "ease", "strength"}
    for name, theme in defined.items():
        assert used <= set(theme), f"missing in {name}: {used - set(theme)}"
        assert theme["bg"] == BACKGROUNDS[name], "the window would flash another colour while it opens"


def test_page_and_script_agree():
    ids = set(re.findall(r'\bid="([\w-]+)"', HTML))
    assert set(re.findall(r'\$\("([\w-]+)"\)', JS)) <= ids
    for method in re.findall(r'\bcall\("(\w+)"', JS) + re.findall(r'choose\("(\w+)"\)', JS):
        assert hasattr(Api, method), method


def test_page_loads_nothing_from_the_internet():
    assert not re.search(r"https?://", HTML + JS + CSS + (WEB_DIR / "themes.css").read_text(encoding="utf-8"))
    assert "innerHTML" not in JS, "file names must never be parsed as HTML"
