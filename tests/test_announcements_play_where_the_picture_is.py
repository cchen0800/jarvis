"""Announcements play where the picture is, not on the HomePod.

Chris, 2026-09-03, on hearing "API Error: 529 Overloaded" from the HomePod:
"I thought it was reserved just really for music and not Jarvis himself."
Conversation already went to the TV (SPEECH_ROUTE=system); announcements,
which are everything nobody talks back to, still rode the AirPlay link to
the HomePod, so his voice came from two places and the raw error came from
the speaker he thought was music only.

What this file guards:

- With the system route, announce() takes the TV path even when a HomePod
  is configured, and far_status() reports no far speaker.
- A caller that names a speaker still gets that speaker.
- Without the system route nothing changes: the link is used as before.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import speech


class Sandbox(unittest.TestCase):

    def setUp(self):
        self.clip = Path(tempfile.mkdtemp()) / "clip.wav"
        self.clip.write_bytes(b"RIFF")
        for p in (mock.patch.object(speech.devmode, "faking", lambda part: False),
                  mock.patch.object(speech, "synthesize", return_value=self.clip),
                  mock.patch.object(speech, "SPEAK_FLAG",
                                    Path(tempfile.mkdtemp()) / "speaking_until"),
                  mock.patch.object(speech, "_LINKS", {}),
                  mock.patch.object(speech, "_FAR_DOWN", [False])):
            p.start()
            self.addCleanup(p.stop)
        self.tv = mock.patch.object(
            speech, "_play_system_audio",
            side_effect=lambda audio, text: {"ok": True, "speaker": "INSIGNIA-TV",
                                             "said": text}).start()
        self.addCleanup(self.tv.stop)
        self.link = mock.MagicMock()
        self.link.play.return_value = "Main Bedroom"
        p = mock.patch.object(speech, "_link", return_value=self.link)
        p.start()
        self.addCleanup(p.stop)


class WithTheSystemRoute(Sandbox):

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(speech.config.ENV, {"SPEECH_ROUTE": "system",
                                                "ANNOUNCE_SPEAKER": "Main Bedroom"})
        p.start()
        self.addCleanup(p.stop)

    def test_an_announcement_plays_on_the_tv_even_with_a_homepod_configured(self):
        out = speech.announce("Dad texted you.")
        self.assertEqual(out["speaker"], "INSIGNIA-TV")
        self.assertNotIn("via", out)
        self.tv.assert_called_once()
        self.link.play.assert_not_called()

    def test_there_is_no_far_speaker_to_report(self):
        self.assertEqual(speech.far_speaker(), "")
        self.assertEqual(speech.far_status(), {"speaker": None, "connected": False})

    def test_a_caller_that_names_a_speaker_still_gets_it(self):
        out = speech.announce("Dad texted you.", speaker="Main Bedroom")
        self.assertEqual(out["via"], "airplay")
        self.assertEqual(out["speaker"], "Main Bedroom")
        self.tv.assert_not_called()


class WithoutTheSystemRoute(Sandbox):

    def test_the_homepod_link_is_used_as_before(self):
        with mock.patch.dict(speech.config.ENV, {"ANNOUNCE_SPEAKER": "Main Bedroom"}):
            speech.config.ENV.pop("SPEECH_ROUTE", None)
            out = speech.announce("Dad texted you.")
        self.assertEqual(out["via"], "airplay")
        self.tv.assert_not_called()


if __name__ == "__main__":
    unittest.main()
