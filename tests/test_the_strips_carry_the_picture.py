"""The picture on the TV carries on past its edges, into the strips.

Chris, 2026-10-01: "make some cool pulsing with different colors on the TV
screen that extend out into the lights." The light sync page draws the
animation and posts one colour per strip segment many times a second;
homectl/strip.py streams those to the strips over Govee's "razer" LAN
command and gives the strips back when the page goes quiet.

What these hold: the bytes match the ones LedFx found work on the H6167;
the sync hands the room back exactly when the page stops; a strip Chris
sets himself mid-sync is his and is never painted or "restored" over; and a
bad frame is a bad request, not a broken room.
"""
from __future__ import annotations

import base64
import time
import unittest
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, lights, lightshow, strip

TV = "RGBIC TV Backlight"
OTHER = "living room TV light"   # a second strip, off before the sync


def look(name: str) -> tuple:
    d = next(x for x in devmode.snapshot()["lights"] if x["name"] == name)
    return (d["on"], tuple(d["rgb"]), d["brightness"]) if d["on"] else (False,)


def wait_for(test, seconds: float = 3.0) -> None:
    end = time.time() + seconds
    while time.time() < end:
        if test():
            return
        time.sleep(0.05)
    raise AssertionError("timed out")


class TheBytesAreTheOnesThatWorkTests(unittest.TestCase):

    def test_start_and_stop_match_ledfx(self):
        # LedFx sends exactly these two strings to every Govee strip it drives.
        self.assertEqual(base64.b64encode(strip.start_packet(True)).decode(), "uwABsQEK")
        self.assertEqual(base64.b64encode(strip.start_packet(False)).decode(), "uwABsQAL")

    def test_a_frame_is_header_count_colours_checksum(self):
        p = strip.frame_packet([(255, 0, 5), (1, 2, 3)])
        self.assertEqual(list(p[:6]), [0xBB, 0x00, 0xFA, 0xB0, 0x00, 2])
        self.assertEqual(list(p[6:12]), [255, 0, 5, 1, 2, 3])
        x = 0
        for b in p[:-1]:
            x ^= b
        self.assertEqual(p[-1], x)

    def test_a_frame_has_one_to_eighty_colours(self):
        with self.assertRaises(ValueError):
            strip.frame_packet([])
        with self.assertRaises(ValueError):
            strip.frame_packet([(0, 0, 0)] * 81)

    def test_calibration_starts_white_and_never_repeats(self):
        cols = strip.calibration_colours(12)
        self.assertEqual(len(cols), 12)
        self.assertEqual(cols[0], ("white", (255, 255, 255)))
        self.assertEqual(len({rgb for _, rgb in cols}), 12)
        self.assertEqual(cols[1][0], "red")
        self.assertEqual(cols[-1][0], "magenta")


class EverySegmentHasAPlaceTests(unittest.TestCase):

    def test_points_sit_in_the_middle_of_their_share(self):
        pts = strip.segment_points({"runs": [{"n": 2, "from": [0, 0], "to": [1, 0]}]})
        self.assertEqual(pts, [(0.25, 0.0), (0.75, 0.0)])

    def test_the_layout_file_counts_add_up(self):
        for name, lay in strip.layouts().items():
            with self.subTest(name):
                self.assertEqual(sum(r["n"] for r in lay["runs"]), lay["segments"])
                self.assertTrue(lay["calibrated"], "read from a photo, not guessed")

    def test_segment_zero_is_low_on_the_right(self):
        # The photos of 2026-10-01: white low on the right side, red above it,
        # orange to green along the top from the right, magenta bottom right.
        for name, lay in strip.layouts().items():
            pts = strip.segment_points(lay)
            with self.subTest(name):
                self.assertGreater(pts[0][0], 1.0)
                self.assertGreater(pts[0][1], 0.5)
                self.assertLess(pts[2][1], 0.0)          # orange: on the top
                self.assertGreater(pts[2][0], pts[5][0])  # running right to left
                self.assertGreater(pts[11][1], 1.0)       # magenta: on the bottom
                self.assertGreater(pts[11][0], 0.5)       # at the right

    def test_the_bedroom_page_gets_only_the_bedroom(self):
        got = strip.page_layout()
        names = {s["name"] for s in got["strips"]}
        self.assertEqual(names, {TV}, "the light bars are not part of the TV effect")
        tv = next(s for s in got["strips"] if s["name"] == TV)
        self.assertEqual(len(tv["points"]), tv["segments"])


