// How fast does a touch on the phone reach the island on the TV? (T077)
// It runs the whole chain on this laptop, in the pretend room
// (gameloop/serve.sh start): the phone page taps the island's map and drags
// its pad in a hidden Chrome, the real server takes each press through its
// island door onto the stage, and this script stands in for the bedroom's
// TV app (BurseStage): it waits on the stage's long poll (/tv/state) and
// hands each island message to the TV page with window.island.take, the way
// tvos/bridge.js does. The TV page notes when it took each message
// (window.island.took, design/village/app.js). A touch's time is from the
// finger landing on the phone to the TV page taking the message it made.
//   node tools/island_touch.mjs                 30 map taps and 30 drags on the room at ISLAND_PORT
//   node tools/island_touch.mjs --port 18162 --taps 20
//   node tools/island_touch.mjs --script other.js   the TV page runs another island.js (a scratch copy made slow)
// The bar (T077): half the touches under 60 ms, 95% under 120 ms. Prints
// each kind's numbers, then "touch: all clear" or the faults, and exits 1
// on a fault, 2 when the room or Playwright is missing.
import {existsSync, readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join} from 'node:path';

const arg = (name, dflt) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : dflt; };
const PORT = Number(arg('--port', process.env.ISLAND_PORT || 18160));
const COUNT = Number(arg('--taps', 30));
const SCRIPT = arg('--script', null);
const BASE = `http://127.0.0.1:${PORT}`;
const MEDIAN = 60, P95 = 120, LOST = 2000;
const PLACES = ['qs', 'j3', 'x2', 'o2', 't2', 'pc', 'k6', 'wm2'];
const sleep = ms => new Promise(r => setTimeout(r, ms));

