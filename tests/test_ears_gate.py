"""The room's audio must not reach the cloud model unless Jarvis is addressed.

This is the contract behind the whole complaint. Everything else is policy:
which mode, how long a window, whose voice. This file is about the wire. When
the gate is shut, `LiveSession.feed` is never called, so there is physically
nothing for Gemini to answer and no audio token is billed for listening to two
people talk to each other.

Deliberately at the ears' own level, feeding real 80 ms frames through
`on_chunk`, because the bug lived in that function and not in the policy.
"""
from __future__ import annotations

import asyncio
import time
import unittest

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import speech, standby, voices

import ears


class _Wake:
    """The wake model, scripted. predict() returns whatever is queued next."""

    def __init__(self, scores=()) -> None:
        self.scores = list(scores)
        self.resets = 0

    def predict(self, chunk):
        return {"hey_jarvis": self.scores.pop(0) if self.scores else 0.0}

    def reset(self):
        self.resets += 1


class _Live:
    """A LiveSession stand-in that records what it was actually fed."""

    def __init__(self, engaged: bool) -> None:
        self._engaged = engaged
        self.fed = 0
        self.voiced = []          # the speech verdict on each fed frame
        self.reopened = []
        self.interrupts = 0
        self.closed = False

    def engaged(self):
        return self._engaged

    def feed(self, pcm, speech=None):
        self.fed += len(pcm)
        self.voiced.append(speech)

    def reopen(self, why=""):
        self.reopened.append(why)
        self._engaged = True

    def interrupt(self):
        self.interrupts += 1

    def close(self):
        self.closed = True


SPEECH = (np.sin(np.arange(ears.CHUNK) * 0.31) * 6000).astype(np.int16)
HUSH = np.zeros(ears.CHUNK, dtype=np.int16)


# The speaking gate is a real file the whole house reads, and these tests now
# reach code that writes it: cutting Jarvis off mid-sentence calls
# speech.stop_playback, which stamps the flag 0.2 s ahead so the buffer can
# drain. Left behind, that stamp told the NEXT test module's session that
# Jarvis was still talking, and six hang-up tests failed with no connection to
# anything they were testing.
#
# Same pattern the rest of this file already uses for power.json and the wake
# clips: send the write somewhere disposable, put the real one back after.
def setUpModule() -> None:
    global _REAL_FLAG
    _REAL_FLAG = speech.SPEAK_FLAG
    speech.SPEAK_FLAG = speech.SPEAK_FLAG.with_name("speaking_until.gate-test")


def tearDownModule() -> None:
    speech.SPEAK_FLAG.unlink(missing_ok=True)
    speech.SPEAK_FLAG = _REAL_FLAG


class GateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.wake_before = ears.BRAIN.wake
        self.speak_before = ears.speaking_until
        self.power_file = standby.FILE
        standby.FILE = standby.FILE.with_name("power.gate-test.json")
        standby.FILE.unlink(missing_ok=True)
        standby._mtime, standby._cache = -1.0, None
        ears.speaking_until = lambda: 0.0
        # A wake writes its clip to disk. Send it somewhere disposable: a test
        # run must not seed the training set the real verifier is built from.
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.test")
        self.sess = ears.Session(ws=None)
        self.sess.role = "ears"
        ears._SESSIONS.append(self.sess)

    def tearDown(self) -> None:
        ears.BRAIN.wake = self.wake_before
        ears.speaking_until = self.speak_before
        standby.FILE.unlink(missing_ok=True)
        standby.FILE = self.power_file
        standby._mtime, standby._cache = -1.0, None
        import shutil
        shutil.rmtree(voices.CLIP_DIR, ignore_errors=True)
        voices.CLIP_DIR = self.clip_dir
        if self.sess in ears._SESSIONS:
            ears._SESSIONS.remove(self.sess)

    async def test_an_engaged_session_gets_every_frame(self) -> None:
        ears.BRAIN.wake = _Wake()
        self.sess.live = _Live(engaged=True)
        for _ in range(5):
            await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.fed, 5 * ears.CHUNK * 2)

    async def test_a_talking_frame_is_marked_as_one(self) -> None:
        """The session closes on silence and cannot measure it alone.

        Only the ears track the room's noise floor, so only the ears can say
        whether a frame has a person in it. Without this the session counted
        quiet from the model's transcripts, which land when a sentence ENDS,
        and hung up on Chris four seconds into a long command.
        """
        ears.BRAIN.wake = _Wake()
        self.sess.live = _Live(engaged=True)
        await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.voiced, [True])

    async def test_a_still_room_is_marked_as_one(self) -> None:
        ears.BRAIN.wake = _Wake()
        self.sess.live = _Live(engaged=True)
        await self.sess.on_chunk(np.zeros(ears.CHUNK, dtype=np.int16))
        self.assertEqual(self.sess.live.voiced, [False])

    async def test_a_shut_gate_sends_the_room_nothing_at_all(self) -> None:
        """Chris and someone else talking, with a session still open. Not one
        byte leaves the Mini, so there is nothing to butt in on."""
        ears.BRAIN.wake = _Wake()
        self.sess.live = _Live(engaged=False)
        for _ in range(40):
            await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.fed, 0)
        self.assertEqual(self.sess.live.reopened, [])

    async def test_the_name_reopens_the_gate_and_hands_over_the_pre_roll(self) -> None:
        """The name is already spoken and gone by the time the model scores
        it, so the pre-roll goes with the re-open. Without that a one-breath
        "Jarvis, lights off" arrives at the model as "lights off" at best and
        as nothing at all at worst."""
        ears.BRAIN.wake = _Wake([0.0] * 6 + [0.99])
        self.sess.live = _Live(engaged=False)
        for _ in range(7):
            await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.reopened, ["his name"])
        self.assertGreater(self.sess.live.fed, 0)
        self.assertEqual(len(self.sess.pre_roll), 0)

    async def test_the_name_over_his_own_voice_cuts_him_off(self) -> None:
        ears.speaking_until = lambda: 9e9
        ears.BRAIN.wake = _Wake([0.99])
        self.sess.live = _Live(engaged=True)
        # A ROOM session: his voice is coming out of the room speaker, so the
        # microphone would hear only him. The flag says so rather than a module
        # global saying it for every session at once.
        self.sess.live_to_room = True
        await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.interrupts, 1)
        self.assertEqual(self.sess.live.fed, 0)

    async def test_a_laptop_keeps_talking_while_the_room_speaker_does(self) -> None:
        """The room's speaking flag is about the room, not about a laptop.

        Half-duplex is right when his voice and the microphone share the air.
        When Chris asks from the kitchen and the bedroom speaker is mid
        sentence about something else, gagging the kitchen microphone would be
        answering a question nobody asked with silence.
        """
        ears.speaking_until = lambda: 9e9        # the room speaker is going
        ears.BRAIN.wake = _Wake([0.99])
        self.sess.live = _Live(engaged=True)
        self.sess.live_to_room = False           # this session is not the room
        await self.sess.on_chunk(SPEECH)
        self.assertEqual(self.sess.live.interrupts, 0)
        self.assertGreater(self.sess.live.fed, 0, "the laptop went deaf")

    async def test_the_switch_being_off_closes_a_session_in_flight(self) -> None:
        ears.BRAIN.wake = _Wake([0.99] * 10)
        self.sess.live = _Live(engaged=True)
        standby.set_power(False, by="test")
        for _ in range(3):
            await self.sess.on_chunk(SPEECH)
        self.assertTrue(self.sess.live.closed)
        self.assertEqual(self.sess.live.fed, 0)

    async def test_the_switch_being_off_ignores_the_wake_word(self) -> None:
        """Off is not "he politely declines". The model is never scored."""
        wake = _Wake([0.99] * 20)
        ears.BRAIN.wake = wake
        standby.set_power(False, by="test")
        for _ in range(10):
            await self.sess.on_chunk(SPEECH)
        self.assertEqual(len(wake.scores), 20, "the wake model was consulted")
        self.assertEqual(self.sess.state, "idle")

    async def test_a_dismissal_blocks_the_generous_transcript_wake(self) -> None:
        """After "exit", a near miss that the transcript would normally
        rescue is dropped. The sentence right after a dismissal is the
        conversation Chris turned back to, and that is what used to re-wake
        him inside a second."""
        wake = _Wake([ears.NEAR_MISS + 0.01] * 4)
        ears.BRAIN.wake = wake
        self.sess.sleep_until = ears.time.time() + 5
        calls = []
        real, ears.BRAIN.transcribe = ears.BRAIN.transcribe, None

        async def never(_pcm):
            calls.append(_pcm)
            return "jarvis"
        ears.BRAIN.transcribe = never
        try:
            for _ in range(4):
                await self.sess.on_chunk(SPEECH)
        finally:
            ears.BRAIN.transcribe = real
        self.assertEqual(calls, [], "the transcriber was asked anyway")
        self.assertEqual(self.sess.state, "idle")

    async def test_a_clean_wake_still_gets_through_a_dismissal(self) -> None:
        """"Exit" must not lock him out. Saying the name properly wins."""
        ears.BRAIN.wake = _Wake([0.99])
        self.sess.sleep_until = ears.time.time() + 5
        cascade, ears.live_enabled = ears.live_enabled, lambda: False
        try:
            await self.sess.on_chunk(SPEECH)
        finally:
            ears.live_enabled = cascade
        self.assertEqual(self.sess.state, "capturing")
        self.assertEqual(self.sess.sleep_until, 0.0)


