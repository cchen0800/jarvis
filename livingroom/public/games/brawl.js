// Brawl, a platform fight played with taps.
//
// One island floats in a sunset sky. Every hit adds to a fighter's damage
// number, and the higher the number, the farther the next hit throws them.
// A fighter thrown past the edge of the sky loses a life. Three lives each.
//   left, right    a dash step that way (a drift, in the air)
//   up             jump, and one more jump in the air
//   down           drop through a small platform; in the air, dive and slam
//   OK             attack: three hits on the ground, a spin in the air
//   up then OK     an uppercut, which also lifts you once in the air
//   down then OK   a harder slam
//
// Nothing can be held, so every move is one tap. A tap that comes a moment
// early waits (BUFFER) and acts as soon as it can, so lag does not eat it.
// The island helps a late press too: its lip pulls a close fighter up, and
// its wall slows a fall and gives the air jump back.
//
// Distances are pixels on the 1920 by 1080 board. A fighter's x and y are
// the spot between its feet.
import { W, H, TAU, DT, KEYS, DISPLAY, clamp, lerp, sign, approach, ease, rnd, emit, glow, disc, poly, rr, label, big, legend } from './kit.js';
import { Pen, Builder, extrude, lathe, blend, add, sub, mulS, cross, norm, mix3 } from './world.js';
import { three, pose, skin, Ragdoll, BONES, glide, spring, confetti } from './body.js';

export const STAGE = { x0: 420, x1: 1500, y: 740, deep: 84 };
// The island first, then the three small platforms a fighter can jump up
// through and drop down through.
export const PLATS = [
  { x0: STAGE.x0, x1: STAGE.x1, y: STAGE.y },
  { x0: 490, x1: 790, y: 540 },
  { x0: 1130, x1: 1430, y: 540 },
  { x0: 810, x1: 1110, y: 345 },
];
// The edges of the sky. They sit outside the picture.
export const BLAST = { left: -260, right: W + 260, top: -360, bottom: H + 300 };
export const LIVES = 3, BUFFER = 0.15, DASH = 170;
// After SUDDEN seconds every hit throws farther. At CAP the match is called.
export const SUDDEN = 120, CAP = 210;

const MID = W / 2;
const GRAV = 2300, THROWN_GRAV = 1900, FALL = 980, DIVE = 2000, JUMP = 1060, AIR_JUMP = 980, LIFT = 880;
const DASH_T = 0.22, DASH_V = (2 * DASH) / DASH_T, FRICTION = DASH_V / DASH_T;
const AIR_V = 560, AIR_DRAG = 480, AIR_MAX = 760, WALK_OFF = 420;
// EDGE: how far past a platform's end feet still stand. LEDGE: how far
// below the island's lip a fighter is still pulled up onto it.
const EDGE = 14, HALF = 30, TALL = 100, LEDGE = 90;
const COMBO = 0.45, PAIR = 0.26, COYOTE = 0.1, WALL_SLIDE = 240;
const READY = 2.4, END = 1.3, RESPAWN = 1.2, SAFE = 2.2;

// pre, act, end: the wind up, the part that hits, the part after. base and
// grow: how hard it throws at zero damage, and how much more for each point.
// ang: how steeply up it throws. box: what it reaches, from the feet, with
// x counted toward the side the fighter faces.
export const ATK = {
  jab1: { pre: 0.07, act: 0.08, end: 0.11, dmg: 6, base: 250, grow: 0, ang: 0, box: [-10, 160, -125, 8], lunge: 800, stun: 0.36 },
  jab2: { pre: 0.06, act: 0.08, end: 0.11, dmg: 6, base: 250, grow: 0, ang: 0, box: [-10, 165, -125, 8], lunge: 800, stun: 0.38 },
  jab3: { pre: 0.1, act: 0.09, end: 0.24, dmg: 12, base: 480, grow: 12.5, ang: 0.66, box: [-10, 190, -145, 12], lunge: 950 },
  spin: { pre: 0.06, act: 0.22, end: 0.14, dmg: 10, base: 560, grow: 9, ang: 0.8, box: [-132, 132, -155, 30], away: true },
  // The uppercut reaches well below the feet: its owner is already rising
  // when the second tap arrives.
  upper: { pre: 0.07, act: 0.14, end: 0.24, dmg: 11, base: 660, grow: 10, ang: 1.4, box: [-70, 125, -235, 190] },
  slam: { dmg: 12, base: 620, grow: 9.5, ang: 1.1, box: [-175, 175, -120, 40], away: true, lag: 0.2 },
  slam2: { dmg: 17, base: 760, grow: 11.5, ang: 1.1, box: [-235, 235, -130, 40], away: true, lag: 0.3 },
};
// tick: how long between its taps. slip: how often it lets a moment pass.
// aggr: how often it attacks when it can. dodge: how often it steps away
// from a swing. dive: how often it slams from above. strong: it knows the
// harder slam. rest: how long it stands back after it launches someone,
// which is the time a person has to get home.
const LEVELS = [
  { name: 'Easy', tick: 0.4, slip: 0.36, aggr: 0.45, dodge: 0, dive: 0.2, strong: false, rest: 0.7 },
  { name: 'Normal', tick: 0.31, slip: 0.24, aggr: 0.6, dodge: 0.12, dive: 0.45, strong: false, rest: 0.35 },
  { name: 'Hard', tick: 0.215, slip: 0.1, aggr: 0.85, dodge: 0.35, dive: 0.8, strong: true, rest: 0.05 },
];
const PLACE = ['1st', '2nd', '3rd', '4th'];

function fighter(id, x) {
  return {
    id, cpu: id > 0, x, y: STAGE.y, vx: 0, vy: 0, face: x < MID ? 1 : -1, ground: 0, jumps: 1, lives: LIVES, dmg: 0, out: false, kos: 0,
    dead: 0, safe: 0, stun: 0, lag: 0, drop: 0, coyote: 0, fast: false, slam: 0, lifted: false, walled: false,
    atk: null, queue: false, combo: 0, comboT: 0, upT: 0, downT: 0, landT: 1, flash: 0, lastBy: -1, lastAt: -99,
    buf: { up: 0, down: 0, left: 0, right: 0, ok: 0 },
    mind: id > 0 ? { wait: 0.15 + id * 0.11, plan: [], idle: 0, rest: 0, target: -1 } : null,
  };
}

export function create(opts = {}) {
  const mode = clamp(opts.mode ?? 0, 0, 1), n = mode ? 4 : 2;
  const s = {
    seed: (opts.seed ?? 1) | 0, t: 0, events: [], demo: Boolean(opts.demo), over: null,
    level: clamp(opts.level ?? 1, 0, 2), mode, phase: 'ready', phaseT: 0, ready: opts.demo ? 0.6 : READY, count: 0,
    clock: 0, freeze: 0, sudden: false, result: null, fighters: [],
  };
  const spots = n === 2 ? [700, 1220] : [560, 1360, 830, 1090];
  for (let i = 0; i < n; i++) s.fighters.push(fighter(i, spots[i]));
  return s;
}

// ------------------------------------------------------------- the taps
// A tap waits in the fighter's buffer until it can act, or until it is stale.
function tap(f, key) {
  f.buf[key] = BUFFER;
  if (key === 'up') f.upT = PAIR;
  if (key === 'down') f.downT = PAIR;
}
const jab = f => f.atk && (f.atk.kind === 'jab1' || f.atk.kind === 'jab2');
// Mid swing, or still getting up from a slam. The tail of a light hit can
// be cut short by a move.
function busy(f) {
  if (f.lag > 0) return true;
  if (!f.atk) return false;
  const a = ATK[f.atk.kind];
  return !(jab(f) && f.atk.t >= a.pre + a.act);
}
function cut(f) {
  if (f.atk) { f.atk = null; f.queue = false; f.combo = 0; f.comboT = 0; }
}
const alive = o => !o.out && o.dead <= 0;
// Turns a fighter to face someone close behind it when nobody is in front,
// so a late press still swings the right way.
function aim(s, f) {
  let front = false, back = false;
  for (const o of s.fighters) {
    if (o === f || !alive(o) || Math.abs(o.y - f.y) > 170) continue;
    const dx = (o.x - f.x) * f.face;
    if (dx >= -24 && dx < 270) front = true;
    else if (dx < -24 && dx > -240) back = true;
  }
  if (back && !front) f.face = -f.face;
}
function start(s, f, kind) {
  const a = ATK[kind];
  aim(s, f);
  f.atk = { kind, t: 0, hit: [] };
  f.queue = false;
  f.safe = 0;
  f.comboT = 0;
  if (f.ground >= 0 && a.lunge) f.vx = f.face * a.lunge;
  if (kind === 'upper') {
    if (f.ground >= 0) { f.ground = -1; f.vy = -LIFT * 1.1; f.lifted = true; }
    else if (!f.lifted) { f.vy = Math.min(f.vy, -LIFT); f.lifted = true; f.fast = false; f.slam = 0; }
  }
  emit(s, 'swing', { who: f.id, kind, sfx: 'swing' });
  return true;
}
function dash(s, f, dir) {
  if (busy(f)) return false;
  cut(f);
  f.face = dir;
  if (f.ground >= 0) {
    f.vx = dir * DASH_V;
    emit(s, 'dash', { x: f.x, y: f.y, dir, sfx: 'roll' });
  } else {
    f.vx = dir * Math.max(AIR_V, f.vx * dir);
    emit(s, 'drift', { x: f.x, y: f.y - 50, dir });
  }
  return true;
}
// What each tap does. `false` means "not yet": the tap stays in the buffer.
const DO = {
  up(s, f) {
    if (busy(f)) return false;
    if (f.ground >= 0 || f.coyote > 0) {
      cut(f);
      f.ground = -1;
      f.coyote = 0;
      f.jumps = 1;
      f.vy = -JUMP;
      // A jump out of a dash keeps some of its speed, not all of it.
      f.vx = clamp(f.vx, -AIR_V, AIR_V);
      emit(s, 'jump', { x: f.x, y: f.y, air: false, sfx: 'jump' });
    } else if (f.jumps > 0) {
      f.jumps--;
      f.vy = -AIR_JUMP;
      f.fast = false;
      f.slam = 0;
      emit(s, 'jump', { x: f.x, y: f.y, air: true, sfx: 'jump' });
    } else return false;
    f.upT = PAIR;
    return true;
  },
  down(s, f) {
    if (busy(f)) return false;
    cut(f);
    if (f.ground > 0) {
      f.ground = -1;
      f.drop = 0.25;
      f.vy = 160;
    } else if (f.ground < 0 && !f.fast) {
      f.fast = true;
      f.slam = 1;
      f.vy = DIVE;
      f.vx *= 0.4;
      f.downT = PAIR;
      emit(s, 'dive', { who: f.id, sfx: 'whoosh' });
    }
    return true;
  },
  left: (s, f) => dash(s, f, -1),
  right: (s, f) => dash(s, f, 1),
  ok(s, f) {
    if (f.lag > 0) return false;
    if (f.atk) {
      // A tap during a light hit asks for the next hit of the three.
      if (!jab(f)) return false;
      f.queue = true;
      return true;
    }
    if (f.ground < 0) {
      if (f.slam) {
        if (f.slam === 1 && f.downT > 0) { f.slam = 2; emit(s, 'charge', { who: f.id, sfx: 'zap' }); }
        return true;
      }
      return start(s, f, f.upT > 0 ? 'upper' : 'spin');
    }
    if (f.upT > 0) return start(s, f, 'upper');
    return start(s, f, f.comboT > 0 && f.combo === 1 ? 'jab2' : f.comboT > 0 && f.combo === 2 ? 'jab3' : 'jab1');
  },
};

