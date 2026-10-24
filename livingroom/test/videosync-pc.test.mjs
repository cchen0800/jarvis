import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Browser } from '../browser.mjs';
import { createApp, Pairing } from '../server.mjs';
import { createLightSync, LightSyncLauncher, Sync, ThemeStrip } from '../lightsync.mjs';
import { VideoSync, validateVideoSync, videoScript } from '../videosync.mjs';

// The living room PC's half of video sync (videosync.mjs): the Mini says
// read and send, this PC reads the playing tab and streams the strip
// through the light sync helper. The Mini's half is
// tests/test_the_strip_follows_the_video.py.
const LAYOUT = fileURLToPath(new URL('../../data/strips.json', import.meta.url));
const STRIP = 'living room TV light';
const binary = process.env.JARVIS_TEST_BROWSER || (process.platform === 'win32' ? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe' : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(read, check, ms = 8000) {
  const end = Date.now() + ms; let value;
  while (Date.now() < end) { value = await read(); if (check(value)) return value; await sleep(50); }
  throw new Error('Did not happen: ' + JSON.stringify(value));
}
const freePort = async () => { const p = net.createServer(); p.listen(0, '127.0.0.1'); await once(p, 'listening'); const port = p.address().port; await new Promise(r => p.close(r)); return port; };

// A pretend helper: what the sender posts, and what it answers.
function helper(log = []) {
  const fetcher = async (url, opts = {}) => {
    const path = new URL(url).pathname;
    log.push({ path, body: opts.body ? JSON.parse(opts.body) : null });
    if (path === '/api/strip/layout') return { ok: true, json: async () => ({ ok: true, lead_s: -0.4, strips: [{ name: STRIP, points: [[0.5, -0.03]], live: true }] }) };
    return { ok: true, json: async () => ({ ok: true }) };
  };
  return { log, fetcher, launcher: { base: 'http://127.0.0.1:18142', ensure: async () => {} } };
}
// A clock and a timer that move only when the test says.
function hands() {
  const h = { now: 1000, queue: [] };
  h.clock = () => h.now;
  h.later = (fn, ms) => h.queue.push({ at: h.now + ms, fn });
  h.run = async (ms = 0) => {
    const end = h.now + ms;
    for (;;) {
      h.queue.sort((a, b) => a.at - b.at);
      const next = h.queue[0];
      if (!next || next.at > end) break;
      h.queue.shift(); h.now = Math.max(h.now, next.at); await next.fn();
    }
    h.now = end;
  };
  return h;
}
const film = (hex = 'ff0000') => ({ ok: true, state: 'playing', paused: false, send: true, strips: { [STRIP]: hex }, ms: 4, app: true });

test('Video sync PC: the Mini sends two switches and nothing else', () => {
  assert.deepEqual(validateVideoSync({ read: true, send: true }), { read: true, send: true });
  assert.deepEqual(validateVideoSync({ read: false, send: true }), { read: false, send: false }, 'no send without a read');
  for (const bad of [null, [], { read: true }, { read: 'yes', send: false }, { read: true, send: false, script: 'alert(1)' }])
    assert.throws(() => validateVideoSync(bad), /Invalid video sync plan/);
  assert.match(videoScript(), /__jarvisVideoSync/, 'the bedroom\'s own script, from tvos/');
});

test('Video sync PC: a film streams to the strip, 20 times a second, and never wakes it', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  const reads = [];
  const browser = { videoRead: async (script, layout) => { reads.push(layout); return film(); } };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  const said = await sync.tell({ read: true, send: true });
  assert.equal(said.read, true); assert.equal(said.send, true);
  await h.run(1000);
  assert.ok(reads.length >= 18 && reads.length <= 21, 'about 20 reads in a second: ' + reads.length);
  assert.deepEqual(reads[0], { strips: [{ name: STRIP, points: [[0.5, -0.03]] }], lead_s: -0.4 }, 'the helper\'s own layout');
  const frames = log.filter(e => e.path === '/api/strip/frame');
  assert.ok(frames.length >= 18);
  assert.deepEqual(frames[0].body, { strips: { [STRIP]: 'ff0000' }, wake: false }, 'a video never turns the strip on');
  assert.equal(sync.streaming(), true);
  assert.equal(sync.status().state, 'playing');
});

test('Video sync PC: may read but not send, it reads once a second and sends nothing', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  let n = 0;
  const browser = { videoRead: async () => { n++; return film(); } };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  await sync.tell({ read: true, send: false });
  await h.run(3000);
  assert.ok(n >= 3 && n <= 4, 'once a second: ' + n);
  assert.equal(log.filter(e => e.path === '/api/strip/frame').length, 0);
  assert.equal(sync.status().state, 'playing', 'the Mini still hears that a film plays');
});

