"""The phone says when the bedroom TV app is off (2026-12-27).

Chris: "YouTube is not working." The TV app had been paused two days before
to give the Mini to a game, and nothing drew the bedroom screen. The remote
still answered "Opened YouTube" and "connected". Now a press that needs the
app says it is off and leaves the stage alone, the status says not connected
and why, and the television's own power, input and volume still work.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import server
from homectl import tvos

from tests.test_the_tv_os_remote import FakeHands


def remote(fake: FakeHands, off: bool, **more) -> tvos.Remote:
    hands = fake.hands()
    hands.app_off = lambda: off
    for name, hand in more.items():
        setattr(hands, name, hand)
    return tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "recent.json"))


class APressSaysSo(unittest.TestCase):
    def test_presses_for_the_app_are_refused_and_touch_nothing(self) -> None:
        for action in ({"type": "launch", "service": "youtube"},
                       {"type": "open", "url": "https://www.youtube.com/watch?v=9PbHCVmw7nE"},
                       {"type": "home"}, {"type": "key", "key": "enter"},
                       {"type": "media", "verb": "toggle"}):
            fake = FakeHands()
            got = remote(fake, off=True).run_all([action])
            self.assertEqual(got, {"ok": False, "error": tvos.APP_OFF + "."}, action)
            self.assertEqual(fake.calls, [], action)

    def test_the_televisions_own_keys_still_work(self) -> None:
        sent = []
        r = remote(FakeHands(), off=True,
                   tv_power=lambda on: sent.append(("power", on)) or {"ok": True},
                   volume_set=lambda level: sent.append(("level", level)) or {"ok": True, "volume": level})
        self.assertTrue(r.run_all([{"type": "volume", "level": 12}])["ok"])
        self.assertTrue(r.run_all([{"type": "key", "key": "volume_up"}])["ok"])
        self.assertIn(("level", 12), sent)
        for action in ({"type": "tv", "do": "on"}, {"type": "sleep", "minutes": 30},
                       {"type": "key", "key": "mute"}):
            self.assertFalse(tvos.needs_the_app(action), action)

    def test_with_the_app_on_nothing_changes(self) -> None:
        fake = FakeHands(open_=False)
        self.assertEqual(remote(fake, off=False).run_all([{"type": "launch", "service": "youtube"}])["message"],
                         "Opened YouTube")
        self.assertIn("show_page", [c[0] for c in fake.calls])


class TheStatusSaysSo(unittest.TestCase):
    def test_off_reads_as_not_connected_with_the_reason(self) -> None:
        s = remote(FakeHands(src="https://www.youtube.com/watch?v=9PbHCVmw7nE"), off=True).status()
        self.assertIs(s["connected"], False)
        self.assertEqual(s["why"], tvos.APP_OFF)
        self.assertIsNone(s["app"])
        self.assertIsNone(s["url"])
        self.assertIn("volume", s["features"])

    def test_on_reads_as_before(self) -> None:
        s = remote(FakeHands(), off=False).status()
        self.assertIs(s["connected"], True)
        self.assertNotIn("why", s)

    def test_the_phone_shows_the_reason(self) -> None:
        js = (Path(server.config.APP_DIR) / "web" / "remote.js").read_text()
        self.assertIn("sub = !x.connected ? (x.why || lost)", js)
        # The page that shows while nothing is on the TV: with the television
        # on, "Double tap to turn on" would send him the wrong way.
        i = js.index("function paintNote(kind) {")
        note = js[i:js.index("const hint =", i)]
        self.assertLess(note.index("noTvApp() ? (s.status.why"), note.index("'Double tap to turn on'"))
        self.assertIn("here().status?.connected === false && !tvOff();", js)
        i = js.index("function turnOnNow() {")
        self.assertLess(js.index("if (noTvApp())", i), js.index("turnOn();", i))


class TwoWitnesses(unittest.TestCase):
    def ask(self, age: float | None, code: int = 1, error: Exception | None = None) -> bool:
        with tempfile.TemporaryDirectory() as d:
            if age is not None:
                f = Path(d) / "BurseStage" / "status.json"
                f.parent.mkdir()
                f.write_text("{}")
                os.utime(f, (time.time() - age,) * 2)
            run = mock.Mock(side_effect=error, return_value=subprocess.CompletedProcess([], code))
            with mock.patch.object(server.config, "APP_DIR", Path(d)), \
                 mock.patch.object(server.subprocess, "run", run), \
                 mock.patch.dict(server._STAGE_APP, {"at": 0.0, "off": False}):
                return server._stage_app_off()

    def test_only_an_old_report_and_no_process_is_off(self) -> None:
        self.assertTrue(self.ask(60, code=1))
        self.assertFalse(self.ask(60, code=0))      # running, only slow
        self.assertFalse(self.ask(3, code=1))       # it reported just now
        self.assertFalse(self.ask(None, code=1))    # a laptop: never reported
        self.assertFalse(self.ask(60, error=subprocess.TimeoutExpired("pgrep", 2)))

    def test_the_bedroom_remote_asks_it(self) -> None:
        src = (Path(server.config.APP_DIR) / "server.py").read_text()
        self.assertIn("app_off=_stage_app_off,", src)


if __name__ == "__main__":
    unittest.main()
