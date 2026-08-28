import { useEffect, useRef, useState } from 'react'

// server.py's _serve_app() substitutes this when it serves the page, the same
// way it does for every other page in web/. Minifiers keep string literals, so
// it survives the build intact.
const TOKEN = '__TOKEN__'

const AUTH = { Authorization: `Bearer ${TOKEN}` }

export async function get(path, signal) {
  const r = await fetch(path, { headers: AUTH, signal })
  /* A failing endpoint here still sends a useful JSON body: /finances answers
     500 with {"ok":false,"error":"unable to open database file"} and /speakers
     with the missing pyatv import. Throwing that away left every broken pod
     saying "No response" when the server had told us exactly what was wrong,
     so a JSON error body is returned as data and failed() picks it up. */
  if (!r.ok) {
    const body = await r.json().catch(() => null)
    if (body && typeof body === 'object') return body
    throw new Error(`${path} -> ${r.status}`)
  }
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

/* Several endpoints answer {ok:false, error} rather than throwing: /finances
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

/* The TV's shared state, on the same two loops web/tv.html uses: and it takes
   BOTH, which is not obvious:

   1. A long-poll on ?since=&wait=25 for the content. It returns the moment the
      version moves, which is what a screen change needs.
   2. A 400ms poll on ?wait=0 for `speaking` and `listening`.

   The second one is load-bearing. stage.py reads those two flags off files in
   _snap() but does NOT bump `version` when they change, so a version-gated
   long-poll would only notice Jarvis had started talking when the 25s request
   finally timed out. On the long-poll alone the orb opened its mouth up to
   twenty-five seconds late. 400ms is what tv.html settled on and it is well
   inside the orb's own attack, so the takeover still reads as instant. */
export function useStage() {
  const [content, setContent] = useState({ version: 0, kind: 'idle', payload: {} })
  const [flags, setFlags] = useState({ speaking: false, listening: false,
                                       powerOn: true })
  const version = useRef(0)

  // 1. the content long-poll
  useEffect(() => {
    let alive = true
    const ctl = new AbortController()
    ;(async () => {
      while (alive) {
        try {
          const s = await get(`/tv/state?since=${version.current}&wait=25`, ctl.signal)
          if (!alive) break
          version.current = s.version
          setContent({ version: s.version, kind: s.kind, payload: s.payload })
        } catch (e) {
          if (!alive || e.name === 'AbortError') break
          // the server restarted or the wifi blinked; back off and re-attach
          await new Promise((r) => setTimeout(r, 2000))
        }
      }
    })()
    return () => { alive = false; ctl.abort() }
  }, [])

  // 2. the fast flag poll
  useEffect(() => {
    let alive = true
    const ctl = new AbortController()
    const tick = async () => {
      try {
        const s = await get('/tv/state?wait=0', ctl.signal)
        if (alive) setFlags({ speaking: !!s.speaking, listening: !!s.listening,
                              powerOn: s.power_on !== false })
      } catch { /* keep the last known state rather than blinking the face */ }
    }
    tick()
    const id = setInterval(tick, 400)
    return () => { alive = false; clearInterval(id); ctl.abort() }
  }, [])

  return { ...content, ...flags }
}

/* idle | listening | thinking | speaking.

   speaking and listening are real flags off the server. "thinking" is the gap
   the flags leave: the turn has closed and he has not started answering, which
   is exactly when a face should look busy. Without it the orb snaps from
   listening to idle and back, and reads as if it dropped the question. */
export function faceState(stage) {
  // Off wins over everything. A live-looking orb on the TV while the switch
  // is off is the screen lying about whether the room can hear.
  if (stage.powerOn === false) return 'off'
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
