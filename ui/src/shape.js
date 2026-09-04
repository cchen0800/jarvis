/* --- his hand, in three dimensions ----------------------------------------
   Chris, 2026-09-02: "make it so that jarvis can animate & generate 3d
   shapes like in auto cad. I want cool stuff like the animations they have
   at raves, i want it to blend into the background as well so no outline,
   just put it on top of the black like the rest of the screen."

   Chris, 2026-09-03: "how can we make the doodling so much more impressive".
   The answer was light, not more shapes: the Canvas 2D wireframe with one
   faint glow stroke became this, three.js with a bloom pass and a feedback
   buffer for trails. Bloom is what makes a line read as light rather than
   paint; trails are what make a turning shape read as motion rather than a
   sequence of stills.

   The server hands over a list of objects and nothing else (homectl/shape.py):
   names, sizes, colours, which way each one turns. Everything that makes it
   look like anything is here: the geometry of every solid, the camera, the
   glow, the beat, the way a shape draws itself on edge by edge.

   Blending is additive everywhere, so nothing is depth-sorted: a far edge
   and a near edge add up the same in either order. The canvas is
   transparent, and the last pass writes alpha = the brightest channel, so
   pure black is see-through and the deck shows under the picture. */

import * as THREE from 'three'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js'
import { CopyShader } from 'three/addons/shaders/CopyShader.js'

const INK = {
  cyan: [25, 240, 255], magenta: [255, 43, 214], violet: [138, 92, 255],
  lime: [141, 255, 58], amber: [255, 176, 32], red: [255, 59, 78],
  blue: [47, 123, 255], white: [244, 247, 255],
}
const REDUCE = !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

const BPM = 124            // the beat everything pulses to
const ARRIVE_S = 1.6       // a shape draws itself on over this
const STAGGER_S = 0.45     // objects arrive one after another
const FADE_S = 0.7
const CAM_D = 4            // camera distance, in unit radii
const CAM_PITCH = 0.32     // looking a little down: the CAD three-quarter view
const CAM_YAW_RATE = 0.06  // the room's own slow orbit, rad/s
const CAM_BREATHE = 0.05   // the dolly drifts in and out by this much
const LAT_U = 36, LAT_V = 18   // one lattice size for every round thing, so
                               // any two of them can morph into each other
const TARGET_ROWS = 1080   // render at about this many device rows: a GL
                           // line is one pixel wide, so a 4K buffer is
                           // hairlines, and it costs four times the fill
const BLOOM = { strength: 0.9, radius: 0.55, threshold: 0.0 }
const DENSE = 500            // edges; a lattice with more than this dims itself,
                           // or two thousand additive strokes and the bloom
                           // on top of them wash out to a white blob
const TRAIL = 0.86         // how much of the last frame survives into this one
// A city is drawn crisp, not glowing: Chris, 2026-09-03, "the city should
// not be glowing like that. It should allow me to see the details inside of
// it." So with a city up the bloom only catches the brightest points (the
// windows, the traffic), the lines run thinner, and the trail is nearly off.
const CITY_BLOOM = { strength: 0.35, threshold: 0.55 }
const CITY_TRAIL = 0.15
const CITY_LINE = 0.55     // the towers' ink, as a fraction of the usual
const TRAIL_DENSE = 0.4    // ...when a lattice is up. A sphere's 1300 edges
                           // sweep every pixel inside it every few frames, and
                           // at 0.86 the trail filled it in as a solid disc

// Every colour value passes through untouched: the ink table is the ink.
THREE.ColorManagement.enabled = false

/* The arrival easing: a sigmoid that sits at both ends, so a shape lands
   rather than stopping. */
const sig = (x) => 1 / (1 + Math.exp(-x))
const ERR = sig(-5)
const smooth = (t) =>
  Math.min(Math.max((sig(10 * (t - 0.5)) - ERR) / (1 - 2 * ERR), 0), 1)
const clamp01 = (x) => Math.min(1, Math.max(0, x))

let live = null
export function shapesAreUp() { return !!live }

/* The page hears about the drawing (main.jsx): `up` and `place`, so the
   deck can dim under a centred one (Chris, 2026-09-03: "dim the deck when
   it's centered"), and `glow`, one hex colour of the ink, so the light
   behind the TV can wear it the way it wears a photo's colour ("coordinate
   the lights sometimes with the visual"). The glow module keeps its own
   rules: the setting, a light Chris set himself, a light that is off. A
   rainbow drawing re-sends its hue every RAINBOW_S, no faster: every send
   is a cloud call to a bulb. */
const RAINBOW_S = 8
function glowOf(s, t) {
  const o = s.things[0]?.o
  if (!o) return null
  if (o.rainbow) return new THREE.Color().setHSL(((t * 50) % 360) / 360, 1, 0.55).getHexString()
  const [r, g, b] = INK[o.color] || INK.cyan
  return new THREE.Color(r / 255, g / 255, b / 255).getHexString()
}
function tell(s, up, t = 0) {
  document.body.classList.toggle('shapes-center', up && s.place === 'center')
  window.dispatchEvent(new CustomEvent('shapes', {
    detail: { up, place: s.place, glow: up ? glowOf(s, t) : null } }))
}

/* For the lab: paint `n` frames back to back and wait for the GPU after each,
   so the number is what a frame really costs on this machine. */
export function benchShapes(n = 60) {
  if (!live) return null
  const gl = live.renderer.getContext()
  const t0 = performance.now()
  for (let i = 0; i < n; i++) { paint(live, 3 + i / 60); gl.finish() }
  return { ms: +((performance.now() - t0) / n).toFixed(2), rows: live.canvas.height }
}

/* --- a seeded random, so a cloud of particles is the same cloud on every
   frame and on every poll while the drawing is up ---------------------- */
function seeded(seed) {
  let s = (Math.floor(seed * 7919) + 1) >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

/* --- geometry -----------------------------------------------------------
   Every builder returns { v, e, f, pts } : vertices [x,y,z] (null for a gap),
   edges [i,j], faces [i,j,k,...], and pts when the vertices are drawn as
   points rather than joined. Everything is normalised to fit a unit sphere,
   so the model's `size` means the same thing for a cube and a knot. */

function normalise(g) {
  const live = g.v.filter(Boolean)
  if (!live.length) return g
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity]
  for (const p of live) for (let k = 0; k < 3; k++) {
    lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k])
  }
  const c = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2]
  let r = 0
  for (const p of live) {
    p[0] -= c[0]; p[1] -= c[1]; p[2] -= c[2]
    r = Math.max(r, Math.hypot(p[0], p[1], p[2]))
  }
  if (r > 0) for (const p of live) { p[0] /= r; p[1] /= r; p[2] /= r }
  return g
}

