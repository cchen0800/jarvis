// Golf, played with taps.
//
// One hole at a time, seen from behind the ball, with a small map of the
// whole hole from above. Players take turns, one shot each, with one
// remote. A shot has three parts:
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
import { Builder, makeMesh, lathe, extrude, rgb, blend, shade, add, sub, mulS, cross, norm, mix3 } from './world.js';
import { three, human, glide, spring } from './body.js';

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
// The hole is a real place now (world.js): ground with hills, water that
// reflects the sky, a wood round the edge, a golfer who swings, and a camera
// behind the ball. The rules above still count in flat board units. `S`
// turns a board unit into metres, and the ground's height is added on top,
// so the hills belong to the picture and never to the rules.
const S = 0.25;
// The old close view of the green. The small map still uses it for putts.
const NEAR = 3.2;
const TINT = ['#ff6b5e', '#45c4f2', '#ffd166', '#c79bff'];
const INK = 'rgba(7,24,18,.68)', DIM = 'rgba(255,255,255,.66)';
const WOOD = [
  ['#1f6a3c', '#2f8a49', '#4daa59', '#7ccb6c'],
  ['#17523a', '#226c48', '#34875a', '#57a56c'],
  ['#3a8a3e', '#57a94a', '#7cc65a', '#a8e07a'],
  ['#c8668c', '#e58aa9', '#f6b3c8', '#ffd9e4'],
];
// Late afternoon: a low warm sun from the left, long shadows, a little haze.
const DUSK = {
  sun: [-0.42, 0.4, -0.7], sunColor: '#ffdcae', sunPower: 3, sky: ['#2569d0', '#bfdcf4', '#2f5a3a'], clouds: 0.42,
  fog: 0.0016, fogColor: '#cfe1ec', bloom: 0.5, exposure: 1, vignette: 0.5, far: 1900,
};
const KIND = { rough: 0, fairway: 1, green: 2, sand: 3, water: 4, tee: 5 };
// How high the water stands, and where the small map sits on the board.
const WATER = -0.6;
const MAP = { x: 48, y: 196, w: 404, h: 227 }, MK = MAP.w / W;
// How far in front of the golfer's feet the ball lies, by club.
const STAND = [1.12, 0.98, 0.9, 0.78];
const UP3 = [0, 1, 0];
const smooth = v => v * v * (3 - 2 * v);
const mem = new WeakMap(), lands = new Map(), gone = [];

// Shapes every hole shares: a tuft of leaves, a pine's skirt, a trunk that
// is wide at the root, a far hill, and the arrow that runs down a green.
const BLOB = lathe([[0, 0], [0.6, 0.1], [0.98, 0.42], [0.88, 0.7], [0.5, 0.94], [0, 1]], 7);
const PINE = lathe([[0, 0], [1, 0.02], [0.45, 0.55], [0, 1]], 7);
const TRUNK = lathe([[2.2, 0], [1.2, 0.07], [1, 0.3], [0.75, 1]], 6);
const DOME = lathe([[1, 0], [0.93, 0.25], [0.72, 0.6], [0.38, 0.9], [0, 1]], 12);
const ARROW = extrude([[0.42, 0], [0, -0.26], [0, -0.09], [-0.42, -0.09], [-0.42, 0.09], [0, 0.09], [0, 0.26]], 0.02);

// The lines of the ground's grid: 60 cm apart round the green, where
// the camera comes close, and `wide` apart everywhere else.
function rows(lo, hi, mid, wide) {
  const out = [lo];
  for (let x = lo; x < hi - 0.01;) {
    const k = clamp((Math.abs(x - mid) - 24) / 20, 0, 1);
    x = Math.min(hi, x + lerp(0.6, wide, smooth(k)));
    out.push(x);
  }
  return Float32Array.from(out);
}
// Softens a grid of numbers: each one becomes the mean of those `r` cells round it, twice.
function blur(a, nx, nz, r) {
  const b = new Float32Array(a.length), span = 2 * r + 1;
  for (let pass = 0; pass < 2; pass++) {
    for (let j = 0; j < nz; j++) {
      const o = j * nx;
      let sum = 0;
      for (let i = -r; i <= r; i++) sum += a[o + clamp(i, 0, nx - 1)];
      for (let i = 0; i < nx; i++) { b[o + i] = sum / span; sum += a[o + Math.min(nx - 1, i + r + 1)] - a[o + Math.max(0, i - r)]; }
    }
    for (let i = 0; i < nx; i++) {
      let sum = 0;
      for (let j = -r; j <= r; j++) sum += b[clamp(j, 0, nz - 1) * nx + i];
      for (let j = 0; j < nz; j++) { a[j * nx + i] = sum / span; sum += b[Math.min(nz - 1, j + r + 1) * nx + i] - b[Math.max(0, j - r) * nx + i]; }
    }
  }
  return a;
}
// The last grid line at or before `v`.
function cell(a, v) {
  let lo = 0, hi = a.length - 2;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (a[mid] <= v) lo = mid; else hi = mid - 1;
  }
  return lo;
}
// How high the ground is at a place, in metres.
function high(L, x, z) {
  const { xs, zs, H, nx } = L, i = cell(xs, x), j = cell(zs, z);
  const u = clamp((x - xs[i]) / (xs[i + 1] - xs[i]), 0, 1), v = clamp((z - zs[j]) / (zs[j + 1] - zs[j]), 0, 1), o = j * nx + i;
  return lerp(lerp(H[o], H[o + 1], u), lerp(H[o + nx], H[o + nx + 1], u), v);
}
// Puts the pen flat on the ground at a place, so a mark lies along the slope.
function lay(sc, L, x, z, lift = 0.04) {
  const e = 0.6, n = norm([high(L, x - e, z) - high(L, x + e, z), 2 * e, high(L, x, z - e) - high(L, x, z + e)]), ax = norm(cross(n, [0, 0, 1]));
  return sc.push().frame([x, high(L, x, z) + lift, z], ax, n, cross(ax, n));
}

