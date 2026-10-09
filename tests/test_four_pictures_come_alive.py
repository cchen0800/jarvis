"""Four pictures become four themes that live, and one of them plays tennis.

Chris, 2026-10-07, with four pictures (two soft shapes, a green meadow, a
soft cloud of colour, a blue tennis court from above): "Design a bunch for
these photos. For the tennis one, I want you to actually create some type
of basic logic that can simulate random tennis game."

So themes 84 to 87. Nothing in them is a film. The tennis match is real
logic in design/screensavers/court.js: a ball under gravity, players with a
top speed, shots that miss by chance, and the true score. This file holds:

- each theme has its page, its tile and its line in the list, and both TVs
  can load what it needs,
- the score follows the rules of tennis (a game, deuce, a tiebreak, who
  serves, when the players change ends),
- a whole match plays to its end without a screen, the same seed plays the
  same match, and the numbers look like tennis (rallies of a sane length,
  first serves that miss about a third of the time),
- on a TV each theme takes the remote with Up and gives it back with Back,
  and OK still wakes the TV before that.
"""
from __future__ import annotations

import functools
import http.server
import json
import re
import shutil
import subprocess
import threading
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import wallpapers
from tools import headless
import server
from tests.test_the_tv_os_remote import get
from tests.test_a_city_lives_on_the_tv import Quiet, ROOM

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
NEW = ["84-blue-court", "85-high-pasture", "86-warm-and-cool", "87-soft-dune"]
NODE = shutil.which("node")


def court(script: str):
    """Run a few lines of JavaScript against the match and read back what they print."""
    got = subprocess.run([NODE, "-e", "const Court=require('./court.js');" + script], cwd=THEMES,
                         capture_output=True, text=True, timeout=120)
    if got.returncode:
        raise AssertionError(got.stderr[-800:])
    return json.loads(got.stdout)


class EachThemeIsWholeTests(unittest.TestCase):
    def test_each_theme_has_its_page_its_tile_and_its_line(self) -> None:
        listed = {r["id"]: r for r in wallpapers.themes()}
        for theme in NEW:
            page = (THEMES / f"{theme}.html").read_text()
            self.assertIn(f'data-id="{theme}"', page)
            self.assertTrue((THEMES / "thumbs" / f"{theme}.jpg").is_file(), theme)
            # Not "Pictures": that group is for picture.js themes, whose words
            # the phone's Layout block moves, and these set their own
            # (2026-10-09: the block showed and saved, and nothing moved).
            self.assertEqual(listed[theme]["group"], "Alive")
            self.assertNotIn("picture.js", page, theme)
            self.assertIn("Frame.remote(", page, theme)
            self.assertNotIn("<video", page, theme)

    def test_both_tvs_can_load_what_the_themes_need(self) -> None:
        for path in ("/tvos/themes/84-blue-court.html", "/tvos/themes/court.js", "/tvos/themes/87-soft-dune.html",
                     "/tvos/themes/pictures/high-pasture.jpg", "/tvos/themes/thumbs/86-warm-and-cool.jpg"):
            status, _ = get(path, peer="192.168.1.77")
            self.assertEqual(status, 200, path)
        # The meadow as Chris sent it stays at home.
        status, _ = get("/tvos/themes/pictures/high-pasture-source.png", peer="192.168.1.77")
        self.assertEqual(status, 404)
        text = (ROOT / "livingroom" / "server.mjs").read_text()
        rule = re.search(r"const THEME_FILE=/(.+?)/;", text).group(1).replace("\\/", "/")
        for name in ("/themes/court.js", "/themes/themes.js", "/themes/84-blue-court.html"):
            self.assertRegex(name, rule)

    def test_the_fonts_are_the_tvs_own(self) -> None:
        # No theme here waits for a font from the internet.
        for theme in NEW:
            self.assertNotIn("fonts.googleapis", (THEMES / f"{theme}.html").read_text(), theme)


