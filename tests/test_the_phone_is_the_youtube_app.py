"""YouTube on the phone, comments that scroll, even TikTok sound, Uber Eats.

Chris, 2026-10-25, in one message:

- "I want to be able to scroll comments in YouTube, TikTok, whatever the
  heck." The phone's scroll lands where the TV's pointer sits, over the
  video. Now `comments_up` and `comments_down` scroll the open comments
  themselves (tvos/media.js), and YouTube's comments open in its own panel
  beside the video.
- "In YouTube, while watching a video, there should be a better way to
  search up the next video. You should also put the recommended videos on
  the screen when I open the YouTube. It should pretty much just be the
  YouTube app." The phone reads the TV's own YouTube page (`list`): its
  picks on Home, Up next beside a video. Search sits above it, on its own
  face and under the video's buttons. A page with nothing to read asks the
  Mini (`/youtube/next`).
- "For TikTok I noticed that the audio can be higher in one TikTok and lower
  in another, so find a way to normalize it." TikTok sends each clip's
  loudness; the page sets each clip's volume from it. The page tests are in
  livingroom/test/media.test.mjs.
- "Can you put Uber Eats as an app?"

What a real page does was checked in the bedroom TV's engine (WebKit) with
tools/panel_probe on 2026-10-25: the list read all 20 of Up next, comments
opened, scrolled (0, 1065, 532 px) and closed, from full screen too, and the
leveler set TikTok's clips by their numbers.
"""
from __future__ import annotations

import asyncio
import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, AtTheDoor, ask
from tests.test_the_tv_os_remote import FakeHands, remote
from tests.test_youtube_search_on_the_phone import FakeChannel
import server
from homectl import activity, rtc, tvos, ytsearch

ROOT = Path(server.config.APP_DIR)
JS = (ROOT / "web" / "remote.js").read_text()
HTML = (ROOT / "web" / "remote.html").read_text()
MEDIA = (ROOT / "tvos" / "media.js").read_text()
MJS = (ROOT / "livingroom" / "server.mjs").read_text()
BROWSER = (ROOT / "livingroom" / "browser.mjs").read_text()
BRIDGE = (ROOT / "tvos" / "bridge.js").read_text()
WATCH = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

# What tvos/media.js's `list` answered beside a music video, cut short.
PAGE = {"ok": True, "verb": "list", "page": "watch", "signed": True, "playing": "dQw4w9WgXcQ", "videos": [
    {"id": "kVG-8_ww4hw", "title": "World's FUNNIEST Kid Test Answers!", "channel": "Stay Wild Reacts",
     "views": "2.6M views", "age": "1mo ago", "length": "12:58", "live": False, "short": False, "list": "", "mix": False},
    {"id": "yPYZpwSpKmA", "title": "Mix - Rick Astley", "channel": "", "views": "", "age": "",
     "length": "", "live": False, "short": False, "list": "RDyPYZpwSpKmA", "mix": True},
]}


class UberEatsIsAnAppTests(unittest.TestCase):
    def test_it_is_in_the_catalogue_with_its_own_group_and_search(self) -> None:
        app = tvos.BY_ID["ubereats"]
        self.assertEqual(app["url"], "https://www.ubereats.com/")
        self.assertEqual(app["group"], "food")
        self.assertIn({"id": "food", "name": "Food"}, tvos.GROUPS)
        self.assertIn("{q}", app["search"])
        self.assertTrue((ROOT / "livingroom" / "public" / "logos" / "ubereats.svg").is_file())

    def test_the_phone_has_it_under_all(self) -> None:
        # Home shows six apps since 2026-10-28 ("minimize the amount of apps
        # shown"); every other app, Uber Eats too, waits under All.
        self.assertNotIn("'ubereats'", JS[JS.index("const FIRST_APPS"):].split("\n")[0])
        self.assertIn("for (const g of GROUPS)", JS)


