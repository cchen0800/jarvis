"""Click, then look, then speak.

Every click answer is built from the read after the click, never from the
request. Tonight 2026-09-04 he said "clicked it" three times with nothing
under it. Now the answer says "Opened <page>" when the address moved,
"Clicked Continue, but the page did not change" when the read after looks
like the read before, and "Clicked Continue" when it changed in place. One
sentence, never a claim followed by a correction.
"""
import threading
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import stage

_REAL_ACT = stage.act

URL = "https://accounts.example.com/choose"
ROW = {"url": URL, "title": "Choose an account", "text": "Pick one. Continue.",
       "elements": [{"ref": "ref_4", "kind": "button", "label": "Continue",
                     "where": "content", "area": 9000, "top": 300, "left": 10,
                     "href": "", "onscreen": True}]}


def _panel_up():
    stage.show("panel", {"src": URL})
    server._PANEL_TEXT.update(dict(ROW, at=1.0))


def _screen(payload):
    snap = _REAL_ACT(payload)
    got = {"ok": True, "id": snap["act"]["id"], "clicked": "Continue"}

    def land():
        with server._CLICK_LOCK:
            server._CLICK["result"] = got
    threading.Timer(0.05, land).start()
    return snap


class ClickThenLookThenSpeakTests(unittest.TestCase):

    def setUp(self):
        _panel_up()
        self.act = patch.object(stage, "act", _screen)
        self.act.start()
        self.sleep = patch.object(server.time, "sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self):
        self.act.stop()
        self.sleep.stop()
        stage.show("idle", {})
        server._PANEL_TEXT.update({"url": "", "at": 0.0, "elements": [], "text": ""})

    def test_an_inert_click_says_so_in_the_same_breath(self):
        with patch.object(server, "_read_panel_now", lambda *a, **k: dict(ROW)):
            out = server._panel_click({"ref": "ref_4"})
        self.assertTrue(out["ok"])
        self.assertFalse(out["landed_changed"])
        self.assertEqual(out["say"], "Clicked Continue, but the page did not change.")

    def test_a_click_that_moves_the_page_names_where_it_went(self):
        after = dict(ROW, url="https://www.example.com/home",
                     title="Home - Example", text="Welcome back.")
        with patch.object(server, "_read_panel_now", lambda *a, **k: dict(after)):
            out = server._panel_click({"ref": "ref_4"})
        self.assertTrue(out["landed_changed"])
        self.assertEqual(out["say"], "Opened Home.")

    def test_a_click_that_changes_the_page_in_place_is_just_clicked(self):
        after = dict(ROW, text="Pick one. Continue. Are you sure?")
        with patch.object(server, "_read_panel_now", lambda *a, **k: dict(after)):
            out = server._panel_click({"ref": "ref_4"})
        self.assertTrue(out["landed_changed"])
        self.assertEqual(out["say"], "Clicked Continue.")

    def test_the_sentence_is_one_short_one(self):
        after = dict(ROW, url="https://www.example.com/x", title="T" * 300)
        with patch.object(server, "_read_panel_now", lambda *a, **k: dict(after)):
            out = server._panel_click({"ref": "ref_4"})
        self.assertEqual(out["say"].count("."), 1)
        self.assertLess(len(out["say"]), 80)

    def test_the_number_lane_says_the_same_sentence(self):
        with patch.object(server, "_read_panel_now", lambda *a, **k: dict(ROW)):
            said = server._fast_intent("four", speak=False)
        self.assertEqual(said, "Clicked Continue, but the page did not change.")


if __name__ == "__main__":
    unittest.main()
