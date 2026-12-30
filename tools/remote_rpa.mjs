// The phone remote, used by a robot. Chris, 2026-10-02: a video app opens on
// the pointer, and the playback buttons show only while a video plays; "use
// RPA to guarantee UX QA". Two parts:
//
//   tv     The TV's own check (tvos/media.js): is a video on, or is the app on
//          its menus? It runs on test pages: a film, a paused film, a trailer
//          on a menu, a looping background, a small player, a live preview,
//          and pages that pass for YouTube and Netflix. With --live it also
//          runs on the real YouTube and on a public Netflix page.
//   phone  Real taps on the remote (web/remote.html) in a phone-sized browser,
//          against tools/remote_preview.py, so nothing real moves. It opens
//          apps, starts and leaves videos, reloads, and checks which face is up
//          at each step, and how long the face takes to follow the TV.
//
//   real   With --real URL, the same taps on the phone page of a real room
//          server with the real TV app behind it. tools/remote_real.py starts
//          both and runs this; "YouTube" there is a test menu and a silent film.
//
//   node tools/remote_rpa.mjs [--only tv|phone|saver|games|slips|wake|wake-light|wake-dark] [--live] [--shots DIR] [--media FILE] [--css FILE] [--js FILE]
//   node tools/remote_rpa.mjs --real URL [--shots DIR]
//
// --media runs the TV part on another copy of media.js, such as the last
// commit's (git show HEAD:tvos/media.js > old.js), to see what changed.
// --css does the same for the phone page's styles (web/remote.css), and
// --js for its script (web/remote.js), to see that a check fails without a fix.
//
// It needs Node, ffmpeg (for the test videos) and Playwright. Without a
// Playwright of its own, it uses the copy in ~/.claude/skills/qa/scripts.
// It exits 1 when a check fails, and 2 when this machine cannot run it.
import { spawn, execFileSync } from 'node:child_process';
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, statSync, createReadStream } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined; };
const ONLY = opt('--only') || '';
const LIVE = args.includes('--live');
const SHOTS = opt('--shots') || '';
const PORT = Number(opt('--port') || 18149);
const REAL = opt('--real') || '';
const CSS = opt('--css') || '';
const JS = opt('--js') || '';
const KEYS = opt('--keys') || '';      // where remote_real.py says which keys its pretend TV got
const SELECTED = opt('--selected') || '';   // and what its TV app's page has selected
if (SHOTS) mkdirSync(SHOTS, {recursive: true});

let chromium;
try { ({ chromium } = await import('playwright')); }
catch {
  const qa = join(homedir(), '.claude/skills/qa/scripts/x.js');
  try { ({ chromium } = createRequire(qa)('playwright')); }
  catch { console.error('Playwright is missing. Install it, or the qa skill, first.'); process.exit(2); }
}

// Exit 2 means "this machine cannot run the robot", not "a check failed".
const launch = async options => {
  try { return await chromium.launch(options); }
  catch { /* no browser of Playwright's own: the Chrome on this Mac, as the other tools use */ }
  try { return await chromium.launch({...options, channel: 'chrome'}); }
  catch (e) { console.error('Playwright has no browser to start: ' + String(e.message).split('\n')[0]); process.exit(2); }
};
const need = (tool, flag) => {
  try { execFileSync(tool, [flag], {stdio: 'ignore'}); }
  catch { console.error(tool + ' is missing.'); process.exit(2); }
};

let failed = 0;
const ok = (good, what, extra = '') => {
  if (!good) failed++;
  console.log(`${good ? 'ok  ' : 'FAIL'}  ${what}${extra ? '  (' + extra + ')' : ''}`);
};
const sleep = ms => new Promise(r => setTimeout(r, ms));
const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36';
const MEDIA = readFileSync(opt('--media') || join(ROOT, 'tvos/media.js'), 'utf8').trim();
const media = (page, verb = 'status') => page.evaluate(code => (0, eval)(code), `(\n${MEDIA}\n)(${JSON.stringify(verb)}, {})`);

// ------------------------------------------------------------------ tv part
// Two quiet test videos, made once: a 5-minute film and a 1-minute trailer.
function videos() {
  const dir = mkdtempSync(join(tmpdir(), 'remote-rpa-'));
  for (const [name, seconds] of [['film', 300], ['trailer', 60]])
    execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', `color=c=0x203040:s=64x36:r=2:d=${seconds}`,
      '-c:v', 'libvpx', '-b:v', '20k', join(dir, name + '.webm')]);
  return dir;
}
// Serves the videos with byte ranges, so a page can jump into the film.
function videoServer(dir) {
  const srv = createServer((req, res) => {
    const file = join(dir, req.url.split('?')[0].replace(/^\/+/, ''));
    if (!/\.webm$/.test(file) || !existsSync(file)) { res.writeHead(404).end(); return; }
    const size = statSync(file).size, m = /bytes=(\d*)-(\d*)/.exec(req.headers.range || '');
    if (!m) { res.writeHead(200, {'Content-Type': 'video/webm', 'Content-Length': size, 'Accept-Ranges': 'bytes'}); createReadStream(file).pipe(res); return; }
    const start = m[1] ? Number(m[1]) : 0, end = m[2] ? Number(m[2]) : size - 1;
    res.writeHead(206, {'Content-Type': 'video/webm', 'Content-Length': end - start + 1, 'Accept-Ranges': 'bytes',
      'Content-Range': `bytes ${start}-${end}/${size}`});
    createReadStream(file, {start, end}).pipe(res);
  });
  return new Promise(r => srv.listen(0, '127.0.0.1', () => r(srv)));
}

// A test page. `video` is the tag; `after` runs once the video can play and
// then sets window.ready. A page with no video is ready at once.
function testPage({video = '', more = '', after = ''}) {
  return `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#111;color:#ccc;font:16px system-ui}
    .rows{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;padding:24px}.rows i{height:140px;background:#333;border-radius:8px}</style>
    ${video}${more}<script>
    const v = document.querySelector('video');
    const done = async () => { try { ${after} } catch (e) { console.log(e); } window.ready = true; };
    if (!v) window.ready = true;
    else if (v.readyState > 0) done(); else v.addEventListener('loadedmetadata', done, {once: true});
    </script>`;
}
const ROWS = `<div class="rows">${'<i></i>'.repeat(30)}</div>`;
const FULL = 'position:fixed;inset:0;width:100vw;height:100vh;object-fit:contain;background:#000';
// A live picture: a canvas streamed into the video, so it has no end.
const live = muted => testPage({more: `<canvas width="64" height="36" style="display:none"></canvas>
  <video autoplay playsinline ${muted ? 'muted' : ''} style="${FULL}"></video><script>
  const c = document.querySelector('canvas'), g = c.getContext('2d');
  setInterval(() => { g.fillStyle = '#' + (Math.random() * 0xffffff | 0).toString(16).padStart(6, '0'); g.fillRect(0, 0, 64, 36); }, 100);
  const lv = document.querySelector('video'); lv.srcObject = c.captureStream(10);
  lv.addEventListener('loadedmetadata', () => { window.ready = true; }, {once: true});
  </script>`});

// One screen, the way a thumb gets there (2026-12-18): Lights has its own
// key, and the screen key steps through TV, TJ and Settings one tap at a
// time. A laptop shows the screens as a row instead.
async function goScreen(page, tab) {
  const at = () => page.evaluate(() => document.body.dataset.open);
  if (tab === 'lights') { if (await at() !== 'lights') await page.tap('#lights-key'); return; }
  if (!(await page.locator('#mode-key').isVisible())) { await page.tap(`[data-tab="${tab}"]`); return; }
  for (let i = 0; i < 4 && await at() !== tab; i++) { await page.tap('#mode-key'); await new Promise(r => setTimeout(r, 120)); }
}

async function tvPart() {
  console.log('\n== the TV: is a video on, or is the app on its menus? (tvos/media.js)');
  need('ffmpeg', '-version');
  const browser = await launch({args: ['--autoplay-policy=no-user-gesture-required']});
  const dir = videos(), srv = await videoServer(dir), base = `http://127.0.0.1:${srv.address().port}`;
  const ctx = await browser.newContext({viewport: {width: 1280, height: 720}, userAgent: UA});
  // Pages that pass for YouTube and Netflix: their addresses are what count.
  const fake = new Map();
  for (const host of ['https://www.youtube.com/**', 'https://www.netflix.com/**'])
    await ctx.route(host, route => {
      const u = new URL(route.request().url());
      if (u.pathname.startsWith('/__rpa/')) return route.fulfill({path: join(dir, u.pathname.slice(7)), contentType: 'video/webm'});
      return route.fulfill({contentType: 'text/html', body: fake.get(u.origin + u.pathname) || testPage({})});
    });
  const cases = [
    // [what, address, page, a video is on?]
    ['a film that fills the screen', '/film', testPage({video: `<video src="${base}/film.webm" autoplay style="${FULL}"></video>`}), true],
    ['the same film, paused at 1:40', '/paused', testPage({video: `<video src="${base}/film.webm" autoplay style="${FULL}"></video>`,
      after: `v.currentTime = 100; await new Promise(r => v.addEventListener('seeked', r, {once: true})); v.pause();`}), true],
    ['a long video in a player beside the page', '/inline', testPage({video: `<video src="${base}/film.webm" autoplay style="display:block;width:62vw;height:60vh;margin:24px"></video>`, more: ROWS}), true],
    ['a live channel with its sound on', '/live', live(false), true],
    ['a menu with no video', '/menu', testPage({more: ROWS}), false],
    ['a 1-minute trailer with sound at the top of a menu', '/trailer', testPage({video: `<video src="${base}/trailer.webm" autoplay style="display:block;width:100vw;height:60vh;object-fit:cover"></video>`, more: ROWS}), false],
    ['a looping background, full screen', '/loop', testPage({video: `<video src="${base}/film.webm" autoplay muted loop style="${FULL}"></video>`, more: ROWS}), false],
    ['a long video in a small corner player', '/corner', testPage({video: `<video src="${base}/film.webm" autoplay style="position:fixed;right:16px;bottom:16px;width:20vw;height:20vh"></video>`, more: ROWS}), false],
    ['a live preview with no sound', '/live-muted', live(true), false],
    ['a film scrolled almost out of sight', '/scrolled', testPage({video: `<video src="${base}/film.webm" autoplay style="display:block;width:100vw;height:100vh"></video>`,
      more: ROWS + ROWS, after: `scrollTo(0, innerHeight * 0.93);`}), false],
    ['Netflix home, its trailer full screen with sound', 'https://www.netflix.com/browse', testPage({video: `<video src="/__rpa/film.webm" autoplay style="${FULL}"></video>`, more: ROWS}), false],
    ['Netflix, a title page with its trailer', 'https://www.netflix.com/title/80100172', testPage({video: `<video src="/__rpa/trailer.webm" autoplay style="width:60vw;height:60vh"></video>`}), false],
    ['Netflix, the player', 'https://www.netflix.com/watch/80100172', testPage({video: `<video src="/__rpa/film.webm" autoplay style="${FULL}"></video>`}), true],
    ['YouTube home, a video still going in a small player', 'https://www.youtube.com/', testPage({video: `<video src="/__rpa/film.webm" autoplay style="position:fixed;right:16px;bottom:16px;width:24vw;height:24vh"></video>`, more: ROWS}), false],
    ['YouTube, a channel page with its trailer', 'https://www.youtube.com/@blender', testPage({video: `<video src="/__rpa/film.webm" autoplay style="display:block;width:70vw;height:60vh"></video>`, more: ROWS}), false],
    ['YouTube, a 1-minute video on its watch page', 'https://www.youtube.com/watch?v=aqz-KE-bpKQ', testPage({video: `<video src="/__rpa/trailer.webm" autoplay style="width:66vw;height:66vh"></video>`}), true],
    ['YouTube, a Short', 'https://www.youtube.com/shorts/abc123', testPage({video: `<video src="/__rpa/trailer.webm" autoplay loop style="height:100vh"></video>`}), true],
    ['YouTube TV page, watching', 'https://www.youtube.com/tv#/watch?v=aqz-KE-bpKQ', testPage({video: `<video src="/__rpa/film.webm" autoplay style="${FULL}"></video>`}), true],
    ['YouTube TV page, its menus', 'https://www.youtube.com/tv#/', testPage({video: `<video src="/__rpa/film.webm" autoplay style="width:30vw;height:30vh"></video>`}), false],
  ];
  const page = await ctx.newPage();
  for (const [what, where, html, want] of cases) {
    let url = where.startsWith('http') ? where : base + where;
    if (!where.startsWith('http')) await ctx.route(url, r => r.fulfill({contentType: 'text/html', body: html}));
    else { const u = new URL(where); fake.set(u.origin + u.pathname, html); }
    await page.goto('about:blank');      // a fresh page, even when only the # changes
    await page.goto(url);
    try { await page.waitForFunction(() => window.ready === true, null, {timeout: 8000}); }
    catch { ok(false, what, 'the page never got ready'); continue; }
    const got = await media(page);
    ok(Boolean(got.found) === want, what, `${want ? 'on' : 'menu'}; read ${got.found ? 'on' : 'menu'}`);
  }
  // A voice "pause" on a menu still stops what plays there.
  await page.goto('https://www.youtube.com/');
  await page.waitForFunction(() => window.ready === true, null, {timeout: 8000}).catch(() => {});
  const paused = await media(page, 'pause');
  ok(paused.ok === true && await page.evaluate(() => document.querySelector('video').paused), 'a pause on a menu still stops its video');
  await browser.close(); srv.close();
}

// The real sites, read-only: YouTube's home and watch page, and a Netflix
// page anyone can open without signing in.
async function livePart() {
  console.log('\n== the real sites (--live)');
  const browser = await launch({args: ['--autoplay-policy=no-user-gesture-required']});
  const ctx = await browser.newContext({viewport: {width: 1280, height: 720}, userAgent: UA, locale: 'en-US'});
  const page = await ctx.newPage();
  const tryGo = async url => { try { await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 20000}); return true; } catch { return false; } };
  if (await tryGo('https://www.youtube.com/')) {
    await page.waitForSelector('ytd-rich-item-renderer, ytd-browse', {timeout: 15000}).catch(() => {});
    await sleep(3000);
    const thumb = page.locator('ytd-rich-item-renderer a#thumbnail').first();
    if (await thumb.count()) { await thumb.hover().catch(() => {}); await sleep(3500); }
    const home = await media(page);
    const videos = await page.evaluate(() => document.querySelectorAll('video').length);
    ok(!home.found, 'YouTube home is a menu', `${videos} video element(s) on the page`);
  } else console.log('skip  YouTube did not load');
  if (await tryGo('https://www.youtube.com/watch?v=aqz-KE-bpKQ')) {
    const loaded = await page.waitForFunction(() => { const v = document.querySelector('#movie_player video'); return v && v.readyState > 0; },
      null, {timeout: 20000}).then(() => true, () => false);
    const on = await media(page);
    ok(loaded && on.found === true, 'YouTube watch page: a video is on', on.title || '');
    await media(page, 'pause'); await sleep(800);
    const still = await media(page);
    ok(still.found === true && still.paused === true, 'YouTube, paused: still on, so Play shows');
    const logo = page.locator('a#logo').first();
    if (await logo.count()) {
      await logo.click().catch(() => {});
      await page.waitForURL(u => new URL(u).pathname === '/', {timeout: 10000}).catch(() => {});
      await sleep(2500);
      const back = await media(page);
      ok(!back.found, 'YouTube, back home from a video: a menu again', new URL(page.url()).pathname);
    }
  } else console.log('skip  the YouTube watch page did not load');
  if (await tryGo('https://www.netflix.com/title/80100172')) {
    await sleep(5000);
    const title = await media(page);
    ok(!title.found, 'Netflix title page is a menu', `${await page.evaluate(() => document.querySelectorAll('video').length)} video element(s)`);
  } else console.log('skip  Netflix did not load');
  await browser.close();
}

// ------------------------------------------------------------- phone part
async function preview() {
  const proc = spawn(join(ROOT, '.venv/bin/python'), ['-u', 'tools/remote_preview.py', String(PORT)], {cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe']});
  let log = '';
  proc.stdout.on('data', d => { log += d; });
  proc.stderr.on('data', d => { log += d; });
  for (let i = 0; i < 100 && !/remote preview:/.test(log); i++) await sleep(100);
  if (!/remote preview:/.test(log)) { proc.kill(); throw new Error('The preview did not start:\n' + log); }
  return proc;
}

// The face once it holds still. The phone learns the bedroom TV's power a
// moment after its first paint, so Home can show for an instant before "TV
// is off". A robot that taps in that instant taps a face that is leaving
// (2026-10-03: the run stopped at its first tap, one time in two).
async function settledFace(state, ms = 10000, still = 900) {
  let last = '', since = Date.now();
  for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(50)) {
    const up = (await state()).up;
    if (up !== last) { last = up; since = Date.now(); }
    else if (up && Date.now() - since >= still) break;
  }
  return last;
}

// While the TV sleeps the phone is the theme's picture, "Double tap to
// wake" and the bar (Chris, 2026-11-06: "Bring back the tab to wake and
// just add a feature that allows me to use the menu bar at the bottom
// still"). The robot wakes it the way he would: a double tap on the
// picture. Two taps 0.12 s apart, above the bar: by touch, or by two
// clicks on a page with no touch. It reads the TV's own face
// (body[data-face]) and waits for the TV to be home.
async function doubleTap(page) {
  const b = await page.locator('#rest').boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height * .45;
  try { await page.touchscreen.tap(x, y); await sleep(120); await page.touchscreen.tap(x, y); }
  catch { await page.mouse.click(x, y); await sleep(120); await page.mouse.click(x, y); }
}
const tvFace = page => page.evaluate(() => document.body.dataset.face);
async function wakeUp(page) {
  const f = await settledFace(async () => ({up: await tvFace(page)}));
  if (f === 'off' || f === 'screensaver') await doubleTap(page);
  else return f;
  for (const t0 = Date.now(); Date.now() - t0 < 12000 && await tvFace(page) !== 'home';) await sleep(80);
  return f;
}

// The volume slider, worked by one finger: down on the dock's volume key, a
// slide up or down by `dy` px, and up. Answers what the phone showed and how
// long the slider took to appear after the finger landed.
async function slideVolume(page, touch, dy, {lift = true} = {}) {
  const b = await page.locator('#vol-key').boundingBox();
  const x = b.x + b.width / 2, y = b.y + b.height / 2;
  const t0 = Date.now();
  await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y}]});
  await page.waitForFunction(() => !document.querySelector('#vol-pop').hidden, null, {timeout: 2000});
  const shownIn = Date.now() - t0;
  const before = await page.locator('#vol-num').textContent();
  const steps = Math.max(1, Math.round(Math.abs(dy) / 6));
  for (let i = 1; i <= steps; i++) {
    await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x, y: y - dy * i / steps}]});
    await sleep(16);
  }
  // Two frames, so the page has taken the last move before its number is
  // read. Read at once, a busy page showed the move before (2026-10-04: the
  // phone read 39 and then sent 42, and three checks failed for it).
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  const during = await page.locator('#vol-num').textContent();
  if (lift) await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
  return {shownIn, before, during, x, y: y - dy};
}
const volumeUp = page => page.evaluate(() => !document.querySelector('#vol-pop').hidden);
// Where a level sits on the slider's track: the page's own table (VOL_CURVE),
// read from its code so the two cannot drift. 0 to 30 has most of the track.
const VOL_CURVE = JSON.parse(readFileSync(join(ROOT, 'web/remote.js'), 'utf8').match(/const VOL_CURVE = (\[\[.*?\]\]);/)[1].replace(/ \./g, ' 0.'));
function volAlong(x, from, to) {
  const last = VOL_CURVE.length - 1;
  x = Math.max(VOL_CURVE[0][from], Math.min(VOL_CURVE[last][from], x));
  for (let i = 1; i <= last; i++) {
    const a = VOL_CURVE[i - 1], b = VOL_CURVE[i];
    if (x <= b[from]) return a[to] + (x - a[from]) / (b[from] - a[from]) * (b[to] - a[to]);
  }
  return VOL_CURVE[last][to];
}
// The level a slide of `px` ends on, from `level`, on the 184 px track.
const slidTo = (level, px) => Math.round(volAlong(volAlong(level, 0, 1) + px / 184, 1, 0));
// One touch on plus or minus, held for `ms`.
async function pressVolume(page, touch, id, ms = 60) {
  const b = await page.locator(id).boundingBox();
  await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x: b.x + b.width / 2, y: b.y + b.height / 2}]});
  await sleep(ms);
  await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
  await page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  return Number(await page.locator('#vol-num').textContent());
}
// One touch on a part of the page that is no button, so it presses nothing.
// A finger counts as the button beside it: Chrome gives a tap 2 px left of
// an app tile to the tile, as a phone does, so no button may be within 24 px.
// Back: two quick presses on Home (Chris, 2026-12-04). The Back key is
// hidden; the phone counts a second press within 300 ms as Back.
async function homeTwice(page) {
  await page.evaluate(async () => {
    const b = document.querySelector('#home-key'), r = b.getBoundingClientRect();
    const at = {bubbles: true, pointerId: 43, button: 0, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2};
    for (let i = 0; i < 2; i++) {
      b.dispatchEvent(new PointerEvent('pointerdown', at));
      b.dispatchEvent(new PointerEvent('pointerup', at));
      await new Promise(done => setTimeout(done, 90));
    }
  });
}