// ------------------------------------------------------------- the hits
const boost = s => (s.sudden ? 1.5 + Math.min(4, (s.clock - SUDDEN) / 12) : 1);
function reach(a, box, o) {
  const xa = a.x + a.face * box[0], xb = a.x + a.face * box[1];
  return Math.max(xa, xb) > o.x - 40 && Math.min(xa, xb) < o.x + 40 && a.y + box[3] > o.y - 118 && a.y + box[2] < o.y;
}
function hurt(s, a, o, spec) {
  const dir = spec.away ? sign(o.x - a.x) || a.face : a.face, strong = spec.grow > 0;
  o.dmg = Math.min(999, o.dmg + spec.dmg);
  const v = (spec.base + spec.grow * o.dmg) * boost(s);
  if (strong) {
    o.ground = -1;
    o.vx = dir * Math.cos(spec.ang) * v;
    o.vy = -Math.sin(spec.ang) * v;
  } else {
    // A light hit pushes. A fighter in the air gets a small pop, so the
    // next hit of the three still finds it.
    o.vx = dir * v;
    if (o.ground < 0) o.vy = -260;
  }
  o.stun = spec.stun ?? clamp(0.22 + v / 3200, 0.3, 1.05);
  Object.assign(o, { atk: null, queue: false, combo: 0, comboT: 0, fast: false, slam: 0, lag: 0, drop: 0, lifted: false, walled: false, flash: 0.14, lastBy: a.id, lastAt: s.t });
  // The air jump comes back once, so there is a way home.
  o.jumps = 1;
  for (const key of KEYS) o.buf[key] = 0;
  const power = clamp(v / 2400, 0, 1);
  // The whole fight holds still for a moment on a hard hit.
  s.freeze = Math.max(s.freeze, strong ? 0.05 + power * 0.08 : 0.025);
  if (strong && a.mind) a.mind.rest = LEVELS[s.level].rest;
  emit(s, 'hit', { x: lerp(a.x, o.x, 0.7), y: o.y - 62, dir, power, strong, by: a.id, to: o.id, sfx: strong ? 'smash' : 'hit' });
}
function strikes(s) {
  const hits = [];
  for (const a of s.fighters) {
    if (!a.atk || !alive(a)) continue;
    const spec = ATK[a.atk.kind];
    if (a.atk.t < spec.pre || a.atk.t >= spec.pre + spec.act) continue;
    for (const o of s.fighters) {
      if (o === a || !alive(o) || o.safe > 0 || a.atk.hit.includes(o.id) || !reach(a, spec.box, o)) continue;
      a.atk.hit.push(o.id);
      hits.push([a, o, spec]);
    }
  }
  // All at once, so two fighters who swing together both land.
  for (const [a, o, spec] of hits) hurt(s, a, o, spec);
}

// ------------------------------------------------------------- lives
function finish(s, win, sub) {
  s.phase = 'end';
  s.phaseT = 0;
  s.result = { win, title: win ? 'You win' : s.fighters.length === 2 ? 'CPU wins' : 'Knocked out', sub };
  emit(s, 'end', { win, sfx: win ? 'win' : 'lose' });
}
function judge(s) {
  if (s.phase !== 'fight') return;
  const me = s.fighters[0], left = s.fighters.filter(f => !f.out);
  // What the loser is told: the place in a free for all, the KOs made in a duel.
  if (me.out) finish(s, false, s.fighters.length > 2 ? `${PLACE[left.length]} place` : me.kos ? `${me.kos} ${me.kos === 1 ? 'KO' : 'KOs'}` : '');
  else if (left.length === 1) finish(s, true, `${me.lives} ${me.lives === 1 ? 'life' : 'lives'} left`);
}
function ko(s, f, side) {
  const by = s.t - f.lastAt < 8 && f.lastBy >= 0 ? f.lastBy : -1;
  if (by >= 0) s.fighters[by].kos++;
  f.lives--;
  emit(s, 'ko', { who: f.id, by, side, x: clamp(f.x, 0, W), y: clamp(f.y - 60, 0, H), last: f.lives <= 0, sfx: 'boom' });
  if (f.id === 0) emit(s, 'life', { sfx: 'lost' });
  else if (by === 0) emit(s, 'life', { sfx: 'point' });
  Object.assign(f, { dmg: 0, vx: 0, vy: 0, stun: 0, atk: null, queue: false, combo: 0, comboT: 0, fast: false, slam: 0, lag: 0, ground: -1, flash: 0 });
  for (const key of KEYS) f.buf[key] = 0;
  if (f.lives <= 0) f.out = true;
  else f.dead = RESPAWN;
  s.freeze = Math.max(s.freeze, 0.1);
  judge(s);
}
// Back in from the top, over the part of the island with the most room.
function enter(s, f) {
  let best = MID, room = -1;
  for (const x of [640, MID, 1280]) {
    let near = Infinity;
    for (const o of s.fighters) if (o !== f && alive(o)) near = Math.min(near, Math.abs(o.x - x));
    if (near > room) { room = near; best = x; }
  }
  Object.assign(f, { x: best, y: -70, vx: 0, vy: 0, ground: -1, jumps: 1, lifted: false, walled: false, safe: SAFE, dead: 0, face: best <= MID ? 1 : -1 });
  emit(s, 'spawn', { who: f.id, x: best, sfx: 'cast' });
}

// ------------------------------------------------------------- moving
function land(s, f, i) {
  const hard = f.vy > 1500, slam = f.stun <= 0 ? f.slam : 0;
  f.y = PLATS[i].y;
  f.vy = 0;
  f.ground = i;
  f.jumps = 1;
  f.lifted = false;
  f.walled = false;
  f.fast = false;
  f.slam = 0;
  f.coyote = 0;
  f.landT = 0;
  if (f.atk) { f.atk = null; f.queue = false; f.lag = Math.max(f.lag, 0.06); }
  if (slam) {
    // The slam: everyone near the landing is thrown up and away.
    const spec = ATK[slam === 2 ? 'slam2' : 'slam'];
    f.lag = spec.lag;
    f.vx = 0;
    emit(s, 'slam', { who: f.id, x: f.x, y: f.y, reach: spec.box[1], strong: slam === 2, sfx: 'thud' });
    for (const o of s.fighters) if (o !== f && alive(o) && o.safe <= 0 && reach(f, spec.box, o)) hurt(s, f, o, spec);
  } else emit(s, 'land', { x: f.x, y: f.y, hard, sfx: 'land' });
}
function move(s, f, dt) {
  if (!alive(f)) return;
  if (f.ground >= 0) {
    const p = PLATS[f.ground], was = f.vx;
    f.vx = f.stun > 0 ? f.vx * Math.exp(-6 * dt) : approach(f.vx, 0, FRICTION * dt);
    f.x += ((was + f.vx) / 2) * dt;
    // A swing never carries its owner off the edge.
    if (f.atk || f.lag > 0) f.x = clamp(f.x, p.x0 + 6, p.x1 - 6);
    if (f.x < p.x0 - EDGE || f.x > p.x1 + EDGE) {
      f.ground = -1;
      f.coyote = COYOTE;
      f.vx = clamp(f.vx, -WALK_OFF, WALK_OFF);
    }
    return;
  }
  const thrown = f.stun > 0, cap = thrown ? 2600 : f.fast ? DIVE : FALL, pull = (thrown ? THROWN_GRAV : GRAV) * dt;
  f.vy = f.vy > cap ? approach(f.vy, cap, pull) : Math.min(cap, f.vy + pull);
  if (thrown) f.vx *= Math.exp(-1.3 * dt);
  else if (Math.abs(f.vx) > AIR_MAX) f.vx = approach(f.vx, sign(f.vx) * AIR_MAX, 3000 * dt);
  else f.vx = approach(f.vx, 0, AIR_DRAG * dt);
  const wasY = f.y;
  f.x += f.vx * dt;
  f.y += f.vy * dt;
  if (f.vy >= 0) {
    for (let i = 0; i < PLATS.length; i++) {
      const p = PLATS[i];
      if ((i === 0 || f.drop <= 0) && wasY <= p.y + 0.01 && f.y >= p.y && f.x >= p.x0 - EDGE && f.x <= p.x1 + EDGE) return land(s, f, i);
    }
  }
  // The island is solid rock from the side and from below.
  // `touch` is a hair wider than the body, so a fighter pressed to the wall
  // still counts as on it.
  const touch = HALF + 2;
  if (f.y > STAGE.y && f.y - TALL < STAGE.y + STAGE.deep && f.x + touch > STAGE.x0 && f.x - touch < STAGE.x1) {
    const nearEnd = f.x < STAGE.x0 + 80 || f.x > STAGE.x1 - 80, leaving = f.vx * (f.x < MID ? -1 : 1) > 40;
    if (!thrown && !leaving && nearEnd && f.y - STAGE.y <= LEDGE) {
      // Close enough to the lip, and not on the way out: up and onto the island.
      f.x = clamp(f.x, STAGE.x0 + 12, STAGE.x1 - 12);
      emit(s, 'ledge', { x: f.x, y: STAGE.y });
      return land(s, f, 0);
    }
    const left = f.x + HALF - STAGE.x0, right = STAGE.x1 - (f.x - HALF), under = STAGE.y + STAGE.deep - (f.y - TALL);
    if (Math.min(left, right) <= under) {
      const k = left <= right ? -1 : 1;
      if (Math.min(left, right) > 0) f.x = k < 0 ? STAGE.x0 - HALF : STAGE.x1 + HALF;
      if (thrown) f.vx = k * Math.abs(f.vx) * 0.5;
      else if (!leaving) {
        // On the wall: the fall slows, and the air jump comes back once.
        f.vx = k < 0 ? Math.min(f.vx, 0) : Math.max(f.vx, 0);
        f.vy = Math.min(f.vy, WALL_SLIDE);
        f.face = -k;
        f.fast = false;
        f.slam = 0;
        if (!f.walled) { f.walled = true; f.jumps = 1; }
      }
    } else if (under > 0) { f.y = STAGE.y + STAGE.deep + TALL; f.vy = thrown ? Math.abs(f.vy) * 0.4 : Math.max(f.vy, 0); }
  }
  const side = f.x < BLAST.left ? 'left' : f.x > BLAST.right ? 'right' : f.y - 60 < BLAST.top ? 'top' : f.y - 60 > BLAST.bottom ? 'bottom' : null;
  if (side) ko(s, f, side);
}
// One fighter's clocks, its swing, and the taps waiting for it.
function control(s, f, dt) {
  if (f.out) return;
  if (f.dead > 0) {
    if ((f.dead -= dt) <= 0) enter(s, f);
    return;
  }
  for (const key of ['stun', 'safe', 'lag', 'drop', 'coyote', 'upT', 'downT', 'flash']) f[key] = Math.max(0, f[key] - dt);
  f.landT += dt;
  if (f.comboT > 0 && (f.comboT -= dt) <= 0) f.combo = 0;
  if (f.atk) {
    const a = ATK[f.atk.kind];
    if ((f.atk.t += dt) >= a.pre + a.act + a.end) {
      const next = f.queue, step = f.atk.kind === 'jab1' ? 1 : f.atk.kind === 'jab2' ? 2 : 0;
      f.atk = null;
      f.queue = false;
      f.combo = step;
      f.comboT = step ? COMBO : 0;
      if (step && next) f.buf.ok = BUFFER;
    }
  }
  const free = s.phase !== 'ready' && f.stun <= 0;
  for (const key of KEYS) {
    if (f.buf[key] <= 0) continue;
    if (free && DO[key](s, f)) f.buf[key] = 0;
    else f.buf[key] -= dt;
  }
}

