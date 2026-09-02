import { createRoot } from 'react-dom/client'
import { useEffect, useRef, useState } from 'react'
import './os.css'
import Circle from './Circle'
import Settings from './Settings'
import StageLayer, { SymbolOverlay } from './stage'
import { useStage, faceState, ackScene } from './api'

/* ===========================================================================
   THE STAGE, BARE.

   One screen: a circle on black. It breathes when idle and swells while
   Jarvis speaks. A faint gear in the corner opens settings. That is all the
   chrome there is.

   Everything else on this screen is something Jarvis was asked to show (a
   text card, an image, a web page, the browser panel) and it takes the whole
   frame while it is up, then hands back to the circle.
   =========================================================================== */

/* The kinds that take the whole frame. `symbol` is an overlay, never a
   takeover, and every other kind (idle, face, os, dashboard) is the circle. */
const TAKEOVER = new Set(['cards', 'text', 'image', 'url', 'html', 'panel', 'black'])

function App() {
  const stage = useStage()
  const state = faceState(stage)
  const [settings, setSettings] = useState(false)

  /* A transient symbol plays over the last real thing, so remember it. */
  const lastShow = useRef({ kind: 'idle', payload: {} })
  if (stage.kind && stage.kind !== 'symbol') lastShow.current = stage
  const shown = stage.kind === 'symbol' ? lastShow.current : stage
  const p = shown.payload || {}

  /* A card-sized panel sits on the circle, not over it: the native layer
     draws the page and this page keeps showing the circle underneath. */
  const smallPanel = shown.kind === 'panel'
    && ['tiny', 'card'].includes(p.size || 'card') && !p.w
  const takeover = TAKEOVER.has(shown.kind) && !smallPanel ? shown.kind : null

  /* The cursor is hidden for the TV, but a moving mouse is a person at a
     desk: show it while it moves, hide it a few seconds after it stops. */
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

  /* Frames per second, counted here and sent with the ack, so "is the TV
     drawing?" is a number the server can read instead of an argument. */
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

  /* The ack: after every change, and on a 15 s clock so a frozen screen
     still reports, tell the server what this page actually drew. */
  const screen = takeover || 'circle'
  useEffect(() => {
    if (!stage.version) return
    ackScene({ version: stage.version, kind: stage.kind, screen, ok: true, fps: fps.current })
  }, [stage.version, stage.kind, screen])
  useEffect(() => {
    const id = setInterval(() => {
      if (stage.version) {
        ackScene({ version: stage.version, kind: stage.kind, screen, ok: true, fps: fps.current })
      }
    }, 15000)
    return () => clearInterval(id)
  }, [stage.version, stage.kind, screen])

  /* Off is off: a lit screen while the switch is off is the room lying. */
  if (stage.powerOn === false) return <div className="stage-black" />

  return (
    <>
      {takeover ? <StageLayer s={shown} /> : <Circle state={state} />}
      {stage.kind === 'symbol' && <SymbolOverlay p={stage.payload || {}} />}
      {/* The sheet has its own close, and the gear would sit on top of it. */}
      {!settings && <button type="button" className="gear" aria-label="Settings"
        onClick={() => setSettings(true)}>
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" strokeWidth="1.6" />
          <path fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"
            d="M12 2.8l1.6 2.4 2.8-.6.9 2.7 2.7.9-.6 2.8 2.4 1.6-2.4 1.6.6 2.8-2.7.9-.9 2.7-2.8-.6L12 21.2l-1.6-2.4-2.8.6-.9-2.7-2.7-.9.6-2.8L2.8 12l2.4-1.6-.6-2.8 2.7-.9.9-2.7 2.8.6z" />
        </svg>
      </button>}
      {settings && <Settings onClose={() => setSettings(false)} />}
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
