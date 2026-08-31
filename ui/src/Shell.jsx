import { motion } from 'framer-motion'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import Icon from './Icons'
import { FocusAnchorContext } from './focus'
import { clock, longDate } from './api'
import petWork from './assets/pet-work.webp'

/* one spring for the whole OS */
export const SPRING = { type: 'spring', stiffness: 420, damping: 34, mass: 0.9 }
const EASE = [0.22, 1, 0.36, 1]

/* id, label, icon, tint. The seven things this repo actually runs. */
export const NAV = [
  { id: 'home', label: 'Home', icon: 'home', tint: 'self' },
  { id: 'rooms', label: 'Rooms', icon: 'rooms', tint: 'live' },
  { id: 'media', label: 'Media', icon: 'media', tint: 'soft' },
  { id: 'money', label: 'Money', icon: 'money', tint: 'data' },
  { id: 'voice', label: 'Voice', icon: 'voice', tint: 'soft' },
  { id: 'auto', label: 'Automations', icon: 'auto', tint: 'live' },
  { id: 'systems', label: 'Systems', icon: 'systems', tint: 'data' },
]

/* The frame is a fixed 1600x900 scaled to fit, so every measurement in the
   design survives onto a 1920x1080 TV exactly as drawn. */
export function useScale() {
  const [k, setK] = useState(1)
  useEffect(() => {
    const fit = () => setK(Math.min(window.innerWidth / 1600, window.innerHeight / 900))
    fit()
    window.addEventListener('resize', fit)
    return () => window.removeEventListener('resize', fit)
  }, [])
  return k
}

function Sky() {
  return (
    <div className="sky">
      <i className="a1" /><i className="a2" /><i className="a3" /><i className="a4" /><i className="a5" />
    </div>
  )
}

function Head({ where, state }) {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 20000)
    return () => clearInterval(id)
  }, [])
  return (
    <div className="head">
      <div className="col">
        <span className="clk num">{clock(now)}</span>
        <span className="dt">{longDate(now)}</span>
      </div>
      <span className="sp" />
      <div className="col" style={{ alignItems: 'flex-end', gap: 9 }}>
        <span className="eb">{where}</span>
        <div className="row" style={{ gap: 11 }}>
          <span className="lvl"><i /><i /><i /><i /><i /></span>
          <span className="bd-s" style={{ color: 'var(--ink-2)' }}>{state}</span>
        </div>
      </div>
    </div>
  )
}

/* The bar shows which screen is up, and on a desk it also changes it. The
   labels stay collapsed to the active item the way they always did, so an
   aria-label carries the name for anything that cannot see the icon. */
function Way({ active, onPick }) {
  return (
    <div className="way">
      {NAV.map((n) => (
        <button key={n.id} type="button" aria-label={n.label}
          aria-current={n.id === active ? 'page' : undefined}
          className={n.id === active ? 'on' : undefined}
          onClick={() => onPick?.(n.id)}>
          <Icon name={n.icon} />
          {n.id === active && <span>{n.label}</span>}
        </button>
      ))}
    </div>
  )
}

export default function Shell({ screen, state, where, onPick, children }) {
  const k = useScale()
  const tint = (NAV.find((n) => n.id === screen) || NAV[0]).tint

  /* The screen registers the face it already draws. See focus.js. */
  const frame = useRef(null)
  const [anchor, setAnchor] = useState(null)
  const register = useCallback((el) => setAnchor(el ?? null), [])

  /* Measure that face in FRAME coordinates. The frame is a fixed 1600x900 box
     under a scale transform, so a viewport rectangle divided by that scale
     lands back on the numbers the CSS is written in. This runs whether or not
     Jarvis is up, so the hole is already cut when a turn opens: re-measuring
     on the way in would show one frame of veil over the orb. It re-runs on a
     screen change, on a resize, and on every step of the turn, which is cheap
     and covers any reflow the pods do while he is talking. */
  const [hole, setHole] = useState(null)
  useLayoutEffect(() => {
    if (!anchor || !frame.current) { setHole(null); return }
    const f = frame.current.getBoundingClientRect()
    const a = anchor.getBoundingClientRect()
    const s = f.width / 1600 || 1
    setHole({
      x: (a.left + a.width / 2 - f.left) / s,
      y: (a.top + a.height / 2 - f.top) / s,
      r: Math.max(a.width, a.height) / 2 / s,
    })
  }, [anchor, k, state])

  return (
    <FocusAnchorContext.Provider value={register}>
      <div className={`t-${tint} s-${state === 'listening' ? 'listen'
        : state === 'thinking' ? 'think' : state === 'speaking' ? 'speak' : 'idle'}`
        + (state === 'off' ? ' sleeping' : '')}>
        <Sky />
        <div className="frame" ref={frame} style={{ '--k': k }}>
          {/* The OS never leaves during a conversation. The focus layer below
              softens this deck in place, so listening, thinking and speaking
              feel like states of the current screen rather than a page change. */}
          <motion.div className="deck" initial={false} animate={{ opacity: 1, scale: 1 }}>
            <Head where={where} state={state} />
            {/* main.jsx supplies the .pods grid itself, so the screen swap
                can animate the whole set as one element */}
            {children}
            <Way active={screen} onPick={onPick} />
          </motion.div>

          <motion.div className="pet"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 0.88, y: 0 }}
            transition={{ duration: 0.52, ease: EASE }}>
            <img src={petWork} alt="" />
            <span className="desk" />
          </motion.div>

          {/* THE FOCUS LAYER. It carries no orb of its own. It is a veil with
              a soft hole cut over the face the screen already draws, plus a
              warm bloom screened onto that face. Both are painted, not laid
              out, so the deck below keeps every pixel exactly where it was.

              Both sit here as siblings of the deck rather than inside a
              wrapper, and that is load bearing: any wrapper that fades would
              become a blending group, and the bloom would stop reaching the
              orb underneath it.

              They also stay mounted and let CSS carry them in and out on the
              s-* state class, rather than mounting on a Framer entrance. A
              backgrounded tab gets no animation frame, so an entrance from
              opacity 0 sticks there and an exit never completes: the OS would
              sit fogged with nobody talking. A CSS transition that never gets
              a frame still lands on the right value. Hidden costs nothing
              either, since visibility: hidden paints neither the blur nor the
              bloom. */}
          {anchor && hole && (
            <>
              <div className="focus-veil" style={{
                '--hx': `${hole.x}px`, '--hy': `${hole.y}px`,
                '--h0': `${hole.r}px`, '--h1': `${hole.r * 1.55}px`,
              }} />
              <div className="focus-lift" style={{
                left: hole.x, top: hole.y, width: hole.r * 3, height: hole.r * 3,
              }} />
            </>
          )}
        </div>
        <div className="grain" />
      </div>
    </FocusAnchorContext.Provider>
  )
}
