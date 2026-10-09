// One town for every screen (Chris, 2026-10-08: "make the whole town the same
// on every screen"). Each page used to run the town itself (life.js), so two
// screens showed two towns. Now the Mini runs one town (town_sim.mjs) and
// sends how it looks, RATE times a second: where each Smiski is and how it
// stands, the cat, the ball and the doors. A page draws that picture instead
// of running its own town (makeMirror), a moment behind the news, so that it
// can glide from one picture to the next.
//
// A picture is a line of JSON:
//   {t, k: 1, f: [one, ...], c: cat, b: ball, d: [door, ...]}   a whole picture
//   {t, f: {i: one, ...}, c, b, d: {i: door, ...}}              only what changed
// `t` is the town's own time in seconds. A whole picture goes out every KEY
// seconds, so a page that has just come in waits at most that long.

export const RATE = 20;     // pictures a second
export const KEY = 1;       // seconds from one whole picture to the next
export const LATE = 0.15;   // a page draws the town this far behind the newest news, in seconds

const hundredths = v => Math.round(v * 100);
// What a Smiski shows (life.js `show`) as a short list: x, z, turn (in
// hundredths), pose, 1 for hidden + 2 for flipped + 4 for in a seat on the
// train; then, only as far as one
// of them is not its usual value: y, lean, roll, squash (hundredths), the
// bubble, what it carries, and its height in tenths.
const USUAL = [0, 0, 0, 0, 0, 0, 0, 0, 100, 0, 0, 12];
export function packOne(s) {
  const e = [hundredths(s.x), hundredths(s.z), hundredths(s.turn), s.pose, (s.hidden ? 1 : 0) | (s.flip ? 2 : 0) | (s.ride ? 4 : 0),
    hundredths(s.y), hundredths(s.lean), hundredths(s.roll), hundredths(s.squash), s.bubble || 0, s.carry || 0, Math.round(s.high * 10)];
  let n = e.length;
  while (n > 5 && e[n - 1] === USUAL[n - 1]) n--;
  e.length = n;
  return e;
}
export function unpackOne(e) {
  const at = i => e[i] ?? USUAL[i];
  return {x: e[0] / 100, z: e[1] / 100, turn: e[2] / 100, pose: e[3], hidden: !!(e[4] & 1), flip: !!(e[4] & 2), ride: !!(e[4] & 4),
    y: at(5) / 100, lean: at(6) / 100, roll: at(7) / 100, squash: at(8) / 100, bubble: at(9) || null, carry: at(10) || null, high: at(11) / 10};
}
// The whole town as lists (a whole picture, without `t` and `k`).
export function pack(life) {
  const c = life.cat.show, b = life.ball;
  return {
    f: life.folk.map(w => packOne(w.show)),
    c: [hundredths(c.x), hundredths(c.z), hundredths(c.y), hundredths(c.turn), c.pose, hundredths(c.step), hundredths(c.tail)],
    b: [hundredths(b.x), hundredths(b.z), hundredths(b.spin), hundredths(b.ax), hundredths(b.az)],
    d: life.doors.map(d => [hundredths(d.open), d.inside]),
    r: [hundredths(life.train.s), life.train.at],   // the train: how far along the line, and the station it stands at (-1 on the way)
  };
}
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
// What changed from the whole picture `was` to the whole picture `now`.
export function changes(was, now) {
  const out = {f: {}};
  now.f.forEach((e, i) => { if (!same(e, was.f[i])) out.f[i] = e; });
  if (!same(now.c, was.c)) out.c = now.c;
  if (!same(now.b, was.b)) out.b = now.b;
  if (!same(now.r, was.r)) out.r = now.r;
  now.d.forEach((e, i) => { if (!same(e, was.d[i])) (out.d ??= {})[i] = e; });
  return out;
}

