// Golf: the rules of the game in public/games/golf.js, with no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import golf, { create, step, draw, makeBot, simulate, build, surfaceAt, startHole, place, plan, reach, powerFor, puttRange, scoreName, toPar, total, HOLES, CLUBS, TOP, CUP, DROP, RATE, PUTT_RATE, YARD } from '../public/games/golf.js';
import { DT, KEYS, SOUND_NAMES, rnd } from '../public/games/kit.js';

const COURSE = HOLES.slice(0, 9);
// A practice ground for the checks: flat, no trees, a round green, no lean.
const LAB = HOLES.length;
HOLES.push(build({ par: 4, zoom: 1, tee: [200, 540], pin: [1000, 540], slope: [0, 0], land: [['fairway', [[200, 540, 110], [1000, 540, 110]]], ['green', [[1000, 540, 60]]]] }, LAB));
const far = (a, b) => Math.hypot(b.x - a.x, b.y - a.y);
const calm = s => { s.wind = { mph: 0, a: 0, x: 0, y: 0 }; return s; };

// A game on one hole, past the words at the start, with the ball ready to aim.
function onHole(index, more = {}) {
  const s = create({ seed: 7, first: index, ...more });
  for (let i = 0; i < 400 && s.phase === 'intro'; i++) step(s, DT, {});
  assert.equal(s.phase, 'aim');
  s.events.length = 0;
  return s;
}
// Steps the game until `when(state)` is true, tapping what `taps(state)` says.
function until(s, when, taps = () => null, most = 60) {
  const seen = [];
  for (let i = 0; i < most * 60 && !when(s); i++) {
    const key = taps(s);
    step(s, DT, key ? { [key]: true } : {});
    seen.push(...s.events);
    s.events.length = 0;
  }
  assert.ok(when(s), 'the game never got there');
  return seen;
}
// One whole shot: the club, the line, then the meter stopped at `power`.
// Returns what happened until the ball was at rest.
function shoot(s, power, { aim, club } = {}) {
  assert.equal(s.phase, 'aim');
  const seen = [], shot = s.shot;
  const go = input => { step(s, DT, input); seen.push(...s.events); s.events.length = 0; };
  while (club !== undefined && s.club !== club) go({ [s.club > club ? 'up' : 'down']: true });
  if (aim !== undefined) s.aim = aim;
  go({ ok: true });
  assert.equal(s.phase, 'power');
  for (let i = 0; i < 900 && s.phase === 'power'; i++) go(s.phaseT > 0.15 && s.meter >= Math.min(power, s.top) - 1e-9 ? { ok: true } : {});
  // Until the next shot is ready, the hole is over for everyone, or the game is.
  for (let i = 0; i < 3600 && s.shot === shot && s.phase !== 'card' && s.phase !== 'over'; i++) go({});
  return seen;
}
function finite(s) {
  const b = s.ball;
  return [b.x, b.y, b.z, b.vx, b.vy, b.vz, s.aim, s.meter, ...s.players.flatMap(p => [p.x, p.y, p.strokes, ...p.card])].every(Number.isFinite);
}
// A whole round with a practice player. Every step is checked for a number that is not one.
function round(opts, bot, minutes = 90) {
  const s = create(opts), sounds = new Set();
  let n = 0, pickups = 0;
  for (; !s.over && n < minutes * 3600; n++) {
    const input = {};
    for (const key of bot(s)) input[key] = true;
    step(s, DT, input);
    if (!finite(s)) assert.fail(`a number went bad at ${(n / 60).toFixed(1)}s: ${JSON.stringify(golf.peek(s))}`);
    for (const e of s.events) { if (e.sfx) sounds.add(e.sfx); if (e.type === 'pickup') pickups++; }
    s.events.length = 0;
  }
  return { s, seconds: n / 60, sounds, pickups };
}

test('the game says what the runner needs', () => {
  assert.equal(golf.id, 'golf');
  assert.equal(golf.name, 'Golf');
  assert.equal(golf.lowWins, true);
  assert.deepEqual(golf.options.map(o => [o.key, o.values]), [['players', ['1', '2', '3', '4']], ['holes', ['3', '6', '9']]]);
  assert.equal(golf.bestLabel(-2), 'Best  2 under');
  assert.equal(golf.bestLabel(0), 'Best  level');
  assert.equal(golf.bestLabel(3), 'Best  3 over');
  const s = create({ seed: 5 });
  assert.equal(s.t, 0);
  assert.deepEqual(s.events, []);
  assert.equal(s.over, null);
  assert.equal(s.seed | 0, s.seed);
  const seen = golf.peek(s);
  assert.deepEqual(Object.keys(seen).sort(), ['aim', 'ball', 'cards', 'club', 'course', 'hole', 'lie', 'meter', 'of', 'over', 'par', 'phase', 'strokes', 'totals', 'turn', 'wind'].sort());
  assert.deepEqual([seen.hole, seen.of, seen.strokes, seen.turn, seen.phase], [1, 3, [0], 0, 'intro']);
  JSON.stringify(seen);
});

