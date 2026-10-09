// One Smiski, built as a single smooth figure.
//
// A real Smiski is one piece of vinyl with no seams. So the body is not balls
// stuck together: it is a distance field (a rule that says how far any point
// is from the skin), made of round shapes that melt into each other, and
// MarchingCubes turns that rule into one mesh. Clothes are the same rule, a
// little fatter and cut off at a hem, so they always fit the body under them.
//
//   makeSmiski({pose: 'wave', wear: [['hoodie', '#222'], ['beanie', '#e4572e']], skin, mat})
//
// The shape follows the drawing on the Smiski box: a ball of a head, a plump
// body, thick soft arms and legs.
//
// `skin` is the body's material. `mat(color, opts)` makes a material for a
// piece of clothing, so the page that draws the scene owns the look.
// The figure stands on y = 0, faces +z and is about 1 unit tall.
import * as THREE from 'three';
import {MarchingCubes} from 'three/addons/objects/MarchingCubes.js';

const BOX = 0.66;   // the body is grown in a cube this far each way
const MID = 0.5;    // height of the cube's centre
let RES = 144;      // cells along one side of the cube
// Fewer cells make a lighter Smiski that is built sooner. A Smiski that is
// 3 inches tall on a TV needs about 100.
export const detail = cells => { RES = cells; };
// Sizes come from the drawing on the Smiski box (design/village/ref/box.png).
// The head is a ball, 40 percent of the height. The body under it is plump:
// the arms and legs are thick soft tubes, with no hands or fingers.
const HEAD = [0.204, 0.198, 0.2];
// The colours on the box: the body, its darker tone, and the eyes and mouth.
export const SKIN = '#d5e5cb', SKIN_SHADE = '#93c592', FACE = '#1f4f2a';
const ARM = 0.037, THIGH = 0.07, SHIN = 0.068, ANKLE = 0.066;
const FOOT = [0.066, 0.058, 0.088];
const CHEST = 0.095, HIPS = 0.125;
const BENDS = 8;    // an arm is a soft curve, made of this many short rods

const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const mirror = p => [-p[0], p[1], p[2]];

// Two shapes melt into each other over a distance of k.
const melt = (a, b, k) => {
  const h = Math.max(k - Math.abs(a - b), 0) / k;
  return Math.min(a, b) - h * h * k * 0.25;
};
// The same, but only close to the joint at c. Away from the joint the two
// shapes stay apart, so an arm that lies on a knee keeps its own edge.
function meltNear(a, b, k, x, y, z, c, reach) {
  const t = 1 - Math.hypot(x - c[0], y - c[1], z - c[2]) / reach;
  return t <= 0.02 ? Math.min(a, b) : melt(a, b, k * t);
}
// A rod from a to b, ra thick at a and rb thick at b, with round ends.
function limb(x, y, z, a, b, ra, rb) {
  const bx = b[0] - a[0], by = b[1] - a[1], bz = b[2] - a[2];
  const px = x - a[0], py = y - a[1], pz = z - a[2];
  let h = (px * bx + py * by + pz * bz) / (bx * bx + by * by + bz * bz);
  h = h < 0 ? 0 : h > 1 ? 1 : h;
  return Math.hypot(px - bx * h, py - by * h, pz - bz * h) - (ra + (rb - ra) * h);
}
// A ball stretched to radii r.
function egg(x, y, z, c, r) {
  const px = x - c[0], py = y - c[1], pz = z - c[2];
  const k0 = Math.hypot(px / r[0], py / r[1], pz / r[2]);
  const k1 = Math.hypot(px / (r[0] * r[0]), py / (r[1] * r[1]), pz / (r[2] * r[2]));
  return k1 < 1e-9 ? -Math.min(r[0], r[1], r[2]) : k0 * (k0 - 1) / k1;
}

