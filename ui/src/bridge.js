/* ===========================================================================
   THE BRIDGE: the one channel to BurseStage.app.

   Ported from web/stage.html when the wireframe retired and the OS became the
   only stage page. Everything here is imperative on purpose: acts, marks and
   the native panel must fire exactly once per id, whether or not React is
   mid-render, so they hang off the feed itself rather than off a component.

   Absent in an ordinary browser, which is why every call goes through
   native() and every caller has a fallback.
   =========================================================================== */
import { showDoodle, hideDoodle } from './doodle'
import { showShapes, hideShapes } from './shape'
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
const ACT_CURSOR_KEY = 'burse-last-act-v1'
let lastAct = 0
let lastActEpoch = ""

/* The stage page itself can reload while the native panel and the server keep
   running. The room retains twelve acts to bridge missed polls, so forgetting
   this cursor on reload would perform all twelve again. Persist before
   dispatch for at-most-once effects: after an ambiguous crash, declining to
   repeat a click is safer than silently clicking twice. */
try {
  const saved = JSON.parse(localStorage.getItem(ACT_CURSOR_KEY) || '{}')
  lastActEpoch = String(saved.epoch || '')
  lastAct = Math.max(0, Number(saved.id) || 0)
} catch { /* storage can be disabled; the live page still deduplicates */ }

function rememberAct(epoch, id) {
  lastActEpoch = epoch
  lastAct = id
  try { localStorage.setItem(ACT_CURSOR_KEY, JSON.stringify({ epoch, id })) }
  catch { /* see above */ }
}

function act(a) {
  if (a.do === 'scroll') return native({ action: 'panelScroll', to: a.to, amount: a.amount })
  if (a.do === 'read') return native({ action: 'panelRead' })
  if (a.do === 'click') return native({ action: 'panelClick', ref: a.ref, expect: a.expect,
                                        expectURL: a.expect_url,
                                        orderSelector: a.order_selector,
                                        expectOrder: a.expect_order, id: a.id })
  if (a.do === 'type') {
    return native({ action: 'panelType', ref: a.ref, expect: a.expect,
                    expectURL: a.expect_url, text: a.text, enter: a.enter, id: a.id })
  }
  if (a.do === 'media') return native({ action: 'panelMedia', verb: a.verb, seconds: a.seconds, id: a.id })
  if (a.do === 'nav') return native({ action: 'panelNav', how: a.how, id: a.id })
  /* The hands. One line each; the shapes are decided in server.py and read
     in StageWindow.swift, and this only carries them across. */
  if (a.do === 'key') return native({ action: 'panelKey', keys: a.keys, text: a.text, id: a.id })
  if (a.do === 'peek') return native({ action: 'panelPeek', x: a.x, y: a.y, id: a.id })
  if (a.do === 'click_at') return native({ action: 'panelClickAt', x: a.x, y: a.y,
                                           expect: a.expect, expectURL: a.expect_url, id: a.id })
  if (a.do === 'hover') return native({ action: 'panelHover', x: a.x, y: a.y, id: a.id })
  if (a.do === 'shot') return native({ action: 'panelShot', width: a.width, id: a.id })
  if (a.do === 'wait') return native({ action: 'panelWait', text: a.text, url: a.url, seconds: a.seconds, id: a.id })
  if (a.do === 'find') return native({ action: 'panelFind', text: a.text, id: a.id })
  if (a.do === 'scroll_to') return native({ action: 'panelScrollTo', ref: a.ref, text: a.text, id: a.id })
  if (a.do === 'scroll_run') return native({ action: 'panelScrollRun', rate: a.rate, id: a.id })
  if (a.do === 'scroll_stop') return native({ action: 'panelScrollStop', id: a.id })
  if (a.do === 'zoom') return native({ action: 'panelZoom', level: a.level, id: a.id })
  if (a.do === 'select') return native({ action: 'panelSelect', ref: a.ref, expect: a.expect,
                                        expectURL: a.expect_url, option: a.option, id: a.id })
  if (a.do === 'note') return native({ action: 'panelNote', text: a.text })
  if (a.do === 'dom') return native({ action: 'panelDom', selector: a.selector, id: a.id })
  if (a.do === 'silence') return native({ action: 'panelSilence', on: a.on, id: a.id })
  if (a.do === 'hints') return native({ action: 'panelHints', on: a.on, js: a.js, id: a.id })
}

/* --- marks ---------------------------------------------------------------
   Native when the app is hosting us, SVG when it is not, so a mark written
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

function mark(m) {
  /* A drawing is Jarvis drawing, not a mark on something the panel shows, so
     both hands go before the native check: one renderer draws them on the TV
     and in the simulator alike. Freehand is homectl/doodle.py, three
     dimensions is homectl/shape.py; only one is ever up. */
  if (m.strokes) { hideShapes(true); return showDoodle(m) }
  if (m.objects) { hideDoodle(true); return showShapes(m) }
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
const TAKES_THE_SCREEN = new Set(['panel', 'url', 'html', 'image', 'text', 'answer',
                                  'black'])

export function sideEffects(s) {
  try {
    if (s.mark && s.mark.id !== lastMark) { lastMark = s.mark.id; mark(s.mark) }
    /* Every act with an id above the last one run, in order. The room keeps
       the last few, because two acts inside one poll used to leave only the
       second, and the first was a key press nobody ever answered. */
    const acts = (s.acts && s.acts.length ? s.acts : (s.act ? [s.act] : []))
    /* The room restarted: its ids begin again at one. Equality matters too:
       a client that last ran id 1 must run the new process's id 1. An epoch
       gives each process an exact identity; the numeric check remains only
       for a rolling deploy from an older server. */
    const epoch = acts.length ? (acts[acts.length - 1].epoch || "") : ""
    if (epoch && epoch !== lastActEpoch) {
      rememberAct(epoch, 0)
    } else if (!epoch && acts.length && acts[acts.length - 1].id < lastAct) {
      lastAct = 0
    }
    for (const a of acts) {
      if (a.id > lastAct) {
        rememberAct(epoch, a.id)
        act(a)
      }
    }
    /* A drawing comes down the moment Chris asks for something. It can hold
       for ten minutes over the deck, and a page he asked for must not have
       a torus turning over it. */
    if (TAKES_THE_SCREEN.has(s.kind)) { hideShapes(); hideDoodle() }
    syncPanel(s)
  } catch (e) {
    trouble('sideEffects', e)
  }
}
