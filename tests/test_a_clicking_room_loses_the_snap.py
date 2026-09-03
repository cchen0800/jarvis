"""A run of snap wakes that nobody speaks into stops the snap wake.

Chris's GameCube controller passes the snap rule: bright, out of quiet, gone.
On 2026-09-03 it woke Jarvis 126 times in one day, and every one of those
sessions came back with nought turns. homectl/snapguard.py grades a snap by
what the conversation it opened produced, which is the one question a rule
about sound cannot ask.

The wake word is never gated by any of this. That is the last test here.
"""
import time
import unittest

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import snapguard, snaps, speech, standby, voices

import ears

from tests.test_two_snaps_wake_him import _Wake, double_snap


def setUpModule() -> None:
    global _REAL_FLAG
    _REAL_FLAG = speech.SPEAK_FLAG
    speech.SPEAK_FLAG = speech.SPEAK_FLAG.with_name("speaking_until.guard-test")


def tearDownModule() -> None:
    speech.SPEAK_FLAG.unlink(missing_ok=True)
    speech.SPEAK_FLAG = _REAL_FLAG


class GuardTests(unittest.TestCase):
    """The rule itself, on a clock this test owns."""

    def setUp(self) -> None:
        self.g = snapguard.SnapGuard()

    def _dud(self, at: float) -> float:
        self.g.woke(at)
        return self.g.settled(False, at)

    def test_one_quiet_snap_wake_changes_nothing(self):
        self.assertEqual(self._dud(1000.0), 0.0)
        self.assertTrue(self.g.allowed(1000.0))

    def test_three_quiet_ones_in_a_row_mute_it(self):
        for i in range(snapguard.DUDS - 1):
            self.assertEqual(self._dud(1000.0 + i), 0.0)
        self.assertEqual(self._dud(1002.0), snapguard.FIRST_S)
        self.assertFalse(self.g.allowed(1002.0))

    def test_the_mute_expires_on_its_own(self):
        for i in range(snapguard.DUDS):
            self._dud(1000.0 + i)
        self.assertFalse(self.g.allowed(1002.0 + snapguard.FIRST_S - 1))
        self.assertTrue(self.g.allowed(1002.0 + snapguard.FIRST_S + 1))

    def test_a_snap_he_spoke_into_clears_the_run(self):
        self._dud(1000.0)
        self._dud(1001.0)
        self.g.woke(1002.0)
        self.g.settled(True, 1002.0)          # he snapped and then talked
        self.assertEqual(self._dud(1003.0), 0.0, "the run survived a real one")

    def test_a_room_that_keeps_clicking_waits_longer_each_time(self):
        waits = []
        at = 1000.0
        for _ in range(3):
            for _ in range(snapguard.DUDS):
                at += 1.0
                muted = self._dud(at)
            waits.append(muted)
            at += muted + 1.0                 # the mute runs out, it clicks on
        self.assertEqual(waits, [snapguard.FIRST_S, snapguard.FIRST_S * 2,
                                 snapguard.FIRST_S * 4])

    def test_the_wait_stops_doubling_at_an_hour(self):
        at = 1000.0
        for _ in range(12):
            for _ in range(snapguard.DUDS):
                at += 1.0
                muted = self._dud(at)
            at += muted + 1.0
        self.assertEqual(muted, snapguard.MAX_S)

    def test_a_quiet_two_hours_forgives_the_run(self):
        self._dud(1000.0)
        self._dud(1001.0)
        later = 1001.0 + snapguard.FORGET_S + 1
        self.assertEqual(self._dud(later), 0.0, "yesterday's run still counted")


class EarTests(unittest.IsolatedAsyncioTestCase):
    """The same rule where it actually bites: the ear's idle path."""

    def setUp(self) -> None:
        self.wake_before = ears.BRAIN.wake
        self.speak_before = ears.speaking_until
        self.power_file = standby.FILE
        standby.FILE = standby.FILE.with_name("power.guard-test.json")
        standby.FILE.unlink(missing_ok=True)
        standby._mtime, standby._cache = -1.0, None
        ears.speaking_until = lambda: 0.0
        ears.BRAIN.wake = _Wake()
        self.live_before = ears.live_enabled
        ears.live_enabled = lambda: False
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.guard-test")
        self.guard_before = snapguard.GUARD
        snapguard.GUARD = snapguard.SnapGuard()
        self.sess = ears.Session(ws=None)
        self.sess.role = "ears"
        ears._SESSIONS.append(self.sess)

    def tearDown(self) -> None:
        ears.BRAIN.wake = self.wake_before
        ears.speaking_until = self.speak_before
        ears.live_enabled = self.live_before
        snapguard.GUARD = self.guard_before
        standby.FILE.unlink(missing_ok=True)
        standby.FILE = self.power_file
        standby._mtime, standby._cache = -1.0, None
        import shutil
        shutil.rmtree(voices.CLIP_DIR, ignore_errors=True)
        voices.CLIP_DIR = self.clip_dir
        if self.sess in ears._SESSIONS:
            ears._SESSIONS.remove(self.sess)

    async def _snap(self):
        pcm = double_snap()
        for s in range(0, pcm.size, ears.CHUNK):
            await self.sess.on_chunk(pcm[s:s + ears.CHUNK])
        self.sess.snaps = snaps.SnapDetector()   # a fresh ear for the next pair

    async def test_a_snap_wakes_him_while_the_guard_is_open(self):
        await self._snap()
        self.assertEqual(ears.BRAIN.wake.resets, 1, "he did not wake")

    async def test_a_muted_guard_stops_the_snap_at_the_ear(self):
        snapguard.GUARD.muted_until = time.time() + 60
        await self._snap()
        self.assertEqual(ears.BRAIN.wake.resets, 0,
                         "the snap woke him through the mute")

    async def test_his_name_still_wakes_him_through_the_mute(self):
        # The guard mutes one shortcut. It must never reach the ear itself.
        snapguard.GUARD.muted_until = time.time() + 60
        ears.BRAIN.wake.predict = lambda chunk: {"hey_jarvis": 0.99}
        await self._snap()
        self.assertGreaterEqual(ears.BRAIN.wake.resets, 1,
                                "the guard gagged the wake word")


if __name__ == "__main__":
    unittest.main()
