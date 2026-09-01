"""A deploy must not wipe the screen, and a drawn screen must be provable.

Two audit findings, one file. Stage state lived only in server memory, so
every push wiped whatever page Chris was reading and reset the version
counter, which also left every long-polling client blocked for a full
timeout. And nothing could prove a named screen actually rendered: the
appliance's report covers the window and the panel, so "Systems is up"
could be believed while the TV showed the face.

Now every change is written to var/stage.json and restored at boot, and the
page acks every version it draws so /tv/report can compare claim to fact.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import config, stage


class PersistenceTests(unittest.TestCase):
    def test_every_show_lands_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(stage, "_SAVE", Path(td) / "stage.json"):
                out = stage.show("text", {"title": "Hello"})
                saved = json.loads((Path(td) / "stage.json").read_text())
        self.assertEqual(saved["kind"], "text")
        self.assertEqual(saved["version"], out["version"])
        self.assertNotIn("act", saved)
        self.assertNotIn("mark", saved)

    def test_a_restart_puts_the_screen_back(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            save = Path(td) / "stage.json"
            save.write_text(json.dumps({
                "version": 941, "kind": "panel",
                "payload": {"src": "https://example.com/keep-me"},
                "at": time.time(), "expires_at": None}))
            before = dict(stage._STATE)
            try:
                with mock.patch.object(stage, "_SAVE", save), \
                     mock.patch.dict(stage.config.ENV,
                                     {"JARVIS_PROFILE": "prod"}):
                    stage._restore()
                    got = stage.state()
                self.assertEqual(got["kind"], "panel")
                self.assertEqual(got["payload"]["src"],
                                 "https://example.com/keep-me")
                # The version continues rather than resetting to 1: a client
                # holding since=941 must not block for a whole poll timeout.
                self.assertEqual(got["version"], 941)
            finally:
                stage._STATE.clear()
                stage._STATE.update(before)

    def test_dev_runs_start_fresh(self) -> None:
        """The tests and dev.sh must never inherit yesterday's screen."""
        with tempfile.TemporaryDirectory() as td:
            save = Path(td) / "stage.json"
            save.write_text(json.dumps({"version": 500, "kind": "black",
                                        "payload": {}, "at": 0,
                                        "expires_at": None}))
            before = dict(stage._STATE)
            try:
                with mock.patch.object(stage, "_SAVE", save):
                    stage._restore()   # profile is dev here
                self.assertEqual(stage._STATE["version"], before["version"])
            finally:
                stage._STATE.clear()
                stage._STATE.update(before)

    def test_a_torn_save_is_survived(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            save = Path(td) / "stage.json"
            save.write_text('{"version": 9, "ki')
            before = dict(stage._STATE)
            try:
                with mock.patch.object(stage, "_SAVE", save), \
                     mock.patch.dict(stage.config.ENV,
                                     {"JARVIS_PROFILE": "prod"}):
                    stage._restore()
                self.assertEqual(stage._STATE["version"], before["version"])
            finally:
                stage._STATE.clear()
                stage._STATE.update(before)


class AckTests(unittest.TestCase):
    """The page proves what it drew; the report checks the claim."""

    def setUp(self) -> None:
        stage._ACK.clear()

    def tearDown(self) -> None:
        stage._ACK.clear()

    def test_the_ack_round_trip(self) -> None:
        stage.ack({"version": 12, "kind": "os", "screen": "systems"})
        got = stage.last_ack()
        self.assertEqual(got["version"], 12)
        self.assertEqual(got["screen"], "systems")
        self.assertTrue(got["ok"])

    def test_a_confirmed_version_reads_as_drawn(self) -> None:
        want = stage.show("text", {"title": "Hi"})
        stage.ack({"version": want["version"], "kind": "text", "screen": "text"})
        row = server._page_drawn({})
        self.assertTrue(row["drawn"])

    def test_silence_right_after_a_publish_is_not_a_failure(self) -> None:
        """A page needs a moment to draw before its silence means anything."""
        stage.show("text", {"title": "Hi"})
        row = server._page_drawn({})
        self.assertIsNone(row["drawn"])

    def test_a_stale_ack_reads_as_not_drawn(self) -> None:
        want = stage.show("text", {"title": "Hi"})
        stage.ack({"version": want["version"] - 5, "kind": "os"})
        with mock.patch.object(stage, "_STATE",
                               dict(stage._STATE, at=time.time() - 30)):
            row = server._page_drawn({})
        self.assertFalse(row["drawn"])
        self.assertIn("no page confirmed", row["why_page"])

    def test_a_page_that_says_it_failed_is_believed(self) -> None:
        want = stage.show("text", {"title": "Hi"})
        stage.ack({"version": want["version"], "kind": "text",
                   "ok": False, "why": "render threw"})
        row = server._page_drawn({})
        self.assertFalse(row["drawn"])
        self.assertEqual(row["why_page"], "render threw")

    def test_the_route_is_registered(self) -> None:
        self.assertIn("/stage/ack", server.ROUTES["POST"])


class ThePhotographTests(unittest.TestCase):
    """The stage photographs itself, and `/stage/shot` serves that exact file.

    Two names for one file is how a picture and the report beside it drift
    apart, in two languages that no compiler checks against each other. The
    app writes `shot.jpg` next to `status.json`; the route reads `shot.jpg`
    next to `status.json`. If either side is renamed, this says so rather than
    the eye quietly going blind and reporting 404 forever.
    """

    def swift(self, name: str) -> str:
        return (config.APP_DIR / "BurseStage" / "Sources" / "BurseStage"
                / name).read_text()

    def test_the_app_writes_the_name_the_route_reads(self) -> None:
        self.assertIn('"shot.jpg"', self.swift("Snapshot.swift"))
        self.assertIn('"/stage/shot"', (config.APP_DIR / "server.py").read_text())
        self.assertIn('"BurseStage" / "shot.jpg"',
                      (config.APP_DIR / "server.py").read_text())

    def test_the_picture_lands_beside_the_report(self) -> None:
        """Both default to BURSE_REPORT_DIR, so they cannot land apart."""
        for name in ("Snapshot.swift", "Reporter.swift"):
            self.assertIn('BURSE_REPORT_DIR', self.swift(name))

    def test_the_route_is_not_in_the_table(self) -> None:
        """It answers with bytes, so it runs before the JSON dispatch."""
        self.assertNotIn("/stage/shot", server.ROUTES.get("GET", {}))


if __name__ == "__main__":
    unittest.main()