class TheRoomPassesTheNewVerbsTests(unittest.TestCase):
    VERBS = ("list", "comments_up", "comments_down")

    def test_every_door_knows_them(self) -> None:
        for verb in self.VERBS:
            self.assertEqual(tvos.validate({"type": "media", "verb": verb}), {"type": "media", "verb": verb})
            self.assertIn(verb, server.MEDIA_VERBS, "the stage must pass it to the TV page")
            self.assertIn(f"'{verb}'", MJS.split("MEDIA_VERBS=")[1].split("];")[0], "and the living room")

    def test_a_read_and_a_scroll_wait_for_no_look_after_them(self) -> None:
        # The bridge's look after a press costs a third of a second.
        self.assertIn("if(!['status','list','skip_at','comments_up','comments_down'].includes(a.verb)) out.readBack=", BRIDGE)
        self.assertIn("if(['list','comments_up','comments_down','skip_at'].includes(verb)) return got;", BROWSER)

    def test_they_are_not_presses_in_the_record(self) -> None:
        names = activity.press_names([{"type": "media", "verb": v} for v in self.VERBS + ("comments",)])
        self.assertEqual(names, ["media:comments"], "a read and a scroll are not presses")


class TheListComesBackWholeTests(unittest.TestCase):
    def test_the_phone_gets_the_page_s_videos(self) -> None:
        tv = FakeHands(src=WATCH, title="A video")
        tv.answers["media"] = PAGE
        got = remote(tv).run_all([{"type": "media", "verb": "list"}])
        self.assertTrue(got["ok"])
        self.assertEqual(got["list"]["page"], "watch")
        self.assertEqual(got["list"]["playing"], "dQw4w9WgXcQ")
        self.assertEqual([v["id"] for v in got["list"]["videos"]], ["kVG-8_ww4hw", "yPYZpwSpKmA"])

    def test_a_page_that_cannot_answer_is_no_list(self) -> None:
        tv = FakeHands(src=WATCH, title="A video")
        tv.answers["media"] = {"ok": False, "why": "Only YouTube has a list of videos here"}
        self.assertEqual(remote(tv).run_all([{"type": "media", "verb": "list"}]), {"ok": True, "list": None})

    def test_the_stage_keeps_the_videos_and_checks_each(self) -> None:
        bad = [{"id": "not-an-id"}, {"id": "aaaaaaaaaaa", "title": "x" * 500, "length": "<b>",
                                     "list": "../../etc", "live": 1}]
        got = self.kept({**PAGE, "videos": PAGE["videos"] + bad})
        ids = [v["id"] for v in got["videos"]]
        self.assertEqual(ids, ["kVG-8_ww4hw", "yPYZpwSpKmA", "aaaaaaaaaaa"], "a row with no real id is dropped")
        odd = got["videos"][2]
        self.assertEqual(len(odd["title"]), 200)
        self.assertEqual(odd["length"], "")
        self.assertEqual(odd["list"], "", "a playlist id is YouTube's own letters or nothing")
        self.assertIs(odd["live"], True)
        self.assertEqual((got["page"], got["playing"], got["signed"]), ("watch", "dQw4w9WgXcQ", True))
        self.assertNotIn("page", self.kept({"page": "<script>"}))

    @staticmethod
    def kept(body: dict) -> dict:
        """What the stage keeps of a page's answer, for the caller waiting on it."""
        server._act_result({**body, "id": 987654, "ok": True})
        with server._ACT_RESULT_COND:
            return server._ACT_RESULTS.pop(987654)

    def test_status_and_list_reach_the_phone_unchanged_through_the_stage(self) -> None:
        with patch.object(server, "_act", return_value={**PAGE, "id": 1}), \
             patch.object(server.stage, "state", return_value={"kind": "panel"}), \
             patch.object(server, "_person_took_page") as took:
            got = server._panel_media({"verb": "list"})
        self.assertEqual(got["videos"], PAGE["videos"])
        took.assert_not_called()


