// The 3D world the five games are drawn in.
//
// A game describes one frame as plain shapes: boxes, balls, rods, flat
// discs, and meshes it built once. `Scene` only writes those shapes down as
// numbers, so the whole picture code runs in `node --test` with no screen.
// `Renderer` is the part that needs a graphics card: it paints a scene with
// a sun, real shadows, fog, a sky and a soft glow round bright things.
//
// Distances are metres. y is up. Colours are the usual "#rrggbb" words.
// Nothing here loads a file: every shape and every shader is written below.

export const VW = 1920, VH = 1080;
const TAU = Math.PI * 2;

// ------------------------------------------------------------- colour
const lin = c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
const colours = new Map();
// A colour word as the three numbers light is counted in. A list of three
// numbers passes through, so a blended colour can be handed in again.
export function rgb(c) {
  if (typeof c !== 'string') return c;
  let v = colours.get(c);
  if (!v) {
    let h = c[0] === '#' ? c.slice(1) : c;
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    const n = parseInt(h, 16) || 0;
    v = [lin(((n >> 16) & 255) / 255), lin(((n >> 8) & 255) / 255), lin((n & 255) / 255)];
    colours.set(c, v);
  }
  return v;
}
export function blend(a, b, t) {
  a = rgb(a); b = rgb(b);
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}
export const shade = (c, k) => { c = rgb(c); return [c[0] * k, c[1] * k, c[2] * k]; };

// ------------------------------------------------------------- vectors
export const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
export const mulS = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const len = a => Math.hypot(a[0], a[1], a[2]);
export const norm = a => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
export const mix3 = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

function perspective(o, fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2);
  o.fill(0);
  o[0] = f / aspect; o[5] = f; o[10] = (far + near) / (near - far); o[11] = -1; o[14] = (2 * far * near) / (near - far);
}
function ortho(o, r, near, far) {
  o.fill(0);
  o[0] = 1 / r; o[5] = 1 / r; o[10] = -2 / (far - near); o[14] = -(far + near) / (far - near); o[15] = 1;
}
function lookAt(o, eye, target, up) {
  const z = norm(sub(eye, target)), x = norm(cross(up, z)), y = cross(z, x);
  o[0] = x[0]; o[1] = y[0]; o[2] = z[0]; o[3] = 0;
  o[4] = x[1]; o[5] = y[1]; o[6] = z[1]; o[7] = 0;
  o[8] = x[2]; o[9] = y[2]; o[10] = z[2]; o[11] = 0;
  o[12] = -dot(x, eye); o[13] = -dot(y, eye); o[14] = -dot(z, eye); o[15] = 1;
  return [x, y, z];
}
function mul4(o, a, b) {
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
    o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
  }
}

// ------------------------------------------------------------- shapes
let meshes = 0;
// A shape as corners (`pos`), the way each corner faces (`nrm`), triangles
// (`idx`) and, if it has its own colours, `col` (red, green, blue, glow).
export function makeMesh(pos, nrm, idx, col = null) {
  const n = pos.length / 3;
  return { id: ++meshes, n, pos: Float32Array.from(pos), nrm: Float32Array.from(nrm), col: col ? Float32Array.from(col) : null, idx: (n > 65535 ? Uint32Array : Uint16Array).from(idx) };
}
// A cube one metre wide. `r` rounds its edges (0 is sharp).
function cubeMesh(r) {
  const P = [], N = [], I = [];
  const lines = r ? [-1, -1 + r * 0.35, -1 + r, 1 - r, 1 - r * 0.35, 1] : [-1, 1], k = lines.length;
  for (const n of [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]) {
    const u = [n[1], n[2], n[0]], v = cross(n, u), base = P.length / 3;
    for (const tj of lines) for (const ti of lines) {
      const q = [n[0] + u[0] * ti + v[0] * tj, n[1] + u[1] * ti + v[1] * tj, n[2] + u[2] * ti + v[2] * tj];
      if (!r) { P.push(q[0] / 2, q[1] / 2, q[2] / 2); N.push(...n); continue; }
      const inner = q.map(c => Math.max(-1 + r, Math.min(1 - r, c))), d = norm(sub(q, inner));
      P.push((inner[0] + d[0] * r) / 2, (inner[1] + d[1] * r) / 2, (inner[2] + d[2] * r) / 2);
      N.push(...d);
    }
    for (let j = 0; j < k - 1; j++) for (let i = 0; i < k - 1; i++) {
      const a = base + j * k + i;
      I.push(a, a + 1, a + k + 1, a, a + k + 1, a + k);
    }
  }
  return makeMesh(P, N, I);
}
function ballMesh(seg = 18, rings = 11) {
  const P = [], N = [], I = [];
  for (let j = 0; j <= rings; j++) for (let i = 0; i <= seg; i++) {
    const a = (i / seg) * TAU, b = (j / rings) * Math.PI, x = Math.sin(b) * Math.cos(a), y = Math.cos(b), z = Math.sin(b) * Math.sin(a);
    P.push(x, y, z); N.push(x, y, z);
  }
  for (let j = 0; j < rings; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i;
    I.push(a, a + 1, a + seg + 2, a, a + seg + 2, a + seg + 1);
  }
  return makeMesh(P, N, I);
}
// A post from y = 0 up to y = 1, one metre in radius. `top` is the radius at
// the top: 1 is a cylinder, 0 is a cone.
function postMesh(top, seg = 16) {
  const P = [], N = [], I = [], slope = 1 - top;
  for (let i = 0; i <= seg; i++) {
    const a = (i / seg) * TAU, c = Math.cos(a), s = Math.sin(a), n = norm([c, slope, s]);
    P.push(c, 0, s, c * top, 1, s * top); N.push(...n, ...n);
  }
  for (let i = 0; i < seg; i++) { const a = i * 2; I.push(a, a + 1, a + 3, a, a + 3, a + 2); }
  for (const [y, rad, ny] of [[0, 1, -1], [1, top, 1]]) {
    if (!rad) continue;
    const mid = P.length / 3;
    P.push(0, y, 0); N.push(0, ny, 0);
    for (let i = 0; i <= seg; i++) { const a = (i / seg) * TAU; P.push(Math.cos(a) * rad, y, Math.sin(a) * rad); N.push(0, ny, 0); }
    for (let i = 0; i < seg; i++) I.push(mid, mid + 1 + i, mid + 2 + i);
  }
  return makeMesh(P, N, I);
}
// A flat round plate lying on the ground. `inner` cuts a hole: a ring.
function discMesh(inner = 0, seg = 40) {
  const P = [], N = [], I = [];
  for (let i = 0; i <= seg; i++) {
    const a = (i / seg) * TAU, c = Math.cos(a), s = Math.sin(a);
    P.push(c * inner, 0, s * inner, c, 0, s); N.push(0, 1, 0, 0, 1, 0);
  }
  for (let i = 0; i < seg; i++) { const a = i * 2; I.push(a, a + 1, a + 3, a, a + 3, a + 2); }
  return makeMesh(P, N, I);
}
export const SHAPES = { box: cubeMesh(0), block: cubeMesh(0.28), ball: ballMesh(), rod: postMesh(1), cone: postMesh(0), disc: discMesh(0) };
const rings = new Map();
function ringMesh(inner) {
  const key = Math.round(inner * 40);
  if (!rings.has(key)) rings.set(key, discMesh(key / 40));
  return rings.get(key);
}

