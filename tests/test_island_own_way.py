"""Its own way (homectl/island.py `own_lines`, HOW.md "Its own way").

The tones you pick most change how it talks. On day 124 it gives Tofu a pep
talk in your tone, and on the speech days its speech is made of lines you
said. Two players with other habits get other lines, and each one hears only
lines that player picked.
"""
from __future__ import annotations

import datetime as dt
import json
import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import LA
from homectl import island, island_story


def play(habit: str, answer: str, days: int) -> dict:
    """Play `days` story days, one a calendar day: pick `habit` when it is offered, else the first tone."""
    start = dt.datetime(2026, 10, 9, tzinfo=LA)
    isl = island.new(7)
    island.act_in_place(isl, "owner", {"action": "start", "name": "Pip", "house": 7}, start.replace(hour=9))
    for i in range(days):
        day = start + dt.timedelta(days=i)
        island.act_in_place(isl, "owner", {"action": "read"}, day.replace(hour=9))
        n = isl["players"]["owner"]["day"]
        tones = island.day_tones(isl, "owner", n)
        island.act_in_place(isl, "owner", {"action": "pep", "tone": habit if habit in tones else tones[0]},
                            day.replace(hour=10))
        island.act_in_place(isl, "owner", {"action": "answer", "pick": answer}, day.replace(hour=18))
        island.act_in_place(isl, "owner", {"action": "sleep"}, day.replace(hour=21))
    return isl


def picked_lines(p: dict) -> set[str]:
    """Every pep talk and answer this player picked, filled with the name."""
    out = set()
    for row in p["log"]:
        words = island_story.day_words(island.story(), row["day"])
        out.add(words["pep"][row["pep"]].replace("{name}", p["name"]))
        if row["answer"]:
            out.add(words["answers"][row["answer"]].replace("{name}", p["name"]))
    return out


class OwnWay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.silly = play("silly", "laugh", 155)
        cls.brave = play("brave", "comfort", 155)

    def owner(self, isl):
        return isl["players"]["owner"]

    def test_the_way_is_the_tone_picked_most(self):
        self.assertEqual(island.way_of(self.owner(self.silly)), "silly")
        self.assertEqual(island.way_of(self.owner(self.brave)), "brave")
        self.assertIsNone(island.way_of({"tones": {t: 0 for t in island.TONES}}))

    def test_other_days_have_no_own_lines(self):
        self.assertIsNone(island.own_lines(self.owner(self.silly), 123))
        self.assertIsNone(island.own_lines(self.owner(self.silly), 157))

    def test_day_124_pep_talk_is_one_you_gave_in_your_tone(self):
        for isl, tone in ((self.silly, "silly"), (self.brave, "brave")):
            p = self.owner(isl)
            lines = island.own_lines(p, 124)
            self.assertEqual(len(lines), 1)
            mine = {island_story.day_words(island.story(), r["day"])["pep"][r["pep"]]
                    for r in p["log"] if r["day"] < 124 and r["pep"] == tone}
            self.assertIn(lines[0], mine)
        self.assertNotEqual(island.own_lines(self.owner(self.silly), 124),
                            island.own_lines(self.owner(self.brave), 124))

    def test_the_speech_holds_only_lines_that_player_picked(self):
        for isl in (self.silly, self.brave):
            p = self.owner(isl)
            for day in island.SPEECH_DAYS:
                speech = island.own_lines(p, day)
                self.assertEqual(len(speech), island.SPEECH_LINES)
                self.assertTrue(set(speech) <= picked_lines(p), day)
        a, b = island.own_lines(self.owner(self.silly), 156), island.own_lines(self.owner(self.brave), 156)
        self.assertFalse(set(a) & set(b))

    def test_a_silly_speech_is_mostly_silly(self):
        p = self.owner(self.silly)
        words = lambda r: island_story.day_words(island.story(), r["day"])     # noqa: E731
        silly = {words(r)["pep"]["silly"] for r in p["log"] if r["pep"] == "silly"}
        silly |= {words(r)["answers"]["laugh"] for r in p["log"] if r["answer"] == "laugh"}
        self.assertTrue(all(line in silly for line in island.own_lines(p, 156)))

    def test_todays_own_pick_is_not_a_line_it_learned_yet(self):
        # The evening answer writes today's row to the log before the card
        # is drawn again, so a line picked today must not jump into today's
        # pep talk or speech.
        offered = island_story.day_words(island.story(), 124)["pep"]
        isl = next(i for i in (self.silly, self.brave) if island.way_of(self.owner(i)) in offered)
        p = self.owner(isl)
        way = island.way_of(p)
        before = island.own_lines(p, 124)
        p2 = dict(p, log=p["log"] + [{"day": 124, "pep": way, "turn": "great", "answer": "laugh"}])
        self.assertEqual(island.own_lines(p2, 124), before)
        self.assertNotIn(offered[way].replace("{name}", p["name"]), island.own_lines(p2, 124))

    def test_the_card_carries_the_speech_in_the_evening(self):
        isl = json.loads(json.dumps(self.silly))
        start = dt.datetime(2026, 10, 9, tzinfo=LA) + dt.timedelta(days=155)
        island.act_in_place(isl, "owner", {"action": "read"}, start.replace(hour=9))
        self.assertEqual(self.owner(isl)["day"], 156)
        island.act_in_place(isl, "owner", {"action": "pep", "tone": "silly"}, start.replace(hour=10))
        v = island.view(isl, "owner", start.replace(hour=18))
        self.assertEqual(v["step"], "evening")
        self.assertEqual(v["card"]["own"], island.own_lines(self.owner(isl), 156))
        self.assertIn("own", island.view(isl, "owner", start.replace(hour=12))["card"])     # out
        self.assertNotIn("own", island.view(self.silly, "owner", start.replace(hour=8))["card"])   # news


if __name__ == "__main__":
    unittest.main()
