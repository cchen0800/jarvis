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
import { W, H, DT, TAU, clamp, lerp, approach, ease, rnd, range, pick, emit, sky, glow, disc, poly, rr, label, big, bar, legend } from './kit.js';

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
// The street is seen from the side and a little from above. SX, GY is where
// the wheels are on the board. The pavement shows NEAR pixels in front of
// that line and BACK pixels behind it.
const SX = 430, GY = 852, NEAR = 16, BACK = 20;
const SUN = [1340, 612];
const COL = { skin: '#f3c9a4', tee: '#fbf4e6', pants: '#e3a93f', dark: '#b97f2c', shoe: '#231531', sole: '#fff6e2', hat: '#e8443b', grip: '#241a38', wood: '#f0cf9c', under: '#ff4f7a', wheel: '#fff3d4' };
const mem = new WeakMap();
let art = null;

// The far things are painted once, each on its own wide sheet. A frame
// only slides the sheets by: far ones slowly, near ones fast.
function paint(doc) {
  const sheet = (w, h) => { const c = doc.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };
  const dice = { seed: 1977 }, r = (lo, hi) => lo + rnd(dice) * (hi - lo);
  const fade = (g, y0, y1, top, low) => { const f = g.createLinearGradient(0, y0, 0, y1); f.addColorStop(0, top); f.addColorStop(1, low); return f; };

  // The sky, the sun and the clouds.
  const [skyC, a] = sheet(W, H);
  sky(a, [[0, '#17103f'], [0.14, '#34195f'], [0.28, '#6f2a78'], [0.4, '#bb4180'], [0.5, '#ee6763'], [0.58, '#ff9552'], [0.66, '#ffbe68'], [0.74, '#ffdc92'], [1, '#ffdc92']]);
  let f = a.createRadialGradient(SUN[0], SUN[1], 0, SUN[0], SUN[1], 800);
  f.addColorStop(0, 'rgba(255,240,186,.95)');
  f.addColorStop(0.16, 'rgba(255,208,128,.6)');
  f.addColorStop(0.45, 'rgba(255,146,98,.2)');
  f.addColorStop(1, 'rgba(255,110,100,0)');
  a.fillStyle = f;
  a.fillRect(0, 0, W, H);
  const cloud = (cx, cy, w, h, top, low) => {
    a.fillStyle = fade(a, cy - h, cy + h, top, low);
    for (let i = 0; i < 10; i++) {
      a.beginPath();
      a.ellipse(cx + r(-w, w) * 0.5, cy + r(-h, h) * 0.45, r(w * 0.18, w * 0.5), r(h * 0.25, h * 0.6), 0, 0, TAU);
      a.fill();
    }
  };
  for (let i = 0; i < 7; i++) cloud(r(0, W), r(70, 300), r(260, 620), r(12, 30), 'rgba(104,62,150,.42)', 'rgba(255,128,156,.5)');
  for (let i = 0; i < 6; i++) cloud(r(0, W), r(330, 470), r(240, 560), r(9, 22), 'rgba(176,70,134,.46)', 'rgba(255,176,112,.72)');
  for (let i = 0; i < 4; i++) cloud(SUN[0] + r(-620, 520), r(480, 560), r(220, 420), r(5, 11), 'rgba(255,170,120,.6)', 'rgba(255,232,170,.85)');
  // A few birds, far off.
  a.strokeStyle = 'rgba(60,24,84,.7)';
  a.lineWidth = 2.5;
  a.lineCap = 'round';
  for (const [x, y, wide] of [[620, 318, 13], [668, 300, 10], [702, 330, 9], [1004, 250, 12], [1046, 268, 9], [248, 402, 10]]) {
    a.beginPath();
    a.moveTo(x - wide, y - wide * 0.3);
    a.quadraticCurveTo(x - wide * 0.4, y - wide * 0.7, x, y);
    a.quadraticCurveTo(x + wide * 0.4, y - wide * 0.7, x + wide, y - wide * 0.3);
    a.stroke();
  }
  f = a.createRadialGradient(SUN[0], SUN[1] - 34, 8, SUN[0], SUN[1], 126);
  f.addColorStop(0, '#fffef2');
  f.addColorStop(1, '#ffeaa8');
  a.fillStyle = f;
  a.beginPath();
  a.arc(SUN[0], SUN[1], 124, 0, TAU);
  a.fill();

  // The far hills, with the white sign and the observatory.
  const [hills, b] = sheet(2400, 360);
  const ridge = (parts, base) => x => base + parts.reduce((n, [amp, turns, at]) => n + amp * Math.sin((TAU * turns * x) / 2400 + at), 0);
  const hill = (top, c0, c1) => {
    b.fillStyle = fade(b, 60, 330, c0, c1);
    b.beginPath();
    b.moveTo(0, 360);
    for (let x = 0; x <= 2400; x += 8) b.lineTo(x, top(x));
    b.lineTo(2400, 360);
    b.fill();
  };
  const back = ridge([[40, 2, 0.3], [22, 5, 1.7], [9, 11, 0.4]], 138), front = ridge([[34, 3, 2.1], [18, 7, 0.9], [7, 17, 2.8]], 196);
  hill(back, '#c2648e', '#f09a7c');
  b.fillStyle = 'rgba(255,240,226,.9)';
  const dome = 1668, dy = back(dome);
  b.fillRect(dome - 30, dy - 9, 60, 11);
  for (const [ox, rad] of [[0, 10], [-24, 6], [24, 6]]) { b.beginPath(); b.arc(dome + ox, dy - 9, rad, Math.PI, 0); b.fill(); }
  hill(front, '#8c4689', '#c96c80');
  b.fillStyle = 'rgba(255,246,234,.92)';
  // The white letters of the sign, too small to read, in a row on the slope.
  let low = 0;
  for (let x = 780; x < 930; x += 10) low = Math.max(low, front(x));
  for (let i = 0; i < 9; i++) b.fillRect(788 + i * 15, low + 12 + r(-1.5, 1.5), 10, 15);
  b.strokeStyle = 'rgba(74,30,84,.85)';
  b.lineWidth = 2;
  for (const x of [282, 304, 331]) { b.beginPath(); b.moveTo(x, front(x) + 2); b.lineTo(x, front(x) - r(26, 46)); b.stroke(); }

  // Downtown, in one colour that goes pale toward the ground.
  const [city, c] = sheet(2800, 480);
  c.fillStyle = fade(c, 20, 440, '#4f256c', '#a85a80');
  const lit = [];
  const block = (x, w, h, crown) => {
    const top = 410 - h;
    c.fillRect(x, top, w, 480 - top);
    if (crown === 1) c.fillRect(x + w * 0.2, top - 16, w * 0.6, 16);
    else if (crown === 2) { c.fillRect(x + w * 0.3, top - 12, w * 0.4, 12); c.fillRect(x + w / 2 - 1.5, top - 54, 3, 42); }
    else if (crown === 3) { c.beginPath(); c.arc(x + w / 2, top, w / 2, Math.PI, 0); c.fill(); }
    else if (crown === 4) { c.beginPath(); c.moveTo(x, top); c.lineTo(x + w, top - 22); c.lineTo(x + w, top); c.fill(); }
    else if (crown === 5) { c.fillRect(x + 6, top - 10, w - 12, 10); c.fillRect(x + 14, top - 20, w - 28, 10); c.fillRect(x + w / 2 - 6, top - 36, 12, 16); }
    lit.push([x, top, w, h]);
  };
  for (let x = 0; x < 2800;) { const w = Math.min(2800 - x, r(54, 130)); block(x, w + 1, r(22, 78), 0); x += w; }
  for (let i = 0; i < 22; i++) {
    const off = (rnd(dice) + rnd(dice) + rnd(dice) - 1.5) * 520, w = r(46, 88);
    block(1400 + off - w / 2, w, (130 + 250 * Math.exp(-((off / 300) ** 2))) * r(0.6, 1), Math.floor(r(0, 6)));
  }
  for (const [x, top, w, h] of lit) {
    if (h > 110) { c.fillStyle = 'rgba(255,176,132,.26)'; c.fillRect(x + w - 4, top, 4, h); }
    c.fillStyle = 'rgba(255,222,160,.5)';
    for (let wx = x + 6; wx < x + w - 6; wx += 10) for (let wy = top + 10; wy < 400; wy += 14) if (rnd(dice) < 0.16) c.fillRect(wx, wy, 4, 6);
  }

  // The low town: roofs, a billboard or two, poles and their wires.
  const [town, d] = sheet(3200, 340);
  d.fillStyle = fade(d, 60, 320, '#391a59', '#5d2b6c');
  const roofs = [];
  for (let x = 0; x < 3200;) {
    const w = Math.min(3200 - x, r(170, 400)), h = r(56, 150), top = 262 - h, kind = Math.floor(r(0, 4));
    d.fillRect(x, top, w + 1, 340 - top);
    if (kind === 0) d.fillRect(x + w * 0.15, top - 14, w * 0.3, 14);
    if (kind === 1) { d.beginPath(); d.moveTo(x - 4, top); d.lineTo(x + w / 2, top - 44); d.lineTo(x + w + 4, top); d.fill(); }
    if (kind === 2) { d.fillRect(x + w * 0.6, top - 34, 5, 34); d.fillRect(x + w * 0.6 - 14, top - 46, 34, 16); }
    roofs.push([x, top, w, h]);
    x += w;
  }
  for (const [x, top, w, h] of roofs) {
    d.fillStyle = 'rgba(255,170,120,.2)';
    d.fillRect(x, top, w, 3);
    d.fillStyle = 'rgba(255,214,150,.62)';
    for (let wx = x + 22; wx < x + w - 30; wx += 46) if (rnd(dice) < 0.3 && h > 80) d.fillRect(wx, top + 22, 18, 22);
  }
  for (const x of [520, 1710, 2630]) {
    d.fillStyle = '#2c1349';
    d.fillRect(x + 30, 60, 7, 200);
    d.fillRect(x + 150, 60, 7, 200);
    d.fillStyle = '#f58f66';
    d.fillRect(x, 28, 190, 78);
    d.fillStyle = fade(d, 28, 106, '#ffd08a', '#f0706e');
    d.fillRect(x + 6, 34, 178, 66);
    d.fillStyle = 'rgba(64,26,86,.8)';
    d.beginPath();
    d.arc(x + 60, 100, 38, Math.PI, 0);
    d.fill();
    d.fillRect(x + 112, 52, 56, 8);
    d.fillRect(x + 112, 68, 40, 8);
  }
  d.strokeStyle = '#2a1247';
  d.fillStyle = '#2a1247';
  for (let i = -1; i < 8; i++) {
    const x = 180 + i * 400;
    d.fillRect(x - 4, 20, 8, 250);
    d.fillRect(x - 34, 30, 68, 5);
    d.fillRect(x - 26, 48, 52, 4);
    d.lineWidth = 1.6;
    for (const [ox, oy] of [[-30, 30], [30, 30], [-22, 48]]) {
      d.beginPath();
      d.moveTo(x + ox, oy);
      d.quadraticCurveTo(x + ox + 200, oy + 34, x + ox + 400, oy);
      d.stroke();
    }
  }

  // The palms, and a few street lamps.
  const [palms, e] = sheet(3200, 680);
  const INK = '#1b0c35', RIM = 'rgba(255,160,104,.5)';
  for (let i = 0; i < 15; i++) {
    const x = 110 + i * 205 + r(-60, 60), tall = r(300, 590), lean = r(-46, 46), size = r(54, 84), tx = x + lean, ty = 660 - tall;
    e.fillStyle = INK;
    e.beginPath();
    e.moveTo(x - 7, 680);
    e.quadraticCurveTo(x + lean * 0.15 - 5, 660 - tall * 0.5, tx - 3, ty);
    e.lineTo(tx + 3, ty);
    e.quadraticCurveTo(x + lean * 0.15 + 6, 660 - tall * 0.5, x + 8, 680);
    e.fill();
    e.strokeStyle = RIM;
    e.lineWidth = 2;
    e.beginPath();
    e.moveTo(x + 7, 660);
    e.quadraticCurveTo(x + lean * 0.15 + 5, 660 - tall * 0.5, tx + 3, ty + 6);
    e.stroke();
    e.strokeStyle = INK;
    e.lineCap = 'round';
    for (let n = 0; n < 15; n++) {
      const at = -Math.PI * ((n + 0.5) / 15) + r(-0.12, 0.12), len = size * r(0.8, 1.2), flat = 1 - Math.abs(Math.sin(at));
      const ex = tx + Math.cos(at) * len, ey = ty + Math.sin(at) * len * 0.7 + flat * len * 0.55;
      e.lineWidth = r(4, 7);
      e.beginPath();
      e.moveTo(tx, ty);
      e.quadraticCurveTo(tx + Math.cos(at) * len * 0.6, ty + Math.sin(at) * len * 0.9 - 8, ex, ey);
      e.stroke();
    }
    e.beginPath();
    e.ellipse(tx, ty + 9, 9, 15, 0, 0, TAU);
    e.fill();
  }
  for (const x of [640, 1700, 2760]) {
    e.fillStyle = INK;
    e.fillRect(x - 4, 330, 8, 350);
    e.fillRect(x - 4, 326, 84, 7);
    rr(e, x + 56, 330, 40, 12, 5);
    e.fill();
    glow(e, x + 76, 344, 46, '#ffe2a8', 0.8);
  }

  // The far side of the street: a wall, hedges, parked cars, a bus stop.
  const [near, n] = sheet(3840, 400);
  const ROAD = 232;
  n.fillStyle = '#2c1549';
  n.fillRect(0, ROAD - 58, 3840, 60);
  n.fillStyle = '#24113f';
  for (let x = 0; x < 3840; x += 320) n.fillRect(x, ROAD - 66, 16, 68);
  n.fillStyle = '#213050';
  for (let i = 0; i < 26; i++) { const x = r(120, 3720), w = r(50, 110); n.beginPath(); n.ellipse(x, ROAD - 58, w, r(18, 40), 0, Math.PI, 0); n.fill(); }
  n.fillStyle = 'rgba(255,170,120,.3)';
  n.fillRect(0, ROAD - 59, 3840, 2);
  n.fillStyle = fade(n, ROAD, 400, '#402457', '#2a163f');
  n.fillRect(0, ROAD, 3840, 400 - ROAD);
  const glass = () => fade(n, ROAD - 120, ROAD - 50, 'rgba(255,196,140,.85)', 'rgba(214,110,150,.7)');
  const wheel = (x, rad) => { disc(n, x, ROAD - rad + 2, rad, '#160a27'); disc(n, x, ROAD - rad + 2, rad * 0.45, '#70527f'); };
  const car = (x, len, tall, color, kind) => {
    const y = ROAD - 8, low = tall * 0.56;
    n.fillStyle = 'rgba(16,6,30,.5)';
    n.beginPath();
    n.ellipse(x + len / 2 - 30, ROAD + 5, len * 0.56, 9, 0, 0, TAU);
    n.fill();
    const cab = kind === 'van' ? [0.04, 0.12, 0.92, 0.99] : kind === 'truck' ? [0.3, 0.37, 0.6, 0.64] : [0.2, 0.32, 0.68, 0.84];
    n.fillStyle = color;
    rr(n, x, y - low, len, low, 16);
    n.fill();
    poly(n, [[x + len * cab[0], y - low + 4], [x + len * cab[1], y - tall], [x + len * cab[2], y - tall], [x + len * cab[3], y - low + 4]], color);
    n.fillStyle = glass();
    n.beginPath();
    n.moveTo(x + len * (cab[0] + 0.035), y - low + 2);
    n.lineTo(x + len * (cab[1] + 0.02), y - tall + 9);
    n.lineTo(x + len * (cab[2] - 0.02), y - tall + 9);
    n.lineTo(x + len * (cab[3] - 0.035), y - low + 2);
    n.fill();
    n.fillStyle = color;
    n.fillRect(x + len * ((cab[1] + cab[2]) / 2) - 4, y - tall + 6, 8, tall - low);
    wheel(x + len * 0.19, tall * 0.25);
    wheel(x + len * 0.8, tall * 0.25);
    n.strokeStyle = 'rgba(255,206,150,.75)';
    n.lineWidth = 3;
    n.beginPath();
    n.moveTo(x + len * cab[1] + 6, y - tall + 1);
    n.lineTo(x + len * cab[2], y - tall + 1);
    n.stroke();
    n.beginPath();
    n.moveTo(x + len * cab[3] + 4, y - low + 1);
    n.lineTo(x + len - 14, y - low + 1);
    n.stroke();
    disc(n, x + len - 6, y - low * 0.6, 5, '#ffe9b0');
    disc(n, x + 6, y - low * 0.6, 5, '#ff5d5d');
  };
  car(140, 330, 112, '#3d7890', 'car');
  car(800, 360, 150, '#9a86a6', 'van');
  car(1790, 320, 108, '#9b4458', 'car');
  car(2240, 380, 124, '#b98a3c', 'truck');
  car(3380, 330, 112, '#6a5aa0', 'car');
  // The bus stop, with its lit panel.
  n.fillStyle = '#1d0f36';
  n.fillRect(1300, ROAD - 150, 8, 150);
  n.fillRect(1520, ROAD - 150, 8, 150);
  n.fillRect(1284, ROAD - 158, 262, 10);
  n.fillRect(1330, ROAD - 46, 150, 8);
  n.fillRect(1340, ROAD - 46, 6, 46);
  n.fillRect(1464, ROAD - 46, 6, 46);
  n.fillStyle = 'rgba(255,214,170,.16)';
  n.fillRect(1308, ROAD - 148, 212, 100);
  n.fillStyle = fade(n, ROAD - 140, ROAD - 30, '#ffe0a6', '#ff9c7a');
  n.fillRect(1548, ROAD - 140, 66, 112);
  n.fillStyle = '#1d0f36';
  n.fillRect(1576, ROAD - 28, 10, 28);
  glow(n, 1581, ROAD - 84, 120, '#ffc890', 0.5);
  // A taco truck.
  n.fillStyle = '#ab9bb2';
  rr(n, 2700, ROAD - 168, 400, 160, 14);
  n.fill();
  n.fillStyle = '#e3563f';
  n.fillRect(2700, ROAD - 70, 400, 22);
  n.fillStyle = fade(n, ROAD - 150, ROAD - 80, '#ffe7a8', '#ffb46a');
  n.fillRect(2760, ROAD - 150, 190, 72);
  n.fillStyle = '#e3563f';
  poly(n, [[2748, ROAD - 150], [2962, ROAD - 150], [2984, ROAD - 176], [2726, ROAD - 176]], '#e3563f');
  n.fillStyle = glass();
  n.fillRect(3010, ROAD - 150, 70, 60);
  wheel(2780, 30);
  wheel(3030, 30);
  rr(n, 2776, ROAD - 216, 158, 40, 8);
  n.fillStyle = '#1d0f36';
  n.fill();
  // Dusk over all of it, so nothing here is as bright as a cone.
  n.globalCompositeOperation = 'source-atop';
  n.fillStyle = 'rgba(46,18,76,.5)';
  n.fillRect(0, 0, 3840, 400);
  n.globalCompositeOperation = 'source-over';
  label(n, 'TACOS', 2855, ROAD - 195, 28, '#ffd98c', 'center', 800);
  glow(n, 2855, ROAD - 112, 150, '#ffc070', 0.35);

  // Dark at the edges and behind the score.
  const [veil, v] = sheet(W, H);
  f = v.createRadialGradient(W / 2, 600, 560, W / 2, 600, 1300);
  f.addColorStop(0, 'rgba(22,6,44,0)');
  f.addColorStop(1, 'rgba(22,6,44,.5)');
  v.fillStyle = f;
  v.fillRect(0, 0, W, H);
  v.fillStyle = fade(v, 0, 250, 'rgba(14,6,34,.42)', 'rgba(14,6,34,0)');
  v.fillRect(0, 0, W, 250);
  return { sky: skyC, hills, city, town, palms, near, veil };
}
// Lays a wide sheet across the board, again and again, moved along by `at`.
function strip(g, sheet, at, y) {
  const w = sheet.width;
  for (let x = -(((at % w) + w) % w); x < W; x += w) g.drawImage(sheet, x, y);
}

