""""The first one" on a YouTube search is the first video, by its title.

2026-09-04 01:37, `stage.log`: "panel clicked ref_3 YouTube Premium Home"
on a search for skateboarding. With the walker fixed, the count still went
wrong in a quieter way: YouTube hands one result out as two links, the
thumbnail ("14:38 Now playing") and the title, side by side. Counting them
both made "the first one" the thumbnail, so the sentence he heard named a
duration, and "the second one" opened the same video again.

One video is one result, and it is called by its title. The fixture is a
real results page saved from a read-only load, scripts gone, styles kept,
so the boxes are the ones the panel would see. Skipped where Chrome is not
installed.
"""
from __future__ import annotations

import json
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import browse, stage
from tools import headless

PAGE = Path(__file__).parent / "fixtures" / "pages" / "youtube_results.html"
_REAL_ACT = stage.act


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheFirstOneIsTheFirstVideo(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.chrome = headless.Chrome().__enter__()
        cls.chrome.goto(headless.file_url(PAGE))
        cls.snap = cls.chrome.evaluate(browse.SNAPSHOT_JS)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.chrome.__exit__(None, None, None)

    def test_the_page_reads_whole(self) -> None:
        self.assertEqual(self.snap.get("errors") or [], [])
        self.assertIn("skateboarding", self.snap["title"])

    def test_the_first_result_is_called_by_its_title(self) -> None:
        found = server._results(self.snap["elements"])
        self.assertTrue(found, "nothing counted on a results page")
        first = found[0]
        self.assertIn("/watch?v=", first["href"])
        self.assertTrue(first["label"].startswith("etnies PROMO"), first)
        self.assertNotIn("Now playing", first["label"])

    def test_one_video_is_one_result(self) -> None:
        found = server._results(self.snap["elements"])
        videos = [e["href"].split("&")[0] for e in found]
        self.assertEqual(len(videos), len(set(videos)), found)
        self.assertGreaterEqual(len(videos), 2)
        self.assertTrue(found[1]["label"].startswith("Primitive Skate"), found[1])

    def test_click_the_first_one_speaks_the_title(self) -> None:
        stage.show("panel", {"src": self.snap["url"]})
        server._PANEL_TEXT.update(dict(self.snap, at=1.0))
        clicked: dict = {}

        def screen(payload):
            snap = _REAL_ACT(payload)
            if payload.get("do") == "click":
                ref = payload.get("ref")
                row = next(e for e in self.snap["elements"] if e["ref"] == ref)
                clicked.update(row)
                got = {"ok": True, "id": snap["act"]["id"], "clicked": row["label"]}

                def land():
                    with server._CLICK_LOCK:
                        server._CLICK["result"] = got
                threading.Timer(0.05, land).start()
            return snap

        try:
            with patch.object(stage, "act", screen), \
                 patch.object(server.time, "sleep", lambda s: None), \
                 patch.object(server, "_read_panel_now",
                              lambda *a, **k: dict(self.snap)):
                out = server._panel_pick({"nth": 1})
        finally:
            stage.show("idle", {})
            server._PANEL_TEXT.update({"url": "", "at": 0.0, "elements": [],
                                       "text": ""})
        self.assertTrue(out.get("ok"), out)
        self.assertIn("/watch?v=t8tzD_TXQcI", clicked.get("href", ""), clicked)
        self.assertIn("etnies PROMO", out.get("say", ""), out)
        self.assertNotIn("Now playing", out.get("say", ""))
        self.assertLessEqual(out["say"].count("."), 2)


class OneVideoIsOneResult(unittest.TestCase):
    """The fold itself, with no Chrome: a picture link and a word link to
    the same address are one thing, called by its words."""

    @staticmethod
    def _el(ref, label, href, top, left=0, area=4000, picture=False):
        row = {"ref": ref, "kind": "link", "label": label, "where": "content",
               "area": area, "top": top, "left": left, "href": href,
               "onscreen": True}
        if picture:
            row["picture"] = True
        return row

    def test_the_thumbnail_and_the_title_are_one_video(self) -> None:
        els = [self._el("ref_1", "14:38 Now playing", "/watch?v=a", 112, 455,
                        140000, picture=True),
               self._el("ref_2", "etnies PROMO", "/watch?v=a", 112, 971),
               self._el("ref_3", "1:08:55 Now playing", "/watch?v=b", 409, 455,
                        140000, picture=True),
               self._el("ref_4", "Primitive Skate", "/watch?v=b", 409, 971)]
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["etnies PROMO", "Primitive Skate"])

    def test_a_grid_folds_too(self) -> None:
        # The home page puts the title under the thumbnail, a row apart.
        els = [self._el("ref_1", "", "/watch?v=a", 136, 0, 90000, picture=True),
               self._el("ref_2", "3:10", "/watch?v=a", 136, 0, 90000, picture=True),
               self._el("ref_3", "Left one", "/watch?v=a", 340, 0),
               self._el("ref_4", "4:00", "/watch?v=b", 136, 360, 90000, picture=True),
               self._el("ref_5", "Middle one", "/watch?v=b", 340, 360)]
        self.assertEqual([e["label"] for e in server._results(els)],
                         ["Left one", "Middle one"])

    def test_two_videos_at_one_address_stay_two_without_a_picture(self) -> None:
        # Synthetic pages in older tests reuse one address for every row.
        # Only a picture link folds, so they still count as they did.
        els = [self._el("ref_1", "First", "/watch?v=x", 100),
               self._el("ref_2", "Second", "/watch?v=x", 500)]
        self.assertEqual(len(server._results(els)), 2)


if __name__ == "__main__":
    unittest.main()
