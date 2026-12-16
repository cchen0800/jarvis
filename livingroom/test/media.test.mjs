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

test('A press says what the page will say once it has landed', () => {
  // `want`: the room reads the page over and over until it says this, and
  // answers the phone then. Before, every press waited a flat 0.35 s for
  // one read, which was the whole cost of a video button: 390 ms a press,
  // where a click on the page costs 16 ms (the record, 2026-11-13).
  const p = page({host: 'www.youtube.com', video: {currentTime: 61, duration: 600.4}, title: 'Lo-fi - YouTube'});
  assert.deepEqual(p.call('toggle', {}).want, {paused: true});
  assert.deepEqual(p.call('toggle', {}).want, {paused: false});
  assert.deepEqual(p.call('pause', {}).want, {paused: true});
  assert.deepEqual(p.call('seek', {to: 300}).want, {at: 300});
  assert.deepEqual(p.call('seek', {to: 99999}).want, {at: 599}, 'the time it really jumped to');
  assert.deepEqual(p.call('back', {seconds: 10}).want, {at: 589});
  assert.deepEqual(p.call('forward', {seconds: 10}).want, {at: 599});
  // A press with nothing to expect leaves it out, and keeps the old beat.
  assert.equal('want' in p.call('status', {}), false);
});

test('Full screen says what it expects, so the room answers as soon as it is true', () => {
  const player = cls => ({'#movie_player': {at: [16, 68, 1054, 593], classes: cls, inside: {'.ytp-fullscreen-button': {at: [1000, 620, 48, 40]}}}});
  const small = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [16, 68, 1054, 593]}], nodes: player([])});
  assert.deepEqual(small.call('fullscreen').want, {fullscreen: true});
  assert.deepEqual(small.call('exit_fullscreen').want, {fullscreen: false}, 'already out: still true');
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
      if (verb === 'skip' || verb === 'skip_at') throw Object.assign(new Error('Nothing to skip right now.'), {status: 409});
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

