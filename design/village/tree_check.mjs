// Does a tree ever hide your Smiski when the TV's close camera finds it
// (FD003)? It opens the island app page (livingroom/public/games/island.html)
// in a hidden Chrome, walks Pip to `t2` by the lighthouse (where a round tree
// once hid it), asks for a Find, and after the flight looks 25 times: is a
// tree on the line from the camera to Pip (close.js `treeInTheWay`, with the
// page's own trees)?
//   node design/village/tree_check.mjs              checks the built app page
//   node design/village/tree_check.mjs other.js     checks another island.js
//   node design/village/tree_check.mjs - out.png    and a picture at the end
// A fault: the camera close in under 20 looks, the page has no trees, a tree
// in the way in more than 2 looks, or an error on the page. Prints
// "trees: all clear" or the faults, and exits 1 on a fault.
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, resolve, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';
import {plant, treeInTheWay, TREES} from './close.js';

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
// Pip walks to t2, then a Find. After the 2.5 s flight the check reads the
// close pose every fifth of a second, while Pip walks on.
const {trees, looks} = await page.evaluate(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms)), out = [];
  const me = more => window.island.take({island: {smiskis: [{id: 'owner', name: 'Pip', body: 5, house: 7, wear: [], state: 'walk', to: 't2'}], ...more}});
  me({});
  window.town.life.skip(120);
  await wait(300);
  me({find: {n: 1, who: 'owner', line: 'Pip looks at the sea.'}});
  await wait(3000);
  for (let i = 0; i < 25; i++) { out.push(window.town.view.closePose()); await wait(200); }
  return {trees: window.town.land.userData.trees || [], looks: out};
});
plant(trees);
let close = 0, hidden = 0;
for (const pose of looks) {
  if (!pose) continue;
  close++;
  if (treeInTheWay(pose)) hidden++;
}
if (picture) await page.screenshot({path: picture});
await browser.close();
if (!faults.length) {
  if (!TREES.length) faults.push('the page has no trees (town.userData.trees)');
  if (close < 20) faults.push(`the camera was close in only ${close} of 25 looks`);
  if (hidden > 2) faults.push(`a tree stood between the camera and Pip in ${hidden} of ${close} looks`);
}
console.log(`trees: ${TREES.length}, close: ${close} of 25 looks, a tree in the way: ${hidden}`);
if (faults.length) { for (const f of faults) console.log('WRONG ' + f); process.exit(1); }
console.log('trees: all clear');
