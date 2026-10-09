"""Smiski Island on a phone or a computer, away from the TV (/island/play).

Chris, 2026-10-08: "i want to see and interact with the island on the
website". The TV's island page, for a player, through the public door
(island.leveragedxlabs.com sends "/" to this page, and its Caddy block
passes only paths that start with /island or /games/island). The page reads
the saved island itself and takes its own stick, Do and keys (design/village/
app.js, web mode). A guest and a stranger get nothing, and the TV's games
stay the TV's.
"""
from __future__ import annotations

import gzip
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
from tests.test_the_games_on_the_living_room_tv import get
import server
from homectl import island_live, island_town

ROOT = Path(server.config.APP_DIR)
STRANGER = "someone@example.org"


class Door(unittest.TestCase):
    def setUp(self) -> None:
        p = patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON}))
        p.start()
        self.addCleanup(p.stop)


class ThePage(Door):
    def test_the_owner_gets_the_island_with_the_player_named(self) -> None:
        status, head, body = ask("/island/play", CHRIS)
        self.assertEqual(status, 200)
        page = body.decode()
        self.assertIn('src="/games/island.js"', page)
        self.assertIn('href="/games/island.css"', page)
        self.assertIn('<meta name="island-who" content="owner">', page)
        self.assertIn('<meta name="island-token" content="', page)
        self.assertIn("user-scalable=no", page)
        self.assertEqual(head["cache-control"], "no-store")

    def test_its_rules_let_it_read_this_server_and_nothing_else(self) -> None:
        csp = ask("/island/play", CHRIS)[1]["content-security-policy"]
        self.assertIn("connect-src 'self';", csp)
        self.assertIn("script-src 'self' https://cdnjs.cloudflare.com;", csp)
        self.assertIn("style-src 'self';", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        # The TV's page keeps its own rules: it talks to nothing.
        self.assertIn("connect-src 'none'", get("/games/island")[2])

    def test_a_guest_and_a_stranger_get_nothing(self) -> None:
        self.assertEqual(ask("/island/play", AARON)[0], 403)
        self.assertNotEqual(ask("/island/play", STRANGER)[0], 200)
        with patch.object(server, "ISLAND_PLAYERS", {}):
            self.assertEqual(ask("/island/play", CHRIS)[0], 403)

    def test_this_machine_gets_it_too(self) -> None:
        status, body, _ = get("/island/play")
        self.assertEqual(status, 200)
        self.assertIn(b'<meta name="island-who" content="owner">', body)


class ItsFiles(Door):
    def test_a_player_gets_the_island_script_and_style_through_the_door(self) -> None:
        for name, kind in (("island.js", "text/javascript"), ("island.css", "text/css")):
            status, head, _ = ask("/games/" + name, CHRIS)
            self.assertEqual(status, 200, name)
            self.assertIn(kind, head["content-type"])

    def test_the_rest_stays_the_tvs(self) -> None:
        # The TV's island page and the TV's games are not for the door, even
        # for the owner, and a guest gets no island file at all.
        for path in ("/games/island", "/games/golf", "/games/", "/games/golf.js", "/games/boot.js"):
            self.assertEqual(ask(path, CHRIS)[0], 404, path)
        for path in ("/games/island.js", "/games/island.css"):
            self.assertEqual(ask(path, AARON)[0], 404, path)
            self.assertEqual(ask(path, STRANGER)[0], 404, path)


class WhatItReads(Door):
    def test_a_player_reads_the_saved_island_through_the_door(self) -> None:
        # The page asks GET /island/tv for the Smiskis it draws and walks.
        status, _, body = ask("/island/tv", CHRIS)
        self.assertEqual(status, 200)
        self.assertIsInstance(json.loads(body)["smiskis"], list)
        for who in (AARON, STRANGER):
            self.assertIn(ask("/island/tv", who)[0], (401, 403), who)


class OneSmiskiOnEveryScreen(Door):
    """Chris, 2026-10-08: "When I load it up on my computer and my phone and I
    move [on] my phone, it's two different states. They need to be the same
    state." The page that walks a Smiski sends where it stands; every page
    hears it (homectl/island_live.py)."""

    def setUp(self) -> None:
        super().setUp()
        island_live.forget()
        self.addCleanup(island_live.forget)

    def report(self, **more) -> dict:
        return {"x": 3.5, "z": -2.25, "aim": 1.2, "vx": 1.5, "vz": 0, "go": True, "p": 0,
                "c": "phone1", "state": "out", "to": "j3", **more}

    def test_a_report_from_one_page_reaches_every_page(self) -> None:
        status, _, body = ask("/island/at", CHRIS, self.report())
        self.assertEqual(status, 200, body)
        seq = json.loads(body)["seq"]
        status, _, body = ask(f"/island/live?after={seq - 1}", CHRIS)
        self.assertEqual(status, 200)
        got = json.loads(body)
        self.assertEqual(got["seq"], seq)
        me = got["at"]["owner"]
        self.assertEqual((me["x"], me["z"], me["go"], me["c"], me["state"], me["to"]), (3.5, -2.25, True, "phone1", "out", "j3"))
        self.assertGreaterEqual(me["age"], 0)

    def test_the_server_names_the_player_and_a_guest_or_a_stranger_sends_nothing(self) -> None:
        self.assertEqual(ask("/island/at", CHRIS, self.report(player="someone"))[0], 200)
        self.assertEqual(list(json.loads(ask("/island/live", CHRIS)[2])["at"]), ["owner"])
        for who in (AARON, STRANGER):
            self.assertIn(ask("/island/at", who, self.report())[0], (401, 403), who)
            self.assertIn(ask("/island/live", who)[0], (401, 403), who)
        # Another site's page cannot post with the Google cookie.
        self.assertEqual(ask("/island/at", CHRIS, self.report(), headers={"X-Jarvis-Remote": "0"})[0], 403)

    def test_a_place_off_the_island_or_not_a_number_is_refused(self) -> None:
        for bad in ({"x": "3"}, {"x": float("nan")}, {"z": 1e6}, {"vx": 500}, {"c": "a b"}, {"p": -1}, {"state": 5}):
            self.assertEqual(ask("/island/at", CHRIS, self.report(**bad))[0], 400, bad)
        self.assertEqual(json.loads(ask("/island/live", CHRIS)[2])["at"], {})

    def test_a_page_waits_for_news_and_hears_it_at_once(self) -> None:
        seq = json.loads(ask("/island/live", CHRIS)[2])["seq"]
        t = time.monotonic()
        self.assertEqual(json.loads(ask(f"/island/live?after={seq}&wait=0.3", CHRIS)[2])["seq"], seq)
        self.assertGreaterEqual(time.monotonic() - t, 0.25)   # nothing new: it waited
        got = {}
        waiter = threading.Thread(target=lambda: got.update(json.loads(ask(f"/island/live?after={seq}&wait=10", CHRIS)[2])))
        waiter.start()
        time.sleep(0.1)
        t = time.monotonic()
        ask("/island/at", CHRIS, self.report(x=7))
        waiter.join(5)
        self.assertLess(time.monotonic() - t, 1.0)   # the news woke it
        self.assertEqual(got["at"]["owner"]["x"], 7)
        # A count from before a restart answers at once.
        t = time.monotonic()
        ask(f"/island/live?after={seq + 999}&wait=10", CHRIS)
        self.assertLess(time.monotonic() - t, 1.0)


# A stand-in for the town's program: a whole picture, then changes, 50 lines
# a second, and every line it is told goes to stderr's file.
STAND_IN = """
import os, sys, time, threading
heard = open(sys.argv[1], 'a')
def listen():
    for line in sys.stdin:
        heard.write(line); heard.flush()
    os._exit(0)
threading.Thread(target=listen, daemon=True).start()
t = 0
while True:
    print('{"t":%d,"k":1,"f":[]}' % t if t % 10 == 0 else '{"t":%d,"f":{}}' % t, flush=True)
    t += 1
    time.sleep(0.02)
"""


class OneTownOnEveryScreen(Door):
    """Chris, 2026-10-08: "make the whole town the same on every screen". This
    machine runs one town while a page watches (homectl/island_town.py), and
    every page draws its lines (GET /island/town)."""

    def town(self, cmd=None, idle=0.2) -> island_town.Town:
        self.heard = Path(self.enterContext(__import__("tempfile").TemporaryDirectory())) / "heard"
        t = island_town.Town(ROOT / "design" / "village" / "town_sim.mjs", island=lambda: {"smiskis": []},
                             reports=lambda: {}, cmd=cmd or [sys.executable, "-c", STAND_IN, str(self.heard)], idle=idle)
        self.addCleanup(t.stop)
        return t

    def take(self, watch, n: int) -> list[dict]:
        return [json.loads(next(watch)) for _ in range(n)]

    def test_a_page_starts_at_a_whole_picture_and_two_pages_get_the_same_town(self) -> None:
        t = self.town()
        a = t.watch()
        first = self.take(a, 12)
        self.assertEqual(first[0].get("k"), 1)
        self.assertEqual([m["t"] for m in first], list(range(first[0]["t"], first[0]["t"] + 12)))
        b = t.watch()   # a page that comes later: from the next whole picture, in the same town
        late = self.take(b, 3)
        self.assertEqual(late[0].get("k"), 1)
        self.assertGreater(late[0]["t"], first[0]["t"])
        self.assertTrue(t.running())
        a.close(); b.close()

    def test_the_town_hears_the_island_and_each_new_place(self) -> None:
        t = self.town()
        w = t.watch()
        self.take(w, 2)
        t.tell({"at": {"owner": {"x": 1}}})
        time.sleep(0.3)
        told = [json.loads(l) for l in self.heard.read_text().splitlines()]
        self.assertIn("island", told[0])       # told the island as it starts
        self.assertIn("at", told[0])
        self.assertEqual(told[-1], {"at": {"owner": {"x": 1}}})
        w.close()

    def test_it_stops_when_nobody_watches_and_starts_again_for_the_next_page(self) -> None:
        with patch.object(island_town, "TELL", 0.1):
            t = self.town(idle=0.2)
            w = t.watch()
            self.take(w, 2)
            w.close()
            for _ in range(40):
                if not t.running():
                    break
                time.sleep(0.1)
            self.assertFalse(t.running())
            w = t.watch()
            self.assertEqual(self.take(w, 1)[0].get("k"), 1)
            w.close()

    def test_a_town_that_cannot_start_ends_the_watch_and_is_not_tried_at_once(self) -> None:
        t = self.town(cmd=["/nonexistent/node", "x"])
        self.assertEqual(list(t.watch()), [])
        with patch.object(subprocess, "Popen", side_effect=AssertionError("tried again at once")):
            self.assertEqual(list(t.watch()), [])

    def test_a_town_that_stops_by_itself_ends_the_watch(self) -> None:
        t = self.town(cmd=[sys.executable, "-c", "print('{\"t\":0,\"k\":1,\"f\":[]}', flush=True)"])
        self.assertEqual([json.loads(l)["t"] for l in t.watch()], [0])

    def test_a_player_gets_the_town_through_the_door_and_nobody_else(self) -> None:
        lines = [b'{"t":0,"k":1,"f":[]}', b'{"t":1,"f":{}}']
        with patch.object(server.ISLAND_TOWN, "watch", return_value=iter(lines)):
            status, head, body = ask("/island/town", CHRIS)
        self.assertEqual(status, 200)
        self.assertEqual(head["content-type"], "text/event-stream")
        self.assertEqual(body, b"".join(b"data: " + l + b"\n\n" for l in lines))
        with patch.object(server.ISLAND_TOWN, "watch", side_effect=AssertionError("the town was started")):
            for who in (AARON, STRANGER):
                self.assertIn(ask("/island/town", who)[0], (401, 403), who)

    def test_a_new_place_is_told_to_the_town(self) -> None:
        island_live.forget()
        self.addCleanup(island_live.forget)
        with patch.object(server.ISLAND_TOWN, "tell") as tell:
            ask("/island/at", CHRIS, {"x": 2, "z": 3, "c": "p1"})
        (told,), _ = tell.call_args
        self.assertEqual((told["at"]["owner"]["x"], told["at"]["owner"]["z"]), (2, 3))

    @unittest.skipUnless(island_town.node(), "no node on this machine")
    def test_the_real_town_runs_and_the_mirror_draws_what_it_shows(self) -> None:
        # The town's own program, for one second: whole pictures of 50 Smiskis.
        t = island_town.Town(ROOT / "design" / "village" / "town_sim.mjs", island=lambda: {"smiskis": []}, reports=lambda: {})
        self.addCleanup(t.stop)
        w = t.watch()
        got = [json.loads(next(w)) for _ in range(20)]
        w.close()
        self.assertEqual(got[0].get("k"), 1)
        self.assertEqual(len(got[0]["f"]), 50)
        self.assertGreater(got[-1]["t"], got[0]["t"] + 0.8)
        # And with no browser: a second town that only draws the pictures shows what the first shows.
        check = subprocess.run([island_town.node(), str(ROOT / "design" / "village" / "mirror_check.mjs")],
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(check.returncode, 0, check.stdout[-800:] + check.stderr[-400:])


# The town's own code, the files town_sim.mjs runs on the Mini with no page.
TOWN_FILES = ("life.js", "game.js", "cycle.js", "plan.js", "cat.js", "mirror.js")
# Loads them in Node, proves there is no page, and steps a town for 5 seconds.
NO_PAGE = """
const at = process.argv[1];
const [life, game, cycle, plan, cat, mirror] = await Promise.all(
  %s.map(f => import(new URL(f, 'file://' + at + '/'))));
if (typeof document !== 'undefined' || typeof window !== 'undefined') throw new Error('a page is here');
const town = life.makeLife({seed: 7});
const play = game.makeGame(town, {}), follow = game.makeFollow(town);
town.night(cycle.phase(Date.now()).dark);
play.take({smiskis: []});
for (let i = 0; i < 200; i++) { follow({}, {}, i / 40); town.step(1 / 40); }
if (town.folk.length !== 50 || !plan.NODES || !cat.makeCat || !mirror.pack(town).f) throw new Error('no town');
console.log('a town ran');
""" % json.dumps(list(TOWN_FILES))


@unittest.skipUnless(island_town.node(), "no node on this machine")
class TheTownNeedsNoPage(unittest.TestCase):
    """Chris's note N004: the Mini runs the town with no page, and a web page
    draws it through mirror.js. The gate's list of checks lives in gameloop/,
    so the suite carries these two, each proved against a broken copy."""

    def copy(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for f in (ROOT / "design" / "village").iterdir():
            if f.suffix in (".js", ".mjs"):
                shutil.copy(f, tmp.name)
        return Path(tmp.name)

    def mirror_check(self, at: Path) -> subprocess.CompletedProcess:
        return subprocess.run([island_town.node(), str(at / "mirror_check.mjs")],
                              capture_output=True, text=True, timeout=120)

    def no_page(self, at: Path) -> subprocess.CompletedProcess:
        return subprocess.run([island_town.node(), "--input-type=module", "-e", NO_PAGE, str(at)],
                              capture_output=True, text=True, timeout=60)

    def test_the_mirror_check_fails_when_a_smiski_shows_what_mirror_js_does_not_carry(self) -> None:
        at = self.copy()
        ok = self.mirror_check(at)
        self.assertEqual(ok.returncode, 0, ok.stdout[-800:] + ok.stderr[-400:])
        life = at / "life.js"
        text = life.read_text()
        self.assertIn("high: 1.2, ride: false},", text)
        life.write_text(text.replace("high: 1.2, ride: false},", "high: 1.2, ride: false, wave: 0},", 1))
        broken = self.mirror_check(at)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn("mirror.js does not carry", broken.stdout)

    def test_the_towns_code_runs_in_node_with_no_page(self) -> None:
        ok = self.no_page(ROOT / "design" / "village")
        self.assertEqual(ok.returncode, 0, ok.stdout[-400:] + ok.stderr[-800:])
        self.assertIn("a town ran", ok.stdout)
        at = self.copy()
        cat = at / "cat.js"
        cat.write_text(cat.read_text() + "\ndocument.title = 'cat';\n")
        broken = self.no_page(at)
        self.assertNotEqual(broken.returncode, 0)
        self.assertIn("document is not defined", broken.stderr)


class TheScriptLoadsOnce(Door):
    def test_a_second_visit_gets_not_changed_and_the_first_gets_it_gzipped(self) -> None:
        status, head, body = ask("/games/island.js", CHRIS, headers={"Accept-Encoding": "gzip, br"})
        self.assertEqual(status, 200)
        self.assertEqual(head["content-encoding"], "gzip")
        file = ROOT / "livingroom" / "public" / "games" / "island.js"
        self.assertEqual(gzip.decompress(body), file.read_bytes())
        self.assertIn("no-cache", head["cache-control"])
        tag = head["etag"]
        for sent in (tag, "W/" + tag, '"old", ' + tag):
            status, head, body = ask("/games/island.js", CHRIS, headers={"If-None-Match": sent})
            self.assertEqual((status, body), (304, b""), sent)
        self.assertEqual(ask("/games/island.js", CHRIS, headers={"If-None-Match": '"old"'})[0], 200)


# Just the part of three.js that orbit.js uses, with real camera sums, so the
# camera runs in Node with no page and no network.
THREE_STUB = r"""
export class Vector3 {
  constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; }
  set(x, y, z) { this.x = x; this.y = y; this.z = z; return this; }
  copy(v) { return this.set(v.x, v.y, v.z); }
  clone() { return new Vector3(this.x, this.y, this.z); }
  project(cam) {
    const p = cam.position, [r, u, f] = cam.basis, d = [this.x - p.x, this.y - p.y, this.z - p.z];
    const dot = a => a[0] * d[0] + a[1] * d[1] + a[2] * d[2], k = 1 / Math.tan(cam.fov * Math.PI / 360), z = dot(f);
    return this.set(dot(r) * k / cam.aspect / z, dot(u) * k / z, 1);
  }
}
export class PerspectiveCamera {
  constructor(fov, aspect, near, far) {
    Object.assign(this, {fov, aspect, near, far, position: new Vector3(), basis: [[1, 0, 0], [0, 1, 0], [0, 0, -1]]});
    this.quaternion = {clone: () => this.quaternion, copy() {}};
  }
  lookAt(t) {
    const p = this.position, f = [t.x - p.x, t.y - p.y, t.z - p.z], n = a => { const l = Math.hypot(...a); return a.map(x => x / l); };
    const fw = n(f), r = n([-fw[2], 0, fw[0]]), u = [r[1] * fw[2] - r[2] * fw[1], r[2] * fw[0] - r[0] * fw[2], r[0] * fw[1] - r[1] * fw[0]];
    this.basis = [r, u, fw];
  }
  updateMatrixWorld() {}
  updateProjectionMatrix() {}
}
"""

ORBIT_RUN = r"""
import {makeOrbit} from './orbit.js';
const dt = 1 / 60, turn = v => ((v.at.turn % 360) + 360) % 360;
const moved = (a, b) => ((b - a) % 360 + 540) % 360 - 180;
const settled = () => { const v = makeOrbit(16 / 9, {spin: 0}); for (let i = 0; i < 30; i++) v.step(dt); return v; };
const out = {};
let v = settled(), t0 = turn(v);
v.look(30, 0); out.look_now = moved(t0, turn(v)); v.step(dt); out.look_step = moved(t0, turn(v));
v = settled(); const z0 = v.at.zoom;
v.zoom(2); out.zoom_now = v.at.zoom / z0; v.step(dt); out.zoom_step = v.at.zoom / z0;
v = settled(); t0 = turn(v);
v.push(30, 0); v.step(dt); out.push_step = moved(t0, turn(v));
for (let i = 1; i < 180; i++) v.step(dt);
out.push_3s = moved(t0, turn(v));
console.log(JSON.stringify(out));
"""


def run_orbit(orbit_src: str) -> dict:
    """Run orbit.js (as given) in Node beside the real plan.js and close.js."""
    village = ROOT / "design" / "village"
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "three.mjs").write_text(THREE_STUB)
        (d / "orbit.js").write_text(orbit_src.replace("from 'three'", "from './three.mjs'"))
        for name in ("plan.js", "close.js"):
            shutil.copy(village / name, d / name)
        (d / "package.json").write_text('{"type": "module"}')
        (d / "run.mjs").write_text(ORBIT_RUN)
        out = subprocess.run(["node", str(d / "run.mjs")], capture_output=True, text=True, timeout=60)
        if out.returncode:
            raise AssertionError(out.stderr)
        return json.loads(out.stdout.strip().splitlines()[-1])


class TheHands(unittest.TestCase):
    def test_the_web_page_has_its_own_stick_do_keys_and_today(self) -> None:
        app = (ROOT / "design" / "village" / "app.js").read_text()
        self.assertIn("location.pathname === '/island/play'", app)
        for part in ("iw-stick", "iw-do", "iw-today", "fetch('/island/tv'", "'steer'", "'let_go'", "'press'", "ArrowUp",
                     "fetch('/island/at'", "/island/live?after=", "'X-Jarvis-Remote': '1'", "life.put(", "Frame.onShape",
                     "fetch('/island/town'", "window.town.follow(", "mirror?.take("):
            self.assertIn(part, app)
        built = (ROOT / "livingroom" / "public" / "games" / "island.js").read_text()
        self.assertIn(app, built)
        self.assertIn(".iw-stick", (ROOT / "livingroom" / "public" / "games" / "island.css").read_text())

    def test_the_hands_move_the_camera_at_once_as_in_a_phone_game(self) -> None:
        # Chris, 2026-10-08: "react instantly to my swipe ... PUBG mobile level
        # of control". The whole screen takes the hands: a thumb on the lower
        # left is the stick where it lands, other fingers turn the view in the
        # same frame (orbit.js look, not the gliding push), two pinch, and the
        # camera rides behind the Smiski the stick walks.
        app = (ROOT / "design" / "village" / "app.js").read_text()
        for part in ("iw-pad", "grab(e, true)", "view.look(", "view.zoom(", "push(...sent, true)"):
            self.assertIn(part, app)
        self.assertNotIn("view.push(", app)
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("if (Frame.web) view.ride(", theme)
        built = (ROOT / "livingroom" / "public" / "games" / "island.js").read_text()
        for part in ("look(dTurn, dTilt = 0)", "ride(spot)", "function makeBodies(THREE, layer)", "cycle.makeBodies(THREE, ink.GLOW)"):
            self.assertIn(part, built)
        self.assertIn(".iw-pad", (ROOT / "livingroom" / "public" / "games" / "island.css").read_text())

    def test_a_look_moves_the_camera_in_the_same_step_and_a_push_glides(self) -> None:
        # T087, from N005: on the web page a finger moves the camera in the
        # same frame (orbit.js look and zoom); the TV keeps push and set, the
        # glide. orbit.js runs in Node with a small three.js of its own.
        seen = run_orbit((ROOT / "design" / "village" / "orbit.js").read_text())
        self.assertAlmostEqual(seen["look_now"], 30, delta=0.01)
        self.assertAlmostEqual(seen["look_step"], 30, delta=0.01)
        self.assertAlmostEqual(seen["zoom_now"], 2, delta=0.001)
        self.assertAlmostEqual(seen["zoom_step"], 2, delta=0.001)
        self.assertLess(seen["push_step"], 15)
        self.assertGreater(seen["push_step"], 0)
        self.assertAlmostEqual(seen["push_3s"], 30, delta=0.5)
        # The TV page's look from the remote still glides.
        theme = (ROOT / "design" / "village" / "theme.html").read_text()
        self.assertIn("look: l => view.set(", theme)

    def test_a_look_that_only_sets_the_goal_fails_the_check(self) -> None:
        src = (ROOT / "design" / "village" / "orbit.js").read_text()
        line = "at.turn = goal.turn; at.tilt = goal.tilt; speed.turn = speed.tilt = 0;"
        self.assertIn(line, src)
        seen = run_orbit(src.replace(line, ""))
        self.assertLess(seen["look_step"], 15)
        line = "at.zoom = goal.zoom; speed.zoom = 0;"
        self.assertIn(line, src)
        seen = run_orbit(src.replace(line, ""))
        self.assertLess(seen["zoom_step"], 1.5)

    def test_every_path_the_page_asks_for_starts_with_island(self) -> None:
        # island.leveragedxlabs.com passes only "/", /island* and /games/island*.
        app = (ROOT / "design" / "village" / "app.js").read_text()
        import re
        for path in re.findall(r"""['"`](/[a-z][^'"`?]*)""", app):
            self.assertTrue(path.startswith(("/island", "/games/island")), path)


if __name__ == "__main__":
    unittest.main()
