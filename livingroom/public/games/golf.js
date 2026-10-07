// Golf, played with taps.
//
// One hole fills the screen, seen from above. Players take turns, one shot
// each, with one remote. A shot has three parts:
//   left, right   turn the aim
//   up, down      change the club
//   OK            start the power meter, then OK again to stop it and hit
// The ball flies in an arc and the wind pushes it while it is in the air.
// Then it bounces and rolls. Long grass slows it, sand stops it and makes
// the next shot short, water costs a stroke, and a tree stops a low ball.
//
// Distances are board units: one unit is one pixel when a hole is drawn at
// zoom 1, and five units are two yards. z is height.
import { W, H, DT, TAU, clamp, lerp, ease, rnd, range, emit, glow, shadow, disc, line, rr, label, big, legend, CONFETTI } from './kit.js';

export const YARD = 0.4;
const G = 100, TREE = 50, WIND = 2, RAD = Math.PI / 180;
// The cup: how near the ball must pass, and the fastest ball that still drops.
export const CUP = 3.4, DROP = 24;
// How fast the meter moves, as a share of full power each second. A press
// takes a moment to cross the room, so 60 ms must be a small change.
export const RATE = 0.8, PUTT_RATE = 0.62;
// A putt is aimed to stop this far past the cup, so it arrives with pace.
const PAST = 0.8;
// carry: how far the ball flies at full power. air: how long that takes.
// keep: how much speed is left after the first bounce.
export const CLUBS = [
  { name: 'Driver', carry: 520, air: 2.5, keep: 0.62 },
  { name: 'Iron', carry: 370, air: 2.35, keep: 0.5 },
  { name: 'Wedge', carry: 195, air: 2.15, keep: 0.36 },
  { name: 'Putter' },
];
// What each kind of ground does to a ball: how high it bounces, how much
// speed it keeps, and how hard it slows a rolling ball.
const LAND = {
  tee: { bounce: 0.32, keep: 1, grip: 150 },
  fairway: { bounce: 0.32, keep: 1, grip: 150 },
  green: { bounce: 0.26, keep: 0.85, grip: 60 },
  rough: { bounce: 0.16, keep: 0.6, grip: 420 },
  sand: { bounce: 0, keep: 0.12, grip: 1400 },
};
// The most power a shot can have from each kind of ground. Past 1 is an
// overswing: more distance, but the shot sprays.
export const TOP = { tee: 1.2, fairway: 1.2, green: 1.2, rough: 0.9, sand: 0.6 };
const SPRAY = 0.24;
// No two swings are the same: how far a shot can stray, by club, as an
// angle. Long grass and sand make it worse.
const STRAY = [0.06, 0.05, 0.04, 0], ROUGHER = { rough: 1.6, sand: 2.2 };
const LIE = { tee: 'Tee', fairway: 'Fairway', green: 'Green', rough: 'Rough', sand: 'Sand' };
const CALM = { x: 0, y: 0 };

const far = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
const turn = a => Math.atan2(Math.sin(a), Math.cos(a));

// ------------------------------------------------------------- the holes
// Each hole is drawn by hand. A piece of ground is a smooth line of points
// [x, y, half its width]. Later pieces lie on top of earlier ones.
// path: where to play on the way to the green. slope: which way the green
// leans. trees: the ones placed by hand. wild: how many more grow in the
// long grass.
const COURSE = [
  // 1. A wide, short hole to start.
  { par: 3, zoom: 1.6, tee: [215, 360], pin: [760, 322], path: [], slope: [2.5, 1.5], wild: 16,
    land: [
      ['fairway', [[290, 360, 46], [460, 350, 62], [610, 336, 54], [700, 326, 44]]],
      ['water', [[420, 172, 42], [492, 160, 34]]],
      ['green', [[756, 322, 60], [792, 312, 50]]],
      ['sand', [[684, 404, 24], [722, 412, 21]], [[806, 238, 19], [836, 250, 17]]],
    ],
    trees: [[575, 232, 26], [640, 214, 22], [905, 420, 26], [300, 240, 24], [540, 470, 24]] },
  // 2. Straight and long, with sand beside the fairway.
  { par: 4, zoom: 1.25, tee: [170, 440], pin: [1190, 392], path: [[700, 430]], slope: [-3.2, 2.4], wild: 26,
    land: [
      ['fairway', [[250, 440, 44], [450, 446, 70], [700, 430, 84], [900, 410, 66], [1060, 400, 50]]],
      ['green', [[1182, 395, 64], [1218, 380, 52]]],
      ['sand', [[636, 546, 30], [690, 554, 26]], [[760, 314, 26], [804, 320, 22]], [[1128, 484, 24], [1168, 494, 20]]],
    ],
    trees: [[470, 300, 34], [530, 284, 28], [960, 540, 32], [1020, 560, 28], [1290, 300, 30]] },
  // 3. Over the pond, or the long way round it.
  { par: 3, zoom: 1.9, tee: [225, 296], pin: [688, 280], path: [[570, 398]], slope: [3.5, 3.5], wild: 12,
    land: [
      ['fairway', [[236, 300, 46], [300, 350, 38], [410, 402, 33], [530, 402, 35], [606, 356, 36], [618, 296, 38]]],
      ['water', [[424, 206, 52], [466, 262, 66], [492, 318, 46]]],
      ['green', [[690, 282, 58], [722, 270, 46]]],
      ['sand', [[790, 304, 20], [800, 268, 18]]],
    ],
    trees: [[330, 170, 20], [600, 170, 20], [730, 400, 20]] },
  // 4. The fairway bends right, round a wood.
  { par: 4, zoom: 1.2, tee: [170, 240], pin: [1210, 600], path: [[770, 252]], slope: [-3, -5.2], wild: 22,
    land: [
      ['fairway', [[250, 240, 44], [500, 235, 66], [760, 250, 80], [900, 330, 64], [1020, 450, 56], [1120, 540, 46]]],
      ['green', [[1205, 600, 62], [1240, 620, 50]]],
      ['sand', [[930, 206, 30], [984, 224, 26]], [[1128, 652, 24], [1160, 670, 20]], [[1292, 556, 22]]],
    ],
    trees: [[560, 392, 36], [630, 430, 40], [710, 410, 34], [690, 500, 38], [780, 470, 36], [600, 520, 34], [850, 540, 36], [770, 580, 34], [920, 620, 34], [1000, 690, 30]] },
  // 5. A green on an island.
  { par: 3, zoom: 2.2, tee: [200, 268], pin: [545, 246], path: [], slope: [5.2, -3], wild: 8,
    land: [
      ['fairway', [[186, 268, 48], [214, 300, 38]]],
      ['water', [[330, 232, 86], [450, 250, 116], [600, 250, 116], [700, 240, 86]]],
      ['fairway', [[528, 248, 74], [560, 248, 70]]],
      ['green', [[546, 246, 55]]],
      ['sand', [[612, 266, 12]]],
    ],
    trees: [[150, 150, 18], [760, 110, 18]] },
  // 6. The long one: two bends and a lake inside the first.
  { par: 5, zoom: 1, tee: [170, 760], pin: [1590, 300], path: [[720, 720], [1180, 440]], slope: [3, 6.3], wild: 34,
    land: [
      ['fairway', [[260, 760, 50], [500, 750, 80], [720, 720, 90], [900, 640, 70], [1050, 520, 70], [1180, 440, 80], [1340, 370, 60], [1470, 326, 48]]],
      ['water', [[590, 540, 58], [740, 506, 78], [880, 436, 68], [962, 356, 48]]],
      ['green', [[1585, 300, 68], [1625, 285, 54]]],
      ['sand', [[1496, 404, 26], [1540, 416, 22]], [[1560, 212, 24]], [[1250, 530, 28], [1296, 520, 24]]],
    ],
    trees: [[420, 600, 40], [360, 560, 36], [1000, 800, 40], [1080, 760, 36], [1160, 640, 38], [1380, 520, 38], [1300, 250, 36], [1720, 420, 36]] },
  // 7. A creek crosses in front of the green.
  { par: 4, zoom: 1.25, tee: [170, 420], pin: [1080, 386], path: [[680, 430]], slope: [-7.6, 2], wild: 26,
    land: [
      ['fairway', [[250, 420, 44], [450, 430, 64], [680, 430, 70], [790, 426, 48]], [[956, 402, 42], [1020, 394, 40]]],
      ['water', [[826, 60, 22], [858, 250, 25], [880, 400, 29], [868, 540, 25], [900, 800, 22]]],
      ['green', [[1080, 388, 60], [1112, 376, 48]]],
      ['sand', [[1172, 326, 22], [1186, 370, 20]], [[1046, 474, 22]]],
    ],
    trees: [[520, 300, 34], [600, 560, 34], [760, 300, 30], [770, 560, 30], [1000, 250, 32], [1010, 560, 32], [1250, 470, 32]] },
  // 8. Round the lake, or across the corner of it.
  { par: 4, zoom: 1.2, tee: [180, 630], pin: [1180, 250], path: [[880, 574]], slope: [5.6, 5.6], wild: 22,
    land: [
      ['fairway', [[260, 630, 46], [480, 620, 62], [720, 600, 74], [920, 560, 74], [1040, 460, 64], [1110, 360, 50]]],
      ['water', [[430, 330, 106], [600, 380, 126], [760, 400, 98], [850, 330, 68]]],
      ['green', [[1180, 255, 60], [1150, 230, 48]]],
      ['sand', [[1080, 178, 22], [1116, 166, 20]], [[1254, 300, 24]], [[984, 648, 28], [1030, 656, 24]]],
    ],
    trees: [[330, 500, 34], [1220, 480, 36], [1280, 420, 32], [960, 250, 32], [640, 720, 34]] },
  // 9. The last green has sand on every side and the wind is up.
  { par: 4, zoom: 1.2, tee: [170, 470], pin: [1180, 410], path: [[720, 446]], slope: [-6.5, -5.6], wild: 24,
    land: [
      ['fairway', [[250, 470, 42], [440, 498, 54], [640, 468, 58], [820, 414, 54], [990, 404, 48]]],
      ['water', [[820, 586, 58], [940, 604, 68], [1040, 584, 48]]],
      ['green', [[1180, 410, 58], [1212, 396, 46]]],
      ['sand', [[1098, 340, 22], [1126, 326, 20]], [[1104, 482, 22], [1136, 496, 20]], [[1266, 358, 20], [1282, 400, 22], [1268, 442, 20]]],
    ],
    trees: [[420, 370, 34], [540, 350, 32], [560, 600, 34], [680, 330, 30], [900, 290, 32], [1000, 270, 30]] },
];

