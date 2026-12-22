// What the five games share: the numbers, the drawing helpers, the sounds,
// and the runner that turns a game's rules into a screen on the TV.
//
// A game is a module with three parts (see tennis.js for the pattern):
//   create(opts)            the starting state, a plain object
//   step(state, dt, input)  the rules, one sixtieth of a second at a time
//   draw(g, state, view)    one picture of that state: the world in 3D
//                           (view.w3, see world.js and body.js) and the
//                           words over it on a 1920 by 1080 board (g)
// The rules never touch the page, so `node --test` plays whole matches with
// no browser (livingroom/test/games.test.mjs).
//
// A press from the phone arrives here as one key going down and up at once
// (browser.mjs, input). Nothing can be held, so every game is played with
// taps: `input.left` is true for the one step in which the tap arrived.

import { Scene, Renderer } from './world.js';
import { Sparks3 } from './body.js';

export const W = 1920, H = 1080, DT = 1 / 60;
export const KEYS = ['up', 'down', 'left', 'right', 'ok'];
export const TAU = Math.PI * 2;

export const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
export const lerp = (a, b, t) => a + (b - a) * t;
export const dist = (ax, ay, bx, by) => Math.hypot(bx - ax, by - ay);
export const sign = v => (v < 0 ? -1 : v > 0 ? 1 : 0);
// Moves `v` toward `to` by at most `by`.
export const approach = (v, to, by) => (v < to ? Math.min(to, v + by) : Math.max(to, v - by));
export const ease = {
  out: t => 1 - (1 - t) ** 3,
  in: t => t * t * t,
  inOut: t => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2),
  back: t => 1 + 2.70158 * (t - 1) ** 3 + 1.70158 * (t - 1) ** 2,
  elastic: t => (t === 0 || t === 1 ? t : 2 ** (-10 * t) * Math.sin((t * 10 - 0.75) * (TAU / 3)) + 1),
};