test('Pause from the Mini: taken, never a play, never a wake, and nothing playing is fine', async t => {
  // The Mini sends it when the TV itself goes off. It was not on the list,
  // so the P3 answered "Unsupported video control." (found 2026-10-04).
  assert.deepEqual(validateAction({type: 'media', verb: 'pause'}), {type: 'media', verb: 'pause'});
  const playing = page({host: 'www.youtube.com'});
  assert.equal(playing.call('pause', {}).ok, true); assert.equal(playing.v.paused, true);
  const stopped = page({host: 'www.youtube.com', video: {paused: true}});
  assert.equal(stopped.call('pause', {}).ok, true); assert.equal(stopped.v.paused, true);

  let woke = 0, answer = null;
  const calls = [];
  const browser = {status: async () => ({connected: true, title: 'Netflix'}), wake: async () => { woke++; return true; },
    media: async (verb, arg = {}) => { calls.push([verb, arg]); return answer(); }};
  const app = createApp({browser});
  app.server.listen(0, '127.0.0.1'); await once(app.server, 'listening');
  t.after(() => { app.server.closeAllConnections(); app.server.close(); });
  const pause = () => app.run(validateAction({type: 'media', verb: 'pause'}));

  answer = () => ({ok: true, app: 'netflix', title: 'Severance', at: 5, length: 3000, paused: true, say: 'Paused at 0:05 of 50:00'});
  const got = await pause();
  assert.equal(got.message, 'Paused at 0:05 of 50:00'); assert.equal(got.media.paused, true);
  assert.deepEqual(calls.at(-1), ['pause', {seconds: 10}]);
  answer = () => null;                                                  // the home page
  assert.deepEqual(await pause(), {message: 'Nothing was playing', media: null});
  answer = () => { throw Object.assign(new Error('Nothing is playing on this page.'), {status: 409}); };
  assert.deepEqual(await pause(), {message: 'Nothing was playing', media: null});
  answer = () => { throw new Error('This player did not take that. Use its on-screen control.'); };
  await assert.rejects(pause(), /did not take that/);                  // a real fault is still said
  assert.equal(woke, 0);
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

// A fuller pretend page for the faults found on the real sites on 2026-10-04:
// several videos with their own places on a 1536 by 864 screen, YouTube's two
// players, and a page that can be pinned "full screen" the way the bedroom
// TV app's own full screen script pins it.
function site({host, path = '/', videos = [], nodes = {}}) {
  const clicked = [], W = 1536, H = 864;
  const box = (x, y, w, h) => ({getBoundingClientRect: () => ({left: x, top: y, right: x + w, bottom: y + h, width: w, height: h})});
  const made = videos.map(o => ({tagName: 'VIDEO', readyState: 4, currentTime: 0, duration: 600, paused: false, muted: false, loop: false,
    textTracks: [], parentElement: {...box(0, 0, 1, 1), dispatchEvent() {}}, play() { this.paused = false; }, pause() { this.paused = true; },
    ...box(...(o.at || [0, 0, W, H])), ...o}));
  const state = {pinned: null, exits: 0};
  // nodes: selector -> {at: [x, y, w, h], classes: [], label, inside: {selector: {...}}}
  const build = (q, o) => {
    const kids = Object.entries(o.inside || {}).map(([k, v]) => build(k, v));
    const node = {q, ...box(...(o.at || [0, 0, 0, 0])), innerText: o.label || '', textContent: o.text ?? o.label ?? '', style: {},
      getAttribute: name => o.attrs?.[name] ?? null, closest: () => null,
      classList: {contains: c => (o.classes || []).includes(c)}, click: () => { clicked.push(q); o.onClick?.(state, node, o); },
      querySelectorAll: sel => kids.filter(k => sel.split(', ').includes(k.q)), kids};
    return node;
  };
  const top = Object.entries(nodes).map(([k, v]) => build(k, v));
  const every = top.flatMap(n => [n, ...n.kids]);
  const document = {
    title: 'A page',
    get fullscreenElement() { return state.pinned; },
    exitFullscreen() { state.exits++; state.pinned = null; },
    querySelector: q => every.find(n => q.split(', ').includes(n.q)) || null,
    querySelectorAll: q => q === 'video, audio' ? made : every.filter(n => q.split(', ').includes(n.q)),
    body: box(0, 0, W, H),
  };
  // The page's once-a-second clock is kept here, and a test turns it by hand.
  // So are its timers: later() runs the ones set so far.
  const clocks = [], timers = [], win = {};
  const run = new Function('location', 'document', 'navigator', 'window', 'MouseEvent', 'innerWidth', 'innerHeight', 'setInterval', 'setTimeout',
    'return (' + mediaScript() + ')');
  const fn = run({hostname: host, pathname: path, hash: ''}, document, {}, win, class {}, W, H, f => clocks.push(f), f => timers.push(f));
  return {call: (verb, arg) => fn(verb, arg || {}), videos: made, clicked, state, page: document, win,
    clocks, tick: () => clocks.forEach(f => f()), later: () => timers.splice(0).forEach(f => f())};
}

test('A feed never shows playback buttons, and a press acts on the clip on screen', () => {
  // The real TikTok, 2026-10-04: one clip in three ran over four minutes,
  // which made the phone swap its arrows for a time bar in mid scroll. The
  // feed keeps the next clip loaded at the same size, just off the screen.
  for (const host of ['www.tiktok.com', 'www.instagram.com']) {
    const p = site({host, path: '/foryou', videos: [{at: [355, 880, 832, 832], duration: 300}, {at: [355, 16, 832, 832], duration: 526}]});
    const s = p.call('status');
    assert.equal(s.found, false, host + ': the phone keeps its pad');
    assert.equal(s.ok, true);
    assert.equal(s.length, 526, host + ': the clip on screen is still the one read');
    assert.equal(p.call('toggle').ok, true);
    assert.equal(p.videos[1].paused, true, host + ': the clip on screen paused');
    assert.equal(p.videos[0].paused, false, host + ': the one loaded below it did not');
    p.call('toggle'); assert.equal(p.videos[1].paused, false);
  }
  // The same long video on any other site is still a film.
  assert.equal(site({host: 'www.example.com', videos: [{at: [355, 16, 832, 832], duration: 526}]}).call('status').found, true);
});

test('A feed has its own Like, Comments and Save, pressed on the clip on screen', () => {
  // Chris, 2026-10-11: "TikTok, I want the ability to open up comments",
  // and the same on Reels. The buttons are the site's own, the one nearest
  // the middle of the screen: the next clip's sit just under it.
  const tiktok = site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832]}], nodes: {
    '[data-e2e="recommend-list-item-container"]': {at: [0, 0, 1536, 864], inside: {
      '[data-e2e="like-icon"]': {at: [1020, 560, 48, 48]},
      '[data-e2e="comment-icon"]': {at: [1020, 630, 48, 48], onClick: st => { st.comments = true; }},
      '[data-e2e="favorite-icon"]': {at: [1020, 700, 48, 48]}}}}});
  assert.deepEqual(tiktok.call('comments'), {ok: true, verb: 'comments', say: 'Comments open', comments: true, want: {comments: true}});
  assert.deepEqual(tiktok.call('like'), {ok: true, verb: 'like', say: 'Liked'});
  assert.deepEqual(tiktok.call('save'), {ok: true, verb: 'save', say: 'Saved', want: {saved: true}});
  assert.deepEqual(tiktok.clicked, ['[data-e2e="comment-icon"]', '[data-e2e="like-icon"]', '[data-e2e="favorite-icon"]']);
  // With the comments open, the same press closes them (TikTok's "exit").
  const open = site({host: 'www.tiktok.com', path: '/@a/video/1', videos: [{at: [200, 16, 468, 832]}], nodes: {
    'aside button[aria-label="exit"]': {at: [1480, 20, 28, 28]}, '[data-e2e="comment-icon"]': {at: [700, 630, 48, 48]}}});
  assert.equal(open.call('comments').say, 'Comments closed');
  assert.deepEqual(open.clicked, ['aside button[aria-label="exit"]']);

  // Reels labels its icons, one set for each clip in the page.
  const icons = (y, like = 'Like') => ({at: [1015, y, 24, 24], attrs: {'aria-label': like}});
  const reels = site({host: 'www.instagram.com', path: '/reels/abc/', videos: [{at: [552, 73, 432, 768]}, {at: [552, 877, 432, 768]}], nodes: {
    'svg[aria-label="Unlike"]': icons(608, 'Unlike'), 'svg[aria-label="Comment"]': icons(672, 'Comment'),
    'svg[aria-label="Save"]': icons(1540, 'Save')}});
  assert.equal(reels.call('like').say, 'Like taken back');
  assert.equal(reels.call('comments').say, 'Comments open');
  assert.equal(reels.call('save').ok, true);
  assert.deepEqual(reels.clicked, ['svg[aria-label="Unlike"]', 'svg[aria-label="Comment"]', 'svg[aria-label="Save"]']);
  // A page with no such button says so, and a film elsewhere has no
  // comments at all. YouTube's open in its own panel (2026-10-25).
  assert.deepEqual(site({host: 'www.instagram.com', videos: [{}]}).call('comments'), {ok: false, why: 'No comments button on screen'});
  assert.deepEqual(site({host: 'www.youtube.com', path: '/watch', videos: [{}]}).call('comments'),
    {ok: false, why: 'This video has no comments'});
  assert.deepEqual(site({host: 'www.example.com', videos: [{}]}).call('comments'),
    {ok: false, why: 'Only YouTube, TikTok and Reels have comments here'});
  assert.equal(validateAction({type: 'media', verb: 'comments'}).verb, 'comments');
  assert.equal(validateAction({type: 'media', verb: 'save'}).verb, 'save');
});

