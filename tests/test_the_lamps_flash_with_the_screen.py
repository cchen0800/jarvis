"""A super theme's lamp bulbs flash when something on the screen reaches
their side.

Chris, 2026-10-23: "design a few super themes for the living room that
utilize the lights and moves/flashes maybe one light in each lamp next to the
tv everytime something moves". Of the moving previews: "build 1, 4, 5, 7 and
11". Bounce, Laser spin and Orbit are the three whose lamps join in.

What these hold. Each lamp bulb plays a round that the living room PC starts
again on a beat: the first step is the flash, so a start lands it at once.
The beat is on the PC's own clock, which the theme's page counts too, so the
screen and the bulbs agree with no message between them. The timings come
from the same motion as the shader's: a real bouncing ball, a beam that
points at the bulb, a moon at its furthest. tools/super_theme_check.mjs then
looks at the screen itself at every one of these moments.

No test here has a radio or a PC: a pretend PC stands in for both.
"""
from __future__ import annotations

import math
import time
import unittest
from types import SimpleNamespace

from . import support  # noqa: F401  (dev profile before any actuator import)
from .test_a_lamp_bulb_plays_the_show_by_itself import MID, MID_AT, TOP, TOP_AT, PretendPC, wait_for
from homectl import lampble, lampprog, lamps, themebeats, wallshow

SUPER = ("64-bounce", "65-laser-spin", "66-orbit")


class ARoundCutShortTests(unittest.TestCase):
    """lampprog.compile_keys: colours at moments of a round the PC starts
    again before the bulb gets to its end."""

    def setUp(self) -> None:
        self.keys = ((0.0, (255, 179, 64)), (0.85, (102, 72, 77)), (2.3, (36, 26, 82)))
        self.program = lampprog.compile_keys(self.keys, 24.0)

    def test_the_round_is_as_long_as_the_beat(self) -> None:
        self.assertEqual(self.program.loop_ms, 24000)
        self.assertEqual(self.program.loop_s, 24.0)

    def test_the_bulb_never_fades_back_into_the_flash_by_itself(self) -> None:
        """The way back to the first colour starts only after the beat has
        started the round again."""
        before_last = sum(self.program.ways()[:-1])
        self.assertGreater(before_last, 24.0 + 0.3)

    def test_each_key_lands_on_its_moment(self) -> None:
        for at, colour in self.keys:
            got = lampprog.plains(tuple(round(ch) for ch in self.program.at(at)))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got, colour)), 6, (at, got, colour))

    def test_the_first_step_is_the_flash(self) -> None:
        self.assertEqual(self.program.points[0], lampprog.levels((255, 179, 64)))

    def test_a_hold_is_never_a_way_of_no_levels(self) -> None:
        for here, there in zip(self.program.points, self.program.points[1:] + self.program.points[:1]):
            self.assertGreaterEqual(lampprog._far(here, there), 1)

    def test_nothing_is_quicker_than_a_program_may_be(self) -> None:
        self.assertLessEqual(max(self.program.speeds), lampprog.FLASH)
        lampprog.check(lampprog.blob(self.program.steps(0.0)[0]))

    def test_a_round_that_would_fade_back_before_the_beat_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            lampprog.Program(self.program.points, self.program.speeds, cut_ms=60_000)

    def test_keys_out_of_order_are_refused(self) -> None:
        with self.assertRaises(ValueError):
            lampprog.compile_keys(((0.0, (255, 0, 0)), (3.0, (0, 0, 0)), (2.0, (9, 9, 9))), 10.0)
        with self.assertRaises(ValueError):
            lampprog.compile_keys(((0.5, (255, 0, 0)),), 10.0)


class EveryBulbHasAPartTests(unittest.TestCase):
    """homectl/themebeats.py: each super theme gives all six bulbs a round."""

    def test_six_bulbs_in_each_super_theme(self) -> None:
        for theme in SUPER:
            parts = themebeats.bulbs(theme)
            self.assertEqual(sorted(parts), [(s, h) for s in range(2) for h in range(3)], theme)

    def test_every_round_fits_an_hour(self) -> None:
        """The page counts the PC's clock in seconds of the hour. A round
        that does not divide an hour would jump when the hour turns."""
        for theme in SUPER:
            for key, part in themebeats.bulbs(theme).items():
                self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0, (theme, key))
                self.assertLessEqual(len(part.program.points), lampprog.MOST_STEPS)
                self.assertLessEqual(max(part.program.speeds), lampprog.FLASH)

    def test_the_two_wallpapers_have_no_beats(self) -> None:
        self.assertFalse(themebeats.covers("67-glass-orbs"))
        self.assertFalse(themebeats.covers("68-glass-bloom"))
        self.assertFalse(themebeats.covers(None))


