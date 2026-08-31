import { useEffect, useState } from 'react'
import FaceClip from './FaceClip'
import { clock } from './api'
import { NATIVE } from './bridge'

/* ===========================================================================
   THE STAGE KINDS, DESIGNED.

   These replace web/stage.html, the wireframe that spent its whole life on
   the TV while this design system sat unreachable at /os. Same contract:
   Burse sends a kind and a payload to /tv/show and never describes how it
   looks; the page owns layout and pacing.

   Everything renders through textContent-equivalent JSX interpolation, never
   dangerouslySetInnerHTML: this text comes from Burse and from the web, and
   the stage must not run it. The one exception is the `html` kind, which is
   sandboxed with no same-origin, so a fragment cannot reach the page or its
   token.
   =========================================================================== */

const Eb = ({ children }) => <span className="eb">{children}</span>

/* --- face: presence, his face owning the frame --------------------------- */
function Presence({ p, state }) {
  const [now, setNow] = useState(() => clock())
  useEffect(() => {
    const id = setInterval(() => setNow(clock()), 10000)
    return () => clearInterval(id)
  }, [])
  const face = ['idle', 'listening', 'thinking', 'speaking'].includes(p.state || p.face)
    ? (p.state || p.face) : state
  return (
    <div className="stage-view stage-presence">
      <span className="stage-clock num">{now}</span>
      <FaceClip state={face} size={452} />
      <span className="eb">{p.note || face}</span>
    </div>
  )
}

/* --- cards: the deck, page-owned pacing ---------------------------------- */
function Deck({ p }) {
  const cards = Array.isArray(p.cards) ? p.cards : []
  const [at, setAt] = useState(0)
  const dwell = Math.max(2, Math.min(60, Number(p.dwell) || 7)) * 1000

  useEffect(() => { setAt(0) }, [p])
  useEffect(() => {
    if (cards.length < 2) return
    const id = setTimeout(() => setAt((n) => (n + 1) % cards.length), dwell)
    return () => clearTimeout(id)
  }, [at, cards.length, dwell, p])

  const c = cards[at] || {}
  const accent = c.accent === 'good' ? 'var(--up)'
    : c.accent === 'bad' ? 'var(--dn)'
      : c.accent === 'warn' ? 'var(--coral)' : 'var(--tint)'
  return (
    <div className="stage-view stage-deck">
      <div className="row" style={{ width: '100%' }}>
        <Eb>{p.title || 'deck'}</Eb>
        <span className="sp" />
        <span className="mono num">{cards.length ? `${at + 1} / ${cards.length}` : '0 / 0'}</span>
      </div>
      <div className="pod stage-card" style={{ '--tint': accent }}>
        {c.eyebrow ? <Eb>{c.eyebrow}</Eb> : null}
        <div className="stage-headline">{c.headline || ''}</div>
        {c.body ? <div className="sub stage-body">{c.body}</div> : null}
        {c.meta ? <span className="mono">{c.meta}</span> : null}
      </div>
      <div className="stage-rail">
        {cards.map((_, i) => <i key={i} className={i === at ? 'on' : undefined} />)}
      </div>
    </div>
  )
}

/* --- text: one card, said once, readable from the bed -------------------- */
function TextCard({ p }) {
  return (
    <div className="stage-view">
      <div className="pod stage-card stage-text">
        {p.title ? <div className="stage-headline">{p.title}</div> : null}
        <div className="sub stage-body">{p.body || p.text || ''}</div>
      </div>
    </div>
  )
}

function Image({ p }) {
  return (
    <div className="stage-view stage-dark">
      <img className="stage-img" src={p.src || p.url || ''} alt="" />
    </div>
  )
}

/* url uses an iframe in a plain browser, and most real sites refuse to be
   framed; on the appliance the panel kind is the real path. It stays because
   it already existed. */
function UrlFrame({ p }) {
  return (
    <div className="stage-view stage-dark">
      <iframe className="stage-frame" title="url"
        sandbox="allow-scripts allow-same-origin allow-forms"
        src={p.src || p.url || ''} />
    </div>
  )
}

/* html is Burse sending layout, which is the opposite of the contract. It
   stays sandboxed: no same-origin, so a fragment cannot reach the token. */
function HtmlFrame({ p }) {
  return (
    <div className="stage-view stage-dark">
      <iframe className="stage-frame" title="html"
        sandbox="allow-scripts" srcDoc={p.html || ''} />
    </div>
  )
}

/* The panel is a native WKWebView that BurseStage.app draws OVER the window.
   This view is the backdrop and the plain-browser fallback. */
function PanelBackdrop({ p }) {
  const src = p.src || p.url || ''
  return (
    <div className="stage-view stage-dark stage-panel">
      <span className="eb">{NATIVE ? 'browser panel'
        : 'browser panel · fallback iframe (most sites refuse it)'}
        {' · '}{p.size || 'card'}{p.at ? ` · ${p.at}` : ''}</span>
      {!NATIVE && (
        <iframe className="stage-frame" title="panel"
          sandbox="allow-scripts allow-same-origin allow-forms" src={src} />
      )}
    </div>
  )
}

/* An unknown kind must be loud. Silence is how four kinds went missing. */
function Unknown({ s }) {
  return (
    <div className="stage-view">
      <div className="pod stage-card">
        <Eb>stage does not know this kind</Eb>
        <div className="stage-headline">{String(s.kind)}</div>
        <span className="mono">{JSON.stringify(s.payload || {}).slice(0, 300)}</span>
      </div>
    </div>
  )
}

export default function StageLayer({ s, state }) {
  const p = s.payload || {}
  switch (s.kind) {
    case 'face': return <Presence p={p} state={state} />
    case 'cards': return <Deck p={p} />
    case 'text': return <TextCard p={p} />
    case 'image': return <Image p={p} />
    case 'url': return <UrlFrame p={p} />
    case 'html': return <HtmlFrame p={p} />
    case 'panel': return <PanelBackdrop p={p} />
    case 'black': return <div className="stage-black" />
    default: return <Unknown s={s} />
  }
}

/* --- symbols --------------------------------------------------------------
   Transient by design: a symbol plays OVER whatever is showing and takes
   itself down, because a model cannot be trusted to clean up after itself.
   The screen underneath keeps running, which the wireframe never managed. */
const MOTIONS = new Set(['pop', 'shake', 'spin', 'drift', 'pulse'])

export function SymbolOverlay({ p }) {
  const [gone, setGone] = useState(false)
  const hold = Math.max(1, Math.min(30, Number(p.hold) || 3)) * 1000
  useEffect(() => {
    setGone(false)
    const id = setTimeout(() => setGone(true), hold)
    return () => clearTimeout(id)
  }, [p, hold])
  if (gone) return null
  const motion = MOTIONS.has(p.motion) ? p.motion : 'pop'
  return (
    <div className="stage-symbol">
      <div className={`stage-glyph m-${motion}`}>{String(p.glyph || '?').slice(0, 8)}</div>
      {p.label ? <div className="sub">{p.label}</div> : null}
    </div>
  )
}
