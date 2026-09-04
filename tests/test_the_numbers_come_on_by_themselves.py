"""The numbers come on by themselves when a click by words cannot land.

Every clickable thing on the panel can wear its ref number (OP-03a), and the
number alone is a click (OP-03b). Tonight's logs had "press continue" with two
Continues and "click the sign in" with nothing that said so, and both ended in
the model asking "which one?". Now the room answers those itself: the badges
come on, and he hears one short sentence that ends in "say the number". He can
also ask for them: browse action stage_hints, value on or off.
"""
import threading
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, stage

_REAL_ACT = stage.act

URL = "https://accounts.example.com/choose"


def _el(ref, label, top, **more):
    row = {"ref": ref, "kind": "button", "label": label, "where": "content",
           "area": 9000, "top": top, "left": 10, "href": "", "onscreen": True}
    row.update(more)
    return row


def _panel_up(elements):
    stage.show("panel", {"src": URL})
    server._PANEL_TEXT.update({"url": URL, "at": 1.0, "title": "Choose",
                               "elements": list(elements)})


def _screen(sent):
    """A stage that answers every act: a hints act says how many it drew."""
    def fake_act(payload):
        sent.append(dict(payload))
        snap = _REAL_ACT(payload)
        got = {"ok": True, "id": snap["act"]["id"]}
        if payload.get("do") == "hints":
            got["drawn"] = 7 if payload.get("on") else 0

        def land():
            with server._CLICK_LOCK:
                server._CLICK["result"] = got
        threading.Timer(0.05, land).start()
        return snap
    return fake_act


class TheNumbersComeOnTests(unittest.TestCase):

    def setUp(self):
        self.sent = []
        self.patch = patch.object(stage, "act", _screen(self.sent))
        self.patch.start()
        self.read = patch.object(server, "_read_panel_now", lambda *a, **k: None)
        self.read.start()

    def tearDown(self):
        self.patch.stop()
        self.read.stop()
        stage.show("idle", {})
        server._PANEL_TEXT.update({"url": "", "at": 0.0, "elements": []})

    def _acts(self, kind):
        return [p for p in self.sent if p.get("do") == kind]

    def test_two_continues_turn_the_numbers_on_and_ask_for_one(self):
        _panel_up([_el("ref_4", "Continue", 300), _el("ref_9", "Continue", 500)])
        out = server._panel_click({"like": "continue"})
        self.assertFalse(out["ok"])
        self.assertEqual(self._acts("click"), [], "nothing was clicked")
        hints = self._acts("hints")
        self.assertEqual(len(hints), 1)
        self.assertTrue(hints[0]["on"])
        self.assertIn("jv-hints", hints[0]["js"])
        self.assertEqual(out["several"], 2)
        self.assertEqual(out["hints"], 7)
        say = out["say"]
        self.assertEqual(say.count("."), 1, say)
        self.assertLess(len(say), 60, say)
        self.assertIn("say the number", say.lower())

    def test_nothing_that_says_it_turns_the_numbers_on(self):
        _panel_up([_el("ref_4", "Continue", 300)])
        out = server._panel_click({"like": "sign in"})
        self.assertFalse(out["ok"])
        self.assertEqual(self._acts("click"), [])
        self.assertEqual([p["on"] for p in self._acts("hints")], [True])
        say = out["say"]
        self.assertEqual(say.count("."), 1, say)
        self.assertIn("say the number", say.lower())

    def test_one_clear_match_is_still_clicked_with_no_numbers(self):
        _panel_up([_el("ref_4", "Continue", 300),
                   _el("ref_9", "Continue reading our privacy policy", 900,
                       kind="link", area=800)])
        with patch.object(server, "_landed", lambda *a, **k: {}):
            out = server._panel_click({"like": "continue"})
        self.assertTrue(out["ok"])
        self.assertEqual([p["ref"] for p in self._acts("click")], ["ref_4"])
        self.assertEqual(self._acts("hints"), [])

    def test_he_can_ask_for_the_numbers_and_send_them_away(self):
        _panel_up([_el("ref_4", "Continue", 300)])
        on = server._panel_hints({"on": True})
        self.assertTrue(on["ok"])
        self.assertEqual(on["drawn"], 7)
        self.assertLess(len(on["say"]), 60)
        off = server._panel_hints({"on": False})
        self.assertTrue(off["ok"])
        self.assertEqual([p["on"] for p in self._acts("hints")], [True, False])
        self.assertIn("jv-hints", self.sent[-1]["js"])
        self.assertNotIn("appendChild", self.sent[-1]["js"], "off only removes")

    def test_the_live_tool_has_the_door(self):
        self.assertEqual(live._stage_call({"action": "stage_hints", "value": "on"}),
                         ("POST", "/stage/hints", {"on": True}))
        self.assertEqual(live._stage_call({"action": "stage_hints", "value": "off"}),
                         ("POST", "/stage/hints", {"on": False}))
        self.assertEqual(live._stage_call({"action": "stage_hints"}),
                         ("POST", "/stage/hints", {"on": True}))
        import json
        self.assertIn('"stage_hints"', json.dumps(live.TOOLS),
                      "the browse tool's action enum does not offer it")

    def test_without_a_panel_there_is_nothing_to_number(self):
        stage.show("idle", {})
        out = server._panel_hints({"on": True})
        self.assertFalse(out["ok"])
        self.assertEqual(self._acts("hints"), [])


if __name__ == "__main__":
    unittest.main()
