// The Smiski island's shapes: a long island in a blue sea, made to be seen
// from every side, because the camera circles it. Chris, 2026-10-06, sent a
// picture of the island of the game Tomodachi Life and said "this represents
// how I want the island to look", then "larger and longer and have levels",
// "rich and full of space and detail", and on 2026-10-07 "more variance, like
// a different topography" and "twice the size".
// So the ground goes up and down. At the water: three beaches with palms, a
// stone quay with a pier, cliffs, two small islands. On the low ground: the
// main street with a bridge, the square, a park with a pond, a playground, a
// skate spot, a market, a harbour walk, fields with a windmill on a hill, and
// a forest hill. At the back left a mountain of three steps with a rock peak,
// and a stream that falls from step to step and runs to the sea. At the back
// right the heights, two steps with the lookout tower. At the right end a
// rock with the lighthouse. Between mountain and heights a valley with the
// hall, down to a beach at the back. 23 houses stand on it, high and low.
// It is drawn the way ink.js draws (flat colour, soft shade).
//
//   const town = buildTown(PALETTES.isle);
//   town.userData.moving    the parts that move with the Smiskis: a door for
//                           each house, and the lit windows of each house
//                           (folk.js moves them)
//   town.userData.tick(t)   each frame: the sea, the clouds, the boats and the
//                           windmill move
//   town.userData.haze(a, b)   the sea fades into the sky from a to b units
//                           away from the camera
//   town.userData.sky(row)  where the sky meets the sea in the picture: 0 is
//                           the top of the picture and 1 the bottom
//   town.userData.fade(way, dt)   fade the houses that stand in the close
//                           camera's way; true while one is still changing
//   town.userData.lights(k, t)   the night's glows: 0 off by day, 1 full at
//                           night; t turns the lighthouse's beam
//
// Where each thing stands, and how high the ground is, is in plan.js. The
// Smiskis are not in this file: life.js says what each one does, and folk.js
// shows them.
//
// What it costs: every still shape is put into one mesh (fuse in ink.js), and
// the colours of the ground (grass, sand, stone, water, streets, paths, soft
// shadows) are one picture seen from above. So the whole island is a few draws.
import * as THREE from 'three';
import {paint, paintMap, fuse, FALL, SUN, GLOW} from './ink.js';
import {MIDDLE, shore, sand, coast, soil, high, howFarOut, tierAt, rim, rimAt, tierOf, waterAt, LAND, COAST, WATER, SEA, QUAY, STEPS, PIER, BOATS, HULL, BRIDGE,
  TIERS, STAIRS, RIVER, POOLS, KNOLLS, ISLETS, TOWER, LIGHT, PEAK, MILL, FENCES, FIELDS, SANDS,
  MAIN, CROSS, UPPER, PROM, SQUARE, POND, SKATE, RAMP, RAIL, STALLS, PLAY, HOUSES, HOUSE, DOOR, DOORS,
  LAMPS, BENCHES, NODES, EDGES, STREETS, PLACES, STARTS, ROCKS, BOLLARDS, SEAT,
  ISLES, ISLE_WATER, isleShore, isleOut, isleSoil, DECKS, PLATFORM, RAILWAY, TRACK, TRAIN, STATIONS, railAt, BANDED, bandedAt, FAR_HOUSES, FAR_BENCHES, landAt,
  CITY, cityAt, CITY_BENCHES, CITY_BLOCKS} from './plan.js';

// Soft colours, so a whole picture of houses stays easy on the eyes.
const WALLS = ['#fbf1dc', '#f8dfc6', '#e3ecdf', '#c8523f', '#dfe8f2', '#f6dde0', '#ece3f3', '#fbefc4'];   // cream, peach, mint, barn red, pale blue, pink, lilac, butter
const ROOFS = ['#ecc93e', '#5fa8a0', '#c8523f', '#e8913f', '#e58aa3', '#efe7d6', '#7f97c6', '#a985b8'];   // yellow, teal, red, orange, pink, pale, slate blue, plum
const AWNINGS = ['#e4572e', '#5fa8a0', '#e58aa3', '#ecc93e'];
export const PALETTES = {
  isle: {
    // Chris, 2026-10-06: "blue. Very blue." The sky is that blue at the top
    // and paler where it meets the sea.
    sky: '#1479f2', skyLow: '#8ccafc', cloud: '#ffffff', cloudShade: '#a6d0fc',
    sea: ['#9aeae0', '#2f9fea', '#1674e4', '#0b4fb8'], foam: '#ffffff',   // at the shore, further out, far out, far from the camera
    ground: '#93cd72', ground2: '#84c365', grass1: '#b4e596', grass3: '#6fa852', bank: '#76b65b', sand: '#f6e3b6', wet: '#e7d09d', earth: '#c98f60', earth1: '#ba8257', earth2: '#ad7a52', earth3: '#a27049', rock: '#b9a892', rock2: '#a08f7c',
    quay: '#d9d2c2', quay2: '#bdb5a4', play: '#efdcae', bed: '#b98a5e', bed2: '#a67a50', crops: ['#ecc93e', '#6db57a', '#f08a3c'],
    // The grass of each step of the high ground: a little other green each time, paler at the top.
    tiers: {M1: ['#8fca6e', 0.55], M2: ['#82bd74', 0.9], M3: ['#a9c99a', 1], P1: ['#9bd27a', 0.6], P2: ['#a6d884', 0.9], L1: ['#a9c79a', 0.9]},
    shadow: '#3d6658', street: '#f1dfb6', kerb: '#d9bf8e', court: '#e6dfd0', path: '#e6d3a2', wood: '#b98656', wood2: '#a9774d',
    walls: WALLS, roofs: ROOFS, awnings: AWNINGS, door: '#8f5f40', dark: '#4d3b33', trim: '#fffaf0', pane: '#cfe3ea', glass: '#f6dc7c',
    stone: '#ece0c0', leaf: ['#4f9a62', '#6db57a'], palm: '#58a85e', trunk: '#9a6a48', water: '#8fd8ec', water2: '#c4eff7', fall: '#e4f8fc', post: '#3d4a44', bollard: '#a99b86', lamp: ['#86a892', '#fff4d6'],   // a street lamp's post and its globe
  },
};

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
function solid(geo, material, x = 0, y = 0, z = 0) {
  const m = new THREE.Mesh(geo, material);
  m.position.set(x, y, z);
  return m;
}
const TAU = Math.PI * 2, DEG = Math.PI / 180;
// How far a house in the way of the close camera fades: a ghost stays, so the
// lane still reads as a lane (F015b).
export const GONE = 0.85;
// The picture of the ground shows the island from MAP.x0 to MAP.x1 on x, and
// from MAP.z0 to MAP.z1 on z.
const MAP = {x0: -31.5, x1: 35, z0: -21.5, z1: 22};
const mapAt = (x, z) => [(x - MAP.x0) / (MAP.x1 - MAP.x0), 1 - (z - MAP.z0) / (MAP.z1 - MAP.z0)];
const rgba = (hex, a) => `rgba(${parseInt(hex.slice(1, 3), 16)},${parseInt(hex.slice(3, 5), 16)},${parseInt(hex.slice(5, 7), 16)},${a})`;
// The cliff from the top down, as [how far down, colour]: 0 is the edge of
// the grass and 1 the water. A lip of grass, then three bands of earth, each a
// third of the cliff's height (the cliff falls in a curve, so a third of the
// height is not a third of the way out), with a soft step between two.
const CLIFF = [[0, 'bank'], [0.14, 'bank'], [0.2, 'earth'], [0.33, 'earth'], [0.4, 'earth1'], [0.6, 'earth1'], [0.67, 'earth3'], [1, 'earth3']];
const byHeight = [...TIERS].sort((a, b) => a.y - b.y);   // the steps of the high ground, lowest first

// ---- the colours of the ground: one picture, seen from above ----
// Sand everywhere, earth where the island ends in a cliff, stone on the quay,
// grass on top (another green on each step of the high ground), and on the
// grass the water, the worn paths, the streets, the square and the court.
// Last, the soft shadow under each thing that stands
// (`patches`: [x, z, wide, deep]). `wide` is how many dots wide the picture is.
// `trees` ([x, z, size]) get darker grass round them. The picture keeps the
// trees and its own box, so grass_check.mjs can find them.
function groundMap(pal, patches, wide, trees = []) {
  const c = document.createElement('canvas'), mw = MAP.x1 - MAP.x0, md = MAP.z1 - MAP.z0;
  c.width = wide; c.height = Math.round(wide * md / mw);
  c.trees = trees; c.box = MAP;
  const g = c.getContext('2d'), rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(3);
  g.setTransform(c.width / mw, 0, 0, c.height / md, -MAP.x0 * c.width / mw, -MAP.z0 * c.height / md);   // from here a point is [x, z] in the town's own units
  g.lineCap = g.lineJoin = 'round';
  const N = 420;
  const ring = k => {
    g.beginPath();
    for (let i = 0; i < N; i++) g.lineTo(...shore(i / N * TAU - Math.PI, k(coast(i / N * TAU - Math.PI))));
    g.closePath();
  };
  const outline = pts => { g.beginPath(); for (const p of pts) g.lineTo(p[0], p[1]); g.closePath(); };
  // A soft round patch: full in its middle, gone at its edge.
  // `stops` says how it fades: [how far out, how strong].
  const SOFT = [[0, 1], [0.2, 1], [0.4, 0.71], [0.6, 0.25], [0.8, 0.03], [1, 0]];
  const spot = (x, z, w, d, colour, alpha, stops = SOFT) => {
    g.save(); g.translate(x, z); g.scale(w / 2, d / 2);
    const fade = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (const [r, a] of stops) fade.addColorStop(r, rgba(colour, alpha * a));
    g.fillStyle = fade; g.beginPath(); g.arc(0, 0, 1, 0, TAU); g.fill();
    g.restore();
  };
  const line = (pts, width, colour, alpha = 1) => {
    g.globalAlpha = alpha; g.lineWidth = width; g.strokeStyle = colour;
    g.beginPath(); for (const p of pts) g.lineTo(p[0], p[1]); g.stroke();
    g.globalAlpha = 1;
  };
  const rrect = (x0, z0, x1, z1, r) => {
    g.beginPath(); g.moveTo(x0 + r, z0);
    g.arcTo(x1, z0, x1, z1, r); g.arcTo(x1, z1, x0, z1, r); g.arcTo(x0, z1, x0, z0, r); g.arcTo(x0, z0, x1, z0, r);
    g.closePath();
  };
  // A stretch of the shore, from `from` to `to` (how far out), in one colour,
  // as strong at each angle as `much` says.
  const band = (from, to, colour, much) => {
    g.fillStyle = colour;
    for (let i = 0; i < N; i++) {
      const strong = much(coast((i + 0.5) / N * TAU - Math.PI)), a0 = (i - 0.2) / N * TAU - Math.PI, a1 = (i + 1.2) / N * TAU - Math.PI;
      if (strong <= 0) continue;
      g.globalAlpha = Math.min(1, strong);
      g.beginPath(); g.lineTo(...shore(a0, from)); g.lineTo(...shore(a1, from)); g.lineTo(...shore(a1, to)); g.lineTo(...shore(a0, to)); g.fill();
    }
    g.globalAlpha = 1;
  };

  // Sand, darker where the sea wets it.
  g.fillStyle = pal.sand; g.fillRect(MAP.x0, MAP.z0, mw, md);
  ring(c => c.water - 0.03); g.lineWidth = 1.6; g.strokeStyle = pal.wet; g.stroke();
  // The quay ends in a clean edge: where the shore is more quay than cliff it
  // is all stone, and the rest is all earth. A mix of the two would show the
  // earth through the stone, and sand between the grass and the cliff.
  const stone = c => c.quay >= 0.5 ? 1 : 0, cliff = c => c.quay > 0 ? 1 - stone(c) : 1 - c.beach;
  // The cliffs, from the edge of the grass down into the water: a lip of
  // grass, then three soft bands of earth, darker towards the sea. Each slice
  // is one solid shape with its bands in it, already mixed with the sand where
  // a beach starts. Slices overlap a little so no seam shows, and a solid
  // slice over its neighbour changes nothing; a see-through one would be
  // darker there, which drew a thin stripe at every slice.
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const tone = (h, s) => `rgb(${hex(h).map((v, i) => Math.round(hex(pal.sand)[i] + (v - hex(pal.sand)[i]) * s))})`;
  for (let i = 0; i < N; i++) {
    const mid = (i + 0.5) / N * TAU - Math.PI, c = coast(mid), s = Math.min(1, cliff(c));
    if (s <= 0) continue;
    const a0 = (i - 0.2) / N * TAU - Math.PI, a1 = (i + 1.2) / N * TAU - Math.PI;
    // Each strip follows the shore, so a colour is drawn as strips, not as a
    // gradient across the slice (that cuts across the shore's curve, in teeth).
    // A soft step between two colours is four strips of the mix.
    // `out`: how far down the cliff (0 at the grass, 1 at the water) to how far out.
    // Each side of the slice takes the grass and the water of its own angle,
    // so where the grass edge moves (at the ends of the quay) the slices join
    // in one slope, not in steps.
    const c0 = coast(a0), c1 = coast(a1);
    const out = (t, c) => t <= 0 ? c.grass - 0.03 : t >= 1 ? 1.3 : c.grass + (c.water - c.grass) * t;
    const strip = (t0, t1, colour) => {
      g.fillStyle = colour;
      g.beginPath(); g.lineTo(...shore(a0, out(t0, c0))); g.lineTo(...shore(a1, out(t0, c1))); g.lineTo(...shore(a1, out(t1, c1))); g.lineTo(...shore(a0, out(t1, c0))); g.fill();
    };
    for (let j = 0; j < CLIFF.length - 1; j++) {
      const [t0, c0] = CLIFF[j], [t1, c1] = CLIFF[j + 1], k = c0 === c1 ? 1 : 4;
      for (let m = 0; m < k; m++) {
        const mixed = hex(pal[c0]).map((v, n) => v + (hex(pal[c1])[n] - v) * (m + 0.5) / k);
        strip(t0 + (t1 - t0) * m / k, t0 + (t1 - t0) * (m + 1) / k, tone('#' + mixed.map(v => Math.round(v).toString(16).padStart(2, '0')).join(''), s));
      }
    }
  }
  // The quay: pale stone, with the joints between its blocks, and a darker wall.
  band(0.82, 1.01, pal.quay, stone);
  band(1.0, 1.1, pal.quay2, stone);
  for (let i = 0; i < N; i++) {
    const a = i / N * TAU - Math.PI, much = coast(a).quay;
    if (much > 0.5 && i % 3 === 0) line([shore(a, 0.885), shore(a, 0.995)], 0.035, pal.quay2, 0.55);
  }
  for (const k of [0.925, 0.96, 0.995]) { g.globalAlpha = 0.55; g.lineWidth = 0.035; g.strokeStyle = pal.quay2; g.beginPath(); for (let i = 0; i < N; i++) { const a = i / N * TAU - Math.PI; if (coast(a).quay > 0.5) g.lineTo(...shore(a, k)); } g.stroke(); g.globalAlpha = 1; }
  // The grass, with a soft edge, and lighter and darker places on it.
  const lawn = c => c.grass;
  // No soft edge on the stone: there it would be a green film over the quay.
  g.lineWidth = 0.5; g.strokeStyle = pal.ground; g.globalAlpha = 0.5; g.beginPath();
  for (let i = 0; i <= N; i++) { const a = i / N * TAU - Math.PI, c = coast(a); if (stone(c)) g.moveTo(...shore(a, c.grass)); else g.lineTo(...shore(a, c.grass)); }
  g.stroke();
  ring(lawn); g.globalAlpha = 1; g.fillStyle = pal.ground; g.fill();
  g.save(); ring(lawn); g.clip();
  for (let i = 0; i < 340; i++) {
    const [x, z] = shore(rnd() * TAU, Math.sqrt(rnd())), r = 1.4 + rnd() * 3.4;
    spot(x, z, r, r * (0.6 + rnd() * 0.4), i % 3 ? pal.ground2 : '#a3d982', 0.5);
  }
  // Large faint patches of a lighter and a darker green, so a lawn is not one flat sheet from the couch.
  for (let i = 0; i < 60; i++) {
    const [x, z] = shore(rnd() * TAU, Math.sqrt(rnd()) * 0.9), r = 7 + rnd() * 9;
    spot(x, z, r, r * (0.55 + rnd() * 0.35), i % 2 ? pal.grass1 : pal.grass3, 0.8);
  }
  // The soft hills: lighter on top.
  for (const [x, z, r] of KNOLLS) spot(x - r * 0.08, z - r * 0.08, r * 1.5, r * 1.5, '#a9dd8b', 0.6);
  // Each step of the high ground, lowest first: a soft shadow at its foot,
  // its own green on top, lighter and darker places, and a pale line along its edge.
  for (const t of byHeight) {
    const pts = rim(t, 360), [colour, much] = pal.tiers[t.name];
    outline(pts); g.lineWidth = 1.5; g.strokeStyle = rgba(pal.shadow, 0.16); g.stroke();
    outline(pts); g.lineWidth = 0.7; g.strokeStyle = rgba(pal.shadow, 0.16); g.stroke();
    g.save(); outline(pts); g.clip();
    g.globalAlpha = much; g.fillStyle = colour; g.fill(); g.globalAlpha = 1;
    for (let i = 0; i < 26; i++) {
      const a = rnd() * TAU, k = Math.sqrt(rnd()), r = 1.2 + rnd() * 2.6;
      spot(t.x + Math.cos(a) * t.rx * k, t.z + Math.sin(a) * t.rz * k, r, r * 0.8, i % 3 ? pal.ground2 : '#b4e296', 0.35);
    }
    outline(pts); g.lineWidth = 0.5; g.strokeStyle = rgba('#c2eba4', 0.75); g.stroke();
    g.restore();
  }
  // Soft worn places, so the ground is not one flat sheet.
  for (const [x, z, w, d] of [[-6.4, 4.8, 8, 5], [7.4, 5.2, 8, 5], [0, 7.6, 6, 7], [-18, 1.2, 9, 3], [15, 1.4, 12, 3], [0, -9.6, 7, 7], [9.5, -8.4, 9, 4], [-17.5, -4.6, 11, 2.4], [2, 13.6, 16, 3]])
    spot(x, z, w, d, pal.shadow, 0.1);
  // Darker grass under and round each tree, wider than its shadow. In the
  // forest the spots meet, so the floor there is the dark green itself.
  const UNDER = [[0, 1], [0.5, 1], [0.75, 0.5], [1, 0]];
  for (const [x, z, s] of trees) spot(x, z, 5.6 * s, 4.8 * s, pal.grass3, 0.6, UNDER);
  // The playground stands on a bed of pale sand.
  const [bx0, bz0, bx1, bz1] = PLAY.bed;
  rrect(bx0, bz0, bx1, bz1, 0.7); g.fillStyle = pal.kerb; g.fill();
  rrect(bx0 + 0.1, bz0 + 0.1, bx1 - 0.1, bz1 - 0.1, 0.6); g.fillStyle = pal.play; g.fill();
  // The fields: dug earth, in rows.
  for (const [x0, z0, x1, z1] of FIELDS) {
    rrect(x0 - 0.12, z0 - 0.12, x1 + 0.12, z1 + 0.12, 0.3); g.fillStyle = pal.bed2; g.fill();
    rrect(x0, z0, x1, z1, 0.22); g.fillStyle = pal.bed; g.fill();
    for (let x = x0 + 0.3; x < x1 - 0.1; x += 0.44) line([[x, z0 + 0.22], [x, z1 - 0.22]], 0.12, pal.bed2, 0.8);
  }
  g.restore();

  // The worn paths: every way a Smiski walks that is not a street, on the grass.
  const off = n => /^(s[lr]\d|j\d|y\d|bb[12])/.test(n);   // on the sand, the quay or the pier
  const paths = EDGES.filter(([a, b]) => !STREETS.test(a + ' ' + b) && !off(a) && !off(b)).map(([a, b]) => [NODES[a], NODES[b]]);
  for (const p of paths) line(p, 0.78, pal.kerb, 0.6);
  for (const p of paths) line(p, 0.56, pal.path, 1);
  // The water: the stream from the mountain to the sea, its two pools and the pond.
  const wet = (grow, colour, alpha) => {
    for (let i = 0; i < RIVER.length - 1; i++) line([RIVER[i], RIVER[i + 1]], (RIVER[i][2] + RIVER[i + 1][2]) / 2 * grow[0] + grow[1], colour, alpha);
    g.fillStyle = colour; g.globalAlpha = alpha;
    for (const [x, z, r] of POOLS) { g.beginPath(); g.arc(x, z, r * grow[0] + grow[1] / 2, 0, TAU); g.fill(); }
    g.beginPath(); g.ellipse(POND.x, POND.z, POND.r * grow[0] + grow[1] / 2, POND.r * POND.squash * grow[0] + grow[1] / 2, 0, 0, TAU); g.fill();
    g.globalAlpha = 1;
  };
  wet([1, 0.34], pal.bank, 0.75);   // its darker banks
  wet([1, 0], pal.water, 1);
  wet([0.42, 0], pal.water2, 0.7);  // lighter in its middle
  // The streets, the harbour walk, the square and the skate court. Each has a
  // darker edge that is a little bigger: its kerb. All the kerbs come first,
  // so no kerb crosses a street.
  const paved = [
    [MAIN.from, MAIN.z - MAIN.wide / 2, MAIN.to, MAIN.z + MAIN.wide / 2, MAIN.wide / 2, pal.street],
    [CROSS.x - CROSS.wide / 2, CROSS.back, CROSS.x + CROSS.wide / 2, CROSS.front, 0.3, pal.street],
    [UPPER.from, UPPER.z - UPPER.wide / 2, UPPER.to, UPPER.z + UPPER.wide / 2, UPPER.wide / 2, pal.street],
    [PROM.from, PROM.z - PROM.wide / 2, PROM.to, PROM.z + PROM.wide / 2, PROM.wide / 2, pal.street],
    [SKATE.x - SKATE.w / 2, SKATE.z - SKATE.d / 2, SKATE.x + SKATE.w / 2, SKATE.z + SKATE.d / 2, 0.6, pal.court],
  ];
  for (const [x0, z0, x1, z1, r] of paved) { rrect(x0 - 0.09, z0 - 0.09, x1 + 0.09, z1 + 0.09, r + 0.09); g.fillStyle = pal.kerb; g.fill(); }
  g.beginPath(); g.arc(SQUARE.x, SQUARE.z, SQUARE.r + 0.09, 0, TAU); g.fill();
  for (const [x0, z0, x1, z1, r, colour] of paved) { rrect(x0, z0, x1, z1, r); g.fillStyle = colour; g.fill(); }
  g.beginPath(); g.arc(SQUARE.x, SQUARE.z, SQUARE.r, 0, TAU); g.fillStyle = pal.street; g.fill();
  // A ring of darker stones round the fountain.
  g.beginPath(); g.arc(SQUARE.x, SQUARE.z, 1.75, 0, TAU); g.lineWidth = 0.1; g.strokeStyle = pal.kerb; g.globalAlpha = 0.7; g.stroke(); g.globalAlpha = 1;
  // The stream shows again under the bridge of the main street.
  line([[RIVER[13][0], BRIDGE.z - BRIDGE.wide / 2 - 0.1], [RIVER[13][0], BRIDGE.z + BRIDGE.wide / 2 + 0.1]], RIVER[13][2], pal.water, 1);
  // The stone steps from the cross street down to the quay.
  g.fillStyle = pal.quay; g.fillRect(STEPS.x - STEPS.wide / 2, STEPS.z0 - 0.1, STEPS.wide, STEPS.z1 - STEPS.z0 + 0.3);
  for (let z = STEPS.z0 + 0.1; z < STEPS.z1; z += 0.27) line([[STEPS.x - STEPS.wide / 2 + 0.06, z], [STEPS.x + STEPS.wide / 2 - 0.06, z]], 0.07, pal.quay2, 0.9);

  // The soft shadow under each thing that stands: a dark spot right at its
  // foot, and a wider one that falls away from the sun (FALL in ink.js).
  // A shadow keeps its strength further out than a patch of colour does,
  // so that it shows past the edge of the thing that casts it.
  const CAST = [[0, 1], [0.5, 1], [0.7, 0.75], [0.85, 0.35], [1, 0]];
  for (const [x, z, w, d] of patches) {
    spot(x, z, w * 0.85, d * 0.85, pal.shadow, 0.36, CAST);
    spot(x + FALL[0] * w * 0.2, z + FALL[1] * d * 0.2, w * 1.15, d * 1.05, pal.shadow, 0.4, CAST);
  }
  const map = new THREE.CanvasTexture(c);
  map.anisotropy = 8;   // the ground is seen from the side, so it needs this to stay sharp
  return map;
}

