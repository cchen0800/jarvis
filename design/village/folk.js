// The Smiskis of the town, shown. life.js says where each one is and what it
// does; this file puts a figure there, in the right pose, on every frame.
//
//   const people = makeFolk(stamps, life, pal, town);   scene.add(people.group);
//   then on every frame, after life.step():   people.update(camera)
//
// `stamps` holds a maker of figures for each pack (pack.js). A Smiski gets a
// figure of a pose the first time it takes that pose, and keeps it: the
// points are shared, so 50 Smiskis in a dozen poses cost little room. A step
// is two pictures shown in turn, and the second foot is the first one as a
// mirror picture.
// The life of the town is flat: it knows where a Smiski is on the map, and
// how high it is over the ground there (a hop, the ramp). This file adds the
// height of the ground itself (high in plan.js): the bank, the beach, the pier.
// Also here: the soft patch on the ground under each one, a small bubble over
// the head of one who talks, cheers or sleeps, and the moving parts of the
// houses (town.js makes them): a door swings open while one walks through
// it, and the windows are lit while somebody is in.
import * as THREE from 'three';
import {blob, blobs, paint, fuse, FALL} from './ink.js';
import {SIZE, high, HILL, SEA} from './plan.js';
import {CAT} from './cat.js';
import {BALL} from './life.js';
import {ITEM} from './items.js';
import {GEAR} from './game.js';
import {dress} from './gear.js';

// A bubble: a small drawing on a see-through square.
const INK = '#2d6b3a';   // the green of the Smiski box's pen line
function bubble(kind) {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  g.fillStyle = '#fffdf6'; g.strokeStyle = INK; g.lineWidth = 5; g.lineJoin = 'round';
  g.beginPath();
  g.moveTo(34, 96); g.lineTo(22, 118); g.lineTo(54, 100);   // the tail, towards the head below
  g.ellipse(64, 58, 54, 44, 0, Math.PI * 0.62, Math.PI * 2.62);
  g.closePath(); g.fill(); g.stroke();
  g.fillStyle = kind === 'cheer' ? '#e4572e' : INK;
  g.textAlign = 'center'; g.textBaseline = 'middle';
  if (kind === 'talk') for (const x of [42, 64, 86]) { g.beginPath(); g.arc(x, 58, 7.5, 0, Math.PI * 2); g.fill(); }
  else { g.font = '900 64px "Nunito", "Arial Rounded MT Bold", "Helvetica Neue", sans-serif'; g.fillText(kind === 'cheer' ? '!' : 'z', 64, 62); }
  const map = new THREE.CanvasTexture(c);
  return new THREE.MeshBasicMaterial({map, transparent: true, depthWrite: false});
}

