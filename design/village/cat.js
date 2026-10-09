// TJ, the island's cat: where he is in the square and what he does.
//
//   const cat = makeCat(seed);   then on every frame   cat.step(seconds)
//   cat.show                     how to show it now (folk.js draws it)
//
// TJ is not one of the 50. He lives in the square (cast.json: home
// "square", no body). He walks round the fountain, sits, washes a paw, lies
// down for a nap, and now and then hops up on the back of the fountain's
// rim and sits there. The four seats of the rim face the front, so the back
// is the cat's own.
//
// He walks on a ring round the fountain, so he never walks through the
// fountain and never leaves the square. He has his own dice, so the 50 live
// the same day with or without him.
import {SQUARE, SEAT, dice} from './plan.js';

const TAU = Math.PI * 2, DEG = Math.PI / 180;
// The ring it walks on: outside the fountain's wall (1.14), inside the
// Smiskis' own way round the square (about 1.7 and out).
export const CAT = {walk: 1.38, rim: 0.98, speed: 0.5, size: 0.56,
  back: [125, 235],    // the part of the rim it sits on, in degrees round the fountain (0 is the front)
  rest: [100, 260]};   // the part of the ring where it stops to sit, wash or nap
const spot = (a, r) => ({x: SQUARE.x + Math.sin(a) * r, z: SQUARE.z + Math.cos(a) * r});
const wrap = a => Math.atan2(Math.sin(a), Math.cos(a));

export function makeCat(seed = 7) {
  const rnd = dice(seed * 31 + 11), span = (a, b) => a + rnd() * (b - a);
  let a = span(0, TAU), r = CAT.walk, y = 0, turn = 0, now = 0, phase = 0;
  let doing = null;   // {kind, until | to, ...}
  const show = {x: 0, y: 0, z: 0, turn: 0, pose: 'sit', step: 0, tail: 0};

  function next() {
    const roll = rnd(), onRim = r < (CAT.walk + CAT.rim) / 2;
    if (onRim) return doing = rnd() < 0.5 ? {kind: 'sit', until: now + span(4, 9)} : {kind: 'hop', from: CAT.rim, to: CAT.walk, t: 0};
    // At the front the Smiskis cross its ring on the way to the rim's seats,
    // so it only walks there, and stops at the back.
    const deg = (wrap(a) / DEG + 360) % 360;
    if (deg < CAT.rest[0] || deg > CAT.rest[1]) return doing = {kind: 'walk', to: a + wrap(span(...CAT.rest) * DEG - a)};
    if (roll < 0.45) {
      // Walk a part of the way round, one way or the other.
      const go = span(0.6, 2.4) * (rnd() < 0.5 ? -1 : 1);
      return doing = {kind: 'walk', to: a + go};
    }
    if (roll < 0.62) return doing = {kind: 'sit', until: now + span(4, 10)};
    if (roll < 0.76) return doing = {kind: 'wash', until: now + span(3, 6)};
    if (roll < 0.86) return doing = {kind: 'nap', until: now + span(10, 22)};
    // Up on the back of the rim: first round to it, then the hop.
    const [lo, hi] = CAT.back, goal = span(lo, hi) * DEG;
    return doing = {kind: 'walk', to: a + wrap(goal - a), then: 'up'};
  }

  function step(dt) {
    dt = Math.min(dt, 0.1);
    now += dt;
    if (!doing) next();
    let pose = doing.kind, moving = false;
    if (doing.kind === 'walk') {
      const left = doing.to - a, go = Math.sign(left) * Math.min(Math.abs(left), CAT.speed * dt / r);
      a += go; moving = true;
      // Its nose points along the ring, the way it walks.
      turn = a + (go >= 0 ? Math.PI / 2 : -Math.PI / 2);
      if (Math.abs(doing.to - a) < 1e-6) doing = doing.then === 'up' ? {kind: 'hop', from: CAT.walk, to: CAT.rim, t: 0} : null;
    } else if (doing.kind === 'hop') {
      // Half a second: in (or out) to the rim, in an arc over the wall.
      doing.t = Math.min(1, doing.t + dt / 0.5);
      const k = doing.t, up = doing.to < doing.from;
      r = doing.from + (doing.to - doing.from) * k;
      y = (up ? k : 1 - k) * SEAT + Math.sin(Math.PI * k) * 0.22;
      turn = a + (up ? Math.PI : 0);   // it faces the way it hops
      pose = 'walk'; moving = true;
      if (k >= 1) { r = doing.to; y = up ? SEAT : 0; turn = a; doing = up ? {kind: 'sit', until: now + span(6, 14)} : null; }
    } else if (now >= doing.until) doing = null;
    if (moving) phase += dt * 6;
    if (doing && doing.kind === 'sit' && r < CAT.walk) turn = a;   // on the rim it looks out, away from the water
    const p = spot(a, r);
    show.x = p.x; show.z = p.z; show.y = y; show.turn = turn; show.pose = pose;
    show.step = moving ? phase : 0;
    show.tail = Math.sin(now * (pose === 'nap' ? 0.8 : 2.2)) * (pose === 'nap' ? 0.1 : 0.35);
  }
  step(0.001);
  // `tick` moves only the cat's clock on: a page that draws the server's
  // town (mirror.js) still has a cat that washes and breathes.
  return {show, step, tick: dt => { now += dt; }, time: () => now, where: () => ({a: wrap(a), r, y})};
}
