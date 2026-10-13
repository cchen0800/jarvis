#!/usr/bin/env node
// Takes a picture of every screensaver theme as a TV shows it: the real
// screensaver (tvos/standby.js) with the theme inside it, the room's data
// filled in (weather with the next four days, a song, three lights, a
// story, three lines of "For you").
//
//   node tools/theme_audit.mjs OUT_DIR [id ...] [--wait 9] [--no-song] [--sky rain]
//
// With no id it does every theme in design/screensavers and the five scenes
// of our own (flow, aurora, sky, photos, smiski). It writes OUT_DIR/<id>.jpg
// (1920x1080) and prints one line for each theme:
//
//   93-capsule-room   days: asked for, in the words   for you (left,bottom): left,bottom 3 lines   ok
//
// "days" says whether the theme asked the frame for the next days
// (Frame.days) and whether their names are in the theme's own words. A theme
// that draws its words on a canvas says "not in words" and still may show
// them: look at the picture. "for you" is the place the theme named for the
// panel, then where the panel stands and how many lines it kept. A page
// error is printed in full.
//
// No room is touched: the page runs in a hidden Chrome on this machine, and
// the data is made up here. Look at the pictures. A check cannot tell you
// that a theme looks wrong.
import {createServer} from 'node:http';
import {readFile, readdir, mkdir} from 'node:fs/promises';
import {existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, extname, join, normalize, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const THEMES = join(ROOT, 'design/screensavers');
const OWN = ['flow', 'aurora', 'sky', 'photos', 'smiski'];
const args = process.argv.slice(2);
const flag = name => { const i = args.indexOf(name); return i < 0 ? null : args.splice(i, 2)[1]; };
const has = name => { const i = args.indexOf(name); if (i < 0) return false; args.splice(i, 1); return true; };
const WAIT = Number(flag('--wait') || 9), SKY = flag('--sky') || 'Partly cloudy', NO_SONG = has('--no-song');
const out = args.shift();
if (!out) { console.error('usage: node tools/theme_audit.mjs OUT_DIR [id ...]'); process.exit(2); }
const all = (await readdir(THEMES)).filter(f => /^\d\d-.*\.html$/.test(f) && !f.startsWith('00-')).map(f => f.slice(0, -5)).sort();
const ids = args.length ? args : [...all, ...OWN];

const TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp', '.svg': 'image/svg+xml', '.mp4': 'video/mp4', '.woff2': 'font/woff2'};
const PAGE = `<!doctype html><meta charset="utf-8"><title>Theme audit</title>
<link rel="stylesheet" href="/tvos/standby.css">
<style>html,body{margin:0;height:100%;background:#08080c;overflow:hidden}</style>
<body>
<script src="/tvos/standby.js"></script>
<script>
  const q=new URLSearchParams(location.search),day=n=>{const d=new Date();d.setDate(d.getDate()+n);return d;};
  const stamp=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
  const days=[[74,58,q.get('sky'),0],[72,58,'Clear',0],[70,57,'Partly cloudy',10],[66,55,'Rain',60],[69,56,'Clear',0]]
    .map(([high,low,sky,rain],i)=>({date:stamp(day(i)),high,low,sky,rain}));
  window.dayNames=[1,2,3,4].map(n=>day(n).toLocaleDateString('en-US',{weekday:'short'}));
  window.errors=[];
  addEventListener('error',e=>errors.push(String(e.message)));
  addEventListener('unhandledrejection',e=>errors.push(String(e.reason)));
  const pic='/design/screensavers/pictures/high-pasture.jpg';
  window.saver=JarvisStandby.mount({});
  saver.update({room:'Bedroom',weather:{temp:68,low:58,sky:q.get('sky'),wind:6,days},
    music:q.has('nosong')?null:{track:'Midnight City',artist:'M83',art:pic,duration_ms:240000,progress_ms:96000,at:Date.now()/1000},
    lights:[{key:'lamp',name:'Lamp',on:true,brightness:62,color:'#ffb36b',dimmable:true},{key:'strip',name:'Strip',on:true,brightness:40,color:'#7aa8ff',dimmable:true},
      {key:'ceiling',name:'Ceiling',on:false,brightness:0,dimmable:true}],
    photos:[{src:pic,title:'Example',credit:'Audit'}],
    headlines:[{source:'Los Angeles Times',title:'Metro Opens the Last Stretch of the Purple Line to the Westside, Years After It Was Promised',at:Date.now()/1000-2400,photo:pic},
      {source:'Ars Technica',title:'A Small Lab Says Its New Chip Runs a Large Model on Two Watts',at:Date.now()/1000-5400},
      {source:'MarketWatch',title:'Stocks End the Week Flat as Traders Wait for the Jobs Report',at:Date.now()/1000-9000}],
    suggestions:[{kind:'reminder',title:'Dentist at 3:30 today',body:'Leave by 3:00, the 10 is slow near Bundy.'},
      {kind:'weather',title:'Rain on Thursday',body:'The first rain in three weeks, about a quarter inch.'},
      {kind:'watch',title:'Impractical Jokers saved',body:'Two new episodes are on your list.'}]});
  saver.show({scene:q.get('id')});
</script>`;
const server = createServer(async (req, res) => {
  try {
    const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
    if (path === '/audit.html') { res.writeHead(200, {'Content-Type': TYPES['.html']}); return res.end(PAGE); }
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
await mkdir(out, {recursive: true});

async function one(id) {
  const ctx = await browser.newContext({viewport: {width: 1920, height: 1080}});
  const page = await ctx.newPage();
  const faults = [];
  page.on('pageerror', e => faults.push(String(e.message).split('\n')[0]));
  try {
    await page.goto(`${base}/audit.html?id=${encodeURIComponent(id)}&sky=${encodeURIComponent(SKY)}${NO_SONG ? '&nosong' : ''}`, {waitUntil: 'load', timeout: 30000});
    await page.waitForTimeout(WAIT * 1000);
    const seen = await page.evaluate(() => {
      const frame = document.querySelector('iframe[data-id]'), doc = frame?.contentDocument, side = document.querySelector('.jsb-side');
      const visible = n => { for (let p = n; p && p.nodeType === 1; p = p.parentElement) { const c = getComputedStyle(p); if (c.display === 'none' || c.visibility === 'hidden' || Number(c.opacity) < .05) return false; } return true; };
      // The words a person can see: the theme's own, or our weather card.
      const words = [];
      const root = doc ? doc.body : document.querySelector('.jsb-cards');
      const view = doc ? doc.defaultView : window;
      for (const n of root ? root.querySelectorAll('*') : []) {
        if ([...n.childNodes].some(k => k.nodeType === 3 && k.nodeValue.trim())) {
          let ok = true;
          for (let p = n; p && p.nodeType === 1; p = p.parentElement) { const c = view.getComputedStyle(p); if (c.display === 'none' || c.visibility === 'hidden' || Number(c.opacity) < .05) { ok = false; break; } }
          if (ok) words.push(n.textContent);
        }
      }
      const text = words.join(' ').toLowerCase();
      return {scene: document.querySelector('.jsb')?.dataset.scene, days: window.dayNames.filter(d => text.includes(d.toLowerCase())).length, asks: doc?.documentElement.dataset.days === '1', named: doc?.documentElement.dataset.forYou || '',
        at: side?.dataset.at || 'right,top', lines: document.querySelectorAll('.jsb-fy-row').length, panel: side && side.children.length && visible(side),
        errors: [...window.errors, ...(doc?.getElementById('fr-error')?.textContent.trim().split('\n').filter(Boolean) || [])]};
    });
    await page.screenshot({path: join(out, id + '.jpg'), type: 'jpeg', quality: 78});
    const errs = [...faults, ...seen.errors];
    const wrong = seen.scene !== id ? '   NOT SHOWN (the screensaver is on ' + seen.scene + ')' : '';
    console.log(`${id.padEnd(24)} days: ${seen.asks ? 'asked for' : 'NOT USED '}, ${seen.days >= 2 ? 'in the words' : 'not in words'}   for you (${seen.named || 'no place named'}): ${seen.panel ? seen.at + ' ' + seen.lines + ' lines' : 'not shown'}   ${errs.length ? 'ERROR ' + errs.join(' | ') : 'ok'}${wrong}`);
  } catch (e) {
    console.log(`${id.padEnd(24)} FAILED ${String(e.message).split('\n')[0]}`);
  } finally { await ctx.close(); }
}
// Four at a time: a theme with a shader takes a whole core in a hidden Chrome.
const queue = [...ids];
await Promise.all(Array.from({length: 4}, async () => { while (queue.length) await one(queue.shift()); }));
await browser.close();
server.close();
