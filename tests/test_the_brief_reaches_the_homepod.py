"""Announcements ride one kept-open AirPlay link to the HomePod.

Checked on 2026-09-01: the HomePod carried nothing. The Mini's speech route
is `system`, which never touches pyatv, and every pyatv line before that paid
a network scan and a fresh connection of its own, 1 to 6 s of dead air per
sentence. `speech.announce()` opens one link to ANNOUNCE_SPEAKER and streams
each clip on it. Conversation stays on the TV path on purpose: AirPlay runs
~2 s behind and cannot be cut mid-word.

pyatv is not installed in the test venv and the bedroom must not hear the
suite, so these tests hand the link a fake pyatv and watch what it does with it.
"""
import asyncio
import inspect
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
from homectl import airplay, ambient, config, speech


class FakeConf:
    def __init__(self, name, address="192.168.1.230"):
        self.name = name
        self.address = address


class FakeAudio:
    def __init__(self):
        self.volume = 30.0
        self.set = []

    async def set_volume(self, level):
        self.set.append(level)
        self.volume = level


class FakeStream:
    def __init__(self, fail_first=0):
        self.played = []
        self.fail_first = fail_first
        self.started = None

    async def stream_file(self, path):
        if self.fail_first:
            self.fail_first -= 1
            raise ConnectionError("connection lost")
        self.started = time.time()
        self.played.append(path)


class FakeRemote:
    def __init__(self):
        self.stopped = 0

    async def stop(self):
        self.stopped += 1


class FakeATV:
    def __init__(self, fail_first=0):
        self.audio = FakeAudio()
        self.stream = FakeStream(fail_first)
        self.remote_control = FakeRemote()
        self.closed = 0

    def close(self):
        self.closed += 1
        return set()


class FakePyatv:
    def __init__(self, names=("Main Bedroom",), fail_first=0):
        self.names = names
        self.fail_first = fail_first
        self.scans = []
        self.atvs = []

    async def scan(self, loop, hosts=None, timeout=0):
        self.scans.append(hosts)
        return [FakeConf(n) for n in self.names]

    async def connect(self, conf, loop):
        atv = FakeATV(self.fail_first)
        self.fail_first = 0
        self.atvs.append(atv)
        return atv


def _clip():
    f = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    f.write(b"RIFF"); f.close()
    return Path(f.name)


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakePyatv()
        patches = [mock.patch.object(airplay, "_pyatv", return_value=self.fake),
                   mock.patch.object(airplay, "known_address", return_value=None),
                   mock.patch.object(airplay, "remember")]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        self.link = airplay.Link("Main Bedroom", volume=50.0, idle_s=60)
        self.addCleanup(self.link.close)

    def test_two_lines_share_one_connection(self):
        """The whole point: the brief's second sentence does not rescan."""
        self.link.play(_clip()); self.link.play(_clip())
        self.assertEqual(len(self.fake.atvs), 1)
        self.assertEqual(len(self.fake.scans), 1)
        self.assertEqual(len(self.fake.atvs[0].stream.played), 2)
        self.assertTrue(self.link.connected)

    def test_the_volume_is_set_once_and_restored_when_the_link_lets_go(self):
        self.link.idle_s = 0.05
        self.link.play(_clip()); self.link.play(_clip())
        atv = self.fake.atvs[0]
        self.assertEqual(atv.audio.set, [50.0], "set per line, not per link")
        for _ in range(40):
            if not self.link.connected:
                break
            time.sleep(0.05)
        self.assertFalse(self.link.connected, "the idle window never closed it")
        self.assertEqual(atv.audio.set[-1], 30.0, "Chris's level did not come back")
        self.assertEqual(atv.closed, 1)
        self.link.play(_clip())
        self.assertEqual(len(self.fake.atvs), 2, "a fresh line reopens")

    def test_a_dead_connection_is_reopened_once(self):
        """The speaker rebooted, or another sender took it. One retry."""
        self.fake.fail_first = 1
        name = self.link.play(_clip())
        self.assertEqual(name, "Main Bedroom")
        self.assertEqual(len(self.fake.atvs), 2)
        self.assertEqual(self.fake.atvs[0].closed, 1)
        self.assertEqual(len(self.fake.atvs[1].stream.played), 1)
        self.assertIn("connection lost", self.link.last_error)

    def test_a_speaker_that_is_not_there_names_what_it_saw(self):
        self.fake.names = ("Kitchen",)
        with self.assertRaises(airplay.NoSpeaker) as caught:
            self.link.play(_clip())
        self.assertIn("Kitchen", str(caught.exception))
        self.assertIsInstance(caught.exception, ValueError,
                              "callers that caught the old error still do")
        self.assertFalse(self.link.connected)

    def test_a_remembered_address_scans_one_host(self):
        with mock.patch.object(airplay, "known_address",
                               return_value="192.168.1.230"):
            self.link.play(_clip())
        self.assertEqual(self.fake.scans, [["192.168.1.230"]])

    def test_stop_cuts_the_clip_on_the_speaker(self):
        self.link.play(_clip())
        self.link.stop()
        self.assertEqual(self.fake.atvs[0].remote_control.stopped, 1)

    def test_status_is_something_health_can_show(self):
        self.link.play(_clip())
        st = self.link.status()
        self.assertTrue(st["connected"])
        self.assertEqual(st["opened"], 1)
        self.assertEqual(st["name"], "Main Bedroom")


