// Writes the list of things a Smiski collects (items.js) for the parts of the
// game that are not the town's page:
//   design/village/story/items.json   for the rules (homectl/island.py)
//   web/island-items.js               for the phone's page (the Closet)
//   web/island-items.webp             a picture of each (items.html), with --sheet
//
//   node design/village/items_json.mjs            the two lists
//   node design/village/items_json.mjs --sheet    the lists and the pictures (needs
//                                                 Chrome, Playwright and a build:
//                                                 python3 design/village/build_theme.py)
//   node design/village/items_json.mjs --look OUT.png   a big sheet with names, to look over
import {readFileSync, writeFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';
import {ITEMS, RARITIES, ODDS, SLOTS} from './items.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..');
const TILE = 192, COLS = 12;
const list = ITEMS.map(({id, name, slot, rare}) => ({id, name, slot, rare}));
writeFileSync(join(HERE, 'story', 'items.json'), JSON.stringify({rarities: RARITIES, odds: ODDS, slots: SLOTS, items: list}, null, 1) + '\n');
writeFileSync(join(ROOT, 'web', 'island-items.js'),
  '// Written by design/village/items_json.mjs from design/village/items.js. Do not edit.\n'
  + `window.ISLAND_ITEMS = ${JSON.stringify({rarities: RARITIES, slots: SLOTS, tile: TILE, cols: COLS, items: list})};\n`);
console.log(`${list.length} items: ` + RARITIES.map((r, i) => `${list.filter(it => it.rare === i).length} ${r.toLowerCase()}`).join(', '));

const args = process.argv.slice(2), look = args.indexOf('--look');
if (args.includes('--sheet') || look >= 0) {
  const {chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright');
  const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined, args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
  const page = await browser.newPage();
  const types = {html: 'text/html', js: 'text/javascript'};
  await page.route('http://items.test/**', route => {
    const file = normalize(join(HERE, new URL(route.request().url()).pathname));
    if (!file.startsWith(HERE) || !existsSync(file)) return route.fulfill({status: 404, body: ''});
    route.fulfill({body: readFileSync(file), contentType: types[file.split('.').pop()] || 'application/octet-stream'});
  });
  const shot = async (query, type, quality) => {
    await page.goto('http://items.test/items.html?' + query);
    await page.waitForFunction(() => document.title === 'drawn' || document.getElementById('err').textContent, null, {timeout: 120000});
    const err = await page.evaluate(() => document.getElementById('err').textContent);
    if (err) throw new Error(err);
    const url = await page.evaluate(([t, q]) => document.getElementById('sheet').toDataURL(t, q), [type, quality]);
    return Buffer.from(url.split(',')[1], 'base64');
  };
  if (args.includes('--sheet')) {
    const out = join(ROOT, 'web', 'island-items.webp'), bytes = await shot(`tile=${TILE}&cols=${COLS}`, 'image/webp', 0.9);
    writeFileSync(out, bytes);
    console.log(`web/island-items.webp: ${(bytes.length / 1024).toFixed(0)} KB`);
  }
  if (look >= 0) writeFileSync(args[look + 1], await shot('tile=200&cols=8&names=1', 'image/png'));
  await browser.close();
}
