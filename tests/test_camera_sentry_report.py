"""Recorded observations survive rotation and reach the complete clip report."""
import csv
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401
import guard
import server


class SentryReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.clips = self.root / "clips"
        self.clips.mkdir()
        for patch in (mock.patch.object(guard, "CLIPS", self.clips),
                      mock.patch.object(server, "CAM_ROOT", self.root)):
            patch.start()
            self.addCleanup(patch.stop)
        self.start = server.clip_started("2026-09-15_12-00-00.mp4")
        self.clip = self.make_clip(self.start)

    def make_clip(self, at):
        path = self.clips / time.strftime("%Y-%m-%d_%H-%M-%S.mp4", time.localtime(at))
        path.write_bytes(b"footage")
        os.utime(path, (at, at))
        return path

    def observe(self, activity, offset, motion=True, away=False, mean=100):
        now = self.start + offset
        newest = sorted(self.clips.glob("*.mp4"))[-1]
        os.utime(newest, (now, now))
        activity.observe(now, motion, mean, .04 if motion else 0, away)

    def test_new_recordings_request_five_minutes_and_boundary_keyframes(self):
        self.assertEqual(guard.SEGMENT_S, 300)
        self.assertEqual(server.CLIP_SEGMENT_S, 300)
        command = guard.ffmpeg_command()
        self.assertEqual(command[command.index("-segment_time") + 1], "300")
        self.assertEqual(command[command.index("-force_key_frames") + 1],
                         "expr:gte(t,n_forced*300)")

    def test_motion_is_grouped_and_home_motion_is_also_reported(self):
        activity = guard.ClipActivity()
        self.observe(activity, 2)
        self.observe(activity, 5)
        self.observe(activity, 6, away=True)
        self.observe(activity, 25, away=True)
        activity.flush()
        report = server.cam_report()
        self.assertEqual(report["report"]["events"], 3)
        self.assertEqual(report["report"]["away_events"], 2)
        events = report["clips"][0]["events"]
        self.assertEqual(events[0]["offset"], 2)
        self.assertEqual(events[0]["until"], self.start + 5)

    def test_rotation_flushes_old_events_and_starts_a_new_report(self):
        activity = guard.ClipActivity()
        self.observe(activity, 295)
        self.observe(activity, 297)
        self.make_clip(self.start + 300)
        self.observe(activity, 302, motion=False)
        report = server.cam_report()
        self.assertEqual(report["report"]["clips"], 2)
        self.assertEqual(report["clips"][0]["activity"], "quiet")
        self.assertEqual(report["clips"][1]["events"][0]["until"], self.start + 297)
        self.assertEqual(report["report"]["unobserved_clips"], 0)

    def test_old_and_corrupt_reports_are_unknown_not_quiet(self):
        self.assertEqual(server.cam_report()["clips"][0]["activity"], "unavailable")
        for bad in ("{bad", "null", "[]", '{"version":1}',
                    '{"version":1,"samples":null}'):
            self.clip.with_suffix(".json").write_text(bad)
            report = server.cam_report()
            self.assertEqual(report["report"]["unobserved_clips"], 1)
            self.assertEqual(report["report"]["motion_clips"], 0)

    def test_low_light_is_reported_and_stalled_recordings_are_not_observed(self):
        activity = guard.ClipActivity()
        self.observe(activity, 5, motion=False, mean=0)
        activity.observe(self.start + 80, True, 100, .4, True)
        activity.flush()
        clip = server.cam_report()["clips"][0]
        self.assertTrue(clip["dark"])
        self.assertEqual(clip["observed_until"], self.start + 5)
        self.assertEqual(clip["events"], [])

    def test_clip_metadata_keeps_its_original_duration_after_config_change(self):
        activity = guard.ClipActivity()
        self.observe(activity, 5)
        os.utime(self.clip, (self.start + 900, self.start + 900))
        self.assertEqual(server.cam_report()["clips"][0]["seconds"], 300)
        data = json.loads(self.clip.with_suffix(".json").read_text())
        data["segment_seconds"] = 600
        self.clip.with_suffix(".json").write_text(json.dumps(data))
        self.assertEqual(server.cam_report()["clips"][0]["seconds"], 600)

    def test_retention_removes_the_matching_activity_report(self):
        activity = guard.ClipActivity()
        self.observe(activity, 5)
        self.assertTrue(self.clip.with_suffix(".json").exists())
        self.assertEqual(guard.prune(now=self.start + 49 * 3600), 1)
        self.assertFalse(self.clip.exists())
        self.assertFalse(self.clip.with_suffix(".json").exists())

    def test_the_report_includes_every_retained_clip(self):
        for i in range(1, 600):
            self.make_clip(self.start + i * 300)
        report = server.cam_report()
        self.assertEqual(len(report["clips"]), 600)
        self.assertEqual(report["report"]["clips"], 600)
        self.assertEqual(report["report"]["unobserved_clips"], 600)

    def test_csv_includes_motion_quiet_and_legacy_clips(self):
        activity = guard.ClipActivity()
        self.observe(activity, 4, away=True)
        self.make_clip(self.start + 300)
        self.observe(activity, 304, motion=False)
        self.make_clip(self.start + 600)
        rows = list(csv.DictReader(io.StringIO(server.cam_report_csv().decode("utf-8-sig"))))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["Activity"], "Activity not recorded")
        self.assertEqual(rows[1]["Activity"], "No motion observed")
        self.assertIn("(away)", rows[2]["Motion events (local)"])
        self.assertEqual(rows[2]["Clip"], self.clip.name)


if __name__ == "__main__":
    unittest.main()
