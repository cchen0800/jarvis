// The light sync page itself (tvos/lightsync.js), run without a browser.
// The helper serves this file to the living room TV, and the bedroom serves
// it too, so what it sends is what both strips get.
//
// Chris, 2026-10-01: "make the screen black but with a colored orb moving
// throughout the page and the lightstrips use that orb as a light." These
// hold the screensaver's promises: it marks its frames, it only uses a strip
// that is on, it backs off when the room says no, and it never sends a stop
// that could end someone else's light sync.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { roomLayout } from '../lightsync.mjs';

const SOURCE = readFileSync(fileURLToPath(new URL('../../tvos/lightsync.js', import.meta.url)), 'utf8');
const LAYOUT = roomLayout(fileURLToPath(new URL('../../data/strips.json', import.meta.url)), '192.168.1.98');
const STRIP = 'living room TV light';

/** Run the page with a fake browser. `answer` says what the room replies to a frame. */
async function page(search, answer = () => ({ ok: true })) {
  let now = 0;
  const frames = [], beacons = [], posted = [], raf = [], listeners = {};
  const canvas = () => ({
    width: 0, height: 0, classList: { add() {} },
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 1920, height: 1080 }),
    getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData() {},
      setTransform() {}, fillRect() {}, createRadialGradient: () => ({ addColorStop() {} }), beginPath() {}, arc() {}, fill() {} }),
  });
  const els = { field: canvas(), wall: canvas(), label: { classList: { add() {}, remove() {} }, textContent: '' } };
  // The page's globals, passed in as arguments. Run this way, not in a vm
  // context, the drawing is fast enough to simulate half a minute.
  const fakes = {
    window: { LIGHTSYNC: { api: 'http://127.0.0.1:18142/api', token: '' } },
    location: { search },
    document: { getElementById: id => els[id], body: { classList: { add() {} } } },
    performance: { now: () => now },
    requestAnimationFrame: cb => raf.push(cb),
    addEventListener: (type, fn) => { listeners[type] = fn; },
    navigator: { sendBeacon: url => beacons.push(url) },
    parent: { postMessage: m => posted.push(m) },
    innerWidth: 1920, innerHeight: 1080, devicePixelRatio: 1,
    fetch: async (url, opts = {}) => {
      if (url.endsWith('/strip/layout')) return { ok: true, json: async () => LAYOUT };
      const body = JSON.parse(opts.body);
      frames.push(body);
      const got = answer(body);
      return { ok: got.ok !== false, status: 200, json: async () => got };
    },
  };
  new Function(...Object.keys(fakes), SOURCE)(...Object.values(fakes));
  await new Promise(r => setTimeout(r, 20));          // the layout arrives
  const run = async seconds => {
    const end = now + seconds * 1000;
    while (now < end) {
      now += 34;                                      // one frame sent per step
      const due = raf.splice(0);
      for (const cb of due) cb(now);
      await new Promise(r => setImmediate(r));        // let each send finish
    }
  };
  return { frames, beacons, posted, run, hide: () => listeners.pagehide?.() };
}

const hexes = hex => hex.match(/.{6}/g).map(h => [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16)));

test('the screensaver is the orb, marks its frames, and tells the home screen it started', async () => {
  const p = await page('?saver&lit=' + encodeURIComponent(STRIP));
  await p.run(1);
  assert.ok(p.frames.length >= 20, 'about 30 frames a second');
  assert.ok(p.frames.every(f => f.saver === true));
  assert.deepEqual(Object.keys(p.frames[0].strips), [STRIP]);
  assert.deepEqual(p.posted, [{ lightsync: 'ready' }]);
});

test('the orb is a light: the nearest segment is bright and the far side is faint', async () => {
  const p = await page('?saver&lit=' + encodeURIComponent(STRIP));
  await p.run(3);
  for (const f of p.frames.slice(-5)) {
    const level = hexes(f.strips[STRIP]).map(c => Math.max(...c));
    assert.equal(level.length, 12);
    assert.ok(Math.max(...level) > 4 * Math.min(...level), level.join(' '));
    assert.ok(Math.max(...level) > 60, 'the near side is lit');
  }
});

test('a strip that is off is left alone, so the screensaver never turns a light on', async () => {
  const p = await page('?saver&lit=');
  await p.run(1);
  assert.equal(p.frames.length, 0);
  const q = await page('?saver&lit=' + encodeURIComponent('Living room lamp'));
  await q.run(1);
  assert.equal(q.frames.length, 0, 'only strips on the list, and the lamp is not a strip');
});

test('told no, the screensaver waits 30 seconds before it asks again', async () => {
  const p = await page('?saver', () => ({ ok: false, why: 'the TV is off or on another input' }));
  await p.run(5);
  assert.equal(p.frames.length, 1);
  await p.run(26);
  assert.equal(p.frames.length, 2);
});

test('the screensaver sends no stop; a person\'s light sync does', async () => {
  const saver = await page('?saver');
  await saver.run(0.5);
  saver.hide();
  assert.deepEqual(saver.beacons, [], 'its stop could land on a light sync a person just opened');
  const person = await page('?mode=pulse');
  await person.run(0.5);
  assert.ok(person.frames.every(f => !('saver' in f)));
  person.hide();
  assert.equal(person.beacons.length, 1);
});