// ---- poses ---------------------------------------------------------------
// A pose is where the joints are. Give the right side (x > 0) and the left
// side mirrors it, or give `elL`, `haR` and so on to move one side alone.
// x > 0 is the right of the picture when the figure faces you.
const REST = {
  pelvis: [0, 0.41, 0], chest: [0, 0.555, 0], head: [0, 0.81, 0],
  sh: [0.088, 0.6, 0], el: [0.172, 0.47, 0.004], ha: [0.194, 0.34, 0.016],
  hip: [0.07, 0.376, 0], kn: [0.072, 0.236, 0.004], ft: [0.074, 0.066, 0],
};
export const POSES = {
  stand: {},
  wave: {elR: [0.2, 0.61, 0.02], haR: [0.29, 0.75, 0.04]},
  hold: {elR: [0.175, 0.48, 0.08], haR: [0.21, 0.49, 0.2], elL: [-0.175, 0.47, 0.07], haL: [-0.19, 0.45, 0.19]},
  // The pose on the box: knees up to the chin, arms folded over them.
  hug: {
    pelvis: [0, 0.125, -0.03], chest: [0, 0.3, -0.015], head: [0, 0.55, 0.01],
    sh: [0.09, 0.35, -0.005], hip: [0.07, 0.105, 0], kn: [0.072, 0.266, 0.085], ft: [0.07, 0.066, 0.115],
    elL: [-0.155, 0.315, 0.12], haL: [0.115, 0.345, 0.19],
    elR: [0.155, 0.27, 0.15], haR: [-0.125, 0.28, 0.22],
  },
  // Legs out in front, hands on the ground.
  sit: {
    pelvis: [0, 0.125, -0.02], chest: [0, 0.285, -0.045], head: [0, 0.53, -0.05],
    sh: [0.09, 0.33, -0.045], el: [0.172, 0.2, -0.04], ha: [0.2, 0.05, 0.03],
    hip: [0.07, 0.1, 0], kn: [0.076, 0.085, 0.17], ft: [0.082, 0.07, 0.33],
  },
  walk: {
    knL: [-0.07, 0.245, 0.07], ftL: [-0.072, 0.07, 0.11],
    knR: [0.07, 0.235, -0.035], ftR: [0.072, 0.095, -0.115],
    elL: [-0.168, 0.47, -0.035], haL: [-0.185, 0.35, -0.09],
    elR: [0.168, 0.475, 0.055], haR: [0.18, 0.365, 0.14],
  },
  ride: {
    hip: [0.074, 0.376, 0], kn: [0.125, 0.235, 0.02], ft: [0.16, 0.066, 0.01],
    el: [0.2, 0.54, 0.0], ha: [0.31, 0.52, 0.03],
  },
  // One hand up a little, for a Smiski that is talking.
  chat: {elR: [0.19, 0.5, 0.07], haR: [0.235, 0.585, 0.15]},
  // On a seat that is 0.26 high (a bench, the rim of the fountain): the
  // thighs lie forward, the hands rest on the knees, the feet hang free.
  perch: {
    pelvis: [0, 0.385, -0.02], chest: [0, 0.545, -0.03], head: [0, 0.795, -0.02],
    sh: [0.088, 0.59, -0.03], el: [0.165, 0.47, 0.03], ha: [0.12, 0.405, 0.13],
    hip: [0.07, 0.355, 0], kn: [0.074, 0.335, 0.14], ft: [0.078, 0.175, 0.17],
  },
  // Down on its heels by TJ: knees bent, the back leant over him, one hand
  // low and forward on his back, the other on its knee.
  pat: {
    pelvis: [0, 0.27, -0.07], chest: [0, 0.42, 0.01], head: [0, 0.66, 0.08],
    sh: [0.088, 0.465, 0.01], hip: [0.07, 0.245, -0.06], kn: [0.076, 0.215, 0.1], ft: [0.074, 0.066, 0],
    elR: [0.15, 0.35, 0.16], haR: [0.11, 0.25, 0.29],
    elL: [-0.165, 0.33, 0.06], haL: [-0.115, 0.235, 0.12],
  },
  // Both hands forward, under a thing that is carried.
  carry: {el: [0.165, 0.475, 0.07], ha: [0.12, 0.455, 0.2]},
  // The same hands on the legs of `walk`.
  lug: {
    el: [0.165, 0.475, 0.07], ha: [0.12, 0.455, 0.2],
    knL: [-0.07, 0.245, 0.07], ftL: [-0.072, 0.07, 0.11], knR: [0.07, 0.235, -0.035], ftR: [0.072, 0.095, -0.115],
  },
  // Link on the march: the arms of `hold` on the legs of `walk`. There is one
  // for each leg, because a mirror picture would swap the sword and the shield.
  marchL: {
    elR: [0.175, 0.48, 0.08], haR: [0.21, 0.49, 0.2], elL: [-0.175, 0.47, 0.07], haL: [-0.19, 0.45, 0.19],
    knL: [-0.07, 0.245, 0.07], ftL: [-0.072, 0.07, 0.11], knR: [0.07, 0.235, -0.035], ftR: [0.072, 0.095, -0.115],
  },
  marchR: {
    elR: [0.175, 0.48, 0.08], haR: [0.21, 0.49, 0.2], elL: [-0.175, 0.47, 0.07], haL: [-0.19, 0.45, 0.19],
    knR: [0.07, 0.245, 0.07], ftR: [0.072, 0.07, 0.11], knL: [-0.07, 0.235, -0.035], ftL: [-0.072, 0.095, -0.115],
  },
};
// How tall a standing Smiski looks to a camera that looks down on it by
// `tilt` degrees, in the figure's own units (1.008 from the side, less from
// above). A page uses it to set how big a Smiski is on the glass.
export function tallFrom(tilt) {
  const c = Math.cos(tilt * Math.PI / 180), s = Math.sin(tilt * Math.PI / 180);
  const top = REST.head[1] * c + Math.hypot(HEAD[1] * c, HEAD[2] * s);
  const low = (REST.ft[1] - 0.008) * c - (REST.ft[2] + 0.024) * s - Math.hypot(FOOT[1] * c, FOOT[2] * s);
  return top - low;
}
function joints(name) {
  const o = POSES[name] || {};
  const P = {pelvis: o.pelvis || REST.pelvis, chest: o.chest || REST.chest, head: o.head || REST.head};
  for (const k of ['sh', 'el', 'ha', 'hip', 'kn', 'ft']) {
    const both = o[k] || REST[k];
    P[k] = [o[k + 'L'] || mirror(both), o[k + 'R'] || both];
  }
  const a = [P.chest[0] - P.pelvis[0], P.chest[1] - P.pelvis[1], P.chest[2] - P.pelvis[2]];
  const n = Math.hypot(a[0], a[1], a[2]);
  P.up = [a[0] / n, a[1] / n, a[2] / n];   // the way the back points
  // Each arm is a curve from the shoulder, through the elbow, to the hand.
  P.arm = [0, 1].map(s => {
    const A = P.sh[s], E = P.el[s], B = P.ha[s], C = [0, 1, 2].map(i => 2 * E[i] - (A[i] + B[i]) / 2), pts = [];
    for (let j = 0; j <= BENDS; j++) {
      const t = j / BENDS, k = 1 - t;
      pts.push([0, 1, 2].map(i => k * k * A[i] + 2 * k * t * C[i] + t * t * B[i]));
    }
    return pts;
  });
  return P;
}
// The joints a thing is hung on (gear.js), as plain numbers, for one pose
// with the head turned `look`. They are written out with the built figures.
export function anchors(pose, look = [0, 0]) {
  const P = joints(pose), r = p => p.map(n => +n.toFixed(4));
  return {head: r(P.head), look, chest: r(P.chest), up: r(P.up), ha: P.ha.map(r)};
}
// How far a point is above the pelvis, measured along the back.
const along = (P, x, y, z) => (x - P.pelvis[0]) * P.up[0] + (y - P.pelvis[1]) * P.up[1] + (z - P.pelvis[2]) * P.up[2];

