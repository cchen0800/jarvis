"""X's videos play one at a time and full screen on the bedroom TV.

Chris, 2026-12-29: "Do we have a build for Twitter videos much like reels
and TikToks", then "Build it". X's website has no such page, so
tvos/xfeed.js makes one out of the list X already loaded, and the phone's
feed card works it with the buttons it has for TikTok and Reels.

The page's own checks are tools/panel_probe/x-feed.json (WebKit) and
tools/x_feed_real.py (the real server and the real TV app). This file holds
the parts in Python.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import autofull, tvos
import server
from tests.test_a_feed_keeps_the_arrows import Feed
from tests.test_the_tv_os_remote import FakeHands, remote

ROOT = Path(server.config.APP_DIR)


class XIsAFeedInTheBedroomTests(unittest.TestCase):
    def test_only_the_bedroom_has_it(self) -> None:
        self.assertEqual(tvos.BY_ID["x"]["feed_in"], ["bedroom"])
        self.assertNotIn("feed", tvos.BY_ID["x"], "the living room PC has no such script")
        self.assertTrue(tvos.is_feed("x"))
        self.assertTrue(tvos.is_feed("tiktok"))
        self.assertFalse(tvos.is_feed("youtube"))
        self.assertFalse(tvos.is_feed(None))

    def test_the_phone_is_told_the_room(self) -> None:
        self.assertIn('"feed_in":["bedroom"]', server._remote_boot())
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("(a.feed || (a.feed_in || []).includes(room.key))", js)
        self.assertIn("new Set(['youtube', 'tiktok', 'instagram', 'x'])", js)

    def test_ok_plays_and_pauses(self) -> None:
        tv = Feed(src="https://x.com/home")
        tv.remote().run_all([{"type": "key", "key": "enter"}])
        self.assertEqual(tv.did(), [("media", "toggle")])


class TheScriptRidesInFrontOfTheVideoControlsTests(unittest.TestCase):
    def run_on(self, host: str, own: str) -> str:
        """Which script answers a press on this site. `own` is what the
        feed answers, and media.js is a stand-in that says so."""
        whole = server._media_script()
        feed = (ROOT / "tvos" / "xfeed.js").read_text().strip()
        media = (ROOT / "tvos" / "media.js").read_text().strip()
        self.assertEqual((whole.count(feed), whole.count(media)), (1, 1))
        whole = whole.replace(feed, f"(function(){{return {own}}})").replace(media, "(function(){return 'media'})")
        code = f"var location={{hostname:{json.dumps(host)}}};console.log(({whole})('status',{{}}))"
        return subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_x_gets_the_feed_and_every_other_site_does_not(self) -> None:
        for host in ("x.com", "www.x.com", "mobile.x.com"):
            self.assertEqual(self.run_on(host, "'feed'"), "feed", host)
        for host in ("www.netflix.com", "netflix.com", "notx.com", "www.youtube.com", "x.com.evil.test"):
            self.assertEqual(self.run_on(host, "'feed'"), "media", host)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_a_press_the_feed_does_not_take_goes_to_the_video_controls(self) -> None:
        self.assertEqual(self.run_on("x.com", "null"), "media")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_whole_file_reads_as_one_function(self) -> None:
        # The TV wraps it as `(<file>)(verb, arg)`.
        code = "new Function('return (\\n'+require('fs').readFileSync(0,'utf8')+'\\n)')"
        done = subprocess.run(["node", "-e", code], input=server._media_script(), capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-300:])


class TheMiniWakesTheFeedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.t = 0.0
        autofull._RUN["bedroom"] = "x"

    def run_wake(self, answers) -> str:
        left = list(answers)

        def read():
            got = left.pop(0) if left else None
            if isinstance(got, Exception):
                raise got
            return got

        def sleep(s):
            self.t += s
        return autofull.run_wake("bedroom", "x", read, sleep=sleep, now=lambda: self.t)

    def test_it_reads_until_the_feed_answers(self) -> None:
        self.assertEqual(self.run_wake([None, {"ok": False}, OSError("no"), {"app": None}, {"app": "x"}]), "on")

    def test_a_sign_in_page_is_given_up_on(self) -> None:
        self.assertEqual(self.run_wake([]), "gave up")
        self.assertLess(self.t, autofull.WAIT_S + 1)

    def test_another_app_takes_over(self) -> None:
        autofull._RUN["bedroom"] = "dQw4w9WgXcQ"
        self.assertEqual(self.run_wake([{"app": "x"}]), "newer")

    def test_opening_x_wakes_it_and_opening_tiktok_does_not(self) -> None:
        seen = []
        real, autofull.wake = autofull.wake, lambda room, app, read: seen.append((room, app))
        self.addCleanup(setattr, autofull, "wake", real)
        r = remote(FakeHands())
        r.run_all([{"type": "launch", "service": "x"}])
        r.run_all([{"type": "launch", "service": "tiktok"}])
        self.assertEqual(seen, [("bedroom", "x")])


if __name__ == "__main__":
    unittest.main()
