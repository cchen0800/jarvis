// The things a Smiski collects, as shapes (items.js is the list).
//
// A piece of clothing is grown with the figure (smiski.js), so it is in every
// built figure already. Everything else is made here from plain shapes, when
// a Smiski puts it on, and hung on the figure at one of its joints. The
// joints of each pose are written out with the built figures (bake.html,
// `anchors`), so this file needs none of the slow work.
//
//   dress(figure, at, pose, ids)  the figure with those things on. `at` is the
//                                 pose's joints. Gives back the thing to show.
//   make(item)                    one thing alone, in its slot's own frame
//
// Each slot has its own frame, in the figure's units (a Smiski is 1 tall):
//   head, face   the middle of the head, y up through the crown, z out of the face
//   neck, back   the chest, y along the back, z to the front
//   hand         the right hand, y up
//   ride         the ground under the feet; `lift` raises the figure onto it
//   friend       beside the head, y up
// A thing that glows is on the GLOW layer (ink.js), so the night does not dim it.
import * as THREE from 'three';
import {paint, GLOW} from './ink.js';
import {ITEM, CLOTH} from './items.js';

const R = 0.2;        // the head is a ball this big
const TAU = Math.PI * 2;
const M = (color, o = {}) => paint(color, {rim: o.rim ?? 0.6, shine: o.shine ?? 1, shade: o.shade});
const metal = color => paint(color, {rim: 1, shine: 3});
const lit = (color, alpha = 1) => new THREE.MeshBasicMaterial({color, transparent: alpha < 1, opacity: alpha, depthWrite: alpha >= 1});
const at = (m, x = 0, y = 0, z = 0) => { m.position.set(x, y, z); return m; };
const turn = (m, x = 0, y = 0, z = 0) => { m.rotation.set(x, y, z); return m; };
const size = (m, x, y = x, z = x) => { m.scale.set(x, y, z); return m; };
const mesh = (geo, mat) => new THREE.Mesh(geo, mat);
const ball = (r, mat, x, y, z) => at(mesh(new THREE.SphereGeometry(r, 14, 10), mat), x, y, z);
const dome = (r, mat, x, y, z, down = Math.PI / 2) => at(mesh(new THREE.SphereGeometry(r, 16, 8, 0, TAU, 0, down), mat), x, y, z);   // `down`: how far from the top it reaches
const cyl = (r1, r2, h, mat, x, y, z, n = 14) => at(mesh(new THREE.CylinderGeometry(r1, r2, h, n), mat), x, y, z);
const cone = (r, h, mat, x, y, z, n = 14) => at(mesh(new THREE.ConeGeometry(r, h, n), mat), x, y, z);
const box = (w, h, d, mat, x, y, z) => at(mesh(new THREE.BoxGeometry(w, h, d), mat), x, y, z);
const ring = (big, thin, mat, x, y, z, arc = TAU) => at(mesh(new THREE.TorusGeometry(big, thin, 8, 28, arc), mat), x, y, z);
const flat = m => turn(m, Math.PI / 2);                 // a ring or a disc laid flat
const group = (...kids) => { const g = new THREE.Group(); g.add(...kids.flat().filter(Boolean)); return g; };
const glow = m => { m.traverse(o => o.layers.set(GLOW)); return m; };
const cut = (pts, deep, mat) => {                       // a flat outline given a little depth
  const s = new THREE.Shape();
  pts.forEach(([x, y], i) => (i ? s.lineTo(x, y) : s.moveTo(x, y)));
  s.closePath();
  const g = new THREE.ExtrudeGeometry(s, {depth: deep, bevelEnabled: false});
  g.translate(0, 0, -deep / 2);
  return mesh(g, mat);
};
const starPts = (out, inn, n = 5) => Array.from({length: n * 2}, (_, i) => {
  const a = Math.PI / 2 + i * Math.PI / n, r = i % 2 ? inn : out;
  return [Math.cos(a) * r, Math.sin(a) * r];
});
const heartPts = k => Array.from({length: 24}, (_, i) => {
  const t = i / 24 * TAU;
  return [k * Math.pow(Math.sin(t), 3), k * (13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) / 16];
});
const around = (n, far, y, make) => Array.from({length: n}, (_, i) => {
  const a = i / n * TAU;
  return make(Math.sin(a) * far, y, Math.cos(a) * far, a, i);
});
const GREEN = '#4f9d3f', WOOD = '#a9774d', STEEL = '#b9bec6', DARK = '#20222a', WHITE = '#fbfaf5', GOLD = '#f0bd3a';

