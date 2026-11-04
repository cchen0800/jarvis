// A theme that stopped drawing on the living room TV (tvos/standby.js, the
// watchdog). The TV page tells this PC's server, which writes one line in
// its log, in the watchdog's own words only. The bedroom keeps the same
// row on the Mini (server.py _theme_fault).
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createApp, validateThemeFault } from '../server.mjs';

const FAULT = { theme: '12-moon-sea', why: 'lost', did: 'reload', faults: 1, under: true,
  beat: { frames: 0, loops: 1, lost: 1, losses: 2, blank: null, pic: 0, error: 'Shader:\u001b failed\n' + 'x'.repeat(400) } };

test('a fault is kept in the watchdog\'s words only', () => {
  const row = validateThemeFault({ ...FAULT, url: 'https://evil.example', extra: 'x' });
  assert.deepEqual(Object.keys(row), ['at', 'room', 'theme', 'why', 'did', 'faults', 'under', 'frames', 'lost', 'losses', 'blank', 'pic', 'error']);
  assert.equal(row.room, 'living');
  assert.deepEqual([row.theme, row.why, row.did, row.frames, row.lost, row.losses, row.blank], ['12-moon-sea', 'lost', 'reload', 0, 1, 2, null]);
  assert.ok(row.error.length <= 200 && !/[\u0000-\u001f]/.test(row.error), 'one short line');
  assert.equal(validateThemeFault({ ...FAULT, beat: { frames: Infinity, lost: '3' } }).frames, null);
  for (const bad of [null, [], 'lost', { ...FAULT, theme: '../server' }, { ...FAULT, theme: 'smiski' }, { ...FAULT, why: 'bored' }, { ...FAULT, did: 'reboot' }])
    assert.throws(() => validateThemeFault(bad), /Invalid theme fault/, JSON.stringify(bad));
});

test('the TV page\'s fault is one line in the log, and a bad one is refused', async t => {
  const browser = { status: async () => ({ connected: true, title: 'Home' }) };
  const app = createApp({ browser });
  app.server.listen(0, '127.0.0.1');
  await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const base = 'http://127.0.0.1:' + app.server.address().port, cookie = 'jarvis_remote=' + app.pairing.issue();
  const post = (body, headers = {}) => fetch(base + '/api/standby/fault', { method: 'POST',
    headers: { Origin: base, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1', Cookie: cookie, ...headers }, body: JSON.stringify(body) });
  const lines = [], log = console.log;
  console.log = (...a) => { lines.push(a.join(' ')); };
  try {
    const good = await post({ fault: FAULT });
    assert.equal(good.status, 200);
    assert.deepEqual(await good.json(), { ok: true });
    assert.equal((await post({ fault: { ...FAULT, why: 'bored' } })).status, 400);
    assert.equal((await post({ fault: FAULT }, { Cookie: '' })).status, 401, 'an unpaired page says nothing');
  } finally { console.log = log; }
  const faults = lines.filter(l => l.startsWith('theme fault: '));
  assert.equal(faults.length, 1);
  const row = JSON.parse(faults[0].slice('theme fault: '.length));
  assert.deepEqual([row.room, row.theme, row.why, row.did], ['living', '12-moon-sea', 'lost', 'reload']);
});
