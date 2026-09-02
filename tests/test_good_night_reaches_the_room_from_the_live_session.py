"""The words that bracket his day are commands on every door.

On 2026-09-01 Chris said "good night" three times and the lights and the TV
stayed on. The text lane (server._fast_intent) ran the night preset in tests,
but in the room his words stream into the live session, where "good night"
was only an end phrase: the session hung up and nothing moved. These tests
hold both doors to one helper, and make the live session act on it.
"""
from __future__ import annotations

import time
import unittest

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import live, voice_intents


class _Session(live.LiveSession):
    """A LiveSession with no cloud behind it. Only the overrides are under test."""

    def __init__(self) -> None:
        object.__setattr__(self, "route", "tv")
        self.tools = live.Tools()
        self._heard_buf, self._heard_at, self._home_fired = "", 0.0, 0.0
        self._end_at, self._lane, self._lane_fired = 0.0, None, None
        self.ended_by_phrase = False


class OneHelperForBothDoorsTests(unittest.TestCase):
    def test_night_phrases(self) -> None:
        for said in ("good night", "goodnight jarvis", "okay good night",
                     "night night", "i'm going to bed", "off to sleep now",
                     "Good night, Jarvis."):
            self.assertEqual(voice_intents.bedtime_lane(said), "night", said)

    def test_morning_phrases(self) -> None:
        for said in ("good morning", "morning jarvis", "i'm up", "i am awake",
                     "hey jarvis good morning"):
            self.assertEqual(voice_intents.bedtime_lane(said), "morning", said)

    def test_a_sentence_around_the_phrase_is_not_a_lane(self) -> None:
        for said in ("good night turn the tv off", "good morning what's the weather",
                     "is it a good night for a walk", "morning brief please", ""):
            self.assertIsNone(voice_intents.bedtime_lane(said), said)


class TheLiveSessionActsOnItTests(unittest.TestCase):
    def setUp(self) -> None:
        self.sess = _Session()

    def test_good_night_is_marked_to_run_and_to_end(self) -> None:
        self.sess._on_heard("good night", loop=None)
        self.assertEqual(self.sess._lane[0], "night")
        self.assertGreater(self.sess._end_at, 0.0)

    def test_good_morning_is_marked_to_run_but_not_to_end(self) -> None:
        self.sess._on_heard("good morning jarvis", loop=None)
        self.assertEqual(self.sess._lane[0], "morning")
        self.assertEqual(self.sess._end_at, 0.0)

    def test_more_words_cancel_the_pending_lane(self) -> None:
        self.sess._on_heard("good night", loop=None)
        self.sess._on_heard("turn the tv off", loop=None)
        self.assertIsNone(self.sess._lane)
        self.assertEqual(self.sess._end_at, 0.0)

    def test_a_lane_runs_once_per_session(self) -> None:
        self.sess._on_heard("good morning", loop=None)
        self.sess._fire_lane("morning")
        time.sleep(0.05)
        self.sess._heard_at = 0.0          # a new utterance
        self.sess._on_heard("good morning", loop=None)
        self.assertIsNone(self.sess._lane)
