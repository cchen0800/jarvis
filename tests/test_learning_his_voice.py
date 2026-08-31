"""Jarvis had 347 recordings of Chris saying his name and had learned nothing.

The clips build themselves: every wake saves the audio that fired it. What was
missing was the sort. openwakeword can run a second gate trained on one
person's voice, which is the only real cure for a room that wakes on the
television, and it learns from two piles: his, and everyone else's. Someone
had to listen to three hundred clips and split them, so nobody ever did.

Two things were in the way, and neither was the listening.

The pile is 97% one person, so the middle of the pile IS that person and the
outliers fall out on their own. Doing that against the LIVE fingerprint does
not work: it learns a little from every sentence Chris says, so the same clips
sorted twice gave 5 strangers, then 11, then 6, with nothing changed but the
time of day. The middle is taken from the clips themselves instead.

And there was nobody to compare him against. He lives alone and the wake word
rarely fires by accident: 335 clips of him, 9 of anybody else, where the
trainer needs 8 of each. The Mac says the wake word in fourteen other voices.
"""
from __future__ import annotations

import importlib.util
import unittest
import wave
from pathlib import Path

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "train_verifier", ROOT / "tools" / "train_verifier.py")
tv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tv)


def _unit(v):
    v = np.asarray(v, dtype=np.float32)
    return v / max(float(np.linalg.norm(v)), 1e-6)


def _near(base, spread: float, seed: int):
    rng = np.random.default_rng(seed)
    return _unit(base + rng.normal(0, spread, len(base)))


class TheMiddleOfThePileTests(unittest.TestCase):

    def setUp(self) -> None:
        rng = np.random.default_rng(0)
        self.him = _unit(rng.normal(0, 1, 32))
        self.them = _unit(rng.normal(0, 1, 32))

    def test_it_finds_the_voice_the_pile_is_made_of(self) -> None:
        vecs = [_near(self.him, 0.08, i) for i in range(40)]
        self.assertGreater(float(np.dot(tv._middle_of(vecs), self.him)), 0.95)

    def test_a_few_strangers_do_not_drag_it(self) -> None:
        # Nine strangers in a pile of three hundred is what the real one is.
        vecs = ([_near(self.him, 0.08, i) for i in range(60)]
                + [_near(self.them, 0.08, 900 + i) for i in range(4)])
        centre = tv._middle_of(vecs)
        self.assertGreater(float(np.dot(centre, self.him)), 0.95)
        self.assertLess(float(np.dot(centre, self.them)), 0.5)

    def test_the_same_clips_give_the_same_answer(self) -> None:
        # The whole reason this does not use the live fingerprint. Sorting the
        # same pile twice used to give three different answers.
        vecs = [_near(self.him, 0.1, i) for i in range(50)]
        self.assertTrue(np.allclose(tv._middle_of(vecs), tv._middle_of(vecs)))

    def test_a_pile_with_no_majority_keeps_what_it_had(self) -> None:
        # Half one voice and half another has no middle, and inventing one
        # would label half the clips wrong with total confidence.
        vecs = ([_near(self.him, 0.05, i) for i in range(20)]
                + [_near(self.them, 0.05, 500 + i) for i in range(20)])
        centre = tv._middle_of(vecs)
        self.assertLess(max(float(np.dot(centre, self.him)),
                            float(np.dot(centre, self.them))), 0.95)


class SortingThePileTests(unittest.TestCase):
    """Three piles, not two. A clip nobody can place teaches the verifier that
    his voice and a stranger's are the same thing."""

    def setUp(self) -> None:
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.was = (tv.CLIPS, tv.OTHER, tv.UNSURE)
        tv.CLIPS, tv.OTHER, tv.UNSURE = root, root / "other", root / "unsure"

    def tearDown(self) -> None:
        tv.CLIPS, tv.OTHER, tv.UNSURE = self.was
        self.tmp.cleanup()

    def _clip(self, name: str, seed: int, seconds: float = 1.1) -> None:
        rng = np.random.default_rng(seed)
        n = int(16000 * seconds)
        t = np.arange(n) / 16000
        tone = sum(np.sin(2 * np.pi * f * t) for f in (100 + seed * 23, 340, 760))
        pcm = ((tone / 3 + rng.normal(0, 0.15, n)) * 9000).astype(np.int16)
        with wave.open(str(tv.CLIPS / name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm.tobytes())

    def test_too_few_clips_is_refused_rather_than_guessed(self) -> None:
        for i in range(5):
            self._clip(f"wake-{i}.wav", 1)
        self.assertEqual(tv.cmd_sort(dry=False), 1)

    def test_a_dry_run_moves_nothing(self) -> None:
        for i in range(tv.MIN_SORT + 5):
            self._clip(f"wake-{i}.wav", 1 if i else 99)
        before = len(tv._wavs(tv.CLIPS))
        tv.cmd_sort(dry=True)
        self.assertEqual(len(tv._wavs(tv.CLIPS)), before)

    def test_the_odd_one_out_is_moved_and_the_rest_stay(self) -> None:
        for i in range(tv.MIN_SORT + 5):
            self._clip(f"wake-{i}.wav", 1)
        self._clip("wake-stranger.wav", 777)
        tv.cmd_sort(dry=False)
        self.assertNotIn("wake-stranger.wav",
                         [p.name for p in tv._wavs(tv.CLIPS)])
        self.assertGreaterEqual(len(tv._wavs(tv.CLIPS)), tv.MIN_SORT)
        landed = ([p.name for p in tv._wavs(tv.OTHER)]
                  + [p.name for p in tv._wavs(tv.UNSURE)])
        self.assertIn("wake-stranger.wav", landed)

    def test_the_training_set_never_sees_the_other_piles(self) -> None:
        # cmd_train globs CLIPS for positives. Subfolders must stay out of it.
        for i in range(tv.MIN_SORT + 5):
            self._clip(f"wake-{i}.wav", 1)
        self._clip("wake-stranger.wav", 777)
        tv.cmd_sort(dry=False)
        self.assertNotIn("wake-stranger.wav",
                         [p.name for p in tv._wavs(tv.CLIPS)])


class VoicesThatAreNotHisTests(unittest.TestCase):

    def test_no_novelty_voices_are_offered(self) -> None:
        # Teaching the wake word to reject a synthesiser playing bells says
        # nothing about a television.
        for junk in ("Bells", "Boing", "Bubbles", "Cellos", "Organ",
                     "Trinoids", "Wobble", "Zarvox"):
            self.assertNotIn(junk, tv.STRANGERS)

    def test_there_are_enough_of_them_to_train_on(self) -> None:
        self.assertGreaterEqual(len(tv.STRANGERS) * len(tv.STRANGER_RATES),
                                tv.MIN_EACH)


class TheHarnessIsNotTrainingDataTests(unittest.TestCase):
    """Every e2e run woke him with a synthesised voice, and each one landed in
    the pile of clips labelled "this is Chris"."""

    def test_a_test_wake_saves_no_clip(self) -> None:
        with open(ROOT / "ears.py") as f:
            body = f.read()
        i = body.index("voices.save_clip")
        guard = body[max(0, i - 400):i]
        self.assertIn("TEST_DEVICE", guard)


if __name__ == "__main__":
    unittest.main()
