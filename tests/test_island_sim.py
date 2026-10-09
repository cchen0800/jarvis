"""The test player's own counting (tools/island_sim.py, gameloop/BAR.md part 1).

The gate trusts these counts, so each one is checked here on a list made by
hand. One short game proves a player reaches the feast the same way twice.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile

_spec = importlib.util.spec_from_file_location(
    "island_sim", Path(__file__).resolve().parent.parent / "tools" / "island_sim.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)


class Counting(unittest.TestCase):
    def test_three_oops_in_a_row(self):
        self.assertEqual(sim.oops_triples([]), 0)
        self.assertEqual(sim.oops_triples(["oops", "oops", "ok", "oops"]), 0)
        self.assertEqual(sim.oops_triples(["oops"] * 3), 1)
        self.assertEqual(sim.oops_triples(["oops"] * 5), 1)        # one Oops is never counted twice
        self.assertEqual(sim.oops_triples(["oops"] * 6), 2)
        self.assertEqual(sim.oops_triples(["oops"] * 3 + ["great"] + ["oops"] * 3), 2)

    def test_longest_run(self):
        self.assertEqual(sim.longest_run([]), 0)
        self.assertEqual(sim.longest_run([True, True, False, True]), 2)
        self.assertEqual(sim.longest_run([False, True, True, True]), 3)

    def test_rates_in_a_hundred(self):
        self.assertEqual(sim.rates(["great", "ok", "oops", "great"]), {"great": 50.0, "ok": 25.0, "oops": 25.0})
        self.assertEqual(sim.rates([]), {"great": 0.0, "ok": 0.0, "oops": 0.0})

    def test_weekdays_skip_the_weekend(self):
        week = [sim.comes("weekdays", 1, n) for n in range(7)]
        self.assertEqual(sim.FIRST.weekday(), 0)
        self.assertEqual(week, [True] * 5 + [False] * 2)

    def test_forgetful_stays_away_seven_days_a_month(self):
        for seed in range(20):
            for month in range(6):
                away = [n for n in range(month * 30, month * 30 + 30) if not sim.comes("forgetful", seed, n)]
                self.assertEqual(len(away), 7, (seed, month))
                self.assertEqual(away, list(range(away[0], away[0] + 7)))

    def test_daily_comes_every_day(self):
        self.assertTrue(all(sim.comes("daily", 3, n) for n in range(200)))

    def test_valid_finds_a_broken_island(self):
        from homectl import island
        isl = island.act(island.new(1), "me", {"action": "start", "name": "Pip", "house": 7},
                         dt.datetime(2026, 10, 5, 9, tzinfo=sim.LA))
        self.assertIsNone(sim.valid(isl))
        for field, bad in (("trust", -1), ("mood", 3), ("confidence", 11), ("step", "lost")):
            broken = {**isl, "players": {"me": {**isl["players"]["me"], field: bad}}}
            self.assertIsNotNone(sim.valid(broken), field)


class Judging(unittest.TestCase):
    def game(self, turns, kind="daily", picker="random", missed=None, states=None):
        days = []
        for i, t in enumerate(turns):
            days.append({"n": i, "missed": (missed or {}).get(i, 0), "state": (states or {}).get(i, "home"),
                         "away": 0, "step": "news", "trust": 0, "conf": 10 if i == len(turns) - 1 else 1,
                         "story": i + 1, "needs": {"rest": 50, "food": 50, "fun": 50, "friends": 50},
                         "news": None, "pep": "kind", "fits": False, "turn": t, "friday": i % 7 == 4,
                         "after": "home"})
        return {"seed": 1, "kind": kind, "picker": picker, "peps": len(turns), "error": None, "days": days}

    def line(self, games, name):
        return next(ok for n, ok, _ in sim.judge(games) if n == name)

    def test_no_rolls_or_five_a_day_fail(self):
        def rolled(rolls, found):
            g = self.game(["great"] * 180)
            g["rolls"], g["found"] = rolls, found
            return self.line([g], "Shells make sense")
        of = len(sim.island.items()["items"])
        self.assertTrue(rolled(180 * 3, of - 8))
        self.assertFalse(rolled(0, 0))
        self.assertFalse(rolled(180 * 5, of - 8))
        # Every thing found by the feast leaves nothing to roll for.
        self.assertFalse(rolled(180 * 3, of))

    def test_a_grind_fails(self):
        self.assertFalse(self.line([self.game(["oops"] * 9 + ["great"] * 171)], "It is not a grind"))

    def test_three_friday_oops_fail(self):
        turns = ["great"] * 180
        for friday in (4, 11, 18):
            turns[friday] = "oops"
        self.assertFalse(self.line([self.game(turns)], "It is not a grind"))

    def test_a_moment_always_great_is_no_question(self):
        self.assertFalse(self.line([self.game(["great"] * 180)], "A moment is a real question"))

    def test_a_wrong_place_after_time_away_fails(self):
        g = self.game(["great"] * 180, missed={10: 1}, states={10: "hide"})
        self.assertFalse(self.line([g], "A missed day costs what the plan says"))
        g = self.game(["great"] * 180, missed={10: 1}, states={10: "pier"})
        self.assertTrue(self.line([g], "A missed day costs what the plan says"))

    def test_the_missed_days_come_from_the_bar_not_the_game(self):
        # The bar says 1 day waits at the pier, 3 hide, 7 leave on the ferry.
        # A game that moves its own numbers must not move the check with them.
        hid = self.game(["great"] * 180, missed={10: 3}, states={10: "pier"})
        sailed = self.game(["great"] * 180, missed={10: 7}, states={10: "hide"})
        sailed["days"][10]["care"] = True
        with patch.object(sim.island, "AWAY_HIDE", 5), patch.object(sim.island, "AWAY_FERRY", 9):
            self.assertFalse(self.line([hid], "A missed day costs what the plan says"))
            self.assertFalse(self.line([sailed], "A missed day costs what the plan says"))

    def test_every_length_of_time_away_is_tried(self):
        # The players miss only 1, 2 or 7 days. A ferry after 5 must still fail.
        self.assertEqual(sim.away_probe(), [])
        with patch.object(sim.island, "AWAY_FERRY", 5):
            bad = sim.away_probe()
        self.assertTrue(any(b.startswith("probe: 5 away is ferry") for b in bad), bad)
        with patch.object(sim.island, "AWAY_HIDE", 4):
            self.assertTrue(any(b.startswith("probe: 3 away is pier") for b in sim.away_probe()))

    def test_an_error_is_stuck(self):
        g = self.game(["great"] * 180)
        g["error"] = "Refused: no"
        self.assertFalse(self.line([g], "Nobody is stuck"))


class OneGame(unittest.TestCase):
    def test_a_daily_player_reaches_the_feast_the_same_way_twice(self):
        a, b = sim.play(5, "daily", "fits"), sim.play(5, "daily", "fits")
        self.assertIsNone(a["error"])
        self.assertEqual(a, b)
        self.assertEqual(a["peps"], 180)
        self.assertEqual(a["days"][-1]["conf"], 10)

    def test_it_plays_on_one_island_and_never_copies(self):
        """A copy each action made the gate slow (F003). One JSON check at the end is all it makes."""
        from homectl import island
        with patch.object(island.json, "dumps", wraps=island.json.dumps) as dumps:
            g = sim.play(5, "daily", "fits")
        self.assertIsNone(g["error"])
        self.assertLessEqual(dumps.call_count, 1)

    def test_it_rolls_with_the_shells_of_each_day(self):
        g = sim.play(5, "daily", "fits")
        self.assertIsNone(g["error"])
        self.assertGreaterEqual(g["rolls"], g["peps"])
        self.assertGreater(g["found"], 60)

    def test_an_island_that_is_not_json_stops_the_game(self):
        from homectl import island
        real = island.act_in_place

        def with_a_tuple(isl, *a, **k):
            real(isl, *a, **k)
            isl["players"]["me"]["charms"] = ("hat",)
        with patch.object(island, "act_in_place", with_a_tuple):
            g = sim.play(5, "daily", "fits")
        self.assertIn("not JSON", g["error"])


if __name__ == "__main__":
    unittest.main()
