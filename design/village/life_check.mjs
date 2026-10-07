// A check of the town's life with no picture: run it for a long time and see
// that nobody walks into the sea, stands inside a house, or gets stuck.
//   node design/village/life_check.mjs [seconds]
import {readFileSync} from 'node:fs';
import {NODES, HOUSES, HOUSE, HOMES, POND, DOORS, PLACES, CAST, TOWER, LIGHT, PEAK, MILL, SEA, high} from './plan.js';
import {makeLife, route, howFar, HIDE_WAYS, PIER_SPOTS} from './life.js';

const names = Object.keys(NODES);
let bad = 0;
const fail = text => { bad++; if (bad < 25) console.log('WRONG', text); };
for (const a of names) if (!Number.isFinite(howFar(names[0], a))) fail(`no way from ${names[0]} to ${a}`);
for (const p of PLACES) if (!NODES[p.near]) fail(`place ${p.id} names a point that is not there: ${p.near}`);
// Dry ground: the island above the waterline, and the deck of the pier.
const inLand = (x, z) => high(x, z) > SEA + 0.3;
for (const n of names) if (!inLand(...NODES[n])) fail(`point ${n} is in the sea`);
for (const p of PLACES) if (!inLand(...p.at)) fail(`place ${p.id} (${p.kind}) is in the sea`);

const seconds = +process.argv[2] || 1200, life = makeLife();
const seen = {}, still = life.folk.map(w => ({x: w.x, z: w.z, since: 0, what: ''})), talks = new Set(), out = [];
let t = 0, frames = 0, cost = 0;
while (t < seconds) {
  const t0 = performance.now();
  life.step(1 / 30);
  cost += performance.now() - t0; frames++;
  t += 1 / 30;
  if (frames % 15) continue;
  const doing = life.doing();
  life.folk.forEach((w, i) => {
    seen[doing[i]] = (seen[doing[i]] || 0) + 1;
    if (doing[i] === 'talk') talks.add(i);
    if (![w.x, w.z, w.y, w.turn].every(Number.isFinite)) fail(`${i} has a place that is not a number`);
    if (w.hidden) { still[i].since = t; return; }
    if (!inLand(w.x, w.z)) fail(`${i} (${w.job}, ${doing[i]}) is in the sea at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}, t=${t.toFixed(0)}`);
    if (Math.hypot((w.x - POND.x) / (POND.r - 0.1), (w.z - POND.z) / (POND.r * POND.squash - 0.1)) < 1) fail(`${i} (${doing[i]}) is in the pond, t=${t.toFixed(0)}`);
    // Inside a house, but not on the way through its door.
    HOUSES.forEach((h, k) => {
      const near = Math.hypot(w.x - DOORS[k].at[0], w.z - DOORS[k].at[1]) < 1.0, wide = h.kind === 'cap' ? 1.4 : h.w, deep = h.kind === 'cap' ? 1.4 : h.d;
      if (!near && Math.abs(w.x - h.x) < wide / 2 * HOUSE * h.size - 0.2 && Math.abs(w.z - h.z) < deep / 2 * HOUSE * h.size - 0.2) fail(`${i} (${doing[i]}) is inside house ${k}, t=${t.toFixed(0)}`);
    });
    for (const [x, z] of [TOWER, LIGHT, PEAK, MILL]) if (Math.hypot(w.x - x, w.z - z) < 0.6) fail(`${i} (${doing[i]}) is in a tower, t=${t.toFixed(0)}`);
    // In one spot, moving its legs, for a long time.
    const s = still[i], moved = Math.hypot(w.x - s.x, w.z - s.z) > 0.3;
    if (moved || !['walk', 'run', 'lug', 'sweep', 'march', 'ride', 'tag'].includes(doing[i])) { s.x = w.x; s.z = w.z; s.since = t; }
    else if (t - s.since > 20) { fail(`${i} (${doing[i]}) has not moved for 20 s at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}, t=${t.toFixed(0)}`); s.since = t; }
  });
  if (frames % 1800 === 0) out.push(life.folk.filter(w => !w.hidden).length);
}
// A player's Smiski (game.js tells it through life.drive): it goes where each
// state says, on dry ground and never through a house, from any of the homes,
// and from a skater's or a guard's body as well.
const where = (w, i) => {
  if (w.hidden) return;
  if (!inLand(w.x, w.z)) fail(`player ${i} is in the sea at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}`);
  HOUSES.forEach((h, k) => {
    const near = Math.hypot(w.x - DOORS[k].at[0], w.z - DOORS[k].at[1]) < 1.0, wide = h.kind === 'cap' ? 1.4 : h.w, deep = h.kind === 'cap' ? 1.4 : h.d;
    if (!near && Math.abs(w.x - h.x) < wide / 2 * HOUSE * h.size - 0.2 && Math.abs(w.z - h.z) < deep / 2 * HOUSE * h.size - 0.2) fail(`player ${i} is inside house ${k} at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}`);
  });
};
const told = makeLife({seed: 3}), skater = CAST.findIndex(c => c.job === 'skater'), guard = CAST.findIndex(c => c.job === 'guard');
const STATES = [['walk', 'qs'], ['pier'], ['hide'], ['home'], ['walk', 'k7'], ['ferry'], ['walk', 'l5'], ['hide'], ['pier']];
const run = (secs, i) => { for (let s = 0; s < secs; s += 1 / 15) { told.step(1 / 15); where(told.folk[i], i); } };
let reached = 0, tried = 0;
HOMES.forEach((house, n) => {
  const i = [skater, guard, 11, 23][n % 4];
  for (const [state, to] of n % 2 ? STATES : [...STATES].reverse()) {
    told.drive(i, {state, to, house, wear: {tee: true, beanie: true}});
    told.drive(i, {state, to, house});   // the same order again changes nothing
    run(90, i);
    const w = told.folk[i], d = (a, b) => Math.hypot(w.x - a, w.z - b);
    const ok = state === 'walk' ? d(...NODES[to]) < 0.4
      : state === 'pier' ? !w.hidden && (PIER_SPOTS.includes(w.place) ? d(...PLACES[w.place].at) < 0.05 : d(0, 23.3) < 0.3)
        : state === 'ferry' ? w.hidden
          : state === 'home' ? w.hidden && w.in === house
            : HIDE_WAYS[house] ? d(...HIDE_WAYS[house][2]) < 0.3 : d(...NODES['h' + house]) < 0.4;
    tried++; if (ok) reached++; else fail(`player ${i} told ${state}${to ? ' ' + to : ''} from home ${house} is at ${w.x.toFixed(2)}, ${w.z.toFixed(2)} (${told.doing()[i]})`);
  }
});
const ways = HOMES.filter(h => HIDE_WAYS[h]).length;
console.log(`a player's Smiski: ${reached} of ${tried} orders reached; a way behind ${ways} of ${HOMES.length} homes`);
if (ways < HOMES.length * 0.75) fail(`only ${ways} of ${HOMES.length} homes have a way behind them`);

