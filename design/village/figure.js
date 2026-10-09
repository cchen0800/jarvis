// Bare Smiskis on a plain colour, drawn in one of the looks of ink.js.
//
//   show(canvas, {look: 'soft', figures: [{pose: 'hug', turn: -14, look: [-4, 19]}]})
//
// Each figure has a pose, a turn of the whole body in degrees, and a `look`
// (turn and tilt of the head). `gear` is the things it has on that are not
// clothing (items of items.js; gear.js hangs them on it). The camera moves
// back until every figure fits, so nothing is cut off.
import * as THREE from 'three';
import {paint, blob, draw} from './ink.js';
import {makeSmiski, anchors, POSES, SKIN, SKIN_SHADE, FACE} from './smiski.js';
import {dress} from './gear.js';

const CORAL = '#e78467';   // the colour of the box

export function show(canvas, {look = 'soft', figures, bg = CORAL, gap = 0.62, room = 1.16}) {
  const W = canvas.clientWidth, H = canvas.clientHeight;
  const renderer = new THREE.WebGLRenderer({canvas, antialias: false, preserveDrawingBuffer: true});
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  renderer.setPixelRatio(2);
  renderer.setSize(W, H, false);
  renderer.setClearColor(bg, 1);

  const scene = new THREE.Scene();
  const skin = paint(SKIN, {shade: SKIN_SHADE});
  const ink = new THREE.MeshBasicMaterial({color: FACE, side: THREE.DoubleSide});
  const shadow = new THREE.Color(bg).multiply(new THREE.Color('#b98a80'));
  let top = 0;
  figures.forEach((f, i) => {
    const bare = makeSmiski({pose: f.pose, wear: f.wear || [], skin, mat: paint, ink, look: f.look || [0, 0], shut: f.shut});
    const things = f.gear || [];
    const s = things.length ? dress(bare, anchors(f.pose, f.look || [0, 0]), f.pose, things) : bare;
    const x = (i - (figures.length - 1) / 2) * gap;
    s.position.x = x;
    s.rotation.y = (f.turn || 0) * Math.PI / 180;
    scene.add(s);
    const low = (POSES[f.pose] || {}).pelvis;   // a sitting figure has a wider patch under it
    const b = blob(shadow, low ? 0.86 : 0.6, 1.3);
    b.position.set(x - 0.07, 0.002, 0.05);
    scene.add(b);
    // A hat, a balloon or a ride under it needs more room above.
    top = Math.max(top, ((POSES[f.pose] || {}).head || [0, 0.8])[1] + 0.2 + (things.some(t => t.slot === 'hand' || t.slot === 'ride') ? 0.4 : things.length ? 0.24 : 0));
  });

  // A long lens from a little above, as a drawing is seen: almost no depth.
  const fov = 12, wide = (figures.length - 1) * gap + 0.62, tall = top + 0.06;
  const t = Math.tan(fov * Math.PI / 360);
  const dist = Math.max(tall * room / (2 * t), wide * room / (2 * t * W / H));
  const camera = new THREE.PerspectiveCamera(fov, W / H, 1, dist * 3);
  const mid = tall / 2 - 0.03;
  camera.position.set(0, mid + dist * 0.1, dist);
  camera.lookAt(0, mid, 0);
  draw(renderer, scene, camera, look);
}