async function tapBlank(page) {
  const at = await page.evaluate(() => {
    const blank = (x, y) => {
      if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return true;
      const n = document.elementFromPoint(x, y);
      return n && !n.closest('button, a, input, label, #vol-pop, #pad, .wheel');
    };
    const clear = (x, y) => [[0, 0], [-24, 0], [24, 0], [0, -24], [0, 24]].every(([dx, dy]) => blank(x + dx, y + dy));
    for (let y = 700; y > 60; y -= 12) for (const x of [14, 195, 376]) if (clear(x, y)) return [x, y];
    return [4, 4];
  });
  await page.touchscreen.tap(at[0], at[1]);
}

// Home moves up and down only. Chris, 2026-10-03: "the apps on the remote are
// not locked so the whole screen moves when i try to browse apps". The rows
// on Home were 16 px wider than Home, so a finger across the apps moved the
// whole list sideways. One finger goes across the apps here, then across the
// row of buttons under them, which must still slide by itself.
async function homeStaysPut(page, touch, state) {
  const home = () => page.evaluate(() => {
    const f = document.querySelector('.face-home'), more = document.querySelector('#home-chips');
    return {left: f.scrollLeft, wider: f.scrollWidth - f.clientWidth, apps: Math.round(document.querySelector('#apps').getBoundingClientRect().left),
      more: more.scrollLeft, moreRoom: more.scrollWidth - more.clientWidth};
  });
  // A finger from the right side of a box, 150 px to the left, and up. Home
  // first moves up or down (never sideways) to put the box in its middle:
  // with a Recent row, the buttons under the apps start below the dock.
  const across = async (sel, step = 16) => {
    // A face that came up by itself takes no touch for its first 350 ms
    // (the Turn on before this lands Home on its own), so the finger waits
    // for it to settle, as a person looking at it would.
    await page.waitForFunction(() => !document.querySelector('#faces > .face.settling'), null, {timeout: 3000});
    await page.evaluate(q => {
      const f = document.querySelector('.face-home'), a = f.getBoundingClientRect(), b = document.querySelector(q).getBoundingClientRect();
      f.scrollTop += (b.top + b.height / 2) - (a.top + a.height / 2);
    }, sel);
    await sleep(150);
    const b = await page.locator(sel).boundingBox();
    const x = b.x + b.width - 24, y = b.y + b.height / 2;
    const [under, what] = await page.evaluate(([q, px, py]) => {
      const n = document.elementFromPoint(px, py);
      const name = n => n ? n.tagName.toLowerCase() + (n.id ? '#' + n.id : '') + (n.classList.length ? '.' + [...n.classList].join('.') : '') : 'nothing';
      return [Boolean(n?.closest(q)), [n, n?.parentElement, n?.parentElement?.parentElement].map(name).join(' < ')];
    }, [sel, x, y]);
    if (!under) ok(false, `the robot's finger reaches ${sel}`, `${what} is at ${Math.round(x)}, ${Math.round(y)}`);
    await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y}]});
    for (let i = 1; i <= 12; i++) { await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x: x - i * 12.5, y}]}); await sleep(step); }
    const during = await home();
    await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    await sleep(350);
    return during;
  };
  const was = await home();
  ok(was.wider <= 0, 'nothing on Home is wider than Home', `${was.wider} px wider`);
  const during = await across('#apps');
  let now = await home();
  ok(!during.left && !now.left && during.apps === was.apps && now.apps === was.apps, 'a finger across the apps does not move Home sideways',
    `Home moved ${Math.max(during.left, now.left)} px`);
  ok((await state()).up === 'home', 'and that finger opens no app', (await state()).up);
  // A slow finger, 0.9 s across, is a swipe too. A hold on a tile opens its
  // front page after 0.6 s, and the touch stays on the tile it began on, so
  // a slow swipe used to open that app (2026-10-26).
  await across('#apps', 75);
  ok((await state()).up === 'home', 'a slow finger across the apps opens no app either', (await state()).up);
  if (was.moreRoom > 0) {
    await across('#home-chips');
    now = await home();
    ok(now.more > 0 && !now.left, 'the row of buttons under the apps still slides by itself', `the row ${now.more} px, Home ${now.left} px`);
  }
  // Home goes back to its top, as the next step expects to find it.
  await page.evaluate(() => { document.querySelector('.face-home').scrollTop = 0; document.querySelector('#home-chips').scrollLeft = 0; });
}