// ---- the body ------------------------------------------------------------
// An arm, from the shoulder to `upto` (1 is the whole arm), r thick.
function arm(P, s, x, y, z, upto, r) {
  const pts = P.arm[s], n = Math.max(1, Math.round(BENDS * upto));
  let d = 1e9;
  const thick = t => r * (1.14 - 0.2 * t + 0.16 * Math.max(t - 0.75, 0) * 4);   // fuller at the shoulder and at the hand
  for (let j = 0; j < n; j++) d = Math.min(d, limb(x, y, z, pts[j], pts[j + 1], thick(j / BENDS), thick((j + 1) / BENDS)));
  return d;
}
function body(P) {
  return (x, y, z) => {
    let d = limb(x, y, z, P.chest, P.pelvis, CHEST, HIPS);
    for (const s of [0, 1]) {
      let l = Math.min(limb(x, y, z, P.hip[s], P.kn[s], THIGH, SHIN), limb(x, y, z, P.kn[s], P.ft[s], SHIN, ANKLE));
      l = melt(l, egg(x, y, z, add(P.ft[s], [0, -0.008, 0.024]), FOOT), 0.02);
      d = meltNear(d, l, 0.05, x, y, z, P.hip[s], 0.17);
    }
    for (const s of [0, 1]) d = meltNear(d, arm(P, s, x, y, z, 1, ARM), 0.04, x, y, z, P.sh[s], 0.12);
    // The head sits on the shoulders with a small fold, as on the toy.
    return melt(d, egg(x, y, z, P.head, HEAD), 0.012);
  };
}

