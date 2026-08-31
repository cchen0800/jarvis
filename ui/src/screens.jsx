import { useState } from 'react'
import Icon from './Icons'
import Orb from './Orb'
import FaceClip from './FaceClip'
import { useEndpoint, failed, post } from './api'

/* ===========================================================================
   The seven screens. Every pod is fed by an endpoint server.py already serves.

   The rule from the design holds here and it is the whole reason these screens
   are trustworthy: where a number is not available, the pod shows a labelled
   gap, never a guess. In the dev profile /finances has no database and
   /speakers has no pyatv, and both say so on screen instead of showing a
   plausible figure.
   =========================================================================== */

const Pod = ({ children, cls = '', tint, style }) => (
  <div className={`pod ${cls}`} style={{ ...(tint ? { '--tint': `var(--t-${tint})` } : {}), ...style }}>
    {children}
  </div>
)
const Eb = ({ children }) => <span className="eb">{children}</span>
const Blank = ({ children }) => <span className="blank">{children}</span>
const Meter = ({ pct, tint }) => (
  <div className="meter"><i style={{ width: `${Math.max(0, Math.min(100, pct))}%`, ...(tint ? { background: `var(--t-${tint})` } : {}) }} /></div>
)
const Sp = () => <span className="sp" />

function ago(t) {
  if (!t) return null
  const s = Math.max(0, Math.floor(Date.now() / 1000 - t))
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}

const money = (n) => (n == null ? null : `$${Number(n).toFixed(2)}`)
const sceneLabel = (s) => (s ? s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase()) : null)
const daypart = (d = new Date()) => {
  const h = d.getHours()
  if (h < 12) return 'morning'
  if (h < 18) return 'afternoon'
  return 'evening'
}
const localDay = (d = new Date()) => [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'),
  String(d.getDate()).padStart(2, '0')].join('-')
const durationLabel = (minutes) => {
  if (minutes == null) return null
  const n = Math.max(0, Number(minutes))
  if (n < 1) return 'under a minute'
  if (n < 60) return `${Math.ceil(n)} min`
  const hours = Math.floor(n / 60)
  const mins = Math.round(n % 60)
  return `${hours}h${mins ? ` ${mins}m` : ''}`
}

/* --------------------------------------------------------------------------
   HOME: the orb is the anchor, everything else is a pod around it
   -------------------------------------------------------------------------- */