async function phoneRoom(browser, room, path, dark = false) {
  console.log(`\n== the phone, ${room}${dark ? ', dark' : ''} (real taps on ${path})`);
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    colorScheme: dark ? 'dark' : 'light'});
  const page = await ctx.newPage();
  const errors = [], bad = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('response', r => { if (r.status() >= 500) bad.push(`${r.status()} ${new URL(r.url()).pathname}`); });
  // Every press the phone sends to the TV, to see what a touch really did.
  // The Wi-Fi line (homectl/rtc.py) gets no answer it can use here, so each
  // press is a request this robot can read. The line has its own tests
  // (tests/test_the_wifi_line.py), and the real chain (--real) uses it.
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  const posts = [];
  page.on('request', r => { if (r.method() === 'POST' && /\/actions$/.test(new URL(r.url()).pathname)) posts.push(r.postData() || ''); });
  const touch = await ctx.newCDPSession(page);
  if (CSS) await ctx.route('**/remote.css*', route => route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: readFileSync(CSS, 'utf8')}));
  if (JS) await ctx.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  const url = `http://127.0.0.1:${PORT}${path}`;
  // `up` is what the phone offers: 'video' while the playback keys are up
  // (since 2026-10-26 the small player under the pad or the YouTube list,
  // or the whole player), else the face. `faces` is the face itself.
  const state = () => page.evaluate(() => {
    const faces = [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(',');
    const player = !document.querySelector('#player').hidden;
    return {up: player && ['browse', 'tube'].includes(faces) ? 'video' : faces, faces, player,
      pad: document.querySelector('#pad [data-pad][aria-pressed="true"]')?.dataset.pad || '',
      play: document.querySelector('#pl-play')?.getAttribute('aria-label') || '',
      back: document.querySelector('#back-key')?.getAttribute('aria-label') || ''};
  });
  // Waits for one face, and says how long the phone took to show it.
  const waitFace = async (want, ms) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) {
      if ((await state()).up === want) return Date.now() - t0;
      await sleep(50);
    }
    return -1;
  };
  // Watches the face for a while: it must stay `want` the whole time.
  const holds = async (want, ms) => {
    const seen = new Set(), t0 = Date.now();
    while (Date.now() - t0 < ms) { seen.add((await state()).up); await sleep(200); }
    return [...seen].every(f => f === want) ? '' : [...seen].join(' then ');
  };
  // A picture waits for the faces to stop moving (1.2 s at most), or it
  // shows a face halfway through its glide, laid over the player.
  const shot = async name => {
    if (!SHOTS) return;
    await page.evaluate(() => Promise.race([
      Promise.all(document.getAnimations().filter(a => a.effect?.getTiming?.().iterations !== Infinity).map(a => a.finished.catch(() => {}))),
      new Promise(r => setTimeout(r, 1200))]));
    await page.screenshot({path: join(SHOTS, `${room}${dark ? '-dark' : ''}-${name}.png`)});
  };
  // A person looks at a face that just came up before they tap it. A face
  // that comes up by itself takes no press for its first 350 ms, so the
  // robot waits as a person would; `atOnce` is the tap already on its way.
  const look = () => sleep(450);
  const tapPad = async (atOnce = false) => {
    if (!atOnce) await look();
    const b = await page.locator('#pad').boundingBox();
    await page.touchscreen.tap(b.x + b.width / 2, b.y + b.height * 0.55);
  };
  // One finger down on the pad, a short slide to the right, and up.
  const slidePad = async () => {
    const b = await page.locator('#pad').boundingBox();
    const x = b.x + b.width * 0.3, y = b.y + b.height * 0.55;
    await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y}]});
    for (let i = 1; i <= 8; i++) { await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x: x + i * 8, y}]}); await sleep(16); }
    await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
  };
  // A hidden target says what the phone showed instead of only timing out.
  const tap = async sel => {
    try { await page.tap(sel, {timeout: 8000}); }
    catch (e) { throw new Error(`no ${sel} to tap: ${JSON.stringify(await state().catch(() => ({})))}`); }
  };
  // A screen from the one bar: the screen key opens the screens, a pick
  // opens one and puts them away. A laptop shows them open.
  const openTab = async tab => {
    await goScreen(page, tab);
    await sleep(250);
  };
  // A finger held on a button for 0.7 s, then lifted (an app tile's long
  // press opens its front page; the lift is a click the page ignores).
  const longPress = sel => page.evaluate(async s => {
    const b = document.querySelector(s), r = b.getBoundingClientRect();
    const at = {bubbles: true, pointerId: 41, button: 0, clientX: r.x + r.width / 2, clientY: r.y + r.height / 2};
    b.dispatchEvent(new PointerEvent('pointerdown', at));
    await new Promise(done => setTimeout(done, 700));
    b.dispatchEvent(new PointerEvent('pointerup', at));
    b.click();
  }, sel);
  // A press on the TV that does not come from this phone.
  const elsewhere = action => page.evaluate(async ([api, act]) => {
    await fetch(api + '/actions', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify({actions: [act]})});
  }, [room === 'living' ? '/living-room/api' : '/tvos/api', action]);
  // Returns as soon as the face changes, to tap in the same moment.
  const flipTo = async (want, ms) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { if ((await state()).up === want) return true; await sleep(15); }
    return false;
  };

  await page.goto(url);
  await wakeUp(page);
  let t = await waitFace('home', 8000);
  ok(t >= 0, 'opens on Home while the TV is home', (await state()).up);
  await shot('1-home');
  await homeStaysPut(page, touch, state);

  // 0. The volume: one key, and a slider that opens under the finger.
  {
    const api = room === 'living' ? '/living-room/api' : '/tvos/api';
    const tvLevel = () => page.evaluate(async a => (await (await fetch(a + '/volume', {credentials: 'same-origin'})).json()).level, api);
    ok(await page.locator('#foot [data-key="volume_up"], #foot [data-key="volume_down"]').count() === 0, 'the bar has no plus or minus');
    const had = await tvLevel();
    let from = posts.length;
    // 46 px, less the 6 px a finger may wander: 40 px of the 184 px track.
    const up = await slideVolume(page, touch, 46);
    ok(up.shownIn < 250, 'the slider is up as the finger lands on the volume key', `${up.shownIn} ms`);
    ok(Number(up.before) === had, 'it opens on the TV\'s own level', `phone ${up.before}, TV ${had}`);
    const want = slidTo(had, 46 - 6);
    ok(Math.abs(Number(up.during) - want) <= 1, 'a slide moves the level by how far the finger went', `${up.before} to ${up.during}, wanted ${want}`);
    await shot('0-volume');
    let t0 = Date.now(), now = had;
    while (Date.now() - t0 < 3000 && (now = await tvLevel()) !== Number(up.during)) await sleep(40);
    ok(now === Number(up.during), 'the TV ends on the level the thumb stopped at', `TV ${now}, phone ${up.during}, ${Date.now() - t0} ms after the lift`);
    const levels = (posts.slice(from).join(' ').match(/"type":"volume"/g) || []).length;
    ok(levels >= 1 && levels <= 12, 'only the newest level is sent, not every one on the way', `${levels} sends for ${Number(up.during) - had} steps`);
    // The slider stays up for another touch, and a slide on it works too.
    ok(await volumeUp(page), 'the slider stays up after the lift');
    const pb = await page.locator('#vol-track').boundingBox();
    const px = pb.x + pb.width / 2, py = pb.y + 20;
    await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x: px, y: py}]});
    for (let i = 1; i <= 10; i++) { await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x: px, y: py + i * 5}]}); await sleep(16); }
    await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    const down = Number(await page.locator('#vol-num').textContent());
    ok(down < Number(up.during) && down > 0, 'a touch high on the slider does not jump the level; the slide down lowers it', `${up.during} to ${down}`);
    t0 = Date.now();
    while (Date.now() - t0 < 3000 && (now = await tvLevel()) !== down) await sleep(40);
    ok(now === down, 'and the TV follows down', `TV ${now}, phone ${down}`);
    // The track is not even: 0 to 30 has almost three quarters of it, so
    // the levels a room is used at are easy to hit.
    ok(slidTo(0, 132) === 30 && slidTo(10, 44) === 20 && slidTo(30, 52) === 100,
      'up to 30 a level is about 4.4 px of slide', `132 px from 0 ends on ${slidTo(0, 132)}, 44 px from 10 on ${slidTo(10, 44)}, 52 px from 30 on ${slidTo(30, 52)}`);
    // Plus and minus on the slider: one level a press, and no slide.
    const b = await page.locator('#vol-pop').boundingBox(), vw = page.viewportSize();
    ok(b.y >= 0 && b.y + b.height <= vw.height && b.x >= 0 && b.x + b.width <= vw.width, 'the slider with plus and minus fits on the screen',
      `${Math.round(b.y)} to ${Math.round(b.y + b.height)} of ${vw.height} px`);
    const one = await pressVolume(page, touch, '#vol-more');
    const two = await pressVolume(page, touch, '#vol-more');
    ok(one === down + 1 && two === down + 2, 'plus moves the level up by one a press', `${down}, ${one}, ${two}`);
    const less = await pressVolume(page, touch, '#vol-less');
    ok(less === down + 1, 'minus moves it down by one', `${two} to ${less}`);
    t0 = Date.now();
    while (Date.now() - t0 < 3000 && (now = await tvLevel()) !== less) await sleep(40);
    ok(now === less, 'and the TV ends on that level', `TV ${now}, phone ${less}`);
    const held = await pressVolume(page, touch, '#vol-more', 1100);
    ok(held >= less + 4 && held <= less + 8, 'a held plus goes on, about seven levels a second', `${less} to ${held} in 1.1 s`);
    ok(await volumeUp(page), 'the slider stays up while plus and minus are used');
    // A touch anywhere else puts it away.
    await tapBlank(page);
    await sleep(300);
    ok(!(await volumeUp(page)), 'a touch outside puts the slider away');
    // It also goes by itself.
    await slideVolume(page, touch, 0);
    await sleep(3400);
    ok(!(await volumeUp(page)), 'and it goes away by itself after about three seconds');
    // The level goes back to where the test found it.
    await page.evaluate(async ([a, level]) => fetch(a + '/actions', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify({actions: [{type: 'volume', level}]})}), [api, had]);
    if (room === 'living') {
      // A room whose volume has no number (the P3 before its update): the
      // same slide presses the volume key, once for every 14 px.
      let keysOnly = true;
      await ctx.route('**/living-room/api/status', async route => {
        if (!keysOnly) return route.continue();
        try {
          const r = await route.fetch(), j = await r.json();
          j.features = (j.features || []).filter(f => f !== 'volume_level'); delete j.volume;
          await route.fulfill({response: r, json: j});
        } catch { await route.continue().catch(() => {}); }
      });
      await sleep(3600);                // the next read of the status
      from = posts.length;
      const keys = await slideVolume(page, touch, 6 + 14 * 4);
      await sleep(600);
      const pressed = (posts.slice(from).join(' ').match(/volume_up/g) || []).length;
      ok(pressed === 4 && keys.during === '', 'with no number for the volume, a slide presses the key: 4 for 56 px', `${pressed} presses, shown "${keys.during}"`);
      from = posts.length;
      await pressVolume(page, touch, '#vol-less');
      await sleep(600);
      const lowered = (posts.slice(from).join(' ').match(/volume_down/g) || []).length;
      ok(lowered === 1, 'and minus presses the key once', `${lowered} presses`);
      await tapBlank(page);
      keysOnly = false;
      await sleep(3400);
    }
  }

  // 1. A video app opens on the pointer, and stays there while nothing plays.
  // Prime Video, because YouTube opens on its own face (step 12c).
  await tap('#apps [data-app="prime"]');
  t = await waitFace('browse', 2000);
  let s = await state();
  ok(t >= 0 && s.pad === 'pointer', 'Prime Video opens on the pointer', `face ${s.up}, pad ${s.pad}, ${t} ms`);
  const drift = await holds('browse', 9000);
  ok(!drift, 'no playback buttons for 9 s while Prime Video shows its menus', drift);
  await shot('2-video-app-menus');

  // 2. A video starts: the playback buttons come up by themselves.
  await tapPad();
  t = await waitFace('video', 5000);
  ok(t >= 0, 'a tap on a video brings up the playback buttons', `${t} ms`);
  await shot('3-video');
  // 3. Paused is still a video: Play stays up.
  await look();
  await tap('#pl-play');
  await sleep(300);
  s = await state();
  ok(s.play === 'Play', 'Pause turns into Play', s.play);
  const kept = await holds('video', 6000);
  ok(!kept, 'a paused video keeps its playback buttons', kept);
  // 4. The pad stays while the video plays (2026-10-26: nothing swaps under
  // the thumb), with the small player under it. Its name opens the whole
  // player, and Done puts it away.
  s = await state();
  ok(s.faces === 'browse' && s.player, 'the pad stays up, with the small player under it', `face ${s.faces}`);
  ok(/^Back to /.test(s.back), 'Back says where it goes', s.back);
  await tap('#player-open');
  ok((await state()).faces === 'video', 'a tap on the small player opens the whole player');
  await shot('3b-player');
  await tap('#player-done');
  s = await state();
  ok(s.faces === 'browse' && s.player, 'Done puts it away: the pad and the small player again', `face ${s.faces}`);
  // 5. Back leaves the video: the pointer comes back.
  await homeTwice(page);
  t = await waitFace('browse', 6000);
  ok(t >= 0 && t < 4000, 'Back from a video brings the pointer back', `${t} ms`);
  await shot('4-back-to-menus');

  // 5b. A tap already on its way when the face changes by itself presses
  // nothing, but a slide on the pad still moves the pointer at once.
  await tapPad();
  ok(await flipTo('video', 5000), 'a video plays again');
  const nb = await page.locator('#pl-next').boundingBox();
  await page.touchscreen.tap(nb.x + nb.width / 2, nb.y + nb.height / 2);
  await sleep(700);
  let at = await page.locator('#np-at').textContent();
  s = await state();
  ok(!/^0:0/.test(at) && s.faces === 'browse', 'a tap that lands as the small player comes up presses nothing, there or on the face', `the video is at ${at}, face ${s.faces}`);
  // Next where it now stands: the box above was read while it rose.
  const nb2 = await page.locator('#pl-next').boundingBox();
  await page.touchscreen.tap(nb2.x + nb2.width / 2, nb2.y + nb2.height / 2);
  await sleep(700);
  at = await page.locator('#np-at').textContent();
  ok(/^0:0/.test(at), 'Next works a moment later', `the video is at ${at}`);
  await elsewhere({type: 'key', key: 'back'});
  ok(await flipTo('browse', 10000), 'the video ends by itself', JSON.stringify(await state()));
  let from = posts.length;
  await slidePad();
  await sleep(500);
  let sent = posts.slice(from).join(' ');
  ok(/"type":"move"/.test(sent) && !/"type":"click"/.test(sent), 'a slide on the pad as it appears moves the pointer at once', `${(sent.match(/"type":"move"/g) || []).length} moves sent`);
  await tapPad();
  ok(await flipTo('video', 5000), 'a video plays again');
  await elsewhere({type: 'key', key: 'back'});
  ok(await flipTo('browse', 10000), 'the video ends by itself', JSON.stringify(await state()));
  from = posts.length;
  await tapPad(true);
  const quiet = await holds('browse', 5000);
  sent = posts.slice(from).join(' ');
  ok(!quiet && !/"type":"click"/.test(sent), 'a tap that lands on the pad as it appears does not click the TV', quiet);

  // 6. Arrows, once picked, stay for this app; OK starts a video too.
  await tap('#pad [data-pad="arrows"]');
  await tap('[data-arrow="enter"]');
  t = await waitFace('video', 5000);
  ok(t >= 0, 'OK on the arrows starts a video', `${t} ms`);
  await homeTwice(page);
  t = await waitFace('browse', 6000);
  s = await state();
  ok(t >= 0 && s.pad === 'arrows', 'back on the menus, the arrows stay for this app', `pad ${s.pad}`);

  // 7. Another app starts on the pointer again.
  await tap('#home-key');
  ok(await waitFace('home', 4000) >= 0, 'Home goes home');
  await tap('#apps [data-app="netflix"]');
  t = await waitFace('browse', 2000);
  s = await state();
  ok(t >= 0 && s.pad === 'pointer', 'Netflix opens on the pointer, not the arrows', `pad ${s.pad}`);
  await shot('5-netflix-menus');

  // 8. The picture: a tap on the TV's still starts a video (where the room has it).
  const hasPicture = await page.locator('#pad [data-pad="picture"]').isVisible();
  if (hasPicture) {
    await tap('#pad [data-pad="picture"]');
    await page.waitForFunction(() => document.querySelector('#shot-img')?.naturalWidth > 0, null, {timeout: 6000}).catch(() => {});
    const img = await page.locator('#shot-img').boundingBox();
    if (img) await page.touchscreen.tap(img.x + img.width / 2, img.y + img.height / 2);
    t = await waitFace('video', 5000);
    ok(t >= 0, 'a tap on the picture starts a video', `${t} ms`);
    await homeTwice(page);
    ok(await waitFace('browse', 6000) >= 0, 'Back from it: the picture again');
    await tap('#pad [data-pad="pointer"]');
  }

  // 9. Opening the remote: on the video while one plays, on the pointer while none does.
  await tapPad();
  ok(await waitFace('video', 5000) >= 0, 'a video plays again');
  await page.reload();
  t = await waitFace('video', 8000);
  ok(t >= 0, 'the remote opens on the playback buttons while a video plays', `${t} ms after load`);
  await homeTwice(page);
  ok(await waitFace('browse', 6000) >= 0, 'Back: the pointer');
  await page.reload();
  t = await waitFace('browse', 8000);
  const calm = await holds('browse', 6000);
  ok(t >= 0 && !calm, 'the remote opens on the pointer while nothing plays, and stays there', calm || `${t} ms after load`);

  // 10. The TV changes with no press from this phone (another remote, the
  // video's own end): the phone follows it.
  await elsewhere({type: 'click', button: 'left'});
  t = await waitFace('video', 9000);
  ok(t >= 0, 'a video started from somewhere else: the playback buttons come up', `${t} ms`);
  await elsewhere({type: 'key', key: 'back'});
  t = await waitFace('browse', 10000);
  ok(t >= 0, 'a video that ends by itself: the pointer comes back', `${t} ms`);

  // 11. Another app, opened while a video plays, starts on the pointer at once.
  await tapPad();
  ok(await waitFace('video', 5000) >= 0, 'a video plays again');
  await tap('#now');
  ok((await state()).up === 'home', 'a tap on Now shows the apps over the video');
  await tap('#apps [data-app="prime"]');
  t = await waitFace('browse', 2000);
  const steady = await holds('browse', 7000);
  s = await state();
  ok(t >= 0 && !steady && s.pad === 'pointer', 'Prime Video, opened over a playing video, starts on the pointer and stays', steady || `${t} ms`);

  // 12. A pasted link to a video plays at once: playback, with no tap.
  await tap('#home-key');
  await waitFace('home', 4000);
  await tap('#search');
  await page.keyboard.type('https://www.youtube.com/watch?v=aqz-KE-bpKQ');
  await page.keyboard.press('Enter');
  t = await waitFace('video', 9000);
  ok(t >= 0, 'a pasted video link comes up on the playback buttons', `${t} ms`);
  await shot('7-pasted-link');

  // 12b. Words search YouTube on the phone: the list comes back here, and a
  // tap plays that one video and goes full screen (Chris, 2026-10-21: "main
  // difficulty is using youtube search"). It asks the real YouTube.
  await tap('#now');
  await waitFace('home', 4000);
  await tap('#search');
  const typedAt = Date.now();
  await page.keyboard.type('crooked grind', {delay: 220});
  const listed = await page.waitForFunction(() => document.querySelector('#yt-list')?.dataset.q === 'crooked grind'
    && document.querySelectorAll('#yt-list .yt-row').length >= 5, null, {timeout: 6000})
    .then(() => Date.now() - typedAt - 13 * 220, () => -1);
  ok(listed >= 0, 'typing shows YouTube results on the phone', listed >= 0 ? `${listed} ms after the last letter` : 'no list');
  ok(await page.evaluate(() => document.querySelectorAll('#yt-sugg button').length > 0), 'typing shows suggestions');
  await shot('7b-youtube-list');
  if (listed >= 0) {
    const title = await page.evaluate(() => document.querySelector('#yt-list .yt-row .yt-title').textContent);
    await tap('#yt-list .yt-row');
    ok(await page.evaluate(() => document.querySelector('#now-title').textContent === 'YouTube'), 'the top row names YouTube at once');
    t = await waitFace('video', 9000);
    ok(t >= 0, 'the chosen video comes up on the playback buttons', `${t} ms`);
    // The phone asks for full screen once the TV says the video plays.
    const fs = await page.waitForFunction(async api => {
      const tok = document.body.dataset.token, headers = {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'};
      if (tok && !tok.startsWith('__')) headers.Authorization = 'Bearer ' + tok;
      const r = await fetch(api + '/actions', {method: 'POST', headers,
        body: JSON.stringify({actions: [{type: 'media', verb: 'status'}]})});
      return (await r.json()).media?.fullscreen === true;
    }, room === 'living' ? '/living-room/api' : '/tvos/api', {timeout: 8000, polling: 500}).then(() => true, () => false);
    ok(fs, 'the chosen video goes full screen by itself');
    ok(await page.evaluate(() => JSON.parse(localStorage.getItem('remote.ytRecent') || '[]')[0] === 'crooked grind'),
      'the search joins Recent searches');
  }

  // 12c. YouTube is the YouTube app on the phone (Chris, 2026-10-25): a
  // search box and the TV page's own videos, Up next under a video, and
  // comments that scroll from the phone.
  const tubeRows = () => page.evaluate(() => document.querySelectorAll('#tube-list .yt-row').length);
  const listUp = ms => page.waitForFunction(() => document.querySelectorAll('#tube-list .yt-row').length > 0, null, {timeout: ms}).then(() => true, () => false);
  await tap('#home-key');
  await waitFace('home', 4000);
  // Since 2026-10-25 a tile brings back the video it was left on under 30
  // minutes ago, and says so; a long press opens the front page.
  const back = await page.evaluate(() => document.querySelector('#apps [data-app="youtube"] .resume')?.textContent || '');
  if (back) ok(/^Back/.test(back), 'the YouTube tile says it brings the video back', back);
  await longPress('#apps [data-app="youtube"]');
  t = await waitFace('tube', 2000);
  ok(t >= 0, 'YouTube opens on the YouTube face, not the pad', `face ${(await state()).up}, ${t} ms`);
  ok(await listUp(8000), "the TV page's videos show on the phone", `${await tubeRows()} videos`);
  ok(!(await holds('tube', 3000)), 'and the face stays while YouTube shows its menus');
  await shot('7c-youtube-face');
  await tap('.face-tube [data-pad-open]');
  s = await state();
  ok(s.up === 'browse' && s.pad === 'pointer', "the Pointer key beside the search shows the pad over YouTube", `face ${s.up}, pad ${s.pad}`);
  await tap('#pad-close');
  ok((await state()).up === 'tube', 'its X puts the pad away');
  await look();
  await tap('#tube-list .yt-row');
  t = await waitFace('video', 9000);
  ok(t >= 0, 'a tap on a video plays it: the small player comes up', `${t} ms`);
  ok((await state()).faces === 'tube', 'YouTube stays, with Up next over the small player');
  ok(await listUp(8000), 'with videos in it', `${await tubeRows()} videos`);
  // Home stays one tap away under a video (Chris, 2026-12-16).
  const tubeHead = () => page.evaluate(() => document.querySelector('#tube-head').textContent);
  ok(await tubeHead() === 'Recommended', 'with a video on, the list opens on Home', await tubeHead());
  await shot('7c2-youtube-home-under-a-video');
  await tap('#tube-tabs [data-tube="next"]');
  ok(await tubeHead() === 'Up next' && await tubeRows() > 0, 'Up next is the other tab', `${await tubeHead()}, ${await tubeRows()} videos`);
  await tap('#tube-tabs [data-tube="home"]');
  ok(await tubeHead() === 'Recommended' && await tubeRows() > 0, 'and Home comes back', `${await tubeHead()}, ${await tubeRows()} videos`);
  await look();
  await tap('#player-open');
  await tap('#np-comments');
  const barUp = await page.waitForFunction(() => !document.querySelector('#comments-bar').hidden, null, {timeout: 4000}).then(() => true, () => false);
  ok(barUp, 'Comments opens the comments, and the bar to scroll them comes up');
  await shot('7d-youtube-comments');
  await tap('#player-done');
  ok((await state()).back === 'Close the comments', 'Back says it closes the comments', (await state()).back);
  if (barUp) {
    let from = posts.length;
    await tap('[data-comments-go="down"]');
    await sleep(400);
    ok(/"verb":"comments_down"/.test(posts.slice(from).join(' ')), 'Down in the bar scrolls the comments', posts.slice(from).join(' ').slice(0, 120));
    from = posts.length;
    await tap('.face-tube [data-pad-open]');
    await tap('#pad [data-pad="arrows"]');
    await tap('[data-arrow="up"]');
    await sleep(400);
    let sent = posts.slice(from).join(' ');
    ok(/"verb":"comments_up"/.test(sent) && !/"key":"up"/.test(sent), 'Up on the arrows scrolls the comments, not the page', sent.slice(0, 120));
    await tap('#pad [data-pad="pointer"]');
    await tap('#pad-close');
    await tap('#comments-bar [data-comments]');
    const shut = await page.waitForFunction(() => document.querySelector('#comments-bar').hidden, null, {timeout: 4000}).then(() => true, () => false);
    ok(shut, 'Close puts the comments and the bar away');
    from = posts.length;
    await tap('.face-tube [data-pad-open]');
    await tap('#pad [data-pad="arrows"]');
    await tap('[data-arrow="up"]');
    await sleep(400);
    sent = posts.slice(from).join(' ');
    ok(/"key":"up"/.test(sent) && !/comments_up/.test(sent), 'with the comments closed, Up is an arrow again', sent.slice(0, 120));
    await tap('#pad [data-pad="pointer"]');
    await tap('#pad-close');
  }
  ok((await state()).up === 'video', 'the video is still on the playback buttons', (await state()).up);

  // 13. The other room keeps its own face, and this one comes back as it was.
  const other = room === 'living' ? 'bedroom' : 'living';
  // The room key takes turns through the rooms: one tap, and no menu opens.
  await tap('#room-button');
  // The room changes inside a view transition, a frame or two after the tap.
  const went = await page.waitForFunction(o => document.body.dataset.room === o && !document.querySelector('#menu'), other, {timeout: 2000}).then(() => true, () => false);
  ok(went, `one tap on the room key goes to the ${other} remote`);
  t = await waitFace('home', 6000);
  ok(t >= 0, `the ${other} remote shows its own TV (Home), not this room's video`, (await state()).up);
  await tap('#room-button');
  t = await waitFace('video', 8000);
  ok(t >= 0, 'back in this room, the video is still on the playback buttons', `${t} ms`);

  // 13b. Home stays Home. Chris, 2026-10-11: "it flicks back to the home
  // screen, then back to the playback controls, then home". The TV closes
  // its app a moment after the press, so the phone's next read (or one that
  // left before the press) still names the app. Here every read for the
  // next 1.2 seconds is the one from before the press.
  const api = room === 'living' ? '/living-room/api' : '/tvos/api';
  const before = await page.evaluate(async a => (await fetch(a + '/status', {credentials: 'same-origin'})).text(), api);
  let staleUntil = 0;
  const stale = route => Date.now() < staleUntil
    ? route.fulfill({status: 200, contentType: 'application/json', body: before}) : route.continue();
  await ctx.route('**' + api + '/status', stale);
  ok(/"app": ?"youtube"/.test(before), 'the TV names YouTube before Home is pressed', before.slice(0, 80));
  staleUntil = Date.now() + 1200;
  await tap('#home-key');
  const wobble = await holds('home', 3200);
  ok(!wobble, 'Home stays on Home while the TV still names the app', wobble);
  await ctx.unroute('**' + api + '/status', stale);
  // An app opened in that time is not held back by the hold.
  await tap('#apps [data-app="netflix"]');
  ok(await waitFace('browse', 2000) >= 0, 'an app opened right after Home still comes up');
  ok(!(await holds('browse', 1600)), 'and stays up');

  // 13c. TikTok and Reels: one card to swipe, with the site's own buttons
  // down its side, and on no other app. A press is the clip's own Like,
  // Comments or Save; a swipe up is the next video.
  ok(await page.locator('.face-feed').isHidden() && await page.locator('#feed-speed').isHidden(), 'Netflix has no feed card and no 2x key');
  for (const [id, name] of [['tiktok', 'TikTok'], ['instagram', 'Reels'], ...(room === 'bedroom' ? [['x', 'X']] : [])]) {   // X is a feed in the bedroom only
    await tap('#home-key');
    await waitFace('home', 4000);
    if (!(await page.locator(`#apps [data-app="${id}"]`).count())) await tap('#all-apps');
    await tap(`#apps [data-app="${id}"]`);
    t = await waitFace('feed', 3000);
    const row = await page.locator('.feed-rail').isVisible();
    ok(t >= 0 && row, `${name} opens on its card, with Like, Comments and Save down its side`, `face ${(await state()).up}`);
    if (id === 'tiktok') await shot('8-tiktok');
    await look();
    // A swipe up is the next video: the TV's own Down key.
    posts.length = 0;
    {
      const c = await page.locator('#feed-card').boundingBox(), x = c.x + c.width * 0.35;
      await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x, y: c.y + c.height * 0.75}]});
      for (let i = 1; i <= 8; i++) { await touch.send('Input.dispatchTouchEvent', {type: 'touchMove', touchPoints: [{x, y: c.y + c.height * (0.75 - i * 0.05)}]}); await sleep(16); }
      await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
      await sleep(500);
      ok(posts.some(p => /"type":"key","key":"down"/.test(p)), `a swipe up on ${name} asks for the next video`, posts.join(' ').slice(0, 120));
    }
    posts.length = 0;
    await tap('.feed-rail [data-feed-do="comments"]');
    await sleep(700);
    const sent = posts.some(p => /"type":"media","verb":"comments"/.test(p));
    const word = await page.evaluate(() => document.querySelector('#toast')?.textContent || '');
    ok(sent, `Comments on ${name} presses the site's own button`, posts.join(' ').slice(0, 120));
    ok(/Comments open/.test(word), 'and the phone says what the TV did', word);
    const fits = await page.evaluate(() => { const r = document.querySelector('#feed-tools'), f = document.querySelector('.face-feed'); return r.scrollWidth <= r.clientWidth && f.scrollHeight <= f.clientHeight + 1; });
    ok(fits, 'the card and the row under it fit the face');
    ok((await state()).back === 'Close the comments', 'Back says it closes the comments', (await state()).back);
    posts.length = 0;
    await homeTwice(page);
    await sleep(700);
    ok(posts.some(p => /"type":"media","verb":"comments"/.test(p)) && !posts.some(p => /"key":"back"/.test(p)), 'and Back closes them, with no Back to the page', posts.join(' ').slice(0, 120));
    // 2x (Chris, 2026-10-12): one key, lit while the TV plays at 2x.
    const speed = () => page.evaluate(() => { const b = document.querySelector('#feed-speed'), r = b.parentElement;
      return {up: !b.hidden && b.getClientRects().length > 0, lit: b.getAttribute('aria-pressed'), word: document.querySelector('#toast-text')?.textContent || '',
        fits: r.scrollWidth <= r.clientWidth && [...r.children].every(k => k.hidden || k.scrollWidth <= k.clientWidth)}; });
    let sp = await speed();
    ok(sp.up && sp.lit === 'false' && sp.fits, `${name} has a 2x key under the card, dark at first, and the row still fits`, JSON.stringify(sp));
    posts.length = 0;
    await tap('#feed-speed');
    await sleep(700);
    sp = await speed();
    ok(posts.some(p => /"type":"media","verb":"speed"/.test(p)) && sp.lit === 'true' && /2x speed/.test(sp.word), 'a press plays the feed at 2x and lights the key', JSON.stringify(sp));
    if (id === 'tiktok') await shot('9-tiktok-2x');
    if (id === 'instagram') {
      await tap('#feed-speed');
      await sleep(700);
      sp = await speed();
      ok(sp.lit === 'false' && /Normal speed/.test(sp.word), 'a second press goes back to normal speed', JSON.stringify(sp));
    } else {
      // Left at 2x: the app opened again starts at the site's own speed.
      await tap('#home-key');
      await waitFace('home', 4000);
      await tap(`#apps [data-app="${id}"]`);
      await waitFace('feed', 3000);
      await sleep(400);
      ok((await speed()).lit === 'false', 'the key is dark when the app opens again');
    }
    if (await page.locator('#all-apps[aria-expanded="true"]').count()) { await tap('#home-key'); await waitFace('home', 4000); await tap('#all-apps'); }
  }

  if (room !== 'bedroom') {
    await tap('#home-key');
    await waitFace('home', 4000);
    if (!(await page.locator('#apps [data-app="x"]').count())) await tap('#all-apps');
    await tap('#apps [data-app="x"]');
    ok(await waitFace('browse', 3000) >= 0 && await page.locator('.feed-rail').isHidden(), 'X here is the pad, with no feed card');
    if (await page.locator('#all-apps[aria-expanded="true"]').count()) { await tap('#home-key'); await waitFace('home', 4000); await tap('#all-apps'); }
  }

  // 13d. Ultra scroll. Chris, 2026-10-25: "when i add reels or toks it
  // takes too long". Each tap on + goes out at once, one after another, the
  // phone draws the TV's grid as it grows, and a feed picked on the phone
  // gets the button alone.
  await tap('#home-key');
  await waitFace('home', 4000);
  if (await page.locator('[data-go="ultra"]:not([hidden])').count()) {
    await page.locator('[data-go="ultra"]').scrollIntoViewIfNeeded();
    await tap('[data-go="ultra"]');
    await look();
    posts.length = 0;
    await tap('#ultra-start [data-ultra-site="tiktok"]');
    t = await waitFace('ultra', 3000);
    ok(t >= 0 && posts.some(p => /"type":"ultra","service":"tiktok","count":1/.test(p)),
      'Ultra scroll starts one TikTok feed, and the phone becomes its remote', `face ${(await state()).up}, ${t} ms`);
    await look();
    posts.length = 0;
    for (let i = 0; i < 3; i++) await tap('[data-ultra-step="1"]');
    await sleep(800);
    const counts = posts.map(p => (/"type":"ultra","service":"tiktok","count":(\d+)/.exec(p) || [])[1]).filter(Boolean).join(',');
    ok(counts === '2,3,4', 'three quick taps on + ask for 2, 3 and 4 feeds, one after another', counts);
    ok(await page.evaluate(() => document.querySelector('#ultra-count').textContent === '4'
      && document.querySelectorAll('#ultra-map [data-feed]').length === 4), 'and the phone draws four feeds');
    await shot('9b-ultra');
    await tap('#ultra-map [data-feed="2"]');
    posts.length = 0;
    await tap('[data-ultra-do="like"]');
    await sleep(500);
    ok(posts.some(p => /"type":"ultra_do","do":"like","feed":2/.test(p)), 'a tap on feed 2 picks it: Like goes to that feed alone', posts.join(' ').slice(0, 120));
    await tap('#home-key');
    ok(await waitFace('home', 4000) >= 0, 'Home closes the grid');
  }

  // 14. Music is not a video app: the song's buttons come up as before.
  await tap('#home-key');
  await waitFace('home', 4000);
  // Spotify waits under All since Home shows six apps (2026-10-28).
  if (!(await page.locator('#apps [data-app="spotify"]').count())) await tap('#all-apps');
  await tap('#apps [data-app="spotify"]');
  t = await waitFace('music', 8000);
  ok(t >= 0, 'Spotify opens on its song', `${t} ms`);
  await shot('6-spotify');
  // 14b. Spotify is his library on the phone (2026-12-03): Playlists,
  // Albums, Artists and Songs, and a tap on a song plays it on the TV.
  // The living room's remote here is a guest's page, which has no library.
  if (await page.evaluate(() => !document.querySelector('#spot').hidden)) {
    await page.waitForSelector('#spot-body .spot-row', {timeout: 8000});
    const tabsOf = await page.evaluate(() => [...document.querySelectorAll('#spot-body .chips button')].map(b => b.textContent).join());
    ok(tabsOf === 'Playlists,Albums,Artists,Songs', 'the library has Playlists, Albums, Artists and Songs', tabsOf);
    await page.evaluate(() => [...document.querySelectorAll('#spot-body .chips button')].find(b => b.textContent === 'Albums').click());
    await sleep(400);
    await tap('#spot-body .spot-row');
    await page.waitForSelector('#spot-body .spot-row[data-song]', {timeout: 8000});
    await shot('6b-spotify-album');
    const plays = [];
    page.on('request', r => { if (r.method() === 'POST' && /\/spotify\/play$/.test(new URL(r.url()).pathname)) plays.push(r.postData() || ''); });
    await tap('#spot-body .spot-row[data-song]');
    await sleep(900);
    ok(plays.length === 1 && /"uri":"spotify:album:/.test(plays[0]) && /"track":"spotify:track:/.test(plays[0]) && new RegExp('"room":"' + room + '"').test(plays[0]),
      'a tap on a song plays it in its album, on this room\'s TV', plays.join(' ').slice(0, 160));
    const wideSpot = await page.evaluate(() => [...document.querySelectorAll('#spot *')].filter(n => n.getBoundingClientRect().right > innerWidth + 1).length);
    ok(wideSpot === 0, 'nothing in the library is wider than the phone', `${wideSpot} parts`);
    await tap('.spot-head .round');
    await sleep(300);
    ok(await page.evaluate(() => document.querySelectorAll('#spot-body .chips button').length === 4), 'Back returns to the library');
    await tap('#spot-mini-open');
    await sleep(400);
    ok(await page.evaluate(() => document.querySelector('#spot').hidden && !document.querySelector('#song-view').hidden), 'a tap on the small player opens the song');
    await tap('#song-library');
    await sleep(400);
    ok(await page.evaluate(() => !document.querySelector('#spot').hidden), 'Library comes back');
  }
  await tap('#home-key');
  await waitFace('home', 4000);
  if (await page.locator('#all-apps[aria-expanded="true"]').count()) await tap('#all-apps');

  // 15. The other tabs: a card moves up and down only, like Home.
  const tabs = await page.evaluate(() => [...document.querySelectorAll('[data-tab]')]
    .filter(b => b.getClientRects().length && b.dataset.tab !== 'tv').map(b => b.dataset.tab));
  for (const tab of tabs) {
    await openTab(tab);
    await sleep(500);
    if (tab === tabs[0]) {
      const bar = await page.evaluate(() => ({menu: document.querySelector('#foot').classList.contains('menu-open'),
        icon: document.querySelector('#mode-icon').getAttribute('href')}));
      ok(!bar.menu && bar.icon === '#i-bulb', 'a pick opens Lights, puts the screens away, and the key wears a bulb', JSON.stringify(bar));
    }
    const wider = await page.evaluate(() => { const c = document.querySelector('.panel.card:not([hidden])'); return c ? c.scrollWidth - c.clientWidth : -1; });
    ok(wider === 0, `nothing on the ${tab} card is wider than the card`, wider < 0 ? 'no card came up' : `${wider} px wider`);
  }

  // 16. The living room's two floor lamps have a screen of their own: a
  // picture of both lamps, a bulb picked by a tap, and a pad for any colour.
  if (room === 'living') {
    const lampsOf = async () => (await page.evaluate(() => fetch('/room?room=living%20room').then(r => r.json()))).lights
      .filter(l => l.group).reduce((all, l) => ({...all, [l.name]: !l.on ? 'off' : l.color_temp ? l.color_temp + 'k' : l.color}), {});
    await openTab('lights');
    await sleep(700);
    await tap('#open-lamps');
    await sleep(600);
    ok(await page.evaluate(() => document.querySelector('#lamps').open), 'the Lamps card opens the Lamps screen');
    const wide = await page.evaluate(() => [...document.querySelectorAll('#lamps *')].filter(n => n.getBoundingClientRect().right > innerWidth + 1).length);
    ok(wide === 0, 'nothing on the Lamps screen is wider than the phone', `${wide} parts`);
    await tap('#lamps-grads [data-grad="Ocean"]');
    await sleep(1200);
    let now = await lampsOf();
    ok(now['Left lamp top'] === '1e5bff' && now['Right lamp bottom'] === '2700k', 'a gradient sets both lamps, white at the bottom', JSON.stringify(now));
    await tap('#lamps-stage .lp-lamp:first-child .lp-bulb:first-child');
    const picked = await page.evaluate(() => [...document.querySelectorAll('#lamps .lp-bulb[aria-pressed="true"]')].map(b => b.dataset.bulb).join());
    ok(picked === 'Left lamp top,Right lamp top', 'a tap on a bulb picks that bulb in both lamps', picked);
    await page.locator('#lamps-pad').scrollIntoViewIfNeeded();
    const pad = await page.locator('#lamps-pad').boundingBox();
    await page.touchscreen.tap(pad.x + pad.width / 3, pad.y + pad.height * 0.1);      // a green
    await sleep(1400);
    now = await lampsOf();
    ok(now['Left lamp top'] !== '1e5bff' && now['Left lamp top'] === now['Right lamp top'] && now['Left lamp middle'] === '5cc8ff',
      'a touch on the colour pad sets the picked bulbs and no others', JSON.stringify(now));
    await tap('#lamps-power');
    await sleep(1200);
    now = await lampsOf();
    ok(now['Left lamp top'] === 'off' && now['Right lamp top'] === 'off' && now['Left lamp bottom'] !== 'off', 'the power button switches what is picked', JSON.stringify(now));
    await shot('7-lamps');
    // Mine: what the lamps wear is kept as a theme under a name, one tap
    // puts it back, and Edit turns a tap into a delete.
    await page.evaluate(async () => { const kept = await fetch('/lamps/themes').then(r => r.json()); if ((kept.themes || []).some(t => t.name === 'dinner')) await fetch('/lamps/themes/delete', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: 'dinner'})}); });
    await tap('#lamps-grads [data-grad="Ember"]');
    await sleep(1200);
    await tap('#lamps-mine [data-add]');
    await sleep(500);
    ok(await page.evaluate(() => document.querySelector('#lamps-name').open && document.querySelectorAll('#lamps-name-list button').length === 8), 'Save asks for a name from a short list');
    await tap('#lamps-name-list button:nth-child(7)');
    await tap('#lamps-name-save');
    await sleep(1500);
    ok(await page.evaluate(() => document.querySelector('#lamps-mine [data-theme="dinner"]')?.getAttribute('aria-pressed') === 'true'), 'the theme joins the Mine row, marked as on');
    await tap('#lamps-grads [data-grad="Ocean"]');
    await sleep(1200);
    await tap('#lamps-mine [data-theme="dinner"]');
    await sleep(1500);
    now = await lampsOf();
    ok(now['Left lamp top'] === 'ff4a1e' && now['Right lamp middle'] === 'ff9a3c' && now['Left lamp bottom'] === '2700k', 'a tap on a theme puts it back on both lamps', JSON.stringify(now));
    await shot('7-lamps-mine');
    await tap('#lamps-mine-edit');
    await tap('#lamps-mine [data-theme="dinner"]');
    await sleep(900);
    ok(await page.evaluate(() => !document.querySelector('#lamps-mine [data-theme]') && Boolean(document.querySelector('#lamps-mine [data-add]'))), 'Edit, then a tap, deletes the theme');
    await tap('#lamps-done');
    await sleep(500);
    ok(!(await page.evaluate(() => document.querySelector('#lamps').open)), 'Done closes the Lamps screen');
    // The Lights tab: looks and shows are two rows each (Chris, 2026-10-14:
    // "Just one row is too compact"; on 2026-10-11 they were one row each, so
    // the tab fitted one screen, and now it scrolls a little), the lamps are
    // the card and not rows as well, and a light's colour is behind a tap.
    const tabFits = await page.evaluate(() => { const c = document.querySelector('.panel.card:not([hidden])'); return {tall: c.scrollHeight - c.clientHeight, rows: [...document.querySelectorAll('#light-list [data-light]')].map(n => n.dataset.light),
      twoRows: ['#looks', '#shows'].every(q => new Set([...document.querySelector(q).children].map(n => Math.round(n.getBoundingClientRect().top))).size === 2), colour: document.querySelector('#colour').open}; });
    await shot('7-lights-tab');
    ok(tabFits.tall <= 200 && tabFits.twoRows && !tabFits.colour && !tabFits.rows.some(n => /lamp (top|middle|bottom)$|^(Left|Right) lamp$|^the lamps$/.test(n)), 'the Lights tab has looks and shows in two rows, and no row for a lamp', JSON.stringify(tabFits));
    await page.tap('#light-list .bar-light', {position: {x: 200, y: 28}});
    await sleep(600);
    ok(await page.evaluate(() => document.querySelector('#colour').open && document.querySelector('#colour-line').textContent.length > 0), 'a tap on a light opens its colour');
    await shot('7-colour');
    await tap('#colour [data-close]');
    await sleep(500);
    ok(!(await page.evaluate(() => document.querySelector('#colour').open)), 'Done closes the colour sheet');
    // Video sync (homectl/videosync.py): the living room PC says it can, so
    // the switch shows. A tap turns it on for this room, and with Netflix
    // open the line under it says the strip cannot copy that app.
    ok(await page.evaluate(() => !document.querySelector('.video-sync').hidden), 'the living room shows the Video sync switch');
    await page.locator('#video-sync').scrollIntoViewIfNeeded();
    await tap('#video-sync');
    await sleep(1500);
    const sync = () => page.evaluate(() => fetch('/videosync?room=living%20room').then(r => r.json()));
    ok((await sync()).on === true, 'a tap turns it on for the living room');
    await page.evaluate(() => fetch('/living-room/api/actions', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify({actions: [{type: 'launch', service: 'netflix'}]})}));
    let said = {};
    for (let t0 = Date.now(); Date.now() - t0 < 6000 && said.state !== 'protected'; await sleep(300)) said = await sync();
    await openTab('tv');
    await sleep(400);
    await openTab('lights');
    await sleep(1200);
    const line = await page.evaluate(() => { const n = document.querySelector('#video-sync-note'); return n.hidden ? '' : n.textContent; });
    ok(line === "This app locks its picture, so the strip can't copy it.", 'Netflix: the line says the strip cannot copy it', line || JSON.stringify(said));
    await shot('7-video-sync');
    await page.locator('#video-sync').scrollIntoViewIfNeeded();
    await tap('#video-sync');
    await sleep(1500);
    ok((await sync()).on === false, 'a second tap turns it off');
    await page.evaluate(() => fetch('/living-room/api/actions', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify({actions: [{type: 'home'}]})}));
  }
  await openTab('tv');

  ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  ok(bad.length === 0, 'no server errors', bad.slice(0, 3).join(' | '));
  await ctx.close();
}