// ---- clothes, as fatter copies of the body --------------------------------
const FAT = 0.022;   // how much thicker than the body a piece of clothing is
// Sleeves. reach 0 is a short sleeve, 1 goes to the hand.
function sleeves(P, x, y, z, reach, r) {
  const upto = reach > 0 ? 0.5 + reach / 2 : 0.3;
  return Math.min(arm(P, 0, x, y, z, upto, r), arm(P, 1, x, y, z, upto, r));
}
// A hat sits on the head, and the head can turn and tilt (P.look, in
// degrees). So the edge of a hat is written in the head's own directions:
// `up` is how high a point is on the head, `front` how far to its front, and
// `at` turns a place on the head [right, up, front] into a point of the
// figure. A head that looks up takes its hat with it, and the eyes stay clear.
function headFrame(P) {
  const [a, t] = (P.look || [0, 0]).map(deg => deg * Math.PI / 180);
  const ca = Math.cos(a), sa = Math.sin(a), ct = Math.cos(t), st = Math.sin(t), h = P.head;
  const ahead = (x, z) => (x - h[0]) * sa + (z - h[2]) * ca;
  return {
    up: (x, y, z) => (y - h[1]) * ct - ahead(x, z) * st,
    front: (x, y, z) => (y - h[1]) * st + ahead(x, z) * ct,
    at: ([u, v, w]) => {
      const y2 = v * ct + w * st, z2 = -v * st + w * ct;
      return [h[0] + u * ca + z2 * sa, h[1] + y2, h[2] - u * sa + z2 * ca];
    },
  };
}
const CLOTHES = {
  hoodie: P => (x, y, z) => {
    let d = limb(x, y, z, P.chest, P.pelvis, CHEST + FAT, HIPS + FAT);
    d = melt(d, sleeves(P, x, y, z, 0.72, ARM + 0.018), 0.03);
    d = melt(d, egg(x, y, z, add(P.head, [0, -0.2, -0.11]), [0.14, 0.07, 0.09]), 0.03);
    return Math.max(d, -(along(P, x, y, z) + 0.085));
  },
  tee: P => (x, y, z) => {
    let d = limb(x, y, z, P.chest, P.pelvis, CHEST + FAT * 0.7, HIPS + FAT * 0.7);
    d = melt(d, sleeves(P, x, y, z, 0, ARM + 0.014), 0.03);
    return Math.max(d, -(along(P, x, y, z) + 0.06));
  },
  tunic: P => (x, y, z) => {
    let d = limb(x, y, z, P.chest, P.pelvis, CHEST + FAT, HIPS + FAT);
    const hem = [P.pelvis[0] - P.up[0] * 0.11, P.pelvis[1] - P.up[1] * 0.11, P.pelvis[2] - P.up[2] * 0.11];
    d = melt(d, limb(x, y, z, P.pelvis, hem, HIPS + FAT, 0.19), 0.03);
    d = melt(d, sleeves(P, x, y, z, 0, ARM + 0.016), 0.03);
    return Math.max(d, -(along(P, x, y, z) + 0.135));
  },
  beanie: P => {
    const H = headFrame(P);
    return (x, y, z) => Math.max(egg(x, y, z, P.head, [HEAD[0] + 0.02, HEAD[1] + 0.02, HEAD[2] + 0.02]), 0.1 - 0.15 * H.front(x, y, z) - H.up(x, y, z));
  },
  cuff: P => {
    const H = headFrame(P);
    return (x, y, z) => {
      const up = H.up(x, y, z), line = 0.04 - 0.15 * H.front(x, y, z);
      return Math.max(egg(x, y, z, P.head, [HEAD[0] + 0.038, HEAD[1] + 0.038, HEAD[2] + 0.038]), line + 0.045 - up, up - line - 0.115);
    };
  },
  helmet: P => {
    const H = headFrame(P);
    return (x, y, z) => Math.max(egg(x, y, z, P.head, [HEAD[0] + 0.032, HEAD[1] + 0.032, HEAD[2] + 0.032]), 0.088 - 0.1 * H.front(x, y, z) - H.up(x, y, z));
  },
  cap: P => {   // Link's long green cap
    const H = headFrame(P);
    const a = H.at([-0.03, 0.2, -0.06]), b = H.at([-0.2, 0.25, -0.2]), c = H.at([-0.36, 0.06, -0.3]);
    return (x, y, z) => {
      const d = Math.max(egg(x, y, z, P.head, [HEAD[0] + 0.02, HEAD[1] + 0.02, HEAD[2] + 0.02]), 0.085 - 0.12 * H.front(x, y, z) - H.up(x, y, z));
      return melt(d, Math.min(limb(x, y, z, a, b, 0.14, 0.075), limb(x, y, z, b, c, 0.075, 0.02)), 0.06);
    };
  },
  shoes: P => (x, y, z) => {
    let d = 1e9;
    for (const s of [0, 1]) d = Math.min(d, egg(x, y, z, add(P.ft[s], [0, -0.008, 0.03]), [0.078, 0.068, 0.108]));
    return Math.max(d, -y);
  },
  soles: P => (x, y, z) => {
    let d = 1e9;
    for (const s of [0, 1]) {
      const c = add(P.ft[s], [0, -0.008, 0.03]);
      d = Math.min(d, Math.max(egg(x, y, z, c, [0.085, 0.075, 0.115]), y - (P.ft[s][1] - 0.03)));
    }
    return Math.max(d, -y);
  },
  boots: P => (x, y, z) => {
    let d = 1e9;
    for (const s of [0, 1]) {
      const b = melt(egg(x, y, z, add(P.ft[s], [0, -0.008, 0.026]), [0.076, 0.068, 0.102]),
        limb(x, y, z, mix(P.kn[s], P.ft[s], 0.35), P.ft[s], SHIN + 0.01, ANKLE + 0.01), 0.02);
      d = Math.min(d, b);
    }
    return Math.max(d, -y);
  },
};

