// Brawl: the rules of the game in public/games/brawl.js, with no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import brawl, { create, step, makeBot, STAGE, PLATS, BLAST, ATK, LIVES, BUFFER, DASH, SUDDEN, CAP } from '../public/games/brawl.js';
import { DT, KEYS, SOUND_NAMES, rnd } from '../public/games/kit.js';

const NUMBERS = ['x', 'y', 'vx', 'vy', 'dmg', 'stun', 'safe', 'lives'];
function sound(s) {
  for (const f of s.fighters) for (const key of NUMBERS) assert.ok(Number.isFinite(f[key]), `fighter ${f.id} has a broken ${key}: ${f[key]}`);
  assert.ok(Number.isFinite(s.t) && Number.isFinite(s.clock) && Number.isFinite(s.seed));
}
// One step with these keys down. The events of that step come back.
function tap(s, ...keys) {
  const input = {};
  for (const key of keys) input[key] = true;
  step(s, DT, input);
  return s.events.splice(0);
}
// Steps with no taps for `seconds`, or until `when(state)` is true.
function wait(s, seconds, when = null) {
  const seen = [];
  for (let i = 0; i < Math.round(seconds / DT) && !(when && when(s)); i++) seen.push(...tap(s));
  if (when) assert.ok(when(s), 'the game never got there');
  return seen;
}
// A 1 on 1 fight past the countdown where nobody thinks, so a check can
// move both fighters by hand. `me` is yours, `foe` is the other one.
function arena(opts = {}) {
  const s = create({ seed: 5, level: 1, mode: 0, ...opts });
  for (const f of s.fighters) f.cpu = false;
  wait(s, 5, x => x.phase === 'fight');
  const [me, foe] = s.fighters;
  Object.assign(me, { x: 800, face: 1 });
  Object.assign(foe, { x: 900, face: -1 });
  return { s, me, foe };
}
function lift(f, x, y) {
  Object.assign(f, { x, y, vx: 0, vy: 0, ground: -1 });
}
// A whole match with a practice player. Checks every step, and keeps what
// a later check wants to ask about.
function match(opts, bot, most = 300) {
  const s = create(opts), sfx = new Set(), taps = [], still = s.fighters.map(() => 0);
  let selfKo = 0, longestStill = 0;
  for (let n = 0; !s.over && n < most * 60; n++) {
    const keys = bot ? bot(s) : [];
    taps.push(keys);
    const events = tap(s, ...keys);
    sound(s);
    for (const e of events) {
      if (e.sfx) sfx.add(e.sfx);
      if (e.type === 'ko' && e.who > 0 && e.by < 0) selfKo++;
    }
    // How long a CPU fighter that could act has stood on one spot.
    for (const f of s.fighters) {
      const idle = f.cpu && s.phase === 'fight' && !f.out && f.dead <= 0 && f.ground >= 0 && Math.abs(f.vx) < 5 && !f.atk && f.stun <= 0 && f.lag <= 0;
      still[f.id] = idle ? still[f.id] + DT : 0;
      longestStill = Math.max(longestStill, still[f.id]);
    }
  }
  return { s, sfx, taps, selfKo, longestStill };
}
const wins = (opts, bot, seeds) => seeds.reduce((n, seed) => n + (match({ ...opts, seed }, bot).s.over?.win ? 1 : 0), 0);
const seeds = n => Array.from({ length: n }, (_, i) => 101 + i * 7919);

