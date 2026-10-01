// Light sync: an animation on the TV that carries on past its edges into the
// Govee strips behind it and the light bars beside it.
//
// One colour field is the whole trick. Each effect is a function of where you
// are and when. The screen draws that function inside the picture; the strips
// get the same function sampled at the place each segment sits, just outside
// the picture (data/strips.json, read through /strip/layout). So a ring that
// leaves the screen at the top left reaches the wall behind the top left a
// moment later, and the light bars further out a moment after that. The
// screen and the strips cannot disagree, because there is only one picture.
//
// Places are in screen units: the picture runs 0..1 across (u) and 0..1 down
// (v). The effects work in centred units with the TV's shape: X runs -0.89 to
// 0.89, Y runs -0.5 to 0.5, so a circle is round on a 16:9 screen.
//
// The page posts each frame's strip colours to the room's server, which
// streams them to the strips (homectl/strip.py). It is the clock: when it
// stops posting, the server gives the strips back their old look.
//
// ?saver is the screensaver. The home screen puts this page in a frame when
// the TV has been idle, and removes it at the first press. It shows no words
// and holds one effect (Orb, unless ?mode says otherwise). A room that says
// no (the strip is off, the TV is on another input) gets asked again in 30
// seconds. ?lit= names the strips that are on, for a room whose server cannot
// tell: the screensaver uses only those, so it never turns a strip on.
(() => {
  'use strict';
  const cfg = window.LIGHTSYNC || {};
  const params = new URLSearchParams(location.search);
  const filled = s => typeof s === 'string' && s && !s.startsWith('__');
  const API = filled(cfg.api) ? cfg.api : null;
  const TOKEN = filled(cfg.token) ? cfg.token : '';
  const PREVIEW = params.has('preview');
  const DRY = params.has('dry') || !API;
  const SAVER = params.has('saver');
  const LIT = params.has('lit') ? new Set(params.get('lit').split(',').filter(Boolean)) : null;
  const REST_MS = 30000;
  // When the strips show a frame, against the screen, in seconds. The screen
  // is the slow one: WebKit draws the frame, then the TV works on the picture
  // before it lights a pixel, while a strip shows its colour a few
  // milliseconds after the packet lands. On 2026-10-01 Chris saw the strips
  // change about half a second before the screen, so the strips show the
  // picture from that long ago. Negative trails the screen. Each TV's number
  // comes with its layout (lead_s in data/strips.json); ?lead= overrides it.
  const clampLead = v => Math.max(-1.5, Math.min(0.5, v));
  const leadAsked = Number(params.get('lead'));
  const LEAD_ASKED = params.has('lead') && Number.isFinite(leadAsked) ? clampLead(leadAsked) : null;
  let lead = LEAD_ASKED ?? -0.4;
  const SEND_GAP = 1000 / 30;
  const ROTATE_S = 90;
  const ASPECT = 16 / 9;
  const W = 240, H = 135;               // the picture is drawn this small and scaled up

  // ------------------------------------------------------------- colour
  const TAU = Math.PI * 2;
  const fract = x => x - Math.floor(x);
  const smooth = (a, b, x) => { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  // Hue 0..1 to linear rgb, fully saturated. Written out to avoid allocating.
  function hue(h, out, k = 1) {
    h = fract(h) * 6;
    const i = h | 0, f = h - i;
    let r, g, b;
    switch (i) {
      case 0: r = 1; g = f; b = 0; break;
      case 1: r = 1 - f; g = 1; b = 0; break;
      case 2: r = 0; g = 1; b = f; break;
      case 3: r = 0; g = 1 - f; b = 1; break;
      case 4: r = f; g = 0; b = 1; break;
      default: r = 1; g = 0; b = 1 - f;
    }
    // Squaring the ramps makes the in-between hues pure, not washed out.
    out[0] += r * r * k; out[1] += g * g * k; out[2] += b * b * k;
  }

  // ------------------------------------------------------------ effects
  // Each effect: prepare(t) once a frame, then at(X, Y, d, a, out) per point,
  // adding linear light into out. d is the distance from the centre, a the
  // angle. Light above 1 is fine: it is rolled off before display.
  const EFFECTS = [
    {
      // Rings of colour born at the centre, one every 1.8 s, travelling out
      // across the screen, onto the wall, and out to the light bars.
      name: 'Pulse',
      period: 1.8, speed: 0.62, rings: [],
      prepare(t) {
        this.rings.length = 0;
        const newest = Math.floor(t / this.period);
        for (let k = newest; k > newest - 6; k--) {
          const age = t - k * this.period;
          const r = age * this.speed;
          if (r > 2.2) break;
          this.rings.push({ r, age, w: 0.06 + 0.05 * r, amp: 1.5 * Math.exp(-0.3 * r),
                            h: k * 0.137 + t * 0.01 });
        }
      },
      at(X, Y, d, a, out) {
        out[0] += 0.004; out[1] += 0.003; out[2] += 0.010;
        for (const g of this.rings) {
          const off = d - g.r;
          let k = g.amp * Math.exp(-(off * off) / (g.w * g.w));
          if (off < 0) k += 0.22 * g.amp * Math.exp(off / 0.3);      // the wake behind it
          if (g.age < 0.6) k += 2.2 * Math.exp(-d * d / 0.015) * (1 - g.age / 0.6);  // the birth flash
          if (k > 0.002) hue(g.h + 0.04 * d, out, k);
        }
      },
    },
    {
      // Two comets chase each other around the frame. On screen they are a
      // swirling sweep; on the strips, a light running round the TV.
      name: 'Orbit',
      prepare(t) { this.head = t * TAU / 5.5; this.t = t; },
      at(X, Y, d, a, out) {
        const reach = smooth(0.05, 0.85, d);
        for (let c = 0; c < 2; c++) {
          let behind = (this.head + c * Math.PI - a - d * 0.9) % TAU;
          if (behind < 0) behind += TAU;
          // Bright at the head, a long tail behind, and a soft front edge so
          // the head does not cut a hard line across the picture.
          const front = 1 - Math.exp(-behind / 0.3);
          const k = reach * (1.6 * Math.exp(-behind / 0.9) * front + 0.06);
          hue(this.t * 0.03 + c * 0.5 + behind * 0.05, out, k);
        }
      },
    },
    {
      // Slow bands of colour drifting outward, for when the room should be
      // calm. Nothing here moves faster than a breath.
      name: 'Tide',
      prepare(t) { this.t = t; },
      at(X, Y, d, a, out) {
        const t = this.t;
        // The angle means nothing at the very centre, so it fades in.
        const twist = Math.sin(a * 2 + t * 0.21) * 0.8 * smooth(0, 0.35, d);
        const w = Math.sin(d * 3.2 - t * 0.7 + twist)
                + 0.6 * Math.sin(X * 2.1 + t * 0.33 + Math.sin(Y * 3 - t * 0.27));
        const k = 0.12 + 0.42 * (0.5 + 0.5 * Math.sin(w * 1.4 + t * 0.4));
        // A narrow palette that wanders round the wheel over a few minutes.
        hue(0.55 + 0.07 * w + t * 0.004, out, k);
      },
    },
    {
      // A double beat, lub-dub, that starts in the middle and travels out.
      // Each beat a new colour.
      name: 'Heartbeat',
      period: 1.25, delay: 0.42,
      prepare(t) { this.t = t; },
      at(X, Y, d, a, out) {
        const local = this.t - d * this.delay;
        const n = Math.floor(local / this.period);
        const p = local - n * this.period;
        const thump = x => x < 0 ? 0 : Math.exp(-x * 5) * (1 - Math.exp(-x * 40));
        const k = (1.8 * thump(p) + 1.1 * thump(p - 0.28)) * (1 - 0.25 * smooth(0, 1.6, d)) + 0.05;
        hue(0.92 + 0.11 * Math.sin(n * 1.7), out, k);
      },
    },
    {
      // One coloured orb that wanders over a black screen, and is the light
      // in the room. The strips do not show the screen's black around it:
      // each segment gets the orb's colour, brighter the nearer the orb is,
      // so the wall glows on the side the orb is passing. Two slow sines on
      // each axis never quite repeat, and take it close to every edge.
      name: 'Orb',
      // A random start, so each screensaver begins somewhere new, in a new colour.
      R: 0.075, pace: 1.8, c: [0, 0, 0], seed: Math.random() * 1000,
      prepare(t) {
        t += this.seed;
        const s = t * this.pace;
        this.x = 0.58 * Math.sin(s * 0.083 + 0.5) + 0.22 * Math.sin(s * 0.191 + 2.1);
        this.y = 0.29 * Math.sin(s * 0.107 + 1.3) + 0.12 * Math.sin(s * 0.233 + 0.4);
        this.r = this.R * (1 + 0.05 * Math.sin(t * 0.9));
        // One trip round the colour wheel every three minutes or so.
        this.c[0] = this.c[1] = this.c[2] = 0;
        hue(0.58 + t * 0.0055, this.c);
      },
      at(X, Y, d, a, out) {
        const dx = X - this.x, dy = Y - this.y;
        const q = Math.sqrt(dx * dx + dy * dy) / this.r;
        if (q > 6) return;                       // the black screen
        // A solid disc with a soft rim, a paler middle, and a faint halo.
        const disc = 1 - smooth(0.8, 1.0, q);
        const k = 1.5 * disc + 0.35 * Math.exp(-q * q / 5);
        const white = 0.2 * disc * Math.exp(-q * q * 2);
        const c = this.c;
        out[0] += c[0] * k + white; out[1] += c[1] * k + white; out[2] += c[2] * k + white;
      },
      // What a strip segment at (X, Y) gets from the orb: its colour, falling
      // off with distance, so the nearest segment glows and the far side of
      // the TV keeps only a faint tint.
      light(X, Y, out) {
        const dx = X - this.x, dy = Y - this.y;
        const k = 2.0 / (1 + (dx * dx + dy * dy) / (0.18 * 0.18));
        const c = this.c;
        out[0] += c[0] * k; out[1] += c[1] * k; out[2] += c[2] * k;
      },
    },
  ];

  // --------------------------------------------------------------- state
  const asked = (params.get('mode') || (SAVER ? 'orb' : '')).toLowerCase();
  let effect = Math.max(0, EFFECTS.findIndex(e => e.name.toLowerCase() === asked));
  let picked = params.has('mode') || SAVER;
  let since = performance.now();
  let strips = [];
  // Effect changes, newest last. A strip that trails the screen must change
  // effect when the screen did, not the moment the key was pressed.
  const switches = [];
  function effectAt(t) {
    let e = effect;
    for (let i = switches.length - 1; i >= 0 && t < switches[i].at; i--) e = switches[i].was;
    return e;
  }

  // Light is linear; a screen expects it gamma-encoded, a strip does not.
  // So one rolled-off value v feeds the screen as v^(1/2.2) and the strip as v.
  const roll = x => 1 - Math.exp(-1.25 * x);

  // ------------------------------------------------------- the picture
  const canvas = document.getElementById('field');
  canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext('2d', { alpha: false });
  const img = ctx.createImageData(W, H);
  const gridD = new Float32Array(W * H), gridA = new Float32Array(W * H);
  const gridX = new Float32Array(W * H), gridY = new Float32Array(W * H);
  for (let j = 0; j < H; j++) for (let i = 0; i < W; i++) {
    const X = ((i + 0.5) / W - 0.5) * ASPECT, Y = (j + 0.5) / H - 0.5, n = j * W + i;
    gridX[n] = X; gridY[n] = Y; gridD[n] = Math.hypot(X, Y); gridA[n] = Math.atan2(Y, X);
  }
  // A 4x4 ordered dither of under one level, so dark gradients do not band
  // when scaled up. It is added after the screen's curve: added before, the
  // curve multiplies it and the darks turn into a visible grid.
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(v => v / 16 - 0.5);
  const GAMMA = new Float32Array(4096);
  for (let i = 0; i < 4096; i++) GAMMA[i] = 255 * Math.pow(i / 4095, 1 / 2.2);
  const level = v => GAMMA[Math.max(0, Math.min(4095, roll(v) * 4095 | 0))];

  const px = new Float32Array(3);
  function draw(t) {
    const e = EFFECTS[effect];
    e.prepare(t);
    const data = img.data;
    for (let n = 0, o = 0; n < W * H; n++, o += 4) {
      px[0] = px[1] = px[2] = 0;
      e.at(gridX[n], gridY[n], gridD[n], gridA[n], px);
      const dz = BAYER[((n / W | 0) & 3) * 4 + (n % W & 3)];
      data[o] = level(px[0]) + dz;          // the array clamps and rounds
      data[o + 1] = level(px[1]) + dz;
      data[o + 2] = level(px[2]) + dz;
      data[o + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }

  // The colour of every segment, as the strip should show it.
  function stripColours(t) {
    const e = EFFECTS[effectAt(t)];
    e.prepare(t);
    const out = {};
    for (const s of strips) {
      let hex = '';
      const rgb = [];
      for (const [u, v] of s.points) {
        const X = (u - 0.5) * ASPECT, Y = v - 0.5;
        px[0] = px[1] = px[2] = 0;
        if (e.light) e.light(X, Y, px);
        else e.at(X, Y, Math.hypot(X, Y), Math.atan2(Y, X), px);
        const c = [roll(px[0]), roll(px[1]), roll(px[2])].map(x => Math.round(255 * x));
        rgb.push(c);
        hex += c.map(x => x.toString(16).padStart(2, '0')).join('');
      }
      s.now = rgb;
      out[s.name] = hex;
    }
    return out;
  }

  // ------------------------------------------------------------ sending
  let inFlight = false, lastSent = 0, failures = 0, live = false, restUntil = 0;
  async function send(colours) {
    if (DRY || inFlight || !Object.keys(colours).length || performance.now() < restUntil) return;
    inFlight = true;
    try {
      const r = await fetch(API + '/strip/frame', {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + TOKEN },
        body: JSON.stringify(SAVER ? { strips: colours, saver: true } : { strips: colours }),
      });
      const got = await r.json().catch(() => ({}));
      if (!r.ok || got.ok === false) throw new Error(got.why || got.error || 'HTTP ' + r.status);
      failures = 0; live = true;
    } catch (err) {
      failures++; live = false;
      // A screensaver does not argue: it waits, then asks again.
      if (SAVER) restUntil = performance.now() + REST_MS;
      if (failures === 3) note('The strips are not answering: ' + err.message, 6000);
    } finally { inFlight = false; }
  }
  // A screensaver sends no stop. Its frame goes at the first press, and two
  // seconds of silence give the strips back. A stop from it could land on
  // the light sync a person just opened, and end that instead.
  function stopStrips() {
    if (DRY || SAVER) return;
    try { navigator.sendBeacon(API + '/strip/stop?token=' + encodeURIComponent(TOKEN), '{}'); } catch {}
  }
  addEventListener('pagehide', stopStrips);

  // ------------------------------------------------------------ preview
  // ?preview shrinks the picture and draws the strips around it as glows on
  // a wall, from the same colours the strips are sent. That is how the
  // mapping is checked without standing in the room.
  const wall = document.getElementById('wall');
  const wctx = wall.getContext('2d');
  if (PREVIEW) document.body.classList.add('preview');
  function drawWall() {
    if (!PREVIEW) return;
    const r = canvas.getBoundingClientRect();
    const dpr = devicePixelRatio || 1;
    if (wall.width !== innerWidth * dpr) { wall.width = innerWidth * dpr; wall.height = innerHeight * dpr; }
    wctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    wctx.fillStyle = '#07070a'; wctx.fillRect(0, 0, innerWidth, innerHeight);
    wctx.globalCompositeOperation = 'lighter';
    for (const s of strips) {
      if (!s.now) continue;
      const bar = /bar/i.test(s.name);
      s.points.forEach(([u, v], i) => {
        const x = r.left + u * r.width, y = r.top + v * r.height;
        const [cr, cg, cb] = s.now[i];
        const rad = bar ? r.width * 0.05 : r.width * 0.12;
        const g = wctx.createRadialGradient(x, y, 0, x, y, rad);
        g.addColorStop(0, `rgba(${cr},${cg},${cb},0.55)`);
        g.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
        wctx.fillStyle = g; wctx.fillRect(x - rad, y - rad, rad * 2, rad * 2);
        wctx.fillStyle = `rgb(${cr},${cg},${cb})`;
        wctx.beginPath(); wctx.arc(x, y, bar ? 5 : 3, 0, TAU); wctx.fill();
      });
    }
    wctx.globalCompositeOperation = 'source-over';
  }

  // ------------------------------------------------------------- words
  const label = document.getElementById('label');
  let noteTimer = 0;
  function note(text, ms = 2600) {
    if (SAVER) return;
    label.textContent = text; label.classList.add('on');
    clearTimeout(noteTimer); noteTimer = setTimeout(() => label.classList.remove('on'), ms);
  }
  function pick(step) {
    const at = (performance.now() - start) / 1000;
    switches.push({ at, was: effect });
    while (switches.length && switches[0].at < at - 5) switches.shift();
    effect = (effect + step + EFFECTS.length) % EFFECTS.length;
    since = performance.now();
    note(EFFECTS[effect].name);
  }
  addEventListener('keydown', ev => {
    if (ev.key === 'ArrowRight' || ev.key === 'ArrowDown') { picked = true; pick(1); ev.preventDefault(); }
    else if (ev.key === 'ArrowLeft' || ev.key === 'ArrowUp') { picked = true; pick(-1); ev.preventDefault(); }
  });

  // --------------------------------------------------------------- loop
  const start = performance.now();
  let lastDraw = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    if (!picked && now - since > ROTATE_S * 1000) pick(1);
    const t = (now - start) / 1000;
    if (now - lastDraw >= 1000 / 60 - 2) { lastDraw = now; draw(t); }
    if (now - lastSent >= SEND_GAP - 2) {
      lastSent = now;
      const colours = stripColours(t + lead);
      send(colours);
      drawWall();
    }
  }

  const FALLBACK = {
    strips: [
      { name: 'TV strip', points: [[-0.02, 0.75], [-0.02, 0.25], [0.125, -0.03], [0.375, -0.03], [0.625, -0.03], [0.875, -0.03], [1.02, 0.25], [1.02, 0.75], [0.875, 1.03], [0.625, 1.03], [0.375, 1.03], [0.125, 1.03]] },
    ],
  };
  async function boot() {
    let layout = null;
    if (API) {
      try {
        const r = await fetch(API + '/strip/layout', { headers: { Authorization: 'Bearer ' + TOKEN } });
        layout = await r.json();
      } catch {}
    }
    if (!layout || !layout.ok) layout = FALLBACK;
    if (LEAD_ASKED === null && Number.isFinite(layout.lead_s)) lead = clampLead(layout.lead_s);
    strips = (layout.strips || []).filter(s => (DRY || s.live !== false) && (!LIT || LIT.has(s.name))).map(s => ({ ...s }));
    const off = (layout.strips || []).filter(s => s.live === false);
    note('Light sync · ' + EFFECTS[effect].name + (off.length ? ' · ' + off.map(s => s.name + ': ' + s.why).join(' · ') : ''), 4500);
    requestAnimationFrame(frame);
    // The home screen waits for this. No word from the frame in a few
    // seconds, and it shows one of its own screensavers instead.
    if (SAVER && parent !== window) parent.postMessage({ lightsync: 'ready' }, '*');
  }
  boot();
})();
