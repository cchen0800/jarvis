// Skate, played with taps.
//
// The skater rolls to the right by itself through Los Angeles at sunset.
// Every trick is one tap:
//   up      an ollie (a jump). In the air: a 360 Flip
//   left    in the air: a Kickflip
//   right   in the air: a Heelflip
//   down    in the air: a Pop Shove-it. On the ground: a Manual
//   OK      in the air, at a rail or a ledge: a grind. On the ground: a push
// On a rail the arrows change the grind (left a Boardslide, right a
// Nosegrind, down a 5-0), and OK or up comes off it.
//
// Tricks done one after the other make a combo. Its points are multiplied
// by how many different tricks are in it, so a mixed line beats one trick
// done ten times. Rolling flat for a moment banks the combo. A bail loses it.
//
// Distances are pixels of the 1920 by 1080 board. x runs along the street.
// z is height: 0 is the street at the start, and stairs take it lower.
import { W, DT, TAU, clamp, lerp, approach, ease, rnd, range, pick, emit, disc, rr, label, big, bar, legend } from './kit.js';
import { Builder, extrude, lathe, rgb, add as vadd, sub, mulS, norm, mix3, makeMesh } from './world.js';
import { three, human, pose as joints, skin, Ragdoll, BONES, glide, spring } from './body.js';

// The jump. An ollie stays up for 0.9 seconds and peaks 182 pixels high.
export const GRAV = 1800, OLLIE = 810, POP = 560, KICK = 960, KICK_BIG = 1080;
// How fast the street goes by at the start, for Chill, Normal and Fast. It
// grows by up to 40 percent as the run goes on. A push adds 16 percent.
export const PACE = [500, 620, 760], PUSH = 1.16;
const GROW = 0.4, GROW_OVER = 60000, PUSH_T = 1.6;
// HALF: half the width of the skater against a cone. SOFT: how far the
// wheels may dip into the top of one. EDGE: how far they may dip into the
// ends of a gap or a stair set.
export const HALF = 30, SOFT = 8, EDGE = 12;
// GRACE: how long the skater may roll flat before the combo is banked.
// DONE: a flip this far round at the landing still counts.
export const GRACE = 0.4, MANUAL_T = 2.2, DONE = 0.85, RUN_T = 90, LIVES = 3;
const BAIL_T = 1.5, SAFE_T = 1, SWITCH = 0.3, OK_T = 0.5, SLOW_AT = 3000;
// The flips: which arrow, how long the board takes to come round, the points.
export const TRICKS = {
  left: { name: 'Kickflip', time: 0.4, pts: 100 },
  right: { name: 'Heelflip', time: 0.4, pts: 110 },
  down: { name: 'Pop Shove-it', time: 0.34, pts: 90 },
  up: { name: '360 Flip', time: 0.58, pts: 260 },
};
// The grinds: points for locking in, then points for each second.
export const GRINDS = {
  ok: { name: '50-50', pts: 60, rate: 200 },
  left: { name: 'Boardslide', pts: 80, rate: 240 },
  down: { name: '5-0', pts: 100, rate: 280 },
  right: { name: 'Nosegrind', pts: 110, rate: 300 },
};
export const RANKS = [[60000, 'Legend'], [25000, 'Pro'], [8000, 'Am']];
// Things to jump: how wide and how tall.
const BLOCKS = { cone: [44, 62], hydrant: [40, 70], bin: [58, 86], barrier: [90, 68], cones: [124, 62] };
// Things to grind: how high the top is.
const TOPS = { curb: 22, bench: 50, ledge: 54, bar: 64, handrail: 62 };
const RISE = 16, RUN = 36;

// How long a jump lasts when the landing is `drop` lower than the take-off.
export const hang = (drop = 0, vz = OLLIE) => (vz + Math.sqrt(vz * vz + 2 * GRAV * drop)) / GRAV;
// How long an ollie stays higher than `h`.
const above = h => (2 * Math.sqrt(Math.max(0, OLLIE * OLLIE - 2 * GRAV * h))) / GRAV;
export const pace = (s, x) => PACE[s.speed] * (1 + GROW * (1 - Math.exp(-Math.max(0, x) / GROW_OVER)));
// What ends a run of tricks when the skater touches it.
export const isHazard = p => p.kind === 'block' || p.kind === 'stairs' || p.kind === 'rough';
const fmt = n => Math.round(n).toLocaleString('en-US');

export function create(opts = {}) {
  const s = {
    seed: (opts.seed ?? 1) | 0, t: 0, events: [], demo: Boolean(opts.demo),
    mode: clamp(opts.mode ?? 0, 0, 1), speed: clamp(opts.speed ?? 1, 0, 2),
    time: RUN_T, lives: LIVES, bails: 0, score: 0, bestCombo: 0, ended: -1, slow: 0, over: null,
    combo: [], live: -1, rate: 0, idle: 0, slowed: false, pop: null, banked: null,
    street: [], base: 0, gen: { x: 1500, land: 0, level: 0, low: 0, n: 0, id: 1, last: '' },
    sk: {
      x: 0, z: 0, vz: 0, v: 0, mode: 'roll', airT: 0, landT: 9, from: 'ollie', trick: null, next: null, flips: 0, hops: 0,
      rail: 0, stance: 'ok', stanceT: 0, used: [], buzz: 0, manual: 0, manualUsed: false, push: 0, pushT: 9, load: false,
      safe: 0, bailT: 0, bailV: 0, why: '', up: 0, ok: 0, down: 0,
    },
  };
  s.sk.v = pace(s, 0);
  build(s, 4000);
  return s;
}

// ------------------------------------------------------------- the street
// The street is a list of pieces, laid ahead of the skater from the seed:
//   block    a cone, a hydrant, a bin: jump it
//   rail     a kerb, a ledge, a bench, a bar: grind it, or roll past it
//   rough    grass or gravel across the path: jump it
//   stairs   a stair set going down: jump it
//   bank     a slope back up to the level of the start
//   kicker   a ramp that throws the skater high
// Only the builder rolls the dice of the rules, so one seed is one street,
// whatever the player does.
export function build(s, upTo) {
  let grew = false;
  while (s.gen.x < upTo) { addSet(s); grew = true; }
  if (grew) s.street.sort((a, b) => a.x0 - b.x0 || a.id - b.id);
}
function addSet(s) {
  const gen = s.gen, hard = clamp(gen.x / 45000, 0, 1), v = pace(s, gen.x), fast = v * PUSH, lv = gen.level;
  const put = p => { p.id = gen.id++; s.street.push(p); return p; };
  let kind;
  if (gen.n < 3) kind = ['block', 'curb', 'block'][gen.n];
  else if (lv < 0 && (gen.low >= 2 || rnd(s) < 0.35)) kind = 'bank';
  else {
    const odds = [['block', 24], ['cones', 4 + 8 * hard], ['curb', 9], ['ledge', 12], ['bench', 8], ['bar', 10], ['rough', 9 + 5 * hard],
      ['roughbar', 3 + 5 * hard], ['stairs', lv === 0 ? 9 : 0], ['kicker', gen.last === 'kicker' ? 0 : 9]];
    let roll = rnd(s) * odds.reduce((n, o) => n + o[1], 0);
    kind = odds.find(o => (roll -= o[1]) < 0)?.[0] || 'block';
  }
  const hazard = ['block', 'cones', 'rough', 'roughbar', 'stairs'].includes(kind);
  // Room first. A thing to jump never comes sooner than three quarters of
  // a second after the latest place the skater could have landed.
  let x = gen.x + fast * range(s, lerp(0.55, 0.4, hard), lerp(1.1, 0.75, hard));
  x = Math.round(Math.max(x, gen.land + fast * (hazard ? range(s, lerp(1.0, 0.75, hard), lerp(1.5, 1.05, hard)) : 0.25)));
  const lands = at => { gen.land = Math.max(gen.land, at + 20); };
  if (kind === 'block' || kind === 'cones') {
    let look = kind === 'cones' ? 'cones' : pick(s, ['cone', 'cone', 'hydrant', 'bin', 'barrier']);
    // Too wide to clear with time to spare at this speed: one cone instead.
    if (above(BLOCKS[look][1] - SOFT) - (2 * HALF + BLOCKS[look][0]) / v < 0.4) look = 'cone';
    const [w, h] = BLOCKS[look];
    put({ kind: 'block', look, x0: x, x1: x + w, w, h, base: lv });
    gen.x = x + w;
    lands(x + fast * hang());
  } else if (kind === 'curb' || kind === 'ledge' || kind === 'bench' || kind === 'bar') {
    const len = Math.round(kind === 'curb' ? range(s, 620, 1100) : kind === 'ledge' ? range(s, 420, 760) : kind === 'bar' ? range(s, 380, 700) : 250);
    put({ kind: 'rail', look: kind, x0: x, x1: x + len, y0: lv + TOPS[kind], y1: lv + TOPS[kind], round: kind === 'bar' });
    gen.x = x + len;
    lands(x + len + fast * hang(TOPS[kind]));
  } else if (kind === 'rough' || kind === 'roughbar') {
    const wide = Math.round(clamp(v * range(s, 0.2, 0.36), 130, 320));
    if (kind === 'roughbar') x += 170;
    put({ kind: 'rough', look: pick(s, ['grass', 'grass', 'gravel']), x0: x, x1: x + wide, base: lv });
    gen.x = x + wide;
    lands(x + EDGE + fast * hang());
    if (kind === 'roughbar') {
      // A bar across the gap: grind it over, or jump the gap beside it.
      put({ kind: 'rail', look: 'bar', x0: x - 170, x1: x + wide + 150, y0: lv + TOPS.bar, y1: lv + TOPS.bar, round: true });
      gen.x = x + wide + 150;
      lands(gen.x + fast * hang(TOPS.bar));
    }
  } else if (kind === 'stairs') {
    const steps = 5 + Math.floor(rnd(s) * 3), to = lv - steps * RISE, end = x + steps * RUN;
    put({ kind: 'stairs', x0: x, x1: end, from: lv, to, steps });
    gen.x = end;
    lands(x + EDGE + fast * hang(steps * RISE));
    if (rnd(s) < 0.75) {
      // The handrail runs down beside the steps.
      const slope = RISE / RUN;
      put({ kind: 'rail', look: 'handrail', x0: x - 24, x1: end + 44, y0: lv + TOPS.handrail + 24 * slope, y1: to + TOPS.handrail - 44 * slope, round: true });
      gen.x = end + 44;
      lands(gen.x + fast * hang(TOPS.handrail));
    }
    gen.level = to;
    gen.low = 0;
  } else if (kind === 'bank') {
    const end = x + Math.round(-lv * 5.2);
    put({ kind: 'bank', x0: x, x1: end, from: lv, to: 0 });
    gen.x = end;
    gen.level = 0;
    lands(end);
  } else {
    put({ kind: 'kicker', x0: x, x1: x + 190, from: lv, to: lv, h: 64 });
    gen.x = x + 190;
    lands(gen.x + fast * hang(64, KICK_BIG));
  }
  if (gen.level < 0) gen.low++;
  gen.last = kind;
  gen.n++;
}
// How high the ground is at x. Stairs count as a slope here: the skater
// who touches them bails, and then slides down them.
export function floor(s, x, plain = false) {
  let level = s.base;
  for (const p of s.street) {
    if (p.to === undefined) continue;
    if (x < p.x0) break;
    if (x <= p.x1) {
      const k = (x - p.x0) / (p.x1 - p.x0);
      // `plain` leaves the kickers out: the level the camera follows.
      return p.kind === 'kicker' ? p.from + (plain ? 0 : p.h * k) : lerp(p.from, p.to, k);
    }
    level = p.to;
  }
  return level;
}
const topAt = (p, x) => lerp(p.y0, p.y1, clamp((x - p.x0) / (p.x1 - p.x0), 0, 1));
// The gap or the stair set under x, if the wheels would touch it there.
function zoneAt(s, x) {
  for (const p of s.street) {
    if (p.x0 > x) break;
    if ((p.kind === 'stairs' || p.kind === 'rough') && x > p.x0 + EDGE && x < p.x1 - EDGE) return p;
  }
  return null;
}
// The rail the skater could lock onto now. The reach is wide on purpose.
function railNear(s) {
  const k = s.sk;
  for (const p of s.street) {
    if (p.x0 - 16 > k.x) break;
    if (p.kind !== 'rail' || k.x > p.x1 - 50) continue;
    const top = topAt(p, k.x);
    if (k.z >= top - 34 && k.z <= top + 150) return p;
  }
  return null;
}
const onKicker = s => s.street.some(p => p.kind === 'kicker' && s.sk.x >= p.x0 && s.sk.x <= p.x1);
// How long until the wheels touch down, from where the skater is now.
export function airLeft(s) {
  const k = s.sk;
  let x = k.x, z = k.z, vz = k.vz, t = 0;
  while (t < 3) {
    vz -= GRAV * DT;
    x += k.v * DT;
    z += vz * DT;
    t += DT;
    if (z <= floor(s, x)) break;
  }
  return t;
}