test('the options: one to four players, and three, six or nine holes that get harder', () => {
  for (let players = 0; players < 4; players++) assert.equal(create({ players }).players.length, players + 1);
  for (const [holes, count] of [[0, 3], [1, 6], [2, 9]]) {
    for (let seed = 1; seed < 30; seed++) {
      const { course } = create({ seed, holes });
      assert.equal(course.length, count);
      assert.deepEqual([...course].sort((a, b) => a - b), course, 'easy holes first');
      assert.equal(new Set(course).size, count);
      // The same number from the easy, the middle and the hard third.
      for (const third of [0, 1, 2]) assert.equal(course.filter(h => Math.floor(h / 3) === third).length, count / 3);
    }
  }
  assert.deepEqual(create({ seed: 3, holes: 2 }).course, [0, 1, 2, 3, 4, 5, 6, 7, 8]);
  // A short round is not the same three holes every time.
  assert.ok(new Set(Array.from({ length: 40 }, (_, seed) => create({ seed, holes: 0 }).course.join())).size > 8);
});

test('every hole is a fair hole: a tee, a green round the pin, a way there, and par for its length', () => {
  assert.equal(COURSE.length, 9);
  const driver = reach(0, 1);
  COURSE.forEach((hole, i) => {
    const name = `hole ${i + 1}`;
    assert.equal(surfaceAt(hole, hole.tee.x, hole.tee.y), 'tee', name);
    for (let k = 0; k < 8; k++) assert.equal(surfaceAt(hole, hole.pin.x + Math.cos(k * 0.785) * 22, hole.pin.y + Math.sin(k * 0.785) * 22), 'green', name + ' green round the pin');
    for (const q of hole.path) assert.equal(surfaceAt(hole, q.x, q.y), 'fairway', name + ' way point');
    // Par: one shot fewer than par must be able to cover the hole, with two putts.
    assert.ok(hole.length <= driver * (hole.par - 2) + 20, `${name} is too long for par ${hole.par}`);
    assert.ok(hole.length > driver * (hole.par - 3) - 60, `${name} is too short for par ${hole.par}`);
    // Everything that matters is on the board and clear of the edges.
    for (const q of [hole.tee, hole.pin, ...hole.path]) assert.ok(q.x > 120 / hole.zoom && q.x < hole.w - 120 / hole.zoom && q.y > 150 / hole.zoom && q.y < hole.h - 230 / hole.zoom, name + ' fits the screen');
    // No tree stands on the short grass, in the sand, in the water, or on the tee.
    for (const t of hole.trees) {
      assert.equal(surfaceAt(hole, t.x, t.y), 'rough', name + ' tree');
      assert.ok(far(t, hole.tee) > 100 && far(t, hole.pin) > 100, name + ' tree by the tee or the pin');
    }
    assert.ok(Math.hypot(hole.slope.x, hole.slope.y) < 12, name + ' green is not a cliff');
  });
  assert.deepEqual(COURSE.map(h => h.par), [3, 4, 3, 4, 3, 5, 4, 4, 4]);
  assert.ok(COURSE.some(h => h.layers.filter(l => l.type === 'water').length) && COURSE.every(h => h.layers.some(l => l.type === 'sand')));
});

