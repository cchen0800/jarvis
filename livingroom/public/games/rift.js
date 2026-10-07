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
import { W, H, TAU, clamp, lerp, ease, approach, rnd, emit, sky, glow, shadow, disc, poly, line, rr, label, big, bar, keycap } from './kit.js';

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
// The lane runs across the board at this height. A unit's row moves it up or
// down the path a little, and makes it a little bigger or smaller.
const LANE_Y = 706, ROW = 54;
const rowY = row => LANE_Y + row * ROW;
const rowK = row => 1 + row * 0.06;
// Teal is yours, crimson is theirs. Nothing else on the board uses these two.
const TEAM = [
  { main: '#22dcc0', lite: '#b4fff2', dark: '#0e8f86', deep: '#0a4f55', glow: '#3dffe0' },
  { main: '#ff4b6c', lite: '#ffc4cf', dark: '#b01f48', deep: '#5c1030', glow: '#ff5a7a' },
];
const INK = 'rgba(8,9,24,.85)', SKIN = '#f3d3b4', STEEL = '#d5dcee', GOLD = '#ffd166';
// How far above the ground a shot lands on each kind of target.
const TALL = { soldier: 26, hero: 84, tower: 150, crystal: 120 };
const mem = new WeakMap();
let backdrop = null;

function pine(g, x, base, tall, wide, color) {
  g.fillStyle = color;
  g.beginPath();
  for (let i = 0; i < 3; i++) {
    const top = base - tall + i * tall * 0.22, bottom = base - tall * (0.52 - i * 0.2), half = wide * (0.45 + i * 0.27);
    g.moveTo(x, top);
    g.lineTo(x + half, bottom);
    g.lineTo(x - half, bottom);
    g.closePath();
  }
  g.rect(x - wide * 0.07, base - tall * 0.14, wide * 0.14, tall * 0.14);
  g.fill();
}
function ridge(g, base, tall, color, dice, pace = 48) {
  g.fillStyle = color;
  g.beginPath();
  g.moveTo(0, H);
  let y = base - tall * rnd(dice);
  for (let x = 0; x <= W + pace; x += pace) {
    y = clamp(y + (rnd(dice) - 0.5) * tall * 0.55, base - tall, base);
    g.lineTo(x, y);
  }
  g.lineTo(W, H);
  g.closePath();
  g.fill();
}
function haze(g, y0, y1, color) {
  const fill = g.createLinearGradient(0, y0, 0, y1);
  fill.addColorStop(0, 'rgba(0,0,0,0)');
  fill.addColorStop(0.55, color);
  fill.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = fill;
  g.fillRect(0, y0, W, y1 - y0);
}
// The forest at dusk, painted once: sky, hills, three rows of trees with
// mist between them, the path, and dark leaves close to the camera.
function paintBackdrop(doc) {
  const c = doc.createElement('canvas');
  c.width = W;
  c.height = H;
  const g = c.getContext('2d'), dice = { seed: 4242 }, r = () => rnd(dice);
  sky(g, [[0, '#0b0a2c'], [0.28, '#1d1756'], [0.58, '#532a78'], [0.8, '#b24c74'], [0.93, '#ee8a5e'], [1, '#ffc27a']], 0, 610);
  for (let i = 0; i < 150; i++) {
    const y = r() * 340;
    g.fillStyle = `rgba(255,255,255,${(0.2 + r() * 0.6) * (1 - y / 360)})`;
    g.fillRect(r() * W, y, 2 + r() * 2, 2 + r() * 2);
  }
  // The last of the sun, low behind the trees.
  g.globalCompositeOperation = 'lighter';
  glow(g, W / 2, 590, 760, '#ff9d5c', 0.6);
  glow(g, W / 2, 590, 300, '#ffe6b0', 0.8);
  g.globalCompositeOperation = 'source-over';
  ridge(g, 520, 150, '#40296e', dice, 64);
  ridge(g, 560, 90, '#35245f', dice, 40);
  for (let i = 0; i < 70; i++) pine(g, r() * W, 598 + r() * 8, 70 + r() * 80, 44 + r() * 26, '#2c2259');
  haze(g, 470, 620, 'rgba(255,170,150,.22)');
  for (let i = 0; i < 40; i++) pine(g, r() * W, 622 + r() * 8, 150 + r() * 110, 80 + r() * 40, '#1f1a4b');
  haze(g, 520, 650, 'rgba(190,150,255,.16)');
  // The nearest row leaves a gap in the middle, so the low sun shows through.
  for (let i = 0; i < 22; i++) {
    const x = r() * W, mid = Math.abs(x - W / 2) < 230;
    pine(g, x, 640 + r() * 6, (mid ? 150 : 250) + r() * 130, 120 + r() * 50, '#14133a');
  }
  haze(g, 500, 640, 'rgba(120,100,220,.2)');
  // The forest floor, and the path through it.
  const floor = g.createLinearGradient(0, 600, 0, H);
  floor.addColorStop(0, '#1a2c4a');
  floor.addColorStop(0.3, '#12233a');
  floor.addColorStop(1, '#070c18');
  g.fillStyle = floor;
  g.fillRect(0, 606, W, H - 606);
  const path = g.createLinearGradient(0, 606, 0, 806);
  path.addColorStop(0, '#75619c');
  path.addColorStop(0.5, '#5a4a85');
  path.addColorStop(1, '#3d3162');
  g.fillStyle = path;
  g.beginPath();
  g.moveTo(0, 620);
  for (let x = 0; x <= W; x += 60) g.lineTo(x, 614 + Math.sin(x * 0.011) * 5 + r() * 5);
  g.lineTo(W, 800);
  for (let x = W; x >= 0; x -= 60) g.lineTo(x, 796 + Math.sin(x * 0.008) * 7 + r() * 6);
  g.closePath();
  g.fill();
  for (let i = 0; i < 300; i++) {
    const x = r() * W, y = 626 + r() * 160;
    g.fillStyle = r() < 0.5 ? 'rgba(255,235,255,.07)' : 'rgba(10,8,40,.14)';
    g.beginPath();
    g.ellipse(x, y, 8 + r() * 26, 3 + r() * 5, 0, 0, TAU);
    g.fill();
  }
  // Warm light down the middle of the path, and each base lit in its colour.
  g.globalCompositeOperation = 'lighter';
  g.save();
  g.translate(W / 2, 690);
  g.scale(1, 0.24);
  glow(g, 0, 0, 800, '#ff9d5c', 0.34);
  g.restore();
  for (const side of [0, 1]) {
    g.save();
    g.translate(spot(side, 150), 706);
    g.scale(1, 0.34);
    glow(g, 0, 0, 520, TEAM[side].glow, 0.36);
    g.restore();
  }
  g.globalCompositeOperation = 'source-over';
  // Grass along both edges of the path.
  for (let i = 0; i < 260; i++) {
    const top = r() < 0.5, x = r() * W, y = top ? 612 + r() * 8 : 800 + r() * 12, tall = 10 + r() * 16;
    poly(g, [[x - 5, y], [x + 5, y], [x + (r() - 0.5) * 8, y - tall]], top ? '#274668' : r() < 0.5 ? '#1b3a55' : '#10263d');
  }
  // A stone floor under each crystal.
  for (const side of [0, 1]) {
    const x = spot(side, CRYSTAL_X);
    g.fillStyle = '#272c55';
    g.beginPath();
    g.ellipse(x, 668, 132, 34, 0, 0, TAU);
    g.fill();
    g.fillStyle = '#343a6e';
    g.beginPath();
    g.ellipse(x, 660, 116, 28, 0, 0, TAU);
    g.fill();
  }
  // Close to the camera: two trunks that frame the lane, and low bushes.
  const near = '#05070f';
  for (const side of [0, 1]) {
    const x = side === 0 ? 0 : W, d = side === 0 ? 1 : -1;
    poly(g, [[x, 0], [x + d * 44, 0], [x + d * 30, 430], [x + d * 40, 700], [x + d * 84, H], [x, H]], near);
    poly(g, [[x + d * 30, 300], [x + d * 96, 196], [x + d * 104, 208], [x + d * 34, 350]], near);
    // Leaves hang over the top corner, thick at the trunk and thin toward the middle.
    for (let i = 0; i < 26; i++) {
      const out = r() * 420, drop = (1 - out / 420) * 150;
      disc(g, x + d * out, r() * drop - 24, 34 + r() * 40, near);
    }
    for (let i = 0; i < 10; i++) {
      const lx = x + d * (60 + r() * 330), ly = 20 + (1 - (lx - x) * d / 420) * 150 + r() * 30;
      poly(g, [[lx - 13, ly - 20], [lx + 13, ly - 20], [lx + (r() - 0.5) * 14, ly + 34]], near);
    }
  }
  for (let x = -40; x < W + 80; x += 70) disc(g, x + r() * 30, 890 + r() * 40, 64 + r() * 50, near);
  g.fillStyle = near;
  g.fillRect(0, 930, W, H - 930);
  for (let i = 0; i < 46; i++) {
    const x = r() * W, y = 852 + r() * 20, lean = (r() - 0.5) * 40;
    poly(g, [[x - 9, y + 40], [x + 9, y + 40], [x + lean, y - 20 - r() * 34]], near);
  }
  const edge = g.createRadialGradient(W / 2, 600, 560, W / 2, 600, 1240);
  edge.addColorStop(0, 'rgba(0,0,0,0)');
  edge.addColorStop(1, 'rgba(3,4,14,.62)');
  g.fillStyle = edge;
  g.fillRect(0, 0, W, H);
  return c;
}