const curve = (a, b, c, d, t) => 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t);
// A smooth line through the points, as a row of small circles.
function beads(points) {
  const out = [], at = i => points[clamp(i, 0, points.length - 1)];
  for (let i = 0; i < points.length - 1; i++) {
    const a = at(i - 1), b = at(i), c = at(i + 1), d = at(i + 2);
    const n = Math.max(2, Math.ceil(Math.hypot(c[0] - b[0], c[1] - b[1]) / Math.max(3, Math.min(b[2], c[2]) * 0.2)));
    for (let k = 0; k < n; k++) {
      const t = k / n;
      out.push([curve(a[0], b[0], c[0], d[0], t), curve(a[1], b[1], c[1], d[1], t), lerp(b[2], c[2], t * t * (3 - 2 * t))]);
    }
  }
  out.push(points.at(-1).slice());
  return out;
}
function sprout(dice, x, y, r) {
  const roll = rnd(dice);
  return { x, y, r, kind: roll < 0.5 ? 0 : roll < 0.75 ? 1 : roll < 0.94 ? 2 : 3, spin: rnd(dice) * TAU };
}
// Turns a hole as written above into what the rules and the picture use.
export function build(def, index = 0) {
  const point = ([x, y]) => ({ x, y });
  const hole = { par: def.par, zoom: def.zoom, w: W / def.zoom, h: H / def.zoom, tee: point(def.tee), pin: point(def.pin), path: (def.path || []).map(point), slope: point(def.slope || [0, 0]), layers: [], trees: [] };
  hole.edge = 30 / def.zoom;
  const first = hole.path[0] || hole.pin, a = Math.atan2(first.y - hole.tee.y, first.x - hole.tee.x);
  hole.face = a;
  const pad = ['tee', [[hole.tee.x - Math.cos(a) * 9, hole.tee.y - Math.sin(a) * 9, 19], [hole.tee.x + Math.cos(a) * 12, hole.tee.y + Math.sin(a) * 12, 19]]];
  for (const [type, ...chains] of [...def.land, pad]) {
    const dots = chains.flatMap(beads), box = [Infinity, Infinity, -Infinity, -Infinity];
    for (const [x, y, r] of dots) {
      box[0] = Math.min(box[0], x - r); box[1] = Math.min(box[1], y - r);
      box[2] = Math.max(box[2], x + r); box[3] = Math.max(box[3], y + r);
    }
    hole.layers.push({ type, dots, box });
  }
  // The whole way from the tee to the pin, for the number on the board.
  const way = [hole.tee, ...hole.path, hole.pin];
  hole.length = way.slice(1).reduce((n, q, i) => n + far(way[i], q), 0);
  const dice = { seed: 9000 + index * 77 };
  for (const [x, y, r] of def.trees || []) hole.trees.push(sprout(dice, x, y, r));
  // More trees in the long grass, clear of the tee, the green and the way between.
  const off = (q, a, b) => {
    const dx = b.x - a.x, dy = b.y - a.y, t = clamp(((q.x - a.x) * dx + (q.y - a.y) * dy) / (dx * dx + dy * dy || 1), 0, 1);
    return Math.hypot(q.x - a.x - dx * t, q.y - a.y - dy * t);
  };
  for (let tries = 0, made = 0; made < (def.wild || 0) && tries < 4000; tries++) {
    const r = range(dice, 26, 38) / def.zoom, q = { x: range(dice, hole.edge, hole.w - hole.edge), y: range(dice, hole.edge, hole.h - hole.edge) };
    if (far(q, hole.tee) < 150 || far(q, hole.pin) < 120 + r) continue;
    if (way.slice(1).some((b, i) => off(q, way[i], b) < 62 + r)) continue;
    if (hole.trees.some(t => far(t, q) < (t.r + r) * 0.8)) continue;
    let clear = surfaceAt(hole, q.x, q.y) === 'rough';
    for (let k = 0; clear && k < 8; k++) clear = surfaceAt(hole, q.x + Math.cos(k * TAU / 8) * (r + 14), q.y + Math.sin(k * TAU / 8) * (r + 14)) === 'rough';
    if (!clear) continue;
    hole.trees.push(sprout(dice, q.x, q.y, r));
    made++;
  }
  return hole;
}
// What kind of ground is at a spot.
export function surfaceAt(hole, x, y) {
  if (hole.flat) return hole.flat;
  for (let i = hole.layers.length - 1; i >= 0; i--) {
    const { type, dots, box } = hole.layers[i];
    if (x < box[0] || x > box[2] || y < box[1] || y > box[3]) continue;
    for (const d of dots) {
      const dx = x - d[0], dy = y - d[1];
      if (dx * dx + dy * dy < d[2] * d[2]) return type;
    }
  }
  return 'rough';
}
export const HOLES = COURSE.map(build);

// ------------------------------------------------------------- the ball
function launch(hole, b, club, power, aim, reachOfPutt) {
  const c = CLUBS[club];
  // A ball played from under a tree gets a moment to come out from the branches.
  const under = hole.trees.some(t => Math.hypot(b.x - t.x, b.y - t.y) < t.r * 0.72);
  Object.assign(b, { z: 0, lip: false, snag: -1, first: true, land: null, free: under ? 0.4 : 0 });
  if (club === 3) {
    // The putter rolls the ball. It never leaves the ground.
    const v = Math.sqrt(2 * LAND.green.grip * reachOfPutt * power);
    Object.assign(b, { vx: Math.cos(aim) * v, vy: Math.sin(aim) * v, vz: 0, air: false, first: false });
  } else {
    // Twice the power is twice the distance.
    const k = Math.sqrt(power), v = (c.carry / c.air) * k;
    Object.assign(b, { vx: Math.cos(aim) * v, vy: Math.sin(aim) * v, vz: (G * c.air / 2) * k, air: true, keep: c.keep });
  }
}
// The wood around every hole stops a ball.
function wall(hole, b, out) {
  const m = hole.edge;
  if (b.x >= m && b.x <= hole.w - m && b.y >= m && b.y <= hole.h - m) return;
  b.x = clamp(b.x, m, hole.w - m);
  b.y = clamp(b.y, m, hole.h - m);
  if (b.vx || b.vy) out?.push({ type: 'tree', x: b.x, y: b.y });
  b.vx = b.vy = 0;
  b.vz = Math.min(b.vz, 0);
}
// Moves a ball one step. Says what happened: 'water', 'cup', 'stop', or nothing yet.
// o.slope: how much of the green's lean to count. o.through: no cup, for the aim line.
function move(hole, b, dt, wind, o, out) {
  if (b.air) {
    b.vx += wind.x * WIND * dt;
    b.vy += wind.y * WIND * dt;
    b.x += b.vx * dt;
    b.y += b.vy * dt;
    b.vz -= G * dt;
    b.z += b.vz * dt;
    wall(hole, b, out);
    b.free -= dt;
    if (b.z < TREE && b.z > 0 && b.free <= 0) {
      for (let i = 0; i < hole.trees.length; i++) {
        const t = hole.trees[i], dx = b.x - t.x, dy = b.y - t.y, r = t.r * 0.72;
        if (i === b.snag || dx * dx + dy * dy > r * r) continue;
        // Into the leaves: the ball drops where it is.
        b.snag = i;
        b.vx *= 0.08;
        b.vy *= 0.08;
        b.vz = Math.min(b.vz, 0);
        out?.push({ type: 'tree', x: b.x, y: b.y, z: b.z });
        break;
      }
    }
    if (b.z > 0) return null;
    b.z = 0;
    const on = surfaceAt(hole, b.x, b.y);
    if (on === 'water') return 'water';
    const ground = LAND[on], up = -b.vz * ground.bounce, keep = ground.keep * (b.first ? b.keep : 0.75);
    if (b.first) b.land = { x: b.x, y: b.y };
    b.first = false;
    b.vx *= keep;
    b.vy *= keep;
    if (up < 16) {
      b.air = false;
      b.vz = 0;
      out?.push({ type: on === 'sand' ? 'sand' : 'land', x: b.x, y: b.y, on });
    } else {
      b.vz = up;
      out?.push({ type: 'bounce', x: b.x, y: b.y, on });
    }
    return null;
  }
  const on = surfaceAt(hole, b.x, b.y);
  if (on === 'water') return 'water';
  let v = Math.hypot(b.vx, b.vy);
  if (!o.through) {
    const dx = hole.pin.x - b.x, dy = hole.pin.y - b.y;
    if (dx * dx + dy * dy < CUP * CUP) {
      if (!b.lip && v < DROP) return 'cup';
      // Still too fast as it passes the middle: it catches the edge and spins away.
      if (!b.lip && dx * b.vx + dy * b.vy <= 0) {
        const side = dx * b.vy - dy * b.vx > 0 ? 1 : -1, a = Math.atan2(b.vy, b.vx) + side * 0.55;
        b.lip = true;
        v *= 0.6;
        b.vx = Math.cos(a) * v;
        b.vy = Math.sin(a) * v;
        out?.push({ type: 'lip', x: hole.pin.x, y: hole.pin.y });
      }
    } else b.lip = false;
  }
  if (on === 'green' && o.slope) {
    b.vx += hole.slope.x * o.slope * dt;
    b.vy += hole.slope.y * o.slope * dt;
    v = Math.hypot(b.vx, b.vy);
  }
  const slow = LAND[on].grip * dt;
  if (v <= slow) {
    b.vx = b.vy = 0;
    // A ball that dies on the edge of the cup falls in.
    return !o.through && Math.hypot(hole.pin.x - b.x, hole.pin.y - b.y) < CUP ? 'cup' : 'stop';
  }
  // It moves at the mean of its speed before and after, so a putt rolls
  // exactly as far as the mark on the meter says.
  const k = (v - slow) / v;
  b.x += b.vx * (1 + k) * 0.5 * dt;
  b.y += b.vy * (1 + k) * 0.5 * dt;
  b.vx *= k;
  b.vy *= k;
  // A rolling ball can hit a trunk.
  for (const t of hole.trees) {
    const dx = b.x - t.x, dy = b.y - t.y, r = t.r * 0.22, d = Math.hypot(dx, dy);
    if (d >= r || d === 0) continue;
    const nx = dx / d, ny = dy / d, into = b.vx * nx + b.vy * ny;
    b.x = t.x + nx * r;
    b.y = t.y + ny * r;
    if (into < 0) {
      b.vx = (b.vx - 2 * into * nx) * 0.4;
      b.vy = (b.vy - 2 * into * ny) * 0.4;
      out?.push({ type: 'tree', x: b.x, y: b.y });
    }
  }
  wall(hole, b, out);
  return null;
}
// Plays one shot to its end without touching the game: for the aim line,
// for the practice player, and for the checks.
export function simulate(hole, from, club, power, aim, wind = CALM, o = {}) {
  const b = { x: from.x, y: from.y };
  launch(hole, b, club, power, aim, o.range ?? 200);
  let what = null, n = 0;
  while (!what && n++ < 1500) what = move(hole, b, DT, wind, o, null);
  what ||= 'stop';
  return { x: b.x, y: b.y, what, lie: what === 'water' ? 'water' : surfaceAt(hole, b.x, b.y), land: b.land, time: n * DT };
}
// How far a club sends the ball in all, on level ground of one kind, for
// each power from 0 to 125 in steps of 5.
const tables = {};
function table(club, on) {
  const key = club + on;
  tables[key] ??= Array.from({ length: 26 }, (_, i) => (i ? simulate({ flat: on, trees: [], w: 1e7, h: 1e7, edge: 0, pin: { x: -1e6, y: -1e6 }, slope: CALM }, { x: 100, y: 100 }, club, i * 0.05, 0).x - 100 : 0));
  return tables[key];
}
export function reach(club, power, on = 'fairway') {
  const t = table(club, on), at = clamp(power, 0, 1.25) / 0.05, i = Math.min(24, Math.floor(at));
  return lerp(t[i], t[i + 1], at - i);
}
// The power that sends this club that far. More than 1.25 means it cannot.
export function powerFor(club, d, on = 'green') {
  const t = table(club, on);
  for (let i = 1; i < t.length; i++) if (t[i] >= d) return (i - 1 + (d - t[i - 1]) / (t[i] - t[i - 1] || 1)) * 0.05;
  return 9;
}
// How far a full putt rolls. It grows with the distance to the cup, so a
// tap-in is easy to judge and a long putt still reaches.
export const puttRange = d => clamp(Math.max(d * 5, 30), 30, Math.max(100, Math.min(d * 1.5, 340)));
// The shortest club that gets there.
function pickClub(d, top, on) {
  for (const club of [2, 1, 0]) if (reach(club, top, on) >= d) return club;
  return 0;
}
// Chooses the shot from where the ball lies: the pin if it can be reached
// safely, or else a spot on the way. `know` is how much of the wind and of
// the green's lean is counted: none for the first aim the game gives you,
// all of it for a good practice player.
export function plan(s, know = 0) {
  const hole = HOLES[s.hole], p = s.players[s.turn], pin = hole.pin, here = far(p, pin);
  const wind = { x: s.wind.x * know, y: s.wind.y * know };
  const spots = p.lie === 'green' ? [pin] : [pin, ...hole.path.filter(q => far(q, pin) < here - 40 && far(p, q) > 90).reverse()];
  let best = null;
  const price = end => (end.what === 'cup' ? -40 : far(end, pin)) + (end.lie === 'water' ? 900 : end.lie === 'sand' ? 90 : end.lie === 'rough' && far(end, pin) > 40 ? 45 : 0);
  spots.forEach((q, i) => {
    const d = far(p, q), on = i ? 'fairway' : 'green', putt = p.lie === 'green';
    const top = putt ? 1 : Math.min(TOP[p.lie], 1), club = putt ? 3 : pickClub(d, top, on);
    const straight = Math.atan2(q.y - p.y, q.x - p.x), want = putt ? d + PAST : d;
    // A long shot is planned to stop by the pin. Only a putt is planned to drop.
    const o = { range: s.range, slope: know, through: !putt };
    let aim = straight, power = clamp(putt ? want / s.range : powerFor(club, d, on), 0.04, top), pick = null;
    // Try it, see where it ends, correct, and try again.
    for (let n = 0; n < 4; n++) {
      const end = simulate(hole, p, club, power, aim, wind, o);
      const cost = price(end) + (end.what === 'cup' ? 0 : far(end, q) * 0.2);
      if (!pick || cost < pick.cost) pick = { club, aim, power, cost, straight, spot: q };
      if (end.what === 'cup') break;
      aim += turn(straight - Math.atan2(end.y - p.y, end.x - p.x)) * 0.9;
      power = clamp(power * clamp(want / Math.max(far(p, end), 1), 0.6, 1.6), 0.04, top);
    }
    // No swing is exact: count what a little too much and a little too
    // little would cost, so a line that skirts the water is not chosen.
    if (!putt) pick.cost = pick.cost * 0.5 + [0.93, 1.07].reduce((sum, k) => sum + price(simulate(hole, p, club, pick.power * k, pick.aim, wind, o)) * 0.25, 0);
    if (!best || pick.cost < best.cost) best = pick;
  });
  // Blocked, by trees most often: when no shot gets nearer, chip out sideways.
  if (best.cost > here - 30 && p.lie !== 'green') {
    const top = Math.min(TOP[p.lie], 1), to = Math.atan2(pin.y - p.y, pin.x - p.x);
    for (const off of [0.4, -0.4, 0.8, -0.8, 1.2, -1.2, 1.7, -1.7]) {
      for (const club of [2, 1]) {
        const cost = price(simulate(hole, p, club, top * 0.85, to + off, wind, { range: s.range, slope: know, through: true })) + 20;
        if (cost < best.cost) best = { club, aim: to + off, power: top * 0.85, cost, straight: to + off, spot: pin };
      }
    }
  }
  return best;
}

