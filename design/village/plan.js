// The plan of the Smiski village, as plain values: where each thing stands,
// where a Smiski can walk, what it can do in each place, and who lives here.
// The town's shapes (town.js) and its life (life.js) are both made from this
// one file, so a path never runs through a house and a bush never grows on a
// path. It needs nothing else, not even three.js.
//
// x is to the right of the picture and z is towards the front of it. A turn
// of 0 faces the camera, and a turn of 90 degrees faces the right.

// ---- how big ----
export const TALL = 2;     // a standing Smiski on the glass of a 65 inch TV, in inches (Chris, 2026-10-06: 3 was "a little too big")
export const SIZE = 1.3;   // how tall a Smiski is in the town's own units, so it looks right beside a house

// ---- the island ----
// The town stands on an island in a blue sea. Chris, 2026-10-06, with a
// picture of the island of the game Tomodachi Life: "I want it like this
// angle exactly but the view is always slowly rotating around the island",
// then "larger and longer and have levels to it", and on 2026-10-07: "Make
// the island have more variance, like a different topography" and "Make it
// twice the size".
// So the island is about 60 units long and 37 deep (twice the ground of the
// one before), and its ground goes up and down:
//   the sea (SEA), three beaches, and a stone quay with a pier (QUAY);
//   the low ground (0): the main street, the square, the park, the harbour;
//   three soft hills on the low ground (KNOLLS);
//   the mountain at the back left: three steps (M1, M2, M3) and a rock peak,
//     with a stream that falls from step to step and runs to the sea;
//   the heights at the back right: two steps (P1, P2) with the lookout tower;
//   the lighthouse rock at the right end (L1);
//   a valley between the mountain and the heights, down to a beach at the back.
// high(x, z) gives the height a Smiski stands at in any place. The life of
// the town (life.js) knows nothing of heights: a Smiski walks on a flat map,
// and folk.js lifts it to the ground under its feet.
export const SEA = -1.5;
export const QUAY = -0.8;
export const TOP = 1.6;   // one step up: the first step of the mountain and of the heights
// The edge of the island's ground, seen from above: an oval (half as wide as
// `w`, half as deep as `d`) with a soft wobble, and places where it bulges
// out or draws in. Each wave is [how many times round, how strong, where it
// starts]. Each bump is [at this angle, this wide, this strong], angles in
// degrees: under the mountain, under the heights, the cove at the back, the
// cape at the right end, the bay at the front left, the front right.
// Angle 0 is the right end, 90 the front, 180 the left end, -90 the back.
export const LAND = {w: 29, d: 19, waves: [[2, 0.012, 0.5], [3, 0.022, 1.2], [5, 0.012, 2.1]],
  bumps: [[-128, 26, 0.09], [-50, 24, 0.09], [-90, 11, -0.10], [0, 11, 0.06], [128, 20, -0.07], [52, 18, 0.03]]};
const DEG = Math.PI / 180;
const wobble = a => {
  let w = LAND.waves.reduce((sum, [n, c, p]) => sum + c * Math.sin(n * a + p), 1);
  for (const [at, wide, by] of LAND.bumps) { const off = Math.atan2(Math.sin(a - at * DEG), Math.cos(a - at * DEG)) / (wide * DEG); w += by * Math.exp(-off * off); }
  return w;
};
// The point on the edge at angle a. k under 1 is a point further in.
export function shore(a, k = 1) {
  const w = wobble(a) * k;
  return [Math.cos(a) * LAND.w * w, Math.sin(a) * LAND.d * w];
}
// The same, with the angle in degrees: a place on a beach is given this way.
export const sand = (deg, k) => shore(deg * DEG, k);
// The angle of a place, and how far out it is: 1 on the edge, less on the island.
const angle = (x, z) => Math.atan2(z / LAND.d, x / LAND.w);
export function howFarOut(x, z) {
  return Math.hypot(x / LAND.w, z / LAND.d) / wobble(angle(x, z));
}
const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
// What the shore is like at each angle. Each stretch is [starts, is full
// from, is full to, ends], in degrees from -180 to 180. Between two stretches
// a headland of grass and rock reaches the water. The rest of the shore is a
// cliff. `right`, `left` and `back` are beaches.
export const COAST = {right: [22, 30, 58, 66], quay: [70, 76, 104, 110], left: [114, 122, 144, 152], back: [-102, -97, -83, -78]};
// Where the grass ends and where the water starts, as "how far out".
export const GRASS = {cliff: 1, right: 0.82, quay: 0.86, left: 0.80, back: 0.80};
export const WATER = {cliff: 1.05, beach: 1.09, quay: 1.02};
// The four short stone posts on the walk by the pier: degrees round the
// shore, each at 0.985 of the way out.
export const BOLLARDS = [78, 84, 96, 102];
// The rocks in the shallows under the cliffs, in six small groups of a big
// rock and two or three smaller ones: [degrees round, how far past the
// water's edge, size].
export const ROCKS = [
  [2, 0.07, 0.75], [3.6, 0.09, 0.4], [0.8, 0.1, 0.28],
  [-31, 0.06, 0.85], [-29, 0.08, 0.5], [-32.8, 0.09, 0.34], [-30, 0.11, 0.24],
  [-60, 0.08, 0.6], [-61.8, 0.1, 0.3],
  [-118, 0.07, 0.8], [-116, 0.09, 0.45], [-119.8, 0.1, 0.3],
  [168, 0.08, 0.7], [170, 0.1, 0.4], [166.4, 0.1, 0.28],
  [-165, 0.07, 0.55], [-166.8, 0.09, 0.3]];
export function coast(a) {
  const deg = a / DEG, on = ([a0, a1, b0, b1]) => smooth(a0, a1, deg) * (1 - smooth(b0, b1, deg));
  const r = on(COAST.right), q = on(COAST.quay), l = on(COAST.left), b = on(COAST.back);
  return {
    beach: r + l + b, quay: q,
    grass: 1 + (GRASS.right - 1) * r + (GRASS.quay - 1) * q + (GRASS.left - 1) * l + (GRASS.back - 1) * b,
    water: WATER.cliff + (WATER.beach - WATER.cliff) * (r + l + b) + (WATER.quay - WATER.cliff) * q,
  };
}
// The soft hills on the low ground: [x, z, how far each reaches, how high].
// The forest hill at the left end, the windmill's hill at the right, and a
// small rise by the harbour. Outside its reach a hill adds nothing at all, so
// the ground beside it is flat.
export const KNOLLS = [[-24.6, 5.4, 3.4, 2.0], [22.3, 6.3, 3.0, 1.5], [-3.9, 10.9, 2.3, 0.7]];
const knollAt = (x, z) => KNOLLS.reduce((y, [kx, kz, r, h]) => { const q = ((x - kx) ** 2 + (z - kz) ** 2) / (r * r); return q < 1 ? y + h * (1 - q) ** 2 : y; }, 0);
// The steps from the end of the cross street down to the quay, and the pier
// that goes on from the quay over the water.
export const STEPS = {x: 0, wide: 1.8, z0: 14.5, z1: 16.4};
export const PIER = {x: 0, wide: 1.5, z0: 18.3, z1: 24.6, y: QUAY};
// The little boats on the water: [x, z, turn, colour, size]. One lies by the
// pier, one off the quay, three off the beaches. Each sits in a dark patch of
// water (its shadow) with a light ring that grows out from it and fades.
export const BOATS = [[PIER.x + PIER.wide / 2 + 0.95, PIER.z1 - 2.3, 0.12, '#e4572e', 1], [-4.9, 20.6, 1.35, '#4f8fd6', 0.8], [...sand(47, 1.24), -0.9, '#f2c53d', 0.7],
  [...sand(-88, 1.2), 0.5, '#fbf1dc', 0.7], [...sand(137, 1.21), 2.2, '#ef8fb0', 0.75]];
// The boat's hull from above, half its width and half its length at size 1.
export const HULL = [0.6, 1.22];
// The ground with nothing built on it: the low ground, its soft hills, and
// the way down to the sea. No mountain, no heights, no stairs, no pier.
export function soil(x, z) {
  const a = angle(x, z), k = Math.hypot(x / LAND.w, z / LAND.d) / wobble(a), c = coast(a);
  let y = knollAt(x, z);
  if (k > c.grass) {
    // Down to the sea. A cliff falls in a curve. A beach slopes evenly. The
    // quay is a short wall down to a flat floor, and a wall into the water.
    const t = (k - c.grass) / (c.water - c.grass);
    if (t >= 1) y = SEA - (k - c.water) * Math.hypot(x, z) * 0.3;   // under the water the ground goes on down
    else {
      const cliff = y + (SEA - y) * t * t * (3 - 2 * t), beach = y + (SEA - y) * t;
      const floor = t < 0.14 ? y + (QUAY - y) * smooth(0, 0.14, t) : QUAY + (SEA - QUAY) * smooth(0.9, 1, t);
      y = (1 - c.beach - c.quay) * cliff + c.beach * beach + c.quay * floor;
    }
  }
  if (Math.abs(x - STEPS.x) < STEPS.wide / 2 && z > STEPS.z0 && z < STEPS.z1) y = QUAY * (z - STEPS.z0) / (STEPS.z1 - STEPS.z0);
  return y;
}

// ---- the high ground: flat steps with a wall round each ----
// Each step is a flat top at height `y`. Seen from above it is a box with
// round corners (`rx` by `rz` from its middle, `sq`: how square) and a soft
// wobble. Where it would reach past the island's edge it ends `keep` of the
// way out, so there the island falls to the sea as one high cliff. `wall` is
// what its side is made of.
const step = (name, x, z, rx, rz, y, more = {}) => ({name, x, z, rx, rz, y, sq: 3.5, waves: [[3, 0.012, 0.4], [5, 0.01, 1.7], [8, 0.006, 0.9]], keep: 0.975, wall: 'earth', ...more});
export const TIERS = [
  step('M1', -16.5, -10.8, 12, 7.4, TOP),                                // the mountain
  step('M2', -18.2, -12.1, 8.2, 4.8, 3.4, {keep: 0.955, wall: 'rock'}),
  step('M3', -19.9, -12.5, 4.7, 3.1, 5.2, {keep: 0.935, wall: 'rock'}),
  step('P1', 15.5, -10.4, 11, 5.8, TOP),                                 // the heights
  step('P2', 20.2, -11.0, 4.4, 3.4, 3.2, {keep: 0.955}),
  step('L1', 27.8, 0.4, 3.6, 3.3, 1.8, {sq: 2.4, keep: 0.965, wall: 'rock'}),   // the lighthouse rock
];
export const tierOf = name => TIERS.find(t => t.name === name);
const reach = (t, a) => (Math.abs(Math.cos(a) / t.rx) ** t.sq + Math.abs(Math.sin(a) / t.rz) ** t.sq) ** (-1 / t.sq) * t.waves.reduce((w, [n, c, p]) => w + c * Math.sin(n * a + p), 1);
export function inTier(t, x, z) {
  const lx = x - t.x, lz = z - t.z;
  return Math.hypot(lx, lz) < reach(t, Math.atan2(lz, lx)) && howFarOut(x, z) < t.keep;
}
// The edge of a step, as n points round it. Angle 0 is its right side, 90
// degrees its front.
export function rim(t, n = 240) {
  return Array.from({length: n}, (_, i) => rimAt(t, i / n * Math.PI * 2));
}
export function rimAt(t, a, inset = 0) {
  const r = reach(t, a) - inset;
  let x = t.x + Math.cos(a) * r, z = t.z + Math.sin(a) * r;
  const k = howFarOut(x, z), keep = t.keep - inset / 24;
  if (k > keep) { x *= keep / k; z *= keep / k; }
  return [x, z];
}
// The height of the highest step at a place. No step: far below everything.
export const tierAt = (x, z) => TIERS.reduce((y, t) => t.y > y && inTier(t, x, z) ? t.y : y, -Infinity);
const ground = (x, z) => Math.max(soil(x, z), tierAt(x, z));

