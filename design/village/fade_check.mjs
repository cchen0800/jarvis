// Does a house in the way of the TV's close camera fade (F015b)? It opens
// the island app page (livingroom/public/games/island.html) in a hidden
// Chrome, walks Pip to house 7's door, steers it round for 8 s, and looks
// 80 times: which houses stand between the camera and Pip (close.js
// `inTheWay`), and how far each house has faded (town.userData.gone).
//   node design/village/fade_check.mjs              checks the built app page
//   node design/village/fade_check.mjs other.js     checks another island.js
//   node design/village/fade_check.mjs - out.png    and a picture with a house faded
// A fault: the camera close in under 60 looks, a house in the way under 20
// times (the spot proves nothing), a house in the way for 0.3 s not faded,
// or out of the way for 0.3 s still faded, more than 1 time in 10 against
// the times a house is in the way, or an error on the page. Prints "fade: all clear" or the faults, and exits 1 on a fault.
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, resolve, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';
import {high, DOORS} from './plan.js';
import {inTheWay} from './close.js';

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
await page.goto('http://island.test/games/island.html?quiet&cycle=5');
await page.waitForFunction(() => window.town && window.town.frames > 30, null, {timeout: 30000});
// Pip walks to the door of house 7, in a lane between three houses, where
// no calm turn of the camera sees it (F013). Then the stick turns it round
// for 8 seconds, and every tenth of a second the check reads the close pose
// and how far each house has faded.
const looks = await page.evaluate(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms)), out = [];
  const me = more => window.island.take({island: {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 'h7'}], ...more}});
  me({});
  window.town.life.skip(120);
  await wait(500);
  let n = 1;
  for (let i = 0; i < 80; i++) {
    me({steer: {n: n++, who: 'owner', x: +Math.sin(i / 7).toFixed(2), y: +Math.cos(i / 7).toFixed(2)}});
    await wait(100);
    const g = window.town.land.userData.gone;
    out.push({pose: window.town.view.closePose(), gone: g ? Array.from(g) : null, t: performance.now()});
  }
  return out;
});
let close = 0, named = 0, late = 0, stuck = 0, shot = false;
const ways = looks.map(s => s.pose ? inTheWay(s.pose) : []);
looks.forEach((s, j) => {
  if (!s.gone) { if (!faults.length) faults.push('the town has no fade (town.userData.gone)'); return; }
  if (!s.pose) return;
  close++;
  // Named for the last 0.3 s: it must be faded. Clear for the last 0.3 s:
  // it must be back.
  const before = ways.slice(Math.max(0, j - 3), j + 1).filter((w, k) => looks[Math.max(0, j - 3) + k].t >= s.t - 350);
  for (let h = 0; h < s.gone.length - 1; h++) {
    const always = before.every(w => w.includes(h)), never = before.every(w => !w.includes(h));
    if (ways[j].includes(h)) named++;
    if (always && s.gone[h + 1] < 0.7) late++;
    if (never && s.gone[h + 1] > 0.15) stuck++;
  }
});
// A picture while a house is faded and Pip is close.
if (picture) {
  await page.waitForFunction(() => { const g = window.town.land.userData.gone; return g && Array.from(g).some(v => v > 0.8); }, null, {timeout: 5000}).catch(() => {});
  await page.screenshot({path: picture});
}
const work = await page.evaluate(() => window.town.work);
await browser.close();
if (!faults.length) {
  if (close < 60) faults.push(`the camera was close in only ${close} of 80 looks`);
  if (named < 20) faults.push(`a house stood in the way only ${named} times: this spot proves nothing`);
  if (late > 0.1 * named) faults.push(`a house in the way for 0.3 s was not faded ${late} times`);
  if (stuck > 0.1 * named) faults.push(`a house out of the way for 0.3 s stayed faded ${stuck} times`);
}
console.log(`close: ${close} of 80 looks, houses in the way: ${named}, not faded in time: ${late}, still faded once clear: ${stuck}; work a frame: ${work.toFixed(1)} ms`);
if (faults.length) { for (const f of faults) console.log('WRONG ' + f); process.exit(1); }
console.log('fade: all clear');
