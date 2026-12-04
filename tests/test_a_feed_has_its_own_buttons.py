"""TikTok and Reels get Like, Comments, Save and Pause, the sound on, and
Home stays Home.

Chris, 2026-10-11, three faults in one message.

"Whenever I press the home button, it always flicks back to the home screen
and then back to the playback controls or whatever app I'm on and then goes
back to the home screen." The phone draws Home at the press. The TV closes
its app a moment later, so a read made in between, or one that left before
the press, still names the app, and the phone believed it. Now the phone
keeps Home until the TV agrees, for six seconds at most (homeSaid and
homeHeld in web/remote.js, the same hold the screensaver has).

"TikTok, I want the ability to open up comments", and the same on Reels.
With one of them open as an app the phone had the pad and nothing else. Now
a row under the pad has the site's own Like, Comments, Save and Pause. They
are media verbs, so they ride the road the video buttons already have in
both rooms, and tvos/media.js presses the button on the clip on screen.

"The audio being muted from the get go when I open up reels." Reels starts
every clip muted until its own speaker button is pressed. tvos/media.js now
keeps a watch on a feed's page that turns the sound on.

The day after: "I also want a button for speed control for 2x speed on tik
tok." A 2x key sits beside Type and Full screen on a feed. It is one more
media verb, `speed`, that the page switches between 2x and 1x. TikTok puts
each new clip back to 1x, so tvos/media.js keeps the speed on the page.

The robot's taps for all of it are in tools/remote_rpa.mjs (steps 13b and
13c), and the TV script's own tests are in livingroom/test/media.test.mjs.
"""
from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import activity, tvos
import server
from tests.test_the_tv_os_remote import FakeHands, remote

ROOT = Path(server.config.APP_DIR)
TIKTOK = "https://www.tiktok.com/foryou"
REELS = "https://www.instagram.com/reels/"


class TheRoomTakesThePressTests(unittest.TestCase):
    def test_comments_and_save_are_presses_the_room_knows(self) -> None:
        for verb in ("comments", "save", "like", "speed"):
            self.assertEqual(tvos.validate({"type": "media", "verb": verb}), {"type": "media", "verb": verb})
            self.assertIn(verb, server.MEDIA_VERBS, "the stage must pass it to the TV page")
        with self.assertRaises(ValueError):
            tvos.validate({"type": "media", "verb": "share"})

    def test_a_press_goes_to_the_page_and_its_words_come_back(self) -> None:
        for src in (TIKTOK, REELS):
            tv = FakeHands(src=src, title="A feed")
            tv.answers["media"] = {"ok": True, "found": False, "say": "Comments open"}
            got = remote(tv).run_all([{"type": "media", "verb": "comments"}])
            self.assertEqual([c[:2] for c in tv.calls if c[0] == "media"], [("media", "comments")])
            self.assertTrue(got["ok"])
            self.assertEqual(got["message"], "Comments open")
            self.assertIsNone(got["media"], "a feed is still never a film to the phone")

    def test_a_page_with_no_such_button_says_so(self) -> None:
        tv = FakeHands(src=REELS, title="Reels")
        tv.answers["media"] = {"ok": False, "why": "No comments button on screen"}
        got = remote(tv).run_all([{"type": "media", "verb": "comments"}])
        self.assertEqual(got, {"ok": False, "error": "No comments button on screen"})

    def test_the_room_says_it_has_the_buttons(self) -> None:
        features = remote(FakeHands()).status()["features"]
        self.assertIn("feed_buttons", features)
        self.assertIn("feed_speed", features)
        mjs = (ROOT / "livingroom" / "server.mjs").read_text()
        self.assertIn("...(browser.media?['feed_buttons','feed_speed']:[])", mjs)
        self.assertRegex(mjs, r"MEDIA_VERBS=\[[^\]]*'comments','save','speed'[,\]]")

    def test_the_press_has_a_name_in_the_record(self) -> None:
        self.assertEqual(activity.press_names([{"type": "media", "verb": "comments"},
                                               {"type": "media", "verb": "save"}]), ["media:comments", "media:save"])

    def test_the_answer_from_the_tv_page_keeps_its_words(self) -> None:
        # server._act_result drops what it does not know (the pretend TV
        # skips it, which hid a fault once). `say` and `why` must pass.
        server._act_result({"id": 990071, "ok": True, "verb": "comments", "say": "Comments open", "found": False})
        got = server._ACT_RESULTS.pop(990071)
        self.assertEqual((got["say"], got["found"], got["ok"]), ("Comments open", False, True))
        server._act_result({"id": 990072, "ok": False, "why": "No comments button on screen"})
        self.assertEqual(server._ACT_RESULTS.pop(990072)["why"], "No comments button on screen")


