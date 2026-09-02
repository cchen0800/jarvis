"""Room commands he says every day used to cost ten seconds each.

One night of the Mini's ear log, 2026-09-01 into 2026-09-02, with the source
and the wall clock beside every sentence:

    'Make the lights all blue.'          18.6s  warm-brain
    'Make the lights brighter.'           9.1s  warm-brain
    'Turn everything off.'               24.0s  warm-brain
    'Pause.'                              8.2s  warm-brain
    'Hey Jarvis, turn on the T V'        14.6s  warm-brain
    'Haiti Jarvis, make the lights purple.'   24.4s  warm-brain
    'Turn the lights on.'                 2.2s  fast-path

Transcription was never the problem: it ran in 0.1s. Every one of these is a
lane that already existed and missed by one word, so the sentence went to a
language model to be told what "dimmer" means. This file is that one word,
seven times over.
"""
from __future__ import annotations

import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import server
from homectl import devmode, lights, voice_intents


def lane(text: str) -> str | None:
    """What Chris said, through the ear's stripper, into the fast lanes."""
    return server._fast_intent(voice_intents.strip_wake_prefix(text),
                               speak=False)


class TheLightsTests(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def _brightness(self) -> int:
        d = next(x for x in devmode.snapshot()["lights"]
                 if x["name"] == "Chris Light Bars")
        return d["brightness"]

    def test_a_level_word_is_still_a_level(self) -> None:
        """The old contract. "Dim" names a level and does not step."""
        for phrase, level in (("dim the lights", 25),
                              ("brighten the lights", 90),
                              ("make the lights dim", 25),
                              ("make the lights all bright", 90)):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), f"Brightness {level}.")

    def test_brighter_and_dimmer_step_from_the_room(self) -> None:
        """"Make the lights brighter" is a step, not a level.

        Answering 90 to it is right once and wrong every time after, which is
        why he said it three times in a row that night.
        """
        lights.set_light("all", on=True, brightness=40, color="warm")
        with mock.patch.object(server, "_room_brightness", return_value=40):
            self.assertEqual(lane("make the lights brighter"), "Brightness 65.")
        with mock.patch.object(server, "_room_brightness", return_value=65):
            self.assertEqual(lane("make the lights a bit dimmer"),
                             "Brightness 40.")

    def test_a_step_off_the_ceiling_stays_on_the_scale(self) -> None:
        with mock.patch.object(server, "_room_brightness", return_value=95):
            self.assertEqual(lane("make the lights brighter"), "Brightness 100.")
        with mock.patch.object(server, "_room_brightness", return_value=10):
            self.assertEqual(lane("make the lights darker"), "Brightness 5.")

    def test_a_dark_room_has_nothing_to_step_from(self) -> None:
        """No percentage in the line means every light is off. Fall back to
        the level rather than refusing, so the answer is still instant."""
        self.assertIsNone(server._room_brightness())
        self.assertEqual(lane("make the lights brighter"), "Brightness 90.")

    def test_all_after_the_noun_is_still_all(self) -> None:
        """"Turn the lights all off" is the same sentence as "turn all the
        lights off", and only the second one was a lane."""
        for phrase in ("turn the lights all off", "turn all the lights off",
                       "lights all off"):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), "Lights off.")


class EverythingOffTests(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def test_the_whole_room_goes_off_in_one_sentence(self) -> None:
        for phrase in ("turn everything off", "turn off everything",
                       "turn it all off", "shut everything off",
                       "turn the whole room off"):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), "Everything off.")

    def test_it_never_puts_the_tv_in_standby(self) -> None:
        """The TV is the speaker over HDMI, so standby makes him mute. This
        lane is the night preset, which leaves the panel on and black."""
        with mock.patch.object(server.presets, "apply") as apply:
            self.assertEqual(lane("turn everything off"), "Everything off.")
        apply.assert_called_once_with("night")

    def test_everything_on_is_not_a_lane(self) -> None:
        """Off is one thing. On could be the lights, the TV, the music or all
        three, and a guess there is worse than the model's question."""
        self.assertIsNone(lane("turn everything on"))


class TheMusicTests(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def test_a_bare_pause_is_a_pause(self) -> None:
        for phrase in ("pause", "pause it", "pause that", "pause the music"):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), "Paused.")

    def test_a_bare_stop_still_goes_to_the_model(self) -> None:
        """"Stop" can mean the music, the light show, or stop talking. The
        model can read the room; a regex cannot."""
        self.assertIsNone(lane("stop"))


class TheBoxHeSpellsWithASpaceTests(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def test_t_v_is_a_tv(self) -> None:
        """Parakeet writes "T V". Every lane spells it "tv", so the ear's
        spelling was costing 14.6s a sentence."""
        for phrase, answer in (("turn on the T V", "TV on."),
                               ("turn the T V off", "TV off."),
                               ("turn the tv on", "TV on."),
                               ("turn off the tv", "TV off.")):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), answer)


class TheNameHeNeverSpellsRightTests(unittest.TestCase):

    def setUp(self) -> None:
        devmode.reset()

    def test_one_junk_word_before_the_name_comes_off(self) -> None:
        """Whatever Parakeet wrote where "hey" was, the command survives."""
        for phrase in ("Haiti Jarvis, make the lights purple",
                       "Peter jarvis. make the lights purple",
                       "hey jarvis make the lights purple",
                       "okay, jarvis, make the lights purple"):
            with self.subTest(phrase=phrase):
                self.assertEqual(lane(phrase), "Purple.")

    def test_a_question_about_him_keeps_its_words(self) -> None:
        """One leading word is a mangled "hey". Two is a clause, and a
        question word is a question, so "Is Jarvis on?" is not "on"."""
        for phrase in ("Is Jarvis on?", "does jarvis work",
                       "I told Jarvis to wait", "and jarvis said no",
                       "what if I say jarvis", "the jar of pickles is empty"):
            with self.subTest(phrase=phrase):
                self.assertEqual(voice_intents.strip_wake_prefix(phrase),
                                 phrase)

    def test_the_bare_name_is_still_a_summons(self) -> None:
        self.assertEqual(voice_intents.strip_wake_prefix("jarvis"), "jarvis")


if __name__ == "__main__":
    unittest.main()