// Turn a distance rule into a mesh. Each corner of the mesh also learns how
// closed in it is (`near`: 0 in the open, 1 deep in a fold or on the ground),
// so the drawing can put soft shade under an arm or where a foot stands.
function grow(sdf, material) {
  const mc = new MarchingCubes(RES, material, false, false, 200000);
  mc.isolation = 0;
  const f = mc.field, half = RES / 2;
  let i = 0;
  for (let z = 0; z < RES; z++) {
    const pz = (z - half) / half * BOX;
    for (let y = 0; y < RES; y++) {
      const py = (y - half) / half * BOX + MID;
      for (let x = 0; x < RES; x++) f[i++] = -sdf((x - half) / half * BOX, py, pz);
    }
  }
  mc.update();
  const n = mc.count;
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), near = new Float32Array(n);
  const p0 = mc.geometry.attributes.position.array, n0 = mc.geometry.attributes.normal.array;
  for (let v = 0; v < n; v++) {
    const x = p0[v * 3] * BOX, y = p0[v * 3 + 1] * BOX + MID, z = p0[v * 3 + 2] * BOX;
    const l = Math.hypot(n0[v * 3], n0[v * 3 + 1], n0[v * 3 + 2]) || 1;
    const nx = n0[v * 3] / l, ny = n0[v * 3 + 1] / l, nz = n0[v * 3 + 2] / l;
    pos.set([x, y, z], v * 3); nor.set([nx, ny, nz], v * 3);
    let shut = 0, w = 0.5;
    for (const h of [0.012, 0.028, 0.055, 0.1]) {
      const d = Math.min(sdf(x + nx * h, y + ny * h, z + nz * h), y + ny * h);   // the body, or the ground
      shut += w * Math.max(h - d, 0) / h; w *= 0.62;
    }
    near[v] = Math.min(shut, 1);
  }
  mc.geometry.dispose();
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  geo.setAttribute('near', new THREE.BufferAttribute(near, 1));
  const m = new THREE.Mesh(geo, material);
  m.castShadow = m.receiveShadow = true;
  return m;
}

