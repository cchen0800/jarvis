"""The Story tab (homectl/island.py `path`, HOW.md "The Story tab").

The 26 weeks as a path. A week that is done keeps its own lines, day by day.
A week that is not reached has its name only.
"""
from __future__ import annotations

import json
import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at, started
from homectl import island


def play_days(isl: dict, n: int) -> dict:
    """Play n whole days from 2026-10-09, one a calendar day, each with the tone that fits."""
    for i in range(n):
        day = 9 + i
        isl = island.act(isl, "owner", {"action": "read"}, at(9, day=day))
        tone = island.plan_day(isl["players"]["owner"]["day"])["fits"]
        isl = island.act(isl, "owner", {"action": "pep", "tone": tone}, at(10, day=day))
        isl = island.act(isl, "owner", {"action": "answer", "pick": "laugh"}, at(18, day=day))
        isl = island.act(isl, "owner", {"action": "sleep"}, at(21, day=day))
    return isl


class Path(unittest.TestCase):
    def test_no_smiski_has_no_path(self):
        v = island.path(island.new(7), "owner", at(9))
        self.assertEqual((v["smiski"], v["weeks"]), (None, []))

    def test_day_one_is_26_names_and_nothing_played(self):
        v = island.path(started(), "owner", at(9))
        self.assertEqual(len(v["weeks"]), 26)
        self.assertEqual(v["week"], 1)
        self.assertEqual(v["weeks"][0], {"week": 1, "name": "The box on the beach", "state": "now", "days": []})
        self.assertTrue(all(w["state"] == "later" and w["days"] == [] for w in v["weeks"][1:]))

    def test_a_played_week_keeps_its_own_lines_day_by_day(self):
        isl = play_days(started(), 8)
        v = island.path(isl, "owner", at(9, day=17))
        self.assertEqual(v["week"], 2)
        one, two, three = v["weeks"][:3]
        self.assertEqual((one["state"], two["state"], three["state"]), ("done", "now", "later"))
        self.assertEqual([d["day"] for d in one["days"]], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual([d["day"] for d in two["days"]], [8])
        log = {r["day"]: r for r in isl["players"]["owner"]["log"]}
        for d in one["days"] + two["days"]:
            words = island.island_story.day_words(island.story(), d["day"])
            row = log[d["day"]]
            fill = lambda t: t.replace("{name}", "Pip")     # noqa: E731
            self.assertEqual(d["pep"], fill(words["pep"][row["pep"]]))
            self.assertEqual(d["turn"], fill(words["turn"][row["turn"]]))
            self.assertEqual(d["evening"], fill(words["evening"][row["turn"]]))
            self.assertEqual(d["answer"], fill(words["answers"]["laugh"]))
        self.assertNotIn("{name}", json.dumps(v))
        self.assertEqual(three["days"], [])

    def test_a_day_with_no_answer_has_no_answer_line(self):
        isl = started()
        isl = island.act(isl, "owner", {"action": "read"}, at(9))
        isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(1)["fits"]}, at(10))
        v = island.path(isl, "owner", at(9, day=10))      # it went to bed untold
        first = v["weeks"][0]["days"][0]
        self.assertEqual(first["day"], 1)
        self.assertIsNone(first["answer"])
        self.assertTrue(first["turn"])

    def test_it_changes_nothing(self):
        isl = play_days(started(), 2)
        before = json.dumps(isl, sort_keys=True)
        island.path(isl, "owner", at(9, day=20))
        self.assertEqual(json.dumps(isl, sort_keys=True), before)

    def test_after_day_180_every_week_is_done(self):
        isl = started()
        isl["players"]["owner"]["day"] = 181
        v = island.path(isl, "owner", at(9))
        self.assertEqual(v["week"], 26)
        self.assertTrue(all(w["state"] == "done" for w in v["weeks"]))


if __name__ == "__main__":
    unittest.main()
