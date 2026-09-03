"""The sound sampler must know a double snap from one clap or a quiet room.

tools/sample_sounds.py coaches Chris through recording snaps, claps, knocks
and silence, and keeps a take only if it heard what it asked for. That check
is the transient counter, so it is tested here on synthesised clicks: a real
snap detector will be trained on what this filter let through.
"""
import unittest

import numpy as np

from tools import sample_sounds as ss

RATE = ss.RATE


def room(seconds=2.0, level=0.003, seed=1):
    rng = np.random.default_rng(seed)
    return (rng.normal(0, level, int(RATE * seconds)) * 32768).astype(np.int16)


def click(pcm, at_ms, level=0.6, ring_ms=25):
    """A snap: a sharp start, ringing down over a few tens of milliseconds."""
    out = pcm.astype(np.float32)
    start = int(RATE * at_ms / 1000)
    n = int(RATE * ring_ms / 1000)
    t = np.arange(n) / RATE
    burst = (np.sign(np.sin(2 * np.pi * 3000 * t)) * np.exp(-t / 0.006)
             * level * 32768)
    out[start:start + n] += burst[: max(0, min(n, out.size - start))]
    return np.clip(out, -32768, 32767).astype(np.int16)


class TransientCounterTests(unittest.TestCase):
    def test_a_quiet_room_has_no_onsets(self):
        self.assertEqual(ss.transients(room()), [])

    def test_two_snaps_half_a_second_apart_are_a_double_snap(self):
        pcm = click(click(room(), 600), 1100)
        onsets = ss.transients(pcm)
        self.assertEqual(len(onsets), 2, onsets)
        self.assertTrue(ss.is_double_snap(onsets), onsets)
        self.assertAlmostEqual(onsets[1] - onsets[0], 500, delta=30)

    def test_one_clap_is_not_a_double_snap(self):
        onsets = ss.transients(click(room(), 800, ring_ms=80))
        self.assertEqual(len(onsets), 1, onsets)
        self.assertFalse(ss.is_double_snap(onsets))

    def test_two_snaps_too_far_apart_are_two_singles(self):
        onsets = ss.transients(click(click(room(3.0), 300), 1800))
        self.assertEqual(len(onsets), 2, onsets)
        self.assertFalse(ss.is_double_snap(onsets))

    def test_a_ringing_snap_counts_once(self):
        onsets = ss.transients(click(room(), 900, ring_ms=50))
        self.assertEqual(len(onsets), 1, onsets)

    def test_talk_does_not_need_a_count(self):
        ok, said = ss.verdict(None, [100, 300, 700])
        self.assertTrue(ok)

    def test_the_card_explains_a_miss_in_plain_words(self):
        ok, said = ss.verdict(2, [100])
        self.assertFalse(ok)
        self.assertIn("heard 1, not 2", said)
        ok, said = ss.verdict(0, [100])
        self.assertFalse(ok)
        self.assertIn("quieter", said)
        ok, said = ss.verdict(2, [100, 620])
        self.assertTrue(ok)
        self.assertIn("520 ms", said)


class LauncherTests(unittest.TestCase):
    """From ssh the StreamCam is digital silence (no microphone grant), so the
    script runs itself under JarvisAgent.app through launchd instead."""

    def test_the_child_runs_this_file_under_the_wrapper_with_direct(self):
        plist = ss._plist(["--quick", "--no-wake"])
        self.assertIn(str(ss.WRAPPER), plist)
        self.assertIn("tools/sample_sounds.py", plist)
        self.assertIn("<string>--direct</string>", plist)
        self.assertIn("<string>--quick</string>", plist)
        self.assertIn("<string>--no-wake</string>", plist)
        self.assertIn(f"<string>{ss.LABEL}</string>", plist)
        self.assertIn("PYTHONPATH", plist)
        self.assertIn(str(ss.LOG), plist)

    def test_a_silent_take_is_not_a_quiet_room(self):
        # The exact failure from the first run: 20 s of zeros kept as "room".
        pcm = np.zeros(ss.RATE * 2, dtype=np.int16)
        self.assertEqual(int(np.abs(pcm).max()), 0)
        self.assertEqual(ss.transients(pcm), [])


if __name__ == "__main__":
    unittest.main()
