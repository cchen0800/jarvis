// The strip behind the living room TV copies the video that plays on it.
//
// Chris, 2026-10-24: "a similar effect as the Govee strips that mimic the
// color on the screen". The bedroom TV app reads its video with
// tvos/videosync.js (BurseStage VideoSync.swift). This is the same script
// for the living room: it runs inside the playing Chrome tab, in a script
// world of its own that the site cannot see (browser.mjs videoRead), about
// 20 times a second. What it gives back goes to the light sync helper
// (lightsync.mjs, 127.0.0.1:18142), which streams the strip.
//
// The switch lives on the Mini (homectl/videosync.py, "Video sync" on the
// phone's Lights tab). The Mini tells this PC what to do every 2 seconds
// while it is on, through the gateway (POST /api/videosync, the Mini's key
// only):
//
//   {read: true, send: true}    read the video and stream the strip
//   {read: true, send: false}   read once a second, only to say what plays
//   {read: false, send: false}  do nothing
//
// `send` is false while a light show has the strip, while the TV is off or
// on another input, while the strip is off, and after Chris set the strip by
// hand. The Mini knows those things and this PC does not. A plan the Mini
// has not said again for 20 seconds is over, so a Mini that restarts never
// leaves the strip streaming.
//
// The answer tells the Mini what the script last found (`state`: playing,
// none, protected, locked, error), whether an app is in front (`app`), and
// what a read costs. The phone shows the words for `protected`: Netflix and
// the other locked apps read black.
//
// One sender: a send that turns false stops the helper's stream at once,
// before this answers, so a light show the Mini starts next is never cut
// off by a stop packet sent two seconds later. The screensaver's strip
// (ThemeStrip) runs only on the home page, and this never does.
import { existsSync, readFileSync, statSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
// tvos/videosync.js, shared with the bedroom. In the repo it is read from
// tvos/; the P3's copy keeps it in public/. Read again when it changes, so
// a copied file works without a restart.
const kept = { file: null, mtime: 0, text: '' };
export function videoScript() {
  for (const file of [join(HERE, 'public', 'videosync.js'), join(HERE, '..', 'tvos', 'videosync.js')]) {
    if (!existsSync(file)) continue;
    const mtime = statSync(file).mtimeMs;
    if (kept.file !== file || kept.mtime !== mtime) Object.assign(kept, { file, mtime, text: readFileSync(file, 'utf8').trim() });
    return kept.text;
  }
  throw new Error('The video sync script is missing on this P3. Copy tvos/videosync.js to public/.');
}

/** What the Mini may send: two switches and nothing else. */
export function validateVideoSync(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body) || Object.keys(body).some(k => !['read', 'send'].includes(k))
    || typeof body.read !== 'boolean' || typeof body.send !== 'boolean')
    throw Object.assign(new Error('Invalid video sync plan.'), { status: 400 });
  return { read: body.read, send: body.read && body.send };
}

export class VideoSync {
  constructor({ browser, launcher, fetcher = fetch, clock = Date.now, script = videoScript,
    everyMs = 50, slowMs = 1000, keepMs = 20000, streamMs = 2500, later = (fn, ms) => setTimeout(fn, ms).unref?.() }) {
    Object.assign(this, { browser, launcher, fetcher, clock, script, everyMs, slowMs, keepMs, streamMs, later });
    this.plan = { read: false, send: false, until: 0 };
    this.state = 'idle'; this.stateAt = 0; this.app = false; this.ms = 0;
    this.sent = 0; this.sentAt = -Infinity; this.posting = false; this.open = false; this.inflight = null;
    this.layout = null; this.running = false; this.why = null;
  }

  /** The Mini's plan. Answers what the script last found. */
  async tell(plan) {
    const now = this.clock();
    this.plan = { read: plan.read, send: plan.send, until: plan.read ? now + this.keepMs : 0 };
    if (!plan.send && this.open) await this.stopStream();
    if (plan.read) {
      try { await this.ready(); } catch (error) { this.why = error.message; }
      this.wake();
    }
    return this.status();
  }

