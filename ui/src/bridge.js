/* ===========================================================================
   THE BRIDGE: the one channel to BurseStage.app.

   Ported from web/stage.html when the wireframe retired and the OS became the
   only stage page. Everything here is imperative on purpose: acts, marks and
   the native panel must fire exactly once per id, whether or not React is
   mid-render, so they hang off the feed itself rather than off a component.

   Absent in an ordinary browser, which is why every call goes through
   native() and every caller has a fallback.
   =========================================================================== */
import { showScene, hideScene } from './scene'
import { TOKEN } from './api'

export const NATIVE = !!(window.webkit?.messageHandlers?.burse)
document.body.classList.toggle('native-panel', NATIVE)

export function native(msg) {
  if (NATIVE) window.webkit.messageHandlers.burse.postMessage(msg)
}

/* Say what went wrong out loud. A page that fails silently is
   indistinguishable from a room with nothing to say. */
export function trouble(where, e) {
  try {
    native({ action: 'trouble', where,
             why: String((e && (e.stack || e.message)) || e).slice(0, 300) })
  } catch { /* the reporter must never be the thing that throws */ }
}
window.addEventListener('error', (e) => trouble('window', e.error || e.message))

/* The app needs to talk back to homectl to say what the panel is showing, and
   it has no token of its own. This page was served with one already in it, so
   hand it over rather than keeping a second copy in a plist. */
native({ action: 'hello', base: location.origin, token: TOKEN })

/* --- acts ----------------------------------------------------------------
   Things done TO the page, not shown on it. Firing on the id rather than the
   version stops one scroll repeating on every reconnect. */
let lastAct = 0

function act(a) {
  if (a.do === 'scroll') return native({ action: 'panelScroll', to: a.to, amount: a.amount })
  if (a.do === 'read') return native({ action: 'panelRead' })
  if (a.do === 'click') return native({ action: 'panelClick', ref: a.ref, expect: a.expect, id: a.id })
  if (a.do === 'type') {
    return native({ action: 'panelType', ref: a.ref, expect: a.expect,
                    text: a.text, enter: a.enter, id: a.id })
  }
  if (a.do === 'media') return native({ action: 'panelMedia', verb: a.verb, seconds: a.seconds, id: a.id })
  if (a.do === 'nav') return native({ action: 'panelNav', how: a.how, id: a.id })
}

/* --- marks ---------------------------------------------------------------
   Native when the app is hosting us, SVG when it is not, so a doodle written
   for the TV is visible in the simulator. */
let lastMark = 0
const SVGNS = 'http://www.w3.org/2000/svg'
let inkEl = null

function ink() {
  if (inkEl) return inkEl
  inkEl = document.createElementNS(SVGNS, 'svg')
  inkEl.setAttribute('id', 'ink')
  inkEl.setAttribute('viewBox', '0 0 1000 1000')
  inkEl.setAttribute('preserveAspectRatio', 'none')
  document.body.appendChild(inkEl)
  return inkEl
}

function inkFallback(m) {
  /* x/y/w/h are fractions with a top-left origin, matching the native side.
     The viewBox is 1000x1000 and does not preserve ratio, so a fraction maps
     straight onto it and stays correct at any window size. */
  const X = (m.x ?? 0.35) * 1000, Y = (m.y ?? 0.4) * 1000
  const W = (m.w ?? 0.3) * 1000, H = (m.h ?? 0.2) * 1000
  const pad = 14
  const x = X - pad, y = Y - pad, w = W + pad * 2, h = H + pad * 2
  const el = (name, attrs) => {
    const n = document.createElementNS(SVGNS, name)
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v)
    return n
  }
  let node
  switch (m.shape) {
    case 'box':
      node = el('rect', { x, y, width: w, height: h, rx: 10 }); break
    case 'underline':
      node = el('path', { d: `M${x} ${y + h} Q${x + w / 2} ${y + h + 16} ${x + w} ${y + h - 4}` })
      break
    case 'arrow':
      node = el('path', { d: `M${x - 150} ${y + h + 90} Q${x - 90} ${y + h / 2} ${x - 8} ${y + h / 2}`
                           + ` M${x - 30} ${y + h / 2 - 14} L${x - 8} ${y + h / 2} L${x - 26} ${y + h / 2 + 20}` })
      break
    case 'point':
      node = el('circle', { cx: x + w / 2, cy: y + h + 24, r: 12 })
      node.classList.add('dot'); break
    default:
      node = el('ellipse', { cx: x + w / 2, cy: y + h / 2, rx: w / 2, ry: h / 2 })
  }
  node.classList.add('draw')
  ink().appendChild(node)

  let text = null
  if (m.label) {
    text = el('text', { x: x + w / 2, y: y - 14 })
    text.textContent = m.label
    ink().appendChild(text)
  }
  const hold = Math.max(1, Math.min(30, Number(m.hold) || 6)) * 1000
  setTimeout(() => {
    for (const n of [node, text]) if (n) n.classList.add('gone')
    setTimeout(() => { for (const n of [node, text]) n?.remove() }, 400)
  }, hold)
}

