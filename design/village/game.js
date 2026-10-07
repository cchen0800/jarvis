// The game on the TV: what the island's message says, put into the town.
//
//   const game = makeGame(life);   then for each message   game.take(msg.island)
//
// The message comes from GET /island/tv (design/village/game/HOW.md, "The
// message the TV page takes"). This file decides nothing about the game: it
// draws what the message says. A player's Smiski is the town's Smiski at
// `body`: it gets the player's house and outfit, and does what `state` says
// (life.js, `drive`). With no message the town lives as it always has.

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

export function makeGame(life, on = {}) {
  const mine = new Map();   // player id -> the body it drives, and the outfit it has on
  const last = {};          // move -> the newest n acted on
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
    }
    if (!Array.isArray(island.smiskis)) return;
    for (const s of island.smiskis) {
      if (!s || !body(s.body)) continue;
      const had = mine.get(s.id), wear = JSON.stringify(s.wear || []);
      mine.set(s.id, {body: s.body, wear});
      life.drive(s.body, {
        state: STATES.includes(s.state) ? s.state : 'walk',
        to: typeof s.to === 'string' ? s.to : null,
        house: Number.isInteger(s.house) ? s.house : null,
        wear: had && had.wear === wear ? null : outfit(s.wear),
      });
    }
  }
  return {take, mine, last};
}
