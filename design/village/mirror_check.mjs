// A check of one town on every screen, with no picture and no network: a town
// runs (as town_sim.mjs runs it), its pictures go through mirror.js to a
// second town that only draws them, and the second must show what the first
// shows. Then a player's Smiski is walked by reports, as the Mini's town
// walks it (game.js makeFollow).
//   node design/village/mirror_check.mjs
import {makeLife} from './life.js';
import {makeFollow} from './game.js';
import {pack, changes, packOne, unpackOne, makeMirror, RATE, KEY, LATE} from './mirror.js';

const faults = [];
const ok = (yes, what) => { if (!yes) faults.push(what); };

// A Smiski's picture goes through the short list and comes back the same.
const one = {x: -3.21, z: 14.07, turn: 1.5, pose: 'step', hidden: false, flip: true, ride: false, y: 0.03, lean: 0.06, roll: -0.04, squash: 0.9, bubble: 'talk', carry: 'box', high: 1.2};
ok(JSON.stringify(unpackOne(packOne(one))) === JSON.stringify(one), 'a Smiski changed on its way through the list');
ok(packOne({...one, y: 0, lean: 0, roll: 0, squash: 1, bubble: null, carry: null, flip: false}).length === 5, 'a standing Smiski is not 5 numbers');

// Two towns: `town` lives, `screen` only draws what the pictures say.
const town = makeLife({seed: 7}), screen = makeLife({seed: 99});
// Everything the drawing reads must be in the picture. A new thing a Smiski,
// the cat, the ball or a door shows (life.js `show`, cat.js, folk.js) needs
// a place in mirror.js too, or a web page will not draw it.
const names = o => Object.keys(o).sort().join(' ');
ok(names(town.folk[0].show) === 'bubble carry flip hidden high lean pose ride roll squash turn x y z', `a Smiski shows something mirror.js does not carry: ${names(town.folk[0].show)}`);
ok(names(town.cat.show) === 'pose step tail turn x y z', `the cat shows something mirror.js does not carry: ${names(town.cat.show)}`);
ok(['x', 'z', 'spin', 'ax', 'az'].every(k => k in town.ball), 'the ball lost something mirror.js carries');
ok('open' in town.doors[0] && 'inside' in town.doors[0], 'a door lost something mirror.js carries');
ok('s' in town.train && 'at' in town.train && town.trainRing > 0, 'the train lost something mirror.js carries');
town.skip(60);
const glass = makeMirror(screen);
ok(!glass.take({t: 0, f: {0: packOne(one)}}, 0), 'changes were taken before any whole picture');
const STEP = 1 / 40, shown = [];   // what the town showed, by its own time
let t = 0, was = null, sinceWhole = KEY, worst = 0, wholes = 0, bytes = 0, lines = 0, lastThen = null;
for (let step = 0; step < 40 * 30; step++) {
  town.step(STEP); t += STEP;
  if (step % 2) continue;   // a picture every two steps
  const now = pack(town);
  const msg = !was || sinceWhole >= KEY ? {t, k: 1, ...now} : {t, ...changes(was, now)};
  sinceWhole = msg.k ? 0 : sinceWhole + 2 * STEP; wholes += msg.k ? 1 : 0;
  was = now;
  const line = JSON.stringify(msg);
  bytes += line.length; lines++;
  ok(glass.take(JSON.parse(line), t), 'a picture was not taken');   // the page's clock is the town's here: no wait on the way
  shown.push({t, f: town.folk.map(w => ({...w.show})), d: town.doors.map(d => d.open)});
  // The screen draws LATE behind: compare with what the town showed then.
  glass.show(t);
  const then = shown.find(s => Math.abs(s.t - (t - LATE)) < STEP / 2);
  if (!then) continue;
  lastThen = then;
  screen.folk.forEach((w, i) => {
    const a = w.show, b = then.f[i];
    ok(a.hidden === b.hidden && a.pose === b.pose, `Smiski ${i} shows ${a.pose} for ${b.pose} at ${t.toFixed(2)}`);
    worst = Math.max(worst, Math.hypot(a.x - b.x, a.z - b.z));
  });
  // A door swings 0.6 in LATE, so it is held to what the town showed then, as the Smiskis are.
  ok(screen.doors.length === town.doors.length && screen.doors.every((d, i) => Math.abs(d.open - then.d[i]) < 0.3), `a door is not as the town had it at ${t.toFixed(2)}`);
  while (shown.length > 20) shown.shift();
}
ok(worst < 0.02, `a Smiski was drawn ${worst.toFixed(3)} units from where the town had it`);
ok(wholes >= 29, `only ${wholes} whole pictures in 30 seconds`);
ok(glass.fresh(t) && !glass.fresh(t + 3), 'the news does not go stale after 3 seconds');
// News held back on the way and let through in bursts: the page keeps its own town.
const held = makeMirror(makeLife({seed: 5})), whole = {k: 1, ...pack(town)};
let used = false;
for (let burst = 0; burst < 6; burst++) for (let i = 0; i < 60; i++) { held.take({t: burst * 3 + i / 20, ...whole}, burst * 3 + i * 0.001); used ||= held.fresh(burst * 3 + i * 0.001); }
ok(!used, 'news that comes in bursts was drawn from');
const calm = makeMirror(makeLife({seed: 5}));
for (let i = 0; i < 40; i++) calm.take({t: i / 20, ...whole}, i / 20);
ok(calm.fresh(1.95), 'two seconds of steady news were not drawn from');
const cat = screen.cat.show, real = town.cat.show;
ok(Math.hypot(cat.x - real.x, cat.z - real.z) < 0.3 && cat.pose === real.pose, 'the cat is not where the town has it');
{
  // The doors at the end: the screen was last drawn LATE behind the last picture, so against the town's doors then, and no door forgotten.
  ok(lastThen && screen.doors.length === town.doors.length && screen.doors.every((d, i) => Math.abs(d.open - lastThen.d[i]) < 0.3), 'a door is not as the town has it');
}
{
  // The train: where the town had it LATE ago, give or take the way it went in one picture.
  const ring = town.trainRing, off = Math.abs(((screen.train.s - town.train.s) % ring + ring * 1.5) % ring - ring / 2);
  ok(off < 8 * (LATE + 0.06) + 0.05, `the train is ${off.toFixed(2)} units from where the town has it`);
}