// The line of the ground between two places on the street, as points.
function profile(s, from, to) {
  let x = from;
  for (const p of s.street) if (p.to !== undefined && p.x0 < from && p.x1 > from) x = p.x0 - 1;
  const pts = [[x, floor(s, x)]];
  for (const p of s.street) {
    if (p.to === undefined || p.x1 < x || p.x0 > to) continue;
    pts.push([p.x0, p.from]);
    if (p.kind === 'stairs') for (let i = 0; i < p.steps; i++) pts.push([p.x0 + i * RUN, p.from - i * RISE], [p.x0 + i * RUN, p.from - (i + 1) * RISE]);
    if (p.kind === 'kicker') pts.push([p.x1, p.from + p.h]);
    pts.push([p.x1, p.to]);
  }
  pts.push([to, pts[pts.length - 1][0] < to ? floor(s, to) : pts[pts.length - 1][1]]);
  return pts;
}
function path(g, pts, dy = 0, joined = false) {
  pts.forEach(([x, y], i) => (i || joined ? g.lineTo(x, y + dy) : g.moveTo(x, y + dy)));
}
function ground(g, s, X, Y, left, right) {
  const pts = profile(s, left, right).map(([x, z]) => [X(x), Y(z)]), end = pts[pts.length - 1][0], top = GY - 240;
  // The side of the pavement, down to the bottom of the board.
  const face = g.createLinearGradient(0, GY, 0, H);
  face.addColorStop(0, '#4c2a66');
  face.addColorStop(0.45, '#2d1747');
  face.addColorStop(1, '#170b2b');
  g.fillStyle = face;
  g.beginPath();
  g.moveTo(pts[0][0], H + 20);
  path(g, pts, NEAR, true);
  g.lineTo(end, H + 20);
  g.fill();
  // The top of the pavement, lit from the far side.
  const lit = g.createLinearGradient(0, top, 0, GY + 140);
  lit.addColorStop(0, '#ffc39a');
  lit.addColorStop(1, '#e08f7c');
  g.fillStyle = lit;
  g.beginPath();
  path(g, pts, NEAR);
  for (let i = pts.length - 1; i >= 0; i--) g.lineTo(pts[i][0], pts[i][1] - BACK);
  g.fill();
  g.lineJoin = 'miter';
  g.lineCap = 'butt';
  const edge = (dy, wide, color) => { g.strokeStyle = color; g.lineWidth = wide; g.beginPath(); path(g, pts, dy); g.stroke(); };
  edge(-BACK + 1, 2, 'rgba(255,236,200,.75)');
  // The kerb: a pale lip, then the red paint of a no-parking zone.
  edge(NEAR + 5, 10, '#a56c92');
  edge(NEAR + 19, 18, '#c23a4f');
  edge(NEAR + 29, 2, 'rgba(20,8,36,.5)');
  edge(NEAR + 96, 2, 'rgba(255,255,255,.05)');
  // The joints between the slabs.
  g.strokeStyle = 'rgba(126,60,92,.34)';
  g.lineWidth = 2;
  g.beginPath();
  for (let x = Math.ceil(left / 260) * 260; x < right; x += 260) {
    if (s.street.some(p => p.to !== undefined && p.kind !== 'bank' && x > p.x0 - 12 && x < p.x1 + 12)) continue;
    const y = Y(floor(s, x));
    g.moveTo(X(x) + 4, y - BACK + 2);
    g.lineTo(X(x) - 5, y + NEAR);
    g.moveTo(X(x) - 5, y + NEAR + 30);
    g.lineTo(X(x) - 5, y + NEAR + 150);
  }
  g.stroke();
}
// A long evening shadow: it falls to the left, away from the sun.
function shade(g, x, y, wide, alpha = 0.3) {
  g.fillStyle = `rgba(58,18,74,${alpha})`;
  g.beginPath();
  g.ellipse(x - wide * 0.72, y + 5, wide, 7, 0, 0, TAU);
  g.fill();
}

