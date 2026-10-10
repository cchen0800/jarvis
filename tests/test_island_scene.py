"""T025: the TV plays the day's moment.

A `scene` in the island's message (HOW.md, "The message the TV page
takes") walks the player's Smiski to the place, where it meets the named
one of the day. The two play how the moment turned out: a hop for joy
(great), a shrug (ok), a tumble and up again (oops). The close camera
flies in with the scene's line. The town runs here in node with no
`three`, the way the TV runs it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")

# The player's Smiski (body 5) and Mochi (body 42, kept at c4). A scene with
# counter SCENE_N and turn TURN is sent; the town runs 40 seconds and notes, each
# step, the most each one rose, rolled and was apart.
PLAY = """
  const life = l.makeLife({seed: 7}), game = g.makeGame(life);
  const base = {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'c4'}],
                named: {mochi: {body: 42, at: 'c4', name: 'Mochi'}}};
  game.take(base);
  life.skip(60);
  const me = life.folk[5], mo = life.folk[42], seen = {me: {up: 0, roll: 0, cheer: 0}, mo: {up: 0, roll: 0, cheer: 0}};
  let near = 99;
  game.take({...base, scene: {n: SCENE_N, who: 'owner', with: 'mochi', at: 'c4', turn: TURN, line: 'Pip said hi to Mochi!'}});
  const found = game.find();
  // The same scene again plays nothing more.
  game.take({...base, scene: {n: SCENE_N, who: 'owner', with: 'mochi', at: 'c4', turn: TURN}});
  const again = game.find();
  for (let t = 0; t < 40; t += 1 / 15) {
    life.step(1 / 15);
    for (const [k, w] of [['me', me], ['mo', mo]]) {
      seen[k].up = Math.max(seen[k].up, w.show.y);
      seen[k].roll = Math.max(seen[k].roll, Math.abs(w.show.roll));
      if (w.show.bubble === 'cheer') seen[k].cheer++;
    }
    if (me.step && me.step.act) near = Math.min(near, Math.hypot(me.x - mo.x, me.z - mo.z));
  }
  console.log(JSON.stringify({found, again, seen, near, after: life.doing()[5]}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class Scenes(unittest.TestCase):

    def play(self, turn: str, n: int = 1):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js')])"
                ".then(([l, g]) => {" + PLAY.replace("TURN", json.dumps(turn)).replace("SCENE_N", str(n)) + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_a_scene_flies_the_camera_in_once_with_its_line(self):
        out = self.play("great")
        # The close camera holds both (W002c): the group is the two bodies, yours first.
        self.assertEqual(out["found"], {"body": 5, "line": "Pip said hi to Mochi!", "group": [5, 42]})
        self.assertIsNone(out["again"])

    def test_the_two_meet_face_to_face(self):
        out = self.play("ok")
        self.assertLess(out["near"], 1.2, "they did not meet")

    def test_great_is_a_hop_for_joy_for_both(self):
        out = self.play("great")
        for k in ("me", "mo"):
            self.assertGreater(out["seen"][k]["up"], 0.2, k + " did not hop")
            self.assertGreater(out["seen"][k]["cheer"], 10, k + " did not cheer")

    def test_ok_is_a_shrug(self):
        out = self.play("ok")
        for k in ("me", "mo"):
            self.assertGreater(out["seen"][k]["roll"], 0.15, k + " did not shrug")
            self.assertLess(out["seen"][k]["roll"], 0.5, k + " fell over")
            self.assertEqual(out["seen"][k]["cheer"], 0)

    def test_oops_is_a_tumble(self):
        out = self.play("oops")
        for k in ("me", "mo"):
            self.assertGreater(out["seen"][k]["roll"], 1.0, k + " did not tumble")
            self.assertEqual(out["seen"][k]["cheer"], 0)

    def test_after_the_act_it_goes_back_to_what_it_was_told(self):
        out = self.play("oops")
        self.assertNotEqual(out["after"], "none")

    def test_an_unknown_turn_plays_nothing(self):
        out = self.play("maybe")
        self.assertIsNone(out["found"])
        self.assertEqual(out["seen"]["me"]["cheer"], 0)
        self.assertLess(out["seen"]["me"]["roll"], 0.15)


# FD001: the player's Smiski waits at the pier and the scene is at the
# market, a walk longer than the camera's usual stay. The close camera runs
# beside the town, as theme.html runs it, and notes how far in it is at each
# step of the act, and when it is back on the circle.
FAR = """
  const life = l.makeLife({seed: 7}), game = g.makeGame(life);
  const base = {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'pier'}],
                named: {mochi: {body: 42, at: 'c4', name: 'Mochi'}}};
  game.take(base);
  life.skip(90);
  const me = life.folk[5], from = [me.x, me.z];
  game.take({...base, scene: {n: 1, who: 'owner', with: 'mochi', at: 'c4', turn: 'great', line: 'Pip ran to Mochi!'}});
  const f = game.find(), cam = c.makeClose(() => game.spot(f.body), c.CLOSE, null, f.wait);
  const circle = {turn: 0, tilt: 30, far: 100, aim: [0, 0, 0]};
  let start = null, steps = 0, low = 1, back = null;
  for (let t = 0; t < 120; t += 1 / 15) {
    life.step(1 / 15);
    const p = cam.step(1 / 15, circle);
    if (!p && back === null) back = t;
    if (me.step && me.step.act) { start ??= t; steps++; low = Math.min(low, p ? p.k : 0); }
  }
  // A Find with nothing to wait for, and a wait that never ends.
  const end = w => { const k = c.makeClose(() => [0, 0, 0], c.CLOSE, null, w); let t = 0; while (k.step(1 / 15, circle)) t += 1 / 15; return t; };
  console.log(JSON.stringify({from, start, steps, low, back, plain: end(null), never: end(() => true)}));
"""


@unittest.skipUnless(NODE, "no node on this machine")
class FarScene(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        code = ("Promise.all([import('./design/village/life.js'), import('./design/village/game.js'),"
                " import('./design/village/close.js')])"
                ".then(([l, g, c]) => {" + FAR + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=120)
        assert got.returncode == 0, got.stderr
        cls.out = json.loads(got.stdout)

    def test_the_walk_from_the_pier_is_longer_than_the_usual_stay(self):
        self.assertGreater(self.out["from"][1], 20, "the Smiski was not at the pier")
        self.assertGreater(self.out["start"], 15, "the walk is too short to test the wait")

    def test_the_camera_is_still_close_while_the_act_plays(self):
        self.assertGreater(self.out["steps"], 50, "the act did not play")
        self.assertEqual(self.out["low"], 1, "the camera left before the act ended")

    def test_the_camera_goes_back_soon_after_the_act(self):
        end = self.out["start"] + 4   # ACT in life.js
        self.assertGreater(self.out["back"], end)
        self.assertLess(self.out["back"], end + 3 + 2.5 + 1)   # `after`, then the flight back

    def test_a_find_keeps_its_usual_stay_and_a_wait_has_an_end(self):
        self.assertAlmostEqual(self.out["plain"], 2.5 * 2 + 15, delta=0.2)
        self.assertAlmostEqual(self.out["never"], 2.5 * 2 + 60, delta=0.2)


if __name__ == "__main__":
    unittest.main()
