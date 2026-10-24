#!/usr/bin/env node
// Does the strip behind the TV get the theme's own picture?
//
// A theme drawn with Frame.gl reads its picture at each piece of the strip
// (design/screensavers/frame.js, `edge`) and the screensaver hands the
// colours to the room (tvos/standby.js, api.edge and opts.onEdge). This opens
// each theme that names lights in a hidden Chrome and checks two things:
//
//   1. The colours match the picture. The theme is frozen (?still=), and the
//      colours it sent last are compared with the pixels it drew, read from
//      the same squares of its canvas.
//   2. The screensaver passes them on: the room's callback gets frames for
//      the bedroom strip while a theme shows, late by the strip's lead, and
//      none once the screensaver is hidden.
//
//   node tools/theme_strip_check.mjs            every theme with lights
//   node tools/theme_strip_check.mjs 58-lava    one
//   node tools/theme_strip_check.mjs --webkit   in Safari's engine, as the bedroom TV draws
import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {existsSync, readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, extname, join, normalize, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const text = readFileSync(join(ROOT, 'design/screensavers/themes.js'), 'utf8');
const rows = JSON.parse(text.slice(text.indexOf('['), text.lastIndexOf(']') + 1));
const args = process.argv.slice(2), WEBKIT = args.includes('--webkit');
const named = args.filter(a => !a.startsWith('--'));
const ids = named.length ? named : rows.filter(r => r.lights).map(r => r.id);
const lay = JSON.parse(readFileSync(join(ROOT, 'data/strips.json'), 'utf8')).strips['RGBIC TV Backlight'];
const points = lay.runs.flatMap(r => Array.from({length: r.n}, (_, k) => {
  const f = (k + .5) / r.n; return [r.from[0] + (r.to[0] - r.from[0]) * f, r.from[1] + (r.to[1] - r.from[1]) * f];
}));
const STRIPS = [{name: 'RGBIC TV Backlight', points}];

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2', '.jpg': 'image/jpeg', '.png': 'image/png'};
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    if (path === '/blank.html') { res.writeHead(200, {'Content-Type': TYPES['.html']}); return res.end('<!doctype html><body style="margin:0">'); }
    const rel = path.startsWith('/tvos/themes/') ? 'design/screensavers/' + path.slice(13) : path.slice(1);
    const file = normalize(join(ROOT, rel));
    if (!file.startsWith(ROOT)) throw new Error('outside');
    const body = await readFile(file);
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
    args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
await page.goto(base + '/blank.html');

let failed = 0;
for (const id of ids) {
  // 1. The colours are the picture's.
  const got = await page.evaluate(async ({id, STRIPS}) => {
    document.body.replaceChildren();
    const f = document.createElement('iframe');
    f.style.cssText = 'width:1920px;height:1080px;border:0';
    const sent = [];
    const hear = e => { if (e.source === f.contentWindow && e.data?.edge) sent.push(e.data.edge); };
    addEventListener('message', hear);
    f.src = '/design/screensavers/' + id + '.html?still=2&quiet';
    document.body.append(f);
    await new Promise(r => f.onload = r);
    f.contentWindow.postMessage({edge: STRIPS}, location.origin);
    const doc = f.contentDocument;
    for (let i = 0; i < 100 && doc.documentElement.dataset.still !== 'done'; i++) await new Promise(r => setTimeout(r, 100));
    removeEventListener('message', hear);
    const canvas = doc.querySelector('canvas');
    if (!canvas || !sent.length) return {error: !canvas ? 'no canvas' : 'no colours came back'};
    // The frozen picture, read square by square as frame.js reads it, in
    // the theme's own mode (Frame.edgeMode): the edge, the middle, or the
    // brightest place on the way in.
    const mode = f.contentWindow.Frame.edgeMode || 'edge', edgeTop = f.contentWindow.Frame.edgeTop || 0;
    const W = canvas.width, H = canvas.height, B = mode === 'glow' ? 8 : Math.min(48, Math.max(8, Math.round(H * .08)));
    const c2 = document.createElement('canvas'); c2.width = W; c2.height = H;
    const x2 = c2.getContext('2d'); x2.drawImage(canvas, 0, 0);
    const px = x2.getImageData(0, 0, W, H).data;
    const mean = (u, v) => {
      const x = Math.max(0, Math.min(W - B, Math.round(u * W - B / 2)));
      const yGl = Math.max(0, Math.min(H - B, Math.round((1 - v) * H - B / 2)));
      const s = [0, 0, 0]; let n = 0;
      // The 2D canvas counts rows from the top, GL from the bottom.
      for (let r = 0; r < B; r += 2) for (let xx = x; xx < x + B; xx += 2) { const k = ((H - 1 - (yGl + r)) * W + xx) * 4; s[0] += px[k]; s[1] += px[k + 1]; s[2] += px[k + 2]; n++; }
      return s.map(c => c / n);
    };
    const want = STRIPS[0].points.map(([u, v]) => {
      if (mode === 'centre') return mean(.5, Math.min(.85, Math.max(.15, v))).map(Math.round);
      if (mode !== 'glow') return mean(u, v < 0 && edgeTop ? edgeTop : v).map(Math.round);
      const eu = Math.min(.97, Math.max(.03, u)), ev = Math.min(.96, Math.max(.04, v));
      let best = null, top = -1;
      for (let k = 0; k < 11; k++) { const c = mean(eu + (.5 - eu) * k * .07, ev + (.5 - ev) * k * .07), l = c[0] + c[1] + c[2]; if (l > top) { top = l; best = c; } }
      return best.map(Math.round);
    });
    const hex = sent.at(-1)[STRIPS[0].name];
    const have = Array.from({length: hex.length / 6}, (_, i) => [0, 2, 4].map(k => parseInt(hex.slice(i * 6 + k, i * 6 + k + 2), 16)));
    const off = Math.max(...have.map((c, i) => Math.max(...c.map((v, k) => Math.abs(v - want[i][k])))));
    const spread = Math.max(...[0, 1, 2].map(k => Math.max(...want.map(c => c[k])) - Math.min(...want.map(c => c[k]))));
    return {frames: sent.length, off, spread, have: hex, mode, bright: Math.max(...have.flat())};
  }, {id, STRIPS});

  // 2. The screensaver passes them on, late by the lead, and stops when hidden.
  const flow = await page.evaluate(async ({id, STRIPS}) => {
    document.body.replaceChildren();
    for (const s of ['/tvos/standby.css']) { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = s; document.head.append(l); }
    if (!window.JarvisStandby) {
      await new Promise((ok, fail) => { const s = document.createElement('script'); s.src = '/tvos/standby.js'; s.onload = ok; s.onerror = fail; document.head.append(s); });
    }
    const seen = [];
    const saver = JarvisStandby.mount({onEdge: got => seen.push({at: performance.now(), got})});
    saver.update({room: 'Bedroom', weather: null, lights: [], headlines: []});
    saver.show({scene: id});
    const asked = performance.now();
    saver.edge({strips: STRIPS, lead_s: -0.4});
    await new Promise(r => setTimeout(r, 3000));
    const during = seen.length, first = seen.length ? seen[0].at - asked : null;
    saver.hide();
    await new Promise(r => setTimeout(r, 400));
    const at = seen.length;
    await new Promise(r => setTimeout(r, 1200));
    return {during, first: first && Math.round(first), after: seen.length - at};
  }, {id, STRIPS});

  const ok = !got.error && got.off <= 6 && flow.during >= 30 && flow.first >= 400 && flow.after === 0;
  if (!ok) failed++;
  console.log((ok ? 'ok  ' : 'FAIL') + ' ' + id.padEnd(18) + (got.error ? got.error :
    `${got.mode}: colours off by at most ${got.off} of 255, brightest ${got.bright}, ${flow.during} frames in 3 s, first after ${flow.first} ms, ${flow.after} after hidden`));
}
await browser.close();
server.close();
process.exit(failed ? 1 : 0);
