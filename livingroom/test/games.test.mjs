// The five games on the living room TV (public/games, design/GAMES.md).
//
// Three kinds of check, cheapest first:
//   1. the door: which addresses and which presses the server takes
//   2. every game against the one contract the runner depends on, played
//      from start to end by its own practice player, with no browser
//   3. a real Chrome as the TV, driven through the same requests the phone
//      sends: the list of games, a game, Pause, and the way back out
// Each game also has its own file of rule checks (game-<id>.test.mjs).
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import http from 'node:http';
import { createApp, validateAction, gameAt, GAMES } from '../server.mjs';
import { DT, KEYS, SOUND_NAMES, rnd, takeTaps, optionsOf } from '../public/games/kit.js';

const HERE = dirname(fileURLToPath(import.meta.url)), REPO = join(HERE, '..', '..');
const IDS = Object.keys(GAMES);
const load = id => import(`../public/games/${id}.js`).then(m => m.default);

// ------------------------------------------------------------- the door
test('a game is named from a closed list, never by an address', () => {
  assert.deepEqual(validateAction({ type: 'game', id: 'tennis' }), { type: 'game', id: 'tennis' });
  assert.deepEqual(validateAction({ type: 'game' }), { type: 'game' });
  assert.deepEqual(validateAction({ type: 'game', id: 'golf', url: 'https://evil.example' }), { type: 'game', id: 'golf' });
  for (const id of ['chess', '', '../server', 'constructor', 'toString', 7, null, 'https://evil.example'])
    assert.throws(() => validateAction({ type: 'game', id }), /Unknown game/);
});

test('an address is a game only on this machine, on this port, in the list', () => {
  assert.equal(gameAt('http://127.0.0.1:18140/games/tennis', 18140), 'tennis');
  assert.equal(gameAt('http://127.0.0.1:18140/games/skate?seed=4', 18140), 'skate');
  assert.equal(gameAt('http://127.0.0.1:18140/games/', 18140), 'menu');
  assert.equal(gameAt('http://127.0.0.1:18140/games', 18140), 'menu');
  for (const url of ['http://127.0.0.1:18140/games/chess', 'http://127.0.0.1:18140/tv', 'http://127.0.0.1:9/games/tennis',
    'https://127.0.0.1:18140/games/tennis', 'http://evil.example/games/tennis', 'http://127.0.0.1:18140/games/tennis/x', 'http://127.0.0.1:18140/games/constructor', 'nonsense', null])
    assert.equal(gameAt(url, 18140), null, String(url));
});

test('the five names are the same list in every place that keeps one', () => {
  const boot = readFileSync(join(HERE, '..', 'public', 'games', 'boot.js'), 'utf8');
  assert.deepEqual(JSON.parse(/GAMES = (\[[^\]]+\])/.exec(boot)[1].replaceAll("'", '"')), IDS);
  const remote = readFileSync(join(REPO, 'web', 'remote.html'), 'utf8');
  assert.deepEqual([...remote.matchAll(/data-game="([a-z]+)">([A-Za-z]+)</g)].map(m => [m[1], m[2]]), Object.entries(GAMES));
  // The bedroom's remote, which the record of presses reads too.
  const bedroom = readFileSync(join(REPO, 'homectl', 'tvos.py'), 'utf8');
  assert.deepEqual(JSON.parse(/^GAMES = (\{[^}]+\})/m.exec(bedroom)[1]), GAMES);
  for (const id of IDS) assert.ok(existsSync(join(HERE, '..', 'public', 'games', id + '.js')), id + '.js is missing');
});

