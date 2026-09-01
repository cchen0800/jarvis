import { createRoot } from 'react-dom/client'
import { motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import './os.css'
import Shell, { NAV, SPRING } from './Shell'
import { SCREENS } from './screens'
import StageLayer, { SymbolOverlay } from './stage'
import { useStage, faceState, mood, ackScene } from './api'

const EASE = [0.22, 1, 0.36, 1]

/* bridge.js toggles the class at load; keep it across body-class rewrites. */
const HOSTED = !!(window.webkit?.messageHandlers?.burse)

/* The kinds that take the whole frame. Everything else (os, idle, dashboard)
   is the OS deck itself, and `symbol` is an overlay, never a takeover. */
const TAKEOVER = new Set(['face', 'cards', 'text', 'image', 'url', 'html',
                          'panel', 'black'])

function App() {
  const stage = useStage()
  const state = faceState(stage)

  /* A transient symbol plays over the last real thing, so remember it. */
  const lastShow = useRef({ kind: 'idle', payload: {} })
  if (stage.kind && stage.kind !== 'symbol') lastShow.current = stage
  const shown = stage.kind === 'symbol' ? lastShow.current : stage
  const p = shown.payload || {}

  /* A card-sized panel sits ON the deck, not over it. The native layer draws
     the page; this page keeps showing whatever was up. Half and full take
     the screen, so the backdrop steps in for those. */
  const smallPanel = shown.kind === 'panel'
    && ['tiny', 'card'].includes(p.size || 'card') && !p.w
  const takeover = TAKEOVER.has(shown.kind) && !smallPanel ? shown.kind : null

  /* Which OS screen. It comes from:
     1. The server. POST /tv/show {"kind":"os","payload":{"screen":"money"}}:
        the brain switches the screen as part of answering.
     2. `dashboard`, which pins the tiles: the tiles ARE the home screen.
     3. The number keys, for driving it from a keyboard while building.
     4. A click on the bar at the bottom, for driving it from a desk.
     The last two set `override`, which the effect below drops the moment the
     brain publishes a screen of its own: a hand-picked screen must not
     outlive the answer that replaces it. */
  const [override, setOverride] = useState(null)
  const fromStage = shown.kind === 'os' ? shown.payload?.screen
    : shown.kind === 'dashboard' ? 'home' : null
  const screen = (SCREENS[override] && override) || (SCREENS[fromStage] && fromStage) || 'home'

  useEffect(() => { setOverride(null) }, [fromStage])

  /* The cursor is hidden for the TV, but a moving mouse is a person at a
     desk: show it while it moves, hide it again a few seconds after it
     stops. On the TV nothing moves the mouse, so nothing changes there. */
  useEffect(() => {
    let t
    const wake = () => {
      document.body.classList.add('pointer-live')
      clearTimeout(t)
      t = setTimeout(() => document.body.classList.remove('pointer-live'), 4000)
    }
    window.addEventListener('mousemove', wake)
    return () => { clearTimeout(t); window.removeEventListener('mousemove', wake) }
  }, [])

  useEffect(() => {
    const key = (e) => {
      const i = Number(e.key)
      if (i >= 1 && i <= NAV.length) setOverride(NAV[i - 1].id)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  /* The ack: after every commit, tell the server what this page actually
     drew. /tv/report compares it to what was published, so "Systems is up"
     becomes a checked fact. Rides the version, so an act or a mark confirms
     the version it rode in on too. */
  /* How many frames this page is actually getting, measured where it matters.
     Chris said the animation freezes. Every number I could read from outside
     was healthy: the feed moved, the logs were clean, macOS said the window
     was visible. None of those need a frame. This does: it counts animation
     frames over the last second and rides out on the ack, so "is the TV
     drawing?" becomes a number instead of an argument. 60 is a healthy panel,
     single digits is the freeze, and 0 with a live feed is a page that is
     being given no frames at all. */
  const fps = useRef(0)
  useEffect(() => {
    let n = 0, t0 = performance.now(), live = true
    const tick = () => {
      if (!live) return
      n += 1
      const dt = performance.now() - t0
      if (dt >= 1000) { fps.current = Math.round((n * 1000) / dt); n = 0; t0 += dt }
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
    return () => { live = false }
  }, [])

  useEffect(() => {
    if (!stage.version) return
    ackScene({ version: stage.version, kind: stage.kind,
               screen: takeover || screen, ok: true, fps: fps.current })
  }, [stage.version, stage.kind, takeover, screen])

  /* The ack only fires when the scene changes, and a frozen screen is one
     that is not changing, so the number would arrive exactly never. Send it
     on its own clock too. */
  useEffect(() => {
    const id = setInterval(() => {
      if (stage.version) {
        ackScene({ version: stage.version, kind: stage.kind,
                   screen: takeover || screen, ok: true, fps: fps.current })
      }
    }, 15000)
    return () => clearInterval(id)
  }, [stage.version, stage.kind, takeover, screen])

  /* The gradient's mood follows the real hour, so the room's colour is the
     room's colour and nobody sets it. body carries it because the gradient is
     fixed to the viewport, outside the scaled frame. The night shade rides
     the same clock: this screen holds still for hours on an OLED, so the
     dark hours run it dimmer. */
  const [moodNow, setMoodNow] = useState(mood())
  useEffect(() => {
    const paint = () => {
      setMoodNow(mood())
      document.body.className = `sky-${mood()}${state === 'speaking' ? ' speaking' : ''}`
        + (HOSTED ? ' native-panel' : '')
    }
    paint()
    const id = setInterval(paint, 60000)
    return () => clearInterval(id)
  }, [state])

  /* The very first pod set appears without an entrance: a page mounted while
     its tab is backgrounded never gets a frame to animate on, and an entrance
     from opacity 0 would stick there. Above the early return, because a hook
     below one runs conditionally and React refuses that. */
  const first = useRef(true)
  useEffect(() => { first.current = false }, [])

  /* Off is off: a lit screen while the switch is off is the room lying. */
  if (stage.powerOn === false) return <div className="stage-black" />

  const { Comp, where } = SCREENS[screen]

  return (
    <>
      {takeover ? (
        <StageLayer s={shown} state={state} />
      ) : (
        <Shell screen={screen} state={state} where={where} onPick={setOverride}>
          <motion.div key={screen} className={`pods${screen === 'home' ? ' home-pods' : ''}`}
            initial={first.current ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ ...SPRING, opacity: { duration: 0.26, ease: EASE } }}>
            <Comp state={state} />
          </motion.div>
        </Shell>
      )}
      {stage.kind === 'symbol' && <SymbolOverlay p={stage.payload || {}} />}
      {moodNow === 'night' && <div className="night-shade" />}
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
