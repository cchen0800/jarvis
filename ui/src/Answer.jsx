import React from 'react'

export default function Answer({ p }) {
  const items = p.items || []
  const max = Math.max(1, ...items.map(i => Math.abs(Number(i.value) || 0)))
  return <section className={`stage-view answer answer-${p.layout || 'text'}`}>
    <header><span className="eyebrow">{p.status || 'Answer'}</span><h1>{p.title}</h1></header>
    {p.summary && <p className="answer-summary">{p.summary}</p>}
    <div className="answer-items">{items.map((item, n) => <article key={n}>
      <h2>{p.layout === 'checklist' ? (item.done ? '✓ ' : '○ ') : p.layout === 'timeline' ? `${n + 1}. ` : ''}{item.label}</h2>
      {p.layout === 'chart' && <div className="answer-bar" style={{width: `${Math.max(1, Math.abs(item.value || 0) / max * 100)}%`}}>{item.value}</div>}
      <p>{item.detail}</p>
    </article>)}</div>
    <footer>{(p.sources || []).map((s, n) => <a key={n} href={s.url} target="_blank" rel="noreferrer">{s.label}</a>)}
      <span>{p.at ? new Date(p.at * 1000).toLocaleTimeString([], {hour:'numeric', minute:'2-digit'}) : ''}</span>
    </footer>
  </section>
}
