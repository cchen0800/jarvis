// tvos/bridge.js, the bedroom TV's page, run with a pretend TV app behind it.
// The page is told the room's state, and this reads what it tells the app.
//
// The fault (the bedroom TV, 2026-10-04): a move sent the app the address the
// panel opened on. By then the person had clicked to another page, so the app
// loaded the first address over it. Full screen on an HBO Max title page went
// back to HBO Max's Home.
//
//   node --test tests/the_tv_page_moves_a_panel.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const BRIDGE = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'tvos', 'bridge.js'), 'utf8');
const HBO = 'https://play.hbomax.com/';
const FILL = {x: 0, y: 0, w: 1, h: 1};          // how the remote opens an app: the whole screen

// A TV page with the app's message channel, and nothing else that is real.
function tv() {
  const sent = [];
  const nothing = () => Promise.resolve({ok: false, text: async () => '', json: async () => ({})});
  const window = {webkit: {messageHandlers: {burse: {postMessage: m => sent.push(m)}}}};
  vm.runInNewContext(BRIDGE, {
    window, document: {body: {dataset: {}}, currentScript: null},
    location: {origin: 'http://127.0.0.1:18130'}, localStorage: {getItem: () => null, setItem() {}},
    addEventListener() {}, fetch: nothing, setTimeout: () => 0, URL,
  });
  let version = 0;
  return {
    // What the room says is on the TV, and what the page then told the app
    // about the panel.
    state(kind, at, payload = {}) {
      const from = sent.length;
      window.burseState({version: ++version, kind, at, payload});
      return sent.slice(from).filter(m => /^(panel|ultra)/.test(m.action));
    },
  };
}

test('A move after the person clicked to another page gives the app no address', () => {
  const t = tv();
  const opened = t.state('panel', 100, {...FILL, src: HBO});
  assert.equal(opened.length, 1);
  assert.equal(opened[0].action, 'panel');
  assert.equal(opened[0].src, HBO);
  // The person clicks through to a title. The room's state does not change:
  // it still names the address the app opened on.
  const moved = t.state('panel', 100, {size: 'full', at: 'center', src: HBO});
  assert.equal(moved.length, 1);
  assert.equal(moved[0].action, 'panelMove', 'an address here loads HBO Max\'s Home over the title page');
  assert.equal('src' in moved[0], false);
  assert.equal(moved[0].size, 'full');
  assert.equal(moved[0].at, 'center');
  // And back to the whole screen, by its numbers.
  const filled = t.state('panel', 100, {...FILL, src: HBO});
  assert.equal(filled[0].action, 'panelMove');
  assert.deepEqual([filled[0].x, filled[0].y, filled[0].w, filled[0].h], [0, 0, 1, 1]);
});

test('The same state twice tells the app nothing', () => {
  const t = tv();
  t.state('panel', 100, {...FILL, src: HBO});
  assert.deepEqual(t.state('panel', 100, {...FILL, src: HBO}), []);
});

test('Asking for the same address again still loads it', () => {
  // The other half of the rule: the person is three clicks into a site, and
  // "open HBO Max" must take them back to its first page.
  const t = tv();
  t.state('panel', 100, {...FILL, src: HBO});
  const again = t.state('panel', 200, {...FILL, src: HBO});
  assert.equal(again[0].action, 'panel');
  assert.equal(again[0].src, HBO);
  // In a new place too.
  const elsewhere = t.state('panel', 300, {size: 'half', at: 'left', src: HBO});
  assert.equal(elsewhere[0].action, 'panel');
  assert.equal(elsewhere[0].src, HBO);
});

test('Another address is a load, not a move', () => {
  const t = tv();
  t.state('panel', 100, {...FILL, src: HBO});
  const other = t.state('panel', 100, {...FILL, src: 'https://www.netflix.com/'});
  assert.equal(other[0].action, 'panel');
  assert.equal(other[0].src, 'https://www.netflix.com/');
});

test('A panel that was closed opens again with its address', () => {
  const t = tv();
  t.state('panel', 100, {...FILL, src: HBO});
  assert.deepEqual(t.state('idle', 150).map(m => m.action), ['panelHide']);
  const back = t.state('panel', 100, {size: 'full', at: 'center', src: HBO});
  assert.equal(back[0].action, 'panel');
  assert.equal(back[0].src, HBO);
});

test('Ultra scroll is not moved as if it were the panel', () => {
  const t = tv();
  const grid = {...FILL, src: 'https://www.tiktok.com/', ultra: {service: 'tiktok', count: 4}};
  assert.equal(t.state('panel', 100, grid)[0].action, 'ultra');
  // A new place for the grid goes to the grid, which keeps the feeds it has.
  const moved = t.state('panel', 100, {...grid, size: 'full', at: 'center'});
  assert.deepEqual(moved.map(m => m.action), ['ultra']);
  // The grid closes and one panel opens on the same address, asked for at
  // the same time: the panel was never up, so it needs the address.
  const one = t.state('panel', 100, {...FILL, src: 'https://www.tiktok.com/'});
  assert.deepEqual(one.map(m => m.action), ['ultraHide', 'panel']);
  assert.equal(one[1].src, 'https://www.tiktok.com/');
});
