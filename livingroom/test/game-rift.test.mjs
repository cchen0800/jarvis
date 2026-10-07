// Rift: the rules of the game in public/games/rift.js, with no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import rift, { create, step, makeBot, peek, cast, hurt, gain, gate, towerAim, need, downFor, yieldOf, spot,
  HEROES, STANCES, TOP_LEVEL, T_RANGE, T_HERO, T_HP, CRYSTAL_HP, HOME_X, OUTER_X, WAVE_EVERY, FIRST_WAVE, BIG_EVERY, SUDDEN } from '../public/games/rift.js';
import { DT, KEYS, SOUND_NAMES, rnd } from '../public/games/kit.js';

const W = 1920, LEVELS = ['Easy', 'Normal', 'Hard'];
// The longest a match can last: sudden death, then every building crumbles.
const LONGEST = SUDDEN + 150;

// Every number in the state, however deep. One that is not a real number
// would spread through the rules and blank the picture.
function badNumber(value, path = 'state', seen = new Set()) {
  if (typeof value === 'number') return Number.isFinite(value) ? null : path;
  if (!value || typeof value !== 'object' || seen.has(value)) return null;
  seen.add(value);
  for (const [key, inner] of Array.isArray(value) ? value.entries() : Object.entries(value)) {
    const found = badNumber(inner, `${path}.${key}`, seen);
    if (found) return found;
  }
  return null;
}
// Plays one match to its end. `player(state)` gives the taps for each step.
function match(opts, player, most = LONGEST + 30) {
  const s = create(opts), sounds = new Set(), seen = {};
  let n = 0;
  for (; !s.over && n < most * 60; n++) {
    const input = {};
    for (const key of player(s, n) || []) input[key] = true;
    step(s, DT, input);
    for (const e of s.events) {
      seen[e.type] = (seen[e.type] || 0) + 1;
      if (e.sfx) sounds.add(e.sfx);
    }
    s.events.length = 0;
    if (n % 600 === 0) { const bad = badNumber(s); assert.equal(bad, null, `${bad} is not a number at ${(n / 60).toFixed(0)}s`); }
  }
  assert.equal(badNumber(s), null);
  return { s, sounds, seen, seconds: s.endT };
}
// A quiet board for one rule at a time: no waves, a CPU hero that only
// stands, and towers that do not shoot unless the check is about them.
function quiet(opts = {}, armed = false) {
  const s = create({ seed: 5, hero: 0, level: 1, ...opts });
  s.nextWave = Infinity;
  s.cpu.next = Infinity;
  if (!armed) for (const tower of s.towers) tower.wait = Infinity;
  return s;
}
// Puts one soldier on the lane at `x`. `type` is 0 sword, 1 sling, 2 brute.
function enlist(s, side, x, type = 0) {
  s.queue.unshift({ at: 0, side, type, strong: 1, row: 0 });
  step(s, DT, {});
  const m = s.soldiers.at(-1);
  m.x = x;
  return m;
}
function run(s, seconds, input = {}) {
  for (let i = 0; i < Math.round(seconds * 60); i++) step(s, DT, i === 0 ? input : {});
  return s;
}
const tap = (s, key) => step(s, DT, { [key]: true });

