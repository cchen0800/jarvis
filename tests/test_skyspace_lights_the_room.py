"""Skyspace: the TV is an opening to the sky, and the lamps light the room.

Chris, 2026-10-26, from a page of moving previews
(claude.ai/artifact/6pAm3DzR2F9dn85jfDApvh): "sky space is fine". After
James Turrell's sky rooms: the TV shows one calm sky colour, and the lamp
bulbs light the room a colour that sets it off, so the sky seems to change
more than it does.

What these hold. Six pairs of sky and room (data/skyspace.json), a new one
every 100 s, ten minutes in all, on the living room PC's clock. Every bulb
wears the room, the top bulb a touch lighter, both lamps alike, gliding with
no flash and never through grey. The page's shader is written from the same
pairs. A bulb that joins the ten minute round starts on the right colour at
once, not at the round's next start. tools/super_theme_check.mjs looks at
the screen as each pair begins.

No test here has a radio or a PC: a pretend PC stands in for both.
"""
from __future__ import annotations

import colorsys
import json
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from . import support  # noqa: F401  (dev profile before any actuator import)
from .test_a_lamp_bulb_plays_the_show_by_itself import TOP, TOP_AT, PretendPC, wait_for
from homectl import lampble, lampprog, lamps, themebeats, wallshow

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "design" / "screensavers" / "07-skyspace.html"
SKY = themebeats.SKYSPACE
ID = "07-skyspace"
LIGHTS = ["ff9a48", "ff6b8c", "ffb87a", "ff7057", "db52c7"]


def hsv(rgb):
    return colorsys.rgb_to_hsv(*(c / 255 for c in rgb))


def apart(a, b) -> float:
    d = abs(hsv(a)[0] - hsv(b)[0]) * 360 % 360
    return min(d, 360 - d)


class TheRoomWearsTheRoomColourTests(unittest.TestCase):

    def setUp(self) -> None:
        self.parts = themebeats.bulbs(ID)

    def test_six_bulbs_both_lamps_alike_on_the_hour(self) -> None:
        self.assertEqual(sorted(self.parts), [(s, h) for s in range(2) for h in range(3)])
        for height in range(3):
            left, right = self.parts[(0, height)], self.parts[(1, height)]
            self.assertIs(left.program, right.program)
            self.assertEqual(left.offset_s, right.offset_s)
        self.assertEqual(themebeats.sky_loop(), SKY["change"] * len(SKY["pairs"]))

    def test_every_round_fits_an_hour_and_a_bulb_with_a_step_to_spare(self) -> None:
        """A step to spare: a bulb that joins mid-round plays one step more."""
        for key, part in self.parts.items():
            self.assertEqual(themebeats.HOUR_MS % part.program.loop_ms, 0, key)
            self.assertLess(len(part.program.points), lampprog.MOST_STEPS, key)
            self.assertLessEqual(max(part.program.speeds), lampprog.FLASH, key)
            lampprog.check(lampprog.blob(part.program.steps(0.0)[0]))
            lampprog.check(lampprog.blob(part.program.steps(321.0)[0]))

    def test_each_pair_begins_in_its_room_colour(self) -> None:
        for height in range(3):
            rooms = themebeats.sky_rooms(height)
            for k, want in enumerate(rooms):
                for side in range(2):
                    got = themebeats.colour(self.parts[(side, height)], k * SKY["change"] * 1000 + 3_600_000 * 470_000)
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(got, want)), 8, (height, k, side, got, want))

    def test_the_top_bulb_is_lighter_than_the_bottom_one(self) -> None:
        for k in range(len(SKY["pairs"])):
            top, bottom = themebeats.sky_rooms(0)[k], themebeats.sky_rooms(2)[k]
            self.assertGreater(sum(top), sum(bottom), k)
            self.assertLessEqual(apart(top, bottom), 12, k)

    def test_no_bulb_flashes(self) -> None:
        """A change of colour takes at least 40 seconds, so nothing pulses."""
        for key, part in self.parts.items():
            for (at, here), (later, there) in zip(part.keys, part.keys[1:]):
                if lampprog._far(lampprog.levels(here), lampprog.levels(there)) > 8:
                    self.assertGreaterEqual(later - at, 40, (key, at))

    def test_no_change_passes_through_grey(self) -> None:
        """Blue to amber the straight way is grey in the middle. Every moment
        of the round keeps its colour."""
        for key, part in self.parts.items():
            for s in range(0, int(themebeats.sky_loop()), 5):
                got = themebeats.colour(part, s * 1000)
                self.assertGreater(hsv(got)[1], 0.3, (key, s, got))

    def test_the_round_starts_where_it_ends(self) -> None:
        for key, part in self.parts.items():
            self.assertEqual(part.keys[-1][1], part.keys[0][1], key)
            self.assertGreater(part.keys[-1][0], part.program.loop_s - 1, key)