function lattice(U, V, fn, wrapU) {
  const cols = wrapU ? U : U + 1
  const v = [], e = [], f = []
  for (let j = 0; j <= V; j++) for (let i = 0; i < cols; i++) v.push(fn(i / U, j / V))
  const at = (i, j) => j * cols + (wrapU ? i % U : i)
  for (let j = 0; j <= V; j++) for (let i = 0; i < cols; i++) {
    const a = at(i, j)
    if (!v[a]) continue
    if (i + 1 < cols || wrapU) { const b = at(i + 1, j); if (v[b]) e.push([a, b]) }
    if (j + 1 <= V) { const b = at(i, j + 1); if (v[b]) e.push([a, b]) }
    if (j + 1 <= V && (i + 1 < cols || wrapU)) {
      const q = [a, at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)]
      if (q.every((k) => v[k])) f.push(q)
    }
  }
  return { v, e, f }
}

const TAU = Math.PI * 2

function roundThing(o) {
  const kind = o.kind
  const tube = (o.tube || 0.35) * 1.5
  const h = o.height || 1.6
  const fn = {
    sphere: (u, v) => {
      const th = u * TAU, ph = v * Math.PI
      return [Math.sin(ph) * Math.cos(th), Math.cos(ph), Math.sin(ph) * Math.sin(th)]
    },
    torus: (u, v) => {
      const th = u * TAU, ph = v * TAU
      return [(1 + tube * Math.cos(ph)) * Math.cos(th), tube * Math.sin(ph),
              (1 + tube * Math.cos(ph)) * Math.sin(th)]
    },
    cylinder: (u, v) => {
      const th = u * TAU
      return [Math.cos(th), (v - 0.5) * h, Math.sin(th)]
    },
    cone: (u, v) => {
      const th = u * TAU
      return [(1 - v) * Math.cos(th), (v - 0.5) * h, (1 - v) * Math.sin(th)]
    },
  }[kind]
  return normalise(lattice(LAT_U, LAT_V, fn, true))
}

function surface(o) {
  const rows = o.heights || []
  const n = rows.length
  const [x0, x1] = o.x || [-3, 3], [y0, y1] = o.y || [-3, 3]
  const g = lattice(n - 1, n - 1, (u, v) => {
    const z = rows[Math.round(v * (n - 1))]?.[Math.round(u * (n - 1))]
    if (z === null || z === undefined) return null
    return [x0 + (x1 - x0) * u, z, y0 + (y1 - y0) * v]
  }, false)
  // A surface is read like a landscape: wider than it is tall. Squash the
  // heights when a pole makes them huge, so a spike does not become the
  // whole picture.
  const ys = g.v.filter(Boolean).map((p) => p[1])
  const span = Math.max(...ys) - Math.min(...ys) || 1
  const wide = Math.max(x1 - x0, y1 - y0)
  if (span > wide * 0.8) for (const p of g.v) if (p) p[1] *= (wide * 0.8) / span
  return normalise(g)
}

/* Regular solids: a vertex list, and edges are the closest pairs. Faces are
   the triangles of the edge graph for the three whose faces are triangles;
   the cube's are written out; the dodecahedron is built as the dual of the
   icosahedron, which is the only honest way to type one. */
function nearestEdges(v) {
  let min = Infinity
  for (let i = 0; i < v.length; i++) for (let j = i + 1; j < v.length; j++) {
    min = Math.min(min, Math.hypot(v[i][0] - v[j][0], v[i][1] - v[j][1], v[i][2] - v[j][2]))
  }
  const e = []
  for (let i = 0; i < v.length; i++) for (let j = i + 1; j < v.length; j++) {
    const d = Math.hypot(v[i][0] - v[j][0], v[i][1] - v[j][1], v[i][2] - v[j][2])
    if (Math.abs(d - min) < min * 1e-3) e.push([i, j])
  }
  return e
}

function triangles(v, e) {
  const adj = v.map(() => new Set())
  for (const [a, b] of e) { adj[a].add(b); adj[b].add(a) }
  const f = []
  for (let i = 0; i < v.length; i++) for (const j of adj[i]) if (j > i) {
    for (const k of adj[j]) if (k > j && adj[i].has(k)) f.push([i, j, k])
  }
  return f
}

const PHI = (1 + Math.sqrt(5)) / 2

function icosaVerts() {
  const v = []
  for (const a of [-1, 1]) for (const b of [-PHI, PHI]) {
    v.push([0, a, b]); v.push([a, b, 0]); v.push([b, 0, a])
  }
  return v
}

function solid(kind) {
  let v, e, f
  if (kind === 'tetrahedron') {
    v = [[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]]
  } else if (kind === 'cube') {
    v = []
    for (const x of [-1, 1]) for (const y of [-1, 1]) for (const z of [-1, 1]) v.push([x, y, z])
    f = [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
  } else if (kind === 'octahedron') {
    v = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]]
  } else if (kind === 'dodecahedron') {
    const iv = icosaVerts()
    const tri = triangles(iv, nearestEdges(iv))
    v = tri.map(([a, b, c]) => [0, 1, 2].map((k) => (iv[a][k] + iv[b][k] + iv[c][k]) / 3))
    f = iv.map((p, vi) => {
      const around = tri.map((t, ti) => t.includes(vi) ? ti : -1).filter((ti) => ti >= 0)
      const n = Math.hypot(...p)
      const nn = p.map((q) => q / n)
      const any = Math.abs(nn[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0]
      const b1 = cross(nn, any), b2 = cross(nn, b1)
      const ang = (ti) => {
        const d = [0, 1, 2].map((k) => v[ti][k] - p[k])
        return Math.atan2(dot(d, b2), dot(d, b1))
      }
      return around.sort((a, b) => ang(a) - ang(b))
    })
  } else {
    v = icosaVerts()
  }
  e = nearestEdges(v)
  if (!f) f = triangles(v, e)
  return normalise({ v, e, f })
}

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]

function polyline(points, closed = false) {
  const v = points.map((p) => (p && p.length === 3 ? [p[0], p[1], p[2]] : null))
  const e = []
  for (let i = 0; i + 1 < v.length; i++) if (v[i] && v[i + 1]) e.push([i, i + 1])
  if (closed && v.length > 2 && v[0] && v[v.length - 1]) e.push([v.length - 1, 0])
  return normalise({ v, e, f: [] })
}

function helix(o) {
  const turns = o.turns || 5
  const n = turns * 32
  const pts = []
  for (let i = 0; i <= n; i++) {
    const t = (i / n) * turns * TAU
    pts.push([Math.cos(t), (i / n - 0.5) * 2.2, Math.sin(t)])
  }
  return polyline(pts)
}

function knot(o) {
  const p = o.p || 2, q = o.q || 3
  const n = 400
  const pts = []
  for (let i = 0; i < n; i++) {
    const t = (i / n) * TAU
    const r = Math.cos(q * t) + 2
    pts.push([r * Math.cos(p * t), -Math.sin(q * t), r * Math.sin(p * t)])
  }
  return polyline(pts, true)
}

function grid(o) {
  const n = o.n || 12
  const v = [], e = []
  for (let i = 0; i <= n; i++) {
    const s = -1 + (2 * i) / n
    v.push([s, 0, -1], [s, 0, 1], [-1, 0, s], [1, 0, s])
    const k = i * 4
    e.push([k, k + 1], [k + 2, k + 3])
  }
  return { v, e, f: [] }      // not normalised: a floor is a floor
}

