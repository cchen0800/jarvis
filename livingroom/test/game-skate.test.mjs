// Skate, checked with no browser: whole runs by the practice skaters, the
// rules one at a time, and a walk along the street that proves every cone,
// gap and stair set can be cleared with a tap that is early or late.
import test from 'node:test';
import assert from 'node:assert/strict';
import { DT, SOUND_NAMES, rnd, KEYS } from '../public/games/kit.js';
import game, {
  create, step, build, warp, floor, pace, hang, airLeft, makeBot, peek, value, times, isHazard,
  TRICKS, GRINDS, RANKS, PUSH, HALF, EDGE, GRACE, MANUAL_T, RUN_T, LIVES,
} from '../public/games/skate.js';

const sounds = new Set();
// One step, the way the runner takes it: the events are read and cleared.
function tick(s, keys = []) {
  const input = {};
  for (const key of keys) input[key] = true;
  step(s, DT, input);
  for (const e of s.events) if (e.sfx) sounds.add(e.sfx);
  const events = s.events;
  s.events = [];
  return events;
}
function wait(s, seconds, stop = () => false) {
  const out = [];
  for (let i = 0, n = Math.round(seconds / DT); i < n && !stop(s); i++) out.push(...tick(s));
  return out;
}
// Every number in the state, however deep, must be a real number.
function sound(value, path = 'state') {
  if (typeof value === 'number') assert.ok(Number.isFinite(value), path + ' is ' + value);
  else if (value && typeof value === 'object') for (const key of Object.keys(value)) sound(value[key], path + '.' + key);
}
// A whole run by a practice skater. `most` is the longest it may take.
function play(opts, bot, most) {
  const s = create(opts);
  let steps = 0;
  while (!s.over && steps++ < most / DT) {
    tick(s, bot(s));
    if (steps % 240 === 0) sound(s);
  }
  sound(s);
  return s;
}
const mean = list => list.reduce((n, v) => n + v, 0) / list.length;
const first = (s, test) => s.street.find(test);
// A run on an empty street, for the rules that need room.
function open(opts = {}) {
  const s = create({ seed: 2, ...opts });
  s.street = [];
  s.gen.x = 1e12;
  return s;
}

test('the game is what the runner expects', () => {
  assert.equal(game.id, 'skate');
  assert.equal(game.name, 'Skate');
  assert.equal(typeof game.tagline, 'string');
  for (const part of ['create', 'step', 'draw', 'bot', 'peek', 'bestLabel']) assert.equal(typeof game[part], 'function', part);
  assert.deepEqual(game.options.map(o => o.key), ['mode', 'speed']);
  for (const o of game.options) assert.ok(o.values.length > 1 && o.start < o.values.length && o.label);
  const s = create({ mode: 1, speed: 2, seed: 9, demo: true });
  assert.ok(Number.isInteger(s.seed));
  assert.equal(s.t, 0);
  assert.deepEqual(s.events, []);
  assert.equal(s.over, null);
  assert.equal(s.demo, true);
  assert.equal(game.bestLabel(12345), 'Best  12,345');
  const p = peek(s);
  for (const key of ['t', 'dist', 'speed', 'score', 'combo', 'lives', 'timeLeft', 'air', 'grinding', 'bailing', 'trick', 'over']) assert.ok(key in p, key);
  // A wrong option from an old save does not break the start.
  assert.equal(create({ mode: 7, speed: -3 }).speed, 0);
});

test('whole runs end, in both modes and at every speed', () => {
  for (const mode of [0, 1]) for (const speed of [0, 1, 2]) for (let seed = 1; seed <= 6; seed++) {
    for (const bot of [game.bot, makeBot(0.3)]) {
      const s = play({ mode, speed, seed: seed * 7 + mode }, bot, mode === 0 ? RUN_T + 12 : 45 * 60);
      assert.ok(s.over, `mode ${mode} speed ${speed} seed ${seed} did not end, t=${s.t.toFixed(0)}`);
      assert.equal(s.over.score, s.score);
      assert.equal(typeof s.over.title, 'string');
      assert.equal(s.over.win, s.score >= RANKS.at(-1)[0]);
      if (mode === 0) assert.ok(s.t >= RUN_T - 0.5 && s.time === 0);
      else assert.equal(s.lives, 0);
      // The run goes on being stepped under the end screen.
      wait(s, 3);
      sound(s);
      assert.ok(s.sk.v < 1);
    }
  }
});