test('the game has the shape the runner asks for', () => {
  assert.equal(brawl.id, 'brawl');
  assert.equal(brawl.name, 'Brawl');
  assert.ok(brawl.tagline.length > 0 && !brawl.tagline.includes(String.fromCharCode(0x2014)));
  assert.deepEqual(brawl.options.map(o => o.key), ['level', 'mode']);
  assert.deepEqual(brawl.options[0].values, ['Easy', 'Normal', 'Hard']);
  assert.deepEqual(brawl.options[1].values, ['1 on 1', 'Free for all']);
  for (const key of ['create', 'step', 'draw', 'bot', 'peek']) assert.equal(typeof brawl[key], 'function');
  const s = create({ seed: 9, level: 1, mode: 0 });
  assert.equal(s.seed, 9);
  assert.equal(s.t, 0);
  assert.deepEqual(s.events, []);
  assert.equal(s.over, null);
  assert.equal(s.fighters.length, 2);
  assert.equal(create({ seed: 9, mode: 1 }).fighters.length, 4);
  // What the checks read: plain, and the same shape in both modes.
  const seen = brawl.peek(create({ seed: 9, mode: 1 }));
  assert.equal(seen.phase, 'ready');
  assert.equal(seen.over, null);
  assert.deepEqual(seen.fighters.map(f => f.you), [true, false, false, false]);
  assert.deepEqual(seen.fighters.map(f => f.lives), [LIVES, LIVES, LIVES, LIVES]);
  assert.deepEqual(Object.keys(seen.fighters[0]), ['you', 'lives', 'damage', 'x', 'y', 'air', 'out']);
  assert.doesNotThrow(() => JSON.stringify(seen));
});

test('the countdown holds everyone, and the title screen skips it', () => {
  const s = create({ seed: 3 }), x = s.fighters[0].x;
  const seen = [];
  for (let i = 0; i < 60; i++) seen.push(...tap(s, 'right'));
  assert.equal(s.phase, 'ready');
  assert.equal(s.fighters[0].x, x, 'nobody moves before Go');
  seen.push(...wait(s, 3, st => st.phase === 'fight'));
  assert.deepEqual(seen.filter(e => e.type === 'count').map(e => e.n), [3, 2, 1]);
  assert.ok(seen.some(e => e.type === 'go'));
  const demo = create({ seed: 3, demo: true });
  const quiet = wait(demo, 1, st => st.phase === 'fight');
  assert.ok(demo.t < 0.8);
  assert.equal(quiet.filter(e => e.type === 'count').length, 0);
});

test('whole matches end, in both modes and at every level, with every number sound', () => {
  const used = new Set();
  for (const mode of [0, 1]) for (const level of [0, 1, 2]) for (const seed of seeds(6)) {
    const { s, sfx, selfKo, longestStill } = match({ seed, level, mode }, brawl.bot);
    const what = `mode ${mode} level ${level} seed ${seed}`;
    assert.ok(s.over, `${what}: a match must end`);
    assert.ok(s.clock <= CAP + 0.1 && s.t < CAP + 30, `${what}: ended at ${s.t.toFixed(0)}s`);
    assert.equal(typeof s.over.win, 'boolean');
    assert.ok(s.over.title.length > 0 && typeof s.over.sub === 'string');
    assert.equal(s.fighters[0].out, !s.over.win && s.over.sub !== 'Time', what);
    if (s.over.win) assert.ok(s.fighters.slice(1).every(f => f.out), `${what}: a win means nobody else is left`);
    assert.equal(selfKo, 0, `${what}: a CPU fighter fell with no hit behind it`);
    assert.ok(longestStill < 2.5, `${what}: a CPU fighter stood still for ${longestStill.toFixed(1)}s`);
    for (const name of sfx) used.add(name);
  }
  for (const name of used) assert.ok(SOUND_NAMES.includes(name), `no sound called ${name}`);
  // The fight is not silent: the main sounds were all heard.
  for (const name of ['hit', 'smash', 'boom', 'jump', 'land', 'swing', 'tick', 'horn']) assert.ok(used.has(name), `never heard ${name}`);
});

