"""The Mini's ear must outlive whatever the TV does to CoreAudio.

Turning the TV off used to kill the microphone: `speech.py` re-initialised
PortAudio to refresh its device table, that invalidated every stream in the
process, and `capture_thread` polled `stream.active` outside any try, so the
exception ended the thread and the room stayed deaf until a restart. The
never-re-initialise half is fixed in speech.py and covered there. These are
the ear's own contracts: it reopens through any fault, and when it truly
cannot, it lends the room to a phone rather than keeping a dead claim on it.
"""
from __future__ import annotations

import asyncio
import sys
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede actuator imports  # noqa: F401

STREAMCAM = {"name": "Logitech StreamCam", "max_input_channels": 1}
FRAME = b"\x11\x00" * 256          # under one chunk, so no model ever loads
SILENCE = b"\x00\x00" * 256
_REAL_SLEEP = time.sleep           # captured before the patch, or _brief recurses


def _brief(seconds: float) -> None:
    """The capture thread's retry sleeps, shortened but not removed. A true
    no-op spins the thread on the GIL and starves the event loop under it."""
    _REAL_SLEEP(min(seconds, 0.005))


class _SilentWake:
    """Scores every frame as "not the wake word". These tests are about who
    holds the microphone, never about what was said into it."""

    def predict(self, chunk):
        return {"hey_jarvis": 0.0}

    def reset(self) -> None:
        pass


class _Stream:
    def __init__(self, audio, fault) -> None:
        self.audio, self._fault, self._closed = audio, fault, False

    def start(self) -> None:
        self.audio.live = self

    @property
    def active(self) -> bool:
        if self._fault:
            self._fault = False
            raise RuntimeError("Invalid stream pointer [PaErrorCode -9988]")
        return not self._closed

    def close(self) -> None:
        self._closed = True


class FakeAudio:
    """Enough of sounddevice to drive capture_thread, with no CoreAudio."""

    def __init__(self, faults=()) -> None:
        self.faults = list(faults)
        self.opens: list[str] = []
        self.live: _Stream | None = None

    def query_devices(self):
        return [STREAMCAM]

    def RawInputStream(self, *, device, callback, **kw):
        self.opens.append(self.query_devices()[device]["name"])
        return _Stream(self, self.faults.pop(0) if self.faults else False)


class _Ws:
    async def send(self, _payload) -> None:
        pass


class CaptureThreadTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_stream_fault_reopens_the_mic_instead_of_killing_it(self):
        # The last stream never faults, so the thread parks inside it rather
        # than reaching the real sound card once this test lets go.
        import ears
        audio = FakeAudio(faults=[True])
        with patch.dict(sys.modules, {"sounddevice": audio}), \
             patch.object(ears, "_publish_clients", lambda: None), \
             patch.object(ears, "_drain", self._forever), \
             patch.object(ears.time, "sleep", _brief), \
             patch.object(ears, "EARS_MIC_NAME", "streamcam"), \
             patch.object(ears.config, "read_state", return_value={}), \
             patch.object(ears, "_publish_mics", lambda *a: None):
            task = asyncio.create_task(ears.local_mic())
            try:
                deadline = time.time() + 5
                while len(audio.opens) < 2 and time.time() < deadline:
                    await asyncio.sleep(0.01)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(audio.opens, ["Logitech StreamCam"] * 2,
                         "a fault must reopen the same camera, not end the thread")

    @staticmethod
    async def _forever(_q, _session) -> None:
        await asyncio.Event().wait()