// ------------------------------------------------------------- the score
// The multiplier: how many different tricks are in the combo.
export const times = s => new Set(s.combo.map(c => c.name)).size;
export const value = s => Math.round(s.combo.reduce((n, c) => n + c.pts, 0)) * times(s);
// One more trick in the combo. The same trick again is worth less each time.
function add(s, name, pts) {
  const again = s.combo.filter(c => c.name === name).length, worth = [1, 0.75, 0.5, 0.25][Math.min(3, again)];
  s.combo.push({ name, pts: pts * worth, worth });
  s.pop = { name, at: s.t };
  s.idle = 0;
  emit(s, 'trick', { name, n: times(s) });
  return s.combo.length - 1;
}
function bank(s) {
  if (!s.combo.length) return;
  const pts = value(s), n = times(s);
  s.score += pts;
  s.bestCombo = Math.max(s.bestCombo, pts);
  s.banked = { pts, n, at: s.t };
  s.combo = [];
  s.live = -1;
  s.slowed = false;
  emit(s, 'bank', { pts, n, sfx: pts >= SLOW_AT ? 'cup' : pts >= 800 ? 'point' : 'coin' });
}
function finish(s) {
  bank(s);
  const rank = RANKS.find(r => s.score >= r[0]), am = RANKS[RANKS.length - 1][0];
  s.over = { win: Boolean(rank), title: rank ? rank[1] : fmt(s.score), sub: rank ? fmt(s.score) + ' points' : 'Am at ' + fmt(am), score: s.score };
  emit(s, 'over', { sfx: rank ? 'win' : 'lose' });
}

// ------------------------------------------------------------- the skater
// Nothing can hurt the skater for a moment after a bail, or once the run
// is over.
const safe = s => s.sk.safe > 0 || s.ended >= 0 || Boolean(s.over);
function ollie(s, vz = OLLIE, from = 'ollie') {
  const k = s.sk;
  if (k.manual > 0) { k.manual = 0; s.live = -1; }
  Object.assign(k, { mode: 'air', vz, airT: 0, from, trick: null, next: null, flips: 0, hops: 0, up: 0, down: 0, ok: 0, load: false, rail: 0, manualUsed: false });
  s.idle = 0;
  emit(s, 'ollie', { from, sfx: from === 'kicker' ? 'whoosh' : from === 'rail' && vz < OLLIE ? 'tick' : 'hit' });
}
function flip(s, key) {
  const k = s.sk, tr = TRICKS[key], busy = k.trick ? TRICKS[k.trick.key].time - k.trick.t : 0;
  // Up or down too late for the flip to come round is a tap for the
  // ground: it waits, and is an ollie or a manual on landing.
  if (key === 'up' || key === 'down') {
    const left = airLeft(s);
    if (left < busy + tr.time * DONE + DT) { k[key] = left + 0.1; return; }
  }
  if (k.trick) { k.next = key; return; }
  k.trick = { key, t: 0 };
  emit(s, 'flip', { key, sfx: 'swing' });
}
// A second flip, tapped while the first was still turning. It starts only
// if there is air left for it, so a key held too long is not a bail.
function follow(s, key) {
  if (airLeft(s) >= TRICKS[key].time * DONE + DT) flip(s, key);
}
// The board came all the way round.
function done(s, more = true) {
  const k = s.sk, tr = TRICKS[k.trick.key], next = more ? k.next : null;
  k.trick = null;
  k.next = null;
  k.flips++;
  add(s, tr.name, tr.pts);
  if (next) follow(s, next);
}
function manual(s) {
  const k = s.sk;
  if (k.manual > 0 || k.manualUsed) return;
  k.manual = MANUAL_T;
  k.manualUsed = true;
  k.down = 0;
  s.live = add(s, 'Manual', 40);
  s.rate = 120;
  emit(s, 'manual', { sfx: 'tick' });
}
function lock(s, p) {
  const k = s.sk;
  Object.assign(k, { mode: 'grind', rail: p.id, vz: 0, z: topAt(p, k.x), stance: 'ok', stanceT: 0, used: ['ok'], buzz: 0.2, ok: 0, up: 0, down: 0, next: null });
  s.live = add(s, GRINDS.ok.name, GRINDS.ok.pts);
  s.rate = GRINDS.ok.rate * (p.round ? 1.25 : 1);
  emit(s, 'lock', { sfx: 'grind' });
}
// A new grind on the same rail. Each one counts once for each rail.
function stance(s, key) {
  const k = s.sk, p = s.street.find(q => q.id === k.rail);
  if (k.stance === key || k.used.includes(key) || k.stanceT < SWITCH) return;
  k.stance = key;
  k.stanceT = 0;
  k.used.push(key);
  s.live = add(s, GRINDS[key].name, GRINDS[key].pts);
  s.rate = GRINDS[key].rate * (p?.round ? 1.25 : 1);
  emit(s, 'lock', { sfx: 'tick' });
}
function leave(s, vz) {
  const k = s.sk, p = s.street.find(q => q.id === k.rail);
  s.live = -1;
  // A rail that runs downhill sends the skater off it a little downhill.
  ollie(s, vz + (p ? ((p.y1 - p.y0) / (p.x1 - p.x0)) * k.v * 0.5 : 0), 'rail');
}
function push(s) {
  const k = s.sk;
  if (k.manual > 0 || k.pushT < 0.5) return;
  k.push = PUSH_T;
  k.pushT = 0;
  emit(s, 'push', { sfx: 'roll' });
}
function bail(s, why, piece) {
  const k = s.sk, lost = value(s);
  if (piece) piece.hit = true;
  s.combo = [];
  s.live = -1;
  s.idle = 0;
  s.slowed = false;
  s.bails++;
  if (s.mode === 1) s.lives--;
  Object.assign(k, { mode: 'bail', bailT: 0, bailV: k.v, why, trick: null, next: null, manual: 0, push: 0, up: 0, ok: 0, down: 0, rail: 0, load: false, vz: Math.max(k.vz, 260) });
  emit(s, 'bail', { why, lost, sfx: 'bail' });
}

function taps(s, input) {
  const k = s.sk;
  if (k.mode === 'bail') return;
  if (input.up) {
    if (k.mode === 'air') flip(s, 'up');
    else if (k.mode === 'grind') leave(s, OLLIE);
    // On a kicker the tap loads the board, and the lip throws it higher.
    else if (onKicker(s)) { if (!k.load) emit(s, 'load', { sfx: 'tick' }); k.load = true; }
    else ollie(s);
  }
  if (input.down) {
    if (k.mode === 'air') flip(s, 'down');
    else if (k.mode === 'grind') stance(s, 'down');
    else manual(s);
  }
  for (const key of ['left', 'right']) {
    if (!input[key]) continue;
    if (k.mode === 'air') flip(s, key);
    else if (k.mode === 'grind') stance(s, key);
  }
  if (input.ok) {
    if (k.mode === 'air') k.ok = OK_T;
    else if (k.mode === 'grind') leave(s, POP);
    else push(s);
  }
}
function roll(s, dt) {
  const k = s.sk, was = k.z;
  k.x += k.v * dt;
  const f = floor(s, k.x);
  // The ground fell away: this is the lip of a kicker.
  if (f < was - 24) return ollie(s, k.load ? KICK_BIG : KICK, 'kicker');
  k.z = f;
  if (!safe(s) && zoneAt(s, k.x)) return bail(s, 'zone');
  if (k.manual > 0) {
    if ((k.manual -= dt) <= 0) { k.manual = 0; s.live = -1; }
  } else if (s.combo.length && (s.idle += dt) >= GRACE) bank(s);
}
function fly(s, dt) {
  const k = s.sk;
  k.airT += dt;
  k.vz -= GRAV * dt;
  k.x += k.v * dt;
  k.z += k.vz * dt;
  if (k.trick && (k.trick.t += dt) >= TRICKS[k.trick.key].time) done(s);
  if (k.ok > 0) {
    const p = railNear(s);
    if (p) {
      // A board still turning cannot land on a rail.
      if (k.trick && k.trick.t < TRICKS[k.trick.key].time * DONE) return bail(s, 'trick');
      if (k.trick) done(s, false);
      return lock(s, p);
    }
  }
  const f = floor(s, k.x);
  if (k.z <= f) land(s, f);
}
function land(s, f) {
  const k = s.sk, hard = -k.vz;
  k.z = f;
  if (!safe(s) && zoneAt(s, k.x)) return bail(s, 'zone');
  if (k.trick) {
    if (k.trick.t < TRICKS[k.trick.key].time * DONE) return bail(s, 'trick');
    done(s, false);
  }
  if (k.hops && !k.flips) add(s, 'Ollie', 50);
  Object.assign(k, { mode: 'roll', vz: 0, landT: 0, next: null, ok: 0, manualUsed: false });
  s.idle = 0;
  emit(s, 'land', { hard, sfx: hard > 900 ? 'thud' : 'land' });
  // A big combo lands in slow motion for a moment.
  if (value(s) >= SLOW_AT && !s.slowed) { s.slow = 0.3; s.slowed = true; }
  if (s.ended >= 0 || s.over) return;
  if (k.up > 0) ollie(s);
  else if (k.down > 0) manual(s);
}
function slide(s, dt) {
  const k = s.sk, p = s.street.find(q => q.id === k.rail);
  if (!p) return leave(s, 0);
  k.x += k.v * dt;
  k.stanceT += dt;
  k.z = topAt(p, k.x);
  if ((k.buzz -= dt) <= 0) { k.buzz = 0.2; emit(s, 'scrape', { sfx: 'grind' }); }
  if (k.x >= p.x1) leave(s, POP);
}
function tumble(s, dt) {
  const k = s.sk;
  k.bailT += dt;
  k.x += k.v * dt;
  k.vz -= GRAV * dt;
  const f = floor(s, k.x);
  k.z = Math.max(f, k.z + k.vz * dt);
  if (k.z === f) k.vz = 0;
  if (s.over) return;
  if (s.mode === 1 && s.lives <= 0) { if (k.bailT >= 1.1) finish(s); return; }
  if (k.bailT >= BAIL_T) {
    Object.assign(k, { mode: 'roll', z: f, vz: 0, safe: SAFE_T, landT: 9, manualUsed: false });
    emit(s, 'up', { sfx: 'roll' });
  }
}
// Cones and the like: a hit, or the credit for clearing one.
function touch(s) {
  const k = s.sk, free = safe(s);
  for (const p of s.street) {
    if (p.x0 > k.x + HALF) break;
    if (p.done) continue;
    if (p.kind === 'block') {
      if (k.x - HALF > p.x1) { p.done = true; if (k.mode !== 'roll' && !free) k.hops++; }
      else if (!free && k.x + HALF > p.x0 && k.z < p.base + p.h - SOFT) return bail(s, 'block', p);
    } else if ((p.kind === 'stairs' || p.kind === 'rough') && k.x > p.x1 - EDGE) {
      p.done = true;
      if (k.mode !== 'roll' && !free) add(s, p.kind === 'stairs' ? 'Stair Set' : 'Gap', p.kind === 'stairs' ? 150 : 120);
    }
  }
}
// The moment of safety after a bail does not end with a cone in the way.
function crowded(s) {
  const k = s.sk, far = k.x + pace(s, k.x) * PUSH * 0.9;
  return s.street.some(p => isHazard(p) && !p.done && p.x1 > k.x - HALF - 4 && p.x0 < far);
}

export function step(s, dt, input) {
  if (s.slow > 0) { s.slow -= dt; dt *= 0.45; }
  s.t += dt;
  const k = s.sk;
  build(s, k.x + 2600);
  k.landT += dt;
  k.pushT += dt;
  k.push = Math.max(0, k.push - dt);
  for (const key of ['up', 'down', 'ok']) k[key] = Math.max(0, k[key] - dt);
  if (k.safe > 0 && (k.safe -= dt) <= 0) k.safe = crowded(s) ? 0.05 : 0;
  if (!s.over && s.ended < 0) taps(s, input || {});

  if (k.mode === 'bail' || s.over) k.v = approach(k.v, 0, ((k.mode === 'bail' ? k.bailV : 520) / 0.8) * dt);
  else k.v = approach(k.v, pace(s, k.x) * (1 + (PUSH - 1) * Math.min(1, k.push / 0.8)), 1100 * dt);
  if (s.live >= 0 && s.combo[s.live] && k.mode !== 'bail') s.combo[s.live].pts += s.rate * s.combo[s.live].worth * dt;
  if (k.mode === 'roll') roll(s, dt);
  else if (k.mode === 'air') fly(s, dt);
  else if (k.mode === 'grind') slide(s, dt);
  else tumble(s, dt);
  if (k.mode !== 'bail') touch(s);

  // What is behind the skater is forgotten. A stair set that goes leaves
  // its lower level behind as the level of the street.
  if (s.street.length && s.street[0].x1 < k.x - 1200) {
    s.street = s.street.filter(p => {
      if (p.x1 >= k.x - 1200) return true;
      if (p.to !== undefined) s.base = p.to;
      return false;
    });
  }
  if (s.over) return;
  if (s.mode === 0 && s.ended < 0) {
    const was = Math.ceil(s.time);
    s.time = Math.max(0, s.time - dt);
    if (s.time > 0 && s.time <= 5 && Math.ceil(s.time) < was) emit(s, 'count', { sfx: 'tick' });
    if (s.time <= 0) {
      // Time is up. The trick in hand may still land, and then it counts.
      s.ended = 0;
      if (k.manual > 0) { k.manual = 0; s.live = -1; }
      emit(s, 'time', { sfx: 'horn' });
    }
  }
  if (s.ended >= 0) {
    s.ended += dt;
    if ((k.mode === 'roll' && (!s.combo.length || s.idle >= GRACE)) || s.ended > 6) finish(s);
  }
}

// Sets the skater down at x, rolling, with nothing in hand. For the checks.
export function warp(s, x) {
  build(s, x + 2600);
  for (const p of s.street) if (p.x1 < x - HALF) p.done = true;
  Object.assign(s.sk, { x, z: floor(s, x), vz: 0, v: pace(s, x), mode: 'roll', landT: 9, pushT: 9, trick: null, next: null, manual: 0, manualUsed: false, push: 0, safe: 0, up: 0, ok: 0, down: 0, rail: 0, load: false });
  s.combo = [];
  s.live = -1;
  s.idle = 0;
  return s;
}

