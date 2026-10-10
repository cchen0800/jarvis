// The close camera. "Find" on the phone, and later a moment of the day, flies
// the TV's camera down to one Smiski. It stays about 15 seconds and follows
// the Smiski as it walks, then flies back up to the slow circle. GAME.md, "On
// the TV": "This is how a 1 inch Smiski gets its big scene."
//
// A place of the camera is a pose: {turn, tilt, far, aim}. `aim` is the point
// it looks at, and the camera is `far` away from it, `turn` degrees round and
// `tilt` degrees down, the way orbit.js puts it. This file needs no `three`,
// so a check in Node runs the same flight the TV does.
//
//   const close = makeClose(() => [x, y, z]);   the spot of the Smiski's feet
//   close.step(dt, circle)   each frame: the pose to use now, where `circle`
//                            is the slow circle's own pose; null when it is over
//   makeClose(spot, CLOSE, from, wait)   the same, and the stay does not end
//                            while `wait()` is true (the day's moment, FD001)
//   makeClose(spot, PLACE, from)   a flight to a place on the map (T029):
//                            PLACE's numbers, and it sets off from the pose
//                            `from` (where an earlier flight had the camera)
//   round(at, focus)         the pose of a camera turned by hand round a place
//                            it flew to (F005); `at` is {turn, tilt, zoom}
//   makeBack(from)           a flight from the pose `from` back to the circle
//   makeClose(spot, FOLLOW, from, wait)   the camera follows the Smiski the
//                            stick walks (T031d): it stays while `wait()` is
//                            true, and flies back FOLLOW.stay seconds after
//                            the last push; `out()` is true once it flies back
import {HOUSES, HOUSE, TOWER, LIGHT, MILL, TIERS, KNOLLS, PIER, BRIDGE, high, BANDED, FAR_HOUSES, CITY, cityAt, ORBIT} from './plan.js';

const DEG = Math.PI / 180;

// How near the camera comes, how far down it looks, how high above the feet
// it aims, and how many seconds it flies, stays and flies back. For the
// day's moment the stay waits while the Smiski walks to it and plays it
// (`wait`), then stays `after` seconds more, and never waits past `most`
// seconds of stay in all, so a walk that never ends lets the camera go.
export const CLOSE = {far: 14, tilt: 24, up: 0.7, fly: 2.5, stay: 15, after: 3, most: 60};

// The same for a place tapped on the phone's map: further off, so the place
// and what is round it fill the picture, and a quicker flight (the bar asks
// for 0.8 to 2 seconds). It stays 20 seconds, then goes back to the circle.
export const PLACE = {far: 34, tilt: 34, up: 0, fly: 1.8, stay: 20};

// The same for the Smiski the phone's stick walks (T031d): as near as Find,
// a quicker flight down, and it stays while the stick pushes. A new push
// while it stays starts the 8 seconds again (`renew`), and none waits past
// `most`, so it never stays for good.
// A steered Smiski starts and stops at once, so the camera does not hold it
// fast: its aim and its tilt glide after it (`glide`), and their speed
// changes by at most `smooth.aim` units and `smooth.tilt` degrees a second
// each second. No frame's move is then over 3 times the one before.
// It looks down at most `steep` degrees (F011): straight down from close, a
// Smiski is a green dot under a roof. When a house is in the way at that
// tilt, the camera turns round to a side that is clear instead.
export const FOLLOW = {far: 14, tilt: 24, up: 0.7, fly: 1.5, stay: 8, after: 8, most: Infinity, renew: true,
  smooth: {aim: 20, tilt: 150, rate: 10}, steep: 60};

// One step of a number that glides to `goal`: it would close the gap at
// `rate` times the gap a second, and its speed changes by at most `most` a second
// each second (orbit.js `follow`, which needs `three` to load). [value, speed].
export function glide(value, speed, goal, most, dt, rate = 6) {
  const gap = goal - value, want = Math.sign(gap) * Math.min(rate * Math.abs(gap), Math.sqrt(2 * most * Math.abs(gap)));
  speed += Math.max(-most * dt, Math.min(most * dt, want - speed));
  return [value + speed * dt, speed];
}

