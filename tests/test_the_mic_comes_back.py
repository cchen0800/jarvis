"""He said the name twice into a room that could not hear him.

The microphone had been sending pure digital silence since 20:45. His monitor
dropped and came back, the audio engine kept handing over buffers of zeros,
and every other signal read healthy: the right device chosen, permission
granted, frames flowing, the wake gate connected. The only thing that knew
was one line in a log file nobody reads while the house is quiet:

    20:44:55  room: loudest -6 dBFS
    20:45:25  the microphone is sending pure silence (104115 frames, not one
              sample above zero). Nothing can wake him.

Saying it was never enough. This is the room acting on its own warning.
"""
from __future__ import annotations

import time
import unittest

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import voices

import ears

HUSH = np.zeros(ears.CHUNK, dtype=np.int16)


class _Silent:
    """The wake model, hearing nothing. A dead microphone never scores."""

    def predict(self, chunk):
        return {"hey_jarvis": 0.0}

    def reset(self):
        pass


class _Launchctl:
    """launchctl, scripted. Records what was run and answers as told."""

    def __init__(self, loaded: bool = True, kick_fails: bool = False) -> None:
        self.loaded, self.kick_fails = loaded, kick_fails
        self.ran: list[list[str]] = []

    def __call__(self, argv, **kw):
        self.ran.append(list(argv))

        class R:
            pass
        r = R()
        if argv[1] == "print":
            r.returncode = 0 if self.loaded else 1
        else:
            r.returncode = 1 if self.kick_fails else 0
        r.stdout, r.stderr = "", "no such service" if r.returncode else ""
        return r

    @property
    def kicks(self) -> int:
        return len([a for a in self.ran if a[1] == "kickstart"])


class BringingTheMicrophoneBackTests(unittest.TestCase):

    def setUp(self) -> None:
        self.said: list[str] = []
        self.run = _Launchctl()
        self._was_run, self._was_log = ears.subprocess.run, ears.log
        ears.subprocess.run = self.run
        ears.log = self.said.append
        ears.sound_came_back()          # a clean slate, like a working room

    def tearDown(self) -> None:
        ears.subprocess.run, ears.log = self._was_run, self._was_log
        ears.sound_came_back()

    def test_silence_restarts_the_appliance(self) -> None:
        self.assertTrue(ears.revive_the_appliance("pure silence"))
        self.assertEqual(self.run.kicks, 1)
        self.assertIn(f"gui/{ears.os.getuid()}/{ears.STAGE_AGENT}",
                      self.run.ran[-1])

    def test_it_says_what_it_did_and_why(self) -> None:
        ears.revive_the_appliance("the microphone was sending pure silence")
        said = " ".join(self.said)
        self.assertIn("pure silence", said)
        self.assertIn("restarted the appliance", said)

    def test_it_does_not_restart_twice_in_a_minute(self) -> None:
        # The room reports itself every ten seconds. Without the cooldown a
        # dead microphone would kick the app on every one of those.
        ears.revive_the_appliance("pure silence")
        self.assertFalse(ears.revive_the_appliance("pure silence"))
        self.assertEqual(self.run.kicks, 1)

    def test_it_gives_up_after_two_tries(self) -> None:
        # Twice with no sound in between means the input device is gone, not
        # stuck. A house that reboots an app forever is worse than one that
        # says what is wrong.
        for _ in range(2):
            ears._LAST_REVIVE = 0.0
            ears.revive_the_appliance("pure silence")
        ears._LAST_REVIVE = 0.0
        self.assertFalse(ears.revive_the_appliance("pure silence"))
        self.assertEqual(self.run.kicks, 2)
        self.assertIn("last try", " ".join(self.said))

    def test_real_sound_earns_another_try(self) -> None:
        for _ in range(2):
            ears._LAST_REVIVE = 0.0
            ears.revive_the_appliance("pure silence")
        ears.sound_came_back()
        self.assertTrue(ears.revive_the_appliance("pure silence"))

    def test_sound_clears_the_cooldown_as_well_as_the_count(self) -> None:
        # A microphone that dies a minute after coming back would otherwise
        # sit dead for the rest of the five minutes.
        ears.revive_the_appliance("pure silence")
        ears.sound_came_back()
        self.assertTrue(ears.revive_the_appliance("pure silence"))

    def test_a_machine_with_no_stage_says_so_instead(self) -> None:
        self.run.loaded = False
        self.assertFalse(ears.revive_the_appliance("pure silence"))
        self.assertEqual(self.run.kicks, 0)
        self.assertIn("no com.chris.burse-stage", " ".join(self.said))

    def test_a_failed_restart_still_counts_as_a_try(self) -> None:
        # Otherwise a machine with no stage agent repeats the same sentence
        # every five minutes for as long as the room stays quiet.
        self.run.loaded = False
        for _ in range(3):
            ears._LAST_REVIVE = 0.0
            ears.revive_the_appliance("pure silence")
        self.assertEqual(len(self.said), 2)

    def test_launchctl_blowing_up_is_not_a_crash(self) -> None:
        def boom(*a, **k):
            raise OSError("launchctl is not here")
        ears.subprocess.run = boom
        self.assertFalse(ears.revive_the_appliance("pure silence"))
        self.assertIn("failed", " ".join(self.said))