test('the meter leaves room for a press that crosses the house', () => {
  // A press takes 20 to 260 ms to arrive and wobbles by a few hundredths of a second.
  assert.ok(RATE * 0.06 <= 0.05 && PUTT_RATE * 0.06 <= 0.04, '60 ms is a small step on the meter');
  const hole = HOLES[LAB];
  // A wedge or an iron to the green: 60 ms off is still on the green, and so is 130 ms off.
  // The driver from far out is the hard shot: 130 ms off is still beside the green.
  for (const d of [100, 150, 220, 300, 420, 480, 560]) {
    const s = calm(onHole(LAB));
    place(s, hole.pin.x - d, hole.pin.y);
    assert.equal(CLUBS[s.club].name, d < 160 ? 'Wedge' : d < 430 ? 'Iron' : 'Driver');
    assert.ok(s.guide.mark < 1, `${d}: the mark is on the meter`);
    for (const off of [-0.13, -0.06, 0, 0.06, 0.13]) {
      const end = simulate(hole, s.players[0], s.club, s.guide.mark + off * RATE, s.aim, s.wind, { range: s.range, slope: 1 }), miss = far(end, hole.pin);
      if (s.club > 0) assert.equal(end.lie, 'green', `${d} units, ${off}s off`);
      assert.ok(miss < (s.club === 0 ? 80 : Math.abs(off) <= 0.06 ? 30 : 55), `${d} units, ${off}s off, ${miss.toFixed(0)} from the pin`);
    }
  }
  // A putt: 60 ms off still drops from 20 yards. 130 ms off drops a short
  // one, and leaves a long one close enough to tap in.
  for (const d of [8, 15, 25, 40, 55]) {
    const s = calm(onHole(LAB));
    place(s, hole.pin.x - d, hole.pin.y);
    assert.equal(CLUBS[s.club].name, 'Putter');
    for (const off of [-0.13, -0.06, 0, 0.06, 0.13]) {
      const end = simulate(hole, s.players[0], 3, s.guide.mark + off * PUTT_RATE, s.aim, s.wind, { range: s.range, slope: 1 });
      if (Math.abs(off) <= 0.06 || d <= 10) assert.equal(end.what, 'cup', `a ${d} unit putt, ${off}s off`);
      else assert.ok(end.what === 'cup' || far(end, hole.pin) <= 10, `a ${d} unit putt, ${off}s off, leaves ${far(end, hole.pin).toFixed(1)}`);
    }
  }
  // The mark is never so low that two presses must follow each other at once.
  for (const d of [4, 8, 15, 30, 60, 120]) assert.ok((d + 0.8) / puttRange(d) / PUTT_RATE > 0.2, `a ${d} unit putt`);
});

test('left and right turn the aim, and taps that follow closely turn faster', () => {
  const s = onHole(1);
  const start = s.aim, deg = Math.PI / 180;
  step(s, DT, { right: true });
  assert.ok(Math.abs(s.aim - start - 2 * deg) < 1e-9, 'one tap is two degrees');
  step(s, DT, { left: true });
  assert.ok(Math.abs(s.aim - start) < 1e-9);
  // Slow taps: two degrees each. A held arrow (a tap every 140 ms): more each time.
  for (let i = 0; i < 5; i++) { for (let k = 0; k < 30; k++) step(s, DT, {}); step(s, DT, { right: true }); }
  assert.ok(Math.abs(s.aim - start - 10 * deg) < 1e-9);
  const slow = s.aim;
  for (let i = 0; i < 5; i++) { for (let k = 0; k < 8; k++) step(s, DT, {}); step(s, DT, { right: true }); }
  assert.ok(s.aim - slow > 16 * deg, 'a held arrow sweeps');
  // The putter turns in smaller steps.
  place(s, HOLES[1].pin.x - 30, HOLES[1].pin.y);
  const putt = s.aim;
  step(s, DT, { left: true });
  assert.ok(Math.abs(putt - s.aim - deg) < 1e-9);
  assert.ok(s.events.some(e => e.type === 'aim'));
});

test('the game picks a sensible club and line, and up and down change the club', () => {
  const s = onHole(1), hole = HOLES[1];
  // On the tee of a long hole: the driver, toward the fairway.
  assert.equal(CLUBS[s.club].name, 'Driver');
  assert.equal(s.players[0].lie, 'tee');
  assert.equal(surfaceAt(hole, s.guide.x, s.guide.y), 'fairway');
  step(s, DT, { up: true });
  assert.equal(CLUBS[s.club].name, 'Driver', 'there is nothing longer');
  const names = [];
  for (let i = 0; i < 5; i++) { step(s, DT, { down: true }); names.push(CLUBS[s.club].name); }
  assert.deepEqual(names, ['Iron', 'Wedge', 'Putter', 'Putter', 'Putter']);
  // Nearer, a shorter club, straight at the pin. On the green, the putter.
  place(s, hole.pin.x - 380, hole.pin.y + 10);
  assert.equal(CLUBS[s.club].name, 'Iron');
  assert.ok(Math.abs(s.aim - Math.atan2(-10, 380)) < 1e-9);
  place(s, hole.pin.x - 150, hole.pin.y + 10);
  assert.equal(CLUBS[s.club].name, 'Wedge');
  place(s, hole.pin.x - 30, hole.pin.y + 10);
  assert.equal(CLUBS[s.club].name, 'Putter');
  assert.equal(s.players[0].lie, 'green');
  // The mark on the meter is the power that reaches the pin.
  place(s, hole.pin.x - 380, hole.pin.y + 10);
  const end = simulate(hole, s.players[0], s.club, s.guide.mark, s.aim);
  assert.ok(far(end, hole.pin) < 30, `the mark leaves it ${far(end, hole.pin).toFixed(0)} away`);
  // A bigger club goes further, and more power goes further.
  assert.ok(reach(0, 1) > reach(1, 1) && reach(1, 1) > reach(2, 1));
  assert.ok(reach(1, 0.5) < reach(1, 0.8) && reach(1, 0.8) < reach(1, 1) && reach(1, 1) < reach(1, 1.2));
  assert.ok(Math.abs(reach(1, powerFor(1, 300, 'fairway')) - 300) < 2);
});