  /** The Mini's show took the strip: no frame goes until the Mini says so. */
  async drop() {
    this.plan = { ...this.plan, send: false };
    await this.stopStream();
    return { ok: true };
  }

  /** The server closes: nothing more runs, and the strip goes back. */
  close() { this.plan = { read: false, send: false, until: 0 }; return this.stopStream(); }

  /** A frame went to the strip a moment ago. ThemeStrip waits while it is so. */
  streaming() { return this.clock() - this.sentAt <= this.streamMs; }

  status() {
    return { ok: true, read: this.live() && this.plan.read, send: this.live() && this.plan.send, state: this.state,
      age_ms: this.stateAt ? this.clock() - this.stateAt : null, app: this.app, ms: this.ms,
      sent: this.sent, streaming: this.streaming(), ...(this.why ? { why: this.why } : {}) };
  }

  live() { return this.clock() < this.plan.until; }

  // The helper running and the strip's layout, as ThemeStrip reads it.
  async ready() {
    if (!this.launcher) throw new Error('Light sync is not set up on this P3.');
    await this.launcher.ensure();
    if (this.layout) return;
    const got = await (await this.fetcher(this.launcher.base + '/api/strip/layout', { signal: AbortSignal.timeout(2000) })).json();
    const strip = got?.strips?.find(s => s && s.live !== false && typeof s.name === 'string' && Array.isArray(s.points));
    if (!strip) throw new Error('The helper has no strip to send to.');
    this.layout = { strips: [{ name: strip.name, points: strip.points }], lead_s: Number.isFinite(got.lead_s) ? got.lead_s : -0.4 };
    this.why = null;
  }

  wake() {
    if (this.running) return;
    this.running = true;
    this.later(() => this.tick(), 0);
  }

  async tick() {
    if (!this.live() || !this.plan.read || !this.layout) {
      this.running = false; this.app = false;
      if (this.open) await this.stopStream();
      this.state = 'idle'; this.stateAt = this.clock();
      return;
    }
    const began = this.clock();
    let got;
    try { got = await this.browser.videoRead(this.script(), this.layout); }
    catch (error) { got = { ok: false, state: 'error', why: String(error.message || error).slice(0, 200) }; }
    this.app = Boolean(got?.app);
    this.state = got?.state || 'error'; this.stateAt = this.clock();
    if (Number.isFinite(got?.ms)) this.ms = got.ms;
    if (this.plan.send && this.live() && got?.send && got.strips) this.post(got.strips);
    const wait = this.plan.send && this.app ? this.everyMs : this.slowMs;
    this.later(() => this.tick(), Math.max(0, wait - (this.clock() - began)));
  }

  // One frame to the helper, never two at once. A video never turns the
  // strip on (`wake: false`): the Mini says send only while it is on.
  post(strips) {
    const name = this.layout.strips[0].name, hex = strips[name];
    if (typeof hex !== 'string' || this.posting) return;
    this.posting = true; this.open = true; this.sent++; this.sentAt = this.clock();
    this.inflight = this.fetcher(this.launcher.base + '/api/strip/frame', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ strips: { [name]: hex }, wake: false }), signal: AbortSignal.timeout(1000) })
      .catch(() => {}).finally(() => { this.posting = false; });
  }

  // The strip goes back to its own look now, not after two silent seconds.
  // A frame still on its way goes first: landing after the stop, it would
  // start the stream again.
  async stopStream() {
    const was = this.open;
    this.open = false; this.sentAt = -Infinity;
    if (!was || !this.launcher) return;
    await this.inflight;
    try { await this.fetcher(this.launcher.base + '/api/strip/stop', { method: 'POST', signal: AbortSignal.timeout(1500) }); }
    catch {}
  }
}