class OverhearTests(unittest.IsolatedAsyncioTestCase):
    """Knowing how many people are in the room is free and stays on the Mini."""

    def setUp(self) -> None:
        self.speak_before = ears.speaking_until
        ears.speaking_until = lambda: 0.0        # he is not talking

    def tearDown(self) -> None:
        ears.speaking_until = self.speak_before

    async def test_jarvis_never_fingerprints_his_own_voice(self) -> None:
        """On the phone voice route his audio comes back through this
        microphone. One enrolment of it puts a permanent second person in the
        room, and the crowded rule then gags him for good."""
        ears.speaking_until = lambda: ears.time.time() + 30
        sess = ears.Session(ws=None)
        sess.noise = 0.001
        seen = []
        sess._overheard = staticmethod(
            lambda pcm, playing=False: seen.append(len(pcm)))
        for _ in range(40):
            sess.overhear(SPEECH, 0.2)
        for _ in range(10):
            sess.overhear(HUSH, 0.0)
        self.assertEqual(seen, [])

    async def test_a_finished_room_utterance_is_handed_to_the_fingerprint(self) -> None:
        sess = ears.Session(ws=None)
        sess.noise = 0.001
        seen = []
        sess._overheard = staticmethod(
            lambda pcm, playing=False: seen.append(len(pcm)))
        loop = asyncio.get_running_loop()
        real = loop.run_in_executor

        def inline(_ex, fn, *a):
            done = loop.create_future()
            done.set_result(fn(*a))
            return done
        loop.run_in_executor = inline
        try:
            for _ in range(30):                    # ~2.4 s of speech
                sess.overhear(SPEECH, 0.2)
            for _ in range(10):                    # then it goes quiet
                sess.overhear(HUSH, 0.0)
        finally:
            loop.run_in_executor = real
        self.assertEqual(len(seen), 1)
        self.assertGreater(seen[0], ears.ROOM_UTTER_MIN_S * ears.RATE)

    async def test_a_cough_is_too_short_to_say_anything_about_anybody(self) -> None:
        sess = ears.Session(ws=None)
        sess.noise = 0.001
        seen = []
        sess._overheard = staticmethod(
            lambda pcm, playing=False: seen.append(len(pcm)))
        for _ in range(3):
            sess.overhear(SPEECH, 0.2)
        for _ in range(10):
            sess.overhear(HUSH, 0.0)
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()


class OrphanedSessionTests(unittest.IsolatedAsyncioTestCase):
    """A conversation belongs to the socket that opened it.

    Found by tools/e2e.py on its first full run. A client disconnected
    mid-conversation and its live session stayed open for another half minute
    holding the live lock, so every wake word in that window was answered with
    "a conversation is already open; ignoring this wake" and nothing else.
    From the room that is Burse going deaf for no stated reason.
    """

    def test_the_live_lock_is_released_when_the_client_goes(self) -> None:
        sess = ears.Session(ws=None)
        self.assertTrue(ears.claim_live(sess), "nothing else should hold it")
        # What the disconnect path does, in the order it does it.
        sess.live = _Live(engaged=True)
        sess.live.close()
        sess.live = None
        ears.release_live(sess)

        other = ears.Session(ws=None)
        self.assertTrue(ears.claim_live(other),
                        "the next wake word must be able to open a session")
        ears.release_live(other)

    def test_the_lock_is_not_released_by_a_stranger(self) -> None:
        """Only the owner hands it back, or one client's disconnect would free
        a conversation somebody else is still having."""
        owner, stranger = ears.Session(ws=None), ears.Session(ws=None)
        self.assertTrue(ears.claim_live(owner))
        ears.release_live(stranger)
        self.assertFalse(ears.claim_live(stranger), "still the owner's")
        ears.release_live(owner)


