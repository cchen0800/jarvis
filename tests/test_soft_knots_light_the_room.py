"""Soft knots: three soft knots on a calm gradient, and the lamps wear its sides.

Chris, 2026-10-26, with a picture of a pale blue clay knot: "lets make
another theme like this with another chiller gradient in the background that
works the living room p3 lights". From a wireframe: "three of these exact
knots, one in frame two that look too big for the frame", "they are all the
same size".

What these hold. Six pairs of colours (data/knots.json), a new one every
100 s, ten minutes in all, on the living room PC's clock. The screen runs
from the pair's left colour at its left edge to its right colour at its
right edge, and each lamp wears its own side, in the same hue and stronger,
the top bulb a touch lighter, gliding with no flash and never through grey.
The page's shader is written from the same pairs. The knots are one model
drawn three times at one size, and every way they move comes round in a
time that divides an hour, so the hour starting again is not seen.
tools/super_theme_check.mjs looks at the screen's edges as each pair begins.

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
DATA = themebeats.KNOTS
ID = "99-soft-knots"
LIGHTS = ["8a70e0", "4f8ed8", "38b0a6", "5cb050", "d86e98"]


def rgb(code: str) -> tuple[int, int, int]:
    return tuple(int(code[k:k + 2], 16) for k in (0, 2, 4))  # type: ignore


def hsv(c):
    return colorsys.rgb_to_hsv(*(v / 255 for v in c))


def apart(a, b) -> float:
    d = abs(hsv(a)[0] - hsv(b)[0]) * 360 % 360
    return min(d, 360 - d)


class EachLampWearsItsSideTests(unittest.TestCase):

    def setUp(self) -> None:
        self.parts = themebeats.bulbs(ID)

    def test_six_bulbs_on_a_ten_minute_round(self) -> None:
        self.assertTrue(themebeats.covers(ID))
        self.assertEqual(sorted(self.parts), [(s, h) for s in range(2) for h in range(3)])
        self.assertEqual(themebeats.knot_loop(), DATA["change"] * len(DATA["pairs"]))
        for key, part in self.parts.items():
            self.assertEqual(part.offset_s, 0.0, key)
            self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0, key)

    def test_every_round_fits_a_bulb_with_a_step_to_spare(self) -> None:
        for key, part in self.parts.items():
            self.assertLess(len(part.program.points), lampprog.MOST_STEPS, key)
            self.assertLessEqual(max(part.program.speeds), lampprog.FLASH, key)
            lampprog.check(lampprog.blob(part.program.steps(0.0)[0]))
            lampprog.check(lampprog.blob(part.program.steps(321.0)[0]))

    def test_the_two_lamps_differ_as_the_two_sides_do(self) -> None:
        for height in range(3):
            self.assertIsNot(self.parts[(0, height)].program, self.parts[(1, height)].program)

    def test_each_pair_begins_in_its_lamp_colour(self) -> None:
        for side in range(2):
            for height in range(3):
                for k, want in enumerate(themebeats.knot_lamps(side, height)):
                    got = themebeats.colour(self.parts[(side, height)], k * DATA["change"] * 1000 + 3_600_000 * 470_000)
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 8, (side, height, k, got, want))

    def test_a_lamp_is_the_hue_of_its_side_of_the_screen(self) -> None:
        for pair in DATA["pairs"]:
            for side in ("left", "right"):
                lamp, screen = rgb(pair["lamp_" + side]), rgb(pair[side])
                self.assertLessEqual(apart(lamp, screen), 25, (pair["name"], side))
                # Stronger than the screen: a pale colour on a bulb is white.
                self.assertGreater(hsv(lamp)[1], hsv(screen)[1] * 2, (pair["name"], side))

    def test_the_screen_is_calm(self) -> None:
        """Pale and soft: no strong colour on the screen itself."""
        for pair in DATA["pairs"]:
            for side in ("left", "right"):
                h, s, v = hsv(rgb(pair[side]))
                self.assertLess(s, 0.2, pair["name"])
                self.assertGreater(v, 0.7, pair["name"])

    def test_the_top_bulb_is_lighter_than_the_bottom_one(self) -> None:
        for side in range(2):
            for k in range(len(DATA["pairs"])):
                top, bottom = themebeats.knot_lamps(side, 0)[k], themebeats.knot_lamps(side, 2)[k]
                self.assertGreater(sum(top), sum(bottom), (side, k))
                self.assertLessEqual(apart(top, bottom), 12, (side, k))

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

    def test_the_screen_check_looks_at_both_edges_of_every_pair(self) -> None:
        passes = themebeats.flashes()[ID]
        self.assertEqual(len(passes), 2 * len(DATA["pairs"]))
        self.assertEqual({p["side"] for p in passes}, {"left", "right"})


class ThePageDrawsTheSamePairsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.page = PAGE.read_text()

    def test_every_colour_is_in_the_shader(self) -> None:
        self.assertIn("const float CHANGE=%d.;" % DATA["change"], self.page)
        self.assertIn("vec3 kl(float i){i=mod(i,%d.);" % len(DATA["pairs"]), self.page)
        self.assertIn("vec3 kr(float i){i=mod(i,%d.);" % len(DATA["pairs"]), self.page)
        for pair in DATA["pairs"]:
            for side in ("left", "right"):
                v3 = ",".join(f"{int(pair[side][k:k + 2], 16) / 255:.3f}".rstrip("0").rstrip(".") or "0" for k in (0, 2, 4))
                self.assertIn("vec3(%s)" % v3, self.page, (pair["name"], side))
        self.assertNotIn("\n#KNOTS\n", self.page)

    def test_the_page_counts_the_pcs_clock(self) -> None:
        self.assertIn("Date.now() % 3600000", self.page)
        self.assertIn("s/CHANGE", self.page)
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

    def test_it_is_the_newest_theme_in_the_list(self) -> None:
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        self.assertEqual([r["id"] for r in rows].count(ID), 1)
        self.assertEqual(rows[-1]["id"], ID)
        self.assertEqual(rows[-1]["group"], "Super")
        self.assertEqual(rows[-1]["lights"], LIGHTS)


class TheKnotsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.js = KNOTS_JS.read_text()

    def test_every_motion_comes_round_in_an_hour(self) -> None:
        line = re.search(r"const SPIN = (\d+), TILT = (\d+), TURN = (\d+), DRIFT_X = (\d+), DRIFT_Y = (\d+);", self.js)
        self.assertIsNotNone(line)
        for period in map(int, line.groups()):
            self.assertEqual(3600 % period, 0, period)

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
        self.assertEqual(set(asked["wall"].values()), {0.0})


if __name__ == "__main__":
    unittest.main()