// ---- the shapes, one for each `kind` in items.js ---------------------------
const KINDS = {
  // ---- on the head
  party: it => turn(group(cone(0.09, 0.22, M(it.c), 0, R + 0.09, 0, 16), ball(0.03, M(it.c2), 0, R + 0.2, 0),
    flat(ring(0.086, 0.012, M(it.c2), 0, R - 0.015, 0))), 0, 0, -0.18),
  cap: it => group(dome(R + 0.014, M(it.c), 0, 0, 0, 1.12), turn(size(cyl(0.12, 0.12, 0.014, M(it.c2), 0, 0.088, 0.235), 1, 1, 1.15), 0.12),
    ball(0.016, M(it.c2), 0, R + 0.014, 0)),
  brim: it => group(cyl(0.135, 0.15, it.tall, M(it.c), 0, 0.13 + it.tall / 2, 0, 18),
    size(cyl(it.wide, it.wide, 0.014, M(it.c), 0, 0.125, 0, 22), it.curl ? 0.86 : 1, 1, 1),
    cyl(0.152, 0.152, 0.03, M(it.c2), 0, 0.15, 0, 18)),
  tophat: it => group(cyl(0.12, 0.115, 0.2, M(it.c), 0, 0.24, 0, 18), cyl(0.19, 0.19, 0.014, M(it.c), 0, 0.135, 0, 22), cyl(0.122, 0.122, 0.035, M(it.c2), 0, 0.165, 0, 18)),
  chef: it => group(cyl(0.125, 0.12, 0.1, M(it.c), 0, 0.18, 0, 18), size(ball(0.16, M(it.c), 0, 0.27, 0), 1, 0.62, 1)),
  wizard: it => group(turn(cone(0.15, 0.36, M(it.c), 0, 0.3, -0.01, 16), -0.1), glow(ball(0.022, lit(it.c2), 0.01, 0.485, -0.03)),
    it.brim ? cyl(0.27, 0.27, 0.014, M(it.c), 0, 0.125, 0, 22) : null, cyl(0.137, 0.148, 0.03, M(it.c2), 0, 0.15, 0, 16),
    ...[[0.07, 0.24, 0.085], [-0.06, 0.3, 0.06], [0.02, 0.37, 0.045]].map(p => glow(ball(0.014, lit(it.c2), ...p)))),
  propeller: it => group(dome(R + 0.012, M(it.c), 0, 0, 0, 1.05), cyl(0.008, 0.008, 0.06, M(DARK), 0, R + 0.04, 0, 6),
    turn(box(0.2, 0.008, 0.035, M(it.c2), 0, R + 0.07, 0), 0, 0.5, 0.08), turn(box(0.2, 0.008, 0.035, M('#f2c53d'), 0, R + 0.07, 0), 0, 0.5 + Math.PI / 2, -0.08)),
  ears: it => group([-1, 1].map(s => it.long
    ? turn(group(size(ball(0.04, M(it.c), 0, 0.12, 0), 1, 3, 0.7), size(ball(0.022, M(it.c2), 0, 0.12, 0.022), 1, 3.6, 0.5)), 0, 0, -s * 0.16).translateX(s * 0.07).translateY(R - 0.04)
    : it.sharp ? turn(group(cone(0.06, 0.12, M(it.c), 0, 0.05, 0, 10), cone(0.034, 0.075, M(it.c2), 0, 0.04, 0.03, 8)), 0, 0, -s * 0.45).translateX(s * 0.12).translateY(R - 0.045)
      : group(ball(0.06, M(it.c), s * 0.135, R - 0.035, 0), ball(0.034, M(it.c2), s * 0.135, R - 0.035, 0.04)))),
  horns: it => group([-1, 1].map(s => turn(cone(0.036, 0.11, M(it.c), s * 0.1, R + 0.03, 0.03, 10), 0, 0, -s * 0.5))),
  viking: it => group(dome(R + 0.016, metal(it.c), 0, 0.03, 0), cyl(R + 0.02, R + 0.02, 0.03, metal('#7d8794'), 0, 0.04, 0, 20),
    [-1, 1].map(s => turn(cone(0.04, 0.17, M(it.c2), s * 0.24, 0.16, 0, 10), 0, 0, -s * 0.9))),
  pirate: it => group(size(dome(R + 0.02, M(it.c), 0, 0.06, 0), 1.25, 0.85, 1.0), turn(size(cyl(0.2, 0.2, 0.02, M(it.c), 0, 0.16, 0.13, 3), 1, 1, 0.5), -1.25, Math.PI),
    ball(0.035, M(it.c2), 0, 0.16, 0.2), [-1, 1].map(s => turn(box(0.07, 0.014, 0.014, M(it.c2), s * 0.0, 0.125, 0.2), 0, 0, s * 0.7))),
  mushroom: it => group(size(dome(0.27, M(it.c), 0, 0.07, 0), 1, 0.75, 1), cyl(0.27, 0.25, 0.02, M(it.c2), 0, 0.065, 0, 22),
    [[0, 0.265, 0.03, 0.045], [0.14, 0.2, 0.1, 0.034], [-0.15, 0.19, 0.06, 0.036], [0.04, 0.19, -0.17, 0.034], [-0.07, 0.21, 0.16, 0.028], [0.17, 0.17, -0.08, 0.03]]
      .map(([x, y, z, r]) => size(ball(r, M(it.c2), x, y, z), 1, 0.45, 1))),
  flowers: it => group(flat(ring(0.185, 0.012, M(GREEN), 0, 0.11, 0)), around(9, 0.19, 0.115, (x, y, z, a, i) => group(ball(0.03, M(i % 2 ? it.c : it.c2), x, y, z), ball(0.012, M(i % 2 ? it.c2 : WHITE), x * 1.1, y + 0.012, z * 1.1)))),
  space: it => group(at(mesh(new THREE.SphereGeometry(R + 0.06, 20, 14, Math.PI / 2 + 0.75, TAU - 1.5), Object.assign(M(it.c), {side: THREE.DoubleSide})), 0, 0.005, 0),
    turn(ring(0.19, 0.016, M(it.c2), 0, 0.005, 0.175), 0, 0, 0), glow(ball(0.022, lit('#ff5a4d'), 0.2, 0.27, 0.02)), cyl(0.006, 0.006, 0.09, M(STEEL), 0.2, 0.22, 0.02, 6)),
  halo: it => glow(group(flat(ring(0.13, 0.016, lit(it.c), 0, R + 0.11, 0)), flat(ring(0.13, 0.034, lit(it.c, 0.28), 0, R + 0.11, 0)))),
  crown: it => group(cyl(0.135, 0.13, 0.06, metal(it.c), 0, R - 0.01, 0, 18), around(6, 0.125, R + 0.05, (x, y, z) => cone(0.032, 0.075, metal(it.c), x, y, z, 8)),
    around(6, 0.125, R + 0.095, (x, y, z) => ball(0.014, metal(it.c), x, y, z)), around(6, 0.138, R - 0.01, (x, y, z, a, i) => i % 2 ? null : ball(0.018, M(it.c2, {shine: 3}), x, y, z))),
  cat: it => group(size(ball(0.105, M(it.c), 0, R + 0.06, -0.01), 1.2, 0.78, 1), ball(0.07, M(it.c), 0, R + 0.14, 0.085),
    [-1, 1].map(s => cone(0.028, 0.05, M(it.c2), s * 0.04, R + 0.21, 0.08, 8)), size(ball(0.05, M(it.c2), -0.05, R + 0.105, -0.045), 1.2, 0.5, 1),
    size(ball(0.034, M(it.c2), 0.05, R + 0.2, 0.09), 1, 0.6, 1), turn(ring(0.07, 0.016, M(it.c2), 0.11, R + 0.07, -0.07, Math.PI * 0.9), 0, 0.6, -0.3),
    [-1, 1].map(s => ball(0.009, M(DARK), s * 0.026, R + 0.15, 0.148)), ball(0.008, M('#ef8fb0'), 0, R + 0.133, 0.153)),
  // ---- on the face
  specs: it => group([-1, 1].map(s => ring(0.05, 0.008, M(it.c), s * 0.072, 0.025, 0.192)), box(0.045, 0.01, 0.01, M(it.c), 0, 0.03, 0.197)),
  shades: it => group([-1, 1].map(s => it.heart ? turn(at(cut(heartPts(0.055), 0.014, M(it.c, {shine: 3})), s * 0.074, 0.02, 0.196), 0, s * 0.25)
    : it.star ? turn(at(cut(starPts(0.066, 0.03), 0.014, M(it.c, {shine: 3})), s * 0.076, 0.022, 0.196), 0, s * 0.25)
      : turn(size(cyl(0.056, 0.056, 0.014, M(it.c, {shine: 3}), s * 0.072, 0.022, 0.19, 16), 1.05, 1, 0.82), Math.PI / 2, 0, s * -0.25)),
  box(0.06, 0.012, 0.012, M(it.heart || it.star ? it.c : DARK), 0, 0.035, 0.2), [-1, 1].map(s => turn(box(0.012, 0.012, 0.17, M(DARK), s * 0.17, 0.035, 0.105), 0, -s * 0.42))),
  patch: it => group(turn(size(cyl(0.055, 0.055, 0.016, M(it.c), 0.075, 0.025, 0.19, 14), 1, 1, 0.9), Math.PI / 2, 0, -0.3), turn(flat(ring(R + 0.004, 0.006, M(it.c), 0, 0.03, 0)), Math.PI / 2, 0, 0.32)),
  monocle: it => group(ring(0.052, 0.008, metal(it.c), 0.074, 0.022, 0.192), turn(cyl(0.003, 0.003, 0.2, metal(it.c), 0.135, -0.075, 0.16, 5), 0, 0, 0.12)),
  visor: it => group(box(0.34, 0.07, 0.05, M(DARK), 0, 0.022, 0.185), glow(box(0.3, 0.026, 0.012, lit(it.c), 0, 0.022, 0.213)), glow(box(0.32, 0.05, 0.004, lit(it.c, 0.3), 0, 0.022, 0.22)),
    [-1, 1].map(s => box(0.02, 0.05, 0.2, M(DARK), s * 0.175, 0.022, 0.09))),
  // ---- round the neck
  scarf: it => group(flat(ring(0.108, 0.034, M(it.c), 0, 0.068, 0.005)), it.c2 ? flat(ring(0.11, 0.035, M(it.c2), 0, 0.068, 0.005, TAU / 10)) : null,
    turn(box(0.06, 0.16, 0.022, M(it.c), 0.06, -0.02, 0.118), 0.12, 0, -0.12), it.c2 ? turn(box(0.062, 0.03, 0.024, M(it.c2), 0.066, -0.075, 0.125), 0.12, 0, -0.12) : null),
  bow: it => group([-1, 1].map(s => turn(cone(0.04, 0.075, M(it.c), s * 0.042, 0.035, 0.118, 4), 0, 0, s * Math.PI / 2)), ball(0.02, M(it.c), 0, 0.035, 0.122)),
  lei: it => turn(group(around(12, 0.128, 0, (x, y, z, a, i) => ball(0.028, M(i % 3 === 0 ? it.c2 : i % 3 === 1 ? it.c : WHITE), x, y, z))), 0.4).translateY(0.03).translateZ(0.02),
  medal: it => group(turn(ring(0.125, 0.009, M(it.c2), 0, 0.02, 0.02), Math.PI / 2 + 0.5), turn(cyl(0.042, 0.042, 0.014, metal(it.c), 0, -0.065, 0.125, 16), Math.PI / 2),
    turn(at(cut(starPts(0.024, 0.011), 0.006, metal('#fff3c4')), 0, -0.065, 0.135), 0)),
  // ---- on the back
  backpack: it => group(size(ball(0.13, M(it.c), 0, -0.05, -0.17), 0.95, 1.12, 0.62), size(ball(0.075, M(it.c2), 0, -0.1, -0.24), 0.95, 0.72, 0.45), box(0.05, 0.02, 0.02, M(it.c2), 0, 0.065, -0.2),
    [-1, 1].map(s => turn(ring(0.085, 0.012, M(it.c2), s * 0.06, -0.02, -0.06, Math.PI), 0, Math.PI / 2, Math.PI / 2))),
  shell: it => group(turn(size(dome(0.16, M(it.c), 0, -0.04, -0.1), 1, 0.7, 1.15), -Math.PI / 2), turn(ring(0.155, 0.018, M(it.c2), 0, -0.04, -0.105), 0, 0, 0),
    [[0, 0, 0.05], [0.07, 0.05, 0.03], [-0.07, 0.05, 0.03], [0.06, -0.09, 0.03], [-0.06, -0.09, 0.03]].map(([x, y, r]) => size(ball(r, M(it.c2), x, y - 0.04, -0.2), 1, 1, 0.3))),
  cape: it => {
    const g = new THREE.PlaneGeometry(1, 1, 6, 8), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const u = p.getX(i), v = 0.5 - p.getY(i);                         // u across, v down from the collar
      const wide = 0.25 + v * 0.2;
      p.setXYZ(i, u * wide, 0.07 - v * 0.47, -0.115 - v * 0.12 - Math.cos(u * Math.PI) * 0.03 * (0.4 + v) + Math.sin(u * 9) * 0.012 * v);
    }
    g.computeVertexNormals();
    const cloth = mesh(g, Object.assign(M(it.c), {side: THREE.DoubleSide}));
    return group(cloth, flat(ring(0.112, 0.022, M(it.c2 && !it.stars ? it.c2 : it.c), 0, 0.07, 0, TAU)), it.c2 && !it.stars ? ball(0.024, metal(it.c2), 0, 0.06, 0.112) : null,
      it.stars ? [[0.05, -0.05], [-0.07, -0.13], [0.09, -0.22], [-0.03, -0.27], [0.01, -0.16], [-0.11, -0.3], [0.12, -0.33]].map(([x, y]) => glow(ball(0.011, lit(it.c2), x, y, -0.2 - (0.07 - y) * 0.2))) : null);
  },
  guitar: it => turn(group(size(cyl(0.085, 0.085, 0.035, M(it.c), 0, -0.09, 0, 18), 1, 1, 1), size(cyl(0.065, 0.065, 0.035, M(it.c), 0, 0.01, 0, 18), 1, 1, 1),
    cyl(0.028, 0.028, 0.037, M(DARK), 0, -0.05, 0, 12), box(0.03, 0.26, 0.02, M('#6b4526'), 0, 0.17, 0), box(0.05, 0.06, 0.022, M(it.c2), 0, 0.32, 0)).rotateX(Math.PI / 2), 0, 0, 0.6)
    .translateZ(-0.16).translateY(-0.02),
  wings: it => group([-1, 1].map(s => {
    const k = it.big ? 1.45 : 1;
    const side = it.bat
      ? cut([[0, 0.06], [0.1, 0.2], [0.3, 0.26], [0.27, 0.12], [0.31, 0.02], [0.2, 0.01], [0.21, -0.1], [0.11, -0.05], [0.07, -0.13], [0, -0.02]], 0.012, M(it.c))
      : it.round ? group(turn(size(cyl(0.13, 0.13, 0.012, M(it.c), 0.15, 0.1, 0, 18), 1, 1, 1.15), Math.PI / 2), turn(size(cyl(0.09, 0.09, 0.012, M(it.c), 0.12, -0.08, 0, 16), 1, 1, 1), Math.PI / 2),
        turn(cyl(0.05, 0.05, 0.016, M(it.c2), 0.17, 0.12, 0, 12), Math.PI / 2), turn(cyl(0.03, 0.03, 0.016, M(it.c2), 0.13, -0.09, 0, 10), Math.PI / 2))
        : group([[0.12, 0.13, 0.15, 0.5], [0.16, 0.04, 0.13, 0.15], [0.14, -0.05, 0.1, -0.2], [0.1, -0.11, 0.07, -0.5]].map(([x, y, r, a]) => turn(size(ball(r, M(it.c), x, y, 0), 1.25, 0.42, 0.12), 0, 0, a)));
    const w = group(side, it.bat && it.c2 ? turn(cyl(0.012, 0.008, 0.32, M(it.c2), 0.15, 0.16, 0, 6), 0, 0, -1.0) : null);
    w.scale.set(s * k, k, 1);
    return turn(at(w, s * 0.04, 0.02, -0.13), 0, -s * 0.5, 0);
  })),
  jetpack: it => group([-1, 1].map(s => group(cyl(0.05, 0.05, 0.2, metal(it.c), s * 0.062, -0.03, -0.165, 14), ball(0.05, metal(it.c), s * 0.062, 0.07, -0.165),
    cyl(0.03, 0.045, 0.04, M(DARK), s * 0.062, -0.15, -0.165, 12), glow(turn(cone(0.034, 0.13, lit(it.c2), s * 0.062, -0.235, -0.165, 10), Math.PI)),
    glow(turn(cone(0.018, 0.08, lit('#fff1a8'), s * 0.062, -0.21, -0.165, 8), Math.PI)))), box(0.12, 0.05, 0.03, M(DARK), 0, 0, -0.14)),
  // ---- in the hand
  flower: it => group(cyl(0.007, 0.007, 0.2, M(GREEN), 0, 0.08, 0, 6), ball(0.026, M(it.c2), 0, 0.2, 0), around(6, 0.04, 0.2, (x, y, z) => size(ball(0.026, M(it.c), x, y + z, 0.004), 1, 1, 0.5)),
    turn(size(ball(0.03, M(GREEN), 0.03, 0.1, 0), 1, 0.4, 0.3), 0, 0, 0.6)),
  lolly: it => group(cyl(0.006, 0.006, 0.18, M(WHITE), 0, 0.06, 0, 6), turn(cyl(0.062, 0.062, 0.022, M(it.c, {shine: 3}), 0, 0.2, 0, 18), Math.PI / 2),
    ring(0.036, 0.008, M(it.c2), 0, 0.2, 0.012), ball(0.012, M(it.c2), 0, 0.2, 0.014)),
  icecream: it => group(turn(cone(0.045, 0.13, M('#d9a561'), 0, 0.045, 0, 12), Math.PI), ball(0.052, M(it.c), 0, 0.135, 0), ball(0.04, M(it.c), 0.012, 0.185, 0), ball(0.016, M('#d9382c', {shine: 3}), 0.014, 0.228, 0)),
  flag: it => group(cyl(0.007, 0.007, 0.42, M(WOOD), 0, 0.17, 0, 6), ball(0.015, metal(GOLD), 0, 0.385, 0), box(0.17, 0.1, 0.008, M(it.c), 0.09, 0.32, 0),
    at(cut(starPts(0.03, 0.013), 0.012, M(WHITE)), 0.09, 0.32, 0)),
  balloon: it => group(cyl(0.003, 0.003, 0.34, M(WHITE), 0, 0.15, 0, 4),
    it.heart ? at(cut(heartPts(0.1), 0.06, M(it.c, {shine: 3})), 0, 0.41, 0) : size(ball(0.095, M(it.c, {shine: 3}), 0, 0.42, 0), 1, 1.18, 1), cone(0.016, 0.022, M(it.c), 0, 0.305, 0, 6)),
  // Held up over the head. `top` is where the stick ends, from the hand, and
  // `over` moves the cover from there to the middle of the head (`dress`).
  umbrella: it => {
    const top = it.top || [0, 0.5, 0], over = it.over || [0, 0], long = Math.hypot(...top), wide = 0.3;
    const stick = group(cyl(0.007, 0.007, long + 0.03, M(DARK), 0, (long - 0.03) / 2, 0, 6), turn(ring(0.024, 0.007, M(DARK), 0.024, -0.03, 0, Math.PI), 0, 0, Math.PI));
    stick.quaternion.setFromUnitVectors(UP, new THREE.Vector3(...top).normalize());
    const cover = group(size(dome(wide, Object.assign(M(it.c), {side: THREE.DoubleSide}), 0, 0, 0), 1, 0.45, 1), ball(0.014, M(it.c2), 0, wide * 0.45 + 0.008, 0),
      around(8, wide, 0, (x, y, z) => ball(0.012, M(it.c2), x, y, z)));
    return group(stick, at(cover, top[0] + over[0], top[1], top[2] + over[1]));
  },
  rod: it => turn(group(cyl(0.004, 0.009, 0.62, M(it.c), 0, 0.27, 0, 6), cyl(0.014, 0.014, 0.1, M(DARK), 0, 0.0, 0, 8), ball(0.02, metal(STEEL), 0.018, 0.06, 0)), 0.75)
    .add(cyl(0.002, 0.002, 0.3, M(WHITE), 0, 0.3, 0.42, 4), ball(0.022, M(it.c2), 0, 0.14, 0.42), ball(0.012, M(WHITE), 0, 0.158, 0.42)),
  lantern: it => group(ring(0.03, 0.005, M(it.c2), 0, 0.01, 0), cyl(0.045, 0.05, 0.012, M(it.c2), 0, -0.03, 0, 8), cyl(0.05, 0.045, 0.012, M(it.c2), 0, -0.14, 0, 8),
    glow(cyl(0.036, 0.036, 0.1, lit(it.c), 0, -0.085, 0, 8)), glow(ball(0.075, lit(it.c, 0.22), 0, -0.085, 0)), around(4, 0.042, -0.085, (x, y, z) => cyl(0.004, 0.004, 0.1, M(it.c2), x, y, z, 4))),
  bubbles: it => group(cyl(0.006, 0.006, 0.16, M(it.c2), 0, 0.05, 0, 6), ring(0.04, 0.007, M(it.c2), 0, 0.17, 0),
    [[0.09, 0.27, 0.02, 0.04], [0.02, 0.36, -0.03, 0.028], [0.15, 0.4, 0.0, 0.022], [0.1, 0.5, 0.03, 0.03]].map(([x, y, z, r]) => group(ball(r, lit(it.c, 0.38), x, y, z), ball(r * 0.25, lit(WHITE, 0.9), x - r * 0.4, y + r * 0.4, z + r * 0.6)))),
  wand: it => group(cyl(0.007, 0.007, 0.22, M(it.c2), 0, 0.09, 0, 6), glow(at(cut(starPts(0.07, 0.03), 0.02, lit(it.c)), 0, 0.24, 0)), glow(ball(0.1, lit(it.c, 0.2), 0, 0.24, 0)),
    [[0.07, 0.15], [-0.08, 0.31], [0.1, 0.33]].map(([x, y]) => glow(ball(0.01, lit(WHITE), x, y, 0.01)))),
  sparkler: it => group(cyl(0.004, 0.004, 0.3, M(STEEL), 0, 0.12, 0, 4), glow(group(ball(0.02, lit(WHITE), 0, 0.28, 0), ball(0.07, lit(it.c, 0.25), 0, 0.28, 0),
    Array.from({length: 7}, (_, i) => turn(box(0.004, 0.17, 0.004, lit(it.c), 0, 0.28, 0), i * 0.9, i * 1.7, i * 0.45))))),
  saber: it => {
    const long = 0.5, thick = it.wide ? 0.019 : 0.013, y0 = 0.075;
    const blade = it.rainbow
      ? group(['#ff4d4d', '#ff9a3c', '#ffe14d', '#4dff7a', '#4db8ff', '#c06bff'].map((c, i) => group(cyl(thick, thick, long / 6 + 0.002, lit(c), 0, y0 + (i + 0.5) * long / 6, 0, 10),
        cyl(thick * 2.3, thick * 2.3, long / 6, lit(c, 0.3), 0, y0 + (i + 0.5) * long / 6, 0, 10))), ball(thick, lit('#c06bff'), 0, y0 + long, 0))
      : group(cyl(thick, thick, long, lit(it.c), 0, y0 + long / 2, 0, 10), ball(thick, lit(it.c), 0, y0 + long, 0),
        cyl(thick * 2.2, thick * 2.2, long + 0.02, lit(it.c, 0.34), 0, y0 + long / 2, 0, 10), ball(thick * 2.2, lit(it.c, 0.34), 0, y0 + long + 0.01, 0));
    return turn(group(cyl(0.018, 0.018, 0.12, metal(STEEL), 0, 0.015, 0, 10), cyl(0.022, 0.022, 0.02, M(DARK), 0, 0.065, 0, 10), cyl(0.021, 0.021, 0.03, M(DARK), 0, -0.02, 0, 10),
      ball(0.008, lit(it.rainbow ? '#ffffff' : it.c), 0.019, 0.03, 0), glow(blade)), 0.5, 0, -0.2);
  },
  trident: it => turn(group(cyl(0.009, 0.009, 0.5, metal(it.c), 0, 0.17, 0, 8), box(0.14, 0.014, 0.014, metal(it.c), 0, 0.42, 0),
    [-0.065, 0, 0.065].map(x => group(cyl(0.008, 0.008, x ? 0.1 : 0.15, metal(it.c), x, x ? 0.47 : 0.495, 0, 6), cone(0.016, 0.045, metal(it.c), x, x ? 0.54 : 0.59, 0, 8))),
    glow(ball(0.02, lit(it.c2), 0, 0.42, 0.012)), ball(0.014, metal(it.c), 0, -0.085, 0)), 0.18, 0, -0.1),
  // ---- under the feet
  board: it => {
    const deck = cut(Array.from({length: 32}, (_, i) => { const a = i / 32 * TAU, x = Math.cos(a), z = Math.sin(a); return [Math.sign(x) * Math.pow(Math.abs(x), 0.6) * 0.105, Math.sign(z) * Math.pow(Math.abs(z), 0.35) * 0.33]; }),
      0.018, it.metal ? metal(it.c) : M(it.c));
    return group(at(turn(deck, Math.PI / 2), 0, 0.07, 0),
      it.check ? [[-1, -2], [1, -1], [-1, 0], [1, 1], [-1, 2]].map(([x, z]) => box(0.085, 0.004, 0.09, M(it.c2), x * 0.043, 0.081, z * 0.09)) : null,
      it.stripe ? [-0.035, 0, 0.035].map((x, i) => box(0.016, 0.004, 0.42 - i * 0.05, M(i === 1 ? '#ffd84d' : it.c2), x, 0.081, 0.02)) : null,
      it.metal ? box(0.03, 0.004, 0.46, metal(it.c2), 0, 0.081, 0) : null,
      [-0.21, 0.21].map(z => group(box(0.15, 0.02, 0.03, metal(STEEL), 0, 0.052, z), [-0.085, 0.085].map(x => turn(cyl(0.03, 0.03, 0.034, M(it.metal ? '#fff3c4' : '#f4efe6'), x, 0.03, z, 12), 0, 0, Math.PI / 2)))));
  },
  surf: it => group(size(ball(0.5, M(it.c), 0, 0.045, 0), 0.26, 0.036, 0.95), box(0.03, 0.006, 0.8, M(it.c2), 0, 0.064, 0), turn(cone(0.03, 0.07, M(it.c2), 0, 0.01, -0.34, 3), Math.PI)),
  carpet: it => {
    const g = new THREE.PlaneGeometry(0.4, 0.62, 4, 10), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) p.setZ(i, Math.sin(p.getY(i) * 11) * 0.018);
    g.computeVertexNormals();
    const rug = turn(mesh(g, Object.assign(M(it.c), {side: THREE.DoubleSide})), -Math.PI / 2);
    const inner = turn(mesh(g.clone().scale(0.72, 0.78, 1), Object.assign(M('#3f2a6b'), {side: THREE.DoubleSide})), -Math.PI / 2);
    return at(group(rug, at(inner, 0, 0.004, 0), at(turn(cut(starPts(0.07, 0.03, 4), 0.004, M(it.c2)), -Math.PI / 2), 0, 0.012, 0),
      [-1, 1].map(s => [-0.16, -0.05, 0.05, 0.16].map(x => ball(0.014, M(it.c2), x, -0.008, s * 0.315)))), 0, 0.1, 0);
  },
  hover: it => group(size(ball(0.5, metal(it.c), 0, 0.105, 0), 0.24, 0.05, 0.72), box(0.12, 0.006, 0.5, M(DARK), 0, 0.131, 0),
    [-0.2, 0.2].map(z => glow(group(turn(cyl(0.07, 0.07, 0.012, lit(it.c2), 0, 0.078, z, 16), 0), turn(cyl(0.11, 0.05, 0.07, lit(it.c2, 0.25), 0, 0.04, z, 16), 0)))),
    glow(box(0.21, 0.01, 0.012, lit(it.c2), 0, 0.105, 0.355))),
  cloud: it => group([[0, 0.1, 0, 0.17], [0.15, 0.09, 0.05, 0.12], [-0.15, 0.085, 0.04, 0.125], [0.06, 0.08, -0.15, 0.12], [-0.08, 0.085, -0.13, 0.115], [0.02, 0.08, 0.17, 0.11], [-0.2, 0.07, -0.08, 0.08], [0.21, 0.07, -0.07, 0.08]]
    .map(([x, y, z, r]) => size(ball(r, M(it.c, {rim: 0.3, shade: '#cfe3f7'}), x, y, z), 1, 0.7, 1))),
  // ---- friends by the head
  butterfly: it => turn(group(size(ball(0.012, M(it.c2), 0, 0, 0), 1, 1, 3), [-1, 1].map(s => turn(group(size(cyl(0.045, 0.045, 0.006, M(it.c), 0.048, 0, 0.015, 12), 1, 1, 1), size(cyl(0.03, 0.03, 0.006, M(it.c), 0.036, 0, -0.035, 10), 1, 1, 1),
    cyl(0.016, 0.016, 0.008, M(WHITE), 0.055, 0, 0.02, 8)), 0, 0, s * 0.55).translateX(0).rotateY(s < 0 ? Math.PI : 0))), 0.5, 0.4, 0),
  heart: it => group(at(cut(heartPts(0.07), 0.04, M(it.c, {shine: 3})), 0, 0, 0), size(ball(0.014, M(WHITE), -0.03, 0.03, 0.024), 1, 1.5, 0.5)),
  firefly: it => glow(group(ball(0.02, lit(it.c)), ball(0.06, lit(it.c, 0.22)), ball(0.1, lit(it.c, 0.1)))),
  moon: it => group(ball(0.07, M(it.c, {rim: 0.3}), 0, 0, 0), [[0.03, 0.02, 0.058, 0.018], [-0.025, -0.02, 0.06, 0.014], [0.0, 0.045, 0.05, 0.011], [-0.045, 0.02, 0.048, 0.012]].map(([x, y, z, r]) => size(ball(r, M('#cfc9b2'), x, y, z), 1, 1, 0.4)),
    glow(ball(0.1, lit(it.c, 0.14)))),
  star: it => glow(group(cut(starPts(0.075, 0.033), 0.03, lit(it.c)), ball(0.11, lit(it.c, 0.18)))),
  flame: it => glow(group(turn(cone(0.04, 0.1, lit(it.c), 0, 0.045, 0, 10), 0), ball(0.04, lit(it.c), 0, -0.005, 0), turn(cone(0.022, 0.06, lit('#fff1a8'), 0, 0.02, 0.012, 8), 0), ball(0.022, lit('#fff1a8'), 0, -0.008, 0.012),
    ball(0.09, lit(it.c, 0.16), 0, 0.01, 0))),
  ghost: it => group(dome(0.07, M(it.c, {rim: 0.3}), 0, 0.02, 0), cyl(0.07, 0.075, 0.07, M(it.c, {rim: 0.3}), 0, -0.015, 0, 14), around(5, 0.05, -0.055, (x, y, z) => ball(0.027, M(it.c, {rim: 0.3}), x, y, z)),
    [-1, 1].map(s => size(ball(0.012, M(DARK), s * 0.026, 0.03, 0.062), 1, 1.4, 0.5)), size(ball(0.01, M(DARK), 0, 0.0, 0.07), 1.2, 1, 0.5)),
  planet: it => turn(group(ball(0.065, M(it.c), 0, 0, 0), flat(ring(0.1, 0.01, M(it.c2), 0, 0, 0)), size(ball(0.03, M('#c0562b'), 0.03, 0.02, 0.045), 1, 0.6, 0.6)), 0.35, 0, 0.3),
};

