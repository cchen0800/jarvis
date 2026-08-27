import { createRoot } from 'react-dom/client'
import { motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import './os.css'
import Shell, { NAV, SPRING } from './Shell'
import { SCREENS } from './screens'
import { useStage, faceState, mood } from './api'

const EASE = [0.22, 1, 0.36, 1]

function App() {
  const stage = useStage()
  const state = faceState(stage)

  /* Which screen. There is no sidebar to click, so it comes from two places:

     1. The server. POST /tv/show {"kind":"os","payload":{"screen":"money"}}
        already works with no server change: Jarvis's brain can switch the
        screen as part of answering, which is the point of a voice OS.
     2. The number keys, for driving it from a keyboard while building. */
  const [override, setOverride] = useState(null)
  const fromStage = stage.kind === 'os' ? stage.payload?.screen : null
  const screen = (SCREENS[override] && override) || (SCREENS[fromStage] && fromStage) || 'home'

  /* Yield the tab when something else claims the TV. tv.html renders every
     other kind (text, image, html, black, the face), and it jumps here the
     same way on kind "os", so the kiosk flows between the two pages and no
     show_on_tv kind is ever silently swallowed. Only a version newer than
     the one this page mounted on counts: the snapshot that was already
     standing must not bounce a dev tab that was opened by hand. */
  const mountedAt = useRef(null)
  useEffect(() => {
    if (stage.version === 0) return
    if (mountedAt.current === null) { mountedAt.current = stage.version }
    else if (stage.version > mountedAt.current && stage.kind !== 'os') {
      window.location.replace('/stage')
    }
  }, [stage.version, stage.kind])

  useEffect(() => { setOverride(null) }, [fromStage])

  useEffect(() => {
    const key = (e) => {
      const i = Number(e.key)
      if (i >= 1 && i <= NAV.length) setOverride(NAV[i - 1].id)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [])

  /* The gradient's mood follows the real hour, so the room's colour is the
     room's colour and nobody sets it. body carries it because the gradient is
     fixed to the viewport, outside the scaled frame. */
  useEffect(() => {
    const paint = () => {
      document.body.className = `sky-${mood()}${state === 'speaking' ? ' speaking' : ''}`
    }
    paint()
    const id = setInterval(paint, 60000)
    return () => clearInterval(id)
  }, [state])

  const { Comp, where } = SCREENS[screen]

  /* The very first pod set appears without an entrance, for the same reason the
     deck does: a page mounted while its tab is backgrounded never gets a frame
     to animate on, and an entrance from opacity 0 would stick there. Every
     screen change after the first animates normally. */
  const first = useRef(true)
  useEffect(() => { first.current = false }, [])

  return (
    <Shell screen={screen} state={state} where={where}>
      {/* the pods cross-fade as a set, staggered in reading order */}
      {/* A keyed remount, not a presence transition. mode="wait" holds the
          new screen back until the old one's exit finishes, and if that exit is
          ever interrupted the deck sits on the previous screen while the header
          and wayfinder have already moved on: I watched it show the Media
          header over the Systems pods. On an appliance that has to be wrong
          never rather than pretty always, a keyed remount cannot deadlock. */}
      <motion.div key={screen} className="pods"
        style={screen === 'home' ? { gridTemplateRows: '366px minmax(0, 1fr)' } : undefined}
        initial={first.current ? false : { opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ ...SPRING, opacity: { duration: 0.26, ease: EASE } }}>
        <Comp state={state} />
      </motion.div>
    </Shell>
  )
}

createRoot(document.getElementById('root')).render(<App />)
