import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createLightSync, framePacket, LightSyncLauncher, parseColours, razer, roomLayout, startPacket, Sync } from '../lightsync.mjs';
import { fileURLToPath } from 'node:url';

const LAYOUT = fileURLToPath(new URL('../../data/strips.json', import.meta.url));
const STRIP = 'living room TV light';
// Only razer messages carry a packet; turn and brightness carry a value.
const decode = blob => { const m = JSON.parse(blob).msg; return m.cmd === 'razer' ? Buffer.from(m.data.pt, 'base64') : Buffer.from(m.cmd); };

test('the bytes are the ones LedFx and the bedroom send', () => {
  assert.equal(startPacket(true).toString('base64'), 'uwABsQEK');
  assert.equal(startPacket(false).toString('base64'), 'uwABsQAL');
  const p = framePacket([[255, 0, 5], [1, 2, 3]]);
  assert.deepEqual([...p.subarray(0, 12)], [0xBB, 0, 0xFA, 0xB0, 0, 2, 255, 0, 5, 1, 2, 3]);
  assert.equal(p.at(-1), [...p.subarray(0, -1)].reduce((a, b) => a ^ b, 0));
  assert.throws(() => framePacket([]));
  assert.throws(() => parseColours('zz'));
  assert.deepEqual(parseColours('ff000a'), [[255, 0, 10]]);
});

test('the living room page gets only the living room strip, and it trails the screen', () => {
  const got = roomLayout(LAYOUT, '192.168.1.98');
  assert.deepEqual(got.strips.map(s => s.name), [STRIP]);
  assert.equal(got.strips[0].points.length, 15);
  assert.deepEqual(got.strips[0].points[0], [1.02, 0.8333], 'segment 0 sits low on the right');
  assert.ok(got.lead_s < 0);
  assert.equal(roomLayout(LAYOUT, undefined).strips[0].live, false);
});

test('frames start the strip, and silence gives it back', async () => {
  const sent = [];let now = 1000;
  const sync = new Sync({ ip: 'x', send: b => sent.push(JSON.parse(b).msg), idleMs: 50, clock: () => now });
  sync.frame('ff0000'.repeat(12));
  assert.deepEqual(sent.map(m => m.cmd), ['turn', 'razer', 'razer']);
  assert.equal(Buffer.from(sent[1].data.pt, 'base64').toString('base64'), 'uwABsQEK');
  now += 5; sync.frame('00ff00'.repeat(12));
  assert.equal(sent.length, 3, 'a frame closer than 1/45 s is dropped');
  now += 200;
  await new Promise(r => setTimeout(r, 300));
  assert.equal(sync.status().running, false);
  assert.equal(sent.at(-1).data.pt, 'uwABsQAL');
});

test('the server streams to the strip and refuses strangers', async () => {
  const dgram = await import('node:dgram');
  const fake = dgram.createSocket('udp4');
  fake.bind(0, '127.0.0.1'); await once(fake, 'listening');
  const got = [];fake.on('message', m => got.push(decode(m.toString()).toString('hex')));
  const send = blob => fake.send(blob, fake.address().port, '127.0.0.1');
  const { server } = createLightSync({ ip: '127.0.0.1', port: 0, send, layoutFile: LAYOUT });
  server.listen(0, '127.0.0.1'); await once(server, 'listening');
  const port = server.address().port, base = 'http://127.0.0.1:' + port;
  // createLightSync was told port 0, so its host check expects that; rebuild with the real one.
  server.close();
  const app = createLightSync({ ip: '127.0.0.1', port, send, layoutFile: LAYOUT });
  app.server.listen(port, '127.0.0.1'); await once(app.server, 'listening');
  try {
    const page = await (await fetch(base + '/')).text();
    assert.match(page, /src="\/lightsync\.js"/);
    assert.doesNotMatch(page, /__TVOS_/);
    const layout = await (await fetch(base + '/api/strip/layout')).json();
    assert.equal(layout.strips[0].name, STRIP);
    const post = (body, headers = {}) => fetch(base + '/api/strip/frame', { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json', ...headers } });
    assert.equal((await post({ strips: { [STRIP]: 'ff0000'.repeat(15) } })).status, 200);
    assert.equal((await post({ strips: { other: 'ff0000' } })).status, 400);
    assert.equal((await post({ strips: { [STRIP]: 'ff' } })).status, 400);
    assert.equal((await post({}, { Origin: 'https://evil.example' })).status, 403);
    assert.equal((await fetch(base + '/api/strip/frame', { method: 'POST', body: '{}', headers: { 'Content-Type': 'text/plain' } })).status, 415);
    // fetch will not send a different Host header, so ask the way a rebinding page would.
    const http = await import('node:http');
    const status = await new Promise(ok => http.get({ host: '127.0.0.1', port, path: '/', headers: { Host: 'evil.example' } }, r => { r.resume(); ok(r.statusCode); }));
    assert.equal(status, 403);
    await new Promise(r => setTimeout(r, 100));
    assert.ok(got.some(h => h.startsWith('bb00fab0000f')), 'a 15 colour frame reached the strip');
    assert.equal((await (await fetch(base + '/api/strip/stop', { method: 'POST', body: '{}' })).json()).was_running, true);
  } finally { await new Promise(r => app.server.close(r)); await new Promise(r => setTimeout(r, 50)); fake.close(); }
});

test('a press starts the helper when it is not running, and only then', async () => {
  let up = false; const spawned = [];
  const fetcher = async () => ({ ok: up });
  const spawner = (bin, args) => { spawned.push(args[0]); setTimeout(() => { up = true; }, 50); return { unref() {} }; };
  const l = new LightSyncLauncher({ script: '/x/livingroom/lightsync.mjs', spawner, fetcher, waitMs: 1000 });
  await l.ensure();
  assert.deepEqual(spawned, ['/x/livingroom/lightsync.mjs']);
  await l.ensure();
  assert.equal(spawned.length, 1, 'already up: no second copy');
  assert.equal(l.url('pulse'), 'http://127.0.0.1:18142/?mode=pulse');
  assert.equal(l.url('javascript:alert(1)'), 'http://127.0.0.1:18142/', 'only known effects reach the address');
  const dead = new LightSyncLauncher({ script: '/x', spawner: () => ({ unref() {} }), fetcher: async () => { throw new Error('down'); }, waitMs: 300 });
  await assert.rejects(dead.ensure(), /did not start/);
  assert.equal(LightSyncLauncher.find('/nowhere'), null, 'no helper, no button');
});
