"""Teams on the bedroom TV, for calls and chat.

Chris, 2026-10-29: "Is it possible to add Teams as an app on the TV? I want
to be able to take calls on the TV. And you know, chat people." Then "Build
it": Teams on the app list, the camera and the microphone for Teams only, and
the camera recorder paused while a call has the camera.

- Teams is the bedroom's only. The living room is shared.
- Teams moves to other addresses by itself. A page there is still Teams, or
  a second tap on its tile reloads the page and ends the call.
- The StreamCam opens for one program at a time. The TV app writes
  var/cam/call before Teams gets the camera, and guard.py stops while the
  file is fresh. A stale file is a call that ended without saying so.
- A call is not idle: the server's idle clock leaves the app alone.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
import guard
import server
from homectl import stage, tvos
from tests.test_the_tv_os_remote import FakeHands, remote

ROOT = Path(__file__).resolve().parents[1]
CALLS = (ROOT / "BurseStage" / "Sources" / "BurseStage" / "Calls.swift").read_text()
PANEL = (ROOT / "BurseStage" / "Sources" / "BurseStage" / "BrowserPanel.swift").read_text()
JS = (ROOT / "web" / "remote.js").read_text()
CATALOG = (ROOT / "livingroom" / "catalog.mjs").read_text()


class TeamsIsTheBedroomsAppTests(unittest.TestCase):
    def test_teams_is_on_the_list_for_the_bedroom_only(self) -> None:
        teams = tvos.BY_ID["teams"]
        self.assertEqual(teams["rooms"], ["bedroom"])
        self.assertEqual(teams["group"], "calls")
        self.assertTrue((ROOT / "livingroom" / "public" / "logos" / "teams.svg").is_file())

    def test_the_phone_is_told_which_room_has_it(self) -> None:
        with mock.patch.object(server, "_tvos", side_effect=RuntimeError("no stage")):
            apps = {a["id"]: a for a in json.loads(server._remote_boot())["apps"]}
        self.assertEqual(apps["teams"]["rooms"], ["bedroom"])
        self.assertNotIn("rooms", apps["youtube"])

    def test_the_phone_and_the_living_room_leave_it_out_there(self) -> None:
        self.assertIn("const inRoom = (a, r = room) => !a.rooms || a.rooms.includes(r.key);", JS)
        self.assertIn("APPS.filter(a => a.group === g.id && inRoom(a))", JS)
        self.assertIn("'All ' + APPS.filter(a => inRoom(a)).length", JS)
        self.assertIn("APPS.filter(a => inRoom(a, sceneRoom))", JS)
        self.assertIn("shared.apps.filter(s=>!s.rooms || s.rooms.includes('living'))", CATALOG)


class EveryTeamsAddressIsTeamsTests(unittest.TestCase):
    def test_its_other_addresses_are_still_teams(self) -> None:
        for url in ("https://teams.microsoft.com/v2/", "https://teams.cloud.microsoft/v2/",
                    "https://teams.live.com/v2/"):
            with self.subTest(url=url):
                self.assertEqual(tvos.app_for(url), "teams")

    def test_a_lookalike_is_not(self) -> None:
        for url in ("https://teams.microsoft.com.example.net/", "https://evilteams.cloud.microsoft.example/",
                    "https://notteams.live.com/"):
            with self.subTest(url=url):
                self.assertIsNone(tvos.app_for(url))

    def test_a_second_tap_on_teams_mid_call_reloads_nothing(self) -> None:
        fake = FakeHands(src="https://teams.cloud.microsoft/v2/?meeting=1", title="Call | Teams")
        out = remote(fake).run_all([{"type": "launch", "service": "teams"}])
        self.assertTrue(out["ok"], out)
        self.assertNotIn("show_page", [c[0] for c in fake.calls])

    def test_the_tv_app_lets_the_same_sites_have_the_camera(self) -> None:
        listed = re.search(r'static let sites = \[([^\]]*)\]', CALLS).group(1)
        sites = re.findall(r'"([^"]+)"', listed)
        teams = tvos.BY_ID["teams"]
        self.assertEqual(sorted(sites), sorted([teams["url"].split("/")[2], *teams["hosts"]]))


class TheTvAppGuardsTheCameraTests(unittest.TestCase):
    """Read off the Swift source: the TV app has no test target."""

    def test_every_other_site_is_refused(self) -> None:
        self.assertIn("requestMediaCapturePermissionFor origin", PANEL)
        self.assertIn("calls.decide(origin: origin, type: type, decisionHandler)", PANEL)
        body = CALLS[CALLS.index("guard Self.isCallSite(URL(string:"):]
        self.assertLess(body.index("answer(.deny)"), body.index("answer(.grant)"))
        self.assertIn('url.scheme == "https"', CALLS)

    def test_teams_waits_for_the_recorder_before_the_camera(self) -> None:
        body = CALLS[CALLS.index("func decide("):CALLS.index("func leave(")]
        self.assertLess(body.index("pauseRecorder()"), body.index("waitForRecorder("))
        self.assertLess(body.index("waitForRecorder("), body.rindex("answer(.grant)"))

    def test_home_mutes_a_call_and_teams_brings_it_back(self) -> None:
        self.assertRegex(PANEL, r"isShowing = false\n\s+calls\.leave\(\)")
        self.assertIn("|| calls.live && Calls.isCallSite(web.url) && Calls.isCallSite(url)", PANEL)
        self.assertIn("calls.back()", PANEL)


class TheRecorderLendsTheCameraTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for patch in (mock.patch.object(guard, "CALL_FILE", self.root / "call"),
                      mock.patch.object(guard, "OFF_FILE", self.root / "off")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_no_call_file_is_no_call(self) -> None:
        self.assertFalse(guard.on_call())
        self.assertTrue(guard.Recorder().wanted())

    def test_a_fresh_call_file_stops_the_recording(self) -> None:
        (self.root / "call").write_text("2026-10-29T20:00:00Z\n")
        self.assertTrue(guard.on_call())
        self.assertFalse(guard.Recorder().wanted())

    def test_a_stale_call_file_is_a_call_that_ended(self) -> None:
        call = self.root / "call"
        call.write_text("x")
        old = time.time() - guard.CALL_FRESH_S - 5
        os.utime(call, (old, old))
        self.assertFalse(guard.on_call())
        self.assertTrue(guard.Recorder().wanted())

    def test_the_tv_app_writes_it_well_inside_the_window(self) -> None:
        every = float(re.search(r"static let writeEvery: TimeInterval = (\d+)", CALLS).group(1))
        self.assertLessEqual(every * 3, guard.CALL_FRESH_S)

    def test_a_call_stops_a_running_recorder_and_says_why(self) -> None:
        (self.root / "call").write_text("x")
        rec = guard.Recorder()
        rec.proc = mock.Mock(pid=4321, poll=lambda: None)
        with mock.patch.object(guard, "ended", return_value="stopped") as ended, \
             mock.patch.object(guard, "log") as log:
            rec.poll()
        ended.assert_called_once()
        self.assertIsNone(rec.proc)
        self.assertIn("a call on the TV has the camera", " ".join(str(c) for c in log.call_args_list))


class ACallIsNotIdleTests(unittest.TestCase):
    def report(self, **row) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "BurseStage").mkdir()
        (Path(tmp.name) / "BurseStage" / "status.json").write_text(json.dumps(row))
        patch = mock.patch.object(server.config, "APP_DIR", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)
        return Path(tmp.name)

    def test_the_idle_clock_leaves_a_call_alone(self) -> None:
        self.report(at=time.time(), call={"since": 1, "camera": "on", "microphone": "on"})
        with mock.patch.object(stage, "expired", lambda now=None: True), \
             mock.patch.object(stage, "busy", lambda: False), \
             mock.patch.object(server, "_pilot_is_working", lambda: False), \
             mock.patch.object(stage, "hold") as hold, \
             mock.patch.object(server, "_stage_home") as home:
            self.assertEqual(server._sweep_once(), "call")
        hold.assert_called_once()
        home.assert_not_called()

    def test_an_old_report_of_a_call_does_not_hold_the_screen(self) -> None:
        self.report(at=time.time() - 60, call={"since": 1})
        self.assertFalse(server._on_a_call())

    def test_no_call_in_the_report_is_no_call(self) -> None:
        self.report(at=time.time())
        self.assertFalse(server._on_a_call())


if __name__ == "__main__":
    unittest.main()
