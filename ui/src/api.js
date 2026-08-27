import { useEffect, useRef, useState } from 'react'

// server.py's _serve_app() substitutes this when it serves the page, the same
// way it does for every other page in web/. Minifiers keep string literals, so
// it survives the build intact.
const TOKEN = '__TOKEN__'

const AUTH = { Authorization: `Bearer ${TOKEN}` }

export async function get(path, signal) {
  const r = await fetch(path, { headers: AUTH, signal })
  if (!r.ok) throw new Error(`${path} -> ${r.status}`)
  return r.json()
}

export async function post(path, body) {
  const r = await fetch(path, {
    method: 'POST',
    headers: { ...AUTH, 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  })
  if (!r.ok) throw new Error(`${path} -> ${r.status}`)
  return r.json()
}

/* Several endpoints answer {ok:false, error} rather than throwing — /finances
   with no database, /speakers with no pyatv. That is not a bug to hide: the
   pods render a labelled gap for it, so the screen says "not wired up" instead
   of inventing a number. */
export function failed(d) {
  return !d || d.error || d.ok === false
}

/* One poll per endpoint. Slow by default: this is a screen across a room, not
   a trading terminal, and the TV's own state arrives by long-poll anyway. */
export function useEndpoint(path, ms = 15000) {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    if (!path) return
    let alive = true
    const ctl = new AbortController()
    const tick = async () => {
      try {
        const d = await get(path, ctl.signal)
        if (alive) { setData(d); setErr(null) }
      } catch (e) {
        if (alive && e.name !== 'AbortError') setErr(e)
      }
    }
    tick()
    const id = setInterval(tick, ms)
    return () => { alive = false; clearInterval(id); ctl.abort() }
  }, [path, ms])
  return [data, err]
}

/* The TV's shared state, on the same long-poll web/tv.html uses: the request
   hangs up to 25s and returns the moment the version moves, so `speaking`
   flips within a frame or two of Jarvis actually starting to talk. That
   latency is the whole reason the orb is worth building — a 1s poll would
   have the mouth open after the first word. */
export function useStage() {
  const [stage, setStage] = useState({
    version: 0, kind: 'idle', payload: {}, speaking: false, listening: false,
  })
  const version = useRef(0)
  useEffect(() => {
    let alive = true
    const ctl = new AbortController()
    ;(async () => {
      while (alive) {
        try {
          const s = await get(`/tv/state?since=${version.current}&wait=25`, ctl.signal)
          if (!alive) break
          version.current = s.version
          setStage(s)
        } catch (e) {
          if (!alive || e.name === 'AbortError') break
          // the server restarted or the wifi blinked; back off and re-attach
          await new Promise((r) => setTimeout(r, 2000))
        }
      }
    })()
    return () => { alive = false; ctl.abort() }
  }, [])
  return stage
}

/* idle | listening | thinking | speaking.

   speaking and listening are real flags off the server. "thinking" is the gap
   the flags leave: the turn has closed and he has not started answering, which
   is exactly when a face should look busy. Without it the orb snaps from
   listening to idle and back, and reads as if it dropped the question. */
export function faceState(stage) {
  if (stage.speaking) return 'speaking'
  if (stage.listening) return 'listening'
  if (stage.kind === 'thinking') return 'thinking'
  return 'idle'
}

export function clock(d = new Date()) {
  const h = d.getHours() % 12 || 12
  return `${h}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function longDate(d = new Date()) {
  return d.toLocaleDateString('en-GB', {
    weekday: 'long', day: 'numeric', month: 'long',
  })
}

/* The gradient's mood follows the actual hour, so the room's colour is the
   room's colour and nobody has to set it. */
export function mood(d = new Date()) {
  const h = d.getHours()
  if (h < 5) return 'night'
  if (h < 9) return 'dawn'
  if (h < 17) return 'day'
  if (h < 21) return 'dusk'
  return 'night'
}
