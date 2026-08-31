"""The cloud must not take the room down with it.

With live mode on, every wake opened a Gemini session and returned. A failed
connect said "my voice just dropped out" and went idle: nothing answered,
while the wake word, Parakeet, the fast lanes and the LAN lights sat healthy
and unused. "Lights off" died with the internet even though nothing it needs
is remote.

The fix has two parts. A mirror keeps what he said while the session was
failing to open, and a session that dies young hands that audio to the local
pipeline instead of ending the turn. The mirror still opens with "hey
jarvis", so the wake phrase comes off every transcript before routing.
"""
from __future__ import annotations

import asyncio
import unittest
from unittest import mock

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401

import ears
from homectl.voice_intents import strip_wake_prefix


class WakePrefixTests(unittest.TestCase):
    """The fast lanes fullmatch the bare command, so the name has to go."""

    def test_the_name_comes_off_the_front(self) -> None:
        self.assertEqual(strip_wake_prefix("hey jarvis turn the lights off"),
                         "turn the lights off")
        self.assertEqual(strip_wake_prefix("Jarvis, lights off"), "lights off")
        self.assertEqual(strip_wake_prefix("jarvus play music"), "play music")

    def test_the_name_alone_survives(self) -> None:
        """"Jarvis?" is a summons, not an empty sentence."""
        self.assertEqual(strip_wake_prefix("jarvis"), "jarvis")

    def test_ordinary_speech_is_untouched(self) -> None:
        self.assertEqual(strip_wake_prefix("the jar of pickles is empty"),
                         "the jar of pickles is empty")
        self.assertEqual(strip_wake_prefix("turn the lights off"),
                         "turn the lights off")


class FakeBrainForFallback:
    """Parakeet and the wake model, scripted."""

    def __init__(self, hears: str) -> None:
        self.hears = hears
        self.wake = mock.Mock()

    def ready(self) -> bool:
        return True

    async def transcribe(self, pcm) -> str:
        return self.hears


class LiveFallbackTests(unittest.TestCase):
    def _session(self) -> ears.Session:
        sess = ears.Session(ws=None)
        # The qa prefix keeps the voice fingerprint and wake-clip paths out
        # of a unit test, the same way the e2e mouth does.
        sess.device = {"id": sess.TEST_DEVICE + "-unit", "name": "unit"}
        return sess

    def test_what_he_said_reaches_ask_without_the_wake_word(self) -> None:
        sess = self._session()
        sess.live_mirror = np.ones(ears.RATE, dtype=np.int16)  # one second
        asked = {}

        def fake_post(path, payload, timeout):
            asked[path] = payload
            return {"answer": "done", "source": "fast"}

        with mock.patch.object(ears, "BRAIN",
                               FakeBrainForFallback("hey jarvis turn the "
                                                    "lights off")), \
             mock.patch.object(ears, "_post", fake_post):
            asyncio.run(sess._answer_locally())

        self.assertEqual(asked["/ask"]["text"], "turn the lights off")
        self.assertEqual(len(sess.live_mirror), 0)

    def test_an_empty_mirror_opens_the_mic_instead_of_going_quiet(self) -> None:
        """He said the name and the cloud died before he said anything else.
        The worst case must be a hot microphone, never silence."""
        sess = self._session()
        with mock.patch.object(ears, "BRAIN", FakeBrainForFallback("")), \
             mock.patch.object(ears, "_post",
                               lambda *a, **k: {"answer": ""}):
            asyncio.run(sess._answer_locally())

        self.assertEqual(sess.state, "capturing")
        self.assertTrue(sess.prompted)


if __name__ == "__main__":
    unittest.main()