// ---- stairs ----
// Stairs stand in front of a wall and climb to its top. Each is given by a
// point on the lower ground, the way to walk from there ([x, z], one unit
// long), and how long the stairs are. The wall is found by walking that way.
//   a, b    where the stairs start and where they reach the top
//   y0, y1  the height at each end; n: how many steps
//   foot, head   a point to stand on before the first step and after the last
const stairs = ([x, z], [dx, dz], long, wide = 1.1) => {
  const low = ground(x, z);
  let t = 0;
  while (t < 9 && ground(x + dx * t, z + dz * t) < low + 0.5) t += 0.01;
  const b = [x + dx * (t + 0.04), z + dz * (t + 0.04)], a = [b[0] - dx * long, b[1] - dz * long], y0 = ground(...a), y1 = ground(...b);
  return {a, b, wide, long, y0, y1, n: Math.max(1, Math.round((y1 - y0) / 0.2)), foot: [a[0] - dx * 0.45, a[1] - dz * 0.45], head: [b[0] + dx * 0.6, b[1] + dz * 0.6]};
};
export const STAIRS = [
  stairs([-12.0, -1.0], [0, -1], 3.0, 1.2),     // from the main street up to the mountain's first step
  stairs([-7.6, -14.6], [-1, 0], 3.1),          // up to its second step
  stairs([-12.6, -12.7], [-1, 0], 3.0),         // up to its top
  stairs([10.0, -2.0], [0, -1], 3.0, 1.6),      // from the main street up to the heights
  stairs([13.2, -10.2], [1, 0], 3.0),           // up to the tower's step
  stairs([22.0, 1.2], [1, 0], 2.7, 1.3),        // from the end of the main street up to the lighthouse
];
// The height of a stair at a place: each step is flat. Not on a stair: far below.
function stairAt(x, z) {
  let y = -Infinity;
  for (const s of STAIRS) {
    const dx = s.b[0] - s.a[0], dz = s.b[1] - s.a[1], t = ((x - s.a[0]) * dx + (z - s.a[1]) * dz) / (s.long * s.long);
    if (t <= 0 || t > 1 || Math.abs((x - s.a[0]) * dz - (z - s.a[1]) * dx) / s.long > s.wide / 2) continue;
    y = Math.max(y, s.y0 + Math.ceil(t * s.n - 1e-6) / s.n * (s.y1 - s.y0));
  }
  return y;
}
// The bridge of the main street over the stream: it rises `up` in its middle.
export const BRIDGE = {x0: -8.0, x1: -5.3, z: 1.2, wide: 1.9, up: 0.42};

// ---- more islands, the bridges to them, and the railway ----
// Chris, 2026-10-09: "there is too much railroad the islands should be
// forming a triangle with the railway between them". The town's island is
// at the front left and the city at the front right. Palm Key and the far
// village lie side by side at the back, a short bridge between them. The
// railway is a small ring with three sides in the water between the three,
// and stops once at each.
// A place on Palm Key or the far village is written where it was first
// drawn (Palm Key off the town's left end, the village behind the back
// beach) and moved with `onKey` or `onFar`, so each island moves as one piece.
const KEY_MOVE = [66, -53], FAR_MOVE = [52, -6.2];
const onKey = ([x, z, ...more]) => [x + KEY_MOVE[0], z + KEY_MOVE[1], ...more];
const onFar = ([x, z, ...more]) => [x + FAR_MOVE[0], z + FAR_MOVE[1], ...more];
// The banded house on top of Palm Key's hill, as in Chris's picture: a cube
// in blue and white bands (seven blue, seven white, blue at the foot), with
// a tall tan arch over a dark glass door on one face and a grey stone frame
// with a tall barred window on the next. `turn` puts the corner between
// those two faces at the front. Round it, in the house's own frame (x out of
// the face opposite the arch, z out of the face with the window): a white
// terrace off the arch, tan tiles before the window, steps down to a floor
// in a red and white pattern lower on the hill, a white lounge round a fire
// pit, two white benches on blue feet, a pile of rocks, and tall palms.
export const BANDED = {x: -57.9 + KEY_MOVE[0], z: 6.9 + KEY_MOVE[1], turn: Math.PI / 4, wide: 3.4, tall: 3.8, bands: 14,
  terrace: [-4.8, -2.1, -1.7, 3.4], tiles: [-1.7, 1.7, 2.4, 3.4],   // each [x0, z0, x1, z1]
  steps: [-5.8, -0.7, -4.8, 1.3], floor: [-8.0, -1.8, -5.8, 1.8], floorY: 1.1, lounge: [-4.0, 2.6],
  rocks: onKey([-57.6, 13.3]),
  // The white benches: [x, z, turn, the two points their seats are reached from].
  benches: [[-54.9, 9.9, Math.PI / 4, 'pk3', 'pk2'], [-53.1, 8.0, Math.PI / 4, 'pk2', 'pk2']].map(onKey),
  // The palms round it: [x, z, how tall, the way it leans].
  palms: [[-61.9, 6.4, 4.6, 0.4], [-60.6, 4.2, 5.4, 0.2], [-59.6, 12.6, 4.4, 0.5], [-56.9, 10.9, 5.6, 0.3], [-54.3, 5.2, 5.8, 0.2], [-53.2, 6.5, 5.0, 0.5], [-52.0, 9.6, 5.4, 0.3], [-51.4, 7.4, 4.6, 0.6]].map(onKey)};
// A place in the banded house's own frame, on the map.
export const bandedAt = (lx, lz) => [BANDED.x + lx * Math.cos(BANDED.turn) + lz * Math.sin(BANDED.turn), BANDED.z - lx * Math.sin(BANDED.turn) + lz * Math.cos(BANDED.turn)];
// Chris, 2026-10-08: "make multiple islands with bridges in between and a
// train that takes everyone places", "not too much forest", and a picture of
// a house in blue and white bands on a hill of dry grass among palms ("make
// the house look exactly like that").
// Two small islands lie behind the town's island: Palm Key, a low hill with
// the banded house on top, and the far village beside it. A foot bridge
// joins Palm Key to the town's back beach and another joins the two. A
// railway on posts runs in one ring over the water, and stops at a platform
// off the town's island, the city and the far village.
//
// Each island: its middle, half its size each way, the wobble of its shore
// (as LAND.waves), where its grass ends as "how far out" (sand lies beyond,
// all the way round), and its hills: [x, z, how far each reaches, how high,
// how wide its flat top is]. `pads` are level floors cut into a hill: [x, z,
// turn, half its size each way, its height, how wide the bank round it is].
const padOf = ([x0, z0, x1, z1], y, soft) => [...bandedAt((x0 + x1) / 2, (z0 + z1) / 2), BANDED.turn, (x1 - x0) / 2, (z1 - z0) / 2, y, soft];
export const ISLES = [
  {name: 'key', x: -56 + KEY_MOVE[0], z: 7 + KEY_MOVE[1], rx: 14, rz: 11, grass: 0.8, waves: [[2, 0.03, 0.4], [3, 0.03, 2.0], [5, 0.012, 1.1]], hills: [onKey([-57.5, 7.5, 8.6, 2.0, 4.4])], pads: [padOf(BANDED.floor, BANDED.floorY, 1.0)]},
  {name: 'far', x: -2 + FAR_MOVE[0], z: -43 + FAR_MOVE[1], rx: 14.5, rz: 9.5, grass: 0.84, waves: [[2, 0.025, 1.3], [3, 0.03, 0.2], [4, 0.012, 2.6]], hills: [onFar([7.2, -45.0, 4.2, 1.1, 1.2])]},
  // Chris, 2026-10-09: "another big island the same size as the main one with
  // different urban features". The city: as big as the town's island, flat,
  // paved where the town has grass (CITY says what stands on it).
  {name: 'city', x: 72, z: 4, rx: 28, rz: 18.5, grass: 0.9, urban: true, waves: [[2, 0.012, 0.8], [3, 0.018, 2.4], [5, 0.008, 0.3]], hills: []},
];
export const isleOf = name => ISLES.find(t => t.name === name);
export const ISLE_WATER = 1.06;   // where the water starts on such an island, as "how far out"
const isleWobble = (t, a) => t.waves.reduce((w, [n, c, p]) => w + c * Math.sin(n * a + p), 1);
// The point on an island's edge at angle a (0 is its right end, 90 degrees
// its front). k under 1 is a point further in.
export function isleShore(t, a, k = 1) {
  const w = isleWobble(t, a) * k;
  return [t.x + Math.cos(a) * t.rx * w, t.z + Math.sin(a) * t.rz * w];
}
export const isleSand = (name, deg, k) => isleShore(isleOf(name), deg * DEG, k);
// How far out a place is on an island: 1 on its edge, less on it.
export function isleOut(t, x, z) {
  const lx = (x - t.x) / t.rx, lz = (z - t.z) / t.rz;
  return Math.hypot(lx, lz) / isleWobble(t, Math.atan2(lz, lx));
}
// The island a place is on, or none.
export const isleAt = (x, z) => ISLES.find(t => isleOut(t, x, z) < ISLE_WATER);
// The ground of one island: level grass, its hills, and an even beach down
// to the sea all the way round. Under the water it goes on down.
export function isleSoil(t, x, z) {
  const k = isleOut(t, x, z);
  if (k >= ISLE_WATER) return SEA - (k - ISLE_WATER) * 6;
  let y = 0;
  for (const [hx, hz, reach, up, flat] of t.hills) {
    const q = Math.max(0, (Math.hypot(x - hx, z - hz) - flat) / (reach - flat));
    if (q < 1) y += up * (1 - q * q) ** 2;
  }
  for (const [px, pz, turn, hu, hv, py, soft] of t.pads || []) {
    const dx = x - px, dz = z - pz, u = dx * Math.cos(turn) - dz * Math.sin(turn), v = dx * Math.sin(turn) + dz * Math.cos(turn);
    const d = Math.hypot(Math.max(0, Math.abs(u) - hu), Math.max(0, Math.abs(v) - hv)) / soft;
    if (d < 1) y = py + (y - py) * d * d * (3 - 2 * d);
  }
  return k > t.grass ? y + (SEA - y) * (k - t.grass) / (ISLE_WATER - t.grass) : y;
}
// The ground with no deck on it: the town's island or another.
export function landAt(x, z) {
  let y = Math.max(soil(x, z), tierAt(x, z), stairAt(x, z));
  for (const t of ISLES) if (Math.abs(x - t.x) < t.rx * 1.4 && Math.abs(z - t.z) < t.rz * 1.4) y = Math.max(y, isleSoil(t, x, z));
  return y;
}
// The railway's ring: three straight sides and a curve at each corner. Its
// tip points to the front, into the water between the town's island and the
// city; its top side runs along the far village. `side` is how long a side
// is from corner to corner, `curve` how wide each curve is.
export const RING = {tip: [40.1, 0.94], side: 40, curve: 5};
const RING_UP = RING.side * Math.sqrt(3) / 2;
const RING_CORNERS = [RING.tip, [RING.tip[0] + RING.side / 2, RING.tip[1] - RING_UP], [RING.tip[0] - RING.side / 2, RING.tip[1] - RING_UP]];
// A stop on one of the ring's two slanting sides: its platform lies along
// the line, 1.25 from it on the island's side, and a walk runs to it from
// the land. `far` is how far from the tip the stop is, `out` the way from
// the line to the island, `walk` how long the walk is.
const stop = (corner, far, out, walk) => {
  const k = far / RING.side, on = [RING.tip[0] + (corner[0] - RING.tip[0]) * k, RING.tip[1] + (corner[1] - RING.tip[1]) * k];
  const mid = [on[0] + out[0] * 1.25, on[1] + out[1] * 1.25], along = [-out[1], out[0]];
  return {mid, plat: [-2.2, 2.2].map(d => [mid[0] + along[0] * d, mid[1] + along[1] * d]), walk: [0.55 + walk, 0.55].map(d => [mid[0] + out[0] * d, mid[1] + out[1] * d])};
};
const TOWN_STOP = stop(RING_CORNERS[2], 21.5, [-Math.sqrt(3) / 2, 0.5], 6.1), CITY_STOP = stop(RING_CORNERS[1], 16, [Math.sqrt(3) / 2, 0.5], 6.1);
// The wooden decks over the water: the foot bridges, and at each station a
// walk from the land out to the platform. A deck runs straight from `a`
// to `b`, `wide` across, from the height `ya` to `yb`, and rises `arch` more
// in its middle. An end on land is at the height of the ground there.
export const PLATFORM = 0.05;   // how high a platform is: level with the low ground
const deck = (name, a, b, wide, arch = 0, more = {}) => ({name, a, b, wide, arch, long: Math.hypot(b[0] - a[0], b[1] - a[1]), ya: landAt(...a), yb: landAt(...b), ...more});
export const DECKS = [
  deck('north', sand(-80.5, 0.93), onKey([-56.0, 16.7]), 2.0, 1.0),                        // the bridge from the back beach to Palm Key
  deck('mid', onKey([-45.2, 6.0]), onFar([-15.4, -43.0]), 2.0, 0.8),                       // the bridge from Palm Key to the far village
  // The town's station stands off the shore under the heights, where the
  // beach is a thin strip, so its walk is a boardwalk along that shore from
  // the wide end of the back beach.
  deck('townWalk', [14.5, -17.3], TOWN_STOP.walk[1], 1.6, 0, {yb: PLATFORM}),
  deck('townPlat', ...TOWN_STOP.plat, 1.3, 0, {ya: PLATFORM, yb: PLATFORM}),
  deck('farWalk', onFar([-12.0, -39.0]), onFar([-12.0, -29.4]), 1.5, 0, {yb: PLATFORM}),   // the far village's, on its side towards the town
  deck('farPlat', onFar([-14.2, -28.75]), onFar([-9.8, -28.75]), 1.3, 0, {ya: PLATFORM, yb: PLATFORM}),
  deck('east', sand(22, 0.95), [47.2, 5.0], 2.0, 1.0),                                     // the bridge to the city
  deck('cityWalk', ...CITY_STOP.walk, 1.6, 0, {yb: PLATFORM}),                             // the city's station, off its back left shore
  deck('cityPlat', ...CITY_STOP.plat, 1.3, 0, {ya: PLATFORM, yb: PLATFORM}),
];
export const deckOf = name => DECKS.find(d => d.name === name);
// The height of a deck at a place, or null off it.
export function deckAt(d, x, z) {
  const dx = d.b[0] - d.a[0], dz = d.b[1] - d.a[1], t = ((x - d.a[0]) * dx + (z - d.a[1]) * dz) / (d.long * d.long);
  if (t < 0 || t > 1 || Math.abs((x - d.a[0]) * dz - (z - d.a[1]) * dx) / d.long > d.wide / 2) return null;
  return d.ya + (d.yb - d.ya) * t + d.arch * Math.sin(Math.PI * t);
}
// The railway: the ring, on posts over the water. It is given as corners,
// each [x, z, how wide the curve there is], in the order the train runs:
// from the town's platform round the tip, up past the city's platform,
// along the far village's, and back down to the town's.
// `y` is the top of its deck: the floor of a car is level with a platform.
export const RAILWAY = {y: PLATFORM - 0.3, speed: 8, push: 3.5, stop: 9,
  corners: RING_CORNERS.map(([x, z]) => [x, z, RING.curve])};