// ------------------------------------------------------------- the CPU
// One mind for every fighter that is not a person: the CPU fighters, and
// the practice player. It sees the fight and answers with one tap at a
// time, the same taps a person has.
function think(s, f, m, lv, dice, dt) {
  if (!alive(f) || s.phase === 'ready') return null;
  m.wait -= dt;
  m.idle += dt;
  m.rest = Math.max(0, m.rest - dt);
  if (m.wait > 0) return null;
  const tapKey = key => { m.idle = 0; return key; };
  if (m.plan.length) { m.wait = 0.08; return tapKey(m.plan.shift()); }
  m.wait = lv.tick * (0.7 + dice() * 0.6);
  if (f.stun > 0 || f.lag > 0) return null;
  if (f.atk) return jab(f) && f.atk.hit.length && !f.queue && dice() < lv.aggr ? tapKey('ok') : null;
  const side = d => (d < 0 ? 'left' : 'right'), air = f.ground < 0;
  const overStage = f.x > STAGE.x0 + 12 && f.x < STAGE.x1 - 12;

  // Off the island: get back before anything else.
  if (air && (!overStage || f.y > STAGE.y + 6)) {
    // Under the rock, the way out is sideways.
    const d = (f.x < MID ? 1 : -1) * (overStage ? -1 : 1), falling = !overStage && f.vy > 0;
    m.wait = 0.12;
    if (dice() < lv.slip * 0.5) return null;
    // Still flying outward: turn around first.
    if (f.vx * d < 0) return tapKey(side(d));
    if (falling && f.y > STAGE.y - 60 && f.jumps > 0) return tapKey('up');
    if (falling && f.y > STAGE.y + 40 && !f.jumps && !f.lifted) { m.plan.push('ok'); return tapKey('up'); }
    return f.vx * d < 380 ? tapKey(side(d)) : null;
  }
  // A moment let pass, but never a long one.
  if (m.idle < 1.2 && dice() < lv.slip) return null;
  // A step that way must end over the island.
  const safe = d => {
    const x = f.x + d * (air ? 340 : f.ground === 0 ? DASH + 30 : DASH + 170);
    return x > STAGE.x0 + 20 && x < STAGE.x1 - 20;
  };
  // Nothing to do right now: a hop or a step toward the middle, so nobody
  // stands like a statue.
  const fidget = (after = 0.9) => {
    const d = f.x < MID ? 1 : -1;
    if (m.idle <= after || air) return null;
    return dice() < 0.5 || !safe(d) ? tapKey('up') : tapKey(side(d));
  };

  // The match is decided: no more swings, only staying on the island.
  if (s.phase !== 'fight') return fidget();
  // Standing back after a launch, but not standing still.
  if (m.rest > 0) return fidget(0.3);
  // Who to fight: the nearest, or the one with the most damage.
  let o = null, score = Infinity;
  for (const other of s.fighters) {
    if (other === f || !alive(other)) continue;
    const n = Math.hypot(other.x - f.x, other.y - f.y) - other.dmg * 3 + (other.safe > 0 ? 600 : 0) - (other.id === m.target ? 150 : 0);
    if (n < score) { score = n; o = other; }
  }
  m.target = o ? o.id : -1;
  if (!o) return fidget();
  const dx = o.x - f.x, dy = o.y - f.y, adx = Math.abs(dx), d = dx < 0 ? -1 : 1;
  const gone = o.x < STAGE.x0 || o.x > STAGE.x1 || o.y > STAGE.y + 40;

  if (!air) {
    const level = Math.abs(dy) < 80;
    // Someone who just came back cannot be hurt yet. Keep clear.
    if (o.safe > 0.3 && adx < 300) return safe(-d) ? tapKey(side(-d)) : fidget();
    if (lv.dodge && o.atk && level && adx < 250 && dice() < lv.dodge) return safe(-d) ? tapKey(side(-d)) : tapKey('up');
    if (level && adx < 185) return dice() < lv.aggr ? tapKey('ok') : fidget();
    if (dy < -100 && dy > -260 && adx < 130 && dice() < lv.aggr * 0.7) { m.plan.push('ok'); return tapKey('up'); }
    if (dy < -100 && adx < 320) return tapKey('up');
    if (dy > 100 && f.ground > 0 && (adx < 220 || !safe(d))) return tapKey('down');
    // Never past the edge: when the other one is off the island, wait near it.
    const gap = (gone ? clamp(o.x, STAGE.x0 + 80, STAGE.x1 - 80) : o.x) - f.x, to = gap < 0 ? -1 : 1;
    if (Math.abs(gap) > 120) {
      if (safe(to)) return tapKey(side(to));
      if (level && adx < 250 && dice() < lv.aggr) return tapKey('ok');
    }
    return fidget();
  }
  if (!f.fast && adx < 125 && Math.abs(dy) < 120 && dice() < lv.aggr) return tapKey('ok');
  if (!f.fast && dy > 150 && adx < 90 && o.ground >= 0 && dice() < lv.aggr * lv.dive) {
    if (lv.strong) m.plan.push('ok');
    return tapKey('down');
  }
  if (dy < -130 && adx < 240 && f.jumps > 0 && f.vy > -250) return tapKey('up');
  // Drifting toward open air: turn back.
  const ahead = f.x + f.vx * 0.5;
  if (ahead < STAGE.x0 + 40 || ahead > STAGE.x1 - 40) {
    const k = f.x < MID ? 1 : -1;
    if (f.vx * k < 200) return tapKey(side(k));
  }
  if (adx > 110 && f.vx * d < 250 && safe(d)) return tapKey(side(d));
  return null;
}

export function step(s, dt, input) {
  s.t += dt;
  const me = s.fighters[0];
  for (const key of KEYS) if (input[key]) tap(me, key);
  // Held still by a hard hit. The taps above are kept for after.
  if (s.freeze > 0) { s.freeze -= dt; return; }
  s.phaseT += dt;
  if (s.phase === 'ready') {
    const n = 3 - Math.floor(s.phaseT / (READY / 3));
    if (!s.demo && n !== s.count && n >= 1) { s.count = n; emit(s, 'count', { n, sfx: 'tick' }); }
    if (s.phaseT >= s.ready) { s.phase = 'fight'; s.phaseT = 0; emit(s, 'go', { sfx: 'horn' }); }
  }
  if (s.phase === 'fight') {
    s.clock += dt;
    if (!s.sudden && s.clock >= SUDDEN) { s.sudden = true; emit(s, 'sudden', { sfx: 'horn' }); }
  }
  for (const f of s.fighters) {
    const key = f.cpu ? think(s, f, f.mind, LEVELS[s.level], () => rnd(s), dt) : null;
    if (key) tap(f, key);
  }
  for (const f of s.fighters) control(s, f, dt);
  strikes(s);
  for (const f of s.fighters) move(s, f, dt);
  if (s.phase === 'fight' && s.clock >= CAP) {
    // Time. More lives wins, then less damage. A tie is not a win.
    const rank = f => (f.out ? -1 : f.lives * 1000 - f.dmg), mine = rank(me);
    finish(s, s.fighters.every(f => f === me || rank(f) < mine), 'Time');
  }
  if (s.phase === 'end' && !s.over && s.phaseT >= END) s.over = s.result;
}

// A practice player for your fighter, for the title screen and for the
// checks. `skill` runs from 0, slow and sloppy, to 1, quick and sharp.
export function makeBot(skill = 0.7) {
  const k = clamp(skill, 0, 1);
  const lv = { tick: lerp(0.42, 0.13, k), slip: lerp(0.42, 0.03, k), aggr: lerp(0.4, 0.97, k), dodge: lerp(0, 0.5, k), dive: lerp(0.1, 0.9, k), strong: k > 0.75 };
  return s => {
    s.bot ??= { seed: s.seed ^ 0x51ed, wait: 0.2, plan: [], idle: 0, rest: 0, target: -1 };
    const key = think(s, s.fighters[0], s.bot, lv, () => rnd(s.bot), DT);
    return key ? [key] : [];
  };
}

// ------------------------------------------------------------- the picture
// The island is a real place now (world.js): rock and grass with depth, a
// sea of cloud far below it, and people with swords (body.js). The rules
// above still count in pixels on a flat board. P turns a spot on that board
// into a spot in the world, in metres: x across, y up, the fight at z = 0.
const M = 1 / 60;
const P = (x, y, z = 0) => [(x - MID) * M, (STAGE.y - y) * M, z];
// SIZE: how tall a fighter is (1 is 1.8 metres). SEA: how far down the
// clouds are. YAW: a fighter stands side on, turned a little to the camera.
const SIZE = 1.2, SEA = -15, TAN = Math.tan((15 * Math.PI) / 180), YAW = Math.PI / 2 - 0.42;
const INK = '#160c2e', DUST = '#ffe6d0', GRASS = '#3fcf8c', ROCK = ['#56357f', '#3a2260'];
// The platforms as the world has them. z is how far each one reaches toward
// the camera and away from it.
const LAND = PLATS.map((p, i) => ({ x0: (p.x0 - MID) * M, x1: (p.x1 - MID) * M, y: (STAGE.y - p.y) * M, z: i ? 1.2 : 2.6 }));
const LOOKS = [
  { body: '#2fd6ff', dark: '#0b4f7c', light: '#c9f6ff', scarf: '#ffffff', blade: '#f2feff', hat: 'band', face: '#f2c7a5', hair: '#1c2440' },
  { body: '#ff5a45', dark: '#7a1716', light: '#ffc9b5', scarf: '#ffd23f', blade: '#fff3e0', hat: 'horns', face: '#e8b895', hair: '#2a1210' },
  { body: '#ffd23f', dark: '#8a5a08', light: '#fff6c2', scarf: '#ff5fa2', blade: '#fffbe6', hat: 'ears', face: '#f6d2b0', hair: '#6a3d12' },
  { body: '#f1ecff', dark: '#6c609e', light: '#ffffff', scarf: '#b06bff', blade: '#ffffff', hat: 'spikes', face: '#d9b8a0', hair: '#b06bff' },
];
// What each fighter wears, and the pale flash of a fighter who was just hit.
for (const l of LOOKS) {
  l.wear = { skin: l.face, shirt: l.body, pants: l.dark, shoes: l.light, hair: l.hair, hat: l.hat === 'band' ? 'band' : null, hatColor: l.scarf };
  l.pale = { ...l.wear, shirt: l.light, pants: l.body, skin: '#fff1e6' };
}
// Where the blade starts and ends for each swing. 0 points ahead, and a
// bigger number points lower.
const SWING = { jab1: [-2.5, 0.7], jab2: [1.0, -1.7], jab3: [-2.9, 1.15], upper: [1.3, -2.2] };
// REST: where the blade rests. PIVOT: the point the sword hand swings
// round, ARM away from it. BLADE: how long the blade is.
const REST = -1.15, CARD = 404, PIVOT = [0.28, 0.92, 0.04], ARM = 0.44, BLADE = 1.15;
// The sky at dusk, with the sun low on the right.
const DUSK = {
  sky: ['#120a3a', '#f0765a', '#e07a86'], stars: 0.8, clouds: 0.4, sunDisc: 0, sun: [0.75, 0.5, 0.32], sunColor: '#ffb27a', sunPower: 2.7,
  skyLight: '#6a5cb8', groundLight: '#a5486c', fog: 0.006, fogColor: '#e07a86', bloom: 0.95, exposure: 1.05, vignette: 0.75, fov: 30, far: 800,
};
const mem = new WeakMap(), pen = new Pen();
let world = null;