// How high each ride lifts the figure, and the poses a ride is under.
const LIFT = {board: 0.092, surf: 0.066, carpet: 0.118, hover: 0.134, cloud: 0.2};
const RIDES_IN = ['stand', 'step', 'walk', 'wave', 'chat'];   // the names of the packs, and `walk` for a figure grown by its pose
const NO_HAND = ['carry', 'lug', 'pat', 'hug'];   // both hands are full, or on its knees or the cat

export function make(it) {
  const g = KINDS[it.kind] ? KINDS[it.kind](it) : new THREE.Group();
  g.traverse(o => { if (o.isMesh && o.layers.mask === 1) o.castShadow = true; });
  return g;
}

// The pieces of clothing and the things of an outfit: `ids` are item ids.
// {pieces: {piece: colour} for pack.js stamp(), gear: [item, ...]}.
const darker = (color, k) => '#' + [1, 3, 5].map(i => Math.round(parseInt(color.slice(i, i + 2), 16) * k).toString(16).padStart(2, '0')).join('');
export function outfitOf(ids) {
  const pieces = {}, gear = [];
  for (const id of ids || []) {
    const it = ITEM[id];
    if (!it) continue;
    if (!CLOTH[it.kind]) { gear.push(it); continue; }
    const [first, second] = CLOTH[it.kind];
    pieces[first] = it.c;
    if (second) pieces[second] = it.c2 || darker(it.c, 0.7);
  }
  return {pieces, gear};
}

