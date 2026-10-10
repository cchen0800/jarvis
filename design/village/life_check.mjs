// A check of the town's life with no picture: run it for a long time and see
// that nobody walks into the sea, stands inside a house, or gets stuck.
//   node design/village/life_check.mjs [seconds]
import {readFileSync} from 'node:fs';
import {NODES, HOUSES, HOUSE, HOMES, POND, DOORS, PLACES, CAST, TOWER, LIGHT, PEAK, MILL, SEA, SKATE, high, isleAt} from './plan.js';
import {makeLife, route, howFar, HIDE_WAYS, PIER_SPOTS, GAITS, FEAST} from './life.js';
import {makeGame, NAMES, LINE, outfit} from './game.js';
const wrapTurn = a => Math.atan2(Math.sin(a), Math.cos(a));
import {makeClose, closeK, eye, inside, clear, seen as inShot, apart as noneBehind, CLOSE, ROOF, GROUP} from './close.js';
import {ORBIT, MIDDLE, SQUARE, SEAT, SIZE, PACKS} from './plan.js';
import {CAT} from './cat.js';
import {phase} from './cycle.js';

const names = Object.keys(NODES);
let bad = 0;
const fail = text => { bad++; if (bad < 25) console.log('WRONG', text); };
for (const a of names) if (!Number.isFinite(howFar(names[0], a))) fail(`no way from ${names[0]} to ${a}`);
for (const p of PLACES) if (!NODES[p.near]) fail(`place ${p.id} names a point that is not there: ${p.near}`);
// Dry ground: the island above the waterline, and the deck of the pier.
const inLand = (x, z) => high(x, z) > SEA + 0.3;
for (const n of names) if (!inLand(...NODES[n])) fail(`point ${n} is in the sea`);
for (const p of PLACES) if (!inLand(...p.at)) fail(`place ${p.id} (${p.kind}) is in the sea`);

// TJ, the cat (cat.js): in the square, round the fountain and never in its
// water, up on the rim only at the back (the front has the four seats), and
// it does each of its things in a long run.
const neko = {did: {}, rim: 0, walked: 0, last: null};
function nekoSee(cat, t) {
  if (!cat) return fail('the town has no cat');
  const s = cat.show, r = Math.hypot(s.x - SQUARE.x, s.z - SQUARE.z), deg = (Math.atan2(s.x - SQUARE.x, s.z - SQUARE.z) / Math.PI * 180 + 360) % 360;
  if (![s.x, s.y, s.z, s.turn, s.tail].every(Number.isFinite)) return fail(`TJ has a place that is not a number, t=${t.toFixed(0)}`);
  if (r > SQUARE.r - 0.4) fail(`TJ left the square: ${r.toFixed(2)} from the fountain, t=${t.toFixed(0)}`);
  if (s.pose !== 'walk' && r < 1.2 && r > 1.02) fail(`TJ stops in the fountain's wall, t=${t.toFixed(0)}`);
  if (r < 0.92) fail(`TJ is in the fountain's water, t=${t.toFixed(0)}`);
  const onRim = r < 1.05 && Math.abs(s.y - SEAT) < 0.01;
  if (r < 1.05 && s.pose !== 'walk' && !onRim) fail(`TJ floats over the rim at ${s.y.toFixed(2)}, t=${t.toFixed(0)}`);
  if (onRim) { neko.rim++; if (deg < CAT.back[0] - 1 || deg > CAT.back[1] + 1) fail(`TJ sits on a front seat of the rim (${deg.toFixed(0)} degrees), t=${t.toFixed(0)}`); }
  // At the front the Smiskis cross its ring on the way to the rim's seats: it stops only at the back.
  if (!onRim && s.pose !== 'walk' && (deg < CAT.rest[0] - 1 || deg > CAT.rest[1] + 1)) fail(`TJ stops at the front of the fountain (${deg.toFixed(0)} degrees), t=${t.toFixed(0)}`);
  if (r > 1.4 && Math.abs(s.y) > 0.01) fail(`TJ is in the air away from the rim, t=${t.toFixed(0)}`);
  neko.did[s.pose] = (neko.did[s.pose] || 0) + 1;
  if (neko.last) neko.walked += Math.hypot(s.x - neko.last.x, s.z - neko.last.z);
  neko.last = {x: s.x, z: s.z};
}

