import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createApp, validateAction } from '../server.mjs';
import { mediaScript, mediaCall } from '../browser.mjs';

// tvos/media.js run against a pretend page: just enough of a document for
// the parts it reads.
function page({host, video = {}, buttons = {}, netflix = null, title = 'A page'}) {
  const clicked = [];
  const box = (w, h) => ({getBoundingClientRect: () => ({width: w, height: h, left: 0, top: 0})});
  const v = video && {tagName: 'VIDEO', readyState: 4, currentTime: 0, duration: 600, paused: false, muted: false,
    textTracks: [], parentElement: {...box(1, 1), dispatchEvent() {}}, play() { this.paused = false; }, pause() { this.paused = true; },
    ...box(1920, 1080), ...video};
  const button = (q, label) => ({...box(80, 30), innerText: label, style: {}, getAttribute: () => null,
    click: () => clicked.push(q)});
  const found = Object.fromEntries(Object.entries(buttons).map(([q, label]) => [q, button(q, label)]));
  const document = {
    title,
    querySelector: q => Object.entries(found).find(([k]) => q.split(', ').includes(k))?.[1] || null,
    querySelectorAll: q => q === 'video, audio' ? (v ? [v] : [])
      : Object.entries(found).filter(([k]) => q.split(', ').includes(k)).map(([, b]) => b),
    body: box(1, 1),
  };
  const window = {netflix};
  const run = new Function('location', 'document', 'navigator', 'window', 'MouseEvent',
    'return (' + mediaScript() + ')');
  const fn = run({hostname: host, pathname: '/watch'}, document, {}, window, class {});
  return {call: (verb, arg) => fn(verb, arg), v, clicked};
}

test('The video card reads what plays and jumps to a time', () => {
  const p = page({host: 'www.youtube.com', video: {currentTime: 61, duration: 600.4}, title: 'Lo-fi - YouTube',
    buttons: {'.ytp-next-button': 'Next', '.ytp-subtitles-button': 'Subtitles'}});
  const s = p.call('status', {});
  assert.equal(s.app, 'youtube'); assert.equal(s.title, 'Lo-fi');
  assert.equal(s.at, 61); assert.equal(s.length, 600); assert.equal(s.paused, false); assert.equal(s.skip, null);
  assert.equal(p.call('seek', {to: 300}).ok, true); assert.equal(p.v.currentTime, 300);
  p.call('seek', {to: 99999}); assert.equal(p.v.currentTime, 599);   // never past the end
  p.call('back', {seconds: 10}); assert.equal(p.v.currentTime, 589);
  p.call('toggle', {}); assert.equal(p.v.paused, true);
  assert.equal(p.call('next', {}).say, 'Next video'); assert.deepEqual(p.clicked, ['.ytp-next-button']);
  assert.equal(p.call('eval', {}).ok, false);
});

test('Netflix seeks through its own player, never currentTime', () => {
  const seen = [];
  const player = {getCurrentTime: () => 120000, getDuration: () => 3000000, isPaused: () => false,
    seek: ms => seen.push(ms), play() {}, pause() {}};
  const netflix = {appContext: {state: {playerApp: {getAPI: () => ({videoPlayer: {
    getAllPlayerSessionIds: () => ['watch-1'], getVideoPlayerBySessionId: () => player}})}}}};
  const p = page({host: 'www.netflix.com', netflix, video: {currentTime: 5},
    buttons: {'[data-uia="player-skip-intro"]': 'Skip Intro'}});
  const s = p.call('status', {});
  assert.equal(s.at, 120); assert.equal(s.length, 3000); assert.equal(s.skip, 'Skip Intro');
  p.call('forward', {seconds: 10}); assert.deepEqual(seen, [130000]); assert.equal(p.v.currentTime, 5);
  assert.equal(p.call('skip', {}).say, 'Skip Intro');
});

test('A sleeping player is woken once, then the button is pressed or refused', () => {
  const p = page({host: 'www.netflix.com'});
  assert.equal(p.call('next', {}).retry, true);
  assert.equal(p.call('next', {again: true}).ok, false);
  assert.equal(page({host: 'example.com', video: null}).call('status', {}).found, false);
  assert.match(mediaCall('src', 'seek', {to: 3}), /^\(\nsrc\n\)\("seek",\{"to":3\}\)$/);
});

test('The video card through the P3 API: checked, read without waking, refused in words', async t => {
  assert.deepEqual(validateAction({type: 'media', verb: 'seek', to: 754}), {type: 'media', verb: 'seek', to: 754});
  assert.deepEqual(validateAction({type: 'media', verb: 'next', to: 1}), {type: 'media', verb: 'next'});
  for (const bad of [{type: 'media', verb: 'eval'}, {type: 'media', verb: 'seek'}, {type: 'media', verb: 'seek', to: -1},
    {type: 'media', verb: 'seek', to: '1:00'}, {type: 'media', verb: 'seek', to: Infinity}])
    assert.throws(() => validateAction(bad));
  const calls = [];
  let woke = 0;
  const browser = {status: async () => ({connected: true, title: 'Netflix'}), wake: async () => { woke++; return false; },
    media: async (verb, arg = {}) => {
      calls.push([verb, arg]);
      if (verb === 'skip') throw Object.assign(new Error('Nothing to skip right now.'), {status: 409});
      return {ok: true, app: 'netflix', title: 'Severance', at: arg.to ?? 5, length: 3000, paused: false, say: verb === 'seek' ? '' : 'Next episode'};
    }};
  const app = createApp({browser});
  app.server.listen(0, '127.0.0.1'); await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const run = actions => app.run(validateAction(actions));
  const status = await run({type: 'media', verb: 'status'});
  assert.equal(status.media.title, 'Severance'); assert.equal(woke, 0);
  const jump = await run({type: 'media', verb: 'seek', to: 754});
  assert.equal(jump.media.at, 754); assert.deepEqual(calls.at(-1), ['seek', {seconds: 10, to: 754}]); assert.equal(woke, 1);
  await assert.rejects(run({type: 'media', verb: 'skip'}), /Nothing to skip/);
});

test('Previous and Next theme go to the screensaver without waking it', async () => {
  assert.deepEqual(validateAction({type: 'theme', step: -1}), {type: 'theme', step: -1});
  for (const step of [0, 2, '1', true]) assert.throws(() => validateAction({type: 'theme', step}));
  let woke = 0;
  const browser = {status: async () => ({connected: true}), wake: async () => { woke++; return true; },
    themeStep: async step => ({message: 'Aurora · 2 of 55', theme: {name: 'Aurora', n: 2, of: 55, step}})};
  const app = createApp({browser});
  const got = await app.run(validateAction({type: 'theme', step: 1}));
  assert.equal(got.theme.name, 'Aurora'); assert.equal(woke, 0);
});
