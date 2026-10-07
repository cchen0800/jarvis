// The Smiski town: an island in a very blue sky, made to be seen from above,
// the way Clash of Clans shows a village. On it: a main street and a cross
// street that meet at a square with a fountain, nine houses, a pond, a skate
// spot, trees and 50 Smiskis. It is drawn the way ink.js draws (flat colour,
// soft shade, a pen line). A palette says what colour each thing is.
//
//   const town = buildTown(PALETTES.sand);  addSmiskis(town, stamps);
//
// This file needs only three.js and ink.js, so a TV theme can carry it. The
// Smiskis come from outside, as one maker of figures for each shape in KINDS
// (pack.js): grown on the spot (people.js) or built ahead of time.
//
// x is to the right of the picture and z is towards the front of it. The
// camera looks from the front and from above, so a thing hides the ground
// behind it for about one and a half times its own height. That is why the
// tall things stand at the back and the front of the town is open.
import * as THREE from 'three';
import {paint, blob} from './ink.js';

const SKY = {sky: '#1479f2', cloud: '#ffffff', cloudShade: '#a6d0fc'};   // Chris, 2026-10-06: "blue. Very blue."
export const PALETTES = {
  // The ground keeps the cream of the Smiski box.
  sand: {
    ...SKY, ground: '#f4dfbb', earth: '#cf9462', shadow: '#c69c70', street: '#ebd0a4', kerb: '#d6b283', court: '#e4dccb',
    walls: ['#fbf1dc', '#f8dfc6', '#e3ecdf'], roofs: ['#ecc93e', '#5fa8a0', '#c8523f', '#e8913f', '#e58aa3'], door: '#8f5f40', glass: '#f6dc7c',
    stone: '#e2c79c', leaf: ['#6fae7f', '#8fc596'], trunk: '#9a6a48', water: '#93d2d8', post: '#3d4a44',
  },
  // The same sky over green grass.
  grass: {
    ...SKY, ground: '#a8d088', earth: '#b98358', shadow: '#6fa565', street: '#f0e6cc', kerb: '#cdbf98', court: '#e4dccb',
    walls: ['#fbf1dc', '#f8dfc6', '#eef0e6'], roofs: ['#ecc93e', '#5fa8a0', '#e0694f', '#e8913f', '#e58aa3'], door: '#8f5f40', glass: '#f6dc7c',
    stone: '#f0e6cc', leaf: ['#55986b', '#72b27c'], trunk: '#9a6a48', water: '#8fd0e6', post: '#3d4a44',
  },
};

// ---- how big ----
export const TALL = 2;     // a standing Smiski on the glass of a 65 inch TV, in inches (Chris, 2026-10-06: 3 was "a little too big")
export const SIZE = 1.3;   // how tall a Smiski is in the town's own units, so it looks right beside a house

// ---- the plan of the town ----
// The island is an oval with a soft wobble: half its width and half its depth.
export const LAND = [13.5, 10.3];
// The point on its edge at angle a. k under 1 is a point further in.
function shore(a, k = 1) {
  const w = k * (1 + 0.035 * Math.sin(3 * a + 0.6) + 0.025 * Math.sin(5 * a + 2.1));
  return [Math.cos(a) * LAND[0] * w, Math.sin(a) * LAND[1] * w];
}
// Where the camera looks. `middle` is the middle of the picture on the TV:
// the island with its houses and the earth under it sits evenly around it.
// `near` is where a view that shows only a part of the town starts.
export const VIEW = {middle: [0, 0, -0.8], near: [0.3, 0.6, 2.4]};

const MAIN = {z: 0.8, wide: 1.7, reach: 11.6};              // the main street, from left to right
const CROSS = {x: 0, wide: 1.5, back: -6.0, front: 8.7};    // the cross street, from the hall to the front edge
const SQUARE = {x: 0, z: 0.8, r: 2.9};                      // where they meet, around the fountain
const POND = {x: -6.6, z: 5.2, r: 1.9, squash: 0.72};
const SKATE = {x: 6.8, z: 5.3, w: 5.8, d: 3.4};             // the skate spot: a smooth court
// Each house: [x, z, turn, kind, wall, roof, floors, size]. `wall` and `roof`
// pick a colour from the palette. The first one is the hall.
const HOUSES = [
  [0, -7.6, 0, 'peak', 0, 2, 2, 1.2],
  [-5.6, -7.0, 0, 'gable', 1, 1, 2, 1], [5.6, -7.0, 0, 'gable', 2, 3, 2, 1],
  [-7.3, -3.1, 0, 'gable', 0, 0, 1, 1], [-3.8, -3.2, 0, 'cap', 1, 2, 1, 1], [3.8, -3.2, 0, 'peak', 2, 1, 1, 1], [7.3, -3.1, 0, 'cap', 0, 4, 1, 1],
  // The two at the sides stand corner on, so each shows two walls.
  [-10.7, -2.0, 0.7, 'peak', 2, 3, 1, 1], [10.7, -2.0, -0.7, 'gable', 1, 0, 1, 1],
];
const HOUSE = 1.3;   // how big a house is beside a Smiski