// A player's Smiski, walked by reports to where its page says it stands.
const follow = makeFollow(town), body = 40, w = town.folk[body];
town.drive(body, {state: 'out', to: 'j3'});
const bodies = {owner: {body, state: 'out', to: 'j3'}};
const report = (x, z, more = {}) => ({x, z, aim: 0, vx: 0, vz: 0, go: false, p: 0, c: 'page1', state: 'out', to: 'j3', seq: 1, age: 0, ...more});
follow({owner: report(w.x + 20, w.z)}, bodies, 0);
ok(Math.abs(w.x - (town.folk[body].x)) < 1e-9 && !w.hidden, 'a far report did not put it there');
const far = [w.x, w.z];
follow({owner: report(far[0] + 1.5, far[1], {seq: 2})}, bodies, 0);
for (let i = 0; i < 40 * 3; i++) { follow({owner: report(far[0] + 1.5, far[1], {seq: 2})}, bodies, i / 40); town.step(STEP); }
ok(Math.hypot(w.x - (far[0] + 1.5), w.z - far[1]) < 0.13, `it stopped ${Math.hypot(w.x - (far[0] + 1.5), w.z - far[1]).toFixed(2)} units from the report`);
const stood = [w.x, w.z];
follow({owner: report(stood[0] + 3, stood[1], {seq: 3, state: 'home'})}, bodies, 0);
for (let i = 0; i < 40; i++) town.step(STEP);
ok(Math.hypot(w.x - stood[0], w.z - stood[1]) < 0.01, 'a report made under another order moved it');

console.log(`pictures ${lines}, ${Math.round(bytes / 30)} bytes a second at ${RATE} a second, drawn at most ${worst.toFixed(3)} units off`);
if (faults.length) { console.log([...new Set(faults)].slice(0, 12).join('\n')); process.exit(1); }
console.log('all clear');
