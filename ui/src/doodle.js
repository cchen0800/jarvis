/* --- his hand, freehand ---------------------------------------------------
   Chris, 2026-09-08: "Bring back doodling. I like the doodling ... it kinda
   looked a little too robotic. I kinda want something more actually elegant
   and cool in the doodling."

   The first version (gone 2026-09-02) handed the model's path data straight
   to an SVG `d` attribute and revealed it with a dash offset. That is why it
   looked robotic, and none of the reasons were the drawings:

     - one width, end to end. A pen has no such thing.
     - dead straight between the points the model typed.
     - a linear reveal at a constant speed, every stroke the same.
     - flat colour, and a fill that matched the outline exactly.

   All four are fixed here, and none of them in the data. homectl/doodle.py
   emits exact geometry -- a real circle, a real spiral -- and everything
   that makes it look like a hand held the pen is on this side, rolled fresh
   from a seed on every stroke:

     - a tapered ribbon, thin where the pen lands, swelling through the
       middle, flicking off thin at the end, and wider through a hard corner
       where a hand slows down and the ink pools.
     - two octaves of tremor along the normal: a slow bow over the length of
       the stroke, a fine wobble on top, and a nudge at each end so a join
       misses by a fraction the way a real one does.
     - a closed shape overshoots its own start rather than meeting it.
     - a hand's pacing: a stroke's time goes as its length to the 0.72, the
       pen eases in and out, and the gap before the next stroke is however
       long the hand needed to travel there.
     - ink density varying along the line, a wash that does not quite stay
       inside its outline, and a faint construction pass underneath that
       fades as the real ink lands.

   Drawn on a canvas, not in SVG: a ribbon whose width varies sample by
   sample is a filled polygon, and rebuilding a `d` attribute of a thousand
   points every frame is what SVG is worst at.

   Crisp, not glowing. Chris, 2026-09-03, on the 3D city: "It should allow
   me to see the details inside of it." So the glow here is one blurred copy
   of the finished layer at a third alpha with the sharp copy on top of it,
   which reads as ink on a dark surface and hides nothing. */

const NS = 'http://www.w3.org/2000/svg'

/* Named in homectl/doodle.py; the names travel and the hex lives here, so a
   theme change needs no server change. `chalk` is the OS cream (--ink). */
const INK = {
  chalk: [255, 252, 225], ink: [166, 188, 208], coral: [255, 125, 106],
  azure: [99, 205, 255], peri: [169, 155, 255], flame: [255, 176, 58],
  blush: [255, 158, 203], moss: [143, 227, 168],
}
const REDUCE = !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

const DRAW_S = 5.5         // the whole drawing lands inside this
const SLOW_S = 2.4         // ... and never faster than this, however few strokes
const FADE_S = 1.1         // the ink dries away, stroke by stroke
const PAD = 7              // path units of margin: overshoot, width, blur
const TARGET_ROWS = 1440   // ink is thin; a 4K buffer costs four times the fill
const SAMPLES = 6000       // over the whole drawing, so a fern still runs
const CHUNK = 22           // samples per fill; ink density varies between them
const WIDTH = 0.115        // model width (tenths of a unit) to path units
const GLOW_A = 0.26        // the blurred copy under the sharp one
const GLOW_PX = 4.5
const GHOST_STROKES = 26   // above this it is not a sketch, it is a render
const GHOST_A = 0.09

let live = null

export function doodleIsUp() { return !!live }

/* The page hears about a drawing the same way it hears about a shape
   (main.jsx listens for `shapes`): `up` and `place` so the deck can dim
   under a centred one, and `glow`, one hex of the ink, so the light behind
   the television can wear it. One event, because from the room's point of
   view there is one hand. */
function tell(s, up) {
  document.body.classList.toggle('doodle-center', up && s.place === 'center')
  const [r, g, b] = INK[s.lead] || INK.chalk
  const hex = ((1 << 24) + (r << 16) + (g << 8) + b).toString(16).slice(1)
  window.dispatchEvent(new CustomEvent('shapes', {
    detail: { up, place: s.place, glow: up ? hex : null } }))
}

