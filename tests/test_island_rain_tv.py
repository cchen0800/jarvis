"""T027b: rain and a storm stay on the TV.

game.js hands the page `rain` and `storm` like any drawn weather, and the
built theme lays a page layer of drops over the picture, under the names.
The layer is not drawn at all on a dry day, so a sunny TV pays nothing.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

TAKE = """
  const life = l.makeLife({seed: 7}), said = [];
  const game = g.makeGame(life, {weather: w => said.push(w)});
  const base = {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'c4'}]};
  for (const w of ['rain', 'rain', 'storm', 'storm', 'sun', 'storm']) game.take({...base, weather: w});
  console.log(JSON.stringify({said, now: game.weather()}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class RainOnTheTv(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js')])"
                ".then(([l, g]) => {" + TAKE + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        assert got.returncode == 0, got.stderr
        cls.out = json.loads(got.stdout)
        cls.page = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()

    def test_rain_and_storm_reach_the_page_once_each_change(self):
        self.assertEqual(self.out["said"], ["rain", "storm", "sun", "storm"])
        self.assertEqual(self.out["now"], "storm")

    def test_the_built_page_draws_rain_and_a_storm(self):
        for rule in (".sk-rain.rain", ".sk-rain.storm", ".sk-drops", ".sk-flash"):
            self.assertIn(rule, self.page, rule)
        handler = self.page.split("makeGame(world")[1][:2000]
        self.assertIn("'storm'", handler.split("weather:")[1].split("\n")[0])

    def test_a_dry_day_draws_no_rain(self):
        # The layer starts hidden, so its drops cost nothing until a wet day.
        self.assertRegex(self.page, r"\.sk-rain\{[^}]*display:none")


if __name__ == "__main__":
    unittest.main()
