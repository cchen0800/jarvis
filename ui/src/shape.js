/* --- his hand, in three dimensions ----------------------------------------
   Chris, 2026-09-02: "make it so that jarvis can animate & generate 3d
   shapes like in auto cad. I want cool stuff like the animations they have
   at raves, i want it to blend into the background as well so no outline,
   just put it on top of the black like the rest of the screen."

   The server hands over a list of objects and nothing else (homectl/shape.py):
   names, sizes, colours, which way each one turns. Everything that makes it
   look like anything is here: the geometry of every solid, the camera, the
   glow, the beat, the way a shape draws itself on edge by edge.

   Canvas, not SVG, and no library. Additive blending ('lighter') is what
   makes lines read as light rather than paint on a black screen, and it is
   commutative, so nothing is depth-sorted: a far edge and a near edge add up
   the same in either order. A wide faint stroke under a thin bright one is
   the glow. Edges are bucketed by depth into a handful of paths per object,
   so a torus with two thousand edges is a dozen stroke calls, not two
   thousand: the TV's WebKit has to do this sixty times a second while the
   deck plays underneath. */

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
const BANDS = 7            // depth buckets per pass
const LAT_U = 36, LAT_V = 18   // one lattice size for every round thing, so
                               // any two of them can morph into each other
const MAX_DPR = 1.5

/* The arrival easing: a sigmoid that sits at both ends, so a shape lands
   rather than stopping. */
const sig = (x) => 1 / (1 + Math.exp(-x))
const ERR = sig(-5)
const smooth = (t) =>
  Math.min(Math.max((sig(10 * (t - 0.5)) - ERR) / (1 - 2 * ERR), 0), 1)
const clamp01 = (x) => Math.min(1, Math.max(0, x))

let live = null
export function shapesAreUp() { return !!live }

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

/* --- the camera and the ink -------------------------------------------- */

const SPIN_RATE = { x: 0.55, y: 0.8, z: 0.35 }

function rotate(p, ax, ay, az) {
  let [x, y, z] = p
  if (ax) { const c = Math.cos(ax), s = Math.sin(ax); [y, z] = [y * c - z * s, y * s + z * c] }
  if (ay) { const c = Math.cos(ay), s = Math.sin(ay); [x, z] = [x * c + z * s, -x * s + z * c] }
  if (az) { const c = Math.cos(az), s = Math.sin(az); [x, y] = [x * c - y * s, x * s + y * c] }
  return [x, y, z]
}

/* Where the picture sits. A corner is the footprint the old scene card had
   (about a third of the width), so the deck keeps the middle; `center` is
   the whole frame. There is no box drawn: the region is only a centre and a
   radius for the camera. */
function region(place, W, H) {
  if (place === 'center') return { cx: W / 2, cy: H / 2, R: Math.min(W, H) * 0.34 }
  const w = W * 0.34, h = (w * 9) / 16
  const R = Math.min(w, h) * 0.46
  const cx = String(place).endsWith('left') ? W * 0.03 + w / 2 : W - W * 0.03 - w / 2
  const cy = String(place).startsWith('top') ? H * 0.04 + h / 2 : H - H * 0.04 - h / 2
  return { cx, cy, R }
}

function inkOf(o, index) {
  if (o.rainbow) {
    return (a, t, k = 0) => `hsla(${((t * 50 + index * 70 + k) % 360).toFixed(0)},100%,64%,${a.toFixed(3)})`
  }
  const [r, g, b] = INK[o.color] || INK.cyan
  return (a) => `rgba(${r},${g},${b},${a.toFixed(3)})`
}

/* Near edges bright, far edges dim: the one cue that makes a wireframe read
   as a solid rather than a tangle. z is the camera-space depth. */
const depthAlpha = (z) => clamp01(1 - ((z - (CAM_D - 1)) / 2) * 0.7)

function beat(t) {
  const ph = (t * BPM) / 60
  return Math.exp(-(ph - Math.floor(ph)) * 6)
}

/* --- the show ----------------------------------------------------------- */

function canvasEl() {
  const c = document.createElement('canvas')
  c.id = 'shapes'
  document.body.appendChild(c)
  return c
}

function fit(s) {
  const dpr = Math.min(MAX_DPR, window.devicePixelRatio || 1)
  s.W = window.innerWidth; s.H = window.innerHeight
  s.canvas.width = Math.round(s.W * dpr); s.canvas.height = Math.round(s.H * dpr)
  s.ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  s.region = region(s.place, s.W, s.H)
}

function teardown(s) {
  cancelAnimationFrame(s.raf)
  clearTimeout(s.timer)
  window.removeEventListener('resize', s.onResize)
  s.canvas.remove()
}

