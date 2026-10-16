import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createLightSync, framePacket, LightSyncLauncher, parseColours, razer, roomLayout, startPacket, Sync, ThemeStrip } from '../lightsync.mjs';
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

// ------------------------------------------- the screensaver's strip (ThemeStrip)
function themeStrip({ answer = { ok: true, following: '51-grain-sun', strip: true }, launcher = true } = {}) {
  const asked = [], sent = [];
  let now = 1000;
  const lights = { request: async body => { asked.push(body); return typeof answer === 'function' ? answer(body) : answer; } };
  const helper = launcher ? { base: 'http://127.0.0.1:18142', ensure: async () => { sent.push('ensure'); } } : null;
  const fetcher = async (url, opts = {}) => {
    if (url.endsWith('/api/strip/layout')) return { json: async () => roomLayout(LAYOUT, '192.168.1.195') };
    sent.push(JSON.parse(opts.body));
    return { json: async () => ({ ok: true }) };
  };
  const strip = new ThemeStrip({ lights, launcher: helper, fetcher, clock: () => now, waitMs: 50 });
  return { strip, asked, sent, tick: ms => { now += ms; } };
}
const fifteen = '102030'.repeat(15);

test('the screensaver report reaches the Mini, and the strip follows only when the room does', async () => {
  const { strip, asked, sent } = themeStrip();
  const got = await strip.report({ on: true, view: '51-grain-sun' });
  assert.deepEqual(asked, [{ action: 'standby', on: true, view: '51-grain-sun', strip: true }]);
  assert.equal(got.strip.strips[0].name, STRIP);
  assert.equal(got.strip.strips[0].points.length, 15);
  assert.ok(got.strip.lead_s < 0);
  assert.deepEqual(strip.frame({ strips: { [STRIP]: fifteen } }), { ok: true, take: true });
  await new Promise(r => setTimeout(r, 5));
  assert.deepEqual(sent, ['ensure', { strips: { [STRIP]: fifteen } }]);
});

test('the Mini is asked on a change and once a minute, not at every report', async () => {
  const { strip, asked, tick } = themeStrip();
  await strip.report({ on: true, view: '51-grain-sun' });
  tick(5000); await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(asked.length, 1);
  tick(60000); await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(asked.length, 2);
  await strip.report({ on: true, view: '52-aura' });
  assert.equal(asked.length, 3);
});

test('a room that does not follow the theme gets no frames on its strip', async () => {
  const { strip, sent } = themeStrip({ answer: { ok: true, following: null, strip: false } });
  const got = await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(got.strip, null);
  assert.deepEqual(strip.frame({ strips: { [STRIP]: fifteen } }), { ok: true, take: false });
  assert.deepEqual(sent, []);
});

test('the screensaver going away stops the strip at once', async () => {
  const { strip } = themeStrip({ answer: body => ({ ok: true, following: body.on ? body.view : null, strip: body.on }) });
  await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(strip.frame({ strips: { [STRIP]: fifteen } }).take, true);
  const got = await strip.report({ on: false, view: null });
  assert.equal(got.strip, null);
  assert.equal(strip.frame({ strips: { [STRIP]: fifteen } }).take, false);
});

test('a Mini that stops answering lets the strip go after a while', async () => {
  const { strip, tick } = themeStrip();
  await strip.report({ on: true, view: '51-grain-sun' });
  tick(151000);
  assert.equal(strip.frame({ strips: { [STRIP]: fifteen } }).take, false);
});

test('a P3 with no light sync helper asks for no strip', async () => {
  const { strip, asked } = themeStrip({ launcher: false });
  const got = await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(asked[0].strip, false);
  assert.equal(got.strip, null);
});

test('a report or a frame carries nothing else', async () => {
  const { strip } = themeStrip();
  for (const body of [null, {}, { on: 'yes' }, { on: true, view: '../x' }, { on: true, view: 'x', room: 'bedroom' }])
    await assert.rejects(strip.report(body));
  await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(strip.frame({ strips: { [STRIP]: 'not colours' } }).take, false);
  assert.equal(strip.frame({ strips: { other: fifteen } }).take, false);
});

test('the Mini taking the strip back stops it at once, and the next report asks again', async () => {
  const { strip, asked, tick } = themeStrip();
  await strip.report({ on: true, view: '51-grain-sun' });
  assert.deepEqual(strip.drop(), { ok: true });
  assert.equal(strip.frame({ strips: { [STRIP]: fifteen } }).take, false);
  tick(5000); await strip.report({ on: true, view: '51-grain-sun' });
  assert.equal(asked.length, 2, 'asked again at once, not a minute later');
});
