"""Bar part 4: the TV's island page asks for nothing by itself.

It draws what a message tells it (HOW.md, "The message door"). Its only
loads are the ones every screensaver has: frame.css, frame.js and three.js
from cdnjs. A page that asked the Mini or the P3 on its own would add work
to a TV and a second way in for the island's state.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILT = ROOT / "design" / "screensavers" / "78-smiski-town.html"
# Every way a page can ask the network for something at run time.
ASKS = re.compile(r"\bfetch\s*\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon"
                  r"|new\s+Image\b|\bimport\s*\(|navigator\.serviceWorker")
LOADS = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']|\bfrom\s+["']([^"']+)["']""")
LOADS_OK = {"frame.css", "frame.js",
            "https://cdnjs.cloudflare.com/ajax/libs/three.js/0.160.0/three.module.min.js"}


def asks(page: str) -> list[str]:
    return ASKS.findall(page)


def loads(page: str) -> set[str]:
    return {a or b for a, b in LOADS.findall(page)} - LOADS_OK


class ThePageAsksForNothing(unittest.TestCase):
    def setUp(self) -> None:
        self.page = BUILT.read_text()

    def test_it_asks_nothing_at_run_time(self) -> None:
        self.assertEqual(asks(self.page), [])

    def test_it_loads_only_what_every_screensaver_loads(self) -> None:
        self.assertEqual(loads(self.page), set())

    def test_the_check_sees_a_page_that_asks(self) -> None:
        for bad in ("fetch('/island')", "new WebSocket(u)", "const i = new Image();",
                    "await import('./x.js')", "navigator.sendBeacon(u)"):
            self.assertTrue(asks(self.page + bad), bad)
        self.assertEqual(loads(self.page + '<img src="/cam/snap.jpg">'), {"/cam/snap.jpg"})


if __name__ == "__main__":
    unittest.main()