class TheSyncHandsTheRoomBackTests(unittest.TestCase):

    def setUp(self):
        strip.SYNC.stop()
        devmode.reset()
        lights.clear_claims()
        lights.set_light(TV, on=True, brightness=35, color="warm")
        lights.set_light(OTHER, on=False)
        lights.clear_claims()
        self.before = {TV: look(TV), OTHER: look(OTHER)}
        # The simulator must never let a UDP packet out.
        self.sent = mock.patch.object(strip.lan, "_send").start()
        mock.patch.object(strip, "IDLE_S", 0.3).start()

    def tearDown(self):
        strip.SYNC.stop()
        mock.patch.stopall()
        lightshow._flag(None)

    def frame(self, colour="ff0000"):
        return strip.SYNC.frame({"strips": {TV: colour * 12, OTHER: colour * 12}})

    def test_frames_light_the_strips_and_silence_gives_them_back(self):
        got = self.frame()
        self.assertEqual(sorted(got["sent"]), sorted([OTHER, TV]))
        self.assertTrue(strip.SYNC.status()["running"])
        self.assertEqual(look(OTHER)[0], True, "a person opened it, so it wakes a strip that was off")
        self.assertTrue(lightshow.showing(), "glow and the voice lights yield")
        wait_for(lambda: not strip.SYNC.status()["running"])
        wait_for(lambda: {TV: look(TV), OTHER: look(OTHER)} == self.before)
        self.assertFalse(lightshow.showing())
        self.sent.assert_not_called()

    def test_a_strip_he_sets_mid_sync_is_his(self):
        self.frame()
        time.sleep(0.01)
        lights.set_light(TV, color="blue")
        got = self.frame("00ff00")
        self.assertNotIn(TV, got["sent"])
        self.assertIn(TV, got["yielded"])
        mine = look(TV)
        wait_for(lambda: not strip.SYNC.status()["running"])
        time.sleep(0.2)
        self.assertEqual(look(TV), mine, "his blue stays; the old look is not put back")
        wait_for(lambda: look(OTHER) == self.before[OTHER])

    def test_stop_ends_it_at_once(self):
        self.frame()
        self.assertTrue(strip.SYNC.stop()["was_running"])
        self.assertFalse(strip.SYNC.status()["running"])

    def test_a_bad_frame_is_refused(self):
        for bad in ({}, {"strips": {}}, {"strips": {TV: "zz"}},
                    {"strips": {TV: [[1, 2]]}}, {"strips": {"Nope": "ff0000"}}):
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    strip.SYNC.frame(bad)
        self.assertFalse(strip.SYNC.status()["running"])


class ThePhoneRemoteStartsItTests(unittest.TestCase):

    def test_the_button_opens_the_page_on_the_tv(self):
        import tempfile
        from pathlib import Path
        from homectl import tvos
        opened = []
        none = lambda *a: {"ok": True}  # noqa: E731
        hands = tvos.Hands(
            show_page=none, home=none, launcher=none,
            panel=lambda: {"open": False}, keys=none, type_text=none,
            click_at=none, pointer=none, scroll=none, media=none, nav=none,
            fill=none, volume=none,
            lightsync=lambda: opened.append(1) or {"ok": True})
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))
        self.assertIn("lightsync", r.status()["features"])
        r.run_all([{"type": "lightsync"}])
        self.assertEqual(opened, [1])

    def test_a_room_without_strips_says_so(self):
        import tempfile
        from pathlib import Path
        from homectl import tvos
        none = lambda *a: {"ok": True}  # noqa: E731
        hands = tvos.Hands(
            show_page=none, home=none, launcher=none,
            panel=lambda: {"open": False}, keys=none, type_text=none,
            click_at=none, pointer=none, scroll=none, media=none, nav=none,
            fill=none, volume=none)
        r = tvos.Remote(hands, tvos.Recent(Path(tempfile.mkdtemp()) / "r.json"))
        self.assertFalse(r.run_all([{"type": "lightsync"}])["ok"])


class TheStripsTrailTheScreenTests(unittest.TestCase):
    """Chris, 2026-10-01: the lights showed the colour about half a second
    before the circle reached them. The TV spends that long on its picture,
    and a strip shows its colour almost at once, so the strips must trail."""

    def test_every_tv_trails_by_default(self):
        for name, lay in strip.layouts().items():
            with self.subTest(name):
                self.assertLess(lay["lead_s"], 0, "negative: behind the screen")
        self.assertLess(strip.page_layout()["lead_s"], 0)

    def test_the_page_hears_how_far(self):
        import server
        self.assertTrue(server._lightsync_url({}).endswith("/tvos/lightsync"))
        url = server._lightsync_url({"mode": "pulse", "lead": -0.55})
        self.assertIn("mode=pulse", url)
        self.assertIn("lead=-0.55", url)
        for bad in (-3, 2, "soon"):
            with self.subTest(bad):
                with self.assertRaises(ValueError):
                    server._lightsync_url({"lead": bad})

    def test_the_page_lets_the_strips_go_negative(self):
        js = (config.APP_DIR / "tvos" / "lightsync.js").read_text()
        self.assertIn("Math.max(-1.5", js)
        self.assertIn("layout.lead_s", js)
        self.assertIn("effectAt(t)", js, "a trailing strip changes effect when the screen did")


