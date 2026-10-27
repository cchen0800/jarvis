#!/usr/bin/env node
// Do the super themes' lamps flash when the screen does?
//
// A super theme (Bounce, Laser spin, Orbit) draws its picture from the
// living room PC's clock, and the lamp bulbs flash on the same clock
// (homectl/themebeats.py). The two are written apart: the motion in a shader
// (tools/glow_themes.json), the flashes in Python. This check holds them to
// each other. For every moment a bulb is brightest it freezes the theme at
// that moment (?at=) in a hidden Chrome and looks at the screen where that
// bulb's thing should be:
//
//   Bounce      the ball at the side and height of the bulb, in its colour
//               a moment after the hit (it changes colour as it hits)
//   Laser spin  the beam on its way from the middle to the bulb's place
//   Orbit       the moon furthest out on the bulb's side, at its height
//
// and at a moment when the thing is somewhere else, where it must be dark.
// Clouds has no flash: its bulbs wear the cloud passing their lamp
// (data/clouds.json). For each cloud it looks at the middle of the screen
// as the cloud's middle passes there, near the cloud's top, and wants the
// cloud's colour there. Skyspace has no flash either: the room wears a new
// colour every 100 s (data/skyspace.json), and as each pair begins the
// middle of the screen must be that pair's sky. Soft knots has no flash: a
// new pair of colours begins every 100 s (data/knots.json), and as each
// begins the screen's left edge must wear the left lamp's side of it and
// the right edge the right lamp's. It reads the gradient's canvas, under
// the knots.
//
//   node tools/super_theme_check.mjs
//
// No room is touched: the page runs in a hidden Chrome on this machine.
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, extname, join, normalize, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const python = existsSync(join(ROOT, '.venv/bin/python')) ? join(ROOT, '.venv/bin/python') : 'python3';
const flashes = JSON.parse(execFileSync(python, ['-m', 'homectl.themebeats'], {cwd: ROOT, encoding: 'utf8'}));
const A = 16 / 9, Y = {top: 1 / 6, middle: .5, bottom: 5 / 6};

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css'};
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    if (path === '/blank.html') { res.writeHead(200, {'Content-Type': TYPES['.html']}); return res.end('<!doctype html><body style="margin:0">'); }
    const file = normalize(join(ROOT, path.slice(1)));
    if (!file.startsWith(ROOT)) throw new Error('outside');
    const body = await readFile(file);
    res.writeHead(200, {'Content-Type': TYPES[extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store'});
    res.end(body);
  } catch { res.writeHead(404); res.end('not found'); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = 'http://127.0.0.1:' + server.address().port;

let pw;
try { pw = await import('playwright'); }
catch { pw = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright'); }
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await pw.chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
await page.goto(base + '/blank.html');

// The picture at a moment: the mean colour of a small square around each
// place, places in screen heights across and down from the top left.
async function look(id, at, places) {
  return page.evaluate(async ({id, at, places}) => {
    document.body.replaceChildren();
    const f = document.createElement('iframe');
    f.style.cssText = 'width:1920px;height:1080px;border:0';
    f.src = `/design/screensavers/${id}.html?at=${at}&still=0.001&quiet`;
    document.body.append(f);
    await new Promise(r => f.onload = r);
    const doc = f.contentDocument;
    for (let i = 0; i < 100 && doc.documentElement.dataset.still !== 'done'; i++) await new Promise(r => setTimeout(r, 50));
    const canvas = doc.querySelector('canvas');
    if (!canvas) return {error: 'no canvas'};
    const W = canvas.width, H = canvas.height;
    const c2 = document.createElement('canvas'); c2.width = W; c2.height = H;
    const x2 = c2.getContext('2d'); x2.drawImage(canvas, 0, 0);
    const B = Math.round(H * .025);
    return places.map(([x, y]) => {
      const px = x2.getImageData(Math.round(x / (W / H) * W - B / 2), Math.round(y * H - B / 2), B, B).data;
      // The mean colour, and the brightest pixel: a laser beam is thinner than the square.
      const s = [0, 0, 0];
      let top = 0;
      for (let k = 0; k < px.length; k += 4) { s[0] += px[k]; s[1] += px[k + 1]; s[2] += px[k + 2]; top = Math.max(top, px[k], px[k + 1], px[k + 2]); }
      return {mean: s.map(v => v / (px.length / 4)), top};
    });
  }, {id, at, places});
}

// How far apart two colours' hues are, in degrees.
function hue([r, g, b]) {
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  if (d < 1e-6) return 0;
  const h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
}
const apart = (a, b) => { const d = Math.abs(hue(a) - hue(b)) % 360; return Math.min(d, 360 - d); };
const rgb = hex => [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16));

// Where the thing that lights a bulb is, at its moment and a moment after.
const R = .085, ORBIT = {top: [.8, .24], middle: [.86, .5], bottom: [.78, .76]};
function where(id, f) {
  const right = f.side === 'right';
  if (id === '64-bounce') {
    const x = right ? A - R : R, y = f.y, dx = right ? -.12 : .12;   // 0.3 s on, the ball is .12 further in
    return {at: f.t + .3, spot: [x + dx, y], dark: [right ? A - .05 : .05, y], darkAt: f.t + 2};
  }
  if (id === '65-laser-spin') {
    // The beam turns 36 degrees a second, and a frozen page draws a few
    // frames' time after the moment asked for: look along a short arc.
    const ex = right ? A : 0, ey = Y[f.height], a = Math.atan2(ey - .5, ex - A / 2), far = .8 * Math.hypot(ex - A / 2, ey - .5);
    const arc = [-.03, -.015, 0, .015, .03, .045, .06].map(d => [A / 2 + far * Math.cos(a + d), .5 + far * Math.sin(a + d)]);
    return {at: f.t, spot: arc, dark: arc, darkAt: f.t + 1.25};
  }
  const [far, y] = ORBIT[f.height];
  const spot = [A / 2 + (right ? far : -far), y];
  return {at: f.t, spot, dark: spot, darkAt: f.t + f.period / 4};
}

let failed = 0;
for (const [id, list] of Object.entries(flashes)) {
  const bad = [];
  if (id === '69-clouds' || id === '07-skyspace' || id === '99-soft-knots') {
    const what = id === '69-clouds' ? 'cloud' : id === '07-skyspace' ? 'sky' : 'edge';
    for (const f of list) {
      const [got] = await look(id, f.t, [[f.x, f.y]]);
      const off = got.error ? 999 : apart(got.mean, rgb(f.colour));
      if (off > 30) bad.push(`${f.side || f.height} ${what} at ${f.t.toFixed(2)}: ${got.error || got.mean.map(Math.round) + ' (hue off ' + Math.round(off) + '°, wanted ' + f.colour + ')'}`);
    }
    if (bad.length) failed++;
    console.log((bad.length ? 'FAIL' : 'ok  ') + ' ' + id.padEnd(15) + `${list.length - bad.length} of ${list.length} ${what === 'sky' ? 'skies' : what + 's'} on the screen in their colour`);
    for (const line of bad) console.log('       ' + line);
    continue;
  }
  for (const f of list) {
    const w = where(id, f);
    // Several places for one moment (an arc): the brightest is the thing.
    const best = got => got.error ? got : got.reduce((a, b) => (b.top > a.top ? b : a));
    const many = p => Array.isArray(p[0]) ? p : [p];
    const lit = best(await look(id, w.at, many(w.spot)));
    const dim = best(await look(id, w.darkAt, many(w.dark)));
    if (!lit || lit.error) { bad.push(`${f.side} ${f.height} at ${f.t.toFixed(2)}: ${lit?.error || 'nothing'}`); continue; }
    const want = rgb(f.colour), off = apart(lit.mean, want);
    const ok = lit.top >= 150 && off <= 30 && dim.top < lit.top * .55;
    if (!ok) bad.push(`${f.side} ${f.height} at ${f.t.toFixed(2)}: lit ${lit.mean.map(Math.round)} up to ${lit.top} (hue off ${Math.round(off)}°), later up to ${dim.top}`);
  }
  if (bad.length) failed++;
  console.log((bad.length ? 'FAIL' : 'ok  ') + ' ' + id.padEnd(15) + `${list.length - bad.length} of ${list.length} flashes on the screen`);
  for (const line of bad) console.log('       ' + line);
}
await browser.close();
server.close();
process.exit(failed ? 1 : 0);
