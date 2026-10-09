"""What the phone gets (homectl/island.py `view`, HOW.md "What the phone gets").

The view holds the words of the step, the choices, and what can be done now,
so a page draws it and decides nothing.
"""
from __future__ import annotations

import json
import unittest

from tests import support  # noqa: F401  dev profile
from tests.test_island_rules import at, play_to, started
from homectl import island


class View(unittest.TestCase):
    def test_no_smiski_yet(self):
        v = island.view(island.new(7), "owner", at(9))
        self.assertEqual((v["ok"], v["player"], v["smiski"], v["can"]), (True, "owner", None, ["start"]))
        self.assertEqual(v["houses"], list(island.HOUSES))

    def test_the_news_card(self):
        v = island.view(started(), "owner", at(9))
        words = island.island_story.day_words(island.story(), 1)
        self.assertEqual(v["step"], "news")
        self.assertEqual(v["card"], {"kind": "news", "text": words["news"]})
        self.assertEqual((v["day"], v["week"], v["week_name"]), (1, 1, "The box on the beach"))
        self.assertEqual(v["smiski"]["step_name"], "Hides")
        self.assertIn("read", v["can"])
        self.assertNotIn("pep", v["can"])

    def test_the_moment_has_three_picks_with_their_words(self):
        isl = play_to(started(), "moment")
        v = island.view(isl, "owner", at(10))
        words = island.island_story.day_words(island.story(), 1)
        self.assertEqual(v["card"]["text"], words["moment"])
        self.assertEqual(v["card"]["with"], island.plan_day(1)["with"])
        self.assertEqual([p["tone"] for p in v["picks"]], island.day_tones(isl, "owner", 1))
        self.assertEqual(v["picks"][0]["text"], words["pep"][v["picks"][0]["tone"]])
        self.assertIn("pep", v["can"])

    def test_out_says_when_it_is_back_and_the_evening_fills_the_name(self):
        isl = play_to(started(), "out")
        v = island.view(isl, "owner", at(10))
        self.assertEqual((v["card"]["kind"], v["later"]), ("out", "Back at 5"))
        v = island.view(isl, "owner", at(18))
        self.assertEqual(v["step"], "evening")
        self.assertEqual([p["pick"] for p in v["picks"]], list(island.ANSWERS))
        self.assertNotIn("{name}", json.dumps(v))
        self.assertEqual(v["can"][0], "answer")

    def test_an_answer_gets_a_reply_and_a_sign(self):
        isl = play_to(started(), "evening")
        self.assertNotIn("answer", island.view(isl, "owner", at(18))["card"])
        words = island.island_story.day_words(island.story(), 1)
        for pick in island.ANSWERS:
            done = island.act(isl, "owner", {"action": "answer", "pick": pick}, at(18))
            card = island.view(done, "owner", at(18))["card"]
            self.assertEqual(card["answer"]["pick"], pick)
            self.assertEqual(card["answer"]["you"], island._fill_name(words["answers"][pick], "Pip"))
            self.assertEqual(card["answer"]["sign"], island.SIGNS[pick])
            self.assertEqual(card["answer"]["reply"], island.SIGN_WORDS[pick].replace("{name}", "Pip"))
            self.assertNotIn("{name}", json.dumps(card))

    def test_snack_leaves_can_when_it_is_full(self):
        isl = started()
        for _ in range(island.SNACKS_A_DAY):
            isl = island.act(isl, "owner", {"action": "snack"}, at(9))
        self.assertNotIn("snack", island.view(isl, "owner", at(9))["can"])

    def test_asleep_says_when_it_is_up(self):
        isl = play_to(started(), "asleep")
        v = island.view(isl, "owner", at(21))
        self.assertEqual((v["card"], v["can"], v["later"]), ({"kind": "asleep"}, [], "Up in the morning"))

    def test_the_view_changes_nothing(self):
        isl = play_to(started(), "out")
        before = json.dumps(isl, sort_keys=True)
        island.view(isl, "owner", at(9, day=11))
        self.assertEqual(json.dumps(isl, sort_keys=True), before)


if __name__ == "__main__":
    unittest.main()