class TheCommentsTests(unittest.TestCase):
    def test_a_status_says_whether_comments_are_open(self) -> None:
        tv = FakeHands(src="https://www.tiktok.com/@a/video/1", title="A clip")
        tv.answers["media"] = {"ok": True, "found": False, "comments": True}
        got = remote(tv).run_all([{"type": "media", "verb": "status"}])
        self.assertEqual(got, {"ok": True, "media": None, "comments": True})

    def test_a_scroll_answers_short(self) -> None:
        tv = FakeHands(src=WATCH, title="A video")
        tv.answers["media"] = {"ok": True, "verb": "comments_down", "say": "", "comments": True}
        self.assertEqual(remote(tv).run_all([{"type": "media", "verb": "comments_down"}]),
                         {"ok": True, "comments": True})

    def test_a_scroll_with_nothing_open_says_so(self) -> None:
        tv = FakeHands(src=WATCH, title="A video")
        tv.answers["media"] = {"ok": False, "why": "No comments are open"}
        self.assertEqual(remote(tv).run_all([{"type": "media", "verb": "comments_up"}]),
                         {"ok": False, "error": "No comments are open"})

    def test_the_press_says_which_way_they_went(self) -> None:
        tv = FakeHands(src=WATCH, title="A video")
        tv.answers["media"] = {"ok": True, "found": True, "app": "youtube", "say": "Comments open", "comments": True}
        got = remote(tv).run_all([{"type": "media", "verb": "comments"}])
        self.assertEqual((got["message"], got["comments"]), ("Comments open", True))

    def test_the_page_scrolls_the_comments_box_not_the_pointer(self) -> None:
        self.assertIn("box.scrollBy({top: step, behavior: 'smooth'})", MEDIA)
        self.assertIn("'yt-change-engagement-panel-visibility-action'", MEDIA)

    def test_the_phone_sends_scroll_and_up_and_down_to_the_comments(self) -> None:
        self.assertIn("if (commentsOn() && (action.type === 'scroll' || (action.type === 'key' && (action.key === 'up' || action.key === 'down')))) {", JS)
        self.assertIn('id="comments-bar"', HTML)
        self.assertIn('data-comments-go="up"', HTML)
        self.assertIn('id="np-comments"', HTML)


class ThePhoneIsTheYouTubeAppTests(unittest.TestCase):
    def test_youtube_has_its_own_face_and_the_video_carries_it(self) -> None:
        self.assertIn("function appFace() { return tubeApp() ? 'tube' : spotApp() ? 'music' : feedApp() ? 'feed' : 'browse'; }", JS)
        self.assertIn('data-face="tube"', HTML)
        self.assertIn('id="tube-search"', HTML)
        # Since 2026-10-26 a video that starts keeps the face, and the small
        # player comes up under the list ("nothing swaps under the thumb").
        self.assertIn("const small = videoOn() && want !== 'video' && (face === 'browse' || face === 'tube');", JS)
        self.assertNotIn("return s.media.kind === 'music' ? 'music' : 'video';", JS)

    def test_a_tap_from_the_tv_s_list_adds_no_search(self) -> None:
        self.assertIn("refill(box, vids.slice(0, 40).map((v, i) => ytRow(v, '', i, {list: true, big})));", JS)
        self.assertIn("q = fromList ? '' : ytWords(ytInput.value) || q;", JS)

    def test_no_name_is_declared_twice(self) -> None:
        # remote.js is one scope: a second declaration of a name breaks the page.
        names = re.findall(r"^\s*(?:const|let|function)\s+([A-Za-z_$][\w$]*)", JS, re.M)
        mine = [n for n in names if n.startswith(("tube", "comments", "yt"))]
        self.assertEqual(len(mine), len(set(mine)), sorted({n for n in mine if mine.count(n) > 1}))

    def test_a_signed_out_home_gets_no_second_look(self) -> None:
        # YouTube's Home with nobody signed in stays empty: the phone goes
        # straight to more like the last video watched in the room.
        self.assertIn("!(list && list.page === 'home' && !list.signed)", JS)


