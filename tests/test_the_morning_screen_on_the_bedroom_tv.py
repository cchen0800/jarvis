"""The weekday wake's morning screen on the bedroom TV page (tvos/os.js).

design/WAKE_AND_SLEEP.md, "How the pieces talk": at 8:35 the server shows
stage kind `morning` with a payload of lines already written. The page lays
it over everything, draws the clock itself, hides any line that is null,
and changes only the words when the server sends fresh numbers. Any other
kind takes it away. The screensaver closes under it and stays away, the
way it does for Night's black frame.

The whole of os.js runs here in node, on a small pretend page, and every
step goes through `window.tvos.stage(s)`, the door bridge.js uses.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

from tests import support  # noqa: F401  (the dev profile)

from homectl import stage

ROOT = Path(__file__).resolve().parents[1]
OS_JS = ROOT / "tvos" / "os.js"
NODE = shutil.which("node")

FULL = {
    "greeting": "Good morning, Chris",
    "date": "Thursday, October 29",
    "ringing": True,
    "sleep": "Slept 7 h 12 m",
    "weather": {"now": 64, "text": "Sunny", "high": 74, "low": 58},
    "music": "Bossa Nova Coffee",
    "meetings": {"label": "Today", "rows": [
        {"time": "8:00", "end": "8:15", "title": "Daily check-in", "video": "teams", "all_day": False, "past": True},
        {"time": None, "end": None, "title": "Quarter-end close", "video": None, "all_day": True, "past": False},
        {"time": "10:00", "end": "10:30", "title": "Weekly team call", "video": "teams", "all_day": False, "past": False},
        {"time": "1:30", "end": "2:30", "title": "Integration review", "video": None, "all_day": False, "past": False}],
        "empty": "No meetings today", "stale": False},
    "money": {"rows": [{"name": "Schwab", "amount": "$41,230"},
                       {"name": "Robinhood", "amount": "$20,118"},
                       {"name": "Wells Fargo", "amount": "$15,364"}],
              "total": "$76,712", "change": "+$412", "pct": "+0.5%", "up": True},
}

# A page just big enough for os.js: the stage, the home screen, Night's
# black frame and the pointer. An animation is recorded and ends at once.
# Timers never fire; promises do. The screensaver is a stand-in that
# counts what it is asked to do.
PAGE = r"""
const steps = JSON.parse(process.argv[1]);
let seq = 0;
const text = s => ({isText: true, _t: String(s), parentNode: null, get textContent() {return this._t;}});
const simple = sel => sel.split(',').map(s => s.trim());
class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null; this.className = '';
    this.id = ''; this.dataset = {}; this.attrs = {}; this.hidden = false; this.anims = []; this.n = ++seq;
    this.style = {setProperty(k, v) {this[k] = v;}};
  }
  get classList() {
    const self = this, list = () => self.className.split(/\s+/).filter(Boolean);
    return {
      contains: c => list().includes(c),
      add: (...c) => {self.className = [...new Set([...list(), ...c])].join(' ');},
      remove: (...c) => {self.className = list().filter(x => !c.includes(x)).join(' ');},
      toggle(c, force) {
        const want = force === undefined ? !list().includes(c) : !!force;
        if (want) this.add(c); else this.remove(c);
        return want;
      }};
  }
  setAttribute(k, v) {
    if (k === 'class') this.className = String(v); else if (k === 'id') this.id = String(v);
    else if (k === 'hidden') this.hidden = true; else this.attrs[k] = String(v);
  }
  getAttribute(k) {return k === 'class' ? this.className : k === 'id' ? this.id : (this.attrs[k] ?? null);}
  adopt(n) {if (n.parentNode) n.parentNode.children = n.parentNode.children.filter(c => c !== n); n.parentNode = this; return n;}
  append(...kids) {for (const k of kids) this.children.push(this.adopt(typeof k === 'string' ? text(k) : k));}
  insertBefore(n, ref) {
    this.adopt(n); const i = ref ? this.children.indexOf(ref) : -1;
    if (i < 0) this.children.push(n); else this.children.splice(i, 0, n);
    return n;
  }
  replaceChildren(...kids) {for (const c of this.children) c.parentNode = null; this.children = []; this.append(...kids);}
  get textContent() {return this.children.map(c => c.textContent).join('');}
  set textContent(v) {this.replaceChildren(...(String(v ?? '') ? [String(v)] : []));}
  matches(sel) {
    return simple(sel).some(s => /^#[\w-]+$/.test(s) ? this.id === s.slice(1)
      : /^\.[\w-]+$/.test(s) ? this.classList.contains(s.slice(1))
      : /^[a-z]+$/.test(s) ? this.tagName === s.toUpperCase() : false);
  }
  all() {return this.children.filter(c => !c.isText).flatMap(c => [c, ...c.all()]);}
  querySelectorAll(sel) {return this.all().filter(n => n.matches(sel));}
  querySelector(sel) {return this.querySelectorAll(sel)[0] || null;}
  closest(sel) {for (let n = this; n && n.matches; n = n.parentNode) if (n.matches(sel)) return n; return null;}
  contains(n) {for (; n; n = n.parentNode) if (n === this) return true; return false;}
  addEventListener() {} focus() {}
  getBoundingClientRect() {return {left: 0, top: 0, width: 1920, height: 1080, right: 1920, bottom: 1080};}
  getClientRects() {return [];}
  animate(frames, opts) {const a = {frames, opts, finished: Promise.resolve(), cancel() {}}; this.anims.push(a); return a;}
}
const make = (tag, props = {}, ...kids) => {const n = new El(tag); Object.assign(n, props); n.append(...kids); return n;};
const home = make('section', {className: 'screen home', dataset: {screen: 'home'}}, make('p', {id: 'tv-hint-remote', hidden: true}));
const blackout = make('div', {id: 'blackout', className: 'blackout', hidden: true}, make('span', {className: 'js-time'}));
const stageEl = make('div', {id: 'stage', className: 'stage'}, home, blackout, make('i', {id: 'tv-pointer', hidden: true}));
const body = make('body', {dataset: {view: 'tv', api: '/tvos/api', room: 'Bedroom', pairing: '', token: ''}}, stageEl);
const html = make('html', {}, body);
globalThis.window = globalThis;
globalThis.document = {body, documentElement: html, hidden: false,
  createElement: t => new El(t), createElementNS: (ns, t) => new El(t),
  querySelector: s => html.querySelector(s), querySelectorAll: s => html.querySelectorAll(s), addEventListener() {}};