// The box the picture of one more island shows (plan.js ISLES).
const isleBox = t => ({x0: t.x - t.rx * 1.42, x1: t.x + t.rx * 1.42, z0: t.z - t.rz * 1.42, z1: t.z + t.rz * 1.42});
// The colours of the ground of one more island, as groundMap: sand all
// round, grass on top (dry and golden on Palm Key, as in Chris's picture),
// the worn paths, the far village's lane, and the soft shadows.
function isleMap(pal, t, patches, wide, trees = []) {
  const c = document.createElement('canvas'), box = isleBox(t), mw = box.x1 - box.x0, md = box.z1 - box.z0;
  c.width = wide; c.height = Math.round(wide * md / mw);
  const g = c.getContext('2d'), rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(t.name.length * 7 + 2);
  g.setTransform(c.width / mw, 0, 0, c.height / md, -box.x0 * c.width / mw, -box.z0 * c.height / md);
  g.lineCap = g.lineJoin = 'round';
  const N = 260, ring = k => { g.beginPath(); for (let i = 0; i < N; i++) g.lineTo(...isleShore(t, i / N * TAU, k)); g.closePath(); };
  const SOFT = [[0, 1], [0.2, 1], [0.4, 0.71], [0.6, 0.25], [0.8, 0.03], [1, 0]];
  const spot = (x, z, w, d, colour, alpha, stops = SOFT) => {
    g.save(); g.translate(x, z); g.scale(w / 2, d / 2);
    const fade = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (const [r, a] of stops) fade.addColorStop(r, rgba(colour, alpha * a));
    g.fillStyle = fade; g.beginPath(); g.arc(0, 0, 1, 0, TAU); g.fill();
    g.restore();
  };
  const line = (pts, width, colour, alpha = 1) => {
    g.globalAlpha = alpha; g.lineWidth = width; g.strokeStyle = colour;
    g.beginPath(); for (const p of pts) g.lineTo(p[0], p[1]); g.stroke();
    g.globalAlpha = 1;
  };
  const dry = t.name === 'key';
  const G = dry ? {ground: '#d9d08c', light: '#e8e0a2', dark: '#c2bd76', green: '#aacb78', path: '#eee2b6', kerb: '#cdbb86'}
    : {ground: pal.ground, light: '#a3d982', dark: pal.ground2, green: pal.grass1, path: pal.path, kerb: pal.kerb};
  // Sand, darker where the sea wets it.
  g.fillStyle = pal.sand; g.fillRect(box.x0, box.z0, mw, md);
  ring(ISLE_WATER - 0.025); g.lineWidth = 1.4; g.strokeStyle = pal.wet; g.stroke();
  if (t.urban) {
    // The city's ground (plan.js CITY): a green edge, then paving with faint
    // joints, the walk by the sea in boards, the park, the plaza, the
    // streets with their kerbs, lines and crossings, the stadium's track and
    // pitch, and the harbour's yard.
    const rr = (x0, z0, x1, z1, r) => {
      g.beginPath(); g.moveTo(x0 + r, z0);
      g.arcTo(x1, z0, x1, z1, r); g.arcTo(x1, z1, x0, z1, r); g.arcTo(x0, z1, x0, z0, r); g.arcTo(x0, z0, x1, z0, r);
      g.closePath();
    };
    const rect = ([x0, z0, x1, z1], r, colour) => { const [a, b] = cityAt(x0, z0), [c, d] = cityAt(x1, z1); rr(a, b, c, d, r); g.fillStyle = colour; g.fill(); };
    const PAVE = '#ddd8ce', KERB = '#c3bcae', ROAD = '#868b93';
    ring(t.grass); g.fillStyle = pal.ground; g.fill();
    ring(0.84); g.fillStyle = PAVE; g.fill();
    rect([-26.2, -3.2, -15.5, 3.4], 1.2, PAVE); rect([-1.8, -16.9, 1.8, -10], 0.4, PAVE);   // the landing from the bridge, and the way to the station
    g.save(); ring(0.84); g.clip();
    g.globalAlpha = 0.35; g.strokeStyle = '#c9c2b5'; g.lineWidth = 0.025; g.beginPath();
    for (let x = Math.floor(box.x0); x < box.x1; x += 1.1) { g.moveTo(x, box.z0); g.lineTo(x, box.z1); }
    for (let z = Math.floor(box.z0); z < box.z1; z += 1.1) { g.moveTo(box.x0, z); g.lineTo(box.x1, z); }
    g.stroke(); g.globalAlpha = 1;
    // The walk by the sea, in boards.
    const [pz, px0, px1] = CITY.prom;
    rect([px0 - 0.5, pz - 1.05, px1 + 0.5, pz + 1.05], 0.3, '#c9a77a');
    rect([px0 - 0.4, pz - 0.95, px1 + 0.4, pz + 0.95], 0.25, '#ddbf92');
    for (let x = px0 - 0.3; x < px1 + 0.3; x += 0.32) line([cityAt(x, pz - 0.92), cityAt(x, pz + 0.92)], 0.025, '#c4a47a', 0.8);
    // The park: grass, darker in places, its path, and three beds of flowers.
    rect(CITY.park, 0.6, pal.ground);
    for (let i = 0; i < 14; i++) {
      const [x, z] = cityAt(CITY.park[0] + 0.5 + rnd() * 5.2, CITY.park[1] + 0.5 + rnd() * 4.2), r = 0.8 + rnd() * 1.4;
      spot(x, z, r, r * 0.8, i % 2 ? pal.ground2 : '#a3d982', 0.5);
    }
    for (const [x, z, s] of trees) if (isleOut(t, x, z) < 1) spot(x, z, 4.4 * s, 3.8 * s, pal.grass3, 0.5, [[0, 1], [0.5, 1], [0.75, 0.5], [1, 0]]);
    line([NODES.c21, NODES.ck0, NODES.c32], 0.66, pal.kerb, 0.6);
    line([NODES.c21, NODES.ck0, NODES.c32], 0.5, pal.path, 1);
    for (const [lx, lz, c] of [[2.4, 4.6, '#ff8fb3'], [5.6, 2.2, '#ffd15c'], [4.6, 5.6, '#b79cf2']]) {
      const [x, z] = cityAt(lx, lz);
      g.save(); g.translate(x, z); g.scale(0.62, 0.4); g.beginPath(); g.arc(0, 0, 1, 0, TAU); g.fillStyle = '#a77a52'; g.fill(); g.restore();
      spot(x, z, 1.1, 0.7, c, 0.95);
    }
    // The plaza: pale stone, two rings round the tower.
    rect(CITY.plaza, 0.4, '#efe6d3');
    { const [x, z] = cityAt(...CITY.tower); for (const r of [1.8, 2.5]) { g.beginPath(); g.arc(x, z, r, 0, TAU); g.lineWidth = 0.08; g.strokeStyle = '#dccdb0'; g.stroke(); } }
    // The streets: all the kerbs first, then the roads, then the white lines.
    const W2 = CITY.street / 2, A2 = CITY.avenue / 2, [Z0, , Z2] = CITY.along, roads = [];
    for (const x of CITY.across) roads.push([x - W2, Z0 - W2, x + W2, pz - 1.0]);
    roads.push([-W2, -10.9, W2, Z0]);                                                 // up to the station's square
    for (const z of [Z0, Z2]) roads.push([CITY.across[0] - W2, z - W2, CITY.across[3] + W2, z + W2]);
    roads.push([-24.4, -A2, 9.9, A2]);                                                // the avenue, from the bridge to the stadium's gate
    for (const r of roads) rect([r[0] - 0.12, r[1] - 0.12, r[2] + 0.12, r[3] + 0.12], 0.2, KERB);
    for (const r of roads) rect(r, 0.12, ROAD);
    for (let x = -23.5; x < 9; x += 1.2) line([cityAt(x, 0), cityAt(x + 0.6, 0)], 0.07, '#ffffff', 0.85);
    // A zebra crossing on each side of every corner, where a street goes on.
    const goesOn = (X, Z, way, s) => way === 'x' ? (Z === 0 || (s < 0 ? X > CITY.across[0] : X < CITY.across[3])) : (s > 0 || Z > Z0 || X === 0);
    for (const X of CITY.across) for (const Z of CITY.along) {
      const half = Z === 0 ? A2 : W2;
      for (const s of [-1, 1]) {
        if (goesOn(X, Z, 'x', s)) for (let k = 0; k < 5; k++) { const zz = Z - half + 0.2 + k * (2 * half - 0.4) / 4; line([cityAt(X + s * (W2 + 0.25), zz), cityAt(X + s * (W2 + 0.85), zz)], 0.16, '#ffffff', 0.9); }
        if (goesOn(X, Z, 'z', s)) for (let k = 0; k < 4; k++) { const xx = X - W2 + 0.2 + k * (2 * W2 - 0.4) / 3; line([cityAt(xx, Z + s * (half + 0.25)), cityAt(xx, Z + s * (half + 0.85))], 0.16, '#ffffff', 0.9); }
      }
    }
    // The stadium: a red track round a green pitch, in two greens, with white lines.
    {
      const [sx, sz, srx, srz] = CITY.stadium, [cx, cz] = cityAt(sx, sz);
      g.beginPath(); g.ellipse(cx, cz, srx * 0.69, srz * 0.69, 0, 0, TAU); g.fillStyle = '#c96f4a'; g.fill();
      rr(cx - 3.0, cz - 1.95, cx + 3.0, cz + 1.95, 0.2); g.fillStyle = '#62b85a'; g.fill();
      for (let i = 0; i < 6; i += 2) { g.fillStyle = '#70c566'; g.fillRect(cx - 3.0 + i, cz - 1.95, 1, 3.9); }
      g.strokeStyle = '#ffffff'; g.lineWidth = 0.06; g.globalAlpha = 0.95;
      g.strokeRect(cx - 2.85, cz - 1.8, 5.7, 3.6);
      g.beginPath(); g.moveTo(cx, cz - 1.8); g.lineTo(cx, cz + 1.8); g.stroke();
      g.beginPath(); g.arc(cx, cz, 0.55, 0, TAU); g.stroke();
      for (const s of [-1, 1]) g.strokeRect(s < 0 ? cx - 2.85 : cx + 2.85 - 0.9, cz - 0.9, 0.9, 1.8);
      g.globalAlpha = 1;
    }
    // The harbour's yard: darker concrete, yellow lines.
    rect(CITY.yard, 0.2, '#c2bdb2');
    for (let x = CITY.yard[0] + 0.4; x < CITY.yard[2]; x += 2.5) line([cityAt(x, CITY.yard[1] + 0.2), cityAt(x, CITY.yard[3] - 0.2)], 0.06, '#ecc93e', 0.9);
    g.restore();
  } else {
  // The grass, with a soft edge, and lighter and darker places on it.
  ring(t.grass); g.lineWidth = 0.5; g.strokeStyle = G.ground; g.globalAlpha = 0.5; g.stroke(); g.globalAlpha = 1; g.fillStyle = G.ground; g.fill();
  g.save(); ring(t.grass + 0.012); g.clip();
  for (let i = 0; i < 110; i++) {
    const [x, z] = isleShore(t, rnd() * TAU, Math.sqrt(rnd()) * t.grass), r = 1.4 + rnd() * 3.2;
    spot(x, z, r, r * (0.6 + rnd() * 0.4), i % 3 ? G.dark : G.light, 0.5);
  }
  for (let i = 0; i < 16; i++) {
    const [x, z] = isleShore(t, rnd() * TAU, Math.sqrt(rnd()) * t.grass * 0.9), r = 5 + rnd() * 6;
    spot(x, z, r, r * (0.55 + rnd() * 0.35), i % 2 ? G.green : G.dark, dry ? 0.45 : 0.7);
  }
  // Each hill is lighter on top.
  for (const [hx, hz, reach] of t.hills) spot(hx - reach * 0.06, hz - reach * 0.06, reach * 1.3, reach * 1.3, G.light, 0.6);
  // Darker grass under each tree.
  const UNDER = [[0, 1], [0.5, 1], [0.75, 0.5], [1, 0]];
  for (const [x, z, s] of trees) if (isleOut(t, x, z) < 1) spot(x, z, 5.6 * s, 4.8 * s, dry ? G.dark : pal.grass3, 0.6, UNDER);
  // The worn paths: every way on this island's grass. A way to the beach
  // ends where the grass does. The far village's lane is a street.
  const on = n => isleOut(t, ...NODES[n]) < ISLE_WATER;
  const ways = EDGES.filter(([a, b]) => on(a) && on(b)), lane = ([a, b]) => /^fv[2-5]$/.test(a) && /^fv[2-5]$/.test(b);
  const paths = ways.filter(e => !lane(e)).map(([a, b]) => [NODES[a], NODES[b]]), street = ways.filter(lane).map(([a, b]) => [NODES[a], NODES[b]]);
  for (const p of paths) line(p, 0.78, G.kerb, 0.6);
  for (const p of paths) line(p, 0.56, G.path, 1);
  for (const p of street) line(p, 1.68, pal.kerb, 1);
  for (const p of street) line(p, 1.5, pal.street, 1);
  g.restore();
  }
  // The soft shadow under each thing that stands, as on the town's island.
  const CAST = [[0, 1], [0.5, 1], [0.7, 0.75], [0.85, 0.35], [1, 0]];
  for (const [x, z, w, d] of patches) {
    if (x < box.x0 - 3 || x > box.x1 + 3 || z < box.z0 - 3 || z > box.z1 + 3) continue;
    spot(x, z, w * 0.85, d * 0.85, pal.shadow, 0.36, CAST);
    spot(x + FALL[0] * w * 0.2, z + FALL[1] * d * 0.2, w * 1.15, d * 1.05, pal.shadow, 0.4, CAST);
  }
  const map = new THREE.CanvasTexture(c);
  map.anisotropy = 8;
  return map;
}