// The line itself: a point every `step` units along it, straight between the
// corners and round at each one.
export const TRACK = (() => {
  const C = RAILWAY.corners, n = C.length, raw = [];
  for (let i = 0; i < n; i++) {
    const [px, pz, r] = C[i], [ax, az] = C[(i + n - 1) % n], [bx, bz] = C[(i + 1) % n];
    const ux = px - ax, uz = pz - az, ul = Math.hypot(ux, uz), vx = bx - px, vz = bz - pz, vl = Math.hypot(vx, vz);
    const u = [ux / ul, uz / ul], v = [vx / vl, vz / vl], turn = Math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]);
    const cut = r * Math.tan(Math.abs(turn) / 2), side = Math.sign(turn) || 1;
    const from = [px - u[0] * cut, pz - u[1] * cut], mid = [from[0] - u[1] * r * side, from[1] + u[0] * r * side];
    const a0 = Math.atan2(from[1] - mid[1], from[0] - mid[0]), steps = Math.max(2, Math.ceil(Math.abs(turn) * r / 0.2));
    for (let k = 0; k <= steps; k++) raw.push([mid[0] + Math.cos(a0 + turn * k / steps) * r, mid[1] + Math.sin(a0 + turn * k / steps) * r]);
  }
  // Even steps all the way round.
  const step = 0.2, pts = [raw[0]];
  let left = step;
  for (let i = 0; i < raw.length; i++) {
    let [x, z] = raw[i];
    const [bx, bz] = raw[(i + 1) % raw.length];
    let d = Math.hypot(bx - x, bz - z);
    while (d >= left) { x += (bx - x) / d * left; z += (bz - z) / d * left; d -= left; left = step; pts.push([x, z]); }
    left -= d;
  }
  if (Math.hypot(pts[pts.length - 1][0] - pts[0][0], pts[pts.length - 1][1] - pts[0][1]) < step / 2) pts.pop();
  return {pts, step, long: pts.length * step};
})();
// Where the line is `s` units along it: [x, z, the turn a car faces there].
export function railAt(s) {
  const n = TRACK.pts.length, f = ((s / TRACK.step) % n + n) % n, i = Math.floor(f), t = f - i, a = TRACK.pts[i], b = TRACK.pts[(i + 1) % n];
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, Math.atan2(b[0] - a[0], b[1] - a[1])];
}
// The train: an engine and two open cars. Each is `long`; `gap` is from the
// middle of one to the middle of the next. A car has four seats, two and
// two: [to the car's right, towards its front]. `floor` is how high a car's
// floor is over the deck of the line.
export const TRAIN = {long: 2.3, wide: 1.0, gap: 2.6, cars: 2, floor: 0.3, seats: [[-0.24, 0.5], [0.24, 0.5], [-0.24, -0.45], [0.24, -0.45]]};
// Is a place on the deck of the line? (A point of the line is near, found
// through a table of the squares the line crosses.)
const NEAR_RAIL = new Map(), railCell = (x, z) => Math.floor(x / 2) * 1000 + Math.floor(z / 2);
TRACK.pts.forEach((p, i) => { const k = railCell(...p); NEAR_RAIL.has(k) ? NEAR_RAIL.get(k).push(i) : NEAR_RAIL.set(k, [i]); });
export function onRail(x, z, wide = 0.62) {
  for (const dx of [-2, 0, 2]) for (const dz of [-2, 0, 2]) {
    for (const i of NEAR_RAIL.get(railCell(x + dx, z + dz)) || []) if (Math.hypot(TRACK.pts[i][0] - x, TRACK.pts[i][1] - z) < wide) return true;
  }
  return false;
}
// The stations, in the order the train stops at them: the named point in
// the middle of its platform, where that is, and how far along the line the
// engine stands when the two cars are at the platform.
const station = (name, node, at) => {
  let s = 0, best = Infinity;
  TRACK.pts.forEach(([x, z], i) => { const d = Math.hypot(x - at[0], z - at[1]); if (d < best) { best = d; s = i * TRACK.step; } });
  return {name, node, at, s: (s + TRAIN.gap * 1.5) % TRACK.long};
};
export const STATIONS = [station('town', 'st1', TOWN_STOP.mid), station('city', 'st4', CITY_STOP.mid), station('far', 'st3', onFar([-12.0, -28.75]))];
export const stationOf = name => STATIONS.find(st => st.name === name);
// Where seat `n` is when the engine is `s` along the line: [x, y, z, the turn
// a rider faces]. Seats 0 to 3 are in the first car, 4 to 7 in the second.
export function seatAt(s, n) {
  const car = Math.floor(n / TRAIN.seats.length), [side, fore] = TRAIN.seats[n % TRAIN.seats.length];
  const [x, z, turn] = railAt(s - TRAIN.gap * (car + 1) + fore), fx = Math.sin(turn), fz = Math.cos(turn);
  return [x + fz * side, RAILWAY.y + TRAIN.floor, z - fx * side, turn];
}

// Off the middle of the town's island: only there are there decks, the line
// of the train and other islands, so only there are they looked for.
const outThere = (x, z) => x < -24 || z < -13 || x > 21;
// What a Smiski stands on: the ground, a step of the high ground, a stair,
// the bridge, the deck of the pier, another island, or a deck over the water.
export function high(x, z) {
  let y = Math.max(soil(x, z), tierAt(x, z), stairAt(x, z));
  if (Math.abs(z - BRIDGE.z) < BRIDGE.wide / 2 && x > BRIDGE.x0 && x < BRIDGE.x1) y = Math.max(y, BRIDGE.up * Math.sin(Math.PI * (x - BRIDGE.x0) / (BRIDGE.x1 - BRIDGE.x0)));
  if (Math.abs(x - PIER.x) < PIER.wide / 2 && z > PIER.z0 && z < PIER.z1) y = Math.max(y, PIER.y);
  if (outThere(x, z)) {   // only out there are there more islands and decks
    for (const t of ISLES) if (Math.abs(x - t.x) < t.rx * 1.4 && Math.abs(z - t.z) < t.rz * 1.4) y = Math.max(y, isleSoil(t, x, z));
    for (const d of DECKS) { const h = deckAt(d, x, z); if (h !== null) y = Math.max(y, h); }
    // The line itself counts as level with a platform, so a rider's height
    // has no step in it as it gets on or off. Nobody walks there (`wrongAt`).
    if (y < PLATFORM && onRail(x, z, 0.75)) y = PLATFORM;
  }
  return y;
}

// ---- the water on the island ----
// The pond in the park, and the stream. The stream starts in a small lake on
// top of the mountain, falls from step to step, runs under the bridge of the
// main street and through the pond, and crosses the left beach to the sea.
// Each point of it is [x, z, how wide the stream is there]. Where it crosses
// a wall there is a waterfall (town.js finds those places).
export const POND = {x: -6.6, z: 5.4, r: 1.9, squash: 0.72};
export const RIVER = [
  [-18.2, -11.3, 0.6], [-16.6, -11.3, 0.6], [-14.9, -11.3, 0.6],                                     // on top of the mountain, to the first fall
  [-14.0, -11.0, 0.65], [-12.4, -10.0, 0.65], [-9.9, -9.6, 0.7],                                     // over the second step, to the second fall
  [-8.9, -9.3, 0.8], [-7.8, -8.0, 0.8], [-7.0, -6.4, 0.8], [-6.7, -4.5, 0.9],                        // out of the pool, to the third fall
  [-6.75, -3.6, 1.2], [-6.95, -2.4, 1.3], [-6.55, -0.4, 1.3], [-6.6, 1.2, 1.3], [-6.75, 2.8, 1.3], [-6.6, 4.3, 1.3],   // the low ground, under the bridge
  [-6.6, 5.4, 1.3], [-7.7, 6.5, 1.3],                                                                // through the pond
  [-8.3, 8.4, 1.4], [-9.8, 10.8, 1.5], [-12.4, 13.2, 1.8], [-15.2, 15.6, 2.3], [-17.6, 17.8, 2.8],   // to the sea
];
// Still water on the mountain: the lake on top, and the pool under the second fall. [x, z, how far it reaches]
export const POOLS = [[-18.2, -11.3, 0.95], [-8.9, -9.3, 1.2]];
// How far a place is from the nearest water of the stream, the pools and the
// pond. Under 0 it is in the water.
export function waterAt(x, z) {
  let d = (Math.hypot((x - POND.x) / POND.r, (z - POND.z) / (POND.r * POND.squash)) - 1) * POND.r * POND.squash;
  for (let i = 0; i < RIVER.length - 1; i++) {
    const [ax, az, aw] = RIVER[i], [bx, bz, bw] = RIVER[i + 1], dx = bx - ax, dz = bz - az;
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz)));
    d = Math.min(d, Math.hypot(x - ax - dx * t, z - az - dz * t) - (aw + (bw - aw) * t) / 2);
  }
  for (const [px, pz, r] of POOLS) d = Math.min(d, Math.hypot(x - px, z - pz) - r);
  return d;
}

// ---- the tall things, and what lies off the shore ----
export const TOWER = [20.2, -10.9];     // the lookout tower, on the top step of the heights
export const LIGHT = [28.2, -0.2];      // the lighthouse, on its rock at the right end
export const PEAK = [-20.6, -13.0];     // the rock peak on top of the mountain
export const MILL = [22.6, 6.6];        // the windmill, on its hill
// Small islands off the shore: [x, z, how far each reaches].
export const ISLETS = [[-24.6, 15.8, 1.7], [30.6, -9.4, 1.2]];
// The far hill: the giant TJ asleep out at sea, behind the city and to the
// right of the far village (HOW.md, "TJ in two sizes"; it lay off the
// lighthouse until the city and the railway took that water). It is
// not in `extent()`, so the camera's fit and a Smiski's size never change for
// it. `size` is how many town units one unit of folk.js `makeHill` is, and
// `turn` lays its long side across the picture, head to the right.
export const HILL = {x: 86, z: -40, size: 2.3, turn: 0};
// On a day whose `hill.does` is `ear`, `eye`, `tail` or `head`, the far hill
// does that one slow thing once every `every` seconds, for `for` seconds,
// starting `at` seconds into the round (FS002d).
export const HILL_MOVE = {every: 120, for: 5, at: 60, does: ['ear', 'eye', 'tail', 'head']};
// How far into its move the far hill is at `s` seconds of the page's clock:
// 0 at rest, up to 1 in the middle of the move, and back to 0 at its end.
export function hillMove(does, s) {
  if (!HILL_MOVE.does.includes(does) || !Number.isFinite(s)) return 0;
  const t = ((s - HILL_MOVE.at) % HILL_MOVE.every + HILL_MOVE.every) % HILL_MOVE.every;
  return t < HILL_MOVE.for ? Math.sin(Math.PI * t / HILL_MOVE.for) ** 2 : 0;
}

