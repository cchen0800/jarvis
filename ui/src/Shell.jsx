import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import Icon from './Icons'
import FaceClip from './FaceClip'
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

function Way({ active }) {
  return (
    <div className="way">
      {NAV.map((n) => (
        <span key={n.id} className={n.id === active ? 'on' : undefined}>
          <Icon name={n.icon} />
          {n.id === active && <span>{n.label}</span>}
        </span>
      ))}
    </div>
  )
}

export default function Shell({ screen, state, where, children }) {
  const k = useScale()
  const engaged = state === 'listening' || state === 'thinking' || state === 'speaking'
  const tint = (NAV.find((n) => n.id === screen) || NAV[0]).tint

  return (
    <div className={`t-${tint} s-${state === 'listening' ? 'listen'
      : state === 'thinking' ? 'think' : state === 'speaking' ? 'speak' : 'idle'}`}>
      <Sky />
      <div className="frame" style={{ '--k': k }}>
        {/* The OS never leaves during a conversation. The focus layer below
            softens this deck in place, so listening, thinking and speaking
            feel like states of the current screen rather than a page change. */}
        <motion.div className="deck" initial={false} animate={{ opacity: 1, scale: 1 }}>
          <Head where={where} state={state} />
          {/* main.jsx supplies the .pods grid itself, so the screen swap
              can animate the whole set as one element */}
          {children}
          <Way active={screen} />
        </motion.div>

        <motion.div className="pet"
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 0.88, y: 0 }}
          transition={{ duration: 0.52, ease: EASE }}>
          <img src={petWork} alt="" />
          <span className="desk" />
        </motion.div>

        <AnimatePresence>
          {engaged && (
            <motion.div key="conversation-focus" className="conversation-focus"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.34, ease: EASE }}>
              <motion.div
                initial={{ scale: 0.92, y: 10, opacity: 0 }}
                animate={{ scale: 1, y: 0, opacity: 1 }}
                exit={{ scale: 0.96, y: 6, opacity: 0 }}
                transition={{ duration: 0.5, ease: EASE }}>
                <FaceClip state={state} size={360} className="focus-orb" />
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <div className="grain" />
    </div>
  )
}