// The ground of one hole as a single shape. The rules say what kind of
// ground each spot is. The picture adds what the rules do not have: hills
// in the long grass, a gentle roll on the fairway, a green that really
// leans the way its putts break, bunkers and ponds that are dug in, and a
// rise at the edge for the wood to stand on.
function makeGround(hole, index) {
  const dice = { seed: 500 + index * 131 }, w = hole.w * S, h = hole.h * S, M = 46, e = hole.edge * S;
  const px = hole.pin.x * S, pz = hole.pin.y * S, wide = clamp(w / 190, 1.4, 2.1);
  const xs = rows(-M, w + M, px, wide), zs = rows(-M, h + M, pz, wide), nx = xs.length, nz = zs.length, n = nx * nz;
  const type = new Uint8Array(n);
  for (let j = 0, o = 0; j < nz; j++) for (let i = 0; i < nx; i++, o++) {
    const x = xs[i] / S, y = zs[j] / S;
    if (x > 0 && x < hole.w && y > 0 && y < hole.h) type[o] = KIND[surfaceAt(hole, x, y)];
  }
  const mask = (is, r) => { const a = new Float32Array(n); for (let o = 0; o < n; o++) a[o] = is(type[o]) ? 1 : 0; return blur(a, nx, nz, r); };
  const play = mask(k => k !== 0, 3), wet = mask(k => k === 4, 2), pit = mask(k => k === 3, 1), lawn = mask(k => k === 2, 3);
  // The same again with soft edges only one cell wide, to paint with: a hard edge would show the grid.
  const mown = mask(k => k === 1 || k === 5, 1), putt = mask(k => k === 2, 1), edge = v => smooth(clamp((v - 0.3) / 0.4, 0, 1));
  const ph = Array.from({ length: 6 }, () => rnd(dice) * TAU), H = new Float32Array(n);
  for (let j = 0, o = 0; j < nz; j++) for (let i = 0; i < nx; i++, o++) {
    const x = xs[i], z = zs[j], out = Math.max(e - x, x - (w - e), e - z, z - (h - e));
    const hill = (1.1 * Math.sin(x * 0.045 + ph[0]) * Math.cos(z * 0.038 + ph[1]) + 0.8 * Math.sin(x * 0.021 + z * 0.027 + ph[2]) + 0.45 * Math.sin(z * 0.083 - x * 0.06 + ph[3])) * (1 - smooth(clamp((out - 18) / 26, 0, 1)));
    const roll = 0.3 * Math.sin(x * 0.07 + ph[4]) * Math.cos(z * 0.06 + ph[5]);
    let y = hill * (1 - 0.9 * play[o]) + roll * play[o] + smooth(clamp((out + 6) / 50, 0, 1)) * 7.5;
    // The green is a tilted plate: it falls the way a putt is pulled.
    y = lerp(y, 0.4 - clamp(((x - px) * hole.slope.x + (z - pz) * hole.slope.y) * 0.005, -0.8, 0.8), smooth(lawn[o]));
    y -= smooth(pit[o]) * 0.5;
    H[o] = lerp(y, -1.3, smooth(wet[o]));
  }
  const tone = { rough: [rgb('#226228'), rgb('#3f8a36')], fringe: rgb('#3f8c3c'), fairway: rgb('#5cb24f'), green: rgb('#7ccc62'), sand: rgb('#ead9a4'), bed: rgb('#1f5f78'), bank: rgb('#b7a676') };
  const P = new Float32Array(n * 3), N = new Float32Array(n * 3), C = new Float32Array(n * 4), I = new Uint32Array((nx - 1) * (nz - 1) * 6);
  for (let j = 0, o = 0; j < nz; j++) for (let i = 0; i < nx; i++, o++) {
    const x = xs[i], z = zs[j], i0 = Math.max(0, i - 1), i1 = Math.min(nx - 1, i + 1), j0 = Math.max(0, j - 1), j1 = Math.min(nz - 1, j + 1);
    const nn = norm([-(H[j * nx + i1] - H[j * nx + i0]) / (xs[i1] - xs[i0]), 1, -(H[j1 * nx + i] - H[j0 * nx + i]) / (zs[j1] - zs[j0])]);
    P[o * 3] = x; P[o * 3 + 1] = H[o]; P[o * 3 + 2] = z;
    N[o * 3] = nn[0]; N[o * 3 + 1] = nn[1]; N[o * 3 + 2] = nn[2];
    const grit = 0.93 + rnd(dice) * 0.14, inside = x > e && x < w - e && z > e && z < h - e;
    // Long grass: light and dark patches, a mown edge beside the fairway, and darker under the wood.
    let c = blend(tone.rough[0], tone.rough[1], 0.5 + 0.5 * Math.sin(x * 0.09 + ph[1]) * Math.sin(z * 0.11 + ph[2]));
    c = blend(c, tone.fringe, smooth(clamp(play[o] * 2.2, 0, 1)));
    if (!inside) c = shade(c, 0.8);
    // Mown grass in stripes, every other one a little lighter.
    c = blend(c, shade(tone.fairway, Math.sin((x * 0.8 + z * 0.6) * Math.PI / 7) > 0 ? 1.08 : 0.93), edge(mown[o]));
    c = blend(c, shade(tone.green, Math.sin((x * 0.87 - z * 0.5) * Math.PI / 1.7) > 0 ? 1.06 : 0.95), edge(putt[o]));
    c = blend(c, tone.sand, edge(pit[o]));
    c = blend(c, tone.bank, smooth(clamp((wet[o] - 0.08) / 0.3, 0, 1)));
    c = blend(c, tone.bed, edge(wet[o]));
    C[o * 4] = c[0] * grit; C[o * 4 + 1] = c[1] * grit; C[o * 4 + 2] = c[2] * grit;
  }
  for (let j = 0, q = 0; j < nz - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const a = j * nx + i;
    I[q++] = a; I[q++] = a + nx; I[q++] = a + 1; I[q++] = a + 1; I[q++] = a + nx; I[q++] = a + nx + 1;
  }
  return { xs, zs, nx, nz, H, mesh: makeMesh(P, N, I, C), w, h, e, M };
}
function tree(b, x, y, z, R, kind, spin, rich) {
  const tone = WOOD[kind], tall = clamp(4.5 + R * 1.15, 7.5, 15);
  b.push().move(x, y - 0.25, z).turnY(spin);
  b.push().size(R * 0.1, tall * (kind === 1 ? 0.5 : 0.62), R * 0.1).mesh(TRUNK, kind === 3 ? '#5d4239' : '#4b3625').pop();
  if (kind === 1) {
    for (let k = 0; k < 3; k++) b.push().move(0, tall * (0.2 + 0.24 * k), 0).size(R * (0.78 - 0.2 * k), tall * (0.44 - 0.06 * k), R * (0.78 - 0.2 * k)).mesh(PINE, tone[k]).pop();
  } else {
    b.push().move(0, 3.1, 0).size(R * 0.8, tall - 3.1, R * 0.8).mesh(BLOB, tone[1]).pop();
    if (rich) for (let k = 0; k < 3; k++) {
      const a = (k * TAU) / 3;
      b.push().move(Math.cos(a) * R * 0.42, 3.4 + k * 0.7, Math.sin(a) * R * 0.42).size(R * 0.52, (tall - 3.6) * 0.66, R * 0.52).mesh(BLOB, tone[k === 1 ? 0 : 2]).pop();
    }
  }
  b.pop();
  return tall;
}
// Everything that stands on a hole and never moves, melted into one shape:
// its own trees, the wood round the edge, the far hills, the tee markers.
function makeWood(hole, index, L) {
  const b = new Builder(), dice = { seed: 900 + index * 57 }, { w, h, e, M } = L, trees = [];
  const plant = (x, z, R, t, rich) => {
    const y = high(L, x, z), tall = tree(b, x, y, z, R, t.kind, t.spin, rich);
    trees.push({ x, z, y, r: R * 0.82, top: tall });
  };
  for (const t of hole.trees) plant(t.x * S, t.y * S, t.r * S, t, true);
  // The wood: four rows, each a little further out and a little higher.
  const small = clamp(1.3 / hole.zoom, 0.6, 1);
  [[3, 10], [13, 12], [25, 15], [38, 18]].forEach(([out, gap], row) => {
    const x0 = e - out, x1 = w - e + out, z0 = e - out, z1 = h - e + out;
    const grow = (x, z) => plant(x + range(dice, -2.6, 2.6), z + range(dice, -2.6, 2.6), range(dice, 5, 8.4) * small, sprout(dice, 0, 0, 0), row < 1);
    for (let x = x0; x <= x1; x += gap) for (const z of [z0, z1]) grow(x, z);
    for (let z = z0 + gap; z < z1 - gap / 2; z += gap) for (const x of [x0, x1]) grow(x, z);
  });
  // Flat land past the wood, as far as the haze, and hills behind it.
  const F = 1500, deep = '#2a6a34';
  b.box(-M - F / 2, 5.5, h / 2, F, 4, h + 2 * M + 2 * F, deep);
  b.box(w + M + F / 2, 5.5, h / 2, F, 4, h + 2 * M + 2 * F, deep);
  b.box(w / 2, 5.5, -M - F / 2, w + 2 * M, 4, F, deep);
  b.box(w / 2, 5.5, h + M + F / 2, w + 2 * M, 4, F, deep);
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU + rnd(dice), far = Math.max(w, h) / 2 + range(dice, 330, 620), R = range(dice, 150, 300);
    b.push().move(w / 2 + Math.cos(a) * far, 6, h / 2 + Math.sin(a) * far).size(R, range(dice, 40, 95), R).mesh(DOME, i % 3 ? '#2b6a3e' : '#35704a').pop();
  }
  const c = Math.cos(hole.face), sn = Math.sin(hole.face);
  for (const side of [-1, 1]) {
    const x = (hole.tee.x + c * 8 - sn * side * 15) * S, z = (hole.tee.y + sn * 8 + c * side * 15) * S, y = high(L, x, z);
    b.ball(x, y + 0.07, z, 0.1, '#ffffff').ball(x, y + 0.14, z, 0.05, '#ffd166');
  }
  return { mesh: b.done(), trees };
}
// A hole's ground and wood are built once and kept. Two holes are kept at
// most. The ones let go are given back to the graphics card on the next frame.
function landOf(index) {
  let L = lands.get(index);
  if (L) return L;
  if (lands.size >= 2) {
    const old = lands.keys().next().value, was = lands.get(old);
    gone.push(was.mesh, was.wood);
    lands.delete(old);
  }
  const hole = HOLES[index], dice = { seed: 700 + index * 31 };
  L = makeGround(hole, index);
  Object.assign(L, { wood: null, trees: [], water: [], arrows: [], maps: null, wide: { x: 0, y: 0, z: hole.zoom }, near: { x: hole.pin.x - 960 / NEAR, y: hole.pin.y - 500 / NEAR, z: NEAR } });
  const made = makeWood(hole, index, L);
  L.wood = made.mesh;
  L.trees = made.trees;
  for (const { type, box } of hole.layers) if (type === 'water') L.water.push([(box[0] + box[2]) / 2 * S, (box[1] + box[3]) / 2 * S, (box[2] - box[0]) * S + 14, (box[3] - box[1]) * S + 14]);
  // Where the small arrows on the green start from.
  for (let x = hole.pin.x - 120; x <= hole.pin.x + 120; x += 30) {
    for (let y = hole.pin.y - 120; y <= hole.pin.y + 120; y += 30) {
      const ax = x + (Math.round((y - hole.pin.y) / 30) & 1 ? 15 : 0);
      if ([[0, 0], [9, 0], [-9, 0], [0, 9], [0, -9]].every(([dx, dy]) => surfaceAt(hole, ax + dx, y + dy) === 'green') && Math.hypot(ax - hole.pin.x, y - hole.pin.y) > 12) L.arrows.push({ x: ax, y, at: rnd(dice) });
    }
  }
  lands.set(index, L);
  return L;
}