// A walk looks smooth (T075, gameloop/BAR.md): nobody in sight moves more
// than 0.4 in one frame (a pop), and each second a walker's feet cover the
// ground it moves over, within 15% (a slide). The feet: how far round its
// step it went (`phase`) times the ground one whole step covers (`stride`).
// Call `see()` after each step of the town; `fps` is its steps a second.
function watchWalks(town, who, fps) {
  const was = town.folk.map(w => ({x: w.show.x, y: w.show.y, z: w.show.z, hidden: w.show.hidden, phase: w.phase, rail: !!w.rail}));
  const legs = town.folk.map(() => ({feet: 0, ground: 0, n: 0}));
  const sum = {worst: 0, seconds: 0, off: 0};
  return {sum, see(t) {
    town.folk.forEach((w, i) => {
      const s = w.show, p = was[i], leg = legs[i];
      if (!s.hidden && !p.hidden) {
        const m = Math.hypot(s.x - p.x, s.y - p.y, s.z - p.z);
        if (!s.ride) sum.worst = Math.max(sum.worst, m);   // one in its seat moves as fast as the train
        if (m > 0.4 && !s.ride) fail(`${who} ${i} pops ${m.toFixed(2)} in one frame (${w.step?.kind}, ${s.pose}), t=${t.toFixed(1)}`);
        const g = GAITS[w.gait];
        const walking = (w.step?.kind === 'walk' && !w.rail && !p.rail) || (w.step?.kind === 'steer' && w.step.moving);   // a steered walk too (T031)
        if (walking && w.gait !== 'ride' && g) {
          leg.feet += ((w.phase - p.phase) % 1 + 1) % 1 * g.stride;
          leg.ground += Math.hypot(s.x - p.x, s.z - p.z);
          if (++leg.n >= fps) {
            if (leg.ground > 0.05) {
              const r = leg.feet / leg.ground;
              sum.seconds++; sum.off = Math.max(sum.off, Math.abs(r - 1));
              if (Math.abs(r - 1) > 0.15) fail(`${who} ${i} ${w.gait}s ${leg.ground.toFixed(2)} a second on feet that show ${leg.feet.toFixed(2)}, t=${t.toFixed(1)}`);
            }
            leg.feet = leg.ground = leg.n = 0;
          }
        } else leg.feet = leg.ground = leg.n = 0;
      } else leg.feet = leg.ground = leg.n = 0;
      Object.assign(p, {x: s.x, y: s.y, z: s.z, hidden: s.hidden, phase: w.phase, rail: !!w.rail});
    });
  }};
}

// A step is as long as the drawn legs (FT003): in the first picture of a
// gait the feet are this far apart, front to back, in the pose's numbers
// (POSES in smiski.js) times SIZE. One whole turn of the legs is two steps,
// so `stride` is two such gaps, within 15%. smiski.js loads the three.js
// library, which node here does not have, so the check reads its text.
// A run has a moment in the air, so a turn of its legs may reach further
// than two drawn steps; a sweep shuffles, so its turn reaches less (FT003b).
// Each gait has its own band of `stride` over two drawn steps. Today a run
// is 1.37 and a sweep 0.72, and either one 30% off falls out of its band.
const BANDS = {walk: [0.85, 1.15], lug: [0.85, 1.15], march: [0.85, 1.15], run: [1.15, 1.6], sweep: [0.55, 0.9]};
const POSE_TEXT = readFileSync(new URL('./smiski.js', import.meta.url), 'utf8');
function feetApart(pose) {
  const body = POSE_TEXT.match(new RegExp(`\\n  ${pose}: \\{([^}]*)\\}`))?.[1] || '';
  const z = side => +(body.match(new RegExp(`ft${side}: \\[[^,]+,[^,]+, *(-?[\\d.]+)\\]`))?.[1]);
  return Math.abs(z('L') - z('R')) * SIZE;
}
const drawn = {};
for (const [gait, [lo, hi]] of Object.entries(BANDS)) {
  const pose = PACKS[GAITS[gait].frames[0][0]]?.pose, gap = feetApart(pose);
  if (!(gap > 0.05)) { fail(`the ${gait} pose (${pose}) has no feet apart to measure`); continue; }
  const r = GAITS[gait].stride / (2 * gap);
  drawn[gait] = r;
  if (!(r >= lo && r <= hi)) fail(`a ${gait} turn covers ${GAITS[gait].stride} but the drawn legs reach ${(2 * gap).toFixed(2)} (${r.toFixed(2)}, not ${lo} to ${hi})`);
}

