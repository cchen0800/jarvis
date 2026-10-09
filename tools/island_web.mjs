// The web island's check: real presses on /island/play, the island away from
// the TV, in a browser with no window, against a pretend server it starts and
// stops itself.
//
//   - one Smiski on every screen (F022): the page opens twice, at 390 by 844
//     and at 1280 by 800. The stick on the first walks your Smiski for 2 s,
//     and 1.5 s after it stops the second shows it within 0.5 units of the
//     first's spot. A Do pressed on the second is done on the first.
//   - one town on every screen (T085): both pages draw the Mini's town
//     (GET /island/town, mirror.js), and every Smiski, the cat and the ball
//     stand within 0.1 units alike on both. While the stick is held the page
//     steps only your Smiski (`window.town.drive` is its body, and -1 after
//     it lets go). A page that goes off the network runs its own town within
//     3 s, and draws the Mini's again when it is back. The TV's theme 78
//     (no ?web) never asks for /island/town.
//   - a picture of each page in var/island-web-shots/
//
//   node tools/island_web.mjs --gate [--shots DIR] [--no-at] [--no-town]
//
// --no-at answers POST /island/at with nothing done, as if the route were
// off, and the check must then fail. --no-town answers GET /island/town
// with nothing, and the town lines must then fail. The server is server.Handler in the dev
// profile on a free port, with the island saved in a temporary folder, as in
// tools/island_rpa.mjs. It exits 1 when a check fails, and 2 when this
// machine cannot run it.
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { homedir, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined; };
const SHOTS = opt('--shots') || join(ROOT, 'var/island-web-shots');
const NO_AT = args.includes('--no-at');
const NO_TOWN = args.includes('--no-town');
if (!args.includes('--gate')) {
  console.error('usage: node tools/island_web.mjs --gate [--shots DIR] [--no-at] [--no-town]');
  process.exit(2);
}
mkdirSync(SHOTS, {recursive: true});

let chromium;
try { ({ chromium } = await import('playwright')); }
catch {
  const qa = join(homedir(), '.claude/skills/qa/scripts/x.js');
  try { ({ chromium } = createRequire(qa)('playwright')); }
  catch { console.error('Playwright is missing. Install it, or the qa skill, first.'); process.exit(2); }
}

let failed = 0;
const ok = (good, what, extra = '') => {
  if (!good) failed++;
  console.log(`${good ? 'ok  ' : 'FAIL'}  ${what}${extra ? '  (' + extra + ')' : ''}`);
};
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ------------------------------------------------------------------ server
const freePort = () => new Promise((res, rej) => {
  const s = createServer();
  s.unref();
  s.on('error', rej);
  s.listen(0, '127.0.0.1', () => { const {port} = s.address(); s.close(() => res(port)); });
});

const LAUNCH = `
import os, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
import tests.support  # forces JARVIS_PROFILE=dev
from homectl import config, devmode, island_store
port = int(sys.argv[1])
config.ENV["HOMECTL_PORT"] = str(port)
config.ENV["HOMECTL_TOKEN"] = ""
config.ENV["BURSE_BIN"] = ""
assert devmode.ACTIVE, "the web island check must run in the pretend room"
import server
server.PORT = port
server.ISLAND_STORE = island_store.Store(Path(sys.argv[2]) / "island.dev.json")
server.QuietHTTPServer(("127.0.0.1", port), server.Handler).serve_forever()
`;

const PORT = await freePort();
const DIR = mkdtempSync(join(tmpdir(), 'island-web-'));
const BASE = `http://127.0.0.1:${PORT}`;
const srv = spawn(join(ROOT, '.venv/bin/python'), ['-c', LAUNCH, String(PORT), DIR],
                  {cwd: ROOT, stdio: ['ignore', 'ignore', 'pipe']});
let srvLog = '';
srv.stderr.on('data', d => { srvLog = (srvLog + d).slice(-2000); });
const stop = () => { try { srv.kill(); } catch { /* gone */ } rmSync(DIR, {recursive: true, force: true}); };
process.on('exit', stop);

