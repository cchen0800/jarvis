// Does the island app hold its frame rate while the phone moves the camera?
// It opens the app page (livingroom/public/games/island.html) in a hidden
// Chrome at 3840 by 2160, lets its own loop run in real time, and sends the
// phone's looks through the page's door: a drag, a pinch, a let go and a find,
// with the 50 walking. It times every frame the town draws.
//   node design/village/frame_check.mjs              checks the built app page
//   node design/village/frame_check.mjs other.js     checks another island.js (a scratch copy made slow)
// The bar (T076): a frame's work is 8 ms at most (the middle frame), and 95%
// of frames come at most 1.2 beats after the one before. The page draws on a
// beat of 30 a second (Frame.fps in theme.html), so a beat is 33 ms and the
// bar is 40 ms. At 60 a second the same rule is the plan's 20 ms.
// With ?probe the page waits for the graphics card in each frame, so work is
// the whole cost of a frame. While it drags, the stick steers your Smiski
// round in a circle (T031), and the check fails if it did not walk.
// Prints the numbers, then "frames: all clear" or the faults, and exits 1 on a fault.
import {readFileSync, existsSync} from 'node:fs';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, resolve, join, normalize} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../../livingroom/public');
const script = resolve(process.argv[2] || join(root, 'games/island.js'));
const WORK = 8, SLIP = 1.2, SHARE = 0.95;

let chromium;
try { ({chromium} = await import('playwright')); }
catch {
  try { ({chromium} = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright')); }
  catch { console.error('Playwright is missing.'); process.exit(2); }
}
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}});
const types = {html: 'text/html', js: 'text/javascript', css: 'text/css', png: 'image/png', jpg: 'image/jpeg', webp: 'image/webp'};
await page.route('http://island.test/**', route => {
  const path = new URL(route.request().url()).pathname;
  const file = path === '/games/island.js' ? script : normalize(join(root, path));
  if (!file.startsWith(root) && file !== script || !existsSync(file)) return route.fulfill({status: 404, body: ''});
  route.fulfill({body: readFileSync(file), contentType: types[file.split('.').pop()] || 'application/octet-stream'});
});
// Every callback the page gives requestAnimationFrame is timed. A callback in
// which town.frames grows is a frame the town drew.
await page.addInitScript(() => {
  const raf = window.requestAnimationFrame.bind(window);
  window.__frames = [];
  window.requestAnimationFrame = fn => raf(now => {
    const t = window.town, before = t ? t.frames : 0, a = performance.now();
    fn(now);
    if (t && t.frames > before && window.__on) window.__frames.push([a, performance.now() - a]);
  });
});
let failed = false;
try {
  await page.goto('http://island.test/games/island.html?quiet&probe&px=2');
  await page.waitForFunction(() => window.town && window.town.frames > 30, null, {timeout: 30000});
  const took = await page.evaluate(async () => {
    const send = d => window.island.take(d), wait = ms => new Promise(r => setTimeout(r, ms));
    send({island: {smiskis: [{id: 'p', body: 3, state: 'walk'}]}});
    await wait(1000);
    window.__on = true;
    let n = 0;
    const cam = window.town.view.camera, from = cam.position.clone();
    const me = window.town.life.folk[3];
    // A drag from the phone: a look 10 times a second for 6 seconds, and the
    // stick turning round in the same tenths. The stick goes round, so the
    // Smiski ends near where it began: `walked` is the whole path, each
    // tenth added up, not the way from start to end (F012).
    let walked = 0, was = [me.x, me.z];
    for (let i = 1; i <= 60; i++) {
      send({island: {look: {n: ++n, drag: 7, turn: 2 * i, tilt: -0.5 * i, zoom: 1}}});
      send({island: {steer: {n: ++n, who: 'p', x: +Math.sin(i / 10).toFixed(2), y: +Math.cos(i / 10).toFixed(2)}}});
      await wait(100);
      walked += Math.hypot(me.x - was[0], me.z - was[1]); was = [me.x, me.z];
    }
    const moved = cam.position.distanceTo(from);
    send({island: {let_go: {n: ++n}}});
    // A pinch: 3 seconds of fingers bringing it closer.
    for (let i = 1; i <= 30; i++) { send({island: {look: {n: ++n, drag: 8, turn: 0, tilt: 0, zoom: 1 + 0.05 * i}}}); await wait(100); }
    // Let go, and the camera glides back to its circle.
    send({island: {let_go: {n: ++n}}});
    await wait(10000);
    // A find: the close camera flies to your Smiski and back.
    send({island: {smiskis: [{id: 'p', body: 3, state: 'walk'}], find: {n: 1, who: 'p'}}});
    await wait(12000);
    window.__on = false;
    return {moved, walked, frames: window.__frames, dots: document.querySelector('canvas').width + 'x' + document.querySelector('canvas').height};
  });
  const f = took.frames, work = f.map(x => x[1]).sort((a, b) => a - b);
  const gaps = f.slice(1).map((x, i) => x[0] - f[i][0]).sort((a, b) => a - b);
  const beat = await page.evaluate(() => 1000 / Frame.fps);
  const at = (v, p) => v[Math.min(v.length - 1, Math.floor(v.length * p))];
  const within = gaps.filter(g => g <= beat * SLIP).length / Math.max(1, gaps.length);
  const out = {moved: +took.moved.toFixed(1), walked: +took.walked.toFixed(2), frames: f.length, dots: took.dots, beat: +beat.toFixed(1), work: +at(work, 0.5).toFixed(2), work95: +at(work, 0.95).toFixed(2),
    gap: +at(gaps, 0.5).toFixed(1), gap95: +at(gaps, 0.95).toFixed(1), onBeat: +(100 * within).toFixed(1)};
  console.log(JSON.stringify(out));
  const faults = [];
  if (!(took.moved > 1)) faults.push('the drag did not move the camera (' + out.moved + ')');
  if (!(took.walked > 4)) faults.push('the stick did not walk your Smiski (' + out.walked + ', bar 4)');
  if (f.length < 600) faults.push('only ' + f.length + ' frames in 31 seconds');
  if (out.work > WORK) faults.push('a frame works ' + out.work + ' ms (bar: ' + WORK + ')');
  if (within < SHARE) faults.push(out.onBeat + '% of frames come within ' + (beat * SLIP).toFixed(0) + ' ms of the one before (bar: 95%)');
  if (faults.length) { failed = true; console.log('frames: ' + faults.join('; ')); }
  else console.log('frames: all clear');
} finally { await browser.close(); }
process.exit(failed ? 1 : 0);
