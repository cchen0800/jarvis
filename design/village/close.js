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
//   makeClose(spot, PLACE, from)   a flight to a place on the map (T029):
//                            PLACE's numbers, and it sets off from the pose
//                            `from` (where an earlier flight had the camera)
//   round(at, focus)         the pose of a camera turned by hand round a place
//                            it flew to (F005); `at` is {turn, tilt, zoom}
//   makeBack(from)           a flight from the pose `from` back to the circle
import {HOUSES, HOUSE, TOWER, LIGHT, MILL, high} from './plan.js';

const DEG = Math.PI / 180;

// How near the camera comes, how far down it looks, how high above the feet
// it aims, and how many seconds it flies, stays and flies back.
export const CLOSE = {far: 14, tilt: 24, up: 0.7, fly: 2.5, stay: 15};

// The same for a place tapped on the phone's map: further off, so the place
// and what is round it fill the picture, and a quicker flight (the bar asks
// for 0.8 to 2 seconds). It stays 20 seconds, then goes back to the circle.
export const PLACE = {far: 34, tilt: 34, up: 0, fly: 1.8, stay: 20};

// What the camera must not go through: each house, and the three tall things,
// as an upright round box {x, z, r, top}. The tall things are as wide as
// the ground the town keeps clear round them (`stands` in town.js). A house is 1.7 by 1.5 of its own
// units at HOUSE times a Smiski, so it fits in a circle 1.15 times HOUSE across the middle; one floor reaches about 3 above its ground.
export const BLOCKS = [
  ...HOUSES.map(h => ({x: h.x, z: h.z, r: 1.15 * HOUSE * h.size, top: high(h.x, h.z) + (1.6 + 1.5 * h.floors) * h.size})),
  {x: TOWER[0], z: TOWER[1], r: 1.1, top: high(...TOWER) + 7.5},
  {x: LIGHT[0], z: LIGHT[1], r: 1.1, top: high(...LIGHT) + 6.0},
  {x: MILL[0], z: MILL[1], r: 1.1, top: high(...MILL) + 6.5},
];

// Where the camera is for a pose.
export function eye({turn, tilt, far, aim}) {
  const a = turn * DEG, t = tilt * DEG;
  return [aim[0] + Math.sin(a) * Math.cos(t) * far, aim[1] + Math.sin(t) * far, aim[2] + Math.cos(a) * Math.cos(t) * far];
}

// What is wrong with a point the camera or its line of sight passes: under
// the ground, or inside a house. '' when it is clear. `pad` makes every
// house that much wider and taller.
export function inside([x, y, z], pad = 0) {
  if (y < high(x, z) + 0.4) return 'under the ground';
  for (const b of BLOCKS) if (y < b.top + pad && (x - b.x) ** 2 + (z - b.z) ** 2 < (b.r + pad) ** 2) return 'in a house';
  return '';
}

// Is the camera clear, and the line from it to the Smiski? The last 2 units
// before the Smiski are not looked at: it may stand in its own doorway.
export function clear(pose, pad = 0) {
  const from = eye(pose), n = 24, keep = 1 - 2 / pose.far;
  for (let i = 0; i <= n; i++) {
    const k = i / n * keep;
    if (inside(from.map((v, j) => v + (pose.aim[j] - v) * k), pad)) return false;
  }
  return true;
}

// The close pose for a Smiski whose feet are at `spot`: the turn nearest to
// `turn` from which the camera sees it clear, steeper when nothing is
// clear, and from above at `turn` as the last way. `pad` as in `inside`.
export function closeAt(spot, turn, pad = 0, o = CLOSE) {
  const aim = [spot[0], spot[1] + o.up, spot[2]];
  for (const tilt of [o.tilt, o.tilt + 14, o.tilt + 28, 66, 80]) {
    if (tilt > 80) continue;
    for (let d = 0; d <= 180; d += 15) {
      for (const s of d ? [d, -d] : [0]) {
        const pose = {turn: turn + s, tilt, far: o.far, aim};
        if (clear(pose, pad)) return pose;
      }
    }
  }
  return {turn, tilt: 80, far: o.far, aim};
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

export function makeClose(spot, o = CLOSE, from = null) {
  let t = 0, near = null, low = o.tilt;
  return {
    step(dt, circle) {
      t += dt;
      const k = closeK(t, o);
      if (k === null) return null;
      // The Smiski walks, so the close pose moves with it, at the same turn.
      // When a house comes near the line to it, the camera rises over it, at
      // most 40 degrees a second, and comes down again when the way is
      // clear. It looks with each house a unit wider and taller than it is,
      // so it rises before the house is in the way. Going up never takes it
      // into a house, where turning round could.
      const at = spot(), aim = [at[0], at[1] + o.up, at[2]];
      if (!near) { near = closeAt(at, (from || circle).turn, 1, o); low = near.tilt; }
      let goal = near.tilt;
      const sees = tilt => clear({...near, tilt, aim}, 1);
      if (!sees(near.tilt)) { goal = 80; for (let tilt = near.tilt + 4; tilt < 80; tilt += 4) if (sees(tilt)) { goal = tilt; break; } }
      else if (near.tilt > low && sees(Math.max(low, near.tilt - 4))) goal = low;
      const most = 40 * dt;
      near = {...near, aim, tilt: near.tilt + Math.max(-most, Math.min(most, goal - near.tilt))};
      // Right against a tall wall even the top view is blocked. Up there the
      // camera is above every roof, so it may turn round to a clear side.
      if (near.tilt >= 66 && !sees(near.tilt)) {
        const to = closeAt(at, near.turn, 1, o), d = ((to.turn - near.turn) % 360 + 540) % 360 - 180;
        near.turn += Math.max(-most, Math.min(most, d));
      }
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
  };
}
