#!/usr/bin/env node
// Pictures of a game at chosen moments, taken on this Mac with no TV.
//
// It starts the living room's own server (livingroom/server.mjs) with a
// hidden Chrome as its TV, opens the game the way the phone does
// (POST /api/actions {type:'game'}), and lets the game's own practice
// player play it forward. Use it to look at a game before it goes near the
// real TV.
//
//   node tools/games_shots.mjs tennis                 title, then 2, 6, 12 and 25 seconds in
//   node tools/games_shots.mjs golf --at 1,4,9,40     other moments
//   node tools/games_shots.mjs menu                   the list of games
//   node tools/games_shots.mjs skate --out /tmp/x     where the pictures go
//   node tools/games_shots.mjs brawl --seed 7 --opts '{"level":2}'
//
// Each picture is <out>/<game>-<seconds>.jpg at 1920 by 1080.
import { once } from 'node:events';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import net from 'node:net';
import { createApp, Pairing } from '../livingroom/server.mjs';
import { Browser } from '../livingroom/browser.mjs';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(name); return i < 0 ? fallback : args[i + 1]; };
const game = args[0] && !args[0].startsWith('--') ? args[0] : 'menu';
const at = option('--at', '2,6,12,25').split(',').map(Number);
const out = resolve(option('--out', join(tmpdir(), 'jarvis-games')));
const seed = option('--seed', '11');
const opts = option('--opts', null);
const binary = process.env.JARVIS_TEST_BROWSER || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const sleep = ms => new Promise(done => setTimeout(done, ms));

export async function stage({ lights: room } = {}) {
  if (!existsSync(binary)) throw new Error('Chrome was not found at ' + binary);
  const profile = mkdtempSync(join(tmpdir(), 'jarvis-games-'));
  const probe = net.createServer();
  probe.listen(0, '127.0.0.1');
  await once(probe, 'listening');
  const cdpPort = probe.address().port;
  await new Promise(done => probe.close(done));
  const browser = new Browser({ home: '', profile, port: cdpPort, headless: true, binary });
  // No light and no picture service is real here: the game needs neither.
  // A test of the lights page hands in a pretend room of its own.
  const lights = room || { snapshot: async () => ({ ok: true, lights: [] }), set: async () => ({ ok: true }), looks: async () => ({ ok: true, looks: [] }), look: async () => ({ ok: true }) };
  const ambient = { snapshot: async () => ({ available: false }) };
  const app = createApp({ browser, lights, ambient, pairing: new Pairing() });
  app.server.listen(0, '127.0.0.1');
  await once(app.server, 'listening');
  const base = 'http://127.0.0.1:' + app.server.address().port;
  browser.home = base + '/tv';
  await browser.start();
  const token = app.pairing.issue();
  const post = (path, body) => fetch(base + path, { method: 'POST', headers: { Origin: base, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1', Cookie: 'jarvis_remote=' + token }, body: JSON.stringify(body) }).then(r => r.json());
  const get = path => fetch(base + path, { headers: { Cookie: 'jarvis_remote=' + token } }).then(r => r.json());
  const act = (...actions) => post('/api/actions', { actions });
  const errors = [];
  let watched = null;
  // The page the game is on, at the TV's size, with its errors written down.
  async function page() {
    const { page, session } = await browser.active();
    if (watched !== page.id) {
      watched = page.id;
      session.socket.addEventListener('message', event => {
        const m = JSON.parse(event.data);
        if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
        if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') errors.push(m.params.entry.text + ' ' + (m.params.entry.url || ''));
      });
      await session.send('Runtime.enable');
      await session.send('Log.enable');
      await session.send('Emulation.setDeviceMetricsOverride', { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
    }
    return session;
  }
  async function read(expression) {
    const session = await page();
    const got = await session.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (got.exceptionDetails) throw new Error(got.exceptionDetails.exception?.description || got.exceptionDetails.text);
    return got.result?.value;
  }
  async function until(expression, ms = 8000) {
    const end = Date.now() + ms;
    let value;
    while (Date.now() < end) {
      try { value = await read(expression); } catch (error) { value = null; }
      if (value) return value;
      await sleep(80);
    }
    throw new Error('The page never reached: ' + expression + (errors.length ? '\n' + errors.join('\n') : ''));
  }
  async function shot(file) {
    const session = await page();
    const got = await session.send('Page.captureScreenshot', { format: 'jpeg', quality: 82 });
    mkdirSync(resolve(file, '..'), { recursive: true });
    writeFileSync(file, Buffer.from(got.data, 'base64'));
    return file;
  }
  async function close() {
    await browser.close();
    app.server.closeAllConnections();
    app.server.close();
    await sleep(300);
    rmSync(profile, { recursive: true, force: true });
  }
  return { app, browser, base, act, get, post, read, until, shot, close, errors, page, sleep };
}

async function main() {
  const tv = await stage();
  try {
    await tv.act(game === 'menu' ? { type: 'game' } : { type: 'game', id: game });
    await tv.page();
    if (game === 'menu') {
      await tv.until('window.jarvisHub && jarvisHub.ready');
      await sleep(900);
      console.log(await tv.shot(join(out, 'menu.jpg')));
      await tv.act({ type: 'key', key: 'right' }, { type: 'key', key: 'right' });
      await sleep(900);
      console.log(await tv.shot(join(out, 'menu-2.jpg')));
    } else {
      // The same page with a fixed seed, so two runs give the same pictures.
      await tv.read(`location.replace(location.pathname + '?seed=${Number(seed) | 0}')`).catch(() => {});
      await sleep(300);
      await tv.until('window.jarvisGame && jarvisGame.scene === "title"');
      if (opts) await tv.read(`localStorage.setItem('jarvis.games.${game}.opts', ${JSON.stringify(opts)}); location.reload()`).catch(() => {});
      if (opts) { await sleep(300); await tv.until('window.jarvisGame && jarvisGame.scene === "title"'); }
      await tv.read('jarvisGame.advance(4)');
      console.log(await tv.shot(join(out, game + '-title.jpg')));
      await tv.act({ type: 'key', key: 'enter' });
      await tv.until('jarvisGame.scene === "play"');
      let now = 0;
      for (const t of at) {
        const scene = await tv.read(`jarvisGame.advance(${Math.max(0, t - now)}, true)`);
        now = t;
        // A few real frames, so sparks from the last moment are in the air.
        await sleep(120);
        console.log(await tv.shot(join(out, `${game}-${t}.jpg`)), scene, JSON.stringify(await tv.read('jarvisGame.state()')));
      }
    }
    if (tv.errors.length) { console.error('PAGE ERRORS:\n' + tv.errors.join('\n')); process.exitCode = 1; }
  } finally {
    await tv.close();
  }
}
if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) main().catch(error => { console.error(error.stack || error.message); process.exit(1); });
