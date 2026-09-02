import { useEffect, useRef, useState } from 'react'

import { TOKEN } from './token'
import { NATIVE, sideEffects, trouble } from './bridge'

export { TOKEN }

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

/* --- the feed ------------------------------------------------------------
   One stream of stage states, from whichever transport is alive.

   Hosted by BurseStage.app, the app holds the long poll natively and hands
   each state in through window.burseState. The page used to hold it itself,
   and WebKit suspends a page in a window nobody is looking at: the appliance
   managed one round trip per launch and then went deaf while everything
   looked healthy. A renderer may be suspended. A transport may not.

   In an ordinary browser (a dev tab, the phone, the simulator) the page
   polls for itself. If the app never feeds us within 8 seconds, the page
   also polls: a push can land this file on a machine running an older app,
   and the screen must not go deaf waiting for a feed that does not exist.

   Every state passes through bridge.sideEffects() exactly once before React
   sees it, so acts, marks and the native panel fire whether or not a render
   is in flight. */
const _subs = new Set()
let _fedByApp = false
let _lastVersion = 0

function _dispatch(s) {
  _lastVersion = s.version || _lastVersion
  sideEffects(s)
  for (const fn of _subs) {
    try { fn(s) } catch (e) { trouble('subscriber', e) }
  }
}

/* ui/os.html installs a queueing stub before this bundle runs, so a state the
   app pushes during startup waits instead of hitting a missing function. */
const _queued = Array.isArray(window.__burseQueue) ? window.__burseQueue : []
window.burseState = (s) => { _fedByApp = true; _dispatch(s) }
for (const s of _queued) window.burseState(s)

async function _pollForever(ctl, alive) {
  while (alive.on) {
    try {
      const s = await get(`/tv/state?since=${_lastVersion}&wait=25`, ctl.signal)
      if (!alive.on) break
      _dispatch(s)
    } catch (e) {
      if (!alive.on || e.name === 'AbortError') break
      // the server restarted or the wifi blinked; back off and re-attach
      await new Promise((r) => setTimeout(r, 2000))
    }
  }
}

/* The page proves what it drew. The server compares this against what it
   published, so "Systems is up" can be a checked fact instead of a belief.
   Fire and forget: a failed ack is the report's problem, not the render's. */
export function ackScene(body) {
  return post('/stage/ack', body).catch(() => {})
}

/* The TV's shared state. It takes TWO loops, which is not obvious:

   1. The feed above (native push, or a long-poll on ?since=&wait=25) for
      content: it moves the moment the version does.
   2. A 400ms poll on ?wait=0 for `speaking`, `listening` and `power_on`.

   The second one is load-bearing. stage.py reads those flags off files in
   _snap() but does NOT bump `version` when they change, so the feed alone
   would notice Jarvis talking up to twenty-five seconds late. 400ms is well
   inside the orb's own attack, so the takeover still reads as instant. */
export function useStage() {
  const [content, setContent] = useState({ version: 0, kind: 'idle',
                                           payload: {}, at: 0 })
  const [version, setVersion] = useState(0)
  const [flags, setFlags] = useState({ speaking: false, listening: false,
                                       powerOn: true })
  const sig = useRef('')

  // 1. the feed: subscribe, and poll only if nothing else is feeding us
  useEffect(() => {
    const sub = (s) => {
      setVersion(s.version)
      // Repaint on content, not on the version counter: a mark or an act
      // bumps the version, and remounting the deck on that would restart it
      // from card one every time Burse pointed at something.
      const next = s.kind + '|' + JSON.stringify(s.payload || {})
        + (s.kind === 'panel' || s.kind === 'symbol' || s.kind === 'echo' ? '|' + s.at : '')
      if (next === sig.current) return
      sig.current = next
      setContent({ version: s.version, kind: s.kind,
                   payload: s.payload || {}, at: s.at })
    }
    _subs.add(sub)
    const alive = { on: true }
    const ctl = new AbortController()
    let timer = 0
    if (!NATIVE) {
      _pollForever(ctl, alive)
    } else {
      timer = setTimeout(() => {
        if (!_fedByApp) {
          trouble('feed', 'no state from the app after 8s; polling from the page')
          _pollForever(ctl, alive)
        }
      }, 8000)
    }
    return () => { _subs.delete(sub); alive.on = false; ctl.abort(); clearTimeout(timer) }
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

  return { ...content, ...flags, version }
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
