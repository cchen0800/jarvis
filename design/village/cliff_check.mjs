// A check of the cliffs, on the built TV page, seen from a quarter of the way round:
//   node design/village/cliff_check.mjs [page.html]
// The cliff must be soft bands of earth, not thin hard stripes. It reads the
// cliff along the shore at three heights, one dot every 0.05 degrees, and
// measures how much each dot differs from the two beside it ("stripes"). A
// stripe at every slice of the ground's picture makes that large. Then it
// reads the cliff from the top down, and the bands must get darker towards
// the sea in at least two clear steps. Last it takes 20 pictures while the
// view turns, and the stripes must stay low in every one ("no shimmer"). It
// ends with "all clear" when there is no fault.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {shore, coast, high} from './plan.js';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const file = process.argv[2] ? resolve(process.argv[2]) : `${here}/../screensavers/78-smiski-town.html`;
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const errors = [];

// Points on the cliff where it is all cliff (no beach, no quay): for each
// height t (0 at the grass, 1 at the water), a dot every 0.05 degrees.
const DEG = Math.PI / 180;
const at = (deg, t) => { const c = coast(deg * DEG), [x, z] = shore(deg * DEG, c.grass + (c.water - c.grass) * t); return [x, high(x, z), z]; };
const cliffOnly = deg => { const c = coast(deg * DEG); return c.beach === 0 && c.quay === 0; };
const rows = {}, cols = {};
for (const t of [0.3, 0.5, 0.8]) {
  rows[t] = [];
  for (let d = -180; d < 180; d += 0.05) if (cliffOnly(d)) rows[t].push(at(d, t));
}
for (let d = -180; d < 180; d += 2) if (cliffOnly(d - 1) && cliffOnly(d + 1)) {
  cols[d] = [];
  for (let t = 0.02; t < 0.99; t += 0.02) cols[d].push(at(d, t));
}

// Reads the brightness at each point, in runs of points that are on screen
// and face the camera. A point on the far side of the island is left out.
const read = page => page.evaluate(({rows, cols}) => {
  const cam = window.town.view.camera;
  cam.updateMatrixWorld();
  const V = cam.matrixWorldInverse.elements, P = cam.projectionMatrix.elements;
  const mul = (m, [x, y, z, w]) => [0, 1, 2, 3].map(i => m[i] * x + m[4 + i] * y + m[8 + i] * z + m[12 + i] * w);
  const src = [...document.querySelectorAll('canvas')].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  const c = document.createElement('canvas');
  c.width = 1920; c.height = 1080;
  const g = c.getContext('2d');
  g.drawImage(src, 0, 0, 1920, 1080);
  const d = g.getImageData(0, 0, 1920, 1080).data;
  const look = p => {
    const v = mul(P, mul(V, [...p, 1])), x = Math.round((v[0] / v[3] + 1) * 960), y = Math.round((1 - v[1] / v[3]) * 540);
    if (v[3] <= 0 || x < 1 || x > 1918 || y < 1 || y > 1078) return null;
    // Left out if the cliff there faces away from the camera (it faces out from the middle).
    if (p[0] * (cam.position.x - p[0]) + p[2] * (cam.position.z - p[2]) <= 0) return null;
    const i = (y * 1920 + x) * 4;
    return {x, y, b: (d[i] + d[i + 1] + d[i + 2]) / 3, r: d[i], bl: d[i + 2]};
  };
  const out = {rows: {}, cols: {}};
  for (const [t, list] of Object.entries(rows)) out.rows[t] = list.map(look);
  for (const [deg, list] of Object.entries(cols)) out.cols[deg] = list.map(look);
  return out;
}, {rows, cols});

// How striped a row is: over each 13 dots in a row, the gap from the darkest
// to the brightest, and the middle of those gaps. Dots must be earth (red
// well over blue) and a pixel or more apart. The old stripes were soft waves
// of 5 every 11 pixels, so the gap there was 5; a smooth band gives 0 or 1.
const stripes = row => {
  const dots = [];
  for (const p of row) if (p && p.r > p.bl + 40 && (!dots.length || Math.hypot(p.x - dots.at(-1).x, p.y - dots.at(-1).y) >= 1)) dots.push(p);
  const spread = [];
  for (let i = 6; i < dots.length - 6; i++) { const near = dots.slice(i - 6, i + 7).map(p => p.b); spread.push(Math.max(...near) - Math.min(...near)); }
  spread.sort((a, b) => a - b);
  return {n: dots.length, score: spread.length ? spread[spread.length >> 1] : 0};
};

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${file}?turn=90&spin=0&keep&skip`);
await page.waitForTimeout(9000);
if (!await page.evaluate(() => !!window.town?.view?.camera)) { console.log('WRONG the page has no window.town.view.camera'); process.exit(1); }
const still = await read(page);
for (const [t, row] of Object.entries(still.rows)) {
  const {n, score} = stripes(row);
  console.log(`stripes ${(t * 100).toFixed(0)}% down: ${n} dots, ${score.toFixed(1)}`);
  if (n < 200) say(`only ${n} dots of cliff ${(t * 100).toFixed(0)}% down are on screen`);
  if (score > 2) say(`the cliff ${(t * 100).toFixed(0)}% down is striped: ${score.toFixed(1)} (2 or less is smooth)`);
}
// The bands: the mean brightness of each tenth of the cliff, top to bottom,
// over every column that shows whole.
const tenths = Array.from({length: 10}, () => []);
for (const col of Object.values(still.cols)) {
  if (col.some(p => !p) || col.slice(col.length / 4).some(p => p.r <= p.bl + 40)) continue;   // the lip at the top is green
  col.forEach((p, i) => tenths[Math.min(9, Math.floor(i / col.length * 10))].push(p.b));
}
const mean = a => a.reduce((s, v) => s + v, 0) / (a.length || 1);
const level = tenths.map(mean);
console.log(`bands, top to bottom: ${level.map(v => v.toFixed(0)).join(' ')} (${tenths[0].length} columns)`);
if (tenths[0].length < 5) say(`only ${tenths[0].length} whole columns of cliff are on screen`);
// The top band is tenths 2 and 3 (below the lip), the middle 5, the low 8 and 9.
const top = mean([level[2], level[3]]), middle = level[5], low = mean([level[8], level[9]]);
console.log(`top ${top.toFixed(0)}, middle ${middle.toFixed(0)}, low ${low.toFixed(0)}`);
if (!(top - middle >= 4 && middle - low >= 4)) say('the cliff does not get darker towards the sea in two clear steps');

// No shimmer: 20 pictures while the view turns at its own pace.
await page.goto(`file://${file}?turn=90&keep&skip`);
await page.waitForTimeout(9000);
let worst = 0;
for (let f = 0; f < 20; f++) {
  const seen = await read(page);
  for (const row of Object.values(seen.rows)) { const {n, score} = stripes(row); if (n >= 200) worst = Math.max(worst, score); }
  await page.waitForTimeout(100);
}
console.log(`shimmer: the worst of 20 turning pictures is ${worst.toFixed(1)}`);
if (worst > 2) say(`the cliff shimmers as the view turns: ${worst.toFixed(1)} (2 or less is smooth)`);
await browser.close();
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