const UP = new THREE.Vector3(0, 1, 0), v = new THREE.Vector3();
// `figure` is one built figure in pose `pose` (pack.js stamp). `at` holds the
// joints of that pose: {head, look, chest, up, ha}. `gear` is the items.
// An umbrella with its cover over the head, wherever the hand is. The stick
// ends a little over the top of the head, and it stays clear of the head's
// side: a hand that hangs under the head leans the stick outward. The cover
// then sits toward the middle of the head.
// A hat lifts the cover by its own height, so no hat pokes through.
const CLEAR = R + 0.03, OVER = 0.07, IN = 0.13, HAT = 0.1, TALL = {wizard: 0.28, party: 0.17, ears: 0.2, cat: 0.2, chef: 0.14};
function overHead(it, at, gear) {
  const hand = at.ha[1], head = at.head, hat = gear.find(g => g.slot === 'head'), lift = hat ? TALL[hat.kind] ?? HAT : 0;
  let x = hand[0] - head[0], z = hand[2] - head[2];
  const far = Math.hypot(x, z) || 1;
  if (far < CLEAR) { x *= CLEAR / far; z *= CLEAR / far; }
  const out = Math.hypot(x, z), back = Math.min(IN, out) / out;
  return {...it, top: [head[0] + x - hand[0], head[1] + R + OVER + lift - hand[1], head[2] + z - hand[2]], over: [-x * back, -z * back]};
}

