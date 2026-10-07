"""Care on Smiski Island: a snack, a pat, and the mood the needs make."""
from __future__ import annotations

import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at, play_to, started
from homectl import island


def owner(isl):
    return isl["players"]["owner"]


class Snack(unittest.TestCase):
    def test_a_snack_fills_food(self):
        isl = island.act(started(), "owner", {"action": "snack"}, at(9))
        self.assertEqual(owner(isl)["needs"]["food"], island.NEEDS_START["food"] + island.SNACK_FOOD)

    def test_three_snacks_a_day_then_full(self):
        isl = started()
        for _ in range(island.SNACKS_A_DAY):
            isl = island.act(isl, "owner", {"action": "snack"}, at(9))
        before = repr(isl)
        with self.assertRaises(island.Refused) as e:
            island.act(isl, "owner", {"action": "snack"}, at(9))
        self.assertIn("full", str(e.exception))
        self.assertEqual(repr(isl), before)
        isl = island.act(isl, "owner", {"action": "snack"}, at(9, day=10))   # a new play date
        self.assertEqual(owner(isl)["fed"]["n"], 1)

    def test_food_stops_at_100(self):
        isl = started()
        owner(isl)["needs"]["food"] = 95
        isl = island.act(isl, "owner", {"action": "snack"}, at(9))
        self.assertEqual(owner(isl)["needs"]["food"], 100)


class Pat(unittest.TestCase):
    def test_a_pat_warms_fun_and_friends(self):
        isl = island.act(started(), "owner", {"action": "pat"}, at(9))
        self.assertEqual(owner(isl)["needs"]["fun"], island.NEEDS_START["fun"] + island.PAT_FUN)
        self.assertEqual(owner(isl)["needs"]["friends"], island.NEEDS_START["friends"] + island.PAT_FRIENDS)

    def test_a_pat_brings_a_hiding_smiski_out(self):
        isl = started()
        owner(isl)["step"] = "coax"
        isl = island.act(isl, "owner", {"action": "pat"}, at(9))
        self.assertEqual(owner(isl)["step"], "care")

    def test_no_care_while_asleep(self):
        isl = play_to(started(), "asleep", now=at(18))
        for action in ("snack", "pat"):
            with self.assertRaises(island.Refused) as e:
                island.act(isl, "owner", {"action": action}, at(19))
            self.assertIn("asleep", str(e.exception))

    def test_care_works_in_every_other_step(self):
        for step in ("news", "moment", "out", "evening"):   # and "care": test_island_night
            isl = play_to(started(), step, now=at(10))
            now = at(18) if step == "evening" else at(10)
            isl = island.act(isl, "owner", {"action": "pat"}, now)
            self.assertEqual(owner(isl)["step"], step)


class Walk(unittest.TestCase):
    def test_a_walk_takes_it_to_the_place(self):
        isl = island.act(started(), "owner", {"action": "walk", "to": "beach"}, at(9))
        p = owner(isl)
        self.assertEqual(p["state"], "walk")
        self.assertEqual(p["timers"][0]["to"], "sr2")
        self.assertEqual(p["needs"]["fun"], island.NEEDS_START["fun"] + island.WALK_FUN)
        isl = island.act(isl, "owner", {"action": "pat"}, at(9, 29))
        self.assertEqual(owner(isl)["state"], "walk")             # not there yet
        isl = island.act(isl, "owner", {"action": "pat"}, at(9, 30))
        p = owner(isl)
        self.assertEqual((p["state"], p["where"], p["timers"]), ("out", "sr2", []))

    def test_a_walk_home_ends_at_home(self):
        isl = island.act(started(), "owner", {"action": "walk", "to": "home"}, at(9))
        isl = island.act(isl, "owner", {"action": "pat"}, at(10))
        self.assertEqual((owner(isl)["state"], owner(isl)["where"]), ("home", "h7"))

    def test_a_place_not_open_or_not_real_is_refused(self):
        for to, words in (("lighthouse", "not ready"), ("moon", "does not know")):
            with self.assertRaises(island.Refused) as e:
                island.act(started(), "owner", {"action": "walk", "to": to}, at(9))
            self.assertIn(words, str(e.exception))

    def test_a_new_walk_replaces_the_old_one(self):
        isl = island.act(started(), "owner", {"action": "walk", "to": "beach"}, at(9))
        isl = island.act(isl, "owner", {"action": "walk", "to": "home"}, at(9, 10))
        self.assertEqual([t["to"] for t in owner(isl)["timers"]], ["h7"])

    def test_bed_ends_a_walk(self):
        isl = play_to(started(), "evening", now=at(18))
        isl = island.act(isl, "owner", {"action": "walk", "to": "beach"}, at(18))
        isl = island.act(isl, "owner", {"action": "answer", "pick": "laugh"}, at(18))
        isl = island.act(isl, "owner", {"action": "sleep"}, at(18))
        self.assertEqual((owner(isl)["state"], owner(isl)["timers"]), ("home", []))