function particles(o, seed) {
  const rnd = seeded(seed)
  const count = o.count || 400
  const v = []
  for (let i = 0; i < count; i++) {
    if (o.form === 'ring') {
      const a = rnd() * TAU, r = 1 + (rnd() - 0.5) * 0.16
      v.push([r * Math.cos(a), (rnd() - 0.5) * 0.1, r * Math.sin(a)])
    } else if (o.form === 'cube') {
      v.push([rnd() * 2 - 1, rnd() * 2 - 1, rnd() * 2 - 1])
    } else if (o.form === 'spiral') {
      const arm = Math.floor(rnd() * 3), r = Math.pow(rnd(), 0.7)
      const a = (arm * TAU) / 3 + r * 4 + (rnd() - 0.5) * 0.6
      v.push([r * Math.cos(a), (rnd() - 0.5) * 0.14 * (1 - r), r * Math.sin(a)])
    } else {
      // a fibonacci sphere, a little fuzzy
      const y = 1 - (2 * (i + 0.5)) / count
      const rad = Math.sqrt(1 - y * y) * (0.86 + rnd() * 0.14)
      const a = i * 2.399963
      v.push([rad * Math.cos(a), y * (0.86 + rnd() * 0.14), rad * Math.sin(a)])
    }
  }
  return { v, e: [], f: [], pts: true }
}

function build(o, index) {
  switch (o.kind) {
    case 'sphere': case 'torus': case 'cylinder': case 'cone': return roundThing(o)
    case 'surface': return surface(o)
    case 'cube': case 'tetrahedron': case 'octahedron': case 'icosahedron': case 'dodecahedron':
      return solid(o.kind)
    case 'helix': return helix(o)
    case 'knot': return knot(o)
    case 'curve': return polyline(o.points || [])
    case 'grid': return grid(o)
    case 'particles': return particles(o, index + 1)
    case 'morph': {
      const a = roundThing(o.from || { kind: 'sphere' })
      const b = roundThing(o.to || { kind: 'torus' })
      return { v: a.v.map((p) => [...p]), e: a.e, f: a.f, morph: [a.v, b.v] }
    }
    default: return null
  }
}

/* --- the ink: one shader for lines and points ----------------------------
   Near bright, far dim: the one cue that makes a wireframe read as a solid
   rather than a tangle. `uNear` and `uSpan` say where "near" starts and how
   far it takes to fade; the tunnel, which the camera is inside of, sets its
   own. Colour is a flat ink or a hue that walks along the object (aIdx) and
   round the clock (uHue). Points are soft discs that twinkle. */

const INK_VS = /* glsl */`
  uniform float uNear, uSpan, uCamD, uPointSize, uRatio;
  attribute float aIdx;
  varying float vDepth, vIdx;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    float z = -mv.z;
    vDepth = clamp(1.0 - (z - uNear) / uSpan, 0.0, 1.0);
    vIdx = aIdx;
    gl_Position = projectionMatrix * mv;
    // A point right by the eye is a disc, not a blob: cap the growth.
    gl_PointSize = uPointSize * uRatio * min(3.0, uCamD / max(z, 0.2)) * (0.7 + 0.6 * vDepth);
  }`

const INK_FS = /* glsl */`
  uniform vec3 uColor;
  uniform float uAlive, uRainbow, uHue, uTime, uPoint, uCount, uGain;
  varying float vDepth, vIdx;
  vec3 hue2rgb(float h) {
    vec3 k = mod(vec3(h * 6.0) + vec3(0.0, 4.0, 2.0), 6.0);
    return 1.0 - clamp(min(k, 4.0 - k), 0.0, 1.0) * 0.72;   // 100% sat, 64% light
  }
  void main() {
    float a = (0.35 + 0.65 * vDepth) * uAlive;
    vec3 col = uColor;
    if (uRainbow > 0.5) col = hue2rgb(fract(uHue + vIdx / max(uCount, 1.0) * 0.55));
    if (uPoint > 0.5) {
      float r = length(gl_PointCoord - 0.5) * 2.0;
      if (r > 1.0) discard;
      a *= smoothstep(1.0, 0.25, r) * (0.55 + 0.45 * sin(uTime * 3.0 + vIdx * 1.7));
    }
    gl_FragColor = vec4(col * a * uGain, a);
  }`

function inkMaterial(o, index, opts = {}) {
  const [r, g, b] = INK[o.color] || INK.cyan
  return new THREE.ShaderMaterial({
    vertexShader: INK_VS, fragmentShader: INK_FS,
    uniforms: {
      uColor: { value: new THREE.Color(r / 255, g / 255, b / 255) },
      uAlive: { value: 0 }, uRainbow: { value: o.rainbow ? 1 : 0 },
      uHue: { value: (index * 70) / 360 }, uTime: { value: 0 },
      uPoint: { value: opts.point ? 1 : 0 }, uCount: { value: opts.count || 1 },
      uGain: { value: opts.gain ?? 1 },
      uNear: { value: opts.near ?? CAM_D - 1 }, uSpan: { value: opts.span ?? 2 / 0.7 },
      uCamD: { value: CAM_D }, uPointSize: { value: 4 }, uRatio: { value: 1 },
    },
    transparent: true, depthTest: false, depthWrite: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation,
    blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor,
  })
}

function faceMaterial(o) {
  const [r, g, b] = INK[o.color] || INK.cyan
  return new THREE.MeshBasicMaterial({
    color: new THREE.Color(r / 255, g / 255, b / 255),
    transparent: true, opacity: 0, side: THREE.DoubleSide,
    depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
  })
}

const hueColor = (h) => new THREE.Color().setHSL(h % 1, 1, 0.64)

/* One object on the stage: a group holding its lines (or points) and faces,
   plus what paint() needs to move it each frame. */