ANSWER_NEXT = {"contents": {"twoColumnWatchNextResults": {"secondaryResults": {"secondaryResults": {"results": [
    {"lockupViewModel": {"contentId": "kVG-8_ww4hw", "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
     "contentImage": {"thumbnailViewModel": {"overlays": [{"thumbnailBottomOverlayViewModel": {
         "badges": [{"thumbnailBadgeViewModel": {"text": "12:58"}}]}}]}},
     "metadata": {"lockupMetadataViewModel": {"title": {"content": "World's FUNNIEST Kid Test Answers!"},
       "metadata": {"contentMetadataViewModel": {"metadataRows": [
           {"metadataParts": [{"text": {"content": "Stay Wild Reacts"}}]},
           {"metadataParts": [{"text": {"content": "2.6M"}}, {"text": {"content": "1mo ago"}}]}]}}}}}},
    {"lockupViewModel": {"contentId": "RDxxxxxxxxxx", "contentType": "LOCKUP_CONTENT_TYPE_PLAYLIST"}},
    {"continuationItemRenderer": {}},
]}}}}}


class TheMiniKnowsUpNextTests(AtTheDoor):
    def setUp(self) -> None:
        super().setUp()
        ytsearch._cache.clear()
        self.addCleanup(ytsearch._cache.clear)
        p = patch.object(ytsearch, "_ask_next", return_value=ANSWER_NEXT)
        self.asked = p.start()
        self.addCleanup(p.stop)

    def test_up_next_in_the_search_s_own_shape(self) -> None:
        self.assertEqual(ytsearch.parse_next(ANSWER_NEXT), [{
            "id": "kVG-8_ww4hw", "title": "World's FUNNIEST Kid Test Answers!", "channel": "Stay Wild Reacts",
            "length": "12:58", "views": "2.6M views", "age": "1mo ago", "live": False, "short": False}])

    def test_one_trip_for_a_video_and_its_case_is_kept(self) -> None:
        ytsearch.related("dQw4w9WgXcQ")
        self.assertTrue(ytsearch.related("dQw4w9WgXcQ")["cached"])
        self.assertFalse(ytsearch.related("DQW4W9WGXCQ")["cached"], "an id is not the same id in capitals")
        self.assertEqual(self.asked.call_count, 2)

    def test_a_bad_id_asks_nobody(self) -> None:
        self.assertFalse(ytsearch.related("../../x")["ok"])
        self.asked.assert_not_called()

    def test_aaron_may_ask_through_the_door(self) -> None:
        code, _, out = ask("/youtube/next?v=dQw4w9WgXcQ", who=AARON)
        self.assertEqual(code, 200)
        self.assertEqual([v["id"] for v in json.loads(out)["results"]], ["kVG-8_ww4hw"])

    def test_it_rides_the_wi_fi_line_too(self) -> None:
        channel = FakeChannel()
        asyncio.run(rtc._hear(rtc._Line(None), channel, json.dumps({"id": "next-001", "yt": {"next": "dQw4w9WgXcQ"}}),
                              lambda room, actions: (500, {})))
        self.assertEqual(channel.sent[1]["out"]["results"][0]["id"], "kVG-8_ww4hw")


class EveryTikTokAtOneLevelTests(unittest.TestCase):
    def test_only_tiktok_is_levelled_and_by_its_own_numbers(self) -> None:
        self.assertIn("if (app === 'tiktok') levelOn();", MEDIA)
        self.assertIn("var LEVEL_DB = -18;", MEDIA)
        self.assertIn("o.video.volumeInfo", MEDIA)

    def test_it_never_takes_the_sound_into_web_audio(self) -> None:
        # TikTok's first clip is already in a Web Audio chain of its own, and
        # a second source on it throws (WebKit, 2026-10-25).
        self.assertNotIn("createMediaElementSource", MEDIA)


if __name__ == "__main__":
    unittest.main()
