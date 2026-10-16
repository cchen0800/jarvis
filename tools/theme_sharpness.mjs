#!/usr/bin/env node
// Is each theme drawn at the TV's own pixels?
//
// Both TVs are 3840x2160. A theme's stage is 1920x1080, so a canvas that
// covers the stage needs 3840 pixels across to look sharp. A canvas drawn at
// 960 and stretched four times looks pixelated (Chris, 2026-10-15). This
// opens each theme the way a TV shows it (1920x1080 at twice the pixels) and
// prints, for every large canvas, how many pixels it draws against how many
// the screen has, and how long the frames take.
//
//   node tools/theme_sharpness.mjs                  every theme
//   node tools/theme_sharpness.mjs 04-dot-signal    one or more
//   node tools/theme_sharpness.mjs --webkit         in Safari's engine, as the bedroom TV draws
//   node tools/theme_sharpness.mjs --crops DIR 04-dot-signal [--at 1300,300] [--ref HEAD]
//       a 1:1 piece of the TV's pixels, the committed theme beside the
//       working one, plus both whole pictures small, to see that nothing moved
//
//   --query sky=rain   adds to the page's address (a picture theme's weather)
//
// A row reads "960/3840": the canvas draws 960 pixels across and covers 3840.
// "soft" marks a canvas under half the screen's pixels.
import {createServer} from 'node:http';
import {readFile, mkdir, writeFile} from 'node:fs/promises';
import {existsSync, readdirSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, extname, join, normalize, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const flag = name => { const i = args.indexOf(name); if (i < 0) return null; const v = args[i + 1]; args.splice(i, 2); return v; };
const CROPS = flag('--crops'), AT = (flag('--at') || '1300,300').split(',').map(Number), REF = flag('--ref') || 'HEAD';
const QUERY = flag('--query');
const WEBKIT = args.includes('--webkit');
const named = args.filter(a => !a.startsWith('--'));
const ids = named.length ? named : readdirSync(join(ROOT, 'design/screensavers'))
  .filter(f => /^\d\d-.*\.html$/.test(f) && !f.startsWith('00-')).map(f => f.slice(0, -5)).sort();

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2',
  '.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.mp4': 'video/mp4', '.svg': 'image/svg+xml', '.json': 'application/json'};
const committed = new Map();
function atRef(rel) {
  if (!committed.has(rel)) {
    try { committed.set(rel, execFileSync('git', ['show', REF + ':' + rel], {cwd: ROOT, maxBuffer: 1 << 28, stdio: ['ignore', 'pipe', 'ignore']})); }
    catch { committed.set(rel, null); }
  }
  return committed.get(rel);
}
// /new/... is the working tree, /old/... the same path at REF.
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    const old = path.startsWith('/old/'), rel = path.replace(/^\/(old|new)\//, '');
    const file = normalize(join(ROOT, rel));
    if (!file.startsWith(ROOT)) throw new Error('outside');
    const body = old ? (atRef(rel) || await readFile(file)) : await readFile(file);
    res.writeHead(200, {'Content-Type': TYPES[extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store'});
    res.end(body);
  } catch { res.writeHead(404); res.end('not found'); }
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = 'http://127.0.0.1:' + server.address().port;

let pw;
try { pw = await import('playwright'); }
catch { pw = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright'); }
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = WEBKIT ? await pw.webkit.launch({headless: true})
  : await pw.chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
    args: ['--use-angle=metal', '--autoplay-policy=no-user-gesture-required']});
const TV = {viewport: {width: 1920, height: 1080}, deviceScaleFactor: 2};
const url = (id, side) => `${base}/${side}/design/screensavers/${id}.html?quiet${QUERY ? '&' + QUERY : ''}`;

async function measure(page) {
  return page.evaluate(async () => {
    const dpr = devicePixelRatio, canvases = [];
    for (const c of document.querySelectorAll('canvas')) {
      const r = c.getBoundingClientRect();
      if (r.width > 300 && r.height > 150) canvases.push([c.width, Math.round(r.width * dpr)]);
    }
    const gaps = []; let last = performance.now();
    await new Promise(done => { let n = 0; const f = now => { gaps.push(now - last); last = now; if (++n < 90) requestAnimationFrame(f); else done(); }; requestAnimationFrame(f); });
    gaps.sort((a, b) => a - b);
    return {canvases, median: gaps[45], p90: gaps[81]};
  });
}

async function crops(id) {
  await mkdir(CROPS, {recursive: true});
  const shots = {};
  for (const side of ['old', 'new']) {
    const page = await browser.newPage(TV);
    await page.goto(url(id, side), {waitUntil: 'load', timeout: 30000});
    await page.waitForTimeout(5000);
    shots[side] = {
      piece: await page.screenshot({clip: {x: AT[0], y: AT[1], width: 400, height: 250}}),
      whole: await page.screenshot({scale: 'css'}),
    };
    await page.close();
  }
  const page = await browser.newPage({viewport: {width: 1640, height: 600}});
  const img = b => 'data:image/png;base64,' + b.toString('base64');
  const label = 'position:absolute;top:6px;left:8px;font:600 15px system-ui;color:#fff;background:#0009;padding:2px 6px';
  for (const [kind, w] of [['piece', 800], ['whole', 800]]) {
    await page.setContent(`<body style="margin:0;background:#111;display:flex;gap:16px;padding:12px">` +
      ['old', 'new'].map(s => `<div style="position:relative"><img style="width:${w}px;display:block" src="${img(shots[s][kind])}"><span style="${label}">${s === 'old' ? 'before (' + REF + ')' : 'after'}</span></div>`).join('') + '</body>');
    const box = await page.evaluate(() => { const r = document.body.scrollHeight; return r; });
    await page.setViewportSize({width: 1640, height: box});
    const file = join(CROPS, `${id}-${kind}.png`);
    await writeFile(file, await page.screenshot({fullPage: true}));
    console.log('wrote', file);
  }
  await page.close();
}

if (CROPS) {
  for (const id of ids) {
    try { await crops(id); } catch (e) { console.log(id.padEnd(24), 'ERROR', String(e).slice(0, 100)); }
  }
} else {
  // Each theme in a page of its own: WebKit slows a theme down after many
  // others in one page (Nostromo drew a frame in 3 s after eight), and that
  // is not what a single theme costs.
  for (const id of ids) {
    const page = await browser.newPage(TV);
    const errors = [];
    page.on('pageerror', e => errors.push(String(e.message || e).slice(0, 100)));
    try {
      await page.goto(url(id, 'new'), {waitUntil: 'load', timeout: 30000});
      await page.waitForTimeout(5000);
      const m = await measure(page);
      const rows = m.canvases.map(([w, d]) => `${w}/${d}${w < d / 2 ? ' soft' : ''}`).join('  ') || 'no canvas';
      console.log(id.padEnd(24), `frames ${m.median.toFixed(0)}/${m.p90.toFixed(0)} ms`.padEnd(18), rows, errors.length ? 'ERROR ' + errors[0] : '');
    } catch (e) { console.log(id.padEnd(24), 'ERROR', String(e).slice(0, 100)); }
    await page.close();
  }
}
await browser.close();
server.close();