// ------------------------------------------------------------- whole matches
// One set of matches serves three checks: they end, the sounds exist, and
// the levels are in the right order.
const SEEDS = 30, table = {};
let total = 0, count = 0, longest = 0, shortest = Infinity;
const sounds = new Set(), kinds = {};
test('every match ends in time, for each hero and each level, with no bad number', () => {
  for (let hero = 0; hero < HEROES.length; hero++) for (let level = 0; level < 3; level++) {
    let wins = 0, time = 0;
    for (let i = 0; i < SEEDS; i++) {
      const got = match({ seed: 1000 + i * 7 + hero * 131 + level * 17, hero, level }, makeBot(0.7));
      assert.ok(got.s.over, `${HEROES[hero].name} on ${LEVELS[level]} did not end (seed ${1000 + i * 7 + hero * 131 + level * 17})`);
      assert.equal(typeof got.s.over.win, 'boolean');
      assert.match(got.s.over.title, /^(Victory|Defeat)$/);
      assert.ok(got.seconds > 60 && got.seconds <= LONGEST, `a match of ${got.seconds.toFixed(0)}s`);
      if (got.s.over.win) wins++;
      time += got.seconds;
      longest = Math.max(longest, got.seconds);
      shortest = Math.min(shortest, got.seconds);
      for (const name of got.sounds) sounds.add(name);
      for (const [type, n] of Object.entries(got.seen)) kinds[type] = (kinds[type] || 0) + n;
    }
    table[`${hero}.${level}`] = { wins: wins / SEEDS, minutes: time / SEEDS / 60 };
    total += time;
    count += SEEDS;
  }
  const average = total / count / 60;
  console.log(`rift: ${count} matches, average ${average.toFixed(1)} min, shortest ${(shortest / 60).toFixed(1)}, longest ${(longest / 60).toFixed(1)}`);
  for (let hero = 0; hero < HEROES.length; hero++)
    console.log(`rift: ${HEROES[hero].name.padEnd(6)} ` + LEVELS.map((name, level) => `${name} ${(table[`${hero}.${level}`].wins * 100).toFixed(0)}% in ${table[`${hero}.${level}`].minutes.toFixed(1)} min`).join(', '));
  assert.ok(average >= 4 && average <= 7, `the average match is ${average.toFixed(1)} minutes`);
});

test('the practice player wins more on Easy than on Hard, and no hero is hopeless or unbeatable', () => {
  for (let hero = 0; hero < HEROES.length; hero++) {
    const [easy, normal, hard] = [0, 1, 2].map(level => table[`${hero}.${level}`].wins), name = HEROES[hero].name;
    assert.ok(easy > hard + 0.2, `${name}: Easy ${easy} against Hard ${hard}`);
    assert.ok(easy >= normal, `${name}: Easy ${easy} against Normal ${normal}`);
    assert.ok(easy >= 0.8, `${name} should win on Easy, and won ${easy}`);
    assert.ok(normal >= 0.25 && normal <= 0.9, `${name} on Normal won ${normal}`);
    assert.ok(hard >= 0.08 && hard <= 0.7, `${name} on Hard won ${hard}`);
  }
});

test('every sound a match asks for is one the kit has', () => {
  assert.ok(sounds.size >= 8, 'a match is not silent');
  for (const name of sounds) assert.ok(SOUND_NAMES.includes(name), `no sound called ${name}`);
  // The moments the picture draws all happened somewhere in those matches.
  for (const type of ['cast', 'burst', 'fall', 'slain', 'tower', 'crystal', 'level', 'dmg', 'zap', 'back', 'big', 'end']) assert.ok(kinds[type] > 0, `no ${type} in ${count} matches`);
});

test('the same seed and the same taps give the same match', () => {
  const withBot = () => JSON.stringify(peek(match({ seed: 77, hero: 2, level: 2 }, makeBot(0.7)).s));
  assert.equal(withBot(), withBot());
  const wild = seed => {
    const dice = { seed: 99 };
    const { s } = match({ seed, hero: 1, level: 1 }, () => (rnd(dice) < 0.08 ? [KEYS[Math.floor(rnd(dice) * KEYS.length)]] : []));
    return JSON.stringify(peek(s));
  };
  assert.equal(wild(7), wild(7));
  assert.notEqual(wild(7), wild(8));
});

test('ten minutes of wild taps never break it, and a match with no taps still ends', () => {
  const dice = { seed: 2026 };
  let left = 600;
  for (let seed = 1; left > 0; seed++) {
    const { s, seconds } = match({ seed, hero: seed % 3, level: seed % 3 }, () => (rnd(dice) < 0.15 ? [KEYS[Math.floor(rnd(dice) * KEYS.length)], KEYS[Math.floor(rnd(dice) * KEYS.length)]] : []));
    assert.ok(s.over);
    left -= seconds;
  }
  for (let hero = 0; hero < 3; hero++) {
    const { s } = match({ seed: 40 + hero, hero, level: 0 }, () => []);
    assert.ok(s.over, 'an untouched match ends');
    assert.equal(s.over.win, false, 'a hero that never moves does not win');
  }
  // After the end the game still steps, and nothing more happens to it.
  const { s } = match({ seed: 3, hero: 0, level: 0 }, makeBot(0.7));
  const was = JSON.stringify(s.over);
  run(s, 5, { ok: true, right: true });
  assert.equal(JSON.stringify(s.over), was);
});

