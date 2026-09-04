"""He says the number on the badge, and the click lands with no model.

Every clickable thing on the panel wears its ref number (OP-03a). The number
is the whole command: "twelve", "click twelve", "press 12", "one two". It
must land in under a second from the text door, so it is a fast lane in
`server._fast_intent`, and the grammar lives in `voice_intents` so the live
session can share it. The answer is the landed observation, never an echo of
the request, and a number the page no longer carries is refused in one short
sentence.
"""
import threading
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import stage, voice_intents

_REAL_ACT = stage.act

URL = "https://www.youtube.com/results?search_query=skateboarding"


def _panel_up(refs=("ref_12",)):
    stage.show("panel", {"src": URL})
    server._PANEL_TEXT.update({"url": URL, "at": 1.0, "title": "skateboarding - YouTube",
                               "elements": [
        {"ref": r, "kind": "link", "label": "Skateboarding Tricks 101",
         "where": "content", "area": 100, "top": 10, "left": 10, "href": "",
         "onscreen": True} for r in refs]})


def _answer(**fields):
    def fake_act(payload):
        snap = _REAL_ACT(payload)
        got = dict(fields, id=snap["act"]["id"])

        def land():
            with server._CLICK_LOCK:
                server._CLICK["result"] = got
        threading.Timer(0.05, land).start()
        return snap
    return fake_act


class TheGrammarTests(unittest.TestCase):

    def test_every_way_he_says_twelve_is_twelve(self):
        for said in ("twelve", "click twelve", "number twelve", "press 12",
                     "12 please", "one two", "click number twelve",
                     "hit twelve", "tap 12", "click on twelve", "open twelve",
                     "Jarvis, twelve", "okay click 12", "twelve, I think",
                     "one two please", "Twelve."):
            with self.subTest(said=said):
                self.assertEqual(voice_intents.click_number(said), 12)

    def test_a_number_inside_a_sentence_is_not_a_click(self):
        for said in ("at twelve", "twelve dollars", "scroll down 12",
                     "set the lights to twelve", "what is twelve times twelve",
                     "zero", "click", "twelve hundred", "press enter",
                     "wake me at 12", "play track 12"):
            with self.subTest(said=said):
                self.assertIsNone(voice_intents.click_number(said))

    def test_digit_words_join_and_tens_add(self):
        self.assertEqual(voice_intents.click_number("one two three"), 123)
        self.assertEqual(voice_intents.click_number("twenty three"), 23)
        self.assertEqual(voice_intents.click_number("click 7"), 7)
        self.assertEqual(voice_intents.click_number("one"), 1)


class TheFastLaneTests(unittest.TestCase):

    def setUp(self):
        _panel_up()

    def tearDown(self):
        stage.show("idle", {})
        server._PANEL_TEXT.update({"url": "", "at": 0.0, "elements": []})

    def test_the_number_clicks_the_badge_and_he_hears_where_it_landed(self):
        sent = []

        def fake_act(payload):
            sent.append(dict(payload))
            return _answer(ok=True, clicked="Skateboarding Tricks 101")(payload)
        landed = {"landed": "https://www.youtube.com/watch?v=abc",
                  "landed_title": "Skateboarding Tricks 101 - YouTube",
                  "landed_kind": "video"}
        with patch.object(stage, "act", fake_act), \
                patch.object(server, "_landed", lambda *a, **k: dict(landed)):
            said = server._fast_intent("click twelve", speak=False)
        clicks = [p for p in sent if p["do"] == "click"]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(clicks[0]["ref"], "ref_12")
        self.assertEqual(clicks[0]["expect"], "Skateboarding Tricks 101")
        self.assertEqual(said, "Opened Skateboarding Tricks 101.")

    def test_every_phrasing_takes_the_same_lane(self):
        for phrase in ("twelve", "press 12", "one two", "number twelve please"):
            with self.subTest(phrase=phrase):
                sent = []

                def fake_act(payload, sent=sent):
                    sent.append(dict(payload))
                    return _answer(ok=True, clicked="Skateboarding Tricks 101")(payload)
                with patch.object(stage, "act", fake_act), \
                        patch.object(server, "_landed", lambda *a, **k: {}):
                    said = server._fast_intent(phrase, speak=False)
                self.assertEqual([p["ref"] for p in sent if p["do"] == "click"],
                                 ["ref_12"])
                self.assertEqual(said, "Clicked Skateboarding Tricks 101.")

    def test_a_number_the_page_no_longer_has_is_refused_in_one_sentence(self):
        _panel_up(refs=("ref_3",))
        with patch.object(server, "_read_panel_now", lambda *a, **k: None):
            said = server._fast_intent("twelve", speak=False)
        self.assertEqual(said, "The page changed, say the number again.")

    def test_the_answer_is_at_most_two_short_sentences(self):
        landed = {"landed": "https://www.youtube.com/watch?v=abc",
                  "landed_title": "A" * 300, "landed_kind": "video"}
        with patch.object(stage, "act", _answer(ok=True, clicked="x")), \
                patch.object(server, "_landed", lambda *a, **k: dict(landed)):
            said = server._fast_intent("twelve", speak=False)
        self.assertLessEqual(said.count("."), 2)
        self.assertLess(len(said), 120)

    def test_without_a_panel_a_bare_number_goes_to_the_model(self):
        stage.show("idle", {})
        self.assertIsNone(server._fast_intent("twelve", speak=False))


if __name__ == "__main__":
    unittest.main()
