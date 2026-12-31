"""One theme on every screen, and a page to keep or delete themes.

Chris, 2026-10-09: "make it so that themes match when the screen is unlocked
and match on remote app so that the screensaver matches", and "a page ...
where I can favorite and delete themes I don't like".

What these tests hold:

- a favourite and a deleted theme are kept on the Mini, one list for both
  rooms, and only real theme ids get in, whoever wrote the file;
- both TVs read the lists (the bedroom in its screensaver data, the living
  room through the P3's helper on the Mini), and a guest cannot change them;
- every screensaver choice has its three posters, the stills the phone wears
  behind its glass and the Themes page shows, and only those names are served;
- every theme has its card, the 640x360 picture of it with its words that
  the phone's Home and Settings show;
- the TV page says what rests under its home screen, so the phone can wear it.

The picture staying under the home screen after a wake, and the home clock
wearing a theme's type, are checked in a browser engine in
tests/test_the_big_clock_grows_out_of_the_small_one.py.
"""
from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, wallpapers

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
CHRIS = "chris@example.com"
AARON = "aaronmhung@gmail.com"


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """The width and height a JPEG says it has, read from its frame header."""
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker, length = data[i + 1], int.from_bytes(data[i + 2:i + 4], "big")
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + length
    return None


def _bridge():
    spec = importlib.util.spec_from_file_location("lights_bridge_for_prefs", ROOT / "livingroom" / "bridge" / "lights_bridge.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FavouriteAndDeletedThemes(unittest.TestCase):
    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp())
        self.file = self.home / "apps" / "homectl" / "var" / "theme_prefs.json"
        self.file.parent.mkdir(parents=True)
        p = patch.object(wallpapers, "PREFS_FILE", self.file)
        p.start()
        self.addCleanup(p.stop)

    def test_a_theme_is_starred_deleted_and_brought_back(self) -> None:
        self.assertEqual(wallpapers.theme_prefs(), {"favorites": [], "deleted": []})
        wallpapers.set_theme_pref("74-cloud-door", favorite=True)
        wallpapers.set_theme_pref("12-moon-sea", favorite=True)
        got = wallpapers.set_theme_pref("08-test-pattern", deleted=True)
        self.assertEqual(got["prefs"], {"favorites": ["74-cloud-door", "12-moon-sea"], "deleted": ["08-test-pattern"]})
        # Deleting a favourite takes its star off; starring a deleted theme brings it back.
        got = wallpapers.set_theme_pref("12-moon-sea", deleted=True)
        self.assertEqual((got["favorite"], got["deleted"]), (False, True))
        got = wallpapers.set_theme_pref("08-test-pattern", favorite=True)
        self.assertEqual(got["prefs"], {"favorites": ["74-cloud-door", "08-test-pattern"], "deleted": ["12-moon-sea"]})
        wallpapers.set_theme_pref("12-moon-sea", deleted=False)
        wallpapers.set_theme_pref("74-cloud-door", favorite=False)
        self.assertEqual(wallpapers.theme_prefs(), {"favorites": ["08-test-pattern"], "deleted": []})

    def test_only_a_real_theme_and_a_real_change(self) -> None:
        for theme in ("99-not-a-theme", "smiski", "flow", "", None, "../server", "<b>"):
            with self.assertRaises(ValueError, msg=str(theme)):
                wallpapers.set_theme_pref(theme, favorite=True)
        with self.assertRaises(ValueError):
            wallpapers.set_theme_pref("74-cloud-door")
        # A file somebody edited by hand: only theme ids the TV has get through.
        self.file.write_text(json.dumps({"favorites": ["74-cloud-door", "74-cloud-door", "../x", 5, "99-gone"],
                                         "deleted": "08-test-pattern"}))
        self.assertEqual(wallpapers.theme_prefs(), {"favorites": ["74-cloud-door"], "deleted": []})
        self.file.write_text("not json")
        self.assertEqual(wallpapers.theme_prefs(), {"favorites": [], "deleted": []})

    def test_both_tvs_and_the_phone_read_the_same_lists(self) -> None:
        wallpapers.set_theme_pref("77-blue-hill-town", favorite=True)
        wallpapers.set_theme_pref("13-marquee", deleted=True)
        want = {"favorites": ["77-blue-hill-town"], "deleted": ["13-marquee"]}
        self.assertEqual(server._tvos_standby()["themePrefs"], want)

        def no_call(*args, **kwargs):
            raise OSError("no room in a test")
        bridge = _bridge()
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(bridge.ambient(no_call)["themePrefs"], want)
            self.file.write_text(json.dumps({"favorites": ["77-blue-hill-town", "bad id"], "deleted": [7]}))
            self.assertEqual(bridge.ambient(no_call)["themePrefs"], {"favorites": ["77-blue-hill-town"], "deleted": []},
                             "the helper checks the file again itself")
        self.file.unlink()
        with patch.object(Path, "home", return_value=self.home):
            self.assertEqual(bridge.ambient(no_call)["themePrefs"], {"favorites": [], "deleted": []})
        # The living room's own copy keeps only theme ids.
        text = (ROOT / "livingroom" / "ambient.mjs").read_text()
        self.assertIn("themePrefs: themePrefs(result.themePrefs)", text)

    def test_a_guest_cannot_change_them(self) -> None:
        with patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})):
            self.assertFalse(server.api_allowed("/wallpapers/themes", "127.0.0.1", "", proxied=True, sso=AARON))
            self.assertTrue(server.api_allowed("/wallpapers/themes", "127.0.0.1", "", proxied=True, sso=CHRIS))