test('sudden death ends a match that nothing else has ended', () => {
  // Nobody fights at all: the buildings crumble, and the tie goes to you.
  const even = quiet();
  even.t = SUDDEN - 1;
  run(even, 3);
  assert.ok(even.sudden);
  assert.equal(even.call.text, 'Sudden death');
  assert.ok(even.towers[0].hp < T_HP && even.towers[2].hp < T_HP, 'both sides crumble');
  assert.equal(even.towers[0].hp, even.towers[2].hp);
  while (!even.over && even.t < LONGEST + 30) step(even, DT, {});
  assert.ok(even.over);
  assert.ok(even.endT > SUDDEN && even.endT <= LONGEST, `it ended at ${even.endT.toFixed(0)}s`);
  assert.equal(even.over.win, true);
  // The side that has lost more by then falls first.
  const behind = quiet();
  behind.towers[0].hp -= 300;
  behind.t = SUDDEN - 1;
  while (!behind.over && behind.t < LONGEST + 30) step(behind, DT, {});
  assert.equal(behind.over.win, false);
  assert.equal(behind.over.title, 'Defeat');
});

// ------------------------------------------------------------- the module
test('the module has what the runner needs', () => {
  assert.equal(rift.id, 'rift');
  assert.equal(rift.name, 'Rift');
  assert.deepEqual(rift.options.map(o => o.key), ['hero', 'level']);
  assert.deepEqual(rift.options[0].values, ['Mage', 'Knight', 'Archer']);
  assert.deepEqual(rift.options[1].values, LEVELS);
  const s = create({ seed: 9, hero: 1, level: 2 });
  assert.equal(s.t, 0);
  assert.deepEqual(s.events, []);
  assert.equal(s.over, null);
  assert.equal(s.heroes[0].type, 1);
  assert.notEqual(s.heroes[1].type, 1, 'the CPU takes another hero');
  const p = peek(s);
  assert.deepEqual(Object.keys(p), ['t', 'wave', 'heroes', 'towers', 'crystals', 'soldiers', 'kills', 'over']);
  assert.deepEqual(p.towers, [[T_HP, s.towers[1].max], [T_HP, s.towers[3].max]]);
  assert.deepEqual(p.crystals, [CRYSTAL_HP, CRYSTAL_HP]);
  assert.deepEqual(p.soldiers, [0, 0]);
  assert.equal(p.heroes[0].stance, 'Hold');
  assert.equal(p.heroes[0].alive, true);
  JSON.parse(JSON.stringify(p));
  // The CPU hero is weaker on Easy and stronger on Hard, with the same hero.
  const max = level => create({ seed: 9, hero: 0, foe: 1, level }).heroes[1].max;
  assert.ok(max(0) < max(1) && max(1) < max(2));
});

// ------------------------------------------------------------- the stance
test('left and right step Retreat, Hold, Advance, and stop at the ends', () => {
  const s = quiet(), me = s.heroes[0];
  assert.equal(STANCES[me.stance], 'Hold');
  tap(s, 'right');
  assert.equal(STANCES[me.stance], 'Advance');
  tap(s, 'right');
  assert.equal(STANCES[me.stance], 'Advance');
  tap(s, 'left');
  assert.equal(STANCES[me.stance], 'Hold');
  tap(s, 'left');
  assert.equal(STANCES[me.stance], 'Retreat');
  tap(s, 'left');
  assert.equal(STANCES[me.stance], 'Retreat');
  // A step that goes nowhere makes no sound.
  s.events.length = 0;
  tap(s, 'left');
  assert.equal(s.events.filter(e => e.type === 'stance').length, 0);
  tap(s, 'right');
  assert.equal(s.events.filter(e => e.type === 'stance').length, 1);
});

