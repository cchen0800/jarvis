// Poster stills of every screensaver choice. Chris, 2026-10-09: the phone
// remote wears the same picture as the TV's screensaver, and a theme gallery
// shows big previews. This tool makes those pictures.
//
//   node tools/theme_posters.mjs [ids...] [--seconds 6] [--hour 14] [--jobs 3]
//   node tools/theme_posters.mjs --cards [ids...]      the cards (see below)
//
// With no ids it makes every theme in design/screensavers/themes.js (not
// 00-example), the three drawn scenes (flow, aurora, sky) and the three
// Smiski clips (smiski-day, smiski-night, smiski-dark). For each id it
// writes three files to design/screensavers/posters/:
//
//   ID.jpg       1920x1080: the picture as it runs under the TV's home screen
//   ID-tall.jpg  1000x2000: a tall cut for a phone, centred on the focus
//   ID-tile.jpg  640x360: for a gallery
//
// How it works:
// - A small web server on this machine serves the repo, because a theme
//   loads its pictures by relative address. It answers on 127.0.0.1 only.
// - A theme opens in a frame inside a small page, the way tvos/standby.js
//   opens it under the home screen. The page posts {home: true}, so the
//   theme takes its clock and cards away, and {bare: true}, so a city takes
//   its news board away. The tool also hides the dark shade that a theme
//   lays at the head and the foot for the home screen's words.
// - The theme runs in real time for --seconds. Then the browser takes one
//   3840x2160 shot (two screen pixels for each page pixel). A second page
//   cuts and shrinks that shot into the three JPEGs.
// - The tall cut is centred on `focus` when the theme page passes one to
//   Picture({...}). Otherwise the tool looks at the shot and centres the
//   cut where the most is going on (edges, and colour unlike the edges of
//   the picture), with a pull towards the middle. So a moon at the right
//   edge of a dark sky stays in the cut, and a busy city is cut from the
//   middle.
// - The page's clock says --hour o'clock today (14 unless given), so a theme
//   that changes with the hour looks the same whenever the tool runs. Only
//   the date moves; the theme's own timers and frames run in real time.
// - flow, aurora and sky: a page mounts tvos/standby.js, shows the scene,
//   and hides the clock, the cards and the shade.
// - A Smiski clip: ffmpeg takes the frame at 3 seconds. The clip is only
//   1280x720, and a poster is never made larger than its source, so ID.jpg
//   is 1280x720 and ID-tall.jpg is 360x720.
//
// --cards makes each theme's card instead: thumbs/ID.jpg, 640x360, the small
// picture the phone shows on Home's Themes row and on the Settings tiles
// (Chris, 2026-11-03: "make sure all the theme cards line up to what the
// theme is"). A card shows the theme as the TV's screensaver shows it, so it
// is not bare: the page posts {home: false, bare: false}, the theme draws its
// own clock and words from frame.js's sample data, and its shade stays. Only
// the four sample stories and two plain For you lines are added, which
// frame.js leaves empty in a frame until a TV sends them. The same --hour
// and --seconds hold, so a card comes out the same run to run. With no ids
// it makes every theme's card. The shot is 1920x1080, enough for 640.
//
// It prints one line for each id, and a WARN line when a poster looks blank
// or dark, or the theme showed an error, or a file failed to load.
// Nothing here talks to the TVs, the Mini or the P3. Theme 88 loads live
// public pictures from NOAA and Caltrans, as it does on a TV.
//
// It needs Node, ffmpeg (for the Smiski clips) and Playwright. Without a
// Playwright of its own, it uses the copy in ~/.claude/skills/qa/scripts.
import { execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { createReadStream, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, extname, join, normalize, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SAVERS = join(ROOT, 'design/screensavers');
const CARDS = process.argv.includes('--cards');
const OUT = join(SAVERS, CARDS ? 'thumbs' : 'posters');

const args = process.argv.slice(2);
const opt = (name, fallback) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : fallback; };
const SECONDS = Number(opt('--seconds', 6));
const HOUR = Number(opt('--hour', 14));
const JOBS = Math.max(1, Number(opt('--jobs', 3)));
const flagged = new Set(['--seconds', '--hour', '--jobs']);
const asked = args.filter((a, i) => !a.startsWith('--') && !flagged.has(args[i - 1]));

let chromium;
try { ({ chromium } = await import('playwright')); }
catch {
  const qa = join(homedir(), '.claude/skills/qa/scripts/x.js');
  try { ({ chromium } = createRequire(qa)('playwright')); }
  catch { console.error('Playwright is missing. Install it, or the qa skill, first.'); process.exit(2); }
}

// ------------------------------------------------------------ what to make
const SCENES = ['flow', 'aurora', 'sky'];
const CLIPS = ['smiski-day', 'smiski-night', 'smiski-dark'];
function themeIds() {
  const box = {};
  vm.runInNewContext(readFileSync(join(SAVERS, 'themes.js'), 'utf8'), {window: box});
  return (box.THEMES || []).map(t => t.id).filter(id => id !== '00-example');
}
const THEMES = themeIds();
const ids = asked.length ? asked : CARDS ? THEMES : [...THEMES, ...SCENES, ...CLIPS];
for (const id of ids)
  if (!THEMES.includes(id) && !SCENES.includes(id) && !CLIPS.includes(id) && !existsSync(join(SAVERS, id + '.html'))) {
    console.error(`Not a theme, scene or clip: ${id}`);
    process.exit(2);
  }
  // A scene and a clip have no card here: a clip's still is tvos/video/ID.jpg.
  else if (CARDS && (SCENES.includes(id) || CLIPS.includes(id))) {
    console.error(`A card is made for a theme only, not ${id}`);
    process.exit(2);
  }

// The point a tall cut centres on, as a part of the width (0 to 1). A
// picture theme names it as `focus: [x, y]`, a part of the picture or a
// point on the 1920x1080 stage. null: the tool finds it in the shot.
// FOCUS holds the ones where the tool's own choice was wrong (2026-10-09:
// it took the ring over the red sun, the empty paper over the sun, the
// building's shade over the court, and the grass over the mountain).
const FOCUS = {'02-tonhalle-grid': .46, '06-kanso': .78, '84-blue-court': .6, '85-high-pasture': .55};
function focusOf(id) {
  if (id in FOCUS) return FOCUS[id];
  const file = join(SAVERS, id + '.html');
  if (!existsSync(file)) return null;
  const m = /\bfocus\s*:\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*\]/.exec(readFileSync(file, 'utf8'));
  if (!m) return null;
  const x = Number(m[1]);
  return x > 1 ? x / 1920 : x;
}

