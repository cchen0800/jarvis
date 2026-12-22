// Tennis, played with taps.
//
// Your player runs to the ball without help. You choose the shot and the
// moment: a ring closes on the spot where the ball will be, and the nearer
// your tap is to the moment it closes, the harder and wider the shot.
//   left, right   a shot to that side
//   up            a lob, high and deep
//   down          a drop shot, just over the net
//   OK            a smash: the fastest shot, and long if the timing is poor
//
// Distances are metres on a real court. y runs from your baseline (0) to
// the far baseline (LEN), x is across, z is height.
import { W, clamp, lerp, ease, rnd, range, emit, disc, rr, label, big, legend } from './kit.js';
import { Scene, Builder, add, sub, mulS, cross, norm } from './world.js';
import { three, human, glide, spring, confetti } from './body.js';

export const LEN = 23.77, HALF = 4.115, NET = LEN / 2, BOX = 6.4, NET_H = 1.0;
const G = 13, BOUNCE = 0.72, SKID = 0.7, REACH = 1.0, TAU_HIT = 0.25;
// How far a tap may be from the moment the ring closes, in seconds.
export const PERFECT = 0.06, GOOD = 0.13, WEAK = 0.24;
// A press takes a moment to cross the room, so the ring closes a little early.
const LAG = 0.02;
// A ball hit at you with more on it must be met with a better tap: an
// ordinary ball, a fast one, and one the CPU meant to finish the point with.
export const LIMIT = [WEAK, 0.1, PERFECT];
// speed: how fast the CPU runs. read: how often it sees a Perfect shot
// coming (when it does not, it starts late and the shot is a winner). err,
// wild: how often it misses, at ease and at full stretch. attack, kill: how
// often it punishes a Good or a Close tap of yours with a harder ball.
const LEVELS = [
  { name: 'Easy', speed: 5.4, react: 0.3, read: 0.5, err: 0.04, wild: 0.2, attack: 0.2, kill: 0.35, pace: [1.38, 1.18, 1.0], serve: 1.08 },
  { name: 'Normal', speed: 6.3, react: 0.2, read: 0.74, err: 0.02, wild: 0.12, attack: 0.7, kill: 0.9, pace: [1.3, 1.04, 0.86], serve: 0.92 },
  { name: 'Hard', speed: 7.0, react: 0.12, read: 0.84, err: 0.012, wild: 0.1, attack: 0.9, kill: 1, pace: [1.2, 0.94, 0.78], serve: 0.8 },
];
const POINTS = ['0', '15', '30', '40'];
const WALL = 5.2;
// The farthest behind your baseline that you meet a ball.
const DEEP = -1.2;
// Where the CPU waits: behind its baseline, where deep balls come down.
const BASE = LEN + 1.7;

const other = who => 1 - who;
const dist = (ax, ay, bx, by) => Math.hypot(bx - ax, by - ay);

export function create(opts = {}) {
  const s = {
    seed: (opts.seed ?? 1) | 0, t: 0, events: [], demo: Boolean(opts.demo),
    level: clamp(opts.level ?? 1, 0, 2), target: [1, 2, 3][clamp(opts.games ?? 1, 0, 2)],
    phase: 'serve', phaseT: 0, server: 0, faults: 0, rally: 0, points: [0, 0], games: [0, 0], played: 0,
    ball: { x0: 0, y0: 0, z0: 0, vx: 0, vy: 0, vz: 0, t0: 0, x: 0, y: 0, z: 0, live: false, by: 0, bounces: 0, due: 0, cx: 0, cy: 0, in: true, serve: false, tossed: false, hitT: -1, dead: false, kind: 'flat', grade: 1 },
    me: { x: 0, y: -0.6, swing: -1, cool: 0, run: 0, key: 'ok' },
    cpu: { x: 0, y: BASE, swing: -1, run: 0, at: 0 },
    call: null, grade: null, over: null, tip: true,
  };
  stand(s);
  return s;
}