// A rock that hangs in the air: wide at the top, a point at the bottom.
const CRAG = lathe([[0, -1], [0.14, -0.8], [0.32, -0.52], [0.6, -0.26], [0.9, -0.08], [1, 0]], 9);
const DRIFT = [[-14.5, 3.5, -7, 1.5], [15, 7.6, -9, 2], [12.8, -3.6, -5, 1.2], [-12.5, -5, -10, 2.4], [-20, 9.5, -16, 3], [22, 1, -20, 3.4]];

// Everything far away that never moves, melted into one shape: the sea of
// cloud, and islands that get paler with distance.
function buildFar() {
  const b = new Builder(), dice = { seed: 41 };
  b.disc(0, SEA - 4, -80, 560, '#7a2c78');
  for (let i = 0; i < 150; i++) {
    const far = rnd(dice) ** 0.8, z = 26 - far * 240, x = (rnd(dice) - 0.5) * (120 + far * 330), r = 7 + rnd(dice) * 8 + far * 10;
    b.ball(x, SEA - r * 0.12 + rnd(dice) * 2.5, z, r, ['#f0a0a0', '#d2557c', '#9a3a80'][i % 3], 0, r * 0.38, r * 0.75);
  }
  for (const [x, y, z, r] of [[-34, 6, -46, 7], [31, 13, -70, 9], [-62, -2, -95, 13], [58, 2, -120, 15], [-14, 20, -135, 10], [90, 10, -165, 18]]) {
    b.push().move(x, y, z).turnY(rnd(dice) * TAU);
    b.push().size(r, r * (1 + rnd(dice) * 0.5), r * 0.8).mesh(CRAG, '#6a3a8e').disc(0, 0.02, 0, 1.02, '#3fae86').pop();
    for (let i = 0; i < 4; i++) {
      const tx = (rnd(dice) - 0.5) * r * 1.2, tz = (rnd(dice) - 0.5) * r * 0.9, h = r * (0.22 + rnd(dice) * 0.2);
      b.rod(tx, 0, tz, tx, h * 0.7, tz, r * 0.025, '#3f2168');
      b.ball(tx, h, tz, h * 0.5, '#c06aa8').ball(tx + h * 0.2, h * 1.2, tz, h * 0.3, '#e088b0');
    }
    b.pop();
  }
  return b.done();
}
// One piece of land: grass on top, the rock a fighter can stand on and hit
// its head on, and a lump that hangs behind the fight, so a fighter under
// the land is never hidden by it.
function isle(b, dice, l, thick, hang) {
  const { x0, x1, y, z } = l, n = Math.max(5, Math.round((x1 - x0) / 0.8));
  const cut = (depth, wall, lift) => {
    const pts = [[x0, y - 0.2], [x1, y - 0.2]];
    if (wall) pts.push([x1, y - 0.2 - depth * 0.8]);
    for (let i = 1; i < n; i++) {
      const u = i / n;
      pts.push([lerp(x1, x0, u) + (rnd(dice) - 0.5) * 0.3, y - 0.2 - depth * Math.sin(Math.PI * u) ** lift * (0.7 + rnd(dice) * 0.3)]);
    }
    if (wall) pts.push([x0, y - 0.2 - depth * 0.8]);
    return pts;
  };
  b.mesh(extrude(cut(thick - 0.2, true, 0.2), z * 2), ROCK[0]);
  b.push().move(0, 0, -z * 0.62).mesh(extrude(cut(hang, false, 0.7), z * 0.72), ROCK[1]).pop();
  const lip = 0.22;
  b.mesh(extrude([[x0 - lip, y - 0.16], [x0 - lip * 0.5, y - 0.03], [x0, y], [x1, y], [x1 + lip * 0.5, y - 0.03], [x1 + lip, y - 0.16], [x1 + lip * 0.6, y - 0.34], [x0 - lip * 0.6, y - 0.34]], z * 2 + 0.3), GRASS);
  // A fringe that hangs over the front edge, and blades that stand up. The
  // strip the fight is on stays clear.
  for (let x = x0; x < x1; x += 0.2 + rnd(dice) * 0.2) {
    const h = 0.12 + rnd(dice) * 0.2;
    b.cone(x, y - 0.3, z + 0.1, x + (rnd(dice) - 0.5) * 0.1, y - 0.3 - h, z + 0.15, 0.08, '#2fb58a');
  }
  for (let i = 0, most = (x1 - x0) * z * 2.6; i < most; i++) {
    const x = lerp(x0, x1, rnd(dice)), zz = (rnd(dice) * 2 - 1) * z, h = 0.14 + rnd(dice) * 0.26;
    if (Math.abs(zz) < 0.7) continue;
    b.cone(x, y, zz, x + (rnd(dice) - 0.5) * 0.14, y + h, zz, 0.035, rnd(dice) < 0.5 ? '#8af5bd' : '#2fb890');
  }
}
// The island, its three platforms and what stands on them, as one shape.
function buildStage() {
  const b = new Builder(), dice = { seed: 9 }, main = LAND[0];
  isle(b, dice, main, 1.4, 4.2);
  for (const l of LAND.slice(1)) isle(b, dice, l, 0.5, 0.75);
  // Boulders under the back of the island, deepest in the middle.
  for (let i = 0; i < 26; i++) {
    const u = rnd(dice), x = lerp(main.x0 + 1, main.x1 - 1, u), deep = 1 + Math.sin(Math.PI * u) * (1 + rnd(dice) * 3), w = 1.2 + rnd(dice) * 1.6;
    b.push().move(x, -0.6 - deep * 0.5, -1.2 - rnd(dice) * 1.2).turnY(rnd(dice) * 3).turnZ((rnd(dice) - 0.5) * 0.5);
    b.block(0, 0, 0, w, deep * 1.2, w * 0.9, ROCK[i % 2 ? 0 : 1]).pop();
  }
  // Crystals that hang under it and give their own light.
  for (let i = 0; i < 10; i++) {
    const u = (i + 0.3 + rnd(dice) * 0.4) / 10, x = lerp(main.x0 + 1, main.x1 - 1, u), top = -1.4 - Math.sin(Math.PI * u) * 2.6, long = 0.8 + rnd(dice) * 1.5, z = -1 - rnd(dice) * 1.3;
    b.cone(x, top, z, x + (rnd(dice) - 0.5) * 0.5, top - long, z, 0.24, i % 3 ? '#7df9ff' : '#ff8ae2', 1.7);
  }
  // Roots under the front edge, each with a small bright bud.
  for (let i = 0; i < 9; i++) {
    const x = lerp(main.x0 + 0.7, main.x1 - 0.7, rnd(dice)), long = 0.5 + rnd(dice) * 1.1, sway = (rnd(dice) - 0.5) * 0.5;
    b.rod(x, -0.3, main.z + 0.02, x + sway, -0.3 - long, main.z + 0.06, 0.035, '#0d665f');
    b.ball(x + sway, -0.34 - long, main.z + 0.06, 0.09, '#5cf0c0', 1.2);
  }
  // Two lamp posts at the ends of the island. Their light is drawn live.
  for (const k of [-1, 1]) {
    const x = k * 8.27, z = -1.9;
    b.rod(x, 0, z, x, 1.8, z, 0.07, '#24143f').block(x, 2.05, z, 0.52, 0.62, 0.52, '#24143f');
    b.block(x, 2.05, z, 0.36, 0.42, 0.56, '#ffe2a0', 4).block(x, 2.05, z, 0.56, 0.42, 0.36, '#ffe2a0', 4);
    b.cone(x, 2.34, z, x, 2.72, z, 0.38, '#24143f');
  }
  // What is left of an old hall, at the back.
  for (const [x, h, lean] of [[-5.6, 1.5, 0.04], [-4.3, 0.7, -0.1], [5.3, 2.2, -0.03], [6.6, 1, 0.12], [0.4, 0.5, 0.2]]) {
    b.push().move(x, 0, -2.05).turnZ(lean);
    b.block(0, 0.12, 0, 0.95, 0.24, 0.95, '#8d7aa8').rod(0, 0.2, 0, 0, h, 0, 0.3, '#a493bd');
    if (h > 1.2) b.block(0, h + 0.1, 0, 0.85, 0.22, 0.85, '#8d7aa8');
    b.pop();
  }
  // Stones, bushes and small flowers in the grass.
  for (let i = 0; i < 14; i++) {
    const x = lerp(main.x0 + 0.5, main.x1 - 0.5, rnd(dice)), z = (rnd(dice) < 0.6 ? -1 : 1) * (1.4 + rnd(dice) * 1), r = 0.14 + rnd(dice) * 0.2;
    if (i % 2) b.push().move(x, r * 0.3, z).turnY(rnd(dice) * 3).block(0, 0, 0, r * 2, r * 1.3, r * 1.6, '#6d4a96').pop();
    else b.ball(x, r * 0.7, z, r * 1.3, '#1a8468', 0, r, r * 1.1);
  }
  for (let i = 0; i < 26; i++) {
    const x = lerp(main.x0 + 0.3, main.x1 - 0.3, rnd(dice)), z = (rnd(dice) < 0.5 ? -1 : 1) * (0.9 + rnd(dice) * 1.5);
    b.ball(x, 0.1, z, 0.06, rnd(dice) < 0.5 ? '#ffe9a8' : '#ff9fc0', 0.7);
  }
  return b.done();
}