const wrap = a => a - Math.PI * 2 * Math.round(a / (Math.PI * 2));
const mix = (a, b, k) => a + (b - a) * k;
// A page's side: takes the pictures as they come and draws the town between
// the last two it is sure of. `life` is the page's own town (life.js); only
// what its drawing reads is written: each Smiski's `show`, the cat's `show`,
// the ball and the doors.
export function makeMirror(life) {
  let whole = null;          // the newest whole picture, as lists
  let seen = [];             // each Smiski of it, unpacked (kept until it changes)
  const line = [];           // the pictures to draw from, oldest first: {t, f, c, b, d}
  let lead = null;           // the town's time minus the page's clock, for the news that came fastest
  let heard = -1e9;          // when the newest picture came, by the page's clock, in seconds
  // The page draws from the news only while it comes steadily: `on` after
  // 1.5 seconds of pictures with no gap over 0.6 seconds, and off again after
  // 2.5 seconds with none. News that comes in bursts (something on the way
  // holds it back) never turns it on, so the page does not flip between this
  // town and its own.
  let on = false, steady = null;
  // One picture off the wire. `at` is the page's clock in seconds. Gives
  // false for a picture that cannot be used yet (changes before any whole one).
  function take(msg, at) {
    if (!msg || typeof msg.t !== 'number') return false;
    if (msg.k) {
      if (!Array.isArray(msg.f) || msg.f.length !== life.folk.length) return false;
      whole = {f: msg.f.slice(), c: msg.c, b: msg.b, d: msg.d.slice(), r: msg.r};
      seen = whole.f.map(unpackOne);
      if (line.length && msg.t < line[line.length - 1].t) { line.length = 0; lead = null; }   // the town began again
    } else {
      if (!whole) return false;
      for (const [i, e] of Object.entries(msg.f || {})) { whole.f[i] = e; seen[i] = unpackOne(e); }
      if (msg.c) whole.c = msg.c;
      if (msg.b) whole.b = msg.b;
      if (msg.r) whole.r = msg.r;
      for (const [i, e] of Object.entries(msg.d || {})) whole.d[i] = e;
    }
    line.push({t: msg.t, f: seen.slice(), c: whole.c, b: whole.b, d: whole.d.slice(), r: whole.r});
    if (line.length > 60) line.shift();
    // The fastest news sets the clock; it lets go slowly, so a clock that
    // drifts is followed.
    lead = lead === null ? msg.t - at : Math.max(lead - 0.0005, msg.t - at);
    if (steady === null || at - heard > 0.6) steady = at;
    heard = at;
    if (at - steady >= 1.5) on = true;
    return true;
  }
  // Does the page draw from the news now?
  function fresh(at) {
    if (on && at - heard > 2.5) { on = false; steady = null; }
    return on;
  }
  // Where Smiski `i` is in the newest picture, or null before any.
  const last = i => seen[i] || null;
  // Draw the town as it was LATE seconds before the newest news. `skip` is a
  // Smiski the page walks itself (its own stick), or -1.
  function show(at, skip = -1) {
    if (!line.length) return;
    const T = at + lead - LATE;
    while (line.length > 2 && line[1].t <= T) line.shift();
    const a = line[0], b = line[1] || a, k = b.t > a.t ? Math.min(1, Math.max(0, (T - a.t) / (b.t - a.t))) : 1;
    life.folk.forEach((who, i) => {
      if (i === skip) return;
      const p = a.f[i], q = b.f[i], near = k < 0.5 ? p : q;
      // A new place far away, or in or out of sight: no glide between the two.
      if (p === q || p.hidden !== q.hidden || Math.hypot(q.x - p.x, q.z - p.z) > 3) { Object.assign(who.show, near); return; }
      Object.assign(who.show, near, {x: mix(p.x, q.x, k), z: mix(p.z, q.z, k), y: mix(p.y, q.y, k), turn: p.turn + wrap(q.turn - p.turn) * k,
        lean: mix(p.lean, q.lean, k), roll: mix(p.roll, q.roll, k), squash: mix(p.squash, q.squash, k)});
    });
    const c = life.cat.show, ca = a.c, cb = b.c, cn = k < 0.5 ? ca : cb;
    Object.assign(c, {x: mix(ca[0], cb[0], k) / 100, z: mix(ca[1], cb[1], k) / 100, y: mix(ca[2], cb[2], k) / 100,
      turn: (ca[3] + wrap((cb[3] - ca[3]) / 100) * 100 * k) / 100, pose: cn[4], step: cn[5] / 100, tail: mix(ca[6], cb[6], k) / 100});
    const ball = life.ball, ba = a.b, bb = b.b;
    Object.assign(ball, {x: mix(ba[0], bb[0], k) / 100, z: mix(ba[1], bb[1], k) / 100, spin: mix(ba[2], bb[2], k) / 100, ax: bb[3] / 100, az: bb[4] / 100});
    life.doors.forEach((d, i) => { const da = a.d[i], db = b.d[i]; d.open = mix(da[0], db[0], k) / 100; d.inside = db[1]; });
    // The train goes one way round its ring: the short way from one picture to the next.
    if (a.r && b.r && life.train) {
      const ring = life.trainRing * 100, on = ((b.r[0] - a.r[0]) % ring + ring * 1.5) % ring - ring / 2;
      life.train.s = ((a.r[0] + on * k) / 100 % life.trainRing + life.trainRing) % life.trainRing; life.train.at = (k < 0.5 ? a : b).r[1];
    }
  }
  return {take, show, fresh, last};
}