// A flat outline pulled into a solid. `points` is the outline as [x, y]
// pairs, and the solid is `depth` thick along z, centred on z = 0.
export function extrude(points, depth = 1) {
  const P = [], N = [], I = [], n = points.length, h = depth / 2;
  let area = 0;
  for (let i = 0; i < n; i++) { const [ax, ay] = points[i], [bx, by] = points[(i + 1) % n]; area += ax * by - bx * ay; }
  const pts = area < 0 ? [...points].reverse() : points;
  for (let i = 0; i < n; i++) {
    const [ax, ay] = pts[i], [bx, by] = pts[(i + 1) % n], nx = by - ay, ny = ax - bx, l = Math.hypot(nx, ny) || 1, b = P.length / 3;
    P.push(ax, ay, h, bx, by, h, bx, by, -h, ax, ay, -h);
    for (let k = 0; k < 4; k++) N.push(nx / l, ny / l, 0);
    I.push(b, b + 1, b + 2, b, b + 2, b + 3);
  }
  // The two faces, cut into triangles one ear at a time.
  const left = pts.map((_, i) => i), tris = [];
  const turn = (a, b, c) => (pts[b][0] - pts[a][0]) * (pts[c][1] - pts[a][1]) - (pts[b][1] - pts[a][1]) * (pts[c][0] - pts[a][0]);
  const holds = (a, b, c, p) => turn(a, b, p) >= 0 && turn(b, c, p) >= 0 && turn(c, a, p) >= 0;
  for (let guard = 0; left.length > 3 && guard < n * n; guard++) {
    let cut = false;
    for (let i = 0; i < left.length; i++) {
      const a = left[(i + left.length - 1) % left.length], b = left[i], c = left[(i + 1) % left.length];
      if (turn(a, b, c) <= 0) continue;
      if (left.some(p => p !== a && p !== b && p !== c && holds(a, b, c, p))) continue;
      tris.push(a, b, c);
      left.splice(i, 1);
      cut = true;
      break;
    }
    if (!cut) break;
  }
  if (left.length === 3) tris.push(...left);
  for (const [z, nz] of [[h, 1], [-h, -1]]) {
    const b = P.length / 3;
    for (const [x, y] of pts) { P.push(x, y, z); N.push(0, 0, nz); }
    for (const i of tris) I.push(b + i);
  }
  return makeMesh(P, N, I);
}
// A shape turned on a wheel: `profile` is [radius, height] pairs, bottom to top.
export function lathe(profile, seg = 18) {
  const P = [], N = [], I = [], m = profile.length;
  for (let j = 0; j < m; j++) {
    const [r, y] = profile[j], [r0, y0] = profile[Math.max(0, j - 1)], [r1, y1] = profile[Math.min(m - 1, j + 1)];
    const dr = r1 - r0, dy = y1 - y0, l = Math.hypot(dr, dy) || 1;
    for (let i = 0; i <= seg; i++) {
      const a = (i / seg) * TAU, c = Math.cos(a), s = Math.sin(a);
      P.push(c * r, y, s * r); N.push((c * dy) / l, -dr / l, (s * dy) / l);
    }
  }
  for (let j = 0; j < m - 1; j++) for (let i = 0; i < seg; i++) {
    const a = j * (seg + 1) + i;
    I.push(a, a + 1, a + seg + 2, a, a + seg + 2, a + seg + 1);
  }
  return makeMesh(P, N, I);
}
// Ground with hills. `at(x, z)` gives the height there, or [height, colour].
export function ground(x0, z0, x1, z1, nx, nz, at) {
  const P = [], N = [], C = [], I = [], dx = (x1 - x0) / nx, dz = (z1 - z0) / nz;
  const high = (x, z) => { const v = at(x, z); return typeof v === 'number' ? v : v[0]; };
  for (let j = 0; j <= nz; j++) for (let i = 0; i <= nx; i++) {
    const x = x0 + i * dx, z = z0 + j * dz, v = at(x, z), y = typeof v === 'number' ? v : v[0], c = typeof v === 'number' ? [1, 1, 1] : rgb(v[1]);
    const e = Math.min(dx, dz) * 0.5, n = norm([high(x - e, z) - high(x + e, z), 2 * e, high(x, z - e) - high(x, z + e)]);
    P.push(x, y, z); N.push(...n); C.push(c[0], c[1], c[2], 0);
  }
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {
    const a = j * (nx + 1) + i;
    I.push(a, a + nx + 1, a + 1, a + 1, a + nx + 1, a + nx + 2);
  }
  return makeMesh(P, N, I, C);
}

