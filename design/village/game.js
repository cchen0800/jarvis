// The game on the TV: what the island's message says, put into the town.
//
//   const game = makeGame(life);   then for each message   game.take(msg.island)
//
// The message comes from GET /island/tv (design/village/game/HOW.md, "The
// message the TV page takes"). This file decides nothing about the game: it
// draws what the message says. A player's Smiski is the town's Smiski at
// `body`: it gets the player's house and outfit, and does what `state` says
// (life.js, `drive`). With no message the town lives as it always has.

import {high, NODES} from './plan.js';
import {ITEM, CLOTH} from './items.js';

// The states the TV knows. Any other word is a walk.
export const STATES = ['home', 'walk', 'pier', 'hide', 'ferry', 'practise', 'out'];

// An outfit as the town wears it. The island sends the ids of the things a
// Smiski has on (items.js). A piece of clothing becomes {piece: colour} for
// the built figure (pack.js); every other thing goes in `GEAR`, a list of
// item ids that folk.js hangs on the figure (gear.js). A word that is no
// item is a piece in the colour it was built in, as it was before the items.
export const GEAR = '+gear';
const darker = (color, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(color.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
export function outfit(list) {
  const wear = {}, gear = [];
  for (const id of Array.isArray(list) ? list : []) {
    if (typeof id !== 'string') continue;
    const it = ITEM[id];
    if (!it) { wear[id] = true; continue; }
    if (!CLOTH[it.kind]) { gear.push(id); continue; }
    const [first, second] = CLOTH[it.kind];
    wear[first] = it.c;
    if (second) wear[second] = it.c2 || darker(it.c, 0.7);
  }
  if (gear.length) wear[GEAR] = gear;
  return wear;
}

// The moves from the phone (HOW.md "The message door"). Each has a counter
// `n`; the page acts on one only when its `n` is new, so a late message
// never undoes a newer one, and a repeat does nothing.
export const MOVES = ['look', 'fly', 'steer', 'press', 'let_go'];

// A look from the phone as a place for the camera (T030b). A look with a
// `drag` is a change since that drag began: degrees round and down to add,
// and times closer. The first look of a new drag notes where the camera
// `at` is then, so a drag starts from where the camera was circling and
// never jumps. A look with no `drag` is a place, as it was.
export function lookFrom(at) {
  let drag = null, from = null;
  return l => {
    if (!Number.isInteger(l.drag)) return {turn: l.turn, tilt: l.tilt, zoom: l.zoom};
    if (l.drag !== drag) { drag = l.drag; from = {turn: at.turn, tilt: at.tilt, zoom: at.zoom}; }
    return {turn: from.turn + (l.turn ?? 0), tilt: from.tilt + (l.tilt ?? 0), zoom: from.zoom * (l.zoom ?? 1)};
  };
}

// How long the camera stays where a look put it, in seconds, before it goes
// back to its circle. Chris, 2026-10-10: "a control mode where i can zoom in
// and rotate around the island to view it just like on the website". A
// drag or a pinch on the phone's pad is a view he chose, so it stays
// VIEW_HOLD seconds. A look with no `drag` is a place (the phone's Reset):
// the camera goes there and circles again after 8, as before.
export const VIEW_HOLD = 300;
export const holdFor = l => Number.isInteger(l?.drag) ? VIEW_HOLD : 8;

// A push of the phone's stick as a way on the ground (T031). The stick says
// `x` right and `y` down, each -1 to 1. Up is away from the camera, so
// `ahead` is where the camera looks, flat on the ground, as [x, z]. Gives
// [x, z] with the push's own length (at most 1).
export function steerWay(push, ahead = [0, -1]) {
  const x = Number(push && push.x) || 0, y = Number(push && push.y) || 0, l = Math.hypot(...ahead) || 1;
  const fx = ahead[0] / l, fz = ahead[1] / l, rx = -fz, rz = fx;   // right of the camera, on the ground
  const k = Math.min(1, Math.hypot(x, y)) / (Math.hypot(x, y) || 1);
  return [(x * rx - y * fx) * k, (x * rz - y * fz) * k];
}

// Where a `fly` from the phone's map goes (T029): the ground at that node of
// plan.js, as [x, y, z], or null for a name the island does not have.
export const flyTo = to => typeof to === 'string' && Object.hasOwn(NODES, to) ? [NODES[to][0], high(...NODES[to]), NODES[to][1]] : null;

// A name over a head. `font` is in dots of the 1920 by 1080 stage, which is
// half a dot of a 3840 by 2160 TV: at 30 the small letters are 30 TV dots
// high and the capitals 44, so a name reads from the couch (the bar
// asks for 28). A named one shows its name only when its figure is at least
// `close` stage dots tall, which is when the camera has come near it.
// `stack`: how many names high a player's name climbs to clear the others (FD006).
export const NAMES = {font: 30, close: 60, stack: 4};

// The line under the close camera (a scene's or a find's `line`): one line
// at the bottom, in the names' cream and green. At 36 stage dots its small
// letters are 36 TV dots high (the bar asks for 28), and it holds 70 letters.
export const LINE = {font: 36, most: 70};

// The day's weather as the TV draws it (T027): each word of `WEATHERS` in
// homectl/island.py, and true when the page draws it. A word not drawn yet,
// or not known, is a sunny day.
export const WEATHER = {sun: true, fog: true, rain: true, storm: true, rainbow: true};

// A name as the page shows it: a string, 12 letters at most, or ''.
const named = n => typeof n === 'string' ? n.trim().slice(0, 12) : '';

export function makeGame(life, on = {}) {
  const mine = new Map();   // player id -> the body it drives, the outfit it has on, its name
  const last = {};          // move -> the newest n acted on
  const kept = new Map();   // named id -> its body and its name
  let findN = null, found = null;   // the last `find` counter, and {body, line} it asks for
  const body = b => Number.isInteger(b) && b >= 0 && b < life.folk.length;
  let steered = null;   // the body the stick walks now
  let sky = 'sun';      // the weather the page draws now
  let feastKey = 'null';   // the feast the page draws now, as JSON
  let weekendKey = 'null'; // the weekend's event the town shows now, as JSON
  let feastNow = null, weekendNow = null;
  // The town gathers for the feast, or else for the weekend's event (W004).
  function gather() { if (feastNow) life.feast?.(feastNow.at); else life.feast?.(weekendNow ? weekendNow.at : null, weekendNow ? weekendNow.event : 'feast'); }
  let arrived = false;      // the new arrival's box shows now (T027e)
  function take(island) {
    if (!island || typeof island !== 'object') return;
    // The weather: the page hears it once each time it changes.
    if (typeof island.weather === 'string') {
      const w = WEATHER[island.weather] === true ? island.weather : 'sun';
      if (w !== sky) { sky = w; on.weather?.(w); }
    }
    // The month's feast (T066): {at, last} or null, heard once each time it
    // changes. A message with no `feast` keeps what is there.
    if ('feast' in island) {
      const f = island.feast;
      const now = f && typeof f === 'object' && typeof f.at === 'string' ? {at: f.at, last: f.last === true} : null;
      const key = JSON.stringify(now);
      if (key !== feastKey) { feastKey = key; feastNow = now; gather(); on.feast?.(now); }
    }
    // The weekend's event (W004): {event, at} on the island's Sunday. The TV
    // message carries it on Sunday only, so a message with `smiskis` (the
    // whole state) and no `weekend` ends it; a message with neither keeps it.
    if ('weekend' in island || Array.isArray(island.smiskis)) {
      const w = island.weekend;
      const now = w && typeof w === 'object' && typeof w.at === 'string' && typeof w.event === 'string' ? {event: w.event, at: w.at} : null;
      const key = JSON.stringify(now);
      if (key !== weekendKey) { weekendKey = key; weekendNow = now; gather(); on.weekend?.(now); }
    }
    // The new arrival's box (T027e): shown while `arrival` is true, heard
    // once each time it changes. A message with no `arrival` keeps it.
    if ('arrival' in island) {
      const a = island.arrival === true;
      if (a !== arrived) { arrived = a; on.arrival?.(a); }
    }
    // The far hill (FS002c): gone only when the message says `here: false`.
    // `does` is its one move that day (FS002d), or null for none.
    if (island.hill && typeof island.hill === 'object') {
      on.hill?.(island.hill.here !== false, typeof island.hill.does === 'string' ? island.hill.does : null);
    }
    let push = null, stop = null, press = null;   // the newest push of the stick, let go, and the body a press is for
    // The player's body by its id: from this message, or from one before.
    const bodyOf = id => { const s = Array.isArray(island.smiskis) && island.smiskis.find(s => s && s.id === id); return s ? s.body : mine.get(id)?.body; };
    for (const k of MOVES) {
      const m = island[k];
      if (!m || typeof m !== 'object' || !Number.isInteger(m.n) || m.n <= (last[k] ?? 0)) continue;
      last[k] = m.n;
      on[k]?.(m);
      // The stick walks the player's Smiski (T031), the way the camera
      // faces; let go stands it still where it is. Both wait until the
      // Smiskis of this message are in the town (below).
      if (k === 'steer' && body(bodyOf(m.who)) && Number.isFinite(m.x) && Number.isFinite(m.y)) push = {b: bodyOf(m.who), way: steerWay(m, on.ahead?.()), n: m.n};
      if (k === 'let_go') stop = m.n;
      // The press (T031c2): the town picks what fits the place (life.js `press`).
      if (k === 'press' && body(bodyOf(m.who))) press = bodyOf(m.who);
    }
    const pushed = () => {
      if (push && !(stop > push.n)) {
        if (steered !== null && steered !== push.b) life.steer(steered, null);
        steered = push.b;
        life.steer(push.b, push.way);
      } else if (stop !== null && steered !== null) life.steer(steered, null);
      if (press !== null) life.press?.(press);
    };
    // The named ones: {id: {body, at}}. `at` is the node of its place, or
    // null while it is not on the island yet (Tofu before week 17).
    if (island.named && typeof island.named === 'object') {
      for (const n of Object.values(island.named)) {
        if (n && body(n.body)) life.keep(n.body, typeof n.at === 'string' ? n.at : null);
      }
      for (const [id, n] of Object.entries(island.named)) if (n && body(n.body)) kept.set(id, {body: n.body, name: named(n.name)});
    }
    if (!Array.isArray(island.smiskis)) return pushed();
    // A Smiski and the friends it is with today (W002): its body first, then
    // their ids as bodies. The close camera holds them all (W002c).
    const group = s => {
      const pals = Array.isArray(s.with) ? s.with.map(id => island.smiskis.find(o => o && o.id === id)).filter(o => o && body(o.body) && o.body !== s.body).map(o => o.body) : [];
      return [s.body, ...pals];
    };
    // Find: a new counter asks the camera to fly to that player's Smiski.
    // The same counter again is the same press, read again.
    const f = island.find;
    if (f && typeof f === 'object' && f.n !== findN) {
      findN = f.n;
      const s = island.smiskis.find(s => s && s.id === f.who && body(s.body));
      if (s) found = {body: s.body, line: typeof f.line === 'string' ? f.line.trim().slice(0, LINE.most) : '', group: group(s)};
    }
    for (const s of island.smiskis) {
      if (!s || !body(s.body)) continue;
      const had = mine.get(s.id), wear = JSON.stringify(s.wear || []);
      mine.set(s.id, {body: s.body, wear, name: named(s.name)});
      const pals = group(s).slice(1);
      life.drive(s.body, {
        state: STATES.includes(s.state) ? s.state : 'walk',
        to: typeof s.to === 'string' ? s.to : null,
        house: Number.isInteger(s.house) ? s.house : null,
        wear: had && had.wear === wear ? null : outfit(s.wear),
        with: pals,
        does: typeof s.does === 'string' ? s.does : null,
      });
    }
    // The day's moment (T025): a new `scene` counter walks the player's
    // Smiski to `at`, where it meets `with`, the two play how it turned out
    // (life.js `act`), and the close camera shows it with the scene's line.
    const sc = island.scene;
    if (sc && typeof sc === 'object' && Number.isInteger(sc.n) && sc.n > (last.scene ?? 0)) {
      last.scene = sc.n;
      const b = bodyOf(sc.who), pal = typeof sc.with === 'string' ? kept.get(sc.with) : null;
      if (body(b) && life.act(b, pal ? pal.body : null, sc.at, sc.turn))
        found = {body: b, line: typeof sc.line === 'string' ? sc.line.trim().slice(0, LINE.most) : '', wait: () => life.acting(b), group: pal ? [b, pal.body] : [b]};
    }
    pushed();
  }
  // The names to show now, each {key, text, x, y}: x and y are the stage dot
  // the bottom of the name sits on. `where(x, y, z)` gives the stage dot of a
  // point of the town, or null when it is behind the camera or off the picture.
  // A player's Smiski always has its name; a named one only when it is close.
  // Nobody hidden (in a house, on the ferry) has one.
  function labels(where) {
    const out = [];
    const add = (key, b, text, always) => {
      const s = life.folk[b].show;
      if (!text || s.hidden) return;
      const feet = high(s.x, s.z) + s.y, head = where(s.x, feet + s.high, s.z);
      if (!head) return;
      // How big the figure looks: its height on the screen, or, for a camera
      // that looks down from high up, the same length laid flat on the ground.
      const foot = where(s.x, feet, s.z), size = !foot ? 0 : Math.max(foot.y - head.y,
        ...[[s.high, 0], [0, s.high]].map(([dx, dz]) => { const p = where(s.x + dx, feet, s.z + dz); return p ? Math.hypot(p.x - foot.x, p.y - foot.y) : 0; }));
      if (!always && size < NAMES.close) return;
      const top = where(s.x, feet + s.high + (s.bubble ? 0.8 : 0.12), s.z) || head;
      out.push({key, text, x: top.x, y: top.y, near: size, mine: always});
    };
    for (const [id, m] of mine) add('p:' + id, m.body, m.name, true);
    for (const [id, n] of kept) add('n:' + id, n.body, n.name, false);
    // Two names never lie on one another: a player's comes first, then the
    // nearest. A player's name that would cover one already placed moves up
    // a name's height at a time until it is clear (FD006: three who sit
    // 0.6 apart stack their names). A named one's is left out instead.
    out.sort((a, b) => b.mine - a.mine || b.near - a.near);
    const placed = [];
    const covers = box => placed.some(b => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3]);
    for (const l of out) {
      const w = l.text.length * NAMES.font * 0.62 + 40, h = NAMES.font * 1.6;
      const box = [l.x - w / 2, l.y - h, l.x + w / 2, l.y];
      if (l.mine) { for (let up = 0; up < NAMES.stack && covers(box); up++) { box[1] -= h; box[3] -= h; } }
      else if (covers(box)) continue;
      placed.push(Object.assign(box, {l}));
    }
    return placed.map(b => ({key: b.l.key, text: b.l.text, x: b.l.x, y: b[3]}));
  }
  // What a new Find asks for, once: {body, line}, or null. A scene's has
  // `wait` too: true while the Smiski walks to its moment or plays it, so
  // the close camera stays for the act (FD001).
  const find = () => { const b = found; found = null; return b; };
  // Where a Smiski's feet are now, for the close camera.
  const spot = b => { const s = life.folk[b].show; return [s.x, high(s.x, s.z) + s.y, s.z]; };
  // The body the stick pushes now, or null: after let go, or 30 s with no
  // news (life.js STEER.most), it is null again (T031d, the camera follows).
  const steering = () => steered !== null && life.folk[steered]?.stick ? steered : null;
  return {take, mine, last, labels, find, spot, steered: () => steered, steering, weather: () => sky};
}

// One Smiski on every screen (homectl/island_live.py): walk each player's
// Smiski to where the page that steers it says it stands. `news` is
// {player id: report}, `bodies` is {player id: {body, state, to}} from the
// island's message, `since` is how many seconds ago the news came, and
// `mine(id, report)` names the reports to leave alone (a page's own). A
// report counts only under the order it was made under: a new order from
// the game hands that Smiski back to the town's own plan. One far off or out
// of sight is put there at once, and a Do pressed on that page is done here
// too (an old one, first seen when this town opens, is not). The town the
// Mini runs follows every player this way (town_sim.mjs), and so does a
// page that runs its own town.
export function makeFollow(life) {
  const placed = {}, pressed = {}, todo = {}, done = {};
  return function follow(news, bodies, since, mine = () => false) {
    for (const [id, a] of Object.entries(news || {})) {
      const s = bodies[id], w = s && life.folk[s.body];
      if (!w || !w.order || mine(id, a)) continue;
      if (a.state !== s.state || a.to !== s.to) continue;   // made under an order that is over
      const key = id + ' ' + a.c, before = pressed[key];
      if (a.p > (before ?? 0) && (before !== undefined || a.age + since < 2)) todo[key] = true;
      pressed[key] = a.p;
      if (done[id] === a.seq) continue;   // the Do of this report is done: what it does next is the town's
      // On the train, or waiting for it: the train moves it, not the report. A Do goes straight to it.
      if (w.rail) { if (todo[key]) { delete todo[key]; life.press?.(s.body); done[id] = a.seq; } continue; }
      // Where it is now: a moving one has gone on since the report.
      const late = Math.min(0.6, a.age + since);
      const dx = a.x + (a.go ? a.vx * late : 0) - w.x, dz = a.z + (a.go ? a.vz * late : 0) - w.z, d = Math.hypot(dx, dz);
      if (w.hidden || d > 6) { life.put(s.body, a.x, a.z, a.aim); placed[id] = a.seq; }
      else if (d > 0.12 && (a.go || since < 2)) {
        const k = Math.min(1, Math.max(0.2, d / 0.35));   // full speed until it is nearly there, so it does not trail
        life.steer(s.body, [dx / d * k, dz / d * k]);
        continue;   // a Do waits until it stands where the page has it
      } else if (!a.go && placed[id] !== a.seq) { life.steer(s.body, null); life.put(s.body, a.x, a.z, a.aim); placed[id] = a.seq; }
      if (todo[key]) { delete todo[key]; life.press?.(s.body); done[id] = a.seq; }
    }
  };
}

// The names, drawn as words over the picture: a few small boxes, moved on
// each frame. With no name to show it adds nothing to the page.
export function makeTags(holder) {
  const tags = new Map();
  function show(list) {
    const now = new Set();
    for (const l of list) {
      let t = tags.get(l.key);
      if (!t) {
        t = document.createElement('div');
        t.className = 'sk-name';
        t.style.fontSize = NAMES.font + 'px';
        holder.append(t);
        tags.set(l.key, t);
      }
      if (t.textContent !== l.text) t.textContent = l.text;
      t.style.transform = `translate(${l.x.toFixed(1)}px, ${l.y.toFixed(1)}px) translate(-50%, -100%)`;
      t.hidden = false;
      now.add(l.key);
    }
    for (const [k, t] of tags) if (!now.has(k)) t.hidden = true;
  }
  return {show, tags};
}
