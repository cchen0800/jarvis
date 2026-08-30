"""He should hang up when Chris is done, and say so when Chris speaks.

Two complaints, one root each.

"He doesn't turn off right away. He's always still talking and continuing the
conversation." There was one idle clock and Jarvis's own audio reset it, so
every answer bought another forty five seconds from the end of itself, and a
session could not time out while he was still going.

"I say something and nothing happens for a second." The tone that says he
registered it only ever played on the television, because that is where the
sound came out. Everywhere else the answer comes back down a socket and the
gap in front of it was silence, which is indistinguishable from not having
been heard.
"""
from __future__ import annotations

import time
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401

from homectl import live


def _session(said_ago: float, heard_ago: float, asked: bool = False,
             spoken: bool = True, sound_ago: float = 1e6):
    """A session with its clocks set, and no socket anywhere near it.

    `sound_ago` defaults to never: a still room, so a test that says nothing
    about sound is testing the transcript clocks alone.
    """
    s = object.__new__(live.LiveSession)
    now = time.time()
    s._last_voice = now - said_ago     # anyone, Jarvis included
    s._last_heard = now - heard_ago    # Chris, and only Chris
    s._last_sound = now - sound_ago    # the microphone, whoever it was
    s._asked = asked
    # A conversation that has produced at least one turn. Before that the
    # window is wider, because nothing has happened for a clock to read.
    s.transcript = [("chris", "hi")] if spoken else []
    return s


class HangingUpTests(unittest.TestCase):
    """Chris's rule: five seconds after Jarvis last talked to him, with no
    sound from him, go idle."""

    def test_five_quiet_seconds_after_an_answer_ends_it(self) -> None:
        done, why = _session(said_ago=6.0, heard_ago=30.0)._done_with_me()
        self.assertTrue(done)
        self.assertIn("6s of quiet", why)

    def test_four_seconds_is_not_five(self) -> None:
        done, _ = _session(said_ago=4.0, heard_ago=30.0)._done_with_me()
        self.assertFalse(done)

    def test_a_long_answer_no_longer_buys_itself_more_time(self) -> None:
        # The bug that started this. Chris stopped talking a minute ago and
        # Jarvis has been answering ever since; the old clock read his own
        # voice and stayed open another forty five seconds from the end.
        done, _ = _session(said_ago=6.0, heard_ago=60.0)._done_with_me()
        self.assertTrue(done)

    def test_the_tail_of_an_answer_is_never_cut_off(self) -> None:
        # Still producing audio: hanging up here clips a word in half.
        done, _ = _session(said_ago=0.4, heard_ago=60.0)._done_with_me()
        self.assertFalse(done)

    def test_chris_speaking_restarts_it_even_mid_close(self) -> None:
        # He got a word in just as the window was running out. Counting only
        # from Jarvis would have hung up on him.
        done, _ = _session(said_ago=30.0, heard_ago=1.0)._done_with_me()
        self.assertFalse(done)

    def test_his_own_question_earns_a_little_longer(self) -> None:
        done, _ = _session(said_ago=8.0, heard_ago=8.0, asked=True)._done_with_me()
        self.assertFalse(done)

    def test_but_not_forever(self) -> None:
        done, why = _session(said_ago=14.0, heard_ago=14.0, asked=True)._done_with_me()
        self.assertTrue(done)
        self.assertIn("after a question", why)

    def test_a_plain_answer_ends_sooner_than_a_question(self) -> None:
        self.assertLess(live.IDLE_CLOSE_S, live.IDLE_ASKED_S)

    def test_the_window_is_the_five_seconds_chris_asked_for(self) -> None:
        self.assertEqual(live.IDLE_CLOSE_S, 5.0)

    def test_a_conversation_is_not_killed_on_the_way_in(self) -> None:
        # The wake word has fired and the model has not yet reported what it
        # heard. Five seconds here closed every session before it started:
        # opened, closed, nothing said, which reads as being ignored.
        done, _ = _session(said_ago=6.0, heard_ago=6.0, spoken=False)._done_with_me()
        self.assertFalse(done)

    def test_but_a_session_that_never_says_anything_still_ends(self) -> None:
        done, _ = _session(said_ago=25.0, heard_ago=25.0, spoken=False)._done_with_me()
        self.assertTrue(done)