class ThePageDrawsTheSamePairsTests(unittest.TestCase):

    def setUp(self) -> None:
        self.page = PAGE.read_text()

    def test_every_sky_is_in_the_shader(self) -> None:
        self.assertIn("const float CHANGE=%d.;" % SKY["change"], self.page)
        self.assertIn("vec3 sky(float i){i=mod(i,%d.);" % len(SKY["pairs"]), self.page)
        for pair in SKY["pairs"]:
            rgb = ",".join(f"{int(pair['sky'][k:k + 2], 16) / 255:.3f}".rstrip("0").rstrip(".") or "0" for k in (0, 2, 4))
            self.assertIn("vec3(%s)" % rgb, self.page, pair["name"])
        self.assertNotIn("\n#SKYSPACE\n", self.page)

    def test_the_page_counts_the_pcs_clock(self) -> None:
        self.assertIn("Date.now() % 3600000", self.page)
        self.assertIn("t/CHANGE", self.page)

    def test_the_clock_is_not_the_hero(self) -> None:
        self.assertIn("--clock-size:128px", self.page)

    def test_it_is_the_newest_theme_in_the_list(self) -> None:
        text = (ROOT / "design" / "screensavers" / "themes.js").read_text()
        rows = json.loads(text[text.index("["):text.rindex("]") + 1])
        ids = [r["id"] for r in rows]
        self.assertEqual(ids.count(ID), 1)
        # Newer themes come after it (99 Puff flower, 2026-10-26), but it
        # still comes after every theme that was there before it.
        self.assertGreater(ids.index(ID), ids.index("69-clouds"))
        row = rows[ids.index(ID)]
        self.assertEqual(row["group"], "Super")
        self.assertEqual(row["lights"], LIGHTS)


class AJoiningBulbStartsOnTheRightColourTests(unittest.TestCase):
    """homectl/lampble.py: a ten minute round is joined where the PC's clock
    is. Waiting for its next start would leave a bulb on the wrong colour for
    up to ten minutes."""

    def setUp(self) -> None:
        self.pc = PretendPC(ahead=7.5)
        self.player = lampble.Player(self.pc, time.time() + 1200)
        self.addCleanup(self.player.stop)
        self.part = themebeats.bulbs(ID)[(0, 0)]

    def test_a_new_bulb_joins_now_and_keeps_the_pcs_round(self) -> None:
        self.player.add(TOP, TOP_AT)
        asked = time.time() + 7.5
        self.player.play(self.part.program, {TOP: 0.0}, time.time(),
                         each={TOP: self.part.program}, wall={TOP: self.part.offset_s})
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 2), self.pc.told)
        once, again = (line.split() for line in self.pc.said_to(TOP_AT, "beat"))
        # It starts at once, not at the round's next start, and wears no
        # waiting colour first.
        self.assertEqual(once[2:], ["0", "0"])
        self.assertLess(abs(int(once[1]) / 1000 - asked), 3.0)
        self.assertEqual(self.pc.said_to(TOP_AT, "colour"), [])
        # Its first program is the round from that moment on.
        loads = self.pc.said_to(TOP_AT, "load")
        start = int(once[1]) / 1000
        joined = {"load " + " ".join(lampprog.packets(self.part.program.steps((start - self.part.offset_s + d) % 600)[0]))
                  for d in (-0.01, 0.0, 0.01)}
        self.assertIn(loads[0], joined)
        self.assertEqual(loads[1], "load " + " ".join(lampprog.packets(self.part.program.steps(0.0)[0])))
        # Then a start every ten minutes, on the PC's whole rounds, at most
        # one level early.
        self.assertEqual(int(again[2]), 600_000)
        early = (round(self.part.offset_s * 1000) - int(again[1])) % 600_000
        self.assertLess(early, 3000)

    def test_a_short_round_still_waits_for_its_beat(self) -> None:
        bounce = themebeats.bulbs("64-bounce")[(0, 0)]
        self.player.add(TOP, TOP_AT)
        self.player.play(bounce.program, {TOP: 0.0}, time.time(), each={TOP: bounce.program}, wall={TOP: bounce.offset_s})
        self.assertTrue(wait_for(lambda: len(self.pc.said_to(TOP_AT, "beat")) == 1), self.pc.told)
        words = [line.split()[0] for a, line in self.pc.told if a == TOP_AT]
        self.assertEqual(words, ["fast", "colour", "load", "beat"])


class TheShowHandsTheBulbsTheirRoundsTests(unittest.TestCase):

    def setUp(self) -> None:
        # A theme's show stays in SHOWS: take ours out, or the next test reads 17 shows.
        self.addCleanup(lambda: [wallshow.SHOWS.pop(k) for k in list(wallshow.SHOWS) if k.startswith(wallshow.THEME_PREFIX)])

    def test_each_bulb_is_told_its_round_on_the_pcs_beat(self) -> None:
        name = wallshow.theme_show(ID, "Skyspace", LIGHTS)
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
        self.assertIs(asked["each"]["Right lamp bottom"], parts[(1, 2)].program)
        self.assertEqual(set(asked["wall"].values()), {0.0})


if __name__ == "__main__":
    unittest.main()