// ------------------------------------------------------------- the ball
function at(b, t) {
  const d = t - b.t0;
  return { x: b.x0 + b.vx * d, y: b.y0 + b.vy * d, z: b.z0 + b.vz * d - 0.5 * G * d * d };
}
function from(b, t, p, v) {
  Object.assign(b, { x0: p.x, y0: p.y, z0: p.z, vx: v.x, vy: v.y, vz: v.z, t0: t, x: p.x, y: p.y, z: p.z });
}
function inside(b, x, y) {
  if (Math.abs(x) > HALF + 0.06) return false;
  if (b.by === 0) return y > NET && y <= (b.serve ? NET + BOX : LEN) + 0.06;
  return y < NET && y >= (b.serve ? NET - BOX : 0) - 0.06;
}
// Sends the ball from where it is to land at (tx, ty) after `T` seconds. A
// shot that would clip the net gets more air, which also makes it slower.
function strike(s, by, tx, ty, T, o = {}) {
  const b = s.ball, p = { x: b.x, y: b.y, z: Math.max(0.5, b.z) };
  let vz = 0;
  if (o.net) {
    // Into the net on purpose: it reaches the net below the tape.
    const tn = Math.abs(NET - p.y) / (Math.abs(ty - p.y) / T);
    vz = (0.55 - p.z + 0.5 * G * tn * tn) / tn;
  } else {
    for (let i = 0; i < 16; i++) {
      vz = (0.5 * G * T * T - p.z) / T;
      const tn = (NET - p.y) / ((ty - p.y) / T), zn = p.z + vz * tn - 0.5 * G * tn * tn;
      if (zn >= NET_H + (o.clear ?? 0.28)) break;
      T += 0.05;
    }
  }
  from(b, s.t, p, { x: (tx - p.x) / T, y: (ty - p.y) / T, z: vz });
  const down = -(vz - G * T), up = down * BOUNCE, air = (2 * up) / G;
  const tau = Math.min(o.tau ?? TAU_HIT, air * 0.85);
  Object.assign(b, {
    by, live: true, dead: false, bounces: 0, hitT: s.t, serve: Boolean(o.serve), tossed: false, kind: o.kind || 'flat', grade: o.grade ?? 1,
    due: s.t + T + tau, cx: tx + b.vx * SKID * tau, cy: ty + b.vy * SKID * tau, in: !o.net && inside({ by, serve: o.serve }, tx, ty),
    landX: tx, landY: ty, landT: s.t + T,
  });
  // What it asks of the one who must return it. For you: how good the tap
  // must be. For the CPU: how hard it must run, against how fast it can.
  b.press = by === 1 ? o.press || 0 : 0;
  if (by === 0) {
    const lv = LEVELS[s.level], tired = Math.max(0, s.rally - 3) * 0.05;
    // A better shot is harder to see coming, and so is any shot late in a long rally.
    const fooled = rnd(s) > lv.read - tired ? [0.12, 0.45, 1][b.grade] : 0;
    b.late = lv.react + (rnd(s) < fooled ? 0.32 : 0);
    const need = Math.max(0, dist(s.cpu.x, s.cpu.y, b.cx + 0.55, b.cy + 0.25) - REACH) / Math.max(0.15, b.due - s.t - b.late);
    b.strain = need / lv.speed + tired;
  }
  s.rally++;
}
function fly(s) {
  const b = s.ball;
  if (!b.live) return;
  const was = b.y;
  let p = at(b, s.t);
  // The net stops a ball that reaches it below the tape.
  if (!b.dead && (was - NET) * (p.y - NET) < 0 && p.z < NET_H && b.bounces === 0) {
    from(b, s.t, { x: p.x, y: NET + (b.by === 0 ? -0.12 : 0.12), z: Math.max(0.1, p.z) }, { x: 0, y: b.by === 0 ? -0.8 : 0.8, z: 0.5 });
    b.dead = true;
    emit(s, 'net', { x: p.x, z: p.z, sfx: 'thud' });
    if (s.phase === 'rally') award(s, other(b.by), 'Net');
    return;
  }
  // The walls behind each baseline stop a ball that got away.
  if (p.y > LEN + WALL || p.y < -WALL) {
    const y = clamp(p.y, -WALL, LEN + WALL), back = b.vy - 0, down = b.vz - G * (s.t - b.t0);
    from(b, s.t, { x: p.x, y, z: Math.max(0, p.z) }, { x: b.vx * 0.25, y: -back * 0.18, z: Math.min(down, 0) * 0.4 });
    if (s.phase === 'rally' && !b.dead && b.bounces === 1) award(s, b.by, b.serve && s.rally === 1 ? 'Ace' : b.by === 0 ? 'Winner' : 'Missed');
    b.dead = true;
    emit(s, 'wall', { x: p.x, y, z: Math.max(0, p.z), sfx: 'thud' });
    p = at(b, s.t);
  }
  if (p.z <= 0 && s.t > b.t0) {
    // The exact moment it touched the court, so the bounce is where it was aimed.
    const d = (b.vz + Math.sqrt(b.vz * b.vz + 2 * G * b.z0)) / G, t = b.t0 + d;
    const hit = { x: b.x0 + b.vx * d, y: b.y0 + b.vy * d, z: 0 }, speed = -(b.vz - G * d);
    b.bounces++;
    if (speed * BOUNCE < 0.8 || b.bounces > 5) {
      b.live = false;
      Object.assign(b, hit);
      return;
    }
    emit(s, 'bounce', { x: hit.x, y: hit.y, n: b.bounces, sfx: b.bounces < 3 ? 'bounce' : null });
    from(b, t, hit, { x: b.vx * SKID, y: b.vy * SKID, z: speed * BOUNCE });
    p = at(b, s.t);
    if (b.bounces === 1 && s.phase === 'rally' && !b.dead) {
      if (!inside(b, hit.x, hit.y)) {
        if (b.serve && b.by === 0) fault(s, 'Fault');
        else award(s, other(b.by), 'Out');
      }
    } else if (b.bounces === 2 && s.phase === 'rally' && !b.dead) {
      award(s, b.by, b.serve && s.rally === 1 ? 'Ace' : b.by === 0 ? 'Winner' : 'Missed');
    }
  }
  Object.assign(b, p);
}

// ------------------------------------------------------------- the score
function stand(s) {
  // Who stands where for the next point.
  const side = (s.points[0] + s.points[1]) % 2 ? -1 : 1;
  Object.assign(s.me, { x: s.server === 0 ? side * 1.3 : -side * 1.6, y: -0.6, swing: -1, cool: 0 });
  Object.assign(s.cpu, { x: s.server === 1 ? -side * 1.3 : side * 1.6, y: BASE, swing: -1 });
  s.ball.live = false;
  s.ball.tossed = false;
  s.ball.dead = false;
  s.rally = 0;
}
export function scoreText(s) {
  const [a, b] = s.points;
  if (a >= 3 && b >= 3) return a === b ? ['40', '40'] : a > b ? ['AD', ''] : ['', 'AD'];
  return [POINTS[a], POINTS[b]];
}
function say(s, text, tone = 'plain') {
  s.call = { text, at: s.t, tone };
}
function fault(s, text) {
  s.faults++;
  s.ball.dead = true;
  s.ball.tossed = false;
  if (s.faults >= 2) return award(s, 1, 'Double fault');
  say(s, text);
  emit(s, 'fault', { sfx: 'back' });
  s.phase = 'serve';
  s.phaseT = -0.7;
  s.rally = 0;
}
function award(s, who, why) {
  if (s.phase === 'point' || s.phase === 'over') return;
  s.phase = 'point';
  s.phaseT = 0;
  s.ball.dead = true;
  s.points[who]++;
  s.played++;
  s.tip = false;
  const [a, b] = s.points, lead = who === 0 ? a - b : b - a, mine = s.points[who];
  let game = false;
  if (mine >= 4 && lead >= 2) {
    game = true;
    s.games[who]++;
    s.points = [0, 0];
    s.server = other(s.server);
  }
  const match = s.games[who] >= s.target;
  say(s, match ? (who === 0 ? 'Game, set, match' : 'Match to CPU') : game ? (who === 0 ? 'Game' : 'Game to CPU') : why, who === 0 ? 'good' : 'bad');
  emit(s, 'point', { who, why, game, match, sfx: match ? (who === 0 ? 'win' : 'lose') : who === 0 ? 'point' : 'lost' });
  if (match) s.won = who;
}

