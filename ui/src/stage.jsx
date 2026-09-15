import Answer from './Answer'
import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { NATIVE } from './bridge'
import { TOKEN } from './token'

/* The deck's photos come through the room's own /photo route (see glow), and
   every route but the static assets wants the token. An <img> cannot send a
   header, so the token rides on the URL, the way the phone bookmarks do. */
function withToken(src) {
  const s = String(src || '')
  if (!s.startsWith('/photo') || !TOKEN) return s
  return s + (s.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(TOKEN)
}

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

/* --- the glow: one vivid colour from the picture on the screen ------------
   The backlight behind the TV wears it (homectl/glow.py). The page does the
   looking because a screen capture is what used to make the TV lag: the
   photo is drawn onto a 32x18 canvas and the pixels are averaged, weighted
   towards saturated mid-tones so a sunset reads orange rather than beige.
   The result is pushed to full saturation, because a bulb showing a muddy
   colour just looks broken. A photo the canvas may not read (another
   origin) yields null, and the glow holds its last colour. */
export function glowFromPixels(data) {
  let R = 0, G = 0, B = 0, W = 0
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i], g = data[i + 1], b = data[i + 2]
    const max = Math.max(r, g, b), min = Math.min(r, g, b)
    const l = (max + min) / 510
    const s = max === min ? 0 : (max - min) / (255 - Math.abs(max + min - 255))
    const w = s * s * Math.max(0.05, 1 - Math.abs(l - 0.5) * 1.6) + 0.01
    R += r * w; G += g * w; B += b * w; W += w
  }
  if (!W) return null
  let r = R / W / 255, g = G / W / 255, b = B / W / 255
  /* to HSL, then s up and l to the middle, then back */
  const max = Math.max(r, g, b), min = Math.min(r, g, b)
  let h = 0
  if (max !== min) {
    const d = max - min
    h = max === r ? ((g - b) / d + (g < b ? 6 : 0))
      : max === g ? (b - r) / d + 2 : (r - g) / d + 4
    h /= 6
  }
  const s = 0.9, l = 0.5
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s, pp = 2 * l - q
  const f = (t) => {
    t = (t + 1) % 1
    if (t < 1 / 6) return pp + (q - pp) * 6 * t
    if (t < 1 / 2) return q
    if (t < 2 / 3) return pp + (q - pp) * (2 / 3 - t) * 6
    return pp
  }
  const hex = (v) => Math.round(v * 255).toString(16).padStart(2, '0')
  return hex(f(h + 1 / 3)) + hex(f(h)) + hex(f(h - 1 / 3))
}

export function sampleGlow(src, cb) {
  const img = new window.Image()
  img.onload = () => {
    try {
      const w = 32, h = 18
      const c = document.createElement('canvas')
      c.width = w; c.height = h
      const g = c.getContext('2d')
      g.drawImage(img, 0, 0, w, h)
      cb(glowFromPixels(g.getImageData(0, 0, w, h).data))
    } catch { cb(null) }
  }
  img.onerror = () => cb(null)
  img.src = src
}

/* --- cards: a deck, shown one at a time, page-owned pacing -----------------
   A card with `image` is a photo and fills the frame, drifting a little for
   as long as it is up. Anything else is words, centred, above an optional
   `hero`: a header picture the page sizes itself (see Hero), which is how a
   news card gets the story's photograph without the server guessing how big
   a television is.

   Every swap tells the app which card is up and where it came from
   (`onCard`), and the app acks both to the server, so asking about a
   headline can open the real article. A photo also reports its colour
   (`onGlow`); anything else reports null. */
/* A card's header picture. The server hands over whatever size the publisher
   published, from a 700-pixel wide thumbnail to a 1500-pixel photograph, so
   the page does the sizing: a fixed 16:9 box, cropped to fill, wide enough to
   read across the bedroom and short enough that the headline under it still
   fits on the screen.

   A publisher's picture is the one thing on this deck that is fetched from
   somebody else's server, so it is allowed to fail. It fades in once it has
   actually decoded, and a picture that never arrives leaves a words-only
   card rather than a grey hole where a photograph should be. */
function Hero({ src }) {
  const [ok, setOk] = useState(false)
  const [dead, setDead] = useState(false)
  if (dead) return null
  /* A tiny picture counts as a failure, not a picture. A CDN that refuses a
     request answers with a 1x1 pixel rather than an error, and a 1x1 pixel
     fires `onload`, so the card stretched it over the whole box and drew a
     grey smear. Anything narrower than 200 is not a photograph. */
  const settle = (e) => {
    if ((e.target.naturalWidth || 0) < 200) setDead(true)
    else setOk(true)
  }
  return (
    <motion.img className="hero" src={withToken(src)} alt="" draggable="false"
      initial={{ opacity: 0 }} animate={{ opacity: ok ? 1 : 0 }}
      transition={{ duration: 0.5, ease: EASE }}
      onLoad={settle} onError={() => setDead(true)} />
  )
}

