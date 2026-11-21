"""2048, the real website, on both TVs.

Chris, 2026-11-20: "can you put 2048 the website version on the tv". It is
play2048.co opened as an app of either TV, not the room's own copy
(web/2048.html, which the browser pilot plays). The phone opens it from the
Play row and turns to the arrow pad, and each arrow goes to the page as a
real key press. The game reads those keys itself, so no Tab goes in first:
a Tab would put the page's focus on "Play Tutorial", and OK would press it.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from homectl import tvos

ROOT = Path(__file__).resolve().parents[1]


class TwentyFortyEightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = tvos.BY_ID["2048"]

    def test_it_is_the_real_website_in_both_rooms(self) -> None:
        self.assertEqual(self.app["url"], "https://play2048.co/")
        self.assertNotIn("rooms", self.app)
        self.assertEqual(tvos.app_for("https://play2048.co/"), "2048")
        self.assertTrue((ROOT / "livingroom" / "public" / "logos" / "2048.svg").is_file())

    def test_the_arrows_go_in_as_they_are(self) -> None:
        self.assertTrue(self.app.get("keys"))
        self.assertFalse(self.app.get("arrows"), "arrows would press Tab after each move")

    def test_the_phone_is_told_the_page_takes_keys(self) -> None:
        import server
        boot = server._remote_boot()
        at = boot.index('"id":"2048"')
        self.assertIn('"keys":true', boot[at:boot.index("}", at)])

    def test_the_p3_reads_the_same_list(self) -> None:
        shared = json.loads((ROOT / "tvos" / "apps.json").read_text())
        self.assertIn("puzzles", {g["id"] for g in shared["groups"]})

    def test_the_phone_opens_it_from_play_on_the_arrow_pad(self) -> None:
        html = (ROOT / "web" / "remote.html").read_text()
        js = (ROOT / "web" / "remote.js").read_text()
        own = html[html.index('id="own-apps"'):html.index('id="home-chips"')]
        self.assertIn('id="open-2048"', own)
        self.assertIn("$('#open-2048')?.addEventListener('click', () => openApp('2048'));", js)
        self.assertIn("const want = a && a.keys ? 'arrows' : first;\n    if (pad !== want) setPad(want);", js)


if __name__ == "__main__":
    unittest.main()