test('A feed plays with its sound on: Reels by its own speaker button', () => {
  // Chris, 2026-10-11: "the audio being muted from the get go when I open up
  // reels". The real Reels, the same day: every clip starts muted, and one
  // press on its own speaker button turns the sound on for every clip after.
  const speaker = {'svg[aria-label="Audio is muted"]': {at: [948, 807, 16, 16], attrs: {'aria-label': 'Audio is muted'},
    onClick: (st, node, o) => { o.attrs['aria-label'] = 'Audio is playing'; node.q = 'svg[aria-label="Audio is playing"]'; reels.videos[0].muted = false; }}};
  const reels = site({host: 'www.instagram.com', path: '/reels/', videos: [{at: [552, 73, 432, 768], muted: true}], nodes: speaker});
  assert.equal(reels.call('status').found, false);
  assert.deepEqual(reels.clicked, ['svg[aria-label="Audio is muted"]'], 'the first look presses the speaker');
  assert.equal(reels.videos[0].muted, false);
  assert.equal(reels.clocks.length, 1, 'and leaves one watch on the page');
  reels.call('status'); reels.tick(); reels.tick();
  assert.equal(reels.clocks.length, 1, 'a second look adds no second watch');
  assert.equal(reels.clicked.length, 1, 'a clip with its sound on is left alone');

  // A site with no speaker button of its own, or a button that did nothing:
  // the clip itself is unmuted. A paused clip is not touched.
  const tiktok = site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832], muted: true, volume: 0}]});
  tiktok.call('status');
  assert.equal(tiktok.videos[0].muted, false); assert.ok(tiktok.videos[0].volume >= 0.3);
  const stuck = site({host: 'www.instagram.com', videos: [{at: [552, 73, 432, 768], muted: true}],
    nodes: {'svg[aria-label="Audio is muted"]': {at: [948, 807, 16, 16]}}});
  stuck.call('status'); assert.equal(stuck.videos[0].muted, true, 'the button was pressed, and did nothing');
  stuck.tick(); assert.equal(stuck.videos[0].muted, false, 'a second later the clip is unmuted itself');
  const still = site({host: 'www.instagram.com', videos: [{at: [552, 73, 432, 768], muted: true, paused: true}]});
  still.call('status'); still.tick();
  assert.equal(still.videos[0].muted, true);

  // Something that mutes the clip again each time (a test laptop does) wins
  // after three tries, so the two never trade places for ever.
  const fight = site({host: 'www.tiktok.com', videos: [{at: [534, 16, 468, 832], muted: true}]});
  let tries = 0;
  for (let i = 0; i < 6; i++) { fight.tick(); fight.call('status'); if (!fight.videos[0].muted) { tries++; fight.videos[0].muted = true; } }
  assert.equal(tries, 3);

  // "Mute" from the room holds until "unmute".
  const quiet = site({host: 'www.tiktok.com', videos: [{at: [534, 16, 468, 832]}]});
  quiet.call('status');
  assert.equal(quiet.call('mute').ok, true);
  quiet.tick(); quiet.call('status');
  assert.equal(quiet.videos[0].muted, true, 'the watch leaves a clip the room muted');
  quiet.call('unmute');
  assert.equal(quiet.videos[0].muted, false);

  // No watch on a film: YouTube and Netflix keep their own sound.
  const film = site({host: 'www.youtube.com', path: '/watch', videos: [{muted: true}]});
  film.call('status'); assert.equal(film.clocks.length, 0); assert.equal(film.videos[0].muted, true);
});