// How a fighter holds its body at this moment. Sides are counted toward the
// camera, so the sword arm is the near one whichever way the fighter faces.
function stance(s, f, w, t) {
  const air = f.ground < 0, a = f.atk, spec = a && ATK[a.kind], thrown = f.stun > 0, breathe = Math.sin(t * 3.4 + f.id * 1.9);
  const o = {
    hip: [0, 0.86 + breathe * 0.012, 0], lean: 0.16, twist: 0.22, head: [0, 0], footN: [0.16, 0.07, -0.24], footF: [-0.14, 0.07, 0.26], handF: [-0.16, 1.14, 0.36],
    handN: null, ang: REST + Math.sin(t * 3.4 + f.id) * 0.07, roll: 0, spin: 0, sweep: null, wall: false,
  };
  const wallX = f.x < MID ? STAGE.x0 - HALF : STAGE.x1 + HALF;
  if (thrown) {
    if (!air && w.launched) {
      // Down on one knee after a flight, a hand on the grass.
      Object.assign(o, { hip: [0, 0.5, -0.05], lean: 0.6, head: [0.4, 0], footN: [0.16, 0.07, -0.5], footF: [-0.14, 0.07, 0.3], handF: [-0.25, 0.1, 0.5], ang: 2.2 });
    } else {
      // Knocked back: the chest and the head go first, the arms after.
      Object.assign(o, { hip: [0, 0.8, -0.12], lean: -0.42, twist: -0.2, head: [-0.5, 0], footN: [0.16, 0.07, -0.08], footF: [-0.14, air ? 0.3 : 0.07, 0.42], handF: [-0.5, 1.45, -0.15], ang: -2.3 });
    }
  } else if (a && a.kind === 'spin') {
    // A turn on the spot in the air, the blade held out flat.
    o.spin = f.face * TAU * ease.out(clamp(a.t / (spec.pre + spec.act), 0, 1));
    Object.assign(o, { ang: 0.15, lean: 0.2, twist: -0.3, footF: [-0.14, 0.42, 0.2], footN: [0.16, 0.3, -0.18], handF: [-0.5, 1.2, -0.2] });
    o.sweep = { spin: true, fade: clamp(1 - (a.t - spec.pre - spec.act) / 0.12, 0, 1), on: a.t >= spec.pre * 0.5 };
  } else if (a) {
    // wind: how far the body is pulled back. strike: how far it is thrown
    // into the hit. Both run from 0 to 1.
    const [from, to] = SWING[a.kind], k = a.t - spec.pre, heavy = a.kind === 'jab3' ? 1.35 : 1;
    let wind = 0, strike = 0;
    if (k < 0) { wind = ease.out(a.t / spec.pre); o.ang = lerp(o.ang, from, wind); }
    else if (k < spec.act) { strike = ease.out(k / spec.act); wind = 1 - strike; o.ang = lerp(from, to, strike); }
    else { strike = 1 - ease.inOut(clamp((k - spec.act) / spec.end, 0, 1)); o.ang = lerp(REST, to, strike); }
    o.sweep = { from, to: k < spec.act ? o.ang : to, fade: clamp(1 - (k - spec.act) / 0.14, 0, 1), on: k >= 0 };
    if (a.kind === 'upper') {
      // Up from a crouch, the back arched, one knee driven high.
      Object.assign(o, { lean: 0.16 + wind * 0.35 - strike * 0.5, twist: 0.22 + wind * 0.4 - strike * 0.7, hip: [0, 0.86 - wind * 0.2 + strike * 0.08, 0], head: [-strike * 0.4, 0],
        footN: [0.16, 0.07 + strike * 0.4, -0.24 + strike * 0.42], footF: [-0.14, 0.07, 0.26 - strike * 0.2], handF: [-0.3, 1.14 - strike * 0.5, 0.36 - strike * 0.6] });
    } else {
      // Back on the rear foot, then a long step into the cut.
      Object.assign(o, { lean: 0.16 - wind * 0.3 * heavy + strike * 0.42 * heavy, twist: 0.22 + wind * 0.55 - strike * 0.85, hip: [0, 0.86 - strike * 0.14 * heavy - wind * 0.03, -wind * 0.1 + strike * 0.24 * heavy],
        footF: [-0.14, 0.07 + (k < 0 ? wind * 0.1 : 0), 0.26 + strike * 0.34 * heavy], footN: [0.16, 0.07, -0.24 - strike * 0.12], handF: [-0.3, 1.14 - strike * 0.2, 0.36 - strike * 0.55] });
    }
  } else if (f.fast) {
    // The dive: both hands on the sword, its point straight down.
    Object.assign(o, { lean: 0.3, twist: 0, head: [0.3, 0], footN: [0.16, 0.5, -0.32], footF: [-0.14, 0.42, -0.2], handN: [0.06, 0.98, 0.3], handF: [-0.04, 1.1, 0.3], ang: Math.PI / 2 });
  } else if (!air && f.lag > 0) {
    // Getting up from a slam, the sword still in the ground.
    Object.assign(o, { hip: [0, 0.52, 0], lean: 0.45, twist: 0, head: [0.35, 0], footN: [0.16, 0.07, -0.35], footF: [-0.14, 0.07, 0.4], handN: [0.06, 0.75, 0.42], handF: [-0.05, 0.86, 0.42], ang: Math.PI / 2 });
  } else if (air && f.walled && Math.abs(f.x - wallX) < 3 && f.y > STAGE.y && f.vy > 0) {
    // On the wall: back to the rock, the blade dragged down it.
    Object.assign(o, { wall: true, lean: -0.05, footN: [0.16, 0.55, -0.24], footF: [-0.14, 0.3, -0.26], handF: [-0.2, 1.55, -0.28], ang: 2.3 });
  } else if (air) {
    // Knees up on the way up, arms and blade thrown high on the way down.
    const u = clamp(f.vy / 700, -1, 1), r = Math.max(0, -u), d = Math.max(0, u);
    Object.assign(o, { lean: 0.12 + r * 0.1 - d * 0.14, footF: [-0.14, 0.12 + r * 0.3 + d * 0.02, 0.2 + r * 0.1 - d * 0.1], footN: [0.16, 0.1 + r * 0.14 + d * 0.12, -0.2 - d * 0.12],
      handF: [-0.3 - d * 0.25, 1.2 + r * 0.35 + d * 0.4, 0.3 - d * 0.25], ang: REST + r * 0.2 - d * 0.8 });
    if (w.flip < 0.42) {
      // The second jump is a somersault.
      const k = w.flip / 0.42, tuck = Math.sin(Math.PI * k) * 0.3;
      o.roll = -f.face * TAU * ease.inOut(k);
      o.footF[1] += tuck;
      o.footN[1] += tuck;
      o.lean += tuck;
    }
  } else if (Math.abs(f.vx) > 140) {
    // A dash: low, long strides, the blade trailing behind.
    const c = clamp(Math.abs(f.vx) / 900, 0.3, 1), ph = t * 20, a1 = Math.sin(ph), b1 = Math.cos(ph);
    Object.assign(o, { hip: [0, 0.8 + Math.abs(a1) * 0.04, 0.05], lean: 0.2 + 0.4 * c, footF: [-0.14, 0.07 + Math.max(0, b1) * 0.3 * c, a1 * 0.5 * c], footN: [0.16, 0.07 + Math.max(0, -b1) * 0.3 * c, -a1 * 0.5 * c],
      handF: [-0.34, 1 - a1 * 0.15, 0.1 + a1 * 0.3], ang: lerp(REST, 2.5, c) });
  }
  if (!air && !thrown) {
    // The knees give for a moment after a landing.
    const q = 1 - ease.out(clamp(f.landT / 0.2, 0, 1));
    o.hip = [o.hip[0], o.hip[1] - 0.3 * q, o.hip[2]];
    o.lean += 0.15 * q;
  }
  // The same pose in the words body.js knows: left and right.
  const nx = -f.face, near = f.face > 0 ? 'R' : 'L', far = f.face > 0 ? 'L' : 'R', N = v => [v[0] * nx, v[1], v[2]];
  const hand = o.handN || [PIVOT[0], PIVOT[1] - Math.sin(o.ang) * ARM, PIVOT[2] + Math.cos(o.ang) * ARM];
  o.p = { hip: o.hip, lean: o.lean, twist: nx * o.twist, head: o.head, ['foot' + near]: N(o.footN), ['foot' + far]: N(o.footF), ['hand' + near]: N(hand), ['hand' + far]: N(o.handF) };
  return o;
}
// What a fighter wears on its head: horns, ears or spikes. The head band is
// drawn with the body. A knot at the back of the band is added here.
function headgear(sc, j, look) {
  const k = j.k || 1, hy = norm(sub(j.head, j.neck));
  const face = j.face || norm(cross(sub(j.shL, j.shR), norm(sub(j.neck, j.hip)))), hx = norm(cross(hy, face)), hz = norm(cross(hx, hy));
  sc.push().frame(j.head, mulS(hx, k), mulS(hy, k), mulS(hz, k));
  if (look.hat === 'horns') for (const e of [-1, 1]) sc.cone(e * 0.08, 0.1, 0, e * 0.19, 0.33, 0.03, 0.045, '#fff1d0');
  else if (look.hat === 'ears') {
    for (const e of [-1, 1]) sc.cone(e * 0.075, 0.08, -0.01, e * 0.13, 0.31, -0.02, 0.07, look.body).cone(e * 0.08, 0.1, 0.02, e * 0.125, 0.25, 0.02, 0.04, look.light);
  } else if (look.hat === 'spikes') for (const e of [-1, 0, 1]) sc.cone(e * 0.065, 0.1, -0.03, e * 0.12, 0.33 + (e ? 0 : 0.05), -0.07, 0.05, look.scarf);
  else sc.ball(0, 0.075, -0.14, 0.045, look.scarf);
  sc.pop();
}
// The sword: a grip in the hand `a`, a guard, and a bright blade along `d`.
function blade(sc, a, d, side, look, k, hot) {
  const x = norm(cross(d, side)), tip = add(a, mulS(d, (BLADE + 0.12) * k));
  sc.push().frame(a, mulS(x, k), mulS(d, k), mulS(norm(cross(x, d)), k));
  sc.box(0, -0.05, 0, 0.05, 0.24, 0.05, '#2a2140').box(0, 0.09, 0, 0.3, 0.05, 0.09, look.scarf, 0.3);
  sc.box(0, 0.12 + BLADE / 2, 0, 0.1, BLADE, 0.03, hot ? '#ffe76a' : look.blade, { glow: hot ? 2.4 : 0.8, gloss: 0.9 });
  sc.pop();
  // A line of the fighter's own colour along the edge.
  sc.streak(a[0] + d[0] * 0.2, a[1] + d[1] * 0.2, a[2] + d[2] * 0.2, tip[0], tip[1], tip[2], 0.09 * k, hot ? '#ffe76a' : look.body, hot ? 0.8 : 0.4);
}
// The scarf: a short chain that follows the neck, so it trails behind
// every move.
function scarf(sc, f, look, chain, at, t, dt) {
  const link = 0.2;
  if (!chain.length || Math.hypot(chain[0][0] - at[0], chain[0][1] - at[1]) > 4) {
    chain.length = 0;
    for (let i = 0; i < 7; i++) chain.push([at[0] - f.face * i * 0.16, at[1] - i * i * 0.025, at[2]]);
  }
  chain[0] = at;
  for (let i = 1; i < chain.length; i++) {
    const p = chain[i], q = chain[i - 1];
    p[0] -= f.face * 1.15 * dt;
    p[1] -= (1.8 + Math.sin(t * 9 + i * 0.9 + f.id) * 2.5) * dt;
    p[2] += (Math.sin(t * 6 + i * 1.3 + f.id) * 0.9 - (p[2] - at[2]) * 4) * dt;
    const d = sub(p, q), n = Math.hypot(d[0], d[1], d[2]) || 1;
    for (let c = 0; c < 3; c++) p[c] = q[c] + (d[c] / n) * link;
    const r = lerp(0.075, 0.03, i / chain.length);
    sc.rod(q[0], q[1], q[2], p[0], p[1], p[2], r, look.scarf).ball(p[0], p[1], p[2], r, look.scarf);
  }
}
// A blade's sweep through the air: thick in the middle, thin at the ends.
function sweep(sc, pts, look, wide, fade) {
  for (let i = 0, n = pts.length - 1; i < n; i++) {
    const u = (i + 0.5) / n, w = Math.sin(Math.PI * u) ** 0.7 * wide + 0.03, a = pts[i], b = pts[i + 1], al = fade * (0.25 + 0.75 * u);
    sc.streak(a[0], a[1], a[2], b[0], b[1], b[2], w, look.body, 0.7 * al);
    sc.streak(a[0], a[1], a[2], b[0], b[1], b[2], w * 0.45, '#ffffff', 0.8 * al);
  }
}
// A loose body that goes where the rules say the fighter is. The rules own
// the place. The limbs are free: they trail behind the flight and whirl.
function follow(rag, x, y, z, f, dt) {
  const v = Math.hypot(f.vx, f.vy) || 1, pull = Math.min(v * M, 30) * 0.9 * dt * rag.h;
  for (const n of ['haL', 'haR', 'ftL', 'ftR', 'head']) { const p = rag.p[n]; p.px += (f.vx / v) * pull; p.py -= (f.vy / v) * pull; }
  rag.step(dt, () => -Infinity, { gravity: 0 });
  const a = rag.p.hip, b = rag.p.neck, dx = x - (a.x + b.x) / 2, dy = y - (a.y + b.y) / 2, dz = z - (a.z + b.z) / 2;
  for (const n of BONES) { const p = rag.p[n]; p.x += dx; p.px += dx; p.y += dy; p.py += dy; p.z += dz; p.pz += dz; }
}
// One fighter, drawn. Gives back the joints, for the next frame and for
// the body that flies on after a KO.
function fighter3(sc, fx, s, f, w, look, t, dt) {
  const air = f.ground < 0, thrown = f.stun > 0, k = SIZE, [x, y, z] = P(f.x, f.y, 0.3 - f.id * 0.15);
  if (air && !thrown && f.jumps < w.jumps) w.flip = 0;
  w.flip += dt;
  w.jumps = f.jumps;
  if (!thrown) w.launched = false;
  const o = stance(s, f, w, t), near = f.face > 0 ? 'R' : 'L', nx = -f.face;
  // In the air the whole body tips into its speed.
  const tip = o.roll - (air && !o.wall ? clamp(f.vx / 3600, -0.3, 0.3) : 0), R = (ARM + BLADE * 0.85) * k;
  let arc = null;
  sc.push().home().move(x, y, z);
  if (tip) sc.move(0, k, 0).turnZ(tip).move(0, -k, 0);
  const yaw = f.face * YAW + o.spin;
  if (o.sweep?.spin && o.sweep.on && o.sweep.fade > 0) {
    arc = [];
    const back = clamp(o.spin, -2.6, 2.6);
    for (let i = 0; i <= 10; i++) { const a = yaw - back * (1 - i / 10); arc.push(sc.at(Math.sin(a) * R, PIVOT[1] * k, Math.cos(a) * R)); }
  }
  sc.turnY(yaw);
  const j = pose(sc, o.p, k), here = sc.at(0, 0, 0);
  let d = norm(sub(sc.at(0, -Math.sin(o.ang), Math.cos(o.ang)), here)), side = norm(sub(sc.at(1, 0, 0), here));
  if (o.sweep && !o.sweep.spin && o.sweep.on && o.sweep.fade > 0 && Math.abs(o.sweep.to - o.sweep.from) > 0.05) {
    arc = [];
    for (let i = 0; i <= 10; i++) { const a = lerp(o.sweep.from, o.sweep.to, i / 10); arc.push(sc.at(PIVOT[0] * nx * k, PIVOT[1] * k - Math.sin(a) * R, PIVOT[2] * k + Math.cos(a) * R)); }
  }
  sc.pop();

  // Thrown into the air by a hit, the body goes loose until the fighter
  // has control again. Then it comes back to its pose over a few frames.
  let body = j;
  if (thrown && air) {
    if (!w.rag && w.j) w.rag = new Ragdoll(w.j, [0, 0, 0], { spin: -sign(f.vx || f.face) * clamp((Math.hypot(f.vx, f.vy) * M) / 3.2, 3, 12), kick: 2.5 });
    w.blend = w.rag ? 1 : 0;
    w.launched = true;
  } else w.blend = Math.max(0, w.blend - dt / 0.16);
  if (w.rag && w.blend > 0) {
    follow(w.rag, x, y + k, z, f, s.freeze > 0 ? dt * 0.12 : dt);
    const r = w.rag.joints();
    body = { k };
    for (const n of BONES) body[n] = mix3(j[n], r[n], w.blend);
    if (w.blend < 0.5) body.face = j.face;
    else {
      d = norm(sub(body['ha' + near], body['el' + near]));
      side = norm(cross(d, Math.abs(d[2]) > 0.9 ? [1, 0, 0] : [0, 0, 1]));
    }
  } else w.rag = null;

  skin(sc, body, f.flash > 0 ? look.pale : look.wear);
  headgear(sc, body, look);
  blade(sc, body['ha' + near], d, side, look, k, f.slam === 2);
  scarf(sc, f, look, w.chain, [body.neck[0] - f.face * 0.1 * (1 - w.blend), body.neck[1] + 0.03, body.neck[2] - 0.06], t, dt);
  if (arc) sweep(sc, arc, look, (o.sweep.spin || f.atk.kind === 'jab3' || f.atk.kind === 'upper' ? 0.42 : 0.3) * k, o.sweep.fade);
  // A soft light of the fighter's own colour, so it stands off the sky.
  sc.glow(x, y + k, z - 0.4, 1.7, look.body, 0.1);
  // And a ring of it on the ground under a fighter who stands.
  if (!air) sc.disc(x, y + 0.03, z, 0.62, look.body, { alpha: 0.5, glow: 1.2 }, 0.8);
  if (f.safe > 0) {
    // A bubble while it cannot be hurt. It flickers as the time runs out.
    const a = 0.07 + Math.sin(t * 34) * 0.04 * (f.safe < 0.8 ? 1 : 0.3);
    sc.ball(x, y + k * 0.95, z, 1.25, look.light, { alpha: a, glow: 0.4, gloss: 0.9 }, 1.45, 1.1);
  }
  if (o.wall && Math.random() < dt * 40) {
    // Sparks and grit where the blade drags down the rock.
    const wx = x - f.face * 0.42;
    fx.add({ kind: 'streak', x: wx, y: y + 0.5 + Math.random(), z, vx: f.face * (1 + Math.random() * 2), vy: 2 + Math.random() * 3, grav: 14, life: 0.3, size: 0.12, color: '#ffe76a' });
    fx.add({ kind: 'puff', x: wx, y: y + 0.2, z, vy: 0.8, life: 0.4, size: 0.22, color: DUST, alpha: 0.6 });
  }
  w.j = body;
  w.vx = f.vx;
  w.vy = f.vy;
  return body;
}