export function Home({ state }) {
  const [room] = useEndpoint('/room', 8000)
  const [screen] = useEndpoint('/screen', 8000)
  const [ambient] = useEndpoint('/ambient', 15000)
  const [timers] = useEndpoint('/timers', 3000)
  const [health] = useEndpoint('/health', 15000)
  const [dashboard] = useEndpoint('/dashboard', 120000)

  const lights = room?.lights ?? []
  const on = lights.filter((l) => l.on)
  const avg = on.length ? Math.round(on.reduce((a, l) => a + (l.brightness ?? 0), 0) / on.length) : 0
  const playing = screen?.playing
  const track = playing?.title ?? playing?.track ?? playing?.name
  const timerList = Array.isArray(timers) ? timers : []
  const nextTimer = timerList[0]
  const briefDone = ambient?.brief_done_on === localDay()
  const held = screen?.held ?? ambient?.held ?? 0
  const scene = sceneLabel(room?.scene)
  const reachable = lights.length > 0 && lights.every((l) => l.reachable !== false)
  const tasks = dashboard?.tasks ?? []
  const news = dashboard?.news ?? []

  const reminder = nextTimer
    ? { title: nextTimer.label || 'Timer', detail: `In ${durationLabel(nextTimer.in_minutes)} · ${nextTimer.fires}` }
    : held
      ? { title: `${held} update${held === 1 ? '' : 's'} waiting`, detail: 'I’ll bring them up when the room is quiet.' }
      : !briefDone
        ? { title: 'Morning brief ahead', detail: ambient?.brief_hour != null ? `Ready after ${ambient.brief_hour}:00.` : 'Waiting for your day to start.' }
        : { title: 'Nothing needs you', detail: 'I’ll surface the next thing when timing matters.' }

  const presence = state === 'listening' ? 'I’m listening.'
    : state === 'thinking' ? 'Give me a second.'
      : state === 'speaking' ? 'Here’s what I found.'
        : 'I’m here when you need me.'

  return (
    <>
      <Pod cls="home-rail home-rail-left pod-q">
        <div className="row"><Eb>on deck</Eb><Sp /><span className="mono">{tasks.length || 'no'} open</span></div>
        <div className="home-task-list">
          {tasks.length ? tasks.slice(0, 4).map((task, index) => (
            <div className="home-task" key={task.id}>
              <span className="home-task-index num">{String(index + 1).padStart(2, '0')}</span>
              <span>{task.text}</span>
            </div>
          )) : (
            <div className="home-empty">
              <span className="home-empty-mark">+</span>
              <div>
                <div className="home-rail-title">Your visible list is clear.</div>
                <span className="bd-s">Say “put ___ on my home screen.”</span>
              </div>
            </div>
          )}
        </div>
        <Sp />
        <div className="rule" />
        <div className="home-rail-section">
          <span className="home-kicker"><Icon name="bell" /> Smart reminder</span>
          <div className="home-reminder-title">{reminder.title}</div>
          <span className="bd-s">{reminder.detail}</span>
        </div>
        <div className="home-privacy"><Icon name="eye" /> Only things you choose to show appear here.</div>
      </Pod>

      <div className="home-core">
        <div className="home-core-label"><span className={`dot ${health?.ok ? 'dot-live' : ''}`} /> Jarvis</div>
        <FaceClip state={state} size={250} anchor />
        <div className="home-greeting">Good {daypart()}, Chris.</div>
        <div className="home-north-star">Build leverage. Keep the day yours.</div>
        <div className="home-presence">{presence}</div>
        <div className="home-core-status">
          <span>{scene ?? 'Bedroom'}</span><i />
          <span>{on.length ? `${on.length} light${on.length === 1 ? '' : 's'} · ${avg}%` : 'Lights off'}</span><i />
          <span>{playing?.playing ? (track ?? 'Playing') : 'Quiet'}</span>
        </div>
      </div>

      <Pod cls="home-rail home-rail-right pod-q">
        <div className="row"><Eb>the signal</Eb><Sp /><span className="mono">not the scroll</span></div>
        <div className="home-news-list">
          {news.length ? news.slice(0, 4).map((item) => (
            <div className="home-news" key={`${item.source}-${item.title}`}>
              <div className="home-news-meta">
                <span>{item.topic}</span><i />
                <span>{item.source}</span>
              </div>
              <div className="home-news-title">{item.title}</div>
              <span className="mono num">{item.published_at ? ago(item.published_at) : 'recent'}</span>
            </div>
          )) : (
            <div className="home-empty home-empty-news">
              <span className="home-empty-mark"><Icon name="spark" /></span>
              <div>
                <div className="home-rail-title">News is quiet right now.</div>
                <span className="bd-s">I’ll keep checking AI, markets, and Los Angeles.</span>
              </div>
            </div>
          )}
        </div>
        <Sp />
        <div className="home-privacy"><span className={`dot ${reachable ? 'dot-live' : ''}`} />
          {dashboard?.news_updated_at ? `Updated ${ago(dashboard.news_updated_at)}` : reachable ? 'Room systems ready' : 'Checking the room'}</div>
      </Pod>
    </>
  )
}

/* --------------------------------------------------------------------------
   ROOMS: /room and /scenes. Real light names, real scene names.
   -------------------------------------------------------------------------- */