test('A feed plays at 2x, and each new clip gets the speed as it starts', () => {
  // Chris, 2026-10-12: "a button for speed control for 2x speed on tik tok".
  // The real TikTok, the same day: a new clip starts at 1x, so the page
  // keeps the speed and gives it to the clip when it plays.
  const clip = () => ({at: [534, 16, 468, 832], playbackRate: 1, defaultPlaybackRate: 1});
  const p = site({host: 'www.tiktok.com', path: '/foryou', videos: [clip(), {...clip(), at: [534, 880, 468, 832]}]});
  const heard = [];
  p.page.addEventListener = (type, f, capture) => heard.push([type, f, capture]);
  p.call('status'); p.tick();
  assert.deepEqual(p.videos.map(v => v.playbackRate), [1, 1], 'nothing changes the speed before 2x is asked for');
  const before = heard.length;   // the leveler's own, on TikTok
  assert.deepEqual(p.call('speed'), {ok: true, verb: 'speed', say: '2x speed'});
  assert.deepEqual(p.videos.map(v => v.playbackRate), [2, 2], 'the clip on screen and the one loaded under it');
  const added = heard.slice(before);
  assert.equal(added.length, 1); assert.deepEqual([added[0][0], added[0][2]], ['playing', true]);
  // TikTok puts the next clip back to 1x as it starts: the page hears it play.
  p.videos[1].playbackRate = 1;
  added[0][1]();
  assert.equal(p.videos[1].playbackRate, 2);
  // And the once-a-second watch catches one that was missed.
  p.videos[0].playbackRate = 1; p.tick();
  assert.equal(p.videos[0].playbackRate, 2);
  // Pressed again: normal speed, and it stays there.
  assert.equal(p.call('speed').say, 'Normal speed');
  assert.deepEqual(p.videos.map(v => v.playbackRate), [1, 1]);
  p.tick(); added[0][1]();
  assert.deepEqual(p.videos.map(v => v.playbackRate), [1, 1]);
  assert.equal(p.call('speed').say, '2x speed');
  assert.equal(heard.length - before, 1, 'one listener, however many presses');
  // Reels takes it too, and a film does not.
  assert.equal(site({host: 'www.instagram.com', videos: [clip()]}).call('speed').say, '2x speed');
  assert.deepEqual(site({host: 'www.youtube.com', path: '/watch', videos: [{}]}).call('speed'),
    {ok: false, why: 'Only TikTok and Reels have speed here'});
  assert.equal(validateAction({type: 'media', verb: 'speed'}).verb, 'speed');
});

test('Every TikTok plays at one loudness, each clip set by its own number', () => {
  // Chris, 2026-10-25: "the audio can be higher in one TikTok and lower in
  // another, so find a way to normalize it". TikTok sends each clip's
  // loudness with it (-20.2, -12.4 and -8.2 for the first three that day),
  // and names the box around each player after its clip.
  const LOUD = '7690286989635046669', QUIET = '7682555053063884046', NONE = '7600000000000000001';
  const data = {__DEFAULT_SCOPE__: {'webapp.updated-items': [
    {id: LOUD, video: {volumeInfo: {Loudness: -8.2, Peak: 0.94}}},
    {id: QUIET, video: {volumeInfo: {Loudness: -24, Peak: 0.5}}}]}};
  const clip = (id, y) => ({at: [534, y, 468, 832], volume: 0.7,
    closest: q => q === '[id^="xgwrapper-"]' ? {id: 'xgwrapper-0-' + id} : null});
  const p = site({host: 'www.tiktok.com', path: '/foryou', videos: [clip(LOUD, 16), clip(QUIET, 880), clip(NONE, 1744)],
    nodes: {'#__UNIVERSAL_DATA_FOR_REHYDRATION__': {text: JSON.stringify(data)}}});
  p.call('status'); p.tick();
  const level = db => Math.round(10 ** ((-18 - db) / 20) * 1000) / 1000;
  assert.equal(Math.round(p.videos[0].volume * 1000) / 1000, level(-8.2), 'a loud clip is turned down');
  assert.equal(p.videos[1].volume, 1, 'a quiet one plays at full volume, no louder');
  assert.equal(p.videos[2].volume, 0.7, 'a clip with no number keeps the site\'s own');
  // The site puts its own volume back as a clip starts: the next look wins.
  p.videos[0].volume = 0.7; p.tick();
  assert.equal(Math.round(p.videos[0].volume * 1000) / 1000, level(-8.2));
  // The unmute watch leaves a clip it knows alone, and still helps one it does not.
  p.videos[0].muted = true; p.videos[0].volume = 0; p.call('status');
  assert.equal(p.videos[0].muted, false);
  p.tick(); assert.equal(Math.round(p.videos[0].volume * 1000) / 1000, level(-8.2));
  // One watch on the page, however many looks, and none on Reels or a film.
  const clocks = p.clocks.length; p.call('status'); p.call('status');
  assert.equal(p.clocks.length, clocks);
  assert.equal(site({host: 'www.youtube.com', path: '/watch', videos: [{}]}).clocks.length, 0);
});