function Deck({ p, onCard, onGlow }) {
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
    onCard?.(String(c.about || [c.eyebrow, c.headline, c.body].filter(Boolean).join(': ')).slice(0, 240),
             String(c.open || ''))
  }, [at, p, onCard])
  useEffect(() => {
    if (!c.image) { onGlow?.(null); return }
    let live = true
    sampleGlow(withToken(c.image), (hex) => { if (live) onGlow?.(hex) })
    return () => { live = false }
  }, [at, p, onGlow])

  return (
    <div className="stage-view stage-deck">
      <AnimatePresence mode="wait">
        {c.image ? (
          <motion.div key={`img-${at}`} className="photo"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            transition={{ duration: 0.9, ease: EASE }}>
            <motion.img src={withToken(c.image)} alt=""
              initial={{ scale: 1 }} animate={{ scale: 1.06 }}
              transition={{ duration: dwell / 1000 + 1, ease: 'linear' }} />
          </motion.div>
        ) : (
          <motion.div key={`card-${at}`} className="card" {...RISE}>
            {c.hero ? <Hero key={c.hero} src={c.hero} /> : null}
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

export default function StageLayer({ s, onCard, onGlow }) {
  const p = s.payload || {}
  switch (s.kind) {
    case 'answer': return <Answer p={p} />
    case 'cards': return <Deck p={p} onCard={onCard} onGlow={onGlow} />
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

/* --- echo -----------------------------------------------------------------
   "/echo Steven 🔥" from Telegram. The iMessage echo: one big copy lands in
   the middle, then dozens more pop in all over the frame, at every size and
   tilt, over about two seconds, while the room says the word in eight
   octaves and the lights hit on each one. Transient, like a symbol: it plays
   over whatever is showing and takes itself down after `hold` seconds.

   The scatter is seeded from the payload so the page draws the same picture
   on every poll while the state is up, and a fresh picture for the next
   echo (the server sends a new seed each time). */
const ECHO_COLOURS = ['#fffce1', '#ffd60a', '#ff2d55', '#1a8ed2', '#30d158',
                      '#bf5af2', '#ff9f0a', '#64d2ff']

function seeded(seed) {
  let s = (Number(seed) || 1) >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 4294967296
  }
}

export function EchoOverlay({ p }) {
  const [gone, setGone] = useState(false)
  const word = String(p.word || '').slice(0, 24)
  const emoji = String(p.emoji || '').slice(0, 8)
  const count = Math.max(8, Math.min(80, Number(p.count) || 40))
  const hold = Math.max(2, Math.min(30, Number(p.hold) || 8)) * 1000

  useEffect(() => {
    setGone(false)
    const id = setTimeout(() => setGone(true), hold)
    return () => clearTimeout(id)
  }, [p, hold])

  const items = useMemo(() => {
    const rnd = seeded(p.seed || word.length * 7919 + emoji.length)
    const out = []
    const both = word && emoji
    for (let i = 0; i < count; i++) {
      const isEmoji = both ? i % 3 === 2 : !word
      const txt = isEmoji ? emoji : word
      if (i === 0 && word) {
        out.push({ txt: word, x: 50, y: 46, size: 13, rot: 0, delay: 0,
                   colour: ECHO_COLOURS[0], weight: 800 })
        continue
      }
      out.push({
        txt,
        x: 6 + rnd() * 88,
        y: 8 + rnd() * 84,
        size: isEmoji ? 3 + rnd() * 6 : 2.2 + rnd() * 5.5,
        rot: (rnd() - 0.5) * 40,
        delay: 0.18 + i * (2.4 / count) + rnd() * 0.08,
        colour: ECHO_COLOURS[Math.floor(rnd() * ECHO_COLOURS.length)],
        weight: rnd() > 0.5 ? 800 : 600,
      })
    }
    return out
  }, [p, word, emoji, count])

  if (gone) return null
  return (
    <div className="stage-echo">
      {items.map((it, i) => (
        <span key={i} className="echo-item"
          style={{ left: `${it.x}%`, top: `${it.y}%`, fontSize: `${it.size}vw`,
                   color: it.colour, fontWeight: it.weight,
                   '--rot': `${it.rot}deg`, animationDelay: `${it.delay}s, ${it.delay + 0.5}s` }}>
          {it.txt}
        </span>
      ))}
    </div>
  )
}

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
