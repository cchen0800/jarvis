#!/usr/bin/env python3
"""Writes the New Year countdown and its practice copy.

  python3 tools/new_year.py

tools/new_year.html is the page. The TVs serve only files named in a short
list, so each theme is one whole file: this writes the real one and the
practice one (a midnight every five minutes) to design/screensavers/.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = {"99-new-year": ("New Year", "false"), "99-new-year-practice": ("New Year practice", "true")}


def pages() -> dict[str, str]:
    text = (ROOT / "tools" / "new_year.html").read_text()
    return {tid: text.replace("{{ID}}", tid).replace("{{NAME}}", name).replace("{{PRACTICE}}", flag)
            for tid, (name, flag) in PAGES.items()}


if __name__ == "__main__":
    for tid, text in pages().items():
        (ROOT / "design" / "screensavers" / f"{tid}.html").write_text(text)
        print(tid)
