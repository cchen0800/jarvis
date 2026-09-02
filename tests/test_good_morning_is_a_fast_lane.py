"""The greeting that starts the day should not wait on a model.

"Good night" lands in the fast lane and the room is dark in a second. "Good
morning" went to the live model, which took a few seconds and sometimes just
said hello back without touching a light. Chris asked for the mirror on
2026-09-01: the wake look, the TV up, "Morning." back, before any model runs.
"""
from __future__ import annotations

import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import ambient, config, devmode, firetv, presets, stage
import server


class GoodMorningTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        presets.apply("night")
        firetv.power(False)

    def test_the_bare_greeting_is_answered_from_the_fast_lane(self) -> None:
        for said in ("good morning jarvis", "morning", "jarvis i m up",
                     "hey jarvis good morning", "i am awake"):
            with self.subTest(said=said):
                self.assertEqual(server._fast_intent(said, speak=False), "Morning.")

    def test_it_puts_the_room_in_the_wake_look(self) -> None:
        server._fast_intent("good morning", speak=False)
        self.assertEqual(config.read_state()["scene"], ambient.WAKE_SCENE)
        self.assertNotEqual((stage.state() or {}).get("kind"), "black")
        self.assertNotIn("tv_brightness_saved", config.read_state())

    def test_a_question_after_the_greeting_still_reaches_the_model(self) -> None:
        out = server._fast_intent("good morning what s the weather", speak=False)
        self.assertNotEqual(out, "Morning.")
        self.assertEqual(config.read_state()["scene"], "night")

    def test_the_reply_is_prewarmed(self) -> None:
        self.assertIn("Morning.", server.FAST_SPEECH_PREWARM)
