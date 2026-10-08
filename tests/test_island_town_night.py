"""The town at night (D002).

`design/village/life.js` sends most of the town home to sleep when the sky
(`cycle.js`) is dark, and brings it out again at sunrise. A test here runs
the town in node through a whole turn of the sky and counts who is out of
doors at midday, at midnight and by mid-morning, and checks that the island
app tells the town how dark it is.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest

from homectl import config

NODE = shutil.which("node")
VILLAGE = config.APP_DIR / "design" / "village"


def out_of_doors(seed: int) -> dict:
    """Who is out of doors at each whole minute of one turn of the sky."""
    code = (f"import {{makeLife}} from '{VILLAGE / 'life.js'}';"
            f"import {{phase}} from '{VILLAGE / 'cycle.js'}';"
            f"const town = makeLife({{seed: {seed}}}), out = {{}};"
            "for (let f = 0; f <= 18000; f++) {"
            "  const m = (5 + f / 900) % 20;"
            "  town.night(phase(m * 60000).dark); town.step(1 / 15);"
            "  if (f % 900 === 0) out[Math.round(m) % 20] = town.folk.filter(w => !w.hidden).map(w => w.id);"
            "}"
            "console.log(JSON.stringify(out));")
    run = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
    if run.returncode:
        raise AssertionError(run.stderr)
    return {int(k): v for k, v in json.loads(run.stdout).items()}


@unittest.skipUnless(NODE, "no node on this machine")
class TheTownSleepsAtNight(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.days = [out_of_doors(seed) for seed in (13, 5)]

    def test_most_of_the_town_is_out_by_day(self) -> None:
        for out in self.days:
            self.assertGreaterEqual(len(out[5]), 45)

    def test_most_of_the_town_is_indoors_at_midnight(self) -> None:
        for out in self.days:
            self.assertLessEqual(len(out[15]), 15, out[15])

    def test_a_few_night_owls_stay_out(self) -> None:
        for out in self.days:
            self.assertGreaterEqual(len(out[15]), 5)

    def test_they_come_out_again_by_mid_morning(self) -> None:
        for out in self.days:
            self.assertGreaterEqual(len(out[4]), 43)

    def test_the_app_tells_the_town_how_dark_it_is(self) -> None:
        page = (VILLAGE / "theme.html").read_text()
        self.assertIn("world.night(", page)


def steered(dark: float) -> float:
    """How far a player's Smiski walks in 6 s of a stick that goes round,
    told to walk after a minute of the town at this darkness."""
    code = (f"import {{makeLife}} from '{VILLAGE / 'life.js'}';"
            f"const town = makeLife({{seed: 13}}), dark = {dark};"
            "town.night(dark); town.skip(60);"
            "const me = town.folk[3];"
            "town.drive(3, {state: 'walk'}); town.skip(1);"
            "let walked = 0, was = [me.x, me.z];"
            "for (let i = 1; i <= 60; i++) {"
            "  town.steer(3, [Math.sin(i / 10), Math.cos(i / 10)]);"
            "  for (let k = 0; k < 6; k++) { town.night(dark); town.step(1 / 60); }"
            "  walked += Math.hypot(me.x - was[0], me.z - was[1]); was = [me.x, me.z];"
            "}"
            "console.log(walked);")
    run = subprocess.run([NODE, "--input-type=module", "-e", code], capture_output=True, text=True, timeout=60)
    if run.returncode:
        raise AssertionError(run.stderr)
    return float(run.stdout)


@unittest.skipUnless(NODE, "no node on this machine")
class YourSmiskiWalksAtNight(unittest.TestCase):
    # F014: at night your Smiski is asleep in a house. An order wakes it and
    # it walks out of the door, but the first push of the stick threw that
    # walk away, so it was steered from inside the walls and every way was a
    # house: 0.03 walked at night against 12 by day.
    def test_the_stick_walks_it_at_night_as_by_day(self) -> None:
        day, night = steered(0), steered(1)
        self.assertGreater(day, 4)
        self.assertGreater(night, 0.7 * day, (night, day))


if __name__ == "__main__":
    unittest.main()
