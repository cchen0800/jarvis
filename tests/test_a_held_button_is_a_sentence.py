"""Hold the button, say the thing, let go, and Jarvis answers.

Chris asked for this on 2026-09-08 alongside the room-microphone switch, and
the two are one feature: with the camera's microphone off, nothing in the
bedroom is listening, and this button is the way in. It has to work from
anywhere, so the clip goes over HTTP through the one public door rather than
over the ear's websocket, which is on Tailscale only.

The daemon that answers HTTP has no speech model. ears.py keeps Parakeet warm
all day, so the clip goes there and comes back as a sentence.
"""
from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

import numpy as np

from tests import support  # dev profile before any actuator import  # noqa: F401
from homectl import listen

import ears

TALKING = (np.sin(np.arange(16000) * 0.31) * 6000).astype(np.int16).tobytes()


class TheClipIsChecked(unittest.TestCase):
    """Before anything is sent anywhere."""

    def test_a_tap_is_not_a_sentence(self) -> None:
        """And it says so, because a silent no reads as a broken microphone."""
        with self.assertRaises(listen.NotHeard) as caught:
            listen.transcribe(TALKING[:400])
        self.assertIn("hold the button", str(caught.exception).lower())

    def test_a_long_clip_is_cut_rather_than_refused(self) -> None:
        """Chris rambling is not an error. Take the first thirty seconds."""
        sent = {}

        async def stub(pcm, timeout):
            sent["seconds"] = len(pcm) / 2 / listen.RATE
            return "fine"

        with mock.patch.object(listen, "_ask_the_ear", stub):
            self.assertEqual(listen.transcribe(TALKING * 90), "fine")
        self.assertAlmostEqual(sent["seconds"], listen.MAX_S, places=3)

    def test_a_dead_ear_says_which_port_is_not_answering(self) -> None:
        """The one failure here with a fix attached, so it names the fix."""
        with mock.patch.object(listen, "_ask_the_ear",
                               mock.Mock(side_effect=OSError("refused"))):
            with self.assertRaises(listen.NotHeard) as caught:
                listen.transcribe(TALKING)
        self.assertIn(str(listen.PORT), str(caught.exception))


class _Ear:
    """ears.py, pretended: one websocket that answers a transcription ask."""

    def __init__(self, reply: dict) -> None:
        self.reply = reply
        self.hellos: list[dict] = []
        self.clips: list[str] = []

    async def handle(self, ws) -> None:
        async for msg in ws:
            payload = json.loads(msg)
            if "hello" in payload:
                self.hellos.append(payload["hello"])
            elif "stt" in payload:
                self.clips.append(payload["stt"])
                await ws.send(json.dumps(self.reply))


class TheClipReachesTheEar(unittest.IsolatedAsyncioTestCase):
    """Over a real socket, against a stand-in for ears.py."""

    async def _talk_to(self, ear: _Ear, pcm: bytes = TALKING) -> str:
        import websockets

        async with websockets.serve(ear.handle, "127.0.0.1", 0) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            with mock.patch.object(listen, "URL", f"ws://127.0.0.1:{port}"):
                return await listen._ask_the_ear(pcm, timeout=5)

    async def test_the_words_come_back(self) -> None:
        ear = _Ear({"stt_text": "  turn the lights off  "})
        self.assertEqual(await self._talk_to(ear), "turn the lights off")
        self.assertEqual(len(ear.clips), 1)

    async def test_the_relay_says_it_is_not_a_microphone(self) -> None:
        """The bug this flag exists to stop.

        Without `listens: false` this socket sits in the microphone
        arbitration as a phone that has just connected and not yet sent a
        frame, which is exactly the shape that wins the room during its grace
        window. Every press of the button would take the room's ear away for
        twelve seconds.
        """
        ear = _Ear({"stt_text": "hello"})
        await self._talk_to(ear)
        self.assertIs(ear.hellos[0]["listens"], False)

    async def test_a_refusal_is_repeated_word_for_word(self) -> None:
        """The ear writes these for Chris. Do not rewrite them on the way."""
        ear = _Ear({"stt_error": "the transcriber is still loading"})
        with self.assertRaises(listen.NotHeard) as caught:
            await self._talk_to(ear)
        self.assertEqual(str(caught.exception),
                         "the transcriber is still loading")


class _Socket:
    """A phone's websocket, pretended, keeping what was sent to it."""

    remote_address = ("127.0.0.1", 5000)

    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, msg) -> None:
        self.sent.append(json.loads(msg))


class TheEarTranscribesTheClip(unittest.IsolatedAsyncioTestCase):
    """The other end: what ears.py does with a clip somebody else recorded."""

    def setUp(self) -> None:
        self.ws = _Socket()
        self.session = ears.Session(ws=self.ws)

    def _brain(self, text="the lights are off", ready=True):
        brain = mock.Mock()
        brain.ready.return_value = ready
        brain.transcribe = mock.AsyncMock(return_value=text)
        brain.wake = mock.Mock()
        return brain

    async def test_a_clip_becomes_words(self) -> None:
        import base64
        brain = self._brain()
        with mock.patch.object(ears, "BRAIN", brain):
            await self.session.transcribe_clip(
                base64.b64encode(TALKING).decode())
        self.assertEqual(self.ws.sent[-1]["stt_text"], "the lights are off")

    async def test_the_clip_is_never_scored_for_the_wake_word(self) -> None:
        """It is not room audio. Somebody held a button and said a sentence.

        Scoring it would wake him on the word inside his own question, and
        fingerprinting it would teach the voice roster that a phone is a
        second person standing in the bedroom.
        """
        import base64
        brain = self._brain()
        with mock.patch.object(ears, "BRAIN", brain):
            await self.session.transcribe_clip(
                base64.b64encode(TALKING).decode())
        brain.wake.predict.assert_not_called()

    async def test_rubbish_is_answered_with_a_reason(self) -> None:
        with mock.patch.object(ears, "BRAIN", self._brain()):
            await self.session.transcribe_clip("this is not base64 at all!!")
        self.assertIn("stt_error", self.ws.sent[-1])

    async def test_a_loading_transcriber_says_so(self) -> None:
        """A restart leaves Parakeet loading for seconds. Silence here sends
        Chris to look at the microphone instead of at the clock."""
        import base64
        with mock.patch.object(ears, "BRAIN", self._brain(ready=False)):
            await self.session.transcribe_clip(
                base64.b64encode(TALKING).decode())
        self.assertIn("loading", self.ws.sent[-1]["stt_error"])


class TheRelayStaysOutOfTheArbitration(unittest.IsolatedAsyncioTestCase):
    """A socket that is not offering a microphone cannot hold one."""

    async def test_a_client_that_does_not_listen_is_not_a_claim(self) -> None:
        relay = ears.Session(ws=_Socket())
        phone = ears.Session(ws=_Socket())
        ears._SESSIONS.extend([relay, phone])
        try:
            await relay.hello({"id": "hold-to-talk", "name": "hold to talk",
                               "listens": False})
            await phone.hello({"id": "phone", "name": "iPhone"})
            claimed = [c["id"] for c in ears._claims()]
        finally:
            for s in (relay, phone):
                if s in ears._SESSIONS:
                    ears._SESSIONS.remove(s)
        self.assertEqual(claimed, ["phone"])

    async def test_an_ordinary_phone_still_claims(self) -> None:
        """The default has to stay True: every page that ever connected here
        was a microphone and none of them says so."""
        phone = ears.Session(ws=_Socket())
        self.assertTrue(phone.listens)


if __name__ == "__main__":
    unittest.main()
