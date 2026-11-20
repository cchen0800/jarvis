"""The room's lights wear the screensaver theme on the TV.

Chris, 2026-10-14: "build 10 beautiful thoughtful themes for both the living
room and bedroom that incorporate the lights so they match or complement
what is on the screen". A theme names a row of colours in themes.js, and the
bedroom plays it as a light show while the theme is on the screen
(homectl/themelights.py). These hold that: the row is read from the file,
a theme with no row leaves the room alone, a show he started is his, the
room goes back when the screensaver goes, and a TV that goes quiet gives the
room back by itself.
"""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import config, devmode, lights, themelights, wallshow

BED = config.DEFAULT_ROOM
REAL_MAY_TAKE = themelights.may_take
ROW = ["0b2a8c", "4a3cc8", "c85a8c", "ff9a3c"]


def room() -> dict:
    return {d["name"]: (d["on"], tuple(d["rgb"]), d["brightness"]) if d["on"] else (False,)
            for d in devmode.snapshot()["lights"] if d["room"] == BED}


class _Theme(unittest.TestCase):

    def setUp(self) -> None:
        wallshow.stop(BED)
        devmode.reset()
        lights.clear_claims()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "themes.js"
        self.write([{"id": "51-dusk-train", "name": "Dusk train", "lights": ROW,
                     "lights_night": ["0a1450", "2a2a8c", "6a3cb4", "c86450"]},
                    {"id": "07-liquid-chrome", "name": "Liquid chrome"}])
        for p in (mock.patch.object(themelights, "THEMES_FILE", self.file),
                  mock.patch.object(wallshow, "SAVED_FILE", Path(folder.name) / "wallshow.json"),
                  mock.patch.object(wallshow, "SPEED_FILE", Path(folder.name) / "wallshow_speed.json"),
                  mock.patch.object(themelights, "may_take", return_value=True),
                  mock.patch.object(themelights, "unseen", return_value=None)):
            p.start()
            self.addCleanup(p.stop)
        themelights._cache.update(mtime=None, themes={})
        lights.set_light("all", room=BED, on=True, brightness=40, color="warm")
        lights.clear_claims()
        self.before = room()
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])

    def tearDown(self) -> None:
        wallshow.stop(BED)
        wallshow.wait(BED)

    def write(self, rows) -> None:
        self.file.write_text("// test\nwindow.THEMES = " + json.dumps(rows) + ";\n")
        themelights._cache.update(mtime=None, themes={})


class TheRowComesFromThemesJsTests(_Theme):

    def test_a_theme_names_its_row_and_its_night_row(self) -> None:
        self.assertEqual(themelights.palette("51-dusk-train", at_night=False), ROW)
        self.assertEqual(themelights.palette("51-dusk-train", at_night=True)[0], "0a1450")

    def test_a_theme_with_no_row_and_a_scene_that_is_not_a_theme_have_none(self) -> None:
        self.assertIsNone(themelights.palette("07-liquid-chrome"))
        self.assertIsNone(themelights.palette("flow"))
        self.assertIsNone(themelights.palette(None))

    def test_the_real_file_reads(self) -> None:
        with mock.patch.object(themelights, "THEMES_FILE", config.APP_DIR / "design" / "screensavers" / "themes.js"):
            themelights._cache.update(mtime=None, themes={})
            self.assertIn("01-molten-chrome", themelights.themes())

    def test_every_real_row_plays(self) -> None:
        """The thirteen gradient and shape themes (51 to 63) each name a row a show can play."""
        with mock.patch.object(themelights, "THEMES_FILE", config.APP_DIR / "design" / "screensavers" / "themes.js"):
            themelights._cache.update(mtime=None, themes={})
            named = {k: v for k, v in themelights.themes().items() if v.get("lights")}
            self.assertGreaterEqual(len(named), 13)
            for theme_id, entry in named.items():
                with self.subTest(theme_id):
                    self.assertTrue((Path(config.APP_DIR) / "design" / "screensavers" / f"{theme_id}.html").exists())
                    wallshow.theme_show(theme_id, entry["name"], themelights.palette(theme_id, at_night=False))

    def test_a_bad_row_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            wallshow.theme_show("51-dusk-train", "Dusk train", ["red", "blue"])

    def test_the_phone_does_not_list_a_themes_show(self) -> None:
        wallshow.theme_show("51-dusk-train", "Dusk train", ROW)
        self.assertNotIn("theme:51-dusk-train", [w["name"] for w in wallshow.catalogue()])