test('OK starts the meter, OK again hits, and a double press is one press', () => {
  const s = onHole(LAB);
  step(s, DT, { ok: true });
  assert.equal(s.phase, 'power');
  step(s, DT, { ok: true });
  step(s, DT, { ok: true });
  assert.equal(s.phase, 'power', 'a press that comes at once is not a shot');
  assert.equal(s.players[0].strokes, 0);
  // Left alone, the meter rises to the top and comes back down.
  const seen = [];
  for (let i = 0; i < 400; i++) { step(s, DT, {}); seen.push(s.meter); }
  assert.ok(Math.max(...seen) === s.top && Math.min(...seen.slice(100)) === 0);
  assert.equal(s.phase, 'power');
  until(s, x => x.rise > 0 && x.meter > 0.5, () => null, 10);
  const events = until(s, x => x.phase === 'fly', () => 'ok', 1);
  assert.equal(s.players[0].strokes, 1);
  assert.ok(events.some(e => e.type === 'hit' && e.power > 0.45 && e.power < 0.6));
});

test('the ball flies in an arc, bounces, rolls and stops', () => {
  const s = calm(onHole(LAB)), from = { ...s.players[0] };
  step(s, DT, { ok: true });
  until(s, x => x.meter >= 0.9, () => null, 5);
  step(s, DT, { ok: true });
  let top = 0, bounces = 0, rolled = 0;
  for (let i = 0; i < 1200 && s.phase === 'fly'; i++) {
    const was = { ...s.ball };
    step(s, DT, {});
    top = Math.max(top, s.ball.z);
    assert.ok(s.ball.z >= 0, 'never under the ground');
    for (const e of s.events) if (e.type === 'bounce') bounces++;
    if (!s.ball.air && !was.air) rolled += far(was, s.ball);
    s.events.length = 0;
  }
  assert.equal(s.phase, 'rest');
  assert.ok(top > 55 && top < 90, `it climbed to ${top.toFixed(0)}`);
  assert.ok(bounces >= 1 && rolled > 5);
  const went = far(from, s.players[0]);
  assert.ok(went > reach(0, 0.84) && went < reach(0, 1), `it went ${went.toFixed(0)}`);
  assert.equal(s.players[0].lie, 'fairway');
  until(s, x => x.phase === 'aim', () => null, 3);
  assert.equal(s.players[0].strokes, 1);
});

test('wind pushes a ball in the air and leaves a putt alone', () => {
  const hole = HOLES[LAB], from = { x: 300, y: 540 };
  const still = simulate(hole, from, 1, 1, 0), side = simulate(hole, from, 1, 1, 0, { x: 0, y: 8 }), into = simulate(hole, from, 1, 1, 0, { x: -8, y: 0 });
  assert.ok(Math.abs(still.y - 540) < 1);
  assert.ok(side.y - still.y > 25, `eight miles an hour moved it ${(side.y - still.y).toFixed(0)}`);
  assert.ok(still.x - into.x > 25, 'a wind in the face costs distance');
  const green = { x: 960, y: 540 };
  assert.deepEqual(simulate(hole, green, 3, 0.3, 0, { x: 0, y: 12 }, { range: 100, through: true }), simulate(hole, green, 3, 0.3, 0, { x: 0, y: 0 }, { range: 100, through: true }));
});

test('long grass slows the roll, sand kills it, and both shorten the next shot', () => {
  const run = on => reach(0, 1, on) - CLUBS[0].carry;
  assert.ok(run('fairway') > 100 && run('rough') < run('fairway') * 0.4 && run('sand') < 15, `fairway ${run('fairway').toFixed(0)}, rough ${run('rough').toFixed(0)}, sand ${run('sand').toFixed(0)}`);
  assert.ok(TOP.sand < TOP.rough && TOP.rough < 1 && TOP.fairway > 1 && TOP.tee > 1);
  // In a bunker on the second hole: the meter stops at 60 and the shot is short.
  const s = calm(onHole(1)), hole = HOLES[1];
  place(s, 660, 550);
  assert.equal(s.players[0].lie, 'sand');
  assert.equal(s.top, TOP.sand);
  const from = { ...s.players[0] }, club = s.club;
  const events = shoot(s, 9);
  const hit = events.find(e => e.type === 'hit');
  assert.ok(hit.power <= TOP.sand * 1.2, `out of the sand with ${hit.power.toFixed(2)}`);
  assert.ok(far(from, s.players[0]) < reach(club, 1) * 0.72, 'a full swing from sand is a short shot');
  // In the long grass there is no overswing.
  place(s, 500, 250);
  assert.equal(s.players[0].lie, 'rough');
  assert.equal(s.top, TOP.rough);
  // A ball that lands in sand stays in it.
  place(s, 400, 520);
  const sand = hole.layers.find(l => l.type === 'sand').dots[0];
  const aim = Math.atan2(sand[1] - 520, sand[0] - 400), d = Math.hypot(sand[0] - 400, sand[1] - 520);
  const end = simulate({ ...hole, trees: [] }, s.players[0], 1, d / CLUBS[1].carry, aim);
  assert.equal(end.lie, 'sand');
  assert.ok(Math.hypot(end.x - sand[0], end.y - sand[1]) < 14);
});