// ------------------------------------------------------------- the pen
// Where the next shape goes. `push` remembers the place, `move` and `turn`
// change it, `pop` goes back: the way a canvas does it, in three directions.
const UP = [0, 1, 0];
export class Pen {
  constructor() {
    this.m = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0];
    this.stack = [];
    this.w = new Array(12);
  }
  push() { this.stack.push(this.m.slice()); return this; }
  pop() { this.m = this.stack.pop() || this.m; return this; }
  home() { this.m = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]; return this; }
  move(x, y, z) {
    const m = this.m;
    m[9] += m[0] * x + m[3] * y + m[6] * z; m[10] += m[1] * x + m[4] * y + m[7] * z; m[11] += m[2] * x + m[5] * y + m[8] * z;
    return this;
  }
  // Mixes two of the three directions: a turn.
  spin(a, i, j) {
    const m = this.m, c = Math.cos(a), s = Math.sin(a);
    for (let k = 0; k < 3; k++) { const p = m[i + k], q = m[j + k]; m[i + k] = p * c + q * s; m[j + k] = q * c - p * s; }
    return this;
  }
  turnX(a) { return this.spin(a, 3, 6); }
  turnY(a) { return this.spin(-a, 0, 6); }
  turnZ(a) { return this.spin(a, 0, 3); }
  size(x, y = x, z = x) {
    const m = this.m;
    for (let k = 0; k < 3; k++) { m[k] *= x; m[3 + k] *= y; m[6 + k] *= z; }
    return this;
  }
  // Sets the place outright: a corner `o` and the three directions from it.
  frame(o, x, y, z) { this.m = [x[0], x[1], x[2], y[0], y[1], y[2], z[0], z[1], z[2], o[0], o[1], o[2]]; return this; }
  // Where a point of this place is in the world.
  at(x = 0, y = 0, z = 0) {
    const m = this.m;
    return [m[9] + m[0] * x + m[3] * y + m[6] * z, m[10] + m[1] * x + m[4] * y + m[7] * z, m[11] + m[2] * x + m[5] * y + m[8] * z];
  }
  put(mesh, ox, oy, oz, ax, ay, az, bx, by, bz, cx, cy, cz, color, mat) {
    const m = this.m, w = this.w;
    for (let k = 0; k < 3; k++) {
      const X = m[k], Y = m[3 + k], Z = m[6 + k];
      w[k] = X * ax + Y * ay + Z * az; w[3 + k] = X * bx + Y * by + Z * bz; w[6 + k] = X * cx + Y * cy + Z * cz;
      w[9 + k] = m[9 + k] + X * ox + Y * oy + Z * oz;
    }
    this.emit(mesh, w, color, mat);
    return this;
  }
  // A box with its middle at (x, y, z). `block` is the same with soft edges.
  box(x, y, z, w, h, d, color, mat) { return this.put(SHAPES.box, x, y, z, w, 0, 0, 0, h, 0, 0, 0, d, color, mat); }
  block(x, y, z, w, h, d, color, mat) { return this.put(SHAPES.block, x, y, z, w, 0, 0, 0, h, 0, 0, 0, d, color, mat); }
  // A ball. `ry` and `rz` squash it into an egg.
  ball(x, y, z, r, color, mat, ry = r, rz = r) { return this.put(SHAPES.ball, x, y, z, r, 0, 0, 0, ry, 0, 0, 0, rz, color, mat); }
  between(mesh, ax, ay, az, bx, by, bz, r, color, mat) {
    const d = [bx - ax, by - ay, bz - az], l = len(d);
    if (l < 1e-6) return this;
    const u = norm(cross(d, Math.abs(d[1]) > l * 0.9 ? [1, 0, 0] : UP)), v = norm(cross(d, u));
    return this.put(mesh, ax, ay, az, u[0] * r, u[1] * r, u[2] * r, d[0], d[1], d[2], v[0] * r, v[1] * r, v[2] * r, color, mat);
  }
  // A round bar from one point to another, and one that ends in a point.
  rod(ax, ay, az, bx, by, bz, r, color, mat) { return this.between(SHAPES.rod, ax, ay, az, bx, by, bz, r, color, mat); }
  cone(ax, ay, az, bx, by, bz, r, color, mat) { return this.between(SHAPES.cone, ax, ay, az, bx, by, bz, r, color, mat); }
  // A bar with round ends: an arm, a leg, a rail.
  cap(ax, ay, az, bx, by, bz, r, color, mat) {
    this.rod(ax, ay, az, bx, by, bz, r, color, mat);
    this.ball(ax, ay, az, r, color, mat);
    return this.ball(bx, by, bz, r, color, mat);
  }
  // A flat round plate lying flat, and one with a hole in it.
  disc(x, y, z, r, color, mat, inner = 0) { return this.put(inner ? ringMesh(inner) : SHAPES.disc, x, y, z, r, 0, 0, 0, 1, 0, 0, 0, r, color, mat); }
  // A shape the game built (extrude, lathe, ground, Builder), at this place.
  mesh(mesh, color = '#ffffff', mat) { return this.put(mesh, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, color, mat); }
}

// Many shapes melted into one, made once and drawn every frame for the cost
// of one: a stadium, a street, a forest. It takes the pen's own calls.
export class Builder extends Pen {
  constructor() {
    super();
    // Plain number rows that grow, so a street of thousands of boxes is
    // built in a few milliseconds and no frame waits on it.
    this.V = new Float32Array(10 * 4096); this.I = new Uint32Array(6 * 4096); this.nv = 0; this.ni = 0;
  }
  emit(mesh, w, color, mat) {
    const c = rgb(color), glow = typeof mat === 'number' ? mat : mat?.glow || 0, base = this.nv, { pos, nrm, col, idx, n } = mesh;
    if ((base + n) * 10 > this.V.length) { const V = new Float32Array(Math.max(this.V.length * 2, (base + n) * 10)); V.set(this.V); this.V = V; }
    if (this.ni + idx.length > this.I.length) { const I = new Uint32Array(Math.max(this.I.length * 2, this.ni + idx.length)); I.set(this.I); this.I = I; }
    const V = this.V, I = this.I;
    const Xx = w[0], Xy = w[1], Xz = w[2], Yx = w[3], Yy = w[4], Yz = w[5], Zx = w[6], Zy = w[7], Zz = w[8];
    // The three directions a face's own direction is turned by, so a
    // stretched shape is still lit the right way.
    const ax = Yy * Zz - Yz * Zy, ay = Yz * Zx - Yx * Zz, az = Yx * Zy - Yy * Zx;
    const bx = Zy * Xz - Zz * Xy, by = Zz * Xx - Zx * Xz, bz = Zx * Xy - Zy * Xx;
    const cx = Xy * Yz - Xz * Yy, cy = Xz * Yx - Xx * Yz, cz = Xx * Yy - Xy * Yx;
    for (let i = 0, o = base * 10; i < n; i++, o += 10) {
      const x = pos[i * 3], y = pos[i * 3 + 1], z = pos[i * 3 + 2], p = nrm[i * 3], q = nrm[i * 3 + 1], r = nrm[i * 3 + 2];
      V[o] = w[9] + Xx * x + Yx * y + Zx * z; V[o + 1] = w[10] + Xy * x + Yy * y + Zy * z; V[o + 2] = w[11] + Xz * x + Yz * y + Zz * z;
      const nx = ax * p + bx * q + cx * r, ny = ay * p + by * q + cy * r, nz = az * p + bz * q + cz * r, l = Math.hypot(nx, ny, nz) || 1;
      V[o + 3] = nx / l; V[o + 4] = ny / l; V[o + 5] = nz / l;
      if (col) { V[o + 6] = c[0] * col[i * 4]; V[o + 7] = c[1] * col[i * 4 + 1]; V[o + 8] = c[2] * col[i * 4 + 2]; V[o + 9] = glow + col[i * 4 + 3]; }
      else { V[o + 6] = c[0]; V[o + 7] = c[1]; V[o + 8] = c[2]; V[o + 9] = glow; }
    }
    for (let i = 0; i < idx.length; i++) I[this.ni + i] = base + idx[i];
    this.nv += n;
    this.ni += idx.length;
  }
  done() {
    const n = this.nv, pos = new Float32Array(n * 3), nrm = new Float32Array(n * 3), col = new Float32Array(n * 4), V = this.V;
    for (let i = 0, o = 0; i < n; i++, o += 10) {
      pos[i * 3] = V[o]; pos[i * 3 + 1] = V[o + 1]; pos[i * 3 + 2] = V[o + 2];
      nrm[i * 3] = V[o + 3]; nrm[i * 3 + 1] = V[o + 4]; nrm[i * 3 + 2] = V[o + 5];
      col[i * 4] = V[o + 6]; col[i * 4 + 1] = V[o + 7]; col[i * 4 + 2] = V[o + 8]; col[i * 4 + 3] = V[o + 9];
    }
    return { id: ++meshes, n, pos, nrm, col, packed: V.subarray(0, n * 10), idx: n > 65535 ? this.I.slice(0, this.ni) : Uint16Array.from(this.I.subarray(0, this.ni)) };
  }
}