// ---- who is in the town ----
// A shape is a pose, where the head looks ([turn, tilt] in degrees) and an
// outfit: a list of [piece, colour]. Each shape is built once. Every head
// looks up a little, because the camera is above.
const KICKS = [['shoes', '#f4f1ea'], ['soles', '#d9382c']];
const HAT = [['beanie', '#e4572e'], ['cuff', '#c7431f']];
export const KINDS = {
  standBare: {pose: 'stand', head: [6, 20], wear: []},
  standTee: {pose: 'stand', head: [-10, 20], wear: [['tee', '#f2c53d'], ...KICKS]},
  standHoodie: {pose: 'stand', head: [8, 18], wear: [['hoodie', '#26272d'], ...HAT, ...KICKS]},
  standChain: {pose: 'stand', head: [-6, 22], wear: [['hoodie', '#26272d'], ['chain'], ...KICKS]},
  waveBare: {pose: 'wave', head: [-8, 22], wear: []},
  waveTee: {pose: 'wave', head: [6, 22], wear: [['tee', '#f2c53d'], ...HAT, ...KICKS]},
  waveHoodie: {pose: 'wave', head: [-4, 20], wear: [['hoodie', '#26272d'], ...HAT, ['chain'], ...KICKS]},
  walkBare: {pose: 'walk', head: [0, 16], wear: []},
  walkTee: {pose: 'walk', head: [-6, 16], wear: [['tee', '#f2c53d'], ...HAT, ...KICKS]},
  walkHoodie: {pose: 'walk', head: [4, 14], wear: [['hoodie', '#26272d'], ...KICKS]},
  sitBare: {pose: 'sit', head: [0, 20], wear: []},
  sitTee: {pose: 'sit', head: [10, 20], wear: [['tee', '#f2c53d'], ...HAT, ...KICKS]},
  hugBare: {pose: 'hug', head: [-14, 22], wear: []},   // the pose on the box
  hugHat: {pose: 'hug', head: [12, 20], wear: [...HAT]},
  rideTee: {pose: 'ride', head: [-12, 20], wear: [['helmet', '#20222a'], ['tee', '#f2c53d'], ['shoes', '#20222a'], ['soles', '#f4f1ea'], ['board', '#18b7a0']]},
  rideHoodie: {pose: 'ride', head: [10, 18], wear: [['hoodie', '#26272d'], ...HAT, ...KICKS, ['board', '#18b7a0']]},
  link: {pose: 'hold', head: [10, 20], wear: [['tunic', '#4f9d3f'], ['cap', '#4f9d3f'], ['belt'], ['boots', '#7a4e2d'], ['shield'], ['sword']]},
};

