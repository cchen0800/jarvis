#!/usr/bin/env node
// Gives every screensaver theme a look for the app tiles (Chris,
// 2026-11-22: "redesign the apps, and the app icons ... to match the
// theme", and the logos in the theme's colours).
//
//   node tools/theme_skins.mjs              # writes tvos/skins-data.js
//   node tools/theme_skins.mjs --sheet DIR  # also a picture of every look, over its poster
//
// A look has two parts. The style (STYLE below) is picked by hand for the
// themes with a strong look of their own, and by the theme's group for the
// rest. The colours are read from the theme's poster
// (design/screensavers/posters/<id>.jpg): its darkest and lightest common
// colours and its two most vivid ones. Run it again after a theme is added.
import {readFile, writeFile, mkdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const POSTERS = join(ROOT, 'design/screensavers/posters');

// The themes whose own look names the style. Everything else: GROUP_STYLE,
// then glass. A glass theme whose poster is mostly light becomes paper.
const STYLE = {
  dot: ['04-dot-signal', '08-test-pattern', '24-raw-signal', '38-pulsar', '70-dot-flow', '99-flip-grid', '99-moire', '99-glyph-sea', '99-letter-clouds', '99-chrome-bloom', '99-night-sea', '99-dune-moon', '99-aurora-ridge', '99-fog-forest', '99-rain-city'],
  pixel: ['36-pixel-dusk', '99-pixel-sort', '25-pocket-synth', '99-dither-sun'],
  riso: ['09-riso-overprint', '99-halftone-moon', '71-painted-sky'],
  paper: ['06-kanso', '27-ink-mountains', '31-paper-hills', '20-evening-edition', '34-rams', '97-ink-harbour', '77-blue-hill-town', '76-bokeh', '99-caustics', '99-gyroid', '63-paper-layers'],
  block: ['11-bauhaus-works', '02-tonhalle-grid', '61-topo-shapes', '95-japan-fish', '56-colour-fields'],
  soft: ['78-smiski-town', '99-puff-flower', '99-soft-knots', '99-clay-clock', '99-soft-stack', '99-petal-orb', '99-soft-rings', '99-pinwheel', '99-soft-wreath', '47-breathe', '28-bloom-cycle', '86-warm-and-cool', '52-aura', '69-clouds', '64-bounce', '66-orbit'],
  neon: ['99-new-year', '99-new-year-practice', '18-nostromo', '13-marquee', '26-event-horizon', '29-wind-map', '39-night-globe', '46-red-observatory', '59-laser-fan', '65-laser-spin', '99-thermal', '99-waterfall', '99-lidar', '99-corona', '99-fibre', '15-orrery', '19-field-of-light', '99-chladni', '40-title-card'],
};
// A logo colour picked by hand, where the theme's light is too small for
// the poster to show it (the orrery's gold sun, the field's lilac stems).
const INK = {'15-orrery': '#e7b45a', '19-field-of-light': '#cbb8ff', '40-title-card': '#f0d6a8', '99-fibre': '#a6dcff'};
const GROUP_STYLE = {Futuristic: 'glass', Data: 'neon', Future: 'glass'};
// The scenes of our own. Smiski is always soft green, as in the mockup.
const SCENES = ['flow', 'aurora', 'sky'];
const FIXED = {smiski: {s: 'soft', bg: '#cfe9c6', ink: '#2f5a3a', acc: '#c8ffbe'}};

let chromium;
try { ({chromium} = await import('playwright')); }
catch { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined});
const page = await browser.newPage();

const src = await readFile(join(ROOT, 'design/screensavers/themes.js'), 'utf8');
const themes = JSON.parse(src.slice(src.indexOf('['), src.lastIndexOf(']') + 1));
const byId = {};
for (const [s, ids] of Object.entries(STYLE)) for (const id of ids) byId[id] = s;

