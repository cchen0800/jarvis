"""The camera's microphone can be switched off, and off means off.

Chris asked for this on 2026-09-08: turn off the microphone on the camera and
talk to the phone instead, with a button he holds. A bedroom that listens all
day is a choice, and until now it was a choice nobody could unmake without
editing .env and restarting a daemon.

Off has to mean the stream is closed and the local ear stops claiming the
room. A mute inside a hot microphone is not an off switch, and an ear that
still holds the role while it is muted leaves the house deaf with a phone
standing right there that could have heard.
"""
from __future__ import annotations

import asyncio
import unittest
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import microle, settings

import ears


class TheSwitchExists(unittest.TestCase):
    def test_the_setting_is_on_by_default(self) -> None:
        """A new install still hears its name. Off is a decision."""
        self.assertIs(settings.BY_NAME["room_mic"]["default"], True)
        self.assertEqual(settings.BY_NAME["room_mic"]["kind"], "toggle")

    def test_the_ear_reads_the_switch(self) -> None:
        with mock.patch.object(settings, "get", lambda n: False):
            self.assertFalse(ears.room_mic_enabled())
        with mock.patch.object(settings, "get", lambda n: True):
            self.assertTrue(ears.room_mic_enabled())


class OffMeansOff(unittest.IsolatedAsyncioTestCase):
    """The drain loop is where the local ear gives the room away."""

    def setUp(self) -> None:
        self.session = ears.LocalSession()
        self.session.ready = True
        self.session.role = "ears"
        ears._SESSIONS.append(self.session)

    def tearDown(self) -> None:
        if self.session in ears._SESSIONS:
            ears._SESSIONS.remove(self.session)

    async def _drain_once(self) -> None:
        """Run the drain loop long enough for it to notice the switch."""
        q: asyncio.Queue = asyncio.Queue()
        task = asyncio.create_task(ears._drain(q, self.session))
        for _ in range(50):
            await asyncio.sleep(0)
            if not self.session.ready:
                break
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    async def test_the_local_ear_stops_claiming_the_room(self) -> None:
        with mock.patch.object(ears, "room_mic_enabled", lambda: False):
            await self._drain_once()
        self.assertFalse(self.session.ready,
                         "a switched-off microphone still called itself ready, "
                         "so microle would keep handing it the room")

    async def test_a_phone_gets_the_microphone_instead(self) -> None:
        """The point of dropping `ready`: somebody else can hear.

        microle is the one rule, so proving the flag moved is not enough. The
        room has to actually land on the phone that is standing there.
        """
        with mock.patch.object(ears, "room_mic_enabled", lambda: False):
            await self._drain_once()
        claims = [{"id": "local-mic", "ready": self.session.ready, "live": True,
                   "borrowing": False},
                  {"id": "phone", "ready": True, "live": True,
                   "borrowing": False}]
        self.assertEqual(microle.holder(claims), "phone")


class _Stream:
    """PortAudio, pretended. Records that it was opened, started and closed."""

    def __init__(self, **kw) -> None:
        self.kw = kw
        self.started = self.closed = False
        self.active = True

    def start(self) -> None:
        self.started = True

    def close(self) -> None:
        self.closed = True


class _SoundDevice:
    """The sounddevice module, pretended. Counts every stream it hands out."""

    def __init__(self) -> None:
        self.streams: list[_Stream] = []

    def query_devices(self):
        return [{"name": "StreamCam", "max_input_channels": 2}]

    def RawInputStream(self, **kw):     # noqa: N802  (it is sounddevice's name)
        stream = _Stream(**kw)
        self.streams.append(stream)
        return stream


class TheStreamIsActuallyClosed(unittest.TestCase):
    """Not a mute. Off means the capture device is never opened.

    A microphone that is open and ignored is still a microphone in a bedroom.
    This runs the real capture pass against a pretend PortAudio and counts
    the streams it opens.
    """

    def setUp(self) -> None:
        self.sd = _SoundDevice()
        self.mics = ears.MICS_FILE
        ears.MICS_FILE = ears.MICS_FILE.with_name("mics.switch-test.json")
        # Every path through the pass sleeps before it returns. Skip the wait;
        # the test is about which device was opened, not about pacing.
        self.sleep = mock.patch.object(ears.time, "sleep", lambda s: None)
        self.sleep.start()

    def tearDown(self) -> None:
        self.sleep.stop()
        ears.MICS_FILE.unlink(missing_ok=True)
        ears.MICS_FILE = self.mics

    def test_nothing_is_opened_while_the_switch_is_off(self) -> None:
        with mock.patch.object(ears, "room_mic_enabled", lambda: False):
            ears._capture_pass(self.sd, lambda data: None)
        self.assertEqual(self.sd.streams, [],
                         "the camera was opened with the switch off, so 'off' "
                         "is a mute inside a hot microphone")

    def test_the_camera_opens_again_when_the_switch_comes_back(self) -> None:
        """The switch has to be a switch, not a one-way door."""
        on = [True]
        with mock.patch.object(ears, "room_mic_enabled", lambda: on[0]), \
                mock.patch.object(ears, "_pick_input", lambda w: (0, "StreamCam")):
            on[0] = False
            ears._capture_pass(self.sd, lambda data: None)
            on[0] = True
            # The pass loops until something asks it to stop; the switch
            # going off again is one of the two things that does.
            with mock.patch.object(ears, "room_mic_enabled",
                                   side_effect=[True, False]):
                ears._capture_pass(self.sd, lambda data: None)
        self.assertEqual(len(self.sd.streams), 1)
        self.assertTrue(self.sd.streams[0].started)
        self.assertTrue(self.sd.streams[0].closed,
                        "the stream was left open after the switch went off")


if __name__ == "__main__":
    unittest.main()