// ------------------------------------------------------- the real chain
// The phone page of a real room server, with the real TV app behind it
// (tools/remote_real.py). Nothing here is pretend but the site: the YouTube
// tile opens a test menu, and a click on it plays a silent ten-minute film.
async function phoneReal(browser, url) {
  console.log('\n== the phone on the real chain (real taps, the real server, the real TV app)');
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  const errors = [], bad = [], posts = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('response', r => { if (r.status() >= 500) bad.push(`${r.status()} ${new URL(r.url()).pathname}`); });
  page.on('request', r => { if (r.method() === 'POST' && /\/actions$/.test(new URL(r.url()).pathname)) posts.push(r.postData() || ''); });
  // `up` is 'video' while the playback keys are up: the small player
  // under the pad or the list, or the whole player (as in phoneRoom).
  const state = () => page.evaluate(() => {
    const faces = [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(',');
    const player = !document.querySelector('#player').hidden;
    return {up: player && ['browse', 'tube'].includes(faces) ? 'video' : faces, faces, player,
      pad: document.querySelector('#pad [data-pad][aria-pressed="true"]')?.dataset.pad || '',
      play: document.querySelector('#pl-play')?.getAttribute('aria-label') || '',
      title: document.querySelector('#pl-title')?.textContent || '',
      len: document.querySelector('#np-len')?.textContent || '',
      at: document.querySelector('#np-at')?.textContent || '',
      cc: document.querySelector('#np-captions')?.hidden ? 'none' : document.querySelector('#np-captions')?.getAttribute('aria-pressed'),
      next: !document.querySelector('#pl-next')?.hidden,
      full: document.querySelector('#np-full')?.getAttribute('aria-label') === 'Exit full screen' ? 'true' : 'false',
      back: document.querySelector('#back-key')?.getAttribute('aria-label') || '',
      toast: document.querySelector('#toast')?.hidden ? '' : document.querySelector('#toast-text')?.textContent || ''};
  });
  const until = async (test, ms) => {
    const t0 = Date.now();
    while (Date.now() - t0 < ms) { if (test(await state())) return Date.now() - t0; await sleep(50); }
    return -1;
  };
  const holds = async (want, ms) => {
    const seen = new Set(), t0 = Date.now();
    while (Date.now() - t0 < ms) { seen.add((await state()).up); await sleep(200); }
    return [...seen].every(f => f === want) ? '' : [...seen].join(' then ');
  };
  const shot = async name => { if (SHOTS) await page.screenshot({path: join(SHOTS, `real-${name}.png`)}); };
  const look = () => sleep(450);          // a person looks before they tap
  const tap = sel => page.tap(sel);
  const tapPad = async () => {
    await look();
    const b = await page.locator('#pad').boundingBox();
    await page.touchscreen.tap(b.x + b.width / 2, b.y + b.height * 0.55);
  };
  const secs = t => { const m = /^(\d+):(\d\d)$/.exec(t || ''); return m ? (+m[1]) * 60 + (+m[2]) : -1; };

  await page.goto(url);
  await wakeUp(page);
  let t = await until(s => s.up === 'home', 10000);
  ok(t >= 0, 'opens on Home while the TV is home', (await state()).up);
  await homeStaysPut(page, await ctx.newCDPSession(page), state);

  // "YouTube" here is the test menu. It opens on the YouTube face, and its
  // menu (with a trailer playing in a corner) never brings the playback
  // buttons. The Pointer key beside the search shows the pad.
  await tap('#apps [data-app="youtube"]');
  t = await until(s => s.up === 'tube', 3000);
  let s = await state();
  ok(t >= 0, 'YouTube opens on the YouTube face', `face ${s.up}, ${t} ms`);
  const drift = await holds('tube', 8000);
  ok(!drift, 'no playback buttons for 8 s on the real menu', drift);
  await shot('1-menu');
  await tap('.face-tube [data-pad-open]');
  s = await state();
  ok(s.up === 'browse' && s.pad === 'pointer', "the Pointer key shows the pad", `face ${s.up}, pad ${s.pad}`);

  // A tap on the pad clicks the TV: the film starts, and the phone follows.
  await tapPad();
  t = await until(s => s.up === 'video', 8000);
  ok(t >= 0 && (await state()).faces === 'browse', 'a tap that starts the film brings up the small player, under the pad', `${t} ms`);
  await until(s => s.len === '10:00', 4000);
  s = await state();
  ok(/The test film/.test(s.title) && s.len === '10:00', 'with its title and its length', `"${s.title}", ${s.len}`);
  // Back names the page behind, from the TV app's own read of it
  // (BrowserPanel.pageBehind): the menu the film was picked on. A TV app
  // without that read leaves a plain "Back". For a moment after the click
  // the key still says what it said on the menu ("Back to TV home").
  t = await until(s => s.back === 'Back to Test menu', 6000);
  ok(t >= 0, 'Back names the page behind, from the TV app\'s own read', `${(await state()).back}, ${t} ms`);
  ok(s.cc === 'false', 'a Captions button, because this film has captions', `captions ${s.cc}`);
  await shot('2-film');

  // Pause, and it stays paused on the TV.
  await look();
  await tap('#pl-play');
  t = await until(s => s.play === 'Play', 2000);
  ok(t >= 0, 'Pause turns into Play', (await state()).play);
  await sleep(2600);                      // past the next look at the TV
  const a = secs((await state()).at);
  await sleep(4200);
  const b = secs((await state()).at);
  s = await state();
  ok(s.up === 'video' && s.play === 'Play' && a === b, 'the TV really paused: the time stands still', `${a} s then ${b} s`);
  await tap('#pl-play');
  t = await until(s => s.play === 'Pause', 2500);
  await sleep(4500);
  const c = secs((await state()).at);
  ok(t >= 0 && c > b + 1, 'Play starts it again: the time moves', `${b} s then ${c} s`);

  // Captions and full screen answer with what the TV did, in the whole
  // player. Full screen is one key that says what a press does.
  await tap('#player-open');
  await until(s => s.faces === 'video', 1500);
  await look();
  await tap('#np-captions');
  t = await until(s => s.cc === 'true', 3000);
  ok(t >= 0, 'Captions turn on', `${t} ms`);
  await sleep(4500);
  ok((await state()).cc === 'true', 'and stay on at the next look');
  await tap('#np-full');
  t = await until(s => s.full === 'true', 3000);
  await sleep(4500);
  ok(t >= 0 && (await state()).full === 'true', 'Full screen is on, and stays on at the next look', `${t} ms`);
  await shot('3-full-screen');
  await tap('#np-full');
  t = await until(s => s.full === 'false', 3000);
  ok(t >= 0, 'the same key, now Exit full screen, takes it back', `${t} ms`);

  // The small player's Full screen key, under the pad. Done goes back to
  // the pad the player was opened over, not to the YouTube list.
  await tap('#player-done');
  t = await until(s => s.faces === 'browse', 1500);
  ok(t >= 0 && await page.locator('#pad-close').isVisible(), 'Done goes back to the pad the player was opened over', `face ${(await state()).faces}`);
  await look();
  await tap('#pl-full');
  t = await until(s => s.full === 'true', 4000);
  ok(t >= 0, 'the small player\'s Full screen key fills the screen with the film', `${t} ms`);
  await sleep(2200);
  await tap('#pl-full');
  t = await until(s => s.full === 'false', 4000);
  ok(t >= 0, 'and a second press takes it back', `${t} ms`);

  // The volume slider: finger down on the key, slide up, lift. The level
  // rides the Wi-Fi line at home and makes no request, so it is read where
  // it lands: the test's own TV says what its volume is.
  if (KEYS) {
    const touch = await ctx.newCDPSession(page);
    const tvLevel = async () => (await (await fetch(KEYS)).json()).volume;
    const had = await tvLevel();
    const slid = await slideVolume(page, touch, 46);
    ok(slid.shownIn < 250, 'the volume slider is up as the finger lands', `${slid.shownIn} ms`);
    ok(Number(slid.before) === had, 'it opens on the TV\'s own level', `phone ${slid.before}, TV ${had}`);
    let t0 = Date.now(), now = had;
    while (Date.now() - t0 < 4000 && (now = await tvLevel()) !== Number(slid.during)) await sleep(40);
    ok(now === Number(slid.during) && now > had && bad.length === 0, 'a slide sets the TV to the level the thumb stopped at',
      `TV ${had} to ${now}, phone ${slid.during}, ${Date.now() - t0} ms after the lift`);
    await tapBlank(page);
  }

  // Back leaves the film, and the YouTube face comes back over the menu.
  await tap('#pad-close');
  await until(s => s.faces === 'tube', 1500);
  await look();
  await homeTwice(page);
  t = await until(s => s.up === 'tube', 6000);
  ok(t >= 0 && t < 4500, 'Back from the film brings the YouTube face back', `${t} ms`);
  const calm = await holds('tube', 5000);
  ok(!calm, 'and it stays on the menu', calm);
  await shot('4-back-on-the-menu');

  // An app that moves its own highlight with the arrow keys (HBO Max in the
  // real rooms; a page of tiles here) opens on Arrows, and the phone's arrows
  // move the highlight on the TV. The first one wakes it.
  if (SELECTED) {
    const onTv = async () => (await (await fetch(SELECTED)).json()).text;
    const tvUntil = async (want, ms = 5000) => {
      const t0 = Date.now();
      while (Date.now() - t0 < ms) { if (await onTv() === want) return true; await sleep(150); }
      return false;
    };
    await page.locator('[data-home]:visible').first().tap();
    await until(s => s.up === 'home', 5000);
    await look();
    await tap('#apps [data-app="hbo"]');
    t = await until(s => s.up === 'browse' && s.pad === 'arrows', 5000);
    s = await state();
    ok(t >= 0, 'an app with its own highlight opens on Arrows', `face ${s.up}, pad ${s.pad}`);
    await sleep(2500);                    // the page loads on the TV
    await tap('#dpad [data-arrow="down"]');
    ok(await tvUntil('Banner'), 'the first arrow wakes the highlight on the TV, past the skip link', await onTv());
    await look();
    await tap('#dpad [data-arrow="down"]');
    ok(await tvUntil('Tile 1'), 'the next one moves it to the first tile', await onTv());
    await look();
    await tap('#dpad [data-arrow="right"]');
    ok(await tvUntil('Tile 2'), 'and Right goes tile to tile', await onTv());
    await shot('5-arrows');
  }

  ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  ok(bad.length === 0, 'no server errors', bad.slice(0, 3).join(' | '));
  await ctx.close();
}

// The living room TV itself (the LG): the power key and its sheet. The TV
// is the preview's pretend one (homectl/lgtv.py), set up for each case
// through POST /preview/lgtv.
async function livingTv(browser) {
  console.log('\n== the phone, the living room TV itself (real taps on /living-room/)');
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  const tv = set => page.evaluate(async b => (await fetch('/preview/lgtv', {method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify(b)})).json(), set);
  // The phone asks the TV itself only every half minute; coming back to the
  // page asks at once, which is what a person picking the phone up does.
  const lookAgain = () => page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  const read = () => page.evaluate(() => {
    const q = sel => document.querySelector(sel), text = sel => q(sel)?.textContent || '';
    const seen = sel => { const n = q(sel), r = n && n.getBoundingClientRect(); return Boolean(r && r.width > 2 && getComputedStyle(n).visibility === 'visible'); };
    // `face` is the phone's face, `tv` the TV's own (Home shows for both
    // Off and Screensaver since 2026-11-03).
    return {face: [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(','),
      tv: document.body.dataset.face, bar: ['#mode-key', '#lights-key', '#home-key', '#room-button'].every(seen),
      resting: document.body.classList.contains('resting'), off: text('#off-note'),
      toast: q('#toast').hidden ? '' : text('#toast-text'), waking: q('#power').classList.contains('waking'),
      key: q('#power').getAttribute('aria-label'), keyHidden: q('#power').hidden, title: text('#tv-sheet-title'),
      now: text('#now-title'), sub: text('#now-sub'), power: text('#tv-power-text'), note: text('#tv-power-note'),
      powerHidden: q('#tv-power').hidden, pairHidden: q('#tv-pair').hidden,
      inputs: [...document.querySelectorAll('#living-inputs [data-tv-input]')].map(b => b.dataset.name + (b.getAttribute('aria-pressed') === 'true' ? '*' : '')).join(' '),
      bedroomInputs: q('#inputs').hidden, sleepHidden: q('#tv-sleep-row').hidden, left: text('#sleep-left')};
  });
  const until = async (test, ms = 6000) => {
    let s;
    for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(80)) { s = await read(); if (test(s)) return s; }
    return s;
  };
  const tap = sel => page.tap(sel);
  const done = () => tap('#tv-sheet [data-close]');

  await page.goto(`http://127.0.0.1:${PORT}/living-room/`);
  await tv({paired: true, on: true, input: 'HDMI_1', wakes: true, delay: 0, silent: false});
  await lookAgain();
  let s = await until(x => x.key === 'Living room TV, on' && x.face === 'home');
  ok(!s.keyHidden && s.key === 'Living room TV, on', 'the power key is there and says the TV is on', s.key);

  await tap('#power');
  s = await until(x => x.inputs.includes('Jarvis*'));
  ok(s.title === 'Living room TV' && s.power === 'Turn the TV off', 'the sheet is the living room TV\'s', `${s.title}, ${s.power}`);
  ok(s.inputs === 'Jarvis* PS5' && s.bedroomInputs, 'its inputs are the TV\'s own, under the room\'s names', s.inputs);

  // The button lights at the tap and says "Switching to PS5…" until the
  // TV shows it, so each check waits for the landing.
  const landed = x => !x.note.startsWith('Switching');
  await tap('#living-inputs [data-tv-input="HDMI_2"]');
  s = await until(x => x.inputs === 'Jarvis PS5*', 1500);
  ok(s.inputs === 'Jarvis PS5*', 'PS5 lights at the tap', `${s.inputs}, ${s.note}`);
  s = await until(x => x.inputs === 'Jarvis PS5*' && landed(x));
  ok(s.inputs === 'Jarvis PS5*' && s.note === 'Showing PS5', 'PS5 turns the TV to the PS5', `${s.inputs}, ${s.note}`);
  ok(s.sub === 'The TV is on PS5', 'and the phone says the TV is not on Jarvis', s.sub);
  await tap('#living-inputs [data-tv-input="HDMI_1"]');
  s = await until(x => x.inputs === 'Jarvis* PS5' && landed(x) && !x.sub);
  ok(s.inputs === 'Jarvis* PS5' && !s.sub, 'Jarvis turns it back', `${s.inputs}, ${s.sub}`);

  // An app opened from the phone brings the TV to it, as in the bedroom.
  await tap('#living-inputs [data-tv-input="HDMI_2"]');
  await until(x => x.inputs === 'Jarvis PS5*' && landed(x));
  await done();
  await sleep(450);
  s = await until(x => x.sub === 'The TV is on PS5');
  await tap('#apps [data-app="youtube"]');
  s = await until(x => ['browse', 'tube'].includes(x.face) && !x.sub.includes('PS5'), 8000);
  const shows = await page.evaluate(async () => (await (await fetch('/living-tv')).json()).showing);
  ok(shows === 'Jarvis' && !s.sub.includes('PS5'), 'an app opened while the TV shows the PS5 turns the TV to Jarvis', `the TV shows ${shows}; the phone says "${s.sub}"`);
  await tap('#home-key');
  await until(x => x.face === 'home');
  await tap('#power');
  await until(x => x.inputs.includes('Jarvis*'));

  await tap('#tv-sheet [data-sleep="30"]');
  s = await until(x => x.left === '30 min left' && /Sleep in 30/.test(x.sub));
  ok(s.left === '30 min left' && /Sleep in 30/.test(s.sub), 'the sleep timer starts', `${s.left}, ${s.sub}`);

  await tap('#tv-power');
  s = await until(x => x.tv === 'off' && x.now === 'TV is off', 9000);
  ok(s.tv === 'off' && s.key === 'Living room TV, off', 'Turn the TV off: the top row says "TV is off"', `${s.tv}, ${s.key}, ${s.now}`);
  ok(!s.left && !s.sub, 'and ends the sleep timer', `${s.left} ${s.sub}`);
  await done();
  await sleep(450);
  s = await read();
  ok(s.resting && s.bar && /^double tap to turn on$/i.test(s.off), 'with the TV off the phone shows "Double tap to turn on" and keeps the bar', `resting ${s.resting}, bar ${s.bar}, "${s.off}"`);

  // A TV that does not answer the wake never comes on.
  await tv({wakes: false, delay: 1});
  await doubleTap(page);
  s = await until(x => /did not turn on/.test(x.toast), 12000);
  ok(s.tv === 'off' && s.toast === 'The TV did not turn on. Try its own remote once.', 'a TV that will not wake says so in a toast', `${s.tv}, "${s.toast}"`);
  s = await until(x => /did not turn on/.test(x.off), 3000);
  ok(/did not turn on/.test(s.off) && !s.waking, 'and the wake page says it did not turn on', `"${s.off}", pulsing ${s.waking}`);

  await tv({wakes: true, delay: 1});
  await sleep(450);
  // A double tap on the picture turns an off TV on (Chris, 2026-11-06:
  // "Bring back the tab to wake").
  await doubleTap(page);
  s = await until(x => x.off === 'Turning on…', 3000);
  ok(s.now === 'Waking the TV…' && s.off === 'Turning on…', 'a double tap on the picture wakes the TV', `${s.now}, "${s.off}"`);
  ok(!(await page.evaluate(() => document.querySelector('#tv-sheet').open)), 'and opens no sheet');
  s = await until(x => x.key === 'Living room TV, on' && x.tv !== 'off' && x.now !== 'Waking the TV…', 12000);
  ok(s.key === 'Living room TV, on' && s.tv !== 'off' && !s.waking, 'and the phone follows it on', `${s.key}, ${s.tv}, ${s.now}`);
  // An app on the TV, for the check below (the Off face opened one itself
  // until 2026-10-26).
  await sleep(450);
  await tap('#apps [data-app="netflix"]');
  s = await until(x => x.face !== 'home' && x.face !== 'off', 6000);

  // The LG is silent when it is off, and when it fell off the Wi-Fi. With
  // an app open the phone must keep that app's buttons.
  await tv({silent: true});
  await lookAgain();
  s = await until(x => x.sub.includes('The TV is not answering'));
  ok(s.tv !== 'off' && s.sub.includes('The TV is not answering'), 'a TV that stops answering keeps the open app\'s buttons', `${s.tv}, ${s.sub}`);
  await tap('#home-key');
  s = await until(x => x.tv === 'off', 9000);
  ok(s.tv === 'off' && s.face === 'home', 'and with nothing open it counts as off, on Home', `${s.tv}, ${s.face}`);

  await tv({silent: false, paired: false});
  await lookAgain();
  s = await until(x => x.tv === 'home' && x.key === 'Living room TV');
  ok(s.tv === 'home' && s.key === 'Living room TV', 'a TV that is not connected changes nothing on the remote', `${s.face}, ${s.key}`);
  await tap('#power');
  s = await until(x => !x.pairHidden);
  ok(!s.pairHidden && s.powerHidden && s.sleepHidden, 'its sheet has Connect and nothing else', JSON.stringify([s.pairHidden, s.powerHidden, s.sleepHidden]));
  await tap('#tv-pair');
  s = await until(x => x.pairHidden && x.inputs.includes('Jarvis'));
  ok(s.pairHidden && !s.powerHidden && s.key === 'Living room TV, on', 'Connect connects it', `${s.key}, ${s.inputs}`);
  if (SHOTS) await page.screenshot({path: join(SHOTS, 'living-tv-sheet.png')});

  await tv({paired: true, on: true, input: 'HDMI_1', wakes: true, delay: 0, silent: false});
  ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  await ctx.close();
}

// A narrow phone, 320 px: the app tiles keep to their columns. A tile has a
// 16:9 shape and a floor of 62 px for its height, and that pair made it
// 110 px wide in a 91 px column: over the next tile, and 4 px past the edge
// of Home (found 2026-10-04, with the fault above).
async function narrowHome(browser) {
  console.log('\n== the phone, 320 px wide (real taps on /remote)');
  const ctx = await browser.newContext({viewport: {width: 320, height: 568}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  if (CSS) await ctx.route('**/remote.css*', route => route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: readFileSync(CSS, 'utf8')}));
  if (JS) await ctx.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  const state = () => page.evaluate(() => ({
    up: [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(',')}));
  await page.goto(`http://127.0.0.1:${PORT}/remote`);
  await wakeUp(page);
  for (const t0 = Date.now(); Date.now() - t0 < 8000 && (await state()).up !== 'home';) await sleep(50);
  await sleep(600);
  const got = await page.evaluate(() => {
    const f = document.querySelector('.face-home');
    const t = [...document.querySelectorAll('#apps .app')].slice(0, 3).map(e => e.getBoundingClientRect());
    return {wider: f.scrollWidth - f.clientWidth, tiles: t.length,
      over: t.length === 3 ? Math.round(Math.max(t[0].right - t[1].left, t[1].right - t[2].left) * 10) / 10 : 0};
  });
  ok((await state()).up === 'home' && got.tiles === 3, 'Home comes up with its apps', `${(await state()).up}, ${got.tiles} tiles`);
  ok(got.wider <= 0, 'nothing on Home is wider than Home', `${got.wider} px wider`);
  ok(got.over <= 0, 'no app tile lies over the next one', got.over > 0 ? `${got.over} px over` : `${-got.over} px between them`);
  if (SHOTS) await page.screenshot({path: join(SHOTS, 'narrow-1-home.png')});
  await ctx.close();
}

// The Screensaver button and Wake. The TV says its screensaver is up, or
// gone, most of a second after the press (the pretend bedroom TV does too),
// so a read in between has the old answer. The phone must not believe it:
// each press changes the face once, and it stays (Chris, 2026-10-05: "it's
// flickering all over in the remote app too").
// "Hands off the TV" (Settings), the bedroom's lock. On 2026-10-26 a stray
// tap on its row's words switched it on, and for two hours every app came up
// as a card in the middle of the TV. Now only the switch flips it, and the
// top row says "Hands off" on every screen while it is on.
async function handsOffRow(browser, url) {
  console.log(`\n== the phone, Hands off the TV (real taps on ${new URL(url).pathname})`);
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  await page.goto(url);
  const lock = on => page.evaluate(async on => {
    const tok = document.body.dataset.token, headers = {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'};
    if (tok && !tok.startsWith('__')) headers.Authorization = 'Bearer ' + tok;
    const r = on == null ? await fetch('/tv/lock', {headers}) : await fetch('/tv/lock', {method: 'POST', headers, body: JSON.stringify({on, by: 'robot', why: on ? 'the robot' : ''})});
    return (await r.json()).locked;
  }, on);
  const sub = () => page.evaluate(() => document.querySelector('#now-sub').textContent);
  const until = async (test, ms = 4000) => { for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(100)) if (await test()) return true; return false; };
  try {
    await settledFace(async () => ({up: await page.evaluate(() => document.body.dataset.face)}));
    ok(!/Hands off/.test(await sub()), 'with Hands off off, the top row says nothing of it', await sub());
    await lock(true);
    // Settings reads the TV again, the lock with it.
    await goScreen(page, 'settings');
    ok(await until(async () => /Hands off/.test(await sub())), 'with Hands off on, the top row says "Hands off"', await sub());
    ok(await page.locator('#hands-off').isChecked(), 'and the switch in Settings is on');
    // A tap on the row's words does nothing.
    await page.locator('#hands-off').locator('xpath=..').locator('.lines > span').first().tap();
    await sleep(900);
    ok(await page.locator('#hands-off').isChecked() && await lock() === true, 'a tap on the words "Hands off the TV" leaves it on');
    // The switch itself turns it off.
    await page.locator('#hands-off').tap();
    ok(await until(async () => await lock() === false), 'a tap on the switch turns it off');
    ok(await until(async () => !/Hands off/.test(await sub())), 'and the top row stops saying "Hands off"', await sub());
    ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  } finally {
    await lock(false).catch(() => {});
    await ctx.close();
  }
}

// The bedroom's Night and Morning chip on Home, the room key's hold, and
// the Alarms screen (design/WAKE_AND_SLEEP.md, "How the pieces talk").
// Chris, 2026-10-28: "make it so that it is very obvious and stands out,
// maybe its fully shaded blue with stars and a moon". The pretend room
// (tools/remote_preview.py) answers /wake, /wake/start and /night as the
// contract says, with the alarm at the next 8:35 whatever the day.
async function wakeChips(browser, dark = false) {
  console.log(`\n== the phone, Night, Morning and Alarms${dark ? ', dark' : ''} (real taps on /remote and /living-room/)`);
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
    colorScheme: dark ? 'dark' : 'light'});
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  if (CSS) await ctx.route('**/remote.css*', route => route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: readFileSync(CSS, 'utf8')}));
  if (JS) await ctx.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  const base = `http://127.0.0.1:${PORT}`;
  const errors = [], asked = [];
  const pretend = async (reset = false) => (await (await fetch(base + '/preview/wake', {method: 'POST',
    headers: {'Content-Type': 'application/json'}, body: JSON.stringify({reset})})).json()).asked;
  await pretend(true);
  // A page on Home, every request it makes written down.
  const open = async path => {
    const page = await ctx.newPage();
    page.on('pageerror', e => errors.push(e.message));
    page.on('request', r => {
      const p = new URL(r.url()).pathname;
      if (/^\/(wake|night|presets\/apply|tvos\/api\/actions)/.test(p)) asked.push({method: r.method(), path: p, body: r.postData() || ''});
    });
    await page.goto(base + path);
    const face = () => page.evaluate(() => document.body.dataset.face);
    // The living room rests on its screensaver after its own hold, below.
    const start = await settledFace(async () => ({up: await face()}));
    if (start === 'off' || start === 'screensaver') await wakeUp(page);
    else if (start !== 'home') await page.locator('[data-home]:visible').first().tap();
    for (const t0 = Date.now(); Date.now() - t0 < 8000 && await face() !== 'home';) await sleep(80);
    await sleep(900);            // a face that came up by itself takes presses now
    return page;
  };
  const chip = page => page.evaluate(() => {
    const b = document.querySelector('#home-looks > button');
    if (!b) return null;
    const css = getComputedStyle(b), r = b.getBoundingClientRect();
    return {mode: b.dataset.mode || '', text: [...b.childNodes].map(n => n.textContent.trim()).filter(Boolean).join(' '), fill: css.backgroundImage,
      edge: css.borderTopColor, art: Boolean(b.querySelector('svg.art use[href="#i-night"], svg.art use[href="#i-sun"]')),
      nightLook: document.querySelectorAll('#home-looks [data-look="night"]').length, inside: r.left >= 0 && r.right <= innerWidth};
  });
  const toast = page => page.evaluate(() => document.querySelector('#toast').hidden ? '' : document.querySelector('#toast-text').textContent);
  const until = async (test, ms = 4000) => { for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(80)) if (await test()) return true; return false; };
  const sent = (method, path) => asked.filter(a => a.method === method && a.path === path);
  const shot = async (page, name) => {
    if (!SHOTS) return;
    await page.evaluate(() => document.querySelector('#home-looks-head').scrollIntoView({block: 'center'}));
    await sleep(500);
    await page.screenshot({path: join(SHOTS, `wake${dark ? '-dark' : ''}-${name}.png`)});
  };
  try {
    // The bedroom: Night stands first, blue, with the alarm's time.
    let page = await open('/remote');
    ok(await until(async () => /8:35/.test((await chip(page))?.text || '')), 'the bedroom\'s first chip on Home is Night with the alarm\'s time', JSON.stringify(await chip(page)));
    let c = await chip(page);
    ok(c.mode === 'night' && /^Night 8:35$/.test(c.text) && /linear-gradient/.test(c.fill) && c.art && c.inside,
      'it is a filled blue chip with a moon and stars, and it fits on the screen', JSON.stringify(c));
    ok(c.nightLook === 0, 'the plain Night look steps out of the row for it', `${c.nightLook} left`);
    await shot(page, '1-night');
    // A tap sends Night, says so, and the chip turns to Morning at once.
    asked.length = 0;
    await page.locator('#home-looks [data-mode="night"]').tap();
    ok(await until(async () => sent('POST', '/night').length === 1), 'a tap on Night sends POST /night', JSON.stringify(asked.map(a => a.path)));
    ok(await until(async () => await toast(page) === 'Good night'), 'and says "Good night"', await toast(page));
    ok(await until(async () => (await chip(page))?.mode === 'morning', 1000), 'the chip is Morning at once while the room sleeps', JSON.stringify(await chip(page)));
    ok(!sent('POST', '/presets/apply').length, 'Night does not also apply the old Night look');
    await shot(page, '2-morning');
    // The Mini says nothing of the black yet, so the phone's word stands
    // past its six seconds, and it reads /wake on no clock of its own.
    await sleep(1500);
    const reads = sent('GET', '/wake').length;
    await sleep(5500);
    c = await chip(page);
    ok(c.mode === 'morning' && /^Morning$/.test(c.text), 'Morning stays after six seconds, with no word on the screen but "Morning"', JSON.stringify(c));
    ok(sent('GET', '/wake').length === reads, 'Home does not read /wake again while it sits', `${sent('GET', '/wake').length - reads} more reads`);
    // A press on the TV lifts the black, and the chip is Night again.
    await page.tap('#home-key');
    ok(await until(async () => (await chip(page))?.mode === 'night'), 'a press on the TV brings Night back', JSON.stringify(await chip(page)));
    // Morning starts the wake up now.
    await page.locator('#home-looks [data-mode="night"]').tap();
    await until(async () => (await chip(page))?.mode === 'morning', 1000);
    await sleep(800);            // the Night tap's own read of /wake lands
    asked.length = 0;
    await page.locator('#home-looks [data-mode="morning"]').tap();
    const modes = new Set();
    for (const t0 = Date.now(); Date.now() - t0 < 1500; await sleep(60)) modes.add((await chip(page))?.mode);
    ok(sent('POST', '/wake/start').length === 1, 'a tap on Morning sends POST /wake/start', JSON.stringify(asked.map(a => a.path)));
    ok(await until(async () => await toast(page) === 'Good morning'), 'and says "Good morning"', await toast(page));
    ok(await until(async () => sent('GET', '/wake').length > 0) && (await chip(page))?.mode === 'morning' && [...modes].join() === 'morning',
      'the sunrise it starts keeps the chip on Morning, with no blink to Night', [...modes].join(' then '));
    await page.close();
    await pretend(true);
    // The room key's hold is the same Night in the bedroom.
    page = await open('/remote');
    asked.length = 0;
    const touch = await ctx.newCDPSession(page);
    const key = await page.locator('#room-button').boundingBox();
    const kx = key.x + key.width / 2, ky = key.y + key.height / 2;
    await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x: kx, y: ky}]});
    await sleep(850);
    await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    ok(await until(async () => sent('POST', '/night').length === 1), 'holding the room key in the bedroom sends POST /night', JSON.stringify(asked.map(a => a.path)));
    ok(!sent('POST', '/presets/apply').length && await page.evaluate(() => document.body.dataset.room) === 'bedroom',
      'and no look, and the room stays the bedroom', JSON.stringify(asked.map(a => a.path)));
    await page.tap('#home-key');
    await until(async () => (await chip(page))?.mode === 'night');
    // The Alarms screen (2026-12-25), from its card on Lights and from Settings.
    const pic = async name => { if (SHOTS) { await sleep(450); await page.screenshot({path: join(SHOTS, `alarms${dark ? '-dark' : ''}-${name}.png`)}); } };
    const set = body => fetch(base + '/preview/wake', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const text = sel => page.evaluate(q => document.querySelector(q).textContent, sel);
    const list = () => page.evaluate(() => [...document.querySelectorAll('.al-item')].map(n => ({time: n.querySelector('.t').textContent,
      line: n.querySelector('.d').textContent, on: n.querySelector('input').checked})));
    const posts = () => sent('POST', '/wake').map(x => JSON.parse(x.body));
    const turn = async (sel, by) => { await page.locator(sel).focus(); for (let i = 0; i < Math.abs(by); i++) await page.keyboard.press(by > 0 ? 'ArrowDown' : 'ArrowUp'); await sleep(200); };
    await page.locator('#lights-key').tap();
    ok(await until(async () => /8:35 AM/.test(await text('#alarms-card-line'))), 'the Lights screen has an Alarms card with the next alarm', await text('#alarms-card-line'));
    await page.evaluate(() => document.querySelector('#open-alarms').scrollIntoView({block: 'center'}));
    await pic('1-card');
    await page.locator('#open-alarms').tap();
    ok(await until(async () => (await list()).length === 1 && /8:35/.test(await text('#al-time'))), 'a tap opens the list, with the next alarm on top', JSON.stringify(await list()));
    ok(await text('#al-when') === 'Sunrise at 8:15 AM', 'and when its sunrise starts', await text('#al-when'));
    // A weekend alarm, made the way he would.
    asked.length = 0;
    await page.locator('#alarm-add').tap();
    await until(async () => page.locator('#alarm-sheet').isVisible());
    await pic('2-add');
    await turn('#al-hour', 2);
    await turn('#al-minute', 15);
    await page.locator('#al-days [data-day="5"]').tap();
    await page.locator('#al-days [data-day="6"]').tap();
    ok(await text('#al-days-text') === 'Weekends', 'two day buttons read Weekends', await text('#al-days-text'));
    await page.locator('#al-rise [data-rise="30"]').tap();
    ok(await text('#al-rise-text') === 'Starts at 9:45 AM', 'the sunrise line follows the wheels', await text('#al-rise-text'));
    await page.locator('#al-tv').tap();
    ok(await page.locator('#al-music').isDisabled(), 'no TV means no music');
    await page.locator('#al-rise [data-rise="0"]').tap();
    ok(await page.locator('#alarm-save').isDisabled(), 'an alarm that does nothing cannot be saved');
    await page.locator('#al-rise [data-rise="30"]').tap();
    await pic('3-weekend');
    await page.locator('#alarm-save').tap();
    ok(await until(async () => (await list()).length === 2), 'Save adds it to the list', JSON.stringify(await list()));
    const added = posts().find(x => x.action === 'add')?.alarm;
    ok(added && added.time === '10:15' && added.days.join() === '5,6' && added.sunrise === 30 && !added.tv && !added.music, 'with the time, days and sunrise he picked', JSON.stringify(added));
    await until(async () => !(await page.locator('#alarm-sheet').isVisible()));
    await pic('4-list');
    // Skip, and take it back.
    await page.locator('#al-skip').tap();
    ok(await until(async () => await page.locator('#al-skipped').isVisible()), 'Skip leaves a line that says so', await text('#al-skipped-text'));
    await pic('5-skipped');
    await page.locator('#al-undo').tap();
    ok(await until(async () => !(await page.locator('#al-skipped').isVisible())), 'and Undo brings it back');
    // The switch, then a change of time, then Delete.
    await page.locator('.al-item input').first().tap();
    ok(await until(async () => (await list())[0].on === false), 'the switch turns one alarm off', JSON.stringify(await list()));
    await page.locator('.al-item > button').first().tap();
    await until(async () => page.locator('#alarm-sheet').isVisible());
    await sleep(350);
    ok(await page.evaluate(() => ['#al-hour', '#al-minute', '#al-half'].map(q => document.querySelector(q).getAttribute('aria-valuetext')).join()) === '8,35,AM', 'a tap on an alarm opens it at its own time');
    await turn('#al-hour', -1);
    await turn('#al-minute', 10);
    await page.locator('#alarm-save').tap();
    ok(await until(async () => (await list())[0].time === '7:45AM' && (await list())[0].on), 'a new time is saved and the alarm is on', JSON.stringify(await list()));
    await until(async () => !(await page.locator('#alarm-sheet').isVisible()));
    await page.locator('.al-item > button').nth(1).tap();
    await until(async () => page.locator('#al-delete').isVisible());
    await page.evaluate(() => { const d = document.querySelector('#alarm-sheet'); d.scrollTop = d.scrollHeight; });
    await pic('6-edit');
    await page.locator('#al-delete').tap();
    ok(await until(async () => (await list()).length === 1), 'Delete takes it off the list', JSON.stringify(await list()));
    await until(async () => !(await page.locator('#alarm-sheet').isVisible()));
    // While the lights rise, and while it rings.
    for (const [state, kind, button, path] of [['sunrise', 'Sunrise now', 'Skip', '/wake'], ['ringing', 'Now', 'Stop', '/wake/stop']]) {
      await set({state});
      await page.locator('#alarms-done').tap();
      await until(async () => !(await page.locator('#alarms').isVisible()));
      await page.locator('#open-alarms').tap();
      ok(await until(async () => await text('#al-kind') === kind) && await text('#al-skip') === button, `${state}: it says "${kind}" with ${button}`, `${await text('#al-kind')}, ${await text('#al-skip')}`);
      await pic('7-' + state);
      asked.length = 0;
      await page.locator('#al-skip').tap();
      ok(await until(async () => sent('POST', path).length === 1), `${button} sends POST ${path}`, JSON.stringify(asked.map(x => x.path)));
      await until(async () => await text('#al-kind') !== kind);
    }
    ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'nothing is wider than the phone');
    await page.locator('#alarms-done').tap();
    await until(async () => !(await page.locator('#alarms').isVisible()));
    await goScreen(page, 'settings');
    ok(await until(async () => /7:45 AM/.test(await text('#wake-line'))), 'Settings has the same Alarms, with the next one', await text('#wake-line'));
    await page.locator('#wake-row').tap();
    ok(await until(async () => await page.locator('#alarms').isVisible()), 'and opens the same screen');
    await page.locator('#alarms-done').tap();
    await until(async () => !(await page.locator('#alarms').isVisible()));
    // Home shows the new time. The Skip above took tomorrow's: put it back.
    await fetch(base + '/wake', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({action: 'undo', id: 'first'})});
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
    await goScreen(page, 'tv');
    ok(await until(async () => /^Night 7:45$/.test((await chip(page))?.text || ''), 6000), 'Home\'s Night chip shows the new time', JSON.stringify(await chip(page)));
    await page.close();
    // A page that opens while the room sleeps learns it from the bedroom's
    // status, `night: true`. The Mini does not send it yet (2026-10-28), so
    // this robot adds it, to prove the phone reads it once it comes.
    await pretend(true);
    const night = async route => {
      const r = await route.fetch(), body = await r.json();
      await route.fulfill({response: r, json: {...body, night: true}});
    };
    await ctx.route('**/tvos/api/status', night);
    page = await open('/remote');
    ok(await until(async () => (await chip(page))?.mode === 'morning'), 'a bedroom status with `night` opens on Morning', JSON.stringify(await chip(page)));
    await page.close();
    await ctx.unroute('**/tvos/api/status', night);
    // /wake that does not answer: a plain Night, never broken.
    const isWake = u => new URL(u).pathname === '/wake';
    const down = route => route.fulfill({status: 502, contentType: 'application/json', body: '{"ok":false,"error":"down"}'});
    await ctx.route(isWake, down);
    page = await open('/remote');
    await sleep(800);
    c = await chip(page);
    ok(c && c.mode === 'night' && c.text === 'Night', 'with /wake down the chip is a plain Night, no time', JSON.stringify(c));
    await page.close();
    await ctx.unroute(isWake, down);
    // The living room: no Night chip, no Wake up, and its hold is as before.
    page = await open('/living-room/');
    await sleep(1200);
    c = await chip(page);
    ok(!c || !c.mode, 'the living room has no Night chip', JSON.stringify(c));
    await goScreen(page, 'settings');
    await sleep(600);
    ok(await page.locator('#wake-row').isVisible(), 'its Settings have the same Alarms');
    // Back to the TV screen, where the room key's hold is checked and Home
    // wakes the TV below.
    await goScreen(page, 'tv');
    await sleep(400);
    asked.length = 0;
    const lkey = await page.locator('#room-button').boundingBox();
    const ltouch = await ctx.newCDPSession(page);
    await ltouch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [{x: lkey.x + lkey.width / 2, y: lkey.y + lkey.height / 2}]});
    await sleep(850);
    await ltouch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
    ok(await until(async () => sent('POST', '/presets/apply').some(a => /living_room_off/.test(a.body))) && !sent('POST', '/night').length,
      'and its hold applies its own night look, and never /night', JSON.stringify(asked.map(a => a.path + ' ' + a.body.slice(0, 60))));
    // The hold put the living room on its screensaver. The checks after
    // this one expect its Home, so it wakes again.
    const lface = () => page.evaluate(() => document.body.dataset.face);
    if (await until(async () => await lface() === 'screensaver', 6000)) await wakeUp(page);
    ok(await until(async () => await lface() === 'home', 8000), 'Home wakes the living room again', await lface());
    await page.close();
    ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  } finally {
    await pretend(true).catch(() => {});
    await ctx.close();
  }
}

