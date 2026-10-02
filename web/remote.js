// The phone remote, for both rooms (web/remote.html). One small bar opens
// four panels: TV, Lights, TJ and Settings.
//
// The two rooms speak to different machines, so each has a short entry in
// ROOMS and the rest of the file asks that entry instead of naming a room:
//
// - The TV. The bedroom's is /tvos/api on this Mini (homectl/tvos.py). The
//   living room's is the P3, through /living-room/api (homectl/
//   livingroom_gateway.py). Both take the same three calls: status, actions
//   and command.
// - Lights, looks, TJ's feeder and the wallpaper live on this Mini for both
//   rooms, so they keep working while the P3 is off.
//
// Nothing here claims a light or the TV moved. A change is drawn at once,
// then the room is read again and the screen shows what the room says.
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const $$ = s => [...document.querySelectorAll(s)];
  const NS = 'http://www.w3.org/2000/svg';
  const el = (tag, props = {}, ...kids) => {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === 'class') node.className = v;
      else if (k === 'data') Object.assign(node.dataset, v);
      else if (k === 'style') for (const [p, val] of Object.entries(v)) node.style.setProperty(p, val);
      else if (k.startsWith('on') && typeof v === 'function') node.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) node.setAttribute(k, v === true ? '' : v);
    }
    node.append(...kids.filter(k => k != null && k !== false));
    return node;
  };
  const icon = (name, cls = '') => {
    const s = document.createElementNS(NS, 'svg');
    s.setAttribute('class', ('ic ' + cls).trim());
    s.setAttribute('aria-hidden', 'true');
    const u = document.createElementNS(NS, 'use');
    u.setAttribute('href', '#i-' + name);
    s.append(u);
    return s;
  };
  const store = {
    get(k, d) { try { const v = localStorage.getItem('remote.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem('remote.' + k, JSON.stringify(v)); } catch { /* private mode */ } },
  };

  const body = document.body;
  const filled = v => Boolean(v) && !v.startsWith('__');
  const TOKEN = filled(body.dataset.token) ? body.dataset.token : '';
  const PUBLIC = 'https://jarvis.leveragedxlabs.com';

  const ROOMS = {
    bedroom: {key: 'bedroom', name: 'Bedroom', device: 'Mac Mini', lights: 'bedroom',
              api: '/tvos/api', path: '/', paths: ['/', '/remote'], tv: 'bedroom TV'},
    living: {key: 'living', name: 'Living room', device: 'P3', lights: 'living room',
             api: '/living-room/api', path: '/living-room/',
             paths: ['/living-room/', '/living-room', '/living-room/remote'], tv: 'living room TV'},
  };
  let room = ROOMS[body.dataset.room] || ROOMS.bedroom;

  // The screensaver scenes the living room TV has (livingroom/public/app.js).
  const SCENES = [['auto', 'Surprise me'], ['generative', 'Flow'], ['aurora', 'Aurora'],
    ['landscape', 'Earth'], ['futuristic', 'Beyond'], ['sky', 'Outside'], ['music', 'Now playing']];
  const IDLE = [2, 5, 10, 15, 0];
  // Whites go to the bulbs as a colour temperature, which uses their white
  // LEDs. A white made of red, green and blue looks cold and blotchy.
  const SWATCHES = [
    {label: 'Warm white', hex: 'ffc27a', kelvin: 2700}, {label: 'Soft white', hex: 'ffe6c4', kelvin: 3500},
    {label: 'Daylight', hex: 'eef3ff', kelvin: 5600}, {label: 'Coral', hex: 'f07a52'},
    {label: 'Blue', hex: '6f9dff'}, {label: 'Violet', hex: 'b38cff'}];
  const SHORT = {'bedroom bulb': 'Bulb', 'chris light bars': 'Light bars', 'rgbic tv backlight': 'TV backlight',
    'living room lamp': 'Lamp', 'living room tv light': 'TV light', 'living room ikea lamp': 'IKEA lamp'};
  const DAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];   // bit 0 is Monday
  const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  // Answers too plain to be worth a toast.
  const PLAIN = new Set(['Sent', 'Sent.', 'Control sent', 'Clicked', 'Typed']);

  const blank = () => ({status: null, err: '', tv: null, lock: null, lights: [], scene: null,
    looks: [], pick: null, lightsErr: '', lightsRead: false, pending: null});
  const st = {bedroom: blank(), living: blank()};
  const here = () => st[room.key];
  let panel = 'tv', pad = 'pointer', editing = false, typeTo = 'tv';
  let walls = [], choices = {}, source = null;
  let speed = Number(store.get('speed', 1.5));
  if (!(speed >= 0.5 && speed <= 3)) speed = 1.5;

  // ------------------------------------------------------------ talking
  async function call(path, payload, {timeout = 12000} = {}) {
    const headers = {};
    if (payload !== undefined) Object.assign(headers, {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'});
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    let r;
    try {
      r = await fetch(path, {method: payload === undefined ? 'GET' : 'POST', credentials: 'same-origin',
        cache: 'no-store', headers, body: payload === undefined ? undefined : JSON.stringify(payload),
        signal: AbortSignal.timeout(timeout)});
    } catch (e) {
      throw new Error(e && e.name === 'TimeoutError' ? 'No answer in time. Try again.' : 'No connection. Check the Wi-Fi.');
    }
    let out = {};
    try { out = await r.json(); } catch { /* not JSON */ }
    if (!r.ok) {
      let why = out.error || out.said || out.why || '';
      if (r.status === 401) why = 'Sign in to Jarvis again.';
      if (/living-room remote/.test(why)) why = 'Open the remote at jarvis.leveragedxlabs.com to work the living room TV.';
      throw new Error(why || 'That did not work.');
    }
    return out;
  }
  const failed = (out, fallback) => out.error || out.why || out.said || out.say || out.message || fallback;

  // ------------------------------------------------------------ the toast
  let toastTimer = 0;
  function say(text, bad = false) {
    if (!text) return;
    const t = $('#toast');
    $('#toast-text').textContent = text;
    t.classList.toggle('bad', bad);
    t.querySelector('use').setAttribute('href', bad ? '#i-x' : '#i-check');
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, bad ? 3600 : 1900);
  }

  // Safari's own switch (input switch) is the iPhone's switch, haptic tap
  // included. Pressing a hidden one is also the only way a web page can tap
  // the haptic engine, so remote keys use it too. Elsewhere the switches are
  // drawn by remote.css and nothing taps.
  const NATIVE_SWITCH = 'switch' in HTMLInputElement.prototype;
  if (!NATIVE_SWITCH) document.documentElement.classList.add('drawn-switches');
  let tick = null;
  function haptic() {
    if (!NATIVE_SWITCH) return;
    if (!tick) {
      tick = el('label', {'aria-hidden': 'true', style: {display: 'none'}}, el('input', {type: 'checkbox', switch: true, tabindex: '-1'}));
      body.append(tick);
    }
    tick.click();
  }
  const makeSwitch = (label, on, change) => {
    const s = el('input', {type: 'checkbox', class: 'switch', switch: true, 'aria-label': label});
    s.checked = Boolean(on);
    s.addEventListener('change', () => change(s.checked));
    return s;
  };

  // ------------------------------------------------------- the TV's status
  const features = () => new Set(here().status?.features || []);
  const polling = {bedroom: false, living: false};
  async function poll(r = room) {
    const s = st[r.key];
    if (polling[r.key]) return;
    polling[r.key] = true;
    try { s.status = await call(r.api + '/status', undefined, {timeout: 9000}); s.err = ''; }
    catch (e) { s.status = null; s.err = e.message; }
    finally { polling[r.key] = false; }
    paintMenu();
    if (r !== room) return;
    paintStatus();
    paintWall();
    if (panel === 'settings') paintSettings();
  }
  // The bedroom TV's power, input and lock. Asked of the Fire TV itself,
  // which is slow, so only every half minute and after a press.
  async function readTv() {
    const s = st.bedroom;
    try {
      const [tv, lock] = await Promise.all([call('/tv', {action: 'status'}, {timeout: 20000}),
        call('/tv/lock').catch(() => s.lock)]);
      s.tv = tv; s.lock = lock;
      if (s.pending && (Date.now() > s.pending.until || Boolean(tv.awake) === s.pending.on)) s.pending = null;
    } catch (e) { s.tv = {reachable: false, error: e.message}; s.pending = null; }
    if (room.key !== 'bedroom') return;
    paintStatus();
    if (panel === 'settings') paintSettings();
  }

  const sceneName = id => (SCENES.find(x => x[0] === id) || [null, 'Screensaver'])[1];
  function nowText() {
    const s = here(), x = s.status;
    if (!x) return s.err || 'Connecting…';
    if (room.key === 'bedroom' && s.pending) return s.pending.on ? 'Waking the TV…' : 'Turning the TV off…';
    if (room.key === 'bedroom' && s.tv && s.tv.reachable !== false && s.tv.awake === false) return 'On the TV · TV is off';
    if (!x.connected) return x.why || x.title || 'The TV is not connected.';
    const a = x.ambient;
    if (a && a.sleeping) return 'On the TV · Screensaver · ' + sceneName(a.scene);
    return 'On the TV · ' + (x.title || 'Home');
  }
  const tvAt = () => {
    const x = here().status;
    if (!x || !x.connected) return 'off';
    if (x.ambient && x.ambient.sleeping) return 'screensaver';
    return !x.app && (!x.title || x.title === 'Home') ? 'home' : 'busy';
  };
  function paintStatus() {
    const s = here(), ok = Boolean(s.status && s.status.connected);
    $('#now').textContent = nowText();
    $('#alive').classList.toggle('up', ok);
    $('#alive').classList.toggle('bad', !ok && Boolean(s.err || s.status));
    if (room.key === 'bedroom') {
      const awake = s.pending ? s.pending.on : Boolean(s.tv && s.tv.awake);
      $('#power').setAttribute('aria-pressed', String(awake));
      $('#power').setAttribute('aria-label', awake ? 'Turn the TV off' : 'Turn the TV on');
    }
    paintFeatures();
  }
  function paintFeatures() {
    const f = features(), known = Boolean(here().status);
    for (const n of $$('[data-needs]')) n.hidden = known && !f.has(n.dataset.needs);
    for (const n of $$('[data-only]')) n.hidden = n.dataset.only !== room.key;
    $('#pad-hint2').textContent = f.has('right_click') ? 'Hold for right click · two fingers to scroll' : 'Two fingers to scroll';
  }

  // ---------------------------------------------------- sending, in order
  // A phone sends sixty pointer moves a second. They are merged while one
  // request is out, so a slow TV never builds a queue of stale movement.
  let busy = false, queue = [];
  const loud = new WeakSet();
  async function flush() {
    if (busy || !queue.length) return;
    busy = true;
    const r = room, actions = queue.splice(0, 32);
    try {
      const out = await call(r.api + '/actions', {actions}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      if (out.woke) say('The TV woke up');
      else if (actions.some(a => loud.has(a)) && out.message && !PLAIN.has(out.message)) say(out.message);
    } catch (e) { queue = []; say(e.message, true); poll(r); }
    finally { busy = false; if (queue.length) setTimeout(flush, 0); }
  }
  function send(action, announce = false) {
    const s = here();
    if (!s.status) { say(s.err || 'Still connecting to the TV.', true); return; }
    const last = queue[queue.length - 1];
    if (['move', 'scroll'].includes(action.type) && last?.type === action.type
        && Math.abs(last.dx + action.dx) <= 2000 && Math.abs(last.dy + action.dy) <= 2000) {
      last.dx += action.dx; last.dy += action.dy;
    } else if (queue.length < 32) queue.push(action);
    else { say('Catching up. Try again in a moment.', true); return; }
    if (announce) loud.add(action);
    if (!busy) setTimeout(flush, 30);
  }
  async function ordered(path, payload) {
    while (busy || queue.length) { await flush(); await new Promise(res => setTimeout(res, 30)); }
    busy = true;
    try { return await call(path, payload, {timeout: 30000}); }
    finally { busy = false; if (queue.length) setTimeout(flush, 0); }
  }
  async function tvAction(action) {
    const out = await ordered(room.api + '/actions', {actions: [action]});
    if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
    return out;
  }

  // ---------------------------------------------------------------- panels
  function show(next) {
    panel = next;
    body.dataset.open = next || 'none';
    for (const p of $$('[data-panel]')) p.hidden = p.dataset.panel !== next;
    for (const b of $$('[data-tab]')) b.setAttribute('aria-expanded', String(b.dataset.tab === next));
    toggleMenu(false);
    if (next === 'typing') $('#type-text').focus();
    else $('#type-text').blur();
    if (next === 'lights') {
      paintLights(); paintLooks();
      loadLights();
      if (!here().looks.length) loadLooks();
    }
    if (next === 'tj') { paintTj(); loadTj(true); }
    if (next === 'settings') { paintSettings(); if (room.key === 'bedroom') readTv(); }
    paintCredit();
  }
  for (const b of $$('[data-tab]')) b.addEventListener('click', () => {
    haptic();
    show(panel === b.dataset.tab ? null : b.dataset.tab);
  });

  // ------------------------------------------------------------ the rooms
  function setRoom(key) {
    room = ROOMS[key] || ROOMS.bedroom;
    queue = []; editing = false;
    body.dataset.room = room.key;
    $('#room-name').textContent = room.name;
    document.title = room.name + ' remote';
    $('#page-title').textContent = room.name + ' remote';
    $('#reconnect').textContent = 'Reconnect the ' + room.device;
    for (const b of $$('[data-room-pick]')) b.setAttribute('aria-checked', String(b.dataset.roomPick === room.key));
    const q = new URLSearchParams(location.search), oldRoom = q.has('room');
    q.delete('room');
    if (oldRoom || !room.paths.includes(location.pathname)) {
      const at = room.paths.includes(location.pathname) ? location.pathname : room.path;
      const rest = q.toString();
      try { history.replaceState(null, '', at + (rest ? '?' + rest : '')); } catch { /* file preview */ }
    }
    source = null;
    paintStatus();
    shownWall = null;
    paintWall();
    if (panel === 'lights') { paintLights(); paintLooks(); loadLights(); loadLooks(); }
    if (panel === 'settings') paintSettings();
    poll();
    if (room.key === 'bedroom') readTv();
  }
  function toggleMenu(open = $('#menu').hidden) {
    $('#menu').hidden = !open;
    $('#room-button').setAttribute('aria-expanded', String(open));
    if (open) { paintMenu(); poll(ROOMS.bedroom); poll(ROOMS.living); }
  }
  function paintMenu() {
    for (const r of Object.values(ROOMS)) {
      const s = st[r.key];
      const how = s.status ? (s.status.connected ? 'connected' : 'not connected') : s.err ? 'not answering' : 'checking';
      $('#menu-' + r.key).textContent = r.device + ' · ' + how;
    }
  }
  $('#room-button').addEventListener('click', () => toggleMenu());
  for (const b of $$('[data-room-pick]')) b.addEventListener('click', () => {
    haptic(); toggleMenu(false);
    if (b.dataset.roomPick !== room.key) setRoom(b.dataset.roomPick);
  });
  document.addEventListener('pointerdown', e => {
    if (!$('#menu').hidden && !e.target.closest('#menu,#room-button')) toggleMenu(false);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('#menu').hidden) toggleMenu(false);
  });
  if (TOKEN && location.origin !== PUBLIC) $('#app-link').href = '/app?token=' + encodeURIComponent(TOKEN);

  // ======================================================== the TV panel
  const padEl = $('#pad'), mark = $('#touch-mark'), word = $('#pad-word');
  function setPad(next) {
    pad = next === 'arrows' ? 'arrows' : 'pointer';
    store.set('pad', pad);
    for (const b of $$('[data-pad]')) b.setAttribute('aria-pressed', String(b.dataset.pad === pad));
    $('#dpad').hidden = pad !== 'arrows';
    $('#pad-hint').hidden = pad === 'arrows';
    padEl.setAttribute('aria-label', pad === 'arrows' ? 'Arrow keys'
      : 'Touchpad: slide to move the TV pointer, tap to click, two fingers to scroll');
  }
  for (const b of $$('[data-pad]')) b.addEventListener('click', () => { haptic(); setPad(b.dataset.pad); });

  // Pointer: slide to move, tap to click, two fingers to scroll, hold to
  // right click where the room has one.
  const fingers = new Map();
  let started = 0, last = null, several = false, travelled = 0, holdTimer = 0, held = false, movedAt = 0;
  const centre = () => {
    const p = [...fingers.values()];
    return {x: p.reduce((n, q) => n + q.x, 0) / p.length, y: p.reduce((n, q) => n + q.y, 0) / p.length};
  };
  const showMark = at => {
    const r = padEl.getBoundingClientRect();
    mark.style.left = (at.x - r.left) + 'px'; mark.style.top = (at.y - r.top) + 'px'; mark.hidden = false;
  };
  padEl.addEventListener('pointerdown', e => {
    if (pad !== 'pointer' || e.target.closest('button,.wheel')) return;
    e.preventDefault();
    padEl.setPointerCapture?.(e.pointerId);
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    if (fingers.size === 1) {
      started = Date.now(); travelled = 0; several = false; held = false; movedAt = 0;
      clearTimeout(holdTimer);
      if (features().has('right_click')) holdTimer = setTimeout(() => {
        if (travelled < 8 && fingers.size === 1) { held = true; haptic(); send({type: 'click', button: 'right'}); word.textContent = 'Right click'; }
      }, 550);
    } else { several = true; clearTimeout(holdTimer); }
    last = centre(); showMark(last);
  });
  padEl.addEventListener('pointermove', e => {
    if (!fingers.has(e.pointerId)) return;
    e.preventDefault();
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    const next = centre(), dx = next.x - last.x, dy = next.y - last.y;
    travelled += Math.hypot(dx, dy);
    showMark(next);
    if (fingers.size > 1) send({type: 'scroll', dx: -dx * 2, dy: -dy * 2});
    else if (dx || dy) {
      // Like a trackpad: a slow finger moves the pointer less, for aim, and
      // a flick moves it further. 0.7x at a creep, 2.2x at a flick, on top
      // of the pointer speed setting.
      const now = performance.now(), dt = Math.max(4, now - (movedAt || now - 16));
      movedAt = now;
      const gain = Math.min(2.2, Math.max(0.7, 0.7 + Math.hypot(dx, dy) / dt * 0.9));
      send({type: 'move', dx: dx * speed * gain, dy: dy * speed * gain});
    }
    last = next;
  });
  const lift = (e, cancel = false) => {
    if (!fingers.has(e.pointerId)) return;
    fingers.delete(e.pointerId);
    if (fingers.size) { last = centre(); return; }
    clearTimeout(holdTimer);
    if (!cancel && !several && !held && travelled < 10 && Date.now() - started < 500) send({type: 'click', button: 'left'});
    mark.hidden = true; last = null;
    setTimeout(() => { if (!fingers.size) word.textContent = ''; }, 900);
  };
  padEl.addEventListener('pointerup', e => lift(e));
  padEl.addEventListener('pointercancel', e => lift(e, true));
  padEl.addEventListener('lostpointercapture', e => lift(e, true));
  padEl.addEventListener('contextmenu', e => e.preventDefault());

  // Arrows: a ring of keys. Hold a direction to keep moving.
  for (const b of $$('[data-arrow]')) {
    const key = b.dataset.arrow;
    let wait = 0, again = 0;
    const stop = () => { clearTimeout(wait); clearInterval(again); };
    b.addEventListener('pointerdown', e => {
      e.preventDefault(); stop(); haptic();
      send({type: 'key', key});
      if (key !== 'enter') wait = setTimeout(() => { again = setInterval(() => send({type: 'key', key}), 160); }, 420);
    });
    for (const t of ['pointerup', 'pointercancel', 'pointerleave', 'lostpointercapture']) b.addEventListener(t, stop);
    // A press from a keyboard or VoiceOver arrives as a click with no pointer.
    b.addEventListener('click', e => { if (e.detail === 0) send({type: 'key', key}); });
    b.addEventListener('contextmenu', e => e.preventDefault());
  }

  // The wheel: one finger up or down scrolls the TV, and the ridges follow.
  const wheel = $('#wheel'), ridges = $('#ridges');
  ridges.append(...Array.from({length: 28}, () => el('i')));
  let wheelId = null, wheelY = 0, ridge = 0, wheelQuiet = 0;
  const wheelWay = way => {
    wheel.classList.toggle('up', way === 'up');
    wheel.classList.toggle('down', way === 'down');
    word.textContent = way === 'up' ? 'Scrolling up' : way === 'down' ? 'Scrolling down' : '';
  };
  wheel.addEventListener('pointerdown', e => {
    if (wheelId !== null) return;
    e.preventDefault(); e.stopPropagation();
    wheelId = e.pointerId; wheelY = e.clientY;
    wheel.setPointerCapture?.(e.pointerId);
    haptic();
  });
  wheel.addEventListener('pointermove', e => {
    if (e.pointerId !== wheelId) return;
    e.preventDefault(); e.stopPropagation();
    const d = e.clientY - wheelY;
    wheelY = e.clientY;
    if (!d) return;
    ridge += d;
    ridges.style.transform = `translateY(${((ridge % 14) + 14) % 14}px)`;
    wheelWay(d > 0 ? 'down' : 'up');
    send({type: 'scroll', dx: 0, dy: Math.max(-2000, Math.min(2000, d * 5))});
  });
  const endWheel = e => { if (e.pointerId !== wheelId) return; wheelId = null; wheelWay(''); };
  for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) wheel.addEventListener(t, endWheel);
  wheel.addEventListener('keydown', e => {
    const d = {ArrowDown: 120, ArrowUp: -120, PageDown: 500, PageUp: -500}[e.key];
    if (!d) return;
    e.preventDefault();
    send({type: 'scroll', dx: 0, dy: d});
    wheelWay(d > 0 ? 'down' : 'up');
    clearTimeout(wheelQuiet); wheelQuiet = setTimeout(() => wheelWay(''), 400);
  });

  // Keys. Each answers in its own words where the room has some to say.
  const SAYS = new Set(['play_pause', 'rewind', 'forward', 'volume_up', 'volume_down', 'mute', 'fullscreen', 'back']);
  for (const b of $$('[data-key]')) b.addEventListener('click', () => {
    haptic();
    send({type: 'key', key: b.dataset.key}, SAYS.has(b.dataset.key));
  });
  for (const b of $$('[data-home]')) b.addEventListener('click', () => { haptic(); send({type: 'home'}, true); });
  for (const b of $$('[data-act]')) b.addEventListener('click', () => {
    haptic();
    if (room.key === 'living' && !mayTakeTv(b.textContent.trim())) return;
    send({type: b.dataset.act}, true);
  });
  $('#open-typing').addEventListener('click', () => { haptic(); show('typing'); });

  // ------------------------------------------------------------- typing
  function setTypeTo(next) {
    typeTo = next === 'jarvis' ? 'jarvis' : 'tv';
    for (const b of $$('[data-target]')) b.setAttribute('aria-pressed', String(b.dataset.target === typeTo));
    const jarvis = typeTo === 'jarvis';
    $('#type-title').textContent = jarvis ? 'Ask Jarvis' : 'Type on the TV';
    $('#type-label').textContent = jarvis ? 'A request for Jarvis' : 'Text for the TV';
    $('#type-text').placeholder = jarvis ? 'Open Netflix, lights to 30 percent…' : 'Pick a box on the TV first, then type here';
    $('#tv-tools').hidden = jarvis;
    $('#jarvis-tools').hidden = !jarvis;
  }
  for (const b of $$('[data-target]')) b.addEventListener('click', () => { setTypeTo(b.dataset.target); $('#type-text').focus(); });
  $('#typing-done').addEventListener('click', () => show('tv'));
  $('#type-text').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#type-form').requestSubmit(); }
  });
  $('#type-form').addEventListener('submit', async e => {
    e.preventDefault();
    const input = $('#type-text'), text = input.value;
    if (!text.trim()) return;
    const buttons = $$('#type-form [type="submit"]');
    for (const b of buttons) b.disabled = true;
    try {
      let out;
      if (typeTo === 'jarvis') out = await ordered(room.api + '/command', {text});
      else {
        const actions = [{type: 'text', text}];
        if ($('#type-enter').checked) actions.push({type: 'key', key: 'enter'});
        out = await ordered(room.api + '/actions', {actions});
      }
      if (out.ok === false) throw new Error(failed(out, 'That did not work.'));
      if (input.value === text) input.value = '';
      const msg = out.message || out.say || '';
      say(msg && !PLAIN.has(msg) ? msg : typeTo === 'jarvis' ? 'Done' : 'Sent to the TV');
      if (typeTo === 'jarvis') { poll(); if (out.lights || /light/i.test(text)) setTimeout(() => loadLights(), 900); }
    } catch (err) { say(err.message, true); }
    finally { for (const b of buttons) b.disabled = false; }
  });
  // The typing card sits on the keyboard, which a page can only measure.
  const vv = window.visualViewport;
  const keyboard = () => {
    const kb = vv ? Math.max(0, innerHeight - vv.height - vv.offsetTop) : 0;
    document.documentElement.style.setProperty('--kb', Math.round(kb) + 'px');
  };
  vv?.addEventListener('resize', keyboard);
  vv?.addEventListener('scroll', keyboard);

  // ========================================================= the lights
  const shortName = n => SHORT[n.toLowerCase()] || n.replace(/^(living room|bedroom)\s+/i, '').replace(/^./, c => c.toUpperCase());
  const isPlug = l => !(l.supports || []).some(s => /brightness/i.test(s));
  const canColour = l => (l.supports || []).some(s => /colou?r/i.test(s) && !/tem/i.test(s));
  const canWhite = l => (l.supports || []).some(s => /colortem|color_temp|kelvin/i.test(s));
  function kelvinHex(k) {
    const t = Math.max(1000, Math.min(12000, k)) / 100;
    let r, g, b;
    if (t <= 66) { r = 255; g = 99.47 * Math.log(t) - 161.12; }
    else { r = 329.7 * Math.pow(t - 60, -0.1332); g = 288.12 * Math.pow(t - 60, -0.0755); }
    if (t >= 66) b = 255; else if (t <= 19) b = 0; else b = 138.52 * Math.log(t - 10) - 305.04;
    return [r, g, b].map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
  }
  const lightHex = l => l.color_temp ? kelvinHex(l.color_temp) : l.color || 'ffc27a';
  const rgba = (hex, a) => {
    const n = parseInt(hex, 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
  };
  const lookColour = v => !v || v.on === false ? 'rgba(255,255,255,.24)'
    : v.color ? '#' + v.color : v.color_temp ? '#' + kelvinHex(v.color_temp) : '#fffce1';

  const loading = {bedroom: false, living: false};
  async function loadLights(r = room) {
    const s = st[r.key];
    if (loading[r.key]) return;
    loading[r.key] = true;
    try {
      const got = await call('/room?room=' + encodeURIComponent(r.lights), undefined, {timeout: 30000});
      s.lights = (got.lights || []).filter(l => !l.room || l.room === r.lights);
      s.scene = got.scene || null;
      s.lightsErr = '';
    } catch (e) { s.lightsErr = e.message; }
    finally { loading[r.key] = false; s.lightsRead = true; }
    if (r === room && panel === 'lights' && !dragging) { paintLights(); paintLooks(); }
  }
  async function loadLooks(r = room) {
    const s = st[r.key];
    try {
      const got = await call('/presets?room=' + encodeURIComponent(r.lights));
      s.looks = Array.isArray(got) ? got : got.presets || [];
    } catch (e) { say('The looks did not load: ' + e.message, true); }
    if (r === room && panel === 'lights') paintLooks();
  }
  let reread = 0;
  const rereadSoon = (ms = 900) => { clearTimeout(reread); const r = room; reread = setTimeout(() => loadLights(r), ms); };

  async function setLight(l, patch) {
    const r = room;
    // Drawn at once, then read back: the room has the last word.
    Object.assign(l, patch);
    if (patch.color) delete l.color_temp;
    if (patch.color_temp) delete l.color;
    st[r.key].scene = null;
    if (r === room) { paintLights(); paintLooks(); }
    try {
      const out = await call('/set', {name: l.name, room: r.lights, strict: true, ...patch}, {timeout: 30000});
      if (out.ok === false) say(failed(out, shortName(l.name) + ' did not answer.'), true);
    } catch (e) { say(e.message, true); }
    rereadSoon();
  }
  $('#all-lights').addEventListener('click', async () => {
    haptic();
    const r = room, s = here(), on = !s.lights.some(l => l.on);
    for (const l of s.lights) if (l.reachable !== false) l.on = on;
    s.scene = null;
    paintLights(); paintLooks();
    try {
      const out = await call('/set', {name: 'all', on, room: r.lights, strict: true}, {timeout: 30000});
      if (out.ok === false) say(failed(out, 'Not every light answered.'), true);
    } catch (e) { say(e.message, true); }
    rereadSoon();
  });

  let dragging = false;
  function lightRow(l) {
    const s = here(), plug = isPlug(l), on = Boolean(l.on), quiet = l.reachable === false;
    const name = shortName(l.name), picked = s.pick === l.name;
    const val = quiet ? 'Not answering' : !on ? 'Off' : plug || l.brightness == null ? 'On' : l.brightness + '%';
    const pick = () => { s.pick = l.name; paintPicked(); paintSwatches(); };
    if (plug) {
      return el('button', {type: 'button', class: 'plug' + (on ? ' on' : '') + (picked ? ' picked' : ''),
        'aria-pressed': String(on), 'aria-label': (on ? 'Turn off ' : 'Turn on ') + name, data: {light: l.name},
        onclick: () => { haptic(); pick(); setLight(l, {on: !on}); }},
      el('span', {class: 'icon'}, icon('power', 's18 bold')), el('span', {class: 'label'}, name), el('span', {class: 'val'}, val));
    }
    // The bar is the slider: slide sideways from where it is. A tap picks
    // the light for the colours below, and the bulb switches it.
    const level = on ? (l.brightness ?? 0) : 0;
    const fill = el('span', {class: 'fill', style: {width: level + '%', background: rgba(lightHex(l), 0.66)}});
    const valEl = el('span', {class: 'val'}, val);
    const bulb = el('button', {type: 'button', class: 'bulb', 'aria-pressed': String(on),
      'aria-label': (on ? 'Turn off ' : 'Turn on ') + name,
      onclick: e => { e.stopPropagation(); haptic(); pick(); setLight(l, {on: !on}); }}, icon('bulb', 's18'));
    const row = el('div', {class: 'bar-light' + (on ? ' on' : '') + (quiet ? ' quiet' : '') + (picked ? ' picked' : ''),
      data: {light: l.name}, role: 'slider', tabindex: '0', 'aria-label': name + ' brightness',
      'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(level), 'aria-valuetext': val},
    fill, bulb, el('span', {class: 'label'}, name), valEl);
    let id = null, x0 = 0, v0 = 0, v = 0, moved = false;
    const draw = n => {
      fill.style.width = n + '%'; valEl.textContent = n ? n + '%' : 'Off';
      row.classList.toggle('on', n > 0); row.setAttribute('aria-valuenow', String(n));
    };
    row.addEventListener('pointerdown', e => {
      if (e.target.closest('.bulb') || id !== null) return;
      id = e.pointerId; x0 = e.clientX; v0 = v = level; moved = false;
    });
    row.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      const dx = e.clientX - x0;
      if (!moved && Math.abs(dx) < 6) return;
      if (!moved) { moved = true; dragging = true; row.setPointerCapture?.(id); }
      v = Math.max(1, Math.min(100, Math.round(v0 + dx / row.clientWidth * 100)));
      draw(v);
    });
    row.addEventListener('pointerup', e => {
      if (e.pointerId !== id) return;
      id = null; dragging = false;
      if (moved) { haptic(); setLight(l, {on: true, brightness: v}); } else pick();
    });
    row.addEventListener('pointercancel', e => {
      if (e.pointerId !== id) return;
      id = null; dragging = false;
      if (moved) draw(level);
    });
    row.addEventListener('keydown', e => {
      const d = {ArrowRight: 10, ArrowUp: 10, ArrowLeft: -10, ArrowDown: -10}[e.key];
      if (!d) return;
      e.preventDefault();
      setLight(l, {on: true, brightness: Math.max(1, Math.min(100, (on ? l.brightness || 0 : 0) + d))});
    });
    row.addEventListener('focus', pick);
    return row;
  }
  function paintPicked() {
    for (const n of $$('#light-list [data-light]')) n.classList.toggle('picked', n.dataset.light === here().pick);
  }
  function paintLights() {
    const s = here(), list = s.lights;
    if (!list.some(l => l.name === s.pick)) s.pick = (list.find(l => !isPlug(l) && l.on) || list.find(l => !isPlug(l)) || list[0])?.name || null;
    $('#light-list').replaceChildren(...list.map(lightRow));
    const anyOn = list.some(l => l.on);
    $('#all-lights').textContent = anyOn ? 'All off' : 'All on';
    $('#all-lights').disabled = !list.length;
    $('#lights-note').textContent = s.lightsErr ? s.lightsErr : s.lightsRead && !list.length ? 'No lights reported in the ' + room.name.toLowerCase() + '.' : '';
    $('#lights-note').classList.toggle('bad', Boolean(s.lightsErr));
    paintSwatches();
    paintLookLine();
  }
  function paintSwatches() {
    const s = here(), l = s.lights.find(x => x.name === s.pick);
    $('#colour').hidden = !l;
    if (!l) return;
    const plug = isPlug(l);
    $('#colour-line').textContent = 'Colour · ' + shortName(l.name);
    $('#plug-note').hidden = !plug;
    $('#swatches').hidden = plug || !canColour(l) && !canWhite(l);
    if (plug) return;
    $('#swatches').replaceChildren(...SWATCHES.filter(w => w.kelvin ? canWhite(l) || canColour(l) : canColour(l)).map(w => {
      const picked = l.on && (w.kelvin ? Boolean(l.color_temp) && Math.abs(l.color_temp - w.kelvin) < 200
        : !l.color_temp && (l.color || '').toLowerCase() === w.hex);
      return el('button', {type: 'button', class: 'swatch', style: {background: '#' + w.hex}, 'aria-label': w.label,
        'aria-pressed': String(Boolean(picked)),
        onclick: () => { haptic(); setLight(l, w.kelvin && canWhite(l) ? {on: true, color_temp: w.kelvin} : {on: true, color: w.hex}); }});
    }));
  }
  function paintLookLine() {
    const s = here(), list = s.lights, n = list.filter(l => l.on).length;
    const look = s.looks.find(p => p.name === s.scene);
    const lights = !list.length ? '' : n === 0 ? 'all off' : n + ' of ' + list.length + ' on';
    $('#look-line').textContent = !s.lightsRead ? 'Reading the room…'
      : [look ? look.label || look.name : 'No look', lights].filter(Boolean).join(' · ');
  }

  // ---------------------------------------------------------- the looks
  // The phone app's own tiles (web/index.html): a stripe in the look's
  // colours, its name and what it is for. One tap sets every light.
  const stripe = p => {
    const vals = Object.values(p.lights || {}).slice(0, 4);
    return (vals.length ? vals : [{}]).map(lookColour);
  };
  function paintLooks() {
    const s = here();
    const tiles = s.looks.map(p => {
      const label = p.label || p.name.replace(/_/g, ' ');
      const tile = el('button', {type: 'button', class: 'look', 'aria-pressed': String(s.scene === p.name), data: {look: p.name},
        onclick: () => editing ? openLook(p) : applyLook(p, tile)},
      el('span', {class: 'stripe'}, ...stripe(p).map(c => el('i', {style: {background: c}}))),
      el('span', {class: 'n'}, label), el('span', {class: 'd'}, p.desc || 'no description yet'));
      const wrap = el('div', {class: 'look-wrap'}, tile);
      if (editing) wrap.append(el('button', {type: 'button', class: 'kill', 'aria-label': 'Delete ' + label,
        onclick: () => deleteLook(p)}, icon('x')));
      return wrap;
    });
    tiles.push(el('button', {type: 'button', class: 'look new', onclick: () => openLook(null)},
      icon('plus', 's16 heavy'), editing ? 'Save this look' : 'New look'));
    $('#looks').replaceChildren(...tiles);
    $('#edit-looks').textContent = editing ? 'Done' : 'Edit';
    $('#edit-looks').setAttribute('aria-pressed', String(editing));
    paintLookLine();
  }
  async function applyLook(p, tile) {
    haptic();
    const r = room, label = p.label || p.name;
    tile.classList.add('busy');
    try {
      const out = await call('/presets/apply', {name: p.name, room: r.lights}, {timeout: 30000});
      st[r.key].scene = p.name;
      if (r === room) paintLooks();
      say(out.ok === false ? label + ' is on, but a light did not answer' : label + ' is on', out.ok === false);
    } catch (e) { say(e.message, true); }
    finally { tile.classList.remove('busy'); rereadSoon(700); }
  }
  async function deleteLook(p) {
    const label = p.label || p.name;
    if (!confirm('Delete the look "' + label + '"?')) return;
    try { await call('/presets/delete', {name: p.name}); say('Deleted ' + label); await loadLooks(); }
    catch (e) { say(e.message, true); }
  }
  $('#edit-looks').addEventListener('click', () => { haptic(); editing = !editing; paintLooks(); });
  let lookTarget = null;
  function openLook(p) {
    lookTarget = p || null;
    $('#look-dialog-title').textContent = p ? 'Rename the look' : 'Save this look';
    $('#look-dialog-hint').textContent = p ? 'The lights stay as the look saved them.'
      : 'A look keeps every light in the ' + room.name.toLowerCase() + ' exactly as it is now.';
    $('#look-name').value = p ? p.label || '' : '';
    $('#look-desc').value = p ? p.desc || '' : '';
    const d = $('#look-dialog');
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
    $('#look-name').focus();
  }
  const closeLook = () => { const d = $('#look-dialog'); if (d.close) d.close(); else d.removeAttribute('open'); };
  $('#look-cancel').addEventListener('click', closeLook);
  $('#look-form').addEventListener('submit', async e => {
    e.preventDefault();
    const label = $('#look-name').value.trim(), desc = $('#look-desc').value.trim();
    if (!label) return;
    $('#look-save').disabled = true;
    try {
      if (lookTarget) await call('/presets/save', {...lookTarget, label, desc});
      else await call('/presets/capture', {label, desc, room: room.lights}, {timeout: 30000});
      closeLook();
      say(lookTarget ? 'Renamed ' + label : 'Saved ' + label);
      editing = false;
      await loadLooks();
      loadLights();
    } catch (err) { say(err.message, true); }
    finally { $('#look-save').disabled = false; }
  });

  // ============================================================== TJ
  // His feeder (homectl/feeder.py): one portion now, under the same caps as
  // the voice, and the meal plan, which is written onto the feeder itself.
  const tj = {status: null, plan: [], saved: '[]', limits: {max_meals: 10, max_portions: 12}, known: true};
  const dirty = () => JSON.stringify(tj.plan) !== tj.saved;
  const clock = t => {
    const [h, m] = t.split(':').map(Number);
    return ((h % 12) || 12) + ':' + String(m).padStart(2, '0') + (h < 12 ? ' AM' : ' PM');
  };
  const dayOf = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  let tjBusy = false;
  async function loadTj(refresh) {
    if (tjBusy) return;
    tjBusy = true;
    try {
      const [s, sc] = await Promise.all([call('/feeder', {action: 'status'}, {timeout: 25000}),
        call('/feeder', {action: 'schedule', refresh: Boolean(refresh)}, {timeout: 25000})]);
      tj.status = s;
      tj.known = sc.known !== false;
      tj.limits = {max_meals: sc.max_meals || 10, max_portions: sc.max_portions || 12};
      if (!dirty() || !tj.plan.length) {
        tj.plan = (sc.meals || []).map(m => ({time: m.time, portions: m.portions, days: m.days, on: Boolean(m.on)}));
        tj.saved = JSON.stringify(tj.plan);
      }
    } catch (e) { tj.status = {error: e.message}; }
    finally { tjBusy = false; }
    if (panel === 'tj') paintTj();
  }
  function tjSay(text, bad = false) {
    const n = $('#tj-said');
    n.textContent = text || ''; n.hidden = !text; n.classList.toggle('bad', bad);
  }
  function paintTj() {
    const s = tj.status;
    const chip = $('#tj-chip');
    chip.classList.toggle('up', s?.online === true);
    chip.classList.toggle('bad', Boolean(s && (s.online === false || s.error)));
    $('#tj-chip-text').textContent = !s ? 'Checking' : s.error ? 'No answer' : s.online === false ? 'Feeder not answering' : 'Feeder online';
    $('#tj-line').textContent = !s ? 'Asking the feeder…' : s.error ? s.error
      : `${s.today ?? 0} of ${s.cap ?? 6} extra portions today`;
    let lastLine = 'No button feed yet';
    if (s?.last_fed) {
      const day = s.last_fed.slice(0, 10), now = new Date(), yday = new Date(now - 864e5);
      const when = clock(s.last_fed.slice(11, 16));
      lastLine = day === dayOf(now) ? 'Last one at ' + when : day === dayOf(yday) ? 'Last one yesterday at ' + when : 'Last one on ' + day;
    }
    $('#tj-last').textContent = lastLine;
    paintMeals();
  }
  function mealCard(m, i) {
    const when = clock(m.time), max = tj.limits.max_portions;
    const time = el('input', {type: 'time', value: m.time, class: 'fade', 'aria-label': 'Meal time'});
    time.addEventListener('change', () => { if (time.value) { m.time = time.value.slice(0, 5); paintMeals(); } });
    const less = el('button', {type: 'button', 'aria-label': 'Fewer portions', disabled: m.portions <= 1,
      onclick: () => { m.portions = Math.max(1, m.portions - 1); paintMeals(); }}, icon('minus', 's16 heavy'));
    const more = el('button', {type: 'button', 'aria-label': 'More portions', disabled: m.portions >= max,
      onclick: () => { m.portions = Math.min(max, m.portions + 1); paintMeals(); }}, icon('plus', 's16 heavy'));
    const days = DAYS.map((d, bit) => el('button', {type: 'button', 'aria-label': DAY_NAMES[bit],
      'aria-pressed': String(Boolean(m.days & (1 << bit))),
      onclick: () => { const next = m.days ^ (1 << bit); if (next) { m.days = next; paintMeals(); } }}, d));
    return el('div', {class: 'meal' + (m.on ? '' : ' off')},
      el('div', {class: 'line'}, time,
        el('div', {class: 'stepper fade', role: 'group', 'aria-label': 'Portions'}, less,
          el('output', {}, m.portions + (m.portions === 1 ? ' portion' : ' portions')), more),
        el('button', {type: 'button', class: 'drop', 'aria-label': 'Remove the ' + when + ' meal',
          onclick: () => { tj.plan.splice(i, 1); paintMeals(); }}, icon('trash', 's18'))),
      el('div', {class: 'line'},
        el('div', {class: 'days fade', role: 'group', 'aria-label': 'Days'}, ...days),
        makeSwitch((m.on ? 'Turn off the ' : 'Turn on the ') + when + ' meal', m.on, on => { m.on = on; paintMeals(); })));
  }
  function paintMeals() {
    $('#tj-meals').replaceChildren(...tj.plan.map(mealCard));
    const sum = tj.plan.filter(m => m.on).reduce((a, m) => a + m.portions, 0);
    $('#tj-total').textContent = tj.plan.length
      ? sum + (sum === 1 ? ' portion' : ' portions') + ' a day' + (dirty() ? ' · not saved' : '')
      : tj.known ? 'No meals yet' : 'Not read from the feeder yet';
    $('#tj-add').disabled = tj.plan.length >= tj.limits.max_meals;
    $('#tj-save').disabled = !dirty();
  }
  $('#tj-feed').addEventListener('click', async () => {
    const b = $('#tj-feed');
    b.disabled = true; haptic(); tjSay('Feeding…');
    try {
      const out = await call('/feeder', {action: 'feed', portions: 1, by: 'remote'}, {timeout: 30000});
      const bad = !out.ok || out.confirmed === false;
      tjSay(out.said || (out.ok ? 'Fed TJ 1.' : 'Not fed.'), bad);
      if (out.ok) say(out.said || 'Fed TJ 1.', out.confirmed === false);
      loadTj(false);
    } catch (e) { tjSay(e.message, true); }
    finally { setTimeout(() => { b.disabled = false; }, 3000); }
  });
  $('#tj-add').addEventListener('click', () => {
    haptic();
    tj.plan.push({time: '12:00', portions: 2, days: 0x7f, on: true});
    paintMeals();
  });
  $('#tj-save').addEventListener('click', async () => {
    $('#tj-save').disabled = true; haptic(); tjSay('Saving to the feeder…');
    try {
      const out = await call('/feeder', {action: 'set_schedule', meals: tj.plan, by: 'remote'}, {timeout: 30000});
      if (!out.ok) { tjSay(out.said || 'Not saved.', true); paintMeals(); return; }
      tj.plan = (out.meals || tj.plan).map(m => ({time: m.time, portions: m.portions, days: m.days, on: Boolean(m.on)}));
      tj.saved = JSON.stringify(tj.plan);
      tjSay(out.said, out.confirmed === false);
      say(out.said || 'Schedule saved', out.confirmed === false);
      paintMeals();
    } catch (e) { tjSay(e.message, true); paintMeals(); }
  });

  // ======================================================== the wallpaper
  // One picture per room. In the living room it is what the TV shows when
  // its screensaver runs on a picture, so the phone works out the TV's
  // picture the way the TV does: the one it was told to pin, or, when it
  // changes every 3 minutes, the one at this moment's place in the list.
  let shownWall = null, layer = 0;
  const accents = store.get('accents', {});
  const choice = () => choices[room.lights] || {id: null, source: 'bing', rotate: false};
  const pool = from => walls.filter(w => w.from === from);
  const nowPick = list => list.length ? list[Math.floor(Date.now() / 180000) % list.length] : null;
  function onTv() {
    if (room.key !== 'living') return null;
    const a = st.living.status?.ambient;
    if (!a || !a.sleeping || !['landscape', 'futuristic'].includes(a.scene)) return null;
    const list = pool(a.scene === 'landscape' ? 'bing' : 'wallhaven');
    return list.find(w => w.id === a.wallpaper) || nowPick(list);
  }
  function currentWall() {
    if (!walls.length) return null;
    const tv = onTv();
    if (tv) return tv;
    const c = choice();
    if (c.rotate) return nowPick(pool(c.source)) || walls[0];
    return walls.find(w => w.id === c.id) || pool(c.source)[0] || walls[0];
  }
  async function loadWalls() {
    try {
      const got = await call('/wallpapers', undefined, {timeout: 15000});
      walls = got.wallpapers || [];
      choices = got.rooms || {};
    } catch { /* keep what we have */ }
    paintWall();
    if (panel === 'settings') paintSettings();
  }
  function paintWall() {
    const w = currentWall();
    paintCredit(w);
    if (!w || w.id === shownWall) return;
    shownWall = w.id;
    const imgs = [$('#wall-a'), $('#wall-b')], next = imgs[1 - layer];
    next.onload = () => {
      if (shownWall !== w.id) return;
      imgs[layer].classList.remove('on'); next.classList.add('on'); layer = 1 - layer;
    };
    next.onerror = () => { if (shownWall === w.id) shownWall = null; };
    next.src = w.phone;
    theme(w);
  }
  function paintCredit(w = currentWall()) {
    const box = $('#credit');
    box.hidden = panel !== null || !w;
    if (box.hidden) return;
    const art = w.from !== 'bing';
    const title = w.title || (art ? 'Curated art' : 'Bing photo');
    $('#credit-title').textContent = title.charAt(0).toUpperCase() + title.slice(1);
    $('#credit-line').textContent = art ? 'Curated art from Wallhaven' : w.credit || 'Bing photo of the day';
    const tv = onTv();
    $('#credit-tv').textContent = tv && tv.id === w.id ? 'On the living room TV now' : '';
  }
  // The accent colour and the glass come from the picture itself. A bright
  // picture gets darker glass, so white text stays readable on it.
  async function theme(w) {
    let t = accents[w.id];
    if (!t) {
      t = await sample(w);
      if (t) {
        accents[w.id] = t;
        const ids = Object.keys(accents);
        if (ids.length > 120) for (const id of ids.slice(0, ids.length - 120)) delete accents[id];
        store.set('accents', accents);
      }
    }
    if (!t || shownWall !== w.id) return;
    const root = document.documentElement.style;
    root.setProperty('--accent', t.accent);
    root.setProperty('--glass', t.glass);
    root.setProperty('--scrim', t.scrim);
  }
  async function sample(w) {
    try {
      const r = await fetch('/photo?src=' + encodeURIComponent(w.sample), {credentials: 'same-origin',
        headers: TOKEN ? {Authorization: 'Bearer ' + TOKEN} : {}, signal: AbortSignal.timeout(20000)});
      if (!r.ok) return null;
      const bmp = await createImageBitmap(await r.blob());
      const c = document.createElement('canvas');
      c.width = 32; c.height = 32;
      const g = c.getContext('2d', {willReadFrequently: true});
      g.drawImage(bmp, 0, 0, 32, 32);
      return accentOf(g.getImageData(0, 0, 32, 32).data);
    } catch { return null; }
  }
  function accentOf(d) {
    let x = 0, y = 0, weight = 0, light = 0, n = 0;
    for (let i = 0; i < d.length; i += 4) {
      const r = d[i] / 255, g = d[i + 1] / 255, b = d[i + 2] / 255;
      const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, c = max - min;
      light += 0.2126 * r + 0.7152 * g + 0.0722 * b; n++;
      if (c < 0.08) continue;
      const s = c / (1 - Math.abs(2 * l - 1) || 1);
      let h = max === r ? ((g - b) / c) % 6 : max === g ? (b - r) / c + 2 : (r - g) / c + 4;
      h *= Math.PI / 3;
      const wgt = s * c * (1 - Math.abs(l - 0.55));
      x += Math.cos(h) * wgt; y += Math.sin(h) * wgt; weight += wgt;
    }
    light /= n || 1;
    const glass = (0.2 + light * 0.28).toFixed(2), scrim = (0.04 + light * 0.14).toFixed(2);
    if (weight / (n || 1) < 0.02) return {accent: '#ffd2a1', glass, scrim};
    let hue = Math.atan2(y, x) * 180 / Math.PI;
    if (hue < 0) hue += 360;
    return {accent: `hsl(${Math.round(hue)}, 85%, 74%)`, glass, scrim};
  }

  // ========================================================== Settings
  // The status check repaints Settings every 3 seconds. Rebuilding a row
  // that did not change would snap a scrolled row back to its start.
  let wallsKey = '', scenesKey = '';
  function paintSettings() {
    const c = choice();
    if (!source) source = c.source || 'bing';
    $('#wall-note').textContent = 'Picking one shows it on the ' + room.tv + ' as its screensaver, and here behind the glass.';
    for (const b of $$('[data-source]')) b.setAttribute('aria-pressed', String(b.dataset.source === source));
    const showing = currentWall();
    const list = pool(source).slice(0, 24);
    const key = [room.key, source, list.map(w => w.id).join()].join('|');
    if (key !== wallsKey) {
      wallsKey = key;
      $('#walls').replaceChildren(...(list.length ? list.map(w => el('button', {type: 'button', class: 'wall-pick',
        'data-id': w.id, 'aria-label': w.title || w.credit || 'Wallpaper', onclick: () => pickWall(w)},
      el('img', {src: w.thumb, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer'}),
      el('span', {}, (w.from === 'bing' ? w.credit || w.title : w.title) || 'Picture'))) : [el('p', {class: 'note'}, 'No pictures yet. The Mini fetches new ones every 6 hours.')]));
    }
    for (const b of $$('#walls [data-id]')) b.setAttribute('aria-pressed', String(Boolean(showing) && showing.id === b.dataset.id));
    $('#rotate').checked = Boolean(c.rotate);

    const x = here().status, a = x?.ambient;
    if (room.key === 'living') {
      const avail = new Set(a?.available || []);
      const sk = JSON.stringify([a?.sleeping, a?.rotating, a?.scene, a?.available]);
      if (sk !== scenesKey) {
        scenesKey = sk;
        $('#scenes').replaceChildren(...SCENES.map(([id, name]) => el('button', {type: 'button',
          'aria-pressed': String(Boolean(a && a.sleeping && (a.rotating ? id === 'auto' : a.scene === id))),
          disabled: Boolean(a && id !== 'auto' && avail.size && !avail.has(id)),
          onclick: () => startScene(id)}, name)));
      }
      const idle = a?.idleMinutes;
      $('#idle').textContent = idle === 0 ? 'Only by hand' : (idle ?? 5) + ' min';
    } else {
      const s = st.bedroom, tv = s.tv, lock = s.lock || {};
      const p = $('#tv-power');
      p.checked = s.pending ? s.pending.on : Boolean(tv && tv.awake);
      p.disabled = !tv || tv.reachable === false;
      const showingInput = String(tv?.showing || '');
      const m = showingInput.match(/hdmi (\d)/);
      const input = /mac mini/i.test(showingInput) ? 'mini' : m ? 'hdmi' + m[1] : '';
      for (const b of $$('[data-input]')) b.setAttribute('aria-pressed', String(Boolean(tv && tv.awake) && b.dataset.input === input));
      $('#hands-off').checked = Boolean(lock.locked || lock.on || lock.active);
      paintSleep();
    }
    $('#speed').value = String(speed);
    $('#speed-text').textContent = speed + '×';
  }
  // The sleep timer (bedroom): the app closes and the TV turns off when it
  // runs out. The room keeps only the end time, so the lit button is the
  // shortest one that still covers the minutes left.
  function paintSleep() {
    const at = st.bedroom.status?.sleep_at;
    const left = at ? Math.max(0, Math.ceil((at * 1000 - Date.now()) / 60000)) : 0;
    $('#sleep-left').textContent = at ? left + ' min left' : '';
    const options = $$('[data-sleep]').map(b => Number(b.dataset.sleep)).filter(Boolean).sort((a, b) => a - b);
    const lit = at ? (options.find(n => n >= left) ?? options[options.length - 1]) : 0;
    for (const b of $$('[data-sleep]')) b.setAttribute('aria-pressed', String(Number(b.dataset.sleep) === lit));
  }
  for (const b of $$('[data-sleep]')) b.addEventListener('click', async () => {
    haptic();
    const minutes = Number(b.dataset.sleep);
    try {
      const out = await tvAction({type: 'sleep', minutes});
      say(out.message || (minutes ? 'TV off in ' + minutes + ' min' : 'Sleep timer off'));
    } catch (e) { say(e.message, true); }
    poll();
  });

  for (const b of $$('[data-source]')) b.addEventListener('click', () => {
    haptic(); source = b.dataset.source; paintSettings();
    if (choice().rotate) saveChoice({source, rotate: true}).then(() => wallToTv('Start the changing pictures')).catch(e => say(e.message, true));
  });

  async function saveChoice(patch) {
    const where = room.lights;
    const out = await call('/wallpapers/choose', {room: where, ...patch});
    choices[where] = {id: out.id, source: out.source, rotate: out.rotate, at: out.at};
    return out;
  }
  // A TV only shows a picture in its screensaver, and starting the
  // screensaver closes whatever is playing. So the phone asks first when
  // something is on.
  function mayTakeTv(what) {
    const at = tvAt();
    if (at === 'off') return false;
    if (at !== 'busy') return true;
    const title = here().status?.title || 'what is playing';
    return confirm(what + ' on the ' + room.tv + ' now? That closes ' + title + '.');
  }
  // The choice just saved, on the TV now, as its screensaver: `w` is one
  // picture, none means the changing pictures. The living room's P3 takes
  // the picture with its scene. The bedroom page asks this Mini for the
  // choice itself (tvos/os.js, /tvos/api/standby), so it only needs the nudge.
  async function wallToTv(what, w) {
    if (!mayTakeTv(what)) {
      say(tvAt() === 'off' ? 'The ' + room.device + ' is off, so only the phone changed' : 'Only the phone changed');
      return;
    }
    const action = room.key === 'bedroom' ? {type: 'ambient'}
      : w ? {type: 'standby', scene: w.from === 'bing' ? 'landscape' : 'futuristic', wallpaper: w.id}
      : {type: 'standby', scene: source === 'wallhaven' ? 'futuristic' : 'landscape'};
    let out;
    // The choice is saved either way; a TV that refuses only says why.
    try { out = await tvAction(action); } catch (e) { say(e.message, true); return; }
    if (room.key === 'bedroom') {
      const dark = st.bedroom.tv && st.bedroom.tv.awake === false;
      say(dark ? 'Saved. The bedroom TV is off, so it shows when the TV is on.'
        : w ? 'On the bedroom TV now' : 'Pictures change every 3 minutes on the bedroom TV');
    } else say(out.message || (w ? 'Picture sent to the TV' : 'Pictures change every 3 minutes'));
    setTimeout(() => poll(), 1200);
  }
  async function pickWall(w) {
    haptic();
    try {
      await saveChoice({id: w.id});
      source = w.from;
      await wallToTv('Show this picture', w);
    } catch (e) { say(e.message, true); }
    shownWall = null;
    paintWall(); paintSettings();
  }
  $('#rotate').addEventListener('change', async e => {
    const on = e.target.checked;
    try {
      if (on) {
        await saveChoice({rotate: true, source: source || 'bing'});
        await wallToTv('Start the changing pictures');
      } else {
        // Keep the picture on screen now, here and on the TV.
        const w = currentWall();
        await saveChoice(w ? {id: w.id} : {rotate: false, source: source || 'bing'});
        say('The picture stays put');
      }
    } catch (err) { e.target.checked = !on; say(err.message, true); }
    shownWall = null;
    paintWall(); paintSettings();
  });
  function startScene(id) {
    haptic();
    if (!mayTakeTv('Start the screensaver')) { if (tvAt() === 'off') say('The P3 is off', true); return; }
    tvAction({type: 'standby', scene: id})
      .then(out => { say(out.message || sceneName(id) + ' on the TV'); setTimeout(() => poll(), 1200); })
      .catch(e => say(e.message, true));
  }
  $('#idle').addEventListener('click', () => {
    haptic();
    const now = here().status?.ambient?.idleMinutes ?? 5;
    const next = IDLE[(IDLE.indexOf(now) + 1) % IDLE.length];
    tvAction({type: 'ambient_settings', idleMinutes: next})
      .then(out => { say(out.message || 'Saved'); poll(); })
      .catch(e => say(e.message, true));
  });

  // The bedroom TV itself, through the same routes the Jarvis app uses. On
  // wakes the panel and turns it to the Mini, which takes about 20 seconds.
  async function tvPower(on) {
    haptic();
    try {
      const out = await call('/tv', {action: on ? 'on' : 'off'}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      st.bedroom.pending = {on, until: Date.now() + (on ? 30000 : 10000)};
      paintStatus();
      if (panel === 'settings') paintSettings();
      say(on ? 'Waking the TV and turning it to the Mac Mini' : 'Turning the TV off');
      for (const ms of out.landing ? [3000, 8000, 15000, 23000] : [2000, 6000]) setTimeout(readTv, ms);
    } catch (e) { say(e.message, true); readTv(); }
  }
  $('#power').addEventListener('click', () => {
    const s = st.bedroom;
    tvPower(!(s.pending ? s.pending.on : s.tv && s.tv.awake));
  });
  $('#tv-power').addEventListener('change', e => tvPower(e.target.checked));
  for (const b of $$('[data-input]')) b.addEventListener('click', async () => {
    haptic();
    try {
      const out = await call('/tv', {action: 'input', value: b.dataset.input}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not switch.'));
      say('Turning the TV to ' + b.textContent);
      setTimeout(readTv, 2500);
    } catch (e) { say(e.message, true); }
  });
  $('#hands-off').addEventListener('change', async e => {
    const on = e.target.checked;
    try {
      const out = await call('/tv/lock', {on, by: 'phone', why: on ? 'locked from the phone remote' : ''});
      st.bedroom.lock = 'locked' in out ? out : {...st.bedroom.lock, locked: on};
      say(on ? 'Hands off: Jarvis cannot take the TV' : 'Jarvis may use the TV again');
      readTv();
    } catch (err) { e.target.checked = !on; say(err.message, true); }
  });
  $('#speed').addEventListener('input', () => {
    speed = Number($('#speed').value);
    $('#speed-text').textContent = speed + '×';
    store.set('speed', speed);
  });
  $('#reconnect').addEventListener('click', async () => {
    haptic();
    await poll();
    if (room.key === 'bedroom') readTv();
    const s = here();
    say(s.status?.connected ? 'Connected to the ' + room.device : s.err || 'The TV is not connected', !s.status?.connected);
  });

  // ============================================================== start
  setPad(store.get('pad', 'pointer'));
  setTypeTo('tv');
  setRoom(room.key);
  show('tv');
  loadWalls();
  setInterval(() => { if (!document.hidden) poll(); }, 3000);
  setInterval(() => { if (!document.hidden && room.key === 'bedroom') readTv(); }, 30000);
  setInterval(() => { if (!document.hidden && panel === 'lights') loadLights(); }, 30000);
  setInterval(() => { if (!document.hidden) paintWall(); }, 15000);
  setInterval(() => { if (!document.hidden) loadWalls(); }, 10 * 60 * 1000);
  document.addEventListener('visibilitychange', () => {
    fingers.clear(); mark.hidden = true; last = null;
    if (document.hidden) { queue = []; return; }
    poll(); paintWall();
    if (panel === 'lights') loadLights();
    if (panel === 'tj') loadTj(false);
  });
})();