// A practice skater, for the title screen and for the checks. It has the
// same taps a person has. `skill` runs from 0 (sloppy) to 1 (sure): a sure
// skater times the jump well, adds flips that fit the air, and grinds.
export function makeBot(skill = 0.85) {
  const sure = clamp(skill, 0, 1), slip = lerp(0.2, 0.025, sure), lapse = lerp(0.25, 0.012, sure), care = lerp(-0.12, 0.05, sure);
  const FLIPS = ['left', 'right', 'down'];
  return s => {
    const k = s.sk, out = [];
    if (s.over || s.ended >= 0 || k.mode === 'bail') return out;
    const b = (s.bot ??= { seed: s.seed ^ 0x5ca7e, id: 0, jx: 0, go: false, jumped: false, grind: 0, keys: [], wait: 0, out: false, turns: [], tap: 0, free: 2, landed: true, kick: 0 });
    const r = () => rnd(b), v = Math.max(240, k.v), T = hang();
    if (k.mode === 'roll') {
      let haz = null, rail = null;
      for (const p of s.street) {
        if (!haz && isHazard(p) && !p.done && p.x1 > k.x) haz = p;
        if (!rail && p.kind === 'rail' && p.x0 - 20 > k.x) rail = p;
      }
      let first = rail && (!haz || rail.x0 - 80 <= haz.x0) ? rail : haz;
      if (first && b.id !== first.id) {
        // A new thing ahead: decide once what to do about it.
        Object.assign(b, { id: first.id, go: false, jumped: false, grind: 0, keys: [], out: false, turns: [], wait: 0.03 + r() * 0.1 });
        const under = first.kind === 'rail' && haz && haz.x0 < first.x1 ? haz : null;
        if (first.kind === 'rail' && r() < 0.4 + 0.6 * sure) {
          const early = !under && r() < sure * 0.5;
          b.grind = first.id;
          b.go = true;
          b.jx = first.x0 - v * (early ? 0.52 : 0.2) + (r() + r() - 1) * slip * v * 0.5;
          if (under) b.jx = Math.min(b.jx, under.x0 - v * 0.12);
          if (early) b.keys = [pick(b, FLIPS)];
          for (const key of ['left', 'down', 'right']) if (r() < sure * 0.7) b.turns.push(key);
          b.out = !under || first.x1 > under.x1 + 100 ? r() < sure : false;
        } else {
          if (first.kind === 'rail') first = under;
          if (first && r() >= lapse) {
            b.go = true;
            if (first.kind === 'block') b.jx = (first.x0 + first.x1) / 2 - (v * T) / 2;
            else b.jx = (first.x0 + EDGE + Math.max(first.x0 - v * 0.5, first.x1 - EDGE - v * hang(first.kind === 'stairs' ? first.from - first.to : 0))) / 2;
            b.jx += (r() + r() - 1) * slip * v;
            if (r() < 0.2 + 0.75 * sure) b.keys = [first.kind === 'stairs' && r() < 0.5 ? 'up' : pick(b, FLIPS)];
          }
        }
      }
      if (onKicker(s)) {
        if (!b.kick) {
          b.kick = 1;
          if (r() < 0.3 + 0.7 * sure) { out.push('up'); b.keys = r() < sure ? ['up', pick(b, FLIPS)] : [pick(b, FLIPS)]; b.wait = 0.05; }
        }
      } else b.kick = 0;
      if (b.go && !b.jumped && first && k.x >= b.jx) { b.jumped = true; out.push('up'); }
      else if (!b.landed) {
        // Just down: a manual holds the combo as far as the next thing.
        b.landed = true;
        const next = first ? first.x0 - k.x : 9e9;
        if (s.combo.length && !k.manualUsed && next > v * 0.5 && next < v * 2 && r() < sure * 0.8) out.push('down');
      } else if (s.t >= b.free) {
        // Open road: a flip on the flat.
        b.free = s.t + 0.8 + r() * 1.2;
        const next = first ? (b.go && !b.jumped ? b.jx : first.x0) - k.x : 9e9;
        if (next > v * (T + 0.5) && !onKicker(s) && r() < 0.15 + 0.5 * sure) { out.push('up'); b.keys = [pick(b, FLIPS)]; b.wait = 0.04 + r() * 0.1; }
      }
      return out;
    }
    b.landed = false;
    if (k.mode === 'air') {
      if (b.keys.length && !k.trick && k.airT >= b.wait) {
        // Enough air left for the flip? A sloppy skater does not look.
        const key = b.keys.shift();
        if (airLeft(s) >= TRICKS[key].time * DONE + care + (key === 'up' ? 0.06 : 0)) out.push(key);
        else b.keys = [];
      } else if (b.grind && !k.trick && !b.keys.length && s.t >= b.tap) {
        const p = s.street.find(q => q.id === b.grind);
        if (p && k.x >= p.x0 - 16 - v * 0.05) { out.push('ok'); b.tap = s.t + 0.25; }
      }
    } else if (k.mode === 'grind') {
      const p = s.street.find(q => q.id === k.rail);
      b.grind = 0;
      if (b.turns.length && k.stanceT >= SWITCH + 0.06 && s.t >= b.tap) { out.push(b.turns.shift()); b.tap = s.t + 0.1; }
      else if (b.out && p && k.x >= p.x1 - v * 0.06) { b.out = false; out.push('up'); b.keys = [pick(b, FLIPS)]; b.wait = 0.05 + r() * 0.08; }
    }
    return out;
  };
}

export const peek = s => ({
  t: +s.t.toFixed(3), dist: Math.round(s.sk.x), speed: Math.round(s.sk.v), score: s.score, combo: { n: s.combo.length, times: times(s), points: value(s) },
  lives: s.lives, timeLeft: +s.time.toFixed(2), bails: s.bails, air: s.sk.mode === 'air', grinding: s.sk.mode === 'grind', bailing: s.sk.mode === 'bail',
  manual: s.sk.manual > 0, safe: s.sk.safe > 0, z: Math.round(s.sk.z),
  trick: s.sk.trick ? TRICKS[s.sk.trick.key].name : s.sk.mode === 'grind' ? GRINDS[s.sk.stance].name : s.sk.manual > 0 ? 'Manual' : null, over: s.over,
});

// ------------------------------------------------------------- the picture
// The street is a real place now (world.js): a wide pavement in Los Angeles
// with the sun going down at the far end of the road. The rules above still
// count in pixels, and U turns a pixel into metres: 100 pixels are 1 metre,
// so the skater is 1.8 metres tall and a cone is 62 centimetres.
// x runs along the street, y is height, and z is depth: the skater rides
// the line z = 0 and the road is at -z. The camera rides low and close
// behind him, a little to the +z side, and looks down the street the way a
// filmer on a second board would.
const U = 0.01;
// The pavement he rides runs from BACK (the kerb at the road) to FRONT
// (the wall on the near side). PIECE is how long one stretch of the
// town beside the road is. LAMP is the gap between street lamps.
const BACK = -1.7, FRONT = 7, PIECE = 48, LAMP = 24;
const DUSK = {
  sky: ['#24347e', '#ffa468', '#4a2a55'], sun: [0.765, 0.123, -0.632], sunColor: '#ffb070', sunPower: 4.2, sunDisc: 0.45, clouds: 0.34,
  skyLight: '#a9a0b4', groundLight: '#8a6468', fog: 0.0042, fogColor: '#eba286', bloom: 0.9, exposure: 1, vignette: 0.85, far: 900,
};
const COL = { skin: '#f3c9a4', tee: '#fbf4e6', pants: '#e3a93f', shoe: '#231531', hat: '#e8443b', band: '#c4322f', grip: '#241a38', wood: '#f0cf9c', under: '#ff4f7a', wheel: '#fff3d4' };
const LOOK = { skin: COL.skin, shirt: COL.tee, pants: COL.pants, shoes: COL.shoe, hair: '#3a2418' };
const PAVE = { gloss: 0.04, fx: 2, p: 3 }, ROAD = { gloss: 0.3, fx: 2, p: 5 }, STEEL = { gloss: 0.9, glow: 0.12 };
const mem = new WeakMap();
const ease2 = k => k * k * (3 - 2 * k);
const any = list => list[Math.floor(Math.random() * list.length)];

// ------------------------------------------------------------- shapes made once
const CONE = lathe([[0.2, 0.03], [0.135, 0.05], [0.04, 0.6], [0, 0.62]], 12), BAND = lathe([[0.113, 0.2], [0.081, 0.4]], 12);
const HYDRANT = lathe([[0.17, 0], [0.17, 0.07], [0.12, 0.09], [0.12, 0.5], [0.155, 0.52], [0.155, 0.56], [0.12, 0.6], [0.07, 0.67], [0.035, 0.7], [0, 0.7]], 12);
// A ramp one metre long, one high and one deep: the kicker.
const WEDGE = extrude([[0, 0], [1, 0], [1, 1]], 1);
// One end of the deck, seen from above: it starts square and ends round.
const TIP = (() => {
  const pts = [[0, -0.135], [0.07, -0.135]];
  for (let i = 1; i < 8; i++) { const a = -Math.PI / 2 + (Math.PI * i) / 8; pts.push([0.07 + Math.cos(a) * 0.135, Math.sin(a) * 0.135]); }
  pts.push([0.07, 0.135], [0, 0.135]);
  return extrude(pts, 1);
})();
// Five letters made of little lamps, for the sign on the taco truck.
const LETTERS = { T: '111010010010010', A: '010101111101101', C: '111100100100111', O: '111101101101111', S: '111100111001111' };

// ------------------------------------------------------------- the far things
// The hills behind the town, with the white sign and the observatory, and
// the towers of downtown. Each is made once. They stand so far away that
// they hardly move, and each one comes round again after HILLS or CITY metres.
const HILLS = 900, CITY = 640;
let hills = null, city = null;
function buildHills() {
  const b = new Builder(), dice = { seed: 1977 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo);
  const ridge = (parts, base) => x => base + parts.reduce((n, [amp, turns, at]) => n + amp * Math.sin((TAU * turns * x) / HILLS + at), 0);
  // A ridge is a wall with a wavy top, pale at the foot where the haze lies.
  const wall = (top, z, c0, c1) => {
    const n = 150, a = rgb(c0), c = rgb(c1), P = [], N = [], C = [], I = [];
    for (let i = 0; i <= n; i++) {
      const x = (i / n) * HILLS;
      P.push(x, top(x), z, x, -6, z);
      N.push(0, 0.3, 0.95, 0, 0.3, 0.95);
      C.push(a[0], a[1], a[2], 0, c[0], c[1], c[2], 0);
    }
    for (let i = 0; i < n; i++) { const q = i * 2; I.push(q, q + 1, q + 3, q, q + 3, q + 2); }
    b.mesh(makeMesh(P, N, I, C));
  };
  const back = ridge([[13, 2, 0.3], [7, 5, 1.7], [3, 11, 0.4]], 50), front = ridge([[11, 3, 2.1], [6, 7, 0.9], [2.4, 17, 2.8]], 36);
  wall(back, -45, '#6f3a7c', '#b0627c');
  wall(front, 0, '#4f2a6a', '#8a4a72');
  // The observatory on the far ridge: a long white house and three domes.
  const dome = HILLS * 0.7, dy = back(dome);
  b.box(dome, dy + 1.4, -44, 19, 3, 2, '#fff0e2', 0.25);
  for (const [ox, rad] of [[0, 3.2], [-7.6, 1.9], [7.6, 1.9]]) b.ball(dome + ox, dy + 2.8, -44, rad, '#fff0e2', 0.25);
  // The white letters of the sign, too small to read, in a row on the slope.
  let low = 1e9;
  for (let x = HILLS * 0.325; x < HILLS * 0.39; x += 4) low = Math.min(low, front(x));
  for (let i = 0; i < 9; i++) b.box(HILLS * 0.33 + i * 5.6, low - 6 + r(-0.5, 0.5), 1, 3.6, 5.4, 0.6, '#fff6ea', 0.35);
  // Three radio masts.
  for (const k of [0.117, 0.127, 0.138]) { const x = HILLS * k; b.rod(x, front(x) - 1, 0, x, front(x) + r(9, 16), 0, 0.3, '#3a1d50'); }
  return b.done();
}
function buildCity() {
  const b = new Builder(), dice = { seed: 2049 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo), INK = '#4a2468';
  const tower = (x, w, h, crown, z) => {
    b.box(x, h / 2, z, w, h, 9, INK);
    if (crown === 1) b.box(x, h + 1.3, z, w * 0.6, 2.6, 6, INK);
    else if (crown === 2) { b.box(x, h + 1, z, w * 0.4, 2, 5, INK); b.rod(x, h + 2, z, x, h + 9, z, 0.25, INK); }
    else if (crown === 3) b.ball(x, h, z, w / 2, INK, 0, w * 0.4, 4);
    else if (crown === 4) b.push().move(x - w / 2, h, z).size(w, 3.6, 9).mesh(WEDGE, INK).pop();
    else if (crown === 5) { b.box(x, h + 0.8, z, w - 2, 1.6, 7, INK); b.box(x, h + 2.4, z, w - 4.6, 1.6, 6, INK); b.box(x, h + 4.6, z, 2, 2.8, 2, INK); }
    // The side the sun is on, and the lit windows.
    if (h > 18) b.box(x + w / 2 - 0.3, h / 2, z + 4.6, 0.6, h, 0.1, '#ffb084', 0.45);
    for (let wx = x - w / 2 + 1.2; wx < x + w / 2 - 1; wx += 1.7) for (let wy = 3; wy < h - 1.5; wy += 2.4) if (rnd(dice) < 0.14) b.box(wx, wy, z + 4.6, 0.75, 1.1, 0.1, '#ffdea0', 1.5);
  };
  // A low row from end to end, then the tall ones gathered round the middle.
  for (let x = 0; x < CITY;) { const w = Math.min(CITY - x, r(9, 21)); b.box(x + w / 2, 3, 6, w + 0.2, r(7, 15), 8, INK); x += w; }
  for (let i = 0; i < 22; i++) {
    const off = (rnd(dice) + rnd(dice) + rnd(dice) - 1.5) * 86, w = r(7.6, 14.5);
    tower(CITY / 2 + off, w, (21 + 41 * Math.exp(-((off / 50) ** 2))) * r(0.6, 1), Math.floor(r(0, 6)), r(-8, 0));
  }
  return b.done();
}

