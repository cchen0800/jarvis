/* --- his other hand: mathematics that draws itself ------------------------
   Chris, 2026-09-02, having seen a first attempt in 3D: "no I want animations
   that look more like 3blue1brown animations."

   So this is Manim's language, not a game engine's. The server hands over a
   list of steps and nothing else (homectl/scene.py): what is in the picture
   and in what order. Everything that makes it look like anything is here.

   Three things carry the whole style, and all three are taken from Manim's
   own source rather than from memory of the videos:

   1. `smooth` is a sigmoid with inflection 10, NOT a cubic ease. It sits far
      longer at both ends of a move than a browser easing does, and that one
      curve is most of why those videos feel the way they do.
   2. The palette is the real one out of manimlib/default_config.yml, at the
      C weight the videos mostly use, on a near-black ground.
   3. Two moves do the work. Things DRAW THEMSELVES on, and one thing MORPHS
      into another rather than being cut to.

   It is SVG, like the doodle, and for the same reasons: one renderer draws
   it on the television and in the simulator alike, the TV's WebKit is good
   at it, and nothing here has to be kept in step with a native layer. */

/* Manim's rate function, exactly. manim/utils/rate_functions.py:
     error  = sigmoid(-inflection / 2)
     smooth = (sigmoid(inflection * (t - .5)) - error) / (1 - 2 * error) */
const INFLECTION = 10
const sig = (x) => 1 / (1 + Math.exp(-x))
const ERR = sig(-INFLECTION / 2)
export const smooth = (t) =>
  Math.min(Math.max((sig(INFLECTION * (t - 0.5)) - ERR) / (1 - 2 * ERR), 0), 1)

/* manimlib/default_config.yml, at the C weight. Yellow is the D weight
   because YELLOW_C is pure #FFFF00, which on a bedroom television at night
   is a lamp rather than a colour. */
const INK = {
  blue: '#58C4DD', teal: '#5CD0B3', green: '#83C167', yellow: '#F4D345',
  gold: '#F0AC5F', red: '#FC6255', maroon: '#C55F73', purple: '#9A72AC',
  pink: '#D147BD', grey: '#BBBBBB', white: '#FFFFFF',
}
const GROUND = '#0E1525'

/* Manim's frame: 8 units tall, 16:9 wide, y upwards. */
const FRAME_H = 8
const FRAME_W = 14.22
const SVGNS = 'http://www.w3.org/2000/svg'

/* A stroke width of 4 is Manim's default, over a frame 8 units tall on a
   1080-line screen: about 0.03 of a unit. Everything is stated in units so
   the picture is identical at any size. */
const UNIT = 0.0075
const REDUCE = !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/* Pacing. Manim plays one thing at a time and lets it land; a scene that
   fires everything at once is a slide, not an animation. Each step gets a
   beat, and the whole build is squeezed to fit BUILD_S however many steps
   there are, because Chris glances at this, he does not sit through it. */
const STEP_S = 1.15
const BUILD_S = 13
const FADE_S = 0.7

let live = null

export function sceneIsUp() { return !!live }

function el(name, attrs) {
  const n = document.createElementNS(SVGNS, name)
  for (const k in attrs) n.setAttribute(k, attrs[k])
  return n
}

const fmt = (p) => `${p[0].toFixed(3)} ${(-p[1]).toFixed(3)}`

/* Points to path data, with a gap wherever the server could not compute one.
   A break in a curve is drawn as a break, the way Manim draws a
   discontinuity, rather than as a line across the screen to nowhere. */
function pathOf(points) {
  let d = ''
  let pen = false
  for (const p of points) {
    if (!p || p.length !== 2) { pen = false; continue }
    d += (pen ? ' L' : ' M') + fmt(p)
    pen = true
  }
  return d.trim()
}

function teardown(s) {
  cancelAnimationFrame(s.raf)
  clearTimeout(s.timer)
  s.root.remove()
}

export function hideScene(immediate = false) {
  if (!live) return
  const s = live
  live = null
  if (immediate || REDUCE) return teardown(s)
  s.root.animate([{ opacity: 1 }, { opacity: 0 }],
                 { duration: FADE_S * 1000, easing: 'linear', fill: 'forwards' })
  setTimeout(() => teardown(s), FADE_S * 1000)
}