// ---- the face: two dots, a small line for the nose, a half-moon mouth ------
// The face is drawn flat, as on the box, then bent onto the ball of the head.
// A place on the face is (u, v): right and up as you look at it, in head
// radii. `look` is [turn, tilt] in degrees: the head is a ball, so a turned
// face is a turned head.
function face(P, ink, look) {
  const turn = look[0] * Math.PI / 180, tilt = look[1] * Math.PI / 180;
  const bend = (u, v) => {
    const z = Math.sqrt(Math.max(1 - u * u - v * v, 0));
    const y2 = v * Math.cos(tilt) + z * Math.sin(tilt), z2 = -v * Math.sin(tilt) + z * Math.cos(tilt);
    const x3 = u * Math.cos(turn) + z2 * Math.sin(turn), z3 = -u * Math.sin(turn) + z2 * Math.cos(turn);
    return [P.head[0] + HEAD[0] * 1.008 * x3, P.head[1] + HEAD[1] * 1.008 * y2, P.head[2] + HEAD[2] * 1.008 * z3];
  };
  const g = new THREE.Group();
  const put = shape => {
    const geo = new THREE.ShapeGeometry(shape, 20);
    const p = geo.attributes.position;
    for (let i = 0; i < p.count; i++) p.setXYZ(i, ...bend(p.getX(i), p.getY(i)));
    const m = new THREE.Mesh(geo, ink);
    m.layers.set(1);   // layer 1: drawn, but gets no outline of its own
    g.add(m);
  };
  // Shut eyes (P.shut, the phone's blink) are a thin line where the dots were.
  for (const u of [-0.36, 0.36]) put(new THREE.Shape().absellipse(u, 0.14, 0.064, P.shut ? 0.014 : 0.066, 0, Math.PI * 2));
  // The mouth: flat under, arched over.
  const w = 0.14, h = 0.07, my = -0.245;
  const mouth = new THREE.Shape();
  mouth.moveTo(-w, my); mouth.bezierCurveTo(-w * 0.62, my + h * 1.35, w * 0.62, my + h * 1.35, w, my);
  mouth.quadraticCurveTo(0, my - h * 0.3, -w, my);
  put(mouth);
  // The nose: one thin bent line, a little left of the middle.
  const a = [-0.02, 0.19], b = [-0.105, 0.07], c = [-0.045, -0.035], left = [], right = [];
  for (let i = 0; i <= 14; i++) {
    const t = i / 14, k = 1 - t;
    const x = k * k * a[0] + 2 * k * t * b[0] + t * t * c[0], y = k * k * a[1] + 2 * k * t * b[1] + t * t * c[1];
    const dx = 2 * k * (b[0] - a[0]) + 2 * t * (c[0] - b[0]), dy = 2 * k * (b[1] - a[1]) + 2 * t * (c[1] - b[1]);
    const n = Math.hypot(dx, dy), thick = 0.011 * (0.35 + 0.65 * Math.sin(Math.PI * t));
    left.push([x - dy / n * thick, y + dx / n * thick]); right.unshift([x + dy / n * thick, y - dx / n * thick]);
  }
  const nose = new THREE.Shape();
  [...left, ...right].forEach((q, i) => i ? nose.lineTo(q[0], q[1]) : nose.moveTo(q[0], q[1]));
  put(nose);
  return g;
}

