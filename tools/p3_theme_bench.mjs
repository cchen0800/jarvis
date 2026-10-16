#!/usr/bin/env node
// How fast does each theme draw on the living room PC's own graphics, before
// and after a change? It runs ON the PC (the P3), not on this Mac.
//
// A hidden Chrome at the living room TV's size (1280x720 at 3 times the
// pixels, as the TV page runs) opens each theme twice: the live file from
// the PC's public\themes ("old") and the one in a themes folder beside this
// script ("new"; a file not there is the live one). It prints the size each
// canvas draws at and the frame gaps, 2.5 s and 10 s after the page opens
// (a shader on Frame.gl settles its size in between). Nothing on the TV
// changes: the hidden Chrome has no window. Run it only while the TV is idle,
// because it shares the PC's graphics with the TV page.
//
//   scp tools/p3_theme_bench.mjs p3:C:/Users/Public/jarvis-staging-x/
//   scp design/screensavers/58-lava.html p3:C:/Users/Public/jarvis-staging-x/themes/
//   ssh p3 node C:\Users\Public\jarvis-staging-x\p3_theme_bench.mjs 58-lava
//
// "17/17 ms" is the median and 90th frame gap: 17 is 60 frames a second.
// "960/3840" is a canvas drawing 960 pixels across over 3840 screen pixels.
import {createServer} from 'node:http';
import {readFileSync, existsSync, rmSync} from 'node:fs';
import {spawn} from 'node:child_process';
import {join, extname, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
const HERE = dirname(fileURLToPath(import.meta.url)), LIVE = 'C:\\Users\\Public\\JarvisLivingRoom\\public\\themes';
const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.jpg': 'image/jpeg', '.png': 'image/png', '.mp4': 'video/mp4'};
const server = createServer((req, res) => {
  const p = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const m = /^\/(old|new)\/([a-z0-9.\/-]+)$/.exec(p);
  if (!m || m[2].includes('..')) { res.writeHead(404); return res.end(); }
  const staged = join(HERE, 'themes', m[2]), live = join(LIVE, m[2]);
  const file = m[1] === 'new' && existsSync(staged) ? staged : live;
  if (!existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, {'Content-Type': TYPES[extname(file)] || 'application/octet-stream', 'Cache-Control': 'no-store'});
  res.end(readFileSync(file));
});
await new Promise(r => server.listen(18199, '127.0.0.1', r));
const profile = join(HERE, 'bench-profile');
// A hidden Chrome started over ssh often comes up without WebGL: start it
// again, five times at most, and stop if it never has it.
let chrome, ws, gpu, id = 0;
const waiting = new Map();
// Every call has 60 s: a Chrome that died must not leave this waiting forever.
const send = (method, params = {}) => new Promise((r, no) => {
  const my = ++id; waiting.set(my, r); ws.send(JSON.stringify({id: my, method, params}));
  setTimeout(() => { if (waiting.delete(my)) no(new Error(method + ' had no answer in 60 s')); }, 60000);
});
const evaluate = async expression => (await send('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true})).result?.result?.value;
for (let attempt = 0; attempt < 6; attempt++) {
  chrome = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', ['--headless=new', '--remote-debugging-port=9333',
    '--user-data-dir=' + profile, '--window-size=1280,720', '--force-device-scale-factor=3', '--enable-gpu', '--ignore-gpu-blocklist',
    '--use-angle=d3d11', '--autoplay-policy=no-user-gesture-required', '--no-first-run', 'about:blank'], {stdio: 'ignore'});
  let target;
  for (let i = 0; i < 40 && !target; i++) {
    await new Promise(r => setTimeout(r, 250));
    try { target = (await (await fetch('http://127.0.0.1:9333/json/list')).json()).find(t => t.type === 'page'); } catch {}
  }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((ok, no) => { ws.onopen = ok; ws.onerror = no; });
  ws.onmessage = e => { const m = JSON.parse(e.data); if (waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); } };
  gpu = await evaluate(`(() => { const g = document.createElement('canvas').getContext('webgl'); const d = g && g.getExtension('WEBGL_debug_renderer_info'); return d ? g.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'no webgl'; })()`);
  if (gpu !== 'no webgl') break;
  ws.close(); chrome.kill();
  await new Promise(r => setTimeout(r, 3000));
  try { rmSync(profile, {recursive: true, force: true}); } catch {}
}
if (gpu === 'no webgl') { console.log('The hidden Chrome had no WebGL six times. Nothing was timed.'); server.close(); process.exit(2); }
const MEASURE = `(async () => {
  const dpr = devicePixelRatio, canvases = [];
  for (const c of document.querySelectorAll('canvas')) { const r = c.getBoundingClientRect(); if (r.width > 200 && r.height > 100) canvases.push(c.width + '/' + Math.round(r.width * dpr)); }
  const gaps = []; let last = performance.now();
  await new Promise(done => { let n = 0; const f = now => { gaps.push(now - last); last = now; if (++n < 120) requestAnimationFrame(f); else done(); }; requestAnimationFrame(f); });
  gaps.sort((a, b) => a - b);
  return {canvases: canvases.join(' '), median: gaps[60].toFixed(0), p90: gaps[108].toFixed(0), res: document.documentElement.dataset.res || ''};
})()`;
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', {width: 1280, height: 720, deviceScaleFactor: 3, mobile: false});
console.log('graphics:', gpu);
let now = '';
try {
for (const theme of process.argv.slice(2)) {
  for (const side of ['old', 'new']) {
    now = theme + ' ' + side;
    await send('Page.navigate', {url: `http://127.0.0.1:18199/${side}/${theme}.html?quiet`});
    const at = Date.now();
    for (const wait of [2500, 10000]) {
      await new Promise(r => setTimeout(r, Math.max(0, at + wait - Date.now())));
      const m = await evaluate(MEASURE);
      console.log(theme.padEnd(22), side, (wait / 1000 + ' s').padEnd(5), `frames ${m?.median}/${m?.p90} ms`.padEnd(20), m?.canvases, m?.res ? 'gl ' + m.res : '');
    }
  }
}
} catch (e) { console.log('STOPPED at', now + ':', e.message, '(the hidden Chrome may have crashed on this theme)'); }
ws.close(); chrome.kill(); server.close();
await new Promise(r => setTimeout(r, 1500));
try { rmSync(profile, {recursive: true, force: true}); } catch {}
process.exit(0);
