import { createRoot } from 'react-dom/client'
import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import './os.css'
import Circle from './Circle'
import Settings from './Settings'
import StageLayer, { EchoOverlay, SymbolOverlay } from './stage'
import { useStage, faceState, ackScene, clock, longDate } from './api'

/* ===========================================================================
   THE STAGE, BARE.

   Black. The time and date in a corner, always. A faint gear that opens
   settings. That is all the chrome there is.

   What fills the frame is content, one thing at a time: the room's own deck
   while nothing is happening (a headline, a number, a fact, a photo), or
   whatever Jarvis was asked to show. When Chris talks to him, the deck steps
   aside and the circle comes up alone; when the turn ends, the deck returns.
   Every change moves, never cuts.
   =========================================================================== */

/* The kinds that take the whole frame. `symbol` and `echo` are overlays,
   never takeovers, and every other kind (idle, face, os, dashboard) is the
   circle. */
const TAKEOVER = new Set(['answer', 'cards', 'text', 'image', 'url', 'html', 'panel', 'black'])
const OVERLAY = new Set(['symbol', 'echo'])
const EASE = [0.22, 1, 0.36, 1]

function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 10000)
    return () => clearInterval(id)
  }, [])
  return (
    <div className="clock">
      <span className="clock-time">{clock(now)}</span>
      <span className="clock-date">{longDate(now)}</span>
    </div>
  )
}

function App() {
  const stage = useStage()
  const state = faceState(stage)
  const [settings, setSettings] = useState(false)
  const [about, setAbout] = useState('')
  /* The colour of the picture on the screen, for the light behind the TV.
     Null when what is up has no picture; the server then holds the last. */
  const [glow, setGlow] = useState(null)
  /* While Jarvis is drawing (shape.js), the light wears the drawing's ink,
     not the card's photo. shape.js says so on a window event. */
  const [drawGlow, setDrawGlow] = useState(null)
  useEffect(() => {
    const on = (e) => setDrawGlow(e.detail?.up ? e.detail.glow || null : null)
    window.addEventListener('shapes', on)
    return () => window.removeEventListener('shapes', on)
  }, [])
  const litBy = drawGlow || glow

  /* A transient overlay plays over the last real thing, so remember it. */
  const lastShow = useRef({ kind: 'idle', payload: {} })
  if (stage.kind && !OVERLAY.has(stage.kind)) lastShow.current = stage
  const shown = OVERLAY.has(stage.kind) ? lastShow.current : stage
  const p = shown.payload || {}

  /* A card-sized panel sits on the circle, not over it: the native layer
     draws the page and this page keeps showing the circle underneath. */
  const smallPanel = shown.kind === 'panel'
    && ['tiny', 'card'].includes(p.size || 'card') && !p.w
  const takeover = TAKEOVER.has(shown.kind) && !smallPanel ? shown.kind : null

  /* The room's own deck yields to the circle the moment Chris is talking to
     him. A thing he ASKED to see stays up while he talks about it. */
  const ambientDeck = shown.kind === 'cards' && !!p.ambient
  const busy = state !== 'idle' && state !== 'off'
  const contentUp = !!takeover && !(ambientDeck && busy)
  /* The orb never leaves. Chris, 2026-09-04: "always keep the orb on screen,
     even when there is a browser on the screen; the orb should go to the
     side." It used to unmount the moment anything took the frame, so the one
     thing that says whether Jarvis is listening disappeared exactly when
     Chris was most likely to talk to a page. Now it docks instead: the same
     orb, small, in the bottom-left corner. */
  const circleUp = true
  const docked = contentUp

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

  /* What is on the screen in words. A deck reports the card it is on (the
     Deck calls setAbout on every swap); a text card is its own words. The
     server keeps this next to the stage state, so "what's that?" is answered
     from what was actually drawn. */
  const said = shown.kind === 'answer' ? `${p.title || ''}: ${p.summary || ''}`.slice(0, 240)
    : shown.kind === 'text'
    ? `${p.title || ''}${p.title && (p.body || p.text) ? ': ' : ''}${p.body || p.text || ''}`.slice(0, 240)
    : shown.kind === 'image' ? 'an image'
      : shown.kind === 'cards' ? about : ''

  /* And where the card came from. A news card carries the article's address,
     so "pull that up" opens the story Chris is looking at rather than a
     search for its headline. Empty for every card that is not from anywhere. */
  const [source, setSource] = useState('')

  /* The ack: after every change, and on a 15 s clock so a frozen screen
     still reports, tell the server what this page actually drew. */
  const screen = contentUp ? takeover : 'circle'
  useEffect(() => {
    if (!stage.version) return
    ackScene({ version: stage.version, kind: stage.kind, screen, about: said,
               answer_id: contentUp && stage.powerOn !== false ? p.answer_id || '' : '',
               source: shown.kind === 'cards' ? source : '',
               glow: litBy, ok: true, fps: fps.current })
  }, [stage.version, stage.kind, screen, said, source, litBy, p.answer_id, contentUp, stage.powerOn])
  useEffect(() => {
    const id = setInterval(() => {
      if (stage.version) {
        ackScene({ version: stage.version, kind: stage.kind, screen, about: said,
               answer_id: contentUp && stage.powerOn !== false ? p.answer_id || '' : '',
                   glow: litBy, ok: true, fps: fps.current })
      }
    }, 15000)
    return () => clearInterval(id)
  }, [stage.version, stage.kind, screen, said, litBy, p.answer_id, contentUp, stage.powerOn])

  /* Off is off: a lit screen while the switch is off is the room lying. The
     clock stays, dim, so a dark TV is not mistaken for a broken one. */
  if (stage.powerOn === false) {
    return (<><div className="stage-black" /><div className="dim"><Clock /></div></>)
  }

  return (
    <>
      <AnimatePresence>
        {contentUp && (
          <motion.div key={`stage-${shown.kind}`} className="layer"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            transition={{ duration: 0.5, ease: EASE }}>
            <StageLayer s={shown} onGlow={setGlow}
              onCard={(text, from) => { setAbout(text); setSource(from || '') }} />
          </motion.div>
        )}
      </AnimatePresence>
      <AnimatePresence>
        {circleUp && <Circle key="circle" state={state} docked={docked} />}
      </AnimatePresence>
      {stage.kind === 'symbol' && <SymbolOverlay p={stage.payload || {}} />}
      {stage.kind === 'echo' && <EchoOverlay p={stage.payload || {}} />}
      {shown.kind !== 'black' && <Clock />}
      {/* The sheet has its own close, and the gear would sit on top of it. */}
      {!settings && <button type="button" className="gear" aria-label="Settings"
        onClick={() => setSettings(true)}>
        <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <circle cx="12" cy="12" r="3.2" fill="none" stroke="currentColor" strokeWidth="1.6" />
          <path fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"
            d="M12 2.8l1.6 2.4 2.8-.6.9 2.7 2.7.9-.6 2.8 2.4 1.6-2.4 1.6.6 2.8-2.7.9-.9 2.7-2.8-.6L12 21.2l-1.6-2.4-2.8.6-.9-2.7-2.7-.9.6-2.8L2.8 12l2.4-1.6-.6-2.8 2.7-.9.9-2.7 2.8.6z" />
        </svg>
      </button>}
      <AnimatePresence>
        {settings && <Settings key="settings" onClose={() => setSettings(false)} />}
      </AnimatePresence>
    </>
  )
}

createRoot(document.getElementById('root')).render(<App />)