test('Full screen on a YouTube menu is refused, and a page left pinned is let go', () => {
  // The results page keeps the big player in the page with no size, with
  // its buttons. A press on its hidden Full screen button pinned the whole
  // page: it said "Full screen", nothing changed, and the page could not
  // scroll until Escape. "Full screen off" pressed the same button again.
  const hidden = {'#movie_player': {at: [0, 0, 0, 0], inside: {'.ytp-fullscreen-button': {at: [0, 0, 0, 0], onClick: st => { st.pinned = {contains: () => true}; }}}}};
  const p = site({host: 'www.youtube.com', path: '/results', videos: [{at: [0, 0, 0, 0]}], nodes: hidden});
  assert.deepEqual(p.call('fullscreen'), {ok: false, why: 'No video on this page'});
  assert.deepEqual(p.clicked, [], 'the hidden button was not pressed');
  assert.equal(p.state.pinned, null);
  // A page an older press left pinned: the next press lets it go.
  p.state.pinned = {contains: () => true};
  assert.equal(p.call('status').fullscreen, true);
  assert.equal(p.call('exit_fullscreen').say, 'Full screen off');
  assert.equal(p.state.pinned, null); assert.equal(p.state.exits, 1);
  assert.deepEqual(p.clicked, [], 'and not by the hidden button, which would pin it again');
});

test('Full screen on a YouTube video still presses the player\'s own button, both ways', () => {
  const player = cls => ({'#movie_player': {at: [16, 68, 1054, 593], classes: cls, inside: {'.ytp-fullscreen-button': {at: [1000, 620, 48, 40]}}}});
  const small = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [16, 68, 1054, 593]}], nodes: player([])});
  assert.equal(small.call('fullscreen').say, 'Full screen');
  assert.deepEqual(small.clicked, ['.ytp-fullscreen-button']);
  assert.equal(small.call('exit_fullscreen').say, 'Not full screen');
  const big = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [0, 0, 1536, 864]}], nodes: player(['ytp-fullscreen'])});
  assert.equal(big.call('fullscreen').say, 'Already full screen');
  assert.equal(big.call('exit_fullscreen').say, 'Full screen off');
  assert.deepEqual(big.clicked, ['.ytp-fullscreen-button']); assert.equal(big.state.exits, 0, 'the player puts itself back');
});

test('A YouTube press that lands too early is pressed again, and is never called full screen', () => {
  // The bedroom, 2026-10-28: the phone pressed Full screen at 0:00. YouTube
  // pinned the page and its player stayed small, and his own press after it
  // said "Already full screen". In the TV's engine (tools/panel_probe): 3 in
  // 3 stayed small at 0:00, none at 0:01. A press after the page was let go
  // worked only once YouTube had heard it let go.
  const classes = [];
  let presses = 0;
  const nodes = {'#movie_player': {at: [16, 68, 1054, 593], classes, inside: {'.ytp-fullscreen-button': {at: [1000, 620, 48, 40],
    onClick: st => { presses++; st.pinned = {contains: () => true}; if (presses > 1) classes.push('ytp-fullscreen'); }}}}};
  const p = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [16, 68, 1054, 593]}], nodes});
  assert.equal(p.call('fullscreen').say, 'Full screen');
  assert.equal(p.call('status').fullscreen, true, 'a press that is still landing counts');
  p.win.__jarvisFullAt -= 2000;
  assert.equal(p.call('status').fullscreen, false, 'a page pinned around a small player is not full screen');
  p.later();
  assert.equal(p.state.exits, 1, 'the page is let go first');
  assert.equal(presses, 1, 'and pressed only after YouTube heard it');
  p.later();
  assert.equal(presses, 2);
  assert.equal(p.call('status').fullscreen, true);
  assert.equal(p.call('fullscreen').say, 'Already full screen');

  // His own press on a page left pinned does the same, and Full screen off
  // lets it go.
  for (const verb of ['fullscreen', 'exit_fullscreen']) {
    const stuck = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [16, 68, 1054, 593]}],
      nodes: {'#movie_player': {at: [16, 68, 1054, 593], inside: {'.ytp-fullscreen-button': {at: [1000, 620, 48, 40]}}}}});
    stuck.state.pinned = {contains: () => true};
    assert.equal(stuck.call(verb).say, verb === 'fullscreen' ? 'Full screen' : 'Full screen off');
    assert.equal(stuck.state.pinned, null, verb + ': the page is let go');
    assert.equal(stuck.state.exits, 1);
    stuck.later();
    assert.deepEqual(stuck.clicked, verb === 'fullscreen' ? ['.ytp-fullscreen-button'] : [], verb);
  }
});

