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
import { W, H, TAU, DT, KEYS, DISPLAY, clamp, lerp, sign, approach, ease, rnd, emit, sky, glow, shadow, disc, poly, line, rr, label, big, legend, CONFETTI } from './kit.js';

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
const INK = '#160c2e', DUST = 'rgba(255,236,214,.75)', SUN = [1668, 868];
const LOOKS = [
  { body: '#2fd6ff', dark: '#0b6f9c', light: '#c9f6ff', scarf: '#ffffff', blade: '#f2feff', hat: 'band' },
  { body: '#ff5a45', dark: '#9c1f1c', light: '#ffc9b5', scarf: '#ffd23f', blade: '#fff3e0', hat: 'horns' },
  { body: '#ffd23f', dark: '#a8700a', light: '#fff6c2', scarf: '#ff5fa2', blade: '#fffbe6', hat: 'ears' },
  { body: '#f1ecff', dark: '#8478b8', light: '#ffffff', scarf: '#b06bff', blade: '#ffffff', hat: 'spikes' },
];
// Where the blade starts and ends for each swing. 0 points ahead, and a
// bigger number points lower.
const SWING = { jab1: [-2.5, 0.7], jab2: [1.0, -1.7], jab3: [-2.9, 1.15], upper: [1.3, -2.2] };
const REST = -1.15, CARD = 404;
const mem = new WeakMap();
let scene = null;

const sheet = (doc, w, h) => {
  const c = doc.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
};
// From white, through yellow and orange, to red as the damage climbs.
const HEAT = [[0, 255, 255, 255], [45, 255, 226, 84], [95, 255, 140, 60], [150, 255, 60, 78]];
function heat(dmg) {
  let i = 1;
  while (i < HEAT.length - 1 && dmg > HEAT[i][0]) i++;
  const a = HEAT[i - 1], b = HEAT[i], k = clamp((dmg - a[0]) / (b[0] - a[0]), 0, 1);
  return `rgb(${Math.round(lerp(a[1], b[1], k))},${Math.round(lerp(a[2], b[2], k))},${Math.round(lerp(a[3], b[3], k))})`;
}