// From white, through yellow and orange, to red as the damage climbs.
const HEAT = [[0, 255, 255, 255], [45, 255, 226, 84], [95, 255, 140, 60], [150, 255, 60, 78]];
function heat(dmg) {
  let i = 1;
  while (i < HEAT.length - 1 && dmg > HEAT[i][0]) i++;
  const a = HEAT[i - 1], b = HEAT[i], k = clamp((dmg - a[0]) / (b[0] - a[0]), 0, 1);
  return `rgb(${Math.round(lerp(a[1], b[1], k))},${Math.round(lerp(a[2], b[2], k))},${Math.round(lerp(a[3], b[3], k))})`;
}
// A fighter's head alone, for the cards and for the bubble that shows
// someone who is out of the picture.
function badge(g, x, y, r, look, dim) {
  disc(g, x, y, r, INK);
  disc(g, x, y, r - 4, dim ? '#4c4664' : look.body);
  for (const k of [-1, 1]) {
    g.beginPath();
    g.ellipse(x + k * r * 0.3, y - r * 0.06, r * 0.17, r * 0.25, 0, 0, TAU);
    g.fillStyle = dim ? '#8d88a3' : '#fff';
    g.fill();
    disc(g, x + k * r * 0.3 + r * 0.05, y - r * 0.04, r * 0.1, INK);
  }
}
function card(g, f, look, name, x, y, pulse) {
  const w = CARD, h = 116;
  rr(g, x, y, w, h, 28);
  g.fillStyle = 'rgba(12,8,34,.7)';
  g.fill();
  if (f.id === 0) {
    g.strokeStyle = look.body;
    g.lineWidth = 4;
    g.stroke();
  }
  badge(g, x + 58, y + 58, 40, look, f.out);
  label(g, name, x + 112, y + 38, 30, 'rgba(255,255,255,.9)', 'left', 700);
  for (let i = 0; i < LIVES; i++) {
    disc(g, x + 124 + i * 29, y + 82, 11, i < f.lives ? INK : 'rgba(255,255,255,.14)');
    if (i < f.lives) disc(g, x + 124 + i * 29, y + 82, 8, look.body);
  }
  g.save();
  g.translate(x + w - 24, y + 62);
  g.scale(1 + pulse * 0.2, 1 + pulse * 0.2);
  if (f.out) big(g, 'OUT', 0, 0, 56, 'rgba(255,255,255,.4)', 'right');
  else {
    big(g, `${Math.round(f.dmg)}%`, 3, 4, 66, 'rgba(0,0,0,.6)', 'right');
    big(g, `${Math.round(f.dmg)}%`, 0, 0, 66, heat(f.dmg), 'right');
  }
  g.restore();
}
// Big words with a dark edge, so they read over the sky and over a beam.
function inked(g, text, x, y, size, color, align = 'center') {
  g.font = `400 ${size}px ${DISPLAY}`;
  g.textAlign = align;
  g.textBaseline = 'middle';
  g.lineJoin = 'round';
  g.lineWidth = Math.max(8, size * 0.1);
  g.strokeStyle = INK;
  g.strokeText(text, x + size * 0.025, y + size * 0.035);
  g.strokeText(text, x, y);
  g.fillStyle = color;
  g.fillText(text, x, y);
}
function banner(g, text, y, size, color, pop, alpha = 1) {
  g.save();
  g.globalAlpha = alpha;
  g.translate(W / 2, y);
  g.scale(pop, pop);
  inked(g, text, 0, 0, size, color);
  g.restore();
}