// ---- the camera ----
// It circles the island and looks down on it, through a long lens, so a
// Smiski at the back is nearly as big as one at the front.
//   tilt   how far down it looks, in degrees
//   lens   how much it sees from top to bottom, in degrees
//   turn   degrees a second: one time round the island takes five minutes
//   fill   how much of the picture the island may take: to this share of the
//          half width at each side, and from `top` to `bottom` of the height
//   haze   the sea fades into the sky from this far behind the island's far
//          shore to that far
// The island is long, so the camera comes closer when it sees the long side
// and goes back when it looks along it: the whole island, the top of the
// tower and the end of the pier stay just inside the picture all the way
// round (orbit.js works that out). That fixes how big a Smiski is. On this
// island it is about 1 to 1.2 inches on a 65 inch TV. (TALL, 2 inches, was
// the rule for the first, small island.)
export const TILT = 23;
export const ORBIT = {tilt: TILT, lens: 20, turn: 1.2, fill: {side: 0.955, top: 0.045, bottom: 0.96}, haze: [2, 18]};
// The points that must stay in the picture: the waterline all the way round,
// the end of the pier, the small islands, and the tops of the tall things.
export function extent() {
  const pts = [], top = name => tierOf(name).y;
  for (let i = 0; i < 160; i++) { const a = i / 160 * Math.PI * 2, [x, z] = shore(a, coast(a).water); pts.push([x, SEA, z]); }
  pts.push([PIER.x - PIER.wide / 2, PIER.y, PIER.z1 + 0.3], [PIER.x + PIER.wide / 2, PIER.y, PIER.z1 + 0.3]);
  for (const [x, z, r] of ISLETS) pts.push([x - r, SEA, z], [x + r, SEA, z], [x, SEA, z - r], [x, SEA, z + r], [x, SEA + 3.2, z]);
  pts.push([TOWER[0], top('P2') + 7.0, TOWER[1]], [LIGHT[0], top('L1') + 5.5, LIGHT[1]], [PEAK[0], top('M3') + 3.7, PEAK[1]], [MILL[0], 1.5 + 4.9, MILL[1]], [0, 4.8, -9.3]);
  // The two more islands' waterlines, the top of the banded house's palms, and the railway with a train on it.
  for (const t of ISLES) for (let i = 0; i < 48; i++) { const [x, z] = isleShore(t, i / 48 * Math.PI * 2, ISLE_WATER); pts.push([x, SEA, z]); }
  pts.push([BANDED.x, 2.0 + BANDED.tall + 2.6, BANDED.z], [76.4, 22, 0.4]);   // the top of the city's tall tower (CITY.tower, which comes later)
  for (const [x, z] of RAILWAY.corners) pts.push([x, RAILWAY.y + 1.6, z]);
  return pts;
}
// The middle of all that, seen from above: the camera circles this point.
export const MIDDLE = (() => {
  const pts = extent(), xs = pts.map(p => p[0]), zs = pts.map(p => p[2]);
  return [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...zs) + Math.max(...zs)) / 2];
})();

// ---- the streets and the things on the ground ----
export const MAIN = {z: 1.2, wide: 1.7, from: -23.8, to: 21.3};                // the main street, from left to right
export const CROSS = {x: 0, wide: 1.5, back: -6.4, front: 14.6};               // the cross street, from the hall to the steps of the quay
export const UPPER = {z: -7.6, wide: 1.2, from: 5.9, to: 12.9};                // the upper street, on the heights
export const PROM = {z: 14.0, wide: 1.2, from: -9.8, to: 11.7};                // the walk along the harbour, from beach to beach
export const SQUARE = {x: 0, z: 1.2, r: 3.0};                                  // where the two streets meet, around the fountain
export const SKATE = {x: 7.6, z: 5.6, w: 5.8, d: 3.4};                         // the skate spot: a smooth court
// The ramp on the court. It starts at [x, z] and rises along `turn` (towards
// the back right) for `long` units, to `high`. It is `wide` across.
export const RAMP = {x: 8.5, z: 5.0, turn: Math.PI / 4, long: 1.5, wide: 1.3, high: 0.55};
export const RAIL = {x0: 5.15, x1: 6.85, z: 6.65, y: 0.3};          // the bar to slide on
// The market: three stalls beside the cross street. Each is [x, z, the turn it faces].
export const STALLS = [[2.25, 6.3, -Math.PI / 2], [2.25, 8.1, -Math.PI / 2], [2.25, 9.9, -Math.PI / 2]];
// The playground left of the pond: the swing (two seats), the slide and the
// sandbox, on a bed of sand ([x0, z0, x1, z1]).
export const PLAY = {swing: [-12.5, 4.5], slide: [-11.3, 6.0], sand: [-13.0, 6.0], bed: [-14.2, 3.5, -10.5, 6.9]};
// The fields by the windmill: [x0, z0, x1, z1, what grows there].
export const FIELDS = [[13.3, 6.9, 15.9, 10.5, 0], [16.5, 6.9, 19.0, 9.3, 1]];
// White fences along the edge of a step: [the step, from this angle, to that
// angle], in degrees round the step's middle (90 is its front).
export const FENCES = [['M1', 34, 148], ['M2', 20, 150], ['M3', 10, 165], ['P1', 30, 152], ['P2', -25, 205], ['L1', -160, 160]];
// Each house: where it stands, its shape, how many floors, and its colours
// (a number picks one from the palette).
//   kind: 'gable' (a roof with two slopes), 'peak' (four slopes to a point),
//         'cap' (a mushroom cap) or 'flat' (a flat roof with things on it)
//   turn: a house on the front side of the main street faces the back, so
//         the island has doors on both sides
//   shop: an awning over its front window
//   use:  'hall'; a house without one is a home
const house = (x, z, kind, floors, wall, roof, more = {}) => ({x, z, turn: 0, kind, floors, wall, roof, w: kind === 'cap' ? 1.4 : 1.7, d: 1.5, size: 1, ...more});
const BACK = {turn: Math.PI};
export const HOUSES = [
  house(0, -9.3, 'peak', 2, 0, 2, {size: 1.2, use: 'hall'}),                                          // the hall, in the valley
  house(-21.4, -5.9, 'gable', 1, 4, 6), house(-17.6, -5.9, 'peak', 1, 1, 1), house(-13.8, -5.9, 'gable', 2, 2, 3),   // the row on the mountain's first step
  house(-13.4, -15.0, 'gable', 1, 0, 4),                                                              // the hut on its second step
  house(6.9, -10.0, 'gable', 2, 5, 5), house(10.4, -10.0, 'peak', 1, 7, 0), house(8.6, -13.7, 'flat', 2, 6, 7),    // the heights
  // the back side of the main street, left of the square and right of it
  house(-3.4, -1.9, 'cap', 1, 1, 2), house(-9.5, -1.9, 'gable', 1, 0, 0), house(-15.3, -1.9, 'flat', 2, 5, 5), house(-18.2, -1.9, 'peak', 1, 2, 3),
  // the front side of the main street, at the left
  house(-16.4, 4.3, 'gable', 1, 1, 1, BACK), house(-19.8, 4.4, 'cap', 1, 5, 0, BACK),
  house(3.4, -1.9, 'peak', 1, 2, 1), house(7.0, -1.9, 'cap', 1, 0, 4), house(13.6, -1.9, 'gable', 1, 7, 6, {shop: 0}), house(16.8, -1.9, 'peak', 2, 6, 7), house(19.8, -1.9, 'gable', 1, 4, 3),
  // the front side of the main street, at the right
  house(13.2, 4.4, 'cap', 1, 5, 0, BACK), house(16.0, 4.1, 'gable', 1, 0, 2, BACK),
  // the harbour row: two houses that face the sea
  house(3.6, 11.9, 'gable', 1, 3, 5, {shop: 1}), house(6.8, 11.9, 'flat', 2, 4, 1),
  // the far village's six houses (W001): homes 23 to 28, on the island at
  // the back. Written where the village was first drawn, moved with onFar.
  ...[
    house(-8.8, -46.4, 'gable', 1, 2, 6), house(-5.2, -46.5, 'cap', 1, 5, 2), house(1.4, -46.6, 'peak', 2, 7, 3),
    house(-8.4, -39.9, 'gable', 1, 0, 1, BACK), house(-3.9, -39.7, 'flat', 2, 3, 5, BACK), house(4.6, -39.9, 'cap', 1, 6, 0, BACK),   // a step in from the hill's foot, so it stands flat
  ].map(h => ({...h, x: h.x + FAR_MOVE[0], z: h.z + FAR_MOVE[1], far: true})),
];
export const TOWN_HOUSES = 23;   // houses 0 to 22 stand on the town's island; the rest are on other islands
export const HALL = 0;
export const HOMES = HOUSES.map((h, i) => i).filter(i => !HOUSES[i].use);
export const HOUSE = 1.3;   // how big a house is beside a Smiski
// A doorway, in a house's own units: as wide and as tall as a Smiski needs
// to walk through it.
export const DOOR = {w: 0.56, h: 1.05};
export const LAMPS = [
  [-21.6, 0.1], [-17.0, 0.1], [-13.4, 0.1], [-8.7, 0.1], [-4.9, 0.1], [4.9, 0.1], [8.6, 0.1], [11.4, 0.1], [15.0, 0.1], [18.2, 0.1],   // the main street
  [-2.7, -1.6], [2.7, -1.6], [-1.2, 6.0], [-1.2, 8.9], [-1.2, 11.8], [-1.3, -4.0],                                                       // the square and the cross street
  [-7.8, 14.9], [-1.6, 14.9], [1.6, 14.9], [4.8, 14.9], [10.2, 14.9],                                                                   // the harbour walk
  [7.8, -6.7], [11.4, -6.7], [-15.9, -3.95], [-19.7, -3.95], [-5.4, -13.4],                                                              // the heights and the mountain
  [-6.0, 17.2], [6.0, 17.2],                                                                                                            // the quay
  ...[[-48.6, 6.6], [-55.3, 12.9], [-56.9, 0.4]].map(onKey),                                                                            // Palm Key
  ...[[-3.6, -44.5], [-0.4, -44.5], [-8.4, -44.0], [4.0, -44.1], [-13.5, -44.0], [1.2, -37.0]].map(onFar),                              // the far village
  ...[[-14.5, 9.3], [-6, 9.3], [6.6, 9.3], [-19.0, -1.3], [-11.85, -1.3], [-7.0, -1.3], [1.4, -6.4], [7.0, -1.3], [-1.4, -11.6], [1.4, -11.6], [-22.5, -1.4], [-22.5, 1.6], [4.0, 6.2]].map(([x, z]) => [72 + x, 4 + z]),   // the city
];
// The far village's houses: the ones in HOUSES that stand on the far
// island. Since W001 they are open homes (23 to 28) with doors like the
// town's; town.js reads this list only to keep bushes and trees off them.
export const FAR_HOUSES = HOUSES.filter(h => h.far);
// The far village's own benches, as BENCHES.
export const FAR_BENCHES = [[-2.0, -41.4, Math.PI, 'fv3', 'fv3'], [7.4, -43.6, Math.PI / 2, 'fv7', 'fv6']].map(onFar);
// ---- the city (Chris, 2026-10-09: "another big island the same size as
// the main one with different urban features") ----
// Everything here is in the city's own frame: x from its middle to the
// right, z to the front. `cityAt` puts such a place on the map. Three
// streets run left to right (the middle one, the avenue, from the bridge to
// the stadium) and four run front to back. Between them stand the blocks.
export const cityAt = (lx, lz) => [72 + lx, 4 + lz];
export const CITY = {
  across: [-16, -8, 0, 8], along: [-7, 0, 7],   // the streets: those that run front to back at these x, those left to right at these z (0 is the avenue)
  street: 1.5, avenue: 2.0,                     // how wide
  prom: [10.5, -17, 12.5],                      // the walk along the sea: its z, and from x to x
  // The buildings: [x, z, wide, deep, floors, kind, wall colour]. A kind is
  // 'flats' (rows of windows and a tank on the roof), 'glass' (an office in
  // glass, a white line at each floor), 'brick' (a grid of windows), or
  // 'shop' (low, a big window and an awning, its front to the avenue).
  buildings: [
    [-13.4, -3.5, 2.8, 4.6, 6, 'flats', '#f2c9a7'], [-10.4, -3.5, 2.6, 4.6, 8, 'flats', '#cfe0ef'],
    [-5.3, -4.0, 2.8, 3.4, 13, 'glass', '#6fa8d6'], [-2.3, -3.0, 2.2, 3.6, 9, 'glass', '#89c2b9'],
    [-13.9, 2.4, 1.9, 2.4, 2, 'shop', '#f6dde0'], [-12.0, 2.4, 1.9, 2.4, 2, 'shop', '#fbefc4'], [-10.1, 2.4, 1.9, 2.4, 2, 'shop', '#e3ecdf'], [-12.0, 5.0, 5.8, 1.6, 4, 'brick', '#c8735a'],
    [-5.0, 3.5, 3.4, 3.4, 18, 'glass', '#5d93cf'], [-2.0, 2.4, 1.8, 2.4, 10, 'brick', '#d98c6a'], [-2.0, 5.0, 1.8, 1.6, 6, 'flats', '#ece3f3'],
    [-13.6, -9.8, 3.4, 2.6, 3, 'brick', '#b8664f'], [-9.8, -9.9, 3.2, 2.6, 5, 'flats', '#fbf1dc'], [-5.6, -9.9, 3.2, 2.6, 4, 'flats', '#dfe8f2'],
    [15.5, 9.4, 3.0, 2.4, 11, 'flats', '#f6f1e6'], [-20.0, -6.8, 3.0, 2.6, 6, 'brick', '#c8735a'], [10.0, -10.6, 3.6, 2.0, 2, 'brick', '#a8b4c0'],
  ],
  tower: [4.4, -3.6],                 // the city's tall tower, in the middle of the plaza
  plaza: [0.9, -6.1, 7.1, -0.9],      // [x0, z0, x1, z1]
  park: [0.9, 0.9, 7.1, 6.1],
  hall: [4.2, -9.9, 4.6, 2.8],        // the station hall: x, z, wide, deep
  stadium: [16.6, 0.3, 6.2, 5.0],     // its middle, and half its size each way
  yard: [13.4, -10.4, 18.6, -6.4],    // the harbour's yard of containers
  crane: [16.8, -8.4],
  wheel: [-11.0, 13.2],               // the big wheel by the sea
  stop: [-19.6, -1.9],                // the bus stop on the landing from the bridge
  cafe: [[1.6, 8.8], [3.6, 8.8], [5.6, 8.8]],   // café tables between the street and the walk by the sea
};
// The city's ground plan as boxes nobody walks into: [x0, z0, x1, z1, name], on the map.
export const CITY_BLOCKS = (() => {
  const box = (lx, lz, w, d, name) => [...cityAt(lx - w / 2, lz - d / 2), ...cityAt(lx + w / 2, lz + d / 2), name];
  const [sx, sz, srx, srz] = CITY.stadium, [y0, y1] = [cityAt(CITY.yard[0], CITY.yard[1]), cityAt(CITY.yard[2], CITY.yard[3])];
  return [...CITY.buildings.map(([lx, lz, w, d]) => box(lx, lz, w, d, 'building')), box(CITY.hall[0], CITY.hall[1], CITY.hall[2], CITY.hall[3], 'station hall'),
    [...y0, ...y1, 'container yard'], box(CITY.wheel[0], CITY.wheel[1] - 0.4, 3.4, 2.4, 'big wheel'), box(CITY.stop[0], CITY.stop[1], 1.7, 0.7, 'bus stop'),
    box(sx, sz, srx * 1.42, srz * 1.42, 'stadium')];   // the stadium's middle box; its round ends are in STADIUM_AT
})();
const inStadium = (x, z) => { const [lx, lz, rx, rz] = CITY.stadium, [cx, cz] = cityAt(lx, lz); return ((x - cx) / rx) ** 2 + ((z - cz) / rz) ** 2 < 1; };
const cityBlockAt = (x, z) => x > 40 && (CITY_BLOCKS.find(([x0, z0, x1, z1, n]) => n !== 'stadium' && x > x0 && x < x1 && z > z0 && z < z1) || (inStadium(x, z) ? [0, 0, 0, 'stadium'] : null));
// The benches: [x, z, turn, the two points its seats are reached from].
export const BENCHES = [
  [10.2, 3.2, -0.25, 'k4', 'k3'], [-12.3, 7.7, Math.PI, 'w1', 'w1'],            // behind the skate spot, by the playground
  [3.3, -12.4, Math.PI, 'vd', 'vc'], [-5.5, -10.0, Math.PI / 2, 'm3', 'm4'],     // in the valley, on the mountain's first step
  [18.9, -12.9, 2.9, 'x6', 'x5'], [26.2, -1.5, 2.5, 't0', 't0'],                // by the tower, by the lighthouse
  [3.3, 17.9, 0, 'y1', 'y2'], [-4.8, 14.8, 0, 'dw2', 'dw1'], [8.0, 14.8, 0, 'de2', 'de3'],   // on the quay, on the harbour walk
];
export const SEAT = 0.335;   // how high a bench seat and the rim of the fountain are

