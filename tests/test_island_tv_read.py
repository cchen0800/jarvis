"""T026: the TV's home page hands the saved island to theme 78.

`GET /island/tv` answers `island.tv()`. `tvos/standby.js` reads it every
few seconds while theme 78 is on the screen, and not at all with another
theme, under an app, or in a room that gave it no way to read.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tests import support  # noqa: F401  (the dev profile)

import server
from homectl import island

ROOT = Path(__file__).resolve().parents[1]
STANDBY = ROOT / "tvos" / "standby.js"
NODE = shutil.which("node")
LA = ZoneInfo("America/Los_Angeles")

# A fake clock: `later` keeps the waits, `tick()` runs the ones that are due.
# Each step prints how many reads were made and what reached the theme.
FEED = r"""
globalThis.window = globalThis;
globalThis.document = {currentScript: null};
require(%(file)s);
let now = 0, waits = [], reads = 0, posted = [];
const later = (f, ms) => {const w = {f, at: now + ms}; waits.push(w); return w;};
const stop = w => {waits = waits.filter(x => x !== w);};
const tick = async ms => {
  const end = now + ms;
  for (;;) {
    waits.sort((a, b) => a.at - b.at);
    const w = waits[0];
    if (!w || w.at > end) break;
    waits.shift(); now = w.at; w.f();
    for (let i = 0; i < 5; i++) await null;
  }
  now = end;
};
const feed = JarvisStandby.islandFeed({
  read: async () => {reads++; return {v: 1, smiskis: [], n: reads};},
  post: m => posted.push(m.n), later, stop});
const out = {};
(async () => {
  feed.theme('77-blue-ink'); await tick(60000); out.other = reads;
  feed.theme('78-smiski-town'); await tick(1); await tick(60000); out.on = reads;
  out.posted = posted.length;
  feed.theme('77-blue-ink'); const at = reads; await tick(60000); out.after = reads - at;
  feed.theme('78-smiski-town'); await tick(1); feed.theme(null); const at2 = reads;
  await tick(60000); out.closed = reads - at2;
  const none = JarvisStandby.islandFeed({read: null, post: () => {}, later, stop});
  none.theme('78-smiski-town'); await tick(60000);
  out.waits = waits.length;
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(NODE, "node is not installed")
class TheReadRunsOnlyUnderTheIsland(unittest.TestCase):
    def feed(self) -> dict:
        code = FEED % {"file": json.dumps(str(STANDBY))}
        got = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_the_read_stops_with_another_theme(self) -> None:
        out = self.feed()
        self.assertEqual(out["other"], 0, "another theme reads nothing")
        # One read at once, then one each ISLAND_EVERY: a minute is a handful.
        self.assertGreaterEqual(out["on"], 5)
        self.assertLessEqual(out["on"], 15)
        self.assertEqual(out["posted"], out["on"], "each read reaches the theme")
        self.assertEqual(out["after"], 0, "the read stops when the theme turns")
        self.assertEqual(out["closed"], 0, "the read stops when the theme closes")
        self.assertEqual(out["waits"], 0, "no wait is left behind, and no read without a way")

    def test_the_bedroom_page_gives_the_read_and_pauses_it(self) -> None:
        osjs = (ROOT / "tvos" / "os.js").read_text()
        self.assertIn("api('/island/tv')", osjs)
        page = STANDBY.read_text()
        self.assertIn("feedIsland()", page)
        self.assertIn("{island}", page)


class TheMessageIsSmall(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 10, 8, 9, 0, tzinfo=LA)
        isl = island.new(7, self.now)
        isl = island.act(isl, "owner", {"action": "start", "name": "Pip",
                                        "body": 17, "house": 7}, self.now)
        self.isl = isl

    def answer(self) -> dict:
        saved = server.ISLAND_STORE.load
        server.ISLAND_STORE.load = lambda: self.isl
        try:
            return server.ROUTES["GET"]["/island/tv"]({"now": self.now.isoformat(), "player": "owner"}, None)
        finally:
            server.ISLAND_STORE.load = saved

    def test_the_route_answers_the_island_message(self) -> None:
        got = self.answer()
        self.assertEqual(got, island.tv(self.isl, self.now))
        self.assertEqual([s["name"] for s in got["smiskis"]], ["Pip"])

    def test_the_message_is_small(self) -> None:
        self.assertLess(len(json.dumps(self.answer())), 2000)

    def test_nothing_typed_but_the_name_is_in_it(self) -> None:
        got = self.answer()
        self.assertEqual(set(got), {"v", "smiskis", "hill", "feast", "named", "weather", "arrival"})
        for s in got["smiskis"]:
            self.assertEqual(set(s), {"id", "name", "body", "house", "wear", "state", "to"})
            # Of these, only the name came from a player's keys.
            self.assertTrue(all(isinstance(w, str) for w in s["wear"]))
        self.assertIn("Pip", json.dumps(got))


class TheTownIsInTheMessage(unittest.TestCase):
    """FD002: the named ones and the day's weather ride in the same message."""

    def setUp(self) -> None:
        self.now = datetime(2026, 10, 8, 9, 0, tzinfo=LA)
        self.isl = island.act(island.new(7, self.now), "owner",
                              {"action": "start", "name": "Pip", "house": 7}, self.now)
        self.cast = island.story()["cast"]
        self.places = island.story()["places"]

    def test_each_named_one_with_a_body_is_named_from_the_cast(self) -> None:
        named = island.tv(self.isl, self.now)["named"]
        self.assertEqual(set(named), {k for k, c in self.cast.items() if c.get("body") is not None})
        for k, n in named.items():
            self.assertEqual(n["name"], self.cast[k]["name"])
            self.assertEqual(n["body"], self.cast[k]["body"])

    def test_one_not_here_yet_is_off_the_island(self) -> None:
        named = island.tv(self.isl, self.now)["named"]
        self.assertIsNone(named["tofu"]["at"], "Tofu comes in week 17")
        isl = json.loads(json.dumps(self.isl))
        isl["players"]["owner"]["day"] = 7 * 16 + 1
        self.assertEqual(island.tv(isl, self.now)["named"]["tofu"]["at"],
                         self.places[self.cast["tofu"]["home"]]["node"])

    def test_the_friend_of_the_day_waits_where_the_day_happens(self) -> None:
        plan = island.plan_day(1)
        named = island.tv(self.isl, self.now)["named"]
        self.assertEqual(named[plan["with"]]["at"], self.places[plan["at"]]["node"])
        self.assertEqual(named["mochi"]["at"], self.places["market"]["node"])

    def test_a_friend_at_home_waits_at_your_door(self) -> None:
        day = next(d["day"] for d in island.story()["plan"]["days"] if d["at"] == "home")
        isl = json.loads(json.dumps(self.isl))
        isl["players"]["owner"]["day"] = day
        who = island.plan_day(day)["with"]
        if island.story()["cast"][who].get("body") is not None:
            self.assertEqual(island.tv(isl, self.now)["named"][who]["at"], "h7")

    def test_the_weather_is_the_days(self) -> None:
        self.isl["weather"] = "fog"
        self.assertEqual(island.tv(self.isl, self.now)["weather"], "fog")

    def test_the_whole_message_stays_small_and_names_come_from_the_cast(self) -> None:
        got = island.tv(self.isl, self.now)
        self.assertLess(len(json.dumps(got)), 2000)
        cast_names = {c["name"] for c in self.cast.values()}
        for n in got["named"].values():
            self.assertIn(n["name"], cast_names)


if __name__ == "__main__":
    unittest.main()