test('the same seed and the same taps give the same match', () => {
  for (const mode of [0, 1]) {
    const first = match({ seed: 77, level: 2, mode }, makeBot(0.6));
    const again = create({ seed: 77, level: 2, mode });
    const half = Math.floor(first.taps.length / 2);
    let middle = null;
    first.taps.forEach((keys, i) => {
      tap(again, ...keys);
      if (i === half) middle = JSON.stringify(brawl.peek(again));
    });
    assert.equal(JSON.stringify(brawl.peek(again)), JSON.stringify(brawl.peek(first.s)));
    // And the practice player itself plays the same match twice.
    const twin = match({ seed: 77, level: 2, mode }, makeBot(0.6));
    assert.equal(JSON.stringify(brawl.peek(twin.s)), JSON.stringify(brawl.peek(first.s)));
    assert.ok(middle && middle !== JSON.stringify(brawl.peek(again)));
    // Another seed is another match.
    const other = match({ seed: 78, level: 2, mode }, makeBot(0.6));
    assert.notEqual(JSON.stringify(other.taps), JSON.stringify(first.taps));
  }
});

test('ten minutes of random taps never break it', () => {
  for (const mode of [0, 1]) {
    const dice = { seed: 4242 + mode };
    let s = create({ seed: 31 + mode, level: 2, mode }), matches = 0;
    const sfx = new Set();
    for (let i = 0; i < 600 * 60; i++) {
      const keys = KEYS.filter(() => rnd(dice) < 0.07);
      for (const e of tap(s, ...keys)) if (e.sfx) sfx.add(e.sfx);
      sound(s);
      if (s.over) { matches++; s = create({ seed: 31 + matches * 13 + mode, level: matches % 3, mode }); }
    }
    assert.ok(matches >= 2, 'the matches kept ending');
    for (const name of sfx) assert.ok(SOUND_NAMES.includes(name), `no sound called ${name}`);
  }
});

test('five minutes with no taps: the CPU finishes the match', () => {
  for (const mode of [0, 1]) for (const level of [0, 1, 2]) {
    const s = create({ seed: 600 + level, level, mode });
    let endedAt = null;
    for (let i = 0; i < 300 * 60; i++) {
      tap(s);
      sound(s);
      if (s.over && endedAt === null) endedAt = s.t;
    }
    assert.ok(s.over, `mode ${mode} level ${level}: it must end`);
    assert.equal(s.over.win, false);
    assert.ok(s.fighters[0].out, 'the fighter who never moved is out');
    assert.ok(endedAt <= CAP + 10, `mode ${mode} level ${level}: ended at ${endedAt.toFixed(0)}s`);
  }
});

test('a hit raises damage, and three taps in rhythm are three hits', () => {
  const { s, me, foe } = arena();
  const seen = [...tap(s, 'ok'), ...wait(s, 0.14)];
  assert.equal(foe.dmg, ATK.jab1.dmg);
  assert.ok(seen.some(e => e.type === 'hit' && e.to === 1 && e.by === 0));
  assert.equal(foe.ground, 0, 'a light hit pushes, it does not launch');
  seen.push(...wait(s, 0.06), ...tap(s, 'ok'), ...wait(s, 0.2), ...tap(s, 'ok'), ...wait(s, 0.3));
  assert.deepEqual(seen.filter(e => e.type === 'swing').map(e => e.kind), ['jab1', 'jab2', 'jab3']);
  assert.equal(foe.dmg, ATK.jab1.dmg + ATK.jab2.dmg + ATK.jab3.dmg);
  assert.equal(foe.ground, -1, 'the third hit launches');
  assert.ok(foe.vx > 0 && foe.x > 900, 'away from the one who hit');
  assert.equal(me.dmg, 0);
  // Out of rhythm, the count starts again.
  const slow = arena();
  const kinds = [...tap(slow.s, 'ok'), ...wait(slow.s, 1.2), ...tap(slow.s, 'ok'), ...wait(slow.s, 0.3)].filter(e => e.type === 'swing').map(e => e.kind);
  assert.deepEqual(kinds, ['jab1', 'jab1']);
});

