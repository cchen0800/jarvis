// A check of where the grass drops to the stone walk at each end of the quay,
// from the front, on the built TV page:
//   node design/village/slope_check.mjs [page.html] [show]
// At each end it follows the grass's lower edge across the screen, one column
// at a time, and compares it with the same edge smoothed out. A tooth is a
// column where the edge sits more than 2.5 dots off that smooth line. It says
// WRONG when more than 6 in 100 columns at an end are teeth, and ends with
// "all clear" when there is no fault. With `show` it prints the edge.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {shore, coast, high, COAST} from './plan.js';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const arg = process.argv.slice(2).find(a => a && a !== 'show'), file = arg ? resolve(arg) : `${here}/../screensavers/78-smiski-town.html`;
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${file}?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(9000);

// The grass's edge at each end, every quarter degree, where the quay starts
// to take over from the cliff. From the front, a small angle is on the right.
const DEG = Math.PI / 180;
const ends = {right: [COAST.quay[0] - 1, COAST.quay[1] + 2], left: [COAST.quay[2] - 2, COAST.quay[3] + 1]};
const points = {};
for (const [name, [d0, d1]] of Object.entries(ends)) {
  points[name] = [];
  for (let d = d0; d <= d1; d += 0.25) {
    const [x, z] = shore(d * DEG, coast(d * DEG).grass);
    points[name].push([x, high(x, z), z]);
  }
}
const edges = await page.evaluate(points => {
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
  const where = p => { const v = mul(P, mul(V, [...p, 1])); return [(v[0] / v[3] + 1) * 960, (1 - v[1] / v[3]) * 540]; };
  const green = (x, y) => { const i = (y * 1920 + x) * 4; return d[i + 1] >= d[i] && d[i + 1] > d[i + 2]; };
  const out = {};
  for (const [name, list] of Object.entries(points)) {
    const at = list.map(where), x0 = Math.ceil(Math.min(...at.map(p => p[0]))), x1 = Math.floor(Math.max(...at.map(p => p[0])));
    out[name] = [];
    for (let x = x0; x <= x1; x++) {
      // The edge's place in this column, from the points on each side of it.
      const j = at.findIndex((p, n) => n && (p[0] - x) * (at[n - 1][0] - x) <= 0);
      if (j < 1) continue;
      const [ax, ay] = at[j - 1], [bx, by] = at[j], y = Math.round(ay + (by - ay) * (bx === ax ? 0 : (x - ax) / (bx - ax)));
      // The first green dot going up from 40 dots below it: the grass's lower
      // edge, over the stone or the earth.
      let edge = -1;
      for (let yy = y + 40; yy > y - 30; yy--) if (green(x, yy) && green(x, yy - 1)) { edge = yy; break; }
      out[name].push(edge);
    }
  }
  return out;
}, points);
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
for (const [name, ys] of Object.entries(edges)) {
  const found = ys.filter(y => y >= 0);
  if (found.length < 30) { say(`the ${name} end shows only ${found.length} columns of grass edge`); continue; }
  // The smooth line: the middle value of the 15 columns round each one.
  let teeth = 0;
  for (let i = 0; i < found.length; i++) {
    const near = found.slice(Math.max(0, i - 7), i + 8).sort((a, b) => a - b), mid = near[near.length >> 1];
    if (Math.abs(found[i] - mid) > 2.5) teeth++;
  }
  const share = teeth / found.length;
  if (process.argv.includes('show')) console.log(found.join(' '));
  console.log(`${name} end: ${found.length} columns, ${teeth} teeth (${(share * 100).toFixed(1)}%)`);
  if (share > 0.06) say(`at the ${name} end ${(share * 100).toFixed(1)}% of the grass edge is teeth`);
}
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
