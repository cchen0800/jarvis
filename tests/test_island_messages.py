"""The island's message door (T073b, HOW.md "The message door").

A drag on the phone is a stream of small moves. The bedroom keeps one slot
each for look, steer and fly, sends the TV page at most 10 messages a
second, and each message carries a counter, so the page acts on the newest
and never on an old one after a new one. The saved island's message
(`island.tv`) goes to the page when the app opens and after each action.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before anything else
import server
from homectl import island, tvos
from tests.test_island_rules import at, play_to, started
from tests.test_the_games_on_the_living_room_tv import FakeHands, bedroom

ROOT = Path(server.config.APP_DIR)
NODE = shutil.which("node")


class Clock:
    """Time that moves only when the test says so, and timers that fire on it."""

    def __init__(self) -> None:
        self.t = 100.0
        self.timers: list[list] = []

    def now(self) -> float:
        return self.t

    def later(self, delay: float, fn) -> None:
        self.timers.append([self.t + delay, fn])

    def go(self, seconds: float) -> None:
        end = self.t + seconds
        while True:
            due = sorted((w for w in self.timers if w[0] <= end), key=lambda w: w[0])
            if not due:
                break
            when, fn = due[0]
            self.timers.remove(due[0])
            self.t = when
            fn()
        self.t = end


def door() -> tuple[tvos.IslandDoor, list, Clock]:
    sent: list = []
    clock = Clock()
    return tvos.IslandDoor(sent.append, now=clock.now, later=clock.later), sent, clock


class TheDoor(unittest.TestCase):
    def test_sixty_looks_in_a_second_send_twenty_at_most_and_the_newest_last(self) -> None:
        # 20 a second since 2026-10-10 (Chris: "raise the send rate to 20
        # times a second"); it was 10.
        self.assertEqual(tvos.IslandDoor.GAP, 0.05)
        d, sent, clock = door()
        for i in range(60):
            d.put({"type": "island", "look": {"turn": float(i)}})
            clock.go(1 / 60)
        clock.go(1)
        self.assertLessEqual(len(sent), 21)       # the first at once, then one each 50 ms
        self.assertGreaterEqual(len(sent), 10)
        looks = [m["island"]["look"] for m in sent]
        ns = [x["n"] for x in looks]
        self.assertEqual(ns, sorted(set(ns)), "never an old one after a new one")
        self.assertEqual(looks[-1]["turn"], 59.0, "the move that ends a drag always goes")
        gaps = [b - a for a, b in zip(d.sent_at, d.sent_at[1:])]
        self.assertTrue(all(g >= tvos.IslandDoor.GAP - 1e-9 for g in gaps), gaps)

    def test_each_slot_keeps_its_own_newest(self) -> None:
        d, sent, clock = door()
        d.put({"type": "island", "fly": "c4"})
        d.put({"type": "island", "steer": {"x": 0.5, "y": 0}})
        d.put({"type": "island", "fly": "pier"})
        clock.go(0.5)
        last = sent[-1]["island"]
        self.assertEqual(last["fly"]["to"], "pier")
        self.assertEqual((last["steer"]["x"], last["steer"]["who"]), (0.5, "owner"))
        self.assertGreater(last["fly"]["n"], last["steer"]["n"])

    def test_the_saved_island_rides_with_the_slots(self) -> None:
        d, sent, clock = door()
        d.put({"type": "island", "look": {"zoom": 2}})
        d.state({"v": 1, "smiskis": []})
        clock.go(0.5)
        self.assertEqual(sent[-1]["island"]["v"], 1)
        self.assertEqual(sent[-1]["island"]["look"]["zoom"], 2)

    def test_a_quiet_door_sends_nothing(self) -> None:
        d, sent, clock = door()
        clock.go(5)
        self.assertEqual(sent, [])


class TheBedroom(unittest.TestCase):
    def remote(self) -> tuple[tvos.Remote, list, Clock]:
        fake, sent, clock = FakeHands(), [], Clock()
        h = fake.hands()
        h.island = sent.append
        r = bedroom(fake)
        r.door = tvos.IslandDoor(h.island, now=clock.now, later=clock.later)
        r.run_all([{"type": "game", "id": "island"}])
        return r, sent, clock

    def test_a_press_reaches_the_page(self) -> None:
        r, sent, clock = self.remote()
        out = r.run_all([{"type": "island", "look": {"turn": 12}}])
        self.assertTrue(out["ok"])
        clock.go(0.2)
        self.assertEqual(sent[-1]["island"]["look"]["turn"], 12)

    def test_with_no_island_open_nothing_goes(self) -> None:
        r, sent, clock = self.remote()
        r.run_all([{"type": "home"}])
        out = r.run_all([{"type": "island", "look": {"turn": 12}}])
        clock.go(0.2)
        self.assertFalse(out["ok"])
        self.assertEqual(sent, [])

    def test_a_room_with_no_door_says_so(self) -> None:
        r = bedroom(FakeHands())
        out = r.run_all([{"type": "island", "fly": "c4"}])
        self.assertFalse(out["ok"])


class TheSavedIslandsMessage(unittest.TestCase):
    def test_no_smiski_yet_is_an_empty_town(self) -> None:
        empty = island.new(7)
        self.assertEqual(island.tv(empty, at(9)),
                         {"v": 1, "smiskis": [], "hill": {"day": 0, "here": True, "does": None},
                          "feast": None, "weather": "sun", "named": island.named(empty),
                          "arrival": False})
        # FD002: with no owner yet, the folk are at home and Tofu is not here.
        self.assertEqual(island.named(empty)["mochi"]["at"], "c4")
        self.assertIsNone(island.named(empty)["tofu"]["at"])

    def test_it_holds_the_smiski_and_no_typed_text_but_the_name(self) -> None:
        isl = play_to(started(), "moment")
        tv = island.tv(isl, at(10))
        (s,) = tv["smiskis"]
        p = isl["players"]["owner"]
        self.assertEqual(s, {"id": "owner", "name": p["name"], "body": p["body"], "house": p["house"],
                             "wear": p["wear"], "state": p["state"], "to": p["where"]})
        text = json.dumps(tv)
        for word in ("needs", "mood", "shells", "today", "news", "moment"):
            self.assertNotIn(f'"{word}"', text)

    def hill_on(self, day: int) -> dict:
        isl = started()
        isl["players"]["owner"]["day"] = day
        return island.tv(isl, at(9))["hill"]

    def test_the_far_hill_does_what_the_owners_day_says(self) -> None:
        self.assertEqual(self.hill_on(131), {"day": 131, "here": True, "does": "eye"})
        self.assertEqual(self.hill_on(180), {"day": 180, "here": True, "does": "head"})

    def test_the_far_hill_is_gone_while_tj_is_lost(self) -> None:
        self.assertEqual(self.hill_on(164), {"day": 164, "here": False, "does": None})

    def test_the_far_hill_is_back_and_still(self) -> None:
        self.assertEqual(self.hill_on(167), {"day": 167, "here": True, "does": None})
        self.assertEqual(self.hill_on(12), {"day": 12, "here": True, "does": None})

    def test_the_far_hill_is_still_after_day_180(self) -> None:
        self.assertEqual(self.hill_on(190), {"day": 190, "here": True, "does": None})

    def test_it_changes_nothing(self) -> None:
        isl = started()
        before = json.dumps(isl, sort_keys=True)
        island.tv(isl, at(9, day=20))
        self.assertEqual(json.dumps(isl, sort_keys=True), before)


class TheMiniSendsIt(unittest.TestCase):
    def test_opening_the_island_sends_the_saved_island(self) -> None:
        sent = []
        with patch.object(server, "_tvos_show", lambda url: {"ok": True}), \
             patch.object(server, "_island_tv_push", lambda: sent.append(True)):
            server._tvos_game("island")
            server._tvos_game("tennis")
        self.assertEqual(sent, [True])

    def test_the_act_is_one_way_and_carries_the_message(self) -> None:
        acts = []
        with patch.object(server.stage, "act", lambda p: acts.append(p) or {"id": 1}):
            server._tvos_island({"island": {"look": {"n": 1, "turn": 3}}})
        self.assertEqual(acts, [{"do": "island", "msg": {"island": {"look": {"n": 1, "turn": 3}}}}])

    def test_the_tv_page_hands_it_to_the_island(self) -> None:
        bridge = (ROOT / "tvos" / "bridge.js").read_text()
        self.assertIn("island:a=>", bridge)
        self.assertIn("window.island", bridge)


@unittest.skipUnless(NODE, "no node on this machine")
class ThePage(unittest.TestCase):
    """game.js acts on a look, a fly, a steer or a let go only when its
    counter is new, so a late message never undoes a newer one."""

    def run_node(self, script: str) -> dict:
        code = ("import('./design/village/game.js').then(g => {" + script + "})"
                ".catch(e => { console.error(e); process.exit(1); });")
        got = subprocess.run([NODE, "--input-type=module", "-e", code],
                             cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_the_newest_wins_and_an_old_one_is_dropped(self) -> None:
        out = self.run_node("""
          const seen = [];
          const game = g.makeGame({folk: []}, {look: l => seen.push(l.n)});
          const ns = [1, 2, 5, 3, 4, 5, 9, 7, 30, 12];
          for (const n of ns) game.take({look: {n, turn: n}});
          game.take({look: {turn: 99}});
          game.take({look: {n: 'x', turn: 98}});
          console.log(JSON.stringify(seen));
        """)
        self.assertEqual(out, [1, 2, 5, 9, 30])

    def test_each_kind_counts_on_its_own(self) -> None:
        out = self.run_node("""
          const seen = [];
          const on = {};
          for (const k of g.MOVES) on[k] = m => seen.push([k, m.n]);
          const game = g.makeGame({folk: []}, on);
          game.take({look: {n: 4}, fly: {n: 2, to: 'c4'}});
          game.take({look: {n: 4}, fly: {n: 3, to: 'pier'}, steer: {n: 1, x: 0, y: 1}, let_go: {n: 1}});
          console.log(JSON.stringify(seen));
        """)
        self.assertEqual(out, [["look", 4], ["fly", 2], ["fly", 3], ["steer", 1], ["let_go", 1]])

    def test_a_drag_after_circling_moves_the_camera_no_more_than_the_drag(self) -> None:
        # T030b: the camera has circled to 137 degrees round, 41 down and a
        # little close. A drag of 3 degrees must start there, not at 0.
        out = self.run_node("""
          const at = {turn: 137, tilt: 41, zoom: 1.2};
          const seen = [];
          const look = g.lookFrom(at);
          const game = g.makeGame({folk: []}, {look: l => { const p = look(l); seen.push(p); Object.assign(at, p); }});
          game.take({look: {n: 1, turn: 3, tilt: 0, zoom: 1, drag: 7}});
          game.take({look: {n: 2, turn: 6, tilt: -2, zoom: 1.5, drag: 7}});
          at.turn = 250; at.tilt = 30; at.zoom = 1;      // let go, and it circled on
          game.take({look: {n: 3, turn: -4, tilt: 1, zoom: 1, drag: 8}});
          game.take({look: {n: 4, turn: 140, tilt: 30, zoom: 2}});   // a place, as before
          console.log(JSON.stringify(seen));
        """)
        self.assertEqual(out[0], {"turn": 140, "tilt": 41, "zoom": 1.2})
        self.assertEqual(out[1]["turn"], 143, "a drag adds to where it began, not to its last look")
        self.assertEqual(out[1]["tilt"], 39)
        self.assertAlmostEqual(out[1]["zoom"], 1.8)
        self.assertEqual(out[2], {"turn": 246, "tilt": 31, "zoom": 1})
        self.assertEqual(out[3], {"turn": 140, "tilt": 30, "zoom": 2})

    def test_the_tv_page_moves_the_camera_from_where_it_is(self) -> None:
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("game.lookFrom(view.at)", theme)
        built = (ROOT / "design" / "screensavers" / "78-smiski-town.html").read_text()
        self.assertIn("lookFrom", built, "build_theme.py was run")

    def test_the_app_page_has_the_door(self) -> None:
        app = (ROOT / "design" / "village" / "app.js").read_text()
        self.assertIn("window.island", app)
        built = (ROOT / "livingroom" / "public" / "games" / "island.js").read_text()
        self.assertIn("window.island", built)


class ThePhone(unittest.TestCase):
    def test_the_pad_sends_at_most_twenty_a_second(self) -> None:
        js = (ROOT / "web" / "remote.js").read_text()
        gap = re.search(r"const ISLAND_GAP = (\d+);", js)
        self.assertTrue(gap and 50 < int(gap.group(1)) <= 60, "one look each 50 ms at most, and no slower than 60")
        self.assertIn("$('#island-pad')", js)

    def test_a_look_is_a_change_with_its_drag(self) -> None:
        # T030b: the phone starts each drag at no change, so the first move
        # cannot jump the TV's camera to the phone's own idea of a place.
        js = (ROOT / "web" / "remote.js").read_text()
        self.assertIn("islandLook = {turn: 0, tilt: 0, zoom: 1}", js)
        self.assertIn("drag: islandDrag}", js)


class TheDragNumber(unittest.TestCase):
    def test_a_look_keeps_its_drag(self) -> None:
        got = tvos.validate_island({"type": "island", "look": {"turn": 3, "drag": 41}})
        self.assertEqual(got, {"type": "island", "look": {"turn": 3, "drag": 41}})

    def test_a_bad_drag_is_refused(self) -> None:
        for bad in (0, -1, 1.5, "7", True, None, 2 ** 31, [1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tvos.validate_island({"type": "island", "look": {"turn": 3, "drag": bad}})

    def test_a_drag_alone_is_not_a_look(self) -> None:
        with self.assertRaises(ValueError):
            tvos.validate_island({"type": "island", "look": {"drag": 4}})

    def test_the_door_carries_the_drag_to_the_page(self) -> None:
        d, sent, clock = door()
        d.put(tvos.validate_island({"type": "island", "look": {"turn": 2, "drag": 9}}))
        clock.go(1)
        self.assertEqual(sent[-1]["island"]["look"]["drag"], 9)



class TheButton(unittest.TestCase):
    """T031c: the button beside the stick is one more press through the door."""

    def test_a_press_is_true_and_alone(self) -> None:
        self.assertEqual(tvos.validate_island({"type": "island", "press": True}), {"type": "island", "press": True})
        for bad in ({"press": 1}, {"press": "pat"}, {"press": None}, {"press": True, "fly": "qs"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tvos.validate_island({"type": "island", **bad})

    def test_the_door_gives_the_press_its_own_slot(self) -> None:
        d, sent, clock = door()
        d.put(tvos.validate_island({"type": "island", "steer": {"x": 1, "y": 0}}))
        d.put(tvos.validate_island({"type": "island", "press": True}))
        clock.go(1)
        last = sent[-1]["island"]
        self.assertEqual(last["press"], {"n": last["steer"]["n"] + 1, "who": "owner"})
        self.assertEqual(last["steer"]["x"], 1)

    def test_the_page_counts_a_press(self) -> None:
        self.assertIn("'press'", (ROOT / "design" / "village" / "game.js").read_text().split("export const MOVES")[1].split("\n")[0])


if __name__ == "__main__":
    unittest.main()