export function dress(figure, at, pose, gear) {
  if (!gear || !gear.length || !at) return figure;
  const all = new THREE.Group(), head = new THREE.Group(), body = new THREE.Group(), hand = new THREE.Group(), friend = new THREE.Group();
  head.position.fromArray(at.head);
  head.rotation.order = 'YXZ';
  head.rotation.set(-at.look[1] * Math.PI / 180, at.look[0] * Math.PI / 180, 0);
  body.position.fromArray(at.chest);
  body.quaternion.setFromUnitVectors(UP, v.fromArray(at.up).normalize());
  hand.position.fromArray(at.ha[1]);
  friend.position.set(at.head[0] + 0.33, at.head[1] + 0.2, at.head[2] - 0.02);
  figure.add(head, body, hand, friend);
  all.add(figure);
  for (const it of gear) {
    if (it.slot === 'ride') {
      if (!RIDES_IN.includes(pose)) continue;
      figure.position.y = LIFT[it.kind] || 0;
      all.add(make(it));
    } else if (it.slot === 'hand') { if (!NO_HAND.includes(pose)) hand.add(make(it.kind === 'umbrella' ? overHead(it, at, gear) : it)); }
    else if (it.slot === 'friend') friend.add(make(it));
    else (it.slot === 'head' || it.slot === 'face' ? head : body).add(make(it));
  }
  return all;
}