const ahead = turn => [Math.sin(turn), Math.cos(turn)];   // the way a thing with this turn faces, as [x, z]

// The door of each house: where it is, the way it faces, the point in front
// of it where a Smiski stops, and a point inside the house.
export const doorOf = ({x, z, turn, kind, d, size}) => {
  const k = HOUSE * size, lx = kind === 'cap' ? 0 : -0.3 * k, lz = (kind === 'cap' ? 0.7 : d / 2) * k;
  const c = Math.cos(turn), s = Math.sin(turn), at = [x + lx * c + lz * s, z - lx * s + lz * c];
  return {at, turn, front: [at[0] + s * 0.55, at[1] + c * 0.55], inside: [at[0] - s * 0.8, at[1] - c * 0.8]};
};
export const DOORS = HOUSES.map(doorOf);

// ---- where a Smiski can walk ----
// Named points, and the straight ways between them. Every way is clear: no
// house, lamp, tree, bench or wall is on it, and no bush grows on it. A way
// that crosses the stream gets stepping stones (town.js puts them there).
export const NODES = {
  // the main street, from the middle to the left end and to the right end
  l1: [-3.4, 1.2], l2: [-5.0, 1.2], l3: [-8.2, 1.2], l4: [-9.9, 1.2], l5: [-12.0, 1.2], l6: [-15.7, 1.2], l7: [-18.6, 1.2], l8: [-19.8, 1.2], l9: [-22.0, 1.2], vl: [-23.6, 1.2],
  r1: [3.0, 1.2], r2: [5.0, 1.2], r3: [7.0, 1.2], r4: [10.0, 1.2], r5: [13.2, 1.2], r6: [16.4, 1.2], r7: [19.4, 1.2], vr: STAIRS[5].foot,
  // the ring around the fountain
  qn: [0, -0.85], qne: [1.45, -0.25], qe: [2.05, 1.2], qse: [1.45, 2.65], qs: [0, 3.25], qsw: [-1.45, 2.65], qw: [-2.05, 1.2], qnw: [-1.45, -0.25],
  // the cross street: back to the hall, and forward to the steps of the quay
  c0: [0, -6.4], c1: [0, -4.5], c2: [0, -2.6], c3: [0, 5.0], c4: [0, 6.9], c5: [0, 8.6], c6: [0, 10.4], c7: [0, 12.2], c8: [0, 14.0], c9: [0, 14.5],
  // the harbour walk, from left to right
  dw3: [-9.3, 14.0], dw2: [-6.4, 14.0], dw1: [-3.2, 14.0], de1: [3.2, 14.0], de2: [6.4, 14.0], de3: [9.2, 14.0], de4: [11.3, 14.0],
  // the valley: round the hall, and on to the beach at the back
  va: [-2.7, -7.2], vb: [-3.0, -10.6], vc: [0, -12.3], vd: [3.0, -10.6], ve: [2.7, -7.2], bb0: [0, -14.2], bb1: sand(-96, 0.9), bb2: sand(-84, 0.9),
  // the mountain: its first step (m), its second (n) and its top (o)
  ma: STAIRS[0].foot, m0: STAIRS[0].head, m1: [-9.6, -4.7], m2: [-9.0, -6.3], m3: [-6.2, -8.3], m4: [-6.4, -11.2], m5: STAIRS[1].foot, mv: [-24.0, -5.3],
  n0: STAIRS[1].head, n1: STAIRS[2].foot, n2: [-11.5, -11.0], n3: [-12.2, -13.6],
  o0: STAIRS[2].head, o1: [-16.2, -10.4], o2: [-18.2, -10.05], o3: [-17.2, -13.9],
  // the heights: the stairs up, the upper street, the lane to the back house, the garden, and the ring round the tower
  ga: STAIRS[3].foot, gb: STAIRS[3].head, e1: [6.6, -7.6], ea: [8.65, -7.6], e2: [10.0, -7.6], e3: [12.3, -7.6], gl: [8.65, -11.9], g3: STAIRS[4].foot, gv: [13.4, -13.2],
  x0: STAIRS[4].head, x1: [18.2, -8.9], x2: [20.6, -8.7], x3: [22.2, -9.8], x4: [21.8, -11.6], x5: [20.2, -12.9], x6: [18.0, -12.3],
  // the lighthouse rock
  t0: STAIRS[5].head, t1: [26.6, 2.2], t2: [29.0, 2.0], t3: [29.9, 0.5],
  // around the pond, and the playground left of it
  pa: [-9.6, 5.4], pb: [-8.75, 7.15], pc: [-6.6, 7.9], pd: [-4.5, 7.15], pe: [-3.6, 5.4], pf: [-4.5, 3.6], ph: [-8.9, 3.7], pp: [-11.3, 3.6],
  // around the skate spot
  k1: [4.1, 3.2], k2: [7.0, 2.8], k3: [9.0, 2.5], k4: [11.4, 2.65], k5: [11.4, 5.6], k6: [9.1, 7.75], k7: [7.6, 8.0], k8: [4.1, 7.0], k9: [4.0, 5.1],
  // the left bank of the stream, the fields, the windmill's hill and the forest hill
  w1: [-10.9, 9.5], w2: [-13.6, 11.2], g1: [9.6, 10.6], fa: [12.3, 8.7], wm1: [20.4, 3.4], wm2: [21.5, 5.3], fk1: [-22.0, 3.2], fk2: [-23.8, 5.0],
  // the quay from left to right, the pier, and the two beaches at the front
  y0: [-5.2, 16.7], y1: [0, 16.9], y2: [5.2, 16.7], j1: [0, 19.8], j2: [0, 21.8], j3: [0, 23.7],
  sl1: sand(128, 0.88), sl2: sand(137, 0.88), sl3: sand(146, 0.9), sr1: sand(58, 0.89), sr2: sand(46, 0.88), sr3: sand(34, 0.88),
};
DOORS.forEach((d, i) => { NODES['h' + i] = d.front; });
// [from, to, how far a walker may keep to its own side]
const WAY = 0.42, LANE = 0.1, PATH = 0.25, STEP = 0.2;
export const EDGES = [
  ['vl', 'l9', WAY], ['l9', 'l8', WAY], ['l8', 'l7', WAY], ['l7', 'l6', WAY], ['l6', 'l5', WAY], ['l5', 'l4', WAY], ['l4', 'l3', WAY], ['l3', 'l2', WAY], ['l2', 'l1', WAY], ['l1', 'qw', WAY],
  ['qe', 'r1', WAY], ['r1', 'r2', WAY], ['r2', 'r3', WAY], ['r3', 'r4', WAY], ['r4', 'r5', WAY], ['r5', 'r6', WAY], ['r6', 'r7', WAY], ['r7', 'vr', WAY],
  ['qn', 'qne', 0.2], ['qne', 'qe', 0.2], ['qe', 'qse', 0.2], ['qse', 'qs', 0.2], ['qs', 'qsw', 0.2], ['qsw', 'qw', 0.2], ['qw', 'qnw', 0.2], ['qnw', 'qn', 0.2],
  ['c0', 'c1', WAY], ['c1', 'c2', WAY], ['c2', 'qn', WAY], ['qs', 'c3', WAY], ['c3', 'c4', WAY], ['c4', 'c5', WAY], ['c5', 'c6', WAY], ['c6', 'c7', WAY], ['c7', 'c8', WAY], ['c8', 'c9', 0.35], ['c9', 'y1', 0.35],
  ['dw3', 'dw2', 0.3], ['dw2', 'dw1', 0.3], ['dw1', 'c8', 0.3], ['c8', 'de1', 0.3], ['de1', 'de2', 0.3], ['de2', 'de3', 0.3], ['de3', 'de4', 0.3],
  // each door to its street
  ['h0', 'c0', LANE], ['h1', 'h2', LANE], ['h2', 'h3', LANE], ['h3', 'm0', LANE], ['h4', 'n3', LANE], ['h5', 'e1', LANE], ['h6', 'e2', LANE], ['h7', 'gl', LANE],
  ['h8', 'l1', LANE], ['h9', 'l4', LANE], ['h10', 'l6', LANE], ['h11', 'l7', LANE], ['h12', 'l6', LANE], ['h13', 'l8', LANE],
  ['h14', 'r1', LANE], ['h15', 'r3', LANE], ['h16', 'r5', LANE], ['h17', 'r6', LANE], ['h18', 'r7', LANE], ['h19', 'r5', LANE], ['h20', 'r6', LANE], ['h21', 'de1', LANE], ['h22', 'de2', LANE],
  // the valley and the back beach
  ['c0', 'va', PATH], ['va', 'vb', PATH], ['vb', 'vc', PATH], ['vc', 'vd', PATH], ['vd', 've', PATH], ['ve', 'c0', PATH], ['vc', 'bb0', PATH], ['bb0', 'bb1', WAY], ['bb0', 'bb2', WAY], ['bb1', 'bb2', WAY],
  // the mountain
  ['l5', 'ma', PATH], ['ma', 'm0', STEP], ['m0', 'm1', PATH], ['m1', 'm2', PATH], ['m2', 'm3', LANE], ['m3', 'm4', PATH], ['m4', 'm5', PATH], ['m5', 'n0', STEP], ['h1', 'mv', PATH],
  ['n0', 'n1', PATH], ['n3', 'n0', PATH], ['n3', 'n1', PATH], ['n1', 'n2', PATH], ['n1', 'o0', STEP], ['o0', 'o1', LANE], ['o1', 'o2', PATH], ['o0', 'o3', PATH],
  // the heights
  ['r4', 'ga', PATH], ['ga', 'gb', STEP], ['gb', 'e2', PATH], ['e1', 'ea', 0.3], ['ea', 'e2', 0.3], ['e2', 'e3', 0.3], ['ea', 'gl', LANE], ['e3', 'g3', PATH], ['g3', 'gv', PATH], ['gl', 'gv', PATH], ['g3', 'x0', STEP],
  ['x0', 'x1', PATH], ['x1', 'x2', PATH], ['x2', 'x3', PATH], ['x3', 'x4', PATH], ['x4', 'x5', PATH], ['x5', 'x6', PATH], ['x6', 'x0', PATH],
  // the lighthouse rock
  ['vr', 't0', STEP], ['t0', 't1', PATH], ['t1', 't2', PATH], ['t2', 't3', PATH],
  // the park
  ['pa', 'pb', WAY], ['pb', 'pc', LANE], ['pc', 'pd', WAY], ['pd', 'pe', WAY], ['pe', 'pf', WAY], ['ph', 'pa', WAY],
  ['pf', 'l2', WAY], ['pf', 'l1', WAY], ['pf', 'qsw', WAY], ['pe', 'c3', WAY], ['pd', 'c4', WAY], ['ph', 'l3', WAY], ['ph', 'pp', PATH], ['pp', 'l4', PATH], ['pc', 'dw2', PATH],
  // the skate spot
  ['k1', 'k2', WAY], ['k2', 'k3', WAY], ['k3', 'k4', WAY], ['k4', 'k5', WAY], ['k5', 'k6', WAY], ['k6', 'k7', WAY], ['k7', 'k8', WAY], ['k8', 'k9', WAY], ['k9', 'k1', WAY],
  ['k1', 'qse', WAY], ['k1', 'r1', WAY], ['k9', 'c3', WAY], ['k2', 'r3', WAY], ['k3', 'r4', WAY], ['k4', 'r5', WAY],
  // the left bank, the fields, the two hills
  ['pb', 'w1', PATH], ['w1', 'w2', PATH], ['w2', 'sl1', PATH], ['k6', 'g1', PATH], ['g1', 'de3', PATH], ['g1', 'fa', PATH], ['fa', 'k5', PATH],
  ['r7', 'wm1', PATH], ['wm1', 'wm2', PATH], ['wm2', 'sr3', PATH], ['l9', 'fk1', PATH], ['fk1', 'fk2', PATH], ['fk2', 'sl3', PATH],
  // the quay, the pier and the beaches
  ['y0', 'y1', WAY], ['y1', 'y2', WAY], ['y1', 'j1', 0.3], ['j1', 'j2', 0.3], ['j2', 'j3', 0.3],
  ['dw3', 'sl1', LANE], ['sl1', 'sl2', WAY], ['sl2', 'sl3', WAY], ['de4', 'sr1', PATH], ['sr1', 'sr2', WAY], ['sr2', 'sr3', WAY],
];
// The other islands' points, and the ways to them and on them.
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
Object.assign(NODES, {
  // from the back beach: the bridge to Palm Key, and the boardwalk to the town's platform
  nb0: deckOf('north').a, nb1: mid(deckOf('north').a, deckOf('north').b), nb2: deckOf('north').b,
  tb0: [9.2, -17.0], ts0: deckOf('townWalk').a, st1: stationOf('town').at,
  // Palm Key: up the hill to the banded house, its terrace and its red floor; round its back; down to its beach
  ...Object.fromEntries(Object.entries({pk1: [-49.4, 8.2], pk2: [-52.6, 10.4], pk3: [-56.4, 11.7], pk4: [-60.0, 9.6], pk5: [-62.4, 11.6],
    ks1: [-53.4, 2.2], ks2: [-51.6, 6.4], kb0: [-56.0, 15.6]}).map(([name, at]) => [name, onKey(at)])),
  kb1: isleSand('key', 70, 0.9), kb2: isleSand('key', 105, 0.9),
  // the bridge from Palm Key to the far village
  wa1: deckOf('mid').a, wa2: mid(deckOf('mid').a, deckOf('mid').b), wa3: deckOf('mid').b,
  // the far village: its lane, its small square, its platform, its hill and its beach
  ...Object.fromEntries(Object.entries({fv1: [2.2, -38.4], fv2: [2.0, -43.0], fv3: [-2.0, -43.0], fv4: [-6.5, -43.0], fv5: [-10.5, -43.0],
    fv6: [5.4, -43.3], fv7: [6.3, -44.5], fb0: [-2.0, -47.6]}).map(([name, at]) => [name, onFar(at)])),
  fs0: deckOf('farWalk').a, st3: stationOf('far').at, fb1: isleSand('far', -100, 0.9), fb2: isleSand('far', -72, 0.9),
});
// The city: a point where each two streets cross (c, then which street
// across, then which along), the bridge over from the town's right beach,
// the landing, the station, the walk by the sea, the stadium's gate, the
// harbour, the park, and the beach.
{
  const N = {};
  CITY.across.forEach((x, i) => CITY.along.forEach((z, j) => { N[`c${i}${j}`] = cityAt(x, z); }));
  CITY.across.forEach((x, i) => { N[`cp${i}`] = cityAt(x, CITY.prom[0]); });
  Object.assign(NODES, N, {
    eb0: deckOf('east').a, eb1: mid(deckOf('east').a, deckOf('east').b), eb2: deckOf('east').b, cw0: cityAt(-20.5, 0),
    cn0: cityAt(0, -10.2), cn1: cityAt(-16.9, -10.6), ct0: deckOf('cityWalk').a, st4: stationOf('city').at, cp4: cityAt(CITY.prom[2], CITY.prom[0]),
    cg0: cityAt(9.7, 0), ch0: cityAt(12.2, -8.6), ck0: cityAt(4, 3.5), cb1: cityAt(-6, 16.9), cb2: cityAt(4, 16.9),
  });
  for (let j = 0; j < 3; j++) for (let i = 0; i < 3; i++) EDGES.push([`c${i}${j}`, `c${i + 1}${j}`, WAY]);
  for (let i = 0; i < 4; i++) EDGES.push([`c${i}0`, `c${i}1`, WAY], [`c${i}1`, `c${i}2`, WAY], [`c${i}2`, `cp${i}`, WAY]);
  EDGES.push(['cp0', 'cp1', WAY], ['cp1', 'cp2', WAY], ['cp2', 'cp3', WAY], ['cp3', 'cp4', WAY],
    ['r7', 'eb0', PATH], ['sr3', 'eb0', WAY], ['eb0', 'eb1', 0.25], ['eb1', 'eb2', 0.25], ['eb2', 'cw0', PATH], ['cw0', 'c01', WAY],
    ['c20', 'cn0', WAY], ['c00', 'cn1', PATH], ['cn1', 'ct0', PATH], ['ct0', 'st4', 0.2],
    ['c31', 'cg0', WAY], ['c30', 'ch0', PATH], ['c21', 'ck0', PATH], ['ck0', 'c32', PATH], ['cp1', 'cb1', PATH], ['cp2', 'cb2', PATH], ['cb1', 'cb2', WAY]);
}
EDGES.push(
  ['bb2', 'nb0', PATH], ['nb0', 'nb1', 0.25], ['nb1', 'nb2', 0.25], ['nb2', 'kb0', PATH],
  ['bb2', 'tb0', PATH], ['tb0', 'ts0', PATH], ['ts0', 'st1', 0.2],
  ['pk1', 'pk2', PATH], ['pk2', 'pk3', PATH], ['pk3', 'pk4', PATH], ['pk4', 'pk5', PATH], ['ks1', 'ks2', PATH], ['ks2', 'pk1', PATH],
  ['pk3', 'kb0', PATH], ['kb0', 'kb1', WAY], ['kb0', 'kb2', WAY],
  ['pk1', 'wa1', PATH], ['wa1', 'wa2', 0.25], ['wa2', 'wa3', 0.25], ['wa3', 'fv5', PATH],
  ['fv1', 'fv2', PATH], ['fv2', 'fv3', WAY], ['fv3', 'fv4', WAY], ['fv4', 'fv5', WAY], ['fv5', 'fs0', PATH], ['fs0', 'st3', 0.2],
  ['fv2', 'fv6', PATH], ['fv6', 'fv7', PATH], ['fv3', 'fb0', PATH], ['fb0', 'fb1', WAY], ['fb0', 'fb2', WAY], ['fb1', 'fb2', WAY],
  // the far village's doors to its lane (W001)
  ['h23', 'fv5', LANE], ['h24', 'fv4', LANE], ['h25', 'fv2', LANE], ['h26', 'fv4', LANE], ['h27', 'fv3', LANE], ['h28', 'fv6', LANE],
);
// The railway as ways: from each platform to the next one, the way the train
// runs. [from, to, how far along the line that is]. A walk that is shorter
// by train takes it (life.js).
export const RAILS = STATIONS.map((st, i) => {
  const to = STATIONS[(i + 1) % STATIONS.length];
  return [st.node, to.node, ((to.s - st.s) % TRACK.long + TRACK.long) % TRACK.long];
});
// The ways that are streets (painted as streets); the rest are worn paths.
export const STREETS = /^(vl|vr|[lrcqed]\w+) (vl|vr|[lrcqed]\w+)$/;
// The points a game of tag stays on: the park and the lawn in front.
export const PARK = ['pa', 'pb', 'pc', 'pd', 'pe', 'pf', 'ph', 'c3', 'c4', 'k8', 'k9'];

