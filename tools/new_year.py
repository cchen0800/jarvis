#!/usr/bin/env python3
"""Writes the New Year countdown and its practice copy.

  python3 tools/new_year.py

tools/new_year.html is the page. The TVs serve only files named in a short
list, so each theme is one whole file: this writes the real one and the
practice one to design/screensavers/. The practice is only the last 20
seconds and 40 seconds of party, again every minute (Chris, 2026-12-31: "why
didnt you make it just count down from like 20 for the test"). Its numbers
are the same as EVERY_S and PARTY_PRACTICE_S in homectl/newyear.py.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "99-new-year": {"NAME": "New Year", "PRACTICE": "false", "EVERY": "300", "PARTY": "120", "HEAVY": "41"},
    # HEAVY: a moment with a full sky, for the page's own speed test. It has to be inside the party.
    "99-new-year-practice": {"NAME": "New Year practice", "PRACTICE": "true", "EVERY": "60", "PARTY": "40", "HEAVY": "31"},
}


def pages() -> dict[str, str]:
    text = (ROOT / "tools" / "new_year.html").read_text()
    out = {}
    for tid, words in PAGES.items():
        page = text.replace("{{ID}}", tid)
        for key, word in words.items():
            page = page.replace("{{%s}}" % key, word)
        out[tid] = page
    return out


if __name__ == "__main__":
    for tid, text in pages().items():
        (ROOT / "design" / "screensavers" / f"{tid}.html").write_text(text)
        print(tid)