class BounceTests(unittest.TestCase):
    """The ball's hits are the hits of a real bouncing ball."""

    def test_the_formula_is_a_ball_that_bounces(self) -> None:
        """Move a ball step by step, turning it at every wall, and note each
        time it touches a side. Those are the bulbs' flashes."""
        r, a = themebeats.BOUNCE["radius"], themebeats.ASPECT
        (x, y), dt = themebeats.ball(0.0), 0.0005
        vx = (a - 2 * r) / (themebeats.BOUNCE["across"] / 2)
        vy = (1 - 2 * r) / (themebeats.BOUNCE["down"] / 2)
        seen, t = [(0.0, "left", y)], 0.0
        while t < themebeats.BOUNCE["loop"] - 0.05:     # the next round's first hit is at the loop
            t += dt
            x, y = x + vx * dt, y + vy * dt
            if x >= a - r and vx > 0:
                seen.append((t, "right", y)); vx = -vx
            if x <= r and vx < 0:
                seen.append((t, "left", y)); vx = -vx
            if y >= 1 - r and vy > 0:
                vy = -vy
            if y <= r and vy < 0:
                vy = -vy
            # The shader's ball is where the stepped ball is.
            if abs(t * 1000 - round(t * 1000)) < 1e-6 and round(t * 1000) % 500 == 0:
                bx, by = themebeats.ball(t)
                self.assertAlmostEqual(bx, x, delta=0.01)
                self.assertAlmostEqual(by, y, delta=0.01)
        sides = [h for h in themebeats.bounce_hits() if h["side"]]
        self.assertEqual(len(seen), len(sides))
        for (t, side, y), hit in zip(seen, sides):
            self.assertAlmostEqual(t, hit["t"], delta=0.01)
            self.assertEqual(side, hit["side"])
            self.assertAlmostEqual(y, hit["y"], delta=0.01)

    def test_each_bulb_flashes_once_a_round_in_the_balls_new_colour(self) -> None:
        sides = [h for h in themebeats.bounce_hits() if h["side"]]
        parts = themebeats.bulbs("64-bounce")
        for hit in sides:
            part = parts[(themebeats.SIDES.index(hit["side"]), min(2, int(hit["y"] * 3)))]
            self.assertAlmostEqual(part.offset_s, hit["t"])
            flash = tuple(int(hit["colour"][i:i + 2], 16) for i in (0, 2, 4))
            self.assertEqual(part.program.points[0], lampprog.levels(flash))
        self.assertEqual(len({(h["side"], min(2, int(h["y"] * 3))) for h in sides}), 6)

    def test_the_ball_takes_a_new_colour_at_every_wall(self) -> None:
        hits = themebeats.bounce_hits()
        colours = themebeats.BOUNCE["colours"]
        self.assertEqual(len(hits), 14)
        for j, h in enumerate(hits):
            self.assertEqual(h["colour"], colours[(j + 1) % len(colours)])
        # A whole round is two turns of the colours, so the next round starts as this one did.
        self.assertEqual(len(hits) % len(colours), 0)


class LaserSpinTests(unittest.TestCase):

    def test_a_bulb_flashes_as_a_beam_points_at_it(self) -> None:
        a = themebeats.ASPECT
        for p in themebeats.laser_passes():
            side, height = themebeats.SIDES.index(p["side"]), themebeats.HEIGHTS.index(p["height"])
            beam = 2 * math.pi * p["t"] / themebeats.LASER["turn"]
            if p["colour"] == themebeats.LASER["colours"][1]:
                beam += math.pi
            to = ((a if side else 0.0) - a / 2, themebeats.SCREEN_Y[height] - 0.5)
            along = math.cos(beam) * to[0] + math.sin(beam) * to[1]
            across = math.cos(beam) * to[1] - math.sin(beam) * to[0]
            self.assertGreater(along, 0)
            self.assertAlmostEqual(across, 0.0, delta=1e-6)

    def test_the_first_beam_lands_on_the_beat_and_the_second_half_a_turn_later(self) -> None:
        turn = themebeats.LASER["turn"]
        for (side, height), part in themebeats.bulbs("65-laser-spin").items():
            one, two = (lampprog.levels(themebeats._rgb(c)) for c in themebeats.LASER["colours"])
            self.assertEqual(part.program.points[0], one)
            # The second beam: brightest within a tenth of a second of half a turn.
            moments = [k / 100 for k in range(int(turn * 100))]
            brightest = max(moments, key=lambda s: sum(min(a, b) for a, b in zip(part.program.at(s), two))
                            - sum(abs(a - b) for a, b in zip(part.program.at(s), two)))
            self.assertAlmostEqual(brightest, turn / 2, delta=0.1, msg=(side, height))


