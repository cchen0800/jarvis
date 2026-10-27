"""Soft knots: three knots in Puff flower's look, and every light slides through its colours.

Chris, 2026-10-26, with a picture of a pale blue clay knot: "lets make
another theme like this with another chiller gradient in the background that
works the living room p3 lights". From a wireframe: "three of these exact
knots, one in frame two that look too big for the frame", "they are all the
same size". Then: "give it the color scheme of the flower but like a darker
one, make the background a smooth gradient that is moving and synced up to
all the lights for both rooms". Then, 2026-10-27: "make this the same color
and exact style of the rose ... i like this style and want to make
variations of the flower like this knot".

What these hold. The page is Puff flower's look: its pale ground, its dark
words and dot clock, and its ten colours running along each knot
(tools/bloom_look.glsl). The lights keep the slide: six of the flower's
colours (data/knots.json) cross from the left lamp to the right one, a stop
every 100 s, ten minutes in all, on the hour's clock. Every lamp bulb plays
the one round, started when the stop reaches its lamp at its height, so a
colour leaves the left lamp, passes behind the TV, arrives at the right lamp
and runs down each lamp. Every other light in either room (the bedroom's
bulb and light bars) wears the slide at its place on the same clock.
Nothing flashes and nothing goes through grey. The knots are one model drawn
three times at one size, and every way they move comes round in a time that
divides an hour.

No test here has a radio or a PC.
"""
from __future__ import annotations

import colorsys
import json
import re
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from . import support  # noqa: F401  (dev profile before any actuator import)
from homectl import lampprog, lamps, themebeats, wallshow

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "design" / "screensavers" / "99-soft-knots.html"
KNOTS_JS = ROOT / "tools" / "knots.js"
FLOWER_PAGE = ROOT / "design" / "screensavers" / "99-puff-flower.html"
BLOOM = ROOT / "tools" / "bloom_look.glsl"
DATA = themebeats.KNOTS
ID = "99-soft-knots"
LIGHTS = ["e8183c", "f03c8c", "f0a020", "a0f014", "2a50ff"]
FLOWER = ["e73451", "ffcbdf", "fff2c8", "88b808", "4171ff"]
CHANGE = DATA["change"]


def rgb(code: str) -> tuple[int, int, int]:
    return tuple(int(code[k:k + 2], 16) for k in (0, 2, 4))  # type: ignore


def hsv(c):
    return colorsys.rgb_to_hsv(*(v / 255 for v in c))


def apart(a, b) -> float:
    d = abs(hsv(a)[0] - hsv(b)[0]) * 360 % 360
    return min(d, 360 - d)


def far(a, b) -> int:
    return max(abs(x - y) for x, y in zip(a, b))