@unittest.skipUnless(NODE, "no node on this machine")
class TheScoreIsTennisTests(unittest.TestCase):
    def test_four_points_win_a_game_and_the_serve_changes_hands(self) -> None:
        got = court("""const s=Court.Score(0),names=['Ann','Bo'],said=[];
          for(let i=0;i<3;i++) {Court.award(s,0);said.push(Court.say(s,names));}
          const out=Court.award(s,0);
          console.log(JSON.stringify({said,out,games:s.games,server:s.server,pts:s.pts}))""")
        self.assertEqual(got["said"], ["15 – Love", "30 – Love", "40 – Love"])
        self.assertTrue(got["out"]["game"])
        self.assertTrue(got["out"]["ends"], "the players change ends after the first game")
        self.assertEqual(got["games"], [[1, 0]])
        self.assertEqual(got["server"], 1)
        self.assertEqual(got["pts"], [0, 0])

    def test_deuce_needs_two_points_in_a_row(self) -> None:
        got = court("""const s=Court.Score(0),names=['Ann','Bo'],said=[];
          for(const i of [0,1,0,1,0,1]) Court.award(s,i);
          said.push(Court.say(s,names),Court.stake(s));
          Court.award(s,1);said.push(Court.say(s,names),Court.points(s,1),Court.stake(s));
          Court.award(s,0);said.push(Court.say(s,names));
          Court.award(s,0);Court.award(s,0);
          console.log(JSON.stringify({said,games:s.games}))""")
        self.assertEqual(got["said"], ["Deuce", "", "Advantage Bo", "AD", "Break point", "Deuce"])
        self.assertEqual(got["games"], [[1, 0]])

    def test_six_games_all_is_a_tiebreak_to_seven_by_two(self) -> None:
        got = court("""const s=Court.Score(0);
          const game=i=>{for(let k=0;k<4;k++) Court.award(s,i);};
          for(let n=0;n<5;n++) {game(0);game(1);}
          game(0);const at65=JSON.stringify(s.games);game(1);
          const tb=s.tb,first=s.server,servers=[],ends=[];
          for(let n=0;n<12;n++) {servers.push(s.server);const o=Court.award(s,n%2);if(o.ends) ends.push(n+1);}
          const all66=s.pts.slice();
          Court.award(s,0);const o=Court.award(s,0);
          console.log(JSON.stringify({at65,tb,first,servers,ends,all66,o,games:s.games,sets:s.sets,next:s.server}))""")
        self.assertEqual(got["at65"], "[[6,5]]", "six games to five is not yet a set")
        self.assertTrue(got["tb"])
        first = got["first"]
        other = 1 - first
        self.assertEqual(got["servers"], [first, other, other, first, first, other, other, first, first, other, other, first],
                         "one serve, then two each")
        self.assertEqual(got["ends"], [6, 12], "ends change every six points")
        self.assertEqual(got["all66"], [6, 6])
        self.assertTrue(got["o"]["set"])
        self.assertEqual(got["games"], [[7, 6], [0, 0]])
        self.assertEqual(got["sets"], [1, 0])
        self.assertEqual(got["next"], other, "the one who received first in the tiebreak serves the next set")

    def test_two_sets_win_the_match(self) -> None:
        got = court("""const s=Court.Score(1);let last;
          for(let n=0;n<48;n++) last=Court.award(s,1);
          console.log(JSON.stringify({last,over:s.over,winner:s.winner,games:s.games,sets:s.sets}))""")
        self.assertTrue(got["last"]["match"])
        self.assertTrue(got["over"])
        self.assertEqual(got["winner"], 1)
        self.assertEqual(got["games"], [[0, 6], [0, 6]])


