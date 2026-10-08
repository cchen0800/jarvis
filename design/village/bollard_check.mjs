// A check of the short posts on the stone walk by the pier, from the front,
// on the built TV page:
//   node design/village/bollard_check.mjs
// A post must not read as a black dot from the couch: no post may be darker
// than the house doors. For each post it finds the darkest dot across it at
// two heights (its body and its round top), and keeps the brighter of the
// two, so a Smiski in front of a post does not count. It compares that with
// the doors that face the camera (the middle of each door).
// It says WRONG for each fault and ends with "all clear" when there is none.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {DOORS, DOOR, QUAY, BOLLARDS, shore, high} from './plan.js';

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

// Each post on the walk (`BOLLARDS` in plan.js): its body and its
// top. Each front door: its middle.
const posts = BOLLARDS.map(deg => shore(deg * Math.PI / 180, 0.985)).map(([x, z]) => [[x, QUAY + 0.12, z], [x, QUAY + 0.32, z]]);
const doors = DOORS.filter(d => d.turn === 0).map(({at: [x, z]}) => [x, high(x, z) + DOOR.h * 0.45, z + 0.02]);
const seen = await page.evaluate(({posts, doors}) => {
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
  const where = p => { const v = mul(P, mul(V, [...p, 1])); return [Math.round((v[0] / v[3] + 1) * 960), Math.round((1 - v[1] / v[3]) * 540), v[3]]; };
  const inside = ([x, y, w]) => w > 0 && x > 6 && x < 1914 && y > 6 && y < 1074;
  return {
    posts: posts.map(two => two.map(where)).filter(two => two.every(inside)).map(two => two.map(([x, y]) => { let m = 255; for (let dx = -2; dx <= 2; dx++) m = Math.min(m, lum(x + dx, y)); return [m, x, y]; }).sort((a, b) => b[0] - a[0])[0]),
    doors: doors.map(where).filter(inside).map(([x, y]) => { const v = []; for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) v.push(lum(x + dx, y + dy)); return v.sort((a, b) => a - b)[4]; }),
  };
}, {posts, doors});
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
const f = n => n.toFixed(0);
const sorted = v => [...v].sort((a, b) => a - b);
const door = sorted(seen.doors)[seen.doors.length >> 1];
console.log(`${seen.posts.length} posts in the picture, darkest dots ${sorted(seen.posts.map(p => p[0])).map(f).join(' ')}`);
console.log(`${seen.doors.length} front doors, the middle one ${f(door)}`);
if (seen.posts.length < 4) say(`only ${seen.posts.length} posts on the walk are in the picture`);
const dark = seen.posts.filter(([p]) => p < door);
if (dark.length) say(`${dark.length} posts on the walk are darker than the doors (${f(door)}), at ${dark.map(([, x, y]) => `${x},${y}`).join(' ')}`);
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
