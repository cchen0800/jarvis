// A check that the sea's sparkles do not stand in even rows, on the built TV page:
//   node design/village/dots_check.mjs [page.html]
// It photographs the island from four sides (turn 0, 90, 180 and 270). In
// each picture it cuts the bare sea into squares of 128 dots, finds the
// small white dots in each square, and measures for every pair of dots the
// step from one to the other. Dots in even rows share one step again and
// again, like a screen door; dots in no order do not. A square where one
// step joins a third or more of its dots is a grid, and it says WRONG.
// It ends with "all clear" when no square on any side is a grid.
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
const W = 1920, H = 1080, SQ = 128;
const browser = await chromium.launch({args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--allow-file-access-from-files']});

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
for (const turn of [0, 90, 180, 270]) {
  const page = await browser.newPage({viewport: {width: W, height: H}});
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(`file://${file}?turn=${turn}&spin=0&keep&skip`);
  await page.waitForTimeout(8000);
  if (errors.length) say(`at turn ${turn} the page reported: ${errors.join(' | ')}`);
  // The picture as red, green and blue, read from the page's canvas.
  const px = await page.evaluate(([w, h]) => {
    const src = [...document.querySelectorAll('canvas')].sort((a, b) => b.width * b.height - a.width * a.height)[0];
    const c = document.createElement('canvas');
    c.width = w; c.height = h;
    const g = c.getContext('2d');
    g.drawImage(src, 0, 0, w, h);
    return Array.from(g.getImageData(0, 0, w, h).data);
  }, [W, H]);
  await page.close();

  const rgb = (x, y) => { const i = (y * W + x) * 4; return [px[i], px[i + 1], px[i + 2]]; };
  const sea = (x, y) => { const [r, g, b] = rgb(x, y); return b > 150 && b > r + 50; };
  const white = (x, y) => { const [r, g, b] = rgb(x, y); return r > 175 && g > 200 && b > 220; };
  let squares = 0, grids = 0, worst = 0, where = '';
  for (let y0 = 0; y0 + SQ <= H; y0 += SQ) for (let x0 = 0; x0 + SQ <= W; x0 += SQ) {
    // Bare sea only: most of the square is sea blue or white on sea.
    let blue = 0;
    for (let y = y0; y < y0 + SQ; y += 2) for (let x = x0; x < x0 + SQ; x += 2) if (sea(x, y) || white(x, y)) blue++;
    if (blue < 0.97 * (SQ / 2) ** 2) continue;
    // Small white dots: groups of white that fit in 7 by 7.
    const seen = new Uint8Array(SQ * SQ), dots = [];
    for (let y = y0; y < y0 + SQ; y++) for (let x = x0; x < x0 + SQ; x++) {
      const k = (y - y0) * SQ + (x - x0);
      if (seen[k] || !white(x, y)) continue;
      const stack = [[x, y]]; seen[k] = 1;
      let n = 0, sx = 0, sy = 0, lx = x, hx = x, ly = y, hy = y;
      while (stack.length) {
        const [u, v] = stack.pop(); n++; sx += u; sy += v;
        lx = Math.min(lx, u); hx = Math.max(hx, u); ly = Math.min(ly, v); hy = Math.max(hy, v);
        for (const [du, dv] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
          const a = u + du, b = v + dv;
          if (a < x0 || b < y0 || a >= x0 + SQ || b >= y0 + SQ) continue;
          const j = (b - y0) * SQ + (a - x0);
          if (!seen[j] && white(a, b)) { seen[j] = 1; stack.push([a, b]); }
        }
      }
      if (hx - lx < 7 && hy - ly < 7) dots.push([sx / n, sy / n]);
    }
    squares++;
    if (dots.length < 12) continue;
    // Every step from one dot to another, in boxes of 2 dots, 4 to 60 long.
    const steps = new Map();
    for (const [ax, ay] of dots) for (const [bx, by] of dots) {
      const dx = bx - ax, dy = by - ay, len = Math.hypot(dx, dy);
      if (len < 4 || len > 60 || dy < 0 || (dy === 0 && dx < 0)) continue;
      const key = `${Math.round(dx / 2)},${Math.round(dy / 2)}`;
      steps.set(key, (steps.get(key) || 0) + 1);
    }
    const most = Math.max(0, ...steps.values()), share = most / dots.length;
    if (share > worst) { worst = share; where = `${x0},${y0} (${dots.length} dots)`; }
    if (share >= 0.33) grids++;
  }
  console.log(`turn ${turn}: ${squares} squares of bare sea, ${grids} in even rows; the most even square at ${where || 'none'} shares one step among ${(100 * worst).toFixed(0)}% of its dots`);
  if (grids) say(`at turn ${turn} the sea shows white dots in even rows in ${grids} squares`);
}
await browser.close();
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