function makeThing(o, index) {
  const g = build(o, index)
  if (!g || !g.v.length) return null
  const n = g.v.length
  const pos = new Float32Array(n * 3), idx = new Float32Array(n)
  for (let i = 0; i < n; i++) {
    const q = g.v[i]
    if (q) { pos[i * 3] = q[0]; pos[i * 3 + 1] = q[1]; pos[i * 3 + 2] = q[2] }
    idx[i] = i
  }
  const position = new THREE.BufferAttribute(pos, 3)
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', position)
  geo.setAttribute('aIdx', new THREE.BufferAttribute(idx, 1))

  const group = new THREE.Group()
  const th = { o, g, group, geo, position, index, mats: [], inks: [] }
  if (g.pts) {
    th.ink = inkMaterial(o, index, { point: true, count: n })
    th.draw = new THREE.Points(geo, th.ink)
    th.total = n
  } else {
    const flat = new Uint32Array(g.e.length * 2)
    g.e.forEach(([a, b], k) => { flat[k * 2] = a; flat[k * 2 + 1] = b })
    geo.setIndex(new THREE.BufferAttribute(flat, 1))
    th.gain = Math.min(1, Math.sqrt(DENSE / Math.max(1, g.e.length)))
    th.ink = inkMaterial(o, index, { count: n, gain: th.gain })
    th.draw = new THREE.LineSegments(geo, th.ink)
    th.total = g.e.length * 2
  }
  geo.setDrawRange(0, 0)
  group.add(th.draw)
  th.mats.push(th.ink)
  th.inks.push(th.ink)

  if (o.faces && g.f.length) {
    const tris = []
    for (const face of g.f) {
      if (face.some((i) => !g.v[i])) continue
      for (let i = 1; i + 1 < face.length; i++) tris.push(face[0], face[i], face[i + 1])
    }
    const fgeo = new THREE.BufferGeometry()
    fgeo.setAttribute('position', position)             // shared: a morph moves both
    fgeo.setIndex(new THREE.BufferAttribute(new Uint32Array(tris), 1))
    th.faceMat = faceMaterial(o)
    th.faces = new THREE.Mesh(fgeo, th.faceMat)
    group.add(th.faces)
    th.mats.push(th.faceMat)
    th.fgeo = fgeo
  }
  return th
}

/* --- the post chain -----------------------------------------------------
   render -> trails -> bloom -> alpha. The trail pass keeps a copy of the last
   frame and lets it decay under the new one, so a turning knot smears into
   light. three.js ships an AfterimagePass, but it cuts the tail off at a
   threshold and the cut shows as a band; this one fades all the way out. */

const TRAIL_FS = /* glsl */`
  uniform sampler2D tOld, tNew; uniform float damp; varying vec2 vUv;
  void main() {
    vec4 o = texture2D(tOld, vUv) * damp;
    vec4 n = texture2D(tNew, vUv);
    gl_FragColor = max(n, o);
  }`

class TrailPass extends Pass {
  constructor(damp) {
    super()
    this.damp = damp
    const opts = { type: THREE.HalfFloatType, depthBuffer: false }
    this.a = new THREE.WebGLRenderTarget(1, 1, opts)
    this.b = new THREE.WebGLRenderTarget(1, 1, opts)
    this.mix = new FullScreenQuad(new THREE.ShaderMaterial({
      uniforms: { tOld: { value: null }, tNew: { value: null }, damp: { value: damp } },
      vertexShader: CopyShader.vertexShader, fragmentShader: TRAIL_FS,
      depthTest: false, depthWrite: false,
    }))
    this.copy = new FullScreenQuad(new THREE.ShaderMaterial({
      uniforms: THREE.UniformsUtils.clone(CopyShader.uniforms),
      vertexShader: CopyShader.vertexShader, fragmentShader: CopyShader.fragmentShader,
      depthTest: false, depthWrite: false,
    }))
  }
  setSize(w, h) { this.a.setSize(w, h); this.b.setSize(w, h) }
  render(renderer, writeBuffer, readBuffer) {
    const u = this.mix.material.uniforms
    u.tOld.value = this.a.texture; u.tNew.value = readBuffer.texture; u.damp.value = this.damp
    renderer.setRenderTarget(this.b)
    this.mix.render(renderer)
    this.copy.material.uniforms.tDiffuse.value = this.b.texture
    renderer.setRenderTarget(this.renderToScreen ? null : writeBuffer)
    this.copy.render(renderer)
    ;[this.a, this.b] = [this.b, this.a]
  }
  dispose() {
    this.a.dispose(); this.b.dispose()
    this.mix.dispose(); this.copy.dispose()
  }
}

/* Black is see-through. The canvas is premultiplied, so alpha = the
   brightest channel makes a bright line opaque and empty space clear, and
   the deck shows through the dark. */
const ALPHA_SHADER = {
  uniforms: { tDiffuse: { value: null }, uBox: { value: new THREE.Vector4(0, 0, 1, 1) },
              uRes: { value: new THREE.Vector2(1, 1) }, uFeather: { value: 0 } },
  vertexShader: CopyShader.vertexShader,
  fragmentShader: /* glsl */`
    uniform sampler2D tDiffuse; uniform vec4 uBox; uniform vec2 uRes; uniform float uFeather;
    varying vec2 vUv;
    void main() {
      vec3 c = texture2D(tDiffuse, vUv).rgb;
      // Bloom leaves a haze of a percent or two everywhere it reaches, and
      // against the deck's black that haze showed the box as a grey
      // rectangle. Everything under the floor is black.
      c = min(max(c - 0.015, 0.0) / 0.985, vec3(1.0));
      // inside the box: how many pixels to the nearest edge, faded over uFeather
      float m = 1.0;
      if (uFeather > 0.0) {
        vec2 d = min(vUv - uBox.xy, uBox.zw - vUv) * uRes;
        m = smoothstep(0.0, uFeather, min(d.x, d.y));
      }
      gl_FragColor = vec4(c * m, max(c.r, max(c.g, c.b)) * m);
    }`,
}

/* --- the camera --------------------------------------------------------- */

/* Where the picture sits. A corner is the footprint the old scene card had
   (about a third of the width), so the deck keeps the middle; `center` is
   the whole frame. There is no box drawn: the region is only a centre and a
   radius, and the camera's view offset puts the scene there. */
const DEFAULT_PLACE = 'bottom'
const BAND_TOP = 0.78        // the band starts here; the deck's headline and
                             // its "news" eyebrow end just above (seen at 76%
                             // and 79% on the TV, 2026-09-03)
function region(place, W, H) {
  if (place === 'center') return { cx: W / 2, cy: H / 2, R: Math.min(W, H) * 0.34, box: null }
  if (place === 'bottom') {
    // A band across the bottom of the screen. Chris, 2026-09-03, with a line
    // drawn on a screenshot: "populate the bottom quarter of the screen ...
    // I want stuff to populate in there". Wide, so a city stretches along
    // it and the camera sways rather than orbits.
    const x0 = W * 0.03, x1 = W * 0.97, y0 = H * BAND_TOP, y1 = H * 0.985
    return { cx: (x0 + x1) / 2, cy: (y0 + y1) / 2, R: (y1 - y0) * 0.62,
             box: { x0, y0, x1, y1 }, wide: true, aspect: 4 }
  }
  const w = W * 0.34, h = (w * 9) / 16
  const R = Math.min(w, h) * 0.46
  const cx = String(place).endsWith('left') ? W * 0.03 + w / 2 : W - W * 0.03 - w / 2
  const cy = String(place).startsWith('top') ? H * 0.04 + h / 2 : H - H * 0.04 - h / 2
  // The box the picture stays inside. Chris, 2026-09-03: "make it so the
  // city stays in a specified border and doesn't interfere with what's on
  // the screen." Nothing is drawn outside it; the edge is feathered, not
  // ruled, so there is still no frame. `center` has no box: the deck dims.
  return { cx, cy, R, box: { x0: cx - w / 2, y0: cy - h / 2, x1: cx + w / 2, y1: cy + h / 2 } }
}