/* For the lab: paint one frame at a chosen moment, without waiting for the
   animation to reach it. A page the browser has decided is hidden gets no
   requestAnimationFrame at all, so anything that photographs a canvas has to
   be able to ask for the finished frame directly. */
export function paintDoodleAt(t) {
  if (!live) return null
  paint(live, t)
  return { canvas: live.canvas, drawn: live.drawn }
}

/* --- a seeded random, so the same doodle wobbles the same way on every
   frame and on every poll while it is up ---------------------------------- */
function seeded(seed) {
  let a = (seed >>> 0) || 1
  return () => {
    a ^= a << 13; a >>>= 0
    a ^= a >> 17
    a ^= a << 5; a >>>= 0
    return a / 4294967296
  }
}

/* Smooth 1D value noise. The tremor has to be CONTINUOUS along the stroke:
   per-sample randomness is sandpaper, not a hand. */
function noise(seed) {
  const at = (i) => {
    const x = Math.sin(i * 127.1 + seed * 311.7) * 43758.5453
    return (x - Math.floor(x)) * 2 - 1
  }
  return (s) => {
    const i = Math.floor(s), f = s - i, u = f * f * (3 - 2 * f)
    return at(i) * (1 - u) + at(i + 1) * u
  }
}

const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x)

/* A pen cannot turn a corner instantly, and this is the single biggest
   reason the old doodle read as a plot rather than a drawing: `M10 10 L50
   40 L90 10` has two perfect points on it and no hand has ever made one.
   A short moving average over the sampled centreline rounds every corner by
   about the width of the nib and leaves the rest of the line where it was.
   The ends are held still, so a stroke still starts and finishes where the
   drawing said it would. */
function roundCorners(x, y, n, win) {
  if (win < 1 || n < win * 2 + 2) return
  const sx = Float64Array.from(x), sy = Float64Array.from(y)
  for (let k = 1; k < n; k++) {
    const w = Math.min(win, k, n - k)
    let ax = 0, ay = 0
    for (let j = -w; j <= w; j++) { ax += sx[k + j]; ay += sy[k + j] }
    x[k] = ax / (2 * w + 1); y[k] = ay / (2 * w + 1)
  }
}
const smooth = (t) => t * t * (3 - 2 * t)
/* A hand is neither linear nor a slow-in-slow-out ease: it gets up to speed
   fast, cruises, and settles at the end. Mostly constant, soft at the ends. */
const handEase = (u) => 0.72 * u + 0.28 * smooth(clamp01(u))

/* --- measuring --------------------------------------------------------------
   One hidden SVG path does every measurement. Path data is text from a model
   (homectl/doodle.py refuses anything that is not path data), and this is the
   only place it is parsed: `d` never reaches a live document node. */
let gauge = null
function gaugePath(d) {
  if (!gauge) {
    const svg = document.createElementNS(NS, 'svg')
    svg.setAttribute('width', '0')
    svg.setAttribute('height', '0')
    svg.style.cssText = 'position:absolute;left:-9999px;top:0;width:0;height:0'
    gauge = document.createElementNS(NS, 'path')
    svg.appendChild(gauge)
    document.body.appendChild(svg)
  }
  gauge.setAttribute('d', d)
  return gauge
}

function measure(d) {
  const p = gaugePath(d)
  let L = 0
  try { L = p.getTotalLength() } catch { return null }
  if (!(L > 0.05)) return null
  const a = p.getPointAtLength(0), b = p.getPointAtLength(L)
  // A shape that ends where it started gets no taper at the join and an
  // overshoot instead: a hand-drawn circle crosses its own start, it does
  // not meet it.
  const closed = L > 8 && Math.hypot(a.x - b.x, a.y - b.y) < 0.8
  return { p, L, closed }
}