// ------------------------------------------------------------- the town beside the road
// A car, standing on its wheels at the pen's place, nose toward +x. `on`
// lights its lamps. It is drawn by the street pieces (parked) and by the
// frame (traffic), so it takes any pen.
function car(p, kind, color, on = false) {
  const [len, tall, c0, c1] = kind === 'van' ? [5, 2.1, -2.3, 1.9] : kind === 'truck' ? [5.4, 1.75, 0.2, 1.6] : [4.4, 1.42, -1.35, 0.75];
  const low = tall * 0.54, wide = 1.8, paint = { gloss: 0.75 };
  p.block(0, 0.26 + low / 2, 0, len, low, wide, color, paint);
  p.block((c0 + c1) / 2, 0.2 + low + (tall - low) / 2, 0, c1 - c0, tall - low + 0.12, wide - 0.16, color, paint);
  // The glass holds the colour of the sky.
  for (const side of [-1, 1]) p.box((c0 + c1) / 2, 0.24 + low + (tall - low) * 0.48, side * (wide / 2 - 0.07), (c1 - c0) * 0.8, (tall - low) * 0.56, 0.03, '#ffb98a', { glow: 0.3, gloss: 1 });
  for (const [x, turn] of [[c1 - 0.02, 1], [c0 + 0.02, -1]]) p.box(x, 0.24 + low + (tall - low) * 0.48, 0, 0.03, (tall - low) * 0.56, wide - 0.5, '#ffb98a', { glow: 0.2 * turn + 0.3, gloss: 1 });
  for (const x of [-len * 0.31, len * 0.31]) for (const side of [-1, 1]) {
    p.rod(x, 0.33, side * (wide / 2 - 0.24), x, 0.33, side * (wide / 2 + 0.01), 0.33, '#160a27');
    p.rod(x, 0.33, side * (wide / 2 - 0.02), x, 0.33, side * (wide / 2 + 0.025), 0.15, '#8a7096');
  }
  for (const side of [-1, 1]) {
    p.box(len / 2, 0.3 + low * 0.55, side * 0.62, 0.06, 0.14, 0.3, '#ffe9b0', on ? 5 : 0.5);
    p.box(-len / 2, 0.3 + low * 0.6, side * 0.62, 0.06, 0.13, 0.3, '#ff5d5d', on ? 2.6 : 0.5);
  }
}
const CARS = ['#3d7890', '#9a86a6', '#9b4458', '#b98a3c', '#6a5aa0', '#d8d0c8', '#2f3a5a'];
// A fan palm: a thin trunk that leans, and a head of leaves that hang.
function palm(b, dice, x, z, tall, lean, size) {
  const r = (lo, hi) => lo + rnd(dice) * (hi - lo);
  let px = x, py = -0.2;
  for (let i = 1; i <= 4; i++) {
    const k = i / 4, nx = x + lean * k * k, ny = tall * k;
    b.rod(px, py, z, nx, ny, z, 0.21 - 0.09 * k, i % 2 ? '#4e3346' : '#44293e');
    px = nx; py = ny;
  }
  b.ball(px, tall - 0.55, z, 0.42, '#6a4a3c', 0, 0.75, 0.42);
  // Each leaf is three pieces, and each piece hangs a little more.
  for (let n = 0; n < 22; n++) {
    const len = (size * r(0.8, 1.25)) / 3, droop = r(0.32, 0.6), tone = n % 3 ? '#2c4a3a' : '#3a5c3c';
    b.push().move(px, tall, z).turnY((n / 22) * TAU + r(-0.15, 0.15)).turnZ(r(-0.35, 0.95));
    for (const wide of [0.5, 0.38, 0.2]) {
      b.box(len / 2, 0, 0, len * 1.04, 0.04, wide, tone);
      b.move(len, 0, 0).turnZ(-droop);
    }
    b.pop();
  }
}
const TOWN = ['#5a3468', '#6b3a62', '#4a2c66', '#74486a', '#3f2a5c', '#63406e'];
// One stretch of the town, PIECE metres of it, as one shape. The same
// number always gives the same stretch. It holds only what the rules do not
// touch: the far side of the road, the palms, the lamps, the houses.
function* buildNear(n) {
  const b = new Builder(), dice = { seed: (n * 7477 + 911) | 0 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo), x0 = n * PIECE;
  yield;
  // The near side of the pavement: a long wall with painted panels, a
  yield;
  // planter at its foot, palms, and blocks of flats behind it. Their fronts
  yield;
  // face the low sun.
  b.box(x0 + PIECE / 2, 0.1, FRONT + 0.25, PIECE, 6.4, 0.5, '#57465a');
  b.box(x0 + PIECE / 2, 3.34, FRONT + 0.2, PIECE, 0.1, 0.62, '#8a6a72');
  for (let x = 0; x < PIECE; x += 4.8) b.box(x0 + x, 0.1, FRONT - 0.03, 0.32, 6.5, 0.12, '#463850');
  for (let x = 2.4, i = 0; x < PIECE; x += 9.6, i++) {
    if (r(0, 1) < 0.35) continue;
    const w = r(2.6, 4.2), tone = pick(dice, ['#a8402f', '#2d5a6c', '#a87a2a', '#b05452', '#47826f', '#b8b0a2']);
    b.box(x0 + x, 1.75, FRONT - 0.02, w, r(1.5, 2.6), 0.05, tone, 0.06);
    if (r(0, 1) < 0.6) b.ball(x0 + x + r(-0.8, 0.8), 1.8, FRONT - 0.05, r(0.4, 0.8), pick(dice, ['#c4b8a0', '#40195a', '#c49a2a']), 0.08, r(0.4, 0.8), 0.03);
  }
  b.box(x0 + PIECE / 2, -1.2, FRONT - 0.55, PIECE, 3.2, 0.9, '#6e5c66');
  for (let i = 0; i < 16; i++) b.ball(x0 + r(0, PIECE), 0.42, FRONT - 0.55, r(0.3, 0.6), i % 2 ? '#3a5a40' : '#4a6a3c', 0, r(0.25, 0.5), 0.4);
  for (const x of [r(4, 14), r(26, 40)]) palm(b, dice, x0 + x, FRONT + 1.6, r(8, 13), r(-1.4, 1.4), r(2.1, 2.8));
  for (let x = 0; x < PIECE;) {
    const w = Math.min(PIECE - x, r(9, 16)), h = r(7, 15), z = FRONT + 4 + r(0, 3), tone = pick(dice, ['#7c5a62', '#6e5068', '#86665e', '#644a66', '#7a5c58']), mid = x0 + x + w / 2;
    b.box(mid, h / 2, z + 6, w - 0.6, h, 12, tone);
    b.box(mid, h + 0.2, z + 6, w - 0.2, 0.4, 12.4, '#7a4a6c');
    for (let wy = 4.6; wy < h - 1.2; wy += 2.7) {
      b.box(mid, wy - 0.75, z - 0.35, w - 1.6, 0.1, 0.8, '#7a4a6c');
      for (let wx = x0 + x + 1.5; wx < x0 + x + w - 1.6; wx += 2.2) {
        const lit = rnd(dice) < 0.3;
        b.box(wx, wy, z - 0.03, 1.1, 1.4, 0.06, lit ? '#ffd696' : '#4a2c5c', lit ? 1.6 : 0);
      }
    }
    x += w;
    yield;
  }
  return b.done();
}
function* buildPiece(n) {
  const b = new Builder(), dice = { seed: (n * 9973 + 4421) | 0 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo), x0 = n * PIECE;
  yield;
  // Paint on the road: two yellow lines down the middle, white dashes, a bike lane.
  for (const z of [-8.3, -8.05]) b.box(x0 + PIECE / 2, -0.115, z, PIECE, 0.012, 0.1, '#d9a23a', 0.08);
  for (let x = 1.5; x < PIECE; x += 6) b.box(x0 + x, -0.115, -11.2, 2.4, 0.012, 0.1, '#e8dcd8', 0.06);
  b.box(x0 + PIECE / 2, -0.115, -4.3, PIECE, 0.012, 0.1, '#e8dcd8', 0.06);
  yield;
  // The kerb of the far pavement, and the wall behind it with its hedge.
  b.box(x0 + PIECE / 2, -0.04, -13.45, PIECE, 0.16, 0.16, '#b98aa0');
  b.box(x0 + PIECE / 2, 0.75, -16.5, PIECE, 1.5, 0.3, '#3a2156');
  b.box(x0 + PIECE / 2, 1.52, -16.5, PIECE, 0.06, 0.36, '#ffaa78', 0.3);
  for (let x = 0; x < PIECE; x += 3.2) b.box(x0 + x + 0.1, 0.83, -16.42, 0.2, 1.66, 0.4, '#2c1549');
  for (let i = 0; i < 11; i++) b.ball(x0 + r(0, PIECE), 1.55, -17.2, r(0.8, 1.6), i % 2 ? '#2a4a40' : '#243c48', 0, r(0.35, 0.8), 0.8);

  yield;
  // What stands at the far kerb: parked cars, and sometimes a taco truck.
  let truck = -1;
  if (n % 2 && r(0, 1) < 0.55) truck = Math.floor(r(0, 5));
  for (let slot = 0; slot < 7; slot++) {
    const x = x0 + 3.5 + slot * 6.6;
    if (slot === truck || slot === truck + 1) continue;
    if (r(0, 1) < 0.5) continue;
    b.push().move(x, -0.12, -12.35).turnY(r(0, 1) < 0.5 ? Math.PI : 0);
    car(b, pick(dice, ['car', 'car', 'car', 'van', 'truck']), pick(dice, CARS));
    b.pop();
  }
  if (truck >= 0) {
    b.push().move(x0 + 3.5 + truck * 6.6 + 3.3, -0.12, -12.4);
    b.block(0, 1.7, 0, 6.4, 2.6, 2.2, '#ab9bb2', { gloss: 0.4 });
    b.box(0, 1.25, 1.12, 6.4, 0.34, 0.04, '#e3563f');
    b.box(-0.6, 2.05, 1.12, 3, 1.05, 0.05, '#ffe7a8', 2.2);
    b.push().move(-0.6, 2.7, 1.1).turnX(0.5).box(0, 0, 0.45, 3.5, 0.06, 0.9, '#e3563f').pop();
    b.box(2.5, 2.1, 1.12, 1.1, 0.9, 0.04, '#ffb98a', 0.4);
    for (const x of [-2.2, 2.2]) b.rod(x, 0.42, 0.75, x, 0.42, 1.14, 0.42, '#160a27');
    b.box(-0.6, 3.35, 0.4, 2.7, 0.7, 0.14, '#1d0f36');
    [...'TACOS'].forEach((ch, i) => {
      for (let q = 0; q < 15; q++) if (LETTERS[ch][q] === '1') b.box(-1.62 + i * 0.5 + (q % 3) * 0.11, 3.57 - Math.floor(q / 3) * 0.11, 0.48, 0.1, 0.1, 0.03, '#ffd98c', 3);
    });
    b.pop();
  }
  yield;
  // The bus stop: two posts, a roof, a bench and a lit panel.
  if (r(0, 1) < 0.55) {
    b.push().move(x0 + r(6, PIECE - 8), 0.04, -15.2);
    for (const x of [-1.1, 1.1]) b.box(x, 1.25, -0.5, 0.08, 2.5, 0.08, '#1d0f36');
    b.box(0, 2.54, -0.2, 2.6, 0.1, 1.3, '#1d0f36');
    b.box(0, 1.4, -0.56, 2.1, 1.7, 0.03, '#6a4a7c', 0.15);
    b.box(0, 0.46, -0.2, 1.5, 0.08, 0.4, '#2a183f');
    for (const x of [-0.6, 0.6]) b.box(x, 0.22, -0.2, 0.06, 0.44, 0.34, '#2a183f');
    b.box(1.55, 1.3, -0.2, 0.66, 1.1, 0.1, '#ffd6a0', 2.4);
    b.box(1.55, 0.38, -0.2, 0.1, 0.76, 0.08, '#1d0f36');
    b.pop();
  }

  yield;
  // The near side of the road: street lamps, a few tall palms, low plants.
  for (let x = 6; x < PIECE; x += LAMP) {
    b.rod(x0 + x, -0.1, -2.3, x0 + x, 6.2, -2.3, 0.075, '#241238');
    b.rod(x0 + x, 6.15, -2.3, x0 + x, 6.35, -0.7, 0.05, '#241238');
    b.block(x0 + x, 6.3, -0.75, 0.34, 0.14, 0.7, '#241238');
    b.box(x0 + x, 6.22, -0.75, 0.22, 0.03, 0.5, '#ffe2a8', 6);
  }
  for (const x of [r(12, 22), r(36, 46)]) palm(b, dice, x0 + x, -2.35, r(9, 14), r(-1.6, 1.6), r(2, 2.7));
  for (let i = 0; i < 5; i++) b.ball(x0 + r(0, PIECE), 0.02, -2.3, r(0.25, 0.5), i % 2 ? '#3a5a40' : '#4a6a3c', 0, r(0.2, 0.4), 0.4);
  yield;
  // Behind the wall: a row of palms, and the poles that carry the wires.
  for (let i = 0; i < 6; i++) palm(b, dice, x0 + (i + r(0.15, 0.85)) * (PIECE / 6), r(-23, -18.5), r(8, 16), r(-2, 2), r(2.2, 3.2));
  for (const x of [12, 36]) {
    b.box(x0 + x, 4.6, -17.6, 0.2, 9.4, 0.2, '#2a1247');
    b.box(x0 + x, 8.7, -17.6, 0.12, 0.12, 2.2, '#2a1247');
    b.box(x0 + x, 8, -17.6, 0.1, 0.1, 1.7, '#2a1247');
    for (const [z, y] of [[-18.6, 8.76], [-16.6, 8.76], [-18.3, 8.06]]) for (let i = 0; i < 4; i++) {
      const sag = k => 1.1 * (1 - (2 * k - 1) ** 2);
      b.rod(x0 + x + i * 6, y - sag(i / 4), z, x0 + x + (i + 1) * 6, y - sag((i + 1) / 4), z, 0.02, '#2a1247');
    }
  }

  yield;
  // The low town: flat roofs, a lit window here and there, a billboard.
  for (let x = 0; x < PIECE;) {
    const w = Math.min(PIECE - x, r(8, 17)), h = r(3, 5.4), z = -27 - r(0, 5), tone = pick(dice, TOWN), mid = x0 + x + w / 2, kind = Math.floor(r(0, 4));
    b.box(mid, h / 2, z - 6, w - 0.5, h, 12, tone);
    b.box(mid, h + 0.03, z, w - 0.5, 0.07, 0.1, '#ffaa78', 0.3);
    if (kind === 0) b.box(mid - w * 0.2, h + 0.5, z - 3, w * 0.3, 1, 2.4, tone);
    if (kind === 1) b.push().move(mid, h, z - 6).turnY(Math.PI / 2).size(12, 1.8, w * 0.5).mesh(WEDGE, tone).pop().push().move(mid, h, z - 6).turnY(-Math.PI / 2).size(12, 1.8, w * 0.5).mesh(WEDGE, tone).pop();
    if (kind === 2) { b.box(mid + w * 0.2, h + 1.3, z - 2, 0.18, 2.6, 0.18, '#2c1349'); b.box(mid + w * 0.2, h + 2.4, z - 2, 1.5, 0.7, 0.12, '#2c1349'); }
    for (let wx = x0 + x + 1.4; wx < x0 + x + w - 1.6; wx += 2.3) {
      const lit = rnd(dice) < 0.3;
      b.box(wx, 1.9, z + 0.03, 1, 1.2, 0.06, lit ? '#ffd696' : '#2c1a44', lit ? 1.5 : 0);
      if (h > 4.9 && rnd(dice) < 0.6) b.box(wx, 4.1, z + 0.03, 1, 0.9, 0.06, rnd(dice) < 0.3 ? '#ffd696' : '#2c1a44', 0);
    }
    b.box(mid, 2.75, z + 0.5, w * 0.6, 0.08, 1, pick(dice, ['#e3563f', '#3d7890', '#b98a3c']));
    x += w;
    yield;
  }
  if (n % 2 === 0) {
    const x = x0 + r(8, PIECE - 12);
    for (const dx of [-3, 3]) b.box(x + dx, 3.6, -25.2, 0.3, 7.2, 0.3, '#2c1349');
    b.box(x, 9, -25, 9.6, 4, 0.3, '#f58f66');
    b.box(x, 9, -24.83, 9, 3.4, 0.06, '#ffd08a', 0.7);
    b.ball(x - 2.2, 8.4, -24.8, 1.3, '#f0706e', 0.5, 1.3, 0.05);
    b.box(x + 2.3, 9.6, -24.78, 2.8, 0.4, 0.04, '#40195a');
    b.box(x + 1.9, 8.8, -24.78, 2, 0.4, 0.04, '#40195a');
  }
  yield;
  // Further back, a few taller blocks with more windows.
  for (let x = 0; x < PIECE; x += 16) {
    if (r(0, 1) < 0.45) continue;
    const w = r(9, 14), h = r(9, 15), z = -58 - r(0, 12), mid = x0 + x + 8;
    b.box(mid, h / 2, z - 6, w, h, 12, '#452660');
    for (let wx = mid - w / 2 + 1; wx < mid + w / 2 - 0.8; wx += 1.8) for (let wy = 2; wy < h - 1; wy += 2.6) if (rnd(dice) < 0.22) b.box(wx, wy, z + 0.03, 0.8, 1.1, 0.06, '#ffd696', 1.4);
  }
  return b.done();
}
// The stretches near the camera, kept by their number. A stretch is two
// shapes, the far side and the near side. One is built at a time, a
// little in each frame (the builders stop at every `yield`), so the picture
// never waits on it. Those left behind are handed back.
const town = new Map();
let making = null;
function showTown(sc, at, all) {
  const first = Math.floor((at - 40) / PIECE), last = Math.floor((at + 300) / PIECE);
  if (making && (making.i < first * 2 || making.i > last * 2 + 1)) making = null;
  for (let i = first * 2; i <= last * 2 + 1; i++) {
    if (town.has(i)) { sc.mesh(town.get(i)); continue; }
    const now = all && i <= first * 2 + 5;
    if (!now && making && making.i !== i) continue;
    if (!making || making.i !== i) making = { i, run: i % 2 ? buildNear((i - 1) / 2) : buildPiece(i / 2) };
    const until = performance.now() + (now ? 1e9 : 2.5);
    let step = making.run.next();
    while (!step.done && performance.now() < until) step = making.run.next();
    if (step.done) { town.set(i, step.value); making = null; sc.mesh(step.value); }
  }
  for (const [i, mesh] of town) if (i < first * 2 - 2 || i > last * 2 + 3) { sc.drop(mesh); town.delete(i); }
}

