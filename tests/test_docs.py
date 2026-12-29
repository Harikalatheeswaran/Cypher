"""Every page must work on github.com and on GitHub Pages: headings linked from an index, and no dead links."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

import pytest

REPO = Path(__file__).resolve().parents[1]
PAGES = sorted([*(REPO / "Docs").glob("*.md"), REPO / "README.md", REPO / "Concept & Problem Solving.md",
                REPO / ".github" / "skills" / "THIRD_PARTY_NOTICES.md"])
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)")


def read(page: Path) -> str:
    return page.read_text(encoding="utf-8")


def prose(page: Path) -> str:
    return re.sub(r"^(```|~~~).*?^\1\s*$", "", read(page), flags=re.DOTALL | re.MULTILINE)


def headings(page: Path) -> list[str]:
    return re.findall(r"^#{2,4} (.+?)\s*$", prose(page), re.MULTILINE)


def slug(heading: str) -> str:
    return heading.lower().replace(" ", "-")


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_headings_are_plain_unique_and_in_the_index(page):
    names = headings(page)
    for name in names:
        # github.com and Jekyll build anchors differently for punctuation and leading digits. Plain words are safe.
        assert re.fullmatch(r"[A-Za-z][A-Za-z0-9]*([ -][A-Za-z0-9]+)*", name), f"unsafe heading: {name!r}"
    assert len({slug(name) for name in names}) == len(names), "two headings would share one anchor"
    assert names[0] == "Index"
    index = prose(page).split("## Index", 1)[1].split("\n## ", 1)[0]
    linked = re.findall(r"\]\(#([^)]+)\)", index)
    assert linked == [slug(name) for name in names[1:]], "the index must list every heading, in order"


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_links_lead_somewhere(page):
    for link in LINK.findall(prose(page)):
        if link.startswith(("http://", "https://", "mailto:")):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / unquote(path)).resolve() if path else page
        assert target.exists(), f"{link} does not exist"
        if anchor:
            assert anchor in {slug(name) for name in headings(target)}, f"{link} has no such heading"


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_markdown_survives_github_pages(page):
    text = read(page)
    assert len(re.findall(r"^```", text, re.MULTILINE)) % 2 == 0, "a code block is not closed"
    assert "{{" not in text and "{%" not in text, "Jekyll would try to run this"
    # GitHub Pages shows mermaid as plain code, so each diagram also needs words.
    assert text.count("```mermaid") == text.count("Text version:")