// Where the 50 stand: [x, z, turn in degrees, pose, colour]. A turn of 0
// faces the camera, and 90 faces the right of the picture. The colour is for
// a Link's tunic. No two stand one behind the other closer than 1.9 units,
// or the one in front would hide the one behind.
const SPOTS = [
  // the square, around the fountain
  [-2.4, 2.1, 70, 'stand'], [-1.3, 2.5, -65, 'stand'], [0.3, 2.7, 8, 'hug'], [1.8, 2.5, -25, 'wave'], [2.9, 1.6, -75, 'stand'],
  [-2.2, -0.6, 35, 'walk'], [2.1, -0.9, -15, 'hold', '#3f6fc4'],
  // the main street, left of the square
  [-4.2, 1.3, 90, 'walk'], [-5.4, 0.2, 75, 'walk'], [-6.7, 1.2, -80, 'walk'], [-7.8, 0.3, 65, 'stand'], [-8.7, 0.6, -70, 'stand'],
  [-9.9, 1.4, 25, 'wave'], [-10.9, 0.6, 40, 'stand'],
  // the main street, right of the square
  [4.1, 0.3, -90, 'walk'], [5.3, 1.3, -70, 'walk'], [6.5, 0.2, 85, 'walk'], [7.6, 1.1, 70, 'stand'], [8.6, 1.3, -70, 'stand'],
  [9.8, 0.3, -20, 'wave'], [10.9, 1.0, -40, 'stand'],
  // at the doors of the front houses
  [-7.5, -1.4, 15, 'stand'], [-4.3, -1.3, -10, 'hug'], [3.1, -1.5, 20, 'wave'], [7.0, -1.5, -15, 'stand'],
  // the street to the hall, and two Links at its door
  [0.35, -2.4, 5, 'walk'], [-0.45, -3.9, 172, 'walk'], [-1.55, -5.6, 20, 'hold'], [0.6, -5.6, -20, 'hold', '#c8402f'],
  // the park: two sit with their feet at the water
  [-9.0, 5.2, 80, 'sit'], [-4.2, 5.4, -80, 'sit'], [-5.5, 3.5, -10, 'hug'], [-7.9, 3.4, 15, 'stand'], [-6.2, 7.3, 10, 'walk'], [-8.0, 6.9, 40, 'wave'],
  // the skate spot: four ride, three watch
  [5.0, 4.5, 20, 'ride'], [6.9, 5.3, -35, 'ride'], [6.1, 3.9, 75, 'ride'], [7.4, 6.6, -100, 'ride'],
  [3.5, 6.3, 60, 'stand'], [10.0, 5.4, -60, 'wave'], [8.9, 6.7, -20, 'hug'],
  // the path to the front edge
  [-0.4, 4.9, 0, 'walk'], [0.45, 6.4, 175, 'walk'], [-0.2, 7.8, -15, 'wave'], [-2.6, 5.7, 40, 'stand'], [2.4, 7.6, -30, 'hug'],
  // three more, at the edges
  [-10.6, 3.2, 50, 'hug'], [11.0, 2.9, -45, 'stand'], [3.3, 3.9, -30, 'walk'],
];

// The colours an outfit piece can have. A Smiski's own skin never changes.
const TOPS = ['#26272d', '#f4f1ea', '#e4572e', '#f2c53d', '#2f6f6a', '#7a5bd0', '#ef8fb0', '#24406e', '#6f8f3a', '#c0392b', '#8a8f98', '#f08a3c'];
const POOL = {
  hoodie: TOPS, tee: TOPS,
  beanie: ['#e4572e', '#f2c53d', '#26272d', '#2f6f6a', '#7a5bd0', '#f4f1ea', '#c0392b', '#24406e', '#ef8fb0'],
  helmet: ['#20222a', '#f4f1ea', '#d9382c', '#f2c53d'],
  shoes: ['#f4f1ea', '#20222a', '#d9382c', '#f2c53d', '#f4f1ea'], soles: ['#d9382c', '#f4f1ea', '#20222a', '#c9a26b'],
  board: ['#18b7a0', '#e4572e', '#f2c53d', '#7a5bd0', '#ef8fb0'],
};
const darker = (color, k) => '#' + new THREE.Color(color).multiplyScalar(k).getHexString();
// Who stands at each spot. Each one takes the next shape of its pose in turn,
// and its colours from a list of numbers that is the same on every run.
export const CROWD = (() => {
  const rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(50);
  const of = {}, turn = {};
  for (const [name, k] of Object.entries(KINDS)) (of[k.pose] ||= []).push(name);
  return SPOTS.map(([x, z, deg, pose, tint]) => {
    turn[pose] = (turn[pose] ?? -1) + 1;
    const kind = of[pose][turn[pose] % of[pose].length], colours = [];
    KINDS[kind].wear.forEach(([piece], slot) => {
      const pick = list => list[Math.floor(rnd() * list.length)];
      if (POOL[piece]) colours[slot] = pick(POOL[piece]);
      else if (piece === 'cuff') colours[slot] = darker(colours[slot - 1], 0.7);   // the band of a beanie: its own colour, darker
      else if (tint && (piece === 'tunic' || piece === 'cap')) colours[slot] = tint;
    });
    return {x, z, turn: deg * Math.PI / 180, kind, colours};
  });
})();

