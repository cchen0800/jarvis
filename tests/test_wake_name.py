"""The transcript second opinion, tested against the day it was built from.

Every line here is a real near miss logged in Chris's bedroom on 2026-08-27,
with the wake model's score and what Parakeet wrote. Parakeet almost never
spells "jarvis", so the old literal check caught none of the real ones.
"""
from __future__ import annotations

import unittest

from tests import support  # noqa: F401
from homectl.voice_intents import heard_the_name

# (transcript, Chris really said the name)
REAL = [
    ("the drivers play.", True),
    ("hey drivers.", True),
    ("adjera slides.", True),
    ("adjera slides on.", True),
    ("charm is", True),
    ("the driver's can you", True),
    ("trevor burrus, go home.", True),
    ("harvest.", True),
]
# He is discussing the wake word, not using it. Waking bills a live session
# and seizes the TV mid-sentence, so these must stay quiet.
QUOTED = [
    "when i say jarby scope.",
    "what if i say charges?",
    "like right now, i just said charb is",
]
# Ordinary speech the wake model already flagged as a near miss.
ORDINARY = [
    "dark.", "sure.", "yeah, it's just.", "any given item is going to",
    "let's see what", "i'll maybe i'll get some drills.",
    "well now uh smart.", "you know the", "i'm email recorder.",
    "you sure?", "hmm.", "can we try it?", "yeah, just",
    "can we make sure if we introduce this?",
]


class WakeNameContractTests(unittest.TestCase):
    def test_catches_the_real_mishearings(self) -> None:
        for text, _ in REAL:
            with self.subTest(text=text):
                self.assertTrue(heard_the_name(text),
                                f"missed a real summons: {text!r}")

    def test_never_wakes_on_ordinary_speech(self) -> None:
        for text in ORDINARY:
            with self.subTest(text=text):
                self.assertFalse(heard_the_name(text),
                                 f"false wake on ordinary speech: {text!r}")

    def test_declines_when_he_is_only_quoting_the_name(self) -> None:
        for text in QUOTED:
            with self.subTest(text=text):
                self.assertFalse(heard_the_name(text),
                                 f"woke while he was quoting it: {text!r}")

    def test_a_clean_jarvis_always_wins_even_when_quoted(self) -> None:
        """The quotative veto only applies to mangled matches. If STT spelled
        the name correctly, that is him saying his own wake word."""
        self.assertTrue(heard_the_name("what if i say jarvis"))

    def test_the_old_literal_check_would_have_caught_none_of_them(self) -> None:
        """Pins why this exists: a substring check on the real spellings scored
        zero against a full day of actual misses."""
        literal = ("jarvis", "jarvus", "jervis", "javis")
        caught = [t for t, _ in REAL if any(w in t.lower() for w in literal)]
        self.assertEqual(caught, [])

    def test_a_mangled_name_buried_in_conversation_stays_quiet(self) -> None:
        for text in ("the drivers are installed",
                     "the driver said he was late",
                     "we should harvest the data before friday"):
            with self.subTest(text=text):
                self.assertFalse(heard_the_name(text))

    def test_empty_and_junk_are_safe(self) -> None:
        for text in ("", "   ", "...", "\n"):
            self.assertFalse(heard_the_name(text))


if __name__ == "__main__":
    unittest.main()