/* --- one stroke, turned into a ribbon ------------------------------------- */
function prepare(raw, i, hand, rnd, step) {
  const got = measure(raw.d)
  if (!got) return null
  const { p, L, closed } = got
  const over = closed ? Math.min(L * 0.055, 4) : 0
  const span = L + over
  const n = Math.max(2, Math.min(1200, Math.ceil(span / step)))

  // A tremor is a fraction of the thing it is drawn on. The same wobble
  // that gives a 60-unit line character turns a 2-unit dot into a comma.
  const sz = Math.max(0.18, Math.min(1, L / 30))
  const loose = (hand === 'steady' ? 0.3 : 1) * sz
  const base = Math.max(0.12, (raw.width || 5) * WIDTH)
  const nb = noise(i * 7 + 1), nw = noise(i * 13 + 5)
  const nd = noise(i * 23 + 11), nf = noise(i * 31 + 17)
  // A long line bows more than a short one, and neither bows much.
  const bow = Math.min(1.15, 0.1 * Math.sqrt(L)) * loose
  const wob = 0.21 * loose
  // The pen lands a fraction off the mark, and leaves a fraction off it.
  const sx = (rnd() - 0.5) * 1.3 * loose, ex = (rnd() - 0.5) * 1.3 * loose

  const inLen = Math.min(L * 0.16, 5)      // the pen lands: short
  const outLen = Math.min(L * 0.3, 13)     // the pen flicks off: long

  const x = new Float64Array(n + 1), y = new Float64Array(n + 1)
  const w = new Float64Array(n + 1), arc = new Float64Array(n + 1)
  for (let k = 0; k <= n; k++) {
    const s = (span * k) / n
    const q = p.getPointAtLength(s > L ? s - L : s)
    x[k] = q.x; y[k] = q.y; arc[k] = s
  }
  roundCorners(x, y, n, Math.round(Math.min(0.9, base * 1.6) / step))
  // Tangents by central difference, then push each sample along its normal.
  const ox = new Float64Array(n + 1), oy = new Float64Array(n + 1)
  const tx = new Float64Array(n + 1), ty = new Float64Array(n + 1)
  for (let k = 0; k <= n; k++) {
    const a2 = Math.max(0, k - 1), b2 = Math.min(n, k + 1)
    let dx = x[b2] - x[a2], dy = y[b2] - y[a2]
    const m = Math.hypot(dx, dy) || 1
    tx[k] = dx / m; ty[k] = dy / m
    ox[k] = x[k]; oy[k] = y[k]
  }
  for (let k = 0; k <= n; k++) {
    const s = arc[k], u = s / span
    const drift = bow * nb(s * 0.028) + wob * nw(s * 0.17)
              + sx * (1 - u) * (1 - u) + ex * u * u
    // A closed shape's overshoot rides a touch outside, so it reads as a
    // line crossing the start rather than a doubled edge.
    const out = s > L ? 0.55 * sz : 0
    x[k] = ox[k] - ty[k] * (drift + out)
    y[k] = oy[k] + tx[k] * (drift + out)
  }

  for (let k = 0; k <= n; k++) {
    const s = arc[k]
    let taper = 1
    if (closed) {
      // Nothing to taper at the join, but the tail that crosses it has to
      // run out rather than stop square, or the shape wears a hook.
      if (s > L) taper = 0.12 + 0.88 * Math.pow(clamp01((span - s) / (over || 1)), 0.85)
    } else {
      taper = (0.3 + 0.7 * smooth(clamp01(s / inLen)))
            * (0.1 + 0.9 * Math.pow(clamp01((L - s) / outLen), 0.7))
    }
    // Pressure: two slow swells, never a flat line.
    const press = 1 + 0.17 * nd(s * 0.085) + 0.07 * nf(s * 0.4)
    // A hand slows through a hard corner, and the ink pools where it slows.
    const a2 = Math.max(0, k - 2), b2 = Math.min(n, k + 2)
    const turn = 1 - (tx[a2] * tx[b2] + ty[a2] * ty[b2])
    w[k] = Math.max(0.035, base * taper * press * (1 + Math.min(0.22, turn * 1.6)))
  }

  // The two edges of the ribbon, and the centreline kept for the wash.
  const lx = new Float64Array(n + 1), ly = new Float64Array(n + 1)
  const rx = new Float64Array(n + 1), ry = new Float64Array(n + 1)
  for (let k = 0; k <= n; k++) {
    const a2 = Math.max(0, k - 1), b2 = Math.min(n, k + 1)
    let dx = x[b2] - x[a2], dy = y[b2] - y[a2]
    const m = Math.hypot(dx, dy) || 1
    const hx = (-dy / m) * w[k] * 0.5, hy = (dx / m) * w[k] * 0.5
    lx[k] = x[k] + hx; ly[k] = y[k] + hy
    rx[k] = x[k] - hx; ry[k] = y[k] - hy
  }

  const tint = 0.9 + rnd() * 0.2
  return {
    n, x, y, lx, ly, rx, ry, w, arc, span, closed,
    color: ink(raw.color, tint), alpha: raw.alpha ?? 1,
    fill: raw.fill ? ink(raw.fill, 1) : null,
    fillA: raw.fill ? (raw.opacity ?? 0.5) : 0,
    dens: noise(i * 41 + 3),
    // Where the wash sits. Not on the outline: colour that misses the line
    // by a hair is most of what separates a drawing from a diagram.
    wash: [(rnd() - 0.5) * 1.8, (rnd() - 0.5) * 1.8],
    t0: 0, dur: 0,
  }
}