test('water costs a stroke and the ball goes back to where it was hit from', () => {
  const s = calm(onHole(4)), tee = { ...HOLES[4].tee };
  const events = shoot(s, 0.9, { club: 2 });
  assert.ok(events.some(e => e.type === 'splash' && e.sfx === 'splash'));
  assert.equal(s.call.text, 'Water');
  assert.equal(s.phase, 'aim');
  assert.equal(s.players[0].strokes, 2, 'the shot and one more');
  assert.deepEqual([s.players[0].x, s.players[0].y, s.players[0].lie], [tee.x, tee.y, 'tee']);
  assert.deepEqual([s.ball.x, s.ball.y, s.ball.z], [tee.x, tee.y, 0]);
});

test('the stroke limit ends a hole, so a round always ends', () => {
  const s = calm(onHole(4));
  assert.equal(s.limit, s.par + 4);
  const strokes = [];
  let events = [];
  for (let i = 0; i < 4; i++) { events = shoot(s, 0.9, { club: 2 }); strokes.push(s.players[0].strokes); }
  assert.deepEqual(strokes, [2, 4, 6, 7], 'three balls in the water, and the fourth is the last');
  assert.ok(events.some(e => e.type === 'pickup'));
  assert.deepEqual(s.players[0].card, [7]);
  assert.equal(s.phase, 'card');
  until(s, x => x.over, x => (x.phaseT > 1 ? 'ok' : null), 12);
  assert.deepEqual([s.over.title, s.over.sub, s.over.score, s.over.win], ['4 over', '7 strokes', 4, false]);
  // A card nobody presses on moves on by itself.
  const idle = calm(onHole(4));
  for (let i = 0; i < 4; i++) shoot(idle, 0.9, { club: 2 });
  until(idle, x => x.over, () => null, 12);
});

test('a putt at the right pace drops, and one far too fast does not', () => {
  for (const [hole, dx, dy] of [[0, -30, 6], [3, 20, 24], [8, -40, -20]]) {
    const s = calm(onHole(hole)), pin = HOLES[hole].pin;
    place(s, pin.x + dx, pin.y + dy);
    s.players[0].strokes = 1;
    const shot = plan(s, 1);
    assert.equal(shot.club, 3);
    const events = shoot(s, shot.power - PUTT_RATE * DT / 2, { aim: shot.aim });
    assert.ok(events.some(e => e.type === 'cup' && e.sfx === 'cup'), `hole ${hole + 1}: the putt dropped`);
    assert.equal(s.players[0].done, true);
    assert.deepEqual(s.players[0].card, [2]);
    assert.equal(s.call.text, scoreName(2, HOLES[hole].par));
    // The same putt at full power runs over the cup.
    const fast = calm(onHole(hole));
    place(fast, pin.x + dx, pin.y + dy);
    const seen = shoot(fast, 1, { aim: Math.atan2(-dy, -dx) });
    assert.ok(seen.some(e => e.type === 'lip'), `hole ${hole + 1}: it caught the lip`);
    assert.ok(!seen.some(e => e.type === 'cup'));
    assert.equal(fast.players[0].done, false);
    assert.ok(far(fast.players[0], pin) > CUP);
  }
  // On a green that leans, a putt aimed straight at a far cup misses on the low side.
  const hole = HOLES[8], from = { x: hole.pin.x + 34, y: hole.pin.y - 40 }, d = far(from, hole.pin);
  const straight = simulate(hole, from, 3, (d + 0.8) / puttRange(d), Math.atan2(40, -34), undefined, { range: puttRange(d), slope: 1 });
  assert.equal(straight.what, 'stop');
  assert.ok((straight.x - hole.pin.x) * hole.slope.x + (straight.y - hole.pin.y) * hole.slope.y > 0, 'it broke down the slope');
  assert.ok(DROP > 15 && CUP > 2);
});

