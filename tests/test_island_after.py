"""After day 180 (homectl/island.py `free_day`, HOW.md "After day 180").

The island goes on: a free day each day from story/free.json, the season in
the news once a week, and room for a second story.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile
from homectl import island, island_story

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import island_sim  # noqa: E402


class AfterTheStory(unittest.TestCase):
    def test_sixty_days_past_the_end_have_every_line(self):
        self.assertEqual(island_sim.past_end_probe(), [])

    def test_the_story_days_are_not_free(self):
        for day in (1, 90, 180):
            self.assertIsNone(island.free_day(day))
            self.assertEqual(island.plan_day(day)["day"], day)

    def test_free_days_come_round_in_order(self):
        free = island.story()["free"]["days"]
        self.assertGreaterEqual(len(free), 7)
        for day in range(181, 181 + 3 * len(free)):
            plan = island.plan_day(day)
            self.assertEqual(plan["kind"], "free")
            self.assertEqual(plan["day"], day)
            self.assertEqual(plan["with"], free[(day - 181) % len(free)]["with"])
            self.assertIn(plan["fits"], island.day_tones({"seed": 1}, "owner", day))

    def test_a_month_of_free_days_has_no_repeat(self):
        free = island.story()["free"]["days"]
        self.assertGreaterEqual(len(free), 28)
        moments = [d["moment"] for d in free]
        self.assertEqual(len(set(moments)), len(moments))
        for a, b in zip(free, free[1:] + free[:1]):
            self.assertNotEqual(a["with"], b["with"], "one friend two days in a row")

    def test_every_free_line_is_plain_and_fits(self):
        free = island.story()["free"]
        cast, places = island.story()["cast"], island.story()["places"]
        for d in free["days"]:
            self.assertIn(d["with"], cast)
            self.assertIn(d["at"], places)
            self.assertIn(d["fits"], d["pep"])
            self.assertEqual(len(d["pep"]), 3)
            self.assertEqual(set(d["turn"]), {"great", "ok", "oops"})
            self.assertEqual(set(d["evening"]), {"great", "ok", "oops"})
            self.assertEqual(set(d["answers"]), set(island.ANSWERS))
            for where, text, limit in island_story._day_lines(d):
                self.assertEqual(island_story.line_faults(text, limit), [], f"{d['with']} {where}: {text}")
        self.assertEqual(set(free["seasons"]), {"spring", "summer", "autumn", "winter"})
        for text in free["seasons"].values():
            self.assertEqual(island_story.line_faults(text, island_story.NEWS_MAX), [], text)

    def test_the_first_free_day_of_a_week_tells_the_season(self):
        seasons = island.story()["free"]["seasons"]
        for date, season in (("2027-04-05", "spring"), ("2027-07-05", "summer"),
                             ("2026-10-05", "autumn"), ("2027-01-05", "winter")):
            p = {"date": date}
            self.assertEqual(island.news_of(p, 181), seasons[season])
            self.assertEqual(island.news_of(p, 188), seasons[season])
            self.assertEqual(island.news_of(p, 182), island.plan_day(182)["news"])
        self.assertEqual(island.news_of({"date": "2027-04-05"}, 180),
                         island_story.day_words(island.story(), 180)["news"])

    def test_the_phone_names_the_free_weeks(self):
        self.assertEqual(island.plan_day(181)["week_name"], "Island days")
        self.assertNotIn("week_name", island.plan_day(180))
        isl = island.new(7)
        island.act_in_place(isl, "me", {"action": "start", "name": "Pip", "house": 7}, island_sim.at(0, 8))
        isl["players"]["me"]["day"] = 181
        self.assertEqual(island.view(isl, "me", island_sim.at(0, 9))["week_name"], "Island days")
        isl["players"]["me"]["day"] = 180
        self.assertEqual(island.view(isl, "me", island_sim.at(0, 9))["week_name"], "The feast of lights")

    def test_no_feast_or_hill_move_after_the_end(self):
        isl = island.new(1)
        isl["players"]["owner"] = {"day": 200}
        self.assertIsNone(island.feast(isl))
        self.assertEqual(island.hill(isl)["does"], None)


if __name__ == "__main__":
    unittest.main()
