// The intercom and the effects, drawn and played on a TV.
//
// One file for both TVs (homectl/fx.py is the list of what can be asked):
// the bedroom's launcher loads it as a script, and tvos/bridge.js hands it
// each effect; the living room's P3 runs it in its home page over DevTools
// (livingroom/browser.mjs). When an app covers the home page, the same file
// is run inside the app's page too, to draw there. Running it twice is safe:
// the second run finds the first and does nothing.
//
//   jarvisFx.start(spec)   plays it, and answers (a promise) once it has
//                          started: {ok, audio} or {ok:false, why}
//   jarvisFx.run(spec)     the same with no waiting, for a page that only draws
//   jarvisFx.stop()        ends everything now: the picture, every sound, the
//                          voice, and an app's own sound goes back up
//
// A spec (homectl/fx.py):
//   {kind:'intercom', voice, clip:{url}|{b64}, peaks, seconds}   a chime, then the voice
//   {kind:'message', text}                                       a chime and a large line of text
//   {kind:'echo', word, emoji, count, takes, hold, speak}        the word scattered, iMessage style
//   {kind:'burst', name}       confetti, fireworks, hearts, balloons
//   {kind:'sound', name}       airhorn, rimshot, trombone, applause, crickets
//   {kind:'volume', level, muted}   the TV's volume as a bar, top right, no sound
//   {kind:'answer', heard, text}    Jarvis's answer to the phone's Ask button, a card at the bottom, no sound
// and two switches the sender adds: draw:false (sound only: an app covers
// this page) and quiet:true (picture only: this is the app's page, and the
// home page makes the sound). An echo's `speak` is apart from both: the
// browser's own voice says the word, in whichever page is in front.
//
// Rules this file keeps, because it also runs inside streaming sites:
// - Everything is drawn on one canvas. No markup is written, no style sheet
//   is added, and no file is loaded, so a site's own rules cannot block it.
// - Every sound is made here from tones and noise. Only the voice is a clip.
// - The times of the hits (the chime's two notes, each firework) are the
//   ones the room's lights play (homectl/fxlights.py PATTERNS). Change a
//   time here and change it there.
(() => {
  'use strict';
  const V = 4;
  if (window.jarvisFx && window.jarvisFx.v >= V) return;
  // An older copy in this page is stopped first: this one cannot reach what
  // that one drew.
  try { window.jarvisFx && window.jarvisFx.stop && window.jarvisFx.stop(); } catch { /* it had no stop */ }

  const LOUD = ['#ff2d55', '#ffd60a', '#1a8ed2', '#30d158', '#bf5af2', '#ff9f0a', '#64d2ff', '#ff375f'];
  const BALLOONS = ['#ff5f6d', '#ffc371', '#47c9af', '#5b8def', '#c86dd7'];
  const ACCENT = '#f07a52';
  const FONT = 'Geist, -apple-system, "Segoe UI", system-ui, sans-serif';
  const CHIME = [0, 0.45];                 // the two notes
  const VOICE_AT = 1.1;                    // the voice starts after the chime
  const ROCKETS = [0.9, 1.7, 2.5, 3.3];    // when each firework bursts
  const BEATS = [0, 0.26, 1.1, 1.36, 2.2, 2.46];   // three heartbeats
  const ECHO_BEAT = 0.62;
  const ECHO_STEPS = [0, 12, -12, 7, -7, 12, 0, -12];   // semitones, as homectl/echo.py
  const VOICES = {normal: 'Intercom', chipmunk: 'Intercom · chipmunk', giant: 'Intercom · giant',
    robot: 'Intercom · robot', echo: 'Intercom · echo'};

  const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
  const easeOut = t => 1 - Math.pow(1 - clamp(t), 3);
  const easeBack = t => { t = clamp(t); const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
  // A random stream from the spec's id, so both pages of one TV (and a test)
  // draw the same scatter.
  function rng(seed) {
    let a = 2166136261;
    for (const ch of String(seed)) { a ^= ch.charCodeAt(0); a = Math.imul(a, 16777619); }
    return () => {
      a |= 0; a = a + 0x6D2B79F5 | 0;
      let t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  // ---------------------------------------------------------------- sound
  let ac = null, master = null, squash = null, noiseBuf = null;
  // Every sound goes through `master`. A stop cuts that one off and makes a
  // new one, so every note still waiting for its time plays into nothing.
  function newMaster() {
    master = ac.createGain();
    master.gain.value = 0.9;
    master.connect(squash);
  }
  function audio() {
    if (!ac) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ac = new AC();
      // One loud sound never clips the TV's speakers.
      squash = ac.createDynamicsCompressor();
      squash.connect(ac.destination);
      newMaster();
    }
    if (ac.state !== 'running') ac.resume().catch(() => {});
    return ac;
  }
  const audioState = () => ac ? ac.state : 'none';
  // Waking the sound takes a moment, and a browser that wants a tap first
  // never wakes it. A short wait, so the answer says which one this is.
  const awake = () => Promise.race([ac.resume().catch(() => {}), new Promise(r => setTimeout(r, 400))]);
  function noise() {
    if (!noiseBuf) {
      noiseBuf = ac.createBuffer(1, ac.sampleRate * 2, ac.sampleRate);
      const d = noiseBuf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    return noiseBuf;
  }
  // One tone: a frequency (or a slide from one to another), a short attack
  // and a fall to nothing.
  function tone(at, {freq, to = null, type = 'sine', dur = 0.3, gain = 0.25, attack = 0.006, filter = 0, vibrato = 0}) {
    const t0 = ac.currentTime + at, o = ac.createOscillator(), g = ac.createGain();
    o.type = type;
    o.frequency.setValueAtTime(freq, t0);
    if (to) o.frequency.exponentialRampToValueAtTime(to, t0 + dur);
    if (vibrato) {
      const l = ac.createOscillator(), lg = ac.createGain();
      l.frequency.value = 6; lg.gain.value = vibrato;
      l.connect(lg); lg.connect(o.frequency); l.start(t0); l.stop(t0 + dur + 0.05);
    }
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(gain, t0 + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    let out = o;
    if (filter) { const f = ac.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = filter; o.connect(f); out = f; }
    out.connect(g); g.connect(master);
    o.start(t0); o.stop(t0 + dur + 0.05);
  }
  // One burst of noise through a filter: a pop, a clap, a cymbal, a boom.
  function hiss(at, {dur = 0.2, gain = 0.3, type = 'bandpass', freq = 1500, q = 0.8, attack = 0.003}) {
    const t0 = ac.currentTime + at, s = ac.createBufferSource(), f = ac.createBiquadFilter(), g = ac.createGain();
    s.buffer = noise(); s.loop = true;
    f.type = type; f.frequency.value = freq; f.Q.value = q;
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(gain, t0 + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    s.connect(f); f.connect(g); g.connect(master);
    s.start(t0, Math.random() * 1.5); s.stop(t0 + dur + 0.05);
  }
  function chime() {
    for (const [i, at] of CHIME.entries()) {
      const f = i ? 1046.5 : 784;          // G5, then C6
      tone(at, {freq: f, dur: 0.9, gain: 0.26});
      tone(at, {freq: f * 2, dur: 0.5, gain: 0.07, type: 'triangle'});
    }
  }
  const SOUNDS = {
    airhorn() {
      for (const [at, dur] of [[0, 0.2], [0.28, 0.2], [0.56, 0.9]])
        for (const f of [415, 523, 622])
          tone(at, {freq: f, to: f * 0.97, type: 'sawtooth', dur, gain: 0.16, attack: 0.012, filter: 3200});
    },
    rimshot() {
      hiss(0, {dur: 0.12, gain: 0.5, freq: 1900}); tone(0, {freq: 190, to: 150, dur: 0.12, gain: 0.4, type: 'triangle'});
      hiss(0.18, {dur: 0.14, gain: 0.4, freq: 900}); tone(0.18, {freq: 120, to: 85, dur: 0.18, gain: 0.5, type: 'triangle'});
      hiss(0.5, {dur: 0.9, gain: 0.4, type: 'highpass', freq: 5200}); tone(0.5, {freq: 70, to: 45, dur: 0.25, gain: 0.6});
    },
    trombone() {
      const notes = [[0, 311, 0.36], [0.42, 293, 0.36], [0.84, 277, 0.36]];
      for (const [at, f, dur] of notes) tone(at, {freq: f, type: 'sawtooth', dur, gain: 0.26, attack: 0.03, filter: 1100});
      tone(1.26, {freq: 261, to: 196, type: 'sawtooth', dur: 1.3, gain: 0.28, attack: 0.03, filter: 1000, vibrato: 7});
    },
    applause() {
      // Many small claps, swelling and thinning out over three seconds.
      for (let i = 0; i < 230; i++) {
        const at = Math.random() * 3, swell = Math.sin(Math.PI * clamp(at / 3)) * 0.8 + 0.2;
        hiss(at, {dur: 0.03 + Math.random() * 0.03, gain: 0.16 * swell, freq: 900 + Math.random() * 2400, q: 1.4});
      }
    },
    crickets() {
      for (const [f, off] of [[4300, 0], [4750, 0.23]])
        for (let at = off; at < 2.6; at += 0.5)
          for (let k = 0; k < 3; k++) tone(at + k * 0.045, {freq: f, dur: 0.03, gain: 0.08, attack: 0.004});
    },
    confetti() {
      hiss(0, {dur: 0.18, gain: 0.5, freq: 1400}); tone(0, {freq: 300, to: 900, dur: 0.16, gain: 0.25, type: 'square', filter: 2400});
      for (let i = 0; i < 14; i++) tone(0.15 + i * 0.14 + Math.random() * 0.05, {freq: 1200 + Math.random() * 2200, dur: 0.22, gain: 0.07});
    },
    fireworks() {
      for (const at of ROCKETS) {
        tone(at - 0.7, {freq: 520, to: 1900, dur: 0.66, gain: 0.07, attack: 0.1});
        hiss(at, {dur: 0.7, gain: 0.7, type: 'lowpass', freq: 240, q: 0.5});
        tone(at, {freq: 90, to: 40, dur: 0.5, gain: 0.6});
        for (let i = 0; i < 16; i++) hiss(at + 0.12 + Math.random() * 0.6, {dur: 0.02, gain: 0.12, type: 'highpass', freq: 3500});
      }
    },
    hearts() {
      for (const [i, at] of BEATS.entries()) tone(at, {freq: i % 2 ? 62 : 74, to: 40, dur: 0.22, gain: i % 2 ? 0.45 : 0.7});
    },
    balloons() {
      for (let i = 0; i < 5; i++) tone(i * 0.7, {freq: 320 + i * 40, to: 640 + i * 60, dur: 0.2, gain: 0.2});
    },
  };

  // What a stop has to end: timers still waiting, voice clips still
  // playing, and the apps' own sound that was turned down. `stops` counts
  // the stops, so a message that was waiting its turn knows not to start.
  let stops = 0;
  const waits = new Set(), voices = new Set(), ducked = new Set();
  function later(fn, ms) {
    const id = setTimeout(() => { waits.delete(id); fn(); }, ms);
    waits.add(id);
    return id;
  }

  // The voice. One at a time: a second message waits for the first to end.
  let talking = Promise.resolve();
  async function decode(clip) {
    let bytes;
    if (clip.b64) {
      const raw = atob(clip.b64);
      bytes = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
      bytes = bytes.buffer;
    } else {
      const token = document.body?.dataset?.token || '';
      const r = await fetch(clip.url, {cache: 'no-store', credentials: 'same-origin',
        headers: token && !token.startsWith('__') ? {Authorization: 'Bearer ' + token} : {}});
      if (!r.ok) throw new Error('the clip did not load');
      bytes = await r.arrayBuffer();
    }
    // The callback form: older WebKit has no promise here.
    return new Promise((ok, bad) => ac.decodeAudioData(bytes, ok, () => bad(new Error('the clip did not decode'))));
  }
  // Plays the clip `at` seconds from now in the chosen voice. Returns how
  // long it sounds for, and a meter the card reads for its bars.
  function speak(buffer, voice, at) {
    const t0 = ac.currentTime + at, src = ac.createBufferSource(), level = ac.createAnalyser();
    src.buffer = buffer;
    const rate = voice === 'chipmunk' ? 1.5 : voice === 'giant' ? 0.72 : 1;
    src.playbackRate.value = rate;
    let length = buffer.duration / rate, out = src;
    // A phone held at arm's length records quietly.
    const lift = ac.createGain();
    lift.gain.value = 1.8;
    if (voice === 'robot') {
      // The voice times a 55 Hz wave, and a very short repeat for the tin.
      const ring = ac.createGain(), wave = ac.createOscillator(), tin = ac.createDelay(), back = ac.createGain();
      ring.gain.value = 0; wave.frequency.value = 55; wave.connect(ring.gain);
      wave.start(t0); wave.stop(t0 + length + 0.5);
      tin.delayTime.value = 0.011; back.gain.value = 0.55;
      src.connect(ring); ring.connect(tin); tin.connect(back); back.connect(tin);
      const mix = ac.createGain();
      ring.connect(mix); tin.connect(mix);
      out = mix;
    } else if (voice === 'echo') {
      const rep = ac.createDelay(1), back = ac.createGain(), wet = ac.createGain(), mix = ac.createGain();
      rep.delayTime.value = 0.3; back.gain.value = 0.52; wet.gain.value = 0.7;
      src.connect(mix); src.connect(rep); rep.connect(back); back.connect(rep); rep.connect(wet); wet.connect(mix);
      out = mix; length += 1.6;
    }
    out.connect(lift); lift.connect(level); level.connect(master);
    level.fftSize = 256;
    src.start(t0);
    const data = new Uint8Array(level.fftSize);
    const read = () => { level.getByteTimeDomainData(data); let m = 0; for (const v of data) m = Math.max(m, Math.abs(v - 128)); return m / 128; };
    // The clip's own end, not a timer: a browser slows the timers of a page
    // that sits behind an app, and never the sound.
    const ended = new Promise(done => { src.onended = () => { voices.delete(src); done(); }; });
    voices.add(src);
    return {length, read, ended};
  }
  // The echo's voice, where the room has none of its own: the browser says
  // the word once per take, each at another pitch. With no speech in this
  // browser, a note per take at least keeps the beat.
  function sayTakes(word, takes) {
    const synth = window.speechSynthesis;
    for (let i = 0; i < takes; i++) {
      const semis = ECHO_STEPS[i % ECHO_STEPS.length];
      if (ac) tone(i * ECHO_BEAT, {freq: 330 * Math.pow(2, semis / 12), dur: 0.22, gain: synth && word ? 0.05 : 0.2, type: 'triangle'});
      if (!synth || !word) continue;
      later(() => {
        try {
          const u = new SpeechSynthesisUtterance(word);
          u.pitch = clamp(Math.pow(2, semis / 12), 0.3, 2); u.rate = 1.15; u.volume = 1;
          synth.speak(u);
        } catch { /* no voice: the notes carry it */ }
      }, i * ECHO_BEAT * 1000);
    }
  }
  // In an app's page: turn the app's own sound down while the message
  // plays, and put it back after.
  function duck(seconds) {
    const held = [];
    for (const m of document.querySelectorAll('video, audio')) {
      if (m.muted || m.paused) continue;
      held.push([m, m.volume]);
      try { m.volume = m.volume * 0.25; } catch { /* the site holds it */ }
    }
    if (!held.length) return;
    const back = () => { ducked.delete(back); for (const [m, v] of held) try { m.volume = v; } catch { /* gone */ } };
    ducked.add(back);
    later(back, seconds * 1000);
  }

  // -------------------------------------------------------------- picture
  // One canvas over everything, drawn in a space 1920 wide whatever the
  // screen is. It is in the page only while something is playing.
  let canvas = null, g = null, raf = 0, layers = [], W = 1920, H = 1080, lastNow = 0;
  function surface() {
    const parent = document.fullscreenElement || document.webkitFullscreenElement || document.body || document.documentElement;
    if (!canvas) {
      canvas = document.createElement('canvas');
      canvas.setAttribute('aria-hidden', 'true');
      canvas.id = '__jarvis_fx';
      const s = canvas.style;
      s.position = 'fixed'; s.left = '0'; s.top = '0'; s.width = '100vw'; s.height = '100vh';
      s.margin = '0'; s.border = '0'; s.background = 'transparent';
      s.pointerEvents = 'none'; s.zIndex = '2147483647';
      g = canvas.getContext('2d');
    }
    if (canvas.parentNode !== parent) parent.appendChild(canvas);
    const w = Math.max(1, innerWidth), h = Math.max(1, innerHeight);
    // Never more than 1920 across in real pixels: a 4K canvas costs four
    // times as much for a picture nobody can tell apart from across a room.
    const bw = Math.round(Math.min(1920, w * (window.devicePixelRatio || 1))), bh = Math.round(bw * h / w);
    if (canvas.width !== bw || canvas.height !== bh) { canvas.width = bw; canvas.height = bh; }
    H = 1920 * h / w;
    g.setTransform(bw / W, 0, 0, bw / W, 0, 0);
  }
  function frame(now) {
    raf = 0;
    surface();
    g.clearRect(0, 0, W, H);
    const dt = clamp((now - lastNow) / 1000, 0, 0.05);
    lastNow = now;
    layers = layers.filter(L => {
      const t = (now - L.t0) / 1000;
      if (t >= L.life) return false;
      if (t < 0) return true;
      g.save();
      try { L.draw(g, t, dt); } finally { g.restore(); }
      return true;
    });
    if (layers.length) raf = requestAnimationFrame(frame);
    else { canvas.remove(); }
  }
  // A page the browser counts as hidden gets no frames, so nothing above
  // would ever take the canvas away. A timer does, when the effect is over.
  function sweep() {
    const now = performance.now();
    layers = layers.filter(L => (now - L.t0) / 1000 < L.life);
    if (!layers.length && canvas) { g.clearRect(0, 0, W, H); canvas.remove(); }
  }
  function add(life, draw) {
    layers.push({t0: performance.now(), life, draw});
    lastNow = performance.now();
    surface();
    if (!raf) raf = requestAnimationFrame(frame);
    setTimeout(sweep, life * 1000 + 250);
  }
  // The whole picture fades in at the start and out at the end.
  const fade = (t, life, inS = 0.3, outS = 0.6) => Math.min(clamp(t / inS), clamp((life - t) / outS));
  function scrim(c, t, life, strength) {
    c.fillStyle = `rgba(0,0,0,${(strength * fade(t, life, 0.35, 0.7)).toFixed(3)})`;
    c.fillRect(0, 0, W, H);
  }
  function round(c, x, y, w, h, r) {
    c.beginPath();
    c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
    c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
  }

  const BURSTS = {
    confetti(spec) {
      const rand = rng(spec.id), bits = [];
      for (let i = 0; i < 260; i++) {
        const left = i % 2 === 0, a = (left ? -62 : -118) * Math.PI / 180 + (rand() - 0.5) * 0.7, v = 900 + rand() * 1300;
        bits.push({x: left ? -20 : W + 20, y: H + 10, vx: Math.cos(a) * v, vy: Math.sin(a) * v, w: 10 + rand() * 14, h: 6 + rand() * 10,
          rot: rand() * 6.28, vr: (rand() - 0.5) * 14, flip: rand() * 6.28, colour: LOUD[i % LOUD.length], wait: rand() * 0.35});
      }
      const life = 4.6;
      add(life, (c, t, dt) => {
        c.globalAlpha = fade(t, life, 0.01, 0.9);
        for (const b of bits) {
          if (t < b.wait) continue;
          b.vy += 1500 * dt; b.vx *= 1 - 1.1 * dt; b.vy *= 1 - 0.9 * dt;
          b.x += b.vx * dt; b.y += b.vy * dt; b.rot += b.vr * dt; b.flip += 9 * dt;
          c.save();
          c.translate(b.x, b.y); c.rotate(b.rot); c.scale(1, Math.cos(b.flip));
          c.fillStyle = b.colour;
          c.fillRect(-b.w / 2, -b.h / 2, b.w, b.h);
          c.restore();
        }
      });
    },
    fireworks(spec) {
      const rand = rng(spec.id), life = 5.2;
      const rockets = ROCKETS.map((at, i) => ({at, x: W * (0.18 + 0.64 * rand()), y: H * (0.2 + 0.24 * rand()),
        colour: LOUD[(i * 2) % LOUD.length], sparks: null}));
      add(life, (c, t, dt) => {
        scrim(c, t, life, 0.5);
        c.globalCompositeOperation = 'lighter';
        c.lineCap = 'round';
        for (const r of rockets) {
          const rise = (t - (r.at - 0.7)) / 0.7;
          if (rise > 0 && rise < 1) {
            const y = H - (H - r.y) * easeOut(rise);
            c.strokeStyle = 'rgba(255,240,200,.9)'; c.lineWidth = 4;
            c.beginPath(); c.moveTo(r.x, y + 46); c.lineTo(r.x, y); c.stroke();
          }
          if (t < r.at) continue;
          if (!r.sparks) {
            r.sparks = [];
            for (let i = 0; i < 170; i++) {
              const a = rand() * 6.283, v = 220 + Math.sqrt(rand()) * 640;
              r.sparks.push({x: r.x, y: r.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 1.2 + rand() * 0.8, white: rand() < 0.2});
            }
          }
          const age = t - r.at;
          if (age < 0.16) { c.fillStyle = `rgba(255,255,255,${(0.16 * (1 - age / 0.16)).toFixed(3)})`; c.fillRect(0, 0, W, H); }
          if (age < 0.7) {
            // The burst lights the sky round it for a moment.
            const glow = c.createRadialGradient(r.x, r.y, 0, r.x, r.y, 420);
            glow.addColorStop(0, r.colour); glow.addColorStop(1, 'rgba(0,0,0,0)');
            c.globalAlpha = 0.5 * (1 - age / 0.7); c.fillStyle = glow; c.fillRect(r.x - 420, r.y - 420, 840, 840);
          }
          for (const s of r.sparks) {
            if (age > s.life) continue;
            const px = s.x, py = s.y;
            s.vx *= 1 - 1.7 * dt; s.vy = s.vy * (1 - 1.7 * dt) + 230 * dt;
            s.x += s.vx * dt; s.y += s.vy * dt;
            c.globalAlpha = clamp(1 - age / s.life);
            c.strokeStyle = s.white ? '#ffffff' : r.colour; c.lineWidth = 6;
            c.beginPath(); c.moveTo(px - s.vx * 0.06, py - s.vy * 0.06); c.lineTo(s.x, s.y); c.stroke();
          }
          c.globalAlpha = 1;
        }
      });
    },
    hearts(spec) {
      const rand = rng(spec.id), life = 4.4, hearts = [];
      for (let i = 0; i < 38; i++) hearts.push({x: W * rand(), size: 46 + rand() * 120, speed: 230 + rand() * 230,
        sway: 24 + rand() * 60, phase: rand() * 6.28, wait: rand() * 1.7, tint: rand()});
      add(life, (c, t) => {
        let beat = 0;
        for (const b of BEATS) if (t >= b) beat = Math.max(beat, 1 - (t - b) / 0.3);
        c.globalAlpha = fade(t, life, 0.2, 0.8);
        for (const h of hearts) {
          const age = t - h.wait;
          if (age < 0) continue;
          const s = h.size * (1 + 0.16 * clamp(beat)), x = h.x + Math.sin(h.phase + age * 2.2) * h.sway, y = H + h.size - age * h.speed;
          c.fillStyle = h.tint < 0.5 ? '#ff2d55' : h.tint < 0.8 ? '#ff5c8a' : '#ff9fb8';
          c.beginPath();
          c.moveTo(x, y + s * 0.45);
          c.bezierCurveTo(x - s * 0.95, y - s * 0.1, x - s * 0.5, y - s * 0.78, x, y - s * 0.26);
          c.bezierCurveTo(x + s * 0.5, y - s * 0.78, x + s * 0.95, y - s * 0.1, x, y + s * 0.45);
          c.fill();
        }
      });
    },
    balloons(spec) {
      const rand = rng(spec.id), life = 5.6, all = [];
      for (let i = 0; i < 18; i++) all.push({x: W * (0.04 + 0.92 * rand()), r: 62 + rand() * 46, speed: 250 + rand() * 150,
        sway: 18 + rand() * 40, phase: rand() * 6.28, wait: rand() * 1.9, colour: BALLOONS[i % BALLOONS.length]});
      add(life, (c, t) => {
        c.globalAlpha = fade(t, life, 0.2, 0.8);
        for (const b of all) {
          const age = t - b.wait;
          if (age < 0) continue;
          const x = b.x + Math.sin(b.phase + age * 1.6) * b.sway, y = H + b.r * 1.4 - age * b.speed, ry = b.r * 1.2;
          c.strokeStyle = 'rgba(255,255,255,.55)'; c.lineWidth = 2.5;
          c.beginPath(); c.moveTo(x, y + ry + 10);
          c.quadraticCurveTo(x + Math.sin(age * 3 + b.phase) * 22, y + ry + 90, x, y + ry + 170); c.stroke();
          c.fillStyle = b.colour;
          c.beginPath(); c.ellipse(x, y, b.r, ry, 0, 0, 6.283); c.fill();
          c.beginPath(); c.moveTo(x - 9, y + ry + 12); c.lineTo(x + 9, y + ry + 12); c.lineTo(x, y + ry - 4); c.closePath(); c.fill();
          c.fillStyle = 'rgba(255,255,255,.34)';
          c.beginPath(); c.ellipse(x - b.r * 0.36, y - ry * 0.42, b.r * 0.2, ry * 0.3, -0.5, 0, 6.283); c.fill();
        }
      });
    },
  };

  function drawEcho(spec) {
    const rand = rng(spec.id), life = clamp(Number(spec.hold) || 6, 2, 30);
    const text = [spec.word, spec.emoji].filter(Boolean).join(' ');
    const count = clamp(Number(spec.count) || 40, 8, 80), copies = [];
    for (let i = 0; i < count; i++) copies.push({x: W * (0.04 + 0.92 * rand()), y: H * (0.06 + 0.88 * rand()),
      size: 30 + Math.pow(rand(), 1.6) * 150, rot: (rand() - 0.5) * 0.7, at: (i / count) * 2, alpha: 0.55 + rand() * 0.45});
    add(life, (c, t) => {
      scrim(c, t, life, 0.42);
      const beat = 1 - clamp(((t % ECHO_BEAT) / ECHO_BEAT) * 2.4);
      c.textAlign = 'center'; c.textBaseline = 'middle';
      c.shadowColor = 'rgba(0,0,0,.55)'; c.shadowBlur = 14;
      const out = fade(t, life, 0.01, 0.6);
      for (const k of copies) {
        const age = t - k.at;
        if (age < 0) continue;
        const pop = easeBack(age / 0.35) * (1 + 0.07 * beat);
        c.save();
        c.translate(k.x, k.y); c.rotate(k.rot); c.scale(pop, pop);
        c.globalAlpha = k.alpha * out;
        c.font = `700 ${Math.round(k.size)}px ${FONT}`;
        c.fillStyle = '#ffffff';
        c.fillText(text, 0, 0);
        c.restore();
      }
    });
    return life;
  }

  function drawMessage(spec) {
    const text = String(spec.text || ''), words = text.split(' ');
    const life = clamp(3.2 + words.length * 0.4, 4.5, 11);
    let lines = [text], size = 150;
    add(life, (c, t) => {
      scrim(c, t, life, 0.62);
      if (lines.fitted !== W) {
        // The largest letters that fit in three lines.
        for (size = 150; size >= 54; size -= 8) {
          c.font = `700 ${size}px ${FONT}`;
          lines = []; let line = '';
          for (const w of words) {
            const next = line ? line + ' ' + w : w;
            if (line && c.measureText(next).width > W * 0.8) { lines.push(line); line = w; } else line = next;
          }
          lines.push(line);
          if (lines.length <= 3 && lines.every(l => c.measureText(l).width <= W * 0.84)) break;
        }
        lines.fitted = W;
      }
      const a = fade(t, life, 0.35, 0.6), rise = (1 - easeOut(t / 0.5)) * 30;
      c.globalAlpha = a;
      c.textAlign = 'center'; c.textBaseline = 'middle';
      const gap = size * 1.14, top = H / 2 - (lines.length - 1) * gap / 2 + rise;
      c.font = `600 30px ${FONT}`; c.fillStyle = ACCENT;
      c.fillText('M E S S A G E', W / 2, top - size * 0.86);
      c.font = `700 ${size}px ${FONT}`; c.fillStyle = '#ffffff';
      c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 24;
      lines.forEach((l, i) => c.fillText(l, W / 2, top + i * gap));
    });
    return life;
  }

  // Jarvis's answer to the phone's Ask button: a card at the bottom, what he
  // said in small letters and the answer under it, up long enough to read.
  // No sound: he holds the phone that asked, and the TV may be playing. One
  // card only: a new answer takes the place of the one that is up.
  let ans = null;
  function drawAnswer(spec) {
    const heard = String(spec.heard || ''), text = String(spec.text || '');
    const words = text.split(' ').length;
    const life = clamp(5 + words * 0.32, 8, 24);
    if (ans && layers.includes(ans.layer)) {
      // The old card goes in a quarter second, under the new one.
      const age = (performance.now() - ans.layer.t0) / 1000;
      ans.layer.life = Math.min(ans.layer.life, age + 0.25);
    }
    const me = {lines: null, size: 46, fitted: 0};
    ans = me;
    const w = 1320, padX = 64, padY = 44;
    add(life, (c, t) => {
      const L = me.layer, x = (W - w) / 2;
      if (me.fitted !== W) {
        // The largest letters that fit in five lines.
        for (me.size = 46; me.size >= 32; me.size -= 2) {
          c.font = `500 ${me.size}px ${FONT}`;
          me.lines = []; let line = '';
          for (const word of text.split(' ')) {
            const next = line ? line + ' ' + word : word;
            if (line && c.measureText(next).width > w - padX * 2) { me.lines.push(line); line = word; } else line = next;
          }
          me.lines.push(line);
          if (me.lines.length <= 5) break;
        }
        if (me.lines.length > 5) me.lines = [...me.lines.slice(0, 4), me.lines[4] + '…'];
        me.fitted = W;
      }
      const gap = me.size * 1.3, top = heard ? 46 : 0;
      const h = padY * 2 + top + gap * (me.lines.length - 1) + me.size;
      const up = easeOut(t / 0.45) * clamp((L.life - t) / 0.4), y = H - (h + 72) * up + 24 * (1 - up);
      c.globalAlpha = clamp(up * 1.4);
      c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 40; c.shadowOffsetY = 12;
      c.fillStyle = 'rgba(16,18,24,.94)';
      round(c, x, y, w, h, 40); c.fill();
      c.shadowColor = 'transparent';
      c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2;
      round(c, x, y, w, h, 40); c.stroke();
      c.textAlign = 'left'; c.textBaseline = 'top';
      if (heard) {
        c.font = `500 30px ${FONT}`;
        let said = '“' + heard + '”';
        while (said.length > 4 && c.measureText(said).width > w - padX * 2) said = said.slice(0, -3) + '…';
        c.fillStyle = 'rgba(255,255,255,.55)';
        c.fillText(said, x + padX, y + padY);
      }
      c.font = `500 ${me.size}px ${FONT}`; c.fillStyle = '#ffffff';
      me.lines.forEach((l, i) => c.fillText(l, x + padX, y + padY + top + i * gap));
    });
    me.layer = layers[layers.length - 1];
    return life;
  }

  // The volume bar: a small pill at the top right with the level the TV
  // read back, so a press on the phone shows on the screen it changed.
  // One bar only: a new level moves the bar that is up and keeps it up,
  // so a slider dragged across the phone never stacks bars.
  const VOLUME_LIFE = 2.4;
  let vol = null;
  function drawVolume(spec) {
    const level = clamp(Math.round(Number(spec.level) || 0), 0, 100), muted = Boolean(spec.muted);
    const now = performance.now();
    if (vol && layers.includes(vol.layer)) {
      vol.from = vol.shown; vol.to = level; vol.muted = muted; vol.at = now;
      // Keep the fade-in finished: the bar stays where it is, only longer.
      const age = (now - vol.layer.t0) / 1000;
      vol.layer.life = age + VOLUME_LIFE;
      setTimeout(sweep, VOLUME_LIFE * 1000 + 250);
      return;
    }
    vol = {from: level, to: level, shown: level, muted, at: now};
    const me = vol;
    add(VOLUME_LIFE, (c, t) => {
      const L = me.layer;
      const a = Math.min(clamp(t / 0.18), clamp((L.life - t) / 0.45));
      me.shown = me.from + (me.to - me.from) * easeOut((performance.now() - me.at) / 220);
      const w = 420, h = 76, x = W - w - 64, y = 56 - (1 - easeOut(t / 0.3)) * 16;
      c.globalAlpha = a;
      c.shadowColor = 'rgba(0,0,0,.35)'; c.shadowBlur = 30;
      round(c, x, y, w, h, h / 2); c.fillStyle = 'rgba(18,18,22,.82)'; c.fill();
      c.shadowBlur = 0;
      // A speaker: a box and a cone, then waves for how loud it is.
      const sx = x + 34, sy = y + h / 2;
      c.fillStyle = '#ffffff';
      c.beginPath(); c.moveTo(sx, sy - 7); c.lineTo(sx + 8, sy - 7); c.lineTo(sx + 19, sy - 16);
      c.lineTo(sx + 19, sy + 16); c.lineTo(sx + 8, sy + 7); c.lineTo(sx, sy + 7); c.closePath(); c.fill();
      c.strokeStyle = '#ffffff'; c.lineWidth = 3.5; c.lineCap = 'round';
      if (me.muted || me.to === 0) {
        c.beginPath(); c.moveTo(sx + 27, sy - 8); c.lineTo(sx + 41, sy + 8);
        c.moveTo(sx + 41, sy - 8); c.lineTo(sx + 27, sy + 8); c.stroke();
      } else {
        const waves = me.to > 66 ? 3 : me.to > 33 ? 2 : 1;
        for (let i = 0; i < waves; i++) { c.beginPath(); c.arc(sx + 19, sy, 9 + i * 8, -0.8, 0.8); c.stroke(); }
      }
      // The track and how much of it is filled.
      const tx = x + 92, tw = w - 92 - 92, ty = sy - 5;
      round(c, tx, ty, tw, 10, 5); c.fillStyle = 'rgba(255,255,255,.22)'; c.fill();
      const fill = me.muted ? 0 : tw * clamp(me.shown / 100);
      if (fill > 1) { round(c, tx, ty, Math.max(10, fill), 10, 5); c.fillStyle = '#ffffff'; c.fill(); }
      c.font = `600 34px ${FONT}`; c.textAlign = 'right'; c.textBaseline = 'middle';
      c.fillStyle = '#ffffff';
      c.fillText(me.muted ? 'Off' : String(Math.round(me.shown)), x + w - 30, sy + 1);
    });
    me.layer = layers[layers.length - 1];
  }

  // The intercom's card: a pill at the bottom, the voice as bars that fill
  // from the left as it plays and jump with how loud it is right now.
  function drawIntercom(spec, length, meter) {
    const life = VOICE_AT + length + 0.9;
    const peaks = Array.isArray(spec.peaks) && spec.peaks.length ? spec.peaks.slice(0, 64) : new Array(48).fill(0.4);
    const w = 980, h = 164, x = (W - w) / 2;
    let loud = 0;
    add(life, (c, t) => {
      const up = easeOut(t / 0.45) * clamp((life - t) / 0.4), y = H - (h + 96) * up + 20 * (1 - up);
      c.globalAlpha = clamp(up * 1.4);
      // A soft glow from the bottom edge on each note of the chime.
      for (const at of CHIME) {
        const age = t - at;
        if (age < 0 || age > 0.9) continue;
        const glow = c.createLinearGradient(0, H, 0, H - 380);
        glow.addColorStop(0, `rgba(111,157,255,${(0.34 * (1 - age / 0.9)).toFixed(3)})`); glow.addColorStop(1, 'rgba(111,157,255,0)');
        c.fillStyle = glow; c.fillRect(0, H - 380, W, 380);
      }
      c.shadowColor = 'rgba(0,0,0,.5)'; c.shadowBlur = 40; c.shadowOffsetY = 12;
      c.fillStyle = 'rgba(16,18,24,.94)';
      round(c, x, y, w, h, h / 2); c.fill();
      c.shadowColor = 'transparent';
      c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2;
      round(c, x, y, w, h, h / 2); c.stroke();
      // The round badge breathes with the voice.
      const now = meter && t > VOICE_AT ? meter() : 0;
      loud += (now - loud) * 0.35;
      const cx = x + h / 2, cy = y + h / 2;
      c.fillStyle = ACCENT;
      c.beginPath(); c.arc(cx, cy, 46 + loud * 16, 0, 6.283); c.fill();
      c.strokeStyle = '#ffffff'; c.lineWidth = 6; c.lineCap = 'round';
      for (const [i, r] of [14, 26].entries()) {
        c.globalAlpha = clamp(up * 1.4) * (i ? 0.65 : 1);
        c.beginPath(); c.arc(cx - 12, cy, r, -0.9, 0.9); c.stroke();
      }
      c.globalAlpha = clamp(up * 1.4);
      c.fillStyle = '#ffffff'; c.beginPath(); c.arc(cx - 12, cy, 6, 0, 6.283); c.fill();
      c.textAlign = 'left'; c.textBaseline = 'middle';
      c.font = `600 40px ${FONT}`; c.fillStyle = '#ffffff';
      const label = VOICES[spec.voice] || VOICES.normal;
      c.fillText(label, x + h + 6, cy);
      // The bars.
      const bx = x + h + 22 + c.measureText(label).width + 26, bw = x + w - 60 - bx, n = peaks.length, step = bw / n;
      const done = clamp((t - VOICE_AT) / Math.max(0.1, length));
      for (let i = 0; i < n; i++) {
        const played = i / n < done, here = Math.abs(i / n - done) < 0.04;
        const tall = 10 + clamp(Number(peaks[i]) || 0) * 74 * (here ? 1 + loud * 0.6 : 1);
        c.fillStyle = played ? '#ffffff' : 'rgba(255,255,255,.3)';
        round(c, bx + i * step, cy - tall / 2, Math.max(3, step * 0.56), tall, Math.min(4, step * 0.28)); c.fill();
      }
    });
    return life;
  }

  // ---------------------------------------------------------------- doing
  const seen = [];
  // The sender says when not to draw (an app covers this page). A page the
  // browser counts as hidden still gets its canvas: it draws no frame until
  // it shows again, and the first frame after that clears whatever is over.
  const drawing = spec => spec.draw !== false;
  // Starts one spec. Returns a promise that settles once it is under way.
  async function start(spec) {
    if (!spec || typeof spec !== 'object') return {ok: false, why: 'no effect was sent'};
    if (spec.id) {
      if (seen.includes(spec.id)) return {ok: true, again: true, audio: audioState()};
      seen.push(spec.id); if (seen.length > 24) seen.shift();
    }
    const sound = !spec.quiet && Boolean(audio());
    if (sound && ac.state !== 'running') await awake();
    const draw = drawing(spec);
    const kind = spec.kind;
    if (kind === 'intercom') {
      if (spec.quiet) {
        // The app's page: the card only, and the app's own sound turned down.
        const length = (Number(spec.seconds) || 3) / (spec.voice === 'chipmunk' ? 1.5 : spec.voice === 'giant' ? 0.72 : 1) + (spec.voice === 'echo' ? 1.6 : 0);
        duck(VOICE_AT + length + 0.6);
        if (draw) drawIntercom(spec, length, null);
        return {ok: true, audio: 'quiet'};
      }
      if (!sound || !spec.clip) return {ok: false, why: sound ? 'no clip came with the message' : 'this TV page has no sound'};
      let buffer;
      const asked = stops;
      try { buffer = await decode(spec.clip); } catch (e) { return {ok: false, why: e.message || 'the clip did not load'}; }
      if (asked !== stops) return {ok: false, why: 'stopped'};
      // After the last message, never over it.
      const mine = talking.then(() => {
        if (asked !== stops) return;       // stopped while it waited its turn
        chime();
        const {length, read, ended} = speak(buffer, spec.voice, VOICE_AT);
        if (drawing(spec)) drawIntercom(spec, length, read);
        return ended;
      });
      const waited = talking;
      talking = mine.catch(() => {});
      await Promise.race([waited, new Promise(r => setTimeout(r, 1500))]);
      return {ok: true, audio: audioState()};
    }
    if (kind === 'message') {
      if (spec.quiet) duck(2); else if (sound) chime();
      if (draw) drawMessage(spec);
      return {ok: true, audio: spec.quiet ? 'quiet' : audioState()};
    }
    if (kind === 'echo') {
      const life = draw ? drawEcho(spec) : 0;
      if (spec.quiet) duck(life || 5);
      if (spec.speak) sayTakes(spec.word || '', Number(spec.takes) || ECHO_STEPS.length);
      return {ok: true, audio: spec.quiet ? 'quiet' : audioState()};
    }
    if (kind === 'burst' && BURSTS[spec.name]) {
      if (sound) SOUNDS[spec.name]();
      if (draw) BURSTS[spec.name](spec);
      return {ok: true, audio: spec.quiet ? 'quiet' : audioState()};
    }
    if (kind === 'sound' && SOUNDS[spec.name]) {
      if (!sound && !spec.quiet) return {ok: false, why: 'this TV page has no sound'};
      if (sound) SOUNDS[spec.name]();
      return {ok: true, audio: spec.quiet ? 'quiet' : audioState()};
    }
    if (kind === 'volume') {
      if (draw) drawVolume(spec);
      return {ok: true, audio: 'quiet'};
    }
    if (kind === 'answer') {
      if (!spec.text) return {ok: false, why: 'no answer came with it'};
      if (draw) drawAnswer(spec);
      return {ok: true, audio: 'quiet'};
    }
    return {ok: false, why: 'this TV page does not know that effect'};
  }

  window.jarvisFx = {
    v: V,
    start(spec) {
      // Never an answer later than three seconds: the room is waiting on it.
      return Promise.race([start(spec).catch(e => ({ok: false, why: String(e && e.message || e).slice(0, 120)})),
        new Promise(r => setTimeout(() => r({ok: false, why: 'the effect did not start in time'}), 3000))]);
    },
    run(spec) { start(spec).catch(() => {}); return {ok: true}; },
    // Everything ends now. The picture goes, every sound is cut (also the
    // notes that had not played yet), the voice stops, and an app's own
    // sound goes back to where it was.
    stop() {
      const had = {layers: layers.length, voices: voices.size};
      stops++;
      for (const id of waits) clearTimeout(id);
      waits.clear();
      for (const back of [...ducked]) back();
      for (const src of [...voices]) { try { src.onended = null; src.stop(); } catch { /* not started */ } }
      voices.clear();
      talking = Promise.resolve();
      try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch { /* no voice here */ }
      if (ac && master) { try { master.disconnect(); } catch { /* already cut */ } newMaster(); }
      layers = []; vol = null;
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
      if (canvas) { g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height); canvas.remove(); }
      return {ok: true, ...had};
    },
    status() { return {v: V, audio: audioState(), layers: layers.length, voices: voices.size}; },
  };
})();
