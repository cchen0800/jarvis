"""Which episode is on, from the TV's page to the phone (2026-12-21).

tvos/media.js reads it (livingroom/test/episode.test.mjs). This is the rest of
the bedroom's trip: server.py drops any field it does not know, so an
episode that is not on its list never arrives and nothing says so.
"""
import unittest

import server
from homectl import activity, tvos

EP = {"show": "Severance", "season": 1, "number": 4, "name": "The You You Are"}


class TheEpisode(unittest.TestCase):
    def test_the_whole_trip(self) -> None:
        server._act_result({"id": 91, "ok": True, "found": True, "title": "x", "episode": dict(EP, evil=1)})
        self.assertEqual(tvos._media_row(server._ACT_RESULTS[91])["episode"], EP)

    def test_a_film_has_none(self) -> None:
        server._act_result({"id": 92, "ok": True, "found": True, "title": "Elf", "episode": None})
        self.assertIsNone(tvos._media_row(server._ACT_RESULTS[92])["episode"])

    def test_the_page_is_not_trusted(self) -> None:
        got = server._episode_row({"show": "s" * 900, "season": True, "number": 1e12, "name": "n" * 900})
        self.assertEqual((len(got["show"]), got["season"], got["number"], len(got["name"])), (120, None, None, 120))
        for bad in ("S1 E2", [1], {}, {"show": "Only a show"}, {"number": float("nan")}):
            self.assertIsNone(server._episode_row(bad))

    def test_the_record_of_presses_says_it(self) -> None:
        self.assertEqual(activity.video_of({"title": "x", "episode": EP})["episode"], "S1 E4")
        self.assertNotIn("episode", activity.video_of({"title": "x", "episode": None}))


if __name__ == "__main__":
    unittest.main()
