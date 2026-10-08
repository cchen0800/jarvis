// A check that the boats float, on the built TV page, from the front:
//   node design/village/boat_check.mjs [page.html]
// For each boat in the picture it reads the sea at three distances from the
// hull, all the way round: just past the hull (the shadow), a little further
// (the ring), and far out (plain sea). It asks:
//   the shadow: the water just past the hull is darker than plain sea;
//   the ring: somewhere in the ring's band the water is lighter than plain sea;
//   it moves: over six pictures half a second apart, the light in the band
//     moves from one distance to another (a ring that grows).
//     It takes the middle brightness all round at each distance in the band,
//     so the sea's own crests, which pass a few places at a time, do not count.
// A boat counts only where the plain sea round it is sea blue, so a boat
// behind the island or off the picture is left out.
// It says WRONG for each fault and ends with "all clear" when there is none.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {BOATS, HULL, SEA} from './plan.js';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const file = process.argv[2] ? resolve(process.argv[2]) : `${here}/../screensavers/78-smiski-town.html`;
// The bars, in steps of brightness (0 to 255). Before the boats had a shadow
// and rings (2026-10-08) the most any boat gave was 2.9, 11.1 and 6.4.
const DARK = 12, LIGHT = 16, MOVE = 15;
// The three distances, as parts of the hull: the shadow, the ring's band, plain sea.
const SHADOW = [1.12], BAND = [1.45, 1.55, 1.65, 1.75, 1.85, 1.95], PLAIN = [3.2];
const round = (x, z, spin, s, k) => Array.from({length: 24}, (_, i) => {
  const a = i / 24 * Math.PI * 2, lx = Math.cos(a) * HULL[0] * s * k, lz = Math.sin(a) * HULL[1] * s * k;
  return [x + lx * Math.cos(spin) + lz * Math.sin(spin), SEA, z - lx * Math.sin(spin) + lz * Math.cos(spin)];
});
const rings = BOATS.map(([x, z, spin, , s]) => ({
  shadow: SHADOW.map(k => round(x, z, spin, s, k)), band: BAND.map(k => round(x, z, spin, s, k)), plain: PLAIN.map(k => round(x, z, spin, s, k))}));

const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${file}?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(8000);
const look = () => page.evaluate(rings => {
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
  const lum = (x, y) => { const i = (y * 1920 + x) * 4; return 0.3 * d[i] + 0.59 * d[i + 1] + 0.11 * d[i + 2]; };
  const blue = (x, y) => { const i = (y * 1920 + x) * 4; return d[i + 2] > 150 && d[i + 2] > d[i] + 50; };
  const where = p => { const v = mul(P, mul(V, [...p, 1])); return [Math.round((v[0] / v[3] + 1) * 960), Math.round((1 - v[1] / v[3]) * 540), v[3]]; };
  const inside = ([x, y, w]) => w > 0 && x > 2 && x < 1918 && y > 2 && y < 1078;
  // The brightness at each point round a ring, or null for a point off the picture.
  const read = ring => ring.map(where).map(q => inside(q) ? lum(q[0], q[1]) : null);
  const sea = ring => ring.map(where).filter(q => inside(q) && blue(q[0], q[1])).length / ring.length;
  return rings.map(r => ({shadow: r.shadow.map(read), band: r.band.map(read), plain: r.plain.map(read), sea: Math.min(...r.plain.map(sea))}));
}, rings);
// Six pictures half a second apart: a ring that grows passes each distance.
const films = [];
for (let i = 0; i < 6; i++) { films.push(await look()); await page.waitForTimeout(500); }
const one = films[0];
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
const median = v => [...v].sort((a, b) => a - b)[v.length >> 1];
let seen = 0;
BOATS.forEach(([, , , colour], n) => {
  const a = one[n];
  // Only boats wholly in the picture count.
  if ([...a.shadow, ...a.band, ...a.plain].flat().some(v => v === null) || a.sea < 0.7) { console.log(`boat ${colour}: not in open sea in the picture`); return; }
  seen++;
  const plain = median(a.plain.flat());
  const dark = plain - median(a.shadow.flat());
  const light = Math.max(...a.band.map(ring => mean(ring.filter(v => v > plain - 40)) - plain));
  // Each picture's brightness at each distance, less its mean over the band,
  // so the whole band going lighter (the shore's foam coming in) is not a ring.
  const shape = films.map(f => { const m = f[n].band.map(median), all = mean(m); return m.map(v => v - all); });
  const swing = i => { const m = shape.map(p => p[i]); return Math.max(...m) - Math.min(...m); };
  const move = Math.max(...a.band.map((_, i) => swing(i)));
  console.log(`boat ${colour}: darker by ${dark.toFixed(1)}, ring lighter by ${light.toFixed(1)}, moves by ${move.toFixed(1)}`);
  if (dark < DARK) say(`the ${colour} boat has no shadow: ${dark.toFixed(1)}, under ${DARK}`);
  if (light < LIGHT) say(`the ${colour} boat has no light ring: ${light.toFixed(1)}, under ${LIGHT}`);
  if (move < MOVE) say(`the ${colour} boat's ring does not move: ${move.toFixed(1)}, under ${MOVE}`);
});
if (seen < 2) say(`only ${seen} boats in the picture`);
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