// ------------------------------------------------------------- the game
export function scoreName(strokes, par) {
  if (strokes === 1) return 'Hole in one';
  const d = strokes - par;
  return d <= -3 ? 'Albatross' : d === -2 ? 'Eagle' : d === -1 ? 'Birdie' : d === 0 ? 'Par' : d === 1 ? 'Bogey' : d === 2 ? 'Double bogey' : d === 3 ? 'Triple bogey' : `${d} over`;
}
export const toPar = n => (n === 0 ? 'E' : n > 0 ? '+' + n : String(n));
const inWords = n => (n < 0 ? `${-n} under` : n === 0 ? 'Level par' : `${n} over`);
// A player's strokes so far against par, counting only holes that are done.
export function total(s, p) {
  return p.card.reduce((n, strokes, i) => n + strokes - HOLES[s.course[i]].par, 0);
}

export function create(opts = {}) {
  const s = {
    seed: (opts.seed ?? 1) | 0, t: 0, events: [], demo: Boolean(opts.demo), over: null,
    players: Array.from({ length: clamp(opts.players ?? 0, 0, 3) + 1 }, (_, i) => ({ name: 'P' + (i + 1), x: 0, y: 0, lie: 'tee', strokes: 0, done: false, card: [] })),
    course: [], n: 0, hole: 0, par: 3, limit: 7, turn: 0, shot: 0,
    phase: 'intro', phaseT: 0, club: 0, aim: 0, meter: 0, rise: 1, top: 1.2, range: 200, guide: null,
    ball: { x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, air: false },
    wind: { mph: 0, a: 0, x: 0, y: 0 }, tap: { dir: 0, at: -9, run: 0 }, hitAt: -9, call: null, last: null,
  };
  // A short round takes holes from the easy, the middle and the hard third,
  // so it still gets harder as it goes.
  const want = [1, 2, 3][clamp(opts.holes ?? 0, 0, 2)];
  for (let third = 0; third < 3; third++) {
    const three = [0, 1, 2].map(i => third * 3 + i);
    while (three.length > want) three.splice(Math.floor(rnd(s) * three.length), 1);
    s.course.push(...three);
  }
  if (Number.isInteger(opts.first)) s.course = [clamp(opts.first, 0, HOLES.length - 1)];
  s.hole = s.course[0];
  teeUp(s);
  return s;
}
// The start of a hole: everyone on the tee, and new wind.
function teeUp(s) {
  const hole = HOLES[s.hole], most = 2 + s.hole;
  s.par = hole.par;
  // Nobody takes more than this many strokes on a hole, so a round always ends.
  s.limit = hole.par + 4;
  for (const p of s.players) Object.assign(p, { x: hole.tee.x, y: hole.tee.y, lie: 'tee', strokes: 0, done: false });
  const mph = Math.round(range(s, most * 0.3, most)), a = rnd(s) * TAU;
  s.wind = { mph, a, x: Math.cos(a) * mph, y: Math.sin(a) * mph };
  s.turn = s.n % s.players.length;
  Object.assign(s.ball, { x: hole.tee.x, y: hole.tee.y, z: 0, vx: 0, vy: 0, vz: 0, air: false });
  s.aim = hole.face;
  s.guide = null;
  s.last = null;
  s.phase = 'intro';
  s.phaseT = 0;
}
// Puts the game on one hole. For the checks and for pictures.
export function startHole(s, index) {
  s.hole = clamp(index, 0, HOLES.length - 1);
  s.course[s.n] = s.hole;
  teeUp(s);
}
// The aim line: where a full shot with this club would land and stop, with
// no wind. And the mark on the meter: the power that reaches the pin.
function sight(s) {
  const hole = HOLES[s.hole], p = s.players[s.turn], d = far(p, hole.pin);
  s.top = s.club === 3 ? 1 : TOP[p.lie];
  const end = simulate(hole, p, s.club, Math.min(s.top, 1), s.aim, CALM, { range: s.range, through: true });
  s.guide = { land: end.land, x: end.x, y: end.y, lie: end.lie, mark: s.club === 3 ? (d + PAST) / s.range : powerFor(s.club, d, 'green') };
}
// The next shot is ready to be aimed. The game picks a club and a line.
function ready(s) {
  const hole = HOLES[s.hole], p = s.players[s.turn];
  s.shot++;
  s.range = puttRange(far(p, hole.pin));
  Object.assign(s.ball, { x: p.x, y: p.y, z: 0, vx: 0, vy: 0, vz: 0, air: false });
  const shot = plan(s, 0);
  s.club = shot.club;
  s.aim = shot.straight;
  s.meter = 0;
  s.rise = 1;
  s.tap.run = 0;
  s.phase = 'aim';
  s.phaseT = 0;
  sight(s);
}
// Puts the ball of the player whose turn it is on a spot. For the checks.
export function place(s, x, y) {
  const p = s.players[s.turn];
  Object.assign(p, { x, y, lie: surfaceAt(HOLES[s.hole], x, y) });
  ready(s);
}
function say(s, text, tone = 'plain') {
  s.call = { text, at: s.t, tone };
}
function hit(s) {
  const p = s.players[s.turn], stray = STRAY[s.club] * (ROUGHER[p.lie] || 1);
  let aim = s.aim + (rnd(s) + rnd(s) - 1) * stray, power = Math.max(0.03, s.meter) * (1 + (rnd(s) + rnd(s) - 1) * stray);
  // An overswing sprays: the further past full, the wider.
  if (s.meter > 1 && s.club !== 3) aim += (rnd(s) * 2 - 1) * ((s.meter - 1) / 0.2) * SPRAY;
  p.strokes++;
  s.last = { x: p.x, y: p.y, lie: p.lie, club: s.club, power };
  launch(HOLES[s.hole], s.ball, s.club, power, aim, s.range);
  s.hitAt = s.t;
  s.phase = 'fly';
  s.phaseT = 0;
  emit(s, 'hit', { x: p.x, y: p.y, club: s.club, power, lie: p.lie, sfx: s.club === 3 ? 'roll' : power > 1 ? 'smash' : 'hit' });
}
// The hole is over for this player, in the cup or at the stroke limit.
function inTheHole(s, p, strokes) {
  p.strokes = strokes;
  p.done = true;
  p.card.push(strokes);
}
// After a shot has come to rest: stop at the stroke limit, or pass the turn.
function after(s) {
  const p = s.players[s.turn];
  if (p.strokes >= s.limit) {
    inTheHole(s, p, s.limit);
    say(s, 'Pick up', 'bad');
    emit(s, 'pickup', { sfx: 'lost' });
    s.phase = 'holed';
    s.phaseT = 1;
    return;
  }
  pass(s);
}
function pass(s) {
  const n = s.players.length;
  for (let i = 1; i <= n; i++) {
    const k = (s.turn + i) % n;
    if (!s.players[k].done) {
      s.turn = k;
      return ready(s);
    }
  }
  // Everyone is in. Behind the title menu there is no scorecard.
  if (s.demo) return onward(s);
  s.phase = 'card';
  s.phaseT = 0;
}
function onward(s) {
  if (s.n + 1 < s.course.length) {
    s.n++;
    s.hole = s.course[s.n];
    return teeUp(s);
  }
  const totals = s.players.map(p => total(s, p)), low = Math.min(...totals), first = totals.indexOf(low);
  s.phase = 'over';
  s.phaseT = 0;
  if (s.players.length === 1) {
    const strokes = s.players[0].card.reduce((a, b) => a + b, 0);
    s.over = { win: low <= 0, title: inWords(low), sub: `${strokes} strokes`, score: low };
  } else {
    const tie = totals.filter(n => n === low).length > 1;
    s.over = { win: true, title: tie ? 'Tie' : `${s.players[first].name} wins`, sub: s.players.map((p, i) => `${p.name}  ${toPar(totals[i])}`).join('     ') };
  }
  emit(s, 'end', { sfx: 'win' });
}

