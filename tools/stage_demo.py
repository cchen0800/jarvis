#!/usr/bin/env python3
"""Walk the stage vocabulary, in the order the grammar says to reach for it.

This is a demonstration of *how* Burse should use the screen, not a test that
it works. Each beat is one rule from design/PRESENCE.md made visible, so the
order matters more than the content.

    .venv/bin/python tools/stage_demo.py            watch on the laptop
    .venv/bin/python tools/stage_demo.py --local    against ./dev.sh

Nothing here wakes the television or takes the input: every push carries
wake=false, so it is invisible behind whatever someone else is watching and it
is waiting on the Mini's input when Chris switches back.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

MINI = "https://mac-chen-de-marco-mini.tail929b55.ts.net"
LOCAL = "http://127.0.0.1:18130"


def post(base: str, token: str, path: str, body: dict) -> dict:
    body = dict(body)
    body.setdefault("wake", False)      # never take the television
    req = urllib.request.Request(
        f"{base}{path}", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {token}"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "{}")


BEATS = [
    ("Home. His resting face, and where everything returns to.",
     "/tv/home", {}, 4),

    ("Rung 1: noticing. A glyph that drifts costs a glance and nothing else.",
     "/tv/show", {"kind": "symbol", "glyph": "◎", "label": "noticing",
                  "motion": "drift", "hold": 5}, 5),

    ("Data, not layout. He sends the numbers; the page owns how they look.",
     "/tv/show", {"kind": "cards", "title": "while you were out", "dwell": 4,
                  "cards": [
                      {"eyebrow": "kalshi", "headline": "$1,413",
                       "body": "down $38 today"},
                      {"eyebrow": "bilt", "headline": "$430.93 due",
                       "body": "Sep 15. pay the statement, not the balance"},
                      {"eyebrow": "rehab", "headline": "4 days",
                       "body": "since the last logged session"}]}, 13),

    ("Opening a page never fills the screen. A corner he can ignore.",
     "/tv/show", {"kind": "panel", "src": "https://text.npr.org",
                  "size": "card", "at": "bottom-right"}, 6),

    ("Bigger only because he asked. Moving never reloads the page.",
     "/tv/show", {"kind": "panel", "src": "https://text.npr.org",
                  "size": "half", "at": "right"}, 6),

    ("Pointing at a thing, instead of describing where it is.",
     "/tv/mark", {"shape": "circle", "x": 0.62, "y": 0.30,
                  "w": 0.30, "h": 0.16, "label": "this one", "hold": 6}, 7),

    ("A reaction. Punctuation, not an essay.",
     "/tv/show", {"kind": "symbol", "glyph": "✓", "label": "",
                  "motion": "pop", "hold": 3}, 4),

    ("Everything he puts up comes down. Home is the protocol.",
     "/tv/home", {}, 3),
]


def main() -> int:
    local = "--local" in sys.argv
    base = LOCAL if local else MINI
    token = ""
    for line in open(".env"):
        if line.startswith("HOMECTL_TOKEN="):
            token = line.split("=", 1)[1].strip()
    if not token:
        print("no HOMECTL_TOKEN in .env")
        return 1

    print(f"driving {base}")
    print("watch:  " + (f"{base}/stage") + "\n")
    for i, (why, path, body, wait) in enumerate(BEATS, 1):
        print(f"{i}. {why}")
        try:
            out = post(base, token, path, body)
            if out.get("locked"):
                print("   (the television is locked; the stage still updated)")
        except Exception as e:
            print(f"   failed: {e}")
        time.sleep(wait)
    print("\ndone. the screen is back home.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