export function Rooms() {
  const [room] = useEndpoint('/room', 5000)
  const [scenes] = useEndpoint('/scenes', 120000)
  const lights = room?.lights ?? []
  const list = Array.isArray(scenes) ? scenes : []

  return (
    <>
      <Pod cls="pod-t w2 h2" tint="live">
        <div className="row"><Eb>lights</Eb><Sp />
          <span className="mono">{lights[0]?.transport ?? 'govee'} · {lights.length} devices</span></div>
        <div className="list" style={{ flex: '1 1 auto' }}>
          {lights.length === 0 && <div><span className="bd-s">No lights reported.</span></div>}
          {lights.map((l) => (
            <div key={l.id}>
              <span className="dot" style={{ background: l.on ? 'var(--t-live)' : 'var(--ink-4)' }} />
              <div className="col" style={{ flex: '1 1 auto', gap: 7, minWidth: 0 }}>
                <div className="row">
                  <span style={{ fontSize: 16, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{l.name}</span>
                  <Sp />
                  <span className="mono num">{l.on ? `${l.brightness ?? 0}%` : 'off'}</span>
                </div>
                <Meter pct={l.on ? (l.brightness ?? 0) : 0} />
              </div>
              {l.on && l.color && (
                <span style={{ width: 14, height: 14, borderRadius: 4, flex: '0 0 auto',
                  background: `#${l.color}`, border: '1px solid var(--line)' }} />
              )}
            </div>
          ))}
        </div>
      </Pod>

      <Pod>
        <Eb>scene</Eb>
        <div className="hd-s">{sceneLabel(room?.scene) ?? 'None set'}</div>
        <Sp />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 9 }}>
          {list.slice(0, 6).map((s) => (
            <span key={s.name} className={`pill ${s.name === room?.scene ? '' : 'pill-q'}`}
              style={{ fontSize: 13, padding: '10px 14px' }}>{s.label}</span>
          ))}
        </div>
      </Pod>

      <Pod cls="pod-q">
        <Eb>the room, as jarvis sees it</Eb>
        <div className="col" style={{ gap: 13 }}>
          <div className="row"><span className="dot dot-live" />
            <span className="bd" style={{ color: 'var(--ink)' }}>
              {lights.filter((l) => l.on).length} of {lights.length} on
            </span></div>
          <div className="row"><Icon name="bulb" /><span className="bd">
            {lights.every((l) => l.reachable) ? 'All reachable' : 'Some unreachable'}</span></div>
          <div className="row"><Icon name="clock" /><span className="bd">
            {room?.at ? `Read ${ago(room.at)}` : 'No reading'}</span></div>
        </div>
      </Pod>

      <Pod cls="pod-q w3" style={{ gap: 10, padding: '16px 22px' }}>
        <div className="row"><Eb>hidden from jarvis, on purpose</Eb><Sp />
          <div className="row" style={{ gap: 8 }}>
            <Blank>living room</Blank><Blank>kitchen</Blank><Blank>hall</Blank>
          </div>
        </div>
        <span className="bd-s">“Lights off” means the devices above and nothing else.</span>
      </Pod>
    </>
  )
}

/* --------------------------------------------------------------------------
   MEDIA: /screen.playing and /speakers
   -------------------------------------------------------------------------- */
