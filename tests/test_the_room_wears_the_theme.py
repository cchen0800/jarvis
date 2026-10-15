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
                  mock.patch.object(themelights, "may_take", return_value=True)):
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