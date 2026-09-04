"""A tool payload never reaches the speaker.

2026-09-04 00:24:01, after "This thing sucks.", Jarvis said, word for word:
`response:queue{action:resume_watching,already_watched:[2,1],confirm:false,
say:Playing "React State vs Ref..." from where you left off.,what:...}My
bad, dude.` The output transcript is the TV's speech path, so a turn that
starts to read like a payload is cut where it stands, nothing more of it is
spoken, and the log names the observation. The next turn speaks as before.
"""
from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import live

# The exact words he heard, as the transcript hands them over: in pieces.
PAYLOAD_CHUNKS = [
    "response:queue{action:resume_watching,",
    "already_watched:[2,1],confirm:false,",
    'say:Playing "React State vs Ref..." from where you left off.,',
    "what:...}",
    "My bad, dude.",
]


class _Speaker:
    def __init__(self) -> None:
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True


class _Sink:
    def __init__(self) -> None:
        self.flushed = 0

    def flush(self) -> None:
        self.flushed += 1


def _session():
    s = object.__new__(live.LiveSession)
    s.route = "tv"
    s.sink = _Sink()
    s.events: list[tuple[str, str]] = []
    s.on_event = lambda kind, text: s.events.append((kind, text))
    s.fed: list[str] = []
    s._tv_feed = s.fed.append
    s._tv_sp, s._tv_last_sp, s._tv_text = _Speaker(), None, ""
    s._end_at = None
    s._heard_buf = ""
    s._asked = False
    s._last_voice = 0.0
    s._turn_row = None
    s.session_id = "test"
    s.transcript = []
    s._heard_him()  # a fresh command budget, as a real session has after his words
    s._reset_said()
    return s


def _piece(text: str) -> SimpleNamespace:
    """One output transcription, the shape the SDK hands over."""
    return SimpleNamespace(text=text)


class ASpokenPayloadIsCut(unittest.TestCase):

    def test_the_payload_he_heard_is_cut_and_logged(self) -> None:
        s = _session()
        speaker = s._tv_sp
        lines: list[str] = []
        with patch.object(live, "log", lines.append):
            for chunk in PAYLOAD_CHUNKS:
                s._on_said(_piece(chunk))
        self.assertEqual(s.fed, [], "a payload reached the speech path")
        self.assertTrue(speaker.cancelled, "what was in flight kept playing")
        self.assertEqual(s.sink.flushed, 1)
        self.assertIn(("cut", "payload"), s.events)
        self.assertNotIn("said", [k for k, _ in s.events])
        self.assertTrue(any(l.startswith("cut a payload") for l in lines), lines)

    def test_the_cut_fires_on_the_first_piece(self) -> None:
        s = _session()
        s._on_said(_piece(PAYLOAD_CHUNKS[0]))
        self.assertIn(("cut", "payload"), s.events)

    def test_the_next_turn_speaks_again(self) -> None:
        s = _session()
        for chunk in PAYLOAD_CHUNKS:
            s._on_said(_piece(chunk))
        s._reset_said()
        s._on_said(_piece("Playing it from where you left off."))
        self.assertEqual(s.fed, ["Playing it from where you left off."])

    def test_a_sentence_with_a_clock_in_it_is_spoken(self) -> None:
        s = _session()
        for chunk in ["It's 3:15 now, ", "and the bus is at 4:20.",
                      " Lights: on. Music: off."]:
            s._on_said(_piece(chunk))
        self.assertEqual(len(s.fed), 3)
        self.assertNotIn(("cut", "payload"), s.events)

    def test_a_question_is_still_a_question(self) -> None:
        s = _session()
        s._on_said(_piece("Which lamp?"))
        self.assertTrue(s._asked)


if __name__ == "__main__":
    unittest.main()
