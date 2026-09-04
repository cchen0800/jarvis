"""Two snaps wake him; one snap, a clap, a knock, typing or talk do not.

homectl/snaps.py is a rule measured on Chris's own recordings (see its
docstring). These tests pin the rule's shape on synthesised sound, so a
change to a threshold that breaks the shape fails here before it reaches the
room. The last test runs the ears' own idle path on a double snap.
"""
import unittest

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import snaps, speech, standby, voices

import ears

RATE = snaps.RATE


def room(seconds=3.0, level=0.003, seed=7):
    rng = np.random.default_rng(seed)
    return (rng.normal(0, level, int(RATE * seconds)) * 32768).astype(np.int16)


def burst(pcm, at_ms, hz=3000, level=0.6, decay_s=0.006, length_ms=40):
    """A transient: a tone that starts at once and dies exponentially.

    A snap is bright (3 kHz) and gone in a few ms. Slow the decay and it is a
    clap; drop the pitch and it is a knock.
    """
    out = pcm.astype(np.float32)
    start = int(RATE * at_ms / 1000)
    n = min(int(RATE * length_ms / 1000), out.size - start)
    t = np.arange(n) / RATE
    tone = np.sign(np.sin(2 * np.pi * hz * t)) * np.exp(-t / decay_s)
    out[start:start + n] += tone * level * 32768
    return np.clip(out, -32768, 32767).astype(np.int16)


def double_snap(gap_ms=500, first_ms=800):
    return burst(burst(room(), first_ms), first_ms + gap_ms)


def streamed(pcm, chunk=1280):
    d = snaps.SnapDetector()
    return sum(1 for s in range(0, pcm.size, chunk) if d.feed(pcm[s:s + chunk]))


class RuleTests(unittest.TestCase):
    def test_two_snaps_half_a_second_apart(self):
        found = snaps.snaps_in(double_snap())
        self.assertEqual(len(found), 2, found)
        self.assertTrue(snaps.is_double(found))

    def test_one_snap_is_not_enough(self):
        found = snaps.snaps_in(burst(room(), 800))
        self.assertEqual(len(found), 1, found)
        self.assertFalse(snaps.is_double(found))

    def test_two_snaps_too_close_or_too_far_are_not_a_double(self):
        self.assertFalse(snaps.is_double(snaps.snaps_in(double_snap(gap_ms=80))))
        self.assertFalse(snaps.is_double(snaps.snaps_in(
            burst(burst(room(4.0), 500), 1900))))

    def test_a_clap_rings_too_long(self):
        # Measured: a real clap in this room is still at 60 to 70% of its peak
        # 40 to 100 ms later, where a snap is under 55%. Ring accordingly.
        clap = lambda p, at: burst(p, at, hz=2500, level=0.9, decay_s=0.15, length_ms=250)
        found = snaps.snaps_in(clap(clap(room(), 800), 1300))
        self.assertEqual(found, [], found)

    def test_a_knock_is_too_dull(self):
        knock = lambda p, at: burst(p, at, hz=300, level=0.9, decay_s=0.02, length_ms=80)
        found = snaps.snaps_in(knock(knock(room(), 800), 1300))
        self.assertEqual(found, [], found)

    def test_speech_does_not_come_out_of_quiet(self):
        # A bright burst inside continuous sound: the 30 ms before it are loud.
        loud = room(level=0.15)
        found = snaps.snaps_in(burst(burst(loud, 800, level=0.9), 1300, level=0.9))
        self.assertEqual(found, [], found)

    def test_a_quiet_room_has_no_snaps(self):
        self.assertEqual(snaps.snaps_in(room()), [])

    def test_firm_snaps_carry_over_quiet_music_and_weak_ones_do_not(self):
        # Background at 0.02 RMS is about -34 dBFS, Spotify at volume 12 in
        # this room. A desk snap peaks at 0.3 to 0.9; a weak one at 0.1.
        music = room(level=0.02)
        firm = burst(burst(music, 800, level=0.6), 1300, level=0.6)
        self.assertTrue(snaps.is_double(snaps.snaps_in(firm)))
        weak = burst(burst(music, 800, level=0.1), 1300, level=0.1)
        self.assertFalse(snaps.is_double(snaps.snaps_in(weak)))

    def test_a_game_controller_is_too_quiet_to_be_a_snap(self):
        # Measured 2026-09-03 on the StreamCam, Chris at the desk with the
        # GameCube controller: his snaps peaked around 0.55 and the buttons
        # around 0.20, and nothing else separated them. The buttons are as
        # bright and as sharp as a snap, so the ONLY thing this can key off
        # is how loud they are. See homectl/snaps.py.
        pad = burst(burst(room(), 800, level=0.20), 1300, level=0.20)
        self.assertFalse(snaps.is_double(snaps.snaps_in(pad)),
                         "the controller still wakes him")
        hand = burst(burst(room(), 800, level=0.55), 1300, level=0.55)
        self.assertTrue(snaps.is_double(snaps.snaps_in(hand)),
                        "his own snap stopped working")

    def test_the_quiet_bar_is_absolute_so_music_cannot_lift_it(self):
        # The trap that cost an hour: raising OVER_FLOOR instead separates the
        # controller just as well on the recordings, and silently kills
        # snapping over music, because quiet Spotify lifts the floor a firm
        # snap is measured against. PEAK_MIN does not move with the room.
        loud_room = room(level=0.02)          # Spotify at volume 12
        firm = burst(burst(loud_room, 800, level=0.6), 1300, level=0.6)
        self.assertTrue(snaps.is_double(snaps.snaps_in(firm)),
                        "music swallowed a firm snap")


