// What the games' worlds share on top of world.js: a person who can be put
// in any pose, the same person as a loose body that falls and tumbles, and
// sparks, dust and broken pieces that fly, bounce and come to rest.
//
// All of it belongs to the picture, never to the rules: a game's rules say
// "he was knocked out", and this file decides how the body lands.
import { Scene, add, sub, mulS, dot, cross, len, norm } from './world.js';

const TAU = Math.PI * 2;
const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

// The world a game draws into. The runner hands one in (`view.w3`). A check
// with no screen gets a spare one, so the picture code still runs in full.
let spare = null;
export function three(view) {
  return view?.w3 || (spare ??= { sc: new Scene(), fx: new Sparks3(200) });
}

// Moves a list of numbers toward a goal, fast at first and then gently: a
// camera that follows, a body that leans. `rate` is how eager it is.
export function glide(now, goal, dt, rate = 6) {
  const k = 1 - Math.exp(-dt * rate);
  for (let i = 0; i < now.length; i++) now[i] += (goal[i] - now[i]) * k;
  return now;
}
// A number on a spring: it overshoots and settles, the way weight does.
// `o` is { x, v }.
export function spring(o, goal, dt, stiff = 120, damp = 14) {
  const n = Math.max(1, Math.ceil(dt / 0.008)), h = dt / n;
  for (let i = 0; i < n; i++) { o.v += ((goal - o.x) * stiff - o.v * damp) * h; o.x += o.v * h; }
  return o.x;
}

// ------------------------------------------------------------- a person
// Sizes of a person 1.8 metres tall, in metres.
const B = { hipY: 0.92, spine: 0.5, shW: 0.19, shY: 0.45, hipW: 0.095, thigh: 0.44, shin: 0.43, upper: 0.27, fore: 0.25, neck: 0.17 };
export const BONES = ['hip', 'neck', 'head', 'shL', 'shR', 'elL', 'elR', 'haL', 'haR', 'hpL', 'hpR', 'knL', 'knR', 'ftL', 'ftR'];

// A limb of two bones from `a` that reaches for `t`. `pole` is the way the
// knee or elbow points. Gives back [the joint, the end].
function reach(a, t, l1, l2, pole) {
  let d = sub(t, a), L = len(d);
  const most = (l1 + l2) * 0.999, least = Math.abs(l1 - l2) + 0.01;
  if (L < 1e-6) { d = [0, -least, 0]; L = least; }
  if (L > most) { d = mulS(d, most / L); L = most; } else if (L < least) { d = mulS(d, least / L); L = least; }
  const dir = mulS(d, 1 / L), c = (l1 * l1 + L * L - l2 * l2) / (2 * l1 * L), s = Math.sqrt(Math.max(0, 1 - c * c));
  let side = sub(pole, mulS(dir, dot(pole, dir)));
  side = len(side) < 1e-5 ? [0, 0, 1] : norm(side);
  return [add(a, add(mulS(dir, l1 * c), mulS(side, l1 * s))), add(a, d)];
}