// ------------------------------------------------------------- the street he rides
// The rules lay the street only a little way ahead of the skater, and the
// camera sees further than that. So the picture lays its own copy further
// on, with the same dice from the same place. It is the same street, and
// the rules never see the copy.
function ahead(s, m, far) {
  let c = m.copy;
  if (!c || c.gen.id < s.gen.id) c = m.copy = { seed: s.seed, speed: s.speed, gen: { ...s.gen }, street: [] };
  if (c.gen.x < far) build(c, far);
  if (c.street.length && c.street[0].id < s.gen.id) c.street = c.street.filter(p => p.id >= s.gen.id);
  return c.street.length ? s.street.concat(c.street) : s.street;
}
// The pavement between two places: flat slabs, the steps of a stair set,
// the slope of a bank, and the plywood of a kicker.
function pavement(sc, L, from, to) {
  const deep = FRONT - BACK, mid = (FRONT + BACK) / 2;
  const slab = (x0, x1, y, tone = '#b8a69c') => {
    if (x1 - x0 < 0.005) return;
    sc.box((x0 + x1) / 2, y - 1.5, mid, x1 - x0, 3, deep, tone, PAVE);
    // The kerb: red paint for a no-parking zone, then a pale lip.
    sc.box((x0 + x1) / 2, y + 0.004, BACK + 0.14, x1 - x0, 0.012, 0.28, '#c23a4f', { gloss: 0.4 });
    sc.box((x0 + x1) / 2, y + 0.004, BACK + 0.35, x1 - x0, 0.012, 0.14, '#b98aa0');
  };
  const flat = (x0, x1, y) => {
    slab(x0, x1, y);
    // The joints between the slabs.
    for (let x = Math.ceil((x0 + 0.2) / 2.6) * 2.6; x < x1 - 0.2; x += 2.6) sc.box(x, y + 0.003, mid + 0.25, 0.035, 0.01, deep - 0.5, '#857478');
    if (x1 - x0 > 0.3) sc.box((x0 + x1) / 2, y + 0.003, 2.3, x1 - x0, 0.01, 0.035, '#857478');
  };
  let x = from, y = floor(L, from / U, true) * U;
  for (const p of L.street) {
    if (p.to === undefined || p.x1 * U < from) continue;
    if (p.x0 * U > to) break;
    const x0 = p.x0 * U, x1 = p.x1 * U, y0 = p.from * U, y1 = p.to * U;
    if (x0 > x) flat(x, x0, y0);
    if (p.kind === 'stairs') {
      for (let i = 0; i < p.steps; i++) slab(x0 + i * RUN * U, x0 + (i + 1) * RUN * U, y0 - (i + 1) * RISE * U, i % 2 ? '#bfaca0' : '#cbb8aa');
    } else if (p.kind === 'bank') {
      const run = x1 - x0, rise = y1 - y0, len = Math.hypot(run, rise);
      sc.push().move((x0 + x1) / 2, (y0 + y1) / 2, mid).turnZ(Math.atan2(rise, run)).box(0, -1.5, 0, len, 3, deep, '#b3a096', PAVE).pop();
      sc.box((x0 + x1) / 2, y0 - 1.5, mid, run, 3, deep - 0.02, '#b98294', PAVE);
    } else {
      // A plywood ramp: the slope, its seams, the struts in its side, the pale lip.
      const h = p.h * U, run = x1 - x0, a = Math.atan2(h, run), len = Math.hypot(run, h);
      flat(x0, x1, y0);
      sc.push().move(x0, y0, 0).size(run, h, 1.7).mesh(WEDGE, '#f6c98a', { gloss: 0.25 }).pop();
      sc.push().move(x0, y0, 0).turnZ(a);
      for (const k of [0.33, 0.66]) sc.box(len * k, 0.004, 0, 0.025, 0.01, 1.68, '#a8683c');
      sc.box(len - 0.03, 0.006, 0, 0.06, 0.012, 1.7, '#fff1d6', 0.2);
      sc.pop();
      for (const k of [0.4, 0.7, 0.985]) sc.box(x0 + run * k, y0 + (h * k) / 2, 0.855, 0.05, h * k, 0.02, '#8a4f30');
    }
    x = x1;
    y = y1;
  }
  if (to > x) flat(x, to, y);
}
// Grass or gravel across the pavement.
function patch(sc, p) {
  const grass = p.look === 'grass', x0 = p.x0 * U, x1 = p.x1 * U, y = p.base * U, dice = { seed: p.id * 7919 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo);
  sc.box((x0 + x1) / 2, y + 0.008, (FRONT + BACK) / 2 + 0.3, x1 - x0, 0.03, FRONT - BACK - 0.6, grass ? '#5f9a40' : '#4a3566', { gloss: 0.05, fx: 2, p: grass ? 9 : 14 });
  for (const z of [BACK + 0.6, FRONT]) sc.box((x0 + x1) / 2, y + 0.02, z, x1 - x0 + 0.08, 0.06, 0.08, grass ? '#b98aa0' : '#33214f');
  const n = Math.round((x1 - x0) * 22);
  for (let i = 0; i < n; i++) {
    const x = r(x0 + 0.08, x1 - 0.08), z = r(BACK + 0.8, 4.6), tall = r(0.07, 0.2);
    if (grass) sc.cone(x, y, z, x + r(-0.05, 0.05), y + tall, z, 0.035, i % 2 ? '#c4ea6c' : '#6fb44a');
    else sc.box(x, y + 0.04, z, r(0.05, 0.12), r(0.03, 0.07), r(0.05, 0.1), i % 2 ? '#d9c6e6' : '#2c1c42');
  }
  // Dug-up road has a striped board at each end.
  if (!grass) for (const x of [x0 - 0.03, x1 + 0.03]) {
    for (let z = BACK + 0.7, i = 0; z < 5; z += 0.36, i++) sc.box(x, y + 0.17, z + 0.18, 0.06, 0.24, 0.36, i % 2 ? '#ff7a1f' : '#fff6e6', 0.12);
    for (const z of [BACK + 0.9, 1.6, 4.6]) sc.box(x, y + 0.03, z, 0.3, 0.06, 0.08, '#33214f');
  }
}
// A thing to grind. Its top is where the rules have it. The edge a board
// slides on is bright metal, with a glint that runs along it.
function rail(sc, L, p, t) {
  const x0 = p.x0 * U, x1 = p.x1 * U, y0 = p.y0 * U, y1 = p.y1 * U, len = x1 - x0, mid = (x0 + x1) / 2;
  const k = (t * 0.4 + p.id * 0.37) % 1, gx = lerp(x0, x1, k), gy = lerp(y0, y1, k) + 0.02, far = Math.sin(Math.PI * k);
  sc.glow(gx, gy, 0.06, 0.3, '#fff6d0', 0.8 * far);
  sc.streak(gx - 0.5, lerp(y0, y1, k - 0.5 / len) + 0.02, 0.06, gx + 0.5, lerp(y0, y1, k + 0.5 / len) + 0.02, 0.06, 0.05, '#fff3b8', 0.6 * far);
  if (p.round) {
    // A steel bar on posts.
    for (let n = Math.max(2, Math.round(len / 1.9)), i = 0; i <= n; i++) {
      const q = lerp(0.04, 0.96, i / n), x = lerp(x0, x1, q);
      sc.rod(x, floor(L, x / U) * U, 0, x, lerp(y0, y1, q) - 0.03, 0, 0.032, '#3a2459', { gloss: 0.5 });
    }
    sc.cap(x0, y0 - 0.04, 0, x1, y1 - 0.04, 0, 0.04, '#ffc933', STEEL);
    sc.rod(x0, y0 - 0.006, 0.014, x1, y1 - 0.006, 0.014, 0.008, '#fff3b8', 1.2);
    return;
  }
  const base = y0 - TOPS[p.look] * U, tall = y0 - base;
  if (p.look === 'bench') {
    for (const z of [-0.17, 0, 0.17]) sc.box(mid, y0 - 0.03, z, len, 0.06, 0.15, '#f2b871', { gloss: 0.3 });
    sc.box(mid, y0 - 0.075, 0, len - 0.1, 0.03, 0.44, '#b06f3c');
    for (const x of [x0 + 0.3, x1 - 0.3]) { sc.box(x, base + (tall - 0.09) / 2, 0, 0.1, tall - 0.09, 0.4, '#2a183f'); sc.box(x, base + 0.03, 0, 0.26, 0.06, 0.5, '#2a183f'); }
    return;
  }
  const red = p.look === 'curb', wide = red ? 0.46 : 0.6;
  sc.box(mid, base + tall / 2, 0, len, tall, wide, red ? '#f4b92c' : '#9a7aa6', { gloss: 0.2, fx: 2, p: 9 });
  sc.box(mid, y0 + 0.002, 0, len - 0.02, 0.008, wide - 0.08, red ? '#ffe37a' : '#ffd0aa');
  for (let x = x0 + 1.5; x < x1 - 0.4; x += 1.5) sc.box(x, base + tall / 2, 0, 0.02, tall + 0.012, wide + 0.01, red ? '#c9831f' : '#69497f');
  for (const z of [-1, 1]) sc.box(mid, y0 - 0.018, z * (wide / 2 - 0.018), len, 0.04, 0.04, red ? '#fff6c4' : '#ffd94d', { gloss: 1, glow: 0.22 });
}
// A thing to jump, standing at the pen's place.
function thing(sc, look, t, lamp = true) {
  if (look === 'hydrant') {
    sc.mesh(HYDRANT, '#ffcf33', { gloss: 0.5 });
    sc.rod(0, 0.36, -0.2, 0, 0.36, 0.2, 0.055, '#f2b824', { gloss: 0.5 });
    sc.rod(0, 0.36, 0, 0.19, 0.36, 0, 0.07, '#f2b824', { gloss: 0.5 });
    sc.box(0, 0.72, 0, 0.07, 0.06, 0.07, '#d99a1e');
  } else if (look === 'bin') {
    sc.block(0, 0.42, 0, 0.5, 0.7, 0.52, '#2f80e4', { gloss: 0.4 });
    sc.block(0, 0.8, 0, 0.62, 0.13, 0.62, '#1c5cb4', { gloss: 0.4 });
    for (const side of [-1, 1]) sc.rod(-0.17, 0.07, side * 0.2, -0.17, 0.07, side * 0.28, 0.07, '#1b1030');
    for (const y of [0.5, 0.4]) sc.box(-0.04, y, 0.265, 0.2, 0.05, 0.01, '#ffffff');
  } else if (look === 'barrier') {
    // A roadwork barrier: two striped boards on a frame, and a lamp.
    for (const x of [-0.34, 0.34]) for (const z of [-0.2, 0.2]) sc.rod(x, 0, z, x, 0.66, 0, 0.025, '#33214f');
    for (const y of [0.53, 0.25]) for (let i = 0; i < 6; i++) sc.box(-0.375 + i * 0.15, y, 0, 0.15, 0.19, 0.035, i % 2 ? '#ff7a1f' : '#fff6e6', 0.1);
    const on = lamp && Math.sin(t * 7) > 0;
    sc.ball(0.34, 0.72, 0, 0.07, '#ffb21f', on ? 4 : 0.3);
  } else {
    sc.box(0, 0.025, 0, 0.44, 0.05, 0.44, '#d5501c');
    sc.mesh(CONE, '#ff7a1f', { gloss: 0.35, glow: 0.12 });
    sc.mesh(BAND, '#fff6e6', { glow: 0.25 });
  }
}
// The parts a thing breaks into when the skater hits it: each cone of a
// row is a part of its own.
const partsOf = p => (p.look === 'cones' ? [-0.4, 0, 0.4].map(dx => ['cone', dx]) : [[p.look, 0]]);
// A thing to jump is drawn a little bigger than it is, so the eye finds it
// early and a near miss is still a miss.
const BIG = 1.15;
function blocks(sc, s, m, L, p, t, dt) {
  const mid = (p.x0 + p.w / 2) * U, y = p.base * U;
  if (!p.hit) {
    sc.glow(mid, y + p.h * U * 0.55, -0.3, (p.h * 1.5 + p.w * 0.4) * U * 0.5, '#ffe6b8', 0.22);
    for (const [look, dx] of partsOf(p)) { sc.push().move(mid + dx, y, 0).size(BIG); thing(sc, look, t); sc.pop(); }
    return;
  }
  // Knocked over: each part is thrown forward, tips, slides and lies there.
  let list = m.props.get(p.id);
  if (!list) {
    const fresh = s.sk.mode === 'bail' && s.sk.bailT < 0.2, v = fresh ? s.sk.bailV * U : 0;
    list = partsOf(p).map(([look, dx], i) => ({
      look, x: mid + dx, y, z: 0, vx: v * (0.55 + Math.random() * 0.35), vy: fresh ? 1.5 + Math.random() * 2 : 0, vz: fresh ? (Math.random() - 0.4) * 2.2 : 0,
      tip: fresh ? 0 : -Math.PI / 2, w: fresh ? -4 - Math.random() * 5 : 0, yaw: fresh ? 0 : i * 0.5 - 0.3, turn: fresh ? (Math.random() - 0.5) * 6 : 0,
      half: (look === 'bin' ? 0.27 : look === 'barrier' ? 0.03 : look === 'hydrant' ? 0.15 : 0.2) * BIG,
    }));
    m.props.set(p.id, list);
  }
  for (const b of list) {
    b.vy -= 20 * dt;
    b.w -= 7 * dt;
    b.x += b.vx * dt; b.y += b.vy * dt; b.z += b.vz * dt;
    b.tip += b.w * dt;
    b.yaw += b.turn * dt;
    if (b.tip < -Math.PI / 2) { b.tip = -Math.PI / 2; b.w *= -0.25; }
    const rest = floor(L, b.x / U) * U + b.half * Math.sin(-b.tip);
    if (b.y < rest) {
      b.y = rest;
      b.vy = b.vy < -1.2 ? -b.vy * 0.3 : 0;
      const grip = Math.exp(-5 * dt);
      b.vx *= grip; b.vz *= grip; b.turn *= grip;
    }
    sc.push().move(b.x, b.y, b.z).turnY(b.yaw).turnZ(b.tip).size(BIG);
    thing(sc, b.look, t, false);
    sc.pop();
  }
}