test('Hold stays, Advance walks until an enemy is in reach, Retreat walks home and heals there', () => {
  const s = quiet(), me = s.heroes[0], home = spot(0, HOME_X);
  run(s, 2);
  assert.equal(me.x, home, 'Hold does not move');
  const foe = enlist(s, 1, 900);
  foe.speed = 0;
  foe.dmg = 0;
  foe.hp = foe.max = 1e6;
  run(s, 12, { right: true });
  assert.ok(me.x > home + 300 && me.x < 900, `it walked to ${me.x}`);
  assert.ok(900 - me.x <= me.range && 900 - me.x > me.range * 0.8, 'it stopped at its own reach');
  const stood = me.x;
  run(s, 2);
  assert.equal(me.x, stood, 'and stays there');
  assert.ok(foe.hp < foe.max, 'and hits what it met, with no tap');
  me.hp = 100;
  run(s, 0.5, { left: true });
  assert.equal(me.x, stood, 'Hold again');
  const before = me.hp;
  run(s, 1, { left: true });
  assert.ok(me.x < stood, 'Retreat walks back');
  assert.ok(me.hp < before + me.max * 0.02, 'no fast healing on the road');
  run(s, 12);
  assert.equal(me.x, home);
  assert.equal(me.hp, me.max, 'home heals');
});

// ------------------------------------------------------------- towers and the crystal
test('a tower shoots soldiers first, and a hero only when it stands there alone', () => {
  const s = quiet({}, true), me = s.heroes[0], tower = s.towers[2];
  const mine = enlist(s, 0, tower.x - 240);
  me.x = tower.x - 100;
  mine.speed = 0;
  mine.hp = mine.max = 5000;
  assert.equal(towerAim(s, tower), mine, 'the soldier is farther away, and still comes first');
  run(s, 4);
  assert.ok(mine.hp < mine.max);
  assert.equal(me.hp, me.max, 'the hero is not touched while a soldier stands');
  // The soldier falls: now the hero is the target, and each shot is worse.
  mine.alive = false;
  s.reap = true;
  s.events.length = 0;
  run(s, 3.2);
  assert.equal(towerAim(s, tower), me);
  const hits = s.events.filter(e => e.type === 'dmg' && e.side === 0).map(e => e.n);
  assert.ok(hits.length >= 3, `${hits.length} shots in three seconds`);
  assert.equal(hits[0], T_HERO);
  assert.ok(hits[1] > hits[0] && hits[2] > hits[1], 'the shots grow: ' + hits.join(', '));
  // Out of reach it leaves the hero alone.
  me.x = tower.x - T_RANGE - 40;
  assert.equal(towerAim(s, tower), null);
});

test('a hero that advances alone into a tower is hurt, and one that holds outside is not', () => {
  const alone = quiet({}, true), safe = quiet({}, true);
  run(alone, 14, { right: true });
  assert.ok(alone.heroes[0].hp < alone.heroes[0].max * 0.5 || !alone.heroes[0].alive, 'the tower punished it');
  safe.heroes[0].x = safe.towers[2].x - T_RANGE - 30;
  run(safe, 14);
  assert.equal(safe.heroes[0].hp, safe.heroes[0].max);
});

test('the crystal cannot be hurt while its towers stand, nor the inner tower before the outer', () => {
  const s = quiet(), me = s.heroes[0], [outer, inner] = [s.towers[2], s.towers[3]], crystal = s.crystals[1];
  s.t = 200;
  assert.equal(gate(s, 1), outer);
  assert.equal(hurt(s, crystal, 50, me), 0);
  assert.equal(hurt(s, inner, 50, me), 0);
  assert.ok(hurt(s, outer, 50, me) > 0);
  outer.hp = 1;
  s.t += 2;
  hurt(s, outer, 50, me);
  assert.equal(outer.alive, false);
  assert.equal(s.call.text, 'Tower down');
  assert.equal(gate(s, 1), inner);
  assert.equal(hurt(s, crystal, 50, me), 0, 'one tower still stands');
  inner.hp = 1;
  s.t += 2;
  hurt(s, inner, 50, me);
  assert.equal(gate(s, 1), crystal);
  s.t += 2;
  assert.ok(hurt(s, crystal, 50, me) > 0);
  crystal.hp = 1;
  s.t += 2;
  hurt(s, crystal, 50, me);
  assert.equal(s.won, 0);
  assert.equal(s.over, null, 'the result waits for the crystal to finish breaking');
  run(s, 3);
  assert.equal(s.over.win, true);
  assert.equal(s.over.title, 'Victory');
});

test('a building loses only so much in one second, however hard it is hit', () => {
  const s = quiet(), me = s.heroes[0], outer = s.towers[2];
  s.t = 60;
  let took = 0;
  for (let i = 0; i < 20; i++) took += hurt(s, outer, 500, me);
  assert.equal(took, yieldOf(60));
  assert.ok(yieldOf(300) > yieldOf(60), 'the limit grows with time');
  s.t = 61.5;
  assert.ok(hurt(s, outer, 500, me) > 0, 'and a new second is a new limit');
});