async function saverFaces(browser, room, url) {
  console.log(`\n== the phone, the screensaver, ${room} (real taps on ${new URL(url).pathname})`);
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  await page.goto(url);
  const face = () => page.evaluate(() => document.body.dataset.face);
  const until = async (want, ms = 8000) => {
    let f;
    for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(80)) { f = await face(); if (f === want) return f; }
    return f;
  };
  // The pretend bedroom TV starts off, as the real one often is. A TV left
  // on an app goes home first.
  const start = await wakeUp(page);
  if (start !== 'home' && start !== 'off' && start !== 'screensaver') await page.locator('[data-home]:visible').first().tap();
  ok(await until('home') === 'home', 'the phone starts on Home');
  await sleep(1200);          // the face that came up by itself takes presses now
  // Every face the phone shows from here on, in order.
  await page.evaluate(() => {
    // Only a change: the phone sets the same face again on every read of
    // the TV, and with the real TV app one such read landed between two
    // checks and read as the screensaver coming back (2026-10-26).
    window.__faces = [];
    let last = document.body.dataset.face;
    new MutationObserver(() => { const f = document.body.dataset.face; if (f !== last) window.__faces.push(last = f); })
      .observe(document.body, {attributes: true, attributeFilter: ['data-face']});
  });
  const seen = async () => {
    const all = await page.evaluate(() => window.__faces.splice(0));
    return all.filter((f, i) => f !== all[i - 1]);
  };
  await page.tap('[data-go="screensaver"]');
  await sleep(4500);          // past the reads at 0.5, 2 and 3 seconds
  let got = await seen();
  ok(got.join(' ') === 'screensaver', 'Screensaver puts up the Screensaver buttons once, and they stay', got.join(' > '));
  // While the TV sleeps the phone is the picture, "Double tap to wake" and
  // the bar (Chris, 2026-11-06: "Bring back the tab to wake and just add a
  // feature that allows me to use the menu bar at the bottom still"). The
  // top row and Home's page step away.
  const looks = () => page.evaluate(() => {
    const shows = q => { const n = document.querySelector(q); return Boolean(n && n.getClientRects().length && getComputedStyle(n).visibility === 'visible'); };
    return {resting: document.body.classList.contains('resting'),
      bar: ['#mode-key', '#lights-key', '#home-key', '#vol-key', '#room-button'].filter(shows).length,
      top: ['#now', '.room-title'].filter(shows).length, power: shows('#power'),
      apps: [...document.querySelectorAll('#apps .app')].filter(b => shows('#apps') && b.getClientRects().length).length,
      words: document.querySelector('#off-note').textContent.trim()};
  });
  const page1 = await looks();
  ok(page1.resting && page1.bar === 5 && !page1.top && page1.power && !page1.apps && /^double tap to wake$/i.test(page1.words),
    'on the screensaver the phone shows the picture, "Double tap to wake", the power key and the bar', JSON.stringify(page1));
  if (SHOTS) await page.screenshot({path: join(SHOTS, `saver-${room.split(',')[0]}-asleep.png`)});
  // The power key works on the wake page (Chris, 2026-12-11): a tap opens
  // the TV's sheet, and the wake page is still there after Done.
  await page.tap('#power');
  await sleep(500);
  const sheetUp = await page.evaluate(() => document.querySelector('#tv-sheet').open);
  if (sheetUp) await page.tap('#tv-sheet [data-close]');
  await sleep(400);
  ok(sheetUp && (await looks()).resting, 'a tap on the power key opens the TV sheet on the wake page', `sheet ${sheetUp}`);
  const sent = [];
  page.on('request', r => { if (r.method() === 'POST' && /\/(actions|tv|wake)$/.test(new URL(r.url()).pathname)) sent.push(r.postData() || ''); });
  // Lights, with the TV asleep: the Lights key opens them, and the TV
  // stays asleep.
  sent.length = 0;
  await page.tap('#lights-key');
  await sleep(900);
  const lit = await page.evaluate(() => !document.querySelector('[data-panel="lights"]').hidden && document.body.dataset.open === 'lights');
  got = await seen();
  ok(lit && !got.length && !sent.length, 'the Lights key opens Lights while the TV sleeps, and the TV stays asleep',
    `lights ${lit}, ${got.join(' > ') || 'no change'}, ${sent.length} sent`);
  await page.tap('#mode-key');
  await sleep(600);
  // Back on the TV screen it is the wake page again. A double tap wakes
  // the TV: Home comes once, and the click of the second tap opens no app.
  ok((await looks()).resting, 'back from Lights, the wake page is there again');
  sent.length = 0;
  await doubleTap(page);
  await sleep(4500);
  got = await seen();
  const opened = sent.filter(d => /"type":\s*"(open|app|launch)"|"app":/.test(d));
  ok(got.join(' ') === 'home' && !opened.length && !(await looks()).resting, 'a double tap wakes the TV, opens no app, and shows Home',
    `${got.join(' > ') || 'no change'}, ${opened.length} opened`);
  // Home wakes it too.
  await page.locator('#home-key').tap();
  await until('home');
  await sleep(1200);
  await page.tap('[data-go="screensaver"]');
  await sleep(4500);
  await seen();
  sent.length = 0;
  await page.locator('#home-key').tap();
  await sleep(3000);
  got = await seen();
  const opens = sent.filter(d => /"type":\s*"(open|app|launch)"|"app":/.test(d));
  ok(got.join(' ') === 'home' && opens.length === 0, 'Home wakes the TV: Home comes once and stays, and no app opens', (got.join(' > ') || 'no change') + (opens.length ? ' | sent ' + opens.join(' ').slice(0, 120) : ''));
  ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  await ctx.close();
}

