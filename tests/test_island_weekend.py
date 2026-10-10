"""M004: the shared weekend. On the island's Friday and Saturday each player picks a
picnic, a film night or a fishing contest for Sunday. The most votes win, a tie
goes to the seed's pick, and Sunday's news says what happened and who came."""
from __future__ import annotations

import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at
from tests.test_island_meet import island_of, play_day
from homectl import island


def to_friday(isl: dict, n: int) -> dict:
    """Every player plays four days (October 9 to 12), so story day 5, the Friday, is October 13."""
    for day in range(9, 13):
        for i in range(n):
            play_day(isl, f"p{i}", day)
        island.catch_up(isl, at(9, day=day + 1))
    return isl


def vote(isl: dict, who: str, event, day: int = 13) -> dict:
    return island.act(isl, who, {"action": "vote", "event": event}, at(11, day=day))


def to_sunday(isl: dict, n: int) -> dict:
    """The players play Friday (October 13) and Saturday; it is Sunday morning, October 15."""
    for day in (13, 14):
        for i in range(n):
            play_day(isl, f"p{i}", day)
        island.catch_up(isl, at(9, day=day + 1))
    return isl


class Weekend(unittest.TestCase):
    def test_the_vote_opens_on_friday_and_not_before(self):
        isl = island_of(1)
        self.assertIsNone(island.view(isl, "p0", at(11))["vote"], "Monday: no vote")
        with self.assertRaises(island.Refused):
            vote(isl, "p0", "picnic", day=9)
        isl = to_friday(isl, 1)
        self.assertEqual(isl["players"]["p0"]["day"], 5)
        v = island.view(isl, "p0", at(11, day=13))["vote"]
        self.assertEqual(v, {"day": 7, "picks": list(island.WEEKEND), "mine": None})

    def test_a_vote_and_a_changed_vote(self):
        isl = to_friday(island_of(1), 1)
        isl = vote(isl, "p0", "picnic")
        self.assertEqual(island.view(isl, "p0", at(11, day=13))["vote"]["mine"], "picnic")
        isl = vote(isl, "p0", "film", day=14)      # Saturday: the pick can still change
        self.assertEqual(isl["votes"], {"7": {"p0": "film"}})
        with self.assertRaises(island.Refused):
            vote(isl, "p0", "swim")

    def test_the_most_votes_win(self):
        isl = to_friday(island_of(3), 3)
        for who, pick in (("p0", "fishing"), ("p1", "picnic"), ("p2", "fishing")):
            isl = vote(isl, who, pick)
        isl = to_sunday(isl, 3)
        w = island.weekend(isl)
        self.assertEqual((w["day"], w["event"], w["at"], w["came"]), (7, "fishing", "j3", ["p0", "p1", "p2"]), "everyone who voted came")

    def test_a_tie_goes_to_the_seed_and_the_same_seed_picks_the_same(self):
        picks = set()
        for seed in range(6):
            isl = to_friday(island_of(2, seed=seed), 2)
            isl = vote(vote(isl, "p0", "picnic"), "p1", "film")
            isl = to_sunday(isl, 2)
            event = island.weekend(isl)["event"]
            self.assertIn(event, ("picnic", "film"), "a tie goes to one of the tied, never the third")
            again = to_sunday(vote(vote(to_friday(island_of(2, seed=seed), 2), "p0", "picnic"), "p1", "film"), 2)
            self.assertEqual(island.weekend(again)["event"], event)
            picks.add(event)
        self.assertEqual(picks, {"picnic", "film"}, "the seed decides, not the order of the names")

    def test_one_player_gets_their_pick(self):
        isl = to_sunday(vote(to_friday(island_of(1), 1), "p0", "film"), 1)
        self.assertEqual(island.weekend(isl)["event"], "film")

    def test_no_vote_lets_the_seed_pick(self):
        isl = to_sunday(to_friday(island_of(2), 2), 2)
        w = island.weekend(isl)
        self.assertIn(w["event"], island.WEEKEND)
        self.assertEqual(w["came"], [])
        card = island.view(isl, "p0", at(9, day=15))["card"]
        self.assertNotIn("came", card["weekend"])

    def test_sundays_news_for_two_players(self):
        isl = to_sunday(vote(vote(to_friday(island_of(2), 2), "p0", "picnic"), "p1", "picnic"), 2)
        for who, names in (("p0", "Pip and Burse"), ("p1", "Burse and Pip")):
            v = island.view(isl, who, at(9, day=15))
            self.assertEqual(v["step"], "news")
            self.assertEqual(v["card"]["weekend"], f"The island had a picnic by the windmill. {names} came.", "you first")
            self.assertIsNone(v["vote"], "Sunday: the vote is closed")
        tv = island.tv(isl, at(9, day=15))
        self.assertEqual(tv["weekend"], {"event": "picnic", "at": "wm2"})
        play_day(isl, "p0", 15)
        island.catch_up(isl, at(9, day=16))
        self.assertNotIn("weekend", island.tv(isl, at(9, day=16)), "Monday: gone")
        self.assertNotIn("weekend", island.view(isl, "p0", at(9, day=16))["card"])

    def test_sundays_line_names_three_and_counts_the_rest(self):
        """F030: with five voters the line names you and two more, then "and 2 more came"."""
        isl = to_friday(island_of(5), 5)
        for i in range(5):
            isl = vote(isl, f"p{i}", "picnic")
        isl = to_sunday(isl, 5)
        line = lambda who: island.view(isl, who, at(9, day=15))["card"]["weekend"]     # noqa: E731
        self.assertEqual(line("p0"), "The island had a picnic by the windmill. Pip, Burse, Nav and 2 more came.")
        self.assertEqual(line("p3"), "The island had a picnic by the windmill. Dorbo, Pip, Burse and 2 more came.")
        isl = to_sunday(to_friday(island_of(4), 4), 4)
        isl["votes"] = {"7": {f"p{i}": "fishing" for i in range(4)}}
        self.assertEqual(line("p3"), "The island held a fishing contest off the pier. Dorbo, Pip, Burse and 1 more came.")
        isl["votes"]["7"].pop("p3")
        self.assertEqual(line("p3"), "The island held a fishing contest off the pier. Pip, Burse and Nav came.", "not a voter: id order")

    def test_sundays_line_fits_with_28_long_names(self):
        """F030: 28 players with 12 letter names, the longest event line, and the line stays under NEWS_MAX."""
        from homectl import island_story
        isl = island.new(7)
        for i in range(28):
            name = "Abcdefghij" + chr(65 + i // 26) + chr(65 + i % 26)
            isl = island.act(isl, f"p{i:02d}", {"action": "start", "name": name, "house": 1 + i}, at(9))
        for day in range(9, 15):
            play_day(isl, "p00", day)
            island.catch_up(isl, at(9, day=day + 1))
        self.assertEqual(island.island_day(isl), 7, "Sunday")
        isl["votes"] = {"7": {f"p{i:02d}": "film" for i in range(28)}}
        self.assertEqual(island.view(isl, "p00", at(9, day=15))["card"]["weekend"], island.weekend_line(isl, "p00"))
        for who in ("p00", "p27"):        # p27 never left its box, so it reads the rule, not the card
            text = island.weekend_line(isl, who)
            self.assertTrue(text.startswith("The island watched a film on the square, under the stars. "), text)
            self.assertIn("more came.", text)
            self.assertIn(isl["players"][who]["name"], text, "you first")
            self.assertLessEqual(len(text), island_story.NEWS_MAX, text)
            self.assertEqual(island_story.line_faults(text, island_story.NEWS_MAX), [], text)

    def test_a_line_fits_the_bar(self):
        for event in island.WEEKEND:
            line = island.WEEKEND_LINES[event]
            self.assertLessEqual(len(line), 90)
            self.assertNotIn("—", line)

    def test_a_save_without_votes_plays(self):
        isl = to_friday(island_of(1), 1)
        isl.pop("votes", None)
        self.assertIsNone(island.weekend(isl))
        self.assertEqual(island.view(isl, "p0", at(11, day=13))["vote"]["mine"], None)

    def test_the_page_has_the_vote(self):
        page = open("web/island.js", encoding="utf-8").read()
        self.assertTrue("action: 'vote'" in page and "v.vote" in page, "the page casts a vote from the view")


if __name__ == "__main__":
    unittest.main()