test('Shorts step with the real arrow keys, and have no full screen', () => {
  // Shorts keep the big player hidden. Its nextVideo() answered "Next
  // video" three times and the Short on screen never changed. The real
  // Down key moved it, so the page asks the room to press that key.
  const nodes = {
    '#movie_player': {at: [0, 0, 0, 0], inside: {'.ytp-fullscreen-button': {at: [0, 0, 0, 0]}}},
    '#shorts-player': {at: [631, 66, 416, 765]},
  };
  const p = site({host: 'www.youtube.com', path: '/shorts/abc123', videos: [{at: [631, 66, 416, 765], duration: 60}, {at: [0, 0, 0, 0], readyState: 0}], nodes});
  const s = p.call('status');
  assert.equal(s.found, true); assert.equal(s.next, true); assert.equal(s.length, 60);
  assert.deepEqual(p.call('next'), {ok: true, verb: 'next', key: 'down', say: 'Next video'});
  assert.deepEqual(p.call('previous'), {ok: true, verb: 'previous', key: 'up', say: 'Previous video'});
  assert.deepEqual(p.clicked, [], 'nothing on the page is pressed by script');
  assert.deepEqual(p.call('fullscreen'), {ok: false, why: 'Shorts have no full screen'});
  assert.equal(p.state.pinned, null);
  // On a watch page, previous is still the start of this video, and no key is asked for.
  const w = site({host: 'www.youtube.com', path: '/watch', videos: [{currentTime: 90}]});
  const back = w.call('previous');
  assert.equal(back.say, 'From the start'); assert.equal(back.key, undefined); assert.equal(w.videos[0].currentTime, 0);
});

test('YouTube pauses and plays through its own player', () => {
  // A pause of the video element behind the player's back did not hold while
  // a video was starting: two presses in ten on the real site, 2026-10-04.
  const asked = [];
  const nodes = {'#movie_player': {at: [16, 68, 1054, 593]}};
  const p = site({host: 'www.youtube.com', path: '/watch', videos: [{at: [16, 68, 1054, 593]}], nodes});
  const mp = p.page.querySelector('#movie_player');
  mp.pauseVideo = () => { asked.push('pause'); p.videos[0].paused = true; };
  mp.playVideo = () => { asked.push('play'); p.videos[0].paused = false; };
  p.videos[0].pause = () => asked.push('element pause');
  p.videos[0].play = () => asked.push('element play');
  p.call('toggle'); p.call('toggle'); p.call('pause'); p.call('play');
  assert.deepEqual(asked, ['pause', 'play', 'pause', 'play']);
  // A player with no such buttons, and every other site, take the element.
  const other = site({host: 'www.example.com', videos: [{at: [0, 0, 1536, 864]}]});
  other.call('toggle'); assert.equal(other.videos[0].paused, true);
});

test('The P3 answers a video press as soon as the page says it landed', async () => {
  // The living room waited a flat 0.35 s before its one read, the same
  // beat the bedroom dropped on 2026-11-13: 386 ms a press (2026-11-19).
  const {Browser, says} = await import('../browser.mjs');
  assert.equal(says({paused: true}, {paused: true}), true);
  assert.equal(says({paused: false}, {paused: true}), false);
  assert.equal(says({at: 91.2}, {at: 92}), true, 'a playing video moves while the read travels');
  assert.equal(says({at: 80}, {at: 92}), false);
  assert.equal(says({}, {fullscreen: true}), false);
  assert.equal(says({at: true}, {at: 1}), false, 'a yes is not a time');
  const reads = [];
  const fake = (landAfter) => {
    const b = Object.create(Browser.prototype);
    b.homeId = 'home';
    let n = 0;
    b.active = async () => ({page: {id: 'tab'}, session: {send: async (_m, {expression}) => {
      const status = expression.includes('"status"');
      if (status) { n++; reads.push(n); }
      return {result: {value: status ? {ok: true, found: true, paused: n >= landAfter} : {ok: true, say: 'Paused', want: {paused: true}}}};
    }}});
    return b;
  };
  let t = Date.now();
  let got = await fake(1).media('pause');
  const quick = Date.now() - t;
  assert.equal(got.paused, true); assert.equal('want' in got, false);
  assert.ok(quick < 200, `answered in ${quick} ms, not after the old 350 ms beat`);
  reads.length = 0; t = Date.now();
  got = await fake(99).media('pause');
  assert.equal(reads.length, 6, 'six looks at most');
  assert.ok(Date.now() - t < 700, 'and then it answers with what the page says');
});