test('a tree stops a low ball and a high one flies over', () => {
  const hole = build({ par: 4, zoom: 1, tee: [200, 540], pin: [1500, 540], land: [['fairway', [[200, 540, 150], [1500, 540, 150]]]], trees: [[500, 540, 40]] }, 0);
  assert.equal(hole.trees.length, 1);
  const low = simulate(hole, { x: 430, y: 540 }, 2, 0.5, 0), bare = simulate({ ...hole, trees: [] }, { x: 430, y: 540 }, 2, 0.5, 0);
  assert.ok(far(low, hole.trees[0]) < 45, 'the chip died in the tree');
  assert.ok(bare.x - low.x > 30);
  const high = simulate(hole, { x: 240, y: 540 }, 0, 1, 0);
  assert.ok(high.x > 800, 'the drive cleared it');
  // The wood round the board holds every ball.
  const wild = simulate(hole, { x: 300, y: 540 }, 0, 1.2, -Math.PI / 2);
  assert.ok(wild.y >= hole.edge - 1e-9 && wild.y < 80);
  assert.equal(wild.what, 'stop');
});

test('past full power the shot goes further and sprays', () => {
  const turnOf = power => {
    const angles = [], lengths = [];
    for (let seed = 1; seed <= 40; seed++) {
      const s = calm(create({ seed, first: LAB }));
      until(s, x => x.phase === 'aim');
      const from = { ...s.players[0] };
      shoot(s, power, { club: 1, aim: 0 });
      angles.push(Math.abs(Math.atan2(s.players[0].y - from.y, s.players[0].x - from.x)));
      lengths.push(far(from, s.players[0]));
    }
    return { wide: Math.max(...angles), far: lengths.reduce((a, b) => a + b) / lengths.length };
  };
  const full = turnOf(0.97), over = turnOf(1.19);
  assert.ok(full.wide < 0.07, `a full swing strays ${full.wide.toFixed(3)}`);
  assert.ok(over.wide > full.wide * 2.2, `an overswing strays ${over.wide.toFixed(3)}`);
  assert.ok(over.far > full.far + 40);
});

test('the names of the scores', () => {
  assert.equal(scoreName(1, 3), 'Hole in one');
  assert.equal(scoreName(1, 4), 'Hole in one');
  assert.equal(scoreName(2, 5), 'Albatross');
  assert.equal(scoreName(2, 4), 'Eagle');
  assert.equal(scoreName(3, 4), 'Birdie');
  assert.equal(scoreName(2, 3), 'Birdie');
  assert.equal(scoreName(4, 4), 'Par');
  assert.equal(scoreName(5, 4), 'Bogey');
  assert.equal(scoreName(5, 3), 'Double bogey');
  assert.equal(scoreName(7, 4), 'Triple bogey');
  assert.equal(scoreName(8, 4), '4 over');
  assert.deepEqual([toPar(-3), toPar(0), toPar(2)], ['-3', 'E', '+2']);
});

test('players take turns shot by shot, the card adds up, and the low score wins', () => {
  const s = calm(create({ seed: 4, players: 2, holes: 0 }));
  until(s, x => x.phase === 'aim');
  const order = [];
  for (let i = 0; i < 6; i++) { order.push(s.turn); shoot(s, 0.3, { club: 2 }); }
  assert.deepEqual(order, [0, 1, 2, 0, 1, 2]);
  assert.deepEqual(s.players.map(p => p.strokes), [2, 2, 2]);
  // A player who is in is skipped.
  const hole = HOLES[s.hole];
  s.turn = 1;
  place(s, hole.pin.x - 12, hole.pin.y);
  const shot = plan(s, 1);
  shoot(s, shot.power, { aim: shot.aim });
  assert.equal(s.players[1].done, true);
  assert.deepEqual(s.players[1].card, [3]);
  const next = [];
  for (let i = 0; i < 4; i++) { next.push(s.turn); shoot(s, 0.2, { club: 2 }); }
  assert.deepEqual(next, [2, 0, 2, 0]);
  // To the end with practice players. The first to play changes each hole.
  const bot = makeBot(0.8), firsts = [];
  let hole0 = -1;
  until(s, x => x.over, x => { if (x.n !== hole0 && x.phase === 'aim') { hole0 = x.n; firsts.push(x.turn); } return bot(x)[0]; }, 30 * 60);
  assert.deepEqual(firsts.slice(1), [1, 2]);
  const totals = s.players.map(p => total(s, p)), low = Math.min(...totals);
  for (const p of s.players) assert.equal(p.card.length, 3);
  assert.equal(total(s, s.players[0]), s.players[0].card.reduce((a, b) => a + b, 0) - s.course.reduce((a, h) => a + HOLES[h].par, 0));
  if (totals.filter(n => n === low).length === 1) assert.equal(s.over.title, `P${totals.indexOf(low) + 1} wins`);
  else assert.equal(s.over.title, 'Tie');
  assert.equal(s.over.score, undefined, 'only a round alone counts for the best score');
  assert.match(s.over.sub, /^P1 {2}(E|[+-]\d+) {5}P2 /);
});