test('Video sync PC: a send that turns false stops the stream before it answers', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  const browser = { videoRead: async () => film() };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  await sync.tell({ read: true, send: true });
  await h.run(200);
  const before = log.length;
  await sync.tell({ read: true, send: false });
  assert.equal(log[before]?.path, '/api/strip/stop', 'the stop went out first, so a show that follows keeps its stream');
  await h.run(2000);
  assert.equal(log.slice(before + 1).filter(e => e.path === '/api/strip/frame').length, 0);
  assert.equal(sync.streaming(), false);
});

test('Video sync PC: a plan the Mini stops saying is over in 20 seconds', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  const browser = { videoRead: async () => film() };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  await sync.tell({ read: true, send: true });
  await h.run(19000);
  assert.equal(sync.streaming(), true);
  await h.run(2000);
  assert.equal(log.at(-1).path, '/api/strip/stop', 'a Mini that went quiet never leaves the strip streaming');
  assert.equal(sync.status().read, false);
  assert.equal(h.queue.length, 0, 'nothing runs any more');
});

test('Video sync PC: Home and a locked film send nothing', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  let answer = { ok: true, state: 'none', app: false };
  const browser = { videoRead: async () => answer };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  await sync.tell({ read: true, send: true });
  await h.run(1500);
  assert.equal(sync.status().app, false);
  answer = { ok: true, state: 'protected', app: true };
  await h.run(1500);
  assert.equal(sync.status().state, 'protected');
  assert.equal(log.filter(e => e.path === '/api/strip/frame').length, 0);
});

test('Video sync PC: the Mini\'s show takes the strip, and nothing goes until it says so', async () => {
  const h = hands(), { log, fetcher, launcher } = helper();
  const browser = { videoRead: async () => film() };
  const sync = new VideoSync({ browser, launcher, fetcher, clock: h.clock, later: h.later, script: () => 'script' });
  await sync.tell({ read: true, send: true });
  await h.run(200);
  await sync.drop();
  const at = log.length;
  assert.equal(log.at(-1).path, '/api/strip/stop');
  await h.run(1000);
  assert.equal(log.slice(at).filter(e => e.path === '/api/strip/frame').length, 0);
});

test('Video sync PC: a frame still on its way lands before the stop', async () => {
  const h = hands(), log = [];
  let release;
  const fetcher = async (url, opts = {}) => {
    const path = new URL(url).pathname;
    if (path === '/api/strip/layout') return { json: async () => ({ strips: [{ name: STRIP, points: [[0.5, 0]] }] }) };
    if (path === '/api/strip/frame') await new Promise(r => { release = r; });
    log.push(path);
    return { json: async () => ({ ok: true }) };
  };
  const sync = new VideoSync({ browser: { videoRead: async () => film() }, launcher: helper().launcher, fetcher, clock: h.clock, later: h.later, script: () => 's' });
  await sync.tell({ read: true, send: true });
  await h.run(0);
  const stopping = sync.tell({ read: true, send: false });
  await sleep(10);
  assert.deepEqual(log, [], 'the stop waits for the frame');
  release();
  await stopping;
  assert.deepEqual(log, ['/api/strip/frame', '/api/strip/stop']);
});

test('the helper streams a video without turning the strip on', () => {
  const sent = [];
  const sync = new Sync({ ip: 'x', send: b => sent.push(JSON.parse(b).msg.cmd) });
  sync.frame('ff0000'.repeat(15), { wake: false });
  assert.deepEqual(sent, ['razer', 'razer'], 'a start packet and a frame, no turn');
  sync.stop();
});

// ------------------------------------------------------------- the server
async function serve(t, { videoSync, browser = { videoRead: async () => ({ state: 'none' }) } } = {}) {
  const key = 'c'.repeat(64);
  const themeStrip = new ThemeStrip({ lights: { request: async () => ({ ok: true }) }, launcher: null });
  const app = createApp({ browser, lights: {}, ambient: {}, pairing: new Pairing(), gateway: { key, peers: ['127.0.0.1'] }, lightsync: helper().launcher, themeStrip, ...(videoSync !== undefined ? { videoSync } : {}) });
  app.server.listen(0, '127.0.0.1'); await once(app.server, 'listening');
  const base = 'http://127.0.0.1:' + app.server.address().port;
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const post = (path, body, { mini = true } = {}) => fetch(base + path, { method: 'POST', body: JSON.stringify(body),
    headers: { Origin: base, 'X-Jarvis-Remote': '1', 'Content-Type': 'application/json', ...(mini ? { 'X-Jarvis-Gateway': key } : {}) } });
  return { app, base, post, key };
}