export function draw(g, s, view) {
  const { sc, fx } = three(view);
  world ??= { far: buildFar(), stage: buildStage() };
  let m = mem.get(s);
  if (!m) {
    mem.set(s, (m = { who: s.fighters.map(() => ({ chain: [], rag: null, blend: 0, flip: 9, jumps: 1, launched: false, j: null, vx: 0, vy: 0 })), pulse: s.fighters.map(() => 0),
      cam: null, punch: 0, roll: { x: 0, v: 0 }, storm: [0], flash: null, beams: [], pops: [], stars: [], rings: [], cracks: [], bodies: [], pillars: [], sudden: -9, at: -9 }));
  }
  const t = view.t, dt = clamp(view.dt || DT, 0.001, 0.1), quiet = view.demo;
  const jolt = n => { if (!quiet) view.shake(n); };
  // A long gap since the last picture means the game ran on with no screen.
  // Nothing remembered about a body in motion is true any more.
  const stale = t - m.at > 0.3 || t < m.at;
  m.at = t;
  if (stale) for (const w of m.who) Object.assign(w, { rag: null, blend: 0, j: null, flip: 9 }).chain.length = 0;

  // Dust thrown out to both sides of a spot on the ground.
  const dust = (x, y, n, speed, size = 0.28) => {
    for (const k of [-1, 1]) fx.burst(x + k * 0.3, y + 0.1, 0.2, n, { kind: 'puff', speed, dir: [k, 0.25, 0], spread: 0.8, life: 0.45, size, colors: [DUST], drag: 4 });
  };
  // Pieces of the ground knocked loose. They bounce and lie on the land
  // they came from, and one that rolls past its edge falls into the sky.
  const rubble = (x, y, n, speed) => {
    const l = LAND.find(p => Math.abs(p.y - y) < 0.05);
    if (l) fx.burst(x, y + 0.1, 0.2, n, { kind: 'chunk', speed, up: speed * 0.9, flat: 0.5, grav: 22, floor: y, bounce: 0.38, life: 3.2, size: 0.2, spin: 14, colors: [ROCK[0], ROCK[1], '#6d4a96', GRASS], edge: [l.x0 - 0.2, l.x1 + 0.2, -l.z, l.z] });
    return l;
  };
  for (const e of view.events) {
    const [x, y] = e.x === undefined ? [0, 0] : P(e.x, e.y);
    if (e.type === 'dash') fx.burst(x - e.dir * 0.3, y + 0.12, 0.2, 7, { kind: 'puff', speed: 3.2, dir: [-e.dir, 0.35, 0], spread: 0.7, life: 0.45, size: 0.3, colors: [DUST], drag: 3.5, grav: -1.5 });
    else if (e.type === 'drift') fx.burst(x - e.dir * 0.4, y, 0.2, 4, { kind: 'streak', speed: 5, dir: [-e.dir, 0, 0], spread: 0.3, life: 0.2, size: 0.16, colors: ['#ffffff'], alpha: 0.6 });
    else if (e.type === 'jump' && e.air) m.rings.push({ x, y, at: t, life: 0.3, size: 0.95, color: '#ffffff' });
    else if (e.type === 'jump' || e.type === 'land' || e.type === 'ledge') {
      dust(x, y, e.hard ? 6 : 3, e.hard ? 4.5 : 2.6);
      if (e.hard) { rubble(x, y, 4, 3); jolt(4); }
    } else if (e.type === 'hit') {
      // Sparks along the way the hit throws, more of them for a harder hit.
      const look = LOOKS[e.by];
      fx.burst(x, y, 0.4, Math.round(7 + e.power * 22), { kind: 'streak', speed: 6 + e.power * 22, dir: [e.dir, 0.4, 0], spread: e.strong ? 1.1 : 0.7, life: 0.42, size: 0.16 + e.power * 0.2, colors: [look.body, '#ffffff', '#ffe76a'], drag: 3, grav: 6 });
      m.stars.push({ x, y, at: t, size: 0.8 + e.power * 2, color: look.body });
      if (e.strong) {
        m.flash = { x, y, at: t, color: look.body, power: 2 + e.power * 4 };
        m.punch = Math.max(m.punch, 0.4 + e.power * 0.6);
        m.roll.v += e.dir * (0.25 + e.power * 0.5);
      }
      m.pulse[e.to] = 1;
      jolt(e.strong ? 7 + e.power * 22 : 3);
    } else if (e.type === 'slam') {
      // The ground breaks: a ring of force, dust, loose rock, and cracks.
      const look = LOOKS[e.who], reach = e.reach * M, l = rubble(x, y, e.strong ? 18 : 11, e.strong ? 6.5 : 5);
      m.rings.push({ x, y, at: t, life: 0.42, size: reach * 1.1, color: look.body }, { x, y, at: t, life: 0.3, size: reach * 0.7, color: '#ffffff' });
      dust(x, y, e.strong ? 12 : 8, e.strong ? 8 : 6, 0.36);
      if (l) {
        const lines = [];
        for (let i = 0, n = e.strong ? 9 : 6; i < n; i++) {
          const a = (i / n) * TAU + Math.random() * 0.5, sx = Math.sin(a), cz = Math.cos(a);
          // No crack runs past the edge of the land it is on.
          const most = Math.min(sx > 0 ? (l.x1 - x) / sx : sx < 0 ? (l.x0 - x) / sx : 9, (l.z - 0.2) / Math.max(0.01, Math.abs(cz)));
          lines.push([a, Math.min((e.strong ? 1.5 : 1) * (0.7 + Math.random() * 0.9), Math.max(0, most))]);
        }
        m.cracks.push({ x, y, at: t, lines });
        if (m.cracks.length > 5) m.cracks.shift();
      }
      m.flash = { x, y: y + 0.6, at: t, color: look.body, power: e.strong ? 6 : 4 };
      m.punch = Math.max(m.punch, e.strong ? 0.9 : 0.5);
      jolt(e.strong ? 18 : 11);
    } else if (e.type === 'ko') {
      const look = LOOKS[e.who], w = m.who[e.who], [bx, by] = { left: [1, 0], right: [-1, 0], top: [0, -1], bottom: [0, 1] }[e.side];
      m.beams.push({ x, y, bx, by, at: t, color: look.body });
      fx.burst(x, y, 0.3, 46, { kind: 'streak', speed: 32, dir: [bx, by, 0], spread: 0.9, life: 0.8, size: 0.4, colors: [look.body, '#ffffff', '#ffe76a'], drag: 1.6 });
      // The body flies on with the speed it had, loose, and falls into the
      // cloud. A KO through the top of the sky comes down behind the island.
      let rag = w.rag;
      if (!rag) {
        const j = w.j || pose(pen.home().move(x, y - 1, 0).turnZ(Math.random() * TAU), {}, SIZE);
        rag = new Ragdoll(j, [0, 0, 0], { spin: (Math.random() < 0.5 ? -1 : 1) * (4 + Math.random() * 4), kick: 3 });
      }
      const top = e.side === 'top', vx = clamp(w.vx * M, -26, 26), vy = clamp(-w.vy * M, -26, top ? 11 : 26);
      rag.shove(vx || bx * -6, vy, top ? -6 - Math.random() * 4 : (Math.random() - 0.5) * 7 - 1);
      m.bodies.push({ rag, who: e.who, at: t });
      if (m.bodies.length > 4) m.bodies.shift();
      // The sword goes its own way.
      fx.add({ kind: 'chunk', x: rag.mid[0], y: rag.mid[1], z: 0.4, vx: vx * 0.6 + (Math.random() - 0.5) * 6, vy: vy * 0.6 + 7, vz: 2, grav: 20, life: 3, size: 1.2 * SIZE, tall: 0.08, deep: 0.03, spin: 16, color: look.blade, glow: 0.8 });
      Object.assign(w, { rag: null, blend: 0, j: null });
      m.flash = { x: clamp(x, -12, 12), y: clamp(y, -2, 9), at: t, color: look.body, power: 5 };
      if (!quiet) m.pops.push({ x: (clamp(e.x, 250, W - 250) - MID) * M + bx, y: (STAGE.y - clamp(e.y, 300, H - 300)) * M, at: t, color: look.body });
      m.pulse[e.who] = 1;
      jolt(26);
    } else if (e.type === 'spawn') m.pillars.push({ x: (e.x - MID) * M, at: t, color: LOOKS[e.who].body });
    else if (e.type === 'charge') {
      const [cx, cy] = P(s.fighters[e.who].x, s.fighters[e.who].y - 60);
      m.stars.push({ x: cx, y: cy, at: t, size: 1.3, color: '#ffe76a' });
      fx.burst(cx, cy, 0.3, 10, { kind: 'streak', speed: 7, life: 0.3, size: 0.2, colors: ['#ffe76a', '#ffffff'], drag: 3 });
    } else if (e.type === 'sudden') m.sudden = t;
    else if (e.type === 'end' && e.win && !quiet) {
      confetti(fx, 0, 8, 0, 110, 17);
      for (const p of fx.list) if (p.kind === 'chip' && !p.edge) p.edge = [LAND[0].x0, LAND[0].x1, -LAND[0].z, LAND[0].z];
    }
  }
  // A loose piece past the edge of its land has nothing under it.
  for (const p of fx.list) if (p.edge && p.floor !== null && (p.x < p.edge[0] || p.x > p.edge[1] || p.z < p.edge[2] || p.z > p.edge[3])) { p.floor = null; p.rest = false; }

  // The camera holds every living fighter and some of the island, close
  // when they are close and far when they are apart. It follows with a
  // little weight, pushes in on a hard hit, and rocks from the blow.
  const shown = s.fighters.filter(alive);
  let x0 = -6.5, x1 = 6.5, y0 = 0, y1 = 5.5;
  for (const f of shown) {
    const [x, y] = P(f.x, f.y), cx = clamp(x, -17, 17), cy = clamp(y + 1, -7, 15);
    x0 = Math.min(x0, cx); x1 = Math.max(x1, cx); y0 = Math.min(y0, cy); y1 = Math.max(y1, cy);
  }
  // A body just knocked out stays in the picture for a moment, so the fall is seen.
  for (const b of m.bodies) {
    if (t - b.at > 0.7) continue;
    const [x, y] = b.rag.mid, bx = clamp(x, -19, 19), by = clamp(y, -11, 17);
    x0 = Math.min(x0, bx); x1 = Math.max(x1, bx); y0 = Math.min(y0, by); y1 = Math.max(y1, by);
  }
  const far = clamp(Math.max((x1 - x0 + 9) / (W / H), y1 - y0 + 6.5) / (2 * TAN), 24, 48), goal = [(x0 + x1) / 2, (y0 + y1) / 2 + 0.6, far];
  if (!m.cam || stale) m.cam = goal.slice();
  else { glide(m.cam, [goal[0], goal[1], m.cam[2]], dt, 3.2); m.cam[2] += (far - m.cam[2]) * (1 - Math.exp(-dt * 2.2)); }
  m.punch = Math.max(0, m.punch - dt * 3.2);
  const lean = spring(m.roll, 0, dt, 90, 9) * 0.05, [cx, cy, cd] = m.cam;
  // Sudden death turns the dusk red.
  glide(m.storm, [s.sudden ? 1 : 0], dt, 1.2);
  const k = m.storm[0], env = k < 0.01 ? DUSK : { ...DUSK, sky: [blend('#120a3a', '#1c0414', k), blend('#f0765a', '#d4263c', k), blend('#e07a86', '#8c1f3a', k)], fogColor: blend('#e07a86', '#8c1f3a', k), sunColor: blend('#ffb27a', '#ff6a4a', k) };
  sc.look({ ...env, eye: [cx * 0.92, cy + cd * 0.075, cd], target: [cx, cy, 0], up: [Math.sin(lean), Math.cos(lean), 0], fov: DUSK.fov - m.punch * 2, shadow: { x: cx, y: 2, z: 0, r: clamp(cd * 0.5, 11, 17) } });
  sc.mesh(world.far).mesh(world.stage, '#ffffff', { gloss: 0.06 });

  // The sun, low over the cloud, and thin cloud that drifts past: far and
  // slow at the back, near and quick at the front.
  sc.glow(120, SEA + 22, -340, 150, '#ff7a4a', 0.35).glow(120, SEA + 22, -340, 60, '#ffb27a', 0.7).glow(120, SEA + 22, -340, 20, '#fff4cf', 1);
  for (let i = 0; i < 12; i++) {
    const z = i < 9 ? -8 - i * 6 : 7, span = 110 + i * 14, v = 0.5 + (i % 4) * 0.35 + (i < 9 ? 0 : 1.5);
    const x = ((((i * 37.7 - t * v) % span) + span) % span) - span / 2, y = i < 9 ? -7 + ((i * 5.3) % 21) : -6 - (i - 9) * 2.5, r = 4.5 + (i % 3) * 1.6;
    const tone = i % 2 ? '#ff9c78' : '#8d4aa8', a = i < 9 ? 0.34 : 0.22;
    sc.puff(x, y, z, r, tone, a).puff(x + r * 0.9, y - r * 0.15, z, r * 0.75, tone, a).puff(x - r * 0.95, y - r * 0.1, z, r * 0.68, tone, a);
  }
  // Small rocks that hang in the air round the island, and rise and fall.
  DRIFT.forEach(([x, y, z, r], i) => {
    const bob = y + Math.sin(t * 0.5 + i * 1.7) * 0.3;
    sc.push().move(x, bob, z).turnY(i * 1.3 + t * 0.04).size(r, r * 1.35, r).mesh(CRAG, ROCK[i % 2]).disc(0, 0.015, 0, 1.03, '#34b384').pop();
  });
  // Specks of light that rise past the island.
  for (let i = 0; i < 22; i++) {
    const up = (t * (0.35 + (i % 5) * 0.08) + i * 1.37) % 14;
    sc.glow(-11 + ((i * 7.31) % 22) + Math.sin(t * 0.7 + i) * 0.4, -4 + up, -2.4 + ((i * 2.9) % 4.8), 0.09, i % 3 ? '#ffe9a8' : '#7df9ff', 0.7 * Math.sin((up / 14) * Math.PI));
  }
  // The lamps: a warm pool of light at each end of the island.
  for (const side of [-1, 1]) {
    const lit = 1 + Math.sin(t * 7 + side) * 0.07;
    sc.glow(side * 8.27, 2.05, -1.9, 1.5 * lit, '#ffc46b', 0.55).light(side * 8.27, 2.3, -1.1, '#ffc46b', 8, 1.7 * lit);
  }

  // Cracks where a slam landed: hot at first, then dark, then gone.
  m.cracks = m.cracks.filter(c => t - c.at < 5);
  for (const c of m.cracks) {
    const age = t - c.at, a = clamp((5 - age) / 1.5, 0, 1), hot = clamp(1 - age / 0.7, 0, 1), grown = ease.out(clamp(age / 0.12, 0, 1));
    for (const [ang, long] of c.lines) {
      const l = long * grown;
      if (l < 0.1) continue;
      sc.push().move(c.x, c.y + 0.012, 0.2).turnY(ang).box(0, 0, l / 2, 0.09, 0.02, l, '#150a26', { alpha: 0.85 * a });
      if (hot > 0) sc.box(0, 0.008, l / 2, 0.04, 0.02, l, '#ffb060', { alpha: hot, glow: 3 * hot });
      sc.pop();
    }
  }
  // Rings of force along the ground, and the ring under a second jump.
  m.rings = m.rings.filter(r => t - r.at < r.life);
  for (const r of m.rings) {
    const u = (t - r.at) / r.life, size = r.size * (0.15 + 0.85 * ease.out(u));
    sc.disc(r.x, r.y + 0.05, 0.2, size, r.color, { alpha: 0.9 * (1 - u), glow: 2 }, clamp(0.72 + u * 0.22, 0.5, 0.95));
  }

  // Smoke behind a fighter who is flying from a hit, lines above a dive.
  for (const f of shown) {
    const speed = Math.hypot(f.vx, f.vy), [x, y] = P(f.x, f.y), look = LOOKS[f.id];
    if (f.stun > 0 && speed > 520 && Math.random() < dt * 60) fx.add({ kind: 'puff', x: x + (Math.random() - 0.5) * 0.5, y: y + 1 + (Math.random() - 0.5) * 0.5, z: 0, vy: 0.7, size: 0.5 + Math.random() * 0.4, life: 0.5, color: Math.random() < 0.3 ? look.light : '#ffffff', alpha: 0.7 });
    else if (f.fast && Math.random() < dt * 60) fx.add({ kind: 'streak', x: x + (Math.random() - 0.5), y: y + 2.3, z: (Math.random() - 0.5) * 0.6, vy: 14, life: 0.22, size: 0.3, color: f.slam === 2 ? '#ffe76a' : '#ffffff' });
    else if (f.ground >= 0 && Math.abs(f.vx) > 900 && Math.random() < dt * 60) fx.add({ kind: 'streak', x: x - sign(f.vx) * 0.7, y: y + 0.5 + Math.random() * 1.2, z: 0.3, vx: -sign(f.vx) * 9, life: 0.18, size: 0.26, color: '#ffffff', alpha: 0.7 });
    // Steam off a fighter whose next hard hit will send it flying.
    if (f.dmg >= 100 && Math.random() < dt * 9) fx.add({ kind: 'glow', x: x + (Math.random() - 0.5) * 1.1, y: y + 1 + Math.random(), z: 0.3, vy: 2.5, size: 0.2, life: 0.6, color: Math.random() < 0.5 ? '#ff5d73' : '#ffd166' });
  }
  for (const f of s.fighters) if (!alive(f)) Object.assign(m.who[f.id], { rag: null, blend: 0, j: null }).chain.length = 0;
  // You stand a step nearer the camera, so you are never hidden behind someone.
  for (const f of shown) fighter3(sc, fx, s, f, m.who[f.id], LOOKS[f.id], t, dt);

  // The bodies of the knocked out, tumbling down to the cloud.
  m.bodies = m.bodies.filter(b => t - b.at < 5 && !b.done);
  for (const b of m.bodies) {
    const look = LOOKS[b.who], age = t - b.at, grey = clamp(age / 0.7, 0, 1) * 0.55, [x, y, z] = b.rag.mid;
    b.rag.step(s.freeze > 0 ? dt * 0.25 : dt, () => -Infinity, { gravity: 20 });
    if (y < SEA + 1.5) {
      // Into the cloud, with a splash of it thrown up.
      b.done = true;
      fx.burst(x, SEA + 2, z, 12, { kind: 'puff', speed: 5, up: 4, flat: 0.5, life: 1.2, size: 2.2, colors: ['#ffb4a0', '#d2557c'], drag: 1.5 });
      continue;
    }
    const j = b.rag.joints();
    skin(sc, j, { ...look.wear, shirt: blend(look.body, '#4c4664', grey), pants: blend(look.dark, '#2a2440', grey) });
    headgear(sc, j, look);
    if (Math.random() < dt * 30) fx.add({ kind: 'puff', x, y, z, size: 0.5, life: 0.6, color: look.light, alpha: 0.5 });
  }
  fx.draw(sc);

  // The flash at the point of a hit: a star with four long points.
  m.stars = m.stars.filter(p => t - p.at < 0.14);
  for (const p of m.stars) {
    const u = (t - p.at) / 0.14, r = p.size * (0.6 + u * 0.7), thin = r * 0.11 * (1 - u) + 0.01;
    sc.glow(p.x, p.y, 0.6, r * 1.3, p.color, 0.8 * (1 - u));
    sc.streak(p.x - r, p.y, 0.6, p.x + r, p.y, 0.6, thin, '#ffffff', 1).streak(p.x, p.y - r, 0.6, p.x, p.y + r, 0.6, thin, '#ffffff', 1);
  }
  if (m.flash && t - m.flash.at < 0.22) sc.light(m.flash.x, m.flash.y, 1.6, m.flash.color, 10, m.flash.power * (1 - (t - m.flash.at) / 0.22));
  // The beam where someone left the sky.
  m.beams = m.beams.filter(b => t - b.at < 0.6);
  for (const b of m.beams) {
    const u = (t - b.at) / 0.6, wide = 2.4 * (1 - u) ** 2 + 0.08, a = Math.min(1, (1 - u) * 1.6), ex = b.x + b.bx * 42, ey = b.y + b.by * 42;
    sc.streak(b.x - b.bx * 6, b.y - b.by * 6, 0, ex, ey, 0, wide, b.color, a).streak(b.x - b.bx * 6, b.y - b.by * 6, 0, ex, ey, 0, wide * 0.42, '#ffffff', a);
    sc.glow(b.x, b.y, 0, 9 * (1 - u * 0.5), b.color, 0.9 * a);
  }
  // A shaft of light where a fighter comes back in.
  m.pillars = m.pillars.filter(p => t - p.at < 0.6);
  for (const p of m.pillars) {
    const u = (t - p.at) / 0.6;
    sc.streak(p.x, 26, 0, p.x, 0.2, 0, 0.9 * (1 - u) + 0.05, p.color, 0.7 * (1 - u)).streak(p.x, 26, 0, p.x, 0.2, 0, 0.3 * (1 - u), '#ffffff', 0.8 * (1 - u));
  }

  // The words over the world. First the arrow over your own head.
  const me = s.fighters[0];
  if (alive(me)) {
    const [mx, my] = P(me.x, me.y), [x, top] = sc.project(mx, my + 2.15 * SIZE, 0.3), y = top - 14 + Math.sin(t * 5) * 6;
    poly(g, [[x - 27, y - 34], [x + 27, y - 34], [x, y + 4]], INK);
    poly(g, [[x - 17, y - 28], [x + 17, y - 28], [x, y - 5]], '#ffffff');
  }
  // A bubble at the edge for anyone outside the picture.
  for (const f of shown) {
    const [wx, wy] = P(f.x, f.y - 60), [px, py, , front] = sc.project(wx, wy, 0);
    if (front && px > -40 && px < W + 40 && py > -50 && py < H + 40) continue;
    const x = clamp(px, 84, W - 84), y = clamp(py, 200, H - 150), a = Math.atan2(py - y, px - x);
    disc(g, x, y, 58, 'rgba(12,8,34,.8)');
    g.strokeStyle = LOOKS[f.id].body;
    g.lineWidth = 5;
    g.beginPath();
    g.arc(x, y, 58, 0, TAU);
    g.stroke();
    poly(g, [[x + Math.cos(a) * 84, y + Math.sin(a) * 84], [x + Math.cos(a + 0.42) * 56, y + Math.sin(a + 0.42) * 56], [x + Math.cos(a - 0.42) * 56, y + Math.sin(a - 0.42) * 56]], LOOKS[f.id].body);
    badge(g, x, y, 40, LOOKS[f.id], false);
  }
  for (let i = 0; i < m.pulse.length; i++) m.pulse[i] = Math.max(0, m.pulse[i] - dt * 3.5);
  if (quiet) return;

  // Red at the edges once every hit throws farther.
  if (s.sudden && !s.over) {
    const a = 0.42 + Math.sin(t * 5) * 0.14;
    g.save();
    g.globalCompositeOperation = 'lighter';
    for (const [x, y] of [[0, 0], [W, 0], [0, H], [W, H]]) glow(g, x, y, 700, '#ff2d55', a);
    g.restore();
  }
  // The cards: who is who, lives, and the damage number.
  const n = s.fighters.length, cards = n === 2 ? [56, W - 56 - CARD] : [0, 1, 2, 3].map(i => 56 + (i * (W - 112 - CARD)) / 3);
  s.fighters.forEach((f, i) => card(g, f, LOOKS[i], i === 0 ? 'You' : n === 2 ? 'CPU' : `CPU ${i}`, cards[i], 40, m.pulse[i]));

  m.pops = m.pops.filter(p => t - p.at < 0.9);
  for (const p of m.pops) {
    const u = (t - p.at) / 0.9, [px, py] = sc.project(p.x, p.y, 0);
    g.save();
    g.globalAlpha = u > 0.7 ? (1 - u) / 0.3 : 1;
    g.translate(clamp(px, 250, W - 250), clamp(py, 300, H - 300));
    g.scale(ease.back(clamp(u * 5, 0, 1)), ease.back(clamp(u * 5, 0, 1)));
    g.rotate(-0.08);
    inked(g, 'KO', 0, 0, 170, p.color);
    g.restore();
  }
  if (s.phase === 'ready') {
    const part = READY / 3, u = (s.phaseT % part) / part;
    banner(g, String(clamp(3 - Math.floor(s.phaseT / part), 1, 3)), 430, 340, '#ffffff', 1.5 - 0.5 * ease.out(clamp(u * 3, 0, 1)), u > 0.75 ? (1 - u) / 0.25 : 1);
  } else if (s.phase === 'fight' && s.clock < 0.8) {
    const u = s.clock / 0.8;
    banner(g, 'GO', 430, 340, '#ffe76a', ease.back(clamp(u * 4, 0, 1)), u > 0.7 ? (1 - u) / 0.3 : 1);
  } else if (s.phase === 'end' && !s.over) {
    banner(g, 'GAME', 440, 300, '#ffffff', ease.back(clamp(s.phaseT * 4, 0, 1)));
  }
  if (t - m.sudden < 2.2) {
    const u = (t - m.sudden) / 2.2;
    banner(g, 'SUDDEN DEATH', 430, 190, '#ff4d6d', ease.back(clamp(u * 6, 0, 1)), u > 0.8 ? (1 - u) / 0.2 : 1);
  }
  legend(g, [['left right', 'Dash'], ['up', 'Jump'], ['down', 'Slam'], ['ok', 'Attack'], ['up ok', 'Uppercut']]);
}

export default {
  id: 'brawl',
  name: 'Brawl',
  tagline: 'Knock them off the island',
  options: [
    { key: 'level', label: 'CPU', values: LEVELS.map(l => l.name), start: 1 },
    { key: 'mode', label: 'Mode', values: ['1 on 1', 'Free for all'], start: 0 },
  ],
  create, step, draw,
  bot: makeBot(0.7),
  peek: s => ({
    phase: s.phase, time: +s.clock.toFixed(2), sudden: s.sudden, level: s.level, mode: s.mode,
    fighters: s.fighters.map(f => ({ you: f.id === 0, lives: f.lives, damage: f.dmg, x: Math.round(f.x), y: Math.round(f.y), air: f.ground < 0, out: f.out })),
    over: s.over,
  }),
};