try { await fetch(`${BASE}/health`); }
catch { console.error(`No pretend room on ${BASE}. Run gameloop/serve.sh start.`); process.exit(2); }
let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const faults = [];
let feeding = true;
try {
  // The TV: the island app's own page, served by the room.
  const tv = await browser.newPage({viewport: {width: 1920, height: 1080}});
  if (SCRIPT) await tv.route('**/games/island.js', r => r.fulfill({body: readFileSync(SCRIPT), contentType: 'text/javascript'}));
  await tv.goto(`${BASE}/games/island?quiet`);
  await tv.waitForFunction(() => window.town && window.town.frames > 10 && window.island, null, {timeout: 30000});

  // The TV app's part: the long poll, and every new island act into the page.
  let since = (await (await fetch(`${BASE}/tv/state`)).json()).version || 0, lastAct = Infinity;
  const feed = (async () => {
    while (feeding) {
      let st;
      try { st = await (await fetch(`${BASE}/tv/state?since=${since}&wait=2`)).json(); }
      catch { if (feeding) await sleep(50); continue; }
      since = st.version;
      const acts = st.acts || [];
      if (lastAct === Infinity) lastAct = Math.max(0, ...acts.map(a => a.id)) ;
      for (const a of acts) {
        if (a.id <= lastAct) continue;
        lastAct = a.id;
        if (a.do === 'island') await tv.evaluate(m => window.island.take(m), a.msg || {}).catch(() => {});
      }
    }
  })();
  await sleep(300);

  // The phone: the remote at 375 wide, the Island button, then its face.
  const phone = await browser.newPage({viewport: {width: 375, height: 812}, hasTouch: true, isMobile: true});
  await phone.addInitScript(() => {
    window.__down = [];
    addEventListener('pointerdown', () => window.__down.push(performance.timeOrigin + performance.now()), true);
  });
  await phone.goto(`${BASE}/remote`);
  const up = () => phone.evaluate(() => [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join());
  for (let t = Date.now(); Date.now() - t < 10000 && !['off', 'home', 'island'].includes(await up()); ) await sleep(100);
  // The pretend TV starts off. The phone shows Home then (2026-11-03), and
  // the power key turns the TV on.
  if (await phone.evaluate(() => document.body.dataset.face) === 'off') await phone.tap('#power');
  if (await up() !== 'island') {                           // and the island may be up from a run before
    await phone.waitForFunction(() => { const b = document.querySelector('#open-island'); return b && !b.hidden && !b.closest('[hidden]'); },
      null, {timeout: 15000});
    await phone.locator('#open-island').scrollIntoViewIfNeeded();
    await phone.tap('#open-island');
  }
  await phone.waitForFunction(() => {
    const f = document.querySelector('#faces > .face[data-face="island"]');
    return f && !f.hidden;
  }, null, {timeout: 15000});
  await sleep(1500);

  // The first new counter of one slot the TV took after `at`.
  const seen = {look: 0, fly: 0};
  const answer = async (slot, at) => {
    const end = Date.now() + LOST;
    while (Date.now() < end) {
      const got = await tv.evaluate(([slot, at, after]) =>
        window.island.took.find(t => t.at >= at && t.n[slot] > after), [slot, at, seen[slot]]);
      if (got) { seen[slot] = got.n[slot]; return got.at - at; }
      await sleep(5);
    }
    return null;
  };
  const times = {tap: [], drag: []};
  for (let i = 0; i < COUNT; i++) {
    // A tap on a place of the map: the phone sends a fly.
    const node = PLACES[i % PLACES.length];
    const dot = await phone.locator(`#island-map [data-fly="${node}"] .dot`).boundingBox();
    const before = await phone.evaluate(() => window.__down.length);
    await phone.touchscreen.tap(dot.x + dot.width / 2, dot.y + dot.height / 2);
    const at = await phone.evaluate(n => window.__down[n], before);
    const ms = at && await answer('fly', at);
    if (ms == null) faults.push(`a tap on ${node} never reached the TV`); else times.tap.push(ms);
    await sleep(250);

    // A drag on the pad: the finger lands and moves, and the phone sends a look.
    const pad = await phone.locator('#island-pad').boundingBox();
    const x = pad.x + pad.width * 0.2, y = pad.y + pad.height * 0.85;
    const t0 = await phone.evaluate(([x, y]) => {
      const pad = document.querySelector('#island-pad');
      const ev = (type, x) => pad.dispatchEvent(new PointerEvent(type, {pointerId: 21, clientX: x, clientY: y, pointerType: 'touch', bubbles: true}));
      const t = performance.timeOrigin + performance.now();
      ev('pointerdown', x); ev('pointermove', x + 30);
      return t;
    }, [x, y]);
    const dms = await answer('look', t0);
    if (dms == null) faults.push('a drag never reached the TV'); else times.drag.push(dms);
    await phone.evaluate(([x, y]) => document.querySelector('#island-pad').dispatchEvent(
      new PointerEvent('pointerup', {pointerId: 21, clientX: x + 30, clientY: y, pointerType: 'touch', bubbles: true})), [x, y]);
    await sleep(250);
  }

  const q = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; };
  const all = [...times.tap, ...times.drag];
  for (const [name, a] of [['taps', times.tap], ['drags', times.drag], ['all', all]])
    if (a.length) console.log(`${name}: ${a.length}, middle ${q(a, 0.5).toFixed(1)} ms, 95% ${q(a, 0.95).toFixed(1)} ms, worst ${Math.max(...a).toFixed(1)} ms`);
  if (!all.length) faults.push('no touch reached the TV');
  else {
    if (q(all, 0.5) >= MEDIAN) faults.push(`half the touches take ${q(all, 0.5).toFixed(1)} ms (bar: under ${MEDIAN})`);
    if (q(all, 0.95) >= P95) faults.push(`95% of touches take ${q(all, 0.95).toFixed(1)} ms (bar: under ${P95})`);
  }
  feeding = false;
  await feed;
} catch (e) {
  faults.push(`the run stopped: ${e.message.split('\n')[0]}`);
} finally {
  feeding = false;
  await browser.close();
}
if (faults.length) { for (const f of faults) console.log(`FAULT ${f}`); process.exit(1); }
console.log('touch: all clear');
