// Do the lamps glow at night (D002b)? It opens the island app page
// (livingroom/public/games/island.html) in a hidden Chrome at noon (minute 5
// of the cycle) and at midnight (minute 15), close over the square, and
// reads the brightest dot at each street lamp's globe.
//   node design/village/night_check.mjs              checks the built app page
//   node design/village/night_check.mjs other.js     checks another island.js
//   node design/village/night_check.mjs - out.png    and pictures (out.png, out-day.png)
// A lamp counts when its globe is clear by day (its brightest dot 200 or
// more). A fault: a globe at night under 85% of its brightness by day, fewer than
// 4 lamps in the picture, or an error on the page. Prints "night: all clear"
// or the faults, and exits 1 on a fault.
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, resolve, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';
import {high, LAMPS} from './plan.js';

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
// Where each lamp's globe is in the picture, and how bright it is there.
async function look(minute, shot) {
  await page.goto(`http://island.test/games/island.html?quiet&cycle=${minute}`);
  await page.waitForFunction(() => window.town && window.town.frames > 30, null, {timeout: 30000});
  await page.evaluate(() => window.town.view.set({turn: 20, tilt: 30, zoom: 2.6}));
  await page.waitForTimeout(2500);
  const lamps = LAMPS.map(([x, z]) => [x, high(x, z) + 1.63, z]);
  const at = await page.evaluate(lamps => {
    const cam = window.town.view.camera;
    cam.updateMatrixWorld();
    const v = cam.matrixWorldInverse.elements, p = cam.projectionMatrix.elements;
    const mul = (m, [x, y, z, w]) => [0, 1, 2, 3].map(r => m[r] * x + m[4 + r] * y + m[8 + r] * z + m[12 + r] * w);
    return lamps.map(l => {
      const c = mul(p, mul(v, [...l, 1]));
      if (c[3] <= 0) return null;
      const sx = (c[0] / c[3] + 1) / 2 * innerWidth, sy = (1 - c[1] / c[3]) / 2 * innerHeight;
      return sx > 5 && sy > 5 && sx < innerWidth - 5 && sy < innerHeight - 5 ? [Math.round(sx), Math.round(sy)] : null;
    });
  }, lamps);
  const png = await page.screenshot(shot ? {path: shot} : {});
  const work = await page.evaluate(() => window.town.work);
  // The brightest dot in a 5 by 5 square round each globe.
  const bright = await page.evaluate(async ({png, at}) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + png;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const g = c.getContext('2d');
    g.drawImage(img, 0, 0);
    const k = img.width / innerWidth;
    return at.map(a => {
      if (!a) return null;
      let best = 0;
      const d = g.getImageData(Math.round(a[0] * k) - 2, Math.round(a[1] * k) - 2, 5, 5).data;
      for (let i = 0; i < d.length; i += 4) best = Math.max(best, (d[i] + d[i + 1] + d[i + 2]) / 3);
      return best;
    });
  }, {png: png.toString('base64'), at});
  return {bright, work};
}
const out = process.argv[3];
const day = await look(5, out && out.replace(/\.png$/, '-day.png'));
const dark = await look(15, out);
await browser.close();
// At night a lamp's globe must stay at least 85% as bright as by day: the
// tint must not darken it (D002b).
let seen = 0;
day.bright.forEach((b, i) => {
  const n = dark.bright[i];
  if (b === null || n === null || b < 200) return;   // under 200 by day: something stands in front of the globe
  seen++;
  if (n < 0.85 * b) faults.push(`lamp ${i} is dim at night: ${n.toFixed(0)} against ${b.toFixed(0)} by day`);
});
if (seen < 4) faults.push(`only ${seen} lamps in the picture`);
console.log(`lamps seen: ${seen}; work a frame: ${day.work.toFixed(1)} ms by day, ${dark.work.toFixed(1)} ms at night`);
if (faults.length) { for (const f of faults) console.log('WRONG ' + f); process.exit(1); }
console.log('night: all clear');