export function hideShapes(immediate = false) {
  if (!live) return
  const s = live
  live = null
  if (immediate || REDUCE) return teardown(s)
  s.canvas.animate([{ opacity: 1 }, { opacity: 0 }],
                   { duration: FADE_S * 1000, easing: 'linear', fill: 'forwards' })
  setTimeout(() => teardown(s), FADE_S * 1000)
}

export function showShapes(m) {
  hideShapes(true)
  const objects = Array.isArray(m.objects) ? m.objects : []
  if (!objects.length) return

  const canvas = canvasEl()
  const ctx = canvas.getContext('2d')
  if (!ctx) { canvas.remove(); return }
  const s = {
    canvas, ctx, place: m.place || 'bottom-right', t0: performance.now(),
    raf: 0, timer: 0, W: 0, H: 0, region: null,
    things: objects.map((o, i) => ({ o, g: build(o, i), ink: inkOf(o, i), i }))
                   .filter((x) => x.g && x.g.v.length),
  }
  if (!s.things.length) { canvas.remove(); return }
  s.onResize = () => fit(s)
  window.addEventListener('resize', s.onResize)
  fit(s)

  const frame = () => {
    if (live !== s) return
    const t = (performance.now() - s.t0) / 1000
    paint(s, REDUCE ? ARRIVE_S * 4 : t)
    if (!REDUCE) s.raf = requestAnimationFrame(frame)
  }

  live = s
  canvas.animate([{ opacity: 0 }, { opacity: 1 }],
                 { duration: 400, easing: 'linear', fill: 'forwards' })
  frame()

  const hold = Math.max(1, Math.min(600, Number(m.hold) || 60)) * 1000
  s.timer = setTimeout(() => { if (live === s) hideShapes() }, hold)
}

function paint(s, t) {
  const { ctx, W, H } = s
  const { cx, cy, R } = s.region
  ctx.clearRect(0, 0, W, H)
  ctx.globalCompositeOperation = 'lighter'
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  const base = Math.max(1, R * 0.012)
  const f = R * (CAM_D - 1)
  const yaw = t * CAM_YAW_RATE
  const pulse = beat(t)

  s.things.forEach((th, n) => {
    const { o, g, ink } = th
    const p = smooth(clamp01((t - n * STAGGER_S) / ARRIVE_S))   // its arrival
    if (p <= 0) return
    if (o.kind === 'tunnel') return tunnel(s, th, t, p, base, ink)

    // model: spin, then pulse and size, then offset
    const spin = o.spin || 'xy'
    const rate = (o.speed ?? 1)
    const ax = spin.includes('x') ? SPIN_RATE.x * rate * t + n * 0.7 : 0
    const ay = spin.includes('y') ? SPIN_RATE.y * rate * t + n * 1.3 : 0
    const az = spin.includes('z') ? SPIN_RATE.z * rate * t + n * 0.4 : 0
    const scale = (o.size || 1) * (o.pulse ? 1 + 0.09 * pulse : 1) * (0.6 + 0.4 * p)
    const at = o.at || [0, 0, 0]

    // morph: walk between the two lattices, and rest at each end
    let verts = g.v
    if (g.morph) {
      const ph = (t / 6) % 1
      const mix = ph < 0.5 ? smooth(ph * 2) : smooth((1 - ph) * 2)
      const [a, b] = g.morph
      verts = a.map((q, i) => [q[0] + (b[i][0] - q[0]) * mix, q[1] + (b[i][1] - q[1]) * mix,
                               q[2] + (b[i][2] - q[2]) * mix])
    }

    // to the screen
    const P = new Array(verts.length)
    for (let i = 0; i < verts.length; i++) {
      const q = verts[i]
      if (!q) { P[i] = null; continue }
      let r = rotate(q, ax, ay, az)
      r = [r[0] * scale + at[0], r[1] * scale + at[1], r[2] * scale + at[2]]
      r = rotate(r, 0, yaw, 0)
      r = rotate(r, CAM_PITCH, 0, 0)
      const z = r[2] + CAM_D
      if (z < 0.2) { P[i] = null; continue }
      P[i] = { x: cx + (f * r[0]) / z, y: cy - (f * r[1]) / z, z }
    }

    const alive = p                     // the whole thing fades in with its arrival
    if (g.pts) {
      const count = Math.floor(verts.length * p)
      for (let i = 0; i < count; i++) {
        const q = P[i]
        if (!q) continue
        const d = depthAlpha(q.z)
        const tw = 0.55 + 0.45 * Math.sin(t * 3 + i * 1.7)
        const r = base * 0.9 * (CAM_D / q.z) * (0.7 + 0.6 * d)
        ctx.fillStyle = ink(0.06 * d * alive * tw, t, i)
        ctx.fillRect(q.x - r * 3, q.y - r * 3, r * 6, r * 6)
        ctx.fillStyle = ink(0.95 * d * alive * tw, t, i)
        ctx.fillRect(q.x - r / 2, q.y - r / 2, r, r)
      }
      return
    }

    // edges, drawn on in build order and bucketed by depth
    const count = Math.floor(g.e.length * p)
    const buckets = Array.from({ length: BANDS }, () => [])
    for (let k = 0; k < count; k++) {
      const [a, b] = g.e[k]
      const A = P[a], B = P[b]
      if (!A || !B) continue
      const d = depthAlpha((A.z + B.z) / 2)
      buckets[Math.min(BANDS - 1, Math.floor(d * BANDS))].push(A, B)
    }
    for (let band = 0; band < BANDS; band++) {
      const pts = buckets[band]
      if (!pts.length) continue
      const d = (band + 0.5) / BANDS
      ctx.beginPath()
      for (let i = 0; i < pts.length; i += 2) {
        ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(pts[i + 1].x, pts[i + 1].y)
      }
      const w = base * (0.6 + 0.8 * d)
      ctx.lineWidth = w * 5
      ctx.strokeStyle = ink(0.09 * d * alive, t)
      ctx.stroke()
      ctx.lineWidth = w
      ctx.strokeStyle = ink((0.35 + 0.6 * d) * alive, t)
      ctx.stroke()
    }

    // faces, after the edges have landed
    if (o.faces && g.f.length) {
      /* Faint on purpose: with additive blending the front and back faces
         stack, and a solid drawn at 0.07 read as a grey block in the
         first preview rather than a glass one. */
      const fa = 0.035 * smooth(clamp01((p - 0.6) / 0.4))
      if (fa > 0.001) for (const face of g.f) {
        let ok = true, z = 0
        for (const i of face) { if (!P[i]) { ok = false; break } z += P[i].z }
        if (!ok) continue
        ctx.beginPath()
        ctx.moveTo(P[face[0]].x, P[face[0]].y)
        for (let i = 1; i < face.length; i++) ctx.lineTo(P[face[i]].x, P[face[i]].y)
        ctx.closePath()
        ctx.fillStyle = ink(fa * depthAlpha(z / face.length), t)
        ctx.fill()
      }
    }
  })
}

