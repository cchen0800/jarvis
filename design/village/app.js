// The frame for Smiski Island as an app on the TV (T071). The theme's own
// frame (design/screensavers/frame.js) brings a clock, news cards and the
// screensaver's messages. The app needs none of them: only a 1920 by 1080
// stage scaled to the screen, and a loop that rests while the page is
// hidden. build_theme.py puts this file in front of the town's code.
// ?still=8 runs until 8 seconds, then holds still (for a picture).
// On a phone or a computer, away from the TV, the page is /island/play
// (Chris, 2026-10-08: "an app that we can use to visit the islands when we
// are away from the tv"); ?web does the same anywhere. Then the stage takes
// the window's shape, its long side 1920 dots, so the island fills the
// screen with no bands, and the picture is drawn at the screen's own
// sharpness (`px`, 0.75 to 1.5 dots for each stage dot). Turned from tall to
// wide, the stage takes the new shape a moment later (Frame.onShape).
window.Frame = (() => {
  const params = new URLSearchParams(location.search);
  const still = params.has('still') ? Number(params.get('still') || 8) : null;
  const web = location.pathname === '/island/play' || params.has('web');
  const shapeOf = () => { const a = innerWidth / innerHeight; return a >= 1 ? [1920, Math.round(1920 / a)] : [Math.round(1920 * a), 1920]; };
  let W = 1920, H = 1080, px;
  if (web) {
    [W, H] = shapeOf();
    px = Math.max(0.75, Math.min(1.5, innerWidth / W * (devicePixelRatio || 1)));
    document.documentElement.classList.add('web');
  }
  const stage = document.createElement('div');
  stage.className = 'fr-stage';
  // Fixed, so a stage wider than the window never widens the page: a phone
  // would then zoom the whole page out, and the hands with it.
  if (web) Object.assign(stage.style, {position: 'fixed', width: W + 'px', height: H + 'px'});
  const scene = document.createElement('div');
  scene.className = 'fr-scene';
  stage.append(scene);
  document.body.append(stage);
  // On the web the stage covers the window (a moment of a new shape crops a
  // little, never shows a band); on a TV it fits inside the screen.
  const fit = () => {
    const s = (web ? Math.max : Math.min)(innerWidth / W, innerHeight / H);
    stage.style.transform = `translate(-50%,-50%) scale(${s})`;
  };
  fit();
  addEventListener('resize', fit);
  // The phone turned on its side, its bars came and went, or the window was
  // made wider: once the window holds still, the stage takes its new shape
  // and the picture is drawn to it (theme.html), with no new page.
  let shaping = 0;
  if (web) addEventListener('resize', () => {
    clearTimeout(shaping);
    shaping = setTimeout(() => {
      const [w, h] = shapeOf();
      if (Math.abs(w - W) < 8 && Math.abs(h - H) < 8) return;
      W = w; H = h;
      Object.assign(window.Frame, {W, H});
      Object.assign(stage.style, {width: W + 'px', height: H + 'px'});
      window.Frame.onShape?.(W, H);
      fit();
    }, 150);
  });
  // A pinch on the page would zoom the whole page in Safari, the stick with
  // it; the picture takes the hands itself (theme.html).
  if (web) document.addEventListener('gesturestart', e => e.preventDefault());

  const loops = [];
  let running = false, t0 = performance.now(), lastAt = 0;
  function frame(now) {
    if (document.hidden) { running = false; return; }
    if (now - lastAt >= 1000 / Frame.fps - 2) {
      const dt = lastAt ? Math.min(.1, (now - lastAt) / 1000) : 1 / 60;
      lastAt = now;
      const t = (now - t0) / 1000;
      for (const fn of loops) fn(t, dt);
      if (still !== null && t >= still) { running = false; document.documentElement.dataset.still = 'done'; return; }
    }
    requestAnimationFrame(frame);
  }
  function start() {
    if (running || document.documentElement.dataset.still) return;
    running = true;
    lastAt = 0;
    requestAnimationFrame(frame);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) start(); });
  return {stage, scene, still, fps: 60, app: true, web, W, H, px, loop(fn) { loops.push(fn); start(); }};
})();