// What the camera must not go through: each house, and the three tall things,
// as an upright round box {x, z, r, top}. The tall things are as wide as
// the ground the town keeps clear round them (`stands` in town.js). A house is 1.7 by 1.5 of its own
// units at HOUSE times a Smiski, so it fits in a circle 1.15 times HOUSE across the middle; one floor reaches about 3 above its ground.
export const BLOCKS = [
  ...HOUSES.map(h => ({x: h.x, z: h.z, r: 1.15 * HOUSE * h.size, top: high(h.x, h.z) + (1.6 + 1.5 * h.floors) * h.size})),
  {x: TOWER[0], z: TOWER[1], r: 1.1, top: high(...TOWER) + 7.5},
  {x: LIGHT[0], z: LIGHT[1], r: 1.1, top: high(...LIGHT) + 6.0},
  {x: MILL[0], z: MILL[1], r: 1.1, top: high(...MILL) + 6.5},
  // The other islands (after the town's houses, so a house's index stays
  // its index in HOUSES): the banded house, the far village's houses, and
  // the city's buildings, its tall tower, station hall, crane and big wheel.
  {x: BANDED.x, z: BANDED.z, r: BANDED.wide * 0.72, top: high(BANDED.x, BANDED.z) + BANDED.tall + 0.3},
  ...FAR_HOUSES.map(h => ({x: h.x, z: h.z, r: 1.15 * HOUSE * h.size, top: high(h.x, h.z) + (1.6 + 1.5 * h.floors) * h.size})),
  // A city building is a box, not a circle: a circle round a long block reaches
  // over the street beside it, and the camera lost a Smiski walking there.
  // `w` and `d` are half its width and depth.
  ...CITY.buildings.map(([lx, lz, w, d, floors]) => { const [x, z] = cityAt(lx, lz); return {x, z, w: w / 2, d: d / 2, r: Math.hypot(w, d) / 2, top: high(x, z) + floors * 0.95 + 1.2}; }),
  (([x, z]) => ({x, z, w: CITY.hall[2] / 2, d: CITY.hall[3] / 2, r: Math.hypot(CITY.hall[2], CITY.hall[3]) / 2, top: high(x, z) + 3.2}))(cityAt(CITY.hall[0], CITY.hall[1])),
  ...[[...CITY.tower, 1.5, 22.2], [...CITY.crane, 1.8, 6.8]]
    .map(([lx, lz, r, top]) => { const [x, z] = cityAt(lx, lz); return {x, z, r, top}; }),
  // The big wheel stands in an upright plane from west to east, so it is a
  // thin box: its cabins reach 4.6 either side of the axle and 0.8 out.
  (([x, z]) => ({x, z, w: 4.6, d: 0.8, r: 4.6, top: high(x, z) + 10.2}))(cityAt(...CITY.wheel)),
];

// Where the camera is for a pose.
export function eye({turn, tilt, far, aim}) {
  const a = turn * DEG, t = tilt * DEG;
  return [aim[0] + Math.sin(a) * Math.cos(t) * far, aim[1] + Math.sin(t) * far, aim[2] + Math.cos(a) * Math.cos(t) * far];
}

// What is wrong with a point the camera or its line of sight passes: under
// the ground, or inside a house. '' when it is clear. `pad` makes every
// house that much wider and taller.
// No ground is higher than this: the top step, all the hills on one spot,
// the pier or the bridge. A point above it is never under the ground, so it
// needs no `high`, which is most of the cost of a close flight.
export const ROOF = Math.max(...TIERS.map(t => t.y), KNOLLS.reduce((y, k) => y + k[3], 0), PIER.y, BRIDGE.up);