// A health bar with a dark rim, so it reads over any background.
function health(g, x, y, w, h, share, color) {
  rr(g, x - w / 2 - 3, y - 3, w + 6, h + 6, (h + 6) / 2);
  g.fillStyle = 'rgba(6,7,20,.82)';
  g.fill();
  bar(g, x - w / 2, y, w, h, share, color, 'rgba(255,255,255,.14)');
}
function outline(g, width = 4) {
  g.strokeStyle = INK;
  g.lineWidth = width;
  g.lineJoin = 'round';
  g.stroke();
}

function drawTower(g, tw, s, t, bloom) {
  const team = TEAM[tw.side], x = tw.x, y = rowY(tw.row), d = dirOf(tw.side);
  shadow(g, x, y + 6, 78, 17, 0.42);
  if (!tw.alive) {
    // What is left of it: a stump and a few stones.
    poly(g, [[x - 54, y + 8], [x + 54, y + 8], [x + 40, y - 34], [x + 14, y - 52], [x - 8, y - 30], [x - 38, y - 44]], '#2c2f55');
    poly(g, [[x - 54, y + 8], [x - 8, y + 8], [x - 8, y - 30], [x - 38, y - 44]], '#232647');
    disc(g, x + 66, y + 4, 13, '#2c2f55');
    disc(g, x - 70, y + 8, 10, '#232647');
    return;
  }
  const hit = s.t - tw.hurtT < 0.08;
  poly(g, [[x - 56, y + 8], [x + 56, y + 8], [x + 40, y - 46], [x - 40, y - 46]], '#3c4070');
  g.fillStyle = hit ? '#b9bfe6' : '#5b6193';
  g.fillRect(x - 31, y - 204, 62, 160);
  // The side that faces away from the low sun is darker.
  g.fillStyle = 'rgba(16,16,48,.34)';
  g.fillRect(d > 0 ? x - 31 : x + 9, y - 204, 22, 160);
  for (let i = 0; i < 4; i++) g.fillRect(x - 31, y - 82 - i * 36, 62, 3);
  poly(g, [[x - 46, y - 200], [x + 46, y - 200], [x + 38, y - 226], [x - 38, y - 226]], '#6f76aa');
  g.fillStyle = '#6f76aa';
  for (const k of [-1, 0, 1]) g.fillRect(x + k * 28 - 9, y - 242, 18, 18);
  poly(g, [[x - 17, y - 190], [x + 17, y - 190], [x + 17, y - 108], [x, y - 126], [x - 17, y - 108]], team.main);
  poly(g, [[x - 17, y - 190], [x + 17, y - 190], [x + 17, y - 176], [x - 17, y - 176]], team.dark);
  disc(g, x, y - 152, 8, team.lite);
  // The stone that shoots, afloat over the top.
  const fired = clamp(1 - (s.t - tw.hitT) / 0.3, 0, 1), oy = y - 280 + Math.sin(t * 2 + x) * 4;
  poly(g, [[x, oy - 28], [x + 18, oy], [x, oy + 28], [x - 18, oy]], team.main);
  poly(g, [[x, oy - 28], [x + 18, oy], [x, oy + 6], [x - 5, oy - 4]], team.lite);
  bloom.push(x, oy, 64 + fired * 70, team.glow, 0.55 + fired * 0.45);
  health(g, x, y - 346, 132, 16, tw.hp / tw.max, team.main);
}
function drawCrystal(g, c, s, t, bloom) {
  const team = TEAM[c.side], x = c.x, y = 656;
  if (!c.alive) {
    for (const [dx, tall] of [[-34, 30], [-6, 52], [26, 24], [48, 12]]) poly(g, [[x + dx - 14, y], [x + dx + 14, y], [x + dx + 4, y - tall]], team.dark);
    return;
  }
  const hit = s.t - c.hurtT < 0.08, cy = y - 126 + Math.sin(t * 1.6 + c.side * 2) * 7;
  shadow(g, x, y + 2, 60, 12, 0.4);
  poly(g, [[x, cy - 98], [x + 46, cy - 40], [x + 46, cy + 36], [x, cy + 94], [x - 46, cy + 36], [x - 46, cy - 40]], hit ? '#ffffff' : team.main);
  poly(g, [[x, cy - 98], [x - 46, cy - 40], [x - 46, cy + 36], [x, cy + 94], [x - 12, cy]], team.dark);
  poly(g, [[x, cy - 98], [x + 46, cy - 40], [x + 10, cy - 20]], team.lite);
  poly(g, [[x + 10, cy - 20], [x + 46, cy - 40], [x + 46, cy + 36], [x + 14, cy + 30]], 'rgba(255,255,255,.2)');
  // Three splinters turn around it.
  for (let i = 0; i < 3; i++) {
    const a = t * 0.9 + i * (TAU / 3) + c.side, sx = x + Math.cos(a) * 78, sy = cy + Math.sin(a) * 22 + 10;
    poly(g, [[sx, sy - 13], [sx + 7, sy], [sx, sy + 13], [sx - 7, sy]], Math.sin(a) > 0 ? team.lite : team.dark);
  }
  bloom.push(x, cy, 190 + Math.sin(t * 2.2 + c.side) * 16, team.glow, 0.62);
  health(g, x, y - 264, 176, 18, c.hp / c.max, team.main);
}