function ink(name, tint = 1) {
  const [r, g, b] = INK[name] || INK.chalk
  return [Math.min(255, r * tint) | 0, Math.min(255, g * tint) | 0,
          Math.min(255, b * tint) | 0]
}
const rgba = ([r, g, b], a) => `rgba(${r},${g},${b},${a})`

/* --- painting -------------------------------------------------------------- */

/* One chunk of the ribbon, filled. Chunked so the ink can vary in density
   along the stroke, which one flat fill cannot do; the chunks overlap by a
   sample and the density is smooth noise, so there is no visible seam. */
function ribbon(ctx, S, i0, i1, cut) {
  const end = Math.min(i1, Math.floor(cut))
  if (end <= i0) return
  const frac = Math.min(1, cut - end)
  ctx.beginPath()
  ctx.moveTo(S.lx[i0], S.ly[i0])
  for (let k = i0 + 1; k <= end; k++) ctx.lineTo(S.lx[k], S.ly[k])
  if (frac > 0 && end < S.n) {
    ctx.lineTo(S.lx[end] + (S.lx[end + 1] - S.lx[end]) * frac,
               S.ly[end] + (S.ly[end + 1] - S.ly[end]) * frac)
    ctx.lineTo(S.rx[end] + (S.rx[end + 1] - S.rx[end]) * frac,
               S.ry[end] + (S.ry[end + 1] - S.ry[end]) * frac)
  }
  for (let k = end; k >= i0; k--) ctx.lineTo(S.rx[k], S.ry[k])
  ctx.closePath()
  ctx.fill()
}

/* The wash. Its own outline, offset from the ink, filled soft. */
function washPath(ctx, S, dx, dy) {
  ctx.beginPath()
  ctx.moveTo(S.x[0] + dx, S.y[0] + dy)
  for (let k = 1; k <= S.n; k++) ctx.lineTo(S.x[k] + dx, S.y[k] + dy)
  ctx.closePath()
}