/* The tunnel is the one thing the camera is inside of, so it has its own
   projection: rings recede down z and slide towards the eye, wrapping to the
   far end as they pass, with a slow twist so the rave is not a drill. */
function tunnel(s, th, t, p, base, ink) {
  const { ctx } = s
  const { cx, cy, R } = s.region
  const o = th.o
  const rings = o.rings || 16, sides = o.sides || 12
  const L = 8, spacing = L / rings
  const off = (t * (o.speed ?? 1) * 1.5) % spacing
  const f = R * 0.9
  const eye = 0.6
  const scale = (o.size || 1) * (o.pulse ? 1 + 0.08 * beat(t) : 1)
  const ringPts = []
  for (let k = 0; k < rings; k++) {
    const z = (((k * spacing - off) % L) + L) % L
    const twist = t * 0.3 + k * 0.12
    const pts = []
    for (let i = 0; i < sides; i++) {
      const a = (i / sides) * TAU + twist
      const zz = z + eye
      pts.push({ x: cx + (f * Math.cos(a) * scale) / zz, y: cy + (f * Math.sin(a) * scale) / zz, z })
    }
    ringPts.push({ z, pts, k })
  }
  ringPts.sort((a, b) => a.z - b.z)
  const shown = Math.ceil(ringPts.length * p)
  for (let r = 0; r < shown; r++) {
    const { z, pts, k } = ringPts[r]
    const d = clamp01(1 - z / L) * p
    ctx.beginPath()
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length]
      ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y)
    }
    const next = ringPts[r + 1]
    if (next && next.z - z < spacing * 1.5) {
      for (let i = 0; i < pts.length; i++) {
        ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(next.pts[i].x, next.pts[i].y)
      }
    }
    const w = base * (0.5 + 1.2 * d)
    ctx.lineWidth = w * 5
    ctx.strokeStyle = ink(0.08 * d, t, k * 25)
    ctx.stroke()
    ctx.lineWidth = w
    ctx.strokeStyle = ink(0.25 + 0.7 * d, t, k * 25)
    ctx.stroke()
  }
}
