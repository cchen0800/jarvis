// Smiski Island on the living room TV (design/village/game/HOW.md, "Which
// TV"). Chris, 2026-10-07: "Deploy again for both." The P3 serves the same
// page as the Mini, takes the same presses, and keeps the same door: the
// newest look, steer and fly, at most ten messages a second.
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { existsSync } from 'node:fs';
import { createApp, validateAction, validateIsland, gameAt, GAMES, ISLAND, IslandDoor } from '../server.mjs';

function pretendTv() {
  const seen = [], sent = [], tv = { url: 'http://tv/home', title: 'Home' };
  const browser = {
    home: 'http://tv/home',
    status: async () => ({ connected: true, title: tv.title, url: tv.url }),
    navigate: async url => { seen.push({ url }); tv.url = url; return { url }; },
    homePage: async () => { seen.push({ home: true }); tv.url = 'http://tv/home'; return { message: 'Home' }; },
    input: async action => { seen.push(action); },
    island: async msg => { sent.push(msg); return true; },
  };
  return { seen, sent, tv, browser };
}
async function serve(t, browser) {
  const app = createApp({ browser });
  app.server.listen(0, '127.0.0.1');
  await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const port = app.server.address().port, base = 'http://127.0.0.1:' + port, token = app.pairing.issue();
  const cookie = 'jarvis_remote=' + token;
  const post = (path, body) => fetch(base + path, { method: 'POST', headers: { Origin: base, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1', Cookie: cookie }, body: JSON.stringify(body) });
  return { port, base, post, get: path => fetch(base + path, { headers: { Cookie: cookie } }) };
}
const settle = ms => new Promise(done => setTimeout(done, ms));

test('the island opens like a game, and is no sixth game', () => {
  assert.deepEqual(validateAction({ type: 'game', id: 'island' }), { type: 'game', id: 'island' });
  assert.equal(gameAt('http://127.0.0.1:18140/games/island', 18140), 'island');
  assert.equal(Object.keys(GAMES).length, 5);
  assert.ok(!Object.hasOwn(GAMES, 'island'));
  assert.deepEqual(ISLAND, { island: 'Island' });
});

test('its presses keep the bedroom rules', () => {
  assert.deepEqual(validateAction({ type: 'island', look: { turn: 30, tilt: 10, zoom: 1.5, drag: 4, x: 9 } }),
    { type: 'island', look: { turn: 30, tilt: 10, zoom: 1.5, drag: 4 } });
  assert.deepEqual(validateAction({ type: 'island', fly: 'qs' }), { type: 'island', fly: 'qs' });
  assert.deepEqual(validateAction({ type: 'island', steer: { x: 0.5, y: -1, z: 3 } }), { type: 'island', steer: { x: 0.5, y: -1 } });
  assert.deepEqual(validateAction({ type: 'island', let_go: true }), { type: 'island', let_go: true });
  assert.deepEqual(validateAction({ type: 'island', press: true }), { type: 'island', press: true });
  assert.deepEqual(validateIsland({ state: { day: 3 } }), { type: 'island', state: { day: 3 } });
  for (const bad of [{}, { look: {}, fly: 'qs' }, { look: { turn: 400 } }, { look: { tilt: true } }, { look: {} },
    { look: { turn: 1, drag: 0 } }, { look: { turn: 1, drag: 1.5 } }, { fly: 'Square!' }, { fly: 'x'.repeat(25) },
    { steer: { x: 2, y: 0 } }, { steer: { x: 0 } }, { let_go: 1 }, { press: 1 }, { press: 'pat' }, { press: true, steer: { x: 0, y: 0 } }, { state: [] }, { state: { big: 'x'.repeat(40000) } }])
    assert.throws(() => validateAction({ type: 'island', ...bad }), undefined, JSON.stringify(bad).slice(0, 60));
});

test('the door sends 20 a second at most when nothing sets its gap', () => {
  assert.equal(new IslandDoor(() => {}).gap, 50);
});

test('the door keeps the newest of each press and sends ten a second at most', () => {
  let clock = 0;
  const sent = [], timers = [];
  const door = new IslandDoor(msg => sent.push(msg), { gap: 100, now: () => clock, later: (fn, ms) => timers.push({ fn, at: clock + ms }) });
  const run = () => { while (timers.length && timers[0].at <= clock) timers.shift().fn(); };
  return (async () => {
    door.put({ look: { turn: 1 } });
    await settle(0);
    assert.equal(sent.length, 1);
    for (let i = 2; i <= 20; i++) { clock += 10; door.put({ look: { turn: i } }); run(); }
    door.put({ let_go: true });
    clock += 200; run();
    await settle(0);
    // 200 ms of presses: the first, one more after 100 ms, and the last one.
    assert.ok(sent.length <= 4, String(sent.length));
    const last = sent.at(-1).island;
    assert.equal(last.look.turn, 20);
    assert.ok(last.let_go.n > last.look.n);
    door.put({ press: true });
    clock += 200; run();
    await settle(0);
    assert.deepEqual(sent.at(-1).island.press, { n: last.let_go.n + 1, who: 'owner' });
    door.put({ state: { day: 2 } });
    clock += 200; run();
    await settle(0);
    assert.equal(sent.at(-1).island.day, 2);
    door.opened();
    clock += 200; run();
    await settle(0);
    assert.deepEqual(sent.at(-1), { island: { day: 2 } });
  })();
});

test('on the TV: the page, the status, the presses and Home', async t => {
  const { sent, browser } = pretendTv(), { base, post, get } = await serve(t, browser);
  const page = await fetch(base + '/games/island');
  assert.equal(page.status, 200);
  const rules = page.headers.get('content-security-policy');
  assert.match(rules, /script-src 'self' https:\/\/cdnjs\.cloudflare\.com;/);
  assert.match(rules, /connect-src 'none'/);
  assert.match(await page.text(), /src="\/games\/island\.js"/);
  assert.match((await fetch(base + '/games/golf')).headers.get('content-security-policy'), /script-src 'self';/);
  for (const file of ['island.js', 'island.css']) assert.equal((await fetch(base + '/games/' + file)).status, 200, file);

  assert.ok((await (await get('/api/status')).json()).features.includes('island'));
  // A drag before the island is up goes nowhere.
  let got = await post('/api/actions', { actions: [{ type: 'island', look: { turn: 5 } }] });
  assert.equal(got.status, 409);
  assert.match((await got.json()).error, /Open the island first/);

  const out = await (await post('/api/actions', { actions: [{ type: 'game', id: 'island' }] })).json();
  assert.equal(out.message, 'Island');
  assert.equal((await (await get('/api/status')).json()).game, 'island');
  got = await post('/api/actions', { actions: [{ type: 'island', look: { turn: 5, tilt: 2, drag: 1 } }] });
  assert.equal(got.status, 200);
  await post('/api/actions', { actions: [{ type: 'island', fly: 'qs' }] });
  await post('/api/actions', { actions: [{ type: 'island', state: { day: 4 } }] });
  await settle(250);
  const last = sent.at(-1).island;
  assert.deepEqual([last.look.turn, last.look.drag, last.fly.to, last.day], [5, 1, 'qs', 4]);
  assert.ok(last.fly.n > last.look.n);

  await post('/api/actions', { actions: [{ type: 'home' }] });
  assert.equal((await (await get('/api/status')).json()).game, null);
});

test('a TV with no island door says so, and has no Island button', async t => {
  const { browser } = pretendTv();
  delete browser.island;
  const { post, get } = await serve(t, browser);
  assert.ok(!(await (await get('/api/status')).json()).features.includes('island'));
  const got = await post('/api/actions', { actions: [{ type: 'island', let_go: true }] });
  assert.ok(!got.ok);
  assert.match((await got.json()).error, /no island/);
});

// A real Chrome as the TV, through the phone's own requests: the island
// opens, takes a drag, a fly and the Mini's saved island, and Home ends it.
const binary = process.env.JARVIS_TEST_BROWSER || (process.platform === 'win32' ? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe' : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
test('real browser: the island opens and its page takes each press', { skip: !existsSync(binary), timeout: 120000 }, async t => {
  const { stage } = await import('../../tools/games_shots.mjs');
  const tv = await stage();
  t.after(() => tv.close());
  const out = await tv.act({ type: 'game', id: 'island' });
  assert.equal(out.message, 'Island');
  await tv.until('Boolean(window.island && window.island.take)', 30000);
  assert.equal((await tv.get('/api/status')).game, 'island');
  await tv.read("(window.__got = [], addEventListener('message', e => __got.push(e.data)), true)");
  await tv.act({ type: 'island', look: { turn: 40, tilt: 10, drag: 7 } });
  await tv.act({ type: 'island', fly: 'qs' });
  await tv.act({ type: 'island', state: { day: 3 } });
  await tv.until('__got.length > 0 && __got.at(-1).island && __got.at(-1).island.day === 3', 5000);
  const last = await tv.read('__got.at(-1).island');
  assert.deepEqual([last.look.turn, last.look.drag, last.fly.to, last.day], [40, 7, 'qs', 3]);
  // At most one message each 100 ms, so three presses at once are one or two.
  assert.ok(await tv.read('__got.length') <= 3);
  assert.deepEqual(tv.errors.filter(e => !/favicon/.test(e)), []);
  await tv.act({ type: 'home' });
  assert.equal((await tv.get('/api/status')).game, null);
});
