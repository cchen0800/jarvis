"""Agents speak on the intercom (POST /fx/say, homectl/fx.py).

Chris, 2026-12-09, about Muse behind the agent door: "can it speak for me,
can we give it a voice?" He picked Jarvis's own voice, not a copy of his.

What these hold. The words are checked before any speech is made. The room
renders the line in Jarvis's voice and sends it the way a phone clip goes, so
every rule of the intercom still applies: the chime, each TV answering for
itself, silence refused. The rendered file never stays on disk. A guest,
another website and a stranger on the Wi-Fi get nothing.
"""
from __future__ import annotations

import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import fx
from tests.test_the_intercom_and_the_effects import AARON, CHRIS, request


def rendered(seconds: float = 1.0, rate: int = 24000, amp: int = 9000) -> Path:
    """A stand-in for what speech.synthesize writes: a 220 Hz tone at 24 kHz,
    the rate ElevenLabs sends."""
    path = Path(tempfile.mkstemp(suffix=".wav", prefix="test-say-")[1])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * 220 * i / rate)))
                               for i in range(int(rate * seconds))))
    return path


class TheWordsTests(unittest.TestCase):
    def test_spaces_are_tidied(self) -> None:
        self.assertEqual(fx.spoken("  Dinner   is\nready "), "Dinner is ready")

    def test_nothing_to_say_is_refused(self) -> None:
        for text in ("", "   ", None, 5):
            with self.assertRaises(ValueError):
                fx.spoken(text)

    def test_too_long_is_refused(self) -> None:
        fx.spoken("x" * fx.SAY_TEXT)
        with self.assertRaises(ValueError):
            fx.spoken("x" * (fx.SAY_TEXT + 1))


class TheSoundTests(unittest.TestCase):
    def test_speech_becomes_a_phone_clip(self) -> None:
        path = rendered(1.0)
        try:
            pcm = fx.pcm_from(path)
        finally:
            path.unlink()
        self.assertAlmostEqual(len(pcm) / 2 / fx.RATE, 1.0, delta=0.05)
        self.assertGreater(fx.measure(pcm)["peak"], fx.QUIET_PEAK)


class SpeakTests(unittest.TestCase):
    def setUp(self) -> None:
        self.files: list[Path] = []
        self.sent: list[tuple] = []

        def synth(text, *a, **k):
            path = rendered(1.2)
            self.files.append(path)
            return path

        def send(pcm, to, voice):
            fx.measure(pcm)                     # the intercom's own check
            self.sent.append((len(pcm), to, voice))
            return {"ok": True, "message": "On the bedroom TV."}

        for p in (patch.object(server.speech, "synthesize", side_effect=synth),
                  patch.object(server, "_intercom_send", side_effect=send)):
            p.start()
            self.addCleanup(p.stop)

    def test_a_line_goes_out_as_a_clip(self) -> None:
        out = server._intercom_say({"to": "bedroom", "text": "Dinner is ready"})
        self.assertEqual(out["message"], "On the bedroom TV.")
        server.speech.synthesize.assert_called_once_with("Dinner is ready")
        size, to, voice = self.sent[0]
        self.assertEqual((to, voice), ("bedroom", "normal"))
        self.assertAlmostEqual(size / 2 / fx.RATE, 1.2, delta=0.05)

    def test_the_rendered_file_is_gone_after(self) -> None:
        server._intercom_say({"to": "both", "text": "Hi", "voice": "robot"})
        self.assertEqual(self.sent[0][1:], ("both", "robot"))
        self.assertFalse(self.files[0].exists())

    def test_a_bad_room_voice_or_line_makes_no_speech(self) -> None:
        for body in ({"to": "garage", "text": "Hi"}, {"to": "bedroom", "text": ""},
                     {"to": "bedroom", "text": "Hi", "voice": "whisper"},
                     {"to": "bedroom", "text": "x" * (fx.SAY_TEXT + 1)}):
            with self.assertRaises(ValueError, msg=str(body)):
                server._intercom_say(body)
        server.speech.synthesize.assert_not_called()
        self.assertEqual(self.sent, [])


class TheDoorTests(unittest.TestCase):
    def setUp(self) -> None:
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "_intercom_say", return_value={"ok": True, "message": "On both TVs."})):
            p.start()
            self.addCleanup(p.stop)
        self.door = {"X-Forwarded-For": "203.0.113.9", server.SSO_HEADER: CHRIS}
        self.body = b'{"to":"both","text":"Dinner is ready"}'

    def test_the_machine_itself_may_ask(self) -> None:
        # The agent door runs on the Mini and calls the room on loopback.
        with patch.object(server, "TOKEN", ""):
            status, out = request("POST", "/fx/say", self.body)
        self.assertEqual((status, out["message"]), (200, "On both TVs."))

    def test_another_website_cannot_use_his_login(self) -> None:
        status, _ = request("POST", "/fx/say", self.body, self.door)
        self.assertEqual(status, 403)
        server._intercom_say.assert_not_called()

    def test_a_guest_gets_nothing(self) -> None:
        guest = dict(self.door, **{server.SSO_HEADER: AARON, "X-Jarvis-Remote": "1"})
        status, _ = request("POST", "/fx/say", self.body, guest)
        self.assertEqual(status, 401)
        server._intercom_say.assert_not_called()

    def test_a_stranger_on_the_wifi_gets_nothing(self) -> None:
        with patch.object(server, "TOKEN", "the-real-token"):
            status, _ = request("POST", "/fx/say", self.body, peer="192.168.1.77")
        self.assertEqual(status, 401)
        server._intercom_say.assert_not_called()


if __name__ == "__main__":
    unittest.main()