// ------------------------------------------------------------- the pieces
function cone(g, x, y, lean = 0) {
  g.save();
  g.translate(x, y);
  g.rotate(lean);
  rr(g, -24, -9, 48, 10, 3);
  g.fillStyle = '#d5501c';
  g.fill();
  poly(g, [[-15, -9], [-5, -62], [5, -62], [15, -9]], '#ff7a1f');
  poly(g, [[2, -62], [5, -62], [15, -9], [8, -9]], '#ffab55');
  poly(g, [[-10.5, -33], [-7.7, -48], [7.7, -48], [10.5, -33]], '#fff6e6');
  g.restore();
}
// A thing to jump is drawn a little bigger than it is, so the eye finds it
// early and a near miss is still a miss.
function block(g, p, x, y, t) {
  const mid = x + p.w / 2, flat = p.hit ? 1 : 0;
  shade(g, mid, y, p.w * 0.9 + 36, 0.3);
  if (!p.hit) glow(g, mid, y - p.h * 0.55, p.h * 1.5 + p.w * 0.4, '#ffe6b8', 0.3);
  g.save();
  g.translate(mid, y);
  g.scale(1.18, 1.18);
  if (p.look === 'cone') cone(g, flat * 26, 0, flat * 1.45);
  else if (p.look === 'cones') [-40, 0, 40].forEach((dx, i) => cone(g, dx + flat * (16 + i * 8), 0, flat * (1.3 + i * 0.12)));
  else blockArt(g, p, flat, t);
  g.restore();
}
function blockArt(g, p, flat, t) {
  g.save();
  if (p.look === 'hydrant') {
    rr(g, -18, -9, 36, 9, 2);
    g.fillStyle = '#d99a1e';
    g.fill();
    rr(g, -13, -58, 26, 52, 5);
    g.fillStyle = '#ffcf33';
    g.fill();
    g.fillStyle = '#ffe98a';
    g.fillRect(4, -56, 6, 48);
    rr(g, -21, -44, 42, 13, 4);
    g.fillStyle = '#f2b824';
    g.fill();
    g.beginPath();
    g.arc(0, -57, 14, Math.PI, 0);
    g.fillStyle = '#ffcf33';
    g.fill();
    rr(g, -5, -70, 10, 8, 2);
    g.fillStyle = '#d99a1e';
    g.fill();
  } else if (p.look === 'bin') {
    g.rotate(flat * 1.4);
    disc(g, -17, -6, 7, '#1b1030');
    disc(g, 17, -6, 7, '#1b1030');
    poly(g, [[-24, -6], [-28, -75], [28, -75], [24, -6]], '#2f80e4');
    poly(g, [[10, -6], [12, -75], [28, -75], [24, -6]], '#63a6f5');
    rr(g, -31, -86, 62, 13, 4);
    g.fillStyle = '#1c5cb4';
    g.fill();
    g.fillStyle = 'rgba(255,255,255,.8)';
    g.fillRect(-14, -52, 20, 5);
    g.fillRect(-14, -42, 20, 5);
  } else {
    // A roadwork barrier: two striped boards on a frame, and a lamp.
    g.rotate(flat * 1.35);
    g.strokeStyle = '#33214f';
    g.lineWidth = 6;
    g.lineCap = 'round';
    g.beginPath();
    for (const side of [-1, 1]) { g.moveTo(side * 42, 0); g.lineTo(side * 34, -64); g.moveTo(side * 26, 0); g.lineTo(side * 34, -64); }
    g.stroke();
    for (const top of [-62, -34]) {
      g.save();
      rr(g, -45, top, 90, 19, 3);
      g.fillStyle = '#fff6e6';
      g.fill();
      g.clip();
      g.fillStyle = '#ff7a1f';
      for (let i = -3; i < 5; i++) poly(g, [[i * 22 - 45, top + 19], [i * 22 - 34, top + 19], [i * 22 - 15, top], [i * 22 - 26, top]], '#ff7a1f');
      g.restore();
    }
    disc(g, 34, -70, 7, '#ffb21f');
    if (!p.hit && Math.sin(t * 7) > 0) glow(g, 34, -70, 30, '#ffc24a', 0.8);
  }
  g.restore();
}
function rail(g, s, p, X, Y) {
  const x0 = X(p.x0), x1 = X(p.x1), y0 = Y(p.y0), y1 = Y(p.y1), len = x1 - x0;
  if (p.round) {
    // A steel bar on posts.
    const at = k => [lerp(x0, x1, k), lerp(y0, y1, k)];
    shade(g, x0 + len / 2, Y(floor(s, (p.x0 + p.x1) / 2)), len * 0.5 + 40, 0.2);
    g.strokeStyle = '#3a2459';
    g.lineWidth = 7;
    g.lineCap = 'butt';
    g.beginPath();
    for (let n = Math.max(2, Math.round(len / 190)), i = 0; i <= n; i++) {
      const k = lerp(0.04, 0.96, i / n), [x, y] = at(k);
      g.moveTo(x, y);
      g.lineTo(x, Y(floor(s, lerp(p.x0, p.x1, k))) + 2);
    }
    g.stroke();
    g.lineCap = 'round';
    for (const [dy, wide, color] of [[2, 11, '#c9891c'], [0, 9, '#ffc933'], [-2.5, 3, '#fff3b8']]) {
      g.strokeStyle = color;
      g.lineWidth = wide;
      g.beginPath();
      g.moveTo(x0, y0 + dy);
      g.lineTo(x1, y1 + dy);
      g.stroke();
    }
    return;
  }
  const base = Y(p.y0 - TOPS[p.look]) + 5, back = p.look === 'curb' ? 9 : 13;
  shade(g, x0 + len * 0.36, base - 3, len * 0.5 + 30, 0.24);
  if (p.look === 'bench') {
    g.fillStyle = '#2a183f';
    for (const x of [x0 + 26, x1 - 36]) { g.fillRect(x, y0 + 8, 10, base - y0 - 8); g.fillRect(x - 8, base - 6, 26, 6); }
    rr(g, x0, y0 - back, len, back + 2, 3);
    g.fillStyle = '#f2b871';
    g.fill();
    g.fillStyle = 'rgba(120,60,40,.35)';
    for (const dy of [-9, -5]) g.fillRect(x0 + 3, y0 + dy, len - 6, 1.5);
    rr(g, x0, y0, len, 11, 3);
    g.fillStyle = '#b06f3c';
    g.fill();
    g.fillStyle = '#ffe2ae';
    g.fillRect(x0 + 2, y0 - 1, len - 4, 3);
    return;
  }
  const red = p.look === 'curb';
  g.fillStyle = red ? '#ffe37a' : '#ffd0aa';
  g.fillRect(x0, y0 - back, len, back);
  const front = g.createLinearGradient(0, y0, 0, base);
  front.addColorStop(0, red ? '#f4b92c' : '#9a7aa6');
  front.addColorStop(1, red ? '#c9831f' : '#69497f');
  g.fillStyle = front;
  g.fillRect(x0, y0, len, base - y0);
  g.fillStyle = 'rgba(40,14,56,.22)';
  for (let x = x0 + 150; x < x1 - 40; x += 150) g.fillRect(x, y0 - back, 2, base - y0 + back);
  // The metal edge that a board slides on.
  g.fillStyle = red ? '#fff6c4' : '#ffd94d';
  g.fillRect(x0, y0 - 2, len, red ? 3 : 5);
  g.fillStyle = 'rgba(30,10,46,.3)';
  g.fillRect(x1 - 3, y0, 3, base - y0);
}
function patch(g, p, x0, x1, y) {
  // Grass or gravel across the pavement.
  const grass = p.look === 'grass', fill = g.createLinearGradient(0, y - BACK, 0, y + NEAR);
  fill.addColorStop(0, grass ? '#a6d655' : '#6d5488');
  fill.addColorStop(1, grass ? '#4f9a45' : '#4a3566');
  g.fillStyle = fill;
  g.fillRect(x0, y - BACK, x1 - x0, BACK + NEAR);
  g.fillStyle = grass ? '#3d7a3c' : '#38264f';
  g.fillRect(x0, y + NEAR, x1 - x0, 12);
  g.fillStyle = 'rgba(40,14,56,.3)';
  g.fillRect(x0 - 3, y - BACK, 3, BACK + NEAR);
  g.fillRect(x1, y - BACK, 3, BACK + NEAR);
  const dice = { seed: p.id * 7919 };
  for (let x = x0 + 6; x < x1 - 6; x += 13) {
    const dy = rnd(dice) * (BACK + NEAR - 6) - BACK + 6, tall = 7 + rnd(dice) * 9;
    if (grass) poly(g, [[x - 4, y + dy], [x, y + dy - tall], [x + 2, y + dy - 2], [x + 6, y + dy - tall * 0.8], [x + 7, y + dy]], rnd(dice) < 0.5 ? '#c4ea6c' : '#6fb44a');
    else { g.fillStyle = rnd(dice) < 0.5 ? '#d9c6e6' : '#2c1c42'; g.fillRect(x + rnd(dice) * 8, y + dy, 5, 4); g.fillRect(x - 4, y + dy - 7, 3, 3); }
  }
  // Dug-up road has a striped board at each end.
  if (!grass) for (const x of [x0 - 5, x1 - 5]) {
    g.save();
    rr(g, x, y - BACK - 20, 10, BACK + NEAR + 16, 3);
    g.fillStyle = '#fff6e6';
    g.fill();
    g.clip();
    for (let i = 0; i < 5; i++) poly(g, [[x, y - BACK - 20 + i * 14], [x + 10, y - BACK - 26 + i * 14], [x + 10, y - BACK - 19 + i * 14], [x, y - BACK - 13 + i * 14]], '#ff7a1f');
    g.restore();
  }
  if (grass) for (let x = x0 + 8; x < x1 - 8; x += 17) poly(g, [[x - 5, y - BACK + 1], [x - 1, y - BACK - 9], [x + 2, y - BACK - 2], [x + 6, y - BACK - 11], [x + 8, y - BACK + 1]], '#8fcf4f');
}
function stairs(g, p, X, Y) {
  // The steps, drawn clean over the kerb paint: each tread lit, each side dark.
  const y0 = Y(p.from), y1 = Y(p.to), x0 = X(p.x0), x1 = X(p.x1);
  poly(g, [[x0 - 12, y0 + NEAR - 1], [x1 + 2, y1 + NEAR - 1], [x1 + 2, y1 + NEAR + 30], [x0 + 12, y0 + NEAR + 62], [x0 - 12, y0 + NEAR + 30]], '#48275f');
  for (let i = 0; i < p.steps; i++) {
    const x = x0 + i * RUN, y = y0 + (i + 1) * RISE;
    g.fillStyle = i % 2 ? '#f6b08c' : '#ffc39c';
    g.fillRect(x, y - BACK, RUN + 1, BACK + NEAR);
    g.fillStyle = '#8f5d8c';
    g.fillRect(x, y + NEAR, RUN + 1, 9);
    g.fillStyle = 'rgba(70,24,80,.34)';
    g.fillRect(x, y - BACK - RISE, 4, BACK + NEAR + RISE);
  }
}
function kicker(g, p, X, Y) {
  // A plywood ramp.
  const x0 = X(p.x0), x1 = X(p.x1), y = Y(p.from), top = y - p.h;
  poly(g, [[x0, y + NEAR], [x1, top + NEAR], [x1, top - BACK], [x0, y - BACK]], '#f6c98a');
  g.strokeStyle = 'rgba(150,84,40,.4)';
  g.lineWidth = 2;
  g.beginPath();
  for (const k of [0.33, 0.66]) { g.moveTo(lerp(x0, x1, k), lerp(y, top, k) - BACK); g.lineTo(lerp(x0, x1, k), lerp(y, top, k) + NEAR); }
  g.stroke();
  poly(g, [[x0, y + NEAR], [x1, top + NEAR], [x1, y + NEAR]], '#b8713f');
  g.strokeStyle = 'rgba(70,30,30,.35)';
  g.beginPath();
  for (const k of [0.4, 0.7]) { g.moveTo(lerp(x0, x1, k), lerp(y, top, k) + NEAR); g.lineTo(lerp(x0, x1, k), y + NEAR); }
  g.stroke();
  g.fillStyle = '#fff1d6';
  g.fillRect(x1 - 5, top - BACK, 5, BACK + NEAR);
}

