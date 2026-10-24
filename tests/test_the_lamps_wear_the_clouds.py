"""The Clouds theme: each lamp bulb wears the cloud passing its lamp.

Chris, 2026-10-24, from his own picture of pastel clouds: "make the clouds a
variety of similar colors but with enough contrast and similarity move
across the screen with the colors starting at the lamp and ending at the
other, utilize the govee strip as well".

What these hold. Three rows of clouds drift right on the living room PC's
clock (data/clouds.json). Each bulb height follows one row, and each bulb
plays a round that glides from cloud to cloud as the row passes its lamp.
The right lamp plays the left lamp's round, late by the time the row takes
to drift from one lamp to the other, so a colour starts at one lamp and ends
at the other. The page's shader is written from the same rows, and its strip
looks a third of the way down for its top run. tools/super_theme_check.mjs
looks at the screen as each cloud passes the middle.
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
PAGE = ROOT / "design" / "screensavers" / "69-clouds.html"
ROWS = themebeats.CLOUDS["rows"]
HERE, THERE = -themebeats.CLOUDS["out"], themebeats.ASPECT + themebeats.CLOUDS["out"]


def hue(rgb) -> float:
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb))[0] * 360


def apart(a, b) -> float:
    d = abs(hue(a) - hue(b)) % 360
    return min(d, 360 - d)


class EveryBulbWearsARowTests(unittest.TestCase):

    def test_six_bulbs_and_each_height_follows_its_own_row(self) -> None:
        parts = themebeats.bulbs("69-clouds")
        self.assertEqual(sorted(parts), [(s, h) for s in range(2) for h in range(3)])
        for height, row in enumerate(ROWS):
            for side in range(2):
                self.assertEqual(parts[(side, height)].program.loop_s, row["loop"], (side, height))

    def test_every_round_fits_an_hour_and_a_bulb(self) -> None:
        for key, part in themebeats.bulbs("69-clouds").items():
            self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0, key)
            self.assertLessEqual(len(part.program.points), lampprog.MOST_STEPS, key)
            self.assertLessEqual(max(part.program.speeds), lampprog.FLASH, key)
            lampprog.check(lampprog.blob(part.program.steps(0.0)[0]))

    def test_a_row_comes_round_whole(self) -> None:
        """A row drifts its own width in one round, so the page's count of
        the hour starting again moves no cloud."""
        for row in ROWS:
            self.assertEqual(3600 % row["loop"], 0, row["name"])
            width = row["speed"] * row["loop"]
            ends = [(c - w, c + w) for c, w, *_ in sorted(row["clouds"])]
            self.assertGreaterEqual(ends[0][0] + width, ends[-1][1] - 0.2, row["name"])

    def test_no_bulb_flashes(self) -> None:
        """A bulb glides from one cloud to the next: no change of colour
        is quicker than a second and a half."""
        for key, part in themebeats.bulbs("69-clouds").items():
            ways = part.program.ways()
            for (at, here), (later, there) in zip(part.keys, part.keys[1:]):
                if lampprog._far(lampprog.levels(here), lampprog.levels(there)) > 40:
                    self.assertGreaterEqual(later - at, 1.5, (key, at, here, there))


class AColourCrossesTheRoomTests(unittest.TestCase):

    def test_the_right_lamp_shows_what_the_left_lamp_showed(self) -> None:
        """Late by the time the row takes from one lamp to the other."""
        parts = themebeats.bulbs("69-clouds")
        for height, row in enumerate(ROWS):
            late = (THERE - HERE) / row["speed"]
            for now in (1_761_264_000_000.0, 1_761_264_033_700.0, 1_761_264_101_250.0):
                left = themebeats.colour(parts[(0, height)], now)
                right = themebeats.colour(parts[(1, height)], now + late * 1000)
                self.assertLessEqual(max(abs(a - b) for a, b in zip(left, right)), 3, (row["name"], now))

    def test_a_bulb_wears_the_cloud_passing_its_lamp(self) -> None:
        """When a cloud's middle stands at a lamp, that lamp's bulb shows
        the cloud's colour."""
        parts = themebeats.bulbs("69-clouds")
        for height, row in enumerate(ROWS):
            for c, w, _, _, _, left, right in row["clouds"]:
                want = themebeats._mix(themebeats._rgb(left), themebeats._rgb(right), 0.5)
                for side, x in ((0, HERE), (1, THERE)):
                    t = ((x - c) / row["speed"]) % row["loop"]
                    got = themebeats.colour(parts[(side, height)], t * 1000)
                    self.assertLessEqual(apart(got, want), 25, (row["name"], c, side, got, want))

    def test_a_gap_of_sky_is_blue(self) -> None:
        parts = themebeats.bulbs("69-clouds")
        row = ROWS[0]
        clouds = sorted(row["clouds"])
        (c0, w0, *_), (c1, w1, *_) = clouds[0], clouds[1]
        middle = ((c0 + w0) + (c1 - w1)) / 2
        t = ((HERE - middle) / row["speed"]) % row["loop"]
        got = themebeats.colour(parts[(0, 0)], t * 1000)
        self.assertLessEqual(apart(got, themebeats._rgb(row["sky"])), 15, got)

    def test_the_round_starts_where_it_ends(self) -> None:
        """The PC starts each round again on its beat: the bulb is on its
        first colour already, so the start is not seen."""
        for key, part in themebeats.bulbs("69-clouds").items():
            self.assertEqual(part.keys[-1][1], part.keys[0][1], key)
            self.assertGreater(part.keys[-1][0], part.program.loop_s - 1, key)


class ThePageDrawsTheSameRowsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.page = PAGE.read_text()

    def test_every_cloud_is_in_the_shader(self) -> None:
        for r, row in enumerate(ROWS):
            self.assertIn(f"if(r=={r}){{sp={row['speed']};W={row['speed'] * row['loop']:.4f};ba={row['base']};", self.page)
            for k, (c, w, tall, *_rest) in enumerate(row["clouds"]):
                self.assertIn(f"if(r=={r}&&k=={k}){{g=vec4({c},{w},{tall},", self.page)
        self.assertNotIn("\n#CLOUDS\n", self.page)

    def test_the_page_counts_the_pcs_clock(self) -> None:
        self.assertIn("Date.now() % 3600000", self.page)
        self.assertIn("sp*t", self.page)

    def test_the_strips_top_run_looks_at_the_clouds(self) -> None:
        self.assertIn("Frame.edgeTop = 0.32;", self.page)
        frame = (ROOT / "design" / "screensavers" / "frame.js").read_text()
        self.assertIn("box(u, v < 0 && top ? top : v)", frame)

    def test_the_theme_is_in_the_list(self) -> None:
        # It was the newest theme when it came; newer ones go after it.
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = {r["id"]: r for r in json.loads(text[text.index("["):text.rindex("]") + 1])}
        self.assertIn("69-clouds", rows)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{6}", rows["69-clouds"]["lights"][0]))


class TheShowHandsTheBulbsTheirRoundsTests(unittest.TestCase):

    def setUp(self) -> None:
        # A theme's show stays in SHOWS: take ours out, or the next test reads 17 shows.
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])

    def test_each_bulb_is_told_its_row_on_the_pcs_beat(self) -> None:
        name = wallshow.theme_show("69-clouds", "Clouds", ["5a88ea", "94e0f6", "ffc840", "ff9a8a", "c4b8ff"])
        self.assertEqual(wallshow.SHOWS[name]["beats"], "69-clouds")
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
        parts = themebeats.bulbs("69-clouds")
        self.assertEqual(len(asked["wall"]), 6)
        self.assertIs(asked["each"]["Left lamp top"], parts[(0, 0)].program)
        self.assertEqual(asked["wall"]["Right lamp bottom"], parts[(1, 2)].offset_s)


if __name__ == "__main__":
    unittest.main()
