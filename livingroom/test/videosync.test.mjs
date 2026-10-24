import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { segmentPoints } from '../lightsync.mjs';

// tvos/videosync.js run against a pretend page: a video, and a canvas whose
// pixels are a picture given as a function of where in it (0..1 each way).
const SCRIPT = readFileSync(new URL('../../tvos/videosync.js', import.meta.url), 'utf8');
const STRIPS = JSON.parse(readFileSync(new URL('../../data/strips.json', import.meta.url), 'utf8')).strips;
const BEDROOM = {strips: [{name: 'RGBIC TV Backlight', points: segmentPoints(STRIPS['RGBIC TV Backlight'])}], lead_s: 0};

function page({picture = () => [0, 0, 0], video = {}, locked = false, size = [1920, 1080]} = {}) {
  const clock = {t: 1000};
  const v = {tagName: 'VIDEO', readyState: 4, videoWidth: 1920, videoHeight: 1080, paused: false,
    getBoundingClientRect: () => ({left: 0, top: 0, right: size[0], bottom: size[1], width: size[0], height: size[1]}), ...video};
  const canvas = {width: 0, height: 0, drawn: 0, getContext: () => g};
  const g = {
    drawImage(_, x, y, w, h) { canvas.drawn++; assert.equal(w, canvas.width); assert.equal(h, canvas.height); },
    getImageData(x, y, w, h) {
      if (locked) throw Object.assign(new Error('The operation is insecure.'), {name: 'SecurityError'});
      const data = new Uint8ClampedArray(w * h * 4);
      for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
        const [r, gg, b] = picture((i + 0.5) / w, (j + 0.5) / h);
        data.set([r, gg, b, 255], (j * w + i) * 4);
      }
      return {data};
    },
  };
  const document = {querySelectorAll: q => (q === 'video' && v ? [v] : []), createElement: () => canvas};
  const window = {innerWidth: 1920, innerHeight: 1080};
  const fn = new Function('document', 'window', 'performance', 'return (' + SCRIPT + ')')(document, window, {now: () => clock.t});
  return {call: (cfg = BEDROOM) => fn(cfg), clock, v, canvas, window};
}
const hex = s => s.match(/.{6}/g);
const rgb = h => [0, 2, 4].map(k => parseInt(h.slice(k, k + 2), 16));
// The bedroom strip: 2 up the right, 4 along the top, 2 down the left, 4 along the bottom.
const RIGHT = [0, 1], TOP = [2, 3, 4, 5], LEFT = [6, 7], BOTTOM = [8, 9, 10, 11];

test('Video sync: the top of the picture lights the top of the wall, the bottom the bottom', () => {
  const p = page({picture: (x, y) => (y < 0.5 ? [200, 0, 0] : [0, 0, 200])});
  const out = p.call();
  assert.equal(out.ok, true); assert.equal(out.state, 'playing'); assert.equal(out.send, true);
  const cols = hex(out.strips['RGBIC TV Backlight']);
  assert.equal(cols.length, 12);
  for (const i of TOP) assert.deepEqual(rgb(cols[i]), [200, 0, 0]);
  for (const i of BOTTOM) assert.deepEqual(rgb(cols[i]), [0, 0, 200]);
  // Up the right side from the bottom: blue low, red high.
  assert.deepEqual(rgb(cols[RIGHT[0]]), [0, 0, 200]);
  assert.deepEqual(rgb(cols[RIGHT[1]]), [200, 0, 0]);
  // Down the left side from the top: red high, blue low.
  assert.deepEqual(rgb(cols[LEFT[0]]), [200, 0, 0]);
  assert.deepEqual(rgb(cols[LEFT[1]]), [0, 0, 200]);
});

test('Video sync: left and right of the picture go to the left and right of the TV', () => {
  const p = page({picture: x => (x < 0.5 ? [0, 180, 0] : [180, 180, 0])});
  const cols = hex(p.call().strips['RGBIC TV Backlight']);
  // The top runs right to left: its first piece is on the right.
  assert.deepEqual(rgb(cols[TOP[0]]), [180, 180, 0]);
  assert.deepEqual(rgb(cols[TOP[3]]), [0, 180, 0]);
  for (const i of LEFT) assert.deepEqual(rgb(cols[i]), [0, 180, 0]);
  for (const i of RIGHT) assert.deepEqual(rgb(cols[i]), [180, 180, 0]);
});

test('Video sync: black bars in a wide film are left out', () => {
  // A 2.39:1 film inside a 16:9 picture: a bar of about 12% at top and bottom.
  const bar = (1 - (16 / 9) / 2.39) / 2;
  const p = page({picture: (x, y) => (y < bar || y > 1 - bar ? [0, 0, 0] : y < 0.5 ? [0, 160, 220] : [220, 120, 0])});
  let out;
  for (let i = 0; i < 3; i++) { out = p.call(); p.clock.t += 50; }
  const cols = hex(out.strips['RGBIC TV Backlight']);
  for (const i of TOP) assert.deepEqual(rgb(cols[i]), [0, 160, 220], 'the top wears the film, not the bar');
  for (const i of BOTTOM) assert.deepEqual(rgb(cols[i]), [220, 120, 0]);
});

