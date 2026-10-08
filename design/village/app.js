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
  // (life.js comeOut), so that needs no line.
  const note = el('div', 'iw-note'), noteText = el('span'), noteGo = Object.assign(el('a'), {href: '/island'});
  note.append(noteText, ' ', noteGo);
  note.hidden = true;
  let me;   // undefined before the first read, null when you have no Smiski
  function say() {
    const w = me && window.town?.life?.folk?.[me.body];
    const [text, go] = me === null ? ['No Smiski yet.', 'Start one']
      : w && w.hidden && w.in === null ? [`${me.name || 'Your Smiski'} is away.`, 'Open Today'] : ['', ''];
    if (noteText.textContent !== text) { noteText.textContent = text; noteGo.textContent = go; }
    note.hidden = !text;
  }
  setInterval(say, 1000);
  hands.append(today, stick, press, note);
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
  let held = null, sent = null, sentAt = 0, keep = 0, pushedAt = -1e9;
  function push(x, y) {
    const now = performance.now();
    pushedAt = now;
    if (me && town()?.folk?.[me.body]?.hidden) town().out?.(me.body);   // in its house: out it comes
    if (sent && Math.abs(x - sent[0]) < 0.04 && Math.abs(y - sent[1]) < 0.04 && now - sentAt < 2000) return;
    sent = [x, y]; sentAt = now;
    move('steer', {x: +x.toFixed(2), y: +y.toFixed(2)});
  }
  function letGo() {
    clearInterval(keep);
    if (sent) move('let_go');
    sent = null;
  }
  function at(e) {
    const r = stick.getBoundingClientRect(), half = r.width / 2;
    let x = (e.clientX - r.left - half) / half, y = (e.clientY - r.top - half) / half;
    const l = Math.hypot(x, y);
    if (l > 1) { x /= l; y /= l; }
    knob.style.transform = `translate(${x * half * 0.55}px, ${y * half * 0.55}px)`;
    push(x, y);
  }
  stick.addEventListener('pointerdown', e => {
    held = e.pointerId; stick.setPointerCapture(e.pointerId); stick.classList.add('held'); at(e);
    clearInterval(keep); keep = setInterval(() => sent && push(...sent.map(v => v + 0.001)), 2000);
  });
  stick.addEventListener('pointermove', e => { if (e.pointerId === held) at(e); });
  for (const end of ['pointerup', 'pointercancel', 'lostpointercapture']) stick.addEventListener(end, e => {
    if (e.pointerId !== held) return;
    held = null; stick.classList.remove('held'); knob.style.transform = ''; letGo();
  });
  let presses = 0;   // how many times Do was pressed here, for the other screens
  function doIt() {
    if (!mine) return;
    move('press');
    presses++; pushedAt = performance.now();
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
    clearInterval(keep); keep = setInterval(() => sent && push(...sent.map(v => v + 0.001)), 2000);
  }
  addEventListener('keydown', e => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (KEYS[e.code]) { e.preventDefault(); if (!down.has(e.code)) { down.add(e.code); keys(); } }
    else if ((e.code === 'Space' || e.code === 'KeyE') && !e.repeat) { e.preventDefault(); doIt(); }
  });
  addEventListener('keyup', e => { if (down.delete(e.code)) keys(); });
  addEventListener('blur', () => { down.clear(); letGo(); });

  // ---- one Smiski on every screen (homectl/island_live.py) ----
  // Each page runs its own town, so two pages drew two towns (Chris,
  // 2026-10-08: "They need to be the same state"). The page whose stick
  // walks your Smiski sends where it stands, up to 8 times a second while it
  // moves and once when it stops. Every page waits for news of each
  // player's Smiski and walks it to the same spot in its own town; one far
  // off or out of sight is put there at once, and a Do pressed there is
  // done here too. A report counts only under the order it was made under:
  // a new order from the game hands that Smiski back to the town's own plan.
  // The rest of the town is each page's own.
  const page = Math.random().toString(36).slice(2, 10);
  const walkingHere = () => held !== null || down.size > 0 || performance.now() - pushedAt < 1500;
  let last = null, flying = false, before = null;
  setInterval(async () => {
    const w = me && town()?.folk?.[me.body];
    if (!w || w.hidden || flying || (!walkingHere() && !(last && last.go))) return;
    const t = performance.now(), go = walkingHere() && !!(w.step && w.step.kind === 'steer' && w.step.moving);
    const dt = before && t - before.t < 500 ? (t - before.t) / 1000 : 0;
    const r = {x: +w.x.toFixed(3), z: +w.z.toFixed(3), aim: +(w.aim ?? w.turn ?? 0).toFixed(3),
      vx: go && dt ? +((w.x - before.x) / dt).toFixed(2) : 0, vz: go && dt ? +((w.z - before.z) / dt).toFixed(2) : 0,
      go, c: page, state: me.state ?? null, to: me.to ?? null, p: presses};
    before = {t, x: w.x, z: w.z};
    if (last && !go && !last.go && r.p === last.p && Math.abs(r.x - last.x) < 0.01 && Math.abs(r.z - last.z) < 0.01) return;
    last = r; flying = true;
    try {
      await fetch('/island/at', {method: 'POST', cache: 'no-store', body: JSON.stringify(r),
        headers: {...auth, 'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}});
    } catch { last = null; }   // sent again on the next turn
    flying = false;
  }, 120);

  let news = {}, heard = 0, after = 0;
  const placed = {}, pressed = {};   // player id -> the report put in place, and the Do count seen
  (async function listen() {
    for (;;) {
      if (document.hidden) { await new Promise(go => document.addEventListener('visibilitychange', go, {once: true})); continue; }
      try {
        const r = await fetch(`/island/live?after=${after}&wait=25`, {cache: 'no-store', headers: auth});
        if (!r.ok) throw new Error(r.status);
        const m = await r.json();
        after = m.seq; news = m.at || {}; heard = performance.now();
      } catch { await new Promise(go => setTimeout(go, 3000)); }
    }
  })();
  setInterval(() => {
    const life = town();
    if (!life) return;
    const t = performance.now();
    for (const [id, a] of Object.entries(news)) {
      const s = bodies[id], w = s && life.folk[s.body];
      if (!w || !w.order || a.c === page || (id === who && walkingHere())) continue;
      if (a.state !== s.state || a.to !== s.to) continue;   // made under an order that is over
      if (a.p > (pressed[id] ?? a.p)) life.press?.(s.body);
      pressed[id] = a.p;
      // Where it is now: a moving one has gone on since the report.
      const late = Math.min(0.6, a.age + (t - heard) / 1000);
      const dx = a.x + (a.go ? a.vx * late : 0) - w.x, dz = a.z + (a.go ? a.vz * late : 0) - w.z, d = Math.hypot(dx, dz);
      if (w.hidden || d > 6) { life.put(s.body, a.x, a.z, a.aim); placed[id] = a.seq; }
      else if (d > 0.12 && (a.go || t - heard < 2000)) life.steer(s.body, [dx / d * Math.min(1, Math.max(0.2, d / 0.9)), dz / d * Math.min(1, Math.max(0.2, d / 0.9))]);
      else if (!a.go && placed[id] !== a.seq) { life.steer(s.body, null); life.put(s.body, a.x, a.z, a.aim); placed[id] = a.seq; }
    }
  }, 50);
})();
