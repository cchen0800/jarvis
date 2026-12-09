// Time the video keys the way the living room answers them, for tools/speed_probe.py.
//
//   node tools/speed_probe_media.mjs [runs]     # prints one JSON row per key
//
// Each key runs the real tvos/media.js on a pretend page (no browser), so the
// press says what the real code says, `want` and all. That press then goes
// through the real living room loop (livingroom/browser.mjs, Browser.media),
// against a page that shows what the press asked for LAND_MS after it. A key
// whose press names nothing to wait for keeps the loop's flat 0.35 s beat.
// Nothing leaves this machine.
import {Browser, mediaScript} from '../livingroom/browser.mjs';

// A video page lands about 50 ms after the press (night/BACKLOG.md, SP-02:
// "a page that lands in 50 ms"). A click on the site's own button is this fast.
const LAND_MS = 50;
const W = 1536, H = 864;

// The smallest page tvos/media.js reads: boxes, videos and a few buttons.
// The same shape as site() in livingroom/test/media.test.mjs.
function site({host, path = '/', videos = [], nodes = {}}) {
  const box = (x, y, w, h) => ({getBoundingClientRect: () => ({left: x, top: y, right: x + w, bottom: y + h, width: w, height: h})});
  const made = videos.map(o => ({tagName: 'VIDEO', readyState: 4, currentTime: 0, duration: 600, paused: false, muted: false, loop: false,
    textTracks: [], parentElement: {...box(0, 0, 1, 1), dispatchEvent() {}}, play() { this.paused = false; }, pause() { this.paused = true; },
    ...box(...(o.at || [0, 0, W, H])), ...o}));
  const build = (q, o) => {
    const kids = Object.entries(o.inside || {}).map(([k, v]) => build(k, v));
    return {q, ...box(...(o.at || [0, 0, 0, 0])), innerText: o.label || '', textContent: o.label || '', style: {},
      getAttribute: name => o.attrs?.[name] ?? null, closest: () => null, dispatchEvent() {},
      classList: {contains: c => (o.classes || []).includes(c)}, click() {},
      querySelectorAll: sel => kids.filter(k => sel.split(', ').includes(k.q)), kids};
  };
  const every = Object.entries(nodes).map(([k, v]) => build(k, v)).flatMap(n => [n, ...n.kids]);
  let pinned = null;
  const document = {
    title: 'A page', get fullscreenElement() { return pinned; }, exitFullscreen() { pinned = null; },
    querySelector: q => every.find(n => q.split(', ').includes(n.q)) || null,
    querySelectorAll: q => q === 'video, audio' ? made : every.filter(n => q.split(', ').includes(n.q)),
    body: box(0, 0, W, H),
  };
  const run = new Function('location', 'document', 'navigator', 'window', 'MouseEvent', 'innerWidth', 'innerHeight', 'setInterval', 'setTimeout',
    'return (' + mediaScript() + ')');
  const fn = run({hostname: host, pathname: path, hash: ''}, document, {}, {}, class {}, W, H, () => 0, () => 0);
  return (verb, arg) => fn(verb, arg || {});
}

const tiktok = () => site({host: 'www.tiktok.com', path: '/foryou', videos: [{at: [534, 16, 468, 832]}], nodes: {
  '[data-e2e="recommend-list-item-container"]': {at: [0, 0, W, H], inside: {
    '[data-e2e="comment-icon"]': {at: [1020, 630, 48, 48]}}}}});
const reels = () => site({host: 'www.instagram.com', path: '/reels/abc/', videos: [{at: [552, 73, 432, 768]}], nodes: {
  'svg[aria-label="Save"]': {at: [1015, 736, 24, 24], attrs: {'aria-label': 'Save'}}}});
const film = () => site({host: 'www.netflix.com', path: '/watch/1', videos: [{currentTime: 300, duration: 3600}]});
// Spotify's web player. A jump there named nothing to wait for until night
// 2026-12-09 (SP-02d). A Play on a song that already plays still names
// nothing, so its row shows the loop's flat beat.
const spotify = () => site({host: 'open.spotify.com', path: '/', videos: [{currentTime: 60, duration: 240}]});

// The keys of the Mini's table (tools/press_times.py), each on the page it
// was pressed on most this week.
const KEYS = [
  ['media:comments', tiktok, 'comments', {}],
  ['media:save', reels, 'save', {}],
  ['media:back', film, 'back', {seconds: 10}],
  ['media:forward', film, 'forward', {seconds: 10}],
  ['media:toggle', film, 'toggle', {}],
  ['media:forward music', spotify, 'forward', {seconds: 10}],
  ['media:play music', spotify, 'play', {}],
];

// The living room loop, fed the press the real media.js gave. Its page reads
// as it was before the press until LAND_MS, then as the press asked.
function room(call, verb, arg) {
  const b = Object.create(Browser.prototype);
  b.homeId = 'home';
  const before = call('status', {});
  let press = null, at = 0;
  b.active = async () => ({page: {id: 'tab'}, session: {send: async (_m, {expression}) => {
    if (!expression.includes('"status"')) { press = call(verb, arg); at = Date.now(); return {result: {value: press}}; }
    const landed = Date.now() - at >= LAND_MS;
    return {result: {value: landed && press.want ? {...before, ...press.want} : before}};
  }}});
  return {b, press: () => press};
}

const runs = Number(process.argv[2] || 20);
const rows = [];
for (const [name, make, verb, arg] of KEYS) {
  const ms = [];
  let ok = 0, want = null;
  for (let i = 0; i < runs; i++) {
    const r = room(make(), verb, arg);
    const t = performance.now();
    try { const got = await r.b.media(verb, arg); ok += got && got.ok !== false ? 1 : 0; } catch { /* counted as not ok */ }
    ms.push(performance.now() - t);
    want = r.press()?.want || null;
  }
  ms.sort((a, b) => a - b);
  rows.push({room: 'living', press: name, n: ms.length, median: Math.round(ms[Math.floor(ms.length / 2)]),
    p90: Math.round(ms[Math.min(ms.length - 1, Math.floor(ms.length * 0.9))]), ok, want});
}
console.log(JSON.stringify(rows));