// ------------------------------------------------------------- the skater, drawn
// The board, with the pen at the ground under its middle and its nose
// toward +x. A flat deck with a kick at each end, grip on top and colour
// underneath, two trucks, and four wheels that turn by `spin`.
function deck(sc, spin) {
  sc.box(0, 0.144, 0, 0.72, 0.013, 0.27, COL.grip, { gloss: 0.03 });
  sc.box(0, 0.131, 0, 0.72, 0.013, 0.27, COL.under, { gloss: 0.5 });
  sc.box(0, 0.1375, 0, 0.722, 0.006, 0.274, COL.wood);
  sc.box(0, 0.1235, 0, 0.62, 0.004, 0.06, '#ffe14d', 0.2);
  for (const e of [1, -1]) {
    sc.push().move(e * 0.36, 0.1375, 0);
    if (e < 0) sc.turnY(Math.PI);
    sc.turnZ(0.33).turnX(Math.PI / 2);
    sc.push().move(0, 0, -0.0065).size(1, 1, 0.013).mesh(TIP, COL.grip, { gloss: 0.03 }).pop();
    sc.push().move(0, 0, 0.0065).size(1, 1, 0.013).mesh(TIP, COL.under, { gloss: 0.5 }).pop();
    sc.pop();
    const x = e * 0.3;
    sc.box(x, 0.115, 0, 0.1, 0.022, 0.08, '#b9b3c9', { gloss: 0.8 });
    sc.box(x, 0.085, 0, 0.04, 0.05, 0.05, '#8f88a6', { gloss: 0.8 });
    sc.rod(x, 0.052, -0.1, x, 0.052, 0.1, 0.016, '#d5d0e2', { gloss: 0.9 });
    for (const side of [-1, 1]) {
      sc.rod(x, 0.052, side * 0.088, x, 0.052, side * 0.138, 0.052, COL.wheel, { gloss: 0.4 });
      sc.rod(x, 0.052, side * 0.136, x, 0.052, side * 0.142, 0.022, '#c9a56a');
      sc.box(x + Math.cos(spin) * 0.033, 0.052 + Math.sin(spin) * 0.033, side * 0.139, 0.014, 0.014, 0.006, '#e8443b');
    }
  }
}
// The body the skater is moving into, from the state of the run. Heights
// are metres above the top of the board. `tilt` leans him back along the
// street, `lean` bends him over his toes, `twist` turns his shoulders the
// way he rides. px, py is the point the board tips about.
function aim(s, L, t) {
  const k = s.sk, P = { hip: 0.78, lean: 0.2, tilt: -0.05, twist: 0.5, shift: 0, lx: 0.4, ly: 0.2, lz: 0.22, rx: -0.38, ry: 0.14, rz: 0.12, pitch: 0, yaw: 0, px: 0, py: 0, nod: 0.05, look: 0.7 };
  const slope = Math.atan2(floor(L, k.x + 36) - floor(L, k.x - 36), 72);
  if (k.mode === 'roll') {
    // Knees bend to take a landing, and bend again as a thing to jump comes near.
    const soak = clamp(1 - k.landT / 0.32, 0, 1) ** 1.5;
    const next = s.street.find(p => p.kind !== 'bank' && p.x1 > k.x && !p.done), set = next && next.x0 - k.x < k.v * 0.55 ? 0.6 : 0;
    const bend = Math.max(soak, set);
    Object.assign(P, { pitch: clamp(slope, -0.5, 0.5), hip: 0.78 - 0.28 * bend, lean: 0.2 + 0.32 * bend, lx: 0.4 + 0.1 * bend, ly: 0.2 - 0.16 * bend, rx: -0.38 - 0.12 * bend, ry: 0.14 - 0.14 * bend });
    if (k.manual > 0) Object.assign(P, { pitch: P.pitch + 0.3, px: -0.3, py: 0.052, hip: 0.7, lean: 0.24, tilt: 0.14 + Math.sin(t * 9) * 0.05, shift: -0.16, twist: 0.3, lx: 0.5, ly: 0.26 + Math.sin(t * 7) * 0.09, rx: -0.5, ry: 0.24 - Math.sin(t * 7) * 0.09 });
    else if (k.pushT < 0.42) Object.assign(P, { hip: 0.66, lean: 0.26, tilt: -0.3, twist: 1.05, shift: 0.1, lx: 0.3, ly: 0.12, lz: 0.42, rx: -0.3, ry: 0.32, rz: -0.25 });
  } else if (k.mode === 'air') {
    // Tucked at the top, legs out again for the ground. The tail goes down
    // at the pop, the board levels, and the nose dips a little on the way down.
    const tuck = clamp(k.airT / 0.14, 0, 1) * (1 - 0.55 * clamp(-k.vz / 760, 0, 1));
    const pop = 0.52 * Math.exp(-k.airT * 5.5) * Math.min(1, k.airT * 30) - 0.12 * clamp(-k.vz / 700, 0, 1);
    Object.assign(P, { hip: 0.78 - 0.36 * tuck, lean: 0.36, tilt: -0.08, pitch: pop + (k.from === 'kicker' ? 0.3 * Math.exp(-k.airT * 3) : 0), py: 0.13, lx: 0.44, ly: 0.24, lz: 0.3, rx: -0.44, ry: 0.3, rz: 0.2 });
    if (k.trick) Object.assign(P, { ly: 0.32, ry: 0.38, lx: 0.52, rx: -0.52, hip: P.hip + 0.05 });
  } else if (k.mode === 'grind') {
    const p = s.street.find(q => q.id === k.rail), down = p ? Math.atan2(p.y1 - p.y0, p.x1 - p.x0) : 0, sway = Math.sin(t * 11) * 0.07;
    Object.assign(P, { hip: 0.62, lean: 0.3, tilt: -0.06 + sway, pitch: down, lx: 0.52, ly: 0.4 + sway, rx: -0.52, ry: 0.44 - sway });
    if (k.stance === 'left') Object.assign(P, { yaw: Math.PI / 2, twist: 0, look: 0, hip: 0.64, lean: 0.16, tilt: sway, lx: 0.56, rx: -0.56 });
    if (k.stance === 'down') Object.assign(P, { pitch: down + 0.3, px: -0.3, py: 0.052, tilt: 0.16 + sway, shift: -0.16 });
    if (k.stance === 'right') Object.assign(P, { pitch: down - 0.3, px: 0.3, py: 0.052, tilt: -0.3 + sway, shift: 0.18 });
  }
  return P;
}
// The red beanie, over a head that is already drawn.
function beanie(sc, j) {
  const up = norm(sub(j.head, j.neck)), a = vadd(j.head, mulS(up, 0.045)), b = vadd(j.head, mulS(up, 0.095)), c = vadd(j.head, mulS(up, 0.085));
  sc.push().home();
  sc.rod(a[0], a[1], a[2], b[0], b[1], b[2], 0.139, COL.band);
  sc.ball(c[0], c[1], c[2], 0.137, COL.hat, { gloss: 0.1 }, 0.125, 0.137);
  sc.pop();
}
// The skater on the board. He stands sideways the way a regular rider
// does: left foot at the nose, chest to the camera. Gives back where his
// joints are, for the fall. With `show` false it only works them out.
function rider(sc, s, m, L, t, dt, snap, show = true) {
  const k = s.sk, to = aim(s, L, t), blend = snap || !m.pose ? 1 : 1 - Math.exp(-dt * 16);
  m.pose ??= { ...to };
  for (const key of Object.keys(to)) m.pose[key] = key === 'px' || key === 'py' ? to[key] : lerp(m.pose[key], to[key], blend);
  const P = m.pose;
  // The flip itself is not eased: it is the board coming round. A kickflip
  // rolls the board about its length with the toe edge coming up, and a
  // heelflip the other way. A pop shove-it turns it flat, half a turn, tail
  // going round behind him. A 360 flip is a whole shove-it turn and a
  // kickflip at once.
  let roll = 0, yaw = 0, drop = 0, flick = 0, part = 0;
  if (k.trick) {
    part = clamp(k.trick.t / TRICKS[k.trick.key].time, 0, 1);
    const turn = part * part * (3 - 2 * part) * 0.7 + part * 0.3;
    if (k.trick.key === 'left') { roll = -TAU * turn; flick = -1; }
    if (k.trick.key === 'right') { roll = TAU * turn; flick = 1; }
    if (k.trick.key === 'down') yaw = -Math.PI * turn;
    if (k.trick.key === 'up') { roll = -TAU * turn; yaw = -TAU * turn; flick = -1; }
    drop = Math.sin(Math.PI * part) * 0.12;
  }
  // A bar is round, so the trucks sit down over it. A board across it sits lower still.
  const on = k.mode === 'grind' ? s.street.find(q => q.id === k.rail) : null, sit = on?.round ? (k.stance === 'left' ? 0.1 : 0.062) : on && k.stance === 'left' ? 0.05 : 0;
  m.spin += (k.mode === 'roll' ? k.v * U * dt : k.mode === 'air' ? k.v * U * dt * 0.5 : 0) / 0.052;
  sc.push().home().move(k.x * U, k.z * U - sit, 0).turnY(P.yaw);
  if (show) {
    sc.push().move(P.px, P.py - drop, 0).turnZ(P.pitch).move(-P.px, -P.py, 0);
    if (k.trick) sc.move(0, 0.137, 0).turnY(yaw).turnX(roll).move(0, -0.137, 0);
    deck(sc, m.spin);
    sc.pop();
  }
  // Where a spot on the board is, once the board is tipped.
  const c = Math.cos(P.pitch), sn = Math.sin(P.pitch), at = (x, y) => [P.px + (x - P.px) * c - (y - P.py) * sn, P.py + (x - P.px) * sn + (y - P.py) * c];
  let footL = [...at(0.27, 0.222), -0.05], footR = [...at(-0.29, 0.222), -0.05];
  const top = at(P.shift, 0.15)[1];
  if (k.trick) {
    // The feet are off the board while it turns under them. The front
    // foot flicks out to start it: off the heel edge for a kickflip.
    const out = Math.sin(Math.PI * clamp(part * 1.6, 0, 1));
    footL = [0.27 + out * 0.1, 0.44 + out * 0.06, -0.05 + flick * out * 0.3];
    footR = [-0.27, 0.47, -0.05];
  }
  // A push: the back foot leaves the board and shoves the ground beside it.
  const shove = k.mode === 'roll' && k.manual <= 0 && k.pushT < 0.42 ? k.pushT / 0.42 : -1;
  if (shove >= 0) footR = [0.1 - 0.7 * ease2(shove), 0.075 + Math.sin(Math.PI * shove) * 0.05, 0.27];
  if (snap || !m.footL) { m.footL = footL; m.footR = footR; } else { glide(m.footL, footL, dt, 34); glide(m.footR, footR, dt, 34); }
  // A landing sinks the hips on a spring, and they come up again.
  const sink = snap ? (m.sink.x = m.sink.v = 0) : clamp(spring(m.sink, 0, dt, 150, 13), -0.3, 0.12), hipY = Math.max(top + P.hip + sink, top + 0.36);
  const stand = {
    hip: [P.shift, hipY, 0.02], lean: P.lean, tilt: P.tilt, twist: P.twist, head: [P.nod, P.look], footL: m.footL, footR: m.footR,
    handL: [P.shift + P.lx, hipY + P.ly, P.lz], handR: [P.shift + P.rx, hipY + P.ry, P.rz], kneeL: [0.3, 0.1, 1], kneeR: [-0.3, 0.1, 1],
  };
  const j = show ? human(sc, stand, LOOK) : joints(sc, stand, 1);
  sc.pop();
  if (show) beanie(sc, j);
  return j;
}
// The bail. The body goes loose and tumbles down the pavement with the
// speed it had, the board shoots off by itself, and then he gets up.
function wipeout(sc, s, m, L, t, dt, snap) {
  const k = s.sk, ground = (x, z) => floor(L, x / U) * U, fresh = k.bailT < 0.12 && !snap;
  if (!m.rag) {
    const j = m.joints || rider(sc, s, m, L, t, dt, true, false), v = fresh ? k.bailV * U : 0;
    // Over the front when a cone or a gap stops the wheels. A board that
    // is still turning slips out forward and he lands on his back.
    m.rag = new Ragdoll(j, [v * (k.why === 'trick' ? 0.75 : 0.95), fresh ? 2.6 : 0, fresh ? (Math.random() - 0.5) * 1.4 : 0], { spin: fresh ? (k.why === 'trick' ? 3.2 : -5.5) : 0, kick: fresh ? 1.6 : 0 });
    m.loose = { x: k.x * U, y: k.z * U + 0.05, z: 0, vx: v * (k.why === 'trick' ? 1.5 : 1.1) + (fresh ? 1 : 0), vy: fresh ? 2.4 : 0, vz: fresh ? -0.8 - Math.random() * 1.4 : 0, yaw: 0, pitch: 0, roll: fresh ? 0 : Math.PI, wy: fresh ? (Math.random() - 0.5) * 9 : 0, wz: fresh ? 3 : 0, wx: fresh ? 12 * (Math.random() < 0.5 ? -1 : 1) : 0 };
  }
  // He is back on the board when the rules say so: the last part of the
  // fall carries him to it.
  const up = s.over ? 0 : ease2(clamp((k.bailT - 1.05) / 0.45, 0, 1)), rag = m.rag, b = m.loose;
  if (!snap) {
    if (k.bailT > 0.35 && !s.over) rag.shove(clamp((k.x * U - 0.3 - rag.mid[0]) * 5, -6, 6) * dt, 0, clamp(-rag.mid[2] * 4, -3, 3) * dt);
    rag.step(dt, ground, { grip: 0.95, bounce: 0.3 });
    // The board: it flies, lands, bounces, and comes to rest on one face.
    b.vy -= 20 * dt;
    b.x += b.vx * dt; b.y += b.vy * dt; b.z += b.vz * dt;
    b.yaw += b.wy * dt; b.pitch += b.wz * dt; b.roll += b.wx * dt;
    const low = ground(b.x, b.z);
    if (b.y <= low) {
      b.y = low;
      b.vy = b.vy < -1 ? -b.vy * 0.35 : 0;
      const grip = Math.exp(-3.5 * dt);
      b.vx *= grip; b.vz *= grip; b.wy *= grip;
      b.wz = 0;
      b.pitch = lerp(b.pitch, 0, 1 - Math.exp(-dt * 14));
      b.wx *= Math.exp(-6 * dt);
      if (Math.abs(b.wx) < 5) b.roll = lerp(b.roll, Math.round(b.roll / Math.PI) * Math.PI, 1 - Math.exp(-dt * 12));
    }
  }
  const home = [k.x * U, k.z * U, 0];
  sc.push().home().move(lerp(b.x, home[0], up), lerp(b.y, home[1], up), lerp(b.z, home[2], up)).turnY(b.yaw * (1 - up)).turnZ(b.pitch * (1 - up));
  sc.move(0, 0.137, 0).turnX(b.roll * (1 - up)).move(0, -0.137, 0);
  deck(sc, m.spin);
  sc.pop();
  let j = rag.joints();
  if (up > 0) {
    const to = rider(sc, s, m, L, t, dt, true, false);
    for (const n of BONES) j[n] = mix3(j[n], to[n], up);
    j.face = to.face;
  }
  skin(sc, j, LOOK);
  beanie(sc, j);
  return j;
}