class ADeadMicrophoneSaysSoTests(unittest.IsolatedAsyncioTestCase):
    """Digital silence is not a quiet room, and the log could not tell them
    apart.

    A room reports itself only when it is LOUD, so an input delivering
    nothing but zeros produced no line at all, which reads exactly like a
    house asleep. It has cost hours twice: once when voice processing zeroed
    the input, and once when Chris shut the laptop lid, because an Apple
    Silicon Mac disconnects its built-in microphone in clamshell and hands
    every app perfect zeros. Both times the visible evidence was "he doesn't
    hear me" and an empty log.
    """

    def setUp(self) -> None:
        self.said: list[str] = []
        self.real_log = ears.log
        ears.log = lambda m: self.said.append(m)
        self.sess = ears.Session(None)
        self.sess.state = "idle"
        ears.BRAIN.wake = _Wake()

    def tearDown(self) -> None:
        ears.log = self.real_log
        if self.sess in ears._SESSIONS:
            ears._SESSIONS.remove(self.sess)

    async def _zeros(self, ago: float) -> None:
        self.sess.last_room = time.time() - ago
        await self.sess.on_chunk(np.zeros(ears.CHUNK, dtype=np.int16))

    async def test_a_few_silent_seconds_is_not_worth_saying(self) -> None:
        await self._zeros(ears.ROOM_LOG_S + 1)
        self.assertFalse([m for m in self.said if "pure silence" in m])

    async def test_but_a_dead_input_is_named(self) -> None:
        await self._zeros(ears.ROOM_LOG_S + 1)          # starts the clock
        self.sess.dead_since = time.time() - ears.DEAD_MIC_S - 1
        await self._zeros(ears.ROOM_LOG_S + 1)
        said = " ".join(self.said)
        self.assertIn("pure silence", said)
        self.assertIn("lid", said, "name the cause that has actually bitten")

    async def test_it_is_said_once_and_not_every_ten_seconds(self) -> None:
        await self._zeros(ears.ROOM_LOG_S + 1)
        self.sess.dead_since = time.time() - ears.DEAD_MIC_S - 1
        for _ in range(3):
            await self._zeros(ears.ROOM_LOG_S + 1)
        self.assertEqual(len([m for m in self.said if "pure silence" in m]), 1)

    async def test_and_it_says_when_the_microphone_comes_back(self) -> None:
        await self._zeros(ears.ROOM_LOG_S + 1)
        self.sess.dead_since = time.time() - ears.DEAD_MIC_S - 1
        await self._zeros(ears.ROOM_LOG_S + 1)
        self.sess.last_room = time.time() - ears.ROOM_LOG_S - 1
        await self.sess.on_chunk(SPEECH)
        self.assertIn("the microphone is back", " ".join(self.said))


class TheWakeWordReachesTheModelTests(unittest.IsolatedAsyncioTestCase):
    """"Said hey jarvis but nothing happened."

    The wake word is spoken and gone by the time the model scores it, and a
    fresh session started empty, so "hey jarvis" and nothing else arrived at
    the model as pure silence: nought turns, no answer, a dead room. It only
    ever seemed to work when Chris happened to still be talking as the socket
    came up, which is why it looked intermittent rather than broken.
    """

    def test_a_new_session_is_handed_what_he_already_said(self) -> None:
        # `handoff`, not `recent`: the window is snapshotted on the frame that
        # fired, because `recent` kept sliding while the session opened and
        # was handed over holding the room AFTER the command. See
        # tests/test_the_words_that_woke_him_reach_the_session.py.
        with open(ears.__file__) as f:
            body = f.read()
        self.assertIn("session.feed(handoff.tobytes(), speech=True)", body)
        self.assertIn("self.handoff = self.recent.copy()", body)

    def test_and_it_is_the_window_long_enough_to_hold_the_name(self) -> None:
        # "hey jarvis" runs about 0.8 s. The pre-roll is 0.4 and cannot hold
        # it; `recent` is the window the second opinion already transcribes.
        self.assertGreater(ears.RECENT_S, 0.8)
        self.assertLess(ears.PRE_ROLL_S, 0.8)