export function showScene(m) {
  hideScene(true)
  const steps = Array.isArray(m.steps) ? m.steps : []
  if (!steps.length) return

  const root = document.createElement('div')
  root.id = 'scene'
  /* A corner, not the screen. Chris, 2026-09-02: "make the animations more
     at the bottom corner or top right and keep the center visible, cause
     there's good stuff in the center." The deck keeps the middle. */
  root.dataset.corner = m.corner || 'bottom-right'
  const svg = el('svg', {
    viewBox: `${-FRAME_W / 2} ${-FRAME_H / 2} ${FRAME_W} ${FRAME_H}`,
    preserveAspectRatio: 'xMidYMid slice',
  })
  root.appendChild(svg)
  document.body.appendChild(root)

  const built = steps.map((step, i) => draw(svg, step, i)).filter(Boolean)
  if (!built.length) { root.remove(); return }

  if (m.caption) {
    const cap = document.createElement('div')
    cap.id = 'scene-caption'
    cap.textContent = m.caption
    root.appendChild(cap)
  }

  /* Squeezed to fit, never stretched: two steps take two beats, twenty take
     the same thirteen seconds as twelve would. */
  const beat = Math.min(STEP_S, BUILD_S / built.length)
  const s = { root, svg, built, beat, t0: performance.now(), raf: 0, timer: 0 }

  const frame = () => {
    if (live !== s) return
    const t = (performance.now() - s.t0) / 1000
    for (let i = 0; i < s.built.length; i++) {
      const at = i * s.beat
      const p = REDUCE ? 1 : Math.max(0, Math.min(1, (t - at) / (s.beat * 1.6)))
      s.built[i].play(smooth(p), t)
    }
    s.raf = requestAnimationFrame(frame)
  }

  live = s
  root.animate([{ opacity: 0 }, { opacity: 1 }],
               { duration: 400, easing: 'linear', fill: 'forwards' })
  frame()

  const hold = Math.max(1, Math.min(600, Number(m.hold) || 40)) * 1000
  s.timer = setTimeout(() => { if (live === s) hideScene() }, hold)
}

/* --- the steps ------------------------------------------------------------
   Each returns { play(p, t) } where p is the eased 0..1 of its own arrival
   and t is the scene's clock, so a thing can keep moving after it has
   arrived. Everything is built once; nothing is created per frame. */
