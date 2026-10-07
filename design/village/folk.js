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
import {blob, blobs, paint, FALL} from './ink.js';
import {SIZE, high} from './plan.js';
import {CAT} from './cat.js';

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

export function makeFolk(stamps, life, pal, town = null) {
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
        if (!p.made[key]) p.root.add(p.made[key] = stamps[s.pose](holds ? {...p.who.wear, [holds]: true} : p.who.wear));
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
  const all = camera => { update(camera); if (neko) neko.update(); };
  all();
  return {group, update: all};
}

// Neko, the island's cat (cat.js says where it is and what it does): a small
// ginger cat of a few round shapes, about half as tall as a Smiski. It is not a
// built figure, so it costs a few more draws a frame: 12 small shapes.
const CAT_POSES = {
  //       body: high, tilt, back;  head: high, ahead, down;  legs: front ahead, back fold;  tail lift
  walk:  {by: 0.17, bt: 0,     bz: 0,     hy: 0.27, hz: 0.19, hd: 0,    fz: 0.11,  fold: 0,   tail: 0.9},
  sit:   {by: 0.15, bt: -0.65, bz: -0.05, hy: 0.33, hz: 0.09, hd: -0.1, fz: 0.07,  fold: 1.3, tail: 0.45},
  wash:  {by: 0.15, bt: -0.65, bz: -0.05, hy: 0.31, hz: 0.1,  hd: 0.45, fz: 0.07,  fold: 1.3, tail: 0.45},
  nap:   {by: 0.08, bt: 0,     bz: 0,     hy: 0.1,  hz: 0.18, hd: 0.15, fz: 0.15,  fold: 1.5, tail: 0.05},
};
function makeNeko(cat, pal) {
  const fur = paint('#f2a65a', {shade: '#d07a34'}), pale = paint('#fff3df'), dark = new THREE.MeshBasicMaterial({color: '#2d2a26'});
  const ball = new THREE.SphereGeometry(1, 16, 12), leg = new THREE.CylinderGeometry(0.026, 0.022, 0.15, 8);
  leg.translate(0, -0.075, 0);   // it turns at its top
  const part = (geo, mat, [x, y, z], [sx, sy, sz] = [1, 1, 1]) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.scale.set(sx, sy, sz); return m; };
  const group = new THREE.Group(), root = new THREE.Group();
  group.add(root);
  root.scale.setScalar(CAT.size / 0.42);
  const body = new THREE.Group();
  body.add(part(ball, fur, [0, 0, 0], [0.11, 0.1, 0.19]), part(ball, pale, [0, -0.03, 0.06], [0.08, 0.07, 0.1]));
  const head = new THREE.Group();
  head.add(part(ball, fur, [0, 0, 0], [0.1, 0.088, 0.09]), part(ball, pale, [0, -0.025, 0.06], [0.05, 0.035, 0.04]));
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
  const stem = part(new THREE.CylinderGeometry(0.022, 0.03, 0.22, 8), fur, [0, 0.11, 0]);
  tail.add(stem, part(ball, pale, [0, 0.22, 0], [0.026, 0.026, 0.026]));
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