// ---- what a Smiski can do, and where ----
// A place holds one Smiski: `at` is where it is then, `turn` the way it
// faces, `pose` what it does. `near` is the point of the walks it is reached
// from, and `via` a last stop on the way (a Smiski hops from there onto a
// seat). `next` names the place beside it, for two who sit together.
const nearest = at => Object.keys(NODES).reduce((a, b) => Math.hypot(NODES[a][0] - at[0], NODES[a][1] - at[1]) < Math.hypot(NODES[b][0] - at[0], NODES[b][1] - at[1]) ? a : b);
export const PLACES = [];
const place = p => { PLACES.push({...p, id: PLACES.length, near: p.near || nearest(p.via || p.at)}); return PLACES.length - 1; };
const pair = (a, b) => { PLACES[a].next = b; PLACES[b].next = a; };
// The benches: two seats on each, reached around the end of the bench.
const benchSeats = ([x, z, turn, nearA, nearB]) => {
  const [fx, fz] = ahead(turn), seat = k => [x + k * fz, z - k * fx];   // k units to the bench's own right
  const side = k => [x + k * fz + 0.2 * fx, z - k * fx + 0.2 * fz];
  pair(place({kind: 'bench', pose: 'perch', at: seat(0.25), turn, via: side(0.85), near: nearA}),
    place({kind: 'bench', pose: 'perch', at: seat(-0.25), turn, via: side(-0.85), near: nearB}));
};
BENCHES.forEach(benchSeats);
// The rim of the fountain: four seats that face out, towards the front.
const RIM = [-78, -26, 26, 78].map(deg => {
  const [fx, fz] = ahead(deg * DEG);
  return place({kind: 'rim', pose: 'perch', at: [SQUARE.x + fx * 0.97, SQUARE.z + fz * 0.97], turn: deg * DEG, via: [SQUARE.x + fx * 1.66, SQUARE.z + fz * 1.66]});
});
RIM.forEach((id, i) => { if (i % 2 === 0) pair(id, RIM[i + 1]); });
// The swing in the playground: two seats, reached from in front of it.
pair(place({kind: 'swing', pose: 'perch', at: [PLAY.swing[0] - 0.4, PLAY.swing[1]], turn: 0, via: [PLAY.swing[0] - 0.4, PLAY.swing[1] + 0.75], near: 'pp'}),
  place({kind: 'swing', pose: 'perch', at: [PLAY.swing[0] + 0.4, PLAY.swing[1]], turn: 0, via: [PLAY.swing[0] + 0.4, PLAY.swing[1] + 0.75], near: 'pp'}));
// The edge of the pond: sit with the feet at the water. The stream comes in
// at the back of the pond and leaves at its front left, so nobody sits there.
const SHORE = [[180, 'pa'], [90, 'pc'], [55, 'pd'], [0, 'pe'], [-40, 'pf']].map(([deg, near]) => {
  const c = Math.cos(deg * DEG), s = Math.sin(deg * DEG);
  return place({kind: 'pond', pose: 'sit', at: [POND.x + c * (POND.r + 0.5), POND.z + s * (POND.r * POND.squash + 0.5)], turn: Math.atan2(-c, -s), near});
});
pair(SHORE[1], SHORE[2]); pair(SHORE[3], SHORE[4]);
// Around the skate spot: stand and watch. Each faces the court.
const WATCH = [[-2.2, -2.15, 0], [-1.3, -2.15, 0], [-0.3, -2.15, 0], [0.6, -2.15, 0], [-3.3, -0.6, 90], [-3.95, 0.2, 90], [3.35, -0.6, -90], [3.35, 0.7, -90], [-1.1, 2.2, 180], [-0.2, 2.2, 180]]
  .map(([x, z, deg]) => place({kind: 'watch', pose: 'stand', at: [SKATE.x + x, SKATE.z + z], turn: deg * DEG}));