class EachLampWearsItsEdgeTests(unittest.TestCase):

    def setUp(self) -> None:
        self.parts = themebeats.bulbs(ID)

    def test_six_bulbs_on_one_ten_minute_round(self) -> None:
        self.assertTrue(themebeats.covers(ID))
        self.assertEqual(sorted(self.parts), [(s, h) for s in range(2) for h in range(3)])
        self.assertEqual(themebeats.knot_loop(), CHANGE * len(DATA["stops"]))
        self.assertEqual(len({id(p.program) for p in self.parts.values()}), 1)
        for key, part in self.parts.items():
            self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0, key)
            self.assertTrue(0 <= part.offset_s < themebeats.knot_loop(), key)

    def test_every_round_fits_a_bulb_with_a_step_to_spare(self) -> None:
        for key, part in self.parts.items():
            self.assertLess(len(part.program.points), lampprog.MOST_STEPS, key)
            self.assertLessEqual(max(part.program.speeds), lampprog.FLASH, key)
            lampprog.check(lampprog.blob(part.program.steps(0.0)[0]))
            lampprog.check(lampprog.blob(part.program.steps(321.0)[0]))

    def test_a_colour_reaches_the_right_lamp_one_crossing_after_the_left(self) -> None:
        for height in range(3):
            gap = self.parts[(1, height)].offset_s - self.parts[(0, height)].offset_s
            self.assertAlmostEqual(gap % themebeats.knot_loop(), CHANGE * DATA["cross"], places=2)

    def test_a_colour_runs_down_each_lamp(self) -> None:
        """The top bulb is ahead of the middle one, and the middle of the bottom."""
        loop = themebeats.knot_loop()
        for side in range(2):
            top, mid, low = (self.parts[(side, h)].offset_s for h in range(3))
            self.assertAlmostEqual((mid - top) % loop, (low - mid) % loop, places=2)
            self.assertTrue(0 < (mid - top) % loop < 20, (side, top, mid))

    def test_each_lamp_wears_the_stop_at_its_edge(self) -> None:
        """When a stop reaches a lamp's edge of the slide, the lamp wears it."""
        hour = 3_600_000 * 470_000
        for (side, height), part in self.parts.items():
            for k, want in enumerate(themebeats.knot_lamps()):
                at = (k * CHANGE + part.offset_s) * 1000 + hour
                got = themebeats.colour(part, at)
                self.assertLessEqual(far(got, want), 8, (side, height, k, got, want))
                # And the slide's edge is at that stop then.
                ph = themebeats.knot_phase(float(side), 1 - themebeats.SCREEN_Y[height], (at / 1000) % 3600)
                off = (ph - k) % len(DATA["stops"])
                self.assertLess(min(off, len(DATA["stops"]) - off), 1e-3, (side, height, k, ph))

    def test_every_lamp_colour_is_strong(self) -> None:
        """A bulb's own full strength: a dim or pale colour reads as no colour."""
        for st in DATA["stops"]:
            lamp = rgb(st["lamp"])
            self.assertGreater(max(lamp), 225, st["name"])
            self.assertGreater(hsv(lamp)[1], 0.7, st["name"])

    def test_the_stops_are_the_flowers_colours(self) -> None:
        """Red, pink, cream, green and blue, as Puff flower's lights, and its
        navy, which a bulb can only show as indigo."""
        lamps_ = [rgb(st["lamp"]) for st in DATA["stops"]]
        for code in FLOWER:
            self.assertLessEqual(min(apart(rgb(code), lamp) for lamp in lamps_), 25, code)
        self.assertTrue(230 <= hsv(lamps_[-1])[0] * 360 <= 280, DATA["stops"][-1])

    def test_no_bulb_flashes(self) -> None:
        """A change of colour takes at least 40 seconds, so nothing pulses."""
        for key, part in self.parts.items():
            for (at, here), (later, there) in zip(part.keys, part.keys[1:]):
                if lampprog._far(lampprog.levels(here), lampprog.levels(there)) > 8:
                    self.assertGreaterEqual(later - at, 40, (key, at))

    def test_no_change_passes_through_grey(self) -> None:
        for key, part in self.parts.items():
            for s in range(0, int(themebeats.knot_loop()), 5):
                got = themebeats.colour(part, s * 1000)
                self.assertGreater(hsv(got)[1], 0.3, (key, s, got))

    def test_the_round_starts_where_it_ends(self) -> None:
        for key, part in self.parts.items():
            self.assertEqual(part.keys[-1][1], part.keys[0][1], key)
            self.assertGreater(part.keys[-1][0], part.program.loop_s - 1, key)

    def test_the_screen_check_leaves_it_out(self) -> None:
        """No screen draws the slide, so tools/super_theme_check.mjs has nothing to look at."""
        self.assertNotIn(ID, themebeats.flashes())


class EveryOtherLightWearsTheSlideTests(unittest.TestCase):
    """The bedroom's bulb and light bars, and any light that is not a lamp bulb."""

    def test_a_light_beside_the_tv_wears_the_lamp_on_that_side(self) -> None:
        loop = themebeats.knot_loop()
        for s in range(0, int(loop), 7):
            for side, x in ((0, -0.5), (1, 1.46)):
                got = themebeats.knot_paint(x, 0.5, s)
                lamp = themebeats.colour(themebeats.bulbs(ID)[(side, 1)], s * 1000)
                # The bulb fades in straight lines between its keys, so it is
                # near the picture, not on it: the same hue, give or take.
                self.assertLessEqual(apart(got, lamp), 30, (s, side, got, lamp))

    def test_the_middle_light_is_halfway_along(self) -> None:
        """A light with no place of its own wears the middle of the slide:
        the colour that was at the left lamp half a crossing before, give or
        take the bend in the front."""
        for s in range(0, 600, 17):
            mid = themebeats.knot_phase(0.5, 0.5, s)
            left = themebeats.knot_phase(0.0, 0.5, s - CHANGE * DATA["cross"] / 2)
            self.assertLessEqual(abs(mid - left), DATA["wave"] * DATA["cross"] + 1e-9, s)

    def test_the_picture_moves_and_never_jumps(self) -> None:
        last = themebeats.knot_paint(0.5, 0.5, 0)
        seen = {last}
        for tenth in range(1, 36_001):
            got = themebeats.knot_paint(0.5, 0.5, tenth / 10)
            # 8 of 255 in a tenth of a second at most: where a mix of two
            # strong colours meets the edge of what a bulb can show.
            self.assertLessEqual(far(got, last), 8, tenth)
            last = got
            seen.add(got)
        self.assertGreater(len(seen), 200)

    def test_the_hour_starting_again_is_not_seen(self) -> None:
        for x in (-0.5, 0.25, 0.5, 0.8, 1.46):
            self.assertLessEqual(far(themebeats.knot_paint(x, 0.4, 3599.99), themebeats.knot_paint(x, 0.4, 0.0)), 2, x)

    def test_the_show_paints_the_bedroom_lights(self) -> None:
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])
        name = wallshow.theme_show(ID, "Soft knots", LIGHTS)
        self.assertIs(wallshow.SHOWS[name]["paint"], themebeats.knot_paint)
        began = 1_793_000_000.0
        run = SimpleNamespace(name=name, began=began, scores=[], clock=(0.0, 0.0, 3.0), was=None, froms={},
                              taken=set(), saved={}, mutex=None)
        run._fade_in = lambda colour, t, key: colour
        for t in (5.0, 61.0, 333.0):
            got = wallshow._Run._colour(run, 0.5, 0.5, t, began + t, "Bedroom bulb")
            want = wallshow._full(tuple(ch / 255 for ch in themebeats.knot_paint(0.5, 0.5, (began + t) % 3600)))
            self.assertLessEqual(far(wallshow._bytes(got), wallshow._bytes(want)), 1, t)
            self.assertAlmostEqual(max(got), 1.0)     # one brightness

    def test_a_theme_that_does_not_paint_keeps_its_row(self) -> None:
        self.assertIsNone(themebeats.paint("69-clouds"))
        self.assertIsNone(themebeats.paint(None))