/* --- doodles: his own hand ------------------------------------------------
   A freehand doodle is Jarvis drawing, not a mark on something the panel
   shows, so it is drawn by this page on the TV and in the simulator alike:
   one renderer, the same drawing everywhere, nothing native to keep in step.
   The server already reduced the strokes to path data and nothing else
   (homectl/doodle.py), so `d` goes straight onto the attribute.

   Motion: each stroke draws itself for as long as a hand would take, length
   over speed, and starts when the one before it ends. Linear, because a
   moving pen is constant motion. The animation is CSS, so it holds up while
   the page is busy. Reduced motion draws the whole thing at once. */
let doodleEl = null
const REDUCE = !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
const DRAW_S = 8   // the whole drawing appears inside this, however many strokes

function doodleSvg() {
  if (doodleEl) return doodleEl
  doodleEl = document.createElementNS(SVGNS, 'svg')
  doodleEl.setAttribute('id', 'doodle')
  /* A square that fits the screen, centred. `meet` keeps his circles round
     on a 16:9 panel; the price is that a doodle cannot reach the far edges,
     which is where nothing should be drawn anyway. */
  doodleEl.setAttribute('viewBox', '0 0 100 100')
  doodleEl.setAttribute('preserveAspectRatio', 'xMidYMid meet')
  document.body.appendChild(doodleEl)
  return doodleEl
}

function inkDoodle(m) {
  const svg = doodleSvg()
  const g = document.createElementNS(SVGNS, 'g')
  g.classList.add('sketch')
  svg.appendChild(g)
  /* Two passes: measure every stroke first, so the whole drawing can be
     paced to finish inside DRAW_S however many strokes it has. A hundred
     strokes at a hand's pace would take a minute; Chris glances, he does
     not wait. */
  const paths = []
  for (const s of m.strokes || []) {
    const p = document.createElementNS(SVGNS, 'path')
    p.setAttribute('d', s.d)
    p.classList.add(`c-${s.color || 'chalk'}`)
    /* Width in path units, like everything else on this path. The model
       thinks in pixels at roughly 10 px a unit; one space for widths and
       dashes is what keeps the engines agreeing. */
    p.setAttribute('stroke-width', String((s.width || 5) / 10))
    const filled = !!s.fill
    if (filled) {
      p.classList.add(`f-${s.fill}`)
      p.style.fillOpacity = String(s.opacity ?? 1)
    }
    g.appendChild(p)
    let len = 60
    try { len = p.getTotalLength() } catch { /* a degenerate path still draws */ }
    paths.push({ p, len, filled, opacity: s.opacity ?? 1 })
  }
  let t = 0
  if (!REDUCE) {
    const natural = paths.map(({ len }) => Math.max(0.12, Math.min(1.1, len / 90)))
    const total = natural.reduce((a, b) => a + b, 0)
    const pace = Math.min(1, DRAW_S / Math.max(total, 0.001))
    paths.forEach(({ p, len, filled, opacity }, i) => {
      const dur = natural[i] * pace
      /* Hidden until its turn: dash and gap each the path's own length,
         offset by one length, then the offset runs to zero. The numbers are
         per stroke, so this is WAAPI rather than a stylesheet keyframe, and
         `both` keeps the hidden state through the delay. The first version
         used pathLength="100" with a fixed 100-unit dash: Chrome normalises
         that, WebKit does not, and under non-scaling-stroke it measures
         dashes in screen pixels, so the TV showed permanent dashes. */
      p.style.strokeDasharray = String(len)
      p.style.strokeDashoffset = String(len)
      if (filled) p.style.fillOpacity = '0'   // ink first, wash after
      const draw = p.animate(
        [{ strokeDashoffset: String(len) }, { strokeDashoffset: '0' }],
        { duration: dur * 1000, delay: t * 1000, easing: 'linear', fill: 'both' })
      draw.onfinish = () => {
        /* A path with no dash array cannot be dashed anywhere. */
        p.style.strokeDasharray = 'none'
        p.style.strokeDashoffset = '0'
        draw.cancel()
        if (filled) {
          const wash = p.animate(
            [{ fillOpacity: '0' }, { fillOpacity: String(opacity) }],
            { duration: 320, easing: 'cubic-bezier(0.23,1,0.32,1)', fill: 'both' })
          wash.onfinish = () => { p.style.fillOpacity = String(opacity); wash.cancel() }
        }
      }
      t += dur
    })
  }
  if (m.caption) {
    const text = document.createElementNS(SVGNS, 'text')
    text.setAttribute('x', '50')
    text.setAttribute('y', '96')
    text.textContent = m.caption
    if (!REDUCE) text.style.animation = `doodleFade .35s cubic-bezier(0.23,1,0.32,1) ${t.toFixed(2)}s both`
    g.appendChild(text)
  }
  const hold = Math.max(1, Math.min(60, Number(m.hold) || 10)) * 1000
  setTimeout(() => {
    g.classList.add('gone')
    setTimeout(() => g.remove(), 400)
  }, hold + t * 1000)
}