// A soldier: a round body in its side's colour, two eyes, and what it carries.
function drawSoldier(g, m, s, t) {
  const team = TEAM[m.side], d = dirOf(m.side), k = rowK(m.row), r = [22, 19, 34][m.type] * k;
  const since = s.t - m.hitT, lunge = since < 0.2 ? Math.sin((since / 0.2) * Math.PI) : 0;
  const ground = rowY(m.row), hop = m.moving ? Math.abs(Math.sin(t * 9 + m.id * 1.7)) * 6 : 0;
  // Each one stands a little off its true place, so a crowd is a crowd and not a pile.
  const base = m.x + (((m.id * 37) % 7) - 3) * 6;
  const x = base + (m.type === 1 ? -d * lunge * 5 : d * lunge * 13), y = ground - hop;
  shadow(g, base, ground + 3, r * 1.1, r * 0.32, 0.34);
  g.fillStyle = s.t - m.hurtT < 0.07 ? '#ffffff' : m.stun > 0 ? team.lite : team.main;
  g.beginPath();
  g.moveTo(x - r, y - r * 0.2);
  g.lineTo(x - r, y - r * 0.9);
  g.arc(x, y - r * 0.9, r, Math.PI, 0);
  g.lineTo(x + r, y - r * 0.2);
  g.quadraticCurveTo(x + r, y, x + r * 0.7, y);
  g.lineTo(x - r * 0.7, y);
  g.quadraticCurveTo(x - r, y, x - r, y - r * 0.2);
  g.closePath();
  g.fill();
  outline(g, 3);
  g.fillStyle = team.dark;
  g.fillRect(x - r * 0.72, y - r * 0.34, r * 1.44, r * 0.2);
  const ex = x + d * r * 0.38, ey = y - r * 1.08;
  disc(g, ex - r * 0.24, ey, r * 0.22, '#fff');
  disc(g, ex + r * 0.24, ey, r * 0.22, '#fff');
  disc(g, ex - r * 0.24 + d * r * 0.07, ey, r * 0.1, '#10122a');
  disc(g, ex + r * 0.24 + d * r * 0.07, ey, r * 0.1, '#10122a');
  const hx = x + d * r * 0.95, hy = y - r * 0.75;
  if (m.type === 1) {
    // The sling: a pointed hat, and a stone that glows in its hand.
    poly(g, [[x - r * 0.85, y - r * 1.62], [x + r * 0.85, y - r * 1.62], [x - d * r * 0.25, y - r * 2.8]], team.deep);
    disc(g, hx + d * 4, hy - r * 0.3, r * 0.34, team.lite);
  } else {
    // A blade (or the brute's club) that comes down on each hit.
    const a = lerp(-1.15, 0.35, lunge), len = r * (m.type === 2 ? 1.7 : 1.5);
    if (m.type === 2) {
      poly(g, [[x - r * 0.8, y - r * 1.5], [x - r * 0.4, y - r * 1.75], [x - r * 1.05, y - r * 2.3]], '#f4f0e6');
      poly(g, [[x + r * 0.8, y - r * 1.5], [x + r * 0.4, y - r * 1.75], [x + r * 1.05, y - r * 2.3]], '#f4f0e6');
    } else poly(g, [[x - r * 0.3, y - r * 1.85], [x + r * 0.3, y - r * 1.85], [x - d * r * 0.1, y - r * 2.35]], team.lite);
    line(g, hx, hy, hx + d * Math.cos(a) * len, hy + Math.sin(a) * len, m.type === 2 ? '#c79a62' : '#f1f5ff', m.type === 2 ? 11 : 6);
  }
  if (m.hp < m.max) {
    const w = r * 2;
    g.fillStyle = 'rgba(6,7,20,.8)';
    g.fillRect(x - w / 2 - 2, y - r * 2.9 - 2, w + 4, 10);
    g.fillStyle = team.main;
    g.fillRect(x - w / 2, y - r * 2.9, w * clamp(m.hp / m.max, 0, 1), 6);
  }
}

