// The Smiski town: a small island in a very blue sky, made to be seen from
// above, the way Clash of Clans shows a village. On it: three houses, trees,
// a pond, a street lamp, a bench and the Smiskis. It is drawn the way ink.js
// draws (flat colour, soft shade, a pen line). A palette says what colour
// each thing is.
//
//   const town = buildTown(PALETTES.sand);  addSmiskis(town, grow(DEMO));
//
// This file needs only three.js and ink.js, so a TV theme can carry it. The
// Smiskis come from outside: grown on the spot (people.js) or built ahead of
// time (pack.js).
//
// x is to the right of the picture and z is towards the front of it. The
// camera looks from the front and from above, so a thing hides the ground
// behind it for about one and a half times its own height.
import * as THREE from 'three';
import {paint, blob} from './ink.js';

const SKY = {sky: '#1479f2', cloud: '#ffffff', cloudShade: '#a6d0fc'};   // Chris, 2026-10-06: "blue. Very blue."
export const PALETTES = {
  // The ground keeps the cream of the Smiski box.
  sand: {
    ...SKY, ground: '#f4dfbb', earth: '#cf9462', shadow: '#c69c70',
    walls: ['#fbf1dc', '#f8dfc6', '#e3ecdf'], roofs: ['#ecc93e', '#5fa8a0', '#c8523f'], door: '#8f5f40', glass: '#f6dc7c',
    stone: '#e2c79c', leaf: ['#6fae7f', '#8fc596'], trunk: '#9a6a48', water: '#93d2d8', post: '#3d4a44',
  },
  // The same sky over green grass.
  grass: {
    ...SKY, ground: '#a8d088', earth: '#b98358', shadow: '#6fa565',
    walls: ['#fbf1dc', '#f8dfc6', '#eef0e6'], roofs: ['#ecc93e', '#5fa8a0', '#e0694f'], door: '#8f5f40', glass: '#f6dc7c',
    stone: '#f0e6cc', leaf: ['#55986b', '#72b27c'], trunk: '#9a6a48', water: '#8fd0e6', post: '#3d4a44',
  },
};

