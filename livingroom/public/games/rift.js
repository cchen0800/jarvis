// Rift, a one-lane battle played with taps.
//
// Two bases face each other across a forest lane. Each base has a crystal
// and two towers that guard the way to it, and every few seconds each base
// sends small soldiers down the lane. Break their crystal to win.
// You play one hero, and the CPU plays one. The hero fights by itself: you
// choose where it stands and when it spends a spell. A tower shoots soldiers
// first, so a hero goes in behind its soldiers and never ahead of them.
//   left, right   your stance, one step along Retreat, Hold, Advance
//   up            spell 1, ready every few seconds
//   down          spell 2, an escape or a shield
//   OK            the big spell, slow to charge and worth saving
//
// The lane is a line. `x` is a place on it in board pixels, with your base
// on the left. `row` is only how near the camera a unit stands, so a crowd
// does not pile into one spot. The rules measure along x and nothing else.
import { W, TAU, clamp, lerp, ease, approach, rnd, emit, disc, poly, line, rr, label, big, bar, keycap } from './kit.js';
import { Builder, lathe, ground, makeMesh, blend, sub, mulS, cross, norm, len, mix3 } from './world.js';
import { three, human, pose, skin, Ragdoll, glide, spring } from './body.js';

// Places on the lane, measured from a side's own end of the board.
export const CRYSTAL_X = 112, INNER_X = 340, OUTER_X = 580, HOME_X = 212, SPAWN_X = 176, EDGE = 60;
// A tower: how far it shoots, how often, and how hard. Each shot in a row at
// a hero hurts more than the one before, so a hero cannot stand under it.
export const T_RANGE = 260, T_RATE = 0.95, T_DMG = 45, T_HERO = 80, T_HEAT = 0.35, T_HP = 1000, INNER_HP = 1100, CRYSTAL_HP = 1200;
// Soldiers leave each base in a group (a wave) this often, in seconds.
// Each side in turn gets a big wave with brutes in it: yours is wave 3,
// theirs is wave 5, and so on. Two even waves only cancel out in the middle,
// so the big wave is what reaches a tower, and the moment to push with it.
export const FIRST_WAVE = 1.5, WAVE_EVERY = 13, BIG_EVERY = 4;
// Sudden death starts after this many seconds: the soldiers get much stronger
// every wave, and the buildings begin to crumble, faster and faster. Two even
// armies can cancel out in the middle for a long time, so it is the crumbling
// that makes sure a match ends. The side that has lost more by then falls first.
export const SUDDEN = 420, CRUMBLE = 10, CRUMBLE_UP = 0.25;
export const TOP_LEVEL = 8, STANCES = ['Retreat', 'Hold', 'Advance'];
// A building can lose only so much health in one second, however big the
// crowd at its foot, so no base falls in a blink. The limit grows with the
// seconds played. Late on, each hit on stone also counts for more.
export const yieldOf = t => 55 + t / 2.5;
export const wearOf = t => Math.max(1, t / 110);
// A hero hits a building harder than it hits a soldier. BRUTE_EYE is how
// near a building must be for a brute to leave the fight and walk to it.
const SIEGE = 1.4, BRUTE_EYE = 170;
// Soldiers hit each other hard, so two waves settle it before the next two
// arrive. They hit a hero less hard than that.
const ON_HERO = 0.6;
// A spell is made to hurt a hero. It does less to a soldier, so no hero can
// wipe out a wave alone.
const SPELL_ON_SOLDIER = 0.55;
// XP_RANGE: how near a hero must be to learn from a soldier that falls.
// REGEN: the share of health a hero gets back each second anywhere, and HEAL
// the share it gets back each second at home. GOLD_RATE: gold for each second.
const XP_RANGE = 520, REGEN = 0.006, HEAL = 0.2, GOLD_RATE = 1.5;
// The experience that takes a hero from `level` to the next one.
export const need = level => 80 + 100 * level;
// The wait before a fallen hero stands up again at base, in seconds.
export const downFor = level => 6 + 1.5 * level;

// The three kinds of soldier: the sword in front, the sling behind, and the
// brute, slow and strong, that hits a building twice as hard.
export const SOLDIERS = [
  { name: 'sword', hp: 280, dmg: 19, rate: 1.0, range: 46, speed: 80, xp: 28, gold: 20 },
  { name: 'sling', hp: 170, dmg: 32, rate: 1.5, range: 185, speed: 80, xp: 28, gold: 20 },
  { name: 'brute', hp: 640, dmg: 40, rate: 1.6, range: 58, speed: 74, xp: 55, gold: 40, siege: 2 },
];
// Each soldier of a wave walks on its own row of the lane: four rows for
// swords, then one for the sling, then two for brutes.
const ROWS = [-0.9, -0.1, 0.72, -0.5, 0.3, 0.1, -0.7, 0.55, -0.3, 0.9];
// Buildings stand at the back edge of the path, behind everything that walks.
const BACK_ROW = -1.3;

// Every spell is one of four parts with its own numbers:
//   shot    flies along the lane and hits what it passes (`pierce` of them)
//   burst   hurts everything in a circle after a short wait, once or in ticks
//   dash    moves the hero, forward (and hits where it lands) or back
//   shield  soaks up damage for a few seconds
// `reach` is how far ahead a burst may land. With no reach it lands on the hero.
export const HEROES = [
  { name: 'Mage', hp: 480, hpUp: 53, dmg: 42, dmgUp: 4.3, range: 230, rate: 1.1, speed: 150, armor: 0, nerve: 2, spells: [
    { name: 'Bolt', part: 'shot', cd: 5.5, range: 540, dmg: 62, pierce: 99, speed: 1150 },
    { name: 'Blink', part: 'dash', cd: 9, by: -250, time: 0.12 },
    { name: 'Meteor', part: 'burst', cd: 42, reach: 520, r: 150, dmg: 220, wait: 0.9 },
  ] },
  { name: 'Knight', hp: 700, hpUp: 78, dmg: 52, dmgUp: 5.5, range: 78, rate: 0.9, speed: 160, armor: 0.15, nerve: 4, cleave: 60, spells: [
    { name: 'Charge', part: 'dash', cd: 8, by: 290, time: 0.2, hit: { r: 84, dmg: 60, stun: 0.5 } },
    { name: 'Shield', part: 'shield', cd: 13, hp: 180, time: 4 },
    { name: 'Quake', part: 'burst', cd: 38, reach: 0, r: 215, dmg: 200, stun: 1.3, wait: 0.35 },
  ] },
  { name: 'Archer', hp: 560, hpUp: 62, dmg: 44, dmgUp: 4.8, range: 240, rate: 0.8, speed: 156, armor: 0, nerve: 2, spells: [
    { name: 'Volley', part: 'shot', cd: 5, range: 560, dmg: 70, pierce: 3, speed: 1300 },
    { name: 'Roll', part: 'dash', cd: 7.5, by: -210, time: 0.24 },
    { name: 'Arrow rain', part: 'burst', cd: 42, reach: 520, r: 170, dmg: 43, ticks: 6, every: 0.45, slow: 1.2, wait: 0.5 },
  ] },
];
// think: seconds between the CPU's choices. low: the share of health at which
// it runs home. tower: how often it remembers not to stand under a tower
// alone. atHero, atSoldiers: how often it spends spell 1 on your hero, or on
// soldiers. save: it keeps the big spell until your health is under this
// share. sharp: how often it thinks of a spell at all. dive: it chases a
// weak hero, and steps under a tower to finish it. power: how strong its
// hero is beside yours.
const LEVELS = [
  { name: 'Easy', think: 0.8, low: 0.24, tower: 0.85, atHero: 0.25, atSoldiers: 0.15, save: 0.35, sharp: 0.7, dive: false, power: 0.95 },
  { name: 'Normal', think: 0.5, low: 0.3, tower: 0.92, atHero: 0.5, atSoldiers: 0.3, save: 0.5, sharp: 0.85, dive: true, power: 1.05 },
  { name: 'Hard', think: 0.28, low: 0.34, tower: 1, atHero: 0.8, atSoldiers: 0.5, save: 0.62, sharp: 1, dive: true, power: 1.08 },
];

const dirOf = side => (side === 0 ? 1 : -1);
// A place given from a side's own end, as a place on the board.
export const spot = (side, x) => (side === 0 ? x : W - x);
// How much a hero's spells grow with its level.
const might = h => (1 + 0.13 * (h.level - 1)) * h.power;
export const clock = t => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

function grow(h) {
  const k = HEROES[h.type], was = h.max;
  h.max = Math.round((k.hp + k.hpUp * (h.level - 1)) * h.power);
  h.dmg = (k.dmg + k.dmgUp * (h.level - 1)) * h.power;
  h.hp += h.max - was;
}
// A hero. `cd` is the seconds until each of its three spells is ready again,
// `wait` the seconds until its next swing, and `back` the time it stands up
// after a fall. The times that end in T (hitT, hurtT, castT, denyT) are when
// something last happened to it, kept for the picture.
function hero(s, side, type, power) {
  const k = HEROES[type];
  const h = { id: ++s.ids, kind: 'hero', side, type, power, x: spot(side, HOME_X), row: 0.4, size: 0, level: 1, xp: 0, gold: 0, stance: 1, alive: true, back: 0,
    hp: 0, max: 0, dmg: 0, range: k.range, rate: k.rate, speed: k.speed, wait: 0, cd: [0, 0, k.spells[2].cd / 2], shield: 0, shieldT: 0, stun: 0, slow: 0, dash: null,
    hitT: -9, aim: 0, aimRow: 0, aimKind: 'soldier', hurtT: -9, castT: -9, castSlot: 0, denyT: -9, denySlot: 0, moving: false };
  grow(h);
  return h;
}
function building(s, kind, side, x, hp, size) {
  return { id: ++s.ids, kind, side, x: spot(side, x), row: BACK_ROW, size, hp, max: hp, alive: true, wait: 0, heat: 0, soak: 0, soakT: -9, hitT: -9, aim: 0, aimRow: 0, aimKind: 'soldier', hurtT: -9 };
}

export function create(opts = {}) {
  const s = {
    seed: (opts.seed ?? 1) | 0, t: 0, events: [], demo: Boolean(opts.demo), level: clamp(opts.level ?? 1, 0, 2), over: null,
    ids: 0, wave: 0, surge: 0, sudden: false, nextWave: FIRST_WAVE, queue: [], soldiers: [], shots: [], zones: [], kills: [0, 0],
    won: -1, endAt: 0, endT: 0, reap: false, heroes: [], towers: [], crystals: [], cpu: { next: 0, flee: false }, call: null,
  };
  const mine = clamp(opts.hero ?? 0, 0, HEROES.length - 1);
  // The CPU takes one of the other two heroes, so the two never look alike.
  const pick = (mine + 1 + Math.floor(rnd(s) * (HEROES.length - 1))) % HEROES.length;
  const theirs = Number.isInteger(opts.foe) ? clamp(opts.foe, 0, HEROES.length - 1) : pick;
  s.heroes = [hero(s, 0, mine, 1), hero(s, 1, theirs, LEVELS[s.level].power)];
  // towers[side * 2] is that side's outer tower, the next one is the inner.
  for (const side of [0, 1]) s.towers.push(building(s, 'tower', side, OUTER_X, T_HP, 36), building(s, 'tower', side, INNER_X, INNER_HP, 36));
  for (const side of [0, 1]) s.crystals.push(building(s, 'crystal', side, CRYSTAL_X, CRYSTAL_HP, 50));
  return s;
}

// ------------------------------------------------------------- who hits whom
// The one building of a side that can be hurt now: the outer tower, then the
// inner tower, and the crystal only when both towers are down.
export function gate(s, side) {
  const a = s.towers[side * 2], b = s.towers[side * 2 + 1], c = s.crystals[side];
  return a.alive ? a : b.alive ? b : c.alive ? c : null;
}
const gap = (u, b) => Math.max(0, Math.abs(b.x - u.x) - b.size);
// The nearest enemy that `u` may hit within `reach`. `shy` makes a hero count
// as farther away, so soldiers fight soldiers first.
function nearest(s, u, reach, shy = 0) {
  const side = 1 - u.side;
  let best = null, score = Infinity;
  for (const m of s.soldiers) {
    if (m.side !== side || !m.alive) continue;
    const d = Math.abs(m.x - u.x);
    if (d <= reach && d < score) { score = d; best = m; }
  }
  const h = s.heroes[side], b = gate(s, side);
  if (h.alive) { const d = Math.abs(h.x - u.x); if (d <= reach && d + shy < score) { score = d + shy; best = h; } }
  if (b) { const d = gap(u, b); if (d <= reach && d < score) best = b; }
  return best;
}
function say(s, text, tone = 'plain') {
  s.call = { text, at: s.t, tone };
}
// Experience and gold for a hero. Enough experience is a new level, and a
// level is more health, harder hits and stronger spells.
export function gain(s, h, xp, gold) {
  h.gold += gold;
  if (h.level >= TOP_LEVEL) return;
  // The hero that is behind learns faster, so one bad minute is not the match.
  h.xp += xp * (1 + 0.25 * Math.max(0, s.heroes[1 - h.side].level - h.level));
  while (h.level < TOP_LEVEL && h.xp >= need(h.level)) {
    h.xp -= need(h.level);
    h.level++;
    grow(h);
    h.hp = Math.min(h.max, h.hp + h.max * 0.15);
    emit(s, 'level', { side: h.side, level: h.level, x: h.x, sfx: h.side === 0 ? 'cup' : null });
  }
  if (h.level >= TOP_LEVEL) h.xp = 0;
}
// Takes `n` health from `u`. `by` is the unit that did it. Returns what got through.
export function hurt(s, u, n, by) {
  if (!u.alive || n <= 0 || s.won >= 0) return 0;
  if (u.kind !== 'hero' && u.kind !== 'soldier') {
    if (gate(s, u.side) !== u) return 0;
    if (by) {
      if (s.t - u.soakT >= 1) { u.soakT = s.t; u.soak = 0; }
      n = Math.min(n * wearOf(s.t), yieldOf(s.t) - u.soak);
      if (n <= 0) return 0;
      u.soak += n;
    }
  }
  if (u.kind === 'hero') {
    n *= 1 - HEROES[u.type].armor;
    if (u.shield > 0) {
      const soaked = Math.min(u.shield, n);
      u.shield -= soaked;
      n -= soaked;
      if (u.shield <= 0) u.shieldT = 0;
    }
    if (n >= 20) emit(s, 'dmg', { side: u.side, x: u.x, n: Math.round(n) });
  }
  u.hp -= n;
  u.hurtT = s.t;
  if (u.hp <= 0) fall(s, u, by);
  return n;
}
function fall(s, u, by) {
  u.alive = false;
  u.hp = 0;
  const foe = s.heroes[1 - u.side], byHero = by && by.kind === 'hero';
  if (u.kind === 'soldier') {
    s.reap = true;
    const k = SOLDIERS[u.type], near = foe.alive && Math.abs(foe.x - u.x) <= XP_RANGE;
    // The hero that lands the last hit takes the full purse.
    if (near) gain(s, foe, k.xp, byHero ? k.gold : k.gold * 0.4);
    emit(s, 'fall', { side: u.side, x: u.x, row: u.row, unit: u.type, sfx: byHero && by.side === 0 ? 'coin' : null });
  } else if (u.kind === 'hero') {
    u.back = s.t + downFor(u.level);
    u.shield = u.shieldT = u.stun = u.slow = 0;
    u.dash = null;
    s.kills[1 - u.side]++;
    gain(s, foe, 100 + 20 * u.level, 150);
    // A kill gives the winner its breath back, so it can press on.
    if (foe.alive) foe.hp = Math.min(foe.max, foe.hp + foe.max * 0.3);
    say(s, u.side === 0 ? 'Slain' : 'Enemy slain', u.side === 0 ? 'bad' : 'good');
    emit(s, 'slain', { side: u.side, x: u.x, sfx: u.side === 0 ? 'lost' : 'point' });
  } else if (u.kind === 'tower') {
    gain(s, foe, 90, 200);
    say(s, u.side === 0 ? 'Tower lost' : 'Tower down', u.side === 0 ? 'bad' : 'good');
    emit(s, 'tower', { side: u.side, x: u.x, sfx: 'boom' });
  } else {
    s.won = 1 - u.side;
    s.endT = s.t;
    s.endAt = s.t + 2.8;
    s.shots = [];
    s.zones = [];
    emit(s, 'crystal', { side: u.side, x: u.x, sfx: 'boom' });
  }
}
function strike(s, u, t, n) {
  u.wait = u.rate;
  u.hitT = s.t;
  u.aim = t.x;
  u.aimRow = t.row;
  u.aimKind = t.kind;
  hurt(s, t, n, u);
}

