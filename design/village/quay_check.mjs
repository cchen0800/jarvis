// A check of the two ends of the stone quay, from the front, on the built TV page:
//   node design/village/quay_check.mjs
// Where the quay ends, the ground must be either pale stone or orange earth,
// never a see-through mix of the two, and no pale sand may show between the
// grass and the cliff. It looks at the ground from the edge of the grass down
// to the water, across each end of the quay (and a little past it on both
// sides), and sorts each dot: grass, stone (grey), earth (orange), or "mixed"
// (in between: earth seen through stone, or sand). It says WRONG when more
// than 4 dots in 100 at an end are mixed, and ends with "all clear" when there
// is no fault.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {shore, coast, high, COAST} from './plan.js';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${here}/../screensavers/78-smiski-town.html?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(9000);

// The ground at each end: every half degree from 6 degrees outside the end to
// 6 degrees inside it, from just inside the grass's edge out to the water.
const DEG = Math.PI / 180;
const ends = {right: [COAST.quay[0] - 6, COAST.quay[1] + 6], left: [COAST.quay[2] - 6, COAST.quay[3] + 6]};   // from the front, a small angle is on the right
const points = {};
for (const [name, [d0, d1]] of Object.entries(ends)) {
  points[name] = [];
  for (let d = d0; d <= d1; d += 0.5) {
    const c = coast(d * DEG);
    for (let t = 0; t <= 1; t += 0.05) {
      const [x, z] = shore(d * DEG, c.grass + 0.01 + (c.water - c.grass - 0.03) * t);
      points[name].push([x, high(x, z), z]);
    }
  }
}
const seen = await page.evaluate(points => {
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
  const where = p => { const v = mul(P, mul(V, [...p, 1])); return [Math.round((v[0] / v[3] + 1) * 960), Math.round((1 - v[1] / v[3]) * 540), v[3]]; };
  const out = {};
  for (const [name, list] of Object.entries(points)) {
    out[name] = list.map(where).filter(([x, y, w]) => w > 0 && x > 0 && x < 1920 && y > 0 && y < 1080)
      .map(([x, y]) => { const i = (y * 1920 + x) * 4; return [d[i], d[i + 1], d[i + 2], x, y]; });
  }
  return out;
}, points);
await browser.close();

// Grass is green. Stone is grey: little colour. Earth is orange: a lot of
// colour, red well over blue. Between the two is earth seen through stone,
// or sand, and both are the fault.
const kind = ([r, g, b]) => {
  const hi = Math.max(r, g, b), lo = Math.min(r, g, b), s = hi ? (hi - lo) / hi : 0;
  if (g >= r && g > b) return 'grass';
  if (b > r) return 'water';
  if (s < 0.21) return 'stone';
  if (s > 0.36) return 'earth';
  return 'mixed';
};
let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
for (const [name, dots] of Object.entries(seen)) {
  const n = {grass: 0, water: 0, stone: 0, earth: 0, mixed: 0};
  for (const dot of dots) n[kind(dot)]++;
  if (process.argv[2] === 'show') for (const dot of dots) if (kind(dot) === 'mixed') console.log('  mixed', dot.join(' '));
  const ground = n.stone + n.earth + n.mixed, share = ground ? n.mixed / ground : 1;
  console.log(`${name} end: ${dots.length} dots, stone ${n.stone}, earth ${n.earth}, mixed ${n.mixed} (${(share * 100).toFixed(1)}%), grass ${n.grass}, water ${n.water}`);
  if (ground < 100) say(`the ${name} end shows only ${ground} dots of ground`);
  if (n.stone < 20 || n.earth < 20) say(`the ${name} end does not show both stone and earth`);
  if (share > 0.04) say(`at the ${name} end ${(share * 100).toFixed(1)}% of the ground is a mix of stone and earth, or sand`);
}
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