// Stand the Smiskis in the town. `stamps` holds a maker of figures for each
// shape in KINDS (pack.js).
export function addSmiskis(town, stamps, crowd = CROWD) {
  for (const f of crowd) {
    const s = stamps[f.kind](f.colours);
    s.position.set(f.x, 0, f.z); s.rotation.y = f.turn; s.scale.setScalar(SIZE);
    town.add(s);
    town.userData.patch(f.x, f.z, 1.0, 1.0);
  }
}

// ---- shapes ----
// A box with round edges and corners, r deep. Each edge is bent in `steps`
// steps. It starts as a plain box whose points crowd near the edges, then
// every point is pulled onto the round shape.
function roundBox(w, h, d, steps, r) {
  const half = [w / 2, h / 2, d / 2], n = steps * 2 + 1;
  r = Math.min(r, ...half);
  const geo = new THREE.BoxGeometry(1, 1, 1, n, n, n);
  const pos = geo.attributes.position, nor = geo.attributes.normal;
  // A place across the plain box (0 to n) to a place on this box: `steps`
  // short steps at each end, one long step in the middle.
  const along = (i, a) => i <= steps ? -a + r * i / steps : i >= n - steps ? a - r * (n - i) / steps : (i - steps) / (n - 2 * steps) * 2 * (a - r) - (a - r);
  for (let v = 0; v < pos.count; v++) {
    const p = [0, 1, 2].map(k => along(Math.round((pos.getComponent(v, k) + 0.5) * n), half[k]));
    const core = p.map((x, k) => Math.max(-(half[k] - r), Math.min(half[k] - r, x)));
    const out = p.map((x, k) => x - core[k]), len = Math.hypot(...out) || 1;
    pos.setXYZ(v, ...core.map((c, k) => c + out[k] / len * r));
    nor.setXYZ(v, ...out.map(o => o / len));
  }
  return geo;
}
// The outline of a flat piece of ground with round corners, r deep: from x0
// to x1 and from z0 to z1, as seen from above.
function plot(x0, z0, x1, z1, r) {
  const s = new THREE.Shape();
  s.moveTo(x0 + r, -z0); s.lineTo(x1 - r, -z0); s.absarc(x1 - r, -z0 - r, r, Math.PI / 2, 0, true);
  s.lineTo(x1, -z1 + r); s.absarc(x1 - r, -z1 + r, r, 0, -Math.PI / 2, true);
  s.lineTo(x0 + r, -z1); s.absarc(x0 + r, -z1 + r, r, -Math.PI / 2, -Math.PI, true);
  s.lineTo(x0, -z0 - r); s.absarc(x0 + r, -z0 - r, r, Math.PI, Math.PI / 2, true);
  return s;
}

function solid(geo, material, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  return m;
}