// ------------------------------------------------------------- soldiers
function soldier(s, q) {
  const k = SOLDIERS[q.type];
  s.soldiers.push({ id: ++s.ids, kind: 'soldier', side: q.side, type: q.type, x: spot(q.side, SPAWN_X), row: q.row, size: 0,
    hp: k.hp * q.strong, max: k.hp * q.strong, dmg: k.dmg * q.strong, siege: k.siege || 1, range: k.range + (rnd(s) - 0.5) * 20, rate: k.rate, speed: k.speed,
    wait: rnd(s) * 0.5, stun: 0, slow: 0, hitT: -9, aim: 0, aimRow: 0, aimKind: 'soldier', hurtT: -9, alive: true, moving: false });
}
function waves(s) {
  if (s.t >= s.nextWave) {
    s.wave++;
    s.nextWave += WAVE_EVERY;
    if (s.t >= SUDDEN) s.surge++;
    // Each wave is a little stronger than the last, and far stronger late on.
    const strong = (1 + 0.06 * (s.wave - 1)) * 1.25 ** s.surge;
    for (const side of [0, 1]) {
      // A tower you break sends more of your soldiers down the lane: one more
      // sword for their outer tower, and a brute with every wave for the inner.
      const outer = !s.towers[(1 - side) * 2].alive, inner = !s.towers[(1 - side) * 2 + 1].alive;
      const bigOne = s.wave % BIG_EVERY === (side === 0 ? 3 : 1) && s.wave > 1;
      const kinds = [0, 0, 0, ...(outer ? [0] : []), 1, ...Array(bigOne ? 2 + Math.floor(s.wave / 10) : inner ? 1 : 0).fill(2)];
      if (bigOne) { say(s, 'Big wave', side === 0 ? 'good' : 'bad'); emit(s, 'big', { side, sfx: 'horn' }); }
      let swords = 0, brutes = 0;
      kinds.forEach((type, i) => {
        const row = ROWS[type === 0 ? swords++ : type === 1 ? 4 : Math.min(9, 5 + brutes++)];
        s.queue.push({ at: s.t + i * 0.45, side, type, strong, row: row + (rnd(s) - 0.5) * 0.16 });
      });
    }
    s.queue.sort((a, b) => a.at - b.at || a.side - b.side);
    emit(s, 'wave', { n: s.wave });
  }
  while (s.queue.length && s.queue[0].at <= s.t) soldier(s, s.queue.shift());
}
function soldierStep(s, m, dt) {
  if (!m.alive) return;
  m.wait = Math.max(0, m.wait - dt);
  m.slow = Math.max(0, m.slow - dt);
  m.moving = false;
  if (m.stun > 0) { m.stun -= dt; return; }
  // A brute near a building goes for the building, whoever is in the way.
  const wall = m.siege > 1 ? gate(s, 1 - m.side) : null, near = wall && gap(m, wall) <= BRUTE_EYE;
  const t = near ? (gap(m, wall) <= m.range ? wall : null) : nearest(s, m, m.range, 50);
  if (t) {
    if (m.wait <= 0) strike(s, m, t, m.dmg * (t.kind === 'hero' ? ON_HERO : t.kind === 'soldier' ? 1 : m.siege));
    return;
  }
  m.x = clamp(m.x + dirOf(m.side) * m.speed * (m.slow > 0 ? 0.5 : 1) * dt, EDGE, W - EDGE);
  m.moving = true;
}

// ------------------------------------------------------------- towers
// A tower shoots the nearest enemy soldier in range. Only when no soldier
// is there does it turn on a hero.
export function towerAim(s, tw) {
  const side = 1 - tw.side;
  let best = null, near = T_RANGE;
  for (const m of s.soldiers) {
    if (m.side !== side || !m.alive) continue;
    const d = Math.abs(m.x - tw.x);
    if (d <= near) { near = d; best = m; }
  }
  const h = s.heroes[side];
  return best || (h.alive && Math.abs(h.x - tw.x) <= T_RANGE ? h : null);
}
function towerStep(s, tw, dt) {
  if (!tw.alive) return;
  tw.wait = Math.max(0, tw.wait - dt);
  const t = towerAim(s, tw);
  if (!t || t.kind !== 'hero') tw.heat = 0;
  if (!t || tw.wait > 0) return;
  const onHero = t.kind === 'hero';
  strike(s, tw, t, onHero ? T_HERO * (1 + T_HEAT * tw.heat++) : T_DMG);
  tw.wait = T_RATE;
  if (onHero) emit(s, 'zap', { side: t.side, x: t.x, sfx: t.side === 0 ? 'zap' : null });
}

// ------------------------------------------------------------- heroes
function setStance(s, h, to) {
  if (to < 0 || to > 2 || to === h.stance) return;
  h.stance = to;
  if (h.side === 0) emit(s, 'stance', { to, sfx: 'move' });
}
function revive(s, h) {
  h.alive = true;
  h.hp = h.max;
  h.x = spot(h.side, HOME_X);
  h.wait = 0;
  // Your hero waits at base for your word. It does not walk back into the fight.
  if (h.side === 0) h.stance = 1;
  emit(s, 'back', { side: h.side, x: h.x, sfx: h.side === 0 ? 'jump' : null });
}
// What a hero swings at: a building if one is in reach, or a soldier that
// one hit will finish, or else the nearest enemy.
function prey(s, h) {
  const wall = gate(s, 1 - h.side);
  if (wall && gap(h, wall) <= h.range) return wall;
  let best = null, low = Infinity;
  for (const m of s.soldiers) {
    if (m.side === h.side || !m.alive || Math.abs(m.x - h.x) > h.range) continue;
    if (m.hp <= h.dmg && m.hp < low) { low = m.hp; best = m; }
  }
  return best || nearest(s, h, h.range);
}
// Everything of the other side that stands inside a circle on the lane.
function inside(s, side, x, r) {
  const out = s.soldiers.filter(m => m.side !== side && m.alive && Math.abs(m.x - x) <= r);
  const h = s.heroes[1 - side];
  if (h.alive && Math.abs(h.x - x) <= r) out.push(h);
  return out;
}
function blast(s, side, x, o) {
  const by = s.heroes[side];
  for (const u of inside(s, side, x, o.r)) {
    if (o.stun) u.stun = Math.max(u.stun, o.stun);
    if (o.slow) u.slow = Math.max(u.slow, o.slow);
    hurt(s, u, o.dmg * (u.kind === 'soldier' ? SPELL_ON_SOLDIER : 1), by);
  }
}
// Where a burst with reach lands: on their hero if it is near enough, or on
// the nearest enemy, or a short way ahead.
function landing(s, h, sp) {
  const d = dirOf(h.side), foe = s.heroes[1 - h.side];
  if (!sp.reach) return h.x;
  if (foe.alive && Math.abs(foe.x - h.x) <= sp.reach) return foe.x;
  const t = nearest(s, h, sp.reach);
  return clamp(t && t.kind === 'soldier' ? t.x : h.x + d * sp.reach * 0.6, EDGE, W - EDGE);
}
// Spends a spell. It does nothing while the spell is not ready, or while the
// hero is down, stunned or in the middle of a dash.
export function cast(s, side, slot) {
  const h = s.heroes[side], sp = HEROES[h.type].spells[slot], d = dirOf(side), k = might(h);
  if (!h.alive || h.cd[slot] > 0 || h.stun > 0 || h.dash) {
    h.denyT = s.t;
    h.denySlot = slot;
    return false;
  }
  h.cd[slot] = sp.cd;
  h.castT = s.t;
  h.castSlot = slot;
  const e = { side, slot, part: sp.part, hero: h.type, x: h.x, to: h.x };
  if (sp.part === 'shot') {
    s.shots.push({ side, hero: h.type, x: h.x, from: h.x, end: h.x + d * sp.range, v: sp.speed, dmg: sp.dmg * k, left: sp.pierce, seen: [] });
    e.sfx = 'zap';
  } else if (sp.part === 'shield') {
    h.shield = sp.hp * k;
    h.shieldT = sp.time;
    e.sfx = 'cast';
  } else if (sp.part === 'dash') {
    let to = h.x + d * sp.by;
    if (sp.by > 0) {
      // A charge stops in front of the first enemy in the way.
      const t = nearest(s, h, sp.by + 40);
      if (t && (t.x - h.x) * d > 0) to = h.x + d * clamp(gap(h, t) - 40, 0, sp.by);
    } else {
      // An escape never carries a hero past its own base.
      const home = spot(side, HOME_X);
      to = d > 0 ? Math.max(Math.min(h.x, home), to) : Math.min(Math.max(h.x, home), to);
    }
    to = clamp(to, EDGE, W - EDGE);
    h.dash = { from: h.x, to, t: 0, time: sp.time, hit: sp.hit ? { r: sp.hit.r, dmg: sp.hit.dmg * k, stun: sp.hit.stun } : null, name: sp.name };
    e.to = to;
    e.sfx = 'whoosh';
  } else {
    const x = landing(s, h, sp);
    s.zones.push({ side, hero: h.type, name: sp.name, x, r: sp.r, dmg: sp.dmg * k, stun: sp.stun || 0, slow: sp.slow || 0, born: s.t, at: s.t + sp.wait, ticks: sp.ticks || 1, every: sp.every || 0, first: true });
    e.to = x;
    e.sfx = 'cast';
  }
  emit(s, 'cast', e);
  return true;
}
function heroStep(s, h, dt) {
  const d = dirOf(h.side), home = spot(h.side, HOME_X);
  // Spells come back even while the hero is down.
  for (let i = 0; i < 3; i++) h.cd[i] = Math.max(0, h.cd[i] - dt);
  if (!h.alive) {
    if (s.t >= h.back) revive(s, h);
    return;
  }
  h.wait = Math.max(0, h.wait - dt);
  h.slow = Math.max(0, h.slow - dt);
  if (h.shieldT > 0 && (h.shieldT -= dt) <= 0) h.shield = h.shieldT = 0;
  h.hp = Math.min(h.max, h.hp + h.max * REGEN * dt);
  h.gold += GOLD_RATE * dt;
  h.moving = false;
  if (h.stun > 0) { h.stun -= dt; return; }
  if (h.dash) {
    const q = h.dash;
    q.t += dt;
    const k = Math.min(1, q.t / q.time);
    h.x = lerp(q.from, q.to, ease.out(k));
    h.moving = true;
    if (k >= 1) {
      h.dash = null;
      if (q.hit) {
        blast(s, h.side, h.x, q.hit);
        emit(s, 'burst', { side: h.side, x: h.x, r: q.hit.r, name: q.name, first: true, sfx: 'smash' });
      }
    }
    return;
  }
  const pace = h.speed * (h.slow > 0 ? 0.55 : 1) * dt;
  if (h.stance === 0) {
    if (Math.abs(h.x - home) > 2) { h.x = approach(h.x, home, pace); h.moving = true; }
    // Home heals, but not in the middle of a fight.
    else if (s.t - h.hurtT > 1.5) h.hp = Math.min(h.max, h.hp + h.max * HEAL * dt);
  } else if (h.stance === 2 && !nearest(s, h, h.range * 0.92)) {
    h.x = clamp(h.x + d * pace, EDGE, W - EDGE);
    h.moving = true;
  }
  // A hero swings only while it stands still.
  if (h.moving || h.wait > 0) return;
  const t = prey(s, h);
  if (t) {
    // A wide swing also clips the soldiers that stand beside the one it hits.
    const wide = HEROES[h.type].cleave;
    if (wide) for (const m of s.soldiers) if (m !== t && m.side !== h.side && m.alive && Math.abs(m.x - t.x) <= wide) hurt(s, m, h.dmg * 0.25, h);
    strike(s, h, t, h.dmg * (t.kind === 'tower' || t.kind === 'crystal' ? SIEGE : 1));
    if (h.side === 0) emit(s, 'swing', { sfx: 'tick' });
  }
}
function taps(s, input) {
  const h = s.heroes[0];
  if (input.right) setStance(s, h, h.stance + 1);
  if (input.left) setStance(s, h, h.stance - 1);
  if (input.up) cast(s, 0, 0);
  if (input.down) cast(s, 0, 1);
  if (input.ok) cast(s, 0, 2);
}

// ------------------------------------------------------------- spells in the air
function shotsStep(s, dt) {
  if (!s.shots.length) return;
  for (const q of s.shots) {
    const d = dirOf(q.side), was = q.x, by = s.heroes[q.side];
    q.x += d * q.v * dt;
    const lo = Math.min(was, q.x), hi = Math.max(was, q.x);
    for (const u of [...s.soldiers, s.heroes[1 - q.side]]) {
      if (q.left <= 0) break;
      if (u.side === q.side || !u.alive || u.x < lo || u.x > hi || q.seen.includes(u.id)) continue;
      q.seen.push(u.id);
      q.left--;
      hurt(s, u, q.dmg * (u.kind === 'soldier' ? SPELL_ON_SOLDIER : 1), by);
      emit(s, 'spark', { side: q.side, x: u.x, row: u.row });
    }
    if ((q.end - q.x) * d <= 0) q.left = 0;
  }
  s.shots = s.shots.filter(q => q.left > 0);
}
function zonesStep(s) {
  if (!s.zones.length) return;
  for (const z of s.zones) {
    while (z.ticks > 0 && s.t >= z.at) {
      blast(s, z.side, z.x, z);
      emit(s, 'burst', { side: z.side, x: z.x, r: z.r, name: z.name, first: z.first, sfx: z.first ? (z.every ? 'splash' : 'boom') : null });
      z.first = false;
      z.ticks--;
      z.at += z.every || 1;
    }
  }
  s.zones = s.zones.filter(z => z.ticks > 0);
}