// The games on both TVs: the Games button, the five names, and
// the game pad that takes the remote's place while a game is up. Real taps
// at two phone sizes. What the phone sent is read off its own requests.
async function gamesPad(browser, width, height) {
  console.log(`\n== the games, on a phone ${width} px wide (real taps on /living-room/)`);
  const ctx = await browser.newContext({viewport: {width, height}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  const page = await ctx.newPage();
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  if (CSS) await ctx.route('**/remote.css*', route => route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: readFileSync(CSS, 'utf8')}));
  if (JS) await ctx.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  const sent = [];
  page.on('request', r => {
    if (r.method() !== 'POST' || !r.url().endsWith('/living-room/api/actions')) return;
    try { for (const a of JSON.parse(r.postData()).actions) if (a.type !== 'media') sent.push(a.type === 'key' ? a.key : a.type === 'game' ? 'game:' + (a.id || '') : a.type === 'launch' ? 'launch:' + a.service : a.type); } catch {}
  });
  const state = () => page.evaluate(() => ({
    up: [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(','),
    title: document.querySelector('#now-title').textContent}));
  const face = async (want, ms = 4000) => { for (const t0 = Date.now(); Date.now() - t0 < ms && (await state()).up !== want;) await sleep(40); return (await state()).up; };
  const tag = `games-${width}`;

  // The bedroom has the same games: the button, a game, the pad, and Home.
  await page.goto(`http://127.0.0.1:${PORT}/remote`);
  await wakeUp(page);
  await face('home', 8000);
  await sleep(500);
  ok(!await page.evaluate(() => document.querySelector('[data-go=games]').hidden), 'the bedroom remote has the Games button');
  await page.locator('[data-go=games]').scrollIntoViewIfNeeded();
  await page.tap('[data-go=games]');
  await sleep(900);
  await page.tap('[data-game=tennis]');
  const bed = await face('game');
  await sleep(1800);   // past the next read of the TV, which must agree
  const bedNow = await state();
  ok(bed === 'game' && bedNow.up === 'game' && bedNow.title === 'Tennis', 'a tap on Tennis brings up the game pad in the bedroom, and it stays', `${bedNow.up}: ${bedNow.title}`);
  await page.tap('[data-game-key=enter]');
  await page.tap('[data-game-key=back]');
  await sleep(400);
  ok((await state()).up === 'game', 'OK and Pause keep the pad');
  await page.locator('[data-home]:visible').first().tap();
  ok(await face('home', 6000) === 'home', 'Home closes the game in the bedroom');

  // Smiski Island (T071, T072): its own button, its own face, Today and back.
  await sleep(500);
  ok(!await page.evaluate(() => document.querySelector('#open-island').hidden), 'the bedroom remote has the Island button');
  await page.locator('#open-island').scrollIntoViewIfNeeded();
  // Your Smiski's dot (T029c): the island's state says where it is. A
  // pretend answer puts it at the Square first, and later at the Pier.
  let isleAt = 'qs';
  await ctx.route('**/island/state*', r => r.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(
    {ok: true, player: 'owner', smiski: {name: 'Pip', state: 'out', where: isleAt}, step: 'out', can: []})}));
  await page.tap('#open-island');
  const isle = await face('island');
  await sleep(1800);   // past the next read of the TV, which must agree
  const isleNow = await state();
  ok(isle === 'island' && isleNow.up === 'island' && isleNow.title === 'Island', 'a tap on Island brings up the island face, and it stays', `${isleNow.up}: ${isleNow.title}`);
  const pad = await page.locator('#island-pad').boundingBox();
  ok(pad && pad.height >= 160 && pad.width >= width - 80, 'the island face has a pad to drag on', pad && `${Math.round(pad.width)} by ${Math.round(pad.height)}`);
  // A finger that moves for two seconds (T073b): no more than 10 looks a
  // second leave the phone, the newest last, and a let go after it.
  const isl = [];
  const onIsland = r => {
    if (r.method() !== 'POST') return;
    try { for (const a of JSON.parse(r.postData() || '{}').actions || []) if (a.type === 'island') isl.push({t: Date.now(), a}); } catch {}
  };
  page.on('request', onIsland);
  if (pad) {
    const cx = pad.x + pad.width / 2, cy = pad.y + pad.height / 2;
    await page.mouse.move(cx, cy);
    await page.mouse.down();
    for (let i = 0; i < 120; i++) { await page.mouse.move(cx + 60 * Math.sin(i / 10), cy + 30 * Math.cos(i / 14)); await sleep(16); }
    await page.mouse.up();
    await sleep(600);
  }
  page.off('request', onIsland);
  const looks = isl.filter(x => x.a.look);
  const span = looks.length > 1 ? (looks.at(-1).t - looks[0].t) / 1000 : 0;
  const most = Math.max(0, ...looks.map(x => looks.filter(y => y.t >= x.t && y.t < x.t + 1000).length));
  ok(looks.length >= 20 && most <= 20, 'a finger moving on the pad sends at most 20 looks a second, and more than 10', `${looks.length} looks in ${span.toFixed(1)} s, at most ${most} in one second`);
  ok(isl.length > 1 && isl.at(-1).a.let_go === true && isl.at(-2).a.look, 'lifting the finger sends the last look, then let go', JSON.stringify(isl.slice(-2).map(x => x.a)));
  // A look is a change since the drag began (T030b): the first one is small,
  // so the TV's camera starts from where it is, and one drag has one number.
  const drag1 = looks[0]?.a.look.drag;
  ok(Number.isInteger(drag1) && looks.every(x => x.a.look.drag === drag1) && Math.abs(looks[0].a.look.tilt) <= 15 && Math.abs(looks[0].a.look.turn) <= 15,
    'a drag sends changes from where the camera is, all with one drag number', JSON.stringify(looks[0]?.a.look));
  // Two fingers spread from 80 px apart to 240 (T030): the view comes three
  // times closer, and the turn does not move while they pinch.
  isl.length = 0;
  page.on('request', onIsland);
  if (pad) {
    const cx = pad.x + pad.width / 2, cy = pad.y + pad.height / 2;
    const touch = (type, id, x) => page.evaluate(([type, id, x, y]) => document.querySelector('#island-pad').dispatchEvent(
      new PointerEvent(type, {pointerId: id, clientX: x, clientY: y, pointerType: 'touch', bubbles: true})), [type, id, x, cy]);
    await touch('pointerdown', 11, cx - 40); await touch('pointerdown', 12, cx + 40);
    for (let i = 1; i <= 20; i++) { await touch('pointermove', 11, cx - 40 - 4 * i); await touch('pointermove', 12, cx + 40 + 4 * i); await sleep(30); }
    await touch('pointerup', 11, cx - 120); await touch('pointerup', 12, cx + 120);
    await sleep(600);
  }
  page.off('request', onIsland);
  const pinch = isl.filter(x => x.a.look).map(x => x.a.look);
  ok(pinch.length >= 2 && Math.abs(pinch.at(-1).zoom - 3) < 0.05 && pinch.every(l => l.turn === pinch[0].turn) && isl.at(-1)?.a.let_go === true,
    'a pinch on the pad comes closer, and lifting both fingers lets go', JSON.stringify(pinch.at(-1)));
  ok(pinch.length && Number.isInteger(pinch[0].drag) && pinch[0].drag !== drag1, 'the next touch is a new drag', `${drag1} then ${pinch[0]?.drag}`);
  // The stick (T031b): a thumb pushed right, left, up and down sends steers
  // that point that way, no more than 10 a second, and let go when it lifts.
  // The pad under the map sends no look while the stick is pushed.
  const stickBox = await page.locator('#island-stick').boundingBox();
  ok(stickBox && stickBox.width >= 72 && stickBox.x >= 0 && stickBox.x + stickBox.width <= width, 'the island face has a stick for the thumb', stickBox && `${Math.round(stickBox.width)} wide at ${Math.round(stickBox.x)}`);
  const ways = {right: [1, 0], left: [-1, 0], up: [0, -1], down: [0, 1]};
  for (const [way, [dx, dy]] of Object.entries(ways)) {
    isl.length = 0;
    page.on('request', onIsland);
    if (stickBox) {
      const cx = stickBox.x + stickBox.width / 2, cy = stickBox.y + stickBox.height / 2, r = stickBox.width / 2;
      await page.mouse.move(cx, cy);
      await page.mouse.down();
      for (let i = 1; i <= 60; i++) {   // out to the rim, then a wobble there for a second
        const k = Math.min(1, i / 10) * 1.3, w = i > 10 ? Math.sin(i) * 0.08 : 0;
        await page.mouse.move(cx + r * (dx * k + dy * w), cy + r * (dy * k + dx * w));
        await sleep(16);
      }
      await page.mouse.up();
      await sleep(400);
    }
    page.off('request', onIsland);
    const steers = isl.filter(x => x.a.steer), last = steers.at(-1)?.a.steer;
    const most = Math.max(0, ...steers.map(x => steers.filter(y => y.t >= x.t && y.t < x.t + 1000).length));
    ok(last && Math.abs(last.x - dx) < 0.15 && Math.abs(last.y - dy) < 0.15 && steers.every(s => Math.hypot(s.a.steer.x, s.a.steer.y) <= 1.01),
      `pushing the stick ${way} steers ${way}`, JSON.stringify(last));
    ok(steers.length >= 3 && most <= 20, `the ${way} push sends at most 20 steers a second`, `${steers.length} steers, at most ${most} in one second`);
    ok(isl.at(-1)?.a.let_go === true && isl.at(-2)?.a.steer && !isl.some(x => x.a.look || x.a.fly), `lifting the thumb after ${way} lets go, and the pad sends nothing`, JSON.stringify(isl.slice(-2).map(x => x.a)));
  }
  // The button beside the stick (T031c3): one real tap sends one press, and
  // three taps send three. It sits beside the stick, inside the screen, and
  // is big enough for a thumb.
  const doBox = await page.locator('#island-do').boundingBox().catch(() => null);
  ok(doBox && doBox.width >= 44 && doBox.height >= 44 && doBox.x >= 0 && doBox.x + doBox.width <= width && stickBox && Math.abs((doBox.y + doBox.height / 2) - (stickBox.y + stickBox.height / 2)) < stickBox.height / 2,
    'the island face has a button beside the stick', doBox && `${Math.round(doBox.width)} by ${Math.round(doBox.height)} at ${Math.round(doBox.x)}, ${Math.round(doBox.y)}`);
  for (const taps of [1, 3]) {
    isl.length = 0;
    page.on('request', onIsland);
    for (let i = 0; i < taps && doBox; i++) { await page.touchscreen.tap(doBox.x + doBox.width / 2, doBox.y + doBox.height / 2); await sleep(250); }
    await sleep(400);
    page.off('request', onIsland);
    const presses = isl.filter(x => x.a.press === true);
    ok(presses.length === taps && isl.length === taps, `${taps} tap${taps > 1 ? 's' : ''} on the button send${taps > 1 ? '' : 's'} ${taps} press${taps > 1 ? 'es' : ''} and nothing else`, JSON.stringify(isl.map(x => x.a)));
  }
  if (SHOTS && stickBox) {   // the thumb held up and to the right, for the picture
    const cx = stickBox.x + stickBox.width / 2, cy = stickBox.y + stickBox.height / 2;
    await page.mouse.move(cx, cy); await page.mouse.down(); await page.mouse.move(cx + 30, cy - 30);
    await page.screenshot({path: join(SHOTS, `${tag}-island-stick.png`)});
    await page.mouse.up(); await sleep(300);
  }
  // The map (T029b): a tap on five places sends five flies, each with its
  // place's node. The map lies on the pad, which stays big enough to drag on.
  isl.length = 0;
  page.on('request', onIsland);
  const flyTo = ['qs', 'j3', 'x2', 'o2', 't2'];
  for (const node of flyTo) {   // a real tap on the place's dot, which the pad under it takes
    const dot = await page.locator(`#island-map [data-fly="${node}"] .dot`).boundingBox();
    if (dot) await page.touchscreen.tap(dot.x + dot.width / 2, dot.y + dot.height / 2);
    await sleep(250);
  }
  await sleep(500);
  page.off('request', onIsland);
  const flies = isl.filter(x => x.a.fly).map(x => x.a.fly);
  ok(flies.join() === flyTo.join(), 'a tap on five places of the map flies the view to each', flies.join(' '));
  // The dot sits on the place the state names, and moves when it changes.
  const meOn = async (node, ms) => {
    for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(100)) {
      const me = await page.locator('#island-map .me circle').boundingBox().catch(() => null);
      const spot = await page.locator(`#island-map [data-fly="${node}"] .dot`).boundingBox();
      if (me && spot && Math.hypot(me.x + me.width / 2 - spot.x - spot.width / 2, me.y + me.height / 2 - spot.y - spot.height / 2) < 1.5) return true;
    }
    return false;
  };
  ok(await meOn('qs', 3000), "your Smiski's dot is on the Square when the island says it is there");
  isleAt = 'j3';
  ok(await meOn('j3', 12000), "your Smiski's dot moves to the Pier when it walks there");
  ok(await page.evaluate(() => document.querySelector('#island-map .me text').textContent) === 'Pip', "your Smiski's dot has its name");
  const mapBox = await page.locator('#island-map').boundingBox(), pad2 = await page.locator('#island-pad').boundingBox();
  ok(mapBox && mapBox.width >= 150 && pad2 && pad2.height >= 160 && mapBox.y >= pad2.y && mapBox.y + mapBox.height <= pad2.y + pad2.height,
    'the map lies on the pad, and the pad is still big', mapBox && `map ${Math.round(mapBox.width)} by ${Math.round(mapBox.height)}, pad ${Math.round(pad2.height)} high`);
  if (SHOTS) for (const scheme of ['light', 'dark']) {
    await page.emulateMedia({colorScheme: scheme});
    await page.screenshot({path: join(SHOTS, `${tag}-island-${scheme}.png`)});
  }
  // View (2026-10-10): the stick and Do go and the pad grows, the phone
  // keeps the mode, and Reset sends one look
  // that is a place (no drag), so the TV circles again.
  const padPlay = await page.locator('#island-pad').boundingBox();
  await page.tap('#island-mode');
  await sleep(200);
  const viewOn = await page.evaluate(() => ({on: document.querySelector('.face-island').classList.contains('viewing'), key: document.querySelector('#island-mode').textContent,
    stick: document.querySelector('#island-stick').offsetParent !== null, reset: !document.querySelector('#island-reset').hidden, kept: localStorage.getItem('island-view')}));
  const padView = await page.locator('#island-pad').boundingBox(), modeBox = await page.locator('#island-mode').boundingBox(), resetBox = await page.locator('#island-reset').boundingBox();
  ok(viewOn.on && viewOn.key === 'Play' && !viewOn.stick && viewOn.reset && viewOn.kept === '1' && padView.height >= padPlay.height + 15,
    'View takes the stick and Do away, the pad grows, and the phone keeps the mode', `${JSON.stringify(viewOn)}, pad ${Math.round(padPlay.height)} to ${Math.round(padView.height)} high`);
  const inRow = b => b && b.x >= 0 && b.x + b.width <= width && b.height >= 44 - 0.5 && b.width >= 44 && b.y >= padView.y + padView.height;
  ok(inRow(modeBox) && inRow(resetBox) && resetBox.x + resetBox.width < modeBox.x, 'Reset and Play sit under the pad, apart, and fit a thumb',
    modeBox && resetBox && `reset ${Math.round(resetBox.x)}+${Math.round(resetBox.width)}, play ${Math.round(modeBox.x)}+${Math.round(modeBox.width)}`);
  isl.length = 0;
  page.on('request', onIsland);
  {
    const cx = padView.x + padView.width / 2, cy = padView.y + padView.height * 0.75;
    await page.mouse.move(cx, cy); await page.mouse.down(); await page.mouse.move(cx - 60, cy, {steps: 6}); await page.mouse.up();
    await sleep(400);
  }
  const drags = isl.filter(i => i.a.look);
  ok(drags.length >= 1 && Number.isInteger(drags.at(-1).a.look.drag) && drags.at(-1).a.look.turn > 10 && isl.at(-1).a.let_go === true,
    'a drag in View turns the island, and let go follows', JSON.stringify(isl.slice(-2).map(i => i.a)));
  isl.length = 0;
  await page.tap('#island-reset');
  await sleep(400);
  ok(isl.length === 1 && isl[0].a.look && isl[0].a.look.zoom === 1 && isl[0].a.look.drag === undefined, 'Reset sends one look that is a place', JSON.stringify(isl.map(i => i.a)));
  page.off('request', onIsland);
  if (SHOTS) await page.screenshot({path: join(SHOTS, `${tag}-island-view.png`)});
  await page.tap('#island-mode');
  await sleep(200);
  const viewOff = await page.evaluate(() => ({on: document.querySelector('.face-island').classList.contains('viewing'), key: document.querySelector('#island-mode').textContent,
    stick: document.querySelector('#island-stick').offsetParent !== null, reset: !document.querySelector('#island-reset').hidden, kept: localStorage.getItem('island-view')}));
  ok(!viewOff.on && viewOff.key === 'View' && viewOff.stick && !viewOff.reset && !viewOff.kept, 'Play brings the stick and Do back', JSON.stringify(viewOff));
  await page.tap('#island-today');
  await sleep(400);
  const sheet = await page.evaluate(() => ({open: !document.querySelector('#island-sheet').hidden, src: document.querySelector('#island-frame').getAttribute('src')}));
  ok(sheet.open && sheet.src === '/island', 'Today opens the island page over the remote', JSON.stringify(sheet));
  if (SHOTS) await page.screenshot({path: join(SHOTS, `${tag}-island-today.png`)});
  await sleep(1800);   // past the next read of the TV, which must not close it
  ok(await page.evaluate(() => !document.querySelector('#island-sheet').hidden), 'Today stays open while the TV is read again');
  await page.tap('#island-back');
  await sleep(300);
  ok(await page.evaluate(() => document.querySelector('#island-sheet').hidden) && (await state()).up === 'island', 'Back comes back to the island face');
  await page.locator('[data-home]:visible').first().tap();
  ok(await face('home', 6000) === 'home', 'Home closes the island');

  await page.goto(`http://127.0.0.1:${PORT}/living-room/`);
  await settledFace(state);
  if ((await state()).up !== 'home') await page.locator('[data-home]:visible').first().tap();
  ok(await face('home', 8000) === 'home', 'the living room remote is on Home');
  await sleep(500);
  // The island in the living room too (Chris, 2026-10-07: "Deploy again for
  // both"): the same button and face, and its presses go to the P3.
  ok(!await page.evaluate(() => document.querySelector('#open-island').hidden), 'the living room remote has the Island button');
  await page.locator('#open-island').scrollIntoViewIfNeeded();
  await page.tap('#open-island');
  const lisle = await face('island');
  await sleep(1800);   // past the next read of the TV, which must agree
  const lisleNow = await state();
  ok(lisle === 'island' && lisleNow.up === 'island' && lisleNow.title === 'Island', 'a tap on Island brings up the island face in the living room, and it stays', `${lisleNow.up}: ${lisleNow.title}`);
  const square = await page.locator('#island-map [data-fly="qs"] .dot').boundingBox();
  if (square) await page.touchscreen.tap(square.x + square.width / 2, square.y + square.height / 2);
  await sleep(500);
  ok(sent.join() === 'game:island,island', 'the living room phone opened the island and a tap on the map flew its view', sent.join(' '));
  await page.locator('[data-home]:visible').first().tap();
  ok(await face('home', 6000) === 'home', 'Home closes the island in the living room');
  sent.length = 0;
  await sleep(500);
  const chip = await page.evaluate(() => {
    const b = document.querySelector('[data-go=games]'), r = b.getBoundingClientRect();
    return {hidden: b.hidden, left: r.left, right: r.right, h: r.height, first: b === [...b.parentNode.children].find(n => !n.hidden)};
  });
  ok(!chip.hidden && chip.first && chip.left >= 0 && chip.right <= width, 'Games is the first button in its row, and all of it is on the page', `${Math.round(chip.left)} to ${Math.round(chip.right)} of ${width}`);
  await page.locator('[data-go=games]').scrollIntoViewIfNeeded();
  await page.tap('[data-go=games]');
  await sleep(900);
  const picks = await page.evaluate(() => {
    const dock = document.querySelector('#foot').getBoundingClientRect();
    return [...document.querySelectorAll('[data-game]')].map(b => { const r = b.getBoundingClientRect();
      return {name: b.textContent, w: Math.round(r.width), h: Math.round(r.height), cut: b.scrollWidth > b.clientWidth, seen: r.top >= 0 && r.bottom <= dock.top && r.left >= 0 && r.right <= innerWidth}; });
  });
  ok(picks.length === 5 && picks.map(p => p.name).join() === 'Tennis,Golf,Brawl,Rift,Skate', 'the five games are offered by name', picks.map(p => p.name).join(', '));
  ok(picks.every(p => p.seen && !p.cut && p.h >= 40), 'each name is whole, above the bar, and big enough to tap', picks.map(p => `${p.w}x${p.h}${p.seen ? '' : ' hidden'}${p.cut ? ' cut' : ''}`).join(' '));
  if (SHOTS) await page.screenshot({path: join(SHOTS, tag + '-1-pick.png')});

  const t0 = Date.now();
  await page.tap('[data-game=golf]');
  const up = await face('game'), took = Date.now() - t0;
  ok(up === 'game' && took < 400, 'a tap on Golf brings up the game pad at once', `${up} after ${took} ms`);
  await sleep(1800);   // past the next read of the TV, which must agree
  const now = await state();
  ok(now.up === 'game' && now.title === 'Golf', 'and it stays: the top row reads Golf', `${now.up}: ${now.title}`);
  ok(sent.join() === 'game:golf', 'the phone named the game and sent nothing else', sent.join(' '));
  if (SHOTS) await page.screenshot({path: join(SHOTS, tag + '-2-pad.png')});

  // The pad: five keys a thumb finds without a look, none on top of another.
  const keys = await page.evaluate(() => {
    const dock = document.querySelector('#foot').getBoundingClientRect();
    return [...document.querySelectorAll('[data-game-key]'), document.querySelector('#game-list')].map(b => { const r = b.getBoundingClientRect();
      return {key: b.dataset.gameKey || 'list', l: r.left, t: r.top, r: r.right, b: r.bottom, seen: r.top >= 0 && r.bottom <= dock.top + 1 && r.left >= 0 && r.right <= innerWidth}; });
  });
  const over = keys.some((a, i) => keys.some((b, j) => j > i && a.l < b.r - 1 && b.l < a.r - 1 && a.t < b.b - 1 && b.t < a.b - 1));
  ok(keys.length === 7 && keys.every(k => k.seen && k.r - k.l >= 48 && k.b - k.t >= 48), 'every key of the pad is on the page and at least 48 px', keys.map(k => `${k.key} ${Math.round(k.r - k.l)}x${Math.round(k.b - k.t)}`).join(', '));
  ok(!over, 'no key lies over another');
  ok(await page.evaluate(() => !document.querySelector('.face-game [data-pad-open]') && !document.querySelector('#pad-key')), 'no pointer key on the game pad: a game takes taps only');

  sent.length = 0;
  for (const key of ['up', 'left', 'right', 'down', 'enter']) { await page.tap(`[data-game-key=${key}]`); await sleep(120); }
  await sleep(400);
  ok(sent.join() === 'up,left,right,down,enter', 'each key sends its own press, in order', sent.join(' '));
  // A held arrow repeats (golf's aim). OK held is one press.
  sent.length = 0;
  const hold = async sel => { const b = await page.locator(sel).boundingBox(); await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2); await page.mouse.down(); await sleep(1100); await page.mouse.up(); await sleep(300); };
  await hold('[data-game-key=left]');
  const lefts = sent.filter(k => k === 'left').length;
  ok(lefts >= 4 && lefts <= 8 && sent.length === lefts, 'an arrow held for a second repeats', `${lefts} presses`);
  sent.length = 0;
  await hold('[data-game-key=enter]');
  ok(sent.join() === 'enter', 'OK held for a second is one press', sent.join(' '));

  sent.length = 0;
  await page.tap('[data-game-key=back]');
  await sleep(400);
  ok(sent.join() === 'back' && (await state()).up === 'game', 'Pause sends Back and the pad stays', sent.join(' '));
  sent.length = 0;
  await page.tap('#game-list');
  await sleep(1800);
  const list = await state();
  ok(sent.join() === 'game:' && list.up === 'game' && list.title === 'Games', 'Games puts the list on the TV and keeps the pad', `${sent.join(' ')}; ${list.title}`);
  // The dock's own Back is the same Back.
  sent.length = 0;
  await homeTwice(page);
  await sleep(400);
  ok(sent.join() === 'back', 'the Back key in the dock reaches the game too', sent.join(' '));

  const t1 = Date.now();
  await page.locator('[data-home]:visible').first().tap();
  const home = await face('home'), left = Date.now() - t1;
  ok(home === 'home' && left < 400, 'Home leaves the game pad at once', `${home} after ${left} ms`);
  await sleep(1800);
  ok((await state()).up === 'home', 'and Home stays');

  // 2048, the real website (Chris, 2026-11-20): the Play tile opens it as an
  // app, the face is Browse on the arrow pad, and each arrow goes in as a key.
  sent.length = 0;
  await page.locator('#open-2048').scrollIntoViewIfNeeded();
  await page.tap('#open-2048');
  const b48 = await face('browse');
  await sleep(600);
  const arrowsUp = await page.evaluate(() => !document.querySelector('#dpad').hidden);
  ok(sent.join() === 'launch:2048' && b48 === 'browse' && arrowsUp, 'a tap on 2048 opens it on the TV, with the arrow pad up', `${sent.join(' ')}; ${b48}; arrows ${arrowsUp}`);
  if (SHOTS) await page.screenshot({path: join(SHOTS, `${tag}-2048.png`)});
  sent.length = 0;
  for (const k of ['up', 'left', 'down', 'right']) { await page.tap(`[data-arrow=${k}]`); await sleep(250); }
  ok(sent.join() === 'up,left,down,right', 'each arrow on the pad sends that arrow key, once', sent.join(' '));
  await page.locator('[data-home]:visible').first().tap();
  ok(await face('home', 6000) === 'home', 'Home closes 2048');
  await ctx.close();
}

