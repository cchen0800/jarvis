"""The eye records, forgets on time, and only shouts when nobody is home.

guard.py is the one daemon that watches the room with a camera instead of a
microphone, and every rule in it is a guess about pixels. These tests pin the
guesses, and three of them pin a failure that already happened elsewhere in
this house:

- a camera that opens and sends nothing still looks healthy, so `growing()`
  has to call a zero byte clip "not recording"
- a frame read mid-write differs from the last one in every pixel, so a
  short buffer has to be no frame rather than a room full of people
- the TV animates whether or not anyone is home, so a masked rectangle has
  to be genuinely uncounted
"""
import time
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import guard


def pgm(width, height, fill=100, blob=None, flat=False):
    """A binary PGM the way ffmpeg writes one, optionally with a bright box.

    `blob` is (x, y, w, h, value): the thing that moved. It is striped,
    because a person is not one flat grey: clothes, arms and a face have
    edges, and edges are what survive taking each square's own change of
    light out (guard.motion_score). `flat=True` makes it one grey.
    """
    pixels = bytearray([fill]) * (width * height)
    if blob:
        x, y, w, h, value = blob
        for row in range(y, y + h):
            for col in range(x, x + w):
                stripe = (col // 3) % 2 and not flat
                pixels[row * width + col] = value // 3 if stripe else value
    return b"P5\n%d %d\n255\n" % (width, height) + bytes(pixels)


class TheFrameIsReadOrItIsNotAFrame(unittest.TestCase):

    def test_a_whole_frame_reads_back_at_its_own_size(self):
        got = guard.parse_pgm(pgm(160, 90))
        self.assertIsNotNone(got)
        width, height, pixels = got
        self.assertEqual((width, height), (160, 90))
        self.assertEqual(len(pixels), 160 * 90)

    def test_a_half_written_frame_is_no_frame(self):
        whole = pgm(160, 90)
        for cut in (0, 4, 12, len(whole) - 1):
            self.assertIsNone(guard.parse_pgm(whole[:cut]),
                              f"{cut} bytes should not parse")

    def test_a_comment_in_the_header_does_not_derail_it(self):
        blob = b"P5\n# made by ffmpeg\n8 4\n255\n" + bytes(32)
        got = guard.parse_pgm(blob)
        self.assertEqual(got[:2], (8, 4))

    def test_anything_that_is_not_a_pgm_is_refused(self):
        self.assertIsNone(guard.parse_pgm(b"\xff\xd8\xff\xe0 a jpeg"))
        self.assertIsNone(guard.parse_pgm(b""))


class WhatCountsAsMovement(unittest.TestCase):

    def test_a_still_room_scores_zero(self):
        frame = guard.parse_pgm(pgm(160, 90))[2]
        score, mean = guard.motion_score(frame, frame)
        self.assertEqual(score, 0.0)
        self.assertAlmostEqual(mean, 100.0, places=0)

    def test_a_person_sized_blob_clears_the_bar(self):
        before = guard.parse_pgm(pgm(160, 90))[2]
        after = guard.parse_pgm(pgm(160, 90, blob=(40, 30, 24, 30, 200)))[2]
        score, _ = guard.motion_score(before, after)
        self.assertGreaterEqual(score, guard.MOTION_AREA)

    def test_the_whole_frame_getting_brighter_is_not_movement(self):
        """A lamp coming on, or the camera's own auto-exposure. Every pixel
        moves together, and together is the signature of neither a person."""
        before = guard.parse_pgm(pgm(160, 90, fill=90))[2]
        after = guard.parse_pgm(pgm(160, 90, fill=130))[2]
        score, _ = guard.motion_score(before, after)
        self.assertLess(score, guard.MOTION_AREA)

    def test_sun_on_the_wall_is_not_movement(self):
        """2026-12-19: a cloud passed, the patch of sun by the bed got
        lighter, and an empty room sent four alerts. Light that changes a
        part of the frame all over, with a soft edge, is still light."""
        width, height = 160, 90
        before = bytearray([90]) * (width * height)
        after = bytearray(before)
        for y in range(10, 70):
            for x in range(0, 70):
                # full strength inside, fading over the last 12 pixels
                edge = min(1.0, (70 - x) / 12, (y - 9) / 12, (70 - y) / 12)
                after[y * width + x] = 90 + int(60 * max(0.0, edge))
        score, _ = guard.motion_score(bytes(before), bytes(after))
        self.assertLess(score, guard.MOTION_AREA)

    def test_a_speck_of_noise_does_not_clear_the_bar(self):
        before = guard.parse_pgm(pgm(160, 90))[2]
        after = guard.parse_pgm(pgm(160, 90, blob=(10, 10, 3, 3, 255)))[2]
        score, _ = guard.motion_score(before, after)
        self.assertLess(score, guard.MOTION_AREA)


class TheTvIsMaskedOut(unittest.TestCase):

    def test_a_rectangle_takes_the_right_pixels_out(self):
        skip = guard.parse_ignore("0.5,0,0.5,1", 160, 90)
        self.assertEqual(len(skip), 80 * 90)
        self.assertIn(0 * 160 + 120, skip)
        self.assertNotIn(0 * 160 + 40, skip)

    def test_a_screen_animating_inside_the_mask_is_not_movement(self):
        before = guard.parse_pgm(pgm(160, 90))[2]
        after = guard.parse_pgm(pgm(160, 90, blob=(100, 20, 50, 50, 240)))[2]
        loud, _ = guard.motion_score(before, after)
        self.assertGreater(loud, guard.MOTION_AREA)
        masked = guard.parse_ignore("0.6,0.15,0.4,0.7", 160, 90)
        quiet, _ = guard.motion_score(before, after, masked)
        self.assertLess(quiet, guard.MOTION_AREA)

    def test_an_unreadable_rectangle_is_skipped_not_fatal(self):
        self.assertEqual(guard.parse_ignore("nonsense", 160, 90), set())
        self.assertEqual(guard.parse_ignore("", 160, 90), set())


class TheDecisionItself(unittest.TestCase):

    def test_two_frames_in_a_row_are_needed(self):
        score = guard.MOTION_AREA * 2
        self.assertFalse(guard.is_motion(score, 100.0, hits=1))
        self.assertTrue(guard.is_motion(score, 100.0, hits=2))

    def test_a_dark_room_cannot_be_judged(self):
        """Sensor noise in the dark clears any area threshold, so the answer
        is 'cannot tell', never 'someone is here'."""
        score = guard.MOTION_AREA * 5
        self.assertFalse(guard.is_motion(score, guard.DARK_MEAN - 1, hits=9))
        self.assertTrue(guard.is_motion(score, guard.DARK_MEAN + 1, hits=9))

    def test_a_small_change_never_counts_however_long_it_lasts(self):
        score = guard.MOTION_AREA / 2
        self.assertFalse(guard.is_motion(score, 100.0, hits=50))


class TheDiskNeverGrows(unittest.TestCase):

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.clips = Path(self.tmp.name) / "clips"
        self.clips.mkdir()
        self._real = guard.CLIPS
        guard.CLIPS = self.clips

    def tearDown(self):
        guard.CLIPS = self._real
        self.tmp.cleanup()

    def clip(self, name, age_h, size=1024):
        path = self.clips / name
        path.write_bytes(b"\0" * size)
        stamp = time.time() - age_h * 3600
        import os
        os.utime(path, (stamp, stamp))
        return path

    def test_anything_past_the_window_is_deleted(self):
        old = self.clip("2026-09-05_10-00-00.mp4", age_h=72)
        keep = self.clip("2026-09-08_10-00-00.mp4", age_h=1)
        self.assertEqual(guard.prune(keep_h=48), 1)
        self.assertFalse(old.exists())
        self.assertTrue(keep.exists())

    def test_two_days_of_clips_is_reported_in_gigabytes(self):
        self.clip("a.mp4", age_h=1, size=2_000_000_000)
        self.assertEqual(round(guard.disk_bytes() / 1e9, 2), 2.0)

    def test_a_camera_with_no_grant_is_not_recording(self):
        """The trap this whole file exists for. ffmpeg stays alive and happy
        with no camera permission and writes a zero byte clip forever, so a
        live process is not evidence of anything."""
        self.clip("2026-09-08_10-00-00.mp4", age_h=0, size=0)
        self.assertFalse(guard.growing())

    def test_an_empty_folder_is_not_recording(self):
        self.assertFalse(guard.growing())

    def test_a_clip_that_grew_a_moment_ago_is_recording(self):
        self.clip("2026-09-08_10-00-00.mp4", age_h=0, size=4096)
        self.assertTrue(guard.growing())

    def test_a_clip_that_stopped_growing_an_hour_ago_is_not(self):
        self.clip("2026-09-08_09-00-00.mp4", age_h=1, size=4096)
        self.assertFalse(guard.growing())


class WhoIsHome(unittest.TestCase):

    def setUp(self):
        self.tmp = TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saved = (guard.HOME_FILE, guard.AWAY_FILE, guard.CONVERSATION,
                      guard.HOME_DEVICES)
        guard.HOME_FILE = root / "home"
        guard.AWAY_FILE = root / "away"
        guard.CONVERSATION = root / "conversation.jsonl"
        guard.HOME_DEVICES = []

    def tearDown(self):
        (guard.HOME_FILE, guard.AWAY_FILE, guard.CONVERSATION,
         guard.HOME_DEVICES) = self.saved
        self.tmp.cleanup()

    def test_the_home_file_wins_over_everything(self):
        guard.HOME_FILE.touch()
        home, why = guard.look_for_him()
        self.assertTrue(home)
        self.assertIn("home", why)

    def test_the_away_file_forces_away_for_a_test(self):
        guard.AWAY_FILE.touch()
        home, _ = guard.look_for_him()
        self.assertFalse(home)

    def test_a_recent_conversation_means_he_is_in_the_room(self):
        """The signal that costs nothing and covers the case that matters:
        he is home with his phone off the WiFi."""
        guard.CONVERSATION.write_text("{}\n")
        home, why = guard.look_for_him()
        self.assertTrue(home)
        self.assertIn("conversation", why)

    def test_an_old_conversation_does_not(self):
        import os
        guard.CONVERSATION.write_text("{}\n")
        stale = time.time() - (guard.AWAY_AFTER_MIN * 60 + 120)
        os.utime(guard.CONVERSATION, (stale, stale))
        home, _ = guard.look_for_him()
        self.assertFalse(home)

    def test_with_no_device_list_it_says_so_rather_than_guessing(self):
        home, why = guard.look_for_him()
        self.assertFalse(home)
        self.assertIn("GUARD_HOME_DEVICES", why)


class TheThrottle(unittest.TestCase):

    def test_a_second_alert_inside_the_cooldown_is_held(self):
        now = 1_000_000.0
        self.assertFalse(guard.may_alert(now, now - 30, [now - 30]))

    def test_past_the_cooldown_it_goes(self):
        now = 1_000_000.0
        old = now - guard.COOLDOWN_MIN * 60 - 1
        self.assertTrue(guard.may_alert(now, old, [old]))

    def test_the_hourly_ceiling_stops_a_phone_meltdown(self):
        now = 1_000_000.0
        recent = [now - 60 * i for i in range(1, guard.ALERTS_PER_H + 1)]
        self.assertFalse(guard.may_alert(now, now - 9999, recent))

    def test_alerts_from_over_an_hour_ago_do_not_count(self):
        now = 1_000_000.0
        recent = [now - 3600 - i for i in range(guard.ALERTS_PER_H * 2)]
        self.assertTrue(guard.may_alert(now, now - 9999, recent))

    def test_there_are_no_quiet_hours(self):
        """The watchdog holds a dead daemon until morning, because a dead
        daemon can wait. Someone in an empty apartment at three in the
        morning is the one message that must never be held."""
        three_am = time.mktime((2026, 9, 8, 3, 0, 0, 0, 0, -1))
        self.assertTrue(guard.may_alert(three_am, 0.0, []))


class ThePictureHeIsSent(unittest.TestCase):

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.path = Path(self.tmp.name) / "snap.jpg"

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_complete_jpeg_is_sent(self):
        self.path.write_bytes(b"\xff\xd8" + b"\x00" * 2000 + b"\xff\xd9")
        self.assertIsNotNone(guard.whole_jpeg(self.path, tries=1))

    def test_a_jpeg_caught_mid_write_is_not(self):
        """ffmpeg overwrites this file every second. Better no picture than
        one that is grey below the middle."""
        self.path.write_bytes(b"\xff\xd8" + b"\x00" * 2000)
        self.assertIsNone(guard.whole_jpeg(self.path, tries=1))

    def test_a_missing_file_is_not_fatal(self):
        self.assertIsNone(guard.whole_jpeg(self.path / "nope", tries=1))


class TheCaptureItself(unittest.TestCase):

    def setUp(self):
        # The quick copy is off by default (2026-12-19); these tests look at
        # it switched on, as .env can.
        patch = mock.patch.object(guard, "WEBRTC_SINK", "udp://127.0.0.1:8890?pkt_size=1316")
        patch.start()
        self.addCleanup(patch.stop)

    def test_the_quick_copy_is_off_unless_asked_for(self):
        src = Path(guard.__file__).read_text()
        self.assertIn('WEBRTC_SINK = ENV.get("GUARD_WEBRTC_SINK", "")', src)

    def test_one_input_feeds_five_outputs(self):
        cmd = guard.ffmpeg_command()
        self.assertEqual(cmd.count("-i"), 1, "the camera opens exactly once")
        # The archive, the motion frame, the alert frame, the MJPEG picture,
        # and the H.264 copy go2rtc turns into WebRTC.
        self.assertEqual(cmd.count("-map"), 5)

    def test_the_quick_copy_cannot_take_the_recorder_down(self):
        """UDP, and never a pipe or a TCP push: a socket nothing reads drops
        packets, where a pipe nothing reads stalls ffmpeg and stops the
        recording. go2rtc is allowed to be down."""
        cmd = guard.ffmpeg_command()
        self.assertTrue(cmd[-1].startswith("udp://"), cmd[-1])
        self.assertIn("mpegts", cmd)
        self.assertIn("h264_videotoolbox", cmd, "WebRTC will not take HEVC")
        self.assertEqual(cmd[cmd.index("-bf") + 1], "0",
                         "a B frame is latency bought for bitrate")

    def test_the_quick_copy_can_be_switched_off(self):
        with mock.patch.object(guard, "WEBRTC_SINK", ""):
            cmd = guard.ffmpeg_command()
        self.assertEqual(cmd.count("-map"), 4)
        self.assertNotIn("h264_videotoolbox", cmd)

    def test_the_live_picture_is_renamed_into_place(self):
        """Ten rewrites a second of one path is a torn read every other
        frame. `-atomic_writing` writes a temporary file and renames it, and
        the reader gets the whole old frame or the whole new one."""
        cmd = guard.ffmpeg_command()
        self.assertTrue(any(a.endswith("live.jpg") for a in cmd))
        self.assertIn("-atomic_writing", cmd)
        rates = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-r"]
        self.assertEqual(rates[3], guard.LIVE_FPS,
                         "the live picture owns its own rate")
        self.assertEqual(rates[4], guard.WEBRTC_FPS,
                         "so does the quick copy")

    def test_it_records_hevc_that_quicktime_will_open(self):
        cmd = guard.ffmpeg_command()
        self.assertIn("hevc_videotoolbox", cmd)
        self.assertIn("hvc1", cmd, "without this tag the files play black")

    def test_the_clips_are_named_by_the_clock(self):
        cmd = guard.ffmpeg_command()
        self.assertIn("-strftime", cmd)
        # With the clock's offset: on 2026-11-01 the hour from 01:00 runs
        # twice, and without it the second hour wrote over the first.
        self.assertTrue(any("%Y-%m-%d_%H-%M-%S%z.mp4" in a for a in cmd))

    def test_the_clip_being_written_is_the_last_even_in_the_hour_that_runs_twice(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock
        d = Path(tempfile.mkdtemp())
        # 01:55 in daylight time, then 01:05 standard time, 10 minutes later.
        first, second = d / "2026-11-01_01-55-00-0700.mp4", d / "2026-11-01_01-05-00-0800.mp4"
        for i, f in enumerate((first, second)):
            f.write_bytes(b"x")
            os.utime(f, (1000 + i * 600, 1000 + i * 600))
        with mock.patch.object(guard, "CLIPS", d):
            self.assertEqual(guard.clips()[-1], second)

    def test_the_motion_frame_is_a_grey_pgm_this_file_can_read(self):
        cmd = guard.ffmpeg_command()
        self.assertTrue(any("format=gray" in a for a in cmd))
        self.assertTrue(any(a.endswith("motion.pgm") for a in cmd))

    def test_every_output_owns_its_frame_rate(self):
        # avfoundation cannot guess the camera's rate (one 3 MB frame fits in
        # the probe budget), so an output without `-r` inherits 1/timebase
        # and becomes a million frames a second of duplicates.
        cmd = guard.ffmpeg_command()
        rates = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-r"]
        self.assertEqual(len(rates), 5, "one -r per output")
        self.assertEqual(rates[0], guard.ARCHIVE_FPS,
                         "the archive keeps 15 a second, the camera's real rate")

    def test_every_small_output_drops_frames_before_it_resizes(self):
        """`-r` alone resized all 30 frames a second from 1080p and then
        threw most away: 47% of a core on a test feed, 16% with `fps=`
        first (2026-12-19)."""
        cmd = guard.ffmpeg_command()
        filters = [cmd[i + 1] for i, a in enumerate(cmd) if a == "-vf"]
        self.assertEqual(len(filters), 4)
        for f in filters:
            self.assertTrue(f.startswith("fps="), f)


class TheRecorderLeavesNothingBehind(unittest.TestCase):
    """On 2026-09-08 a restart left the old ffmpeg holding the camera for
    twenty minutes: it ignored SIGINT and only SIGKILL moved it."""

    class Wedged:
        pid = 4242

        def __init__(self, dies_on_kill=True):
            self.signals = []
            self.dies_on_kill = dies_on_kill
            self.killed = False

        def send_signal(self, sig):
            self.signals.append(sig)

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            if self.killed and self.dies_on_kill:
                return 0
            raise subprocess.TimeoutExpired("ffmpeg", timeout)

    class Polite(Wedged):
        def wait(self, timeout=None):
            return 0

    def test_a_polite_ffmpeg_stops_on_sigint(self):
        proc = self.Polite()
        self.assertEqual(guard.ended(proc, kill_after_s=0.01), "stopped on SIGINT")
        self.assertFalse(proc.killed)

    def test_a_wedged_ffmpeg_gets_sigkill(self):
        proc = self.Wedged()
        self.assertEqual(guard.ended(proc, kill_after_s=0.01),
                         "ignored SIGINT, died on SIGKILL")
        self.assertTrue(proc.killed)

    def test_it_says_so_when_even_sigkill_fails(self):
        proc = self.Wedged(dies_on_kill=False)
        self.assertEqual(guard.ended(proc, kill_after_s=0.01), "survived SIGKILL")

    def test_strays_are_ffmpegs_on_the_camera_writing_our_clips(self):
        clips = str(guard.CLIPS)
        ps = "\n".join([
            f"  101 /opt/homebrew/bin/ffmpeg -f avfoundation -i 0 {clips}/%Y.mp4",
            f"  102 /opt/homebrew/bin/ffmpeg -f avfoundation -i 0 {clips}/%Y.mp4",
            "  103 /opt/homebrew/bin/ffmpeg -i /tmp/x.mp4 /tmp/y.mp4",
            "  104 /opt/homebrew/bin/ffmpeg -f avfoundation -i 0 /tmp/other.mp4",
            "  105 python3 guard.py",
        ])
        self.assertEqual(guard.strays(exclude=101, ps_text=ps), [102])
        self.assertEqual(guard.strays(ps_text=ps), [101, 102])

    def test_strays_survive_garbage(self):
        self.assertEqual(guard.strays(ps_text="no pids here\n\n  x y"), [])


if __name__ == "__main__":
    unittest.main()