test('the same hit throws a fighter with high damage farther', () => {
  const thrown = (dmg, clock = 0) => {
    const { s, me, foe } = arena();
    foe.dmg = dmg;
    if (clock) { s.clock = clock; wait(s, 0.05); }
    lift(me, 880, 430);
    tap(s, 'down');
    wait(s, 2, st => foe.stun > 0);
    const speed = Math.hypot(foe.vx, foe.vy);
    let far = 0;
    for (let i = 0; i < 150 && foe.dead <= 0; i++) { tap(s); far = Math.max(far, Math.hypot(foe.x - 900, foe.y - STAGE.y)); }
    return { speed, far, gone: foe.lives < LIVES, sudden: s.sudden };
  };
  const low = thrown(0), mid = thrown(60), high = thrown(140);
  assert.ok(mid.speed > low.speed * 1.3 && high.speed > mid.speed * 1.3, `${low.speed} ${mid.speed} ${high.speed}`);
  assert.ok(mid.far > low.far + 100 && high.far > mid.far + 100, `${low.far} ${mid.far} ${high.far}`);
  assert.equal(low.gone, false, 'a fresh fighter survives a slam');
  // Late in a long match every hit throws much farther.
  const late = thrown(0, SUDDEN + 30);
  assert.equal(late.sudden, true);
  assert.ok(late.speed > low.speed * 2, `${late.speed} against ${low.speed}`);
});

test('crossing a blast line costs one life and brings the fighter back', () => {
  for (const [side, x, y] of [['right', BLAST.right + 5, 300], ['left', BLAST.left - 5, 300], ['top', 960, BLAST.top - 5], ['bottom', 300, BLAST.bottom + 70]]) {
    const { s, foe } = arena();
    foe.dmg = 80;
    lift(foe, x, y);
    const seen = [...tap(s), ...tap(s)];
    const ko = seen.find(e => e.type === 'ko');
    assert.ok(ko, `${side}: no knock out`);
    assert.equal(ko.side, side);
    assert.equal(ko.who, 1);
    assert.equal(foe.lives, LIVES - 1);
    assert.ok(foe.dead > 0 && !foe.out);
    assert.equal(s.over, null);
    seen.push(...wait(s, 3, () => foe.dead <= 0));
    assert.ok(seen.some(e => e.type === 'spawn'));
    assert.ok(foe.x > STAGE.x0 && foe.x < STAGE.x1 && foe.y < STAGE.y, 'back in over the island');
    assert.ok(foe.safe > 1, 'safe for a moment');
    assert.equal(foe.dmg, 0);
    wait(s, 3, () => foe.ground >= 0);
  }
});

test('a fighter just back in cannot be hit until the safety runs out', () => {
  const { s, foe } = arena();
  foe.safe = 1;
  tap(s, 'ok');
  wait(s, 0.3);
  assert.equal(foe.dmg, 0);
  wait(s, 1);
  tap(s, 'ok');
  wait(s, 0.3);
  assert.ok(foe.dmg > 0);
});

test('a fighter with no lives is out, and the last one standing wins', () => {
  const won = arena();
  won.foe.lives = 1;
  lift(won.foe, BLAST.right + 5, 300);
  wait(won.s, 0.1);
  assert.equal(won.foe.out, true);
  assert.equal(won.foe.lives, 0);
  assert.equal(won.s.phase, 'end');
  assert.equal(won.s.over, null, 'a beat before the result');
  wait(won.s, 3, st => st.over);
  assert.deepEqual(won.s.over, { win: true, title: 'You win', sub: '3 lives left' });
  wait(won.s, 5);
  assert.equal(won.foe.out, true, 'out stays out');

  const lost = arena();
  lost.me.lives = 1;
  lift(lost.me, BLAST.left - 5, 300);
  wait(lost.s, 3, st => st.over);
  assert.equal(lost.s.over.win, false);
  assert.equal(lost.s.over.title, 'CPU wins');
  assert.equal(lost.s.over.sub, '');

  // Free for all: your match ends when you are out, with your place.
  const four = create({ seed: 8, mode: 1 });
  for (const f of four.fighters) f.cpu = false;
  wait(four, 5, st => st.phase === 'fight');
  four.fighters[3].lives = 1;
  lift(four.fighters[3], 960, BLAST.top - 5);
  wait(four, 0.1);
  assert.equal(four.phase, 'fight', 'one CPU out does not end it');
  four.fighters[0].lives = 1;
  lift(four.fighters[0], 960, BLAST.top - 5);
  wait(four, 3, st => st.over);
  assert.deepEqual(four.over, { win: false, title: 'Knocked out', sub: '3rd place' });
});

