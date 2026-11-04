"""The living room TV goes back to its screensaver when nobody uses it
(homectl/livingidle.py). Chris, 2026-11-03: "if no one is using the PS5 or
actively watching stuff on it ... should always default back to the theme
screensaver."

A pretend TV, PC, PS5 and clock stand in for the room. Nothing here reaches
a real device.
"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
from homectl import livingidle

MIN = 60.0


class Room:
    def __init__(self):
        self.t = 1_000_000.0
        self.tv = {"on": True, "input": "HDMI_2", "dreaming": False, "press_ago": 3600.0, "signal": {}}
        self.p3 = {"connected": True, "sleeping": False, "app": None, "game": None, "ultra": None}
        self.media = None
        self.ps5 = None
        self.pressed = 0.0
        self.did = []

    def clock(self):
        return self.t

    def standby(self):
        self.did.append("standby")
        self.p3["sleeping"] = True
        return {"ok": True}

    def to_pc(self):
        self.did.append("to_pc")
        self.tv["input"] = "HDMI_2"
        return {"ok": True, "input": "HDMI_2"}


class Base(unittest.TestCase):
    def setUp(self):
        self.room = r = Room()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = patch.object(livingidle, "OFF", Path(self.dir.name) / "off")
        p.start()
        self.addCleanup(p.stop)
        self.rule = livingidle.Rule(
            seen=lambda: {"on": r.tv["on"]}, read_tv=lambda: dict(r.tv),
            read_p3=lambda: dict(r.p3), read_media=lambda: r.media, ps5=lambda: r.ps5,
            standby=r.standby, to_pc=r.to_pc, phone_press=lambda: r.pressed,
            clock=r.clock, log=Path(self.dir.name) / "idle.jsonl")

    def minutes(self, n):
        """Read once a minute for n minutes; the TV's remote ages with the clock."""
        out = None
        for _ in range(int(n)):
            self.room.t += MIN
            self.room.tv["press_ago"] = (self.room.tv["press_ago"] or 0) + MIN
            out = self.rule.tick()
        return out


class TheFireTvItself(Base):
    def test_amazons_screensaver_brings_back_ours(self):
        self.room.tv.update(input=None, app="com.netflix.ninja", dreaming=True)
        self.minutes(3)
        self.assertEqual(self.room.did, ["standby", "to_pc"])

    def test_a_fire_tv_app_with_no_screensaver_is_left_alone(self):
        # An app that keeps the screen on is playing, published state or not.
        self.room.tv.update(input=None, app="com.netflix.ninja", playing=False)
        self.minutes(60)
        self.assertEqual(self.room.did, [])

    def test_a_press_on_the_tvs_remote_holds_it(self):
        self.room.tv.update(input=None, app="com.amazon.tv.launcher", dreaming=True, press_ago=30.0)
        for _ in range(3):
            self.room.t += MIN
            got = self.rule.tick()
        self.assertEqual(self.room.did, [])
        self.assertEqual(got["held"], "a press a moment ago")


class ThePs5(Base):
    def setUp(self):
        super().setUp()
        self.room.tv["input"] = "HDMI_3"

    def test_a_ps5_that_is_on_is_never_left(self):
        self.room.ps5 = "on"
        self.minutes(120)
        self.assertEqual(self.room.did, [])

    def test_a_resting_ps5_goes_back_to_the_screensaver(self):
        self.room.ps5 = "rest"
        self.minutes(4)
        self.assertEqual(self.room.did, ["standby", "to_pc"])

    def test_a_silent_ps5_with_a_picture_on_its_socket_is_in_use(self):
        self.room.ps5, self.room.tv["signal"] = None, {"HDMI_3": 0}
        self.minutes(30)
        self.assertEqual(self.room.did, [])

    def test_a_silent_ps5_with_no_picture_is_not(self):
        self.room.ps5, self.room.tv["signal"] = None, {"HDMI_3": 1}
        self.minutes(4)
        self.assertEqual(self.room.did, ["standby", "to_pc"])

    def test_someone_who_just_turned_to_the_ps5_gets_time_to_wake_it(self):
        # Turned to HDMI 3 a moment ago: the PS5 still rests for a few seconds.
        self.minutes(5)
        self.room.tv.update(input="HDMI_3", press_ago=10.0)
        self.room.ps5 = "rest"
        self.minutes(2)
        self.assertEqual(self.room.did, [])


