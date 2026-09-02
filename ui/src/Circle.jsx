import { motion } from 'framer-motion'
import { useEffect, useRef } from 'react'

/* ===========================================================================
   THE CIRCLE

   One disc. It is the whole idle screen, and the only thing that moves.

     idle       a slow breath, barely there
     listening  a little larger, a slower and deeper breath
     thinking   a quick, small flutter
     speaking   swells and shrinks with a modelled speech envelope
     off        dim and still

   The envelope is synthesised, not read from audio. Jarvis speaks through the
   HomePod from speech.py on the Mini, and the page only ever sees a
   `speaking` flag, so there is no waveform to analyse. The model runs at
   syllable rate with a fast attack and a slow decay and takes real pauses
   between phrases, so it never falls into a visible rhythm.

   Everything is written per frame to one transform. No CSS animation on this
   element: a keyframe on the same property would silently win over the
   inline value, which is exactly the bug the old orb had to work around.
   =========================================================================== */

const ATTACK = 0.5
const DECAY = 0.12

export default function Circle({ state = 'idle' }) {
  const el = useRef(null)
  const env = useRef({ target: 0, level: 0, until: 0, quiet: false })
  const live = useRef(state)
  live.current = state

  useEffect(() => {
    let on = true
    const tick = (t) => {
      if (!on) return
      const s = live.current
      const e = env.current
      let swell = 0

      if (s === 'speaking') {
        if (t >= e.until) {
          if (e.quiet) {
            e.quiet = false
            e.target = 0.45 + Math.random() * 0.55
            e.until = t + 90 + Math.random() * 120
          } else if (Math.random() < 0.16) {
            e.quiet = true
            e.target = 0
            e.until = t + 180 + Math.random() * 280
          } else {
            e.target = 0.3 + Math.random() * 0.7
            e.until = t + 90 + Math.random() * 120
          }
        }
        e.level += (e.target - e.level) * (e.target > e.level ? ATTACK : DECAY)
        swell = e.level * 0.18
      } else {
        // fall shut rather than snapping, so the end of a sentence is a release
        e.level *= 0.9
        e.until = 0
        swell = e.level * 0.18
      }

      let breath = 0
      let base = 1
      if (s === 'idle') breath = Math.sin(t / 3000) * 0.02
      else if (s === 'listening') { base = 1.08; breath = Math.sin(t / 1400) * 0.04 }
      else if (s === 'thinking') breath = Math.sin(t / 220) * 0.015
      else if (s === 'speaking') base = 1.02

      if (el.current) {
        el.current.style.transform = `scale(${(base + breath + swell).toFixed(4)})`
      }
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
    return () => { on = false }
  }, [])

  /* The wrapper carries the entrance and the exit (the deck hands over to
     the circle and back); the inner disc carries the per-frame transform.
     Two elements, because a Framer animation and a per-frame write on the
     same transform would fight. */
  return (
    <motion.div className={`circle-wrap ${state}`}
      initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.7 }}
      transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}>
      <div ref={el} className="circle" />
    </motion.div>
  )
}
