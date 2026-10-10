// The life of the Smiski town: what each of the 50 does, moment by moment.
//
//   const life = makeLife();   then on every frame   life.step(seconds)
//   life.folk[i].show          how to show Smiski i now (folk.js reads it)
//
// Each Smiski has a home, friends and a job, and things it likes more or less
// (company, play, its home, work). When it has nothing to do it picks
// something, the way a person in a game town does:
//   - walk somewhere, sit on a bench, on the rim of the fountain or at the
//     pond, sit on the grass or on the beach, look out over the sea (from the
//     ends of the main street, the back of the island or the pier), watch the
//     skaters, look at a market stall, sit on the swing, go home for a while
//     or call on a friend at home;
//   - go and sit beside a friend who is sitting, and talk;
//   - call a few friends to stand in a ring in the square and talk;
//   - play tag in the park with one or two friends;
//   - work: carry boxes from the hall to two houses with a friend, or sweep
//     the square with the broom from the hall.
// Two friends who pass each other stop and talk. After that they may go on
// together (to a bench, the pond, the view, or into one of their homes) or go
// their own ways. A house's door opens when somebody goes in or comes out,
// and its windows are lit while somebody is in.
// The skaters ride the court: laps, the ramp, the rail, a hop now and then, a
// rest at the edge, and now and then a ride round the town. Those who watch
// cheer when a skater lands a trick. Two Links guard the door of the hall and
// take turns to march round the square. The third Link roams.
//
// This is plain arithmetic and no drawing, so it costs almost nothing: 50
// short lists of steps, and a check three times a second for who is near
// whom. It uses a list of numbers that is the same on every run, so the town
// at a given second is the same every time.
import {NODES, EDGES, PLACES, PARK, RINGS, RESTS, DOORS, HOUSES, HOUSE, HOMES, SKATE, RAMP, RAIL, CAST, SEA, SQUARE, POND, high, dice, wrongAt, wayWrong,
  RAILS, RAILWAY, STATIONS, TRACK, TRAIN, PLATFORM, railAt, seatAt, DECKS, deckAt, isleAt, HAUNTS, HAUNT_STARTS} from './plan.js';
import {makeCat} from './cat.js';
import {ITEM} from './items.js';

const wrap = a => Math.atan2(Math.sin(a), Math.cos(a));
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const gap = (a, b) => Math.hypot(b.x - a.x, b.z - a.z);
const toward = (a, b) => Math.atan2(b.x - a.x, b.z - a.z);   // the turn that faces from a to b
const point = ([x, z], more) => ({x, z, ...more});

// ---- the walks: the shortest way between any two named points ----
const NAMES = Object.keys(NODES), AT = Object.fromEntries(NAMES.map((n, i) => [n, i])), N = NAMES.length;
// Where each spends its day (plan.js HAUNTS): the town's island, or the one
// it goes to. A stroll ends on that island, and it sits only at places
// there. A ride on the train (`trip`) may still take anybody anywhere, and
// then the next thing it does brings it back. `spotIsle` is the island a
// spot is on, and none for a spot on a bridge or a platform.
const HAUNT_OF = {};
for (const [isle, ids] of Object.entries(HAUNTS)) for (const id of ids) HAUNT_OF[id] = isle;
const spotIsle = (x, z) => DECKS.some(d => deckAt(d, x, z) !== null) ? null : isleAt(x, z)?.name || 'town';
const NODE_ISLE = Object.fromEntries(NAMES.map(n => [n, spotIsle(...NODES[n])]));
const PLACE_ISLE = PLACES.map(p => spotIsle(p.at[0], p.at[1])), RING_ISLE = RINGS.map(([x, z]) => spotIsle(x, z));
const far = Array.from({length: N}, () => new Float64Array(N).fill(Infinity));
const hopTo = Array.from({length: N}, () => new Int16Array(N).fill(-1));
const ROOM = {}, NEXT_TO = Object.fromEntries(NAMES.map(n => [n, []]));
for (const [a, b, w] of EDGES) {
  const i = AT[a], j = AT[b];
  far[i][j] = far[j][i] = Math.hypot(NODES[a][0] - NODES[b][0], NODES[a][1] - NODES[b][1]);
  hopTo[i][j] = j; hopTo[j][i] = i;
  ROOM[a + ' ' + b] = ROOM[b + ' ' + a] = w;
  NEXT_TO[a].push(b); NEXT_TO[b].push(a);
}
// The railway (plan.js RAILS): from each platform to the next, the one way
// the train runs. A leg counts as a short walk (the wait) and a tenth of its
// length, so a long way round takes the train and a short one the bridge.
// RAIL_TO names the station a leg ends at.
const RAIL_TO = {};
RAILS.forEach(([a, b, long], k) => {
  const i = AT[a], j = AT[b], cost = 12 + long * 0.1;
  if (cost < far[i][j]) { far[i][j] = cost; hopTo[i][j] = j; }
  RAIL_TO[a + ' ' + b] = (k + 1) % STATIONS.length;
});
for (let i = 0; i < N; i++) { far[i][i] = 0; hopTo[i][i] = i; }
for (let k = 0; k < N; k++) for (let i = 0; i < N; i++) for (let j = 0; j < N; j++)
  if (far[i][k] + far[k][j] < far[i][j]) { far[i][j] = far[i][k] + far[k][j]; hopTo[i][j] = hopTo[i][k]; }
// The named points on the way from a to b (life_check.mjs checks that every
// point can reach every other).
export function route(a, b) {
  const out = [a];
  for (let i = AT[a], j = AT[b]; i !== j && hopTo[i][j] >= 0;) { i = hopTo[i][j]; out.push(NAMES[i]); }
  return out;
}
export const howFar = (a, b) => far[AT[a]][AT[b]];
export const nearestNode = (x, z, from = NAMES) => from.reduce((best, n) => Math.hypot(NODES[n][0] - x, NODES[n][1] - z) < Math.hypot(NODES[best][0] - x, NODES[best][1] - z) ? n : best, from[0]);
// The points of a walk along named points. Each is moved `side` units to the
// walker's own side of the way, as far as that way has room, so two who come
// from opposite ends pass each other.
function lanePoints(names, side) {
  return names.map((n, k) => {
    let nx = 0, nz = 0, room = Infinity;
    for (const [p, q] of [[k - 1, k], [k, k + 1]]) {
      if (p < 0 || q >= names.length) continue;
      const dx = NODES[names[q]][0] - NODES[names[p]][0], dz = NODES[names[q]][1] - NODES[names[p]][1], l = Math.hypot(dx, dz) || 1;
      nx -= dz / l; nz += dx / l;
      room = Math.min(room, ROOM[names[p] + ' ' + names[q]] ?? 0.1);
    }
    const l = Math.hypot(nx, nz) || 1, s = room === Infinity ? 0 : clamp(side, -room, room);
    return {x: NODES[n][0] + nx / l * s, z: NODES[n][1] + nz / l * s, node: n};
  });
}

// ---- how a Smiski moves on foot ----
// speed: units a second. stride: the ground one whole turn of the legs covers
// (two steps), so the feet do not slide. frames: the four pictures of that
// turn, each [pack, shown as a mirror picture or not].
const STEP = [['step', false], ['stand', false], ['step', true], ['stand', false]];
const LUG = [['lug', false], ['carry', false], ['lug', true], ['carry', false]];
export const GAITS = {
  walk: {speed: 0.85, stride: 0.62, frames: STEP},
  run: {speed: 1.55, stride: 0.8, frames: STEP, lean: 0.16},
  lug: {speed: 0.7, stride: 0.55, frames: LUG},
  sweep: {speed: 0.3, stride: 0.42, frames: LUG, sway: 0.4},
  march: {speed: 0.8, stride: 0.6, frames: [['marchL', false], ['guard', false], ['marchR', false], ['guard', false]]},
  ride: {speed: 1.9, stride: 99, frames: [['ride', false]]},
};
const HIGH = {sit: 0.95, hug: 0.98, ride: 1.3};   // how tall a pose is, for a bubble over the head
// Where a player's Smiski waits on the pier, and the way round each house to
// its back. A way is three points: the front corner of one side, the back
// corner of that side, and a spot behind the house. The first side that is
// dry, clear of every house and on one level of the ground is the way; a
// house with none has null, and its Smiski hides at its own door.
const PIER_END = [0, 24.15], PIER_SHORT = [0, 23.3];
export const PIER_SPOTS = PLACES.filter(p => p.near === 'j3').map(p => p.id);   // the town's own two spots at the end
export const HIDE_WAYS = HOUSES.map((h, i) => {
  const k = HOUSE * h.size, f = [Math.sin(h.turn), Math.cos(h.turn)], r = [f[1], -f[0]];
  const hw = (h.kind === 'cap' ? 1.5 : h.w) * k / 2 + 0.45, hd = (h.kind === 'cap' ? 1.5 : h.d) * k / 2 + 0.45;
  const at = (a, b) => [h.x + f[0] * a + r[0] * b, h.z + f[1] * a + r[1] * b], start = DOORS[i].front, level = high(...start);
  const inAny = (x, z) => HOUSES.some(o => {
    const ok = HOUSE * o.size, w = (o.kind === 'cap' ? 1.5 : o.w) * ok / 2 + 0.2, d = (o.kind === 'cap' ? 1.5 : o.d) * ok / 2 + 0.2;
    return Math.abs(x - o.x) < w && Math.abs(z - o.z) < d;
  });
  const fine = (x, z) => high(x, z) > SEA + 0.3 && Math.abs(high(x, z) - level) < 0.12 && !inAny(x, z);
  for (const s of [1, -1]) {
    const way = [at(hd, s * hw), at(-hd, s * hw), at(-hd, s * hw * 0.3)];
    let ok = true;
    [start, ...way].forEach((a, n, all) => {
      const b = all[n + 1];
      if (b) for (let t = 0; t <= 1; t += 0.05) ok = ok && fine(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t);
    });
    if (ok) return way;
  }
  return null;
});
// A player's Smiski steered from the phone's stick (T031): a push under
// `dead` stands still; a full push goes at `speed`, 2.5 times the walk's
// speed (Chris, 2026-10-07: "they need to walk 2.5x faster"), and runs. It
// looks `reach` ahead of its feet, so it stops with its body clear of a
// wall, not half in it. A push with no news for `most` seconds is let go
// (a lost let go).
export const STEER = {dead: 0.15, reach: 0.3, most: 30, speed: GAITS.walk.speed * 2.5};
// The press (T031c2): how near each thing must be for the press to pick it,
// how long the wave lasts, and how long it sits.
// `train`: how near the middle of a platform it must stand to wait for the train.
export const PRESS = {hi: 1.6, sit: 3, pat: 3, kick: 3, wave: 1.6, seconds: 20, train: 2.9};
// The ball in the park (T031c2b): where it lies at first, how far from there
// it may roll, how big it is, how fast a kick sends it, and how quickly it
// slows (its speed falls by this share of itself each second). After `wait`
// seconds lying still away from home it rolls back there at `back` a second
// (F008), so it never lies out of sight for good.
export const BALL = {at: [-2.4, 6.2], room: 2.6, r: 0.15, kick: 3.2, slow: 1.3, wait: 120, back: 0.5};
// The town at night (D002): when the sky is darker than BED (cycle.js `dark`,
// 0 by day and 1 at night) most of the town goes home to sleep, and at
// sunrise they come out, one by one over a minute. A few night owls stay out
// near the lamps: the skaters on their court, the two guards at the hall, and
// the folk whose number is in OWLS. A player's Smiski and a named one do what
// they are told, as by day.
export const BED = 0.4;
export const OWLS = new Set([9, 13, 22, 31, 40]);
// The feast (W003): on a feast day the whole town walks to the feast's node
// and stays round it, standing and sitting, facing the middle. Each one has
// a spot of its own on a spiral out from the node (`step` apart, `turn` is
// the sunflower's angle), so nobody stands on anybody. A player's Smiski
// that is awake takes the first spots, nearest the middle (`inner` of them
// are kept for players); the town takes the rest. `reach` is how far from
// the node still counts as at the feast, and `near` where a player's Smiski
// must be. Night still sends most to bed.
export const FEAST = {reach: 5, near: 2.2, step: 0.62, turn: 2.39996, inner: 4, sit: 3};
// The weekend's event (W004) gathers the town the same way, at the event's
// node: a picnic (everyone sits round the middle), a film night (everyone
// sits and looks the one way, where the sheet stands), a fishing contest (a
// row along the pier, standing, looking out). `gap` is a fisher's space.
export const WEEKEND = {picnic: {sit: true, face: 'middle'}, film: {sit: true, face: 'out'}, fishing: {sit: false, face: 'out', gap: 0.42}};
// The day's moment on the TV (T025): the ways a moment turns out
// (homectl/island.py), each with its own act, and how long the act lasts.
export const ACTS = ['great', 'ok', 'oops'];
export const ACT = 4;
const OWL_DOES = [['rim', 2], ['bench', 2], ['stroll', 1]];   // under the lamps of the square and the street
const SOLO = ['stroll', 'bench', 'rim', 'pond', 'grass', 'beach', 'view', 'watch', 'stall', 'swing', 'home'];   // things done alone: a friend may stop it on the way