export function step(s, dt, input) {
  s.t += dt;
  s.phaseT += dt;
  const hole = HOLES[s.hole], p = s.players[s.turn], b = s.ball;
  if (s.phase === 'intro') {
    if (s.phaseT > (s.demo ? 1.2 : 2.4) || (input.ok && s.phaseT > 0.5)) ready(s);
  } else if (s.phase === 'aim') {
    const dir = input.left ? -1 : input.right ? 1 : 0;
    if (dir) {
      // Taps that follow each other closely turn further, so a held arrow sweeps.
      s.tap.run = s.tap.dir === dir && s.t - s.tap.at < 0.2 ? Math.min(s.tap.run + 1, 4) : 0;
      s.tap.dir = dir;
      s.tap.at = s.t;
      s.aim = turn(s.aim + dir * (s.club === 3 ? 1 : 2) * RAD * (1 + s.tap.run * 0.5));
      sight(s);
      emit(s, 'aim', { sfx: 'tick' });
    }
    const club = clamp(s.club + (input.up ? -1 : input.down ? 1 : 0), 0, 3);
    if (club !== s.club) {
      s.club = club;
      sight(s);
      emit(s, 'club', { sfx: 'move' });
    }
    if (input.ok) {
      s.phase = 'power';
      s.phaseT = 0;
      s.meter = 0;
      s.rise = 1;
      emit(s, 'meter', { sfx: 'pick' });
    }
  } else if (s.phase === 'power') {
    s.meter += s.rise * (s.club === 3 ? PUTT_RATE : RATE) * dt;
    if (s.meter >= s.top) { s.meter = s.top; s.rise = -1; }
    if (s.meter <= 0) { s.meter = 0; s.rise = 1; }
    // A second press that comes at once is the same press, not a shot.
    if (input.ok && s.phaseT > 0.15) hit(s);
  } else if (s.phase === 'fly') {
    const out = [], what = move(hole, b, dt, s.wind, { slope: 1 }, out) || (s.phaseT > 20 ? 'stop' : null);
    for (const e of out) emit(s, e.type, { ...e, sfx: { bounce: 'bounce', land: 'land', sand: 'thud', tree: 'thud', lip: 'back' }[e.type] });
    if (what === 'cup') {
      const name = scoreName(p.strokes, s.par), under = p.strokes < s.par;
      inTheHole(s, p, p.strokes);
      Object.assign(b, { x: hole.pin.x, y: hole.pin.y, vx: 0, vy: 0 });
      say(s, name, p.strokes <= s.par ? 'good' : 'plain');
      emit(s, 'cup', { x: hole.pin.x, y: hole.pin.y, under, who: s.turn, sfx: 'cup' });
      if (p.strokes <= s.par) emit(s, 'cheer', { sfx: under ? 'win' : 'point' });
      s.phase = 'holed';
      s.phaseT = 0;
    } else if (what === 'water') {
      say(s, 'Water', 'bad');
      emit(s, 'splash', { x: b.x, y: b.y, sfx: 'splash' });
      s.phase = 'splash';
      s.phaseT = 0;
    } else if (what === 'stop') {
      Object.assign(p, { x: b.x, y: b.y, lie: surfaceAt(hole, b.x, b.y) });
      s.phase = 'rest';
      s.phaseT = 0;
    }
  } else if (s.phase === 'splash') {
    if (s.phaseT > 1.4) {
      // One stroke more, and the ball goes back to where it was hit from.
      p.strokes++;
      Object.assign(b, { x: p.x, y: p.y, z: 0, vx: 0, vy: 0, vz: 0, air: false });
      after(s);
    }
  } else if (s.phase === 'rest') {
    if (s.phaseT > 0.7) after(s);
  } else if (s.phase === 'holed') {
    if (s.phaseT > 2.6) pass(s);
  } else if (s.phase === 'card') {
    if ((input.ok && s.phaseT > 0.6) || s.phaseT > 9) onward(s);
  }
}

// A practice player, for the title screen and for the checks. `skill` runs
// from 0 to 1: a low one misjudges the wind and stops the meter anywhere
// near the mark, a high one is close every time.
export function makeBot(skill = 0.8) {
  return s => {
    if (s.phase === 'card') return s.phaseT > 2.5 ? ['ok'] : [];
    if (s.phase !== 'aim' && s.phase !== 'power') return [];
    const me = (s.bot ??= { seed: s.seed ^ 0x9e37, shot: -1 });
    if (me.shot !== s.shot) {
      const r = () => rnd(me) + rnd(me) - 1, loose = 1 - skill, shot = plan(s, skill);
      // Its press is late or early by a few hundredths of a second, as a person's is.
      // Now and then the press is simply off.
      const slip = rnd(me) < 0.03 + loose * 0.25 ? (rnd(me) * 2 - 1) * 0.3 : r() * 2.4 * (0.012 + loose * 0.11);
      const late = slip * (shot.club === 3 ? PUTT_RATE : RATE);
      Object.assign(me, { shot: s.shot, club: shot.club, aim: shot.aim + r() * loose * 0.16, power: shot.power + late, at: s.t + 0.5 });
    }
    if (s.t < me.at) return [];
    if (s.phase === 'aim') {
      if (s.club !== me.club) {
        me.at = s.t + 0.22;
        return [s.club > me.club ? 'up' : 'down'];
      }
      const one = (s.club === 3 ? 1 : 2) * RAD, off = turn(me.aim - s.aim);
      if (Math.abs(off) > one / 2) {
        // Far off, it holds the arrow down. Close, it taps once at a time.
        me.at = s.t + (Math.abs(off) > one * 8 ? 0.14 : 0.24);
        return [off > 0 ? 'right' : 'left'];
      }
      me.at = s.t + 0.3;
      return ['ok'];
    }
    const want = clamp(me.power, 0.04, s.top - 0.02);
    return s.rise < 0 || s.meter >= want - RATE * DT * 0.5 ? ['ok'] : [];
  };
}

// ------------------------------------------------------------- the picture
// The close view of the green, for putts and chips.
const NEAR = 3.2;
const TINT = ['#ff6b5e', '#45c4f2', '#ffd166', '#c79bff'];
const INK = 'rgba(7,24,18,.68)', DIM = 'rgba(255,255,255,.66)';
const WOOD = [
  ['#1f6a3c', '#2f8a49', '#4daa59', '#7ccb6c'],
  ['#17523a', '#226c48', '#34875a', '#57a56c'],
  ['#3a8a3e', '#57a94a', '#7cc65a', '#a8e07a'],
  ['#c8668c', '#e58aa9', '#f6b3c8', '#ffd9e4'],
];
const mem = new WeakMap(), arts = new Map();
let light = null;
const nearCam = hole => ({ x: hole.pin.x - 960 / NEAR, y: hole.pin.y - 500 / NEAR, z: NEAR });