// The common colours of a poster: k-means on a 64x36 copy, as
// [{rgb, share}], biggest first.
async function palette(file) {
  const data = 'data:image/jpeg;base64,' + (await readFile(file)).toString('base64');
  return page.evaluate(async data => {
    const img = new Image(); img.src = data; await img.decode();
    const c = new OffscreenCanvas(64, 36), x = c.getContext('2d');
    x.drawImage(img, 0, 0, 64, 36);
    const p = x.getImageData(0, 0, 64, 36).data, px = [];
    for (let i = 0; i < p.length; i += 4) px.push([p[i], p[i + 1], p[i + 2]]);
    const K = 8;
    let cs = Array.from({length: K}, (_, k) => px[Math.floor((k + .5) * px.length / K)].slice());
    let lab;
    for (let it = 0; it < 12; it++) {
      const sum = cs.map(() => [0, 0, 0, 0]);
      lab = px.map(q => { let b = 0, bd = Infinity; cs.forEach((c, k) => { const d = (q[0] - c[0]) ** 2 + (q[1] - c[1]) ** 2 + (q[2] - c[2]) ** 2; if (d < bd) { bd = d; b = k; } }); sum[b][0] += q[0]; sum[b][1] += q[1]; sum[b][2] += q[2]; sum[b][3]++; return b; });
      cs = cs.map((c, k) => sum[k][3] ? sum[k].slice(0, 3).map(v => v / sum[k][3]) : c);
    }
    const n = cs.map((_, k) => lab.filter(b => b === k).length);
    return cs.map((rgb, k) => ({rgb: rgb.map(Math.round), share: n[k] / px.length})).filter(c => c.share > 0).sort((a, b) => b.share - a.share);
  }, data);
}

// How busy each part of a poster is: the mean change in lightness between
// neighbouring pixels of a 96x54 copy, for the two bands the row may sit in
// (bottom, lifted) and the three thirds across each band.
async function busy(file) {
  const data = 'data:image/jpeg;base64,' + (await readFile(file)).toString('base64');
  return page.evaluate(async data => {
    const img = new Image(); img.src = data; await img.decode();
    const W = 96, H = 54, c = new OffscreenCanvas(W, H), x = c.getContext('2d');
    x.drawImage(img, 0, 0, W, H);
    const p = x.getImageData(0, 0, W, H).data, L = (i, j) => { const k = (j * W + i) * 4; return .3 * p[k] + .59 * p[k + 1] + .11 * p[k + 2]; };
    const area = (x0, x1, y0, y1) => { let s = 0, n = 0;
      for (let j = Math.floor(y0 * H); j < Math.min(H - 1, Math.ceil(y1 * H)); j++)
        for (let i = Math.floor(x0 * W); i < Math.min(W - 1, Math.ceil(x1 * W)); i++) { s += Math.abs(L(i + 1, j) - L(i, j)) + Math.abs(L(i, j + 1) - L(i, j)); n++; }
      return s / Math.max(1, n); };
    const band = (y0, y1) => ({all: area(0, 1, y0, y1), left: area(.03, .62, y0, y1), center: area(.24, .76, y0, y1), right: area(.38, .97, y0, y1)});
    return {bottom: band(.7, .95), lifted: band(.52, .78)};
  }, data);
}

// Where the row sits and what shape its tiles are (tvos/skins.js turns it
// into sizes). The shape follows the style, with a second choice so two
// themes of one style do not look the same. The row goes where the poster is
// calm: the bottom, unless it is much busier than a little higher up; the
// whole width, or a shorter row on the calmest side when one side is busy.
// A poster calm all over gets a place by its name, so the row still moves.
const SHAPES = {glass: ['wide', 'small', 'square'], paper: ['tall', 'square'], riso: ['square', 'wide'], dot: ['small', 'square'],
  pixel: ['square', 'wide'], soft: ['round', 'wide'], block: ['square', 'tall'], neon: ['wide', 'tall', 'small']};
const hashOf = s => { let h = 7; for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
function layout(id, style, b) {
  const h = hashOf(id);
  const shape = (SHAPES[style] || ['wide'])[h % (SHAPES[style] || ['wide']).length];
  const y = b.bottom.all > 1.5 * b.lifted.all ? 'lifted' : 'bottom';
  const band = b[y], sides = ['left', 'center', 'right'].map(k => [k, band[k]]).sort((p, q) => p[1] - q[1]);
  let x;
  if (sides[2][1] > 1.35 * sides[0][1]) x = sides[0][0];
  else x = ['full', 'full', 'center', 'left', 'right'][h % 5];
  return {shape, x, y};
}

// Colour helpers, in sRGB 0..255.
const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }; return .2126 * f(r) + .7152 * f(g) + .0722 * f(b); };
const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
const chroma = ([r, g, b]) => Math.max(r, g, b) - Math.min(r, g, b);
const light = c => (c[0] + c[1] + c[2]) / 3;
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const hue = ([r, g, b]) => { const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn; if (!d) return 0; let h = mx === r ? (g - b) / d % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; return (h * 60 + 360) % 360; };
const hex = c => '#' + c.map(v => Math.max(0, Math.min(255, v)).toString(16).padStart(2, '0')).join('');
const WHITE = [255, 255, 255], BLACK = [0, 0, 0];
// Moves ink toward white or black until it reads on bg (ratio `want`).
function readable(ink, bg, want) {
  const to = lum(bg) > .3 ? BLACK : WHITE;
  for (let t = 0; t <= 1.001 && contrast(ink, bg) < want; t += .05) ink = mix(ink, to, .05 / Math.max(.05, 1 - t + .05));
  return contrast(ink, bg) < want ? to : ink;
}