// `clouds: false` leaves the clouds out, for a page that draws its own and
// moves them without drawing the town again.
export function buildTown(pal, {clouds = true} = {}) {
  const town = new THREE.Group(), M = paint;
  // A flat thing seen from the side would count as all edge and go dark, so
  // the ground, the streets and the water get no darker edge.
  const flat = color => paint(color, {rim: 0});
  const rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(7);
  // A soft dark patch on the ground under a thing.
  const patch = (x, z, w, d) => {
    const b = blob(pal.shadow, w, d, 0.5);
    b.position.set(x - w * 0.06, 0.012, z + d * 0.05);
    town.add(b);
  };
  town.userData.patch = patch;
  // Is this place on a street, in the water, under a house or under a
  // Smiski? `m` is how far to stay clear. The small things that are spread
  // over the ground ask this first.
  const taken = (x, z, m = 0.4) =>
    (Math.abs(z - MAIN.z) < MAIN.wide / 2 + m && Math.abs(x) < MAIN.reach + m)
    || (Math.abs(x - CROSS.x) < CROSS.wide / 2 + m && z > CROSS.back - m && z < CROSS.front + m)
    || Math.hypot(x - SQUARE.x, z - SQUARE.z) < SQUARE.r + m
    || Math.hypot((x - POND.x) / (POND.r + m), (z - POND.z) / (POND.r * POND.squash + m)) < 1
    || (Math.abs(x - SKATE.x) < SKATE.w / 2 + m && Math.abs(z - SKATE.z) < SKATE.d / 2 + m)
    || HOUSES.some(h => Math.hypot(x - h[0], z - h[1]) < 1.6 * h[7] + m)
    || SPOTS.some(s => Math.hypot(x - s[0], z - s[1]) < 0.7 + m);

  // ---- the island: a slab of ground on a lump of earth ----
  const edge = new THREE.Shape(Array.from({length: 160}, (_, i) => {
    const [x, z] = shore(i / 160 * Math.PI * 2);
    return new THREE.Vector2(x, -z);
  }));
  const top = solid(new THREE.ExtrudeGeometry(edge, {depth: 0.24, bevelEnabled: true, bevelSize: 0.1, bevelThickness: 0.1, bevelSegments: 3}), flat(pal.ground), 0, -0.34, 0);
  top.rotation.x = -Math.PI / 2;
  town.add(top);
  // The earth: a smooth bowl under the slab. It stays wide near the top, so
  // its front shows under the edge of the ground. Small steps keep it round:
  // on a coarse bowl the pen draws scratches where it turns under.
  const N = 200, RINGS = 34, at = [], faces = [];
  for (let r = 0; r <= RINGS; r++) {
    const down = r / RINGS * Math.PI / 2, k = 0.975 * Math.sqrt(Math.cos(down));
    for (let i = 0; i < N; i++) at.push(...((x, z) => [x, -0.3 - 3.5 * Math.sin(down), z])(...shore(i / N * Math.PI * 2, k)));
  }
  for (let r = 0; r < RINGS; r++) for (let i = 0; i < N; i++) {
    const a = r * N + i, b = r * N + (i + 1) % N;
    faces.push(a, b, a + N, b, b + N, a + N);
  }
  const lump = new THREE.BufferGeometry();
  lump.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
  lump.setIndex(faces);
  lump.computeVertexNormals();
  town.add(new THREE.Mesh(lump, M(pal.earth)));

  // Soft worn places, so the ground is not one flat sheet.
  for (const [x, z, w, d] of [[-6.4, 4.6, 8, 5], [6.6, 4.8, 8, 5], [0, 6.4, 6, 4], [-8.6, -4.4, 7, 4], [8.6, -4.6, 7, 4], [-3.2, -5.4, 6, 3.4], [3.4, -5.2, 6, 3.4], [-10.6, 1.0, 4, 3], [10.8, 1.2, 4, 3]]) {
    const worn = blob(pal.shadow, w, d, 0.2);
    worn.position.set(x, 0.006, z);
    town.add(worn);
  }

  // ---- the streets, the square and the skate spot: flat on the ground ----
  // Each has a darker copy under it that is a little bigger: its kerb. All
  // the kerbs lie lower than all the streets, so no kerb crosses a street.
  const lay = (shape, color, y) => {
    const m = solid(new THREE.ShapeGeometry(shape, 20), flat(color), 0, y, 0);
    m.rotation.x = -Math.PI / 2;
    town.add(m);
  };
  const paved = (x0, z0, x1, z1, r, color = pal.street) => {
    lay(plot(x0 - 0.09, z0 - 0.09, x1 + 0.09, z1 + 0.09, r + 0.09), pal.kerb, 0.003);
    lay(plot(x0, z0, x1, z1, r), color, 0.008);
  };
  const disc = (x, z, r) => new THREE.Shape().absellipse(x, -z, r, r, 0, Math.PI * 2);
  paved(-MAIN.reach, MAIN.z - MAIN.wide / 2, MAIN.reach, MAIN.z + MAIN.wide / 2, MAIN.wide / 2);
  paved(CROSS.x - CROSS.wide / 2, CROSS.back, CROSS.x + CROSS.wide / 2, CROSS.front, CROSS.wide / 2);
  lay(disc(SQUARE.x, SQUARE.z, SQUARE.r + 0.09), pal.kerb, 0.003);
  lay(disc(SQUARE.x, SQUARE.z, SQUARE.r), pal.street, 0.008);
  paved(SKATE.x - SKATE.w / 2, SKATE.z - SKATE.d / 2, SKATE.x + SKATE.w / 2, SKATE.z + SKATE.d / 2, 0.6, pal.court);

  // ---- clouds beside the island, lower than the ground ----
  // They are on layer 1: no pen line, so they stay soft and far.
  const white = paint(pal.cloud, {shade: pal.cloudShade, rim: 0.7});
  for (const [x, y, z, s] of clouds ? [[-15.9, -3.3, -12.9, 1.9], [15.3, -3.6, 7.8, 2.2], [14.1, -3.0, -14.4, 1.2], [-15.6, -3.9, 9.6, 1.35]] : []) {
    const g = new THREE.Group();
    for (const [dx, dy, dz, r] of [[0, 0, 0, 1], [1.05, -0.14, 0.1, 0.72], [-1.0, -0.16, 0.05, 0.66], [0.45, 0.08, -0.5, 0.7], [-0.45, -0.06, 0.5, 0.6], [1.75, -0.24, 0.2, 0.42], [-1.65, -0.26, 0.15, 0.4]]) {
      const puff = solid(new THREE.SphereGeometry(r, 28, 18), white, dx, dy, dz);
      puff.scale.y = 0.6;
      puff.layers.set(1);
      g.add(puff);
    }
    g.position.set(x, y, z); g.scale.setScalar(s);
    town.add(g);
  }

  // ---- houses: with a gable roof, a mushroom cap or a peak ----
  // A house with two floors has taller walls and a second row of windows.
  function house([x, z, turn, kind, wall, roof, floors, size]) {
    const g = new THREE.Group();
    const round = kind === 'cap', wallC = pal.walls[wall], roofC = pal.roofs[roof];
    const w = 1.7, h = 1.25 + (floors - 1) * 1.05, d = round ? 1.4 : 1.5;
    g.add(round
      ? solid(new THREE.CylinderGeometry(0.66, 0.74, h, 36), M(wallC), 0, h / 2, 0)
      : solid(roundBox(w, h, d, 5, 0.16), M(wallC), 0, h / 2 - 0.02, 0));
    if (kind === 'peak') {
      // Each of the four sides is flat. With one soft bend around the roof,
      // the pen smears its line over the sides.
      const sides = new THREE.ConeGeometry(1.36, 1.0, 4, 1).toNonIndexed();
      sides.computeVertexNormals();
      const r = solid(sides, M(roofC), 0, h + 0.46, 0);
      r.rotation.y = Math.PI / 4;
      g.add(r);
    } else if (kind === 'gable') {
      const s = new THREE.Shape();
      s.moveTo(-1.02, 0); s.lineTo(1.02, 0); s.lineTo(0, 0.86); s.closePath();
      g.add(solid(new THREE.ExtrudeGeometry(s, {depth: d + 0.2, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05, bevelSegments: 3}), M(roofC), 0, h - 0.04, -(d + 0.2) / 2));
      g.add(solid(roundBox(0.26, 0.6, 0.26, 2, 0.04), M(wallC), 0.5, h + 0.55, -0.2));   // the chimney
    } else {
      const r = solid(new THREE.SphereGeometry(1.22, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2), M(roofC), 0, h - 0.12, 0);
      r.scale.y = 0.78;
      g.add(r, solid(new THREE.CylinderGeometry(1.22, 1.22, 0.06, 40), M('#f6ead8'), 0, h - 0.13, 0));
      for (const [a, b] of [[0.5, 0.5], [1.9, 0.75], [3.2, 0.45], [4.5, 0.8], [5.6, 0.35]]) {
        const dot = solid(new THREE.SphereGeometry(0.17, 16, 10), M('#fff6ea'),
          Math.cos(a) * 1.16 * Math.sin(b + 0.5), h - 0.12 + Math.cos(b + 0.5) * 0.93, Math.sin(a) * 1.16 * Math.sin(b + 0.5));
        dot.scale.setScalar(0.9);
        g.add(dot);
      }
    }
    const fz = round ? 0.7 : d / 2;
    g.add(solid(roundBox(0.4, 0.68, 0.1, 3, 0.05), M(pal.door), round ? 0 : -0.3, 0.33, fz));
    g.add(solid(new THREE.SphereGeometry(0.03, 10, 8), M('#e9b83a'), (round ? 0 : -0.3) + 0.12, 0.33, fz + 0.06));
    if (round) {
      const pane = solid(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 24), M(pal.glass), 0.5, 0.78, 0.5);
      pane.rotation.set(Math.PI / 2, 0, -0.78);
      g.add(pane);
    } else for (let f = 0; f < floors; f++) for (const wx of f ? [-0.38, 0.38] : [0.38]) {
      const pane = solid(new THREE.CylinderGeometry(0.2, 0.2, 0.06, 28), M(pal.glass), wx, 0.72 + f * 1.05, fz);
      pane.rotation.x = Math.PI / 2;
      g.add(pane, solid(new THREE.TorusGeometry(0.21, 0.035, 8, 28), M('#fffaf0'), wx, 0.72 + f * 1.05, fz + 0.02));
    }
    g.position.set(x, 0, z);
    g.rotation.y = turn;
    g.scale.setScalar(HOUSE * size);
    town.add(g);
    patch(x, z, 3.4 * HOUSE * size, 3.0 * HOUSE * size);
    // Stepping stones from the door of a front house to the main street.
    if (z > -5 && !turn) for (const sz of [-1.75, -1.1, -0.45])
      town.add(solid(new THREE.CylinderGeometry(0.24, 0.27, 0.06, 20), flat(pal.stone), x + (round ? 0 : -0.39) + (rnd() - 0.5) * 0.12, 0.03, sz + (rnd() - 0.5) * 0.1));
  }
  HOUSES.forEach(house);

  // ---- the fountain in the square ----
  const pale = M('#efe7d6');
  town.add(solid(new THREE.CylinderGeometry(1.05, 1.14, 0.34, 44), pale, SQUARE.x, 0.17, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.9, 0.9, 0.04, 44), flat(pal.water), SQUARE.x, 0.335, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.12, 0.17, 0.7, 16), pale, SQUARE.x, 0.68, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.44, 0.2, 0.15, 28), pale, SQUARE.x, 1.06, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.37, 0.37, 0.03, 28), flat(pal.water), SQUARE.x, 1.135, SQUARE.z));
  town.add(solid(new THREE.SphereGeometry(0.12, 18, 12), pale, SQUARE.x, 1.24, SQUARE.z));
  patch(SQUARE.x, SQUARE.z, 3.0, 2.4);

  // ---- trees: around the back and the sides, and a few small ones in front ----
  function tree(x, z, s, kind) {
    const g = new THREE.Group();
    g.add(solid(new THREE.CylinderGeometry(0.1, 0.14, 0.9, 10), M(pal.trunk), 0, 0.45, 0));
    if (kind === 'pine') {
      for (const [y, r] of [[0.95, 0.62], [1.4, 0.5], [1.8, 0.36]]) g.add(solid(new THREE.ConeGeometry(r, 0.75, 20), M(pal.leaf[0]), 0, y, 0));
    } else {
      for (const [dx, y, dz, r] of [[0, 1.25, 0, 0.62], [0.36, 1.05, 0.1, 0.42], [-0.34, 1.1, -0.08, 0.44], [0.05, 1.62, 0.02, 0.4]])
        g.add(solid(new THREE.IcosahedronGeometry(r, 4), M(pal.leaf[1]), dx, y, dz));
    }
    g.position.set(x, 0, z); g.scale.setScalar(s);
    town.add(g);
    patch(x, z, 1.9 * s, 1.5 * s);
  }
  // Along the back edge and the sides, where a tree hides nothing.
  [204, 214, 223, 232, 246, 256, 284, 294, 308, 317, 326, 336].forEach((deg, i) => {
    const [x, z] = shore(deg * Math.PI / 180, 0.86 + 0.05 * rnd());
    if (!HOUSES.some(h => Math.hypot(x - h[0], z - h[1]) < 1.5 * h[7])) tree(x, z, 1.05 + rnd() * 0.3, i % 2 ? 'pine' : 'round');
  });
  for (const [x, z, s, kind] of [[-2.7, -6.6, 1.0, 'round'], [2.8, -6.5, 1.05, 'pine'], [-9.2, -5.2, 1.2, 'round'], [9.3, -5.1, 1.15, 'pine'],
    [-12.1, -0.5, 1.1, 'pine'], [12.1, -0.5, 1.1, 'round'], [-3.9, 8.4, 0.8, 'round'], [4.4, 8.6, 0.8, 'pine']]) tree(x, z, s, kind);

  // ---- bushes and small mushrooms, spread over the free ground ----
  const free = (m, far = 0.88) => {
    for (let tries = 0; tries < 200; tries++) {
      const [x, z] = shore(rnd() * Math.PI * 2, Math.sqrt(rnd()) * far);
      if (!taken(x, z, m)) return [x, z];
    }
    return [0, -20];   // nowhere left: out of sight
  };
  for (let i = 0; i < 22; i++) {
    const [x, z] = free(0.6), s = 0.75 + rnd() * 0.3;
    for (const [dx, dz, r] of [[0, 0, 0.34], [0.3, 0.08, 0.25], [-0.27, 0.05, 0.23]]) {
      const b = solid(new THREE.IcosahedronGeometry(r * s, 3), M(pal.leaf[i % 2]), x + dx * s, r * s * 0.6, z + dz * s);
      b.scale.y = 0.8;
      town.add(b);
    }
    patch(x, z, 1.1 * s, 0.9 * s);
  }
  for (let i = 0; i < 44; i++) {
    const [x, z] = free(0.25, 0.92), c = ['#ff7d6e', '#ffd15c', '#f5a6d0'][i % 3];
    town.add(solid(new THREE.CylinderGeometry(0.035, 0.045, 0.16, 8), M('#f6ead8'), x, 0.08, z));
    town.add(solid(new THREE.SphereGeometry(0.12, 16, 10, 0, 7, 0, Math.PI / 2), M(c), x, 0.14, z));
  }

  // ---- the pond, with stones around it ----
  const pond = solid(new THREE.CylinderGeometry(POND.r, POND.r, 0.04, 56), flat(pal.water), POND.x, 0.025, POND.z);
  pond.scale.z = POND.squash;
  town.add(pond);
  for (let i = 0; i < 24; i++) {
    const a = i / 24 * Math.PI * 2 + rnd() * 0.2, s = 0.13 + rnd() * 0.08;
    const rock = solid(new THREE.IcosahedronGeometry(s, 2), M('#cfc9bd'), POND.x + Math.cos(a) * (POND.r + 0.06), 0.04, POND.z + Math.sin(a) * (POND.r * POND.squash + 0.06));
    rock.scale.y = 0.6;
    town.add(rock);
  }

  // ---- the skate spot: a ramp and a rail on the court ----
  // The ramp stands corner on and rises towards the back right, so the
  // camera sees its slope and one of its sides.
  const wedge = new THREE.Shape();
  wedge.moveTo(0, 0); wedge.lineTo(1.5, 0); wedge.lineTo(1.5, 0.55); wedge.closePath();
  const ramp = solid(new THREE.ExtrudeGeometry(wedge, {depth: 1.3, bevelEnabled: false}), M('#d3ccbc'), 7.7, 0, 4.7);
  ramp.rotation.y = Math.PI / 4;
  town.add(ramp);
  patch(8.7, 4.6, 2.4, 2.0);
  const bar = solid(new THREE.CylinderGeometry(0.035, 0.035, 1.7, 10), M(pal.post), 5.2, 0.3, 6.35);
  bar.rotation.z = Math.PI / 2;
  town.add(bar);
  for (const x of [4.5, 5.9]) town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, 0.3, 8), M(pal.post), x, 0.15, 6.35));
  patch(5.2, 6.35, 2.0, 0.5);

  // ---- street lamps ----
  for (const [x, z] of [[-5.9, -0.4], [5.9, -0.4], [-9.3, -0.4], [9.3, -0.4], [1.2, 5.6], [-1.2, 7.3], [-2.7, -2.0], [2.7, -2.0]]) {
    town.add(solid(new THREE.CylinderGeometry(0.045, 0.07, 1.9, 12), M(pal.post), x, 0.95, z));
    town.add(solid(new THREE.CylinderGeometry(0.2, 0.12, 0.1, 16), M(pal.post), x, 2.14, z));
    town.add(solid(new THREE.SphereGeometry(0.15, 20, 14), M('#f7f1e4'), x, 1.98, z));
    patch(x, z, 0.7, 0.6);
  }

  // ---- benches: behind the pond, and behind the skate spot ----
  const wood = M('#a9774d');
  for (const [x, z, turn] of [[-6.8, 3.1, 0.1], [9.4, 2.9, -0.25]]) {
    const bench = new THREE.Group();
    bench.add(solid(roundBox(1.0, 0.07, 0.32, 2, 0.03), wood, 0, 0.3, 0), solid(roundBox(1.0, 0.3, 0.06, 2, 0.03), wood, 0, 0.52, -0.15));
    for (const bx of [-0.4, 0.4]) bench.add(solid(new THREE.BoxGeometry(0.06, 0.3, 0.26), wood, bx, 0.15, 0));
    bench.position.set(x, 0, z); bench.rotation.y = turn;
    town.add(bench);
    patch(x, z, 1.5, 0.8);
  }

  // ---- a signpost where the cross street meets the front edge ----
  town.add(solid(new THREE.CylinderGeometry(0.04, 0.05, 0.8, 10), wood, 1.3, 0.4, 8.5));
  const board = solid(roundBox(0.62, 0.26, 0.06, 2, 0.03), M('#f6ead8'), 1.3, 0.72, 8.54);
  board.rotation.y = -0.2;
  town.add(board);
  patch(1.3, 8.5, 0.7, 0.5);
  return town;
}