class TheRoomFollowsTheScreenTests(_Theme):

    def test_the_room_plays_the_theme_while_it_shows_and_comes_back_after(self) -> None:
        out = themelights.follow(BED, True, "51-dusk-train")
        self.assertEqual(out["following"], "51-dusk-train")
        self.assertEqual(wallshow.playing(BED), "theme:51-dusk-train")
        time.sleep(0.5)
        self.assertNotEqual(room(), self.before)
        themelights.follow(BED, False, None)
        wallshow.wait(BED)
        self.assertIsNone(wallshow.playing(BED))
        self.assertEqual(room(), self.before)

    def test_each_word_from_the_tv_keeps_it_going_and_silence_ends_it(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        with wallshow._lock:
            run = wallshow._runs[BED]
        first = run.until
        self.assertAlmostEqual(first - time.time(), themelights.KEEP_S, delta=5)
        time.sleep(0.1)
        themelights.follow(BED, True, "51-dusk-train")
        self.assertIs(wallshow._runs[BED], run, "the same show goes on, not a new one")
        self.assertGreater(run.until, first)

    def test_each_word_from_the_tv_reaches_the_lamp_bulbs_too(self) -> None:
        """The bulbs were told when their starts end. Without the new end they
        let the show go two minutes after the first one (2026-10-15)."""
        themelights.follow(BED, True, "51-dusk-train")
        run = wallshow._runs[BED]
        run.player = mock.Mock()
        themelights.follow(BED, True, "51-dusk-train")
        run.player.extend.assert_called_once_with(run.until)
        run.player = None

    def test_a_theme_with_no_row_ends_the_last_themes_show(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        themelights.follow(BED, True, "07-liquid-chrome")
        wallshow.wait(BED)
        self.assertIsNone(wallshow.playing(BED))

    def test_a_show_he_started_is_his(self) -> None:
        wallshow.start("ocean", room=BED)
        with mock.patch.object(themelights, "may_take", side_effect=lambda playing, *a: playing is None or playing.startswith("theme:")):
            themelights.follow(BED, True, "51-dusk-train")
            self.assertEqual(wallshow.playing(BED), "ocean")
            themelights.follow(BED, False, None)
        self.assertEqual(wallshow.playing(BED), "ocean", "and the screensaver going does not end it")

    def test_no_permission_no_show(self) -> None:
        with mock.patch.object(themelights, "may_take", return_value=False):
            themelights.follow(BED, True, "51-dusk-train")
        self.assertIsNone(wallshow.playing(BED))
        self.assertEqual(room(), self.before)

    def test_the_bedroom_tv_report_reaches_it(self) -> None:
        import server
        with mock.patch.object(themelights, "follow") as follow:
            server._tvos_standby_state({"on": True, "view": "51-dusk-train"})
            deadline = time.time() + 2
            while not follow.called and time.time() < deadline:
                time.sleep(0.02)
        follow.assert_called_once_with(BED, True, "51-dusk-train")


class NobodyToSeeItTests(_Theme):
    """Chris, 2026-10-20: "stop theme shows when the TV is off or nobody is
    home". The bedroom played one theme for three days with the TV off and
    nobody home, and Govee flagged the bulb and the bars."""

    def test_no_one_to_see_it_no_show(self) -> None:
        with mock.patch.object(themelights, "unseen", return_value="the TV is off"):
            out = themelights.follow(BED, True, "51-dusk-train")
        self.assertIsNone(out["following"])
        self.assertEqual(out["why"], "the TV is off")
        self.assertIsNone(wallshow.playing(BED))
        self.assertEqual(room(), self.before)

    def test_a_theme_playing_ends_when_he_leaves(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        with mock.patch.object(themelights, "unseen", return_value="nobody is home"):
            themelights.follow(BED, True, "51-dusk-train")
        wallshow.wait(BED)
        self.assertIsNone(wallshow.playing(BED))
        self.assertEqual(room(), self.before)

    def test_a_show_he_started_plays_on(self) -> None:
        wallshow.start("ocean", room=BED)
        with mock.patch.object(themelights, "unseen", return_value="nobody is home"):
            themelights.follow(BED, True, "51-dusk-train")
        self.assertEqual(wallshow.playing(BED), "ocean")


class UnseenTests(unittest.TestCase):

    def setUp(self) -> None:
        themelights._seen.clear()
        self.addCleanup(themelights._seen.clear)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cam = Path(folder.name) / "status.json"
        p = mock.patch.object(themelights, "CAM_STATUS", self.cam)
        p.start()
        self.addCleanup(p.stop)

    def cam_says(self, home: bool) -> None:
        self.cam.write_text(json.dumps({"home": home}))

    def test_the_bedroom_needs_him_home_and_the_tv_on(self) -> None:
        self.cam_says(True)
        with mock.patch.object(themelights.firetv, "awake", return_value=True):
            self.assertIsNone(themelights.unseen(BED))
        themelights._seen.clear()
        with mock.patch.object(themelights.firetv, "awake", return_value=False):
            self.assertEqual(themelights.unseen(BED), "the TV is off")
        themelights._seen.clear()
        with mock.patch.object(themelights.firetv, "awake", return_value=None):
            self.assertEqual(themelights.unseen(BED), "the TV is off", "a TV asleep for hours does not answer")
        themelights._seen.clear()
        self.cam_says(False)
        with mock.patch.object(themelights.firetv, "awake", return_value=True):
            self.assertEqual(themelights.unseen(BED), "nobody is home")

    def test_a_stale_or_missing_camera_proves_nothing(self) -> None:
        self.assertFalse(themelights.away())
        self.cam_says(False)
        old = time.time() - themelights.CAM_FRESH_S - 60
        import os
        os.utime(self.cam, (old, old))
        self.assertFalse(themelights.away())

    def test_the_living_room_asks_only_its_tv(self) -> None:
        """Aaron lives there too, and the guess of who is home is Chris's phones."""
        self.cam_says(False)
        with mock.patch.object(themelights.livingtv, "status", return_value={"reachable": True, "on": True}):
            self.assertIsNone(themelights.unseen(config.LIVING_ROOM))
        themelights._seen.clear()
        with mock.patch.object(themelights.livingtv, "status", return_value={"reachable": True, "on": False}):
            self.assertEqual(themelights.unseen(config.LIVING_ROOM), "the TV is off")

    def test_one_answer_lasts_a_while(self) -> None:
        self.cam_says(True)
        with mock.patch.object(themelights.firetv, "awake", return_value=True) as awake:
            themelights.unseen(BED)
            themelights.unseen(BED)
        self.assertEqual(awake.call_count, 1)

    def test_a_check_that_breaks_does_not_go_dark(self) -> None:
        self.cam_says(True)
        with mock.patch.object(themelights.firetv, "awake", side_effect=RuntimeError("adb")):
            self.assertIsNone(themelights.unseen(BED))


class TheBulbIsNotFloodedTests(unittest.TestCase):

    def test_a_bulb_takes_one_colour_a_second_at_most(self) -> None:
        """Ten a second, all day, and Govee called it abnormal (2026-10-18, 10-19)."""
        self.assertGreaterEqual(wallshow.BULB_S, 1.0)
        self.assertGreaterEqual(wallshow.RESEND_S, 10.0)


class MayTakeTests(unittest.TestCase):
    """themelights.may_take: when a theme may take the lights."""

    def test_a_lit_room_left_alone_is_taken(self) -> None:
        self.assertTrue(themelights.may_take(None, 2, 3600.0))

    def test_a_show_he_started_is_never_replaced(self) -> None:
        self.assertFalse(themelights.may_take("ocean", 3, 3600.0))

    def test_one_theme_gives_way_to_the_next(self) -> None:
        self.assertTrue(themelights.may_take("theme:52-aura", 3, 10.0))

    def test_a_dark_room_stays_dark(self) -> None:
        self.assertFalse(themelights.may_take(None, 0, 3600.0))

    def test_a_light_he_just_set_is_left_alone(self) -> None:
        self.assertFalse(themelights.may_take(None, 2, 60.0))
        self.assertTrue(themelights.may_take(None, 2, themelights.HAND_GRACE_S))

LIVING = config.LIVING_ROOM
BED_STRIP = "RGBIC TV Backlight"
LIVING_STRIP = "living room TV light"


def segments(name: str) -> list | None:
    for d in devmode.snapshot()["lights"]:
        if d["name"] == name:
            return d.get("segments")
    return None


class TheStripWearsTheScreenTests(_Theme):
    """Chris, 2026-10-15, "yes build 1 and 2": the strip behind the TV copies
    the moving picture of the theme, and the lamps loop the theme's row. The
    screensaver reads its own picture at each piece of the strip and sends
    those colours (wallshow.screen_frame)."""

    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(lambda: (wallshow.stop(LIVING), wallshow.wait(LIVING)))

    def frame(self, colour: str, n: int = 12) -> dict:
        return {BED_STRIP: colour * n}

    def test_the_strip_wears_the_screen_while_a_theme_plays(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        deadline = time.time() + 3
        while time.time() < deadline:
            self.assertEqual(wallshow.screen_frame(BED, self.frame("00ff00")), {"ok": True, "take": True})
            seen = segments(BED_STRIP)
            if seen and all(c == [0, 255, 0] for c in seen):
                break
            time.sleep(0.05)
        self.assertTrue(seen and all(c == [0, 255, 0] for c in seen), f"the strip shows {seen}")
        self.assertEqual(wallshow.status(BED)["screen"], [BED_STRIP], "and the status says so")

    def test_the_strip_glides_to_the_screen_and_back(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        run = wallshow._runs[BED]
        self.assertTrue(run.take_screen(BED_STRIP, [(250, 250, 250)] * 12))
        # The rest is worked on the show alone, with times of our own, so
        # its thread does not move the glide underneath the test.
        wallshow.stop(BED)
        wallshow.wait(BED)
        show, seen, at = [(10, 10, 10)] * 12, [(250, 250, 250)] * 12, 1000.0
        run.screen_w.clear()

        def strip_at(moment: float, sent: float | None) -> list:
            if sent is not None:
                run.screen[BED_STRIP] = (sent, seen)
            return run._screened(BED_STRIP, show, moment)

        self.assertEqual(strip_at(at, at), show, "the first moment is still the show's")
        half = strip_at(at + wallshow.SCREEN_FADE_S / 2, at + wallshow.SCREEN_FADE_S / 2)
        self.assertTrue(100 < half[0][0] < 160, half[0])
        self.assertEqual(strip_at(at + wallshow.SCREEN_FADE_S, at + wallshow.SCREEN_FADE_S)[0], (250, 250, 250))
        # The page goes quiet: the strip glides back to the show.
        quiet = at + wallshow.SCREEN_FADE_S + wallshow.SCREEN_FRESH_S + 0.2
        self.assertLess(strip_at(quiet, None)[0][0], 250)
        self.assertEqual(strip_at(quiet + wallshow.SCREEN_FADE_S, None), show)

    def test_no_theme_no_screen_on_the_strip(self) -> None:
        self.assertEqual(wallshow.screen_frame(BED, self.frame("00ff00")), {"ok": True, "take": False})
        wallshow.start("ocean", room=BED)
        self.assertEqual(wallshow.screen_frame(BED, self.frame("00ff00")), {"ok": True, "take": False},
                         "a show he started is never painted over")

    def test_a_frame_that_does_not_fit_the_strip_is_not_taken(self) -> None:
        themelights.follow(BED, True, "51-dusk-train")
        self.assertFalse(wallshow.screen_frame(BED, self.frame("00ff00", n=5))["take"])
        self.assertFalse(wallshow.screen_frame(BED, {"Bedroom bulb": "00ff00"})["take"])
        with self.assertRaises(ValueError):
            wallshow.screen_frame(BED, {BED_STRIP: "not a colour"})

    def test_the_bedroom_page_reaches_it(self) -> None:
        import server
        themelights.follow(BED, True, "51-dusk-train")
        self.assertTrue(server._tvos_standby_strip({"strips": self.frame("102030")})["take"])

    def test_the_living_room_leaves_its_strip_to_the_pc(self) -> None:
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        out = themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        self.assertEqual(out["following"], "51-dusk-train")
        run = wallshow._runs[LIVING]
        names = [m["name"] for m in run.cast]
        self.assertNotIn(LIVING_STRIP, names)
        self.assertTrue(names, "the lamps still play")

    def test_a_show_he_starts_takes_the_strip_back_from_the_pc(self) -> None:
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        told = []
        with mock.patch.object(wallshow, "_pc_lets_go", side_effect=told.append):
            themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
            run = wallshow._runs[LIVING]
            wallshow.start("ocean", room=LIVING)
            self.assertIs(wallshow._runs[LIVING], run, "the theme fades into his show")
            self.assertIn(LIVING_STRIP, [m["name"] for m in run.cast], "and the strip is his show's again")
            self.assertEqual(told, [LIVING], "the PC was told to stop first")
            wallshow.stop(LIVING)
            wallshow.wait(LIVING)
        self.assertEqual(told, [LIVING], "a show that holds the strip itself tells the PC nothing at its end")

    def test_the_end_of_a_theme_show_tells_the_pc(self) -> None:
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        told = []
        with mock.patch.object(wallshow, "_pc_lets_go", side_effect=told.append):
            themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
            themelights.follow(LIVING, False, None, screen_strip=True)
            wallshow.wait(LIVING)
            deadline = time.time() + 2
            while not told and time.time() < deadline:
                time.sleep(0.02)
        self.assertEqual(told, [LIVING])

    def test_the_pc_is_told_through_its_own_door(self) -> None:
        from homectl import livingroom_gateway
        seen = []

        class Answer:
            code = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b'{"ok": true}'

        def opener(request, timeout):
            seen.append((request.full_url, request.get_method(), request.headers.get("X-jarvis-gateway"), timeout))
            return Answer()
        gate = livingroom_gateway.Gateway("http://192.168.1.51:18140", "a" * 64, opener=opener)
        self.assertEqual(gate.strip_off(), 200)
        self.assertEqual(seen, [("http://192.168.1.51:18140/api/standby/strip-off", "POST", "a" * 64, 2.0)])
        self.assertEqual(gate.lampble(b"{}", path="/api/actions")[0], 404, "the door opens on its two paths only")

    def test_a_lamp_bulb_the_pc_cannot_reach_goes_back_to_its_look(self) -> None:
        """A theme never feeds a lamp bulb live colours (jagged); his own
        show still does, as before."""
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        run = wallshow._runs[LIVING]
        deadline = time.time() + 3
        while "Left lamp top" not in run.saved and time.time() < deadline:
            time.sleep(0.02)
        back = []
        with mock.patch.object(wallshow, "_back", side_effect=lambda name, look: back.append(name)):
            run._feed("Left lamp top")
            deadline = time.time() + 2
            while not back and time.time() < deadline:
                time.sleep(0.02)
        self.assertNotIn("Left lamp top", [m["name"] for m in run.live])
        self.assertNotIn("Left lamp top", run.followers, "no live feed")
        self.assertEqual(back, ["Left lamp top"])

    def test_without_the_pc_the_living_room_strip_plays_the_row(self) -> None:
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        themelights.follow(LIVING, True, "51-dusk-train")
        self.assertIn(LIVING_STRIP, [m["name"] for m in wallshow._runs[LIVING].cast])

    def test_the_living_room_report_answers_whether_to_drive_the_strip(self) -> None:
        import server
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()
        got = server._living_standby_state({"on": True, "view": "51-dusk-train", "strip": True})
        self.assertEqual(got, {"ok": True, "following": "51-dusk-train", "strip": True})
        got = server._living_standby_state({"on": False, "view": None, "strip": True})
        self.assertEqual(got, {"ok": True, "following": None, "strip": False})
        wallshow.wait(LIVING)
        self.assertIsNone(wallshow.playing(LIVING))
        got = server._living_standby_state({"on": True, "view": "../../etc", "strip": True})
        self.assertEqual(got["following"], None)


class TheLampPlugIsNotALightTests(unittest.TestCase):
    """The plug stays on so the lamp bulbs stay on the Wi-Fi: it never makes
    a dark living room count as lit."""

    def test_the_plug_does_not_count(self) -> None:
        plug = {"name": "Living room ikea lamp", "driver": "kasa", "room": LIVING}
        bulb = {"name": "Left lamp top", "room": LIVING}
        with mock.patch.object(lights, "inventory", return_value=[plug, bulb]), \
                mock.patch.object(lights, "feeds_lamps", side_effect=lambda d: d.get("driver") == "kasa"), \
                mock.patch.object(lights, "snapshot", return_value=[{"name": plug["name"], "on": True},
                                                                    {"name": bulb["name"], "on": False}]):
            self.assertEqual(themelights.lit(LIVING), 0)
        with mock.patch.object(lights, "inventory", return_value=[plug, bulb]), \
                mock.patch.object(lights, "feeds_lamps", side_effect=lambda d: d.get("driver") == "kasa"), \
                mock.patch.object(lights, "snapshot", return_value=[{"name": plug["name"], "on": True},
                                                                    {"name": bulb["name"], "on": True}]):
            self.assertEqual(themelights.lit(LIVING), 1)


class TheRemoteIsTheMasterTests(_Theme):
    """Chris, 2026-11-20: "The living room theme keeps changing and the
    lights don't seem to be working properly ... whatever we set on the
    remote is the master." In the living room a theme takes the lights only
    when it was picked on the remote after the last light set by hand, and
    no clock gives the room back to the theme."""

    def setUp(self) -> None:
        super().setUp()
        p = mock.patch.object(themelights, "may_take", REAL_MAY_TAKE)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: (wallshow.stop(LIVING), wallshow.wait(LIVING)))
        lights.set_light("all", room=LIVING, on=True, brightness=40, color="warm")
        lights.clear_claims()

    def times(self, hand: float, picked: float) -> None:
        now = time.time()
        config.update_state(hand_at={LIVING: now - hand}, theme_picked_at={LIVING: now - picked},
                            last_manual_at=now - hand)

    def test_a_light_set_on_the_remote_holds_past_any_grace(self) -> None:
        self.times(hand=5 * themelights.HAND_GRACE_S, picked=6 * themelights.HAND_GRACE_S)
        out = themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        self.assertIsNone(out["following"])
        self.assertIsNone(wallshow.playing(LIVING))

    def test_a_theme_never_picked_never_takes_the_lights(self) -> None:
        config.update_state(hand_at={}, theme_picked_at={}, last_manual_at=0.0)
        self.assertIsNone(themelights.follow(LIVING, True, "51-dusk-train")["following"])

    def test_a_theme_picked_after_the_light_takes_the_room(self) -> None:
        self.times(hand=60, picked=5)
        out = themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        self.assertEqual(out["following"], "51-dusk-train")
        self.assertEqual(wallshow.playing(LIVING), wallshow.THEME_PREFIX + "51-dusk-train")

    def test_a_light_set_while_the_theme_plays_ends_it(self) -> None:
        self.times(hand=60, picked=5)
        themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        self.times(hand=1, picked=5)
        out = themelights.follow(LIVING, True, "51-dusk-train", screen_strip=True)
        self.assertIsNone(out["following"])
        wallshow.wait(LIVING)
        self.assertIsNone(wallshow.playing(LIVING))

    def test_a_light_set_by_hand_is_stamped_for_its_room(self) -> None:
        config.update_state(hand_at={})
        lights.set_light("all", room=LIVING, on=True, brightness=30, color="warm")
        self.assertIn(LIVING, config.read_state()["hand_at"])
        self.assertNotIn(BED, config.read_state()["hand_at"])

    def test_the_bedroom_keeps_its_grace(self) -> None:
        self.assertTrue(themelights.may_take(None, 2, themelights.HAND_GRACE_S))
        self.assertFalse(themelights.may_take(None, 2, 60))

    def test_a_pick_on_the_remote_is_written_down_and_the_idle_rule_is_not(self) -> None:
        import server
        with mock.patch.object(server, "_living_tv_follow"):
            config.update_state(theme_picked_at={})
            server._living_after([{"type": "standby"}])
            self.assertNotIn(LIVING, config.read_state().get("theme_picked_at") or {})
            server._living_after([{"type": "ambient_settings", "saver": "75-under-the-sky"}])
            self.assertIn(LIVING, config.read_state()["theme_picked_at"])
            config.update_state(theme_picked_at={})
            server._living_after(json.dumps({"actions": [{"type": "standby", "scene": "75-under-the-sky"}]}))
            self.assertIn(LIVING, config.read_state()["theme_picked_at"])
