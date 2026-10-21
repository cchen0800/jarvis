"""A wake needs a word AND a throat.

`homectl/vad.py` holds the reasoning; this pins the policy in `ears.py`,
which is where it can go wrong in the direction that costs a day. The whole
risk of adding a gate to an ear is that it refuses Chris, so most of these
tests are about what the gate may NOT do:

- it may not refuse a confident wake,
- it may not touch the snaps,
- it may not delete a wake, only demote it, so the transcript still decides,
- and it may not exist at all without the ear working exactly as before.

The policy tests script the gate rather than the audio, because the question
here is what `on_chunk` does with a verdict, not whether Silero is any good.
The model tests at the bottom ask the real model about real sound, and skip
themselves when the 2 MB file has not been fetched onto this machine.
"""
from __future__ import annotations

import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import snaps, speech, standby, vad, voices

import ears

RATE = 16000
# Word-shaped enough to fire the model, nowhere near vad.TRUST, which is the
# only band where the gate has anything to say.
UNSURE = 0.6
FRAME = (np.sin(np.arange(ears.CHUNK) * 0.31) * 6000).astype(np.int16)


class _Wake:
    def __init__(self, scores=()) -> None:
        self.scores = list(scores)
        self.resets = 0

    def predict(self, chunk):
        return {"hey_jarvis": self.scores.pop(0) if self.scores else 0.0}

    def reset(self):
        self.resets += 1


class _Verdict:
    """The gate, scripted. Says the same thing about every frame."""

    def __init__(self, voice: bool) -> None:
        self.voice = voice
        self.fed = 0

    def feed(self, chunk):
        self.fed += 1
        return 1.0 if self.voice else 0.0

    def voice_now(self):
        return self.voice

    def voiced_recently(self, window_s=vad.RECENT_S):
        return self.voice

    def silence_age(self):
        return -1.0 if self.voice else 9.0


def room(seconds=3.0, level=0.003, seed=7):
    rng = np.random.default_rng(seed)
    return (rng.normal(0, level, int(RATE * seconds)) * 32768).astype(np.int16)


def burst(pcm, at_ms, hz=3000, level=0.6, decay_s=0.006, length_ms=40):
    out = pcm.astype(np.float32)
    start = int(RATE * at_ms / 1000)
    n = min(int(RATE * length_ms / 1000), out.size - start)
    t = np.arange(n) / RATE
    tone = np.sign(np.sin(2 * np.pi * hz * t)) * np.exp(-t / decay_s)
    out[start:start + n] += tone * level * 32768
    return np.clip(out, -32768, 32767).astype(np.int16)


def setUpModule() -> None:
    global _REAL_FLAG
    _REAL_FLAG = speech.SPEAK_FLAG
    speech.SPEAK_FLAG = speech.SPEAK_FLAG.with_name("speaking_until.vad-test")


def tearDownModule() -> None:
    speech.SPEAK_FLAG.unlink(missing_ok=True)
    speech.SPEAK_FLAG = _REAL_FLAG


class PolicyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.wake_before = ears.BRAIN.wake
        self.speak_before = ears.speaking_until
        self.ready_before = ears.BRAIN.ready
        self.live_before = ears.live_enabled
        self.power_file = standby.FILE
        standby.FILE = standby.FILE.with_name("power.vad-test.json")
        standby.FILE.unlink(missing_ok=True)
        standby._mtime, standby._cache = -1.0, None
        ears.speaking_until = lambda: 0.0
        ears.live_enabled = lambda: False
        ears.BRAIN.ready = lambda: False        # no transcriber unless asked
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.vad-test")
        self.sess = ears.Session(ws=None)
        self.sess.role = "ears"
        ears._SESSIONS.append(self.sess)

    def tearDown(self) -> None:
        ears.BRAIN.wake = self.wake_before
        ears.BRAIN.ready = self.ready_before
        ears.speaking_until = self.speak_before
        ears.live_enabled = self.live_before
        standby.FILE.unlink(missing_ok=True)
        standby.FILE = self.power_file
        standby._mtime, standby._cache = -1.0, None
        import shutil
        shutil.rmtree(voices.CLIP_DIR, ignore_errors=True)
        voices.CLIP_DIR = self.clip_dir
        if self.sess in ears._SESSIONS:
            ears._SESSIONS.remove(self.sess)

    async def _feed(self, pcm, voice: bool, scores=()):
        self.sess.vad = _Verdict(voice)
        ears.BRAIN.wake = _Wake(scores)
        for s in range(0, pcm.size, ears.CHUNK):
            await self.sess.on_chunk(pcm[s:s + ears.CHUNK])

    async def test_a_voice_behind_the_word_wakes_him(self) -> None:
        await self._feed(room(0.5), voice=True, scores=[UNSURE] * 8)
        self.assertEqual(ears.BRAIN.wake.resets, 1, "he did not wake")

    async def test_a_word_shaped_sound_with_no_voice_does_not(self) -> None:
        """The empty session. Six of thirty-eight wakes on 2026-09-02 fired
        at room-noise level, opened a conversation, muted the room for
        thirty seconds and came back with nought turns."""
        await self._feed(room(0.5), voice=False, scores=[UNSURE] * 8)
        self.assertEqual(ears.BRAIN.wake.resets, 0, "a click woke him")
        self.assertEqual(self.sess.state, "idle")

    async def test_a_refused_wake_still_gets_the_transcript(self) -> None:
        """Demoted, not deleted, and this is the floor under the whole gate.

        If the model is wrong about the throat, Parakeet hears the word and
        he wakes anyway, 0.06 s later. That is the difference between a gate
        that costs a moment and a gate that costs him his name.
        """
        heard = []

        async def transcribe(pcm):
            heard.append(len(pcm))
            return "hey jarvis"

        real = ears.BRAIN.transcribe
        ears.BRAIN.transcribe = transcribe
        ears.BRAIN.ready = lambda: True
        try:
            await self._feed(room(0.5), voice=False, scores=[UNSURE] * 8)
        finally:
            ears.BRAIN.transcribe = real
        self.assertTrue(heard, "the refused wake was never transcribed")
        self.assertEqual(ears.BRAIN.wake.resets, 1,
                         "the transcript did not rescue him")

    async def test_a_confident_wake_is_never_refused(self) -> None:
        """vad.TRUST. The false wakes worth stopping score 0.52 to 0.74, so
        a ceiling above them costs nothing and means no misreading of this
        model can ever take his name away."""
        await self._feed(room(0.5), voice=False, scores=[0.99] * 8)
        self.assertEqual(ears.BRAIN.wake.resets, 1, "a clear wake was gated")

    async def test_the_snaps_are_not_gated(self) -> None:
        """Two snaps are his name by Chris's ask, and a snap is exactly a
        sound with no voice in it. Gating them would delete the feature."""
        pcm = burst(burst(room(), 800), 1300)
        await self._feed(pcm, voice=False)
        self.assertEqual(ears.BRAIN.wake.resets, 1, "the snap wake is gone")

    async def test_the_room_line_still_reports_the_real_score(self) -> None:
        """The gate runs after the evidence is recorded. "He cannot hear me"
        and "the room is making word-shaped noise" have to stay tellable
        apart in the log, and demoting the number before it is read would
        make every refusal look like a quiet room."""
        await self._feed(room(0.5), voice=False, scores=[UNSURE] * 8)
        self.assertAlmostEqual(self.sess.best_score, UNSURE, places=3)

    async def _room_utterance(self, voice: bool) -> list:
        """Loud enough to collect, long enough to flush. Returns the
        utterances that reached the fingerprint."""
        seen: list = []
        self.sess._overheard = lambda pcm, playing=False: seen.append(pcm)
        self.sess.vad = _Verdict(voice)
        ears.BRAIN.wake = _Wake()
        for _ in range(12):                       # ~1 s of sound
            await self.sess.on_chunk(FRAME)
        for _ in range(8):                        # ~0.6 s of quiet, to flush
            await self.sess.on_chunk(np.zeros(ears.CHUNK, dtype=np.int16))
        import asyncio
        await asyncio.sleep(0.05)                 # it runs in an executor
        return seen

    async def test_a_voice_in_the_room_is_still_fingerprinted(self) -> None:
        seen = await self._room_utterance(voice=True)
        self.assertEqual(len(seen), 1, "he stopped noticing people")

    async def test_a_loud_sound_that_is_not_a_voice_is_not_a_person(self) -> None:
        """Sustained noise that is not a voice: a fan, a laugh track, a
        shower. Measured through this path on 2026-09-08, 3.5 s of loud
        broadband hiss came back as one whole utterance with the gate off.
        Overheard audio cannot mint a speaker, but a fragment nobody can
        place still reads as somebody new, and that is what makes his name
        mandatory and collapses his reply window."""
        seen = await self._room_utterance(voice=False)
        self.assertEqual(seen, [], "a laugh track joined the roster")

    async def test_every_frame_reaches_the_gate(self) -> None:
        """Fed at the top of on_chunk, before any state can return early, or
        a barge-in would ask a model that has heard none of the room."""
        self.sess.vad = _Verdict(True)
        ears.BRAIN.wake = _Wake()
        ears.speaking_until = lambda: ears.time.time() + 5
        for _ in range(4):
            await self.sess.on_chunk(FRAME)
        self.assertEqual(self.sess.vad.fed, 4)