class OrbitTests(unittest.TestCase):

    def test_a_bulb_is_brightest_when_its_moon_is_furthest_out(self) -> None:
        for p in themebeats.moon_peaks():
            height = themebeats.HEIGHTS.index(p["height"])
            angle = 2 * math.pi * p["t"] / p["period"] + themebeats.ORBIT["phases"][height]
            self.assertAlmostEqual(math.sin(angle), 1.0 if p["side"] == "right" else -1.0, delta=1e-9)
            part = themebeats.bulbs("66-orbit")[(themebeats.SIDES.index(p["side"]), height)]
            at = (p["t"] - part.offset_s) % p["period"]
            moon = themebeats._rgb(p["colour"])
            got = lampprog.plains(tuple(round(ch) for ch in part.program.at(at)))
            self.assertLessEqual(max(abs(a - b) for a, b in zip(got, moon)), 8, (p, got))
            # Half a round away the bulb is dim.
            far = lampprog.plains(tuple(round(ch) for ch in part.program.at((at + p["period"] / 2) % p["period"])))
            self.assertLess(max(far), 70)


class TheBeatIsOnThePCsClockTests(unittest.TestCase):

    def test_a_beat_is_whole_rounds_plus_the_bulbs_offset(self) -> None:
        part = themebeats.bulbs("64-bounce")[(1, 1)]           # the right lamp's middle bulb, at 4 s
        now = 1_761_264_000_123.0
        first = themebeats.wall(part, now)
        self.assertGreaterEqual(first, now)
        self.assertLess(first - now, part.program.loop_ms)
        self.assertEqual((first - 4000) % 24000, 0)

    def test_the_pages_count_of_the_hour_is_the_same_count(self) -> None:
        """The page draws at (Date.now() % 3600000) / 1000 seconds. A bulb's
        round starts where that count, taken over the round, is its offset."""
        part = themebeats.bulbs("65-laser-spin")[(0, 0)]
        first = themebeats.wall(part, 1_761_264_000_000.0)
        page = (first % themebeats.HOUR_MS) / 1000
        self.assertAlmostEqual(page % themebeats.LASER["turn"], part.offset_s, delta=0.001)

    def test_a_bulb_leaving_the_show_gets_the_colour_it_shows(self) -> None:
        part = themebeats.bulbs("64-bounce")[(0, 0)]           # the left lamp's top bulb, at 0 s
        self.assertEqual(themebeats.colour(part, 24000 * 1000), lampprog.plains(part.program.points[0]))
        self.assertLess(max(themebeats.colour(part, 24000 * 1000 + 12000)), 90)