test('Comments answer the phone as soon as the page shows them', async () => {
  // Night 2026-12-09, SP-02: comments took 396 ms a press in both rooms
  // (the Mini, 7 days), because the press named nothing to wait for and the
  // room waited its flat 0.35 s beat. Each comments press now says what the
  // page will show ({comments: true} or false), as play and full screen do.
  const opened = site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832]}], nodes: {
    '[data-e2e="recommend-list-item-container"]': {at: [0, 0, 1536, 864], inside: {
      '[data-e2e="comment-icon"]': {at: [1020, 630, 48, 48]}}}}}).call('comments');
  assert.deepEqual(opened.want, {comments: true});
  const closer = site({host: 'www.tiktok.com', path: '/@a/video/1', videos: [{at: [200, 16, 468, 832]}], nodes: {
    'aside button[aria-label="exit"]': {at: [1480, 20, 28, 28]}}}).call('comments');
  assert.deepEqual(closer.want, {comments: false});
  const reels = site({host: 'www.instagram.com', path: '/reels/abc/', videos: [{at: [552, 73, 432, 768]}], nodes: {
    'svg[aria-label="Comment"]': {at: [1015, 672, 24, 24], attrs: {'aria-label': 'Comment'}}}}).call('comments');
  assert.deepEqual(reels.want, {comments: true});

  // The living room's own loop (browser.mjs), fed the press media.js really
  // gave, against a page whose comments show 50 ms after the press.
  const {Browser} = await import('../browser.mjs');
  const room = (press, landMs) => {
    const b = Object.create(Browser.prototype);
    b.homeId = 'home';
    let pressedAt = 0, reads = 0;
    b.active = async () => ({page: {id: 'tab'}, session: {send: async (_m, {expression}) => {
      if (!expression.includes('"status"')) { pressedAt = Date.now(); return {result: {value: press}}; }
      reads++;
      return {result: {value: {ok: true, found: false, comments: Date.now() - pressedAt >= landMs}}};
    }}});
    return {b, reads: () => reads};
  };
  let r = room(opened, 50), t = Date.now();
  let got = await r.b.media('comments');
  const quick = Date.now() - t;
  assert.equal(got.comments, true, 'the answer is the page read back');
  assert.equal('want' in got, false);
  console.log(`comments answered in ${quick} ms`);
  assert.ok(quick < 200, `comments answered in ${quick} ms, not after the old 350 ms beat`);
  // A press whose page never shows the comments still answers, with the
  // page's own word that they are shut, within the old cap.
  r = room(opened, 1e9); t = Date.now();
  got = await r.b.media('comments');
  assert.equal(got.comments, false, 'it never claims comments the page does not show');
  assert.equal(r.reads(), 6, 'six looks at most');
  assert.ok(Date.now() - t < 700);
});

test('Save answers the phone as soon as the page shows the clip saved', async () => {
  // Night 2026-12-09, SP-02b: save took 479 ms a press in the living room
  // (the Mini, 7 days). The feed's read now says whether the clip on screen
  // is saved, off the site's own button, and the press says what to wait for.
  const reels = (icon) => site({host: 'www.instagram.com', path: '/reels/abc/', videos: [{at: [552, 73, 432, 768]}], nodes: {
    [`svg[aria-label="${icon}"]`]: {at: [1015, 736, 24, 24], attrs: {'aria-label': icon}}}});
  assert.equal(reels('Save').call('status', {}).saved, false);
  assert.deepEqual(reels('Save').call('save').want, {saved: true});
  assert.equal(reels('Remove').call('status', {}).saved, true);
  assert.deepEqual(reels('Remove').call('save').want, {saved: false});
  const tiktok = (attrs) => site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832]}], nodes: {
    '[data-e2e="recommend-list-item-container"]': {at: [0, 0, 1536, 864], inside: {
      '[data-e2e="favorite-icon"]': {at: [1020, 700, 48, 48], attrs}}}}});
  assert.equal(tiktok({}).call('status', {}).saved, false);
  assert.equal(tiktok({'aria-pressed': 'true'}).call('status', {}).saved, true);
  assert.equal(site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832]}]}).call('status', {}).saved, null,
    'no button, no word on it');
  // A film is not a feed, and its read says nothing of saves.
  assert.equal('saved' in site({host: 'www.youtube.com', path: '/watch', videos: [{}]}).call('status', {}), false);

  const press = reels('Save').call('save');
  const {Browser} = await import('../browser.mjs');
  const room = (landMs) => {
    const b = Object.create(Browser.prototype);
    b.homeId = 'home';
    let pressedAt = 0, reads = 0;
    b.active = async () => ({page: {id: 'tab'}, session: {send: async (_m, {expression}) => {
      if (!expression.includes('"status"')) { pressedAt = Date.now(); return {result: {value: press}}; }
      reads++;
      return {result: {value: {ok: true, found: false, saved: Date.now() - pressedAt >= landMs}}};
    }}});
    return {b, reads: () => reads};
  };
  let r = room(50), t = Date.now();
  let got = await r.b.media('save');
  const quick = Date.now() - t;
  assert.equal(got.saved, true); assert.equal(got.say, 'Saved');
  console.log(`save answered in ${quick} ms`);
  assert.ok(quick < 200, `save answered in ${quick} ms, not after the old 350 ms beat`);
  r = room(1e9);
  got = await r.b.media('save');
  assert.equal(got.saved, false, 'the page still says not saved, and the answer carries that');
  assert.equal(r.reads(), 6);
});