function paint(s, t) {
  const { ctx, off } = s
  off.clearRect(0, 0, s.cw, s.ch)
  off.save()
  off.setTransform(s.k, 0, 0, s.k, s.ox, s.oy)

  // The construction pass: a whole faint sketch that lands before the ink
  // and dries out under it. Only for a drawing small enough that a person
  // would have sketched it first.
  if (s.ghost) {
    const g = clamp01(t / 0.55)
    const dry = 1 - clamp01((t - 0.7) / 1.4)
    if (dry > 0.01) {
      for (const S of s.strokes) {
        off.fillStyle = rgba(S.color, GHOST_A * dry * (S.alpha ?? 1))
        ribbon(off, S, 0, S.n, g * S.n)
      }
    }
  }

  for (const S of s.strokes) {           // the washes, under all the ink
    if (!S.fill) continue
    const a = clamp01((t - (S.t0 + S.dur)) / 0.45) * S.fillA * s.dim
    if (a <= 0.002) continue
    off.fillStyle = rgba(S.fill, a)
    washPath(off, S, S.wash[0], S.wash[1])
    off.fill()
  }

  for (const S of s.strokes) {
    const u = clamp01((t - S.t0) / (S.dur || 0.001))
    if (u <= 0) continue
    const cut = handEase(u) * S.n
    const a = (S.alpha ?? 1) * s.dim
    if (a <= 0.002) continue
    for (let i0 = 0; i0 < S.n; i0 += CHUNK) {
      const i1 = Math.min(S.n, i0 + CHUNK + 1)
      if (i0 >= cut) break
      // Ink density: how much of the pen was touching the paper here.
      off.fillStyle = rgba(S.color, a * (0.84 + 0.16 * (0.5 + 0.5 * S.dens(S.arc[i0] * 0.22))))
      ribbon(off, S, i0, i1, cut)
    }
  }
  off.restore()

  ctx.clearRect(0, 0, s.cw, s.ch)
  // Crisp, with a hint that it is light rather than paint: one blurred copy
  // at a third alpha, the sharp one straight on top. The blur is one
  // operation on the whole layer, not a shadow on every fill.
  if (GLOW_A > 0) {
    ctx.save()
    ctx.globalAlpha = GLOW_A
    ctx.filter = `blur(${GLOW_PX * s.ratio}px)`
    ctx.drawImage(s.offCanvas, 0, 0)
    ctx.restore()
  }
  ctx.drawImage(s.offCanvas, 0, 0)
}

/* --- the show -------------------------------------------------------------- */

function frame(place, W, H) {
  if (place === 'bottom') {
    const R = Math.min(H * 0.32, W * 0.32)
    return { x: W / 2 - R / 2, y: H - R - H * 0.02, size: R }
  }
  if (place === 'center') {
    const R = Math.min(W, H) * 0.78
    return { x: W / 2 - R / 2, y: H / 2 - R / 2, size: R }
  }
  const R = Math.min(W, H) * 0.33
  return { x: String(place).endsWith('left') ? W * 0.035 : W - R - W * 0.035,
           y: String(place).startsWith('top') ? H * 0.045 : H - R - H * 0.045,
           size: R }
}

function fit(s) {
  const W = window.innerWidth, H = window.innerHeight
  if (!(W > 0 && H > 0)) return
  const f = frame(s.place, W, H)
  const unit = f.size / 100                     // css px per path unit
  const box = f.size + PAD * 2 * unit
  const dpr = window.devicePixelRatio || 1
  s.ratio = Math.min(dpr, Math.max(1, TARGET_ROWS / H))
  s.cw = Math.round(box * s.ratio)
  s.ch = Math.round(box * s.ratio)
  for (const c of [s.canvas, s.offCanvas]) {
    c.width = s.cw; c.height = s.ch
    c.style.left = `${f.x - PAD * unit}px`
    c.style.top = `${f.y - PAD * unit}px`
    c.style.width = `${box}px`
    c.style.height = `${box}px`
  }
  s.k = unit * s.ratio
  s.ox = PAD * unit * s.ratio
  s.oy = PAD * unit * s.ratio
  s.off.lineJoin = 'round'
}

function teardown(s) {
  cancelAnimationFrame(s.raf)
  clearTimeout(s.timer)
  window.removeEventListener('resize', s.onResize)
  s.canvas.remove()
}

export function hideDoodle(immediate = false) {
  if (!live) return
  const s = live
  live = null
  tell(s, false)
  if (immediate || REDUCE) return teardown(s)
  s.canvas.animate([{ opacity: 1 }, { opacity: 0 }],
                   { duration: 380, easing: 'linear', fill: 'forwards' })
  setTimeout(() => teardown(s), 380)
}