// ---- the small map: the hole from above, as the old picture showed it
function trace(g, dots, grow = 0) {
  g.beginPath();
  for (const [x, y, r] of dots) {
    if (r + grow <= 0) continue;
    g.moveTo(x + r + grow, y);
    g.arc(x, y, r + grow, 0, TAU);
  }
}
function fill(g, dots, grow, color) {
  trace(g, dots, grow);
  g.fillStyle = color;
  g.fill();
}
// One still picture of a hole from above, as the camera `cam` sees it, at the size of the map.
function paintMap(doc, hole, cam) {
  const c = doc.createElement('canvas');
  c.width = MAP.w;
  c.height = MAP.h;
  const g = c.getContext('2d'), u = 1 / hole.zoom, k = cam.z * MK;
  g.fillStyle = '#3f8c45';
  g.fillRect(0, 0, MAP.w, MAP.h);
  g.setTransform(k, 0, 0, k, -cam.x * k, -cam.y * k);
  for (const { type, dots } of hole.layers) {
    if (type === 'fairway') { fill(g, dots, 4 * u, '#4f9f4f'); fill(g, dots, 0, '#6cc162'); }
    else if (type === 'green') { fill(g, dots, 3 * u, '#5fb257'); fill(g, dots, 0, '#9be37f'); }
    else if (type === 'sand') { fill(g, dots, 4 * u, '#a99357'); fill(g, dots, 0, '#f3e3ac'); }
    else if (type === 'water') { fill(g, dots, 5 * u, '#cdbd88'); fill(g, dots, 0, '#3f93c8'); }
    else if (type === 'tee') fill(g, dots, 0, '#9be37f');
  }
  disc(g, hole.pin.x, hole.pin.y, 4.4, '#143524');
  for (const t of hole.trees) {
    disc(g, t.x, t.y, t.r * 0.92, WOOD[t.kind][0]);
    disc(g, t.x - t.r * 0.12, t.y - t.r * 0.14, t.r * 0.6, WOOD[t.kind][2]);
  }
  // The wood round the edge.
  g.strokeStyle = '#1f5f38';
  g.lineWidth = hole.edge * 2;
  g.strokeRect(0, 0, hole.w, hole.h);
  return c;
}
function chart(g, s, hole, L, m, t, heading) {
  const p = s.players[s.turn], b = s.ball, cam = m.close ? L.near : L.wide, k = cam.z * MK;
  const X = x => MAP.x + (x - cam.x) * k, Y = y => MAP.y + (y - cam.y) * k, doc = g.canvas?.ownerDocument;
  if (doc && !L.maps) L.maps = { far: paintMap(doc, hole, L.wide), close: paintMap(doc, hole, L.near) };
  g.save();
  rr(g, MAP.x, MAP.y, MAP.w, MAP.h, 24);
  g.clip();
  if (L.maps) g.drawImage(m.close ? L.maps.close : L.maps.far, MAP.x, MAP.y);
  else { g.fillStyle = '#3f8c45'; g.fillRect(MAP.x, MAP.y, MAP.w, MAP.h); }
  const dot = (x, y, r, color) => { disc(g, x, y, r + 2, 'rgba(6,30,22,.7)'); disc(g, x, y, r, color); };
  // The flag.
  const fx = X(hole.pin.x), fy = Y(hole.pin.y);
  line(g, fx, fy, fx, fy - 20, '#ffffff', 3);
  g.fillStyle = '#ff4d5a';
  g.beginPath();
  g.moveTo(fx + 1, fy - 21);
  g.lineTo(fx + 15, fy - 15);
  g.lineTo(fx + 1, fy - 9);
  g.closePath();
  g.fill();
  if ((s.phase === 'aim' || s.phase === 'power') && s.guide) {
    // The aim line: to where a full shot lands, then on to where it stops.
    const gd = s.guide, from = [X(p.x), Y(p.y)], mid = gd.land ? [X(gd.land.x), Y(gd.land.y)] : null, end = [X(gd.x), Y(gd.y)], to = mid || end;
    g.setLineDash([7, 7]);
    g.lineDashOffset = -t * 24;
    line(g, from[0], from[1], to[0], to[1], 'rgba(6,30,22,.6)', 6);
    line(g, from[0], from[1], to[0], to[1], '#ffffff', 3);
    if (mid) line(g, mid[0], mid[1], end[0], end[1], 'rgba(255,255,255,.75)', 2);
    g.setLineDash([]);
    if (mid) {
      g.strokeStyle = '#ffffff';
      g.lineWidth = 2.5;
      g.beginPath();
      g.arc(mid[0], mid[1], 7, 0, TAU);
      g.stroke();
    }
    dot(end[0], end[1], 3.6, gd.lie === 'water' ? '#6fd0ff' : gd.lie === 'sand' ? '#ffe08a' : '#ffffff');
    if (s.phase === 'power') {
      const d = (s.club === 3 ? s.range * s.meter : reach(s.club, s.meter, 'green')) * k;
      g.strokeStyle = s.meter > 1 ? '#ff5d5d' : '#ffe14a';
      g.lineWidth = 3.5;
      g.beginPath();
      g.arc(from[0] + Math.cos(s.aim) * d, from[1] + Math.sin(s.aim) * d, 8, 0, TAU);
      g.stroke();
    }
  }
  s.players.forEach((q, i) => {
    if (i !== s.turn && !q.done && q.lie !== 'tee') dot(X(q.x), Y(q.y), 4, TINT[i]);
  });
  const hidden = s.phase === 'intro' || s.phase === 'card' || s.phase === 'over' || (s.phase === 'holed' && far(b, hole.pin) < 1) || (s.phase === 'splash' && s.phaseT > 0.05);
  if (!hidden) {
    // The way the camera looks, as a fan behind the ball's dot.
    const bx = X(b.x), by = Y(b.y);
    g.fillStyle = 'rgba(255,255,255,.28)';
    g.beginPath();
    g.moveTo(bx, by);
    g.arc(bx, by, 34, heading - 0.36, heading + 0.36);
    g.closePath();
    g.fill();
    if (b.z > 2) disc(g, bx + 2, by + 2, 3.5, 'rgba(6,30,22,.4)');
    dot(bx, by - b.z * k * 0.8, 4.6, s.players.length > 1 ? TINT[s.turn] : '#ffffff');
  }
  g.restore();
  rr(g, MAP.x, MAP.y, MAP.w, MAP.h, 24);
  g.strokeStyle = 'rgba(255,255,255,.4)';
  g.lineWidth = 2;
  g.stroke();
}