for (let i = 0; i < WATCH.length; i += 2) pair(WATCH[i], WATCH[i + 1]);
// At a market stall: stand in front of it and look at what it sells.
STALLS.forEach(([x, z, turn], n) => {
  const [fx, fz] = ahead(turn), near = ['c4', 'c5', 'c6'][n];
  pair(place({kind: 'stall', pose: 'stand', at: [x + fx * 1.15 + fz * 0.3, z + fz * 1.15 - fx * 0.3], turn: turn + Math.PI, near}),
    place({kind: 'stall', pose: 'stand', at: [x + fx * 1.15 - fz * 0.3, z + fz * 1.15 + fx * 0.3], turn: turn + Math.PI, near}));
});
// Where a Smiski looks out over the sea or over the town, or sits at the
// brink: the left end of the main street, the tip of the lighthouse rock, the
// top of the mountain, the far end of its first step, the tower's step, the
// garden on the heights, the edge of the quay and the end of the pier.
const look = (stand, sit, deg, near) => pair(place({kind: 'view', pose: 'stand', at: stand, turn: deg * DEG, near}), place({kind: 'view', pose: 'sit', at: sit, turn: deg * DEG, near}));
look([-25.9, 0.7], [-26.1, 1.7], -90, 'vl');
look([30.0, -0.3], [30.15, 0.7], 90, 't3');
look([-18.9, -9.95], [-17.6, -9.9], 0, 'o2');
look([-25.4, -5.2], [-25.5, -6.2], -90, 'mv');
look([22.5, -10.9], [22.1, -11.9], 100, 'x4');
look([13.8, -15.0], [12.8, -15.1], 180, 'gv');
look([-0.32, PIER.z1 - 0.55], [0.36, PIER.z1 - 0.3], 0, 'j3');
look([-3.3, 18.0], [-2.4, 18.15], 0, 'y0');
place({kind: 'view', pose: 'sit', at: [PIER.wide / 2 - 0.2, 21.8], turn: 90 * DEG, near: 'j2'});
place({kind: 'view', pose: 'stand', at: [-11.2, -9.2], turn: 80 * DEG, near: 'n2'});   // on the mountain's second step, over the waterfall
// The beaches: sit on the sand and look at the sea. Each is [degrees round
// the island, how far out, pose, the point it is reached from]. It faces the water.
const seaward = deg => Math.atan2(Math.cos(deg * DEG) * LAND.w, Math.sin(deg * DEG) * LAND.d) / DEG;
export const SANDS = [[130, 0.95, 'hug', 'sl1'], [132.5, 0.94, 'sit', 'sl1'], [138, 0.95, 'sit', 'sl2'], [140.5, 0.95, 'hug', 'sl2'], [135, 0.97, 'stand', 'sl2'], [146, 0.95, 'sit', 'sl3'],
  [56, 0.95, 'hug', 'sr1'], [53.5, 0.94, 'sit', 'sr1'], [46, 0.95, 'sit', 'sr2'], [43.5, 0.95, 'hug', 'sr2'], [50, 0.97, 'stand', 'sr2'], [35, 0.95, 'sit', 'sr3'],
  [-94, 0.97, 'sit', 'bb1'], [-97.5, 0.96, 'hug', 'bb1'], [-87, 0.98, 'stand', 'bb2'], [-83.5, 0.96, 'sit', 'bb2']];
const SAND = SANDS.map(([deg, k, pose, near]) => place({kind: 'beach', pose, at: sand(deg, k), turn: seaward(deg) * DEG, near}));
for (const i of [0, 2, 6, 8, 12]) pair(SAND[i], SAND[i + 1]);
// Soft ground to sit on: [x, z, turn, the point it is reached from].
export const LAWNS = [[-2.7, 6.1, 20, 'c3'], [-2.0, 4.5, -25, 'c3'], [-3.5, 10.5, 15, 'c6'], [-10.2, 7.9, 30, 'pb'], [12.2, 6.7, -40, 'k5'], [12.4, 9.9, 80, 'fa'],
  [21.9, 7.6, 30, 'wm2'], [20.6, 6.2, -60, 'wm2'], [-23.4, 6.0, 20, 'fk2'], [-22.6, 4.0, -30, 'fk1'],
  [-2.4, -12.7, 170, 'vc'], [2.3, -8.5, -20, 've'], [-5.6, -12.6, 90, 'm4'], [-7.3, -10.6, -110, 'm4'], [-10.6, -5.6, 10, 'm1'],
  [-11.8, -10.6, 60, 'n2'], [-16.9, -14.4, 150, 'o3'], [15.2, -12.4, 160, 'gv'], [7.4, -6.1, 10, 'e1'], [18.9, -9.7, -20, 'x1'], [27.4, 2.6, 30, 't1']];
for (const [x, z, deg, near] of LAWNS) place({kind: 'grass', pose: 'hug', at: [x, z], turn: deg * DEG, near});
// The other islands' places come last, so the town's own keep their numbers:
// the white benches by the banded house and the far village's benches, a look
// out from the terrace and from the far village's hill, and sand and grass
// to sit on.
BANDED.benches.forEach(benchSeats);
FAR_BENCHES.forEach(benchSeats);
look(bandedAt(-4.35, -0.5), bandedAt(-4.35, -1.5), -45, 'pk4');   // at the edge of the terrace, over the red floor to the sea
look(onFar([8.6, -46.6]), onFar([9.1, -45.5]), 90, 'fv7');
// The city's: benches on the walk by the sea and in the park, and views of
// the harbour, into the stadium, of the big wheel and of the tower.
export const CITY_BENCHES = [[...cityAt(-14.6, 11.9), 0, 'cp0', 'cp0'], [...cityAt(-4, 11.9), 0, 'cp1', 'cp2'], [...cityAt(4, 11.9), 0, 'cp2', 'cp3'], [...cityAt(10.2, 11.9), 0, 'cp3', 'cp4'],
  [...cityAt(5.6, 1.6), -40 * DEG, 'ck0', 'ck0'], [...cityAt(2.4, 5.4), 140 * DEG, 'ck0', 'ck0']];
CITY_BENCHES.forEach(benchSeats);
look(cityAt(12.6, -9.2), cityAt(12.6, -8.0), 80, 'ch0');
look(cityAt(9.6, -1.1), cityAt(9.6, 1.1), 90, 'cg0');
look(cityAt(-11.6, 9.0), cityAt(-10.4, 9.0), 0, 'cp1');
look(cityAt(2.0, -1.9), cityAt(1.6, -2.7), 125, 'c21');
// Each is [island, degrees round it, how far out, pose, the point it is reached from].
export const ISLE_SANDS = [['key', 72, 0.95, 'sit', 'kb1'], ['key', 65, 0.94, 'hug', 'kb1'], ['key', 103, 0.95, 'sit', 'kb2'], ['key', 110, 0.96, 'stand', 'kb2'],
  ['far', -104, 0.96, 'sit', 'fb1'], ['far', -97, 0.95, 'hug', 'fb1'], ['far', -75, 0.96, 'sit', 'fb2'], ['far', -68, 0.96, 'stand', 'fb2'],
  ['city', 100, 0.95, 'sit', 'cb1'], ['city', 106, 0.95, 'hug', 'cb1'], ['city', 80, 0.95, 'sit', 'cb2'], ['city', 86, 0.96, 'stand', 'cb2']];
{
  const ids = ISLE_SANDS.map(([name, deg, k, pose, near]) => {
    const t = isleOf(name);
    return place({kind: 'beach', pose, at: isleSand(name, deg, k), turn: Math.atan2(Math.cos(deg * DEG) * t.rx, Math.sin(deg * DEG) * t.rz), near});
  });
  for (let i = 0; i < ids.length; i += 2) pair(ids[i], ids[i + 1]);
}
export const ISLE_LAWNS = [...[[-50.4, 4.4, 40, 'ks2'], [-58.4, 14.0, -20, 'kb0'], [-48.6, 10.4, 60, 'pk1']].map(onKey), ...[[-11.6, -44.7, 100, 'fv5'], [4.2, -41.5, -30, 'fv2'], [-5.9, -41.6, 20, 'fv4']].map(onFar),
  [...cityAt(6.0, 5.6), 200, 'ck0'], [...cityAt(1.6, 3.8), 60, 'ck0']];
for (const [x, z, deg, near] of ISLE_LAWNS) place({kind: 'grass', pose: 'hug', at: [x, z], turn: deg * DEG, near});
// Where a few stand in a ring and talk: the corners of the square, and two
// in the city's plaza.
export const RINGS = [[-2.15, 1.95], [2.15, 1.95], [-2.15, -1.95], [2.15, -1.95]].map(([x, z]) => [SQUARE.x + x, SQUARE.z + z]).concat([cityAt(2.4, -5.6), cityAt(6.4, -1.8)]);
// Where a skater stops for a rest, at the edge of the court: [x, z, turn].
export const RESTS = [[0.9, 1.45, 0], [-2.1, -1.35, 0], [-0.85, -1.35, 0], [0.4, -1.35, 0], [-2.55, 0.2, -90]].map(([x, z, deg]) => [SKATE.x + x, SKATE.z + z, deg]);

// ---- who is in the town ----
// Every Smiski is built once in each pose, with every piece it could wear
// (a pack). One Smiski is that pack with only its own pieces showing, in its
// own colours. So a Smiski keeps its clothes when it sits down or walks, and
// a new mix of the same pieces needs no new build.
// Each piece: [name, the colour it is built in]. The head looks up a little
// in every pose ([turn, tilt] in degrees), because the camera is above.
const STREET = [['tee', '#f2c53d'], ['hoodie', '#26272d'], ['beanie', '#e4572e'], ['cuff', '#c7431f'], ['shoes', '#f4f1ea'], ['soles', '#d9382c'], ['chain']];
const LINK = [['tunic', '#4f9d3f'], ['cap', '#4f9d3f'], ['belt'], ['boots', '#7a4e2d'], ['shield'], ['sword']];
export const PACKS = {
  stand: {pose: 'stand', head: [0, 20], wear: STREET},
  step: {pose: 'walk', head: [0, 16], wear: STREET},      // one foot forward; its mirror picture is the other foot
  wave: {pose: 'wave', head: [-6, 22], wear: STREET},
  chat: {pose: 'chat', head: [0, 20], wear: STREET},
  sit: {pose: 'sit', head: [0, 20], wear: STREET},
  perch: {pose: 'perch', head: [0, 18], wear: STREET},
  hug: {pose: 'hug', head: [-10, 22], wear: STREET},      // the pose on the box
  pat: {pose: 'pat', head: [0, 6], wear: STREET},       // bent low over TJ, a hand on his back
  carry: {pose: 'carry', head: [0, 18], wear: [...STREET, ['crate'], ['broom']]},
  lug: {pose: 'lug', head: [0, 16], wear: [...STREET, ['crate'], ['broom']]},
  ride: {pose: 'ride', head: [-12, 20], wear: [...STREET, ['helmet', '#20222a'], ['board', '#18b7a0']]},
  guard: {pose: 'hold', head: [8, 20], wear: LINK},
  marchL: {pose: 'marchL', head: [0, 18], wear: LINK},
  marchR: {pose: 'marchR', head: [0, 18], wear: LINK},
};