// A hanging lump of rock with a flat top, lit warm from the low sun.
function rock(g, x0, x1, top, deep, seed, tones) {
  const dice = { seed }, n = Math.max(4, Math.round((x1 - x0) / 46)), pts = [];
  for (let i = 0; i <= n; i++) {
    const u = i / n, bell = Math.sin(Math.PI * u) ** 0.7;
    pts.push([lerp(x0, x1, u) + (i && i < n ? (rnd(dice) - 0.5) * 20 : 0), top + 8 + deep * bell * (0.7 + rnd(dice) * 0.42)]);
  }
  const fill = g.createLinearGradient(0, top, 0, top + deep * 1.1);
  fill.addColorStop(0, tones[0]);
  fill.addColorStop(1, tones[1]);
  g.fillStyle = fill;
  g.beginPath();
  g.moveTo(x0, top);
  for (const [x, y] of pts) g.lineTo(x, y);
  g.lineTo(x1, top);
  g.closePath();
  g.fill();
  // Cut faces: one a little lighter, the next a little darker.
  for (let i = 0; i < n; i++) poly(g, [[pts[i][0], top], pts[i], pts[i + 1], [pts[i + 1][0], top]], i % 2 ? 'rgba(255,255,255,.05)' : 'rgba(0,0,0,.1)');
  const shade = g.createLinearGradient(0, top, 0, top + deep * 0.3);
  shade.addColorStop(0, 'rgba(10,4,30,.55)');
  shade.addColorStop(1, 'rgba(10,4,30,0)');
  g.fillStyle = shade;
  g.beginPath();
  g.moveTo(x0, top);
  for (const [x, y] of pts) g.lineTo(x, Math.min(y, top + deep * 0.3));
  g.lineTo(x1, top);
  g.closePath();
  g.fill();
  g.lineCap = g.lineJoin = 'round';
  g.lineWidth = Math.max(2, deep * 0.022);
  g.strokeStyle = 'rgba(255,170,112,.8)';
  g.beginPath();
  for (let i = Math.floor(n * 0.45); i < n; i++) if (pts[i + 1][1] < pts[i][1]) { g.moveTo(pts[i][0], pts[i][1]); g.lineTo(pts[i + 1][0], pts[i + 1][1]); }
  g.stroke();
}
// Grass on top of a rock, with a fringe that hangs over the edge.
function turf(g, x0, x1, y, thick, dice) {
  for (let x = x0 + 12; x < x1 - 6; x += 21) disc(g, x, y + thick - 15 + rnd(dice) * 7, 11 + rnd(dice) * 5, '#0d665f');
  const fill = g.createLinearGradient(0, y - 6, 0, y + thick);
  fill.addColorStop(0, '#58e8ab');
  fill.addColorStop(1, '#128273');
  rr(g, x0, y - 6, x1 - x0, thick, thick / 2);
  g.fillStyle = fill;
  g.fill();
  line(g, x0 + 16, y - 3, x1 - 16, y - 3, 'rgba(220,255,230,.9)', 4);
  for (let x = x0 + 14; x < x1 - 14; x += 9 + rnd(dice) * 24) {
    const h = 7 + rnd(dice) * 11, lean = (rnd(dice) - 0.5) * 9;
    poly(g, [[x - 4, y - 4], [x + lean, y - 4 - h], [x + 4, y - 4]], rnd(dice) < 0.5 ? '#8af5bd' : '#3fd49c');
  }
}
function cloud(doc, w, h, seed, top, bottom) {
  const c = sheet(doc, w, h), g = c.getContext('2d'), dice = { seed }, base = h * 0.74;
  const fill = g.createLinearGradient(0, 0, 0, h);
  fill.addColorStop(0, top);
  fill.addColorStop(1, bottom);
  g.fillStyle = fill;
  g.beginPath();
  for (let i = 0; i < 7; i++) {
    const u = (i + 0.5) / 7, r = h * (0.13 + 0.2 * Math.sin(Math.PI * u) + rnd(dice) * 0.08), x = w * (0.14 + 0.72 * u);
    g.moveTo(x + r, base - r * 0.7);
    g.arc(x, base - r * 0.7, r, 0, TAU);
  }
  g.fill();
  rr(g, w * 0.05, base - h * 0.22, w * 0.9, h * 0.3, h * 0.15);
  g.fill();
  return c;
}
// A small island far away, for the sky behind the fight.
function isle(doc, w, seed) {
  const h = Math.round(w * 0.8), c = sheet(doc, w, h), g = c.getContext('2d'), top = h * 0.36;
  rock(g, w * 0.08, w * 0.92, top, h * 0.5, seed, ['#6a3a8e', '#371b60']);
  rr(g, w * 0.04, top - 8, w * 0.92, 18, 9);
  g.fillStyle = '#8a56a6';
  g.fill();
  line(g, w * 0.1, top - 6, w * 0.9, top - 6, 'rgba(255,190,170,.55)', 3);
  const dice = { seed: seed + 5 };
  for (let i = 0; i < 3; i++) {
    const x = w * (0.22 + 0.28 * i + rnd(dice) * 0.06), tall = h * (0.16 + rnd(dice) * 0.14);
    line(g, x, top - 6, x, top - 6 - tall * 0.6, '#3f2168', 4);
    disc(g, x, top - 6 - tall, tall * 0.5, '#7a4698');
    disc(g, x + tall * 0.12, top - 8 - tall * 1.1, tall * 0.3, '#a2609f');
  }
  return c;
}
function paintSky(doc) {
  const c = sheet(doc, W, H), g = c.getContext('2d'), dice = { seed: 41 };
  sky(g, [[0, '#0f0a36'], [0.28, '#2a1560'], [0.52, '#5a2179'], [0.7, '#a8357c'], [0.83, '#ee6a52'], [0.93, '#ffb25e'], [1, '#ffe29c']]);
  for (let i = 0; i < 160; i++) {
    const x = rnd(dice) * W, y = rnd(dice) ** 1.6 * 560, r = 1.5 + rnd(dice) * 2.2;
    g.fillStyle = `rgba(255,255,255,${((0.25 + rnd(dice) * 0.6) * (1 - y / 620)).toFixed(3)})`;
    g.fillRect(x, y, r, r);
  }
  g.save();
  g.globalCompositeOperation = 'lighter';
  glow(g, SUN[0], SUN[1], 900, '#ff9a6a', 0.55);
  glow(g, SUN[0], SUN[1], 400, '#ffe9b0', 0.9);
  g.restore();
  disc(g, SUN[0], SUN[1], 112, '#fff4cf');
  // Thin bars of cloud across the sun.
  for (const [dx, dy, wide, a] of [[50, -40, 380, 0.4], [-60, 8, 560, 0.55], [40, 46, 420, 0.65]]) {
    g.fillStyle = `rgba(206,74,112,${a})`;
    g.beginPath();
    g.ellipse(SUN[0] + dx, SUN[1] + dy, wide / 2, 9, 0, 0, TAU);
    g.fill();
  }
  // A sea of cloud far below, three rows deep, each with light on its top edge.
  for (const [y, r, body, rim] of [[948, 70, '#d2557c', '#ffbf8a'], [1000, 84, '#8a3078', '#f67d5c'], [1052, 96, '#3d1759', '#b63c7a']]) {
    const bumps = [];
    for (let x = -80 - rnd(dice) * 80; x < W + 140;) {
      const k = r * (0.6 + rnd(dice) * 0.8);
      bumps.push([x, y + rnd(dice) * 26, k]);
      x += k * (0.9 + rnd(dice) * 0.5);
    }
    for (const [x, by, k] of bumps) disc(g, x + 2, by - 5, k, rim);
    for (const [x, by, k] of bumps) disc(g, x, by, k, body);
    g.fillStyle = body;
    g.fillRect(0, y + 12, W, H - y);
  }
  return c;
}
function paintStage(doc) {
  const c = sheet(doc, W, H), g = c.getContext('2d'), dice = { seed: 9 };
  PLATS.slice(1).forEach((p, i) => {
    rock(g, p.x0 + 14, p.x1 - 14, p.y + 4, 62, 31 + i * 7, ['#553580', '#24143f']);
    turf(g, p.x0 - 10, p.x1 + 10, p.y, 26, dice);
  });
  // Two lamp posts at the ends of the island. Their light is drawn live.
  for (const x of [STAGE.x0 + 44, STAGE.x1 - 44]) {
    line(g, x, STAGE.y, x, STAGE.y - 104, '#24143f', 9);
    rr(g, x - 17, STAGE.y - 138, 34, 40, 8);
    g.fillStyle = '#24143f';
    g.fill();
    rr(g, x - 11, STAGE.y - 132, 22, 28, 5);
    g.fillStyle = '#ffe2a0';
    g.fill();
  }
  rock(g, STAGE.x0 - 2, STAGE.x1 + 2, STAGE.y + 6, 196, 23, ['#56357f', '#1c1034']);
  // Roots that hang from under the grass.
  g.lineCap = 'round';
  for (let i = 0; i < 9; i++) {
    const x = STAGE.x0 + 40 + rnd(dice) * (STAGE.x1 - STAGE.x0 - 80), long = 30 + rnd(dice) * 70, sway = (rnd(dice) - 0.5) * 30;
    g.strokeStyle = '#0d665f';
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(x, STAGE.y + 20);
    g.quadraticCurveTo(x + sway, STAGE.y + 20 + long * 0.6, x + sway * 0.4, STAGE.y + 20 + long);
    g.stroke();
    disc(g, x + sway * 0.4, STAGE.y + 22 + long, 5, '#2fb890');
  }
  turf(g, STAGE.x0 - 20, STAGE.x1 + 20, STAGE.y, 36, dice);
  // Small flowers in the grass.
  for (let i = 0; i < 16; i++) disc(g, STAGE.x0 + rnd(dice) * (STAGE.x1 - STAGE.x0), STAGE.y + 4 + rnd(dice) * 10, 3.5, rnd(dice) < 0.5 ? '#ffe9a8' : '#ff9fc0');
  return c;
}
function paintScene(doc) {
  const dice = { seed: 5 }, drift = [];
  // Far and slow first, near and quick last. Each one is drawn from below,
  // the way a low sun lights a cloud.
  for (let i = 0; i < 5; i++) {
    const w = 300 + rnd(dice) * 220;
    drift.push({ img: cloud(doc, w, w * 0.34, 60 + i, '#4a2478', '#c2507f'), x: rnd(dice) * (W + 800), y: 60 + rnd(dice) * 420, v: 5 + rnd(dice) * 4, a: 0.5, w });
  }
  // Small islands far off: high in the sky or low by the cloud sea, so
  // none of them passes behind a platform and reads as one.
  [[150, 0.14, 150], [110, 0.52, 232], [230, 0.84, 838]].forEach(([w, at, y], i) => {
    drift.push({ img: isle(doc, w, 12 + i * 9), x: at * (W + 800), y, v: 9 + i * 2, a: 0.6, w, bob: 0.5 + i * 0.13 });
  });
  for (let i = 0; i < 6; i++) {
    const w = 420 + rnd(dice) * 320;
    drift.push({ img: cloud(doc, w, w * 0.32, 80 + i, '#6c3590', '#ff9c78'), x: rnd(dice) * (W + 1100), y: 110 + rnd(dice) * 620, v: 16 + rnd(dice) * 14, a: 0.78, w });
  }
  return { sky: paintSky(doc), stage: paintStage(doc), drift };
}

