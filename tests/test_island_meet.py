"""M001: two players who both came on one day meet, and each one's news says so."""
from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at
from homectl import island, island_story

_spec = importlib.util.spec_from_file_location(
    "island_sim", Path(__file__).resolve().parent.parent / "tools" / "island_sim.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)

NAMES = ("Pip", "Burse", "Nav", "Dorbo", "Tibb")
DOES = ("chat", "sit", "skate", "picnic", "fish", "walk")


def island_of(n: int, seed: int = 7) -> dict:
    """An island with n players, each started on 2026-10-09 in its own house."""
    isl = island.new(seed)
    for i in range(n):
        isl = island.act(isl, f"p{i}", {"action": "start", "name": NAMES[i], "house": 7 + i}, at(9))
    return isl


def play_day(isl: dict, who: str, day: int = 9) -> None:
    """One player reads, gives the fitting pep talk, answers and sleeps, in place."""
    p = isl["players"][who]
    island.act_in_place(isl, who, {"action": "read"}, at(9, day=day))
    island.act_in_place(isl, who, {"action": "pep", "tone": island.plan_day(p["day"])["fits"]}, at(9, day=day))
    island.act_in_place(isl, who, {"action": "answer", "pick": "comfort"}, at(18, day=day))
    island.act_in_place(isl, who, {"action": "sleep"}, at(18, day=day))


def morning(isl: dict, came: list[str]) -> dict:
    """The players in `came` play 2026-10-09; the night runs; it is 09:00 on 2026-10-10."""
    for who in came:
        play_day(isl, who)
    island.catch_up(isl, at(9, day=10))
    return isl


def news(isl: dict, who: str) -> dict:
    return island.view(isl, who, at(9, day=10))["card"]


class Meeting(unittest.TestCase):
    def test_a_pair_reads_one_line_that_names_the_other(self):
        isl = morning(island_of(2), ["p0", "p1"])
        a, b = news(isl, "p0"), news(isl, "p1")
        self.assertEqual(a["meet"], b["meet"])
        self.assertIn("Pip and Burse", a["meet"])
        self.assertTrue(a["text"], "the day's own news is still there")
        self.assertEqual(a["kind"], "news")

    def test_a_player_alone_meets_nobody(self):
        isl = morning(island_of(2), ["p0"])
        self.assertNotIn("meet", news(isl, "p0"))
        self.assertNotIn("met", isl["players"]["p0"])
        self.assertNotIn("meet", news(isl, "p1"))
        self.assertEqual(island.hearts_between(isl, "p0", "p1"), 0)

    def test_three_players_make_one_group_of_three(self):
        isl = morning(island_of(3), ["p0", "p1", "p2"])
        lines = {news(isl, w)["meet"] for w in ("p0", "p1", "p2")}
        self.assertEqual(len(lines), 1)
        line = lines.pop()
        for name in NAMES[:3]:
            self.assertIn(name, line)
        self.assertIn(", ", line)

    def test_four_players_make_two_pairs(self):
        isl = morning(island_of(4), ["p0", "p1", "p2", "p3"])
        groups = {w: sorted(isl["players"][w]["met"]["with"] + [w]) for w in isl["players"]}
        self.assertEqual({len(g) for g in groups.values()}, {2})
        for w, g in groups.items():
            for other in g:
                self.assertEqual(groups[other], g)

    def test_the_same_seed_gives_the_same_pairs_and_lines(self):
        one = morning(island_of(5, seed=3), ["p0", "p1", "p2", "p3", "p4"])
        two = morning(island_of(5, seed=3), ["p0", "p1", "p2", "p3", "p4"])
        self.assertEqual({w: p["met"] for w, p in one["players"].items()},
                         {w: p["met"] for w, p in two["players"].items()})
        self.assertEqual(one["meetings"], two["meetings"])

    def test_the_tv_shows_the_pair_where_the_news_says(self):
        isl = morning(island_of(3), ["p0", "p1"])
        line = news(isl, "p0")["meet"]
        step, place, does, text = island.MEETINGS[isl["players"]["p0"]["met"]["line"]]
        self.assertEqual(step, 1, "a week 1 pair meets at a step 1 place")
        self.assertIn(text.split("{who}")[1], line)
        tv = {s["id"]: s for s in island.tv(isl, at(9, day=10))["smiskis"]}
        self.assertEqual(tv["p0"]["with"], ["p1"])
        self.assertEqual(tv["p1"]["with"], ["p0"])
        self.assertEqual(tv["p0"]["does"], does)
        self.assertEqual(tv["p0"]["to"], island.story()["places"][place]["node"])
        self.assertEqual(tv["p0"]["to"], tv["p1"]["to"])
        self.assertNotIn("with", tv["p2"])

    def test_a_friend_asleep_leaves_the_other_alone_on_the_tv(self):
        isl = morning(island_of(2), ["p0", "p1"])
        play_day(isl, "p1", day=10)
        tv = {s["id"]: s for s in island.tv(isl, at(19, day=10))["smiskis"]}
        self.assertNotIn("with", tv["p0"])
        self.assertNotIn("with", tv["p1"])

    def test_the_meeting_is_gone_the_next_morning(self):
        isl = morning(island_of(2), ["p0", "p1"])
        island.catch_up(isl, at(9, day=11))
        self.assertNotIn("meet", island.view(isl, "p0", at(9, day=11))["card"])
        self.assertNotIn("with", island.tv(isl, at(9, day=11))["smiskis"][0])

    def test_every_third_meeting_is_a_heart_up_to_five(self):
        isl = island_of(2)
        for day in range(10, 10 + 3 * island.HEARTS_MAX + 4):
            for who in ("p0", "p1"):
                play_day(isl, who, day=day - 1)
            island.catch_up(isl, at(9, day=day))
            met = isl["meetings"]["p0|p1"]
            self.assertEqual(met, day - 9)
            self.assertEqual(island.hearts_between(isl, "p0", "p1"),
                             min(island.HEARTS_MAX, met // island.MEET_EVERY))
        self.assertEqual(island.hearts_between(isl, "p0", "p1"), island.HEARTS_MAX)

    def test_a_save_from_before_this_item_still_plays(self):
        isl = island_of(2)
        for p in isl["players"].values():
            p.pop("met", None)
        isl.pop("meetings", None)
        self.assertNotIn("meet", island.view(isl, "p0", at(9))["card"])
        self.assertNotIn("with", island.tv(isl, at(9))["smiskis"][0])
        isl = morning(isl, ["p0", "p1"])
        self.assertIn("meet", news(isl, "p0"))

    def test_every_line_fits_the_news_limit_with_three_long_names(self):
        who = ", ".join(["M" * island.NAME_MAX] * 2) + " and " + "M" * island.NAME_MAX
        places = island.story()["places"]
        for step, place, does, text in island.MEETINGS:
            self.assertIn(step, range(1, len(island.STEPS) + 1), text)
            self.assertLessEqual(len(text), island.MEET_MAX, text)
            self.assertLessEqual(len(text.replace("{who}", who)), island_story.NEWS_MAX, text)
            self.assertIn(place, places)
            self.assertNotEqual(places[place]["node"], "house")
            self.assertIn(does, DOES)
            self.assertNotIn("—", text)
        self.assertGreaterEqual(len(island.MEETINGS), 24)
        self.assertGreaterEqual(sum(1 for m in island.MEETINGS if m[0] == 1), 4, "a week 1 pair needs lines to pick from")

    def test_a_week_one_pair_never_gets_a_line_from_the_skate_spot(self):
        # F028: a Smiski that still hides in its box cannot ride the skate spot.
        for seed in range(12):
            isl = morning(island_of(2, seed=seed), ["p0", "p1"])
            self.assertEqual(isl["players"]["p0"]["confidence"], 1)
            step, place, does, text = island.MEETINGS[isl["players"]["p0"]["met"]["line"]]
            self.assertEqual(step, 1, text)
            self.assertNotEqual(place, "skate", text)
            self.assertIn(place, ("beach",), text)

    def test_the_night_picks_lines_at_or_under_the_lower_step(self):
        seen = set()
        for seed in range(30):
            isl = island_of(2, seed=seed)
            isl["players"]["p0"]["confidence"] = 5
            isl["players"]["p1"]["confidence"] = 2
            morning(isl, ["p0", "p1"])
            step = island.MEETINGS[isl["players"]["p0"]["met"]["line"]][0]
            self.assertLessEqual(step, 2)
            seen.add(step)
        self.assertEqual(seen, {1, 2}, "a step 2 pair still gets step 1 lines too")
        seen = set()
        for seed in range(40):
            isl = island_of(2, seed=seed)
            for who in ("p0", "p1"):
                isl["players"][who]["confidence"] = 5
            morning(isl, ["p0", "p1"])
            seen.add(island.MEETINGS[isl["players"]["p0"]["met"]["line"]][1])
        self.assertIn("skate", seen, "two who have a friend may ride the skate spot")

    def test_the_phone_page_draws_the_line(self):
        root = Path(__file__).resolve().parent.parent / "web"
        self.assertIn('id="card-meet"', (root / "island.html").read_text())
        self.assertIn("v.card.meet", (root / "island.js").read_text())


class TestPlayerWithFriends(unittest.TestCase):
    def _mornings(self, isl: dict, who: tuple[str, ...], days: int) -> list[int]:
        """The pair plays `days` days in a row from 2026-10-09; answers each morning's line index."""
        lines = []
        for day in range(9, 9 + days):
            for w in who:
                play_day(isl, w, day=day)
            island.catch_up(isl, at(9, day=day + 1))
            lines.append(isl["players"][who[0]]["met"]["line"])
        return lines

    def test_a_pair_never_reads_a_line_twice_in_a_week_while_another_fits(self):
        # F029: with six step 1 lines, six mornings in a row read six different lines.
        step_1 = [i for i, m in enumerate(island.MEETINGS) if m[0] == 1]
        for seed in range(6):
            lines = self._mornings(island_of(2, seed=seed), ("p0", "p1"), 7)
            self.assertEqual(len(set(lines[:6])), 6, (seed, lines))
            self.assertTrue(set(lines) <= set(step_1), lines)
            self.assertIn(lines[6], lines[:3], "when every line is a week old, one of the oldest comes back")

    def test_a_pair_with_every_line_open_never_repeats_inside_seven_mornings(self):
        for seed in range(4):
            isl = island_of(2, seed=seed)
            for who in ("p0", "p1"):
                isl["players"][who]["confidence"] = 5
            lines = self._mornings(isl, ("p0", "p1"), 14)
            for start in range(len(lines) - island.MEET_WINDOW + 1):
                week = lines[start:start + island.MEET_WINDOW]
                self.assertEqual(len(set(week)), island.MEET_WINDOW, (seed, lines))

    def test_a_group_of_three_skips_what_any_two_of_them_read(self):
        isl = island_of(3, seed=2)
        first = self._mornings(isl, ("p0", "p1"), 1)[0]        # p2 stays home that day
        for day in range(10, 14):
            for w in ("p0", "p1", "p2"):
                play_day(isl, w, day=day)
            island.catch_up(isl, at(9, day=day + 1))
            self.assertEqual(len(isl["players"]["p0"]["met"]["with"]), 2)
            self.assertNotEqual(isl["players"]["p0"]["met"]["line"], first)

    def test_a_save_without_the_read_lines_record_still_meets(self):
        isl = morning(island_of(2), ["p0", "p1"])
        isl.pop("met_lines", None)
        for who in ("p0", "p1"):
            play_day(isl, who, day=10)
        island.catch_up(isl, at(9, day=11))
        self.assertIn("meet", island.view(isl, "p0", at(9, day=11))["card"])
        self.assertIn("p0|p1", isl["met_lines"])

    def test_islands_of_one_two_and_five_players_reach_the_feast(self):
        for others in (0, 1, 4):
            g = sim.play(11, "daily", "fits", others=others)
            self.assertIsNone(g["error"], others)
            self.assertEqual(g["peps"], sim.DAYS)
            if others:
                self.assertGreater(g["met"], sim.DAYS // 2)
            else:
                self.assertEqual(g["met"], 0)


if __name__ == "__main__":
    unittest.main()


class TestMeetingLineStandsApart(unittest.TestCase):
    """F032: the meeting line is not a second sentence of the news.

    On the phone it sits under the news with a gap and in the parcels'
    quieter type, so "The doormat walked off in the night." and "Ben and
    Eli took turns on the slide." read as two things.
    """

    def test_the_meeting_line_has_its_own_quieter_style(self):
        css = (Path(__file__).resolve().parent.parent / "web" / "island.css").read_text()
        rule = re.search(r"#card-meet\s*\{([^}]*)\}", css)
        self.assertIsNotNone(rule, "island.css has a rule for the meeting line")
        body = rule.group(1)
        self.assertRegex(body, r"margin-top:\s*(1[0-9]|[2-9][0-9])px", "a gap of 10px or more above it")
        self.assertRegex(body, r"font-size:\s*1[0-6]px", "smaller than the news (17px)")
        self.assertIn("color:", body, "a quieter colour than the news")
