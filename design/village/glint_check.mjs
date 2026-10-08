// A check that the sun glints on the near sea, where a person on the couch
// looks, on the built TV page:
//   node design/village/glint_check.mjs [page.html]
// It photographs the island from the front at 1920 by 1080, twice, one
// second apart. In the lower half of each picture (the near sea) it finds
// the small white dots on bare sea, and counts them on the right half (the
// sun's side) and on the left half. The right half must show at least 20
// more than the left, and at least 10 of the right half's dots in the second
// picture must stand where no dot stood in the first, so the glints come and
// go. It says WRONG for each fault and ends with "all clear" when there is none.
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const here = dirname(fileURLToPath(import.meta.url));
const file = process.argv[2] ? resolve(process.argv[2]) : `${here}/../screensavers/78-smiski-town.html`;
const W = 1920, H = 1080;
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});
const page = await browser.newPage({viewport: {width: W, height: H}});
const errors = [];
page.on('pageerror', e => errors.push(String(e)));
await page.goto(`file://${file}?turn=0&spin=0&keep&skip`);
await page.waitForTimeout(8000);
// A copy of the picture on the screen is kept in the page at once, and read
// out later: reading out takes far longer than one second.
const snap = () => page.evaluate(([w, h]) => {
  const area = c => { const r = c.getBoundingClientRect(); return r.width * r.height; };
  const src = [...document.querySelectorAll('canvas')].sort((a, b) => area(b) - area(a))[0];
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  c.getContext('2d').drawImage(src, 0, 0, w, h);
  (window.snaps ??= []).push(c);
  return performance.now();
}, [W, H]);
const read = i => page.evaluate(([i, w, h]) => Array.from(window.snaps[i].getContext('2d').getImageData(0, 0, w, h).data), [i, W, H]);
const t0 = await snap();
await page.waitForTimeout(1000);
const t1 = await snap();
const first = await read(0), second = await read(1);
await browser.close();

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
if (t1 - t0 > 2500) say(`the two pictures stand ${((t1 - t0) / 1000).toFixed(1)} seconds apart, not one`);
if (errors.length) say(`the page reported: ${errors.join(' | ')}`);

// The small white dots on bare sea in the lower half of one picture.
function dots(px) {
  const rgb = (x, y) => { const i = (y * W + x) * 4; return [px[i], px[i + 1], px[i + 2]]; };
  const blue = (x, y) => { const [r, g, b] = rgb(x, y); return b > 150 && b > r + 50; };
  // Light: far paler than the sea, whose red is under 90 here. A sparkle is
  // only a few dots wide, so its middle never reaches full white.
  const white = (x, y) => { const [r, g, b] = rgb(x, y); return r > 120 && g > 170 && b > 220; };
  const seen = new Uint8Array(W * H), out = [];
  for (let y = H / 2; y < H; y++) for (let x = 0; x < W; x++) {
    if (seen[y * W + x] || !white(x, y)) continue;
    const stack = [[x, y]]; seen[y * W + x] = 1;
    let n = 0, sx = 0, sy = 0, lx = x, hx = x, ly = y, hy = y;
    while (stack.length) {
      const [u, v] = stack.pop(); n++; sx += u; sy += v;
      lx = Math.min(lx, u); hx = Math.max(hx, u); ly = Math.min(ly, v); hy = Math.max(hy, v);
      for (const [du, dv] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        const a = u + du, b = v + dv;
        if (a < 0 || b < H / 2 || a >= W || b >= H || seen[b * W + a] || !white(a, b)) continue;
        seen[b * W + a] = 1; stack.push([a, b]);
      }
    }
    // Small: fits in 12 by 12 (a crest piece is longer).
    if (hx - lx >= 12 || hy - ly >= 12) continue;
    // Bare sea round it: a ring 6 dots out is all sea blue or white, so a
    // bit of foam at the shore or a white wall on land does not count.
    const cx = Math.round(sx / n), cy = Math.round(sy / n);
    let ok = true;
    for (let t = 0; t < 16 && ok; t++) {
      const a = Math.round(cx + 8 * Math.cos(t * Math.PI / 8)), b = Math.round(cy + 8 * Math.sin(t * Math.PI / 8));
      if (a < 0 || b < 0 || a >= W || b >= H || !(blue(a, b) || white(a, b))) ok = false;
    }
    if (ok) out.push([sx / n, sy / n]);
  }
  return out;
}
const a = dots(first), b = dots(second);
const right = d => d.filter(([x]) => x >= W / 2).length, left = d => d.filter(([x]) => x < W / 2).length;
const fresh = b.filter(([x, y]) => x >= W / 2 && !a.some(([u, v]) => Math.hypot(u - x, v - y) < 4)).length;
console.log(`near sea, first picture: ${right(a)} dots on the right, ${left(a)} on the left; one second later: ${right(b)} and ${left(b)}, ${fresh} on the right in new places`);
if (right(a) - left(a) < 20) say(`the right half of the near sea shows ${right(a)} sparkles and the left ${left(a)}: fewer than 20 more`);
if (fresh < 10) say(`one second later only ${fresh} sparkles on the right stand in new places (the bar is 10)`);
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