test('the practice skater behind the title clears most of a run and scores', () => {
  const runs = [1, 2, 3, 4, 5, 6, 7, 8].map(seed => play({ seed, demo: true }, game.bot, RUN_T + 12));
  assert.ok(mean(runs.map(s => s.bails)) <= 3, 'bails ' + runs.map(s => s.bails));
  assert.ok(mean(runs.map(s => s.score)) >= RANKS.at(-1)[0], 'scores ' + runs.map(s => s.score));
  for (const s of runs) assert.ok(s.sk.x > 40000, 'it went ' + s.sk.x);
});

test('the same seed and the same taps give the same run', () => {
  const run = seed => {
    const s = create({ seed, mode: 0 }), dice = { seed: 99 };
    for (let i = 0; i < 60 * 100 && !s.over; i++) tick(s, rnd(dice) < 0.04 ? [KEYS[Math.floor(rnd(dice) * 5)]] : []);
    assert.ok(s.over);
    return JSON.stringify(peek(s));
  };
  assert.equal(run(4), run(4));
  assert.notEqual(run(4), run(5));
  const a = play({ seed: 21 }, makeBot(0.7), 120), b = play({ seed: 21 }, makeBot(0.7), 120);
  assert.equal(JSON.stringify(peek(a)), JSON.stringify(peek(b)));
  // The street does not depend on the taps.
  const quiet = create({ seed: 4 }), busy = create({ seed: 4 });
  build(quiet, 30000);
  for (let i = 0; i < 300; i++) tick(busy, i % 50 === 0 ? ['up'] : []);
  build(busy, 30000);
  const far = s => JSON.stringify(s.street.filter(p => p.x0 > 8000 && p.x0 < 30000).map(p => [p.kind, p.x0, p.x1]));
  assert.equal(far(quiet), far(busy));
});

test('ten minutes of random taps never break it', () => {
  const dice = { seed: 314 };
  let s = create({ seed: 1, mode: 1, speed: 2 }), runs = 0;
  for (let i = 0; i < 60 * 600; i++) {
    const keys = KEYS.filter(() => rnd(dice) < 0.05);
    tick(s, keys);
    if (i % 600 === 0) sound(s);
    if (s.over) {
      sound(s);
      s = create({ seed: ++runs, mode: runs % 2, speed: runs % 3 });
    }
  }
  assert.ok(runs >= 5, 'runs ' + runs);
});

test('a run with no taps at all ends', () => {
  const timed = create({ seed: 3, mode: 0 });
  wait(timed, RUN_T + 10, s => s.over);
  assert.ok(timed.over && timed.bails > 3);
  assert.equal(timed.score, 0);
  assert.equal(timed.over.win, false);
  const lives = create({ seed: 3, mode: 1 });
  wait(lives, 120, s => s.over);
  assert.ok(lives.over && lives.bails === LIVES && lives.lives === 0);
});

test('an ollie clears a cone, and no ollie hits it', () => {
  const hit = create({ seed: 2 }), cone = first(hit, p => p.kind === 'block');
  const events = wait(hit, 8, s => s.sk.mode === 'bail');
  assert.equal(hit.sk.mode, 'bail');
  assert.ok(events.some(e => e.type === 'bail' && e.why === 'block'));
  assert.ok(Math.abs(hit.sk.x - cone.x0) < 80);

  const clear = create({ seed: 2 });
  wait(clear, 8, s => s.sk.x >= (cone.x0 + cone.x1) / 2 - (s.sk.v * hang()) / 2);
  tick(clear, ['up']);
  assert.equal(clear.sk.mode, 'air');
  wait(clear, 2, s => s.sk.mode !== 'air');
  assert.equal(clear.sk.mode, 'roll');
  assert.ok(clear.sk.x > cone.x1);
  assert.deepEqual(clear.combo.map(c => c.name), ['Ollie']);
  wait(clear, GRACE + 0.1);
  assert.equal(clear.score, 50);
  assert.equal(clear.bails, 0);
});