// ---- things that are held or worn, made from plain shapes -----------------
function solid(geo, material) {
  const m = new THREE.Mesh(geo, material);
  m.castShadow = m.receiveShadow = true;
  return m;
}
const EXTRAS = {
  chain: (P, mat, color) => {
    const t = solid(new THREE.TorusGeometry(0.13, 0.011, 10, 56), mat(color || '#e9b83a', {rough: 0.28, metal: 1}));
    t.userData.tint = true;
    t.position.set(P.chest[0], P.chest[1] + 0.035, P.chest[2] + 0.02);
    t.rotation.x = Math.PI / 2 + 0.45;
    return t;
  },
  belt: (P, mat, color) => {
    const g = new THREE.Group();
    const t = solid(new THREE.TorusGeometry(0.15, 0.019, 10, 48), mat(color || '#6b4526', {rough: 0.7}));
    t.userData.tint = true;
    t.rotation.x = Math.PI / 2;
    const b = solid(new THREE.BoxGeometry(0.055, 0.05, 0.02), mat('#e9b83a', {rough: 0.3, metal: 1}));
    b.position.z = 0.156;
    g.add(t, b);
    g.position.set(P.pelvis[0] + P.up[0] * 0.03, P.pelvis[1] + P.up[1] * 0.03, P.pelvis[2] + P.up[2] * 0.03);
    return g;
  },
  shield: (P, mat) => {
    const s = new THREE.Shape();
    s.moveTo(-0.13, 0.15); s.lineTo(0.13, 0.15); s.lineTo(0.13, -0.02);
    s.quadraticCurveTo(0.12, -0.14, 0, -0.2); s.quadraticCurveTo(-0.12, -0.14, -0.13, -0.02); s.closePath();
    const bevel = {bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.01, bevelSegments: 3};
    const g = new THREE.Group();
    const rim = solid(new THREE.ExtrudeGeometry(s, {depth: 0.012, ...bevel}), mat('#c9ced6', {rough: 0.35, metal: 0.9}));
    rim.scale.set(1.1, 1.1, 1);
    const front = solid(new THREE.ExtrudeGeometry(s, {depth: 0.012, ...bevel}), mat('#2f55b8', {rough: 0.5}));
    front.position.z = 0.016;
    const tri = new THREE.Shape();
    tri.moveTo(-0.05, 0.02); tri.lineTo(0.05, 0.02); tri.lineTo(0, 0.105); tri.closePath();
    const mark = solid(new THREE.ExtrudeGeometry(tri, {depth: 0.008, bevelEnabled: false}), mat('#f2c53d', {rough: 0.3, metal: 0.8}));
    mark.position.z = 0.04;
    g.add(rim, front, mark);
    g.position.set(P.ha[0][0] - 0.02, P.ha[0][1] + 0.01, P.ha[0][2] + 0.05);
    g.rotation.set(-0.08, -0.3, 0.05);
    g.scale.setScalar(0.92);
    return g;
  },
  sword: (P, mat) => {
    const g = new THREE.Group();
    const blade = solid(new THREE.BoxGeometry(0.036, 0.36, 0.012), mat('#e6ebf2', {rough: 0.2, metal: 1}));
    blade.position.y = 0.23;
    const guard = solid(new THREE.BoxGeometry(0.13, 0.026, 0.034), mat('#3b3fb5', {rough: 0.4}));
    guard.position.y = 0.045;
    const grip = solid(new THREE.CylinderGeometry(0.013, 0.013, 0.09, 10), mat('#3b3fb5', {rough: 0.6}));
    g.add(blade, guard, grip);
    g.position.set(P.ha[1][0], P.ha[1][1], P.ha[1][2] + 0.03);
    g.rotation.set(0.45, 0, -0.12);
    return g;
  },
  board: (P, mat, color) => {   // a skateboard under the feet, lying along x
    const s = new THREE.Shape();
    const L = 0.36, W = 0.1;
    s.moveTo(-L + W, -W); s.lineTo(L - W, -W); s.absarc(L - W, 0, W, -Math.PI / 2, Math.PI / 2, false);
    s.lineTo(-L + W, W); s.absarc(-L + W, 0, W, Math.PI / 2, Math.PI * 1.5, false);
    const g = new THREE.Group();
    const deck = solid(new THREE.ExtrudeGeometry(s, {depth: 0.016, bevelEnabled: true, bevelSize: 0.006, bevelThickness: 0.004, bevelSegments: 2}),
      mat(color || '#18b7a0', {rough: 0.6}));
    deck.userData.tint = true;
    deck.rotation.x = -Math.PI / 2;
    deck.position.y = 0.062;
    g.add(deck);
    for (const x of [-0.22, 0.22]) {
      const truck = solid(new THREE.BoxGeometry(0.03, 0.02, 0.15), mat('#b9bec6', {rough: 0.35, metal: 1}));
      truck.position.set(x, 0.05, 0);
      g.add(truck);
      for (const z of [-0.085, 0.085]) {
        const w = solid(new THREE.CylinderGeometry(0.03, 0.03, 0.034, 18), mat('#f4efe6', {rough: 0.5}));
        w.rotation.x = Math.PI / 2;
        w.position.set(x, 0.03, z);
        g.add(w);
      }
    }
    g.userData.lift = 0.085;
    return g;
  },
  crate: (P, mat, color) => {   // a box carried in both hands
    const g = new THREE.Group();
    const box = solid(new THREE.BoxGeometry(0.21, 0.15, 0.16), mat(color || '#c9925a', {rough: 0.8}));
    box.userData.tint = true;
    const band = solid(new THREE.BoxGeometry(0.218, 0.032, 0.168), mat('#9a6a3c', {rough: 0.8}));
    band.position.y = 0.03;
    g.add(box, band);
    g.position.set((P.ha[0][0] + P.ha[1][0]) / 2, P.ha[1][1] + 0.035, P.ha[1][2] + 0.065);
    return g;
  },
  broom: (P, mat, color) => {   // held in both hands, its head on the ground in front
    const g = new THREE.Group();
    const hands = new THREE.Vector3((P.ha[0][0] + P.ha[1][0]) / 2, P.ha[1][1] + 0.01, P.ha[1][2]);
    const low = new THREE.Vector3(hands.x + 0.09, 0.035, hands.z + 0.27);
    const top = hands.clone().add(hands.clone().sub(low).multiplyScalar(0.25));
    const stick = solid(new THREE.CylinderGeometry(0.012, 0.012, top.distanceTo(low), 8), mat(color || '#a9774d', {rough: 0.7}));
    stick.userData.tint = true;
    stick.position.copy(top).add(low).multiplyScalar(0.5);
    stick.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), top.clone().sub(low).normalize());
    const head = solid(new THREE.BoxGeometry(0.22, 0.07, 0.06), mat('#e9c46a', {rough: 0.9}));
    head.position.copy(low);
    head.rotation.y = -0.3;
    g.add(stick, head);
    return g;
  },
};

