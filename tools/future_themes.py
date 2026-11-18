"""Copy design/screensavers/future.js into every Future theme page.

The Future themes (2026-11-18) share one word layer, future.js. Both TVs'
servers serve only named theme files, and the living room PC's server.mjs
changes only by hand. So each page carries its own copy of future.js, the
way the Shapes carry tools/soft_shapes.js. Edit future.js, then run:

    .venv/bin/python tools/future_themes.py

A page takes part when it holds <script data-from="future.js">...</script>
or <script src="future.js"></script>.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
SOURCE = THEMES / "future.js"
BLOCK = re.compile(r'<script (?:src="future\.js">|data-from="future\.js">.*?)</script>', re.S)


def inline(page: str, code: str) -> str:
    """The page with its future.js block set to code."""
    return BLOCK.sub(lambda _: '<script data-from="future.js">\n' + code.rstrip() + "\n</script>", page, count=1)


def pages() -> list[Path]:
    """Every theme page that loads the Future word layer."""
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