function look(id, group, pal) {
  const big = pal.filter(c => c.share > .03);
  const dark = [...big].sort((a, b) => light(a.rgb) - light(b.rgb))[0].rgb;
  const lite = [...big].sort((a, b) => light(b.rgb) - light(a.rgb))[0].rgb;
  const viv = [...pal].filter(c => c.share > .01).sort((a, b) => chroma(b.rgb) * Math.sqrt(b.share) - chroma(a.rgb) * Math.sqrt(a.share));
  const v1 = viv[0].rgb;
  const v2 = (viv.find(c => Math.abs(((hue(c.rgb) - hue(v1) + 540) % 360) - 180) > 50 && chroma(c.rgb) > 40) || viv[1] || viv[0]).rgb;
  const avg = pal.reduce((s, c) => s + light(c.rgb) * c.share, 0);
  let s = byId[id] || GROUP_STYLE[group] || 'glass';
  if (s === 'glass' && avg > 170) s = 'paper';
  const vivid = chroma(v1) > 60;
  let bg, ink, acc, ink2;
  if (s === 'glass') {
    bg = mix(dark, BLACK, .2); acc = WHITE;
    ink = group === 'Dim' ? mix(lite, WHITE, .2) : mix(WHITE, lite, .18);
  } else if (s === 'paper') {
    bg = light(lite) > 215 ? lite : mix(lite, WHITE, .6);
    ink = light(dark) < 70 ? dark : mix(dark, BLACK, .5);
    acc = vivid ? v1 : ink;
  } else if (s === 'riso') {
    bg = mix(lite, [243, 238, 226], .5);
    ink = vivid ? v1 : [255, 72, 176]; ink2 = chroma(v2) > 60 && v2 !== v1 ? v2 : [0, 120, 191];
    acc = [255, 232, 0];
  } else if (s === 'dot') {
    bg = [10, 10, 10]; ink = [242, 242, 242]; acc = vivid ? v1 : [255, 42, 31];
  } else if (s === 'pixel') {
    bg = mix(dark, BLACK, .15); ink = light(lite) > 150 ? lite : mix(lite, [255, 217, 160], .6); acc = v1;
  } else if (s === 'soft') {
    // The most vivid colour of the theme, even a small one (Puff flower's red).
    const pop = [...pal].filter(c => c.share > .005).sort((a, b) => chroma(b.rgb) - chroma(a.rgb))[0].rgb;
    const base = chroma(pop) > 50 ? pop : lite;
    bg = mix(base, WHITE, .62); ink = mix(base, BLACK, .5); acc = mix(base, WHITE, .3);
  } else if (s === 'block') {
    // Three vivid colours that stand off the theme's ground, then its light
    // colour. Bauhaus primaries fill in where the theme has too few.
    const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
    const ground = pal[0].rgb, four = [];
    for (const c of [...viv.map(x => x.rgb), [216, 53, 42], [242, 194, 48], [31, 78, 168]])
      if (four.length < 3 && chroma(c) > 50 && dist(c, ground) > 80 && four.every(f => dist(f, c) > 70)) four.push(c);
    four.push(dist(lite, ground) > 80 && four.every(f => dist(f, lite) > 70) ? lite : [239, 232, 216]);
    bg = four[0]; ink = dark; acc = dark;
    // Each block with the ink that reads on it: [block, ink].
    ink2 = four.map(c => [hex(c), hex(contrast(dark, c) >= 3.2 ? dark : readable(WHITE, c, 3.2))]);
  } else if (s === 'neon') {
    bg = mix(dark, BLACK, .45);
    // The brightest vivid light in the theme, even a thin one (a laser, the
    // sun on the orrery), made bright enough to glow. A Dim theme stays dim.
    const glow = [...pal].filter(c => c.share > .002).sort((a, b) => (chroma(b.rgb) + light(b.rgb)) - (chroma(a.rgb) + light(a.rgb)))[0].rgb;
    ink = chroma(glow) > 40 ? glow : lite;
    const floor = group === 'Dim' ? 110 : 175;
    for (let i = 0; i < 12 && light(ink) < floor; i++) ink = mix(ink, WHITE, .12);
    acc = ink;
  }
  if (INK[id]) { ink = [1, 3, 5].map(i => parseInt(INK[id].slice(i, i + 2), 16)); if (s === 'neon') acc = ink; }
  ink = readable(ink, bg, s === 'glass' ? 4 : 3.2);
  const out = {s, bg: hex(bg), ink: hex(ink), acc: hex(acc)};
  if (ink2) out.ink2 = s === 'block' ? ink2 : hex(ink2);
  return out;
}