export function showDoodle(m) {
  hideDoodle(true)
  const raw = Array.isArray(m.strokes) ? m.strokes : []
  if (!raw.length) return

  // One sample budget over the whole drawing, so a fern with ninety strokes
  // costs about what a spiral with two does.
  let total = 0
  const lens = raw.map((r) => { const g = measure(r.d); const L = g ? g.L : 0; total += L; return L })
  const step = Math.max(0.45, total / SAMPLES)

  const rnd = seeded(Math.floor((m.at || Date.now() / 1000) * 1000) % 2147483647)
  const hand = m.hand === 'steady' ? 'steady' : 'loose'
  const strokes = []
  raw.forEach((r, i) => { if (lens[i] > 0) { const S = prepare(r, i, hand, rnd, step); if (S) strokes.push(S) } })
  if (!strokes.length) return

  // The pacing. A stroke's time goes as its length to the 0.72 -- a hand
  // does not take ten times as long over a line ten times as long -- and the
  // gap before it is however far the pen had to travel to get there.
  let t = 0, prev = null
  for (const S of strokes) {
    if (prev) {
      const jump = Math.hypot(S.x[0] - prev.x[prev.n], S.y[0] - prev.y[prev.n])
      t += Math.min(0.26, 0.035 + Math.pow(jump, 0.6) / 42)
    }
    S.t0 = t
    S.dur = Math.max(0.09, Math.min(1.4, Math.pow(S.span, 0.72) / 40))
    t += S.dur
    prev = S
  }
  const pace = Math.max(0.2, Math.min(1.8, (t > SLOW_S ? DRAW_S : SLOW_S) / t))
  for (const S of strokes) { S.t0 *= pace; S.dur *= pace }
  const drawn = t * pace

  const canvas = document.createElement('canvas')
  canvas.id = 'doodle'
  const offCanvas = document.createElement('canvas')
  const s = {
    canvas, offCanvas, ctx: canvas.getContext('2d'),
    off: offCanvas.getContext('2d'),
    strokes, drawn, dim: 1, raf: 0, timer: 0, ratio: 1, k: 1, ox: 0, oy: 0,
    place: m.place || 'center',
    lead: raw[0]?.color || 'chalk',
    ghost: !REDUCE && strokes.length <= GHOST_STROKES,
    t0: performance.now(), fadeAt: Infinity,
  }
  if (!s.ctx || !s.off) return
  document.body.appendChild(canvas)
  s.onResize = () => fit(s)
  window.addEventListener('resize', s.onResize)
  fit(s)

  const hold = Math.max(1, Math.min(600, Number(m.hold) || 20))
  const tick = () => {
    if (live !== s) return
    const t2 = REDUCE ? 1e6 : (performance.now() - s.t0) / 1000
    if (t2 >= s.fadeAt) {
      // The ink dries away in the order it was laid down, which is a
      // drawing being taken off the screen rather than a layer being
      // switched off.
      const f = (t2 - s.fadeAt) / FADE_S
      if (f >= 1.05) return hideDoodle(true)
      s.strokes.forEach((S, i) => {
        S.alpha = (S.base ??= S.alpha) * clamp01(1 - (f * 1.45 - (i / s.strokes.length) * 0.45))
      })
      s.dim = 1
    }
    paint(s, t2)
    if (!REDUCE || t2 < 1e5) s.raf = requestAnimationFrame(tick)
  }

  live = s
  tell(s, true)
  canvas.animate([{ opacity: 0 }, { opacity: 1 }],
                 { duration: 260, easing: 'linear', fill: 'forwards' })
  if (REDUCE) { paint(s, 1e6); s.timer = setTimeout(() => { if (live === s) hideDoodle() }, hold * 1000); return }
  tick()
  s.timer = setTimeout(() => { if (live === s) s.fadeAt = (performance.now() - s.t0) / 1000 },
                       (drawn + hold) * 1000)
  // How long the hand will take. Nothing in the room waits on it; the lab
  // uses it to know when a drawing is finished enough to photograph.
  return drawn
}
