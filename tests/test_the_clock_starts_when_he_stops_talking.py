"""The idle clock starts when the room speaker goes quiet.

2026-09-04 08:15:35, Chris: "How do wall sits help patellofemoral
tendinitis?" Jarvis answered for about fifteen seconds and ended with "How's
your knee feeling this morning, by the way?" At 08:15:54 the ear logged "15s
of quiet after a question; closing the session": the twelve seconds owed to
his answer had been counted while Jarvis was still talking, and Chris
answered a closed session. His words: "it was supposed to be a conversation".

The clock counts from whichever came last: his last word, Jarvis's last
piece of text, or the moment the TV finished speaking it. A long answer still
buys nothing beyond its own length.
"""
from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import live


def _session(text_ago: float, asked: bool):
    s = object.__new__(live.LiveSession)
    now = time.time()
    s._last_voice = now - text_ago     # when the model handed over the text
    s._last_heard = now - 60.0         # Chris asked a minute ago
    s._last_sound = now - 1e6          # a still room
    s._asked = asked
    s.transcript = [("chris", "how do wall sits help")]
    return s


def _speech_ended(ago: float):
    return patch.object(live, "_speaking_until", lambda: time.time() - ago)


class TheClockStartsWhenHeStopsTalking(unittest.TestCase):

    def test_a_question_is_owed_its_window_after_the_voice_ends(self) -> None:
        # Text landed 20 s ago, the TV finished saying it 3 s ago.
        with _speech_ended(3.0):
            done, _ = _session(text_ago=20.0, asked=True)._done_with_me()
        self.assertFalse(done, "closed while his answer was still owed")

    def test_the_window_after_a_question_still_ends(self) -> None:
        with _speech_ended(live.IDLE_ASKED_S + 1.0):
            done, why = _session(text_ago=40.0, asked=True)._done_with_me()
        self.assertTrue(done)
        self.assertIn("after a question", why)

    def test_a_plain_answer_gets_its_short_window_from_the_end(self) -> None:
        with _speech_ended(3.0):
            done, _ = _session(text_ago=20.0, asked=False)._done_with_me()
        self.assertFalse(done)
        with _speech_ended(live.IDLE_CLOSE_S + 1.0):
            done, _ = _session(text_ago=40.0, asked=False)._done_with_me()
        self.assertTrue(done)

    def test_still_talking_is_never_done(self) -> None:
        with patch.object(live, "_speaking_until", lambda: time.time() + 5.0):
            done, _ = _session(text_ago=40.0, asked=False)._done_with_me()
        self.assertFalse(done)

    def test_without_a_speaker_stamp_the_old_clock_stands(self) -> None:
        # The phone route, or a stamp that was never written: the text
        # clock is all there is, and five seconds after it he is done.
        with patch.object(live, "_speaking_until", lambda: 0.0):
            done, why = _session(text_ago=6.0, asked=False)._done_with_me()
        self.assertTrue(done)
        self.assertIn("6s of quiet", why)


if __name__ == "__main__":
    unittest.main()
