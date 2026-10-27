"""Clay clock: the time as big clay digits that melt into the next one.

Chris, 2026-10-27, set a rule for every theme from that day: "I want the
time to be the main thing and then nice text font, the one used in the under
the sky theme ... I don't want any boxes. I want it to be all flat against
the screen and make all themes like that from now on." Clay clock is the
first theme made to it. Its digits are fat 3D tubes in Puff flower's colours
(tools/clay_clock.js), and a change moves each point of the old digit to the
same point of the new one, so a digit melts into the next and never cuts.

What these hold. The page is made by tools/glow_themes.py and carries the
engine in it. The time is the biggest thing; the words are Geist, flat, and
each said once; For you is the theme's own, so the TV keeps its box away.
Every digit is one stroke of the same length, so any digit can become any
other. The seconds stand on the same floor as the hours and minutes.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "design" / "screensavers" / "99-clay-clock.html"
CLAY_JS = ROOT / "tools" / "clay_clock.js"
FRAME_JS = ROOT / "design" / "screensavers" / "frame.js"
STANDBY_JS = ROOT / "tvos" / "standby.js"
BLOOM = ROOT / "tools" / "bloom_look.glsl"
ID = "99-clay-clock"
LIGHTS = ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"]


class ThePageTests(unittest.TestCase):

    def setUp(self) -> None:
        self.page = PAGE.read_text()

    def test_the_engine_is_in_the_page_not_beside_it(self) -> None:
        """The TVs' servers hand out only the theme files they know."""
        self.assertIn(CLAY_JS.read_text(), self.page)
        self.assertNotIn('src="clay_clock.js"', self.page)

    def test_the_clay_wears_the_bloom_look(self) -> None:
        self.assertIn(BLOOM.read_text(), self.page)
        self.assertIn("bloomTone(v_s+u_hue-t*BLOOM_SPEED,n,rd,v_ao)", CLAY_JS.read_text())

    def test_every_word_is_geist_and_light_on_the_dark_ground(self) -> None:
        self.assertIn('--ui-font:"Geist"', self.page)
        self.assertIn("--ink:#f6f4fb", self.page)

    def test_no_word_sits_in_a_box(self) -> None:
        """No card, panel, blur or background behind any of the theme's words."""
        style = self.page[self.page.index("<style>"):self.page.index("</style>")]
        for rule in re.findall(r"\.cc[\w-]*\{[^}]*\}", style):
            for word in ("background", "backdrop-filter", "blur(", "border-radius", "box-shadow"):
                self.assertNotIn(word, rule, rule)

    def test_for_you_is_the_themes_own(self) -> None:
        self.assertIn('data-for-you="own"', self.page)
        self.assertIn("changed.has('forYou')", self.page)

    def test_each_thing_is_said_once(self) -> None:
        """The frame's cards stay hidden; the theme writes the story, the weather and the song once."""
        self.assertIn(".fr-cards{display:none}", self.page)
        for part in ("cc-title", "cc-now", "cc-days", "cc-np", "cc-fy-rows"):
            self.assertEqual(self.page.count('class="%s"' % part), 1, part)

    def test_the_whole_story_shows(self) -> None:
        """The story in full: no line limit on the headline."""
        rule = re.search(r"\.cc-title\{[^}]*\}", self.page).group(0)
        self.assertNotIn("line-clamp", rule)

    def test_the_time_is_the_biggest_thing(self) -> None:
        big = int(re.search(r"const BIG = (\d+), SMALL = (\d+);", self.page).group(1))
        small = int(re.search(r"const BIG = (\d+), SMALL = (\d+);", self.page).group(2))
        fonts = [int(n) for n in re.findall(r"\.cc[\w-]*\{[^}]*font-size:(\d+)px", self.page)]
        self.assertGreater(min(big, small), 5 * max(fonts))

    def test_the_seconds_stand_on_the_same_floor(self) -> None:
        self.assertIn("const sy = y + (BIG - SMALL) / 2", self.page)

    def test_it_moves_at_sixty_frames(self) -> None:
        self.assertIn("Frame.fps = 60;", self.page)

    def test_no_long_dash(self) -> None:
        self.assertNotIn(chr(0x2014), self.page)

    def test_it_is_last_in_the_list_once(self) -> None:
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        self.assertEqual([r["id"] for r in rows].count(ID), 1)
        self.assertEqual(rows[-1]["id"], ID)
        self.assertEqual(rows[-1]["lights"], LIGHTS)


class TheDigitsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.js = CLAY_JS.read_text()

    def test_there_is_a_stroke_for_every_digit(self) -> None:
        glyphs = self.js[self.js.index("const GLYPHS = {"):self.js.index("\n  };\n", self.js.index("const GLYPHS = {"))]
        for d in range(10):
            self.assertRegex(glyphs, r"\n    %d: " % d)

    def test_every_digit_is_one_line_of_the_same_points(self) -> None:
        """So any digit can become any other, point for point."""
        self.assertIn("const p = even(round(even(raw, 600), 60), N)", self.js)
        self.assertIn("const RINGS = CAP + N + LIP + INSIDE + 2", self.js)

    def test_a_change_moves_the_clay_it_never_cuts(self) -> None:
        self.assertIn("function blend(a, b, k, out)", self.js)
        self.assertIn("out.p[i][c] = pa[c] + (pb[c] - pa[c]) * e;", self.js)

    def test_every_digit_is_one_height(self) -> None:
        self.assertIn("const want = (-.5 + (seen(q) - lo) / (hi - lo)) * STRETCH * c;", self.js)

    def test_the_view_drifts_on_the_hours_clock(self) -> None:
        for period in map(int, re.findall(r"Math\.sin\(TAU \* t / (\d+)", self.js)):
            self.assertEqual(3600 % period, 0, period)


class TheTVLetsATheme(unittest.TestCase):
    """data-for-you="own": the TV sends the lines and keeps its panel away."""

    def test_the_frame_carries_for_you(self) -> None:
        self.assertIn("const PARTS = ['weather', 'music', 'lights', 'headline', 'forYou'];", FRAME_JS.read_text())

    def test_no_sample_line_reaches_a_tv(self) -> None:
        """On a TV For you starts empty: a TV page that sends none shows none."""
        self.assertIn("forYou: window.parent !== window ? [] : [", FRAME_JS.read_text())

    def test_the_tv_sends_the_lines_and_keeps_its_panel_away(self) -> None:
        js = STANDBY_JS.read_text()
        self.assertIn("const ownForYou=()=>isTheme(scene) && themeSays('forYou')==='own';", js)
        self.assertIn("const list=ownForYou()?[]:forYouList();", js)
        self.assertIn("forYou:forYouList().map(", js)


if __name__ == "__main__":
    unittest.main()
