"""Every turn carried the room and nothing carried the person.

Asked "what am I doing today" Jarvis had the weekday. The deep brain was told
to read INDEX.md per question, which is slow and skips the files that change
daily. homectl/today.py writes the day as sentences, from the sources that
change (Basis, the plan, the weather, FinHub, the home list, the calendar
facts that need no calendar), and three places speak from it: the live
persona, the router's per-question parenthesis, and the morning brief.
"""
from __future__ import annotations

import time
import unittest
from datetime import datetime
from unittest import mock

import tests.support  # noqa: F401
from homectl import ambient, live, today

WED = datetime(2026, 9, 2, 9, 30).timestamp()       # a Wednesday, the 2nd
SAT = datetime(2026, 9, 5, 12, 0).timestamp()
FIFTEENTH = datetime(2026, 9, 15, 8, 0).timestamp()
LAST = datetime(2026, 9, 30, 8, 0).timestamp()
FIRST = datetime(2026, 10, 1, 8, 0).timestamp()

HEALTH = {"lines": ["Training plan for today: Day B. Two extra sets, left leg only.",
                    "He slept 5.2 hours last night (his week averages 6.3)."],
          "plan": {"found": True, "what": "Day B", "extra": "Two extra sets, left leg only."},
          "sleep": {"logged": True, "hours": 5.2, "week_avg": 6.3}}
MONEY = {"owed_to_chris": 1125.63, "chris_owes": 0,
         "unpaid_bills": [{"name": "internet", "amount": 60}], "unpaid_total": 60}


def _sources(**over):
    """Patch every source at once; a test overrides the one it is about."""
    fake = {"_health": lambda: HEALTH, "_weather": lambda: "sunny, high of 82",
            "_money": lambda: MONEY, "_tasks": lambda: ["Kalshi review"]}
    fake.update(over)
    patches = [mock.patch.object(today, name, fn) for name, fn in fake.items()]
    return patches


class _Fresh(unittest.TestCase):

    def setUp(self):
        today._CACHE.update(at=0.0, facts=None)
        self.patches = _sources()
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        today._CACHE.update(at=0.0, facts=None)


class LinesTests(_Fresh):

    def test_the_day_reads_as_sentences(self):
        text = " ".join(today.facts(WED, force=True)["lines"])
        self.assertIn("Day B", text)
        self.assertIn("5.2 hours", text)
        self.assertIn("Weather: sunny", text)
        self.assertIn("owed $1,126", text)
        self.assertIn("1 bills unpaid", text)
        self.assertIn("Kalshi review", text)

    def test_one_dead_source_costs_its_line_and_nothing_else(self):
        def boom():
            raise RuntimeError("FinHub is down")
        with mock.patch.object(today, "_money", boom):
            f = today.facts(WED, force=True)
        text = " ".join(f["lines"])
        self.assertNotIn("Money", text)
        self.assertIn("Day B", text)
        self.assertIn("FinHub is down", f["errors"]["money"])

    def test_the_calendar_needs_no_calendar(self):
        self.assertTrue(any("Payday" in l for l in today.facts(FIFTEENTH, force=True)["lines"]))
        self.assertTrue(any("Payday" in l for l in today.facts(LAST, force=True)["lines"]))
        self.assertTrue(any("Rent day" in l for l in today.facts(FIRST, force=True)["lines"]))
        self.assertTrue(any("Megan" in l for l in today.facts(SAT, force=True)["lines"]))
        wed = today.facts(WED, force=True)["lines"]
        self.assertFalse(any("Megan" in l or "Payday" in l for l in wed))

    def test_the_block_is_empty_when_there_is_nothing_to_say(self):
        with mock.patch.object(today, "_health", lambda: {}), \
             mock.patch.object(today, "_weather", lambda: ""), \
             mock.patch.object(today, "_money", lambda: {}), \
             mock.patch.object(today, "_tasks", lambda: []):
            self.assertEqual(today.block(WED), "")

    def test_it_is_cached_so_every_question_can_carry_it(self):
        calls = []
        with mock.patch.object(today, "_weather", lambda: calls.append(1) or "x"):
            today.facts(WED, force=True)
            today.facts(WED + 10)
            today.facts(WED + 20)
        self.assertEqual(len(calls), 1)


class ThreeMouthsOneSourceTests(_Fresh):

    def test_the_live_persona_carries_today(self):
        with mock.patch("time.time", return_value=WED):
            context = live.persona_context()
        self.assertIn("TODAY (Wednesday 2026-09-02)", context)
        self.assertIn("Day B", context)
        # And the clock line still follows it.
        self.assertIn("The time is", context)

    def test_the_router_parenthesis_carries_today(self):
        import server
        line = server._today_context()
        self.assertTrue(line.startswith(" (Today: "))
        self.assertIn("Day B", line)

    def test_a_broken_today_never_breaks_a_question(self):
        import server
        with mock.patch.object(today, "inline", side_effect=RuntimeError("x")):
            self.assertEqual(server._today_context(), "")

    def test_the_morning_brief_is_composed_from_facts(self):
        asked = []
        with mock.patch.object(ambient, "_brain",
                               lambda prompt, **k: asked.append(prompt) or "Morning."), \
             mock.patch.object(ambient, "held", lambda clear=False: []):
            ambient.compose_brief(WED)
        self.assertEqual(len(asked), 1)
        self.assertIn("Day B", asked[0])
        self.assertIn("do not re-read files", asked[0])


class CardsTests(_Fresh):

    def test_the_deck_gets_the_plan_and_the_sleep_and_nothing_private(self):
        cards = today.cards(WED)
        eyebrows = [c["eyebrow"] for c in cards]
        self.assertEqual(eyebrows, ["today, wednesday", "sleep"])
        self.assertEqual(cards[0]["headline"], "Day B")
        self.assertEqual(cards[1]["headline"], "5.2 hours")
        text = " ".join(str(v) for c in cards for v in c.values())
        self.assertNotIn("drink", text.lower())
        self.assertNotIn("knee", text.lower())


if __name__ == "__main__":
    unittest.main()