// Works out where every joint of a person is, at the pen's place, and
// draws the person. The person stands on the pen's ground, faces +z, and
// +x is their left. Every part of a pose may be left out:
//   hip    [x, y, z]  where the hips are (standing: [0, 0.92, 0])
//   lean   bend forward, in radians      tilt   lean to their right
//   twist  shoulders turned to their left
//   head   [nod down, turn left]
//   footL, footR, handL, handR   [x, y, z] where each one is
//   kneeL, kneeR, elbowL, elbowR [x, y, z] the way that joint points
// A hand or foot too far to reach goes as far as the limb can.
// `look` is the colours (see `skin`) and `size` (1 is 1.8 metres).
export function human(sc, p = {}, look = {}) {
  const j = pose(sc, p, look.size || 1);
  skin(sc, j, look);
  return j;
}
export function pose(sc, p = {}, k = 1) {
  const hip = p.hip || [0, B.hipY, 0];
  const cl = Math.cos(p.lean || 0), sl = Math.sin(p.lean || 0), ct = Math.cos(p.tilt || 0), st = Math.sin(p.tilt || 0), cw = Math.cos(p.twist || 0), sw = Math.sin(p.twist || 0);
  // Lean, then tilt, then twist.
  const turn = ([x, y, z]) => {
    const y1 = y * cl - z * sl, z1 = y * sl + z * cl, x2 = x * ct - y1 * st, y2 = x * st + y1 * ct;
    return [x2 * cw + z1 * sw, y2, -x2 * sw + z1 * cw];
  };
  const from = v => add(hip, turn(v));
  const neck = from([0, B.spine, 0]);
  const [nod, yaw] = p.head || [0, 0], cn = Math.cos(nod), sn = Math.sin(nod), cy = Math.cos(yaw), sy = Math.sin(yaw);
  const hturn = ([x, y, z]) => { const y1 = y * cn - z * sn, z1 = y * sn + z * cn; return turn([x * cy + z1 * sy, y1, -x * sy + z1 * cy]); };
  const local = { hip, neck, head: add(neck, hturn([0, B.neck, 0])) };
  for (const [s, n] of [[1, 'L'], [-1, 'R']]) {
    const sh = (local['sh' + n] = from([s * B.shW, B.shY, 0]));
    const hand = p['hand' + n] || add(sh, turn([s * 0.07, -0.49, 0.07]));
    [local['el' + n], local['ha' + n]] = reach(sh, hand, B.upper, B.fore, p['elbow' + n] || turn([s * 0.35, -0.25, -1]));
    const hp = (local['hp' + n] = add(hip, turn([s * B.hipW, -0.03, 0])));
    const foot = p['foot' + n] || [s * 0.11, 0.07, 0];
    [local['kn' + n], local['ft' + n]] = reach(hp, foot, B.thigh, B.shin, p['knee' + n] || [s * 0.12, 0.1, 1]);
  }
  const j = { k };
  for (const n of BONES) j[n] = sc.at(local[n][0] * k, local[n][1] * k, local[n][2] * k);
  // The way the face points, for the eyes and the hair.
  const o = sc.at(0, 0, 0), f = sc.at(...hturn([0, 0, 1]));
  j.face = norm(sub(f, o));
  return j;
}
// Draws a person from where the joints are. Colours: skin, shirt, sleeve,
// pants, legs (below the knee: say the skin colour for shorts), shoes, hair,
// and `hat`: 'cap' or 'band' in `hatColor`.
export function skin(sc, j, look = {}) {
  const k = j.k || 1, c = { skin: '#e8b895', shirt: '#e85d4a', pants: '#2a2f4a', shoes: '#f4f4f6', hair: '#2b1d16', ...look };
  const up = norm(sub(j.neck, j.hip)), fwd = norm(cross(sub(j.shL, j.shR), up)), right = norm(cross(up, fwd)), tall = len(sub(j.neck, j.hip));
  const mat = { gloss: 0.12 };
  sc.push().home();
  for (const n of ['L', 'R']) {
    const hp = j['hp' + n], kn = j['kn' + n], ft = j['ft' + n], sh = j['sh' + n], el = j['el' + n], ha = j['ha' + n];
    sc.cap(hp[0], hp[1], hp[2], kn[0], kn[1], kn[2], 0.082 * k, c.pants, mat);
    sc.cap(kn[0], kn[1], kn[2], ft[0], ft[1], ft[2], 0.06 * k, c.legs || c.pants, mat);
    const down = norm(sub(ft, kn)), toe = norm(cross(down, right));
    sc.push().frame(ft, right, mulS(down, -1), toe).block(0, -0.025 * k, 0.065 * k, 0.105 * k, 0.09 * k, 0.26 * k, c.shoes, mat).pop();
    sc.cap(sh[0], sh[1], sh[2], el[0], el[1], el[2], 0.056 * k, c.sleeve || c.shirt, mat);
    sc.cap(el[0], el[1], el[2], ha[0], ha[1], ha[2], 0.045 * k, c.skin, mat);
    sc.ball(ha[0], ha[1], ha[2], 0.056 * k, c.skin, mat);
  }
  sc.push().frame(j.hip, right, up, fwd);
  sc.ball(0, 0.01 * k, 0, 0.17 * k, c.pants, mat, 0.13 * k, 0.125 * k);
  sc.ball(0, tall * 0.64, 0, 0.205 * k, c.shirt, mat, tall * 0.42, 0.13 * k);
  sc.ball(0, tall * 0.27, 0, 0.17 * k, c.shirt, mat, tall * 0.32, 0.118 * k);
  sc.pop();
  sc.rod(j.neck[0], j.neck[1], j.neck[2], j.head[0], j.head[1], j.head[2], 0.05 * k, c.skin, mat);
  // The head: its own up, and the way the face points.
  const hy = norm(sub(j.head, j.neck)), face = j.face || fwd, hx = norm(cross(hy, face)), hz = norm(cross(hx, hy));
  sc.push().frame(j.head, hx, hy, hz);
  sc.ball(0, 0.02 * k, 0, 0.122 * k, c.skin, mat, 0.135 * k, 0.125 * k);
  sc.ball(0, 0.05 * k, -0.028 * k, 0.128 * k, c.hair, mat, 0.125 * k, 0.125 * k);
  for (const s of [-1, 1]) sc.ball(s * 0.046 * k, 0.03 * k, 0.112 * k, 0.017 * k, '#16110f', mat);
  if (c.hat === 'cap') {
    sc.ball(0, 0.075 * k, -0.005 * k, 0.135 * k, c.hatColor || '#ffffff', mat, 0.1 * k, 0.135 * k);
    sc.block(0, 0.075 * k, 0.15 * k, 0.17 * k, 0.025 * k, 0.16 * k, c.hatColor || '#ffffff', mat);
  } else if (c.hat === 'band') {
    sc.rod(0, 0.055 * k, 0, 0, 0.095 * k, 0, 0.131 * k, c.hatColor || '#ffffff', mat);
  }
  sc.pop();
  sc.pop();
}