// The game's own dice. The number lives in the state (`s.seed`), so the same
// seed and the same presses always give the same match.
export function rnd(s) {
  let t = (s.seed = (s.seed + 0x6d2b79f5) | 0);
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
export const range = (s, lo, hi) => lo + rnd(s) * (hi - lo);
export const pick = (s, list) => list[Math.floor(rnd(s) * list.length)];
// Something the picture or the speaker should know about: a hit, a point.
export function emit(s, type, more) {
  if (s.events.length < 240) s.events.push({ type, ...more });
}

// ------------------------------------------------------------- drawing
export const FONT = '"Geist", system-ui, sans-serif';
export const DISPLAY = '"Anton", "Geist", sans-serif';

export function rr(g, x, y, w, h, r) {
  const k = Math.min(r, w / 2, h / 2);
  g.beginPath();
  g.moveTo(x + k, y);
  g.arcTo(x + w, y, x + w, y + h, k);
  g.arcTo(x + w, y + h, x, y + h, k);
  g.arcTo(x, y + h, x, y, k);
  g.arcTo(x, y, x + w, y, k);
  g.closePath();
}
export function label(g, text, x, y, size, color = '#fff', align = 'center', weight = 600, font = FONT) {
  g.font = `${weight} ${size}px ${font}`;
  g.textAlign = align;
  g.textBaseline = 'middle';
  g.fillStyle = color;
  g.fillText(text, x, y);
}
export const big = (g, text, x, y, size, color = '#fff', align = 'center') => label(g, text, x, y, size, color, align, 400, DISPLAY);
export function sky(g, stops, y0 = 0, y1 = H) {
  const fill = g.createLinearGradient(0, y0, 0, y1);
  stops.forEach((c, i) => fill.addColorStop(Array.isArray(c) ? c[0] : i / (stops.length - 1), Array.isArray(c) ? c[1] : c));
  g.fillStyle = fill;
  g.fillRect(0, y0, W, y1 - y0);
}
// A soft round light. One small picture is made for each colour and kept,
// because a blurred shadow drawn fresh every frame is what slows a TV down.
const glows = new Map();
export function glow(g, x, y, r, color, alpha = 1) {
  if (r <= 0 || alpha <= 0) return;
  let sprite = glows.get(color);
  if (!sprite) {
    sprite = g.canvas.ownerDocument.createElement('canvas');
    sprite.width = sprite.height = 128;
    const c = sprite.getContext('2d'), fill = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    fill.addColorStop(0, color);
    fill.addColorStop(1, 'rgba(0,0,0,0)');
    c.globalCompositeOperation = 'source-over';
    c.fillStyle = fill;
    c.globalAlpha = 1;
    c.fillRect(0, 0, 128, 128);
    // The colour fades to nothing, not to black.
    c.globalCompositeOperation = 'destination-in';
    const fade = c.createRadialGradient(64, 64, 0, 64, 64, 64);
    fade.addColorStop(0, 'rgba(0,0,0,1)');
    fade.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = fade;
    c.fillRect(0, 0, 128, 128);
    glows.set(color, sprite);
  }
  const was = g.globalAlpha;
  g.globalAlpha = was * alpha;
  g.drawImage(sprite, x - r, y - r, r * 2, r * 2);
  g.globalAlpha = was;
}
export function shadow(g, x, y, rx, ry, alpha = 0.3) {
  g.fillStyle = `rgba(0,0,0,${alpha})`;
  g.beginPath();
  g.ellipse(x, y, Math.max(0.1, rx), Math.max(0.1, ry), 0, 0, TAU);
  g.fill();
}
export function disc(g, x, y, r, color) {
  g.fillStyle = color;
  g.beginPath();
  g.arc(x, y, Math.max(0, r), 0, TAU);
  g.fill();
}
export function poly(g, points, color) {
  g.fillStyle = color;
  g.beginPath();
  points.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.closePath();
  g.fill();
}
export function line(g, x0, y0, x1, y1, color, width = 4) {
  g.strokeStyle = color;
  g.lineWidth = width;
  g.lineCap = 'round';
  g.beginPath();
  g.moveTo(x0, y0);
  g.lineTo(x1, y1);
  g.stroke();
}
// A bar that fills: health, power, a cooldown.
export function bar(g, x, y, w, h, share, color, back = 'rgba(0,0,0,.45)') {
  rr(g, x, y, w, h, h / 2);
  g.fillStyle = back;
  g.fill();
  const fill = clamp(share, 0, 1) * w;
  if (fill > 1) {
    rr(g, x, y, Math.max(h, fill), h, h / 2);
    g.fillStyle = color;
    g.fill();
  }
}
// One key of the remote, drawn: an arrow, or the word OK.
export function keycap(g, key, x, y, size = 44) {
  const wide = key === 'ok' || key === 'back' ? size * 1.7 : size;
  rr(g, x - wide / 2, y - size / 2, wide, size, size * 0.26);
  g.fillStyle = 'rgba(255,255,255,.14)';
  g.fill();
  g.strokeStyle = 'rgba(255,255,255,.5)';
  g.lineWidth = 2;
  g.stroke();
  if (key === 'ok' || key === 'back') return label(g, key === 'ok' ? 'OK' : 'Back', x, y + 1, size * 0.48, '#fff', 'center', 700), wide;
  const turn = { up: 0, right: 1, down: 2, left: 3 }[key] * (Math.PI / 2), a = size * 0.2;
  g.save();
  g.translate(x, y);
  g.rotate(turn);
  g.fillStyle = '#fff';
  g.beginPath();
  g.moveTo(0, -a);
  g.lineTo(a, a * 0.7);
  g.lineTo(-a, a * 0.7);
  g.closePath();
  g.fill();
  g.restore();
  return wide;
}
// The line of keys along the bottom: [['left right', 'Aim'], ['ok', 'Swing']].
export function legend(g, items, y = H - 58) {
  const size = 40, gap = 46, wide = k => (k === 'ok' || k === 'back' ? size * 1.7 : size);
  g.save();
  g.font = `600 30px ${FONT}`;
  const parts = items.map(([keys, text]) => {
    const caps = keys.split(' '), capsWide = caps.reduce((n, k) => n + wide(k) + 8, 0);
    return { caps, text, w: capsWide + 8 + g.measureText(text).width };
  });
  const total = parts.reduce((n, p) => n + p.w, 0) + gap * (parts.length - 1);
  let x = W / 2 - total / 2;
  rr(g, x - 32, y - 38, total + 64, 76, 38);
  g.fillStyle = 'rgba(8,10,20,.55)';
  g.fill();
  for (const p of parts) {
    let at = x;
    for (const k of p.caps) {
      keycap(g, k, at + wide(k) / 2, y, size);
      at += wide(k) + 8;
    }
    label(g, p.text, at + 8, y + 1, 30, 'rgba(255,255,255,.92)', 'left', 600);
    x += p.w + gap;
  }
  g.restore();
}

// Sparks, dust, confetti. They belong to the picture, never to the rules.
export class Particles {
  constructor(most = 700) {
    this.most = most;
    this.list = [];
  }
  add(p) {
    if (this.list.length >= this.most) this.list.shift();
    this.list.push({ vx: 0, vy: 0, life: 0.6, size: 6, color: '#fff', grav: 0, drag: 0, spin: 0, turn: 0, shape: 'dot', fade: true, shrink: true, glow: 0, ...p, age: 0 });
  }
  // A round burst of `n` pieces.
  burst(x, y, n, o = {}) {
    const { speed = 400, spread = TAU, angle = 0, colors = ['#fff'], jitter = 0.6, ...rest } = o;
    for (let i = 0; i < n; i++) {
      const a = angle + (Math.random() - 0.5) * spread, v = speed * (1 - jitter + Math.random() * jitter);
      this.add({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, color: colors[i % colors.length], turn: Math.random() * TAU, ...rest,
        life: (rest.life || 0.6) * (0.6 + Math.random() * 0.6), size: (rest.size || 6) * (0.6 + Math.random() * 0.8) });
    }
  }
  step(dt) {
    const keep = [];
    for (const p of this.list) {
      p.age += dt;
      if (p.age >= p.life) continue;
      p.vy += p.grav * dt;
      const d = Math.max(0, 1 - p.drag * dt);
      p.vx *= d;
      p.vy *= d;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.turn += p.spin * dt;
      keep.push(p);
    }
    this.list = keep;
  }
  draw(g) {
    for (const p of this.list) {
      const k = 1 - p.age / p.life, size = p.shrink ? p.size * (0.3 + 0.7 * k) : p.size;
      g.globalAlpha = p.fade ? Math.min(1, k * 1.6) : 1;
      if (p.glow) glow(g, p.x, p.y, size * p.glow, p.color, 0.5);
      g.fillStyle = p.color;
      if (p.shape === 'dot') {
        g.beginPath();
        g.arc(p.x, p.y, size / 2, 0, TAU);
        g.fill();
      } else if (p.shape === 'ring') {
        g.strokeStyle = p.color;
        g.lineWidth = Math.max(1, size * 0.12 * k);
        g.beginPath();
        g.arc(p.x, p.y, p.size * (1 - k) + 4, 0, TAU);
        g.stroke();
      } else {
        g.save();
        g.translate(p.x, p.y);
        g.rotate(p.turn);
        if (p.shape === 'streak') g.fillRect(-size * 1.6, -size * 0.14, size * 3.2, size * 0.28);
        else g.fillRect(-size / 2, -size * 0.3, size, size * 0.6);
        g.restore();
      }
    }
    g.globalAlpha = 1;
  }
}
export const CONFETTI = ['#ff5d73', '#ffd166', '#06d6a0', '#4cc9f0', '#b388ff', '#ffffff'];

// ------------------------------------------------------------- sound
// Every sound is made here from plain tones and noise, so no sound file is
// stored (the same way tvos/fx.js makes the airhorn).
let audio = null;
function voice() {
  if (audio || typeof AudioContext === 'undefined') return audio;
  try {
    audio = new AudioContext();
    audio.out = audio.createGain();
    audio.out.gain.value = 0.5;
    audio.out.connect(audio.destination);
  } catch { audio = null; }
  return audio;
}
function tone({ f = 440, to = f, d = 0.15, type = 'sine', v = 0.3, at = 0 }) {
  const a = voice();
  if (!a) return;
  const t = a.currentTime + at, o = a.createOscillator(), gain = a.createGain();
  o.type = type;
  o.frequency.setValueAtTime(f, t);
  o.frequency.exponentialRampToValueAtTime(Math.max(20, to), t + d);
  gain.gain.setValueAtTime(0.0001, t);
  gain.gain.exponentialRampToValueAtTime(v, t + 0.008);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + d);
  o.connect(gain).connect(a.out);
  o.start(t);
  o.stop(t + d + 0.02);
}
function hiss({ d = 0.2, v = 0.3, f = 1800, to = f, q = 0.8, at = 0, kind = 'bandpass' }) {
  const a = voice();
  if (!a) return;
  const t = a.currentTime + at, n = Math.ceil(a.sampleRate * d), buffer = a.createBuffer(1, n, a.sampleRate), data = buffer.getChannelData(0);
  for (let i = 0; i < n; i++) data[i] = Math.random() * 2 - 1;
  const src = a.createBufferSource(), filter = a.createBiquadFilter(), gain = a.createGain();
  src.buffer = buffer;
  filter.type = kind;
  filter.Q.value = q;
  filter.frequency.setValueAtTime(f, t);
  filter.frequency.exponentialRampToValueAtTime(Math.max(40, to), t + d);
  gain.gain.setValueAtTime(v, t);
  gain.gain.exponentialRampToValueAtTime(0.0001, t + d);
  src.connect(filter).connect(gain).connect(a.out);
  src.start(t);
}
const SOUNDS = {
  move: () => tone({ f: 520, to: 640, d: 0.05, type: 'triangle', v: 0.12 }),
  pick: () => { tone({ f: 660, d: 0.07, type: 'triangle', v: 0.2 }); tone({ f: 990, d: 0.12, type: 'triangle', v: 0.2, at: 0.06 }); },
  back: () => tone({ f: 420, to: 260, d: 0.12, type: 'triangle', v: 0.18 }),
  hit: () => { hiss({ d: 0.07, v: 0.5, f: 2600, to: 900 }); tone({ f: 220, to: 120, d: 0.09, type: 'square', v: 0.16 }); },
  smash: () => { hiss({ d: 0.16, v: 0.7, f: 3200, to: 500 }); tone({ f: 180, to: 60, d: 0.2, type: 'sawtooth', v: 0.3 }); },
  bounce: () => tone({ f: 300, to: 170, d: 0.09, type: 'sine', v: 0.3 }),
  thud: () => { tone({ f: 120, to: 50, d: 0.18, type: 'sine', v: 0.5 }); hiss({ d: 0.1, v: 0.2, f: 400, kind: 'lowpass' }); },
  swing: () => hiss({ d: 0.18, v: 0.3, f: 700, to: 2600, q: 1.4 }),
  whoosh: () => hiss({ d: 0.3, v: 0.25, f: 400, to: 1800, q: 1 }),
  jump: () => tone({ f: 300, to: 620, d: 0.14, type: 'square', v: 0.14 }),
  land: () => hiss({ d: 0.09, v: 0.3, f: 500, kind: 'lowpass' }),
  coin: () => { tone({ f: 988, d: 0.07, type: 'square', v: 0.14 }); tone({ f: 1319, d: 0.2, type: 'square', v: 0.14, at: 0.07 }); },
  zap: () => tone({ f: 900, to: 180, d: 0.16, type: 'sawtooth', v: 0.18 }),
  cast: () => { tone({ f: 500, to: 1200, d: 0.2, type: 'sine', v: 0.2 }); hiss({ d: 0.2, v: 0.12, f: 3000, to: 6000 }); },
  boom: () => { tone({ f: 140, to: 36, d: 0.5, type: 'sine', v: 0.7 }); hiss({ d: 0.45, v: 0.5, f: 900, to: 90, kind: 'lowpass' }); },
  splash: () => hiss({ d: 0.45, v: 0.4, f: 2400, to: 500, q: 0.6 }),
  roll: () => hiss({ d: 0.25, v: 0.12, f: 900, to: 500, kind: 'lowpass' }),
  cup: () => { tone({ f: 520, d: 0.07, type: 'sine', v: 0.3 }); tone({ f: 392, d: 0.12, type: 'sine', v: 0.3, at: 0.08 }); tone({ f: 784, d: 0.3, type: 'triangle', v: 0.25, at: 0.2 }); },
  grind: () => hiss({ d: 0.22, v: 0.22, f: 5200, to: 3600, q: 3 }),
  bail: () => { tone({ f: 260, to: 70, d: 0.4, type: 'sawtooth', v: 0.25 }); hiss({ d: 0.3, v: 0.3, f: 700, kind: 'lowpass' }); },
  point: () => [523, 659, 784].forEach((f, i) => tone({ f, d: 0.16, type: 'triangle', v: 0.22, at: i * 0.09 })),
  lost: () => [392, 330, 262].forEach((f, i) => tone({ f, d: 0.2, type: 'triangle', v: 0.2, at: i * 0.12 })),
  win: () => [523, 659, 784, 1047, 1319].forEach((f, i) => tone({ f, d: 0.3, type: 'triangle', v: 0.24, at: i * 0.11 })),
  lose: () => [440, 392, 330, 262, 196].forEach((f, i) => tone({ f, d: 0.34, type: 'triangle', v: 0.22, at: i * 0.16 })),
  horn: () => { tone({ f: 233, d: 0.5, type: 'sawtooth', v: 0.2 }); tone({ f: 349, d: 0.5, type: 'sawtooth', v: 0.16 }); },
  tick: () => tone({ f: 1200, d: 0.03, type: 'square', v: 0.08 }),
  crowd: () => hiss({ d: 1.2, v: 0.22, f: 1100, to: 1500, q: 0.4 }),
};
export const SOUND_NAMES = Object.keys(SOUNDS);
export function sound(name) {
  try { SOUNDS[name]?.(); } catch {}
}