class Fall(unittest.TestCase):
    def test_each_need_falls_by_the_hour(self):
        isl = island.act(started(), "owner", {"action": "pat"}, at(14))     # five hours after 9:00
        p = owner(isl)
        for need, per_hour in island.NEED_FALL.items():
            gain = {"fun": island.PAT_FUN, "friends": island.PAT_FRIENDS}.get(need, 0)
            want = max(island.SELF_CARE, island.NEEDS_START[need] - 5 * per_hour) + gain
            self.assertEqual(p["needs"][need], want, need)

    def test_part_of_an_hour_is_kept_for_later(self):
        isl = island.act(started(), "owner", {"action": "pat"}, at(9, 40))
        isl = island.act(isl, "owner", {"action": "pat"}, at(10, 20))
        p = owner(isl)
        self.assertEqual(p["needs"]["food"], island.NEEDS_START["food"] - island.NEED_FALL["food"])
        self.assertEqual(p["since"], at(10).isoformat())

    def test_it_looks_after_itself_below_the_floor(self):
        isl = island.act(started(), "owner", {"action": "pat"}, at(9, day=12))  # three days alone
        for need, value in owner(isl)["needs"].items():
            self.assertGreaterEqual(value, island.SELF_CARE, need)
        self.assertEqual(owner(isl)["needs"]["food"], island.SELF_CARE)

    def test_the_mood_follows_the_fall(self):
        isl = started()
        owner(isl)["needs"] = {k: 85 for k in island.NEEDS_START}
        owner(isl)["mood"] = 2
        isl = island.act(isl, "owner", {"action": "read"}, at(9, day=11))
        p = owner(isl)
        self.assertEqual(p["mood"], island.mood_of(p["needs"]))
        self.assertLess(p["mood"], 2)


class Mood(unittest.TestCase):
    def test_mood_follows_the_needs(self):
        for level, mood in ((0, -2), (25, -1), (50, 0), (70, 1), (100, 2)):
            needs = {k: level for k in island.NEEDS_START}
            self.assertEqual(island.mood_of(needs), mood, level)

    def test_care_sets_the_mood(self):
        isl = started()
        owner(isl)["needs"] = {"rest": 10, "food": 0, "fun": 10, "friends": 10}
        isl = island.act(isl, "owner", {"action": "snack"}, at(9))
        self.assertEqual(owner(isl)["mood"], -2)

    def test_a_bad_mood_makes_the_moment_harder(self):
        def score(mood):
            isl = island.act(started(), "owner", {"action": "read"}, at(10))
            owner(isl)["mood"] = mood
            isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(1)["fits"]}, at(10))
            return owner(isl)["today"]["score"]
        self.assertEqual(score(0) - score(-2), 2)


if __name__ == "__main__":
    unittest.main()