const skins = {...FIXED};
for (const t of themes) skins[t.id] = look(t.id, t.group, await palette(join(POSTERS, t.id + '.jpg')));
for (const id of SCENES) skins[id] = look(id, '', await palette(join(POSTERS, id + '.jpg')));
for (const id of Object.keys(skins)) {
  const file = join(POSTERS, (id === 'smiski' ? 'smiski-day' : id) + '.jpg');
  if (existsSync(file)) skins[id].l = layout(id, skins[id].s, await busy(file));
}
const count = Object.values(skins).reduce((m, k) => (m[k.s] = (m[k.s] || 0) + 1, m), {});
await writeFile(join(ROOT, 'tvos/skins-data.js'),
  '// Made by tools/theme_skins.mjs from each theme\'s poster. Do not edit by hand:\n' +
  '// change STYLE there and run it again. s: the style (tvos/skins.css); bg: the\n' +
  '// tile; ink: the logo; acc: the highlight; ink2: a second ink (riso) or the\n' +
  '// four blocks, each as [block, ink] (block); l: the row (shape, x, y).\n' +
  'window.JARVIS_SKINS = ' + JSON.stringify(skins, null, 0).replace(/},"/g, '},\n"') + ';\n');
console.log('skins:', Object.keys(skins).length, JSON.stringify(count));

const sheetAt = process.argv.indexOf('--sheet');
if (sheetAt > 0) {
  const dir = process.argv[sheetAt + 1];
  await mkdir(dir, {recursive: true});
  const css = await readFile(join(ROOT, 'tvos/skins.css'), 'utf8');
  const mk = async id => 'data:image/png;base64,' + (await readFile(join(ROOT, 'livingroom/public/logos/marks', id + '.png'))).toString('base64');
  const marks = {}; for (const id of ['netflix', 'youtube', 'hulu', 'hbo']) marks[id] = await mk(id);
  const ids = Object.keys(skins);
  for (let at = 0; at < ids.length; at += 24) {
    const cells = [];
    for (const id of ids.slice(at, at + 24)) {
      const posterFile = join(POSTERS, (id === 'smiski' ? 'smiski-day' : id) + '-tile.jpg');
      const poster = existsSync(posterFile) ? 'data:image/jpeg;base64,' + (await readFile(posterFile)).toString('base64') : '';
      const k = skins[id];
      const vars = `--sk-bg:${k.bg};--sk-ink:${k.ink};--sk-acc:${k.acc};` + (k.ink2 ? (Array.isArray(k.ink2) ? k.ink2.map(([b, c], i) => `--sk-b${i}:${b};--sk-k${i}:${c};`).join('') : `--sk-ink2:${k.ink2};`) : '');
      cells.push(`<div class="cell" data-skin="${k.s}" style="${vars}background-image:url(${poster})"><b>${id} · ${k.s}</b><div class="row">${
        Object.entries(marks).map(([a, m], i) => `<div class="skin-tile${i === 1 ? ' skin-on' : ''}" data-n="${i}"><i class="skin-mark" style="--mark:url(${m})"></i></div>`).join('')}</div></div>`);
    }
    await page.setViewportSize({width: 1800, height: 100});
    await page.setContent(`<style>${css}
      body{margin:0;background:#111;display:grid;grid-template-columns:repeat(4,1fr);gap:6px;padding:6px;font:13px sans-serif}
      .cell{position:relative;height:250px;background-size:cover;background-position:center;border-radius:6px;overflow:hidden;display:flex;align-items:flex-end;padding:14px;box-sizing:border-box}
      .cell b{position:absolute;top:6px;left:8px;color:#fff;text-shadow:0 1px 3px #000}
      .row{display:flex;gap:12px;font-size:8px}.skin-tile{position:relative;width:86px;height:48px;border-radius:8px}</style>${cells.join('')}`);
    await page.waitForTimeout(400);
    await page.screenshot({path: join(dir, `skins-${String(at / 24 + 1).padStart(2, '0')}.png`), fullPage: true});
  }
  console.log('sheets in', dir);
}
await browser.close();