test('a flip that comes round scores, and one cut short bails', () => {
  for (const [key, trick] of Object.entries(TRICKS)) {
    const s = open();
    tick(s, ['up']);
    tick(s, [key]);
    assert.equal(peek(s).trick, trick.name);
    wait(s, 2, q => q.sk.mode !== 'air');
    assert.equal(s.sk.mode, 'roll', trick.name);
    assert.deepEqual(s.combo.map(c => c.name), [trick.name]);
    wait(s, GRACE + 0.1);
    assert.equal(s.score, trick.pts);
  }
  const late = open();
  tick(late, ['up']);
  wait(late, 9, s => airLeft(s) < TRICKS.left.time * 0.6);
  tick(late, ['left']);
  wait(late, 2, s => s.sk.mode !== 'air');
  assert.equal(late.sk.mode, 'bail');
  assert.equal(late.bails, 1);
  wait(late, 3);
  assert.equal(late.score, 0);
});

test('two flips fit in one big air', () => {
  const s = create({ seed: 2 });
  const kicker = (build(s, 60000), first(s, p => p.kind === 'kicker'));
  warp(s, kicker.x0 - 60);
  wait(s, 2, q => q.sk.x > kicker.x0 + 30);
  tick(s, ['up']);
  wait(s, 2, q => q.sk.mode === 'air');
  assert.ok(s.sk.vz > 1000, 'the loaded kicker throws higher');
  tick(s, ['left']);
  tick(s, ['right']);
  wait(s, 3, q => q.sk.mode !== 'air');
  assert.equal(s.sk.mode, 'roll');
  assert.deepEqual(s.combo.map(c => c.name), ['Kickflip', 'Heelflip']);
  assert.equal(value(s), (TRICKS.left.pts + TRICKS.right.pts) * 2);
});

test('a second flip tapped too late is dropped, not a bail', () => {
  // The way a held arrow arrives: the first tap, then more taps after a wait.
  const held = open();
  tick(held, ['up']);
  tick(held, ['left']);
  wait(held, 0.3);
  tick(held, ['left']);
  wait(held, 0.14);
  tick(held, ['left']);
  wait(held, 0.14);
  tick(held, ['left']);
  wait(held, 2, s => s.sk.mode !== 'air');
  assert.equal(held.sk.mode, 'roll');
  assert.equal(held.bails, 0);
  assert.ok(held.combo.every(c => c.name === 'Kickflip') && held.combo.length >= 1);
  // Two quick taps in an ollie are two flips.
  const two = open();
  tick(two, ['up']);
  tick(two, ['left']);
  tick(two, ['down']);
  wait(two, 2, s => s.sk.mode !== 'air');
  assert.deepEqual(two.combo.map(c => c.name), ['Kickflip', 'Pop Shove-it']);
  assert.equal(two.bails, 0);
});

test('a grind scores while it lasts and ends at the end of the rail', () => {
  const s = create({ seed: 2 }), curb = first(s, p => p.kind === 'rail');
  warp(s, curb.x0 - s.sk.v * 0.3);
  tick(s, ['up']);
  // OK a little early still locks in: the tap is held for half a second.
  tick(s, ['ok']);
  wait(s, 1, q => q.sk.mode === 'grind');
  assert.equal(s.sk.mode, 'grind');
  assert.equal(peek(s).trick, '50-50');
  assert.ok(s.sk.x >= curb.x0 - 16 && s.sk.z === curb.y0);
  const before = value(s);
  wait(s, 0.4);
  assert.ok(value(s) > before + 60, 'points grow on the rail');
  tick(s, ['left']);
  assert.equal(peek(s).trick, 'Boardslide');
  assert.equal(times(s), 2);
  tick(s, ['down']);
  assert.equal(peek(s).trick, 'Boardslide', 'a grind is held a moment before the next');
  wait(s, 9, q => q.sk.mode !== 'grind');
  assert.equal(s.sk.mode, 'air');
  assert.ok(Math.abs(s.sk.x - curb.x1) < 30, 'it came off at the end');
  wait(s, 2, q => q.sk.mode === 'roll');
  wait(s, GRACE + 0.1);
  assert.ok(s.score > (GRINDS.ok.pts + GRINDS.left.pts) * 2);
  assert.equal(s.bails, 0);

  // OK again comes off the rail early.
  const off = create({ seed: 2 });
  warp(off, curb.x0 - off.sk.v * 0.3);
  tick(off, ['up']);
  tick(off, ['ok']);
  wait(off, 1, q => q.sk.mode === 'grind');
  wait(off, 0.2);
  tick(off, ['ok']);
  assert.equal(off.sk.mode, 'air');
  assert.ok(off.sk.x < curb.x1 - 200);
});