let up = false;
for (let i = 0; i < 60 && !up; i++) {
  try { up = (await fetch(BASE + '/health')).ok; } catch { await sleep(250); }
}
if (!up) { console.error('The pretend server did not start.\n' + srvLog); process.exit(2); }
console.log(`the pretend server is on ${BASE}${NO_AT ? '  (POST /island/at is off)' : ''}${NO_TOWN ? '  (GET /island/town is off)' : ''}`);

// The owner's Smiski, made the way the phone's first screen makes it.
const HEAD = {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'};
const first = await (await fetch(BASE + '/island/state')).json();
const made = await (await fetch(BASE + '/island/act', {method: 'POST', headers: HEAD,
  body: JSON.stringify({action: 'start', name: 'Pip', house: first.houses[0]})})).json();
if (!made.smiski) { console.error('The pretend island made no Smiski: ' + JSON.stringify(made).slice(0, 200)); process.exit(2); }

// ------------------------------------------------------------------ browser
let browser;
try { browser = await chromium.launch({headless: true}); }
catch (e) { console.error('Playwright has no browser to start: ' + String(e.message).split('\n')[0]); process.exit(2); }

const open = async (width, height, phone) => {
  const ctx = await browser.newContext({viewport: {width, height}, deviceScaleFactor: phone ? 3 : 1,
                                        hasTouch: phone, isMobile: phone});
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push('page: ' + e.message));
  if (NO_AT) await page.route('**/island/at', r => r.fulfill({status: 200, contentType: 'application/json', body: '{"ok": true, "seq": 0}'}));
  if (NO_TOWN) await page.route('**/island/town', r => r.fulfill({status: 200, contentType: 'text/event-stream', body: ''}));
  await page.goto(BASE + '/island/play', {waitUntil: 'load', timeout: 120000});
  return {ctx, page, errors};
};

// Where your Smiski stands on a page: its place in that page's own town.
const mine = page => page.evaluate(async () => {
  const r = await fetch('/island/tv', {cache: 'no-store'});
  const s = (await r.json()).smiskis.find(s => s.id === 'owner');
  const w = s && window.town?.life?.folk?.[s.body];
  return w ? {x: w.x, z: w.z, hidden: Boolean(w.hidden)} : null;
});
const gap = (a, b) => Math.hypot(a.x - b.x, a.z - b.z);

// ------------------------------------------------------------------ one Smiski on every screen
const phone = await open(390, 844, true);
const desk = await open(1280, 800, false);
for (const [tag, p] of [['390 by 844', phone], ['1280 by 800', desk]]) {
  const drawn = await p.page.waitForFunction(() => window.town?.life?.folk?.length > 0, null, {timeout: 60000}).then(() => true, () => false);
  ok(drawn, `${tag} the island is drawn`);
}
// Each page reads the saved island when it opens; wait for both to know Pip.
let before = null, deskBefore = null;
for (let i = 0; i < 40 && !(before && deskBefore); i++) {
  [before, deskBefore] = [await mine(phone.page), await mine(desk.page)];
  if (!(before && deskBefore)) await sleep(250);
}
ok(Boolean(before && deskBefore), 'both pages know your Smiski');