// ---- the golfer
// How the golfer stands for a place in the swing. `a` is 0 with the club at
// the ball, below 0 on the way back and above 0 on the way through. The
// golfer faces the ball (+z) and the target is on their left (+x).
function stance(a, putt, cheer, t) {
  const back = clamp(-a / 2.5, 0, 1), thru = clamp(a / 2.7, 0, 1), late = clamp((a - 0.9) / 1.4, 0, 1);
  const reach = Math.cos(a) * 0.48, hand = [Math.sin(a) * 0.48, 1.27 - reach * 0.821, 0.14 + reach * 0.571];
  // The hips slide toward the target and turn, the back foot comes up on its
  // toe, and the head stays down until the ball is gone.
  const o = putt
    ? { hip: [0, 0.88, 0], lean: 0.46, twist: a * 0.3, head: [0.5, 0], footL: [0.17, 0.07, 0], footR: [-0.17, 0.07, 0] }
    : { hip: [thru * 0.1 - back * 0.05, 0.86 - back * 0.02 + Math.sin(t * 1.7) * 0.004, 0], lean: lerp(0.42, 0.08, late), tilt: back * 0.05 - thru * 0.07, twist: a < 0 ? -back * 0.95 : thru * 1.3,
      head: [lerp(0.5, -0.08, late), late * 0.9], footL: [0.24, 0.07, 0], footR: [-0.24 + late * 0.05, 0.07 + late * 0.13, -late * 0.06], kneeR: [late * 0.9 - 0.12, 0.1, 1] };
  o.handL = [hand[0] + 0.02, hand[1] + 0.03, hand[2]];
  o.handR = [hand[0] - 0.02, hand[1] - 0.03, hand[2]];
  if (cheer > 0) {
    // The putt dropped: one fist in the air.
    o.handL = mix3(o.handL, [0.34, 2.02, 0.12], cheer);
    o.lean = lerp(o.lean, 0.02, cheer);
    o.head = [lerp(o.head[0], -0.25, cheer), o.head[1]];
  }
  return o;
}
const dressed = i => ({ shirt: TINT[i], pants: '#f1eee2', shoes: '#ffffff', hair: '#2b1d16', hat: 'cap', hatColor: '#ffffff' });

function pill(g, x, y, w, h, color = INK) {
  rr(g, x, y, w, h, Math.min(26, h / 2));
  g.fillStyle = color;
  g.fill();
}

