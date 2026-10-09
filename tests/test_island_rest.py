"""Rest on Smiski Island (F016): a night in bed fills rest, so care shows in the morning."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at, play_to, started
from homectl import island

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import island_sim  # noqa: E402


def owner(isl):
    return isl["players"]["owner"]


class Sleep(unittest.TestCase):
    def test_sleep_fills_rest(self):
        isl = play_to(started(), "asleep", now=at(18))
        self.assertEqual(owner(isl)["needs"]["rest"], island.NEED_MAX)

    def test_rest_holds_through_the_night_in_bed(self):
        isl = play_to(started(), "asleep", now=at(18))
        isl = island.act(isl, "owner", {"action": "read"}, at(9, day=10))
        self.assertGreaterEqual(owner(isl)["needs"]["rest"], island.NEED_MAX - 6 * island.NEED_FALL["rest"])

    def test_a_night_not_in_bed_fills_nothing(self):
        isl = play_to(started(), "evening", now=at(18))
        isl = island.act(isl, "owner", {"action": "pat"}, at(9, day=10))
        self.assertEqual(owner(isl)["needs"]["rest"], island.SELF_CARE)


class Mornings(unittest.TestCase):
    def test_a_daily_player_wakes_at_mood_0_or_more(self):
        game = island_sim.play(3, "daily", "random")
        self.assertIsNone(game["error"])
        low = [row["n"] for row in game["days"][1:28] if island.mood_of(row["needs"]) < 0]
        self.assertEqual(low, [])

    def test_a_forgetful_player_wakes_lower_after_a_day_away(self):
        game = island_sim.play(3, "forgetful", "random")
        self.assertIsNone(game["error"])
        back = [island.mood_of(row["needs"]) for row in game["days"][1:] if row["missed"]]
        self.assertTrue(back)
        self.assertTrue(all(mood < 0 for mood in back), back)


if __name__ == "__main__":
    unittest.main()
