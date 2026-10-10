"""The rules of one day on Smiski Island (homectl/island.py).

Each test plays an island with a fixed seed and a fixed clock. Nothing here
reads the clock or touches var/.
"""
from __future__ import annotations

import datetime as dt
import inspect
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from tests import support  # noqa: F401  dev profile
from homectl import island

LA = ZoneInfo("America/Los_Angeles")


def at(hour: int, minute: int = 0, day: int = 9) -> dt.datetime:
    return dt.datetime(2026, 10, day, hour, minute, tzinfo=LA)


def started(seed: int = 7) -> dict:
    return island.act(island.new(seed), "owner", {"action": "start", "name": "Pip", "house": 7}, at(9))


def play_to(isl: dict, step: str, now=None) -> dict:
    """Play the owner's day forward until it stands on `step`. From `out`, the clock moves to 18:00."""
    now = now or at(10)
    while isl["players"]["owner"]["step"] != step:
        p = isl["players"]["owner"]
        if p["step"] == "out":
            now = at(18)
            island._tick(p, now)
        elif p["step"] == "news":
            isl = island.act(isl, "owner", {"action": "read"}, now)
        elif p["step"] == "moment":
            isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(1)["fits"]}, now)
        elif not p["today"].get("answer"):
            isl = island.act(isl, "owner", {"action": "answer", "pick": "comfort"}, now)
        else:
            isl = island.act(isl, "owner", {"action": "sleep"}, now)
    return isl


class Time(unittest.TestCase):
    def test_a_day_starts_at_three(self):
        self.assertEqual(island.play_date(at(1, 30, day=10)), "2026-10-09")
        self.assertEqual(island.play_date(at(3, 0, day=10)), "2026-10-10")

    def test_the_evening_starts_at_five(self):
        self.assertFalse(island.is_evening(at(16, 59)))
        self.assertTrue(island.is_evening(at(17)))
        self.assertTrue(island.is_evening(at(1, day=10)))

    def test_the_rules_never_read_the_clock(self):
        src = inspect.getsource(island)
        for call in ("now()", "today()", "time.time", "utcnow"):
            self.assertNotIn(call, src)
        self.assertNotIn("import time", src)


class Start(unittest.TestCase):
    def test_a_new_smiski(self):
        p = started()["players"]["owner"]
        self.assertEqual((p["name"], p["house"], p["day"], p["step"]), ("Pip", 7, 1, "news"))
        cast_bodies = {c["body"] for c in island.story()["cast"].values()}
        self.assertNotIn(p["body"], cast_bodies)
        self.assertTrue(0 <= p["body"] < 50)

    def test_a_bad_name_or_a_taken_house_is_refused(self):
        isl = island.new(7)
        for body in ({"name": "", "house": 7}, {"name": "A" * 13, "house": 7},
                     {"name": "Pip", "house": 0}, {"name": "Pip", "house": 29}):   # one past the last home (W001: 28)
            with self.assertRaises(island.Refused):
                island.act(isl, "owner", {"action": "start", **body}, at(9))
        isl = started()
        with self.assertRaises(island.Refused):
            island.act(isl, "guest", {"action": "start", "name": "Bo", "house": 7}, at(9))
        with self.assertRaises(island.Refused):
            island.act(isl, "owner", {"action": "start", "name": "Bo", "house": 8}, at(9))

    def test_no_smiski_no_action(self):
        with self.assertRaises(island.Refused):
            island.act(island.new(7), "owner", {"action": "read"}, at(9))


class OneDay(unittest.TestCase):
    def test_the_steps_of_a_day_in_order(self):
        isl = started()
        steps = [isl["players"]["owner"]["step"]]
        for target in ("moment", "out", "evening", "asleep"):
            isl = play_to(isl, target)
            steps.append(isl["players"]["owner"]["step"])
        self.assertEqual(steps, ["news", "moment", "out", "evening", "asleep"])
        p = isl["players"]["owner"]
        self.assertEqual(p["log"][0]["day"], 1)
        self.assertEqual(p["log"][0]["answer"], "comfort")
        self.assertEqual(p["traits"]["kind"] >= 1, True)

    def test_out_turns_to_evening_at_five(self):
        isl = play_to(started(), "out")
        self.assertEqual(isl["players"]["owner"]["step"], "out")
        with self.assertRaises(island.Refused):
            island.act(isl, "owner", {"action": "answer", "pick": "teach"}, at(16, 59))
        isl = island.act(isl, "owner", {"action": "answer", "pick": "teach"}, at(17, 1))
        self.assertEqual(isl["players"]["owner"]["today"]["answer"], "teach")

    def test_a_pep_talk_after_five_goes_straight_to_the_evening(self):
        isl = island.act(started(), "owner", {"action": "read"}, at(18))
        isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(1)["fits"]}, at(18))
        self.assertEqual(isl["players"]["owner"]["step"], "evening")

    def test_three_tones_and_always_the_one_that_fits(self):
        for day in range(1, 181):
            tones = island.day_tones(started(), "owner", day)
            self.assertEqual(len(tones), 3, day)
            self.assertIn(island.plan_day(day)["fits"], tones, day)

    def test_sleep_waits_for_an_answer(self):
        isl = play_to(started(), "evening", now=at(18))
        with self.assertRaises(island.Refused):
            island.act(isl, "owner", {"action": "sleep"}, at(18))


