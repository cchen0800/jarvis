"""Chris, 2026-10-10: "a control mode where i can zoom in and rotate around
the island to view it just like on the website".

The TV keeps the view a drag or a pinch on the phone gave it (it went back
to its circle after 8 seconds before), Reset is a look with no drag and
lets the camera circle again, and the phone's island face has View.
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from homectl import tvos
from tests.test_island_web import THREE_STUB

ROOT = Path(__file__).resolve().parent.parent
VILLAGE = ROOT / "design" / "village"

RUN = r"""
import {makeOrbit} from './orbit.js';
import {holdFor, lookFrom, VIEW_HOLD} from './game.js';
const dt = 1 / 30, out = {VIEW_HOLD, drag: holdFor({turn: 3, drag: 7}), place: holdFor({zoom: 1}), none: holdFor(undefined)};
// What theme.html does with a look, on the real camera.
const play = looks => {
  const v = makeOrbit(16 / 9), look = lookFrom(v.at), seen = {};
  for (let i = 0; i < 60; i++) v.step(dt);
  const take = l => v.set({...look(l), hold: holdFor(l)});
  for (const [at, l] of looks) { while (seen.t < at) { v.step(dt); seen.t += dt; } seen.t ??= 0; take(l); }
  seen.t = 0;
  const note = name => { seen[name] = {turn: +v.at.turn.toFixed(2), tilt: +v.at.tilt.toFixed(2), zoom: +v.at.zoom.toFixed(3)}; };
  for (let s = 0; s < 400 * 30; s++) {
    v.step(dt);
    if (s === 20 * 30) note('s20');
    if (s === 120 * 30) note('s120');
    if (s === 280 * 30) note('s280');
    if (s === 399 * 30) note('s399');
  }
  return seen;
};
out.drag_view = play([[0, {turn: 40, tilt: 12, zoom: 2.5, drag: 9}]]);
out.reset = play([[0, {turn: 40, tilt: 12, zoom: 2.5, drag: 9}], [0, {zoom: 1}]]);
// A finger that turns the island a quarter turn in one second while it
// pinches to 3 times: ten looks a second, as the phone and the door send.
const drag = quick => {
  const v = makeOrbit(16 / 9, {spin: 0}), look = lookFrom(v.at);
  for (let i = 0; i < 60; i++) v.step(dt);
  const t0 = v.at.turn, steps = [];
  let done = null;
  for (let f = 0; f < 150; f++) {
    if (f % 3 === 0 && f <= 30) { const k = f / 30; v.set({...look({turn: 90 * k, tilt: 0, zoom: Math.pow(3, k), drag: 4}), hold: 300, quick}); }
    const was = v.at.turn; v.step(dt); steps.push(v.at.turn - was);
    const off = Math.abs(t0 + 90 - v.at.turn);
    if (f === 30) Object.assign(drag, {}), (done = {behind: off, zoom: v.at.zoom});
    if (f > 30 && off < 0.5 && done.there === undefined) done.there = (f - 30) / 30;
  }
  const mid = steps.slice(9, 27);   // the steady middle of the drag
  return {...done, zoom_end: v.at.zoom, uneven: Math.max(...mid) / Math.max(1e-9, Math.min(...mid)), slide: Math.max(...steps.slice(40))};
};
out.quick = drag(true); out.glide = drag(false);
console.log(JSON.stringify(out));
"""


class TheViewStays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "three.mjs").write_text(THREE_STUB)
            for name in ("orbit.js", "game.js", "plan.js", "close.js", "gear.js", "items.js", "smiski.js"):
                if (VILLAGE / name).exists():
                    (d / name).write_text((VILLAGE / name).read_text().replace("from 'three'", "from './three.mjs'"))
            (d / "package.json").write_text('{"type": "module"}')
            (d / "run.mjs").write_text(RUN)
            got = subprocess.run(["node", str(d / "run.mjs")], capture_output=True, text=True, timeout=120)
            assert got.returncode == 0, got.stderr[-2000:]
            cls.out = json.loads(got.stdout.strip().splitlines()[-1])

    def test_a_drag_holds_five_minutes_and_a_place_eight_seconds(self):
        self.assertEqual(self.out["VIEW_HOLD"], 300)
        self.assertEqual(self.out["drag"], 300)
        self.assertEqual(self.out["place"], 8)
        self.assertEqual(self.out["none"], 8)

    def test_the_camera_stays_where_a_drag_put_it(self):
        seen = self.out["drag_view"]
        self.assertAlmostEqual(seen["s20"]["zoom"], 2.5, delta=0.05)
        for later in ("s120", "s280"):
            self.assertEqual(seen[later], seen["s20"], later + ": the camera moved while the view was held")
        # After the five minutes it goes back out and circles on.
        self.assertLess(seen["s399"]["zoom"], 1.2)
        self.assertNotEqual(seen["s399"]["turn"], seen["s20"]["turn"])

    def test_reset_lets_it_circle_again(self):
        seen = self.out["reset"]
        self.assertAlmostEqual(seen["s20"]["zoom"], 1, delta=0.05)
        self.assertNotEqual(seen["s120"]["turn"], seen["s20"]["turn"], "it does not circle after Reset")

    def test_a_drag_from_the_phone_is_quick_and_even(self):
        # Chris, 2026-10-10: "the pinch and the view is not as snappy as it
        # is in the web browser". The glide was 45 degrees behind a one
        # second quarter turn and needed seconds more; a quick look is at
        # most two looks behind and there a fifth of a second after.
        quick, glide = self.out["quick"], self.out["glide"]
        self.assertLess(quick["behind"], 18, quick)
        self.assertLessEqual(quick["there"], 0.2, quick)
        self.assertAlmostEqual(quick["zoom_end"], 3, delta=0.02)
        self.assertGreater(quick["zoom"], 2.4, "the pinch is far behind the fingers")
        self.assertLess(quick["uneven"], 1.6, "the camera stutters between looks")
        self.assertLess(abs(quick["slide"]), 0.01, "the camera slides on after the finger stopped")
        self.assertGreater(glide["behind"], 2 * quick["behind"], "the glide is the slow one this test is held against")

    def test_the_tv_page_asks_for_that_hold(self):
        theme = (VILLAGE / "theme.html").read_text()
        self.assertIn("hold: game.holdFor(l), quick: Number.isInteger(l.drag)", theme)
        for built in ("design/screensavers/78-smiski-town.html", "livingroom/public/games/island.js"):
            self.assertIn("hold: game.holdFor(l)", (ROOT / built).read_text(), built + ": run build_theme.py")


class ThePhone(unittest.TestCase):
    def test_reset_is_a_look_the_door_takes(self):
        self.assertEqual(tvos.validate_island({"type": "island", "look": {"zoom": 1}})["look"], {"zoom": 1})

    def test_the_island_face_has_view_and_reset_in_the_row(self):
        page = (ROOT / "web" / "remote.html").read_text()
        row = page.split('class="game-ways island-ways"')[1].split("</div>\n      </div>")[0]
        for key in ('id="island-reset" hidden', 'id="island-mode">View<', 'id="island-do"', 'id="island-today"'):
            self.assertIn(key, row)
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("send({type: 'island', look: {zoom: 1}})", js)
        self.assertIn("classList.toggle('viewing', on)", js)
        css = (ROOT / "web" / "remote.css").read_text()
        self.assertIn(".face-island.viewing .island-stick", css)
        # A key is never placed by itself: arm() makes a button relative.
        self.assertNotRegex(css, r"#island-(mode|reset)[^{]*\{[^}]*position:\s*absolute")


if __name__ == "__main__":
    unittest.main()
