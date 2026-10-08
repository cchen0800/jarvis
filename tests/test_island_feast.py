"""T066: the feasts. The end of each month is a feast on the island.

The rules say when (`island.feast`): on the owner's story day that the plan
names a feast, with the node where the town meets, and `last` on day 180.
game.js hands the page the feast once each time it changes, and theme.html
hangs warm lanterns across the top of the picture, under the names.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before anything else
from homectl import island
from tests.test_island_rules import at, started

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


def feast_on(day: int):
    isl = started()
    isl["players"]["owner"]["day"] = day
    return island.tv(isl, at(9))["feast"]


class TheRulesSayWhen(unittest.TestCase):
    def test_each_month_ends_with_a_feast_where_the_plan_says(self) -> None:
        self.assertEqual(feast_on(28), {"day": 28, "at": "sr2", "last": False})
        self.assertEqual(feast_on(56), {"day": 56, "at": "qs", "last": False})
        self.assertEqual(feast_on(84), {"day": 84, "at": "pc", "last": False})
        self.assertEqual(feast_on(112), {"day": 112, "at": "qs", "last": False})
        self.assertEqual(feast_on(140), {"day": 140, "at": "y1", "last": False})

    def test_day_180_is_the_feast_of_lights_at_the_lighthouse(self) -> None:
        self.assertEqual(feast_on(180), {"day": 180, "at": "t2", "last": True})

    def test_every_other_day_has_none(self) -> None:
        feasts = [d for d in range(0, 200) if feast_on(d)]
        self.assertEqual(feasts, [28, 56, 84, 112, 140, 180])

    def test_no_owner_is_no_feast(self) -> None:
        self.assertIsNone(island.tv(island.new(7), at(9))["feast"])


TAKE = """
  const told = [];
  const game = g.makeGame({folk: []}, {feast: f => told.push(f)});
  game.take({feast: {day: 28, at: 'sr2', last: false}});
  game.take({feast: {day: 28, at: 'sr2', last: false}});   // the same day read again
  game.take({hill: {here: true, does: null}});              // no feast key keeps what is there
  game.take({feast: null});
  game.take({feast: {day: 180, at: 't2', last: true}});
  game.take({feast: {day: 'x', at: 5}});                    // a bad feast is none
  console.log(JSON.stringify(told));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class ThePageHearsIt(unittest.TestCase):
    def test_the_page_hears_each_change_once(self) -> None:
        code = ("import('./design/village/game.js').then(g => {" + TAKE + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(json.loads(got.stdout), [
            {"at": "sr2", "last": False}, None, {"at": "t2", "last": True}, None])

    def test_the_built_page_hangs_the_lanterns(self) -> None:
        page = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn(".sk-feast", page)
        self.assertIn("feast:", page.split("makeGame(world")[1][:2500])

    def test_only_the_last_feast_draws_fireworks(self) -> None:
        page = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn(".sk-fire{position:absolute;inset:0 0 55% 0;pointer-events:none;display:none}", page)
        self.assertIn(".sk-feast.last .sk-fire{display:block}", page)
        self.assertIn("feast.classList.toggle('last', !!f?.last)", page)


if __name__ == "__main__":
    unittest.main()