// The named ones (story/cast.json), each kept at its place (story/places.json):
// one on foot is near its point most of the time; Tofu is off the island
// while `at` is null, and back on the beach when it is not.
const story = f => JSON.parse(readFileSync(new URL(`./story/${f}.json`, import.meta.url)));
const cast = story('cast'), places = story('places'), kept = makeLife({seed: 5});
const named = Object.entries(cast).filter(([, c]) => c.body !== null);
const nodeOf = c => places[c.home].node;
const send = tofuHere => named.forEach(([id, c]) => kept.keep(c.body, id === 'tofu' && !tofuHere ? null : nodeOf(c)));
send(false);
const near = {}, onIsland = {tofu: 0};
for (let s = 0; s < 600; s += 1 / 15) {
  kept.step(1 / 15);
  if (Math.round(s * 15) % 15) continue;
  for (const [id, c] of named) {
    const w = kept.folk[c.body], [x, z] = NODES[nodeOf(c)];
    near[id] = (near[id] || 0) + (!w.hidden && Math.hypot(w.x - x, w.z - z) < 3.2);
    if (id === 'tofu' && !w.hidden) onIsland.tofu++;
  }
  // Two named ones in one spot, standing still.
  for (const [a, ca] of named) for (const [b, cb] of named) {
    const p = kept.folk[ca.body], o = kept.folk[cb.body];
    if (a < b && !p.hidden && !o.hidden && Math.hypot(p.x - o.x, p.z - o.z) < 0.2) onIsland[a + ' and ' + b] = (onIsland[a + ' and ' + b] || 0) + 1;
  }
}
for (const [pair, n] of Object.entries(onIsland)) if (pair !== 'tofu' && n > 10) fail(`${pair} stood in one spot for ${n} of 600 s`);
send(true);
kept.skip(120);
const tofu = kept.folk[cast.tofu.body], [tx, tz] = NODES[nodeOf(cast.tofu)];
if (onIsland.tofu) fail(`Tofu was on the island ${onIsland.tofu} s before it arrived`);
if (tofu.hidden || Math.hypot(tofu.x - tx, tofu.z - tz) > 3.2) fail(`Tofu is not on its beach after it arrived: ${tofu.x.toFixed(2)}, ${tofu.z.toFixed(2)}`);
for (const [id, c] of named) {
  if (id === 'tofu' || CAST[c.body].job !== 'folk') continue;
  if (near[id] < 600 * 0.8) fail(`${c.name} was near ${c.home} only ${near[id]} of 600 s`);
}
console.log('the named ones, seconds of 600 near their place:', named.filter(([id]) => id !== 'tofu').map(([id]) => `${id} ${near[id]}`).join(', '));

const total = Object.values(seen).reduce((a, b) => a + b, 0);
console.log(`${seconds} s of the town, ${(cost / frames).toFixed(3)} ms a step`);
console.log('share of time:', Object.entries(seen).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${(n / total * 100).toFixed(1)}%`).join(', '));
console.log(`${talks.size} of ${CAST.length} talked at least once; out of doors each minute: ${out.join(' ')}`);
console.log(bad ? `${bad} things wrong` : 'nothing wrong');
process.exit(bad ? 1 : 0);
