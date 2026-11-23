#!/usr/bin/env node
// Makes the one-colour logo of every app, so a theme can paint the logo in
// its own ink (Chris, 2026-11-22: "Theme colours").
//
//   node tools/logo_marks.mjs            # writes livingroom/public/logos/marks/<id>.png
//   node tools/logo_marks.mjs --sheet F  # also writes a contact sheet to F (png)
//
// Each mark is white on clear, 1280x720, in the same place as the brand tile
// (livingroom/public/logos/<id>.svg). A pixel is see-through as far as its
// colour is close to the tile's own background, so a hole in a logo (the
// triangle in YouTube's button) stays a hole. A logo whose tile hides a
// second background (an app icon on its own square) names that colour in
// FIX below. Run it again after a logo changes.
import {readFile, writeFile, mkdir, readdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const LOGOS = join(ROOT, 'livingroom/public/logos');
const OUT = join(LOGOS, 'marks');
// Logos the plain rule gets wrong. `light`: an app icon on a square of its
// own, where only the parts lighter than this (0..255) are the logo (the rule
// above would ink the whole square). `box`: [x0, y0, x1, y1] of 1280x720
// outside which nothing is ink, the edge of that square. `holeWhiteBelow`: white below this height (0..1) is a hole,
// the name cut out of DirecTV's blue swoosh. `edit`: a change to the SVG
// first, here YouTube TV's play triangle drawn in the background colour.
const FIX = {
  apple: {light: 80, box: [440, 160, 840, 560]},
  discovery: {light: 105, box: [460, 180, 820, 540]},
  directv: {holeWhiteBelow: 0.66},
  youtubetv: {edit: [/<polygon class="cls-1"/, '<polygon style="fill:#111111"']},
};

let chromium;
try { ({chromium} = await import('playwright')); }
catch { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined});
const page = await browser.newPage();
await page.setContent('<canvas id=c width=1280 height=720></canvas>');

const sheetAt = process.argv.indexOf('--sheet');
const ids = (await readdir(LOGOS)).filter(f => f.endsWith('.svg')).map(f => f.slice(0, -4)).sort();
await mkdir(OUT, {recursive: true});
const made = [];
for (const id of ids) {
  const fix = FIX[id] || {};
  let svg = await readFile(join(LOGOS, id + '.svg'), 'utf8');
  if (fix.edit) svg = svg.replace(fix.edit[0], fix.edit[1]);
  const bg = (svg.match(/<rect width="640" height="360" fill="(#[0-9a-fA-F]{3,6})"/) || [])[1] || '#000000';
  const png = await page.evaluate(async ({svg, bg, fix}) => {
    const hex = h => { h = h.slice(1); if (h.length === 3) h = [...h].map(x => x + x).join(''); return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)); };
    const img = new Image();
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    await img.decode();
    const c = document.getElementById('c'), x = c.getContext('2d', {willReadFrequently: true});
    x.clearRect(0, 0, 1280, 720);
    x.drawImage(img, 0, 0, 1280, 720);
    const d = x.getImageData(0, 0, 1280, 720), p = d.data;
    const bgs = [hex(bg)];
    // Full ink from this far off the background (0..441 in RGB distance).
    const FULL = 90, NONE = 22;
    for (let i = 0; i < p.length; i += 4) {
      const r = p[i], g = p[i + 1], b = p[i + 2];
      let a;
      const px = i / 4 % 1280, py = Math.floor(i / 4 / 1280), bx = fix.box;
      if (bx && (px < bx[0] || px > bx[2] || py < bx[1] || py > bx[3])) a = 0;
      else if (fix.light) a = Math.max(0, Math.min(1, ((r + g + b) / 3 - fix.light) / 50));
      else {
        let near = Infinity;
        for (const c of bgs) near = Math.min(near, Math.hypot(r - c[0], g - c[1], b - c[2]));
        a = Math.max(0, Math.min(1, (near - NONE) / (FULL - NONE)));
        if (fix.holeWhiteBelow && i / 4 / 1280 > fix.holeWhiteBelow * 720 && Math.min(r, g, b) > 170) a = 1 - Math.max(0, Math.min(1, (Math.min(r, g, b) - 170) / 50));
      }
      p[i] = p[i + 1] = p[i + 2] = 255; p[i + 3] = Math.round(a * 255);
    }
    x.putImageData(d, 0, 0);
    return c.toDataURL('image/png');
  }, {svg, bg, fix: {light: fix.light, box: fix.box, holeWhiteBelow: fix.holeWhiteBelow}});
  const file = join(OUT, id + '.png');
  await writeFile(file, Buffer.from(png.split(',')[1], 'base64'));
  made.push(id);
}
console.log('marks:', made.length, 'in', OUT);

if (sheetAt > 0) {
  const out = process.argv[sheetAt + 1];
  const cells = (await Promise.all(made.map(async id => `<div><span style="-webkit-mask:url(data:image/png;base64,${(await readFile(join(OUT, id + '.png'))).toString('base64')}) center/contain no-repeat"></span><b>${id}</b></div>`))).join('');
  await page.setViewportSize({width: 1600, height: 100});
  await page.setContent(`<style>body{margin:0;background:#e9e4d8;display:grid;grid-template-columns:repeat(6,1fr);gap:8px;padding:8px;font:12px sans-serif}
    div{position:relative;aspect-ratio:16/9;background:#24123a;border-radius:8px}span{position:absolute;inset:0;background:#ffd9a0}b{position:absolute;left:6px;bottom:4px;color:#fff8}</style>${cells}`);
  await page.waitForTimeout(500);
  await page.screenshot({path: out, fullPage: true});
  console.log('sheet:', out);
}
await browser.close();