test('a round alone ends with the score against par', () => {
  for (const [cards, title, score] of [[[2, 3, 3], '2 under', -2], [[3, 4, 3], 'Level par', 0], [[4, 6, 3], '3 over', 3]]) {
    const s = create({ seed: 1, holes: 0 });
    s.course = [0, 1, 4];
    s.n = 2;
    s.hole = 4;
    Object.assign(s.players[0], { card: cards, done: true });
    s.phase = 'card';
    s.phaseT = 0;
    until(s, x => x.over, () => 'ok', 3);
    assert.deepEqual([s.over.title, s.over.score, s.over.win, s.over.sub], [title, score, score <= 0, `${cards.reduce((a, b) => a + b)} strokes`]);
  }
});

test('whole rounds with practice players end, for every number of players and holes', () => {
  const sounds = new Set();
  for (let players = 0; players < 4; players++) {
    for (let holes = 0; holes < 3; holes++) {
      for (const seed of players === 0 ? [1, 2, 3, 4, 5, 6] : [11, 12]) {
        const { s, seconds, sounds: heard } = round({ seed, players, holes }, makeBot([0.9, 0.6, 0.3][seed % 3]));
        const n = (holes + 1) * 3, name = `${players + 1} players, ${n} holes, seed ${seed}`;
        assert.ok(s.over, name + ' never ended');
        assert.ok(seconds > n * 12 && seconds < n * (players + 1) * 150, `${name} took ${seconds.toFixed(0)}s`);
        for (const p of s.players) {
          assert.equal(p.card.length, n, name);
          p.card.forEach((strokes, i) => assert.ok(strokes >= 1 && strokes <= HOLES[s.course[i]].par + 4, name));
        }
        if (players === 0) assert.equal(s.over.score, total(s, s.players[0]));
        assert.equal(typeof s.over.title, 'string');
        assert.equal(typeof s.over.win, 'boolean');
        for (const name of heard) sounds.add(name);
      }
    }
  }
  for (const name of sounds) assert.ok(SOUND_NAMES.includes(name), 'the kit has no sound called ' + name);
  assert.ok(sounds.size >= 8, 'a round makes many sounds: ' + [...sounds].join(' '));
});

test('the same seed and the same presses give the same round', () => {
  const withBot = seed => JSON.stringify(golf.peek(round({ seed, players: 1, holes: 1 }, makeBot(0.7)).s));
  assert.equal(withBot(21), withBot(21));
  assert.notEqual(withBot(21), withBot(22));
  const wild = seed => {
    const dice = { seed: 99 }, s = create({ seed, players: 2, holes: 2 }), marks = [];
    for (let n = 0; n < 4 * 3600 && !s.over; n++) {
      step(s, DT, rnd(dice) < 0.08 ? { [KEYS[Math.floor(rnd(dice) * KEYS.length)]]: true } : {});
      s.events.length = 0;
      if (n % 1800 === 0) marks.push(JSON.stringify(golf.peek(s)));
    }
    return marks.join('\n') + JSON.stringify(golf.peek(s));
  };
  assert.equal(wild(5), wild(5));
  assert.notEqual(wild(5), wild(6));
});

test('ten minutes of wild presses and five minutes of none never break it', () => {
  const dice = { seed: 2026 };
  let s = create({ seed: 1, players: 3, holes: 0 }), games = 0, shots = 0;
  const sounds = new Set();
  for (let n = 0; n < 10 * 3600; n++) {
    const input = {};
    if (rnd(dice) < 0.14) input[KEYS[Math.floor(rnd(dice) * KEYS.length)]] = true;
    if (rnd(dice) < 0.03) input[KEYS[Math.floor(rnd(dice) * KEYS.length)]] = true;
    step(s, DT, input);
    assert.ok(finite(s), `a number went bad at ${(n / 60).toFixed(1)}s`);
    assert.ok(s.ball.x >= 0 && s.ball.x <= HOLES[s.hole].w && s.ball.y >= 0 && s.ball.y <= HOLES[s.hole].h && s.ball.z >= 0, 'the ball stays on the board');
    for (const e of s.events) { if (e.sfx) sounds.add(e.sfx); if (e.type === 'hit') shots++; }
    s.events.length = 0;
    if (s.over) { games++; s = create({ seed: games + 1, players: games % 4, holes: games % 3 }); }
  }
  assert.ok(shots > 100, `wild presses made ${shots} shots`);
  for (const name of sounds) assert.ok(SOUND_NAMES.includes(name), name);
  const idle = create({ seed: 8 });
  for (let n = 0; n < 5 * 3600; n++) step(idle, DT, {});
  assert.ok(finite(idle));
  assert.deepEqual([idle.phase, idle.players[0].strokes, idle.over], ['aim', 0, null]);
  // After the end the game still steps.
  const done = round({ seed: 2, holes: 0 }, makeBot(0.8)).s;
  const was = JSON.stringify(golf.peek(done));
  for (let n = 0; n < 600; n++) step(done, DT, { ok: true });
  assert.equal(JSON.stringify(golf.peek(done)), was);
});

