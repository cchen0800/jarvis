import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { NATIVE } from './bridge'

/* ===========================================================================
   THE STAGE KINDS

   Burse sends a kind and a payload to /tv/show and never describes how it
   looks; this page owns layout, motion and pacing. Each kind takes the whole
   frame while it is up. There is no chrome around any of them.

   Everything renders through JSX interpolation, never dangerouslySetInnerHTML:
   this text comes from Burse and from the web, and the stage must not run it.
   The one exception is the `html` kind, which is sandboxed with no
   same-origin, so a fragment cannot reach the page or its token.
   =========================================================================== */

const EASE = [0.22, 1, 0.36, 1]
const RISE = {
  initial: { opacity: 0, y: 18 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, y: -12 },
  transition: { duration: 0.55, ease: EASE },
}

/* --- cards: a deck, shown one at a time, page-owned pacing -----------------
   A card with `image` is a photo and fills the frame, drifting a little for
   as long as it is up. Anything else is words, centred. Every swap tells the
   app which card is up (`onCard`), and the app acks it to the server. */
function Deck({ p, onCard }) {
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
  useEffect(() => {
    onCard?.(String(c.about || [c.eyebrow, c.headline, c.body].filter(Boolean).join(': ')).slice(0, 240))
  }, [at, p, onCard])

  return (
    <div className="stage-view stage-deck">
      <AnimatePresence mode="wait">
        {c.image ? (
          <motion.div key={`img-${at}`} className="photo"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            transition={{ duration: 0.9, ease: EASE }}>
            <motion.img src={c.image} alt=""
              initial={{ scale: 1 }} animate={{ scale: 1.06 }}
              transition={{ duration: dwell / 1000 + 1, ease: 'linear' }} />
          </motion.div>
        ) : (
          <motion.div key={`card-${at}`} className="card" {...RISE}>
            {c.eyebrow ? <span className="eyebrow">{c.eyebrow}</span> : null}
            <div className="headline">{c.headline || ''}</div>
            {c.body ? <div className="body">{c.body}</div> : null}
            {c.meta ? <span className="meta">{c.meta}</span> : null}
          </motion.div>
        )}
      </AnimatePresence>
      {cards.length > 1 && (
        <div className="rail">
          {cards.map((_, i) => <i key={i} className={i === at ? 'on' : undefined} />)}
        </div>
      )}
    </div>
  )
}

/* --- text: one card, said once, readable from the bed -------------------- */
function TextCard({ p }) {
  return (
    <div className="stage-view stage-text">
      <motion.div className="card" {...RISE}>
        {p.title ? <div className="headline">{p.title}</div> : null}
        <div className="body">{p.body || p.text || ''}</div>
      </motion.div>
    </div>
  )
}

function Image({ p }) {
  return (
    <div className="stage-view stage-fill">
      <motion.img className="stage-img" src={p.src || p.url || ''} alt=""
        initial={{ opacity: 0, scale: 1.02 }} animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.8, ease: EASE }} />
    </div>
  )
}

/* url uses an iframe in a plain browser, and most real sites refuse to be
   framed; on the appliance the panel kind is the real path. */
function UrlFrame({ p }) {
  return (
    <div className="stage-view stage-fill">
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
    <div className="stage-view stage-fill">
      <iframe className="stage-frame" title="html"
        sandbox="allow-scripts" srcDoc={p.html || ''} />
    </div>
  )
}

/* The panel is a native WKWebView that BurseStage.app draws OVER the window.
   This view is the black behind it, and the plain-browser fallback. */
function PanelBackdrop({ p }) {
  const src = p.src || p.url || ''
  return (
    <div className="stage-view stage-fill">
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
    <div className="stage-view stage-text">
      <div className="card">
        <span className="eyebrow">stage does not know this kind</span>
        <div className="headline">{String(s.kind)}</div>
        <span className="meta">{JSON.stringify(s.payload || {}).slice(0, 300)}</span>
      </div>
    </div>
  )
}

export default function StageLayer({ s, onCard }) {
  const p = s.payload || {}
  switch (s.kind) {
    case 'cards': return <Deck p={p} onCard={onCard} />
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
   itself down, because a model cannot be trusted to clean up after itself. */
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
  const motion_ = MOTIONS.has(p.motion) ? p.motion : 'pop'
  return (
    <div className="stage-symbol">
      <div className={`stage-glyph m-${motion_}`}>{String(p.glyph || '?').slice(0, 8)}</div>
      {p.label ? <div className="body">{p.label}</div> : null}
    </div>
  )
}
