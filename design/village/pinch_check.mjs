// Does a pinch keep the camera out of the town (F010)? It opens the island
// app page (livingroom/public/games/island.html) in a hidden Chrome, and from
// the circle and from three turns of a drag it pinches to the most the phone
// sends (zoom 4, web/remote.js), holds, and lets go. Each frame it notes where
// the camera is and how near it clips.
//   node design/village/pinch_check.mjs              checks the built app page
//   node design/village/pinch_check.mjs other.js     checks another island.js
//   node design/village/pinch_check.mjs - out.png    and a picture at the deepest pinch
// A fault: a frame with the camera under the ground or in a house
// (close.js `inside`), or a near clip as far as the ground below the camera,
// which cuts a white hole in the bottom of the picture, or a frame that
// moves more than 3 times the one before (a lift over a roof that jumps).
// Prints the numbers, then "pinch: all clear" or the faults, and exits 1 on a fault.
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, resolve, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';
import {inside} from './close.js';
import {high} from './plan.js';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../../livingroom/public');
const script = resolve(process.argv[2] && process.argv[2] !== '-' ? process.argv[2] : join(root, 'games/island.js'));
const picture = process.argv[3];

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const types = {html: 'text/html', js: 'text/javascript', css: 'text/css', png: 'image/png', jpg: 'image/jpeg', webp: 'image/webp'};
await page.route('http://island.test/**', route => {
  const path = new URL(route.request().url()).pathname;
  const file = path === '/games/island.js' ? script : normalize(join(root, path));
  if (!file.startsWith(root) && file !== script || !existsSync(file)) return route.fulfill({status: 404, body: ''});
  route.fulfill({body: readFileSync(file), contentType: types[file.split('.').pop()] || 'application/octet-stream'});
});
const faults = [];
page.on('pageerror', e => faults.push('page error: ' + e.message));
let film = [];
try {
  await page.goto('http://island.test/games/island.html?quiet&cycle=5');
  await page.waitForFunction(() => window.town && window.town.frames > 30, null, {timeout: 30000});
  // The page's own loop is stopped while it films: each frame is one tick.
  film = await page.evaluate(() => {
    const t = window.town, cam = t.view.camera, dt = 1 / 30, film = [];
    const send = d => window.island.take(d);
    let n = 0;
    const run = (frames, scene, each) => {
      for (let i = 0; i < frames; i++) {
        each?.(i);
        t.tick(dt);
        film.push({scene, at: cam.position.toArray(), near: cam.near, zoom: t.view.at.zoom});
      }
    };
    run(30, 'circle');
    // From the circle, then after a drag of 90, 180 and 270 degrees round.
    for (const turn of [0, 90, 180, 270]) {
      const scene = 'pinch after a turn of ' + turn;
      if (turn) run(66, scene, i => { if (i % 3 === 0 && i < 60) send({island: {look: {n: ++n, drag: 100 + turn, turn: turn * (i / 3 + 1) / 20, tilt: 0, zoom: 1}}}); });
      // Two fingers spread to zoom 4 in 3 seconds, the phone's most, and hold.
      run(150, scene, i => { if (i % 3 === 0 && i < 90) send({island: {look: {n: ++n, drag: 200 + turn, turn: 0, tilt: 0, zoom: +(1 + 3 * Math.min(1, (i / 3 + 1) / 30)).toFixed(2)}}}); });
      // A tilt down as far as a finger goes, still pinched.
      run(90, scene + ' and down', i => { if (i % 3 === 0 && i < 60) send({island: {look: {n: ++n, drag: 300 + turn, turn: 0, tilt: -2 * (i / 3 + 1), zoom: 1}}}); });
      send({island: {let_go: {n: ++n}}});
      run(30, 'let go');
    }
    return film;
  });
  if (picture) {
    // The deepest pinch, tilted down, for a person to look at.
    await page.evaluate(() => {
      const send = d => window.island.take(d);
      send({island: {look: {n: 900, drag: 900, turn: 0, tilt: 0, zoom: 4}}});
      for (let i = 0; i < 150; i++) window.town.tick(1 / 30);
      send({island: {look: {n: 901, drag: 901, turn: 0, tilt: -40, zoom: 1}}});
      for (let i = 0; i < 150; i++) window.town.tick(1 / 30);
    });
    await page.screenshot({path: picture});
  }
} finally {
  await browser.close();
}
let closest = Infinity, worstNear = 0;
for (const [i, f] of film.entries()) {
  const why = inside(f.at);
  if (why && faults.length < 8) faults.push(`${f.scene}: frame ${i} has the camera ${why} at zoom ${f.zoom.toFixed(2)}`);
  const above = f.at[1] - high(f.at[0], f.at[2]);
  closest = Math.min(closest, above);
  worstNear = Math.max(worstNear, f.near / above);
  if (f.near >= above && faults.length < 8) faults.push(`${f.scene}: frame ${i} clips at ${f.near.toFixed(1)}, the ground is ${above.toFixed(1)} below`);
}
// The lift over a roof must glide like any other move (camera_check's bar):
// no frame moves more than 3 times the one before, from the circle's own move.
const moves = film.map((f, i) => i ? Math.hypot(...f.at.map((v, j) => v - film[i - 1].at[j])) : 0);
const floor = moves.slice(1, 30).sort((a, b) => a - b)[14] || 0;
let jump = 0;
for (let i = 2; i < film.length; i++) {
  if (film[i].scene === 'let go' || film[i - 1].scene !== film[i].scene) continue;
  const r = moves[i] / Math.max(moves[i - 1], floor);
  jump = Math.max(jump, r);
  if (r > 3 && faults.length < 8) faults.push(`${film[i].scene}: frame ${i} moves ${moves[i].toFixed(3)}, ${r.toFixed(1)} times the one before`);
}
const deepest = Math.max(...film.map(f => f.zoom));
console.log(`frames ${film.length}, deepest zoom ${deepest.toFixed(2)}, camera at least ${closest.toFixed(1)} above the ground, near clip at most ${(worstNear * 100).toFixed(0)}% of that, worst move ${jump.toFixed(1)} times the one before`);
if (!film.length) faults.push('no frames were filmed');
if (faults.length) { console.log(faults.join('\n')); process.exit(1); }
console.log('pinch: all clear');