// ------------------------------------------------------------- one frame
const INST = 20, SPRITE = 12;
const grow = (b, size) => { if ((b.n + 1) * size > b.a.length) { const a = new Float32Array(b.a.length * 2); a.set(b.a); b.a = a; } };
const DAY = {
  eye: [0, 5, 10], target: [0, 0, 0], up: UP, fov: 45, near: 0.3, far: 600,
  sun: [0.4, 0.8, 0.45], sunColor: '#fff1d6', sunPower: 2.6,
  sky: ['#2a66c8', '#9cc6f0', '#5c6b70'], ambient: 1, skyLight: null, groundLight: null,
  sunDisc: 1, stars: 0, clouds: 0, fog: 0.004, fogColor: null,
  shadow: null, bloom: 0.7, exposure: 1, vignette: 0.55, jitter: null,
};
export class Scene extends Pen {
  constructor() {
    super();
    this.lists = new Map();
    this.sprites = { a: new Float32Array(SPRITE * 256), n: 0 };
    this.lights = [];
    this.dropped = [];
    this.view = new Float32Array(16); this.proj = new Float32Array(16); this.vp = new Float32Array(16);
    this.axes = [[1, 0, 0], UP, [0, 0, 1]];
    this.env = { ...DAY };
    this.look({});
  }
  // Starts a frame: where the camera is, the sun, the sky. Whatever a game
  // leaves out keeps its daylight value (DAY, above).
  look(o) {
    for (const l of this.lists.values()) l.solid.n = l.soft.n = 0;
    this.sprites.n = 0;
    this.lights.length = 0;
    this.stack.length = 0;
    this.home();
    const e = (this.env = { ...DAY, ...o });
    e.sun = norm(e.sun);
    this.axes = lookAt(this.view, e.eye, e.target, e.up);
    perspective(this.proj, (e.fov * Math.PI) / 180, VW / VH, e.near, e.far);
    mul4(this.vp, this.proj, this.view);
    return this;
  }
  // Where a point of the world is on the 1920 by 1080 board: [x, y, pixels
  // for one metre there, whether it is in front of the camera].
  project(x, y, z) {
    const m = this.vp, w = m[3] * x + m[7] * y + m[11] * z + m[15];
    const cx = m[0] * x + m[4] * y + m[8] * z + m[12], cy = m[1] * x + m[5] * y + m[9] * z + m[13], k = Math.max(w, 0.01);
    return [(cx / k * 0.5 + 0.5) * VW, (0.5 - cy / k * 0.5) * VH, (this.proj[5] * VH * 0.5) / k, w > 0.01];
  }
  // Says a shape the game built will not be drawn again, so the graphics
  // card can let go of it. A game that builds new ground as it goes (a
  // street that never ends) must call this for the ground left behind.
  drop(mesh) {
    if (this.lists.delete(mesh)) this.dropped.push(mesh.id);
    return this;
  }
  emit(mesh, w, color, mat) {
    const c = rgb(color);
    let glow = 0, gloss = 0.2, alpha = 1, fx = 0, p = 1;
    if (typeof mat === 'number') glow = mat;
    else if (mat) { glow = mat.glow || 0; gloss = mat.gloss ?? 0.2; alpha = mat.alpha ?? 1; fx = mat.fx || 0; p = mat.p ?? 1; }
    let l = this.lists.get(mesh);
    if (!l) this.lists.set(mesh, (l = { mesh, solid: { a: new Float32Array(INST * 16), n: 0 }, soft: { a: new Float32Array(INST * 4), n: 0 } }));
    const b = alpha < 1 ? l.soft : l.solid;
    grow(b, INST);
    const a = b.a, i = b.n++ * INST;
    a[i] = w[0]; a[i + 1] = w[3]; a[i + 2] = w[6]; a[i + 3] = w[9];
    a[i + 4] = w[1]; a[i + 5] = w[4]; a[i + 6] = w[7]; a[i + 7] = w[10];
    a[i + 8] = w[2]; a[i + 9] = w[5]; a[i + 10] = w[8]; a[i + 11] = w[11];
    a[i + 12] = c[0]; a[i + 13] = c[1]; a[i + 14] = c[2]; a[i + 15] = alpha;
    a[i + 16] = glow; a[i + 17] = gloss; a[i + 18] = fx; a[i + 19] = p;
  }
  sprite(ax, ay, az, bx, by, bz, size, color, alpha, kind) {
    if (!(size > 0) || !(alpha > 0)) return this;
    const b = this.sprites, c = rgb(color);
    grow(b, SPRITE);
    const a = b.a, i = b.n++ * SPRITE;
    a[i] = ax; a[i + 1] = ay; a[i + 2] = az; a[i + 3] = bx; a[i + 4] = by; a[i + 5] = bz; a[i + 6] = size;
    a[i + 7] = c[0]; a[i + 8] = c[1]; a[i + 9] = c[2]; a[i + 10] = alpha; a[i + 11] = kind;
    return this;
  }
  // Light with no body, in world places (the pen's place is not used). A
  // glow adds light, a puff is dust or smoke, a streak is a line of light.
  glow(x, y, z, size, color, alpha = 1) { return this.sprite(x, y, z, x, y, z, size, color, alpha, 0); }
  puff(x, y, z, size, color, alpha = 1) { return this.sprite(x, y, z, x, y, z, size, color, alpha, 1); }
  streak(ax, ay, az, bx, by, bz, width, color, alpha = 1) { return this.sprite(ax, ay, az, bx, by, bz, width, color, alpha, 0); }
  // A lamp that lights what is near it. Four a frame at most.
  light(x, y, z, color, reach = 6, power = 2) {
    if (this.lights.length < 4) this.lights.push({ x, y, z, c: shade(color, power), reach });
    return this;
  }
}