// ------------------------------------------------------------- the players
function runTo(p, x, y, by) {
  const d = dist(p.x, p.y, x, y);
  if (d < 0.01) return 0;
  const k = Math.min(1, by / d);
  p.x += (x - p.x) * k;
  p.y += (y - p.y) * k;
  return Math.min(d, by);
}
function grade(s) {
  const e = s.t - s.ball.due - LAG, a = Math.abs(e);
  return { e, level: a <= PERFECT ? 2 : a <= GOOD ? 1 : a <= WEAK ? 0 : -1 };
}
const GRADES = ['Close', 'Good', 'Perfect'];
// Your shot: the key is the kind of shot, the timing is how good it is.
function swing(s, key) {
  const b = s.ball, me = s.me;
  if (me.cool > 0) return;
  const serving = s.phase === 'serve' && s.server === 0 && b.tossed;
  const receiving = s.phase === 'rally' && b.by === 1 && b.live && !b.dead && b.hitT >= 0;
  if (!serving && !receiving) return;
  const { e, level } = grade(s), reached = Math.abs(e) <= (receiving ? LIMIT[b.press] : WEAK);
  me.swing = 0;
  me.key = key;
  if (!reached) {
    me.cool = 0.4;
    s.grade = { text: level >= 0 ? 'Not enough' : e < 0 ? 'Too early' : 'Too late', at: s.t, level: -1 };
    emit(s, 'whiff', { sfx: 'swing' });
    return;
  }
  s.grade = { text: receiving && b.press === 2 ? 'Saved' : GRADES[level], at: s.t, level };
  me.cool = 0.25;
  // The side the other player is not on.
  const away = Math.abs(s.cpu.x) > 0.4 ? -Math.sign(s.cpu.x) : b.x >= 0 ? -1 : 1;
  const hit = (tx, ty, T, o) => {
    strike(s, 0, tx, ty, T, { grade: level, ...o });
    emit(s, 'hit', { by: 0, level, x: b.x, y: b.y, z: b.z, kind: o?.kind || 'flat', sfx: level === 2 || key === 'ok' ? 'smash' : 'hit' });
  };
  // A ball meant to finish the point can only be scooped back, high and slow.
  if (receiving && b.press === 2) return hit(range(s, -1, 1), 20.5, 1.6, { kind: 'lob', grade: 1 });
  if (serving) {
    const tx = key === 'left' ? -2.9 : key === 'right' ? 2.9 : range(s, -0.8, 0.8);
    s.phase = 'rally';
    s.rally = 0;
    if (level === 0 && rnd(s) < 0.45) return hit(tx * 0.6, NET + BOX + 1.3, 0.9, { serve: true });
    return hit(tx * [0.5, 0.82, 1][level], NET + 5.3, [0.98, 0.8, 0.64][level], { serve: true, clear: 0.12 });
  }
  if (key === 'left' || key === 'right') {
    const d = key === 'left' ? -1 : 1;
    return hit(d * [1.3, 2.7, 3.6][level], [18.5, 20, 21][level], [1.08, 0.9, 0.76][level], { clear: 0.2 });
  }
  if (key === 'up') {
    if (level === 0) return hit(away * 0.8, 16, 1.3, { kind: 'lob' });
    return hit(away * [0, 1.4, 2.2][level], [0, 21.6, 22.6][level], 1.62, { kind: 'lob' });
  }
  if (key === 'down') {
    if (level === 0) return hit(away * 1.5, NET + 2.4, 0.9, { net: true, kind: 'drop' });
    return hit(away * [0, 1.8, 2.6][level], NET + [0, 3.6, 2.3][level], 0.98, { kind: 'drop', tau: 0.62 });
  }
  // OK: the smash.
  if (level === 0) return hit(away * 1.2, LEN + 1.6, 0.82, { kind: 'smash' });
  return hit(away * [0, 1.7, 3.4][level], [0, 20.4, 21.4][level], [0, 0.74, 0.6][level], { kind: 'smash', clear: 0.12 });
}
function cpuHits(s) {
  const b = s.ball, lv = LEVELS[s.level], cpu = s.cpu;
  cpu.swing = 0;
  const yours = b.grade, strain = clamp((b.strain - 0.5) / 0.5, 0, 1);
  const hit = (tx, ty, T, o = {}) => {
    strike(s, 1, tx, ty, T, { grade: 1, ...o });
    // A fast ball skids a long way after it lands. Aim it shorter, so the
    // place you meet it is still on the screen.
    if (b.in && b.cy < DEEP) {
      s.rally--;
      strike(s, 1, tx, ty + (DEEP - b.cy), T, { grade: 1, ...o });
    }
    emit(s, 'hit', { by: 1, level: o.press || 0, x: b.x, y: b.y, z: b.z, kind: o.kind || 'flat', sfx: o.press ? 'smash' : 'hit' });
  };
  if (rnd(s) < lv.err + strain * lv.wild) {
    // A mistake under pressure: into the net, long or wide.
    const r = rnd(s);
    if (r < 0.4) return hit(range(s, -2, 2), 5, 0.9, { net: true });
    if (r < 0.75) return hit(range(s, -2.5, 2.5), -range(s, 0.5, 1.8), 1.0);
    return hit((rnd(s) < 0.5 ? -1 : 1) * (HALF + range(s, 0.3, 1.2)), range(s, 3, 7), 1.0);
  }
  const open = (s.me.x > 0 ? -1 : 1) * range(s, 2.2, 3.4);
  // At full stretch all it can do is float the ball back.
  if (strain > 0.55) return hit(range(s, -1.5, 1.5), range(s, 5, 8), lv.pace[0], { kind: 'lob' });
  // A Close tap from you is a ball it can finish with. A Good one it can attack.
  const press = yours === 0 ? (rnd(s) < lv.kill ? 2 : 1) : yours === 1 ? (rnd(s) < lv.attack ? 1 : 0) : 0;
  if (press === 2) return hit(open, range(s, 3, 5), lv.pace[2] * 0.8, { kind: 'smash', clear: 0.15, press });
  if (press === 1) return hit(open, range(s, 2.6, 4.6), lv.pace[2], { clear: 0.2, press });
  const r = rnd(s);
  return hit(range(s, -3.3, 3.3), range(s, 2.6, 5.6), r < 0.25 ? lv.pace[0] : lv.pace[1], { kind: r < 0.25 ? 'lob' : 'flat' });
}

