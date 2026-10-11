// The camera of the Smiski island. It circles the island, slowly, and looks
// down on it. Chris, 2026-10-06: "the view is always slowly rotating around
// the island", and later a phone control "where I can move around the island
// and look freely like it's like an orb". So the camera is three numbers
// that anything may change: how far round it is, how far down it looks, and
// how close it is. The numbers it starts with are ORBIT in plan.js.
//
// The island is long. So for each place round it, this file works out how
// near the camera can be with the whole island still in the picture (near
// when it sees the long side, further when it looks along it), and how high
// it must aim. The island then fills the picture all the way round.
//
//   const view = makeOrbit(16 / 9);     view.camera
//   view.step(seconds)     each frame: it turns on. After a hand moved it, it
//                          waits a few seconds, then goes back to its own
//                          height and distance and turns on from where it is.
//   view.push(turn, tilt, zoom)   move it by hand: degrees round, degrees
//                          down, and times closer (1 leaves it)
//   view.set({turn, tilt, zoom})  send it somewhere (what a phone would send);
//                          with `now: true` it is there at once (for a picture);
//                          with `quick: true` it goes straight there in about
//                          a tenth of a second (a drag on the phone's pad, QUICK)
//   view.at                where the camera is now; view.goal where it is going
// A hand or a phone never moves the camera itself. It moves the goal, and
// the camera follows the goal each frame, speeding up and slowing down
// gently (EASE), so a look from the phone 10 times a second never shows
// as a jump. camera_check.mjs films it to prove that.
//   view.haze()            [from, to]: how far from the camera the sea starts
//                          to fade into the sky, and where it is gone
//   view.horizon()         how far down the picture that far edge of the sea
//                          is: 0 is the top, 1 the bottom
//   view.find(spot, wait)  fly close to a Smiski, stay (on while `wait()` is
//                          true), and fly back (close.js);
//                          `spot()` gives its feet each frame
//   view.fly([x, y, z])    fly to a place on the map, stay, and fly back
//                          (T029); from where the camera is, even mid-flight
//                          A look or a push while it flies or stays turns
//                          the camera round that place instead (F005); 8
//                          seconds after the last, it flies back
//   view.follow(spot, wait)  follow the Smiski the stick walks (T031d):
//                          close.js FOLLOW, while `wait()` is true and 8
//                          seconds after; a new push keeps the same flight
//   view.busy()            true while the close camera flies or stays
//   view.closeness()       how far in it is: 0 on the circle, 1 close
//   view.closePose()       the close camera's pose, or null on the circle
// The web page's hands (app.js) move it at once, with no glide, as a game
// does (Chris, 2026-10-08: "react instantly to my swipe ... PUBG mobile
// level of control"):
//   view.look(turn, tilt)  degrees round and down, there in this same frame
//   view.zoom(times)       come closer (over 1) or go back (under 1), at once
//   view.ride(spot)        the game camera: it rides behind the Smiski your
//                          stick walks, at the turn and tilt only your hand
//                          gives it, and moves with it; RIDE.idle seconds
//                          after the last push or look it flies back up
import * as THREE from 'three';
import {ORBIT, SEA, MIDDLE, extent, high} from './plan.js';
import {makeClose, makeBack, round, eye, inside, blend, PLACE, FOLLOW} from './close.js';

const DEG = Math.PI / 180, clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// How the camera follows its goal: it would close the gap at `rate` times
// the gap a second, and its speed changes by at most `turn` degrees a
// second each second round and down, and `zoom` (times closer, counted as a
// power of e) a second each second. Lower is softer and slower.
export const EASE = {rate: 6, turn: 45, zoom: 0.6};
// A drag or a pinch on the phone's pad (`set` with `quick`). Chris,
// 2026-10-10: "the pinch and the view is not as snappy as it is in the web
// browser". The glide above gains speed slowly: a quarter turn or a pinch
// to 3 times took about 3 seconds. A look from the phone comes up to 20
// times a second, so the camera goes from where it is to the newest look
// in a straight line, in the time between the last two looks (held to
// `least` and `most` seconds; `first` for the first look of a drag). A
// finger at a steady speed gives a steady camera, one look behind, and
// the camera stops where the finger stopped, with no slide after.
export const QUICK = {least: 0.04, most: 0.16, first: 0.07};
// The game camera (`ride`): how far behind the Smiski it starts, in units on
// a wide screen (a tall phone sees a narrower slice, so it stands further
// back), how high over the feet it looks, its tilt to start with and the
// least and most a hand may give it (under `low` the picture would show the
// sky, where the sea's far edge is made for the circle), how near and far a
// pinch may take it, how many seconds the flight down takes, and how long
// with no push and no look before it flies back up to the circle.
export const RIDE = {far: 16, up: 0.7, tilt: 26, low: 12, high: 78, near: 6, farthest: 48, fly: 0.45, idle: 30};
// One step of one number toward its goal: [new value, new speed].
export function follow(value, speed, goal, most, dt) {
  const gap = goal - value, want = Math.sign(gap) * Math.min(EASE.rate * Math.abs(gap), Math.sqrt(2 * most * Math.abs(gap)));
  speed += clamp(want - speed, -most * dt, most * dt);
  return [value + speed * dt, speed];
}