function board(g, s, hole, heading) {
  const p = s.players[s.turn], aiming = s.phase === 'aim' || s.phase === 'power';
  // Top left: the hole.
  pill(g, 48, 40, 404, 136);
  big(g, `HOLE ${s.n + 1}`, 78, 92, 62, '#fff', 'left');
  label(g, `Par ${s.par}`, 424, 84, 36, '#d6ff8f', 'right', 700);
  label(g, `${Math.round(far(aiming ? p : s.ball, hole.pin) * YARD)} yd`, 78, 146, 34, '#fff', 'left', 700);
  label(g, 'to pin', 424, 146, 30, DIM, 'right', 500);
  // Top right: the wind, as an arrow that points where it blows as the
  // camera sees it: up is away from you, right is to your right.
  pill(g, 1540, 40, 332, 136);
  disc(g, 1612, 108, 48, 'rgba(255,255,255,.12)');
  g.save();
  g.translate(1612, 108);
  if (s.wind.mph > 0) {
    g.rotate(s.wind.a - heading - Math.PI / 2);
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
  const { sc, fx } = three(view), hole = HOLES[s.hole], L = landOf(s.hole);
  const p = s.players[s.turn], b = s.ball, t = view.t, dt = Math.min(view.dt || 1 / 60, 0.1), solo = s.players.length === 1;
  const aiming = s.phase === 'aim' || s.phase === 'power', since = s.t - s.hitAt;
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { hole: -1, at: -9, shot: -1, close: false, left: -1, eye: [0, 30, 0], tgt: [0, 0, 0], fov: 42, shade: [0, 0], sw: { x: 0, v: 0 }, flag: { x: 0, v: 0 }, cheer: [0], trail: [], arc: [], rings: [], marks: [], bp: null, from: null, sink: 0, roll: 0, fdir: [1, 0, 0], orbit: null, phase: '' }));
  // A spot of the board as a place in the world: across, up, and away.
  const at = (x, y, z = 0) => [x * S, high(L, x * S, y * S) + z * S, y * S];
  // A new hole, or a jump in time: nothing of the last moment is kept.
  const jump = m.hole !== s.hole || Math.abs(s.t - m.at) > 0.5;
  if (jump) Object.assign(m, { hole: s.hole, trail: [], arc: [], rings: [], marks: [], orbit: null, bp: null, from: null, sink: 0 });
  m.at = s.t;
  if (m.shot !== s.shot) { m.shot = s.shot; m.trail = []; m.sw.x = m.sw.v = 0; }
  // The small map shows the whole hole, or the green when the ball is near
  // the pin. A long shot that comes down by the pin is followed in, once.
  const seen = (q, mx, my) => Math.abs(q.x - hole.pin.x) < mx && Math.abs(q.y - hole.pin.y) < my;
  if (aiming || s.phase === 'rest') m.close = seen(p, 262, 112);
  else if (s.phase === 'fly') {
    if (m.close && !seen(b, 296, 150)) { m.close = false; m.left = s.shot; }
    else if (!m.close && m.left !== s.shot && b.z < 24 && s.phaseT > 0.5 && seen(b, 232, 96)) m.close = true;
  } else if (s.phase === 'holed') m.close = !s.call || s.call.text !== 'Pick up' ? true : m.close;
  else if (s.phase !== 'splash') m.close = false;

  // Where the ball is in the world. When it drops, the rules put it on the
  // pin at once, and the picture lets it roll the last step and fall in.
  const pin = at(hole.pin.x, hole.pin.y), sunk = s.phase === 'holed' && far(b, hole.pin) < 1, speed = Math.hypot(b.vx, b.vy);
  let bw = at(b.x, b.y, Math.max(b.z, 0));
  if (sunk) {
    m.from ??= m.bp || bw;
    m.sink = Math.min(1, m.sink + dt / 0.5);
    bw = mix3(m.from, pin, ease.out(clamp(m.sink * 1.8, 0, 1)));
    bw[1] -= clamp(m.sink * 2.4 - 1.1, 0, 1) * 0.6;
  } else { m.from = null; m.sink = 0; m.bp = bw; }
  if (s.phase === 'fly' && speed > 2) m.fdir = [b.vx / speed, 0, b.vy / speed];
  if (s.phase === 'fly' && !b.air) m.roll += (speed * S * dt) / 0.07;
  const hidden = s.phase === 'intro' || s.phase === 'card' || s.phase === 'over' || (sunk && m.sink >= 1) || (s.phase === 'splash' && s.phaseT > 0.05);

  // The camera. To aim it stands behind the ball and looks down the line, so
  // Left and Right swing the whole view. It chases a ball in the air from
  // behind and above, and it comes down low and close for a putt.
  const dir = [Math.cos(s.aim), 0, Math.sin(s.aim)], right = [-dir[2], 0, dir[0]], spot = at(p.x, p.y);
  const behind = (o, d, putt) => {
    const r = [-d[2], 0, d[0]], [back, up, side, ahead] = putt ? [6, 1.9, 0.4, 5] : [9, 2.6, 0.75, 9.5];
    const eye = [o[0] - d[0] * back + r[0] * side, 0, o[2] - d[2] * back + r[2] * side], to = [o[0] + d[0] * ahead, 0, o[2] + d[2] * ahead];
    eye[1] = Math.max(o[1] + up, high(L, eye[0], eye[2]) + 1.2);
    to[1] = Math.min(high(L, to[0], to[2]), o[1] + 0.6);
    return { eye, to };
  };
  const round = (far, up, pace) => {
    m.orbit ??= Math.atan2(m.eye[2] - pin[2], m.eye[0] - pin[0]);
    m.orbit += dt * pace;
    return { eye: [pin[0] + Math.cos(m.orbit) * far, pin[1] + up, pin[2] + Math.sin(m.orbit) * far], to: [pin[0], pin[1] + 0.9, pin[2]] };
  };
  let goal, pace = 5, follow = 9, snap = jump, fov = 42;
  if (s.phase === 'intro') {
    // A new hole: the camera comes down from high behind the tee.
    const k = ease.inOut(clamp(s.phaseT / (s.demo ? 1.2 : 2.4), 0, 1)), end = behind(spot, dir, false);
    goal = { eye: mix3([spot[0] - dir[0] * 62, spot[1] + 40, spot[2] - dir[2] * 62], end.eye, k), to: mix3(pin, end.to, k) };
    snap = true;
  } else if (aiming) {
    goal = behind(spot, dir, s.club === 3);
    fov = (s.club === 3 ? 38 : 42) - (s.phase === 'power' ? clamp(s.meter, 0, 1.2) * 2.5 : 0);
    // A new shot from somewhere else: the camera is there at once, as a cut.
    if (m.phase !== 'aim' && m.phase !== 'power' && Math.hypot(goal.eye[0] - m.eye[0], goal.eye[2] - m.eye[2]) > 26) snap = true;
    m.orbit = null;
  } else if (sunk) {
    goal = round(6.5, 2.3, 0.4);
    pace = 2.5;
    fov = 38;
  } else if (s.phase === 'card' || s.phase === 'over') {
    goal = round(17, 6.5, 0.12);
    pace = 1.5;
  } else {
    // The ball is on its way, or has just stopped.
    const putt = s.last?.club === 3, f = m.fdir, r = [-f[2], 0, f[0]], lift = bw[1] - high(L, bw[0], bw[2]), [back, up] = putt ? [6.5, 2] : [11, 3.2];
    const eye = [bw[0] - f[0] * back + r[0] * 0.7, 0, bw[2] - f[2] * back + r[2] * 0.7];
    eye[1] = high(L, eye[0], eye[2]) + up + lift * 0.55;
    goal = { eye, to: [bw[0], bw[1] - lift * 0.25 + 0.3, bw[2]] };
    // For a moment after the hit the camera stays put and only turns its head.
    if (s.phase === 'fly' && since < 0.35) goal.eye = m.eye.slice();
    pace = putt ? 1.4 : 2.2;
    fov = 44;
    m.orbit = null;
  }
  // Under a tree the camera ducks below the leaves.
  for (const tr of L.trees) {
    const dx = goal.eye[0] - tr.x, dz = goal.eye[2] - tr.z;
    if (dx * dx + dz * dz < tr.r * tr.r && goal.eye[1] < tr.y + tr.top) goal.eye[1] = Math.min(goal.eye[1], tr.y + 2.3);
  }
  if (snap) { m.eye = goal.eye.slice(); m.tgt = goal.to.slice(); m.fov = fov; m.shade = [goal.to[0], goal.to[2]]; }
  else { glide(m.eye, goal.eye, dt, pace); glide(m.tgt, goal.to, dt, aiming ? pace : follow); m.fov += (fov - m.fov) * (1 - Math.exp(-dt * 4)); }
  m.eye[1] = Math.max(m.eye[1], high(L, m.eye[0], m.eye[2]) + 0.7);
  m.phase = s.phase;
  const heading = Math.atan2(m.tgt[2] - m.eye[2], m.tgt[0] - m.eye[0]);
  // The sun's shadows cover the ground round what the camera looks at. The
  // box moves in steps, so the shadows do not swim as the camera turns.
  glide(m.shade, [m.tgt[0], m.tgt[2]], dt, 3);
  sc.look({ ...DUSK, eye: m.eye, target: m.tgt, fov: m.fov, shadow: { x: Math.round(m.shade[0] / 4) * 4, y: 0, z: Math.round(m.shade[1] / 4) * 4, r: 42 } });
  for (const mesh of gone.splice(0)) sc.drop(mesh);
  const away = q => Math.hypot(q[0] - m.eye[0], q[1] - m.eye[1], q[2] - m.eye[2]);

  // The ground, the water in its ponds, and everything that stands on the hole.
  sc.mesh(L.mesh, '#ffffff', { fx: 2, p: 1.1, gloss: 0.04 });
  for (const [x, z, w, d] of L.water) sc.box(x, WATER - 0.1, z, w, 0.2, d, '#3f9bd6', { fx: 1, gloss: 0.9, alpha: 0.84 });
  sc.mesh(L.wood, '#ffffff', { gloss: 0.03 });
  // Where a club has cut the grass.
  for (const [x, z] of m.marks) lay(sc, L, x, z, 0.025).disc(0, 0, 0, 0.2, '#3b3222', { alpha: 0.55 }).pop();

  // The cup and the flag. The flag flies the way the wind blows, and the
  // pole shakes when a ball drops or runs round the edge.
  lay(sc, L, pin[0], pin[2], 0.02).disc(0, 0, 0, 0.36, '#f4f7f5').disc(0, 0.012, 0, 0.3, '#07140d').pop();
  const blow = clamp(s.wind.mph / 9, 0.12, 1), wa = s.wind.mph > 0 ? s.wind.a : 0.6, wd = [Math.cos(wa), 0, Math.sin(wa)], ws = [-wd[2], 0, wd[0]];
  const bend = spring(m.flag, Math.sin(t * 1.3) * 0.004 * s.wind.mph, dt, 70, 5), tall = 2.7;
  const top = [pin[0] + wd[0] * Math.sin(bend) * tall, pin[1] + Math.cos(bend) * tall, pin[2] + wd[2] * Math.sin(bend) * tall];
  sc.rod(pin[0], pin[1] - 0.3, pin[2], top[0], top[1], top[2], 0.024, '#f4f7f5', { gloss: 0.5 });
  sc.ball(top[0], top[1], top[2], 0.055, '#ffd166', 0.3);
  // The cloth: six strips that stream out in a wind and hang by the pole in a calm.
  const fly = 0.3 + 0.7 * blow, fl = norm([wd[0] * fly, fly - 1, wd[2] * fly]), fu = cross(ws, fl);
  for (let i = 0; i < 6; i++) {
    const k = (i + 0.5) / 6, wave = Math.sin(t * (3 + blow * 5) - i * 0.9) * 0.1 * (0.3 + blow) * k, out = 0.03 + k * 1.02;
    sc.push().frame([top[0] + fl[0] * out + ws[0] * wave - fu[0] * 0.3, top[1] + fl[1] * out - fu[1] * 0.3, top[2] + fl[2] * out + ws[2] * wave - fu[2] * 0.3], fl, fu, ws).box(0, 0, 0, 0.18, 0.56 - k * 0.3, 0.014, '#ff4d5a', 0.15).pop();
  }
  // Small arrows that run down the slope of the green. A steeper green runs faster.
  const lean = Math.hypot(hole.slope.x, hole.slope.y), near = clamp((70 - away(pin)) / 25, 0, 1);
  if (lean > 0.2 && near > 0 && s.phase !== 'intro') {
    const sx = hole.slope.x / lean, sy = hole.slope.y / lean;
    for (const k of L.arrows) {
      const f = (t * (0.12 + lean * 0.05) + k.at) % 1, go = (f - 0.5) * 22, x = (k.x + sx * go) * S, z = (k.y + sy * go) * S;
      const e = 0.5, n = norm([high(L, x - e, z) - high(L, x + e, z), 2 * e, high(L, x, z - e) - high(L, x, z + e)]), ax = norm([sx, -(n[0] * sx + n[2] * sy) / n[1], sy]);
      sc.push().frame([x, high(L, x, z) + 0.03, z], ax, cross(n, ax), n).mesh(ARROW, '#ffffff', { alpha: (0.15 + Math.sin(f * Math.PI) * 0.5) * near, glow: 0.5 }).pop();
    }
  }

  // The aim: dots on the ground down the line, the path of a full shot
  // through the air (drawn lower than the ball will fly, so that it stays
  // in view), a ring where it lands and a mark where it stops.
  const dotAt = (q, size, color, a = 0.95) => {
    const k = size * (0.05 + away(q) * 0.0052);
    sc.puff(q[0], q[1], q[2], k * 1.5, '#06221a', 0.4 * a).puff(q[0], q[1], q[2], k, color, a);
  };
  const ringAt = (q, color) => {
    const k = 0.5 + away(q) * 0.02;
    lay(sc, L, q[0], q[2], 0.06).disc(0, 0, 0, k, color, { alpha: 0.9, glow: 0.9 }, 0.74).pop();
    sc.streak(q[0], q[1], q[2], q[0], q[1] + 4 + k * 4, q[2], k * 0.22, color, 0.5);
  };
  if (aiming && s.guide) {
    const gd = s.guide, march = (t * 1.1) % 1, end = at(gd.x, gd.y), to = gd.land || gd, len = far(p, to) * S;
    const n = clamp(Math.round(len / 1.4), 3, gd.land ? 22 : 60);
    for (let i = 0; i < n; i++) {
      const d = (i + march) * (gd.land ? 1.4 : len / n);
      if (d < 0.5 || d > len - 0.3) continue;
      const x = spot[0] + dir[0] * d, z = spot[2] + dir[2] * d, k = 0.07 + Math.hypot(x - m.eye[0], z - m.eye[2]) * 0.006;
      lay(sc, L, x, z, 0.05).disc(0, 0, 0, k, '#ffffff', { alpha: 0.92, glow: 0.7 }).pop();
    }
    if (gd.land) {
      const high0 = (G * CLUBS[s.club].air ** 2 * Math.min(s.top, 1) * S) / 8, land = at(gd.land.x, gd.land.y);
      for (let i = 0; i < 26; i++) {
        const k = (i + march) / 26, q = at(lerp(p.x, gd.land.x, k), lerp(p.y, gd.land.y, k));
        q[1] += 4 * high0 * 0.4 * k * (1 - k) + 0.12;
        if (k > 0.04) dotAt(q, 0.8, '#ffffff', 0.9);
      }
      ringAt(land, '#ffffff');
      for (let i = 1; i < 7; i++) { const q = mix3(land, end, i / 7); q[1] = high(L, q[0], q[2]) + 0.15; dotAt(q, 0.6, '#ffffff', 0.8); }
    }
    end[1] += 0.2;
    dotAt(end, 1.5, gd.lie === 'water' ? '#6fd0ff' : gd.lie === 'sand' ? '#ffe08a' : '#ffffff');
    // While the meter runs, a ring slides out to where the ball would stop.
    if (s.phase === 'power') {
      const d = s.club === 3 ? s.range * s.meter : reach(s.club, s.meter, 'green');
      const q = at(p.x + Math.cos(s.aim) * d, p.y + Math.sin(s.aim) * d), color = s.meter > 1 ? '#ff5d5d' : '#ffe14a';
      ringAt(q, color);
      q[1] += 0.25;
      dotAt(q, 2, color);
    }
  }

  // What the rules say just happened, as things that fly, bounce and lie there.
  const ring = (q, size, life, color, y = null) => m.rings.push({ x: q[0], z: q[2], y, size, life, color, at: t });
  for (const ev of view.events) {
    const q = at(ev.x ?? 0, ev.y ?? 0);
    if (ev.type === 'hit') {
      m.fdir = dir.slice();
      if (ev.club === 3) continue;
      // The club takes a piece of the ground with it: turf, sand, or the peg.
      const sand = ev.lie === 'sand', tee = ev.lie === 'tee', n = sand ? 18 : tee ? 3 : 5 + Math.round(ev.power * 8);
      fx.burst(q[0], q[1] + 0.06, q[2], n, { kind: 'chunk', speed: 4 + ev.power * 4.5, dir: [dir[0], 0.85, dir[2]], spread: 0.55, grav: 16, floor: q[1], bounce: 0.32, life: 2.8, size: sand ? 0.085 : 0.11, spin: 16, fade: false, colors: sand ? ['#c9ae68', '#b3975a', '#e9d59a'] : tee ? ['#ffffff', '#6aa84f'] : ['#3f7a34', '#5a4630', '#6aa84f'] });
      fx.burst(q[0], q[1] + 0.12, q[2], sand ? 16 : 5, { kind: 'puff', speed: sand ? 3.4 : 2.4, dir: [dir[0], 0.7, dir[2]], spread: 0.9, life: sand ? 1.1 : 0.8, size: sand ? 0.6 : 0.3, drag: 2.5, colors: sand ? ['#d9c283', '#c4aa66'] : ['#b9d99a'] });
      if (!sand && !tee) { m.marks.push([q[0] + dir[0] * 0.25, q[2] + dir[2] * 0.25]); if (m.marks.length > 14) m.marks.shift(); }
      view.shake(ev.power > 1 ? 12 : 3 + ev.power * 5);
    } else if (ev.type === 'bounce' || ev.type === 'land') {
      ring(q, 0.9, 0.45, '#ffffff');
      fx.burst(q[0], q[1] + 0.08, q[2], 6, { kind: 'puff', speed: 1.5, flat: 0.6, up: 0.7, life: 0.55, size: 0.28, drag: 3, colors: ev.on === 'rough' ? ['#7fb56a', '#a9d48f'] : ['#d6efbf', '#ffffff'] });
      if (ev.on === 'rough') fx.burst(q[0], q[1] + 0.05, q[2], 5, { kind: 'chip', speed: 2.6, up: 2, grav: 12, floor: q[1], life: 1.6, size: 0.12, spin: 12, fade: false, colors: ['#3f8a47', '#7fd46a'] });
    } else if (ev.type === 'sand') {
      fx.burst(q[0], q[1] + 0.1, q[2], 18, { kind: 'puff', speed: 2.8, flat: 0.4, up: 2, life: 1.1, size: 0.55, drag: 2.2, colors: ['#d9c283', '#c4aa66'] });
      fx.burst(q[0], q[1] + 0.05, q[2], 22, { kind: 'chunk', speed: 4.5, up: 3.5, grav: 15, floor: q[1], bounce: 0.2, life: 2.4, size: 0.08, spin: 14, fade: false, colors: ['#c9ae68', '#b3975a', '#e9d59a'] });
      view.shake(5);
    } else if (ev.type === 'splash') {
      const y = WATER + 0.02;
      fx.burst(q[0], y, q[2], 22, { kind: 'puff', speed: 3.4, up: 4.5, flat: 0.5, grav: 11, life: 0.95, size: 0.45, colors: ['#ffffff', '#cfeaff'] });
      fx.burst(q[0], y, q[2], 20, { kind: 'streak', speed: 6, up: 6, flat: 0.3, grav: 17, life: 0.85, size: 0.13, colors: ['#ffffff', '#bfe9ff'] });
      fx.burst(q[0], y + 0.3, q[2], 8, { kind: 'glow', speed: 2.5, up: 3, grav: 9, life: 0.5, size: 0.3, colors: ['#ffffff'] });
      [[2.2, 0.7], [3.8, 1.1], [5.6, 1.5]].forEach(([size, life]) => ring(q, size, life, '#ffffff', y));
      view.shake(8);
    } else if (ev.type === 'tree') {
      // Into the leaves, or against a trunk.
      const up = (ev.z || 0) * S;
      fx.burst(q[0], q[1] + up + 0.3, q[2], up > 1 ? 18 : 7, { kind: 'chip', speed: 3, grav: 4, drag: 1.6, floor: q[1], life: 2.6, size: 0.2, spin: 9, fade: false, colors: ['#2f8a49', '#4daa59', '#7ccb6c'] });
      view.shake(6);
    } else if (ev.type === 'lip') {
      ring(pin, 0.8, 0.35, '#ffffff');
      m.flag.v += 1.4;
    } else if (ev.type === 'cup') {
      ring(pin, 2, 0.55, '#ffe14a');
      fx.burst(pin[0], pin[1] + 0.1, pin[2], 22, { kind: 'streak', speed: 5, up: 4, grav: 9, life: 0.7, size: 0.1, colors: ['#ffffff', '#ffe14a', TINT[ev.who]] });
      m.flag.v += 3.2;
      view.shake(7);
      // Birdie or better: paper from the sky, and it lies on the green.
      if (ev.under && !view.demo) for (let i = 0; i < 120; i++) fx.add({ kind: 'chip', x: pin[0] + (Math.random() - 0.5) * 9, y: pin[1] + 3 + Math.random() * 4, z: pin[2] + (Math.random() - 0.5) * 9, vx: (Math.random() - 0.5) * 1.5, vy: -1 - Math.random(), vz: (Math.random() - 0.5) * 1.5, grav: 1.4, drag: 0.8, life: 4.5, size: 0.15, color: CONFETTI[i % CONFETTI.length], spin: 9 * (Math.random() - 0.5), floor: pin[1] - 0.2, fade: false, shrink: false });
    }
  }
  m.rings = m.rings.filter(r => t - r.at < r.life && t >= r.at);
  for (const r of m.rings) {
    const k = (t - r.at) / r.life, size = r.size * (0.25 + 0.75 * ease.out(k)), mat = { alpha: (1 - k) * 0.85, glow: 0.6 };
    if (r.y === null) lay(sc, L, r.x, r.z, 0.05).disc(0, 0, 0, size, r.color, mat, 0.84).pop();
    else sc.disc(r.x, r.y, r.z, size, r.color, mat, 0.88);
  }

  // The golfer. The backswing follows the meter. On the hit the club comes
  // through on a spring, so it whips past the ball and settles in the finish.
  if (aiming || (s.last && (s.phase === 'fly' || s.phase === 'rest' || s.phase === 'splash' || s.phase === 'holed'))) {
    const club = aiming ? s.club : s.last.club, putt = club === 3, o = aiming ? spot : at(s.last.x, s.last.y);
    let a;
    if (s.phase === 'aim') a = spring(m.sw, Math.sin(t * 2.2) * 0.03, dt, 120, 14);
    else if (s.phase === 'power') a = spring(m.sw, -(putt ? 0.6 : 2.5) * clamp(s.meter / 1.2, 0, 1), dt, 240, 24);
    else a = putt ? spring(m.sw, 0.55, dt, 90, 12) : spring(m.sw, 2.7, dt, 320, 22);
    a = clamp(a, -2.7, 3.15);
    glide(m.cheer, [sunk && s.call?.tone === 'good' ? 1 : 0], dt, 5);
    const feet = [o[0] - right[0] * STAND[club], 0, o[2] - right[2] * STAND[club]];
    feet[1] = high(L, feet[0], feet[2]);
    sc.push().frame(feet, dir, UP3, right);
    const j = human(sc, stance(a, putt, m.cheer[0], t), dressed(s.turn));
    sc.pop();
    // The club: from the hands, along a line that swings ahead of the arms.
    const dn = norm([0, 0.03 - 0.876, STAND[club] - 0.414]), long = Math.hypot(0.846, STAND[club] - 0.414), c = putt ? a * 1.15 : clamp(a * 1.5, -3.8, 4.2), cs = Math.cos(c), sn = Math.sin(c);
    const cl = [sn, cs * dn[1], cs * dn[2]], cw = [dir[0] * cl[0] + right[0] * cl[2], cl[1], dir[2] * cl[0] + right[2] * cl[2]];
    const grip = mix3(j.haL, j.haR, 0.5), head = add(grip, mulS(cw, long)), butt = sub(grip, mulS(cw, 0.14));
    sc.rod(butt[0], butt[1], butt[2], head[0], head[1], head[2], 0.013, '#d5dbe0', { gloss: 0.7 });
    sc.rod(butt[0], butt[1], butt[2], grip[0] + cw[0] * 0.12, grip[1] + cw[1] * 0.12, grip[2] + cw[2] * 0.12, 0.019, '#1c2126');
    if (club === 0) sc.ball(head[0], head[1] + 0.02, head[2], 0.062, '#20252b', { gloss: 0.8 }, 0.045, 0.062);
    else sc.block(head[0], head[1] + 0.02, head[2], 0.075, 0.05, 0.075, putt ? '#f2f4f6' : '#aeb7bf', { gloss: 0.8 });
    // The path the club head has just cut through the air.
    if (Math.abs(m.sw.v) > 7 && !aiming) { m.arc.push(head); if (m.arc.length > 7) m.arc.shift(); } else m.arc = [];
    for (let i = 1; i < m.arc.length; i++) sc.streak(...m.arc[i - 1], ...m.arc[i], 0.09, '#ffffff', 0.3 * (i / m.arc.length));
  }

  // The balls of the players who are waiting, each on a ring of its colour.
  const ballSize = q => 0.045 + away(q) * 0.0042;
  s.players.forEach((q, i) => {
    if (i === s.turn || q.done || q.lie === 'tee') return;
    const w = at(q.x, q.y), r = ballSize(w) * 0.9;
    lay(sc, L, w[0], w[2], 0.03).disc(0, 0, 0, r * 2.6, TINT[i], { alpha: 0.9, glow: 0.5 }, 0.7).pop();
    sc.ball(w[0], w[1] + r, w[2], r, '#ffffff', { gloss: 0.5, glow: 0.12 });
  });

  // The ball. Its dark spot stays on the ground, so the gap between them is
  // its height. It grows a little with distance, so it is never lost.
  m.trail.push(s.phase === 'fly' && !hidden ? [bw[0], bw[1], bw[2]] : null);
  if (m.trail.length > 26) m.trail.shift();
  if (!hidden) {
    const r = ballSize(bw), floor = high(L, bw[0], bw[2]), lift = Math.max(0, bw[1] - floor), y = bw[1] + r;
    for (let i = 1; i < m.trail.length; i++) {
      const a = m.trail[i - 1], c = m.trail[i], k = i / m.trail.length;
      if (a && c) sc.streak(a[0], a[1] + r, a[2], c[0], c[1] + r, c[2], r * 0.9 * k, '#ffffff', 0.5 * k);
    }
    if (!sunk) lay(sc, L, bw[0], bw[2], 0.035).disc(0, 0, 0, r * (1.25 + lift * 0.04), '#06140c', { alpha: clamp(0.5 - lift * 0.02, 0.14, 0.5) }).pop();
    if (!solo && !b.air && (aiming || s.phase === 'rest')) lay(sc, L, bw[0], bw[2], 0.03).disc(0, 0, 0, r * 2.8, TINT[s.turn], { alpha: 0.9, glow: 0.5 }, 0.72).pop();
    // A band round the ball turns as it rolls.
    const f = m.fdir;
    sc.push().home().move(bw[0], y, bw[2]).frame([bw[0], y, bw[2]], [-f[2], 0, f[0]], UP3, [f[0], 0, f[2]]).turnX(m.roll);
    sc.ball(0, 0, 0, r, '#ffffff', { gloss: 0.55, glow: 0.14 });
    sc.rod(-r * 0.16, 0, 0, r * 0.16, 0, 0, r * 1.015, '#d9dee2', { gloss: 0.3 });
    sc.pop();
    // A ball in the air catches the light, so it is easy to follow.
    if (lift > 0.5) sc.glow(bw[0], y, bw[2], r * 3.2, '#ffffff', 0.5);
  }
  fx.draw(sc);
  if (view.demo) return;

  // The words over the world. What just happened: Birdie, Water.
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
  // A tag over the flag when it is far off: how far, and where to look.
  if (s.phase !== 'intro' && away(pin) > 32) {
    const [x, y, , front] = sc.project(pin[0], pin[1] + tall + 0.4, pin[2]);
    if (front && x > 80 && x < W - 80 && y > 210 && y < 800 && (x > MAP.x + MAP.w + 70 || y > MAP.y + MAP.h + 70)) {
      pill(g, x - 62, y - 62, 124, 44);
      label(g, `${Math.round(far(aiming ? p : b, hole.pin) * YARD)} yd`, x, y - 39, 26, '#fff', 'center', 700);
      g.fillStyle = INK;
      g.beginPath();
      g.moveTo(x - 9, y - 18);
      g.lineTo(x + 9, y - 18);
      g.lineTo(x, y - 6);
      g.closePath();
      g.fill();
    }
  }
  board(g, s, hole, heading);
  chart(g, s, hole, L, m, t, heading);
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