test('the double jump works, runs out, and comes back on landing', () => {
  const { s, me } = arena();
  me.x = 450;
  const first = tap(s, 'up');
  assert.ok(first.some(e => e.type === 'jump' && !e.air));
  assert.ok(me.ground < 0 && me.vy < 0);
  wait(s, 2, () => me.vy >= 0);
  const top = me.y;
  assert.ok(STAGE.y - top > 200, 'a jump clears a platform gap');
  const second = tap(s, 'up');
  assert.ok(second.some(e => e.type === 'jump' && e.air));
  assert.ok(me.vy < 0);
  wait(s, 2, () => me.vy >= 0);
  assert.ok(top - me.y > 150, 'the second jump goes higher still');
  // A third tap has nothing left.
  const third = [...tap(s, 'up'), ...wait(s, 0.3)];
  assert.equal(third.filter(e => e.type === 'jump').length, 0);
  assert.ok(me.vy > 0);
  wait(s, 3, () => me.ground >= 0);
  tap(s, 'up');
  wait(s, 0.3);
  assert.ok(tap(s, 'up').some(e => e.type === 'jump' && e.air), 'landing gave the air jump back');
});

test('a jump from the island reaches the platforms, and down drops through them', () => {
  const { s, me } = arena();
  me.x = 640;
  tap(s, 'up');
  wait(s, 2, () => me.ground >= 0);
  assert.equal(me.ground, 1);
  assert.equal(me.y, PLATS[1].y);
  wait(s, 1);
  assert.equal(me.ground, 1, 'it holds until asked');
  tap(s, 'down');
  wait(s, 2, () => me.ground >= 0);
  assert.equal(me.ground, 0);
  assert.equal(me.y, STAGE.y);
  // Down on the island itself does nothing: the rock is solid.
  tap(s, 'down');
  wait(s, 0.5);
  assert.equal(me.ground, 0);
});

test('a dash is one step of a known length, and it chains', () => {
  for (const [key, dir] of [['right', 1], ['left', -1]]) {
    const { s, me } = arena();
    me.x = 960;
    me.face = -dir;
    const seen = tap(s, key);
    assert.ok(seen.some(e => e.type === 'dash'));
    wait(s, 0.5);
    assert.ok(Math.abs((me.x - 960) * dir - DASH) < 3, `moved ${me.x - 960}`);
    assert.equal(me.vx, 0, 'it stops by itself');
    assert.equal(me.face, dir);
  }
  // Three taps at the pace a held arrow sends them.
  const { s, me } = arena();
  me.x = 600;
  for (let i = 0; i < 3; i++) { tap(s, 'right'); wait(s, 0.14 - DT); }
  wait(s, 0.5);
  assert.ok(me.x - 600 > DASH * 2.5 && me.x - 600 < DASH * 3, `moved ${me.x - 600}`);
  // In the air it is a drift: slower than a dash, and it fades.
  const air = arena();
  air.me.x = 960;
  tap(air.s, 'up');
  wait(air.s, 0.1);
  tap(air.s, 'right');
  const speed = air.me.vx;
  assert.ok(speed > 300 && speed < (2 * DASH) / 0.22 / 2, `drift speed ${speed}`);
  wait(air.s, 0.3);
  assert.ok(air.me.vx < speed);
});