class AnnounceTests(unittest.TestCase):
    """announce() is the door the brief, the timers and the MCP tool use."""

    def setUp(self):
        self.fake = FakePyatv()
        self.clip = _clip()
        self.flag = Path(tempfile.mkdtemp()) / "speaking_until"
        patches = [
            mock.patch.object(airplay, "_pyatv", return_value=self.fake),
            mock.patch.object(airplay, "known_address", return_value=None),
            mock.patch.object(airplay, "remember"),
            # This class tests the legacy explicit-speaker path. The machine's
            # real .env may select the system/TV route; do not let that host
            # setting silently change which branch this unit test exercises.
            mock.patch.dict(speech.config.ENV, {"ANNOUNCE_SPEAKER": "Main Bedroom",
                                                "SPEECH_ROUTE": ""}),
            mock.patch.object(speech.devmode, "faking", lambda part: False),
            mock.patch.object(speech, "synthesize", return_value=self.clip),
            mock.patch.object(speech, "SPEAK_FLAG", self.flag),
            mock.patch.object(speech, "_LINKS", {}),
            mock.patch.object(speech, "_FAR_DOWN", [False]),
        ]
        for p in patches:
            p.start(); self.addCleanup(p.stop)
        self.tv = mock.patch.object(
            speech, "_play_system_audio",
            side_effect=lambda audio, text: {"ok": True, "speaker": "INSIGNIA-TV",
                                             "said": text}).start()
        self.addCleanup(self.tv.stop)
        self.addCleanup(lambda: [l.close() for l in speech._LINKS.values()])

    def test_an_announcement_rides_the_link(self):
        out = speech.announce("Dad texted you.")
        self.assertEqual(out["via"], "airplay")
        self.assertEqual(out["speaker"], "Main Bedroom")
        self.assertEqual(self.fake.atvs[0].stream.played, [str(self.clip)])
        self.tv.assert_not_called()

    def test_the_microphone_gate_covers_the_airplay_tail(self):
        """AirPlay plays ~2 s behind; the ears stay shut for the tail."""
        before = time.time()
        speech.announce("The rent is due.")
        until = float(self.flag.read_text())
        self.assertGreater(until, before + speech.SPEAK_TAIL_S - 0.5)
        self.assertLess(until, before + speech.SPEAK_TAIL_S + 5)

    def test_a_missing_speaker_sends_the_same_clip_down_the_tv_path(self):
        self.fake.names = ("Kitchen",)
        out = speech.announce("Dad texted you.")
        self.assertEqual(out["speaker"], "INSIGNIA-TV")
        self.assertEqual(out["fell_back_from"], "Main Bedroom")
        self.assertIn("Kitchen", out["error"])
        self.tv.assert_called_once()
        self.assertEqual(self.tv.call_args.args[0], self.clip,
                         "rendered once, not paid for twice")

    def test_the_house_style_still_applies(self):
        out = speech.announce("Rent's due — pay it. Want me to open the bank?")
        self.assertNotIn("—", out["said"])
        self.assertNotIn("Want me to", out["said"])

    def test_with_no_speaker_set_announce_is_say(self):
        with mock.patch.dict(speech.config.ENV, {"ANNOUNCE_SPEAKER": ""}), \
             mock.patch.object(speech, "say", return_value={"ok": True}) as say:
            speech.announce("hello")
        say.assert_called_once()
        self.assertEqual(self.fake.scans, [])

    def test_the_dev_profile_never_scans_the_bedroom(self):
        """A laptop run is a second Jarvis on the same wifi. It must not find
        the real HomePod and speak in the room."""
        with mock.patch.object(speech.devmode, "faking", lambda part: True), \
             mock.patch.object(speech, "say", return_value={"ok": True}) as say:
            speech.announce("hello")
        say.assert_called_once()
        self.assertEqual(self.fake.scans, [])

    def test_his_name_stops_the_far_speaker_too(self):
        speech.announce("A long brief that he does not want to hear.")
        speech.stop_playback()
        self.assertEqual(self.fake.atvs[0].remote_control.stopped, 1)

    def test_health_reports_the_link(self):
        speech.announce("hello")
        st = speech.far_status()
        self.assertEqual(st["speaker"], "Main Bedroom")
        self.assertTrue(st["connected"])


class TheAnnouncersUseTheDoorTests(unittest.TestCase):
    """Conversation keeps say(); everything nobody talks back to uses announce()."""

    def test_ambient_announces(self):
        self.assertIn("speech.announce(", inspect.getsource(ambient.announce))

    def test_the_say_route_and_the_mcp_tool_announce(self):
        # Since the 2026-10-21 audit both ask first whether the room may
        # speak (tests/test_off_is_off_for_every_voice.py): /say through
        # speech.hush, the MCP tool through ambient.announce.
        import server as server_mod
        root = Path(__file__).resolve().parent.parent
        server = (root / "server.py").read_text()
        self.assertIn('"/say":      lambda q, b: _say(b),', server)
        self.assertIn("speech.announce(", inspect.getsource(server_mod._say))
        self.assertIn("speech.announce(text)", server)   # the wake opener
        self.assertIn("ambient.announce(text, signal=\"\", speaker=speaker, volume=volume)",
                      (root / "mcp_server.py").read_text())
        self.assertIn("speech.announce(a.text", (root / "cli.py").read_text())

    def test_answers_keep_the_fast_path(self):
        """ask() is a question he is waiting on; it stays off AirPlay."""
        root = Path(__file__).resolve().parent.parent
        server = (root / "server.py").read_text()
        i = server.index("def _ask_route(")
        j = server.index("\ndef ", i + 10)
        self.assertNotIn("announce(", server[i:j])


if __name__ == "__main__":
    unittest.main()
