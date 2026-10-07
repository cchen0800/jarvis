// Smiskis built ahead of time.
//
// Growing a Smiski takes about 2 seconds, which is too long for a TV. pack()
// turns a built figure into a short list of plain values, and stamp() turns
// that list back into figures in a few thousandths of a second. bake.html
// makes the lists on the laptop, and build_theme.py writes them into the TV
// theme's page.
//
// A town of 50 does not hold 50 built figures. It holds one for each shape
// (a pose with an outfit), and stamp() shows a shape again and again, each
// time in other colours. The points are kept once for each shape.
//
// What is kept for each part of a figure: its points, which way each point
// faces, how closed in each point is (`near`, see smiski.js), its colours,
// and whether the pen draws a line around it. A place is kept to 1/16000 of
// a unit, and a point that several triangles share is kept once.
import * as THREE from 'three';
import {paint} from './ink.js';

const FINE = 16000;   // steps in one unit; a figure must stay within 2 units of its feet
const text = bytes => {
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
};
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));

// The parts of one figure. Call it before the figure is moved into the town.
export function pack(figure) {
  figure.updateMatrixWorld(true);
  const parts = [], v = new THREE.Vector3(), n = new THREE.Vector3(), turn = new THREE.Matrix3();
  figure.traverse(m => {
    if (!m.isMesh) return;
    const g = m.geometry, P = g.attributes.position, N = g.attributes.normal, K = g.attributes.near;
    turn.getNormalMatrix(m.matrixWorld);
    const seen = new Map(), place = [], face = [], shut = [], order = [];
    const count = g.index ? g.index.count : P.count;
    for (let i = 0; i < count; i++) {
      const j = g.index ? g.index.getX(i) : i;
      v.fromBufferAttribute(P, j).applyMatrix4(m.matrixWorld);
      n.fromBufferAttribute(N, j).applyMatrix3(turn).normalize();
      const row = [Math.round(v.x * FINE), Math.round(v.y * FINE), Math.round(v.z * FINE),
        Math.round(n.x * 127), Math.round(n.y * 127), Math.round(n.z * 127), K ? Math.round(K.getX(j) * 255) : 0];
      const key = row.join();
      let at = seen.get(key);
      if (at === undefined) {
        at = seen.size; seen.set(key, at);
        place.push(row[0], row[1], row[2]); face.push(row[3], row[4], row[5]); shut.push(row[6]);
      }
      order.push(at);
    }
    const u = m.material.uniforms, wide = seen.size > 65535;
    parts.push({
      // A part painted by ink.js, or a flat one (the eyes, the nose and the mouth).
      ...(u ? {c: '#' + u.uColor.value.getHexString(), s: '#' + u.uShade.value.getHexString(), rim: u.uRimK.value, shine: u.uShineK.value}
        : {c: '#' + m.material.color.getHexString(), flat: 1}),
      ...(m.layers.mask === 1 ? {} : {noLine: 1}),
      // The place of this piece in the figure's outfit list, if it takes its colour from there.
      ...(m.userData.slot === undefined ? {} : {slot: m.userData.slot}),
      ...(wide ? {wide: 1} : {}),
      p: text(new Uint8Array(new Int16Array(place).buffer)), n: text(new Uint8Array(new Int8Array(face).buffer)),
      ...(K ? {k: text(new Uint8Array(shut))} : {}),
      i: text(new Uint8Array((wide ? new Uint32Array(order) : new Uint16Array(order)).buffer)),
    });
  });
  return parts;
}

// One material for each colour, shared by every figure on the page.
const made = {};
function material(q, color) {
  const shade = color === q.c ? q.s : '';   // another colour gets the shade ink.js picks for it
  const key = [color, shade, q.rim, q.shine, q.flat].join();
  return made[key] || (made[key] = q.flat
    ? new THREE.MeshBasicMaterial({color, side: THREE.DoubleSide})
    : paint(color, {shade: shade || undefined, rim: q.rim, shine: q.shine}));
}

// A maker of figures from the parts of one shape. Each call gives one more
// figure. `colours` holds a colour for each place in the shape's outfit list.
// An empty place keeps the colour the shape was built in.
export function stamp(parts) {
  const shapes = parts.map(q => {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(Float32Array.from(new Int16Array(bytes(q.p).buffer), x => x / FINE), 3));
    geo.setAttribute('normal', new THREE.BufferAttribute(Float32Array.from(new Int8Array(bytes(q.n).buffer), x => x / 127), 3));
    if (q.k) geo.setAttribute('near', new THREE.BufferAttribute(Float32Array.from(bytes(q.k), x => x / 255), 1));
    geo.setIndex(new THREE.BufferAttribute(q.wide ? new Uint32Array(bytes(q.i).buffer) : new Uint16Array(bytes(q.i).buffer), 1));
    return geo;
  });
  return (colours = []) => {
    const figure = new THREE.Group();
    parts.forEach((q, i) => {
      const m = new THREE.Mesh(shapes[i], material(q, q.slot !== undefined && colours[q.slot] || q.c));
      if (q.noLine) m.layers.set(1);
      figure.add(m);
    });
    return figure;
  };
}
// One figure from its parts, in the colours it was built in.
export const unpack = parts => stamp(parts)();