// ------------------------------------------------------------- the two minds
// What a careful player would do now, for either side: a stance, and maybe a
// spell. The CPU does it at once. The practice player turns it into taps.
// `wit` is how sharp the player is (see LEVELS), `mind` is what it remembers,
// and `dice` is its own source of chance.
function advise(s, side, wit, mind, dice) {
  const me = s.heroes[side], foe = s.heroes[1 - side], d = dirOf(side), kit = HEROES[me.type], sp = kit.spells;
  const plan = { stance: me.stance, cast: -1 };
  if (!me.alive) { mind.flee = false; return plan; }
  const share = me.hp / me.max, foeShare = foe.alive ? foe.hp / foe.max : 1;
  const far = foe.alive ? Math.abs(foe.x - me.x) : Infinity, foeAhead = foe.alive ? (foe.x - me.x) * d : -1;
  const post = gate(s, 1 - side), guarded = Boolean(post && post.kind === 'tower'), own = gate(s, side);
  const zone = guarded ? Math.abs(post.x - me.x) : Infinity;
  // friends: my soldiers close by. biters: enemy soldiers that can reach me.
  // cover: my soldiers the tower will shoot before it shoots me.
  let friends = 0, biters = 0, cover = 0, inShot = 0, nearby = 0;
  const shotRange = sp[0].part === 'shot' ? sp[0].range : sp[0].by + 40;
  for (const m of s.soldiers) {
    if (!m.alive) continue;
    const ahead = (m.x - me.x) * d;
    if (m.side === side) {
      if (ahead > -140 && ahead < 280) friends++;
      if (guarded && Math.abs(m.x - post.x) <= T_RANGE - 10) cover++;
    } else {
      if (Math.abs(ahead) <= m.range + 30) biters++;
      if (ahead > 0 && ahead <= shotRange) inShot++;
      if (Math.abs(ahead) <= 200) nearby++;
    }
  }
  const stung = s.t - me.hurtT < 1.2, inZone = zone <= T_RANGE + 6, brink = zone <= T_RANGE + 46;
  // With their hero down there is less to run from.
  if (share < (foe.alive ? wit.low : 0.12)) mind.flee = true;
  else if (share > 0.82 || (!foe.alive && share > 0.2 && !stung)) mind.flee = false;
  // A weak hero close by is worth a risk.
  const dive = wit.dive && foe.alive && foeShare < 0.3 && share > 0.5 && far < 400;
  // A tower with a few hits left in it is worth a few shots from it.
  const finish = wit.dive && guarded && post.hp <= me.dmg * SIEGE * 3 && share > 0.55;

  let want = 2;
  if (mind.flee) want = 0;
  else if (dive || finish) want = 2;
  else if (inZone && cover === 0) want = dice() < wit.tower ? 0 : 2;
  else if (brink && cover === 0) want = dice() < wit.tower ? 1 : 2;
  else if (biters >= kit.nerve && friends === 0) want = 0;
  else if (far < 300 && share < foeShare - 0.35) want = 0;
  // With no soldiers near, wait for them by the foremost building of its own.
  else if (friends === 0 && own && (me.x - own.x) * d > 40) want = 1;
  plan.stance = want;
  if (dice() > wit.sharp) return plan;

  // The escape or the shield comes first, then the big spell, then spell 1.
  if (me.cd[1] <= 0 && stung) {
    if (sp[1].part === 'shield' ? share < 0.7 : mind.flee || (inZone && cover === 0 && !dive)) plan.cast = 1;
  }
  if (plan.cast < 0 && me.cd[2] <= 0) {
    const z = sp[2], total = z.dmg * (z.ticks || 1) * might(me);
    const heroIn = foe.alive && (z.reach ? far <= z.reach : far <= z.r - 30);
    const crowd = z.reach ? inShot : nearby;
    if ((heroIn && (foeShare < wit.save || share < 0.4 || foe.hp <= total)) || (crowd >= 5 && dice() < wit.atSoldiers)) plan.cast = 2;
  }
  if (plan.cast < 0 && me.cd[0] <= 0) {
    const a = sp[0];
    if (a.part === 'shot') {
      if ((foeAhead > 0 && foeAhead <= a.range - 20 && dice() < wit.atHero) || (inShot >= 2 && dice() < wit.atSoldiers)) plan.cast = 0;
    } else if (want === 2) {
      // A charge: only when it does not end alone under a tower.
      const t = nearest(s, me, a.by + 40);
      if (t && t.kind !== 'tower' && t.kind !== 'crystal' && (t.x - me.x) * d > 60) {
        const land = t.x - d * 40, alone = guarded && Math.abs(post.x - land) <= T_RANGE && cover === 0;
        if ((!alone || dive) && dice() < (t.kind === 'hero' ? wit.atHero : wit.atSoldiers)) plan.cast = 0;
      }
    }
  }
  return plan;
}
function cpu(s) {
  if (s.t < s.cpu.next) return;
  const lv = LEVELS[s.level], h = s.heroes[1];
  s.cpu.next = s.t + lv.think * (0.7 + rnd(s) * 0.6);
  const plan = advise(s, 1, lv, s.cpu, () => rnd(s));
  h.stance = plan.stance;
  if (plan.cast >= 0) cast(s, 1, plan.cast);
}
// A practice player for your hero, for the title screen and for the checks.
// It plays with the same taps a person has. `skill` runs from 0 (slow and
// careless) to 1 (quick and careful).
export function makeBot(skill = 0.7) {
  const wit = { think: lerp(0.7, 0.3, skill), low: lerp(0.2, 0.32, skill), tower: lerp(0.5, 1, skill), atHero: lerp(0.25, 0.8, skill), atSoldiers: lerp(0.15, 0.5, skill),
    save: lerp(0.35, 0.6, skill), sharp: lerp(0.55, 1, skill), dive: skill >= 0.5 };
  return s => {
    if (s.over || s.won >= 0) return [];
    s.bot ??= { seed: s.seed ^ 0x51ed, next: 0, tapAt: 0, flee: false, want: 1 };
    const b = s.bot, me = s.heroes[0], out = [];
    if (s.t >= b.next) {
      b.next = s.t + wit.think * (0.7 + rnd(b) * 0.6);
      const plan = advise(s, 0, wit, b, () => rnd(b));
      b.want = plan.stance;
      if (plan.cast >= 0) out.push(['up', 'down', 'ok'][plan.cast]);
    }
    // One step of stance for each tap, with the gap a thumb needs between taps.
    if (me.stance !== b.want && s.t >= b.tapAt) {
      b.tapAt = s.t + 0.16;
      out.push(me.stance < b.want ? 'right' : 'left');
    }
    return out;
  };
}

// ------------------------------------------------------------- one step
function finish(s, won) {
  const me = s.heroes[0], win = won === 0, n = s.kills[0];
  s.over = { win, title: win ? 'Victory' : 'Defeat', sub: `Level ${me.level}   ${n} ${n === 1 ? 'kill' : 'kills'}   ${clock(s.endT)}` };
  emit(s, 'end', { win, sfx: win ? 'win' : 'lose' });
}
export function step(s, dt, input) {
  s.t += dt;
  if (s.over) return;
  if (s.won >= 0) {
    if (s.t >= s.endAt) finish(s, s.won);
    return;
  }
  taps(s, input);
  cpu(s);
  waves(s);
  for (const h of s.heroes) heroStep(s, h, dt);
  for (const m of s.soldiers) soldierStep(s, m, dt);
  for (const tw of s.towers) towerStep(s, tw, dt);
  shotsStep(s, dt);
  zonesStep(s);
  if (s.t >= SUDDEN) {
    if (!s.sudden) {
      s.sudden = true;
      say(s, 'Sudden death');
      emit(s, 'sudden', { sfx: 'horn' });
    }
    // If both sides are level to the last point, the tie goes to you.
    const rate = (CRUMBLE + CRUMBLE_UP * (s.t - SUDDEN)) * dt;
    for (const side of [1, 0]) { const b = gate(s, side); if (b) hurt(s, b, rate, null); }
  }
  if (s.reap) {
    s.soldiers = s.soldiers.filter(m => m.alive);
    s.reap = false;
  }
}

// ------------------------------------------------------------- the picture
// The lane is a real place now (world.js): a stone road through a forest at
// dusk, with a river under a bridge in the middle. The rules above still
// count along one line in board pixels. M turns those into metres, and a
// unit's row becomes how far across the road it walks, so a fight is a crowd.
const M = 0.025, ROW_Z = 2.3, LANE_HALF = 3.1, TOWER_Z = -4.3;
const wx = x => (x - W / 2) * M;
const rowZ = row => row * ROW_Z;
// Teal is yours, crimson is theirs. Nothing else on the board uses these two.
const TEAM = [
  { main: '#22dcc0', lite: '#b4fff2', dark: '#0e8f86', deep: '#0a4f55', glow: '#3dffe0' },
  { main: '#ff4b6c', lite: '#ffc4cf', dark: '#b01f48', deep: '#5c1030', glow: '#ff5a7a' },
];
const SKIN = '#f3d3b4', STEEL = '#d5dcee', GOLD = '#ffd166', BONE = '#f4f0e6', WOOD = '#b98b5a';
const STONE = ['#5b6193', '#3c4070', '#8a90c0', '#474c80'];
const SOFT = { gloss: 0.12 }, SHINY = { gloss: 0.75 };
// How far above the ground a shot lands on each kind of target, in metres.
const TALL = { soldier: 0.65, hero: 1.2, tower: 2.6, crystal: 2.0 };
// How big each soldier and each hero is beside a person of 1.8 metres.
const SOLDIER_SIZE = [0.62, 0.56, 0.95], HERO_SIZE = [0.98, 1.06, 1.02];
const TOWER_XS = [OUTER_X, INNER_X].flatMap(x => [wx(x), -wx(x)]);
const DUSK = {
  sky: ['#120f40', '#c05a7e', '#1a1436'], stars: 0.8, clouds: 0.3, sunDisc: 0, sun: [-0.5, 0.62, 0.55], sunColor: '#ffc7a0', sunPower: 1.9,
  skyLight: '#3d3c96', groundLight: '#2a1f52', ambient: 1.1, fog: 0.0085, fogColor: '#5d4486', bloom: 1.0, exposure: 1.05, vignette: 0.85,
};
const mem = new WeakMap();
// Where a unit stands in the world: [x, z]. A soldier stands a little off
// its true place along the road, so a crowd is a crowd and not a pile.
function placeOf(u) {
  if (u.kind === 'tower') return [wx(u.x), TOWER_Z];
  if (u.kind === 'crystal') return [wx(u.x), 0];
  if (u.kind === 'hero') return [wx(u.x), rowZ(u.row)];
  return [wx(u.x) + (((u.id * 37) % 7) - 3) * 0.08, rowZ(u.row)];
}
// The point a unit's last hit was aimed at.
const aimAt = u => [wx(u.aim), TALL[u.aimKind], u.aimKind === 'tower' ? TOWER_Z : u.aimKind === 'crystal' ? 0 : rowZ(u.aimRow)];
const via = (a, dir, n) => [a[0] + dir[0] * n, a[1] + dir[1] * n, a[2] + dir[2] * n];
const rod = (sc, a, b, r, color, mat) => sc.rod(a[0], a[1], a[2], b[0], b[1], b[2], r, color, mat);
// The road is flat. Off the bridge, a body falls to the river.
const floorAt = (x, z) => (Math.abs(x) < 2.5 && Math.abs(z) > LANE_HALF + 0.5 ? -0.85 : 0);

// ---- the land, built once
const hash2 = (x, z) => { const v = Math.sin(x * 127.1 + z * 311.7) * 43758.5453; return v - Math.floor(v); };
function noise2(x, z) {
  const xi = Math.floor(x), zi = Math.floor(z), fx = x - xi, fz = z - zi, u = fx * fx * (3 - 2 * fx), v = fz * fz * (3 - 2 * fz);
  return lerp(lerp(hash2(xi, zi), hash2(xi + 1, zi), u), lerp(hash2(xi, zi + 1), hash2(xi + 1, zi + 1), u), v);
}
// The river crosses the road at its middle and winds away on both sides.
const bend = z => Math.sin(z * 0.11) * 2.2 * clamp((Math.abs(z) - 4) / 8, 0, 1);
// How high the ground is at a place, and its colour: flat by the road,
// rolling grass beside it, purple hills far behind, and the river's bed.
function terrain(x, z) {
  const away = clamp((Math.abs(z) - 4.2) / 7, 0, 1), n = noise2(x * 0.13 + 9, z * 0.13 + 4);
  let y = (n - 0.45) * 1.5 * away, c = blend('#2a5a56', '#4c7a50', n * 0.6 + noise2(x * 0.45, z * 0.45) * 0.4);
  if (z < -14) {
    const k = (-14 - z) / 46;
    y += k ** 1.5 * 15 * (0.5 + noise2(x * 0.045 + 2, 1.5) * 0.9);
    c = blend(c, '#4a3a86', clamp(k * 1.7, 0, 1));
  }
  if (z > 6) y -= (z - 6) * 0.1;
  const cut = clamp(1 - Math.abs(x - bend(z)) / 3.2, 0, 1), dip = cut * cut * (3 - 2 * cut);
  if (dip > 0.3) c = blend(c, '#20264e', (dip - 0.3) / 0.7);
  return [lerp(y, -1.5, dip), c];
}
// A shape turned on a wheel with flat faces: a cut stone.
function facet(profile, seg = 6) {
  const P = [], N = [], I = [];
  for (let j = 0; j < profile.length - 1; j++) for (let i = 0; i < seg; i++) {
    const [r0, y0] = profile[j], [r1, y1] = profile[j + 1], a0 = (i / seg) * TAU, a1 = ((i + 1) / seg) * TAU, am = (a0 + a1) / 2;
    const n = norm([Math.cos(am) * (y1 - y0), r0 - r1, Math.sin(am) * (y1 - y0)]), b = P.length / 3;
    P.push(Math.cos(a0) * r0, y0, Math.sin(a0) * r0, Math.cos(a1) * r0, y0, Math.sin(a1) * r0, Math.cos(a1) * r1, y1, Math.sin(a1) * r1, Math.cos(a0) * r1, y1, Math.sin(a0) * r1);
    for (let k = 0; k < 4; k++) N.push(n[0], n[1], n[2]);
    I.push(b, b + 1, b + 2, b, b + 2, b + 3);
  }
  return makeMesh(P, N, I);
}
function pine(b, x, y, z, tall, color) {
  b.rod(x, y, z, x, y + tall * 0.3, z, tall * 0.03, '#2a2040');
  for (let i = 0; i < 3; i++) b.cone(x, y + tall * (0.18 + i * 0.22), z, x, y + tall * (0.6 + i * 0.2), z, tall * 0.24 * (1 - i * 0.24), color);
}
let land = null, props = null, towerMesh = null, rubbleMesh = null, gemMesh = null, crystalMesh = null, robeMesh = null;
// Every lamp along the road: [x, y, z, colour]. Each gets a soft light drawn round it.
const LAMPS = [];
const wallR = y => lerp(1.0, 0.82, clamp((y - 0.45) / 2.65, 0, 1));

