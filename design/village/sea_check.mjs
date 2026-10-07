// A check of the island's sea, from the front, on the built TV page:
//   node design/village/sea_check.mjs [out.png]
// It looks at the bare sea on both sides of the island and under it, and asks:
//   the sea shows small light crests;
//   the sea has no dark blobs;
//   the far sea, near the sky, is darker than the near sea at the bottom;
//   the sea meets the sky in a line a few dots tall, not a blur;
//   the crests move: two pictures one second apart differ.
// It says WRONG for each fault and ends with "all clear" when there is none.
// With a path, it also saves the first picture there.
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
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${here}/../screensavers/78-smiski-town.html?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(9000);
if (process.argv[2]) await page.screenshot({path: process.argv[2]});

// The picture as rows of brightness (0 to 255), read from the page's canvas.
const grab = () => page.evaluate(() => {
  const src = [...document.querySelectorAll('canvas')].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  const c = document.createElement('canvas');
  c.width = 1920; c.height = 1080;
  const g = c.getContext('2d');
  g.drawImage(src, 0, 0, 1920, 1080);
  const d = g.getImageData(0, 0, 1920, 1080).data, out = new Array(1920 * 1080);
  for (let i = 0; i < out.length; i++) out[i] = 0.3 * d[i * 4] + 0.59 * d[i * 4 + 1] + 0.11 * d[i * 4 + 2];
  return out;
});
const a = await grab();
await page.waitForTimeout(1000);
const b = await grab();
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);
const at = (img, x, y) => img[y * 1920 + x];
const mean = v => v.reduce((s, n) => s + n, 0) / v.length;
const median = v => [...v].sort((p, q) => p - q)[v.length >> 1];
const f = n => n.toFixed(1);

// Bare sea: the two sides of the picture, and the bottom band away from the pier.
const SIDES = [[0, 40], [1880, 1920]];
const BOTTOM = {rows: [960, 1075], cols: [[40, 800], [1060, 1880]]};

// Where the sea meets the sky in each side: the row of the largest step in
// brightness, looked for between a fifth and a half of the way down.
let edge = 0;
for (const [x0, x1] of SIDES) {
  const row = y => { const v = []; for (let x = x0; x < x1; x++) v.push(at(a, x, y)); return mean(v); };
  let best = 0, at0 = 0;
  for (let y = 220; y < 540; y++) { const s = Math.abs(row(y + 1) - row(y)); if (s > best) { best = s; at0 = y; } }
  const whole = Math.abs(row(at0 + 8) - row(at0 - 8)), sharp = Math.abs(row(at0 + 2) - row(at0 - 2));
  console.log(`sea meets sky at row ${at0} on the ${x0 ? 'right' : 'left'}: a step of ${f(whole)}, ${f(sharp)} of it in 4 rows`);
  if (whole < 12) say(`on the ${x0 ? 'right' : 'left'} the sea and the sky are the same brightness (a step of ${f(whole)})`);
  else if (sharp < 0.7 * whole) say(`on the ${x0 ? 'right' : 'left'} the sea meets the sky in a blur, not a line`);
  edge = Math.max(edge, at0);
}

// Far and near.
const band = (img, y0, y1, cols) => { const v = []; for (let y = y0; y < y1; y++) for (const [x0, x1] of cols) for (let x = x0; x < x1; x += 2) v.push(at(img, x, y)); return v; };
const far = mean(band(a, edge + 8, edge + 40, SIDES)), near = mean(band(a, ...BOTTOM.rows, BOTTOM.cols));
console.log(`far sea ${f(far)}, near sea ${f(near)}`);
if (far > near - 6) say(`the far sea (${f(far)}) is not darker than the near sea (${f(near)})`);

// Crests and blobs, each dot against the middle of its own row.
let light = 0, dark = 0, all = 0, moved = 0;
for (let y = BOTTOM.rows[0]; y < BOTTOM.rows[1]; y++) {
  const v = []; for (const [x0, x1] of BOTTOM.cols) for (let x = x0; x < x1; x++) v.push(at(a, x, y));
  const m = median(v);
  for (const [x0, x1] of BOTTOM.cols) for (let x = x0; x < x1; x++) {
    const n = at(a, x, y) - m;
    all++; if (n > 22) light++; if (n < -14) dark++;
    moved += Math.abs(at(a, x, y) - at(b, x, y));
  }
}
const pc = n => (100 * n / all).toFixed(2) + '%';
console.log(`near sea: ${pc(light)} light crest, ${pc(dark)} dark, a change of ${(moved / all).toFixed(2)} a dot in one second`);
if (light < all * 0.003) say(`the near sea shows no light crests (${pc(light)})`);
if (light > all * 0.12) say(`the near sea is more crest than sea (${pc(light)})`);
if (dark > all * 0.01) say(`the near sea has dark blobs (${pc(dark)})`);
if (moved / all < 0.4) say('the sea does not move in one second');
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
