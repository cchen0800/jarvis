"""The page reader survives an element that throws.

2026-09-04 01:37, `stage.log`: "panel read failed: A JavaScript exception
occurred", twice, on a YouTube results page. One bad element took the whole
read down, the model chose from nothing, and the click landed on "YouTube
Premium Home". The walker must return the rows it could read and name the
one it could not, never throw.

Runs the real `browse.SNAPSHOT_JS` in headless Chrome through
`tools/headless.py`; skipped where Chrome is not installed.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import browse
from tools import headless

PAGE = Path(__file__).parent / "fixtures" / "pages" / "hostile.html"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class HostilePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = headless.Chrome().__enter__()
        cls.chrome.goto(headless.file_url(PAGE))
        cls.snap = cls.chrome.evaluate(browse.SNAPSHOT_JS)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.chrome.__exit__(None, None, None)

    def test_the_good_rows_come_back_around_the_bad_one(self) -> None:
        labels = [e["label"] for e in self.snap["elements"]]
        self.assertIn("Skateboarding Tricks 101", labels)
        self.assertIn("Nine Club Episode 4", labels)
        self.assertIn("Premium Home", labels)

    def test_the_bad_element_is_named_not_fatal(self) -> None:
        errors = self.snap.get("errors") or []
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("null is not an object", errors[0])

    def test_a_button_inside_a_shadow_root_is_seen(self) -> None:
        labels = [e["label"] for e in self.snap["elements"]]
        self.assertIn("Shadow Play", labels)

    def test_the_first_one_is_a_result_not_the_header(self) -> None:
        first = self.snap["elements"][0]
        self.assertEqual(first["label"], "Skateboarding Tricks 101")
        self.assertEqual(first["where"], "content")


if __name__ == "__main__":
    unittest.main()