// YouTube's home read behind a video (Chris, 2026-12-16: "always go back home
// on YouTube in the app and see recommended videos").
const lockup = (id, title, rows, badge, type = 'VIDEO') => ({lockupViewModel: {contentId: id, contentType: 'LOCKUP_CONTENT_TYPE_' + type,
  contentImage: {thumbnailViewModel: {overlays: [{thumbnailBottomOverlayViewModel: {badges: [{thumbnailBadgeViewModel: {text: badge}}]}}]}},
  metadata: {lockupMetadataViewModel: {title: {content: title},
    metadata: {contentMetadataViewModel: {metadataRows: rows.map(r => ({metadataParts: r.map(content => ({text: {content}}))}))}}}}}});
function tube({path, html = '', kept = {}}) {
  const asked = [];
  const window = {fetch: async url => { asked.push(url); return {ok: true, text: async () => html}; }};
  const sessionStorage = {getItem: k => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }};
  const document = {title: 'A - YouTube', querySelector: () => null, querySelectorAll: () => [], body: null};
  const fn = new Function('location', 'document', 'navigator', 'window', 'MouseEvent', 'sessionStorage', 'return (' + mediaScript() + ')')(
    {hostname: 'www.youtube.com', pathname: path, search: '?v=aaaaaaaaaaa', hash: ''}, document, {}, window, class {}, sessionStorage);
  return {list: () => fn('list', {}), asked, kept};
}

test('A video page also hands over the picks on YouTube\'s home', async () => {
  const data = {contents: [lockup('bbbbbbbbbbb', 'Baker part', [['Baker'], ['1.1M', '2 days ago']], '4:45'),
    {adSlotRenderer: lockup('ccccccccccc', 'An advert', [['Shop']], '0:30')},
    lockup('RDbbbbbbbbbbb', 'A mix', [['Mix']], 'Mix', 'PLAYLIST'),
    lockup('bbbbbbbbbbb', 'Baker part', [['Baker']], '4:45'), lockup('ddddddddddd', 'News', [['NBC'], ['3K watching']], 'LIVE')]};
  const html = `<script>var ytInitialData = ${JSON.stringify(data)};</script><script>1</script>`;
  const p = tube({path: '/watch', html});
  let got = p.list();
  assert.deepEqual([got.page, got.home, got.home_wait], ['watch', [], true], 'it answers at once, and says more is coming');
  p.list();
  assert.deepEqual(p.asked, ['/'], 'one read at a time');
  await new Promise(r => setTimeout(r, 10));
  got = p.list();
  assert.deepEqual(got.home.map(v => v.id), ['bbbbbbbbbbb', 'ddddddddddd'], 'no advert, no mix, nothing twice');
  assert.deepEqual([got.home[0].channel, got.home[0].views, got.home[0].age, got.home[0].length], ['Baker', '1.1M views', '2 days ago', '4:45']);
  assert.equal(got.home[1].live, true);
  assert.equal(got.home_wait, false);
  // A pick opens a new page in the same tab: the picks are still there.
  const next = tube({path: '/watch', kept: p.kept});
  assert.equal(next.list().home.length, 2);
  assert.deepEqual(next.asked, [], 'fresh picks are not read again');
});

test('A home page that cannot be read leaves the list as it was', async () => {
  const p = tube({path: '/watch', html: '<html>Before you continue</html>'});
  p.list(); await new Promise(r => setTimeout(r, 10));
  const got = p.list();
  assert.deepEqual([got.ok, got.home, got.home_wait], [true, [], false], 'and it is not asked for again and again');
});