// Everything that never moves, melted into two shapes: the ground with the
// road on it (drawn with grain), and what stands on the ground.
function buildWorld() {
  const dice = { seed: 4242 }, r = () => rnd(dice), b = new Builder(), q = new Builder();
  b.mesh(ground(-74, -62, 74, 15, 118, 77, terrain));
  // The road: a dark bed, flat stones of many sizes on it, a kerb each side.
  b.box(0, -0.08, 0, 46, 0.12, LANE_HALF * 2 + 0.5, '#40386a');
  for (let x = -22.8; x < 22.8;) {
    const w = 1.1 + r() * 0.9;
    for (let z = -LANE_HALF; z < LANE_HALF - 0.01;) {
      const deep = Math.min(1.1 + r() * 0.9, LANE_HALF - z);
      b.box(x + w / 2, -0.01, z + deep / 2, w - 0.07, 0.07, deep - 0.07, blend('#665a92', '#8a7fb6', r()));
      z += deep;
    }
    x += w;
  }
  for (const side of [-1, 1]) for (let x = -22.6; x < 22.6; x += 0.9 + r() * 0.5) {
    if (Math.abs(x) < 4.6) continue;
    b.push().move(x, 0.05, side * (LANE_HALF + 0.2)).turnY((r() - 0.5) * 0.3).box(0, 0, 0, 0.8, 0.2 + r() * 0.14, 0.42, blend('#4a4476', '#6a6298', r())).pop();
  }
  // The bridge over the river: a thick deck, one pier, a low wall each side.
  b.box(0, -0.47, 0, 8.6, 0.7, LANE_HALF * 2 + 0.9, '#4a4278');
  b.box(0, -1.2, 0, 1.2, 1.4, LANE_HALF * 2 + 0.5, '#3a3466');
  for (const side of [-1, 1]) {
    b.box(0, 0.24, side * (LANE_HALF + 0.3), 8.6, 0.46, 0.3, '#5a5288');
    for (const x of [-4.3, 4.3]) b.box(x, 0.4, side * (LANE_HALF + 0.3), 0.5, 0.8, 0.5, '#6a6298');
  }
  const lamp = (x, z, tall, color) => {
    q.rod(x, 0, z, x, tall, z, 0.07, '#2a2548');
    q.ball(x, tall + 0.14, z, 0.17, color, 5);
    LAMPS.push([x, tall + 0.14, z, color]);
  };
  for (const side of [0, 1]) {
    const team = TEAM[side], sx = side === 0 ? -1 : 1, cx = wx(spot(side, CRYSTAL_X)), hx = wx(spot(side, HOME_X));
    // A round stone floor under the crystal, with a line of the side's light in it.
    b.rod(cx, 0, 0, cx, 0.16, 0, 2.7, '#3a3f72');
    b.rod(cx, 0.16, 0, cx, 0.3, 0, 1.7, '#4a5088');
    b.disc(cx, 0.175, 0, 2.5, team.main, 0.8, 0.93);
    // The mark on the road where a hero rests and stands up again.
    b.disc(hx, 0.045, rowZ(0.4), 1.2, team.main, 0.7, 0.875);
    b.disc(hx, 0.045, rowZ(0.4), 0.7, team.dark, 0.3, 0.8);
    // The wall behind the base, from the back round to the end of the road.
    for (let a = -84; a <= 8; a += 13) {
      const rad = (a * Math.PI) / 180, px = cx + sx * Math.cos(rad) * 5.6, pz = Math.sin(rad) * 5.6, tall = 2.6 + (a % 2 ? 0.5 : 0);
      q.push().move(px, 0, pz).turnY(Math.atan2(px - cx, pz));
      q.box(0, tall / 2 - 0.3, 0, 1.45, tall + 0.6, 0.8, blend('#34386a', '#474c84', r()));
      for (const k of [-0.45, 0.45]) q.box(k, tall + 0.2, 0, 0.42, 0.4, 0.8, '#50568e');
      if (a === -58 || a === -19) q.box(0, 1.9, -0.43, 0.8, 1.5, 0.05, team.main, 0.3).box(0, 2.2, -0.47, 0.3, 0.3, 0.03, team.lite, 0.8);
      q.pop();
    }
    for (const x of TOWER_XS) if (x * sx > 0) b.rod(x, -0.02, TOWER_Z, x, 0.07, TOWER_Z, 1.9, '#3c4070');
    lamp(cx + sx * 0.4, -3.9, 2.2, team.glow);
    lamp(hx, LANE_HALF + 0.5, 0.9, team.glow);
    lamp(sx * 12.5, -LANE_HALF - 0.5, 2, team.glow);
    lamp(sx * 12.5, LANE_HALF + 0.5, 0.9, team.glow);
    lamp(sx * 6.4, -LANE_HALF - 0.5, 2, '#ffb060');
    lamp(sx * 4.3, -LANE_HALF - 0.3, 1.4, '#ffb060');
    lamp(sx * 4.3, LANE_HALF + 0.3, 1.0, '#ffb060');
  }
  const clear = (x, z, gap) => Math.abs(x - bend(z)) > gap && !(z > -8.5 && z < 0 && TOWER_XS.some(tx => Math.abs(x - tx) < 2.6)) && !(Math.abs(x) > 14.5 && Math.abs(x) < 29 && z > -8.5 && z < 0);
  // Pines behind the road, thicker and taller toward the hills.
  for (let i = 0; i < 190; i++) {
    const x = (r() - 0.5) * 140, z = -7.4 - r() ** 1.3 * 44, tall = 3.2 + r() * 3 - z * 0.1, tone = blend('#1d5560', '#2c3a86', r());
    if (clear(x, z, 4.2)) pine(q, x, terrain(x, z)[0] - 0.2, z, tall, tone);
  }
  // Rocks and bushes on both sides. Nothing tall stands between the road and the camera.
  for (let i = 0; i < 54; i++) {
    const near = i % 3 === 0, x = (r() - 0.5) * 64, z = near ? 4.4 + r() * 5 : -4.8 - r() * 9, w = 0.4 + r() * (near ? 0.5 : 1.1), tone = blend('#3d3b6e', '#5a5890', r()), spin = r() * 6, tip = (r() - 0.5) * 0.6;
    if (clear(x, z, 3.6)) q.push().move(x, terrain(x, z)[0] + w * 0.2, z).turnY(spin).turnX(tip).box(0, 0, 0, w * 1.3, w * 0.8, w, tone).pop();
  }
  for (let i = 0; i < 40; i++) {
    const near = i % 3 === 0, x = (r() - 0.5) * 64, z = near ? 4.2 + r() * 5 : -4.6 - r() * 8, w = 0.35 + r() * 0.4, tone = blend('#2a6a58', '#2f5a7a', r());
    if (clear(x, z, 3.6)) q.ball(x, terrain(x, z)[0] + w * 0.4, z, w, tone, 0, w * 0.7, w * 0.9);
  }
  for (let i = 0; i < 170; i++) {
    const x = (r() - 0.5) * 52, z = (i % 2 ? 1 : -1) * (LANE_HALF + 0.7 + r() * 2.6), tall = 0.25 + r() * 0.3, lean = (r() - 0.5) * 0.2;
    if (clear(x, z, 3.4)) q.cone(x, terrain(x, z)[0], z, x + lean, terrain(x, z)[0] + tall, z, 0.09, i % 3 ? '#3f8060' : '#356a70');
  }
  land = b.done();
  props = q.done();

  // A tower: a round stone body, a ring of teeth on top, a lit window.
  const tw = new Builder();
  tw.mesh(lathe([[1.3, 0], [1.3, 0.3], [1.0, 0.45], [0.82, 3.1], [0.8, 3.2], [1.08, 3.5], [1.08, 3.62], [0, 3.62]], 14), STONE[0]);
  for (let i = 0; i < 8; i++) tw.push().turnY((i / 8) * TAU).box(0, 3.82, 0.94, 0.4, 0.42, 0.28, '#6f76aa').pop();
  for (const y of [1.2, 2.1, 2.9]) tw.rod(0, y, 0, 0, y + 0.07, 0, wallR(y) + 0.03, STONE[3]);
  tw.box(0, 2.62, wallR(2.62) - 0.02, 0.24, 0.5, 0.1, '#ffd9a0', 2.5);
  towerMesh = tw.done();
  // What is left of one: a broken ring of wall and loose stones.
  const rb = new Builder(), rr2 = { seed: 99 };
  rb.mesh(lathe([[1.3, 0], [1.3, 0.3], [1.0, 0.45], [0.96, 0.8], [0.7, 0.95], [0, 0.6]], 9), STONE[1]);
  for (let i = 0; i < 16; i++) {
    const a = rnd(rr2) * TAU, far = 0.6 + rnd(rr2) * 1.6, w = 0.25 + rnd(rr2) * 0.45;
    rb.push().move(Math.cos(a) * far, w * 0.3 + (far < 1 ? 0.7 : 0), Math.sin(a) * far).turnY(rnd(rr2) * 6).turnX(rnd(rr2) * 2).box(0, 0, 0, w * 1.3, w * 0.8, w, STONE[i % 4]).pop();
  }
  rubbleMesh = rb.done();
  gemMesh = facet([[0, -0.5], [0.32, 0], [0, 0.5]], 4);
  crystalMesh = facet([[0, 0], [0.62, 0.85], [0.62, 1.9], [0, 2.9]], 6);
  robeMesh = lathe([[0.34, 0], [0.33, 0.06], [0.21, 0.6], [0.16, 0.95]], 10);
}

// ---- bodies
// Feet that walk: one forward and down while the other is back and up.
function stride(p, f, far, lift, hipY = 0.9) {
  const a = Math.sin(f), b = Math.cos(f);
  p.footL = [0.11, 0.07 + Math.max(0, b) * lift, a * far];
  p.footR = [-0.11, 0.07 + Math.max(0, -b) * lift, -a * far];
  p.hip = [0, hipY + Math.abs(a) * 0.03, 0];
}
// A soldier's body from where its joints are, in a dozen shapes: a crowd
// of them costs what one hero does. The same drawing serves one that
// stands and one that has been knocked off its feet.
function trooper(sc, j, body, team, type) {
  const k = j.k, up = norm(sub(j.neck, j.hip)), side = norm(sub(j.shL, j.shR)), fwd = norm(cross(side, up)), tall = len(sub(j.neck, j.hip));
  for (const n of ['L', 'R']) {
    rod(sc, j['hp' + n], j['kn' + n], 0.085 * k, team.dark, SOFT);
    rod(sc, j['kn' + n], j['ft' + n], 0.07 * k, team.deep, SOFT);
    rod(sc, j['sh' + n], j['ha' + n], 0.06 * k, body, SOFT);
  }
  sc.push().frame(j.hip, cross(up, fwd), up, fwd).ball(0, tall * 0.52, 0, 0.23 * k, body, SOFT, tall * 0.72, 0.18 * k).pop();
  const h = via(j.head, up, 0.05 * k);
  sc.ball(h[0], h[1], h[2], 0.17 * k, SKIN, SOFT);
  if (type === 0) {
    // The sword: a bright cap.
    sc.push().frame(via(h, up, 0.05 * k), cross(up, fwd), up, fwd).ball(0, 0, 0, 0.18 * k, team.lite, SHINY, 0.13 * k, 0.18 * k).pop();
  } else if (type === 1) {
    // The sling: a pointed hat.
    const a = via(h, up, 0.07 * k), b = via(via(h, up, 0.6 * k), fwd, -0.12 * k);
    sc.cone(a[0], a[1], a[2], b[0], b[1], b[2], 0.21 * k, team.deep, SOFT);
  } else {
    // The brute: two horns.
    for (const s of [-1, 1]) {
      const a = via(via(h, side, s * 0.13 * k), up, 0.08 * k), b = via(via(h, side, s * 0.3 * k), up, 0.4 * k);
      sc.cone(a[0], a[1], a[2], b[0], b[1], b[2], 0.06 * k, BONE, SOFT);
    }
  }
}
// One soldier: where it stands, how it walks, swings and reels, and what it
// carries. Gives back its joints, kept for the moment it is knocked down.
function drawSoldier(sc, u, s, t) {
  const team = TEAM[u.side], d = dirOf(u.side), k = SOLDIER_SIZE[u.type], [px, pz] = placeOf(u);
  const since = s.t - u.hitT, lunge = since < 0.2 ? Math.sin((since / 0.2) * Math.PI) : 0, hit = s.t - u.hurtT;
  // A hit rocks it back on its heels, and it rights itself.
  const reel = hit < 0.6 ? Math.exp(-hit * 7) * Math.cos(hit * 15) : 0;
  const p = { lean: 0.1 + lunge * 0.3 - reel * 0.5 };
  if (u.moving) stride(p, t * 9 + u.id * 1.7, 0.24, 0.14);
  if (u.stun > 0) p.head = [0.4, Math.sin(t * 5 + u.id) * 0.4];
  let swing = 0;
  if (u.type === 0) {
    p.handR = mix3([-0.3, 1.2, 0.05], [-0.12, 0.95, 0.55], lunge);
    p.handL = [0.28, 1.1, 0.32];
    swing = lerp(-0.5, 1.6, lunge);
  } else if (u.type === 1) {
    p.handR = mix3([-0.3, 1.25, 0.1], [-0.2, 1.7, 0.45], lunge);
  } else {
    p.handR = mix3([-0.24, 1.7, -0.1], [-0.1, 0.9, 0.55], lunge);
    p.handL = mix3([0.2, 1.55, 0], [0.1, 0.85, 0.5], lunge);
    swing = lerp(-0.7, 1.7, lunge);
  }
  sc.push().home().move(px - d * reel * 0.16, 0, pz).turnY(d * (Math.PI / 2 - 0.25));
  const j = pose(sc, p, k), o = sc.at(0, 0, 0), X = sub(sc.at(1, 0, 0), o), Y = [0, 1, 0], Z = sub(sc.at(0, 0, 1), o);
  sc.pop();
  trooper(sc, j, hit < 0.07 ? '#ffffff' : u.stun > 0 ? team.lite : team.main, team, u.type);
  const dir = [Z[0] * Math.sin(swing), Math.cos(swing), Z[2] * Math.sin(swing)];
  if (u.type === 0) {
    rod(sc, j.haR, via(j.haR, dir, 0.8 * k), 0.035 * k, '#f1f5ff', SHINY);
    sc.push().frame(via(j.haL, Z, 0.06 * k), X, Y, Z).box(0, 0, 0, 0.36 * k, 0.46 * k, 0.07 * k, team.dark, SOFT).pop();
  } else if (u.type === 1) {
    // The stone glows in its hand until it is thrown.
    if (since >= 0.2) sc.ball(j.haR[0], j.haR[1] + 0.09 * k, j.haR[2], 0.1 * k, team.lite, 1.8);
  } else {
    const end = via(j.haR, dir, 1.0 * k);
    rod(sc, j.haR, end, 0.05 * k, '#c79a62', SOFT);
    sc.ball(end[0], end[1], end[2], 0.17 * k, '#c79a62', SOFT);
  }
  if (u.stun > 0) sc.ball(px + Math.cos(t * 7 + u.id) * 0.2, 2.1 * k, pz + Math.sin(t * 7 + u.id) * 0.2, 0.05, GOLD, 2);
  return j;
}