// The three heroes, each drawn facing right and about 170 pixels tall. The
// big shapes wear the side's colour, so the side reads before the hero does.
const FIGURES = [
  function mage(g, team, a) {
    g.translate(0, -8 + Math.sin(a.t * 2.4) * 4);
    g.fillStyle = a.flash ? '#fff' : team.main;
    g.beginPath();
    g.moveTo(-38, 8);
    g.lineTo(38, 8);
    g.lineTo(22, -86);
    g.lineTo(-22, -86);
    g.closePath();
    g.fill();
    outline(g);
    poly(g, [[-38, 8], [-12, 8], [-12, -86], [-22, -86]], team.dark);
    g.fillStyle = team.lite;
    g.fillRect(-36, -2, 72, 8);
    g.fillStyle = GOLD;
    g.fillRect(-24, -64, 48, 8);
    // The staff tips forward on a cast or a hit.
    const lean = (1 - a.atk) * 0.35 + (1 - a.cast) * 0.5;
    g.save();
    g.translate(40, -60);
    g.rotate(lean);
    line(g, 0, 64, 6, -92, '#b98b5a', 7);
    disc(g, 7, -104, 15, team.lite);
    disc(g, 7, -104, 7, '#fff');
    g.restore();
    line(g, 10, -76, 40, -70, team.main, 14);
    disc(g, 0, -106, 26, SKIN);
    disc(g, 12, -108, 4, '#1a1630');
    g.fillStyle = team.deep;
    g.beginPath();
    g.ellipse(0, -124, 46, 10, 0, 0, TAU);
    g.fill();
    poly(g, [[-29, -126], [29, -126], [-10, -200]], team.deep);
    poly(g, [[-27, -128], [27, -128], [22, -141], [-23, -141]], team.lite);
  },
  function knight(g, team, a) {
    const step = a.walk * 7;
    g.fillStyle = '#272b49';
    g.fillRect(-19, -42 + Math.max(0, step), 15, 42 - Math.max(0, step));
    g.fillRect(5, -42 + Math.max(0, -step), 15, 42 - Math.max(0, -step));
    // The sword arm: back and high at rest, forward and down on a hit.
    g.save();
    g.translate(-16, -92);
    g.rotate(lerp(1.9, -0.45, ease.out(a.atk)));
    g.fillStyle = '#f1f5ff';
    g.fillRect(-5, -104, 10, 104);
    g.fillStyle = GOLD;
    g.fillRect(-16, -8, 32, 8);
    g.restore();
    rr(g, -31, -112, 62, 78, 15);
    g.fillStyle = a.flash ? '#fff' : STEEL;
    g.fill();
    outline(g);
    poly(g, [[-14, -110], [14, -110], [16, -36], [-16, -36]], team.main);
    g.fillStyle = '#8d6b3f';
    g.fillRect(-31, -56, 62, 8);
    rr(g, -24, -158, 48, 50, 17);
    g.fillStyle = a.flash ? '#fff' : '#e4e9f6';
    g.fill();
    outline(g);
    g.fillStyle = '#1a1630';
    g.fillRect(-2, -138, 27, 9);
    poly(g, [[-8, -158], [6, -158], [-16, -196], [-34, -170]], team.main);
    rr(g, 12, -110, 44, 68, 13);
    g.fillStyle = team.main;
    g.fill();
    outline(g);
    g.fillStyle = team.lite;
    g.fillRect(30, -102, 8, 52);
    g.fillRect(19, -84, 30, 8);
  },
  function archer(g, team, a) {
    const step = a.walk * 9;
    line(g, -7, -46, -11 - step, 0, '#272b49', 12);
    line(g, 7, -46, 11 + step, 0, '#272b49', 12);
    poly(g, [[-12, -112], [10, -112], [-4, -32], [-50, -20 + step], [-34, -72]], a.flash ? '#fff' : team.main);
    poly(g, [[-12, -112], [-34, -72], [-50, -20 + step], [-30, -44]], team.dark);
    g.fillStyle = '#4b4468';
    g.beginPath();
    g.moveTo(-16, -44);
    g.lineTo(16, -44);
    g.lineTo(13, -106);
    g.lineTo(-13, -106);
    g.closePath();
    g.fill();
    outline(g);
    g.fillStyle = GOLD;
    g.fillRect(-16, -58, 32, 7);
    disc(g, 0, -124, 23, SKIN);
    disc(g, 10, -126, 4, '#1a1630');
    poly(g, [[-27, -116], [-24, -146], [0, -154], [22, -144], [12, -136], [-8, -130], [-13, -106]], team.main);
    poly(g, [[-27, -116], [-24, -146], [-40, -122]], team.dark);
    // The bow, and an arrow on the string until it is loosed.
    const drawn = a.atk >= 1 ? 1 : a.atk * 0.4;
    g.strokeStyle = '#e3bb80';
    g.lineWidth = 7;
    g.lineCap = 'round';
    g.beginPath();
    g.arc(22, -86, 54, -1.15, 1.15);
    g.stroke();
    const sx = 22 + Math.cos(1.15) * 54, top = -86 - Math.sin(1.15) * 54, bottom = -86 + Math.sin(1.15) * 54, pull = sx - drawn * 26;
    g.strokeStyle = 'rgba(255,255,255,.8)';
    g.lineWidth = 2;
    g.beginPath();
    g.moveTo(sx, top);
    g.lineTo(pull, -86);
    g.lineTo(sx, bottom);
    g.stroke();
    if (a.atk >= 1) {
      line(g, pull, -86, 86, -86, '#f6f1e2', 4);
      poly(g, [[98, -86], [84, -93], [84, -79]], team.lite);
    }
    line(g, 6, -98, pull, -86, SKIN, 9);
  },
];
const FIGURE_SCALE = [0.9, 0.96, 1.1];
function drawHero(g, h, s, t, bloom, ghost = 0) {
  const team = TEAM[h.side], d = dirOf(h.side), k = rowK(h.row) * FIGURE_SCALE[h.type], y = rowY(h.row);
  const x = ghost ? spot(h.side, HOME_X) : h.x;
  const a = { t, walk: h.moving && !ghost ? Math.sin(t * 12) : 0, atk: clamp((s.t - h.hitT) / 0.28, 0, 1), cast: clamp((s.t - h.castT) / 0.45, 0, 1), flash: !ghost && s.t - h.hurtT < 0.08 };
  if (ghost) g.globalAlpha = ghost;
  else {
    // A ring on the ground in the side's colour: yours is the bright one.
    shadow(g, x, y + 4, 54, 15, 0.4);
    g.strokeStyle = team.main;
    g.lineWidth = h.side === 0 ? 6 : 4;
    g.beginPath();
    g.ellipse(x, y + 4, 58, 16, 0, 0, TAU);
    g.stroke();
  }
  g.save();
  g.translate(x, y - (a.walk ? Math.abs(a.walk) * 4 : 0));
  g.scale(d * k, k);
  FIGURES[h.type](g, team, a);
  g.restore();
  g.globalAlpha = 1;
  if (ghost) return;
  if (h.type === 0) bloom.push(x + d * 44 * k, y - 172 * k, 40 + (1 - a.cast) * 50, team.glow, 0.7);
  if (h.shield > 0) {
    g.fillStyle = 'rgba(255,255,255,.14)';
    g.strokeStyle = 'rgba(255,255,255,.85)';
    g.lineWidth = 5;
    g.beginPath();
    g.ellipse(x, y - 86, 78, 104, 0, 0, TAU);
    g.fill();
    g.stroke();
  }
  if (h.stun > 0) for (let i = 0; i < 3; i++) disc(g, x + Math.cos(t * 7 + i * 2.1) * 34, y - 184 + Math.sin(t * 7 + i * 2.1) * 9, 7, GOLD);
}
// Health, level and (for yours) the stance, over a hero's head.
function heroPlate(g, h, s, view) {
  // Two heroes toe to toe: their plates slide apart, so both can be read.
  const foe = s.heroes[1 - h.side], close = foe.alive ? 210 - Math.abs(foe.x - h.x) : 0;
  const away = h.x < foe.x ? -1 : h.x > foe.x ? 1 : h.side === 0 ? -1 : 1;
  const team = TEAM[h.side], x = h.x + (close > 0 ? (away * close) / 2 : 0), y = rowY(h.row) - 232;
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

export function draw(g, s, view) {
  backdrop ??= paintBackdrop(g.canvas.ownerDocument);
  let m = mem.get(s);
  if (!m) mem.set(s, (m = { floats: [], flashes: [], trails: [], ready: [true, true, false], readyAt: [-9, -9, -9], bloom: [] }));
  const t = view.t, fx = view.fx, me = s.heroes[0], bloom = m.bloom;
  bloom.length = 0;
  g.drawImage(backdrop, 0, 0);

  // What just happened, as sparks, rings and numbers.
  for (const e of view.events) {
    const team = TEAM[e.side ?? 0];
    if (e.type === 'fall') {
      const y = rowY(e.row) - 22;
      fx.burst(e.x, y, e.unit === 2 ? 14 : 7, { speed: 260, life: 0.5, size: e.unit === 2 ? 13 : 9, colors: [team.main, team.lite, team.dark], grav: 700, drag: 1.5 });
      if (e.sfx) fx.add({ x: e.x, y: y - 20, vy: -190, life: 0.7, size: 16, color: GOLD, grav: 260, shrink: false });
    } else if (e.type === 'spark') {
      fx.burst(e.x, rowY(e.row) - 40, 6, { speed: 320, life: 0.3, size: 8, colors: ['#fff', team.lite], drag: 3 });
    } else if (e.type === 'zap') {
      fx.burst(e.x, rowY(0.4) - 90, 10, { speed: 380, life: 0.3, size: 8, colors: ['#fff', TEAM[1 - e.side].lite], shape: 'streak', drag: 3 });
      if (e.side === 0) view.shake(6);
    } else if (e.type === 'cast') {
      const y = rowY(0.4) - 84;
      if (e.part === 'dash') m.trails.push({ x0: e.x, x1: e.to, at: t, side: e.side });
      if (e.part === 'shield') fx.add({ x: e.x, y, shape: 'ring', size: 120, life: 0.4, color: '#ffffff', shrink: false });
      if (e.part === 'shot') fx.burst(e.x + dirOf(e.side) * 50, y, 8, { speed: 300, life: 0.3, size: 8, colors: ['#fff', team.lite], angle: e.side === 0 ? 0 : Math.PI, spread: 1.4, drag: 3 });
    } else if (e.type === 'burst') {
      if (!e.first) {
        // One more tick of the arrow rain.
        for (let i = 0; i < 5; i++) fx.burst(e.x + (Math.random() * 2 - 1) * e.r, LANE_Y + (Math.random() - 0.5) * 80, 3, { speed: 150, life: 0.3, size: 7, colors: ['#fff', team.lite], angle: -Math.PI / 2, spread: 2 });
        continue;
      }
      const rain = e.name === 'Arrow rain', hot = e.name === 'Meteor';
      m.flashes.push({ x: e.x, r: e.r, at: t, color: team.glow, ring: team.lite });
      if (!rain) {
        fx.burst(e.x, LANE_Y + 10, e.r > 100 ? 46 : 16, { speed: e.r * 4, life: 0.75, size: 13, colors: hot ? ['#fff', '#ffd27a', '#ff8a4d', team.lite] : ['#cfc9ff', '#8a84b8', team.lite, '#fff'], angle: -Math.PI / 2, spread: 2.6, grav: 1100, drag: 1 });
        view.shake(e.r > 100 ? 18 : 9);
      }
    } else if (e.type === 'slain') {
      fx.burst(e.x, rowY(0.4) - 80, 54, { speed: 620, life: 0.9, size: 13, colors: [team.main, team.lite, '#fff'], grav: 500, drag: 1.4 });
      fx.add({ x: e.x, y: rowY(0.4) - 80, shape: 'ring', size: 170, life: 0.6, color: team.lite, shrink: false });
      m.flashes.push({ x: e.x, r: 190, at: t, color: team.glow });
      view.shake(16);
    } else if (e.type === 'tower') {
      fx.burst(e.x, rowY(BACK_ROW) - 120, 70, { speed: 560, life: 1.1, size: 18, colors: ['#5b6193', '#3c4070', '#8a90c0', team.lite], grav: 1200, drag: 0.8, shape: 'chip', spin: 8 });
      fx.burst(e.x, rowY(BACK_ROW) - 20, 24, { speed: 240, life: 1.2, size: 44, colors: ['rgba(190,190,230,.25)'], angle: -Math.PI / 2, spread: 3, drag: 1.5, shrink: false });
      m.flashes.push({ x: e.x, r: 240, at: t, color: team.glow });
      view.shake(22);
    } else if (e.type === 'crystal') {
      for (let i = 0; i < 3; i++) fx.add({ x: e.x, y: 530, shape: 'ring', size: 200 + i * 160, life: 0.6 + i * 0.25, color: i ? team.lite : '#fff', shrink: false });
      fx.burst(e.x, 530, 150, { speed: 1000, life: 1.5, size: 20, colors: [team.main, team.lite, '#fff', team.dark], grav: 700, drag: 0.9, shape: 'chip', spin: 10 });
      m.flashes.push({ x: e.x, r: 420, at: t, color: team.glow });
      view.shake(32);
    } else if (e.type === 'level') {
      fx.add({ x: e.x, y: rowY(0.4) - 80, shape: 'ring', size: 150, life: 0.6, color: GOLD, shrink: false });
      fx.burst(e.x, rowY(0.4), 26, { speed: 420, life: 0.9, size: 10, colors: [GOLD, '#fff', team.lite], angle: -Math.PI / 2, spread: 1.2, grav: -200, drag: 1.2 });
      if (e.side === 0) m.floats.push({ x: e.x, y: rowY(0.4) - 350, text: `LEVEL ${e.level}`, color: GOLD, size: 64, at: t, life: 1.6 });
    } else if (e.type === 'back') {
      fx.add({ x: e.x, y: rowY(0.4) - 80, shape: 'ring', size: 140, life: 0.5, color: team.lite, shrink: false });
    } else if (e.type === 'dmg') {
      // Hits that land close together read as one number.
      const last = m.floats.findLast(f => f.side === e.side);
      if (last && t - last.at < 0.35) { last.n += e.n; last.text = String(last.n); last.at = t; }
      else m.floats.push({ side: e.side, n: e.n, x: e.x + (Math.random() - 0.5) * 30, y: rowY(0.4) - (e.side === 0 ? 318 : 276), text: String(e.n), color: e.side === 0 ? '#ff8a96' : '#ffffff', size: 44, at: t, life: 0.9 });
    }
  }

  // Slow mist over the far edge of the path, and fireflies.
  g.globalCompositeOperation = 'lighter';
  for (let i = 0; i < 3; i++) {
    g.save();
    g.translate(((t * (9 + i * 4) + i * 760) % (W + 1100)) - 550, 618 + i * 8);
    g.scale(1, 0.16);
    glow(g, 0, 0, 560, '#b9a2ff', 0.13);
    g.restore();
  }
  for (let i = 0; i < 26; i++) {
    const x = ((i * 397) % W) + Math.sin(t * 0.31 + i * 1.7) * 60, y = 470 + ((i * 131) % 400) + Math.sin(t * 0.47 + i * 2.3) * 24;
    const blink = 0.35 + 0.65 * Math.abs(Math.sin(t * 0.9 + i * 1.3));
    glow(g, x, y, 20, '#ffe6a0', blink);
  }
  // Light left on the ground by a blast.
  m.flashes = m.flashes.filter(f => t - f.at < 0.45);
  for (const f of m.flashes) {
    g.save();
    g.translate(f.x, LANE_Y + 6);
    g.scale(1, 0.32);
    glow(g, 0, 0, f.r * 1.5, f.color, 1 - (t - f.at) / 0.45);
    g.restore();
  }
  g.globalCompositeOperation = 'source-over';
  // The ring that runs out along the ground from it.
  for (const f of m.flashes) {
    if (!f.ring) continue;
    const k = (t - f.at) / 0.45, r = f.r * (0.4 + 0.75 * ease.out(k));
    g.strokeStyle = f.ring;
    g.globalAlpha = 1 - k;
    g.lineWidth = 10 * (1 - k) + 2;
    g.beginPath();
    g.ellipse(f.x, LANE_Y + 8, r, r * 0.34, 0, 0, TAU);
    g.stroke();
    g.globalAlpha = 1;
  }

  // The line a hero should not cross alone: how far their next tower shoots.
  const post = gate(s, 1);
  if (post && post.kind === 'tower' && s.won < 0) {
    const near = me.alive ? Math.abs(me.x - post.x) - T_RANGE : 999, onMe = s.t - post.hitT < 1 && post.aimKind === 'hero';
    g.save();
    g.setLineDash([22, 16]);
    g.lineDashOffset = -t * 20;
    g.strokeStyle = TEAM[1].main;
    g.globalAlpha = onMe ? 0.95 : near < 70 ? 0.5 + 0.2 * Math.sin(t * 6) : 0.22;
    g.lineWidth = onMe ? 6 : 4;
    g.beginPath();
    g.ellipse(post.x, LANE_Y + 8, T_RANGE, 84, 0, 0, TAU);
    g.stroke();
    if (onMe) { g.globalAlpha = 0.1; g.fillStyle = TEAM[1].main; g.fill(); }
    g.restore();
  }

  // Where a spell is about to land.
  for (const z of s.zones) {
    const team = TEAM[z.side], k = z.first ? clamp((s.t - z.born) / Math.max(0.01, z.at - z.born), 0, 1) : 1;
    g.fillStyle = team.main;
    g.strokeStyle = team.lite;
    g.lineWidth = 5;
    g.globalAlpha = 0.16;
    g.beginPath();
    g.ellipse(z.x, LANE_Y + 8, z.r, z.r * 0.34, 0, 0, TAU);
    g.fill();
    g.globalAlpha = 0.9;
    g.stroke();
    g.globalAlpha = 0.3;
    g.beginPath();
    g.ellipse(z.x, LANE_Y + 8, z.r * k, z.r * 0.34 * k, 0, 0, TAU);
    g.fill();
    g.globalAlpha = 1;
  }

  for (const c of s.crystals) drawCrystal(g, c, s, t, bloom);
  for (const tw of s.towers) drawTower(g, tw, s, t, bloom);
  // A fallen hero waits at home as a shade, with the seconds left over it.
  for (const h of s.heroes) {
    if (h.alive || s.won >= 0) continue;
    drawHero(g, h, s, t, bloom, 0.3);
    if (!view.demo && h.side === 1) big(g, String(Math.max(1, Math.ceil(h.back - s.t))), spot(h.side, HOME_X), rowY(h.row) - 220, 56, TEAM[h.side].lite);
  }
  const units = s.soldiers.filter(u => u.alive);
  for (const h of s.heroes) if (h.alive) units.push(h);
  units.sort((a, b) => a.row - b.row || a.id - b.id);
  for (const u of units) {
    if (u.kind === 'hero') drawHero(g, u, s, t, bloom);
    else drawSoldier(g, u, s, t);
  }

  // The streak a dash leaves behind.
  m.trails = m.trails.filter(q => t - q.at < 0.35);
  for (const q of m.trails) {
    const k = 1 - (t - q.at) / 0.35, y = rowY(0.4) - 80;
    g.globalAlpha = k * 0.7;
    line(g, q.x0, y - 30, q.x1, y - 30, TEAM[q.side].lite, 10 * k);
    line(g, q.x0, y, q.x1, y, TEAM[q.side].main, 26 * k);
    line(g, q.x0, y + 34, q.x1, y + 34, TEAM[q.side].lite, 10 * k);
    g.globalAlpha = 1;
  }
  // What flies: sling stones, a hero's own shots, and each tower's beam.
  for (const u of units) {
    const since = s.t - u.hitT, team = TEAM[u.side], d = dirOf(u.side);
    if (since >= 0.2) continue;
    const ty = rowY(u.aimRow) - TALL[u.aimKind], k = since / 0.2;
    if (u.kind === 'soldier') {
      if (u.type !== 1) continue;
      const x = lerp(u.x + d * 22, u.aim, k), y = lerp(rowY(u.row) - 40, ty, k) - Math.sin(k * Math.PI) * 26;
      disc(g, x, y, 7, team.lite);
    } else if (u.type === 1) {
      // The knight's blade leaves an arc in the air.
      g.strokeStyle = `rgba(255,255,255,${0.8 * (1 - k)})`;
      g.lineWidth = 12 * (1 - k) + 2;
      g.lineCap = 'round';
      g.beginPath();
      g.arc(u.x + d * 26, rowY(u.row) - 86, 84, d > 0 ? -1.2 : Math.PI - 1.2, d > 0 ? 1.2 : Math.PI + 1.2);
      g.stroke();
    } else {
      const x0 = u.x + d * 50, y0 = rowY(u.row) - (u.type === 0 ? 150 : 96), x = lerp(x0, u.aim, k), y = lerp(y0, ty, k);
      const back = Math.atan2(y0 - ty, x0 - u.aim);
      line(g, x, y, x + Math.cos(back) * 46, y + Math.sin(back) * 46, u.type === 0 ? team.main : '#f6f1e2', u.type === 0 ? 9 : 4);
      if (u.type === 0) { disc(g, x, y, 11, '#fff'); bloom.push(x, y, 44, team.glow, 0.9); }
    }
  }
  for (const tw of s.towers) {
    const since = s.t - tw.hitT;
    if (!tw.alive || since >= 0.24) continue;
    const k = since / 0.24, team = TEAM[tw.side], y0 = rowY(tw.row) - 280, ty = rowY(tw.aimRow) - TALL[tw.aimKind] * 0.6;
    g.globalAlpha = 1 - k;
    line(g, tw.x, y0, tw.aim, ty, team.main, 16 * (1 - k) + 2);
    line(g, tw.x, y0, tw.aim, ty, '#ffffff', 6 * (1 - k) + 1);
    g.globalAlpha = 1;
    bloom.push(tw.aim, ty, 70 * (1 - k) + 10, team.glow, 1 - k);
  }
  for (const q of s.shots) {
    const team = TEAM[q.side], d = dirOf(q.side), y = rowY(0.4) - 84, tail = Math.min(170, Math.abs(q.x - q.from));
    if (q.hero === 2) {
      for (const dy of [-26, 0, 26]) {
        line(g, q.x - d * tail * 0.6, y + dy, q.x, y + dy, 'rgba(255,255,255,.35)', 5);
        line(g, q.x - d * 54, y + dy, q.x, y + dy, '#f6f1e2', 5);
        poly(g, [[q.x + d * 16, y + dy], [q.x - d * 2, y + dy - 9], [q.x - d * 2, y + dy + 9]], team.lite);
      }
    } else {
      g.globalAlpha = 0.55;
      line(g, q.x - d * tail, y, q.x, y, team.main, 20);
      g.globalAlpha = 1;
      line(g, q.x - d * tail * 0.5, y, q.x, y, team.lite, 9);
      disc(g, q.x, y, 20, team.lite);
      disc(g, q.x, y, 10, '#fff');
      bloom.push(q.x, y, 96, team.glow, 1);
    }
  }
  // A spell on its way down: the meteor, the knight's quake, the arrows.
  for (const z of s.zones) {
    const team = TEAM[z.side], d = dirOf(z.side);
    if (z.name === 'Meteor') {
      const k = clamp((s.t - z.born) / (z.at - z.born), 0, 1), fall = 1 - ease.in(k), x = z.x - d * 520 * fall, y = LANE_Y - 10 - 760 * fall;
      g.globalAlpha = 0.5;
      line(g, x - d * 150, y - 220, x, y, '#ff8a4d', 34);
      g.globalAlpha = 1;
      line(g, x - d * 70, y - 104, x, y, '#ffd27a', 22);
      disc(g, x, y, 34, '#ffb35c');
      disc(g, x, y, 20, '#fff6d8');
      bloom.push(x, y, 170, '#ff9a4d', 1);
    } else if (z.name === 'Arrow rain') {
      for (let i = 0; i < 16; i++) {
        const x = z.x + (Math.random() * 2 - 1) * z.r, y = LANE_Y - 300 + Math.random() * 330;
        line(g, x - d * 16, y - 64, x, y, i % 3 ? 'rgba(255,255,255,.75)' : team.lite, 4);
      }
    } else {
      const k = clamp((s.t - z.born) / (z.at - z.born), 0, 1);
      g.strokeStyle = team.lite;
      g.lineWidth = 8;
      g.globalAlpha = k;
      g.beginPath();
      g.ellipse(z.x, LANE_Y + 8, z.r * (1.2 - k * 0.9), z.r * 0.34 * (1.2 - k * 0.9), 0, 0, TAU);
      g.stroke();
      g.globalAlpha = 1;
    }
  }
  // After the last crystal breaks, the pieces keep flying for a moment.
  if (s.won >= 0 && s.t < s.endAt + 1.5 && Math.random() < 0.6) {
    const c = s.crystals[1 - s.won], team = TEAM[c.side];
    fx.burst(c.x + (Math.random() - 0.5) * 120, 560 + (Math.random() - 0.5) * 160, 4, { speed: 420, life: 0.8, size: 12, colors: [team.lite, '#fff', team.main], grav: 500 });
  }

  // Every light on the board in one pass.
  g.globalCompositeOperation = 'lighter';
  for (let i = 0; i < bloom.length; i += 5) glow(g, bloom[i], bloom[i + 1], bloom[i + 2], bloom[i + 3], bloom[i + 4]);
  g.globalCompositeOperation = 'source-over';
  fx.draw(g);
  // Behind the title screen and under the result, the scene is left bare.
  if (view.demo || s.over) return;
  for (const h of s.heroes) if (h.alive) heroPlate(g, h, s, view);

  m.floats = m.floats.filter(f => t - f.at < f.life);
  for (const f of m.floats) {
    const k = (t - f.at) / f.life, pop = 1 + (1 - ease.out(clamp(k * 6, 0, 1))) * 0.7;
    g.save();
    g.globalAlpha = 1 - ease.in(k);
    g.translate(f.x, f.y - k * 60);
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
  // The call: Tower down, Enemy slain, Big wave.
  const calling = s.call && s.t - s.call.at < 1.9;
  if (calling) {
    const k = (s.t - s.call.at) / 1.9, pop = ease.back(clamp(k * 6, 0, 1)), text = s.call.text.toUpperCase();
    g.save();
    g.globalAlpha = k > 0.8 ? (1 - k) / 0.2 : 1;
    g.translate(W / 2, 250);
    g.scale(pop, pop);
    const wide = Math.max(380, text.length * 50 + 130);
    rr(g, -wide / 2, -66, wide, 132, 66);
    g.fillStyle = s.call.tone === 'good' ? TEAM[0].main : s.call.tone === 'bad' ? TEAM[1].dark : 'rgba(255,255,255,.95)';
    g.fill();
    big(g, text, 0, 6, 86, s.call.tone === 'bad' ? '#fff' : '#06121a');
    g.restore();
  } else if (!me.alive && s.won < 0) {
    rr(g, W / 2 - 230, 190, 460, 120, 60);
    g.fillStyle = PANEL;
    g.fill();
    big(g, `BACK IN ${Math.max(1, Math.ceil(me.back - s.t))}`, W / 2, 256, 78, '#fff');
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