// The room a theme hears: clear weather, two lights on, and no song and no
// story, so no screen in a picture carries words.
const ROOM = {
  room: 'Bedroom',
  weather: {temp: 68, low: 58, sky: 'Clear', wind: 4},
  music: null,
  lights: [
    {key: 'lamp', name: 'Lamp', on: true, color: '#ffb36b', value: '62%'},
    {key: 'strip', name: 'Strip', on: true, color: '#7aa8ff', value: '40%'},
    {key: 'ceiling', name: 'Ceiling', on: false, value: 'Off'},
  ],
  headline: null,
};
// 13-marquee writes the song into its lines and stops with an error when no
// song plays, so it hears its own sample song. 72-glass-desk paints its big
// glass from the story, and with no story the glass is empty grey, so it
// hears a story (its words stay hidden, in WORDS).
const ROOM_FOR = {
  '13-marquee': {music: {track: 'Midnight City', artist: 'M83', progress: .42}},
  '72-glass-desk': {headline: {source: 'The New York Times', ago: '2 hr ago',
    title: 'Area Man Unsure Whether He Is Watching TV or the TV Is Watching Him'}},
};

// The shades a theme lays down for the home screen's words, and the
// screensaver's own clock, cards and shade.
const THEME_HIDE = '.pic-homeshade,.city-homeshade,.fr-shade,.fr-overlay{display:none!important}';
// Words that a theme keeps in its scene under the home screen. A poster
// leaves them out, because they would be out of date on the phone. Words
// that a theme draws into its picture (the orrery's chart, the title card's
// time, the type themes) stay: they are the picture.
const WORDS = {
  '29-wind-map': '.wm-legend,.wm-here,.wm-coords{display:none!important}',    // the key and "West LA 68°"
  '47-breathe': '.br-word{display:none!important}',                            // "in", "hold", "out"
  '71-painted-sky': '.ps-feed{display:none!important}',                        // the story cards
  '72-glass-desk': '.gd-bar>*,.gd-main .eyebrow,.gd-main h1,.gd-main .tools,'   // the text on the glass, not the glass
    + '.gd-layers .head,.gd-row .tt,.gd-row .ag{visibility:hidden!important}',
  '84-blue-court': '.tc-board{display:none!important}',                        // the score
  '88-live-la': '.ll-card,.ll-home-t{display:none!important}',                 // the road camera's card, the home label
};
const SCENE_HIDE = '.jsb-stage,.jsb-shade,.jsb-night-red,.jsb-night-dim{display:none!important}';

