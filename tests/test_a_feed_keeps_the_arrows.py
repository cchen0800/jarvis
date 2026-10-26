"""TikTok and Instagram Reels keep the arrows, and OK plays or pauses.

Seen on 2026-10-04. Chris opened TikTok from the phone, turned the pad to
Arrows, and pressed Down, Down, OK, OK. The two Downs went to the next video,
which is TikTok's own key. The two OKs did nothing, because TikTok's website
has no use for Enter. He then went back to the pointer to pause.

A second fault sat under it. The phone shows playback buttons when the page
has a video of four minutes or more that covers a quarter of the screen. On
the real TikTok that is one clip in three, so the pad turned into a time bar
in the middle of a scroll, and back again on the next short clip.

The rule, the same in both rooms:

- an app marked `feed` in tvos/apps.json (TikTok, Instagram) opens on Arrows,
  where the room lists the "feed" feature;
- Up and Down go in as they are: they are the site's own previous and next;
- OK plays or pauses the video on screen (homectl/tvos.py _ok_is_play_pause,
  livingroom/server.mjs okIsPlayPause). A real Enter still goes in when the
  page has a link, a button or a box selected, or when the TV does not say;
- tvos/media.js never reports a film on those two sites, so the phone keeps
  its pad there.
"""
from __future__ import annotations

import dataclasses
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import tvos
import server
from tests.test_the_tv_os_remote import FakeHands, remote as plain_remote

TIKTOK = "https://www.tiktok.com/foryou"
REELS = "https://www.instagram.com/reels/Dd9NV9AjQ48/"
OK = {"type": "key", "key": "enter"}
DOWN = {"type": "key", "key": "down"}
ROOT = Path(server.config.APP_DIR)


class Feed(FakeHands):
    """A TV with a feed open, that can say what its page has selected."""

    def __init__(self, src=TIKTOK, selected=None):
        super().__init__(src=src, title="TikTok")
        self.selected: dict | None = {} if selected is None else selected
        self.blind = False            # the TV does not answer the question

    def remote(self) -> tvos.Remote:
        r = plain_remote(self)
        r.hands = dataclasses.replace(
            r.hands, selected=lambda: None if self.blind else dict(self.selected))
        return r

    def did(self) -> list[tuple]:
        return [c[:2] for c in self.calls if c[0] in ("keys", "media")]


class OkPlaysAndPausesTests(unittest.TestCase):
    def test_ok_on_tiktok_pauses_the_video_and_sends_no_enter(self) -> None:
        tv = Feed()
        got = tv.remote().run_all([OK])
        self.assertEqual(tv.did(), [("media", "toggle")])
        self.assertTrue(got["ok"])

    def test_ok_on_reels_too(self) -> None:
        tv = Feed(src=REELS)
        tv.remote().run_all([OK])
        self.assertEqual(tv.did(), [("media", "toggle")])

    def test_the_page_has_focus_on_the_video_itself_after_a_click(self) -> None:
        # The real TikTok, 2026-10-04: a click on the video leaves its
        # <section> selected, which is not a thing to press.
        tv = Feed(selected={"tag": "section"})
        tv.remote().run_all([OK])
        self.assertEqual(tv.did(), [("media", "toggle")])

    def test_a_search_box_a_button_and_a_link_get_the_real_enter(self) -> None:
        for tag in ("input", "button", "a", "textarea"):
            tv = Feed(selected={"tag": tag})
            tv.remote().run_all([OK])
            self.assertEqual(tv.did(), [("keys", "enter")], tag)

    def test_a_tv_that_does_not_say_gets_the_real_enter(self) -> None:
        tv = Feed()
        tv.blind = True
        tv.remote().run_all([OK])
        self.assertEqual(tv.did(), [("keys", "enter")])

    def test_a_video_that_will_not_pause_is_said_in_words(self) -> None:
        tv = Feed()
        tv.answer = {"ok": False, "why": "nothing is playing on this page"}
        got = tv.remote().run_all([OK])
        self.assertEqual(got, {"ok": False, "error": "nothing is playing on this page"})


