"""Every clickable element on the panel wears its number.

Chris, 2026-09-04: "I tell him to choose stuff and he doesn't." Fifteen
click commands in twenty minutes failed on "which one?". The answer is a
number on everything clickable, readable from the bed: he says the number,
the click lands on that ref, and no model guesses. This is the drawing half:
`browse.HINTS_JS` draws one badge per on-screen walker element, the badge's
text is the element's ref number, and `browse.HINTS_OFF_JS` removes them.

Runs in headless Chrome through `tools/headless.py`; skipped without Chrome.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import browse
from tools import headless

PAGE = Path(__file__).parent / "fixtures" / "pages" / "hostile.html"
SHOT = Path(__file__).parent.parent / "night" / "logs" / "shots" / "hints.png"

COUNT_JS = "document.querySelectorAll('#jv-hints .jv-hint').length"
BADGES_JS = ("[...document.querySelectorAll('#jv-hints .jv-hint')]"
             ".map(b => [b.getAttribute('data-ref'), b.textContent])")


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class NumbersOnEverythingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = headless.Chrome().__enter__()
        cls.chrome.goto(headless.file_url(PAGE))
        cls.snap = cls.chrome.evaluate(browse.SNAPSHOT_JS)
        cls.drawn = cls.chrome.evaluate(browse.HINTS_JS)
        try:
            cls.chrome.screenshot(SHOT)
        except Exception:
            pass                      # the picture is for a person, not the test

    @classmethod
    def tearDownClass(cls) -> None:
        cls.chrome.__exit__(None, None, None)

    def test_one_badge_per_on_screen_element(self) -> None:
        onscreen = [e for e in self.snap["elements"] if e["onscreen"]]
        self.assertEqual(self.drawn["drawn"], len(onscreen))
        self.assertEqual(self.chrome.evaluate(COUNT_JS), len(onscreen))

    def test_the_badge_says_the_elements_number(self) -> None:
        badges = dict(self.chrome.evaluate(BADGES_JS))
        first = next(e for e in self.snap["elements"]
                     if e["label"] == "Skateboarding Tricks 101")
        self.assertEqual(badges[first["ref"]], first["ref"].split("_")[1])

    def test_redraw_does_not_double_and_off_clears(self) -> None:
        again = self.chrome.evaluate(browse.HINTS_JS)
        self.assertEqual(again["drawn"], self.drawn["drawn"])
        self.assertEqual(self.chrome.evaluate(COUNT_JS), self.drawn["drawn"])
        self.chrome.evaluate(browse.HINTS_OFF_JS)
        self.assertEqual(self.chrome.evaluate(COUNT_JS), 0)
        self.chrome.evaluate(browse.HINTS_JS)   # back on for any later test


if __name__ == "__main__":
    unittest.main()