function trace(g, dots, grow = 0, dx = 0, dy = 0) {
  g.beginPath();
  for (const [x, y, r] of dots) {
    if (r + grow <= 0) continue;
    g.moveTo(x + dx + r + grow, y + dy);
    g.arc(x + dx, y + dy, r + grow, 0, TAU);
  }
}
function fill(g, dots, grow, color, dx = 0, dy = 0) {
  trace(g, dots, grow, dx, dy);
  g.fillStyle = color;
  g.fill();
}
// Mown stripes: every other band a little lighter.
function stripes(g, { dots, box }, angle, gap, color) {
  g.save();
  trace(g, dots);
  g.clip();
  const reach = Math.hypot(box[2] - box[0], box[3] - box[1]) / 2 + gap;
  g.translate((box[0] + box[2]) / 2, (box[1] + box[3]) / 2);
  g.rotate(angle);
  g.fillStyle = color;
  for (let x = -reach; x < reach; x += gap * 2) g.fillRect(x, -reach, gap, reach * 2);
  g.restore();
}
function canopy(g, t) {
  const tone = WOOD[t.kind], { x, y, r } = t;
  if (t.kind === 1) {
    // A pine, from above: a star of branches.
    const star = (k, dx, dy, color) => {
      g.fillStyle = color;
      g.beginPath();
      for (let i = 0; i < 18; i++) {
        const a = t.spin + (i * TAU) / 18, d = r * k * (i % 2 ? 0.62 : 1.06);
        g.lineTo(x + dx + Math.cos(a) * d, y + dy + Math.sin(a) * d);
      }
      g.closePath();
      g.fill();
    };
    star(1, 0, 0, tone[0]);
    star(0.74, -r * 0.07, -r * 0.09, tone[1]);
    star(0.46, -r * 0.13, -r * 0.16, tone[2]);
    disc(g, x - r * 0.16, y - r * 0.2, r * 0.12, tone[3]);
    return;
  }
  const lobes = (n, k, away, dx, dy, color) => {
    g.fillStyle = color;
    g.beginPath();
    for (let i = 0; i < n; i++) {
      const a = t.spin + (i * TAU) / n, cx = x + dx + Math.cos(a) * r * away, cy = y + dy + Math.sin(a) * r * away;
      g.moveTo(cx + r * k, cy);
      g.arc(cx, cy, r * k, 0, TAU);
    }
    g.fill();
  };
  lobes(7, 0.6, 0.46, 0, 0, tone[0]);
  lobes(7, 0.5, 0.38, -r * 0.1, -r * 0.12, tone[1]);
  lobes(5, 0.36, 0.26, -r * 0.2, -r * 0.24, tone[2]);
  lobes(3, 0.15, 0.2, -r * 0.34, -r * 0.4, tone[3]);
}
// Everything on a hole that only the picture needs: the wood round the
// edge, the tufts in the long grass, the flowers, the light on the water.
function dress(hole, index) {
  const dice = { seed: 500 + index * 131 }, u = 1 / hole.zoom, { w, h } = hole;
  const trees = hole.trees.map(t => ({ ...t }));
  for (const off of [22, -30, -92, -158]) {
    for (let x = -200 * u; x < w + 200 * u; x += 60 * u) for (const y of [off * u, h - off * u]) trees.push(sprout(dice, x + range(dice, -18, 18) * u, y + range(dice, -14, 14) * u, range(dice, 28, 42) * u));
    for (let y = 50 * u; y < h - 50 * u; y += 60 * u) for (const x of [off * u, w - off * u]) trees.push(sprout(dice, x + range(dice, -14, 14) * u, y + range(dice, -18, 18) * u, range(dice, 28, 42) * u));
  }
  trees.sort((a, b) => a.y - b.y);
  const spot = () => ({ x: range(dice, -100 * u, w + 100 * u), y: range(dice, -100 * u, h + 100 * u) });
  const tufts = Array.from({ length: 3200 }, () => ({ ...spot(), dark: rnd(dice) < 0.55, a: range(dice, -0.5, 0.5) }));
  const blots = Array.from({ length: 44 }, () => ({ ...spot(), r: range(dice, 90, 240) * u, light: rnd(dice) < 0.5 }));
  const flowers = [];
  for (let i = 0; i < 70; i++) {
    const c = spot(), color = ['#ffffff', '#ffe27a', '#ffb3cf'][i % 3];
    if (surfaceAt(hole, c.x, c.y) !== 'rough') continue;
    for (let k = 0; k < 5; k++) flowers.push({ x: c.x + range(dice, -14, 14) * u, y: c.y + range(dice, -12, 12) * u, color });
  }
  const glints = [], arrows = [];
  for (const layer of hole.layers) {
    if (layer.type !== 'water') continue;
    const [x0, y0, x1, y1] = layer.box, most = clamp(Math.round(((x1 - x0) * (y1 - y0)) / (5200 * u * u)), 6, 26);
    for (let tries = 0, made = 0; made < most && tries < 600; tries++) {
      const x = range(dice, x0, x1), y = range(dice, y0, y1);
      if (surfaceAt(hole, x - 14 * u, y) !== 'water' || surfaceAt(hole, x + 14 * u, y) !== 'water' || surfaceAt(hole, x, y - 10 * u) !== 'water') continue;
      glints.push({ x, y, wide: range(dice, 10, 22) * u, at: rnd(dice) * TAU, pace: range(dice, 0.7, 1.4) });
      made++;
    }
  }
  // Where the small arrows on the green start from.
  for (let x = hole.pin.x - 120; x <= hole.pin.x + 120; x += 30) {
    for (let y = hole.pin.y - 120; y <= hole.pin.y + 120; y += 30) {
      const ax = x + (Math.round((y - hole.pin.y) / 30) & 1 ? 15 : 0);
      if ([[0, 0], [9, 0], [-9, 0], [0, 9], [0, -9]].every(([dx, dy]) => surfaceAt(hole, ax + dx, y + dy) === 'green') && Math.hypot(ax - hole.pin.x, y - hole.pin.y) > 12) arrows.push({ x: ax, y, at: rnd(dice) });
    }
  }
  return { trees, tufts, blots, flowers, glints, arrows };
}
// One still picture of a hole, as the camera `cam` sees it.
function paint(doc, hole, cam, decor) {
  const c = doc.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d'), u = 1 / hole.zoom;
  g.fillStyle = '#4b9a4d';
  g.fillRect(0, 0, W, H);
  g.setTransform(cam.z, 0, 0, cam.z, -cam.x * cam.z, -cam.y * cam.z);
  // The long grass: soft patches of light and dark, then tufts.
  for (const b of decor.blots) glow(g, b.x, b.y, b.r, b.light ? '#7cc45c' : '#2f7d45', b.light ? 0.3 : 0.34);
  g.lineCap = 'round';
  g.lineWidth = 1.6 * u;
  for (const dark of [true, false]) {
    g.strokeStyle = dark ? 'rgba(38,112,62,.55)' : 'rgba(134,205,110,.5)';
    g.beginPath();
    for (const t of decor.tufts) {
      if (t.dark !== dark) continue;
      g.moveTo(t.x - 3 * u, t.y - 5 * u);
      g.lineTo(t.x + t.a * 3 * u, t.y);
      g.lineTo(t.x + 3.5 * u, t.y - 4 * u);
    }
    g.stroke();
  }
  for (const f of decor.flowers) disc(g, f.x, f.y, 2.1 * u, f.color);

  for (const layer of hole.layers) {
    const { type, dots } = layer;
    if (type === 'fairway') {
      fill(g, dots, 12 * u, '#58a853');
      fill(g, dots, 2.5 * u, '#4f9f4f');
      fill(g, dots, 0, '#6cc162');
      stripes(g, layer, 0.6, 26 * u, 'rgba(160,232,130,.3)');
    } else if (type === 'green') {
      fill(g, dots, 10 * u, '#74c765');
      fill(g, dots, 2 * u, '#5fb257');
      fill(g, dots, 0, '#93dc79');
      stripes(g, layer, -0.5, 13 * u, 'rgba(196,246,160,.38)');
      g.save();
      trace(g, dots);
      g.clip();
      glow(g, hole.pin.x - 14, hole.pin.y - 18, 90, '#dcffb0', 0.3);
      g.restore();
    } else if (type === 'sand') {
      fill(g, dots, 4 * u, '#a99357');
      fill(g, dots, 0, '#d3bd80');
      // The lip throws a shadow inside the bunker, on the side of the sun.
      g.save();
      trace(g, dots);
      g.clip();
      fill(g, dots, -1 * u, '#f3e3ac', 3 * u, 3.6 * u);
      fill(g, dots, -7 * u, '#f9eec4', 4 * u, 5 * u);
      const dice = { seed: Math.round(dots[0][0] * 7 + dots[0][1]) };
      g.fillStyle = 'rgba(160,130,70,.4)';
      for (let i = 0; i < 90; i++) {
        const d = dots[Math.floor(rnd(dice) * dots.length)], a = rnd(dice) * TAU, k = Math.sqrt(rnd(dice)) * d[2];
        g.fillRect(d[0] + Math.cos(a) * k, d[1] + Math.sin(a) * k, 1.4 * u, 1.4 * u);
      }
      g.restore();
    } else if (type === 'water') {
      fill(g, dots, 9 * u, '#3b8348');
      fill(g, dots, 4 * u, '#cdbd88');
      // The bank throws a shadow on the water, on the side of the sun.
      fill(g, dots, 0, '#3f93c8');
      g.save();
      trace(g, dots);
      g.clip();
      fill(g, dots, 0, '#74cbee', 4 * u, 5 * u);
      fill(g, dots, -7 * u, '#49ace2', 2 * u, 2.5 * u);
      fill(g, dots, -20 * u, '#3396d6');
      fill(g, dots, -38 * u, '#2a88cc');
      g.restore();
    } else if (type === 'tee') {
      g.save();
      g.translate(hole.tee.x, hole.tee.y);
      g.rotate(hole.face);
      const k = clamp(u * 1.25, 0.6, 1);
      g.scale(k, k);
      rr(g, -30, -24, 64, 48, 12);
      g.fillStyle = '#4f9f4f';
      g.fill();
      rr(g, -27, -21, 58, 42, 10);
      g.fillStyle = '#86d472';
      g.fill();
      g.fillStyle = 'rgba(190,245,160,.4)';
      for (let x = -27; x < 30; x += 14) g.fillRect(x, -21, 7, 42);
      for (const side of [-1, 1]) {
        shadow(g, 9.5, side * 15 + 1.5, 3.4, 2.6, 0.3);
        disc(g, 8, side * 15, 3, '#ffffff');
        disc(g, 7.3, side * 15 - 0.8, 1.2, '#ffd166');
      }
      g.restore();
    }
  }
  // The cup.
  disc(g, hole.pin.x, hole.pin.y, 4.9, 'rgba(255,255,255,.75)');
  disc(g, hole.pin.x, hole.pin.y, 4.2, '#143524');
  disc(g, hole.pin.x + 0.6, hole.pin.y + 0.9, 2.9, '#0a2015');

  // Trees: every shadow first, as one shape, then the leaves from the back forward.
  g.fillStyle = 'rgba(8,40,30,.3)';
  g.beginPath();
  for (const t of decor.trees) {
    g.moveTo(t.x + t.r * 0.5 + t.r * 1.04, t.y + t.r * 0.6);
    g.ellipse(t.x + t.r * 0.5, t.y + t.r * 0.6, t.r * 1.04, t.r * 0.96, 0, 0, TAU);
  }
  g.fill();
  for (const t of decor.trees) canopy(g, t);
  return c;
}
// Morning: warm light from the top left, cool shade at the bottom right. It
// lies over the hole and stays put while the camera moves.
function paintLight(doc) {
  const c = doc.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d'), sun = g.createLinearGradient(0, 0, W, H);
  sun.addColorStop(0, 'rgba(255,238,170,.2)');
  sun.addColorStop(0.5, 'rgba(255,240,190,0)');
  sun.addColorStop(1, 'rgba(10,40,90,.22)');
  g.fillStyle = sun;
  g.fillRect(0, 0, W, H);
  const edge = g.createRadialGradient(W / 2, H / 2, 620, W / 2, H / 2, 1180);
  edge.addColorStop(0, 'rgba(0,0,0,0)');
  edge.addColorStop(1, 'rgba(4,22,20,.34)');
  g.fillStyle = edge;
  g.fillRect(0, 0, W, H);
  return c;
}
// The pictures of a hole are painted once and kept. Only a few holes are
// kept at a time, because each is two full screens.
function artOf(doc, index) {
  let art = arts.get(index);
  if (art) return art;
  if (arts.size >= 3) arts.delete(arts.keys().next().value);
  const hole = HOLES[index], decor = dress(hole, index), wide = { x: 0, y: 0, z: hole.zoom }, near = nearCam(hole);
  art = { wide, near, far: paint(doc, hole, wide, decor), close: paint(doc, hole, near, decor), glints: decor.glints, arrows: decor.arrows };
  arts.set(index, art);
  return art;
}

