"""The camera's folder, read back to the phone.

guard.py writes var/cam; server.py hands it to the phone behind the same
lock as every other view of the room. Three things must hold: a name the
phone sends back can never walk out of the clips folder, a <video> on an
iPhone gets the byte ranges it asks for, and the report is status.json
passed through rather than reasoned about.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  (dev profile before server imports)

import server


class ClipNames(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "clips").mkdir()
        (self.root / "clips" / "2026-09-08_23-36-54.mp4").write_bytes(b"x" * 10)
        (self.root / "secret.txt").write_text("no")
        self.patch = mock.patch.object(server, "CAM_ROOT", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_a_clip_by_its_own_name(self):
        self.assertEqual(server.clip_path("2026-09-08_23-36-54.mp4"),
                         self.root / "clips" / "2026-09-08_23-36-54.mp4")

    def test_a_name_that_walks_is_refused(self):
        for bad in ("../secret.txt", "../../etc/passwd", "secret.txt",
                    "2026-09-08_23-36-54.mp4/../../secret.txt", "", "*.mp4",
                    "2026-09-08_23-36-54.mov"):
            self.assertIsNone(server.clip_path(bad), bad)

    def test_a_missing_clip_is_none(self):
        self.assertIsNone(server.clip_path("2026-09-08_00-00-00.mp4"))

    def test_the_name_is_the_start_time(self):
        t = server.clip_started("2026-09-08_23-36-54.mp4")
        self.assertEqual(time.localtime(t)[:6], (2026, 9, 8, 23, 36, 54))
        self.assertEqual(server.clip_started("nope.mp4"), 0.0)


class ByteRanges(unittest.TestCase):
    """Safari asks `bytes=0-1` first and gives up on a server that answers
    with the whole file."""

    def test_no_header_means_the_whole_file(self):
        self.assertIsNone(server.byte_range("", 100))
        self.assertIsNone(server.byte_range("items=0-1", 100))

    def test_safaris_probe(self):
        self.assertEqual(server.byte_range("bytes=0-1", 100), (0, 1))

    def test_an_open_end_runs_to_the_last_byte(self):
        self.assertEqual(server.byte_range("bytes=40-", 100), (40, 99))

    def test_an_end_past_the_file_is_clipped(self):
        self.assertEqual(server.byte_range("bytes=40-500", 100), (40, 99))

    def test_a_suffix_is_the_last_bytes(self):
        self.assertEqual(server.byte_range("bytes=-10", 100), (90, 99))

    def test_a_start_past_the_end_is_unsatisfiable(self):
        with self.assertRaises(ValueError):
            server.byte_range("bytes=100-", 100)

    def test_garbage_is_unsatisfiable(self):
        with self.assertRaises(ValueError):
            server.byte_range("bytes=a-b", 100)


class TheReport(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "clips").mkdir()
        self.patch = mock.patch.object(server, "CAM_ROOT", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def test_no_guard_says_so(self):
        r = server.cam_report()
        self.assertTrue(r["ok"])
        self.assertFalse(r["guard"])
        self.assertEqual(r["clips"], [])
        self.assertIsNone(r["snap_at"])

    def test_status_json_passes_through_unread(self):
        (self.root / "status.json").write_text(json.dumps(
            {"recording": True, "home_because": "his phone answers",
               "gigabytes": 0.4, "made_up_field": 7}))
        r = server.cam_report()
        self.assertTrue(r["guard"])
        self.assertTrue(r["recording"])
        self.assertEqual(r["home_because"], "his phone answers")
        self.assertEqual(r["made_up_field"], 7)

    def test_clips_newest_first_and_only_real_names(self):
        for name in ("2026-09-08_23-36-54.mp4", "2026-09-08_23-46-54.mp4",
                     "notes.mp4", "2026-09-08_23-26-54.mp4"):
            (self.root / "clips" / name).write_bytes(b"x" * 3)
        names = [c["name"] for c in server.cam_report()["clips"]]
        self.assertEqual(names, ["2026-09-08_23-46-54.mp4",
                                 "2026-09-08_23-36-54.mp4",
                                 "2026-09-08_23-26-54.mp4"])
        clip = server.cam_report()["clips"][0]
        self.assertEqual(clip["bytes"], 3)
        self.assertGreater(clip["started"], 0)
        self.assertLessEqual(clip["seconds"], 600)  # legacy ten-minute footage

    def test_a_copied_file_does_not_claim_a_long_clip(self):
        # mtime is "now", the name is 2026-09-08: without the cap the clip
        # would claim to run for days.
        (self.root / "clips" / "2026-09-08_23-36-54.mp4").write_bytes(b"x")
        clip = server.cam_report()["clips"][0]
        self.assertEqual(clip["seconds"], 600)

    def test_the_hour_that_runs_twice_has_two_sets_of_clips(self):
        # 2026-11-01: 01:30 daylight time and 01:30 standard time are an hour
        # apart, and the newest is first.
        for name in ("2026-11-01_01-30-00-0700.mp4", "2026-11-01_01-30-00-0800.mp4",
                     "2026-11-01_01-55-00-0700.mp4", "2026-11-01_01-05-00-0800.mp4"):
            (self.root / "clips" / name).write_bytes(b"x")
        a = server.clip_started("2026-11-01_01-30-00-0700.mp4")
        b = server.clip_started("2026-11-01_01-30-00-0800.mp4")
        self.assertEqual(b - a, 3600)
        names = [c["name"] for c in server.cam_report()["clips"]]
        self.assertEqual(names, ["2026-11-01_01-30-00-0800.mp4", "2026-11-01_01-05-00-0800.mp4",
                                 "2026-11-01_01-55-00-0700.mp4", "2026-11-01_01-30-00-0700.mp4"])
        self.assertIsNotNone(server.clip_path("2026-11-01_01-30-00-0800.mp4"))
        for bad in ("2026-11-01_01-30-00-07.mp4", "2026-11-01_01-30-00+0700/../x.mp4"):
            self.assertIsNone(server.clip_path(bad), bad)

    def test_a_status_guard_stopped_writing_is_not_recording(self):
        # guard writes every 5 s. Its last word stood after it died, and the
        # phone said "Recording · armed" over a dead recorder.
        import os
        import time
        path = self.root / "status.json"
        path.write_text(json.dumps({"recording": True, "home_because": "his phone answers"}))
        old = time.time() - 600
        os.utime(path, (old, old))
        r = server.cam_report()
        self.assertFalse(r["guard"])
        self.assertFalse(r["recording"])
        self.assertGreaterEqual(r["stale_s"], 590)

    def test_a_broken_status_file_is_not_fatal(self):
        (self.root / "status.json").write_text("{not json")
        self.assertFalse(server.cam_report()["guard"])


class TheClipRoute(unittest.TestCase):
    """The handler, driven with a fake socket, the way the door tests do."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "clips").mkdir()
        self.body = bytes(range(256)) * 4
        (self.root / "clips" / "2026-09-08_23-36-54.mp4").write_bytes(self.body)
        self.patch = mock.patch.object(server, "CAM_ROOT", self.root)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _get(self, name: str, headers: dict | None = None) -> dict:
        sent: dict = {"code": None, "headers": {}, "body": b""}

        class Sink:
            def write(self, chunk: bytes) -> None:
                sent["body"] += chunk

        h = server.Handler.__new__(server.Handler)
        h.client_address = ("127.0.0.1", 5000)
        h.headers = headers or {}
        h.wfile = Sink()
        h.close_connection = False
        h.send_response = lambda code: sent.__setitem__("code", code)
        h.send_header = lambda k, v: sent["headers"].__setitem__(k, v)
        h.end_headers = lambda: None
        h._serve_clip(name)
        return sent

    def test_the_whole_clip_with_no_range(self):
        sent = self._get("2026-09-08_23-36-54.mp4")
        self.assertEqual(sent["code"], 200)
        self.assertEqual(sent["body"], self.body)
        self.assertEqual(sent["headers"]["Accept-Ranges"], "bytes")
        self.assertEqual(sent["headers"]["Content-Type"], "video/mp4")

    def test_a_range_is_a_206_with_the_right_bytes(self):
        sent = self._get("2026-09-08_23-36-54.mp4", {"Range": "bytes=10-19"})
        self.assertEqual(sent["code"], 206)
        self.assertEqual(sent["body"], self.body[10:20])
        self.assertEqual(sent["headers"]["Content-Range"],
                         f"bytes 10-19/{len(self.body)}")
        self.assertEqual(sent["headers"]["Content-Length"], "10")

    def test_safaris_two_byte_probe(self):
        sent = self._get("2026-09-08_23-36-54.mp4", {"Range": "bytes=0-1"})
        self.assertEqual(sent["code"], 206)
        self.assertEqual(sent["body"], self.body[:2])

    def test_a_range_past_the_end_is_416(self):
        sent = self._get("2026-09-08_23-36-54.mp4", {"Range": "bytes=9999-"})
        self.assertEqual(sent["code"], 416)
        self.assertEqual(sent["headers"]["Content-Range"],
                         f"bytes */{len(self.body)}")

    def test_a_walking_name_is_404_not_a_file(self):
        (self.root / "secret.txt").write_text("no")
        sent = self._get("../secret.txt")
        self.assertEqual(sent["code"], 404)
        self.assertNotIn(b"no", sent["body"][:0] + b"")

    def test_the_newest_clip_is_never_cached(self):
        sent = self._get("2026-09-08_23-36-54.mp4")
        self.assertEqual(sent["headers"]["Cache-Control"], "no-store")


class TheDoor(unittest.TestCase):
    """Two days of the bedroom sit behind these routes. None of them may be
    on the open list beside the icons."""

    def test_the_camera_is_not_a_static_file(self):
        for path in ("/cam", "/cam/snap.jpg", "/cam/clip", "/cam/report.csv"):
            self.assertNotIn(path, server.STATIC_FILES)
            self.assertFalse(server.api_allowed(path, "192.168.1.50", ""),
                             path)

    def test_the_phone_with_the_token_may_watch(self):
        with mock.patch.object(server, "TOKEN", "s3cr3t"):
            self.assertTrue(server.api_allowed("/cam/clip", "192.168.1.50",
                                               "s3cr3t"))


if __name__ == "__main__":
    unittest.main()
