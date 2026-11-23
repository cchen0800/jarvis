"""Copy design/screensavers/letters.js into every word theme page.

The word themes (2026-11-22) share one letter engine, letters.js. Both TVs'
servers serve only named theme files, and the living room PC's server.mjs
changes only by hand. So each page carries its own copy of letters.js, the
way the Future themes carry future.js. Edit letters.js, then run:

    .venv/bin/python tools/letter_themes.py

A page takes part when it holds <script data-from="letters.js">...</script>
or <script src="letters.js"></script>.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
SOURCE = THEMES / "letters.js"
BLOCK = re.compile(r'<script (?:src="letters\.js">|data-from="letters\.js">.*?)</script>', re.S)


def inline(page: str, code: str) -> str:
    """The page with its letters.js block set to code."""
    return BLOCK.sub(lambda _: '<script data-from="letters.js">\n' + code.rstrip() + "\n</script>", page, count=1)


def pages() -> list[Path]:
    """Every theme page that loads the letter engine."""
    return [p for p in sorted(THEMES.glob("[0-9][0-9]-*.html")) if BLOCK.search(p.read_text())]


def main() -> None:
    code = SOURCE.read_text()
    for page in pages():
        text = page.read_text()
        new = inline(text, code)
        if new != text:
            page.write_text(new)
            print("wrote", page.name)


if __name__ == "__main__":
    main()
