import { motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { get, post, useEndpoint } from './api'

/* ===========================================================================
   SETTINGS

   The one piece of chrome on the screen. A faint gear in the corner opens
   this sheet; Escape or the gear closes it.

   The rows come from GET /settings, the same schema the phone panel draws
   (homectl/settings.py), so a new setting appears here with no change to
   this file. The microphone section is the physical input picker: which
   device the local ear captures from. A click posts the device name and
   ears.py reopens its stream on it within a couple of seconds.
   =========================================================================== */

function fmt(row, v) {
  if (row.format === 's') return `${Math.round(v)}s`
  if (row.format === 'x') return `${Number(v).toFixed(2)}x`
  return String(v)
}

function Microphone() {
  const [mic] = useEndpoint('/mic/inputs', 8000)
  const [picked, setPicked] = useState(null)
  const devices = mic?.devices ?? []
  const want = (picked ?? mic?.wanted ?? '').toLowerCase()
  const choose = (name) => {
    setPicked(name)
    post('/mic/inputs', { name }).catch(() => setPicked(null))
  }
  return (
    <section>
      <h2>Microphone</h2>
      {devices.length === 0 && (
        <p className="hint">
          {mic && mic.local === false
            ? 'Local capture is off (set EARS_MIC=local).'
            : 'No inputs reported yet. Is ears running?'}
        </p>
      )}
      {devices.map((name) => {
        const active = name === mic?.active
        const wanted = !active && want && name.toLowerCase().includes(want)
        return (
          <button key={name} type="button" className="rowbtn"
            aria-pressed={active} onClick={() => choose(name)}>
            <i className={active ? 'on' : wanted ? 'want' : undefined} />
            <span>{name}</span>
            {active && <em>live</em>}
          </button>
        )
      })}
    </section>
  )
}

function Row({ row, value, voices, onChange }) {
  const v = value
  if (row.kind === 'range') {
    return (
      <label className="row">
        <span className="lab">{row.label}<em>{fmt(row, v)}</em></span>
        <input type="range" min={row.min} max={row.max} step={row.step}
          value={v} onChange={(e) => onChange(parseFloat(e.target.value))} />
        {row.hint && <small>{row.hint}</small>}
      </label>
    )
  }
  if (row.kind === 'toggle') {
    return (
      <div className="row">
        <span className="lab">{row.label}
          <button type="button" className="tgl" aria-pressed={!!v}
            aria-label={row.label} onClick={() => onChange(!v)} />
        </span>
        {row.hint && <small>{row.hint}</small>}
      </div>
    )
  }
  if (row.kind === 'time') {
    return (
      <label className="row">
        <span className="lab">{row.label}</span>
        <input type="time" value={v}
          onChange={(e) => e.target.value && onChange(e.target.value)} />
        {row.hint && <small>{row.hint}</small>}
      </label>
    )
  }
  if (row.kind === 'choice' || row.kind === 'voice') {
    const opts = row.kind === 'voice'
      ? voices.map((x) => [x.id, x.name]) : (row.options || [])
    return (
      <label className="row">
        <span className="lab">{row.label}</span>
        <select value={String(v)} onChange={(e) => onChange(e.target.value)}>
          {opts.length === 0 && <option value="">none found</option>}
          {opts.map(([val, text]) => <option key={val} value={val}>{text}</option>)}
        </select>
        {row.hint && <small>{row.hint}</small>}
      </label>
    )
  }
  // `device` is the phone-pin flow; it needs the phone page, so it stays there.
  return null
}

export default function Settings({ onClose }) {
  const [conf, setConf] = useState(null)
  const [voices, setVoices] = useState([])
  const [err, setErr] = useState(null)
  const [saved, setSaved] = useState('')

  useEffect(() => {
    let alive = true
    get('/settings').then((c) => { if (alive) setConf(c) })
      .catch((e) => { if (alive) setErr(e) })
    get('/settings/voices').then((v) => { if (alive) setVoices(v?.voices || []) })
      .catch(() => {})
    return () => { alive = false }
  }, [])

  useEffect(() => {
    const key = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [onClose])

  /* Save on change, debounced so a slider drag is one write. */
  const timers = {}
  const change = (name, value) => {
    setConf((c) => ({ ...c, values: { ...c.values, [name]: value } }))
    clearTimeout(timers[name])
    timers[name] = setTimeout(async () => {
      try { await post('/settings', { [name]: value }); setSaved('Saved') }
      catch { setSaved('Could not save') }
      setTimeout(() => setSaved(''), 1500)
    }, 250)
  }

  return (
    <motion.div className="settings" role="dialog" aria-label="Settings"
      initial={{ x: 48, opacity: 0 }} animate={{ x: 0, opacity: 1 }}
      exit={{ x: 48, opacity: 0 }}
      transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}>
      <div className="settings-head">
        <h1>Settings</h1>
        <span className="saved">{saved}</span>
        <button type="button" className="close" aria-label="Close" onClick={onClose}>×</button>
      </div>
      <Microphone />
      <section>
        <h2>Jarvis</h2>
        {err && <p className="hint">Settings unavailable: {String(err.message || err)}</p>}
        {!conf && !err && <p className="hint">Loading…</p>}
        {conf?.schema?.map((row) => (
          <Row key={row.name} row={row} value={conf.values[row.name]}
            voices={voices} onChange={(v) => change(row.name, v)} />
        ))}
      </section>
    </motion.div>
  )
}
