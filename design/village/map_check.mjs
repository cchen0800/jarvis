// A check of the island's plan (plan.js) with no picture: is every point,
// way, place and house somewhere a Smiski can really be?
//   node design/village/map_check.mjs
// It says WRONG for each fault and ends with "all clear" when there is none:
//   a point, a place or a start in the sea, in the stream, inside a house or
//     inside a thing that stands (a lamp, a stall, the tower...);
//   a way that goes through a house or a thing, or up a wall with no stairs
//     (the ground may not jump more than one stair step along a way);
//   a house that does not stand on flat, dry ground.
// Run it after any change to plan.js, and before life_check.mjs.
// The test of a spot and of a way is in plan.js (`wrongAt`, `wayWrong`), so a
// Smiski steered from the phone stops by the same test (life.js `steer`).
import {NODES, EDGES, PLACES, STARTS, HAUNT_STARTS, HOUSES, HOUSE, high, howFarOut, isleOut, isleOf, waterAt, wrongAt, wayWrong} from './plan.js';

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
const at = (x, z) => `${x.toFixed(1)}, ${z.toFixed(1)}`;
const walk = wayWrong;

for (const [n, [x, z]] of Object.entries(NODES)) { const w = wrongAt(x, z); if (w) say(`point ${n} (${at(x, z)}) is ${w}`); }
const doorOf = n => /^h\d+$/.test(n) ? [+n.slice(1)] : [];
for (const [a, b] of EDGES) {
  if (!NODES[a] || !NODES[b]) { say(`way ${a}-${b} names a point that is not there`); continue; }
  const w = walk(...NODES[a], ...NODES[b], [...doorOf(a), ...doorOf(b)]);
  if (w) say(`way ${a}-${b} ${w}`);
}
for (const p of PLACES) {
  const skip = p.kind === 'bench' ? 'bench' : p.kind === 'rim' ? 'fountain' : '';
  const w = wrongAt(...p.at, skip);
  if (w && !(p.kind === 'pond' && w === 'in the stream')) say(`place ${p.id} ${p.kind} (${at(...p.at)}) is ${w}`);
  if (!NODES[p.near]) { say(`place ${p.id} ${p.kind} names a point that is not there: ${p.near}`); continue; }
  // The last walk to it: from its point to `via`, or to the place itself.
  const to = p.via || p.at, way = walk(...NODES[p.near], ...to, [], skip);
  if (way) say(`the walk to place ${p.id} ${p.kind} from ${p.near} ${way}`);
}
for (const [i, [x, z]] of Object.entries(HAUNT_STARTS)) { const w = wrongAt(x, z); if (w) say(`the start of ${i} on its island (${at(x, z)}) is ${w}`); }
STARTS.forEach(([x, z, , what], i) => { const w = wrongAt(x, z); if (w && !(what === 'sit' && w === 'in the stream')) say(`start ${i} ${what} (${at(x, z)}) is ${w}`); });
HOUSES.forEach((h, i) => {
  const k = HOUSE * h.size, w = (h.kind === 'cap' ? 1.5 : h.w) * k / 2 + 0.1, d = (h.kind === 'cap' ? 1.5 : h.d) * k / 2 + 0.1;
  const ys = [[-1, -1], [1, -1], [-1, 1], [1, 1], [0, 0], [0, 1.5]].map(([sx, sz]) => high(h.x + sx * w * Math.cos(h.turn) + sz * d * Math.sin(h.turn), h.z + sz * d * Math.cos(h.turn) - sx * w * Math.sin(h.turn)));
  if (Math.max(...ys) - Math.min(...ys) > 0.03) say(`house ${i} does not stand on flat ground: ${ys.map(y => y.toFixed(2))}`);
  // A house on the far village's island is measured on that island, as a house in the town is on the town's.
  if (h.far ? isleOut(isleOf('far'), h.x, h.z) > isleOf('far').grass - 0.1 : howFarOut(h.x, h.z) > 0.94) say(`house ${i} is at the island's edge`);
  for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) if (waterAt(h.x + sx * w, h.z + sz * d) < 0.1) say(`house ${i} stands in the stream`);
});
console.log('points', Object.keys(NODES).length, 'ways', EDGES.length, 'places', PLACES.length, 'houses', HOUSES.length, 'starts', STARTS.length, bad ? bad + ' wrong' : 'all clear');
process.exit(bad ? 1 : 0);