export function Media() {
  const [screen] = useEndpoint('/screen', 6000)
  const [speakers] = useEndpoint('/speakers', 30000)
  const playing = screen?.playing
  const live = playing?.playing

  return (
    <>
      <Pod cls="pod-t w2" tint="soft" style={{ padding: 0, overflow: 'hidden' }}>
        <div className="row" style={{ alignItems: 'stretch', gap: 0, height: '100%' }}>
          <div style={{ flex: '0 0 200px', position: 'relative',
            background: live ? 'linear-gradient(150deg,#0b6ba8,#b9b8d8 46%,#f07a52)'
              : 'linear-gradient(150deg,#14121f,#1a1826)' }}>
            {live && <span style={{ position: 'absolute', inset: 0,
              background: 'radial-gradient(60% 50% at 30% 24%,rgb(255 255 255 / .34),transparent 70%)' }} />}
          </div>
          <div className="col" style={{ flex: '1 1 auto', padding: '20px 22px', gap: 16, minWidth: 0 }}>
            <Eb>now playing</Eb>
            {live ? (
              <div className="col" style={{ gap: 4 }}>
                <span className="hd" style={{ fontSize: 34 }}>{playing.title ?? 'Playing'}</span>
                <span className="bd">{playing.artist ?? ''}</span>
              </div>
            ) : (
              <div className="col" style={{ gap: 8 }}>
                <span className="hd" style={{ fontSize: 34, color: 'var(--ink-3)' }}>Silent</span>
                <span className="bd">Nothing is playing in the bedroom.</span>
              </div>
            )}
            <Sp />
            <div className="row" style={{ gap: 9 }}>
              <span className="pill"><Icon name={live ? 'pause' : 'play'} /></span>
              <span className="pill pill-q"><Icon name="next" /></span>
              <Sp />
              <span className="mono">{playing?.speaker ?? 'HomePod'}</span>
            </div>
          </div>
        </div>
      </Pod>

      <Pod>
        <div className="row"><Eb>the tv</Eb><Sp /><span className="mono">fire tv</span></div>
        <div style={{ aspectRatio: '16/9', borderRadius: 8, border: '1px solid var(--line)',
          position: 'relative', overflow: 'hidden', background: '#060512' }}>
          <span style={{ position: 'absolute', inset: 0,
            background: 'radial-gradient(50% 60% at 50% 60%,rgb(230 74 34 / .20),transparent 72%)' }} />
          <div style={{ position: 'absolute', left: '50%', top: '50%', transform: 'translate(-50%,-50%)' }}>
            <Orb state="idle" size={46} />
          </div>
        </div>
        <Sp />
        <div className="row" style={{ gap: 9 }}>
          <span className="pill pill-q"><Icon name="play" /> Wake it</span>
          <span className="pill pill-g"><Icon name="arw" /> Cast</span>
        </div>
      </Pod>

      <Pod cls="w2">
        <div className="row"><Eb>speakers</Eb><Sp /><span className="mono">airplay</span></div>
        {failed(speakers) ? (
          <div className="col" style={{ gap: 10 }}>
            <Blank>not wired up here</Blank>
            <span className="bd-s">
              {speakers?.error ?? 'No response'}: the speaker list needs pyatv, which the
              dev profile does not install.
            </span>
          </div>
        ) : (
          <div className="list">
            {(speakers?.speakers ?? speakers ?? []).map((s, i) => (
              <div key={s.name ?? i}><span className="dot" />
                <span style={{ fontSize: 16, flex: 1 }}>{s.name ?? String(s)}</span>
                <span className="mono">{s.model ?? ''}</span></div>
            ))}
          </div>
        )}
      </Pod>

      <Pod cls="pod-q">
        <Eb>pinned to the tv</Eb>
        <div className="list">
          <div><Icon name="wave" /><span className="bd" style={{ flex: 1, color: 'var(--ink)' }}>Kalshi board</span>
            <span className="mono">trade.</span></div>
          <div><Icon name="run" /><span className="bd" style={{ flex: 1, color: 'var(--ink)' }}>Skate film room</span>
            <span className="mono">ollie.</span></div>
          <div><Icon name="eye" /><span className="bd" style={{ flex: 1, color: 'var(--ink)' }}>The face</span>
            <span className="mono">/os</span></div>
        </div>
      </Pod>
    </>
  )
}

/* --------------------------------------------------------------------------
   MONEY: /finances and /screen.money. Honest about a missing database.
   -------------------------------------------------------------------------- */