// ------------------------------------------------------------------ the phone on its side (F023)
// The phone turns to 844 by 390 and back. The page does not load again (a
// mark on window survives), the picture covers the window, and the stick, Do
// and Today each lie inside the window and over none of the others.
const layout = p => p.evaluate(() => {
  const r = el => { const b = el && el.getBoundingClientRect(); return b && {l: b.left, t: b.top, r: b.right, b: b.bottom}; };
  const canvases = [...document.querySelectorAll('canvas')].map(r).filter(b => b.r - b.l > 0);
  const big = canvases.sort((a, b) => (b.r - b.l) * (b.b - b.t) - (a.r - a.l) * (a.b - a.t))[0];
  return {w: innerWidth, h: innerHeight, mark: window.__turnMark, W: window.Frame?.W, H: window.Frame?.H, canvas: big,
          hands: {stick: r(document.querySelector('.iw-stick')), Do: r(document.querySelector('.iw-do')), Today: r(document.querySelector('.iw-today'))}};
});
const laidOut = (tag, s, wide) => {
  const c = s.canvas;
  ok(s.mark === 'turned', `${tag} the page did not load again`, s.mark === 'turned' ? '' : 'the mark is gone');
  ok((s.W > s.H) === wide, `${tag} the island takes the window's shape`, `${s.W} by ${s.H}`);
  ok(Boolean(c) && c.l <= 0.5 && c.t <= 0.5 && c.r >= s.w - 0.5 && c.b >= s.h - 0.5, `${tag} the picture fills the window`,
     c ? `${Math.round(c.l)},${Math.round(c.t)} to ${Math.round(c.r)},${Math.round(c.b)} in ${s.w} by ${s.h}` : 'no picture');
  const names = Object.keys(s.hands);
  for (const n of names) {
    const b = s.hands[n];
    ok(Boolean(b) && b.l >= 0 && b.t >= 0 && b.r <= s.w && b.b <= s.h, `${tag} ${n} lies inside the window`,
       b ? `${Math.round(b.l)},${Math.round(b.t)} to ${Math.round(b.r)},${Math.round(b.b)}` : 'not found');
  }
  for (let i = 0; i < names.length; i++) for (let j = i + 1; j < names.length; j++) {
    const a = s.hands[names[i]], b = s.hands[names[j]];
    const over = a && b && a.l < b.r && b.l < a.r && a.t < b.b && b.t < a.b;
    ok(Boolean(a && b) && !over, `${tag} ${names[i]} and ${names[j]} do not overlap`);
  }
};
const turnTo = async (width, height, wide) => {
  await phone.page.setViewportSize({width, height});
  // app.js gives the stage its new shape once the window holds still 150 ms.
  await phone.page.waitForFunction(w => (window.Frame.W > window.Frame.H) === w, wide, {timeout: 10000}).catch(() => {});
  await sleep(400);
  return layout(phone.page);
};
await phone.page.evaluate(() => { window.__turnMark = 'turned'; });
const side = await turnTo(844, 390, true);
laidOut('on its side', side, true);
await phone.page.screenshot({path: join(SHOTS, 'web-844-side.png')});
// The stick still walks your Smiski with the phone on its side.
const sideBefore = await mine(phone.page);
const sbox = await phone.page.locator('.iw-stick').boundingBox();
const scx = sbox.x + sbox.width / 2, scy = sbox.y + sbox.height / 2;
await phone.page.mouse.move(scx, scy);
await phone.page.mouse.down();
await phone.page.mouse.move(scx + sbox.width * 0.3, scy - sbox.height * 0.4, {steps: 4});
await sleep(2000);
await phone.page.mouse.up();
await sleep(300);
const sideAfter = await mine(phone.page);
ok(Boolean(sideBefore && sideAfter) && gap(sideBefore, sideAfter) > 0.5, 'on its side the stick walks your Smiski',
   sideBefore && sideAfter ? `${gap(sideBefore, sideAfter).toFixed(1)} units` : 'not found');
const upright = await turnTo(390, 844, false);
laidOut('upright again', upright, false);
await phone.page.screenshot({path: join(SHOTS, 'web-390-upright-again.png')});
if (args.includes('--turn-only')) {
  await browser.close();
  console.log(failed ? `\n${failed} check(s) failed` : '\nall clear');
  process.exit(failed ? 1 : 0);
}