// Where the 50 are when the town opens: [x, z, turn in degrees, what it does
// there, colour]. The colour is for a Link's tunic. They are spread over the
// whole island, high and low, so every side of it has somebody when the view turns.
export const STARTS = [
  // the square, around the fountain
  [-2.4, 2.5, 70, 'stand'], [0.3, 3.1, 8, 'hug'], [1.8, 2.9, -25, 'wave'], [-2.2, -0.2, 35, 'walk'], [2.1, -0.5, -15, 'hold', '#3f6fc4'],
  // the main street, to the left end and to the right end
  [-4.6, 1.7, 90, 'walk'], [-17.2, 0.8, 25, 'wave'], [-25.9, 0.7, -90, 'stand'], [4.1, 0.7, -90, 'walk'], [15.0, 1.6, -20, 'wave'], [18.2, 0.8, 80, 'walk'],
  // at the doors of two houses
  [-4.4, -0.5, -10, 'hug'], [2.3, -0.6, 20, 'wave'],
  // the street to the hall, two Links at its door, and the beach at the back
  [0.35, -2.0, 5, 'walk'], [-1.55, -7.3, 20, 'hold'], [0.6, -7.3, -20, 'hold', '#c8402f'], [...sand(-94, 0.97), 172, 'sit'], [...sand(-87, 0.98), -174, 'stand'],
  // the mountain: the row of houses, the pool, the second step, the top
  [-16.4, -4.3, 10, 'stand'], [-25.4, -5.2, -90, 'stand'], [-5.6, -12.6, 90, 'hug'], [-11.2, -9.2, 80, 'stand'], [-18.9, -9.95, 0, 'stand'], [-17.6, -9.9, 0, 'sit'],
  // the heights and the tower
  [9.2, -6.6, 10, 'walk'], [13.8, -15.0, 180, 'stand'], [22.5, -10.9, 100, 'stand'], [18.9, -9.7, -20, 'hug'],
  // the lighthouse rock
  [30.0, -0.3, 90, 'stand'], [26.2, 2.0, -40, 'walk'],
  // the park and the playground: two sit with their feet at the water
  [-9.0, 5.4, 80, 'sit'], [-4.2, 5.4, -80, 'sit'], [-5.2, 3.9, -10, 'hug'], [-11.5, 5.2, -60, 'stand'],
  // the skate spot: four ride, three watch
  [5.8, 4.8, 20, 'ride'], [7.7, 5.6, -35, 'ride'], [6.9, 4.2, 75, 'ride'], [8.2, 6.9, -100, 'ride'],
  [4.3, 6.6, 60, 'stand'], [10.8, 5.7, -60, 'wave'], [9.7, 7.0, -20, 'hug'],
  // the cross street, the market and the harbour walk
  [-0.4, 5.3, 0, 'walk'], [1.1, 6.0, 90, 'stand'], [-5.6, 13.7, 90, 'walk'],
  // the quay and the pier
  [-2.4, 18.15, 0, 'sit'], [-0.32, 24.05, 0, 'stand'],
  // the two beaches at the front, the windmill's hill and the fields
  [...sand(138, 0.95), -46, 'sit'], [...sand(46, 0.95), 48, 'sit'], [21.9, 7.6, 30, 'hug'], [12.4, 8.3, 90, 'stand'],
];
// The outfits the town opens with, by what a Smiski does at its start. Each
// one takes the next outfit of its list in turn.
const KICKS = ['shoes', 'soles'], HAT = ['beanie', 'cuff'];
const OUTFITS = {
  stand: [[], ['tee', ...KICKS], ['hoodie', ...HAT, ...KICKS], ['hoodie', 'chain', ...KICKS]],
  wave: [[], ['tee', ...HAT, ...KICKS], ['hoodie', ...HAT, 'chain', ...KICKS]],
  walk: [[], ['tee', ...HAT, ...KICKS], ['hoodie', ...KICKS]],
  sit: [[], ['tee', ...HAT, ...KICKS]],
  hug: [[], [...HAT]],
  ride: [['helmet', 'tee', 'shoes', 'soles', 'board'], ['hoodie', ...HAT, ...KICKS, 'board']],
  hold: [['tunic', 'cap', 'belt', 'boots', 'shield', 'sword']],
};
// The colours an outfit piece can have. A Smiski's own skin never changes.
const TOPS = ['#26272d', '#f4f1ea', '#e4572e', '#f2c53d', '#2f6f6a', '#7a5bd0', '#ef8fb0', '#24406e', '#6f8f3a', '#c0392b', '#8a8f98', '#f08a3c'];
const POOL = {
  hoodie: TOPS, tee: TOPS,
  beanie: ['#e4572e', '#f2c53d', '#26272d', '#2f6f6a', '#7a5bd0', '#f4f1ea', '#c0392b', '#24406e', '#ef8fb0'],
  helmet: ['#20222a', '#f4f1ea', '#d9382c', '#f2c53d'],
  shoes: ['#f4f1ea', '#20222a', '#d9382c', '#f2c53d', '#f4f1ea'], soles: ['#d9382c', '#f4f1ea', '#20222a', '#c9a26b'],
  board: ['#18b7a0', '#e4572e', '#f2c53d', '#7a5bd0', '#ef8fb0'],
};
const darker = (color, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(color.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
// A list of numbers that is the same on every run.
export const dice = seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647;

// Chris, 2026-10-09: "the smiskis should be populated everywhere". Each of
// the 50 still has its house in the town and sleeps there. By day these
// ones walk or ride to another island and stay about there (life.js):
// eleven in the city, five on Palm Key, five in the far village. `HAUNTS`
// says who. `HAUNT_STARTS` is where each of them stands when the town
// starts, [x, z, turn in degrees], so no island is empty in the first
// picture. Its place in STARTS stays, since its house and its clothes come
// from there.
export const HAUNTS = {city: [1, 2, 8, 9, 10, 26, 27, 38, 41, 47, 48], key: [39, 40, 43, 44, 45], far: [16, 17, 20, 23, 25]};
export const HAUNT_STARTS = {
  1: [...cityAt(-12.0, 10.9), 170], 2: [...cityAt(-10.9, 10.9), -160], 8: [...cityAt(-8.0, 0.5), 90], 9: [...cityAt(0.3, -6.4), 30], 10: [...cityAt(2.9, -5.2), -120],
  26: [...cityAt(4.4, 3.9), 200], 27: [...cityAt(3.4, 4.3), 20], 38: [...cityAt(9.4, 0.4), 90], 41: [...cityAt(-16.2, 6.6), 0], 47: [...cityAt(-6.0, 16.9), 0], 48: [...cityAt(4.2, 16.6), 10],
  39: onKey([-56.0, 12.2, 150]), 40: onKey([-52.2, 10.8, -30]), 43: onKey([-49.0, 8.6, 90]), 44: onKey([-55.2, 15.9, 0]), 45: onKey([-60.3, 10.1, 60]),
  16: onFar([-2.6, -42.6, 100]), 17: onFar([-6.2, -43.4, -80]), 20: onFar([-2.4, -47.9, 180]), 23: onFar([5.0, -42.9, 40]), 25: onFar([2.4, -38.9, 0]),
};
// The 50. Each has: where it starts, what it wears ({piece: colour}; `true`
// keeps the colour the piece was built in), its job (`folk`, `skater`,
// `guard` at the hall's door, or `ranger`, a Link who roams), the house it
// lives in, and its friends.
export const CAST = (() => {
  const rnd = dice(50), turn = {};
  const cast = STARTS.map(([x, z, deg, start, tint], id) => {
    turn[start] = (turn[start] ?? -1) + 1;
    const wear = {};
    let last;
    for (const piece of OUTFITS[start][turn[start] % OUTFITS[start].length]) {
      if (POOL[piece]) wear[piece] = last = POOL[piece][Math.floor(rnd() * POOL[piece].length)];
      else if (piece === 'cuff') wear[piece] = darker(last, 0.7);   // the band of a beanie: its own colour, darker
      else wear[piece] = tint && (piece === 'tunic' || piece === 'cap') ? tint : true;
    }
    const job = start === 'ride' ? 'skater' : start !== 'hold' ? 'folk' : z < -5 ? 'guard' : 'ranger';   // the two at the hall's door stand guard
    return {id, x, z, turn: deg * DEG, start, wear, job, home: 0, friends: []};
  });
  // A home: first each house gets the one who starts nearest to it, then
  // each of the rest gets the nearest house that is not full (four live in
  // a house at most). The Links live in the hall.
  // The 50 live in the town's own houses: the far village's homes (W001)
  // are kept for players, so a saved town is as it was.
  const room = HOUSES.map(() => 0), far = (who, i) => Math.hypot(HOUSES[i].x - who.x, HOUSES[i].z - who.z), townHomes = HOMES.filter(i => i < TOWN_HOUSES);
  const homeless = cast.filter(who => who.job !== 'guard' && who.job !== 'ranger');
  for (const i of townHomes) {
    const who = homeless.filter(w => w.home === 0).sort((a, b) => far(a, i) - far(b, i))[0];
    if (who) { who.home = i; room[i]++; }
  }
  for (const who of homeless) {
    if (who.home) continue;
    who.home = [...townHomes].sort((a, b) => far(who, a) - far(who, b)).find(i => room[i] < 4);
    room[who.home]++;
  }
  // Friends: the ones it lives with, and two from the rest of the town.
  const pals = dice(11), folk = cast.filter(who => who.job !== 'guard');
  const tie = (a, b) => { if (a !== b && !a.friends.includes(b.id)) { a.friends.push(b.id); b.friends.push(a.id); } };
  for (const who of folk) {
    const mates = folk.filter(o => o.home === who.home && o !== who);
    for (let n = 0; n < 2 && mates.length; n++) tie(who, mates[Math.floor(pals() * mates.length)]);
    for (let n = 0; n < 2; n++) tie(who, folk[Math.floor(pals() * folk.length)]);
  }
  // What it likes, each from 0.5 to 1.5: company, play, its home, work.
  for (const who of cast) who.likes = {talk: 0.5 + pals(), play: 0.5 + pals(), home: 0.5 + pals(), work: 0.5 + pals()};
  return cast;
})();

// ---- where a Smiski can stand ----
// One test for the map's check (map_check.mjs) and for a Smiski steered from
// the phone (life.js `steer`): the sea, the stream, a house, a thing that
// stands (a lamp, a stall, the tower...), a field, and a wall (the ground may
// not jump more than one stair step along a way).
const inHouseAt = (x, z, m = 0) => HOUSES.findIndex(h => {
  const k = HOUSE * h.size, w = (h.kind === 'cap' ? 1.5 : h.w) * k / 2 + m, d = (h.kind === 'cap' ? 1.5 : h.d) * k / 2 + m;
  return Math.abs(x - h.x) < w && Math.abs(z - h.z) < d;
});
const SOLIDS = [[...TOWER, 0.6, 'tower'], [...LIGHT, 0.8, 'lighthouse'], [...PEAK, 1.5, 'peak'], [...MILL, 0.8, 'windmill'], [SQUARE.x, SQUARE.z, 1.14, 'fountain'],
  ...LAMPS.map(([x, z]) => [x, z, 0.3, 'lamp']), ...STALLS.map(([x, z]) => [x, z, 0.75, 'stall']),
  [...PLAY.slide, 0.8, 'slide'], [...PLAY.sand, 0.7, 'sandbox'], ...BENCHES.map(([x, z]) => [x, z, 0.3, 'bench']),
  [BANDED.x, BANDED.z, BANDED.wide * 0.72, 'banded house'], [...BANDED.rocks, 0.9, 'rocks'], [...bandedAt(...BANDED.lounge), 0.85, 'lounge'], ...BANDED.benches.map(([x, z]) => [x, z, 0.3, 'bench']),
  ...FAR_BENCHES.map(([x, z]) => [x, z, 0.3, 'bench']),   // the far village's houses are in HOUSES (inHouseAt) since W001
  [...cityAt(...CITY.tower), 1.35, 'tall tower'], ...CITY.cafe.map(([x, z]) => [...cityAt(x, z), 0.55, 'café table']), ...CITY_BENCHES.map(([x, z]) => [x, z, 0.3, 'bench'])];
const solidAt = (x, z, skip) => SOLIDS.find(([sx, sz, r, n]) => n !== skip && Math.hypot(x - sx, z - sz) < r) || cityBlockAt(x, z);
const inField = (x, z) => FIELDS.some(([x0, z0, x1, z1]) => x > x0 && x < x1 && z > z0 && z < z1);
const onBridge = (x, z) => Math.abs(z - BRIDGE.z) < BRIDGE.wide / 2 && x > BRIDGE.x0 && x < BRIDGE.x1;
const dryAt = (x, z) => high(x, z) > SEA + 0.3;
// On the railway, past the edge of every platform: nobody walks there.
const onLine = (x, z) => outThere(x, z) && onRail(x, z, 0.56) && !DECKS.some(d => deckAt(d, x, z) !== null);
const spotName = (x, z) => `${x.toFixed(1)}, ${z.toFixed(1)}`;
export const STAIR = 0.26;   // the most the ground may rise or fall in one 0.04 step along a way
// What is wrong with standing here, in words, or null.
export function wrongAt(x, z, skip) {
  if (!dryAt(x, z)) return `in the sea (${high(x, z).toFixed(2)}, out ${howFarOut(x, z).toFixed(3)})`;
  const h = inHouseAt(x, z);
  if (h >= 0) return `inside house ${h}`;
  const s = solidAt(x, z, skip);
  if (s) return `in the ${s[3]}`;
  if (waterAt(x, z) < 0.05 && !onBridge(x, z)) return 'in the stream';
  if (onLine(x, z)) return 'on the line of the train';
  return inField(x, z) ? 'in a field' : null;
}
// What is wrong with walking straight from a to b, in words, or null:
// a house (but those in `skipHouses`), a thing, the sea, a field or a wall.
export function wayWrong(ax, az, bx, bz, skipHouses = [], skipSolid) {
  const len = Math.hypot(bx - ax, bz - az);
  let last = high(ax, az);
  for (let t = 0; t <= 1; t += 0.04 / Math.max(len, 0.04)) {
    const x = ax + (bx - ax) * t, z = az + (bz - az) * t, y = high(x, z), h = inHouseAt(x, z, 0.05);
    if (!dryAt(x, z)) return `goes into the sea at ${spotName(x, z)}`;
    if (h >= 0 && !skipHouses.includes(h)) return `goes through house ${h} at ${spotName(x, z)}`;
    const s = solidAt(x, z, skipSolid);
    if (s) return `hits the ${s[3]} at ${spotName(x, z)}`;
    if (inField(x, z)) return `crosses a field at ${spotName(x, z)}`;
    if (onLine(x, z)) return `steps onto the line of the train at ${spotName(x, z)}`;
    if (Math.abs(y - last) > STAIR) return `has a jump of ${(y - last).toFixed(2)} at ${spotName(x, z)}`;
    last = y;
  }
  return null;
}