// The trees the close camera looks round (FD003), as upright round boxes
// like BLOCKS: the leaves are about 0.95 of a tree's size across and reach
// 2 above its ground. town.js plants them at random, so the page hands them
// over with `plant` once the town is built. Until then there are none.
export const TREES = [];
export function plant(list) {
  TREES.length = 0;
  for (const [x, z, s] of list) TREES.push({x, z, r: 0.95 * s, top: high(x, z) + 2.0 * s});
}

// Is a point inside block `b`, made `pad` wider and taller? A block with `w`
// is a box that many units either side of its middle; any other is round.
const inBlock = (b, x, y, z, pad) => y < b.top + pad && (b.w
  ? Math.abs(x - b.x) < b.w + pad && Math.abs(z - b.z) < b.d + pad
  : (x - b.x) ** 2 + (z - b.z) ** 2 < (b.r + pad) ** 2);

// `skip` is a list of BLOCKS indexes to leave out (a house that has faded).
export function inside([x, y, z], pad = 0, skip = null) {
  if (y < ROOF + 0.4 && y < high(x, z) + 0.4) return 'under the ground';
  for (let i = 0; i < BLOCKS.length; i++) {
    const b = BLOCKS[i];
    if (inBlock(b, x, y, z, pad) && !(skip && skip.includes(i))) return 'in a house';
  }
  return '';
}

// Is a point in the leaves of a tree in `near` (a few of TREES)?
function inTree([x, y, z], near) {
  return near.some(b => y < b.top && (x - b.x) ** 2 + (z - b.z) ** 2 < b.r ** 2);
}

// The points the camera looks along, from its eye to 2 units before the
// Smiski: it may stand in its own doorway.
function sight(pose) {
  const from = eye(pose), n = 24, keep = 1 - 2 / pose.far;
  return Array.from({length: n + 1}, (_, i) => from.map((v, j) => v + (pose.aim[j] - v) * i / n * keep));
}

// Is the camera clear, and the line from it to the Smiski? `skip` as in `inside`.
// No tree may stand on the line either, up to half a unit from the Smiski's
// middle, so a tree right beside it counts too. Only trees near the line
// are tried, so this stays cheap with a hundred trees on the island.
export function clear(pose, pad = 0, skip = null) {
  const pts = sight(pose);
  if (!pts.every(pt => !inside(pt, pad, skip))) return false;
  if (!TREES.length) return true;
  const from = pts[0], to = pose.aim, keep = 1 - 0.5 / pose.far;
  const reach = pose.far + 1.5, near = TREES.filter(b => (b.x - to[0]) ** 2 + (b.z - to[2]) ** 2 < reach ** 2);
  if (!near.length) return true;
  for (let i = 0; i <= 32; i++) {
    const f = i / 32 * keep;
    if (inTree(from.map((v, j) => v + (to[j] - v) * f), near)) return false;
  }
  return true;
}

// Is a tree on the line from the camera to the Smiski? For a check.
export function treeInTheWay(pose) {
  const saved = TREES.slice();
  if (!saved.length) return false;
  if (clear(pose)) return false;
  TREES.length = 0;
  const houses = clear(pose);
  TREES.push(...saved);
  return houses;
}

// The houses (indexes into HOUSES) that stand on the line from the camera
// to the Smiski (F015). In a lane between houses no calm turn of the camera
// sees the Smiski, so the page fades these instead.
export function inTheWay(pose, pad = 0) {
  const way = new Set();
  for (const [x, y, z] of sight(pose)) {
    for (let i = 0; i < HOUSES.length; i++) {
      const b = BLOCKS[i];
      if (y < b.top + pad && (x - b.x) ** 2 + (z - b.z) ** 2 < (b.r + pad) ** 2) way.add(i);
    }
  }
  return [...way].sort((a, b) => a - b);
}