test('a steady hand beats a shaky one, and the practice player finishes its holes', () => {
  const mean = skill => {
    let sum = 0, pickups = 0;
    const perHole = Array(9).fill(0);
    for (let seed = 1; seed <= 16; seed++) {
      const got = round({ seed: seed * 13, holes: 2 }, makeBot(skill));
      assert.ok(got.s.over);
      sum += got.s.over.score;
      pickups += got.pickups;
      got.s.players[0].card.forEach((strokes, i) => { perHole[i] += (strokes - COURSE[i].par) / 16; });
    }
    return { score: sum / 16, pickups, perHole };
  };
  const sharp = mean(0.95), fair = mean(0.6), shaky = mean(0.2);
  assert.ok(sharp.score < fair.score - 1 && fair.score < shaky.score - 2, `sharp ${sharp.score.toFixed(1)}, fair ${fair.score.toFixed(1)}, shaky ${shaky.score.toFixed(1)}`);
  assert.ok(shaky.score - sharp.score >= 5, `sharp ${sharp.score.toFixed(1)}, shaky ${shaky.score.toFixed(1)}`);
  assert.ok(sharp.score > -12 && shaky.score < 12, 'no one is a machine and no one is lost');
  // The player behind the title screen holes out. It does not hack at one hole until the limit.
  const own = mean(0.6);
  assert.ok(own.pickups <= 3, `${own.pickups} holes given up in 144`);
  own.perHole.forEach((over, i) => assert.ok(over < 1, `hole ${i + 1} costs it ${over.toFixed(2)} over par`));
  for (let seed = 1; seed <= 6; seed++) {
    const s = create({ seed, holes: 2, demo: true });
    let n = 0;
    for (; !s.over && n < 30 * 3600; n++) { const input = {}; for (const key of golf.bot(s)) input[key] = true; step(s, DT, input); assert.notEqual(s.phase, 'card', 'no scorecard behind the title'); s.events.length = 0; }
    assert.ok(s.over, 'the round behind the title ends');
  }
});

// A canvas that takes any drawing call and draws nothing, so a mistake in the picture code throws here.
function blankCanvas() {
  const ink = () => new Proxy({}, { get: (_, key) => (key === 'addColorStop' ? () => {} : undefined) });
  const canvas = { width: 1920, height: 1080, ownerDocument: { createElement: () => blankCanvas() } };
  const plain = ['fillStyle', 'strokeStyle', 'font', 'globalAlpha', 'lineWidth', 'lineCap', 'lineJoin', 'textAlign', 'textBaseline', 'globalCompositeOperation'];
  const g = new Proxy({ canvas }, {
    get(target, key) {
      if (key in target) return target[key];
      if (key === 'measureText') return text => ({ width: String(text).length * 16 });
      if (/^create(Linear|Radial)Gradient$/.test(key)) return ink;
      return typeof key === 'string' && !plain.includes(key) ? () => {} : undefined;
    },
    set(target, key, value) { target[key] = value; return true; },
  });
  canvas.getContext = () => g;
  return canvas;
}
test('the picture draws every moment of a round without a fault', () => {
  const g = blankCanvas().getContext(), sparks = { add() {}, burst() {}, step() {}, draw() {} };
  const phases = new Set();
  for (const [opts, skill] of [[{ seed: 3, players: 3, holes: 2 }, 0.3], [{ seed: 4, players: 0, holes: 0 }, 0.9], [{ seed: 5, players: 1, holes: 0, demo: true }, 0.5]]) {
    const s = create(opts), bot = makeBot(skill), view = { t: 0, dt: DT * 4, fx: sparks, events: [], demo: Boolean(opts.demo), shake() {} };
    for (let n = 0; !s.over && n < 60 * 3600; n++) {
      const input = {};
      for (const key of bot(s)) input[key] = true;
      step(s, DT, input);
      if (n % 4) continue;
      view.t = n / 60;
      view.events = s.events;
      s.events = [];
      draw(g, s, view);
      phases.add(s.phase);
    }
    assert.ok(s.over);
    draw(g, s, view);
    phases.add(s.phase);
  }
  assert.deepEqual([...phases].sort(), ['aim', 'card', 'fly', 'holed', 'intro', 'over', 'power', 'rest', 'splash'].sort());
  // Five yards are two units, and the board shows yards.
  assert.equal(YARD, 0.4);
});