function draw(svg, step, index) {
  const ink = INK[step.color] || INK.white
  const w = (step.width || 4) * UNIT
  const g = el('g', {})
  svg.appendChild(g)

  const stroke = (d, attrs) => {
    const p = el('path', {
      d, fill: 'none', stroke: ink, 'stroke-width': w,
      'stroke-linecap': 'round', 'stroke-linejoin': 'round', ...attrs,
    })
    g.appendChild(p)
    return p
  }

  /* Create, in Manim's sense: the outline draws itself on. The dash length
     is the path's own measured length, so a long curve and a short one draw
     at the same speed rather than in the same time. */
  const drawOn = (paths) => {
    const lens = paths.map((p) => {
      let l = 1
      try { l = p.getTotalLength() || 1 } catch { /* degenerate */ }
      p.setAttribute('stroke-dasharray', `${l} ${l}`)
      p.setAttribute('stroke-dashoffset', String(l))
      return l
    })
    return (p) => paths.forEach((path, i) => {
      path.setAttribute('stroke-dashoffset', String(lens[i] * (1 - p)))
    })
  }

  switch (step.kind) {
    case 'axes': {
      const [x0, x1] = step.x, [y0, y1] = step.y
      const bits = [stroke(`M${fmt([x0, 0])} L${fmt([x1, 0])}`),
                    stroke(`M${fmt([0, y0])} L${fmt([0, y1])}`)]
      // Ticks, small and quiet: they say the plane has a scale without
      // asking to be read.
      let d = ''
      for (let x = Math.ceil(x0); x <= x1; x++) if (x) d += ` M${fmt([x, -0.09])} L${fmt([x, 0.09])}`
      for (let y = Math.ceil(y0); y <= y1; y++) if (y) d += ` M${fmt([-0.09, y])} L${fmt([0.09, y])}`
      if (d) bits.push(stroke(d.trim(), { 'stroke-width': w * 0.7 }))
      const run = drawOn(bits)
      return { play: run }
    }
    case 'grid': {
      const [x0, x1] = step.x, [y0, y1] = step.y
      const st = step.step || 1
      const lines = []
      for (let x = Math.ceil(x0 / st) * st; x <= x1; x += st) lines.push([[x, y0], [x, y1]])
      for (let y = Math.ceil(y0 / st) * st; y <= y1; y += st) lines.push([[x0, y], [x1, y]])
      const paths = lines.map(([a, b]) =>
        stroke(`M${fmt(a)} L${fmt(b)}`, { 'stroke-width': w * 0.55, opacity: 0.55 }))
      const run = drawOn(paths)
      const M = step.matrix
      return {
        play: (p) => {
          run(p)
          /* The one 3Blue1Brown move everybody recognises: the plane itself
             is transformed. The matrix eases in from the identity AFTER the
             grid has finished drawing, so the two reads are separate. */
          if (!M) return
          const q = smooth(Math.max(0, Math.min(1, (p - 0.65) / 0.35)))
          const a = 1 + (M[0] - 1) * q, b = M[1] * q
          const c = M[2] * q, d = 1 + (M[3] - 1) * q
          // SVG's y runs down, so the matrix is mirrored on the way in.
          g.setAttribute('transform', `matrix(${a} ${-c} ${-b} ${d} 0 0)`)
        },
      }
    }
    case 'graph': {
      const path = stroke(pathOf(step.points))
      const run = drawOn([path])
      return { play: run }
    }
    case 'line':
    case 'vector': {
      const [a, b] = [step.from, step.to]
      const shaft = stroke(`M${fmt(a)} L${fmt(b)}`)
      const bits = [shaft]
      let head = null
      if (step.kind === 'vector') {
        head = el('path', { fill: ink, d: arrowHead(a, b, w) })
        g.appendChild(head)
        head.setAttribute('opacity', '0')
      }
      const run = drawOn(bits)
      return {
        play: (p) => {
          run(p)
          // The head lands when the shaft arrives, not alongside it: an
          // arrowhead floating ahead of its own line reads as a bug.
          if (head) head.setAttribute('opacity', String(p > 0.92 ? 1 : 0))
        },
      }
    }
    case 'dot': {
      const c = el('circle', { cx: step.at[0], cy: -step.at[1], r: step.r || 0.08, fill: ink })
      g.appendChild(c)
      const label = step.label ? text(g, step.label, [step.at[0] + 0.2, step.at[1] + 0.22], ink, 0.3) : null
      return {
        play: (p) => {
          // GrowFromCenter, with the small overshoot Manim's smooth gives.
          c.setAttribute('r', String((step.r || 0.08) * p))
          if (label) label.setAttribute('opacity', String(Math.max(0, (p - 0.5) * 2)))
        },
      }
    }
    case 'circle': {
      const r = step.r
      const c = el('circle', {
        cx: step.at[0], cy: -step.at[1], r,
        fill: step.fill ? ink : 'none', 'fill-opacity': step.fill ? 0.18 : 0,
        stroke: ink, 'stroke-width': w,
      })
      g.appendChild(c)
      const len = 2 * Math.PI * r
      c.setAttribute('stroke-dasharray', `${len} ${len}`)
      return { play: (p) => c.setAttribute('stroke-dashoffset', String(len * (1 - p))) }
    }
    case 'polygon': {
      const pts = step.points
      const d = pathOf(pts) + (pts.length > 2 ? ' Z' : '')
      const path = stroke(d, {
        fill: step.fill ? ink : 'none', 'fill-opacity': 0,
      })
      const run = drawOn([path])
      return {
        play: (p) => {
          run(p)
          if (step.fill) path.setAttribute('fill-opacity', String(0.18 * Math.max(0, (p - 0.6) * 2.5)))
        },
      }
    }
    case 'label': {
      const t = text(g, step.text, step.at, ink, step.size || 0.34)
      /* Write, in Manim's sense: it appears a letter at a time rather than
         fading in as a block. Done with a clip rather than by splitting the
         string, so it works with any script and costs one attribute. */
      const clip = el('clipPath', { id: `wipe${index}` })
      const box = el('rect', { x: step.at[0] - 0.1, y: -step.at[1] - 0.6, width: 0, height: 1.2 })
      clip.appendChild(box)
      g.appendChild(clip)
      t.setAttribute('clip-path', `url(#wipe${index})`)
      const wide = step.text.length * (step.size || 0.34) * 0.75 + 0.2
      return { play: (p) => box.setAttribute('width', String(wide * p)) }
    }
    case 'morph': {
      const path = stroke(pathOf(step.from))
      return {
        play: (p) => {
          const a = step.from, b = step.to
          const now = a.map((q, i) => [q[0] + (b[i][0] - q[0]) * p,
                                       q[1] + (b[i][1] - q[1]) * p])
          path.setAttribute('d', pathOf(now))
        },
      }
    }
    default:
      g.remove()
      return null
  }
}

function text(g, str, at, ink, size) {
  const t = el('text', {
    x: at[0], y: -at[1], fill: ink, 'font-size': size,
    'font-family': 'Georgia, "Times New Roman", serif',
    'text-anchor': 'start', 'dominant-baseline': 'middle',
  })
  t.textContent = str
  g.appendChild(t)
  return t
}

function arrowHead(a, b, w) {
  const dx = b[0] - a[0], dy = b[1] - a[1]
  const len = Math.hypot(dx, dy) || 1
  const ux = dx / len, uy = dy / len
  const size = Math.max(w * 7, 0.16)
  const tip = [b[0], b[1]]
  const back = [b[0] - ux * size, b[1] - uy * size]
  const left = [back[0] - uy * size * 0.45, back[1] + ux * size * 0.45]
  const right = [back[0] + uy * size * 0.45, back[1] - ux * size * 0.45]
  return `M${fmt(tip)} L${fmt(left)} L${fmt(right)} Z`
}

export { GROUND }