class Refusals(unittest.TestCase):
    def test_an_action_that_does_not_fit_changes_nothing(self):
        cases = [("news", {"action": "pep", "tone": "kind"}), ("news", {"action": "answer", "pick": "laugh"}),
                 ("moment", {"action": "read"}), ("moment", {"action": "pep", "tone": "nonsense"}),
                 ("asleep", {"action": "read"}), ("asleep", {"action": "pep", "tone": "kind"}),
                 ("news", {"action": "fly"})]
        for step, body in cases:
            isl = play_to(started(), step, now=at(18))
            before = repr(isl)
            with self.assertRaises(island.Refused) as e:
                island.act(isl, "owner", body, at(18))
            self.assertTrue(str(e.exception).endswith("."), str(e.exception))
            self.assertEqual(repr(isl), before, (step, body))

    def test_in_place_plays_the_same_day_as_act(self):
        """act_in_place is act with no copy: the test player uses it (F003). It answers None."""
        a, b = started(), started()
        steps = [({"action": "read"}, at(10)), ({"action": "pep", "tone": island.plan_day(1)["fits"]}, at(10)),
                 ({"action": "snack"}, at(10)), ({"action": "pat"}, at(10)),
                 ({"action": "answer", "pick": "comfort"}, at(18)), ({"action": "sleep"}, at(18)),
                 ({"action": "read"}, at(9, day=10))]
        for body, now in steps:
            a = island.act(a, "owner", body, now)
            self.assertIsNone(island.act_in_place(b, "owner", body, now))
            self.assertEqual(a, b, body)

    def test_asleep_says_come_back_in_the_morning(self):
        isl = play_to(started(), "asleep", now=at(18))
        with self.assertRaises(island.Refused) as e:
            island.act(isl, "owner", {"action": "read"}, at(19))
        self.assertEqual(str(e.exception), "It is asleep. Come back in the morning.")


class Moment(unittest.TestCase):
    def test_the_score_sets_the_turn(self):
        self.assertEqual((island.GREAT_OVER, island.OOPS_UNDER), (4, 0))
        self.assertEqual(island.turn_of(10, 6), "great")
        self.assertEqual(island.turn_of(9, 6), "ok")
        self.assertEqual(island.turn_of(6, 6), "ok")
        self.assertEqual(island.turn_of(5, 6), "oops")

    def test_the_same_seed_gives_the_same_day(self):
        a = play_to(started(7), "asleep", now=at(18))
        b = play_to(started(7), "asleep", now=at(18))
        self.assertEqual(a, b)

    def test_another_seed_rolls_another_way(self):
        rolls = set()
        for seed in range(30):
            isl = play_to(started(seed), "out")
            rolls.add(isl["players"]["owner"]["today"]["roll"])
        self.assertGreater(len(rolls), 3)

    def test_each_way_a_moment_can_turn_out(self):
        hard = dict(island.plan_day(1), level=4)    # a roll of 5 is Great, a roll of 0 is Oops
        turns = {}
        for seed in range(200):
            with patch.object(island, "plan_day", lambda day: hard):
                isl = play_to(started(seed), "out")
            today = isl["players"]["owner"]["today"]
            turns.setdefault(today["turn"], isl)
        self.assertEqual(set(turns), {"great", "ok", "oops"})
        great = turns["great"]["players"]["owner"]
        self.assertEqual(great["hearts"].get(island.plan_day(1)["with"]), 1)
        oops = turns["oops"]["players"]["owner"]
        self.assertEqual(sum(oops["traits"].values()), 1)       # it grows anyway

    def test_the_fitting_tone_scores_more(self):
        fits = island.plan_day(1)["fits"]
        other = next(t for t in island.day_tones(started(), "owner", 1) if t != fits)
        a = island.act(island.act(started(), "owner", {"action": "read"}, at(10)), "owner",
                       {"action": "pep", "tone": fits}, at(10))
        b = island.act(island.act(started(), "owner", {"action": "read"}, at(10)), "owner",
                       {"action": "pep", "tone": other}, at(10))
        self.assertEqual(a["players"]["owner"]["today"]["score"] - b["players"]["owner"]["today"]["score"],
                         island.PEP_FITS - island.PEP_OTHER)

    def test_friday_is_easier_for_each_great_and_ok(self):
        p = {"log": [{"day": d, "turn": t} for d, t in ((1, "great"), (2, "ok"), (3, "oops"), (4, "ok"))]}
        self.assertEqual(island._ease(p, 5), 6)      # two for each of three
        self.assertEqual(island._ease(p, 4), 3)      # after an oops
        self.assertEqual(island._ease(p, 3), 1)      # after an ok
        self.assertEqual(island._ease({"log": [{"day": 1, "turn": "great"}]}, 2), 0)

    def test_a_friday_after_a_failed_friday_is_easier(self):
        week1 = [{"day": d, "turn": "oops" if d == 5 else "great"} for d in range(1, 8)]
        week2 = [{"day": d, "turn": "oops"} for d in range(8, 12)]
        self.assertEqual(island._ease({"log": week1 + week2}, 12), island.EASE_AFTER["oops"])
        week1[4]["turn"] = "ok"
        self.assertEqual(island._ease({"log": week1 + week2}, 12), 0)


if __name__ == "__main__":
    unittest.main()