class EveryChoiceHasItsPosters(unittest.TestCase):
    """tools/theme_posters.mjs makes them. A theme added without them shows
    the small tile on the phone, softer, so a test asks for them."""

    def choices(self) -> list[str]:
        return [t["id"] for t in wallpapers.themes()] + ["smiski-day", "smiski-night", "smiski-dark", "flow", "aurora", "sky"]

    def test_each_has_a_full_a_tall_and_a_tile(self) -> None:
        for name in self.choices():
            for end in ("", "-tall", "-tile"):
                path = THEMES / "posters" / f"{name}{end}.jpg"
                self.assertTrue(path.is_file(), path.name)
                self.assertTrue(server.THEME_POSTER.match(f"posters/{name}{end}.jpg"), path.name)
        size = sum(p.stat().st_size for p in (THEMES / "posters").glob("*.jpg"))
        # 36 MB since the Future themes (2026-11-18): dithered dots, halftone
        # and fine lines stay large as JPEGs, about 5.6 MB for twenty.
        # 37 MB since the New Year's fireworks (2026-12-31).
        self.assertLess(size, 37_000_000, "the posters stay small enough to push")

    def test_each_theme_has_its_card(self) -> None:
        """Chris, 2026-11-03: "make sure all the theme cards line up to what
        the theme is". A card is thumbs/ID.jpg, made by
        `tools/theme_posters.mjs --cards`: 640x360, sharp in the phone's two
        columns. A card made the old way (shot.sh and sips) is 320x180."""
        for name in [t["id"] for t in wallpapers.themes()]:
            path = THEMES / "thumbs" / f"{name}.jpg"
            self.assertTrue(path.is_file(), path.name)
            self.assertEqual(jpeg_size(path.read_bytes()), (640, 360), path.name)
            self.assertLess(path.stat().st_size, 80_000, path.name)

    def test_only_poster_names_are_served(self) -> None:
        for bad in ("posters/../server.py", "posters/12-moon-sea.png", "posters/x.jpg", "posters/12-moon-sea.jpeg",
                    "posters/smiski-noon.jpg", "posters/74-cloud-door-source.jpg/x"):
            self.assertIsNone(server.THEME_POSTER.match(bad), bad)


class ThePhoneWearsTheTvsScreensaver(unittest.TestCase):
    def test_the_phone_reads_what_rests_under_the_home_screen(self) -> None:
        js = (ROOT / "web" / "remote.js").read_text()
        # What the TV shows asleep, then what rests under its home screen,
        # then the room's pick.
        self.assertRegex(js, re.escape("a?.sleeping ? a.view : null, a?.under"))
        self.assertIn("'/tvos/themes/posters/' + p + (innerHeight > innerWidth ? '-tall' : '') + '.jpg'", js)
        os_js = (ROOT / "tvos" / "os.js").read_text()
        self.assertIn("under=saver?.under||null", os_js, "the bedroom page says what is under its home screen")


if __name__ == "__main__":
    unittest.main()