// ------------------------------------------------------------------ one town on every screen (T085)
// Each page draws the Mini's town once its news comes steadily (mirror.js
// `fresh`). Then every Smiski, the cat and the ball stand alike on both.
const drawsMini = p => p.evaluate(() => Boolean(window.town?.mirror?.fresh(performance.now() / 1000)));
const waitMini = (p, ms) => p.waitForFunction(() => window.town?.mirror?.fresh(performance.now() / 1000), null, {timeout: ms}).then(() => true, () => false);
const [phoneMini, deskMini] = await Promise.all([waitMini(phone.page, 40000), waitMini(desk.page, 40000)]);
const fps = p => p.evaluate(async () => { const f = window.town.frames; await new Promise(r => setTimeout(r, 1000)); return window.town.frames - f; });
const [phoneFps, deskFps] = await Promise.all([fps(phone.page), fps(desk.page)]);
ok(phoneMini && deskMini, 'both pages draw the Mini\'s town', `phone ${phoneMini} at ${phoneFps} frames a second, computer ${deskMini} at ${deskFps}`);
const looks = p => p.evaluate(() => {
  const l = window.town.life;
  return {f: l.folk.map(w => [w.show.x, w.show.z, w.show.hidden]), c: [l.cat.show.x, l.cat.show.z], b: [l.ball.x, l.ball.z]};
});
// The farthest apart one thing stands on the two pages, read at one moment.
// Each page draws a moment behind its own news, so the two can differ by a
// frame; the middle of five readings is the answer.
const apart = async (skip = -1) => {
  const [p, d] = await Promise.all([looks(phone.page), looks(desk.page)]);
  let worst = Math.hypot(p.c[0] - d.c[0], p.c[1] - d.c[1]), what = 'the cat';
  if (Math.hypot(p.b[0] - d.b[0], p.b[1] - d.b[1]) > worst) [worst, what] = [Math.hypot(p.b[0] - d.b[0], p.b[1] - d.b[1]), 'the ball'];
  p.f.forEach((a, i) => {
    if (i === skip) return;
    const b = d.f[i], g = a[2] !== b[2] ? Infinity : Math.hypot(a[0] - b[0], a[1] - b[1]);
    if (g > worst) [worst, what] = [g, `Smiski ${i}`];
  });
  return {worst, what};
};
const readings = [];
for (let i = 0; i < 5; i++) { readings.push(await apart()); await sleep(300); }
readings.sort((a, b) => a.worst - b.worst);
const mid = readings[2];
ok(mid.worst <= 0.1, 'every Smiski, the cat and the ball stand alike on both pages', `${mid.what} ${mid.worst.toFixed(2)} units apart`);

// Hold the stick up and to the right for 2 s, as a thumb would.
const box = await phone.page.locator('.iw-stick').boundingBox();
const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
await phone.page.mouse.move(cx, cy);
await phone.page.mouse.down();
await phone.page.mouse.move(cx + box.width * 0.3, cy - box.height * 0.4, {steps: 4});
await sleep(1000);
const body = await phone.page.evaluate(async () => (await (await fetch('/island/tv', {cache: 'no-store'})).json()).smiskis.find(s => s.id === 'owner')?.body);
const held = await phone.page.evaluate(() => ({drive: window.town.drive, mini: window.town.mirror.fresh(performance.now() / 1000)}));
const rest = await apart(body);
await sleep(1000);
await phone.page.mouse.up();
await sleep(1500);
ok(held.mini && held.drive === body && rest.worst <= 0.1, 'while the stick is held the page walks only your Smiski',
   `drive ${held.drive} for body ${body}, ${held.mini ? 'Mini\'s town' : 'own town'}, ${rest.what} ${rest.worst.toFixed(2)} apart`);
const after = await phone.page.evaluate(() => window.town.drive);
ok(after === -1, 'the page lets go of your Smiski after the stick', `drive ${after}`);
const a = await mine(phone.page), b = await mine(desk.page);
// 2 s of stick is a short walk (1 to 2 units), and both towns walk your
// Smiski the same way on their own, so with no news at all the two pages end
// about 1.5 units apart. The bar's line is 2 units; this asks for 0.5, which
// only the news meets (it puts the Smiski on the spot once the stick stops).
ok(a && before && gap(a, before) > 0.5, 'the stick walks your Smiski on the phone', a && before ? `${gap(a, before).toFixed(1)} units` : 'not found');
ok(a && b && !b.hidden && gap(a, b) <= 0.5, 'the computer shows it where the phone does 1.5 s after the stick stops',
   a && b ? `${gap(a, b).toFixed(2)} units apart` : 'not found');

