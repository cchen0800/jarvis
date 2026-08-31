"""The floor expired on a clock Chris could not see.

He says the name, Jarvis says "yeah, go ahead", and Chris starts his sentence
a beat later. In a room the appliance thinks is crowded that beat is all he
gets: the window is two and a half seconds, it runs out while he is speaking,
and the room stops feeding the model halfway through the word.

What made it unrecoverable is the shape of the gate. Once the floor is shut
the audio is dropped, so nothing he says can move the clock again. The only
thing that reopens it is his name, which he had just said. From the bedroom
this is indistinguishable from being ignored, and it is what he reported:
"I keep saying hey jarvis and he doesn't hear me."

So sound over the room's own floor pushes the window along. Bounded twice: it
never reopens a floor that has already gone, and it never holds one more than
ten seconds past where it was going to end.
"""
from __future__ import annotations

import time
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import live


class _Floor(live.LiveSession):
    """A session with none of the network in it. Only the clock is under test."""

    def __init__(self) -> None:
        self._engaged_until = 0.0
        self._engaged_tail = 0.0
        self._floor_ends = 0.0
        self._last_sound = 0.0
        self._mic_open = True
        self._mic_started = True
        self._held: list[bytes] = []
        self._held_bytes = 0
        self._fed_bytes = 0
        self.pushed: list[bytes] = []

    def _push(self, pcm: bytes) -> None:
        self.pushed.append(pcm)


LOUD = (b"\x00\x40" * 800)      # 50 ms of something well over any floor
HUSH = (b"\x00\x00" * 800)


class HoldingTheFloorTests(unittest.TestCase):

    def setUp(self) -> None:
        self.s = _Floor()
        self._was_mode = live.address_mode
        live.address_mode = lambda: "smart"
        now = time.time()
        # The shape after Jarvis answers in a room he thinks is crowded: two
        # and a half seconds, which is less than one sentence.
        self.s._engaged_until = now + live.STRICT_TAIL_S
        self.s._floor_ends = self.s._engaged_until

    def tearDown(self) -> None:
        live.address_mode = self._was_mode

    def test_talking_keeps_the_floor_open(self) -> None:
        was = self.s._engaged_until
        self.s.feed(LOUD, speech=True)
        self.assertGreater(self.s._engaged_until, was)

    def test_a_short_window_becomes_long_enough_for_a_sentence(self) -> None:
        # Two and a half seconds is not a sentence. Three more is.
        self.assertGreaterEqual(
            self.s._engaged_until + live.TALKING_HOLDS_S - time.time(),
            live.TALKING_HOLDS_S)
        self.s.feed(LOUD, speech=True)
        self.assertGreater(self.s._engaged_until - time.time(), 2.9)

    def test_silence_does_not_buy_anything(self) -> None:
        was = self.s._engaged_until
        self.s.feed(HUSH, speech=False)
        self.assertEqual(self.s._engaged_until, was)

    def test_it_never_reopens_a_floor_that_has_gone(self) -> None:
        # This is the addressing gate, untouched. A room that starts talking
        # after the window has expired still has to say the name.
        self.s._engaged_until = time.time() - 0.1
        self.s.feed(LOUD, speech=True)
        self.assertLess(self.s._engaged_until, time.time())
        self.assertFalse(self.s.engaged())

    def test_it_stops_after_ten_seconds_of_being_talked_over(self) -> None:
        # The point is to finish a sentence, not to hold the floor for as long
        # as there is noise in the room.
        now = time.time()
        self.s._floor_ends = now - live.TALKING_MAX_S - 0.1
        self.s._engaged_until = now + 0.5
        self.s.feed(LOUD, speech=True)
        self.assertAlmostEqual(self.s._engaged_until, now + 0.5, places=2)

    def test_a_long_sentence_is_carried_the_whole_way(self) -> None:
        # Frame by frame, the way it actually arrives: fifty 50 ms frames is
        # two and a half seconds of speech starting inside a 2.5 s window.
        for _ in range(50):
            self.s.feed(LOUD, speech=True)
            self.assertTrue(self.s.engaged())

    def test_always_mode_is_left_alone(self) -> None:
        live.address_mode = lambda: "always"
        was = self.s._engaged_until
        self.s.feed(LOUD, speech=True)
        self.assertEqual(self.s._engaged_until, was)


class WhereTheWindowWasGoingToEndTests(unittest.TestCase):
    """The ceiling is measured from the window's own end, so every fresh turn
    gets its own ten seconds instead of inheriting a spent one."""

    def setUp(self) -> None:
        self.s = _Floor()
        self._was_mode, self._was_speak = live.address_mode, live._speaking_until
        live.address_mode = lambda: "smart"
        live._speaking_until = lambda: 0.0

    def tearDown(self) -> None:
        live.address_mode, live._speaking_until = self._was_mode, self._was_speak

    def test_the_end_of_a_turn_resets_it(self) -> None:
        self.s._asked = False
        self.s._floor_ends = time.time() - 100
        self.s.reply_window = lambda: 12.0
        self.s._end_of_turn()
        self.assertGreater(self.s._floor_ends, time.time())

    def test_hearing_him_mid_sentence_resets_it(self) -> None:
        self.s._floor_ends = 0.0
        self.s.engage(live.HOLD_WHILE_HEARD_S, "mid-sentence")
        self.assertGreater(self.s._floor_ends, time.time())

    def test_his_name_resets_it(self) -> None:
        self.s._floor_ends = 0.0
        self.s.on_event = lambda *a: None
        self.s._last_voice = 0.0
        self.s.reopen("name")
        self.assertGreater(self.s._floor_ends, time.time())

    def test_a_fresh_session_starts_with_one(self) -> None:
        # Not zero. A session whose ceiling is unset would refuse to hold the
        # very first sentence, which is the one that opened it.
        with open(live.__file__) as f:
            body = f.read()
        self.assertIn("self._floor_ends = self._engaged_until", body)


if __name__ == "__main__":
    unittest.main()