// The slips the audit of 2026-10-21 found: what one failed request, or a
// press at the wrong moment, used to do to the phone. Real taps on /remote,
// with the requests that should fail made to fail here.
async function phoneSlips(browser) {
  console.log('\n== the phone, after a slip (real taps on /remote)');
  const ctx = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  await ctx.addInitScript(() => localStorage.setItem('remote.ytRecent', JSON.stringify(['crooked grind'])));
  await ctx.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  if (CSS) await ctx.route('**/remote.css*', route => route.fulfill({status: 200, contentType: 'text/css; charset=utf-8', body: readFileSync(CSS, 'utf8')}));
  if (JS) await ctx.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  // One scene in the bedroom, and nothing saved.
  await ctx.route('**/remote/scenes', route => route.fulfill({status: 200, contentType: 'application/json',
    body: JSON.stringify({ok: true, scenes: [{id: 'movie', name: 'Movie night', room: 'bedroom', look: '', app: '', sleep: 0, resume: true}]})}));
  // Shows in both rooms. A speed is held for a moment, as a slow room would.
  const speeds = [];
  const shows = speed => ({ok: true, running: false, speed, speed_min: 0.25, speed_max: 10,
    shows: [{name: 'aurora', label: 'Aurora', colours: ['1e5bff', '5cc8ff', '9a5cff']}]});
  await ctx.route(u => new URL(u).pathname.startsWith('/wallshow'), async route => {
    const r = route.request(), path = new URL(r.url()).pathname;
    if (path === '/wallshow/speed') {
      const b = JSON.parse(r.postData() || '{}');
      speeds.push(b);
      await sleep(1500);
      return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(shows(b.speed))});
    }
    return route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify(shows(1))});
  });
  // YouTube, made up: words that find a list, and words whose search fails.
  await ctx.route(/suggestqueries|i\.ytimg\.com/, route => route.abort());
  await ctx.route('**/youtube/search*', route => {
    const q = new URL(route.request().url()).searchParams.get('q') || '';
    const results = Array.from({length: 6}, (_, i) => ({id: 'vid' + i + 'abcdefg'.slice(0, 7), title: q + ' ' + i, channel: 'A channel', length: '3:0' + i}));
    return route.fulfill({status: 200, contentType: 'application/json',
      body: JSON.stringify(q === 'no answer here' ? {ok: false, q, error: 'YouTube did not answer.'} : {ok: true, q, results})});
  });
  // The bedroom's TV box: what the presses that reached it typed. A press
  // can be made to fail on its way, and then it types nothing.
  let tvBox = '', failPress = false, statusDown = false, statusFailed = 0;
  const pressed = [];
  await ctx.route('**/tvos/api/actions', async route => {
    const actions = JSON.parse(route.request().postData() || '{}').actions || [];
    if (failPress) { failPress = false; return route.abort('failed'); }
    pressed.push(...actions);
    for (const a of actions) {
      if (a.type === 'text') tvBox += a.text;
      if (a.type === 'key' && a.key === 'backspace') tvBox = Array.from(tvBox).slice(0, -1).join('');
    }
    return route.continue();
  });
  await ctx.route('**/tvos/api/status', route => {
    if (statusDown) { statusFailed++; return route.abort('failed'); }
    return route.continue();
  });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  const face = () => page.evaluate(() => [...document.querySelectorAll('#faces > .face')].filter(n => !n.hidden).map(n => n.dataset.face).join(','));
  const until = async (want, ms = 6000) => { for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(50)) if (await face() === want) return true; return false; };
  await page.goto(`http://127.0.0.1:${PORT}/remote`);
  await wakeUp(page);
  ok(await until('home'), 'the phone starts on Home', await face());
  await sleep(1200);

  // 1. One status read that fails: the face stays, and a key still goes.
  statusDown = true;
  for (const t0 = Date.now(); !statusFailed && Date.now() - t0 < 5000;) await sleep(50);
  const seen = new Set();
  for (let i = 0; i < 6; i++) { seen.add(await face()); await sleep(100); }
  pressed.length = 0;
  await homeTwice(page);
  await sleep(500);
  ok(statusFailed > 0 && [...seen].every(f => f === 'home'), 'a status read that fails leaves the face as it was', `${statusFailed} failed, faces ${[...seen].join(' then ')}`);
  ok(pressed.some(a => a.key === 'back'), 'and a key pressed then still reaches the TV', JSON.stringify(pressed));
  statusDown = false;
  await sleep(3500);

  // 2. A hold on a scene opens its sheet, and the lift does not close it.
  // The lift makes a click on whatever is under the finger by then, here
  // and on an iPhone: the sheet's shade.
  // The scenes come with the page, and Settings reads them again.
  await goScreen(page, 'settings');
  await sleep(800);
  await goScreen(page, 'tv');
  await sleep(600);
  const touch = await ctx.newCDPSession(page);
  const chip = await page.locator('#scene-chips button', {hasText: 'Movie night'}).boundingBox({timeout: 5000});
  const at = {x: chip.x + chip.width / 2, y: chip.y + chip.height / 2};
  const sheetUp = () => page.evaluate(() => document.querySelector('#scene-dialog').open);
  await touch.send('Input.dispatchTouchEvent', {type: 'touchStart', touchPoints: [at]});
  await sleep(800);
  const held = await sheetUp();
  await touch.send('Input.dispatchTouchEvent', {type: 'touchEnd', touchPoints: []});
  await sleep(600);
  const lifted = await sheetUp();
  ok(held && lifted, 'a hold on a scene opens it, and lifting the finger leaves it open', `open while held ${held}, after the lift ${lifted}`);
  if (lifted) await page.tap('#scene-cancel');
  await sleep(500);

  // 3. A search that fails after a first list says so, and the old list goes.
  await page.tap('#search');
  await page.fill('#search', 'first words');
  const listed = await page.waitForFunction(() => document.querySelector('#yt-list')?.dataset.q === 'first words', null, {timeout: 5000}).then(() => true, () => false);
  await page.fill('#search', 'no answer here');
  await sleep(1200);
  const after = await page.evaluate(() => ({rows: document.querySelectorAll('#yt-list .yt-row').length,
    note: document.querySelector('#yt-note')?.hidden === false ? document.querySelector('#yt-note').textContent : ''}));
  ok(listed && after.rows === 0 && /did not answer/.test(after.note), 'a search that fails after a first list says why, and the old list goes', JSON.stringify(after));
  await page.keyboard.press('Escape');
  await sleep(400);

  // 4. Typing on the TV after one request that failed: the TV's box ends
  // the same as the phone's.
  await page.tap('#apps [data-app="netflix"]');
  ok(await until('browse'), 'Netflix opens', await face());
  await sleep(500);
  await page.tap('#open-typing');
  await sleep(500);
  tvBox = '';
  await page.keyboard.type('hel', {delay: 120});
  await sleep(400);
  failPress = true;
  await page.keyboard.type('lo', {delay: 120});
  await sleep(600);
  await page.keyboard.type(' w', {delay: 120});
  await sleep(800);
  const phoneBox = await page.inputValue('#type-text');
  ok(phoneBox === 'hello w' && tvBox === phoneBox, 'after a typing request fails, the next letters bring the TV\'s box level with the phone\'s', `phone "${phoneBox}", TV "${tvBox}"`);
  await page.tap('#typing-done');
  await sleep(500);

  // 5. Search on the Browse face searches that app: no YouTube recent searches.
  await page.tap('#app-search');
  await sleep(500);
  const sheet = await page.evaluate(() => ({open: !document.querySelector('#search-in').hidden,
    recent: Boolean(document.querySelector('#search-in .yt-recent')), says: document.querySelector('#search').placeholder}));
  ok(!sheet.open && !sheet.recent && sheet.says === 'Search Netflix', '"Search Netflix" shows no YouTube recent searches', JSON.stringify(sheet));
  await page.keyboard.press('Escape');
  await page.tap('#home-key');
  await until('home');

  // 6. A show speed set in one room while the other room's is on its way
  // goes to the room it was set in.
  await goScreen(page, 'lights');
  await page.waitForSelector('#show-speed', {state: 'visible', timeout: 5000}).catch(() => {});
  const bar = async () => page.locator('#show-speed').boundingBox();
  let b = await bar();
  await page.touchscreen.tap(b.x + b.width * 0.8, b.y + b.height / 2);
  await sleep(150);
  await page.tap('#room-button');
  await page.waitForFunction(() => document.body.dataset.room === 'living', null, {timeout: 3000}).catch(() => {});
  await page.waitForSelector('#show-speed', {state: 'visible', timeout: 5000}).catch(() => {});
  await sleep(300);
  b = await bar();
  await page.touchscreen.tap(b.x + b.width * 0.2, b.y + b.height / 2);
  await sleep(3500);
  const rooms = speeds.map(x => `${x.room} ${x.speed}`);
  ok(speeds.length === 2 && speeds[0].room === 'bedroom' && speeds[1].room === 'living room' && speeds[1].speed < speeds[0].speed,
    'a show speed set in the other room goes to that room', rooms.join(', '));
  await page.tap('#room-button');
  ok(errors.length === 0, 'no page errors', errors.slice(0, 3).join(' | '));
  await ctx.close();

  // 7. Wake from the iPhone's Home Screen. There every button wears a
  // see-through switch for the buzz (remote.js, BUZZ), and a click on one
  // reaches its button a moment later, on a timer of its own. Wake's guard
  // ate the click, and the timer still opened the app under the finger.
  // Chrome has no switch, so the page is told it has one: a checkbox then
  // does what the iPhone's switch does.
  const buzz = await browser.newContext({viewport: {width: 390, height: 844}, deviceScaleFactor: 2, isMobile: true, hasTouch: true});
  await buzz.addInitScript(() => {
    if (!('switch' in HTMLInputElement.prototype)) Object.defineProperty(HTMLInputElement.prototype, 'switch', {configurable: true,
      get() { return this.hasAttribute('switch'); }, set(v) { this.toggleAttribute('switch', Boolean(v)); }});
  });
  await buzz.route('**/rtc/offer', route => route.fulfill({status: 200, contentType: 'application/json', body: '{"ok":true,"sdp":""}'}));
  if (JS) await buzz.route('**/remote.js*', route => route.fulfill({status: 200, contentType: 'text/javascript; charset=utf-8', body: readFileSync(JS, 'utf8')}));
  const opened = [];
  await buzz.route('**/tvos/api/actions', route => {
    const actions = JSON.parse(route.request().postData() || '{}').actions || [];
    opened.push(...actions.filter(a => ['open', 'launch', 'app'].includes(a.type)));
    return route.continue();
  });
  const bp = await buzz.newPage();
  const bface = () => tvFace(bp);
  await bp.goto(`http://127.0.0.1:${PORT}/remote`);
  await wakeUp(bp);
  await sleep(1200);
  const armed = await bp.evaluate(() => document.querySelectorAll('label.buzz').length);
  await bp.tap('[data-go="screensaver"]');
  await sleep(4500);
  const saver = await bface();
  opened.length = 0;
  await bp.tap('#home-key');
  await sleep(3000);
  const woke = await bface();
  ok(armed > 0 && saver === 'screensaver' && woke === 'home' && opened.length === 0, 'with the iPhone\'s buzz on every button, Home wakes the TV and opens no app',
    `${armed} buttons wear a switch, ${saver} then ${woke}${opened.length ? ', opened ' + JSON.stringify(opened) : ''}`);
  await buzz.close();
}

