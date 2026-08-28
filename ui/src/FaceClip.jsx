import { useEffect, useRef, useState } from 'react'
import Orb from './Orb'
import { useFocusAnchor } from './focus'

/* ===========================================================================
   THE FACE, AS FAL CLIPS

   tools/facegen.py generates one clip per state with Kling and packs them into
   web/face/. This plays them, and falls back to the CSS orb in Orb.jsx whenever
   a clip is missing or will not decode. That fallback is not defensive
   boilerplate: it is the reason the CSS orb was built. A cold Mini, a state
   nobody generated, or a browser that refuses the codec all end up there, and
   the screen still has a face.

   TWO THINGS THAT MATTER HERE.

   1. COMPOSITING. The clips are opaque, with the orb's own #090822 foot as
      their background, so dropped straight onto the OS they would read as a
      dark square sitting on the gradient. `mix-blend-mode: screen` fixes that:
      screening a near-black background over anything leaves it essentially
      untouched (it adds about 3%), while the bright orb comes through at full
      strength. A radial mask then feathers the square's corners away, so there
      is no edge to notice even where the gradient is at its lightest.

   2. DECODE COST. All four clips stay mounted so a state change is instant, but
      only the visible one PLAYS. Four simultaneous 720p decodes is real work
      for a Fire TV, and three of them would be for frames nobody sees.

   wake and sleep are generated and sit in web/face/, but nothing plays them
   yet: they are transitions with a direction, and the OS has no dark state to
   wake from. They are there for the TV standby path to use.
   =========================================================================== */

const STATES = ['idle', 'listening', 'thinking', 'speaking']

/* `anchor` claims this face as the one the focus layer keeps sharp while
   Jarvis is up. See focus.js. Only the screen's primary face sets it. */
export default function FaceClip({ state = 'idle', size = 256, className = '', anchor = false }) {
  const focus = useFocusAnchor()
  const refs = useRef({})
  // null = not tried yet, true = decodes, false = missing or refused
  const [ok, setOk] = useState({})
  const active = STATES.includes(state) ? state : 'idle'

  /* Play only what is on screen, and KEEP it playing.

     This is a keeper on a timer rather than a one-shot play() for a reason.
     play() at mount rejects while readyState is still 0 and the rejection is
     swallowed, so the clip sits on frame 0 forever; hanging the retry on
     onCanPlay does not save it either, because once the clips are HTTP-cached
     that event can fire before React has attached the handler. Both failures
     look identical on screen: a face that is lit but frozen.

     A 1.5s keeper covers every one of those, and it also covers the ones that
     only show up after this has been on a TV for a week: a decoder hiccup, a
     throttled background tab, a stall on a cold Mini. One timer, and the face
     cannot end up permanently stopped. */
  const nudge = () => {
    for (const s of STATES) {
      const v = refs.current[s]
      if (!v) continue
      if (s === active) {
        if (v.paused) {
          const p = v.play()
          if (p && p.catch) p.catch(() => {})
        }
      } else if (!v.paused) {
        v.pause()
      }
    }
  }
  useEffect(() => {
    nudge()
    const id = setInterval(nudge, 1500)
    return () => clearInterval(id)
  }, [active])

  const usable = ok[active] === true

  return (
    <div ref={anchor ? focus : undefined} className={`clipface ${className}`}
      style={{ width: size, height: size * 1.132, position: 'relative' }}>
      {/* The CSS orb stays mounted underneath rather than being swapped in on
          failure. A clip that stalls mid-play would otherwise leave a hole for
          as long as it takes to notice, and cross-fading onto something already
          running is smoother than mounting it cold. */}
      <div style={{ position: 'absolute', inset: 0, opacity: usable ? 0 : 1,
        transition: 'opacity 320ms ease' }}>
        <Orb state={state} size={size} />
      </div>

      {STATES.map((s) => (
        <video key={s}
          ref={(el) => {
            refs.current[s] = el
            // a cached clip can be ready before onCanPlay is attached
            if (el && el.readyState >= 3) setOk((o) => (o[s] ? o : { ...o, [s]: true }))
          }}
          src={`/face/${s}.mp4`}
          autoPlay muted loop playsInline preload="auto"
          onCanPlay={() => setOk((o) => (o[s] ? o : { ...o, [s]: true }))}
          onError={() => setOk((o) => ({ ...o, [s]: false }))}
          style={{
            position: 'absolute',
            /* The orb fills 60.5% of the seed's square frame (620 of 1024),
               so drawing the video at the orb box's own width would render an
               orb a third too small next to the CSS one it stands in for.
               1/0.605 lines the two up, and the square's empty margin is what
               the mask below feathers away. */
            left: '50%', top: '50%',
            width: size * 1.653, height: size * 1.653,
            transform: 'translate(-50%, -50%)',
            objectFit: 'contain',
            mixBlendMode: 'screen',
            opacity: s === active && ok[s] === true ? 1 : 0,
            transition: 'opacity 380ms ease',
            pointerEvents: 'none',
            // feather the square away so no corner can show against the
            // gradient at its lightest
            maskImage: 'radial-gradient(closest-side, #000 66%, transparent 97%)',
            WebkitMaskImage: 'radial-gradient(closest-side, #000 66%, transparent 97%)',
          }} />
      ))}
    </div>
  )
}
