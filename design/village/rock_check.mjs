// A check of the rocks in the sea, from the plan (no page needed):
//   node design/village/rock_check.mjs
// Rocks closer than NEAR units belong to one group. It asks:
//   no rock stands alone: each group has at least two rocks;
//   the groups are few: at most MOST of them, so the rocks do not read as a
//   dotted line round the island;
//   a group mixes sizes: its biggest rock is at least 1.6 times its smallest.
// It says WRONG for each fault and ends with "all clear" when there is none.
// The foam ring round each rock is drawn by town.js; look at it in pictures
// from four sides (`design/village/shot.sh` with ?turn=0, 90, 180, 270).
import {ROCKS, WATER, shore} from './plan.js';

const NEAR = 1.6, MOST = 8, DEG = Math.PI / 180;
const at = ROCKS.map(([deg, out, s]) => [...shore(deg * DEG, WATER.cliff + out), s]);
// Join each rock to every rock near it, then read the groups.
const group = at.map((_, i) => i);
const root = i => group[i] === i ? i : (group[i] = root(group[i]));
for (let i = 0; i < at.length; i++) for (let j = i + 1; j < at.length; j++)
  if (Math.hypot(at[i][0] - at[j][0], at[i][1] - at[j][1]) < NEAR) group[root(i)] = root(j);
const groups = new Map();
at.forEach((r, i) => { const g = root(i); groups.set(g, [...(groups.get(g) || []), r]); });

let bad = 0;
const say = t => { bad++; console.log('WRONG', t); };
const sizes = [...groups.values()].map(g => g.length);
console.log(`${at.length} rocks in ${groups.size} groups, of ${sizes.sort((a, b) => b - a).join(' ')}`);
const alone = sizes.filter(n => n < 2).length;
if (alone) say(`${alone} rocks stand alone, like a dotted line`);
if (groups.size > MOST) say(`${groups.size} groups, over ${MOST}`);
for (const g of groups.values()) {
  if (g.length < 2) continue;
  const s = g.map(r => r[2]), big = Math.max(...s), small = Math.min(...s);
  if (big < small * 1.6) say(`a group of ${g.length} near (${g[0][0].toFixed(1)}, ${g[0][1].toFixed(1)}) has rocks of one size (${small} to ${big})`);
}
console.log(bad ? `${bad} wrong` : 'all clear');
process.exit(bad ? 1 : 0);