PLAY = """
function play(seed,until) {
  const m=Court.Match({seed}),log=[],bad=[];let guard=0,servers=[],last=null;
  while(m.stats.matches<1 && guard++<3e6) {
    m.step(1/120);
    const b=m.ball;
    if(!(Number.isFinite(b.x)&&Number.isFinite(b.z))) bad.push('ball lost at '+m.t);
    if(b.z<-0.01) bad.push('ball under the ground at '+m.t);
    for(const p of m.players) if(Math.abs(p.x)>22||Math.abs(p.y)>15) bad.push(p.name+' ran away at '+m.t);
    for(const e of m.events.splice(0)) {
      if(e.type==='hit' && e.kind==='serve') {
        const sv=m.players[m.score.server];
        if(e.by!==m.score.server) bad.push('the wrong player served');
        if(Math.sign(e.x)!==sv.side) bad.push('served from the wrong side');
        if(Math.abs(e.x)<Court.HALF-0.2) bad.push('served from inside the court');
      }
      if(e.type==='hit' && e.kind!=='serve' && Math.sign(e.x)!==m.players[e.by].side) bad.push('hit from the wrong side of the net');
      if(e.type==='score') log.push([e.winner,JSON.stringify(m.score.games),m.call]);
    }
    if(until && m.t>until) break;
  }
  return {m,log,bad:bad.slice(0,5),guard};
}
"""


@unittest.skipUnless(NODE, "no node on this machine")
class AMatchPlaysItselfTests(unittest.TestCase):
    def test_a_match_plays_to_its_end_and_breaks_no_rule(self) -> None:
        got = court(PLAY + """const {m,log,bad}=play(11);
          console.log(JSON.stringify({bad,stats:m.stats,games:m.score.games,sets:m.score.sets,winner:m.score.winner,
            call:log[log.length-1][2],minutes:m.t/60,names:m.players.map(p=>p.name)}))""")
        self.assertEqual(got["bad"], [])
        self.assertEqual(got["stats"]["matches"], 1)
        self.assertEqual(max(got["sets"]), 2)
        winner = got["winner"]
        for games in got["games"]:
            top, low = max(games), min(games)
            self.assertTrue((top == 6 and low <= 4) or (top == 7 and low in (5, 6)), games)
        self.assertEqual(got["call"], "Game, set and match " + got["names"][winner])
        self.assertLess(got["minutes"], 240)

    def test_the_same_seed_plays_the_same_match_and_another_seed_does_not(self) -> None:
        got = court(PLAY + """const a=play(5,400),b=play(5,400),c=play(6,400);
          console.log(JSON.stringify({a:a.log,b:b.log,c:c.log,names:[a.m.players.map(p=>p.name),c.m.players.map(p=>p.name)]}))""")
        self.assertGreater(len(got["a"]), 5)
        self.assertEqual(got["a"], got["b"])
        self.assertNotEqual(got["a"], got["c"])

    def test_the_numbers_look_like_tennis(self) -> None:
        got = court(PLAY + """const t={points:0,shots:0,firstIn:0,firstTried:0,aces:0,doubles:0,outs:0,nets:0,winners:0,longest:0};
          for(let seed=1;seed<=12;seed++) {const s=play(seed).m.stats;for(const k in t) t[k]=k==='longest'?Math.max(t[k],s[k]):t[k]+s[k];}
          console.log(JSON.stringify(t))""")
        points = got["points"]
        self.assertGreater(points, 800)
        self.assertEqual(points, got["aces"] + got["doubles"] + got["outs"] + got["nets"] + got["winners"], "each point ends one way")
        rally = got["shots"] / points
        self.assertTrue(4 < rally < 11, f"a point is {rally:.1f} shots long")
        first = got["firstIn"] / got["firstTried"]
        self.assertTrue(.5 < first < .8, f"{first:.0%} of first serves go in")
        self.assertTrue(.005 < got["aces"] / points < .12)
        self.assertLess(got["doubles"] / points, .06)
        self.assertGreater(got["outs"], 0)
        self.assertGreater(got["nets"], 0)
        self.assertLess(got["longest"], 150)

    def test_the_players_change_ends_and_two_new_ones_come_after_the_match(self) -> None:
        got = court("""const m=Court.Match({seed:3});const first=m.players.map(p=>p.name),sides=[m.players[0].side];let guard=0;
          while(m.stats.games<1 && guard++<2e6) m.step(1/120);
          while(m.phase!=='ready' && guard++<2e6) m.step(1/120);
          sides.push(m.players[0].side);const x=m.players[0].x;
          while(m.matches<2 && guard++<6e6) m.step(1/60);
          console.log(JSON.stringify({first,sides,x,next:m.players.map(p=>p.name),phase:m.phase,games:m.score.games}))""")
        self.assertEqual(got["sides"][0], -got["sides"][1], "after one game the players change ends")
        self.assertEqual(got["x"] > 0, got["sides"][1] > 0, "and the player walked there")
        self.assertEqual(got["phase"], "enter")
        self.assertEqual(got["games"], [[0, 0]])
        self.assertEqual(len(set(got["next"])), 2)


