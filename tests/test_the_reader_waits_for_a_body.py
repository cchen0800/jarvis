"""A page with no body yet reads as "loading", not as an exception.

2026-09-04 08:45, the Mini's stage log, twice per video: "panel read failed:
A JavaScript exception occurred: TypeError: Argument 1 ('root') to
Document.createTreeWalker must be an instance of Node". The stage reads the
moment the panel opens, before WebKit has a body. The model then chose from
nothing and the click landed on a thumbnail's "1:51 Now playing".

Runs the real scripts in headless Chrome through `tools/headless.py`;
skipped where Chrome is not installed.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import browse
from tools import headless

# Any real page will do; about:blank loads before the harness can hear the
# load event. The body is removed by hand below.
PAGE = Path(__file__).parent / "fixtures" / "pages" / "hostile.html"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class NoBodyYetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = headless.Chrome().__enter__()
        cls.chrome.goto(headless.file_url(PAGE))
        cls.chrome.evaluate(
            "document.documentElement.removeChild(document.body); document.body === null")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.chrome.__exit__(None, None, None)

    def test_the_walker_says_loading_instead_of_throwing(self) -> None:
        snap = self.chrome.evaluate(browse.SNAPSHOT_JS)
        self.assertTrue(snap.get("loading"), snap)
        self.assertEqual(snap["elements"], [])
        self.assertIn("no body", " ".join(snap.get("errors") or []))

    def test_the_numbers_draw_nothing_on_a_page_that_is_not_there(self) -> None:
        drawn = self.chrome.evaluate(browse.HINTS_JS)
        self.assertEqual(drawn, 0)


if __name__ == "__main__":
    unittest.main()
