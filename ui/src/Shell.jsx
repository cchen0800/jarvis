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
  const speaking = state === 'speaking'
  const tint = (NAV.find((n) => n.id === screen) || NAV[0]).tint

  return (
    <div className={`t-${tint} s-${state === 'listening' ? 'listen'
      : state === 'thinking' ? 'think' : state === 'speaking' ? 'speak' : 'idle'}`}>
      <Sky />
      <div className="frame" style={{ '--k': k }}>
        {/* THE TAKEOVER. When he speaks he is the only thing on the screen:
            the deck and the pet leave, the orb arrives alone and large. The
            gradient stays: it is the room, not an element: pulled back to
            52% by body.speaking in os.css. */}
        {/* initial={false}: the deck must NOT animate in on first mount. A
            kiosk can load this page while the tab is backgrounded, and a
            hidden page gets no requestAnimationFrame, so an entrance from
            opacity 0 freezes at 0 and the screen is simply blank until
            something foregrounds it. Entering from a takeover still animates,
            because by then the page has painted once. */}
        <AnimatePresence initial={false}>
          {!speaking && (
            <motion.div key="deck" className="deck"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.985 }}
              transition={{ duration: 0.4, ease: 'easeOut' }}>
              <Head where={where} state={state} />
              {/* main.jsx supplies the .pods grid itself, so the screen swap
                  can animate the whole set as one element */}
              {children}
              <Way active={screen} />
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence initial={false}>
          {!speaking && (
            <motion.div key="pet" className="pet"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 0.88, y: 0 }}
              exit={{ opacity: 0, y: 10 }}
              transition={{ duration: 0.52, ease: EASE }}>
              <img src={petWork} alt="" />
              <span className="desk" />
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence>
          {speaking && (
            <motion.div key="solo" className="solo"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.5, ease: EASE }}>
              {/* it arrives from slightly under and small, the way a held
                  breath lands */}
              <motion.div
                initial={{ scale: 0.94, y: 16, opacity: 0 }}
                animate={{ scale: 1, y: 0, opacity: 1 }}
                exit={{ scale: 0.96, y: 10, opacity: 0 }}
                transition={{ duration: 0.72, ease: EASE }}>
                <FaceClip state="speaking" size={452} className="solo-orb" />
              </motion.div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      <div className="grain" />
    </div>
  )
}