// ------------------------------------------------------------- the world
// The 3D world sits on its own canvas under the board of words. `sc` is the
// frame a game describes, `fx` its sparks and broken pieces.
export function mount(canvas) {
  const sc = new Scene(), fx = new Sparks3();
  let paint = null, fixed = false;
  if (typeof document !== 'undefined' && canvas?.parentNode) {
    const el = document.createElement('canvas'), asked = new URLSearchParams(location.search).get('q');
    el.id = 'world';
    canvas.parentNode.insertBefore(el, canvas);
    fixed = asked !== null;
    paint = new Renderer(el, fixed ? Number(asked) | 0 : 2);
  }
  // A machine that cannot keep up gets a lighter picture: softer shadows,
  // then none. It is tried one level at a time. If the lighter picture is
  // no quicker, the screen itself is the slow part (a TV at 30 pictures a
  // second), so the full picture comes back and stays.
  let n = 0, sum = 0, wait = 90, tried = null;
  return {
    sc, fx,
    get quality() { return paint?.ok ? paint.quality : -1; },
    show(dt, shake = 0) {
      sc.env.jitter = shake > 0.5 ? [(Math.random() - 0.5) * shake, (Math.random() - 0.5) * shake] : null;
      paint?.render(sc, dt);
    },
    tones: () => paint?.tones() ?? 0,
    pace(gap) {
      // A wait of a quarter second is the page asleep, not a slow picture.
      if (fixed || !paint?.ok || gap > 250) return;
      if (wait > 0) return void wait--;
      sum += gap;
      if (++n < 120) return;
      const mean = sum / n;
      sum = n = 0;
      wait = 60;
      if (tried) {
        if (mean >= tried.mean * 0.85) { paint.setQuality(tried.q); fixed = true; }
        tried = null;
      } else if (mean > 21 && paint.quality > 0) {
        tried = { q: paint.quality, mean };
        paint.setQuality(paint.quality - 1);
      }
    },
  };
}