class ThePlayerKeepsThePCsBeatTests(unittest.TestCase):
    """homectl/lampble.py: a bulb in `wall` is told a beat of the PC's clock."""

    def setUp(self) -> None:
        self.pc = PretendPC(ahead=7.5)
        self.player = lampble.Player(self.pc, time.time() + 600)
        self.addCleanup(self.player.stop)
        parts = themebeats.bulbs("64-bounce")
        self.top, self.mid = parts[(0, 0)], parts[(0, 1)]

    def play(self) -> None:
        self.player.play(self.top.program, {TOP: 0.0, MID: 0.0}, time.time(),
                         each={TOP: self.top.program, MID: self.mid.program},
                         wall={TOP: self.top.offset_s, MID: self.mid.offset_s})

    def test_a_new_bulb_wears_the_dim_colour_then_waits_for_its_beat(self) -> None:
        self.player.add(TOP, TOP_AT)
        self.player.add(MID, MID_AT)
        asked = (time.time() + 7.5) * 1000
        self.play()
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(MID_AT, "beat")) == 1 and len(self.pc.said_to(TOP_AT, "beat")) == 1), self.pc.told)
        for addr, part in ((TOP_AT, self.top), (MID_AT, self.mid)):
            words = [line.split()[0] for a, line in self.pc.told if a == addr]
            self.assertEqual(words, ["fast", "colour", "load", "beat"])
            self.assertEqual(self.pc.said_to(addr, "colour")[0], "colour %d %d %d" % lampprog.plains(part.program.points[-1]))
            _, first, every, _ = self.pc.said_to(addr, "beat")[0].split()
            self.assertEqual(int(every), 24000)
            self.assertEqual((int(first) - round(part.offset_s * 1000)) % 24000, 0)
            self.assertGreaterEqual(int(first), asked)
            self.assertLess(int(first) - asked, 24000 + 3000)

    def test_a_bulb_that_plays_already_gets_no_colour(self) -> None:
        """A new speed or a P3 that came back plays the same rounds again:
        the bulb keeps playing, and the new beat lands where the old one did."""
        self.player.add(TOP, TOP_AT)
        self.play()
        self.assertTrue(wait_for(lambda: self.player.playing() == [TOP]), self.pc.told)
        first = self.pc.said_to(TOP_AT, "beat")[0].split()
        self.play()
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 2), self.pc.told)
        self.assertEqual(len(self.pc.said_to(TOP_AT, "colour")), 1)
        again = self.pc.said_to(TOP_AT, "beat")[1].split()
        self.assertEqual((int(again[1]) - int(first[1])) % 24000, 0)


class TheShowGivesEachBulbItsPartTests(unittest.TestCase):
    """homectl/wallshow.py: a super theme's show hands its lamp bulbs their rounds."""

    def setUp(self) -> None:
        # A theme's show stays in SHOWS: take ours out, or the next test reads 17 shows.
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])

    def cast(self) -> list[dict]:
        return [{"name": b["name"], "matter": 1, "point": lamps.point(b["name"]), "light": {"id": b["device"]}}
                for b in lamps.bulbs()]

    def test_a_super_themes_show_knows_its_beats(self) -> None:
        name = wallshow.theme_show("64-bounce", "Bounce", ["6a8cff", "a070ff", "ff5a8a", "ff7a40", "ffb340"])
        self.assertEqual(wallshow.SHOWS[name]["beats"], "64-bounce")
        plain = wallshow.theme_show("67-glass-orbs", "Glass orbs", ["ff7a6a", "ffa880", "b080ff", "7a5aff", "3a7aff"])
        self.assertIsNone(wallshow.SHOWS[plain]["beats"])

    def test_each_lamp_bulb_gets_the_part_for_where_it_sits(self) -> None:
        wallshow.theme_show("66-orbit", "Orbit", ["ffc46a", "ff9a8a", "d07aff", "8a9aff", "4ad8ff"])
        run = SimpleNamespace(name=wallshow.THEME_PREFIX + "66-orbit", cast=self.cast())
        got = wallshow._Run._beats(run)
        parts = themebeats.bulbs("66-orbit")
        self.assertEqual(len(got), 6)
        self.assertIs(got["Left lamp top"], parts[(0, 0)])
        self.assertIs(got["Right lamp bottom"], parts[(1, 2)])
        self.assertIs(got["Right lamp middle"], parts[(1, 1)])

    def test_the_bulbs_are_told_their_own_rounds_on_the_pcs_beat(self) -> None:
        name = wallshow.theme_show("65-laser-spin", "Laser spin", ["ff4f8b", "c04aff", "8a4aff", "4a8aff", "3fd8ff"])
        cast = self.cast()
        asked = {}
        run = SimpleNamespace(name=name, cast=cast, scores=[], score_due=0.0, began=time.time(), until=time.time() + 60,
                              programmed={m["name"] for m in cast}, clock=(0.0, 0.0, 1.0),
                              player=SimpleNamespace(play=lambda *a, **k: asked.update(k), until=0))
        run._loop_s = lambda: wallshow._Run._loop_s(run)
        run._score = lambda at: wallshow._Run._score(run, at)
        run._beats = lambda: wallshow._Run._beats(run)
        wallshow._Run._conduct(run, time.time())
        parts = themebeats.bulbs("65-laser-spin")
        self.assertEqual(asked["wall"]["Left lamp middle"], parts[(0, 1)].offset_s)
        self.assertIs(asked["each"]["Right lamp top"], parts[(1, 0)].program)
        self.assertEqual(len(asked["wall"]), 6)


if __name__ == "__main__":
    unittest.main()