// ------------------------------------------------------------- the painter
const NOISE = `
float hash(vec2 p){ p = fract(p*vec2(123.34, 456.21)); p += dot(p, p+45.32); return fract(p.x*p.y); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }`;
const VS = `#version 300 es
layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNrm; layout(location=2) in vec4 aCol;
layout(location=3) in vec4 iM0; layout(location=4) in vec4 iM1; layout(location=5) in vec4 iM2;
layout(location=6) in vec4 iCol; layout(location=7) in vec4 iMat;
uniform mat4 uVP;
out vec3 vW; out vec3 vN; out vec4 vCol; out vec4 vMat;
void main(){
  vec4 p = vec4(aPos, 1.);
  vW = vec3(dot(iM0, p), dot(iM1, p), dot(iM2, p));
  vec3 X = vec3(iM0.x, iM1.x, iM2.x), Y = vec3(iM0.y, iM1.y, iM2.y), Z = vec3(iM0.z, iM1.z, iM2.z);
  vN = cross(Y, Z)*aNrm.x + cross(Z, X)*aNrm.y + cross(X, Y)*aNrm.z;
  vCol = vec4(aCol.rgb*iCol.rgb, iCol.a);
  vMat = vec4(iMat.x + aCol.a, iMat.yzw);
  gl_Position = uVP*vec4(vW, 1.);
}`;
const FS = `#version 300 es
precision highp float; precision highp sampler2DShadow;
in vec3 vW; in vec3 vN; in vec4 vCol; in vec4 vMat; out vec4 o;
uniform vec3 uEye, uSun, uSunCol, uSkyCol, uGroundCol, uFogCol;
uniform float uFog, uTime, uShadowOn, uTexel;
uniform sampler2DShadow uShadow; uniform mat4 uShadowVP;
uniform vec4 uLP[4]; uniform vec3 uLC[4];
${NOISE}
void main(){
  vec3 N = normalize(vN), V = normalize(uEye - vW);
  if (dot(N, V) < 0.) N = -N;
  vec3 alb = vCol.rgb; float gloss = vMat.y; int fx = int(vMat.z + .5);
  if (fx == 1) {
    N = normalize(N + .05*vec3(sin(vW.x*1.7 + uTime*1.3) + sin(vW.z*2.3 - uTime), 0., sin(vW.z*1.9 + uTime*1.1) + sin(vW.x*2.9 + uTime*.7)));
  } else if (fx == 2) {
    alb *= .8 + .4*(noise(vW.xz*vMat.w)*.6 + noise(vW.xz*vMat.w*4.3)*.4);
  } else if (fx == 3) {
    alb *= (1. + .09*sign(sin(vW.z*3.14159/vMat.w)))*(.9 + .2*noise(vW.xz*9.));
  }
  float sh = 1.;
  if (uShadowOn > .5) {
    vec4 s = uShadowVP*vec4(vW + N*.05, 1.); vec3 c = s.xyz*.5 + .5;
    if (c.x > 0. && c.x < 1. && c.y > 0. && c.y < 1. && c.z < 1.) {
      c.z -= .0015;
      // textureLod, so the card needs no slope here (Windows will not work one out inside an "if").
      sh = (textureLod(uShadow, c + vec3(-uTexel, -uTexel, 0.), 0.) + textureLod(uShadow, c + vec3(uTexel, -uTexel, 0.), 0.)
          + textureLod(uShadow, c + vec3(-uTexel, uTexel, 0.), 0.) + textureLod(uShadow, c + vec3(uTexel, uTexel, 0.), 0.))*.25;
    }
  }
  float nl = dot(N, uSun), diff = max(nl, 0.)*sh;
  vec3 hemi = mix(uGroundCol, uSkyCol, N.y*.5 + .5);
  vec3 H = normalize(uSun + V);
  float spec = pow(max(dot(N, H), 0.), mix(8., 140., gloss))*gloss*2.5*sh*step(0., nl);
  float fres = pow(1. - max(dot(N, V), 0.), 4.);
  vec3 col = alb*(hemi + uSunCol*diff) + uSunCol*spec + uSkyCol*fres*(.12 + gloss*.6);
  for (int i = 0; i < 4; i++) {
    vec3 d = uLP[i].xyz - vW; float r = length(d), att = max(1. - r/uLP[i].w, 0.);
    col += alb*uLC[i]*att*att*(max(dot(N, d/max(r, 1e-3)), 0.)*.8 + .2);
  }
  col += alb*vMat.x;
  if (fx == 1) col = mix(col, uSkyCol*1.4, fres*.75);
  float dist = length(uEye - vW);
  col = mix(col, uFogCol, 1. - exp(-dist*dist*uFog*uFog));
  o = vec4(col, vCol.a);
}`;
const DEPTH_FS = `#version 300 es
precision highp float; in vec3 vW; in vec3 vN; in vec4 vCol; in vec4 vMat; void main(){}`;
const SCREEN_VS = `#version 300 es
layout(location=0) in vec2 aPos; out vec2 vUV;
void main(){ vUV = aPos*.5 + .5; gl_Position = vec4(aPos, 1., 1.); }`;
const SKY_FS = `#version 300 es
precision highp float; in vec2 vUV; out vec4 o;
uniform vec3 uFwd, uRight, uUp, uSun, uSunCol, uZen, uHor, uGnd; uniform float uDisc, uStars, uClouds, uTime;
${NOISE}
void main(){
  vec2 q = vUV*2. - 1.;
  vec3 d = normalize(uFwd + uRight*q.x + uUp*q.y); float h = d.y;
  vec3 col = mix(uHor, uZen, pow(clamp(h, 0., 1.), .5));
  float sd = max(dot(d, uSun), 0.);
  if (uClouds > 0. && h > 0.) {
    vec2 p = d.xz/(h + .14)*1.3 + uTime*.006*vec2(1., .35);
    float n = noise(p)*.55 + noise(p*2.1)*.3 + noise(p*4.7)*.15;
    float c = smoothstep(1. - uClouds, 1.15 - uClouds*.4, n)*smoothstep(0., .18, h);
    col = mix(col, mix(uHor, uSunCol, .55)*(.75 + .5*pow(sd, 6.)), c*.85);
  }
  if (uStars > 0.) {
    vec3 g = floor(d*420.); float s = hash(g.xy + g.z*17.3);
    col += step(.9965, s)*uStars*smoothstep(.02, .3, h)*(.6 + .4*sin(uTime*2. + s*900.));
  }
  col += uSunCol*uDisc*(smoothstep(.9993, .9997, sd)*5. + pow(sd, 40.)*.3 + pow(sd, 5.)*.1);
  col = mix(col, uGnd, smoothstep(.0, -.06, h));
  o = vec4(col, 1.);
}`;
const SPRITE_VS = `#version 300 es
layout(location=0) in vec2 aCorner; layout(location=1) in vec3 iA; layout(location=2) in vec4 iB; layout(location=3) in vec4 iCol; layout(location=4) in float iKind;
uniform mat4 uView, uProj; out vec2 vP; out float vH; out vec4 vCol; out float vKind;
void main(){
  vec3 a = (uView*vec4(iA, 1.)).xyz, b = (uView*vec4(iB.xyz, 1.)).xyz;
  vec2 d = b.xy - a.xy; float l = length(d), w = iB.w;
  vec2 dir = l > 1e-4 ? d/l : vec2(1., 0.), side = vec2(-dir.y, dir.x);
  vec3 c = mix(a, b, aCorner.x*.5 + .5);
  c.xy += dir*aCorner.x*w + side*aCorner.y*w;
  vH = l/(2.*w); vP = vec2(aCorner.x*(vH + 1.), aCorner.y); vCol = iCol; vKind = iKind;
  gl_Position = uProj*vec4(c, 1.);
}`;
const SPRITE_FS = `#version 300 es
precision highp float; in vec2 vP; in float vH; in vec4 vCol; in float vKind; out vec4 o;
void main(){
  float d = length(vec2(max(abs(vP.x) - vH, 0.), vP.y)), a = max(1. - d, 0.);
  a = vKind > .5 ? smoothstep(0., .7, a) : a*a*(1. + 2.*a*a);
  a *= vCol.a;
  o = vec4(vCol.rgb*a, vKind*a);
}`;
const DOWN_FS = `#version 300 es
precision highp float; in vec2 vUV; out vec4 o; uniform sampler2D uTex; uniform vec2 uStep; uniform float uCut;
void main(){
  vec3 c = (texture(uTex, vUV + uStep*vec2(-1, -1)).rgb + texture(uTex, vUV + uStep*vec2(1, -1)).rgb
          + texture(uTex, vUV + uStep*vec2(-1, 1)).rgb + texture(uTex, vUV + uStep*vec2(1, 1)).rgb)*.25;
  if (uCut > 0.) { float l = max(c.r, max(c.g, c.b)); c *= max(l - uCut, 0.)/max(l, 1e-4); c = min(c, vec3(12.)); }
  o = vec4(c, 1.);
}`;
const FINAL_FS = `#version 300 es
precision highp float; in vec2 vUV; out vec4 o; uniform sampler2D uTex, uBloom; uniform float uBloomK, uExposure, uVignette, uGain;
${NOISE}
void main(){
  vec3 c = texture(uTex, vUV).rgb*uGain + texture(uBloom, vUV).rgb*uBloomK*uGain;
  c *= uExposure;
  c = clamp((c*(2.51*c + .03))/(c*(2.43*c + .59) + .14), 0., 1.);
  c = pow(c, vec3(1./2.2));
  vec2 q = vUV - .5; c *= 1. - uVignette*dot(q, q);
  c += (hash(gl_FragCoord.xy) - .5)/255.;
  o = vec4(c, 1.);
}`;