export function Money() {
  const [fin] = useEndpoint('/finances', 60000)
  const [screen] = useEndpoint('/screen', 30000)
  const down = failed(fin)

  return (
    <>
      <Pod cls="pod-t w2" tint="data">
        <div className="row"><Eb>net worth</Eb><Sp />
          <span className="mono">finhub · read only</span></div>
        {down ? (
          <div className="row" style={{ alignItems: 'flex-end', gap: 28 }}>
            <div className="col" style={{ gap: 10 }}>
              <Blank>finhub unreachable</Blank>
              <span className="bd-s" style={{ maxWidth: '38ch' }}>
                {fin?.error ?? 'No response'}. FinHub holds the real figure; Jarvis reads it
                and never stores it, so with FinHub down there is nothing to show and
                nothing is invented.
              </span>
            </div>
          </div>
        ) : (
          <div className="row" style={{ alignItems: 'flex-end', gap: 28 }}>
            <span className="stat num">{money(fin.net_worth) ?? '-'}</span>
          </div>
        )}
      </Pod>

      <Pod>
        <Eb>today</Eb>
        {down ? <Blank>finhub</Blank> : <span className="stat num up">{money(fin.today) ?? '-'}</span>}
        <div className="rule" />
        <div className="col" style={{ gap: 11 }}>
          <div className="row"><span className="mono">kalshi</span><Sp />
            {failed(screen?.money) ? <Blank>offline</Blank>
              : <span className="num" style={{ fontSize: 16 }}>{screen.money.open ?? '-'}</span>}</div>
          <div className="row"><span className="mono">cash</span><Sp /><Blank>finhub</Blank></div>
        </div>
      </Pod>

      <Pod cls="w2">
        <div className="row"><Eb>positions</Eb><Sp /><span className="mono">kalshi</span></div>
        {failed(screen?.money) ? (
          <div className="col" style={{ gap: 10 }}>
            <Blank>pricer offline</Blank>
            <span className="bd-s">{screen?.money?.error ?? 'No response'}</span>
          </div>
        ) : (
          <div className="list">
            {(screen.money.positions ?? []).map((p, i) => (
              <div key={i}><span className="dot" />
                <span style={{ fontSize: 16, flex: 1 }}>{p.title ?? p.ticker}</span>
                <span className="mono num">{p.price ?? ''}</span></div>
            ))}
          </div>
        )}
      </Pod>

      <Pod cls="pod-q">
        <div className="row"><Icon name="lock" /><Eb>what he says out loud</Eb></div>
        <span className="bd-s">Position counts, resolved P&amp;L, and anything already
          public. Never balances, never account numbers, and never while the TV is
          casting.</span>
        <Sp />
        <span className="mono">tailnet only</span>
      </Pod>
    </>
  )
}

/* --------------------------------------------------------------------------
   VOICE: /conversation, /costs, /attention
   -------------------------------------------------------------------------- */
function MicPod() {
  /* Which physical input the local ear captures from. GET /mic lists what
     ears can see; a click posts the full device name and ears reopens its
     stream on it within a couple of seconds. `picked` is optimistic so the
     choice reads back before the next poll. */
  const [mic] = useEndpoint('/mic/inputs', 8000)
  const [picked, setPicked] = useState(null)
  const devices = mic?.devices ?? []
  const want = (picked ?? mic?.wanted ?? '').toLowerCase()
  const choose = (name) => {
    setPicked(name)
    post('/mic/inputs', { name }).catch(() => setPicked(null))
  }
  return (
    <Pod cls="pod-q">
      <Eb>microphone</Eb>
      <div className="list">
        {devices.length === 0 && (
          <div><span className="bd-s">
            {mic && mic.local === false
              ? 'Local capture is off (set EARS_MIC=local).'
              : 'No inputs reported yet; is ears running?'}
          </span></div>
        )}
        {devices.map((name) => (
          <div key={name} onClick={() => choose(name)}
               style={{ cursor: 'pointer' }}>
            <span className="dot" style={{
              background: name === mic?.active ? 'var(--up)'
                : want && name.toLowerCase().includes(want) ? 'var(--tint)'
                : 'var(--ink-4)' }} />
            <span className="bd-s" style={{ flex: '1 1 auto', minWidth: 0 }}>{name}</span>
            {name === mic?.active && <span className="mono">live</span>}
          </div>
        ))}
      </div>
    </Pod>
  )
}

