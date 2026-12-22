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
import { W, H, TAU, clamp, lerp, ease, rnd, range, emit, sky, glow, shadow, disc, poly, rr, label, big, legend, CONFETTI } from './kit.js';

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
const NEAR = 152, FAR = 86;                       // pixels for one metre, at each baseline
const A = 1 / NEAR, B = (1 / FAR - 1 / NEAR) / LEN;
const K = (930 - 372) / (NEAR - FAR), TOP = 930 - K * NEAR;
// Where a point of the court is on the screen, and how big things are there.
export function project(x, y, z = 0) {
  const s = 1 / (A + B * y);
  return [W / 2 + x * s, TOP + K * s - z * s * 0.92, s];
}
const mem = new WeakMap();
let backdrop = null;

function paintBackdrop(doc) {
  const c = doc.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d');
  sky(g, ['#070a1f', '#161443', '#3a1d5c', '#16233f']);
  // The stands: rows of people as small dots of light.
  let seed = { seed: 77 };
  for (let rowN = 0; rowN < 9; rowN++) {
    const y = 96 + rowN * 26, wide = 880 + rowN * 54;
    g.fillStyle = `rgba(${18 + rowN * 3},${20 + rowN * 3},${52 + rowN * 4},1)`;
    g.fillRect(W / 2 - wide, y, wide * 2, 28);
    for (let i = 0; i < 150; i++) {
      const x = W / 2 + (rnd(seed) * 2 - 1) * wide, tone = rnd(seed);
      g.fillStyle = tone < 0.5 ? 'rgba(160,170,230,.26)' : tone < 0.8 ? 'rgba(255,200,170,.3)' : 'rgba(255,255,255,.42)';
      g.fillRect(x, y + 6 + rnd(seed) * 14, 5, 6);
    }
  }
  // The wall behind the court, and the ground around it.
  const wall = g.createLinearGradient(0, 322, 0, 372);
  wall.addColorStop(0, '#0b1d3a');
  wall.addColorStop(1, '#0e2a4f');
  g.fillStyle = wall;
  g.fillRect(0, 322, W, 60);
  label(g, 'S T A G E   O P E N', W / 2, 349, 26, 'rgba(255,255,255,.34)', 'center', 700);
  const ground = g.createLinearGradient(0, 372, 0, H);
  ground.addColorStop(0, '#0e5a57');
  ground.addColorStop(1, '#0a3f45');
  g.fillStyle = ground;
  g.fillRect(0, 372, W, H - 372);
  // The court.
  const corner = (x, y) => project(x, y).slice(0, 2);
  const court = g.createLinearGradient(0, 372, 0, 930);
  court.addColorStop(0, '#2463c9');
  court.addColorStop(1, '#3b86f0');
  poly(g, [corner(-HALF - 1.37, 0), corner(HALF + 1.37, 0), corner(HALF + 1.37, LEN), corner(-HALF - 1.37, LEN)], court);
  // Light pooled in the middle of the court.
  g.save();
  g.globalCompositeOperation = 'lighter';
  glow(g, W / 2, 640, 760, '#7fb6ff', 0.2);
  g.restore();
  g.strokeStyle = 'rgba(255,255,255,.95)';
  g.lineCap = 'butt';
  const stripe = (x0, y0, x1, y1) => {
    const [ax, ay, as] = project(x0, y0), [bx, by, bs] = project(x1, y1);
    g.lineWidth = Math.max(3, ((as + bs) / 2) * 0.07);
    g.beginPath();
    g.moveTo(ax, ay);
    g.lineTo(bx, by);
    g.stroke();
  };
  for (const x of [-HALF - 1.37, -HALF, HALF, HALF + 1.37]) stripe(x, 0, x, LEN);
  for (const y of [0, LEN]) stripe(-HALF - 1.37, y, HALF + 1.37, y);
  for (const y of [NET - BOX, NET + BOX]) stripe(-HALF, y, HALF, y);
  stripe(0, NET - BOX, 0, NET + BOX);
  stripe(0, 0, 0, 0.3);
  stripe(0, LEN, 0, LEN - 0.3);
  // The four lamps: a rack of bulbs on a mast, and the light they throw.
  for (const [x, y] of [[150, 86], [W - 150, 86], [520, 52], [W - 520, 52]]) {
    g.fillStyle = '#070919';
    g.fillRect(x - 5, y, 10, 290);
    rr(g, x - 66, y - 26, 132, 52, 10);
    g.fillStyle = '#0d1030';
    g.fill();
    g.save();
    g.globalCompositeOperation = 'lighter';
    glow(g, x, y, 300, '#bcd2ff', 0.5);
    for (let i = 0; i < 8; i++) {
      const bx = x - 45 + (i % 4) * 30, by = y - 11 + Math.floor(i / 4) * 22;
      glow(g, bx, by, 26, '#ffffff', 0.9);
    }
    g.restore();
    for (let i = 0; i < 8; i++) disc(g, x - 45 + (i % 4) * 30, y - 11 + Math.floor(i / 4) * 22, 7, '#ffffff');
  }
  // Dark at the edges, so the court holds the eye.
  const edge = g.createRadialGradient(W / 2, 600, 500, W / 2, 600, 1250);
  edge.addColorStop(0, 'rgba(0,0,0,0)');
  edge.addColorStop(1, 'rgba(2,4,14,.6)');
  g.fillStyle = edge;
  g.fillRect(0, 0, W, H);
  return c;
}

