"""T027e: the new arrival's box stays on the TV.

A night's town event can bring a new arrival (`town.arrival` in
homectl/island.py). The TV message says `arrival`, game.js hands it to the
page once each time it changes, and the town shows a gift box on the right
beach. The box is hidden until then, so it costs the TV nothing before.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import unittest
from pathlib import Path

from homectl import island

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

TAKE = """
  const life = l.makeLife({seed: 7}), said = [];
  const game = g.makeGame(life, {arrival: a => said.push(a)});
  const base = {smiskis: []};
  game.take({...base, arrival: false});   // nothing yet: no change
  game.take({...base, arrival: true});
  game.take({...base, arrival: true});    // the same read again
  game.take(base);                        // no word keeps it
  game.take({...base, arrival: 'yes'});   // not true is no box
  console.log(JSON.stringify(said));
"""


class ArrivalInTheMessage(unittest.TestCase):

    def test_the_message_says_when_someone_arrived(self):
        when = dt.datetime(2026, 10, 8, 9, 0)
        isl = island.new(7, when)
        self.assertIs(island.tv(isl, when)["arrival"], False)
        isl["town"]["arrival"] = True
        self.assertIs(island.tv(isl, when)["arrival"], True)


@unittest.skipUnless(NODE, "no node on this machine")
class ArrivalOnTheTv(unittest.TestCase):

    def test_the_page_hears_each_change_once(self):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js')])"
                ".then(([l, g]) => {" + TAKE + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(json.loads(got.stdout), [True, False])

    def test_both_built_pages_hide_the_box_until_an_arrival(self):
        for path in (ROOT / "design" / "screensavers" / "78-smiski-town.html",
                     ROOT / "livingroom" / "public" / "games" / "island.js"):
            page = path.read_text()
            self.assertIn("gift.visible = false", page, path.name)
            self.assertIn("userData.arrival = ", page, path.name)
            handler = page.split("makeGame(world")[1][:2500]
            self.assertIn("arrival:", handler, path.name)


if __name__ == "__main__":
    unittest.main()
