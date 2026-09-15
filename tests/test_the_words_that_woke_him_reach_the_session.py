"""The words that woke him have to reach the session, however slowly it opens.

Measured 2026-09-01 on a local ear: every one-breath command ("hey jarvis,
turn off the lights") woke him at 0.96 to 1.00 and then the live session
reported "0 turns on 13.3s of audio; the model returned nothing". The Mini's
own log holds eleven of the same, one of them Chris's bare "jarvis" at 18:14
that day, answered with 24 seconds of silence.

The session itself was innocent: fed the same audio directly it heard "Turn
off the lights", called the light tool and said "Lights are off." in three
seconds. The loss was in the hand-off. `run_live` is a task, and before the
session exists it awaits the music pause and the video pause. Every frame
that arrived in that gap went through the idle branch, which slid the 1.6 s
`recent` window forward, so by the time `recent` was handed over it held the
room AFTER the command. On the Mini the gap averages 1.2 s and has reached
16 s. A bare name is lost every time; a short command is lost whenever the
gap is longer than the pause after the name.

So the wake now snapshots the window on the frame that fired, and the ear
keeps every frame that arrives while the session opens, and the session is
handed all of it.
"""
from __future__ import annotations

import asyncio
import time
import unittest
from unittest import mock

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import live as live_mod, speech, standby, voices

import ears


def frame(n: int) -> np.ndarray:
    """A frame stamped with its own number, so the fed audio can be read
    back as a list of which frames made it."""
    a = (np.sin(np.arange(ears.CHUNK) * 0.31) * 6000).astype(np.int16)
    a[0] = n
    return a


def numbers(pcm: bytes) -> list[int]:
    a = np.frombuffer(pcm, dtype=np.int16)
    return [int(a[i]) for i in range(0, len(a) - len(a) % ears.CHUNK, ears.CHUNK)]


class _Wake:
    def __init__(self, fire_on: int) -> None:
        self.n, self.fire_on = 0, fire_on

    def predict(self, chunk):
        self.n += 1
        return {"hey_jarvis": 1.0 if self.n == self.fire_on else 0.0}

    def reset(self):
        pass


class _Session:
    """A LiveSession that records what it was fed and ends at once."""
    made: list["_Session"] = []

    def __init__(self, **kw) -> None:
        self.fed = b""
        self.ended_by_phrase = False
        _Session.made.append(self)

    def feed(self, pcm, speech=None):
        self.fed += pcm

    def engaged(self):
        return True

    async def run(self):
        await asyncio.sleep(0.6)      # long enough to be fed the live way too
        return []

    def close(self):
        pass


class WakeHandoffTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        context = mock.patch.object(live_mod, "persona_context", return_value="")
        context.start()
        self.addCleanup(context.stop)
        self.saved = {n: getattr(ears, n) for n in (
            "speaking_until", "live_enabled", "_pause_music", "_pause_video",
            "_pop_os", "_resume_music", "_resume_video")}
        self.wake_before = ears.BRAIN.wake
        self.session_cls = live_mod.LiveSession
        self.duck = ears.DUCK.duck, ears.DUCK.restore
        self.power_file = standby.FILE
        standby.FILE = standby.FILE.with_name("power.handoff-test.json")
        standby.FILE.unlink(missing_ok=True)
        standby._mtime, standby._cache = -1.0, None
        self.clip_dir = voices.CLIP_DIR
        voices.CLIP_DIR = voices.CLIP_DIR.with_name("wake_clips.test")
        self.flag = speech.SPEAK_FLAG
        speech.SPEAK_FLAG = speech.SPEAK_FLAG.with_name("speaking_until.handoff-test")

        ears.speaking_until = lambda: 0.0
        ears.live_enabled = lambda: True
        # The slow part: the music and the video take a while to pause, and
        # the room keeps talking the whole time.
        ears._pause_music = lambda: (time.sleep(0.45), False)[1]
        ears._pause_video = lambda: False
        ears._pop_os = lambda: None
        ears._resume_music = lambda: None
        ears._resume_video = lambda: None
        ears.DUCK.duck = lambda: None
        ears.DUCK.restore = lambda: None
        live_mod.LiveSession = _Session
        _Session.made.clear()
        ears._LIVE_OWNER = None

        self.sess = ears.Session(ws=None)
        self.sess.role = "ears"
        self.sess.device = {"id": "qa-handoff", "name": "test"}
        ears._SESSIONS.append(self.sess)

    async def asyncTearDown(self):
        # Close the session while its fake wake model still exists. unittest
        # otherwise cancels background tasks only after tearDown restores it.
        pending = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    def tearDown(self) -> None:
        for n, v in self.saved.items():
            setattr(ears, n, v)
        ears.BRAIN.wake = self.wake_before
        live_mod.LiveSession = self.session_cls
        ears.DUCK.duck, ears.DUCK.restore = self.duck
        standby.FILE.unlink(missing_ok=True)
        standby.FILE = self.power_file
        standby._mtime, standby._cache = -1.0, None
        import shutil
        shutil.rmtree(voices.CLIP_DIR, ignore_errors=True)
        voices.CLIP_DIR = self.clip_dir
        speech.SPEAK_FLAG.unlink(missing_ok=True)
        speech.SPEAK_FLAG = self.flag
        if self.sess in ears._SESSIONS:
            ears._SESSIONS.remove(self.sess)
        ears._LIVE_OWNER = None

    async def _talk(self, first: int, last: int) -> None:
        """Frames `first`..`last`, in real time, the way a microphone sends."""
        for n in range(first, last + 1):
            await self.sess.on_chunk(frame(n))
            await asyncio.sleep(ears.CHUNK / ears.RATE)

    async def test_the_command_spoken_while_the_session_opens_is_kept(self):
        # The name fires on frame 10. Frames 11..16 are the command, spoken
        # while run_live is still waiting on the music (0.45 s = ~6 frames).
        ears.BRAIN.wake = _Wake(fire_on=10)
        await self._talk(1, 16)
        # Let the session finish opening.
        for _ in range(20):
            if _Session.made and _Session.made[0].fed:
                break
            await asyncio.sleep(0.05)
        self.assertTrue(_Session.made, "no live session was opened")
        got = numbers(_Session.made[0].fed)
        # The window that fired holds the name (frame 10 and what led to it).
        self.assertIn(10, got, f"the wake frame is missing from {got}")
        # And every frame said while the session was opening is there too.
        for n in range(11, 17):
            self.assertIn(n, got, f"frame {n} (said during the opening) was "
                                  f"dropped; the session got {got}")

    async def test_the_ear_is_not_left_waking_when_a_session_is_already_open(self):
        ears.BRAIN.wake = _Wake(fire_on=3)
        ears._LIVE_OWNER = object()          # somebody else holds the conversation
        await self._talk(1, 4)
        await asyncio.sleep(0.1)
        self.assertEqual(self.sess.state, "idle")
        self.assertEqual(len(self.sess.handoff), 0)

    async def test_already_transcribed_request_is_not_transcribed_again(self):
        ears.BRAIN.wake = _Wake(fire_on=999)
        self.sess.handoff = frame(42)
        self.sess.handoff_is_request = True
        self.sess.state = "waking"
        with mock.patch.object(self.sess, '_handoff_carries_a_request',
                               new=mock.AsyncMock()) as transcribe:
            await self.sess.run_live()
        transcribe.assert_not_awaited()
        self.assertIn(42, numbers(_Session.made[0].fed))
        self.assertFalse(self.sess.handoff_is_request)

    async def test_media_pause_requests_start_together(self):
        import threading
        music, video = threading.Event(), threading.Event()
        def pause_music():
            music.set()
            return video.wait(1)
        def pause_video():
            video.set()
            return music.wait(1)
        ears.BRAIN.wake = _Wake(fire_on=999)
        self.sess.state = 'waking'
        with mock.patch.object(live_mod, 'PAUSE_MUSIC', True), \
             mock.patch.object(ears, '_pause_music', side_effect=pause_music) as m, \
             mock.patch.object(ears, '_pause_video', side_effect=pause_video) as v, \
             mock.patch.object(ears, '_resume_music') as rm, \
             mock.patch.object(ears, '_resume_video') as rv:
            await self.sess.run_live()
            await asyncio.sleep(0.05)
            m.assert_called_once()
            v.assert_called_once()
            rm.assert_called_once()
            rv.assert_called_once()


if __name__ == "__main__":
    unittest.main()