// ------------------------------------------------------------ the pages
const themePage = room => `<!doctype html><meta charset="utf-8"><title>poster</title>
<style>html,body{margin:0;background:#000;overflow:hidden}iframe{position:fixed;inset:0;width:100vw;height:100vh;border:0}</style>
<iframe id="t" scrolling="no"></iframe><script>
const id = new URLSearchParams(location.search).get('id'), f = document.getElementById('t');
const say = () => f.contentWindow.postMessage({room: ${JSON.stringify(room)}, home: true, bare: true, run: true, layout: '', keys: true}, location.origin);
f.addEventListener('load', () => { say(); setTimeout(say, 1000); window.posterReady = true; });
f.src = '/design/screensavers/' + id + '.html';
</script>`;

// A card's page. It posts the frame's own sample data back to the theme,
// with the story list and the For you lines that frame.js leaves empty in a
// frame (a TV sends them). The stories are frame.js's sample stories. The
// For you lines are plain ones: a card shows on a phone a guest may hold.
const CARD_STORIES = [
  {source: 'The New York Times', ago: '2 hr ago', title: 'Area Man Unsure Whether He Is Watching TV or the TV Is Watching Him'},
  {source: 'Reuters', ago: '35 min ago', title: 'Scientists Confirm the Moon Is Still Up There, Doing Fine'},
  {source: 'The Guardian', ago: '1 hr ago', title: 'City Council Votes to Make Tuesdays Slightly Longer'},
  {source: 'Bloomberg', ago: '3 hr ago', title: 'Markets Rally After Someone Finally Says the Quiet Part Out Loud'},
];
const CARD_FOR_YOU = [
  {kind: 'idea', title: 'Bins go out tonight', body: 'Collection is early tomorrow.'},
  {kind: 'reminder', title: 'Plants need water', body: 'Last watered on Friday.'},
];
const cardPage = `<!doctype html><meta charset="utf-8"><title>card</title>
<style>html,body{margin:0;background:#000;overflow:hidden}iframe{position:fixed;inset:0;width:100vw;height:100vh;border:0}</style>
<iframe id="t" scrolling="no"></iframe><script>
const id = new URLSearchParams(location.search).get('id'), f = document.getElementById('t');
const say = () => {
  const F = f.contentWindow.Frame, msg = {home: false, bare: false, run: true, layout: '', keys: true};
  if (F && F.data) msg.room = {...JSON.parse(JSON.stringify(F.data)), room: 'Bedroom',
    headline: ${JSON.stringify(CARD_STORIES[0])}, headlines: ${JSON.stringify(CARD_STORIES)}, forYou: ${JSON.stringify(CARD_FOR_YOU)}};
  f.contentWindow.postMessage(msg, location.origin);
};
f.addEventListener('load', () => { say(); setTimeout(say, 1000); window.posterReady = true; });
f.src = '/design/screensavers/' + id + '.html';
</script>`;

const scenePage = `<!doctype html><meta charset="utf-8"><title>poster</title>
<link rel="stylesheet" href="/tvos/standby.css"><style>html,body{margin:0;background:#000;overflow:hidden}${SCENE_HIDE}</style>
<body><script src="/tvos/standby.js"></script><script>
const saver = JarvisStandby.mount({});
saver.update({room: 'Bedroom', weather: {temp: 68, low: 58, sky: 'clear'}, lights: [], headlines: []});
saver.show({scene: new URLSearchParams(location.search).get('scene')});
window.posterReady = true;
</script></body>`;

const blankPage = '<!doctype html><meta charset="utf-8"><title>encoder</title><body></body>';