@unittest.skipUnless(vad.MODEL.exists(), f"{vad.MODEL} has not been fetched")
class ModelTests(unittest.TestCase):
    """The real Silero, on real sound. Skipped where the file is not yet
    copied, which is every fresh checkout, because var/ never deploys."""

    @staticmethod
    def _probs(pcm):
        g = vad.Gate()
        best = 0.0
        for s in range(0, pcm.size - ears.CHUNK + 1, ears.CHUNK):
            best = max(best, g.feed(pcm[s:s + ears.CHUNK]))
        return best, g

    def test_a_spoken_sentence_is_a_voice(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "v.wav"
            try:
                subprocess.run(
                    ["say", "-o", str(path), "--data-format=LEI16@16000",
                     "hey jarvis, turn on the lamp"],
                    check=True, capture_output=True, timeout=30)
            except (OSError, subprocess.SubprocessError) as e:
                self.skipTest(f"no `say` on this machine ({e})")
            with wave.open(str(path)) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()),
                                    dtype=np.int16)
        best, gate = self._probs(pcm)
        self.assertGreater(best, vad.SPEECH, f"a sentence read {best:.2f}")
        self.assertTrue(gate.voiced_recently())

    def test_two_snaps_are_not_a_voice(self):
        best, gate = self._probs(burst(burst(room(), 800), 1300))
        self.assertLess(best, vad.SPEECH, f"a snap read {best:.2f}")
        self.assertFalse(gate.voiced_recently())

    def test_a_hum_is_not_a_voice(self):
        t = np.arange(RATE) / RATE
        hum = (8000 * np.sin(2 * np.pi * 60 * t)).astype(np.int16)
        best, _ = self._probs(hum)
        self.assertLess(best, vad.SPEECH, f"a hum read {best:.2f}")

    def test_it_costs_less_than_a_millisecond_a_frame(self):
        """It runs on the event loop between two openwakeword calls."""
        import time
        pcm = room(2.0)
        g = vad.Gate()
        frames = 0
        t0 = time.perf_counter()
        for s in range(0, pcm.size - ears.CHUNK + 1, ears.CHUNK):
            g.feed(pcm[s:s + ears.CHUNK])
            frames += 1
        each = (time.perf_counter() - t0) / frames * 1000
        self.assertLess(each, 1.0, f"{each:.2f} ms per 80 ms frame")


class FailOpenTests(unittest.TestCase):
    """Every failure here is silence, so every failure opens the gate."""

    def test_a_missing_model_hears_a_voice_in_everything(self):
        real, vad.MODEL = vad.MODEL, Path("/nonexistent/silero_vad.onnx")
        session, vad._SESSION = vad._SESSION, None
        broken, vad._BROKEN = vad._BROKEN, False
        try:
            g = vad.Gate()
            self.assertEqual(g.feed(FRAME), 1.0)
            self.assertTrue(g.voiced_recently())
        finally:
            vad.MODEL, vad._SESSION, vad._BROKEN = real, session, broken

    # Needs the model: without it the gate never runs a stream, so there is
    # no stream to throw. A worktree's var/ has no model, and this test read
    # red on every one of them from 2026-09-10 (2026-10-21 audit).
    @unittest.skipUnless(vad.MODEL.exists(), f"{vad.MODEL} has not been fetched")
    def test_a_stream_that_throws_stops_asking(self):
        g = vad.Gate()
        g.state = "not an array"          # the next run() will raise
        self.assertEqual(g.feed(FRAME), 1.0)
        self.assertTrue(g.broken)
        self.assertTrue(g.voiced_recently(), "a broken gate went quiet")

    def test_the_switch_turns_it_off(self):
        real = ears.config.ENV.get("EARS_VAD")
        ears.config.ENV["EARS_VAD"] = "0"
        try:
            g = vad.Gate()
            self.assertEqual(g.feed(FRAME), 1.0)
            self.assertTrue(g.voiced_recently())
        finally:
            if real is None:
                ears.config.ENV.pop("EARS_VAD", None)
            else:
                ears.config.ENV["EARS_VAD"] = real

    def test_a_gate_that_has_never_decided_says_yes(self):
        g = vad.Gate()
        self.assertTrue(g.voiced_recently(), "silence before the first frame")


if __name__ == "__main__":
    unittest.main()