export function Voice({ state }) {
  const [log] = useEndpoint('/conversation', 6000)
  const [costs] = useEndpoint('/costs', 60000)
  const [att] = useEndpoint('/attention', 6000)
  const events = Array.isArray(log) ? log.slice(-7).reverse() : []
  const g = costs?.gemini

  return (
    <>
      <Pod cls="w2 h2">
        <div className="row"><Eb>sessions</Eb><Sp />
          <span className="mono">{g?.turns ?? 0} turns · {g?.model ?? 'gemini live'}</span></div>
        <div className="list" style={{ flex: '1 1 auto' }}>
          {events.length === 0 && <div><span className="bd-s">No conversation logged yet.</span></div>}
          {events.map((e, i) => (
            <div key={i}>
              <span className="dot" style={{
                background: e.kind === 'open' ? 'var(--up)'
                  : e.kind === 'close' ? 'var(--ink-4)' : 'var(--tint)' }} />
              <span className="mono" style={{ flex: '0 0 84px' }}>{e.kind}</span>
              <span className="bd-s" style={{ flex: '1 1 auto', minWidth: 0 }}>
                {e.route ? `via ${e.route}` : ''}
                {e.seconds != null ? `${e.route ? ' · ' : ''}${e.seconds.toFixed(0)}s` : ''}
                {e.turns != null ? ` · ${e.turns} turns` : ''}
              </span>
              <span className="mono num">{ago(e.t)}</span>
            </div>
          ))}
        </div>
      </Pod>

      <Pod cls="pod-bare" style={{ alignItems: 'center', justifyContent: 'center', gap: 20 }}>
        <FaceClip state={state} size={128} anchor />
        <div className="col" style={{ alignItems: 'center', gap: 7 }}>
          <Eb>{state}</Eb>
          <span className="bd-s" style={{ textAlign: 'center', maxWidth: '24ch' }}>
            {att?.asking ? (att.reason ?? 'Waiting on you.') : 'Say “Jarvis” to open a turn.'}
          </span>
        </div>
      </Pod>

      <Pod cls="pod-q">
        <Eb>this turn</Eb>
        <div className="list">
          <div><span className="mono" style={{ flex: 1 }}>route</span>
            <span className="bd-s">{events.find((e) => e.route)?.route ?? '-'}</span></div>
          <div><span className="mono" style={{ flex: 1 }}>model</span>
            <span className="bd-s" style={{ fontSize: 13 }}>{g?.model?.replace('-preview', '') ?? '-'}</span></div>
          <div><span className="mono" style={{ flex: 1 }}>audio in</span>
            <span className="bd-s num">{g?.tokens?.audio_in?.toLocaleString() ?? '-'}</span></div>
          <div><span className="mono" style={{ flex: 1 }}>spent</span>
            <span className="bd-s num">{money(g?.spent) ?? '-'}</span></div>
        </div>
      </Pod>

      <MicPod />
    </>
  )
}

/* --------------------------------------------------------------------------
   AUTOMATIONS: /ambient, /timers, /attention
   -------------------------------------------------------------------------- */