// The golfer, from above: feet, shoulders, a cap, and the club.
function golfer(g, x, y, aim, color, size, back, alpha) {
  if (alpha <= 0) return;
  g.save();
  g.globalAlpha = alpha;
  g.translate(x, y);
  g.rotate(aim);
  g.scale(size, size);
  // The golfer stands to the side of the ball and faces it.
  const sy = -26;
  shadow(g, 6, sy + 8, 20, 12, 0.26);
  g.fillStyle = '#20303a';
  for (const fx of [-9, 9]) { g.beginPath(); g.ellipse(fx, sy + 9, 4.5, 7, 0, 0, TAU); g.fill(); }
  // The club swings round the shoulders: back as the meter rises, through on the hit.
  g.save();
  g.translate(0, sy);
  g.rotate(back);
  g.strokeStyle = '#f3f6f8';
  g.lineWidth = 3;
  g.lineCap = 'round';
  g.beginPath();
  g.moveTo(0, 4);
  g.lineTo(0, -sy - 3);
  g.stroke();
  g.strokeStyle = '#3b4650';
  g.lineWidth = 6;
  g.beginPath();
  g.moveTo(-1, -sy - 3);
  g.lineTo(5, -sy - 3);
  g.stroke();
  g.strokeStyle = color;
  g.lineWidth = 7;
  g.beginPath();
  g.moveTo(-11, 0);
  g.lineTo(0, 9);
  g.lineTo(11, 0);
  g.stroke();
  g.restore();
  rr(g, -16, sy - 8, 32, 16, 8);
  g.fillStyle = color;
  g.fill();
  disc(g, 0, sy, 9, '#ffffff');
  g.fillStyle = '#ffffff';
  g.fillRect(-6, sy, 12, 12);
  disc(g, 0, sy, 6.5, color);
  g.restore();
}
function ballAt(g, x, y, r, tint) {
  disc(g, x, y, r + 2, 'rgba(6,30,22,.6)');
  disc(g, x, y, r, '#ffffff');
  disc(g, x + r * 0.22, y + r * 0.26, r * 0.62, '#e6ecef');
  disc(g, x - r * 0.12, y - r * 0.14, r * 0.62, '#ffffff');
  if (tint) {
    g.strokeStyle = tint;
    g.lineWidth = 3;
    g.beginPath();
    g.arc(x, y, r + 5, 0, TAU);
    g.stroke();
  }
}
function pill(g, x, y, w, h, color = INK) {
  rr(g, x, y, w, h, Math.min(26, h / 2));
  g.fillStyle = color;
  g.fill();
}

function board(g, s, hole) {
  const p = s.players[s.turn], aiming = s.phase === 'aim' || s.phase === 'power';
  // Top left: the hole.
  pill(g, 48, 40, 404, 136);
  big(g, `HOLE ${s.n + 1}`, 78, 92, 62, '#fff', 'left');
  label(g, `Par ${s.par}`, 424, 84, 36, '#d6ff8f', 'right', 700);
  label(g, `${Math.round(far(aiming ? p : s.ball, hole.pin) * YARD)} yd`, 78, 146, 34, '#fff', 'left', 700);
  label(g, 'to pin', 424, 146, 30, DIM, 'right', 500);
  // Top right: the wind, as an arrow that points where it blows.
  pill(g, 1540, 40, 332, 136);
  disc(g, 1612, 108, 48, 'rgba(255,255,255,.12)');
  g.save();
  g.translate(1612, 108);
  if (s.wind.mph > 0) {
    g.rotate(s.wind.a);
    g.fillStyle = '#fff';
    g.beginPath();
    g.moveTo(34, 0);
    g.lineTo(4, -20);
    g.lineTo(4, -7);
    g.lineTo(-30, -7);
    g.lineTo(-30, 7);
    g.lineTo(4, 7);
    g.lineTo(4, 20);
    g.closePath();
    g.fill();
  } else disc(g, 0, 0, 8, '#fff');
  g.restore();
  label(g, 'Wind', 1686, 82, 30, DIM, 'left', 500);
  if (s.wind.mph > 0) {
    big(g, String(s.wind.mph), 1686, 134, 56, '#fff', 'left');
    label(g, 'mph', 1694 + g.measureText(String(s.wind.mph)).width, 140, 30, DIM, 'left', 600);
  } else big(g, 'CALM', 1686, 134, 50, '#fff', 'left');
  // Top middle: each player's strokes on this hole, and the round so far.
  const n = s.players.length, wide = n > 1 ? 214 : 290, gap = 14, x0 = W / 2 - (n * wide + (n - 1) * gap) / 2;
  s.players.forEach((q, i) => {
    const x = x0 + i * (wide + gap), on = i === s.turn && s.phase !== 'card', text = on ? '#0c1f18' : '#fff';
    pill(g, x, 40, wide, 96, on ? 'rgba(255,255,255,.95)' : INK);
    disc(g, x + 32, 70, 11, TINT[i]);
    label(g, n > 1 ? q.name : 'Strokes', x + 52, 71, 30, text, 'left', 700);
    label(g, toPar(total(s, q)), x + 22, 112, 30, on ? 'rgba(12,31,24,.7)' : DIM, 'left', 600);
    big(g, String(q.strokes), x + wide - 24, 92, 64, text, 'right');
  });
  if (!aiming) return;
  // Bottom: the club, the meter and the ground the ball lies on.
  const y = 856, x = 372, bx = 720, bw = 560, bh = 46, by = y + 30, at = v => bx + (v / 1.2) * bw;
  pill(g, x, y, 1176, 106);
  big(g, CLUBS[s.club].name.toUpperCase(), x + 34, y + 42, 46, '#fff', 'left');
  label(g, `${Math.round((s.club === 3 ? s.range : reach(s.club, Math.min(s.top, 1))) * YARD)} yd`, x + 34, y + 84, 28, DIM, 'left', 600);
  rr(g, bx, by, bw, bh, 12);
  g.fillStyle = 'rgba(0,0,0,.5)';
  g.fill();
  g.save();
  rr(g, bx, by, bw, bh, 12);
  g.clip();
  // Past full: the red end, where a shot sprays.
  g.fillStyle = 'rgba(255,70,70,.42)';
  g.fillRect(at(1), by, bw, bh);
  if (s.phase === 'power') {
    const paintIt = g.createLinearGradient(bx, 0, bx + bw, 0);
    paintIt.addColorStop(0, '#59d96b');
    paintIt.addColorStop(0.62, '#d8f04a');
    paintIt.addColorStop(0.83, '#ffc53d');
    paintIt.addColorStop(1, '#ff4d4d');
    g.fillStyle = paintIt;
    g.fillRect(bx, by, at(s.meter) - bx, bh);
    g.fillStyle = '#fff';
    g.fillRect(at(s.meter) - 3, by, 6, bh);
  }
  // What this ground does not allow.
  if (s.top < 1.2) {
    g.fillStyle = 'rgba(10,20,16,.82)';
    g.fillRect(at(s.top), by, bw, bh);
    g.strokeStyle = 'rgba(255,255,255,.22)';
    g.lineWidth = 3;
    g.beginPath();
    for (let k = at(s.top) - bh; k < bx + bw; k += 16) { g.moveTo(k, by + bh); g.lineTo(k + bh, by); }
    g.stroke();
  }
  g.fillStyle = 'rgba(255,255,255,.3)';
  for (const v of [0.25, 0.5, 0.75, 1]) if (v < s.top) g.fillRect(at(v) - 1.5, by, 3, bh);
  g.restore();
  // The mark: stop the meter here to reach the pin.
  const mark = s.guide?.mark ?? 9, can = mark <= s.top, mx = at(Math.min(mark, s.top));
  g.globalAlpha = can ? 1 : 0.45;
  g.fillStyle = '#fff';
  g.fillRect(mx - 2, by - 26, 4, can ? bh + 26 : 26);
  g.fillStyle = '#ff4d5a';
  g.beginPath();
  g.moveTo(mx + 2, by - 27);
  g.lineTo(mx + 24, by - 19);
  g.lineTo(mx + 2, by - 11);
  g.closePath();
  g.fill();
  g.globalAlpha = 1;
  label(g, LIE[p.lie], x + 1176 - 34, y + 54, 34, p.lie === 'sand' ? '#ffe08a' : p.lie === 'rough' ? '#b9f0a0' : '#fff', 'right', 700);
}
function card(g, s) {
  const n = s.course.length, rows = s.players.length, k = ease.out(clamp(s.phaseT / 0.4, 0, 1));
  const col = n <= 3 ? 150 : n <= 6 ? 124 : 104, nameW = 210, sumW = 290;
  const wide = nameW + n * col + sumW + 96, tall = 300 + rows * 92, x0 = W / 2 - wide / 2, y0 = (H - 110) / 2 - tall / 2 + (1 - k) * 40;
  g.save();
  g.globalAlpha = k;
  g.fillStyle = 'rgba(4,16,12,.5)';
  g.fillRect(0, 0, W, H);
  rr(g, x0, y0, wide, tall, 36);
  g.fillStyle = 'rgba(8,26,20,.94)';
  g.fill();
  big(g, s.n + 1 >= n ? 'FINAL SCORE' : 'SCORECARD', x0 + 48, y0 + 72, 62, '#fff', 'left');
  const cx = i => x0 + 48 + nameW + i * col + col / 2, tx = x0 + wide - 48;
  let y = y0 + 150;
  label(g, 'Hole', x0 + 48, y, 30, DIM, 'left', 600);
  for (let i = 0; i < n; i++) label(g, String(i + 1), cx(i), y, 32, i === s.n ? '#fff' : DIM, 'center', 700);
  label(g, 'Total', tx, y, 30, DIM, 'right', 600);
  y += 62;
  label(g, 'Par', x0 + 48, y, 30, DIM, 'left', 600);
  for (let i = 0; i < n; i++) label(g, String(HOLES[s.course[i]].par), cx(i), y, 32, DIM, 'center', 600);
  label(g, String(s.course.reduce((sum, h) => sum + HOLES[h].par, 0)), tx, y, 32, DIM, 'right', 600);
  g.fillStyle = 'rgba(255,255,255,.16)';
  g.fillRect(x0 + 48, y + 34, wide - 96, 2);
  s.players.forEach((p, r) => {
    y = y0 + 300 + r * 92;
    disc(g, x0 + 62, y, 13, TINT[r]);
    label(g, p.name, x0 + 90, y + 1, 38, '#fff', 'left', 700);
    p.card.forEach((strokes, i) => {
      const d = strokes - HOLES[s.course[i]].par;
      // Under par is ringed and over par is boxed, as on a paper card.
      g.lineWidth = 3;
      if (d < 0) { g.strokeStyle = '#d6ff8f'; g.beginPath(); g.arc(cx(i), y, 30, 0, TAU); g.stroke(); }
      if (d > 0) { g.strokeStyle = 'rgba(255,150,130,.9)'; rr(g, cx(i) - 28, y - 28, 56, 56, 8); g.stroke(); }
      label(g, String(strokes), cx(i), y + 2, 40, '#fff', 'center', 700);
    });
    const sum = total(s, p);
    big(g, toPar(sum), tx, y + 2, 58, sum < 0 ? '#d6ff8f' : sum > 0 ? '#ffb3a3' : '#fff', 'right');
    label(g, String(p.card.reduce((a, b) => a + b, 0)), tx - 150, y + 2, 34, DIM, 'right', 600);
  });
  g.restore();
}