// ------------------------------------------------------------- spells
test('a spell cannot be used while it is not ready', () => {
  for (let hero = 0; hero < HEROES.length; hero++) {
    const s = quiet({ hero }), me = s.heroes[0], kit = HEROES[hero].spells;
    assert.deepEqual(me.cd.map(c => c <= 0), [true, true, false], 'the big spell starts half charged');
    // The big spell is refused until its wait is over.
    assert.equal(cast(s, 0, 2), false);
    assert.equal(s.zones.length, 0);
    assert.equal(me.denySlot, 2);
    assert.equal(cast(s, 0, 0), true);
    assert.equal(me.cd[0], kit[0].cd);
    const shots = s.shots.length, dash = me.dash;
    assert.equal(cast(s, 0, 0), false, 'twice in a row is once');
    assert.equal(s.shots.length, shots);
    assert.equal(me.dash, dash);
    run(s, kit[0].cd - 0.5);
    assert.equal(cast(s, 0, 0), false);
    run(s, 0.6);
    assert.equal(cast(s, 0, 0), true);
    run(s, kit[2].cd / 2);
    assert.equal(cast(s, 0, 2), true, 'the big spell comes in time');
    assert.equal(s.zones.length, 1);
    assert.equal(cast(s, 0, 2), false);
    // A hero that is down casts nothing.
    me.cd = [0, 0, 0];
    me.alive = false;
    me.back = Infinity;
    for (const slot of [0, 1, 2]) assert.equal(cast(s, 0, slot), false);
  }
});

test('up, down and OK are spell 1, spell 2 and the big spell', () => {
  const s = quiet({ hero: 0 }), me = s.heroes[0];
  me.x = 800;
  me.cd = [0, 0, 0];
  tap(s, 'up');
  assert.equal(s.shots.length, 1);
  assert.equal(me.castSlot, 0);
  tap(s, 'down');
  assert.ok(me.dash, 'Blink is a dash');
  run(s, 0.5);
  assert.ok(me.x < 800 && me.x >= 800 - 250 - 1, `it went back to ${me.x}`);
  tap(s, 'ok');
  assert.equal(s.zones.length, 1);
  assert.equal(s.zones[0].name, 'Meteor');
});

test('each part of a spell does its work: shot, burst, dash, shield', () => {
  // A piercing shot hits every enemy in its path, and none behind the hero.
  let s = quiet({ hero: 0 }), me = s.heroes[0];
  me.x = 700;
  const [a, b, behind] = [enlist(s, 1, 900), enlist(s, 1, 1100), enlist(s, 1, 600)];
  for (const m of [a, b, behind]) m.speed = m.dmg = 0;
  cast(s, 0, 0);
  run(s, 1);
  assert.ok(a.hp < a.max && b.hp < b.max);
  assert.equal(behind.hp, behind.max);
  assert.equal(s.shots.length, 0, 'the shot is gone at the end of its range');

  // The archer's volley stops after three.
  s = quiet({ hero: 2 });
  s.heroes[0].x = 700;
  const row = [800, 850, 900, 950, 1000].map(x => enlist(s, 1, x));
  for (const m of row) m.speed = m.dmg = 0;
  cast(s, 0, 0);
  run(s, 1);
  assert.deepEqual(row.map(m => m.hp < m.max), [true, true, true, false, false]);

  // The knight's shield soaks a hit, and his charge stops in front of the first enemy.
  s = quiet({ hero: 1 });
  me = s.heroes[0];
  me.x = 700;
  cast(s, 0, 1);
  assert.ok(me.shield > 0);
  hurt(s, me, 100, s.heroes[1]);
  assert.equal(me.hp, me.max, 'the shield took it');
  const wall = enlist(s, 1, 900);
  wall.speed = wall.dmg = 0;
  cast(s, 0, 0);
  run(s, 0.5);
  assert.ok(me.x > 820 && me.x < 900, `the charge ended at ${me.x}`);
  assert.ok(wall.hp < wall.max, 'and it hit');

  // A burst lands after its wait, on everything in its circle.
  s = quiet({ hero: 1 });
  me = s.heroes[0];
  me.x = 700;
  me.cd[2] = 0;
  const [near, far] = [enlist(s, 1, 820), enlist(s, 1, 1100)];
  near.speed = near.dmg = far.speed = far.dmg = 0;
  cast(s, 0, 2);
  assert.equal(near.hp, near.max, 'not yet');
  run(s, 0.6);
  assert.ok(near.hp < near.max && near.stun > 0, 'the quake hurts and stuns');
  assert.equal(far.hp, far.max);

  // An escape never carries a hero past its own base.
  s = quiet({ hero: 0 });
  me = s.heroes[0];
  me.x = spot(0, HOME_X) + 60;
  cast(s, 0, 1);
  run(s, 0.5);
  assert.equal(me.x, spot(0, HOME_X));
});