class TheScreensaverAsksFirstTests(unittest.TestCase):
    """Chris, 2026-10-01: make these animations screensavers, a black screen
    with a coloured orb, and the strips use the orb as a light. A screensaver
    starts with nobody pressing anything, so it takes a strip only when that
    strip is already on and the TV is showing the Mini."""

    def setUp(self):
        strip.SYNC.stop()
        strip.SYNC._no_until = 0.0
        devmode.reset()
        lights.clear_claims()
        lights.set_light(TV, on=True, brightness=35, color="warm")
        lights.set_light(OTHER, on=False)
        lights.clear_claims()
        self.before = {TV: look(TV), OTHER: look(OTHER)}
        mock.patch.object(strip.lan, "_send").start()
        mock.patch.object(strip, "IDLE_S", 0.3).start()
        self.tv = mock.patch.object(strip, "tv_shows_us", return_value=True).start()

    def tearDown(self):
        strip.SYNC.stop()
        strip.SYNC._no_until = 0.0
        mock.patch.stopall()
        lightshow._flag(None)

    def saver(self, colour="ff0000"):
        return strip.SYNC.frame({"strips": {TV: colour * 12, OTHER: colour * 12},
                                 "saver": True})

    def test_it_uses_only_a_strip_that_is_on(self):
        got = self.saver()
        self.assertEqual(got["sent"], [TV])
        self.assertTrue(strip.SYNC.status()["saver"])
        self.assertEqual(look(OTHER), (False,), "a screensaver never turns a light on")
        wait_for(lambda: not strip.SYNC.status()["running"])
        wait_for(lambda: look(TV) == self.before[TV])

    def test_all_strips_off_is_a_no_and_the_no_holds(self):
        lights.set_light(TV, on=False)
        lights.clear_claims()
        got = self.saver()
        self.assertFalse(got["ok"])
        self.assertIn("off", got["why"])
        with mock.patch.object(strip, "_is_on") as asked:
            self.assertFalse(self.saver()["ok"])
            asked.assert_not_called()
        self.assertFalse(strip.SYNC.status()["running"])

    def test_not_while_the_tv_is_off_or_on_another_input(self):
        self.tv.return_value = False
        got = self.saver()
        self.assertFalse(got["ok"])
        self.assertIn("TV", got["why"])
        for _ in range(50):
            self.saver()
        self.assertEqual(self.tv.call_count, 1, "one adb question per 30 s, not one a frame")
        self.assertFalse(strip.SYNC.status()["running"])

    def test_it_lets_go_when_the_tv_leaves(self):
        mock.patch.object(strip, "SAVER_CHECK_S", 0.2).start()
        mock.patch.object(strip, "IDLE_S", 5.0).start()
        self.saver()
        self.tv.return_value = False                 # Chris turned to the Fire TV
        wait_for(lambda: not strip.SYNC.status()["running"])
        wait_for(lambda: look(TV) == self.before[TV])
        self.assertFalse(self.saver()["ok"])

    def test_a_person_taking_over_is_not_held_to_the_tv_check(self):
        mock.patch.object(strip, "SAVER_CHECK_S", 0.2).start()
        mock.patch.object(strip, "IDLE_S", 5.0).start()
        self.saver()
        strip.SYNC.frame({"strips": {TV: "00ff00" * 12}})   # he pressed Light sync
        self.assertFalse(strip.SYNC.status()["saver"])
        self.tv.return_value = False
        time.sleep(0.6)
        self.assertTrue(strip.SYNC.status()["running"])

    def test_the_bedroom_screensaver_is_the_orb_and_waits_for_the_room(self):
        js = (config.APP_DIR / "tvos" / "os.js").read_text()
        self.assertIn("/lightsync?saver&mode=orb", js)
        self.assertIn("stageKind==='panel' || stageKind==='black'", js,
                      "never under an app or the night's black screen")


class TheServerHasTheDoorsTests(unittest.TestCase):

    def test_routes(self):
        import server
        self.assertIn("/tvos/api/strip/layout", server.ROUTES["GET"])
        for path in ("/tvos/api/strip/frame", "/tvos/api/strip/stop", "/tvos/api/strip/show"):
            self.assertIn(path, server.ROUTES["POST"])
        self.assertIn("/tvos/lightsync.js", server.TVOS_ASSETS)
        self.assertIn("/tvos/api/strip/frame", server.Handler.QUIET_PATHS)


if __name__ == "__main__":
    unittest.main()