export function draw(g, s, view) {
  const doc = g.canvas.ownerDocument, hole = HOLES[s.hole], art = artOf(doc, s.hole);
  const p = s.players[s.turn], b = s.ball, t = view.t, solo = s.players.length === 1;
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { hole: -1, u: 0, at: 0, trail: [], shot: -1, close: false, left: -1 }));
  const aiming = s.phase === 'aim' || s.phase === 'power';

  // The camera: the whole hole, or the green when the ball is near the pin.
  // A long shot that comes down by the pin is followed in, once.
  const seen = (q, mx, my) => Math.abs(q.x - hole.pin.x) < mx && Math.abs(q.y - hole.pin.y) < my;
  if (aiming || s.phase === 'rest') m.close = seen(p, 262, 112);
  else if (s.phase === 'fly') {
    if (m.close && !seen(b, 296, 150)) { m.close = false; m.left = s.shot; }
    else if (!m.close && m.left !== s.shot && b.z < 24 && s.phaseT > 0.5 && seen(b, 232, 96)) m.close = true;
  } else if (s.phase === 'holed') m.close = !s.call || s.call.text !== 'Pick up' ? true : m.close;
  else if (s.phase !== 'splash') m.close = false;
  // A new hole, or a jump in time: the camera is there at once.
  if (m.hole !== s.hole || Math.abs(s.t - m.at) > 0.5) { m.hole = s.hole; m.u = m.close ? 1 : 0; m.trail = []; }
  m.at = s.t;
  m.u = clamp(m.u + (m.close ? 1 : -1) * view.dt / 0.75, 0, 1);
  const e = ease.inOut(m.u), cam = { x: lerp(art.wide.x, art.near.x, e), y: lerp(art.wide.y, art.near.y, e), z: Math.exp(lerp(Math.log(art.wide.z), Math.log(NEAR), e)) };
  const X = x => (x - cam.x) * cam.z, Y = y => (y - cam.y) * cam.z;
  if (e > 0 && e < 1) { g.fillStyle = '#3f8a47'; g.fillRect(0, 0, W, H); }
  if (e < 1) g.drawImage(art.far, X(art.wide.x), Y(art.wide.y), W * cam.z / art.wide.z, H * cam.z / art.wide.z);
  if (e > 0) {
    g.globalAlpha = e >= 1 ? 1 : clamp((e - 0.3) / 0.6, 0, 1);
    g.drawImage(art.close, X(art.near.x), Y(art.near.y), W * cam.z / NEAR, H * cam.z / NEAR);
    g.globalAlpha = 1;
  }
  g.drawImage((light ??= paintLight(doc)), 0, 0);
  // Dust and rings lie on the ground, so they move with it when the camera does.
  if (m.cam && (m.cam.x !== cam.x || m.cam.y !== cam.y || m.cam.z !== cam.z)) {
    for (const q of view.fx.list || []) {
      if (!q.ground) continue;
      q.x = (q.x / m.cam.z + m.cam.x - cam.x) * cam.z;
      q.y = (q.y / m.cam.z + m.cam.y - cam.y) * cam.z;
    }
  }
  m.cam = cam;

  // Light on the water, coming and going.
  g.lineCap = 'round';
  for (const k of art.glints) {
    const a = Math.sin(t * k.pace + k.at);
    if (a <= 0) continue;
    const x = X(k.x) + Math.sin(t * 0.4 + k.at) * 6, y = Y(k.y);
    if (x < -40 || x > W + 40 || y < -20 || y > H + 20) continue;
    line(g, x - k.wide * cam.z * a, y, x + k.wide * cam.z * a, y, `rgba(255,255,255,${0.75 * a * a})`, 3);
  }
  // Small arrows that run down the slope of the green. A steeper green runs faster.
  if (e > 0.6) {
    const lean = Math.hypot(hole.slope.x, hole.slope.y), a = Math.atan2(hole.slope.y, hole.slope.x);
    if (lean > 0.2) {
      for (const k of art.arrows) {
        const f = (t * (0.12 + lean * 0.05) + k.at) % 1, at = (f - 0.5) * 22;
        g.globalAlpha = (0.2 + Math.sin(f * Math.PI) * 0.65) * (e - 0.6) / 0.4;
        g.save();
        g.translate(X(k.x + Math.cos(a) * at), Y(k.y + Math.sin(a) * at));
        g.rotate(a);
        for (const [grow, color] of [[2.5, 'rgba(20,90,40,.55)'], [0, '#ffffff']]) {
          g.fillStyle = color;
          g.beginPath();
          g.moveTo(15 + grow * 1.6, 0);
          g.lineTo(1 - grow, -9 - grow);
          g.lineTo(1 - grow, -3.2 - grow);
          g.lineTo(-14 - grow, -3.2 - grow);
          g.lineTo(-14 - grow, 3.2 + grow);
          g.lineTo(1 - grow, 3.2 + grow);
          g.lineTo(1 - grow, 9 + grow);
          g.closePath();
          g.fill();
        }
        g.restore();
      }
      g.globalAlpha = 1;
    }
  }

  // The flag. It flies the way the wind blows.
  const px = X(hole.pin.x), py = Y(hole.pin.y), tall = 52 + 20 * cam.z, side = s.wind.mph > 0 && s.wind.x < 0 ? -1 : 1, blow = 0.5 + s.wind.mph * 0.12;
  line(g, px, py, px + tall * 0.34, py + tall * 0.2, 'rgba(6,30,22,.3)', 4);
  line(g, px, py, px, py - tall, '#f4f7f5', 4 + cam.z * 0.6);
  g.fillStyle = '#ff4d5a';
  g.beginPath();
  g.moveTo(px, py - tall);
  for (let i = 1; i <= 6; i++) g.lineTo(px + side * (i / 6) * tall * 0.52, py - tall + Math.sin(t * (3 + blow * 2) - i * 0.9) * (i / 6) * tall * 0.05 * (1 + blow) + (i / 6) * tall * 0.15);
  for (let i = 6; i >= 1; i--) g.lineTo(px + side * (i / 6) * tall * 0.52, py - tall * 0.66 + Math.sin(t * (3 + blow * 2) - i * 0.9 + 0.5) * (i / 6) * tall * 0.05 * (1 + blow) - (i / 6) * tall * 0.13);
  g.lineTo(px, py - tall * 0.66);
  g.closePath();
  g.fill();
  disc(g, px, py - tall, 4 + cam.z * 0.5, '#ffd166');

  const ballR = 7.2 + 1.3 * cam.z;
  // The aim line: dots to where a full shot lands, then on to where it stops.
  if (aiming && s.guide) {
    const gd = s.guide, from = [X(p.x), Y(p.y)], mid = gd.land ? [X(gd.land.x), Y(gd.land.y)] : null, end = [X(gd.x), Y(gd.y)];
    const dots = (a, c, gap, r, skip) => {
      const d = Math.hypot(c[0] - a[0], c[1] - a[1]), n = Math.floor(d / gap), march = (t * 34) % gap;
      for (const [grow, color] of [[2.5, 'rgba(6,34,24,.6)'], [0, '#ffffff']]) {
        g.fillStyle = color;
        g.beginPath();
        for (let i = 0; i <= n; i++) {
          const at = i * gap + march;
          if (at < skip || at > d - 8) continue;
          const x = lerp(a[0], c[0], at / d), y = lerp(a[1], c[1], at / d);
          g.moveTo(x + r + grow, y);
          g.arc(x, y, r + grow, 0, TAU);
        }
        g.fill();
      }
    };
    dots(from, mid || end, 30, 5, ballR + 14);
    if (mid) {
      dots(mid, end, 22, 3.2, 22);
      for (const [wide, color] of [[9, 'rgba(6,34,24,.6)'], [4.5, '#ffffff']]) {
        g.strokeStyle = color;
        g.lineWidth = wide;
        g.beginPath();
        g.ellipse(mid[0], mid[1], 20, 15, 0, 0, TAU);
        g.stroke();
      }
    }
    disc(g, end[0], end[1], 9.5, 'rgba(6,34,24,.6)');
    disc(g, end[0], end[1], 7, gd.lie === 'water' ? '#6fd0ff' : gd.lie === 'sand' ? '#ffe08a' : '#ffffff');
    // While the meter runs, a ring slides out to where the ball would stop.
    if (s.phase === 'power') {
      const d = (s.club === 3 ? s.range * s.meter : reach(s.club, s.meter, 'green')) * cam.z, x = from[0] + Math.cos(s.aim) * d, y = from[1] + Math.sin(s.aim) * d;
      g.lineWidth = 6;
      g.strokeStyle = 'rgba(6,34,24,.7)';
      g.beginPath();
      g.arc(x, y, 19, 0, TAU);
      g.stroke();
      g.strokeStyle = s.meter > 1 ? '#ff5d5d' : '#ffe14a';
      g.lineWidth = 5;
      g.beginPath();
      g.arc(x, y, 16, 0, TAU);
      g.stroke();
    }
  }

  // The balls of the players who are waiting.
  s.players.forEach((q, i) => {
    if (i === s.turn || q.done || q.lie === 'tee') return;
    shadow(g, X(q.x) + 3, Y(q.y) + 3, ballR * 0.9, ballR * 0.6, 0.25);
    ballAt(g, X(q.x), Y(q.y), ballR * 0.82, TINT[i]);
  });

  for (const ev of view.events) {
    const x = X(ev.x ?? 0), y = Y(ev.y ?? 0);
    if (ev.type === 'hit') {
      const sand = ev.lie === 'sand', n = ev.club === 3 ? 0 : sand ? 26 : 8 + Math.round(ev.power * 10);
      view.fx.burst(x, y, n, { ground: true, speed: 260 + ev.power * 200, angle: s.aim, spread: 1.5, life: 0.5, size: sand ? 9 : 7, colors: sand ? ['#f3e3ac', '#d3bd80', '#fff5d0'] : ['#7fd46a', '#4f9f4f', '#c9f29a'], grav: 500, drag: 2 });
      if (ev.club !== 3) view.shake(ev.power > 1 ? 12 : 3 + ev.power * 5);
    } else if (ev.type === 'bounce' || ev.type === 'land') {
      view.fx.add({ x, y, ground: true, shape: 'ring', size: 26, life: 0.4, color: 'rgba(255,255,255,.85)', shrink: false });
      view.fx.burst(x, y, 5, { ground: true, speed: 120, life: 0.35, size: 6, colors: ev.on === 'rough' ? ['#3f8a47', '#7fd46a'] : ['#c9f29a', '#ffffff'], angle: -Math.PI / 2, spread: 2.6, grav: 420 });
    } else if (ev.type === 'sand') {
      view.fx.burst(x, y, 30, { ground: true, speed: 240, life: 0.6, size: 10, colors: ['#f3e3ac', '#d3bd80', '#fff5d0'], angle: -Math.PI / 2, spread: 2.8, grav: 620, drag: 1.5 });
      view.shake(5);
    } else if (ev.type === 'splash') {
      view.fx.burst(x, y, 34, { ground: true, speed: 420, life: 0.8, size: 9, colors: ['#ffffff', '#bfe9ff', '#74cbee'], angle: -Math.PI / 2, spread: 1.9, grav: 900 });
      for (const [size, life] of [[46, 0.6], [80, 0.9], [118, 1.2]]) view.fx.add({ x, y, ground: true, shape: 'ring', size, life, color: 'rgba(255,255,255,.9)', shrink: false });
      view.shake(8);
    } else if (ev.type === 'tree') {
      view.fx.burst(x, y - (ev.z || 0) * cam.z * 0.8, 16, { speed: 220, life: 0.7, size: 9, colors: ['#2f8a49', '#4daa59', '#7ccb6c'], shape: 'chip', spin: 8, grav: 300, drag: 2 });
      view.shake(6);
    } else if (ev.type === 'lip') {
      view.fx.add({ x, y, ground: true, shape: 'ring', size: 40, life: 0.35, color: '#ffffff', shrink: false });
    } else if (ev.type === 'cup') {
      view.fx.add({ x, y, ground: true, shape: 'ring', size: 90, life: 0.5, color: '#ffe14a', shrink: false });
      view.fx.burst(x, y, 22, { ground: true, speed: 380, life: 0.6, size: 8, colors: ['#ffffff', '#ffe14a', TINT[ev.who]], shape: 'streak', drag: 3 });
      view.shake(7);
      // Birdie or better: paper from the sky.
      if (ev.under && !view.demo) for (let i = 0; i < 110; i++) view.fx.add({ x: Math.random() * W, y: -20 - Math.random() * 260, vx: (Math.random() - 0.5) * 140, vy: 260 + Math.random() * 280, life: 2.8, size: 15, color: CONFETTI[i % CONFETTI.length], shape: 'chip', spin: (Math.random() - 0.5) * 12, grav: 120, fade: false, shrink: false });
    }
  }

  // The golfer: beside the ball to aim, and gone soon after the hit.
  const since = s.t - s.hitAt, size = 1.25 + cam.z * 0.12;
  if (aiming) golfer(g, X(p.x), Y(p.y), s.aim, TINT[s.turn], size, s.phase === 'power' ? clamp(s.meter, 0, 1.2) * 2.2 : 0, clamp(s.phaseT / 0.25 + (s.phase === 'power' ? 1 : 0), 0, 1));
  else if (s.last && since < 1.1 && (s.phase === 'fly' || s.phase === 'rest' || s.phase === 'splash')) golfer(g, X(s.last.x), Y(s.last.y), s.aim, TINT[s.turn], size, lerp(s.last.power * 2.2, -2.4, ease.out(clamp(since / 0.16, 0, 1))), clamp((1.1 - since) / 0.3, 0, 1));

  // The ball: its shadow stays on the ground, so the gap between them is its height.
  const hidden = s.phase === 'intro' || s.phase === 'card' || s.phase === 'over' || (s.phase === 'holed' && far(b, hole.pin) < 1) || (s.phase === 'splash' && s.phaseT > 0.05);
  if (m.shot !== s.shot) { m.shot = s.shot; m.trail = []; }
  m.trail.push(s.phase === 'fly' ? [b.x, b.y, b.z] : null);
  if (m.trail.length > 30) m.trail.shift();
  if (!hidden) {
    const lift = b.z * cam.z, bx = X(b.x), by = Y(b.y) - lift * 0.8, r = ballR * (1 + b.z / 110);
    shadow(g, X(b.x) + 3 + lift * 0.2, Y(b.y) + 3 + lift * 0.12, r * clamp(1 - b.z / 260, 0.6, 1), r * 0.68 * clamp(1 - b.z / 260, 0.6, 1), clamp(0.36 - b.z / 400, 0.16, 0.36));
    for (let i = 1; i < m.trail.length; i++) {
      const a = m.trail[i - 1], c = m.trail[i];
      if (!a || !c) continue;
      const k = i / m.trail.length;
      line(g, X(a[0]), Y(a[1]) - a[2] * cam.z * 0.8, X(c[0]), Y(c[1]) - c[2] * cam.z * 0.8, `rgba(255,255,255,${k * 0.75})`, r * 1.7 * k);
    }
    // A ball in the air catches the light, so it is easy to follow.
    if (b.z > 2) {
      g.save();
      g.globalCompositeOperation = 'lighter';
      glow(g, bx, by, r * 3.4, '#ffffff', 0.5);
      g.restore();
    }
    ballAt(g, bx, by, r, !solo && !b.air && (aiming || s.phase === 'rest') ? TINT[s.turn] : null);
  }
  view.fx.draw(g);
  if (view.demo) return;

  // What just happened: Birdie, Water.
  if (s.call && s.t - s.call.at < 2.2 && s.phase !== 'card' && s.phase !== 'over') {
    const k = (s.t - s.call.at) / 2.2, pop = ease.back(clamp(k * 7, 0, 1)), text = s.call.text.toUpperCase();
    g.save();
    g.globalAlpha = k > 0.82 ? (1 - k) / 0.18 : 1;
    g.translate(W / 2, 318);
    g.scale(pop, pop);
    g.font = `400 104px "Anton", "Geist", sans-serif`;
    const wide = g.measureText(text).width + 150;
    rr(g, -wide / 2, -80, wide, 160, 80);
    g.fillStyle = s.call.tone === 'good' ? 'rgba(255,225,74,.96)' : s.call.tone === 'bad' ? 'rgba(12,30,44,.92)' : 'rgba(255,255,255,.95)';
    g.fill();
    big(g, text, 0, 6, 104, s.call.tone === 'bad' ? '#fff' : '#0c1f18');
    g.restore();
  }
  if (s.phase === 'over') return;
  if (s.phase === 'card') {
    card(g, s);
    return legend(g, [['ok', s.n + 1 >= s.course.length ? 'Finish' : 'Next hole']]);
  }
  board(g, s, hole);
  if (s.phase === 'intro') {
    const k = clamp(s.phaseT / 2.4, 0, 1), show = ease.out(clamp(k * 5, 0, 1)) * clamp((1 - k) * 6, 0, 1);
    g.save();
    g.globalAlpha = show;
    g.fillStyle = 'rgba(6,24,18,.62)';
    g.fillRect(0, 392, W, 300);
    big(g, `HOLE ${s.n + 1}`, W / 2 - (1 - show) * 60, 500, 170);
    label(g, `Par ${s.par}     ${Math.round(hole.length * YARD)} yd`, W / 2 + (1 - show) * 60, 628, 46, '#d6ff8f', 'center', 600);
    g.restore();
  }
  if (!solo && aiming && s.phaseT < 1.4 && s.phase === 'aim') {
    const k = clamp(s.phaseT / 1.4, 0, 1);
    g.save();
    g.globalAlpha = clamp((1 - k) * 4, 0, 1);
    pill(g, W / 2 - 130, 170, 260, 84, TINT[s.turn]);
    big(g, p.name, W / 2, 215, 56, '#0c1f18');
    g.restore();
  }
  legend(g, s.phase === 'power' ? [['ok', 'Hit']] : s.phase === 'aim' ? [['left right', 'Aim'], ['up down', 'Club'], ['ok', 'Swing']] : [['back', 'Pause']]);
}

export default {
  id: 'golf',
  name: 'Golf',
  tagline: 'Aim, pick a club, stop the meter',
  options: [
    { key: 'players', label: 'Players', values: ['1', '2', '3', '4'], start: 0 },
    { key: 'holes', label: 'Holes', values: ['3', '6', '9'], start: 0 },
  ],
  create, step, draw,
  bot: makeBot(0.6),
  lowWins: true,
  bestLabel: n => (n < 0 ? `Best  ${-n} under` : n === 0 ? 'Best  level' : `Best  ${n} over`),
  peek: s => ({
    hole: s.n + 1, of: s.course.length, course: s.hole + 1, par: s.par, turn: s.turn, phase: s.phase,
    strokes: s.players.map(p => p.strokes), totals: s.players.map(p => total(s, p)), cards: s.players.map(p => [...p.card]),
    club: CLUBS[s.club].name, aim: +s.aim.toFixed(4), meter: +s.meter.toFixed(4), lie: s.players[s.turn].lie, wind: s.wind.mph,
    ball: { x: +s.ball.x.toFixed(2), y: +s.ball.y.toFixed(2), z: +s.ball.z.toFixed(2) }, over: s.over,
  }),
};
