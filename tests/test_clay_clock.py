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

    def test_the_clay_is_painted_like_the_knots(self) -> None:
        """The reel's colours, run along the tube and changed a little across
        it, with the knots' numbers. No lamp, no creases, no pale edge
        (Chris, 2026-10-30: "try it on the clock now")."""
        js = CLAY_JS.read_text()
        self.assertIn(BLOOM.read_text(), self.page)
        self.assertIn("loopc(v_s+u_hue-t*BLOOM_SPEED+${ACROSS.toFixed(4)}*ring(dot(n,-rd)))*v_ao", js)
        for light in ("bloomTone", "bloomShade", "bloomLight", "BLOOM_LAV", "creases("):
            self.assertNotIn(light, js, light)
        knots = (ROOT / "tools" / "knots.js").read_text()
        for name in ("ACROSS", "DIM"):
            mine = re.search(r"\b%s = ([\d.]+)" % name, js).group(1)
            theirs = re.search(r"const %s = ([\d.]+);" % name, knots).group(1)
            self.assertEqual(float(mine), float(theirs), name)
        look = js[js.index("const LOOK = {"):js.index("};", js.index("const LOOK = {"))]
        reel = knots[knots.index("const REEL = {"):knots.index("place:", knots.index("const REEL = {"))]
        for key, shape in (("col", r"\[\[.*?\]\]"), ("pos", r"\[[^\]]*\]")):
            grab = lambda t: re.sub(r"\s", "", re.search(key + ": (" + shape + ")", t, re.S).group(1))
            self.assertEqual(grab(look), grab(reel), key)
        for key in ("smooth", "gam"):
            self.assertEqual(re.search(key + r": ([\d.]+)", look).group(1), re.search(key + r": ([\d.]+)", reel).group(1), key)

    def test_every_word_is_geist_and_light_on_the_dark_ground(self) -> None:
        self.assertIn('--ui-font:"Geist"', self.page)
        self.assertIn("--ink:#f6f4fb", self.page)

    def test_no_word_sits_in_a_box(self) -> None:
        """No card, panel, blur or background behind any of the theme's words.
        The week's bars (cc-bar, cc-fill) are no box: they hold no word, they
        are each day's low to high (2026-10-31)."""
        style = self.page[self.page.index("<style>"):self.page.index("</style>")]
        for rule in re.findall(r"\.cc[\w-]*\{[^}]*\}", style):
            if rule.startswith((".cc-bar{", ".cc-fill{")):
                self.assertNotIn("backdrop-filter", rule)
                continue
            for word in ("background", "backdrop-filter", "blur(", "border-radius", "box-shadow"):
                self.assertNotIn(word, rule, rule)

    def test_for_you_is_the_themes_own(self) -> None:
        self.assertIn('data-for-you="own"', self.page)
        self.assertIn("changed.has('forYou')", self.page)

    def test_each_thing_is_said_once(self) -> None:
        """The frame's cards stay hidden; the theme writes the news, the weather and the song once."""
        self.assertIn(".fr-cards{display:none}", self.page)
        for part in ("cc-stories", "cc-now", "cc-week", "cc-np", "cc-fy-rows"):
            self.assertEqual(self.page.count('class="%s"' % part), 1, part)

    def test_no_hours_row(self) -> None:
        """The next twelve hours went after a day (Chris, 2026-10-31: "too
        much weather"): the weather now above the time, the week below."""
        self.assertNotIn("cc-hour", self.page)

    def test_five_short_days(self) -> None:
        """Then the days went to five narrow columns, today's high and low
        only in the line above (Chris, 2026-10-31: "condense the weather
        more so it is not as long")."""
        self.assertIn("const week = Frame.days(5);", self.page)
        self.assertIn("grid-template-columns:repeat(5,104px)", self.page)
        self.assertNotIn("'Today'", self.page)

    def test_the_whole_story_shows(self) -> None:
        """Each story in full: no line limit on a headline. A story that does
        not fit stays out whole (fit), it is never cut short."""
        rule = re.search(r"\.cc-title\{[^}]*\}", self.page).group(0)
        self.assertNotIn("line-clamp", rule)

    def test_the_time_is_the_biggest_thing(self) -> None:
        big = int(re.search(r"const BIG = (\d+), SMALL = (\d+);", self.page).group(1))
        small = int(re.search(r"const BIG = (\d+), SMALL = (\d+);", self.page).group(2))
        fonts = [int(n) for n in re.findall(r"\.cc[\w-]*\{[^}]*font-size:(\d+)px", self.page)]
        # Since 2026-10-31 the forecast goes round the time ("a bigger expanded
        # forecast"): its temperature now is the biggest word, still under two
        # fifths of the seconds' height. Before, every word was under a fifth.
        self.assertGreater(min(big, small), 2.5 * max(fonts))

    def test_the_seconds_stand_on_the_same_floor(self) -> None:
        self.assertIn("const sy = y + (BIG - SMALL) / 2", self.page)

    def test_it_moves_at_sixty_frames(self) -> None:
        self.assertIn("Frame.fps = 60;", self.page)

    def test_no_long_dash(self) -> None:
        self.assertNotIn(chr(0x2014), self.page)

    def test_it_is_in_the_list_once(self) -> None:
        """Once, with its lights. The soft shapes (2026-11-05) came after it."""
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        self.assertEqual([r["id"] for r in rows].count(ID), 1)
        row = next(r for r in rows if r["id"] == ID)
        self.assertEqual(row["lights"], LIGHTS)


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
        self.assertIn("const PARTS = ['weather', 'music', 'lights', 'headline', 'headlines', 'forYou'];", FRAME_JS.read_text())

    def test_no_sample_story_reaches_a_tv(self) -> None:
        """On a TV the list of stories starts empty: a TV from before
        2026-10-31 sends none, and the theme then shows the one story it does."""
        frame = FRAME_JS.read_text()
        self.assertIn("data.headlines = window.parent !== window ? [] : fourFrom(0);", frame)
        page = (ROOT / "design" / "screensavers" / (ID + ".html")).read_text()
        self.assertIn("const list = (many.length ? many : [data.headline])", page)

    def test_the_tv_sends_the_week_the_hours_and_four_stories(self) -> None:
        js = STANDBY_JS.read_text()
        self.assertIn("days:nextDays(6),hours:nextHours()", js)
        self.assertIn("headlines:[0,1,2,3].slice(0,data.headlines.length).map(", js)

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