export function step(s, dt, input) {
  s.t += dt;
  s.phaseT += dt;
  const b = s.ball, me = s.me, cpu = s.cpu, lv = LEVELS[s.level];
  if (me.swing >= 0 && (me.swing += dt) > 0.36) me.swing = -1;
  if (cpu.swing >= 0 && (cpu.swing += dt) > 0.36) cpu.swing = -1;
  me.cool = Math.max(0, me.cool - dt);
  me.run = cpu.run = 0;

  if (s.phase === 'over') return fly(s);
  for (const key of ['left', 'right', 'up', 'down', 'ok']) if (input[key]) { swing(s, key); break; }

  if (s.phase === 'serve') {
    if (s.server === 0) {
      // Your serve: the ball goes up by itself, and the tap is the hit.
      if (!b.tossed && s.phaseT >= 0.9) {
        from(b, s.t, { x: me.x + 0.45, y: 0.1, z: 1.5 }, { x: 0, y: 0, z: 6.1 });
        Object.assign(b, { live: true, tossed: true, dead: false, by: 1, bounces: 0, hitT: -1, due: s.t + 0.6, cx: me.x + 0.45, cy: 0.1, serve: true });
        emit(s, 'toss', { sfx: 'whoosh' });
      }
      if (b.tossed) {
        Object.assign(b, at(b, s.t));
        if (b.z < 0.5 && s.t > b.due) fault(s, 'Fault');
      } else fly(s);
    } else if (s.phaseT >= 1.0) {
      if (!b.tossed) {
        from(b, s.t, { x: cpu.x - 0.45, y: LEN - 0.1, z: 1.5 }, { x: 0, y: 0, z: 6.1 });
        Object.assign(b, { live: true, tossed: true, dead: false, by: 0, bounces: 0, hitT: -1, due: s.t + 0.6, serve: true });
      }
      Object.assign(b, at(b, s.t));
      if (s.t >= b.due) {
        cpu.swing = 0;
        s.phase = 'rally';
        s.rally = 0;
        strike(s, 1, (rnd(s) < 0.5 ? -1 : 1) * range(s, 0.6, 3), NET - range(s, 4.2, 5.6), lv.serve, { serve: true, clear: 0.14, press: rnd(s) < lv.attack * 0.5 ? 1 : 0 });
        emit(s, 'hit', { by: 1, level: 1, x: b.x, y: b.y, z: b.z, sfx: 'hit' });
      }
    }
    return;
  }

  fly(s);
  if (s.phase === 'rally' && b.live && !b.dead) {
    if (b.by === 1) {
      // Your player gets to the ball in time, always. The timing is yours.
      const left = Math.max(0.05, b.due - s.t);
      // It stops short of the edge of the screen when a ball is going out.
      const tx = clamp(b.cx - 0.55, -5.4, 5.4), ty = clamp(b.cy - 0.25, DEEP - 0.35, NET - 1.5);
      me.run = runTo(me, tx, ty, Math.max(3, dist(me.x, me.y, tx, ty) / left) * dt);
      runTo(cpu, 0, BASE, lv.speed * 0.62 * dt);
    } else {
      runTo(me, 0, -0.6, 3.6 * dt);
      if (s.t >= b.hitT + b.late && s.t < b.due + 0.1) {
        // Forward is a sprint, backward is slow, the way it is for a person.
        const back = cpu.y < LEN - 2 && b.cy > cpu.y + 1 ? 0.62 : b.cy < cpu.y - 2 ? 1.25 : 1;
        cpu.run = runTo(cpu, b.cx + 0.55, b.cy + 0.25, lv.speed * back * dt);
      }
      if (s.t >= b.due && b.in && b.bounces === 1) {
        const d = dist(cpu.x - 0.55, cpu.y - 0.25, b.x, b.y);
        if (d <= REACH) cpuHits(s);
      }
    }
    // Past you: the ball you did not hit.
    if (b.by === 1 && s.t > b.due + WEAK + 0.25 && b.in && s.phase === 'rally') award(s, 1, b.serve && s.rally === 1 ? 'Ace' : 'Missed');
  } else {
    runTo(me, me.x * 0.6, -0.6, 2.5 * dt);
    runTo(cpu, cpu.x * 0.6, BASE, 2.5 * dt);
  }

  if (s.phase === 'point' && s.phaseT > 2.1) {
    if (s.won !== undefined) {
      s.phase = 'over';
      s.over = { win: s.won === 0, title: s.won === 0 ? 'You win' : 'CPU wins', sub: `${s.games[0]} games to ${s.games[1]}` };
      return;
    }
    s.phase = 'serve';
    s.phaseT = 0;
    s.faults = 0;
    stand(s);
  }
}

// A practice player, for the title screen and for the checks. `wobble` is
// how far its taps stray from the right moment, in seconds.
export function makeBot(wobble = 0.1, lapse = 0.06) {
  return s => {
    const b = s.ball;
    const mine = (s.phase === 'serve' && s.server === 0 && b.tossed) || (s.phase === 'rally' && b.by === 1 && b.live && !b.dead);
    if (!mine) return [];
    s.bot ??= { due: -1, seed: s.seed ^ 0x51ed };
    if (s.bot.due !== b.due) {
      const r = () => rnd(s.bot);
      s.bot.due = b.due;
      // Now and then a person's tap is simply off.
      s.bot.when = b.due + LAG + (r() < lapse ? (r() * 2 - 1) * 0.3 : (r() + r() - 1) * wobble);
      const roll = r();
      s.bot.key = s.phase === 'serve' ? (roll < 0.5 ? 'left' : 'right')
        : s.cpu.y < NET + 6 ? (roll < 0.5 ? 'up' : s.cpu.x > 0 ? 'left' : 'right')
          : roll < 0.14 ? 'down' : roll < 0.3 ? 'ok' : s.cpu.x > 0 ? 'left' : 'right';
      s.bot.done = false;
    }
    if (!s.bot.done && s.t >= s.bot.when) {
      s.bot.done = true;
      return [s.bot.key];
    }
    return [];
  };
}