function pretendTv() {
  const seen = [], tv = { url: 'http://tv/home', title: 'Home' };
  const browser = {
    home: 'http://tv/home',
    status: async () => ({ connected: true, title: tv.title, url: tv.url }),
    navigate: async url => { seen.push({ url }); tv.url = url; return { url }; },
    homePage: async () => { seen.push({ home: true }); tv.url = 'http://tv/home'; return { message: 'Home' }; },
    input: async action => { seen.push(action); },
  };
  return { seen, tv, browser };
}
async function serve(t, browser) {
  const app = createApp({ browser });
  app.server.listen(0, '127.0.0.1');
  await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const port = app.server.address().port, base = 'http://127.0.0.1:' + port, token = app.pairing.issue();
  const cookie = 'jarvis_remote=' + token;
  const post = (path, body, headers = {}) => fetch(base + path, { method: 'POST', headers: { Origin: base, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1', Cookie: cookie, ...headers }, body: JSON.stringify(body) });
  return { app, port, base, post, get: path => fetch(base + path, { headers: { Cookie: cookie } }) };
}

test('the pages: the list, each game, their scripts, and nothing else', async t => {
  const { base } = await serve(t, pretendTv().browser);
  for (const path of ['/games', '/games/', ...IDS.map(id => '/games/' + id)]) {
    const got = await fetch(base + path);
    assert.equal(got.status, 200, path);
    assert.match(got.headers.get('content-type'), /text\/html/);
    const rules = got.headers.get('content-security-policy');
    // A game loads from this machine only and talks to nothing.
    assert.match(rules, /default-src 'self'/);
    assert.match(rules, /script-src 'self'(;|$)/);
    assert.match(rules, /connect-src 'none'/);
    assert.match(await got.text(), /<canvas id="stage"/);
  }
  for (const file of ['kit.js', 'boot.js', 'hub.js', 'games.css', ...IDS.map(id => id + '.js')]) {
    const got = await fetch(base + '/games/' + file);
    assert.equal(got.status, 200, file);
    assert.match(got.headers.get('content-type'), file.endsWith('.css') ? /text\/css/ : /text\/javascript/);
  }
  for (const path of ['/games/chess', '/games/nothing.js', '/games/game.html', '/games/..%2fserver.mjs', '/games/%2e%2e/server.mjs', '/games/tennis/extra', '/games/kit.js.map'])
    assert.equal((await fetch(base + path)).status, 404, path);
});

test('a game opens like an app, shows in the status, and Back stays inside it', async t => {
  const { seen, tv, browser } = pretendTv(), { port, post, get } = await serve(t, browser);
  const home = await (await get('/api/status')).json();
  assert.ok(home.features.includes('games'));
  assert.equal(home.game, null);

  let out = await (await post('/api/actions', { actions: [{ type: 'game', id: 'golf' }] })).json();
  assert.equal(out.message, 'Golf');
  assert.deepEqual(seen.at(-1), { url: `http://127.0.0.1:${port}/games/golf` });
  let now = await (await get('/api/status')).json();
  assert.equal(now.game, 'golf');
  assert.equal(now.app, null);

  // The arrows and OK go to the page as they are.
  await post('/api/actions', { actions: [{ type: 'key', key: 'left' }, { type: 'key', key: 'enter' }] });
  assert.deepEqual(seen.slice(-2), [{ type: 'key', key: 'left' }, { type: 'key', key: 'enter' }]);
  // Back is the game's own Back, never the browser's: that would leave for
  // whatever page the tab showed before the game.
  await post('/api/actions', { actions: [{ type: 'key', key: 'back' }] });
  assert.deepEqual(seen.at(-1), { type: 'key', key: 'escape' });

  out = await (await post('/api/actions', { actions: [{ type: 'game' }] })).json();
  assert.equal(out.message, 'Games');
  assert.equal((await (await get('/api/status')).json()).game, 'menu');

  // Outside a game, Back is the browser's Back again.
  tv.url = 'https://www.netflix.com/browse';
  await post('/api/actions', { actions: [{ type: 'key', key: 'back' }] });
  assert.deepEqual(seen.at(-1), { type: 'key', key: 'back' });
  assert.equal((await (await get('/api/status')).json()).game, null);

  await post('/api/actions', { actions: [{ type: 'home' }] });
  assert.deepEqual(seen.at(-1), { home: true });
  assert.equal((await post('/api/actions', { actions: [{ type: 'game', id: 'chess' }] })).status, 400);
  // No press reaches a game without a paired phone or the Mini's key.
  const bare = await fetch(`http://127.0.0.1:${port}/api/actions`, { method: 'POST', headers: { Origin: `http://127.0.0.1:${port}`, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1' }, body: JSON.stringify({ actions: [{ type: 'game', id: 'golf' }] }) });
  assert.equal(bare.status, 401);
});

// ------------------------------------------------------------- the kit
test('two taps of one key in one frame are two steps', () => {
  const queue = ['left', 'left', 'ok', 'left'];
  assert.deepEqual(takeTaps(queue), { left: true, ok: true });
  assert.deepEqual(takeTaps(queue), { left: true });
  assert.deepEqual(takeTaps(queue), { left: true });
  assert.deepEqual(takeTaps(queue), {});
});

test('the dice give the same numbers for the same seed', () => {
  const a = { seed: 42 }, b = { seed: 42 }, c = { seed: 43 };
  const run = s => Array.from({ length: 50 }, () => rnd(s));
  const first = run(a);
  assert.deepEqual(first, run(b));
  assert.notDeepEqual(first, run(c));
  assert.ok(first.every(n => n >= 0 && n < 1));
});

// ------------------------------------------------------------- every game
// A canvas that takes any drawing call and draws nothing, so a game's whole
// picture code runs here and a mistake in it throws.
function blankCanvas() {
  const ink = () => new Proxy({}, { get: (_, key) => (key === 'addColorStop' ? () => {} : undefined) });
  const canvas = { width: 1920, height: 1080, ownerDocument: { createElement: () => blankCanvas() } };
  const g = new Proxy({ canvas }, {
    get(target, key) {
      if (key in target) return target[key];
      if (key === 'measureText') return text => ({ width: String(text).length * 16, actualBoundingBoxAscent: 20, actualBoundingBoxDescent: 6 });
      if (/^create(Linear|Radial|Conic)Gradient$|^createPattern$/.test(key)) return ink;
      if (key === 'getImageData') return (x, y, w, h) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4) });
      if (key === 'getTransform') return () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 });
      if (key === 'isPointInPath' || key === 'isPointInStroke') return () => false;
      return typeof key === 'string' && /^[a-z]/.test(key) && !['fillStyle', 'strokeStyle', 'font', 'globalAlpha', 'lineWidth', 'lineCap', 'lineJoin', 'textAlign', 'textBaseline', 'globalCompositeOperation', 'filter', 'lineDashOffset', 'miterLimit', 'imageSmoothingEnabled', 'imageSmoothingQuality', 'shadowBlur', 'shadowColor', 'shadowOffsetX', 'shadowOffsetY', 'direction', 'letterSpacing'].includes(key) ? () => {} : undefined;
    },
    set(target, key, value) { target[key] = value; return true; },
  });
  canvas.getContext = () => g;
  return canvas;
}
// A game may reach for the page's own canvas maker or path maker.
globalThis.document ??= { createElement: () => blankCanvas() };
globalThis.Path2D ??= class { constructor() { return new Proxy(this, { get: (_, key) => (typeof key === 'string' ? () => {} : undefined) }); } };
class Sparks { constructor() { this.list = []; } add() {} burst() {} step() {} draw() {} }

// Every number in the state, however deep. One that is not a real number
// would spread through the rules and blank the picture.
function badNumber(value, path = 'state', seen = new Set()) {
  if (typeof value === 'number') return Number.isFinite(value) ? null : path;
  if (!value || typeof value !== 'object' || seen.has(value)) return null;
  seen.add(value);
  for (const [key, inner] of Array.isArray(value) ? value.entries() : Object.entries(value)) {
    const found = badNumber(inner, `${path}.${key}`, seen);
    if (found) return found;
  }
  return null;
}
// Plays one game to its end with the given player, drawing as it goes.
function play(game, opts, player, { minutes = 45, draw = true } = {}) {
  const s = game.create(opts), g = draw ? blankCanvas().getContext() : null;
  const view = { t: 0, dt: DT * 6, fx: new Sparks(), events: [], demo: Boolean(opts.demo), shake() {} };
  const sounds = new Set();
  let n = 0;
  for (; !s.over && n < minutes * 3600; n++) {
    const input = {};
    for (const key of player(s, n) || []) input[key] = true;
    game.step(s, DT, input);
    if (n % 6 === 0) {
      for (const e of s.events) if (e.sfx) sounds.add(e.sfx);
      if (n % 360 === 0) { const bad = badNumber(s); assert.equal(bad, null, `${game.id}: ${bad} is not a number at ${(n / 60).toFixed(1)}s`); }
      view.t = n / 60;
      view.events = s.events;
      s.events = [];
      if (g) game.draw(g, s, view);
    }
  }
  assert.equal(badNumber(s), null);
  return { s, seconds: n / 60, sounds };
}

for (const id of IDS) {
  test(`${id}: has every part the runner needs`, async () => {
    const game = await load(id);
    assert.equal(game.id, id);
    assert.equal(game.name, GAMES[id]);
    assert.ok(game.tagline && game.tagline.length <= 40 && !game.tagline.includes('\u2014'), 'a short line under the name');
    for (const part of ['create', 'step', 'draw', 'bot', 'peek']) assert.equal(typeof game[part], 'function', part);
    assert.ok(Array.isArray(game.options) && game.options.length >= 1 && game.options.length <= 3, 'one to three options fit the title screen');
    for (const o of game.options) {
      assert.match(o.key, /^[a-z]+$/);
      assert.ok(o.label && o.values.length >= 2 && o.values.every(v => typeof v === 'string' && v.length <= 14), o.key);
      assert.ok((o.start ?? 0) >= 0 && (o.start ?? 0) < o.values.length);
    }
    const s = game.create({ ...optionsOf(game), seed: 1 });
    assert.equal(typeof s.seed, 'number');
    assert.equal(s.t, 0);
    assert.deepEqual(s.events, []);
    assert.equal(s.over, null);
    assert.equal(typeof game.peek(s), 'object');
    JSON.stringify(game.peek(s));
  });

  test(`${id}: its practice player finishes a game, and the picture never throws`, async () => {
    const game = await load(id);
    for (const seed of [3, 1234]) {
      const { s, seconds, sounds } = play(game, { ...optionsOf(game), seed }, state => game.bot(state));
      assert.ok(s.over, `${id} did not end in 45 minutes (seed ${seed})`);
      assert.equal(typeof s.over.title, 'string');
      assert.equal(typeof s.over.win, 'boolean');
      assert.ok(seconds > 20, `${id} ended after ${seconds.toFixed(0)}s, too soon to be a game`);
      for (const name of sounds) assert.ok(SOUND_NAMES.includes(name), `${id} asks for a sound the kit does not have: ${name}`);
      // After the end the game still steps and draws (the result screen sits over it).
      const g = blankCanvas().getContext();
      for (let i = 0; i < 300; i++) game.step(s, DT, {});
      game.draw(g, s, { t: 0, dt: DT, fx: new Sparks(), events: [], demo: false, shake() {} });
    }
  });

  test(`${id}: the same seed and the same presses give the same game`, async () => {
    const game = await load(id);
    const run = () => {
      const dice = { seed: 99 };
      const { s } = play(game, { ...optionsOf(game), seed: 7 }, () => (rnd(dice) < 0.05 ? [KEYS[Math.floor(rnd(dice) * KEYS.length)]] : []), { minutes: 2, draw: false });
      return JSON.stringify(game.peek(s));
    };
    assert.equal(run(), run());
  });

  test(`${id}: every option, wild presses and no presses at all, and nothing breaks`, async () => {
    const game = await load(id);
    // Each value of each option, a minute of play with the practice player.
    for (const o of game.options) for (let v = 0; v < o.values.length; v++)
      play(game, { ...optionsOf(game), [o.key]: v, seed: 5 + v }, state => game.bot(state), { minutes: 1 });
    // Ten minutes of a child with the remote: any key, any time, new game after each end.
    const dice = { seed: 2026 };
    for (let left = 10 * 60, seed = 1; left > 0; seed++) {
      const { seconds } = play(game, { ...optionsOf(game), seed }, () => (rnd(dice) < 0.12 ? [KEYS[Math.floor(rnd(dice) * KEYS.length)], ...(rnd(dice) < 0.2 ? [KEYS[Math.floor(rnd(dice) * KEYS.length)]] : [])] : []), { minutes: left / 60 });
      left -= Math.max(1, seconds);
    }
    // Five minutes with the remote on the couch, untouched.
    play(game, { ...optionsOf(game), seed: 8 }, () => [], { minutes: 5 });
    // And the copy that plays behind the title screen.
    play(game, { ...optionsOf(game), seed: 9, demo: true }, state => game.bot(state), { minutes: 1 });
  });
}

// ------------------------------------------------------------- a real TV page
const binary = process.env.JARVIS_TEST_BROWSER || (process.platform === 'win32' ? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe' : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');

test('real browser: the list, each game, Pause and the way out, through the phone\'s own requests', { skip: !existsSync(binary), timeout: 150000 }, async t => {
  const { stage } = await import('../../tools/games_shots.mjs');
  const tv = await stage();
  t.after(() => tv.close());
  // Something else is on first, so the game opens in a tab that has a page
  // behind it. That is the case where the browser's Back would leave the game.
  const other = http.createServer((req, res) => { res.setHeader('Content-Type', 'text/html'); res.end('<!doctype html><title>A film</title><body>film'); });
  other.listen(0, '127.0.0.1');
  await once(other, 'listening');
  t.after(() => { other.closeAllConnections(); other.close(); });
  await tv.browser.navigate('http://127.0.0.1:' + other.address().port + '/');

  let out = await tv.act({ type: 'game' });
  assert.equal(out.message, 'Games');
  await tv.until('window.jarvisHub && jarvisHub.ready');
  assert.deepEqual(await tv.read('jarvisHub.games'), IDS);
  assert.equal((await tv.get('/api/status')).game, 'menu');
  assert.equal(await tv.read('jarvisHub.at'), IDS[0]);
  await tv.act({ type: 'key', key: 'right' }, { type: 'key', key: 'right' });
  assert.equal(await tv.read('jarvisHub.at'), IDS[2]);
  await tv.act({ type: 'key', key: 'left' });
  assert.equal(await tv.read('jarvisHub.at'), IDS[1]);
  // OK on the list opens that game.
  await tv.act({ type: 'key', key: 'enter' });
  await tv.until(`window.jarvisGame && jarvisGame.id === '${IDS[1]}' && jarvisGame.scene === 'title'`);
  assert.equal((await tv.get('/api/status')).game, IDS[1]);

  for (const id of IDS) {
    out = await tv.act({ type: 'game', id });
    assert.equal(out.message, GAMES[id]);
    await tv.until(`window.jarvisGame && jarvisGame.id === '${id}' && jarvisGame.scene === 'title'`);
    const status = await tv.get('/api/status');
    assert.equal(status.game, id);
    assert.equal(status.title, GAMES[id]);
    // The title screen: Down reaches Play past the options, and OK starts.
    await tv.act({ type: 'key', key: 'enter' });
    await tv.until('jarvisGame.scene === "play"');
    assert.equal(await tv.read('jarvisGame.state().over'), null);
    // The practice player takes it forward; the page must not throw on the way.
    assert.match(await tv.read('jarvisGame.advance(12, true)'), /^(play|over)$/);
    // Something is on the board: the picture is not one flat colour.
    const tones = await tv.read(`(() => { const c = document.getElementById('stage'), g = c.getContext('2d'), seen = new Set();
      for (let y = 60; y < 1080; y += 120) for (let x = 60; x < 1920; x += 120) seen.add(g.getImageData(x, y, 1, 1).data.slice(0, 3).join());
      return seen.size; })()`);
    assert.ok(tones > 12, `${id} drew only ${tones} colours`);
    assert.equal(await tv.read('document.getElementById("stage").width + "x" + document.getElementById("stage").height'), '1920x1080');
    if (await tv.read('jarvisGame.scene') === 'play') {
      // Back from the phone is Pause, and the game is still the page.
      await tv.act({ type: 'key', key: 'back' });
      await tv.until('jarvisGame.scene === "paused"');
      assert.equal((await tv.get('/api/status')).game, id);
      await tv.act({ type: 'key', key: 'back' });
      await tv.until('jarvisGame.scene === "play"');
      // Pause, then the third row: out to the list, on this game.
      await tv.act({ type: 'key', key: 'back' }, { type: 'key', key: 'up' }, { type: 'key', key: 'enter' });
      await tv.until('window.jarvisHub && jarvisHub.ready');
      assert.equal(await tv.read('jarvisHub.at'), id);
    }
    assert.deepEqual(tv.errors, [], id + ' wrote errors to the page');
  }

  // Back on a title screen goes to the list as well.
  await tv.act({ type: 'game', id: 'tennis' });
  await tv.until('window.jarvisGame && jarvisGame.scene === "title"');
  await tv.act({ type: 'key', key: 'back' });
  await tv.until('window.jarvisHub && jarvisHub.ready');
  // Home closes the game's tab.
  out = await tv.act({ type: 'home' });
  assert.equal(out.message, 'Home');
  assert.equal((await tv.get('/api/status')).game, null);
  assert.deepEqual(tv.errors, []);
});
