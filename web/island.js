// The phone page of Smiski Island. It draws what the server says
// (island.view in homectl/island.py) and decides nothing: which buttons show
// is the view's `can`, and every word comes from the view.
(() => {
  const $ = id => document.getElementById(id);
  const TOKEN = document.body.dataset.token || '';
  // The phone check plays as a test player on a test clock. The server drops
  // both anywhere but the dev profile on this machine.
  const here = new URLSearchParams(location.search);
  const pass = ['as', 'at'].filter(k => here.get(k)).map(k => `${k}=${encodeURIComponent(here.get(k))}`).join('&');
  const url = path => pass ? `${path}?${pass}` : path;

  const TITLES = {news: 'In the night', moment: 'Today', out: 'Out', evening: 'How it went',
                  coax: 'Hiding', care: 'A quiet day', asleep: 'Asleep'};
  const LABELS = {read: 'Read', sleep: 'Sleep', snack: 'Snack', pat: 'Pat'};
  const NEEDS = [['rest', 'Rest'], ['food', 'Food'], ['fun', 'Fun'], ['friends', 'Friends']];
  const MOODS = ['Sad', 'Low', 'Okay', 'Happy', 'Very happy'];   // mood -2 to 2 (MOOD_BANDS)
  // How it stands, by step, then by mood. A pose name from POSES in
  // design/village/smiski.js.
  const POSE = {asleep: 'sit', coax: 'hug', care: 'sit', out: 'walk', evening: 'chat'};
  const pose = (step, mood) => POSE[step] || (mood < 0 ? 'hug' : mood > 0 ? 'wave' : 'stand');

  function figure(v) {
    const args = [pose(v.step, v.smiski.mood), v.smiski.wear || []];
    if (window.drawSmiski) window.drawSmiski(...args);
    else window.smiskiWaiting = args;     // the module loads after this script
  }

  let house = null;

  async function call(path, body) {
    const headers = {};
    if (body) Object.assign(headers, {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'});
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    let r;
    try {
      r = await fetch(url(path), {method: body ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store',
                                  headers, body: body ? JSON.stringify(body) : undefined});
    } catch {
      throw new Error('No connection. Try again.');
    }
    let out = {};
    try { out = await r.json(); } catch { /* not JSON */ }
    if (!r.ok || !out.ok) throw new Error(out.error || 'Something went wrong. Try again.');
    return out;
  }

  function oops(e) {
    $('error').textContent = e ? e.message : '';
    $('error').hidden = !e;
  }

  // One action at a time: a second tap while the first is on its way does
  // nothing, so two fast taps on Snack feed once.
  let busy = false;
  async function act(body) {
    if (busy) return;
    busy = true;
    oops(null);
    try { draw(await call('/island/act', body)); } catch (e) { oops(e); }
    busy = false;
  }

  function button(text, cls, onClick) {
    const b = document.createElement('button');
    b.textContent = text;
    b.className = cls;
    b.addEventListener('click', onClick);
    return b;
  }

  function drawFirst(v) {
    $('first').hidden = false;
    $('today').hidden = true;
    const box = $('houses');
    box.replaceChildren(...v.houses.map(h => {
      const b = button(String(h), 'house', () => {
        house = h;
        box.querySelectorAll('.house').forEach(x => x.classList.toggle('on', x === b));
        ready();
      });
      b.setAttribute('aria-label', 'House ' + h);
      return b;
    }));
    if (!v.houses.includes(house)) house = null;
    ready();
  }

  function ready() {
    $('start').disabled = !($('name').value.trim() && house);
  }

  function drawToday(v) {
    const s = v.smiski;
    $('first').hidden = true;
    $('today').hidden = false;
    $('who').textContent = s.name;
    $('when').textContent = 'Day ' + v.day;
    $('step-name').textContent = `${s.step_name} · ${MOODS[Math.max(0, Math.min(4, s.mood + 2))]}`;
    $('needs').replaceChildren(...NEEDS.map(([k, label]) => {
      const n = document.createElement('span');
      n.innerHTML = `${label}<i><u style="width:${Math.max(0, Math.min(100, s.needs[k]))}%"></u></i>`;
      return n;
    }));
    $('card-title').textContent = TITLES[v.card.kind] || '';
    $('card-text').textContent = v.card.text || '';
    $('card-text').hidden = !v.card.text;
    $('picks').replaceChildren(...v.picks.map(p => {
      const key = p.tone || p.pick;
      const b = button('', 'pick ' + key, () => act(p.tone ? {action: 'pep', tone: p.tone} : {action: 'answer', pick: p.pick}));
      b.innerHTML = '<em></em><span></span>';
      b.querySelector('em').textContent = key[0].toUpperCase() + key.slice(1);
      b.querySelector('span').textContent = p.text || '';
      return b;
    }));
    $('later').textContent = v.later || '';
    $('later').hidden = !v.later;
    $('acts').replaceChildren(...v.can.filter(a => LABELS[a]).map(a => button(LABELS[a], 'act', () => act({action: a}))));
    figure(v);
  }

  function draw(v) {
    if (v.smiski) drawToday(v); else drawFirst(v);
  }

  $('name').addEventListener('input', ready);
  $('start').addEventListener('click', () => act({action: 'start', name: $('name').value.trim(), house}));

  call('/island/state').then(draw, oops);
})();
