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


class TheRoomPressesTheKeyTests(unittest.TestCase):
    def press(self, first: dict, verb: str = "next"):
        acts, keys = [], []
        answers = [first, {"ok": True, "found": True, "title": "The next Short", "at": 0, "length": 31, "paused": False}]

        def act(payload, timeout=None):
            acts.append(payload)
            return answers.pop(0)
        with patch.object(server, "_act", side_effect=act), \
                patch.object(server, "_panel_key", side_effect=lambda body: keys.append(body) or {"ok": True}), \
                patch.object(server.stage, "state", return_value={"kind": "panel"}), \
                patch.object(server.time, "sleep"):
            got = server._panel_media({"verb": verb})
        return got, acts, keys

    def test_next_on_shorts_presses_the_real_down_key_then_looks(self) -> None:
        got, acts, keys = self.press({"ok": True, "verb": "next", "key": "down", "say": "Next video",
                                      "title": "The first Short", "found": True})
        self.assertEqual([k["keys"] for k in keys], ["arrowdown"])
        self.assertEqual([a["verb"] for a in acts], ["next", "status"])
        self.assertEqual(got["title"], "The next Short", "the phone is told what is on after the key")
        self.assertEqual(got["say"], "Next video")

    def test_previous_presses_up(self) -> None:
        _, _, keys = self.press({"ok": True, "verb": "previous", "key": "up", "say": "Previous video"}, "previous")
        self.assertEqual([k["keys"] for k in keys], ["arrowup"])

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
        self.assertIn("if(got.key==='up' || got.key==='down') {await this.input({type:'key',key:got.key});", mjs)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_video_scripts_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "--test-name-pattern", "Shorts|Full screen",
                               "test/media.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [3-9]", "the tests ran, and were not only skipped")


if __name__ == "__main__":
    unittest.main()
