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
             patch.object(ears.time, "sleep", _brief):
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