export function makeOrbit(aspect, {turn = 0, tilt = ORBIT.tilt, zoom = 1, spin = ORBIT.turn} = {}) {
  const camera = new THREE.PerspectiveCamera(ORBIT.lens, aspect, 20, 2000);
  const at = {turn, tilt, zoom}, goal = {turn, tilt, zoom}, speed = {turn: 0, tilt: 0, zoom: 0}, aim = new THREE.Vector3(), v = new THREE.Vector3();
  const points = extent().map(p => new THREE.Vector3(...p)), lens = Math.tan(ORBIT.lens * DEG / 2);
  let held = 0, flight = null, closeness = 0, pose = null;   // pose: the flight's last place
  let quick = null, clock = 0, lastQuick = -9;   // quick: {from, t, span}, a look from the phone's pad on its way
  // While a flight is on, `at` says where the flight has the camera (so a
  // drag starts there, game.js `lookFrom`), and `rest` is the circle's own
  // place, which waits. `focus` is the place a hand turns the camera round.
  let rest = null, focus = null;
  // The game camera while it is on: {spot, aim (the point it looks at, a
  // hair behind the feet, so a small jump does not shake the picture), far,
  // from (the pose it flew down from), t (seconds since), idle (seconds since
  // the last push or look)}. Its turn and tilt are `at`'s.
  let riding = null;
  // Where the camera is on the circle, as close.js `eye` with the aim over
  // the middle of the island at `high`.
  const spot = (turnDeg, tiltDeg, far, high) => eye({turn: turnDeg, tilt: tiltDeg, far, aim: [MIDDLE[0], high, MIDDLE[1]]});
  function put(turnDeg, tiltDeg, far, high) {
    aim.set(MIDDLE[0], high, MIDDLE[1]);   // the camera circles the middle of the island
    camera.position.set(...spot(turnDeg, tiltDeg, far, high));
    camera.lookAt(aim);
    camera.updateMatrixWorld();
  }
  // How far to the side the points reach in the picture, and their lowest and
  // highest place in it (the picture goes from -1 to 1 each way).
  function reach() {
    let side = 0, low = 1, top = -1;
    for (const p of points) { v.copy(p).project(camera); side = Math.max(side, Math.abs(v.x)); low = Math.min(low, v.y); top = Math.max(top, v.y); }
    return [side, low, top];
  }
  // For one place round the island: the nearest the camera can be, and how
  // high it aims, so that every point is inside the share of the picture
  // that ORBIT.fill allows.
  function fit(turnDeg, tiltDeg) {
    const {side, top, bottom} = ORBIT.fill, up = 1 - 2 * top, down = 1 - 2 * bottom;
    let near = 25, far = 700, high = 0;
    for (let i = 0; i < 20; i++) {
      const d = (near + far) / 2;
      for (let j = 0; j < 3; j++) {
        put(turnDeg, tiltDeg, d, high);
        const [, low, tip] = reach();
        high += ((low + tip) / 2 - (up + down) / 2) * d * lens / Math.cos(tiltDeg * DEG);
      }
      put(turnDeg, tiltDeg, d, high);
      const [wide, low, tip] = reach();
      if (wide <= side && tip - low <= up - down) far = d; else near = d;
    }
    return [far, high];
  }
  // That, for every 5 degrees round at the camera's own tilt, made smooth so
  // the camera glides in and out.
  const STEP = 5, N = 360 / STEP;
  const makeTable = () => {
    let t = Array.from({length: N}, (_, i) => fit(i * STEP, tilt));
    for (let pass = 0; pass < 3; pass++) t = t.map((_, i) => [0, 1].map(k => [-2, -1, 0, 1, 2].reduce((sum, o, j) => sum + t[(i + o + N) % N][k] * [1, 2, 3, 2, 1][j], 0) / 9));
    return t;
  };
  let table = makeTable();
  const fromTable = turnDeg => {
    const f = ((turnDeg % 360) + 360) % 360 / STEP, i = Math.floor(f) % N, t = f - Math.floor(f), a = table[i], b = table[(i + 1) % N];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  };
  let now = [100, 0];   // how far the camera is, and how high it aims
  // A deep pinch, or a pinch and a tilt down, would take the camera into the
  // ground or a house (F010). It goes up over them instead: `lift` degrees
  // more tilt, eased toward what clears them by LIFT.pad, and never less than
  // what keeps it LIFT.low over the ground and out of every house. The near
  // clip shrinks with the camera's height over the ground, or it cuts a
  // white hole in the bottom of the picture.
  const LIFT = {low: 3, pad: 2};
  let lift = 0;
  const clears = (k, pad) => {
    const e = spot(at.turn, at.tilt + k, now[0], now[1]);
    return !inside(e, pad) && e[1] > high(e[0], e[2]) + LIFT.low + pad;
  };
  function place() {
    // At its own tilt the camera follows the smooth table. When a hand has
    // tilted it, the fit is worked out for where it is.
    const own = fromTable(at.turn), off = clamp(Math.abs(at.tilt - tilt) / 2, 0, 1);
    const live = off > 0 ? fit(at.turn, at.tilt) : own;
    now = [(own[0] + (live[0] - own[0]) * off) * 1.01 / at.zoom, own[1] + (live[1] - own[1]) * off];
    const most = 85 - at.tilt;
    let want = 0;
    while (want < most && !clears(want, LIFT.pad)) want++;
    lift = Math.min(lift + (want - lift) * 0.2, most);
    while (lift < most && !clears(lift, 0)) lift = Math.min(lift + 1, most);
    put(at.turn, at.tilt + lift, now[0], now[1]);
    const p = camera.position, near = clamp(Math.floor((p.y - high(p.x, p.z)) / 2), 1, 20);
    if (!flight && !focus && camera.near !== near) { camera.near = near; camera.updateProjectionMatrix(); }
  }
  // The way the camera looks, flat on the map, and how far the island reaches
  // that way behind its middle.
  const sky = () => riding ? at : rest || at;   // the game camera turns freely: its own way
  const behind = () => {
    const a = sky().turn * DEG, x = -Math.sin(a), z = -Math.cos(a);
    return points.reduce((far, p) => p.y === SEA ? Math.max(far, (p.x - MIDDLE[0]) * x + (p.z - MIDDLE[1]) * z) : far, 0);
  };
  // A point of the sea g units behind the middle of the island is this far
  // from the camera, measured along the way the camera looks.
  const deep = g => now[0] + g * Math.cos(sky().tilt * DEG) + (now[1] - SEA) * Math.sin(sky().tilt * DEG);
  // Put the camera at a pose of the close camera.
  function show(p) {
    const near = Math.max(1, Math.min(20, p.far / 4));
    if (camera.near !== near) { camera.near = near; camera.updateProjectionMatrix(); }
    camera.position.set(...eye(p)); aim.set(...p.aim); camera.lookAt(aim); camera.updateMatrixWorld();
  }
  // A new flight sets off from where the camera is.
  function start(make) {
    const from = flight || focus || riding ? pose : null;
    // The circle's goal waits where the flight back ends.
    if (focus || riding) { rest = {turn: at.turn, tilt, zoom}; Object.assign(goal, rest); }
    else if (!flight) rest = {turn: at.turn, tilt: at.tilt, zoom: at.zoom};
    focus = null; riding = null; quick = null;
    flight = make(from);
  }
  // The circle's pose now, as close.js writes a pose.
  const circlePose = () => ({turn: at.turn, tilt: at.tilt + lift, far: now[0], aim: [MIDDLE[0], now[1], MIDDLE[1]]});
  // One frame of the game camera. It stands behind the Smiski at the hand's
  // turn and tilt; over the ground and out of a house, it goes up a little
  // (a house between it and the Smiski fades, theme.html). A tall picture
  // sees a narrow slice, so the camera stands further back there.
  function rideStep(dt) {
    const r = riding, s = r.spot(), want = [s[0], s[1] + RIDE.up, s[2]], k = 1 - Math.exp(-30 * dt);
    r.aim = r.aim ? r.aim.map((v, j) => v + (want[j] - v) * k) : want;
    r.idle += dt; r.t += dt;
    let p = {turn: at.turn, tilt: at.tilt, far: r.far * Math.max(1, Math.sqrt(16 / 9 / camera.aspect)), aim: r.aim};
    while (p.tilt < 85 && inside(eye(p))) p.tilt += 1;
    if (r.t < RIDE.fly) { const x = r.t / RIDE.fly; p = blend(r.from, p, x * x * (3 - 2 * x)); }
    closeness = Math.min(1, r.t / RIDE.fly);
    pose = p;
    show(p);
  }
  // A hand while the close camera is on: turn round the place it is at.
  // The goal starts where the camera is, so the hand glides it from there.
  function grab() {
    if (flight && !pose) { flight = null; Object.assign(at, rest); rest = null; }
    else if (flight) { focus = {aim: pose.aim, far: pose.far}; flight = null; closeness = 0; }
    else return;
    Object.assign(goal, at); speed.turn = speed.tilt = speed.zoom = 0;
  }
  // The camera follows its goal one frame, speeding up and slowing down
  // gently. Round the short way; the goal and the camera stay within a turn.
  function glide(dt) {
    if (quick) {
      quick.t += dt;
      const f = quick.from, k = Math.min(1, quick.t / quick.span), round = ((goal.turn - f.turn) % 360 + 540) % 360 - 180;
      at.turn = f.turn + round * k; at.tilt = f.tilt + (goal.tilt - f.tilt) * k;
      at.zoom = Math.exp(Math.log(f.zoom) + (Math.log(goal.zoom) - Math.log(f.zoom)) * k);
      speed.turn = speed.tilt = speed.zoom = 0;
      if (at.turn > 360 || at.turn < 0) { const w = Math.floor(at.turn / 360) * 360; at.turn -= w; goal.turn -= w; f.turn -= w; }
      return;
    }
    const ahead = ((goal.turn - at.turn) % 360 + 540) % 360 - 180;
    let z;
    [at.turn, speed.turn] = follow(at.turn, speed.turn, at.turn + ahead, EASE.turn, dt);
    [at.tilt, speed.tilt] = follow(at.tilt, speed.tilt, goal.tilt, EASE.turn, dt);
    [z, speed.zoom] = follow(Math.log(at.zoom), speed.zoom, Math.log(goal.zoom), EASE.zoom, dt);
    at.zoom = Math.exp(z);
    if (at.turn > 360 || at.turn < 0) { const w = Math.floor(at.turn / 360) * 360; at.turn -= w; goal.turn -= w; }
  }
  const turned = () => { pose = round(at, focus); show(pose); };
  place();
  return {
    camera, at, goal,
    // The picture changed shape (the web page, turned on its side, app.js):
    // the circle fits the island to the new shape. The camera stays where it
    // is until its next step.
    shape(aspect) {
      if (!(aspect > 0) || Math.abs(aspect - camera.aspect) < 1e-3) return;
      const from = camera.position.clone(), facing = camera.quaternion.clone();
      camera.aspect = aspect; camera.updateProjectionMatrix();
      table = makeTable();
      camera.position.copy(from); camera.quaternion.copy(facing); camera.updateMatrixWorld();
    },
    step(dt) {
      clock += dt;
      if (riding) {
        if (riding.idle < RIDE.idle) return rideStep(dt);
        start(from => makeBack(from));
      }
      // While the close camera is on, the circle waits where it is.
      if (focus) {
        if (held > 0) { held -= dt; glide(dt); turned(); return; }
        start(from => makeBack(from));
      }
      if (flight) {
        Object.assign(at, rest);
        speed.turn = speed.tilt = speed.zoom = 0;
        place();
        const p = flight.step(dt, {turn: at.turn, tilt: at.tilt, far: now[0], aim: [MIDDLE[0], now[1], MIDDLE[1]]});
        closeness = p ? p.k : 0;
        pose = p;
        // Close up, the camera sees things nearer than its usual 20.
        if (p) { show(p); Object.assign(at, {turn: p.turn, tilt: p.tilt, zoom: 1}); return; }
        if (camera.near !== 20) { camera.near = 20; camera.updateProjectionMatrix(); }
        flight = null; rest = null;
        Object.assign(goal, at);
      }
      if (held > 0) held -= dt;
      else {
        quick = null;
        goal.turn += spin * dt;
        const k = Math.min(1, dt * 0.8);
        goal.tilt += (tilt - goal.tilt) * k; goal.zoom += (zoom - goal.zoom) * k;
        if (Math.abs(goal.tilt - tilt) < 0.02) goal.tilt = tilt;
      }
      glide(dt);
      if (Math.abs(at.tilt - tilt) < 0.02 && goal.tilt === tilt && Math.abs(speed.tilt) < 0.01) at.tilt = tilt;
      place();
    },
    push(dTurn, dTilt = 0, times = 1) {
      if (riding) { this.look(dTurn, dTilt); this.zoom(times); return; }
      grab(); quick = null;
      // The hand moves the goal, and the camera glides after it, on the
      // circle and round a place it flew to alike.
      goal.turn += dTurn; goal.tilt = clamp(goal.tilt + dTilt, 8, 80); goal.zoom = clamp(goal.zoom * times, 0.7, 3.5);
      held = 8;
      if (focus) turned();
    },
    // A hand on the web page: the camera is there in this same frame. On the
    // game camera it turns round the Smiski; else as `push` does.
    look(dTurn, dTilt = 0) {
      if (riding) {
        at.turn = ((at.turn + dTurn) % 360 + 360) % 360;
        at.tilt = clamp(at.tilt + dTilt, RIDE.low, RIDE.high);
        riding.idle = 0;
        return;
      }
      grab(); quick = null;
      goal.turn += dTurn; goal.tilt = clamp(goal.tilt + dTilt, 8, 80);
      at.turn = goal.turn; at.tilt = goal.tilt; speed.turn = speed.tilt = 0;
      held = 8;
      focus ? turned() : place();
    },
    zoom(times) {
      if (!(times > 0) || times === 1) return;
      if (riding) { riding.far = clamp(riding.far / times, RIDE.near, RIDE.farthest); riding.idle = 0; return; }
      grab();
      goal.zoom = clamp(goal.zoom * times, 0.7, 3.5); at.zoom = goal.zoom; speed.zoom = 0;
      held = 8;
      focus ? turned() : place();
    },
    // The game camera on the Smiski at `spot()`. Called again with each push:
    // it keeps its place and stays on.
    ride(spot) {
      if (riding) { riding.spot = spot; riding.idle = 0; return; }
      const from = flight || focus ? pose : circlePose();
      if (!flight && !focus) rest = {turn: at.turn, tilt, zoom};
      flight = null; focus = null;
      at.tilt = RIDE.tilt; at.zoom = 1;
      speed.turn = speed.tilt = speed.zoom = 0;
      riding = {spot, aim: null, far: RIDE.far, from, t: 0, idle: 0};
    },
    riding: () => !!riding,
    set(o) {
      if (riding) {
        if (Number.isFinite(o.turn)) at.turn = o.turn;
        if (Number.isFinite(o.tilt)) at.tilt = clamp(o.tilt, RIDE.low, RIDE.high);
        return;
      }
      grab();
      if (Number.isFinite(o.turn)) goal.turn = o.turn;
      if (Number.isFinite(o.tilt)) goal.tilt = clamp(o.tilt, 8, 80);
      if (Number.isFinite(o.zoom)) goal.zoom = clamp(o.zoom, 0.7, 3.5);
      held = o.hold ?? 8;
      // A look from the phone's pad goes straight there (QUICK), not by the glide.
      if (o.quick) { quick = {from: {...at}, t: 0, span: clock - lastQuick > 0.5 ? QUICK.first : clamp(clock - lastQuick, QUICK.least, QUICK.most)}; lastQuick = clock; }
      else quick = null;
      // `now` puts the camera there at once, for a picture or a check.
      if (o.now) { Object.assign(at, goal); speed.turn = speed.tilt = speed.zoom = 0; focus ? turned() : place(); }
    },
    find(spot, wait, group = null) { start(from => makeClose(spot, undefined, from, wait, group)); },
    fly(to) { start(from => makeClose(() => to, PLACE, from)); },
    follow(spot, wait) {
      if (flight?.follow && !flight.out()) return;
      start(from => Object.assign(makeClose(spot, FOLLOW, from, wait), {follow: true}));
    },
    busy: () => !!(flight || focus || riding),
    // The close camera's pose ({turn, tilt, far, aim}), or null on the circle.
    closePose: () => (flight || focus || riding) && closeness > 0 ? pose : null,
    closeness: () => closeness,
    haze() { const g = behind(); return [deep(g + ORBIT.haze[0]), deep(g + ORBIT.haze[1])]; },
    horizon() {
      const a = sky().turn * DEG, g = behind() + (ORBIT.haze[0] + ORBIT.haze[1]) / 2;
      return (1 - v.set(MIDDLE[0] - Math.sin(a) * g, SEA, MIDDLE[1] - Math.cos(a) * g).project(camera).y) / 2;
    },
    // How big a Smiski that stands in the square is in the picture now, as a
    // share of the picture's height (for a check).
    size(tall) { return (v.set(0, tall, 1.2).project(camera).y - v.set(0, 0, 1.2).project(camera).y) / 2; },
  };
}
