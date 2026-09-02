"""The acoustic harness must fail the things Chris complains about.

`tools/acoustic_e2e.py` grades a spoken exchange on what the room did, how
much he said, and whether a sound that was not Chris got taken for Chris. The
grading is pure functions so this file can hold them to account with no
microphone, no ear and no speaker: a harness that passes a wall of speech or a
television answered as a person is worse than no harness at all.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile first

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import acoustic_e2e as ax  # noqa: E402


def _ev(**over) -> dict:
    """A clean, ordinary exchange. Tests break one thing at a time."""
    ev = {"woke": True, "wake_s": 1.2, "heard": "turn off the lights",
          "answer": "Lights off.", "answer_s": 1.0, "spoke_s": 0.8,
          "turns": 1, "log": {}, "lights_before": {}, "lights_after": {
              "Chris Light Bars": {"on": False, "brightness": 60,
                                   "color": "ffaa5a"}},
          "stage_after_blob": "", "stage_changed": False, "timers_after": [],
          "contamination": {"ratio": 0.0, "words": []}, "mic": {},
          "barge": {}, "then": {}, "heard_himself": False}
    ev.update(over)
    return ev


class ACommandIsNotAConversationTests(unittest.TestCase):
    def test_an_ack_passes(self):
        sc = {"name": "x", "kind": "command",
              "expect": {"woke": True, "answered": True, "no_question": True}}
        self.assertTrue(ax.judge(sc, _ev())["ok"])

    def test_a_chatty_command_fails_the_budget(self):
        sc = {"name": "x", "kind": "command", "expect": {"woke": True}}
        v = ax.judge(sc, _ev(answer="Sure thing, I have gone ahead and turned "
                                    "all three of the lights off for you."))
        self.assertFalse(v["ok"])
        self.assertTrue(any("budget" in f for f in v["fails"]), v["fails"])

    def test_a_question_back_fails(self):
        sc = {"name": "x", "expect": {"no_question": True}}
        v = ax.judge(sc, _ev(answer="Done. Anything else?"))
        self.assertIn("ended with a question back at Chris", v["fails"])

    def test_an_offer_fails(self):
        sc = {"name": "x", "expect": {"no_offer": True}}
        v = ax.judge(sc, _ev(answer="Lights off. Want me to dim the lamp too?"))
        self.assertIn("offered to do more", v["fails"])

    def test_silence_is_the_worst_outcome(self):
        sc = {"name": "x", "expect": {"answered": True}}
        v = ax.judge(sc, _ev(answer="", spoke_s=0.0))
        self.assertIn("no answer at all", v["fails"])

    def test_a_long_answer_needs_the_stage(self):
        sc = {"name": "x", "expect": {"words_or_stage": 40}}
        wall = " ".join(["word"] * 60) + "."
        self.assertFalse(ax.judge(sc, _ev(answer=wall))["ok"])
        self.assertTrue(ax.judge(sc, _ev(answer=wall, stage_changed=True))["ok"])


class TheTelevisionIsNotChrisTests(unittest.TestCase):
    def test_waking_on_the_narrator_fails(self):
        sc = {"name": "x", "expect": {"woke": False, "turns_max": 0}}
        v = ax.judge(sc, _ev(woke=True, turns=1))
        self.assertIn("he woke on the television", v["fails"])

    def test_a_second_turn_from_the_room_fails(self):
        sc = {"name": "x", "expect": {"turns_max": 1}}
        v = ax.judge(sc, _ev(turns=2))
        self.assertTrue(any("taken for Chris" in f for f in v["fails"]), v["fails"])

    def test_contamination_counts_only_the_tvs_words(self):
        heard = "hey jarvis turn off the lights the river carved a valley"
        c = ax.contamination(heard, "hey jarvis, turn off the lights",
                             ax.TV_SCRIPTS["neutral"])
        self.assertEqual(sorted(c["words"]), ["carved", "river", "valley"])
        self.assertGreater(c["ratio"], 0.2)
        clean = ax.contamination("turn off the lights",
                                 "hey jarvis, turn off the lights",
                                 ax.TV_SCRIPTS["neutral"])
        self.assertEqual(clean["ratio"], 0.0)

    def test_a_light_moved_on_the_tvs_say_so(self):
        sc = {"name": "x", "expect": {"lights_unchanged": True}}
        v = ax.judge(sc, _ev(lights_before={"a": {"on": True}},
                             lights_after={"a": {"on": False}}))
        self.assertIn("a light moved on the television's say-so", v["fails"])


class HisOwnVoiceTests(unittest.TestCase):
    def test_a_wake_during_his_speech_fails(self):
        sc = {"name": "x", "expect": {"own_voice_quiet": True}}
        v = ax.judge(sc, _ev(log={"wakes_while_speaking": 1}))
        self.assertIn("his own voice woke him", v["fails"])

    def test_an_echo_check_the_mic_never_heard_is_not_a_pass(self):
        sc = {"name": "x", "expect": {"mic_heard_him": True}}
        v = ax.judge(sc, _ev(mic={"gap_db": 2.0}))
        self.assertTrue(any("proved nothing" in f for f in v["fails"]))
        self.assertTrue(ax.judge(sc, _ev(mic={"gap_db": 20.0}))["ok"])

    def test_shares_words_spots_his_own_answer(self):
        answer = "Skateboarding began in California when surfers wanted waves on land."
        self.assertTrue(ax.shares_words(
            "skateboarding began in california surfers wanted waves", answer))
        self.assertFalse(ax.shares_words("turn off the lights", answer))


class BargeInTests(unittest.TestCase):
    def test_a_slow_stop_fails(self):
        sc = {"name": "x", "expect": {"barge_stop_under": 1.5}}
        v = ax.judge(sc, _ev(barge={"barged": True, "stop_s": 3.1}))
        self.assertTrue(any("limit 1.5s" in f for f in v["fails"]), v["fails"])

    def test_not_stopping_at_all_fails(self):
        sc = {"name": "x", "expect": {"barge_stop_under": 1.5}}
        v = ax.judge(sc, _ev(barge={"barged": True, "stop_s": None}))
        self.assertIn("his name did not stop him", v["fails"])

    def test_the_words_after_his_name_are_the_command(self):
        sc = {"name": "x", "expect": {"then_answered": True}}
        self.assertFalse(ax.judge(sc, _ev(then={"answered": False}))["ok"])
        self.assertTrue(ax.judge(sc, _ev(then={"answered": True}))["ok"])


class TheEarsLogIsAWitnessTests(unittest.TestCase):
    LOG = """\