class TheArrowsAreTheSitesOwnTests(unittest.TestCase):
    def test_up_and_down_go_in_as_they_are_with_no_tab(self) -> None:
        tv = Feed()
        tv.remote().run_all([DOWN, DOWN, {"type": "key", "key": "up"}])
        self.assertEqual(tv.did(), [("keys", "arrowdown"), ("keys", "arrowdown"), ("keys", "arrowup")])

    def test_the_other_keys_are_left_alone(self) -> None:
        tv = Feed()
        tv.remote().run_all([{"type": "key", "key": k} for k in ("escape", "space", "tab")])
        self.assertEqual(tv.did(), [("keys", "escape"), ("keys", "space"), ("keys", "tab")])


class OnlyFeedsTests(unittest.TestCase):
    def test_tiktok_and_instagram_are_the_feeds_today(self) -> None:
        self.assertEqual([a["id"] for a in tvos.APPS if a.get("feed")], ["tiktok", "instagram"])
        self.assertFalse(any(a.get("feed") and a.get("arrows") for a in tvos.APPS),
                         "a feed gets no waking Tab: it would move TikTok's own focus")

    def test_ok_on_netflix_youtube_and_hbo_max_is_enter(self) -> None:
        for src in ("https://www.netflix.com/browse", "https://www.youtube.com/",
                    "https://play.hbomax.com/"):
            tv = Feed(src=src, selected={"tag": "a"})
            tv.remote().run_all([OK])
            self.assertEqual(tv.did(), [("keys", "enter")], src)

    def test_a_room_that_cannot_read_the_page_keeps_enter_and_does_not_claim_the_feature(self) -> None:
        fake = FakeHands(src=TIKTOK)
        r = plain_remote(fake)
        r.run_all([OK])
        self.assertEqual([c[:2] for c in fake.calls if c[0] in ("keys", "media")], [("keys", "enter")])
        self.assertNotIn("feed", r.status()["features"])
        self.assertIn("feed", Feed().remote().status()["features"])


class ThePhoneOpensAFeedOnArrowsTests(unittest.TestCase):
    def test_the_page_is_told_which_apps_are_feeds(self) -> None:
        with patch.object(server, "_tvos", side_effect=RuntimeError("no stage")):
            apps = {a["id"]: a for a in json.loads(server._remote_boot())["apps"]}
        self.assertIs(apps["tiktok"].get("feed"), True)
        self.assertIs(apps["instagram"].get("feed"), True)
        self.assertNotIn("feed", apps["youtube"])

    def test_a_feed_has_its_own_card_and_its_pad_starts_on_the_pointer(self) -> None:
        # Since 2026-10-26 a feed is one card to swipe (tests/
        # test_a_feed_has_its_own_buttons.py). Its pad is for a sign-in
        # sheet, so it starts on the pointer like any other app.
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("const first = a && a.arrows && features().has('arrows') ? 'arrows' : 'pointer';", js)
        self.assertNotIn("(a.feed && features().has('feed'))", js)


class ThePhoneKeepsItsPadTests(unittest.TestCase):
    def test_the_video_script_never_finds_a_film_in_a_feed(self) -> None:
        js = (ROOT / "tvos" / "media.js").read_text()
        self.assertIn("var feed = app === 'tiktok' || app === 'instagram';", js)
        self.assertIn("if (feed) return null;", js)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_video_scripts_own_tests_pass(self) -> None:
        # tvos/media.js run against pretend TikTok, Shorts and YouTube pages.
        done = subprocess.run(["node", "--test", "--test-name-pattern", "feed|Shorts|Full screen",
                               "test/media.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [4-9]", "the tests ran, and were not only skipped")


class TheLivingRoomHasTheSameRuleTests(unittest.TestCase):
    def test_the_same_rule_in_both_servers(self) -> None:
        mjs = (ROOT / "livingroom" / "server.mjs").read_text()
        self.assertIn("async function okIsPlayPause()", mjs)
        self.assertIn("browser.selected && browser.media?['feed']:[]", mjs)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_the_living_rooms_own_tests_pass(self) -> None:
        done = subprocess.run(["node", "--test", "--test-name-pattern", "OK in a feed|Skip to Main Content",
                               "test/server.test.mjs"],
                              cwd=ROOT / "livingroom", capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-500:])
        self.assertRegex(done.stdout, r"\bpass [2-9]", "the tests ran, and were not only skipped")


if __name__ == "__main__":
    unittest.main()
