"""The page read keeps the results and cuts the furniture.

Found on 2026-09-04 by BUILD 7 on a real YouTube results page: the walker
stopped at 90 elements in document order, the sidebar and the header are
the first 63 of them, so a read held two videos and a shelf of Shorts and
"the third one" got "there are only 2 to choose from". The cap now falls
after the ranking, content first, so what is cut is the furniture. The
badges draw only what the read kept, or a number on the screen would mean
nothing to the room. Skipped where Chrome is not installed.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from tests import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import browse
from tools import headless

PAGE = Path(__file__).parent / "fixtures" / "pages" / "youtube_results.html"
COUNT_JS = "document.querySelectorAll('#jv-hints .jv-hint').length"
STAMPED_JS = "document.querySelectorAll('[data-jv]').length"


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheReadReachesTheTenthVideo(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = headless.Chrome().__enter__()
        cls.chrome.goto(headless.file_url(PAGE))
        cls.snap = cls.chrome.evaluate(browse.SNAPSHOT_JS)
        cls.drawn = cls.chrome.evaluate(browse.HINTS_JS)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.chrome.__exit__(None, None, None)

    def test_ten_videos_are_countable(self) -> None:
        found = server._results(self.snap["elements"])
        self.assertGreaterEqual(len(found), 10, [e["label"] for e in found])
        self.assertTrue(found[2]["label"], found[2])

    def test_the_read_is_still_capped(self) -> None:
        self.assertLessEqual(len(self.snap["elements"]), browse.MAX_ELEMENTS)

    def test_the_first_one_is_unchanged(self) -> None:
        found = server._results(self.snap["elements"])
        self.assertTrue(found[0]["label"].startswith("etnies PROMO"), found[0])

    def test_the_badges_agree_with_the_read(self) -> None:
        self.assertEqual(self.chrome.evaluate(STAMPED_JS),
                         len(self.snap["elements"]))
        onscreen = [e for e in self.snap["elements"] if e["onscreen"]]
        self.assertEqual(self.drawn["drawn"], len(onscreen))
        self.assertEqual(self.chrome.evaluate(COUNT_JS), len(onscreen))


if __name__ == "__main__":
    unittest.main()