// The island's message door (T073b): the room's machine calls
// window.island.take(msg) in this page (tvos/bridge.js). It reaches the
// theme's own message listener, so the app and the screensaver read one shape.
// It notes when it took each message, as the clock's time in ms, with the
// counters of the slots in it (`took`, the last 100), so
// tools/island_touch.mjs can time a tap on the phone to the TV.
window.island = {took: [], take(msg) {
  if (!msg || typeof msg !== 'object') return;
  const m = msg.island || {}, n = {};
  for (const k of ['look', 'fly', 'steer', 'let_go']) if (m[k]) n[k] = m[k].n;
  this.took.push({at: performance.timeOrigin + performance.now(), n, to: m.fly && m.fly.to});
  if (this.took.length > 100) this.took.shift();
  dispatchEvent(new MessageEvent('message', {data: msg}));
}};

// The web page's own hands (/island/play): a stick that walks your Smiski,
// Do, the keys, and Today. They are the moves the TV takes from the remote
// (game.js MOVES), made here with this page's own counters, so nothing goes
// through the room. The page reads the saved island every 10 seconds (GET
// /island/tv), as the TV's home page does, and not while it is hidden.
if (Frame.web) (() => {
  const meta = name => document.querySelector(`meta[name="${name}"]`)?.content || '';
  const token = meta('island-token'), who = meta('island-who') || 'owner';
  let n = Date.now(), mine = false;
  const town = () => window.town?.life;   // the town's life (life.js), once the page has built it
  const move = (k, m = {}) => { if (mine) window.island.take({island: {[k]: {n: ++n, who, ...m}}}); };
  const el = (tag, cls, text) => Object.assign(document.createElement(tag), {className: cls, textContent: text || ''});
  const hands = el('div', 'iw');
  const today = Object.assign(el('a', 'iw-today', 'Today'), {href: '/island'});
  const stick = el('div', 'iw-stick'), knob = el('span');
  stick.append(knob);
  stick.setAttribute('role', 'group'); stick.setAttribute('aria-label', 'Walk');
  const press = el('button', 'iw-do', 'Do');
  press.type = 'button';
  // A line when the stick has nothing to walk: no Smiski yet, or yours is
  // off on the ferry. One in its house comes out when the stick is pushed
  // (life.js comeOut), so that needs no line. `show` is what the page draws,
  // from this page's own town or from the Mini's.
  const note = el('div', 'iw-note'), noteText = el('span'), noteGo = Object.assign(el('a'), {href: '/island'});
  note.append(noteText, ' ', noteGo);
  note.hidden = true;
  let me;   // undefined before the first read, null when you have no Smiski
  function say() {
    const w = me && window.town?.life?.folk?.[me.body];
    const [text, go] = me === null ? ['No Smiski yet.', 'Start one']
      : w && w.show.hidden && me.state === 'ferry' ? [`${me.name || 'Your Smiski'} is away.`, 'Open Today'] : ['', ''];
    if (noteText.textContent !== text) { noteText.textContent = text; noteGo.textContent = go; }
    note.hidden = !text;
  }
  setInterval(say, 1000);
  // Under the buttons, the whole screen takes the hands, as in a phone game
  // (Chris, 2026-10-08: "react instantly to my swipe ... PUBG mobile level of
  // control"): a thumb that lands on the lower left is the stick, there where
  // it lands; any other finger, or the mouse, turns the view as far as it
  // moves, in the same frame; two fingers on the view pinch it closer.
  const pad = el('div', 'iw-pad');
  hands.append(pad, today, stick, press, note);
  document.body.append(hands);

  const auth = token ? {Authorization: 'Bearer ' + token} : {};
  let bodies = {};   // each player's Smiski: id -> {body, state, to}, from the last read
  async function read() {
    try {
      const r = await fetch('/island/tv', {cache: 'no-store', headers: auth});
      if (!r.ok) return;
      const msg = await r.json();
      const all = Array.isArray(msg.smiskis) ? msg.smiskis.filter(s => s && typeof s.id === 'string') : [];
      const s = all.find(s => s.id === who);
      mine = Boolean(s);
      me = s || null;
      bodies = Object.fromEntries(all.map(s => [s.id, {body: s.body, state: s.state ?? null, to: s.to ?? null}]));
      say();
      window.island.take({island: msg});
    } catch { /* the next read tries again */ }
  }
  read();
  setInterval(() => { if (!document.hidden) read(); }, 10000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) read(); });

  // The stick: x right and y down, each -1 to 1, as the phone remote sends
  // them. A push is sent when it changes, and again each 2 seconds while it
  // is held, since the town lets go of a push with no news (life.js STEER).
  // Up walks the way the camera looks (game.js steerWay), so a held push is
  // sent again as soon as the view turns under it.
  let held = null, sent = null, sentAt = 0, sentTurn = null, keep = 0, pushedAt = -1e9;
  // The way the camera faces as last drawn, in degrees round (orbit.js
  // `turn`): its back points at (sin, cos) of it. The stick's way is worked
  // out from the drawn camera (game.js steerWay), so this is what it saw.
  const turnNow = () => { const e = window.town?.view?.camera.matrixWorld.elements; return e ? Math.atan2(e[8], e[10]) * 180 / Math.PI : 0; };
  // Does the page draw the Mini's town now (mirror.js)? Then this page's own
  // town stands still, and only the Smiski it walks moves in it.
  const glass = () => { const g = window.town?.mirror; return g && g.fresh(performance.now() / 1000) ? g : null; };
  // `driving`: this page's stick walks your Smiski in this page's own town
  // now, so the hand feels no wait. Before the first push it is stood where
  // the screen shows it: one in its house comes out of the door, and one
  // away on the ferry cannot be walked.
  let driving = false;
  function takeOver() {
    const life = town(), w = me && life?.folk?.[me.body];
    if (!w) return false;
    const g = glass(), m = g && g.last(me.body);
    if (m) {
      if (m.hidden && me.state === 'ferry') return false;
      if (m.hidden) life.out(me.body, me.house); else life.put(me.body, m.x, m.z, m.turn);
    } else if (w.hidden && !life.out(me.body)) return false;
    return true;
  }
  function push(x, y, again = false) {
    const now = performance.now();
    if (!driving) {
      if (!takeOver()) return;
      driving = true;
      window.town.drive = me.body;
    }
    pushedAt = now;
    if (!again && sent && Math.abs(x - sent[0]) < 0.04 && Math.abs(y - sent[1]) < 0.04 && now - sentAt < 2000) return;
    sent = [x, y]; sentAt = now; sentTurn = turnNow();
    move('steer', {x: +x.toFixed(2), y: +y.toFixed(2)});
  }
  Frame.loop(() => { if (sent && driving && Math.abs(turnNow() - sentTurn) > 1) push(...sent, true); });
  function letGo() {
    clearInterval(keep);
    if (sent) move('let_go');
    sent = null;
  }
  // `base` is where the stick's middle is while a thumb holds it, in the
  // window's dots. A thumb on the stick holds it where it stands; a thumb
  // on the lower left (`float`) brings the stick to it.
  let base = null;
  function at(e) {
    const half = stick.offsetWidth / 2;
    let x = (e.clientX - base[0]) / half, y = (e.clientY - base[1]) / half;
    const l = Math.hypot(x, y);
    if (l > 1) { x /= l; y /= l; }
    knob.style.transform = `translate(${x * half * 0.55}px, ${y * half * 0.55}px)`;
    push(x, y);
  }
  function grab(e, float) {
    const half = stick.offsetWidth / 2, mid = [stick.offsetLeft + half, stick.offsetTop + half];
    held = e.pointerId;
    base = float ? [e.clientX, e.clientY] : mid;
    stick.style.transform = float ? `translate(${base[0] - mid[0]}px, ${base[1] - mid[1]}px)` : '';
    stick.classList.add('held');
    at(e);
    clearInterval(keep); keep = setInterval(() => sent && push(...sent, true), 2000);
  }
  function drop() {
    held = null; base = null;
    stick.classList.remove('held'); stick.style.transform = ''; knob.style.transform = '';
    letGo();
  }
  stick.addEventListener('pointerdown', e => {
    if (held !== null) return;
    stick.setPointerCapture(e.pointerId);
    grab(e, false);
  });
  const looks = new Map();   // each finger on the view: pointerId -> [x, y]
  pad.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    pad.setPointerCapture(e.pointerId);
    if (e.pointerType !== 'mouse' && held === null && e.clientX < innerWidth * 0.45 && e.clientY > innerHeight * 0.35) return grab(e, true);
    looks.set(e.pointerId, [e.clientX, e.clientY]);
  });
  function moved(e) {
    if (e.pointerId === held) return at(e);
    const was = looks.get(e.pointerId), view = window.town?.view;
    if (!was || !view) return;
    if (looks.size > 1) {
      // Two fingers: the gap between them, wider or narrower, brings the
      // view closer or takes it back.
      const other = [...looks].find(([id]) => id !== e.pointerId)[1];
      const before = Math.hypot(was[0] - other[0], was[1] - other[1]), after = Math.hypot(e.clientX - other[0], e.clientY - other[1]);
      if (before > 10) view.zoom(after / before);
    } else {
      // One: the view turns as far as the finger moves, 300 degrees across
      // the long side of the screen, and looks down as it is drawn down.
      const k = 300 / Math.max(innerWidth, innerHeight);
      view.look((was[0] - e.clientX) * k, (e.clientY - was[1]) * k * 0.6);
    }
    looks.set(e.pointerId, [e.clientX, e.clientY]);
  }
  pad.addEventListener('pointermove', moved);
  stick.addEventListener('pointermove', moved);
  for (const end of ['pointerup', 'pointercancel', 'lostpointercapture']) for (const on of [pad, stick]) on.addEventListener(end, e => {
    if (e.pointerId === held) drop();
    looks.delete(e.pointerId);
  });
  pad.addEventListener('wheel', e => { e.preventDefault(); window.town?.view?.zoom(Math.exp(-e.deltaY * 0.0015)); }, {passive: false});
  // Do. With the Mini's town on the screen, the Mini's town does it (the
  // count goes out with where your Smiski stands), and this page stops
  // walking it a moment later, so the screen shows what the town did. A
  // page with its own town does it there, and counts it for the others.
  let presses = 0;
  function doIt() {
    if (!mine) return;
    presses++;
    if (glass()) { if (driving) { letGo(); pushedAt = performance.now() - 1100; } }
    else { move('press'); pushedAt = performance.now(); }
  }
  press.addEventListener('click', doIt);

  // The keys on a computer: the arrows or W A S D walk, Space or E is Do.
  const KEYS = {ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1],
    ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0]};
  const down = new Set();
  function keys() {
    let x = 0, y = 0;
    for (const k of down) { x += KEYS[k][0]; y += KEYS[k][1]; }
    const l = Math.hypot(x, y);
    if (!l) return letGo();
    push(x / l, y / l);
    clearInterval(keep); keep = setInterval(() => sent && push(...sent, true), 2000);
  }
  addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (KEYS[e.code]) { e.preventDefault(); if (!down.has(e.code)) { down.add(e.code); keys(); } }
    else if ((e.code === 'Space' || e.code === 'KeyE') && !e.repeat) { e.preventDefault(); doIt(); }
  });
  addEventListener('keyup', e => { if (down.delete(e.code)) keys(); });
  addEventListener('blur', () => { down.clear(); letGo(); });

  // ---- one Smiski on every screen (homectl/island_live.py) ----
  // The page whose stick walks your Smiski sends where it stands, up to 8
  // times a second while it moves and once when it stops, with how many times
  // Do was pressed. The Mini's town walks it to the same spot (town_sim.mjs),
  // and so does a page that runs its own town (game.js makeFollow). A report
  // counts only under the order it was made under.
  const page = Math.random().toString(36).slice(2, 10);
  const walkingHere = () => held !== null || down.size > 0 || performance.now() - pushedAt < 1500;
  let last = null, flying = false, before = null;
  setInterval(async () => {
    const w = me && town()?.folk?.[me.body];
    if (driving && !walkingHere()) { driving = false; window.town.drive = -1; }
    if (!w || flying) return;
    // Where it stands: in this page's own town while the page walks it or
    // has no other; else where the Mini's town shows it.
    const g = glass(), own = driving || !g, m = own ? null : g.last(me.body);
    const at = own ? (w.hidden ? null : {x: w.x, z: w.z, aim: w.aim ?? w.turn ?? 0}) : m && !m.hidden ? {x: m.x, z: m.z, aim: m.turn} : null;
    if (!at || !(walkingHere() || (last && last.go) || presses !== (last ? last.p : 0))) return;
    const t = performance.now(), go = own && walkingHere() && !!(w.step && w.step.kind === 'steer' && w.step.moving);
    const dt = before && t - before.t < 500 ? (t - before.t) / 1000 : 0, fast = v => Math.max(-19, Math.min(19, v));
    const r = {x: +at.x.toFixed(3), z: +at.z.toFixed(3), aim: +at.aim.toFixed(3),
      vx: go && dt ? +fast((at.x - before.x) / dt).toFixed(2) : 0, vz: go && dt ? +fast((at.z - before.z) / dt).toFixed(2) : 0,
      go, c: page, state: me.state ?? null, to: me.to ?? null, p: presses};
    before = {t, x: at.x, z: at.z};
    if (last && !go && !last.go && r.p === last.p && Math.abs(r.x - last.x) < 0.01 && Math.abs(r.z - last.z) < 0.01) return;
    last = r; flying = true;
    try {
      await fetch('/island/at', {method: 'POST', cache: 'no-store', body: JSON.stringify(r),
        headers: {...auth, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}});
    } catch { last = null; }   // sent again on the next turn
    flying = false;
  }, 120);

  // A page that runs its own town hears where each player's Smiski stands,
  // and walks it there. With the Mini's town on the screen, the Mini does.
  const seen = () => new Promise(go => document.addEventListener('visibilitychange', go, {once: true}));
  const wait = ms => new Promise(go => setTimeout(go, ms));
  let news = {}, heard = 0, after = 0;
  (async function listen() {
    for (;;) {
      if (document.hidden) { await seen(); continue; }
      if (glass()) { await wait(3000); continue; }
      try {
        const r = await fetch(`/island/live?after=${after}&wait=25`, {cache: 'no-store', headers: auth});
        if (!r.ok) throw new Error(r.status);
        const m = await r.json();
        after = m.seq; news = m.at || {}; heard = performance.now();
      } catch { await wait(3000); }
    }
  })();
  setInterval(() => {
    if (glass() || !window.town?.follow) return;
    window.town.follow(news, bodies, (performance.now() - heard) / 1000, (id, a) => a.c === page || (id === who && walkingHere()));
  }, 50);

  // ---- one town on every screen (mirror.js, homectl/island_town.py) ----
  // The Mini runs the town while a page watches, and sends how it looks 20
  // times a second down one open connection (GET /island/town). The page
  // hands each picture to the mirror, and theme.html draws from it. While
  // no picture comes (the town could not start, or the line dropped), the
  // page runs its own town, and asks again.
  (async function watch() {
    let tries = 0;
    for (;;) {
      if (document.hidden) { await seen(); continue; }
      const stop = new AbortController(), hide = () => { if (document.hidden) stop.abort(); };
      document.addEventListener('visibilitychange', hide);
      let got = 0;
      try {
        const r = await fetch('/island/town', {cache: 'no-store', headers: auth, signal: stop.signal});
        if (!r.ok || !r.body) throw new Error(r.status);
        const from = r.body.getReader(), text = new TextDecoder();
        let kept = '';
        for (;;) {
          const {value, done} = await from.read();
          if (done) break;
          kept += text.decode(value, {stream: true});
          for (let cut; (cut = kept.indexOf('\n')) >= 0; kept = kept.slice(cut + 1)) {
            if (!kept.startsWith('data: ')) continue;
            try { if (window.town?.mirror?.take(JSON.parse(kept.slice(6, cut)), performance.now() / 1000)) got++; } catch { /* a broken line: the next whole picture mends it */ }
          }
        }
      } catch { /* asked again below */ }
      document.removeEventListener('visibilitychange', hide);
      tries = got > 20 ? 0 : tries + 1;
      await wait(Math.min(30000, 1500 * 2 ** Math.min(tries, 5)));
    }
  })();
})();
