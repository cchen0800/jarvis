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
//                          with `now: true` it is there at once (for a picture)
//   view.at                where the camera is now; view.goal where it is going
// A hand or a phone never moves the camera itself. It moves the goal, and
// the camera follows the goal each frame, speeding up and slowing down
// gently (EASE), so a look from the phone 10 times a second never shows
// as a jump. camera_check.mjs films it to prove that.
//   view.haze()            [from, to]: how far from the camera the sea starts
//                          to fade into the sky, and where it is gone
//   view.horizon()         how far down the picture that far edge of the sea
//                          is: 0 is the top, 1 the bottom
//   view.find(spot)        fly close to a Smiski, stay, and fly back (close.js);
//                          `spot()` gives its feet each frame
//   view.fly([x, y, z])    fly to a place on the map, stay, and fly back
//                          (T029); from where the camera is, even mid-flight
//                          A look or a push while it flies or stays turns
//                          the camera round that place instead (F005); 8
//                          seconds after the last, it flies back
//   view.busy()            true while the close camera flies or stays
//   view.closeness()       how far in it is: 0 on the circle, 1 close
import * as THREE from 'three';
import {ORBIT, SEA, MIDDLE, extent} from './plan.js';
import {makeClose, makeBack, round, eye, PLACE} from './close.js';

const DEG = Math.PI / 180, clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// How the camera follows its goal: it would close the gap at `rate` times
// the gap a second, and its speed changes by at most `turn` degrees a
// second each second round and down, and `zoom` (times closer, counted as a
// power of e) a second each second. Lower is softer and slower.
export const EASE = {rate: 6, turn: 45, zoom: 0.6};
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
  // While a flight is on, `at` says where the flight has the camera (so a
  // drag starts there, game.js `lookFrom`), and `rest` is the circle's own
  // place, which waits. `focus` is the place a hand turns the camera round.
  let rest = null, focus = null;
  function put(turnDeg, tiltDeg, far, high) {
    const t = tiltDeg * DEG, a = turnDeg * DEG;
    aim.set(MIDDLE[0], high, MIDDLE[1]);   // the camera circles the middle of the island
    camera.position.set(MIDDLE[0] + Math.sin(a) * Math.cos(t) * far, high + Math.sin(t) * far, MIDDLE[1] + Math.cos(a) * Math.cos(t) * far);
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
  let table = Array.from({length: N}, (_, i) => fit(i * STEP, tilt));
  for (let pass = 0; pass < 3; pass++) table = table.map((_, i) => [0, 1].map(k => [-2, -1, 0, 1, 2].reduce((sum, o, j) => sum + table[(i + o + N) % N][k] * [1, 2, 3, 2, 1][j], 0) / 9));
  const fromTable = turnDeg => {
    const f = ((turnDeg % 360) + 360) % 360 / STEP, i = Math.floor(f) % N, t = f - Math.floor(f), a = table[i], b = table[(i + 1) % N];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  };
  let now = [100, 0];   // how far the camera is, and how high it aims
  function place() {
    // At its own tilt the camera follows the smooth table. When a hand has
    // tilted it, the fit is worked out for where it is.
    const own = fromTable(at.turn), off = clamp(Math.abs(at.tilt - tilt) / 2, 0, 1);
    const live = off > 0 ? fit(at.turn, at.tilt) : own;
    now = [(own[0] + (live[0] - own[0]) * off) * 1.01 / at.zoom, own[1] + (live[1] - own[1]) * off];
    put(at.turn, at.tilt, now[0], now[1]);
  }
  // The way the camera looks, flat on the map, and how far the island reaches
  // that way behind its middle.
  const sky = () => rest || at;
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
    const from = flight || focus ? pose : null;
    // The circle's goal waits where the flight back ends.
    if (focus) { rest = {turn: at.turn, tilt, zoom}; Object.assign(goal, rest); }
    else if (!flight) rest = {turn: at.turn, tilt: at.tilt, zoom: at.zoom};
    focus = null;
    flight = make(from);
  }
  // A hand while the close camera is on: turn round the place it is at.
  function grab() {
    if (flight && !pose) { flight = null; Object.assign(at, rest); rest = null; return; }
    if (flight) { focus = {aim: pose.aim, far: pose.far}; flight = null; closeness = 0; }
  }
  const turned = () => { pose = round(at, focus); show(pose); };
  place();
  return {
    camera, at, goal,
    step(dt) {
      // While the close camera is on, the circle waits where it is.
      if (focus) {
        if (held > 0) { held -= dt; turned(); return; }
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
      }
      if (held > 0) held -= dt;
      else {
        goal.turn += spin * dt;
        const k = Math.min(1, dt * 0.8);
        goal.tilt += (tilt - goal.tilt) * k; goal.zoom += (zoom - goal.zoom) * k;
        if (Math.abs(goal.tilt - tilt) < 0.02) goal.tilt = tilt;
      }
      // Round the short way; the goal and the camera stay within a turn.
      const ahead = ((goal.turn - at.turn) % 360 + 540) % 360 - 180;
      let z;
      [at.turn, speed.turn] = follow(at.turn, speed.turn, at.turn + ahead, EASE.turn, dt);
      [at.tilt, speed.tilt] = follow(at.tilt, speed.tilt, goal.tilt, EASE.turn, dt);
      [z, speed.zoom] = follow(Math.log(at.zoom), speed.zoom, Math.log(goal.zoom), EASE.zoom, dt);
      at.zoom = Math.exp(z);
      if (Math.abs(at.tilt - tilt) < 0.02 && goal.tilt === tilt && Math.abs(speed.tilt) < 0.01) at.tilt = tilt;
      if (at.turn > 360 || at.turn < 0) { const w = Math.floor(at.turn / 360) * 360; at.turn -= w; goal.turn -= w; }
      place();
    },
    push(dTurn, dTilt = 0, times = 1) {
      grab();
      // Round a place it flew to, the hand turns the camera itself; on the
      // circle it moves the goal, and the camera glides after it.
      const to = focus ? at : goal;
      to.turn += dTurn; to.tilt = clamp(to.tilt + dTilt, 8, 80); to.zoom = clamp(to.zoom * times, 0.7, 3.5);
      held = 8;
      if (focus) turned();
    },
    set(o) {
      grab();
      const to = focus ? at : goal;
      if (Number.isFinite(o.turn)) to.turn = o.turn;
      if (Number.isFinite(o.tilt)) to.tilt = clamp(o.tilt, 8, 80);
      if (Number.isFinite(o.zoom)) to.zoom = clamp(o.zoom, 0.7, 3.5);
      held = o.hold ?? 8;
      if (focus) turned();
      // `now` puts the camera there at once, for a picture or a check.
      else if (o.now) { Object.assign(at, goal); speed.turn = speed.tilt = speed.zoom = 0; place(); }
    },
    find(spot) { start(from => makeClose(spot, undefined, from)); },
    fly(to) { start(from => makeClose(() => to, PLACE, from)); },
    busy: () => !!(flight || focus),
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