// `look` is [turn, tilt] of the head in degrees. `ink` is the material of the
// eyes, nose and mouth.
// Each part remembers which piece of `wear` it belongs to (`piece`), and
// whether it takes that piece's colour (`tint`). So one built figure can be
// shown again with fewer pieces and in other colours (pack.js), and the slow
// work is done once for each pose.
export function makeSmiski({pose = 'stand', wear = [], skin, mat, ink, look = [0, 0], shut = false}) {
  const P = joints(pose);
  P.look = look;
  P.shut = shut;
  const g = new THREE.Group();
  const figure = new THREE.Group();
  figure.add(grow(body(P), skin), face(P, ink || new THREE.MeshBasicMaterial({color: FACE, side: THREE.DoubleSide}), look));
  wear.forEach(([name, color, opts], slot) => {
    if (CLOTHES[name]) {
      const piece = grow(CLOTHES[name](P), mat(color, opts || {rough: 0.95}));
      piece.userData.slot = slot; piece.userData.piece = name; piece.userData.tint = true;
      figure.add(piece);
    } else if (EXTRAS[name]) {
      const e = EXTRAS[name](P, mat, color);
      e.traverse(m => { m.userData.piece = name; if (m.userData.tint) m.userData.slot = slot; });
      if (e.userData.lift) { figure.position.y = e.userData.lift; g.add(e); } else figure.add(e);
    }
  });
  g.add(figure);
  return g;
}
