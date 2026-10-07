"""The night on Smiski Island: a day played, nights caught up, events, and time away."""
from __future__ import annotations

import datetime as dt
import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import LA, at, play_to, started
from homectl import island


def owner(isl):
    return isl["players"]["owner"]


def played(seed: int = 7) -> dict:
    """The owner's first day, played to bed on 2026-10-09."""
    return play_to(started(seed), "asleep")


class OneNight(unittest.TestCase):
    def test_no_night_before_three(self):
        isl = played()
        self.assertEqual(island.catch_up(isl, at(2, 59, day=10)), 0)
        self.assertEqual(owner(isl)["step"], "asleep")
        self.assertEqual(owner(isl)["day"], 1)

    def test_a_played_day_moves_the_story_on(self):
        isl = played()
        self.assertEqual(island.catch_up(isl, at(3, day=10)), 1)
        p = owner(isl)
        self.assertEqual((p["day"], p["step"], p["date"], p["away"]), (2, "news", "2026-10-10", 0))
        self.assertEqual(p["trust"], island.TRUST_UP)
        self.assertIsNone(p["today"])
        self.assertIn(p["news"]["kind"], island.EVENTS)
        self.assertEqual(isl["night"], at(3, day=10).isoformat())

    def test_the_night_runs_once(self):
        isl = played()
        island.catch_up(isl, at(3, day=10))
        self.assertEqual(island.catch_up(isl, at(9, day=10)), 0)
        self.assertEqual(owner(isl)["day"], 2)

    def test_an_action_runs_the_night_first(self):
        isl = island.act(played(), "owner", {"action": "read"}, at(8, day=10))
        self.assertEqual((owner(isl)["day"], owner(isl)["step"]), (2, "moment"))

    def test_bed_untold_still_counts_and_keeps_the_day(self):
        isl = play_to(started(), "evening")
        island.catch_up(isl, at(3, day=10))
        p = owner(isl)
        self.assertEqual(p["day"], 2)
        self.assertEqual(p["log"][-1]["day"], 1)
        self.assertIsNone(p["log"][-1]["answer"])

    def test_a_walk_ends_at_night(self):
        isl = play_to(started(), "evening")
        isl = island.act(isl, "owner", {"action": "walk", "to": "beach"}, at(23, 50))
        island.catch_up(isl, at(3, day=10))
        p = owner(isl)
        self.assertEqual(p["timers"], [])
        self.assertEqual(p["where"], "h7")

    def test_the_morning_news_goes_into_today(self):
        isl = island.act(played(), "owner", {"action": "read"}, at(8, day=10))
        isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(2)["fits"]}, at(8, day=10))
        self.assertEqual(owner(isl)["today"]["news"], owner(isl)["news"]["kind"])


class CaughtUp(unittest.TestCase):
    def test_three_nights_at_once(self):
        isl = played()
        self.assertEqual(island.catch_up(isl, at(9, day=12)), 3)
        p = owner(isl)
        self.assertEqual((p["day"], p["away"], p["date"]), (2, 2, "2026-10-12"))
        self.assertEqual(p["trust"], 0)               # up one, down two, never below 0
        self.assertEqual(isl["night"], at(3, day=12).isoformat())

    def test_three_at_once_is_three_one_at_a_time(self):
        once, each = played(), played()
        island.catch_up(once, at(9, day=12))
        for day in (10, 11, 12):
            island.catch_up(each, at(4, day=day))
        each["players"]["owner"]["since"] = once["players"]["owner"]["since"]
        self.assertEqual(once, each)

    def test_the_same_seed_gives_the_same_nights(self):
        a, b = played(5), played(5)
        island.catch_up(a, at(9, day=20))
        island.catch_up(b, at(9, day=20))
        self.assertEqual(a, b)


def later(days: int, hour: int) -> dt.datetime:
    return dt.datetime(2026, 10, 9, hour, tzinfo=LA) + dt.timedelta(days=days)


def play_day(isl: dict, now: dt.datetime) -> dict:
    """One whole day at 18:00: the news, the fitting pep talk, an answer, and bed."""
    for action in ({"action": "read"}, {"action": "pep", "tone": island.plan_day(owner(isl)["day"])["fits"]},
                   {"action": "answer", "pick": "comfort"}, {"action": "sleep"}):
        isl = island.act(isl, "owner", action, now)
    return isl


class Events(unittest.TestCase):
    def nights(self, count=60):
        """The news of `count` played days in a row."""
        isl, out = started(), []
        for n in range(count):
            isl = play_day(isl, later(n, 18))
            island.catch_up(isl, later(n + 1, 9))
            out.append((dict(owner(isl)["news"]), dict(isl["town"])))
        return isl, out

    def test_each_kind_of_event_comes(self):
        isl, out = self.nights()
        kinds = {n["kind"] for n, _ in out}
        self.assertEqual(kinds, set(island.EVENTS))
        for news, town in out:
            if news["kind"] == "weather":
                self.assertIn(news["weather"], island.WEATHERS)
            if news["kind"] == "visitor":
                self.assertIn(news["who"], island.story()["cast"])
            if news["kind"] == "mischief":
                self.assertIn(news["what"], island.MISCHIEF)
            if news["kind"] == "town":
                self.assertIn(news["what"], island.TOWN)
                self.assertLessEqual(town["stalls"], island.STALLS_MAX)
        self.assertEqual(owner(isl)["day"], 61)


