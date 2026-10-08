"""The play-back of 180 days (homectl/island.py `playback`, HOW.md "The play-back").

After the feast the story plays back in about one minute: the first day,
each friend made, each feast, and the speech. Every line is one the player
lived.
"""
from __future__ import annotations

import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_own_way import play
from tests.test_island_rules import LA
from homectl import island, island_story

import datetime as dt


def after(days: int) -> dt.datetime:
    return dt.datetime(2026, 10, 9, 12, tzinfo=LA) + dt.timedelta(days=days)


class Playback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.done = play("silly", "laugh", 180)
        cls.half = play("brave", "comfort", 100)

    def test_not_ready_before_the_feast(self):
        v = island.playback(self.half, "owner", after(100))
        self.assertEqual((v["ready"], v["scenes"]), (False, []))
        self.assertEqual(island.playback(island.new(7), "owner", after(0))["scenes"], [])

    def test_after_the_feast_it_plays_in_about_a_minute(self):
        v = island.playback(self.done, "owner", after(180))
        self.assertTrue(v["ready"])
        kinds = [s["kind"] for s in v["scenes"]]
        self.assertEqual(kinds[0], "first")
        self.assertEqual(kinds[-2:], ["speech", "feast"])      # it speaks, then lights the lamp
        self.assertEqual(v["scenes"][-1]["day"], 180)
        self.assertEqual(kinds.count("feast"), len(island.MONTH_ENDS))
        self.assertGreaterEqual(kinds.count("friend"), 5)
        self.assertAlmostEqual(sum(s["seconds"] for s in v["scenes"]), island.PLAYBACK_SECONDS, delta=1)
        days = [s["day"] for s in v["scenes"]]
        self.assertEqual(days, sorted(days))

    def test_every_line_is_one_the_player_lived(self):
        p = self.done["players"]["owner"]
        lived = set()
        for row in p["log"]:
            words = island_story.day_words(island.story(), row["day"])
            lived.add(words["turn"][row["turn"]].replace("{name}", p["name"]))
        v = island.playback(self.done, "owner", after(180))
        for s in v["scenes"]:
            if s["kind"] == "speech":
                self.assertEqual(s["lines"], island.own_lines(p, 180))
            else:
                self.assertIn(s["text"], lived)

    def test_each_friend_once_on_the_day_they_first_gained_a_heart(self):
        v = island.playback(self.done, "owner", after(180))
        friends = [s for s in v["scenes"] if s["kind"] == "friend"]
        self.assertEqual(len({s["with"] for s in friends}), len(friends))
        p = self.done["players"]["owner"]
        for s in friends:
            first = min(r["day"] for r in p["log"]
                        if r["turn"] == "great" and island.plan_day(r["day"])["with"] == s["with"])
            self.assertEqual(s["day"], first)     # not won earlier on day 1 or at a feast either
            self.assertNotEqual(island.plan_day(s["day"])["kind"], "feast")

    def test_it_changes_nothing(self):
        import json
        before = json.dumps(self.done, sort_keys=True)
        island.playback(self.done, "owner", after(180))
        self.assertEqual(json.dumps(self.done, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