// The close pose for a Smiski whose feet are at `spot`: the turn nearest to
// `turn` from which the camera sees it clear, steeper when nothing is
// clear, and from above at `turn` as the last way. `pad` as in `inside`.
// `pts` is the group's feet (W002c): a turn from which no one of them stands
// behind another comes first, and a turn that only sees the middle clear is
// the fallback.
export function closeAt(spot, turn, pad = 0, o = CLOSE, pts = null) {
  const aim = [spot[0], spot[1] + o.up, spot[2]];
  const top = o.steep ?? 80, far = pts ? fit(pts, o) : o.far;
  for (const need of pts && pts.length > 1 ? [true, false] : [false]) {
    for (const tilt of [o.tilt, o.tilt + 14, o.tilt + 28, 66, 80]) {
      if (tilt > top) continue;
      for (let d = 0; d <= 180; d += 15) {
        for (const s of d ? [d, -d] : [0]) {
          const pose = {turn: turn + s, tilt, far, aim};
          if (clear(pose, pad) && (!need || apart(pose, pts, 1.1))) return pose;
        }
      }
    }
  }
  return lastWay(aim, turn, top, pad, {...o, far});
}

// A group in the close camera (W002c): the camera aims at the middle of
// the group's feet, stands off far enough that the whole group fits in
// the picture, and takes a turn from which no one stands behind another.
// The lens (ORBIT.lens in plan.js) sees its degrees top to bottom and 16:9
// across; the group keeps to the middle `fill` of each.

export function middle(pts) {
  return pts[0].map((_, j) => pts.reduce((s, p) => s + p[j], 0) / pts.length);
}

// Where a point sits in the picture from `pose`: [across, down, depth],
// across and down as a share of half the picture (1 is its edge), depth
// in units from the eye.
export function seen(pose, [x, y, z]) {
  const e = eye(pose), f = pose.aim.map((v, j) => v - e[j]), fl = Math.hypot(...f);
  const d = f.map(v => v / fl), r = [d[2], 0, -d[0]], rl = Math.hypot(r[0], r[2]);
  r[0] /= rl; r[2] /= rl;
  const u = [r[1] * d[2] - r[2] * d[1], r[2] * d[0] - r[0] * d[2], r[0] * d[1] - r[1] * d[0]];
  const v = [x - e[0], y - e[1], z - e[2]], depth = v[0] * d[0] + v[1] * d[1] + v[2] * d[2];
  const tanV = Math.tan(ORBIT.lens * Math.PI / 360), tanH = tanV * 16 / 9;
  return [(v[0] * r[0] + v[1] * r[1] + v[2] * r[2]) / depth / tanH, -(v[0] * u[0] + v[1] * u[1] + v[2] * u[2]) / depth / tanV, depth];
}

// How far off the camera stands so that every point of the group is
// within FILL of the picture's middle, never nearer than `o.far`.
export function fit(pts, o = CLOSE) {
  if (!pts || pts.length < 2) return o.far;
  const aim = middle(pts).map((v, j) => j === 1 ? v + o.up : v);
  let far = o.far;
  for (let i = 0; i < 6; i++) {
    const pose = {turn: 0, tilt: o.tilt, far, aim};
    const most = Math.max(...pts.map(p => { const [a, d] = seen(pose, [p[0], p[1] + 0.4, p[2]]); return Math.max(Math.abs(a), Math.abs(d)); }));
    if (most <= GROUP.fill) break;
    far *= most / GROUP.fill;
  }
  return Math.min(far, 3 * o.far);
}