// ---- the sea ----
// One flat sheet. Its colour comes from how far a point is from the shore:
// white foam at the shore that comes and goes, pale water over the shallows,
// blue further out, and deeper blue far from the camera. Small light crests
// drift on it, and on the side of the sun (ink.js) a few of them glint. It
// ends in a clean line at the sky, where `haze` puts the far edge. The shader
// works out the shore the same way plan.js does, from the same numbers.
function makeSea(pal) {
  const f = v => v.toFixed(5), wave = LAND.waves.map(([n, c, p]) => ` + ${f(c)} * sin(${n.toFixed(1)} * a + ${f(p)})`).join('');
  const bump = LAND.bumps.map(([at, wide, by]) => ` + ${f(by)} * bump(a, ${f(at * DEG)}, ${f(wide * DEG)})`).join('');
  const on = ([a0, a1, b0, b1]) => `smoothstep(${f(a0)}, ${f(a1)}, deg) * (1.0 - smoothstep(${f(b0)}, ${f(b1)}, deg))`;
  const isles = ISLETS.map(([x, z, r]) => `d = min(d, length(vAt - vec2(${f(x)}, ${f(z)})) - ${f(r * 0.92)});`).join(' ');
  // The more islands (plan.js ISLES): each shore worked out as isleOut does.
  const more = ISLES.map(t => `{ vec2 o = vAt - vec2(${f(t.x)}, ${f(t.z)}), q2 = o / vec2(${f(t.rx)}, ${f(t.rz)}); float a2 = atan(q2.y, q2.x), k2 = length(q2) / (1.0${t.waves.map(([n, c, p]) => ` + ${f(c)} * sin(${n.toFixed(1)} * a2 + ${f(p)})`).join('')}); d = min(d, (k2 - ${f(ISLE_WATER)}) / max(k2, 0.001) * length(o)); }`).join(' ');
  const sea = new THREE.Mesh(new THREE.CircleGeometry(900, 72), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: {uTime: {value: 0}, uFade: {value: new THREE.Vector2(80, 90)}, uSun: {value: SUN},
      uNear: {value: new THREE.Color(pal.sea[0])}, uMid: {value: new THREE.Color(pal.sea[1])}, uFar: {value: new THREE.Color(pal.sea[2])}, uDeep: {value: new THREE.Color(pal.sea[3])}, uFoam: {value: new THREE.Color(pal.foam)}},
    vertexShader: `varying vec2 vAt; varying vec3 vTo; varying float vDeep;
      void main() { vec4 w = modelMatrix * vec4(position, 1.0); vAt = w.xz; vTo = w.xyz - cameraPosition; vec4 p = viewMatrix * w; vDeep = -p.z; gl_Position = projectionMatrix * p; }`,
    fragmentShader: `uniform float uTime; uniform vec2 uFade; uniform vec3 uSun, uNear, uMid, uFar, uDeep, uFoam;
      varying vec2 vAt; varying vec3 vTo; varying float vDeep;
      float bump(float a, float at, float wide) { float off = atan(sin(a - at), cos(a - at)) / wide; return exp(-off * off); }
      float hash(vec2 c) { return fract(sin(dot(c, vec2(127.1, 311.7))) * 43758.5453); }
      void main() {
        vec2 q = vAt / vec2(${f(LAND.w)}, ${f(LAND.d)});
        float a = atan(q.y, q.x), deg = degrees(a);
        float wob = 1.0${wave}${bump};
        float b = ${on(COAST.right)} + ${on(COAST.left)} + ${on(COAST.back)}, quay = ${on(COAST.quay)};
        float k = length(q) / wob, edge = ${f(WATER.cliff)} + ${f(WATER.beach - WATER.cliff)} * b + ${f(WATER.quay - WATER.cliff)} * quay;
        float d = (k - edge) / max(k, 0.001) * length(vAt);   // how far out from the shore
        ${isles}
        ${more}
        float edgeAt = 0.5 * (uFade.x + uFade.y), far = vDeep / edgeAt;   // where the sea meets the sky, and how far to it
        vec3 c = mix(uNear, uMid, smoothstep(0.0, 3.4 + 3.0 * b, d));
        c = mix(c, uFar, smoothstep(4.0, 16.0, d));
        c = mix(c, uDeep, smoothstep(0.5, 1.0, far) * smoothstep(3.0, 12.0, d));
        // Small light crests: thin lines across the view, broken into short
        // pieces that drift. They fade out far away, where they would shimmer.
        vec2 p = vAt;
        float line = sin(p.y * 1.7 + p.x * 0.35 + sin(p.x * 0.45 + uTime * 0.35) * 1.6 - uTime * 0.9);
        float cut = sin(p.x * 0.9 - p.y * 0.5 + uTime * 0.5) * sin(p.x * 0.31 + p.y * 0.23 - uTime * 0.2);
        float crest = smoothstep(0.84, 0.97, line) * smoothstep(0.2, 0.6, cut) * smoothstep(1.2, 3.0, d) * (1.0 - smoothstep(0.6, 0.85, far));
        // The sun: a soft sheen where the water would show it, and in the
        // sheen, small sparkles that come and go.
        vec3 r = reflect(normalize(vTo), vec3(0.0, 1.0, 0.0));
        float sheen = pow(max(dot(r, uSun), 0.0), 2.0) * smoothstep(2.0, 5.0, d);
        // Each small square of sea has one sparkle at its own place, on its
        // own clock, so they never stand in even rows.
        vec2 cell = floor(p / 0.8), inCell = p / 0.8 - cell;
        float h1 = hash(cell), h2 = hash(cell + 17.3), h3 = hash(cell + 41.9);
        float blink = 0.5 + 0.5 * sin(uTime * (1.2 + 1.6 * h3) + 6.283 * h1);
        // The glint path: on the near sea on the sun's side, the sparkles are
        // larger and lit longer, so a high sun still glints close to the couch.
        float path = smoothstep(-0.2, 0.05, dot(normalize(vTo.xz), normalize(uSun.xz))) * smoothstep(2.0, 4.0, d);
        float big = 1.0 + 0.5 * path;
        float spark = (1.0 - smoothstep(0.07 * big, 0.13 * big, length(inCell - 0.15 - 0.7 * vec2(h1, h2)))) * smoothstep(mix(0.55, 0.3, path), mix(0.95, 0.8, path), blink);
        spark *= max(smoothstep(0.15, 0.5, sheen), path) * (1.0 - smoothstep(0.6, 0.8, far));
        c += 0.07 * sheen;
        c = mix(c, uFoam, clamp(0.4 * crest + mix(0.85, 1.0, path) * spark, 0.0, mix(0.9, 1.0, path)));
        // Foam: a white edge at the shore, and a thin line that moves out and fades.
        float tide = 0.5 + 0.5 * sin(uTime * 0.7 + a * 5.0);
        float foam = 1.0 - smoothstep(0.1, 0.3 + 0.22 * tide, d);
        float out1 = fract(uTime * 0.085 + a * 0.32);
        foam = max(foam, (1.0 - smoothstep(0.0, 0.11, abs(d - 0.5 - out1 * 1.6))) * (1.0 - out1) * 0.75);
        c = mix(c, uFoam, clamp(foam, 0.0, 1.0));
        // A clean edge at the sky, one dot soft so it does not shimmer.
        float px = max(fwidth(vDeep), 0.0001);
        gl_FragColor = vec4(c, 1.0 - smoothstep(edgeAt - px, edgeAt + px, vDeep));
      }`,
  }));
  sea.rotation.x = -Math.PI / 2;
  sea.position.y = SEA;
  sea.layers.set(1);
  sea.renderOrder = -1;
  sea.frustumCulled = false;
  return sea;
}
// The sky: the whole picture, behind everything. Very blue at the top, paler
// down where the sea ends (`uRow`: 0 is the top of the picture, 1 the bottom).
function makeSky(pal) {
  const sky = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: {uTop: {value: new THREE.Color(pal.sky)}, uLow: {value: new THREE.Color(pal.skyLow)}, uRow: {value: 0.4}},
    vertexShader: 'varying float vUp; void main() { vUp = position.y * 0.5 + 0.5; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: `uniform vec3 uTop, uLow; uniform float uRow; varying float vUp;
      void main() { gl_FragColor = vec4(mix(uLow, uTop, smoothstep(1.0 - uRow - 0.05, 1.0 - uRow + 0.42, vUp)), 1.0); }`,
  }));
  sky.layers.set(1);
  sky.renderOrder = -10;
  sky.frustumCulled = false;
  return sky;
}

// `clouds: false` leaves the clouds out. `map` is how many dots wide the
// picture of the ground is.
export function buildTown(pal, {clouds = true, map = 3400} = {}) {
  const town = new THREE.Group(), moving = new THREE.Group(), M = paint;
  town.userData.moving = moving;
  town.userData.doors = [];
  const rnd = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(7);
  // A soft dark patch on the ground under a thing: painted into the picture
  // of the ground, at the end.
  const patches = [], patch = (x, z, w, d) => { patches.push([x, z, w, d]); };
  const trees = [];   // [x, z, size] of each tree, for the darker grass round it
  // Is this place on a street, in the water, under a house, on a way a
  // Smiski walks or in a place it stops, at a wall, or off the grass? `m` is
  // how far to stay clear. The small things that are spread over the ground
  // ask this first.
  const offWay = (x, z, [ax, az], [bx, bz]) => {
    const dx = bx - ax, dz = bz - az, t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz || 1)));
    return Math.hypot(x - ax - dx * t, z - az - dz * t);
  };
  const under = (b, x, z, m) => {
    const k = HOUSE * b.size, w = (b.kind === 'cap' ? 2.4 : b.w + 0.3) * k / 2, d = (b.kind === 'cap' ? 2.4 : b.d + 0.3) * k / 2;
    return Math.abs(x - b.x) < w + m && Math.abs(z - b.z) < d + m;
  };
  // On grass, with no wall and no steep slope within m: a soft hill is fine.
  const even = (x, z, m) => {
    const y = high(x, z), a = Math.atan2(z / LAND.d, x / LAND.w);
    return y > -0.01 && howFarOut(x, z) < coast(a).grass - 0.015
      && [[m, 0], [-m, 0], [0, m], [0, -m]].every(([dx, dz]) => Math.abs(high(x + dx, z + dz) - y) < 0.06 + 0.7 * m);
  };
  const SIGNS = [[1.35, 13.1, -0.2], [-2.6, 3.2, 0.5], [-10.9, 0.15, 0.3], [11.1, 0.15, -0.3], [20.2, 0.15, 0.2], [1.4, -5.6, 0.4]];
  const stands = [[...TOWER, 1.1], [...LIGHT, 1.1], [...PEAK, 2.2], [...MILL, 1.3], [PLAY.swing[0], PLAY.swing[1], 1.3], [PLAY.slide[0], PLAY.slide[1], 1.2], [PLAY.sand[0], PLAY.sand[1], 1.0],
    ...STALLS.map(([x, z]) => [x, z, 1.1]), ...LAMPS.map(([x, z]) => [x, z, 0.3]), ...BENCHES.map(([x, z]) => [x, z, 0.8]), ...SIGNS.map(([x, z]) => [x, z, 0.4])];
  const inBox = (x, z, [x0, z0, x1, z1], m) => x > x0 - m && x < x1 + m && z > z0 - m && z < z1 + m;
  const taken = (x, z, m = 0.4) =>
    (Math.abs(z - MAIN.z) < MAIN.wide / 2 + m && x > MAIN.from - m && x < MAIN.to + m)
    || (Math.abs(z - UPPER.z) < UPPER.wide / 2 + m && x > UPPER.from - m && x < UPPER.to + m)
    || (Math.abs(z - PROM.z) < PROM.wide / 2 + m && x > PROM.from - m && x < PROM.to + m)
    || (Math.abs(x - CROSS.x) < CROSS.wide / 2 + m && z > CROSS.back - m && z < CROSS.front + m)
    || Math.hypot(x - SQUARE.x, z - SQUARE.z) < SQUARE.r + m
    || (Math.abs(x - SKATE.x) < SKATE.w / 2 + m && Math.abs(z - SKATE.z) < SKATE.d / 2 + m)
    || inBox(x, z, PLAY.bed, m) || FIELDS.some(f => inBox(x, z, f, m + 0.2))
    || HOUSES.some(b => under(b, x, z, m))
    || stands.some(([sx, sz, r]) => Math.hypot(x - sx, z - sz) < r + m)
    || waterAt(x, z) < m + 0.25
    || !even(x, z, m)
    || STAIRS.some(s => offWay(x, z, s.a, s.b) < s.wide / 2 + 0.3 + m)
    || EDGES.some(([a, b]) => offWay(x, z, NODES[a], NODES[b]) < 0.45 + m)
    || PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < 0.6 + m || offWay(x, z, p.via || p.at, NODES[p.near]) < 0.4 + m || (p.via && offWay(x, z, p.via, p.at) < 0.4 + m))
    || STARTS.some(s => Math.hypot(x - s[0], z - s[1]) < 0.7 + m);

  // ---- houses ----
  // A house's door opens, and its windows light up while somebody is in.
  // Those two are moving parts: they go into `moving`, in the same place as
  // the house. The camera goes round the island, so a house has windows on
  // all four sides.
  const parts = [];   // each house's door and lit windows, which hide while it fades
  // `closed`: a house nobody lives in yet (plan.js FAR_HOUSES). Its door
  // stays shut and its windows dark, so all of it is still.
  function building(b, i, closed = false) {
    const {x, z, turn, kind, floors, w, d, size} = b;
    const g = new THREE.Group(), part = closed ? g : new THREE.Group(), k = HOUSE * size;
    const round = kind === 'cap', wallC = pal.walls[b.wall], roofC = pal.roofs[b.roof], wide = w / 1.7;
    const h = 1.25 + (floors - 1) * 1.05, fz = round ? 0.7 : d / 2, dx = round ? 0 : -0.3;
    g.add(round
      ? solid(new THREE.CylinderGeometry(0.66, 0.74, h, 36), M(wallC), 0, h / 2, 0)
      : solid(roundBox(w, h, d, 5, 0.16), M(wallC), 0, h / 2 - 0.02, 0));
    // The roof.
    if (kind === 'peak') {
      // Each of the four sides is flat.
      const sides = new THREE.ConeGeometry(1.36 * Math.max(wide, d / 1.5), 1.0, 4, 1).toNonIndexed();
      sides.computeVertexNormals();
      const r = solid(sides, M(roofC), 0, h + 0.46, 0);
      r.rotation.y = Math.PI / 4;
      g.add(r);
    } else if (kind === 'gable') {
      const s = new THREE.Shape(), half = 1.02 * wide;
      s.moveTo(-half, 0); s.lineTo(half, 0); s.lineTo(0, 0.86); s.closePath();
      g.add(solid(new THREE.ExtrudeGeometry(s, {depth: d + 0.2, bevelEnabled: true, bevelSize: 0.05, bevelThickness: 0.05, bevelSegments: 3}), M(roofC), 0, h - 0.04, -(d + 0.2) / 2));
      g.add(solid(roundBox(0.26, 0.6, 0.26, 2, 0.04), M(wallC), 0.5 * wide, h + 0.55, -0.2));   // the chimney
    } else if (kind === 'flat') {
      // A low rim round the roof, and on it a water tank and a few plants.
      g.add(solid(roundBox(w + 0.1, 0.16, d + 0.1, 2, 0.05), M(roofC), 0, h + 0.04, 0));
      const top = h + 0.12;
      g.add(solid(new THREE.CylinderGeometry(0.27, 0.27, 0.45, 20), M('#b98a5e'), 0.42, top + 0.42, -0.2));
      g.add(solid(new THREE.ConeGeometry(0.31, 0.2, 20), M(pal.roofs[2]), 0.42, top + 0.75, -0.2));
      for (const [lx, lz] of [[-0.16, -0.16], [0.16, -0.16], [-0.16, 0.16], [0.16, 0.16]]) g.add(solid(new THREE.CylinderGeometry(0.025, 0.025, 0.22, 6), M(pal.post), 0.42 + lx, top + 0.11, -0.2 + lz));
      for (const [px, pz, r] of [[-0.5, 0.3, 0.2], [-0.15, 0.36, 0.16], [-0.52, -0.25, 0.18]]) {
        g.add(solid(roundBox(0.34, 0.14, 0.24, 2, 0.04), M('#c99a6b'), px, top + 0.07, pz));
        g.add(solid(new THREE.IcosahedronGeometry(r, 2), M(pal.leaf[1]), px, top + 0.2, pz));
      }
    } else {
      const r = solid(new THREE.SphereGeometry(1.22, 40, 20, 0, TAU, 0, Math.PI / 2), M(roofC), 0, h - 0.12, 0);
      r.scale.y = 0.78;
      g.add(r, solid(new THREE.CylinderGeometry(1.22, 1.22, 0.06, 40), M('#f6ead8'), 0, h - 0.13, 0));
      for (const [a, c] of [[0.5, 0.5], [1.9, 0.75], [3.2, 0.45], [4.5, 0.8], [5.6, 0.35]]) {
        const dot = solid(new THREE.SphereGeometry(0.17, 16, 10), M('#fff6ea'),
          Math.cos(a) * 1.16 * Math.sin(c + 0.5), h - 0.12 + Math.cos(c + 0.5) * 0.93, Math.sin(a) * 1.16 * Math.sin(c + 0.5));
        dot.scale.setScalar(0.9);
        g.add(dot);
      }
    }
    // The door: a dark doorway as big as a Smiski, with its door in front of
    // it on a hinge at its left side.
    g.add(solid(roundBox(DOOR.w + 0.1, DOOR.h + 0.05, 0.06, 3, 0.05), M(pal.trim), dx, (DOOR.h + 0.05) / 2, fz - 0.02));
    g.add(solid(roundBox(DOOR.w, DOOR.h, 0.08, 3, 0.05), M(pal.dark), dx, DOOR.h / 2, fz));
    const hinge = new THREE.Group();
    hinge.position.set(dx - DOOR.w / 2 + 0.02, 0, fz + 0.055);
    hinge.add(solid(roundBox(DOOR.w - 0.04, DOOR.h - 0.03, 0.05, 3, 0.03), M(pal.door), (DOOR.w - 0.04) / 2, (DOOR.h - 0.03) / 2, 0));
    hinge.add(solid(new THREE.SphereGeometry(0.035, 10, 8), M('#e9b83a'), DOOR.w - 0.14, DOOR.h * 0.47, 0.04));
    part.add(hinge);
    const lit = [];
    if (!closed) town.userData.doors[i] = {hinge, lit};
    // The windows of one wall. `spin` is the way the wall faces (0 is the
    // front) and `out` how far it is from the middle of the house. The glass
    // is pale; a lit copy in front of it shows while somebody is in.
    const wall = (spin, out, slots, radius = 0.2, low = 0.72) => {
      const face = new THREE.Group(), glow = new THREE.Group();
      face.rotation.y = glow.rotation.y = spin;
      g.add(face); if (!closed) part.add(glow);
      for (let f = 0; f < floors; f++) for (const wx of slots) {
        if (spin === 0 && f === 0 && wx < 0.1 && !round) continue;   // the door is there
        const wy = low + f * 1.05;
        for (const [to, colour, thick] of closed ? [[face, pal.pane, 0.06]] : [[face, pal.pane, 0.06], [glow, pal.glass, 0.075]]) {
          const pane = solid(new THREE.CylinderGeometry(radius, radius, thick, 24), M(colour), wx, wy, out);
          pane.rotation.x = Math.PI / 2;
          to.add(pane);
          if (to === glow) { lit.push(pane); pane.layers.set(GLOW); }   // bright over the night's tint
        }
        if (!round) face.add(solid(new THREE.TorusGeometry(radius + 0.01, 0.035, 8, 28), M(pal.trim), wx, wy, out + 0.02));
      }
    };
    if (round) {
      wall(0.82, 0.66, [0], 0.15, 0.78);
      for (const spin of [2.3, -2.3, -0.82 - Math.PI / 2]) wall(spin, 0.66, [0], 0.15, 0.78);
    } else {
      const slots = w < 1.5 ? [0] : w < 2.1 ? [-0.38 * wide, 0.38 * wide] : [-0.62, 0, 0.62];
      wall(0, fz, slots);
      wall(Math.PI, fz, slots);
      wall(Math.PI / 2, w / 2, [0]);
      wall(-Math.PI / 2, w / 2, [0]);
      // A shop: a striped awning over its front window.
      if (b.shop !== undefined) {
        const awning = new THREE.Group();
        awning.position.set(0.38 * wide, 1.08, fz);
        awning.rotation.x = 0.5;
        for (let st = 0; st < 4; st++) awning.add(solid(roundBox(0.2 * wide, 0.035, 0.46, 2, 0.015), M(st % 2 ? pal.trim : pal.awnings[b.shop]), (st - 1.5) * 0.2 * wide, 0, 0.23));
        g.add(awning);
      }
    }
    const gy = high(x, z);
    for (const grp of closed ? [g] : [g, part]) { grp.position.set(x, gy, z); grp.rotation.y = turn; grp.scale.setScalar(k); }
    town.add(g);
    if (!closed) {
      g.userData.house = i;   // so fuse() lets this house fade alone (F015b)
      moving.add(part);
      parts[i] = part;
    }
    patch(x, z, (w + 1.7) * k, (d + 1.5) * k);
  }
  HOUSES.forEach((b, i) => building(b, i));   // not forEach(building): its third argument would say "closed"
  // Stepping stones from the door of each house to its street, and a small
  // letter box beside the door.
  HOUSES.forEach((b, i) => {
    const d = DOORS[i], [ex, ez] = NODES[EDGES.find(([a]) => a === 'h' + i)[1]], [fx, fz] = d.front;
    const far = Math.hypot(ex - fx, ez - fz), y = high(fx, fz);
    for (let t = 0.15; t < far - 0.5; t += 0.62)
      town.add(solid(new THREE.CylinderGeometry(0.22, 0.25, 0.06, 16), M(pal.stone, {rim: 0}), fx + (ex - fx) / far * t + (rnd() - 0.5) * 0.1, y + 0.03, fz + (ez - fz) / far * t + (rnd() - 0.5) * 0.1));
    if (b.use) return;
    const side = [Math.cos(d.turn), -Math.sin(d.turn)], bx = fx + side[0] * 0.62, bz = fz + side[1] * 0.62;
    town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, 0.55, 8), M(pal.post), bx, y + 0.27, bz));
    town.add(solid(roundBox(0.2, 0.15, 0.26, 2, 0.04), M(pal.roofs[b.roof]), bx, y + 0.6, bz));
  });

  const wood = M(pal.wood2);
  // ---- the high ground: a wall round each step ----
  // The wall goes from the top of the step down to the ground at its foot: a
  // lip of grass, then earth or rock, darker lower down. Big stones lie at
  // its foot. The flat top of each step is part of the ground (below).
  for (const t of byHeight) {
    const pts = rim(t, 360), n = pts.length, rock = t.wall === 'rock';
    // The way out of the step at each point, and the ground just outside it.
    const out = pts.map((p, i) => {
      const a = pts[(i + n - 1) % n], b = pts[(i + 1) % n];
      let nx = b[1] - a[1], nz = a[0] - b[0];
      const l = Math.hypot(nx, nz) || 1;
      if (nx * (p[0] - t.x) + nz * (p[1] - t.z) < 0) { nx = -nx; nz = -nz; }
      return [nx / l, nz / l];
    });
    const foot = pts.map(([x, z], i) => Math.min(...[0.12, 0.35, 0.7].map(d => { const px = x + out[i][0] * d, pz = z + out[i][1] * d, up = tierAt(px, pz); return Math.max(soil(px, pz), up < t.y - 0.05 ? up : -9); })) - 0.3);
    // One band of the wall, between two heights given for each point.
    const bandOf = (topOf, lowOf, colour) => {
      const at = [], face = [], order = [];
      for (let i = 0; i <= n; i++) {
        const j = i % n, [x, z] = pts[j];
        at.push(x, topOf(j), z, x, lowOf(j), z);
        face.push(out[j][0], 0, out[j][1], out[j][0], 0, out[j][1]);
        if (i < n) order.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
      }
      // The faces must look outward: turn them over if the first one does not.
      const e = [pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]];
      if ((e[1] * out[0][0] - e[0] * out[0][1]) > 0) for (let i = 0; i < order.length; i += 3) [order[i + 1], order[i + 2]] = [order[i + 2], order[i + 1]];
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
      geo.setAttribute('normal', new THREE.Float32BufferAttribute(face, 3));
      geo.setIndex(order);
      town.add(new THREE.Mesh(geo, M(colour, {rim: 0.5})));
    };
    const mid = j => foot[j] + (t.y - 0.22 - foot[j]) * 0.45;
    bandOf(() => t.y, () => t.y - 0.22, pal.bank);
    bandOf(() => t.y - 0.22, mid, rock ? pal.rock : pal.earth);
    bandOf(mid, j => foot[j], rock ? pal.rock2 : pal.earth2);
    // Stones at its foot, where nothing else is.
    for (let i = 0; i < n; i += 9 + Math.floor(rnd() * 22)) {
      const s = 0.16 + rnd() * 0.3, x = pts[i][0] + out[i][0] * (0.2 + s * 0.4), z = pts[i][1] + out[i][1] * (0.2 + s * 0.4), y = high(x, z);
      if (y < -0.05 || y > t.y - 0.4 || waterAt(x, z) < 0.6 || HOUSES.some(b => under(b, x, z, 0.3)) || STAIRS.some(st => offWay(x, z, st.a, st.b) < st.wide / 2 + 0.5)
        || EDGES.some(([a, b]) => offWay(x, z, NODES[a], NODES[b]) < 0.75) || PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < 0.9)) continue;
      const stone = solid(new THREE.IcosahedronGeometry(s, 1), M(rock ? pal.rock : '#bfae95'), x, y + s * 0.25, z);
      stone.scale.y = 0.7; stone.rotation.y = i;
      town.add(stone);
    }
  }

  // ---- stairs: stone steps in front of a wall ----
  for (const s of STAIRS) {
    const dx = (s.b[0] - s.a[0]) / s.long, dz = (s.b[1] - s.a[1]) / s.long, run = s.long / s.n, spin = -Math.atan2(dz, dx);
    for (let i = 0; i < s.n; i++) {
      const h = (i + 1) * (s.y1 - s.y0) / s.n + 0.3, at = (i + 0.5) * run;
      const box = solid(roundBox(run + 0.02, h, s.wide, 1, 0.02), M(i % 2 ? pal.stone : '#ddd0ac'), s.a[0] + dx * at, s.y0 - 0.3 + h / 2, s.a[1] + dz * at);
      box.rotation.y = spin;
      town.add(box);
    }
    // A low wall at each side, that climbs with the steps.
    for (const side of [-1, 1]) for (let i = 0; i < s.n; i += 2) {
      const h = (i + 2) * (s.y1 - s.y0) / s.n + 0.42, at = (i + 1) * run;
      const cheek = solid(roundBox(run * 2 + 0.02, h, 0.14, 1, 0.03), M('#cdbf9c'), s.a[0] + dx * at - dz * side * (s.wide / 2 + 0.06), s.y0 - 0.3 + h / 2, s.a[1] + dz * at + dx * side * (s.wide / 2 + 0.06));
      cheek.rotation.y = spin;
      town.add(cheek);
    }
    patch((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2, s.long + 1.2, s.wide + 1.4);
  }

  // ---- the bridge of the main street over the stream ----
  {
    const n = 9, long = BRIDGE.x1 - BRIDGE.x0, run = long / n, up = t => BRIDGE.up * Math.sin(Math.PI * t);
    for (let i = 0; i < n; i++) {
      const t0 = i / n, t1 = (i + 1) / n, y = (up(t0) + up(t1)) / 2, lean = Math.atan2(up(t1) - up(t0), run), x = BRIDGE.x0 + (i + 0.5) * run;
      const open = i >= 3 && i <= 5;   // the stream runs under the middle of it
      const body = solid(roundBox(run + 0.03, open ? 0.2 : y + 0.5, BRIDGE.wide, 1, 0.02), M(pal.stone), x, open ? y - 0.1 : (y - 0.5) / 2, BRIDGE.z);
      body.rotation.z = lean;
      town.add(body);
      for (const side of [-1, 1]) {
        const rail = solid(roundBox(run + 0.03, 0.3, 0.14, 1, 0.03), M('#ddd0ac'), x, y + 0.13, BRIDGE.z + side * (BRIDGE.wide / 2 + 0.02));
        rail.rotation.z = lean;
        town.add(rail);
      }
    }
    for (const x of [BRIDGE.x0, BRIDGE.x1]) for (const side of [-1, 1]) {
      town.add(solid(roundBox(0.26, 0.62, 0.26, 2, 0.05), M(pal.stone), x, 0.3, BRIDGE.z + side * (BRIDGE.wide / 2 + 0.02)));
      town.add(solid(new THREE.SphereGeometry(0.12, 12, 8), M('#f7f1e4'), x, 0.7, BRIDGE.z + side * (BRIDGE.wide / 2 + 0.02)));
    }
    patch((BRIDGE.x0 + BRIDGE.x1) / 2, BRIDGE.z, long + 0.6, BRIDGE.wide + 1.2);
  }

  // ---- white fences along the edges of the high ground ----
  {
    const white = M(pal.trim);
    for (const [name, from, to] of FENCES) {
      const t = tierOf(name), posts = [];
      let last = null;
      for (let deg = from; deg <= to; deg += 0.4) {
        const p = rimAt(t, deg * DEG, 0.17);
        if (last && Math.hypot(p[0] - last[0], p[1] - last[1]) < 0.8) continue;
        last = p;
        const open = Math.abs(high(p[0], p[1]) - t.y) > 0.02 || waterAt(p[0], p[1]) < 0.55 || STAIRS.some(s => offWay(p[0], p[1], s.a, s.head) < s.wide / 2 + 0.35);
        posts.push(open ? null : p);
      }
      posts.forEach((at, i) => {
        if (!at) return;
        town.add(solid(roundBox(0.09, 0.5, 0.09, 1, 0.02), white, at[0], t.y + 0.25, at[1]));
        const next = posts[i + 1];
        if (!next) return;
        const far = Math.hypot(next[0] - at[0], next[1] - at[1]);
        if (far > 1.3) return;
        for (const y of [0.2, 0.4]) {
          const rail = solid(new THREE.BoxGeometry(far, 0.05, 0.035), white, (at[0] + next[0]) / 2, t.y + y, (at[1] + next[1]) / 2);
          rail.rotation.y = -Math.atan2(next[1] - at[1], next[0] - at[0]);
          town.add(rail);
        }
      });
    }
  }

  // ---- the lookout tower, on the top step of the heights ----
  {
    const [x, z] = TOWER, y = high(x, z), pale = M('#efe7d6'), up = 4.4;   // up: how tall the shaft is
    town.add(solid(new THREE.CylinderGeometry(0.26, 0.4, up, 24), pale, x, y + up / 2, z));
    town.add(solid(new THREE.CylinderGeometry(0.8, 0.28, 0.55, 28), pale, x, y + up + 0.1, z));
    town.add(solid(new THREE.CylinderGeometry(1.22, 1.22, 0.14, 36), M(pal.roofs[1]), x, y + up + 0.44, z));
    town.add(solid(new THREE.CylinderGeometry(0.92, 0.92, 0.6, 32), M(pal.pane), x, y + up + 0.8, z));
    for (let i = 0; i < 8; i++) town.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 0.6, 6), pale, x + Math.cos(i * TAU / 8) * 0.93, y + up + 0.8, z + Math.sin(i * TAU / 8) * 0.93));
    town.add(solid(new THREE.CylinderGeometry(1.12, 1.12, 0.1, 36), pale, x, y + up + 1.14, z));
    town.add(solid(new THREE.ConeGeometry(1.0, 0.5, 32), M(pal.roofs[2]), x, y + up + 1.44, z));
    town.add(solid(new THREE.CylinderGeometry(0.025, 0.025, 0.8, 6), M(pal.post), x, y + up + 2.05, z));
    town.add(solid(new THREE.SphereGeometry(0.09, 12, 8), M('#e4572e'), x, y + up + 2.48, z));
    town.add(solid(new THREE.CylinderGeometry(0.62, 0.7, 0.14, 24), M(pal.stone), x, y + 0.07, z));
    patch(x, z, 2.4, 1.9);
    // Flowers round its foot.
    for (let i = 0; i < 14; i++) {
      const a = i / 14 * TAU, fx = x + Math.cos(a) * 0.95, fz = z + Math.sin(a) * 0.95;
      town.add(solid(new THREE.CylinderGeometry(0.012, 0.012, 0.16, 5), M(pal.leaf[1]), fx, y + 0.08, fz));
      town.add(solid(new THREE.SphereGeometry(0.065, 8, 6), M(i % 2 ? '#ffd15c' : '#ff8fb3'), fx, y + 0.17, fz));
    }
  }
  // ---- the lighthouse, on its rock at the right end ----
  {
    const [x, z] = LIGHT, y = high(x, z), red = M('#e4572e'), white = M('#fbf6ea');
    town.add(solid(new THREE.CylinderGeometry(0.72, 0.8, 0.4, 28), M(pal.stone), x, y + 0.2, z));
    for (let i = 0; i < 4; i++) town.add(solid(new THREE.CylinderGeometry(0.6 - (i + 1) * 0.05, 0.6 - i * 0.05, 0.95, 28), i % 2 ? white : red, x, y + 0.4 + (i + 0.5) * 0.95, z));
    town.add(solid(new THREE.CylinderGeometry(0.62, 0.62, 0.1, 28), M(pal.post), x, y + 4.25, z));
    const lantern = solid(new THREE.CylinderGeometry(0.34, 0.34, 0.5, 20), M(pal.glass), x, y + 4.55, z);
    lantern.layers.set(GLOW);
    town.add(lantern);
    town.add(solid(new THREE.ConeGeometry(0.5, 0.45, 24), red, x, y + 5.02, z));
    town.add(solid(new THREE.SphereGeometry(0.07, 10, 8), M(pal.post), x, y + 5.3, z));
    patch(x, z, 2.2, 1.7);
  }
  // ---- the rock peak on top of the mountain, with snow on it ----
  {
    const [x, z] = PEAK, y = high(x, z);
    const crag = (r, h, dx, dz, spin, colour) => {
      const cone = new THREE.ConeGeometry(r, h, 7, 2).toNonIndexed();   // each side is flat, like cut stone
      cone.computeVertexNormals();
      const m = solid(cone, M(colour, {rim: 0.6}), x + dx, y - 0.15 + h / 2, z + dz);
      m.rotation.y = spin;
      town.add(m);
      return m;
    };
    crag(1.55, 3.5, 0, 0, 0.3, pal.rock);
    crag(1.05, 2.3, 1.0, 0.45, 1.1, pal.rock2);
    crag(0.9, 1.7, -0.7, 0.8, 2.0, pal.rock);
    crag(0.6, 1.0, 0.5, 1.25, 0.6, pal.rock2);
    const snow = new THREE.ConeGeometry(0.6, 1.36, 7, 1).toNonIndexed();
    snow.computeVertexNormals();
    const cap = solid(snow, M('#ffffff', {rim: 0.3}), x, y - 0.15 + 3.5 - 0.66, z);
    cap.rotation.y = 0.3; cap.scale.setScalar(1.04);
    town.add(cap);
    patch(x, z, 4.6, 3.6);
    // A flag at the top of the stairs.
    const [fx, fz] = [-16.0, -14.6], fy = high(fx, fz);
    town.add(solid(new THREE.CylinderGeometry(0.03, 0.04, 1.7, 8), M(pal.trim), fx, fy + 0.85, fz));
    town.add(solid(roundBox(0.6, 0.36, 0.04, 1, 0.01), M('#e4572e'), fx + 0.32, fy + 1.48, fz));
    patch(fx, fz, 0.6, 0.5);
  }
  // ---- the windmill on its hill: its sails turn ----
  const sails = new THREE.Group();
  {
    const [x, z] = MILL, y = high(x, z) - 0.08, face = 0.7;   // face: the turn it looks to
    town.add(solid(new THREE.CylinderGeometry(0.44, 0.74, 2.7, 20), M('#fbf1dc'), x, y + 1.35, z));
    town.add(solid(new THREE.ConeGeometry(0.58, 0.7, 20), M(pal.roofs[2]), x, y + 3.03, z));
    town.add(solid(new THREE.CylinderGeometry(0.78, 0.82, 0.14, 20), M(pal.stone), x, y + 0.07, z));
    const front = new THREE.Group();
    front.position.set(x, y, z); front.rotation.y = face;
    front.add(solid(roundBox(DOOR.w, DOOR.h, 0.08, 3, 0.05), M(pal.door), 0, DOOR.h / 2, 0.7));
    const pane = solid(new THREE.CylinderGeometry(0.15, 0.15, 0.06, 20), M(pal.pane), 0, 1.75, 0.52), axle = solid(new THREE.CylinderGeometry(0.05, 0.05, 0.5, 8), M(pal.post), 0, 2.5, 0.55);
    pane.rotation.x = axle.rotation.x = Math.PI / 2;
    front.add(pane, axle);
    town.add(front);
    // The sails: four, on a hub. They are one mesh that turns.
    const turn = new THREE.Group();
    for (let i = 0; i < 4; i++) {
      const arm = new THREE.Group();
      arm.rotation.z = i * Math.PI / 2;
      arm.add(solid(new THREE.BoxGeometry(0.07, 1.6, 0.05), M(pal.wood2), 0, 0.8, 0), solid(new THREE.BoxGeometry(0.42, 1.15, 0.03), M('#fffaf0'), 0.2, 0.95, 0.01));
      turn.add(arm);
    }
    turn.add(solid(new THREE.SphereGeometry(0.12, 12, 8), M(pal.post), 0, 0, 0.03));
    fuse(turn);
    sails.add(turn);
    sails.position.set(x + Math.sin(face) * 0.82, y + 2.5, z + Math.cos(face) * 0.82);
    sails.rotation.y = face;
    sails.userData = {alone: true, turn};
    town.add(sails);
    patch(x, z, 2.6, 2.0);
  }
  // ---- the fields: rows of crops, and a scarecrow ----
  FIELDS.forEach(([x0, z0, x1, z1, crop]) => {
    for (let x = x0 + 0.52, row = 0; x < x1 - 0.2; x += 0.44, row++) for (let z = z0 + 0.35; z < z1 - 0.25; z += crop ? 0.5 : 0.3) {
      const px = x + (rnd() - 0.5) * 0.06, pz = z + (rnd() - 0.5) * 0.08;
      if (crop) {
        const pumpkin = (row + Math.round(z * 2)) % 4 === 0;
        const ball = solid(new THREE.SphereGeometry(pumpkin ? 0.15 : 0.13, 10, 8), M(pumpkin ? pal.crops[2] : pal.crops[1]), px, pumpkin ? 0.11 : 0.1, pz);
        ball.scale.y = 0.78;
        town.add(ball);
      } else {
        town.add(solid(new THREE.ConeGeometry(0.07, 0.42, 6), M(pal.crops[0]), px, 0.21, pz));
      }
    }
  });
  {
    const [x, z] = [FIELDS[0][2] + 0.3, FIELDS[0][1] - 0.35];
    town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, 1.3, 6), wood, x, 0.65, z), solid(new THREE.BoxGeometry(0.9, 0.05, 0.05), wood, x, 0.95, z));
    town.add(solid(roundBox(0.36, 0.42, 0.14, 2, 0.05), M('#c8523f'), x, 0.82, z), solid(new THREE.SphereGeometry(0.15, 12, 8), M('#f1dfb6'), x, 1.24, z));
    town.add(solid(new THREE.ConeGeometry(0.24, 0.2, 12), M(pal.crops[0]), x, 1.4, z));
    patch(x, z, 0.8, 0.6);
  }
  // ---- the small islands off the shore ----
  ISLETS.forEach(([x, z, r], n) => {
    const beach = solid(new THREE.SphereGeometry(r, 28, 10, 0, TAU, 0, Math.PI / 2), M(pal.sand, {rim: 0.4}), x, SEA - 0.06, z);
    beach.scale.y = 0.42;
    const top = solid(new THREE.SphereGeometry(r * 0.62, 24, 10, 0, TAU, 0, Math.PI / 2), M(pal.ground, {rim: 0.4}), x + r * 0.05, SEA + r * 0.2, z - r * 0.05);
    top.scale.y = 0.5;
    town.add(beach, top);
    if (n === 0) { palm(x - 0.1, z + 0.1, 1.05, 0.5, SEA + r * 0.44); palm(x + 0.55, z - 0.3, 0.8, -1.4, SEA + r * 0.36); }
    else for (const [dx, dz, s] of [[0, 0, 0.5], [0.4, 0.2, 0.3]]) {
      const stone = solid(new THREE.IcosahedronGeometry(s, 1), M(pal.rock), x + dx, SEA + r * 0.42 + s * 0.3, z + dz);
      stone.scale.y = 1.3;
      town.add(stone);
    }
  });

  // ---- the fountain in the square ----
  const pale = M('#efe7d6'), wet = color => M(color, {rim: 0});
  town.add(solid(new THREE.CylinderGeometry(1.05, 1.14, 0.34, 44), pale, SQUARE.x, 0.17, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.9, 0.9, 0.04, 44), wet(pal.water), SQUARE.x, 0.335, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.12, 0.17, 0.7, 16), pale, SQUARE.x, 0.68, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.44, 0.2, 0.15, 28), pale, SQUARE.x, 1.06, SQUARE.z));
  town.add(solid(new THREE.CylinderGeometry(0.37, 0.37, 0.03, 28), wet(pal.water), SQUARE.x, 1.135, SQUARE.z));
  town.add(solid(new THREE.SphereGeometry(0.12, 18, 12), pale, SQUARE.x, 1.24, SQUARE.z));
  patch(SQUARE.x, SQUARE.z, 3.0, 2.4);

  // ---- the market: two stalls beside the cross street ----
  const fruit = ['#e4572e', '#f2c53d', '#7a5bd0', '#6db57a', '#ef8fb0', '#f08a3c'];
  STALLS.forEach(([x, z, turn], n) => {
    const stall = new THREE.Group();
    stall.add(solid(roundBox(1.5, 0.55, 0.7, 2, 0.05), M(pal.wood), 0, 0.28, 0));
    for (const [px, pz] of [[-0.7, -0.3], [0.7, -0.3], [-0.7, 0.3], [0.7, 0.3]]) stall.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.55, 8), M(pal.trim), px, 0.78, pz));
    const awning = new THREE.Group();
    awning.position.set(0, 1.6, -0.1);
    awning.rotation.x = 0.26;
    for (let i = 0; i < 6; i++) awning.add(solid(roundBox(0.27, 0.04, 1.05, 1, 0.015), M(i % 2 ? pal.trim : pal.awnings[n * 2]), (i - 2.5) * 0.27, 0, 0));
    stall.add(awning);
    for (let i = 0; i < 6; i++) stall.add(n % 2
      ? solid(roundBox(0.17, 0.12, 0.2, 1, 0.03), M(fruit[i]), (i - 2.5) * 0.23, 0.62, 0.05 * (i % 2))
      : solid(new THREE.SphereGeometry(0.09, 12, 8), M(fruit[i]), (i - 2.5) * 0.23, 0.63, 0.06 * (i % 2)));
    stall.position.set(x, high(x, z), z); stall.rotation.y = turn;
    town.add(stall);
    patch(x, z, 2.2, 2.2);
  });

  // ---- the playground: a swing, a slide and a sandbox ----
  {
    const red = M('#e4572e'), teal = M(pal.roofs[1]), [sx, sz] = PLAY.swing;
    const bar = solid(new THREE.CylinderGeometry(0.04, 0.04, 1.9, 8), red, sx, 1.55, sz);
    bar.rotation.z = Math.PI / 2;
    town.add(bar);
    for (const side of [-0.95, 0.95]) for (const lean of [-1, 1]) {
      const leg = solid(new THREE.CylinderGeometry(0.04, 0.04, 1.64, 8), red, sx + side, 0.775, sz + lean * 0.26);
      leg.rotation.x = lean * 0.32;
      town.add(leg);
    }
    for (const seat of [-0.4, 0.4]) {
      town.add(solid(roundBox(0.42, 0.05, 0.2, 1, 0.02), wood, sx + seat, 0.31, sz));
      for (const rope of [-0.18, 0.18]) town.add(solid(new THREE.CylinderGeometry(0.012, 0.012, 1.24, 5), M(pal.post), sx + seat + rope, 0.93, sz));
    }
    patch(sx, sz, 2.6, 1.6);
    const [lx, lz] = PLAY.slide;
    town.add(solid(roundBox(0.55, 0.06, 0.55, 1, 0.02), teal, lx, 0.95, lz));
    for (const [px, pz] of [[-0.24, -0.24], [0.24, -0.24], [-0.24, 0.24], [0.24, 0.24]]) town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, 0.95, 6), teal, lx + px, 0.475, lz + pz));
    const chute = solid(roundBox(1.7, 0.05, 0.46, 1, 0.02), M('#f2c53d'), lx + 0.98, 0.5, lz);
    chute.rotation.z = -0.56;
    town.add(chute);
    for (let i = 0; i < 4; i++) town.add(solid(new THREE.BoxGeometry(0.05, 0.04, 0.4), teal, lx - 0.3 - (3 - i) * 0.09, 0.2 + i * 0.22, lz));
    patch(lx + 0.5, lz, 2.6, 1.3);
    const [bx, bz] = PLAY.sand;
    for (const [dx, dz, w, d] of [[0, -0.6, 1.3, 0.1], [0, 0.6, 1.3, 0.1], [-0.6, 0, 0.1, 1.3], [0.6, 0, 0.1, 1.3]]) town.add(solid(roundBox(w, 0.16, d, 1, 0.03), wood, bx + dx, 0.08, bz + dz));
    town.add(solid(new THREE.BoxGeometry(1.15, 0.08, 1.15), M(pal.sand, {rim: 0}), bx, 0.05, bz));
    town.add(solid(new THREE.CylinderGeometry(0.1, 0.08, 0.16, 12), red, bx + 0.25, 0.17, bz - 0.15));
    town.add(solid(new THREE.ConeGeometry(0.16, 0.2, 12), M(pal.sand), bx - 0.2, 0.19, bz + 0.2));
  }

  // ---- trees: by the cliffs, on the forest hill, in rows on the heights, and on free ground ----
  function tree(x, z, s, kind) {
    const g = new THREE.Group();
    g.add(solid(new THREE.CylinderGeometry(0.1, 0.14, 0.9, 10), M(pal.trunk), 0, 0.45, 0));
    if (kind === 'pine') {
      for (const [y, r] of [[0.95, 0.62], [1.4, 0.5], [1.8, 0.36]]) g.add(solid(new THREE.ConeGeometry(r, 0.75, 20), M(pal.leaf[0]), 0, y, 0));
    } else {
      for (const [dx, y, dz, r] of [[0, 1.25, 0, 0.62], [0.36, 1.05, 0.1, 0.42], [-0.34, 1.1, -0.08, 0.44], [0.05, 1.62, 0.02, 0.4]])
        g.add(solid(new THREE.IcosahedronGeometry(r, 3), M(pal.leaf[1]), dx, y, dz));
      // A fruit tree has red apples on it.
      if (kind === 'apple') for (const [dx, y, dz] of [[0.5, 1.25, 0.3], [-0.45, 1.3, 0.35], [0.1, 1.75, 0.38], [0.3, 0.95, -0.4], [-0.3, 1.5, -0.35], [0.62, 1.1, -0.1]])
        g.add(solid(new THREE.SphereGeometry(0.09, 8, 6), M('#e4572e'), dx, y, dz));
    }
    g.position.set(x, high(x, z) - 0.04, z); g.scale.setScalar(s);
    town.add(g);
    patch(x, z, 1.9 * s, 1.5 * s);
    trees.push([x, z, s]);
  }
  // A palm: a trunk that leans and bends, seven long leaves, two coconuts.
  function palm(x, z, s, spin, y = high(x, z)) {
    const g = new THREE.Group(), bark = M('#b08a5e'), leaf = M(pal.palm);
    let px = 0, py = 0, tilt = 0.1;
    for (let i = 0; i < 4; i++) {
      const piece = solid(new THREE.CylinderGeometry(0.075 - i * 0.008, 0.092 - i * 0.008, 0.58, 8), bark, px + Math.sin(tilt) * 0.27, py + Math.cos(tilt) * 0.27, 0);
      piece.rotation.z = -tilt;
      g.add(piece);
      px += Math.sin(tilt) * 0.54; py += Math.cos(tilt) * 0.54; tilt += 0.11;
    }
    for (let i = 0; i < 7; i++) {
      const frond = new THREE.Group(), blade = solid(new THREE.SphereGeometry(1, 10, 6), leaf, 0.52, 0, 0);
      blade.scale.set(0.58, 0.05, 0.17);
      frond.add(blade);
      frond.position.set(px, py, 0); frond.rotation.y = i * TAU / 7 + 0.3; frond.rotation.z = -0.36 - (i % 2) * 0.12;
      g.add(frond);
    }
    g.add(solid(new THREE.SphereGeometry(0.075, 8, 6), M('#7a5a3c'), px + 0.07, py - 0.09, 0.06), solid(new THREE.SphereGeometry(0.075, 8, 6), M('#7a5a3c'), px - 0.06, py - 0.1, -0.05));
    g.position.set(x, y - 0.05, z); g.rotation.y = spin; g.scale.setScalar(s);
    town.add(g);
    if (y > SEA + 0.4) patch(x + 0.3, z + 0.2, 1.6 * s, 1.2 * s);
  }
  const planted = [], plant = (x, z, s, kind, m, apart = 1.3) => {
    if (taken(x, z, m) || planted.some(([px, pz]) => Math.hypot(x - px, z - pz) < apart)) return;
    planted.push([x, z]);
    tree(x, z, s, kind);
  };
  // Near the cliffs, all round, but not at the beaches and the quay.
  for (let deg = 0, i = 0; deg < 360; deg += 4.3, i++) {
    const a = (deg + rnd() * 2.2) * DEG - Math.PI, c = coast(a), [x, z] = shore(a, 0.895 + 0.055 * rnd());
    if (c.beach + c.quay < 0.02) plant(x, z, 1.0 + rnd() * 0.35, i % 2 ? 'pine' : 'round', 0.25);
  }
  // The forest on the hill at the left end.
  for (let i = 0; i < 60; i++) {
    const a = rnd() * TAU, r = Math.sqrt(rnd()) * (KNOLLS[0][2] + 0.6);
    plant(KNOLLS[0][0] + Math.cos(a) * r, KNOLLS[0][1] + Math.sin(a) * r, 0.85 + rnd() * 0.4, i % 3 ? 'pine' : 'round', 0.2, 1.05);
  }
  // Fruit trees in two rows, on the heights in front of the tower's step.
  for (let x = 16.6; x < 22.6; x += 1.45) for (const z of [-6.75, -5.55]) plant(x + (z < -6 ? 0.5 : 0), z, 0.72, 'apple', 0.12, 1.1);
  for (const [x, z, s, kind] of [[-3.8, -4.6, 1.0, 'round'], [3.8, -4.8, 0.95, 'pine'], [-3.9, -13.1, 0.9, 'pine'], [3.9, -13.2, 0.9, 'round'], [-2.6, 4.0, 0.8, 'pine'], [2.9, 4.2, 0.8, 'round'],
    [-3.9, 8.9, 0.85, 'round'], [1.9, 11.6, 0.8, 'pine'], [-8.6, 12.4, 0.9, 'round'], [10.6, 12.2, 0.9, 'pine'], [-13.4, -1.7, 0.8, 'pine'], [11.4, -2.3, 0.85, 'round'],
    [5.6, -12.8, 0.9, 'pine'], [11.8, -13.6, 0.9, 'round'], [15.0, -6.2, 0.8, 'pine'], [6.2, -5.7, 0.8, 'round'], [-8.6, -12.4, 0.9, 'pine'], [-5.6, -6.7, 0.8, 'round'],
    [-14.2, -9.2, 0.8, 'pine'], [-11.1, -16.0, 0.8, 'pine'], [-23.6, -6.9, 0.9, 'round'], [-11.9, 8.9, 0.9, 'round'], [17.6, 11.2, 0.8, 'round'], [26.0, 2.9, 0.7, 'pine']]) plant(x, z, s, kind, 0.15);

  // ---- more trees, bushes, flowers and small mushrooms, spread over the free ground ----
  const free = (m, far = 0.9) => {
    for (let tries = 0; tries < 300; tries++) {
      const [x, z] = shore(rnd() * TAU, Math.sqrt(rnd()) * far);
      if (!taken(x, z, m)) return [x, z];
    }
    return null;
  };
  for (let i = 0; i < 46; i++) {
    const at = free(0.8, 0.88);
    if (at) plant(at[0], at[1], 0.8 + rnd() * 0.3, i % 3 ? 'round' : 'pine', 0.8);
  }
  for (let i = 0; i < 96; i++) {
    const at = free(0.6), s = 0.75 + rnd() * 0.3;
    if (!at) continue;
    const [x, z] = at, y = high(x, z);
    for (const [dx, dz, r] of [[0, 0, 0.34], [0.3, 0.08, 0.25], [-0.27, 0.05, 0.23]]) {
      const b = solid(new THREE.IcosahedronGeometry(r * s, 2), M(pal.leaf[i % 2]), x + dx * s, y + r * s * 0.6, z + dz * s);
      b.scale.y = 0.8;
      town.add(b);
    }
    patch(x, z, 1.1 * s, 0.9 * s);
  }
  // Flowers: a few of one colour stand together.
  const stem = M(pal.leaf[1]);
  for (let i = 0; i < 90; i++) {
    const at = free(0.35, 0.93), colour = ['#ff8fb3', '#ffd15c', '#ffffff', '#b79cf2', '#ff7d6e'][i % 5];
    if (!at) continue;
    for (let k = 0; k < 5; k++) {
      const x = at[0] + (rnd() - 0.5) * 0.6, z = at[1] + (rnd() - 0.5) * 0.6, y = high(x, z), tall = 0.14 + rnd() * 0.08;
      town.add(solid(new THREE.CylinderGeometry(0.012, 0.012, tall, 5), stem, x, y + tall / 2, z));
      town.add(solid(new THREE.SphereGeometry(0.06, 8, 6), M(colour), x, y + tall, z));
    }
  }
  for (let i = 0; i < 130; i++) {
    const at = free(0.25, 0.93), c = ['#ff7d6e', '#ffd15c', '#f5a6d0'][i % 3];
    if (!at) continue;
    const [x, z] = at, y = high(x, z);
    town.add(solid(new THREE.CylinderGeometry(0.035, 0.045, 0.16, 8), M('#f6ead8'), x, y + 0.08, z));
    town.add(solid(new THREE.SphereGeometry(0.12, 12, 8, 0, 7, 0, Math.PI / 2), M(c), x, y + 0.14, z));
  }
  // Palms where the grass meets each beach, and a few on the sand.
  const clear = (x, z, m) => waterAt(x, z) > m && !EDGES.some(([a, b]) => offWay(x, z, NODES[a], NODES[b]) < m) && !PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < m + 0.2)
    && !planted.some(([px, pz]) => Math.hypot(x - px, z - pz) < 1.5) && !FIELDS.some(f => inBox(x, z, f, 0.7)) && !inBox(x, z, PLAY.bed, 0.6)
    && !HOUSES.some(b => under(b, x, z, 0.4)) && !stands.some(([sx, sz, r]) => Math.hypot(x - sx, z - sz) < r + 0.5);
  for (const [from, to] of [[118, 150], [26, 62], [-99, -81]]) for (let deg = from, i = 0; deg <= to; deg += 3.6, i++) {
    const a = (deg + rnd() * 1.6) * DEG, onSand = i % 3 === 2, [x, z] = shore(a, coast(a).grass + (onSand ? 0.035 + rnd() * 0.02 : -0.012 - rnd() * 0.02));
    if (!clear(x, z, 0.8)) continue;
    planted.push([x, z]);
    palm(x, z, 0.95 + rnd() * 0.35, rnd() * TAU);
  }

  // ---- the pond, with stones around it ----
  const pond = solid(new THREE.CylinderGeometry(POND.r, POND.r, 0.04, 56), wet(pal.water), POND.x, 0.025, POND.z);
  pond.scale.z = POND.squash;
  town.add(pond);
  for (let i = 0; i < 24; i++) {
    const a = i / 24 * TAU + rnd() * 0.2, s = 0.13 + rnd() * 0.08;
    const rock = solid(new THREE.IcosahedronGeometry(s, 2), M('#cfc9bd'), POND.x + Math.cos(a) * (POND.r + 0.06), 0.04, POND.z + Math.sin(a) * (POND.r * POND.squash + 0.06));
    rock.scale.y = 0.6;
    town.add(rock);
  }
  for (const [dx, dz] of [[-0.6, -0.3], [0.5, 0.25], [0.1, -0.6]]) {   // lily pads
    const pad = solid(new THREE.CylinderGeometry(0.2, 0.2, 0.02, 14), wet(pal.leaf[1]), POND.x + dx, 0.05, POND.z + dz);
    town.add(pad);
  }

  // ---- the stream: its two pools, stones along it, stepping stones, and three waterfalls ----
  const grey = M('#cfc9bd');
  for (const [x, z, r] of POOLS) {
    const y = high(x, z);
    town.add(solid(new THREE.CylinderGeometry(r, r, 0.04, 40), wet(pal.water), x, y + 0.025, z));
    for (let i = 0; i < 15; i++) {
      const a = i / 15 * TAU + rnd() * 0.25, s = 0.12 + rnd() * 0.08, sx = x + Math.cos(a) * (r + 0.05), sz = z + Math.sin(a) * (r + 0.05);
      if (waterAt(sx, sz) < -0.15 || Math.abs(high(sx, sz) - y) > 0.1) continue;   // where the stream comes in or goes out, or the wall is
      const stone = solid(new THREE.IcosahedronGeometry(s, 2), grey, sx, y + 0.04, sz);
      stone.scale.y = 0.6;
      town.add(stone);
    }
  }
  const onBridge = (x, z) => Math.abs(z - BRIDGE.z) < BRIDGE.wide / 2 + 0.3 && x > BRIDGE.x0 - 0.2 && x < BRIDGE.x1 + 0.2;
  const inPond = (x, z, m) => Math.hypot((x - POND.x) / (POND.r + m), (z - POND.z) / (POND.r * POND.squash + m)) < 1;
  // Small stones on both banks.
  for (let i = 0; i < RIVER.length - 1; i++) {
    const [ax, az, aw] = RIVER[i], [bx, bz, bw] = RIVER[i + 1], len = Math.hypot(bx - ax, bz - az), ux = (bx - ax) / len, uz = (bz - az) / len;
    for (let d = 0.3 + rnd() * 0.5; d < len; d += 0.7 + rnd() * 0.9) {
      const side = rnd() < 0.5 ? -1 : 1, s = 0.09 + rnd() * 0.09, w = aw + (bw - aw) * d / len;
      const x = ax + ux * d - uz * side * (w / 2 + 0.06), z = az + uz * d + ux * side * (w / 2 + 0.06), y = high(x, z);
      if (onBridge(x, z) || inPond(x, z, 0.35) || waterAt(x, z) < -0.02 || POOLS.some(([px, pz, r]) => Math.hypot(x - px, z - pz) < r + 0.3)
        || EDGES.some(([a, b]) => offWay(x, z, NODES[a], NODES[b]) < 0.5) || Math.abs(high(x + ux * 0.25, z + uz * 0.25) - high(x - ux * 0.25, z - uz * 0.25)) > 0.3) continue;
      const stone = solid(new THREE.IcosahedronGeometry(s, 2), grey, x, y + 0.03, z);
      stone.scale.y = 0.6;
      town.add(stone);
    }
  }
  // Flat stones to step on, where a way crosses the stream.
  for (const [a, b] of EDGES) {
    const [ax, az] = NODES[a], [bx, bz] = NODES[b], len = Math.hypot(bx - ax, bz - az);
    let from = null;
    for (let d = 0; d <= len + 0.05; d += 0.05) {
      const x = ax + (bx - ax) * d / len, z = az + (bz - az) * d / len, wet2 = d <= len && waterAt(x, z) < 0.05 && !onBridge(x, z);
      if (wet2 && from === null) from = d;
      if (!wet2 && from !== null) {
        const n = Math.max(2, Math.round((d - from + 0.3) / 0.42));
        for (let i = 0; i < n; i++) {
          const at = from - 0.15 + (d - from + 0.3) * i / (n - 1), sx = ax + (bx - ax) * at / len, sz = az + (bz - az) * at / len;
          town.add(solid(new THREE.CylinderGeometry(0.19, 0.22, 0.07, 14), M('#e3ddd0', {rim: 0}), sx, high(sx, sz) + 0.035, sz));
        }
        from = null;
      }
    }
  }
  // A waterfall wherever the stream comes to a wall: a pale sheet of water,
  // white lines on it, and foam at its foot.
  {
    const groundAt = (x, z) => Math.max(soil(x, z), tierAt(x, z));
    for (let i = 0; i < RIVER.length - 1; i++) {
      const [ax, az, aw] = RIVER[i], [bx, bz, bw] = RIVER[i + 1], len = Math.hypot(bx - ax, bz - az), ux = (bx - ax) / len, uz = (bz - az) / len;
      for (let d = 0.04; d <= len; d += 0.04) {
        const x = ax + ux * d, z = az + uz * d, top = groundAt(x - ux * 0.04, z - uz * 0.04), low = groundAt(x, z), w = (aw + (bw - aw) * d / len) * 1.2;
        if (top - low < 0.5) continue;
        const fall = new THREE.Group(), drop = top - low;
        fall.add(solid(roundBox(w, drop + 0.16, 0.24, 2, 0.1), M(pal.fall, {rim: 0.25}), 0, drop / 2 - 0.02, 0.1));
        fall.add(solid(roundBox(w * 0.9, 0.12, 0.5, 2, 0.05), wet(pal.water2), 0, drop - 0.03, -0.12));   // the water as it comes over the edge
        for (const [sx, tall] of [[-0.3, 0.7], [0.02, 0.9], [0.31, 0.6]]) fall.add(solid(roundBox(0.07, drop * tall, 0.04, 1, 0.02), M('#ffffff', {rim: 0}), sx * w, drop * (1 - tall / 2) - 0.05, 0.23));
        for (const [sx, sz, r] of [[-0.3, 0.3, 0.2], [0.05, 0.38, 0.25], [0.34, 0.3, 0.18], [-0.1, 0.56, 0.15], [0.22, 0.55, 0.13]]) {
          const foam = solid(new THREE.SphereGeometry(r, 12, 8), M('#ffffff', {rim: 0.2}), sx * w, 0.02, sz);
          foam.scale.y = 0.5;
          fall.add(foam);
        }
        fall.position.set(x, low, z); fall.rotation.y = Math.atan2(ux, uz);
        town.add(fall);
        d += 0.6;
      }
    }
  }

  // ---- the skate spot: a ramp and a rail on the court ----
  const wedge = new THREE.Shape();
  wedge.moveTo(0, 0); wedge.lineTo(RAMP.long, 0); wedge.lineTo(RAMP.long, RAMP.high); wedge.closePath();
  const ramp = solid(new THREE.ExtrudeGeometry(wedge, {depth: RAMP.wide, bevelEnabled: false}), M('#d3ccbc'), RAMP.x, 0, RAMP.z);
  ramp.rotation.y = RAMP.turn;
  town.add(ramp);
  patch(RAMP.x + 1.0, RAMP.z - 0.1, 2.4, 2.0);
  const mid = (RAIL.x0 + RAIL.x1) / 2;
  const bar = solid(new THREE.CylinderGeometry(0.035, 0.035, RAIL.x1 - RAIL.x0, 10), M(pal.post), mid, RAIL.y, RAIL.z);
  bar.rotation.z = Math.PI / 2;
  town.add(bar);
  for (const x of [RAIL.x0 + 0.15, RAIL.x1 - 0.15]) town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, RAIL.y, 8), M(pal.post), x, RAIL.y / 2, RAIL.z));
  patch(mid, RAIL.z, 2.0, 0.5);

  // ---- street lamps ----
  // Thin and short (1.8 high), in a soft sage green with a cream globe, so
  // they read as toys and not as dark poles.
  for (const [x, z] of LAMPS) {
    const y = high(x, z), post = M(pal.lamp[0]);
    town.add(solid(new THREE.CylinderGeometry(0.1, 0.12, 0.08, 12), post, x, y + 0.04, z));
    town.add(solid(new THREE.CylinderGeometry(0.035, 0.05, 1.55, 10), post, x, y + 0.78, z));
    town.add(solid(new THREE.CylinderGeometry(0.15, 0.09, 0.08, 16), post, x, y + 1.76, z));
    const globe = solid(new THREE.SphereGeometry(0.13, 20, 14), M(pal.lamp[1]), x, y + 1.63, z);
    globe.layers.set(GLOW);   // bright over the night's tint
    town.add(globe);
    patch(x, z, 0.6, 0.5);
  }

  // ---- benches ----
  for (const [x, z, turn] of [...BENCHES, ...FAR_BENCHES, ...CITY_BENCHES]) {
    const bench = new THREE.Group();
    bench.add(solid(roundBox(1.0, 0.07, 0.32, 2, 0.03), wood, 0, 0.3, 0), solid(roundBox(1.0, 0.3, 0.06, 2, 0.03), wood, 0, 0.52, -0.15));
    for (const bx of [-0.4, 0.4]) bench.add(solid(new THREE.BoxGeometry(0.06, 0.3, 0.26), wood, bx, 0.15, 0));
    bench.position.set(x, high(x, z), z); bench.rotation.y = turn;
    town.add(bench);
    patch(x, z, 1.5, 0.8);
  }

  // ---- signposts: where a street meets the stairs, the square, the quay ----
  for (const [x, z, spin] of SIGNS) {
    const y = high(x, z);
    town.add(solid(new THREE.CylinderGeometry(0.04, 0.05, 0.8, 10), wood, x, y + 0.4, z));
    const board = solid(roundBox(0.62, 0.26, 0.06, 2, 0.03), M('#f6ead8'), x, y + 0.72, z + 0.04);
    board.rotation.y = spin;
    town.add(board);
    patch(x, z, 0.7, 0.5);
  }

  // ---- the beaches: sunshades, a sandcastle, a ball ----
  [[131.3, 0.925, 0.1, 0], [139.3, 0.928, 0.08, 3], [147.4, 0.925, 0.07, 2], [54.8, 0.925, -0.09, 1], [44.8, 0.928, -0.1, 2], [36.4, 0.925, -0.08, 0], [-90.5, 0.94, 0.06, 1]].forEach(([deg, k, lean, colour]) => {
    const [x, z] = sand(deg, k), shade = new THREE.Group();
    shade.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.75, 8), M(pal.trim), 0, 0.87, 0));
    for (let i = 0; i < 8; i++) shade.add(solid(new THREE.ConeGeometry(1.05, 0.36, 3, 1, true, i * TAU / 8, TAU / 8), M(i % 2 ? pal.trim : pal.awnings[colour]), 0, 1.78, 0));
    shade.add(solid(new THREE.SphereGeometry(0.06, 10, 8), M(pal.awnings[colour]), 0, 1.98, 0));
    shade.position.set(x, high(x, z) - 0.05, z); shade.rotation.z = lean;
    town.add(shade);
    patch(x + 0.25, z + 0.2, 2.3, 1.8);
  });
  {
    const [x, z] = sand(134.6, 0.9), y = high(x, z), castle = M('#ecd29a');
    town.add(solid(new THREE.CylinderGeometry(0.3, 0.36, 0.3, 14), castle, x, y + 0.15, z));
    for (const [dx, dz] of [[-0.3, -0.2], [0.3, -0.2], [0, 0.3]]) { town.add(solid(new THREE.CylinderGeometry(0.11, 0.13, 0.36, 10), castle, x + dx, y + 0.18, z + dz)); town.add(solid(new THREE.ConeGeometry(0.13, 0.16, 10), castle, x + dx, y + 0.44, z + dz)); }
    town.add(solid(new THREE.ConeGeometry(0.2, 0.26, 12), castle, x, y + 0.43, z));
    const [bx, bz] = sand(49.2, 0.9), by = high(bx, bz) + 0.2;
    town.add(solid(new THREE.SphereGeometry(0.2, 16, 12), M('#ff7d6e'), bx, by, bz), solid(new THREE.SphereGeometry(0.202, 16, 12, 0, TAU, 1.1, 0.9), M(pal.trim), bx, by, bz));
    patch(bx, bz, 0.7, 0.5);
  }

  // ---- the quay: bollards, crates and barrels, and the pier ----
  for (const deg of BOLLARDS) {
    const [x, z] = shore(deg * DEG, 0.985);
    // A warm grey stone, not black: from the couch a dark post reads as a hole.
    town.add(solid(new THREE.CylinderGeometry(0.1, 0.13, 0.3, 12), M(pal.bollard), x, QUAY + 0.15, z));
    town.add(solid(new THREE.SphereGeometry(0.13, 12, 8), M(pal.bollard), x, QUAY + 0.32, z));
  }
  for (const [x, z, s, y] of [[5.7, 17.3, 0.5, 0], [6.25, 17.1, 0.44, 0], [5.9, 17.25, 0.4, 0.5]]) {
    const crate = solid(roundBox(s, s, s, 1, 0.03), M(y ? '#c4935f' : pal.wood), x, QUAY + y + s / 2, z);
    crate.rotation.y = x;
    town.add(crate);
  }
  for (const [x, z] of [[-6.6, 17.3], [-7.1, 17.05]]) {
    town.add(solid(new THREE.CylinderGeometry(0.2, 0.2, 0.5, 14), M(pal.wood2), x, QUAY + 0.25, z));
    for (const y of [0.12, 0.38]) town.add(solid(new THREE.CylinderGeometry(0.21, 0.21, 0.04, 14), M(pal.post), x, QUAY + y, z));
  }
  const deck = PIER.z1 - PIER.z0, planks = Math.round(deck / 0.5);
  for (let i = 0; i < planks; i++)
    town.add(solid(roundBox(PIER.wide, 0.14, deck / planks - 0.03, 1, 0.03), M(i % 2 ? pal.wood : '#c4935f'), PIER.x, PIER.y - 0.05, PIER.z0 + (i + 0.5) * deck / planks));
  for (let z = PIER.z0 + 1.4; z < PIER.z1 + 0.1; z += (deck - 1.6) / 4) for (const side of [-1, 1]) {
    const end = z > PIER.z1 - 0.5, top = PIER.y + (end ? 0.55 : 0.12), low = SEA - 1.4;
    town.add(solid(new THREE.CylinderGeometry(0.1, 0.1, top - low, 10), wood, PIER.x + side * (PIER.wide / 2 - 0.02), (top + low) / 2, z));
    if (end) town.add(solid(new THREE.SphereGeometry(0.13, 12, 8), M(pal.trim), PIER.x + side * (PIER.wide / 2 - 0.02), top, z));
  }
  // The boats rock on the water, so each stays a thing of its own (one mesh each).
  // The boats' water: a shadow that fades out at its edge, and a white ring.
  const afloat = (() => {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const g = c.getContext('2d'), fade = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    fade.addColorStop(0, 'rgba(255,255,255,1)'); fade.addColorStop(0.6, 'rgba(255,255,255,0.8)'); fade.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = fade; g.fillRect(0, 0, 64, 64);
    const flat = {transparent: true, depthWrite: false, fog: false};
    return {shadow: new THREE.MeshBasicMaterial({...flat, color: '#062a66', opacity: 0.42, alphaMap: new THREE.CanvasTexture(c)}),
      ring: new THREE.MeshBasicMaterial({...flat, color: '#ffffff', opacity: 0})};
  })();
  const boats = BOATS.map(([x, z, spin, colour, s], n) => {
    const boat = new THREE.Group();
    const hull = solid(new THREE.SphereGeometry(1, 28, 12, 0, TAU, Math.PI / 2, Math.PI / 2), M(colour));
    hull.scale.set(HULL[0], 0.5, HULL[1]);
    // Seen from above a boat is its rim and its floor: a thick rim in the
    // boat's colour, a wooden floor, and two benches.
    const edge = solid(new THREE.TorusGeometry(1, 0.13, 10, 40), M(colour));
    edge.rotation.x = Math.PI / 2; edge.scale.set(0.56, 1.18, 1);
    const inside = solid(new THREE.CylinderGeometry(1, 1, 0.05, 28), M('#e9cfa0', {rim: 0}), 0, -0.06, 0);
    inside.scale.set(0.47, 1, 1.06);
    boat.add(hull, inside, edge, solid(roundBox(0.92, 0.06, 0.2, 1, 0.02), M(pal.trim), 0, 0.04, -0.3), solid(roundBox(0.84, 0.06, 0.2, 1, 0.02), M(pal.trim), 0, 0.04, 0.45));
    fuse(boat);
    boat.position.set(x, SEA + 0.3 * s, z); boat.rotation.y = spin; boat.scale.setScalar(s);
    boat.userData = {alone: true, y: SEA + 0.3 * s, n};
    town.add(boat);
    // On the water under it, still while the boat rocks: a soft dark patch
    // (its shadow) and two light rings that grow out from it and fade.
    const water = new THREE.Group();
    const shadow = solid(new THREE.CircleGeometry(1, 40), afloat.shadow);
    shadow.scale.set(HULL[0] * 1.32, HULL[1] * 1.28, 1);
    water.add(shadow);
    boat.userData.rings = [0, 0.5].map(at => {
      const ring = solid(new THREE.RingGeometry(1, 1.1, 48), afloat.ring.clone(), 0, 0, 0.002);
      ring.userData.at = at;
      water.add(ring);
      return ring;
    });
    water.rotation.set(-Math.PI / 2, 0, spin);
    water.position.set(x, SEA + 0.02, z); water.scale.setScalar(s);
    for (const m of water.children) m.renderOrder = 2;
    water.userData.alone = true;
    town.add(water);
    return boat;
  });
  // Rocks in the shallows under the cliffs, in small groups, and three tall ones that stand in the sea.
  for (const [deg, out, s] of ROCKS) {
    const [x, z] = shore(deg * DEG, WATER.cliff + out);
    const rock = solid(new THREE.IcosahedronGeometry(s, 1), M(pal.rock), x, SEA - 0.05, z);
    rock.scale.y = 0.65; rock.rotation.y = deg;
    // A thin ring of white foam where it meets the water.
    const foam = solid(new THREE.RingGeometry(s * 0.9, s * 1.12, 24), M(pal.foam), x, SEA + 0.02, z);
    foam.rotation.x = -Math.PI / 2;
    town.add(rock, foam);
  }
  for (const [deg, k, s, tall] of [[-139, 1.17, 0.95, 2.5], [-147, 1.2, 0.6, 1.9], [13, 1.15, 0.6, 1.8]]) {
    const [x, z] = shore(deg * DEG, k);
    const stack = solid(new THREE.IcosahedronGeometry(s, 1), M(pal.rock, {rim: 0.6}), x, SEA + s * tall * 0.45, z);
    stack.scale.y = tall; stack.rotation.y = deg;
    const top = solid(new THREE.IcosahedronGeometry(s * 0.55, 1), M(pal.ground), x, SEA + s * tall * 1.32, z);
    top.scale.y = 0.45;
    town.add(stack, top);
  }


  // ==== the two more islands, the bridges to them, and the railway ====
  // Chris, 2026-10-08: "make multiple islands with bridges in between and a
  // train that takes everyone places", "not too much forest", and a picture
  // of a house in blue and white bands ("make the house look exactly like
  // that"). Where each thing is: plan.js ISLES, DECKS, RAILWAY, BANDED.
  const rnd2 = (seed => () => (seed = (seed * 16807) % 2147483647) / 2147483647)(11);   // its own dice, so the town's island stays as it was
  const white = M(pal.trim);

  // ---- the decks over the water: two foot bridges, and a walk and a platform at each station ----
  // The side of a deck the railway runs along: 1 to the right of its way, -1
  // to the left, 0 where no line is near.
  const lineSide = d => {
    const mx = (d.a[0] + d.b[0]) / 2, mz = (d.a[1] + d.b[1]) / 2, ux = (d.b[0] - d.a[0]) / d.long, uz = (d.b[1] - d.a[1]) / d.long;
    let best = Infinity, side = 0;
    for (const [x, z] of TRACK.pts) { const far = Math.hypot(x - mx, z - mz); if (far < best) { best = far; side = Math.sign((x - mx) * uz - (z - mz) * ux); } }
    return best < 4.5 ? side : 0;
  };
  // A station's board: its colour, and how far along its deck it stands.
  const BOARDS = {townPlat: ['#e4572e', 0.14], farPlat: ['#5fa8a0', 0.14], cityPlat: ['#a985b8', 0.14]};
  for (const d of DECKS) {
    const ux = (d.b[0] - d.a[0]) / d.long, uz = (d.b[1] - d.a[1]) / d.long, head = Math.atan2(ux, uz), line = lineSide(d);
    const top = t => d.ya + (d.yb - d.ya) * t + d.arch * Math.sin(Math.PI * t);
    const rise = t => Math.atan(((d.yb - d.ya) + d.arch * Math.PI * Math.cos(Math.PI * t)) / d.long);
    // A point `t` along the deck (0 to 1), at its edge on `side`, `off` in from that edge.
    const at = (t, side = 0, off = 0) => [d.a[0] + ux * d.long * t + uz * side * (d.wide / 2 - off), d.a[1] + uz * d.long * t - ux * side * (d.wide / 2 - off)];
    const n = Math.round(d.long / 0.46);
    for (let i = 0; i < n; i++) {
      const t = (i + 0.5) / n, [x, z] = at(t);
      const plank = solid(roundBox(d.wide, 0.12, d.long / n - 0.03, 1, 0.03), M(i % 2 ? pal.wood : '#c4935f'), x, top(t) - 0.06, z);
      plank.rotation.set(-rise(t), head, 0, 'YXZ');
      town.add(plank);
    }
    // The rails: a post every step and a half with a white knob, a white
    // hand rail and a wooden one under it. Every second post goes on down
    // into the sea. A platform is open on the side of the train, and where
    // the walk from the land meets it.
    const plat = /Plat$/.test(d.name);
    const spans = plat ? [[-line, 0.02, 0.31], [-line, 0.69, 0.98]] : [[-1, 0.02, 0.98], [1, 0.02, 0.98]];
    for (const [side, t0, t1] of spans) {
      const count = Math.max(1, Math.round((t1 - t0) * d.long / 1.5));
      let last = null;
      for (let k = 0; k <= count; k++) {
        const t = t0 + (t1 - t0) * k / count, [x, z] = at(t, side, 0.07), y = top(t), ground = landAt(x, z);
        const low = k % 2 === 0 || plat ? (ground > SEA ? Math.min(y, ground) - 0.1 : SEA - 1.4) : y - 0.12;
        town.add(solid(new THREE.CylinderGeometry(0.06, 0.06, y + 0.62 - low, 8), wood, x, (y + 0.62 + low) / 2, z));
        town.add(solid(new THREE.SphereGeometry(0.08, 10, 8), white, x, y + 0.64, z));
        if (last) for (const up of [0.54, 0.3]) {
          const far = Math.hypot(x - last[0], z - last[2]);
          const bar = solid(new THREE.BoxGeometry(0.05, 0.05, far), up > 0.4 ? white : wood, (x + last[0]) / 2, (y + last[1]) / 2 + up, (z + last[2]) / 2);
          bar.rotation.set(-Math.atan((y - last[1]) / far), head, 0, 'YXZ');
          town.add(bar);
        }
        last = [x, y, z];
      }
    }
    // A platform: a yellow line along the edge at the train, and the
    // station's board on two posts at its back.
    if (line && BOARDS[d.name]) {
      const [colour, where] = BOARDS[d.name], t0 = 0.02, t1 = 0.98;
      const [ex, ez] = at((t0 + t1) / 2, line, 0.13);
      const edge = solid(new THREE.BoxGeometry(0.1, 0.02, (t1 - t0) * d.long), M('#f6d86b'), ex, PLATFORM + 0.008, ez);
      edge.rotation.y = head;
      town.add(edge);
      const [bx, bz] = at(where, -line, 0.07);
      for (const k of [-0.52, 0.52]) town.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.85, 8), white, bx + ux * k, PLATFORM + 0.92, bz + uz * k));
      for (const [w, h, deep, c] of [[1.3, 0.42, 0.07, colour], [1.06, 0.08, 0.09, pal.trim]]) {
        const board = solid(roundBox(w, h, deep, 2, 0.03), M(c), bx, PLATFORM + 1.66, bz);
        board.rotation.y = head - Math.PI / 2;
        town.add(board);
      }
    }
  }

  // ---- the railway: sleepers, two rails, two beams under them, and posts into the sea ----
  {
    const steel = M('#9aa4ae'), tie = M(pal.wood2), beam = M('#8a6748'), P = TRACK.pts, n = P.length;
    for (let i = 0; i < n; i += 5) {
      const a = P[i], b = P[(i + 5) % n], far = Math.hypot(b[0] - a[0], b[1] - a[1]), head = Math.atan2(b[0] - a[0], b[1] - a[1]), cx = Math.cos(head), cz = -Math.sin(head);
      const mx = (a[0] + b[0]) / 2, mz = (a[1] + b[1]) / 2;
      for (const side of [-1, 1]) {
        const rail = solid(new THREE.BoxGeometry(0.07, 0.07, far + 0.03), steel, mx + cx * 0.3 * side, RAILWAY.y + 0.035, mz + cz * 0.3 * side);
        const under = solid(new THREE.BoxGeometry(0.14, 0.2, far + 0.05), beam, mx + cx * 0.36 * side, RAILWAY.y - 0.19, mz + cz * 0.36 * side);
        rail.rotation.y = under.rotation.y = head;
        town.add(rail, under);
      }
    }
    for (let i = 0; i < n; i += 3) {
      const [x, z, head] = railAt(i * TRACK.step), sleeper = solid(new THREE.BoxGeometry(1.06, 0.09, 0.2), tie, x, RAILWAY.y - 0.045, z);
      sleeper.rotation.y = head;
      town.add(sleeper);
    }
    for (let i = 0; i < n; i += 20) {
      const [x, z, head] = railAt(i * TRACK.step), cx = Math.cos(head), cz = -Math.sin(head), low = SEA - 1.4, topY = RAILWAY.y - 0.29;
      for (const side of [-1, 1]) town.add(solid(new THREE.CylinderGeometry(0.09, 0.11, topY - low, 8), wood, x + cx * 0.4 * side, (topY + low) / 2, z + cz * 0.4 * side));
      const cross = solid(new THREE.BoxGeometry(1.12, 0.14, 0.18), wood, x, topY - 0.07, z);
      cross.rotation.y = head;
      town.add(cross);
    }
  }

  // ---- the banded house on Palm Key (plan.js BANDED), as in Chris's picture ----
  // Everything here is in the house's own frame: x runs out of the face
  // opposite the arch, z out of the face with the window, and 0 is the
  // ground under the house.
  {
    const B = BANDED, W = B.wide, H = B.tall, half = W / 2, gy = high(B.x, B.z), g = new THREE.Group();
    const blue = M('#2166cf'), cream = M('#f5f1e4'), tan = M('#e2b574'), tan2 = M('#b58c63'), stone = M('#cfcbc0'), stone2 = M('#bdb8ac');
    const glass = M('#1f2733', {rim: 0}), black = M('#23262c'), pane = M('#62788c'), paving = M('#f4f0e3'), joint = M('#ddd6c4');
    // The bands: blue at the foot, white under the roof.
    const bh = H / B.bands;
    for (let i = 0; i < B.bands; i++) g.add(solid(new THREE.BoxGeometry(W, bh, W), i % 2 ? cream : blue, 0, (i + 0.5) * bh, 0));
    // Thin white joints down each wall, where the panels of a band meet.
    for (const s of [-half + 0.42, -0.52, 0.6, half - 0.42]) {
      for (const z of [-1, 1]) g.add(solid(new THREE.BoxGeometry(0.035, H - 0.02, 0.012), cream, s, H / 2, z * (half + 0.004)));
      for (const x of [-1, 1]) g.add(solid(new THREE.BoxGeometry(0.012, H - 0.02, 0.035), cream, x * (half + 0.004), H / 2, s));
    }
    // The roof: a white rim, and at one back corner three small pots and a mast.
    g.add(solid(roundBox(W + 0.1, 0.12, W + 0.1, 2, 0.04), cream, 0, H + 0.03, 0));
    for (const [x, z, c] of [[-1.25, -1.3, '#c98f60'], [-1.0, -1.38, '#f5f1e4'], [-0.78, -1.3, '#c98f60']]) g.add(solid(new THREE.CylinderGeometry(0.07, 0.08, 0.24, 10), M(c), x, H + 0.2, z));
    g.add(solid(new THREE.CylinderGeometry(0.012, 0.012, 0.7, 6), black, -1.45, H + 0.42, -1.45));
    // A black wall lamp: a short arm and a can. [nx, nz] is the way the wall looks.
    const lamp = (x, y, z, nx, nz) => {
      g.add(solid(new THREE.BoxGeometry(0.05 + Math.abs(nx) * 0.07, 0.05, 0.05 + Math.abs(nz) * 0.07), black, x + nx * 0.05, y, z + nz * 0.05));
      g.add(solid(new THREE.CylinderGeometry(0.055, 0.055, 0.3, 10), black, x + nx * 0.115, y, z + nz * 0.115));
    };

    // The face with the arch (it looks out of -x). From the ground up: a tan
    // foot, a dark glass door of two leaves in a white frame, a pale tan
    // panel, a darker band, and the arch. White joints fan out round the arch.
    const c = 0.35, aw = 1.26, r = aw / 2, x0 = -half;
    const onArch = (w, h, deep, mat, y, dz = 0) => g.add(solid(new THREE.BoxGeometry(deep, h, w), mat, x0 - deep / 2 + 0.01, y, c + dz));
    onArch(aw, 0.42, 0.08, tan, 0.21);
    onArch(aw - 0.04, 1.46, 0.04, white, 1.15);
    for (const s of [-1, 1]) onArch(aw / 2 - 0.1, 1.34, 0.055, glass, 1.13, s * (aw / 4 - 0.01));
    onArch(aw, 0.3, 0.06, tan, 2.03);
    onArch(aw + 0.02, 0.26, 0.1, tan2, 2.31);
    {
      const s = new THREE.Shape();
      s.moveTo(-r, 0); s.absarc(0, 0, r, Math.PI, 0, true); s.closePath();
      const arch = solid(new THREE.ExtrudeGeometry(s, {depth: 0.06, bevelEnabled: false, curveSegments: 20}), tan, x0 + 0.01, 2.44, c);
      arch.rotation.y = -Math.PI / 2; arch.scale.y = 1.02;
      g.add(arch);
      for (const deg of [22, 52, 90, 128, 158]) {
        const a = deg * DEG, far = r * 1.02 + 0.34;
        const ray = solid(new THREE.BoxGeometry(0.012, 0.055, 0.62), cream, x0 - 0.005, 2.44 + Math.sin(a) * far, c + Math.cos(a) * far);
        ray.rotation.x = -a;   // its long side points out from the arch
        g.add(ray);
      }
    }
    for (const z of [-half + 0.28, c - r - 0.24, c + r + 0.24]) lamp(x0, 1.2, z, -1, 0);

    // The face with the window (it looks out of +z): a wide frame of grey
    // stone from the ground almost to the roof, and in it a tall window in
    // two leaves, four panes across and six up, with white bars.
    const fx = 0.17, fw = 1.64, fh = 3.45, z0 = half;
    g.add(solid(new THREE.BoxGeometry(fw, fh, 0.12), stone, fx, fh / 2, z0 + 0.05));
    g.add(solid(new THREE.BoxGeometry(fw + 0.08, 0.1, 0.16), stone2, fx, fh + 0.02, z0 + 0.06));
    const ww = 0.92, wh = 2.45, wy = 0.14 + wh / 2, wx = fx - 0.04;
    g.add(solid(new THREE.BoxGeometry(ww + 0.12, wh + 0.1, 0.03), white, wx, wy, z0 + 0.12));
    g.add(solid(new THREE.BoxGeometry(ww, wh, 0.02), pane, wx, wy, z0 + 0.14));
    for (const [dx, thick] of [[-ww / 4, 0.03], [0, 0.07], [ww / 4, 0.03]]) g.add(solid(new THREE.BoxGeometry(thick, wh, 0.02), white, wx + dx, wy, z0 + 0.155));
    for (let k = 1; k < 6; k++) g.add(solid(new THREE.BoxGeometry(ww, 0.03, 0.02), white, wx, 0.14 + wh * k / 6, z0 + 0.155));
    lamp(fx - fw / 2 + 0.06, 1.25, z0 + 0.11, 0, 1);
    lamp(fx + fw / 2 + 0.26, 1.25, z0, 0, 1);

    // The paving. A slab: [x0, z0, x1, z1], the height of its top, how thick.
    const slab = ([ax, az, bx, bz], y, thick, mat, grow = 0) => g.add(solid(new THREE.BoxGeometry(bx - ax + grow * 2, thick, bz - az + grow * 2), mat, (ax + bx) / 2, y - thick / 2, (az + bz) / 2));
    // The white terrace off the arch: thick, so its far corners stand out of
    // the slope as white walls. The joints of its slabs.
    const [tx0, tz0, tx1, tz1] = B.terrace;
    slab(B.terrace, 0.035, 0.7, paving);
    for (let x = tx0 + 0.62; x < tx1 - 0.2; x += 0.62) g.add(solid(new THREE.BoxGeometry(0.02, 0.01, tz1 - tz0 - 0.1), joint, x, 0.037, (tz0 + tz1) / 2));
    for (let z = tz0 + 0.92; z < tz1 - 0.3; z += 0.92) g.add(solid(new THREE.BoxGeometry(tx1 - tx0 - 0.1, 0.01, 0.02), joint, (tx0 + tx1) / 2, 0.037, z));
    // Tan tiles before the window, with a white kerb.
    const [ix0, iz0, ix1, iz1] = B.tiles;
    slab(B.tiles, 0.03, 0.4, M('#e3bd8e'));
    for (let x = ix0 + 0.5; x < ix1 - 0.2; x += 0.5) g.add(solid(new THREE.BoxGeometry(0.02, 0.01, iz1 - iz0 - 0.06), M('#cfa677'), x, 0.032, (iz0 + iz1) / 2));
    g.add(solid(new THREE.BoxGeometry(ix1 - ix0 + 0.1, 0.4, 0.1), paving, (ix0 + ix1) / 2 + 0.05, -0.16, iz1 + 0.05), solid(new THREE.BoxGeometry(0.1, 0.4, iz1 - iz0), paving, ix1 + 0.05, -0.16, (iz0 + iz1) / 2));
    // White steps down the hill to the floor. Each is as high as the ground
    // a Smiski walks on there.
    const [sx0, sz0, sx1, sz1] = B.steps, count = 5, run = (sx1 - sx0) / count;
    for (let i = 0; i < count; i++) {
      const x = sx1 - (i + 0.5) * run, top = high(...bandedAt(x, (sz0 + sz1) / 2)) - gy + 0.02;
      g.add(solid(new THREE.BoxGeometry(run + 0.01, 0.8, sz1 - sz0), paving, x, top - 0.4, (sz0 + sz1) / 2));
    }
    // The floor lower on the hill: white, with red bars of many lengths.
    const [qx0, , qx1] = B.floor, fy = B.floorY - gy, red = M('#dc6a70');
    slab(B.floor, fy + 0.03, 0.6, paving, 0.08);
    [[[-1.6, 0.9]], [[-1.1, 1.6]], [[-1.6, -0.4], [0.3, 1.6]], [[-0.9, 1.2]], [[-1.6, 0.3], [0.9, 1.6]], [[-1.3, 1.6]]].forEach((row, i) => {
      const x = qx1 - 0.25 - i * (qx1 - qx0 - 0.5) / 5;
      for (const [a, b] of row) g.add(solid(new THREE.BoxGeometry(0.17, 0.012, b - a), red, x, fy + 0.036, (a + b) / 2));
    });
    // The lounge on the terrace: three low white walls round a fire pit, and two white seats.
    const [lx, lz] = B.lounge;
    for (const [w, d, x, z] of [[1.5, 0.14, 0, -0.72], [1.5, 0.14, 0, 0.72], [0.14, 1.58, 0.72, 0]]) g.add(solid(roundBox(w, 0.34, d, 1, 0.03), paving, lx + x, 0.205, lz + z));
    g.add(solid(roundBox(0.5, 0.26, 0.5, 1, 0.03), paving, lx - 0.1, 0.165, lz), solid(new THREE.BoxGeometry(0.3, 0.02, 0.3), black, lx - 0.1, 0.3, lz));
    for (const z of [-0.45, 0.45]) g.add(solid(roundBox(0.9, 0.2, 0.2, 1, 0.03), paving, lx - 0.05, 0.135, lz + z));
    g.position.set(B.x, gy, B.z); g.rotation.y = B.turn;
    town.add(g);
    patch(B.x, B.z, W + 2.2, W + 2);

    // The two white benches on blue feet. The seat is as high as any bench's.
    for (const [x, z, turn] of B.benches) {
      const bench = new THREE.Group(), navy = M('#234a9f');
      bench.add(solid(roundBox(1.16, 0.1, 0.42, 2, 0.03), white, 0, SEAT - 0.05, 0));
      for (const bx of [-0.38, 0.38]) bench.add(solid(roundBox(0.2, SEAT - 0.1, 0.36, 1, 0.03), navy, bx, (SEAT - 0.1) / 2, 0));
      bench.position.set(x, high(x, z), z); bench.rotation.y = turn;
      town.add(bench);
      patch(x, z, 1.6, 0.9);
    }
    // The pile of rocks before the house: grey and brown stones, the big ones in the middle.
    {
      const [rx, rz] = B.rocks, tones = ['#8f8b86', '#a59d92', '#aa8563', '#c9b59c', '#77736f'];
      for (let i = 0; i < 30; i++) {
        const a = rnd2() * TAU, k = Math.sqrt(rnd2()), x = rx + Math.cos(a) * 1.15 * k, z = rz + Math.sin(a) * 0.5 * k, s = 0.13 + rnd2() * 0.17 * (1.2 - k);
        const rock = solid(new THREE.IcosahedronGeometry(s, 0), M(tones[i % 5]), x, high(x, z) + s * 0.45 + (k < 0.5 ? 0.12 : 0), z);
        rock.scale.y = 0.7; rock.rotation.set(rnd2() * 3, rnd2() * 3, 0);
        town.add(rock);
      }
      patch(rx, rz, 2.8, 1.5);
    }
    // The tall palms: a thin trunk that bends with the wind, and a crown of
    // long leaves all blown one way. Those that grew into the wind lie back
    // over the top.
    const WIND = [0.96, 0.28];   // the way the wind blows on the map: mostly to the right
    for (const [x, z, tall, lean] of B.palms) {
      const p = new THREE.Group(), bark = M('#a58c6e'), leaves = [M('#4f9a52'), M('#6db060')], N = 9;
      let px = 0, py = 0, tilt = 0.04;
      for (let i = 0; i < N; i++) {
        const len = tall / N, piece = solid(new THREE.CylinderGeometry(0.085 - i * 0.004, 0.095 - i * 0.004, len + 0.03, 8), bark, px + Math.sin(tilt) * len / 2, py + Math.cos(tilt) * len / 2, 0);
        piece.rotation.z = -tilt;
        p.add(piece);
        px += Math.sin(tilt) * len; py += Math.cos(tilt) * len; tilt += lean * 0.09;
      }
      for (let i = 0; i < 11; i++) {
        const a = i / 11 * TAU + 0.3, bx = Math.cos(a) + 0.85, bz = Math.sin(a), far = Math.hypot(bx, bz) / 1.85;   // far: near 0 for a leaf blown back over the top, 1 straight down the wind
        const frond = new THREE.Group(), tip = new THREE.Group(), l1 = 0.75 + 0.35 * far, l2 = 0.7 + 0.3 * far;
        const inner = solid(new THREE.SphereGeometry(1, 8, 5), leaves[i % 2], l1 / 2, 0, 0), outer = solid(new THREE.SphereGeometry(1, 8, 5), leaves[i % 2], l2 / 2, 0, 0);
        inner.scale.set(l1 / 2 + 0.05, 0.035, 0.15); outer.scale.set(l2 / 2 + 0.04, 0.03, 0.12);
        tip.add(outer); tip.position.set(l1 - 0.04, 0, 0); tip.rotation.z = -0.75;
        frond.add(inner, tip);
        frond.position.set(px, py, 0); frond.rotation.y = Math.atan2(-bz, bx); frond.rotation.z = Math.cos(a) < 0 ? 0.55 : 0.2;
        p.add(frond);
      }
      for (const [dx, dz] of [[0.1, 0.08], [-0.08, 0.06], [0.02, -0.1]]) p.add(solid(new THREE.SphereGeometry(0.085, 8, 6), M('#7a5a3c'), px + dx, py - 0.12, dz));
      p.position.set(x, high(x, z) - 0.05, z); p.rotation.y = Math.atan2(-WIND[1], WIND[0]) + (lean - 0.35) * 0.9;
      town.add(p);
      patch(x + 0.4, z + 0.3, 1.6, 1.2);
    }
  }

  // ---- the far village: six closed houses with stones to the lane ----
  FAR_HOUSES.forEach((b, i) => {
    building(b, HOUSES.length + i, true);
    const k = HOUSE * b.size, way = Math.cos(b.turn), front = (b.kind === 'cap' ? 0.7 : b.d / 2) * k, dx = (b.kind === 'cap' ? 0 : -0.3) * k * way;
    for (let z = b.z + way * (front + 0.45), n = 0; Math.abs(z - NODES.fv3[1]) > 0.75 && n < 12; z += way * 0.62, n++)
      town.add(solid(new THREE.CylinderGeometry(0.22, 0.25, 0.06, 16), M(pal.stone, {rim: 0}), b.x + dx + (rnd2() - 0.5) * 0.1, 0.03, z));
  });

  // ---- on the two islands: a few trees (Chris: "not too much forest"), bushes, flowers, palms at the sand, a sunshade ----
  const inBanded = (x, z, m) => {
    const dx = x - BANDED.x, dz = z - BANDED.z, lx = dx * Math.cos(BANDED.turn) - dz * Math.sin(BANDED.turn), lz = dx * Math.sin(BANDED.turn) + dz * Math.cos(BANDED.turn), h = BANDED.wide / 2;
    const inside = ([ax, az, bx, bz]) => lx > ax - m && lx < bx + m && lz > az - m && lz < bz + m;
    return inside([-h, -h, h, h]) || inside(BANDED.terrace) || inside(BANDED.tiles) || inside(BANDED.steps) || inside(BANDED.floor)
      || Math.hypot(x - BANDED.rocks[0], z - BANDED.rocks[1]) < 1.4 + m || BANDED.benches.some(b => Math.hypot(x - b[0], z - b[1]) < 0.9 + m) || BANDED.palms.some(p => Math.hypot(x - p[0], z - p[1]) < 0.5 + m);
  };
  const isleFree = (t, x, z, m) => isleOut(t, x, z) < t.grass - 0.05 && !inBanded(x, z, m)
    && !EDGES.some(([a, b]) => offWay(x, z, NODES[a], NODES[b]) < 0.5 + m)
    && !PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < 0.65 + m || offWay(x, z, p.via || p.at, NODES[p.near]) < 0.4 + m)
    && !FAR_HOUSES.some(b => Math.abs(x - b.x) < 1.5 + m && Math.abs(z - b.z) < 1.4 + m)
    && !LAMPS.some(([px, pz]) => Math.hypot(x - px, z - pz) < 0.35 + m) && !FAR_BENCHES.some(b => Math.hypot(x - b[0], z - b[1]) < 0.9 + m);
  const isleSpot = (t, m, far = 1) => {
    for (let tries = 0; tries < 200; tries++) {
      const [x, z] = isleShore(t, rnd2() * TAU, Math.sqrt(rnd2()) * t.grass * far);
      if (isleFree(t, x, z, m)) return [x, z];
    }
    return null;
  };
  for (const t of ISLES) {
    if (t.urban) continue;   // the city's trees and palms stand where its plan puts them
    const dry = t.name === 'key', grown = [];
    for (let i = 0; i < (dry ? 3 : 10); i++) {
      const at = isleSpot(t, 0.9, 0.92);
      if (!at || grown.some(([x, z]) => Math.hypot(at[0] - x, at[1] - z) < 2.4)) continue;
      grown.push(at);
      tree(at[0], at[1], 0.85 + rnd2() * 0.3, dry || i % 3 ? 'round' : i % 2 ? 'pine' : 'apple');
    }
    // Bushes: low and olive on the dry key, round and green in the far village.
    for (let i = 0; i < (dry ? 18 : 12); i++) {
      const at = isleSpot(t, 0.5), s = 0.7 + rnd2() * 0.35;
      if (!at) continue;
      const [x, z] = at, y = high(x, z);
      for (const [dx, dz, r] of [[0, 0, 0.34], [0.3, 0.08, 0.25], [-0.27, 0.05, 0.23]]) {
        const b = solid(new THREE.IcosahedronGeometry(r * s, 2), M(dry ? ['#8faa5a', '#a3b866'][i % 2] : pal.leaf[i % 2]), x + dx * s, y + r * s * (dry ? 0.4 : 0.6), z + dz * s);
        b.scale.y = dry ? 0.6 : 0.8;
        town.add(b);
      }
      patch(x, z, 1.1 * s, 0.9 * s);
    }
    // Flowers, a few of one colour together.
    const stalk = M(pal.leaf[1]);
    for (let i = 0; i < (dry ? 6 : 18); i++) {
      const at = isleSpot(t, 0.3), colour = (dry ? ['#ffd15c', '#ffffff'] : ['#ff8fb3', '#ffd15c', '#ffffff', '#b79cf2', '#ff7d6e'])[i % (dry ? 2 : 5)];
      if (!at) continue;
      for (let k = 0; k < 5; k++) {
        const x = at[0] + (rnd2() - 0.5) * 0.6, z = at[1] + (rnd2() - 0.5) * 0.6, y = high(x, z), tall = 0.14 + rnd2() * 0.08;
        town.add(solid(new THREE.CylinderGeometry(0.012, 0.012, tall, 5), stalk, x, y + tall / 2, z));
        town.add(solid(new THREE.SphereGeometry(0.06, 8, 6), M(colour), x, y + tall, z));
      }
    }
    // Palms where the grass meets the sand, clear of every way, place and deck.
    for (const deg of dry ? [18, 52, 86, 126, 158, 200, 246, 318] : [-128, -86, -52, 20, 64, 150, 200]) {
      const [x, z] = isleShore(t, (deg + rnd2() * 6) * DEG, t.grass + 0.02 + rnd2() * 0.04);
      if (EDGES.some(([p, q]) => offWay(x, z, NODES[p], NODES[q]) < 0.9) || PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < 1.0) || DECKS.some(d => offWay(x, z, d.a, d.b) < 1.6)) continue;
      palm(x, z, 1.0 + rnd2() * 0.4, rnd2() * TAU);
    }
    // One sunshade on its beach.
    const [sx, sz] = isleShore(t, (dry ? 88 : -86) * DEG, 0.965), shade = new THREE.Group(), colour = pal.awnings[dry ? 1 : 0];
    shade.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.75, 8), white, 0, 0.87, 0));
    for (let i = 0; i < 8; i++) shade.add(solid(new THREE.ConeGeometry(1.05, 0.36, 3, 1, true, i * TAU / 8, TAU / 8), M(i % 2 ? pal.trim : colour), 0, 1.78, 0));
    shade.add(solid(new THREE.SphereGeometry(0.06, 10, 8), M(colour), 0, 1.98, 0));
    shade.position.set(sx, high(sx, sz) - 0.05, sz); shade.rotation.z = dry ? 0.08 : -0.07;
    town.add(shade);
    patch(sx + 0.25, sz + 0.2, 2.3, 1.8);
  }

  // ---- the city (plan.js CITY): buildings, its tall tower, the station, the stadium, the harbour, the big wheel, and what stands in its streets ----
  // Chris, 2026-10-09: "another big island the same size as the main one with
  // different urban features". The village has cottages; the city has blocks
  // of flats, offices in glass, a tower you see from every island, a stadium,
  // cranes, a big wheel by the sea, traffic lights and a bus stop.
  const cityWheel = new THREE.Group();   // the big wheel turns, so it is added after the one mesh
  {
    const at = cityAt, FLOOR = 0.95, pane = M('#8fb4cf', {rim: 0}), framed = M('#f3ead8'), grey = M('#9aa0a8'), dark = M('#4d4a52');
    // One building. Its windows go round all four faces, a row on each floor.
    for (const [lx, lz, w, d, floors, kind, colour] of CITY.buildings) {
      const [x, z] = at(lx, lz), g = new THREE.Group(), H = floors * FLOOR + 0.25;
      g.add(solid(roundBox(w, H, d, 2, 0.06), M(colour), 0, H / 2, 0));
      // [the way the face looks, how far out it is, how long it is]
      for (const [spin, out, long] of [[0, d / 2, w], [Math.PI, d / 2, w], [Math.PI / 2, w / 2, d], [-Math.PI / 2, w / 2, d]]) {
        const face = new THREE.Group();
        face.rotation.y = spin;
        g.add(face);
        const shopFront = kind === 'shop' && spin === Math.PI;
        if (kind === 'glass') {
          // Glass all over: a thin upright line every 0.8.
          for (let u = -long / 2 + 0.4; u < long / 2 - 0.2; u += 0.8) face.add(solid(new THREE.BoxGeometry(0.04, H - 0.1, 0.03), M('#e8eef2'), u, H / 2, out + 0.01));
          continue;
        }
        const count = Math.max(1, Math.floor((long - 0.3) / 0.62)), gap = (long - 0.3) / count;
        for (let f = 0; f < floors; f++) {
          if (shopFront && f === 0) continue;   // the shop window is there
          for (let k = 0; k < count; k++) {
            const u = -long / 2 + 0.15 + gap * (k + 0.5), y = 0.25 + f * FLOOR + 0.5;
            if (kind === 'brick') face.add(solid(new THREE.BoxGeometry(0.36, 0.52, 0.04), framed, u, y, out + 0.01), solid(new THREE.BoxGeometry(0.26, 0.42, 0.04), pane, u, y, out + 0.025));
            else face.add(solid(new THREE.BoxGeometry(0.36, 0.44, 0.04), pane, u, y, out + 0.01));
          }
        }
        if (shopFront) {
          // A big window, a door, a striped awning over them, and a sign.
          face.add(solid(new THREE.BoxGeometry(long - 0.7, 0.8, 0.04), pane, -0.15, 0.6, out + 0.01), solid(new THREE.BoxGeometry(0.42, 0.85, 0.05), M(pal.door), long / 2 - 0.4, 0.45, out + 0.01));
          const awning = new THREE.Group();
          awning.position.set(0, 1.18, out); awning.rotation.x = 0.45;
          for (let st = 0; st < 5; st++) awning.add(solid(roundBox((long - 0.1) / 5, 0.035, 0.5, 1, 0.012), M(st % 2 ? pal.trim : pal.awnings[Math.round(-lx / 1.9) % 4]), (st - 2) * (long - 0.1) / 5, 0, 0.25));
          face.add(awning);
          face.add(solid(roundBox(long * 0.6, 0.24, 0.05, 1, 0.02), M(pal.trim), 0, 1.62, out + 0.02));
        }
      }
      // The roof: a rim, and on a block of flats a water tank on legs.
      if (kind === 'glass') {
        for (let f = 1; f < floors; f++) g.add(solid(new THREE.BoxGeometry(w + 0.03, 0.05, d + 0.03), M('#e8eef2'), 0, 0.25 + f * FLOOR, 0));
        g.add(solid(roundBox(w - 0.5, 0.5, d - 0.5, 1, 0.05), grey, 0, H + 0.25, 0));
        if (floors > 15) g.add(solid(new THREE.CylinderGeometry(0.03, 0.05, 2.2, 6), grey, 0, H + 1.6, 0), solid(new THREE.SphereGeometry(0.08, 8, 6), M('#ff6f61'), 0, H + 2.7, 0));
      } else {
        g.add(solid(roundBox(w + 0.06, 0.12, d + 0.06, 1, 0.04), M(kind === 'brick' ? '#a8573f' : pal.trim), 0, H + 0.02, 0));
        if (kind === 'flats') {
          g.add(solid(new THREE.CylinderGeometry(0.3, 0.3, 0.5, 14), M('#b98a5e'), w * 0.2, H + 0.6, -d * 0.2), solid(new THREE.ConeGeometry(0.34, 0.22, 14), M(pal.roofs[2]), w * 0.2, H + 0.96, -d * 0.2));
          for (const [px, pz] of [[-0.18, -0.18], [0.18, -0.18], [-0.18, 0.18], [0.18, 0.18]]) g.add(solid(new THREE.CylinderGeometry(0.025, 0.025, 0.3, 5), dark, w * 0.2 + px, H + 0.2, -d * 0.2 + pz));
        } else if (kind === 'brick') g.add(solid(roundBox(0.6, 0.35, 0.5, 1, 0.04), grey, -w * 0.22, H + 0.25, d * 0.15));
      }
      g.position.set(x, high(x, z), z);
      town.add(g);
      patch(x, z, w + 1.4, d + 1.2);
    }

    // The tall tower in the plaza: a white shaft that narrows, a round deck of
    // glass near the top, and a mast with a red light. Every island sees it.
    {
      const [x, z] = at(...CITY.tower), y = high(x, z), white = M('#f4f1ea'), blueGlass = M('#6ea6d8', {rim: 0});
      town.add(solid(new THREE.CylinderGeometry(1.25, 1.35, 0.4, 32), M('#e2d8c4'), x, y + 0.2, z));
      town.add(solid(new THREE.CylinderGeometry(0.42, 0.95, 14.5, 24), white, x, y + 7.6, z));
      for (const k of [0.25, 0.5, 0.75]) town.add(solid(new THREE.CylinderGeometry(0.95 - 0.53 * k + 0.04, 0.95 - 0.53 * k + 0.04, 0.12, 24), M('#e4572e'), x, y + 0.35 + 14.5 * k, z));
      town.add(solid(new THREE.CylinderGeometry(1.45, 1.1, 0.3, 32), white, x, y + 14.7, z));
      town.add(solid(new THREE.CylinderGeometry(1.42, 1.42, 1.0, 32), blueGlass, x, y + 15.35, z));
      town.add(solid(new THREE.CylinderGeometry(1.0, 1.5, 0.45, 32), white, x, y + 16.05, z));
      town.add(solid(new THREE.CylinderGeometry(0.3, 0.4, 2.4, 16), white, x, y + 17.5, z));
      town.add(solid(new THREE.CylinderGeometry(0.04, 0.08, 3.2, 8), grey, x, y + 20.3, z));
      const tip = solid(new THREE.SphereGeometry(0.12, 10, 8), M('#ff6f61'), x, y + 22, z);
      tip.layers.set(GLOW);
      town.add(tip);
      patch(x, z, 3.2, 3.2);
    }

    // The station hall: cream walls, a round roof, tall windows, and a clock tower over the square.
    {
      const [hx, hz, w, d] = CITY.hall, [x, z] = at(hx, hz), y = high(x, z), g = new THREE.Group(), cream = M('#f6ead8');
      g.add(solid(roundBox(w, 2.3, d, 2, 0.08), cream, 0, 1.15, 0));
      const roof = solid(new THREE.CylinderGeometry(d / 2 + 0.1, d / 2 + 0.1, w + 0.1, 24, 1, false, 0, Math.PI), M('#7f97c6'), 0, 2.3, 0);
      roof.rotation.z = Math.PI / 2;   // its long side along the hall, its round side up
      g.add(roof);
      for (const side of [-1, 1]) for (let k = 0; k < 4; k++) g.add(solid(roundBox(0.5, 1.4, 0.05, 1, 0.02), pane, -w / 2 + 0.75 + k * (w - 1.5) / 3, 1.0, side * (d / 2 + 0.01)));
      // The clock tower at its left end, its clock to the square.
      g.add(solid(roundBox(1.0, 4.6, 1.0, 2, 0.06), cream, -w / 2 + 0.2, 2.3, 0), solid(new THREE.ConeGeometry(0.8, 0.9, 4), M('#7f97c6'), -w / 2 + 0.2, 5.05, 0));
      for (const [face, sx] of [[-Math.PI / 2, -1], [0, 0], [Math.PI, 0]]) {
        const clock = new THREE.Group();
        clock.position.set(-w / 2 + 0.2, 3.9, 0); clock.rotation.y = face;
        clock.add(solid(new THREE.CylinderGeometry(0.36, 0.36, 0.05, 24), M('#fffaf0'), 0, 0, 0.51), solid(new THREE.BoxGeometry(0.04, 0.26, 0.02), dark, 0, 0.1, 0.54), solid(new THREE.BoxGeometry(0.2, 0.035, 0.02), dark, 0.08, 0, 0.54));
        clock.children[0].rotation.x = Math.PI / 2;
        g.add(clock);
      }
      g.position.set(x, y, z);
      town.add(g);
      patch(x, z, w + 1.2, d + 1.2);
    }

    // The stadium: stands of three steps round an oval, a white wall round
    // them, an open gate towards the avenue, and four tall lights.
    {
      const [sx, sz, rx, rz] = CITY.stadium, [cx, cz] = at(sx, sz), y = high(cx, cz), N = 36, seats = [M('#2a6bd6'), M('#f4f1ea'), M('#e4572e')];
      const ring = (a, k) => [cx + Math.cos(a) * rx * k, cz + Math.sin(a) * rz * k];
      for (let i = 0; i < N; i++) {
        const a = (i + 0.5) / N * TAU;
        if (Math.cos(a) < -0.93) continue;   // the gate, towards the avenue
        for (let k = 0; k < 3; k++) {
          const k0 = 0.68 + k * 0.1, k1 = k0 + 0.1, [x0, z0] = ring(a, (k0 + k1) / 2), [ax, az] = ring(a - TAU / N / 2, k1), [bx, bz] = ring(a + TAU / N / 2, k1);
          const long = Math.hypot(bx - ax, bz - az) + 0.05, deep = Math.hypot(...[0, 1].map(j => ring(a, k1)[j] - ring(a, k0)[j])) + 0.02;
          const step = solid(new THREE.BoxGeometry(long, 0.35 * (k + 1), deep), seats[(k + (i % 3 === 0 ? 1 : 0)) % 3], x0, y + 0.175 * (k + 1), z0);
          step.rotation.y = Math.atan2(bx - ax, bz - az) - Math.PI / 2;
          town.add(step);
        }
        const [wx, wz] = ring(a, 0.99), [ax, az] = ring(a - TAU / N / 2, 0.99), [bx, bz] = ring(a + TAU / N / 2, 0.99);
        const wall = solid(new THREE.BoxGeometry(Math.hypot(bx - ax, bz - az) + 0.05, 1.5, 0.12), M('#f4f1ea'), wx, y + 0.75, wz);
        wall.rotation.y = Math.atan2(bx - ax, bz - az) - Math.PI / 2;
        town.add(wall);
      }
      for (const a of [0.6, 2.54, 3.74, 5.68]) {
        const [x, z] = ring(a, 1.04);
        town.add(solid(new THREE.CylinderGeometry(0.07, 0.1, 5.2, 8), grey, x, y + 2.6, z));
        const lamp = solid(roundBox(0.9, 0.5, 0.12, 1, 0.03), M(pal.lamp[1]), x, y + 5.3, z);
        lamp.rotation.y = Math.atan2(cx - x, cz - z); lamp.layers.set(GLOW);
        town.add(lamp);
      }
      patch(cx, cz, rx * 2.3, rz * 2.3);
    }

    // The harbour: containers in stacks, and a crane whose arm reaches out over the water.
    {
      const [x0, z0] = at(CITY.yard[0], CITY.yard[1]), [x1, z1] = at(CITY.yard[2], CITY.yard[3]), y = high((x0 + x1) / 2, (z0 + z1) / 2);
      const boxes = ['#e4572e', '#2a6bd6', '#ecc93e', '#5fa8a0', '#e58aa3', '#7f97c6'];
      let n = 0;
      for (const [x, z, tall] of [[x0 + 1.4, z0 + 0.9, 3], [x0 + 1.4, z0 + 2.1, 2], [x0 + 1.4, z0 + 3.3, 1], [x0 + 3.9, z0 + 0.9, 2], [x0 + 3.9, z0 + 2.1, 3], [x0 + 3.9, z0 + 3.3, 2]])
        for (let k = 0; k < tall; k++) {
          const c = M(boxes[n++ % boxes.length]);
          town.add(solid(roundBox(2.3, 0.92, 1.0, 1, 0.03), c, x, y + 0.46 + k * 0.94, z));
          for (const u of [-0.8, -0.4, 0, 0.4, 0.8]) town.add(solid(new THREE.BoxGeometry(0.05, 0.8, 1.02), c, x + u, y + 0.46 + k * 0.94, z));   // its ribs
        }
      const [cx, cz] = at(...CITY.crane), crane = M('#ecc93e'), legs = [[-1.3, -1.1], [1.3, -1.1], [-1.3, 1.1], [1.3, 1.1]];
      for (const [dx, dz] of legs) town.add(solid(new THREE.BoxGeometry(0.18, 6.2, 0.18), crane, cx + dx, y + 3.1, cz + dz));
      for (const dz of [-1.1, 1.1]) town.add(solid(new THREE.BoxGeometry(2.8, 0.22, 0.2), crane, cx, y + 6.1, cz + dz), solid(new THREE.BoxGeometry(2.8, 0.15, 0.15), crane, cx, y + 2.6, cz + dz));
      // The arm: out over the water at the back, and a little way over the yard.
      for (const dx of [-0.45, 0.45]) town.add(solid(new THREE.BoxGeometry(0.16, 0.3, 11.5), crane, cx + dx, y + 6.4, cz - 3.4));
      town.add(solid(roundBox(1.0, 0.7, 0.9, 1, 0.05), M('#e4572e'), cx, y + 6.0, cz + 0.2), solid(new THREE.BoxGeometry(0.02, 3.2, 0.02), dark, cx, y + 4.7, cz - 6.6), solid(roundBox(0.5, 0.25, 0.3, 1, 0.03), M('#e4572e'), cx, y + 3.0, cz - 6.6));
      patch((x0 + x1) / 2, (z0 + z1) / 2, x1 - x0 + 1, z1 - z0 + 1);
    }

    // The big wheel by the sea: two legs here (still), the wheel itself after the one mesh.
    {
      const [x, z] = at(...CITY.wheel), y = high(x, z), white = M('#f4f1ea');
      for (const side of [-1, 1]) for (const lean of [-1, 1]) {
        const leg = solid(new THREE.BoxGeometry(0.14, 5.8, 0.14), white, x + lean * 1.35, y + 2.7, z + side * 0.6);
        leg.rotation.z = lean * 0.26;
        town.add(leg);
      }
      town.add(solid(new THREE.CylinderGeometry(0.12, 0.12, 1.5, 10), grey, x, y + 5.4, z), solid(roundBox(3.4, 0.25, 1.6, 1, 0.05), M('#e2d8c4'), x, y + 0.12, z));
      town.add(solid(roundBox(0.9, 0.9, 0.7, 1, 0.05), M('#e4572e'), x + 1.9, y + 0.45, z - 1.15));   // the ticket booth, clear of the cabins
      patch(x, z, 4, 2);
      cityWheel.position.set(x, y + 5.4, z);
    }

    // The bus stop on the landing: a glass back, a roof, a bench, and a round sign.
    {
      const [x, z] = at(...CITY.stop), y = high(x, z);
      town.add(solid(new THREE.BoxGeometry(1.6, 1.2, 0.04), M('#bcd9ea', {rim: 0}), x, y + 0.85, z - 0.28), solid(roundBox(1.75, 0.08, 0.7, 1, 0.03), M('#2a6bd6'), x, y + 1.5, z));
      for (const dx of [-0.75, 0.75]) town.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.5, 8), grey, x + dx, y + 0.75, z + 0.25));
      town.add(solid(roundBox(1.2, 0.07, 0.3, 1, 0.02), M(pal.wood), x, y + SEAT, z - 0.1));
      town.add(solid(new THREE.CylinderGeometry(0.03, 0.03, 1.9, 8), grey, x + 1.15, y + 0.95, z + 0.3), solid(new THREE.CylinderGeometry(0.2, 0.2, 0.05, 20), M('#2a6bd6'), x + 1.15, y + 1.85, z + 0.3));
      town.children[town.children.length - 1].rotation.x = Math.PI / 2;
      patch(x, z, 2.1, 1.1);
    }

    // Café tables between the street and the walk by the sea: a parasol over each.
    CITY.cafe.forEach(([lx, lz], i) => {
      const [x, z] = at(lx, lz), y = high(x, z), colour = pal.awnings[(i + 1) % 4];
      town.add(solid(new THREE.CylinderGeometry(0.32, 0.32, 0.04, 18), M(pal.trim), x, y + 0.5, z), solid(new THREE.CylinderGeometry(0.03, 0.05, 0.5, 8), grey, x, y + 0.25, z));
      for (const side of [-1, 1]) town.add(solid(roundBox(0.24, 0.32, 0.24, 1, 0.03), M(pal.wood), x + side * 0.42, y + 0.16, z));
      town.add(solid(new THREE.CylinderGeometry(0.02, 0.02, 1.7, 6), M(pal.trim), x, y + 0.85, z));
      for (let k = 0; k < 8; k++) town.add(solid(new THREE.ConeGeometry(0.75, 0.26, 3, 1, true, k * TAU / 8, TAU / 8), M(k % 2 ? pal.trim : colour), x, y + 1.72, z));
      patch(x, z, 1.4, 1.2);
    });

    // Traffic lights at the avenue's two busy crossings: a pole, a dark box, and its three lamps.
    for (const [lx, lz, turn] of [[-8.9, -1.12, 0], [-7.1, 1.12, Math.PI], [-0.9, -1.12, 0], [0.9, 1.12, Math.PI]]) {
      const [x, z] = at(lx, lz), y = high(x, z), box = new THREE.Group();
      town.add(solid(new THREE.CylinderGeometry(0.035, 0.045, 1.9, 8), dark, x, y + 0.95, z));
      box.add(solid(roundBox(0.18, 0.5, 0.14, 1, 0.03), dark, 0, 0, 0));
      [['#ff5a4e', 0.15], ['#ffc94a', 0], ['#59d36a', -0.15]].forEach(([c, dy], k) => { const bulb = solid(new THREE.SphereGeometry(0.045, 8, 6), M(k === 2 ? c : '#5a5560'), 0, dy, 0.07); if (k === 2) bulb.layers.set(GLOW); box.add(bulb); });
      box.position.set(x, y + 1.75, z); box.rotation.y = turn;
      town.add(box);
    }

    // Trees: in the park, round the plaza in planters, on the landing; palms along the walk by the sea.
    for (const [lx, lz, s] of [[1.0, 5.6, 0.95], [6.6, 1.2, 0.85], [3.4, 1.2, 0.75], [1.2, 2.4, 0.8]]) {
      const [x, z] = at(lx, lz);
      tree(x, z, s, 'round');
    }
    for (const [lx, lz] of [[6.9, -5.7], [-21.5, -3.4], [-23.0, 3.2], [-19.0, 3.4], [-3.0, -11.8]]) {
      const [x, z] = at(lx, lz), y = high(x, z);
      town.add(solid(new THREE.CylinderGeometry(0.42, 0.38, 0.32, 16), M('#d9d2c2'), x, y + 0.16, z));
      tree(x, z, 0.8, 'round');
    }
    for (let lx = -16.6; lx < 12.5; lx += 3.6) {
      const [x, z] = at(lx, 12.6);
      if (CITY_BENCHES.some(([bx, bz]) => Math.hypot(bx - x, bz - z) < 1.0) || Math.abs(lx - CITY.wheel[0]) < 2.4 || EDGES.some(([p, q]) => offWay(x, z, NODES[p], NODES[q]) < 0.9)) continue;
      palm(x, z, 1.15, lx * 1.7);
    }
    // Two sunshades on the city's beach.
    for (const [deg, colour] of [[92, 2], [72, 3]]) {
      const [x, z] = isleShore(ISLES.find(t => t.urban), deg * DEG, 0.99), shade = new THREE.Group();
      shade.add(solid(new THREE.CylinderGeometry(0.035, 0.035, 1.75, 8), M(pal.trim), 0, 0.87, 0));
      for (let i = 0; i < 8; i++) shade.add(solid(new THREE.ConeGeometry(1.05, 0.36, 3, 1, true, i * TAU / 8, TAU / 8), M(i % 2 ? pal.trim : pal.awnings[colour]), 0, 1.78, 0));
      shade.position.set(x, high(x, z) - 0.05, z); shade.rotation.z = 0.06;
      town.add(shade);
      patch(x + 0.25, z + 0.2, 2.3, 1.8);
    }
    // A row of trees on the green edge all round, clear of every way, building and place.
    {
      const t = ISLES.find(i => i.urban);
      for (let deg = 0; deg < 360; deg += 12) {
        const [x, z] = isleShore(t, deg * DEG, 0.872);
        if (EDGES.some(([p, q]) => offWay(x, z, NODES[p], NODES[q]) < 1.3) || CITY_BLOCKS.some(([x0, z0, x1, z1]) => x > x0 - 1 && x < x1 + 1 && z > z0 - 1 && z < z1 + 1)
          || PLACES.some(p => Math.hypot(x - p.at[0], z - p.at[1]) < 1.2) || LAMPS.some(([lx, lz]) => Math.hypot(x - lx, z - lz) < 1.0) || DECKS.some(d => offWay(x, z, d.a, d.b) < 1.8)) continue;
        tree(x, z, 0.75 + (deg % 5) * 0.04, deg % 36 ? 'round' : 'pine');
      }
    }
    // A red sculpture in the park.
    {
      const [x, z] = at(6.2, 3.0), y = high(x, z), arch = solid(new THREE.TorusGeometry(0.55, 0.11, 10, 28), M('#e4572e'), x, y + 0.95, z);
      arch.rotation.y = 0.6;
      town.add(solid(roundBox(0.7, 0.3, 0.5, 1, 0.04), M('#e2d8c4'), x, y + 0.15, z), arch);
      patch(x, z, 1.0, 0.8);
    }
  }

  // Every still shape becomes one mesh. After this, only things that are not
  // plain painted shapes are added.
  fuse(town);

  // ---- the ground ----
  // The low ground, the soft hills, the beaches and the cliffs: rings of
  // points from the middle out, each at its height. The rings are close
  // together near the edge. Then the flat top of each step of the high
  // ground. All of it is one mesh, coloured by the picture of the ground.
  const ks = [];
  for (let k = 0; k < 0.6; k += 0.0125) ks.push(k);
  for (let k = 0.6; k < 1.27; k += 0.008) ks.push(k);
  // Near the edge the rings bend with the shore: one ring lies on the grass's
  // edge and one on the water's at every angle, and the rest share out the
  // room between. So the drop to the sea always runs along the rings, and
  // where the quay meets the cliff its top edge is one smooth line, not a row
  // of teeth across the mesh.
  const G = 0.856, W = 1.048, FAR = ks[ks.length - 1];
  const bend = (k, c) => k <= 0.6 ? k : k <= G ? 0.6 + (k - 0.6) * (c.grass - 0.6) / (G - 0.6)
    : k <= W ? c.grass + (k - G) * (c.water - c.grass) / (W - G) : c.water + (k - W) * (FAR - c.water) / (FAR - W);
  const N = 560, at = [], uv = [], faces = [];
  for (const k of ks) for (let i = 0; i < N; i++) {
    const a = i / N * TAU, [x, z] = shore(a, bend(k, coast(a > Math.PI ? a - TAU : a)));
    at.push(x, soil(x, z), z);
    uv.push(...mapAt(x, z));
  }
  for (let r = 0; r < ks.length - 1; r++) for (let i = 0; i < N; i++) {
    const a = r * N + i, b = r * N + (i + 1) % N;
    faces.push(a, b, a + N, b, b + N, a + N);
  }
  for (const t of byHeight) {
    const pts = rim(t, 360), first = at.length / 3;
    for (const [x, z] of pts) { at.push(x, t.y, z); uv.push(...mapAt(x, z)); }
    for (const [a, b, c] of THREE.ShapeUtils.triangulateShape(pts.map(([x, z]) => new THREE.Vector2(x, z)), [])) {
      // Each face must look up.
      const up = (pts[b][1] - pts[a][1]) * (pts[c][0] - pts[a][0]) - (pts[b][0] - pts[a][0]) * (pts[c][1] - pts[a][1]);
      faces.push(first + a, first + (up > 0 ? b : c), first + (up > 0 ? c : b));
    }
  }
  const land = new THREE.BufferGeometry();
  land.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
  land.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  land.setIndex(faces);
  land.computeVertexNormals();
  const ground = new THREE.Mesh(land, paintMap(groundMap(pal, patches, map, trees)));
  ground.frustumCulled = false;
  town.add(ground);

  // ---- the ground of each more island: rings from its middle out, coloured by its own picture ----
  for (const t of ISLES) {
    const ks = [], box = isleBox(t), N = 220, at = [], uv = [], faces = [];
    for (let k = 0; k < 1.36; k += 0.015) ks.push(k);
    for (const k of ks) for (let i = 0; i < N; i++) {
      const [x, z] = isleShore(t, i / N * TAU, k);
      at.push(x, isleSoil(t, x, z), z);
      uv.push((x - box.x0) / (box.x1 - box.x0), 1 - (z - box.z0) / (box.z1 - box.z0));
    }
    for (let r = 0; r < ks.length - 1; r++) for (let i = 0; i < N; i++) {
      const a = r * N + i, b = r * N + (i + 1) % N;
      faces.push(a, b, a + N, b, b + N, a + N);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(at, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    geo.setIndex(faces);
    geo.computeVertexNormals();
    const isle = new THREE.Mesh(geo, paintMap(isleMap(pal, t, patches, Math.round(map * (t.urban ? 0.75 : 0.4)), trees)));   // the city's streets need a sharper picture
    isle.frustumCulled = false;
    town.add(isle);
  }

  // ---- the train: an engine and two open cars (plan.js TRAIN). It runs, so it is not part of the one mesh. ----
  const train = new THREE.Group();
  train.userData.alone = true;
  train.name = 'train';
  {
    const dark = M('#4d4a52'), red = M('#e4572e'), gold = M('#ecc93e'), L = TRAIN.long - 0.12;
    // The wheels stand on the rails, whose tops are 0.07 over the line's deck.
    const wheels = (g, zs) => {
      for (const z of zs) for (const x of [-0.4, 0.4]) {
        const w = solid(new THREE.CylinderGeometry(0.115, 0.115, 0.09, 16), dark, x, 0.185, z);
        w.rotation.z = Math.PI / 2;
        g.add(w);
      }
    };
    const engine = new THREE.Group();
    engine.add(solid(roundBox(0.9, 0.12, L, 1, 0.03), dark, 0, 0.36, 0));
    const boiler = solid(new THREE.CylinderGeometry(0.34, 0.34, 1.2, 24), red, 0, 0.76, 0.42);
    boiler.rotation.x = Math.PI / 2;
    const nose = solid(new THREE.SphereGeometry(0.34, 20, 12, 0, TAU, 0, Math.PI / 2), M('#f6ead8'), 0, 0.76, 1.02);
    nose.rotation.x = Math.PI / 2; nose.scale.y = 0.35;
    engine.add(boiler, nose);
    engine.add(solid(roundBox(0.92, 0.95, 0.82, 3, 0.1), red, 0, 0.9, -0.66), solid(roundBox(1.04, 0.1, 1.0, 2, 0.04), gold, 0, 1.42, -0.66));   // the cab and its roof
    for (const x of [-0.465, 0.465]) engine.add(solid(roundBox(0.02, 0.32, 0.42, 1, 0.008), M(pal.pane), x, 1.07, -0.66));
    engine.add(solid(roundBox(0.5, 0.2, 0.02, 1, 0.008), M(pal.pane), 0, 1.22, -0.245));
    engine.add(solid(new THREE.CylinderGeometry(0.13, 0.09, 0.42, 14), dark, 0, 1.28, 0.78), solid(new THREE.CylinderGeometry(0.16, 0.16, 0.06, 14), gold, 0, 1.5, 0.78));   // the chimney
    engine.add(solid(new THREE.SphereGeometry(0.13, 14, 10), gold, 0, 1.12, 0.3));
    engine.add(solid(roundBox(0.9, 0.16, 0.12, 1, 0.03), gold, 0, 0.3, L / 2 + 0.02));
    const light = solid(new THREE.SphereGeometry(0.08, 12, 8), M(pal.lamp[1]), 0, 0.76, 1.15);
    light.layers.set(GLOW);   // bright over the night's tint
    engine.add(light);
    wheels(engine, [-0.75, 0, 0.75]);
    // An open car: a wooden floor at the height of a platform, low walls, and
    // two benches across it. A rider sits SEAT over the floor (plan.js seatAt).
    const car = colour => {
      const g = new THREE.Group(), body = M(colour), seat = M(pal.wood2);
      g.add(solid(roundBox(0.96, 0.1, L, 1, 0.03), M(pal.wood), 0, TRAIN.floor - 0.05, 0));
      for (const x of [-0.465, 0.465]) g.add(solid(roundBox(0.07, 0.36, L, 1, 0.03), body, x, TRAIN.floor + 0.18, 0), solid(roundBox(0.09, 0.05, L + 0.02, 1, 0.02), white, x, TRAIN.floor + 0.38, 0));
      for (const z of [-L / 2 + 0.035, L / 2 - 0.035]) g.add(solid(roundBox(0.96, 0.36, 0.07, 1, 0.03), body, 0, TRAIN.floor + 0.18, z));
      for (const z of [...new Set(TRAIN.seats.map(s => s[1]))]) {
        g.add(solid(roundBox(0.82, 0.06, 0.3, 1, 0.02), seat, 0, TRAIN.floor + SEAT - 0.03, z - 0.02));
        g.add(solid(new THREE.BoxGeometry(0.7, SEAT - 0.06, 0.06), seat, 0, TRAIN.floor + (SEAT - 0.06) / 2, z - 0.1));
      }
      g.add(solid(new THREE.BoxGeometry(0.1, 0.06, TRAIN.gap - L + 0.12), dark, 0, 0.3, L / 2 + (TRAIN.gap - L) / 2));   // the hook to the one in front
      wheels(g, [-0.7, 0.7]);
      return g;
    };
    for (const part of [engine, car('#ecc93e'), car('#5fa8a0')]) { fuse(part); train.add(part); }
  }
  town.add(train);
  // Put the train where the engine is `s` units along the line (life.js `train.s`).
  town.userData.train = s => train.children.forEach((part, k) => {
    const [x, z, turn] = railAt(s - TRAIN.gap * k);
    part.position.set(x, RAILWAY.y, z); part.rotation.y = turn;
  });
  town.userData.train(STATIONS[0].s);

  // The city's big wheel: two white rims with spokes, and twelve cabins that
  // stay upright as it turns (once in two minutes).
  {
    const white = M('#f4f1ea'), R = 4.2, rim = new THREE.Group(), colours = ['#e4572e', '#2a6bd6', '#ecc93e', '#5fa8a0', '#e58aa3', '#a985b8'];
    for (const side of [-0.42, 0.42]) rim.add(solid(new THREE.TorusGeometry(R, 0.07, 8, 64), white, 0, 0, side));
    for (let i = 0; i < 16; i++) for (const side of [-0.42, 0.42]) {
      const a = i / 16 * TAU, spoke = solid(new THREE.BoxGeometry(0.04, R, 0.04), white, Math.cos(a) * R / 2, Math.sin(a) * R / 2, side);
      spoke.rotation.z = a - Math.PI / 2;
      rim.add(spoke);
    }
    const hub = solid(new THREE.CylinderGeometry(0.25, 0.25, 1.0, 16), M('#e4572e'));
    hub.rotation.x = Math.PI / 2;
    rim.add(hub);
    fuse(rim);
    cityWheel.add(rim);
    const cabins = colours.concat(colours).map((c, i) => {
      const cabin = new THREE.Group();
      cabin.add(solid(roundBox(0.62, 0.5, 0.6, 2, 0.12), M(c), 0, -0.45, 0), solid(roundBox(0.66, 0.06, 0.64, 1, 0.03), M(pal.trim), 0, -0.17, 0), solid(new THREE.CylinderGeometry(0.02, 0.02, 0.3, 5), M('#9aa0a8'), 0, -0.05, 0));
      fuse(cabin);
      cabin.userData.a = i / 12 * TAU;
      cityWheel.add(cabin);
      return cabin;
    });
    cityWheel.userData = {alone: true, rim, cabins};
    town.add(cityWheel);
  }

  // ---- the sky, the sea, and the clouds far out over it ----
  const heaven = makeSky(pal), sea = makeSea(pal);
  town.add(heaven, sea);
  // The camera looks down, so the sky it sees is the far sea, faded away. The
  // clouds stand out there, far behind the island and low, and the ring of
  // them turns slowly. No pen line: they stay soft and far.
  const sky = new THREE.Group();
  if (clouds) {
    const white = paint(pal.cloud, {shade: pal.cloudShade, rim: 0.7});
    for (let i = 0; i < 30; i++) {
      const a = (i / 30 + rnd() * 0.02) * TAU, far = 96 + rnd() * 30, cloud = new THREE.Group();
      for (const [dx, dy, dz, r] of [[0, 0, 0, 1], [1.05, -0.14, 0.1, 0.72], [-1.0, -0.16, 0.05, 0.66], [0.45, 0.08, -0.5, 0.7], [-0.45, -0.06, 0.5, 0.6], [1.75, -0.24, 0.2, 0.42], [-1.65, -0.26, 0.15, 0.4]]) {
        const puff = solid(new THREE.SphereGeometry(r, 20, 12), white, dx, dy, dz);
        puff.scale.y = 0.6;
        puff.layers.set(1);
        cloud.add(puff);
      }
      // Just over the sea, never under it: past the haze the sea is faded, so a
      // cloud there sits in the sky from every height of the camera. Under the
      // sea a low camera (the game camera, a hand that tilts it up) saw none.
      cloud.position.set(Math.cos(a) * far, SEA + 2 + rnd() * 4, Math.sin(a) * far);
      cloud.rotation.y = -a + Math.PI / 2;   // its long side faces the island
      cloud.scale.setScalar(4.6 + rnd() * 4.2);
      sky.add(cloud);
      fuse(cloud);
    }
  }
  // The ring turns round the middle of all the islands, not the town's
  // island: round the town, the city's side of it lay inside the sea that
  // is not yet faded, under the water, and that side had no clouds.
  sky.position.set(MIDDLE[0], 0, MIDDLE[1]);
  town.add(sky);

  // ---- the lights of the night (D002b) ----
  // A soft glow round each lamp and the lighthouse's lantern, and the beam:
  // two long pale fans that turn round the lantern. All of them are on the
  // GLOW layer (ink.js), so they are drawn over the night's tint, and all are
  // hidden by day, so they cost nothing then.
  const night = new THREE.Group();
  night.visible = false;
  {
    const c = document.createElement('canvas');
    c.width = c.height = 64;
    const g = c.getContext('2d'), r = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    r.addColorStop(0, 'rgba(255,236,170,0.9)'); r.addColorStop(0.35, 'rgba(255,214,130,0.35)'); r.addColorStop(1, 'rgba(255,200,110,0)');
    g.fillStyle = r; g.fillRect(0, 0, 64, 64);
    const halo = new THREE.SpriteMaterial({map: new THREE.CanvasTexture(c), blending: THREE.AdditiveBlending, depthWrite: false, transparent: true});
    const glow = (x, y, z, s) => { const h = new THREE.Sprite(halo); h.position.set(x, y, z); h.scale.setScalar(s); h.layers.set(GLOW); night.add(h); };
    for (const [x, z] of LAMPS) glow(x, high(x, z) + 1.63, z, 1.1);
    const [lx, lz] = LIGHT, ly = high(lx, lz) + 4.55;
    glow(lx, ly, lz, 2.6);
    const beam = new THREE.Group();
    beam.position.set(lx, ly, lz);
    const fan = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
      uniforms: {uK: {value: 0}},
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      // Bright at the lantern, gone at the far end, soft at the sides.
      fragmentShader: 'uniform float uK; varying vec2 vUv; void main() { float a = (1.0 - vUv.x) * (1.0 - abs(vUv.y * 2.0 - 1.0)); gl_FragColor = vec4(vec3(1.0, 0.92, 0.7) * a * a * 0.85 * uK, 1.0); }',
    });
    // A flat fan, 26 long and 6 wide at its far end. Each way has two, one
    // level and one standing, so the beam reads from the side and from above.
    const shape = new THREE.BufferGeometry();
    shape.setAttribute('position', new THREE.Float32BufferAttribute([0.3, 0, -0.15, 26, 0, -3, 26, 0, 3, 0.3, 0, 0.15], 3));
    shape.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
    shape.setIndex([0, 1, 2, 0, 2, 3]);
    for (const turn of [0, Math.PI]) for (const stand of [0, Math.PI / 2]) {
      const m = new THREE.Mesh(shape, fan);
      m.rotation.set(stand, turn, 0, 'YXZ'); m.layers.set(GLOW); m.frustumCulled = false;
      beam.add(m);
    }
    night.add(beam);
    night.userData = {beam, fan};
  }
  town.add(night);
  // The new arrival's box (T027e): a gift with a red ribbon and a bow on the
  // right beach, near the water. It is not fused, so it can hide, and it is
  // hidden until the TV message says `arrival`.
  const gift = new THREE.Group();
  {
    const [x, z] = sand(40, 0.95), red = M('#ff6f61');
    gift.add(solid(roundBox(0.56, 0.46, 0.56, 1, 0.03), M('#f7f0de'), 0, 0.23, 0));
    gift.add(solid(new THREE.BoxGeometry(0.12, 0.47, 0.575), red, 0, 0.23, 0), solid(new THREE.BoxGeometry(0.575, 0.47, 0.12), red, 0, 0.23, 0));
    for (const s of [-1, 1]) { const loop = solid(new THREE.SphereGeometry(0.11, 12, 8), red, s * 0.1, 0.5, 0); loop.scale.set(1, 0.6, 0.6); gift.add(loop); }
    gift.position.set(x, high(x, z), z);
    gift.rotation.y = 0.6;
    gift.scale.setScalar(2);   // twice a Smiski's height, so it reads from the couch
  }
  gift.visible = false;
  town.add(gift);
  town.userData.arrival = on => { gift.visible = !!on; };
  // How lit the night is, 0 by day and 1 at night, and the time in seconds
  // (the beam turns once in 8 seconds).
  town.userData.lights = (k, t) => {
    night.visible = k > 0.02;
    if (!night.visible) return;
    night.userData.fan.uniforms.uK.value = k;
    night.userData.beam.rotation.y = -t * Math.PI / 4;
  };
  // A house in the way of the close camera fades (F015b): `way` lists the
  // houses (indexes into HOUSES, close.js `inTheWay`) to fade now, and each
  // house eases to GONE or back to solid over about a third of a second.
  // Its door and windows hide while it is more than half gone.
  const gone = town.userData.gone;
  town.userData.fade = (way, dt) => {
    let busy = false;
    for (let i = 0; i < HOUSES.length; i++) {
      const goal = way.includes(i) ? GONE : 0, was = gone[i + 1];
      if (was === goal) continue;
      const now = Math.abs(goal - was) < 0.01 ? goal : was + (goal - was) * Math.min(1, dt * 10);
      gone[i + 1] = now;
      parts[i].visible = now <= 0.5;
      busy = true;
    }
    return busy;
  };
  town.userData.trees = trees;   // [x, z, size] of each tree, for close.js `plant` (FD003)
  town.userData.haze = (from, to) => { sea.material.uniforms.uFade.value.set(from, to); };
  town.userData.sky = row => { heaven.material.uniforms.uRow.value = row; };
  // Only the clouds on the far side of the islands from the camera: the ring
  // stands over the sea, so a low camera would see the near side of it in
  // front of the islands, at the bottom of the picture.
  const cloudAt = new THREE.Vector3();
  town.userData.clouds = (x, z) => {
    const ax = MIDDLE[0] - x, az = MIDDLE[1] - z;
    for (const cloud of sky.children) {
      cloud.getWorldPosition(cloudAt);
      cloud.visible = (cloudAt.x - MIDDLE[0]) * ax + (cloudAt.z - MIDDLE[1]) * az > 0;
    }
  };
  town.userData.tick = t => {
    sea.material.uniforms.uTime.value = t;
    sky.rotation.y = t * 0.003;
    sails.userData.turn.rotation.z = t * 0.7;
    const spin = -t * TAU / 120;
    cityWheel.userData.rim.rotation.z = spin;
    for (const cabin of cityWheel.userData.cabins) cabin.position.set(Math.cos(cabin.userData.a + spin) * 4.2, Math.sin(cabin.userData.a + spin) * 4.2, 0);
    for (const boat of boats) {
      const {y, n} = boat.userData;
      boat.position.y = y + 0.035 * Math.sin(t * 1.3 + n * 2);
      boat.rotation.z = 0.045 * Math.sin(t * 0.9 + n);
      boat.rotation.x = 0.03 * Math.sin(t * 1.1 + 1 + n * 3);
      // Each ring grows from the hull's edge to half again its size in 3 seconds, and fades.
      for (const ring of boat.userData.rings) {
        const k = (t / 3 + ring.userData.at + n * 0.29) % 1;
        ring.scale.set(HULL[0] * (1.25 + 0.6 * k), HULL[1] * (1.2 + 0.55 * k), 1);
        ring.material.opacity = 0.75 * Math.min(1, k * 6) * (1 - k);
      }
    }
  };
  return town;
}