function beat(t) {
  const ph = (t * BPM) / 60
  return Math.exp(-(ph - Math.floor(ph)) * 6)
}

/* --- the show ----------------------------------------------------------- */

function fit(s) {
  s.W = window.innerWidth; s.H = window.innerHeight
  if (!(s.W > 0 && s.H > 0)) return          // a hidden window: nothing to fit to
  const ratio = Math.min(1, TARGET_ROWS / (s.H * (window.devicePixelRatio || 1)))
                * (window.devicePixelRatio || 1)
  s.ratio = ratio
  s.renderer.setPixelRatio(ratio)
  s.renderer.setSize(s.W, s.H, true)
  s.composer.setSize(s.W, s.H)
  s.composer.setPixelRatio(ratio)
  s.region = region(s.place, s.W, s.H)
  const { cx, cy, R, box } = s.region
  // The mask: the box in texture space (y runs up), feathered over 15% of
  // its height. It is a vignette, not a crop: Chris, 2026-09-03, on a tunnel
  // cut off at the band's edge, "I don't like how it looks cut off. I want
  // it to naturally wrap around the center." So the drawing is FITTED to
  // the box (below, the tunnel's eye) and the mask only softens what is
  // left.
  const mu = s.mask.uniforms
  mu.uRes.value.set(s.W, s.H)
  if (box) {
    mu.uBox.value.set(box.x0 / s.W, 1 - box.y1 / s.H, box.x1 / s.W, 1 - box.y0 / s.H)
    mu.uFeather.value = (box.y1 - box.y0) * 0.15
  } else {
    mu.uBox.value.set(0, 0, 1, 1); mu.uFeather.value = 0
  }
  // One world unit at the camera's distance is 0.75 R on the screen, the
  // footprint the Canvas version had. The full frame is calibrated for the
  // centre and the view offset scales it down into a corner.
  const Rc = Math.min(s.W, s.H) * 0.34
  const hh = s.H / (1.5 * Rc)
  s.camera.fov = (2 * Math.atan(hh / CAM_D) * 180) / Math.PI
  s.camera.aspect = s.W / s.H
  const k = R / Rc
  s.camera.setViewOffset(k * s.W, k * s.H, (k * s.W) / 2 - cx, (k * s.H) / 2 - cy, s.W, s.H)
  s.camera.updateProjectionMatrix()
  s.base = Math.max(1, R * 0.012)
  // The tunnel is the one thing the camera is inside of, so it fills any
  // box. In a box the eye moves back until the ring passing it is 44% of
  // the box's height: the mouth of the tunnel fits the band, and the rings
  // recede from there rather than being cut at the edge.
  s.eye = box ? Math.max(TUNNEL_EYE, (0.9 * R) / (0.44 * (box.y1 - box.y0))) : TUNNEL_EYE
  for (const th of s.things) if (th.tunnel) th.ink.uniforms.uNear.value = s.eye
  // A small picture is a dense one: the same edges land on fewer pixels, and
  // the bloom's radius does not shrink with it, so a corner drawing dims and
  // glows a little less than the same drawing at the centre.
  s.dim = Math.sqrt(k)
  s.bloom.strength = (s.city ? CITY_BLOOM.strength : BLOOM.strength) * (0.55 + 0.45 * k)
  s.bloom.threshold = s.city ? CITY_BLOOM.threshold : BLOOM.threshold
  for (const th of s.things) for (const m of th.inks) {
    m.uniforms.uRatio.value = ratio
    m.uniforms.uPointSize.value = s.base * 1.8 * (m.userData.pointScale ?? 1)
    m.uniforms.uGain.value = (m.userData.gain ?? th.gain ?? 1) * (th.tunnel ? 1.1 : s.dim)
  }
}

function teardown(s) {
  cancelAnimationFrame(s.raf)
  clearTimeout(s.timer)
  window.removeEventListener('resize', s.onResize)
  for (const th of s.things) {
    th.geo?.dispose(); th.fgeo?.dispose()
    for (const g of th.geos || []) g.dispose()
    for (const m of th.mats) m.dispose()
  }
  s.trail?.dispose()
  s.bloom.dispose()
  s.composer.dispose()
  s.renderer.dispose()
  s.renderer.forceContextLoss()
  s.canvas.remove()
}

export function hideShapes(immediate = false) {
  if (!live) return
  const s = live
  live = null
  tell(s, false)
  if (immediate || REDUCE) return teardown(s)
  s.canvas.animate([{ opacity: 1 }, { opacity: 0 }],
                   { duration: FADE_S * 1000, easing: 'linear', fill: 'forwards' })
  setTimeout(() => teardown(s), FADE_S * 1000)
}

export function showShapes(m) {
  hideShapes(true)
  const objects = Array.isArray(m.objects) ? m.objects : []
  if (!objects.length) return

  let renderer
  try {
    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, premultipliedAlpha: true,
                                         powerPreference: 'high-performance' })
  } catch (e) {
    console.warn('shapes: no WebGL', e)
    return
  }
  renderer.setClearColor(0x000000, 0)
  renderer.toneMapping = THREE.NoToneMapping
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace
  const canvas = renderer.domElement
  canvas.id = 'shapes'
  document.body.appendChild(canvas)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(40, 1, 0.05, 100)
  scene.add(camera)                       // the tunnel hangs off the camera
  const things = []
  let fly = 'orbit', city = null
  const place = m.place || DEFAULT_PLACE
  const aspect = region(place, window.innerWidth || 1, window.innerHeight || 1).aspect || 1
  objects.forEach((o, i) => {
    const th = o.kind === 'tunnel' ? makeTunnel(o, i, camera)
             : o.kind === 'city' ? makeCity(o, i, aspect) : makeThing(o, i)
    if (th) { things.push(th); (th.onCamera ? camera : scene).add(th.group) }
    if (th?.city && !city) { city = th.city; fly = o.fly || 'street' }
  })
  if (!things.length) { renderer.dispose(); canvas.remove(); return }

  const composer = new EffectComposer(renderer)
  composer.addPass(new RenderPass(scene, camera))
  const dense = things.some((th) => th.dense || (!th.tunnel && th.g && !th.g.pts && th.g.e.length > DENSE))
  const trail = REDUCE ? null : new TrailPass(city ? CITY_TRAIL : dense ? TRAIL_DENSE : TRAIL)
  if (trail) composer.addPass(trail)
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), BLOOM.strength, BLOOM.radius, BLOOM.threshold)
  composer.addPass(bloom)
  const mask = new ShaderPass(ALPHA_SHADER)
  composer.addPass(mask)

  const s = {
    canvas, renderer, scene, camera, composer, trail, bloom, mask, things, fly, city,
    place, t0: performance.now(),
    raf: 0, timer: 0, W: 0, H: 0, ratio: 1, region: null, base: 1, dim: 1,
  }
  s.onResize = () => fit(s)
  window.addEventListener('resize', s.onResize)
  fit(s)

  const rainbow = things.some((th) => th.o.rainbow)
  let told = 0
  const frame = () => {
    if (live !== s) return
    const t = (performance.now() - s.t0) / 1000
    paint(s, REDUCE ? ARRIVE_S * 4 : t)
    if (rainbow && t - told >= RAINBOW_S) { told = t; tell(s, true, t) }
    if (!REDUCE) s.raf = requestAnimationFrame(frame)
  }

  live = s
  tell(s, true)
  canvas.animate([{ opacity: 0 }, { opacity: 1 }],
                 { duration: 400, easing: 'linear', fill: 'forwards' })
  frame()

  const hold = Math.max(1, Math.min(600, Number(m.hold) || 60)) * 1000
  s.timer = setTimeout(() => { if (live === s) hideShapes() }, hold)
}