class ThePageIsTheFlowersLookTests(unittest.TestCase):

    def setUp(self) -> None:
        self.page = PAGE.read_text()
        self.flower = FLOWER_PAGE.read_text()

    def test_the_knots_wear_the_bloom_look(self) -> None:
        """The same module as the flower, colour running along the tube."""
        self.assertIn(BLOOM.read_text(), self.page)
        self.assertIn("vec3 c=bloomTone(v_s*", self.page)
        self.assertIn("-t*BLOOM_SPEED,n,rd,v_ao);", self.page)
        self.assertIn("vec3 bloomTone(float x,vec3 n,vec3 rd,float ao){", self.flower)

    def test_the_ground_is_night(self) -> None:
        """"like a night mode type of thing": one deep ink blue, darker than
        the flower's darkest band, with the flower's grain."""
        self.assertIn("const vec3 NIGHT=vec3(.0048,.0048,.0116);", self.page)
        self.assertIn("bloomScreen(NIGHT)+grain()*.29", self.page)
        self.assertNotIn("knotPhase", self.page)
        for mark in ("#KNOTS", "#BLOOM"):
            # The marker on a line of its own, as the page's shader text writes it.
            self.assertNotIn("\\n%s\\n" % mark, self.page, mark)
            self.assertNotIn("\n%s\n" % mark, self.page, mark)

    def test_the_words_and_clock_are_the_flowers_at_night(self) -> None:
        """Light words in Fredoka, and the time as round dots in pale colours."""
        self.assertIn("--ink:#f6f4fb", self.page)
        self.assertIn("window.DOT_INKS = ['#d9d6ff'", self.page)
        self.assertNotIn("window.DOT_INKS =", self.flower)
        self.assertIn("family=Fredoka:wght@500", self.page)
        for line in ("const PITCH = 4;", ".dot-clock{position:absolute;pointer-events:none}",
                     "family=Comfortaa:wght@700"):
            self.assertIn(line, self.page, line)
            self.assertIn(line, self.flower, line)

    def test_the_page_counts_the_pcs_clock(self) -> None:
        self.assertIn("Date.now() % 3600000", self.page)
        self.assertIn("Knots.start(`", self.page)
        self.assertIn("t => fixed ? (at + t) % 3600 : hour()", self.page)

    def test_the_knots_are_in_the_page_not_beside_it(self) -> None:
        """The TVs' servers hand out only the theme files they know."""
        self.assertNotIn('src="knots.js"', self.page)
        self.assertIn(KNOTS_JS.read_text(), self.page)

    def test_it_moves_at_sixty_frames(self) -> None:
        self.assertIn("Frame.fps = 60;", self.page)

    def test_the_panel_stands_away_from_the_clock(self) -> None:
        self.assertIn('data-for-you="left,bottom"', self.page)

    def test_it_is_in_the_list_once_with_its_lights(self) -> None:
        """It was the newest until Clay clock came after it (2026-10-27)."""
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        self.assertEqual([r["id"] for r in rows].count(ID), 1)
        row = next(r for r in rows if r["id"] == ID)
        self.assertEqual(row["group"], "Super")
        self.assertEqual(row["lights"], LIGHTS)


class TheKnotsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.js = KNOTS_JS.read_text()

    def test_every_motion_comes_round_in_an_hour(self) -> None:
        line = re.search(r"const SPIN = (\d+), TILT = (\d+), TURN = (\d+), DRIFT_X = (\d+), DRIFT_Y = (\d+);", self.js)
        self.assertIsNotNone(line)
        for period in map(int, line.groups()):
            self.assertEqual(3600 % period, 0, period)

    def test_every_change_of_shape_comes_round_in_an_hour(self) -> None:
        morph = re.search(r"bulgeEvery: (\d+),.*ovalEvery: (\d+),.*wringEvery: (\d+),", self.js, re.S)
        self.assertIsNotNone(morph)
        for period in map(int, morph.groups()):
            self.assertEqual(3600 % period, 0, period)

    def test_a_tube_grows_only_into_the_room_beside_it(self) -> None:
        """Bulges stop where two strands pass close, so they never cross."""
        self.assertIn("const GROW = (1 + MORPH.bulge) * (1 + MORPH.oval) - 1;", self.js)
        self.assertIn(".9 * (sum / n / (2 * Rt) - 1) / GROW", self.js)
        self.assertIn("float k=1.+a_m*(g*h-1.);", self.js)

    def test_three_knots_one_model_one_size(self) -> None:
        places = self.js[self.js.index("const KNOTS = ["):self.js.index("];", self.js.index("const KNOTS = ["))]
        self.assertEqual(places.count("{x:"), 3)
        self.assertEqual(self.js.count("g.drawElements("), 1)
        self.assertEqual(self.js.count("g.uniform1f(uScale,"), 1)

    def test_one_fits_and_two_run_off_the_edges(self) -> None:
        """The screen is 2 high and 3.56 wide; a knot reaches FIT from its middle."""
        fit = float(re.search(r"const FIT = ([\d.]+);", self.js).group(1))
        xs = [float(x) for x in re.findall(r"\{x: (-?[\d.]+), y:", self.js)]
        ys = [float(y) for y in re.findall(r", y: (-?[\d.]+), spin:", self.js)]
        half_w = 16 / 9
        inside = [abs(x) + fit <= half_w and abs(y) + fit <= 1 for x, y in zip(xs, ys)]
        self.assertEqual(inside, [False, True, False])
        left, right = min(range(3), key=lambda k: xs[k]), max(range(3), key=lambda k: xs[k])
        self.assertLess(ys[left], 0)    # low on the left
        self.assertGreater(ys[right], 0)  # high on the right, clear of the clock


class TheShowHandsEachLampItsSideTests(unittest.TestCase):

    def setUp(self) -> None:
        # A theme's show stays in SHOWS: take ours out, or the next test reads 17 shows.
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])

    def test_each_bulb_is_told_its_own_round(self) -> None:
        name = wallshow.theme_show(ID, "Soft knots", LIGHTS)
        self.assertEqual(wallshow.SHOWS[name]["beats"], ID)
        cast = [{"name": b["name"], "matter": 1, "point": lamps.point(b["name"]), "light": {"id": b["device"]}}
                for b in lamps.bulbs()]
        asked = {}
        run = SimpleNamespace(name=name, cast=cast, scores=[], score_due=0.0, began=time.time(), until=time.time() + 60,
                              programmed={m["name"] for m in cast}, clock=(0.0, 0.0, 1.0),
                              player=SimpleNamespace(play=lambda *a, **k: asked.update(k), until=0))
        run._loop_s = lambda: wallshow._Run._loop_s(run)
        run._score = lambda at: wallshow._Run._score(run, at)
        run._beats = lambda: wallshow._Run._beats(run)
        wallshow._Run._conduct(run, time.time())
        parts = themebeats.bulbs(ID)
        self.assertEqual(len(asked["wall"]), 6)
        self.assertIs(asked["each"]["Left lamp top"], parts[(0, 0)].program)
        self.assertIs(asked["each"]["Right lamp top"], parts[(1, 0)].program)
        self.assertIs(asked["each"]["Right lamp bottom"], parts[(1, 2)].program)
        self.assertEqual(asked["wall"]["Left lamp middle"], 0.0)
        self.assertEqual(asked["wall"]["Right lamp middle"], CHANGE * DATA["cross"])
        self.assertEqual(asked["wall"]["Left lamp top"], parts[(0, 0)].offset_s)


if __name__ == "__main__":
    unittest.main()