// ------------------------------------------------------------- the runner
const store = {
  get(key, fallback) { try { const v = JSON.parse(localStorage.getItem('jarvis.games.' + key)); return v ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem('jarvis.games.' + key, JSON.stringify(value)); } catch {} },
};
export const KEY_OF = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'ok', ' ': 'ok', Escape: 'back', Backspace: 'back' };

// Reads the taps for one step. Two taps of one key in one frame are two
// steps, so a quick double press is never one press.
export function takeTaps(queue) {
  const input = {};
  for (let i = 0; i < queue.length;) {
    if (input[queue[i]]) i++;
    else input[queue.splice(i, 1)[0]] = true;
  }
  return input;
}
// The options a title screen offers, as the plain object `create` takes.
export function optionsOf(game, picked = {}) {
  const out = {};
  for (const o of game.options || []) out[o.key] = clamp(Number.isInteger(picked[o.key]) ? picked[o.key] : o.start ?? 0, 0, o.values.length - 1);
  return out;
}

export function run(game, { canvas = document.getElementById('stage'), hub = '/games/' } = {}) {
  const g = canvas.getContext('2d');
  document.title = game.name;
  const query = new URLSearchParams(location.search);
  const fixedSeed = query.has('seed') ? Number(query.get('seed')) | 0 : null;
  const newSeed = () => fixedSeed ?? (Math.random() * 2 ** 31) | 0;
  let opts = optionsOf(game, store.get(game.id + '.opts', {}));
  let scene = 'title', state = null, demo = null, taps = [], row = (game.options || []).length, menu = 0, sceneAt = 0, clock = 0, last = 0, acc = 0, shake = 0, quiet = 0;
  const fx = new Particles(), party = new Particles(260), w3 = mount(canvas);
  const view = { t: 0, dt: 0, fx, w3, events: [], demo: false, shake(n) { shake = Math.max(shake, n); } };
  const rows = () => (game.options || []).length + 1;       // the options, then Play
  // One best score for each way to set the game up: a 3 hole round and a 9
  // hole round are not the same contest.
  const bestKey = () => game.id + '.best.' + (game.options || []).map(o => opts[o.key]).join('-');
  const go = to => { scene = to; sceneAt = clock; menu = 0; };
  const newDemo = () => { demo = game.create({ ...opts, seed: newSeed(), demo: true }); };
  const start = () => { state = game.create({ ...opts, seed: newSeed() }); fx.list = []; party.list = []; w3.fx.list = []; go('play'); };
  const leave = () => { sound('back'); location.replace(hub + '#' + game.id); };

  function press(key) {
    voice()?.resume?.();
    quiet = 0;
    if (scene === 'play') {
      if (key === 'back') { sound('back'); go('paused'); } else taps.push(key);
    } else if (scene === 'title') {
      const list = game.options || [];
      if (key === 'back') leave();
      else if (key === 'up' || key === 'down') { row = (row + (key === 'up' ? -1 : 1) + rows()) % rows(); sound('move'); }
      else if ((key === 'left' || key === 'right') && row < list.length) {
        const o = list[row];
        opts[o.key] = (opts[o.key] + (key === 'left' ? -1 : 1) + o.values.length) % o.values.length;
        store.set(game.id + '.opts', opts);
        sound('move');
        newDemo();
      } else if (key === 'ok') { sound('pick'); start(); }
    } else if (scene === 'paused') {
      if (key === 'back') { sound('move'); go('play'); }
      else if (key === 'up' || key === 'down') { menu = (menu + (key === 'up' ? -1 : 1) + 3) % 3; sound('move'); }
      else if (key === 'ok') { sound('pick'); if (menu === 0) go('play'); else if (menu === 1) start(); else leave(); }
    } else if (scene === 'over' && clock - sceneAt > 0.9) {
      if (key === 'back') leave();
      else if (key === 'left' || key === 'right' || key === 'up' || key === 'down') { menu = 1 - menu; sound('move'); }
      else if (key === 'ok') { sound('pick'); if (menu === 0) start(); else leave(); }
    }
  }
  addEventListener('keydown', e => {
    const key = KEY_OF[e.key];
    if (!key) return;
    e.preventDefault();
    press(key);
  });

  function stepPlay() {
    game.step(state, DT, takeTaps(taps));
    if (state.over && scene === 'play') {
      const best = store.get(bestKey(), null);
      if (typeof state.over.score === 'number' && (best === null || (game.lowWins ? state.over.score < best : state.over.score > best))) {
        store.set(bestKey(), state.over.score);
        state.over.best = true;
      }
      go('over');
      // A win, or a new best, is worth some paper in the air.
      if (state.over.win || state.over.best) for (let i = 0; i < 180; i++) party.add({ x: Math.random() * W, y: -30 - Math.random() * 500, vx: (Math.random() - 0.5) * 160, vy: 240 + Math.random() * 300, life: 4.5, size: 16, color: CONFETTI[i % CONFETTI.length], shape: 'chip', spin: (Math.random() - 0.5) * 12, grav: 90, fade: false, shrink: false });
    }
  }
  function stepDemo() {
    const input = {};
    for (const key of game.bot?.(demo) || []) input[key] = true;
    game.step(demo, DT, input);
    if (demo.over && (demo.overFor = (demo.overFor || 0) + DT) > 3) newDemo();
  }
  function tick(real) {
    clock += real;
    view.t = clock;
    view.dt = real;
    acc = Math.min(acc + real, DT * 5);
    while (acc >= DT) {
      acc -= DT;
      if (scene === 'title') stepDemo();
      else if (scene === 'play' || scene === 'over') { if (scene === 'play') stepPlay(); else game.step(state, DT, {}); }
    }
    // A game left alone for three minutes waits, the way a paused film does.
    if (scene === 'play' && (quiet += real) > 180) go('paused');
    fx.step(real);
    w3.fx.step(real);
    party.step(real);
    shake = Math.max(0, shake - real * 60);
  }

  function panel(title, sub, items) {
    const k = ease.out(clamp((clock - sceneAt) / 0.35, 0, 1));
    g.fillStyle = `rgba(6,8,18,${0.62 * k})`;
    g.fillRect(0, 0, W, H);
    g.save();
    g.globalAlpha = k;
    g.translate(0, (1 - k) * 40);
    big(g, title, W / 2, 400, 150);
    if (sub) label(g, sub, W / 2, 510, 44, 'rgba(255,255,255,.82)', 'center', 500);
    items.forEach((text, i) => {
      const wide = 400, x = W / 2 + (i - (items.length - 1) / 2) * (wide + 28) - wide / 2, y = 610, on = i === menu;
      rr(g, x, y, wide, 96, 48);
      g.fillStyle = on ? '#fff' : 'rgba(255,255,255,.12)';
      g.fill();
      label(g, text, x + wide / 2, y + 50, 38, on ? '#0a0c18' : 'rgba(255,255,255,.85)', 'center', 700);
    });
    g.restore();
  }
  function title() {
    const list = game.options || [], k = ease.out(clamp((clock - sceneAt) / 0.6, 0, 1));
    const veil = g.createLinearGradient(0, 0, 0, H);
    veil.addColorStop(0, 'rgba(6,8,18,.74)');
    veil.addColorStop(0.5, 'rgba(6,8,18,.62)');
    veil.addColorStop(1, 'rgba(6,8,18,.88)');
    g.fillStyle = veil;
    g.fillRect(0, 0, W, H);
    g.save();
    g.globalAlpha = k;
    big(g, game.name.toUpperCase(), W / 2, 330 - (1 - k) * 30, 260);
    if (game.tagline) label(g, game.tagline, W / 2, 484, 40, 'rgba(255,255,255,.78)', 'center', 500);
    let y = 590;
    list.forEach((o, i) => {
      const on = row === i;
      // A dark plate first: the game plays on behind these words.
      rr(g, W / 2 - 380, y - 44, 760, 88, 44);
      g.fillStyle = 'rgba(8,10,22,.72)';
      g.fill();
      g.fillStyle = on ? 'rgba(255,255,255,.2)' : 'rgba(255,255,255,.06)';
      g.fill();
      if (on) { g.strokeStyle = 'rgba(255,255,255,.7)'; g.lineWidth = 3; g.stroke(); }
      label(g, o.label, W / 2 - 330, y + 2, 34, 'rgba(255,255,255,.8)', 'left', 500);
      label(g, o.values[opts[o.key]], W / 2 + 250, y + 2, 36, '#fff', 'right', 700);
      if (on) { keycap(g, 'left', W / 2 + 60, y, 36); keycap(g, 'right', W / 2 + 320, y, 36); }
      y += 104;
    });
    const on = row === list.length, pulse = on ? 1 + Math.sin(clock * 4) * 0.015 : 1;
    g.translate(W / 2, y + 16);
    g.scale(pulse, pulse);
    rr(g, -200, -52, 400, 104, 52);
    g.fillStyle = on ? '#fff' : 'rgba(255,255,255,.14)';
    g.fill();
    label(g, 'Play', 0, 2, 44, on ? '#0a0c18' : '#fff', 'center', 700);
    g.restore();
    const best = store.get(bestKey(), null);
    if (best !== null && game.bestLabel) label(g, game.bestLabel(best), W / 2, 96, 32, 'rgba(255,255,255,.7)', 'center', 600);
    legend(g, [['up down', 'Choose'], ...(list.length ? [['left right', 'Change']] : []), ['ok', 'Play'], ['back', 'Games']]);
  }
  function render() {
    const s = scene === 'title' ? demo : state;
    const events = s.events;
    s.events = [];
    view.events = events;
    view.demo = scene === 'title';
    if (scene !== 'title') for (const e of events) if (e.sfx) sound(e.sfx);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.clearRect(0, 0, W, H);
    g.save();
    game.draw(g, s, view);
    g.restore();
    // A hit shakes the world, and the words over it stay still to be read.
    w3.show(view.dt, shake);
    if (scene === 'over') party.draw(g);
    if (scene === 'title') title();
    else if (scene === 'paused') panel('Paused', '', ['Resume', 'Restart', 'Games']);
    else if (scene === 'over') {
      const o = state.over, k = clamp((clock - sceneAt - 0.5) / 0.4, 0, 1);
      if (k > 0) {
        g.save();
        g.globalAlpha = k;
        panel(o.title, (o.sub || '') + (o.best ? '   New best' : ''), ['Play again', 'Games']);
        g.restore();
      }
    }
  }
  // `watch` is the checks' stopwatch: while it is set, the practice player
  // plays in real time and every frame's cost is written down.
  let watch = null;
  function frame(now) {
    const real = clamp((now - last) / 1000, 0, 0.1), gap = now - last;
    last = now;
    const t0 = performance.now();
    if (watch && scene === 'play') for (const key of game.bot?.(state) || []) taps.push(key);
    tick(real);
    render();
    w3.pace(gap);
    // What is up, written where a check with no way into the page can read
    // it: the screen, and whether the page may play sound.
    const look = 'is-' + scene + (audio && audio.state === 'running' ? ' loud' : '');
    if (canvas.className !== look) canvas.className = look;
    if (watch) {
      watch.work.push(performance.now() - t0);
      watch.gaps.push(gap);
      if (now >= watch.until) { watch.done(watch); watch = null; }
    }
    requestAnimationFrame(frame);
  }

  newDemo();
  if (query.has('start')) start();
  // For the checks (tools/games_e2e.mjs): read the game, press a key, and
  // run the clock forward faster than a person can wait.
  window.jarvisGame = {
    id: game.id,
    get scene() { return scene; },
    // Whether the page may play sound: "running" once a key has been pressed.
    get sound() { return audio ? audio.state : 'none'; },
    state: () => (game.peek ? game.peek(scene === 'title' ? demo : state) : null),
    raw: () => (scene === 'title' ? demo : state),
    press,
    advance(seconds, bot = false) {
      const n = Math.round(seconds / DT);
      for (let i = 0; i < n; i++) {
        // Only the last moments leave sparks in the picture, as they would live.
        const now = scene === 'title' ? demo : state;
        if (now && i < n - 20) now.events.length = 0;
        if (scene === 'title') stepDemo();
        else if (scene === 'play') {
          if (bot) for (const key of game.bot?.(state) || []) taps.push(key);
          stepPlay();
        } else if (scene === 'over') game.step(state, DT, {});
        if ((i & 1) === 0) { clock += DT * 2; fx.step(DT * 2); w3.fx.step(DT * 2); }
      }
      view.t = clock;
      view.dt = DT;
      render();
      return scene;
    },
    // How many different colours the world's picture holds, read in the
    // moment it is painted: a check that something is on the screen.
    tones() { render(); return w3.tones(); },
    get quality() { return w3.quality; },
    // The game played in real time for `seconds` by its practice player:
    // how long the page worked on each frame, and how long the screen
    // waited between two frames. A wait far over 16.7 ms is a picture the
    // TV did not get.
    watch(seconds = 8) {
      return new Promise(done => {
        watch = { work: [], gaps: [], until: performance.now() + seconds * 1000, done: w => {
          const gaps = w.gaps.slice(2), sum = list => list.reduce((a, b) => a + b, 0);
          done({ frames: gaps.length, work: +(sum(w.work) / w.work.length).toFixed(2), workWorst: +Math.max(...w.work).toFixed(1),
            gap: +(sum(gaps) / gaps.length).toFixed(1), gapWorst: +Math.max(...gaps).toFixed(1), late: gaps.filter(g => g > 34).length, scene });
        } };
      });
    },
    // How long one frame of rules and picture takes, in milliseconds: the
    // average and the slowest of `frames`. A TV shows a new picture every
    // 16.7 ms (33 ms on a slow link), so this must stay far under that.
    bench(frames = 600) {
      let worst = 0;
      const t0 = performance.now();
      for (let i = 0; i < frames && scene === 'play'; i++) {
        const f0 = performance.now();
        for (const key of game.bot?.(state) || []) taps.push(key);
        stepPlay();
        clock += DT;
        view.t = clock;
        view.dt = DT;
        fx.step(DT);
        w3.fx.step(DT);
        render();
        worst = Math.max(worst, performance.now() - f0);
      }
      return { mean: +((performance.now() - t0) / frames).toFixed(3), worst: +worst.toFixed(2), sparks: fx.list.length };
    },
  };
  requestAnimationFrame(now => { last = now; requestAnimationFrame(frame); });
}
