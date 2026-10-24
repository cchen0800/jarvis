"""Dot flow (70) and Bokeh (76): the clock drawn inside the picture.

Chris, 2026-10-24, picked two looks from the Gradient Lab
(design/gradient-lab.html): "2 and 5". He wanted "really cool text in the
background that's gonna serve as the time and the weather", and then "never
make the time that big, rmr this is gonna be on a tv and there are other
things we are displaying which include the news". Then "make the graphics as
4K as possible".

What these hold. design/screensavers/lettering.js paints the clock and the
date into a picture the shader reads, at the frame's own size and place, at
the picture's own pixels up to 4K. The story, the weather and the song stay
words on the page, so the TV can read them and the frame fades them for the
home screen; the clock fades out of the shader with them. Frame.gl hands a
theme's pictures to texture units 1 and up, so the strip's reads on unit 0
never meet them. The blur is plain code: WebKit (the bedroom TV) drew a
canvas blur sharp and to the side.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
import server

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
IDS = ("70-dot-flow", "76-bokeh")


def rows() -> dict[str, dict]:
    text = (THEMES / "themes.js").read_text()
    return {r["id"]: r for r in json.loads(text[text.index("["):text.rindex("]") + 1])}


class TheTwoThemesTests(unittest.TestCase):

    def test_both_are_listed_with_a_row_for_the_lamps(self) -> None:
        listed = rows()
        for tid in IDS:
            with self.subTest(tid):
                self.assertIn(tid, listed)
                self.assertEqual(len(listed[tid]["lights"]), 5)
                self.assertTrue(all(re.fullmatch(r"[0-9a-f]{6}", c) for c in listed[tid]["lights"]))

    def test_each_page_loads_the_lettering_after_the_frame(self) -> None:
        for tid in IDS:
            with self.subTest(tid):
                page = (THEMES / f"{tid}.html").read_text()
                self.assertIn(f'data-id="{tid}"', page)
                self.assertLess(page.index('src="frame.js"'), page.index('src="lettering.js"'))
                self.assertIn("Lettering({", page)
                self.assertNotIn(chr(0x2014), page)

    def test_the_clock_is_never_bigger_than_the_frames(self) -> None:
        for tid in IDS:
            with self.subTest(tid):
                size = re.search(r"clock: \{[^}]*size: (\d+)", (THEMES / f"{tid}.html").read_text())
                self.assertIsNotNone(size)
                self.assertLessEqual(int(size.group(1)), 128)


class TheLetteringTests(unittest.TestCase):

    def setUp(self) -> None:
        self.js = (THEMES / "lettering.js").read_text()

    def test_the_clock_stands_where_the_frames_does(self) -> None:
        self.assertIn("CLOCK_X = 96, CLOCK_Y = 72", self.js)
        self.assertIn(".fr-top{position:absolute;left:96px;top:72px}", (THEMES / "frame.css").read_text())

    def test_the_words_go_with_the_home_screen(self) -> None:
        self.assertIn(".fr-home .lt-words{display:none}", self.js)
        self.assertIn("*u_words;}", self.js)
        self.assertIn("want = Frame.home ? 0 : 1", self.js)

    def test_the_words_follow_the_picture_up_to_4k(self) -> None:
        self.assertIn("const STEPS = [1280, 1920, 2560, 3840];", self.js)

    def test_the_blur_is_plain_code_not_a_canvas_filter(self) -> None:
        self.assertNotIn(".filter =", self.js)
        self.assertIn("function average(", self.js)


class BothTVsServeWhatAThemeLoadsTests(unittest.TestCase):
    """The first push of these two had lettering.js on the Mini but not in
    the servers' list of theme files, so the bedroom answered 404 for it."""

    def test_every_script_and_sheet_a_theme_loads_is_served_in_both_rooms(self) -> None:
        text = (ROOT / "livingroom" / "server.mjs").read_text()
        living = re.search(r"const THEME_FILE=/(.+?)/;", text).group(1).replace("\\/", "/")
        for page in sorted(THEMES.glob("[0-9][0-9]-*.html")):
            for name in re.findall(r'(?:src|href)="([a-z0-9-]+\.(?:js|css))"', page.read_text()):
                with self.subTest(page=page.name, file=name):
                    self.assertRegex(name, server.THEME_FILE)
                    self.assertRegex("/themes/" + name, living)


class TheFrameHandsOverPicturesTests(unittest.TestCase):

    def test_a_themes_pictures_sit_on_units_one_and_up(self) -> None:
        frame = (THEMES / "frame.js").read_text()
        self.assertIn("unit: pics.length + 1", frame)
        self.assertIn("if (pics.length) bindPics();", frame)
        self.assertIn("g.activeTexture(g.TEXTURE0);", frame)


if __name__ == "__main__":
    unittest.main()
