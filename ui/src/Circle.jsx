import { motion } from 'framer-motion'
import { useEffect, useRef } from 'react'
import { newEnvelope, rateFor, scaleFor, step } from './voice'

/* ===========================================================================
   THE ORB

   One disc, and it is Jarvis. A gradient loop (web/orb.mp4: pink, orange and
   blue swirling into a spiral) clipped to a circle, and its motion is his
   voice. The clip is the last five seconds of the source, centre cropped
   square, run forward then backward so the loop never jumps. The first five
   seconds were a coil on black and wisps of smoke, and a disc that is mostly
   black is not an orb.

     idle       a slow breath; the gradient turns over gently
     listening  a little larger, brighter, still slow
     thinking   a quick small flutter, the gradient hurrying
     speaking   swells with the speech envelope, and the gradient turns with it
     off        dim and nearly stopped

   Chris, 2026-09-04: "sync it to Jarvis's talking, keep a circle layout, make
   this his voice, like his orb essentially."

   Two things move, and they are the same signal. The disc SCALES with the
   envelope, as the plain circle always did, and the video's playbackRate is
   driven by it too, so the colour surges when he leans on a word and drifts
   when he pauses. A speaking orb that only changed size read as a shape with
   a video behind it; changing both is what makes the gradient look like it
   is doing the talking.

   The envelope is synthesised, not read from audio. Jarvis speaks through the
   HomePod from speech.py on the Mini, and the page only ever sees a
   `speaking` flag, so there is no waveform to analyse. The model runs at
   syllable rate with a fast attack and a slow decay and takes real pauses
   between phrases, so it never falls into a visible rhythm.

   Everything is written per frame to one transform. No CSS animation on this
   element: a keyframe on the same property would silently win over the
   inline value, which is exactly the bug the old orb had to work around.

   The video is a fallback away from being required. If it will not load or
   will not autoplay, the disc keeps its cream fill and every motion here
   still works, which is the same bargain the old face clips had.
   =========================================================================== */

export default function Circle({ state = 'idle', docked = false }) {
  const el = useRef(null)
  const vid = useRef(null)
  const env = useRef(newEnvelope())
  const live = useRef(state)
  live.current = state

  /* Autoplay needs muted+playsInline, and Safari still stops a video whose
     page was backgrounded. WebKit suspends a covered window, so the stage
     comes back to a frozen orb unless something asks it to play again. */
  useEffect(() => {
    const v = vid.current
    if (!v) return
    const kick = () => { v.play().catch(() => {}) }
    kick()
    document.addEventListener('visibilitychange', kick)
    const id = setInterval(() => { if (v.paused) kick() }, 5000)
    return () => { document.removeEventListener('visibilitychange', kick); clearInterval(id) }
  }, [])

  useEffect(() => {
    let on = true
    const tick = (t) => {
      if (!on) return
      const s = live.current
      const level = step(env.current, s, t)
      if (el.current) {
        el.current.style.transform = `scale(${scaleFor(s, t, level).toFixed(4)})`
      }
      /* The same envelope, as speed. Written every frame like the transform,
         and only when it has actually moved: assigning playbackRate is not
         free, and sixty writes a second of the same number is sixty too many. */
      const v = vid.current
      if (v) {
        const rate = rateFor(s, level)
        if (Math.abs(v.playbackRate - rate) > 0.01) v.playbackRate = rate
      }
      requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
    return () => { on = false }
  }, [])

  /* The wrapper carries the entrance and the exit (the deck hands over to
     the circle and back); the inner disc carries the per-frame transform.
     Two elements, because a Framer animation and a per-frame write on the
     same transform would fight.

     `docked` moves the wrapper to the corner instead of the middle. It is a
     class, not a transform, because the transform belongs to the envelope. */
  return (
    <motion.div className={`circle-wrap ${state}${docked ? ' docked' : ''}`}
      initial={{ opacity: 0, scale: 0.6 }} animate={{ opacity: 1, scale: 1 }}
      exit={{ opacity: 0, scale: 0.7 }}
      transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}>
      <div ref={el} className="circle">
        <video ref={vid} className="circle-grad" src="/orb.mp4"
          muted playsInline autoPlay loop preload="auto" aria-hidden="true" />
      </div>
    </motion.div>
  )
}
