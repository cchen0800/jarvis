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

// The states the TV knows. Any other word is a walk.
export const STATES = ['home', 'walk', 'pier', 'hide', 'ferry', 'practise', 'out'];

// An outfit as the town wears it: {piece: true}, which keeps the colour the
// piece was built in.
export const outfit = list => Object.fromEntries((Array.isArray(list) ? list : []).filter(p => typeof p === 'string').map(p => [p, true]));

// The moves from the phone (HOW.md "The message door"). Each has a counter
// `n`; the page acts on one only when its `n` is new, so a late message
// never undoes a newer one, and a repeat does nothing.
export const MOVES = ['look', 'fly', 'steer', 'let_go'];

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

// Where a `fly` from the phone's map goes (T029): the ground at that node of
// plan.js, as [x, y, z], or null for a name the island does not have.
export const flyTo = to => typeof to === 'string' && Object.hasOwn(NODES, to) ? [NODES[to][0], high(...NODES[to]), NODES[to][1]] : null;

// A name over a head. `font` is in dots of the 1920 by 1080 stage, which is
// half a dot of a 3840 by 2160 TV: at 30 the small letters are 30 TV dots
// high and the capitals 44, so a name reads from the couch (the bar
// asks for 28). A named one shows its name only when its figure is at least
// `close` stage dots tall, which is when the camera has come near it.
export const NAMES = {font: 30, close: 60};

// The line under the close camera (a scene's or a find's `line`): one line
// at the bottom, in the names' cream and green. At 36 stage dots its small
// letters are 36 TV dots high (the bar asks for 28), and it holds 70 letters.
export const LINE = {font: 36, most: 70};

// A name as the page shows it: a string, 12 letters at most, or ''.
const named = n => typeof n === 'string' ? n.trim().slice(0, 12) : '';

export function makeGame(life, on = {}) {
  const mine = new Map();   // player id -> the body it drives, the outfit it has on, its name
  const last = {};          // move -> the newest n acted on
  const kept = new Map();   // named id -> its body and its name
  let findN = null, found = null;   // the last `find` counter, and {body, line} it asks for
  const body = b => Number.isInteger(b) && b >= 0 && b < life.folk.length;
  function take(island) {
    if (!island || typeof island !== 'object') return;
    for (const k of MOVES) {
      const m = island[k];
      if (!m || typeof m !== 'object' || !Number.isInteger(m.n) || m.n <= (last[k] ?? 0)) continue;
      last[k] = m.n;
      on[k]?.(m);
    }
    // The named ones: {id: {body, at}}. `at` is the node of its place, or
    // null while it is not on the island yet (Tofu before week 17).
    if (island.named && typeof island.named === 'object') {
      for (const n of Object.values(island.named)) {
        if (n && body(n.body)) life.keep(n.body, typeof n.at === 'string' ? n.at : null);
      }
      for (const [id, n] of Object.entries(island.named)) if (n && body(n.body)) kept.set(id, {body: n.body, name: named(n.name)});
    }
    if (!Array.isArray(island.smiskis)) return;
    // Find: a new counter asks the camera to fly to that player's Smiski.
    // The same counter again is the same press, read again.
    const f = island.find;
    if (f && typeof f === 'object' && f.n !== findN) {
      findN = f.n;
      const s = island.smiskis.find(s => s && s.id === f.who && body(s.body));
      if (s) found = {body: s.body, line: typeof f.line === 'string' ? f.line.trim().slice(0, LINE.most) : ''};
    }
    for (const s of island.smiskis) {
      if (!s || !body(s.body)) continue;
      const had = mine.get(s.id), wear = JSON.stringify(s.wear || []);
      mine.set(s.id, {body: s.body, wear, name: named(s.name)});
      life.drive(s.body, {
        state: STATES.includes(s.state) ? s.state : 'walk',
        to: typeof s.to === 'string' ? s.to : null,
        house: Number.isInteger(s.house) ? s.house : null,
        wear: had && had.wear === wear ? null : outfit(s.wear),
      });
    }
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
    // nearest, and a name that would cover one already placed is left out.
    out.sort((a, b) => b.mine - a.mine || b.near - a.near);
    const placed = [];
    for (const l of out) {
      const w = l.text.length * NAMES.font * 0.62 + 40, h = NAMES.font * 1.6;
      const box = [l.x - w / 2, l.y - h, l.x + w / 2, l.y];
      if (!l.mine && placed.some(b => box[0] < b[2] && b[0] < box[2] && box[1] < b[3] && b[1] < box[3])) continue;
      placed.push(Object.assign(box, {l}));
    }
    return placed.map(b => ({key: b.l.key, text: b.l.text, x: b.l.x, y: b.l.y}));
  }
  // What a new Find asks for, once: {body, line}, or null.
  const find = () => { const b = found; found = null; return b; };
  // Where a Smiski's feet are now, for the close camera.
  const spot = b => { const s = life.folk[b].show; return [s.x, high(s.x, s.z) + s.y, s.z]; };
  return {take, mine, last, labels, find, spot};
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