test('a tap made just before landing still acts, and a stale one does not', () => {
  const fall = lead => {
    const { s, me } = arena();
    me.x = 450;
    tap(s, 'up');
    wait(s, 0.3);
    tap(s, 'up');
    // Falling, with no jump left, `lead` seconds above the grass.
    wait(s, 3, () => me.vy > 0 && (STAGE.y - me.y) / me.vy <= lead);
    assert.equal(me.jumps, 0);
    const early = tap(s, 'up');
    assert.equal(early.filter(e => e.type === 'jump').length, 0, 'nothing to jump with yet');
    assert.ok(me.ground < 0 && me.vy > 0);
    const seen = wait(s, lead + 0.12);
    return { me, landed: seen.some(e => e.type === 'land'), jumped: seen.some(e => e.type === 'jump' && !e.air) };
  };
  const kept = fall(BUFFER - 0.05);
  assert.ok(kept.landed && kept.jumped, 'the early tap jumped on landing');
  assert.ok(kept.me.ground < 0 && kept.me.vy < 0);
  const stale = fall(BUFFER + 0.2);
  assert.ok(stale.landed && !stale.jumped);
  assert.equal(stale.me.ground, 0);
  // A tap that lands while a hard hit holds the picture still is kept too.
  const { s, me } = arena();
  me.x = 600;
  s.freeze = 0.3;
  tap(s, 'right');
  wait(s, 0.2);
  assert.equal(me.x, 600, 'held still');
  wait(s, 0.5);
  assert.ok(me.x > 600 + DASH - 3);
});

test('up then OK is an uppercut that throws upward', () => {
  const { s, me, foe } = arena();
  foe.x = 850;
  const seen = [...tap(s, 'up'), ...wait(s, 0.08), ...tap(s, 'ok'), ...wait(s, 2, () => foe.stun > 0)];
  assert.deepEqual(seen.filter(e => e.type === 'swing').map(e => e.kind), ['upper']);
  assert.equal(foe.dmg, ATK.upper.dmg);
  assert.ok(foe.vy < 0 && Math.abs(foe.vy) > Math.abs(foe.vx) * 3, 'mostly up');
  assert.ok(me.vy < 0);
  // OK alone in the air is the spin.
  const spin = arena();
  tap(spin.s, 'up');
  wait(spin.s, 0.5);
  assert.deepEqual(tap(spin.s, 'ok').filter(e => e.type === 'swing').map(e => e.kind), ['spin']);
  // With no jump left, the uppercut still lifts once: the way home.
  const home = arena();
  lift(home.me, 200, 600);
  home.me.jumps = 0;
  wait(home.s, 0.4);
  const falling = home.me.vy;
  tap(home.s, 'up');
  tap(home.s, 'ok');
  assert.ok(falling > 0 && home.me.vy < -500, 'lifted');
  wait(home.s, 0.6);
  tap(home.s, 'up');
  tap(home.s, 'ok');
  assert.ok(home.me.vy > -500, 'only once');
});

test('down in the air is a dive, and it lands as a slam on anyone near', () => {
  const slam = strong => {
    const { s, me, foe } = arena();
    lift(me, 880, 430);
    const seen = tap(s, 'down');
    assert.ok(seen.some(e => e.type === 'dive'));
    assert.ok(me.fast && me.vy > 1500);
    if (strong) seen.push(...tap(s, 'ok'));
    seen.push(...wait(s, 2, () => me.ground >= 0));
    return { seen, me, foe };
  };
  const plain = slam(false), hard = slam(true);
  assert.ok(plain.seen.some(e => e.type === 'slam' && !e.strong));
  assert.equal(plain.foe.dmg, ATK.slam.dmg);
  assert.ok(plain.foe.ground < 0 && plain.foe.vy < 0, 'thrown up');
  assert.ok(plain.me.lag > 0, 'a moment to get up, so a miss can be punished');
  assert.ok(hard.seen.some(e => e.type === 'charge'));
  assert.ok(hard.seen.some(e => e.type === 'slam' && e.strong));
  assert.equal(hard.foe.dmg, ATK.slam2.dmg);
  assert.ok(Math.hypot(hard.foe.vx, hard.foe.vy) > Math.hypot(plain.foe.vx, plain.foe.vy));
  // Nobody near: only a landing.
  const far = arena();
  far.foe.x = 1400;
  lift(far.me, 600, 430);
  tap(far.s, 'down');
  wait(far.s, 2, () => far.me.ground >= 0);
  assert.equal(far.foe.dmg, 0);
});