// A blade's sweep through the air: thick in the middle, thin at the ends.
function crescent(g, r, from, to, thick) {
  const mid = (from + to) / 2, back = to < from;
  g.beginPath();
  g.arc(0, 0, r, from, to, back);
  g.arc(-Math.cos(mid) * thick, -Math.sin(mid) * thick, r, to, from, !back);
  g.closePath();
  g.fill();
}
function hat(g, look, under) {
  g.lineWidth = 4;
  g.strokeStyle = INK;
  const shape = (pts, color) => { poly(g, pts, color); g.stroke(); };
  if (under && look.hat === 'horns') {
    shape([[-34, -104], [-44, -148], [-12, -114]], '#fff1d0');
    shape([[34, -104], [46, -148], [12, -114]], '#fff1d0');
  } else if (under && look.hat === 'ears') {
    shape([[-42, -98], [-36, -152], [-6, -112]], look.body);
    shape([[42, -98], [38, -152], [8, -112]], look.body);
    poly(g, [[-33, -112], [-31, -136], [-17, -116]], look.light);
    poly(g, [[35, -112], [33, -136], [19, -116]], look.light);
  } else if (under && look.hat === 'spikes') {
    shape([[-26, -110], [-16, -150], [-4, -120], [8, -158], [18, -120], [32, -148], [38, -108]], look.scarf);
  } else if (!under && look.hat === 'band') {
    rr(g, -47, -108, 94, 16, 7);
    g.fillStyle = look.scarf;
    g.fill();
    g.stroke();
    disc(g, -46, -100, 10, INK);
    disc(g, -46, -100, 6.5, look.scarf);
  }
}
// One fighter: feet, a round body with a face, a hat, and a blade in a
// floating hand.
function figure(g, s, f, look, t) {
  const air = f.ground < 0, a = f.atk, spec = a && ATK[a.kind], thrown = f.stun > 0;
  let tall = 1, tilt, roll = 0;
  if (air) {
    tall = f.fast ? 1.24 : 1 + clamp(Math.abs(f.vy) / 2600, 0, 0.22);
    tilt = clamp(f.vx / 3600, -0.3, 0.3);
  } else {
    // Squashed for a moment after landing, and breathing at rest.
    tall = 1 - 0.28 * (1 - ease.out(clamp(f.landT / 0.2, 0, 1))) + Math.sin(t * 3.4 + f.id * 1.9) * 0.02;
    tilt = clamp(f.vx / 2800, -0.34, 0.34);
  }
  if (thrown && air) roll = s.t * 11 * (f.vx < 0 ? -1 : 1);
  if (a && a.kind === 'spin') roll = f.face * TAU * ease.out(clamp(a.t / (spec.pre + spec.act), 0, 1));
  // A hit fighter flashes pale, but keeps enough colour to know who it is.
  const body = f.flash > 0 ? look.light : look.body;
  g.save();
  g.translate(f.x, f.y);
  g.rotate(tilt);
  g.scale(1 + (1 - tall) * 0.9, tall);
  if (roll) { g.translate(0, -60); g.rotate(roll); g.translate(0, 60); }
  g.scale(f.face, 1);
  // Blinking while it cannot be hurt.
  if (f.safe > 0 && Math.sin(t * 34) > 0.1) g.globalAlpha *= 0.4;
  g.lineJoin = g.lineCap = 'round';
  const run = !air && Math.abs(f.vx) > 140 ? Math.sin(t * 26) : 0;
  // The far hand.
  disc(g, -40 - run * 8, -52 + (air ? -14 : 0), 15, INK);
  disc(g, -40 - run * 8, -52 + (air ? -14 : 0), 10.5, look.dark);
  for (const [x, k] of [[-20, -1], [22, 1]]) {
    const up = air ? (k > 0 ? 12 : 0) : Math.max(0, run * k) * 12;
    g.beginPath();
    g.ellipse(x + run * k * 14, -9 - up, 21, 12, air ? k * 0.45 : 0, 0, TAU);
    g.fillStyle = look.dark;
    g.fill();
    g.lineWidth = 5;
    g.strokeStyle = INK;
    g.stroke();
  }
  hat(g, look, true);
  rr(g, -46, -118, 92, 106, 44);
  g.fillStyle = body;
  g.fill();
  g.lineWidth = 6;
  g.strokeStyle = INK;
  g.stroke();
  g.beginPath();
  g.ellipse(6, -42, 30, 23, 0, 0, TAU);
  g.fillStyle = 'rgba(255,255,255,.3)';
  g.fill();
  g.beginPath();
  g.ellipse(-18, -101, 16, 6, -0.35, 0, TAU);
  g.fillStyle = 'rgba(255,255,255,.55)';
  g.fill();
  hat(g, look, false);
  // The face looks the way the fighter faces.
  g.strokeStyle = INK;
  if (thrown) {
    g.lineWidth = 5;
    for (const [x, k] of [[9, 1], [35, -1]]) {
      g.beginPath();
      g.moveTo(x - 7 * k, -87);
      g.lineTo(x + 6 * k, -78);
      g.lineTo(x - 7 * k, -69);
      g.stroke();
    }
    disc(g, 22, -52, 8, INK);
  } else {
    const blink = !a && (t * 0.31 + f.id * 0.37) % 1 < 0.035;
    for (const x of [9, 35]) {
      g.beginPath();
      g.ellipse(x, -78, 10, blink ? 2 : 13.5, 0, 0, TAU);
      g.fillStyle = '#fff';
      g.fill();
      g.lineWidth = 3;
      g.stroke();
      if (!blink) disc(g, x + 3.5, -77, 5.8, INK);
    }
    g.lineWidth = 5;
    if (a || f.fast) {
      g.beginPath();
      g.moveTo(-4, -100);
      g.lineTo(17, -92);
      g.moveTo(47, -100);
      g.lineTo(27, -92);
      g.stroke();
      g.beginPath();
      g.ellipse(23, -53, 9, 9.5, 0, 0, TAU);
      g.fillStyle = INK;
      g.fill();
      disc(g, 23, -49, 4.5, '#ff6b7a');
    } else {
      g.lineWidth = 4;
      g.beginPath();
      g.arc(22, -58, 8, 0.15 * Math.PI, 0.85 * Math.PI);
      g.stroke();
    }
  }
  // The blade. It rests high, and each swing has its own sweep.
  let ang = REST + Math.sin(t * 3.4 + f.id) * 0.07, sweep = null;
  if (thrown) ang = -2.3;
  else if (f.fast) ang = 1.5;
  else if (a && a.kind === 'spin') {
    ang = 0.15;
    sweep = { from: -2.6, to: 0.15, fade: clamp(1 - (a.t - spec.pre - spec.act) / 0.12, 0, 1), on: a.t >= spec.pre * 0.5 };
  } else if (a) {
    const [from, to] = SWING[a.kind], k = a.t - spec.pre;
    ang = k < 0 ? lerp(ang, from, ease.out(a.t / spec.pre)) : k < spec.act ? lerp(from, to, ease.out(k / spec.act)) : lerp(to, REST, ease.inOut(clamp((k - spec.act) / spec.end, 0, 1)));
    sweep = { from, to: k < spec.act ? ang : to, fade: clamp(1 - (k - spec.act) / 0.14, 0, 1), on: k >= 0 };
  }
  g.translate(18, -62);
  if (sweep && sweep.on && sweep.fade > 0 && Math.abs(sweep.to - sweep.from) > 0.05) {
    const big3 = a.kind === 'jab3' || a.kind === 'upper' || a.kind === 'spin', r = big3 ? 150 : 128;
    const was = g.globalAlpha;
    g.globalAlpha = was * 0.85 * sweep.fade;
    g.fillStyle = look.body;
    crescent(g, r, sweep.from, sweep.to, big3 ? 50 : 38);
    g.fillStyle = '#ffffff';
    crescent(g, r - 5, sweep.from, sweep.to, big3 ? 28 : 20);
    g.globalAlpha = was;
  }
  const hx = Math.cos(ang) * 34, hy = Math.sin(ang) * 34;
  g.save();
  g.translate(hx, hy);
  g.rotate(ang);
  g.beginPath();
  g.moveTo(4, -8);
  g.lineTo(76, -9.5);
  g.lineTo(98, 0);
  g.lineTo(76, 9.5);
  g.lineTo(4, 8);
  g.closePath();
  g.fillStyle = look.blade;
  g.fill();
  g.lineWidth = 4;
  g.strokeStyle = INK;
  g.stroke();
  line(g, 14, 0, 72, 0, 'rgba(22,12,46,.22)', 2);
  rr(g, -3, -17, 10, 34, 4);
  g.fillStyle = look.scarf;
  g.fill();
  g.strokeStyle = INK;
  g.lineWidth = 4;
  g.stroke();
  g.restore();
  disc(g, hx, hy, 16, INK);
  disc(g, hx, hy, 11.5, body);
  g.restore();
}
// The scarf: a short chain that follows the neck, so it trails behind
// every move.
function scarf(g, f, look, chain, t, dt) {
  const ax = f.x - f.face * 34, ay = f.y - 94, link = 15;
  if (!chain.length || Math.hypot(chain[0][0] - ax, chain[0][1] - ay) > 260) {
    chain.length = 0;
    for (let i = 0; i < 7; i++) chain.push([ax - f.face * i * 12, ay + i * i * 1.6]);
  }
  chain[0][0] = ax;
  chain[0][1] = ay;
  for (let i = 1; i < chain.length; i++) {
    const p = chain[i], q = chain[i - 1];
    p[0] -= f.face * 70 * dt;
    p[1] += (110 + Math.sin(t * 9 + i * 0.9 + f.id) * 150) * dt;
    const dx = p[0] - q[0], dy = p[1] - q[1], n = Math.hypot(dx, dy) || 1;
    p[0] = q[0] + (dx / n) * link;
    p[1] = q[1] + (dy / n) * link;
  }
  g.lineCap = g.lineJoin = 'round';
  for (const [extra, color] of [[7, INK], [0, look.scarf]]) {
    g.strokeStyle = color;
    for (let i = 1; i < chain.length; i++) {
      g.lineWidth = lerp(17, 6, i / chain.length) + extra;
      g.beginPath();
      g.moveTo(chain[i - 1][0], chain[i - 1][1]);
      g.lineTo(chain[i][0], chain[i][1]);
      g.stroke();
    }
  }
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
  scene ??= paintScene(g.canvas.ownerDocument);
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { scarf: s.fighters.map(() => []), pulse: s.fighters.map(() => 0), beams: [], pops: [], stars: [], sudden: -9 }));
  const t = view.t, dt = clamp(view.dt || DT, 0.001, 0.05), fx = view.fx, quiet = view.demo;
  const jolt = n => { if (!quiet) view.shake(n); };

  for (const e of view.events) {
    if (e.type === 'dash') fx.burst(e.x - e.dir * 18, e.y - 8, 6, { speed: 300, angle: e.dir > 0 ? Math.PI : 0, spread: 0.9, life: 0.4, size: 15, colors: [DUST], grav: -260, drag: 3.5 });
    else if (e.type === 'jump' && e.air) fx.add({ x: e.x, y: e.y, shape: 'ring', size: 54, life: 0.3, color: '#ffffff', shrink: false });
    else if (e.type === 'jump' || e.type === 'land' || e.type === 'ledge') {
      for (const k of [-1, 1]) fx.burst(e.x + k * 20, e.y - 6, e.hard ? 6 : 3, { speed: e.hard ? 380 : 230, angle: k > 0 ? -0.3 : Math.PI + 0.3, spread: 0.8, life: 0.4, size: 14, colors: [DUST], drag: 4 });
      if (e.hard) jolt(4);
    } else if (e.type === 'hit') {
      const look = LOOKS[e.by], n = Math.round(7 + e.power * 22);
      for (let i = 0; i < n; i++) {
        const a = Math.atan2(-0.4, e.dir) + (Math.random() - 0.5) * (e.strong ? 2.2 : 1.4), v = (360 + e.power * 1300) * (0.4 + Math.random() * 0.6);
        fx.add({ x: e.x, y: e.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, turn: a, shape: 'streak', size: 9 + e.power * 12, life: 0.26 + Math.random() * 0.3, color: i % 3 === 0 ? look.body : i % 3 === 1 ? '#ffffff' : '#ffe76a', drag: 3 });
      }
      fx.add({ x: e.x, y: e.y, shape: 'ring', size: 60 + e.power * 150, life: 0.3, color: '#ffffff', shrink: false });
      m.stars.push({ x: e.x, y: e.y, at: t, size: 46 + e.power * 120, color: look.body });
      m.pulse[e.to] = 1;
      jolt(e.strong ? 7 + e.power * 22 : 3);
    } else if (e.type === 'slam') {
      fx.add({ x: e.x, y: e.y - 4, shape: 'ring', size: e.reach * 1.1, life: 0.42, color: LOOKS[e.who].body, shrink: false });
      fx.add({ x: e.x, y: e.y - 4, shape: 'ring', size: e.reach * 0.7, life: 0.3, color: '#ffffff', shrink: false });
      for (const k of [-1, 1]) fx.burst(e.x + k * 30, e.y - 8, e.strong ? 12 : 8, { speed: e.strong ? 760 : 560, angle: k > 0 ? -0.25 : Math.PI + 0.25, spread: 0.7, life: 0.5, size: 18, colors: [DUST, '#ffffff'], drag: 3.5 });
      jolt(e.strong ? 18 : 11);
    } else if (e.type === 'ko') {
      const look = LOOKS[e.who], ang = { left: 0, right: Math.PI, top: Math.PI / 2, bottom: -Math.PI / 2 }[e.side];
      m.beams.push({ x: e.x, y: e.y, ang, at: t, color: look.body });
      for (let i = 0; i < 46; i++) {
        const a = ang + (Math.random() - 0.5) * 1.7, v = 400 + Math.random() * 1700;
        fx.add({ x: e.x, y: e.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, turn: a, shape: 'streak', size: 16 + Math.random() * 12, life: 0.5 + Math.random() * 0.5, color: [look.body, '#ffffff', '#ffe76a'][i % 3], drag: 1.6 });
      }
      if (!quiet) m.pops.push({ x: clamp(e.x, 250, W - 250) + Math.cos(ang) * 60, y: clamp(e.y, 300, H - 300), at: t, color: look.body });
      m.pulse[e.who] = 1;
      jolt(26);
    } else if (e.type === 'spawn') fx.add({ x: e.x, y: 60, shape: 'ring', size: 120, life: 0.5, color: LOOKS[e.who].body, shrink: false });
    else if (e.type === 'charge') { const f = s.fighters[e.who]; fx.add({ x: f.x, y: f.y - 60, shape: 'ring', size: 90, life: 0.25, color: '#ffe76a', shrink: false }); }
    else if (e.type === 'sudden') m.sudden = t;
    else if (e.type === 'end' && e.win && !quiet) {
      for (let i = 0; i < 110; i++) fx.add({ x: Math.random() * W, y: -20 - Math.random() * 260, vx: (Math.random() - 0.5) * 140, vy: 260 + Math.random() * 280, life: 2.8, size: 15, color: CONFETTI[i % CONFETTI.length], shape: 'chip', spin: (Math.random() - 0.5) * 12, grav: 120, fade: false, shrink: false });
    }
  }

  // The sky, then everything that drifts across it.
  g.drawImage(scene.sky, 0, 0);
  for (const c of scene.drift) {
    const span = W + c.w + 300, x = (((c.x - t * c.v) % span) + span) % span - c.w - 150;
    g.globalAlpha = c.a;
    g.drawImage(c.img, x, c.y + (c.bob ? Math.sin(t * c.bob) * 9 : 0));
  }
  g.globalAlpha = 1;
  g.drawImage(scene.stage, 0, 0);
  g.save();
  g.globalCompositeOperation = 'lighter';
  for (const x of [STAGE.x0 + 44, STAGE.x1 - 44]) glow(g, x, STAGE.y - 118, 92 + Math.sin(t * 7 + x) * 6, '#ffc46b', 0.7);
  g.restore();

  // Shadows on whatever is under each fighter.
  const shown = s.fighters.filter(alive);
  for (const f of shown) {
    let under = null;
    for (const p of PLATS) if (p.y >= f.y - 1 && f.x > p.x0 - 20 && f.x < p.x1 + 20 && (!under || p.y < under.y)) under = p;
    if (!under) continue;
    const k = clamp(1 - (under.y - f.y) / 520, 0.25, 1);
    shadow(g, f.x, under.y + 3, 50 * k, 10 * k, 0.4 * k);
  }
  // Smoke behind a fighter who is flying from a hit, lines above a dive.
  for (const f of shown) {
    const speed = Math.hypot(f.vx, f.vy);
    if (f.stun > 0 && speed > 520) fx.add({ x: f.x + (Math.random() - 0.5) * 30, y: f.y - 60 + (Math.random() - 0.5) * 30, vy: -40, size: 30 + Math.random() * 26, life: 0.5, color: Math.random() < 0.3 ? LOOKS[f.id].light : 'rgba(255,255,255,.6)' });
    else if (f.fast) fx.add({ x: f.x + (Math.random() - 0.5) * 60, y: f.y - 130, vy: -500, turn: Math.PI / 2, shape: 'streak', size: 22, life: 0.22, color: '#ffffff' });
    else if (f.ground >= 0 && Math.abs(f.vx) > 900) fx.add({ x: f.x - sign(f.vx) * 40, y: f.y - 30 - Math.random() * 70, vx: -f.vx * 0.2, shape: 'streak', size: 20, life: 0.18, color: 'rgba(255,255,255,.7)' });
    // Steam off a fighter whose next hard hit will send it flying.
    if (f.dmg >= 100 && Math.random() < dt * 9) fx.add({ x: f.x + (Math.random() - 0.5) * 70, y: f.y - 60 - Math.random() * 60, vy: -150, size: 12, life: 0.6, color: Math.random() < 0.5 ? '#ff5d73' : '#ffd166' });
  }
  // You are drawn last, so you are never hidden behind someone.
  for (const f of [...shown].reverse()) {
    scarf(g, f, LOOKS[f.id], m.scarf[f.id], t, dt);
    figure(g, s, f, LOOKS[f.id], t);
    if (f.safe > 0) {
      g.strokeStyle = 'rgba(255,255,255,.7)';
      g.lineWidth = 4;
      g.beginPath();
      g.ellipse(f.x, f.y - 60, 76, 86, 0, 0, TAU);
      g.stroke();
    }
  }
  const me = s.fighters[0];
  if (alive(me)) {
    // The arrow over your own head.
    const y = me.y - 170 + Math.sin(t * 5) * 6;
    poly(g, [[me.x - 27, y - 34], [me.x + 27, y - 34], [me.x, y + 4]], INK);
    poly(g, [[me.x - 17, y - 28], [me.x + 17, y - 28], [me.x, y - 5]], '#ffffff');
  }
  fx.draw(g);

  // The flash at the point of a hit: a star with four long points.
  m.stars = m.stars.filter(p => t - p.at < 0.14);
  g.save();
  g.globalCompositeOperation = 'lighter';
  for (const p of m.stars) {
    const k = (t - p.at) / 0.14, r = p.size * (0.6 + k * 0.7), thin = r * 0.16 * (1 - k);
    glow(g, p.x, p.y, r * 1.5, p.color, 0.8 * (1 - k));
    poly(g, [[p.x - r, p.y], [p.x - thin, p.y - thin], [p.x, p.y - r], [p.x + thin, p.y - thin], [p.x + r, p.y], [p.x + thin, p.y + thin], [p.x, p.y + r], [p.x - thin, p.y + thin]], '#ffffff');
  }
  // The beam where someone left the sky.
  m.beams = m.beams.filter(b => t - b.at < 0.6);
  for (const b of m.beams) {
    const k = (t - b.at) / 0.6, wide = 150 * (1 - k) ** 2 + 5, far = 2300;
    g.save();
    g.translate(b.x, b.y);
    g.rotate(b.ang);
    g.globalAlpha = Math.min(1, (1 - k) * 1.6);
    poly(g, [[-40, -wide], [far, -wide * 0.3], [far, wide * 0.3], [-40, wide]], b.color);
    poly(g, [[-40, -wide * 0.42], [far, -wide * 0.1], [far, wide * 0.1], [-40, wide * 0.42]], '#ffffff');
    glow(g, 0, 0, 520 * (1 - k * 0.5), b.color, 0.9);
    g.restore();
  }
  g.restore();

  // A bubble at the edge for anyone outside the picture.
  for (const f of shown) {
    const cy = f.y - 60;
    if (f.x > -40 && f.x < W + 40 && cy > -50 && cy < H + 40) continue;
    const x = clamp(f.x, 84, W - 84), y = clamp(cy, 200, H - 150), a = Math.atan2(cy - y, f.x - x);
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
    const k = (t - p.at) / 0.9;
    g.save();
    g.globalAlpha = k > 0.7 ? (1 - k) / 0.3 : 1;
    g.translate(p.x, p.y);
    g.scale(ease.back(clamp(k * 5, 0, 1)), ease.back(clamp(k * 5, 0, 1)));
    g.rotate(-0.08);
    inked(g, 'KO', 0, 0, 170, p.color);
    g.restore();
  }
  if (s.phase === 'ready') {
    const part = READY / 3, k = (s.phaseT % part) / part;
    banner(g, String(clamp(3 - Math.floor(s.phaseT / part), 1, 3)), 430, 340, '#ffffff', 1.5 - 0.5 * ease.out(clamp(k * 3, 0, 1)), k > 0.75 ? (1 - k) / 0.25 : 1);
  } else if (s.phase === 'fight' && s.clock < 0.8) {
    const k = s.clock / 0.8;
    banner(g, 'GO', 430, 340, '#ffe76a', ease.back(clamp(k * 4, 0, 1)), k > 0.7 ? (1 - k) / 0.3 : 1);
  } else if (s.phase === 'end' && !s.over) {
    banner(g, 'GAME', 440, 300, '#ffffff', ease.back(clamp(s.phaseT * 4, 0, 1)));
  }
  if (t - m.sudden < 2.2) {
    const k = (t - m.sudden) / 2.2;
    banner(g, 'SUDDEN DEATH', 430, 190, '#ff4d6d', ease.back(clamp(k * 6, 0, 1)), k > 0.8 ? (1 - k) / 0.2 : 1);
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