// The island is an oval with a soft wobble: half its width and half its depth.
export const LAND = [9.0, 6.9];
// The point on its edge at angle a. k under 1 is a point further in.
function shore(a, k = 1) {
  const w = k * (1 + 0.035 * Math.sin(3 * a + 0.6) + 0.025 * Math.sin(5 * a + 2.1));
  return [Math.cos(a) * LAND[0] * w, Math.sin(a) * LAND[1] * w];
}
// Where the camera looks. `middle` is the middle of the picture on the TV:
// the island with its trees and the earth under it sits evenly around it.
// `near` is where a view that shows only a part of the town starts.
export const VIEW = {middle: [0, 0, -0.35], near: [0.6, 0.6, 1.8]};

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
  // the ground, the stones and the water get no darker edge.
  const flat = color => paint(color, {rim: 0});
  const rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(7);
  // A soft dark patch on the ground under a thing.
  const patch = (x, z, w, d) => {
    const b = blob(pal.shadow, w, d, 0.5);
    b.position.set(x - w * 0.06, 0.012, z + d * 0.05);
    town.add(b);
  };
  town.userData.patch = patch;

  // ---- the island: a slab of ground on a lump of earth ----
  const edge = new THREE.Shape(Array.from({length: 120}, (_, i) => {
    const [x, z] = shore(i / 120 * Math.PI * 2);
    return new THREE.Vector2(x, -z);
  }));
  const top = solid(new THREE.ExtrudeGeometry(edge, {depth: 0.24, bevelEnabled: true, bevelSize: 0.1, bevelThickness: 0.1, bevelSegments: 3}), flat(pal.ground), 0, -0.34, 0);
  top.rotation.x = -Math.PI / 2;
  town.add(top);
  // The earth: a smooth bowl under the slab. It stays wide near the top, so
  // its front shows under the edge of the ground. Small steps keep it round:
  // on a coarse bowl the pen draws scratches where it turns under.
  const N = 160, RINGS = 30, at = [], faces = [];
  for (let r = 0; r <= RINGS; r++) {
    const down = r / RINGS * Math.PI / 2, k = 0.972 * Math.sqrt(Math.cos(down));
    for (let i = 0; i < N; i++) at.push(...((x, z) => [x, -0.3 - 2.5 * Math.sin(down), z])(...shore(i / N * Math.PI * 2, k)));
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
  for (const [x, z, w, d] of [[0.2, 0.6, 7, 5], [-4.4, -0.2, 5, 3.4], [4.6, 0.4, 5, 3.6], [0.4, 4.2, 6, 3], [-1.2, -4.0, 6, 3], [5.6, -4.0, 4, 2.6]]) {
    const worn = blob(pal.shadow, w, d, 0.2);
    worn.position.set(x, 0.006, z);
    town.add(worn);
  }

  // ---- clouds beside the island, lower than the ground ----
  // They are on layer 1: no pen line, so they stay soft and far.
  const white = paint(pal.cloud, {shade: pal.cloudShade, rim: 0.7});
  for (const [x, y, z, s] of clouds ? [[-10.6, -2.2, -8.6, 1.25], [10.2, -2.4, 5.2, 1.45], [9.4, -2.0, -9.6, 0.8], [-10.4, -2.6, 6.4, 0.9]] : []) {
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

  // ---- houses: one with a gable roof, one mushroom, one with a peak ----
  const HOUSE = 1.3;   // how big a house is beside a Smiski
  function house(x, z, turn, kind, wall, roof) {
    const g = new THREE.Group();
    const round = kind === 'cap';
    const w = 1.7, h = 1.25, d = round ? 1.4 : 1.5;
    g.add(round
      ? solid(new THREE.CylinderGeometry(0.66, 0.74, h, 36), M(wall), 0, h / 2, 0)
      : solid(roundBox(w, h, d, 5, 0.16), M(wall), 0, h / 2 - 0.02, 0));
    if (kind === 'peak') {
      const r = solid(new THREE.ConeGeometry(1.36, 1.0, 4, 1), M(roof), 0, h + 0.46, 0);
      r.rotation.y = Math.PI / 4;
      g.add(r);
    } else if (kind === 'gable') {
      const s = new THREE.Shape();
      s.moveTo(-1.02, 0); s.lineTo(1.02, 0); s.lineTo(0, 0.86); s.closePath();
      g.add(solid(new THREE.ExtrudeGeometry(s, {depth: d + 0.2, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05, bevelSegments: 3}), M(roof), 0, h - 0.04, -(d + 0.2) / 2));
      g.add(solid(roundBox(0.26, 0.6, 0.26, 2, 0.04), M(wall), 0.5, h + 0.55, -0.2));   // the chimney
    } else {
      const r = solid(new THREE.SphereGeometry(1.22, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2), M(roof), 0, h - 0.12, 0);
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
    } else {
      const pane = solid(new THREE.CylinderGeometry(0.2, 0.2, 0.06, 28), M(pal.glass), 0.38, 0.72, fz);
      pane.rotation.x = Math.PI / 2;
      g.add(pane, solid(new THREE.TorusGeometry(0.21, 0.035, 8, 28), M('#fffaf0'), 0.38, 0.72, fz + 0.02));
    }
    g.position.set(x, 0, z);
    g.rotation.y = turn;
    g.scale.setScalar(HOUSE);
    town.add(g);
    patch(x, z, 3.4 * HOUSE, 3.0 * HOUSE);
  }
  // The two at the sides stand corner on, so each shows two walls.
  house(-4.9, -2.3, Math.PI / 4, 'gable', pal.walls[0], pal.roofs[0]);
  house(0.2, -4.2, 0, 'cap', pal.walls[1], pal.roofs[2]);
  house(5.0, -2.1, -Math.PI / 4, 'peak', pal.walls[2], pal.roofs[1]);

  // ---- trees, around the edge ----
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
  for (const [x, z, s, kind] of [[-7.3, -1.0, 1.25, 'round'], [-6.2, -3.9, 1.3, 'pine'], [-3.0, -5.5, 1.15, 'pine'], [-1.7, -5.9, 1.0, 'round'],
    [2.6, -5.7, 1.1, 'round'], [4.2, -5.2, 1.2, 'pine'], [6.6, -3.4, 1.25, 'round'], [7.5, -0.4, 1.15, 'pine'],
    [7.0, 2.4, 1.0, 'round'], [5.0, 4.3, 0.95, 'pine'], [-7.2, 2.4, 1.05, 'pine']]) tree(x, z, s, kind);

  // ---- bushes ----
  for (const [x, z, s] of [[-3.2, -3.1, 1.0], [-6.3, 0.5, 0.9], [-1.5, -3.6, 0.8], [1.9, -3.5, 0.9], [6.4, -0.9, 1.0], [3.3, 3.7, 0.85], [-3.0, 5.0, 0.8], [-6.0, 4.3, 0.9]]) {
    for (const [dx, dz, r] of [[0, 0, 0.34], [0.3, 0.08, 0.25], [-0.27, 0.05, 0.23]]) {
      const b = solid(new THREE.IcosahedronGeometry(r * s, 3), M(pal.leaf[1]), x + dx * s, r * s * 0.6, z + dz * s);
      b.scale.y = 0.8;
      town.add(b);
    }
    patch(x, z, 1.1 * s, 0.9 * s);
  }

  // ---- stepping stones: from each door to the middle, and on to the front ----
  for (const [x, z] of [[-3.93, -1.13], [-3.18, -0.86], [-2.43, -0.58], [-1.68, -0.31], [-0.92, -0.03],
    [0.2, -2.7], [0.22, -1.9], [0.18, -1.1], [0.2, -0.3],
    [3.5, -1.41], [2.79, -1.05], [2.08, -0.68], [1.37, -0.31], [0.66, 0.06],
    [0.2, 0.42], [0.15, 1.2], [0.0, 2.0], [-0.1, 2.8], [0.0, 3.6], [0.15, 4.4], [0.2, 5.2]])
    town.add(solid(new THREE.CylinderGeometry(0.24, 0.27, 0.06, 20), flat(pal.stone), x + (rnd() - 0.5) * 0.12, 0.03, z + (rnd() - 0.5) * 0.12));

  // ---- the pond, with stones around it ----
  const pool = [-4.6, 2.9];
  const pond = solid(new THREE.CylinderGeometry(1.5, 1.5, 0.04, 48), flat(pal.water), pool[0], 0.025, pool[1]);
  pond.scale.z = 0.72;
  town.add(pond);
  for (let i = 0; i < 18; i++) {
    const a = i / 18 * Math.PI * 2 + rnd() * 0.2, s = 0.13 + rnd() * 0.08;
    const rock = solid(new THREE.IcosahedronGeometry(s, 2), M('#cfc9bd'), pool[0] + Math.cos(a) * 1.56, 0.04, pool[1] + Math.sin(a) * 1.14);
    rock.scale.y = 0.6;
    town.add(rock);
  }

  // ---- small mushrooms ----
  for (const [x, z, c] of [[-6.4, 2.0, '#ff7d6e'], [-1.0, 5.2, '#ffd15c'], [4.4, 2.9, '#ff7d6e'], [6.0, 0.9, '#f5a6d0'], [1.6, -2.1, '#ffd15c'],
    [-1.9, -1.9, '#f5a6d0'], [5.9, 3.3, '#ffd15c'], [-6.6, 3.9, '#f5a6d0'], [2.3, 5.0, '#ff7d6e'], [-3.3, 0.9, '#ffd15c'], [3.1, 0.6, '#f5a6d0'],
    [-0.9, -5.0, '#ff7d6e'], [7.6, -2.0, '#ffd15c'], [-7.9, 0.6, '#ff7d6e']]) {
    town.add(solid(new THREE.CylinderGeometry(0.035, 0.045, 0.16, 8), M('#f6ead8'), x, 0.08, z));
    town.add(solid(new THREE.SphereGeometry(0.12, 16, 10, 0, 7, 0, Math.PI / 2), M(c), x, 0.14, z));
  }

  // ---- the street lamp, between two of the paths ----
  const lamp = [1.3, 0, -1.45];
  town.add(solid(new THREE.CylinderGeometry(0.045, 0.07, 1.9, 12), M(pal.post), lamp[0], 0.95, lamp[2]));
  town.add(solid(new THREE.CylinderGeometry(0.2, 0.12, 0.1, 16), M(pal.post), lamp[0], 2.14, lamp[2]));
  town.add(solid(new THREE.SphereGeometry(0.15, 20, 14), M('#f7f1e4'), lamp[0], 1.98, lamp[2]));
  patch(lamp[0], lamp[2], 0.7, 0.6);

  // ---- a bench behind the pond ----
  const bench = new THREE.Group(), wood = M('#a9774d');
  bench.add(solid(roundBox(1.0, 0.07, 0.32, 2, 0.03), wood, 0, 0.3, 0), solid(roundBox(1.0, 0.3, 0.06, 2, 0.03), wood, 0, 0.52, -0.15));
  for (const x of [-0.4, 0.4]) bench.add(solid(new THREE.BoxGeometry(0.06, 0.3, 0.26), wood, x, 0.15, 0));
  bench.position.set(-4.7, 0, 1.2); bench.rotation.y = 0.12;
  town.add(bench);
  patch(-4.7, 1.2, 1.5, 0.8);

  // ---- a signpost where the path meets the front edge ----
  town.add(solid(new THREE.CylinderGeometry(0.04, 0.05, 0.8, 10), wood, 0.95, 0.4, 5.5));
  const board = solid(roundBox(0.62, 0.26, 0.06, 2, 0.03), M('#f6ead8'), 0.95, 0.72, 5.54);
  board.rotation.y = -0.2;
  town.add(board);
  patch(0.95, 5.5, 0.7, 0.5);
  return town;
}

// Who is in the town. Until the phone page saves real ones, these four show
// the outfit sets: streetwear, Link, no clothes (the pose on the box), skate.
// `head` is [turn, tilt] of the head in degrees. Each one looks up a little,
// because the camera is above them.
export const DEMO = [
  {x: 0.95, z: 2.1, turn: -0.15, pose: 'wave', head: [-4, 20], wear: [['hoodie', '#26272d'], ['beanie', '#e4572e'], ['cuff', '#c7431f'], ['chain'], ['shoes', '#f4f1ea'], ['soles', '#d9382c']]},
  {x: 3.7, z: 1.7, turn: -0.4, pose: 'hold', head: [10, 20], wear: [['tunic', '#4f9d3f'], ['cap', '#4f9d3f'], ['belt'], ['boots', '#7a4e2d'], ['shield'], ['sword']]},
  {x: -1.9, z: 3.6, turn: 0.5, pose: 'hug', head: [-14, 22], wear: []},
  {x: -2.2, z: 0.75, turn: 0.5, pose: 'ride', head: [-12, 20], wear: [['helmet', '#20222a'], ['tee', '#f2c53d'], ['shoes', '#20222a'], ['soles', '#f4f1ea'], ['board', '#18b7a0']]},
];
export const SIZE = 1.3;   // how tall a Smiski is beside a house

// Stand the Smiskis in the town. `figures` holds one built Smiski for each
// entry of the list, in the same order.
export function addSmiskis(town, figures, list = DEMO) {
  list.forEach((f, i) => {
    const s = figures[i];
    s.position.set(f.x, 0, f.z); s.rotation.y = f.turn; s.scale.setScalar(SIZE);
    town.add(s);
    town.userData.patch(f.x, f.z, 1.0, 1.0);
  });
}