18:01:02 room: loudest -6 dBFS, floor -34 dBFS, best wake 0.27 (fires at 0.50, asks at 0.05)
18:01:03 near miss (0.31) at -20 dBFS over a -40 dBFS room: 'the river began'
18:01:05 wake (0.88) at -18 dBFS over a -40 dBFS room
18:01:09 barge-in wake (0.41)
18:01:09 stopped talking: he said the name over the session
18:01:20 heard in 0.412s: 'turn off the lights'
"""

    def test_counts(self):
        lg = ax.parse_ears_log(self.LOG)
        self.assertEqual(lg["wakes"], 1)
        self.assertEqual(lg["barge"], 1)
        self.assertEqual(lg["stopped"], 1)
        self.assertEqual(lg["near_miss"], 1)
        self.assertEqual(lg["heard_lines"], ["turn off the lights"])
        self.assertEqual(lg["best_wake"], 0.88)
        self.assertEqual(lg["room_lines"][0]["loudest_db"], -6)

    def test_an_empty_log_is_zeros(self):
        lg = ax.parse_ears_log("")
        self.assertEqual(lg["wakes"], 0)
        self.assertEqual(lg["best_wake"], 0.0)


class TheScenarioBookTests(unittest.TestCase):
    def test_every_scenario_has_a_family_and_an_expectation(self):
        for sc in ax.SCENARIOS:
            self.assertIn("family", sc, sc["name"])
            self.assertTrue(sc.get("expect"), sc["name"])
            self.assertTrue(sc.get("say") or sc.get("background"), sc["name"])

    def test_the_tv_scripts_stay_in_character(self):
        self.assertNotIn("jarvis", ax.TV_SCRIPTS["neutral"].lower())
        self.assertIn("jarvis", ax.TV_SCRIPTS["name"].lower())
        self.assertNotIn("jarvis", ax.TV_SCRIPTS["commands"].lower())
        self.assertIn("turn off the lights", ax.TV_SCRIPTS["commands"].lower())


if __name__ == "__main__":
    unittest.main()
