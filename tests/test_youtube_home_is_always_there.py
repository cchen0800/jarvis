"""YouTube's Home stays on the phone while a video plays.

Chris, 2026-12-16: "make it so I can always go back home on YouTube in the
app and see recommended videos. It's too hard to find videos." Before, the
TV's picks showed on the phone only while the TV sat on YouTube's home page.
With a video on, the phone had Up next and no way back.

Now the TV's page reads YouTube's home behind the video (tvos/media.js; its
page tests are in livingroom/test/media.test.mjs), and the Mini adds videos
based on what the room watched last (`/youtube/picks`).
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_the_phone_is_the_youtube_app import PAGE, TheListComesBackWholeTests
from tests.test_the_tv_os_remote import FakeHands, remote
import server
from homectl import activity, ytsearch

NOW = 1_797_000_000.0
A, B, C = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"


def vid(i: str, short: bool = False) -> dict:
    return {"id": i, "title": i, "channel": "", "views": "", "age": "", "length": "", "live": False, "short": short}


def seen(room: str, v: str, at: int, t: float, path: str = "watch?v=") -> dict:
    return {"t": t, "kind": "screen", "room": room,
            "screen": {"app": "youtube", "url": f"https://www.youtube.com/{path}{v}", "video": {"at": at}}}


class ThePicksReachThePhoneTests(unittest.TestCase):
    def test_the_stage_keeps_the_picks_and_checks_each(self) -> None:
        got = TheListComesBackWholeTests.kept({**PAGE, "home": PAGE["videos"] + [{"id": "no"}], "home_wait": 1})
        self.assertEqual([v["id"] for v in got["home"]], [v["id"] for v in PAGE["videos"]])
        self.assertIs(got["home_wait"], True)

    def test_the_room_hands_them_on(self) -> None:
        tv = FakeHands(src="https://www.youtube.com/watch?v=" + A, title="A video")
        tv.answers["media"] = {**PAGE, "home": [vid(B)], "home_wait": True}
        got = remote(tv).run_all([{"type": "media", "verb": "list"}])["list"]
        self.assertEqual([v["id"] for v in got["home"]], [B])
        self.assertIs(got["home_wait"], True)


class WhatTheRoomWatchedTests(unittest.TestCase):
    def test_newest_first_in_that_room_and_only_what_was_watched(self) -> None:
        rows = [seen("living", A, 200, NOW - 500), seen("living", B, 40, NOW - 400),
                seen("living", C, 3, NOW - 300), seen("bedroom", "ddddddddddd", 90, NOW - 200),
                seen("living", "eeeeeeeeeee", 90, NOW - 40 * 86400), seen("living", A, 260, NOW - 100)]
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "a.jsonl"
            log.write_text("\n".join(json.dumps(r) for r in rows))
            self.assertEqual(activity.videos_watched("living", log, NOW), [A, B])

    def test_one_from_each_in_turn_and_nothing_twice(self) -> None:
        after = {A: [vid("1" * 11), vid("2" * 11), vid(B)], B: [vid("3" * 11), vid("1" * 11)]}
        with patch.object(ytsearch, "related", side_effect=lambda v: {"ok": True, "results": after[v]}):
            got = ytsearch.picks([A, B])
        self.assertEqual([v["id"] for v in got["results"]], ["1" * 11, "3" * 11, "2" * 11])

    def test_a_room_with_no_history_asks_nobody(self) -> None:
        with patch.object(ytsearch, "related") as ask:
            self.assertEqual(ytsearch.picks([]), {"ok": True, "results": []})
        ask.assert_not_called()

    def test_a_guest_gets_the_living_room_only(self) -> None:
        self.assertIn("/youtube/picks", server.REMOTE_PATHS)
        asked = []
        with patch.object(server.activity_mod, "videos_watched", side_effect=lambda r: asked.append(r) or []):
            server._youtube_picks({"room": "bedroom", "role": server.LIVING_ROOM_REMOTE})
            server._youtube_picks({"room": "bedroom", "role": "owner"})
            server._youtube_picks({"room": "living"})
        self.assertEqual(asked, ["living", "bedroom", "living"])


if __name__ == "__main__":
    unittest.main()
