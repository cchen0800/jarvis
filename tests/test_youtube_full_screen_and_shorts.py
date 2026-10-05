"""YouTube: Full screen only on a video, and Shorts step with the arrow keys.

Three faults seen on the real YouTube on 2026-10-04, in the TV app's own
browser (tools/panel_probe, tools/streaming_qa.py):

- Full screen pressed on a menu (the home page, a page of results) pressed
  the Full screen button of a player that YouTube keeps hidden in the page.
  The whole page was pinned as "full screen": the phone said "Full screen",
  nothing changed on the TV, and the page could not scroll until Escape.
  "Full screen off" pressed the same hidden button and pinned it again.
- The same press on Shorts did the same.
- Next on Shorts called the hidden player's nextVideo(). It answered "Next
  video" and the Short on screen never changed. The real Down key did move
  it, so tvos/media.js now answers with `key`, and the room presses it.

A fourth, seen on the bedroom TV the same day, signed in: the first Down key
after a Short opens from a link is lost. (A Short opened with a click on
its tile loses none.) The room looks at the clip before the key and after
it, and presses once more when nothing changed (server._step_key, and the
same lines in livingroom/browser.mjs).

The script's own behaviour is tested against pretend pages in
livingroom/test/media.test.mjs. This file tests the bedroom's part: the key
reaches the page, and the answer's `key` passes the server's filter.
"""
from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server

ROOT = Path(server.config.APP_DIR)


FIRST = {"ok": True, "found": True, "title": "The first Short", "at": 3, "length": 20, "paused": False}
SECOND = {"ok": True, "found": True, "title": "The next Short", "at": 0, "length": 31, "paused": False}