// `joints` is the joints of each pack's pose (BAKED.anchors), for the things a
// Smiski collects.
export function makeFolk(stamps, life, pal, town = null, joints = null) {
  const group = new THREE.Group(), doors = town ? town.userData.doors : [];
  if (town) group.add(town.userData.moving);
  const shade = blobs(pal.shadow, life.folk.length, 0.7);
  group.add(shade);
  const people = life.folk.map(who => {
    const root = new THREE.Group();
    root.rotation.order = 'YXZ';   // first the turn, then the lean in the Smiski's own directions
    group.add(root);
    return {who, root, made: {}, on: null, wear: who.wear};
  });
  const marks = {talk: bubble('talk'), cheer: bubble('cheer'), nap: bubble('nap')}, square = new THREE.PlaneGeometry(0.62, 0.62);
  const signs = Array.from({length: 14}, () => {
    const m = new THREE.Mesh(square, marks.talk);
    m.layers.set(1); m.renderOrder = 2; m.visible = false;
    group.add(m);
    return m;
  });
  const at = new THREE.Matrix4(), turn = new THREE.Quaternion(), v = new THREE.Vector3(), wide = new THREE.Vector3();

  // `camera`: a bubble turns to face it.
  function update(camera) {
    let used = 0;
    people.forEach((p, i) => {
      const s = p.who.show;
      // The figure of this pose. One that carries a thing has it on.
      const holds = s.carry && (s.pose === 'carry' || s.pose === 'lug') ? s.carry : '', key = s.pose + holds;
      // A new outfit (a player's Smiski, told by game.js): its figures are made again.
      if (p.wear !== p.who.wear) {
        for (const m of Object.values(p.made)) p.root.remove(m);
        p.made = {}; p.on = null; p.wear = p.who.wear;
      }
      if (p.on !== key) {
        if (p.on) p.made[p.on].visible = false;
        if (!p.made[key]) {
          const figure = stamps[s.pose](holds ? {...p.who.wear, [holds]: true} : p.who.wear), things = p.who.wear && p.who.wear[GEAR];
          p.root.add(p.made[key] = things && joints ? dress(figure, joints[s.pose], s.pose, things.map(id => ITEM[id]).filter(Boolean)) : figure);
        }
        p.made[key].visible = true;
        p.on = key;
      }
      p.root.visible = !s.hidden;
      const land = high(s.x, s.z);
      p.root.position.set(s.x, land + s.y, s.z);
      p.root.rotation.set(s.lean, s.turn, s.roll);
      p.root.scale.set(s.flip ? -SIZE : SIZE, SIZE * s.squash, SIZE);
      // Its patch on the ground: smaller while it is in the air.
      const floor = land + life.ground(s.x, s.z), k = s.hidden ? 0 : 1 / (1 + Math.max(0, land + s.y - floor) * 1.6);
      shade.setMatrixAt(i, at.compose(v.set(s.x + FALL[0] * 0.16, floor + 0.02, s.z + FALL[1] * 0.16), turn, wide.set(k * 1.7, 1, k * 1.35)));
      if (s.bubble && !s.hidden && used < signs.length) {
        const m = signs[used++];
        m.material = marks[s.bubble];
        m.position.set(s.x, land + s.y + s.high + 0.42, s.z);
        if (camera) m.quaternion.copy(camera.quaternion);
        m.scale.setScalar(1 + 0.05 * Math.sin(life.time() * 7 + i));
        m.visible = true;
      }
    });
    for (let k = used; k < signs.length; k++) signs[k].visible = false;
    shade.instanceMatrix.needsUpdate = true;
    doors.forEach((d, i) => {
      const s = life.doors[i], o = s.open * s.open * (3 - 2 * s.open);
      d.hinge.rotation.y = -1.75 * o;   // it swings out, towards the front
      for (const m of d.lit) m.visible = s.inside > 0;
    });
  }
  const neko = life.cat ? makeNeko(life.cat, pal) : null;
  if (neko) group.add(neko.group);
  const kickball = life.ball ? makeBall(life.ball, pal) : null;
  if (kickball) group.add(kickball.group);
  const all = camera => { update(camera); if (neko) neko.update(); if (kickball) kickball.update(); };
  all();
  return {group, update: all};
}

