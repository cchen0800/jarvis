// The phone remote, for both rooms (web/remote.html). The top row says what
// is on the TV, and a tap on it shows the apps. The TV screen is the face
// (the buttons for what is on), with the small player under it while a
// video plays. One bar at the bottom works the TV from every screen: the
// screen key (it opens TV, Lights, TJ and Settings) and Back, Home on its
// own, the volume and the room key. Design, 2026-10-26:
// https://claude.ai/artifact/AuWje9c4apn5KfRSWCqxZF
//
// The two rooms speak to different machines, so each has a short entry in
// ROOMS and the rest of the file asks that entry instead of naming a room:
//
// - The TV. The bedroom's is /tvos/api on this Mini (homectl/tvos.py). The
//   living room's is the P3, through /living-room/api (homectl/
//   livingroom_gateway.py). Both take the same calls: status, actions,
//   command and shot.
// - Lights, looks, scenes, TJ's feeder and the wallpaper live on this Mini
//   for both rooms, so they keep working while the P3 is off.
//
// Speed (Chris, 2026-10-02: "extremely snappy and reactive"). Every press
// through the public door goes out to Cloudflare and back: about 50 ms on a
// warm connection, 100 to 260 ms on a cold one. So the phone never waits on
// the TV to draw. Keys act when the finger goes down, the screen changes at
// once and the room's answer only corrects it, the status is read again
// right after a press, and the page arrives with the apps, the bedroom's
// status and the scenes already in it (#boot).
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
  // A guest's page is fixed to one room (server.py _serve_remote). The
  // server refuses his requests for any other room, whatever this says.
  const LOCK = filled(body.dataset.lock) && ROOMS[body.dataset.lock] ? body.dataset.lock : '';
  body.classList.toggle('one-room', Boolean(LOCK));
  let room = ROOMS[LOCK || body.dataset.room] || ROOMS.bedroom;
  function nextRoom() {
    const keys = Object.keys(ROOMS);
    return ROOMS[keys[(keys.indexOf(room.key) + 1) % keys.length]];
  }

  // What the page arrived with (server.py _remote_boot): the apps, as tiles
  // look (never where they go), the bedroom's status and the scenes. The
  // first paint asks for nothing.
  const BOOT = (() => { try { return JSON.parse($('#boot').textContent) || {}; } catch { return {}; } })();
  const APPS = Array.isArray(BOOT.apps) ? BOOT.apps : [];
  const GROUPS = Array.isArray(BOOT.groups) ? BOOT.groups : [];
  const BY_ID = Object.fromEntries(APPS.map(a => [a.id, a]));
  // An app with `rooms` in apps.json is only in those rooms. Teams is the
  // bedroom's only (2026-10-29): the living room is shared.
  const inRoom = (a, r = room) => !a.rooms || a.rooms.includes(r.key);
  // The tiles under Apps before "All": the six he opens most (Chris,
  // 2026-10-28: "minimize the amount of apps shown"). Opens from the phone,
  // 2026-10-07 to 10-28: YouTube 82, Netflix 21, Prime Video 12, Instagram
  // 10, TikTok 9, HBO Max 8, and 3 or fewer for every other app. Uber Eats
  // and the rest are under "All".
  const FIRST_APPS = ['netflix', 'youtube', 'hbo', 'prime', 'tiktok', 'instagram'].filter(id => BY_ID[id]);
  // The apps a search goes to first, after the ones he used last.
  const SEARCH_FIRST = ['youtube', 'netflix', 'hulu', 'hbo', 'disney', 'prime', 'apple', 'tiktok', 'spotify'];
  let sceneList = Array.isArray(BOOT.scenes) ? BOOT.scenes : [];

  // The screensaver scenes the living room TV has (livingroom/public/app.js).
  const SAVERS = [['auto', 'Surprise me'], ['smiski', 'Smiski'], ['generative', 'Flow'], ['aurora', 'Aurora'],
    ['landscape', 'Earth'], ['futuristic', 'Beyond'], ['sky', 'Outside'], ['music', 'Now playing']];
  const IDLE = [2, 5, 10, 15, 0];
  // Whites go to the bulbs as a colour temperature, which uses their white
  // LEDs. A white made of red, green and blue looks cold and blotchy.
  const SWATCHES = [
    {label: 'Warm white', hex: 'ffc27a', kelvin: 2700}, {label: 'Soft white', hex: 'ffe6c4', kelvin: 3500},
    {label: 'Daylight', hex: 'eef3ff', kelvin: 5600}, {label: 'Red', hex: 'ff2d2d'},
    {label: 'Orange', hex: 'ff7a1e'}, {label: 'Amber', hex: 'ffb020'},
    {label: 'Green', hex: '2dff6a'}, {label: 'Teal', hex: '1ee6c8'}, {label: 'Sky', hex: '1eb4ff'},
    {label: 'Blue', hex: '3c5bff'}, {label: 'Violet', hex: '8a3cff'}, {label: 'Pink', hex: 'ff3d9a'}];
  // A gradient for a floor lamp: its three bulbs, top to bottom. The three
  // colours sit next to each other, so the shade reads as one gradient and
  // not as three blocks.
  // A lamp's bulbs from top to bottom. The bottom one is a plain white, the
  // white of a light bulb, and the colour rises above it (Chris, 2026-10-10).
  const GRADIENTS = [
    {label: 'Sunset', stops: ['ff3d7a', 'ff9a5a', '2700k']}, {label: 'Ember', stops: ['ff4a1e', 'ff9a3c', '2700k']},
    {label: 'Candle', stops: ['ff9a45', 'ffc27a', '2700k']}, {label: 'Rose', stops: ['ff3d7a', 'ffa0b4', '2700k']},
    {label: 'Ocean', stops: ['1e5bff', '5cc8ff', '2700k']}, {label: 'Aurora', stops: ['1eb4ff', '3cf0a8', '2700k']},
    {label: 'Dusk', stops: ['7a35ff', '6a8cff', '2700k']}, {label: 'Berry', stops: ['c832e6', 'ff7ac8', '2700k']}];
  // A stop is a colour, or a white such as '2700k'.
  const stopK = c => /^\d{4}k$/.test(c) ? parseInt(c, 10) : 0;
  // How a tile draws a stop. A white is drawn paler than the lists draw it,
  // so the foot of a tile reads as white beside its colours.
  const stopHex = c => stopK(c) ? 'ffe6c4' : c;
  const SHORT = {'bedroom bulb': 'Bulb', 'chris light bars': 'Light bars', 'rgbic tv backlight': 'TV backlight',
    'living room lamp': 'Arch lamp', 'living room tv light': 'TV light', 'living room ikea lamp': 'IKEA lamp',
    'the lamps': 'Both lamps'};
  const DAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];   // bit 0 is Monday
  const DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  // Answers too plain to be worth a toast.
  const PLAIN = new Set(['Sent', 'Sent.', 'Control sent', 'Clicked', 'Typed', 'Home', 'Back']);

  // Per room: the TV's status and power, its lights, and what plays on it.
  // `opening` is an app pressed a moment ago that the status does not show
  // yet; `media` is the video or song the open app is playing.
  const blank = () => ({status: null, err: '', tv: null, lock: null, lights: [], rows: [], scene: null,
    looks: [], shows: null, pick: null, lightsErr: '', lightsRead: false, pending: null,
    opening: null, media: null, mediaAt: 0, mediaMiss: 0, again: false, vol: null, goodAt: 0});
  const st = {bedroom: blank(), living: blank()};
  // The bedroom's wake up as GET /wake last said it (homectl/wake.py), or
  // null when it did not answer. `wakeAsked`: read since Home came up.
  // `wakeDue`: when that answer goes stale (a sunrise starts or ends).
  let wake = null, wakeAsked = false, wakeDue = 0;
  // A page drawn from the phone's own copy (web/remote-sw.js) carries the
  // status of its last open: it draws the face, and the first read replaces
  // it. Counted as old, so a failed first read does not keep it.
  const CACHED = body.dataset.cached === '1';
  if (BOOT.bedroom && typeof BOOT.bedroom === 'object') Object.assign(st.bedroom, {status: BOOT.bedroom, goodAt: CACHED ? 0 : Date.now()});
  const here = () => st[room.key];
  let panel = 'tv', pad = 'pointer', editing = false, typeTo = 'tv';
  // A face the phone shows over the TV's own for a moment: 'apps' (Now was
  // tapped), 'pad' (a Pointer key) or 'player' (the whole player, from the
  // small one). A change on the TV puts it away. `under` is what the whole
  // player was opened over ('' or 'pad'): Done goes back to it, so a pad
  // opened on YouTube is still there after a look at the player.
  let shown = '', under = '';
  let walls = [], choices = BOOT.rooms && typeof BOOT.rooms === 'object' ? BOOT.rooms : {}, source = null, themes = [], layouts = {};
  // The favourite and deleted themes (the Themes page, /wallpapers/themes).
  let prefs = {favorites: [], deleted: []};
  let speed = Number(store.get('speed', 1.5));
  if (!(speed >= 0.5 && speed <= 3)) speed = 1.5;

  // ------------------------------------------------------------ talking
  async function call(path, payload, {timeout = 12000} = {}) {
    // Any press on the bedroom TV but the volume lifts Night's black frame
    // (tvos.py run_all), and the phone's word that Night is on goes with it.
    if (path === ROOMS.bedroom.api + '/actions' && payload?.actions?.some(a => a.type !== 'volume')) st.bedroom.nightSaid = null;
    // At home a TV press takes the Wi-Fi line (below). A press the line did
    // not take comes back here and goes through the door with its id, and
    // the Mini runs it once whichever way it arrived first.
    let press = '';
    if (payload !== undefined && wifi.open && (WIFI_ROOM[path] || WIFI_LIGHT.has(path))) {
      try { return await wifiSend(path, payload, timeout); }
      catch (e) { if (!e.door) throw e; press = e.press; }
    }
    const headers = {};
    if (payload !== undefined) Object.assign(headers, {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'});
    if (press) headers['X-Jarvis-Press'] = press;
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
    return answered(r.status, out);
  }
  // The room's answer, or the error the phone shows for it.
  function answered(status, out) {
    if (status >= 200 && status < 300) return out;
    let why = out.error || out.said || out.why || '';
    if (status === 401) why = 'Sign in to Jarvis again.';
    if (/living-room remote/.test(why)) why = 'Open the remote at jarvis.leveragedxlabs.com to work the living room TV.';
    throw new Error(why || 'That did not work.');
  }
  const failed = (out, fallback) => out.error || out.why || out.said || out.say || out.message || fallback;

  // ------------------------------------------------------------ motion
  // Every change on this screen moves for a moment and then stops. Nothing
  // moves while the remote sits still, because the glass blurs whatever is
  // behind it and a blur under motion costs every frame (the bedroom TV
  // lagged from that on 2026-08-31). Only transform, opacity and a clip
  // ever animate. With less motion asked for (the phone's setting) things
  // still fade, faster, and nothing slides or grows.
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const EASE = 'cubic-bezier(.23, 1, .32, 1)';     // a strong ease out, for arrivals
  const MOVE = 'cubic-bezier(.77, 0, .175, 1)';    // in and out, for things moving across
  const playing = new WeakMap();                   // the one entry or exit each node runs
  // An animation that leaves the node as its CSS says when it ends. With
  // own, a new one on the same node cancels the old, so a fast second press
  // never leaves a node caught half way.
  function play(node, frames, {duration = 280, delay = 0, easing = EASE, fill = 'none', own = true} = {}) {
    if (!node || !node.animate) return null;
    if (calm.matches) {
      if (!frames.some(f => 'opacity' in f)) return null;
      frames = frames.map(f => ({opacity: f.opacity ?? 1}));
      duration = Math.min(duration, 150); delay = 0;
    }
    if (own) { playing.get(node)?.cancel(); node._parts = null; }
    const a = node.animate(frames, {duration, delay, easing, fill});
    if (own) playing.set(node, a);
    return a;
  }
  const halt = node => {
    playing.get(node)?.cancel(); playing.delete(node);
    for (const p of node._parts || []) { playing.get(p)?.cancel(); playing.delete(p); }
    node._parts = null;
  };
  // Glass stops blurring while anything around it is see-through: the
  // browser blurs only what sits inside that faded box, so the glass goes
  // clear and snaps back to frosted when the fade ends. So a box that holds
  // glass but is not glass itself moves as one, and each glass piece in it
  // fades on its own.
  const isGlass = n => n.matches('.glass');
  const faders = n => isGlass(n) || !n.querySelector('.glass') ? [n]
    : [...n.children].filter(k => !k.hidden).flatMap(faders);
  function playSplit(node, frames, opts = {}) {
    const parts = node && node.animate ? faders(node) : [];
    if (parts.length === 1 && parts[0] === node) return play(node, frames, opts);
    const moves = frames.map(f => ({transform: f.transform ?? 'none'}));
    const fades = frames.map(f => ({opacity: f.opacity ?? 1}));
    const own = opts.own !== false;
    if (own) halt(node);
    const a = play(node, moves, opts);
    const b = parts.map(p => play(p, fades, opts));
    if (own) node._parts = parts;
    if (opts.all) opts.all.push(a, ...b);
    return a || b.find(Boolean) || null;
  }
  // How see-through a node is right now, read from its first glass piece.
  const seen = node => node ? Number(getComputedStyle(faders(node)[0] || node).opacity) || 0 : 1;

  // Show or hide a node with a short entry or exit. A node on its way out
  // takes no taps and no focus, and a second call turns it round at once.
  const LOOKS = {
    rise: {in: [{opacity: 0, transform: 'translateY(10px) scale(.97)'}, {opacity: 1, transform: 'none'}],
           out: [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(6px) scale(.98)'}], inMs: 280, outMs: 170},
    menu: {in: [{opacity: 0, transform: 'translateY(-6px) scale(.95)'}, {opacity: 1, transform: 'none'}],
           out: [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(-4px) scale(.97)'}], inMs: 230, outMs: 140},
    credit: {in: [{opacity: 0, transform: 'translateY(8px)'}, {opacity: 1, transform: 'none'}],
             out: [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'none'}], inMs: 420, outMs: 120, delay: 90},
    fade: {in: [{opacity: 0, transform: 'translateY(4px)'}, {opacity: 1, transform: 'none'}],
           out: [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'none'}], inMs: 220, outMs: 140},
  };
  function reveal(node, open, look = 'rise', {instant = false} = {}) {
    const L = LOOKS[look], shown = !node.hidden && !node._leaving;
    if (open === shown && !(instant && node._leaving)) return;
    halt(node);
    node._leaving = false; node.inert = false;
    if (open) {
      node.hidden = false;
      if (!instant) playSplit(node, L.in, {duration: L.inMs, delay: L.delay || 0, fill: 'backwards'});
      return;
    }
    if (instant || node.hidden) { node.hidden = true; return; }
    node._leaving = true; node.inert = true;
    const a = playSplit(node, L.out, {duration: L.outMs, fill: 'forwards'});
    const gone = () => { if (!node._leaving) return; node._leaving = false; node.inert = false; node.hidden = true; halt(node); };
    if (a) a.onfinish = gone; else gone();
  }
  // A line of text that changes softly, and only when it really changed.
  function setText(node, text) {
    if (node.textContent === text) return;
    const first = !node.textContent;
    node.textContent = text;
    if (!first) play(node, [{opacity: .2, transform: 'translateY(3px)'}, {opacity: 1, transform: 'none'}], {duration: 260});
  }

  // What a thing pushed aside does: it glides to its new place, never
  // jumps there. The places are read before the change and after it, and
  // each node that moved plays the way back as a move that ends where it
  // now stands (a change of size rides along, up to a third). The move is
  // added on top of whatever else the node is doing, so a press or an
  // entry it is in the middle of still shows. Returns how many moved.
  const gliding = new WeakMap();
  function glide(box, change) {
    if (calm.matches || document.hidden || !box || !box.getClientRects().length) { change(); return 0; }
    // The box's own things, and what stands beside the box and beside its
    // parent: they move when the box grows.
    const kids = [...box.children];
    for (let n = box, up = 0; n.parentElement && up < 2 && n !== document.body; n = n.parentElement, up++)
      for (const k of n.parentElement.children) if (k !== n) kids.push(k);
    const was = new Map();
    for (const k of kids.slice(0, 48)) {
      if (k.hidden || k._leaving || !k.getClientRects().length) continue;
      was.set(k, k.getBoundingClientRect());
    }
    for (const k of was.keys()) { gliding.get(k)?.cancel(); gliding.delete(k); }
    change();
    let moved = 0;
    for (const [k, a] of was) {
      if (k.hidden || !k.isConnected) continue;
      const b = k.getBoundingClientRect();
      if (!b.width || !b.height) continue;
      const dx = a.left + a.width / 2 - b.left - b.width / 2, dy = a.top + a.height / 2 - b.top - b.height / 2;
      let sx = a.width / b.width, sy = a.height / b.height;
      if (sx < .75 || sx > 1.34 || sy < .75 || sy > 1.34) sx = sy = 1;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1 && Math.abs(sx - 1) < .01 && Math.abs(sy - 1) < .01) continue;
      if (Math.abs(dx) > innerWidth || Math.abs(dy) > innerHeight) continue;
      try {
        gliding.set(k, k.animate([{transform: `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px) scale(${sx.toFixed(3)}, ${sy.toFixed(3)})`},
          {transform: 'translate(0px, 0px) scale(1, 1)'}], {duration: 300, easing: EASE, composite: 'add'}));
        moved++;
      } catch { /* an engine with no added moves: it jumps, as before */ }
    }
    return moved;
  }
  // A node comes into the page: it fades in where it now stands and what
  // it pushed aside glides. One that pushed the rest down is uncovered
  // from its top edge at the pace the rest moves away, so nothing slides
  // across it. Not over glass: a clip, like a fade, turns glass clear.
  function comeIn(node, look = 'fade') {
    const moved = glide(node.parentElement, () => reveal(node, true, look));
    if (!moved || calm.matches || isGlass(node) || node.querySelector('.glass')) return;
    try { node.animate([{clipPath: 'inset(-24px -24px 100% -24px)'}, {clipPath: 'inset(-24px)'}], {duration: 300, easing: EASE}); } catch { /* it fades only */ }
  }
  // A node leaves the page. One that frees room goes at once and the rest
  // glides into the room; one that frees none fades out.
  function goOut(node, look = 'fade') {
    if (node.hidden) return;
    if (!glide(node.parentElement, () => reveal(node, false, look, {instant: true}))) { node.hidden = false; reveal(node, false, look); }
  }
  // Show or hide a node the TV's state decides (a Skip key, the feed's own
  // buttons). The first call only sets it: that is how the page starts.
  // So does a call made as its view comes up (another face, another tab,
  // the other room): the view arrives whole, with nothing moving inside it.
  let viewAt = 0;
  const newView = () => { viewAt = performance.now(); };
  function appear(node, on, look = 'fade') {
    on = Boolean(on);
    const first = node._shown === undefined, box = node.parentElement;
    node._shown = on;
    if (first || performance.now() - viewAt < 80 || !box || !box.getClientRects().length || document.hidden) { reveal(node, on, look, {instant: true}); return; }
    if (on === (!node.hidden && !node._leaving)) return;
    if (on) comeIn(node, look); else goOut(node, look);
  }
  // An icon that turns into another one (Play into Pause) does it with a
  // small pop, never a blink.
  function setIcon(use, name) {
    const href = '#i-' + name;
    if (!use || use.getAttribute('href') === href) return;
    const first = !use.getAttribute('href');
    use.setAttribute('href', href);
    const svg = use.closest('svg');
    if (!first && svg && svg.getClientRects().length)
      play(svg, [{opacity: 0, transform: 'scale(.6)'}, {opacity: 1, transform: 'none'}], {duration: 200});
  }

  // Lists arrive one item after another, 30 ms apart and never more than
  // 150 ms late. begin() opens a short window; anything drawn into the box
  // inside it joins the same stagger where it already stands, so a list
  // repainted a moment later never flashes.
  const arrivals = new WeakMap();
  const begin = box => { if (box && !calm.matches) arrivals.set(box, performance.now()); };
  function arrive(box) {
    const t0 = box && arrivals.get(box);
    if (t0 == null) return;
    const since = performance.now() - t0;
    if (since > 520) { arrivals.delete(box); return; }
    const across = ['walls', 'recent'].includes(box.id);
    [...box.children].forEach((kid, i) => {
      if (kid._arrived === t0 || kid.hidden || kid.classList.contains('thumb')) return;
      kid._arrived = t0;
      const all = [];
      playSplit(kid, [{opacity: 0, transform: across ? 'translateX(16px)' : 'translateY(10px)'}, {opacity: 1, transform: 'none'}],
        {duration: 300, delay: Math.min(i, 5) * 30, fill: 'backwards', own: false, all});
      for (const a of all) if (a) a.currentTime = since;
    });
  }
  // replaceChildren, plus the stagger when a list that was empty fills.
  // `empty` is how many items an empty list still holds (the looks keep
  // their New tile).
  function refill(box, kids, empty = 0) {
    const was = box.childElementCount;
    box.replaceChildren(...kids);
    if (was <= empty && box.childElementCount > empty) begin(box);
    arrive(box);
  }

  // Press feedback: a button sinks under the finger (remote.css) and stays
  // down at least 90 ms, so a quick tap shows too. iOS only applies :active
  // to a page that listens for touches, hence the empty listener.
  addEventListener('pointerdown', e => {
    const b = e.target.closest && e.target.closest('button, a.row.link');
    if (!b || b.disabled) return;
    const t0 = performance.now();
    b.classList.add('is-pressed');
    const up = ev => {
      if (ev.pointerId !== e.pointerId) return;
      removeEventListener('pointerup', up, true); removeEventListener('pointercancel', up, true);
      setTimeout(() => b.classList.remove('is-pressed'), Math.max(0, 90 - (performance.now() - t0)));
    };
    addEventListener('pointerup', up, true); addEventListener('pointercancel', up, true);
  }, {capture: true, passive: true});
  document.addEventListener('touchstart', () => {}, {passive: true});

  // ------------------------------------------------------------ the toast
  let toastTimer = 0;
  function say(text, bad = false) {
    if (!text) return;
    const t = $('#toast'), up = !t.hidden && !t._leaving;
    $('#toast-text').textContent = text;
    t.classList.toggle('bad', bad);
    lampsSaid(text, bad);
    t.querySelector('use').setAttribute('href', bad ? '#i-x' : '#i-check');
    reveal(t, true, 'rise');
    if (typeof t.showPopover === 'function') {
      try { if (!t.matches(':popover-open')) t.showPopover(); } catch { /* already open or unsupported */ }
    }
    // Already up: the words change in place instead of the toast jumping.
    if (up) play(t.firstElementChild, [{opacity: .4, transform: 'scale(.97)'}, {opacity: 1, transform: 'none'}], {duration: 220});
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      reveal(t, false, 'rise');
      if (typeof t.hidePopover === 'function') setTimeout(() => { try { if (t.hidden && t.matches(':popover-open')) t.hidePopover(); } catch {} }, 250);
    }, bad ? 3600 : 1900);
  }

  // Haptics. Inside the iPhone app (JarvisRemote/) the page asks the app,
  // which buzzes the moment a finger goes down. A web page has one way in:
  // Safari's own switch (input switch) buzzes when it is tapped. Since iOS
  // 26.5 only a real tap counts (WebKit bug 309082), so a click from code,
  // which is what this page used to do, buzzes nothing. On the website every
  // button carries a hidden switch of its own (arm, below), and the switch
  // buzzes when the finger lifts.
  const NATIVE_SWITCH = 'switch' in HTMLInputElement.prototype;
  if (!NATIVE_SWITCH) document.documentElement.classList.add('drawn-switches');
  const APP = window.webkit?.messageHandlers?.jarvis || null;
  let tapped = 0;
  // Keys that act when the finger goes down (onPress) buzz then, so their
  // click buzzes nothing.
  const tapsOnDown = new WeakSet();
  // The app's buzz. `strong` is for a long press.
  function haptic(kind = 'tap') {
    if (!APP) return;
    // One buzz per moment: a button whose own handler buzzes gets the page's
    // buzz on the same click too. Only 50 ms, so quick taps on an arrow each
    // buzz (a held key repeats every 140 ms).
    const now = performance.now();
    if (now - tapped < 50) return;
    tapped = now;
    try { APP.postMessage({haptic: kind}); } catch { /* the app went away */ }
  }
  // Every button taps, not only the ones that remember to call haptic().
  // Keys that act when the finger goes down tap then, so they are left out.
  addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('button, a.row.link');
    if (b && !b.disabled && !tapsOnDown.has(b) && !b.matches('[data-arrow], [data-press], [data-media-press]')) haptic();
  }, true);

  // The website's buzz, two ways (remote.css, .buzz):
  // - A key that acts when the finger goes down (onPress) has a see-through
  //   switch over its whole face. The switch takes the touch and flips
  //   itself when the finger lifts, buzz and all, on every touch. Keys get
  //   tapped fast, and on iOS a fast second tap often makes no click, so a
  //   buzz that waited for one went missing (2026-10-02). A page cannot
  //   scroll from under such a switch, and no key sits on one that scrolls.
  // - Every other button has a see-through label over its face with the
  //   switch hidden inside, so a list still scrolls under the finger. Its
  //   click goes to the switch first: the tap's click stops at the window,
  //   Safari clicks the switch for the label (the buzz), and the switch
  //   hands the button one click of its own once it has flipped. In that
  //   order because a button that redraws itself on a click takes its label
  //   and switch out of the page, and a switch out of the page does not flip
  //   (the light rows' bulbs did, 2026-10-02).
  // Either way the finger's pointer events reach the button as before. The
  // app buzzes natively and needs none of this.
  const BUZZ = !APP && NATIVE_SWITCH && matchMedia('(pointer: coarse)').matches;
  let handing = null;
  function handOn(b, from) {
    if (handing && handing.b === b) handing = null;
    b.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window,
      detail: from.detail || 1, button: from.button, clientX: from.clientX, clientY: from.clientY,
      screenX: from.screenX, screenY: from.screenY,
      altKey: from.altKey, ctrlKey: from.ctrlKey, metaKey: from.metaKey, shiftKey: from.shiftKey}));
  }
  function arm(b) {
    const key = tapsOnDown.has(b), had = b.querySelector(':scope > .buzz');
    if (had && had.classList.contains('key') === key) return;
    had?.remove();
    if (getComputedStyle(b).position === 'static') b.style.position = 'relative';
    const sw = el('input', {type: 'checkbox', switch: true, tabindex: '-1', 'aria-hidden': 'true'});
    for (const t of ['click', 'input']) sw.addEventListener(t, e => e.stopPropagation());
    // After `change`: by then the switch has finished flipping, buzz and
    // all, so a button that redraws itself can no longer cut it short.
    sw.addEventListener('change', e => {
      e.stopPropagation();
      if (handing && handing.b === b) handOn(b, handing.from);
      else if (key) handOn(b, e);
    });
    if (key) sw.className = 'buzz key';
    b.append(key ? sw : el('label', {class: 'buzz', 'aria-hidden': 'true'}, sw));
  }
  function armIn(node) {
    if (node.nodeType !== 1) return;
    if (node.matches('button')) arm(node);
    for (const b of node.querySelectorAll('button')) arm(b);
  }
  if (BUZZ) {
    addEventListener('click', e => {
      const lab = e.target;
      if (!e.isTrusted || !(lab instanceof HTMLLabelElement) || !lab.classList.contains('buzz')) return;
      e.stopPropagation();
      const b = lab.parentElement;
      handing = {b, from: e};
      // Safari found no switch to click: the button still gets its click.
      // Not a click that was eaten after this listener (eatLift below): on
      // 2026-10-21 Wake's click went on to the app under the finger here.
      setTimeout(() => {
        if (!handing || handing.b !== b) return;
        if (e.defaultPrevented) handing = null;
        else handOn(b, e);
      }, 0);
    }, true);
    armIn(body);
    // New buttons, and a button whose text was rewritten, which drops its label.
    new MutationObserver(list => {
      for (const m of list) {
        if (m.target.nodeType === 1 && m.target.matches('button')) arm(m.target);
        for (const n of m.addedNodes) armIn(n);
      }
    }).observe(body, {childList: true, subtree: true});
  }

  // ------------------------------------------------------------ the Wi-Fi line
  // At home a TV press goes straight to the Mini over the Wi-Fi, on a WebRTC
  // data channel (homectl/rtc.py): about 20 ms, against 100 to 260 ms out to
  // Cloudflare and back. The page asks for the line through the door like
  // any other call, so only the owner gets one, and the Mini answers with
  // its home addresses only, so away from home the line never opens and the
  // door carries everything as before. The iPhone app at home already talks
  // to the Mini's Wi-Fi address, so it needs no line.
  const WIFI_ROOM = {'/tvos/api/actions': 'bedroom', '/living-room/api/actions': 'living'};
  // One light and one look ride the line too (Chris, 2026-12-18: "no
  // latency between a button press and the lights"): the door costs 100 to
  // 860 ms, the line about 20 (homectl/rtc.py LIGHT_PATHS).
  const WIFI_LIGHT = new Set(['/set', '/presets/apply']);
  const WIFI_OK = typeof RTCPeerConnection === 'function' && !APP
    && (location.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(location.hostname));
  const ON_WIFI_PAGE = /^(10|192\.168|172\.(1[6-9]|2\d|3[01]))\./.test(location.hostname);
  // `open` only after a ping came back. A line that slept with the phone is
  // pinged again before it carries a press.
  const wifi = {pc: null, dc: null, open: false, ms: 0, tried: 0, waiting: new Map(), retries: 0, timer: 0};
  const WIFI_SLEEP_MS = 12000;
  let pressCount = 0;
  const pressId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 10) + (pressCount++).toString(36);
  const gathered = (pc, ms) => new Promise(done => {
    if (pc.iceGatheringState === 'complete') return done();
    const timer = setTimeout(done, ms);
    pc.addEventListener('icegatheringstatechange', () => {
      if (pc.iceGatheringState === 'complete') { clearTimeout(timer); done(); }
    });
  });
  async function wifiOpen() {
    if (!WIFI_OK || wifi.pc || document.hidden) return;
    wifi.tried = Date.now();
    const pc = new RTCPeerConnection({iceServers: []});
    const dc = pc.createDataChannel('remote');
    Object.assign(wifi, {pc, dc});
    const mine = () => wifi.pc === pc;
    dc.onopen = async () => {
      const ms = await wifiPing(1500);
      if (!mine()) return;
      if (ms == null) { wifiShut(); return; }
      Object.assign(wifi, {open: true, ms, retries: 0});
      paintWifi();
    };
    dc.onclose = () => { if (mine()) wifiShut(); };
    dc.onmessage = e => {
      let m; try { m = JSON.parse(e.data); } catch { return; }
      wifi.waiting.get(m && m.id)?.hear(m);
    };
    pc.onconnectionstatechange = () => {
      if (mine() && ['failed', 'disconnected', 'closed'].includes(pc.connectionState)) wifiShut();
    };
    try {
      await pc.setLocalDescription(await pc.createOffer());
      await gathered(pc, 600);
      if (!mine()) return;
      const out = await call('/rtc/offer', {sdp: pc.localDescription.sdp}, {timeout: 9000});
      if (!mine()) return;
      await pc.setRemoteDescription({type: 'answer', sdp: out.sdp});
      // Away from home the Mini's addresses never answer: give up quietly.
      setTimeout(() => { if (mine() && !wifi.open) wifiShut(); }, 6000);
    } catch { if (mine()) wifiShut(); }
  }
  function wifiShut() {
    const {pc, waiting} = wifi;
    Object.assign(wifi, {pc: null, dc: null, open: false});
    try { pc?.close(); } catch { /* already closed */ }
    // Whatever was still on the line goes through the door instead.
    for (const w of [...waiting.values()]) w.lost();
    waiting.clear();
    paintWifi();
    // Try again later, less often each time: away from home it never opens.
    clearTimeout(wifi.timer);
    if (WIFI_OK) {
      // The first try again comes at 2 s: one slow answer from the Mini used
      // to put every press on the slow road for 10 s.
      const wait = [2, 10, 30, 60, 300][Math.min(wifi.retries++, 4)] * 1000;
      wifi.timer = setTimeout(() => { if (!document.hidden) wifiOpen(); }, wait);
    }
  }
  function wifiPing(ms) {
    return new Promise(done => {
      const dc = wifi.dc, id = pressId(), t0 = performance.now();
      if (!dc || dc.readyState !== 'open') return done(null);
      const end = v => { clearTimeout(timer); wifi.waiting.delete(id); done(v); };
      const timer = setTimeout(() => end(null), ms);
      wifi.waiting.set(id, {hear: m => { if (m.pong) end(Math.round(performance.now() - t0)); }, lost: () => end(null)});
      try { dc.send(JSON.stringify({id, ping: true})); } catch { end(null); }
    });
  }
  // One press on the line, answered like call(). A press the Mini did not
  // acknowledge rejects with `door`, and call() sends it through the door.
  function wifiSend(path, payload, timeout) {
    return new Promise((resolve, reject) => {
      const id = pressId(), t0 = performance.now();
      let got = false;
      const end = () => { clearTimeout(ack); clearTimeout(limit); wifi.waiting.delete(id); };
      // On the Wi-Fi the Mini acknowledges in a few ms. Nothing in 700 ms
      // means the line died with the press on it.
      const ack = setTimeout(() => { if (!got) wifiShut(); }, 700);
      const limit = setTimeout(() => { end(); reject(new Error('No answer in time. Try again.')); }, timeout);
      wifi.waiting.set(id, {
        hear(m) {
          if (m.got) {
            got = true; clearTimeout(ack);
            const ms = performance.now() - t0;
            wifi.ms = Math.round(wifi.ms ? wifi.ms * 0.7 + ms * 0.3 : ms);
            return;
          }
          if (!('status' in m)) return;
          end();
          try { resolve(answered(m.status, m.out || {})); } catch (e) { reject(e); }
        },
        lost() { end(); reject(Object.assign(new Error('The Wi-Fi line dropped.'), {door: true, press: id})); },
      });
      const msg = WIFI_LIGHT.has(path) ? {id, light: {path, body: payload}} : {id, room: WIFI_ROOM[path], actions: payload.actions};
      try { wifi.dc.send(JSON.stringify(msg)); }
      catch { wifiShut(); }
    });
  }
  // Back on the phone: a line that slept with it must answer a ping before
  // it carries a press. One that does not, or none at all, opens anew.
  async function wifiWake() {
    if (!WIFI_OK) return;
    // He is back at the phone, so the slow retry clock starts over.
    wifi.retries = 0;
    if (wifi.pc) {
      const ms = await wifiPing(600);
      if (ms != null && wifi.pc) { Object.assign(wifi, {open: true, ms}); paintWifi(); return; }
      wifiShut();
      wifi.retries = 0;
    }
    if (Date.now() - wifi.tried > 3000) { clearTimeout(wifi.timer); wifiOpen(); }
  }
  function paintWifi() {
    const t = $('#wifi-line');
    if (t) t.textContent = wifi.open ? 'Wi-Fi · ' + Math.max(1, wifi.ms) + ' ms' : ON_WIFI_PAGE ? 'Wi-Fi' : 'Internet';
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
  const STATUS_KEPT_MS = 15000;
  async function poll(r = room) {
    const s = st[r.key];
    // A read already on its way may have left before the press that asked
    // for this one, so it reads once more when it lands.
    if (polling[r.key]) { s.again = true; return; }
    polling[r.key] = true;
    try { s.status = await call(r.api + '/status', undefined, {timeout: 9000}); s.err = ''; s.goodAt = Date.now(); }
    catch (e) {
      // One read that failed is a blip, not a TV that went away. The last
      // good answer stands for a few seconds, so the face stays and the
      // keys still go. Before (to 2026-10-21) one failed read showed Off
      // and refused every key until a read came back.
      if (!s.status || Date.now() - s.goodAt > STATUS_KEPT_MS) { s.status = null; s.err = e.message; }
    }
    finally { polling[r.key] = false; }
    fullBase(s);
    saverHeld(s);
    // A theme stepped to with the keyboard is named until the TV wakes.
    if (!s.status?.ambient?.sleeping) lastTheme[r.key] = null;
    homeHeld(s);
    if (r.key === 'bedroom') nightHeld(s);
    volHear(r, s.status && s.status.volume);
    volWarm(r);
    const x = s.status, o = s.opening;
    // An app pressed a moment ago stays drawn until the TV shows it.
    if (o && (!x || Date.now() > o.until || (o.video ? (x.url || '').includes(o.video) : o.app ? x.app === o.app : (x.url || '') !== o.was))) s.opening = null;
    if (s.again) { s.again = false; poll(r); }
    if (r !== room) return;
    paintStatus();
    paintWall();
    if (panel === 'settings') paintSettings();
    if (appOpen() && !s.media && (!s.mediaAt || performance.now() - s.mediaAt > 2500)) readMediaSoon(0);
  }
  // The phone says the screensaver is up, or gone, at the press. The TV says
  // so itself a moment later: its page starts the screensaver, and only
  // then tells the room. A read made in between still has the old answer.
  // The phone used to believe it, so the Screensaver buttons went back to
  // Home's and then came again (Chris, 2026-10-05: "it's flickering all
  // over in the remote app too"). Now the phone keeps its own word until
  // the TV agrees, for six seconds at most.
  function saverSaid(on, s = here()) {
    s.saverSaid = {on, until: Date.now() + 6000};
    if (s.status) s.status = {...s.status, ambient: {...(s.status.ambient || {}), sleeping: on}};
  }
  function saverHeld(s) {
    const said = s.saverSaid, a = s.status && s.status.ambient;
    if (!said) return;
    if (!a || Date.now() > said.until || Boolean(a.sleeping) === said.on) s.saverSaid = null;
    else s.status = {...s.status, ambient: {...a, sleeping: said.on}};
  }
  // Home is the same. The phone draws Home at the press, and the TV closes
  // its app a moment later. A read made in between, or one that left before
  // the press, still names the app, so the phone went back to the app's
  // buttons and then to Home again (Chris, 2026-10-11: "it flicks to the
  // home screen, then back to the playback controls, then home"). The phone
  // keeps Home until the TV agrees, for six seconds at most. The hold is
  // only for what was on the TV at the press: anything opened after it,
  // from this phone or another, shows at once.
  const tvShows = x => [x.app || '', x.ultra ? 'ultra' : '', x.game || ''].join(' ');
  function homeSaid(s = here()) {
    if (!s.status) return;
    s.homeSaid = {was: tvShows(s.status), until: Date.now() + 6000};
    s.status = {...s.status, app: null, title: 'Home', url: null, ultra: null, game: null};
  }
  function homeHeld(s) {
    const said = s.homeSaid, x = s.status;
    if (!said) return;
    if (!x || s.opening || Date.now() > said.until || tvShows(x) !== said.was || (atHome(x) && !x.ultra && !x.game)) s.homeSaid = null;
    else s.status = {...x, app: null, title: 'Home', url: null, ultra: null, game: null};
  }
  // Night is on in the bedroom: its stage is the black frame. The phone
  // keeps its own word from a Night or Morning press for six seconds. Then
  // the status's `night` counts, once the Mini sends one. Before that, the
  // phone's word stands until a press on the TV, or until the TV shows
  // anything but Home.
  function nightOn() {
    const s = st.bedroom, said = s.nightSaid, x = s.status;
    if (said && Date.now() < said.until) return said.on;
    if (x && typeof x.night === 'boolean') return x.night;
    return Boolean(said && said.on);
  }
  function nightHeld(s) {
    const said = s.nightSaid, x = s.status;
    if (said && Date.now() >= said.until && x && (!atHome(x) || x.ultra || x.game || x.ambient?.sleeping)) s.nightSaid = null;
  }
  // A press changes the TV a moment later, so the phone looks again soon
  // after it, instead of at the next three-second read.
  function pollSoon(...after) {
    const r = room;
    for (const ms of after.length ? after : [250, 1200]) setTimeout(() => { if (r === room && !document.hidden) poll(r); }, ms);
  }
  // The TV itself: its power and its input (and the bedroom's lock). The
  // Mini keeps a live picture of each TV (homectl/tvwatch.py) and answers
  // one held request the moment it changes, so a TV turned on with its own
  // remote, or from the other phone, shows here within about two seconds.
  // Until 2026-10-23 the phone asked every half minute (Chris: "the remote
  // should reflect the state of the TV as much as possible").
  const TV_PATH = {bedroom: '/tv', living: '/living-tv'};
  const WATCH_PATH = {bedroom: '/tv/watch', living: '/living-tv/watch'};
  // The bedroom's Fire TV says `awake`, the living room's says `on`.
  const tvIsOn = (tv, r = room) => Boolean(tv && (r.key === 'bedroom' ? tv.awake : tv.on === true));
  // The input on screen, in the names the input buttons carry.
  const tvInput = (tv, r = room) => (tvIsOn(tv, r) && tv.input) || '';
  const BEDROOM_INPUTS = {mini: 'Mac Mini', hdmi1: 'HDMI 1', hdmi3: 'HDMI 3'};
  function inputName(id, r = room) {
    if (r.key === 'bedroom') return BEDROOM_INPUTS[id] || id;
    const i = (st[r.key].tv?.inputs || []).find(x => x.id === id);
    return i ? i.name || i.label || id : id;
  }
  // What is on its way to the TV: this phone's own press, or one the Mini
  // says is running (the other phone's, or Jarvis's own).
  function tvGoing(s = here()) {
    if (s.pending) return {what: s.pending.on ? 'on' : 'off'};
    if (s.pendingInput) return {what: 'input', to: s.pendingInput.to};
    const b = s.tv && s.tv.busy;
    return b && Date.now() / 1000 - b.since < 90 ? b : null;
  }
  // A press is over when the TV agrees, gives up, or the clock runs out.
  // It answers true when a Turn on ended with the TV still dark.
  function settleTv(r) {
    const s = st[r.key], tv = s.tv || {}, busy = Boolean(tv.busy), was = s.pending;
    if (s.pending && (Date.now() > s.pending.until || (!busy && tvIsOn(tv, r) === s.pending.on)
      || (s.pending.on && !busy && tv.wake === 'failed')
      || (!s.pending.on && s.pending.heard && !busy && tv.off === 'failed'))) s.pending = null;
    if (s.pendingInput && (Date.now() > s.pendingInput.until
      || (!busy && tvInput(tv, r) === s.pendingInput.to)
      || (s.pendingInput.heard && !busy && tv.input_failed === s.pendingInput.to))) s.pendingInput = null;
    return Boolean(was && was.on && !s.pending && !tvIsOn(tv, r));
  }
  // An Off answered "on its way" ends with the TV still lit. A failure
  // counts only once the Mini has answered this press (`heard`): until then
  // the flag in a picture is the last press's, and a retry read it as its own.
  const offStayed = (s, tv) => Boolean(s.pending && !s.pending.on && s.pending.heard && !tv.busy && tv.off === 'failed');
  // An input answered "on its way" ends with the TV still on another input.
  const inputStayed = (s, tv) => Boolean(s.pendingInput && s.pendingInput.heard && !tv.busy && tv.input_failed === s.pendingInput.to);
  function takeTv(r, tv) {
    if (!tv) return;
    const s = st[r.key];
    if (r.key === 'bedroom' && tv.lock) s.lock = tv.lock;
    s.tv = tv;
    const lit = offStayed(s, tv), stayed = inputStayed(s, tv);
    const dark = settleTv(r);
    if (room !== r) return;
    // The top row says "It did not turn on" from now on. The toast says
    // what to try, once, at the moment it failed.
    if (dark) say('The TV did not turn on. Try its own remote once.', true);
    if (lit) say('The TV did not turn off.', true);
    if (stayed) say('The TV did not switch.', true);
    paintStatus();
    if (panel === 'settings') paintSettings();
  }
  // The picture the Mini holds now: no wait, and nothing asked of the TV.
  async function readTv(r = room) {
    const s = st[r.key];
    try { takeTv(r, (await call(WATCH_PATH[r.key] + '?wait=0', undefined, {timeout: 15000})).tv); }
    catch (e) {
      s.tv = {reachable: false, error: e.message}; s.pending = null; s.pendingInput = null;
      if (room === r) { paintStatus(); if (panel === 'settings') paintSettings(); }
    }
    watchTv();
  }
  // One request held open for the room on screen. The Mini answers it when
  // the TV's picture changes, or after 25 seconds with nothing new.
  const tvWatch = {gen: 0, key: ''};
  async function watchTv() {
    const r = room;
    if (tvWatch.key === r.key || document.hidden) return;
    const gen = ++tvWatch.gen;
    tvWatch.key = r.key;
    let after = null, misses = 0;
    try {
      while (gen === tvWatch.gen && r === room && !document.hidden) {
        try {
          const q = after == null ? '?wait=0' : '?wait=25&after=' + after;
          const out = await call(WATCH_PATH[r.key] + q, undefined, {timeout: 30000});
          if (gen !== tvWatch.gen) return;
          misses = 0;
          after = out.version;
          takeTv(r, out.tv);
        } catch {
          if (gen !== tvWatch.gen) return;
          misses++;
          await new Promise(done => setTimeout(done, Math.min(10000, 1000 * misses)));
        }
      }
    } finally { if (gen === tvWatch.gen) tvWatch.key = ''; }
  }

  // ------------------------------------------------------------ the faces
  // The TV tab wears the face for what is on the TV: Home, an app
  // (Browse, YouTube or a feed), Music or Ultra. Each one keeps only the
  // buttons that work there (Chris, 2026-10-02: "a custom remote page for
  // each app so it is tailored and not cluttered"). Off and Screensaver
  // show Home, and the top row says which it is.
  function tvOff() {
    const s = here(), tv = s.tv, going = tvGoing(s);
    // An Off shows Off at the press. A wake keeps Off, with "Waking the
    // TV…" in the top row, until the TV says it is on: the faces of a lit
    // TV on a dark one were the remote saying something untrue.
    if (going && going.what !== 'input') return true;
    // A bedroom TV off the Wi-Fi is asleep: Turn on wakes it with a wake
    // packet (homectl/firetv.py).
    if (room.key === 'bedroom') return Boolean(tv && ((tv.reachable !== false && tv.awake === false)
      || (tv.reachable === false && tv.can_wake)));
    // The LG is silent while it is off, and just as silent when it is
    // unplugged or off the Wi-Fi. Its own word, or our own Off, is "off".
    // A silence with no reason counts only while nothing is open on the P3,
    // so a TV that fell off the Wi-Fi never hides a film's buttons.
    if (!tv || !tv.paired) return false;
    if (tv.on === false) return true;
    const x = s.status;
    const busy = Boolean(x && x.connected && (x.ultra || s.opening || !atHome(x)));
    return tv.reachable === false && tv.on == null && !busy;
  }
  const atHome = x => !x.app && (!x.title || x.title === 'Home');
  function appOpen() {
    const s = here(), x = s.status;
    return Boolean(x && x.connected && !x.ultra && !x.game && !(x.ambient && x.ambient.sleeping) && (s.opening || !atHome(x)));
  }
  // An open app's face. YouTube is the YouTube app on the phone ("YouTube
  // on the phone"), a feed of short videos is one card to swipe, and any
  // other app is the pad. A video that starts keeps the face, and the
  // small player comes up under it: the face used to swap whole under the
  // thumb (2026-10-26).
  // A feed needs a TV that reads the video on its page (`feed_buttons`):
  // the card's tap is the video's own pause.
  // X is a feed in the bedroom only (`feed_in`, tvos/xfeed.js).
  function isFeed(a) { return Boolean(a && (a.feed || (a.feed_in || []).includes(room.key))); }
  function feedApp() {
    const s = here(), a = BY_ID[(s.opening && s.opening.app) || s.status?.app];
    return Boolean(isFeed(a) && features().has('feed_buttons'));
  }
  // Spotify is his library on the phone ("Spotify on the phone", below).
  function appFace() { return tubeApp() ? 'tube' : spotApp() ? 'music' : feedApp() ? 'feed' : 'browse'; }
  // A video (not a song) is playing in the open app.
  function videoOn() {
    const m = here().media;
    return Boolean(m && m.kind !== 'music');
  }
  function faceNow() {
    const s = here(), x = s.status;
    if (!x) return s.err ? 'off' : '';
    if (!x.connected || tvOff()) return 'off';
    if (x.ultra) return 'ultra';
    if (x.ambient && x.ambient.sleeping) return 'screensaver';
    if (s.opening) return appFace();
    if (x.game === 'island') return 'island';
    if (x.game === 'minecraft') return 'minecraft';
    if (x.game) return 'game';
    if (atHome(x)) return 'home';
    if (spotApp()) return 'music';
    if (s.media && s.media.kind === 'music') return 'music';
    return appFace();
  }
  const tvAt = () => {
    const f = faceNow();
    return !f || f === 'off' ? 'off' : f === 'screensaver' || f === 'home' ? f : 'busy';
  };
  // The faces that show Home on the phone: Home itself, the screensaver
  // and the TV off.
  const homeFace = () => face === 'home' || face === 'screensaver' || face === 'off';
  function paintStatus() {
    const s = here(), ok = Boolean(s.status && s.status.connected);
    if (st.bedroom.status) tjAlert(tjMissedNow());
    for (const dot of $$('.alive')) {
      dot.classList.toggle('up', ok);
      dot.classList.toggle('bad', !ok && Boolean(s.err || s.status));
    }
    const awake = s.pending ? s.pending.on : tvIsOn(s.tv);
    // The LG's state is known only once it is connected and has said, or
    // we turned it off ourselves.
    const told = Boolean(s.tv) && (room.key === 'bedroom' || Boolean(s.pending) || (s.tv.paired === true && s.tv.on != null));
    const p = $('#power');
    p.classList.toggle('on', awake);
    p.classList.toggle('off', told && !awake);
    // It pulses while the TV turns on or off, as the sheet's key does.
    p.classList.toggle('waking', Boolean(s.pending));
    p.setAttribute('aria-label', room.name + ' TV' + (told ? ', ' + (awake ? 'on' : 'off') : ''));
    paintFeatures();
    paintFace();
    paintNow();
    if (tvSheet.open) paintTvSheet();
  }
  function paintFeatures() {
    const f = features(), known = Boolean(here().status);
    for (const n of $$('[data-needs]')) n.hidden = known && !f.has(n.dataset.needs);
    // A row marked data-owner is never on a guest's page.
    for (const n of $$('[data-only]')) n.hidden = n.dataset.only !== room.key || (Boolean(LOCK) && 'owner' in n.dataset);
    // A TV with none of its own apps (Games, Island, Ultra scroll) gets no
    // empty section for them.
    const own = $$('#own-apps > button').some(b => !b.hidden);
    $('#own-head').hidden = !own; $('#own-apps').hidden = !own;
    $('#pad-hint2').textContent = f.has('right_click') ? 'Hold for right click · two fingers to scroll' : 'Two fingers to scroll';
    if (pad === 'picture' && known && !f.has('picture')) setPad('pointer');
    tellApp();
  }
  let face = '', faceWant = '';
  const facesBox = $('#faces');
  // Each app the TV opens starts on the pointer (Chris, 2026-10-02). Arrows
  // or Picture, once picked, stay until the TV goes home or to another app.
  // An app that moves its own highlight with the arrow keys (HBO Max,
  // `arrows` in tvos/apps.json) starts on Arrows instead, in a room that
  // can wake that highlight (the "arrows" feature). A feed of short videos
  // (TikTok, Instagram Reels) has its own card to swipe, so its pad is on
  // the pointer, for a sign-in sheet.
  const hostOf = u => { try { return new URL(u).host; } catch { return ''; } };
  let padFor = store.get('padFor', '');
  function padForApp() {
    const s = here(), x = s.status || {};
    if (face === 'home') { if (padFor) { padFor = ''; store.set('padFor', ''); } return; }
    if (!['browse', 'tube', 'feed', 'music'].includes(face)) return;
    const app = (s.opening && s.opening.app) || x.app || hostOf(x.url || '');
    if (!app || room.key + ' ' + app === padFor) return;
    padFor = room.key + ' ' + app; store.set('padFor', padFor);
    const a = BY_ID[app];
    const first = a && a.arrows && features().has('arrows') ? 'arrows' : 'pointer';
    // A page played with the arrow keys themselves (2048, `keys`) needs
    // no highlight to wake, so it opens on Arrows in every room.
    const want = a && a.keys ? 'arrows' : first;
    if (pad !== want) setPad(want);
  }
  // A face that takes the place of another by itself (a video started or
  // ended on the TV) takes no press for the first 350 ms. A tap already on
  // its way to the pad must not land on Next, and one on its way to Pause
  // must not click the TV. The pad still takes a slide at once; only its
  // taps wait. A face his own press opened is live at once.
  let byHand = false;
  let islandOnFace = () => {};
  let mcOnFace = () => {};       // the Minecraft pad lets go when it leaves (below)   // the island face reads where your Smiski is (T029c, below)
  for (const t of ['pointerdown', 'click', 'keydown', 'submit']) window.addEventListener(t, () => {
    byHand = true; setTimeout(() => { byHand = false; }, 0);
  }, true);
  function paintFace() {
    const next = faceNow();
    if (next !== face) {
      // Something new on the TV puts away the apps, the pad or the player
      // the phone had up over the old face.
      if (face && shown) shown = '';
      if (next !== 'feed') speedOff();
      // Comments belong to the page they were opened on.
      if (!['browse', 'tube', 'feed'].includes(next)) here().comments = null;
      face = next;
    }
    // The open player goes when its video does.
    if (shown === 'player' && !videoOn()) shown = under;
    padForApp();
    // A TV on its screensaver, or off, keeps Home on the phone: the apps,
    // the lights, the top row and the bar (Chris, 2026-11-03: "remove the
    // tap to wake, allow the menu bar in the bottom of the screen so that
    // way we can change the lights to either room"). The top row says what
    // the TV is doing. Home or an app wakes it, and the power key turns it on.
    const want = shown === 'apps' || homeFace() ? 'home' : shown === 'pad' ? 'browse' : shown === 'player' ? 'video' : face;
    body.dataset.face = face;
    body.dataset.shown = shown;
    // The pad's X, when the pad is up over another face.
    $('#pad-close').hidden = shown !== 'pad';
    const swap = !byHand && [...facesBox.children].some(n => !n.hidden);
    for (const n of facesBox.children) {
      const on = n.dataset.face === want;
      if (on !== n.hidden) continue;
      n.hidden = !on;
      if (on) {
        newView();
        if (swap) { n.classList.add('settling'); setTimeout(() => n.classList.remove('settling'), 350); }
        playSplit(n, [{opacity: 0, transform: 'translateY(10px) scale(.985)'}, {opacity: 1, transform: 'none'}], {duration: 260});
        if (n.dataset.face === 'browse' && pad === 'picture') takeShot();
      } else if (n.dataset.face === 'browse') endTouches();
    }
    if (want === 'home') paintHome();
    else if (want === 'browse') paintBrowse();
    else if (want === 'feed') paintFeed();
    else if (want === 'tube') paintTube();
    else if (want === 'music') paintSpot();
    else if (want === 'ultra') paintUltra();
    // The small player, under the pad or the YouTube list while a video
    // plays, and under the apps when they are up over one of those.
    const small = videoOn() && want !== 'video' && (face === 'browse' || face === 'tube');
    const player = $('#player'), was = !player.hidden && !player._leaving;
    appear(player, small);
    // Like a face, the player that comes or goes by itself moves things
    // under the thumb, so for 350 ms neither it nor the face takes a press.
    // A tap on its way to the pad must not land on Next, one on its way to
    // Search must not land on the player, and one on its way to Pause must
    // not click the TV. A slide on the pad still moves the pointer.
    const calmFor = n => { if (!n) return; n.classList.add('settling'); setTimeout(() => n.classList.remove('settling'), 350); };
    if (!byHand && small !== was) { calmFor(player); calmFor(facesBox.querySelector('[data-face="' + want + '"]')); }
    if (want === 'video' || want === 'music' || small) paintMedia();
    paintOffers();
    paintComments();
    islandOnFace(want === 'island');
    mcOnFace(want === 'minecraft');
    faceWant = want;
    paintRest();
  }
  // Skip (an intro, an ad) and the Movie look, over the player. Gone with
  // the video.
  function paintOffers() {
    if (!videoOn() || face === 'off') { appear($('#np-skip'), false); appear($('#movie-offer'), false); }
    paintPlayLights();
    appear($('#offers'), Boolean($('#np-skip')._shown) || Boolean($('#movie-offer')._shown) || Boolean($('#play-lights')._shown));
  }

  // ------------------------------------------------------------- Now
  // What is on the TV, in the top row: the app's logo and name, and a small
  // line with the room and anything to know (Chris, 2026-10-26: no card,
  // "a waste of space"). A tap shows the apps over whatever face is up; a
  // second tap puts them away. What plays is in the small player.
  const badgeText = name => name.charAt(0).toUpperCase() + (/\+$/.test(name) ? '+' : '');
  // An app's logo: the 16:9 tile the TV's home screen shows (/tvos/logos,
  // open like the icons). It lies over the app's colours and its name or
  // letter, so a logo that does not load takes itself out and they show.
  function logoFor(a, onGone) {
    const img = el('img', {class: 'logo skin-brand', src: '/tvos/logos/' + encodeURIComponent(a.id) + '.svg', alt: '', decoding: 'async', draggable: 'false'});
    img.addEventListener('error', () => { img.remove(); if (onGone) onGone(); });
    return img;
  }
  function paintBadge(node, a, iconName) {
    const key = a ? 'app:' + a.id : 'ic:' + iconName;
    if (node._key === key) return;
    const first = !node._key;
    node._key = key;
    if (a) {
      node.style.setProperty('--app-bg', a.color);
      node.style.setProperty('--app-ink', a.ink);
      node.classList.add('has-logo');
      node.replaceChildren(badgeText(a.name), logoFor(a, () => node.classList.remove('has-logo')));
    } else {
      node.classList.remove('has-logo');
      node.style.removeProperty('--app-bg');
      node.style.removeProperty('--app-ink');
      node.replaceChildren(icon(iconName, 's20'));
    }
    if (!first) play(node, [{transform: 'scale(.8)', opacity: .3}, {transform: 'none', opacity: 1}], {duration: 260});
  }
  // The bedroom's sleep timer lives with its TV app, the living room's
  // with its TV (the P3 cannot turn the TV off).
  const sleepAt = () => (room.key === 'bedroom' ? st.bedroom.status?.sleep_at : st.living.tv?.sleep_at) || null;
  function sleepText() {
    const at = sleepAt();
    if (!at) return '';
    const left = Math.max(0, Math.ceil((at * 1000 - Date.now()) / 60000));
    return 'Sleep in ' + (left >= 60 ? Math.floor(left / 60) + ' h ' + (left % 60 ? (left % 60) + ' min' : '') : left + ' min').trim();
  }
  // The TV is on, and on something that is not this room's Jarvis screen.
  function elsewhereText() {
    const tv = here().tv;
    if (!tv) return '';
    // An app of the Fire TV's own that has no name here reads "unknown".
    // A TV the Mini cannot reach and has no way to wake may be unplugged.
    if (room.key === 'bedroom') return tv.reachable === false && !tv.can_wake ? 'The TV is not answering'
      : tv.awake && tv.showing && !/mac mini/i.test(tv.showing)
      ? 'The TV is on ' + (tv.showing === 'unknown' ? 'another app' : tv.showing) : '';
    if (tv.paired && tv.reachable === false && tv.on == null) return 'The TV is not answering';
    // The LG: only once it has said which input is the Jarvis PC.
    if (tv.on !== true || !tv.pc_input || tv.input === tv.pc_input) return '';
    return 'The TV is on ' + (tv.input ? tv.showing : 'one of its own apps');
  }
  // "Hands off the TV" (Settings) is on: Jarvis may not take the bedroom
  // TV by himself. The top row says so on every screen, so it is never a
  // mystery: a stray tap left it on for two hours on 2026-10-26, and every
  // app came up as a card in the middle of the TV. The lock arrives with
  // each read of the TV (/tv/watch).
  function handsOff() {
    const l = room.key === 'bedroom' ? here().lock : null;
    return Boolean(l && l.locked && !(l.until && Date.now() / 1000 >= Number(l.until)));
  }
  function paintNow() {
    const s = here(), x = s.status, m = s.media;
    let title, sub = '', a = null, ic = 'tv';
    const sleep = sleepText();
    const tv = s.tv;
    const elsewhere = elsewhereText();
    // The living room P3 that does not answer says what to do about it.
    const lost = room.key === 'living' ? 'Start Jarvis on its desktop' : '';
    if (!x) {
      title = s.err ? (room.key === 'living' ? 'P3 not answering' : 'Not connected') : 'Connecting…';
      sub = room.key === 'living' ? (s.err ? lost : '') : s.err;
    } else if (s.pending) {
      title = s.pending.on ? 'Waking the TV…' : 'Turning the TV off…';
    } else if (face === 'off') {
      // The badge keeps the TV: the power key is beside it on the same row,
      // and two power marks side by side read as two power keys. A TV in
      // deep sleep off the Wi-Fi is a TV that is off, not one that does
      // not answer: the bedroom's wakes with a wake packet (can_wake).
      title = !x.connected ? (room.key === 'living' ? 'P3 not answering' : 'Not connected') : 'TV is off';
      sub = !x.connected ? (x.why || lost)
        : tv && tv.wake === 'failed' ? 'It did not turn on'
        : tv && tv.reachable === false && tv.on !== false && !(tv.can_wake && room.key === 'bedroom') ? 'The TV is not answering' : '';
    } else if (face === 'ultra') {
      a = BY_ID[x.ultra.service === 'reels' ? 'instagram' : 'tiktok'] || null;
      title = 'Ultra scroll';
      sub = [x.ultra.count + (x.ultra.count === 1 ? ' feed' : ' feeds'), sleep].filter(Boolean).join(' · ');
    } else if (face === 'game') {
      ic = 'gamepad'; title = GAME_NAMES[x.game] || 'Games'; sub = sleep;
    } else if (face === 'screensaver') {
      ic = 'moon'; title = 'Screensaver'; sub = saverName();
    } else if (face === 'home') {
      ic = 'home'; title = 'Home'; sub = elsewhere || sleep;
    } else {
      a = BY_ID[(s.opening && s.opening.app) || x.app] || null;
      title = a ? a.name : x.title || 'A web page';
      // An ad says how long it has left.
      const ad = m && m.ad ? 'Ad' + (Number.isFinite(m.ad_left) ? ' · ' + clockOf(m.ad_left) + ' left' : '') : '';
      sub = s.opening ? (s.opening.link ? 'Opening the link…' : 'Opening…') : [ad, elsewhere || sleep].filter(Boolean).join(' · ');
    }
    if (x && handsOff()) sub = ['Hands off', sub].filter(Boolean).join(' · ');
    setText($('#now-title'), title);
    setText($('#now-sub'), sub || '');
    paintBadge($('#now-badge'), a, ic);
    $('#now').setAttribute('aria-expanded', String(shown === 'apps'));
    $('#now').setAttribute('aria-label', (a ? a.name : title) + '. ' + (shown === 'apps' ? 'Hide the apps' : 'Show the apps'));
  }
  $('#now').addEventListener('click', () => {
    // From another screen the tap brings the TV back, with the apps up.
    if (!tvOpen()) {
      if (!homeFace()) shown = 'apps';
      show('tv'); paintFace(); paintNow();
      return;
    }
    // At home the apps are already up: the tap goes to the search box.
    if (homeFace() && !shown) { $('#search').focus(); return; }
    shown = shown === 'apps' ? '' : 'apps';
    paintFace(); paintNow();
  });

  // ---------------------------------------------------- sending, in order
  // Presses (keys, clicks, typing) go one request at a time, in order.
  // Movement does not wait for an answer. Through the public address one
  // trip takes 50 to 260 ms, and a pointer that waited for each answer moved
  // about six times a second (2026-10-02). Moves and scrolls are sums, so
  // their order does not matter: the phone adds up the finger's travel and
  // sends it every 33 ms, with up to four requests out at once. A scroll
  // makes the bedroom TV read the whole page again, so scrolls go out at
  // most every 100 ms. Presses made in the same moment ride one request.
  let busy = false, queue = [];
  const loud = new WeakSet();
  const MOTION = {move: 33, scroll: 100}, FLYING = 4;
  const drift = {move: null, scroll: null}, sentAt = {move: 0, scroll: 0};
  let flying = 0, motionTimer = 0;
  // What the TV's text box holds once the presses already sent land, and
  // what each typed press leaves there (syncTyped). A press that is dropped,
  // or whose request fails, never reached the box, so the phone's idea of
  // the box goes back and the next letter types the rest again. Before
  // (to 2026-10-21) the phone believed every letter landed, and one failed
  // request left the two boxes out of step. A new box starts a new round.
  const typedAfter = new WeakMap();
  let tvTyped = '', typedRound = 0;
  const forget = () => { queue = []; drift.move = drift.scroll = null; typed = tvTyped; };
  const takeMotion = () => ['move', 'scroll'].flatMap(k => {
    const a = drift[k];
    drift[k] = null;
    return a ? [a] : [];
  });
  function moveOn() {
    clearTimeout(motionTimer); motionTimer = 0;
    // A press waits for nothing but the movement before it, and movement
    // after a press waits for the press, so a click lands where the pointer was.
    if (busy || queue.length || flying >= FLYING) return;
    const now = performance.now(), actions = [];
    let soonest = Infinity;
    for (const k of ['move', 'scroll']) {
      if (!drift[k]) continue;
      const wait = sentAt[k] + MOTION[k] - now;
      if (wait > 0) { soonest = Math.min(soonest, wait); continue; }
      actions.push(drift[k]); drift[k] = null; sentAt[k] = now;
    }
    if (soonest < Infinity) motionTimer = setTimeout(moveOn, soonest);
    if (!actions.length) return;
    const r = room;
    flying++;
    call(r.api + '/actions', {actions}, {timeout: 30000})
      .then(out => {
        if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
        if (out.woke) say('The TV woke up');
      })
      .catch(e => { drift.move = drift.scroll = null; say(e.message, true); poll(r); })
      .finally(() => { flying--; if (queue.length) flush(); else moveOn(); });
  }
  async function flush() {
    // Movement still in the air lands first; its answer calls flush again.
    if (busy || !queue.length || flying) return;
    busy = true;
    const r = room, actions = queue.splice(0, 32), tvHad = tvTyped, round = typedRound;
    for (const a of actions) { const t = typedAfter.get(a); if (t && t.round === round) tvTyped = t.text; }
    try {
      const out = await call(r.api + '/actions', {actions}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      if (out.woke) { say('The TV woke up'); pollSoon(150); }
      // What the click landed on (the bedroom TV names it, server.py
      // _tvos_click_at). A click on nothing looked the same as a click on
      // a button, so he pressed again.
      if (typeof out.hit === 'string' && actions[actions.length - 1].type === 'click' && r === room) padSay(out.hit || 'No button there');
      // A TV that stayed on another input says so, every time.
      else if (out.tv_held || (actions.some(a => loud.has(a)) && out.message && !PLAIN.has(out.message))) say(out.message);
      // A tap, OK or Back can open another page, and Back's words belong to
      // the page they were read on: look again soon, not at the next
      // three-second read (the real chain, 2026-10-26: 3.5 s of old words).
      if (actions.some(a => a.type === 'click' || (a.type === 'key' && (a.key === 'enter' || a.key === 'back')))) pollSoon(700, 1600);
    } catch (e) {
      if (round === typedRound) tvTyped = tvHad;
      forget(); say(e.message, true);
      if (actions.some(a => a.type === 'launch' || a.type === 'open')) st[r.key].opening = null;
      // A press the TV refused changed nothing: the TV's word counts again.
      st[r.key].saverSaid = st[r.key].homeSaid = null;
      poll(r);
    }
    finally { busy = false; if (queue.length) queueMicrotask(flush); else moveOn(); }
  }
  const clamp = v => Math.max(-2000, Math.min(2000, v));
  function send(action, announce = false) {
    const s = here();
    if (!s.status) { say(s.err || 'Still connecting to the TV.', true); return false; }
    // Comments open on the TV: the pad's scroll and Up and Down move the
    // comments, not what sits under the TV's pointer (on TikTok, Up and
    // Down are the next clip).
    if (commentsOn() && (action.type === 'scroll' || (action.type === 'key' && (action.key === 'up' || action.key === 'down')))) {
      if (action.type === 'key') commentsStep(action.key === 'up' ? -1 : 1);
      else commentsWheel(action.dy);
      return true;
    }
    if (action.type in MOTION) {
      const d = drift[action.type];
      if (d) { d.dx = clamp(d.dx + action.dx); d.dy = clamp(d.dy + action.dy); }
      else drift[action.type] = {type: action.type, dx: clamp(action.dx), dy: clamp(action.dy)};
      moveOn();
      return true;
    }
    // Movement that has not gone yet rides ahead of the press, in the same request.
    if (queue.length > 120) { say('Catching up. Try again in a moment.', true); return false; }
    queue.push(...takeMotion(), action);
    if (announce) loud.add(action);
    // A microtask, not a timer: every press made in this same moment joins
    // the request, and the request still leaves before the next frame.
    if (!busy) queueMicrotask(flush);
    return true;
  }
  async function ordered(path, payload) {
    queue.push(...takeMotion());
    while (busy || queue.length || flying) { await flush(); await new Promise(res => setTimeout(res, 30)); }
    busy = true;
    try { return await call(path, payload, {timeout: 30000}); }
    finally { busy = false; if (queue.length) queueMicrotask(flush); }
  }
  // A video press leaves after every press before it, but the presses after
  // it do not wait for its answer. The TV answers a video press only once
  // the page shows it landed, up to 0.4 s later (comments always take that
  // long: YouTube's panel slides), and the D-pad queued behind that wait
  // (Chris, 2026-12-18: "Make the TV presses faster"). The phone has drawn
  // the press already (mediaPress), so nothing waits on the answer.
  async function unheld(path, payload) {
    queue.push(...takeMotion());
    while (busy || queue.length || flying) { await flush(); await new Promise(res => setTimeout(res, 30)); }
    return call(path, payload, {timeout: 30000});
  }
  async function tvAction(action) {
    const out = await (action.type === 'media' ? unheld : ordered)(room.api + '/actions', {actions: [action]});
    if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
    return out;
  }

  // ---------------------------------------------------------------- panels
  // Changing panel is a segue. Between tabs the new panel slides in from
  // the side its tab sits on and the old one drifts the other way. From the
  // wallpaper a panel rises out of the bar, and closing sinks it back. The
  // old panel fades over the new one for 170 ms and takes no taps meanwhile.
  const TABS = ['tv', 'lights', 'tj', 'settings'];
  const BOXES = {tv: ['.panel.tv'], lights: ['#looks', '#light-list'], tj: ['#tj-meals'],
    settings: ['#talk-voices', '#talk-bursts', '#talk-sounds', '#scene-list', '#walls']};
  const boxesOf = name => (BOXES[name] || []).map(q => $(q)).filter(Boolean);
  // A wide window (a laptop) has two columns (remote.css): the TV remote
  // stays on the left and the open tab sits beside it. So the TV is never
  // the open tab there, and a tab is always open: `side` is the last one.
  const wideQ = matchMedia('(min-width: 960px)'), tvPanel = $('[data-panel="tv"]');
  let wide = wideQ.matches, side = 'lights';
  const tvOpen = () => wide || panel === 'tv';
  // A panel at rest: shown or hidden, never caught half way.
  function settle(p, hide) {
    halt(p); p._leaving = false; p.inert = false; p.classList.remove('leaving'); p.hidden = hide;
  }
  function segue(from, to) {
    const all = $$('[data-panel]').filter(p => !(wide && p === tvPanel));
    if (wide && (tvPanel.hidden || tvPanel._leaving)) settle(tvPanel, false);
    const out = from !== to ? all.find(p => p.dataset.panel === from && !p.hidden) : null;
    const inn = all.find(p => p.dataset.panel === to) || null;
    const a = TABS.indexOf(from), b = TABS.indexOf(to);
    const side = a >= 0 && b >= 0 ? Math.sign(b - a) : 0;
    for (const p of all) if (p !== out && p !== inn) settle(p, true);
    if (out) {
      // A panel still on its way in leaves from where it got to, not from
      // fully shown, so a fast second tap never flashes it.
      const from0 = Math.min(1, seen(out));
      settle(out, false);
      out._leaving = true; out.inert = true; out.classList.add('leaving');
      const away = side ? `translateX(${-side * 18}px)` : to === null ? 'translateY(16px) scale(.96)' : 'scale(.98)';
      const gone = () => { if (out._leaving) settle(out, true); };
      const x = playSplit(out, [{opacity: from0, transform: 'none'}, {opacity: 0, transform: away}], {duration: 170, fill: 'forwards'});
      if (x) x.onfinish = gone; else gone();
    }
    if (inn) {
      settle(inn, false);
      const start = side ? `translateX(${side * 28}px)` : to === 'typing' ? 'translateY(20px)' : 'translateY(18px) scale(.96)';
      playSplit(inn, [{opacity: 0, transform: start}, {opacity: 1, transform: 'none'}], {duration: side ? 300 : 340, fill: 'backwards'});
    }
  }
  function show(next) {
    newView();
    if (wide && (next === 'tv' || next === null)) {
      if (panel === side) return;
      next = side;
    }
    if (TABS.includes(next) && next !== 'tv') side = next;
    volClose();
    const prev = panel, before = barRects();
    panel = next;
    body.dataset.open = next || 'none';
    segue(prev, next);
    for (const b of $$('[data-tab]')) b.setAttribute('aria-expanded', String(b.dataset.tab === next));
    glideBar(before, prev);
    paintModeKey();
    if (next === 'typing') setMenu(false);
    const box = $('#type-text');
    if (next === 'typing') {
      // The TV's box is a new one each time, so the phone's starts empty too.
      if (typeTo === 'tv') { box.value = ''; typedFresh(); }
      box.focus();
    } else box.blur();
    if (prev === 'tv' && next !== 'tv' && !wide) endTouches();
    const boxes = boxesOf(next);
    boxes.forEach(begin);
    if (next === 'lights') {
      paintLights(); paintLooks(); paintShows();
      loadLights(); readWake();
      if (!here().looks.length) loadLooks();
    }
    if (next === 'tj') { paintTj(); loadTj(true); }
    if (next === 'settings') { paintSettings(); paintTalk(); loadScenes(); readTv(); loadFriends(); loadGuests(); loadInvite(); loadRoomSwitches(); readWake(); }
    if (prev === 'settings' && next !== 'settings') talkLeave();
    if (next === 'tv') { poll(); readMediaSoon(0); takeShot(); }
    paintCredit();
    paintRest();
    boxes.forEach(arrive);
  }

  // The screens' white pill is one thumb, clipped to the open one, that
  // slides to the next pick, down the menu on a phone and across the row
  // on a laptop. Measured by the box, which a press does not move.
  const bar = $('#bar'), tabs = $$('[data-tab]');
  const barThumb = el('i', {class: 'thumb still', 'aria-hidden': 'true', style: {transition: 'opacity .2s ease'}});
  bar.prepend(barThumb); bar.classList.add('glides');
  const barRects = () => new Map(tabs.map(b => [b, b.getBoundingClientRect()]));
  const inset = (x, y, w, h, W, H, r) => `inset(${y}px ${W - x - w}px ${H - y - h}px ${x}px round ${r}px)`;
  function glideBar(before, prev, still = false) {
    const on = tabs.find(b => b.dataset.tab === panel);
    if (before && !still) for (const b of tabs) {
      const was = before.get(b), now = b.getBoundingClientRect();
      const dx = (was.left + was.width / 2) - (now.left + now.width / 2);
      if (Math.abs(dx) > .5) play(b, [{transform: `translateX(${dx}px)`}, {transform: 'none'}], {duration: 320, easing: MOVE});
    }
    if (!on) { barThumb.style.opacity = '0'; return; }
    const W = bar.clientWidth, H = bar.clientHeight;
    const to = inset(on.offsetLeft, on.offsetTop, on.offsetWidth, on.offsetHeight, W, H, 20);
    const wasOn = barThumb.style.opacity === '1';
    barThumb.style.clipPath = to;
    barThumb.style.opacity = '1';
    if (still) return;
    const old = before && tabs.find(b => b.dataset.tab === prev);
    if (old && wasOn) {
      const box = bar.getBoundingClientRect(), r = before.get(old);
      const from = inset(r.left - box.left - bar.clientLeft, r.top - box.top - bar.clientTop, r.width, r.height, W, H, 20);
      play(barThumb, [{clipPath: from}, {clipPath: to}], {duration: 320, easing: MOVE});
    } else {
      const from = inset(on.offsetLeft + 8, on.offsetTop + 4, Math.max(0, on.offsetWidth - 16), Math.max(0, on.offsetHeight - 8), W, H, 16);
      play(barThumb, [{opacity: 0, clipPath: from}, {opacity: 1, clipPath: to}], {duration: 260});
    }
  }

  // Every segmented control (Pointer or Arrows, the TV inputs, the sleep
  // timer...) gets the same kind of thumb. It follows aria-pressed, so the
  // code that picks a button needs to know nothing about it. A CSS
  // transition moves it, which picks up from where it is on a fast second
  // press.
  function glideSeg(seg, still = false) {
    const t = seg._thumb;
    if (!seg.offsetWidth) return;          // hidden: placed again when it shows
    const on = [...seg.children].find(b => b.tagName === 'BUTTON' && b.getAttribute('aria-pressed') === 'true');
    if (!on) { t.style.opacity = '0'; seg._at = ''; return; }
    const to = inset(on.offsetLeft, on.offsetTop, on.offsetWidth, on.offsetHeight, seg.clientWidth, seg.clientHeight, 19);
    if (to === seg._at && t.style.opacity === '1') return;
    const jump = still || !seg._at || t.style.opacity !== '1';
    if (jump) t.classList.add('still');
    t.style.clipPath = to;
    seg._at = to;
    if (jump) { void t.offsetWidth; t.classList.remove('still'); }
    t.style.opacity = '1';
  }
  const segWatch = new MutationObserver(recs => {
    for (const seg of new Set(recs.map(r => r.target.closest('.seg')))) if (seg) glideSeg(seg);
  });
  const sized = 'ResizeObserver' in window ? new ResizeObserver(list => {
    for (const e of list) if (e.target === bar) glideBar(null, null, true); else glideSeg(e.target, true);
  }) : null;
  for (const seg of $$('.seg')) {
    seg._thumb = el('i', {class: 'thumb', 'aria-hidden': 'true'});
    seg.prepend(seg._thumb);
    seg.classList.add('glides');
    segWatch.observe(seg, {subtree: true, attributes: true, attributeFilter: ['aria-pressed']});
    sized?.observe(seg);
  }
  sized?.observe(bar);
  addEventListener('resize', () => { glideBar(null, null, true); for (const seg of $$('.seg')) glideSeg(seg, true); paintWall(); });

  // ------------------------------------------------------ the screens menu
  // The screen key opens the screens over itself (Chris, 2026-10-26: "maybe
  // one that expands out and lets you select the mode"). A pick opens that
  // screen, the pill slides to it, and the menu goes away a moment later.
  // A tap anywhere else, or Escape, puts it away. A laptop has no menu:
  // the screens sit open over the right-hand column.
  const foot = $('#foot'), modeKey = $('#mode-key'), menuVeil = $('#menu-veil');
  const TAB_ICONS = {tv: 'tv', lights: 'bulb', tj: 'paw', settings: 'sliders'};
  const screensOpen = () => foot.classList.contains('menu-open');
  let menuTimer = 0;
  function setMenu(open, byKeys = false) {
    clearTimeout(menuTimer);
    open = Boolean(open) && !wide;
    if (open === screensOpen()) return;
    foot.classList.toggle('menu-open', open);
    modeKey.setAttribute('aria-expanded', String(open));
    menuVeil.hidden = !open;
    if (open) {
      volClose();
      glideBar(null, null, true);
      if (byKeys) (tabs.find(b => b.dataset.tab === panel) || tabs[0]).focus();
    } else if (bar.contains(document.activeElement)) modeKey.focus({preventScroll: true});
  }
  // The screen key steps through TV, TJ and Settings, one tap each (Chris,
  // 2026-12-18: "that left button needs to cycle between TV, TJ and
  // settings"). Lights has its own key beside it, so it is not a step. From
  // Lights the next tap goes to the TV. House guests never see TJ.
  const IS_GUEST = body.dataset.guest === '1';
  const CYCLE = ['tv', 'tj', 'settings'];
  const TAB_NAMES = {tv: 'TV', lights: 'Lights', tj: 'TJ', settings: 'Settings'};
  const nextScreen = () => {
    const pick = CYCLE[(CYCLE.indexOf(panel) + 1) % CYCLE.length];
    return IS_GUEST && pick === 'tj' ? 'settings' : pick;
  };
  function paintModeKey() {
    const on = TABS.includes(panel) ? panel : 'tv';
    // Lights has its own key in the bar, so the screens key does not wear a
    // second bulb beside it.
    setIcon($('#mode-icon'), on === 'lights' ? 'grid' : TAB_ICONS[on]);
    modeKey.setAttribute('aria-label', 'On ' + TAB_NAMES[on] + '. Go to ' + TAB_NAMES[nextScreen()]);
    $('#lights-key').setAttribute('aria-pressed', String(panel === 'lights'));
  }
  // The Lights key in the bar (Chris, 2026-12-04): Lights from any screen,
  // and a second tap goes back to the TV.
  $('#lights-key').addEventListener('click', () => {
    haptic();
    setMenu(false);
    show(panel === 'lights' && !wide ? 'tv' : 'lights');
  });
  modeKey.addEventListener('click', () => { haptic(); setMenu(false); show(nextScreen()); });
  // A finger down anywhere but the menu and its key puts the menu away.
  // Back, Home and the volume still take that same touch.
  document.addEventListener('pointerdown', e => {
    if (screensOpen() && !e.target.closest('#bar, #mode-key, #lights-key')) setMenu(false);
  }, true);
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && screensOpen()) { e.preventDefault(); e.stopImmediatePropagation(); setMenu(false); modeKey.focus(); }
  }, true);
  for (const b of tabs) b.addEventListener('click', () => {
    haptic();
    const tab = b.dataset.tab;
    if (panel !== tab) show(tab);
    if (wide) return;
    // The page is live at once: only the menu waits, to show the pill go.
    menuVeil.hidden = true;
    menuTimer = setTimeout(() => setMenu(false), calm.matches ? 0 : 160);
  });
  // The window crossed the two-column width. Going wide, the TV remote
  // comes back beside the open tab. Going narrow, the open tab keeps the
  // screen and the TV remote goes back behind its own tab.
  wideQ.addEventListener('change', () => {
    setMenu(false);
    wide = wideQ.matches;
    if (!wide) { if (panel !== 'tv') settle(tvPanel, true); return; }
    if (panel === 'tv' || panel === null) show(side);
    else settle(tvPanel, false);
    poll(); readMediaSoon(0); takeShot();
  });

  // ------------------------------------------------------------ the rooms
  function setRoom(key) {
    newView();
    volClose();
    room = ROOMS[LOCK || key] || ROOMS.bedroom;
    forget(); editing = false;
    // The other room's faces start fresh: nothing shown over them, nothing
    // picked, and every list drawn again for this room.
    shown = ''; ultraPick = 'all'; homeKey = sceneKey = '';
    wakeAsked = false;
    clearSearch();
    body.dataset.room = room.key;
    if (APP) try { APP.postMessage({room: room.key}); } catch { /* the app went away */ }
    setText($('#room-name'), room.name);
    if ($('#rest-room')) setText($('#rest-room'), room.name);
    tvBright.want = null;
    paintCam();
    // The key at the bottom right wears the room it is in, and says where
    // one tap goes.
    setIcon($('#room-icon'), {bedroom: 'bed', living: 'sofa'}[room.key] || 'home');
    $('#room-button').setAttribute('aria-label', room.name + '. Change to ' + nextRoom().name + '. Hold for night');
    document.title = room.name + ' remote';
    $('#page-title').textContent = room.name + ' remote';
    $('#reconnect').textContent = 'Reconnect the ' + room.device;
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
    if (panel === 'lights') { paintLights(); paintLooks(); paintShows(); loadLights(); loadLooks(); }
    if (panel === 'settings') { paintSettings(); paintTalk(); }
    poll();
    readTv();
    // An app open on arrival: its video face comes with the first answer.
    readMediaSoon(0);
  }
  // The room key, at the bottom right: one tap goes to the next room and
  // opens nothing (Chris, 2026-10-12). The rooms take turns in the order
  // ROOMS lists them. A page fixed to one room has no key.
  // A room switch is a view transition where Safari has one (iOS 18): the
  // old room fades into the new, then the new room's panel arrives. Without
  // one, the panel fades and rises in on its own.
  function changeRoom(key) {
    const swap = () => {
      setRoom(key);
      const boxes = boxesOf(panel);
      boxes.forEach(begin);
      boxes.forEach(arrive);
    };
    if (document.startViewTransition && !document.hidden) {
      // A transition the browser skips (a hidden page) still runs the swap;
      // only its `ready` promise fails, and that is not worth an error.
      try { document.startViewTransition(swap).ready.catch(() => {}); return; } catch { /* run it plainly */ }
    }
    swap();
    playSplit($('.stage'), [{opacity: 0, transform: 'translateY(8px)'}, {opacity: 1, transform: 'none'}], {duration: 320});
  }
  // Hold the key instead (Chris, 2026-10-14) and the room it shows goes to
  // night: every light off and a light show stopped. In the bedroom that is
  // its Night, the same as the first chip on Home (night, below). A living
  // room look never reaches the TV, so the phone asks the P3 for the
  // screensaver itself, the way the Screensaver key does.
  const NIGHT_LOOK = {living: 'living_room_off'};
  let roomHold = 0, roomHeld = false;
  const roomKey = $('#room-button');
  roomKey.addEventListener('pointerdown', () => {
    roomHeld = false; clearTimeout(roomHold);
    if (LOCK) return;
    roomHold = setTimeout(() => { roomHeld = true; haptic('strong'); goodNight(room); }, 600);
  });
  for (const t of ['pointerup', 'pointercancel', 'pointerleave']) roomKey.addEventListener(t, () => clearTimeout(roomHold));
  roomKey.addEventListener('contextmenu', e => e.preventDefault());
  roomKey.addEventListener('click', () => {
    // The finger lifting after a hold is a click too. It changes nothing.
    if (roomHeld) { roomHeld = false; return; }
    if (LOCK) return;
    haptic();
    changeRoom(nextRoom().key);
  });
  async function goodNight(r) {
    if (r.key === 'bedroom') return night();
    const s = st[r.key], a = s.status?.ambient;
    say('Good night');
    const jobs = [call('/presets/apply', {name: NIGHT_LOOK[r.key], room: r.lights}, {timeout: 30000})];
    if (r.key === 'living' && tvAt() !== 'off') {
      jobs.push(ordered(r.api + '/actions', {actions: [a?.saver ? {type: 'standby', scene: a.saver,
        ...(a.saverWallpaper ? {wallpaper: a.saverWallpaper} : {})} : {type: 'standby'}]}));
    }
    const [lit, tv] = await Promise.allSettled(jobs);
    s.scene = NIGHT_LOOK[r.key];
    // The living room's night is its screensaver; the bedroom's is a black frame.
    if (s.status && r.key === 'living') saverSaid(true, s);
    if (r === room) { shown = ''; paintStatus(); if (panel === 'lights') { paintLooks(); loadLights(); } }
    const lightsOk = lit.status === 'fulfilled' && lit.value.ok !== false;
    const tvOk = !tv || (tv.status === 'fulfilled' && tv.value.ok !== false);
    if (!lightsOk) say(lit.status === 'rejected' ? lit.reason.message : 'Good night, but a light did not answer', true);
    else if (!tvOk) say(tv.status === 'rejected' ? tv.reason.message : failed(tv.value, 'The TV did not take the screensaver.'), true);
    pollSoon(500, 2000);
  }
  // The bedroom's Night (Chris, 2026-10-28) is a route of its own on the
  // Mini (POST /night): every light off, the TV's app closed, the black
  // frame at its dimmest, and all music stopped, Spotify on the HomePod
  // too. Its chip on Home and a hold on the room key both send it. The chip
  // turns to Morning at once, and the Mini's answer only corrects it.
  async function night() {
    const s = st.bedroom, was = s.nightSaid;
    say('Good night');
    s.nightSaid = {on: true, until: Date.now() + 6000};
    paintHomeLooks();
    try {
      const out = await call('/night', {}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'Night did not start.'));
    } catch (e) { s.nightSaid = was; say(e.message, true); }
    if (room.key === 'bedroom') { shown = ''; paintStatus(); rereadSoon(700); pollSoon(500, 2000); }
    readWake();
  }
  // Morning, while the room sleeps: the wake up starts now, with a sunrise
  // of a minute (POST /wake/start). The chip stays Morning through that
  // sunrise, as for any sunrise, so it is drawn so at once.
  async function morning() {
    const s = st.bedroom, was = s.nightSaid;
    say('Good morning');
    s.nightSaid = {on: false, until: Date.now() + 6000};
    if (wake) wake = {...wake, state: 'sunrise'};
    paintHomeLooks();
    try {
      const out = await call('/wake/start', {}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The morning did not start.'));
    } catch (e) { s.nightSaid = was; say(e.message, true); }
    if (room.key === 'bedroom') pollSoon(500, 2000);
    readWake();
  }
  // The bedroom's wake up, from GET /wake. Read when Home comes up, when
  // Settings opens, after each press on it here, and once a moment the
  // last answer named has passed (a sunrise starts or ends). Never on a
  // clock of its own. A read that fails leaves a plain Night chip with no
  // time, and Settings keeps what it showed.
  async function readWake() {
    if (LOCK) return;
    wakeAsked = true; wakeDue = 0;
    try { takeWake(await call('/wake')); }
    catch { wake = null; }
    paintWake();
  }
  function takeWake(out) {
    if (!out || out.ok === false || typeof out.on !== 'boolean') throw new Error(failed(out || {}, 'The wake up did not answer.'));
    wake = out;
    const now = Date.now(), next = Date.parse(out.next || '') || 0;
    // The next sunrise starts so many minutes before its alarm. One that
    // runs now ends at its own ring.
    const marks = [next - (out.sunrise || 0) * 60000, next];
    if (out.state === 'sunrise') marks.push((Date.parse(out.ring_at || '') || now + 60000) + 5000);
    const due = marks.filter(t => t > now);
    wakeDue = due.length ? Math.min(...due) : 0;
  }
  // "8:35" when the alarm rings within a day, else ''. The time is the
  // Mini's own clock, read off the answer, 12-hour with no AM or PM.
  function alarmSoon(w = wake) {
    const at = w && w.on ? Date.parse(w.next || '') : NaN, hm = /T(\d\d):(\d\d)/.exec(w?.next || '');
    if (!hm || !(at > Date.now() && at - Date.now() <= 864e5)) return '';
    return ((Number(hm[1]) % 12) || 12) + ':' + hm[2];
  }
  // The bedroom's first chip on Home: Night with the alarm's time, or
  // Morning while the room sleeps or a sunrise runs. None anywhere else.
  function nightChip() {
    if (LOCK || room.key !== 'bedroom') return null;
    if (nightOn() || wake?.state === 'sunrise') return {kind: 'morning', at: ''};
    return {kind: 'night', at: alarmSoon()};
  }
  function paintWake() {
    paintHomeLooks();
    paintAlarms();
  }
  // The old Jarvis app, from Settings. Not on a page fixed to one room.
  if (LOCK) $('#app-link').hidden = true;
  if (TOKEN && location.origin !== PUBLIC) $('#app-link').href = '/app?token=' + encodeURIComponent(TOKEN);
  // The iPhone app on the Wi-Fi has a device key, not the token: the old app opens through the public door.
  else if (location.origin !== PUBLIC) $('#app-link').href = PUBLIC + '/app';

  // ======================================================== the TV panel
  // Keys that act when the finger goes down, the way a real remote does,
  // instead of when it lifts (a tenth of a second later). Hold one that
  // repeats (the volume, Delete) to keep it going. A keyboard or VoiceOver
  // press arrives as a click with no pointer, and does the same thing once.
  function onPress(b, fn, repeat = b.hasAttribute('data-repeat')) {
    let wait = 0, again = 0;
    const stop = () => { clearTimeout(wait); clearInterval(again); };
    tapsOnDown.add(b);
    if (BUZZ) arm(b);
    b.addEventListener('pointerdown', e => {
      if (e.button !== 0 || b.disabled) return;
      stop(); haptic(); fn();
      if (repeat) wait = setTimeout(() => { again = setInterval(() => { haptic(); fn(); }, 140); }, 420);
    });
    for (const t of ['pointerup', 'pointercancel', 'pointerleave', 'lostpointercapture']) b.addEventListener(t, stop);
    b.addEventListener('click', e => { if (e.detail === 0) fn(); });
    b.addEventListener('contextmenu', e => e.preventDefault());
  }

  // ---------------------------------------------------------------- the bar
  // Back, Home and the volume, the same on every screen.
  const KEY_SAYS = new Set(['mute', 'fullscreen']);
  function keyPress(key) {
    // Back with the comments open closes them, as its words say. The page's
    // own Back would leave the video behind them (the bedroom TV).
    if (key === 'back' && commentsOn()) { commentsToggle(); return; }
    if (key === 'backspace' && panel === 'typing' && typeTo === 'tv') {
      // Delete on the TV, and the same letter off the box here.
      const t = $('#type-text'), after = t.value.slice(0, -1);
      t.value = after;
      if (sendTyped({type: 'key', key}, after)) typed = after;
      return;
    }
    if (key === 'tab' && panel === 'typing') { $('#type-text').value = ''; typedFresh(); }
    send({type: 'key', key}, KEY_SAYS.has(key));
    if (key === 'back') { pollSoon(400, 1500); mediaAfterPress(true); }
  }
  for (const b of $$('[data-key]')) {
    const go = () => keyPress(b.dataset.key);
    if (b.hasAttribute('data-press')) onPress(b, go); else b.addEventListener('click', go);
  }
  // Home: the face goes home at once; the next read corrects it if the TV
  // did something else.
  function goHome() {
    const s = here();
    if (!send({type: 'home'})) return;
    homeSaid(s);
    if (s.status?.ambient) saverSaid(false, s);
    s.opening = null; s.media = null; shown = '';
    paintStatus();
    pollSoon(300, 1500);
  }
  // Two quick presses on Home are Back (Chris, 2026-12-04: "if I double
  // press the home button it goes back"). So one press waits HOME_TWICE_MS
  // for a second before it goes Home: a Home sent at once could not be
  // taken back, because Home closes the app on the TV.
  const HOME_TWICE_MS = 300;
  let homeWait = 0;
  function homeTap() {
    if (homeWait) { clearTimeout(homeWait); homeWait = 0; keyPress('back'); return; }
    homeWait = setTimeout(() => { homeWait = 0; goHome(); }, HOME_TWICE_MS);
  }
  for (const b of $$('[data-home]')) onPress(b, homeTap);
  // Back says where it goes (Chris, 2026-10-26: "back button is confusing
  // and is hard to expect what it will go back to"). A small tag over the
  // arrow names the place: "Recommended", "TV home". With the comments open
  // the arrow is a cross, and no tag. The page behind comes from the TV
  // (`back` in its status, homectl/tvos.py). A TV that does not say gets
  // a plain "Back": the key never names a place it cannot be sure of.
  function paintBack() {
    const x = here().status, b = x && x.back;
    let to = '', name = 'Back';
    if (commentsOn()) { to = 'Close'; name = 'Close'; }
    else if (b && b.to && appOpen() && ['browse', 'tube', 'feed', 'music'].includes(face)) { to = 'Back to'; name = String(b.to); }
    const n = $('#back-name'), k = $('#back-key');
    if (n.textContent !== name) n.textContent = name;
    k.classList.toggle('says', to === 'Back to');
    setIcon($('#back-icon'), to === 'Close' ? 'x' : 'back');
    k.setAttribute('aria-label', to === 'Close' ? 'Close the comments' : to ? to + ' ' + name : name);
  }
  // The pad over another face (YouTube, a feed, the music): its Pointer key
  // opens it, and its X puts it away.
  for (const b of $$('[data-pad-open]')) b.addEventListener('click', () => { shown = 'pad'; paintFace(); paintNow(); });
  $('#pad-close').addEventListener('click', () => { shown = ''; paintFace(); paintNow(); });
  // The whole player, from the small one, until Done.
  $('#player-open').addEventListener('click', () => { under = shown === 'pad' ? 'pad' : ''; shown = 'player'; paintFace(); paintNow(); });
  $('#player-done').addEventListener('click', () => { shown = under; paintFace(); paintNow(); });

  // -------------------------------------------------------------- the volume
  // One key on the bar. Touching it opens a slider over it at once, and the
  // same touch slides it: finger down on the key, slide up, lift. A slide
  // moves the level by how far the finger travels, the way Control Center's
  // does, so a thumb that lands high never jumps the TV to full.
  //
  // Where the room gives its volume a number (`volume_level`) the slider
  // shows it and sets it. Only the newest level is ever on its way: while
  // one send is in the air a newer level replaces the one waiting, so the TV
  // ends where the thumb stopped and never works through the ones between.
  // Where the room has only the keys, the slide presses them: one press for
  // every 14 px of travel.
  //
  // The track is not even. A room is listened to between 0 and 30, so those
  // levels get almost three quarters of the track (4.4 px a level), and the
  // loud end that is hardly used gets what is left. Plus and minus on the
  // slider move one level a press.
  const volKey = $('#vol-key'), volPop = $('#vol-pop'), volTrack = $('#vol-track'), volVeil = $('#vol-veil');
  const VOL_TRAVEL = 184;       // px of travel for the whole range: the track's height
  const VOL_SLACK = 6;          // px a finger may wander before it is a slide
  const VOL_STEP_PX = 14;       // px for one key press, where there is no number
  const VOL_NUDGE = 2;          // one press of the phone's own volume button
  const VOL_FRESH_MS = 10000;   // a level older than this is asked again before it is changed
  const VOL_WAIT_MS = 1200;     // the longest a slide waits for that answer
  const VOL_LINGER_MS = 2600;   // how long the slider stays up after the last touch
  // Where a level sits on the track: [level out of 100, share of the track from the bottom].
  const VOL_CURVE = [[0, 0], [30, .72], [50, .86], [100, 1]];
  // Read the curve one way or the other: 0 is the level, 1 is the share.
  function volAlong(x, from, to) {
    const last = VOL_CURVE.length - 1;
    x = Math.max(VOL_CURVE[0][from], Math.min(VOL_CURVE[last][from], x));
    for (let i = 1; i <= last; i++) {
      const a = VOL_CURVE[i - 1], b = VOL_CURVE[i];
      if (x <= b[from]) return a[to] + (x - a[from]) / (b[from] - a[from]) * (b[to] - a[to]);
    }
    return VOL_CURVE[last][to];
  }
  const volShare = (level, max) => volAlong(level / max * 100, 0, 1);
  const volLevelAt = (share, max) => volAlong(share, 1, 0) / 100 * max;
  const volUi = {open: false, touch: null, timer: 0, held: 0};
  // Every level clicks. In the iPhone app the phone buzzes. A web page
  // cannot buzz while a finger slides (a buzz needs a tap of its own), so
  // the website plays a short click, the way a picker wheel does. It rises
  // a little with the level. The phone's silent switch mutes it, and it
  // plays over music without stopping it.
  //
  // iOS starts sound only from a finger that lifts, never from one that
  // goes down. So the sound is started on the first tap anywhere on the
  // page, and a slide after that clicks from its first level.
  const VOL_CLICK_GAP_MS = 24;  // a fast slide clicks at most this often
  const volClick = {ctx: null, buf: null, at: 0};
  function volSound() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    if (!volClick.ctx) {
      try { volClick.ctx = new AC({latencyHint: 'interactive'}); } catch { return null; }
      // 14 ms of a 1.9 kHz tone that dies away fast: a tick, not a beep.
      const c = volClick.ctx, n = Math.round(c.sampleRate * .014);
      volClick.buf = c.createBuffer(1, n, c.sampleRate);
      const d = volClick.buf.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = Math.sin(2 * Math.PI * 1900 * i / c.sampleRate) * (1 - i / n) ** 3;
    }
    if (volClick.ctx.state !== 'running') volClick.ctx.resume().catch(() => { /* not from a tap: the next tap starts it */ });
    return volClick.ctx;
  }
  function volTick(share = .5) {
    if (APP) { haptic(); return; }
    const c = volSound(), now = performance.now();
    if (!c || c.state !== 'running' || now - volClick.at < VOL_CLICK_GAP_MS) return;
    volClick.at = now;
    const src = c.createBufferSource(), gain = c.createGain();
    src.buffer = volClick.buf;
    src.playbackRate.value = .85 + .4 * Math.max(0, Math.min(1, share));
    gain.gain.value = .32;
    src.connect(gain).connect(c.destination);
    src.start();
  }
  if (!APP) {
    for (const t of ['pointerup', 'touchend', 'click', 'keydown']) addEventListener(t, volSound, {capture: true, passive: true});
    document.addEventListener('visibilitychange', () => { if (!document.hidden && volClick.ctx) volSound(); });
  }
  const volOf = r => st[r.key].vol || (st[r.key].vol = {level: null, max: 100, at: 0, muted: null,
    setAt: 0, want: null, flying: false, reading: null, unsure: false, was: null, doubt: 0});
  const vol = () => volOf(room);
  const volHasLevel = () => features().has('volume_level');
  const volSure = v => !v.unsure && v.level != null && Date.now() - v.at < VOL_FRESH_MS;
  // The phone changed the level a moment ago, so what the room last read is older than what the phone shows.
  const volMoving = v => v.unsure || v.flying || v.want != null || Date.now() - v.setAt < 2500;

  function volPaint() {
    const v = vol(), numbered = volHasLevel(), t = volUi.touch;
    volPop.classList.toggle('steps', !numbered);
    // With no number the fill is a thumb in the middle that follows the finger.
    const share = numbered ? (v.level == null ? 0 : volShare(v.level, v.max))
      : Math.max(.06, Math.min(1, .5 + (t ? t.steps : 0) * .04));
    $('#vol-fill').style.transform = `scaleY(${share.toFixed(3)})`;
    $('#vol-num').textContent = numbered && v.level != null ? String(v.level) : '';
    volTrack.setAttribute('aria-valuemax', String(v.max));
    volTrack.setAttribute('aria-valuenow', String(v.level ?? 0));
    const mute = $('#vol-mute');
    if (typeof v.muted === 'boolean') mute.setAttribute('aria-pressed', String(v.muted)); else mute.removeAttribute('aria-pressed');
  }
  function volAdopt(r, got, at = Date.now()) {
    const v = volOf(r);
    Object.assign(v, {level: got.level, max: got.max || 100, at});
    if (typeof got.muted === 'boolean') v.muted = got.muted;
    if (r === room && volUi.open) volPaint();
  }
  // A level the room reported with its status. One the phone set a moment
  // ago is newer than what the room last read, so it is not replaced.
  function volHear(r, got) {
    if (!got || typeof got.level !== 'number') return;
    const v = volOf(r), at = Date.now() - (Number(got.age) || 0) * 1000;
    if (volMoving(v) || (r === room && volUi.touch) || at <= v.at) return;
    volAdopt(r, got, at);
  }
  // Ask the room for its volume now.
  function volRead(r = room) {
    const v = volOf(r);
    if (v.reading) return v.reading;
    let heard = null;
    v.reading = call(r.api + '/volume', undefined, {timeout: 4000})
      .then(got => { if (got && typeof got.level === 'number') heard = got; })
      .catch(() => { /* the slider goes on with the last level known */ })
      .finally(() => {
        v.reading = null;
        if (v.unsure) volConfirm(r, heard);
        else if (heard && !volMoving(v) && !(r === room && volUi.touch)) volAdopt(r, heard);
        if (r === room) volHeld();
      });
    return v.reading;
  }
  // The level is old: somebody may have turned the TV up by hand since. The
  // phone shows the slide at once on the old number, asks for the true one,
  // and holds its sends until the answer (or VOL_WAIT_MS, whichever is
  // first). A slide sent on a wrong number would make the TV jump.
  function volDoubt(r = room) {
    const v = volOf(r);
    if (v.unsure) return;
    const mine = ++v.doubt;
    Object.assign(v, {unsure: true, was: v.level});
    volRead(r);
    setTimeout(() => { if (v.unsure && v.doubt === mine) volConfirm(r, null); }, VOL_WAIT_MS);
  }
  // The true number arrived (or the wait ran out): what the thumb did on the
  // old number is done again on the true one, and the sends go.
  function volConfirm(r, heard) {
    const v = volOf(r), t = r === room ? volUi.touch : null;
    if (!v.unsure) return;
    v.unsure = false;
    const moved = v.was != null && v.level != null ? v.level - v.was : 0;
    if (heard) {
      v.max = heard.max || 100;
      if (typeof heard.muted === 'boolean') v.muted = heard.muted;
      if (t && t.numbered) t.base = t.base == null ? heard.level : t.base + heard.level - (v.was ?? heard.level);
      v.level = Math.max(0, Math.min(v.max, heard.level + moved));
      v.at = Date.now();
      if (moved) Object.assign(v, {want: v.level, setAt: Date.now()});
    }
    if (t && t.numbered && t.moved) volSlide(t);
    if (v.want != null) volPump(r);
    if (r === room && volUi.open) volPaint();
  }
  // Presses of the phone's own buttons that came before the room had said
  // any number at all.
  function volHeld() {
    if (!volUi.held) return;
    const by = volUi.held, v = vol();
    volUi.held = 0;
    if (v.level != null) volTarget(v.level + by);
    // The room never said a number: the presses go as keys after all.
    else for (let i = 0; i < Math.min(8, Math.ceil(Math.abs(by) / VOL_NUDGE)); i++) send({type: 'key', key: by > 0 ? 'volume_up' : 'volume_down'});
  }
  // The level the TV should be at. The phone shows it at once, and the send
  // carries the newest one only.
  function volTarget(level) {
    const v = vol();
    level = Math.max(0, Math.min(v.max, Math.round(level)));
    if (level === v.level) return;
    if (v.level != null) volTick(volShare(level, v.max));
    Object.assign(v, {level, want: level, at: Date.now(), setAt: Date.now()});
    volPaint();
    if (!v.unsure) volPump(room);
  }
  async function volPump(r) {
    const v = volOf(r);
    if (v.flying || v.want == null) return;
    const level = v.want;
    v.want = null; v.flying = true;
    try {
      const out = await call(r.api + '/actions', {actions: [{type: 'volume', level}]}, {timeout: 8000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take the volume.'));
    } catch (e) {
      // What the phone shows may be wrong now: ask the room what is true.
      Object.assign(v, {want: null, setAt: 0, at: 0});
      say(e.message, true);
      volRead(r);
    } finally { v.flying = false; if (v.want != null && !v.unsure) volPump(r); }
  }
  // A slide, as a level: the place on the track of the level the finger
  // landed on, plus the travel since.
  function volSlide(t) {
    const max = vol().max;
    if (t.base != null) volTarget(volLevelAt(volShare(t.base, max) + t.dy / VOL_TRAVEL, max));
  }
  // A slide, as key presses, for a room with no number.
  function volSteps(t) {
    const n = Math.trunc(t.dy / VOL_STEP_PX);
    for (; t.steps < n; t.steps++) { volTick(); send({type: 'key', key: 'volume_up'}); }
    for (; t.steps > n; t.steps--) { volTick(); send({type: 'key', key: 'volume_down'}); }
    volPaint();
  }

  // The slider should open on the right number with no wait, so the level is
  // read when the room first says it has one, and again when it is a minute
  // old. Not while the bedroom TV is off: it has no sound to set.
  function volWarm(r) {
    const s = st[r.key], v = volOf(r);
    if (r !== room || document.hidden || !s.status || !(s.status.features || []).includes('volume_level')) return;
    if (volMoving(v) || volUi.touch || tvOff()) return;
    if (v.level == null || Date.now() - v.at > 60000) volRead(r);
  }
  function volOpen() {
    clearTimeout(volUi.timer);
    if (volUi.open) return;
    volUi.open = true;
    // Over the key, kept on the screen. The slider is 68 px wide.
    const k = volKey.getBoundingClientRect();
    volPop.style.left = Math.round(Math.max(8, Math.min(innerWidth - 76, k.left + k.width / 2 - 34))) + 'px';
    volPop.style.bottom = Math.round(innerHeight - k.top + 10) + 'px';
    volPop.hidden = false;
    // The rest of the page goes out of focus behind the slider.
    volVeil.hidden = false;
    play(volVeil, [{opacity: 0}, {opacity: 1}], {duration: 160});
    volKey.setAttribute('aria-expanded', 'true');
    volPaint();
    // In at once: it takes the finger from its first frame, and 110 ms of
    // fade is over before a thumb has moved.
    play(volPop, [{opacity: 0, transform: 'translateY(10px) scale(.94)'}, {opacity: 1, transform: 'none'}], {duration: 110});
    if (volHasLevel() && !volSure(vol())) volRead();     // the number shown is put right if it is old
  }
  function volClose() {
    clearTimeout(volUi.timer);
    if (!volUi.open) return;
    volUi.open = false; volUi.touch = null;
    volPop.classList.remove('dragging');
    volKey.setAttribute('aria-expanded', 'false');
    // It stays faded out until it is hidden (or opened again, which cancels this).
    const gone = () => { if (!volUi.open) volPop.hidden = volVeil.hidden = true; };
    play(volVeil, [{opacity: 1}, {opacity: 0}], {duration: 160, fill: 'forwards'});
    const out = play(volPop, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'translateY(8px) scale(.96)'}], {duration: 120, fill: 'forwards'});
    if (out && out.finished) out.finished.then(gone, gone); else gone();
  }
  const volLinger = () => {
    clearTimeout(volUi.timer);
    volUi.timer = setTimeout(() => { if (volUi.touch) volLinger(); else volClose(); }, VOL_LINGER_MS);
  };

  function volDown(e, onKey) {
    if (e.button !== 0 || volUi.touch) return;
    const wasOpen = volUi.open;
    volOpen();
    const v = vol();
    const t = volUi.touch = {id: e.pointerId, y0: e.clientY, dy: 0, moved: false, onKey, wasOpen,
      numbered: volHasLevel(), base: null, steps: 0};
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* an old browser */ }
    if (!t.numbered) return;
    if (!volSure(v)) volDoubt();
    // No level at all yet (the page has only just opened): the answer to
    // the read fills it in (volConfirm).
    t.base = v.level;
  }
  function volMove(e) {
    const t = volUi.touch;
    if (!t || e.pointerId !== t.id) return;
    if (!t.moved) {
      const far = t.y0 - e.clientY;
      if (Math.abs(far) < VOL_SLACK) return;
      // The slide starts where the slack ends, so the level does not jump
      // by the slack and no travel after it is lost.
      t.moved = true; t.y0 -= Math.sign(far) * VOL_SLACK;
      volPop.classList.add('dragging');
    }
    t.dy = t.y0 - e.clientY;
    if (t.numbered) volSlide(t); else volSteps(t);
  }
  function volUp(e) {
    const t = volUi.touch;
    if (!t || e.pointerId !== t.id) return;
    volUi.touch = null;
    volPop.classList.remove('dragging');
    // A tap on the key with the slider already up puts it away.
    if (t.onKey && !t.moved && t.wasOpen) { volClose(); return; }
    if (!t.numbered) volPaint();
    volLinger();
  }
  // One step, from the phone's own volume buttons or the keyboard. False
  // when this room has no number, and the press goes as a key instead.
  function volBump(by) {
    if (!volHasLevel()) return false;
    const v = vol();
    volOpen(); volLinger();
    if (v.level == null) { volUi.held += by; volRead(); return true; }
    if (!volSure(v)) volDoubt();
    volTarget(v.level + by);
    return true;
  }
  // Plus and minus: one level, or one press of the key where the room has no number.
  function volNudge(by) {
    volLinger();
    if (!volBump(by)) send({type: 'key', key: by > 0 ? 'volume_up' : 'volume_down'});
  }
  onPress($('#vol-more'), () => volNudge(1), true);
  onPress($('#vol-less'), () => volNudge(-1), true);
  tapsOnDown.add(volKey);
  if (BUZZ) arm(volKey);
  volKey.addEventListener('pointerdown', e => { haptic(); volDown(e, true); });
  volPop.addEventListener('pointerdown', e => { if (!e.target.closest('#vol-mute, .vol-step')) volDown(e, false); });
  for (const n of [volKey, volPop]) {
    n.addEventListener('pointermove', volMove);
    for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) n.addEventListener(t, volUp);
    n.addEventListener('contextmenu', e => e.preventDefault());
  }
  // A keyboard or VoiceOver press arrives as a click with no pointer.
  volKey.addEventListener('click', e => {
    if (e.detail !== 0) return;
    if (volUi.open) { volClose(); return; }
    volOpen(); volLinger(); volTrack.focus();
  });
  volTrack.addEventListener('keydown', e => {
    if (e.key === 'Escape') { volClose(); volKey.focus(); return; }
    const by = {ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 5, PageDown: -5}[e.key];
    if (!by) return;
    e.preventDefault();
    if (!volBump(by * VOL_NUDGE)) send({type: 'key', key: by > 0 ? 'volume_up' : 'volume_down'});
  });
  $('#vol-mute').addEventListener('click', () => {
    keyPress('mute');
    const v = vol();
    if (typeof v.muted === 'boolean') { v.muted = !v.muted; volPaint(); }
    volLinger();
  });
  document.addEventListener('pointerdown', e => {
    if (volUi.open && !e.target.closest('#vol-pop, #vol-key')) volClose();
  }, true);

  // ---------------------------------------------------------------- the pad
  const padEl = $('#pad'), mark = $('#touch-mark'), word = $('#pad-word');
  function setPad(next, animate = false) {
    const was = pad;
    pad = ['arrows', 'picture'].includes(next) ? next : 'pointer';
    store.set('pad', pad);
    for (const b of $$('[data-pad]')) b.setAttribute('aria-pressed', String(b.dataset.pad === pad));
    $('#dpad').hidden = pad !== 'arrows';
    $('#shot').hidden = pad !== 'picture';
    $('#pad-hint').hidden = pad !== 'pointer';
    padEl.classList.toggle('picture-mode', pad === 'picture');
    padEl.setAttribute('aria-label', pad === 'arrows' ? 'Arrow keys' : pad === 'picture' ? 'A picture of the TV. Tap where you want to click.'
      : 'Touchpad: slide to move the TV pointer, tap to click, two fingers to scroll');
    if (pad === 'picture' && was !== 'picture') takeShot();
    // The ring of arrows grows in from the middle of the pad; the help text
    // fades back in its place.
    if (animate && was !== pad) play(pad === 'arrows' ? $('#dpad') : pad === 'picture' ? $('#shot') : $('#pad-hint'),
      [{opacity: 0, transform: 'scale(.94)'}, {opacity: 1, transform: 'none'}], {duration: 260});
  }
  for (const b of $$('[data-pad]')) b.addEventListener('click', () => setPad(b.dataset.pad, true));

  // Pointer: slide to move, tap to click, two fingers to scroll, hold to
  // right click where the room has one.
  const fingers = new Map();
  let started = 0, last = null, several = false, holdTimer = 0, held = false, movedAt = 0, padBox = null;
  let early = false;   // the touch began while the pad was still coming up by itself
  // A tap is not a slide. A finger rolls a few pixels as it lands and as it
  // lifts, and each pixel went to the TV as a move, so the pointer had left
  // what he aimed at by the time the click landed (Chris, 2026-10-04: "it
  // selects the wrong thing"). The pointer now stays put until the finger is
  // SLOP pixels from where it landed. A touch that never gets that far is a
  // tap, however much it trembled on the way: the old rule added up the
  // tremble, and a tap that trembled 10 pixels was dropped.
  const SLOP = 8;
  // A tap may last this long. 500 until 2026-12-06, and a slow thumb's tap
  // was dropped. Where the TV takes a right click, a hold of 550 ms is that.
  const TAP_MS = 700;
  let landed = null, sliding = false;
  // A few words under the pad that outlast the finger: what a click hit, or
  // why a tap sent nothing.
  let padSaidUntil = 0;
  function padSay(text) {
    word.textContent = text;
    padSaidUntil = Date.now() + 1800;
    setTimeout(() => { if (Date.now() >= padSaidUntil && !fingers.size) word.textContent = ''; }, 1850);
  }
  const centre = () => {
    const p = [...fingers.values()];
    return {x: p.reduce((n, q) => n + q.x, 0) / p.length, y: p.reduce((n, q) => n + q.y, 0) / p.length};
  };
  // The glow under the finger moves by transform only, so it never relays
  // out the pad; remote.css fades it in and out. The pad's place is read
  // once per touch, not on every move.
  const showMark = at => {
    const r = padBox || (padBox = padEl.getBoundingClientRect());
    mark.style.transform = `translate(${at.x - r.left}px, ${at.y - r.top}px)`;
    mark.classList.add('on');
  };
  function endTouches() {
    fingers.clear(); clearTimeout(holdTimer); mark.classList.remove('on'); last = null; padBox = null;
  }
  padEl.addEventListener('pointerdown', e => {
    if (pad !== 'pointer' || e.target.closest('button,.wheel')) return;
    e.preventDefault();
    padEl.setPointerCapture?.(e.pointerId);
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    if (fingers.size === 1) {
      padBox = padEl.getBoundingClientRect();
      started = Date.now(); several = false; held = false; movedAt = 0;
      landed = {x: e.clientX, y: e.clientY}; sliding = false;
      early = browseFace.classList.contains('settling');
      clearTimeout(holdTimer);
      if (features().has('right_click')) holdTimer = setTimeout(() => {
        if (!early && !sliding && fingers.size === 1) { held = true; haptic('strong'); send({type: 'click', button: 'right'}); word.textContent = 'Right click'; }
      }, 550);
      // The TV's pointer fades 2.5 s after its last move, and a tap clicked
      // a spot he could not see: Click was pressed 3 to 15 times in a row on
      // Netflix and Prime Video with the page the same (the record of
      // presses, Nov to Dec 2026). A move of nothing shows the pointer where
      // it is, as the finger lands and before the click.
      if (here().status) send({type: 'move', dx: 0, dy: 0});
    } else { several = true; clearTimeout(holdTimer); }
    last = centre(); showMark(last);
  });
  padEl.addEventListener('pointermove', e => {
    if (!fingers.has(e.pointerId)) return;
    e.preventDefault();
    fingers.set(e.pointerId, {x: e.clientX, y: e.clientY});
    const next = centre(), dx = next.x - last.x, dy = next.y - last.y;
    showMark(next);
    if (fingers.size > 1) send({type: 'scroll', dx: -dx * 2, dy: -dy * 2});
    else if (!sliding && landed && Math.hypot(next.x - landed.x, next.y - landed.y) < SLOP) { /* still a tap */ }
    else if (dx || dy) {
      sliding = true;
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
    const tap = !cancel && !several && !held && !sliding;
    if (tap && !early && Date.now() - started < TAP_MS) { haptic(); send({type: 'click', button: 'left'}); pollSoon(600); mediaAfterPress(); }
    // A tap that sent no click says so. It used to do nothing, with no sign.
    else if (tap) padSay(early ? 'Too soon. Tap again.' : 'Held too long for a tap.');
    mark.classList.remove('on'); last = null; padBox = null;
    setTimeout(() => { if (!fingers.size && Date.now() > padSaidUntil) word.textContent = ''; }, 900);
  };
  padEl.addEventListener('pointerup', e => lift(e));
  padEl.addEventListener('pointercancel', e => lift(e, true));
  padEl.addEventListener('lostpointercapture', e => lift(e, true));
  padEl.addEventListener('contextmenu', e => e.preventDefault());

  // Arrows: a ring of keys. Hold a direction to keep moving.
  for (const b of $$('[data-arrow]')) {
    const key = b.dataset.arrow;
    onPress(b, () => { send({type: 'key', key}); if (key === 'enter') mediaAfterPress(); }, key !== 'enter');
  }

  // A laptop's keyboard is a remote too: the arrows, Enter for OK, Escape
  // or Delete for Back, and Space for play and pause. Only while the TV
  // remote is on screen, and never while something with keys of its own
  // has the focus: a text box, a slider, a sheet, the room menu. A button
  // reached with Tab keeps Enter and Space; one clicked with the mouse does
  // not. On the screensaver, left and right step the themes, and no key
  // wakes the TV.
  const BOARD = {ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right',
    Enter: 'enter', Escape: 'back', Backspace: 'back', ' ': 'play'};
  let boardAt = 0;
  document.addEventListener('keydown', e => {
    const key = BOARD[e.key], t = e.target, arrow = key && e.key.startsWith('Arrow');
    if (!key || e.metaKey || e.ctrlKey || e.altKey || e.defaultPrevented) return;
    if (!tvOpen() || face === 'off' || $('dialog[open]')) return;
    if (t.closest?.('input, textarea, select, [role="slider"], [contenteditable]')) return;
    if (!arrow && t.matches?.('button:focus-visible, a:focus-visible')) return;
    e.preventDefault();
    // A clicked button would take Space again when the key comes up.
    if (t.matches?.('button, a')) t.blur();
    // A held arrow repeats as fast as a held button on the phone, no faster.
    if (e.repeat && (!arrow || e.timeStamp - boardAt < 140)) return;
    boardAt = e.timeStamp;
    if (face === 'screensaver') {
      if (key === 'left' || key === 'right') themeStep(key === 'left' ? -1 : 1);
      else if (arrow) send({type: 'key', key});
      return;
    }
    if (key === 'play') { if (here().media) mediaPress('toggle'); return; }
    if (key === 'back') { keyPress('back'); return; }
    send({type: 'key', key});
    if (key === 'enter') mediaAfterPress();
  });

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

  // Picture: one still of the TV (never a stream: a screen capture made the
  // bedroom TV lag once). Tap on it and the TV clicks there; slide on it to
  // scroll the page. A new still comes a moment after each tap or slide, or
  // from the refresh key. A playing film shows black in it, so it is for
  // menus, like a profile picker.
  const shotBox = $('#shot'), shotImg = $('#shot-img'), shotFrame = $('#shot-frame'), shotTap = $('#shot-tap');
  const browseFace = $('.face-browse');
  let shotUrl = '', shotBusy = false, shotAgain = false, shotTimer = 0;
  async function takeShot() {
    if (pad !== 'picture' || !tvOpen() || document.hidden || !features().has('picture') || browseFace.hidden) return;
    if (shotBusy) { shotAgain = true; return; }
    shotBusy = true; shotBox.classList.add('loading');
    const r = room;
    try {
      const res = await fetch(r.api + '/shot', {credentials: 'same-origin', cache: 'no-store',
        headers: TOKEN ? {Authorization: 'Bearer ' + TOKEN} : {}, signal: AbortSignal.timeout(12000)});
      if (!res.ok) {
        let why = '';
        try { why = (await res.json()).error || ''; } catch { /* not JSON */ }
        throw new Error(why || 'No picture came back. Try again.');
      }
      const url = URL.createObjectURL(await res.blob());
      if (r !== room) { URL.revokeObjectURL(url); return; }
      // Swap only once the new one is decoded, so the old one never blinks.
      // A page in the background may never decode, so it waits 800 ms at most.
      const img = new Image();
      img.src = url;
      await Promise.race([img.decode().catch(() => {}), new Promise(res => setTimeout(res, 800))]);
      shotImg.src = url;
      if (shotUrl) URL.revokeObjectURL(shotUrl);
      shotUrl = url;
      $('#shot-word').textContent = 'Tap to click · slide to scroll';
    } catch (e) {
      $('#shot-word').textContent = e.name === 'TimeoutError' ? 'The TV took too long. Try again.' : e.message;
    } finally {
      shotBusy = false; shotBox.classList.remove('loading');
      if (shotAgain) { shotAgain = false; takeShot(); }
    }
  }
  const shotSoon = (ms = 450) => { clearTimeout(shotTimer); shotTimer = setTimeout(takeShot, ms); };
  $('#shot-refresh').addEventListener('click', () => takeShot());
  {
    let id = null, x0 = 0, y0 = 0, yLast = 0, slid = false;
    shotFrame.addEventListener('pointerdown', e => {
      if (id !== null || !shotImg.naturalWidth) return;
      id = e.pointerId; x0 = e.clientX; y0 = yLast = e.clientY; slid = false;
      shotFrame.setPointerCapture?.(id);
    });
    shotFrame.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      if (!slid && Math.hypot(e.clientX - x0, e.clientY - y0) < 12) return;
      slid = true;
      const dy = e.clientY - yLast;
      yLast = e.clientY;
      if (dy) send({type: 'scroll', dx: 0, dy: -dy * 4});
    });
    shotFrame.addEventListener('pointerup', e => {
      if (e.pointerId !== id) return;
      id = null;
      if (slid) { shotSoon(500); return; }
      // Where the tap fell on the picture itself, as a share of the screen.
      const r = shotImg.getBoundingClientRect();
      const k = Math.min(r.width / shotImg.naturalWidth, r.height / shotImg.naturalHeight);
      const w = shotImg.naturalWidth * k, h = shotImg.naturalHeight * k;
      const fx = (e.clientX - (r.left + (r.width - w) / 2)) / w, fy = (e.clientY - (r.top + (r.height - h) / 2)) / h;
      if (!(fx >= 0 && fx <= 1 && fy >= 0 && fy <= 1)) return;
      haptic();
      const f = shotFrame.getBoundingClientRect();
      shotTap.style.left = (e.clientX - f.left) + 'px';
      shotTap.style.top = (e.clientY - f.top) + 'px';
      play(shotTap, [{opacity: 1, transform: 'scale(.4)'}, {opacity: 0, transform: 'scale(1.5)'}], {duration: 460, easing: 'ease-out'});
      send({type: 'click', x: Math.round(fx * 1e4) / 1e4, y: Math.round(fy * 1e4) / 1e4});
      shotSoon(450); pollSoon(700); mediaAfterPress();
    });
    shotFrame.addEventListener('pointercancel', e => { if (e.pointerId === id) id = null; });
  }

  // ---------------------------------------------------------- Browse face
  // The pad, Type, and a search inside the app when it has a search page.
  // An app that opens, opens at the site's own speed: another app, the same
  // one opened again, or the TV back from Home. The lit key goes dark then.
  let speedFor = '';
  function speedOff() { $('#feed-speed').setAttribute('aria-pressed', 'false'); }
  function paintBrowse() {
    const x = here().status, a = x && BY_ID[here().opening?.app || x.app];
    const b = $('#app-search');
    const search = Boolean(a && a.search && features().has('search'));
    appear(b, search);
    if (search) b.setAttribute('aria-label', 'Search ' + a.name);
  }
  // ------------------------------------------------------------ the feed
  // TikTok and Reels: one card. A swipe up is the next video, a swipe down
  // the one before, and a tap plays or pauses (the log, 2026-10-04 to
  // 10-25: Down 288 presses). Up and Down go as the TV's own keys, so with
  // the comments open they scroll the comments (send). Like, Comments and
  // Save sit down its side, and 2x under it where the TV can play at 2x.
  function paintFeed() {
    const x = here().status, a = x && BY_ID[here().opening?.app || x.app], f = features();
    const b = $('#feed-search'), search = Boolean(a && a.search && f.has('search'));
    appear(b, search);
    if (search) b.setAttribute('aria-label', 'Search ' + a.name);
    const on = a && f.has('feed_speed') ? room.key + ' ' + a.id : '';
    appear($('#feed-speed'), on);
    if (on !== speedFor) { speedFor = on; speedOff(); }
  }
  {
    const card = $('#feed-card'), say1 = $('#feed-word');
    let id = null, y0 = 0, x0 = 0, t0 = 0, wordTimer = 0;
    const tell = text => { say1.textContent = text; clearTimeout(wordTimer); wordTimer = setTimeout(() => { say1.textContent = ''; }, 1400); };
    const nudge = way => {
      card.classList.remove('next', 'prev'); void card.offsetWidth; card.classList.add(way);
      setTimeout(() => card.classList.remove(way), 360);
    };
    card.addEventListener('pointerdown', e => {
      if (e.button !== 0 || e.target.closest('button') || id !== null) return;
      id = e.pointerId; y0 = e.clientY; x0 = e.clientX; t0 = performance.now();
      card.setPointerCapture?.(id);
    });
    const end = (e, cancel) => {
      if (e.pointerId !== id) return;
      id = null;
      if (cancel) return;
      const dy = e.clientY - y0, dx = e.clientX - x0;
      if (Math.abs(dy) >= 36 && Math.abs(dy) > Math.abs(dx)) {
        // Up is the next video, the way the app itself scrolls.
        const next = dy < 0;
        haptic();
        send({type: 'key', key: next ? 'down' : 'up'});
        nudge(next ? 'next' : 'prev');
        tell(commentsOn() ? 'Comments' : next ? 'Next' : 'Back one');
      } else if (Math.abs(dy) < 10 && Math.abs(dx) < 10 && performance.now() - t0 < 500) {
        haptic();
        tell('Play / pause');
        tvAction({type: 'media', verb: 'toggle'}).catch(err => say(err.message, true));
      }
    };
    card.addEventListener('pointerup', e => end(e, false));
    card.addEventListener('pointercancel', e => end(e, true));
    card.addEventListener('keydown', e => {
      const way = {ArrowUp: 'up', ArrowDown: 'down'}[e.key];
      if (!way) return;
      e.preventDefault(); e.stopPropagation();
      send({type: 'key', key: way});
      nudge(way === 'down' ? 'next' : 'prev');
    });
  }
  // Like, Comments, Save and Pause on TikTok and Reels (tvos/media.js). They
  // act on the clip on screen, and Comments pressed again closes them. The
  // TV answers in the page's words: Liked, Comments open, Saved.
  for (const b of $$('[data-feed-do]')) b.addEventListener('click', async () => {
    const verb = b.dataset.feedDo;
    if (verb === 'comments') { commentsToggle(); return; }
    try {
      const out = await tvAction({type: 'media', verb});
      if (verb === 'speed') b.setAttribute('aria-pressed', String(/^2x/.test(out.message || '')));
      if (verb !== 'toggle' && out.message && !PLAIN.has(out.message)) say(out.message);
    } catch (e) { say(e.message, true); }
  });
  function searchInApp() {
    shown = 'apps'; paintFace(); paintNow();
    const s = $('#search');
    // The app first: the focus paints the search sheet, and with no app
    // named it drew YouTube's recent searches under "Search Netflix".
    const a = BY_ID[here().status?.app];
    if (a) { s.placeholder = 'Search ' + a.name; searchFor = a.id; }
    s.focus();
  }
  $('#app-search').addEventListener('click', searchInApp);
  $('#feed-search').addEventListener('click', searchInApp);
  $('#open-typing').addEventListener('click', () => show('typing'));

  // ------------------------------------------------- the video and the song
  // While an app is open the phone reads its video or song: soon after it
  // opens, then every four seconds while the TV tab is up. Between reads a
  // playing video's clock runs on the phone. A face never flips on one empty
  // read, because a player can sit between two videos for a moment.
  let mediaAsk = 0, mediaSoonTimer = 0, scrubbing = false;
  // True for a few seconds after a press that may start or leave a video.
  const looking = s => performance.now() < (s.lookUntil || 0);
  const clockOf = sec => {
    sec = Math.max(0, Math.round(sec));
    const h = Math.floor(sec / 3600), m = Math.floor(sec / 60) % 60, s = String(sec % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
  };
  // Where the video is now: the last read, plus the time since, if it plays.
  const mediaNow = () => {
    const s = here(), m = s.media;
    return !m ? 0 : m.paused ? m.at : Math.min(m.length || Infinity, m.at + (performance.now() - s.mediaAt) / 1000);
  };
  function setMedia(m, r = room) {
    const s = st[r.key];
    s.media = m || null; s.mediaAt = performance.now();
    fullWhenPlaying(r, s, s.media);
    if (r === room) { paintFace(); paintNow(); }
  }
  async function readMedia() {
    const r = room, s = here();
    if (document.hidden || !tvOpen() || !features().has('media')) return;
    if (!appOpen() || s.opening) { if (s.media && !s.opening) setMedia(null, r); return; }
    if (busy || flying || scrubbing) { if (looking(s)) readMediaSoon(400); return; }
    const ask = ++mediaAsk;
    try {
      const out = await call(r.api + '/actions', {actions: [{type: 'media', verb: 'status'}]}, {timeout: 9000});
      if (ask !== mediaAsk || r !== room || scrubbing) return;
      heardComments(out.comments, r);
      const had = Boolean(s.media);
      if (out.media) { s.mediaMiss = 0; setMedia(out.media, r); }
      // After Back, the first read with no video is believed: he asked to leave.
      else if (++s.mediaMiss >= (s.left && looking(s) ? 1 : 2) || !s.media) setMedia(null, r);
      // One empty read: look again soon, so leaving the player brings the
      // pointer back in about two seconds, not eight.
      else { s.mediaAt = performance.now(); readMediaSoon(1500); return; }
      // The TV has not followed the press yet (a page is loading, or going
      // back): look again in a second, until it has or the time is up.
      if (looking(s)) { if (Boolean(s.media) === had) readMediaSoon(1000); else s.lookUntil = 0; }
    } catch { /* the next read tries again */ }
  }
  function readMediaSoon(ms = 500) {
    clearTimeout(mediaSoonTimer);
    mediaSoonTimer = setTimeout(readMedia, ms);
  }
  // A click, OK or Back in an app may start a video or leave one, so the
  // phone looks a moment later instead of at the next four-second read, and
  // keeps looking every second for a few seconds: on the real TV a page takes
  // a moment to load or to go back, and one early look found nothing new,
  // which left the wrong buttons up for six seconds. `left` is a Back.
  const mediaAfterPress = (left = false) => {
    if (!appOpen()) return;
    const s = here();
    s.lookUntil = performance.now() + 5500; s.left = left;
    readMediaSoon(left ? 700 : 1200);
  };
  // A page title without the app's own name, which the header already says:
  // "All Her Fault - Peacock", "Prime Video: Elf".
  const showName = t => String(t || '').replace(/\s+[-|–—•]\s+(Peacock|Netflix|Hulu|HBO\s?Max|Disney\+|Prime Video|Apple\s?TV\+?|Paramount\+|Crunchyroll|Tubi)\s*$/i, '')
    .replace(/^Prime Video:\s+/i, '');
  // Which episode is on: "S3 E4", and its own name when it has one.
  const epCode = e => !e || e.number === null || e.number === undefined ? ''
    : e.season ? 'S' + e.season + ' E' + e.number : 'Episode ' + e.number;
  const epName = e => e && e.name && !/^episode \d+$/i.test(e.name) ? e.name : '';
  // Four times a second while a video plays, so it writes only what changed.
  const put = (node, text) => { if (node.textContent !== text) node.textContent = text; };
  function drawBar(at) {
    const m = here().media;
    if (!m) return;
    const len = m.length, music = m.kind === 'music';
    const fill = $(music ? '#song-fill' : '#np-fill');
    fill.style.transform = `scaleX(${len ? Math.min(1, at / len) : 0})`;
    put($(music ? '#song-at' : '#np-at'), clockOf(at));
    put($(music ? '#song-len' : '#np-len'), len ? clockOf(len) : 'Live');
    if (!music) {
      const scrub = $('#np-scrub');
      scrub.setAttribute('aria-valuemax', String(len));
      scrub.setAttribute('aria-valuenow', String(Math.round(at)));
      scrub.setAttribute('aria-valuetext', clockOf(at) + (len ? ' of ' + clockOf(len) : ''));
      // The small player: its line fills, and its small words say where.
      $('#pl-bar').style.transform = `scaleX(${len ? Math.min(1, at / len) : 0})`;
      const ad = m.ad ? 'Ad' + (Number.isFinite(m.ad_left) ? ' · ' + clockOf(m.ad_left) + ' left' : '') : '';
      put($('#pl-sub'), ad || [epCode(m.episode), m.paused ? 'Paused' : '', len ? clockOf(at) + ' of ' + clockOf(len) : 'Live'].filter(Boolean).join(' · '));
    }
  }
  const playIcon = (b, paused) => {
    b.setAttribute('aria-label', paused ? 'Play' : 'Pause');
    const use = b.querySelector('use');
    setIcon(use, paused ? 'play' : 'pause');
  };
  // The Movie look (homectl/movielook.py), in both rooms (the living room
  // since 2026-12-18): offered once any video (not a feed of clips) has
  // played 30 s after dark. It was films only, 90 s in, and Chris wants the
  // lights offered "more often than not when it's needed" (2026-12-18). An
  // offer, never by itself (2026-10-25). Not now holds for that video.
  // Function declarations, so their state is there before this line runs.
  const MOVIE_PATH = {bedroom: '/tvos/api/movie-look', living: '/living-movie-look'};
  function movieOffer(m) {
    const MOVIE_AFTER_S = 30;
    const r = room, x = st[r.key].status, s = movieOffer;
    const key = r.key + '|' + (x?.app || '') + '|' + (m.title || x?.title || '');
    if (key !== s.key) { s.key = key; s.since = 0; }
    const film = m.kind !== 'music' && !isFeed(BY_ID[x?.app]);
    const playing = film && !m.paused && !m.ad;
    if (playing && !s.since) s.since = Date.now();
    const show = Boolean(MOVIE_PATH[r.key]) && playing && s.since && Date.now() - s.since >= MOVIE_AFTER_S * 1000
      && s.answered !== key && !x?.movie_look?.on && !/movie/.test(st[r.key].scene || '') && afterDark();
    appear($('#movie-offer'), show, 'rise');
  }
  // Sunrise and sunset in West LA today (the sunrise equation, to a minute
  // or two), so "after dark" moves with the year.
  function afterDark(now = Date.now()) {
    const rad = Math.PI / 180, lat = 34.05, lon = -118.44;
    // The day whose solar noon is nearest: the day it is here, not in London.
    const n = Math.floor(now / 864e5 + 2440587.5 - 2451545 + 0.5 + lon / 360);
    const j = n - lon / 360, M = (357.5291 + 0.98560028 * j) % 360;
    const C = 1.9148 * Math.sin(M * rad) + 0.02 * Math.sin(2 * M * rad) + 0.0003 * Math.sin(3 * M * rad);
    const L = (M + C + 282.9372) % 360;
    const noon = 2451545 + j + 0.0053 * Math.sin(M * rad) - 0.0069 * Math.sin(2 * L * rad);
    const dec = Math.asin(Math.sin(L * rad) * Math.sin(23.4397 * rad));
    const w = Math.acos((Math.sin(-0.833 * rad) - Math.sin(lat * rad) * Math.sin(dec)) / (Math.cos(lat * rad) * Math.cos(dec))) / rad;
    const ms = jd => (jd - 2440587.5) * 864e5;
    return now >= ms(noon + w / 360) || now < ms(noon - w / 360);
  }
  $('#movie-offer').addEventListener('click', async event => {
    const b = event.target.closest('[data-movie]');
    if (!b) return;
    const yes = b.dataset.movie === 'yes', r = room;
    movieOffer.answered = movieOffer.key;
    appear($('#movie-offer'), false);
    paintOffers();
    try {
      const out = await call(MOVIE_PATH[r.key], {answer: yes ? 'yes' : 'no'}, {timeout: 20000});
      if (out.ok === false) throw new Error(failed(out, 'The lights did not change.'));
      if (yes) { say('Movie look'); st[r.key].scene = r.key === 'living' ? 'living_room_movie' : 'movie'; }
    } catch (e) { say(e.message, true); }
  });
  function paintMedia() {
    const m = here().media;
    if (!m) return;
    if (m.kind === 'music') {
      setText($('#song-title'), m.title || 'Music');
      setText($('#song-artist'), m.artist || '');
      $('#song-bar').classList.toggle('on', Boolean(m.length));
      playIcon($('#song-play'), m.paused);
      $('[data-media-press="previous"]').disabled = m.previous === false;
      $('[data-media-press="next"]').disabled = !m.next;
      const like = $('#song-like'), shuffle = $('#song-shuffle');
      appear(like, m.liked !== null && m.liked !== undefined);
      like.setAttribute('aria-pressed', String(Boolean(m.liked)));
      appear(shuffle, m.shuffle !== null && m.shuffle !== undefined);
      shuffle.setAttribute('aria-pressed', String(Boolean(m.shuffle)));
    } else {
      movieOffer(m);
      playIcon($('#np-play'), m.paused);
      playIcon($('#pl-play'), m.paused);
      const ep = m.episode, name = (ep && ep.show) || showName(m.title || here().status?.title) || 'Playing';
      setText($('#pl-title'), name);
      setText($('#np-title'), name);
      const epLine = [epCode(ep), epName(ep)].filter(Boolean).join(' · ');
      $('#np-episode').hidden = !epLine;
      put($('#np-episode'), epLine);
      const skip = $('#np-skip');
      appear(skip, m.skip, 'rise');
      if (m.skip) $('#np-skip-text').textContent = m.skip.length < 24 ? m.skip : 'Skip';
      const cc = $('#np-captions');
      appear(cc, m.captions !== null && m.captions !== undefined);
      cc.setAttribute('aria-pressed', String(Boolean(m.captions)));
      appear($('#np-next'), m.next);
      appear($('#pl-next'), m.next);
      // One key for full screen, which says what a press does: two keys,
      // Full screen and Exit full screen, were up at once before.
      const full = Boolean(m.fullscreen), word = full ? 'Exit full screen' : 'Full screen';
      for (const b of [$('#np-full'), $('#pl-full')]) {
        b.setAttribute('aria-label', word);
        setIcon(b.querySelector('use'), full ? 'shrink' : 'expand');
      }
      put($('#np-full-text'), word);
      $('#np-scrub').style.cursor = m.length ? '' : 'default';
    }
    if (!scrubbing) drawBar(mediaNow());
    paintOffers();
  }
  // A press on the video: drawn at once, then corrected by the TV's answer,
  // which always carries the newest read.
  async function mediaPress(verb, extra = {}) {
    const r = room, s = here(), m = s.media;
    if (!m) return;
    mediaAsk++;
    if (verb === 'toggle') { m.at = mediaNow(); m.paused = !m.paused; s.mediaAt = performance.now(); }
    if (verb === 'back' || verb === 'forward') { m.at = Math.max(0, Math.min(m.length || Infinity, mediaNow() + (verb === 'back' ? -10 : 10))); s.mediaAt = performance.now(); }
    if (verb === 'captions' && m.captions !== null) m.captions = !m.captions;
    if (verb === 'fullscreen') m.fullscreen = true;
    if (verb === 'exit_fullscreen') m.fullscreen = false;
    if (verb === 'like' && m.liked !== null) m.liked = !m.liked;
    if (verb === 'shuffle' && m.shuffle !== null) m.shuffle = !m.shuffle;
    paintMedia(); paintNow();
    try {
      const out = await tvAction({type: 'media', verb, ...extra});
      if (r === room && out.media !== undefined) setMedia(out.media, r);
      const msg = out.message || out.say || '';
      if (msg && !PLAIN.has(msg) && !['toggle', 'back', 'forward', 'seek'].includes(verb)) say(msg);
    } catch (e) { say(e.message, true); readMediaSoon(); }
  }
  for (const b of $$('[data-media-press]')) onPress(b, () => mediaPress(b.dataset.mediaPress));
  for (const b of $$('[data-media]')) b.addEventListener('click', () => {
    const verb = b.dataset.media;
    mediaPress(verb === 'fullscreen' && here().media?.fullscreen ? 'exit_fullscreen' : verb);
  });
  // The clock between reads: four times a second while something plays,
  // so the bar moves smoothly, and nothing at all otherwise.
  setInterval(() => {
    const m = here().media;
    if (m && !m.paused && !scrubbing && !document.hidden && tvOpen() && ['browse', 'tube', 'music'].includes(face)) drawBar(mediaNow());
  }, 250);

  // The bar: slide from where it is, the whole width is the whole video.
  {
    const scrub = $('#np-scrub');
    let id = null, x0 = 0, t0 = 0, t = 0, moved = false;
    scrub.addEventListener('pointerdown', e => {
      const m = here().media;
      if (!m || !m.length || id !== null) return;
      id = e.pointerId; x0 = e.clientX; t0 = t = mediaNow(); moved = false;
    });
    scrub.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      const m = here().media, dx = e.clientX - x0;
      if (!m || (!moved && Math.abs(dx) < 6)) return;
      if (!moved) { moved = true; scrubbing = true; scrub.classList.add('dragging'); scrub.setPointerCapture?.(id); haptic(); }
      t = Math.max(0, Math.min(m.length - 1, t0 + dx / scrub.clientWidth * m.length));
      drawBar(t);
    });
    const end = (e, cancel) => {
      if (e.pointerId !== id) return;
      id = null; scrub.classList.remove('dragging');
      if (!moved) return;
      scrubbing = false;
      if (cancel) { drawBar(mediaNow()); return; }
      haptic();
      // The bar stays where it was let go while the TV catches up.
      const s = here();
      if (s.media) { s.media.at = t; s.mediaAt = performance.now(); }
      mediaPress('seek', {to: Math.round(t)});
    };
    scrub.addEventListener('pointerup', e => end(e, false));
    scrub.addEventListener('pointercancel', e => end(e, true));
    scrub.addEventListener('keydown', e => {
      const d = {ArrowRight: 10, ArrowUp: 10, ArrowLeft: -10, ArrowDown: -10}[e.key];
      if (!d || !here().media) return;
      e.preventDefault();
      mediaPress(d > 0 ? 'forward' : 'back');
    });
  }

  // ------------------------------------------------------------ ultra scroll
  // One to ten TikTok or Reels feeds on the TV at once. The phone draws the
  // TV in small, each feed where it sits. Tap a feed to pick it: Like,
  // Comments, Save, Pause and a swipe then act on it alone; tap it again for
  // all of them. A swipe that starts on a feed moves only that one. Up is
  // the next video, the way the apps themselves scroll.
  const ULTRA_NAMES = {tiktok: 'TikTok', reels: 'Reels'};
  // The same grid and page shape as the TVs (UltraGrid.swift, browser.mjs).
  const ULTRA_PAGE = [608, 1080];
  function ultraGrid(n, w, h) {
    let best = {rows: 1, cols: Math.max(1, n)}, widest = 0;
    for (let rows = 1; rows <= 3; rows++) {
      const cols = Math.ceil(n / rows);
      if ((rows - 1) * cols >= n) continue;
      const video = Math.min(w / cols, (h / rows) * 9 / 16);
      if (video > widest + 0.5) { best = {rows, cols}; widest = video; }
    }
    return best;
  }
  let ultraWordTimer = 0, ultraPick = 'all';
  function paintUltra() {
    const u = here().status?.ultra || null;
    if (!u) return;
    for (const b of $$('.face-ultra [data-ultra-site]')) b.setAttribute('aria-pressed', String(b.dataset.ultraSite === u.service));
    $('#ultra-count').textContent = String(u.count);
    $('[data-ultra-step="-1"]').disabled = u.count <= 1;
    $('[data-ultra-step="1"]').disabled = u.count >= 10;
    if (ultraPick !== 'all' && ultraPick > u.count) ultraPick = 'all';
    $('#ultra-pick').textContent = ultraPick === 'all' ? (u.count === 1 ? 'One feed' : 'All feeds') : 'Feed ' + ultraPick;
    const map = $('#ultra-map');
    for (const t of $$('#ultra-map [data-feed]')) t.setAttribute('aria-pressed', String(Number(t.dataset.feed) === ultraPick));
    if (map.dataset.count === String(u.count)) return;
    map.dataset.count = String(u.count);
    const W = 1920, H = 1080, {rows, cols} = ultraGrid(u.count, W, H);
    const w = W / cols, h = H / rows, k = Math.min(w / ULTRA_PAGE[0], h / ULTRA_PAGE[1]);
    const pw = ULTRA_PAGE[0] * k, ph = ULTRA_PAGE[1] * k, pc = (n, of) => (100 * n / of).toFixed(3) + '%';
    refill(map, Array.from({length: u.count}, (_, i) => {
      const row = Math.floor(i / cols), col = i % cols;
      const inRow = row === rows - 1 ? u.count - row * cols : cols;
      const x = (W - inRow * w) / 2 + col * w + (w - pw) / 2, y = row * h + (h - ph) / 2;
      return el('button', {type: 'button', 'data-feed': String(i + 1), 'aria-label': 'Feed ' + (i + 1),
        'aria-pressed': String(i + 1 === ultraPick),
        style: {left: pc(x, W), top: pc(y, H), width: pc(pw, W), height: pc(ph, H)}}, String(i + 1));
    }));
  }
  async function startUltra(service, count) {
    if (room.key === 'living' && !here().status?.ultra && !mayTakeTv('Ultra scroll')) return;
    const r = room, s = here();
    // Drawn at once: the ultra face comes up before the TV has the feeds.
    if (s.status) s.status = {...s.status, ultra: {service, count}};
    s.homeSaid = null;
    $('#ultra-start').hidden = true;
    paintStatus();
    try {
      const out = await tvAction({type: 'ultra', service, count});
      say(out.message || 'Ultra scroll on the TV');
    } catch (e) { say(e.message, true); }
    if (r === room) pollSoon(400, 1500);
  }
  for (const b of $$('[data-ultra-site]')) b.addEventListener('click', () => {
    const u = here().status?.ultra;
    if (u && u.service === b.dataset.ultraSite) return;
    startUltra(b.dataset.ultraSite, u ? u.count : 1);
  });
  for (const b of $$('[data-ultra-step]')) b.addEventListener('click', () => {
    const u = here().status?.ultra;
    if (!u) return;
    const n = Math.max(1, Math.min(10, u.count + Number(b.dataset.ultraStep)));
    if (n !== u.count) startUltra(u.service, n);
  });
  function ultraWord(text) {
    $('#ultra-word').textContent = text;
    clearTimeout(ultraWordTimer);
    ultraWordTimer = setTimeout(() => { $('#ultra-word').textContent = ''; }, 1400);
  }
  function ultraGo(way, feed = ultraPick) {
    send({type: 'ultra_next', way, feed});
    const tiles = feed === 'all' ? $$('#ultra-map [data-feed]') : $$(`#ultra-map [data-feed="${feed}"]`);
    for (const t of tiles) { t.classList.remove('next', 'prev'); void t.offsetWidth; t.classList.add(way); }
    ultraWord((way === 'next' ? 'Next' : 'Back') + (feed === 'all' ? ' on all' : ' on ' + feed));
  }
  // The site's own buttons, pressed inside the feed (tvos/feed.js). The TV
  // answers in the page's words: Liked, Comments open, Saved, Paused.
  for (const b of $$('[data-ultra-do]')) b.addEventListener('click', async () => {
    const r = room, feed = ultraPick;
    try {
      const out = await tvAction({type: 'ultra_do', do: b.dataset.ultraDo, feed});
      if (r === room) ultraWord(out.message || 'Done');
    } catch (e) { say(e.message, true); }
  });
  for (const b of $$('[data-ultra-way]')) onPress(b, () => ultraGo(b.dataset.ultraWay));
  // A tap on a feed picks it. A swipe that starts on a feed moves only that
  // one; a swipe on the rest of the face moves every feed.
  const ultraFace = $('.face-ultra');
  let swipe = null, swiped = false;
  $('#ultra-map').addEventListener('click', e => {
    const t = e.target.closest('[data-feed]');
    if (!t) return;
    if (swiped) { swiped = false; return; }
    const n = Number(t.dataset.feed);
    ultraPick = ultraPick === n ? 'all' : n;
    paintUltra();
  });
  ultraFace.addEventListener('pointerdown', e => {
    if (!here().status?.ultra) return;
    const tile = e.target.closest('[data-feed]');
    if (!tile && e.target.closest('button')) return;
    swipe = {id: e.pointerId, y: e.clientY, feed: tile ? Number(tile.dataset.feed) : ultraPick};
    swiped = false;
  });
  ultraFace.addEventListener('pointerup', e => {
    if (!swipe || e.pointerId !== swipe.id) return;
    const dy = e.clientY - swipe.y, feed = swipe.feed;
    swipe = null;
    if (Math.abs(dy) < 36) return;
    swiped = true;
    haptic();
    ultraGo(dy < 0 ? 'next' : 'prev', feed);
  });
  ultraFace.addEventListener('pointercancel', () => { swipe = null; });

  // -------------------------------------------------------------- the apps
  // Home: search (or a pasted link), the scenes, the apps he used last
  // (Resume opens the page he left), every app, and a few more things the
  // TV does. A tile wears the app's logo over its own colours and name, so
  // a logo that does not load leaves a tile that still says what it is.
  const recentIds = () => (here().status?.recent || []).filter(id => BY_ID[id]);
  // An app's own tile resumes a place this fresh, as the TV does
  // (TILE_RESUME_S in homectl/tvos.py and livingroom/server.mjs).
  const TILE_RESUME_S = 30 * 60;
  const ageOf = at => {
    const m = Math.max(0, Math.round((Date.now() / 1000 - (at || 0)) / 60));
    return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : Math.round(m / 60) + ' h ago';
  };
  // A tile that brings the place back says where: "Rhiannon · 2:31", and
  // how long ago. A long press opens the app's front page instead.
  function appTile(a, onTap, {resume = null, more = '', fresh = null} = {}) {
    const where = resume ? [resume.title, resume.pos ? clockOf(resume.pos) : ''].filter(Boolean).join(' · ') : '';
    const b = el('button', {type: 'button', class: 'app', data: {app: a.id},
      style: {'--app-bg': a.color, '--app-ink': a.ink},
      'aria-label': (resume ? 'Back to ' : more ? more + ' in ' : 'Open ') + a.name + (where ? ': ' + where : '')},
    logoFor(a),
    resume ? el('span', {class: 'resume'}, (resume.video ? 'Back' : 'Resume') + (resume.at ? ' · ' + ageOf(resume.at) : '')) : null,
    el('span', {class: 'name'}, a.name),
    where ? el('span', {class: 'more'}, where) : more ? el('span', {class: 'more'}, more) : null);
    // The tile wears the room's theme, as the TV's own row does (tvos/skins.js).
    window.JarvisSkins?.dress(b, a.id, '/tvos/logos/marks/');
    let hold = 0, held = false, from = null;
    b.addEventListener('pointerdown', e => {
      held = false; clearTimeout(hold); from = {x: e.clientX, y: e.clientY};
      if (e.button !== 0 || !fresh) return;
      hold = setTimeout(() => { held = true; haptic('strong'); fresh(); }, 600);
    });
    // A finger that moves is a swipe, not a hold. A touch stays on its
    // tile, so a slow swipe across the apps used to open the tile it began
    // on after 0.6 s (the robot, 2026-10-26).
    b.addEventListener('pointermove', e => { if (from && Math.hypot(e.clientX - from.x, e.clientY - from.y) > 10) clearTimeout(hold); });
    for (const t of ['pointerup', 'pointercancel', 'pointerleave']) b.addEventListener(t, () => clearTimeout(hold));
    b.addEventListener('contextmenu', e => { if (fresh) e.preventDefault(); });
    b.addEventListener('click', () => {
      // The finger lifting after a hold is a click too. It changes nothing.
      if (held) { held = false; return; }
      onTap(b);
    });
    return b;
  }
  // The place a tile tap brings back: under 30 minutes for a plain tile,
  // under 12 hours (all the TV sends) for the Continue row.
  const freshPlace = (resume, id, any = false) => {
    const r = resume[id];
    return r && (any || Date.now() / 1000 - (r.at || 0) < TILE_RESUME_S) ? r : null;
  };
  // An app opens at once on the phone: Now wears it and the face turns to
  // Browse while the TV loads it.
  function openApp(id, {resume = false, query = null, fresh = false} = {}) {
    const a = BY_ID[id], s = here();
    if (!a) return;
    const action = {type: 'launch', service: id};
    if (query) action.query = query; else if (resume) action.resume = true; else if (fresh) action.fresh = true;
    if (!send(action)) return;
    // An app opened over the screensaver wakes the TV and opens (both TVs
    // do), so the phone shows the app at once, not Home until the TV says.
    if (s.status?.ambient?.sleeping) saverSaid(false, s);
    s.opening = {app: id, until: Date.now() + 9000};
    s.media = null; s.mediaMiss = 0; shown = '';
    if (id === 'youtube') s.fullDone = '';
    speedOff();
    paintStatus();
    pollSoon(350, 1500, 3500);
    setTimeout(() => readMediaSoon(0), 2500);
    tvFollows();
  }
  // An app opened in the living room brings the LG to the Jarvis screen
  // (server.py, _living_tv_follow), so the phone asks the TV again once it
  // has had time to turn.
  function tvFollows() {
    const r = room;
    if (r.key !== 'living' || !st.living.tv?.paired) return;
    setTimeout(() => readTv(r), 2500);
  }
  function openLink(text) {
    const s = here();
    if (!send({type: 'open', url: text})) return;
    if (s.status?.ambient?.sleeping) saverSaid(false, s);
    s.opening = {app: null, link: true, was: s.status?.url || '', until: Date.now() + 9000};
    s.media = null; shown = '';
    paintStatus();
    pollSoon(350, 1500, 3500);
    setTimeout(() => readMediaSoon(0), 2500);
    tvFollows();
  }
  // The TV's apps fold shut under their name (Chris, 2026-10-08: "make the
  // TV apps collapsible"), so this TV's own apps sit right under Recent.
  // The phone keeps the choice, for both rooms.
  let homeKey = '', allApps = false, appsShut = store.get('appsShut', false) === true;
  function paintHome() {
    const x = here().status || {}, recent = recentIds(), resume = x.resume || {};
    const key = JSON.stringify([room.key, recent, resume, allApps, APPS.length, appsShut]);
    paintSceneChips();
    homeLightsRead();
    // Home just came up, or the wake up's last answer went stale.
    if (room.key === 'bedroom' && (faceWant !== 'home' || !wakeAsked || (wakeDue && Date.now() >= wakeDue))) readWake();
    paintHomeLooks();
    paintHomeThemes();
    paintLive();
    if (key === homeKey) return;
    homeKey = key;
    const tile = (a, any) => appTile(a, () => openApp(a.id, {resume: any && Boolean(resume[a.id])}),
      {resume: freshPlace(resume, a.id, any), fresh: () => openApp(a.id, {fresh: true})});
    refill($('#recent'), recent.map(id => tile(BY_ID[id], true)));
    appear($('#recent-head'), recent.length);
    const grid = [];
    if (!allApps) for (const id of FIRST_APPS) grid.push(tile(BY_ID[id], false));
    else for (const g of GROUPS) {
      const list = APPS.filter(a => a.group === g.id && inRoom(a));
      if (!list.length) continue;
      grid.push(el('span', {class: 'app group-head'}, g.name));
      for (const a of list) grid.push(tile(a, false));
    }
    $('#apps').replaceChildren(...grid);
    appear($('#apps'), !appsShut); appear($('#all-apps'), !appsShut);
    $('#apps-fold').setAttribute('aria-expanded', String(!appsShut));
    $('#all-apps').textContent = allApps ? 'Fewer' : 'All ' + APPS.filter(a => inRoom(a)).length;
    $('#all-apps').setAttribute('aria-expanded', String(allApps));
  }
  $('#all-apps').addEventListener('click', () => { allApps = !allApps; homeKey = ''; paintHome(); });
  $('#apps-fold').addEventListener('click', () => {
    haptic();
    appsShut = !appsShut; store.set('appsShut', appsShut);
    homeKey = ''; paintHome();
    if (!appsShut) play($('#apps'), [{opacity: 0, transform: 'translateY(-6px)'}, {opacity: 1, transform: 'none'}], {duration: 220});
  });

  // One box searches inside an app (its own search page, no box to pick on
  // the TV) or opens a pasted link. Words search YouTube on the phone itself:
  // the list comes back here and a tap plays that one video on the TV. Before
  // (to 2026-10-20) the TV opened YouTube's results and he picked with one
  // blind tap at the middle of the screen, often a Short. The other apps
  // still search on the TV, below the list.
  const searchBox = $('#search'), searchIn = $('#search-in');
  const looksLikeLink = t => /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(:\d+)?([/?#]\S*)?$/i.test(t) && !/\s/.test(t);
  let searchKind = '', searchFor = '';
  // The search sheet is open while there are words in the box, or while the
  // box has the focus and there are recent searches to offer.
  const sheetOpen = q => Boolean(q) || (document.activeElement === searchBox
    && (!searchFor || searchFor === 'youtube') && yt.recent.length > 0);
  function paintSearch() {
    const q = searchBox.value.trim();
    const open = sheetOpen(q);
    // The first letter turns the page over to the places to search, and
    // an empty box turns it back: whichever comes, comes with a short fade.
    // After this function has drawn it, so its glass is counted.
    if (searchIn.hidden === open) {
      searchIn.hidden = !open;
      $('#home-body').hidden = open;
      queueMicrotask(() => playSplit(open ? searchIn : $('#home-body'),
        [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}], {duration: 200}));
    }
    if (!open) { searchKind = ''; return; }
    const kind = !q ? 'recent' : looksLikeLink(q) ? 'link' : 'search';
    if (kind === 'link') {
      const go = searchIn.querySelector('.link-go span');
      if (searchKind === 'link' && go) { go.textContent = 'Open on the TV · ' + q.replace(/^https?:\/\/(www\.)?/i, ''); return; }
      searchKind = 'link';
      searchIn.replaceChildren(features().has('links')
        ? el('button', {type: 'button', class: 'link-go', onclick: () => { openLink(searchBox.value.trim()); clearSearch(); }},
          icon('link', 's20'), el('span', {}, 'Open on the TV · ' + q.replace(/^https?:\/\/(www\.)?/i, '')))
        : el('p', {class: 'note'}, 'This TV opens links once its new version is in.'));
      return;
    }
    if (kind === 'recent') {
      if (searchKind !== 'recent') { searchKind = 'recent'; searchIn.replaceChildren(ytRecentBox()); }
      return;
    }
    if (searchKind !== 'search') {
      searchKind = 'search';
      // Searching one app from its own button (Browse, "Search Netflix")
      // keeps that app's own search; YouTube's list is for everything else.
      const tube = ytHere();
      const ids = [...new Set([...recentIds(), ...SEARCH_FIRST, ...APPS.map(a => a.id)])]
        .filter(id => BY_ID[id]?.search && !(tube && id === 'youtube'));
      searchIn.replaceChildren(...(tube ? [ytBox()] : []),
        el('div', {class: 'row-head'}, el('h3', {}, tube ? 'Search on the TV' : 'Search in')),
        el('div', {class: 'app-grid'}, ...ids.map(id => appTile(BY_ID[id], () => {
          const words = searchBox.value.trim();
          if (words) openApp(id, {query: words});
          clearSearch();
        }, {more: 'Search'}))));
    }
    if (ytHere()) {
      const box = $('#yt-list');
      if (box && q.length <= 2 && !yt.cache.get(ytKey(q))) {
        box.replaceChildren(el('p', {class: 'note'}, 'Type one more letter or press Search.'));
      }
      ytTyped(q);
    }
  }
  function clearSearch() {
    searchBox.value = ''; searchFor = ''; searchBox.blur(); searchBox.placeholder = 'Search or paste a link';
    paintSearch();
  }
  searchBox.addEventListener('input', () => { homeTakesYt(); paintSearch(); });
  searchBox.addEventListener('keydown', e => { if (e.key === 'Escape') clearSearch(); });
  searchBox.addEventListener('focus', () => { homeTakesYt(); ytPrime(); paintSearch(); });
  // Home's box holds YouTube's list from its first focus or letter; the
  // YouTube face's box lets go of it (tubeTakesYt, below, is the other way).
  function homeTakesYt() {
    if (ytInput === searchBox) return;
    ytInput = searchBox; tubeKind = ''; tubeFound.replaceChildren();
    if (tubeInput.value) clearTube();
  }
  // A tap on a recent search takes the focus from the box before its click
  // lands, so an empty sheet waits a moment before it closes.
  searchBox.addEventListener('blur', () => setTimeout(() => {
    if (searchBox.value.trim() || searchIn.contains(document.activeElement) || document.activeElement === searchBox) return;
    // An app's own Search key counts for that one search only.
    if (searchFor) { searchFor = ''; searchBox.placeholder = 'Search or paste a link'; }
    paintSearch();
  }, 250));
  $('#search-form').addEventListener('submit', e => {
    e.preventDefault();
    const q = searchBox.value.trim();
    if (!q) return;
    if (looksLikeLink(q)) { openLink(q); clearSearch(); return; }
    // With YouTube's list up, Search keeps the list on the phone and puts
    // the keyboard away. Otherwise (an app's own Search key, or a TV that
    // cannot open a link) the app searches on the TV, as before.
    const now = searchFor || here().status?.app;
    if (!ytHere()) {
      const id = BY_ID[now]?.search ? now : [...recentIds(), ...SEARCH_FIRST].find(i => BY_ID[i]?.search);
      if (id) openApp(id, {query: q});
      clearSearch();
      return;
    }
    searchBox.blur();
    ytLoad(q);
  });
  // Paste: a link opens on the TV at once; words go into the box.
  $('#paste').addEventListener('click', async () => {
    let text = '';
    try { text = (await navigator.clipboard.readText()).trim(); }
    catch { say('Long-press the box and choose Paste', true); searchBox.focus(); return; }
    if (!text) { say('Nothing copied yet', true); return; }
    if (looksLikeLink(text)) openLink(text);
    else { searchBox.value = text.slice(0, 200); paintSearch(); searchBox.focus(); }
  });

  // ------------------------------------------------------ YouTube's list
  // Speed is the point (Chris, 2026-10-21: "latency is critical here as in
  // i don't want to see any"). YouTube takes about half a second to answer,
  // so the list is asked for while he types, and nothing ever waits on a
  // blank screen:
  // - Suggestions come straight from YouTube to the phone (about 50 ms),
  //   with no trip through the Mini.
  // - The list for the words in the box is asked for after a 60 ms pause,
  //   over the Wi-Fi line at home (rtc.py), else through the door.
  // - The top two suggestions are fetched with it and kept on the phone,
  //   pictures too, so a tap on one shows its list at once.
  // - Every list is kept, so Back over a letter shows the last one at once.
  // - An old list stays up until the new one is here, never a spinner.
  const yt = {
    seq: 0, shownSeq: 0, shownFor: '', timer: 0, aheadTimer: 0, sugg: [], suggFor: '',
    cache: new Map(), suggCache: new Map(), asked: new Set(), primed: 0, warmed: '',
    shorts: store.get('ytShorts', false) === true,
    recent: (store.get('ytRecent', []) || []).filter(t => typeof t === 'string').slice(0, 8),
  };
  const ytWords = t => String(t || '').split(/\s+/).filter(Boolean).join(' ').slice(0, 200);
  // The box whose words the list follows: Home's search, or the YouTube
  // face's own (below). Only one holds the list at a time.
  let ytInput = searchBox;
  const ytShown = () => ytInput === searchBox ? !searchIn.hidden : !tubeFound.hidden;
  const ytRepaint = () => (ytInput === searchBox ? paintSearch() : paintTubeSearch());
  const ytKey = q => ytWords(q).toLowerCase() + (yt.shorts ? '|s' : '');
  // YouTube's list shows unless he asked another app by its own button, or
  // this TV cannot open a link.
  const ytHere = () => (!searchFor || searchFor === 'youtube') && features().has('links') && Boolean(BY_ID.youtube);
  const ytThumb = v => 'https://i.ytimg.com/vi/' + v.id + '/mqdefault.jpg';

  function ytBox() {
    const shortsKey = el('button', {type: 'button', class: 'pill yt-shorts', 'aria-pressed': String(yt.shorts),
      onclick: () => {
        haptic();
        yt.shorts = !yt.shorts; store.set('ytShorts', yt.shorts);
        shortsKey.setAttribute('aria-pressed', String(yt.shorts));
        yt.shownFor = ''; yt.shownSeq = 0;
        ytTyped(ytInput.value.trim(), true);
      }}, 'Shorts');
    return el('div', {class: 'yt', id: 'yt'},
      el('div', {class: 'chips yt-sugg', id: 'yt-sugg', role: 'group', 'aria-label': 'Suggestions'}),
      el('div', {class: 'row-head'}, el('h3', {}, 'YouTube'), shortsKey),
      el('div', {class: 'yt-list glass', id: 'yt-list', role: 'list', 'aria-label': 'YouTube results'}),
      el('p', {class: 'note yt-note', id: 'yt-note', hidden: true}));
  }
  function ytRecentBox() {
    return el('div', {class: 'yt'},
      el('div', {class: 'row-head'}, el('h3', {}, 'Recent searches'),
        el('button', {type: 'button', class: 'pill', onclick: () => {
          yt.recent = []; store.set('ytRecent', []); ytInput.focus(); ytRepaint();
        }}, 'Clear')),
      el('div', {class: 'chips wrap yt-recent'}, ...yt.recent.map(t =>
        el('button', {type: 'button', onclick: () => ytPick(t)}, icon('search', 's16'), t))));
  }
  // A suggestion or a recent search: into the box, the keyboard away, and
  // its list, which is usually here already.
  function ytPick(text) {
    haptic();
    ytInput.value = text;
    ytInput.blur();
    ytRepaint();
    ytLoad(text);
  }
  function ytPrime() {
    // The Mini opens its connection to YouTube while he starts to type.
    if (Date.now() - yt.primed < 30000) return;
    yt.primed = Date.now();
    ytAsk({}).catch(() => {});
  }

  function ytTyped(q, now = false) {
    if (!q || !$('#yt')) return;
    ytSuggest(q);
    const hit = yt.cache.get(ytKey(q));
    if (hit) ytPaint(q, hit, ++yt.seq);
    clearTimeout(yt.timer);
    // One or two letters find nothing he wants, and a list for them would
    // only be tapped by mistake: those wait for a third letter, or Search.
    if (!hit && (now || q.length > 2)) yt.timer = setTimeout(() => ytLoad(q), now ? 0 : 180);
  }
  async function ytLoad(q) {
    clearTimeout(yt.timer);
    q = ytWords(q);
    if (!q) return;
    const n = ++yt.seq, key = ytKey(q);
    const hit = yt.cache.get(key);
    if (hit) { ytPaint(q, hit, n); return; }
    try {
      const out = await ytFetch(q);
      ytPaint(q, out, n);
    } catch (e) {
      // The words in the box found nothing to show: the list for the words
      // before goes, and the reason shows. Before (to 2026-10-21) only a
      // first search said it failed, and a later one left the old list up.
      const box = $('#yt-list');
      if (!box || ytWords(ytInput.value).toLowerCase() !== q.toLowerCase()
        || yt.shownFor.toLowerCase() === q.toLowerCase() || n < yt.shownSeq) return;
      yt.shownFor = ''; yt.shownSeq = n;
      box.replaceChildren(); delete box.dataset.q;
      ytNote(e.message);
    }
  }
  // One list, from the phone's own copy or from the Mini. Two asks for the
  // same words share one trip.
  const ytFlying = new Map();
  function ytFetch(q) {
    const key = ytKey(q);
    if (yt.cache.has(key)) return Promise.resolve(yt.cache.get(key));
    if (ytFlying.has(key)) return ytFlying.get(key);
    const p = ytAsk({q, shorts: yt.shorts}).then(out => {
      if (!out.ok) throw new Error(out.error || 'YouTube did not answer.');
      const list = out.results || [];
      yt.cache.set(key, list);
      if (yt.cache.size > 80) yt.cache.delete(yt.cache.keys().next().value);
      // The first pictures load now, so the list arrives whole.
      for (const v of list.slice(0, 4)) new Image().src = ytThumb(v);
      return list;
    }).finally(() => ytFlying.delete(key));
    ytFlying.set(key, p);
    return p;
  }
  // A search over the Wi-Fi line when it is open (about 20 ms to the Mini),
  // else through the door (100 to 260 ms).
  async function ytAsk(ask) {
    if (wifi.open) {
      try {
        const out = await wifiAsk({...ask});
        if (out.ok !== false || 'q' in out) return out;
      } catch { /* the door below */ }
    }
    const p = new URLSearchParams();
    if (ask.q) p.set('q', ask.q); else p.set('prime', '1');
    if (ask.shorts) p.set('shorts', '1');
    if (ask.warm && ask.warm.length) p.set('warm', ask.warm.join('|'));
    return call('/youtube/search?' + p, undefined, {timeout: 8000});
  }
  // The Mini fetches these words before they are asked for and keeps them,
  // so a tap on a chip finds the list there. Nothing comes back down the
  // line, which is the point: the phone used to ask for all three lists
  // itself at every pause in his typing, three round trips sharing the
  // line with the search he is actually waiting for (2026-11-13).
  function ytWarm(words) {
    if (!words.length) return;
    const key = words.join('|');
    if (key === yt.warmed) return;
    yt.warmed = key;
    ytAsk({warm: words}).catch(() => { yt.warmed = ''; });
  }
  function wifiAsk(ask, timeout = 6000) {
    return new Promise((resolve, reject) => {
      const dc = wifi.dc, id = pressId();
      if (!dc || dc.readyState !== 'open') return reject(new Error('no line'));
      let got = false;
      const end = () => { clearTimeout(ack); clearTimeout(limit); wifi.waiting.delete(id); };
      const ack = setTimeout(() => { if (!got) { end(); reject(new Error('quiet line')); } }, 700);
      const limit = setTimeout(() => { end(); reject(new Error('YouTube did not answer in time.')); }, timeout);
      wifi.waiting.set(id, {
        hear(m) {
          if (m.got) { got = true; clearTimeout(ack); return; }
          if (!('status' in m)) return;
          end(); resolve(m.out || {});
        },
        lost() { end(); reject(new Error('The Wi-Fi line dropped.')); },
      });
      try { dc.send(JSON.stringify({id, yt: ask})); } catch { end(); reject(new Error('no line')); }
    });
  }

  // Suggestions straight from YouTube, the list its own search box shows.
  // JSONP: the answer is a script that calls a function on this page.
  let suggN = 0;
  function ytSuggest(q) {
    const key = q.toLowerCase();
    if (yt.suggCache.has(key)) { ytSugg(q, yt.suggCache.get(key)); return; }
    const n = ++suggN, name = '__ytSuggest' + n, tag = document.createElement('script');
    const done = () => { window[name] = () => {}; tag.remove(); };
    window[name] = data => {
      done();
      const list = (Array.isArray(data) && Array.isArray(data[1]) ? data[1] : [])
        .map(x => Array.isArray(x) ? String(x[0] || '') : '').filter(Boolean).slice(0, 8);
      yt.suggCache.set(key, list);
      if (yt.suggCache.size > 200) yt.suggCache.delete(yt.suggCache.keys().next().value);
      if (n === suggN) ytSugg(q, list);
    };
    tag.src = 'https://suggestqueries-clients6.youtube.com/complete/search?client=youtube&ds=yt&hl=en&gl=us&q='
      + encodeURIComponent(q) + '&callback=' + name;
    tag.onerror = done;
    setTimeout(done, 5000);
    document.head.append(tag);
  }
  function ytSugg(q, list) {
    const box = $('#yt-sugg');
    if (!box || ytWords(ytInput.value).toLowerCase() !== ytWords(q).toLowerCase()) return;
    yt.sugg = list; yt.suggFor = q;
    const words = list.filter(s => s.toLowerCase() !== q.toLowerCase()).slice(0, 6);
    const same = box.childElementCount === words.length && [...box.children].every((b, i) => b.textContent === words[i]);
    if (!same) box.replaceChildren(...words.map(s => el('button', {type: 'button', onclick: () => ytPick(s)}, s)));
    // The first three chips are fetched ahead so a tap on one is quick: the
    // Mini keeps all three, and the phone downloads only the first, which
    // is the one he taps most. A short pause first, so a run of letters
    // does not ask for every one of them.
    clearTimeout(yt.aheadTimer);
    yt.aheadTimer = setTimeout(() => {
      if (yt.suggFor !== q || !ytShown()) return;
      ytWarm(words.slice(0, 3));
      if (words[0]) ytFetch(words[0]).catch(() => {});
    }, 120);
  }

  // The list. A newer ask always wins; an older one shows only while the
  // box's own words have nothing yet.
  function ytPaint(q, list, n) {
    const box = $('#yt-list');
    if (!box || !ytHere()) return;
    const typed = ytWords(ytInput.value).toLowerCase(), mine = typed === q.toLowerCase();
    if (!mine && (n < yt.shownSeq || yt.shownFor.toLowerCase() === typed)) return;
    if (yt.shownFor === q && box.childElementCount) return;
    yt.shownSeq = n; yt.shownFor = q;
    box.dataset.q = q;
    ytNote(list.length ? '' : 'Nothing on YouTube for that.');
    box.replaceChildren(...list.slice(0, 30).map((v, i) => ytRow(v, q, i)));
    box.scrollTop = 0;
  }
  function ytNote(text) {
    const note = $('#yt-note');
    if (!note) return;
    note.textContent = text;
    note.hidden = !text;
  }
  // `list`: a row of the TV's own list, not of a search. `big`: a card with
  // the picture across the whole width, as YouTube's own Home has it.
  function ytRow(v, q, i, {list = false, big = false} = {}) {
    const src = big ? 'https://i.ytimg.com/vi/' + v.id + '/hqdefault.jpg' : ytThumb(v);
    const img = el('img', {alt: '', decoding: 'async', loading: i < 6 ? 'eager' : 'lazy', src});
    img.addEventListener('load', () => img.classList.add('in'), {once: true});
    if (img.complete) img.classList.add('in');
    const tag = v.live ? 'Live' : v.short ? 'Short' : v.list ? (v.mix ? 'Mix' : 'Playlist') : v.length;
    const meta = [v.channel, v.views, v.age].filter(Boolean).join(' · ');
    return el('button', {type: 'button', class: 'yt-row' + (v.short ? ' short' : ''), role: 'listitem',
      'aria-label': 'Play ' + v.title + (v.channel ? ' by ' + v.channel : '') + ' on the TV',
      onclick: () => ytPlay(v, q, list)},
      el('span', {class: 'yt-thumb'}, img, tag ? el('span', {class: 'yt-tag' + (v.live ? ' live' : '')}, tag) : null),
      el('span', {class: 'yt-text'}, el('span', {class: 'yt-title'}, v.title), meta ? el('span', {class: 'yt-meta'}, meta) : null));
  }

  // A tap plays that video on the TV. The phone shows it at once: Now wears
  // its title and the face turns to Browse while the TV loads it. It goes
  // full screen by itself once it plays (fullWhenPlaying), even when it is
  // the video that was on: he asked for it again.
  function ytPlay(v, q, fromList = false) {
    const s = here();
    const url = 'https://www.youtube.com/' + (v.short ? 'shorts/' + encodeURIComponent(v.id)
      : 'watch?v=' + encodeURIComponent(v.id) + (v.list ? '&list=' + encodeURIComponent(v.list) : ''));
    if (!send({type: 'open', url})) return;
    haptic();
    // Recent keeps the words he typed, which may be ahead of the list's own.
    q = fromList ? '' : ytWords(ytInput.value) || q;
    if (q) {
      yt.recent = [q, ...yt.recent.filter(t => t.toLowerCase() !== q.toLowerCase())].slice(0, 8);
      store.set('ytRecent', yt.recent);
    }
    s.opening = {app: 'youtube', video: v.id, title: v.title, link: true, was: s.status?.url || '', until: Date.now() + 15000};
    s.fullDone = '';
    s.media = null; s.mediaMiss = 0; shown = '';
    speedOff();
    if (ytInput === tubeInput) clearTube(); else clearSearch();
    paintStatus();
    pollSoon(350, 1000, 2000, 3500);
    setTimeout(() => readMediaSoon(0), 1500);
    tvFollows();
  }
  // Every YouTube video goes full screen once it plays, however it was
  // opened: the phone's list, a tap on the TV, Resume, Back or Next (Chris,
  // 2026-10-28: "when I open a YouTube video, it should automatically open
  // to full screen"). Before, only a pick from the phone's list did, and a
  // late read of the video before it, still full screen, called that off.
  // In the week before, Resume left 7 of 13 videos small. A video is new
  // when its title is: the read carries no
  // address, and the room's address lags behind autoplay and Next. Each
  // video goes full screen once, so one he takes out of it stays out. The
  // video already on when the phone first looks is left as it is. With no
  // video, the next one is new, also the same one opened again after Back.
  // Shorts have no full screen: the TV would refuse out loud each time.
  // The press waits until the video has played a second. Sent at 0:00 it
  // left the bedroom's video small (2026-10-28: "youtube does not play on
  // full screen"); tvos/media.js now presses again when that happens too.
  // `fullDone` is undefined until the phone knows what was on: the TV's
  // status when YouTube is not open (fullBase), else the first read.
  const fullKey = m => m && m.app === 'youtube' ? String(m.title || '').split(' · ')[0].trim() : '';
  function fullBase(s) {
    if (s.fullDone === undefined && s.status && s.status.app !== 'youtube') s.fullDone = '';
  }
  const FULL_FAR_S = 600;
  function fullWhenPlaying(r, s, m) {
    if (!m) { if (s.fullDone !== '') s.fullDone = ''; return; }
    const id = fullKey(m);
    if (!id || id === s.fullDone || /youtube\.com\/shorts\//.test(s.status?.url || '')) return;
    if (s.fullDone === undefined || m.fullscreen) { s.fullDone = id; return; }
    if (r !== room) return;
    // The press goes once the video has played a second, and the phone has
    // to see that second. On the four-second read it was up to four seconds
    // behind, so the video sat small for most of its opening (Chris,
    // 2026-11-13: full screen takes too long). While a new video starts,
    // look every 400 ms instead, for 20 s at most: a video that never
    // reaches a second is stuck, and quick looks will not unstick it.
    // A clock that starts far in (FULL_FAR_S) must move first. A live
    // channel's clock reads 13:00:00 from the first frame, so a clock past
    // one second pressed at once, before YouTube had a player on the page:
    // "No video on this page", then 8 s small (Chris, 2026-12-04: "the news
    // thing not going to full screen immediately"). The Mini presses too,
    // the moment an opened video plays (homectl/autofull.py); this press is
    // for the rest.
    if (s.fullWaitFor !== id) { s.fullWaitFor = id; s.fullWait = 0; s.fullFromAt = m.at; }
    const played = m.at >= 1 && (s.fullFromAt < FULL_FAR_S || m.at > s.fullFromAt);
    if (m.paused || !played) {
      if (!m.paused && ++s.fullWait <= 50) readMediaSoon(400);
      return;
    }
    s.fullDone = id;
    send({type: 'media', verb: 'fullscreen'});
  }

  // --------------------------------------------------- YouTube on the phone
  // With YouTube open on the TV, the phone is the YouTube app (Chris,
  // 2026-10-25: "It should pretty much just be the YouTube app when I open
  // the YouTube app on the phone"). Search sits at the top. Under it are the
  // videos the TV's own YouTube shows: its picks on Home ("put the
  // recommended videos on the screen when I open the YouTube"), Up next
  // beside a video, or the results it shows. They are read off the TV's
  // page (tvos/media.js, list), so a TV signed in to YouTube gives its own
  // picks. A tap plays one on the TV. While a video plays, the block stays,
  // over the small player ("while watching, there should be a better way
  // to search up the next video"). The pad is the Pointer key beside the
  // search.
  const tubeBox = $('#tube'), tubeInput = $('#tube-search'), tubeFound = $('#tube-found'), tubeFeed = $('#tube-feed');
  const faceTube = $('.face-tube');
  // A TV that can open a link and read its page.
  const tubeOk = () => features().has('links') && features().has('media') && Boolean(BY_ID.youtube);
  function tubeApp() {
    const s = here(), x = s.status || {};
    return ((s.opening && s.opening.app) || x.app) === 'youtube' && tubeOk();
  }
  // One key for each page on the TV: the video it plays, or its address.
  function tubeKey(url) {
    let u;
    try { u = new URL(url); } catch { return ''; }
    const v = u.searchParams.get('v'), short = /^\/shorts\/([\w-]{11})/.exec(u.pathname);
    if (u.pathname === '/watch' && v) return 'watch:' + v;
    if (short) return 'shorts:' + short[1];
    return u.pathname === '/' ? 'home' : 'page:' + u.pathname + u.search;
  }
  const tubePlaying = key => (/^(?:watch|shorts):([\w-]{11})$/.exec(key || '') || [])[1] || '';
  function paintTube() {
    const r = room, s = here(), key = tubeKey(s.status?.url || '');
    const t = s.tube || (s.tube = {key: null, list: null, videos: [], head: '', note: '', tries: 0, timer: 0, n: 0});
    if (t.key !== key) {
      Object.assign(t, {key, list: null, videos: [], head: '', note: '', tries: 0, waits: 0});
      tubeAsk(r, 250);
    }
    rememberTube(r, key);
    tubeMore(r);
    drawTube();
  }
  // Home is always one tap away (Chris, 2026-12-16: "make it so I can always
  // go back home on YouTube in the app and see recommended videos. It's too
  // hard to find videos"). With a video on, the list has two tabs: Home (the
  // TV's own picks, which the TV's page reads behind the video) and Up next.
  // Home is the one it opens on, and the tab he picks stays. The last picks
  // are kept for each room, so Home is never an empty page while new ones
  // load. Under them: videos based on what that room watched last, from the
  // Mini, which also fill Home on a TV with nobody signed in.
  const TUBE_PICKS_S = 86400, TUBE_MORE_S = 600;
  function tubePicks(r) {
    const s = st[r.key];
    if (!s.tubePicks) {
      const kept = (store.get('ytPicks', {}) || {})[r.key];
      s.tubePicks = kept && Array.isArray(kept.videos) && Date.now() - kept.at < TUBE_PICKS_S * 1000 ? kept : {at: 0, videos: []};
    }
    return s.tubePicks.videos;
  }
  function keepTubePicks(r, videos) {
    if (!Array.isArray(videos) || !videos.length) return;
    st[r.key].tubePicks = {at: Date.now(), videos};
    const all = store.get('ytPicks', {}) || {};
    all[r.key] = st[r.key].tubePicks;
    store.set('ytPicks', all);
  }
  async function tubeMore(r) {
    const s = st[r.key], more = s.tubeMore || (s.tubeMore = {at: 0, videos: [], busy: false});
    if (more.busy || Date.now() - more.at < TUBE_MORE_S * 1000) return;
    more.busy = true;
    try {
      const out = await call('/youtube/picks?room=' + r.key, undefined, {timeout: 12000});
      if (out.results && out.results.length) more.videos = out.results;
    } catch { /* the TV's own picks stand alone */ }
    more.at = Date.now(); more.busy = false;
    if (r === room && face === 'tube') drawTube();
  }
  // The video watched last in each room, so an empty Home can offer more
  // like it.
  function rememberTube(r, key) {
    const id = tubePlaying(key), m = st[r.key].media;
    if (!id || !m || !m.title) return;
    const title = m.title.split(' · ')[0].slice(0, 120), last = store.get('ytLast', {}) || {};
    if (last[r.key]?.id === id && last[r.key]?.title === title) return;
    last[r.key] = {id, title};
    store.set('ytLast', last);
  }
  function tubeAsk(r, ms) {
    const t = st[r.key].tube;
    clearTimeout(t.timer);
    if (!t.waits) t.waits = 0;
    t.timer = setTimeout(async () => {
      if (r !== room || !tubeApp() || document.hidden) return;
      const key = t.key, n = ++t.n;
      let list = null;
      try {
        const out = await call(r.api + '/actions', {actions: [{type: 'media', verb: 'list'}]}, {timeout: 9000});
        list = (out && out.list) || null;
      } catch { /* the Mini's own list, below */ }
      if (n !== t.n || key !== t.key) return;
      const videos = Array.isArray(list?.videos) ? list.videos : [];
      keepTubePicks(r, list?.page === 'home' ? videos : list?.home);
      // The TV is reading newer picks behind the video: look again soon.
      const again = Boolean(list?.home_wait) && t.waits < 4;
      if (again) t.waits++;
      // A page still loading has no list yet: two more looks. YouTube's
      // Home with nobody signed in stays empty, so it gets none.
      if (!videos.length && t.tries < 2 && key && !(list && list.page === 'home' && !list.signed)) {
        t.tries++; drawTube(); tubeAsk(r, 1000 * t.tries); return;
      }
      t.list = list || {}; t.videos = videos;
      if (!videos.length) await tubeElse(r, t, key, list);
      if (key !== t.key) return;
      if (r === room) drawTube();
      if (again) tubeAsk(r, 1300);
    }, ms);
  }
  // Nothing to read on the TV's page: a Short, a TV with an older page, or
  // YouTube's empty Home with nobody signed in ("Try searching to get
  // started"). Then the Mini asks YouTube what plays after the video on the
  // TV, or after the one watched last in this room.
  async function tubeElse(r, t, key, list) {
    const now = tubePlaying(key) || list?.playing || '';
    const last = (store.get('ytLast', {}) || {})[r.key];
    const id = now || last?.id;
    if (!id) { t.note = 'Search for something to watch.'; return; }
    try {
      const out = await tubeNext(id);
      t.videos = out.results || [];
      t.head = now ? 'Up next' : 'More like ' + last.title;
      if (!t.videos.length) t.note = out.error || 'Search for something to watch.';
    } catch (e) { t.note = e.message; }
  }
  async function tubeNext(id) {
    if (wifi.open) {
      try {
        const out = await wifiAsk({next: id});
        if (out.ok !== false || 'video' in out) return out;
      } catch { /* the door below */ }
    }
    return call('/youtube/next?v=' + encodeURIComponent(id), undefined, {timeout: 8000});
  }
  function drawTube() {
    const t = here().tube;
    if (!t) return;
    const page = t.list?.page || (t.key === 'home' ? 'home' : tubePlaying(t.key) ? 'watch' : '');
    // Two tabs while the TV is on any page but YouTube's home.
    const two = page !== 'home' && Boolean(t.key), home = !two || here().tubeTab !== 'next', picks = tubePicks(room);
    const other = page === 'watch' || page === 'shorts' ? 'Up next' : page === 'results' ? 'On the TV' : 'This page';
    const tabs = $('#tube-tabs');
    tabs.hidden = !two;
    for (const b of tabs.querySelectorAll('button')) {
      if (b.dataset.tube === 'next') setText(b, other);
      const on = String((b.dataset.tube === 'home') === home);
      if (b.getAttribute('aria-pressed') !== on) b.setAttribute('aria-pressed', on);
    }
    const own = home && picks.length > 0;
    const vids = home && (two || own) ? picks : t.videos || [], big = home;
    const more = home ? (here().tubeMore?.videos || []).filter(v => !vids.some(p => p.id === v.id)) : [];
    setText($('#tube-head'), home ? (own || two || !t.head ? 'Recommended' : t.head) : t.head || other);
    $('#tube-tv').hidden = !(home && two);
    const box = $('#tube-list');
    const key = (home ? 'home' : t.key) + '|' + vids.map(v => v.id + (v.list || '')).join(',');
    if (box.dataset.key !== key) {
      box.dataset.key = key;
      box.classList.toggle('big', big);
      refill(box, vids.slice(0, 40).map((v, i) => ytRow(v, '', i, {list: true, big})));
    }
    const moreBox = $('#tube-more'), moreKey = more.map(v => v.id).join(',');
    if (moreBox.dataset.key !== moreKey) {
      moreBox.dataset.key = moreKey;
      refill(moreBox, more.map((v, i) => ytRow(v, '', i + 6, {list: true, big: true})));
    }
    $('#tube-more-head').hidden = !more.length;
    const busy = t.list === null || (home && Boolean(here().tubeMore?.busy));
    const note = $('#tube-note'), word = vids.length || more.length ? '' : busy ? 'Loading…' : t.note || (home ? 'Search for something to watch.' : '');
    if (note.textContent !== word) note.textContent = word;
    note.hidden = !word;
    // No heading over an empty list.
    $('#tube-head').parentElement.hidden = !vids.length;
  }
  $('#tube-tabs').addEventListener('click', e => {
    const b = e.target.closest('[data-tube]');
    if (!b || b.getAttribute('aria-pressed') === 'true') return;
    here().tubeTab = b.dataset.tube;
    haptic();
    drawTube();
    rise($('#tube-list'));
  });
  // YouTube's home on the TV itself, to pick there with the pointer. It
  // ends the video that is on.
  $('#tube-tv').addEventListener('click', () => {
    if (send({type: 'open', url: 'https://www.youtube.com/'})) { haptic(); pollSoon(350, 1000, 2000, 3500); }
  });

  // Search on the YouTube face: the same list as Home's search, in place of
  // the TV's list while there are words in the box.
  let tubeKind = '';
  function paintTubeSearch() {
    const q = tubeInput.value.trim(), focus = document.activeElement === tubeInput;
    const open = Boolean(q) || (focus && yt.recent.length > 0);
    $('#tube-cancel').hidden = !(q || focus);
    if (tubeFound.hidden === open) {
      tubeFound.hidden = !open; tubeFeed.hidden = open;
      queueMicrotask(() => playSplit(open ? tubeFound : tubeFeed,
        [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}], {duration: 200}));
    }
    if (!open) { tubeKind = ''; return; }
    if (!q) {
      if (tubeKind !== 'recent') { tubeKind = 'recent'; tubeFound.replaceChildren(ytRecentBox()); }
      return;
    }
    if (tubeKind !== 'search') { tubeKind = 'search'; tubeFound.replaceChildren(ytBox()); }
    ytTyped(q);
  }
  function clearTube() {
    tubeInput.value = ''; tubeInput.blur();
    paintTubeSearch();
  }
  // One box holds YouTube's list at a time, from its first focus or letter:
  // Home's lets go of it.
  function tubeTakesYt() {
    if (ytInput === tubeInput) return;
    ytInput = tubeInput; searchKind = ''; searchIn.replaceChildren();
    if (searchBox.value) clearSearch();
  }
  tubeInput.addEventListener('focus', () => {
    tubeTakesYt(); ytPrime(); paintTubeSearch();
  });
  tubeInput.addEventListener('input', () => { tubeTakesYt(); paintTubeSearch(); });
  tubeInput.addEventListener('keydown', e => { if (e.key === 'Escape') clearTube(); });
  // A tap on a recent search takes the focus from the box before its click
  // lands, so an empty sheet waits a moment before it closes.
  tubeInput.addEventListener('blur', () => setTimeout(() => {
    if (tubeInput.value.trim() || tubeFound.contains(document.activeElement) || document.activeElement === tubeInput) return;
    paintTubeSearch();
  }, 250));
  $('#tube-cancel').addEventListener('click', clearTube);
  $('#tube-form').addEventListener('submit', e => {
    e.preventDefault();
    const q = tubeInput.value.trim();
    if (!q) return;
    tubeInput.blur();
    ytLoad(q);
  });

  // ------------------------------------------------- Spotify on the phone
  // Chris, 2026-12-03: "make the spotify app on the remote actually like
  // the mobile spotify app so i can choose songs from my phone and it is
  // organized just like how it is on my phone by song artist album etc".
  // While Spotify is the app on the TV, the Music face is his library:
  // Playlists, Albums, Artists and Songs (his liked songs), with Spotify's
  // search over them. The Mini reads the library from Spotify
  // (homectl/spotlib.py), and a tap plays the pick on the TV's own Spotify
  // page. The song on the TV sits in a small player under the list; a tap
  // on it opens the big player, and Library comes back.
  // The owner's only: the library is his account, so a guest keeps the
  // song's buttons and the pad.
  const spotBox = $('#spot'), spotBody = $('#spot-body'), spotInput = $('#spot-search');
  const SPOT_TABS = [['playlists', 'Playlists'], ['albums', 'Albums'], ['artists', 'Artists'], ['songs', 'Songs']];
  const SPOT_SORTS = [['added', 'Recent'], ['title', 'Title'], ['artist', 'Artist'], ['album', 'Album']];
  const spot = {lib: null, at: 0, loading: false, err: '', open: null, stack: [], songs: null, song: false,
    q: '', found: null, asked: 0, busy: false, drawn: false, marked: null,
    tab: store.get('spotTab', 'playlists'), sort: store.get('spotSort', 'added')};
  if (!SPOT_TABS.some(t => t[0] === spot.tab)) spot.tab = 'playlists';
  if (!SPOT_SORTS.some(t => t[0] === spot.sort)) spot.sort = 'added';
  function spotApp() {
    const s = here(), x = s.status || {};
    return !LOCK && ((s.opening && s.opening.app) || x.app) === 'spotify' && features().has('media');
  }
  const many = (n, word) => Number(n || 0).toLocaleString('en-US') + ' ' + word + (Number(n) === 1 ? '' : 's');
  const rise = node => queueMicrotask(() => playSplit(node, [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}], {duration: 200}));
  function paintSpot() {
    const on = spotApp(), m = here().media, music = Boolean(m && m.kind === 'music');
    if (!on) spot.song = false;
    const song = !on || (spot.song && music), view = $('#song-view');
    if (spotBox.hidden !== song) { spotBox.hidden = song; view.hidden = !song; rise(song ? view : spotBox); }
    $('#song-library').hidden = !on;
    $('#song-pointer').classList.toggle('wide-act', !on);
    $('#spot-mini').hidden = song || !music;
    if (!on) return;
    if (music) {
      put($('#spot-mini-title'), m.title || 'Music');
      put($('#spot-mini-artist'), m.artist || '');
      playIcon($('#spot-mini-play'), m.paused);
      $('#spot-mini-next').disabled = !m.next;
    }
    if (!spot.loading && !spot.err && (!spot.lib || Date.now() - spot.at > 300000)) spotLoad();
    if (!spot.drawn) drawSpot();
    spotMark();
  }
  async function spotLoad() {
    spot.loading = true;
    try {
      // The first read ever fetches every liked song: up to half a minute.
      const out = await call('/spotify/library', undefined, {timeout: 45000});
      const same = spot.lib && spot.lib.at === out.at;
      spot.lib = out; spot.at = Date.now(); spot.err = '';
      spot.loading = false;
      if (!same) { spot.songs = null; if (!spot.open) drawSpot(); }
    } catch (e) {
      spot.loading = false; spot.at = Date.now();
      if (!spot.lib) { spot.err = e.message; drawSpot(); }
    }
  }

  // One row: a picture, a name, a line under it.
  function spotPic(src, cls = '', inside = null) {
    const box = el('span', {class: ('spot-art ' + cls).trim()}, inside);
    if (src) {
      const img = el('img', {alt: '', decoding: 'async', loading: 'lazy', src});
      img.addEventListener('load', () => img.classList.add('in'), {once: true});
      if (img.complete && img.naturalWidth) img.classList.add('in');
      box.append(img);
    }
    return box;
  }
  const spotRow = (pic, name, sub, onclick, {label = '', len = '', song = '', off = false} = {}) =>
    el('button', {type: 'button', class: 'spot-row', role: 'listitem', 'aria-label': label || name, disabled: off,
      data: song ? {song} : {}, onclick}, pic,
      el('span', {class: 'spot-text'}, el('span', {class: 'spot-name'}, name), sub ? el('span', {class: 'spot-sub'}, sub) : null),
      len ? el('span', {class: 'spot-len'}, len) : null);
  const spotList = rows => el('div', {class: 'spot-list glass', role: 'list'}, ...rows);
  const spotHead = text => el('div', {class: 'row-head'}, el('h3', {}, text));
  const playlistRow = p => spotRow(spotPic(p.art), p.name, ['Playlist', p.owner].filter(Boolean).join(' · '),
    () => spotOpen({uri: p.uri, kind: 'playlist', name: p.name, art: p.art, sub: ['Playlist', p.owner].filter(Boolean).join(' · ')}));
  const albumWord = a => (a.kind === 'single' ? 'Single' : a.kind === 'compilation' ? 'Compilation' : 'Album');
  const albumRow = a => spotRow(spotPic(a.art), a.name, [albumWord(a), a.artist, a.year].filter(Boolean).join(' · '),
    () => spotOpen({uri: a.uri, kind: 'album', name: a.name, art: a.art, sub: [albumWord(a), a.artist, a.year].filter(Boolean).join(' · ')}));
  const artistRow = a => spotRow(spotPic(a.art, 'who'), a.name,
    a.songs ? many(a.songs, 'liked song') : a.albums ? many(a.albums, 'saved album') : 'Artist',
    () => spotOpen({uri: a.uri, kind: 'artist', name: a.name, art: a.art, sub: 'Artist'}));
  function songRow(t, v, i) {
    const pic = v && v.kind === 'album' ? spotPic('', '', String(i + 1)) : spotPic(t.art);
    const sub = v && v.sort === 'album' ? [t.album, t.artist].filter(Boolean).join(' · ') : t.artist;
    const b = spotRow(pic, t.name, sub, () => spotPlay(v && v.uri ? v : null, t, undefined, b),
      {label: 'Play ' + t.name + (t.artist ? ' by ' + t.artist : '') + ' on the TV', len: t.ms ? clockOf(t.ms / 1000) : '',
        song: t.name, off: t.playable === false});
    return b;
  }

  // The library's first page: four kinds, one list.
  function spotRoot() {
    const chips = el('div', {class: 'chips', role: 'group', 'aria-label': 'Library'},
      ...SPOT_TABS.map(([k, name]) => el('button', {type: 'button', 'aria-pressed': String(spot.tab === k), onclick: () => {
        if (spot.tab === k) return;
        spot.tab = k; store.set('spotTab', k); drawSpot(); spotBox.scrollTop = 0; rise(spotBody);
      }}, name)));
    const lib = spot.lib;
    if (!lib) {
      return [chips, el('p', {class: 'note centre' + (spot.err ? ' bad' : '')}, spot.err || 'Loading your library…'),
        spot.err ? el('div', {class: 'chips wrap'}, el('button', {type: 'button', onclick: () => { spot.err = ''; drawSpot(); spotLoad(); }}, 'Try again')) : null];
    }
    if (spot.tab === 'songs') return [chips, ...spotView(spotSongs())];
    const liked = spotRow(spotPic('', 'liked', icon('heart', 's22')), 'Liked Songs', 'Playlist · ' + many(lib.liked, 'song'),
      () => { spot.tab = 'songs'; store.set('spotTab', 'songs'); drawSpot(); spotBox.scrollTop = 0; rise(spotBody); });
    const rows = spot.tab === 'albums' ? lib.albums.map(albumRow)
      : spot.tab === 'artists' ? lib.artists.map(artistRow)
      : [liked, ...lib.playlists.map(playlistRow)];
    return [chips, rows.length ? spotList(rows) : el('p', {class: 'note centre'}, 'Nothing saved here yet.')];
  }
  // His liked songs, in the order he picked.
  function spotSongs() {
    if (!spot.songs || spot.songs.sort !== spot.sort)
      spot.songs = {uri: 'liked', kind: 'liked', name: 'Liked Songs', sort: spot.sort, tracks: null, next: 0};
    return spot.songs;
  }
  const spotShows = v => v === spot.open || (!spot.open && !spot.q && spot.tab === 'songs' && v === spot.songs);
  // One list opened: Back and its name, Play and Shuffle, then its songs.
  function spotView(v) {
    const out = [];
    if (v.kind !== 'liked') {
      out.push(el('div', {class: 'spot-head'},
        el('button', {type: 'button', class: 'round', 'aria-label': 'Back', onclick: spotBack}, icon('back', 's22')),
        spotPic(v.art, v.kind === 'artist' ? 'who' : ''),
        el('span', {class: 'spot-text'}, el('span', {class: 'spot-name'}, v.name),
          el('span', {class: 'spot-sub'}, [v.sub, v.total && v.kind !== 'artist' ? many(v.total, 'song') : ''].filter(Boolean).join(' · ')))));
    } else {
      out.push(el('div', {class: 'chips', role: 'group', 'aria-label': 'Order'},
        ...SPOT_SORTS.map(([k, name]) => el('button', {type: 'button', 'aria-pressed': String(spot.sort === k), onclick: () => {
          if (spot.sort === k) return;
          spot.sort = k; store.set('spotSort', k); drawSpot(); spotBox.scrollTop = 0;
        }}, name))));
    }
    const go = (cls, word, glyph, shuffle) => {
      const b = el('button', {type: 'button', class: cls, onclick: () => spotPlay(v, null, shuffle, b)}, icon(glyph, 's20'), word);
      return b;
    };
    out.push(el('div', {class: 'spot-go'}, go('go-play', 'Play', 'play', false), go('go-shuffle', 'Shuffle', 'shuffle', true)));
    if (v.tracks === null) {
      out.push(el('p', {class: 'note centre' + (v.err ? ' bad' : '')}, v.err || 'Loading…'));
      if (v.err) out.push(el('div', {class: 'chips wrap'}, el('button', {type: 'button', onclick: () => { v.err = ''; drawSpot(); }}, 'Try again')));
      else spotFetch(v);
      return out;
    }
    if (v.kind === 'artist' && v.tracks.length) out.push(spotHead('Your liked songs'));
    v.box = spotList(v.tracks.map((t, i) => songRow(t, v, i)));
    out.push(v.box);
    if (v.kind === 'artist') {
      if (v.saved && v.saved.length) out.push(spotHead('Your saved albums'), spotList(v.saved.map(albumRow)));
      if (v.albums && v.albums.length) out.push(spotHead('More by ' + v.name), spotList(v.albums.map(albumRow)));
    } else if (!v.tracks.length) out.push(el('p', {class: 'note centre'}, 'No songs here.'));
    return out;
  }
  async function spotFetch(v) {
    if (v.loading || v.next == null) return;
    v.loading = true;
    try {
      const out = await call('/spotify/tracks?uri=' + encodeURIComponent(v.uri) + '&offset=' + v.next
        + '&sort=' + encodeURIComponent(v.sort || 'added'), undefined, {timeout: 20000});
      const first = v.tracks === null, base = first ? 0 : v.tracks.length, more = out.tracks || [];
      v.tracks = (v.tracks || []).concat(more);
      v.next = out.next ?? null; v.total = out.total;
      if (out.saved) { v.saved = out.saved; v.albums = out.albums || []; }
      if (out.art) v.art = out.art;
      v.loading = false;
      if (!spotShows(v)) return;
      if (first) drawSpot();
      else if (v.box) { v.box.append(...more.map((t, i) => songRow(t, v, base + i))); spot.marked = null; spotMark(); }
    } catch (e) {
      v.loading = false;
      if (v.tracks === null) { v.err = e.message; if (spotShows(v)) drawSpot(); }
    }
  }
  // A long list loads its next songs as the thumb nears its end.
  spotBox.addEventListener('scroll', () => {
    const v = spot.open || (!spot.q && spot.tab === 'songs' ? spot.songs : null);
    if (v && v.tracks && v.next != null && !v.loading && spotBox.scrollTop + spotBox.clientHeight > spotBox.scrollHeight - 700) spotFetch(v);
  }, {passive: true});
  function spotOpen(v) {
    spotInput.blur();
    spot.stack.push({view: spot.open, top: spotBox.scrollTop});
    spot.open = Object.assign({tracks: null, next: 0, sort: 'added'}, v);
    drawSpot(); spotBox.scrollTop = 0; rise(spotBody);
  }
  function spotBack() {
    const was = spot.stack.pop() || {view: null, top: 0};
    spot.open = was.view;
    drawSpot(); spotBox.scrollTop = was.top; rise(spotBody);
  }

  // Search: what he has that matches at once, then Spotify's own answer.
  function spotFound() {
    const q = spot.q.toLowerCase(), lib = spot.lib, f = spot.found, out = [];
    const has = r => (r.name + ' ' + (r.artist || '')).toLowerCase().includes(q);
    const mine = lib ? [...lib.artists.filter(has).slice(0, 3).map(artistRow), ...lib.playlists.filter(has).slice(0, 3).map(playlistRow),
      ...lib.albums.filter(has).slice(0, 3).map(albumRow)] : [];
    if (mine.length) out.push(spotHead('In your library'), spotList(mine));
    if (!f) out.push(el('p', {class: 'note centre'}, 'Searching…'));
    else if (f.err) out.push(el('p', {class: 'note centre bad'}, f.err));
    else {
      const part = (word, rows) => { if (rows.length) out.push(spotHead(word), spotList(rows)); };
      part('Songs', (f.tracks || []).map((t, i) => songRow(t, null, i)));
      part('Artists', (f.artists || []).map(artistRow));
      part('Albums', (f.albums || []).map(albumRow));
      part('Playlists', (f.playlists || []).map(playlistRow));
      if (!mine.length && !['tracks', 'artists', 'albums', 'playlists'].some(k => (f[k] || []).length))
        out.push(el('p', {class: 'note centre'}, 'Nothing found.'));
    }
    return out;
  }
  let spotTimer = 0;
  function spotTyped() {
    const q = spotInput.value.trim();
    $('#spot-cancel').hidden = !(q || document.activeElement === spotInput);
    if (q === spot.q) return;
    spot.q = q; spot.open = null; spot.stack = []; spot.found = null;
    clearTimeout(spotTimer);
    drawSpot(); spotBox.scrollTop = 0;
    if (!q) return;
    spotTimer = setTimeout(async () => {
      const n = ++spot.asked;
      let out;
      try { out = await call('/spotify/search?q=' + encodeURIComponent(q), undefined, {timeout: 10000}); }
      catch (e) { out = {err: e.message}; }
      if (n !== spot.asked || q !== spot.q) return;
      spot.found = out;
      if (!spot.open) drawSpot();
    }, 300);
  }
  spotInput.addEventListener('input', spotTyped);
  spotInput.addEventListener('focus', spotTyped);
  spotInput.addEventListener('blur', () => setTimeout(spotTyped, 200));
  spotInput.addEventListener('keydown', e => { if (e.key === 'Escape') { spotInput.value = ''; spotInput.blur(); spotTyped(); } });
  $('#spot-cancel').addEventListener('click', () => { spotInput.value = ''; spotInput.blur(); spotTyped(); });
  $('#spot-form').addEventListener('submit', e => { e.preventDefault(); spotInput.blur(); });

  function drawSpot() {
    spot.drawn = true;
    spotBody.replaceChildren(...(spot.open ? spotView(spot.open) : spot.q ? spotFound() : spotRoot()).filter(Boolean));
    spot.marked = null;
    spotMark();
  }
  // The song on the TV wears Spotify's green in any list that shows it.
  function spotMark() {
    const m = here().media, title = (m && m.kind === 'music' && m.title) || '';
    if (spot.marked === title) return;
    spot.marked = title;
    for (const b of spotBody.querySelectorAll('.spot-row[data-song]')) b.classList.toggle('on', Boolean(title) && b.dataset.song === title);
  }
  const spotLink = uri => (uri === 'liked' ? 'https://open.spotify.com/collection/tracks'
    : /^spotify:(track|album|artist|playlist):\w+$/.test(uri || '') ? 'https://open.spotify.com/' + uri.split(':').slice(1).join('/') : '');
  // A tap plays the pick on the TV's Spotify page: a song in its list, so
  // the list goes on after it, or a whole list from its top. The TV's page
  // did not answer as a player (not signed in, or still loading): its page
  // for the pick opens on the TV instead, for the pointer to press Play.
  async function spotPlay(v, track, shuffle, btn) {
    if (spot.busy) return;
    const r = room, s = here();
    haptic();
    spot.busy = true;
    if (btn) btn.classList.add('busy');
    try {
      const out = await call('/spotify/play', {room: r.key, uri: v ? v.uri : '', track: track ? track.uri : '',
        sort: (v && v.sort) || 'added', ...(shuffle === undefined ? {} : {shuffle})}, {timeout: 25000});
      if (out.ok === false) throw new Error(failed(out, 'Spotify did not play that.'));
      s.lookUntil = performance.now() + 5500;
      readMediaSoon(900);
    } catch (e) {
      const link = spotLink(track ? track.uri : v && v.uri);
      if (/not ready/.test(e.message) && link && features().has('links') && send({type: 'open', url: link}))
        say('Spotify on the TV is not signed in or still loading. Its page is open there.', true);
      else say(e.message, true);
    } finally {
      spot.busy = false;
      if (btn) btn.classList.remove('busy');
    }
  }
  $('#spot-mini-open').addEventListener('click', () => { spot.song = true; paintFace(); });
  $('#song-library').addEventListener('click', () => { spot.song = false; paintFace(); });
  onPress($('#spot-mini-play'), () => mediaPress('toggle'));
  onPress($('#spot-mini-next'), () => mediaPress('next'));

  // ---------------------------------------------------------------- comments
  // Comments open on the TV: YouTube's panel beside the video, TikTok's or
  // Reels' own (Chris, 2026-10-25: "I want to be able to scroll comments in
  // YouTube, TikTok, whatever the heck"). The pad's scroll lands where the
  // TV's pointer sits, which is over the video, and on TikTok Up and Down
  // are the next clip. So while comments are open, a bar over the player
  // scrolls them, and the pad's scroll and Up and Down do too (send).
  // The phone believes its own press for three seconds: TikTok draws its
  // comments a moment after the press, and a read in that moment says shut.
  const COMMENT_APPS = new Set(['youtube', 'tiktok', 'instagram', 'x']);
  function commentsOn() {
    const s = here();
    return Boolean(s.comments?.open) && COMMENT_APPS.has(s.status?.app) && ['browse', 'tube', 'feed'].includes(face);
  }
  function setComments(open, r = room, hold = 0) {
    st[r.key].comments = {open: Boolean(open), until: hold ? Date.now() + hold : 0};
    if (r === room) paintComments();
  }
  function heardComments(open, r) {
    const c = st[r.key].comments;
    if (typeof open !== 'boolean' || (c && Date.now() < c.until)) return;
    if (Boolean(c?.open) !== open) setComments(open, r);
  }
  function paintComments() {
    const on = commentsOn();
    appear($('#comments-bar'), on);
    const b = $('#np-comments');
    appear(b, here().status?.app === 'youtube' && videoOn());
    b.setAttribute('aria-pressed', String(on));
    $('[data-feed-do="comments"]')?.setAttribute('aria-pressed', String(on));
    paintBack();
  }
  async function commentsToggle() {
    const r = room;
    // Drawn at once; the press's own words correct it.
    const was = commentsOn();
    setComments(!was, r, 3000);
    try {
      const out = await tvAction({type: 'media', verb: 'comments'});
      const msg = out.message || '';
      // The press's own words first: the look after it may come before
      // TikTok has drawn them.
      const open = /\bopen\b/i.test(msg) ? true : /\bclosed\b/i.test(msg) ? false : Boolean(out.comments);
      setComments(open, r, 3000);
      if (msg && !PLAIN.has(msg)) say(msg);
    } catch (e) { setComments(was, r); say(e.message, true); }
  }
  for (const b of $$('[data-comments]')) b.addEventListener('click', commentsToggle);
  // One step is most of the comments box. Steps go one at a time, and the
  // ones asked for meanwhile wait, up to four.
  let commentsOwed = 0, commentsFlying = false, commentsWheeled = 0;
  function commentsStep(n) {
    commentsOwed = Math.max(-4, Math.min(4, commentsOwed + n));
    if (commentsFlying || !commentsOwed) return;
    const r = room, way = commentsOwed > 0 ? 'down' : 'up';
    commentsOwed -= Math.sign(commentsOwed);
    commentsFlying = true;
    call(r.api + '/actions', {actions: [{type: 'media', verb: 'comments_' + way}]}, {timeout: 9000})
      .then(out => { if (out.ok === false) throw new Error(failed(out, 'The comments did not move.')); })
      .catch(e => {
        commentsOwed = 0;
        say(e.message, true);
        if (/no comments are open/i.test(e.message)) setComments(false, r);
      })
      .finally(() => { commentsFlying = false; if (commentsOwed) commentsStep(0); });
  }
  // The pad's scroll: a step for each half screen of it (600 is a screen).
  function commentsWheel(dy) {
    commentsWheeled += Number(dy) || 0;
    while (Math.abs(commentsWheeled) >= 300) {
      const way = Math.sign(commentsWheeled);
      commentsStep(way);
      commentsWheeled -= 300 * way;
    }
  }
  for (const b of $$('[data-comments-go]')) onPress(b, () => commentsStep(b.dataset.commentsGo === 'up' ? -1 : 1), false);

  // The rest of Home: ultra scroll, the screensaver and light sync.
  for (const b of $$('[data-go]')) b.addEventListener('click', () => {
    const what = b.dataset.go, s = here();
    if (what === 'ultra' || what === 'games') {
      const box = $(what === 'ultra' ? '#ultra-start' : '#games-start');
      const other = $(what === 'ultra' ? '#games-start' : '#ultra-start'), open = box.hidden || Boolean(box._leaving);
      // One box at a time. The box drops out of its key, and what stands
      // under it glides out of its way and back.
      goOut(other, 'menu');
      if (open) comeIn(box, 'menu'); else goOut(box, 'menu');
      if (open) {
        // The box opens under the last row, which on a small phone is off the page.
        box.scrollIntoView({block: 'center', behavior: 'smooth'});
      }
      return;
    }
    if (what === 'screensaver') {
      // The living room's P3 says which screensaver it keeps; one that
      // does not say yet (an older page) takes turns, as before.
      const a = s.status?.ambient;
      if (!send(room.key === 'bedroom' ? {type: 'ambient'}
        : a?.saver ? {type: 'standby', scene: a.saver, ...(a.saverWallpaper ? {wallpaper: a.saverWallpaper} : {})}
        : {type: 'standby'})) return;
      if (s.status) saverSaid(true, s);
      shown = ''; paintStatus(); pollSoon(500, 2000);
      return;
    }
    if (what === 'lightsync') {
      if (room.key === 'living' && !mayTakeTv('Light sync')) return;
      if (send({type: 'lightsync'}, true)) { shown = ''; pollSoon(500, 2000); }
    }
  });

  // ------------------------------------------------------------- the games
  // Five games on either TV (livingroom/public/games, design/GAMES.md). The
  // phone names a game and the TV's own machine has the page. While one is
  // up the face is a game pad: the arrows, OK, Pause and the list of games.
  const GAME_NAMES = Object.fromEntries($$('[data-game]').map(b => [b.dataset.game, b.textContent]));
  async function openGame(id) {
    const s = here(), on = s.status?.game;
    if (room.key === 'living' && !on && !mayTakeTv('Games')) return;
    const r = room;
    // Drawn at once: the game pad comes up before the TV has the page.
    if (s.status) s.status = {...s.status, game: id || 'menu', app: null, ultra: null, title: GAME_NAMES[id] || 'Games'};
    if (s.status?.ambient) saverSaid(false, s);
    s.opening = null; s.media = null; s.homeSaid = null; shown = '';
    $('#games-start').hidden = true;
    paintStatus();
    try {
      await tvAction(id ? {type: 'game', id} : {type: 'game'});
    } catch (e) { say(e.message, true); }
    if (r === room) pollSoon(400, 1500);
  }
  for (const b of $$('[data-game]')) b.addEventListener('click', () => openGame(b.dataset.game));
  $('#game-list').addEventListener('click', () => openGame());
  // Smiski Island opens like a game, full screen on the bedroom TV. A
  // guest's page has no such button (server.py strips it).
  GAME_NAMES.island = 'Island';
  $('#open-island')?.addEventListener('click', () => openGame('island'));
  GAME_NAMES.minecraft = 'Minecraft';
  $('#open-minecraft')?.addEventListener('click', () => openGame('minecraft'));
  // 2048 is the real website (play2048.co), opened as an app of either
  // TV, so the face is Browse on the arrow pad and each arrow moves the tiles.
  $('#open-2048')?.addEventListener('click', () => openApp('2048'));

  // ------------------------------------------------------------ island friends
  // Who may play Smiski Island (Settings). An address added here goes on the
  // login's list, and that person can sign in and start a Smiski. A guest's
  // copy of this page has no such part (server.py takes it out).
  function paintFriends(got) {
    const list = $('#friend-list');
    if (!list) return;
    const friends = got.friends || [];
    $('#friend-count').textContent = friends.length ? String(friends.length) : '';
    list.replaceChildren(...friends.map(f => el('div', {class: 'row'}, el('span', {}, f.email),
      f.fixed ? null : el('button', {type: 'button', class: 'pill', 'aria-label': 'Remove ' + f.email,
        onclick: () => friendChange({email: f.email, remove: true}, 'Removed')}, 'Remove'))));
  }
  async function loadFriends() {
    if (!$('#friend-form')) return;
    try { paintFriends(await call('/island-friends')); } catch { /* the list stays as it was */ }
  }
  async function friendChange(body, done) {
    const go = $('#friend-go');
    go.disabled = true;
    try { paintFriends(await call('/island-friends', body)); say(done); return true; }
    catch (e) { say(e.message || 'That did not work.', true); return false; }
    finally { go.disabled = false; }
  }
  $('#friend-form')?.addEventListener('submit', async e => {
    e.preventDefault();
    const box = $('#friend-email'), email = box.value.trim().toLowerCase();
    if (!email) return;
    if (await friendChange({email}, 'Added')) box.value = '';
  });
  // ------------------------------------------------------------ house guests
  // Friends staying over (Settings). An address added here goes on the
  // login's list, and that person gets the living room remote and the
  // welcome tour (web/welcome.html). A guest's copy of this page has no
  // such part (server.py takes it out).
  function paintGuests(got) {
    const list = $('#guest-list');
    if (!list) return;
    list.replaceChildren(...(got.guests || []).map(g => el('div', {class: 'row'},
      el('span', {class: 'lines'}, el('span', {}, g.email), el('span', {class: 'note'}, g.welcomed ? 'Signed in' : 'Not signed in yet')),
      el('button', {type: 'button', class: 'pill', 'aria-label': 'Remove ' + g.email,
        onclick: () => guestChange({email: g.email, remove: true}, 'Removed')}, 'Remove'))));
  }
  async function loadGuests() {
    if (!$('#guest-form')) return;
    try { paintGuests(await call('/house-guests')); } catch { /* the list stays as it was */ }
  }
  async function guestChange(body, done) {
    const go = $('#guest-go');
    go.disabled = true;
    try { paintGuests(await call('/house-guests', body)); say(done); return true; }
    catch (e) { say(e.message || 'That did not work.', true); return false; }
    finally { go.disabled = false; }
  }
  $('#guest-form')?.addEventListener('submit', async e => {
    e.preventDefault();
    const box = $('#guest-email'), email = box.value.trim().toLowerCase();
    if (!email) return;
    if (await guestChange({email}, 'Added')) box.value = '';
  });
  // The invite link (Chris, 2026-11-20: "i just want to give a link to
  // share"). Share makes one when none is live, then hands it to the
  // phone's share sheet. Stop ends it at once.
  let invite = null;
  function paintInvite(got) {
    invite = got?.invite || null;
    const note = $('#invite-note');
    if (!note) return;
    $('#invite-stop').hidden = !invite;
    if (!invite) { note.textContent = '3 days, up to 6 people'; return; }
    const until = new Date(invite.until * 1000).toLocaleString([], {weekday: 'short', hour: 'numeric', minute: '2-digit'});
    note.textContent = `Until ${until} · ${invite.used} of ${invite.most} joined`;
  }
  async function loadInvite() {
    if (!$('#invite-row')) return;
    try { paintInvite(await call('/house-guests/invite')); } catch { /* stays as it was */ }
  }
  $('#guest-share')?.addEventListener('click', async () => {
    try {
      if (!invite) paintInvite(await call('/house-guests/invite', {make: true}));
    } catch (e) { say(e.message || 'That did not work.', true); return; }
    if (!invite) return;
    const url = invite.link, text = "The living room remote at Burse's Apartment.";
    try { if (navigator.share) { await navigator.share({title: 'Jarvis', text, url}); return; } } catch (e) { if (e?.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(url); say('Link copied'); } catch { say(url); }
  });
  $('#invite-stop')?.addEventListener('click', async () => {
    try { paintInvite(await call('/house-guests/invite', {stop: true})); say('Link stopped'); }
    catch (e) { say(e.message || 'That did not work.', true); }
  });

  // Today: the island's own page over the remote, and Back to the pad.
  const islandSheet = $('#island-sheet');
  $('#island-today').addEventListener('click', () => {
    $('#island-frame').src = '/island';
    reveal(islandSheet, true, 'rise');
  });
  $('#island-back').addEventListener('click', () => reveal(islandSheet, false, 'rise'));
  // The map (T029b): the island from above, drawn from web/island-map.js
  // (made from plan.js), on the pad. The pad takes every touch: a tap near a
  // place flies the TV's view there (islandFly), and a drag turns it.
  const islandMap = $('#island-map'), MAP = window.ISLAND_MAP;
  const ISLAND_REACH = 28;   // px from a place's dot that a tap still counts
  function islandFly(x, y) {
    let best = null, near = ISLAND_REACH;
    for (const g of islandMap.querySelectorAll('.spot')) {
      const r = g.querySelector('.dot').getBoundingClientRect(), d = Math.hypot(r.x + r.width / 2 - x, r.y + r.height / 2 - y);
      if (d < near) { near = d; best = g; }
    }
    if (!best) return false;
    send({type: 'island', fly: best.dataset.fly});
    for (const g of islandMap.querySelectorAll('.spot')) g.classList.toggle('flown', g === best);
    return true;
  }
  if (MAP) {
    const NS = 'http://www.w3.org/2000/svg', el = (tag, at) => {
      const n = document.createElementNS(NS, tag);
      for (const k in at) n.setAttribute(k, at[k]);
      return n;
    };
    islandMap.setAttribute('viewBox', MAP.box.join(' '));
    islandMap.append(el('polygon', {class: 'land', points: MAP.shore.map(p => p.join(',')).join(' ')}));
    const [px, pz, pw, pd] = MAP.pier;
    islandMap.append(el('rect', {class: 'land', x: px, y: pz, width: pw, height: pd}));
    for (const p of MAP.places) {
      const g = el('g', {class: 'spot', 'data-fly': p.node, role: 'button', 'aria-label': p.name});
      g.append(el('circle', {class: 'dot', cx: p.x, cy: p.z, r: 1.1}));
      const label = el('text', {x: p.x, y: p.up ? p.z - 2.2 : p.z + 4.6});
      label.textContent = p.name;
      g.append(label);
      islandMap.append(g);
    }
  }
  // Your Smiski's dot (T029c): where /island/state says it is, read again
  // each ISLAND_READ ms while the island face is up, and never when it is
  // not. Out of sight on the ferry, as on the TV.
  const ISLAND_READ = 10000;
  let islandMe = null, islandReading = 0;
  async function islandWhere() {
    clearTimeout(islandReading);
    islandReading = setTimeout(islandWhere, ISLAND_READ);
    let v;
    try { v = await call('/island/state'); } catch { return; }
    if (!MAP || faceNow() !== 'island') return;
    const s = v && v.smiski, at = s && s.state !== 'ferry' && MAP.nodes[s.where];
    if (!at) { islandMe?.remove(); islandMe = null; return; }
    if (!islandMe) {
      const NS = 'http://www.w3.org/2000/svg';
      islandMe = document.createElementNS(NS, 'g');
      islandMe.setAttribute('class', 'me');
      islandMe.append(document.createElementNS(NS, 'circle'), document.createElementNS(NS, 'text'));
      islandMe.firstChild.setAttribute('r', '1.6');
      islandMe.lastChild.setAttribute('y', '-2.6');
      islandMap.append(islandMe);
    }
    islandMe.dataset.where = s.where;
    islandMe.setAttribute('transform', `translate(${at[0]} ${at[1]})`);
    islandMe.lastChild.textContent = s.name || '';
  }
  islandOnFace = on => {
    if (on && !islandReading) islandWhere();
    else if (!on && islandReading) { clearTimeout(islandReading); islandReading = 0; }
  };
  // The pad (T073b): a drag turns the island on the TV, through the
  // island's door (HOW.md "The message door"). At most one look each
  // ISLAND_GAP ms, and the newest is held, so the move that ends a drag
  // always goes. Let go follows the last look. A look is the change since
  // the drag began, with the drag's number (T030b), so the TV moves its
  // camera from where it was circling and never jumps.
  // 20 a second since 2026-10-10 (Chris: "raise the send rate to 20 times a
  // second"): the TV's view follows the finger in half the time. It was 110.
  const ISLAND_GAP = 55;   // a hair over 50 ms, so a late timer never makes 21 in a second
  let islandLook = {turn: 0, tilt: 0, zoom: 1}, islandDrag = 0;
  let islandHeld = null, islandLetGo = false, islandLast = 0, islandTimer = 0, islandGrip = null;
  let stickHeld = null;   // the newest push of the stick (T031b), sent with the next look's turn
  // Two fingers pinch (T030): their spread, and the zoom when they landed.
  const islandFingers = new Map();
  let islandPinch = null, islandTap = null;   // where one finger landed, while it has not moved
  const islandSpread = () => { const [a, b] = [...islandFingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]) || 1; };
  function islandSend() {
    if (islandTimer) return;
    islandTimer = setTimeout(() => {
      islandTimer = 0;
      islandLast = performance.now();
      if (islandHeld) send(islandHeld);
      if (stickHeld) send(stickHeld);
      if (islandLetGo) send({type: 'island', let_go: true});
      islandHeld = stickHeld = null; islandLetGo = false;
    }, Math.max(0, islandLast + ISLAND_GAP - performance.now()));
  }
  const islandPad = $('#island-pad');
  islandPad.addEventListener('pointerdown', e => {
    if (!islandFingers.size) {
      islandLook = {turn: 0, tilt: 0, zoom: 1};
      islandDrag = 1 + Math.floor(Math.random() * 2147483646);   // new after a reload too
      islandTap = [e.clientX, e.clientY];
    } else islandTap = null;
    islandFingers.set(e.pointerId, [e.clientX, e.clientY]);
    islandGrip = [e.clientX, e.clientY];
    if (islandFingers.size === 2) islandPinch = {spread: islandSpread(), zoom: islandLook.zoom};
    try { islandPad.setPointerCapture(e.pointerId); } catch {}
  });
  islandPad.addEventListener('pointermove', e => {
    if (!islandFingers.has(e.pointerId)) return;
    islandFingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (islandTap && Math.hypot(e.clientX - islandTap[0], e.clientY - islandTap[1]) > 10) islandTap = null;
    if (islandPinch && islandFingers.size === 2) {
      // Spread the fingers to come closer, as on a map. The door's range.
      islandLook.zoom = Math.max(0.25, Math.min(4, islandPinch.zoom * islandSpread() / islandPinch.spread));
    } else if (islandFingers.size === 1) {
      islandLook.turn = ((islandLook.turn + (islandGrip[0] - e.clientX) * 0.3) % 360 + 540) % 360 - 180;
      islandLook.tilt = Math.max(-72, Math.min(72, islandLook.tilt + (e.clientY - islandGrip[1]) * 0.2));
      islandGrip = [e.clientX, e.clientY];
    } else return;
    islandHeld = {type: 'island', look: {turn: +islandLook.turn.toFixed(1), tilt: +islandLook.tilt.toFixed(1), zoom: +islandLook.zoom.toFixed(2), drag: islandDrag}};
    islandSend();
  });
  for (const end of ['pointerup', 'pointercancel']) islandPad.addEventListener(end, e => {
    if (!islandFingers.delete(e.pointerId)) return;
    islandPinch = null;
    // The finger that stays drags on from where it is, with no jump.
    const left = [...islandFingers.values()][0];
    if (left) { islandGrip = left; return; }
    islandGrip = null;
    // A tap on a place flies there, and no let go follows to undo it.
    if (e.type === 'pointerup' && islandTap && !islandHeld && islandFly(e.clientX, e.clientY)) { islandTap = null; return; }
    islandTap = null;
    islandLetGo = true;
    islandSend();
  });
  // View (Chris, 2026-10-10: "a control mode where i can zoom in and rotate
  // around the island to view it just like on the website"). The stick and
  // Do go, so the pad is taller. A drag turns the TV's view, two
  // fingers zoom, a tap on a place flies there, and the TV keeps the view
  // (game.js `holdFor`). Reset sends a look with no drag, which is a place:
  // the TV goes back out and circles again. The phone remembers the mode.
  const islandFace = $('.face-island'), islandMode = $('#island-mode'), islandReset = $('#island-reset');
  function islandView(on) {
    islandFace.classList.toggle('viewing', on);
    islandMode.textContent = on ? 'Play' : 'View';
    islandReset.hidden = !on;
    try { localStorage.setItem('island-view', on ? '1' : ''); } catch {}
  }
  islandMode.addEventListener('click', () => { haptic(); islandView(!islandFace.classList.contains('viewing')); });
  islandReset.addEventListener('click', () => { haptic(); send({type: 'island', look: {zoom: 1}}); });
  { let was = ''; try { was = localStorage.getItem('island-view') || ''; } catch {} islandView(was === '1'); }
  // The stick (T031b): the thumb's place from the middle, -1 to 1 each way,
  // with y up as -1 (the door's `steer`). It shares the pad's beat, so a
  // drag and a push together still make at most one of each per gap. The
  // thumb that lifts sends let go, and the knob goes home.
  const stick = $('#island-stick'), knob = stick.querySelector('.knob');
  let stickFinger = null;
  function stickAt(e) {
    const r = stick.getBoundingClientRect(), reach = r.width / 2;
    let x = (e.clientX - r.left - reach) / reach, y = (e.clientY - r.top - reach) / reach;
    const far = Math.hypot(x, y);
    if (far > 1) { x /= far; y /= far; }
    knob.style.translate = `${(x * reach * .55).toFixed(1)}px ${(y * reach * .55).toFixed(1)}px`;
    stickHeld = {type: 'island', steer: {x: +x.toFixed(2), y: +y.toFixed(2)}};
    islandSend();
  }
  stick.addEventListener('pointerdown', e => {
    if (stickFinger !== null) return;
    stickFinger = e.pointerId;
    stick.classList.add('held');
    try { stick.setPointerCapture(e.pointerId); } catch {}
    stickAt(e);
  });
  stick.addEventListener('pointermove', e => { if (e.pointerId === stickFinger) stickAt(e); });
  for (const end of ['pointerup', 'pointercancel']) stick.addEventListener(end, e => {
    if (e.pointerId !== stickFinger) return;
    stickFinger = null;
    stick.classList.remove('held');
    knob.style.translate = '';
    islandLetGo = true;
    islandSend();
  });
  // Do (T031c3): one press a tap. The TV picks what fits the place (life.js
  // `press`), so the phone sends no more than that it was pressed.
  onPress($('#island-do'), () => send({type: 'island', press: true}), false);
  // Hold an arrow to keep it going (golf's aim). OK and Pause go once.
  for (const b of $$('[data-game-key]')) {
    const key = b.dataset.gameKey;
    onPress(b, () => send({type: 'key', key}), key !== 'enter' && key !== 'back');
  }


  // ------------------------------------------------------------ Minecraft
  // Minecraft (Java) on the Mini, played from here (homectl/mcpad.py). A
  // key or button goes down when the thumb lands and up when it lifts, so
  // it can be held, which the other games cannot do. While anything is
  // held the phone sends a beat, and the TV app lets go of all when the
  // beats stop: a phone that drops its line never leaves you walking.
  const mcHeld = new Set();
  let mcLook = [0, 0], mcLookTimer = 0, mcLookLast = 0, mcBeat = 0, mcSlotAt = 1;
  const MC_GAP = 20, MC_SPEED = 2.4, MC_FAR = 0.92, MC_DEAD = 0.35;
  // A pad press goes straight onto the Wi-Fi line, with no wait for the
  // answer to the one before (Chris, 2026-11-08: "too much delay"). The
  // line keeps them in order and the Mini runs them as they come. Off the
  // Wi-Fi they take the ordinary way.
  function mcSend(action) {
    if (room.key === 'bedroom' && wifi.open && wifi.dc && wifi.dc.readyState === 'open') {
      try { wifi.dc.send(JSON.stringify({id: pressId(), room: 'bedroom', actions: [action]})); return; } catch {}
    }
    send(action);
  }
  function mcBeating() {
    if (!mcHeld.size || mcBeat) return;
    mcBeat = setInterval(() => {
      if (mcHeld.size) mcSend({type: 'mc', beat: true});
      else { clearInterval(mcBeat); mcBeat = 0; }
    }, 400);
  }
  function mcLookNow() {
    clearTimeout(mcLookTimer); mcLookTimer = 0;
    if (!mcLook[0] && !mcLook[1]) return;
    mcSend({type: 'mc', look: [+mcLook[0].toFixed(1), +mcLook[1].toFixed(1)]});
    mcLook = [0, 0]; mcLookLast = performance.now();
  }
  function mcSet(what, down) {
    const id = what.key ? 'k:' + what.key : 'b:' + what.button;
    if (down === mcHeld.has(id)) return;
    if (down) mcHeld.add(id); else mcHeld.delete(id);
    mcLookNow();                 // the look so far lands before the press
    mcSend({type: 'mc', ...what, down});
    mcBeating();
  }
  function mcTap(key) { haptic(); mcSet({key}, true); mcSet({key}, false); }
  function mcLetGo() {
    for (const b of $$('.mc-keys .held')) b.classList.remove('held');
    mcStickHome();
    if (!mcHeld.size) return;
    mcHeld.clear();
    mcSend({type: 'mc', let_go: true});
  }
  mcOnFace = on => { if (!on) mcLetGo(); };
  document.addEventListener('visibilitychange', () => { if (document.hidden) mcLetGo(); });
  // The pad: a drag turns the player. Pieces of a drag add up and leave
  // at most every MC_GAP ms, and the TV app spreads each one out.
  const mcPad = $('#mc-look');
  let mcFinger = null, mcAt = null;
  mcPad.addEventListener('pointerdown', e => {
    if (mcFinger !== null) return;
    mcFinger = e.pointerId; mcAt = [e.clientX, e.clientY];
    try { mcPad.setPointerCapture(e.pointerId); } catch {}
  });
  mcPad.addEventListener('pointermove', e => {
    if (e.pointerId !== mcFinger) return;
    const lim = v => Math.max(-400, Math.min(400, v));
    mcLook = [lim(mcLook[0] + (e.clientX - mcAt[0]) * MC_SPEED), lim(mcLook[1] + (e.clientY - mcAt[1]) * MC_SPEED)];
    mcAt = [e.clientX, e.clientY];
    if (!mcLookTimer) mcLookTimer = setTimeout(mcLookNow, Math.max(0, mcLookLast + MC_GAP - performance.now()));
  });
  for (const end of ['pointerup', 'pointercancel']) mcPad.addEventListener(end, e => {
    if (e.pointerId === mcFinger) { mcFinger = null; mcLookNow(); }
  });
  // The stick holds W, A, S and D, and pushed all the way up it runs.
  const mcStick = $('#mc-stick'), mcKnob = mcStick.querySelector('.knob');
  let mcStickFinger = null;
  function mcWalk(want) {
    for (const k of ['w', 'a', 's', 'd', 'control']) mcSet({key: k}, want.has(k));
  }
  function mcStickHome() {
    mcStickFinger = null;
    mcStick.classList.remove('held');
    mcKnob.style.translate = '';
  }
  function mcStickAt(e) {
    const r = mcStick.getBoundingClientRect(), reach = r.width / 2;
    let x = (e.clientX - r.left - reach) / reach, y = (e.clientY - r.top - reach) / reach;
    const far = Math.hypot(x, y);
    if (far > 1) { x /= far; y /= far; }
    mcKnob.style.translate = (x * reach * .55).toFixed(1) + 'px ' + (y * reach * .55).toFixed(1) + 'px';
    const want = new Set();
    if (y < -MC_DEAD) want.add('w');
    if (y > MC_DEAD) want.add('s');
    if (x < -MC_DEAD) want.add('a');
    if (x > MC_DEAD) want.add('d');
    if (-y > MC_FAR) want.add('control');
    mcWalk(want);
  }
  mcStick.addEventListener('pointerdown', e => {
    if (mcStickFinger !== null) return;
    mcStickFinger = e.pointerId;
    mcStick.classList.add('held');
    try { mcStick.setPointerCapture(e.pointerId); } catch {}
    mcStickAt(e);
  });
  mcStick.addEventListener('pointermove', e => { if (e.pointerId === mcStickFinger) mcStickAt(e); });
  for (const end of ['pointerup', 'pointercancel']) mcStick.addEventListener(end, e => {
    if (e.pointerId !== mcStickFinger) return;
    mcStickHome();
    mcWalk(new Set());
  });
  // Break, Place and Jump: down while the finger is on them.
  for (const b of $$('[data-mc-button], [data-mc-key]')) {
    const what = b.dataset.mcButton ? {button: b.dataset.mcButton} : {key: b.dataset.mcKey};
    b.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      haptic(); b.classList.add('held');
      try { b.setPointerCapture(e.pointerId); } catch {}
      mcSet(what, true);
    });
    for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(t, () => {
      b.classList.remove('held'); mcSet(what, false);
    });
    b.addEventListener('contextmenu', e => e.preventDefault());
  }
  // Sneak stays on until it is pressed again: a thumb has other work.
  const mcSneak = $('#mc-sneak');
  mcSneak.addEventListener('click', () => {
    haptic();
    const on = !mcHeld.has('k:shift');
    mcSneak.classList.toggle('held', on);
    mcSet({key: 'shift'}, on);
  });
  for (const b of $$('[data-mc-tap]')) b.addEventListener('click', () => mcTap(b.dataset.mcTap));
  // The hotbar: one of nine slots, picked with its number key.
  for (const b of $$('[data-mc-slot]')) b.addEventListener('click', () => {
    mcSlotAt = (mcSlotAt - 1 + Number(b.dataset.mcSlot) + 9) % 9 + 1;
    $('#mc-slot').textContent = 'Slot ' + mcSlotAt;
    mcTap(String(mcSlotAt));
  });

  // ---------------------------------------------------------- Screensaver
  // While the TV shows its screensaver the phone shows Home, and the top
  // row names the theme. The keyboard's left and right walk the same ring
  // the TV's left and right keys walk (the built-in scenes, then the
  // themes). The TV answers with where it landed.
  const lastTheme = {bedroom: null, living: null};
  const saverName0 = id => (SAVERS.find(x => x[0] === id) || [null, 'Screensaver'])[1];
  const themeLabel = id => /^\d\d-/.test(id) ? id.slice(3).replace(/-/g, ' ').replace(/^./, c => c.toUpperCase())
    : SAVERS.some(x => x[0] === id) ? saverName0(id) : id.replace(/^./, c => c.toUpperCase());
  function saverName() {
    const t = lastTheme[room.key], a = here().status?.ambient;
    return t ? t.name : a?.view ? themeLabel(a.view) : a?.scene ? saverName0(a.scene) : '';
  }
  async function themeStep(step) {
    try {
      const s = here(), out = await tvAction({type: 'theme', step});
      if (out.theme) { lastTheme[room.key] = out.theme; if (s.status) saverSaid(true, s); say(out.theme.name); }
      paintNow();
    } catch (e) { say(e.message, true); }
    pollSoon(300);
  }
  // A hold that opens a sheet must not let its own lift close it: the
  // lift's click lands on the sheet's shade (a scene chip, 2026-10-21).
  // eatLift() eats the click of the touch on the glass now, and a new
  // touch ends it.
  let eatClickUntil = 0, eatOnLift = false;
  const eatLift = () => { eatOnLift = true; eatClickUntil = performance.now() + 10000; };
  window.addEventListener('pointerdown', () => { eatOnLift = false; eatClickUntil = 0; }, true);
  window.addEventListener('pointerup', () => {
    if (eatOnLift) { eatOnLift = false; eatClickUntil = performance.now() + 900; }
  }, true);
  window.addEventListener('click', e => {
    if (performance.now() > eatClickUntil || e.target.closest?.('#wake')) return;
    eatClickUntil = 0; e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  $('#wake').addEventListener('pointerdown', e => { if (e.button === 0) eatLift(); }, true);

  // ------------------------------------------------------ the TV asleep
  // While the TV shows its screensaver, or is off, the TV screen is the
  // theme's picture and one line, "Double tap to wake" (#rest, remote.css).
  // Chris, 2026-10-26: "nothing but the theme and text "double tap to
  // wake"". On 2026-11-03 it went, so he could reach the lights with both
  // TVs asleep. On 2026-11-06 it came back with the bar left in place:
  // "Bring back the tab to wake and just add a feature that allows me to
  // use the menu bar at the bottom still." So the bar (Back, Home, the
  // screens key, the volume and the room key) stays on the picture and
  // works. The top row still steps away. Every move is Framer Motion
  // (web/motion.js).
  const noP3 = () => room.key === 'living' && !here().status?.connected;
  // The bedroom TV is on, but the app that draws its screen is not running
  // on the Mini (homectl/tvos.py APP_OFF). Turning the TV on cannot help, so
  // the page says what is wrong. With the TV off, turning it on comes first.
  const noTvApp = () => room.key === 'bedroom' && here().status?.connected === false && !tvOff();
  function wakeNow() {
    const s = here(), r = room;
    lastTheme[r.key] = null;
    if (s.status?.ambient) saverSaid(false, s);
    paintStatus();
    if (r.key === 'living') call(r.api + '/wake', {}).catch(e => say(e.message, true)).finally(() => pollSoon(200, 1200));
    else { send({type: 'key', key: 'escape'}); pollSoon(400, 1500); }
  }
  function turnOnNow() {
    if (noP3()) { say('Asking the P3 again'); poll(); return; }
    if (noTvApp()) { say('Checking the TV app again'); poll(); return; }
    turnOn();
  }
  onPress($('#wake'), wakeNow);
  $('#turn-on').addEventListener('click', turnOnNow);

  const Fm = window.Motion;
  let rest = 'awake', restRoom = '', restOpen = false;
  let restTap = null, restDown = null, restGen = 0;
  // The power key stays on the wake page, so it does not move with the row.
  const topParts = () => [...$('.top').children].filter(n => n.id !== 'power');
  function paintRest() {
    const open = tvOpen(), sleeping = face === 'off' || face === 'screensaver';
    const next = !open || !sleeping || shown ? 'awake' : face === 'off' ? 'off' : 'saver';
    paintNote(next);
    // The page's first second and a half arrives whole: the face it opens
    // with is a guess, and the TV's first answer can change it.
    const was = rest, first = !restRoom || performance.now() < 1500, otherRoom = restRoom !== room.key;
    const moved = open !== restOpen;
    restRoom = room.key; restOpen = open;
    if (next === was && !otherRoom) return;
    rest = next; restTap = restDown = null;
    // A new room, the page coming up, another screen opened or closed from
    // the bar, or off to the screensaver: it arrives whole.
    if (!Fm || calm.matches || first || otherRoom || moved || document.hidden || (was !== 'awake' && next !== 'awake')) { restAt(next); return; }
    if (was === 'awake') restSleep(next); else restWake();
  }
  // The one line: how to wake it, or what the TV is doing when it is not
  // simply asleep. "Double tap" is a span a letter, so each letter moves.
  function paintNote(kind) {
    if (kind === 'awake') return;
    const note = $('#off-note'), s = here(), lost = noP3(), living = room.key === 'living';
    const waking = kind === 'off' && !lost && tvGoing(s)?.what === 'on';
    const text = kind === 'saver' ? 'Double tap to wake'
      : lost ? (s.err || s.status?.why || 'The living room P3 is not answering. Start Jarvis on its desktop.')
      : noTvApp() ? (s.status.why || 'The bedroom TV app is not answering') + '.'
      : handsOff() ? 'Hands off the TV is on, so the phone cannot turn the TV on. Switch it off in Settings.'
      : waking ? 'Turning on…' : s.tv?.wake === 'failed' ? 'The TV did not turn on. Try its own remote once.'
      : !living && s.tv?.reachable === false && !s.tv?.can_wake ? 'The TV is not answering. It may be unplugged.'
      : 'Double tap to turn on';
    const hint = text.startsWith('Double tap');
    const word = w => el('span', {class: 'word'}, ...[...w].map(c => el('span', {class: 'ch'}, c)));
    if (note.textContent !== text) note.replaceChildren(...(hint ? text.split(' ').flatMap((w, i) => i ? [' ', word(w)] : [word(w)]) : [text]));
    note.classList.toggle('waking', waking);
    note.classList.toggle('hint', hint);
  }
  // A node a move holds: what it had inline, put back when the move ends,
  // or Motion's last frame would beat the stylesheet from then on.
  const restHeld = new Map();
  const HELD = ['transform', 'opacity', 'filter', 'visibility'];
  function letGo(n) {
    const had = restHeld.get(n);
    if (!had) return;
    restHeld.delete(n);
    HELD.forEach((p, i) => had[i] ? n.style.setProperty(p, had[i]) : n.style.removeProperty(p));
  }
  // One Framer Motion spring on each node, bounce 0 unless asked. seen
  // keeps a node on screen while it leaves, when the stylesheet has
  // already hidden it.
  function fm(nodes, frames, {seen = false, delay = 0, ...how} = {}) {
    nodes = nodes.filter(n => n && n.animate);
    if (!Fm) return;
    const gen = restGen;
    nodes.forEach((n, i) => {
      if (!restHeld.has(n)) restHeld.set(n, HELD.map(p => n.style.getPropertyValue(p)));
      if (seen) n.style.visibility = 'visible';
      const go = {type: Fm.spring, bounce: 0, ...how, delay: typeof delay === 'function' ? delay(i, nodes.length) : delay};
      Fm.animate(n, frames, {...go, opacity: {...go, bounce: 0}}).then(() => { if (gen === restGen) letGo(n); });
    });
  }
  function restStill() {
    restGen++;
    for (const n of restHeld.keys()) for (const a of n.getAnimations()) a.cancel();
    [...restHeld.keys()].forEach(letGo);
  }
  function restAt(kind) {
    restStill();
    body.dataset.rest = kind;
    body.classList.toggle('resting', kind !== 'awake');
  }
  // Home's rows, top to bottom. A row that holds glass gives its glass
  // pieces instead (faders): glass in a fading box goes clear.
  function homeRows() {
    const out = [], add = n => { if (n && !n.hidden && n.getClientRects().length) out.push(...faders(n)); };
    add($('#search-form'));
    for (const n of $('#home-body').children) {
      if (n.matches('.app-grid')) for (const t of [...n.children].slice(0, 18)) add(t);
      else add(n);
    }
    return out.slice(0, 32);
  }
  const middle = n => { const r = n.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}; };
  const letters = () => [...$('#off-note').querySelectorAll('.ch')];
  const toHome = n => { const h = middle($('#home-key')), m = middle(n); return {x: h.x - m.x, y: h.y - m.y}; };
  const tvBox = () => $('[data-panel="tv"]');
  // Sleep: Home's page and the top row lift off, the picture leans in, and
  // the words rise out of the Home key in the bar, the middle letters first.
  function restSleep(kind) {
    const chars = letters(), from = chars.map(toHome);
    restAt(kind);
    fm([tvBox()], {transform: ['none', 'translateY(18px) scale(.97)'], opacity: [1, 0]}, {seen: true, visualDuration: .34});
    fm(topParts(), {transform: ['none', 'translateY(-16px)'], opacity: [1, 0]}, {seen: true, visualDuration: .36, delay: Fm.stagger(.03)});
    fm([$('.wall')], {transform: ['none', 'scale(1.04)']}, {visualDuration: 1.8});
    const out = Fm.stagger(.022, {from: 'center', startDelay: .2});
    chars.forEach((c, i) => fm([c], {transform: [`translate(${from[i].x}px, ${from[i].y}px) scale(.2)`, 'none'],
      opacity: [0, 1, 1], filter: ['blur(4px)', 'blur(0px)']}, {visualDuration: .6, bounce: .15, delay: out(i, chars.length)}));
    if (!chars.length) fm([$('#off-note')], {transform: ['translateY(10px)', 'none'], opacity: [0, 1]}, {visualDuration: .6, delay: .2});
  }
  // Wake: the words gather into the Home key, Home gives a small bounce,
  // the top row drops in, Home's rows rise, and the picture settles back.
  function restWake() {
    const chars = letters(), note = $('#off-note');
    restAt('awake');
    const to = chars.map(toHome);
    const gather = Fm.stagger(.014, {from: 'center'});
    chars.forEach((c, i) => fm([c], {transform: ['none', `translate(${to[i].x}px, ${to[i].y}px) scale(.2)`],
      opacity: [1, 1, 0], filter: ['blur(0px)', 'blur(3px)']}, {seen: true, visualDuration: .42, delay: gather(i, chars.length)}));
    if (!chars.length) fm([note], {transform: ['none', 'translateY(-8px)'], opacity: [1, 0]}, {seen: true, visualDuration: .35});
    fm([$('#off-note')], {opacity: [1, 1]}, {seen: true, visualDuration: .6});
    fm([$('.wall')], {transform: ['scale(1.04)', 'none']}, {visualDuration: 1.2});
    fm([$('#home-key')], {transform: ['scale(1)', 'scale(1.12)', 'scale(1)']}, {visualDuration: .5, bounce: .25, delay: .22});
    fm(topParts(), {transform: ['translateY(-20px)', 'none'], opacity: [0, 1]}, {visualDuration: .5, bounce: .12, delay: Fm.stagger(.05, {startDelay: .24})});
    if (faceWant === 'home') homeRows().forEach((n, i) => fm([n], {transform: ['translateY(28px) scale(.96)', 'none'], opacity: [0, 1],
      ...(n.matches('.glass') || n.querySelector('.glass') ? {} : {filter: ['blur(6px)', 'blur(0px)']})},
      {visualDuration: .55, bounce: .1, delay: Math.min(.66, .34 + i * .028)}));
  }
  // Two taps within 0.4 s and 48 px of each other are a double tap. It
  // acts when the second finger goes down, and that touch's click is eaten
  // (eatLift), so the app that comes up under the finger does not open.
  // The bar lies over #rest, so its keys take their own taps.
  const restBox = $('#rest');
  restBox.addEventListener('pointerdown', e => {
    if (rest === 'awake' || e.button !== 0 || e.target.closest('button')) return;
    const at = {x: e.clientX, y: e.clientY, t: performance.now()}, prev = restTap;
    restDown = at;
    if (!prev || at.t - prev.t > 400 || Math.hypot(at.x - prev.x, at.y - prev.y) > 48) return;
    restTap = restDown = null;
    eatLift(); haptic();
    if (rest === 'saver') wakeNow(); else turnOnNow();
  });
  restBox.addEventListener('pointerup', e => {
    const d = restDown; restDown = null;
    if (!d || rest === 'awake') return;
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) < 12 && performance.now() - d.t < 500) {
      restTap = d;
      if (!calm.matches) fm(letters(), {transform: ['none', 'translateY(-6px)', 'none']}, {type: null, duration: .42, ease: 'easeInOut', delay: Fm?.stagger(.018)});
    } else restTap = null;
  });
  restBox.addEventListener('pointercancel', () => { restDown = null; });

  // ------------------------------------------------------------- scenes
  // One button for an evening (homectl/remote_scenes.py): a look, an app and
  // a sleep timer. The Mini runs each part with the calls the buttons make.
  // A long press on a scene opens it to change.
  let scenesRead = false;
  async function loadScenes() {
    try {
      const out = await call('/remote/scenes');
      sceneList = out.scenes || [];
      scenesRead = true;
    } catch { /* keep the list the page came with */ }
    paintSceneChips();
    if (panel === 'settings') paintSceneList();
  }
  let sceneKey = '';
  function paintSceneChips() {
    const list = sceneList.filter(sc => sc.room === room.key);
    const key = JSON.stringify([room.key, list]);
    if (key === sceneKey) return;
    sceneKey = key;
    const chips = list.map(sc => {
      const b = el('button', {type: 'button', class: 'chip-btn', 'aria-label': 'Start ' + sc.name},
        icon('sparkle', 's18'), sc.name);
      let holdTimer = 0, held = false;
      let from = null;
      b.addEventListener('pointerdown', e => { held = false; from = {x: e.clientX, y: e.clientY}; holdTimer = setTimeout(() => { held = true; haptic('strong'); eatLift(); editScene(sc); }, 520); });
      // A slide along the row is no hold (see appTile).
      b.addEventListener('pointermove', e => { if (from && Math.hypot(e.clientX - from.x, e.clientY - from.y) > 10) clearTimeout(holdTimer); });
      for (const t of ['pointerup', 'pointercancel', 'pointerleave']) b.addEventListener(t, () => clearTimeout(holdTimer));
      b.addEventListener('click', e => { if (held) { e.preventDefault(); return; } runScene(sc, b); });
      b.addEventListener('contextmenu', e => e.preventDefault());
      return b;
    });
    // With no scenes yet the chip says what it makes.
    chips.push(list.length
      ? el('button', {type: 'button', class: 'add', 'aria-label': 'New scene', onclick: () => editScene(null)}, icon('plus', 's18 heavy'))
      : el('button', {type: 'button', class: 'chip-btn', onclick: () => editScene(null)}, icon('plus', 's18 heavy'), 'New scene'));
    $('#scene-chips').replaceChildren(...chips);
  }
  async function runScene(sc, b) {
    const s = st[sc.room];
    b?.classList.add('busy');
    if (sc.app && sc.room === room.key) { s.opening = {app: sc.app, until: Date.now() + 9000}; s.media = null; shown = ''; paintStatus(); }
    try {
      const out = await call('/remote/scenes/run', {id: sc.id}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, sc.name + ' did not finish.'));
      say(out.message || sc.name + ' is on');
    } catch (e) { s.opening = null; say(e.message, true); }
    finally { b?.classList.remove('busy'); pollSoon(200, 1500, 4000); if (panel === 'lights') loadLights(); }
  }

  // ------------------------------------------------------------- typing
  // Type on the TV: each letter goes to the TV as it is typed, and a letter
  // deleted here is deleted there, so the two boxes say the same thing.
  // Enter presses the TV's Enter. Ask Jarvis sends the whole request at the
  // end, as before.
  let typed = '';
  // A typed press, marked with what the TV's box holds after it.
  function sendTyped(action, after) {
    if (!send(action)) return false;
    typedAfter.set(action, {round: typedRound, text: after});
    return true;
  }
  // A new box on both sides: a new card, Enter, the other target.
  function typedFresh() { typed = ''; tvTyped = ''; typedRound++; }
  function setTypeTo(next) {
    const was = typeTo;
    typeTo = next === 'jarvis' ? 'jarvis' : 'tv';
    for (const b of $$('[data-target]')) b.setAttribute('aria-pressed', String(b.dataset.target === typeTo));
    const jarvis = typeTo === 'jarvis', box = $('#type-text');
    $('#type-title').textContent = jarvis ? 'Ask Jarvis' : 'Type on the TV';
    $('#type-label').textContent = jarvis ? 'A request for Jarvis' : 'Text for the TV';
    box.placeholder = jarvis ? 'Open Netflix, lights to 30 percent…' : 'Letters show on the TV as you type';
    appear($('#tv-tools'), !jarvis);
    appear($('#jarvis-tools'), jarvis);
    if (was !== typeTo) {
      // A request half written for Jarvis never lands on the TV, and the
      // other way round.
      box.value = ''; typedFresh();
      play($(jarvis ? '#jarvis-tools' : '#tv-tools'), [{opacity: 0, transform: 'translateY(6px)'}, {opacity: 1, transform: 'none'}], {duration: 260});
      play($('#type-title'), [{opacity: .2}, {opacity: 1}], {duration: 220});
    }
  }
  for (const b of $$('[data-target]')) b.addEventListener('click', () => { setTypeTo(b.dataset.target); $('#type-text').focus(); });
  $('#typing-done').addEventListener('click', () => show('tv'));

  // What changed since the TV last heard: the start both share stays, the
  // TV deletes the rest of its text, then types the new end. Counted in
  // characters, not in UTF-16 halves, so an emoji is one Delete.
  function syncTyped() {
    if (typeTo !== 'tv') return;
    const now = $('#type-text').value;
    if (now === typed) return;
    const a = Array.from(typed), b = Array.from(now);
    let same = 0;
    while (same < a.length && same < b.length && a[same] === b[same]) same++;
    // Presses made together ride one request, 32 to a trip. `typed` moves
    // only as far as the presses that went.
    const gone = Math.min(a.length - same, 100), add = b.slice(same).join('');
    for (let i = 1; i <= gone; i++) {
      const after = a.slice(0, a.length - i).join('');
      if (!sendTyped({type: 'key', key: 'backspace'}, after)) return;
      typed = after;
    }
    if (add && sendTyped({type: 'text', text: add}, typed + add)) typed += add;
  }
  const typeBox = $('#type-text');
  typeBox.addEventListener('input', e => { if (!e.isComposing) syncTyped(); });
  typeBox.addEventListener('compositionend', syncTyped);
  typeBox.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#type-form').requestSubmit(); }
  });
  $('#type-form').addEventListener('submit', async e => {
    e.preventDefault();
    const input = $('#type-text');
    if (typeTo === 'tv') {
      // Whatever is still in flight goes first, then Enter.
      syncTyped();
      send({type: 'key', key: 'enter'});
      input.value = ''; typedFresh();
      pollSoon(600, 2000);
      return;
    }
    const text = input.value;
    if (!text.trim()) return;
    const buttons = $$('#type-form [type="submit"]');
    for (const b of buttons) b.disabled = true;
    try {
      const out = await ordered(room.api + '/command', {text});
      if (out.ok === false) throw new Error(failed(out, 'That did not work.'));
      if (input.value === text) input.value = '';
      const msg = out.message || out.say || '';
      say(msg && !PLAIN.has(msg) ? msg : 'Done');
      pollSoon(300, 1500);
      if (out.lights || /light/i.test(text)) setTimeout(() => loadLights(), 900);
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

  // A floor lamp holds three bulbs, and the list shows it as one light: on
  // when any bulb is on, as bright as its brightest bulb. A change goes to
  // the lamp by name, and the room sets all three (homectl/lamps.py).
  function rowsOf(list) {
    const out = [], lamps = new Map();
    for (const l of list) {
      if (!l.group) { out.push(l); continue; }
      let row = lamps.get(l.group);
      if (!row) { row = {name: l.group, room: l.room, supports: l.supports, bulbs: []}; lamps.set(l.group, row); out.push(row); }
      row.bulbs.push(l);
    }
    // Two lamps stand either side of the TV. One row sets both.
    if (lamps.size > 1) {
      const first = [...lamps.values()][0];
      const pair = {name: 'the lamps', room: first.room, supports: first.supports, pair: true,
        bulbs: [...lamps.values()].flatMap(row => row.bulbs)};
      lamps.set(pair.name, pair);
      out.unshift(pair);
    }
    for (const row of lamps.values()) {
      row.bulbs.sort((a, b) => place(a) - place(b));
      row.local = row.bulbs.every(b => b.local);
      const up = row.bulbs.filter(b => b.reachable !== false), lit = up.filter(b => b.on);
      const first = lit[0] || up[0] || row.bulbs[0];
      row.reachable = up.length > 0;
      row.on = lit.length > 0;
      row.brightness = lit.length ? Math.max(...lit.map(b => b.brightness || 0)) : first.brightness;
      if (first.color_temp) row.color_temp = first.color_temp;
      else if (first.color) row.color = first.color;
    }
    // The lamps first: they are most of the room's light.
    return out.sort((a, b) => Boolean(b.pair) - Boolean(a.pair) || Boolean(b.bulbs) - Boolean(a.bulbs));
  }
  // Where a bulb sits in its lamp, from its name.
  const place = b => Math.max(0, ['top', 'middle', 'bottom'].findIndex(w => new RegExp(w + '$', 'i').test(b.name)));
  // One lamp's bulbs from top to bottom (the first lamp's, for both lamps).
  const stack = l => { const g = (l.bulbs || [])[0]?.group; return (l.bulbs || []).filter(b => b.group === g); };
  // The colour a row's bar wears: a lamp shows its bulbs as a gradient.
  const barColour = l => {
    const lit = stack(l).filter(b => b.on && b.reachable !== false);
    // A white foot under colours is drawn as the tiles draw it.
    const mixed = lit.some(b => b.color_temp) && lit.some(b => !b.color_temp);
    const hex = b => mixed && b.color_temp ? stopHex(b.color_temp + 'k') : lightHex(b);
    return lit.length > 1 ? `linear-gradient(90deg, ${lit.map(b => rgba(hex(b), 0.66)).join(', ')})` : rgba(lightHex(lit[0] || l), 0.66);
  };
  const hasLamps = () => here().rows.some(l => l.bulbs);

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
    else if (r === room) paintHomeLooks();
    loadShows(r);
    loadVideoSync(r);
  }
  async function loadLooks(r = room) {
    const s = st[r.key];
    try {
      const got = await call('/presets?room=' + encodeURIComponent(r.lights));
      s.looks = Array.isArray(got) ? got : got.presets || [];
    } catch (e) { say('The looks did not load: ' + e.message, true); }
    if (r === room && panel === 'lights') paintLooks();
    else if (r === room) paintHomeLooks();
  }
  let reread = 0;
  const rereadSoon = (ms = 900) => { clearTimeout(reread); const r = room; reread = setTimeout(() => loadLights(r), ms); };

  async function setLight(l, patch) {
    const r = room;
    // Drawn at once, then read back: the room has the last word.
    for (const t of [l, ...(l.bulbs || [])]) {
      Object.assign(t, patch);
      if (patch.color) delete t.color_temp;
      if (patch.color_temp) delete t.color;
    }
    st[r.key].scene = null;
    if (r === room) { paintLights(); paintLooks(); }
    try {
      const out = await call('/set', {name: l.name, room: r.lights, strict: true, quick: true, ...patch}, {timeout: 30000});
      if (out.ok === false) say(failed(out, shortName(l.name) + ' did not answer.'), true);
    } catch (e) { say(e.message, true); }
    rereadSoon();
  }
  // While a finger drags: the newest value only, one request at a time, so
  // the room is never sent more than it can take. A lamp bulb answers in
  // about half a second (Matter), and that sets the pace.
  const live = {busy: false, next: null};
  function liveSet(l, patch) {
    for (const t of [l, ...(l.bulbs || [])]) {
      Object.assign(t, patch);
      if (patch.color) delete t.color_temp;
      if (patch.color_temp) delete t.color;
    }
    st[room.key].scene = null;
    if (!l.local) return;                 // a light on Govee's cloud waits for the finger to lift
    live.next = {name: l.name, lights: room.lights, patch};
    if (live.busy) return;
    live.busy = true;
    (async () => {
      while (live.next) {
        const n = live.next; live.next = null;
        try { await call('/set', {name: n.name, room: n.lights, strict: true, quick: true, ...n.patch}, {timeout: 15000}); } catch { /* the lift sends it again */ }
      }
      live.busy = false;
    })();
  }
  // The last value of a drag, sent after any live one still on its way.
  async function sendLast(l, patch) {
    live.next = null;
    for (let i = 0; live.busy && i < 40; i++) await new Promise(r => setTimeout(r, 50));
    return setLight(l, patch);
  }
  async function setGradient(l, g) {
    const r = room;
    for (const b of l.bulbs || []) {
      const stop = g.stops[Math.min(place(b), g.stops.length - 1)];
      b.on = true;
      if (stopK(stop)) { b.color_temp = stopK(stop); delete b.color; } else { b.color = stop; delete b.color_temp; }
    }
    st[r.key].scene = null;
    if (r === room) { paintLights(); paintLooks(); }
    try {
      const out = await call('/set', {name: l.name, room: r.lights, strict: true, gradient: g.stops}, {timeout: 30000});
      if (out.ok === false) say(failed(out, shortName(l.name) + ' did not answer.'), true);
    } catch (e) { say(e.message, true); }
    rereadSoon();
  }
  // All off on Lights and on Home.
  for (const b of [$('#all-lights'), $('#home-all-lights')]) b.addEventListener('click', async () => {
    haptic();
    const r = room, s = here(), on = !s.lights.some(l => l.on);
    // The lamp plug stays on: it is the bulbs' power (lights.feeds_lamps).
    for (const l of s.lights) if (l.reachable !== false && !(hasLamps() && isPlug(l) && !on)) l.on = on;
    s.scene = null;
    paintLights(); paintLooks();
    try {
      const out = await call('/set', {name: 'all', on, room: r.lights, strict: true}, {timeout: 30000});
      if (out.ok === false) say(failed(out, 'Not every light answered.'), true);
    } catch (e) { say(e.message, true); }
    rereadSoon();
    // Off near a sunrise skips the alarm, so its card may say something new.
    if (r.key === 'bedroom') readWake();
  });

  // A finger is on a row. The rows are drawn again on every read of the room,
  // and a row swapped under a finger loses the tap, so the list waits.
  let dragging = false, rowHeld = false, rowsStale = false;
  // The tap's click comes after the finger lifts, so the redraw waits for it too.
  const rowFree = () => { rowHeld = false; if (rowsStale) setTimeout(() => { if (!rowHeld && rowsStale) { rowsStale = false; paintLights(); } }, 300); };
  function lightRow(l) {
    const s = here(), plug = isPlug(l), on = Boolean(l.on), quiet = l.reachable === false;
    const name = plug && hasLamps() ? 'Lamp plug' : shortName(l.name), picked = s.pick === l.name;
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
    const fill = el('span', {class: 'fill', style: {transform: `scaleX(${level / 100})`, background: barColour(l)}});
    const valEl = el('span', {class: 'val'}, val);
    const bulb = el('button', {type: 'button', class: 'bulb', 'aria-pressed': String(on),
      'aria-label': (on ? 'Turn off ' : 'Turn on ') + name,
      onclick: e => { e.stopPropagation(); haptic(); pick(); setLight(l, {on: !on}); }}, icon('bulb', 's18'));
    const row = el('div', {class: 'bar-light' + (on ? ' on' : '') + (quiet ? ' quiet' : '') + (picked ? ' picked' : ''),
      data: {light: l.name, level: String(level)}, role: 'slider', tabindex: '0', 'aria-label': name + ' brightness',
      'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(level), 'aria-valuetext': val},
    fill, bulb, el('span', {class: 'label'}, name), valEl);
    let id = null, x0 = 0, v0 = 0, v = 0, moved = false;
    const draw = n => {
      fill.style.transform = `scaleX(${n / 100})`; valEl.textContent = n ? n + '%' : 'Off';
      row.classList.toggle('on', n > 0); row.setAttribute('aria-valuenow', String(n)); row.dataset.level = String(n);
    };
    row.addEventListener('pointerdown', e => {
      if (e.target.closest('.bulb') || id !== null) return;
      id = e.pointerId; x0 = e.clientX; v0 = v = level; moved = false; rowHeld = true;
    });
    row.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      const dx = e.clientX - x0;
      if (!moved && Math.abs(dx) < 6) return;
      if (!moved) { moved = true; dragging = true; row.classList.add('dragging'); row.setPointerCapture?.(id); }
      v = Math.max(1, Math.min(100, Math.round(v0 + dx / row.clientWidth * 100)));
      draw(v);
      liveSet(l, {on: true, brightness: v});
    });
    row.addEventListener('pointerup', e => {
      if (e.pointerId !== id) return;
      id = null; dragging = false; row.classList.remove('dragging');
      if (moved) { haptic(); sendLast(l, {on: true, brightness: v}); }
      rowFree();
    });
    // A tap opens the light's colour. It waits for the click: a sheet opened
    // when the finger lifts takes that same tap's click on its shade, and
    // closes again at once.
    row.addEventListener('click', e => {
      if (moved || e.target.closest('.bulb')) return;
      haptic(); pick(); openSheet($('#colour'));
    });
    row.addEventListener('pointercancel', e => {
      if (e.pointerId !== id) return;
      id = null; dragging = false; row.classList.remove('dragging');
      if (moved) draw(level);     // slides back, by the CSS transition
      rowFree();
    });
    row.addEventListener('keydown', e => {
      if (e.key === 'Enter') { pick(); openSheet($('#colour')); return; }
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
    const s = here(), list = s.rows = rowsOf(s.lights);
    if (!list.some(l => l.name === s.pick)) s.pick = (list.find(l => !isPlug(l) && l.on) || list.find(l => !isPlug(l)) || list[0])?.name || null;
    // Rows are rebuilt on every read of the room. A level that changed
    // slides from the old one, so a tap on a bulb or All off reads as the
    // bar moving, not as the row being swapped.
    const box = $('#light-list');
    const levels = new Map([...box.children].map(r => [r.dataset.light, r.dataset.level]));
    // The two floor lamps are the Lamps card, which opens every bulb. They
    // are not rows here as well.
    if (rowHeld) rowsStale = true;
    else {
      refill(box, list.filter(l => !l.bulbs).map(lightRow));
      for (const r of box.children) {
        const was = levels.get(r.dataset.light), now = r.dataset.level;
        if (was == null || now == null || was === now) continue;
        play(r.querySelector('.fill'), [{transform: `scaleX(${was / 100})`}, {transform: `scaleX(${now / 100})`}], {duration: 380});
      }
    }
    const anyOn = list.some(l => l.on);
    $('#all-lights').textContent = anyOn ? 'All off' : 'All on';
    $('#all-lights').disabled = !list.length;
    $('#lights-note').textContent = s.lightsErr ? s.lightsErr : s.lightsRead && !list.length ? 'No lights reported in the ' + room.name.toLowerCase() + '.' : '';
    $('#lights-note').classList.toggle('bad', Boolean(s.lightsErr));
    paintSwatches();
    paintLookLine();
    paintLampsCard();
    paintLamps();
    if (lampsBox.open) lpPaintMine();
  }
  // ---- colour: gradients for a lamp, a bar for any colour, a bar for any
  // white, and a dozen colours one tap away.
  const hexHue = hex => {
    const n = parseInt(hex, 16), r = (n >> 16) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
    const max = Math.max(r, g, b), d = max - Math.min(r, g, b);
    if (!d) return null;
    const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return (h * 60 + 360) % 360;
  };
  const hueHex = h => {
    const f = n => { const k = (n + h / 60) % 6; return Math.round(255 * (1 - Math.max(0, Math.min(k, 4 - k, 1)))); };
    return [f(5), f(3), f(1)].map(v => v.toString(16).padStart(2, '0')).join('');
  };
  // The hue bar's colours, in the order remote.css draws them.
  const HUE_STOPS = [0, 37, 60, 137, 180, 218, 264, 316, 360];
  const hueAt = f => { const x = f * (HUE_STOPS.length - 1), i = Math.min(HUE_STOPS.length - 2, Math.floor(x)); return HUE_STOPS[i] + (HUE_STOPS[i + 1] - HUE_STOPS[i]) * (x - i); };
  const atHue = h => { for (let i = 0; i < HUE_STOPS.length - 1; i++) if (h <= HUE_STOPS[i + 1]) return (i + (h - HUE_STOPS[i]) / (HUE_STOPS[i + 1] - HUE_STOPS[i])) / (HUE_STOPS.length - 1); return 1; };
  const K_MIN = 2700, K_MAX = 6500;
  // A white reads as its warmth to the nearest 100, as a gradient's stop does.
  const wearing = l => { const one = stack(l); return one.length ? one.map(b => !b.on ? '' : b.color_temp ? Math.round(b.color_temp / 100) * 100 + 'k' : (b.color || '').toLowerCase()) : null; };
  const picked = () => here().rows.find(x => x.name === here().pick);
  // A bulb reads back a colour a little off the one it was sent, so a
  // gradient is "on" when each bulb is close to its stop.
  const sameStop = (stop, worn) => {
    if (!worn || Boolean(stopK(stop)) !== Boolean(stopK(worn))) return false;
    if (stopK(stop)) return Math.abs(stopK(stop) - stopK(worn)) <= 200;
    const a = parseInt(stop, 16), b = parseInt(worn, 16);
    return [16, 8, 0].every(n => Math.abs(((a >> n) & 255) - ((b >> n) & 255)) <= 24);
  };
  const hasGradient = (l, g) => { const now = wearing(l) || []; return g.stops.length === now.length && g.stops.every((stop, i) => sameStop(stop, now[i])); };
  const gradTile = (g, pick) => el('button', {type: 'button', class: 'grad', 'aria-label': g.label, 'aria-pressed': 'false', data: {grad: g.label},
    style: {'background-image': `linear-gradient(180deg, ${g.stops.map(c => '#' + stopHex(c)).join(', ')})`}, onclick: pick}, el('span', {class: 'n'}, g.label));

  function track(node, read, patchOf) {
    let id = null, f = 0;
    const at = e => { const r = node.getBoundingClientRect(); return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)); };
    const show = () => { const p = patchOf(f); node.style.setProperty('--at', (f * 100) + '%'); node.style.setProperty('--shown', '1'); node.style.setProperty('--knob', '#' + (p.color || kelvinHex(p.color_temp))); return p; };
    node.addEventListener('pointerdown', e => {
      const l = picked();
      if (!l || id !== null) return;
      id = e.pointerId; dragging = true; node.classList.add('dragging');
      try { node.setPointerCapture?.(id); } catch { /* a pointer that is already gone */ }
      f = at(e); liveSet(l, {on: true, ...show()});
    });
    node.addEventListener('pointermove', e => {
      const l = picked();
      if (e.pointerId !== id || !l) return;
      f = at(e); liveSet(l, {on: true, ...show()});
    });
    const end = (e, send) => {
      if (e.pointerId !== id) return;
      id = null; dragging = false; node.classList.remove('dragging');
      const l = picked();
      if (send && l) { haptic(); sendLast(l, {on: true, ...patchOf(f)}); } else paintSwatches();
    };
    node.addEventListener('pointerup', e => end(e, true));
    node.addEventListener('pointercancel', e => end(e, false));
    node.addEventListener('keydown', e => {
      const d = {ArrowRight: 0.04, ArrowUp: 0.04, ArrowLeft: -0.04, ArrowDown: -0.04}[e.key], l = picked();
      if (!d || !l) return;
      e.preventDefault();
      f = Math.max(0, Math.min(1, (read(l) ?? 0.5) + d));
      setLight(l, {on: true, ...show()});
    });
    return l => {                       // put the knob where the light is
      const now = l && l.on ? read(l) : null;
      node.style.setProperty('--shown', now == null ? '0' : '1');
      if (now == null) return;
      f = now;
      show();
    };
  }
  const paintHue = track($('#hue'), l => { const w = wearing(l); if (w && new Set(w).size > 1) return null; const h = !l.color_temp && l.color ? hexHue(l.color) : null; return h == null ? null : atHue(h); },
    f => ({color: hueHex(hueAt(f))}));
  const paintWarmth = track($('#warmth'), l => l.color_temp ? (Math.max(K_MIN, Math.min(K_MAX, l.color_temp)) - K_MIN) / (K_MAX - K_MIN) : null,
    f => ({color_temp: Math.round((K_MIN + f * (K_MAX - K_MIN)) / 100) * 100}));

  function paintSwatches() {
    const s = here(), l = picked();
    if (!l) { closeSheet($('#colour')); return; }
    const plug = isPlug(l), lamp = Boolean(l.bulbs), colour = !plug && canColour(l), white = !plug && canWhite(l);
    $('#colour-line').textContent = plug && hasLamps() ? 'Lamp plug' : shortName(l.name);
    $('#plug-note').hidden = !plug;
    // With colour bulbs in the lamps the plug is their power, not a light.
    $('#plug-note').textContent = hasLamps() ? 'This plug powers a floor lamp. Its bulbs answer only while it is on.'
      : 'This lamp sits on a smart plug. It turns on and off, and nothing else.';
    $('#gradients').hidden = !lamp || !colour;
    $('#hue').hidden = !colour;
    $('#warmth').hidden = !white;
    $('#swatches').hidden = plug || !colour && !white;
    if (plug) return;
    if (lamp && colour) {
      const box = $('#gradients');
      if (!box.children.length) refill(box, GRADIENTS.map(g => gradTile(g, () => { const cur = picked(); if (cur?.bulbs) { haptic(); setGradient(cur, g); } })));
      for (const b of box.children) b.setAttribute('aria-pressed', String(hasGradient(l, GRADIENTS.find(g => g.label === b.dataset.grad))));
    }
    if (!dragging) { paintHue(l); paintWarmth(l); }
    // The buttons stay put while only the pick changes, so the ring around
    // the picked colour can grow in (remote.css) instead of popping.
    const list = SWATCHES.filter(w => w.kelvin ? white || colour : colour);
    const box = $('#swatches'), key = list.map(w => w.hex).join();
    if (box.dataset.key !== key) {
      box.dataset.key = key;
      refill(box, list.map(w => el('button', {type: 'button', class: 'swatch', style: {background: '#' + w.hex},
        'aria-label': w.label, data: {hex: w.hex},
        onclick: () => {
          const cur = picked();
          if (!cur) return;
          haptic();
          setLight(cur, w.kelvin && canWhite(cur) ? {on: true, color_temp: w.kelvin} : {on: true, color: w.hex});
        }})));
    }
    const one = new Set(wearing(l) || []).size <= 1;
    for (const b of box.children) {
      const w = list.find(x => x.hex === b.dataset.hex);
      const on = w && l.on && one && (w.kelvin ? Boolean(l.color_temp) && Math.abs(l.color_temp - w.kelvin) < 200
        : !l.color_temp && (l.color || '').toLowerCase() === w.hex);
      b.setAttribute('aria-pressed', String(Boolean(on)));
    }
  }
  function paintLookLine() {
    const s = here(), list = s.rows, n = list.filter(l => l.on).length;
    const look = s.looks.find(p => p.name === s.scene);
    const lights = !list.length ? '' : n === 0 ? 'all off' : n + ' of ' + list.length + ' on';
    $('#look-line').textContent = !s.lightsRead ? 'Reading the room…'
      : [showOn(s) ? s.shows.label : look ? look.label || look.name : 'No look', lights].filter(Boolean).join(' · ');
  }

  // ------------------------------------------------------ the Lamps screen
  // The two floor lamps on a screen of their own (Chris, 2026-10-10: "make a
  // whole custom screen for the controls of the two light bars"). The picture
  // shows each lamp as it stands, its three bulbs in what they wear. A tap on
  // a bulb picks it; the two rows under the picture pick the same way. Then
  // one move sets what is picked: on and off, brightness, any colour (across
  // is the colour, down is how pale), any white, or a gradient.
  //
  // Both lamps are picked at first, so one move keeps them alike. A change
  // goes to the Mini under one name it knows ("the lamps", "Left lamp",
  // "lamp top", "Left lamp top"), so a drag is one request at a time.
  const lampsBox = $('#lamps');
  const lp = {lamp: 'both', part: 'all', key: ''};
  const PARTS = ['top', 'middle', 'bottom'];
  // The lamps as the light list holds them, left to right as they stand.
  const lpLamps = () => here().rows.filter(l => l.bulbs && !l.pair);
  const lpScope = () => lpLamps().filter(l => lp.lamp === 'both' || l.name === lp.lamp);
  const lpBulbs = () => lpScope().flatMap(l => l.bulbs.filter(b => lp.part === 'all' || place(b) === Number(lp.part)));
  // How the picture draws a bulb: a white is drawn as a white.
  const lpHex = b => b.color_temp ? (b.color_temp < 4000 ? 'ffe6c4' : b.color_temp < 5500 ? 'fff6ea' : 'eaf1ff') : b.color || 'ffc27a';
  const lpLit = b => b.on && b.reachable !== false;
  const lpTone = b => lpLit(b) ? rgba(lpHex(b), 0.3 + 0.7 * (b.brightness ?? 100) / 100) : 'rgba(255, 255, 255, .07)';
  // How vivid a colour is, from 0 (white) to 1, and a colour made paler.
  const satOf = hex => { const n = parseInt(hex, 16), c = [(n >> 16) & 255, (n >> 8) & 255, n & 255], max = Math.max(...c); return max ? (max - Math.min(...c)) / max : 0; };
  const tintHex = (hex, sat) => { const n = parseInt(hex, 16); return [16, 8, 0].map(k => Math.round(255 - sat * (255 - ((n >> k) & 255))).toString(16).padStart(2, '0')).join(''); };

  // What a change is sent to: one name the Mini knows, and the bulbs it means.
  function lpTarget() {
    const lamps = lpLamps(), bulbs = lpBulbs();
    if (!bulbs.length) return null;
    const one = lp.lamp === 'both' && lamps.length > 1 ? null : lamps.find(l => l.name === lp.lamp) || lamps[0];
    const name = lp.part === 'all' ? (one ? one.name : 'the lamps') : one ? bulbs[0].name : 'lamp ' + PARTS[Number(lp.part)];
    const lit = bulbs.filter(lpLit), first = lit[0] || bulbs[0];
    return {name, room: first.room, supports: first.supports, bulbs, local: bulbs.every(b => b.local),
      on: lit.length > 0, brightness: lit.length ? Math.max(...lit.map(b => b.brightness || 0)) : first.brightness};
  }
  // A tap on a bulb in the picture. With both lamps picked it picks that
  // bulb in both; a second tap on it picks the whole lamp again.
  function lpPick(lamp, part) {
    if (lp.lamp !== 'both' && lp.lamp !== lamp) { lp.lamp = lamp; lp.part = part; }
    else lp.part = String(lp.part) === String(part) ? 'all' : part;
    paintLamps();
  }
  // A toast is drawn under a full screen sheet, so a bad one is said here
  // too. This can run before the lines above have: it reads the page only.
  function lampsSaid(text, bad) {
    const note = $('#lamps-note');
    if (!bad || !note || !$('#lamps').open) return;
    note.textContent = text; note.classList.add('bad'); reveal(note, true, 'fade');
    clearTimeout(note._timer);
    note._timer = setTimeout(() => reveal(note, false, 'fade'), 4200);
  }

  // The card on the Lights tab: both lamps small, in what they wear.
  function paintLampsCard() {
    const lamps = lpLamps(), card = $('#open-lamps');
    card.hidden = !lamps.length;
    if (!lamps.length) { if (lampsBox.open) closeLamps(); return; }
    const all = lamps.flatMap(l => l.bulbs), lit = all.filter(lpLit);
    $('#lamps-card-pic').replaceChildren(...lamps.map(l => el('i', {style: {background: `linear-gradient(180deg, ${l.bulbs.map(lpTone).join(', ')})`}})));
    $('#lamps-card-line').textContent = !all.some(b => b.reachable !== false) ? 'Not answering'
      : !lit.length ? 'Off' : Math.max(...lit.map(b => b.brightness || 0)) + '%';
  }

  function paintLamps() {
    if (!lampsBox.open) return;
    const lamps = lpLamps(), stage = $('#lamps-stage');
    if (lp.lamp !== 'both' && !lamps.some(l => l.name === lp.lamp)) lp.lamp = 'both';
    const short = l => shortName(l.name).replace(/\s*lamp$/i, '');
    const key = lamps.map(l => l.name + ':' + l.bulbs.map(b => b.name).join()).join('|');
    if (key !== lp.key) {
      lp.key = key;
      const kids = lamps.map(l => el('div', {class: 'lp-lamp', data: {lamp: l.name}},
        el('div', {class: 'lp-shade'}, ...l.bulbs.map(b => el('button', {type: 'button', class: 'lp-bulb', data: {bulb: b.name},
          onclick: () => { haptic(); lpPick(l.name, String(place(b))); }}))),
        el('span', {class: 'lp-name'}, short(l))));
      if (kids.length === 2) kids.splice(1, 0, el('div', {class: 'lp-tv', 'aria-hidden': 'true'}, 'TV'));
      stage.replaceChildren(...kids);
      // The row keeps its sliding highlight (glideSeg): only the buttons go.
      const which = $('#lamps-which');
      for (const b of which.querySelectorAll('button')) b.remove();
      which.append(...[['both', 'Both'], ...lamps.map(l => [l.name, short(l)])].map(([k, text]) =>
        el('button', {type: 'button', 'aria-pressed': 'false', data: {lamp: k}, onclick: () => { haptic(); lp.lamp = k; paintLamps(); }}, text)));
      which.hidden = lamps.length < 2;
    }
    const chosen = new Set(lpBulbs().map(b => b.name));
    for (const node of stage.querySelectorAll('.lp-lamp')) {
      const l = lamps.find(x => x.name === node.dataset.lamp);
      if (!l) continue;
      const shade = node.firstElementChild, lit = l.bulbs.filter(lpLit), n = l.bulbs.length;
      shade.style.setProperty('--wears', `linear-gradient(180deg, ${l.bulbs.map((b, i) => lpTone(b) + ' ' + Math.round((i + 0.5) / n * 100) + '%').join(', ')})`);
      shade.style.setProperty('--glow', lit.length ? rgba(lpHex(lit[Math.floor(lit.length / 2)]), 0.3) : 'transparent');
      shade.classList.toggle('whole', l.bulbs.every(b => chosen.has(b.name)));
      for (const btn of shade.children) {
        const b = l.bulbs.find(x => x.name === btn.dataset.bulb);
        if (!b) continue;
        const away = b.reachable === false, level = (b.brightness ?? 100) + '%';
        btn.textContent = away ? '!' : b.on ? level : 'Off';
        btn.className = 'lp-bulb' + (away ? ' away' : b.on ? '' : ' off');
        btn.setAttribute('aria-pressed', String(chosen.has(b.name)));
        btn.setAttribute('aria-label', b.name + ', ' + (away ? 'not answering' : b.on ? level : 'off'));
      }
    }
    for (const b of $$('#lamps-which button')) b.setAttribute('aria-pressed', String(b.dataset.lamp === lp.lamp));
    for (const b of $$('#lamps-part button')) b.setAttribute('aria-pressed', String(b.dataset.part === String(lp.part)));
    const t = lpTarget(), power = $('#lamps-power');
    power.disabled = !t;
    power.setAttribute('aria-pressed', String(Boolean(t?.on)));
    power.setAttribute('aria-label', t?.on ? 'Turn off' : 'Turn on');
    if (dragging) return;                // a knob is under a finger
    const lit = t ? t.bulbs.filter(lpLit) : [], level = lit.length ? t.brightness ?? 100 : 0;
    const bright = $('#lamps-bright');
    $('#lamps-level').textContent = !t ? '' : lit.length ? level + '%' : 'Off';
    bright.style.setProperty('--f', String(level / 100));
    // The bar wears what one lamp wears: two lamps alike would draw it twice.
    const stackLit = lit.filter(b => b.group === lit[0].group);
    bright.style.setProperty('--wears', stackLit.length > 1 ? `linear-gradient(90deg, ${stackLit.map(b => rgba(lpHex(b), 0.8)).join(', ')})` : rgba(lpHex(lit[0] || {}), 0.8));
    bright.setAttribute('aria-valuenow', String(level));
    // A knob shows only when everything picked wears the one colour.
    const worn = new Set(lit.map(b => b.color_temp ? b.color_temp + 'k' : (b.color || '').toLowerCase()));
    const one = worn.size === 1 ? lit[0] : null;
    const pad = $('#lamps-pad'), hue = one && !one.color_temp && one.color ? hexHue(one.color) : null;
    pad.style.setProperty('--shown', hue == null ? '0' : '1');
    if (hue != null) {
      pad.style.setProperty('--x', (hue / 360 * 100) + '%');
      pad.style.setProperty('--y', Math.max(0, Math.min(100, (1 - satOf(one.color)) / 0.9 * 100)) + '%');
      pad.style.setProperty('--knob', '#' + one.color);
    }
    const warmth = $('#lamps-warmth'), k = one && one.color_temp ? Math.max(K_MIN, Math.min(K_MAX, one.color_temp)) : null;
    warmth.style.setProperty('--shown', k == null ? '0' : '1');
    if (k != null) { warmth.style.setProperty('--at', ((k - K_MIN) / (K_MAX - K_MIN) * 100) + '%'); warmth.style.setProperty('--knob', '#' + kelvinHex(k)); }
    const scope = lpScope();
    for (const b of $('#lamps-grads').children) {
      const g = GRADIENTS.find(x => x.label === b.dataset.grad);
      b.setAttribute('aria-pressed', String(scope.length > 0 && scope.every(l => hasGradient(l, g))));
    }
  }

  // One finger on a control. `read(fx, fy)` turns where the finger is into a
  // change and moves the knob. While the finger moves the lamps follow it,
  // one request at a time; the lift sends the last value. A bar waits for a
  // sideways move or a tap before it sends, so a thumb that only scrolls
  // the screen past it changes nothing.
  function lpDragger(node, read, {atOnce = false, step} = {}) {
    let id = null, t = null, x0 = 0, live2 = false;
    const at = e => { const r = node.getBoundingClientRect(); return [Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)), Math.max(0, Math.min(1, (e.clientY - r.top) / r.height))]; };
    const go = e => { const patch = {on: true, ...read(...at(e))}; liveSet(t, patch); paintLamps(); };
    const begin = () => { live2 = true; dragging = true; node.classList.add('dragging'); };
    node.addEventListener('pointerdown', e => {
      if (id !== null || !(t = lpTarget())) return;
      id = e.pointerId; x0 = e.clientX; live2 = false;
      try { node.setPointerCapture?.(id); } catch { /* a pointer that is already gone */ }
      if (atOnce) { begin(); go(e); }
    });
    node.addEventListener('pointermove', e => {
      if (e.pointerId !== id) return;
      if (!live2 && Math.abs(e.clientX - x0) < 6) return;
      if (!live2) begin();
      go(e);
    });
    const end = (e, send) => {
      if (e.pointerId !== id) return;
      id = null; dragging = false; node.classList.remove('dragging');
      if (send) { haptic(); sendLast(t, {on: true, ...read(...at(e))}); } else paintLamps();
    };
    node.addEventListener('pointerup', e => end(e, true));
    node.addEventListener('pointercancel', e => end(e, false));
    node.addEventListener('keydown', e => {
      const now = lpTarget(), patch = now && step ? step(e.key, now) : null;
      if (!patch) return;
      e.preventDefault();
      setLight(now, {on: true, ...patch});
    });
  }
  lpDragger($('#lamps-bright'), fx => {
    const v = Math.max(1, Math.round(fx * 100));
    $('#lamps-bright').style.setProperty('--f', String(v / 100));
    $('#lamps-level').textContent = v + '%';
    return {brightness: v};
  }, {step: (key, t) => { const d = {ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5}[key]; return d ? {brightness: Math.max(1, Math.min(100, (t.on ? t.brightness || 0 : 0) + d))} : null; }});
  lpDragger($('#lamps-pad'), (fx, fy) => {
    const color = tintHex(hueHex(fx * 360), 1 - 0.9 * fy), pad = $('#lamps-pad');
    pad.style.setProperty('--x', (fx * 100) + '%'); pad.style.setProperty('--y', (fy * 100) + '%');
    pad.style.setProperty('--knob', '#' + color); pad.style.setProperty('--shown', '1');
    $('#lamps-warmth').style.setProperty('--shown', '0');
    return {color};
  }, {atOnce: true});
  lpDragger($('#lamps-warmth'), fx => {
    const k = Math.round((K_MIN + fx * (K_MAX - K_MIN)) / 100) * 100, bar = $('#lamps-warmth');
    bar.style.setProperty('--at', (fx * 100) + '%'); bar.style.setProperty('--knob', '#' + kelvinHex(k)); bar.style.setProperty('--shown', '1');
    $('#lamps-pad').style.setProperty('--shown', '0');
    return {color_temp: k};
  }, {step: (key, t) => { const d = {ArrowRight: 200, ArrowUp: 200, ArrowLeft: -200, ArrowDown: -200}[key], b = t.bulbs.find(lpLit) || t.bulbs[0]; return d ? {color_temp: Math.max(K_MIN, Math.min(K_MAX, (b.color_temp || 3500) + d))} : null; }});
  refill($('#lamps-grads'), GRADIENTS.map(g => gradTile(g, () => {
    // A gradient is for a whole lamp: the lamps picked take it top to bottom.
    const lamps = lpLamps(), row = lp.lamp === 'both' && lamps.length > 1 ? here().rows.find(l => l.pair) : lamps.find(l => l.name === lp.lamp) || lamps[0];
    if (!row) return;
    haptic(); lp.part = 'all';
    setGradient(row, g);
  })));
  for (const b of $$('#lamps-part button')) b.addEventListener('click', () => { haptic(); lp.part = b.dataset.part; paintLamps(); });
  $('#lamps-power').addEventListener('click', () => { const t = lpTarget(); if (t) { haptic(); setLight(t, {on: !t.on}); } });
  // ---- Mine: a theme is what the six bulbs wore, kept by name (Chris,
  // 2026-10-11: "add the ability to save presets as themes too"). It holds
  // the two lamps only. A tap puts one on. Edit turns a tap into a delete.
  // The TV's Lamps menu shows the same row (homectl/lampthemes.py).
  let lpThemes = [], lpNames = [], lpDropping = false;
  const lpNameBox = $('#lamps-name');
  const lpEntryHex = e => !e || e.on === false ? '2a2c33' : e.color_temp ? kelvinHex(e.color_temp) : e.color || 'ffc27a';
  const lpWearsTheme = t => {
    const bulbs = here().lights.filter(l => l.group);
    return bulbs.length > 0 && bulbs.every(b => {
      const e = t.bulbs[b.name];
      if (!e) return true;
      if (e.on === false) return !b.on;
      return Boolean(b.on) && Math.abs((b.brightness ?? 100) - (e.brightness ?? 100)) <= 4
        && sameStop(e.color_temp ? e.color_temp + 'k' : e.color, b.color_temp ? b.color_temp + 'k' : (b.color || ''));
    });
  };
  async function lpLoadThemes() {
    try { const out = await call('/lamps/themes'); lpThemes = out.themes || []; lpNames = out.names || []; } catch { /* the row keeps what it had */ }
    lpPaintMine();
  }
  function lpPaintMine() {
    const lamps = lpLamps();
    if (!lpThemes.length) lpDropping = false;
    appear($('#lamps-mine-edit'), lpThemes.length);
    $('#lamps-mine-edit').textContent = lpDropping ? 'Done' : 'Edit';
    $('#lamps-mine-edit').setAttribute('aria-pressed', String(lpDropping));
    $('#lamps-mine').classList.toggle('lp-dropping', lpDropping);
    refill($('#lamps-mine'), [...lpThemes.map(t => {
      // Left half the left lamp, right half the right lamp, top to bottom.
      const half = (lamp, side) => `linear-gradient(180deg, ${stack(lamp).map(b => '#' + lpEntryHex(t.bulbs[b.name])).concat('#' + lpEntryHex(t.bulbs[stack(lamp).at(-1)?.name])).join(', ')}) ${side} / 50.5% 100% no-repeat`;
      return el('button', {type: 'button', class: 'grad', 'aria-label': (lpDropping ? 'Delete ' : '') + t.label, 'aria-pressed': String(!lpDropping && lpWearsTheme(t)), data: {theme: t.name},
        style: {'background': lamps.length > 1 ? half(lamps[0], 'left') + ', ' + half(lamps[1], 'right') : half(lamps[0], 'left').replace('50.5%', '100%')},
        onclick: () => { haptic(); if (lpDropping) lpDropTheme(t); else lpWearTheme(t); }}, el('span', {class: 'n'}, t.label));
    }), lpDropping ? null : el('button', {type: 'button', class: 'grad lp-add', data: {add: '1'}, onclick: () => { haptic(); lpAskName(); }}, '+ Save')].filter(Boolean));
  }
  async function lpWearTheme(t) {
    for (const b of here().lights.filter(l => l.group)) {
      const e = t.bulbs[b.name];
      if (!e) continue;
      delete b.color; delete b.color_temp;
      Object.assign(b, e.on === false ? {on: false} : {on: true, ...e});
    }
    here().scene = null;
    paintLights(); paintLooks();
    try {
      const out = await call('/lamps/themes/apply', {name: t.name}, {timeout: 30000});
      if (out.ok === false) lampsSaid(failed(out, 'Not every bulb answered.'), true);
    } catch (e) { lampsSaid(e.message, true); }
    rereadSoon();
  }
  async function lpDropTheme(t) {
    lpThemes = lpThemes.filter(x => x.name !== t.name);
    lpPaintMine();
    try { lpThemes = (await call('/lamps/themes/delete', {name: t.name})).themes || lpThemes; } catch (e) { lampsSaid(e.message, true); await lpLoadThemes(); }
    lpPaintMine();
  }
  function lpAskName() {
    const taken = new Set(lpThemes.map(t => t.label.toLowerCase()));
    const own = $('#lamps-name-own');
    own.value = '';
    refill($('#lamps-name-list'), lpNames.map(n => el('button', {type: 'button', 'aria-pressed': 'false', 'aria-label': n + (taken.has(n.toLowerCase()) ? ', replaces the one saved' : ''),
      onclick: e => { haptic(); own.value = n; for (const b of $('#lamps-name-list').children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); }}, n)));
    openSheet(lpNameBox);
  }
  $('#lamps-name-own').addEventListener('input', () => { for (const b of $('#lamps-name-list').children) b.setAttribute('aria-pressed', String(b.textContent === $('#lamps-name-own').value)); });
  $('#lamps-name-cancel').addEventListener('click', () => closeSheet(lpNameBox));
  lpNameBox.addEventListener('cancel', e => { e.preventDefault(); closeSheet(lpNameBox); });
  $('#lamps-name-form').addEventListener('submit', async e => {
    e.preventDefault();
    const label = $('#lamps-name-own').value.trim();
    if (!label) { $('#lamps-name-own').focus(); return; }
    closeSheet(lpNameBox);
    try {
      const out = await call('/lamps/themes/save', {label}, {timeout: 30000});
      lpThemes = out.themes || lpThemes;
      lampsSaid(out.message || 'Saved.');
    } catch (err) { lampsSaid(err.message, true); }
    lpPaintMine();
  });
  $('#lamps-mine-edit').addEventListener('click', () => { haptic(); lpDropping = !lpDropping; lpPaintMine(); });
  function openLamps() {
    if (!lpLamps().length) return;
    lp.lamp = 'both'; lp.part = 'all'; lpDropping = false;
    lpLoadThemes();
    reveal($('#lamps-note'), false, 'fade', {instant: true});
    openSheet(lampsBox);
    lampsBox.focus({preventScroll: true});
    paintLamps();
    loadLights();
  }
  function closeLamps() { closeSheet(lampsBox); }
  $('#open-lamps').addEventListener('click', () => { haptic(); openLamps(); });
  $('#lamps-done').addEventListener('click', closeLamps);
  lampsBox.addEventListener('cancel', e => { e.preventDefault(); closeLamps(); });

  // ---------------------------------------------------------- the shows
  // A light show: the lamps and the strip behind the TV play one moving
  // picture (homectl/wallshow.py). A tile wears the show's own colours. A
  // tap starts it and a tap on the one playing stops it; a look, All off or
  // a light set by hand ends it too, and the room goes back as it was.
  const showOn = s => Boolean(s.shows && s.shows.running);
  async function loadShows(r = room) {
    const s = st[r.key];
    try { s.shows = await call('/wallshow?room=' + encodeURIComponent(r.lights)); }
    catch { s.shows = null; }
    if (r === room && panel === 'lights') {
      paintShows(); paintLooks();
      // The shows are on the screen, so a tap may come: the living room PC
      // links the lamp bulbs now, and a show starts in about a second, not
      // six to ten (Chris, 2026-10-14: "when I click an animation it starts
      // immediately"). Nothing is linked while a show plays.
      if (s.shows?.shows?.length && !showOn(s)) call('/wallshow', {action: 'ready', room: r.lights}).catch(() => {});
    }
  }
  function paintShows() {
    const s = here(), list = s.shows?.shows || [];
    appear($('#shows-block'), list.length);
    if (!list.length) return;
    const on = showOn(s) ? s.shows.show : null;
    refill($('#shows'), list.map(w => {
      const tile = el('button', {type: 'button', class: 'show', 'aria-pressed': String(w.name === on), data: {show: w.name},
        style: {'background-image': `linear-gradient(100deg, ${[...w.colours, ...w.colours.slice(0, 2)].map(c => '#' + c).join(', ')})`},
        'aria-label': w.name === on ? 'Stop ' + w.label : w.label,
        onclick: () => runShow(w, tile)}, el('span', {class: 'n'}, w.label), el('i', {class: 'stop'}));
      return tile;
    }));
    // A light that answers only through Govee's cloud cannot take the
    // picture. It plays its own scene of the same name, or takes a colour
    // every few seconds. A bulb that is off the Wi-Fi plays nothing. Say
    // which, with a lamp's bulbs named as the lamp.
    const told = (key, bulbs) => on ? [...new Set((s.shows[key] || []).map(n =>
      (!bulbs && (s.lights || []).find(l => l.name === n)?.group) || shortName(n)))] : [];
    const own = told('own'), slow = told('slow'), away = told('away', true);
    const lines = [];
    if (on && s.shows.note) lines.push(s.shows.note);
    if (own.length) lines.push(own.join(', ') + (own.length > 1 ? ' play' : ' plays') + ' Govee\u2019s ' + (s.shows.scene || 'scene') + ' by ' + (own.length > 1 ? 'themselves.' : 'itself.'));
    if (slow.length) lines.push(slow.join(', ') + (slow.length > 1 ? ' follow' : ' follows') + ' slowly.');
    if (away.length) lines.push(away.join(', ') + (away.length > 1 ? ' are' : ' is') + ' off the Wi-Fi.');
    if (lines.length) setText($('#shows-note'), lines.join(' '));
    appear($('#shows-note'), lines.length);
    if (!speedHeld) drawSpeed(s.shows.speed || 1);
  }
  // How fast the shows move (Chris, 2026-10-12: "Put a slider so I can
  // adjust the speed in the app"). The bar runs from the slowest to the
  // fastest the server allows, and each step along it is the same share
  // faster. The plain pace (1×) sits left of the middle since the top went
  // to 10× (2026-10-14). The room keeps the speed
  // for every show, and a show that is playing takes it at once.
  const speedBar = $('#show-speed');
  let speedHeld = false;
  // Each room sends one speed at a time, and the last place the finger was
  // in that room always goes to that room. One queue for both sent a speed
  // set in one room to the other (2026-10-21).
  const speedSend = {bedroom: {busy: false, next: null}, living: {busy: false, next: null}};
  const speedEnds = () => { const w = here().shows || {}; return [w.speed_min || .25, w.speed_max || 10]; };
  const speedAt = f => {
    const [lo, hi] = speedEnds(), v = lo * Math.pow(hi / lo, Math.max(0, Math.min(1, f)));
    if (Math.abs(Math.log(v)) < .06) return 1;      // the plain pace is easy to land on
    return v < 1 ? Math.round(v * 20) / 20 : Math.round(v * 10) / 10;
  };
  const speedPlace = v => { const [lo, hi] = speedEnds(); return Math.max(0, Math.min(1, Math.log(v / lo) / Math.log(hi / lo))); };
  function drawSpeed(v) {
    const f = speedPlace(v);
    speedBar.style.setProperty('--f', String(f));
    speedBar.setAttribute('aria-valuenow', String(Math.round(f * 100)));
    speedBar.setAttribute('aria-valuetext', v + '×');
    speedBar.dataset.speed = String(v);
    $('#show-speed-text').textContent = v + '×';
  }
  async function sendSpeed(r, v) {
    const q = speedSend[r.key];
    if (q.busy) { q.next = v; return; }
    q.busy = true;
    try {
      const out = await call('/wallshow/speed', {room: r.lights, speed: v}, {timeout: 15000});
      if (out && out.shows) st[r.key].shows = out;
    } catch (e) { say(e.message, true); }
    finally {
      q.busy = false;
      if (q.next !== null) { const next = q.next; q.next = null; sendSpeed(r, next); }
    }
  }
  {
    let id = null;
    const at = e => { const box = speedBar.getBoundingClientRect(); return speedAt((e.clientX - box.left) / box.width); };
    const go = e => { const v = at(e); if (String(v) === speedBar.dataset.speed) return; drawSpeed(v); sendSpeed(room, v); };
    speedBar.addEventListener('pointerdown', e => {
      if (id !== null) return;
      id = e.pointerId; speedHeld = true; speedBar.classList.add('dragging');
      try { speedBar.setPointerCapture?.(id); } catch { /* a pointer that is already gone */ }
      go(e);
    });
    speedBar.addEventListener('pointermove', e => { if (e.pointerId === id) go(e); });
    const end = e => {
      if (e.pointerId !== id) return;
      id = null; speedHeld = false; speedBar.classList.remove('dragging');
      haptic();
    };
    speedBar.addEventListener('pointerup', end);
    speedBar.addEventListener('pointercancel', end);
    speedBar.addEventListener('keydown', e => {
      const way = {ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1}[e.key];
      if (!way) return;
      e.preventDefault();
      const v = speedAt(speedPlace(Number(speedBar.dataset.speed) || 1) + way * .05);
      drawSpeed(v); sendSpeed(room, v);
    });
  }
  async function runShow(w, tile) {
    haptic();
    const r = room, s = st[r.key], stop = showOn(s) && s.shows.show === w.name;
    tile.classList.add('busy');
    try {
      const out = stop ? await call('/wallshow/stop', {room: r.lights}, {timeout: 30000})
        : await call('/wallshow', {show: w.name, room: r.lights}, {timeout: 30000});
      if (out.ok === false) say(failed(out, w.label + ' did not start.'), true);
      else say(stop ? w.label + ' stopped' : w.label + ' is on');
    } catch (e) { say(e.message, true); }
    finally { tile.classList.remove('busy'); await loadShows(r); rereadSoon(stop ? 700 : 2500); }
  }

  // ---------------------------------------------------------- video sync
  // The strip behind the TV copies the video that plays on it
  // (homectl/videosync.py). One switch for the room. The line under it
  // shows only when a film cannot be copied: Netflix locks its picture.
  async function loadVideoSync(r = room) {
    const s = st[r.key];
    if (!(s.status?.features || []).includes('videosync')) return;
    try { s.videosync = await call('/videosync?room=' + encodeURIComponent(r.lights)); }
    catch { s.videosync = null; }
    if (r === room && panel === 'lights') paintVideoSync();
  }
  function paintVideoSync() {
    const v = here().videosync, note = v?.on ? v.note : null;
    $('#video-sync').checked = Boolean(v?.on);
    if (note) setText($('#video-sync-note'), note);
    appear($('#video-sync-note'), Boolean(note));
  }
  $('#video-sync').addEventListener('change', async e => {
    const r = room, on = e.target.checked;
    try {
      st[r.key].videosync = await call('/videosync', {room: r.lights, on}, {timeout: 15000});
      say(on ? 'Video sync on' : 'Video sync off');
    } catch (err) { e.target.checked = !on; say(err.message, true); }
    if (r === room) paintVideoSync();
  });

  // ---------------------------------------------------------- the looks
  // The phone app's own tiles (web/index.html): a stripe in the look's
  // colours, its name and what it is for. One tap sets every light.
  const stripe = p => {
    const vals = Object.values(p.lights || {}).slice(0, 4);
    return (vals.length ? vals : [{}]).map(lookColour);
  };
  let lookEditing = false;
  const litLook = {};
  function paintLooks() {
    const s = here();
    const tiles = s.looks.map(p => {
      const label = p.label || p.name.replace(/_/g, ' ');
      const tile = el('button', {type: 'button', class: 'look', 'aria-pressed': String(s.scene === p.name && !showOn(s)), data: {look: p.name},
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
    const box = $('#looks');
    refill(box, tiles, 1);
    // Edit: the delete badges pop in, one after another.
    if (editing && !lookEditing) $$('#looks .kill').forEach((k, i) =>
      play(k, [{opacity: 0, transform: 'scale(.5)'}, {opacity: 1, transform: 'none'}], {duration: 260, delay: Math.min(i, 6) * 30, fill: 'backwards'}));
    lookEditing = editing;
    // A look that just came on settles into place.
    const was = litLook[room.key];
    litLook[room.key] = s.scene;
    if (was !== undefined && s.scene && was !== s.scene) {
      const t = [...box.querySelectorAll('[data-look]')].find(n => n.dataset.look === s.scene);
      if (t) play(t, [{transform: 'scale(.94)'}, {transform: 'none'}], {duration: 360});
    }
    $('#edit-looks').textContent = editing ? 'Done' : 'Edit';
    $('#edit-looks').setAttribute('aria-pressed', String(editing));
    paintLookLine();
    paintHomeLooks();
  }
  // Home's row of looks: one tap sets every light, as on Lights (Chris,
  // 2026-10-28: the lights are "frequently used and relatively
  // inaccessible"). Home reads the room's lights once, not every few
  // seconds: a read asks Govee's cloud for some of them, and Govee answers
  // ten calls a minute for a light.
  function homeLightsRead() {
    const s = here();
    if (!s.looksAsked) { s.looksAsked = true; if (!s.looks.length) loadLooks(); }
    if (!s.lightsRead && !loading[room.key]) loadLights();
  }
  let homeLooksKey = '';
  // The lights while something plays (Chris, 2026-12-18: "anytime there's
  // media playing you should allow me to adjust the lights", both rooms):
  // Lights for every light, the room's looks as chips, then All off. It sits
  // with the offers, under whatever face is up: the video, YouTube, a song.
  // Function declarations and a key kept on the function, so the offers
  // can paint it before these lines have run.
  function paintPlayLights() {
    const box = $('#play-lights'), on = Boolean(here().media) && !['', 'off', 'home', 'screensaver'].includes(face);
    if (on) homeLightsRead();
    appear(box, on, 'rise');
    if (!on) return;
    const s = here(), lit = showOn(s) ? null : s.scene, any = s.lights.some(l => l.on);
    const key = JSON.stringify([room.key, s.looks.map(p => [p.name, p.label, stripe(p)]), lit, any, s.lightsRead, s.lights.length]);
    if (key === paintPlayLights.key && box.childElementCount) return;
    paintPlayLights.key = key;
    // A look made for watching (Movie) comes first. The row keeps its
    // scroll place when it is drawn again after a tap.
    const watch = p => /movie|film|cinema|theat/i.test(p.name + ' ' + (p.label || '')) ? 0 : 1;
    const at = box.scrollLeft;
    refill(box, [
      el('button', {type: 'button', class: 'pl-open', onclick: () => { haptic(); show('lights'); }}, icon('bulb', 's18'), 'Lights'),
      ...[...s.looks].sort((x, y) => watch(x) - watch(y)).map(p => {
        const b = el('button', {type: 'button', class: 'home-look', 'aria-pressed': String(lit === p.name), data: {look: p.name},
          onclick: () => applyLook(p, b)},
        el('span', {class: 'stripe', 'aria-hidden': 'true'}, ...stripe(p).map(c => el('i', {style: {background: c}}))),
        p.label || p.name.replace(/_/g, ' '));
        return b;
      }),
      s.lights.length ? el('button', {type: 'button', onclick: () => $('#home-all-lights').click()}, !s.lightsRead || any ? 'All off' : 'All on') : null,
    ].filter(Boolean));
    box.scrollLeft = at;
  }
  function paintHomeLooks() {
    paintOffers();
    const s = here(), lit = showOn(s) ? null : s.scene;
    const all = $('#home-all-lights');
    all.textContent = !s.lightsRead || s.lights.some(l => l.on) ? 'All off' : 'All on';
    all.disabled = !s.lights.length;
    // The bedroom's Night stands first, and the plain Night look steps out
    // of this row for it (Lights still has it).
    const n = nightChip(), looks = n ? s.looks.filter(p => p.name !== 'night') : s.looks;
    const key = JSON.stringify([room.key, looks.map(p => [p.name, p.label, stripe(p)]), lit, n]);
    if (key === homeLooksKey) return;
    homeLooksKey = key;
    const first = n && el('button', {type: 'button', class: 'home-look ' + n.kind, data: {mode: n.kind},
      onclick: () => n.kind === 'night' ? night() : morning()},
    icon(n.kind === 'night' ? 'night' : 'sun', 'art'), n.kind === 'night' ? 'Night' : 'Morning',
    n.at ? el('span', {class: 'at'}, n.at) : null);
    refill($('#home-looks'), [first, ...looks.map(p => {
      const b = el('button', {type: 'button', class: 'home-look', 'aria-pressed': String(lit === p.name), data: {look: p.name},
        onclick: () => applyLook(p, b)},
      el('span', {class: 'stripe', 'aria-hidden': 'true'}, ...stripe(p).map(c => el('i', {style: {background: c}}))),
      p.label || p.name.replace(/_/g, ' '));
      return b;
    })].filter(Boolean), n ? 1 : 0);
  }
  $('#home-lights').addEventListener('click', () => { haptic(); show('lights'); });
  async function applyLook(p, tile) {
    haptic();
    const r = room, label = p.label || p.name;
    // Drawn as on at once, on every row that shows the looks; the room's
    // answer has the last word (rereadSoon).
    st[r.key].scene = p.name;
    for (const t of document.querySelectorAll('#looks [data-look], #home-looks [data-look], #play-lights [data-look]'))
      t.setAttribute('aria-pressed', String(t.dataset.look === p.name));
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
    // Opened again while it was still closing: turn it round.
    if (lookClosing) { halt(d); lookShade?.cancel(); lookClosing = false; d.inert = false; }
    if (!d.open) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); }
    $('#look-name').focus();
  }
  // The sheet grows in by CSS. Closing fades it and its shade out first,
  // then closes it for real; Cancel, Escape and Save all come through here.
  let lookClosing = false, lookShade = null;
  const closeLook = () => {
    const d = $('#look-dialog');
    if (!d.open || lookClosing) return;
    const shut = () => {
      lookClosing = false; d.inert = false; halt(d); lookShade?.cancel(); lookShade = null;
      if (d.close) d.close(); else d.removeAttribute('open');
    };
    const a = play(d, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'scale(.96)'}], {duration: 160, fill: 'forwards'});
    if (!a) { shut(); return; }
    // A closing sheet takes no second Save or Cancel.
    lookClosing = true; d.inert = true;
    a.onfinish = shut;
    try { lookShade = d.animate([{opacity: 1}, {opacity: 0}], {duration: 160, fill: 'forwards', pseudoElement: '::backdrop'}); } catch { /* older Safari */ }
  };
  $('#look-cancel').addEventListener('click', closeLook);
  $('#look-dialog').addEventListener('cancel', e => { e.preventDefault(); closeLook(); });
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
  // the voice, the meal plan, which is written onto the feeder itself, and
  // the history: every drop the feeder reported, whoever asked for it.
  const tj = {status: null, plan: [], saved: '[]', limits: {max_meals: 10, max_portions: 12}, known: true, history: null};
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
      // The history fails alone: an older room without it still feeds.
      const [s, sc, h] = await Promise.all([call('/feeder', {action: 'status'}, {timeout: 25000}),
        call('/feeder', {action: 'schedule', refresh: Boolean(refresh)}, {timeout: 25000}),
        call('/feeder/history' + (refresh ? '?refresh=1' : ''), undefined, {timeout: 25000}).catch(() => null)]);
      tj.status = s;
      if (h && Array.isArray(h.days)) tj.history = h;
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
    if (text) { setText(n, text); n.classList.toggle('bad', bad); }
    reveal(n, Boolean(text), 'fade');
  }
  // "Last ate 18:49", "Last ate yesterday 18:49", "Last ate 18:49 Wed · 4 days ago".
  function lastAte(iso) {
    const d = new Date(iso), now = new Date(), when = clock(iso.slice(11, 16));
    const days = Math.round((new Date(dayOf(now)) - new Date(dayOf(d))) / 864e5);
    if (days <= 0) return 'Last ate ' + when;
    if (days === 1) return 'Last ate yesterday ' + when;
    return `Last ate ${when} ${d.toLocaleDateString('en-US', {weekday: 'short'})} · ${days} days ago`;
  }
  // A red dot on the TJ tab while a meal is missing, seen from any face.
  // Function declarations, so paintStatus may call them before this line runs.
  function tjAlert(on) {
    document.querySelector('[data-tab="tj"]')?.classList.toggle('alert', on);
    $('#mode-key').classList.toggle('alert', on);
  }
  function tjMissedNow() { return Boolean(st.bedroom?.status?.tj_missed); }
  function paintTj() {
    const s = tj.status;
    const chip = $('#tj-chip');
    chip.classList.toggle('up', s?.online === true);
    chip.classList.toggle('bad', Boolean(s && (s.online === false || s.error)));
    $('#tj-chip-text').textContent = !s ? 'Checking' : s.error ? 'No answer' : s.online === false ? 'Feeder not answering' : 'Feeder online';
    // When TJ last ate, from the feeder's own record, and a red line when a
    // meal did not drop (the audit of 2026-10-25: four days with no meal on
    // record, and the tab said "Feeder online").
    const ate = s?.last_drop?.at ? lastAte(s.last_drop.at) : '';
    const extras = `${s?.today ?? 0} of ${s?.cap ?? 6} extras today`;
    setText($('#tj-line'), !s ? 'Asking the feeder…' : s.missed ? `The ${clock(s.missed.time)} meal did not drop`
      : s.error ? s.error : [ate, extras].filter(Boolean).join(' · '));
    $('#tj-line').classList.toggle('bad', Boolean(s?.missed));
    tjAlert(Boolean(s?.missed) || tjMissedNow());
    let lastLine = 'No button feed yet';
    if (s?.last_fed) {
      const day = s.last_fed.slice(0, 10), now = new Date(), yday = new Date(now - 864e5);
      const when = clock(s.last_fed.slice(11, 16));
      lastLine = day === dayOf(now) ? 'Last one at ' + when : day === dayOf(yday) ? 'Last one yesterday at ' + when : 'Last one on ' + day;
    }
    $('#tj-last').textContent = lastLine;
    paintMeals();
    paintLog();
  }
  // Who asked for a drop. The feeder does not say, so the room works it out.
  const ASKED = {schedule: 'Scheduled', remote: 'Remote', voice: 'Voice', claude: 'Claude', manual: 'Feeder or app'};
  const portions = n => n + (n === 1 ? ' portion' : ' portions');
  function dayName(day, today) {
    const [y, m, d] = day.split('-').map(Number);
    if (day === today) return 'Today';
    const [ty, tm, td] = today.split('-').map(Number);
    if (Math.round((new Date(ty, tm - 1, td) - new Date(y, m - 1, d)) / 864e5) === 1) return 'Yesterday';
    return new Date(y, m - 1, d).toLocaleDateString('en-US', {weekday: 'short', month: 'short', day: 'numeric'});
  }
  let logShown = '';
  function paintLog() {
    const h = tj.history;
    const days = h?.days || [];
    const today = h?.today || dayOf(new Date());
    const fedToday = days.find(d => d.day === today)?.portions || 0;
    $('#tj-log-total').textContent = !h ? '' : !days.length ? 'Nothing yet'
      : portions(fedToday) + ' today' + (h.complete ? '' : ' · Jarvis only');
    // The same history is not drawn twice: the list would blink on each read.
    const next = JSON.stringify([today, days]);
    if (next === logShown) return;
    logShown = next;
    refill($('#tj-log'), days.map(d => el('div', {class: 'log-day'},
      el('div', {class: 'line day'}, el('span', {class: 'who'}, dayName(d.day, today)), el('span', {class: 'n'}, portions(d.portions))),
      ...d.feeds.map(f => el('div', {class: 'line'},
        el('span', {class: 'when'}, clock(f.at.slice(11, 16))),
        el('span', {class: 'who'}, ASKED[f.by] || 'Other'),
        el('span', {class: 'n'}, portions(f.portions)))))));
  }
  // A meal card changes in place: the switch slides, a day lights up and
  // the portions count changes under the finger, with no rebuild to cut
  // those short. Only adding, removing and reading the feeder rebuild.
  function mealCard(m) {
    const max = tj.limits.max_portions;
    const card = el('div', {class: 'meal'});
    const time = el('input', {type: 'time', value: m.time, class: 'fade', 'aria-label': 'Meal time'});
    const count = el('output', {});
    const less = el('button', {type: 'button', 'aria-label': 'Fewer portions',
      onclick: () => { m.portions = Math.max(1, m.portions - 1); sync(); }}, icon('minus', 's16 heavy'));
    const more = el('button', {type: 'button', 'aria-label': 'More portions',
      onclick: () => { m.portions = Math.min(max, m.portions + 1); sync(); }}, icon('plus', 's16 heavy'));
    const days = DAYS.map((d, bit) => el('button', {type: 'button', 'aria-label': DAY_NAMES[bit],
      onclick: () => { const next = m.days ^ (1 << bit); if (next) { m.days = next; sync(); } }}, d));
    const drop = el('button', {type: 'button', class: 'drop', onclick: () => dropMeal(m, card)}, icon('trash', 's18'));
    const toggle = makeSwitch('', m.on, on => { m.on = on; sync(); });
    time.addEventListener('change', () => { if (time.value) { m.time = time.value.slice(0, 5); sync(); } });
    function sync(totals = true) {
      const when = clock(m.time);
      card.classList.toggle('off', !m.on);
      count.textContent = m.portions + (m.portions === 1 ? ' portion' : ' portions');
      less.disabled = m.portions <= 1;
      more.disabled = m.portions >= max;
      days.forEach((b, bit) => b.setAttribute('aria-pressed', String(Boolean(m.days & (1 << bit)))));
      drop.setAttribute('aria-label', 'Remove the ' + when + ' meal');
      toggle.setAttribute('aria-label', (m.on ? 'Turn off the ' : 'Turn on the ') + when + ' meal');
      if (totals) paintMealTotal();
    }
    sync(false);
    card.append(
      el('div', {class: 'line'}, time,
        el('div', {class: 'stepper fade', role: 'group', 'aria-label': 'Portions'}, less, count, more), drop),
      el('div', {class: 'line'}, el('div', {class: 'days fade', role: 'group', 'aria-label': 'Days'}, ...days), toggle));
    return card;
  }
  // The meal leaves the plan at once, and its card shrinks away after.
  function dropMeal(m, card) {
    if (card._leaving) return;
    const i = tj.plan.indexOf(m);
    if (i >= 0) tj.plan.splice(i, 1);
    paintMealTotal();
    card._leaving = true; card.inert = true;
    const a = play(card, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'scale(.95)'}], {duration: 170, fill: 'forwards'});
    if (a) a.onfinish = () => { if (card.isConnected) paintMeals(); }; else paintMeals();
  }
  function paintMeals() {
    refill($('#tj-meals'), tj.plan.map(mealCard));
    paintMealTotal();
  }
  function paintMealTotal() {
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
      if (out.ok) {
        say(out.said || 'Fed TJ 1.', out.confirmed === false);
        // The paw gives a little hop when the food drops.
        play(b.querySelector('.ic'), [{transform: 'none'}, {transform: 'translateY(-5px) rotate(-12deg)'}, {transform: 'none'}], {duration: 460});
        // The feeder's report of the drop reaches the history a little late.
        setTimeout(() => loadTj(true), 8000);
      }
      loadTj(false);
    } catch (e) { tjSay(e.message, true); }
    finally { setTimeout(() => { b.disabled = false; }, 3000); }
  });
  $('#tj-add').addEventListener('click', () => {
    haptic();
    tj.plan.push({time: '12:00', portions: 2, days: 0x7f, on: true});
    paintMeals();
    play($('#tj-meals').lastElementChild, [{opacity: 0, transform: 'translateY(10px) scale(.97)'}, {opacity: 1, transform: 'none'}], {duration: 300});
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

  // ========================================================= the intercom
  // The intercom and the effects (homectl/fx.py), at the top of Settings.
  // Hold the button, speak and let go: the TV plays a chime, then the voice,
  // the way a HomePod does. Under it, a typed line for the TV, the echo, and
  // the effects. Each one
  // goes to the bedroom TV, the living room TV, or both, and the lights of
  // that room play along. The answer names each TV that took it and says
  // why for one that did not.
  const TALK_RATE = 16000, TALK_MAX_S = 30, TALK_MIN_MS = 400, TALK_IDLE_MS = 20000, TALK_SLIDE_MS = 500, TALK_SLIDE_PX = 24;
  const TALK_VOICES = [['normal', 'Normal'], ['chipmunk', 'Chipmunk'], ['giant', 'Giant'], ['robot', 'Robot'], ['echo', 'Echo']];
  const TALK_BURSTS = [['confetti', 'Confetti'], ['fireworks', 'Fireworks'], ['hearts', 'Hearts'], ['balloons', 'Balloons']];
  const TALK_SOUNDS = [['airhorn', 'Airhorn'], ['rimshot', 'Rimshot'], ['trombone', 'Sad trombone'], ['applause', 'Applause'], ['crickets', 'Crickets']];
  // Which TV it goes to: the room the remote is on, until he picks another.
  let talkTo = LOCK, talkVoice = store.get('talkVoice', 'normal');
  $('#talk-to').hidden = Boolean(LOCK);
  if (!TALK_VOICES.some(v => v[0] === talkVoice)) talkVoice = 'normal';
  const talkHold = $('#talk-hold');
  let talkLineTimer = 0;
  function talkSay(text, bad = false, rest = 0) {
    const n = $('#talk-line');
    setText(n, text);
    n.classList.toggle('bad', bad);
    clearTimeout(talkLineTimer);
    if (rest) talkLineTimer = setTimeout(() => talkSay('Hold to talk'), rest);
  }
  function paintTalk() {
    const to = talkTo || room.key;
    for (const b of $$('#talk-to [data-to]')) b.setAttribute('aria-pressed', String(b.dataset.to === to));
    const chips = (box, list, onTap, picked) => {
      if (!box.childElementCount) refill(box, list.map(([id, name]) => el('button', {type: 'button', data: {id}, onclick: e => onTap(id, e.currentTarget)}, name)));
      if (picked !== undefined) for (const b of box.children) b.setAttribute('aria-pressed', String(b.dataset.id === picked));
    };
    chips($('#talk-voices'), TALK_VOICES, id => { talkVoice = id; store.set('talkVoice', id); paintTalk(); }, talkVoice);
    chips($('#talk-bursts'), TALK_BURSTS, (id, b) => talkFx({kind: 'burst', name: id}, b));
    chips($('#talk-sounds'), TALK_SOUNDS, (id, b) => talkFx({kind: 'sound', name: id}, b));
  }
  for (const b of $$('#talk-to [data-to]')) b.addEventListener('click', () => { talkTo = b.dataset.to; paintTalk(); });
  // One effect, to the TVs picked. The button rests while the room answers,
  // so a double tap is one burst and not two on top of each other.
  async function talkFx(payload, b) {
    if (b) { if (b.classList.contains('busy')) return; b.classList.add('busy'); }
    try {
      const to = talkTo || room.key;
      talkSent(to);
      const out = await call('/fx', {...payload, to}, {timeout: 15000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      say(out.message || 'Sent', Boolean(out.partial));
      return true;
    } catch (e) { say(e.message, true); return false; }
    finally { if (b) setTimeout(() => b.classList.remove('busy'), 600); }
  }
  // Stop: whatever is playing ends on the screen and in the speakers, and
  // the lights go back to how they were. It goes to the TVs picked, and to
  // any TV that got something in the last minute, so a change of the picker
  // in between does not leave one playing.
  const talkSentAt = {bedroom: 0, living: 0};
  function talkSent(to) {
    for (const r of to === 'both' ? ['bedroom', 'living'] : [to]) talkSentAt[r] = Date.now();
  }
  async function talkStop() {
    const b = $('#talk-stop');
    if (b.classList.contains('busy')) return;
    b.classList.add('busy');
    const picked = talkTo || room.key, since = Date.now() - 60000;
    const rooms = ['bedroom', 'living'].filter(r => picked === r || picked === 'both' || talkSentAt[r] > since);
    try {
      const out = await call('/fx/stop', {to: rooms.length > 1 ? 'both' : rooms[0]}, {timeout: 15000});
      if (out.ok === false) throw new Error(failed(out, 'It did not stop.'));
      say(out.message || 'Stopped', Boolean(out.partial));
    } catch (e) { say(e.message, true); }
    finally { b.classList.remove('busy'); }
  }
  $('#talk-stop').addEventListener('click', () => { haptic(); talkStop(); });
  $('#talk-form').addEventListener('submit', async e => {
    e.preventDefault();
    const box = $('#talk-text'), text = box.value.trim();
    if (!text) { box.focus(); return; }
    if (await talkFx({kind: 'message', text})) { box.value = ''; box.blur(); }
  });
  $('#talk-echo').addEventListener('click', async () => {
    const box = $('#talk-text'), text = box.value.trim();
    if (!text) { say('Type a word or an emoji first', true); box.focus(); return; }
    if (await talkFx({kind: 'echo', text}, $('#talk-echo'))) { box.value = ''; box.blur(); }
  });

  // The microphone. The same recorder as the old app's hold-to-talk: raw
  // 16 kHz mono samples, so nothing between here and the TV has to decode
  // anything. It opens inside the first press (the browser asks then), stays
  // warm for twenty seconds after a message, and is let go after that: iOS
  // shows an orange dot for as long as a page holds it. Two buttons hold it:
  // the intercom's, and Ask on the top row. `mic.ui` is the one held now:
  // its button, how it says what is happening, and how it goes back to rest.
  const mic = {stream: null, ctx: null, src: null, tap: null, parts: [], samples: 0, carry: new Float32Array(0),
    held: false, live: false, busy: false, downAt: 0, idle: 0, level: 0, ui: null};
  function micResample(chunk, rate) {
    if (rate === TALK_RATE) {
      const out = new Int16Array(chunk.length);
      for (let i = 0; i < chunk.length; i++) out[i] = Math.max(-32768, Math.min(32767, chunk[i] * 32768));
      return out;
    }
    const merged = new Float32Array(mic.carry.length + chunk.length);
    merged.set(mic.carry); merged.set(chunk, mic.carry.length);
    const ratio = rate / TALK_RATE, n = Math.floor(merged.length / ratio), out = new Int16Array(n);
    for (let i = 0; i < n; i++) {
      const pos = i * ratio, lo = Math.floor(pos), hi = Math.min(lo + 1, merged.length - 1);
      out[i] = Math.max(-32768, Math.min(32767, (merged[lo] + (merged[hi] - merged[lo]) * (pos - lo)) * 32768));
    }
    mic.carry = merged.slice(Math.floor(n * ratio));
    return out;
  }
  async function micOpen() {
    if (mic.stream) {
      for (const t of mic.stream.getAudioTracks()) t.enabled = true;
      if (mic.ctx.state === 'suspended') await mic.ctx.resume();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('The microphone works at jarvis.leveragedxlabs.com, not on this address.');
    const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
    const AC = window.AudioContext || window.webkitAudioContext;
    let ctx;
    // 16 kHz asked of the browser, whose resampler is a real one.
    try { ctx = new AC({sampleRate: TALK_RATE}); } catch { ctx = new AC(); }
    await ctx.resume();
    const code = 'class Tap extends AudioWorkletProcessor{process(i){const c=i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor("tap",Tap)';
    const url = URL.createObjectURL(new Blob([code], {type: 'application/javascript'}));
    try { await ctx.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); }
    // Just under half of 16 kHz, so nothing higher folds down into the voice.
    const guard = ctx.createBiquadFilter();
    guard.type = 'lowpass'; guard.frequency.value = 7200; guard.Q.value = 0.707;
    const tap = new AudioWorkletNode(ctx, 'tap');
    tap.port.onmessage = ev => {
      if (!mic.held) return;
      if (mic.samples >= TALK_RATE * TALK_MAX_S) { mic.ui.say('That is the limit. Let go to send', true); return; }
      const pcm = micResample(ev.data, ctx.sampleRate);
      mic.parts.push(pcm); mic.samples += pcm.length;
      // The first samples are the moment the microphone is really open.
      if (!mic.live) { mic.live = true; mic.ui.say('Listening'); }
      let sum = 0;
      for (const v of ev.data) sum += v * v;
      mic.level += (Math.min(1, Math.sqrt(sum / ev.data.length) * 6) - mic.level) * 0.5;
      mic.ui.button.style.setProperty('--level', mic.level.toFixed(2));
    };
    const src = ctx.createMediaStreamSource(stream);
    src.connect(guard); guard.connect(tap);
    Object.assign(mic, {stream, ctx, src, tap});
  }
  function micRelease() {
    clearTimeout(mic.idle); mic.idle = 0;
    if (!mic.stream) return;
    for (const t of mic.stream.getTracks()) t.stop();
    try { mic.src.disconnect(); } catch { /* already apart */ }
    try { mic.ctx.close(); } catch { /* already closed */ }
    Object.assign(mic, {stream: null, ctx: null, src: null, tap: null, carry: new Float32Array(0)});
  }
  // A hold starts: the button lights, and the microphone opens.
  async function micDown(ui) {
    if (mic.busy || mic.held) return;
    clearTimeout(mic.idle); mic.idle = 0;
    Object.assign(mic, {parts: [], samples: 0, carry: new Float32Array(0), held: true, live: false, downAt: Date.now(), level: 0, ui});
    ui.button.classList.add('on');
    ui.button.setAttribute('aria-pressed', 'true');
    ui.say(mic.stream ? 'Listening' : 'One moment');
    try { await micOpen(); }
    catch (e) {
      mic.held = false;
      ui.button.classList.remove('on'); ui.button.setAttribute('aria-pressed', 'false');
      ui.say(e.name === 'NotAllowedError' ? 'The microphone is blocked for this site' : e.message || 'No microphone', true, 5000);
    }
  }
  // The button goes back to rest, and the microphone stays warm a while.
  function micIdle(ui) {
    ui.button.classList.remove('on'); ui.button.setAttribute('aria-pressed', 'false');
    ui.button.style.setProperty('--level', '0');
    if (mic.stream) for (const t of mic.stream.getAudioTracks()) t.enabled = false;
    mic.idle = setTimeout(micRelease, TALK_IDLE_MS);
  }
  // The hold ends: the clip, or null when it was too short to send.
  function micUp() {
    if (!mic.held) return null;
    mic.held = false;
    const heldFor = Date.now() - mic.downAt, ui = mic.ui;
    micIdle(ui);
    if (heldFor < TALK_MIN_MS || !mic.samples) { ui.say('Hold it down while you talk', true, 2500); return null; }
    const pcm = new Int16Array(mic.samples);
    let at = 0;
    for (const part of mic.parts) { pcm.set(part, at); at += part.length; }
    mic.parts = [];
    return pcm;
  }
  // A hold that ends with nothing sent: the clip is thrown away.
  function micDrop() {
    if (!mic.held) return;
    mic.held = false; mic.parts = []; mic.samples = 0;
    micIdle(mic.ui);
    mic.ui.rest();
  }
  // The page went away: any hold ends, and the microphone is let go at once.
  function micLeave() { micDrop(); micRelease(); }
  // One clip to the Mini, and its answer. Both buttons post the same way.
  async function micPost(url, pcm, timeout) {
    const headers = {'Content-Type': 'application/octet-stream', 'X-Jarvis-Remote': '1'};
    if (TOKEN) headers.Authorization = 'Bearer ' + TOKEN;
    let r;
    try {
      r = await fetch(url, {method: 'POST', credentials: 'same-origin', cache: 'no-store', headers, body: pcm.buffer, signal: AbortSignal.timeout(timeout)});
    } catch (e) {
      throw new Error(e && e.name === 'TimeoutError' ? 'No answer in time. Try again.' : 'No connection. Check the Wi-Fi.');
    }
    let out = {};
    try { out = await r.json(); } catch { /* not JSON */ }
    return answered(r.status, out);
  }
  // A button that records while it is held, and calls `up` when it is let
  // go. A finger that slides off at once meant to scroll, so that hold
  // sends nothing.
  function holdToTalk(ui, up) {
    const b = ui.button;
    tapsOnDown.add(b);
    if (BUZZ) arm(b);
    let from = null;
    b.addEventListener('pointerdown', e => {
      if (e.button !== 0) return;
      try { b.setPointerCapture(e.pointerId); } catch { /* an old browser */ }
      from = {x: e.clientX, y: e.clientY, at: performance.now()};
      haptic('strong'); micDown(ui);
    });
    b.addEventListener('pointermove', e => {
      if (!mic.held || mic.ui !== ui || !from || performance.now() - from.at > TALK_SLIDE_MS) return;
      if (Math.hypot(e.clientX - from.x, e.clientY - from.y) > TALK_SLIDE_PX) micDrop();
    });
    for (const t of ['pointerup', 'pointercancel', 'lostpointercapture']) b.addEventListener(t, () => { if (mic.ui === ui) up(); });
    // A keyboard or VoiceOver press has no "held": one press starts, the next sends.
    b.addEventListener('click', e => { if (e.detail === 0) { if (mic.held) up(); else micDown(ui); } });
    b.addEventListener('contextmenu', e => e.preventDefault());
  }

  const talkUi = {button: talkHold, say: talkSay, rest: () => talkSay('Hold to talk')};
  async function talkUp() {
    const pcm = micUp();
    if (!pcm) return;
    mic.busy = true; talkHold.classList.add('busy');
    talkSay('Sending');
    try {
      talkSent(talkTo || room.key);
      const out = await micPost(`/intercom?to=${encodeURIComponent(talkTo || room.key)}&voice=${encodeURIComponent(talkVoice)}`, pcm, 25000);
      if (out.ok === false) throw new Error(failed(out, 'The TV did not play it.'));
      talkSay(out.message || 'Played', Boolean(out.partial), 5000);
      say(out.message || 'Played', Boolean(out.partial));
    } catch (e) { talkSay(e.message, true, 6000); say(e.message, true); }
    finally { mic.busy = false; talkHold.classList.remove('busy'); }
  }
  // Leaving Settings ends the intercom's hold, and lets the microphone go.
  function talkLeave() { if (mic.held && mic.ui !== talkUi) return; micLeave(); }
  // Settings scrolls, and the button is in the way of a thumb.
  holdToTalk(talkUi, talkUp);

  // =============================================================== Ask
  // Hold the key on the top row, say it, let go (Chris, 2026-10-29: voice
  // back, from the phone, with no microphone in the room). The clip goes to
  // POST /listen with the room this remote is on. The Mini's ear writes it
  // down, the same router as the voice answers it, and a light or a look
  // with no room named means this room. The answer shows here, and on the
  // room's TV when it is worth seeing (server.py _answer_on_tv). Not on a
  // guest's remote: the answer can reach every room.
  const askKey = $('#ask'), askCard = $('#ask-card');
  askKey.hidden = Boolean(LOCK);
  let askTimer = 0;
  function askShow({heard = '', text = '', note = '', bad = false, stay = 0}) {
    clearTimeout(askTimer);
    setText($('#ask-heard'), heard ? '“' + heard + '”' : '');
    setText($('#ask-text'), text);
    const n = $('#ask-note');
    n.textContent = note; n.hidden = !note;
    askCard.classList.toggle('bad', bad);
    if (askCard.hidden) {
      askCard.hidden = false;
      play(askCard, [{opacity: 0, transform: 'translateY(-6px)'}, {opacity: 1, transform: 'none'}], {duration: 220});
    }
    if (stay) askTimer = setTimeout(askHide, stay);
  }
  function askHide() { clearTimeout(askTimer); askCard.hidden = true; }
  askCard.addEventListener('click', () => { if (!mic.held && !mic.busy) askHide(); });
  const askUi = {button: askKey, say: (text, bad = false, rest = 0) => askShow({text, bad, stay: rest}), rest: askHide};
  // What the TV said about the card, when it is worth a line: kept off for
  // money or health, a TV that is off, or one that could not draw it.
  function askTvNote(tv) {
    if (!tv || tv.skipped && !tv.private) return '';
    if (tv.private) return tv.message || '';
    if (tv.ok) return tv.partial ? tv.message || '' : '';
    return failed(tv, '');
  }
  async function askUp() {
    const pcm = micUp();
    if (!pcm) return;
    mic.busy = true; askKey.classList.add('busy');
    askShow({text: 'Thinking'});
    try {
      const out = await micPost(`/listen?room=${encodeURIComponent(room.key)}&show=1`, pcm, 45000);
      const answer = String(out.answer || '').trim();
      if (out.ok === false || !answer) {
        askShow({heard: out.heard || '', text: failed(out, 'That did not work.'), bad: true, stay: 8000});
        return;
      }
      askShow({heard: out.heard || '', text: answer, note: askTvNote(out.tv),
        stay: Math.min(30000, 6000 + answer.split(' ').length * 350)});
    } catch (e) { askShow({text: e.message, bad: true, stay: 8000}); }
    finally { mic.busy = false; askKey.classList.remove('busy'); }
  }
  holdToTalk(askUi, askUp);

  // ======================================================== the wallpaper
  // One picture per room. In the living room it is what the TV shows when
  // its screensaver runs on a picture, so the phone works out the TV's
  // picture the way the TV does: the one it was told to pin, or, when it
  // changes every 3 minutes, the one at this moment's place in the list.
  let shownWall = null, layer = 0;
  const accents = store.get('accents', {});
  const choice = () => ({id: null, source: 'bing', rotate: false, ...(choices[room.lights] || {}),
    saver: choices[room.lights]?.saver || 'smiski'});
  const pool = from => walls.filter(w => w.from === from);
  const nowPick = list => list.length ? list[Math.floor(Date.now() / 180000) % list.length] : null;
  function onTv() {
    if (room.key !== 'living') return null;
    const a = st.living.status?.ambient;
    if (!a || !a.sleeping || !['landscape', 'futuristic'].includes(a.scene)) return null;
    const list = pool(a.scene === 'landscape' ? 'bing' : 'wallhaven');
    return list.find(w => w.id === a.wallpaper) || nowPick(list);
  }
  // The room's photo: the one its photo screensaver shows, or would.
  function photoWall() {
    if (!walls.length) return null;
    const tv = onTv();
    if (tv) return tv;
    const c = choice();
    if (c.rotate) return nowPick(pool(c.source)) || walls[0];
    return walls.find(w => w.id === c.id) || pool(c.source)[0] || walls[0];
  }
  // The phone wears the room's screensaver (Chris, 2026-10-09: the phone
  // "doesn't match up to the screensaver from the theme"). A theme, a Smiski
  // clip or a drawn scene shows its poster (design/screensavers/posters,
  // made by tools/theme_posters.mjs): what the TV shows asleep, or what
  // rests under its home screen once awake, else the room's pick. Only the
  // photo screensaver shows a photo, as before. A phone held upright gets
  // the poster cut for it (-tall).
  const SCENE_POSTERS = ['smiski-day', 'smiski-night', 'smiski-dark', 'flow', 'aurora', 'sky'];
  const smiskiNow = () => { const h = new Date().getHours(); return h < 6 || h >= 18 ? 'smiski-night' : 'smiski-day'; };
  // Every theme has a poster under its own id, so a theme's id is enough
  // before the theme list has come.
  const THEME_ID = /^\d\d-[a-z0-9-]+$/;
  const posterId = id => id === 'smiski' ? smiskiNow()
    : SCENE_POSTERS.includes(id) || themes.some(t => t.id === id) || (!themes.length && THEME_ID.test(id || '')) ? id : null;
  function saverShown() {
    const a = here().status?.ambient;
    for (const id of [a?.sleeping ? a.view : null, a?.under, room.key === 'living' ? a?.view : null])
      if (posterId(id)) return id;
    return choice().saver;
  }
  // A picture that did not load is tried again a minute later: through the
  // tunnel one can time out and come the next time. A blank one (below)
  // stays out until the page loads again.
  const noPoster = new Map();
  const missing = src => (noPoster.get(src) || 0) > Date.now();
  function posterWall() {
    const id = saverShown(), p = id === 'photos' ? null : posterId(id);
    if (!p) return null;
    const big = '/tvos/themes/posters/' + p + (innerHeight > innerWidth ? '-tall' : '') + '.jpg';
    // A poster that does not come falls back to its small tile, then to
    // the picture the Settings page shows.
    const tile = '/tvos/themes/posters/' + p + '-tile.jpg';
    const small = /^\d\d-/.test(p) ? '/tvos/themes/thumbs/' + p + '.jpg' : p.startsWith('smiski') ? '/tvos/video/' + p + '.jpg' : '';
    const src = [big, tile, small].find(u => u && !missing(u));
    if (!src) return null;
    return {id: 'saver:' + src, phone: src, sample: src, own: true, saver: id, from: 'saver', title: saverLabel(id)};
  }
  // The last picture this phone showed for each room, kept small in its
  // own storage (Chris, 2026-11-03: the background is "sometimes just
  // black"). remote.html puts it up before the first paint, and it lies
  // under the real picture (--keep, remote.css). So a poster that is slow
  // through the tunnel, or does not come, shows the room's last picture.
  // Until the room's pick is known (/wallpapers), the phone asks for that
  // same picture again, not a guess that changes a second later.
  const keptWalls = store.get('wallKeep', {}), wallBox = $('.wall');
  let wallsRead = false, wornKeep = '';
  function wearKept() {
    // Only the same theme lies under the new picture: another one showed
    // as the room's for a moment (Chris, 2026-11-06).
    const kept = keptWalls[room.key], k = kept?.keep;
    const same = !kept?.saver || posterId(kept.saver) === posterId(saverShown());
    const want = same && typeof k === 'string' && /^data:image\/jpeg;base64,[\w+/=]+$/.test(k) ? k : '';
    if (want === wornKeep) return;
    wornKeep = want;
    if (want) wallBox.style.setProperty('--keep', 'url("' + want + '")'); else wallBox.style.removeProperty('--keep');
  }
  // The picture that just came, drawn 64 px wide and cut to the screen's
  // shape. One dark colour from edge to edge is a theme shot that drew
  // nothing (99-clay-clock's posters, 2026-11-03), so it answers 'blank'
  // and is not kept. Another site's photo cannot be read here, so it is
  // never kept.
  function keepWall(w, img) {
    try {
      const W = 64, H = Math.round(W * innerHeight / Math.max(1, innerWidth));
      const c = el('canvas', {width: W, height: H}), g = c.getContext('2d', {willReadFrequently: true});
      const k = Math.max(W / img.naturalWidth, H / img.naturalHeight), dw = img.naturalWidth * k, dh = img.naturalHeight * k;
      g.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
      const d = g.getImageData(0, 0, W, H).data;
      let lo = 255, hi = 0;
      for (let i = 0; i < d.length; i += 4) {
        const y = (d[i] * 2 + d[i + 1] * 5 + d[i + 2]) / 8;
        if (y < lo) lo = y;
        if (y > hi) hi = y;
      }
      if (hi - lo < 6 && hi < 72) return 'blank';
      keptWalls[room.key] = {src: w.phone, title: w.title || '', saver: w.saver || '', keep: c.toDataURL('image/jpeg', .7)};
      store.set('wallKeep', keptWalls);
      wearKept();
    } catch { /* another site's photo */ }
    return '';
  }
  function currentWall() {
    // Themes only (Chris, 2026-11-06: "there should be no more
    // backgrounds, it's just themes nowadays"). The room's pick comes in
    // the page (#boot), so the theme shows from the first paint. The last
    // picture kept stands in only when there is no answer at all.
    const w = posterWall();
    if (w) return w;
    const k = keptWalls[room.key];
    if (!wallsRead && k?.src && !missing(k.src)) return {id: 'saver:' + k.src, phone: k.src, sample: k.src, own: true, saver: k.saver, from: 'saver', title: k.title};
    return null;
  }
  async function loadWalls() {
    try {
      const got = await call('/wallpapers', undefined, {timeout: 15000});
      walls = got.wallpapers || [];
      choices = got.rooms || {};
      themes = got.themes || [];
      layouts = got.layouts || {};
      if (got.prefs) prefs = got.prefs;
      wallsRead = true;
    } catch { /* keep what we have */ }
    paintWall();
    if (panel === 'settings') paintSettings();
    paintGallery();
    paintHomeThemes();
  }
  function paintWall() {
    // The app tiles wear the look of what the room's TV shows (tvos/skins.js).
    window.JarvisSkins?.wear(document.documentElement, saverShown());
    const w = currentWall();
    paintCredit(w);
    wearKept();
    if (!w || w.id === shownWall) return;
    shownWall = w.id;
    const imgs = [$('#wall-a'), $('#wall-b')], next = imgs[1 - layer];
    next.onload = () => {
      if (shownWall !== w.id) return;
      // A blank poster is the theme's own dark ground (99-clay-clock under
      // a home screen). It shows as it is: the next picture in line is the
      // theme's card, with words, and a photo is not a theme. It is not
      // kept as the room's last picture.
      if (w.own) keepWall(w, next);
      imgs[layer].classList.remove('on'); next.classList.add('on'); layer = 1 - layer;
    };
    next.onerror = () => {
      if (w.own) noPoster.set(w.phone, Date.now() + 60000);
      if (shownWall === w.id) { shownWall = null; if (w.own) paintWall(); }
    };
    next.src = w.phone;
    theme(w);
  }
  function paintCredit(w = currentWall()) {
    // The picture's name rises in once the panel has gone.
    const box = $('#credit'), want = panel === null && Boolean(w);
    reveal(box, want, 'credit');
    if (!want) return;
    if (w.own) {
      $('#credit-title').textContent = w.title;
      $('#credit-line').textContent = 'Screensaver on the ' + room.tv;
      $('#credit-tv').textContent = '';
      return;
    }
    const art = w.from !== 'bing';
    const title = w.title || (art ? 'Curated art' : 'Bing photo');
    $('#credit-title').textContent = title.charAt(0).toUpperCase() + title.slice(1);
    $('#credit-line').textContent = art ? 'Curated art from Wallhaven' : w.credit || 'Bing photo of the day';
    const tv = onTv();
    $('#credit-tv').textContent = tv && tv.id === w.id ? 'On the living room TV now' : '';
  }
  // The accent colour and the glass come from the picture itself. A bright
  // picture gets darker glass, so white text stays readable on it. iOS
  // paints the page's background colour behind the status bar, so that
  // colour is the one at the top of the picture.
  async function theme(w) {
    let t = accents[w.id];
    if (!t || !t.top) {
      // A sample kept from before has no top colour; it stays if this fails.
      const fresh = await sample(w);
      if (fresh) {
        t = fresh;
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
    if (t.top) root.setProperty('--top-tint', t.top);
    else root.removeProperty('--top-tint');
  }
  async function sample(w) {
    try {
      const r = await fetch(w.own ? w.sample : '/photo?src=' + encodeURIComponent(w.sample), {credentials: 'same-origin',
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
    const glass = (0.2 + light * 0.28).toFixed(2), scrim = (0.04 + light * 0.24).toFixed(2);
    const top = topOf(d);
    if (weight / (n || 1) < 0.02) return {accent: '#ffd2a1', glass, scrim, top};
    let hue = Math.atan2(y, x) * 180 / Math.PI;
    if (hue < 0) hue += 360;
    return {accent: `hsl(${Math.round(hue)}, 85%, 74%)`, glass, scrim, top};
  }
  // The mean colour of the top 3 rows of the 32 x 32 sample, middle half
  // only: the phone shows a wide picture cut to the middle.
  function topOf(d) {
    const sum = [0, 0, 0];
    let n = 0;
    for (let row = 0; row < 3; row++) {
      for (let col = 8; col < 24; col++) {
        const i = (row * 32 + col) * 4;
        sum[0] += d[i]; sum[1] += d[i + 1]; sum[2] += d[i + 2]; n++;
      }
    }
    return `rgb(${sum.map(v => Math.round(v / n)).join(', ')})`;
  }

  // ========================================================== Settings
  // Things set once: the scenes, the wallpaper and how the TV behaves.
  // Tonight's controls (power, input, sleep, the screensaver) live on the TV
  // tab. The status check repaints Settings every 3 seconds, and rebuilding
  // a row that did not change would snap a scrolled row back to its start.
  let wallsKey = '', sceneRowsKey = '';
  // The Screensaver tabs. Photos and Art are pictures from the gallery. The
  // other two are things the screensaver draws or plays (tvos/standby.js):
  // the Smiski clips, taking turns by the hour or one held up, and the
  // three drawn scenes with the fifty themes after them.
  const isPhotos = s => s === 'bing' || s === 'wallhaven';
  function isFav(id) { return prefs.favorites.includes(id); }
  function isGone(id) { return prefs.deleted.includes(id); }
  const photoSource = () => isPhotos(source) ? source : choice().source || 'bing';
  const tabOf = id => id === 'photos' ? null : id.startsWith('smiski') ? 'smiski' : 'themes';
  const SMISKI = [['smiski', 'Auto'], ['smiski-day', 'Day'], ['smiski-night', 'Night'], ['smiski-dark', 'Dark']];
  const DRAWN = [['flow', 'Flow'], ['aurora', 'Aurora'], ['sky', 'Outside']];
  function saverTiles(tab) {
    // The themes come newest first (the Mini sends them so), and the three
    // drawn scenes, the oldest of all, close the row.
    // A favourite comes first; a deleted theme is left out, unless it is
    // the one the TV rests on.
    if (tab === 'themes') {
      const saver = choice().saver, kept = themes.filter(t => !isGone(t.id) || t.id === saver);
      return [...kept.filter(t => isFav(t.id)), ...kept.filter(t => !isFav(t.id))]
        .map(t => ({id: t.id, name: t.name, img: '/tvos/themes/thumbs/' + t.id + '.jpg', fav: isFav(t.id)}))
        .concat(DRAWN.map(([id, name]) => ({id, name})));
    }
    // Auto wears the clip the hour would play: day from 6 AM to 6 PM.
    const h = new Date().getHours(), now = h < 6 || h >= 18 ? 'smiski-night' : 'smiski-day';
    return SMISKI.map(([id, name]) => ({id, name, img: '/tvos/video/' + (id === 'smiski' ? now : id) + '.jpg'}));
  }
  const saverLabel = id => id === 'smiski' ? 'Smiski' : id.startsWith('smiski-') ? 'Smiski ' + id.slice(7)
    : DRAWN.find(x => x[0] === id)?.[1] || themes.find(t => t.id === id)?.name || 'Screensaver';
  function paintSettings() {
    const c = choice();
    // Themes only (2026-11-06): no Photos or Art tab.
    if (!source || isPhotos(source)) source = tabOf(c.saver) || 'themes';
    const photos = isPhotos(source);
    $('#wall-note').textContent = photos ? 'Picking one shows it on the ' + room.tv + ' as its screensaver, and here behind the glass.'
      : 'What the ' + room.tv + ' shows when it rests.';
    for (const b of $$('[data-source]')) b.setAttribute('aria-pressed', String(b.dataset.source === source));
    const showing = photoWall();
    const list = photos ? pool(source).slice(0, 24) : saverTiles(source);
    const key = [room.key, source, list.map(w => w.id + (w.img || '') + (w.fav ? '*' : '')).join()].join('|');
    if (key !== wallsKey) {
      wallsKey = key;
      $('#walls').classList.toggle('wide', !photos);
      // A tile shows the theme's poster, sharper than the small still,
      // and the small still until a poster is made.
      const pic = t => {
        const img = el('img', {src: tileSrc(t.id), alt: '', loading: 'lazy', decoding: 'async'});
        img.onerror = () => { img.onerror = null; if (t.img) img.src = t.img; else img.replaceWith(el('i', {class: 'drawn ' + t.id})); };
        return img;
      };
      refill($('#walls'), !photos ? list.map(t => el('button', {type: 'button', class: 'wall-pick',
        'data-saver': t.id, 'aria-label': t.name + (t.fav ? ', a favorite' : ''), onclick: () => pickSaver(t)},
      pic(t), t.fav ? el('i', {class: 'fav'}, icon('star', 's12')) : null,
      el('span', {}, t.name)))
        : (list.length ? list.map(w => el('button', {type: 'button', class: 'wall-pick',
          'data-id': w.id, 'aria-label': w.title || w.credit || 'Wallpaper', onclick: () => pickWall(w)},
        el('img', {src: w.thumb, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer'}),
        el('span', {}, (w.from === 'bing' ? w.credit || w.title : w.title) || 'Picture'))) : [el('p', {class: 'note'}, 'No pictures yet. The Mini fetches new ones every 6 hours.')]));
    }
    // The ring is on the screensaver the TV rests on, and on nothing else.
    for (const b of $$('#walls [data-id]')) b.setAttribute('aria-pressed', String(c.saver === 'photos' && Boolean(showing) && showing.id === b.dataset.id));
    for (const b of $$('#walls [data-saver]')) b.setAttribute('aria-pressed', String(c.saver === b.dataset.saver));
    appear($('#rotate-row'), photos);
    paintLayout();
    $('#rotate').checked = Boolean(c.rotate);
    if (room.key === 'living') {
      const idle = here().status?.ambient?.idleMinutes;
      $('#idle').textContent = idle === 0 ? 'Only by hand' : (idle ?? 5) + ' min';
    } else {
      const lock = st.bedroom.lock || {};
      $('#hands-off').checked = Boolean(lock.locked || lock.on || lock.active);
    }
    $('#speed').value = String(speed);
    $('#speed-text').textContent = speed + '×';
    paintWifi();
    paintSceneList();
  }

  // ---------------------------------------------------------- the scenes
  // Every scene in both rooms, each with what it does. A tap opens it to
  // change; New scene makes one for the room the remote is on.
  const lookLabel = (r, id) => {
    const p = st[r].looks.find(x => x.name === id);
    return p ? p.label || p.name.replace(/_/g, ' ') : id.replace(/_/g, ' ');
  };
  const sceneLine = sc => [sc.look ? lookLabel(sc.room, sc.look) : '', sc.app ? (BY_ID[sc.app]?.name || sc.app) : '',
    sc.sleep ? 'sleep in ' + sc.sleep + ' min' : ''].filter(Boolean).join(' · ');
  function paintSceneList() {
    const list = [...sceneList].sort((a, b) => (a.room === room.key ? 0 : 1) - (b.room === room.key ? 0 : 1));
    const key = JSON.stringify([room.key, list]);
    if (key === sceneRowsKey) return;
    sceneRowsKey = key;
    refill($('#scene-list'), list.map(sc => el('button', {type: 'button', class: 'scene-row',
      'aria-label': 'Change ' + sc.name, onclick: () => editScene(sc)},
    el('span', {class: 'lines'}, el('span', {}, sc.name), el('span', {class: 'note'}, sceneLine(sc))),
    el('span', {class: 'room'}, ROOMS[sc.room]?.name || ''))));
  }

  // The scene sheet: a name, a look, an app and (bedroom) a sleep timer.
  const sceneSheet = $('#scene-dialog');
  let sceneTarget = null, sceneRoom = room;
  const option = (value, text) => el('option', {value}, text);
  function fillLooks(want) {
    const sel = $('#scene-look'), looks = st[sceneRoom.key].looks;
    sel.replaceChildren(option('', 'Leave them as they are'),
      ...looks.map(p => option(p.name, p.label || p.name.replace(/_/g, ' '))));
    // A look not read yet keeps its place, so saving never drops it.
    if (want && !looks.some(p => p.name === want)) sel.append(option(want, want.replace(/_/g, ' ')));
    sel.value = want || '';
  }
  function paintSceneSheet() {
    const app = $('#scene-app').value;
    appear($('#scene-resume-row'), app);
    $('#scene-sleep-row').hidden = sceneRoom.key !== 'bedroom';
  }
  function editScene(sc) {
    sceneTarget = sc || null;
    sceneRoom = sc ? ROOMS[sc.room] || room : room;
    $('#scene-dialog-title').textContent = sc ? 'Change scene' : 'New scene · ' + sceneRoom.name;
    $('#scene-name').value = sc ? sc.name : '';
    fillLooks(sc?.look || '');
    if (!st[sceneRoom.key].looks.length) loadLooks(sceneRoom).then(() => { if (sceneSheet.open) fillLooks($('#scene-look').value); });
    $('#scene-app').replaceChildren(option('', 'No app'), ...APPS.filter(a => inRoom(a, sceneRoom)).map(a => option(a.id, a.name)));
    $('#scene-app').value = sc?.app || '';
    $('#scene-resume').checked = sc ? sc.resume !== false : true;
    $('#scene-sleep').value = String(sc?.sleep || 0);
    $('#scene-delete').hidden = !sc;
    paintSceneSheet();
    openSheet(sceneSheet);
    if (!sc) $('#scene-name').focus();
  }
  $('#scene-app').addEventListener('change', paintSceneSheet);
  $('#new-scene').addEventListener('click', () => editScene(null));
  $('#scene-cancel').addEventListener('click', () => closeSheet(sceneSheet));
  $('#scene-form').addEventListener('submit', async e => {
    e.preventDefault();
    const name = $('#scene-name').value.trim();
    if (!name) return;
    const row = {name, room: sceneRoom.key};
    if (sceneTarget) row.id = sceneTarget.id;
    const look = $('#scene-look').value, app = $('#scene-app').value, sleep = Number($('#scene-sleep').value);
    if (look) row.look = look;
    if (app) { row.app = app; row.resume = $('#scene-resume').checked; }
    if (sceneRoom.key === 'bedroom' && sleep) row.sleep = sleep;
    $('#scene-save').disabled = true;
    try {
      const out = await call('/remote/scenes/save', row);
      if (out.ok === false) throw new Error(failed(out, 'The scene was not saved.'));
      sceneList = out.scenes || sceneList;
      closeSheet(sceneSheet);
      say('Saved ' + name);
      paintSceneChips(); paintSceneList();
    } catch (err) { say(err.message, true); }
    finally { $('#scene-save').disabled = false; }
  });
  $('#scene-delete').addEventListener('click', async () => {
    const sc = sceneTarget;
    if (!sc || !confirm('Delete the scene "' + sc.name + '"?')) return;
    try {
      const out = await call('/remote/scenes/delete', {id: sc.id});
      if (out.ok === false) throw new Error(failed(out, 'The scene was not deleted.'));
      sceneList = out.scenes || sceneList.filter(x => x.id !== sc.id);
      closeSheet(sceneSheet);
      say('Deleted ' + sc.name);
      paintSceneChips(); paintSceneList();
    } catch (err) { say(err.message, true); loadScenes(); }
  });

  // A sheet grows in by CSS. Closing fades it and its shade out first, then
  // closes it for real. Escape, a tap on the shade and the buttons all come
  // through here.
  function openSheet(d) {
    if (d._closing) { halt(d); d._shade?.cancel(); d._closing = false; d.inert = false; }
    if (!d.open) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); }
  }
  function closeSheet(d) {
    if (!d.open || d._closing) return;
    const shut = () => {
      d._closing = false; d.inert = false; halt(d); d._shade?.cancel(); d._shade = null;
      if (d.close) d.close(); else d.removeAttribute('open');
    };
    const a = play(d, [{opacity: 1, transform: 'none'}, {opacity: 0, transform: 'scale(.96)'}], {duration: 160, fill: 'forwards'});
    if (!a) { shut(); return; }
    d._closing = true; d.inert = true;
    a.onfinish = shut;
    try { d._shade = d.animate([{opacity: 1}, {opacity: 0}], {duration: 160, fill: 'forwards', pseudoElement: '::backdrop'}); } catch { /* older Safari */ }
  }
  // ---------------------------------------------------------------- camera
  // The bedroom camera on the phone's Home (Chris, 2026-12-06). The picture
  // is one held connection (/cam/live.mjpg) that the Mini feeds frame by
  // frame, and it is let go the moment the sheet closes or the phone hides
  // the page: a stream nobody watches still costs the Mini. A picture
  // cannot send a header, so on the home network the token rides its
  // address, the way the old panel's did.
  const camSheet = $('#cam-sheet');
  const camUrl = path => path + '?t=' + Date.now() + (TOKEN ? '&token=' + encodeURIComponent(TOKEN) : '');
  let camSeen = null, camTimer = 0;
  const camWords = c => !c ? 'No answer from the camera.'
    : !c.guard ? 'The camera is not running.'
    : c.off ? 'Off'
    : c.call ? 'On a call'
    : (c.recording ? 'Recording' : 'Not recording') + lockWords(c);
  // Lockdown (2026-12-19): on, or how long until its alerts start.
  const lockWords = c => {
    if (!c || !c.armed) return '';
    // A clock time, not a countdown: the line is read every few seconds, not every second.
    if (!c.armed_from || c.armed_from * 1000 <= Date.now()) return ' · Lockdown on';
    return ' · Lockdown from ' + new Date(c.armed_from * 1000).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
  };
  function paintCam() {
    const c = camSeen, isBed = room.key === 'bedroom';
    for (const line of [$('#cam-line'), $('#cam-line-set')]) if (line) line.textContent = c ? camWords(c) : '';
    const camHead = $('#cam-head'), restCam = $('#rest-cam');
    if (camHead) camHead.hidden = !isBed;
    if (restCam) restCam.hidden = !isBed;
    // Lock / Unlock: a pill on the Home row, a key on the asleep page.
    const locked = Boolean(c && c.armed), up = Boolean(c && c.guard);
    const pill = $('#home-lock'), key = $('#rest-lock');
    if (pill && !pill.disabled) { pill.hidden = !isBed || !up; pill.textContent = locked ? 'Unlock' : 'Lock'; }
    if (key && !key.disabled) {
      key.hidden = !isBed || !up; key.classList.toggle('on', locked);
      key.setAttribute('aria-label', locked ? 'Unlock' : 'Lock');
      key.querySelector('use').setAttribute('href', locked ? '#i-lock' : '#i-unlock');
    }
    if (!camSheet || !camSheet.open) return;
    const bits = [camWords(c)];
    if (c && c.guard && !c.off && c.last_motion) bits.push('last movement ' + String(c.last_motion).slice(0, 5));
    $('#cam-status').textContent = bits.join(' · ');
    $('#cam-rec').checked = Boolean(c && c.guard && !c.off);
    $('#cam-armed').checked = Boolean(c && c.armed);
    const live = $('#cam-live'), none = $('#cam-none'), can = Boolean(c && c.guard && !c.off && c.snap_at !== null);
    if (can && live.hidden && !live.dataset.failed) { live.src = camUrl('/cam/live.mjpg'); live.hidden = false; none.hidden = true; }
    if (!can) { camStop(); none.hidden = false; none.textContent = !c ? 'No answer from the camera.' : c.off ? 'The camera is off.' : !c.guard ? 'The camera is not running.' : 'No picture yet.'; }
  }
  function camStop() {
    const live = $('#cam-live');
    if (!live) return;
    live.hidden = true; live.removeAttribute('src'); delete live.dataset.failed;
  }
  async function readCam() {
    if (!$('#cam-head')) return;
    try { camSeen = await call('/cam'); } catch { camSeen = null; }
    paintCam();
  }
  if (camSheet) {
    const live = $('#cam-live');
    let camRetry = 0;
    // A stream that will not open: one still is better than a broken picture,
    // and retry live video after 10 s while the sheet stays open.
    live.addEventListener('error', () => {
      if (live.hidden || live.dataset.failed) return;
      live.dataset.failed = '1';
      live.src = camUrl('/cam/snap.jpg');
      clearTimeout(camRetry);
      camRetry = setTimeout(() => {
        if (!camSheet.open || document.hidden) return;
        delete live.dataset.failed;
        live.src = camUrl('/cam/live.mjpg');
      }, 10000);
    });
    const openCam = () => {
      haptic(); openSheet(camSheet); $('#cam-none').hidden = false; $('#cam-none').textContent = 'Loading…';
      readCam();
      clearInterval(camTimer);
      camTimer = setInterval(() => { if (camSheet.open && !document.hidden) readCam(); }, 5000);
    };
    // Two ways in: the Camera row on Home, and a key on the asleep page, so
    // the room is one tap away with the TV off.
    $('#home-cam').addEventListener('click', openCam);
    $('#rest-cam')?.addEventListener('click', openCam);
    $('#settings-cam')?.addEventListener('click', openCam);
    camSheet.addEventListener('close', () => { clearInterval(camTimer); clearTimeout(camRetry); camStop(); });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) camStop(); else if (camSheet.open) readCam();
    });
    const flip = (box, path, good) => box.addEventListener('change', async () => {
      const on = box.checked;
      try {
        const out = await call(path, {on});
        if (out.ok === false) throw new Error(failed(out, 'The camera did not take that.'));
        say(good(on));
      } catch (e) { box.checked = !on; say(e.message, true); }
      // guard.py reads its folder twice a second and writes its status every 5 s.
      setTimeout(readCam, 1200); setTimeout(readCam, 6000);
    });
    flip($('#cam-rec'), '/cam/power', on => on ? 'Camera on' : 'Camera off');
    flip($('#cam-armed'), '/cam/arm', on => on ? 'Lockdown starts in 1 minute' : 'Lockdown off');
    // One tap, on Home or the asleep page: Lock starts Lockdown (alerts in a minute), Unlock ends it.
    for (const b of [$('#home-lock'), $('#rest-lock')].filter(Boolean)) b.addEventListener('click', async () => {
      const on = !(camSeen && camSeen.armed);
      haptic(); b.disabled = true;
      try {
        const out = await call('/cam/arm', {on});
        if (out.ok === false) throw new Error(failed(out, 'The camera did not take that.'));
        camSeen = {...(camSeen || {}), armed: on, armed_from: on ? out.from : null};
        say(on ? 'Lockdown starts in 1 minute' : 'Lockdown off');
      } catch (e) { say(e.message, true); }
      b.disabled = false; paintCam();
      setTimeout(readCam, 1200); setTimeout(readCam, 6000);
    });
    // The Home line, a moment after the page is up: not one more request at open.
    setTimeout(readCam, 1500);
  }

  for (const d of [sceneSheet, $('#tv-sheet'), $('#colour'), $('#send-sheet'), camSheet, $('#alarm-sheet')].filter(Boolean)) {
    d.addEventListener('cancel', e => { e.preventDefault(); closeSheet(d); });
    // A tap on the shade around the sheet closes it.
    d.addEventListener('click', e => {
      if (e.target !== d) return;
      const r = d.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeSheet(d);
    });
    for (const b of d.querySelectorAll('[data-close]')) b.addEventListener('click', () => closeSheet(d));
  }

  // ------------------------------------------------------------- alarms
  // The bedroom's alarms (homectl/alarms.py), drawn from what GET /wake last
  // said. Chris, 2026-12-25: "a schedule similar to how Apple does it".
  // Every change goes to POST /wake, which answers with the whole list. A
  // guest's page has none of this.
  const alarmsBox = $('#alarms'), alarmSheet = $('#alarm-sheet');
  const DAY = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
  const WEEK = [6, 0, 1, 2, 3, 4, 5];           // Sunday first, as on the iPhone
  // The Mini writes its own clock into every time, so the words come off the
  // text and stay right on a phone in another time zone.
  const alarmClock = iso => clock(iso.slice(11, 16));
  function alarmDay(iso, short = false) {
    const d = new Date(iso.slice(0, 10) + 'T12:00'), t = new Date(); t.setHours(12, 0, 0, 0);
    const n = Math.round((d - t) / 864e5);
    if (n === 0) return 'Today';
    if (n === 1) return 'Tomorrow';
    const name = DAY[(d.getDay() + 6) % 7];
    return n < 7 ? (short ? name.slice(0, 3) : name) : `${name.slice(0, 3)}, ${d.toLocaleDateString('en-US', {month: 'short', day: 'numeric'})}`;
  }
  function daysText(days) {
    const k = [...days].sort().join('');
    if (!k) return 'Once';
    if (k === '0123456') return 'Every day';
    if (k === '01234') return 'Weekdays';
    if (k === '56') return 'Weekends';
    if (days.length === 1) return 'Every ' + DAY[days[0]];
    return WEEK.filter(d => days.includes(d)).map(d => DAY[d].slice(0, 3)).join(', ');
  }
  // 8:35 with a small AM.
  const bigTime = hm => { const [t, half] = clock(hm).split(' '); return [t, el('small', {}, half)]; };
  const minutesBefore = (hm, n) => { const [h, m] = hm.split(':').map(Number), at = (h * 60 + m - n + 1440) % 1440; return clock(String(Math.floor(at / 60)).padStart(2, '0') + ':' + String(at % 60).padStart(2, '0')); };
  function alarmLine() {
    if (!wake) return 'Bedroom';
    if (wake.state === 'sunrise') return 'Sunrise now';
    if (wake.state === 'ringing') return 'Ringing';
    if (wake.next) return `${alarmDay(wake.next)}, ${alarmClock(wake.next)}`;
    return 'Off';
  }
  function paintAlarms() {
    if (!alarmsBox) return;
    $('#alarms-card-line').textContent = $('#wake-line').textContent = alarmLine();
    if (!alarmsBox.open || !wake) return;
    const {state, next, skipped} = wake, list = wake.alarms || [];
    const rising = state === 'sunrise', rings = state === 'ringing';
    const at = rising ? wake.ring_at : next;
    $('#al-next').classList.toggle('dim', !at && !rings);
    $('#al-kind').textContent = rings ? 'Now' : rising ? 'Sunrise now' : at ? alarmDay(at) : '';
    $('#al-kind').hidden = !at && !rings;
    $('#al-time').replaceChildren(...(rings ? ['Ringing'] : at ? bigTime(at.slice(11, 16)) : [list.length ? 'All alarms are off' : 'No alarms']));
    $('#al-when').textContent = rings ? wake.music || '' : rising ? 'The lights are rising' : at && wake.sunrise ? 'Sunrise at ' + minutesBefore(at.slice(11, 16), wake.sunrise) : '';
    $('#al-when').parentElement.hidden = !at && !rings;
    $('#al-skip').textContent = rings || (rising && !wake.alarm) ? 'Stop' : 'Skip';
    $('#al-skipped').hidden = !skipped;
    if (skipped) $('#al-skipped-text').textContent = `${alarmDay(skipped.at, true)} ${alarmClock(skipped.at)} skipped` + (skipped.why === 'lights' ? ', lights off' : '');
    $('#al-list').replaceChildren(...list.map(a => el('div', {class: 'al-item' + (a.on ? '' : ' off'), data: {alarm: a.id}},
      el('button', {type: 'button', onclick: () => openAlarm(a)},
        el('span', {class: 't'}, ...bigTime(a.time)),
        el('span', {class: 'd'}, [a.label, daysText(a.days), a.sunrise ? 'sunrise ' + a.sunrise + ' min' : '', a.music ? 'music' : a.tv ? 'TV' : ''].filter(Boolean).join(' · '))),
      Object.assign(el('input', {type: 'checkbox', switch: true, class: 'switch', 'aria-label': clock(a.time) + ', ' + daysText(a.days),
        onchange: e => { const on = e.target.checked; e.target.closest('.al-item').classList.toggle('off', !on); alarmDo({action: 'set', id: a.id, on}); }}), {checked: a.on}))));
  }
  // One change at a time, in the order they were pressed: two quick flips of
  // a switch must not land the wrong way round.
  let alarmTurn = Promise.resolve();
  function alarmDo(body, words = '', path = '/wake') {
    return alarmTurn = alarmTurn.then(async () => {
      try {
        const out = await call(path, body, {timeout: 20000});
        if (out.ok === false) throw new Error(failed(out, 'The alarm did not change.'));
        if (path === '/wake') takeWake(out); else takeWake(await call('/wake'));
        if (words) say(words);
        return true;
      } catch (e) { say(e.message, true); return false; }
      finally { paintWake(); }
    });
  }
  function openAlarms() { openSheet(alarmsBox); alarmsBox.focus({preventScroll: true}); paintAlarms(); readWake(); }

  // A wheel: the values over and over, so it turns either way without an end.
  // It snaps to a row, and the row in the middle is the value.
  const ROW = 40;
  function timeWheel(box, name, values, turns) {
    const n = values.length, rowsAll = [];
    for (let t = 0; t < turns; t++) for (const v of values) rowsAll.push(el('div', {}, v));
    box.replaceChildren(...rowsAll);
    const top = () => Math.max(0, Math.min(rowsAll.length - 1, Math.round(box.scrollTop / ROW)));
    const tell = () => { const i = top() % n; box.setAttribute('aria-valuenow', i); box.setAttribute('aria-valuetext', values[i]); };
    const go = (i, smooth) => box.scrollTo({top: i * ROW, behavior: smooth && !matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant'});
    for (const [k, v] of Object.entries({role: 'spinbutton', tabindex: '0', 'aria-label': name, 'aria-valuemin': 0, 'aria-valuemax': n - 1})) box.setAttribute(k, v);
    let was = -1;
    box.addEventListener('scroll', () => { const i = top(); if (i === was) return; if (was >= 0) haptic(); was = i; tell(); wheelsMoved(); }, {passive: true});
    box.addEventListener('click', e => { const i = rowsAll.indexOf(e.target); if (i >= 0) go(i, true); });
    box.addEventListener('keydown', e => {
      const by = {ArrowUp: -1, ArrowDown: 1, PageUp: -10, PageDown: 10}[e.key];
      if (!by) return;
      e.preventDefault(); go(Math.max(0, Math.min(rowsAll.length - 1, top() + by)));
    });
    return {get: () => top() % n, set: i => { was = -1; go(Math.floor(turns / 2) * n + i); tell(); }};
  }
  let wheels = null, alarmId = null, alarmDays = [], alarmRise = 20;
  const wheelTime = () => { const h = wheels.hour.get(), m = wheels.minute.get(); return String((h + (wheels.half.get() ? 12 : 0)) % 24).padStart(2, '0') + ':' + String(m).padStart(2, '0'); };
  function wheelsMoved() { if (wheels) $('#al-rise-text').textContent = alarmRise ? 'Starts at ' + minutesBefore(wheelTime(), alarmRise) : ''; }
  function paintAlarmSheet() {
    for (const b of $$('#al-days button')) b.setAttribute('aria-pressed', String(alarmDays.includes(Number(b.dataset.day))));
    $('#al-days-text').textContent = daysText(alarmDays);
    for (const b of $$('#al-rise button')) b.setAttribute('aria-pressed', String(Number(b.dataset.rise) === alarmRise));
    // Music comes out of the TV, and an alarm needs lights or the TV.
    $('#al-music').disabled = !$('#al-tv').checked;
    const cantSave = !alarmRise && !$('#al-tv').checked;
    $('#alarm-save').disabled = cantSave;
    $('#alarm-save').title = cantSave ? 'Turn on Sunrise or Morning on the TV to save' : '';
    wheelsMoved();
  }
  function openAlarm(a = null) {
    alarmId = a?.id || null;
    alarmDays = a ? [...a.days] : [];
    alarmRise = a ? a.sunrise : 20;
    $('#alarm-sheet-title').textContent = a ? 'Edit alarm' : 'Add alarm';
    $('#al-tv').checked = a ? a.tv : true;
    $('#al-music').checked = a ? a.music : true;
    $('#al-label').value = a?.label || '';
    $('#al-delete').hidden = !a;
    openSheet(alarmSheet);
    alarmSheet.scrollTop = 0;
    // The rows have a height only once the sheet is open.
    wheels ||= {hour: timeWheel($('#al-hour'), 'Hour', ['12', ...Array.from({length: 11}, (_, i) => String(i + 1))], 21),
      minute: timeWheel($('#al-minute'), 'Minute', Array.from({length: 60}, (_, i) => String(i).padStart(2, '0')), 7),
      half: timeWheel($('#al-half'), 'AM or PM', ['AM', 'PM'], 1)};
    const [h, m] = (a?.time || '08:00').split(':').map(Number);
    wheels.hour.set(h % 12); wheels.minute.set(m); wheels.half.set(h < 12 ? 0 : 1);
    paintAlarmSheet();
  }
  if (alarmsBox) {
    for (const id of ['#open-alarms', '#wake-row']) $(id).addEventListener('click', openAlarms);
    $('#alarms-done').addEventListener('click', () => closeSheet(alarmsBox));
    alarmsBox.addEventListener('cancel', e => { if (e.target !== alarmsBox) return; e.preventDefault(); closeSheet(alarmsBox); });
    $('#alarm-add').addEventListener('click', () => openAlarm());
    $('#al-skip').addEventListener('click', () => {
      if (!wake) return;
      if (wake.state === 'ringing' || (wake.state === 'sunrise' && !wake.alarm)) alarmDo({}, 'Alarm off', '/wake/stop');
      else alarmDo({action: 'skip', id: wake.state === 'sunrise' ? wake.alarm : wake.next_id});
    });
    $('#al-undo').addEventListener('click', () => { if (wake?.skipped) alarmDo({action: 'undo', id: wake.skipped.id}); });
    $('#al-days').append(...WEEK.map(d => el('button', {type: 'button', 'aria-label': DAY[d], 'aria-pressed': 'false', data: {day: d},
      onclick: () => { alarmDays = alarmDays.includes(d) ? alarmDays.filter(x => x !== d) : [...alarmDays, d]; paintAlarmSheet(); }}, DAY[d][0])));
    for (const b of $$('#al-rise button')) b.addEventListener('click', () => { alarmRise = Number(b.dataset.rise); paintAlarmSheet(); });
    $('#al-tv').addEventListener('change', e => { $('#al-music').checked = e.target.checked; paintAlarmSheet(); });
    $('#alarm-form').addEventListener('submit', async e => {
      e.preventDefault();
      if ($('#alarm-save').disabled) return;
      const alarm = {time: wheelTime(), days: [...alarmDays].sort(), label: $('#al-label').value.trim(), sunrise: alarmRise,
        tv: $('#al-tv').checked, music: $('#al-tv').checked && $('#al-music').checked, on: true};
      $('#alarm-save').disabled = true;
      const done = await alarmDo(alarmId ? {action: 'edit', id: alarmId, alarm} : {action: 'add', alarm});
      $('#alarm-save').disabled = false;
      if (done) closeSheet(alarmSheet);
    });
    $('#al-delete').addEventListener('click', async () => { if (await alarmDo({action: 'delete', id: alarmId})) closeSheet(alarmSheet); });
  }

  // --------------------------------------------------------- the TV sheet
  // The power key at the top opens the TV itself: power, the input and the
  // sleep timer. The bedroom's are the routes the Jarvis app uses (/tv, the
  // Fire TV). The living room's go to its LG (/living-tv), which this
  // machine has to be introduced to once: Connect makes the TV ask to allow Jarvis.
  const tvSheet = $('#tv-sheet');
  let pairing = false, inputsKey = '';
  function paintTvSheet() {
    const s = here(), tv = s.tv, living = room.key === 'living', going = tvGoing(s);
    const awake = going && going.what !== 'input' ? going.what === 'on' : tvIsOn(tv);
    const unpaired = living && Boolean(tv) && tv.paired === false;
    $('#tv-sheet-title').textContent = room.name + ' TV';
    const roomOffText = $('#room-off-text');
    if (roomOffText) roomOffText.textContent = room.name + ' off';
    $('#tv-power').hidden = unpaired;
    $('#tv-pair').hidden = !unpaired;
    $('#tv-pair-text').textContent = pairing ? 'Waiting…' : 'Connect';
    $('#tv-pair-note').textContent = pairing ? 'Press OK on the TV' : 'Press OK on the TV when it asks';
    $('#tv-power-text').textContent = going?.what === 'on' ? 'Waking the TV…'
      : going?.what === 'off' ? 'Turning the TV off…' : awake ? 'Turn the TV off' : 'Turn the TV on';
    // On the Mini (or the Jarvis PC) the input row already says so.
    const away = living ? Boolean(awake && tv && tv.pc_input && tv.input !== tv.pc_input)
      : Boolean(awake && tv && tv.showing && !/mac mini/i.test(tv.showing));
    $('#tv-power-note').textContent = !tv ? 'Asking the TV…'
      : going?.what === 'input' ? 'Switching to ' + inputName(going.to) + '…'
      // A TV in deep sleep answers nothing until the wake lands.
      : going ? ''
      : !awake && tv.wake === 'failed' ? 'It did not turn on'
      : tv.reachable === false && tv.on !== false && !(tv.can_wake && !living) ? 'The TV is not answering'
      : away ? 'Showing ' + (tv.input ? inputName(tv.input) : living ? 'one of its own apps' : tv.showing) : '';
    $('#tv-power').classList.toggle('on', awake);
    $('#tv-power').classList.toggle('waking', going?.what === 'on' || going?.what === 'off');
    // The bedroom's three inputs are fixed. The living room's are the ones
    // the LG says it has, under the names the room gives them.
    const list = living && tv && Array.isArray(tv.inputs) ? tv.inputs : [];
    let shownInputs = list.filter(i => i.connected || i.id === tv.pc_input || i.id === tv.input);
    if (shownInputs.length < 2) shownInputs = list;
    shownInputs = shownInputs.slice(0, 4);
    $('#inputs').hidden = living;
    $('#living-inputs').hidden = !living;
    $('#tv-input-row').hidden = living && (unpaired || !shownInputs.length);
    if (living) {
      const box = $('#living-inputs'), key = JSON.stringify(shownInputs.map(i => [i.id, i.name]));
      if (key !== inputsKey) {
        inputsKey = key;
        for (const b of [...box.querySelectorAll('button')]) b.remove();
        for (const i of shownInputs) box.append(el('button', {type: 'button', 'data-tv-input': i.id, 'data-name': i.name || i.label || i.id, 'aria-pressed': 'false'}, i.name || i.label || i.id));
      }
    }
    // The input pressed lights at the press and pulses until the TV shows
    // it; a change that fails puts the light back where the TV is.
    const lit = going?.what === 'input' ? going.to : tvInput(tv);
    for (const b of living ? $$('#living-inputs [data-tv-input]') : $$('[data-input]')) {
      const id = living ? b.dataset.tvInput : b.dataset.input;
      b.setAttribute('aria-pressed', String(Boolean(awake) && id === lit));
      b.classList.toggle('busy', going?.what === 'input' && id === going.to);
    }
    if (living) glideSeg($('#living-inputs'), true);
    $('#tv-sleep-row').hidden = living ? (!tv || tv.paired !== true) : Boolean(s.status) && !features().has('sleep');
    $('#tv-bright-row').hidden = !awake || (living && (!tv || tv.paired !== true));
    paintSleep();
  }
  // A TV that is off turns on at one tap of the power key: the double tap
  // on the TV-asleep page did that until 2026-11-03. On a TV that is on, or
  // on its way, the key opens the sheet.
  function offNow() {
    const s = here();
    return Boolean(s.tv) && !tvGoing(s) && !tvIsOn(s.tv) && tvOff();
  }
  // Hands off refuses Turn on, so the phone says why instead of sending it.
  function turnOn() {
    if (handsOff()) { say('Hands off the TV is on, so the phone cannot turn the TV on. Switch it off in Settings.', true); return; }
    tvPower(true);
  }
  function openTvSheet() {
    openSheet(tvSheet);
    paintTvSheet();
    readTv();
    readBright();
  }
  // A hold on the power key always opens the sheet, so Everything off is
  // there while this room's TV is already off (a tap would turn it on).
  const powerKey = $('#power');
  let powerHold = 0, powerHeld = false;
  powerKey.addEventListener('pointerdown', () => {
    powerHeld = false; clearTimeout(powerHold);
    powerHold = setTimeout(() => { powerHeld = true; haptic('strong'); openTvSheet(); }, 500);
  });
  for (const t of ['pointerup', 'pointercancel', 'pointerleave']) powerKey.addEventListener(t, () => clearTimeout(powerHold));
  powerKey.addEventListener('contextmenu', e => e.preventDefault());
  powerKey.addEventListener('click', () => {
    // The finger lifting after a hold is a click too. It changes nothing.
    if (powerHeld) { powerHeld = false; return; }
    if (offNow()) { turnOn(); return; }
    openTvSheet();
  });
  // The TV's own brightness (Chris, 2026-10-16), from 10, the darkest its
  // backlight goes, to 255. Read when the sheet opens. A slide sends only
  // its newest level, one at a time, the way the volume slider does.
  const tvBright = {busy: false, want: null, room: null};
  const brightText = v => Math.round(v / 255 * 100) + '%';
  function showBright(v) {
    $('#tv-bright').value = String(v);
    $('#tv-bright-text').textContent = brightText(v);
  }
  async function readBright(r = room) {
    $('#tv-bright-text').textContent = '';
    try {
      const out = await call(TV_PATH[r.key], {action: 'brightness'}, {timeout: 15000});
      if (r === room && !tvBright.busy && tvBright.want === null && typeof out.brightness === 'number') showBright(out.brightness);
    } catch { /* the row keeps its place; a slide still sends */ }
  }
  async function sendBright() {
    if (tvBright.busy || tvBright.want === null) return;
    if (!tvBright.room) return;
    const r = tvBright.room, level = tvBright.want;
    tvBright.want = null; tvBright.busy = true;
    try {
      const out = await call(TV_PATH[r.key], {action: 'brightness', value: level}, {timeout: 15000});
      if (out.ok === false) throw new Error(failed(out, 'The TV kept its brightness.'));
    } catch (e) { say(e.message, true); }
    tvBright.busy = false;
    sendBright();
  }
  $('#tv-bright').addEventListener('input', () => {
    const v = Number($('#tv-bright').value);
    $('#tv-bright-text').textContent = brightText(v);
    tvBright.room = room;
    tvBright.want = v;
    sendBright();
  });
  // On wakes the panel and turns it to the Mini (or the Jarvis PC). A TV
  // asleep off the Wi-Fi gets wake packets first, which can take half a
  // minute. The button says so until the TV does: the live picture
  // (watchTv) tells this phone, and the other one, the moment it lands.
  async function tvPower(on) {
    const r = room, s = st[r.key];
    if (s.pending?.on === on) return;
    // An Off that fails takes about 14 s on the real TV (24 reads, then
    // one more), so the phone waits 20 s to hear it.
    s.pending = {on, until: Date.now() + (on ? 50000 : 20000)};
    s.pendingInput = null;
    paintStatus();
    try {
      const out = await call(TV_PATH[r.key], {action: on ? 'on' : 'off'}, {timeout: 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      if (s.pending) s.pending.heard = true;
      if (r.key === 'living' && !on) takeTv(r, out);
      // In case the held request is not running: one read after it lands.
      setTimeout(() => readTv(r), on ? 5000 : 800);
    } catch (e) { s.pending = null; paintStatus(); say(e.message, true); readTv(r); }
  }
  $('#tv-power').addEventListener('click', () => {
    const s = here(), on = !(s.pending ? s.pending.on : tvIsOn(s.tv));
    if (on) turnOn(); else tvPower(false);
  });
  // Everything off (Chris, 2026-12-02: "an all-off master button for both
  // rooms"): both TVs and every light in both rooms, from either room's
  // sheet. Not on a guest's remote, and the server refuses it there too.
  // Two rows since the same evening ("just the room i called it in or
  // both rooms"): the room the remote is on, or both.
  async function offRooms(btn, one) {
    if (btn.classList.contains('busy')) return;
    haptic();
    btn.classList.add('busy');
    const keys = one ? [room.key] : Object.keys(ROOMS);
    for (const k of keys) st[k].pending = {on: false, until: Date.now() + 12000};
    paintStatus();
    try {
      const out = await call('/all-off', one ? {room: room.key} : {}, {timeout: 45000});
      say(out.said || 'Everything is off.', out.ok === false);
      if (out.ok !== false) closeSheet(tvSheet);
    } catch (e) { say(e.message, true); }
    for (const k of keys) st[k].pending = null;
    btn.classList.remove('busy');
    for (const k of keys) readTv(ROOMS[k]);
    paintStatus();
    if (panel === 'lights') loadLights();
  }
  // Lock down (Chris, 2026-12-19: "a way for me to arm the security camera
  // when I'm leaving my room or the house"): the bedroom's TV and lights
  // off, then Lockdown, whose alerts start a minute later.
  const lockDown = $('#lock-down');
  if (lockDown) lockDown.addEventListener('click', async () => {
    if (lockDown.classList.contains('busy')) return;
    haptic();
    lockDown.classList.add('busy');
    try {
      const arm = await call('/cam/arm', {on: true});
      if (arm.ok === false) throw new Error(failed(arm, 'The camera did not take that.'));
      const off = await call('/all-off', {room: 'bedroom'}, {timeout: 45000}).catch(e => ({ok: false, said: e.message}));
      if (off.ok === false) say('Lockdown starts in 1 minute. ' + (off.said || 'The bedroom did not all turn off.'), true);
      else { say('Lockdown starts in 1 minute. The bedroom is off.'); closeSheet(tvSheet); }
    } catch (e) { say(e.message, true); }
    lockDown.classList.remove('busy');
    readCam(); readTv(ROOMS.bedroom); paintStatus();
  });
  const allOff = $('#all-off'), roomOff = $('#room-off');
  if (allOff) allOff.addEventListener('click', () => offRooms(allOff, false));
  if (roomOff) roomOff.addEventListener('click', () => offRooms(roomOff, true));
  // The TV asks to allow Jarvis on its own screen, once, and waits a minute.
  $('#tv-pair').addEventListener('click', async () => {
    if (pairing) return;
    pairing = true; paintTvSheet();
    try {
      const out = await call('/living-tv', {action: 'pair'}, {timeout: 75000});
      st.living.tv = out;
      if (out.paired) say('Connected to the living room TV');
      else say(failed(out, 'The TV did not connect.'), true);
    } catch (e) { say(e.message, true); }
    pairing = false; paintStatus();
    if (tvSheet.open) paintTvSheet();
  });
  // An input press lights its button at once. The bedroom TV changes in
  // about a second (its own switch service); the living room's in 1 to 17,
  // the time its own remote takes too. The button pulses until the TV shows
  // the input, and goes back to the TV's own input if the change fails.
  async function tvInputPress(to) {
    const r = room, s = st[r.key], living = r.key === 'living';
    if (s.pendingInput || s.pending) return;
    if (tvInput(s.tv, r) === to) return;
    s.pendingInput = {to, until: Date.now() + (living ? 60000 : 20000)};
    haptic();
    paintStatus();
    try {
      const out = await call(TV_PATH[r.key], {action: 'input', value: to}, {timeout: living ? 60000 : 30000});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not switch.'));
      if (s.pendingInput) s.pendingInput.heard = true;
      // The living room answers with the TV read after the change.
      // An answer still on its way keeps its press mark: the live picture ends it.
      if (living && out.landing) takeTv(r, out);
      else if (living && 'on' in out) takeTv(r, {...(s.tv || {}), ...out, busy: null});
      else await readTv(r);
    } catch (e) { s.pendingInput = null; say(e.message, true); readTv(r); }
    if (room === r) paintStatus();
  }
  $('#living-inputs').addEventListener('click', e => {
    const b = e.target.closest('[data-tv-input]');
    if (b) tvInputPress(b.dataset.tvInput);
  });
  for (const b of $$('[data-input]')) b.addEventListener('click', () => tvInputPress(b.dataset.input));
  // The sleep timer: the app closes and the TV turns off when it runs out.
  // The room keeps only the end time, so the lit button is the shortest one
  // that still covers the minutes left.
  function paintSleep() {
    const at = sleepAt();
    const left = at ? Math.max(0, Math.ceil((at * 1000 - Date.now()) / 60000)) : 0;
    $('#sleep-left').textContent = at ? left + ' min left' : '';
    const options = $$('[data-sleep]').map(b => Number(b.dataset.sleep)).filter(Boolean).sort((a, b) => a - b);
    const lit = at ? (options.find(n => n >= left) ?? options[options.length - 1]) : 0;
    for (const b of $$('[data-sleep]')) b.setAttribute('aria-pressed', String(Number(b.dataset.sleep) === lit));
  }
  for (const b of $$('[data-sleep]')) b.addEventListener('click', async () => {
    const minutes = Number(b.dataset.sleep), r = room, s = st[r.key], living = r.key === 'living';
    const at = minutes ? Date.now() / 1000 + minutes * 60 : null;
    // Lit at once; the room's answer has the last word.
    if (living) { if (s.tv) s.tv = {...s.tv, sleep_at: at}; }
    else if (s.status) s.status = {...s.status, sleep_at: at};
    paintSleep(); paintNow();
    try {
      const out = living ? await call('/living-tv', {action: 'sleep', minutes}) : await tvAction({type: 'sleep', minutes});
      if (out.ok === false) throw new Error(failed(out, 'The TV did not take that.'));
      say(out.message || (minutes ? 'TV off in ' + minutes + ' min' : 'Sleep timer off'));
    } catch (e) { say(e.message, true); }
    if (living) readTv(r); else pollSoon(300);
  });

  // ---------------------------------------------------------- the layout
  // A theme made from a picture (the Pictures group) shows the time, the
  // date, the weather, the news and the song, each at one of nine places
  // or hidden, in one of five looks, arriving in one of five ways. The
  // phone sends one line of text for a theme ('serif,rise,tl,tl,tl,br,bl',
  // or 'auto:2' for the second other layout chosen for the picture), the
  // Mini keeps it, and both TVs read it from there. The part that chooses
  // is the theme's own file (design/screensavers/picture.js), loaded here
  // so the phone and the TVs agree on what 'auto' means for a picture.
  const LAY_PARTS = [['time', 'Time'], ['date', 'Date'], ['weather', 'Weather'], ['news', 'News'], ['song', 'Song']];
  const layFacts = {};                 // theme id -> {map, focus, own}, read once from the theme's page
  let layPart = 'time', layKey = '', layLib = null;
  const layTheme = () => { const t = themes.find(x => x.id === choice().saver); return t && t.group === 'Pictures' ? t : null; };
  function layLoad(t) {
    layLib = layLib || new Promise((done, fail) => {
      const tag = el('script', {src: '/tvos/themes/picture.js'});
      tag.onload = () => window.PictureLayout ? done(window.PictureLayout) : fail(new Error('no layout'));
      tag.onerror = () => { layLib = null; fail(new Error('no layout')); };
      document.head.append(tag);
    });
    const facts = layFacts[t.id] || (layFacts[t.id] = fetch('/tvos/themes/' + t.id + '.html', {credentials: 'same-origin'}).then(r => r.ok ? r.text() : Promise.reject(new Error('no theme')))
      .then(page => {
        const f = /focus: \[([\d.]+), ([\d.]+)\]/.exec(page), own = /\n  layout: '([a-z0-9:,]+)'/.exec(page);
        return {map: (/\n  map: '([0-9a-f]+)'/.exec(page) || [])[1] || '', focus: f ? [Number(f[1]), Number(f[2])] : [.5, .5],
          seed: ((/\n  image: 'pictures\/([a-z0-9-]+\.jpg)'/.exec(page) || [])[1]) || t.id,
          // A theme with words of its own (cards: false) has no layout until one is picked.
          own: own ? own[1] : /cards: false/.test(page) ? null : 'glass,rise,bl,bl,bl,br,bl'};
      }).catch(e => { delete layFacts[t.id]; throw e; }));
    return Promise.all([layLib, facts]);
  }
  // The layout a theme wears now, made whole: what was kept for it, else its own.
  function layNow(L, facts, id) {
    const kept = layouts[id] || facts.own || 'auto';
    const auto = /^auto(?::(\d+))?$/.exec(kept);
    return {kept: layouts[id] || '', n: auto ? Number(auto[1] || 0) : -1,
      at: auto ? L.choose({map: facts.map, focus: facts.focus, seed: facts.seed, n: Number(auto[1] || 0)}) : L.parse(kept)};
  }
  function paintLayout() {
    // Both TVs share a theme's layout, so a page fixed to one room does not set it.
    const t = !LOCK && source === 'themes' ? layTheme() : null, box = $('#layout');
    box.hidden = !t;
    if (!t) { layKey = ''; return; }
    layLoad(t).then(([L, facts]) => {
      if (layTheme() !== t || source !== 'themes') return;
      const now = layNow(L, facts, t.id), key = [room.key, t.id, L.text(now.at), layPart, now.kept].join('|');
      if (key === layKey) return;
      layKey = key;
      const screen = $('#lay-screen');
      // The poster: the picture alone, with no words of its own on it, so
      // the only words on the small TV are the ones being placed.
      screen.style.backgroundImage = 'url("/tvos/themes/posters/' + t.id + '-tile.jpg"), url("/tvos/themes/thumbs/' + t.id + '.jpg")';
      refill(screen, L.SPOTS.map(at => el('button', {type: 'button', 'data-at': at, 'aria-pressed': String(now.at[layPart] === at),
        'aria-label': LAY_PLACE[at], onclick: () => layPut(t, {[layPart]: at})},
      ...LAY_PARTS.filter(([k]) => now.at[k] === at).map(([k, name]) => el('i', {class: k === layPart ? 'on' : ''}, name)))));
      refill($('#lay-parts'), [...LAY_PARTS.map(([k, name]) => el('button', {type: 'button', 'data-part': k, class: now.at[k] === 'off' ? 'off' : '',
        'aria-pressed': String(k === layPart), onclick: () => { layPart = k; paintLayout(); }}, name)),
      el('button', {type: 'button', 'data-part-off': '', 'aria-pressed': String(now.at[layPart] === 'off'),
        onclick: () => layPut(t, {[layPart]: now.at[layPart] === 'off' ? 'bl' : 'off'})}, 'Hide')]);
      // The two rows of buttons are in the page, so their white pill slides: only the pick is set here.
      for (const b of $$('#lay-look button')) b.setAttribute('aria-pressed', String(b.dataset.look === now.at.look));
      for (const b of $$('#lay-motion button')) b.setAttribute('aria-pressed', String(b.dataset.motion === now.at.motion));
      $('#lay-reset').disabled = !now.kept;
    }).catch(() => { box.hidden = true; });
  }
  const LAY_PLACE = {tl: 'Top left', tc: 'Top', tr: 'Top right', ml: 'Left', mc: 'Middle', mr: 'Right', bl: 'Bottom left', bc: 'Bottom', br: 'Bottom right'};
  // Keep a layout for the theme, then show it: the screensaver starts on a
  // TV that is resting, and a TV with something on is left alone.
  async function laySave(t, text) {
    const before = layouts[t.id];
    if (text) layouts[t.id] = text; else delete layouts[t.id];
    paintLayout();
    try {
      const out = await call('/wallpapers/layout', {theme: t.id, layout: text});
      layouts = out.layouts || layouts;
    } catch (e) {
      if (before) layouts[t.id] = before; else delete layouts[t.id];
      paintLayout(); say(e.message, true);
      return;
    }
    paintLayout();
    const at = tvAt();
    if (at === 'off' || at === 'busy') { say(at === 'off' ? 'Saved' : 'Saved. It shows the next time the ' + room.tv + ' rests.'); return; }
    try {
      await tvAction(room.key === 'living' ? {type: 'standby', scene: livingScene(t.id)} : {type: 'ambient'});
      if (here().status) saverSaid(true);
      say('On the ' + room.tv + ' now');
      pollSoon(600, 1800);
    } catch (e) { say(e.message, true); }
  }
  // One change to the layout the theme wears now.
  function layPut(t, patch) {
    layLoad(t).then(([L, facts]) => laySave(t, L.text({...layNow(L, facts, t.id).at, ...patch}))).catch(e => say(e.message, true));
  }
  $('#lay-shuffle').addEventListener('click', () => {
    const t = layTheme();
    if (t) layLoad(t).then(([L, facts]) => laySave(t, 'auto:' + (Math.max(0, layNow(L, facts, t.id).n) % 20 + 1))).catch(e => say(e.message, true));
  });
  $('#lay-reset').addEventListener('click', () => { const t = layTheme(); if (t) laySave(t, ''); });
  for (const b of $$('#lay-look button, #lay-motion button')) b.addEventListener('click', () => {
    const t = layTheme();
    if (t) layPut(t, b.dataset.look ? {look: b.dataset.look} : {motion: b.dataset.motion});
  });

  // ---------------------------------------------------------- wallpaper
  for (const b of $$('[data-source]')) b.addEventListener('click', () => {
    // The other collection's pictures slide in, one after another.
    if (source !== b.dataset.source) { begin($('#walls')); $('#walls').scrollTo?.({left: 0}); }
    source = b.dataset.source; paintSettings();
    // Changing pictures follow the collection, but only while pictures are
    // the screensaver: a look at the photos never takes the TV off Smiski.
    const c = choice();
    if (isPhotos(source) && c.rotate && c.saver === 'photos') saveChoice({source, rotate: true}).then(() => wallToTv('Start the changing pictures')).catch(e => say(e.message, true));
  });
  async function saveChoice(patch) {
    const where = room.lights;
    const out = await call('/wallpapers/choose', {room: where, ...patch});
    choices[where] = {id: out.id, source: out.source, rotate: out.rotate, saver: out.saver, at: out.at};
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
  // picture, none means the changing pictures; `id` is a Smiski clip, a
  // scene or a theme instead. The bedroom page asks this Mini for the
  // choice itself (tvos/os.js, /tvos/api/standby), so it only needs the
  // nudge. The living room's P3 has no way to ask, so it is told twice:
  // once to keep the choice for the next time the TV rests, once to show it.
  const livingScene = id => id === 'flow' ? 'generative' : id;
  async function wallToTv(what, w, id) {
    const living = room.key === 'living';
    const scene = id ? livingScene(id) : (w ? w.from : photoSource()) === 'wallhaven' ? 'futuristic' : 'landscape';
    const pick = {scene, ...(w ? {wallpaper: w.id} : {})};
    let kept = '';
    if (living) {
      try { await tvAction({type: 'ambient_settings', saver: pick.scene, ...(w ? {wallpaper: w.id} : {})}); }
      catch (e) { kept = e.message; }
    }
    if (!mayTakeTv(what)) {
      say(kept || (tvAt() === 'off' ? 'Saved. The ' + room.tv + ' is off, so it shows when it is on.'
        : 'Saved. It shows the next time the ' + room.tv + ' rests.'), Boolean(kept));
      return;
    }
    let out;
    // The choice is saved either way; a TV that refuses only says why.
    try { out = await tvAction(living ? {type: 'standby', ...pick} : {type: 'ambient'}); } catch (e) { say(e.message, true); return; }
    if (kept) say('On the TV now, but not saved on it: ' + kept, true);
    else if (!living) {
      const dark = st.bedroom.tv && st.bedroom.tv.awake === false;
      say(dark ? 'Saved. The bedroom TV is off, so it shows when the TV is on.'
        : id ? saverLabel(id) + ' on the bedroom TV now' : w ? 'On the bedroom TV now' : 'Pictures change every 3 minutes on the bedroom TV');
    } else say(id ? saverLabel(id) + ' on the living room TV now' : out.message || (w ? 'Picture sent to the TV' : 'Pictures change every 3 minutes'));
    pollSoon(600, 1800);
  }
  // Smiski, a scene or a theme, picked as the room's screensaver.
  async function pickSaver(t) {
    try {
      await saveChoice({saver: t.id});
      paintSettings(); paintHomeThemes();
      await wallToTv('Show ' + saverLabel(t.id), null, t.id);
    } catch (e) { say(e.message, true); }
    paintSettings(); paintHomeThemes();
  }
  // Home's row of themes (Chris, 2026-10-28: themes are "frequently used
  // and relatively inaccessible"): the favourites, then the newest, as in
  // Settings, and the room's own screensaver first when it is not one of
  // them. A tap does what it does in Settings. The name opens every theme;
  // a guest has no Themes page, so it opens Settings for them.
  const HOME_THEMES = 12;
  let homeThemesKey = '';
  function paintHomeThemes() {
    const saver = choice().saver;
    const list = saverTiles('themes').filter(t => themes.some(x => x.id === t.id)).slice(0, HOME_THEMES);
    if (themes.length && !list.some(t => t.id === saver)) list.unshift({id: saver, name: saverLabel(saver)});
    const ids = JSON.stringify([room.key, list.map(t => t.id + (t.fav ? '*' : ''))]), key = ids + saver;
    if (key === homeThemesKey) return;
    const fresh = !homeThemesKey.startsWith(ids);
    homeThemesKey = key;
    appear($('#home-themes-head'), list.length);
    const box = $('#home-themes');
    refill(box, list.map(t => {
      const img = el('img', {src: tileSrc(t.id), alt: '', loading: 'lazy', decoding: 'async'});
      img.onerror = () => tileFallback(img, t.id);
      return el('button', {type: 'button', class: 'wall-pick', 'data-saver': t.id, 'aria-pressed': String(t.id === saver),
        'aria-label': t.name + (t.fav ? ', a favorite' : ''), onclick: () => { haptic(); pickSaver(t); }},
      img, t.fav ? el('i', {class: 'fav'}, icon('star', 's12')) : null, el('span', {}, t.name));
    }));
    // A new row starts at the theme in use, which can sit past the edge.
    // A tap changes only the ring, so the row stays where the finger left it.
    const on = fresh && box.querySelector('[aria-pressed="true"]');
    if (on) box.scrollLeft += on.getBoundingClientRect().left - box.getBoundingClientRect().left - 16;
  }
  $('#home-gallery').addEventListener('click', () => { haptic(); if (LOCK) show('settings'); else openGallery(); });

  // ----------------------------------------------------------- Live news
  // Chris, 2026-12-04: "can we put news on here as well like local news as
  // well as global", then "No, I mean live news." News channels that stream
  // all day, Local (Los Angeles) and World. The Mini finds each channel's
  // live video now (homectl/livenews.py); a tap plays it on the TV, like a
  // YouTube pick. A station that is not live on YouTube opens its own live
  // page. The owner's only, and only on a TV that opens links.
  const liveNews = {tab: store.get('liveTab', 'local'), got: null, at: 0, busy: false, key: ''};
  if (liveNews.tab !== 'local' && liveNews.tab !== 'world') liveNews.tab = 'local';
  function paintLive() {
    const on = !LOCK && features().has('links') && Boolean(liveNews.got);
    if (!LOCK && !liveNews.busy && Date.now() - liveNews.at > 10 * 60000) liveLoad();
    appear($('#live-head'), on);
    $('#live').hidden = !on;
    if (!on) return;
    for (const b of $$('[data-live]')) b.setAttribute('aria-selected', String(b.dataset.live === liveNews.tab));
    const rows = liveNews.got[liveNews.tab] || [];
    const key = JSON.stringify([liveNews.tab, rows.map(c => c.id + c.url)]);
    if (key === liveNews.key) return;
    const fresh = !liveNews.key.startsWith(JSON.stringify([liveNews.tab]).slice(0, -1));
    liveNews.key = key;
    const box = $('#live');
    refill(box, rows.map(c => {
      const pic = c.video ? el('img', {src: 'https://i.ytimg.com/vi/' + c.video + '/mqdefault.jpg', alt: '', loading: 'lazy', decoding: 'async'})
        : el('i', {class: 'live-site', 'aria-hidden': 'true'}, c.name);
      return el('button', {type: 'button', class: 'wall-pick live-pick', 'aria-label': 'Watch ' + c.name + ' live on the TV',
        // A YouTube channel opens the way a YouTube pick does (ytPlay), so
        // the phone shows it at once and treats it as a new video.
        onclick: () => { if (c.video) ytPlay({id: c.video, title: c.title || c.name}, '', true); else if (send({type: 'open', url: c.url})) haptic(); }},
      pic, c.live ? el('b', {class: 'live-tag'}, 'LIVE') : null, el('span', {}, c.name));
    }));
    if (fresh) box.scrollLeft = 0;
  }
  async function liveLoad() {
    liveNews.busy = true;
    try {
      liveNews.got = await call('/news/live', undefined, {timeout: 20000});
      liveNews.at = Date.now();
    } catch {
      // Try again in a minute.
      liveNews.at = Date.now() - 9 * 60000;
    }
    liveNews.busy = false;
    paintLive();
  }
  for (const b of $$('[data-live]')) b.addEventListener('click', () => {
    if (liveNews.tab === b.dataset.live) return;
    haptic();
    liveNews.tab = b.dataset.live;
    store.set('liveTab', liveNews.tab);
    paintLive();
  });
  async function pickWall(w) {
    try {
      await saveChoice({id: w.id});
      source = w.from;
      await wallToTv('Show this picture', w);
    } catch (e) { say(e.message, true); }
    shownWall = null;
    paintWall(); paintSettings();
  }
  // ========================================================== Themes page
  // Every screensaver, big (Chris, 2026-10-09: "a page ... where I can
  // favorite and delete themes I don't like", and a picker "more expanded
  // and more easily viewable on mobile"). Full screen on a phone, where a
  // theme opens over the grid; on a laptop the open theme stands beside the
  // grid. A favourite comes first here, in Settings, and in both TVs' Left
  // and Right. A deleted theme leaves all three and waits under Deleted.
  // The Mini keeps both lists (/wallpapers/themes), one for both rooms.
  // #themes in the address opens the page.
  const gallery = $('#gallery');
  let gFilter = 'all', gOpen = null, gKey = '';
  const gBig = () => store.get('galleryBig', true);
  const BUILT = [...SMISKI.map(([id, name]) => ({id, name: id === 'smiski' ? 'Smiski' : 'Smiski ' + name.toLowerCase(), group: 'Smiski', built: true,
    pitch: id === 'smiski' ? 'Smiski figurines by a stream: the day clip from 6 AM to 6 PM, the night clips after.' : ''})),
  ...DRAWN.map(([id, name]) => ({id, name, group: 'Scenes', built: true, pitch: {flow: 'Particles of light circling a slow ring.',
    aurora: 'Ribbons of green and blue over a starry sky.', sky: 'The night sky, a big moon and shooting stars.'}[id]}))];
  const gItems = () => [...themes.map(t => ({...t})), ...BUILT];
  function posterOf(id) { return posterId(id) || id; }
  function tileSrc(id) { return '/tvos/themes/posters/' + posterOf(id) + '-tile.jpg'; }
  // A poster not made yet: the small tile from Settings, or the drawn one.
  function tileFallback(img, id) {
    img.onerror = null;
    const p = posterOf(id);
    if (/^\d\d-/.test(p)) img.src = '/tvos/themes/thumbs/' + p + '.jpg';
    else if (p.startsWith('smiski')) img.src = '/tvos/video/' + p + '.jpg';
    else img.replaceWith(el('i', {class: 'drawn ' + p}));
  }
  // Which TVs rest on a theme now.
  const usedBy = id => Object.values(ROOMS).filter(r => !LOCK && (choices[r.lights]?.saver || 'smiski') === id).map(r => r.name);
  function gList() {
    const all = gItems();
    if (gFilter === 'deleted') return all.filter(t => isGone(t.id));
    const live = all.filter(t => !isGone(t.id));
    if (gFilter === 'fav') return prefs.favorites.map(id => live.find(t => t.id === id)).filter(Boolean);
    if (gFilter.startsWith('group:')) return live.filter(t => t.group === gFilter.slice(6));
    // All: the favourites first, in the order they were starred, then the
    // rest newest first, with Smiski and the drawn scenes last.
    return [...prefs.favorites.map(id => live.find(t => t.id === id)).filter(Boolean), ...live.filter(t => !isFav(t.id))];
  }
  function paintFilters() {
    const all = gItems(), live = all.filter(t => !isGone(t.id));
    const groups = [...new Set(live.map(t => t.group).filter(Boolean))];
    const count = g => live.filter(t => t.group === g).length;
    const chips = [['all', 'All', live.length], ['fav', 'Favorites', prefs.favorites.filter(id => live.some(t => t.id === id)).length],
      ...groups.map(g => ['group:' + g, g, count(g)]), ['deleted', 'Deleted', prefs.deleted.length]]
      .filter(([k, , n]) => k === 'all' || k === gFilter || n > 0);
    if (!chips.some(([k]) => k === gFilter)) gFilter = 'all';
    refill($('#gallery-filters'), chips.map(([k, label, n]) => el('button', {type: 'button', 'aria-pressed': String(k === gFilter),
      onclick: () => { gFilter = k; paintGallery(); $('#gallery-grid').scrollTop = 0; }}, label, el('span', {class: 'n'}, String(n)))));
  }
  function gTile(t) {
    const fav = isFav(t.id), gone = isGone(t.id), used = usedBy(t.id);
    const img = el('img', {src: tileSrc(t.id), alt: '', loading: 'lazy', decoding: 'async'});
    img.onerror = () => tileFallback(img, t.id);
    return el('div', {class: 'g-tile' + (gOpen === t.id ? ' open' : ''), role: 'listitem', 'data-id': t.id},
      el('button', {type: 'button', class: 'g-open', 'aria-label': t.name + (used.length ? ', on the ' + used.join(' and ') + ' TV' : ''),
        'aria-current': gOpen === t.id ? 'true' : null, onclick: () => openGalleryTheme(t.id)},
        el('span', {class: 'g-pic'}, img, used.length ? el('span', {class: 'g-used'}, used.join(' · ')) : null),
        el('span', {class: 'g-name'}, t.name),
        el('span', {class: 'g-meta'}, t.group || '')),
      t.built || LOCK ? null : el('span', {class: 'g-marks'},
        gone ? null : el('button', {type: 'button', class: 'g-mark g-star', 'aria-pressed': String(fav), 'aria-label': (fav ? 'Unfavorite ' : 'Favorite ') + t.name,
          onclick: () => setPref(t, {favorite: !fav})}, icon('star', 's18')),
        el('button', {type: 'button', class: 'g-mark g-trash', 'aria-label': (gone ? 'Restore ' : 'Delete ') + t.name,
          onclick: () => setPref(t, {deleted: !gone})}, icon(gone ? 'undo' : 'trash', 's18'))));
  }
  function paintGallery() {
    if (!gallery.open) return;
    gallery.classList.toggle('small', !gBig());
    for (const b of $$('.g-size [data-size]')) b.setAttribute('aria-pressed', String((b.dataset.size === 'big') === gBig()));
    paintFilters();
    const list = gList();
    const key = JSON.stringify([gFilter, gBig(), gOpen, prefs, list.map(t => t.id), Object.values(ROOMS).map(r => choices[r.lights]?.saver)]);
    if (key !== gKey) {
      gKey = key;
      refill($('#gallery-grid'), list.length ? list.map(gTile)
        : [el('p', {class: 'note g-empty'}, gFilter === 'fav' ? 'Tap the star on a theme to keep it here.' : 'Nothing here.')]);
    }
    paintDetail();
  }
  // The open theme: a live preview (the theme itself, running, with its
  // sample clock and cards), what it is, and what to do with it.
  let gShown = '';
  function paintDetail() {
    const box = $('#gallery-detail'), t = gItems().find(x => x.id === gOpen);
    gallery.classList.toggle('detail', Boolean(t));
    box.hidden = !t;
    if (!t) { if (gShown) { $('#gd-preview').replaceChildren(); gShown = ''; } return; }
    if (gShown !== t.id) {
      gShown = t.id;
      const p = posterOf(t.id);
      const still = el('img', {src: '/tvos/themes/posters/' + p + '.jpg', alt: ''});
      still.onerror = () => tileFallback(still, t.id);
      $('#gd-preview').replaceChildren(t.built
        ? (p.startsWith('smiski') ? el('video', {src: '/tvos/video/' + p + '.mp4', muted: true, autoplay: true, loop: true, playsinline: true, poster: '/tvos/video/' + p + '.jpg'}) : still)
        : el('iframe', {src: '/tvos/themes/' + t.id + '.html?quiet', title: t.name + ' preview', tabindex: '-1', loading: 'lazy', scrolling: 'no'}));
      const v = $('#gd-preview video');
      if (v) { v.muted = true; v.play()?.catch(() => {}); }
    }
    const used = usedBy(t.id), fav = isFav(t.id), gone = isGone(t.id);
    $('#gd-name').textContent = t.name;
    $('#gd-group').textContent = [t.group, used.length ? 'On the ' + used.join(' and ') + ' TV' : ''].filter(Boolean).join(' · ');
    $('#gd-pitch').textContent = t.pitch || '';
    $('#gd-rooms').hidden = Boolean(LOCK);
    for (const b of $$('#gd-rooms [data-g-room]')) b.setAttribute('aria-pressed', String(b.dataset.gRoom === room.key));
    const here = usedBy(t.id).includes(room.name);
    $('#gd-use').textContent = here ? 'On the ' + room.tv + ' now' : 'Use on the ' + room.tv;
    $('#gd-use').disabled = here || gone;
    $('#gd-fav').hidden = $('#gd-del').hidden = Boolean(t.built || LOCK);
    $('#gd-fav').setAttribute('aria-pressed', String(fav));
    $('#gd-fav').disabled = gone;
    $('#gd-fav span').textContent = fav ? 'Favorited' : 'Favorite';
    $('#gd-del span').textContent = gone ? 'Restore' : 'Delete';
    setIcon($('#gd-del use'), gone ? 'undo' : 'trash');
  }
  function openGalleryTheme(id) {
    gOpen = gOpen === id && wide ? null : id;
    paintGallery();
    if (gOpen && !wide) $('#gallery-detail').scrollTop = 0;
  }
  async function setPref(t, change) {
    const was = {favorites: [...prefs.favorites], deleted: [...prefs.deleted]};
    // Shown at once; put back if the Mini says no.
    if ('favorite' in change) {
      prefs.favorites = change.favorite ? [...prefs.favorites.filter(x => x !== t.id), t.id] : prefs.favorites.filter(x => x !== t.id);
      if (change.favorite) prefs.deleted = prefs.deleted.filter(x => x !== t.id);
    }
    if ('deleted' in change) {
      prefs.deleted = change.deleted ? [...prefs.deleted.filter(x => x !== t.id), t.id] : prefs.deleted.filter(x => x !== t.id);
      if (change.deleted) prefs.favorites = prefs.favorites.filter(x => x !== t.id);
    }
    if (change.deleted && gOpen === t.id && gFilter !== 'deleted' && !wide) gOpen = null;
    haptic();
    paintGallery(); paintSettings();
    try {
      const out = await call('/wallpapers/themes', {theme: t.id, ...change});
      if (out.ok === false) throw new Error(failed(out, 'That was not saved.'));
      if (out.prefs) prefs = out.prefs;
      const used = usedBy(t.id);
      say('deleted' in change ? (change.deleted ? 'Deleted ' + t.name + (used.length ? '. The ' + used.join(' and ') + ' TV keeps it until you pick another' : '') : t.name + ' is back')
        : (change.favorite ? t.name + ' is a favorite' : t.name + ' is not a favorite'));
    } catch (e) {
      prefs = was;
      say(e.message, true);
    }
    paintGallery(); paintSettings();
  }
  function openGallery(id = null) {
    if (LOCK) return;
    gOpen = id; gKey = '';
    openSheet(gallery);
    gallery.focus({preventScroll: true});
    paintGallery();
    if (!themes.length) loadWalls();
  }
  function closeGallery() {
    closeSheet(gallery);
    setTimeout(() => { if (!gallery.open) { $('#gd-preview').replaceChildren(); gShown = ''; } }, 200);
    if (location.hash === '#themes') try { history.replaceState(null, '', location.pathname + location.search); } catch { /* file preview */ }
  }
  for (const b of $$('[data-gallery]')) {
    b.hidden = Boolean(LOCK);
    b.addEventListener('click', () => openGallery(b.id === 'saver-themes' && /^\d\d-/.test(saverShown()) ? saverShown() : null));
  }
  $('#gallery-done').addEventListener('click', closeGallery);
  $('#gd-back').addEventListener('click', () => { gOpen = null; paintGallery(); });
  for (const b of $$('.g-size [data-size]')) b.addEventListener('click', () => { store.set('galleryBig', b.dataset.size === 'big'); gKey = ''; paintGallery(); });
  for (const b of $$('#gd-rooms [data-g-room]')) b.addEventListener('click', () => { if (b.dataset.gRoom !== room.key) setRoom(b.dataset.gRoom); paintGallery(); });
  $('#gd-use').addEventListener('click', async () => {
    const t = gItems().find(x => x.id === gOpen);
    if (!t) return;
    $('#gd-use').disabled = true;
    await pickSaver(t);
    shownWall = null; paintWall(); gKey = ''; paintGallery();
  });
  $('#gd-fav').addEventListener('click', () => { const t = gItems().find(x => x.id === gOpen); if (t) setPref(t, {favorite: !isFav(t.id)}); });
  $('#gd-del').addEventListener('click', () => { const t = gItems().find(x => x.id === gOpen); if (t) setPref(t, {deleted: !isGone(t.id)}); });
  // A click on the shade around the page (on a laptop) closes it.
  gallery.addEventListener('click', e => {
    if (e.target !== gallery) return;
    const r = gallery.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeGallery();
  });
  gallery.addEventListener('cancel', e => {
    e.preventDefault();
    if (gOpen && !wide) { gOpen = null; paintGallery(); } else closeGallery();
  });
  if (location.hash === '#themes' && !LOCK) setTimeout(() => openGallery(), 0);

  $('#rotate').addEventListener('change', async e => {
    const on = e.target.checked;
    try {
      if (on) {
        await saveChoice({rotate: true, source: photoSource()});
        await wallToTv('Start the changing pictures');
      } else {
        // Keep the picture on screen now, here and on the TV.
        const w = photoWall();
        await saveChoice(w ? {id: w.id} : {rotate: false, source: photoSource()});
        say('The picture stays put');
      }
    } catch (err) { e.target.checked = !on; say(err.message, true); }
    shownWall = null;
    paintWall(); paintSettings();
  });

  // ------------------------------------------------------------- the TV
  $('#idle').addEventListener('click', () => {
    const now = here().status?.ambient?.idleMinutes ?? 5;
    const next = IDLE[(IDLE.indexOf(now) + 1) % IDLE.length];
    tvAction({type: 'ambient_settings', idleMinutes: next})
      .then(out => { say(out.message || 'Saved'); poll(); })
      .catch(e => say(e.message, true));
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
  // Clock looks and Reminders (homectl/settings.py clock_looks, proactive):
  // the bedroom's own switches since 2026-10-25, apart from the old voice
  // switch that had stopped both since 30 Sep.
  async function loadRoomSwitches() {
    if (LOCK) return;
    try {
      const got = await call('/settings');
      for (const box of $$('[data-setting]')) box.checked = Boolean(got.values?.[box.dataset.setting]);
    } catch (e) { /* the rows keep what they showed */ }
  }
  for (const box of $$('[data-setting]')) box.addEventListener('change', async e => {
    const on = e.target.checked, name = e.target.dataset.setting;
    try {
      await call('/settings', {[name]: on});
      say((name === 'clock_looks' ? 'Clock looks ' : 'Reminders ') + (on ? 'on' : 'off'));
    } catch (err) { e.target.checked = !on; say(err.message, true); }
  });
  $('#speed').addEventListener('input', () => {
    speed = Number($('#speed').value);
    $('#speed-text').textContent = speed + '×';
    store.set('speed', speed);
  });
  $('#reconnect').addEventListener('click', async () => {
    if (WIFI_OK) { wifiShut(); wifiOpen(); }
    await poll();
    readTv();
    const s = here();
    say(s.status?.connected ? 'Connected to the ' + room.device : s.err || 'The TV is not connected', !s.status?.connected);
  });

  // ===================================================== the iPhone app
  // Inside the iPhone app (JarvisRemote/) the phone's own volume buttons
  // work the TV. The app asks the page to send each press, so it takes the
  // same door to the same room as the volume key on the bar. The app also
  // keeps the room the remote is on: Siri and the Control Center buttons
  // mean that TV when Chris does not name one.
  let appVolume = null;
  function tellApp() {
    if (!APP) return;
    const want = features().has('volume') && Boolean(here().status?.connected);
    if (want === appVolume) return;
    appVolume = want;
    try { APP.postMessage({volumeKeys: want}); } catch { /* the app went away */ }
  }
  window.jarvisRemote = {
    key(k) {
      if (!['volume_up', 'volume_down', 'mute'].includes(k) || !features().has('volume')) return;
      // Up and down move the slider, which comes up to show the level. A
      // room with no number for its volume gets the key, as before.
      if (k === 'mute' || !volBump(k === 'volume_up' ? VOL_NUDGE : -VOL_NUDGE)) send({type: 'key', key: k});
      // The bar's key sinks for a moment, so the phone shows it heard.
      volKey.classList.add('is-pressed'); setTimeout(() => volKey.classList.remove('is-pressed'), 120);
    },
  };

  // ================================================== sent from another app
  // A link that came in the address (?send=), from the "Send to Jarvis"
  // Shortcut in YouTube's share sheet (Chris, 2026-12-02: "send a video I'm
  // watching to Jarvis to put it on one of the TVs"). The phone asks which
  // TV, then plays it there the way a pick from the phone's own list does.
  // A guest's remote has one TV, so it plays there at once.
  function youtubeOf(text) {
    let u;
    try { u = new URL(text); } catch { return null; }
    const host = u.hostname.replace(/^(www|m|music)\./, '');
    let id = '', short = false;
    if (host === 'youtu.be') id = u.pathname.slice(1).split('/')[0];
    else if (host === 'youtube.com') {
      const p = u.pathname.split('/').filter(Boolean);
      if (p[0] === 'watch') id = u.searchParams.get('v') || '';
      else if (['shorts', 'live', 'embed'].includes(p[0])) { id = p[1] || ''; short = p[0] === 'shorts'; }
    }
    if (!/^[\w-]{6,20}$/.test(id)) return null;
    const t = parseInt(u.searchParams.get('t') || '', 10);
    return {id, short, list: u.searchParams.get('list') || '', t: t > 0 ? t : 0};
  }
  async function playSent(key, link) {
    const r = ROOMS[key];
    if (!r) return;
    if (room !== r) changeRoom(key);
    // The room's first read, so the TV is known before the press goes.
    for (let i = 0; i < 40 && !st[key].status; i++) {
      if (i % 10 === 0) poll(r);
      await new Promise(done => setTimeout(done, 200));
    }
    const v = youtubeOf(link);
    // A start time rides in the address; the list's own tap has none.
    if (v && !v.t) ytPlay({id: v.id, short: v.short, list: v.list, title: 'YouTube'}, '', true);
    else if (v) openLink('https://www.youtube.com/watch?v=' + encodeURIComponent(v.id) + '&t=' + v.t + 's');
    else openLink(link);
  }
  function takeSent() {
    const q = new URLSearchParams(location.search), link = (q.get('send') || '').trim();
    if (!q.has('send')) return;
    q.delete('send');
    try { history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : '')); } catch { /* file preview */ }
    if (!looksLikeLink(link)) { if (link) say('That was not a link', true); return; }
    if (LOCK || !sendSheet) { playSent(LOCK || room.key, link); return; }
    const v = youtubeOf(link);
    $('#send-what').textContent = v ? 'YouTube video' : link.replace(/^https?:\/\//, '').slice(0, 80);
    sendSheet._link = link;
    openSheet(sendSheet);
  }
  const sendSheet = $('#send-sheet');
  if (sendSheet) {
    sendSheet.addEventListener('click', e => {
      const b = e.target.closest('[data-send-room]');
      if (!b) return;
      haptic();
      closeSheet(sendSheet);
      playSent(b.dataset.sendRoom, sendSheet._link);
    });
  }

  // ============================================================ the copy
  // The phone keeps a copy of this page and draws it at once (Chris,
  // 2026-12-02: "as close to instant as possible"). Not inside the iPhone
  // app or on a plain http page: neither runs a worker.
  let reloadWhenHidden = false;
  if ('serviceWorker' in navigator && window.isSecureContext && !APP) {
    navigator.serviceWorker.register('/remote-sw.js', {scope: '/'}).catch(() => { /* the network, as before */ });
    navigator.serviceWorker.addEventListener('message', e => {
      const m = e.data && e.data.remote;
      // The Google sign-in ran out: the copy is gone, and a reload signs in.
      if (m === 'signin' && CACHED) location.reload();
      // A new remote went live: take it the next time the phone hides this.
      if (m === 'update' && CACHED) reloadWhenHidden = true;
    });
  }
  // Reload on return to foreground after an update instead of while entering
  // background (background reloads stall inside iOS standalone PWAs).
  let updateHiddenAt = 0;
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { updateHiddenAt = Date.now(); return; }
    if (reloadWhenHidden && (!updateHiddenAt || Date.now() - updateHiddenAt > 30000)) location.reload();
  });

  // ============================================================== start
  // The page came with the bedroom's status, so the first face draws before
  // any request returns.
  setPad(store.get('pad', 'pointer'));
  setTypeTo('tv');
  setRoom(room.key);
  show('tv');
  loadWalls();
  wifiOpen();
  takeSent();
  setInterval(() => { if (!document.hidden) poll(); }, 3000);
  // The held request restarts itself if it died (a dropped connection).
  setInterval(() => { if (!document.hidden) watchTv(); }, 5000);
  setInterval(() => { if (!document.hidden && panel === 'lights') loadLights(); }, 30000);
  setInterval(() => { if (!document.hidden) paintWall(); }, 15000);
  setInterval(() => { if (!document.hidden) loadWalls(); }, 10 * 60 * 1000);
  setInterval(() => readMedia(), 4000);
  document.addEventListener('visibilitychange', () => {
    endTouches();
    // A line hidden for a few seconds is still good (the phone's lock screen,
    // a glance at a message), so its first press back rides it. A dead one
    // costs that press 0.7 s and it goes through the door. After a longer
    // sleep the line is pinged first, as before.
    if (document.hidden) { forget(); wifi.hiddenAt = Date.now(); micLeave(); volClose(); return; }
    if (wifi.open && Date.now() - (wifi.hiddenAt || 0) > WIFI_SLEEP_MS) wifi.open = false;
    wifiWake();
    wakeAsked = false;     // Home reads the wake up again
    if (panel === 'settings') readWake();
    // Back on the phone: read everything at once, so the face is right
    // before the thumb lands.
    poll(); paintWall(); readMediaSoon(300); takeShot();
    readTv();
    if (panel === 'lights') loadLights();
    if (panel === 'tj') loadTj(false);
    if (panel === 'settings') loadScenes();
  });
})();