class OnlyTheAppOnThisMachineTests(unittest.TestCase):
    """A phone sending silence is not fixed by restarting the stage."""

    def _session(self, peer: str):
        class _WS:
            remote_address = (peer, 1234)
        return ears.Session(_WS())

    def test_the_appliance_here_is_recognised(self) -> None:
        self.assertTrue(self._session("127.0.0.1").local)
        self.assertTrue(self._session("::1").local)

    def test_a_phone_on_the_network_is_not(self) -> None:
        self.assertFalse(self._session("192.168.1.44").local)
        self.assertFalse(self._session("100.64.0.7").local)

    def test_a_client_with_no_address_is_not(self) -> None:
        class _WS:
            pass
        self.assertFalse(ears.Session(_WS()).local)


class TheWarningReachesTheFixTests(unittest.IsolatedAsyncioTestCase):
    """The detection and the remedy were written months apart. This is the
    wire between them, which is the part that rots silently."""

    def setUp(self) -> None:
        self.wake_before = ears.BRAIN.wake
        self.speak_before = ears.speaking_until
        ears.BRAIN.wake = _Silent()
        ears.speaking_until = lambda: 0.0
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.revive-test")
        self.tried: list[str] = []
        self._was_revive, self._was_log = ears.revive_the_appliance, ears.log
        ears.revive_the_appliance = lambda why: self.tried.append(why) or True
        ears.log = lambda line: None

    def tearDown(self) -> None:
        ears.BRAIN.wake = self.wake_before
        ears.speaking_until = self.speak_before
        ears.revive_the_appliance, ears.log = self._was_revive, self._was_log
        import shutil
        shutil.rmtree(voices.CLIP_DIR, ignore_errors=True)
        voices.CLIP_DIR = self.clip_dir

    async def _run_dry(self, peer: str, role: str = "ears") -> list[str]:
        """Feed a session nothing but digital zeros until it gives up on the
        microphone, the way a dead input arrives in real life."""
        class _WS:
            remote_address = (peer, 1234)
        sess = ears.Session(_WS())
        sess.role = role
        ears._SESSIONS.append(sess)
        try:
            now = time.time()
            # Two room reports. The first notices the zeros and starts the
            # clock; the second is the one that has waited long enough.
            sess.last_room = now - ears.ROOM_LOG_S - 1
            await sess.on_chunk(HUSH)
            sess.last_room = time.time() - ears.ROOM_LOG_S - 1
            sess.dead_since = time.time() - ears.DEAD_MIC_S - 1
            await sess.on_chunk(HUSH)
        finally:
            if sess in ears._SESSIONS:
                ears._SESSIONS.remove(sess)
        return self.tried

    async def test_the_appliance_here_gets_restarted(self) -> None:
        self.assertEqual(len(await self._run_dry("127.0.0.1")), 1)
        self.assertIn("pure silence", self.tried[0])

    async def test_a_phone_on_the_network_does_not(self) -> None:
        # Restarting the stage would not fix a phone's microphone, and it
        # would take the screen away from Chris for no reason at all.
        self.assertEqual(await self._run_dry("192.168.1.44"), [])

    async def test_a_client_that_is_not_the_microphone_does_not(self) -> None:
        # The QA harness connects on loopback and pads its speech with
        # actual zeros. A viewer sending silence is not a broken room.
        self.assertEqual(await self._run_dry("127.0.0.1", role="viewer"), [])


class TheWarningStillSaysItTests(unittest.TestCase):
    """Acting on it does not replace saying it. The line is what told Chris
    what had happened, three hours after the fact."""

    def test_the_words_that_named_the_fault_are_still_there(self) -> None:
        with open(ears.__file__) as f:
            body = f.read()
        self.assertIn("sending pure silence", body)
        self.assertIn("not one sample above zero", body)


if __name__ == "__main__":
    unittest.main()