// ------------------------------------------------------------- growth
test('experience raises the level, and the level raises the numbers', () => {
  const s = quiet({ hero: 0 }), me = s.heroes[0];
  const was = { max: me.max, dmg: me.dmg };
  gain(s, me, need(1) - 1, 0);
  assert.equal(me.level, 1);
  gain(s, me, 1, 0);
  assert.equal(me.level, 2);
  assert.ok(me.max > was.max && me.dmg > was.dmg);
  assert.ok(s.events.some(e => e.type === 'level' && e.level === 2 && e.sfx === 'cup'));
  // A spell from a higher level hits harder.
  const bolt = level => {
    const q = quiet({ hero: 0 }), h = q.heroes[0];
    while (h.level < level) gain(q, h, need(h.level), 0);
    h.x = 700;
    const m = enlist(q, 1, 900);
    m.speed = m.dmg = 0;
    m.hp = m.max = 9999;
    cast(q, 0, 0);
    run(q, 1);
    return m.max - m.hp;
  };
  assert.ok(bolt(5) > bolt(1) * 1.3);
  // The top level is the top.
  gain(s, me, 1e6, 0);
  assert.equal(me.level, TOP_LEVEL);
  gain(s, me, 1e6, 0);
  assert.equal(me.level, TOP_LEVEL);
  assert.ok(need(5) > need(1), 'each level costs more than the last');
});

test('a soldier that falls near your hero pays it, more for the last hit, and nothing from far away', () => {
  const s = quiet({ hero: 0 }), me = s.heroes[0];
  me.x = 700;
  const near = enlist(s, 1, 850);
  near.speed = near.dmg = 0;
  near.hp = 1;
  const gold = me.gold, xp = me.xp;
  run(s, 2);
  assert.equal(near.alive, false);
  assert.ok(me.xp > xp);
  assert.ok(me.gold - gold >= 20, 'the last hit pays in full');
  const far = enlist(s, 1, 1700), xp2 = me.xp;
  far.speed = far.dmg = 0;
  hurt(s, far, 1e6, null);
  assert.equal(me.xp, xp2, 'too far away to learn from');
});

test('a hero that falls waits, longer at a higher level, then stands up at home', () => {
  const s = quiet({ hero: 1 }), me = s.heroes[0], foe = s.heroes[1];
  assert.ok(downFor(8) > downFor(1) && downFor(1) >= 5);
  me.x = 900;
  tap(s, 'right');
  hurt(s, me, 1e6, foe);
  assert.equal(me.alive, false);
  assert.deepEqual(s.kills, [0, 1]);
  assert.equal(s.call.text, 'Slain');
  assert.ok(foe.xp > 0 || foe.level > 1, 'the kill pays the other hero');
  run(s, downFor(1) - 0.5);
  assert.equal(me.alive, false, 'not yet');
  run(s, 1);
  assert.equal(me.alive, true);
  assert.equal(me.x, spot(0, HOME_X));
  assert.equal(me.hp, me.max);
  assert.equal(STANCES[me.stance], 'Hold', 'it waits at home for a tap');
  // And theirs.
  hurt(s, foe, 1e6, me);
  assert.equal(foe.alive, false);
  assert.equal(s.call.text, 'Enemy slain');
  assert.deepEqual(s.kills, [1, 1]);
  run(s, downFor(foe.level) + 0.5);
  assert.equal(foe.alive, true);
  assert.equal(foe.x, spot(1, HOME_X));
});