// The three heroes. The big shapes wear the side's colour, so the side
// reads before the hero does: the mage's robe and hat, the knight's
// tabard, plume and shield, the archer's hood and cloak.
const LOOKS = TEAM.map(team => [
  { skin: SKIN, shirt: team.main, pants: team.dark, shoes: team.deep, hair: team.deep, size: HERO_SIZE[0] },
  { skin: '#aab4d2', shirt: '#b4bedc', pants: '#272b49', legs: '#8e98bc', shoes: '#3a3f66', hair: '#e4e9f6', size: HERO_SIZE[1] },
  { skin: SKIN, shirt: '#4b4468', sleeve: team.main, pants: '#272b49', shoes: '#3a2c2a', hair: team.main, size: HERO_SIZE[2] },
]);
const HURT = LOOKS.map(list => list.map(look => ({ ...look, shirt: '#ffffff', sleeve: '#ffffff' })));
// The mage: a robe that hangs from the hips, a tall hat, and a staff with a
// stone that burns at its tip. `tip` is how far the staff leans forward.
function mageGear(sc, j, f, team, tip, lit, w) {
  const k = j.k, hy = norm(sub(j.head, j.neck)), low = [j.hip[0], j.hip[1] - 0.93 * k, j.hip[2]];
  sc.push().frame(low, mulS(f.X, k), [0, k, 0], mulS(f.Z, k)).mesh(robeMesh, team.main, SOFT).pop();
  sc.rod(low[0], low[1], low[2], low[0], low[1] + 0.06 * k, low[2], 0.35 * k, team.lite, SOFT);
  rod(sc, via(j.hip, hy, 0.02 * k), via(j.hip, hy, 0.09 * k), 0.2 * k, GOLD, SHINY);
  const brim = via(j.head, hy, 0.11 * k), top = via(via(j.head, hy, 0.78 * k), f.Z, -0.14 * k);
  rod(sc, brim, via(brim, hy, 0.03 * k), 0.31 * k, team.deep, SOFT);
  rod(sc, via(brim, hy, 0.03 * k), via(brim, hy, 0.1 * k), 0.2 * k, team.lite, SOFT);
  sc.cone(brim[0], brim[1], brim[2], top[0], top[1], top[2], 0.19 * k, team.deep, SOFT);
  const dir = norm([f.Z[0] * Math.sin(tip), Math.cos(tip), f.Z[2] * Math.sin(tip)]), orb = via(j.haR, dir, 1.05 * k);
  rod(sc, via(j.haR, dir, -0.7 * k), via(j.haR, dir, 0.95 * k), 0.028 * k, WOOD, SOFT);
  sc.ball(orb[0], orb[1], orb[2], 0.12 * k, team.lite, 2 + lit * 2.5);
  sc.glow(orb[0], orb[1], orb[2], 0.7 + lit * 0.9, team.glow, 0.7);
  w.tip = orb;
}
// The knight: a helmet with a plume, a tabard, a long sword and a shield.
// `swing` is the blade's angle, from back over the shoulder to down in front.
function knightGear(sc, j, f, team, swing, w) {
  const k = j.k, hy = norm(sub(j.head, j.neck)), hz = j.face, hx = norm(cross(hy, hz)), up = norm(sub(j.neck, j.hip)), tall = len(sub(j.neck, j.hip));
  sc.push().frame(j.head, hx, hy, cross(hx, hy));
  sc.ball(0, 0.04 * k, 0, 0.15 * k, '#e4e9f6', SHINY).box(0, 0.035 * k, 0.125 * k, 0.2 * k, 0.045 * k, 0.07 * k, '#1a1630');
  sc.cone(0, 0.16 * k, 0, 0, 0.4 * k, -0.24 * k, 0.075 * k, team.main, SOFT);
  sc.pop();
  const side = norm(sub(j.shL, j.shR)), fwd = norm(cross(side, up));
  sc.push().frame(j.hip, side, up, fwd).box(0, tall * 0.42, 0, 0.27 * k, tall * 0.95, 0.29 * k, team.main, SOFT).pop();
  const dir = norm([f.Z[0] * Math.sin(swing), Math.cos(swing), f.Z[2] * Math.sin(swing)]);
  sc.push().frame(j.haR, f.X, dir, cross(f.X, dir));
  sc.box(0, 0.62 * k, 0, 0.025 * k, 1.0 * k, 0.09 * k, '#f1f5ff', SHINY).box(0, 0.09 * k, 0, 0.05 * k, 0.05 * k, 0.32 * k, GOLD, SHINY);
  sc.pop();
  sc.push().frame(via(j.haL, f.Z, 0.07 * k), f.X, f.Y, f.Z);
  sc.block(0, 0, 0, 0.5 * k, 0.68 * k, 0.08 * k, team.main, { gloss: 0.5 }).box(0, 0, 0.045 * k, 0.07 * k, 0.5 * k, 0.02 * k, team.lite).box(0, 0.06 * k, 0.045 * k, 0.34 * k, 0.07 * k, 0.02 * k, team.lite);
  sc.pop();
  w.tip = via(j.haR, dir, 1.0 * k);
}
// The archer: a hood, a cloak down the back, and a bow with an arrow on the
// string until it is loosed. `drawn` is how far the string is pulled.
function archerGear(sc, j, f, team, drawn, nocked, w) {
  const k = j.k, hy = norm(sub(j.head, j.neck)), hz = j.face, up = norm(sub(j.neck, j.hip)), side = norm(sub(j.shL, j.shR)), fwd = norm(cross(side, up));
  const hood = via(via(j.head, hy, 0.05 * k), hz, -0.03 * k), peak = via(via(j.head, hy, 0.2 * k), hz, -0.32 * k);
  sc.ball(hood[0], hood[1], hood[2], 0.15 * k, team.main, SOFT);
  sc.cone(hood[0], hood[1] + 0.03 * k, hood[2], peak[0], peak[1], peak[2], 0.11 * k, team.dark, SOFT);
  sc.push().frame(j.neck, side, up, fwd).box(0, -0.48 * k, -0.16 * k, 0.44 * k, 0.95 * k, 0.04 * k, team.dark, SOFT).pop();
  rod(sc, via(j.hip, up, 0.03 * k), via(j.hip, up, 0.09 * k), 0.19 * k, GOLD, SHINY);
  const c = j.haL, at = a => via(via(c, f.Y, Math.sin(a) * 0.68 * k), f.Z, -(1 - Math.cos(a)) * 0.5 * k);
  let was = at(-1.08);
  for (let i = 1; i <= 6; i++) { const now = at(-1.08 + i * 0.36); rod(sc, was, now, 0.022 * k, '#e3bb80', SOFT); was = now; }
  const top = at(1.08), low = at(-1.08), pull = via(c, f.Z, -(0.2 + drawn * 0.42) * k);
  sc.streak(top[0], top[1], top[2], pull[0], pull[1], pull[2], 0.012, '#ffffff', 0.8).streak(low[0], low[1], low[2], pull[0], pull[1], pull[2], 0.012, '#ffffff', 0.8);
  const head = via(pull, f.Z, 0.85 * k);
  if (nocked) {
    rod(sc, pull, head, 0.014 * k, '#f6f1e2', SOFT);
    sc.cone(head[0], head[1], head[2], head[0] + f.Z[0] * 0.12, head[1], head[2] + f.Z[2] * 0.12, 0.04 * k, team.lite, SOFT);
  }
  w.tip = head;
}
// One hero that is on its feet. `w` is what the picture remembers of it:
// the spring it rocks on when it is hit, its joints, the tip of its weapon.
function drawHero(sc, h, s, t, dt, w, lights) {
  const team = TEAM[h.side], d = dirOf(h.side), k = HERO_SIZE[h.type], x = wx(h.x), z = rowZ(h.row);
  const atk = clamp((s.t - h.hitT) / 0.28, 0, 1), cst = clamp((s.t - h.castT) / 0.45, 0, 1), flash = s.t - h.hurtT < 0.08;
  // Each hit shoves it back, and it comes upright again like a weight on a spring.
  if (h.hurtT !== w.hurtT) { w.hurtT = h.hurtT; w.lean.v -= 5; }
  const reel = spring(w.lean, 0, dt, 140, 9), f = t * 11 + h.side * 2, p = { lean: 0.08 + reel };
  // A ring on the ground in the side's colour: yours is the bright one.
  sc.disc(x, 0.06, z, 0.68, team.main, { glow: h.side === 0 ? 1.6 : 0.8, alpha: 0.95 }, 0.825);
  const dash = h.dash ? clamp(h.dash.t / h.dash.time, 0, 1) : -1;
  if (h.type === 0 && dash >= 0) {
    // In the middle of a blink the mage is only light.
    sc.glow(x, 1.1, z, 1.8, team.glow, 0.9).streak(x - d * 0.9, 1.1, z, x + d * 0.9, 1.1, z, 0.5, '#ffffff', 0.8);
    return;
  }
  let roll = 0, tip = 0, swing = 0, drawn = 0;
  if (h.type === 0) {
    // The mage floats, and the staff tips forward on a cast or a hit.
    const bob = Math.sin(t * 2.4) * 0.05;
    tip = (1 - atk) * 0.35 + (1 - cst) * 0.5;
    p.hip = [0, 1.02 + bob, 0];
    p.footL = [0.09, 0.2 + bob, -0.06];
    p.footR = [-0.09, 0.17 + bob, 0.05];
    p.handR = [-0.3, 1.28 + bob, 0.26 + tip * 0.3];
    p.handL = cst < 1 ? [0.22, 1.6 + bob, 0.4] : [0.26, 1.02 + bob, 0.1];
    if (h.moving) p.lean += 0.14;
  } else if (h.type === 1) {
    // The sword arm: back and high at rest, forward and down on a hit.
    const e = ease.out(atk), rush = dash >= 0;
    if (h.moving) stride(p, f, rush ? 0.42 : 0.3, 0.18);
    else { p.footL = [0.15, 0.07, 0.1]; p.footR = [-0.15, 0.07, -0.12]; p.hip = [0, 0.86, 0]; }
    swing = rush ? 1.45 : lerp(1.9, -0.45, e);
    p.handR = rush ? [-0.22, 1.15, 0.5] : mix3([-0.18, 1.05, 0.5], [-0.3, 1.5, -0.02], e);
    p.handL = h.shield > 0 || rush ? [0.08, 1.25, 0.48] : [0.3, 1.1, 0.34];
    p.lean += rush ? 0.5 : (1 - e) * 0.3;
    p.twist = -(1 - e) * 0.4;
  } else if (dash >= 0) {
    // The archer goes over backward in a ball.
    roll = dash * TAU;
    p.hip = [0, 0.6, 0];
    p.footL = [0.1, 0.32, 0.28];
    p.footR = [-0.1, 0.3, 0.26];
    p.handL = [0.2, 0.7, 0.3];
    p.handR = [-0.2, 0.7, 0.3];
    p.lean += 0.7;
    p.head = [0.6, 0];
  } else {
    if (h.moving) stride(p, f, 0.3, 0.18);
    drawn = atk >= 1 ? 1 : atk * 0.4;
    p.handL = [0.1, 1.38, 0.62];
    p.handR = [-0.08, 1.38, 0.42 - drawn * 0.42];
    p.elbowR = [-0.7, 0.3, -1];
    p.twist = 0.35;
  }
  if (h.stun > 0) p.head = [0.45, Math.sin(t * 5) * 0.4];
  sc.push().home().move(x + d * reel * 0.4, 0, z).turnY(d * (Math.PI / 2 - 0.3));
  const o = sc.at(0, 0, 0), frame = { X: sub(sc.at(1, 0, 0), o), Y: [0, 1, 0], Z: sub(sc.at(0, 0, 1), o) };
  if (roll) sc.move(0, 0.6 * k, 0).turnX(-roll).move(0, -0.6 * k, 0);
  const j = human(sc, p, (flash ? HURT : LOOKS)[h.side][h.type]);
  sc.pop();
  w.j = j;
  if (h.type === 0) {
    mageGear(sc, j, frame, team, tip, 1 - cst, w);
    lights.push({ pri: h.side === 0 ? 3 : 2, x: w.tip[0], y: w.tip[1], z: w.tip[2], color: team.glow, reach: 4.5, power: 1.2 + (1 - cst) * 2 });
  } else if (h.type === 1) {
    knightGear(sc, j, frame, team, swing, w);
    // The blade leaves an arc in the air.
    const since = s.t - h.hitT;
    if (since < 0.2 && dash < 0) for (let i = 0; i < 6; i++) {
      const a = -0.5 + i * 0.38, b = a + 0.38, far = 1.25 * k, c = j.shR, fade = (1 - since / 0.2) * 0.7 * ((i + 1) / 6);
      sc.streak(c[0] + frame.Z[0] * Math.sin(a) * far, c[1] + Math.cos(a) * far, c[2] + frame.Z[2] * Math.sin(a) * far, c[0] + frame.Z[0] * Math.sin(b) * far, c[1] + Math.cos(b) * far, c[2] + frame.Z[2] * Math.sin(b) * far, 0.14, '#ffffff', fade);
    }
  } else if (!roll) archerGear(sc, j, frame, team, drawn, atk >= 1, w);
  if (h.shield > 0) {
    // The shield: a pale shell round the hero, and a ring at its feet.
    sc.ball(x, 1.05 * k, z, 1.05 * k, '#ffffff', { alpha: 0.17, gloss: 0.9, glow: 0.25 }, 1.3 * k);
    sc.disc(x, 0.08, z, 1.1, '#ffffff', { alpha: 0.7, glow: 1.4 }, 0.9);
  }
  if (h.stun > 0) for (let i = 0; i < 3; i++) sc.ball(x + Math.cos(t * 7 + i * 2.1) * 0.36, 2.15 * k + Math.sin(t * 7 + i * 2.1) * 0.05, z + Math.sin(t * 7 + i * 2.1) * 0.36, 0.07, GOLD, 2.2);
  // At rest on the home mark, the hero's health comes back as light that rises.
  if (h.stance === 0 && h.hp < h.max && Math.abs(h.x - spot(h.side, HOME_X)) <= 2 && s.t - h.hurtT > 1.5) {
    for (let i = 0; i < 4; i++) { const a = (t * 0.9 + i / 4) % 1; sc.glow(x + Math.cos(i * 2.4 + t) * 0.5, a * 2.2, z + Math.sin(i * 2.4 + t) * 0.5, 0.22, team.lite, (1 - a) * 0.8); }
  }
}
// A fallen hero waits at home as a shade, and the mark under it fills as the wait runs out.
function drawShade(sc, h, s, t) {
  const team = TEAM[h.side], x = wx(spot(h.side, HOME_X)), z = rowZ(h.row), left = clamp((h.back - s.t) / downFor(h.level), 0, 1);
  sc.cone(x, 0.1, z, x, 1.5, z, 0.36, team.lite, { alpha: 0.2, glow: 0.5 });
  sc.ball(x, 1.62 + Math.sin(t * 2) * 0.04, z, 0.17, team.lite, { alpha: 0.3, glow: 0.6 });
  sc.disc(x, 0.07, z, 1.15 * (1 - left) + 0.05, team.main, { alpha: 0.3, glow: 0.8 });
  sc.glow(x, 1.1, z, 1.3, team.glow, 0.25);
}

// ---- buildings
function drawTower(sc, tw, s, t, m, lights) {
  const team = TEAM[tw.side], x = wx(tw.x), z = TOWER_Z;
  if (!tw.alive) {
    // It goes down into its own dust, and the stump and stones are what stays.
    const k = m.fallen.has(tw.id) ? clamp((t - m.fallen.get(tw.id)) / 0.55, 0, 1) : 1;
    sc.push().home().move(x, 0, z);
    if (k < 1) sc.push().move(0, -k * 3.5, 0).turnZ(k * 0.22 * dirOf(tw.side)).mesh(towerMesh, '#ffffff', SOFT).pop();
    if (k > 0.25) sc.mesh(rubbleMesh, '#ffffff', SOFT);
    sc.pop();
    return;
  }
  const hit = s.t - tw.hurtT < 0.08, fired = clamp(1 - (s.t - tw.hitT) / 0.3, 0, 1), oy = 4.75 + Math.sin(t * 2 + tw.x) * 0.1;
  sc.push().home().move(x, 0, z).mesh(towerMesh, hit ? [2.1, 2.1, 2.5] : '#ffffff', SOFT);
  sc.box(0, 1.55, wallR(1.55) + 0.03, 0.44, 1.0, 0.05, team.main, 0.3).ball(0, 1.75, wallR(1.75) + 0.06, 0.09, team.lite, 1.2);
  // The stone that shoots, afloat over the top.
  sc.move(0, oy, 0).turnY(t * 1.3).size(1 + fired * 0.3, 1.25 + fired * 0.3, 1 + fired * 0.3).mesh(gemMesh, team.main, { glow: 1.3 + fired * 3, gloss: 0.85 });
  sc.pop();
  sc.glow(x, oy, z, 1.3 + fired * 1.5, team.glow, 0.55 + fired * 0.45);
  const since = s.t - tw.hitT;
  if (since < 0.24) {
    // The shot: a line of light from the stone to what it hit.
    const k = since / 0.24, [ax, ay, az] = aimAt(tw);
    sc.streak(x, oy, z, ax, ay, az, 0.2 * (1 - k) + 0.03, team.main, 1 - k).streak(x, oy, z, ax, ay, az, 0.07 * (1 - k) + 0.015, '#ffffff', 1 - k);
    sc.glow(ax, ay, az, 1.4 * (1 - k) + 0.2, team.glow, 1 - k);
    lights.push({ pri: 6, x: ax, y: ay + 0.4, z: az, color: team.glow, reach: 5, power: 3 * (1 - k) });
  }
}
function drawCrystal(sc, c, s, t, lights) {
  const team = TEAM[c.side], x = wx(c.x);
  if (!c.alive) {
    for (const [dx, dz, tall, tilt] of [[-0.7, 0.2, 0.3, 0.3], [-0.1, -0.3, 0.5, -0.15], [0.55, 0.3, 0.24, 0.4], [0.9, -0.5, 0.14, -0.5]]) {
      sc.push().home().move(x + dx, 0.25, dz).turnZ(tilt).size(0.7, tall, 0.7).mesh(crystalMesh, team.dark, SHINY).pop();
    }
    return;
  }
  // It glows with its health: full and slow when whole, dim and quick when nearly gone.
  const share = clamp(c.hp / c.max, 0, 1), hit = s.t - c.hurtT < 0.08, cy = 0.8 + Math.sin(t * 1.6 + c.side * 2) * 0.12;
  const beat = 0.5 + 0.5 * Math.sin(t * (2.2 + 7 * (1 - share)) + c.side), lit = 0.25 + share * 0.75 + beat * (0.15 + 0.35 * share);
  sc.push().home().move(x, cy, 0).turnY(t * 0.25).mesh(crystalMesh, hit ? '#ffffff' : team.main, { glow: hit ? 3 : lit, gloss: 0.9 }).pop();
  // Three splinters turn around it.
  for (let i = 0; i < 3; i++) {
    const a = t * 0.9 + i * (TAU / 3) + c.side;
    sc.push().home().move(x + Math.cos(a) * 1.25, cy + 1.5 + Math.sin(a * 1.7) * 0.25, Math.sin(a) * 1.25).turnY(a).size(0.45, 0.7, 0.45).mesh(gemMesh, team.lite, { glow: 1.2, gloss: 0.9 }).pop();
  }
  sc.glow(x, cy + 1.45, 0, 2.2 + share * 1.6 + beat * 0.4, team.glow, 0.3 + share * 0.3);
  lights.push({ pri: 1.5, x, y: 2.2, z: 1.2, color: team.glow, reach: 9, power: 0.6 + share * 1.2 });
}