// How much work each level of quality asks of the graphics card.
const LEVELS = [
  { scale: 0.6, samples: 0, shadow: 0, bloom: false },
  { scale: 0.8, samples: 4, shadow: 1024, bloom: true },
  { scale: 1, samples: 4, shadow: 2048, bloom: true },
];
export class Renderer {
  constructor(canvas, quality = 2) {
    this.canvas = canvas;
    this.quality = quality;
    this.time = 0;
    this.ok = false;
    this.tmp = new Float32Array(16); this.lv = new Float32Array(16); this.lp = new Float32Array(16); this.svp = new Float32Array(16);
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.ok = false; });
    canvas.addEventListener('webglcontextrestored', () => this.init());
    this.init();
  }
  init() {
    const gl = (this.gl = this.canvas.getContext('webgl2', { antialias: false, alpha: false, depth: false, stencil: false }));
    if (!gl) return;
    this.hdr = Boolean(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'));
    try {
      this.main = this.program(VS, FS);
      this.depth = this.program(VS, DEPTH_FS);
      this.sky = this.program(SCREEN_VS, SKY_FS);
      this.spr = this.program(SPRITE_VS, SPRITE_FS);
      this.down = this.program(SCREEN_VS, DOWN_FS);
      this.final = this.program(SCREEN_VS, FINAL_FS);
    } catch (error) { console.error(String(error.message || error)); return; }
    this.gpu = new Map();
    this.screen = gl.createVertexArray();
    gl.bindVertexArray(this.screen);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    this.spriteVao = gl.createVertexArray();
    gl.bindVertexArray(this.spriteVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    this.spriteBuf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, this.spriteBuf);
    [[1, 3, 0], [2, 4, 3], [3, 4, 7], [4, 1, 11]].forEach(([at, size, off]) => {
      gl.enableVertexAttribArray(at);
      gl.vertexAttribPointer(at, size, gl.FLOAT, false, SPRITE * 4, off * 4);
      gl.vertexAttribDivisor(at, 1);
    });
    gl.bindVertexArray(null);
    this.built = [];
    this.setQuality(this.quality);
    this.ok = true;
  }
  program(vs, fs) {
    const gl = this.gl, p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error('games shader: ' + gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error('games shader: ' + gl.getProgramInfoLog(p));
    const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) || 0;
    for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name.replace(/\[0\]$/, ''); u[name] = gl.getUniformLocation(p, name); }
    return { p, u };
  }
  target(w, h, { depth = false, samples = 0, float = this.hdr } = {}) {
    const gl = this.gl, fbo = gl.createFramebuffer(), tex = gl.createTexture(), kept = [fbo, tex];
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texStorage2D(gl.TEXTURE_2D, 1, float ? gl.RGBA16F : gl.RGBA8, w, h);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    let draw = fbo;
    if (depth) {
      // The picture is drawn here, with smooth edges if the card can, and
      // then copied flat into `tex` for the glow and the last pass.
      if (samples) { draw = gl.createFramebuffer(); kept.push(draw); gl.bindFramebuffer(gl.FRAMEBUFFER, draw); }
      const make = (format, at) => {
        const rb = gl.createRenderbuffer();
        kept.push(rb);
        gl.bindRenderbuffer(gl.RENDERBUFFER, rb);
        if (samples) gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, format, w, h);
        else gl.renderbufferStorage(gl.RENDERBUFFER, format, w, h);
        gl.framebufferRenderbuffer(gl.FRAMEBUFFER, at, gl.RENDERBUFFER, rb);
      };
      if (samples) make(float ? gl.RGBA16F : gl.RGBA8, gl.COLOR_ATTACHMENT0);
      make(gl.DEPTH_COMPONENT24, gl.DEPTH_ATTACHMENT);
    }
    const good = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE || gl.isContextLost();
    const t = { fbo, draw, tex, w, h, samples, good };
    this.built.push(() => kept.forEach(k => (k instanceof WebGLTexture ? gl.deleteTexture(k) : k instanceof WebGLFramebuffer ? gl.deleteFramebuffer(k) : gl.deleteRenderbuffer(k))));
    return t;
  }
  setQuality(q) {
    const gl = this.gl;
    if (!gl) return;
    this.quality = q = Math.max(0, Math.min(2, q));
    const L = (this.level = LEVELS[q]), w = Math.round(VW * L.scale), h = Math.round(VH * L.scale);
    for (const free of this.built) free();
    this.built = [];
    this.canvas.width = w;
    this.canvas.height = h;
    // The card says how smooth an edge it can draw in this kind of picture.
    const most = this.hdr ? Math.max(0, ...(gl.getInternalformatParameter(gl.RENDERBUFFER, gl.RGBA16F, gl.SAMPLES) || [0])) : 4;
    this.scene = this.target(w, h, { depth: true, samples: Math.min(L.samples, most) });
    if (!this.scene.good) this.scene = this.target(w, h, { depth: true, samples: 0 });
    if (!this.scene.good) { this.hdr = false; this.scene = this.target(w, h, { depth: true, samples: 0 }); }
    this.mips = [];
    if (L.bloom) for (let i = 1; i <= 4; i++) this.mips.push(this.target(Math.max(2, w >> i), Math.max(2, h >> i)));
    this.shadow = null;
    if (L.shadow) {
      const tex = gl.createTexture(), fbo = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, L.shadow, L.shadow);
      for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, tex, 0);
      gl.drawBuffers([gl.NONE]);
      gl.readBuffer(gl.NONE);
      this.shadow = { tex, fbo, size: L.shadow };
      this.built.push(() => { gl.deleteTexture(tex); gl.deleteFramebuffer(fbo); });
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  // A shape's corners, sent to the card the first time it is drawn.
  shape(mesh) {
    let m = this.gpu.get(mesh.id);
    if (m) return m;
    // A built shape comes with its rows already side by side (`packed`).
    const gl = this.gl, data = mesh.packed || new Float32Array(mesh.n * 10), { pos, nrm, col } = mesh;
    if (!mesh.packed) for (let i = 0, o = 0; i < mesh.n; i++, o += 10) {
      data[o] = pos[i * 3]; data[o + 1] = pos[i * 3 + 1]; data[o + 2] = pos[i * 3 + 2];
      data[o + 3] = nrm[i * 3]; data[o + 4] = nrm[i * 3 + 1]; data[o + 5] = nrm[i * 3 + 2];
      if (col) { data[o + 6] = col[i * 4]; data[o + 7] = col[i * 4 + 1]; data[o + 8] = col[i * 4 + 2]; data[o + 9] = col[i * 4 + 3]; }
      else data[o + 6] = data[o + 7] = data[o + 8] = 1;
    }
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const corners = gl.createBuffer(), order = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corners);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    [[0, 3, 0], [1, 3, 3], [2, 4, 6]].forEach(([at, size, off]) => { gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, size, gl.FLOAT, false, 40, off * 4); });
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, order);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.idx, gl.STATIC_DRAW);
    const inst = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, inst);
    for (let k = 0; k < 5; k++) { gl.enableVertexAttribArray(3 + k); gl.vertexAttribPointer(3 + k, 4, gl.FLOAT, false, INST * 4, k * 16); gl.vertexAttribDivisor(3 + k, 1); }
    gl.bindVertexArray(null);
    this.gpu.set(mesh.id, (m = { vao, inst, buffers: [corners, order, inst], count: mesh.idx.length, type: mesh.idx instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT }));
    return m;
  }
  drawAll(scene, which) {
    const gl = this.gl;
    for (const l of scene.lists.values()) {
      const b = l[which];
      if (!b.n) continue;
      const m = this.shape(l.mesh);
      gl.bindVertexArray(m.vao);
      // The solid shapes are sent once and drawn twice: for the shadow, then for the eye.
      if (!(which === 'solid' && l.sent)) {
        gl.bindBuffer(gl.ARRAY_BUFFER, m.inst);
        gl.bufferData(gl.ARRAY_BUFFER, b.a.subarray(0, b.n * INST), gl.DYNAMIC_DRAW);
        l.sent = which === 'solid';
      }
      gl.drawElementsInstanced(gl.TRIANGLES, m.count, m.type, 0, b.n);
    }
  }
  render(scene, dt = 0) {
    const gl = this.gl;
    if (!this.ok || !gl || gl.isContextLost()) return;
    this.time += dt;
    const e = scene.env, L = this.level, S = this.scene, sun = rgb(e.sunColor), sky = e.sky.map(rgb);
    for (const l of scene.lists.values()) l.sent = false;
    // Shapes the game is done with are given back to the card.
    for (const id of scene.dropped.splice(0)) {
      const m = this.gpu.get(id);
      if (!m) continue;
      gl.deleteVertexArray(m.vao);
      m.buffers.forEach(b => gl.deleteBuffer(b));
      this.gpu.delete(id);
    }
    gl.disable(gl.BLEND);
    gl.disable(gl.CULL_FACE);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.depthMask(true);

    // 1. What the sun can see, for the shadows.
    const shadowOn = Boolean(this.shadow && e.shadow);
    if (shadowOn) {
      const { x = 0, y = 0, z = 0, r = 20 } = e.shadow, c = [x, y, z];
      lookAt(this.lv, add(c, mulS(e.sun, r * 3)), c, Math.abs(e.sun[1]) > 0.95 ? [0, 0, 1] : UP);
      ortho(this.lp, r, 0.1, r * 6);
      mul4(this.svp, this.lp, this.lv);
      gl.bindFramebuffer(gl.FRAMEBUFFER, this.shadow.fbo);
      gl.viewport(0, 0, this.shadow.size, this.shadow.size);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(2, 4);
      gl.useProgram(this.depth.p);
      gl.uniformMatrix4fv(this.depth.u.uVP, false, this.svp);
      this.drawAll(scene, 'solid');
      gl.disable(gl.POLYGON_OFFSET_FILL);
    }

    // 2. The sky, then the world.
    gl.bindFramebuffer(gl.FRAMEBUFFER, S.draw);
    gl.viewport(0, 0, S.w, S.h);
    gl.clear(gl.DEPTH_BUFFER_BIT);
    const vp = this.tmp, proj = this.lp;
    vp.set(scene.vp);
    proj.set(scene.proj);
    if (e.jitter) for (const m of [vp, proj]) for (let c = 0; c < 4; c++) { m[c * 4] += (m[c * 4 + 3] * e.jitter[0] * 2) / VW; m[c * 4 + 1] += (m[c * 4 + 3] * e.jitter[1] * 2) / VH; }
    const tan = Math.tan((e.fov * Math.PI) / 360), [ax, ay, az] = scene.axes;
    gl.depthMask(false);
    gl.disable(gl.DEPTH_TEST);
    gl.useProgram(this.sky.p);
    let u = this.sky.u;
    gl.uniform3fv(u.uFwd, mulS(az, -1));
    gl.uniform3fv(u.uRight, mulS(ax, (tan * VW) / VH));
    gl.uniform3fv(u.uUp, mulS(ay, tan));
    gl.uniform3fv(u.uSun, e.sun);
    gl.uniform3fv(u.uSunCol, mulS(sun, e.sunPower));
    gl.uniform3fv(u.uZen, sky[0]); gl.uniform3fv(u.uHor, sky[1]); gl.uniform3fv(u.uGnd, sky[2]);
    gl.uniform1f(u.uDisc, e.sunDisc); gl.uniform1f(u.uStars, e.stars); gl.uniform1f(u.uClouds, e.clouds); gl.uniform1f(u.uTime, this.time);
    gl.bindVertexArray(this.screen);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.enable(gl.DEPTH_TEST);
    gl.depthMask(true);

    gl.useProgram(this.main.p);
    u = this.main.u;
    gl.uniformMatrix4fv(u.uVP, false, vp);
    gl.uniformMatrix4fv(u.uShadowVP, false, this.svp);
    gl.uniform3fv(u.uEye, e.eye);
    gl.uniform3fv(u.uSun, e.sun);
    gl.uniform3fv(u.uSunCol, mulS(sun, e.sunPower));
    gl.uniform3fv(u.uSkyCol, mulS(rgb(e.skyLight || blend(e.sky[0], e.sky[1], 0.6)), e.ambient));
    gl.uniform3fv(u.uGroundCol, mulS(rgb(e.groundLight || shade(e.sky[2], 0.6)), e.ambient));
    gl.uniform3fv(u.uFogCol, rgb(e.fogColor || e.sky[1]));
    gl.uniform1f(u.uFog, e.fog);
    gl.uniform1f(u.uTime, this.time);
    gl.uniform1f(u.uShadowOn, shadowOn ? 1 : 0);
    gl.uniform1f(u.uTexel, shadowOn ? 0.75 / this.shadow.size : 0);
    const lp = new Float32Array(16), lc = new Float32Array(12);
    scene.lights.forEach((l, i) => { lp.set([l.x, l.y, l.z, l.reach], i * 4); lc.set(l.c, i * 3); });
    for (let i = scene.lights.length; i < 4; i++) lp[i * 4 + 3] = 1;
    gl.uniform4fv(u.uLP, lp);
    gl.uniform3fv(u.uLC, lc);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, shadowOn ? this.shadow.tex : null);
    gl.uniform1i(u.uShadow, 0);
    this.drawAll(scene, 'solid');
    // See-through shapes, then light with no body.
    gl.enable(gl.BLEND);
    gl.depthMask(false);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    this.drawAll(scene, 'soft');
    if (scene.sprites.n) {
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(this.spr.p);
      gl.uniformMatrix4fv(this.spr.u.uView, false, scene.view);
      gl.uniformMatrix4fv(this.spr.u.uProj, false, proj);
      gl.bindVertexArray(this.spriteVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.spriteBuf);
      gl.bufferData(gl.ARRAY_BUFFER, scene.sprites.a.subarray(0, scene.sprites.n * SPRITE), gl.DYNAMIC_DRAW);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, scene.sprites.n);
    }
    gl.disable(gl.BLEND);
    gl.depthMask(true);
    gl.disable(gl.DEPTH_TEST);
    if (S.draw !== S.fbo) {
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, S.draw);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, S.fbo);
      gl.blitFramebuffer(0, 0, S.w, S.h, 0, 0, S.w, S.h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    }

    // 3. The glow round bright things: the picture made small and soft.
    gl.bindVertexArray(this.screen);
    gl.activeTexture(gl.TEXTURE0);
    const gain = this.hdr ? 1 : 1;
    if (this.mips.length && e.bloom > 0) {
      gl.useProgram(this.down.p);
      gl.uniform1i(this.down.u.uTex, 0);
      let from = S;
      this.mips.forEach((to, i) => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, to.fbo);
        gl.viewport(0, 0, to.w, to.h);
        gl.bindTexture(gl.TEXTURE_2D, from.tex);
        gl.uniform2f(this.down.u.uStep, 0.5 / to.w, 0.5 / to.h);
        gl.uniform1f(this.down.u.uCut, i === 0 ? (this.hdr ? 1.05 : 0.8) : 0);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        from = to;
      });
      // Back up the sizes, each small one added to the next one up.
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.uniform1f(this.down.u.uCut, 0);
      for (let i = this.mips.length - 1; i > 0; i--) {
        const to = this.mips[i - 1];
        gl.bindFramebuffer(gl.FRAMEBUFFER, to.fbo);
        gl.viewport(0, 0, to.w, to.h);
        gl.bindTexture(gl.TEXTURE_2D, this.mips[i].tex);
        gl.uniform2f(this.down.u.uStep, 0.5 / this.mips[i].w, 0.5 / this.mips[i].h);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      }
      gl.disable(gl.BLEND);
    }

    // 4. To the screen: the light pressed into what a TV can show.
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.useProgram(this.final.p);
    u = this.final.u;
    gl.bindTexture(gl.TEXTURE_2D, S.tex);
    gl.uniform1i(u.uTex, 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.mips.length ? this.mips[0].tex : S.tex);
    gl.uniform1i(u.uBloom, 1);
    gl.uniform1f(u.uBloomK, this.mips.length && e.bloom > 0 ? e.bloom * 0.25 : 0);
    gl.uniform1f(u.uExposure, e.exposure);
    gl.uniform1f(u.uVignette, e.vignette);
    gl.uniform1f(u.uGain, gain);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindVertexArray(null);
  }
  // How many different colours a grid of points on the picture holds. It
  // must be asked in the same moment the picture was painted.
  tones() {
    const gl = this.gl, seen = new Set(), px = new Uint8Array(4);
    if (!this.ok) return 0;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    for (let y = 1; y < 9; y++) for (let x = 1; x < 16; x++) {
      gl.readPixels(Math.floor((x / 16) * this.canvas.width), Math.floor((y / 9) * this.canvas.height), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
      seen.add(px[0] + ',' + px[1] + ',' + px[2]);
    }
    return seen.size;
  }
}
