// A check of the island's sun (ink.js), with one box in a hidden browser:
//   node design/village/sun_check.mjs
// The sun stands still while the camera circles, so:
//   the two walls the camera sees differ in brightness, from the front right
//     and from the back left;
//   the shady wall is on the other side of the picture once the camera has
//     gone half way round;
//   the shady wall is soft, never near black;
//   the top (a roof, the grass) is brighter than the shady wall;
//   a shadow on the ground (FALL) falls on the side of the shady wall.
// It says WRONG for each fault and ends with "all clear" when there is none.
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
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage();
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${here}/sun.html`);
const sun = await page.waitForFunction(() => window.sun, null, {timeout: 20000}).then(h => h.jsonValue()).catch(() => null);
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (!sun) { console.log('WRONG the page drew nothing', errors.join(' | ')); process.exit(1); }
const f = n => n.toFixed(3);
for (const s of sun) {
  console.log(`from ${s.turn} degrees: left wall ${f(s.left)}, right wall ${f(s.right)}, top ${f(s.top)}`);
  if (Math.abs(s.left - s.right) < 0.04) say(`from ${s.turn} degrees the two walls are lit the same (${f(s.left)} and ${f(s.right)})`);
  if (Math.min(s.left, s.right) < 0.6 * Math.max(s.left, s.right)) say(`from ${s.turn} degrees the shady wall is too dark`);
  if (s.top < Math.min(s.left, s.right) + 0.02) say(`from ${s.turn} degrees the top is no brighter than the shady wall`);
}
const shady = s => s.left < s.right ? 'left' : 'right';
for (const s of sun) if ((s.fall < 0 ? 'left' : 'right') !== shady(s)) say(`from ${s.turn} degrees the shadow falls to the ${s.fall < 0 ? 'left' : 'right'}, but the shady wall is on the ${shady(s)}`);
if (shady(sun[0]) === shady(sun[1])) say(`the shady wall is on the ${shady(sun[0])} from the front and from the back: the sun turns with the camera`);
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