const SPIN_RATE = { x: 0.55, y: 0.8, z: 0.35 }

function paint(s, t) {
  const { camera } = s
  const pulse = beat(t)

  const D = aimCamera(s, t)

  s.things.forEach((th, n) => {
    const p = smooth(clamp01((t - n * STAGGER_S) / ARRIVE_S))   // its arrival
    th.group.visible = p > 0
    if (p <= 0) return
    for (const m of th.inks) {
      const u = m.uniforms
      u.uTime.value = t; u.uAlive.value = p; u.uCamD.value = D
      if (m.userData.rainbow ?? th.o.rainbow) u.uHue.value = ((t * 50 + th.index * 70) % 360) / 360
    }
    const u = th.ink.uniforms
    if (th.tunnel) return paintTunnel(s, th, t, p)
    if (th.city) return paintCity(s, th, t, p)

    const o = th.o
    const spin = o.spin || 'xy'
    const rate = (o.speed ?? 1)
    const ax = spin.includes('x') ? SPIN_RATE.x * rate * t + n * 0.7 : 0
    const ay = spin.includes('y') ? SPIN_RATE.y * rate * t + n * 1.3 : 0
    const az = spin.includes('z') ? SPIN_RATE.z * rate * t + n * 0.4 : 0
    const scale = (o.size || 1) * (o.pulse ? 1 + 0.09 * pulse : 1) * (0.6 + 0.4 * p)
    const at = o.at || [0, 0, 0]
    th.group.rotation.set(ax, ay, az, 'ZYX')
    th.group.scale.setScalar(scale)
    th.group.position.set(at[0], at[1], at[2])

    // morph: walk between the two lattices, and rest at each end
    if (th.g.morph) {
      const ph = (t / 6) % 1
      const mix = ph < 0.5 ? smooth(ph * 2) : smooth((1 - ph) * 2)
      const [a, b] = th.g.morph
      const arr = th.position.array
      for (let i = 0; i < a.length; i++) {
        const q = a[i], r = b[i]
        if (!q || !r) continue
        arr[i * 3] = q[0] + (r[0] - q[0]) * mix
        arr[i * 3 + 1] = q[1] + (r[1] - q[1]) * mix
        arr[i * 3 + 2] = q[2] + (r[2] - q[2]) * mix
      }
      th.position.needsUpdate = true
    }

    // it draws itself on, edge by edge (or point by point)
    th.geo.setDrawRange(0, Math.floor(th.total * p))

    // faces, after the edges have landed. Faint on purpose: with additive
    // blending the front and back faces stack, and a solid drawn at 0.07
    // read as a grey block rather than a glass one.
    if (th.faceMat) {
      th.faceMat.opacity = 0.035 * (th.gain ?? 1) * s.dim * smooth(clamp01((p - 0.6) / 0.4))
      if (o.rainbow) th.faceMat.color.copy(hueColor(u.uHue.value))
    }
  })

  s.composer.render()
}

/* The camera. `orbit` is the CAD three-quarter view with a slow turn, a
   breath in and out and a nod. `skyline` is the same orbit brought down low,
   so towers stand against the dark. `street` drives down a city's boulevard
   at head height and cuts back to the start when it runs out of road.
   Returns the camera's distance, which the ink uses to fade far edges. */
function aimCamera(s, t) {
  const cam = s.camera
  if (s.fly === 'street' && s.city) {
    const { lane, ground, span } = s.city
    const L = 2 * span + 1.4, x = -(span + 0.7) + ((t * 0.16) % L)
    cam.position.set(x, ground + 0.07 + 0.01 * Math.sin(t * 0.3), lane + 0.015 * Math.sin(t * 0.5))
    cam.lookAt(x + 1, ground + 0.17, lane)
    return CAM_D
  }
  const low = s.fly === 'skyline'
  // a wide band: a slow sway, so the ends of a long city stay in the band
  const yaw = s.region?.wide ? 0.3 * Math.sin(t * 0.07) : t * CAM_YAW_RATE
  const pitch = (low ? 0.09 : CAM_PITCH) + 0.04 * Math.sin(t * 0.17)
  const D = (low ? 2.9 : CAM_D) * (1 + CAM_BREATHE * Math.sin(t * 0.23))
  cam.position.set(D * Math.sin(yaw) * Math.cos(pitch), D * Math.sin(pitch),
                   D * Math.cos(yaw) * Math.cos(pitch))
  cam.lookAt(0, 0, 0)
  return D
}

/* The tunnel is the one thing the camera is inside of, so it hangs off the
   camera: rings recede down its axis and slide towards the eye, wrapping to
   the far end as they pass, with a slow twist so the rave is not a drill. */
const TUNNEL_L = 8, TUNNEL_EYE = 0.6

function makeTunnel(o, index, camera) {
  const rings = o.rings || 16, sides = o.sides || 12
  const n = rings * sides
  const pos = new Float32Array(n * 3), idx = new Float32Array(n)
  for (let k = 0; k < rings; k++) for (let i = 0; i < sides; i++) idx[k * sides + i] = k * (sides / 2)
  // ring edges, then the spokes between each ring and the next
  const flat = new Uint32Array(n * 4)
  let w = 0
  for (let k = 0; k < rings; k++) for (let i = 0; i < sides; i++) {
    flat[w++] = k * sides + i; flat[w++] = k * sides + ((i + 1) % sides)
  }
  for (let k = 0; k < rings; k++) for (let i = 0; i < sides; i++) {
    flat[w++] = k * sides + i; flat[w++] = ((k + 1) % rings) * sides + i
  }
  const position = new THREE.BufferAttribute(pos, 3)
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', position)
  geo.setAttribute('aIdx', new THREE.BufferAttribute(idx, 1))
  geo.setIndex(new THREE.BufferAttribute(flat, 1))
  const ink = inkMaterial(o, index, { count: n, near: TUNNEL_EYE, span: TUNNEL_L, gain: 1.1 })
  const draw = new THREE.LineSegments(geo, ink)
  const group = new THREE.Group()
  group.add(draw)
  return { o, group, geo, position, ink, index, mats: [ink], inks: [ink], tunnel: true,
           onCamera: true, rings, sides, spokes: flat, spokeAt: n * 2, total: n * 4 }
}