class TheRoomPressesTheKeyTests(unittest.TestCase):
    LOOK_S = 0.1          # what one look cost on a Short that had just opened

    def press(self, first: dict, verb: str = "next", looks=(FIRST, SECOND)):
        """`looks` is what the page says is on, look after look. The last
        one repeats. The clock moves only when the room waits or looks."""
        acts, keys, left, clock = [], [], list(looks), [0.0]

        def act(payload, timeout=None):
            acts.append(payload)
            if payload["verb"] != "status":
                return dict(first)
            clock[0] += self.LOOK_S
            return dict(left.pop(0) if len(left) > 1 else left[0])

        def nap(seconds):
            clock[0] += seconds
        with patch.object(server, "_act", side_effect=act), \
                patch.object(server, "_panel_key", side_effect=lambda body: keys.append(body) or {"ok": True}), \
                patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                patch.object(server, "_step_clock", side_effect=lambda: clock[0]), \
                patch.object(server.time, "sleep", side_effect=nap):
            got = server._panel_media({"verb": verb})
        self.waited = clock[0]
        return got, acts, keys

    @property
    def looks_in_a_wait(self) -> int:
        """How many looks fit in the wait after one key."""
        n, t = 0, 0.0
        while True:
            t += server.STEP_LOOK_S + self.LOOK_S
            n += 1
            if t >= server.STEP_WAIT_S:
                return n

    def test_next_on_shorts_presses_the_real_down_key_then_looks(self) -> None:
        got, acts, keys = self.press({"ok": True, "verb": "next", "key": "down", "say": "Next video",
                                      "title": "The first Short", "found": True})
        self.assertEqual([k["keys"] for k in keys], ["arrowdown"])
        self.assertEqual([a["verb"] for a in acts], ["next", "status", "status"],
                         "a look before the key, and one after it")
        self.assertEqual(got["title"], "The next Short", "the phone is told what is on after the key")
        self.assertEqual(got["say"], "Next video")

    def test_previous_presses_up(self) -> None:
        _, _, keys = self.press({"ok": True, "verb": "previous", "key": "up", "say": "Previous video"}, "previous")
        self.assertEqual([k["keys"] for k in keys], ["arrowup"])

    def test_a_first_key_that_is_lost_is_pressed_once_more(self) -> None:
        # The bedroom TV, 2026-10-04: a Short opened from a link, and the
        # first press of Next did nothing, five times in five.
        lost = [FIRST] * (1 + self.looks_in_a_wait)       # before the key, then every look after it
        got, acts, keys = self.press({"ok": True, "verb": "next", "key": "down", "say": "Next video"},
                                     looks=lost + [SECOND])
        self.assertEqual([k["keys"] for k in keys], ["arrowdown", "arrowdown"])
        self.assertEqual(got["title"], "The next Short")
        self.assertLess(self.waited, 1.3, "the first Next took 3.3 s when the wait was counted in looks")

    def test_a_slow_short_is_not_skipped_twice(self) -> None:
        slow = [FIRST] * self.looks_in_a_wait             # it changes at the last look
        _, _, keys = self.press({"ok": True, "verb": "next", "key": "down"}, looks=slow + [SECOND])
        self.assertEqual(len(keys), 1)

    def test_the_last_short_of_a_feed_gets_two_keys_and_no_more(self) -> None:
        got, _, keys = self.press({"ok": True, "verb": "next", "key": "down", "say": "Next video"}, looks=[FIRST])
        self.assertEqual(len(keys), 2)
        self.assertEqual(got["title"], "The first Short", "the phone is told what is really on")

    def test_a_page_that_does_not_say_what_is_on_gets_one_key_and_no_guess(self) -> None:
        quiet = {"ok": False, "why": "the screen did not answer"}
        _, _, keys = self.press({"ok": True, "verb": "next", "key": "down"}, looks=[quiet])
        self.assertEqual(len(keys), 1)

    def test_the_wait_fits_what_the_tv_showed(self) -> None:
        # A Short changed 0.28 to 0.38 s after its key. The room waits about
        # twice that before it calls the key lost, however slow a look is.
        self.assertTrue(0.7 <= server.STEP_WAIT_S <= 0.9)
        for slow in (0.01, 0.1, 0.3):
            self.LOOK_S = slow
            self.press({"ok": True, "verb": "next", "key": "down"}, looks=[FIRST])
            self.assertLess(self.waited, 2 * (server.STEP_WAIT_S + server.STEP_LOOK_S + slow) + slow + 0.01, slow)

    def test_a_video_that_asks_for_no_key_gets_none(self) -> None:
        got, acts, keys = self.press({"ok": True, "verb": "next", "say": "Next video", "found": True})
        self.assertEqual(keys, [])
        self.assertEqual(len(acts), 1)

    def test_a_refusal_presses_nothing(self) -> None:
        got, _, keys = self.press({"ok": False, "why": "There is no next one here", "key": "down"})
        self.assertEqual(keys, [])
        self.assertFalse(got["ok"])


class OnlyTwoKeysPassTheFilterTests(unittest.TestCase):
    @staticmethod
    def kept(key) -> dict:
        """What the server keeps of a page's answer."""
        server._act_result({"id": 987001, "ok": True, "key": key})
        return server._ACT_RESULTS.pop(987001)

    def test_up_and_down_pass(self) -> None:
        for key in ("up", "down"):
            self.assertEqual(self.kept(key)["key"], key)

    def test_any_other_word_is_dropped(self) -> None:
        # The answer comes from a page on the internet. It must not be able
        # to ask the room for Enter, Tab, or a run of text.
        for key in ("enter", "tab", "arrowdown", "down down", "", None, 7):
            self.assertNotIn("key", self.kept(key), repr(key))


class TheLivingRoomDoesTheSameTests(unittest.TestCase):
    def test_the_p3_presses_the_key_too(self) -> None:
        mjs = (ROOT / "livingroom" / "browser.mjs").read_text()
        self.assertIn("if(got.key==='up' || got.key==='down') {", mjs)
        self.assertIn("await this.input({type:'key',key:got.key});", mjs)
        self.assertIn("if(c!==null && c!==was) break press;", mjs, "and it looks, then presses once more")
        self.assertIn("const end=Date.now()+750;", mjs, "the same wait as the bedroom's STEP_WAIT_S")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_video_scripts_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "--test-name-pattern", "Shorts|Full screen",
                               "test/media.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [3-9]", "the tests ran, and were not only skipped")


if __name__ == "__main__":
    unittest.main()