// Sets the page's clock to HOUR o'clock today. Timers, frames and
// performance.now() stay real.
const shiftClock = hour => {
  const Real = Date, realNow = Real.now.bind(Real), n = new Real();
  const off = new Real(n.getFullYear(), n.getMonth(), n.getDate(), hour, 0, 0).getTime() - realNow();
  Real.now = () => realNow() + off;
  window.Date = new Proxy(Real, {
    construct: (t, a, nt) => Reflect.construct(t, a.length ? a : [realNow() + off], nt),
    apply: () => new Real(realNow() + off).toString(),
  });
};

// ------------------------------------------------------------ the server
const TYPES = {
  '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.png': 'image/png', '.webp': 'image/webp', '.gif': 'image/gif', '.svg': 'image/svg+xml', '.mp4': 'video/mp4',
  '.webm': 'video/webm', '.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf', '.wasm': 'application/wasm',
  '.txt': 'text/plain; charset=utf-8', '.glb': 'model/gltf-binary', '.bin': 'application/octet-stream',
};
const blobs = new Map();
let blobCount = 0;
const keep = (buf, type) => { const key = String(++blobCount); blobs.set(key, {buf, type}); return key; };

const server = createServer((req, res) => {
  const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const send = (body, type) => res.writeHead(200, {'Content-Type': type, 'Cache-Control': 'no-store'}).end(body);
  if (path === '/__posters/theme.html') {
    const id = new URL(req.url, 'http://x').searchParams.get('id') || '';
    return send(themePage({...ROOM, ...(ROOM_FOR[id] || {})}), TYPES['.html']);
  }
  if (path === '/__posters/card.html') return send(cardPage, TYPES['.html']);
  if (path === '/__posters/scene.html') return send(scenePage, TYPES['.html']);
  if (path === '/__posters/blank.html') return send(blankPage, TYPES['.html']);
  if (path.startsWith('/__posters/blob/')) {
    const b = blobs.get(path.slice(16));
    return b ? send(b.buf, b.type) : res.writeHead(404).end();
  }
  // The bedroom serves the themes beside standby.js, at /tvos/themes/.
  const rel = path.startsWith('/tvos/themes/') ? 'design/screensavers/' + path.slice(13) : path.slice(1);
  const file = normalize(join(ROOT, rel));
  if (!file.startsWith(ROOT + sep) || !existsSync(file) || !statSync(file).isFile()) return res.writeHead(404).end();
  const size = statSync(file).size, type = TYPES[extname(file).toLowerCase()] || 'application/octet-stream';
  const m = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
  if (!m) {
    res.writeHead(200, {'Content-Type': type, 'Content-Length': size, 'Accept-Ranges': 'bytes'});
    return createReadStream(file).pipe(res);
  }
  const start = m[1] ? Number(m[1]) : 0, end = m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
  res.writeHead(206, {'Content-Type': type, 'Content-Length': end - start + 1, 'Accept-Ranges': 'bytes',
    'Content-Range': `bytes ${start}-${end}/${size}`});
  createReadStream(file, {start, end}).pipe(res);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const BASE = `http://127.0.0.1:${server.address().port}`;

// ------------------------------------------------------------ the browser
// The Metal flags give WebGL the laptop's own graphics chip. Without them a
// shader theme draws in software, slowly.
let browser;
try {
  browser = await chromium.launch({args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist',
    '--autoplay-policy=no-user-gesture-required', '--hide-scrollbars']});
} catch (e) {
  console.error('Playwright has no browser to start: ' + String(e.message).split('\n')[0]);
  process.exit(2);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Cuts and shrinks one picture into the three posters, in a page of its
// own, and measures the tile so a blank poster can be named. A card is the
// tile alone.
async function encode(encoder, src, focus, card = false) {
  return encoder.evaluate(async ({src, focus, card}) => {
    const img = new Image();
    img.src = src;
    await img.decode();
    const W = img.naturalWidth, H = img.naturalHeight;
    const draw = (from, sx, sy, sw, sh, w, h) => {
      const c = document.createElement('canvas');
      c.width = w; c.height = h;
      const g = c.getContext('2d', {willReadFrequently: true});
      g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
      g.drawImage(from, sx, sy, sw, sh, 0, 0, w, h);
      return c;
    };
    const fw = Math.min(1920, W), fh = Math.round(fw * H / W);
    const full = draw(img, 0, 0, W, H, fw, fh);
    // No focus given: score each column of a small copy by its edges and
    // by how far its colour is from the picture's border, then take the
    // window of columns that scores most, a window in the middle counting
    // up to half again as much as one at the side.
    if (focus === null && !card) {
      const sw = 192, sh = 108, small = draw(img, 0, 0, W, H, sw, sh);
      const d = small.getContext('2d').getImageData(0, 0, sw, sh).data;
      const L = new Float32Array(sw * sh);
      for (let i = 0; i < sw * sh; i++) L[i] = .2126 * d[i * 4] + .7152 * d[i * 4 + 1] + .0722 * d[i * 4 + 2];
      let edge = 0, count = 0;
      for (let x = 0; x < sw; x++) { edge += L[x] + L[(sh - 1) * sw + x]; count += 2; }
      for (let y = 0; y < sh; y++) { edge += L[y * sw] + L[y * sw + sw - 1]; count += 2; }
      const bg = edge / count, col = new Float32Array(sw);
      for (let y = 0; y < sh - 1; y++) for (let x = 0; x < sw - 1; x++) {
        const i = y * sw + x;
        col[x] += Math.abs(L[i] - bg) * .5 + Math.abs(L[i + 1] - L[i]) + Math.abs(L[i + sw] - L[i]);
      }
      const win = Math.round(sw * (H / 2) / W);
      let best = -1;
      focus = .5;
      for (let x0 = 0; x0 + win <= sw; x0++) {
        let sum = 0;
        for (let x = x0; x < x0 + win; x++) sum += col[x];
        const c = (x0 + win / 2) / sw, score = sum * (1.5 - Math.abs(c - .5));
        if (score > best) { best = score; focus = c; }
      }
    }
    const cw = Math.round(H / 2), cx = Math.max(0, Math.min(W - cw, Math.round((focus ?? .5) * W - cw / 2)));
    const tw = Math.min(1000, cw);
    const tall = card ? null : draw(img, cx, 0, cw, H, tw, tw * 2);
    const tile = draw(full, 0, 0, fw, fh, 640, 360);
    const px = tile.getContext('2d').getImageData(0, 0, 640, 360).data;
    let sum = 0, sq = 0;
    for (let i = 0; i < px.length; i += 4) {
      const y = .2126 * px[i] + .7152 * px[i + 1] + .0722 * px[i + 2];
      sum += y; sq += y * y;
    }
    const n = px.length / 4, mean = sum / n;
    const jpeg = (c, q) => new Promise(r => c.toBlob(b => {
      const fr = new FileReader();
      fr.onload = () => r(String(fr.result).split(',')[1]);
      fr.readAsDataURL(b);
    }, 'image/jpeg', q));
    const measured = {size: [W, H], cut: cx, focus, mean, spread: Math.sqrt(Math.max(0, sq / n - mean * mean))};
    if (card) return {...measured, tile: await jpeg(tile, .72)};
    return {...measured, full: await jpeg(full, .72), tall: await jpeg(tall, .70), tile: await jpeg(tile, .72)};
  }, {src, focus, card});
}

// Opens a theme or a scene, lets it run, and returns a 3840x2160 PNG (a
// card: 1920x1080) and what went wrong on the way.
async function shoot(kind, id) {
  const ctx = await browser.newContext({viewport: {width: 1920, height: 1080}, deviceScaleFactor: CARDS ? 1 : 2});
  await ctx.addInitScript(shiftClock, HOUR);
  const page = await ctx.newPage();
  const problems = [];
  page.on('pageerror', e => problems.push('error: ' + String(e.message).split('\n')[0]));
  page.on('response', r => { if (r.status() >= 400 && !r.url().endsWith('/favicon.ico')) problems.push(`HTTP ${r.status()}: ${r.url().replace(BASE, '')}`); });
  page.on('requestfailed', r => { if (!/ERR_ABORTED/.test(r.failure()?.errorText || '')) problems.push(`failed: ${r.url().replace(BASE, '')}`); });
  try {
    const url = kind === 'scene' ? `${BASE}/__posters/scene.html?scene=${id}`
      : `${BASE}/__posters/${CARDS ? 'card' : 'theme'}.html?id=${encodeURIComponent(id)}`;
    await page.goto(url, {waitUntil: 'load', timeout: 60000});
    await page.waitForFunction(() => window.posterReady === true, null, {timeout: 60000});
    let theme = null;
    if (kind === 'theme') {
      theme = page.frames().find(f => f.url().includes('/design/screensavers/' + id + '.html'));
      if (!theme) throw new Error('the theme frame did not open');
      // A card keeps the theme's words and shade: they are what it shows.
      if (!CARDS) await theme.addStyleTag({content: THEME_HIDE + (WORDS[id] || '')});
    }
    await sleep(SECONDS * 1000);
    // A picture still on its way is waited for, a little.
    await page.waitForLoadState('networkidle', {timeout: 8000}).catch(() => {});
    if (theme) {
      const said = await theme.evaluate(() => document.getElementById('fr-error')?.textContent || '').catch(() => '');
      if (said.trim()) problems.push('theme error: ' + said.trim().split('\n')[0]);
    }
    const png = await page.screenshot({type: 'png', timeout: 60000});
    return {png, problems};
  } finally {
    await ctx.close();
  }
}

// The frame at 3 seconds of a Smiski clip, as a PNG.
function clipFrame(id) {
  const clip = join(ROOT, 'tvos/video', id + '.mp4');
  return execFileSync('ffmpeg', ['-v', 'error', '-ss', '3', '-i', clip, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'],
    {maxBuffer: 64 * 1024 * 1024});
}

mkdirSync(OUT, {recursive: true});
const kindOf = id => SCENES.includes(id) ? 'scene' : CLIPS.includes(id) ? 'clip' : 'theme';
let warned = 0;

async function make(id, encoder) {
  const kind = kindOf(id), began = Date.now();
  let png, problems = [];
  if (kind === 'clip') png = clipFrame(id);
  else ({png, problems} = await shoot(kind, id));
  const key = keep(png, 'image/png');
  const out = await encode(encoder, `${BASE}/__posters/blob/${key}`, focusOf(id), CARDS).finally(() => blobs.delete(key));
  const files = CARDS ? {[id + '.jpg']: out.tile}
    : {[id + '.jpg']: out.full, [id + '-tall.jpg']: out.tall, [id + '-tile.jpg']: out.tile};
  let bytes = 0;
  for (const [name, b64] of Object.entries(files)) {
    const buf = Buffer.from(b64, 'base64');
    writeFileSync(join(OUT, name), buf);
    bytes += buf.length;
  }
  // Headless Chrome stalls now and then, for every page at once (2026-11-03:
  // five times in about 180 shots, for 5 to 15 minutes each, on a busy
  // laptop with its screen locked). The theme then ran that much longer, so
  // its picture is not the one a run makes.
  if (kind !== 'clip' && Date.now() - began > (SECONDS + 60) * 1000) problems.push('the browser stalled: make this one again');
  if (out.spread < 4) problems.push(`looks blank (brightness ${out.mean.toFixed(0)}, spread ${out.spread.toFixed(1)})`);
  else if (out.mean < 12) problems.push(`looks very dark (brightness ${out.mean.toFixed(0)} of 255)`);
  const secs = ((Date.now() - began) / 1000).toFixed(1);
  console.log(`${id.padEnd(22)} ${out.size.join('x').padEnd(10)} ${(bytes / 1024).toFixed(0).padStart(5)} KB  `
    + (CARDS ? `brightness ${out.mean.toFixed(0)}  ` : `tall at ${out.focus.toFixed(2)}${focusOf(id) === null ? ' (found)' : ''}  `)
    + `${secs}s`);
  for (const p of [...new Set(problems)].slice(0, 6)) { warned++; console.log(`  WARN ${id}: ${p}`); }
}

// A few at once: each worker has its own page to cut pictures in.
const queue = [...ids];
async function worker() {
  const ctx = await browser.newContext({viewport: {width: 800, height: 600}});
  const encoder = await ctx.newPage();
  await encoder.goto(BASE + '/__posters/blank.html');
  for (let id; (id = queue.shift());) {
    try { await make(id, encoder); }
    catch (e) { warned++; console.log(`  FAIL ${id}: ${String(e.message).split('\n')[0]}`); }
  }
  await ctx.close();
}
console.log(`Making ${ids.length} ${CARDS ? 'cards' : 'posters'}, ${SECONDS} s each, the clock at ${HOUR}:00, into ${OUT.replace(ROOT + sep, '')}/`);
await Promise.all(Array.from({length: Math.min(JOBS, ids.length)}, worker));
await browser.close();
server.close();
console.log(warned ? `${warned} warning(s).` : 'No warnings.');