// ------------------------------------------------------------- the words
function inked(g, text, x, y, size, color, align = 'center', display = true) {
  const write = display ? big : (...args) => label(...args, 700);
  write(g, text, x + 3, y + 4, size, 'rgba(24,8,44,.6)', align);
  write(g, text, x, y, size, color, align);
}
function hud(g, s, t, cx, gy) {
  const k = s.sk;
  // The score, and the time or the boards that are left.
  rr(g, 56, 44, 380, 132, 26);
  g.fillStyle = 'rgba(14,6,34,.58)';
  g.fill();
  label(g, 'SCORE', 88, 78, 28, '#ffcf9a', 'left', 700);
  big(g, fmt(s.score), 86, 134, 76, '#fff', 'left');
  rr(g, W - 56 - 300, 44, 300, 132, 26);
  g.fillStyle = 'rgba(14,6,34,.58)';
  g.fill();
  if (s.mode === 0) {
    const left = Math.ceil(s.time), low = left <= 10 && s.ended < 0;
    label(g, 'TIME', W - 88, 78, 28, '#ffcf9a', 'right', 700);
    big(g, `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`, W - 86, 134, 76, low ? (Math.sin(t * 10) > 0 ? '#ff6b6b' : '#ffd0d0') : '#fff', 'right');
  } else {
    label(g, 'BOARDS', W - 88, 78, 28, '#ffcf9a', 'right', 700);
    for (let i = 0; i < LIVES; i++) {
      const x = W - 122 - i * 84, on = i < s.lives;
      g.globalAlpha = on ? 1 : 0.25;
      rr(g, x - 32, 122, 64, 12, 6);
      g.fillStyle = on ? COL.under : '#fff';
      g.fill();
      disc(g, x - 18, 140, 7, COL.wheel);
      disc(g, x + 18, 140, 7, COL.wheel);
      g.globalAlpha = 1;
    }
  }
  // The combo in hand: its points, its multiplier, its tricks.
  if (s.combo.length) {
    const n = times(s), pts = fmt(s.combo.reduce((sum, c) => sum + c.pts, 0)), since = s.pop ? s.t - s.pop.at : 9, kick = 1 + 0.25 * (1 - ease.out(clamp(since / 0.25, 0, 1)));
    g.font = `400 84px "Anton", "Geist", sans-serif`;
    const wide = g.measureText(pts).width;
    inked(g, pts, W / 2 - 34, 96, 84, '#fff');
    g.save();
    g.translate(W / 2 + wide / 2 + 14, 100);
    g.scale(kick, kick);
    inked(g, 'x' + n, 0, 0, 68, '#ffe14d');
    g.restore();
    // The newest tricks, as many as fit on one line.
    g.font = `700 34px "Geist", system-ui, sans-serif`;
    let line = '';
    for (let i = s.combo.length - 1; i >= 0; i--) {
      const next = s.combo[i].name + (line ? '  +  ' + line : '');
      if (g.measureText(next).width > 1040) { line = '…  +  ' + line; break; }
      line = next;
    }
    inked(g, line, W / 2, 166, 34, '#ffe9cf', 'center', false);
  } else if (s.banked && s.t - s.banked.at < 1.5) {
    // Banked: the points fly up to the score.
    const p = (s.t - s.banked.at) / 1.5, pop = ease.back(clamp(p * 5, 0, 1));
    g.save();
    g.globalAlpha = p > 0.7 ? (1 - p) / 0.3 : 1;
    g.translate(W / 2, 110 - ease.in(p) * 30);
    g.scale(pop, pop);
    inked(g, '+' + fmt(s.banked.pts), 0, 0, s.banked.pts >= SLOW_AT ? 112 : 84, '#ffe14d');
    g.restore();
  }
  // How much of the manual is left, under his wheels.
  if (k.manual > 0) bar(g, cx - 70, gy + 44, 140, 12, k.manual / MANUAL_T, '#ffe14d', 'rgba(14,6,34,.6)');
  if (s.over) return;
  const keys = k.mode === 'air' ? [['left', 'Kickflip'], ['right', 'Heelflip'], ['up', '360 Flip'], ['down', 'Shove-it'], ['ok', 'Grind']]
    : k.mode === 'grind' ? [['left', 'Boardslide'], ['right', 'Nosegrind'], ['down', '5-0'], ['ok', 'Off']]
      : [['up', 'Ollie'], ['down', 'Manual'], ['ok', 'Push']];
  legend(g, keys);
}