// ---- the words over the world
// A health bar with a dark rim, so it reads over any background.
function health(g, x, y, w, h, share, color) {
  rr(g, x - w / 2 - 3, y - 3, w + 6, h + 6, (h + 6) / 2);
  g.fillStyle = 'rgba(6,7,20,.82)';
  g.fill();
  bar(g, x - w / 2, y, w, h, share, color, 'rgba(255,255,255,.14)');
}
// Health, level and (for yours) the stance, over a hero's head. `x`, `y` is
// the top of its head on the board.
function heroPlate(g, h, x, y, view) {
  const team = TEAM[h.side];
  health(g, x + 16, y, 150, 20, h.hp / h.max, team.main);
  if (h.shield > 0) {
    g.fillStyle = '#fff';
    g.fillRect(x - 59, y - 9, clamp(h.shield / (h.max * 0.4), 0, 1) * 150, 5);
  }
  disc(g, x - 78, y + 10, 25, 'rgba(6,7,20,.9)');
  g.strokeStyle = team.main;
  g.lineWidth = 4;
  g.beginPath();
  g.arc(x - 78, y + 10, 23, 0, TAU);
  g.stroke();
  big(g, String(h.level), x - 78, y + 12, 30, '#fff');
  if (h.side !== 0) return;
  // Which way your hero is set to go: back, stay, or forward.
  const tone = ['#ffb84d', '#ffffff', '#7dffb4'][h.stance], py = y - 34;
  rr(g, x - 40, py - 18, 80, 36, 18);
  g.fillStyle = 'rgba(6,7,20,.82)';
  g.fill();
  if (h.stance === 1) {
    g.fillStyle = tone;
    g.fillRect(x - 12, py - 10, 9, 20);
    g.fillRect(x + 3, py - 10, 9, 20);
  } else {
    const d = h.stance === 2 ? 1 : -1, slide = ((view.t * 1.6) % 1) * 6;
    for (const off of [-12, 6]) poly(g, [[x + d * (off + slide - 4), py - 11], [x + d * (off + slide + 9), py], [x + d * (off + slide - 4), py + 11]], tone);
  }
}

// The drawing on each spell's button.
function glyph(g, name, x, y, c) {
  g.lineCap = 'round';
  g.lineJoin = 'round';
  if (name === 'Bolt') {
    line(g, x - 34, y + 12, x + 4, y - 4, c, 8);
    line(g, x - 30, y - 8, x - 8, y - 16, c, 5);
    line(g, x - 24, y + 28, x - 4, y + 18, c, 5);
    disc(g, x + 18, y - 10, 19, c);
    disc(g, x + 18, y - 10, 9, '#fff');
  } else if (name === 'Volley') {
    for (const [dy, tilt] of [[-22, -8], [0, 0], [22, 8]]) {
      line(g, x - 34, y + dy - tilt, x + 22, y + dy + tilt, c, 6);
      poly(g, [[x + 38, y + dy + tilt * 1.3], [x + 16, y + dy + tilt - 11], [x + 16, y + dy + tilt + 11]], c);
    }
  } else if (name === 'Blink' || name === 'Roll') {
    // Back the way you came.
    for (const off of [0, 26]) {
      g.strokeStyle = c;
      g.lineWidth = 9;
      g.beginPath();
      g.moveTo(x + off - 2, y - 24);
      g.lineTo(x + off - 26, y);
      g.lineTo(x + off - 2, y + 24);
      g.stroke();
    }
    if (name === 'Blink') for (const [dx, dy] of [[30, -28], [38, 22], [-34, -30]]) disc(g, x + dx, y + dy, 5, '#fff');
  } else if (name === 'Charge') {
    line(g, x - 36, y, x + 14, y, c, 12);
    poly(g, [[x + 40, y], [x + 8, y - 24], [x + 8, y + 24]], c);
    line(g, x - 36, y - 22, x - 14, y - 22, c, 5);
    line(g, x - 36, y + 22, x - 14, y + 22, c, 5);
  } else if (name === 'Shield') {
    g.fillStyle = c;
    g.beginPath();
    g.moveTo(x - 30, y - 32);
    g.lineTo(x + 30, y - 32);
    g.lineTo(x + 30, y + 2);
    g.quadraticCurveTo(x + 26, y + 30, x, y + 40);
    g.quadraticCurveTo(x - 26, y + 30, x - 30, y + 2);
    g.closePath();
    g.fill();
    g.fillStyle = 'rgba(8,9,24,.55)';
    g.fillRect(x - 5, y - 24, 10, 50);
    g.fillRect(x - 21, y - 10, 42, 10);
  } else if (name === 'Meteor') {
    poly(g, [[x - 38, y - 38], [x - 6, y - 14], [x + 6, y + 12], [x - 22, y + 2]], c);
    disc(g, x + 12, y + 10, 23, c);
    disc(g, x + 12, y + 10, 11, '#fff');
  } else if (name === 'Quake') {
    g.strokeStyle = c;
    g.lineWidth = 7;
    for (const r of [18, 36]) {
      g.beginPath();
      g.ellipse(x, y + 14, r * 1.2, r * 0.5, 0, Math.PI, TAU);
      g.stroke();
    }
    g.beginPath();
    g.moveTo(x - 4, y - 38);
    g.lineTo(x + 8, y - 16);
    g.lineTo(x - 8, y - 4);
    g.lineTo(x + 4, y + 22);
    g.stroke();
    line(g, x - 42, y + 30, x + 42, y + 30, c, 7);
  } else {
    // Arrow rain.
    for (const [dx, dy] of [[-22, -10], [4, -22], [28, -6]]) {
      line(g, x + dx - 10, y + dy - 22, x + dx + 2, y + dy + 14, c, 6);
      poly(g, [[x + dx + 7, y + dy + 28], [x + dx - 9, y + dy + 12], [x + dx + 12, y + dy + 8]], c);
    }
    g.strokeStyle = c;
    g.lineWidth = 5;
    g.beginPath();
    g.ellipse(x, y + 34, 38, 8, 0, 0, TAU);
    g.stroke();
  }
}
const HUD_Y = 892, PANEL = 'rgba(7,9,22,.78)';
function panel(g, x, w) {
  rr(g, x, HUD_Y, w, 160, 28);
  g.fillStyle = PANEL;
  g.fill();
}
function hud(g, s, view, m) {
  const h = s.heroes[0], kit = HEROES[h.type], team = TEAM[0];
  // Your hero: name, level, health, and how near the next level is.
  panel(g, 48, 420);
  label(g, kit.name, 76, HUD_Y + 38, 36, '#fff', 'left', 700);
  label(g, `Level ${h.level}`, 440, HUD_Y + 38, 32, GOLD, 'right', 700);
  bar(g, 76, HUD_Y + 66, 364, 34, h.hp / h.max, h.alive ? team.main : 'rgba(255,255,255,.2)', 'rgba(255,255,255,.12)');
  label(g, `${Math.ceil(h.hp)} / ${h.max}`, 260, HUD_Y + 86, 28, 'rgba(4,10,18,.75)', 'center', 700);
  label(g, `${Math.ceil(h.hp)} / ${h.max}`, 258, HUD_Y + 84, 28, '#fff', 'center', 700);
  bar(g, 76, HUD_Y + 116, 240, 12, h.level >= TOP_LEVEL ? 1 : h.xp / need(h.level), GOLD, 'rgba(255,255,255,.12)');
  disc(g, 342, HUD_Y + 122, 13, GOLD);
  disc(g, 342, HUD_Y + 122, 7, '#c8932e');
  label(g, String(Math.floor(h.gold)), 364, HUD_Y + 124, 30, GOLD, 'left', 700);

  // The stance: three places, and the two keys that step between them.
  panel(g, 488, 452);
  STANCES.forEach((word, i) => {
    const x = 503 + i * 143, on = h.stance === i;
    rr(g, x, HUD_Y + 18, 136, 66, 20);
    g.fillStyle = on ? ['#ffb84d', '#ffffff', '#7dffb4'][i] : 'rgba(255,255,255,.09)';
    g.fill();
    label(g, word, x + 68, HUD_Y + 53, 29, on ? '#08101c' : 'rgba(255,255,255,.62)', 'center', 700);
  });
  keycap(g, 'left', 574, HUD_Y + 122, 44);
  keycap(g, 'right', 854, HUD_Y + 122, 44);
  for (let i = 0; i < 3; i++) disc(g, 686 + i * 28, HUD_Y + 122, h.stance === i ? 9 : 5, h.stance === i ? '#fff' : 'rgba(255,255,255,.3)');

  // The three spells: the drawing, the key that casts it, and a dark sweep
  // with the seconds left while it is not ready.
  panel(g, 960, 912);
  kit.spells.forEach((sp, i) => {
    const x = 984 + i * 298, cx = x + 60, cy = HUD_Y + 80, left = h.cd[i], ready = left <= 0 && h.alive;
    const tone = i === 2 ? GOLD : team.main, denied = s.t - h.denyT < 0.3 && h.denySlot === i;
    const jolt = denied ? Math.sin((s.t - h.denyT) * 60) * 6 : 0, lit = clamp(1 - (view.t - m.readyAt[i]) / 0.5, 0, 1);
    rr(g, x + jolt, HUD_Y + 20, 120, 120, 26);
    g.fillStyle = ready ? (i === 2 ? '#4a3510' : team.deep) : '#1c2038';
    g.fill();
    g.strokeStyle = denied ? '#ff6b7a' : ready ? tone : 'rgba(255,255,255,.22)';
    g.lineWidth = ready ? 6 : 4;
    g.stroke();
    g.globalAlpha = ready ? 1 : 0.38;
    glyph(g, sp.name, cx + jolt, cy, ready ? (i === 2 ? '#ffe7a8' : team.lite) : '#c9cfe6');
    g.globalAlpha = 1;
    if (!ready) {
      // The sweep empties clockwise as the spell comes back.
      const share = h.alive ? clamp(left / sp.cd, 0, 1) : 1;
      g.save();
      rr(g, x + jolt, HUD_Y + 20, 120, 120, 26);
      g.clip();
      g.fillStyle = 'rgba(4,5,14,.62)';
      g.beginPath();
      g.moveTo(cx, cy);
      g.arc(cx, cy, 110, -Math.PI / 2 + (1 - share) * TAU, -Math.PI / 2 + TAU);
      g.closePath();
      g.fill();
      g.restore();
      if (h.alive) big(g, String(Math.ceil(left)), cx + jolt, cy + 4, 58, '#fff');
    } else if (lit > 0) {
      g.globalAlpha = lit;
      rr(g, x - 6 * (1 - lit), HUD_Y + 20 - 6 * (1 - lit), 120 + 12 * (1 - lit), 120 + 12 * (1 - lit), 28);
      g.strokeStyle = '#fff';
      g.lineWidth = 6;
      g.stroke();
      g.globalAlpha = 1;
    }
    label(g, sp.name, x + 136, HUD_Y + 50, sp.name.length > 8 ? 28 : 30, ready ? '#fff' : 'rgba(255,255,255,.55)', 'left', 700);
    const key = ['up', 'down', 'ok'][i];
    keycap(g, key, x + 138 + (key === 'ok' ? 37 : 22), HUD_Y + 108, 44);
  });

  // The clock, with each side's kills beside it.
  rr(g, W / 2 - 190, 26, 380, 84, 42);
  g.fillStyle = PANEL;
  g.fill();
  big(g, clock(s.won >= 0 ? s.endT : s.t), W / 2, 72, 54, s.sudden ? '#ffb84d' : '#fff');
  disc(g, W / 2 - 150, 68, 10, TEAM[0].main);
  big(g, String(s.kills[0]), W / 2 - 112, 72, 54, TEAM[0].lite);
  disc(g, W / 2 + 150, 68, 10, TEAM[1].main);
  big(g, String(s.kills[1]), W / 2 + 112, 72, 54, TEAM[1].lite);
}
// The whole lane as one line under the clock, because the camera shows only
// the part of it round your hero: both crystals, the four towers with their
// health, every soldier, both heroes, and a frame round what is on screen.
function laneMap(g, s, mid, half) {
  const wide = 640, x0 = W / 2 - wide / 2, y = 142, at = x => x0 + (x / W) * wide;
  rr(g, x0 - 26, y - 22, wide + 52, 44, 22);
  g.fillStyle = PANEL;
  g.fill();
  g.fillStyle = 'rgba(255,255,255,.16)';
  g.fillRect(x0, y - 2, wide, 4);
  const lo = clamp(at(mid - half), x0 - 8, x0 + wide), hi = clamp(at(mid + half), x0, x0 + wide + 8);
  rr(g, lo, y - 15, hi - lo, 30, 8);
  g.strokeStyle = 'rgba(255,255,255,.6)';
  g.lineWidth = 2;
  g.stroke();
  for (const m of s.soldiers) {
    if (!m.alive) continue;
    g.fillStyle = TEAM[m.side].lite;
    g.fillRect(at(m.x) - 1.5, y + (m.side === 0 ? -8 : 2), 3, m.type === 2 ? 8 : 6);
  }
  for (const b of [...s.towers, ...s.crystals]) {
    const x = at(b.x), team = TEAM[b.side], tone = b.alive ? team.main : 'rgba(255,255,255,.2)';
    if (b.kind === 'crystal') poly(g, [[x, y - 12], [x + 8, y], [x, y + 12], [x - 8, y]], tone);
    else { g.fillStyle = tone; g.fillRect(x - 5, y - 9, 10, 18); }
    if (b.alive && b.hp < b.max) {
      g.fillStyle = 'rgba(6,7,20,.9)';
      g.fillRect(x - 13, y + 13, 26, 5);
      g.fillStyle = team.lite;
      g.fillRect(x - 13, y + 13, 26 * clamp(b.hp / b.max, 0, 1), 5);
    }
  }
  for (const h of s.heroes) {
    const x = at(h.alive ? h.x : spot(h.side, HOME_X));
    disc(g, x, y, 9, h.side === 0 ? '#ffffff' : 'rgba(6,7,20,.9)');
    disc(g, x, y, 6.5, h.alive ? TEAM[h.side].main : 'rgba(255,255,255,.25)');
  }
}

// An oval laid on the road: a circle of the rules, pressed to the road's width.
function oval(sc, x, y, r, color, mat, inner = 0) {
  sc.push().home().move(x, y, 0).size(1, 1, Math.min(1, (LANE_HALF - 0.1) / r)).disc(0, 0, 0, r, color, mat, inner).pop();
}

