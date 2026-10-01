// TJ's tab, on both phone remotes. One file for both: the bedroom remote
// (tvos/remote.html) loads it directly, and the Mini adds it to the living
// room remote when that page comes through the public door. Loaded straight
// from the P3 on the LAN, it never arrives, and the remote has no TJ tab.
//
// Both remotes switch tabs the same way: [data-mode] buttons and
// [data-panel] sections. This adds one of each and hides itself when any
// other tab is pressed, so neither remote's own code needs to know TJ exists.
//
// It talks to the Mini's /feeder, which holds the caps. Nothing here can
// feed past them.
(() => {
  'use strict';
  const nav = document.querySelector('[data-mode="remote"]')?.parentElement;
  const panels = [...document.querySelectorAll('[data-panel]')];
  if (!nav || !panels.length) return;

  const css = document.createElement('link');
  css.rel = 'stylesheet'; css.href = '/tvos/tj.css';
  document.head.append(css);

  const raw = document.body.dataset.token || '';
  const TOKEN = raw && !raw.startsWith('__') ? raw : '';
  const DAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];  // bit 0 is Monday
  const EVERY = 0x7f;

  const el = (tag, props = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else if (v !== undefined && v !== null) n.setAttribute(k, v);
    }
    n.append(...kids); return n;
  };

  // ------------------------------------------------------------ the tab
  const tab = el('button', {type: 'button', 'data-mode': 'tj', 'aria-pressed': 'false'}, 'TJ');
  nav.append(tab);
  const panel = el('section', {'data-panel': 'tj', class: 'tj', hidden: ''});
  panels[panels.length - 1].after(panel);

  // The living room remote slides a highlight under its tabs from two CSS
  // numbers on the nav. It counted its tabs before this one existed.
  const slide = () => {
    if (!nav.classList.contains('segments')) return;
    const items = [...nav.querySelectorAll('button')];
    nav.style.setProperty('--segment-count', items.length);
    nav.style.setProperty('--segment-index', Math.max(0,
      items.findIndex(b => b.getAttribute('aria-pressed') === 'true')));
  };
  slide();

  function show() {
    for (const b of document.querySelectorAll('[data-mode]'))
      if (b.parentElement === nav) b.setAttribute('aria-pressed', String(b === tab));
    slide();
    for (const p of document.querySelectorAll('[data-panel]')) p.hidden = p !== panel;
    load();
  }
  tab.addEventListener('click', e => { e.stopImmediatePropagation(); show(); }, true);
  for (const b of nav.querySelectorAll('[data-mode]'))
    if (b !== tab) b.addEventListener('click', () => {
      panel.hidden = true; tab.setAttribute('aria-pressed', 'false');
    });

  // ------------------------------------------------------------ talking
  async function call(body) {
    const headers = {'Content-Type': 'application/json'};
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    const r = await fetch('/feeder', {method: 'POST', credentials: 'same-origin',
      cache: 'no-store', headers, body: JSON.stringify(body),
      signal: AbortSignal.timeout(25000)});
    let out = {}; try { out = await r.json(); } catch {}
    if (!r.ok) throw new Error(out.error || 'Jarvis did not answer.');
    return out;
  }

  // ------------------------------------------------------------ the page
  const today = el('p', {class: 'tj-today', role: 'status'});
  const feedBtn = el('button', {type: 'button', class: 'tj-feed', onclick: feed}, 'Feed 1 portion');
  const said = el('p', {class: 'tj-said', 'aria-live': 'polite'});
  const meals = el('div', {class: 'tj-meals'});
  const total = el('p', {class: 'tj-total'});
  const addBtn = el('button', {type: 'button', onclick: add}, 'Add meal');
  const saveBtn = el('button', {type: 'button', class: 'tj-save', disabled: '', onclick: save}, 'Save schedule');
  panel.append(
    el('span', {class: 'tj-eyebrow'}, 'TJ'), today, feedBtn, said,
    el('span', {class: 'tj-eyebrow'}, 'Schedule'), meals, total,
    el('div', {class: 'tj-actions'}, addBtn, saveBtn));

  let plan = [], saved = '[]', limits = {max_meals: 10, max_portions: 12};
  const say = (text, bad = false) => { said.textContent = text || ''; said.classList.toggle('bad', bad); };
  const dirty = () => JSON.stringify(plan) !== saved;
  const clock = t => {
    const [h, m] = t.split(':').map(Number);
    return `${(h % 12) || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`;
  };

  async function load() {
    try {
      const [st, sc] = await Promise.all([call({action: 'status'}),
                                          call({action: 'schedule', refresh: true})]);
      const last = st.last_fed ? clock(st.last_fed.slice(11, 16)) : null;
      today.textContent = `${st.today} extra today (limit ${st.cap})` +
        (last ? ` · last button feed ${last}` : '') +
        (st.online === false ? ' · feeder not answering' : '');
      if (!dirty() || !plan.length) {
        plan = (sc.meals || []).map(m => ({...m}));
        saved = JSON.stringify(plan);
        limits = {max_meals: sc.max_meals || 10, max_portions: sc.max_portions || 12};
        render();
      }
      if (!sc.known) total.textContent = 'The schedule has not been read from the feeder yet.';
    } catch (e) { today.textContent = e.message; }
  }

  async function feed() {
    feedBtn.disabled = true; say('Feeding…');
    try {
      const out = await call({action: 'feed', portions: 1, by: 'remote'});
      say(out.said || (out.ok ? 'Fed TJ 1.' : 'Not fed.'), !out.ok || out.confirmed === false);
      load();
    } catch (e) { say(e.message, true); }
    finally { setTimeout(() => { feedBtn.disabled = false; }, 3000); }
  }

  function render() {
    meals.replaceChildren(...plan.map((m, i) => {
      const step = d => () => {
        m.portions = Math.min(limits.max_portions, Math.max(1, m.portions + d)); render();
      };
      const days = DAYS.map((d, bit) => el('button', {
        type: 'button', class: 'tj-day', 'aria-pressed': String(Boolean(m.days & (1 << bit))),
        'aria-label': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'][bit],
        onclick: () => { const next = m.days ^ (1 << bit); if (next) { m.days = next; render(); } }}, d));
      return el('div', {class: 'tj-meal' + (m.on ? '' : ' off')},
        el('div', {class: 'tj-row'},
          el('input', {type: 'time', class: 'tj-time', value: m.time, 'aria-label': 'Meal time',
            onchange: e => { if (e.target.value) { m.time = e.target.value.slice(0, 5); render(); } }}),
          el('span', {class: 'tj-sp'}),
          el('div', {class: 'tj-step'},
            el('button', {type: 'button', 'aria-label': 'Fewer portions', onclick: step(-1)}, '−'),
            el('output', {}, `${m.portions} portion${m.portions === 1 ? '' : 's'}`),
            el('button', {type: 'button', 'aria-label': 'More portions', onclick: step(1)}, '+'))),
        el('div', {class: 'tj-days'}, ...days),
        el('div', {class: 'tj-row'},
          el('button', {type: 'button', class: 'tj-switch', 'aria-pressed': String(m.on),
            onclick: () => { m.on = !m.on; render(); }}, m.on ? 'On' : 'Off'),
          el('span', {class: 'tj-sp'}),
          el('button', {type: 'button', class: 'tj-del',
            onclick: () => { plan.splice(i, 1); render(); }}, 'Remove')));
    }));
    const sum = plan.filter(m => m.on).reduce((a, m) => a + m.portions, 0);
    total.textContent = plan.length
      ? `${sum} portions a day on the schedule${dirty() ? ' · not saved yet' : ''}`
      : 'No meals scheduled.';
    addBtn.disabled = plan.length >= limits.max_meals;
    saveBtn.disabled = !dirty();
  }

  function add() {
    plan.push({time: '12:00', portions: 2, days: EVERY, on: true});
    render();
  }

  async function save() {
    saveBtn.disabled = true; say('Saving to the feeder…');
    try {
      const out = await call({action: 'set_schedule', meals: plan, by: 'remote'});
      if (!out.ok) { say(out.said || 'Not saved.', true); render(); return; }
      plan = (out.meals || plan).map(m => ({...m}));
      saved = JSON.stringify(plan);
      say(out.said, out.confirmed === false);
      render();
    } catch (e) { say(e.message, true); render(); }
  }
})();