class StalledEarTests(unittest.IsolatedAsyncioTestCase):
    """_drain is driven straight off its queue here; no sound card involved."""

    def setUp(self) -> None:
        import ears
        self.ears = ears
        # A wake model of its own.
        #
        # Without one, `BRAIN.wake.predict` throws inside the feed loop, the
        # loop reports "feed loop died" and waits two seconds to recover, and
        # the arbitration this file is about never gets to run. It passed
        # only when a module earlier in the alphabet happened to have left a
        # stub behind, which is not a thing to depend on: the failure looks
        # like a stalled microphone, which is exactly what these tests
        # deliberately simulate.
        # And no pin. `settings.mic_device` is Chris's live setting, read off
        # his own disk: it was pointing at an id nothing connects under any
        # more, so microle.holder returned None, nobody was given the room,
        # and this file failed for a reason that had nothing to do with it.
        real_get = ears.settings.get
        pin = patch.object(
            ears.settings, "get",
            side_effect=lambda k, *a: "" if k == "mic_device"
            else real_get(k, *a))
        pin.start()
        self.addCleanup(pin.stop)
        self.real_wake = ears.BRAIN.wake
        ears.BRAIN.wake = _SilentWake()
        self.addCleanup(setattr, ears.BRAIN, "wake", self.real_wake)
        ears._SESSIONS.clear()
        self.local = ears.LocalSession()
        ears._SESSIONS.append(self.local)
        self.q: asyncio.Queue[bytes] = asyncio.Queue()

    async def _drain_while(self, body) -> None:
        ears = self.ears
        with patch.object(ears, "_publish_clients", lambda: None), \
             patch.object(ears, "MIC_POLL_S", 0.02), \
             patch.object(ears, "MIC_STALL_S", 0.1):
            task = asyncio.create_task(ears._drain(self.q, self.local))
            try:
                await asyncio.wait_for(body(), timeout=5)
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _until(self, cond) -> None:
        while not cond():
            await asyncio.sleep(0.01)

    def _phone(self):
        phone = self.ears.Session(ws=_Ws())
        phone.device = {"id": "phone-1", "name": "iPhone"}
        phone.role = "viewer"
        self.ears._SESSIONS.append(phone)
        return phone

    async def test_a_stalled_ear_lends_the_mic_out_and_takes_it_straight_back(self):
        phone = self._phone()

        async def body():
            self.q.put_nowait(FRAME)
            await self._until(lambda: self.local.role == "ears")
            self.assertEqual(phone.role, "viewer")

            # The camera goes quiet. The phone must inherit the room, which
            # nothing else in this daemon can do: hello() only runs on connect.
            await self._until(lambda: phone.role == "ears")
            self.assertEqual(self.local.role, "pending")

            # One frame back and the StreamCam is the dedicated mic again.
            self.q.put_nowait(FRAME)
            await self._until(lambda: self.local.role == "ears")
            self.assertEqual(phone.role, "viewer")
        await self._drain_while(body)

    async def test_a_stall_with_no_phone_in_the_room_still_drops_the_claim(self):
        async def body():
            self.q.put_nowait(FRAME)
            await self._until(lambda: self.local.role == "ears")
            await self._until(lambda: self.local.role == "pending")
        await self._drain_while(body)

    async def test_silence_alone_never_claims_the_room(self):
        # macOS answers a denied microphone with perfect silence, not an error.
        async def body():
            for _ in range(10):
                self.q.put_nowait(SILENCE)
            await asyncio.sleep(0.2)
            self.assertEqual(self.local.role, "pending")
        await self._drain_while(body)

    async def test_a_phone_holding_the_mic_is_never_stolen_by_a_silent_ear(self):
        phone = self._phone()
        phone.role = "ears"

        async def body():
            for _ in range(10):
                self.q.put_nowait(SILENCE)
            await asyncio.sleep(0.2)
            self.assertEqual(phone.role, "ears")
            self.assertEqual(self.local.role, "pending")
        await self._drain_while(body)


if __name__ == "__main__":
    unittest.main()


class AStalePinSilencesTheRoomTests(unittest.TestCase):
    """`mic_device` pointed at "burse-stage", which nothing connects under.

    microle.holder deliberately gives the microphone to nobody when the pin
    names a device that is not here, so every time BurseStage stopped
    borrowing (its window covered, which happens constantly on a laptop) the
    room went completely deaf with a working microphone in it, and said
    nothing about it.
    """

    def test_a_pin_that_names_nobody_gives_the_room_to_nobody(self) -> None:
        from homectl import microle
        here = [{"id": "macbook-air", "borrowing": False,
                 "ready": True, "live": True}]
        self.assertIsNone(microle.holder(here, "burse-stage"))
        self.assertEqual(microle.holder(here, ""), "macbook-air")

    def test_a_borrower_still_wins_over_the_stale_pin(self) -> None:
        # Which is why it looked fine: the appliance borrows while its window
        # is visible, and borrowing is checked before the pin.
        from homectl import microle
        here = [{"id": "macbook-air", "borrowing": True,
                 "ready": True, "live": True}]
        self.assertEqual(microle.holder(here, "burse-stage"), "macbook-air")

    def test_and_the_room_says_so_rather_than_going_quiet(self) -> None:
        import ears
        with open(ears.__file__) as f:
            self.assertIn("nobody holds the microphone: the pin names", f.read())
