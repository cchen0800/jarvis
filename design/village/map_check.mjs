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
import {NODES, EDGES, PLACES, STARTS, HOUSES, HOUSE, LAMPS, TOWER, LIGHT, PEAK, MILL, SEA, STALLS, PLAY, BENCHES, SQUARE, FIELDS,
  high, howFarOut, waterAt, BRIDGE} from './plan.js';

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
const at = (x, z) => `${x.toFixed(1)}, ${z.toFixed(1)}`;
const inHouse = (x, z, m = 0) => HOUSES.findIndex(h => {
  const k = HOUSE * h.size, w = (h.kind === 'cap' ? 1.5 : h.w) * k / 2 + m, d = (h.kind === 'cap' ? 1.5 : h.d) * k / 2 + m;
  return Math.abs(x - h.x) < w && Math.abs(z - h.z) < d;
});
const solids = [[...TOWER, 0.6, 'tower'], [...LIGHT, 0.8, 'lighthouse'], [...PEAK, 1.5, 'peak'], [...MILL, 0.8, 'windmill'], [SQUARE.x, SQUARE.z, 1.14, 'fountain'],
  ...LAMPS.map(([x, z]) => [x, z, 0.3, 'lamp']), ...STALLS.map(([x, z]) => [x, z, 0.75, 'stall']),
  [...PLAY.slide, 0.8, 'slide'], [...PLAY.sand, 0.7, 'sandbox'], ...BENCHES.map(([x, z]) => [x, z, 0.3, 'bench'])];
const hit = (x, z, skip) => solids.find(([sx, sz, r, n]) => n !== skip && Math.hypot(x - sx, z - sz) < r);
const inField = (x, z) => FIELDS.some(([x0, z0, x1, z1]) => x > x0 && x < x1 && z > z0 && z < z1);
const onBridge = (x, z) => Math.abs(z - BRIDGE.z) < BRIDGE.wide / 2 && x > BRIDGE.x0 && x < BRIDGE.x1;
const dry = (x, z) => high(x, z) > SEA + 0.3;
// What is wrong with standing here, or nothing.
const wrongAt = (x, z, skip) => !dry(x, z) ? `in the sea (${high(x, z).toFixed(2)}, out ${howFarOut(x, z).toFixed(3)})`
  : inHouse(x, z) >= 0 ? `inside house ${inHouse(x, z)}` : hit(x, z, skip) ? `in the ${hit(x, z, skip)[3]}`
    : waterAt(x, z) < 0.05 && !onBridge(x, z) ? 'in the stream' : inField(x, z) ? 'in a field' : null;

for (const [n, [x, z]] of Object.entries(NODES)) { const w = wrongAt(x, z); if (w) say(`point ${n} (${at(x, z)}) is ${w}`); }
// Along a line: a house, a thing, the sea, or a jump of the ground.
function walk(ax, az, bx, bz, skipHouses, skipSolid) {
  const len = Math.hypot(bx - ax, bz - az);
  let last = high(ax, az);
  for (let t = 0; t <= 1; t += 0.04 / Math.max(len, 0.04)) {
    const x = ax + (bx - ax) * t, z = az + (bz - az) * t, y = high(x, z), h = inHouse(x, z, 0.05);
    if (!dry(x, z)) return `goes into the sea at ${at(x, z)}`;
    if (h >= 0 && !skipHouses.includes(h)) return `goes through house ${h} at ${at(x, z)}`;
    if (hit(x, z, skipSolid)) return `hits the ${hit(x, z, skipSolid)[3]} at ${at(x, z)}`;
    if (inField(x, z)) return `crosses a field at ${at(x, z)}`;
    if (Math.abs(y - last) > 0.26) return `has a jump of ${(y - last).toFixed(2)} at ${at(x, z)}`;
    last = y;
  }
  return null;
}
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
STARTS.forEach(([x, z, , what], i) => { const w = wrongAt(x, z); if (w && !(what === 'sit' && w === 'in the stream')) say(`start ${i} ${what} (${at(x, z)}) is ${w}`); });
HOUSES.forEach((h, i) => {
  const k = HOUSE * h.size, w = (h.kind === 'cap' ? 1.5 : h.w) * k / 2 + 0.1, d = (h.kind === 'cap' ? 1.5 : h.d) * k / 2 + 0.1;
  const ys = [[-1, -1], [1, -1], [-1, 1], [1, 1], [0, 0], [0, 1.5]].map(([sx, sz]) => high(h.x + sx * w * Math.cos(h.turn) + sz * d * Math.sin(h.turn), h.z + sz * d * Math.cos(h.turn) - sx * w * Math.sin(h.turn)));
  if (Math.max(...ys) - Math.min(...ys) > 0.03) say(`house ${i} does not stand on flat ground: ${ys.map(y => y.toFixed(2))}`);
  if (howFarOut(h.x, h.z) > 0.94) say(`house ${i} is at the island's edge`);
  for (const [sx, sz] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) if (waterAt(h.x + sx * w, h.z + sz * d) < 0.1) say(`house ${i} stands in the stream`);
});
console.log('points', Object.keys(NODES).length, 'ways', EDGES.length, 'places', PLACES.length, 'houses', HOUSES.length, 'starts', STARTS.length, bad ? bad + ' wrong' : 'all clear');
process.exit(bad ? 1 : 0);