// A Do on the computer is done on the phone: count what the phone's town does.
await phone.page.evaluate(() => {
  const life = window.town.life, press = life.press;
  window.__pressed = 0;
  life.press = (...v) => { window.__pressed++; return press(...v); };
});
// A phone that draws the Mini's town does not press in its own: there the
// Do shows in the picture, as your Smiski turning, waving or walking off.
const pictured = (p, bodyAt) => p.evaluate(i => {
  const g = window.town.mirror, m = g && g.fresh(performance.now() / 1000) && g.last(i);
  return m ? {x: m.x, z: m.z, turn: m.turn, pose: m.pose} : null;
}, bodyAt);
const changed = (a, b) => a.pose !== b.pose || Math.hypot(a.x - b.x, a.z - b.z) > 0.2 || Math.abs(a.turn - b.turn) > 0.3;
// A Smiski that moves in the picture with no press proves nothing: watch it
// for a second first, and count the Mini's town only if it stood still then.
let was = await pictured(phone.page, body);
for (let i = 0; i < 5 && was; i++) {
  await sleep(200);
  const now = await pictured(phone.page, body);
  if (!now || changed(was, now)) was = null;
}
const atDo = await mine(desk.page);
if (was) was = await pictured(phone.page, body);
// The button's own click, with no wait for it to stand still: a page drawing
// a few frames a second never looks still to Playwright, and a thumb does
// not wait. A press that cannot be made is a failed line, not a crash.
const tapped = await desk.page.evaluate(() => { const b = document.querySelector('.iw-do'); if (b) b.click(); return Boolean(b); })
  .catch(() => false);
let seen = false, how = tapped ? '' : 'Do could not be pressed';
for (let i = 0; i < 20 && tapped && !seen; i++) {
  await sleep(200);
  if (await phone.page.evaluate(() => window.__pressed > 0)) { seen = true; how = 'its own town'; break; }
  const now = was && await pictured(phone.page, body);
  if (now && changed(was, now)) { seen = true; how = 'the Mini\'s town'; }
}
ok(seen, 'a Do on the computer is done on the phone', seen || !tapped ? how : `on the computer it was ${atDo?.hidden ? 'in its house' : 'out'}`);

// The computer goes off the network: its news stops, and it runs its own town.
await desk.ctx.setOffline(true);
const ownAt = Date.now();
const own = await desk.page.waitForFunction(() => !window.town.mirror.fresh(performance.now() / 1000), null, {timeout: 3000, polling: 50}).then(() => true, () => false);
const t0 = await looks(desk.page);
await sleep(1000);
const t1 = await looks(desk.page);
const moved = t0.f.some((a, i) => Math.hypot(a[0] - t1.f[i][0], a[1] - t1.f[i][1]) > 0.05);
ok(own && moved, 'a page whose news stops runs its own town within 3 s', `${own ? ((Date.now() - ownAt - 1000) / 1000).toFixed(1) + ' s' : 'still the Mini\'s'}, ${moved ? 'it moves' : 'it stands still'}`);
await desk.ctx.setOffline(false);
const back = await waitMini(desk.page, 30000);
ok(back, 'it draws the Mini\'s town again when the news comes back');

// The TV's own theme 78 (no ?web) never asks for the Mini's town.
const tv = await browser.newContext({viewport: {width: 960, height: 540}});
const tvPage = await tv.newPage();
const asked = [];
tvPage.on('request', r => { if (r.url().includes('/island/town')) asked.push(r.url()); });
tvPage.on('console', m => { if (m.text().includes('/island/town')) asked.push(m.text()); });
await tvPage.goto(BASE + '/tvos/themes/78-smiski-town.html', {waitUntil: 'load', timeout: 120000});
await tvPage.waitForFunction(() => window.town?.life?.folk?.length > 0, null, {timeout: 60000}).catch(() => {});
await sleep(4000);
const tvGlass = await tvPage.evaluate(() => window.town ? window.town.mirror : 'no town');
ok(asked.length === 0 && tvGlass === null, 'theme 78 on the TV never asks for the Mini\'s town', asked.length ? asked[0] : tvGlass === null ? '' : 'it has a mirror');
await tv.close();

await phone.page.screenshot({path: join(SHOTS, 'web-390-phone.png')});
await desk.page.screenshot({path: join(SHOTS, 'web-1280-computer.png')});
for (const [tag, p] of [['390 by 844', phone], ['1280 by 800', desk]]) {
  ok(p.errors.length === 0, `${tag} no page error`, p.errors.slice(0, 2).join('; '));
}

await browser.close();
console.log(failed ? `\n${failed} check(s) failed` : '\nall clear');
process.exit(failed ? 1 : 0);