test('OK with no rail near does nothing, and a rail does not hurt', () => {
  const s = create({ seed: 2 }), curb = first(s, p => p.kind === 'rail');
  tick(s, ['up']);
  tick(s, ['ok']);
  wait(s, 2, q => q.sk.mode !== 'air');
  assert.equal(s.sk.mode, 'roll');
  warp(s, curb.x0 - 200);
  wait(s, 9, q => q.sk.x > curb.x1 + 50);
  assert.equal(s.bails, 0);
  // OK on the ground is a push: faster for a moment.
  const v = s.sk.v;
  tick(s, ['ok']);
  wait(s, 0.3);
  assert.ok(s.sk.v > v * 1.1 && s.sk.v <= pace(s, s.sk.x) * PUSH + 1);
});

test('up just before landing is an ollie on landing', () => {
  for (const early of [0.05, 0.15, 0.25]) {
    const s = open();
    tick(s, ['up']);
    wait(s, 9, q => airLeft(q) <= early);
    tick(s, ['up']);
    assert.equal(s.sk.trick, null, 'too late for a 360 Flip, so no flip starts');
    const events = wait(s, early + 0.05);
    assert.deepEqual(events.filter(e => e.type === 'land' || e.type === 'ollie').map(e => e.type), ['land', 'ollie'], `a tap ${early}s early`);
    assert.equal(s.sk.mode, 'air');
    assert.ok(s.sk.airT < 0.1 && s.sk.vz > 0);
    assert.equal(s.bails, 0);
  }
  // Up early in the air is still a 360 Flip.
  const flip = open();
  tick(flip, ['up']);
  wait(flip, 0.1);
  tick(flip, ['up']);
  assert.equal(peek(flip).trick, '360 Flip');
  // Down just before landing is a manual on landing.
  const s = open();
  tick(s, ['up']);
  tick(s, ['left']);
  wait(s, 9, q => airLeft(q) <= 0.1);
  tick(s, ['down']);
  wait(s, 0.3);
  assert.equal(peek(s).manual, true);
  assert.deepEqual(s.combo.map(c => c.name), ['Kickflip', 'Manual']);
});

test('a manual holds the combo, then ends by itself', () => {
  const s = open();
  tick(s, ['up']);
  tick(s, ['left']);
  wait(s, 2, q => q.sk.mode === 'roll');
  tick(s, ['down']);
  wait(s, GRACE + 0.5);
  assert.equal(s.score, 0, 'not banked while the manual lasts');
  assert.equal(times(s), 2);
  tick(s, ['up']);
  assert.equal(peek(s).manual, false, 'an ollie ends the manual');
  tick(s, ['right']);
  wait(s, 2, q => q.sk.mode === 'roll');
  tick(s, ['down']);
  wait(s, MANUAL_T + 0.05);
  assert.equal(peek(s).manual, false);
  tick(s, ['down']);
  assert.equal(peek(s).manual, false, 'one manual for each landing');
  wait(s, GRACE + 0.1);
  assert.ok(s.score > (100 + 110 + 80) * 3);
  assert.equal(s.combo.length, 0);
});