export function draw(g, s, view) {
  const { sc, fx } = three(view);
  if (!land) buildWorld();
  const me = s.heroes[0], foe = s.heroes[1];
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { floats: [], flashes: [], trails: [], scorch: [], ready: [true, true, false], readyAt: [-9, -9, -9], seen: new Map(), rags: [], fallen: new Map(), marks: new Map(), chipAt: -9, punch: 0,
    cam: [wx(me.x), 1], eye: [wx(me.x)], bars: [], lights: [], hero: s.heroes.map(h => ({ lean: { x: 0, v: 0 }, hurtT: h.hurtT, j: null, tip: null, rag: null })) }));
  const t = view.t, dt = Math.min(view.dt || 1 / 60, 0.1), bars = m.bars, lights = m.lights;
  bars.length = 0;
  lights.length = 0;

  // The camera has weight. It follows your hero, leans toward the fight and
  // the way you are set to go, backs off when the fight is wide, and comes
  // in close for a moment on your big spell.
  const myX = wx(me.alive ? me.x : m.hero[0].rag ? me.x : spot(0, HOME_X));
  let lo = myX, hi = myX;
  for (const u of s.soldiers) { const x = wx(u.x); if (u.alive && Math.abs(x - myX) < 13) { lo = Math.min(lo, x); hi = Math.max(hi, x); } }
  if (foe.alive && Math.abs(wx(foe.x) - myX) < 15) { lo = Math.min(lo, wx(foe.x)); hi = Math.max(hi, wx(foe.x)); }
  let goal = myX * 0.55 + ((lo + hi) / 2) * 0.45 + (me.alive ? (me.stance - 1) * 1.3 : 0), back = 1 + clamp((hi - lo - 13) / 14, 0, 1) * 0.26;
  if (s.won >= 0) { goal = wx(s.crystals[1 - s.won].x) * 0.82; back = 1.12; }
  glide(m.cam, [clamp(goal, -15.5, 15.5), back], dt, 2.4);
  glide(m.eye, [m.cam[0]], dt, 1.5);
  m.punch = Math.max(0, m.punch - dt * 2.2);
  const cx = m.cam[0], zoom = m.cam[1] * (1 - 0.08 * ease.out(m.punch)), target = [cx, 2.3, -0.5];
  sc.look({ ...DUSK, target, eye: [cx + (m.eye[0] - cx) * 0.45, target[1] + 5.2 * zoom, target[2] + 17.6 * zoom], fov: 40, shadow: { x: cx, y: 0, z: -1, r: 15 * zoom } });
  const seen = x => Math.abs(x - cx) < 17 * zoom;

  // What just happened, as sparks, stones, dust and numbers.
  for (const e of view.events) {
    const team = TEAM[e.side ?? 0], x = wx(e.x ?? W / 2), hz = rowZ(0.4);
    if (e.type === 'fall') {
      const z = rowZ(e.row);
      fx.burst(x, 0.6, z, e.unit === 2 ? 8 : 4, { kind: 'glow', speed: 3.5, life: 0.45, size: 0.14, colors: [team.main, team.lite], grav: 9, drag: 1.5 });
      // What it carried lands beside it.
      fx.add({ kind: 'chunk', x, y: 0.8, z, vx: -dirOf(e.side) * (1 + Math.random() * 3), vy: 3 + Math.random() * 3, vz: (Math.random() - 0.5) * 4, grav: 20, floor: 0.03, bounce: 0.35, spin: 12 * (Math.random() - 0.5), life: 2.4, size: e.unit === 2 ? 0.34 : 0.26, tall: 0.22, deep: 0.3,
        color: e.unit === 0 ? '#f1f5ff' : e.unit === 1 ? team.deep : '#c79a62', fade: false, shrink: false });
      if (e.unit === 2) fx.burst(x, 0.2, z, 5, { kind: 'puff', speed: 1.6, flat: 0.7, up: 0.5, life: 0.7, size: 0.5, colors: ['#b9b3d8'], drag: 2 });
      if (e.sfx) fx.add({ kind: 'glow', x, y: 1.3, z, vy: 2.6, grav: 3.5, life: 0.7, size: 0.3, color: GOLD, shrink: false });
    } else if (e.type === 'spark') {
      fx.burst(x, 0.8, rowZ(e.row), 6, { kind: 'glow', speed: 4.5, life: 0.3, size: 0.13, colors: ['#ffffff', team.lite], drag: 3 });
    } else if (e.type === 'zap') {
      fx.burst(x, 1.2, hz, 10, { kind: 'streak', speed: 6, life: 0.3, size: 0.12, colors: ['#ffffff', TEAM[1 - e.side].lite], drag: 3 });
      if (e.side === 0) view.shake(6);
    } else if (e.type === 'cast') {
      const d = dirOf(e.side), to = wx(e.to);
      if (e.side === 0 && e.slot === 2) m.punch = 1;
      if (e.slot === 2) m.flashes.push({ x, z: hz, r: 2.2, at: t, color: team.glow });
      if (e.part === 'dash') {
        m.trails.push({ x0: x, x1: to, at: t, side: e.side });
        if (e.hero === 0) for (const at of [x, to]) fx.burst(at, 1.1, hz, 12, { kind: 'glow', speed: 3, life: 0.4, size: 0.18, colors: ['#ffffff', team.lite, team.main], drag: 2.5 });
        else fx.burst(x, 0.15, hz, 7, { kind: 'puff', speed: 1.8, flat: 0.7, up: 0.4, life: 0.6, size: 0.45, colors: ['#b9b3d8'], drag: 2.5 });
      }
      if (e.part === 'shield') m.flashes.push({ x, z: hz, r: 1.8, at: t, color: '#ffffff', ring: '#ffffff' });
      if (e.part === 'shot') fx.burst(x + d * 1.2, 1.2, hz, 8, { kind: 'streak', speed: 6, life: 0.3, size: 0.12, colors: ['#ffffff', team.lite], dir: [d, 0, 0], spread: 0.7, drag: 3 });
    } else if (e.type === 'burst') {
      const r = e.r * M, wide = Math.min(LANE_HALF, r);
      if (!e.first) {
        // One more tick of the arrow rain.
        for (let i = 0; i < 5; i++) fx.burst(x + (Math.random() * 2 - 1) * r, 0.1, (Math.random() * 2 - 1) * wide, 3, { kind: 'glow', speed: 2, up: 1.5, life: 0.3, size: 0.1, colors: ['#ffffff', team.lite] });
        continue;
      }
      const rain = e.name === 'Arrow rain', hot = e.name === 'Meteor', small = r < 2.5, z = small ? hz : 0;
      m.flashes.push({ x, z, r, at: t, color: hot ? '#ff9a4d' : team.glow, ring: team.lite });
      if (rain) continue;
      // Stones jump out of the road and come down again, with the dust.
      for (let i = 0, n = small ? 9 : 26; i < n; i++) {
        const a = Math.random() * TAU, far = (hot ? Math.random() : 0.45 + Math.random() * 0.55) * r * 0.85, v = 2 + Math.random() * 4;
        fx.add({ kind: 'chunk', x: x + Math.cos(a) * far, y: 0.1, z: z + clamp(Math.sin(a) * far, -wide, wide), vx: Math.cos(a) * v, vy: 4 + Math.random() * 6, vz: Math.sin(a) * v * 0.6, grav: 22, floor: 0.03, bounce: 0.3, spin: 14 * (Math.random() - 0.5), life: 2 + Math.random() * 1.5,
          size: 0.16 + Math.random() * 0.26, color: hot && i % 3 === 0 ? '#ff8a4d' : STONE[i % 4], glow: hot && i % 3 === 0 ? 2.5 : 0, fade: false, shrink: false });
      }
      fx.burst(x, 0.3, z, small ? 6 : 14, { kind: 'puff', speed: r * 1.1, flat: 0.8, up: 0.8, life: 1.1, size: 0.9, colors: hot ? ['#6a4a5a', '#8a6a70'] : ['#b9b3d8'], drag: 2 });
      fx.burst(x, 0.4, z, small ? 8 : 24, { kind: hot ? 'streak' : 'glow', speed: r * 2.4, up: 3, life: 0.6, size: 0.16, colors: hot ? ['#ffffff', '#ffd27a', '#ff8a4d'] : ['#cfc9ff', team.lite, '#ffffff'], grav: 14, drag: 1 });
      if (!small) m.scorch.push({ x, r: r * 0.7, at: t, hot });
      if (m.scorch.length > 5) m.scorch.shift();
      // A body already on the ground is thrown again by the blast.
      for (const q of m.rags) { const [bx, , bz] = q.rag.mid, away = bx - x; if (Math.abs(away) < r) q.rag.shove(Math.sign(away || 1) * 4, 5, (bz - z) * 0.8); }
      view.shake(small ? 9 : 18);
    } else if (e.type === 'slain') {
      const w = m.hero[e.side], d = dirOf(e.side);
      fx.burst(x, 1.1, hz, 40, { kind: 'glow', speed: 7, life: 0.9, size: 0.18, colors: [team.main, team.lite, '#ffffff'], grav: 8, drag: 1.4 });
      m.flashes.push({ x, z: hz, r: 4.2, at: t, color: team.glow, ring: team.lite });
      // The hero goes down as a loose body, thrown back the way it came.
      if (w.j) w.rag = { rag: new Ragdoll(w.j, [-d * (4 + Math.random() * 2), 5 + Math.random() * 2, (Math.random() - 0.5) * 3], { spin: d * 3, kick: 2 }), at: t };
      fx.add({ kind: 'chunk', x, y: 1.4, z: hz, vx: -d * 2, vy: 6, vz: 2 * (Math.random() - 0.5) + 1.5, grav: 20, floor: 0.04, bounce: 0.35, spin: 9, life: 5, size: 0.5, tall: 0.12, deep: 0.2, color: [team.lite, '#f1f5ff', '#e3bb80'][s.heroes[e.side].type], fade: false, shrink: false });
      view.shake(16);
    } else if (e.type === 'tower') {
      const tw = s.towers.find(b => b.side === e.side && b.x === e.x);
      if (tw) m.fallen.set(tw.id, t);
      // The tower comes apart: stones from every height of it, and its dust.
      for (let i = 0; i < 64; i++) {
        const a = Math.random() * TAU, y = 0.3 + Math.random() * 4, v = 1.5 + Math.random() * 5, top = i < 4;
        fx.add({ kind: 'chunk', x: x + Math.cos(a) * 0.8, y: top ? 4.7 : y, z: TOWER_Z + Math.sin(a) * 0.8, vx: Math.cos(a) * v, vy: Math.random() * 6 - 1 + (top ? 4 : 0), vz: Math.sin(a) * v + 1.2, grav: 20, floor: 0.04, bounce: 0.32, spin: 12 * (Math.random() - 0.5),
          life: 5 + Math.random() * 4, size: top ? 0.3 : 0.22 + Math.random() * 0.5, color: top ? team.main : STONE[i % 4], glow: top ? 2 : 0, fade: false, shrink: false });
      }
      for (let i = 0; i < 20; i++) fx.add({ kind: 'puff', x: x + (Math.random() - 0.5) * 2, y: 0.3 + Math.random() * 3.2, z: TOWER_Z + (Math.random() - 0.5) * 2, vx: (Math.random() - 0.5) * 5, vy: Math.random() * 1.5, vz: (Math.random() - 0.5) * 5, drag: 1.6, life: 1.4 + Math.random(), size: 1.3 + Math.random(), color: '#a8a2c8', shrink: false });
      m.flashes.push({ x, z: TOWER_Z + 1.5, r: 5.5, at: t, color: team.glow });
      view.shake(24);
    } else if (e.type === 'crystal') {
      // The crystal bursts into shards of its own light.
      for (let i = 0; i < 80; i++) {
        const a = Math.random() * TAU, up = Math.random(), v = 3 + Math.random() * 9;
        fx.add({ kind: 'chunk', x: x + Math.cos(a) * 0.4, y: 0.9 + up * 2.6, z: Math.sin(a) * 0.4, vx: Math.cos(a) * v, vy: 2 + Math.random() * 9, vz: Math.sin(a) * v * 0.7, grav: 16, floor: 0.05, bounce: 0.4, spin: 14 * (Math.random() - 0.5),
          life: 3 + Math.random() * 3, size: 0.1 + Math.random() * 0.22, tall: 2.6, deep: 0.6, color: [team.main, team.lite, team.main, team.dark][i % 4], glow: [0.9, 1.5, 0.5, 0.2][i % 4], fade: false, shrink: false });
      }
      fx.burst(x, 2.2, 0, 60, { kind: 'streak', speed: 16, life: 1.1, size: 0.2, colors: [team.lite, '#ffffff', team.main], grav: 6, drag: 0.9 });
      for (let i = 0; i < 3; i++) m.flashes.push({ x, z: 0, r: 5 + i * 3.5, at: t + i * 0.12, color: team.glow, ring: i ? team.lite : '#ffffff' });
      view.shake(32);
    } else if (e.type === 'level') {
      m.flashes.push({ x, z: hz, r: 1.9, at: t, color: GOLD, ring: GOLD });
      fx.burst(x, 0.2, hz, 26, { kind: 'glow', speed: 2.2, flat: 0.5, up: 4, life: 0.9, size: 0.13, colors: [GOLD, '#ffffff', team.lite], grav: -3, drag: 1.2 });
      if (e.side === 0) m.floats.push({ x, y: 3.6, z: hz, text: `LEVEL ${e.level}`, color: GOLD, size: 64, at: t, life: 1.6 });
    } else if (e.type === 'back') {
      m.flashes.push({ x, z: hz, r: 1.8, at: t, color: team.glow, ring: team.lite });
      fx.burst(x, 0.2, hz, 18, { kind: 'streak', speed: 1, flat: 0.8, up: 7, life: 0.6, size: 0.14, colors: [team.lite, '#ffffff'] });
      m.hero[e.side].rag = null;
    } else if (e.type === 'dmg') {
      // Hits that land close together read as one number.
      const last = m.floats.findLast(f => f.side === e.side);
      if (last && t - last.at < 0.35) { last.n += e.n; last.text = String(last.n); last.at = t; }
      else m.floats.push({ side: e.side, n: e.n, x: x + (Math.random() - 0.5) * 0.5, y: e.side === 0 ? 3.1 : 2.75, z: hz, text: String(e.n), color: e.side === 0 ? '#ff8a96' : '#ffffff', size: 44, at: t, life: 0.9 });
    }
  }

  // The land, the river, and the lamps along the road.
  sc.mesh(land, '#ffffff', { fx: 2, p: 1.4, gloss: 0.03 });
  sc.mesh(props, '#ffffff', { gloss: 0 });
  sc.box(0, -0.95, -23, 17, 0.1, 78, '#27467f', { fx: 1, gloss: 0.95 });
  for (let i = 0; i < LAMPS.length; i++) {
    const [x, y, z, color] = LAMPS[i];
    if (seen(x)) sc.glow(x, y, z, 0.95 + Math.sin(t * 9 + i * 2.3) * 0.08, color, 0.5);
  }
  // Slow mist on the river, and fireflies over the grass.
  for (let i = 0; i < 5; i++) {
    const z = ((t * 0.5 + i * 9) % 34) - 26;
    if (Math.abs(z) > LANE_HALF + 1.5) sc.puff(bend(z) + Math.sin(i * 3.1) * 1.2, -0.3, z, 3.2, '#b9a2ff', 0.13);
  }
  for (let i = 0; i < 26; i++) {
    const x = ((i * 397) % 480) / 10 - 24 + Math.sin(t * 0.31 + i * 1.7) * 0.8, z = (i % 2 ? -4.2 - ((i * 53) % 60) / 10 : 3.8 + ((i * 53) % 40) / 10);
    if (seen(x)) sc.glow(x, 0.5 + ((i * 131) % 20) / 10 + Math.sin(t * 0.47 + i * 2.3) * 0.3, z, 0.16, '#ffe6a0', 0.35 + 0.65 * Math.abs(Math.sin(t * 0.9 + i * 1.3)));
  }

  // What a blast leaves on the road, and the light and the ring that run out from it.
  m.scorch = m.scorch.filter(q => t - q.at < 9);
  for (const q of m.scorch) oval(sc, q.x, 0.035, q.r, q.hot ? '#120a14' : '#1a1830', { alpha: 0.55 * (1 - (t - q.at) / 9) });
  m.flashes = m.flashes.filter(f => t - f.at < 0.45);
  for (const f of m.flashes) {
    const k = (t - f.at) / 0.45;
    if (k < 0) continue;
    sc.glow(f.x, 0.4, f.z, Math.min(f.r, 4.5) * 0.9, f.color, (1 - k) * 0.4);
    lights.push({ pri: 5 + f.r, x: f.x, y: 1.6, z: f.z, color: f.color, reach: Math.min(f.r * 2 + 3, 13), power: 2.2 * (1 - k) });
    if (f.ring) oval(sc, f.x, 0.07, f.r * (0.4 + 0.75 * ease.out(k)), f.ring, { alpha: 1 - k, glow: 1.5 }, 0.93);
  }

  // The line a hero should not cross alone: how far their next tower shoots.
  const post = gate(s, 1);
  if (post && post.kind === 'tower' && s.won < 0) {
    const near = me.alive ? Math.abs(me.x - post.x) - T_RANGE : 999, onMe = s.t - post.hitT < 1 && post.aimKind === 'hero';
    oval(sc, wx(post.x), 0.05, T_RANGE * M, TEAM[1].main, { alpha: onMe ? 0.95 : near < 70 ? 0.5 + 0.2 * Math.sin(t * 6) : 0.24, glow: onMe ? 2 : 1 }, 0.975);
    if (onMe) oval(sc, wx(post.x), 0.045, T_RANGE * M, TEAM[1].main, { alpha: 0.1 });
  }
  // Where a spell is about to land.
  for (const z of s.zones) {
    const team = TEAM[z.side], k = z.first ? clamp((s.t - z.born) / Math.max(0.01, z.at - z.born), 0, 1) : 1, x = wx(z.x), r = z.r * M;
    oval(sc, x, 0.05, r, team.main, { alpha: 0.16 });
    oval(sc, x, 0.06, r, team.lite, { alpha: 0.9, glow: 1.4 }, 0.95);
    oval(sc, x, 0.055, r * k, team.main, { alpha: 0.3, glow: 0.6 });
  }

  for (const c of s.crystals) {
    const x = wx(c.x);
    if (!seen(x)) continue;
    drawCrystal(sc, c, s, t, lights);
    if (c.alive) bars.push(x, 4.75, 0, 176, 18, c.hp / c.max, TEAM[c.side].main);
    if (c.hurtT !== m.marks.get(c.id)) {
      // Each hit knocks a splinter of light off it.
      if (m.marks.has(c.id) && t - m.chipAt > 0.12) { m.chipAt = t; fx.burst(x, 1.2 + Math.random() * 2, 0.5, 2, { kind: 'chunk', speed: 3, up: 2, grav: 18, floor: 0.04, life: 1.4, size: 0.12, tall: 2, colors: [TEAM[c.side].lite], glow: 2, spin: 9 }); }
      m.marks.set(c.id, c.hurtT);
    }
  }
  for (const tw of s.towers) {
    const x = wx(tw.x);
    if (tw.alive && tw.hitT !== m.marks.get(-tw.id)) {
      // A tower's shot is felt, more so when it is on you.
      if (m.marks.has(-tw.id) && seen(x)) view.shake(tw.aimKind === 'hero' && tw.side === 1 ? 5 : 2.5);
      m.marks.set(-tw.id, tw.hitT);
    }
    if (!seen(x)) continue;
    drawTower(sc, tw, s, t, m, lights);
    if (tw.alive) bars.push(x, 5.7, TOWER_Z, 132, 16, tw.hp / tw.max, TEAM[tw.side].main);
    if (tw.alive && tw.hurtT !== m.marks.get(tw.id)) {
      // Each hit knocks a stone or two out of the wall.
      if (m.marks.has(tw.id) && t - m.chipAt > 0.12) { m.chipAt = t; fx.burst(x + (Math.random() - 0.5), 0.8 + Math.random() * 2.4, TOWER_Z + 0.9, 2, { kind: 'chunk', speed: 2.5, up: 1.5, grav: 18, floor: 0.04, life: 1.8, size: 0.14, colors: STONE, spin: 9, dir: [0, 0.3, 1], spread: 0.8 }); }
      m.marks.set(tw.id, tw.hurtT);
    }
  }

  // The soldiers. One that was here a moment ago and is gone has fallen:
  // it is thrown back as a loose body, away from the side that killed it.
  for (const u of s.soldiers) {
    if (!u.alive) continue;
    const [px, pz] = placeOf(u), k = SOLDIER_SIZE[u.type], was = m.seen.get(u.id) || {};
    was.at = t; was.side = u.side; was.type = u.type;
    was.j = seen(px) ? drawSoldier(sc, u, s, t) : null;
    m.seen.set(u.id, was);
    if (was.j && u.hp < u.max) bars.push(px, 1.9 * k + 0.25, pz, u.type === 2 ? 62 : 40, 6, u.hp / u.max, TEAM[u.side].main);
  }
  for (const [id, q] of m.seen) {
    if (q.at === t) continue;
    m.seen.delete(id);
    if (!q.j || t - q.at > 0.25) continue;
    const d = dirOf(q.side), heavy = q.type === 2 ? 0.6 : 1;
    m.rags.push({ rag: new Ragdoll(q.j, [-d * (2.5 + Math.random() * 3.5) * heavy, (2.5 + Math.random() * 3) * heavy, (Math.random() - 0.5) * 3.5], { spin: d * (1 + Math.random() * 3), kick: 1 }), side: q.side, type: q.type, at: t, end: 0 });
  }
  // At most eight lie on the road at once. The oldest goes first.
  while (m.rags.length > 8) m.rags.shift();
  for (const q of m.rags) {
    q.rag.step(dt, floorAt);
    if (!q.end && (t - q.at > 3 || q.rag.still > 0.5)) q.end = t;
    const j = q.rag.joints(), sink = q.end ? (t - q.end) / 0.6 : 0;
    // It sinks into the road at the end, so it does not blink out.
    if (sink > 0) for (const n in j) if (n !== 'k') j[n][1] -= sink * 0.4 * j.k;
    if (seen(j.hip[0]) && sink < 1) trooper(sc, j, TEAM[q.side].main, TEAM[q.side], q.type);
  }
  m.rags = m.rags.filter(q => !q.end || t - q.end < 0.6);

  // The two heroes: on their feet, or down as a loose body with a shade at home.
  for (const h of s.heroes) {
    const w = m.hero[h.side];
    if (h.alive) { w.rag = null; drawHero(sc, h, s, t, dt, w, lights); continue; }
    if (w.rag) {
      w.rag.rag.step(dt, floorAt);
      skin(sc, w.rag.rag.joints(), LOOKS[h.side][h.type]);
    }
    if (s.won < 0) drawShade(sc, h, s, t);
  }

  // The streak a dash leaves behind.
  m.trails = m.trails.filter(q => t - q.at < 0.35);
  for (const q of m.trails) {
    const k = 1 - (t - q.at) / 0.35, a = wx(q.x0), b = wx(q.x1), z = rowZ(0.4);
    sc.streak(a, 1.75, z, b, 1.75, z, 0.1 * k, TEAM[q.side].lite, k * 0.7).streak(a, 1.1, z, b, 1.1, z, 0.3 * k, TEAM[q.side].main, k * 0.7).streak(a, 0.45, z, b, 0.45, z, 0.1 * k, TEAM[q.side].lite, k * 0.7);
  }
  // What flies: sling stones, and a hero's own shots.
  for (const u of s.soldiers) {
    const since = s.t - u.hitT;
    if (u.type !== 1 || !u.alive || since >= 0.2) continue;
    const k = since / 0.2, [px, pz] = placeOf(u), [ax, ay, az] = aimAt(u);
    if (seen(px)) sc.ball(lerp(px, ax, k), lerp(0.9, ay, k) + Math.sin(k * Math.PI) * 0.7, lerp(pz, az, k), 0.07, TEAM[u.side].lite, 2);
  }
  for (const h of s.heroes) {
    const since = s.t - h.hitT, from = m.hero[h.side].tip, team = TEAM[h.side];
    if (!h.alive || h.type === 1 || since >= 0.2 || !from) continue;
    const k = since / 0.2, to = aimAt(h), at = mix3(from, to, k), tail = mix3(from, to, Math.max(0, k - 0.3));
    if (h.type === 0) {
      sc.streak(tail[0], tail[1], tail[2], at[0], at[1], at[2], 0.12, team.main, 0.9).ball(at[0], at[1], at[2], 0.1, '#ffffff', 3).glow(at[0], at[1], at[2], 0.7, team.glow, 0.9);
    } else {
      sc.streak(tail[0], tail[1], tail[2], at[0], at[1], at[2], 0.035, '#f6f1e2', 0.9);
    }
  }
  for (const q of s.shots) {
    const team = TEAM[q.side], d = dirOf(q.side), x = wx(q.x), y = 1.2, z = rowZ(0.4), tail = Math.min(4.2, Math.abs(q.x - q.from) * M);
    if (q.hero === 2) {
      // The archer's volley: three arrows side by side.
      for (const dz of [-0.6, 0, 0.6]) {
        sc.streak(x - d * tail * 0.6, y, z + dz, x, y, z + dz, 0.035, '#ffffff', 0.35);
        sc.rod(x - d * 1.3, y, z + dz, x, y, z + dz, 0.025, '#f6f1e2').cone(x, y, z + dz, x + d * 0.35, y, z + dz, 0.08, team.lite, 1);
      }
    } else {
      // The mage's bolt: a ball of light with a long tail.
      sc.streak(x - d * tail, y, z, x, y, z, 0.3, team.main, 0.55).streak(x - d * tail * 0.5, y, z, x, y, z, 0.14, team.lite, 0.9);
      sc.ball(x, y, z, 0.24, team.lite, 3.5).glow(x, y, z, 1.8, team.glow, 1);
      lights.push({ pri: 7, x, y, z, color: team.glow, reach: 6, power: 3 });
    }
  }
  // A spell on its way down: the meteor, the knight's quake, the arrows.
  for (const z of s.zones) {
    const team = TEAM[z.side], d = dirOf(z.side), x = wx(z.x), r = z.r * M;
    if (z.name === 'Meteor') {
      const k = clamp((s.t - z.born) / (z.at - z.born), 0, 1), drop = 1 - k ** 1.6, px = x - d * 8 * drop, py = 0.5 + 12 * drop, pz = -2 * drop;
      sc.streak(px - d * 3.6, py + 5.6, pz - 0.9, px, py, pz, 0.7, '#ff8a4d', 0.5).streak(px - d * 1.7, py + 2.7, pz - 0.4, px, py, pz, 0.4, '#ffd27a', 0.9);
      sc.ball(px, py, pz, 0.62, '#ffb35c', 4).glow(px, py, pz, 3.4, '#ff9a4d', 1);
      lights.push({ pri: 12, x: px, y: py, z: pz, color: '#ff9a4d', reach: 14, power: 3.5 });
      if (Math.random() < 0.7) fx.add({ kind: 'streak', x: px, y: py, z: pz, vx: (Math.random() - 0.5) * 3, vy: Math.random() * 2, vz: (Math.random() - 0.5) * 3, grav: 6, life: 0.5, size: 0.16, color: '#ffd27a' });
    } else if (z.name === 'Arrow rain') {
      for (let i = 0; i < 16; i++) {
        const ax = x + (Math.random() * 2 - 1) * r, az = (Math.random() * 2 - 1) * Math.min(LANE_HALF, r), ay = Math.random() * 7.5;
        sc.streak(ax - d * 0.4, ay + 1.6, az, ax, ay, az, 0.03, i % 3 ? '#ffffff' : team.lite, 0.75);
      }
    } else {
      // The quake gathers: a ring that closes on the knight.
      const k = clamp((s.t - z.born) / (z.at - z.born), 0, 1);
      oval(sc, x, 0.08, r * (1.2 - k * 0.9), team.lite, { alpha: k, glow: 1.6 }, 0.94);
    }
  }
  // After the last crystal breaks, the pieces keep flying for a moment.
  if (s.won >= 0 && s.t < s.endAt + 1.5 && Math.random() < 0.6) {
    const c = s.crystals[1 - s.won], team = TEAM[c.side];
    fx.burst(wx(c.x) + (Math.random() - 0.5) * 3, 1 + Math.random() * 4, (Math.random() - 0.5) * 3, 4, { kind: 'glow', speed: 6, life: 0.8, size: 0.2, colors: [team.lite, '#ffffff', team.main], grav: 8 });
  }
  // The four lamps that matter most this frame.
  lights.sort((a, b) => b.pri - a.pri);
  for (let i = 0; i < Math.min(4, lights.length); i++) { const l = lights[i]; sc.light(l.x, l.y, l.z, l.color, l.reach, l.power); }
  fx.draw(sc);

  // The words over the world. Health over each building and each soldier that is hurt.
  for (let i = 0; i < bars.length; i += 7) {
    const [x, y, k, front] = sc.project(bars[i], bars[i + 1], bars[i + 2]);
    if (!front || x < -100 || x > W + 100) continue;
    const size = clamp(k / 66, 0.6, 1.3), w = bars[i + 3] * size, h = bars[i + 4];
    if (h > 8) { health(g, x, y, w, h, bars[i + 5], bars[i + 6]); continue; }
    g.fillStyle = 'rgba(6,7,20,.8)';
    g.fillRect(x - w / 2 - 2, y - 2, w + 4, h + 4);
    g.fillStyle = bars[i + 6];
    g.fillRect(x - w / 2, y, w * clamp(bars[i + 5], 0, 1), h);
  }
  // Behind the title screen and under the result, the scene is left bare.
  if (view.demo || s.over) return;
  // The seconds until their hero is back, over its shade.
  if (!foe.alive && s.won < 0) {
    const [x, y, , front] = sc.project(wx(spot(1, HOME_X)), 2.5, rowZ(foe.row));
    if (front) big(g, String(Math.max(1, Math.ceil(foe.back - s.t))), x, y, 56, TEAM[1].lite);
  }
  // Two heroes toe to toe: their plates slide apart, so both can be read.
  const tops = s.heroes.map(h => sc.project(wx(h.x), 2.3 * HERO_SIZE[h.type], rowZ(h.row)));
  for (const h of s.heroes) {
    if (!h.alive) continue;
    const mine = tops[h.side], other = tops[1 - h.side], close = s.heroes[1 - h.side].alive ? 210 - Math.abs(other[0] - mine[0]) : 0;
    const away = mine[0] < other[0] ? -1 : mine[0] > other[0] ? 1 : h.side === 0 ? -1 : 1;
    if (mine[3]) heroPlate(g, h, mine[0] + (close > 0 ? (away * close) / 2 : 0), mine[1] - 40, view);
  }

  m.floats = m.floats.filter(f => t - f.at < f.life);
  for (const f of m.floats) {
    const k = (t - f.at) / f.life, pop = 1 + (1 - ease.out(clamp(k * 6, 0, 1))) * 0.7, [x, y] = sc.project(f.x, f.y, f.z);
    g.save();
    g.globalAlpha = 1 - ease.in(k);
    g.translate(x, y - k * 60);
    g.scale(pop, pop);
    big(g, f.text, 3, 3, f.size, 'rgba(6,7,20,.8)');
    big(g, f.text, 0, 0, f.size, f.color);
    g.restore();
  }
  // A spell that has just come back flashes once.
  for (let i = 0; i < 3; i++) {
    const ready = me.cd[i] <= 0 && me.alive;
    if (ready && !m.ready[i]) m.readyAt[i] = t;
    m.ready[i] = ready;
  }
  hud(g, s, view, m);
  laneMap(g, s, cx / M + W / 2, (12.2 * zoom) / M);
  // The call: Tower down, Enemy slain, Big wave.
  const calling = s.call && s.t - s.call.at < 1.9;
  if (calling) {
    const k = (s.t - s.call.at) / 1.9, pop = ease.back(clamp(k * 6, 0, 1)), text = s.call.text.toUpperCase();
    g.save();
    g.globalAlpha = k > 0.8 ? (1 - k) / 0.2 : 1;
    g.translate(W / 2, 270);
    g.scale(pop, pop);
    const wide = Math.max(380, text.length * 50 + 130);
    rr(g, -wide / 2, -66, wide, 132, 66);
    g.fillStyle = s.call.tone === 'good' ? TEAM[0].main : s.call.tone === 'bad' ? TEAM[1].dark : 'rgba(255,255,255,.95)';
    g.fill();
    big(g, text, 0, 6, 86, s.call.tone === 'bad' ? '#fff' : '#06121a');
    g.restore();
  } else if (!me.alive && s.won < 0) {
    rr(g, W / 2 - 230, 210, 460, 120, 60);
    g.fillStyle = PANEL;
    g.fill();
    big(g, `BACK IN ${Math.max(1, Math.ceil(me.back - s.t))}`, W / 2, 276, 78, '#fff');
  }
  if (s.t < 9 && s.won < 0) {
    rr(g, W / 2 - 250, 822, 500, 54, 27);
    g.fillStyle = 'rgba(7,9,22,.6)';
    g.fill();
    label(g, 'Push with your soldiers', W / 2, 850, 32, 'rgba(255,255,255,.94)', 'center', 600);
  }
}

const round = n => +n.toFixed(2);
export const peek = s => ({
  t: round(s.t), wave: s.wave,
  heroes: s.heroes.map(h => ({ hero: HEROES[h.type].name, hp: round(h.hp), max: h.max, level: h.level, x: round(h.x), stance: STANCES[h.stance], alive: h.alive, ready: h.cd.map(c => c <= 0), gold: Math.floor(h.gold) })),
  towers: [0, 1].map(side => [round(s.towers[side * 2].hp), round(s.towers[side * 2 + 1].hp)]),
  crystals: s.crystals.map(c => round(c.hp)),
  soldiers: [0, 1].map(side => s.soldiers.filter(m => m.side === side && m.alive).length),
  kills: [...s.kills], over: s.over,
});

export default {
  id: 'rift',
  name: 'Rift',
  tagline: 'Push with your soldiers',
  options: [
    { key: 'hero', label: 'Hero', values: HEROES.map(h => h.name), start: 0 },
    { key: 'level', label: 'CPU', values: LEVELS.map(l => l.name), start: 1 },
  ],
  create, step, draw,
  bot: makeBot(0.7),
  peek,
};
