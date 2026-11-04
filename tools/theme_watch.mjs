#!/usr/bin/env node
// Runs every screensaver theme under the real screensaver (tvos/standby.js)
// with its watchdog on, and says what the watchdog saw: the theme's beats
// (design/screensavers/frame.js, "the heartbeat") and any fault it found.
// A theme that runs as it should has no fault. Use it after a change to a
// theme or to the watchdog, to prove that no theme is reloaded for nothing.
//
//   node tools/theme_watch.mjs [id ...] [--seconds 32] [--hour 23] [--jobs 4] [--scale 1]
//
// With no id it runs every theme in design/screensavers. --hour runs the
// page's clock at that hour of today, so the themes draw their night (they
// are darker then, by design). --scale 2 draws at 4K, as the TVs do. It
// prints one line for each theme:
//
//   26-event-horizon   beats 6  frames 290-302  blank 0/5  lost 0  pic 0  ok
//
// "blank 0/5": of the five beats that read pixels, none read a blank screen.
// A fault is printed with why and what the watchdog did. The last line
// counts the themes and the faults. The exit code is 1 when there was a fault.
//
// No room is touched: the page runs in a hidden Chrome on this machine.
import {createServer} from 'node:http';
import {readFile, readdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, extname, join, normalize, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const THEMES = join(ROOT, 'design/screensavers');
const args = process.argv.slice(2);
const flag = name => { const i = args.indexOf(name); return i < 0 ? null : args.splice(i, 2)[1]; };
const SECONDS = Number(flag('--seconds') || 32), HOUR = flag('--hour'), JOBS = Number(flag('--jobs') || 4), SCALE = Number(flag('--scale') || 1);
const all = (await readdir(THEMES)).filter(f => /^\d\d-.*\.html$/.test(f) && !f.startsWith('00-')).map(f => f.slice(0, -5)).sort();
const ids = args.length ? args : all;

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp4': 'video/mp4', '.woff2': 'font/woff2'};
// The screensaver as a TV mounts it, with the room's data made up here.
// Every beat the theme posts is kept, and every fault the watchdog reports.
const PAGE = `<!doctype html><meta charset="utf-8"><title>Theme watch</title>
<link rel="stylesheet" href="/tvos/standby.css">
<style>html,body{margin:0;height:100%;background:#08080c;overflow:hidden}</style>
<body>
<script src="/tvos/standby.js"></script>
<script>
  const q=new URLSearchParams(location.search),day=n=>{const d=new Date();d.setDate(d.getDate()+n);return d;};
  const stamp=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
  const days=[[74,58,'Partly cloudy',0],[72,58,'Clear',0],[70,57,'Partly cloudy',10],[66,55,'Rain',60],[69,56,'Clear',0]]
    .map(([high,low,sky,rain],i)=>({date:stamp(day(i)),high,low,sky,rain}));
  window.beats=[];window.faults=[];window.errors=[];
  addEventListener('error',e=>errors.push(String(e.message)));
  addEventListener('message',e=>{if(e.data && e.data.beat) beats.push(e.data.beat);});
  const pic='/design/screensavers/pictures/high-pasture.jpg';
  window.saver=JarvisStandby.mount({onThemeFault(info) {faults.push(info);}});
  saver.update({room:'Bedroom',weather:{temp:68,low:58,sky:'Partly cloudy',wind:6,days},
    music:{track:'Midnight City',artist:'M83',art:pic,duration_ms:240000,progress_ms:96000,at:Date.now()/1000},
    lights:[{key:'lamp',name:'Lamp',on:true,brightness:62,color:'#ffb36b',dimmable:true},{key:'strip',name:'Strip',on:true,brightness:40,color:'#7aa8ff',dimmable:true}],
    photos:[{src:pic,title:'Example',credit:'Audit'}],
    headlines:[{source:'Los Angeles Times',title:'Metro Opens the Last Stretch of the Purple Line to the Westside',at:Date.now()/1000-2400,photo:pic},
      {source:'Ars Technica',title:'A Small Lab Says Its New Chip Runs a Large Model on Two Watts',at:Date.now()/1000-5400}],
    suggestions:[{kind:'reminder',title:'Dentist at 3:30 today',body:'Leave by 3:00.'}]});
  saver.show({scene:q.get('id')});
</script>`;
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    if (path === '/watch.html') { res.writeHead(200, {'Content-Type': TYPES['.html']}); return res.end(PAGE); }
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

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required']});

// The page's clock at HOUR today, in every frame, so a theme draws its night.
const clock = HOUR === null ? null : `(() => {
  const D = Date, now = new D(), at = new D(now); at.setHours(${Number(HOUR)}, now.getMinutes(), now.getSeconds());
  const shift = at - now;
  class Shifted extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + shift); } static now() { return D.now() + shift; } }
  window.Date = Shifted;
})();`;

let faulted = 0;
async function one(id) {
  const ctx = await browser.newContext({viewport: {width: 1920, height: 1080}, deviceScaleFactor: SCALE});
  if (clock) await ctx.addInitScript(clock);
  const page = await ctx.newPage();
  try {
    await page.goto(`${base}/watch.html?id=${encodeURIComponent(id)}`, {waitUntil: 'load', timeout: 30000});
    await page.waitForTimeout(SECONDS * 1000);
    const seen = await page.evaluate(() => ({beats: window.beats, faults: window.faults, health: saver.health(), scene: saver.where().scene, errors: window.errors}));
    const b = seen.beats, frames = b.map(x => x.frames), looked = b.filter(x => typeof x.blank === 'boolean');
    const line = [id.padEnd(24), 'beats ' + String(b.length).padEnd(3),
      'frames ' + (frames.length ? Math.min(...frames) + '-' + Math.max(...frames) : '-').padEnd(9),
      'blank ' + looked.filter(x => x.blank).length + '/' + looked.length,
      ' lost ' + Math.max(0, ...b.map(x => x.lost)), ' pic ' + Math.max(0, ...b.map(x => x.pic)),
      b.some(x => x.error) ? ' error: ' + b.find(x => x.error).error : ''].join('  ');
    if (seen.faults.length) {
      faulted++;
      console.log(line + '  FAULT ' + seen.faults.map(f => f.why + ' -> ' + f.did).join(', ') + (seen.scene !== id ? ' (now on ' + seen.scene + ')' : ''));
    } else console.log(line + (b.length ? '  ok' : '  NO BEATS'));
    if (!b.length) faulted++;
  } catch (e) {
    faulted++;
    console.log(`${id.padEnd(24)} FAILED ${String(e.message).split('\n')[0]}`);
  } finally { await ctx.close(); }
}
const queue = [...ids];
await Promise.all(Array.from({length: JOBS}, async () => { while (queue.length) await one(queue.shift()); }));
await browser.close();
server.close();
console.log(`${ids.length} themes, ${faulted} with a fault or no beats${HOUR !== null ? ', clock at ' + HOUR + ':00' : ''}, ${SECONDS} s each`);
process.exit(faulted ? 1 : 0);
