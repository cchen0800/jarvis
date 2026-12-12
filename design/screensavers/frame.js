/*
  The shared frame every screensaver theme loads. It builds the parts that
  stay the same on the TV: a 1920x1080 stage scaled to fit the window, the
  clock at the top left and the row of small cards at the bottom, filled
  with sample data. A theme draws the backdrop and restyles these parts.

  A theme page loads frame.css, then this file, then its own script:
    <script src="frame.js" data-id="07-liquid-chrome" data-name="Liquid chrome"></script>

  data-for-you="left,bottom" says where the TV's one panel ("For you", a
  few lines Jarvis says unasked, 460 wide and up to 330 tall) may stand over
  this theme: right or left, then top, mid or bottom. Name the place where
  the picture is calm and nothing of the theme is covered. Two places, with
  a space between, are tried in that order. The TV still steps aside from
  any of the theme's words it can read (it cannot read a canvas).
  data-for-you="own" says the theme writes For you itself, flat on the
  picture like its other words: the TV keeps its panel away and sends the
  lines in Frame.data.forYou. Every theme from 2026-10-27 does this (Chris:
  "I don't want any boxes").

  What a theme gets:
    Frame.stage        the 1920x1080 element; put the scene in #scene
    Frame.loop(fn)     calls fn(t, dt) in seconds, at most 60 times a second,
                       paused while the page is hidden; ?still=8 runs until
                       t=8 seconds, then freezes (for screenshots)
    Frame.fps          set to 30 to halve the cost of a heavy scene
    Frame.gl(canvas, fragmentSource)   a full-screen WebGL shader with
                       uniforms u_time, u_res; returns {draw(t), gl, prog}.
                       It draws at the screen's own pixels, whatever size
                       the theme gave the canvas: a TV is 3840 wide, and a
                       picture drawn at 960 and stretched four times looked
                       pixelated (Chris, 2026-10-15). It draws its first
                       second at the theme's size, to learn the screen's
                       pace; a TV whose graphics cannot keep that pace gets
                       a smaller picture within a second or two, and keeps
                       that size for the theme.
                       {sharp: false} keeps the canvas at the theme's size.
                       s.texture(name, canvas) hands the shader a picture
                       as `uniform sampler2D name`, its top row at the top
                       of the screen; call it again when the picture
                       changes. s.set(name, x) sets a `uniform float`.
                       lettering.js paints the clock into one this way.
    Frame.pixels(w, h, el)   how many screen pixels one unit of a picture
                       w by h units is, drawn over el (the whole stage when
                       left out): 2 for a 1920 wide picture on a 4K TV, 4
                       for a 960 one. A 2D theme sizes its canvas by it and
                       draws in its own units:
                         const k = Frame.pixels(W, H, c);
                         c.width = W * k; c.height = H * k;
                         ctx.setTransform(k, 0, 0, k, 0, 0);
                       (again after anything that resets the transform). A
                       three.js theme passes it to renderer.setPixelRatio.
                       Never below 1, never above 4, never more than 4K.
    Frame.data         the weather, music, lights, headline and forYou
                       (up to three {kind, title, body}): sample
                       data alone, the room's real data on a TV.
                       headlines is the story on show and the three after
                       it, [{source, ago, title}], for a theme that lists
                       the news (Chris, 2026-10-31: "more stuff, like news")
    Frame.onData(fn)   runs fn(data, changed) when any of it changes;
                       `changed` is a Set of the parts that did ('headline',
                       'headlines', 'weather', 'music', 'lights', 'forYou', 'home'). It runs once
                       at once, with every part in `changed`, so a theme
                       builds and updates through the same code. A living
                       theme does its news animation here: the old story
                       leaves and the new one arrives inside the scene.
    Frame.sky(w)       {kind, night, wind} from a weather reading: kind is
                       one of clear, cloud, rain, snow, fog, storm
    Frame.days(n)      the next n days (four when n is left out, and never
                       more than six): [{name: 'Tue', high: 72, low: 58, sky: 'Clear',
                       kind: 'clear', rain: 0}], whole numbers, rain in
                       percent. [] when the forecast has not come. A theme
                       shows these days in its own weather, in its own type:
                       there is no forecast panel over a theme (Chris,
                       2026-10-12). The frame's own small card (the first
                       fifty themes) does not show them. It changes with
                       'weather' in onData.
    Frame.daysLine(o)  the same days as one line of text, for a theme whose
                       weather is a line: "Tue 72° · Wed 70° · Thu 66°".
                       o = {n, sep, low} (low: true adds each low, "72/58°")
    Frame.hours(n)     the next n hours (twelve at most), from the one we
                       are in: [{name: 'Now', hour: 16, temp: 68, sky: 'Clear',
                       kind: 'clear', night: false, rain: 0}], then '5 PM' and
                       on. [] when the hours have not come.
    Frame.dayIcon(kind, night)  a small line drawing of a sky as an SVG node,
                       24 units square, in the text's colour (class fr-ic);
                       a clear sky at night is a moon
    Frame.home         true while the theme runs under the TV's home screen
                       (the clock and cards are hidden then; the scene goes
                       on, and the news still arrives inside it)
    Frame.onMinute(fn) runs when the clock changes
    Frame.remote(fn)   the theme answers the TV remote: fn(name) gets up, down,
                       left, right, enter, back or escape. Frame.take(mode)
                       says which keys it wants: 'up' (Up alone, the rest
                       stay the screensaver's), 'all', or '' (none). Opened
                       alone in a browser, the keyboard does the same.
    Frame.nextStory()  asks the TV to turn to the next story
    Frame.face(clock, text)  names the type of a clock drawn on a canvas, so
                       the TV's home screen can wear it: {family, weight,
                       style}; the frame finds an HTML clock by itself
    Frame.onRun(fn)    runs fn(true or false) when the theme starts or stops
                       being shown (an app covers the home screen, the page
                       is hidden), so a theme can pause a video with the loop
  A theme drawn with Frame.gl also lends its picture to the strip behind the
  TV. The screensaver posts {edge: [{name, points}]} (each piece of a strip
  as [u, v], the screen 0..1 across and down, a strip just outside it), and
  after each frame the shader is drawn once more, into a small square at the
  edge nearest each piece only, off the screen. Its average goes back as
  {edge: {name: "rrggbb..."}}. {edge: null} stops it. Frame.edgeMode =
  'centre' or 'glow' changes where a piece looks (see edge() below), and
  Frame.edgeTop = 0.32 sends the top run that far down the picture.
  Opened on its own (not on a TV) the frame turns the sample headlines over
  every 15 seconds, so the news animation can be watched (a shot at
  ?still=16 or 17 catches it). ?quiet stops that.
  Errors show in red on the page, so a broken theme is obvious.

  The heartbeat. Chris, 2026-11-03: "sometimes the screen in the background
  is just black". On a TV the frame posts {beat: {...}} to the screensaver
  every 5 seconds ({beatMs} from the screensaver changes that), and
  tvos/standby.js reloads a theme whose beats say it stopped drawing:
    frames   how many frames the loop drew since the last beat
    loops    how many Frame.loop functions there are (0: nothing to count)
    lost     WebGL pictures that are lost now, or came back unable to draw
    losses   how many times a picture was lost since the last beat
    blank    true when the pixels read after one frame were all black (a
             grid of points, then whole rows and columns), false when they
             were not, null when there was no big canvas to read (`look`)
    pic      big pictures on the page that have not loaded
    error    the first line of the red error box, or ''
    run      whether the loop may draw now (not paused, page not hidden)
  A WebGL picture that is lost (the graphics restarted, or ran short of
  memory) is no longer black for ever: Frame.gl builds its shader again
  when the picture comes back, with its textures and its values. A theme
  that kept its own handles (s.gl, s.prog) cannot be rebuilt from here, so
  its picture counts as lost until the screensaver reloads the theme.
*/
(function () {
  const me = document.currentScript;
  const params = new URLSearchParams(location.search);
  const still = params.has('still') ? Number(params.get('still') || 8) : null;

  // Every canvas context the theme makes, so the heartbeat can ask each
  // WebGL one whether it is lost and read a few of its pixels. three.js and
  // a theme's own WebGL come through here too. A WebGL context's draw calls
  // note the frame they ran in: its pixels are read only in a frame it drew,
  // because a frame it skipped reads as cleared, not as what the TV shows.
  const contexts = new WeakMap();
  const GL_KINDS = ['webgl', 'webgl2', 'experimental-webgl'];
  const glMade = [];
  let frameNo = 0, inFrame = false, losses = 0;
  // For the heartbeat: frames drawn since the last beat, whether a frame
  // should read its pixels, when one last did, and each Frame.gl picture's
  // "came back unable to draw".
  let drawn = 0, lookDue = false, lookedAt = 0;
  const staleShaders = [];
  const getContext = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (kind, ...rest) {
    const ctx = getContext.call(this, kind, ...rest);
    if (ctx && !contexts.has(this)) {
      const gl = GL_KINDS.includes(kind), m = {ctx, gl, drewAt: -1};
      contexts.set(this, m);
      if (gl) {
        glMade.push(m);
        for (const name of ['drawArrays', 'drawElements', 'drawArraysInstanced', 'drawElementsInstanced', 'drawRangeElements']) {
          const fn = ctx[name];
          if (typeof fn === 'function') ctx[name] = function () { if (inFrame) m.drewAt = frameNo; return fn.apply(this, arguments); };
        }
        this.addEventListener('webglcontextlost', () => { losses++; });
      }
    }
    return ctx;
  };

  window.addEventListener('error', e => showError(e.message + (e.lineno ? ' (line ' + e.lineno + ')' : '')));
  window.addEventListener('unhandledrejection', e => showError(String(e.reason)));
  // A theme whose WebGL picture is lost fails in its own code (a shader that
  // cannot be made, say). That is the TV's graphics, not the theme: the red
  // box stays away, the heartbeat still says "lost" and carries the words,
  // and the screensaver puts the theme right (Chris's bedroom TV, 2026-12-11).
  let quietError = '';
  const pictureLost = () => glMade.some(m => m.ctx.isContextLost());
  function showError(text) {
    if (pictureLost()) { quietError = quietError || String(text); console.error(text); return; }
    let box = document.getElementById('fr-error');
    if (!box) {
      box = document.createElement('pre');
      box.id = 'fr-error';
      document.body.append(box);
    }
    box.textContent += text + '\n';
    document.title = 'ERROR ' + document.title;
  }

  const el = (tag, cls, ...kids) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    for (const k of kids) n.append(k);
    return n;
  };

  // The sample forecast: the six days after today, by name, and twelve
  // hours from the one we are in (from ?time's hour, when a picture asks for
  // a time, so the hours agree with the clock in it).
  const sampleDays = [[72, 58, 'Clear', 0], [70, 57, 'Partly cloudy', 10], [66, 55, 'Rain', 60], [69, 56, 'Clear', 0],
    [74, 59, 'Clear', 0], [71, 58, 'Partly cloudy', 20]].map(([high, low, sky, rain], i) => {
    const d = new Date(); d.setDate(d.getDate() + i + 1);
    return {name: d.toLocaleDateString('en-US', {weekday: 'short'}), high, low, sky, rain};
  });
  const hour0 = /^\d{1,2}:/.test(params.get('time') || '') ? parseInt(params.get('time'), 10) % 24 : new Date().getHours();
  const curve = hour => 5 * Math.cos((hour - 15) / 24 * 2 * Math.PI);   // the sample's high stays 72
  const sampleHours = Array.from({length: 12}, (_, i) => {
    const hour = (hour0 + i) % 24;
    return {hour, temp: Math.round(68 + curve(hour) - curve(hour0)),
            sky: hour >= 2 && hour < 9 ? 'Partly cloudy' : 'Clear', rain: hour >= 4 && hour < 7 ? 10 : 0};
  });
  const data = {
    weather: {temp: 68, high: 72, low: 58, sky: 'Clear', where: 'West LA', days: sampleDays, hours: sampleHours},
    music: {track: 'Midnight City', artist: 'M83', progress: .42},
    lights: [
      {name: 'Lamp', on: true, value: '62%', color: '#ffb36b'},
      {name: 'Strip', on: true, value: '40%', color: '#7aa8ff'},
      {name: 'Ceiling', on: false, value: 'Off'},
    ],
    headline: {source: 'The New York Times', ago: '2 hr ago',
               title: 'Area Man Unsure Whether He Is Watching TV or the TV Is Watching Him'},
    // For you: what Jarvis would say unasked (homectl/suggest.py), for a
    // theme that writes it itself (data-for-you="own"). Sample lines only
    // for a theme opened on its own: on a TV nothing shows until the TV
    // sends real ones, so no made-up line reaches a shared screen.
    forYou: window.parent !== window ? [] : [
      {kind: 'reminder', title: 'Knee session tonight', body: 'Slow reps, 3 seconds each way.'},
      {kind: 'idea', title: 'Bins go out tonight', body: 'Collection is early tomorrow.'},
    ],
  };
  // ?sky=rain (or snow, fog, storm, cloud) puts that weather in the sample,
  // so a theme's weather can be looked at without waiting for it.
  if (params.get('sky')) data.weather.sky = params.get('sky');
  // The sample stories the frame turns over on its own, for a theme opened
  // in a browser, where no TV posts real ones.
  const SAMPLE_HEADLINES = [
    data.headline,
    {source: 'Reuters', ago: '35 min ago', title: 'Scientists Confirm the Moon Is Still Up There, Doing Fine'},
    {source: 'The Guardian', ago: '1 hr ago', title: 'City Council Votes to Make Tuesdays Slightly Longer'},
    {source: 'Bloomberg', ago: '3 hr ago', title: 'Markets Rally After Someone Finally Says the Quiet Part Out Loud'},
    {source: 'AP', ago: '4 hr ago', title: 'Local Dog Elected to Neighborhood Watch, Promises More Walks'},
  ];
  // The story on show and the three after it, as the TV sends them. On a
  // TV none until it does: a TV from before 2026-10-31 never sends them, and
  // made-up stories must not stay on a shared screen.
  const fourFrom = k => [0, 1, 2, 3].map(i => SAMPLE_HEADLINES[(k + i) % SAMPLE_HEADLINES.length]);
  data.headlines = window.parent !== window ? [] : fourFrom(0);

  // ------------------------------------------------------------ the stage
  const stage = el('div', 'fr-stage');
  stage.id = 'stage';
  const scene = el('div', 'fr-scene');
  scene.id = 'scene';
  const shade = el('div', 'fr-shade');

  const hm = el('span', 'fr-hm'), ampm = el('span', 'fr-ampm'), date = el('div', 'fr-date');
  const clock = el('div', 'fr-clock', hm, ampm);
  const top = el('div', 'fr-top', clock, date);

  const orb = el('i', 'fr-wx-orb');
  const wx = el('div', 'fr-card fr-c-weather',
    el('div', 'fr-label', 'Tonight'),
    el('div', 'fr-wx-main', orb, el('span', 'fr-wx-temp', data.weather.temp + '°')),
    el('div', 'fr-wx-line', data.weather.sky, el('span', 'fr-muted', ' · low ' + data.weather.low + '°')));

  const art = el('div', 'fr-art');
  const bar = el('i');
  const np = el('div', 'fr-card fr-c-music',
    art,
    el('div', 'fr-np',
      el('div', 'fr-label', 'Now playing'),
      el('div', 'fr-np-title', data.music.track),
      el('div', 'fr-np-artist fr-muted', data.music.artist),
      el('div', 'fr-np-bar', bar)));
  bar.style.width = data.music.progress * 100 + '%';

  const rows = data.lights.map(l => {
    const dot = el('span', 'fr-dot');
    if (l.on) dot.style.setProperty('--dot', l.color);
    return el('div', 'fr-row' + (l.on ? ' lit' : ''), dot, el('span', 'fr-name', l.name), el('span', 'fr-value', l.value));
  });
  const lights = el('div', 'fr-card fr-c-lights', el('div', 'fr-label', 'Living room lights'), ...rows);

  const pic = el('div', 'fr-news-pic');
  const news = el('div', 'fr-card fr-c-news', pic,
    el('div', 'fr-news-text',
      el('span', 'fr-label fr-news-src', data.headline.source + ' · ' + data.headline.ago),
      el('span', 'fr-news-title', data.headline.title)));

  const cards = el('div', 'fr-cards', wx, np, lights, news);
  const overlay = el('div', 'fr-overlay', top, cards);
  stage.append(scene, shade, overlay);
  document.body.prepend(stage);
  document.documentElement.dataset.theme = me?.dataset.id || '';
  // Read by the TV page (tvos/standby.js, placeSide and drawForYou).
  document.documentElement.dataset.forYou = me?.dataset.forYou || '';

  const fit = () => {
    const s = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transform = `translate(-50%,-50%) scale(${s})`;
  };
  fit();
  addEventListener('resize', fit);

  // ------------------------------------------------------------ the clock
  const minuteFns = [];
  let last = '';
  function tick() {
    const now = new Date(), h = now.getHours();
    const text = (h % 12 || 12) + ':' + String(now.getMinutes()).padStart(2, '0');
    if (text === last) return;
    last = text;
    hm.textContent = text;
    ampm.textContent = h < 12 ? 'AM' : 'PM';
    date.textContent = now.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'});
    orb.className = 'fr-wx-orb ' + (h < 6 || h >= 18 ? 'moon' : 'sun');
    minuteFns.forEach(fn => fn(now));
  }
  tick();
  setInterval(tick, 1000);

  // ------------------------------------------------------------ the loop
  const loops = [];
  let running = false, t0 = performance.now(), lastAt = 0;
  function frame(now) {
    if (document.hidden || paused) { running = false; return; }
    const minGap = 1000 / Frame.fps - 2;
    if (now - lastAt >= minGap) {
      const dt = lastAt ? Math.min(.1, (now - lastAt) / 1000) : 1 / 60;
      lastAt = now;
      // The first frame's time stamp can come a hair before t0.
      const t = Math.max(0, (now - t0) / 1000);
      frameNo++;
      inFrame = true;
      try { for (const fn of loops) fn(t, dt); } finally { inFrame = false; }
      drawn++;
      if (lookDue) look();
      if (still !== null && t >= still) { running = false; document.documentElement.dataset.still = 'done'; return; }
    }
    requestAnimationFrame(frame);
  }
  function start() {
    if (running || paused || document.documentElement.dataset.still) return;
    running = true;
    lastAt = 0;
    requestAnimationFrame(frame);
  }
  const runFns = [];
  const tellRun = () => { const on = !paused && !document.hidden; for (const fn of runFns) fn(on); };
  document.addEventListener('visibilitychange', () => { if (!document.hidden) start(); tellRun(); });

  // ------------------------------------------------------------ WebGL
  // ------------------------------------------------------------ sharpness
  // A canvas drawn at the screen's own pixels: its size on the screen times
  // the pixel ratio, never above 4K, times `quality`.
  //
  // First it draws for a second at the theme's own small size and measures
  // how often frames come. That is the pace of this screen and browser: 60
  // a second on most, 30 on a TV set to 30 Hz or a laptop whose screen
  // sleeps. Frames are "late" only against that pace, never against a fixed
  // 60, or a 30 Hz screen would shrink every picture for nothing.
  //
  // Then it grows to full size, and frames are judged twice a second. The
  // living room PC's graphics draw a heavy shader at 4K at 6 frames a
  // second, so when frames come late each side shrinks by the square root
  // of how late they are (the cost goes with the pixels), straight to a
  // size the graphics can carry. The size that was too slow is a ceiling:
  // after 20 seconds of frames on time the picture grows back a tenth,
  // never past it. The settled size is kept per theme in the browser, so
  // the next showing grows straight to it. Never below the theme's own
  // size, and never below half of each side of the screen. The size in use
  // is on <html data-res>, for a look from outside.
  const MAX_PIXELS = 3840 * 2160;
  // Never draw a side shorter than half the screen's. Under that a theme
  // is plainly soft on a 4K TV, and a soft picture all evening is worse
  // than a late frame now and then. Chris saw Puff flower on the bedroom
  // TV at 960 by 540 (2026-11-08).
  const MIN_SHARP = .5;
  function sharpener(canvas, key) {
    const own = {w: canvas.width, h: canvas.height};
    const store = 'frame-sharp2:' + (document.documentElement.dataset.theme || location.pathname) + ':' + key;
    let want = 1;
    try { const q = Number(localStorage.getItem(store)); if (q > 0 && q <= 1) want = Math.max(q, MIN_SHARP); } catch {}
    let ceiling = want, quality = 0, pace = 0, probeAt = 0, probe = [];
    const keep = () => { try { localStorage.setItem(store, ceiling.toFixed(3)); } catch {} };
    let ema = 0, last = 0, calmAt = 0, judgedAt = 0, goodSince = 0, rect = null, rectAt = 0;
    return function fit() {
      const now = performance.now();
      // Back from a pause, or just resized: the first frames say nothing.
      if (last && now - last > 1000) { calmAt = now + 800; ema = 0; }
      if (!probeAt) probeAt = now;
      // The heartbeat read pixels after the last frame. That read waits for
      // the graphics, so this one gap is not the screen's pace.
      const read = last && lookedAt > last;
      if (!pace) {
        // The measuring second, at the theme's own size. A gap over a fifth
        // of a second is the page held still, not a frame, so it is left
        // out. A stall used to clear the whole measurement and start it
        // again; on the bedroom TV the stalls never stopped coming, so the
        // pace was never learned, and every theme stayed at the smallest
        // size the frame allows (2026-11-08). It also settles on fewer
        // frames after four seconds, rather than wait for ever.
        if (last && now - probeAt > 300 && !read && now - last <= 200) probe.push(now - last);
        if ((now - probeAt > 1300 && probe.length >= 10) || (now - probeAt > 4000 && probe.length >= 5)) {
          // The middle gap, but never slower than 30 a second: a theme too
          // heavy for its graphics even at its own size would take its own
          // slowness for the screen's pace (Golden ridge on the living room
          // PC settled at 20 a second, under its old 30).
          probe.sort((x, y) => x - y);
          pace = Math.min(probe[probe.length >> 1], 34);
          quality = want; calmAt = now + 600;
        }
      } else if (last && now > calmAt && !read) {
        const target = Math.max(1000 / Frame.fps, pace);
        const gap = now - last;
        // A gap many times the pace is the page held still, not a picture
        // too big to draw: the TV asleep, the window covered, the Mini
        // busy elsewhere. Counting those shrank every shader theme on the
        // bedroom TV, Puff flower to a ninth of each side (2026-11-08).
        if (gap > target * 4) { ema = 0; calmAt = now + 600; last = now; return; }
        ema = ema ? ema * .85 + gap * .15 : gap;
        if (now - judgedAt > 500) {
          judgedAt = now;
          if (ema > target * 1.3) {
            const fits = quality * Math.sqrt(target / ema);
            ceiling = Math.max(MIN_SHARP, Math.min(ceiling, fits));
            quality = Math.min(quality * .9, Math.max(quality * .5, fits * .9));
            goodSince = 0; ema = 0; calmAt = now + 600; keep();
          } else if (ema < target * 1.08) {
            if (!goodSince) goodSince = now;
            else if (quality < ceiling && now - goodSince > 20000) {
              quality = Math.min(ceiling, quality * 1.1); goodSince = now; calmAt = now + 600;
            }
          } else goodSince = 0;
        }
      }
      last = now;
      if (!rect || now - rectAt > 500) { rect = canvas.getBoundingClientRect(); rectAt = now; }
      const dpr = window.devicePixelRatio || 1;
      let w = rect.width * dpr, h = rect.height * dpr;
      if (!(w > 0 && h > 0)) return;
      const cap = Math.min(1, Math.sqrt(MAX_PIXELS / (w * h)));
      const floor = Math.min(1, Math.max(own.w / (w * cap), own.h / (h * cap), MIN_SHARP));
      quality = Math.max(quality, floor);
      w = Math.round(w * cap * quality); h = Math.round(h * cap * quality);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w; canvas.height = h;
        document.documentElement.dataset.res = w + 'x' + h;
        // The size in use, left where it can be read from outside the TV,
        // which has no console: sqlite3 the app's localstorage.sqlite3 for
        // the keys that start "frame-size:".
        try { localStorage.setItem('frame-size:' + (document.documentElement.dataset.theme || location.pathname) + ':' + key,
                                   w + 'x' + h + ' of ' + Math.round(rect.width * dpr) + 'x' + Math.round(rect.height * dpr)); } catch {}
      }
    };
  }

  function pixels(w, h, el) {
    const dpr = window.devicePixelRatio || 1;
    let r = el && el.getBoundingClientRect ? el.getBoundingClientRect() : null;
    if (!r || !(r.width > 0)) r = stage.getBoundingClientRect();
    const k = r.width > 0 ? r.width * dpr / w : 1;
    return Math.max(1, Math.min(k, 4, Math.sqrt(MAX_PIXELS / (w * (h || w * 9 / 16)))));
  }

  let glCount = 0;
  function gl(canvas, fragment, opts = {}) {
    const {sharp = true, ...attrs} = opts;
    const fit = sharp && still === null ? sharpener(canvas, glCount++) : null;
    const g = canvas.getContext('webgl', {antialias: false, alpha: false, preserveDrawingBuffer: still !== null, ...attrs});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    // Everything the picture needs from the graphics. It is built once, and
    // again when a lost picture comes back: the old program, buffer and
    // textures are gone then, and the theme's pictures and values are put
    // back from what was kept.
    let prog, uT, uR, off = null, lost = false, raw = false, stale = false;
    const pics = [], named = {}, values = {};
    function build() {
      prog = g.createProgram();
      g.attachShader(prog, compile(g.VERTEX_SHADER, 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}'));
      g.attachShader(prog, compile(g.FRAGMENT_SHADER, 'precision highp float;uniform float u_time;uniform vec2 u_res;\n' + fragment));
      g.linkProgram(prog);
      if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error('Link: ' + g.getProgramInfoLog(prog));
      g.useProgram(prog);
      const buf = g.createBuffer();
      g.bindBuffer(g.ARRAY_BUFFER, buf);
      g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
      const loc = g.getAttribLocation(prog, 'p');
      g.enableVertexAttribArray(loc);
      g.vertexAttribPointer(loc, 2, g.FLOAT, false, 0, 0);
      uT = g.getUniformLocation(prog, 'u_time'); uR = g.getUniformLocation(prog, 'u_res');
      off = null;
      for (const k of Object.keys(named)) delete named[k];
      for (const p of pics) { p.tex = null; if (p.source) upload(p); }
      for (const [k, x] of Object.entries(values)) setValue(k, x);
    }
    build();
    // A lost picture is let come back (preventDefault), and is built again
    // when it does. Until then nothing is drawn.
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); lost = true; });
    canvas.addEventListener('webglcontextrestored', () => {
      try { build(); lost = false; } catch (e) { stale = true; return; }
      // The theme kept handles of its own (s.gl, s.prog), and they belong to
      // the picture that was lost: only a reload draws it right again.
      if (raw) stale = true;
    });
    staleShaders.push(() => stale && canvas.isConnected);
    function upload(p) {
      if (!p.tex) {
        p.tex = g.createTexture();
        g.activeTexture(g.TEXTURE0 + p.unit);
        g.bindTexture(g.TEXTURE_2D, p.tex);
        for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v);
        g.uniform1i(g.getUniformLocation(prog, p.name), p.unit);
      }
      g.activeTexture(g.TEXTURE0 + p.unit);
      g.bindTexture(g.TEXTURE_2D, p.tex);
      g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, true);
      g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, p.source);
      g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, false);
      g.activeTexture(g.TEXTURE0);
    }
    function setValue(name, x) {
      if (!(name in named)) named[name] = g.getUniformLocation(prog, name);
      g.uniform1f(named[name], x);
    }
    // The picture at the strip's pieces. The same shader, the same size and
    // the same moment, drawn into a texture of our own with only a small
    // square at each place let through (the scissor), so it costs a few
    // thousand pixels and the screen is never touched. Gl_FragCoord is the
    // same there as on the screen, so the colours are the screen's. The
    // squares are copied side by side into a strip of their own and read in
    // one go: one read a frame, not one a square.
    //
    // Where a piece looks (Frame.edgeMode, as the preview Chris picked from):
    //   'edge'    the edge of the picture nearest the piece (most themes)
    //   'centre'  the middle of the picture at the piece's height: a theme
    //             with one shape on black (Light pill) lends the shape
    //   'glow'    the brightest place on the way in from the edge: beams of
    //             light on black (Laser fan) light the wall in their colour
    // With Frame.edgeTop set, a piece above the picture looks that far down
    // it instead (a share of its height): Clouds' top edge is plain sky, and
    // its clouds cross the strip there.
    function target(W, H, w, h) {
      const tex = g.createTexture();
      g.bindTexture(g.TEXTURE_2D, tex);
      g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, w, h, 0, g.RGBA, g.UNSIGNED_BYTE, null);
      for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.NEAREST], [g.TEXTURE_MAG_FILTER, g.NEAREST], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v);
      const fb = g.createFramebuffer();
      g.bindFramebuffer(g.FRAMEBUFFER, fb);
      g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, tex, 0);
      const ok = g.checkFramebufferStatus(g.FRAMEBUFFER) === g.FRAMEBUFFER_COMPLETE;
      g.bindFramebuffer(g.FRAMEBUFFER, null);
      return ok ? {tex, fb} : null;
    }
    const GLOW_STEPS = 11;   // places looked at on the way in from the edge
    function places(want, mode, W, H, B) {
      const out = [], top = window.Frame?.edgeTop || 0;
      const box = (u, v) => [Math.max(0, Math.min(W - B, Math.round(u * W - B / 2))), Math.max(0, Math.min(H - B, Math.round((1 - v) * H - B / 2)))];
      for (const s of want) for (const [u, v] of s.points) {
        if (mode === 'centre') out.push([box(.5, Math.min(.85, Math.max(.15, v)))]);
        else if (mode === 'glow') {
          const eu = Math.min(.97, Math.max(.03, u)), ev = Math.min(.96, Math.max(.04, v)), row = [];
          for (let k = 0; k < GLOW_STEPS; k++) { const f = k * .07; row.push(box(eu + (.5 - eu) * f, ev + (.5 - ev) * f)); }
          out.push(row);
        } else out.push([box(u, v < 0 && top ? top : v)]);
      }
      return out;
    }
    function edge(want) {
      const W = canvas.width, H = canvas.height, mode = window.Frame?.edgeMode || 'edge';
      // The square is a share of the picture's height, at most EDGE_MAX
      // pixels: at 4K a share would be a read of 2 MB a frame.
      const B = mode === 'glow' ? 8 : Math.min(EDGE_MAX, Math.max(8, Math.round(H * EDGE_BOX)));
      const where = places(want, mode, W, H, B), n = where.reduce((a, r) => a + r.length, 0);
      const cols = Math.max(1, Math.min(n, Math.floor(2048 / B))), rows = Math.ceil(n / cols);
      const key = [W, H, B, cols, rows].join();
      if (!off || off.key !== key) {
        const full = target(W, H, W, H), atlas = target(W, H, cols * B, rows * B);
        off = full && atlas ? {key, full, atlas, px: new Uint8Array(cols * B * rows * B * 4)} : {key};
      }
      if (!off.full) return null;
      g.bindFramebuffer(g.FRAMEBUFFER, off.full.fb);
      g.enable(g.SCISSOR_TEST);
      for (const row of where) for (const [x, y] of row) { g.scissor(x, y, B, B); g.drawArrays(g.TRIANGLES, 0, 3); }
      g.disable(g.SCISSOR_TEST);
      g.bindTexture(g.TEXTURE_2D, off.atlas.tex);
      let i = 0;
      for (const row of where) for (const [x, y] of row) { g.copyTexSubImage2D(g.TEXTURE_2D, 0, (i % cols) * B, Math.floor(i / cols) * B, x, y, B, B); i++; }
      g.bindFramebuffer(g.FRAMEBUFFER, off.atlas.fb);
      g.readPixels(0, 0, cols * B, rows * B, g.RGBA, g.UNSIGNED_BYTE, off.px);
      g.bindFramebuffer(g.FRAMEBUFFER, null);
      const AW = cols * B, mean = k => {
        const x0 = (k % cols) * B, y0 = Math.floor(k / cols) * B, c = [0, 0, 0];
        let m = 0;
        for (let y = y0; y < y0 + B; y += 2) for (let x = x0; x < x0 + B; x += 2) { const j = (y * AW + x) * 4; c[0] += off.px[j]; c[1] += off.px[j + 1]; c[2] += off.px[j + 2]; m++; }
        return c.map(v => v / m);
      };
      // A little smoothing, as in the preview: a strip follows the picture
      // within a tenth of a second, a beam's colour within a quarter. None
      // on a frozen picture (?still), so a check reads the picture itself.
      const now = performance.now(), dt = edgeEase.at ? Math.min(.2, (now - edgeEase.at) / 1000) : 1;
      const follow = still !== null ? 1 : 1 - Math.exp(-dt / (mode === 'glow' ? .25 : .08));
      edgeEase.at = now;
      const out = {};
      let k = 0, piece = 0;
      for (const s of want) {
        let hex = '';
        for (let q = 0; q < s.points.length; q++, piece++) {
          let best = null, top = -1;
          for (let r = 0; r < where[piece].length; r++, k++) { const c = mean(k), l = c[0] + c[1] + c[2]; if (l > top) { top = l; best = c; } }
          const was = edgeEase.c[piece];
          const now = was ? was.map((v, j) => v + (best[j] - v) * follow) : best;
          edgeEase.c[piece] = now;
          for (const c of now) hex += Math.round(c).toString(16).padStart(2, '0');
        }
        out[s.name] = hex;
      }
      return out;
    }
    // A theme's own pictures sit on texture units 1 and up. Unit 0 is the
    // strip's (target and edge above bind there), so the two never meet.
    // Each keeps the last picture it was given, to give it again after a loss.
    const bindPics = () => {
      for (const p of pics) { g.activeTexture(g.TEXTURE0 + p.unit); g.bindTexture(g.TEXTURE_2D, p.tex); }
      g.activeTexture(g.TEXTURE0);
    };
    return {
      // A theme that takes these holds the graphics itself (see build).
      get gl() { raw = true; return g; },
      get prog() { raw = true; return prog; },
      texture(name, source) {
        let p = pics.find(q => q.name === name);
        if (!p) { p = {name, unit: pics.length + 1, tex: null}; pics.push(p); }
        p.source = source;
        if (!lost) upload(p);
      },
      set(name, x) {
        values[name] = x;
        if (!lost) setValue(name, x);
      },
      draw(t) {
        if (lost) return;
        if (fit) fit();
        g.viewport(0, 0, canvas.width, canvas.height);
        g.uniform1f(uT, t);
        g.uniform2f(uR, canvas.width, canvas.height);
        if (pics.length) bindPics();
        g.drawArrays(g.TRIANGLES, 0, 3);
        if (edgeWant && framed) {
          try { const got = edge(edgeWant); if (got) post({edge: got}); }
          catch (e) { edgeWant = null; }
        }
      },
    };
  }
  // The strip's pieces the screensaver asked for, or null (see the top).
  let edgeWant = null, edgeEase = {at: 0, c: []};
  const EDGE_BOX = .08;    // the square read at each piece, as a share of the picture's height
  const EDGE_MAX = 48;     // and never more pixels across than this

  // Inside the picker, the arrow keys still reach the picker.
  const framed = window.parent !== window;
  if (framed) {
    addEventListener('keydown', e => window.parent.postMessage({frameKey: e.key}, '*'));
    addEventListener('pointermove', () => window.parent.postMessage({frameKey: 'move'}, '*'));
  }

  // ------------------------------------------------------------ the remote
  // The screensaver (tvos/standby.js) gives a theme the keys it asks for and
  // takes them back when the theme is silent for a minute, so a theme that
  // holds every key says so again with each press.
  let keyFn = null, keyMode = '';
  const post = msg => { if (framed) try { window.parent.postMessage(msg, location.origin === 'null' ? '*' : location.origin); } catch {} };
  const tellKeys = () => { if (keyFn) post({keys: Frame.home ? '' : keyMode}); };
  function pressed(name) {
    if (!keyFn || Frame.home || !(keyMode === 'all' || keyMode === 'up' && name === 'up')) return false;
    try { keyFn(name); } catch (e) { showError(String(e && e.stack || e)); }
    tellKeys();
    return true;
  }
  if (!framed) addEventListener('keydown', e => {
    const name = {ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'enter', ' ': 'enter', Escape: 'escape', Backspace: 'back'}[e.key];
    if (name && pressed(name)) e.preventDefault();
  });

  // On a TV, the screensaver (tvos/standby.js) shows a theme in a frame and
  // posts the room's real weather, music, lights and headline here, so the
  // cards stop showing the sample data. {bare: true} puts the cards away.
  const wxLow = wx.querySelector('.fr-wx-line .fr-muted'), wxSky = wx.querySelector('.fr-wx-line').firstChild;
  const npTitle = np.querySelector('.fr-np-title'), npArtist = np.querySelector('.fr-np-artist');
  const lightsLabel = lights.querySelector('.fr-label');
  const newsSrc = news.querySelector('.fr-news-src'), newsTitle = news.querySelector('.fr-news-title');
  const shown = (card, on) => { card.style.display = on ? '' : 'none'; };
  // ------------------------------------------------------------ changes
  // A theme that is alive hears every change through onData. Each part is
  // compared as text, so a post that says the same thing fires nothing.
  const dataFns = [];
  const PARTS = ['weather', 'music', 'lights', 'headline', 'headlines', 'forYou'];
  const seen = Object.fromEntries(PARTS.map(k => [k, JSON.stringify(data[k] ?? null)]));
  function fire(changed) {
    if (!changed.size) return;
    for (const fn of dataFns) { try { fn(data, changed); } catch (e) { showError(String(e && e.stack || e)); } }
  }
  function set(next) {
    const changed = new Set();
    // The TV's weather names no place, and a failed read sends none: a
    // theme always gets a whole weather, the last one it had and West LA
    // for the place (Chris's), so `d.weather.where` never says undefined.
    if ('weather' in next) next = {...next, weather: next.weather ? {where: 'West LA', ...next.weather} : data.weather};
    for (const k of PARTS) {
      if (!(k in next)) continue;
      const text = JSON.stringify(next[k] ?? null);
      if (text === seen[k]) continue;
      seen[k] = text;
      data[k] = next[k] ?? null;
      changed.add(k);
    }
    fire(changed);
  }
  const SKY = [
    [/thunder|storm/, 'storm'], [/snow|sleet|flurr|freezing/, 'snow'], [/rain|drizzle|shower/, 'rain'],
    [/fog|mist|haze|smoke/, 'fog'], [/cloud|overcast|unsettled/, 'cloud'],
  ];
  function sky(w) {
    const text = String((w && w.sky) || '').toLowerCase();
    let kind = 'clear';
    for (const [re, k] of SKY) if (re.test(text)) { kind = k; break; }
    if (kind === 'clear' && /partly|mostly/.test(text)) kind = 'cloud';
    const h = new Date().getHours();
    return {kind, night: h < 6 || h >= 18, wind: Number(w && w.wind) || 0};
  }
  // ------------------------------------------------------------ the days
  const DAY_ICONS = {
    clear: ['M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z', 'M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'],
    cloud: ['M7 18.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 11 3.8 3.8 0 0 0 7 18.5z'],
    rain: ['M7 15.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 8 3.8 3.8 0 0 0 7 15.5z', 'M8.5 18.5l-1 2.5M12.5 18.5l-1 2.5M16.5 18.5l-1 2.5'],
    storm: ['M7 15.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 8 3.8 3.8 0 0 0 7 15.5z', 'M12.5 17l-2 3h3l-2 3'],
    snow: ['M7 15.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 8 3.8 3.8 0 0 0 7 15.5z', 'M8 19h.01M12 19h.01M16 19h.01M10 22h.01M14 22h.01'],
    fog: ['M7 15.5h10.2a4.3 4.3 0 0 0 .5-8.57A6 6 0 0 0 6.1 8 3.8 3.8 0 0 0 7 15.5z', 'M5 19h14M7.5 22h9'],
    moon: ['M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z'],
  };
  function dayIcon(kind, night) {
    if (night && kind === 'clear') kind = 'moon';
    const NS = 'http://www.w3.org/2000/svg', svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'fr-ic ' + kind);
    svg.setAttribute('aria-hidden', 'true');
    for (const d of DAY_ICONS[kind] || DAY_ICONS.cloud) { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); svg.append(p); }
    return svg;
  }
  function days(n = 4) {
    // The theme shows the days: the TV's panel then leaves its own line
    // about the weather out, so nothing is said twice.
    document.documentElement.dataset.days = '1';
    const list = Array.isArray(data.weather && data.weather.days) ? data.weather.days : [];
    return list.filter(d => d && Number.isFinite(Number(d.high)) && Number.isFinite(Number(d.low))).slice(0, Math.max(0, Math.min(6, n))).map(d => (
      {name: String(d.name || '').slice(0, 3), high: Math.round(d.high), low: Math.round(d.low), sky: String(d.sky || ''),
       kind: sky({sky: d.sky}).kind, rain: Math.round(Number(d.rain) || 0)}));
  }
  function hours(n = 12) {
    const list = Array.isArray(data.weather && data.weather.hours) ? data.weather.hours : [];
    return list.filter(h => h && Number.isFinite(Number(h.temp)) && Number.isInteger(h.hour) && h.hour >= 0 && h.hour < 24)
      .slice(0, Math.max(0, Math.min(12, n))).map((h, i) => (
        {name: i === 0 ? 'Now' : (h.hour % 12 || 12) + (h.hour < 12 ? ' AM' : ' PM'), hour: h.hour, temp: Math.round(h.temp),
         sky: String(h.sky || ''), kind: sky({sky: h.sky}).kind, night: h.hour < 6 || h.hour >= 18, rain: Math.round(Number(h.rain) || 0)}));
  }
  const daysLine = ({n = 4, sep = ' · ', low = false} = {}) =>
    days(n).map(d => d.name + ' ' + d.high + (low ? '/' + d.low : '') + '°').join(sep);
  function live(d) {
    set(d);
    const w = d.weather;
    wx.querySelector('.fr-wx-temp').textContent = w ? Math.round(w.temp) + '°' : '--°';
    if (wxSky) wxSky.textContent = w ? w.sky : '';
    if (wxLow) wxLow.textContent = w && Number.isFinite(w.low) ? ' · low ' + Math.round(w.low) + '°' : '';
    const m = d.music;
    shown(np, Boolean(m && m.track));
    if (m && m.track) {
      npTitle.textContent = m.track;
      npArtist.textContent = m.artist || '';
      if (m.art) {
        art.style.backgroundImage = 'url("' + String(m.art).replace(/["\\\n]/g, '') + '")';
        art.style.backgroundSize = 'cover';
      }
      bar.style.width = Math.round((m.progress || 0) * 100) + '%';
    }
    shown(lights, Boolean(d.lights && d.lights.length));
    if (d.lights && d.lights.length) {
      lightsLabel.textContent = (d.room || 'Room') + ' lights';
      lights.querySelectorAll('.fr-row').forEach(r => r.remove());
      for (const l of d.lights.slice(0, 3)) {
        const dot = el('span', 'fr-dot');
        if (l.on) dot.style.setProperty('--dot', l.color || '#ffa757');
        lights.append(el('div', 'fr-row' + (l.on ? ' lit' : ''), dot, el('span', 'fr-name', l.name), el('span', 'fr-value', l.value)));
      }
    }
    const h = d.headline;
    shown(news, Boolean(h && h.title));
    if (h && h.title) {
      newsSrc.textContent = [h.source, h.ago].filter(Boolean).join(' · ');
      newsTitle.textContent = h.title;
      pic.style.backgroundImage = h.photo ? 'url("' + String(h.photo).replace(/["\\\n]/g, '') + '")' : '';
      pic.style.backgroundSize = 'cover';
      pic.style.backgroundPosition = 'center';
    }
  }
  // {home: true} says the theme now runs under the TV's home screen, which
  // has its own clock: the frame's clock and cards go, the scene stays.
  // {run: false} pauses the loop while an app covers the home screen.
  let paused = false;
  if (window.parent !== window) addEventListener('message', e => {
    if (e.source !== window.parent || !e.data || typeof e.data !== 'object') return;
    if (e.data.room) live(e.data.room);
    if (e.data.keys === true) tellKeys();
    if (typeof e.data.key === 'string') pressed(e.data.key);
    if (typeof e.data.bare === 'boolean') document.documentElement.classList.toggle('fr-bare', e.data.bare);
    if (typeof e.data.home === 'boolean' && e.data.home !== Frame.home) {
      Frame.home = e.data.home;
      goHome(e.data.home);
      fire(new Set(['home']));
      tellKeys();
    }
    if (typeof e.data.run === 'boolean') { paused = !e.data.run; if (!paused) start(); tellRun(); }
    if (typeof e.data.beatMs === 'number') beatEvery(e.data.beatMs);
    if ('edge' in e.data) {
      const ok = Array.isArray(e.data.edge) && e.data.edge.length <= 4 && e.data.edge.every(s => s && typeof s.name === 'string'
        && Array.isArray(s.points) && s.points.length && s.points.length <= 80
        && s.points.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite)));
      const next = ok ? e.data.edge.map(s => ({name: s.name, points: s.points.map(([u, v]) => [u, v])})) : null;
      if (JSON.stringify(next) !== JSON.stringify(edgeWant)) edgeEase = {at: 0, c: []};
      edgeWant = next;
    }
    if (e.data.room || 'layout' in e.data) typeSoon();
  });

  // ------------------------------------------------------------ the words
  // Under the TV's home screen a theme's words go (the rules that start
  // `.fr-home ... {display:none}`, in any of its style sheets). They fade
  // first, as the home screen fades in over the scene, and fade back as the
  // screensaver comes up, so one clock hands over to the other with no jump
  // (Chris, 2026-10-09).
  function homeHides() {
    const found = [];
    for (const sheet of document.styleSheets) {
      let rules;
      try { rules = sheet.cssRules; } catch { continue; }   // a font sheet from another site
      for (const r of rules || []) {
        if (!r.selectorText || r.style?.display !== 'none') continue;
        for (const part of r.selectorText.split(',')) {
          const sel = part.trim();
          if (sel.startsWith('.fr-home ')) found.push(sel.slice(9));
        }
      }
    }
    return found.length ? [...document.querySelectorAll(found.join(','))] : [];
  }
  function goHome(on) {
    const html = document.documentElement;
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches || document.hidden || still !== null;
    const shades = () => [...document.querySelectorAll('.pic-homeshade,.city-homeshade')];
    if (on) {
      const list = calm ? [] : homeHides();
      const fades = list.map(n => n.animate([{opacity: 1}, {opacity: 0}], {duration: 380, easing: 'cubic-bezier(.37,0,.63,1)', fill: 'forwards'}));
      Promise.allSettled(fades.map(a => a.finished)).then(() => {
        if (Frame.home) {
          html.classList.add('fr-home');
          if (!calm) for (const n of shades()) n.animate([{opacity: 0}, {opacity: 1}], {duration: 500, easing: 'ease-out'});
        }
        for (const a of fades) a.cancel();
      });
    } else {
      html.classList.remove('fr-home');
      if (!calm) for (const n of homeHides()) n.animate([{opacity: 0}, {opacity: 1}], {duration: 620, easing: 'cubic-bezier(.2,.8,.2,1)'});
    }
  }

  // ------------------------------------------------------------ the type
  // The TV's home screen sets its clock and date in this theme's type, and
  // in its ink, while the theme runs under it (tvos/standby.js, `wear`). The clock is the
  // element marked data-clock, else a theme's own *-hm, else the frame's;
  // the date is data-date, else a theme's own *-date, else the frame's. A
  // theme that draws its words on a canvas names its faces with
  // Frame.face({family, weight, style}, textFace).
  let ownFace = null, saidType = '', typeDue = 0;
  function faceOf(node) {
    if (!node) return null;
    const c = getComputedStyle(node), size = parseFloat(c.fontSize) || 1, ls = parseFloat(c.letterSpacing);
    return {family: c.fontFamily, weight: c.fontWeight, style: c.fontStyle,
      spacing: Number.isFinite(ls) && ls ? (ls / size).toFixed(3) + 'em' : 'normal',
      caps: c.textTransform === 'uppercase' || c.textTransform === 'lowercase' ? c.textTransform : 'none',
      color: c.color};
  }
  function sayType() {
    if (!framed) return;
    const pick = list => list.map(s => [...document.querySelectorAll(s)]).flat()
      .find(n => !n.classList.contains('fr-hm') && !n.classList.contains('fr-date'));
    const clockNode = document.querySelector('[data-clock]') || pick(['[class*="-hm"]']) || hm;
    const dateNode = document.querySelector('[data-date]') || pick(['.pic-date', '[class$="-date"]']) || date;
    // The am or pm: its case is the clock's, as the theme sets it.
    const ampmNode = document.querySelector('[data-ampm]') || pick(['[class*="-ampm"]']) || document.querySelector('.fr-ampm');
    const type = {clock: ownFace?.clock || faceOf(clockNode), text: ownFace?.text || ownFace?.clock || faceOf(dateNode),
      ampm: ownFace ? null : faceOf(ampmNode),
      css: [...document.querySelectorAll('link[rel="stylesheet"][href^="https://fonts.googleapis.com/"]')].map(l => l.href)};
    const text = JSON.stringify(type);
    if (text === saidType) return;
    saidType = text;
    post({type});
  }
  function typeSoon() { clearTimeout(typeDue); typeDue = setTimeout(sayType, 400); }
  if (framed) {
    addEventListener('load', typeSoon);
    document.fonts?.ready?.then(typeSoon);
  }
  // Alone in a browser: the sample stories take turns, so the news
  // animation can be watched without a TV.
  // ------------------------------------------------------------ the heartbeat
  // Once a beat, right after a frame draws, `look` reads a few pixels of
  // each big canvas on the screen (see the top). A WebGL picture is read
  // from the frame it just drew: after the frame is on the screen, it reads
  // as cleared. A 2D canvas is copied into a small canvas of our own, and
  // only that one is read: Chrome may move a canvas that is read back
  // (getImageData) off the graphics, and a 4K canvas then draws slowly.
  // Nothing is read more than once a beat.
  const BIG = .25;        // a canvas this share of the window is the picture
  const SPOTS = 5;        // read a SPOTS by SPOTS grid of pixels on each
  const LINES = 24;       // then, if all of those are black, this many rows and columns
  const BLACK = 3;        // no channel above this, of 255, is black
  const LOOK_TRIES = 30;  // frames a beat waits for a frame that drew
  let lookTries = 0, lastLook = null;
  const showing = n => {
    for (let p = n; p && p.nodeType === 1; p = p.parentElement) {
      const c = getComputedStyle(p);
      if (c.display === 'none' || c.visibility === 'hidden' || Number(c.opacity) < .05) return false;
    }
    return true;
  };
  // The parts read, as [x, y, w, h], somewhere new each beat: one pixel in
  // each cell of a grid, or whole rows and whole columns.
  const jitter = (i, n, size) => Math.min(size - 1, Math.floor((i + .15 + Math.random() * .7) / n * size));
  function spots(w, h) {
    const out = [];
    for (let i = 0; i < SPOTS; i++) for (let j = 0; j < SPOTS; j++) out.push([jitter(i, SPOTS, w), jitter(j, SPOTS, h), 1, 1]);
    return out;
  }
  const rowsOf = (w, h) => Array.from({length: LINES}, (_, i) => [0, jitter(i, LINES, h), w, 1]);
  const colsOf = (w, h) => Array.from({length: LINES}, (_, i) => [jitter(i, LINES, w), 0, 1, h]);
  function readGl(g, boxes, see) {
    const two = typeof WebGL2RenderingContext !== 'undefined' && g instanceof WebGL2RenderingContext;
    if (two && g.getParameter(g.PIXEL_PACK_BUFFER_BINDING)) throw new Error('busy');
    // The picture on the screen, whatever the theme had bound, put back after.
    const which = two ? g.READ_FRAMEBUFFER : g.FRAMEBUFFER;
    const was = g.getParameter(two ? g.READ_FRAMEBUFFER_BINDING : g.FRAMEBUFFER_BINDING);
    if (was) g.bindFramebuffer(which, null);
    try {
      for (const [x, y, w, h] of boxes) { const px = new Uint8Array(w * h * 4); g.readPixels(x, y, w, h, g.RGBA, g.UNSIGNED_BYTE, px); see(px); }
    } finally { if (was) g.bindFramebuffer(which, was); }
  }
  // The parts side by side in a canvas of our own: down for pixels and
  // rows, across for columns. A new one each time, so it is read only once.
  function read2d(c, boxes, see) {
    const across = boxes[0][3] > 1, probe = document.createElement('canvas');
    probe.width = across ? boxes.length : boxes[0][2];
    probe.height = across ? boxes[0][3] : boxes.length;
    const p = probe.getContext('2d');
    boxes.forEach(([x, y, w, h], i) => p.drawImage(c, x, y, w, h, across ? i : 0, across ? 0 : i, w, h));
    see(p.getImageData(0, 0, probe.width, probe.height).data);
  }
  function look() {
    const found = [], area = innerWidth * innerHeight;
    for (const c of document.querySelectorAll('canvas')) {
      const m = contexts.get(c);
      if (!m || !c.width || !c.height) continue;
      if (m.gl ? m.drewAt !== frameNo || m.ctx.isContextLost() : m.ctx.isContextLost?.()) continue;
      const r = c.getBoundingClientRect();
      if (r.width * r.height >= area * BIG && showing(c)) found.push([c, m]);
    }
    if (!found.length && ++lookTries < LOOK_TRIES) return;
    lookDue = false;
    lastLook = null;
    if (!found.length) return;
    // Only solid pixels say anything: a see-through one shows what is
    // behind its canvas. Blank is every one of them black, the colour a
    // picture that draws nothing reads as. A dark scene by design is never
    // quite black: Nostromo's thin lines stand on rgb(10,8,5), and all 16
    // places of a smaller grid once missed the lines (2026-11-04).
    let solid = 0, black = true;
    const see = px => {
      for (let i = 0; i < px.length; i += 4) if (px[i + 3] >= 250) {
        solid++;
        if (px[i] > BLACK || px[i + 1] > BLACK || px[i + 2] > BLACK) black = false;
      }
    };
    const read = (c, m, boxes) => m.gl ? readGl(m.ctx, boxes, see) : read2d(c, boxes, see);
    let ok = 0;
    for (const [c, m] of found) try { read(c, m, spots(c.width, c.height)); ok++; } catch {}
    if (ok && solid >= 8 && black) {
      // Every place read black. Pulsar (38) is thin lines on pure black, and
      // the places can all miss them: whole rows and columns cannot.
      for (const [c, m] of found) {
        try { read(c, m, rowsOf(c.width, c.height)); read(c, m, colsOf(c.width, c.height)); } catch { black = false; }
        if (!black) break;
      }
    }
    if (ok) { lastLook = solid >= 8 ? black : null; lookedAt = performance.now(); }
  }
  function beat() {
    let lost = staleShaders.filter(f => f()).length;
    for (const c of document.querySelectorAll('canvas')) if (contexts.get(c)?.ctx.isContextLost?.()) lost++;
    let pics = 0;
    const area = innerWidth * innerHeight;
    for (const img of document.images) {
      if (img.complete && img.naturalWidth) continue;
      const r = img.getBoundingClientRect();
      if (r.width * r.height >= area * BIG) pics++;
    }
    const box = document.getElementById('fr-error');
    const out = {v: 1, frames: drawn, loops: loops.length, lost, losses, blank: lastLook, pic: pics,
      error: (box ? box.textContent.trim() : quietError).split('\n')[0].slice(0, 200), run: !paused && !document.hidden, still: still !== null};
    drawn = 0; losses = 0; lastLook = null; lookTries = 0;
    // The next frame reads its pixels; the beat after says what it saw.
    lookDue = true;
    return out;
  }
  let beatMs = 5000, beatTimer = 0;
  function beatEvery(ms) {
    ms = Math.max(200, Math.min(10000, Math.round(ms) || 5000));
    if (ms === beatMs && beatTimer) return;
    beatMs = ms; clearInterval(beatTimer);
    beatTimer = setInterval(() => post({beat: beat()}), beatMs);
  }
  if (framed) beatEvery(beatMs);

  let sample = 0;
  const turn = () => { sample++; set({headline: SAMPLE_HEADLINES[sample % SAMPLE_HEADLINES.length], headlines: fourFrom(sample)}); };
  if (!framed && !params.has('quiet')) setInterval(turn, 15000);

  window.Frame = {
    stage, scene, overlay, cards, data, fps: 60, still, home: false,
    // This frame posts a heartbeat (see the top). The screensaver watches
    // only a theme whose frame says so: a TV with an older frame.js posts none.
    beats: 1,
    loop(fn) {
      loops.push(fn);
      start();
    },
    onMinute(fn) { minuteFns.push(fn); fn(new Date()); },
    onRun(fn) { runFns.push(fn); fn(!paused && !document.hidden); },
    onData(fn) { dataFns.push(fn); try { fn(data, new Set(PARTS)); } catch (e) { showError(String(e && e.stack || e)); } },
    remote(fn) { keyFn = fn; tellKeys(); },
    take(mode) { if (mode !== keyMode) { keyMode = mode; tellKeys(); } },
    nextStory() { if (framed) post({story: 1}); else turn(); },
    days, daysLine, dayIcon, hours,
    face(clock, text) { ownFace = clock ? {clock, text: text || clock} : null; typeSoon(); },
    sky,
    gl,
    pixels,
    el,
  };
})();
