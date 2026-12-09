"""The living room Off answers the phone at once, and the phone still hears the end.

The Mini measured 4.4 s typical and 11 s in the slowest tenth for the living
room TV's Off over 14 days to 2026-12-08: the press held the phone until the
TV had gone dark. Turn on already answered at once and let the live picture
(homectl/tvwatch.py) tell every phone when it landed. Off does the same now.

These tests run the real homectl/livingtv.py against the speed probe's
pretend TV, which takes as long as the real one (tools/speed_probe.py):

- the phone hears back well before the TV goes dark, with the press mark on,
  so its button says "Turning off" and not "On";
- the live picture then says the TV is dark;
- a TV that stays lit ends as "off": "failed", the truth the old answer gave
  as "The TV did not turn off.", and the phone says so;
- the faster answer sends no sleep key of its own.
"""
from __future__ import annotations

import random
import threading
import time
import unittest
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, livingtv
from tools import speed_probe

# The pretend TV's waits shrink 10 times: dark about 0.4 s after the key.
SCALE = 0.1


class TheLivingRoomOff(unittest.TestCase):
    def setUp(self):
        self.tv = speed_probe.TimedTv(random.Random(3), SCALE)
        self.tv.rng.random = lambda: 0.5        # never the slow tenth here
        self.keys = []
        self.sleep_works = True
        real_key = self.tv.key
        self.tv.key = lambda names: self.keys.extend(names) or (
            real_key(names) if self.sleep_works else True)
        self.sent = []
        for p in (speed_probe.pretend_living_tv(self.tv, SCALE),
                  patch.object(server, "_living_actions",
                               lambda actions, via="": self.sent.append(actions) or {"ok": True})):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)
        server._LIVING_OFF["ok"] = None
        self.addCleanup(server._LIVING_OFF.update, ok=None)
        self.watch = server.TVWATCH["living"]
        # The answer waits shrink with the TV, and no press runs on into
        # the next test.
        p = patch.object(server, "LIVING_ANSWER_WITHIN", server.LIVING_ANSWER_WITHIN * SCALE)
        p.__enter__()
        self.addCleanup(p.__exit__, None, None, None)
        self.addCleanup(self.presses_end)

    def presses_end(self):
        for t in threading.enumerate():
            if t.name == "living-tv-press":
                t.join(20)

    def ended(self) -> dict:
        deadline = time.monotonic() + 20
        while self.watch.seen().get("busy") and time.monotonic() < deadline:
            time.sleep(0.01)
        return self.watch.seen()

    def test_the_phone_hears_back_before_the_tv_goes_dark(self):
        t0 = time.monotonic()
        out = server._living_tv_action({"action": "off"})
        took = time.monotonic() - t0
        self.assertLess(took, speed_probe.DARK_AFTER_S[0] * SCALE)
        self.assertEqual((out["ok"], out["landing"]), (True, True))
        self.assertEqual(out["busy"]["what"], "off")
        seen = self.ended()
        self.assertIs(seen["on"], False)
        self.assertEqual(seen["off"], "")
        # One key, and the sure one again only if the TV was still lit
        # after a second and a half (livingtv.off): never one from the phone.
        self.assertIn(self.keys.count("KEYCODE_SLEEP"), (1, 2))
        self.assertEqual(self.sent, [[{"type": "media", "verb": "pause"}]])

    def test_a_tv_that_stays_lit_ends_as_did_not_turn_off(self):
        self.sleep_works = False                # the sleep key goes nowhere
        out = server._living_tv_action({"action": "off"})
        self.assertTrue(out["landing"])
        seen = self.ended()
        self.assertIs(seen["on"], True)
        self.assertEqual(seen["off"], "failed")
        self.assertEqual(server._living_tv_state()["off"], "failed")
        self.assertEqual(self.sent, [])         # nothing paused on a lit TV

    def test_an_input_press_answers_before_the_tv_moves_and_lands(self):
        self.tv.rng.randrange = lambda n: 1     # the TV takes every request
        server._LIVING_INPUT.update(ok=None, to=None)
        self.addCleanup(server._LIVING_INPUT.update, ok=None, to=None)
        t0 = time.monotonic()
        out = server._living_tv_action({"action": "input", "value": "HDMI_2"})
        # The promise is 300 ms of real time. "landing" below says the
        # answer came while the TV was still moving.
        self.assertLess(time.monotonic() - t0, 0.3)
        self.assertEqual((out["ok"], out["landing"], out["busy"]["what"]), (True, True, "input"))
        seen = self.ended()
        self.assertEqual((seen["input"], seen["input_failed"]), ("HDMI_2", ""))

    def test_an_input_the_tv_never_shows_ends_as_input_failed(self):
        server._LIVING_INPUT.update(ok=None, to=None)
        self.addCleanup(server._LIVING_INPUT.update, ok=None, to=None)
        with patch.object(livingtv, "_direct", lambda want: None), \
                patch.object(livingtv, "_walk", lambda want: livingtv.NOT_LISTED):
            out = server._living_tv_action({"action": "input", "value": "HDMI_2"})
            self.assertTrue(out["landing"])
            seen = self.ended()
        self.assertEqual(seen["input"], "HDMI_3")
        self.assertEqual(seen["input_failed"], "HDMI_2")
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("(s.pendingInput.heard && !busy && tv.input_failed === s.pendingInput.to)", js)
        self.assertIn("if (living && out.landing) takeTv(r, out);", js)

    def test_leave_home_and_all_off_hear_how_the_off_ended(self):
        # Leave home turns the living room lights off only with its TV
        # (homectl/leavehome.py), and All off names what missed. Both act
        # on this answer, so "on its way" must not read as done.
        self.sleep_works = False                # the TV stays lit
        for press in (False, True):
            with self.subTest(press=press):
                out = server._room_tv_off("living", press=press)
                self.assertFalse(out.get("landing"))
                self.assertIs(out["ok"], False)
                self.assertEqual(out["off"], "failed")
        self.sleep_works = True
        out = server._room_tv_off("living")
        self.assertIs(out["ok"], True)
        self.assertEqual(self.sent, [[{"type": "media", "verb": "pause"}]])

    def test_the_phone_says_the_tv_did_not_turn_off(self):
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("(!s.pending.on && s.pending.heard && !busy && tv.off === 'failed')", js)
        self.assertIn("if (lit) say('The TV did not turn off.', true);", js)

    def test_the_phone_waits_long_enough_and_ignores_the_last_failure(self):
        # The audit of 2026-12-09: a failed Off takes about 14 s on the real
        # TV and the phone gave up at 12 s; and a retry read the last
        # press's "failed" as its own before the Mini had heard it.
        js = (config.APP_DIR / "web" / "remote.js").read_text()
        self.assertIn("s.pending = {on, until: Date.now() + (on ? 50000 : 20000)};", js)
        self.assertIn("if (s.pending) s.pending.heard = true;", js)
        self.assertIn("if (s.pendingInput) s.pendingInput.heard = true;", js)
        self.assertIn("s.pendingInput.heard && !busy && tv.input_failed", js)

    def presses(self):
        rows = []

        class Press:
            def done(self, answer):
                rows.append(answer)
        p = patch.object(server._ACTIVITY, "press", lambda *a, **k: Press())
        p.__enter__()
        self.addCleanup(p.__exit__, None, None, None)
        return rows

    def test_the_record_holds_the_tvs_own_end_once(self):
        # The audit of 2026-12-09: the row was written from the early
        # answer, so a TV that never went dark read as a fast yes.
        rows = self.presses()
        self.sleep_works = False
        out = server._living_tv_press({"action": "off"})
        self.assertNotIn("_ends_later", out)
        self.ended()
        self.presses_end()
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0]["ok"], False)

    def test_the_record_holds_a_good_off_once(self):
        rows = self.presses()
        server._living_tv_press({"action": "off"})
        self.ended()
        self.presses_end()
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0]["ok"], True)

    def test_an_off_that_raises_ends_as_failed(self):
        rows = self.presses()
        with patch.object(livingtv, "off", side_effect=OSError("adb gone")):
            out = server._living_tv_press({"action": "off"})
            self.ended()
            self.presses_end()
        # The phone may have had "on its way" already; the flag and the
        # record carry the failure.
        self.assertNotIn("_ends_later", out)
        self.assertEqual(server._living_tv_state()["off"], "failed")
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0]["ok"], False)



if __name__ == "__main__":
    unittest.main()