class StreamTests(unittest.TestCase):
    def test_fed_in_80ms_chunks_it_fires_once_for_a_double(self):
        self.assertEqual(streamed(double_snap()), 1)

    def test_a_double_across_a_chunk_edge_still_counts(self):
        # 80 ms chunks; put the snaps where they straddle chunk boundaries.
        self.assertEqual(streamed(double_snap(first_ms=795, gap_ms=485)), 1)

    def test_a_single_snap_streamed_does_not_fire(self):
        self.assertEqual(streamed(burst(room(), 800)), 0)

    def test_a_third_snap_inside_the_cooldown_does_not_fire_again(self):
        pcm = burst(double_snap(), 1300 + 500)
        self.assertEqual(streamed(pcm), 1)


class _Wake:
    def __init__(self):
        self.resets = 0

    def predict(self, chunk):
        return {"hey_jarvis": 0.0}          # the word model hears nothing

    def reset(self):
        self.resets += 1


def setUpModule() -> None:
    global _REAL_FLAG
    _REAL_FLAG = speech.SPEAK_FLAG
    speech.SPEAK_FLAG = speech.SPEAK_FLAG.with_name("speaking_until.snap-test")


def tearDownModule() -> None:
    speech.SPEAK_FLAG.unlink(missing_ok=True)
    speech.SPEAK_FLAG = _REAL_FLAG


class EarsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.wake_before = ears.BRAIN.wake
        self.speak_before = ears.speaking_until
        self.power_file = standby.FILE
        standby.FILE = standby.FILE.with_name("power.snap-test.json")
        standby.FILE.unlink(missing_ok=True)
        standby._mtime, standby._cache = -1.0, None
        ears.speaking_until = lambda: 0.0
        ears.BRAIN.wake = _Wake()
        # An idle wake with live on would open a real session and hold the
        # live lock for every test after this one. The gate tests do the same.
        self.live_before = ears.live_enabled
        ears.live_enabled = lambda: False
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.snap-test")
        self.sess = ears.Session(ws=None)
        self.sess.role = "ears"
        ears._SESSIONS.append(self.sess)

    def tearDown(self) -> None:
        ears.BRAIN.wake = self.wake_before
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

    async def _feed(self, pcm):
        for s in range(0, pcm.size, ears.CHUNK):
            await self.sess.on_chunk(pcm[s:s + ears.CHUNK])

    async def test_a_double_snap_wakes_him_with_the_word_model_silent(self):
        await self._feed(double_snap())
        self.assertEqual(ears.BRAIN.wake.resets, 1, "he did not wake")

    async def test_a_double_snap_is_not_a_voice_clip(self):
        # The wake clips train "this is Chris's voice". A snap is not a voice.
        await self._feed(double_snap())
        import time
        time.sleep(0.3)                        # save_clip runs in an executor
        self.assertFalse(list(voices.CLIP_DIR.glob("*.wav")) if voices.CLIP_DIR.exists() else [])

    async def test_one_snap_leaves_him_asleep(self):
        await self._feed(burst(room(), 800))
        self.assertEqual(ears.BRAIN.wake.resets, 0)

    async def test_the_toggle_turns_it_off(self):
        real = ears.snap_wake_enabled
        ears.snap_wake_enabled = lambda: False
        try:
            await self._feed(double_snap())
        finally:
            ears.snap_wake_enabled = real
        self.assertEqual(ears.BRAIN.wake.resets, 0)

    async def test_the_playing_flag_does_not_gate_snaps(self):
        # Spotify at volume 12 makes the room "playing" all evening. The rule
        # scales with the room on its own; this flag must not silence it.
        self.sess.something_is_playing = lambda: True
        await self._feed(double_snap())
        self.assertEqual(ears.BRAIN.wake.resets, 1, "music gagged the snaps")


if __name__ == "__main__":
    unittest.main()