// Does no one of the group stand behind another from `pose`? Two bodies
// hide each other when their middles are within GROUP.gap of each other
// across the picture and GROUP.tall up it, in units at the aim's depth (a
// body is about half a unit wide and a unit tall). `margin` over 1 asks
// for more room: the camera picks its turn with 1.1 (three who sit 0.6 apart still
// pass face on), so the turn it picks
// still passes once the flight has eased in.
export const GROUP = {fill: 0.6, gap: 0.5, tall: 0.9};
export function apart(pose, pts, margin = 1) {
  const spots = pts.map(p => { const [a, d] = seen(pose, [p[0], p[1] + 0.4, p[2]]); const k = Math.tan(ORBIT.lens * Math.PI / 360) * pose.far; return [a * k * 16 / 9, d * k]; });
  for (let i = 0; i < spots.length; i++) for (let j = i + 1; j < spots.length; j++) {
    const dx = (spots[i][0] - spots[j][0]) / (GROUP.gap * margin), dy = (spots[i][1] - spots[j][1]) / (GROUP.tall * margin);
    if (dx * dx + dy * dy < 1) return false;
  }
  return true;
}

// The last way, when no side is clear: from above at `top`, the turn
// nearest to `turn` whose eye is outside every block (FD005: in the city,
// straight above at 14 away can be inside the tall tower or the glass
// building). If every turn at `far` is inside something, the camera goes
// further off, up to twice as far, until its eye is out.
function lastWay(aim, turn, top, pad, o) {
  for (let far = o.far; far <= 2 * o.far + 0.01; far += 2) {
    for (let d = 0; d <= 180; d += 15) {
      for (const s of d ? [d, -d] : [0]) {
        const pose = {turn: turn + s, tilt: top, far, aim};
        if (!inside(eye(pose), pad)) return pose;
      }
    }
  }
  return {turn, tilt: top, far: o.far, aim};
}

// A pose part way from `a` (k = 0) to `b` (k = 1). The turn goes the short
// way round, and the distance shrinks evenly in the eye, not in units, so
// the flight does not rush at the end.
export function blend(a, b, k) {
  const dt = ((b.turn - a.turn) % 360 + 540) % 360 - 180;
  return {
    turn: a.turn + dt * k,
    tilt: a.tilt + (b.tilt - a.tilt) * k,
    far: a.far * (b.far / a.far) ** k,
    aim: a.aim.map((v, i) => v + (b.aim[i] - v) * k),
  };
}

// How far in the camera is, `t` seconds after the find: 0 is the circle, 1
// is close. null when the flight is over.
// The ease starts and ends with no speed and no push, so the flight leaves
// the circle and comes back to it softly (camera_check.mjs films it).
export function closeK(t, {fly, stay} = CLOSE) {
  const ease = x => x * x * x * (x * (6 * x - 15) + 10);
  if (t < 0 || t >= fly * 2 + stay) return null;
  if (t < fly) return ease(t / fly);
  if (t < fly + stay) return 1;
  return ease(1 - (t - fly - stay) / fly);
}

// A drag after a flight turns the camera round the place it flew to:
// `focus` is {aim, far}, the point it looked at and how far off it was, and
// `at` is the turn, tilt and zoom the hand gives it. Where that would put
// the camera in the ground or a house, it goes up over it.
export function round(at, focus) {
  const p = {turn: at.turn, tilt: at.tilt, far: focus.far / at.zoom, aim: focus.aim};
  while (p.tilt < 85 && inside(eye(p))) p.tilt += 3;
  return p;
}

// From a pose back to the slow circle, eased, in PLACE's time, over anything
// in the way.
export function makeBack(from, o = PLACE) {
  let t = 0;
  return {
    step(dt, circle) {
      t += dt;
      if (t >= o.fly) return null;
      const x = t / o.fly, k = x * x * (3 - 2 * x), p = blend(from, circle, k);
      while (p.tilt < 85 && inside(eye(p))) p.tilt += 3;
      p.k = 0;
      return p;
    },
  };
}