globalThis.location = {hostname: '127.0.0.1', hash: '', origin: 'http://127.0.0.1', assign() {}};
globalThis.history = {back() {}};
globalThis.innerWidth = 1920; globalThis.innerHeight = 1080;
globalThis.matchMedia = () => ({matches: false});
globalThis.getComputedStyle = () => ({opacity: '1', transform: 'none'});
globalThis.addEventListener = () => {};
globalThis.setTimeout = () => 0; globalThis.setInterval = () => 0;
globalThis.clearTimeout = () => {}; globalThis.clearInterval = () => {};
const answers = {'/tvos/api/status': {connected: true, features: ['standby']}, '/tvos/api/standby': {},
                 '/tvos/api/standby/state': {}};
globalThis.fetch = async url => {
  if (!(url in answers)) throw new Error('offline');
  return {ok: true, status: 200, json: async () => answers[url]};
};
const saver = {shows: 0, hides: 0, paused: null,
  show() {this.shows++;}, hide() {this.hides++;}, rest() {}, update() {}, pause(on) {this.paused = on;},
  where: () => ({scene: 'smiski'}), key: () => false};
globalThis.JarvisStandby = {mount: () => saver};
require(%(file)s);

const flush = async () => {for (let i = 0; i < 20; i++) await new Promise(r => setImmediate(r));};
const root = () => stageEl.children.filter(n => n.id === 'morning');
const visible = n => !n.isText && !n.hidden && (!n.parentNode || n.parentNode === html || visible(n.parentNode));
// What the screen says now, line by line, read the way a person would.
function read() {
  const m = root()[0];
  const at = cls => m.querySelector('.' + cls);
  const line = n => n && visible(n) ? n.textContent : null;
  const lines = m.querySelectorAll('.mo-line');
  return {
    count: root().length, node: m.n, hidden: m.hidden, leaving: m.classList.contains('is-leaving'),
    ringing: m.classList.contains('ringing'), entrances: m.anims.length,
    last: m.anims.length ? {duration: m.anims.at(-1).opts.duration, from: m.anims.at(-1).frames[0].opacity} : null,
    timeNode: at('mo-time').n, firstRow: at('mo-meets').querySelector('li')?.n ?? null,
    greet: line(at('mo-greet')), time: line(at('mo-time')), date: line(at('mo-date')),
    sleep: line(lines[0]), weather: line(lines[1]), music: line(lines[2]),
    head: line(at('mo-head')),
    meetings: visible(at('mo-meets')) ? at('mo-meets').querySelectorAll('li').map(li =>
      [li.querySelector('.at').textContent, li.querySelector('.what').textContent, li.classList.contains('past')]) : null,
    money: visible(at('mo-money')) ? at('mo-accounts').querySelectorAll('li').map(li => li.textContent) : null,
    total: line(at('mo-total')), way: at('mo-total').querySelector('span')?.className ?? null,
    // Every word on the screen, and every line that shows with nothing in it.
    words: m.all().filter(n => visible(n) && !n.children.some(c => !c.isText)).map(n => n.textContent).filter(t => t.trim()),
    gaps: m.all().filter(n => visible(n) && ['P', 'LI'].includes(n.tagName) && !n.textContent.trim()).length,
    blackout: !blackout.hidden, saver: {shows: saver.shows, hides: saver.hides, paused: saver.paused},
  };
}
(async () => {
  await flush();
  const out = [];
  for (const step of steps) {
    if (step.standby) {window.tvos.standby(); await flush(); out.push({saver: {...saver}, theme: window.tvos.theme(1)}); continue;}
    window.tvos.stage(step.state);
    await flush();
    out.push(read());
  }
  console.log(JSON.stringify(out));
})().catch(e => {console.error(e.stack); process.exit(1);});
"""


def morning(payload) -> dict:
    return {"state": {"kind": "morning", "payload": payload}}


@unittest.skipUnless(NODE, "node is not installed")
class TheMorningScreen(unittest.TestCase):
    def run_page(self, steps: list) -> list:
        code = PAGE % {"file": json.dumps(str(OS_JS))}
        got = subprocess.run([NODE, "-e", code, json.dumps(steps)], capture_output=True, text=True, timeout=60)
        self.assertEqual(got.returncode, 0, got.stderr)
        return json.loads(got.stdout)

    def test_it_comes_up_slowly_over_everything_with_every_line(self) -> None:
        [up] = self.run_page([morning(FULL)])
        self.assertEqual(up["count"], 1)
        self.assertFalse(up["hidden"])
        self.assertEqual(up["entrances"], 1)
        self.assertEqual(up["last"], {"duration": 2000, "from": 0}, "a slow fade in, like a sunrise")
        self.assertEqual(up["greet"], "Good morning, Chris")
        # The page draws the clock: hours and minutes, no AM or PM.
        self.assertRegex(up["time"], r"^(1[0-2]|[1-9]):[0-5]\d$")
        self.assertEqual(up["date"], "Thursday, October 29")
        self.assertEqual(up["sleep"], "Slept 7 h 12 m")
        self.assertEqual(up["weather"], "64° now, sunny, high 74°")
        self.assertEqual(up["music"], "Bossa Nova Coffee")
        self.assertTrue(up["ringing"], "the note may move while the alarm rings")
        self.assertEqual(up["head"], "Today, 4 meetings")
        self.assertEqual(up["meetings"], [["8:00", "Daily check-in", True], ["All day", "Quarter-end close", False],
                                          ["10:00", "Weekly team call", False], ["1:30", "Integration review", False]])
        self.assertEqual(up["money"], ["Schwab$41,230", "Robinhood$20,118", "Wells Fargo$15,364"])
        self.assertEqual(up["total"], "Total $76,712, +$412 (+0.5%)")
        self.assertEqual(up["way"], "up")
        self.assertEqual(up["gaps"], 0)

    def test_the_screensaver_closes_under_it_and_stays_away(self) -> None:
        saver_up, up, asked, gone, asked_after = self.run_page(
            [{"standby": True}, morning(FULL), {"standby": True}, {"state": {"kind": "idle"}}, {"standby": True}])
        self.assertEqual(saver_up["saver"]["shows"], 1, "the screensaver was up first")
        self.assertEqual(up["saver"]["hides"], 1, "the morning closed it")
        self.assertTrue(up["saver"]["paused"], "a theme under the home screen stops drawing")
        self.assertEqual(asked["saver"]["shows"], 1, "the phone cannot bring it back over the morning")
        self.assertIsNone(asked["theme"])
        self.assertFalse(gone["saver"]["paused"])
        self.assertEqual(asked_after["saver"]["shows"], 2, "once the morning is gone it works again")

    def test_new_numbers_change_the_words_and_nothing_else(self) -> None:
        fresh = json.loads(json.dumps(FULL))
        fresh["ringing"] = False
        fresh["weather"]["now"] = 66
        fresh["meetings"]["rows"][2]["past"] = True
        fresh["money"].update(total="$75,888", change="−$412", pct="−0.5%", up=False)
        first, again = self.run_page([morning(FULL), morning(fresh)])
        self.assertEqual(again["count"], 1)
        self.assertEqual(again["node"], first["node"], "the same screen, not a new one")
        self.assertEqual(again["timeNode"], first["timeNode"])
        self.assertEqual(again["entrances"], 1, "no second entrance")
        self.assertEqual(again["weather"], "66° now, sunny, high 74°")
        self.assertFalse(again["ringing"])
        self.assertTrue(again["meetings"][2][2], "a meeting that ended goes dim")
        self.assertEqual(again["total"], "Total $75,888, −$412 (−0.5%)")
        self.assertEqual(again["way"], "down")
        self.assertNotEqual(again["firstRow"], first["firstRow"], "changed meetings are drawn again")
        # Meetings that did not change keep their rows as they were.
        same = json.loads(json.dumps(fresh))
        same["sleep"] = "Slept 7 h 15 m"
        _, second, third = self.run_page([morning(FULL), morning(fresh), morning(same)])
        self.assertEqual(third["firstRow"], second["firstRow"])
        self.assertEqual(third["sleep"], "Slept 7 h 15 m")

    def test_a_null_line_is_gone_never_null_or_a_gap(self) -> None:
        bare = {"greeting": None, "date": None, "ringing": None, "sleep": None, "weather": None,
                "music": None, "meetings": {"label": "Today", "rows": [], "empty": "No meetings today",
                                            "stale": False}, "money": None}
        nothing = {k: None for k in bare}
        partial = dict(FULL, weather={"now": None, "text": "Partly cloudy", "high": 71.6, "low": None},
                       money={"rows": [{"name": "Schwab", "amount": None}, {"name": "Robinhood", "amount": "$20,118"}],
                              "total": "$20,118", "change": None, "pct": None, "up": None})
        quiet, empty, part, none_at_all = self.run_page([morning(bare), morning({}), morning(partial), morning(nothing)])
        for got in (quiet, empty, part, none_at_all):
            self.assertEqual(got["gaps"], 0)
            self.assertFalse([w for w in got["words"] if "null" in w or "undefined" in w], got["words"])
            self.assertRegex(got["time"], r"^\d{1,2}:\d\d$", "the clock is always there")
        for key in ("greet", "date", "sleep", "weather", "music", "total"):
            self.assertIsNone(quiet[key], key)
        self.assertEqual(quiet["head"], "No meetings today")
        self.assertIsNone(quiet["meetings"])
        self.assertIsNone(quiet["money"], "no money on a weekend")
        self.assertIsNone(empty["head"], "no meetings block without meetings")
        self.assertEqual(empty["words"], [empty["time"]])
        self.assertEqual(none_at_all["words"], [none_at_all["time"]])
        self.assertEqual(part["weather"], "Partly cloudy, high 72°")
        self.assertEqual(part["money"], ["Robinhood$20,118"], "an account with no amount is left out")
        self.assertEqual(part["total"], "Total $20,118")

    def test_more_meetings_than_fit(self) -> None:
        many = json.loads(json.dumps(FULL))
        many["meetings"]["rows"] = [{"time": f"{h}:00", "title": f"Meeting {h}", "all_day": False, "past": i < 2}
                                    for i, h in enumerate((7, 8, 9, 10, 11, 12, 1, 2, 3, 4))]
        [got] = self.run_page([morning(many)])
        self.assertEqual(got["head"], "Today, 10 meetings")
        self.assertEqual([m[1] for m in got["meetings"]],
                         ["Meeting 9", "Meeting 10", "Meeting 11", "Meeting 12", "Meeting 1", "Meeting 2", "and 2 more"])

    def test_another_kind_takes_it_away(self) -> None:
        up, idle, again, black, panel = self.run_page(
            [morning(FULL), {"state": {"kind": "idle"}}, morning(FULL), {"state": {"kind": "black"}},
             {"state": {"kind": "panel", "payload": {"src": "https://example.com"}}}])
        self.assertFalse(up["hidden"])
        self.assertTrue(idle["hidden"])
        self.assertFalse(idle["leaving"])
        self.assertEqual(idle["last"]["duration"], 500, "it leaves in half a second")
        self.assertFalse(again["hidden"])
        self.assertEqual(again["entrances"], 3, "back again is a new sunrise")
        self.assertTrue(black["hidden"])
        self.assertTrue(black["blackout"], "Night's black frame takes over")
        self.assertTrue(panel["hidden"])
        self.assertEqual(panel["count"], 1)


class TheNoteStops(unittest.TestCase):
    def test_the_ringing_note_bobs_a_while_and_never_forever(self) -> None:
        css = (ROOT / "tvos" / "os.css").read_text()
        rule = css[css.index(".morning.ringing .mo-note{"):]
        rule = rule[:rule.index("}")]
        self.assertIn("animation:mo-note", rule)
        self.assertNotIn("infinite", rule)


class TheTvSaysWhatItDrew(unittest.TestCase):
    def test_the_bridge_acks_the_morning_screen(self) -> None:
        bridge = (ROOT / "tvos" / "bridge.js").read_text()
        self.assertIn("s.kind==='morning'?'morning'", bridge)

    def test_the_server_keeps_that_word(self) -> None:
        saved = dict(stage._ACK)
        try:
            stage.ack({"version": 7, "kind": "morning", "screen": "morning", "source": "tvos"})
            self.assertEqual(stage.last_ack()["screen"], "morning")
            self.assertEqual(stage.last_ack()["kind"], "morning")
        finally:
            stage._ACK.clear()
            stage._ACK.update(saved)


if __name__ == "__main__":
    unittest.main()