test('a combo multiplies, and a bail drops it', () => {
  const s = open();
  tick(s, ['up']);
  tick(s, ['left']);
  wait(s, 2, q => q.sk.mode === 'roll');
  assert.equal(value(s), 100);
  wait(s, GRACE / 2);
  tick(s, ['up']);
  tick(s, ['right']);
  wait(s, 2, q => q.sk.mode === 'roll');
  assert.equal(times(s), 2);
  assert.equal(value(s), (100 + 110) * 2);
  wait(s, GRACE + 0.1);
  assert.equal(s.score, 420);
  assert.equal(s.combo.length, 0);
  // The same trick again is worth less, and does not raise the multiplier.
  tick(s, ['up']);
  tick(s, ['left']);
  wait(s, 2, q => q.sk.mode === 'roll');
  wait(s, GRACE / 2);
  tick(s, ['up']);
  tick(s, ['left']);
  wait(s, 2, q => q.sk.mode === 'roll');
  assert.equal(times(s), 1);
  assert.equal(value(s), 175);
  // Now a bail with the combo in hand.
  wait(s, GRACE / 2);
  tick(s, ['up']);
  wait(s, 9, q => airLeft(q) < 0.2);
  const events = tick(s, ['right']);
  events.push(...wait(s, 1, q => q.sk.mode === 'bail'));
  assert.equal(s.sk.mode, 'bail');
  assert.equal(events.find(e => e.type === 'bail').lost, 175);
  assert.equal(s.combo.length, 0);
  wait(s, 3);
  assert.equal(s.score, 420);
});

test('the clock ends a Run, and three bails end Endless', () => {
  const run = create({ seed: 8, mode: 0 });
  // In the air at the horn: the trick in hand still counts.
  wait(run, RUN_T - 0.4, s => false);
  warp(run, run.sk.x + 0);
  run.sk.safe = 9;
  tick(run, ['up']);
  tick(run, ['left']);
  wait(run, 0.5);
  assert.equal(run.time, 0);
  assert.equal(run.over, null, 'not over while the skater is in the air');
  tick(run, ['right']);
  wait(run, 3, s => s.over);
  assert.ok(run.over);
  assert.equal(run.over.score, run.score);
  assert.deepEqual(run.combo, []);
  assert.ok(run.t < RUN_T + 3);

  const endless = create({ seed: 8, mode: 1 });
  assert.equal(endless.lives, LIVES);
  wait(endless, RUN_T + 60, s => s.over);
  assert.ok(endless.over);
  assert.equal(endless.bails, 3);
  // The titles: a rank word above the lowest bar, the score below it.
  const ranked = create({ seed: 1 });
  ranked.score = RANKS[1][0] + 5;
  ranked.time = 0.01;
  wait(ranked, 1, s => s.over);
  assert.deepEqual([ranked.over.win, ranked.over.title], [true, 'Pro']);
  const low = create({ seed: 1 });
  low.score = 1200;
  low.time = 0.01;
  low.sk.safe = 9;
  wait(low, 1, s => s.over);
  assert.deepEqual([low.over.win, low.over.title], [false, '1,200']);
});

test('after a bail the skater is safe for a moment, and has room after it', () => {
  let ends = 0, bails = 0;
  for (let seed = 1; seed <= 12; seed++) {
    const s = create({ seed, mode: 0, speed: seed % 3 }), bot = makeBot(0.1);
    let was = false, since = 9;
    while (!s.over) {
      const events = tick(s, since < 0.6 ? [] : bot(s));
      since += DT;
      if (events.some(e => e.type === 'bail')) {
        // Nothing hits a skater who taps nothing in the half second after the safety ends.
        assert.ok(since > 0.6, `seed ${seed}: a bail ${since.toFixed(2)}s after the safety ended, at ${Math.round(s.sk.x)}`);
        bails++;
      }
      const now = s.sk.safe > 0;
      if (was && !now) {
        ends++;
        since = 0;
        const near = s.street.find(p => isHazard(p) && !p.done && p.x1 > s.sk.x - HALF);
        assert.ok(!near || near.x0 - s.sk.x >= s.sk.v * 0.85, 'room ahead when the safety ends');
      }
      was = now;
    }
  }
  assert.ok(bails > 30 && ends > 20, `bails ${bails}, safeties ended ${ends}`);
});