// `group`, when given, returns the feet of every Smiski in the group (yours
// too); the camera then aims at their middle and holds them all (W002c).
export function makeClose(spot, o = CLOSE, from = null, wait = null, group = null) {
  let t = 0, near = null, low = o.tilt, waited = 0;
  let held = null, go = [0, 0, 0], lift = 0;   // with `smooth`: the aim that glides, its speed, and the tilt's
  let swing = null;   // the turn the camera is turning round to, kept while it stays clear
  return {
    step(dt, circle) {
      // The clock stops `after` seconds before the end of the stay while the
      // moment is still to come or still playing.
      const hold = o.fly + o.stay - (o.after ?? 0);
      if (o.renew && wait && t > hold && t < o.fly + o.stay && wait()) t = hold;
      if (wait && t >= hold && t < o.fly + o.stay && waited < (o.most ?? o.stay) - o.stay && wait()) waited += dt;
      else t += dt;
      const k = closeK(t, o);
      if (k === null) return null;
      // The Smiski walks, so the close pose moves with it, at the same turn.
      // When a house comes near the line to it, the camera rises over it, at
      // most 40 degrees a second, and comes down again when the way is
      // clear. It looks with each house a unit wider and taller than it is,
      // so it rises before the house is in the way. Going up never takes it
      // into a house, where turning round could.
      const pts = group ? group() : null, at = pts && pts.length > 1 ? middle(pts) : spot();
      let aim = [at[0], at[1] + o.up, at[2]];
      if (o.smooth) {
        if (!held) held = aim;
        else for (let j = 0; j < 3; j++) [held[j], go[j]] = glide(held[j], go[j], aim[j], o.smooth.aim, dt, o.smooth.rate);
        aim = held.slice();
      }
      if (!near) { near = closeAt(at, (from || circle).turn, 1, o, pts); low = near.tilt; }
      else if (pts && pts.length > 1) near.far = fit(pts, o);
      let goal = near.tilt;
      const top = o.steep ?? 80, sees = tilt => clear({...near, tilt, aim}, 1);
      if (!sees(near.tilt)) { goal = top; for (let tilt = near.tilt + 4; tilt < top; tilt += 4) if (sees(tilt)) { goal = tilt; break; } }
      else if (near.tilt > low && sees(Math.max(low, near.tilt - 4))) goal = low;
      const most = 40 * dt;
      let tilt = near.tilt + Math.max(-most, Math.min(most, goal - near.tilt));
      if (o.smooth) [tilt, lift] = glide(near.tilt, lift, goal, o.smooth.tilt, dt, o.smooth.rate);
      near = {...near, aim, tilt};
      // Right against a tall wall even the top view is blocked. Up there the
      // camera is above every roof in the town, so it may turn round to a
      // clear side. In a city street that side may be clear only low down,
      // through a gap between two blocks, and the street is narrower than
      // the unit to spare each side. Then the camera turns to the nearest
      // side that is clear from where it is, which is down the street. Two
      // sides can be as near as each other, so the camera keeps the side it
      // chose while that side stays clear; it does not swing to and fro.
      if (near.tilt >= Math.min(66, top) - 1 && !sees(near.tilt)) {
        if (swing === null || !clear({...near, turn: swing}, 0)) {
          swing = closeAt(at, near.turn, 1, o, pts).turn;
          if (!clear({...near, turn: swing}, 0)) find: for (let d = 15; d <= 180; d += 15) for (const s of [d, -d]) if (clear({...near, turn: near.turn + s}, 0)) { swing = near.turn + s; break find; }
        }
        const d = ((swing - near.turn) % 360 + 540) % 360 - 180;
        near.turn += Math.max(-most, Math.min(most, d));
      } else swing = null;
      // On the way in and out the camera keeps its height until it is near,
      // and if the way still crosses a roof or a hill it goes up over it. A
      // flight that sets off `from` an earlier one starts there, so a second
      // tap never jumps the camera back to the circle; the way out ends on
      // the circle.
      const base = from && t < o.fly ? from : circle;
      const p = blend(base, near, k);
      p.tilt = base.tilt + (near.tilt - base.tilt) * k ** 3;
      while (p.tilt < 85 && inside(eye(p))) p.tilt += 3;
      p.k = k;   // how far in it is, for the line under it
      return p;
    },
    out: () => t >= o.fly + o.stay,
  };
}