// ------------------------------------------------------------- a loose body
// The same person with nothing holding them up. Each joint is a weight, the
// bones are sticks between the weights, and gravity does the rest.
const TORSO = ['hip', 'neck', 'shL', 'shR', 'hpL', 'hpR'];
const LIMBS = [['neck', 'head'], ['head', 'shL'], ['head', 'shR'], ['shL', 'elL'], ['elL', 'haL'], ['shR', 'elR'], ['elR', 'haR'], ['hpL', 'knL'], ['knL', 'ftL'], ['hpR', 'knR'], ['knR', 'ftR']];
// Pairs that may not fold through each other: [a, b, the least gap as a share of the body's size].
const APART = [['haL', 'hip', 0.2], ['haR', 'hip', 0.2], ['ftL', 'hip', 0.45], ['ftR', 'hip', 0.45], ['knL', 'knR', 0.14], ['ftL', 'ftR', 0.14], ['head', 'hip', 0.5], ['elL', 'elR', 0.25]];
export class Ragdoll {
  // `j` is the joints from `human`. `vel` is the speed it had, in metres a
  // second. `spin` turns it head over heels (about z), and `kick` shakes
  // each joint a little so that no two falls are the same.
  constructor(j, vel = [0, 0, 0], { spin = 0, kick = 1.5 } = {}) {
    this.k = j.k || 1;
    this.h = 1 / 120;
    this.acc = 0;
    this.still = 0;
    const mid = j.hip;
    this.p = {};
    for (const n of BONES) {
      const [x, y, z] = j[n], rx = x - mid[0], ry = y - mid[1];
      const v = [vel[0] - ry * spin + (Math.random() - 0.5) * kick, vel[1] + rx * spin + (Math.random() - 0.5) * kick, vel[2] + (Math.random() - 0.5) * kick];
      this.p[n] = { x, y, z, px: x - v[0] * this.h, py: y - v[1] * this.h, pz: z - v[2] * this.h, r: (n === 'head' ? 0.13 : n === 'hip' || n === 'neck' ? 0.12 : 0.06) * this.k };
    }
    const gap = (a, b) => Math.hypot(this.p[a].x - this.p[b].x, this.p[a].y - this.p[b].y, this.p[a].z - this.p[b].z);
    this.sticks = [];
    for (let a = 0; a < TORSO.length; a++) for (let b = a + 1; b < TORSO.length; b++) this.sticks.push([this.p[TORSO[a]], this.p[TORSO[b]], gap(TORSO[a], TORSO[b])]);
    for (const [a, b] of LIMBS) this.sticks.push([this.p[a], this.p[b], gap(a, b)]);
    this.apart = APART.map(([a, b, share]) => [this.p[a], this.p[b], share * this.k]);
  }
  // A shove: every joint gets this much more speed.
  shove(vx, vy, vz) {
    for (const p of Object.values(this.p)) { p.px -= vx * this.h; p.py -= vy * this.h; p.pz -= vz * this.h; }
  }
  // `floor(x, z)` is how high the ground is there. No ground: -Infinity.
  step(dt, floor = () => 0, { gravity = 22, grip = 0.82, bounce = 0.28 } = {}) {
    this.acc += Math.min(dt, 0.1);
    const h = this.h;
    let moved = 0;
    while (this.acc >= h) {
      this.acc -= h;
      for (const p of Object.values(this.p)) {
        const vx = (p.x - p.px) * 0.998, vy = (p.y - p.py) * 0.998, vz = (p.z - p.pz) * 0.998;
        p.px = p.x; p.py = p.y; p.pz = p.z;
        p.x += vx; p.y += vy - gravity * h * h; p.z += vz;
      }
      for (let pass = 0; pass < 4; pass++) {
        for (const [a, b, L] of this.sticks) {
          const dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z, d = Math.hypot(dx, dy, dz) || 1e-6, f = ((d - L) / d) * 0.5;
          a.x += dx * f; a.y += dy * f; a.z += dz * f; b.x -= dx * f; b.y -= dy * f; b.z -= dz * f;
        }
        for (const [a, b, L] of this.apart) {
          const dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z, d = Math.hypot(dx, dy, dz) || 1e-6;
          if (d >= L) continue;
          const f = ((d - L) / d) * 0.5;
          a.x += dx * f; a.y += dy * f; a.z += dz * f; b.x -= dx * f; b.y -= dy * f; b.z -= dz * f;
        }
      }
      for (const p of Object.values(this.p)) {
        const y = floor(p.x, p.z) + p.r;
        if (p.y < y) {
          const vy = p.y - p.py;
          p.y = y;
          p.py = y + vy * bounce;
          p.px = p.x - (p.x - p.px) * grip;
          p.pz = p.z - (p.z - p.pz) * grip;
        }
        moved = Math.max(moved, Math.abs(p.x - p.px) + Math.abs(p.y - p.py) + Math.abs(p.z - p.pz));
      }
    }
    this.still = moved < 0.004 ? this.still + dt : 0;
  }
  // The joints, in the form `skin` draws.
  joints() {
    const j = { k: this.k };
    for (const n of BONES) j[n] = [this.p[n].x, this.p[n].y, this.p[n].z];
    return j;
  }
  get mid() { return [this.p.hip.x, this.p.hip.y, this.p.hip.z]; }
}