class MidSentenceTests(unittest.TestCase):
    """He is talking RIGHT NOW, and the transcript has not caught up.

    The model reports a sentence when the sentence ends. Counting quiet from
    those reports means a person four seconds into a long command is
    indistinguishable from an empty room, so the five second rule hung up on
    him mid-word. Chris's rule names sound, not transcripts: five seconds
    after Jarvis last talked to him, with no sound from him.
    """

    def test_a_long_command_is_not_cut_off_halfway(self) -> None:
        # Eight seconds since the model last reported anything, because he is
        # still in the middle of the sentence it will report.
        done, _ = _session(said_ago=8.0, heard_ago=8.0, sound_ago=0.2)._done_with_me()
        self.assertFalse(done)

    def test_silence_still_ends_it(self) -> None:
        done, why = _session(said_ago=8.0, heard_ago=8.0, sound_ago=8.0)._done_with_me()
        self.assertTrue(done)
        self.assertIn("8s of quiet", why)

    def test_a_room_left_making_noise_does_not_hold_the_line(self) -> None:
        # A television talking to itself is sound forever. It may not keep a
        # metered session open, so sound stops counting once the model has
        # reported nothing for a long time.
        done, _ = _session(said_ago=90.0, heard_ago=90.0,
                           sound_ago=0.1)._done_with_me()
        self.assertTrue(done)

    def test_sound_counts_while_the_conversation_is_alive(self) -> None:
        self.assertGreater(live.SOUND_HOLDS_S, live.IDLE_ASKED_S)


class VoiceFloorTests(unittest.TestCase):
    """What counts as a sound in the first place."""

    def _pcm(self, amplitude: int, samples: int = 512) -> bytes:
        import array
        return array.array("h", [amplitude, -amplitude] * (samples // 2)).tobytes()

    def test_a_spoken_word_registers(self) -> None:
        self.assertTrue(live._has_voice(self._pcm(3000)))

    def test_a_still_room_does_not(self) -> None:
        self.assertFalse(live._has_voice(self._pcm(20)))

    def test_nothing_at_all_does_not(self) -> None:
        self.assertFalse(live._has_voice(b""))

    def test_an_odd_number_of_bytes_is_survivable(self) -> None:
        # Frames arrive off a socket and a short read is not a crash.
        self.assertFalse(live._has_voice(b"\x01"))


class TheQuestionGraceTests(unittest.TestCase):
    """Jarvis asked "what's up?" and hung up five seconds later.

    `_asked` was set when he asked and cleared the instant he stopped
    talking, which is before any idle check ever runs. The longer window
    existed and could never be reached: 47 sessions in one evening closed on
    the five second clock and exactly one of them was granted the grace.
    """

    def _session(self):
        s = object.__new__(live.LiveSession)
        now = time.time()
        s._last_voice = now
        s._last_heard = now
        s._last_sound = now
        s._asked = True
        s._engaged_until = now
        s._engaged_tail = 0.0
        s.transcript = [("jarvis", "what's up?")]
        return s

    def test_finishing_the_question_does_not_cancel_it(self) -> None:
        s = self._session()
        s._end_of_turn()
        self.assertTrue(s._asked, "he is still owed an answer")

    def test_so_the_longer_window_is_actually_reachable(self) -> None:
        s = self._session()
        s._end_of_turn()
        s._last_voice = s._last_heard = s._last_sound = time.time() - 8.0
        done, _ = s._done_with_me()
        self.assertFalse(done, "eight seconds is inside the question grace")

    def test_answering_him_closes_the_question(self) -> None:
        # The clear belongs here, on Chris's next words, not on Jarvis
        # finishing his own sentence.
        with open(live.__file__) as f:
            body = f.read()
        self.assertIn("# He answered. A question is owed a reply, and this is"
                      " it.\n                    self._asked = False", body)


class RegisteringTests(unittest.TestCase):

    def _body(self) -> str:
        with open(live.__file__) as f:
            return f.read()

    def test_neither_tone_is_the_televisions_alone(self) -> None:
        # The whole bug in one line: both of these read `route == "tv" and`.
        self.assertNotIn('if self.route == "tv" and EARCON', self._body(),
                         "an earcon must fire wherever the answer comes out")

    def test_the_room_and_the_hand_get_different_deliveries(self) -> None:
        # The television plays it locally; anywhere else it is a word on the
        # socket, because streaming PCM ahead of the answer would race the
        # answer's own audio down the same queue.
        body = self._body()
        self.assertIn('self.on_event("earcon", "heard")', body)
        self.assertIn('self.on_event("earcon", "working")', body,
                      "a slow tool is the silence that matters most")