export function Automations() {
  const [amb] = useEndpoint('/ambient', 15000)
  const [timers] = useEndpoint('/timers', 3000)
  const list = Array.isArray(timers) ? timers : []

  const rules = amb ? [
    ['Wake', amb.alarm?.on
      ? `${String(amb.alarm.hour).padStart(2, '0')}:${String(amb.alarm.minute).padStart(2, '0')} ${amb.alarm.days}`
      : 'off', `Scene: ${sceneLabel(amb.wake_scene) ?? '-'}`, !!amb.alarm?.on],
    ['Morning brief', `${amb.brief_hour}:00`,
      amb.brief_done_on ? `Last ran ${amb.brief_done_on}` : 'Not run today', amb.brief_hour != null],
    ['Mood light', amb.mood_enabled ? 'By time of day' : 'off',
      `Slot: ${sceneLabel(amb.mood_slot) ?? '-'}`, !!amb.mood_enabled],
    ['Announcements', amb.announce_enabled ? 'When something matters' : 'off',
      amb.quiet_hours ? 'Quiet hours active' : `Quiet ${amb.quiet_window}`, !!amb.announce_enabled],
  ] : []

  return (
    <>
      <Pod cls="pod-t w3" tint="live">
        <div className="row"><Eb>automations</Eb><Sp />
          <span className="mono">{rules.filter((r) => r[3]).length} on · {rules.length} total</span></div>
        <div className="list">
          {rules.length === 0 && <div><span className="bd-s">Loading rules…</span></div>}
          {rules.map(([name, when, what, on]) => (
            <div key={name}>
              <span className={`dot ${on ? 'dot-live' : ''}`}
                style={{ background: on ? 'var(--up)' : 'var(--ink-4)' }} />
              <span style={{ fontSize: 16, flex: '0 0 168px', color: on ? 'var(--ink)' : 'var(--ink-3)' }}>{name}</span>
              <span className="bd-s" style={{ flex: '0 0 250px' }}>{when}</span>
              <span className="bd-s" style={{ flex: '1 1 auto', color: 'var(--ink-3)', minWidth: 0 }}>{what}</span>
              <span className="mono">{on ? 'on' : 'off'}</span>
            </div>
          ))}
        </div>
      </Pod>

      <Pod>
        <Eb>timers</Eb>
        {list.length === 0 ? (
          <>
            <span className="sub" style={{ color: 'var(--ink-3)' }}>None running</span>
            <Sp />
            <span className="bd-s">Ask for one and it counts down here.</span>
          </>
        ) : (
          <div className="col" style={{ gap: 16 }}>
            {list.map((t, i) => (
              <div key={i} className="col" style={{ gap: 8 }}>
                <div className="row"><span className="bd" style={{ flex: 1, color: 'var(--ink)' }}>{t.label ?? 'Timer'}</span>
                  <span className="mono num">{t.remaining ?? ''}</span></div>
                <Meter pct={t.pct ?? 0} />
              </div>
            ))}
          </div>
        )}
      </Pod>

      <Pod cls="pod-q">
        <Eb>quiet hours</Eb>
        <div className="row" style={{ alignItems: 'baseline', gap: 12 }}>
          <span className="stat" style={{ fontSize: 34 }}>{amb?.quiet_window ?? '-'}</span>
        </div>
        <Sp />
        <span className="bd-s">{amb?.quiet_hours
          ? 'Active now: he will not speak unless you ask.'
          : 'Not active. He may speak up on his own.'}</span>
      </Pod>

      <Pod cls="pod-q">
        <Eb>never on his own</Eb>
        <span className="bd-s">Spend money, send a message, unlock anything, or touch a
          room that is not the bedroom. Those need you to say it, out loud, that turn.</span>
      </Pod>
    </>
  )
}

/* --------------------------------------------------------------------------
   SYSTEMS: /health, /costs, /quota, /devices
   -------------------------------------------------------------------------- */