// ------------------------------------------------------------- the waves
test('both bases send the same soldiers on the clock, and each side in turn sends a big wave', () => {
  const s = create({ seed: 4, hero: 0, level: 1 });
  s.cpu.next = Infinity;
  const sent = [];
  let was = 0, ids = new Set();
  while (s.wave < BIG_EVERY * 2 + 2) {
    step(s, DT, {});
    s.events.length = 0;
    for (const m of s.soldiers) if (!ids.has(m.id)) { ids.add(m.id); (sent[s.wave] ||= [[], []])[m.side].push(m.type); }
    if (s.wave !== was) { was = s.wave; assert.ok(Math.abs(s.t - (FIRST_WAVE + (s.wave - 1) * WAVE_EVERY)) < 0.05, `wave ${s.wave} left at ${s.t.toFixed(1)}s`); }
  }
  const brutes = list => list.filter(type => type === 2).length;
  assert.deepEqual(sent[1], [[0, 0, 0, 1], [0, 0, 0, 1]]);
  assert.deepEqual(sent[2], sent[1]);
  assert.deepEqual(sent[3].map(brutes), [2, 0], 'wave 3 is your big wave');
  assert.deepEqual(sent[5].map(brutes), [0, 2], 'wave 5 is theirs');
  assert.deepEqual(sent[7].map(brutes), [2, 0]);
  assert.ok(WAVE_EVERY >= 10 && WAVE_EVERY <= 15);
});

test('soldiers march, fight what they meet, and hit a tower when nothing else is there', () => {
  const s = quiet(), tower = s.towers[2];
  const a = enlist(s, 0, 700), b = enlist(s, 1, 1200);
  run(s, 2);
  assert.ok(a.x > 700 && b.x < 1200, 'both march');
  run(s, 8);
  assert.ok(a.hp < a.max && b.hp < b.max, 'they met and fought');
  assert.ok(Math.abs(a.x - b.x) <= 60);
  // One alone walks on to the tower and hits it, and the tower shoots back.
  const q = quiet({}, true), lone = enlist(q, 0, q.towers[2].x - 300);
  lone.hp = lone.max = 5000;
  q.t = 120;
  run(q, 8);
  assert.ok(q.towers[2].hp < T_HP);
  assert.ok(lone.hp < lone.max);
  assert.equal(q.crystals[1].hp, CRYSTAL_HP);
  assert.ok(tower.hp === T_HP);
});

// ------------------------------------------------------------- the two minds
test('the practice player uses only the five keys, a few at a time', () => {
  const s = create({ seed: 21, hero: 0, level: 1 }), bot = makeBot(0.7), used = new Set();
  let most = 0, taps = 0;
  for (let i = 0; i < 60 * 120 && !s.over; i++) {
    const keys = bot(s);
    most = Math.max(most, keys.length);
    taps += keys.length;
    const input = {};
    for (const key of keys) { assert.ok(KEYS.includes(key), key); used.add(key); input[key] = true; }
    step(s, DT, input);
    s.events.length = 0;
  }
  assert.ok(most <= 2);
  assert.ok(taps / 120 < 4, `${(taps / 120).toFixed(1)} taps a second is more than a thumb can do`);
  for (const key of ['left', 'right', 'up']) assert.ok(used.has(key), `it never pressed ${key}`);
});

test('a careful player backs off when hurt, and waits for its soldiers at a tower', () => {
  // Low on health with their hero close: it turns for home.
  const s = quiet({ hero: 0 }), bot = makeBot(1), me = s.heroes[0];
  me.x = 900;
  me.hp = me.max * 0.15;
  s.heroes[1].x = 1100;
  for (let i = 0; i < 120; i++) { const input = {}; for (const key of bot(s)) input[key] = true; step(s, DT, input); }
  assert.equal(STANCES[me.stance], 'Retreat');
  // Healthy, with no soldiers: it stops short of the tower's reach.
  const q = quiet({ hero: 1 }, true), careful = makeBot(1), hero = q.heroes[0];
  for (let i = 0; i < 60 * 15; i++) { const input = {}; for (const key of careful(q)) input[key] = true; step(q, DT, input); }
  assert.equal(hero.hp, hero.max, 'it did not walk into the tower');
  assert.ok(hero.x < q.towers[2].x - T_RANGE);
  assert.ok(hero.x >= spot(0, OUTER_X) - 1, `it came forward to ${hero.x}`);
});
