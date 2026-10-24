// Light sync for the living room TV: the same page as the bedroom
// (tvos/lightsync.html), served from the P3, with its frames streamed to the
// Govee strip behind the living room TV.
//
// It is a separate helper on purpose. The P3 runs an older living room UI
// that is not in this repo, so it never touches server.mjs or that install.
// It listens on 127.0.0.1 only: the page runs in the P3's own Edge.
//
// The wire is the one homectl/strip.py uses in the bedroom: Govee's "razer"
// LAN command. One start packet, then one frame per animation step, each
// segment its own colour, by UDP to port 4003. With no frame for 2 seconds
// it sends the stop packet, and the strip goes back to what it showed before.
// It only ever sends. Nothing here listens on the network, so Windows has no
// reason to put a firewall question on the TV.
//
//   node lightsync.mjs --ip 192.168.1.195          serve on 127.0.0.1:18142
//   node lightsync.mjs                             the address from ../lightsync.json
//   node lightsync.mjs --open                      put the page on the TV
//   node lightsync.mjs --open --mode pulse --lead -0.5
//
// The living room remote's Light sync button reaches this through
// server.mjs (LightSyncLauncher, below), which starts the helper first if it
// is not running.
import http from 'node:http';
import dgram from 'node:dgram';
import { spawn } from 'node:child_process';
import { readFileSync, existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = dirname(fileURLToPath(import.meta.url));
export const PORT = 18142;            // 18140 is the launcher, 18141 karaoke
export const ROOM = 'living room';
const STRIP_PORT = 4003;
const IDLE_MS = 2000;
const MIN_GAP_MS = 1000 / 45;
const MAX_SEGMENTS = 80;

// ------------------------------------------------------------- packets
const xor = bytes => bytes.reduce((a, b) => a ^ b, 0);
function packet(command, data, size = data.length) {
  const body = [0xBB, 0x00, size, command, ...data];
  return Buffer.from([...body, xor(body)]);
}
/** BB 00 01 B1 01 0A starts streaming, BB 00 01 B1 00 0B stops it. */
export const startPacket = (on = true) => packet(0xB1, [on ? 1 : 0]);
/** One frame: a stretch flag, a count, then r, g, b per segment. The size
 * slot is 0xFA, which is what LedFx found works on every strip it lists. */
export function framePacket(colours) {
  if (!colours.length || colours.length > MAX_SEGMENTS) throw new Error('A frame is 1 to 80 colours.');
  const data = [0, colours.length];
  for (const [r, g, b] of colours) data.push(r & 255, g & 255, b & 255);
  return packet(0xB0, data, 0xFA);
}
export const razer = blob => Buffer.from(JSON.stringify({ msg: { cmd: 'razer', data: { pt: blob.toString('base64') } } }));
const command = (cmd, value) => Buffer.from(JSON.stringify({ msg: { cmd, data: { value } } }));

/** "rrggbb..." to [[r, g, b], ...], or an error for anything else. */
export function parseColours(hex) {
  if (typeof hex !== 'string' || !/^(?:[0-9a-fA-F]{6}){1,80}$/.test(hex)) throw new Error('A frame is 1 to 80 colours as rrggbb hex.');
  const out = [];
  for (let i = 0; i < hex.length; i += 6) out.push([0, 2, 4].map(k => parseInt(hex.slice(i + k, i + k + 2), 16)));
  return out;
}

// -------------------------------------------------------------- layout
/** The same reading of data/strips.json as homectl/strip.py: each run is a
 * line holding n segments, and a segment sits in the middle of its share. */
export function segmentPoints(layout) {
  const pts = [];
  for (const run of layout.runs || []) {
    const [[x0, y0], [x1, y1]] = [run.from, run.to];
    for (let k = 0; k < run.n; k++) {
      const f = (k + 0.5) / run.n;
      pts.push([+(x0 + (x1 - x0) * f).toFixed(4), +(y0 + (y1 - y0) * f).toFixed(4)]);
    }
  }
  return pts;
}
export function roomLayout(file, ip) {
  const all = JSON.parse(readFileSync(file, 'utf8')).strips || {};
  const strips = Object.entries(all).filter(([, s]) => s.room === ROOM)
    .map(([name, s]) => ({ name, segments: s.segments, calibrated: Boolean(s.calibrated),
      points: segmentPoints(s), live: Boolean(ip), why: ip ? null : 'no address for the strip: start with --ip' }));
  const lead = Object.values(all).find(s => s.room === ROOM && Number.isFinite(s.lead_s))?.lead_s;
  return { ok: true, room: ROOM, strips, lead_s: lead ?? -0.4 };
}

// ---------------------------------------------------------------- sync
/** One sync at a time, fed by the page, ended by its silence. */
export class Sync {
  constructor({ ip, send, idleMs = IDLE_MS, clock = Date.now }) {
    Object.assign(this, { ip, send, idleMs, clock });
    this.running = false; this.last = 0; this.sentAt = 0; this.frames = 0; this.timer = null;
  }
  frame(hex, { wake = true } = {}) {
    const colours = parseColours(hex);
    const now = this.clock();
    if (!this.running) {
      // On first: a strip that is off cannot stream. Turning it on is fine,
      // a person opened the page. A video playing is nobody asking for the
      // light, so video sync sends `wake: false` (videosync.mjs): the Mini
      // says send only while the strip is on.
      if (wake) this.send(command('turn', 1));
      this.send(razer(startPacket(true)));
      this.running = true; this.frames = 0; this.since = now;
      this.timer = setInterval(() => { if (this.clock() - this.last > this.idleMs) this.stop(); }, 250);
      this.timer.unref?.();
    }
    this.last = now;
    if (now - this.sentAt < MIN_GAP_MS) return { ok: true, sent: [] };
    this.sentAt = now; this.frames++;
    this.send(razer(framePacket(colours)));
    return { ok: true, sent: [ROOM] };
  }
  stop() {
    const was = this.running;
    if (was) { this.send(razer(startPacket(false))); this.send(razer(startPacket(false))); }
    clearInterval(this.timer); this.timer = null; this.running = false;
    return { ok: true, was_running: was };
  }
  status() {
    return { running: this.running, frames: this.frames, since: this.running ? this.since : null,
      idle_ms: this.last ? this.clock() - this.last : null, ip: this.ip };
  }
}

// -------------------------------------------------------------- server
function find(...names) {
  // The repo has tvos/ and data/ beside livingroom/. So does the P3 folder.
  for (const name of names) for (const base of [join(ROOT, '..'), ROOT]) {
    const file = join(base, name); if (existsSync(file)) return file;
  }
  throw new Error('Missing ' + names[0]);
}
export function createLightSync({ ip, port = PORT, send, layoutFile = find('data/strips.json') } = {}) {
  const sock = send ? null : dgram.createSocket('udp4');
  const out = send || (blob => sock.send(blob, STRIP_PORT, ip));
  const sync = new Sync({ ip, send: out });
  const page = () => readFileSync(find('tvos/lightsync.html'), 'utf8')
    .replaceAll('__TVOS_API__', '/api').replaceAll('__TVOS_ASSETS__', '').replaceAll('__TOKEN__', '');
  const hosts = new Set(['127.0.0.1:' + port, 'localhost:' + port]);
  const server = http.createServer(async (req, res) => {
    const reply = (status, body, type = 'application/json; charset=utf-8') => {
      res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
      res.end(typeof body === 'string' || Buffer.isBuffer(body) ? body : JSON.stringify(body));
    };
    try {
      // Only the P3's own browser, by its own name. A page from anywhere else
      // in that browser cannot pass the origin and content-type checks below.
      if (!hosts.has(req.headers.host || '')) return reply(403, { ok: false, error: 'Unknown host.' });
      const path = new URL(req.url, 'http://' + req.headers.host).pathname;
      if (req.method === 'GET') {
        if (path === '/' || path === '/lightsync') return reply(200, page(), 'text/html; charset=utf-8');
        if (path === '/lightsync.js') return reply(200, readFileSync(find('tvos/lightsync.js')), 'text/javascript; charset=utf-8');
        if (path === '/fonts/geist-latin.woff2') return reply(200, readFileSync(find('tvos/fonts/geist-latin.woff2')), 'font/woff2');
        if (path === '/api/strip/layout') return reply(200, roomLayout(layoutFile, ip));
        if (path === '/api/strip/status') return reply(200, sync.status());
        return reply(404, { ok: false, error: 'No such route.' });
      }
      if (req.method !== 'POST') return reply(405, { ok: false, error: 'GET or POST.' });
      if (req.headers.origin && !hosts.has(req.headers.origin.replace(/^http:\/\//, ''))) return reply(403, { ok: false, error: 'Wrong origin.' });
      let raw = '';
      for await (const chunk of req) { raw += chunk; if (raw.length > 8192) return reply(413, { ok: false, error: 'Too large.' }); }
      // The page stops the sync with sendBeacon, which cannot set JSON. Stopping is harmless.
      if (path === '/api/strip/stop') return reply(200, sync.stop());
      if (!(req.headers['content-type'] || '').startsWith('application/json')) return reply(415, { ok: false, error: 'Send JSON.' });
      if (path === '/api/strip/frame') {
        if (!ip) return reply(503, { ok: false, error: 'No address for the strip.' });
        const body = JSON.parse(raw || '{}');
        const hex = body?.strips?.[roomLayout(layoutFile, ip).strips[0]?.name];
        if (hex === undefined) return reply(400, { ok: false, error: 'Send {strips: {name: colours}} for the living room strip.' });
        return reply(200, sync.frame(hex, { wake: body.wake !== false }));
      }
      return reply(404, { ok: false, error: 'No such route.' });
    } catch (error) { reply(400, { ok: false, error: error.message }); }
  });
  server.on('close', () => { sync.stop(); sock?.close(); });
  return { server, sync };
}

// ------------------------------------------------------------- the TV
/** Put the page on the living room TV through Edge's debugging port, the
 * way browser.mjs opens an app: a new tab, brought to the front. The
 * remote's Home closes every tab but the launcher, so Home ends it. */
export async function openOnTv({ url, cdp = 'http://127.0.0.1:9225' }) {
  const res = await fetch(cdp + '/json/new?' + encodeURIComponent(url), { method: 'PUT', signal: AbortSignal.timeout(4000) });
  if (!res.ok) throw new Error('The TV browser refused the new tab.');
  const page = await res.json();
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((ok, fail) => { ws.onopen = ok; ws.onerror = () => fail(new Error('No connection to the TV tab.')); });
  ws.send(JSON.stringify({ id: 1, method: 'Page.bringToFront' }));
  await new Promise(ok => { ws.onmessage = ok; setTimeout(ok, 1500); });
  ws.close();
  return { ok: true, tab: page.id, url };
}

// ------------------------------------------------------ for server.mjs
export const MODES = ['pulse', 'orbit', 'tide', 'heartbeat'];
/** What the living room server needs to put light sync on the TV: the
 * page's address, with the helper running behind it. The helper starts on
 * the first press if it is not up, so after a reboot the button still works,
 * one slower press later. */
export class LightSyncLauncher {
  constructor({ script, port = PORT, spawner = spawn, fetcher = fetch, waitMs = 4000 }) {
    Object.assign(this, { script, spawner, fetcher, waitMs, base: 'http://127.0.0.1:' + port });
  }
  /** The helper beside the living room install, or null: no button then. */
  static find(dir = process.env.JARVIS_LIGHTSYNC_DIR || (process.platform === 'win32' ? 'C:\\Users\\Public\\JarvisLightSync' : '')) {
    const script = dir ? join(dir, 'livingroom', 'lightsync.mjs') : '';
    return script && existsSync(script) ? new LightSyncLauncher({ script }) : null;
  }
  async up() {
    try { return (await this.fetcher(this.base + '/api/strip/status', { signal: AbortSignal.timeout(800) })).ok; }
    catch { return false; }
  }
  async ensure() {
    if (await this.up()) return;
    const child = this.spawner(process.execPath, [this.script], { cwd: dirname(this.script), detached: true, stdio: 'ignore', windowsHide: true });
    child.unref?.();
    const end = Date.now() + this.waitMs;
    while (Date.now() < end) { if (await this.up()) return; await new Promise(r => setTimeout(r, 200)); }
    throw new Error('Light sync did not start on the P3.');
  }
  url(mode) { return this.base + '/' + (MODES.includes(mode) ? '?mode=' + mode : ''); }
}

// ------------------------------------------------- the screensaver's strip
/** The strip wears the screensaver's own picture while it shows a theme
 * (homectl/themelights.py). The TV page reports what its screensaver shows;
 * that goes to the Mini through the lights bridge ("standby"), and the Mini
 * says whether the room follows the theme. While it does, the page's frames
 * (the theme's picture at each piece of the strip, tvos/standby.js `edge`)
 * go to the light sync helper above, which streams them to the strip. The
 * bridge is a new SSH login each time, so it is asked when the screensaver
 * changes and once a minute; the page may report more often than that. */
export class ThemeStrip {
  constructor({ lights, launcher, fetcher = fetch, clock = Date.now, askEveryMs = 60000, keepMs = 150000, waitMs = 6000 }) {
    Object.assign(this, { lights, launcher, fetcher, clock, askEveryMs, keepMs, waitMs });
    this.key = ''; this.askedAt = -Infinity; this.asking = null; this.feed = null; this.sending = false; this.layout = null;
  }
  async report(body) {
    if (!body || typeof body !== 'object' || Array.isArray(body) || Object.keys(body).some(k => !['on', 'view'].includes(k))
      || typeof body.on !== 'boolean' || !(body.view == null || (typeof body.view === 'string' && /^[a-z0-9-]{1,60}$/.test(body.view))))
      throw Object.assign(new Error('Invalid screensaver report.'), { status: 400 });
    const on = body.on, view = on ? body.view ?? null : null, key = JSON.stringify([on, view]), now = this.clock();
    if (key !== this.key) this.feed = null;
    if (key !== this.key || now - this.askedAt >= this.askEveryMs) {
      this.key = key; this.askedAt = now;
      this.asking = this.ask(key, on, view).catch(() => {});
    }
    await Promise.race([this.asking, new Promise(ok => setTimeout(ok, this.waitMs).unref?.())]);
    const feed = this.live();
    return { ok: true, strip: feed && feed.view === view ? feed.layout : null };
  }
  async ask(key, on, view) {
    const r = await this.lights.request({ action: 'standby', on, view, strip: Boolean(this.launcher) });
    if (key !== this.key) return;
    if (!r?.ok || !on || !view || r.following !== view || !r.strip || !this.launcher) { this.feed = null; return; }
    await this.launcher.ensure();
    if (!this.layout) {
      const got = await (await this.fetcher(this.launcher.base + '/api/strip/layout', { signal: AbortSignal.timeout(2000) })).json();
      const strip = got?.strips?.find(s => s && s.live !== false && typeof s.name === 'string' && Array.isArray(s.points));
      if (!strip) return;
      this.layout = { strips: [{ name: strip.name, points: strip.points, live: true }], lead_s: Number.isFinite(got.lead_s) ? got.lead_s : -0.4 };
    }
    if (key === this.key) this.feed = { view, layout: this.layout, at: this.clock() };
  }
  live() { return this.feed && this.clock() - this.feed.at <= this.keepMs ? this.feed : null; }
  /** The Mini took the strip back: stop now, and ask again at the next report. */
  drop() { this.feed = null; this.askedAt = -Infinity; return { ok: true }; }
  /** One frame from the page. take false: the room is not following, stop. */
  frame(body) {
    const feed = this.live(), name = feed?.layout.strips[0].name, hex = body?.strips?.[name];
    if (!feed || typeof hex !== 'string' || !/^(?:[0-9a-fA-F]{6}){1,80}$/.test(hex)) return { ok: true, take: false };
    if (this.sending) return { ok: true, take: true };
    this.sending = true;
    this.fetcher(this.launcher.base + '/api/strip/frame', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ strips: { [name]: hex } }), signal: AbortSignal.timeout(1000) })
      .catch(() => {}).finally(() => { this.sending = false; });
    return { ok: true, take: true };
  }
}

/** {"ip": "..."} beside the folders, so a press can start the helper with no arguments. */
function configIp() {
  try { const ip = JSON.parse(readFileSync(join(ROOT, '..', 'lightsync.json'), 'utf8')).ip; return typeof ip === 'string' ? ip : undefined; }
  catch { return undefined; }
}

async function main() {
  const args = process.argv.slice(2);
  const option = (name, fallback) => { const i = args.indexOf(name); return i < 0 ? fallback : args[i + 1]; };
  const port = Number(option('--port', PORT));
  if (args.includes('--open')) {
    const q = new URLSearchParams();
    if (option('--mode')) q.set('mode', option('--mode'));
    if (option('--lead')) q.set('lead', option('--lead'));
    const url = 'http://127.0.0.1:' + port + '/' + (q.size ? '?' + q : '');
    console.log(JSON.stringify(await openOnTv({ url })));
    return;
  }
  const ip = option('--ip') ?? configIp();
  if (ip && !/^\d{1,3}(\.\d{1,3}){3}$/.test(ip)) throw new Error('--ip takes an IPv4 address.');
  const { server } = createLightSync({ ip, port });
  await new Promise((ok, fail) => { server.once('error', fail); server.listen(port, '127.0.0.1', ok); });
  console.log('Light sync: http://127.0.0.1:' + port + '/ streaming to ' + (ip || 'nothing (no --ip and no lightsync.json)'));
  const stop = () => { server.close(); process.exit(0); };
  process.on('SIGINT', stop); process.on('SIGTERM', stop);
}
if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href)
  main().catch(error => { console.error(error.message); process.exit(1); });