function paintTunnel(s, th, t, p) {
  const o = th.o
  const { rings, sides } = th
  const spacing = TUNNEL_L / rings
  const off = (t * (o.speed ?? 1) * 1.5) % spacing
  const scale = (o.size || 1) * (o.pulse ? 1 + 0.08 * beat(t) : 1)
  const r = 0.3 * scale                     // 0.9 R on the screen at one unit out
  const arr = th.position.array
  const zs = new Array(rings)
  for (let k = 0; k < rings; k++) {
    const z = (((k * spacing - off) % TUNNEL_L) + TUNNEL_L) % TUNNEL_L
    zs[k] = z
    const twist = t * 0.3 + k * 0.12
    for (let i = 0; i < sides; i++) {
      const a = (i / sides) * TAU + twist
      const at = (k * sides + i) * 3
      arr[at] = r * Math.cos(a); arr[at + 1] = r * Math.sin(a); arr[at + 2] = -(z + s.eye)
    }
  }
  th.position.needsUpdate = true
  // a spoke only joins a ring to the one just behind it: the ring that has
  // wrapped to the far end is not its neighbour any more
  const idx = th.geo.index.array
  for (let k = 0; k < rings; k++) {
    const next = (k + 1) % rings
    const gap = Math.abs(zs[next] - zs[k])
    const ok = gap < spacing * 1.5
    for (let i = 0; i < sides; i++) {
      const at = th.spokeAt + (k * sides + i) * 2
      idx[at + 1] = ok ? next * sides + i : k * sides + i
    }
  }
  th.geo.index.needsUpdate = true
  // rings arrive from the far end
  const shown = Math.ceil(rings * p)
  th.geo.setDrawRange(0, th.total)
  th.ink.uniforms.uAlive.value = p
  if (shown < rings) {
    // hide the rings that have not arrived by parking them behind the eye
    const cut = zs.slice().sort((a, b) => a - b)[shown - 1] ?? TUNNEL_L
    for (let k = 0; k < rings; k++) if (zs[k] > cut) {
      for (let i = 0; i < sides; i++) arr[(k * sides + i) * 3 + 2] = 1
    }
  }
}

/* --- a city ---------------------------------------------------------------
   Chris, 2026-09-03: "giving the capability to build like a city. Like three
   D rendered city." A generator: the model sends a seed and a few knobs
   (blocks, height, density, lights, traffic, fly) and the page lays the
   city out. Lots on a grid with a street between each pair and a boulevard
   through the middle each way; towers taller towards the centre, some with
   a setback and some with a spire; windows as points with a third of them
   lit; traffic as points sliding along the streets. The city spans -1..1
   and stands on y = 0 in its own group, which sits at GROUND, so a tall
   centre reaches about +1: the same footprint as every other object. */
const GROUND = -0.35
const CITY_DENSE = DENSE * 2      // a city is meant to be busy: dim it gently

function geometryOf(verts, edges) {
  const n = verts.length
  const pos = new Float32Array(n * 3), idx = new Float32Array(n)
  for (let i = 0; i < n; i++) {
    const q = verts[i]
    pos[i * 3] = q[0]; pos[i * 3 + 1] = q[1]; pos[i * 3 + 2] = q[2]
    idx[i] = i
  }
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  geo.setAttribute('aIdx', new THREE.BufferAttribute(idx, 1))
  if (edges) {
    const flat = new Uint32Array(edges.length * 2)
    edges.forEach(([a, b], k) => { flat[k * 2] = a; flat[k * 2 + 1] = b })
    geo.setIndex(new THREE.BufferAttribute(flat, 1))
  }
  return geo
}