// ------------------------------------------------------------- the picture
// The court is a real place now (world.js): a stadium at night, two people,
// a ball that throws a shadow. The rules above still count in their own
// metres, and P turns a place on the court into a place in that world:
// x across, then height, then depth toward the camera.
const P = (x, y, z = 0) => [x, z, NET - y];
const CAM = { eye: [0, 7.4, NET + 15.2], target: [0, 0.6, 3.2], fov: 30 };
const NIGHT = {
  sky: ['#050816', '#1b2152', '#0a0f22'], stars: 0.9, sunDisc: 0, sun: [0.28, 1, 0.42], sunColor: '#e6ecff', sunPower: 2.5,
  skyLight: '#1c2a66', groundLight: '#12305a', fog: 0.009, fogColor: '#0c1230', bloom: 1.1, exposure: 1.0, vignette: 0.9,
  shadow: { x: 0, y: 0, z: 1, r: 19 },
};
const still = new Scene().look(CAM);
// Where a point of the court is on the screen with the camera at rest, and
// how many pixels a metre is there.
export function project(x, y, z = 0) {
  const [sx, sy, k] = still.project(...P(x, y, z));
  return [sx, sy, k];
}
const mem = new WeakMap();
const WIDE = HALF + 1.37;
const CROWD = ['#1e2248', '#2f2850', '#1a3558', '#44243a', '#4a3a22', '#22443c', '#6a6678', '#26283e'];
let arena = null, seats = [];

// Everything that never moves, melted into one shape: the ground, the
// lines, the walls, three stands full of people, the four lamp masts.
function buildArena() {
  const b = new Builder(), dice = { seed: 77 };
  b.box(0, -0.06, -4, 120, 0.1, 130, '#0a3338');
  const stripe = (x, z, w, d) => b.box(x, 0.022, z, w, 0.012, d, '#f4f7ff', 0.25);
  for (const x of [-WIDE, -HALF, HALF, WIDE]) stripe(x, 0, 0.07, LEN + 0.07);
  for (const z of [-NET, NET]) stripe(0, z, WIDE * 2 + 0.07, 0.1);
  for (const z of [-BOX, BOX]) stripe(0, z, HALF * 2, 0.07);
  stripe(0, 0, 0.07, BOX * 2);
  stripe(0, NET - 0.15, 0.07, 0.3);
  stripe(0, -NET + 0.15, 0.07, 0.3);
  // The boards round the court, each with a line of light along the top.
  const board = (x, z, w, d) => { b.box(x, 0.55, z, w, 1.1, d, '#0d2550'); b.box(x, 1.12, z, w, 0.05, d + 0.02, '#58c4ff', 2.2); };
  board(0, -NET - WALL - 0.4, WIDE * 2 + 10, 0.3);
  for (const side of [-1, 1]) board(side * (WIDE + 4.8), 0, 0.3, LEN + 2 * WALL + 1);
  // A stand: steps that climb away from the court, and a person on each seat.
  const stand = (cx, cz, wide, rows, ax, az) => {
    for (let r = 0; r < rows; r++) {
      const out = 1 + r * 0.95, y = 0.9 + r * 0.6, x = cx + ax * out, z = cz + az * out;
      b.box(x, y / 2, z, ax ? 0.95 : wide, y, ax ? wide : 0.95, r % 2 ? '#141a3e' : '#181f48');
      for (let i = 0, n = Math.floor(wide / 0.62); i < n; i++) {
        if (rnd(dice) < 0.12) continue;
        const along = (i + 0.5) * 0.62 - wide / 2 + (rnd(dice) - 0.5) * 0.1, px = ax ? x : cx + along, pz = ax ? cz + along : z;
        const tone = CROWD[Math.floor(rnd(dice) * CROWD.length)], tall = 0.5 + rnd(dice) * 0.12;
        b.box(px, y + tall / 2, pz, 0.4, tall, 0.3, tone);
        b.box(px, y + tall + 0.13, pz, 0.2, 0.22, 0.2, rnd(dice) < 0.5 ? '#7a5c4a' : '#523a2c');
        if (rnd(dice) < 0.25) seats.push([px, y + tall + 0.25, pz]);
      }
    }
    // The wall behind the last row.
    const out = 1 + rows * 0.95, y = 0.9 + rows * 0.6;
    b.box(cx + ax * out, y / 2 + 0.6, cz + az * out, ax ? 0.5 : wide, y + 1.2, ax ? wide : 0.5, '#0b1030');
  };
  stand(0, -NET - WALL - 0.6, 44, 7, 0, -1);
  for (const side of [-1, 1]) stand(side * (WIDE + 5), -2, 40, 9, side, 0);
  // Four masts with a rack of lamps on each.
  for (const [x, z] of [[-15, -27], [15, -27], [-24, 8], [24, 8]]) {
    b.rod(x, 0, z, x, 15, z, 0.22, '#0a0d22');
    b.push().move(x, 15.6, z).turnY(Math.atan2(-x, -z)).turnX(0.5);
    b.box(0, 0, 0, 3.4, 1.7, 0.3, '#0d1030');
    for (let i = 0; i < 8; i++) b.box(-1.2 + (i % 4) * 0.8, -0.4 + Math.floor(i / 4) * 0.8, 0.18, 0.55, 0.55, 0.08, '#ffffff', 9);
    b.pop();
  }
  // The posts of the net, and the umpire's high chair.
  for (const side of [-1, 1]) b.rod(side * (HALF + 1.6), 0, 0, side * (HALF + 1.6), NET_H + 0.07, 0, 0.05, '#c9d2e8');
  b.push().move(HALF + 3.1, 0, 0);
  for (const [x, z] of [[-0.35, -0.35], [0.35, -0.35], [-0.35, 0.35], [0.35, 0.35]]) b.rod(x, 0, z, x * 0.7, 1.7, z * 0.7, 0.035, '#d8def0');
  b.box(0, 1.72, 0, 0.7, 0.08, 0.7, '#e9eefc');
  b.box(0.3, 2.1, 0, 0.08, 0.7, 0.7, '#e9eefc');
  b.push().move(0, 0.82, 0).turnY(-Math.PI / 2);
  human(b, { hip: [0, 1.05, 0], footL: [0.12, 0.55, 0.35], footR: [-0.12, 0.55, 0.35], handL: [0.2, 1.0, 0.3], handR: [-0.2, 1.0, 0.3] }, { shirt: '#f4f7ff', pants: '#1a2140', size: 0.95 });
  b.pop().pop();
  return b.done();
}

