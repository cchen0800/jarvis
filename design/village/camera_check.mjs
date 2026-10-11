// Does the TV's camera ease, or does it jump? It opens the built TV theme
// with no window and films the camera frame by frame (30 a second, the TV's
// rate) through a drag from the phone, a pinch, a let go, a find, and a fly
// to five places on the phone's map.
//   node design/village/camera_check.mjs              checks the built theme 78
//   node design/village/camera_check.mjs other.html   checks another copy (a scratch copy made to jump)
// The bar (gameloop/BAR.md): no frame's move is more than 3 times the one
// before it. A move counts from where the camera is and what it looks at.
// From still, the move before counts as the circle's own move in a frame,
// so a camera may start as fast as it circles, and must speed up from there.
// A drag and a pinch from the phone are the hand's own (Chris, 2026-10-10:
// "not as snappy as it is in the web browser"): the camera starts and stops
// with the finger, at once. There the bar is evenness: no frame of the drag
// moves more than 3 times the drag's middle frame, so a look never shows as
// a jump.
// A find's flight must start and end slow: its first and last frames move
// less than a tenth of its fastest one. A fly to a place on the map must do
// the same, and take 0.8 to 2 seconds to get there and to come back.
// Prints the numbers, then "camera: all clear" or the faults, and exits 1 on a fault.
import {readFileSync, writeFileSync, rmSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {dirname, resolve, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const page = resolve(process.argv[2] || join(here, '../screensavers/78-smiski-town.html'));
const tmp = join(dirname(page), '.camera-' + process.pid + '.html');

const check = String.raw`<pre id="camera"></pre><script type="module">
const t = window.town, v = t.view, cam = v.camera, dt = 1 / 30, film = [];
const send = d => window.dispatchEvent(new MessageEvent('message', {data: d}));
const where = () => { const p = cam.position.clone(), d = cam.getWorldDirection(p.clone()); return [p, p.clone().addScaledVector(d, 20)]; };
let was = where(), n = 0;
function run(frames, scene, each) {
  for (let i = 0; i < frames; i++) {
    each?.(i);
    t.tick(dt);
    const now = where();
    film.push({scene, move: Math.max(now[0].distanceTo(was[0]), now[1].distanceTo(was[1])), close: v.closeness()});
    was = now;
  }
}
run(60, 'circle');
// A drag from the phone: a look each 3 frames (10 a second), the change since
// the drag began, 2 degrees round and half a degree down each time.
run(66, 'drag', i => { if (i % 3 === 0 && i < 60) send({island: {look: {n: ++n, drag: 7, turn: 2 * (i / 3 + 1), tilt: -0.5 * (i / 3 + 1), zoom: 1}}}); });
run(30, 'held');
// A pinch: two fingers bring it closer, 8% a look.
run(36, 'pinch', i => { if (i % 3 === 0 && i < 30) send({island: {look: {n: ++n, drag: 8, turn: 0, tilt: 0, zoom: 1 + 0.08 * (i / 3 + 1)}}}); });
// Reset on the phone (a look with no drag): the camera glides back out, and
// after 8 seconds it goes back to its own height and circle. A view from a
// drag alone would stay five minutes (game.js VIEW_HOLD).
run(330, 'let go', i => { if (i === 0) send({island: {look: {n: ++n, zoom: 1}}}); });
run(720, 'find', i => { if (i === 0) send({island: {smiskis: [{id: 'p', body: 3, state: 'walk'}], find: {n: 1, who: 'p'}}}); });
run(60, 'circle again');
// A fly to five places on the phone's map, each tapped 3 seconds after the
// one before arrived, so each but the first sets off from a place. The last
// stays its 20 seconds and flies back to the circle.
const PLACES = ['c4', 'j3', 'x2', 'o2', 't2'];
PLACES.forEach((to, k) => run(k < 4 ? 150 : 780, 'fly ' + to, i => { if (i === 0) send({island: {fly: {n: k + 1, to}}}); }));
run(60, 'circle at last');
const sorted = film.slice(0, 60).map(f => f.move).sort((a, b) => a - b), floor = sorted[30];
const faults = [];
let worst = 0, at = '';
const HAND = ['drag', 'pinch'], middle = {};
for (const s of HAND) { const m = film.filter(f => f.scene === s && f.move > floor).map(f => f.move).sort((a, b) => a - b); middle[s] = m[m.length >> 1] || floor; }
film.forEach((f, i) => {
  if (!i) return;
  // The frame after a hand let go slows from the hand's speed, which is no jump.
  const r = HAND.includes(f.scene) ? f.move / middle[f.scene] : f.move / Math.max(film[i - 1].move, floor);
  if (r > worst) { worst = r; at = f.scene + ' frame ' + i; }
  if (r > 3 && faults.length < 8) faults.push(f.scene + ': frame ' + i + ' moves ' + f.move.toFixed(3) + ', ' + r.toFixed(1) + (HAND.includes(f.scene) ? ' times the middle frame of the ' + f.scene : ' times the one before'));
});
// The find's flight in and out: the frames from the circle to close, and back.
const fs = film.filter(f => f.scene === 'find'), a = fs.findIndex(f => f.close === 1), b = fs.findLastIndex(f => f.close === 1);
const legs = [['in', a < 0 ? [] : fs.slice(0, a + 1).filter(f => f.close > 0)], ['out', b < 0 ? [] : fs.slice(b + 1).filter(f => f.close > 0)]];
const flights = {};
for (const [name, leg] of legs) {
  if (leg.length < 5) { faults.push('the find flies ' + name + ' in ' + leg.length + ' frames'); continue; }
  const moves = leg.map(f => f.move), top = Math.max(...moves);
  flights[name] = {seconds: +(leg.length * dt).toFixed(2), first: +(moves[0] / top).toFixed(3), last: +(moves[moves.length - 1] / top).toFixed(3)};
  if (moves[0] > top / 10) faults.push('the find flies ' + name + ' fast from the start (' + flights[name].first + ' of its top speed)');
  if (moves[moves.length - 1] > top / 10) faults.push('the find flies ' + name + ' and stops hard (' + flights[name].last + ' of its top speed)');
}
// Each fly: the frames until it is there, and the last one's way back.
const leg = (name, frames) => {
  if (frames.length < 2) { faults.push('the fly ' + name + ' flies in ' + frames.length + ' frames'); return; }
  const moves = frames.map(f => f.move), top = Math.max(...moves), seconds = frames.length * dt;
  flights[name] = {seconds: +seconds.toFixed(2), first: +(moves[0] / top).toFixed(3), last: +(moves[moves.length - 1] / top).toFixed(3)};
  if (seconds < 0.8 || seconds > 2) faults.push('the fly ' + name + ' takes ' + seconds.toFixed(2) + ' s, not 0.8 to 2');
  if (moves[0] > top / 10) faults.push('the fly ' + name + ' sets off fast (' + flights[name].first + ' of its top speed)');
  if (moves[moves.length - 1] > top / 10) faults.push('the fly ' + name + ' stops hard (' + flights[name].last + ' of its top speed)');
};
for (const to of PLACES) {
  const fs = film.filter(f => f.scene === 'fly ' + to), a = fs.findIndex(f => f.close === 1);
  leg('to ' + to, a < 0 ? [] : fs.slice(0, a + 1));
}
const last = film.filter(f => f.scene === 'fly t2' || f.scene === 'circle at last'), b2 = last.findLastIndex(f => f.close === 1);
leg('back from t2', b2 < 0 ? [] : last.slice(b2 + 1).filter(f => f.close > 0));
document.getElementById('camera').textContent = JSON.stringify({frames: film.length, circle: +floor.toFixed(4), worst: +worst.toFixed(2), at, flights, faults});
</script></body>`;

writeFileSync(tmp, readFileSync(page, 'utf8').replace('</body>', check));
let dom = '';
try {
  dom = execFileSync('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--use-angle=metal',
    '--enable-unsafe-swiftshader', '--window-size=1920,1080', '--dump-dom', 'file://' + tmp + '?quiet&skip=150&px=1'],
  {encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 1 << 26});
} finally { rmSync(tmp, {force: true}); }
const got = dom.match(/<pre id="(?:camera|fr-error|err)">([^<]*)/);
const text = got ? got[1].replace(/&quot;/g, '"').replace(/&amp;/g, '&') : 'the page gave no answer';
console.log(text);
let faults = ['no answer'];
try { faults = JSON.parse(text).faults; } catch { /* the page broke: that is a fault */ }
console.log(faults.length ? 'camera: FAULT' : 'camera: all clear');
process.exit(faults.length ? 1 : 0);