export function draw(g, s, view) {
  const { sc, fx } = three(view);
  const k = s.sk, t = view.t, dt = Math.min(view.dt || DT, 0.1);
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { at: -9, pose: null, footL: null, footR: null, joints: null, rag: null, loose: null, copy: null, props: new Map(), cam: [0, 0], swing: 0, sink: { x: 0, v: 0 }, dip: { x: 0, v: 0 }, wide: 0, spin: 0, leaf: 0, jet: null }));
  // When the clock was run forward (a new run, the checks) nothing eases.
  const snap = Math.abs(s.t - m.at) > 0.25;
  m.at = s.t;
  const L = { base: s.base, street: ahead(s, m, k.x + 12000) };
  const kx = k.x * U, ky = k.z * U, fl = floor(L, k.x) * U, vx = k.v * U;
  if (snap) { m.rag = m.loose = m.joints = m.jet = null; m.props.clear(); }
  if (k.mode !== 'bail') m.rag = m.loose = null;

  // What just happened, as dust, sparks and a shove on the camera.
  const dust = (n, speed, o = {}) => fx.burst(kx, ky + 0.06, 0, n, { kind: 'puff', speed, flat: 0.75, up: 0.5, life: 0.55, size: 0.2, colors: ['#ffe2c4', '#e8aa96'], drag: 3, ...o });
  const sparks = n => {
    for (let i = 0; i < n; i++) fx.add({ kind: 'streak', x: kx + (Math.random() - 0.5) * 0.5, y: ky + 0.03, z: (Math.random() - 0.5) * 0.1, vx: vx * 0.3 - Math.random() * 5, vy: 0.5 + Math.random() * 3.2, vz: (Math.random() - 0.3) * 3, grav: 13, life: 0.25 + Math.random() * 0.3, size: 0.07, color: ['#fff6c9', '#ffd23a', '#ff8a3c'][i % 3] });
  };
  for (const e of snap ? [] : view.events) {
    if (e.type === 'ollie') dust(e.from === 'kicker' ? 9 : 5, 1.6);
    else if (e.type === 'land') {
      const hard = e.hard > 900;
      dust(hard ? 14 : 7, hard ? 2.8 : 1.8);
      m.sink.v -= clamp(e.hard / 700, 0.6, 2.2);
      m.dip.v -= clamp(e.hard / 900, 0.4, 2);
      view.shake(hard ? 9 : 3);
    } else if (e.type === 'lock') sparks(14);
    else if (e.type === 'push') dust(4, 1.4, { dir: [-1, 0.3, 0.4], spread: 0.5 });
    else if (e.type === 'bail') {
      dust(18, 3.6, { flat: 0.3 });
      view.shake(18);
      m.dip.v -= 1.6;
      // A hydrant that is knocked off its pipe throws water. A bin spills.
      const p = L.street.find(q => q.hit && !m.props.has(q.id));
      if (p?.look === 'hydrant') m.jet = { x: (p.x0 + p.w / 2) * U, y: p.base * U, until: s.t + 3.2 };
      if (p?.look === 'bin') fx.burst((p.x0 + p.w / 2) * U, p.base * U + 0.7, 0, 9, { kind: 'chunk', speed: 3, up: 2.5, dir: [1, 0.4, 0], spread: 0.8, grav: 18, life: 4, size: 0.11, colors: ['#f4ead2', '#e3563f', '#3d7890', '#d9a23a'], floor: p.base * U, spin: 12 });
    } else if (e.type === 'bank' && e.pts >= 800) view.fx.burst(W / 2, 110, e.pts >= SLOW_AT ? 46 : 16, { speed: 560, life: 0.8, size: 9, colors: ['#ffe14d', '#fff', '#ff8a3c'], shape: 'streak', drag: 2.4, glow: 2 });
    else if (e.type === 'trick' && k.mode === 'air') fx.burst(kx, ky + 0.14, 0, 7, { kind: 'glow', speed: 2.4, life: 0.35, size: 0.07, colors: ['#ffffff', '#ffe14d'], drag: 3 });
  }

  // The camera rides low behind him, on the near side, looking down the
  // street past his shoulder. It follows with some weight: it trails a
  // push, drops back and opens up with speed, lifts a little with a big
  // jump, dips when he lands, and swings wide to watch a fall.
  const air = Math.max(0, ky - fl), quick = clamp((k.v - 520) / 560, 0, 1), fall = k.mode === 'bail' ? 1 : 0;
  // In a fall it stays on the body, and comes back to the board as he gets up.
  const back = ease2(clamp((k.bailT - 1.05) / 0.45, 0, 1)), body = fall && m.rag && !snap ? lerp(m.rag.mid[0], kx, s.over ? 0 : back) : kx;
  const goal = [body - vx * 0.05, fl + air * 0.3];
  if (snap) { m.cam = [...goal]; m.wide = quick; m.dip.x = m.dip.v = 0; m.swing = fall; } else {
    m.cam[0] += (goal[0] - m.cam[0]) * (1 - Math.exp(-dt * 7));
    m.cam[1] += (goal[1] - m.cam[1]) * (1 - Math.exp(-dt * 5));
    m.wide += (quick - m.wide) * (1 - Math.exp(-dt * 1.5));
    m.swing += (fall - m.swing) * (1 - Math.exp(-dt * 3));
    spring(m.dip, 0, dt, 60, 9);
  }
  const [cx, cy] = m.cam, dip = clamp(m.dip.x, -0.35, 0.25), sw = m.swing;
  sc.look({
    ...DUSK,
    eye: [cx - 4.7 - m.wide * 1.1 + sw * 0.8, cy + 1.2 + dip + m.wide * 0.15 + sw * 0.35, 2.7 + m.wide * 0.4 + sw * 1.1],
    target: [cx + 4.2 + m.wide - sw * 2.6, cy + 0.95 + dip * 0.5 + air * 0.25, -0.7], fov: 46 + m.wide * 7, near: 0.2,
    shadow: { x: cx + 7, y: cy, z: -1, r: 13 },
  });

  // The far things, then the town beside the road, then the road itself.
  hills ??= buildHills();
  city ??= buildCity();
  for (let n = 0, at = Math.floor((cx - 150) / HILLS) * HILLS; n < 3; n++) sc.push().move(at + n * HILLS, 0, -440).mesh(hills).pop();
  for (let n = 0, at = Math.floor((cx - 60) / CITY) * CITY; n < 3; n++) sc.push().move(at + n * CITY + 130, 0, -300).mesh(city).pop();
  showTown(sc, cx, snap);
  const gx = Math.round(cx / 20) * 20 + 300;
  sc.box(gx, -1.62, -8.2, 1000, 3, 10.6, '#4a3458', ROAD);
  sc.box(gx, -1.54, -2.3, 1000, 3, 1.2, '#5c4a44', { fx: 2, p: 8 });
  sc.box(gx, -1.53, -1.76, 1000, 3, 0.12, '#b08a96', PAVE);
  sc.box(gx, -1.47, -14.9, 1000, 3, 2.8, '#c9988a', PAVE);
  sc.box(gx, -1.5, -96, 1200, 3, 160, '#38223f');
  pavement(sc, L, kx - 14, kx + 300);

  // The pieces of the street the rules laid.
  for (const p of L.street) {
    if (p.x1 * U < kx - 14 || p.x0 * U > kx + 120) continue;
    if (p.kind === 'rough') patch(sc, p);
    else if (p.kind === 'rail') rail(sc, L, p, t);
    else if (p.kind === 'block') blocks(sc, s, m, L, p, t, snap ? 0 : dt);
  }
  for (const id of m.props.keys()) if (!L.street.some(p => p.id === id)) m.props.delete(id);
  if (m.jet && s.t < m.jet.until && !snap) {
    for (let i = 0; i < 2; i++) fx.add({ kind: 'puff', x: m.jet.x, y: m.jet.y + 0.1, z: 0, vx: (Math.random() - 0.5) * 1.6, vy: 7 + Math.random() * 3, vz: (Math.random() - 0.5) * 1.6, grav: 13, drag: 0.3, life: 0.95, size: 0.3, color: '#d6ecff' });
    sc.rod(m.jet.x, m.jet.y, 0, m.jet.x, m.jet.y + 1.2, 0, 0.07, '#e6f4ff', { alpha: 0.5, glow: 0.4 });
  }

  // Cars go by on the road, lamps lit, each way.
  for (let i = 0; i < 3; i++) {
    for (const [z, speed, turn] of [[-5.9, 11.5, 0], [-9.7, -10, Math.PI]]) {
      const x = cx - 40 + ((((i * 87 + (turn ? 31 : 0) + t * speed - cx + 40) % 261) + 261) % 261);
      sc.push().move(x, -0.12, z).turnY(turn);
      car(sc, ['car', 'van', 'truck'][(i + (turn ? 1 : 0)) % 3], CARS[(i * 2 + (turn ? 3 : 0)) % CARS.length], true);
      sc.pop();
      sc.glow(x + (turn ? -2.5 : 2.5), 0.75, z, 1.1, '#ffe9b0', 0.5);
    }
  }
  // The two street lamps nearest ahead throw their own light on the pavement.
  for (let i = 0, at = Math.floor((kx - 4 - 6) / LAMP) * LAMP + 6; i < 3; i++) {
    const x = at + i * LAMP;
    sc.glow(x, 6.2, -0.75, 1.5, '#ffe2a8', 0.75);
    if (i < 2) sc.light(x, 5.6, -0.6, '#ffd49a', 9.5, 1.5);
  }
  // A few birds, far off.
  for (let i = 0; i < 6; i++) {
    const bx = cx + 70 + i * 13 + (i % 2) * 9 + Math.sin(t * 0.1 + i) * 8, by = 34 + (i % 3) * 5 + Math.sin(t * 0.7 + i * 2) * 0.6, flap = Math.sin(t * 5 + i * 1.7) * 0.5;
    for (const side of [-1, 1]) sc.push().move(bx, by, -170).turnX(side * (0.3 + flap)).box(0, 0, side * 0.75, 0.4, 0.07, 1.5, '#3c1854').pop();
  }

  // The skater. A warm lamp that only he has keeps him out of his own shade.
  sc.light(kx - 2.6, ky + 2.2, 2.4, '#ffc4a0', 8, 1.5);
  if (k.mode === 'bail') m.joints = wipeout(sc, s, m, L, t, dt, snap);
  else m.joints = rider(sc, s, m, L, t, dt, snap, !(k.safe > 0 && Math.floor(t * 12) % 2));
  if (!snap) {
    if (k.mode === 'grind') {
      // Sparks from the truck on the rail, and their light.
      if (Math.random() < 0.85) sparks(2);
      sc.light(kx, ky + 0.2, 0.3, '#ffb040', 3.5, 1.6 + Math.random() * 1.2);
      sc.glow(kx - 0.25, ky + 0.02, 0.05, 0.3 + Math.random() * 0.2, '#ffd23a', 0.8);
    }
    if (k.manual > 0 && Math.random() < 0.3) fx.add({ kind: 'puff', x: kx - 0.42, y: ky + 0.04, z: 0, vx: -1 - Math.random() * 2, vy: 0.5 + Math.random(), vz: (Math.random() - 0.5) * 0.6, life: 0.35, size: 0.1, color: '#ffe2c4', drag: 2 });
    // Leaves and paper on the pavement lift as he goes by.
    if (k.mode !== 'bail' && (m.leaf -= dt) <= 0) {
      m.leaf = 0.25 + Math.random() * 0.4;
      fx.add({ kind: 'chip', x: kx + 0.5 + Math.random() * 2.5, y: fl + 0.03, z: (Math.random() - 0.5) * 2.4, vx: vx * (0.25 + Math.random() * 0.4), vy: 1 + Math.random() * 1.6, vz: (Math.random() - 0.5) * 2.4, grav: 4.5, drag: 1.4, life: 2.2, size: 0.085, color: any(['#d9a23a', '#b5652a', '#f4ead2', '#8a9a3a']), spin: 11, floor: fl, shrink: false });
    }
  }
  fx.draw(sc);
  // The words over the world.
  const [px, py] = sc.project(kx, ky, 0), gy = sc.project(kx, fl, 0)[1];
  view.fx.draw(g);
  if (view.demo) return;
  // The name of the trick, big, as it lands.
  if (s.pop && s.t - s.pop.at < 0.9) {
    const p = (s.t - s.pop.at) / 0.9, pop = ease.back(clamp(p * 6, 0, 1));
    g.save();
    g.globalAlpha = p > 0.6 ? (1 - p) / 0.4 : 1;
    g.translate(clamp(px + 380, 300, W - 420), clamp(py - 150 - p * 40, 300, 700));
    g.scale(pop, pop);
    inked(g, s.pop.name.toUpperCase(), 0, 0, 72, '#fff');
    g.restore();
  }
  if (k.mode === 'bail' && k.bailT < 1.1) {
    const p = k.bailT / 1.1;
    g.save();
    g.globalAlpha = p > 0.7 ? (1 - p) / 0.3 : 1;
    g.translate(clamp(px + 380, 300, W - 420), 470 - p * 30);
    g.scale(ease.back(clamp(p * 6, 0, 1)), ease.back(clamp(p * 6, 0, 1)));
    inked(g, 'BAIL', 0, 0, 96, '#ff6b7a');
    g.restore();
  }
  hud(g, s, t, px, gy);
}

export default {
  id: 'skate',
  name: 'Skate',
  tagline: 'One tap, one trick',
  options: [
    { key: 'mode', label: 'Mode', values: ['Run', 'Endless'], start: 0 },
    { key: 'speed', label: 'Speed', values: ['Chill', 'Normal', 'Fast'], start: 1 },
  ],
  create, step, draw,
  bot: makeBot(0.85),
  peek,
  bestLabel: n => 'Best  ' + fmt(n),
};