// How a player stands at this moment: ready, running, or in a swing.
function stance(o) {
  const p = { hip: [0, 0.84 + Math.sin(o.t * 6 + o.far) * 0.012, 0], lean: 0.24, head: [-0.12, 0], footL: [0.2, 0.07, 0.02], footR: [-0.2, 0.07, -0.02], handR: [-0.3, 1.0, 0.32], handL: [0.1, 1.0, 0.36] };
  const sp = clamp(o.speed / 5, 0, 1);
  if (sp > 0.06) {
    const f = o.t * (9 + sp * 6), a = Math.sin(f), b = Math.cos(f), far = 0.12 + sp * 0.24;
    p.footL = [0.13 + o.lx * a * far, 0.07 + Math.max(0, b) * 0.22 * sp, o.lz * a * far];
    p.footR = [-0.13 - o.lx * a * far, 0.07 + Math.max(0, -b) * 0.22 * sp, -o.lz * a * far];
    p.hip = [0, 0.84 + Math.abs(a) * 0.03, 0];
    p.tilt = -o.lx * 0.2 * sp;
    p.lean = 0.24 + o.lz * 0.16 * sp;
    p.handL = [0.34, 1.0 - a * 0.12, 0.2 + a * 0.16];
  }
  if (o.mood > 0) {
    // The point is yours: a jump and a fist in the air.
    const up = Math.abs(Math.sin(o.since * 7)) * 0.16 * o.mood;
    p.hip = [0, 0.9 + up, 0];
    p.footL = [0.16, 0.07 + up, 0];
    p.footR = [-0.16, 0.07 + up, 0];
    p.handL = [0.3, 1.5 + 0.5 * o.mood, 0.15];
    p.handR = [-0.42, 1.2 + 0.3 * o.mood, 0.2];
    p.lean = 0;
    p.head = [-0.35, 0];
  } else if (o.mood < 0) {
    // The point is lost: the head drops and the shoulders with it.
    p.hip = [0, 0.82, 0];
    p.lean = 0.24 - o.mood * 0.3;
    p.head = [0.5, 0];
    p.handL = [0.2, 0.62, 0.3];
    p.handR = [-0.3, 0.6, 0.3];
  }
  if (o.toss) {
    p.handL = [0.16, 1.95, 0.22];
    p.handR = [-0.34, 1.55, -0.3];
    p.lean = 0.05;
    p.head = [-0.5, 0];
  }
  if (o.swing >= 0) {
    const e = ease.out(clamp(o.swing / 0.28, 0, 1));
    if (o.kind === 'smash' || o.kind === 'serve') {
      p.handR = [lerp(-0.3, -0.05, e), lerp(2.0, 0.9, e), lerp(-0.25, 0.6, e)];
      p.lean = 0.1 + e * 0.4;
      p.handL = [0.25, lerp(1.6, 0.9, e), 0.2];
    } else {
      const [a0, a1, h0, h1] = o.kind === 'lob' ? [-2.0, 1.3, 0.45, 1.8] : o.kind === 'drop' ? [-1.2, 0.7, 1.3, 0.8] : [-2.1, 1.5, 0.75, 1.35];
      const a = lerp(a0, a1, e);
      p.handR = [0.62 * Math.sin(a), lerp(h0, h1, e), 0.15 + 0.55 * Math.cos(a)];
      p.twist = a * 0.32;
      p.handL = [0.36, 1.05, 0.05];
    }
  }
  return p;
}
// The racket in the right hand: a handle along the forearm and a strung head.
function racket(sc, j, color) {
  const d = norm(add(norm(sub(j.haR, j.elR)), [0, 0.3, 0])), a = j.haR, grip = add(a, mulS(d, 0.3)), head = add(a, mulS(d, 0.5));
  const side = norm(cross(d, j.face)), flat = cross(side, d);
  sc.push().home();
  sc.rod(a[0], a[1], a[2], grip[0], grip[1], grip[2], 0.02, '#e9eefc');
  sc.frame(head, mulS(side, 0.15), flat, mulS(d, 0.2));
  sc.disc(0, 0, 0, 1, color, { glow: 0.9 }, 0.85);
  sc.disc(0, 0, 0, 0.86, '#ffffff', { alpha: 0.2 });
  sc.pop();
}
const YOU = { shirt: '#ff7a4d', pants: '#22264a', legs: '#f2c7a5', skin: '#f2c7a5', hair: '#3a2a22', hat: 'band', hatColor: '#ffd166' };
const CPU = { shirt: '#35c9f5', pants: '#16224a', legs: '#e8b895', skin: '#e8b895', hair: '#1c1a2e', hat: 'band', hatColor: '#b8f3ff' };

function board(g, s) {
  const [a, b] = scoreText(s), x = 64, y = 54;
  rr(g, x, y, 470, 150, 22);
  g.fillStyle = 'rgba(6,10,26,.72)';
  g.fill();
  [['You', '#ff8a5c', s.games[0], a, 0], ['CPU', '#5ce1ff', s.games[1], b, 1]].forEach(([name, color, games, pts, who], i) => {
    const row = y + 42 + i * 66;
    disc(g, x + 34, row, 9, color);
    label(g, name, x + 58, row + 2, 36, '#fff', 'left', 700);
    if (s.server === who && s.phase !== 'over') disc(g, x + 176, row, 7, '#d8ff3e');
    big(g, String(games), x + 268, row + 3, 54, 'rgba(255,255,255,.9)');
    rr(g, x + 326, row - 27, 116, 54, 12);
    g.fillStyle = color;
    g.fill();
    big(g, pts, x + 384, row + 3, 44, '#0a0c18');
  });
  label(g, `First to ${s.target}`, x + 470, y + 172, 24, 'rgba(255,255,255,.6)', 'right', 600);
}