async function phonePart() {
  const browser = await launch();
  const proc = await preview();
  try {
    if (ONLY === 'games') { await gamesPad(browser, 390, 844); await gamesPad(browser, 375, 812); await gamesPad(browser, 320, 568); return; }
    if (ONLY === 'slips') { await phoneSlips(browser); return; }
    if (ONLY === 'dark') { await phoneRoom(browser, 'bedroom', '/remote', true); return; }
    if (ONLY === 'living') { await livingTv(browser); return; }
    if (ONLY === 'wake-light' || ONLY === 'wake-dark') { await wakeChips(browser, ONLY === 'wake-dark'); return; }
    if (ONLY === 'wake') { await wakeChips(browser); await wakeChips(browser, true); return; }
    if (ONLY !== 'saver') {
      await phoneRoom(browser, 'bedroom', '/remote');
      await phoneRoom(browser, 'living', '/living-room/');
      await livingTv(browser);
      await narrowHome(browser);
      await gamesPad(browser, 390, 844);
      await gamesPad(browser, 320, 568);
      await phoneSlips(browser);
    }
    await saverFaces(browser, 'bedroom', `http://127.0.0.1:${PORT}/remote`);
    await saverFaces(browser, 'living', `http://127.0.0.1:${PORT}/living-room/`);
    await handsOffRow(browser, `http://127.0.0.1:${PORT}/remote`);
    await wakeChips(browser);
    await wakeChips(browser, true);
    if (SHOTS) await phoneRoom(browser, 'bedroom', '/remote', true);
  } finally { await browser.close(); proc.kill(); }
}

if (REAL) {
  const browser = await launch();
  try {
    await phoneReal(browser, REAL);
    // The real TV page tells the room about its screensaver a moment after
    // the press: the case the pretend TV only copies.
    await saverFaces(browser, 'bedroom, the real TV app', REAL);
  } finally { await browser.close(); }
} else {
  if (!['phone', 'saver', 'games', 'slips', 'dark', 'living', 'wake', 'wake-light', 'wake-dark'].includes(ONLY)) { await tvPart(); if (LIVE) await livePart(); }
  if (ONLY !== 'tv') await phonePart();
}
console.log(failed ? `\n${failed} check(s) failed` : '\nevery check passed');
process.exit(failed ? 1 : 0);
