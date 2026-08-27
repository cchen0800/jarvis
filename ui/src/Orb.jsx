import { motion, useMotionValue, useTransform, useAnimationFrame, useReducedMotion } from 'framer-motion'
import { useRef } from 'react'

/* ===========================================================================
   THE MOUTH

   Six layers, in paint order: bloom, glow, haze, skin, grit, rim. The CSS in
   os.css owns everything that is a loop — the ramp travel, the corner warp, the
   grain drift, the halo pulse. This file owns the one thing that is NOT a loop:
   the jaw.

   ON THE ENVELOPE, honestly. The design said "drive the jaw off the audio
   envelope". That is not available here and it is worth being exact about why:
   Jarvis speaks through the HomePod (or system audio) from speech.py on the
   Mini, and all the server publishes is `speaking_until`, a timestamp. The TV
   browser never receives the waveform, so there is no AnalyserNode to read.

   So the envelope below is SYNTHESISED — but modelled, not faked with a sine.
   It runs at syllable rate with a fast attack and a slower decay, and it takes
   real pauses between phrases. That beats the boards' four fixed CSS loops on
   the thing that actually matters: it never repeats, so the mouth never falls
   into a visible rhythm.

   `analyser` is the seam. Pass a WebAudio AnalyserNode (a page that plays the
   TTS itself could) and the synthetic source is bypassed entirely. The server
   could also ship a precomputed envelope alongside the speaking flag; that is
   the better long-term fix and it is a server change, not a UI one.
   =========================================================================== */

const ATTACK = 0.55      // toward a louder target, per frame at 60fps
const DECAY = 0.14       // toward a quieter one — slower, the way a voice falls
const OPEN = 0.075       // scaleY at full amplitude: 1.075. A little, not a lot.

function rms(analyser, buf) {
  analyser.getByteTimeDomainData(buf)
  let sum = 0
  for (let i = 0; i < buf.length; i++) {
    const v = (buf[i] - 128) / 128
    sum += v * v
  }
  return Math.min(1, Math.sqrt(sum / buf.length) * 3)
}

export default function Orb({ state = 'idle', size = 256, analyser = null, className = '' }) {
  const calm = useReducedMotion()
  const jaw = useMotionValue(0)          // 0..1 amplitude
  const env = useRef({ target: 0, level: 0, until: 0, quiet: false })
  const buf = useRef(null)

  const speaking = state === 'speaking'

  useAnimationFrame((t) => {
    if (calm) { jaw.set(0); return }
    if (!speaking) {
      // fall shut rather than snapping, so the end of a sentence is a release
      env.current.level *= 0.88
      env.current.until = 0
      jaw.set(env.current.level)
      return
    }

    const e = env.current

    if (analyser) {
      if (!buf.current) buf.current = new Uint8Array(analyser.fftSize)
      e.level = rms(analyser, buf.current)
      jaw.set(e.level)
      return
    }

    /* --- the synthetic source ---------------------------------------------
       One syllable at a time. A syllable is 90-210ms of a random loudness;
       every so often the phrase breaks and he takes 180-460ms of nothing. The
       ranges are why it reads as speech: syllables are short and uneven, and
       the pauses are what a fixed loop can never give you. */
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
    const k = e.target > e.level ? ATTACK : DECAY
    e.level += (e.target - e.level) * k
    jaw.set(e.level)
  })

  // the shape opens vertically and pinches horizontally, the way a jaw does
  const scaleY = useTransform(jaw, (v) => 1 + v * OPEN)
  const scaleX = useTransform(jaw, (v) => 1 - v * OPEN * 0.32)
  const y = useTransform(jaw, (v) => -v * 3)

  const cls = ['face', className].filter(Boolean).join(' ')

  return (
    <div className="breathe" style={{ width: size, height: size * 1.132 }}>
      <motion.div className={cls} style={{ scaleY, scaleX, y }}>
        <span className="bloom" />
        <span className="glow" />
        <span className="haze" />
        <span className="skin" />
        <span className="grit" />
        <span className="rim" />
      </motion.div>
    </div>
  )
}
