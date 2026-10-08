// A check of the island's grass, on the built TV page:
//   node design/village/grass_check.mjs [out.png] [page.html]
// It reads the ground's own map (the picture painted once under the town,
// before light and shade), cuts it into squares of 24 dots, keeps the
// squares that are nine tenths grass, and asks:
//   the lawns show at least three greens: the light and the dark squares
//   differ by at least SPREAD in brightness, with a middle green between;
//   no hard edge: two grass squares side by side never differ by more than EDGE;
//   the grass round a tree is darker than open grass a little further out,
//   by at least TREE for the middle tree (the map keeps the trees it drew).
// It says WRONG for each fault and ends with "all clear" when there is none.
// With a path, it also saves a picture of the front there.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const file = process.argv[3] || `${here}/../screensavers/78-smiski-town.html`;
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
// The ground's map is a canvas the page never shows, so keep every canvas
// the page makes, and read the widest one that is not on the screen.
await page.addInitScript(() => {
  const make = document.createElement.bind(document);
  window.kept = [];
  document.createElement = (tag, ...rest) => {
    const el = make(tag, ...rest);
    if (String(tag).toLowerCase() === 'canvas') window.kept.push(el);
    return el;
  };
});
await page.goto(`file://${file}?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(9000);
if (process.argv[2]) await page.screenshot({path: process.argv[2]});

const S = 24;
// Each square of S dots: its mean brightness, or null when under nine tenths of it is grass.
const squares = await page.evaluate(S => {
  const src = window.kept.filter(c => !c.isConnected && c.getContext('2d')).sort((a, b) => b.width - a.width)[0];
  const W = src.width, H = src.height;
  const d = src.getContext('2d').getImageData(0, 0, W, H).data, out = [];
  for (let y = 0; y + S <= H; y += S) {
    const row = [];
    for (let x = 0; x + S <= W; x += S) {
      let sum = 0, n = 0;
      for (let j = 0; j < S; j++) for (let i = 0; i < S; i++) {
        const k = ((y + j) * W + x + i) * 4, r = d[k], gr = d[k + 1], b = d[k + 2];
        if (gr > r * 1.12 && gr > b * 1.3 && gr > 110) { sum += 0.3 * r + 0.59 * gr + 0.11 * b; n++; }
      }
      row.push(n >= S * S * 0.9 ? sum / n : null);
    }
    out.push(row);
  }
  return out;
}, S);
// For each tree on grass: the middle brightness of the grass in a ring just
// past its shadow, and in a ring of open grass a little further out.
const rings = await page.evaluate(() => {
  const src = window.kept.filter(c => !c.isConnected && c.getContext('2d')).sort((a, b) => b.width - a.width)[0];
  if (!src.trees) return null;
  const W = src.width, H = src.height, {x0, x1, z0, z1} = src.box, k = W / (x1 - x0);
  const d = src.getContext('2d').getImageData(0, 0, W, H).data, out = [];
  const mid = v => { v.sort((p, q) => p - q); return v[v.length >> 1]; };
  for (const [x, z, s] of src.trees) {
    const near = [], far = [], cx = (x - x0) * k, cz = (z - z0) * k, R = 4.4 * k;
    // Open grass is clear of every other tree's darker ring too.
    const others = src.trees.filter(t => t[0] !== x || t[1] !== z).filter(t => Math.hypot(t[0] - x, t[1] - z) < 4.4 + 2.8 * t[2]);
    for (let j = -R; j <= R; j += 3) for (let i = -R; i <= R; i += 3) {
      const r = Math.hypot(i, j) / k, px = Math.round(cx + i), py = Math.round(cz + j);
      if (px < 0 || py < 0 || px >= W || py >= H) continue;
      const wx = x + i / k, wz = z + j / k, clear = () => others.every(t => Math.hypot(t[0] - wx, t[1] - wz) > 2.8 * t[2]);
      const ring = r >= 1.3 * s && r <= 2.2 * s ? near : r >= 3.2 && r <= 4.4 && clear() ? far : null;
      if (!ring) continue;
      const q = (py * W + px) * 4, red = d[q], gr = d[q + 1], b = d[q + 2];
      if (gr > red * 1.12 && gr > b * 1.3 && gr > 110) ring.push(0.3 * red + 0.59 * gr + 0.11 * b);
    }
    if (near.length > 40 && far.length > 40) out.push(mid(far) - mid(near));
  }
  return out;
});
await browser.close();

const SPREAD = 14, EDGE = 7, SHADE = 140;
let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
// Open lawn: a square of grass in the sun (not a shadow under a house or a
// tree, which is darker than SHADE), with lawn on all four sides.
const sunny = (x, y) => squares[y]?.[x] != null && squares[y][x] >= SHADE;
const open = squares.map((row, y) => row.map((v, x) => sunny(x, y) && sunny(x + 1, y) && sunny(x - 1, y) && sunny(x, y + 1) && sunny(x, y - 1) ? v : null));
// What the couch sees: each open square as the mean of the open lawn round
// it, 5 squares across, so a small spot or a flower does not count.
const wide = open.map((row, y) => row.map((v, x) => {
  if (v === null) return null;
  let sum = 0, n = 0;
  for (let j = -2; j <= 2; j++) for (let i = -2; i <= 2; i++) { const u = open[y + j]?.[x + i]; if (u != null) { sum += u; n++; } }
  return n >= 15 ? sum / n : null;
}));
const all = wide.flat().filter(v => v !== null).sort((p, q) => p - q);
const pc = p => all[Math.floor(p * (all.length - 1))];
const f = n => n.toFixed(1);
if (all.length < 100) say(`only ${all.length} squares of grass in the map`);
else {
  const lo = pc(0.1), mid = pc(0.5), hi = pc(0.9);
  console.log(`${all.length} squares of grass: dark ${f(lo)}, middle ${f(mid)}, light ${f(hi)}`);
  if (hi - lo < SPREAD) say(`the light and dark grass differ by ${f(hi - lo)}, under ${SPREAD}: one flat green`);
  else if (mid - lo < SPREAD / 4 || hi - mid < SPREAD / 4) say(`no middle green between ${f(lo)} and ${f(hi)} (middle ${f(mid)})`);
  const steps = [];
  for (let y = 0; y < wide.length; y++) for (let x = 0; x < wide[y].length; x++) {
    const v = wide[y][x];
    if (v === null) continue;
    for (const [nx, ny] of [[x + 1, y], [x, y + 1]]) {
      const n = wide[ny]?.[nx];
      if (n != null) steps.push(Math.abs(n - v));
    }
  }
  // A hard edge is a jump between two open squares side by side. A path's
  // edge or a fence line makes a few on any lawn, so read the step that only
  // one in fifty passes.
  steps.sort((p, q) => p - q);
  const edge = steps[Math.floor(0.98 * (steps.length - 1))];
  console.log(`the step that one in fifty open squares passes: ${f(edge)}`);
  if (edge > EDGE) say(`a hard edge in the grass: one in fifty squares steps by ${f(edge)} from the next, over ${EDGE}`);
}
const TREE = 6;
if (!rings) say('the ground map does not say where the trees are');
else if (rings.length < 50) say(`only ${rings.length} trees stand on grass`);
else {
  const v = [...rings].sort((p, q) => p - q), m = v[v.length >> 1];
  console.log(`${v.length} trees: the grass round the middle one is ${f(m)} darker than open grass nearby`);
  if (m < TREE) say(`the grass round a tree is only ${f(m)} darker than open grass, under ${TREE}`);
}
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
