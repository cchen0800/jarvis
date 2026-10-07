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
//   view.set({turn, tilt, zoom})  put it somewhere (what a phone would send)
//   view.haze()            [from, to]: how far from the camera the sea starts
//                          to fade into the sky, and where it is gone
//   view.horizon()         how far down the picture that far edge of the sea
//                          is: 0 is the top, 1 the bottom
import * as THREE from 'three';
import {ORBIT, SEA, MIDDLE, extent} from './plan.js';

const DEG = Math.PI / 180, clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export function makeOrbit(aspect, {turn = 0, tilt = ORBIT.tilt, zoom = 1, spin = ORBIT.turn} = {}) {
  const camera = new THREE.PerspectiveCamera(ORBIT.lens, aspect, 20, 2000);
  const at = {turn, tilt, zoom}, aim = new THREE.Vector3(), v = new THREE.Vector3();
  const points = extent().map(p => new THREE.Vector3(...p)), lens = Math.tan(ORBIT.lens * DEG / 2);
  let held = 0;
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
  const behind = () => {
    const a = at.turn * DEG, x = -Math.sin(a), z = -Math.cos(a);
    return points.reduce((far, p) => p.y === SEA ? Math.max(far, (p.x - MIDDLE[0]) * x + (p.z - MIDDLE[1]) * z) : far, 0);
  };
  // A point of the sea g units behind the middle of the island is this far
  // from the camera, measured along the way the camera looks.
  const deep = g => now[0] + g * Math.cos(at.tilt * DEG) + (now[1] - SEA) * Math.sin(at.tilt * DEG);
  place();
  return {
    camera, at,
    step(dt) {
      if (held > 0) held -= dt;
      else {
        at.turn = (at.turn + spin * dt) % 360;
        const k = Math.min(1, dt * 0.8);
        at.tilt += (tilt - at.tilt) * k; at.zoom += (zoom - at.zoom) * k;
        if (Math.abs(at.tilt - tilt) < 0.02) at.tilt = tilt;
      }
      place();
    },
    push(dTurn, dTilt = 0, times = 1) {
      at.turn += dTurn; at.tilt = clamp(at.tilt + dTilt, 8, 80); at.zoom = clamp(at.zoom * times, 0.7, 3.5);
      held = 8;
      place();
    },
    set(o) {
      if (Number.isFinite(o.turn)) at.turn = o.turn;
      if (Number.isFinite(o.tilt)) at.tilt = clamp(o.tilt, 8, 80);
      if (Number.isFinite(o.zoom)) at.zoom = clamp(o.zoom, 0.7, 3.5);
      held = o.hold ?? 8;
      place();
    },
    haze() { const g = behind(); return [deep(g + ORBIT.haze[0]), deep(g + ORBIT.haze[1])]; },
    horizon() {
      const a = at.turn * DEG, g = behind() + (ORBIT.haze[0] + ORBIT.haze[1]) / 2;
      return (1 - v.set(MIDDLE[0] - Math.sin(a) * g, SEA, MIDDLE[1] - Math.cos(a) * g).project(camera).y) / 2;
    },
    // How big a Smiski that stands in the square is in the picture now, as a
    // share of the picture's height (for a check).
    size(tall) { return (v.set(0, tall, 1.2).project(camera).y - v.set(0, 0, 1.2).project(camera).y) / 2; },
  };
}