// One player, drawn from behind (you) or from the front (the CPU): shoes,
// legs, shorts, shirt, head, and the arm with the racket.
function figure(g, p, o) {
  const [sx, sy, s] = project(p.x, p.y);
  const stride = o.run ? Math.sin(o.t * 16) : 0, bob = o.run ? Math.abs(stride) * 0.04 * s : 0;
  const hip = sy - 0.84 * s - bob, sh = sy - 1.38 * s - bob, head = sy - 1.6 * s - bob;
  const flip = o.far ? -1 : 1, up = o.far ? -1 : 1;
  g.lineCap = 'round';
  g.lineJoin = 'round';
  // Legs and shoes.
  for (const side of [-1, 1]) {
    const lift = side * stride > 0 ? Math.abs(stride) * 0.16 * s : 0;
    const fx = sx + side * 0.17 * s + side * stride * 0.1 * s, fy = sy - lift;
    g.strokeStyle = o.skin;
    g.lineWidth = 0.13 * s;
    g.beginPath();
    g.moveTo(sx + side * 0.1 * s, hip);
    g.lineTo(sx + side * 0.16 * s + side * stride * 0.05 * s, (hip + fy) / 2 + 0.02 * s);
    g.lineTo(fx, fy - 0.07 * s);
    g.stroke();
    rr(g, fx - 0.11 * s, fy - 0.1 * s, 0.22 * s, 0.11 * s, 0.05 * s);
    g.fillStyle = '#f4f6ff';
    g.fill();
  }
  // Shorts, then the shirt.
  rr(g, sx - 0.22 * s, hip - 0.12 * s, 0.44 * s, 0.34 * s, 0.09 * s);
  g.fillStyle = o.dark;
  g.fill();
  g.fillStyle = o.color;
  g.beginPath();
  g.moveTo(sx - 0.27 * s, sh + 0.06 * s);
  g.quadraticCurveTo(sx, sh - 0.08 * s, sx + 0.27 * s, sh + 0.06 * s);
  g.lineTo(sx + 0.21 * s, hip - 0.06 * s);
  g.lineTo(sx - 0.21 * s, hip - 0.06 * s);
  g.closePath();
  g.fill();
  g.fillStyle = 'rgba(255,255,255,.22)';
  g.fillRect(sx - 0.2 * s, sh + 0.2 * s, 0.4 * s, 0.05 * s);
  // The free arm, out for balance.
  g.strokeStyle = o.skin;
  g.lineWidth = 0.1 * s;
  g.beginPath();
  g.moveTo(sx - flip * 0.25 * s, sh + 0.1 * s);
  g.lineTo(sx - flip * 0.42 * s, sh + 0.42 * s - stride * 0.06 * s);
  g.stroke();
  // Head and hair. You are seen from behind, so it is mostly hair.
  disc(g, sx, head, 0.15 * s, o.skin);
  g.fillStyle = o.hair;
  g.beginPath();
  if (o.far) g.arc(sx, head - 0.02 * s, 0.155 * s, Math.PI * 1.05, Math.PI * 1.95);
  else g.arc(sx, head, 0.155 * s, Math.PI * 0.8, Math.PI * 2.2);
  g.fill();
  g.fillStyle = o.accent;
  g.fillRect(sx - 0.155 * s, head - 0.06 * s, 0.31 * s, 0.05 * s);
  // The racket arm. It waits up and to the side, goes back, and comes through.
  const k = o.swing >= 0 ? clamp(o.swing / 0.28, 0, 1) : -1;
  const sweep = q => lerp(0.9, -2.5, ease.out(q));
  const a = k < 0 ? -0.75 : sweep(k), from = [sx + flip * 0.25 * s, sh + 0.1 * s];
  const reach = (angle, len) => [from[0] + flip * Math.cos(angle) * len * s, from[1] + up * Math.sin(angle) * len * s];
  const hand = reach(a, 0.5), tip = reach(a, 1.16);
  if (k >= 0 && k < 1) {
    // The path the racket has just cut through the air.
    g.strokeStyle = `rgba(255,255,255,${0.42 * (1 - k)})`;
    g.lineWidth = 0.34 * s;
    g.beginPath();
    for (let i = 0; i <= 8; i++) {
      const [x, y] = reach(sweep(Math.max(0, k - 0.5 + (i / 8) * 0.5)), 0.98);
      i ? g.lineTo(x, y) : g.moveTo(x, y);
    }
    g.stroke();
  }
  g.strokeStyle = o.skin;
  g.lineWidth = 0.1 * s;
  g.beginPath();
  g.moveTo(from[0], from[1]);
  g.lineTo(hand[0], hand[1]);
  g.stroke();
  g.strokeStyle = '#e9eefc';
  g.lineWidth = 0.05 * s;
  g.beginPath();
  g.moveTo(hand[0], hand[1]);
  g.lineTo(lerp(hand[0], tip[0], 0.45), lerp(hand[1], tip[1], 0.45));
  g.stroke();
  g.save();
  g.translate(lerp(hand[0], tip[0], 0.72), lerp(hand[1], tip[1], 0.72));
  g.rotate(Math.atan2(tip[1] - hand[1], tip[0] - hand[0]));
  g.beginPath();
  g.ellipse(0, 0, 0.26 * s, 0.19 * s, 0, 0, TAU);
  g.fillStyle = 'rgba(255,255,255,.2)';
  g.fill();
  g.lineWidth = 0.05 * s;
  g.strokeStyle = o.accent;
  g.stroke();
  g.restore();
}