// ------------------------------------------------------------- the skater, drawn
// The board is a real shape with a length, a width and a kick at each end.
// It turns three ways: `roll` along its length (a kickflip), `yaw` flat (a
// shove-it) and `pitch` nose up (an ollie, a manual).
const TILT_S = 0.27, TILT_C = 0.963;
const DECK = [];
for (let i = 0; i <= 8; i++) { const at = -Math.PI / 2 + (Math.PI * i) / 8; DECK.push([49 + Math.cos(at) * 17, Math.sin(at) * 17]); }
for (let i = 0; i <= 8; i++) { const at = Math.PI / 2 + (Math.PI * i) / 8; DECK.push([-49 + Math.cos(at) * 17, Math.sin(at) * 17]); }
for (const p of DECK) p.push(Math.abs(p[0]) > 40 ? ((Math.abs(p[0]) - 40) / 26) ** 1.4 * 12 : 0);
const WHEELS = [[40, -14, -10], [-40, -14, -10], [40, 14, -10], [-40, 14, -10]];
function turned([px, py, pz], roll, yaw, pitch) {
  const y1 = py * Math.cos(roll) - pz * Math.sin(roll), z1 = py * Math.sin(roll) + pz * Math.cos(roll);
  const x2 = px * Math.cos(yaw) - y1 * Math.sin(yaw), y2 = px * Math.sin(yaw) + y1 * Math.cos(yaw);
  return [x2 * Math.cos(pitch) - z1 * Math.sin(pitch), y2, x2 * Math.sin(pitch) + z1 * Math.cos(pitch)];
}
// Draws the board with its middle at x, y. Gives back where the feet stand.
function board(g, x, y, roll, yaw, pitch) {
  const at = p => { const [px, py, pz] = turned(p, roll, yaw, pitch); return [x + px, y - (pz * TILT_C + py * TILT_S), py]; };
  const up = turned([0, 0, 1], roll, yaw, pitch), top = up[2] * TILT_S - up[1] * TILT_C > 0;
  const wheels = () => {
    const spots = WHEELS.map(at).sort((a, b) => b[2] - a[2]);
    g.strokeStyle = '#b9b3c9';
    g.lineWidth = 4;
    g.lineCap = 'round';
    for (const side of [0, 1]) {
      const [a, b] = [at(WHEELS[side]), at(WHEELS[side + 2])];
      g.beginPath();
      g.moveTo(a[0], a[1]);
      g.lineTo(b[0], b[1]);
      g.stroke();
    }
    for (const [wx, wy] of spots) { disc(g, wx, wy, 8.5, COL.wheel); disc(g, wx, wy, 3, '#c9a56a'); }
  };
  const deck = () => {
    g.beginPath();
    DECK.forEach((p, i) => { const [dx, dy] = at(p); if (i) g.lineTo(dx, dy); else g.moveTo(dx, dy); });
    g.closePath();
    g.fillStyle = top ? COL.grip : COL.under;
    g.fill();
    g.strokeStyle = COL.wood;
    g.lineWidth = 3.5;
    g.lineJoin = 'round';
    g.stroke();
    if (!top) {
      const [a, b] = [at([-34, 0, 0]), at([34, 0, 0])];
      g.strokeStyle = '#ffe14d';
      g.lineWidth = 5;
      g.beginPath();
      g.moveTo(a[0], a[1]);
      g.lineTo(b[0], b[1]);
      g.stroke();
    }
  };
  if (top) { wheels(); deck(); } else { deck(); wheels(); }
  return [at([31, 0, 0]), at([-37, 0, 0])];
}
function limb(g, pts, wide, color) {
  g.strokeStyle = color;
  g.lineWidth = wide;
  g.lineCap = 'round';
  g.lineJoin = 'round';
  g.beginPath();
  path(g, pts);
  g.stroke();
}
// Where the knee goes, for a hip and a foot.
function knee(ax, ay, bx, by, len, side) {
  const dx = bx - ax, dy = by - ay, d = Math.min(len * 2 - 0.5, Math.hypot(dx, dy)) || 1;
  const bend = Math.acos(clamp(d / (2 * len), -1, 1)), dir = Math.atan2(dy, dx) + side * bend;
  return [ax + Math.cos(dir) * len, ay + Math.sin(dir) * len];
}
// The body, from the hips at hx, hy. `feet` is where each ankle is and
// which way that knee bends. Angles of the arms start from straight down.
// With `ink` it draws only a dark edge around the body, so a white shirt
// still shows in front of a white van.
function body(g, hx, hy, P, feet, ink = null) {
  const sx = hx + Math.sin(P.lean) * 58, sy = hy - Math.cos(P.lean) * 58;
  const nx = sx + Math.sin(P.lean * 0.5 + 0.1) * 25, ny = sy - Math.cos(P.lean * 0.5 + 0.1) * 25;
  const bone = (pts, wide, color) => limb(g, pts, ink ? wide + 7 : wide, ink || color);
  const dot = (x, y, rad, color) => disc(g, x, y, ink ? rad + 3.5 : rad, ink || color);
  const arm = (ox, a1, a2) => {
    const ex = sx + ox + Math.sin(a1) * 30, ey = sy + 6 + Math.cos(a1) * 30, wx = ex + Math.sin(a2) * 29, wy = ey + Math.cos(a2) * 29;
    bone([[sx + ox, sy + 6], [ex, ey], [wx, wy]], 11, COL.skin);
    if (!ink) limb(g, [[sx + ox, sy + 6], [lerp(sx + ox, ex, 0.55), lerp(sy + 6, ey, 0.55)]], 15, COL.tee);
    dot(wx, wy, 7, COL.skin);
  };
  arm(-12, P.b1, P.b2);
  for (const [fx, fy, side, ox] of [[...feet[1], -9], [...feet[0], 9]]) {
    const kn = knee(hx + ox, hy, fx, fy, 43, side);
    bone([[hx + ox, hy], kn, [fx, fy]], 17, COL.pants);
    if (!ink) limb(g, [[hx + ox + 4, hy + 2], [kn[0] + 4, kn[1]]], 4, COL.dark);
    g.save();
    g.translate(fx, fy);
    g.rotate(-P.pitch);
    rr(g, -13, -6, 31, 13, 6);
    g.fillStyle = ink || COL.shoe;
    g.fill();
    if (ink) { g.strokeStyle = ink; g.lineWidth = 6; g.stroke(); } else { g.fillStyle = COL.sole; g.fillRect(-11, 5, 27, 3); }
    g.restore();
  }
  bone([[hx, hy - 2], [sx, sy]], 34, COL.tee);
  if (!ink) limb(g, [[hx + 12, hy - 8], [sx + 12, sy + 2]], 4, 'rgba(255,206,140,.75)');
  arm(12, P.f1, P.f2);
  // The head, in a beanie.
  dot(nx, ny, 16, COL.skin);
  if (ink) return dot(nx, ny - 3, 17, ink);
  disc(g, nx + 7, ny + 2, 2.2, '#3a2030');
  g.fillStyle = COL.hat;
  g.beginPath();
  g.arc(nx, ny - 2, 17, Math.PI * 0.98, Math.PI * 2.02);
  g.fill();
  rr(g, nx - 18, ny - 7, 36, 8, 4);
  g.fillStyle = '#c4322f';
  g.fill();
}
const EDGE_INK = '#2a1247';
// The body the skater is moving into, from the state of the run.
function aim(s, t) {
  const k = s.sk, P = { hip: 74, lean: 0.16, shift: 0, f1: 0.5, f2: 1.0, b1: -0.55, b2: -0.2, pitch: 0, yaw: 0, pivot: 0 };
  const slope = Math.atan2(floor(s, k.x + 36) - floor(s, k.x - 36), 72);
  if (k.mode === 'roll') {
    // Knees bend to take a landing, and bend again as a thing to jump comes near.
    const soak = clamp(1 - k.landT / 0.32, 0, 1) ** 1.5;
    const next = s.street.find(p => p.kind !== 'bank' && p.x1 > k.x && !p.done), set = next && next.x0 - k.x < k.v * 0.55 ? 0.6 : 0;
    const bend = Math.max(soak, set);
    Object.assign(P, { pitch: clamp(slope, -0.5, 0.5), hip: 74 - 28 * bend, lean: 0.16 + 0.34 * bend, b1: -0.55 - 0.5 * bend, b2: -0.2 - 0.4 * bend, f1: 0.5 - 0.2 * bend });
    if (k.manual > 0) Object.assign(P, { pitch: P.pitch + 0.3, pivot: -40, hip: 64, lean: -0.08 + Math.sin(t * 9) * 0.05, shift: -16, f1: 1.5, f2: 1.9, b1: -1.25 + Math.sin(t * 7) * 0.12, b2: -0.9 });
    else if (k.pushT < 0.42) Object.assign(P, { hip: 62, lean: 0.5, shift: 8, f1: 0.9, f2: 1.5, b1: -1.0, b2: -1.3 });
  } else if (k.mode === 'air') {
    // Tucked at the top, legs out again for the ground.
    const tuck = clamp(k.airT / 0.14, 0, 1) * (1 - 0.55 * clamp(-k.vz / 760, 0, 1));
    const pop = 0.52 * Math.exp(-k.airT * 5.5) * Math.min(1, k.airT * 30) - 0.12 * clamp(-k.vz / 700, 0, 1);
    Object.assign(P, { hip: 74 - 34 * tuck, lean: 0.3 + 0.1 * tuck, pitch: pop + (k.from === 'kicker' ? 0.3 * Math.exp(-k.airT * 3) : 0), f1: 1.25, f2: 1.75, b1: -1.5, b2: -1.95 });
    if (k.trick) Object.assign(P, { f1: 1.7, f2: 2.2, b1: -1.9, b2: -2.4, hip: P.hip + 6 });
  } else if (k.mode === 'grind') {
    const p = s.street.find(q => q.id === k.rail), down = p ? Math.atan2(p.y1 - p.y0, p.x1 - p.x0) : 0, sway = Math.sin(t * 11) * 0.07;
    Object.assign(P, { hip: 60, lean: 0.2 + sway, pitch: down, f1: 1.1 + sway, f2: 1.5, b1: -1.65 + sway, b2: -2.05 });
    if (k.stance === 'left') Object.assign(P, { yaw: Math.PI / 2, hip: 62, lean: 0.05 + sway, f1: 1.3 - sway, f2: 1.7, b1: -1.35 + sway, b2: -1.8 });
    if (k.stance === 'down') Object.assign(P, { pitch: down + 0.3, pivot: -40, lean: -0.1 + sway, shift: -16 });
    if (k.stance === 'right') Object.assign(P, { pitch: down - 0.3, pivot: 40, lean: 0.4 + sway, shift: 18 });
  }
  return P;
}
function rider(g, s, m, x, y, t, snap, dt) {
  const k = s.sk;
  if (k.mode === 'bail') return wipeout(g, s, x, y);
  const to = aim(s, t), blend = snap || !m.pose ? 1 : 1 - Math.exp(-dt * 16);
  m.pose ??= { ...to };
  for (const key of Object.keys(to)) m.pose[key] = key === 'pivot' ? to[key] : lerp(m.pose[key], to[key], blend);
  const P = m.pose;
  // The flip itself is not eased: it is the board coming round.
  let roll = 0, yaw = P.yaw, drop = 0;
  if (k.trick) {
    const p = clamp(k.trick.t / TRICKS[k.trick.key].time, 0, 1), turn = p * p * (3 - 2 * p) * 0.7 + p * 0.3;
    if (k.trick.key === 'left') roll = TAU * turn;
    if (k.trick.key === 'right') roll = -TAU * turn;
    if (k.trick.key === 'down') yaw += Math.PI * turn;
    if (k.trick.key === 'up') { roll = TAU * turn; yaw += TAU * turn; }
    drop = Math.sin(Math.PI * p) * 24;
  }
  const bx = x + P.pivot - P.pivot * Math.cos(P.pitch), by = y - 19 + P.pivot * Math.sin(P.pitch);
  // A push: the back foot leaves the board and shoves the ground.
  const shove = k.mode === 'roll' && k.manual <= 0 && k.pushT < 0.42 ? k.pushT / 0.42 : -1;
  g.save();
  if (k.safe > 0 && Math.floor(t * 12) % 2) g.globalAlpha = 0.45;
  const feet = board(g, bx, by + drop, roll, yaw, P.pitch).map(p => [p[0], p[1] - 9]);
  if (k.trick) {
    // The feet are off the board while it turns under them.
    feet[0] = [bx + 31, by - 24];
    feet[1] = [bx - 31, by - 27];
  }
  if (shove >= 0) feet[1] = [x - 6 - 58 * ease2(shove), y - 6 - Math.sin(Math.PI * shove) * 4];
  const legs = [[...feet[0], -1], [...feet[1], shove >= 0 ? -1 : 1]];
  body(g, bx + P.shift + 4, by - P.hip, P, legs, EDGE_INK);
  body(g, bx + P.shift + 4, by - P.hip, P, legs);
  g.restore();
}
const ease2 = k => k * k * (3 - 2 * k);
// The bail: over the front, onto the ground, and up again.
function wipeout(g, s, x, y) {
  const k = s.sk, bt = s.over ? Math.min(k.bailT, 1.1) : k.bailT;
  const fly = clamp(bt / 0.72, 0, 1), sit = clamp((bt - 0.72) / 0.25, 0, 1), up = ease2(clamp((bt - 1.15) / 0.35, 0, 1));
  // The board runs on alone, turns over, and is brought back.
  const far = clamp(k.bailV * 0.34, 110, 300) * ease.out(clamp(bt / 0.7, 0, 1)) * (1 - up);
  const hop = Math.sin(Math.PI * clamp(bt / 0.45, 0, 1)) * 34 * (1 - up);
  board(g, x + far + 4, y - 19 - hop, fly < 1 ? bt * 15 : Math.PI * (1 - up), 0, fly < 1 ? Math.sin(bt * 9) * 0.5 : 0);
  const wave = Math.sin(bt * 22);
  const hip = lerp(lerp(52 + Math.sin(Math.PI * fly) * 46, 15, ease2(sit)), 74, up), spin = fly < 1 ? TAU * fly ** 0.85 : 0;
  const P = fly < 1
    ? { lean: 0.5, pitch: 0, f1: 2.3 + wave * 0.5, f2: 2.6, b1: -2.2 + wave * 0.5, b2: -2.7 }
    : { lean: lerp(-0.3, 0.16, up), pitch: 0, f1: lerp(0.9, 0.5, up), f2: lerp(1.5, 1.0, up), b1: lerp(-0.75, -0.55, up), b2: lerp(-0.1, -0.2, up) };
  const hx = x - 6 * (1 - up), hy = y - 19 * up - hip;
  g.save();
  g.translate(hx, hy);
  g.rotate(spin);
  const feet = fly < 1
    ? [[26 + wave * 6, 40, -1], [-22, 46 - wave * 6, 1]]
    : [[lerp(62, 35, up), hip - 8 - 11 * up, -1], [lerp(40, -33, up), hip - 8 - 11 * up, up > 0.5 ? 1 : -1]];
  body(g, 0, 0, P, feet, EDGE_INK);
  body(g, 0, 0, P, feet);
  g.restore();
}