export function Systems() {
  const [health] = useEndpoint('/health', 15000)
  const [costs] = useEndpoint('/costs', 60000)
  const [quota] = useEndpoint('/quota', 60000)
  const [devices] = useEndpoint('/devices', 15000)
  const g = costs?.gemini
  const el = costs?.elevenlabs

  return (
    <>
      <Pod cls="pod-t w2 h2" tint="data">
        <div className="row"><Eb>services</Eb><Sp />
          <span className="mono">{health?.ok ? 'server up' : 'server down'} · profile {health?.profile ?? '?'}</span></div>
        <div className="list" style={{ flex: '1 1 auto' }}>
          <div><span className="dot" style={{ background: health?.ok ? 'var(--up)' : 'var(--dn)' }} />
            <span className="mono" style={{ flex: '0 0 96px', color: 'var(--ink)' }}>homectl</span>
            <span className="bd-s" style={{ flex: 1 }}>the server</span>
            <span className="mono">{health?.service ?? '-'}</span></div>
          <div><span className="dot" style={{ background: g ? 'var(--up)' : 'var(--ink-4)' }} />
            <span className="mono" style={{ flex: '0 0 96px', color: 'var(--ink)' }}>live</span>
            <span className="bd-s" style={{ flex: 1 }}>Gemini Live session</span>
            <span className="mono">{g ? `${g.turns} turns` : 'idle'}</span></div>
          <div><span className="dot" style={{ background: failed(el) ? 'var(--ink-4)' : 'var(--up)' }} />
            <span className="mono" style={{ flex: '0 0 96px', color: 'var(--ink)' }}>voice</span>
            <span className="bd-s" style={{ flex: 1 }}>ElevenLabs</span>
            <span className="mono">{failed(el) ? 'no key' : 'ready'}</span></div>
          <div><span className="dot" style={{ background: devices?.devices?.length ? 'var(--up)' : 'var(--ink-4)' }} />
            <span className="mono" style={{ flex: '0 0 96px', color: 'var(--ink)' }}>ears</span>
            <span className="bd-s" style={{ flex: 1 }}>
              {devices?.devices?.length ? devices.devices[0].name : 'no mic registered'}</span>
            <span className="mono">{devices?.devices?.length ?? 0}</span></div>
        </div>
      </Pod>

      <Pod>
        <Eb>spend</Eb>
        <div className="row" style={{ alignItems: 'baseline', gap: 12 }}>
          <span className="stat num">{money(g?.spent) ?? '-'}</span>
          <span className="bd-s">this month</span>
        </div>
        <Meter pct={g ? Math.min(100, (g.spent / 5) * 100) : 0} />
        <div className="rule" />
        <div className="row"><span className="mono">projected</span><Sp />
          <span className="num" style={{ fontSize: 16 }}>{money(g?.projected_month) ?? '-'}</span></div>
      </Pod>

      <Pod>
        <Eb>govee quota</Eb>
        <div className="row" style={{ alignItems: 'baseline', gap: 12 }}>
          <span className="stat num">{quota?.remaining ?? '-'}</span>
          <span className="bd-s">left today</span>
        </div>
        <Meter pct={quota ? (quota.count / quota.limit) * 100 : 0} tint="live" />
        <Sp />
        <div className="row"><span className="mono">used</span><Sp />
          <span className="num" style={{ fontSize: 16 }}>{quota ? `${quota.count} / ${quota.limit}` : '-'}</span></div>
      </Pod>

      <Pod cls="pod-q w3" style={{ gap: 11 }}>
        <div className="row"><Icon name="cloud" /><Eb>what leaves the house</Eb><Sp />
          <span className="mono num">{g?.turns ?? 0} turns · {g?.tokens?.audio_in?.toLocaleString() ?? 0} audio tokens in</span></div>
        <span className="bd-s">Your words, when a turn routes to Gemini Live, and the text
          of a reply going to ElevenLabs. Nothing else: no audio is kept, no transcript is
          uploaded.</span>
      </Pod>
    </>
  )
}

export const SCREENS = {
  home: { Comp: Home, where: 'home' },
  rooms: { Comp: Rooms, where: 'bedroom' },
  media: { Comp: Media, where: 'media' },
  money: { Comp: Money, where: 'money' },
  voice: { Comp: Voice, where: 'voice' },
  auto: { Comp: Automations, where: 'automations' },
  systems: { Comp: Systems, where: 'systems' },
}