function net(g) {
  const [lx, ly, ls] = project(-HALF - 1.6, NET), [rx] = project(HALF + 1.6, NET), top = ly - NET_H * ls * 0.92;
  g.fillStyle = 'rgba(8,14,34,.38)';
  g.fillRect(lx, top, rx - lx, ly - top);
  g.strokeStyle = 'rgba(255,255,255,.13)';
  g.lineWidth = 1.5;
  g.beginPath();
  for (let x = lx; x <= rx; x += 16) { g.moveTo(x, top); g.lineTo(x, ly); }
  for (let y = top; y <= ly; y += 13) { g.moveTo(lx, y); g.lineTo(rx, y); }
  g.stroke();
  g.fillStyle = '#f4f7ff';
  g.fillRect(lx, top - 5, rx - lx, 9);
  g.fillRect(W / 2 - 4, top, 8, ly - top);
  g.fillStyle = '#c9d2e8';
  g.fillRect(lx - 7, top - 12, 10, ly - top + 14);
  g.fillRect(rx - 3, top - 12, 10, ly - top + 14);
}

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
  backdrop ??= paintBackdrop(g.canvas.ownerDocument);
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { trail: [], flash: 0, lit: [] }));
  const b = s.ball, t = view.t;
  g.drawImage(backdrop, 0, 0);

  for (const e of view.events) {
    if (e.type === 'bounce') {
      if (e.y < -3 || e.y > LEN + 3) continue;
      const [x, y, k] = project(e.x, e.y);
      view.fx.add({ x, y, shape: 'ring', size: k * 0.6, life: 0.4, color: 'rgba(255,255,255,.9)', shrink: false });
      view.fx.burst(x, y, 6, { speed: 160, life: 0.35, size: 7, colors: ['rgba(255,255,255,.7)'], angle: -Math.PI / 2, spread: 2.4, grav: 500 });
    } else if (e.type === 'hit') {
      const [x, y] = project(e.x, e.y, e.z);
      view.fx.burst(x, y, 6 + e.level * 9, { speed: 300 + e.level * 220, life: 0.4, size: 7 + e.level * 2, colors: e.level === 2 ? ['#fff', '#d8ff3e', '#ffd166'] : ['#fff', '#d8ff3e'], shape: e.level === 2 ? 'streak' : 'dot', drag: 3 });
      if (e.level === 2) view.fx.add({ x, y, shape: 'ring', size: 110, life: 0.35, color: '#d8ff3e', shrink: false });
      view.shake(e.level === 2 ? 14 : e.level === 1 ? 4 : 0);
    } else if (e.type === 'wall') {
      const [x, y] = project(e.x, e.y, e.z);
      view.fx.burst(x, y, 5, { speed: 140, life: 0.3, size: 5, colors: ['rgba(255,255,255,.7)'] });
    } else if (e.type === 'net') {
      const [x, y] = project(e.x, NET, e.z);
      view.fx.burst(x, y, 10, { speed: 220, life: 0.4, size: 6, colors: ['#fff'], grav: 600 });
      view.shake(8);
    } else if (e.type === 'point') {
      m.flash = 1;
      if (e.who === 0) for (let i = 0; i < (e.game ? 90 : 26); i++) view.fx.add({ x: Math.random() * W, y: -20 - Math.random() * 200, vx: (Math.random() - 0.5) * 120, vy: 260 + Math.random() * 260, life: 2.6, size: 14, color: CONFETTI[i % CONFETTI.length], shape: 'chip', spin: (Math.random() - 0.5) * 12, grav: 120, fade: false, shrink: false });
    }
  }

  // Camera flashes in the stands, more of them after a point.
  m.flash = Math.max(0, m.flash - view.dt * 0.5);
  if (Math.random() < 0.06 + m.flash * 0.9) m.lit.push({ x: W / 2 + (Math.random() * 2 - 1) * 1100, y: 100 + Math.random() * 220, at: t });
  m.lit = m.lit.filter(f => t - f.at < 0.3);
  g.save();
  g.globalCompositeOperation = 'lighter';
  for (const f of m.lit) glow(g, f.x, f.y, 34, '#ffffff', 1 - (t - f.at) / 0.3);
  g.restore();

  // The ring: it closes on the spot where the ball will be, at the moment to tap.
  const mine = (s.phase === 'rally' && b.by === 1 && b.live && !b.dead) || (s.phase === 'serve' && s.server === 0 && b.tossed);
  if (mine) {
    const left = b.due - s.t, [cx, cy, cs] = project(b.cx, Math.max(0, b.cy));
    if (left > -WEAK) {
      // White for an ordinary ball, amber for a fast one, red for one that
      // takes a perfect tap. It turns green for the moment to tap.
      const k = clamp(left / 0.9, 0, 1), now = Math.abs(left) <= LIMIT[Math.max(1, b.press || 0)];
      const tone = now ? '#d8ff3e' : ['#ffffff', '#ffb347', '#ff5d73'][b.press || 0];
      g.beginPath();
      g.ellipse(cx, cy, cs * 0.55, cs * 0.17, 0, 0, TAU);
      g.fillStyle = now ? 'rgba(216,255,62,.3)' : 'rgba(255,255,255,.08)';
      g.fill();
      g.lineWidth = 9;
      g.strokeStyle = tone;
      g.stroke();
      g.globalAlpha = 1 - k * 0.5;
      g.lineWidth = 7;
      g.beginPath();
      g.ellipse(cx, cy, cs * (0.55 + k * 1.9), cs * (0.17 + k * 0.59), 0, 0, TAU);
      g.stroke();
      g.globalAlpha = 1;
    }
  }

  // Shadows first, then everything from the far end to the near end.
  const [bx, by, bs] = project(b.x, b.y, b.z), [gx, gy] = project(b.x, b.y, 0);
  for (const p of [s.cpu, s.me]) { const [x, y, k] = project(p.x, p.y); shadow(g, x, y, k * 0.42, k * 0.12, 0.34); }
  const showBall = b.live || s.phase === 'point';
  if (showBall) shadow(g, gx, gy, bs * 0.13 * (1 + b.z * 0.08), bs * 0.045, clamp(0.5 - b.z * 0.06, 0.12, 0.5));

  m.trail.push([bx, by, bs, showBall && b.live]);
  if (m.trail.length > 12) m.trail.shift();
  const ball = () => {
    if (!showBall) return;
    g.lineCap = 'round';
    for (let i = 1; i < m.trail.length; i++) {
      const [x0, y0, , on0] = m.trail[i - 1], [x1, y1, k, on1] = m.trail[i];
      if (!on0 || !on1 || Math.hypot(x1 - x0, y1 - y0) > 400) continue;
      g.strokeStyle = `rgba(216,255,62,${(i / m.trail.length) * 0.5})`;
      g.lineWidth = k * 0.14 * (i / m.trail.length);
      g.beginPath();
      g.moveTo(x0, y0);
      g.lineTo(x1, y1);
      g.stroke();
    }
    g.save();
    g.globalCompositeOperation = 'lighter';
    glow(g, bx, by, bs * 0.34, '#d8ff3e', 0.6);
    g.restore();
    disc(g, bx, by, bs * 0.075 + 2, '#e6ff5a');
    disc(g, bx - bs * 0.02, by - bs * 0.02, bs * 0.03, '#f7ffc4');
  };
  const you = { t, far: false, run: s.me.run > 0.01, swing: s.me.swing, color: '#ff7a4d', dark: '#22264a', accent: '#ffd166', skin: '#f2c7a5', hair: '#3a2a22' };
  const cpu = { t, far: true, run: s.cpu.run > 0.01, swing: s.cpu.swing, color: '#35c9f5', dark: '#16224a', accent: '#b8f3ff', skin: '#e8b895', hair: '#1c1a2e' };
  if (b.y > s.cpu.y) ball();
  figure(g, s.cpu, cpu);
  if (b.y > NET && b.y <= s.cpu.y) ball();
  net(g);
  if (b.y <= NET && b.y > s.me.y) ball();
  figure(g, s.me, you);
  if (b.y <= s.me.y) ball();
  view.fx.draw(g);

  // How good the tap was, beside your player.
  if (s.grade && s.t - s.grade.at < 0.8) {
    const k = (s.t - s.grade.at) / 0.8, [x, y, ks] = project(s.me.x, s.me.y);
    g.save();
    g.globalAlpha = 1 - ease.in(k);
    const pop = 1 + (1 - ease.out(clamp(k * 5, 0, 1))) * 0.6;
    g.translate(x, y - ks * 2.25 - k * 46);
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