export function makeLife({seed = 7} = {}) {
  const rnd = dice(seed), pick = list => list[Math.floor(rnd() * list.length)], span = (a, b) => a + rnd() * (b - a);
  let now = 0, bed = false;
  const events = [];   // where a trick was landed or a tag made, this moment: [x, z]
  const chats = [], games = [];
  const by = PLACES.map(() => null);   // who holds each place
  const rings = RINGS.map(() => false), rests = RESTS.map(() => false);
  let broom = null, crew = null;   // who has the broom, and who carries the boxes
  const inUse = {ramp: false, rail: false};   // one skater at a time on each
  // Each house: how far its door is open (0 to 1), until when it stays open,
  // and how many are in.
  const doors = HOUSES.map(() => ({open: 0, until: -1, inside: 0}));
  const cat = makeCat(seed);   // TJ, in the square (cat.js): its own dice, so the 50 live the same day
  // The ball (BALL): where it is, how fast it rolls, and how far it has turned.
  const ball = {x: BALL.at[0], z: BALL.at[1], vx: 0, vz: 0, spin: 0, ax: 1, az: 0, still: 0, home: false};
  function rollBall(dt) {
    if (ball.home) {
      // On its way home: slow and steady, straight there, no bounce.
      const hx = BALL.at[0] - ball.x, hz = BALL.at[1] - ball.z, d = Math.hypot(hx, hz), go = Math.min(d, BALL.back * dt);
      if (d < 1e-3) { ball.home = false; ball.still = 0; return; }
      ball.x += hx / d * go; ball.z += hz / d * go;
      ball.spin += go / BALL.r; ball.ax = hx / d; ball.az = hz / d;
      return;
    }
    const v = Math.hypot(ball.vx, ball.vz);
    if (v < 0.04) {
      ball.vx = ball.vz = 0;
      ball.still += dt;
      // Asked once each `wait`: a ball with a wall in the way stays put.
      if (ball.still > BALL.wait) { ball.still = 0; ball.home = Math.hypot(ball.x - BALL.at[0], ball.z - BALL.at[1]) > 0.05 && !wayWrong(ball.x, ball.z, ...BALL.at); }
      return;
    }
    ball.still = 0;
    const x = ball.x + ball.vx * dt, z = ball.z + ball.vz * dt;
    // It bounces back, half as fast, off anything nobody can stand in and
    // off the edge of its lawn.
    if (wrongAt(x, z) || Math.hypot(x - BALL.at[0], z - BALL.at[1]) > BALL.room) { ball.vx *= -0.5; ball.vz *= -0.5; }
    else {
      ball.x = x; ball.z = z;
      ball.spin += v * dt / BALL.r; ball.ax = ball.vx / v; ball.az = ball.vz / v;
    }
    const k = Math.exp(-BALL.slow * dt);
    ball.vx *= k; ball.vz *= k;
  }

  // ---- the train (plan.js RAILWAY) ----
  // It runs round the ring and stands RAILWAY.stop seconds at each platform.
  // `s` is how far along the line the engine is, `at` the station it stands
  // at (-1 on the way), `next` the one it runs to, `left` the seconds it
  // still stands, and `seats` who sits in each seat.
  const train = {s: STATIONS[0].s, v: 0, at: 0, next: 1, left: 5, seats: Array(TRAIN.cars * TRAIN.seats.length).fill(null)};
  function runTrain(dt) {
    if (train.at >= 0) {
      train.left -= dt;
      if (train.left > 0) return;
      train.next = (train.at + 1) % STATIONS.length; train.at = -1;
    }
    const to = STATIONS[train.next].s, togo = ((to - train.s) % TRACK.long + TRACK.long) % TRACK.long;
    // As fast as the line allows, and slow enough to stop at the platform.
    train.v = Math.min(RAILWAY.speed, Math.sqrt(2 * RAILWAY.push * togo) + 0.15, train.v + RAILWAY.push * dt);
    const go = train.v * dt;
    if (go >= togo) Object.assign(train, {s: to, v: 0, at: train.next, left: RAILWAY.stop});
    else train.s = (train.s + go) % TRACK.long;
  }
  // Where one stands on a platform when it gets off: beside its seat.
  const alongPlatform = (st, k) => { const turn = railAt(st.s - TRAIN.gap * 1.5)[2]; return [st.at[0] + Math.sin(turn) * k, st.at[1] + Math.cos(turn) * k]; };
  function platformSpot(st, x, z) {
    const turn = railAt(st.s - TRAIN.gap * 1.5)[2];
    return alongPlatform(st, clamp((x - st.at[0]) * Math.sin(turn) + (z - st.at[1]) * Math.cos(turn), -1.6, 1.6));
  }
  // Where one waits for the train: its own spot along the platform, so
  // three who wait do not stand in one another.
  const waitSpot = (st, who) => alongPlatform(st, ((who.id * 0.618) % 1 - 0.5) * 2.8);
  // One moment of a ride. `who.rail` is {seat}: -1 while it waits on the
  // platform of station `from`. It gets on when the train stands there with a
  // seat free (a short hop, `on` from 0 to 1), sits in its seat as the train
  // runs, and gets off when the train stands at a station that `leave` says
  // yes to (a hop down, `off`). true when it stands on that platform.
  function ride(who, from, leave, dt) {
    const r = who.rail ??= {seat: -1};
    who.gait = 'walk';
    if (r.off) {
      r.t = Math.min(1, r.t + dt / r.takes);
      who.x = r.from[0] + (r.to[0] - r.from[0]) * r.t; who.z = r.from[1] + (r.to[1] - r.from[1]) * r.t;
      who.y = r.up + (PLATFORM - r.up) * r.t + 0.5 * r.t * (1 - r.t) - high(who.x, who.z);
      if (r.t < 1) return false;
      who.y = 0; who.rail = null; who.squash = 0.86; who.node = STATIONS[r.at].node;
      return true;
    }
    if (r.seat < 0) {
      const st = STATIONS[from], n = train.at === from && train.left > 1.2 ? train.seats.indexOf(null) : -1;
      const [lx, lz] = railAt(st.s - TRAIN.gap * 1.5);
      who.aim = toward(who, {x: lx, z: lz});   // it looks at the line
      if (n < 0) return false;
      train.seats[n] = who.id;
      const [sx, , sz] = seatAt(train.s, n);
      Object.assign(r, {seat: n, on: 0, from: [who.x, who.z], up: high(who.x, who.z), takes: hopTime(who.x - sx, who.z - sz)});
    }
    const [x, y, z, turn] = seatAt(train.s, r.seat);
    if (r.on < 1) {
      r.on = Math.min(1, r.on + dt / r.takes);
      who.x = r.from[0] + (x - r.from[0]) * r.on; who.z = r.from[1] + (z - r.from[1]) * r.on;
      who.y = r.up + (y - r.up) * r.on + 0.5 * r.on * (1 - r.on) - high(who.x, who.z);
      who.aim = turn;
      return false;
    }
    who.x = x; who.z = z; who.y = y - high(x, z); who.aim = who.turn = turn;
    if (train.at < 0 || !leave(train.at)) return false;
    train.seats[r.seat] = null;
    const to = platformSpot(STATIONS[train.at], x, z);
    Object.assign(r, {off: true, t: 0, seat: -1, at: train.at, from: [x, z], up: y, to, takes: hopTime(to[0] - x, to[1] - z)});
    return false;
  }
  const seated = who => !!who.rail && who.rail.seat >= 0 && who.rail.on >= 1;
  // A hop on or off takes longer to a far seat, so nobody shoots along the platform.
  const hopTime = (dx, dz) => Math.max(0.4, Math.hypot(dx, dz) / 3.2);

  // ---- the 50 ----
  const folk = CAST.map(c => {
    const from = HAUNT_STARTS[c.id];
    if (from) c = {...c, x: from[0], z: from[1], turn: from[2] * Math.PI / 180};
    const who = {
      id: c.id, job: c.job, home: c.home, likes: c.likes, wear: c.wear, friends: new Set(c.friends),
      link: c.job === 'guard' || c.job === 'ranger', haunt: HAUNT_OF[c.id] || 'town',
      x: c.x, z: c.z, y: 0, turn: c.turn, aim: c.turn,
      node: nearestNode(c.x, c.z), place: null, rose: -1, in: null, plan: [], step: null, free: false, carry: null, hidden: false,
      side: 0.12 + rnd() * 0.16, pace: 0.88 + rnd() * 0.22, quiet: 0, last: '', phase: rnd(), gait: 'walk', bob: rnd() * 9, squash: 1, push: 0, cheer: 0,
      rail: null,   // on a platform or on the train: {seat, ...} (see `ride`)
      show: {pose: 'stand', flip: false, x: c.x, y: 0, z: c.z, turn: c.turn, lean: 0, roll: 0, squash: 1, bubble: null, carry: null, hidden: false, high: 1.2, ride: false},
    };
    if (who.job === 'skater') who.sk = {h: c.turn + Math.PI / 2, v: 1.2, vy: 0, air: false, rail: false, spin: 0, lean: 0, land: 0, dir: c.id % 2 ? 1 : -1, stance: 1, lap: 0.72 + rnd() * 0.3};
    return who;
  });
  const friendly = (a, b) => a.friends.has(b.id);
  // What a Smiski shows for a pose it asks for: a skater stays on its board,
  // and a Link has two poses, on guard and on the march.
  const packFor = (who, pose) => who.job === 'skater' ? 'ride' : who.link ? (pose === 'marchL' || pose === 'marchR' ? pose : 'guard') : pose;

  // ---- places ----
  const free = id => by[id] === null;
  const take = (who, id) => { by[id] = who.id; who.place = id; };
  const give = who => { if (who.place !== null && by[who.place] === who.id) by[who.place] = null; who.place = null; };
  // Drop everything: its plan, its place, its part in a talk or a game.
  function clear(who) {
    give(who);
    if (who.in !== null) { doors[who.in].inside--; who.in = null; }
    for (const c of chats) c.members = c.members.filter(m => m !== who);
    for (const g of games) g.players = g.players.filter(p => p !== who);
    who.plan = []; who.step = null; who.free = false;
    who.y = 0; who.hidden = false;
    // One on the train stands on the nearest platform: nobody is left over the water.
    if (who.rail) {
      if (who.rail.seat >= 0) {
        train.seats[who.rail.seat] = null;
        const st = STATIONS.reduce((a, b) => Math.hypot(a.at[0] - who.x, a.at[1] - who.z) < Math.hypot(b.at[0] - who.x, b.at[1] - who.z) ? a : b);
        [who.x, who.z] = platformSpot(st, who.x, who.z); who.node = st.node;
      }
      who.rail = null;
    }
  }
  // May a friend stop it, or call it to join in?
  function isOpen(who) {
    const s = who.step;
    return who.free && !who.hidden && !who.rail && !!s
      && (s.kind === 'walk' ? !s.exact && s.gait === 'walk' && !s.with : s.kind === 'hold' && s.open && who.place === null);
  }
  // Those who can be asked to join: out, alone, walking or standing about.
  // Friends first, then the nearest.
  const askable = (who, range) => folk.filter(o => o !== who && o.job === 'folk' && isOpen(o) && gap(who, o) < range)
    .sort((p, q) => (friendly(who, q) - friendly(who, p)) || gap(who, p) - gap(who, q));

  // ---- the steps a plan is made of ----
  // Walk from one named point to another, then on to the points in `then`.
  // `with` is another Smiski to keep beside, `behind` how far to stay back.
  function walk(who, from, to, then = [], o = {}) {
    let names = route(from, to);
    // One that is already out on a way does not go back to the point it left.
    // (Not where the straight way to the next point is no way at all: beside a
    // bridge it would be over the water.)
    if (o.short && names.length > 1 && gap(who, point(NODES[names[1]])) < howFar(names[0], names[1]) && !wayWrong(who.x, who.z, ...NODES[names[1]])) names = names.slice(1);
    const side = o.with ? -(0.16 + o.with.side) : o.side ?? who.side;   // two who walk together: one on each side of the way
    const lane = lanePoints(names, side), pts = [lane[0]];
    // A leg by train ends in the middle of the next platform. Before it the
    // walker goes through the middle of its platform to its own spot to wait
    // (a straight line from the walk to that spot would cut over the water).
    for (let k = 1; k < names.length; k++) {
      const to = RAIL_TO[names[k - 1] + ' ' + names[k]];
      if (to !== undefined) {
        const from = STATIONS[(to + STATIONS.length - 1) % STATIONS.length];
        if (pts[pts.length - 1].rail === undefined) {
          Object.assign(pts[pts.length - 1], {x: from.at[0], z: from.at[1]});
          pts.push(point(waitSpot(from, who)));
        }
        Object.assign(lane[k], {x: NODES[names[k]][0], z: NODES[names[k]][1], rail: to});
      }
      pts.push(lane[k]);
    }
    return {kind: 'walk', pts: [...pts, ...then.map(p => point(p))], i: 0, gait: o.gait || 'walk', with: o.with || null, behind: o.behind ?? 0.35};
  }
  const walkTo = (who, to, then, o = {}) => walk(who, who.node, to, then, {short: who.place === null && who.rose !== now, ...o});
  const along = (pts, gait, more) => ({kind: 'walk', pts, i: 0, gait, exact: true, ...more});   // straight through these points, round nobody
  const hold = (pose, seconds, more) => ({kind: 'hold', pose, for: seconds, open: true, look: 'idle', ...more});
  // Get up from the place it holds. The place is free at once; a seat is
  // left with a hop.
  function leave(who) {
    if (who.place === null) return [];
    const p = PLACES[who.place];
    give(who);
    who.rose = now;
    return [...(p.pose === 'perch' ? [{kind: 'hop', to: p.via}] : []), {kind: 'call', fn: w => { w.node = p.near; }}];
  }
  // Go to a place and stay there for a while, in its pose.
  function goPlace(who, id, seconds, o = {}) {
    const p = PLACES[id], seat = p.pose === 'perch';
    const steps = [walk(who, o.from || who.node, p.near, [seat ? p.via : p.at], {short: !o.from && who.place === null && who.rose !== now, with: o.with})];
    take(who, id);
    steps.push(seat ? {kind: 'hop', to: p.at, turn: p.turn} : {kind: 'face', to: p.turn});
    steps.push(hold(packPose(who, p.pose), seconds, {chat: o.chat || null, bound: !!o.chat, open: !o.chat,
      look: p.kind === 'watch' ? 'skaters' : p.kind === 'grass' && rnd() < 0.3 ? 'nap' : 'idle'}));
    return steps;
  }
  const packPose = (who, pose) => who.link ? 'stand' : pose;
  // Through a door, a while inside, and out again. `inside` runs in there.
  // The door is open while one walks through it.
  function door(house, seconds, inside, gait = 'walk') {
    const d = DOORS[house];
    return [along([point(d.at), point(d.inside)], gait, {door: house}), {kind: 'hide', for: seconds, fn: inside, house},
      along([point(d.at), point(d.front, {node: 'h' + house})], 'walk', {door: house})];
  }

  // Through its own door to sleep: it stays in while the town sleeps, and
  // comes out at sunrise, each one at its own time in the first minute.
  function sleep(house) {
    const d = DOORS[house];
    return [along([point(d.at), point(d.inside)], 'walk', {door: house}), {kind: 'hide', night: true, house},
      along([point(d.at), point(d.front, {node: 'h' + house})], 'walk', {door: house})];
  }

  // ---- talking ----
  // A talk starts when two of its members are ready (each stands or sits in
  // its place for it), and then runs for `seconds`. One member at a time
  // talks, and the others listen.
  function talk(members, seconds) {
    const c = {members: [...members], need: seconds, start: null, end: 0, speaker: null, swap: 0, wait: now + 150, over: false};
    chats.push(c);
    return c;
  }
  function tickChats() {
    for (let i = chats.length - 1; i >= 0; i--) {
      const c = chats[i], here = c.members.filter(m => m.step && m.step.chat === c);
      if (c.start === null) {
        if (here.length >= 2) { c.start = now; c.end = now + c.need; }
        else if (now > c.wait || c.members.length < 2) c.over = true;
      } else if (now > c.end || here.length < 2) c.over = true;
      if (!c.over && c.start !== null && now >= c.swap) {
        const others = here.filter(m => m !== c.speaker);
        c.speaker = pick(others);
        c.swap = now + span(1.6, 4.2);
      }
      if (c.over) chats.splice(i, 1);
    }
  }
  // Start a talk with one who already sits or stands in a place.
  function talkWith(pal, c) {
    pal.step.chat = c; pal.step.open = false;
    pal.step.until = Math.max(pal.step.until ?? now + pal.step.for, now + 70);
  }
  // Free to be asked to talk: it holds still, talks with nobody, and it is not
  // on its way to bed.
  const alone = o => o.step && o.step.kind === 'hold' && !o.step.chat && (!bed || up(o));
  // Who stays up at night: the owls, the skaters, the guards, a player's Smiski.
  const up = o => OWLS.has(o.id) || o.job === 'guard' || o.job === 'skater' || !!o.order;
  // Two who meet on the way stop, turn to each other, and talk. Then they go
  // on together, or each goes its own way.
  function meet(a, b) {
    clear(a); clear(b);
    const c = talk([a, b], span(7, 15));
    a.quiet = b.quiet = now + span(35, 70);
    for (const [w, o] of [[a, b], [b, a]]) w.plan = [{kind: 'face', at: o}, hold('stand', 1.5, {chat: c, bound: true, open: false, wave: w === a ? 1.2 : 0})];
    // Or both go into the home of one of them, and come out one after the other.
    if (rnd() < 0.2 && a.job === 'folk' && b.job === 'folk') {
      const long = span(20, 50);
      a.plan.push(walkTo(a, 'h' + a.home), ...door(a.home, long));
      b.plan.push(walkTo(b, 'h' + a.home, [], {with: a, behind: 0.7}), ...door(a.home, long + span(1.5, 3)));
      return;
    }
    if (rnd() < 0.5 && a.job === 'folk' && b.job === 'folk') {
      const two = PLACES.filter(p => p.next !== undefined && p.kind !== 'grass' && free(p.id) && free(p.next));
      if (two.length) {
        const p = pick(two), c2 = talk([a, b], span(20, 45)), long = span(30, 60);
        a.plan.push(...goPlace(a, p.id, long, {chat: c2}));
        b.plan.push(...goPlace(b, p.next, long, {chat: c2, with: a}));
        return;
      }
    }
    for (const w of [a, b]) w.plan.push(hold('stand', span(0.4, 1.5), {open: false}));
  }

  // ---- what to do next ----
  const LEISURE = [
    ['stroll', 3], ['bench', 1.6], ['rim', 1.1], ['pond', 1.2], ['grass', 1.4], ['beach', 1.6], ['view', 1.7], ['watch', 1.3], ['stall', 0.9], ['swing', 0.5], ['home', 2.0],
    ['visit', 2.4], ['ring', 1.0], ['tag', 0.9], ['deliver', 0.8], ['sweep', 0.5], ['trip', 1.5],
  ];
  // Where a ride on the train ends: a few points near each platform.
  const TRIP_ENDS = {town: ['bb0', 'r6', 'vr', 'l9'], key: ['pk2', 'pk3', 'pk4', 'kb0'], far: ['fv3', 'fv4', 'fv2', 'fb0'], city: ['cp1', 'c21', 'ck0', 'cw0', 'cp3']};
  const LIKES = {home: 'home', visit: 'talk', ring: 'talk', tag: 'play', deliver: 'work', sweep: 'work'};
  function sitSomewhere(who, kind) {
    const spots = PLACES.filter(p => p.kind === kind && free(p.id) && PLACE_ISLE[p.id] === who.haunt && (!who.link || p.pose === 'stand'));
    if (!spots.length) return false;
    // Rather beside a friend who is already there.
    const beside = spots.filter(p => p.next !== undefined && by[p.next] !== null && friendly(who, folk[by[p.next]]));
    const p = beside.length && rnd() < 0.8 ? pick(beside) : pick(spots);
    const seconds = kind === 'watch' ? span(20, 45) : kind === 'view' ? span(15, 35) : span(25, 70);
    const pal = p.next !== undefined && by[p.next] !== null ? folk[by[p.next]] : null;
    const c = pal && alone(pal) && pal.place === p.next && (friendly(who, pal) || rnd() < 0.4) ? talk([who, pal], span(15, 35)) : null;
    if (c) talkWith(pal, c);
    who.plan = [...leave(who), ...goPlace(who, p.id, seconds, {chat: c})];
    if (c) who.plan[who.plan.length - 1].bound = false;   // it stays a while after the talk
    return true;
  }
  const DO = {
    stroll(who) {
      // Not a door and not the ring round the fountain: nobody stops in the way there.
      const ends = NAMES.filter(n => !n.startsWith('h') && !n.startsWith('q') && NODE_ISLE[n] === who.haunt);
      const end = pick(ends.filter(n => howFar(who.node, n) > 5).length ? ends.filter(n => howFar(who.node, n) > 5) : ends);
      who.plan = [...leave(who), walkTo(who, end), hold('stand', span(1.5, 5), {look: rnd() < 0.4 ? 'about' : 'idle'})];
      return true;
    },
    bench: who => sitSomewhere(who, 'bench'), rim: who => sitSomewhere(who, 'rim'), pond: who => sitSomewhere(who, 'pond'),
    grass: who => sitSomewhere(who, 'grass'), beach: who => sitSomewhere(who, 'beach'), stall: who => sitSomewhere(who, 'stall'), swing: who => sitSomewhere(who, 'swing'), view: who => sitSomewhere(who, 'view'), watch: who => sitSomewhere(who, 'watch'),
    // A ride on the train: to the nearest platform, round to another one,
    // and a look about there.
    trip(who) {
      if (who.link) return false;
      const a = STATIONS.reduce((p, q) => howFar(who.node, p.node) <= howFar(who.node, q.node) ? p : q);
      if (howFar(who.node, a.node) > 48) return false;
      const b = pick(STATIONS.filter(st => st !== a));
      who.plan = [...leave(who), walkTo(who, a.node), walk(who, a.node, b.node), walk(who, b.node, pick(TRIP_ENDS[b.name])), hold('stand', span(2, 6), {look: 'about'})];
      return true;
    },
    // Its own home, or now and then the home of a friend.
    home(who) {
      if (who.haunt !== 'town' && rnd() < 0.85) return false;   // one that spends its day on another island seldom goes home before bed
      const pals = [...who.friends].map(id => folk[id]).filter(o => o.job === 'folk' && o.home !== who.home);
      const house = !who.link && pals.length && rnd() < 0.25 ? pick(pals).home : who.home;
      who.plan = [...leave(who), walkTo(who, 'h' + house), ...door(house, span(20, 60)), hold('stand', span(1, 3), {wave: rnd() < 0.3 ? 1.5 : 0})];
      return true;
    },
    // Go and sit beside a friend who sits alone, and talk.
    visit(who) {
      if (who.link) return false;
      const pals = folk.filter(o => friendly(who, o) && o.place !== null && PLACE_ISLE[o.place] === who.haunt && PLACES[o.place].next !== undefined && free(PLACES[o.place].next) && alone(o) && o.step.pose !== 'stand');
      if (!pals.length) return false;
      const pal = pick(pals), c = talk([who, pal], span(20, 45));
      talkWith(pal, c);
      who.plan = [...leave(who), ...goPlace(who, PLACES[pal.place].next, 70, {chat: c})];
      return true;
    },
    // Call friends to stand in a ring in a corner of the square, and talk.
    ring(who) {
      const i = rings.findIndex((taken, k) => !taken && RING_ISLE[k] === who.haunt), pals = askable(who, 12).slice(0, 1 + Math.floor(rnd() * 2));
      if (i < 0 || !pals.length) return false;
      const team = [who, ...pals], c = talk(team, span(25, 45)), [cx, cz] = RINGS[i], node = nearestNode(cx, cz);
      rings[i] = true;
      team.forEach((w, k) => {
        const a = k / team.length * Math.PI * 2 + 0.5, lead = w === who ? leave(w) : (clear(w), []);
        w.plan = [...lead, walkTo(w, node, [[cx + Math.sin(a) * 0.62, cz + Math.cos(a) * 0.62]]), {kind: 'face', toPoint: [cx, cz]},
          hold('stand', 2, {chat: c, bound: true, open: false}), {kind: 'call', fn: () => { rings[i] = false; }}];
      });
      return true;
    },
    // Tag in the park: one chases and the others run. A touch swaps them.
    tag(who) {
      if (who.link || games.length || who.haunt !== 'town') return false;
      const pals = askable(who, 14).filter(o => gap(o, {x: -4, z: 5}) < 11).slice(0, 1 + (rnd() < 0.5 ? 1 : 0));
      if (!pals.length) return false;
      const players = [who, ...pals], g = {players, it: null, caught: null, start: null, end: 0, rest: 0, wait: now + 40};
      games.push(g);
      for (const w of players) {
        const lead = w === who ? leave(w) : (clear(w), []);
        w.plan = [...lead, walkTo(w, nearestNode(w.x, w.z, PARK), [], {gait: 'run'}), {kind: 'tag', game: g}, hold('wave', 1.4, {open: false, cheer: true}), hold('stand', span(1, 3), {open: false})];
      }
      return true;
    },
    // Work with a friend: carry boxes from the hall to two houses.
    deliver(who) {
      if (who.link || crew || who.haunt !== 'town') return false;
      const mate = askable(who, 14)[0];
      if (!mate) return false;
      const lead = leave(who);
      clear(mate);
      crew = [who, mate];
      const houses = [...HOMES].sort(() => rnd() - 0.5).slice(0, 2), c = talk(crew, span(5, 9));
      for (const [w, o] of [[who, mate], [mate, who]]) {
        const tail = w === mate ? {with: o, behind: 0.8} : {};   // the mate walks behind
        const steps = [...(w === who ? lead : []), walkTo(w, 'h0', [], w === mate ? {with: o} : {})];
        for (const h of houses) steps.push(
          ...door(0, w === who ? 1.6 : 2.3, x => { x.carry = 'crate'; }),
          walk(w, 'h0', 'h' + h, [], {gait: 'lug', ...tail}),
          ...door(h, w === who ? 1.8 : 2.5, x => { x.carry = null; }, 'lug'),
          walk(w, 'h' + h, 'h0', [], w === mate ? {with: o} : {}));
        steps.push({kind: 'face', at: o}, hold('stand', 2, {chat: c, bound: true, open: false}), {kind: 'call', fn: () => { crew = null; }});
        w.plan = steps;
      }
      return true;
    },
    // Take the broom from the hall, sweep once round the square, put it back.
    sweep(who) {
      if (who.link || broom || who.haunt !== 'town') return false;
      broom = who;
      const lap = ['qn', 'qne', 'qe', 'qse', 'qs', 'qsw', 'qw', 'qnw', 'qn'];
      who.plan = [...leave(who), walkTo(who, 'h0'), ...door(0, 1.5, w => { w.carry = 'broom'; }),
        walk(who, 'h0', 'qn', [], {gait: 'lug', side: 0}), {kind: 'walk', pts: lanePoints(lap, -0.2), i: 0, gait: 'sweep'},
        walk(who, 'qn', 'h0', [], {gait: 'lug', side: 0}), ...door(0, 1.5, w => { w.carry = null; broom = null; }, 'lug')];
      return true;
    },
  };
  function decide(who) {
    if (who.order) return orderPlan(who);
    if (who.keep && who.job === 'folk') return keepPlan(who);
    if (who.job === 'guard') return guardPlan(who);
    if (who.job === 'skater') return skatePlan(who);
    if (bed && !up(who)) { who.plan = [...leave(who), walkTo(who, 'h' + who.home), ...sleep(who.home)]; who.last = 'home'; who.free = false; return; }
    if (feastAt) return feastPlan(who, FEAST.inner + who.id);
    const choices = (bed && OWLS.has(who.id) ? OWL_DOES : who.link ? [['stroll', 3], ['view', 1.2], ['watch', 1.4], ['beach', 0.6]] : LEISURE)
      .map(([k, w]) => [k, w * (LIKES[k] ? who.likes[LIKES[k]] : 1) * (k === who.last ? 0.15 : 1)]);
    const sum = choices.reduce((s, [, w]) => s + w, 0);
    for (let tries = 0; tries < 6; tries++) {
      let r = rnd() * sum, k = choices[0][0];
      for (const [name, w] of choices) { if ((r -= w) <= 0) { k = name; break; } }
      if (DO[k](who)) { who.last = k; who.free = SOLO.includes(k); return; }
    }
    DO.stroll(who); who.last = 'stroll'; who.free = true;
  }

  // ---- a player's Smiski: the game (game.js) says what it does ----
  // It is one of the 50, so the count stays. It does only what it is told,
  // and nobody stops it on the way or calls it to join in.
  //   home      in its house
  //   walk      to the point `to`, then it looks about there
  //   pier      at the end of the pier, looking out to sea
  //   hide      behind its house, peeking out
  //   ferry     away: off the end of the pier, and gone
  // `practise` and `out` are a walk for now (to `to`, or to its door).
  const LONG = 1e9;   // a told Smiski stays until it is told something else
  function orderPlan(who) {
    const o = who.order, front = 'h' + who.home, plan = [];
    who.free = false;
    // Out behind its house: back round the house to the door first, never through it.
    if (who.round) {
      plan.push(along([...who.round].reverse().map(p => point(p)).concat([point(NODES[front], {node: front})]), 'walk'), {kind: 'call', fn: w => { w.round = null; }});
      who.node = front;
    }
    if (feastAt && !['ferry', 'home', 'hide'].includes(o.state)) {
      // The feast wins the day: an awake one takes a spot near the middle, in the order of the bodies.
      const awake = folk.filter(w => w.order && !['ferry', 'home', 'hide'].includes(w.order.state)).map(w => w.id).sort((a, b) => a - b);
      return feastPlan(who, awake.indexOf(who.id), plan);
    }
    if (o.with.length && o.state !== 'ferry' && o.state !== 'home') {
      plan.push(...togetherPlan(who, o));
    } else if (o.state === 'ferry') {
      if (!who.hidden) plan.push(walkTo(who, 'j3', [PIER_END]), {kind: 'face', to: 0}, hold('wave', 1.6, {open: false, wave: 1.6}));
      plan.push({kind: 'hide', for: LONG});
    } else if (o.state === 'home') {
      plan.push(walkTo(who, front), ...door(who.home, LONG));
    } else if (o.state === 'pier') {
      // One of the two spots at the very end, if one is free; or just short of them.
      const spot = PIER_SPOTS.find(free);
      if (spot === undefined) plan.push(walkTo(who, 'j3', [PIER_SHORT]), {kind: 'face', to: 0}, hold('stand', LONG, {open: false}));
      else plan.push(...goPlace(who, spot, LONG));
    } else if (o.state === 'hide' && HIDE_WAYS[who.home]) {
      const way = HIDE_WAYS[who.home];
      plan.push(walkTo(who, front), along(way.map(p => point(p)), 'walk'), {kind: 'call', fn: w => { w.round = way; }},
        {kind: 'face', to: HOUSES[who.home].turn + Math.PI}, hold('stand', LONG, {open: false, look: 'about'}));
    } else {
      const to = o.state !== 'hide' && NODES[o.to] ? o.to : front;
      plan.push(walkTo(who, to), hold('stand', o.state === 'hide' ? LONG : 30, {open: false, look: 'about'}));
    }
    who.plan = plan;
  }
  // Two or three players' Smiskis together (W002). Each one in the group
  // has a rank (the bodies in order), so all of them work out the same
  // spots round the point `to` with nobody told twice. `sit` takes the
  // seats nearest the point, one each, and stands when there are too few.
  // `walk` stands side by side, looking the same way. Everything else
  // stands in a ring, facing the middle, and waves now and then. The hold
  // is short and the plan comes round again, so the wave repeats.
  // W002b: `skate` rides a lap of 8 points round the point, each one
  // starting at its own point of the lap (one with a ride from the Closet
  // glides on it, the others run). `picnic` and `fish` sit on the ground
  // side by side, facing the open side (the way the ground falls most:
  // the sea, the pond, the field). A chat's ring keeps off the skate court.
  const TOGETHER = {ring: 0.55, side: 0.6, seats: 3, hold: [6, 14], wave: 1.6, lap: 1.1, laps: 8, open: 1.5, court: 0.3};
  const rides = who => Object.values(who.wear || {}).flat().some(id => ITEM[id] && ITEM[id].slot === 'ride');
  const clearSpot = (nx, nz, x, z) => high(x, z) > SEA + 0.3 && !wayWrong(nx, nz, x, z);
  // The way out of 8 where the ground falls most (the water, the view).
  function openTurn(nx, nz) {
    let best = 0, low = Infinity;
    for (let k = 0; k < 8; k++) {
      const a = k * Math.PI / 4, x = nx + Math.sin(a) * TOGETHER.open, z = nz + Math.cos(a) * TOGETHER.open;
      if (wayWrong(nx, nz, x, z)) continue;
      const h = high(x, z);
      if (h < low) { low = h; best = a; }
    }
    return best;
  }
  // A ring's middle pushed off the skate court, so nobody chats on it.
  function offCourt(nx, nz) {
    const pad = TOGETHER.ring + TOGETHER.court, dx = nx - SKATE.x, dz = nz - SKATE.z, hw = SKATE.w / 2 + pad, hd = SKATE.d / 2 + pad;
    if (Math.abs(dx) >= hw || Math.abs(dz) >= hd) return [nx, nz];
    const out = Math.abs(dz) / hd >= Math.abs(dx) / hw ? [nx, SKATE.z + Math.sign(dz || 1) * hd] : [SKATE.x + Math.sign(dx || 1) * hw, nz];
    return clearSpot(nx, nz, ...out) ? out : [nx, nz];
  }
  function togetherPlan(who, o) {
    const to = NODES[o.to] ? o.to : 'h' + who.home, [nx, nz] = NODES[to];
    const group = [who.id, ...o.with].sort((a, b) => a - b), rank = group.indexOf(who.id), n = group.length;
    // One who sits looks out the one way (the `about` look sways the body).
    const rest = (pose = 'stand', wave = true) => hold(pose, span(...TOGETHER.hold), {open: false, look: pose === 'stand' ? 'about' : 'idle', wave: wave && rnd() < 0.5 ? TOGETHER.wave : 0});
    if (o.does === 'sit') {
      const seats = PLACES.filter(p => (p.pose === 'sit' || p.pose === 'perch') && (free(p.id) || group.includes(by[p.id])) && Math.hypot(p.at[0] - nx, p.at[1] - nz) < TOGETHER.seats)
        .sort((p, q) => Math.hypot(p.at[0] - nx, p.at[1] - nz) - Math.hypot(q.at[0] - nx, q.at[1] - nz));
      const seat = seats[rank];
      if (seat && (free(seat.id) || by[seat.id] === who.id)) return who.place === seat.id ? [rest()] : goPlace(who, seat.id, LONG);
    }
    if (o.does === 'skate') {
      const pts = [];
      for (let k = 0; k <= TOGETHER.laps; k++) {
        const a = ((k % TOGETHER.laps) / TOGETHER.laps + rank / n) * Math.PI * 2, p = [nx + Math.sin(a) * TOGETHER.lap, nz + Math.cos(a) * TOGETHER.lap];
        if (!clearSpot(nx, nz, ...p)) break;
        pts.push(p);
      }
      if (pts.length > TOGETHER.laps) {
        const lap = along(pts.map(p => point(p)), rides(who) ? 'ride' : 'run');
        return Math.hypot(who.x - pts[0][0], who.z - pts[0][1]) < 0.3 ? [lap] : [walkTo(who, to, [pts[0]]), lap];
      }
    }
    let spot, face, pose = 'stand';
    if (o.does === 'walk') {
      spot = [nx + (rank - (n - 1) / 2) * TOGETHER.side, nz];
      face = {kind: 'face', to: 0};
    } else if (o.does === 'picnic' || o.does === 'fish') {
      // Side by side across the open way, all looking out along it. One who
      // fishes by the pond looks at the pond.
      const pond = o.does === 'fish' && Math.hypot(nx - POND.x, nz - POND.z) < POND.r + 2;
      const a = pond ? Math.atan2(POND.x - nx, POND.z - nz) : openTurn(nx, nz), k = rank - (n - 1) / 2;
      spot = [nx + Math.cos(a) * k * TOGETHER.side, nz - Math.sin(a) * k * TOGETHER.side];
      face = {kind: 'face', to: a};
      pose = packPose(who, 'sit');
    } else {
      const [cx, cz] = offCourt(nx, nz), a = 0.7 + rank * Math.PI * 2 / n;
      spot = [cx + Math.sin(a) * TOGETHER.ring, cz + Math.cos(a) * TOGETHER.ring];
      face = {kind: 'face', to: a + Math.PI};
    }
    // A spot in a wall or in the sea: stand at the point itself instead.
    if (!clearSpot(nx, nz, ...spot)) spot = [nx, nz];
    const there = Math.hypot(who.x - spot[0], who.z - spot[1]) < 0.05;
    const stay = rest(pose, o.does !== 'fish');
    return there ? [face, stay] : [walkTo(who, to, [spot]), face, stay];
  }
  // The feast (W003). `feastSpot` is spot `k` on the spiral out from the
  // feast's node, turned round the node up to three times to find clear
  // ground, or the node itself.
  let feastAt = null, feastKind = 'feast';   // the node of the feast or the weekend's event, and which it is
  function feastSpot(k, nx, nz) {
    if (feastKind === 'fishing') {
      // A row back along the pier from its end, a fisher each `gap`, one on
      // each side of the way in turn. The way runs toward the open side of
      // the node (the quay), since the other side is the sea.
      const a = openTurn(nx, nz), d = Math.ceil((k + 1) / 2) * WEEKEND.fishing.gap, s = (k % 2 ? 1 : -1) * 0.3;
      const p = [nx + Math.sin(a) * d + Math.cos(a) * s, nz + Math.cos(a) * d - Math.sin(a) * s];
      if (clearSpot(nx, nz, ...p)) return p;
    }
    const r = FEAST.step * Math.sqrt(k + 1);
    for (let t = 0; t < 4; t++) {
      const a = k * FEAST.turn + t * 1.9;
      const p = [nx + Math.sin(a) * r, nz + Math.cos(a) * r];
      if (clearSpot(nx, nz, ...p)) return p;
    }
    return [nx, nz];
  }
  // Walk to spot `k` of the feast and stay there facing the middle, standing
  // or sitting on the ground (one in `FEAST.sit`), with a wave now and then.
  // The hold is short and the plan comes round again, so the wave repeats.
  // `first` are steps that come before the walk (a player's way out from behind its house).
  function feastPlan(who, k, first = []) {
    const [nx, nz] = NODES[feastAt], spot = feastSpot(k, nx, nz), ev = WEEKEND[feastKind];
    const sits = ev ? ev.sit : k % FEAST.sit === 1;
    const pose = sits ? packPose(who, 'sit') : 'stand';
    // Fishers look out to sea, the back of the open way; a film's crowd looks up the open way, where the sheet stands.
    const out = ev && ev.face === 'out';
    const face = {kind: 'face', to: out ? openTurn(nx, nz) + (feastKind === 'fishing' ? Math.PI : 0) : toward({x: spot[0], z: spot[1]}, {x: nx, z: nz})};
    const stay = hold(pose, span(...TOGETHER.hold), {open: false, look: pose === 'stand' && !out ? 'about' : 'idle', wave: !out && rnd() < 0.3 ? TOGETHER.wave : 0});
    who.free = false; who.last = 'feast';
    const there = Math.hypot(who.x - spot[0], who.z - spot[1]) < 0.05;
    who.plan = there ? [face, stay] : [...first, ...leave(who), walkTo(who, feastAt, [spot]), face, stay];
  }
  // The feast begins at node `at`, or ends with null. Those who stand or sit
  // about drop what they do and plan again; a walk, a talk, a game or a ride
  // on the train ends first.
  // `kind` is `feast`, or the weekend's event (`picnic`, `film`, `fishing`).
  function setFeast(at, kind = 'feast') {
    const next = NODES[at] ? at : null, nextKind = WEEKEND[kind] ? kind : 'feast';
    if (next === feastAt && (next === null || nextKind === feastKind)) return;
    feastAt = next; feastKind = nextKind;
    for (const who of folk) {
      if (who.hidden || who.in !== null || who.rail || !who.step || who.step.kind !== 'hold' || who.step.chat) continue;
      if (who.job !== 'folk' || who.keep) continue;
      release(who); clear(who);
      if (who.order) orderPlan(who);
    }
  }
  // Give back what a Smiski holds before its plan is thrown away: the
  // `call` steps left in the plan free the ramp, a rest at the court or a
  // corner of the square; and the broom and the boxes are let go.
  function release(who) {
    for (const s of [...who.plan]) if (s.kind === 'call') s.fn(who);   // a copy: one call adds steps to the plan
    if (broom === who) broom = null;
    if (crew && crew.includes(who)) crew = null;
  }
  // Tell Smiski `i` what to do. A new order stops what it does now; the
  // same order again changes nothing.
  // `with` (W002) is the bodies of the friends it is with today, and `does`
  // what they do together (`chat`, `walk`, `sit`; the rest stand for now).
  function drive(i, {state = 'walk', to = null, house = null, wear = null, with: pals = null, does = null} = {}) {
    const who = folk[i];
    if (!who.order) {
      // It leaves the town's own life: no job, no friends, no board.
      release(who);
      Object.assign(who, {job: 'folk', link: false, friends: new Set(), carry: null});
      delete who.sk;
    }
    if (wear) who.wear = wear;
    const moved = house !== null && HOMES.includes(house) && house !== who.home;
    if (moved) who.home = house;
    const group = Array.isArray(pals) ? pals.filter(b => Number.isInteger(b) && b !== i && folk[b]) : [];
    const key = group.length ? [...group].sort((a, b) => a - b).join() + ':' + does : '';
    if (!moved && who.order && who.order.state === state && who.order.to === to && who.order.key === key) return;
    const first = !who.order, inside = who.in;
    if (who.step && who.step.kind === 'steer') { who.node = nearestNode(who.x, who.z); who.stick = null; }
    clear(who);
    who.order = {state, to, with: group, does, key};
    // Away from the start: it is not on the island, and comes back by the pier.
    if (first && state === 'ferry') { who.x = PIER_END[0]; who.z = PIER_END[1]; who.node = 'j3'; who.hidden = true; }
    else if (inside !== null) who.node = 'h' + inside;
    orderPlan(who);
    // In a house: out through its door first.
    if (inside !== null && !who.hidden) who.plan.unshift(along([point(DOORS[inside].at), point(DOORS[inside].front, {node: 'h' + inside})], 'walk', {door: inside}));
  }

  // Steer Smiski `i` (T031, given out as `steer`): `way` is [x, z] on the ground, of length 0 to 1,
  // or null to let go. Only a player's Smiski that is out can be steered. It
  // leaves what it was doing and walks the way it is pushed, and where the
  // way is the sea, a house or a wall it stops (plan.js `wayWrong`, the test
  // map_check.mjs uses). After let go it stands where it is until the game
  // gives it a new order.
  function stickTo(i, way) {
    const who = folk[i];
    if (!who || !who.order || who.hidden) return;
    if (!way) { who.stick = null; return; }
    const k = Math.min(1, Math.hypot(way[0], way[1]));
    // On the train, or waiting for it: a push says "off at the next platform"
    // (or "no train after all"). Not in the first second, while the hand that
    // pressed Do may still hold the stick.
    if (who.step && who.step.kind === 'train') { if (k >= STEER.dead && now - who.step.since > 1) who.step.leave = true; return; }
    if (!(who.step && who.step.kind === 'steer') && !who.plan.some(s => s.kind === 'steer')) {
      // On its way out of a door (an order woke it at night, F014), it
      // finishes the step out first: steered from inside the walls, every
      // way is a house and it would not move.
      const out = who.step && who.step.kind === 'walk' && who.step.door !== undefined ? [who.step] : [];
      const off = leave(who);
      release(who); clear(who); who.round = null;
      who.plan = [...out, ...off, {kind: 'steer'}];
    }
    who.stick = k < STEER.dead ? null : {x: way[0] / Math.hypot(way[0], way[1]), z: way[1] / Math.hypot(way[0], way[1]), k, at: now};
  }
  // Stand Smiski `i` at [x, z], facing `aim` (or as it faces now), where
  // another screen shows it: the web island keeps one Smiski on every
  // screen (app.js, GET /island/live). It comes out of its house or off its
  // seat at once, and then stands as a steered one does, until the stick or
  // a new order moves it. Gives false for one the game has not placed.
  function putAt(i, x, z, aim) {
    const who = folk[i];
    if (!who || !who.order || !Number.isFinite(x) || !Number.isFinite(z)) return false;
    if (!(who.step && who.step.kind === 'steer')) {
      release(who); clear(who); who.round = null;
      who.plan = [{kind: 'steer'}];
    }
    who.x = x; who.z = z; who.y = 0; who.stick = null;
    who.node = nearestNode(x, z);
    if (Number.isFinite(aim)) who.aim = who.turn = aim;
    return true;
  }
  // Smiski `i` comes out of the house it is in, through the door, and stands
  // in front of it ready for the stick: the web page's stick calls it out
  // (app.js). On the TV a Smiski that is in stays in (T031). Gives false for
  // one that is not in a house, as one away on the ferry is not. A page that
  // draws the server's town (mirror.js) names the `house`, since its own
  // town does not know who is in.
  function comeOut(i, house = null) {
    const who = folk[i];
    if (!who || !who.order) return false;
    const inside = house ?? (who.hidden ? who.in : null);
    if (inside === null || !DOORS[inside]) return false;
    release(who); clear(who); who.round = null;
    if (house !== null) { who.x = DOORS[inside].inside[0]; who.z = DOORS[inside].inside[1]; who.y = 0; who.stick = null; }
    who.node = 'h' + inside;
    who.plan = [along([point(DOORS[inside].at), point(DOORS[inside].front, {node: 'h' + inside})], 'walk', {door: inside}), {kind: 'steer'}];
    return true;
  }
  // The press (T031c2, given out as `press`): Smiski `i` does what fits the
  // nearest thing in reach (PRESS): says hi to a Smiski, sits on a free
  // seat, or pats TJ. One it says hi to stops, turns and waves back, unless
  // it skates, guards or is a player's. A steered Smiski stands still after,
  // waiting for the stick; one with an order goes back to it. Gives what it
  // did ('hi', 'sit' or 'pat'), or null when nothing is in reach.
  function pressFor(i) {
    const who = folk[i];
    if (!who || !who.order || who.hidden) return null;
    const steered = (who.step && who.step.kind === 'steer') || who.plan.some(s => s.kind === 'steer');
    // On the train: off at the next platform. On a platform: wait for the
    // train and get on (it gets off where the stick or Do next says so).
    if (who.step && who.step.kind === 'train') { who.step.leave = true; return 'train'; }
    const stop = STATIONS.findIndex(st => Math.hypot(st.at[0] - who.x, st.at[1] - who.z) <= PRESS.train && Math.abs(high(who.x, who.z) - PLATFORM) < 0.06);
    if (stop >= 0) {
      if (who.step && who.step.kind === 'steer') { who.node = STATIONS[stop].node; who.stick = null; }
      const off = leave(who);
      release(who); clear(who); who.round = null;
      who.plan = [...off, {kind: 'train', from: stop, since: now}, {kind: 'steer'}];
      who.free = false;
      return 'train';
    }
    const near = [];
    for (const o of folk) if (o !== who && !o.hidden && !o.sk && o.y < 0.3) near.push({kind: 'hi', d: gap(who, o), o});
    for (const p of PLACES) if ((p.pose === 'perch' || p.pose === 'sit') && free(p.id)) near.push({kind: 'sit', d: Math.hypot(p.at[0] - who.x, p.at[1] - who.z), id: p.id});
    if (cat) near.push({kind: 'pat', d: Math.hypot(cat.show.x - who.x, cat.show.z - who.z)});
    near.push({kind: 'kick', d: Math.hypot(ball.x - who.x, ball.z - who.z)});
    const best = near.filter(n => n.d <= PRESS[n.kind]).sort((a, b) => a.d - b.d)[0];
    if (!best) return null;
    if (who.step && who.step.kind === 'steer') { who.node = nearestNode(who.x, who.z); who.stick = null; }
    const off = leave(who);
    release(who); clear(who); who.round = null;
    const greet = hold('stand', PRESS.wave, {wave: PRESS.wave, open: false});
    if (best.kind === 'hi') {
      const pal = best.o;
      who.plan = [...off, {kind: 'face', at: pal}, greet];
      if (!pal.order && pal.job === 'folk') {
        const away = leave(pal);
        release(pal); clear(pal);
        pal.plan = [...away, {kind: 'face', at: who}, hold('stand', PRESS.wave + 1, {wave: PRESS.wave, open: false})];
      }
    } else if (best.kind === 'sit') who.plan = [...off, ...goPlace(who, best.id, PRESS.seconds)];
    else if (best.kind === 'kick') {
      // A step behind the ball, on the side it stands, then a kick away
      // from where it came: the ball rolls on the way it walked.
      const d = Math.max(best.d, 1e-3), ux = (ball.x - who.x) / d, uz = (ball.z - who.z) / d;
      const spot = [ball.x - ux * 0.3, ball.z - uz * 0.3];
      const kick = {kind: 'call', fn: w => {
        // A plan thrown away runs its calls (release): that is no kick.
        if (w.plan.includes(kick) || Math.hypot(ball.x - w.x, ball.z - w.z) > 0.6) return;
        const a = Math.atan2(ball.x - w.x, ball.z - w.z);
        ball.vx = Math.sin(a) * BALL.kick; ball.vz = Math.cos(a) * BALL.kick; ball.home = false;
      }};
      // Straight there on the lawn when the way is clear, by the paths if not.
      const go = !off.length && !wayWrong(who.x, who.z, ...spot) ? along([point(spot)], 'walk') : walkTo(who, nearestNode(...spot), [spot]);
      who.plan = [...off, go, {kind: 'face', at: ball}, kick, hold('stand', 1, {open: false})];
    } else {
      // A step out from TJ, on his side of the fountain, then a pat.
      const a = Math.atan2(cat.show.x - SQUARE.x, cat.show.z - SQUARE.z), spot = [SQUARE.x + Math.sin(a) * 1.9, SQUARE.z + Math.cos(a) * 1.9];
      // It bends low and strokes him (F007), then stands and waves bye.
      who.plan = [...off, walkTo(who, nearestNode(...spot), [spot]), {kind: 'face', at: cat.show}, hold('pat', PRESS.pat, {open: false, stroke: true}), greet];
    }
    if (steered) who.plan.push({kind: 'steer'});
    who.free = false;
    return best.kind;
  }
  // One step of a steered walk: the full way, or else only its part along x
  // or z, so it slides along a wall it meets at a slant.
  function steerStep(who, s, dt) {
    const st = who.stick;
    s.moving = false;
    if (!st) return false;
    if (now - st.at > STEER.most) { who.stick = null; return false; }
    who.aim = Math.atan2(st.x, st.z);
    const go = STEER.speed * who.pace * st.k * dt;
    const gait = st.k > 0.6 ? 'run' : 'walk';   // a soft push still walks
    // Somewhere it should not stand (a seat on the fountain's rim, the end
    // of the pier): any way that takes it nearer its nearest point is fine.
    const lost = wrongAt(who.x, who.z) !== null, home = lost ? NODES[nearestNode(who.x, who.z)] : null;
    for (const [mx, mz] of [[st.x, st.z], [st.x, 0], [0, st.z]]) {
      const l = Math.hypot(mx, mz);
      if (l < 0.35) continue;
      const ux = mx / l, uz = mz / l, step = go * l;
      const ok = lost ? (home[0] - who.x) * ux + (home[1] - who.z) * uz > 0
        : !wayWrong(who.x, who.z, who.x + ux * (step + STEER.reach), who.z + uz * (step + STEER.reach));
      if (!ok) continue;
      who.x += ux * step; who.z += uz * step;
      who.gait = gait; s.moving = true;
      who.phase = (who.phase + step / GAITS[gait].stride) % 1;
      return false;
    }
    return false;
  }

  // ---- the day's moment (T025) ----
  // Smiski `i` walks to the point `at`, meets Smiski `j` there (or nobody),
  // and the two play how the moment turned out, for `ACT` seconds: `great`
  // a hop for joy, `ok` a shrug from side to side, `oops` a tumble onto its
  // side and up again. Then each goes back to what it was doing. A skater
  // on its board and one out of sight do not join in. Gives true when the
  // moment plays.
  function act(i, j, at, turn) {
    const who = folk[i], pal = Number.isInteger(j) && j !== i ? folk[j] : null;
    if (!who || !who.order || who.hidden || !NODES[at] || !ACTS.includes(turn)) return false;
    const inside = who.in;
    if (who.step && who.step.kind === 'steer') { who.node = nearestNode(who.x, who.z); who.stick = null; }
    const off = leave(who);
    release(who); clear(who); who.round = null;
    if (inside !== null) who.node = 'h' + inside;
    const meet = pal && !pal.sk && !pal.hidden ? pal : null;
    // Stand a step from the other one, on its side of the point.
    let then = [];
    if (meet) {
      const [nx, nz] = NODES[at], d = Math.hypot(nx - meet.x, nz - meet.z), k = d > 0.05 ? 0.75 / d : 0;
      then = [[meet.x + (k ? (nx - meet.x) * k : 0.75), meet.z + (nz - meet.z) * k]];
    }
    const play = () => hold('stand', ACT, {act: turn, open: false});
    who.plan = [...off, walkTo(who, at, then), ...(meet ? [{kind: 'face', at: meet}, {kind: 'call', fn: () => {
      const away = leave(meet);
      release(meet); clear(meet);
      meet.plan = [...away, {kind: 'face', at: who}, play()];
    }}] : []), play()];
    if (inside !== null) who.plan.unshift(along([point(DOORS[inside].at), point(DOORS[inside].front, {node: 'h' + inside})], 'walk', {door: inside}));
    who.free = false;
    return true;
  }

  // ---- a named one keeps to its place ----
  // Mochi at the market, Captain Nori at the lighthouse, and so on: it sits
  // or stands at a spot near its point, and now and then stands at the point
  // itself and looks about. Those near it may still sit beside it and talk.
  // A skater stays on its court and a guard at its door, as they are.
  function keepPlan(who) {
    const [x, z] = NODES[who.keep];
    const spots = PLACES.filter(p => free(p.id) && Math.hypot(p.at[0] - x, p.at[1] - z) < 2.6 && (!who.link || p.pose === 'stand'));
    who.free = false;
    if (spots.length && rnd() < 0.75) who.plan = [...leave(who), ...goPlace(who, pick(spots).id, span(20, 50))];
    else {
      // Its own spot a step from the point, so two kept at one point (Nav Nav and McGov) do not stand in one another.
      const a = who.id * 2.4;
      who.plan = [...leave(who), walkTo(who, who.keep, [[x + Math.sin(a) * 0.5, z + Math.cos(a) * 0.5]]), hold('stand', span(6, 15), {look: 'about', open: false})];
    }
  }
  // Keep Smiski `i` at the node `at`, or off the island when `at` is null.
  function keep(i, at) {
    const who = folk[i];
    if (who.order) return;   // a player's Smiski is told, not kept
    if (at === null) { if (!who.away) { release(who); clear(who); who.away = true; who.plan = [{kind: 'hide', for: LONG}]; } return; }
    if (!NODES[at] || (who.keep === at && !who.away)) return;
    if (who.away) { clear(who); who.away = false; }
    who.keep = at;
    if (who.job !== 'folk') return;
    const inside = who.in;
    release(who);
    clear(who);
    if (inside !== null) who.node = 'h' + inside;
    keepPlan(who);
    if (inside !== null) who.plan.unshift(along([point(DOORS[inside].at), point(DOORS[inside].front, {node: 'h' + inside})], 'walk', {door: inside}));
  }

  // ---- the two guards at the hall's door ----
  const posts = folk.filter(w => w.job === 'guard').map((w, i) => ({x: w.x, z: w.z, turn: w.turn, who: w, turns: i}));
  function guardPlan(who) {
    const post = posts.find(p => p.who === who), other = posts.find(p => p.who !== who);
    const away = other && other.who.step && other.who.step.patrol;
    who.plan = [];
    if (!away && post.turns++ % 2 === 0) {
      // Down the bank, once round the square, and back up.
      const lap = ['c0', 'c1', 'c2', 'qn', 'qne', 'qe', 'qse', 'qs', 'qsw', 'qw', 'qnw', 'qn', 'c2', 'c1', 'c0'];
      who.plan.push({kind: 'walk', pts: lanePoints(lap, 0.2), i: 0, gait: 'march', patrol: true},
        along([{x: post.x, z: post.z}], 'march', {patrol: true}), {kind: 'face', to: post.turn});
    }
    who.plan.push(hold('guard', span(25, 50), {open: false}));
  }

  // ---- the skaters ----
  // A skater steers towards a point, slows for a sharp turn and leans into
  // it. On the ramp the ground rises under it, and in the air it falls.
  const U = [Math.cos(RAMP.turn), -Math.sin(RAMP.turn)], V = [Math.sin(RAMP.turn), Math.cos(RAMP.turn)];   // up the ramp, and across it
  const UP = Math.atan2(U[0], U[1]);   // the turn that rides up the ramp
  const rampAt = (a, b) => [RAMP.x + U[0] * a + V[0] * b, RAMP.z + U[1] * a + V[1] * b];
  const onRamp = (x, z) => (x - RAMP.x) * U[0] + (z - RAMP.z) * U[1];   // how far up the ramp
  function ground(x, z) {
    const a = onRamp(x, z), b = (x - RAMP.x) * V[0] + (z - RAMP.z) * V[1];
    return a >= 0 && a <= RAMP.long && b >= 0 && b <= RAMP.wide ? a / RAMP.long * RAMP.high : 0;
  }
  const LOOP = {x: SKATE.x - 0.95, z: SKATE.z - 0.35, rx: 1.4, rz: 0.85};   // the lap of the court
  const loopPoint = (a, k = 1) => [LOOP.x + Math.cos(a) * LOOP.rx * k, LOOP.z + Math.sin(a) * LOOP.rz * k];   // k: a smaller lap
  const MID = RAMP.wide / 2, RAIL_TOP = RAIL.y - 0.02, HOP = 0.43;   // HOP: seconds in the air on the way up to the rail
  function skatePlan(who) {
    const r = rnd(), rest = rests.indexOf(false);
    if (r < 0.05) {
      // Out of the court, to a point in the town, and back.
      const gate = nearestNode(who.x, who.z, ['k1', 'k2', 'k9']);
      who.plan = [{kind: 'skate', move: 'to', to: NODES[gate]}, walk(who, gate, pick(['qw', 'qs', 'l1', 'c3', 'r5']), [], {gait: 'ride', side: 0}),
        {kind: 'call', fn: w => { w.plan.unshift(walk(w, w.node, 'k2', [], {gait: 'ride', side: 0}), {kind: 'skate', move: 'to', to: loopPoint(-1.4)}); }}];
    } else if (r < 0.2 && rest >= 0) {
      rests[rest] = true;
      const [x, z, deg] = RESTS[rest];
      who.plan = [{kind: 'skate', move: 'to', to: [x, z], stop: true}, {kind: 'face', to: deg * Math.PI / 180},
        hold('ride', span(6, 14), {open: false, greet: true}), {kind: 'call', fn: () => { rests[rest] = false; }}];
    } else if (r < 0.6 && !inUse[r < 0.42 ? 'ramp' : 'rail']) {
      const move = r < 0.42 ? 'ramp' : 'rail';
      inUse[move] = true;
      who.plan = [{kind: 'skate', move, n: 0}, {kind: 'call', fn: () => { inUse[move] = false; }}];
    } else {
      // Laps of the court, with a hop on the way.
      const a0 = Math.atan2((who.z - LOOP.z) / LOOP.rz, (who.x - LOOP.x) / LOOP.rx), n = 5 + Math.floor(rnd() * 6);
      who.plan = [{kind: 'skate', move: 'laps', n: 0, hop: rnd() < 0.7 ? 1 + Math.floor(rnd() * (n - 2)) : -1,
        ways: Array.from({length: n}, (_, k) => loopPoint(a0 + who.sk.dir * (k + 1) * 0.75, who.sk.lap))}];
    }
  }
  // Roll on along its heading. In the air it rises and falls.
  function roll(who, dt) {
    const sk = who.sk;
    who.x += Math.sin(sk.h) * sk.v * dt; who.z += Math.cos(sk.h) * sk.v * dt;
    const g = sk.rail ? RAIL_TOP : ground(who.x, who.z);
    if (sk.air) {
      sk.vy -= 9 * dt; who.y += sk.vy * dt;
      if (sk.spin) { const d = Math.min(sk.spin, 14 * dt); sk.spin -= d; sk.h += d; }
      if (sk.vy < 0 && who.y <= g) { who.y = g; sk.air = false; sk.vy = 0; sk.spin = 0; sk.land = 0.25; events.push([who.x, who.z]); }
    } else who.y += clamp(g - who.y, -4 * dt, 4 * dt);
  }
  // Turn towards a point and roll. Gives back how far the point is.
  function steer(who, [tx, tz], dt, top = 2.1, exact = false) {
    const sk = who.sk, dh = wrap(Math.atan2(tx - who.x, tz - who.z) - sk.h), turn = clamp(dh, -2.8 * dt, 2.8 * dt);
    const d = Math.hypot(tx - who.x, tz - who.z);
    sk.h += turn;
    sk.lean += (clamp(turn / dt * 0.11, -0.32, 0.32) - sk.lean) * Math.min(1, 6 * dt);
    let goal = top * (0.4 + 0.6 * Math.max(0, Math.cos(dh)) ** 2);
    if (exact) goal = Math.min(goal, d * 1.8 + 0.05);
    // Not into another skater: slower behind one, and a little to the side.
    for (const o of folk) {
      if (!o.sk || o === who || o.hidden) continue;
      const ox = o.x - who.x, oz = o.z - who.z, near = Math.hypot(ox, oz), ahead = ox * Math.sin(sk.h) + oz * Math.cos(sk.h);
      if (near > 1.1 || (ahead < 0 && near > 0.55)) continue;
      if (ahead >= 0) goal = Math.min(goal, 0.3 + near);
      sk.h -= Math.sign(oz * Math.sin(sk.h) - ox * Math.cos(sk.h) || 1) * 1.6 * dt * (1 - near / 1.1);
    }
    sk.v += clamp(goal - sk.v, -3.5 * dt, 2.2 * dt);
    roll(who, dt);
    return d;
  }
  function skate(who, s, dt) {
    const sk = who.sk;
    sk.land = Math.max(0, sk.land - dt);
    if (s.move === 'to') {
      const d = steer(who, s.to, dt, 2.1, !!s.stop);
      if (s.stop && d < 0.08) sk.v = 0;
      return d < (s.stop ? 0.08 : 0.4);
    }
    if (s.move === 'laps') {
      if (steer(who, s.ways[s.n], dt) < 0.4) {
        if (s.n === s.hop && !sk.air) { sk.air = true; sk.vy = 2.3; sk.spin = rnd() < 0.35 ? Math.PI * 2 : 0; }
        s.n++;
      }
      return s.n >= s.ways.length;
    }
    if (s.move === 'ramp') {
      if (s.n === 0) { if (steer(who, rampAt(-1.0, MID), dt) < 0.4) s.n = 1; }
      else if (s.n === 1) { if (steer(who, rampAt(0.1, MID), dt, 2.5) < 0.3) s.n = 2; }
      else if (s.n === 2) {
        // Up the ramp: the slope takes the speed away.
        sk.h += clamp(wrap(UP - sk.h), -4 * dt, 4 * dt); sk.lean *= 0.9;
        sk.v = Math.max(0.2, sk.v - 2.4 * dt);
        roll(who, dt);
        if (sk.v <= 0.25 || onRamp(who.x, who.z) > RAMP.long - 0.2) { s.n = 3; s.turned = 0; sk.v = 0; }
      } else if (s.n === 3) {
        // A kick turn at the top: swing round on the back wheels.
        const d = Math.min(Math.PI - s.turned, 7 * dt);
        s.turned += d; sk.h += d;
        if (s.turned >= Math.PI - 1e-3) { s.n = 4; events.push([who.x, who.z]); }
      } else {
        // Back down: the slope gives the speed back.
        sk.h += clamp(wrap(UP + Math.PI - sk.h), -4 * dt, 4 * dt); sk.lean *= 0.9;
        sk.v = Math.min(2.5, sk.v + 3 * dt);
        roll(who, dt);
        return onRamp(who.x, who.z) < -0.4;
      }
      return false;
    }
    if (s.move === 'rail') {
      if (s.n === 0) {
        // To the point where it leaves the ground.
        if (steer(who, [RAIL.x0 + 0.2, RAIL.z - 0.6], dt, 1.9) < 0.3) Object.assign(s, {n: 1, t: 0, from: [who.x, who.z], h0: sk.h, to: [who.x + 0.45, RAIL.z]});
      } else if (s.n === 1) {
        // Up and a quarter turn, to land on the rail.
        s.t = Math.min(1, s.t + dt / HOP);
        who.x = s.from[0] + (s.to[0] - s.from[0]) * s.t; who.z = s.from[1] + (s.to[1] - s.from[1]) * s.t;
        const t = s.t * HOP;
        who.y = (RAIL_TOP / HOP + 4.5 * HOP) * t - 4.5 * t * t;
        sk.h = s.h0 + wrap(Math.PI / 2 - s.h0) * s.t; sk.lean *= 0.8;
        if (s.t >= 1) { s.n = 2; sk.rail = true; sk.v = 1.7; sk.h = Math.PI / 2; who.y = RAIL_TOP; events.push([who.x, who.z]); }
      } else if (s.n === 2) {
        // Slide along it.
        roll(who, dt);
        if (who.x > RAIL.x1 - 0.1) { s.n = 3; sk.rail = false; sk.air = true; sk.vy = 1.5; }
      } else { roll(who, dt); return !sk.air; }
      return false;
    }
    return true;
  }

  // ---- tag ----
  function tag(who, s, dt) {
    const g = s.game, end = () => { const i = games.indexOf(g); if (i >= 0) games.splice(i, 1); return true; };
    s.moving = false;
    if (g.players.length < 2) return end();
    if (g.start === null) {
      // Wait until all are in the park.
      if (g.players.every(p => p.step && p.step.kind === 'tag') || now > g.wait) { g.start = now; g.end = now + span(30, 50); g.it = pick(g.players); g.rest = now + 1.2; }
      return false;
    }
    if (now > g.end) return end();
    if (now < g.rest) return false;   // a breath after each touch
    s.moving = true;
    if (who === g.it) {
      const prey = g.players.filter(p => p !== who).sort((p, q) => gap(who, p) - gap(who, q))[0];
      if (gap(who, prey) < 0.5) { g.it = g.caught = prey; g.rest = now + 1.1; events.push([prey.x, prey.z]); s.to = null; return false; }
      if (gap(who, prey) < 1.6) moveTo(who, prey, 1.62 * who.pace, dt, 'run', {mate: prey});
      else {
        if (!s.to || gap(who, s.to) < 0.15) {
          if (s.to) who.node = s.to.node;
          const n = route(who.node, prey.node)[1] || prey.node;
          s.to = point(NODES[n], {node: n});
        }
        moveTo(who, s.to, 1.62 * who.pace, dt, 'run');
      }
    } else {
      if (!s.to || gap(who, s.to) < 0.15) {
        if (s.to) who.node = s.to.node;
        const it = g.it, ways = NEXT_TO[who.node].filter(n => PARK.includes(n))
          .sort((p, q) => Math.hypot(NODES[q][0] - it.x, NODES[q][1] - it.z) - Math.hypot(NODES[p][0] - it.x, NODES[p][1] - it.z));
        const n = ways[rnd() < 0.75 ? 0 : 1] || ways[0];
        s.to = point(NODES[n], {node: n});
      }
      moveTo(who, s.to, 1.48 * who.pace, dt, 'run');
    }
    return false;
  }

  // ---- one move on foot ----
  // Steps towards a point, and stays clear of others who are in the way.
  function moveTo(who, goal, speed, dt, gait, o = {}) {
    let dx = goal.x - who.x, dz = goal.z - who.z;
    const d = Math.hypot(dx, dz);
    who.gait = gait;
    if (d < 1e-6) return;
    dx /= d; dz /= d;
    // Round one who stands there, and no faster than one just ahead.
    let push = 0, slow = 1;
    if (!o.exact && d > 0.5) for (const other of folk) {
      if (other === who || other.hidden || other === o.mate) continue;
      const ox = other.x - who.x, oz = other.z - who.z, dd = ox * ox + oz * oz;
      if (dd > 0.81) continue;
      const ahead = ox * dx + oz * dz, side = oz * dx - ox * dz;
      if (ahead < -0.1) continue;
      push -= (side === 0 ? (who.id < other.id ? 1 : -1) : Math.sign(side)) * (0.9 - Math.sqrt(dd)) / 0.9;
      if (ahead > 0 && ahead < 0.55 && Math.abs(side) < 0.3) slow = 0.45;
    }
    who.push += (clamp(push, -1, 1) - who.push) * Math.min(1, 8 * dt);
    let mx = dx - dz * who.push * 1.1, mz = dz + dx * who.push * 1.1;
    const ml = Math.hypot(mx, mz), go = Math.min(d, speed * slow * dt);
    mx /= ml; mz /= ml;
    // Never round somebody into the water: on a bridge it keeps straight on.
    if (Math.abs(who.push) > 0.02 && high(who.x + mx * 0.35, who.z + mz * 0.35) <= SEA + 0.3) { mx = dx; mz = dz; }
    who.x += mx * go; who.z += mz * go;
    who.aim = Math.atan2(mx, mz);
    who.phase = (who.phase + go / GAITS[gait].stride) % 1;
  }
  // How far a walker still has to go.
  function leftToGo(who, s) {
    let r = gap(who, s.pts[s.i]);
    for (let k = s.i + 1; k < s.pts.length; k++) r += gap(s.pts[k - 1], s.pts[k]);
    return r;
  }

  // ---- one step of a plan: true when it is done ----
  function run(who, s, dt) {
    switch (s.kind) {
      case 'walk': {
        const goal = s.pts[s.i], last = s.i === s.pts.length - 1;
        if (goal.rail !== undefined) {
          // By train to the next platform. One whose next leg is by train
          // too keeps its seat there.
          const to = goal.rail, on = s.pts[s.i + 1];
          const stays = seated(who) && train.at === to && on && on.rail !== undefined;
          if (!stays && !ride(who, (to + STATIONS.length - 1) % STATIONS.length, st => st === to, dt)) return false;
          who.node = goal.node; s.best = undefined;
          // Off the train: it walks to the middle of the platform first, so
          // its way on never cuts a corner over the water. (At the end of
          // this walk the next one starts from that middle by itself.)
          if (!stays && !last) { goal.rail = undefined; return false; }
          s.i++;
          return s.i >= s.pts.length;
        }
        let speed = GAITS[s.gait].speed * (s.gait === 'ride' ? 1 : who.pace);
        // Keep beside (or a little behind) the one it walks with.
        const lead = s.with && s.with.step && s.with.step.kind === 'walk' ? s.with : null;
        if (lead) speed *= clamp(1 + (leftToGo(who, s) - leftToGo(lead, lead.step) - s.behind) * 0.7, 0.5, 1.45);
        moveTo(who, goal, speed, dt, s.gait, {exact: s.exact || (last && !goal.node), mate: s.with});
        if (s.door !== undefined) doors[s.door].until = now + 0.5;
        // Stuck behind someone for too long: let this point go.
        const d = gap(who, goal);
        if (s.best === undefined || d < s.best - 0.05) { s.best = d; s.since = now; }
        if (d < (last || s.exact ? 0.02 : 0.3) || now - s.since > 5) {
          if (goal.node) who.node = goal.node;
          s.i++; s.best = undefined;
          return s.i >= s.pts.length;
        }
        return false;
      }
      case 'face':
        who.aim = s.at ? toward(who, s.at) : s.toPoint ? toward(who, point(s.toPoint)) : s.to;
        return Math.abs(wrap(who.aim - who.turn)) < 0.06;
      case 'hop': {   // onto a seat or down from it
        if (s.t === undefined) Object.assign(s, {t: 0, from: [who.x, who.z]});
        s.t = Math.min(1, s.t + dt / 0.42);
        who.x = s.from[0] + (s.to[0] - s.from[0]) * s.t; who.z = s.from[1] + (s.to[1] - s.from[1]) * s.t;
        who.y = 1.04 * s.t * (1 - s.t);
        who.aim = s.turn ?? toward(point(s.from), point(s.to));
        if (s.t < 1) return false;
        who.y = 0; who.squash = 0.86;
        return true;
      }
      case 'hide':
        if (s.until === undefined) {
          s.until = now + (s.night ? 0 : s.for); who.hidden = true;
          if (s.house !== undefined) { who.in = s.house; doors[s.house].inside++; }
          if (s.fn) s.fn(who);
        }
        // Night came while it was in its own home: it stays in and sleeps.
        if (bed && s.house === who.home && !up(who)) s.night = true;
        if (s.night) {
          if (bed) { s.wake = undefined; return false; }
          s.wake ??= now + (who.id * 0.618 % 1) * 60;
          if (now < s.wake) return false;
        } else if (now < s.until) return false;
        who.hidden = false;
        if (who.in !== null) { doors[who.in].inside--; who.in = null; }
        return true;
      case 'hold': {
        if (s.until === undefined) {
          s.until = now + s.for; who.squash = 0.9;
          if (s.wave) s.waveEnd = now + s.wave;
          if (s.chat && s.chat.over) { s.chat = null; s.bound = false; }   // the talk ended before it got here
          // A skater that stops beside one who watches says hello.
          const pal = s.greet && folk.find(o => o !== who && alone(o) && o.step.look === 'skaters' && gap(who, o) < 2.4);
          if (pal) { s.chat = talk([who, pal], span(6, 12)); talkWith(pal, s.chat); }
        }
        if (s.chat && s.chat.over) { if (s.bound) return true; s.chat = null; }
        return now >= s.until && !s.chat;
      }
      case 'call': s.fn(who); return true;
      case 'tag': return tag(who, s, dt);
      case 'steer': return steerStep(who, s, dt);
      case 'train':   // a player's ride: off where the stick or Do says so
        if (s.leave && who.rail && who.rail.seat < 0 && !who.rail.off) { who.rail = null; return true; }   // it waited, and goes after all
        return ride(who, s.from, () => !!s.leave, dt);
      case 'skate': return skate(who, s, dt);
    }
    return true;
  }

  // ---- how it shows now ----
  function show(who, dt) {
    const s = who.step, sk = who.sk;
    let pose = 'stand', flip = false, lean = 0, roll = 0, sway = 0, bubble = null, y = who.y;
    who.squash += (1 - who.squash) * Math.min(1, 9 * dt);
    who.bob += dt;
    const hopping = 0.13 * Math.abs(Math.sin(who.bob * 9));
    if (who.rail) pose = seated(who) ? 'perch' : 'stand';   // in its seat on the train, or on the platform
    else if (s && (s.kind === 'walk' || ((s.kind === 'tag' || s.kind === 'steer') && s.moving)) && who.gait !== 'ride') {
      // On foot: the four pictures of a step, a small rise and fall, a lean.
      const G = GAITS[who.gait], f = G.frames[Math.floor(who.phase * 4) % 4];
      pose = f[0]; flip = f[1];
      y += 0.03 * Math.abs(Math.sin(who.phase * Math.PI * 2));
      lean = 0.06 + (G.lean || 0);
      roll = 0.045 * Math.sin(who.phase * Math.PI * 2);
      if (G.sway) sway = G.sway * Math.sin(who.bob * 5.5);   // the broom goes from side to side
    } else if (s && s.kind === 'tag') {
      if (s.game.start !== null && who === s.game.caught && now < s.game.rest) { pose = 'wave'; y += hopping; bubble = 'cheer'; }
    } else if (s && s.kind === 'hold') {
      pose = s.pose;
      const c = s.chat, on = c && c.start !== null;
      if (on && c.speaker === who) {
        // The one who talks: a hand that moves, a small bounce.
        bubble = 'talk';
        if (pose === 'stand') { pose = Math.floor(who.bob * 3.2) % 2 ? 'chat' : 'stand'; flip = who.id % 2 === 1; y += 0.025 * Math.abs(Math.sin(who.bob * 6)); }
        else y += 0.012 * Math.abs(Math.sin(who.bob * 5));
      } else if (on && pose === 'stand') lean = 0.07 * Math.max(0, Math.sin(who.bob * 2.4)) ** 6;   // a nod now and then
      if (s.waveEnd && now < s.waveEnd) { pose = 'wave'; roll = 0.12 * Math.sin(who.bob * 11); }
      if (s.stroke) { lean = 0.05 * Math.sin(who.bob * 4); y -= 0.01 * Math.abs(Math.sin(who.bob * 4)); }   // the hand goes down his back and back
      if (s.cheer) { pose = 'wave'; y += hopping; bubble = 'cheer'; }
      if (who.cheer > now) { if (pose === 'stand') pose = 'wave'; y += hopping; if (who.loud) bubble = 'cheer'; }
      if (s.act && s.until !== undefined) {
        // The day's moment (T025): k runs from 0 to 1 over the act.
        const k = clamp(1 - (s.until - now) / s.for, 0, 1);
        if (s.act === 'great') { pose = 'wave'; y += 2 * hopping; bubble = 'cheer'; }
        else if (s.act === 'ok') { roll = 0.22 * Math.sin(k * Math.PI * 4); y += 0.05 * Math.abs(Math.sin(k * Math.PI * 4)); }
        else { const f = k < 0.12 ? k / 0.12 : k < 0.65 ? 1 : Math.max(0, (1 - k) / 0.35); roll = 1.35 * f * f * (3 - 2 * f); y -= 0.12 * f; }
      }
      if (!c && s.look === 'nap') bubble = 'nap';
      if (!c && s.look === 'about') { s.from ??= who.turn; who.aim = s.from + 0.6 * Math.sin(who.bob * 0.9); }
      if (!c && s.look === 'skaters' && who.place !== null) {
        // Follow the nearest skater with the whole body, a little.
        const front = PLACES[who.place].turn, near = folk.filter(o => o.sk && !o.hidden).sort((a, b) => gap(who, a) - gap(who, b))[0];
        if (near) who.aim = front + clamp(wrap(toward(who, near) - front), -0.9, 0.9);
      }
    }
    if (who.carry) pose = pose === 'step' ? 'lug' : pose === 'stand' ? 'carry' : pose;
    if (sk) {
      // On the board: tilt with the ramp, lean into a turn, dip on landing.
      const riding = s && (s.kind === 'skate' || (s.kind === 'walk' && s.gait === 'ride'));
      if (s && s.kind === 'walk') { sk.h += clamp(wrap(who.aim - sk.h), -3 * dt, 3 * dt); sk.lean += (0 - sk.lean) * Math.min(1, 4 * dt); }
      if (riding) who.turn = sk.h - Math.PI / 2 * sk.stance;
      else { who.turn += clamp(wrap(who.aim - who.turn), -5 * dt, 5 * dt); sk.h = who.turn + Math.PI / 2 * sk.stance; sk.lean *= 0.85; }
      const g = ground(who.x, who.z);
      roll = g > 0 && !sk.air ? Math.atan(RAMP.high / RAMP.long) * Math.cos(sk.h - UP) * sk.stance : 0;
      lean = -sk.lean * sk.stance;
      if (sk.land > 0) who.squash = Math.min(who.squash, 0.9);
    } else who.turn += clamp(wrap(who.aim - who.turn), -7 * dt, 7 * dt);
    who.turn = wrap(who.turn);
    if (sk) sk.h = wrap(sk.h);
    const pack = packFor(who, pose);
    Object.assign(who.show, {pose: pack, flip: pack === pose && flip, x: who.x, y, z: who.z, turn: who.turn + sway, lean, roll, squash: who.squash,
      bubble, carry: who.carry, hidden: who.hidden, high: HIGH[pack] || 1.2, ride: seated(who)});
  }

  // ---- the town opens: each one goes on from its place in the still picture ----
  for (const who of folk) {
    const c = CAST[who.id];
    const spot = PLACES.find(p => free(p.id) && p.pose === c.start && Math.hypot(p.at[0] - c.x, p.at[1] - c.z) < 0.5);
    if (spot) take(who, spot.id);
    const look = spot && spot.kind === 'watch' ? 'skaters' : 'idle';
    if (who.job === 'skater') skatePlan(who);
    else if (who.job === 'guard') who.plan = [hold('guard', span(4, 30), {open: false})];
    else if (c.start === 'walk') { DO.stroll(who); who.free = true; who.last = 'stroll'; }
    else {
      const down = c.start === 'sit' || c.start === 'hug';
      who.plan = [hold(down ? c.start : 'stand', down ? span(10, 45) : span(3, 10), {wave: c.start === 'wave' ? 2.5 : 0, look})];
      who.free = !down;
    }
  }
  // Two who stand close together in the still picture are in a talk.
  for (const a of folk) for (const b of folk) {
    if (a.id >= b.id || a.job !== 'folk' || b.job !== 'folk' || !isStanding(a) || !isStanding(b) || gap(a, b) > 1.3) continue;
    const c = talk([a, b], span(6, 14));
    for (const [w, o] of [[a, b], [b, a]]) { w.plan = [{kind: 'face', at: o}, hold('stand', 2, {chat: c, bound: true, open: false})]; w.free = false; }
  }
  function isStanding(who) { return CAST[who.id].start === 'stand' && who.plan.length === 1 && !who.plan[0].chat; }

  // ---- the clock ----
  let check = 0;
  function step(dt) {
    dt = Math.min(dt, 0.1);
    now += dt;
    events.length = 0;
    tickChats();
    runTrain(dt);
    for (const who of folk) {
      const x0 = who.x, z0 = who.z;
      for (let turns = 0; turns < 8; turns++) {
        if (!who.step) {
          if (!who.plan.length) decide(who);
          who.step = who.plan.shift();
          if (!who.step) break;
        }
        // One move a frame: a walk that ends where the next one starts
        // (often back the other way) waits for the next frame, so the feet
        // never show two steps for one.
        if (turns && who.step.kind === 'walk' && (who.x !== x0 || who.z !== z0)) break;
        if (!run(who, who.step, dt)) break;
        who.step = null;
      }
    }
    // Those who stand or sit near a trick cheer. Those who watch the court
    // see it from further away.
    for (const [x, z] of events) for (const who of folk) {
      if (who.sk || who.hidden || !who.step || who.step.kind !== 'hold' || who.step.chat) continue;
      if (Math.hypot(who.x - x, who.z - z) < (who.step.look === 'skaters' ? 6 : 2.5)) { who.cheer = now + span(0.9, 1.5); who.loud = rnd() < 0.25; }
    }
    // Three times a second: do two who can be stopped pass each other?
    if ((check -= dt) <= 0) {
      check = 0.33;
      const open = folk.filter(w => w.job !== 'skater' && w.job !== 'guard' && w.quiet < now && isOpen(w));
      for (let i = 0; i < open.length; i++) for (let j = i + 1; j < open.length; j++) {
        const a = open[i], b = open[j];
        if (gap(a, b) < 1.25 && isOpen(a) && isOpen(b) && rnd() < (friendly(a, b) ? 0.5 : 0.05)) meet(a, b);
      }
    }
    for (const who of folk) show(who, dt);
    cat.step(dt);
    rollBall(dt);
    for (const d of doors) d.open = clamp(d.open + (now < d.until ? 4 : -2.5) * dt, 0, 1);
  }
  step(0.001);   // every Smiski has its first step and its first picture before the first frame
  // Only Smiski `i` moves on by dt seconds, or nobody for an `i` that is no
  // Smiski: a page that draws the server's town (mirror.js) walks only the
  // one its own stick pushes, and the rest stand as the news says. The
  // town's clock goes on, so a bubble still breathes.
  function stepOne(i, dt) {
    dt = Math.min(dt, 0.1);
    now += dt;
    events.length = 0;
    cat.tick(dt);
    const who = folk[i];
    if (!who) return;
    const x0 = who.x, z0 = who.z;
    for (let turns = 0; turns < 8; turns++) {
      if (!who.step) who.step = who.plan.shift();
      if (turns && who.step && who.step.kind === 'walk' && (who.x !== x0 || who.z !== z0)) break;   // one move a frame, as in `step`
      if (!who.step || !run(who, who.step, dt)) break;
      who.step = null;
    }
    show(who, dt);
  }

  return {
    folk, cat, ball, train, step, events, ground, doors, drive, keep, act, steer: stickTo, press: pressFor,
    trainRing: TRACK.long,   // how long the train's ring is (mirror.js turns the train on it)
    // Is Smiski `i` on its way to the day's moment, or playing it now?
    acting: i => !!folk[i] && [folk[i].step, ...folk[i].plan].some(s => s && s.act),
    // How dark the sky is now (cycle.js `dark`): past BED the town goes to bed.
    night(dark) { bed = dark > BED; },
    // The feast begins at this node, or ends with null (W003). A second
    // argument names the weekend's event instead (W004).
    feast: setFeast,
    time: () => now,
    put: putAt, out: comeOut, stepOne,
    // Run the town on by many seconds at once, for a picture of a later moment.
    skip(seconds) { for (let t = 0; t < seconds; t += 1 / 15) step(1 / 15); },
    // What each one does now, in a word (for a check of the town).
    doing: () => folk.map(w => w.hidden ? 'home' : w.rail ? 'train' : !w.step ? 'none' : w.step.kind !== 'hold' ? (w.step.kind === 'walk' ? w.step.gait : w.step.kind + (w.step.move ? ':' + w.step.move : ''))
      : w.step.chat && w.step.chat.start !== null ? 'talk' : w.step.pose === 'ride' ? 'rest' : w.step.pose),
  };
}