test('Video sync PC: only the Mini says it', async t => {
  const told = [];
  const videoSync = { tell: async p => { told.push(p); return { ok: true, state: 'none' }; }, drop: async () => { told.push('drop'); }, streaming: () => false, close() {} };
  const { post } = await serve(t, { videoSync });
  assert.equal((await post('/api/videosync', { read: true, send: true }, { mini: false })).status, 401, 'a phone with no pairing');
  assert.equal((await post('/api/videosync', { read: true, send: true, x: 1 })).status, 400);
  const ok = await post('/api/videosync', { read: true, send: true });
  assert.equal(ok.status, 200);
  assert.deepEqual(told, [{ read: true, send: true }]);
  assert.equal((await post('/api/standby/strip-off', {})).status, 200);
  assert.equal(told.at(-1), 'drop', 'a show taking the strip ends the video\'s stream too');
});

test('Video sync PC: a P3 with no helper says so, and offers no switch', async t => {
  const browser = { videoRead: async () => ({ state: 'none' }), status: async () => ({ connected: true, url: null }) };
  const key = 'd'.repeat(64);
  const app = createApp({ browser, lights: {}, ambient: {}, pairing: new Pairing(), gateway: { key, peers: ['127.0.0.1'] } });
  app.server.listen(0, '127.0.0.1'); await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const base = 'http://127.0.0.1:' + app.server.address().port;
  const got = await fetch(base + '/api/videosync', { method: 'POST', body: '{"read":true,"send":true}',
    headers: { Origin: base, 'X-Jarvis-Remote': '1', 'Content-Type': 'application/json', 'X-Jarvis-Gateway': key } });
  assert.equal(got.status, 409);
  assert.equal(app.videoSync, null);
  const status = await (await fetch(base + '/api/status', { headers: { 'X-Jarvis-Gateway': key } })).json();
  assert.equal(status.features.includes('videosync'), false);
});

test('Video sync PC: with a helper the room offers the switch', async t => {
  const browser = { videoRead: async () => ({ state: 'none' }), status: async () => ({ connected: true, url: null }) };
  const { base, key, app } = await serve(t, { browser });
  assert.ok(app.videoSync instanceof VideoSync);
  const status = await (await fetch(base + '/api/status', { headers: { 'X-Jarvis-Gateway': key } })).json();
  assert.ok(status.features.includes('videosync'));
});

test('Video sync PC: the screensaver\'s strip waits while a video has it', async t => {
  const videoSync = { tell: async () => ({}), drop: async () => {}, streaming: () => true, close() {} };
  const { base, key } = await serve(t, { videoSync });
  const got = await (await fetch(base + '/api/standby/strip', { method: 'POST', body: JSON.stringify({ strips: { [STRIP]: 'ff0000' } }),
    headers: { Origin: base, 'X-Jarvis-Remote': '1', 'Content-Type': 'application/json', 'X-Jarvis-Gateway': key } })).json();
  assert.deepEqual(got, { ok: true, take: true }, 'one sender at a time');
});

// ------------------------------------------------- the real chain, in Chrome
// A film whose top half is red and bottom half blue plays in a real tab.
// The Mini's plan reaches the real server, the real browser reads the tab in
// a world of its own, and a pretend helper gets the strip's packets.
const FILM = `<!doctype html><title>Film</title><style>html,body{margin:0;background:#000}video{width:100vw;height:100vh;display:block}</style>
<video muted autoplay playsinline></video><canvas width=320 height=180 hidden></canvas><script>
const c=document.querySelector('canvas'),g=c.getContext('2d'),v=document.querySelector('video');
(function paint(t){g.fillStyle='#e00000';g.fillRect(0,0,320,90);g.fillStyle='#0000e0';g.fillRect(0,90,320,90);g.fillStyle='rgb('+(t%2)+',0,0)';g.fillRect(0,0,1,1);requestAnimationFrame(paint);})(0);
v.srcObject=c.captureStream(30);v.play();
window.lockIt=async()=>{const a=await navigator.requestMediaKeySystemAccess('org.w3.clearkey',[{initDataTypes:['keyids'],videoCapabilities:[{contentType:'video/mp4; codecs="avc1.42E01E"'}]}]);
const w=document.createElement('video');w.muted=true;await w.setMediaKeys(await a.createMediaKeys());w.srcObject=v.srcObject;v.replaceWith(w);await w.play();return Boolean(w.mediaKeys);};
</script>`;