// ------------------------------------------------------------- the words
function inked(g, text, x, y, size, color, align = 'center', display = true) {
  const write = display ? big : (...args) => label(...args, 700);
  write(g, text, x + 3, y + 4, size, 'rgba(24,8,44,.6)', align);
  write(g, text, x, y, size, color, align);
}
function hud(g, s, t, cx) {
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
  // How much of the manual is left.
  if (k.manual > 0) bar(g, cx - 70, GY + 44, 140, 12, k.manual / MANUAL_T, '#ffe14d', 'rgba(14,6,34,.6)');
  if (s.over) return;
  const keys = k.mode === 'air' ? [['left', 'Kickflip'], ['right', 'Heelflip'], ['up', '360 Flip'], ['down', 'Shove-it'], ['ok', 'Grind']]
    : k.mode === 'grind' ? [['left', 'Boardslide'], ['right', 'Nosegrind'], ['down', '5-0'], ['ok', 'Off']]
      : [['up', 'Ollie'], ['down', 'Manual'], ['ok', 'Push']];
  legend(g, keys);
}

export function draw(g, s, view) {
  art ??= paint(g.canvas.ownerDocument);
  const k = s.sk, t = view.t, fx = view.fx;
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { alt: floor(s, k.x, true), at: s.t, pose: null, lead: 0 }));
  // When the clock was run forward (a new run, the checks) nothing eases.
  const snap = Math.abs(s.t - m.at) > 0.25;
  m.at = s.t;
  const level = floor(s, k.x + 150, true);
  m.alt = snap ? level : lerp(m.alt, level, 1 - Math.exp(-view.dt * 4.5));
  // The faster the street, the further left the skater rides, to show more of what is coming.
  const lead = clamp((pace(s, k.x) - 700) / 400, 0, 1) * 90;
  m.lead = snap ? lead : lerp(m.lead, lead, 1 - Math.exp(-view.dt * 2));
  const cx = SX - m.lead, X = x => cx + x - k.x, Y = z => GY - (z - m.alt), down = -m.alt;
  const left = k.x - cx - 80, right = k.x - cx + W + 80, wy = Y(k.z), gy = Y(floor(s, k.x));

  g.drawImage(art.sky, 0, 0);
  strip(g, art.hills, k.x * 0.025 + 500, 470 - down * 0.03);
  strip(g, art.city, k.x * 0.06 + 700, 348 - down * 0.06);
  g.globalCompositeOperation = 'lighter';
  glow(g, SUN[0], SUN[1], 460, '#ffb46a', 0.42);
  g.globalCompositeOperation = 'source-over';
  strip(g, art.town, k.x * 0.14, 548 - down * 0.12);
  strip(g, art.palms, k.x * 0.28, 176 - down * 0.2);
  strip(g, art.near, k.x * 0.6, 578 - down * 0.4);
  ground(g, s, X, Y, left, right);

  // The pieces of the street, far end first.
  const seen = s.street.filter(p => p.x1 > left - 200 && p.x0 < right + 200);
  for (const p of seen) if (p.kind === 'rough') patch(g, p, X(p.x0), X(p.x1), Y(p.base));
  for (const p of seen) if (p.kind === 'stairs') stairs(g, p, X, Y);
  for (const p of seen) if (p.kind === 'kicker') kicker(g, p, X, Y);
  for (const p of seen) if (p.kind === 'rail') rail(g, s, p, X, Y);
  for (const p of seen) if (p.kind === 'block') block(g, p, X(p.x0), Y(p.base), t);

  // What just happened, as dust and sparks.
  const dust = (n, speed, o = {}) => fx.burst(cx, wy, n, { speed, angle: -Math.PI / 2, spread: 2.6, life: 0.5, size: 13, colors: ['rgba(255,226,196,.8)', 'rgba(232,170,150,.7)'], grav: 260, drag: 2.5, ...o });
  const sparks = (n, speed) => {
    for (let i = 0; i < n; i++) {
      const at = Math.PI + (Math.random() - 0.5) * 1.1 - 0.35, v = speed * (0.4 + Math.random() * 0.8);
      fx.add({ x: cx + (Math.random() - 0.5) * 60, y: wy + 2, vx: Math.cos(at) * v, vy: Math.sin(at) * v, turn: at, shape: 'streak', size: 7 + Math.random() * 6, life: 0.25 + Math.random() * 0.3, color: ['#fff6c9', '#ffd23a', '#ff8a3c'][i % 3], grav: 900, glow: 2.2 });
    }
  };
  for (const e of view.events) {
    if (e.type === 'ollie') dust(e.from === 'kicker' ? 10 : 5, 170);
    else if (e.type === 'land') { dust(e.hard > 900 ? 16 : 8, e.hard > 900 ? 300 : 200); view.shake(e.hard > 900 ? 9 : 3); }
    else if (e.type === 'lock') sparks(14, 620);
    else if (e.type === 'push') dust(4, 150, { angle: Math.PI, spread: 0.8 });
    else if (e.type === 'bail') { dust(20, 420, { spread: TAU }); view.shake(18); }
    else if (e.type === 'bank' && e.pts >= 800) fx.burst(W / 2, 110, e.pts >= SLOW_AT ? 46 : 16, { speed: 560, life: 0.8, size: 9, colors: ['#ffe14d', '#fff', '#ff8a3c'], shape: 'streak', drag: 2.4, glow: 2 });
    else if (e.type === 'trick' && k.mode === 'air') fx.burst(cx, wy - 14, 7, { speed: 260, life: 0.35, size: 7, colors: ['#fff', '#ffe14d'], drag: 3 });
  }
  if (k.mode === 'grind' && Math.random() < 0.8) sparks(2, 520);
  if (k.manual > 0 && Math.random() < 0.3) fx.add({ x: cx - 44, y: wy, vx: -200 - Math.random() * 200, vy: -60 - Math.random() * 90, size: 6, life: 0.3, color: 'rgba(255,226,196,.7)', grav: 400 });

  // The skater's shadow stays on the ground and thins with height.
  const high = clamp((k.z - floor(s, k.x)) / 320, 0, 1);
  shade(g, cx + 20, gy, 104 - high * 44, 0.34 - high * 0.2);
  rider(g, s, m, cx, wy, t, snap, view.dt);
  fx.draw(g);

  // Speed, as thin lines of light.
  const rush = clamp((k.v - 700) / 520, 0, 0.5) + clamp(k.push / 0.8, 0, 1) * 0.35;
  if (rush > 0.02) {
    g.strokeStyle = `rgba(255,236,206,${rush * 0.55})`;
    g.lineWidth = 3;
    g.lineCap = 'round';
    g.beginPath();
    for (let i = 0; i < 12; i++) {
      const lane = (i * 0.618) % 1, x = W + 300 - ((t * (1500 + lane * 900) + i * 517) % (W + 600)), y = 250 + lane * 560, len = 120 + lane * 160;
      g.moveTo(x, y);
      g.lineTo(x + len, y);
    }
    g.stroke();
  }
  g.drawImage(art.veil, 0, 0);
  if (view.demo) return;

  // The name of the trick, big, as it lands.
  if (s.pop && s.t - s.pop.at < 0.9) {
    const p = (s.t - s.pop.at) / 0.9, pop = ease.back(clamp(p * 6, 0, 1));
    g.save();
    g.globalAlpha = p > 0.6 ? (1 - p) / 0.4 : 1;
    g.translate(cx + 150, clamp(wy - 290 - p * 40, 250, 620));
    g.scale(pop, pop);
    inked(g, s.pop.name.toUpperCase(), 0, 0, 72, '#fff');
    g.restore();
  }
  if (k.mode === 'bail' && k.bailT < 1.1) {
    const p = k.bailT / 1.1;
    g.save();
    g.globalAlpha = p > 0.7 ? (1 - p) / 0.3 : 1;
    g.translate(cx + 150, 470 - p * 30);
    g.scale(ease.back(clamp(p * 6, 0, 1)), ease.back(clamp(p * 6, 0, 1)));
    inked(g, 'BAIL', 0, 0, 96, '#ff6b7a');
    g.restore();
  }
  hud(g, s, t, cx);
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