test('an attack turns to face someone close behind', () => {
  const { s, me, foe } = arena();
  foe.x = 700;
  tap(s, 'ok');
  assert.equal(me.face, -1);
  wait(s, 0.3);
  assert.ok(foe.dmg > 0);
});

test('the lip of the island pulls a close fighter up, and the wall slows a fall', () => {
  const { s, me } = arena();
  lift(me, STAGE.x0 - 40, STAGE.y + 50);
  me.vx = 300;
  me.vy = 100;
  const seen = wait(s, 1, () => me.ground >= 0);
  assert.ok(seen.some(e => e.type === 'ledge'));
  assert.equal(me.ground, 0);
  assert.equal(me.y, STAGE.y);
  assert.ok(me.x > STAGE.x0);
  // Lower down there is only rock: a slow slide, and the air jump back once.
  const low = arena();
  lift(low.me, STAGE.x0 - 40, STAGE.y + 110);
  Object.assign(low.me, { vx: 300, vy: 600, jumps: 0 });
  wait(low.s, 0.12);
  assert.equal(low.me.ground, -1);
  assert.ok(low.me.vy <= 300, `sliding at ${low.me.vy}`);
  assert.equal(low.me.jumps, 1);
  tap(low.s, 'up');
  wait(low.s, 1, () => low.me.ground >= 0);
  assert.equal(low.me.ground, 0, 'and that jump reaches the lip');
  // A fighter thrown past the lip is not caught by it.
  const out = arena();
  lift(out.me, STAGE.x0 - 10, STAGE.y + 30);
  Object.assign(out.me, { vx: -900, vy: 0, stun: 0.5 });
  wait(out.s, 0.3);
  assert.equal(out.me.ground, -1);
  assert.ok(out.me.x < STAGE.x0 - 100);
});

test('a swing never carries its owner off the island', () => {
  const { s, me, foe } = arena();
  foe.x = 700;
  me.x = STAGE.x1 - 10;
  for (let i = 0; i < 12; i++) { tap(s, 'ok'); wait(s, 0.2); }
  assert.equal(me.ground, 0);
  assert.ok(me.x <= STAGE.x1);
});

test('a match nobody wins is called on time, and a tie is not a win', () => {
  const { s } = arena();
  const seen = wait(s, CAP + 10, st => st.over);
  assert.ok(seen.some(e => e.type === 'sudden'));
  assert.equal(s.sudden, true);
  assert.ok(Math.abs(s.clock - CAP) < 0.1);
  assert.deepEqual(s.over, { win: false, title: 'CPU wins', sub: 'Time' });
  // Ahead on lives when time runs out is a win.
  const ahead = arena();
  ahead.foe.lives = 2;
  wait(ahead.s, CAP + 10, st => st.over);
  assert.equal(ahead.s.over.win, true);
});

test('the practice player beats Easy more often than Hard', () => {
  const list = seeds(24);
  const easy = wins({ level: 0, mode: 0 }, brawl.bot, list), normal = wins({ level: 1, mode: 0 }, brawl.bot, list), hard = wins({ level: 2, mode: 0 }, brawl.bot, list);
  assert.ok(easy >= 20, `it beat Easy ${easy} of 24`);
  assert.ok(easy >= normal && normal >= hard, `Easy ${easy}, Normal ${normal}, Hard ${hard}`);
  assert.ok(easy - hard >= 8, `Easy ${easy}, Hard ${hard}`);
});

test('a sharp practice player beats a sloppy one\'s record', () => {
  const list = seeds(20);
  const sharp = wins({ level: 1, mode: 0 }, makeBot(0.95), list), sloppy = wins({ level: 1, mode: 0 }, makeBot(0.15), list);
  assert.ok(sharp >= sloppy + 8, `sharp ${sharp}, sloppy ${sloppy}`);
  // Hard can be beaten, and Easy can be lost to.
  assert.ok(wins({ level: 2, mode: 0 }, makeBot(1), list) >= 5);
  assert.ok(wins({ level: 0, mode: 0 }, () => [], list.slice(0, 5)) === 0);
});