// The walk along the street. For each thing that can end a run, the skater
// is set down where the last thing could have left it at the latest, and
// one ollie is tried at every sixtieth of a second on the way in.
function walk(seed, speed, pushed) {
  const far = 42000, base = create({ seed, speed });
  build(base, far);
  const pieces = base.street.filter(p => p.x1 < far);
  const fresh = (piece, x) => {
    const s = structuredClone(base);
    warp(s, x);
    for (const p of s.street) if (p.x0 < piece.x0 && isHazard(p)) p.done = true;
    if (pushed) { s.sk.push = 99; s.sk.v = pace(s, x) * PUSH; }
    return s;
  };
  const out = [], landings = [];
  for (const piece of pieces) {
    const v = pace(base, piece.x0) * (pushed ? PUSH : 1);
    // The latest landing from anything that ends before this piece begins.
    const landed = Math.max(0, ...landings.filter(l => l.x1 < piece.x0).map(l => l.at));
    if (isHazard(piece)) {
      const start = Math.max(landed, piece.x0 - v * 1.5);
      const past = s => s.sk.mode === 'roll' && (piece.kind === 'block' ? s.sk.x - HALF > piece.x1 : s.sk.x > piece.x1 - EDGE);
      let run = 0, best = 0, tries = 0, worst = 0;
      for (let i = 0; i < 200; i++) {
        const s = fresh(piece, start);
        for (let n = 0; n < i && s.sk.mode === 'roll'; n++) tick(s);
        if (s.sk.mode !== 'roll') break;
        tries++;
        tick(s, ['up']);
        for (let n = 0; n < 240 && s.sk.mode !== 'bail' && !past(s); n++) tick(s);
        if (past(s) && s.bails === 0) { run++; best = Math.max(best, run); worst = Math.max(worst, s.sk.x); } else run = 0;
      }
      out.push({ seed, speed, pushed, kind: piece.look || piece.kind, x: piece.x0, v: Math.round(v), room: (piece.x0 - landed) / v, window: best * DT, tries });
      landings.push({ x1: piece.x1, at: worst });
    } else if (piece.kind === 'rail') {
      // The latest landing a rail can give: grind to its end, then ollie off.
      if (landed > piece.x1 - 300) continue;
      const s = fresh(piece, Math.max(landed, piece.x0 - v * 0.25));
      tick(s, ['up']);
      for (let n = 0; n < 60 && s.sk.mode === 'air'; n++) tick(s, ['ok']);
      if (s.sk.mode !== 'grind') continue;
      for (let n = 0; n < 600 && s.sk.x < piece.x1 - v * DT * 1.5; n++) tick(s);
      tick(s, ['up']);
      for (let n = 0; n < 240 && s.sk.mode === 'air'; n++) tick(s);
      assert.equal(s.bails, 0, `seed ${seed}: the end of the ${piece.look} at ${piece.x0} is a trap`);
      landings.push({ x1: piece.x1, at: s.sk.x });
    } else if (piece.kind === 'kicker') {
      if (landed > piece.x0) continue;
      const s = fresh(piece, Math.max(landed, piece.x0 - 40));
      for (let n = 0; n < 60 && s.sk.x < piece.x0 + 20; n++) tick(s);
      tick(s, ['up']);
      for (let n = 0; n < 60 && s.sk.mode === 'roll'; n++) tick(s);
      for (let n = 0; n < 240 && s.sk.mode === 'air'; n++) tick(s);
      assert.equal(s.bails, 0, `seed ${seed}: the kicker at ${piece.x0} throws the skater into something (${s.sk.why} at ${Math.round(s.sk.x)}, from ${Math.round(Math.max(landed, piece.x0 - 40))}, pushed ${pushed})`);
      landings.push({ x1: piece.x1, at: s.sk.x });
    }
  }
  return out;
}

test('every cone, gap and stair set has room before it and a wide window to clear it', () => {
  const all = [];
  for (const speed of [0, 1, 2]) for (let seed = 1; seed <= 10; seed++) for (const pushed of [false, true]) all.push(...walk(seed * 13 + speed, speed, pushed));
  assert.ok(all.length > 600, 'things checked: ' + all.length);
  const kinds = new Set(all.map(o => o.kind));
  for (const kind of ['cone', 'hydrant', 'bin', 'barrier', 'cones', 'grass', 'gravel', 'stairs']) assert.ok(kinds.has(kind), kind + ' was on a street');
  for (const o of all) {
    const where = `${o.kind} at ${o.x}, seed ${o.seed}, speed ${o.speed}${o.pushed ? ', pushed' : ''}`;
    assert.ok(o.room >= 0.5, `${where}: only ${o.room.toFixed(2)}s of street before it`);
    assert.ok(o.window >= 0.3, `${where}: the window is ${o.window.toFixed(3)}s`);
    // A tap a quarter of a second early or late clears a plain cone.
    if (o.kind === 'cone') assert.ok(o.window >= 0.5, `${where}: the window is ${o.window.toFixed(3)}s`);
  }
  const windows = all.map(o => o.window).sort((a, b) => a - b), rooms = all.map(o => o.room).sort((a, b) => a - b);
  console.log(`  street walk: ${all.length} things, window min ${windows[0].toFixed(2)}s median ${windows[windows.length >> 1].toFixed(2)}s, room min ${rooms[0].toFixed(2)}s median ${rooms[rooms.length >> 1].toFixed(2)}s`);
});