test('Video sync: a dark sky over a bright ground is film, not a bar', () => {
  const p = page({picture: (x, y) => (y < 0.2 ? [0, 0, 0] : [240, 200, 120])});
  const cols = hex(p.call().strips['RGBIC TV Backlight']);
  for (const i of TOP) assert.ok(Math.max(...rgb(cols[i])) < 120, 'the top stays dark: ' + cols[i]);
  for (const i of BOTTOM) assert.ok(rgb(cols[i])[0] > 200);
});

test('Video sync: a dark scene that lasts a moment does not cut the picture', () => {
  let dark = false;
  const p = page({picture: (x, y) => (dark ? [0, 0, 0] : y < 0.5 ? [250, 0, 0] : [0, 250, 0])});
  p.call(); p.clock.t += 50;
  dark = true; p.call(); p.clock.t += 50;
  dark = false;
  const out = p.call();
  // The top still reads the very top of the picture, so it is pure red at once.
  for (const i of TOP) assert.equal(rgb(hex(out.strips['RGBIC TV Backlight'])[i])[1], 0);
});

test('Video sync: a protected video (Netflix) is never read', () => {
  const p = page({video: {mediaKeys: {}}});
  const out = p.call();
  assert.deepEqual(out, {ok: true, state: 'protected'});
  assert.equal(p.canvas.drawn, 0);
  assert.equal(page({video: {webkitKeys: {}}}).call().state, 'protected');
});

test('Video sync: a video the page may not read is said, not thrown', () => {
  const out = page({locked: true}).call();
  assert.deepEqual(out, {ok: true, state: 'locked'});
});

test('Video sync: no film, a small preview, or one with no picture yet is none', () => {
  assert.equal(page({video: {readyState: 1}}).call().state, 'none');
  assert.equal(page({size: [480, 270]}).call().state, 'none');    // a sixteenth of the window
  assert.equal(page({size: [960, 540]}).call().state, 'playing'); // a quarter
  const p = page(); p.v.videoWidth = 0;
  assert.equal(p.call().state, 'none');
});

test('Video sync: a portrait clip in a feed counts', () => {
  // TikTok: a 9:16 clip the full height of a 16:9 window covers about a third of it.
  const p = page({video: {videoWidth: 1080, videoHeight: 1920}, size: [608, 1080]});
  const out = p.call();
  assert.equal(out.state, 'playing');
  assert.equal(p.canvas.height, 36); assert.equal(p.canvas.width, 20);
});

test('Video sync: the strip trails the screen by lead_s', () => {
  let colour = [255, 0, 0];
  const p = page({picture: () => colour});
  const cfg = {...BEDROOM, lead_s: -0.4};
  assert.equal(p.call(cfg).send, false, 'nothing is old enough yet');
  p.clock.t += 200; colour = [0, 0, 255];
  assert.equal(p.call(cfg).send, false);
  p.clock.t += 200;
  const out = p.call(cfg);
  assert.equal(out.send, true);
  assert.deepEqual(rgb(hex(out.strips['RGBIC TV Backlight'])[0]), [255, 0, 0], 'the frame from 0.4 s ago');
});

test('Video sync: the same colours go again only once a second', () => {
  const p = page({picture: () => [10, 20, 30]});
  assert.equal(p.call().send, true);
  p.clock.t += 50; assert.equal(p.call().send, false);
  p.clock.t += 500; assert.equal(p.call().send, false);
  p.clock.t += 500; assert.equal(p.call().send, true);
});

test('Video sync: a sudden change glides in over about a tenth of a second', () => {
  let colour = [0, 0, 0];
  const p = page({picture: () => colour});
  p.call(); p.clock.t += 50; colour = [200, 200, 200];
  const mid = rgb(hex(p.call().strips['RGBIC TV Backlight'])[0])[0];
  assert.ok(mid > 40 && mid < 160, 'part way after 50 ms: ' + mid);
  p.clock.t += 500;
  assert.ok(rgb(hex(p.call().strips['RGBIC TV Backlight'])[0])[0] >= 198, 'there after half a second');
});

test('Video sync: colours come out a little stronger, never brighter', () => {
  const p = page({picture: () => [200, 150, 100]});
  const [r, g, b] = rgb(hex(p.call().strips['RGBIC TV Backlight'])[0]);
  assert.equal(r, 200, 'the brightest part stays');
  assert.ok(b < 100 && g < 150, `more colour: ${r} ${g} ${b}`);
  const grey = page({picture: () => [90, 90, 90]});
  assert.deepEqual(rgb(hex(grey.call().strips['RGBIC TV Backlight'])[0]), [90, 90, 90]);
});

test('Video sync: a full screen video counts whatever its box says', () => {
  const p = page({size: [10, 10]});
  assert.equal(p.call().state, 'none');
  const doc = {fullscreenElement: {contains: v => v === p.v}};
  // The page put the player in full screen: everything inside it covers the window.
  const fn = new Function('document', 'window', 'performance', 'return (' + SCRIPT + ')')(
    {querySelectorAll: () => [p.v], createElement: () => p.canvas, ...doc}, {innerWidth: 1920, innerHeight: 1080}, {now: () => 1});
  assert.equal(fn(BEDROOM).state, 'playing');
});

test('Video sync: no strip, or a broken page, is an answer and not a throw', () => {
  assert.equal(page().call({strips: []}).ok, false);
  const fn = new Function('document', 'window', 'performance', 'return (' + SCRIPT + ')')(
    {querySelectorAll() { throw new Error('gone'); }}, {}, {now: () => 1});
  assert.deepEqual(fn(BEDROOM), {ok: false, state: 'error', why: 'gone'});
});