// TJ, the island's cat (cat.js says where it is and what it does), drawn as
// Chris's own cat (design/village/story/tj/): white and fluffy, a black cap on
// the head that leaves the forehead white, one black patch across the back,
// and a bushy black tail. A few round shapes, about half as tall as a Smiski.
// It is not a built figure, so it costs a few more draws a frame: 14 small
// shapes, as many as the ginger cat it replaced.
export const TJ_COAT = {fur: '#f7f4ee', shade: '#d6d0c6', black: '#2a2724'};
const CAT_POSES = {
  //       body: high, tilt, back;  head: high, ahead, down;  legs: front ahead, back fold;  tail lift
  walk:  {by: 0.17, bt: 0,     bz: 0,     hy: 0.27, hz: 0.19, hd: 0,    fz: 0.11,  fold: 0,   tail: 0.9},
  sit:   {by: 0.15, bt: -0.65, bz: -0.05, hy: 0.33, hz: 0.09, hd: -0.1, fz: 0.07,  fold: 1.3, tail: 0.45},
  wash:  {by: 0.15, bt: -0.65, bz: -0.05, hy: 0.31, hz: 0.1,  hd: 0.45, fz: 0.07,  fold: 1.3, tail: 0.45},
  nap:   {by: 0.08, bt: 0,     bz: 0,     hy: 0.1,  hz: 0.18, hd: 0.15, fz: 0.15,  fold: 1.5, tail: 0.05},
};
function makeNeko(cat, pal) {
  const fur = paint(TJ_COAT.fur, {shade: TJ_COAT.shade}), black = paint(TJ_COAT.black), dark = new THREE.MeshBasicMaterial({color: '#2d2a26'});
  const ball = new THREE.SphereGeometry(1, 16, 12), leg = new THREE.CylinderGeometry(0.026, 0.022, 0.15, 8);
  leg.translate(0, -0.075, 0);   // it turns at its top
  const part = (geo, mat, [x, y, z], [sx, sy, sz] = [1, 1, 1]) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.scale.set(sx, sy, sz); return m; };
  const named = (name, m) => { m.name = name; return m; };
  const group = new THREE.Group(), root = new THREE.Group();
  group.add(root);
  root.scale.setScalar(CAT.size / 0.42);
  const body = new THREE.Group();
  // A round, wide body; the patch pokes out of its back and both sides.
  body.add(part(ball, fur, [0, 0, 0], [0.12, 0.105, 0.19]), named('patch', part(ball, black, [0, 0.035, -0.035], [0.118, 0.08, 0.075])));
  const head = new THREE.Group();
  // The cap sits up and back, so it covers the crown and the back of the head and the face stays white.
  head.add(part(ball, fur, [0, 0, 0], [0.1, 0.088, 0.09]), named('cap', part(ball, black, [0, 0.032, -0.022], [0.098, 0.066, 0.08])));
  for (const s of [-1, 1]) {
    const ear = part(new THREE.ConeGeometry(0.035, 0.075, 4), fur, [s * 0.055, 0.08, -0.005]);
    ear.rotation.z = -s * 0.25;
    head.add(ear, part(ball, dark, [s * 0.038, 0.012, 0.079], [0.013, 0.017, 0.01]));
  }
  const legs = [[-1, 1], [1, 1], [-1, -1], [1, -1]].map(([sx, sz]) => {
    const g = new THREE.Group();
    g.add(new THREE.Mesh(leg, fur));
    g.userData = {sx, sz};
    return g;
  });
  const tail = new THREE.Group();
  const stem = named('tail', part(new THREE.CylinderGeometry(0.036, 0.042, 0.22, 8), black, [0, 0.11, 0]));
  tail.add(stem, part(ball, black, [0, 0.22, 0], [0.04, 0.045, 0.04]));   // bushy, as thick as a fox's
  root.add(body, head, tail, ...legs);
  const shade = blob(pal.shadow, 0.3, 0.42, 0.45);
  group.add(shade);

  function update() {
    const s = cat.show, p = CAT_POSES[s.pose] || CAT_POSES.sit, land = high(s.x, s.z), y = land + s.y;
    root.position.set(s.x, y, s.z);
    root.rotation.y = s.turn;
    const bob = s.step ? Math.abs(Math.sin(s.step)) * 0.012 : s.pose === 'nap' ? Math.sin(cat.time() * 1.6) * 0.004 : 0;
    body.position.set(0, p.by + bob, p.bz);
    body.rotation.x = p.bt;
    head.position.set(0, p.hy + bob, p.hz);
    head.rotation.x = p.hd + (s.pose === 'wash' ? Math.sin(cat.time() * 5) * 0.12 : 0);
    for (const g of legs) {
      const {sx, sz} = g.userData, front = sz > 0;
      g.position.set(sx * 0.055, front ? 0.15 : p.by - 0.01, front ? p.fz : -0.12);
      g.rotation.set(front ? Math.sin(s.step + (sx > 0 ? Math.PI : 0)) * 0.5 : p.fold + Math.sin(s.step + (sx > 0 ? 0 : Math.PI)) * 0.5, 0, 0);
      g.visible = s.pose !== 'nap';   // asleep it lies as a loaf, its legs tucked in
    }
    // Washing: the left front paw comes up to the face.
    if (s.pose === 'wash') { legs[0].rotation.x = -2.5 + Math.sin(cat.time() * 5) * 0.2; legs[0].position.y = 0.22; }
    tail.position.set(0, p.by + 0.03, p.bz - 0.17);
    tail.rotation.set(p.tail - 1.4, s.tail, 0);   // 0 lies flat behind it, 1.4 stands straight up
    shade.position.set(s.x, land + 0.021, s.z);
    shade.visible = s.y < 0.05;
  }
  return {group, update};
}