def away_for(days: int, seed: int = 7) -> dict:
    """Play day 1, then stay away `days` days; answer the island at 08:00 the morning after."""
    isl = played(seed)
    p = owner(isl)
    p["traits"]["kind"] += 2
    p["hearts"]["nori"] = 2
    p["shells"], p["closet"], p["trust"] = 9, ["tee"], 5
    island.catch_up(isl, later(1 + days, 8))
    return isl


class Away(unittest.TestCase):
    def test_one_day_away_waits_at_the_pier(self):
        p = owner(away_for(1))
        self.assertEqual((p["away"], p["state"], p["where"], p["step"]), (1, "pier", "j3", "news"))
        self.assertEqual(p["trust"], 5 + island.TRUST_UP - island.TRUST_DOWN)
        self.assertEqual(p["news"], {"kind": "away", "days": 1, "state": "pier"})

    def test_three_days_away_hides_and_needs_a_pat(self):
        isl = away_for(3)
        p = owner(isl)
        self.assertEqual((p["away"], p["state"], p["step"]), (3, "hide", "coax"))
        with self.assertRaises(island.Refused):
            island.act(isl, "owner", {"action": "read"}, at(9, day=13))
        isl = island.act(isl, "owner", {"action": "pat"}, at(9, day=13))
        self.assertEqual((owner(isl)["step"], owner(isl)["state"]), ("care", "home"))
        isl = island.act(isl, "owner", {"action": "read"}, at(9, day=14))
        isl = island.act(isl, "owner", {"action": "pep", "tone": island.plan_day(2)["fits"]}, at(9, day=14))
        self.assertEqual(owner(isl)["today"]["day"], 2)

    def test_after_a_hide_a_day_of_care_then_the_story(self):
        for days, back in ((3, 13), (7, 17)):
            isl = island.act(away_for(days), "owner", {"action": "pat"}, at(9, day=back))
            for action in ({"action": "snack"}, {"action": "pat"}, {"action": "walk", "to": "beach"}):
                isl = island.act(isl, "owner", action, at(10, day=back))
            for action in ({"action": "read"}, {"action": "pep", "tone": island.plan_day(2)["fits"]}):
                with self.assertRaises(island.Refused) as e:
                    island.act(isl, "owner", action, at(20, day=back))
                self.assertIn("tomorrow", str(e.exception))
            self.assertIsNone(owner(isl)["today"], days)
            island.catch_up(isl, at(8, day=back + 1))
            p = owner(isl)
            self.assertEqual((p["step"], p["day"], p["away"], p["state"]), ("news", 2, 0, "home"), days)
            self.assertIn(p["news"]["kind"], island.EVENTS, days)
            self.assertEqual([r["day"] for r in p["log"]], [1], days)

    def test_a_hide_left_alone_stays_hidden(self):
        isl = away_for(3)
        island.catch_up(isl, at(8, day=14))
        self.assertEqual((owner(isl)["step"], owner(isl)["away"]), ("coax", 4))

    def test_a_walk_also_brings_it_out(self):
        isl = island.act(away_for(4), "owner", {"action": "walk", "to": "beach"}, at(9, day=14))
        self.assertEqual((owner(isl)["step"], owner(isl)["state"]), ("care", "walk"))

    def test_seven_days_away_it_takes_the_ferry(self):
        isl = away_for(7)
        p = owner(isl)
        self.assertEqual((p["away"], p["state"], p["step"]), (7, "ferry", "coax"))
        self.assertTrue(all(v <= island.SELF_CARE for v in p["needs"].values()))
        self.assertEqual(p["news"]["state"], "ferry")
        isl = island.act(isl, "owner", {"action": "pat"}, at(9, day=17))
        self.assertEqual((owner(isl)["state"], owner(isl)["where"], owner(isl)["step"]), ("home", "h7", "care"))

    def test_the_day_back_from_the_pier_it_comes_home(self):
        isl = island.act(away_for(1), "owner", {"action": "read"}, at(9, day=11))
        self.assertEqual((owner(isl)["state"], owner(isl)["where"]), ("home", "h7"))

    def test_nothing_is_ever_lost(self):
        for days in (1, 3, 7, 30):
            p = owner(away_for(days))
            self.assertEqual(p["day"], 2, days)               # the story waits
            self.assertEqual(p["traits"]["kind"] >= 2, True, days)
            self.assertEqual(p["hearts"]["nori"], 2, days)
            self.assertEqual((p["shells"], p["closet"]), (9, ["tee"]), days)
            self.assertEqual([r["day"] for r in p["log"]], [1], days)
            self.assertGreaterEqual(p["trust"], 0, days)

    def test_trust_never_below_zero(self):
        self.assertEqual(owner(away_for(30))["trust"], 0)

    def test_coming_back_resets_away(self):
        isl = island.act(away_for(3), "owner", {"action": "pat"}, at(9, day=13))
        for action in ({"action": "read"}, {"action": "pep", "tone": island.plan_day(2)["fits"]}):
            isl = island.act(isl, "owner", action, at(9, day=14))
        island.catch_up(isl, at(4, day=15))
        p = owner(isl)
        self.assertEqual((p["day"], p["away"], p["step"], p["state"]), (3, 0, "news", "home"))


if __name__ == "__main__":
    unittest.main()