function makeCity(o, index, aspect = 1) {
  const rnd = seeded((o.seed || 1) * 0.001 + index)
  const nz = Math.max(4, Math.min(24, o.blocks || 10))
  const nx = Math.max(nz, Math.round(nz * aspect))     // a wide place gets a long city
  const lot = 2 / nz
  const X = (nx * lot) / 2                              // the city spans -X..X by -1..1
  const midX = Math.floor(nx / 2), midZ = Math.floor(nz / 2)
  const hscale = o.height || 1
  const density = o.density ?? 0.8
  const lights = o.lights !== false, traffic = o.traffic !== false
  const tv = [], te = [], tf = []          // towers
  const wv = []                            // lit windows
  const sv = [], se = []                   // streets
  const cars = []

  // streets run along every lot boundary; the one through the middle each
  // way is a boulevard, twice as wide, and the one along x is what the
  // camera drives
  const roadX = (i) => (i === midX ? lot * 0.5 : lot * 0.26)     // crossing x at edgeX(i)
  const roadZ = (j) => (j === midZ ? lot * 0.5 : lot * 0.26)     // crossing z at edgeZ(j)
  const edgeX = (i) => -X + i * lot
  const edgeZ = (j) => -1 + j * lot
  for (let i = 1; i < nx; i++) {
    const c = edgeX(i), half = roadX(i) / 2
    for (const off of [-half, half]) {
      sv.push([c + off, 0, -1], [c + off, 0, 1]); se.push([sv.length - 2, sv.length - 1])
    }
  }
  for (let j = 1; j < nz; j++) {
    const c = edgeZ(j), half = roadZ(j) / 2
    for (const off of [-half, half]) {
      sv.push([-X, 0, c + off], [X, 0, c + off]); se.push([sv.length - 2, sv.length - 1])
    }
  }
  sv.push([-X, 0, -1], [X, 0, -1], [X, 0, 1], [-X, 0, 1])
  const b0 = sv.length - 4
  se.push([b0, b0 + 1], [b0 + 1, b0 + 2], [b0 + 2, b0 + 3], [b0 + 3, b0])

  // a box is 8 corners, index x*4 + y*2 + z, 12 edges, 5 faces (no floor)
  const box = (x0, x1, y0, y1, z0, z1) => {
    const b = tv.length
    for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) tv.push([x, y, z])
    te.push([b, b + 1], [b + 2, b + 3], [b + 4, b + 5], [b + 6, b + 7],
            [b, b + 2], [b + 1, b + 3], [b + 4, b + 6], [b + 5, b + 7],
            [b, b + 4], [b + 1, b + 5], [b + 2, b + 6], [b + 3, b + 7])
    tf.push([b, b + 1, b + 3, b + 2], [b + 4, b + 5, b + 7, b + 6], [b + 2, b + 3, b + 7, b + 6],
            [b, b + 2, b + 6, b + 4], [b + 1, b + 3, b + 7, b + 5])
  }
  const win = lot * 0.16
  const windows = (x0, x1, y0, y1, z0, z1) => {
    if (!lights) return
    for (let y = y0 + win * 0.8; y < y1 - win * 0.3; y += win) {
      for (let x = x0 + win * 0.6; x < x1 - win * 0.3; x += win) {
        if (rnd() < 0.35) wv.push([x, y, z0 - 0.002])
        if (rnd() < 0.35) wv.push([x, y, z1 + 0.002])
      }
      for (let z = z0 + win * 0.6; z < z1 - win * 0.3; z += win) {
        if (rnd() < 0.35) wv.push([x0 - 0.002, y, z])
        if (rnd() < 0.35) wv.push([x1 + 0.002, y, z])
      }
    }
  }

  // lots nearest the centre first, so the city grows outward as it arrives
  // and a rainbow runs in rings from the middle
  const lots = []
  for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) lots.push([i, j])
  const cx = (nx - 1) / 2, cz = (nz - 1) / 2
  const far = (i, j) => Math.hypot((i - cx) / (nx / 2), (j - cz) / (nz / 2))   // 0 centre, 1 edge
  lots.sort((a, b) => far(...a) - far(...b))
  for (const [i, j] of lots) {
    if (rnd() > density) continue
    const pad = lot * 0.08
    const x0 = edgeX(i) + (i ? roadX(i) / 2 : 0) + pad, x1 = edgeX(i + 1) - (i + 1 < nx ? roadX(i + 1) / 2 : 0) - pad
    const z0 = edgeZ(j) + (j ? roadZ(j) / 2 : 0) + pad, z1 = edgeZ(j + 1) - (j + 1 < nz ? roadZ(j + 1) / 2 : 0) - pad
    if (x1 - x0 < lot * 0.2 || z1 - z0 < lot * 0.2) continue
    const d = Math.min(1, far(i, j))
    const h = hscale * lot * (1 + rnd() * 3.5) * (1.6 - 1.1 * d)
    box(x0, x1, 0, h, z0, z1); windows(x0, x1, 0, h, z0, z1)
    const roll = rnd()
    if (roll < 0.3) {                       // a setback: a narrower tower on top
      const sb = (x1 - x0) * 0.25, h2 = h * (0.4 + rnd() * 0.5)
      box(x0 + sb, x1 - sb, h, h + h2, z0 + sb, z1 - sb)
      windows(x0 + sb, x1 - sb, h, h + h2, z0 + sb, z1 - sb)
    } else if (roll < 0.45) {               // a spire
      const b = tv.length
      tv.push([(x0 + x1) / 2, h, (z0 + z1) / 2], [(x0 + x1) / 2, h * 1.35, (z0 + z1) / 2])
      te.push([b, b + 1])
    }
  }

  if (traffic) {
    for (let k = 0; k < (nx + nz) * 3; k++) {
      const alongX = rnd() < 0.5                       // driving along x, on a z-edge street
      const street = 1 + Math.floor(rnd() * ((alongX ? nz : nx) - 1))
      const side = rnd() < 0.5 ? -1 : 1
      const road = alongX ? roadZ(street) : roadX(street)
      cars.push({ street, alongX, lane: side * road * 0.22, off: rnd() * 3,
                  speed: (0.12 + rnd() * 0.18) * side })
    }
  }

  const group = new THREE.Group()
  const th = { o, group, index, city: true, dense: true, mats: [], inks: [], geos: [], cars,
               edgeX, edgeZ, X, total: te.length * 2 }
  th.gain = CITY_LINE * Math.min(1, Math.sqrt(CITY_DENSE / Math.max(1, te.length)))

  const towers = geometryOf(tv, te)
  th.ink = inkMaterial(o, index, { count: tv.length, gain: th.gain })
  th.geo = towers
  th.draw = new THREE.LineSegments(towers, th.ink)
  group.add(th.draw); th.mats.push(th.ink); th.inks.push(th.ink)

  const streets = geometryOf(sv, se)
  const streetInk = inkMaterial({ color: o.color }, index, { count: sv.length })
  streetInk.userData = { gain: 0.5 * th.gain, rainbow: false }
  group.add(new THREE.LineSegments(streets, streetInk))
  th.geos.push(streets); th.mats.push(streetInk); th.inks.push(streetInk)

  if (wv.length) {
    const wins = geometryOf(wv, null)
    const winInk = inkMaterial({ color: o.color === 'amber' ? 'white' : 'amber' }, index,
                               { point: true, count: wv.length })
    winInk.userData = { gain: 0.8, pointScale: 0.32, rainbow: false }
    group.add(new THREE.Points(wins, winInk))
    th.geos.push(wins); th.mats.push(winInk); th.inks.push(winInk)
    th.winInk = winInk
  }

  if (cars.length) {
    const carGeo = geometryOf(cars.map(() => [0, -1, 0]), null)
    const carInk = inkMaterial({ color: 'white' }, index, { point: true, count: cars.length })
    carInk.userData = { gain: 1.2, pointScale: 0.6, rainbow: false }
    group.add(new THREE.Points(carGeo, carInk))
    th.geos.push(carGeo); th.mats.push(carInk); th.inks.push(carInk)
    th.carPos = carGeo.getAttribute('position'); th.carInk = carInk
  }

  if (o.faces && tf.length) {
    const tris = []
    for (const f of tf) for (let i = 1; i + 1 < f.length; i++) tris.push(f[0], f[i], f[i + 1])
    const fgeo = new THREE.BufferGeometry()
    fgeo.setAttribute('position', towers.getAttribute('position'))
    fgeo.setIndex(new THREE.BufferAttribute(new Uint32Array(tris), 1))
    th.faceMat = faceMaterial(o)
    group.add(new THREE.Mesh(fgeo, th.faceMat))
    th.fgeo = fgeo; th.mats.push(th.faceMat)
  }

  // where the camera drives: the boulevard, in world units, once the group
  // is placed and sized
  const size = o.size || 1, at = o.at || [0, 0, 0]
  th.city = { lane: at[2] + size * edgeZ(midZ), ground: GROUND + at[1], span: size * X }
  return th
}

function paintCity(s, th, t, p) {
  const o = th.o
  const size = o.size || 1, at = o.at || [0, 0, 0]
  // the towers rise out of the ground as the city arrives
  th.group.scale.set(size, size * p, size)
  th.group.position.set(at[0], GROUND + at[1], at[2])
  if (o.spin && o.spin !== 'none') th.group.rotation.y = SPIN_RATE.y * (o.speed ?? 1) * t * 0.25
  th.geo.setDrawRange(0, Math.floor(th.total * Math.min(1, p * 1.25)))
  if (th.winInk) th.winInk.uniforms.uAlive.value = smooth(clamp01((p - 0.5) / 0.5))
  if (th.carInk) {
    th.carInk.uniforms.uAlive.value = smooth(clamp01((p - 0.8) / 0.2))
    const arr = th.carPos.array
    th.cars.forEach((car, i) => {
      // a car that runs off one end of the road comes back on the other
      const span = car.alongX ? th.X : 1
      const along = ((((car.off + t * car.speed) % (2 * span)) + 2 * span) % (2 * span)) - span
      const across = car.alongX ? th.edgeZ(car.street) + car.lane : th.edgeX(car.street) + car.lane
      arr[i * 3] = car.alongX ? along : across
      arr[i * 3 + 1] = 0.012
      arr[i * 3 + 2] = car.alongX ? across : along
    })
    th.carPos.needsUpdate = true
  }
  if (th.faceMat) th.faceMat.opacity = 0.035 * th.gain * s.dim * smooth(clamp01((p - 0.6) / 0.4))
}