// ------------------------------------------------------------- sparks
// Things that fly for a moment: 'glow' (a point of light), 'puff' (dust),
// 'streak' (a line of light along its path), 'chunk' (a solid piece that
// tumbles, lands and lies there) and 'chip' (a flat piece: confetti).
export class Sparks3 {
  constructor(most = 700) {
    this.most = most;
    this.list = [];
  }
  add(p) {
    if (this.list.length >= this.most) this.list.shift();
    this.list.push({ x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, life: 0.6, size: 0.1, color: '#ffffff', kind: 'glow', grav: 0, drag: 0, floor: null, bounce: 0.4, spin: 0, turn: Math.random() * TAU, lean: Math.random() * TAU, fade: true, shrink: true, glow: 0, alpha: 1, ...p, age: 0 });
  }
  // `n` pieces thrown out from a point. `up` adds speed upward, `flat`
  // (0 to 1) presses the burst toward the ground.
  burst(x, y, z, n, o = {}) {
    const { speed = 4, up = 0, flat = 0, colors = ['#ffffff'], jitter = 0.6, dir = null, spread = 1, ...rest } = o;
    for (let i = 0; i < n; i++) {
      const a = Math.random() * TAU, e = Math.acos(1 - 2 * Math.random()), v = speed * (1 - jitter + Math.random() * jitter);
      let d = [Math.sin(e) * Math.cos(a), Math.cos(e) * (1 - flat), Math.sin(e) * Math.sin(a)];
      if (dir) d = norm(add(mulS(norm(dir), 1), mulS(d, spread)));
      this.add({ x, y, z, vx: d[0] * v, vy: d[1] * v + up, vz: d[2] * v, color: colors[i % colors.length], ...rest,
        life: (rest.life || 0.6) * (0.6 + Math.random() * 0.6), size: (rest.size || 0.1) * (0.6 + Math.random() * 0.8), spin: (rest.spin ?? 0) * (Math.random() * 2 - 1) });
    }
  }
  step(dt) {
    const keep = [];
    for (const p of this.list) {
      p.age += dt;
      if (p.age >= p.life) continue;
      if (!p.rest) {
        p.vy -= p.grav * dt;
        const d = Math.max(0, 1 - p.drag * dt);
        p.vx *= d; p.vy *= d; p.vz *= d;
        p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
        p.turn += p.spin * dt;
        const low = p.floor === null ? -Infinity : p.floor + (p.kind === 'chunk' ? p.size * 0.5 : 0);
        if (p.y < low) {
          p.y = low;
          if (Math.abs(p.vy) < 1.2) { p.rest = true; p.vy = 0; } else { p.vy = -p.vy * p.bounce; p.vx *= 0.7; p.vz *= 0.7; p.spin *= 0.6; }
        }
      }
      keep.push(p);
    }
    this.list = keep;
  }
  draw(sc) {
    for (const p of this.list) {
      const k = 1 - p.age / p.life, size = p.shrink ? p.size * (0.3 + 0.7 * k) : p.size, a = p.alpha * (p.fade ? Math.min(1, k * 1.8) : 1);
      if (p.kind === 'glow') sc.glow(p.x, p.y, p.z, size, p.color, a);
      else if (p.kind === 'puff') sc.puff(p.x, p.y, p.z, p.size * (1.6 - 0.6 * k), p.color, a * 0.6);
      else if (p.kind === 'streak') sc.streak(p.x, p.y, p.z, p.x - p.vx * 0.045, p.y - p.vy * 0.045, p.z - p.vz * 0.045, size * 0.5, p.color, a);
      else {
        // A solid piece. It shrinks away at the very end so it does not blink out.
        const s = p.size * Math.min(1, k * 6);
        sc.push().home().move(p.x, p.y, p.z).turnY(p.lean).turnX(p.turn).turnZ(p.turn * 0.7);
        if (p.kind === 'chip') sc.box(0, 0, 0, s, s * 0.08, s * 0.6, p.color, p.glow);
        else sc.box(0, 0, 0, s, s * (p.tall || 0.7), s * (p.deep || 0.85), p.color, p.glow);
        sc.pop();
      }
    }
  }
}
export const CONFETTI3 = ['#ff5d73', '#ffd166', '#06d6a0', '#4cc9f0', '#b388ff', '#ffffff'];
// Paper in the air over a spot, for a win.
export function confetti(fx, x, y, z, n = 60, wide = 6) {
  for (let i = 0; i < n; i++) fx.add({ kind: 'chip', x: x + (Math.random() - 0.5) * wide, y: y + Math.random() * 3, z: z + (Math.random() - 0.5) * wide, vx: (Math.random() - 0.5) * 1.5, vy: -1 - Math.random(), vz: (Math.random() - 0.5) * 1.5, grav: 1.2, drag: 0.8, life: 4, size: 0.14, color: CONFETTI3[i % CONFETTI3.length], spin: 9 * (Math.random() - 0.5), floor: 0, fade: false, shrink: false });
}
export { clamp as clamp3 };