class ThePhoneShowsTheRowTests(unittest.TestCase):
    PAGE = (ROOT / "web" / "remote.html").read_text()
    JS = (ROOT / "web" / "remote.js").read_text()

    def test_three_buttons_down_the_side_of_the_card(self) -> None:
        # Since 2026-10-26 a feed is one card to swipe, as the app itself is
        # used, and the tap on it is the pause (the log: Down 288 presses,
        # Comments 53, the rest 5 between them).
        face = self.PAGE.split('data-face="feed"', 1)[1].split('data-face="video"', 1)[0]
        rail = face.split('class="feed-rail"', 1)[1].split("</div>", 1)[0]
        for verb in ("like", "comments", "save"):
            self.assertIn(f'data-feed-do="{verb}"', rail)
        self.assertNotIn('data-feed-do="toggle"', self.PAGE)
        self.assertIn("tvAction({type: 'media', verb: 'toggle'})", self.JS)

    def test_only_on_a_feed_and_only_where_the_tv_can_press_them(self) -> None:
        self.assertIn("return Boolean(a && a.feed && features().has('feed_buttons'));", self.JS)
        self.assertIn("function appFace() { return tubeApp() ? 'tube' : spotApp() ? 'music' : feedApp() ? 'feed' : 'browse'; }", self.JS)
        self.assertIn("await tvAction({type: 'media', verb})", self.JS)
        # A swipe is the TV's own Up and Down, so with the comments open it
        # scrolls them (send).
        self.assertIn("send({type: 'key', key: next ? 'down' : 'up'});", self.JS)


class TheFeedPlaysAtTwiceTheSpeedTests(unittest.TestCase):
    PAGE = (ROOT / "web" / "remote.html").read_text()
    JS = (ROOT / "web" / "remote.js").read_text()
    TV = (ROOT / "tvos" / "media.js").read_text()

    def test_the_press_reaches_the_page_and_the_words_come_back(self) -> None:
        tv = FakeHands(src=TIKTOK, title="TikTok")
        tv.answers["media"] = {"ok": True, "found": False, "say": "2x speed"}
        got = remote(tv).run_all([{"type": "media", "verb": "speed"}])
        self.assertEqual([c[:2] for c in tv.calls if c[0] == "media"], [("media", "speed")])
        self.assertEqual(got["message"], "2x speed")
        self.assertEqual(activity.press_names([{"type": "media", "verb": "speed"}]), ["media:speed"])

    def test_the_key_sits_under_the_feed_and_shows_only_where_the_tv_can(self) -> None:
        tools = self.PAGE.split('id="feed-tools"', 1)[1].split("</div>", 1)[0]
        self.assertIn('id="feed-speed" data-feed-do="speed" aria-pressed="false"', tools)
        self.assertIn(" hidden>", tools.split('id="feed-speed"', 1)[1].split("</button>", 1)[0])
        self.assertIn("const on = a && f.has('feed_speed') ? room.key + ' ' + a.id : '';", self.JS)
        self.assertIn('id="i-speed"', self.PAGE)

    def test_the_key_is_lit_from_the_tvs_own_answer(self) -> None:
        self.assertIn("if (verb === 'speed') b.setAttribute('aria-pressed', String(/^2x/.test(out.message || '')));", self.JS)
        self.assertIn('.tool[aria-pressed="true"]', (ROOT / "web" / "remote.css").read_text())
        # An app that opens again starts at the site's own speed.
        self.assertGreaterEqual(self.JS.count("speedOff();"), 3)
        self.assertEqual(self.JS.count("function speedOff("), 1)

    def test_the_page_keeps_the_speed_for_each_new_clip(self) -> None:
        self.assertIn("document.addEventListener('playing', speedKeep, true)", self.TV)
        self.assertIn("if (!w || w.rate === 1) return;", self.TV, "nothing is held at 1x")


class HomeStaysHomeTests(unittest.TestCase):
    JS = (ROOT / "web" / "remote.js").read_text()

    def test_home_holds_until_the_tv_agrees(self) -> None:
        self.assertIn("s.homeSaid = {was: tvShows(s.status), until: Date.now() + 6000};", self.JS)
        go = self.JS.split("function goHome()", 1)[1].split("\n  }", 1)[0]
        self.assertIn("homeSaid(s);", go)
        poll = self.JS.split("async function poll(", 1)[1].split("\n  }", 1)[0]
        self.assertIn("homeHeld(s);", poll)

    def test_the_hold_ends_for_anything_opened_after_the_press(self) -> None:
        held = self.JS.split("function homeHeld(s)", 1)[1].split("\n  }", 1)[0]
        for way_out in ("s.opening", "Date.now() > said.until", "tvShows(x) !== said.was", "atHome(x)"):
            self.assertIn(way_out, held)
        # Ultra scroll, a game and a press the TV refused end it too.
        self.assertGreaterEqual(self.JS.count("homeSaid = null"), 4)

    def test_one_name_one_thing_in_the_phone_script(self) -> None:
        # web/remote.js is one scope: a second function of the same name
        # takes the place of the first with no error.
        for name in ("homeSaid", "homeHeld"):
            self.assertEqual(self.JS.count(f"function {name}("), 1)
        self.assertEqual(self.JS.count("const tvShows ="), 1)
        self.assertNotIn("function tvShows(", self.JS)


class TheSoundIsOnInAFeedTests(unittest.TestCase):
    JS = (ROOT / "tvos" / "media.js").read_text()

    def test_reels_own_speaker_button_is_pressed_first(self) -> None:
        self.assertIn("igIcon('Audio is muted')", self.JS)
        self.assertIn("window.__jarvisSound.quiet = true", self.JS, "a mute from the room must hold")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_tv_scripts_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "--test-name-pattern", "feed", "test/media.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [3-9]", "the tests ran, and were not only skipped")


if __name__ == "__main__":
    unittest.main()