class TheJarvisPc(Base):
    def setUp(self):
        super().setUp()
        # Someone opened what is on the PC a moment ago.
        self.room.pressed, self.room.tv["press_ago"] = self.room.t, 0.0

    def test_a_playing_video_is_never_idle(self):
        self.room.p3["app"] = "youtube"
        self.room.media = {"paused": False, "title": "a film"}
        self.minutes(180)
        self.assertEqual(self.room.did, [])

    def test_a_paused_video_waits_ten_minutes_with_no_press(self):
        self.room.p3["app"] = "youtube"
        self.room.media = {"paused": True}
        self.minutes(9)
        self.assertEqual(self.room.did, [])
        self.minutes(3)
        self.assertEqual(self.room.did, ["standby"])

    def test_a_press_starts_the_ten_minutes_again(self):
        self.room.p3["app"] = "youtube"
        self.room.media = {"paused": True}
        self.minutes(8)
        self.room.pressed = self.room.t
        self.minutes(8)
        self.assertEqual(self.room.did, [])

    def test_a_feed_is_judged_by_presses_alone(self):
        self.room.p3["app"] = "tiktok"
        self.room.media = {"paused": False}
        self.minutes(19)
        self.assertEqual(self.room.did, [])
        self.minutes(2)
        self.assertEqual(self.room.did, ["standby"])

    def test_the_screensaver_already_up_is_left_alone(self):
        self.room.p3["sleeping"] = True
        self.minutes(60)
        self.assertEqual(self.room.did, [])

    def test_a_pc_that_does_not_answer_is_never_acted_on(self):
        self.room.tv.update(input=None, dreaming=True)
        self.room.p3 = {"connected": False}
        self.minutes(30)
        self.assertEqual(self.room.did, [])


class WhenItStops(Base):
    def test_a_dark_tv_is_never_read(self):
        reads = []
        self.rule.read_tv = lambda: reads.append(1) or dict(self.room.tv)
        self.room.tv["on"] = False
        self.minutes(10)
        self.assertEqual(reads, [])

    def test_the_off_switch(self):
        livingidle.OFF.write_text("")
        self.room.tv.update(input=None, dreaming=True)
        self.minutes(10)
        self.assertEqual(self.room.did, [])

    def test_it_acts_once_then_waits(self):
        self.room.tv.update(input=None, dreaming=True)
        self.minutes(3)
        # Someone turned back to the Fire TV and left it again.
        self.room.p3["sleeping"] = False
        self.room.tv.update(input=None, dreaming=True)
        self.minutes(5)
        self.assertEqual(self.room.did.count("standby"), 1)

    def test_each_time_is_one_row(self):
        self.room.tv.update(input=None, dreaming=True)
        self.minutes(3)
        rows = self.rule.log.read_text().splitlines()
        self.assertEqual(len(rows), 1)
        self.assertIn("the TV's own screensaver is up", rows[0])


class ThePs5Answer(unittest.TestCase):
    def test_a_resting_ps5_answers_620(self):
        said = (b"HTTP/1.1 620 Server Standby\nhost-id:0C704316DF5F\nhost-type:PS5\n"
                b"host-name:PS5-687\n")

        class Sock:
            def __init__(self, *a): self.sent = []
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def setsockopt(self, *a): pass
            def settimeout(self, *a): pass
            def sendto(self, data, addr): self.sent.append(addr)
            def recvfrom(self, n): return said, ("192.168.1.183", 9302)
        with patch.object(livingidle.socket, "socket", Sock):
            self.assertEqual(livingidle.ps5_state(), "rest")
            said = said.replace(b"620 Server Standby", b"200 Ok")
            self.assertEqual(livingidle.ps5_state(), "on")


if __name__ == "__main__":
    unittest.main()
