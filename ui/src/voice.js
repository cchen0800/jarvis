/* ===========================================================================
   HIS VOICE, AS A NUMBER

   One envelope, 0 to 1, that stands in for how hard Jarvis is leaning on the
   word he is saying. The orb's size and the gradient's speed are both read
   off it, which is what makes the colour look like it is doing the talking
   rather than playing behind it.

   It is synthesised, not measured. Jarvis speaks through the HomePod from
   speech.py on the Mini and the page only ever sees a `speaking` flag, so
   there is no waveform here to analyse. The model runs at syllable rate with
   a fast attack and a slow decay and takes real pauses between phrases, so it
   never falls into a visible rhythm.

   Pure and stateless apart from the object handed in, so it can be stepped
   with a fake clock and checked without a browser.
   =========================================================================== */

const ATTACK = 0.5
const DECAY = 0.12

/* How fast the gradient turns, per state. 1 is the clip's own speed, which is
   slow enough to read as weather rather than as animation. */
export const RATE = {
  idle: 0.35, listening: 0.5, thinking: 1.5, speaking: 0.75, off: 0.08,
}

export function newEnvelope() {
  return { target: 0, level: 0, until: 0, quiet: false }
}

/* Advance one frame. `t` is milliseconds, `rand` is injectable so a test can
   pin the syllables. Returns the level, which is also left on `e`. */
export function step(e, state, t, rand = Math.random) {
  if (state === 'speaking') {
    if (t >= e.until) {
      if (e.quiet) {
        e.quiet = false
        e.target = 0.45 + rand() * 0.55
        e.until = t + 90 + rand() * 120
      } else if (rand() < 0.16) {
        e.quiet = true
        e.target = 0
        e.until = t + 180 + rand() * 280
      } else {
        e.target = 0.3 + rand() * 0.7
        e.until = t + 90 + rand() * 120
      }
    }
    e.level += (e.target - e.level) * (e.target > e.level ? ATTACK : DECAY)
  } else {
    // fall shut rather than snapping, so the end of a sentence is a release
    e.level *= 0.9
    e.until = 0
  }
  return e.level
}

/* The disc's scale: a per-state breath plus the envelope's swell. */
export function scaleFor(state, t, level) {
  let base = 1
  let breath = 0
  if (state === 'idle') breath = Math.sin(t / 3000) * 0.02
  else if (state === 'listening') { base = 1.08; breath = Math.sin(t / 1400) * 0.04 }
  else if (state === 'thinking') breath = Math.sin(t / 220) * 0.015
  else if (state === 'speaking') base = 1.02
  return base + breath + level * 0.18
}

/* The gradient's speed. Clamped low, never to zero: WebKit treats a video at
   rate 0 as paused and does not reliably start it again. */
export function rateFor(state, level) {
  const want = (RATE[state] ?? RATE.idle) * (1 + level * 1.6)
  return Math.max(0.06, Math.min(4, want))
}