# What a theme in the screensaver's frame shows now: its strip of keys, and any error.
SEEN = """(()=>{const d=document.querySelector('.jsb-under iframe')?.contentDocument;if(!d) return null;
  const hud=d.querySelector('[class*="-hud"]');
  return {held:hud.classList.contains('on'),keys:[...hud.children].map(n=>n.textContent),
    error:d.getElementById('fr-error')?.textContent||'',title:d.title};})()"""


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheRemoteTakesHoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT)))
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.chrome = headless.Chrome(size=(1280, 720)).__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)
        cls.web.shutdown()
        cls.web.server_close()

    def start(self, scene: str) -> None:
        self.chrome.goto(f"http://127.0.0.1:{self.web.server_address[1]}/tests/fixtures/pages/standby-home.html")
        self.run_js(ROOM + "saver.show({scene:%s});" % json.dumps(scene) + """
          for(let i=0;i<80;i++) {await wait(100);const f=document.querySelector('.jsb-under iframe');
            if(f?.contentWindow?.Frame && f.contentDocument.readyState==='complete') break;}
          await wait(600);""")

    def run_js(self, body: str):
        return self.chrome.evaluate("(async()=>{await ready;%s})()" % body)

    def press(self, *names: str) -> list:
        return self.run_js("const out=[];for(const k of %s) {out.push(saver.key(k));await wait(250);}return out;" % json.dumps(list(names)))

    def seen(self) -> dict:
        return self.chrome.evaluate(SEEN)

    def test_each_theme_runs_and_up_takes_hold_and_back_lets_go(self) -> None:
        for theme in NEW:
            with self.subTest(theme=theme):
                self.start(theme)
                self.assertEqual(self.seen()["error"], "")
                self.assertEqual(self.press("enter"), [False], "OK wakes the TV until Up")
                self.assertFalse(self.seen()["held"])
                self.assertEqual(self.press("up"), [True])
                self.assertTrue(self.seen()["held"])
                self.assertEqual(self.press("left", "enter", "right"), [True, True, True])
                self.assertEqual(self.run_js("return saver.where().scene;"), theme, "the arrows did not change the theme")
                self.assertEqual(self.seen()["error"], "")
                self.assertEqual(self.press("escape"), [True])
                self.assertFalse(self.seen()["held"])
                self.assertEqual(self.press("escape", "enter"), [False, False], "after Back the keys are the page's again")

    def test_the_tennis_theme_shows_the_real_score_and_ok_slows_it(self) -> None:
        self.start("84-blue-court")
        got = self.run_js("""const d=document.querySelector('.jsb-under iframe').contentDocument;
          return {names:[...d.querySelectorAll('.tc-row b')].map(n=>n.textContent),set:d.querySelector('.tc-set').textContent,
            news:d.querySelector('.tc-title').textContent,time:d.querySelector('.tc-hm').textContent};""")
        self.assertEqual(len(got["names"]), 2)
        self.assertNotEqual(got["names"][0], got["names"][1])
        self.assertEqual(got["set"], "First set")
        self.assertEqual(got["news"], "Story one")
        self.assertRegex(got["time"], r"^\d{1,2}:\d\d$")
        self.press("up", "enter")
        self.assertTrue(any("Slow" in k and "motion" not in k for k in self.seen()["keys"]), self.seen()["keys"])

    def test_the_colours_change_and_the_tv_remembers(self) -> None:
        self.start("86-warm-and-cool")
        self.press("up")
        first = self.seen()["keys"][0]
        self.press("right")
        second = self.seen()["keys"][0]
        self.assertNotEqual(first, second)
        self.start("86-warm-and-cool")
        self.press("up")
        self.assertEqual(self.seen()["keys"][0], second)
        self.press("left")                       # leave it as it was found
