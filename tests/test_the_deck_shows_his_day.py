"""The deck showed the world and not his day.

News, a fact, a photo, net worth, Kalshi: all of it went round and none of
it said "Wednesday: Day B, extra left-leg sets" or "you slept five hours".
The two cards come from homectl/today.py, the same facts the voice speaks
from, and nothing about drinks or the knee reaches a screen a guest can see.
"""
from __future__ import annotations

import unittest
from unittest import mock

import tests.support  # noqa: F401
from homectl import ambient, today


class DeckTests(unittest.TestCase):

    def test_his_day_joins_the_deck_with_an_about_line(self):
        mine = [{"eyebrow": "today, wednesday", "headline": "Day B",
                 "body": "Two extra sets, left leg only."},
                {"eyebrow": "sleep", "headline": "5.2 hours"}]
        with mock.patch.object(today, "cards", return_value=mine), \
             mock.patch.object(ambient, "_world_cards", return_value=[]):
            cards = ambient.ambient_cards({}, 1_000_000.0)
        heads = [c["headline"] for c in cards]
        self.assertIn("Day B", heads)
        self.assertIn("5.2 hours", heads)
        plan = next(c for c in cards if c["headline"] == "Day B")
        self.assertEqual(plan["about"], "today, wednesday: Day B: Two extra sets, left leg only.")

    def test_a_dead_source_costs_its_cards_and_not_the_deck(self):
        with mock.patch.object(today, "cards", side_effect=RuntimeError("no db")), \
             mock.patch.object(ambient, "_world_cards",
                               return_value=[{"eyebrow": "photo", "image": "x"}]):
            cards = ambient.ambient_cards({}, 1_000_000.0)
        self.assertTrue(any(c.get("eyebrow") == "photo" for c in cards))


if __name__ == "__main__":
    unittest.main()