export function draw(g, s, view) {
  const { sc, fx } = three(view);
  arena ??= buildArena();
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { trail: [], flash: 0, lit: [], marks: [], net: { x: 0, v: 0 }, squash: 0, punch: 0, cam: [0, 0], who: [{ x: s.me.x, y: s.me.y, v: [0, 0] }, { x: s.cpu.x, y: s.cpu.y, v: [0, 0] }] }));
  const b = s.ball, t = view.t, dt = Math.min(view.dt || 1 / 60, 0.1);

  for (const e of view.events) {
    if (e.type === 'bounce') {
      if (e.y < -4 || e.y > LEN + 4) continue;
      const [x, y, z] = P(e.x, e.y);
      m.marks.push({ x, z, at: t });
      if (m.marks.length > 14) m.marks.shift();
      m.squash = 1;
      fx.burst(x, 0.05, z, 7, { kind: 'puff', speed: 1.4, flat: 0.7, up: 0.6, life: 0.5, size: 0.16, colors: ['#cfe0ff'], drag: 3 });
    } else if (e.type === 'hit') {
      const [x, y, z] = P(e.x, e.y, e.z);
      fx.burst(x, y, z, 6 + e.level * 10, { kind: e.level === 2 ? 'streak' : 'glow', speed: 4 + e.level * 4, life: 0.35, size: 0.09 + e.level * 0.03, colors: e.level === 2 ? ['#ffffff', '#d8ff3e', '#ffd166'] : ['#ffffff', '#d8ff3e'], drag: 4 });
      if (e.level === 2) m.punch = 1;
      view.shake(e.level === 2 ? 14 : e.level === 1 ? 4 : 0);
    } else if (e.type === 'wall') {
      const [x, y, z] = P(e.x, e.y, e.z);
      fx.burst(x, y, z, 5, { kind: 'puff', speed: 1.2, life: 0.4, size: 0.14, colors: ['#cfe0ff'] });
    } else if (e.type === 'net') {
      fx.burst(e.x, e.z, 0, 10, { kind: 'glow', speed: 2.2, life: 0.4, size: 0.07, grav: 9, colors: ['#ffffff'] });
      m.net.v += b.by === 0 ? -3 : 3;
      view.shake(8);
    } else if (e.type === 'point') {
      m.flash = 1;
      m.won = { who: e.who, at: t };
      if (e.who === 0) confetti(fx, s.me.x, 4, NET - s.me.y - 2, e.game ? 110 : 30, 9);
    }
  }

  // The camera leans after the ball a little, and jumps in on a perfect hit.
  m.punch = Math.max(0, m.punch - dt * 3.5);
  glide(m.cam, [clamp(b.live ? b.x : 0, -5, 5) * 0.14 + s.me.x * 0.06, s.me.x * 0.1], dt, 3);
  sc.look({ ...NIGHT, ...CAM, eye: [CAM.eye[0] + m.cam[0], CAM.eye[1], CAM.eye[2]], target: [CAM.target[0] + m.cam[0] * 0.5 + m.cam[1], CAM.target[1], CAM.target[2]], fov: CAM.fov - m.punch * 1.2 });
  sc.mesh(arena);
  sc.box(0, -0.004, 0, WIDE * 2 + 9.3, 0.02, LEN + 2 * WALL + 0.5, '#0c4a58', { gloss: 0.35, fx: 2, p: 4 });
  sc.box(0, 0.006, 0, WIDE * 2, 0.02, LEN, '#2a6ad6', { gloss: 0.55, fx: 2, p: 5 });
  // The floodlights pool on the court.
  sc.light(0, 9, 5, '#9fc4ff', 19, 1.3).light(0, 9, -6, '#9fc4ff', 19, 1.3);

  // Where the ball has landed, for a few seconds.
  for (const k of m.marks) {
    const age = (t - k.at) / 6;
    if (age < 1) sc.disc(k.x, 0.026, k.z, 0.11, '#dfeaff', { alpha: 0.5 * (1 - age) });
  }

  // The net: a dark sheet you can see through, its cords, and the white tape.
  const sway = spring(m.net, 0, dt, 90, 6) * 0.05, across = (HALF + 1.6) * 2;
  sc.box(0, NET_H / 2, sway * 0.5, across, NET_H, 0.02, '#0a1230', { alpha: 0.42 });
  for (let i = 1; i < 6; i++) sc.box(0, (NET_H * i) / 6, sway * 0.5, across, 0.012, 0.025, '#dfe6ff', { alpha: 0.2 });
  for (let i = -17; i <= 17; i++) sc.box(i * 0.33, NET_H / 2, sway * 0.5, 0.012, NET_H, 0.025, '#dfe6ff', { alpha: 0.16 });
  sc.box(0, NET_H, sway, across, 0.07, 0.05, '#f4f7ff', 0.3);
  sc.box(0, NET_H / 2, sway * 0.5, 0.06, NET_H, 0.04, '#f4f7ff', 0.2);

  // The ring: it closes on the spot where the ball will be, at the moment to tap.
  const mine = (s.phase === 'rally' && b.by === 1 && b.live && !b.dead) || (s.phase === 'serve' && s.server === 0 && b.tossed);
  if (mine) {
    const left = b.due - s.t, [cx, , cz] = P(b.cx, Math.max(0, b.cy));
    if (left > -WEAK) {
      // White for an ordinary ball, amber for a fast one, red for one that
      // takes a perfect tap. It turns green for the moment to tap.
      const k = clamp(left / 0.9, 0, 1), now = Math.abs(left) <= LIMIT[Math.max(1, b.press || 0)];
      const tone = now ? '#d8ff3e' : ['#ffffff', '#ffb347', '#ff5d73'][b.press || 0];
      sc.disc(cx, 0.03, cz, 0.58, tone, { alpha: now ? 0.3 : 0.08 });
      sc.disc(cx, 0.034, cz, 0.62, tone, { alpha: 0.95, glow: 2.5 }, 0.86);
      sc.disc(cx, 0.038, cz, 0.62 * (1 + k * 3.2), tone, { alpha: 1 - k * 0.5, glow: 1.6 }, 1 - 0.1 / (1 + k * 3.2));
      if (now) sc.light(cx, 0.6, cz, '#d8ff3e', 3.5, 1.6);
    }
  }

  // The two players. How fast and which way each one moves is read from
  // where they were a moment ago.
  [[s.me, YOU, 0], [s.cpu, CPU, 1]].forEach(([p, look, who]) => {
    const w = m.who[who], far = who === 1;
    if (dt > 0) glide(w.v, [(p.x - w.x) / dt, (p.y - w.y) / dt], dt, 10);
    w.x = p.x; w.y = p.y;
    const speed = Math.hypot(w.v[0], w.v[1]), dir = speed > 0.05 ? [w.v[0] / speed, w.v[1] / speed] : [0, 0];
    const serving = s.phase === 'serve' && s.server === who && b.tossed;
    const kind = p.swing >= 0 ? (b.serve && s.rally <= 1 ? 'serve' : far ? b.kind : { up: 'lob', down: 'drop', ok: 'smash' }[p.key] || 'flat') : 'flat';
    // You face away from the camera, the CPU faces it.
    // For two seconds after a point the winner cheers and the loser sags.
    const since = m.won && s.phase !== 'rally' ? t - m.won.at : 9, mood = since > 0.25 && since < 2 ? (m.won.who === who ? 1 : -1) * clamp((since - 0.25) * 4, 0, 1) * clamp((2 - since) * 3, 0, 1) : 0;
    const o = { t, far: who, speed: clamp(speed, 0, 9), lx: far ? dir[0] : -dir[0], lz: far ? -dir[1] : dir[1], swing: p.swing, kind, toss: serving && p.swing < 0, mood, since };
    const [x, , z] = P(p.x, p.y);
    sc.push().move(x, 0, z).turnY(far ? 0 : Math.PI);
    const j = human(sc, stance(o), look);
    sc.pop();
    racket(sc, j, look.hatColor);
    if (p.swing >= 0 && p.swing < 0.2) {
      // The path the racket has just cut through the air.
      w.arc ??= [];
      w.arc.push(add(j.haR, mulS(norm(sub(j.haR, j.elR)), 0.5)));
      if (w.arc.length > 6) w.arc.shift();
      for (let i = 1; i < w.arc.length; i++) sc.streak(...w.arc[i - 1], ...w.arc[i], 0.12, '#ffffff', 0.25 * (i / w.arc.length));
    } else w.arc = null;
  });

  // The ball, the light it leaves behind, and a soft dark spot under it.
  const showBall = b.live || s.phase === 'point';
  const [bx, by, bz] = P(b.x, b.y, Math.max(b.z, 0));
  m.squash = Math.max(0, m.squash - dt * 9);
  m.trail.push([bx, by + 0.06, bz, showBall && b.live]);
  if (m.trail.length > 12) m.trail.shift();
  if (showBall) {
    for (let i = 1; i < m.trail.length; i++) {
      const a = m.trail[i - 1], c = m.trail[i];
      if (!a[3] || !c[3] || Math.hypot(c[0] - a[0], c[1] - a[1], c[2] - a[2]) > 4) continue;
      sc.streak(a[0], a[1], a[2], c[0], c[1], c[2], 0.07 * (i / m.trail.length), '#d8ff3e', 0.55 * (i / m.trail.length));
    }
    sc.disc(bx, 0.028, bz, 0.13 + by * 0.03, '#02040c', { alpha: clamp(0.5 - by * 0.07, 0.1, 0.5) });
    sc.ball(bx, by + 0.06, bz, 0.062 * (1 + m.squash * 0.3), '#e6ff5a', { glow: 1.6, gloss: 0.3 }, 0.062 * (1 - m.squash * 0.4));
    sc.glow(bx, by + 0.06, bz, 0.3, '#d8ff3e', 0.5);
  }

  // Camera flashes in the stands, more of them after a point.
  m.flash = Math.max(0, m.flash - dt * 0.5);
  if (seats.length && Math.random() < 0.08 + m.flash * 0.9) m.lit.push({ at: t, p: seats[Math.floor(Math.random() * seats.length)] });
  m.lit = m.lit.filter(f => t - f.at < 0.3);
  for (const f of m.lit) sc.glow(f.p[0], f.p[1], f.p[2], 0.9, '#ffffff', 1 - (t - f.at) / 0.3);
  fx.draw(sc);

  // The words over the world. How good the tap was, beside your player.
  if (s.grade && s.t - s.grade.at < 0.8) {
    const k = (s.t - s.grade.at) / 0.8, [x, y] = sc.project(...P(s.me.x, s.me.y, 2.1));
    g.save();
    g.globalAlpha = 1 - ease.in(k);
    const pop = 1 + (1 - ease.out(clamp(k * 5, 0, 1))) * 0.6;
    g.translate(x, y - k * 46);
    g.scale(pop, pop);
    big(g, s.grade.text.toUpperCase(), 0, 0, s.grade.level === 2 ? 76 : 56, ['#ffd166', '#ffffff', '#d8ff3e'][s.grade.level] || '#ff6b7a');
    g.restore();
  }
  // The call: Out, Ace, Game.
  if (s.call && s.t - s.call.at < 1.9 && !view.demo) {
    const k = (s.t - s.call.at) / 1.9, pop = ease.back(clamp(k * 6, 0, 1));
    g.save();
    g.globalAlpha = k > 0.8 ? (1 - k) / 0.2 : 1;
    g.translate(W / 2, 520);
    g.scale(pop, pop);
    const wide = Math.max(420, s.call.text.length * 62 + 140);
    rr(g, -wide / 2, -78, wide, 156, 78);
    g.fillStyle = s.call.tone === 'good' ? 'rgba(216,255,62,.95)' : s.call.tone === 'bad' ? 'rgba(20,24,52,.92)' : 'rgba(255,255,255,.94)';
    g.fill();
    big(g, s.call.text.toUpperCase(), 0, 6, 104, s.call.tone === 'bad' ? '#fff' : '#0a0c18');
    g.restore();
  }
  if (view.demo) return;
  board(g, s);
  if (s.tip && s.phase !== 'over') {
    rr(g, W / 2 - 290, 62, 580, 76, 38);
    g.fillStyle = 'rgba(6,10,26,.72)';
    g.fill();
    label(g, 'Tap when the ring closes', W / 2, 102, 36, '#fff', 'center', 600);
  }
  legend(g, [['left right', 'Aim'], ['up', 'Lob'], ['down', 'Drop'], ['ok', 'Smash']]);
}

export default {
  id: 'tennis',
  name: 'Tennis',
  tagline: 'Tap when the ring closes',
  options: [
    { key: 'level', label: 'CPU', values: LEVELS.map(l => l.name), start: 1 },
    { key: 'games', label: 'First to', values: ['1 game', '2 games', '3 games'], start: 1 },
  ],
  create, step, draw,
  bot: makeBot(0.1),
  peek: s => ({ phase: s.phase, points: [...s.points], games: [...s.games], server: s.server, rally: s.rally, ballBy: s.ball.by, live: s.ball.live, due: +(s.ball.due - s.t).toFixed(3), over: s.over }),
};