const seconds = +process.argv[2] || 1200, life = makeLife();
const seen = {}, still = life.folk.map(w => ({x: w.x, z: w.z, since: 0, what: ''})), talks = new Set(), out = [];
const walks = watchWalks(life, 'Smiski', 30);
let t = 0, frames = 0, cost = 0;
while (t < seconds) {
  const t0 = performance.now();
  life.step(1 / 30);
  cost += performance.now() - t0; frames++;
  t += 1 / 30;
  walks.see(t);
  if (frames % 15) continue;
  const doing = life.doing();
  nekoSee(life.cat, t);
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
// Its walk is watched at 15 steps a second: twice the move a TV frame has.
const toldWalks = watchWalks(told, 'player', 15);
let toldT = 0;
const run = (secs, i) => { for (let s = 0; s < secs; s += 1 / 15) { told.step(1 / 15); toldWalks.see(toldT += 1 / 15); where(told.folk[i], i); } };
let reached = 0, tried = 0;
HOMES.forEach((house, n) => {
  const i = [skater, guard, 11, 23][n % 4];
  for (const [state, to] of n % 2 ? STATES : [...STATES].reverse()) {
    told.drive(i, {state, to, house, wear: {tee: true, beanie: true}});
    told.drive(i, {state, to, house});   // the same order again changes nothing
    // One that wandered over a bridge to another island has a long way back,
    // and one whose home is on the far village's island (W001) a long way there.
    run(isleAt(told.folk[i].x, told.folk[i].z) || HOUSES[house].far ? 240 : 90, i);
    const w = told.folk[i], d = (a, b) => Math.hypot(w.x - a, w.z - b);
    const ok = state === 'walk' ? d(...NODES[to]) < 0.4
      : state === 'pier' ? !w.hidden && (PIER_SPOTS.includes(w.place) ? d(...PLACES[w.place].at) < 0.05 : d(0, 23.3) < 0.3)
        : state === 'ferry' ? w.hidden
          : state === 'home' ? w.hidden && w.in === house
            : HIDE_WAYS[house] ? d(...HIDE_WAYS[house][2]) < 0.3 : d(...NODES['h' + house]) < 0.4;
    tried++; if (ok) reached++; else fail(`player ${i} told ${state}${to ? ' ' + to : ''} from home ${house} is at ${w.x.toFixed(2)}, ${w.z.toFixed(2)} (${told.doing()[i]})`);
  }
});
// Steered from the phone's stick (T031): out from the square eight ways,
// six seconds each, through the same watch for pops and slides, and never in
// the sea or a house. A push straight at something stops it there.
{
  const i = 11;
  told.drive(i, {state: 'walk', to: 'qs', house: 7});
  run(90, i);
  let moving = 0;
  for (let a = 0; a < 8; a++) {
    told.steer(i, [Math.sin(a * Math.PI / 4), Math.cos(a * Math.PI / 4)]);
    for (let f = 0; f < 90; f++) { run(1 / 15, i); if (told.folk[i].step?.kind === 'steer' && told.folk[i].step.moving) moving++; }
  }
  told.steer(i, null);
  run(2, i);
  if (moving / 15 < 20) fail(`a steered walk: only ${(moving / 15).toFixed(1)} of 48 seconds walked`);
  console.log(`a steered Smiski: walked ${(moving / 15).toFixed(1)} of 48 seconds, ends at ${told.folk[i].x.toFixed(2)}, ${told.folk[i].z.toFixed(2)}`);
}
// Together (W002): two who chat at a point, three who sit by the fountain,
// two who walk side by side. Each one ends near the point, out of every
// wall and off the sea, and no two stand in one spot. Then `with` ends and
// each one goes back to its own order.
{
  const bodies = [11, 23, 30], at = (b, k) => Math.hypot(told.folk[b].x - NODES[k][0], told.folk[b].z - NODES[k][1]);
  const runAll = (secs, list) => { for (let s = 0; s < secs; s += 1 / 15) { told.step(1 / 15); toldWalks.see(toldT += 1 / 15); for (const b of list) where(told.folk[b], b); } };
  const apart = (list, label) => {
    for (let a = 0; a < list.length; a++) for (let b = a + 1; b < list.length; b++) {
      const d = Math.hypot(told.folk[list[a]].x - told.folk[list[b]].x, told.folk[list[a]].z - told.folk[list[b]].z);
      if (d < 0.3) fail(`${label}: players ${list[a]} and ${list[b]} stand in one spot, ${d.toFixed(2)} apart`);
    }
  };
  for (const [does, to, list, reach] of [['chat', 'k7', bodies.slice(0, 2), 1.0], ['sit', 'qs', bodies, 3.2], ['walk', 'l5', bodies.slice(0, 2), 1.0]]) {
    for (const b of list) told.drive(b, {state: 'walk', to, house: 2 + list.indexOf(b), with: list.filter(o => o !== b), does});
    runAll(120, list);
    for (const b of list) if (at(b, to) > reach) fail(`${does} at ${to}: player ${b} is ${at(b, to).toFixed(2)} from the point (${told.doing()[b]})`);
    apart(list, `${does} at ${to}`);
    if (does === 'sit' && !list.every(b => told.folk[b].place !== null)) fail(`sit at qs: not all three took a seat (${list.map(b => told.folk[b].place).join(', ')})`);
    if (does === 'walk' && Math.abs(told.folk[list[0]].z - told.folk[list[1]].z) > 0.1) fail('walk at l5: the two do not stand side by side');
    if (does === 'chat' && list.some(b => Math.abs(((told.folk[b].turn - Math.atan2(NODES[to][0] - told.folk[b].x, NODES[to][1] - told.folk[b].z) + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI) > 0.5)) fail('chat at k7: one does not face the other');
    console.log(`together, ${does} at ${to}: ${list.map(b => `${b} at ${told.folk[b].x.toFixed(2)}, ${told.folk[b].z.toFixed(2)}`).join('; ')}`);
  }
  // W002b: two skate a lap round the back beach (11 on a Closet board, 23 on
  // foot), three picnic in the field, two fish by the pond. Each ends near
  // the point, out of every wall and off the sea. The skaters keep moving;
  // the others sit, side by side, 0.6 apart.
  const seated = b => told.folk[b].step && told.folk[b].step.kind === 'hold' && told.folk[b].step.pose === 'sit';
  for (const [does, to, list, reach, wear] of [['skate', 'bb1', bodies.slice(0, 2), 1.6, {11: outfit(['board-teal'])}], ['picnic', 'fa', bodies, 1.0], ['fish', 'pc', bodies.slice(0, 2), 1.0]]) {
    for (const b of list) told.drive(b, {state: 'walk', to, house: 2 + list.indexOf(b), with: list.filter(o => o !== b), does, wear: wear && wear[b] || null});
    runAll(110, list);
    const was = list.map(b => [told.folk[b].x, told.folk[b].z]);
    runAll(10, list);
    for (const b of list) if (at(b, to) > reach) fail(`${does} at ${to}: player ${b} is ${at(b, to).toFixed(2)} from the point (${told.doing()[b]})`);
    apart(list, `${does} at ${to}`);
    if (does === 'skate') {
      for (const b of list) if (Math.hypot(told.folk[b].x - was[list.indexOf(b)][0], told.folk[b].z - was[list.indexOf(b)][1]) < 0.3) fail(`skate at bb1: player ${b} stood still for the last 10 s (${told.doing()[b]})`);
      if (told.folk[11].gait !== 'ride' || told.folk[23].gait !== 'run') fail(`skate at bb1: 11 should ride and 23 run, not ${told.folk[11].gait} and ${told.folk[23].gait}`);
    } else {
      for (const b of list) if (!seated(b)) fail(`${does} at ${to}: player ${b} does not sit (${told.doing()[b]})`);
      const d = Math.hypot(told.folk[list[0]].x - told.folk[list[1]].x, told.folk[list[0]].z - told.folk[list[1]].z);
      if (Math.abs(d - 0.6) > 0.15) fail(`${does} at ${to}: the first two sit ${d.toFixed(2)} apart, not side by side`);
      if (list.some(b => Math.abs(wrapTurn(told.folk[b].turn - told.folk[list[0]].turn)) > 0.1)) fail(`${does} at ${to}: they do not look the same way`);
    }
    console.log(`together, ${does} at ${to}: ${list.map(b => `${b} at ${told.folk[b].x.toFixed(2)}, ${told.folk[b].z.toFixed(2)} (${told.folk[b].gait})`).join('; ')}`);
  }
  // A chat by the skate court (k7) stands off the court, with room to spare.
  for (const b of bodies.slice(0, 2)) told.drive(b, {state: 'walk', to: 'k7', house: 2 + bodies.indexOf(b), with: bodies.slice(0, 2).filter(o => o !== b), does: 'chat', wear: outfit([])});
  runAll(90, bodies.slice(0, 2));
  for (const b of bodies.slice(0, 2)) {
    const dx = Math.abs(told.folk[b].x - SKATE.x) - SKATE.w / 2, dz = Math.abs(told.folk[b].z - SKATE.z) - SKATE.d / 2;
    if (Math.max(dx, dz) < 0.25) fail(`chat at k7: player ${b} stands on the skate court at ${told.folk[b].x.toFixed(2)}, ${told.folk[b].z.toFixed(2)}`);
    if (at(b, 'k7') > 1.6) fail(`chat at k7: player ${b} is ${at(b, 'k7').toFixed(2)} from the point`);
  }
  // W002c: a Find on one of a group flies the close camera to the whole
  // group. From 12 turns round the circle, while the camera is close every
  // one of a pair who chat and a trio who picnic is in the picture, within
  // the middle part of it, and nobody stands behind another.
  const feet = b => { const w = told.folk[b]; return [w.x, high(w.x, w.z), w.z]; };
  for (const [does, to, list] of [['chat', 'k7', bodies.slice(0, 2)], ['picnic', 'fa', bodies]]) {
    for (const b of list) told.drive(b, {state: 'walk', to, house: 2 + list.indexOf(b), with: list.filter(o => o !== b), does, wear: outfit([])});
    runAll(120, list);
    let fars = [];
    for (let turn = 0; turn < 360; turn += 30) {
      const circle = {turn, tilt: ORBIT.tilt, far: 110, aim: [MIDDLE[0], 2, MIDDLE[1]]};
      const fly = makeClose(() => feet(list[0]), undefined, null, null, () => list.map(feet));
      for (let t = 0; t < CLOSE.fly * 2 + CLOSE.stay + 1; t += 1 / 15) {
        told.step(1 / 15); toldWalks.see(toldT += 1 / 15); for (const b of list) where(told.folk[b], b);
        const p = fly.step(1 / 15, circle);
        if (!p) continue;
        const why = inside(eye(p));
        if (why) fail(`${does} at ${to}, found from ${turn} degrees: the camera is ${why} at ${t.toFixed(1)} s`);
        if (closeK(t + 1 / 15) !== 1) continue;
        fars.push(p.far);
        for (const b of list) {
          const [a, d, depth] = inShot(p, feet(b).map((v, j) => j === 1 ? v + 0.4 : v));
          if (depth <= 0 || Math.abs(a) > GROUP.fill + 0.05 || Math.abs(d) > GROUP.fill + 0.05) { fail(`${does} at ${to}, found from ${turn} degrees: player ${b} is out of the close picture (${a.toFixed(2)}, ${d.toFixed(2)}) at ${t.toFixed(1)} s`); break; }
        }
        if (!noneBehind(p, list.map(feet))) { fail(`${does} at ${to}, found from ${turn} degrees: one stands behind another at ${t.toFixed(1)} s (turn ${p.turn.toFixed(0)}, tilt ${p.tilt.toFixed(0)}, ${p.far.toFixed(1)} away; ${list.map(b => feet(b).map(v => v.toFixed(2)).join(',')).join(' | ')})`); break; }
      }
    }
    console.log(`group camera, ${does} at ${to}: ${list.length} in the picture from ${Math.min(...fars).toFixed(1)} to ${Math.max(...fars).toFixed(1)} away`);
  }
  // `with` ends: each goes back to its own day.
  for (const b of bodies) told.drive(b, {state: 'walk', to: 'k7', house: 2 + bodies.indexOf(b)});
  runAll(90, bodies);
  for (const b of bodies) if (at(b, 'k7') > 0.4 || told.folk[b].place !== null) fail(`after with ends, player ${b} did not go back to its own order (${told.doing()[b]})`);
  for (const b of bodies) told.drive(b, {state: 'home', house: 2 + bodies.indexOf(b)});
  runAll(60, []);
}
const ways = HOMES.filter(h => HIDE_WAYS[h]).length;
console.log(`a player's Smiski: ${reached} of ${tried} orders reached; a way behind ${ways} of ${HOMES.length} homes`);
for (const [who, w] of [['the town', walks.sum], ["a player's town", toldWalks.sum]]) {
  console.log(`walks in ${who}: the biggest move in one frame ${w.worst.toFixed(2)} (bar 0.4); ${w.seconds} walking seconds, feet and ground at most ${(w.off * 100).toFixed(1)}% apart (bar 15%)`);
  if (w.seconds < 100) fail(`walks in ${who}: only ${w.seconds} walking seconds were watched`);
}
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

// The names over the heads (game.js): a player's Smiski has its name, up to
// 12 letters, wherever it is in the picture; a named one only when the
// camera is close; nobody in a house. `where` is a plain camera that looks
// down at the town from the front, `k` stage dots to one unit of it.
{
  const town = makeLife({seed: 9}), play = makeGame(town);
  const look = k => (x, y, z) => ({x: 960 + x * k, y: 540 + (z - y) * k});
  const mochi = cast.mochi;
  play.take({smiskis: [{id: 'owner', name: '  Pipsqueak the Great  ', body: 17, house: 7, state: 'walk', to: 'qs'}],
             named: {mochi: {body: mochi.body, at: nodeOf(mochi), name: mochi.name}}});
  town.skip(20);
  const keys = k => play.labels(look(k)).map(l => `${l.key}=${l.text}`).sort().join(' ');
  const far = keys(8), close = keys(NAMES.close + 10);
  if (far !== 'p:owner=Pipsqueak th') fail(`far off the names should be only your Smiski's, cut to 12 letters: "${far}"`);
  if (close !== 'n:mochi=Mochi p:owner=Pipsqueak th') fail(`close up Mochi's name should show too: "${close}"`);
  const head = play.labels(look(NAMES.close + 10)).find(l => l.key === 'p:owner'), me = town.folk[17].show;
  if (!(head && head.y < 540 + (me.z - high(me.x, me.z) - me.y - me.high) * (NAMES.close + 10))) fail('your Smiski\'s name is not over its head');
  // Two names on one spot: only the nearer one shows.
  const pile = makeGame(makeLife({seed: 9}));
  pile.take({named: {a: {body: 3, at: 'qs', name: 'Aaa'}, b: {body: 4, at: 'qs', name: 'Bbb'}}});
  const both = pile.labels((x, y) => ({x: 960, y: 540 - y * 100}));
  if (both.length !== 1) fail(`two names on one spot should show as one, not ${both.length}`);
  if (play.labels(() => null).length) fail('a name shows for a Smiski that is off the picture');
  play.take({smiskis: [{id: 'owner', name: 'Pip', body: 17, house: 7, state: 'home'}]});
  town.skip(120);
  if (!town.folk[17].show.hidden) fail('your Smiski did not go home');
  else if (keys(8)) fail(`a name shows over a Smiski in its house: "${keys(8)}"`);
  // A camera straight over the town (FT002): a figure is short on the screen,
  // but a named one close under it keeps its name.
  {
    const over = k => (x, y, z) => ({x: 960 + x * k, y: 540 + z * k});
    const top = makeGame(makeLife({seed: 9}));
    top.take({named: {mochi: {body: mochi.body, at: nodeOf(mochi), name: mochi.name}}});
    const near = top.labels(over(NAMES.close + 10)).map(l => l.key).join(' '), off = top.labels(over(8)).map(l => l.key).join(' ');
    if (near !== 'n:mochi') fail(`close up from straight above Mochi's name should show: "${near}"`);
    if (off) fail(`far off from straight above no named one should have a name: "${off}"`);
  }
  if (NAMES.font * 2 * 0.5 < 28) fail(`a name's small letters are ${NAMES.font} stage dots, under 28 TV dots`);
  // FD006: three players' Smiskis side by side 0.6 apart at the close
  // camera's size: all three names show, and no two cover each other by
  // more than a quarter of the smaller one.
  {
    const rowTown = makeLife({seed: 9}), row = makeGame(rowTown), k = NAMES.close + 10;
    const three = [['pip', 'Pip', 3], ['burse', 'Burse', 4], ['mochi', 'Mochi Jr', 5]];
    row.take({smiskis: three.map(([id, name, body]) => ({id, name, body, house: 2, state: 'walk', to: 'fa'}))});
    // The three stand on one line, 0.6 apart, as the picnic sits them.
    three.forEach(([, , b], i) => Object.assign(rowTown.folk[b].show, {x: i * 0.6, z: 0, y: -high(i * 0.6, 0), hidden: false}));
    const flat = (x, y, z) => ({x: 960 + x * k, y: 540 + (z - y) * k});
    const tags = row.labels(flat);
    if (tags.length !== 3) fail(`FD006: ${tags.length} of 3 names side by side show`);
    const boxes = tags.map(t => { const w = t.text.length * NAMES.font * 0.62 + 40, h = NAMES.font * 1.6; return [t.x - w / 2, t.y - h, t.x + w / 2, t.y, w * h, t.text]; });
    for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j], w = Math.min(a[2], b[2]) - Math.max(a[0], b[0]), h = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
      const over = w > 0 && h > 0 ? w * h / Math.min(a[4], b[4]) : 0;
      if (over > 0.25) fail(`FD006: "${a[5]}" covers "${b[5]}" by ${(over * 100).toFixed(0)}% side by side at the close size`);
    }
    const tops = tags.map(t => t.y);
    if (Math.max(...tops) - Math.min(...tops) > NAMES.font * 1.6 * NAMES.stack) fail('FD006: a stacked name is too high over its head');
    console.log(`names side by side: ${tags.map(t => `${t.text}@${t.y.toFixed(0)}`).join(' ')}`);
  }
  console.log(`names: far "${far}", close "${close}"`);
}

// The feast (W003): on a feast day the town walks to the feast's node and
// stays round it, standing and sitting, and every awake player's Smiski is
// among them near the middle. A player's Smiski at home stays home. At
// night most go to bed. When the feast ends, the town goes back to its day.
{
  const town = makeLife({seed: 13}), play = makeGame(town), [fx, fz] = NODES.qs;
  const at = b => Math.hypot(town.folk[b].x - fx, town.folk[b].z - fz);
  const there = () => town.folk.filter(w => !w.hidden && Math.hypot(w.x - fx, w.z - fz) <= FEAST.reach).length;
  town.skip(30);
  play.take({feast: {at: 'qs', last: false}, smiskis: [
    {id: 'pip', name: 'Pip', body: 3, house: 2, state: 'walk', to: 'fa'},
    {id: 'burse', name: 'Burse', body: 4, house: 3, state: 'pier'},
    {id: 'mochi', name: 'Mochi Jr', body: 5, house: 4, state: 'home'}]});
  town.skip(180);   // the far islands are 80 units away, a walk of three minutes
  const came = there();
  if (came < 35) fail(`feast: ${came} of ${CAST.length} are within ${FEAST.reach} of the feast's node three minutes in, not 35`);
  for (const [id, b] of [['pip', 3], ['burse', 4]]) if (town.folk[b].hidden || at(b) > FEAST.near) fail(`feast: ${id}'s Smiski is ${at(b).toFixed(1)} from the middle of the feast, not within ${FEAST.near}`);
  if (!town.folk[5].hidden) fail('feast: a Smiski at home came to the feast');
  const poses = town.doing();
  const sat = town.folk.filter((w, b) => !w.hidden && at(b) <= FEAST.reach && poses[b] === 'sit').length;
  if (!sat) fail('feast: nobody sits at the feast');
  // Nobody at the feast stands in a wall or in the sea, and no two on one spot.
  const here = town.folk.filter(w => !w.hidden && w.last === 'feast' && !w.step?.kind?.startsWith('walk') && Math.hypot(w.x - fx, w.z - fz) <= FEAST.reach);
  for (const w of here) if (high(w.x, w.z) <= SEA + 0.3) fail(`feast: Smiski ${w.id} stands in the sea at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}`);
  for (let i = 0; i < here.length; i++) for (let j = i + 1; j < here.length; j++) if (Math.hypot(here[i].x - here[j].x, here[i].z - here[j].z) < 0.3) fail(`feast: Smiskis ${here[i].id} and ${here[j].id} stand on one spot`);
  // Night: most go to bed, as on any day.
  town.night(1);
  town.skip(120);
  const late = there();
  if (late > 20) fail(`feast: ${late} are still at the feast at night, more than 20`);
  town.night(0);
  // The feast ends: the town goes back to its day.
  play.take({feast: null});
  town.skip(180);
  const after = there();
  if (after > 20) fail(`feast: ${after} are still round the node 3 minutes after the feast ended`);
  console.log(`feast: ${came} came, ${sat} sat; ${late} at night, ${after} after it ended`);
}

// The weekend's event (W004): on the island's Sunday the town gathers at the
// event's node the way it does for the feast. At a fishing contest on the
// pier everyone stands and looks out the one way; at a picnic everyone
// sits. A full message with no `weekend` ends it.
{
  const town = makeLife({seed: 17}), play = makeGame(town);
  const near = (node, reach = FEAST.reach) => town.folk.filter(w => !w.hidden && Math.hypot(w.x - NODES[node][0], w.z - NODES[node][1]) <= reach).length;
  const smiskis = [{id: 'pip', name: 'Pip', body: 3, house: 2, state: 'walk', to: 'fa'}, {id: 'burse', name: 'Burse', body: 4, house: 3, state: 'walk', to: 'qs'}];
  town.skip(30);
  play.take({weekend: {event: 'fishing', at: 'j3'}, smiskis});
  town.skip(180);
  const fishers = near('j3', 12);   // the row runs back along the pier to the quay
  if (fishers < 30) fail(`weekend: ${fishers} of ${CAST.length} are within 12 of the pier's end three minutes into the fishing contest, not 30`);
  let poses = town.doing();
  const row = town.folk.filter((w, b) => !w.hidden && w.last === 'feast' && !w.step?.kind?.startsWith('walk') && Math.hypot(w.x - NODES.j3[0], w.z - NODES.j3[1]) <= 12);
  if (row.some((w) => poses[w.id] === 'sit')) fail('weekend: somebody sits at the fishing contest');
  for (const w of row) if (high(w.x, w.z) <= SEA + 0.3) fail(`weekend: Smiski ${w.id} stands in the sea at ${w.x.toFixed(2)}, ${w.z.toFixed(2)}`);
  for (let i = 0; i < row.length; i++) for (let j = i + 1; j < row.length; j++) if (Math.hypot(row[i].x - row[j].x, row[i].z - row[j].z) < 0.3) fail(`weekend: Smiskis ${row[i].id} and ${row[j].id} stand on one spot`);
  const looks = new Set(row.map(w => Math.round(Math.sin(w.turn) * 2) + ',' + Math.round(Math.cos(w.turn) * 2)));
  if (row.length && looks.size > 2) fail(`weekend: the fishers look ${looks.size} ways, not the one way out to sea`);
  for (const [id, b] of [['pip', 3], ['burse', 4]]) if (!row.includes(town.folk[b])) fail(`weekend: ${id}'s Smiski is not at the fishing contest`);
  // The picnic by the windmill: everyone sits.
  play.take({weekend: {event: 'picnic', at: 'wm2'}, smiskis});
  town.skip(240);
  const eaters = near('wm2');
  if (eaters < 30) fail(`weekend: ${eaters} of ${CAST.length} are within ${FEAST.reach} of the windmill four minutes into the picnic, not 30`);
  poses = town.doing();
  const cloth = town.folk.filter((w, b) => !w.hidden && w.last === 'feast' && !w.step?.kind?.startsWith('walk') && Math.hypot(w.x - NODES.wm2[0], w.z - NODES.wm2[1]) <= FEAST.reach);
  const standing = cloth.filter(w => poses[w.id] !== 'sit').length;
  if (standing > 2) fail(`weekend: ${standing} stand at the picnic, where everyone sits`);
  // Monday: a full message with no weekend ends it.
  play.take({smiskis});
  town.skip(180);
  const after = near('wm2');
  if (after > 20) fail(`weekend: ${after} are still by the windmill 3 minutes after the weekend ended`);
  console.log(`weekend: ${fishers} fished, ${eaters} at the picnic (${standing} standing); ${after} after it ended`);
}

// The close camera and Find (close.js). Every Smiski is found, six times
// from six places round the circle, while the town lives on. The camera
// must never be under the ground or in a house, it must come close, follow
// the Smiski, and see it clear (unless it is indoors) for 97% of all the
// stays and 70% of each. A Smiski in its own doorway is under its roof.
{
  const town = makeLife({seed: 11}), play = makeGame(town);
  let flights = 0, blind = 0, stayed = 0, worst = 0, nearest = 1e9;
  for (let round = 0; round < 6; round++) {
    town.skip(85);
    const turn = round * 60, circle = {turn, tilt: ORBIT.tilt, far: 110, aim: [MIDDLE[0], 2, MIDDLE[1]]};
    const all = town.folk.map((w, b) => ({b, fly: makeClose(() => play.spot(b)), on: 0, seen: 0}));
    for (let t = 0; t < CLOSE.fly * 2 + CLOSE.stay + 1; t += 0.1) {
      town.step(0.1);
      for (const f of all) {
        const p = f.fly.step(0.1, circle);
        if (!p) continue;
        const where = eye(p), why = inside(where);
        if (why) fail(`finding ${f.b} from ${turn} degrees, the camera is ${why} at ${t.toFixed(1)} s`);
        if (closeK(t + 0.1) === 1) {
          f.on++; if (clear(p) || town.folk[f.b].show.hidden) f.seen++;   // nobody sees into a house
          const [x, y, z] = play.spot(f.b), d = Math.hypot(where[0] - x, where[1] - y - CLOSE.up, where[2] - z);
          nearest = Math.min(nearest, d); worst = Math.max(worst, d);
          if (Math.hypot(p.aim[0] - x, p.aim[2] - z) > 0.01) fail(`finding ${f.b}, the camera does not follow it`);
        }
      }
    }
    for (const f of all) {
      flights++; stayed += f.on; blind += f.on - f.seen;
      if (f.on < CLOSE.stay * 10 - 2) fail(`finding ${f.b} stayed close ${(f.on / 10).toFixed(1)} s, not ${CLOSE.stay}`);
      if (f.seen < f.on * 0.7) fail(`finding ${f.b} from ${turn} degrees, a house hid it for ${((f.on - f.seen) / 10).toFixed(1)} of ${f.on / 10} s`);
      if (f.fly.step(0.1, circle) !== null) fail(`finding ${f.b} never ended`);
    }
  }
  // `inside` skips the ground over ROOF, so no ground may be higher.
  for (let x = -100; x <= 110; x += 0.25) for (let z = -70; z <= 40; z += 0.25) if (high(x, z) > ROOF) { fail(`the ground at ${x.toFixed(1)}, ${z.toFixed(1)} is over the close camera's roof ${ROOF}`); break; }
  if (blind > stayed * 0.03) fail(`a house hid the found Smiski for ${(blind / stayed * 100).toFixed(1)}% of the stay, over 3%`);
  if (nearest < CLOSE.far - 0.01 || worst > CLOSE.far + 0.01) fail(`the close camera was ${nearest.toFixed(1)} to ${worst.toFixed(1)} from the Smiski, not ${CLOSE.far}`);
  // Find acts once for each new counter, and not at all with no message.
  const g = makeGame(makeLife({seed: 4})), me = [{id: 'owner', name: 'Pip', body: 17, house: 7, state: 'walk', to: 'qs'}];
  if (g.find() !== null) fail('with no message, Find flies the camera');
  g.take({smiskis: me});
  if (g.find() !== null) fail('a message with no find flies the camera');
  g.take({smiskis: me, find: {n: 3, who: 'owner'}});
  const first = g.find();
  if (!first || first.body !== 17) fail('a new find does not fly to your Smiski');
  else if (first.line !== '') fail(`a find with no line has the line "${first.line}"`);
  g.take({smiskis: me, find: {n: 3, who: 'owner'}});
  if (g.find() !== null) fail('the same find, read again, flies the camera twice');
  g.take({smiskis: me, find: {n: 4, who: 'nobody'}});
  if (g.find() !== null) fail('a find for a Smiski that is not there flies the camera');
  g.take({smiskis: me, find: {n: 5, who: 'owner', line: '  Pip found a shell by the pier. ' + 'x'.repeat(90)}});
  const said = g.find();
  if (!said || !said.line.startsWith('Pip found a shell by the pier.') || said.line.length !== LINE.most) fail(`a find's line should be kept, cut to ${LINE.most} letters: "${said && said.line}"`);
  if (LINE.font * 2 * 0.5 < 28) fail(`the line's small letters are ${LINE.font} stage dots, under 28 TV dots`);
  console.log(`close camera: ${flights} flights, ${CLOSE.far} from the Smiski, a house in the way ${(blind / Math.max(1, stayed) * 100).toFixed(1)}% of the stay`);
}

{
  const all = Object.values(neko.did).reduce((a, b) => a + b, 0) || 1;
  console.log(`TJ: walked ${neko.walked.toFixed(0)} units, on the rim ${(neko.rim / all * 100).toFixed(0)}% of the time, ` +
    Object.entries(neko.did).map(([k, n]) => `${k} ${(n / all * 100).toFixed(0)}%`).join(', '));
  if (seconds >= 600) {
    for (const k of ['walk', 'sit', 'wash', 'nap']) if (!neko.did[k]) fail(`TJ never did "${k}" in ${seconds} s`);
    if (!neko.rim) fail(`TJ never sat on the rim in ${seconds} s`);
    if (neko.walked < seconds * 0.05) fail(`TJ hardly moved: ${neko.walked.toFixed(0)} units in ${seconds} s`);
  }
  // Its own dice: the same seed gives the same cat.
  const a = makeLife({seed: 9}), b = makeLife({seed: 9});
  a.skip(30); b.skip(30);
  if (a.cat.show.x !== b.cat.show.x || a.cat.show.z !== b.cat.show.z) fail('two towns of one seed have TJ in two places');
}
// The town at night (D002): a whole turn of the sky (cycle.js), from minute 5
// of the day to minute 5 of the next. Most of the town is indoors at
// midnight (minute 15), all but a few are out again by mid-morning, and the
// walks home and out again neither pop nor slide.
{
  const town = makeLife({seed: 13}), nightWalks = watchWalks(town, 'at night', 15), outAt = {};
  for (let f = 0; f <= 18000; f++) {
    const m = (5 + f / 900) % 20;
    town.night(phase(m * 60000).dark);
    town.step(1 / 15);
    nightWalks.see(f / 15);
    if (f % 900 === 0) outAt[Math.round(m) % 20] = town.folk.filter(w => !w.hidden).length;
  }
  if (outAt[15] > CAST.length * 0.3) fail(`${outAt[15]} of ${CAST.length} are out of doors at midnight`);
  if (outAt[5] < CAST.length * 0.85) fail(`only ${outAt[5]} of ${CAST.length} are out again by mid-morning`);
  console.log(`out of doors over a turn of the sky (minute:count): ${Object.entries(outAt).map(([m, n]) => m + ':' + n).join(' ')}`);
}
const total = Object.values(seen).reduce((a, b) => a + b, 0);
console.log(`${seconds} s of the town, ${(cost / frames).toFixed(3)} ms a step`);
console.log('share of time:', Object.entries(seen).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${(n / total * 100).toFixed(1)}%`).join(', '));
console.log(`${talks.size} of ${CAST.length} talked at least once; out of doors each minute: ${out.join(' ')}`);
console.log('stride over the drawn legs:', Object.entries(drawn).map(([g, r]) => `${g} ${r.toFixed(2)}`).join(', '));
console.log(bad ? `${bad} things wrong` : 'nothing wrong');
process.exit(bad ? 1 : 0);