test('the street is laid out in order, on solid ground', () => {
  for (let seed = 1; seed <= 20; seed++) {
    const s = create({ seed, speed: seed % 3 });
    build(s, 80000);
    let level = 0, end = -1;
    for (const p of s.street) {
      assert.ok(p.x1 > p.x0, 'a piece has length');
      if (p.to !== undefined) {
        assert.ok(p.x0 >= end, 'pieces of ground do not overlap');
        assert.equal(p.from, level);
        level = p.to;
        end = p.x1;
        assert.ok(level <= 0 && level >= -120, 'the street stays near its first level');
      }
      if (p.kind === 'block' || p.kind === 'rough') {
        // Flat ground under it and around it.
        assert.equal(floor(s, p.x0 - 200), p.base);
        assert.equal(floor(s, p.x1 + 200), p.base);
      }
    }
    assert.ok(s.street.some(isHazard));
  }
});

test('a sure skater scores clearly more than a sloppy one', () => {
  const seeds = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];
  const score = skill => seeds.map(seed => play({ seed, speed: seed % 3 }, makeBot(skill), RUN_T + 12).score);
  const sure = score(0.95), mid = score(0.5), sloppy = score(0.1);
  console.log(`  mean score over ${seeds.length} runs: sure ${Math.round(mean(sure))}, middling ${Math.round(mean(mid))}, sloppy ${Math.round(mean(sloppy))}`);
  assert.ok(mean(sure) > mean(mid) * 1.5, `${mean(sure)} against ${mean(mid)}`);
  assert.ok(mean(mid) > mean(sloppy) * 1.5, `${mean(mid)} against ${mean(sloppy)}`);
  assert.ok(sure.filter((v, i) => v > sloppy[i]).length >= 11);
});

test('the picture is drawn through a whole run and never throws', () => {
  // A canvas that takes every call and draws nothing.
  const blank = () => {
    const ink = new Proxy({}, { get: (_, key) => (key === 'addColorStop' ? () => {} : undefined) });
    const canvas = { width: 1920, height: 1080, ownerDocument: { createElement: () => blank() } };
    const g = new Proxy({ canvas }, {
      get: (own, key) => (key in own ? own[key] : key === 'measureText' ? text => ({ width: String(text).length * 20 }) : /^create/.test(key) ? () => ink : () => {}),
      set: (own, key, value) => { own[key] = value; return true; },
    });
    canvas.getContext = () => g;
    return canvas;
  };
  const fx = { list: [], add() {}, burst() {}, step() {}, draw() {} };
  for (const [opts, bot] of [[{ seed: 5, mode: 0 }, game.bot], [{ seed: 6, mode: 1, speed: 2 }, makeBot(0.2)], [{ seed: 7, demo: true }, game.bot]]) {
    const s = create(opts), g = blank().getContext();
    // To the end of the run, and three seconds of the end screen after it.
    for (let i = 0, after = 0; i < 60 * 900 && after < 180; i++) {
      if (s.over) after++;
      const input = {};
      for (const key of s.over ? [] : bot(s)) input[key] = true;
      step(s, DT, input);
      if (i % 3) continue;
      const events = s.events;
      s.events = [];
      game.draw(g, s, { t: i * DT, dt: DT * 3, fx, events, demo: Boolean(opts.demo), shake() {} });
    }
    assert.ok(s.over);
    sound(s);
  }
});

test('every sound is one the kit can make', () => {
  assert.ok(sounds.size >= 8, [...sounds].join(' '));
  for (const name of sounds) assert.ok(SOUND_NAMES.includes(name), name);
});