test('real browser: the strip copies the film in the tab, from a world the site cannot see', { skip: !existsSync(binary), timeout: 70000 }, async t => {
  const profile = mkdtempSync(join(tmpdir(), 'jarvis-videosync-'));
  const cdpPort = await freePort(), helperPort = await freePort();
  const fixture = http.createServer((req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(FILM); });
  fixture.listen(0, '127.0.0.1'); await once(fixture, 'listening');
  const packets = [];
  const { server: helperServer, sync: strip } = createLightSync({ ip: '192.0.2.10', port: helperPort, layoutFile: LAYOUT,
    send: blob => { const m = JSON.parse(blob).msg; packets.push(m.cmd === 'razer' ? Buffer.from(m.data.pt, 'base64') : m.cmd); } });
  helperServer.listen(helperPort, '127.0.0.1'); await once(helperServer, 'listening');
  const browser = new Browser({ home: '', profile, port: cdpPort, headless: true, binary });
  const key = 'e'.repeat(64);
  const lights = { snapshot: async () => ({ ok: true, lights: [] }), request: async () => ({ ok: true }) };
  const app = createApp({ browser, lights, ambient: { snapshot: async () => ({}) }, pairing: new Pairing(), gateway: { key, peers: ['127.0.0.1'] },
    lightsync: new LightSyncLauncher({ script: 'unused', port: helperPort }) });
  app.server.listen(0, '127.0.0.1'); await once(app.server, 'listening');
  const base = 'http://127.0.0.1:' + app.server.address().port; browser.home = base + '/tv';
  t.after(async () => { await app.videoSync.close(); await browser.close(); app.server.closeAllConnections(); app.server.close(); helperServer.close(); fixture.close(); await sleep(300); rmSync(profile, { recursive: true, force: true }); });
  const mini = body => fetch(base + '/api/videosync', { method: 'POST', body: JSON.stringify(body),
    headers: { Origin: base, 'X-Jarvis-Remote': '1', 'Content-Type': 'application/json', 'X-Jarvis-Gateway': key } }).then(r => r.json());
  await browser.start();
  await browser.navigate('http://127.0.0.1:' + fixture.address().port + '/');
  const { session } = await browser.active();
  await until(async () => (await session.send('Runtime.evaluate', { expression: 'document.querySelector("video").readyState', returnByValue: true })).result.value, n => n >= 2);

  await mini({ read: true, send: true });
  const frames = () => packets.filter(p => Buffer.isBuffer(p) && p[3] === 0xB0);
  await until(async () => frames().length, n => n >= 8);
  assert.ok(!packets.includes('turn'), 'a video never turns the strip on');
  assert.equal(packets.find(Buffer.isBuffer).toString('base64'), 'uwABsQEK', 'the stream starts with the start packet');
  // 15 pieces: 3 up the right, 5 along the top, 2 down the left, 5 along the bottom.
  const last = frames().at(-1), cols = [];
  for (let i = 0; i < 15; i++) cols.push([...last.subarray(6 + 3 * i, 9 + 3 * i)]);
  for (const i of [3, 4, 5, 6, 7]) assert.ok(cols[i][0] > 150 && cols[i][2] < 60, 'the top of the wall wears the top of the film: ' + cols[i]);
  for (const i of [10, 11, 12, 13, 14]) assert.ok(cols[i][2] > 150 && cols[i][0] < 60, 'the bottom wears the bottom: ' + cols[i]);
  const said = await mini({ read: true, send: true });
  assert.equal(said.state, 'playing'); assert.equal(said.app, true);
  assert.ok(said.ms < 40, 'a read is quick: ' + said.ms + ' ms');
  assert.equal((await session.send('Runtime.evaluate', { expression: 'typeof window.__jarvisVideoSync + typeof window.__jarvisVideoSyncRun', returnByValue: true })).result.value,
    'undefinedundefined', 'the site sees none of it');

  // The Mini says stop: the stop packet is out before the answer comes.
  await mini({ read: true, send: false });
  assert.equal(packets.at(-1).toString('base64'), 'uwABsQAL', 'stopped at once');
  assert.equal(strip.status().running, false);
  const n = frames().length;
  await sleep(400);
  assert.equal(frames().length, n, 'nothing after the stop');

  // A page that loads anew has a new world, and the read goes on.
  await session.send('Page.reload');
  await until(async () => (await session.send('Runtime.evaluate', { expression: 'document.querySelector("video")?.readyState || 0', returnByValue: true })).result.value, v => v >= 2);
  await mini({ read: true, send: true });
  await until(async () => frames().length, m => m > n + 3);

  // A film that locks its picture (here Clear Key, Netflix's way) reads as protected.
  assert.equal((await session.send('Runtime.evaluate', { expression: 'lockIt()', awaitPromise: true, returnByValue: true })).result.value, true);
  await until(async () => (await mini({ read: true, send: true })).state, s => s === 'protected');

  // Home has nothing to copy.
  await browser.homePage();
  await until(async () => (await mini({ read: true, send: true })).app, a => a === false, 4000);
});