// The ball in the park (life.js `ball`): half blue, half white, so a roll
// shows. Three draws a frame, and while it lies still they move nothing.
const BALL_PAINT = {top: '#3f86e0', low: '#f7f4ee'};
function makeBall(ball, pal) {
  const group = new THREE.Group(), spin = new THREE.Group(), r = BALL.r;
  for (const [color, from] of [[BALL_PAINT.top, 0], [BALL_PAINT.low, Math.PI / 2]]) spin.add(new THREE.Mesh(new THREE.SphereGeometry(r, 14, 6, 0, Math.PI * 2, from, Math.PI / 2), paint(color)));
  group.add(spin);
  const shade = blob(pal.shadow, r * 2.6, r * 2.6, 0.4);
  group.add(shade);
  const axis = new THREE.Vector3();
  let was = null;
  function update() {
    if (was === ball.spin) return;   // it lies still: nothing to move
    was = ball.spin;
    const land = high(ball.x, ball.z);
    spin.position.set(ball.x, land + r, ball.z);
    spin.quaternion.setFromAxisAngle(axis.set(ball.az, 0, -ball.ax), ball.spin);
    shade.position.set(ball.x, land + 0.021, ball.z);
  }
  return {group, update};
}

// The far hill: the giant TJ asleep out at sea, in the same coat as the small
// one (HOW.md, "TJ in two sizes"). He lies with his head on his paws, a
// turtle's shell on his back with four small trees, a black patch round the
// shell's foot, and his bushy black tail in the water. It is built once and
// fused into five shapes (the body, the head, one ear, one eye, the tail), so
// it costs five draws a frame and no work while it lies still; the four parts
// move on his day (`poseHill`). Its place is `HILL` in plan.js. The page hides it on the days
// the message says it is gone (`hill.here`).
export function makeHill() {
  const hill = new THREE.Group(), add = (geo, m, x, y, z, sx = 1, sy = 1, sz = 1) => {
    const o = new THREE.Mesh(geo, m);
    o.position.set(x, y, z); o.scale.set(sx, sy, sz);
    hill.add(o);
    return o;
  };
  const fur = paint(TJ_COAT.fur, {shade: TJ_COAT.shade}), black = paint(TJ_COAT.black);
  const shell = paint('#7d9a5e', {shade: '#56703f'}), leaf = paint('#3f7a45'), wood = paint('#7a5a3a');
  const ball = r => new THREE.SphereGeometry(r, 28, 16);
  // A part that moves on its day (FS002d): a group that turns about `at`, a
  // point on the hill. Its shapes take the hill's own places, like `add`.
  const part = (to, at) => {
    const g = new THREE.Group(), from = to.userData.at || [0, 0, 0];
    g.userData.at = at;
    g.position.set(at[0] - from[0], at[1] - from[1], at[2] - from[2]);
    to.add(g);
    g.put = (geo, m, x, y, z, sx = 1, sy = 1, sz = 1) => {
      const o = new THREE.Mesh(geo, m);
      o.position.set(x - at[0], y - at[1], z - at[2]); o.scale.set(sx, sy, sz);
      g.add(o);
      return o;
    };
    return g;
  };
  // Fused alone, so a fuse round it leaves it a part that can still turn.
  const keep = g => { fuse(g); g.userData.alone = true; return g; };
  // The long body, half under the water, and his paws in front with the head on them.
  add(ball(1), fur, 0, 0, 0, 2.2, 0.8, 1.15);
  for (const z of [-0.45, 0.45]) add(ball(0.42), fur, 2.75, -0.35, z, 1.5, 0.6, 0.85);
  // The head lifts from the neck, and holds one ear and one eye that move alone.
  const head = part(hill, [1.8, 0.05, 0]), ear = part(head, [2.15, 0.8, -0.42]), eye = part(head, [3.05, 0.36, 0.26]);
  head.put(ball(0.78), fur, 2.35, 0.32, 0, 1, 0.86, 1.05);
  // The black cap over the back of the head, and his ears in it.
  const cap = head.put(new THREE.SphereGeometry(0.8, 28, 12, 0, Math.PI * 2, 0, 1.05), black, 2.3, 0.33, 0, 1, 0.88, 1.06);
  cap.rotation.z = 0.55;
  // The moving ear and eye are on his -z side, the side the camera sees.
  ear.put(new THREE.ConeGeometry(0.24, 0.42, 12), black, 2.15, 0.98, -0.42).rotation.x = -0.42 * 0.55;
  head.put(new THREE.ConeGeometry(0.24, 0.42, 12), black, 2.15, 0.98, 0.42).rotation.x = 0.42 * 0.55;
  // Eyes shut: two short dark lines on the white face.
  head.put(ball(0.09), black, 3.05, 0.36, -0.26, 0.5, 0.35, 1.5);
  eye.put(ball(0.09), black, 3.05, 0.36, 0.26, 0.5, 0.35, 1.5);
  keep(ear); keep(eye); keep(head);
  // The black patch round the shell's foot, then the shell, then its trees.
  add(ball(1), black, -0.35, 0.42, 0, 1.68, 0.5, 1.1);
  add(new THREE.SphereGeometry(1, 28, 12, 0, Math.PI * 2, 0, Math.PI / 2), shell, -0.35, 0.55, 0, 1.55, 0.95, 1.0);
  for (const [x, z, s] of [[-0.9, -0.25, 1], [-0.15, 0.3, 0.8], [0.4, -0.2, 0.9], [-1.5, 0.25, 0.7]]) {
    add(new THREE.CylinderGeometry(0.05, 0.07, 0.3, 8), wood, x, 1.35, z);
    add(new THREE.ConeGeometry(0.3 * s, 0.75 * s, 12), leaf, x, 1.5 + 0.375 * s, z);
  }
  // The bushy black tail, lying in the water behind him.
  const tail = part(hill, [-1.9, -0.3, 0]);
  for (const [x, z, r] of [[-2.2, 0.15, 0.42], [-2.75, 0.5, 0.46], [-3.2, 1.0, 0.44], [-3.4, 1.55, 0.38]]) tail.put(ball(r), black, x, -0.3, z, 1.2, 0.7, 1.2);
  keep(tail);
  fuse(hill);
  hill.position.set(HILL.x, SEA, HILL.z);
  hill.rotation.y = HILL.turn;
  hill.scale.setScalar(HILL.size);
  hill.userData.parts = {head, ear, eye, tail};
  return hill;
}

// The far hill's one move on its day (FS002d), `k` of the way in: 0 is at
// rest. An ear turns, one eye opens (a cat's hello), the tail sweeps through
// the water, or the head lifts. Every other part stays at rest.
export function poseHill(hill, does, k) {
  const {head, ear, eye, tail} = hill.userData.parts;
  // The ear tips out to the side, the way a cat turns one to listen. The
  // camera looks along his length, so a turn about z would not show.
  ear.rotation.x = does === 'ear' ? -1.3 * k : 0;
  // The shut eye, a short line, opens to a round dark eye and shuts again.
  eye.scale.y = does === 'eye' ? 1 + 4.5 * k : 1;
  // The tail lifts out of the water as it sweeps, so it shows over his back.
  tail.rotation.x = does === 'tail' ? -0.7 * k : 0;
  tail.rotation.y = does === 'tail' ? 0.5 * k : 0;
  // The head comes up off the paws, and tips up a little.
  head.position.y = head.userData.at[1] + (does === 'head' ? 0.7 * k : 0);
  head.rotation.z = does === 'head' ? 0.35 * k : 0;
}