function mark(m) {
  /* A scene, before the native check for the same reason a doodle is: it is
     Jarvis drawing rather than a mark on something the panel shows, so one
     renderer draws it on the TV and in the simulator alike. */
  if (m.steps) return showScene(m)
  if (m.strokes) return inkDoodle(m)
  if (NATIVE) return native({ action: 'doodle', ...m })
  if (m.text) return   // finding an element by its words needs the app
  inkFallback(m)
}

/* --- the native panel ----------------------------------------------------
   The panel carries WHEN it was asked for, not only what was asked for. The
   signature guard stops a mark restarting a running deck; for the panel that
   was wrong, because the page navigates on its own and a repeat request has
   to read as new. `at` moves only when something actually asks for a screen,
   never when an act rides past, so it separates the two. */
let panelUp = false
let lastSig = ""

export function panelIsUp() { return panelUp }

function syncPanel(s) {
  const p = s.payload || {}
  if (s.kind !== "panel") {
    // Leaving the panel has to tear down the native layer. It draws over the
    // whole window, so a panel left up would hide every kind that follows.
    if (panelUp) { native({ action: "panelHide" }); panelUp = false }
    lastSig = ""
    return
  }
  const sig = s.kind + "|" + JSON.stringify(p) + (s.kind === "panel" ? "|" + s.at : "")
  if (sig === lastSig) return
  lastSig = sig
  native({ action: "panel", src: p.src || p.url || "", size: p.size || "card",
           at: p.at, x: p.x, y: p.y, w: p.w, h: p.h })
  panelUp = true
}

/* Every state the feed delivers passes through here once, before React sees
   it. api.js calls this from its dispatch. */
const TAKES_THE_SCREEN = new Set(['panel', 'url', 'html', 'image', 'text',
                                  'black'])

export function sideEffects(s) {
  try {
    if (s.mark && s.mark.id !== lastMark) { lastMark = s.mark.id; mark(s.mark) }
    if (s.act && s.act.id !== lastAct) { lastAct = s.act.id; act(s.act) }
    /* A scene comes down the moment Chris asks for something. A doodle can
       ride over a page for a few seconds because it is a few strokes; a lit
       coordinate plane holds for a minute and owns the whole frame. */
    if (TAKES_THE_SCREEN.has(s.kind)) hideScene()
    syncPanel(s)
  } catch (e) {
    trouble('sideEffects', e)
  }
}
