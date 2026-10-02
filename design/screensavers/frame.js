/*
  The shared frame every screensaver theme loads. It builds the parts that
  stay the same on the TV: a 1920x1080 stage scaled to fit the window, the
  clock at the top left and the row of small cards at the bottom, filled
  with sample data. A theme draws the backdrop and restyles these parts.

  A theme page loads frame.css, then this file, then its own script:
    <script src="frame.js" data-id="07-liquid-chrome" data-name="Liquid chrome"></script>

  What a theme gets:
    Frame.stage        the 1920x1080 element; put the scene in #scene
    Frame.loop(fn)     calls fn(t, dt) in seconds, at most 60 times a second,
                       paused while the page is hidden; ?still=8 runs until
                       t=8 seconds, then freezes (for screenshots)
    Frame.fps          set to 30 to halve the cost of a heavy scene
    Frame.gl(canvas, fragmentSource)   a full-screen WebGL shader with
                       uniforms u_time, u_res; returns {draw(t), gl, prog}
    Frame.data         the sample weather, music, lights and headline
    Frame.onMinute(fn) runs when the clock changes
  Errors show in red on the page, so a broken theme is obvious.
*/
(function () {
  const me = document.currentScript;
  const params = new URLSearchParams(location.search);
  const still = params.has('still') ? Number(params.get('still') || 8) : null;

  window.addEventListener('error', e => showError(e.message + (e.lineno ? ' (line ' + e.lineno + ')' : '')));
  window.addEventListener('unhandledrejection', e => showError(String(e.reason)));
  function showError(text) {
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

  const data = {
    weather: {temp: 68, low: 58, sky: 'Clear', where: 'West LA'},
    music: {track: 'Midnight City', artist: 'M83', progress: .42},
    lights: [
      {name: 'Lamp', on: true, value: '62%', color: '#ffb36b'},
      {name: 'Strip', on: true, value: '40%', color: '#7aa8ff'},
      {name: 'Ceiling', on: false, value: 'Off'},
    ],
    headline: {source: 'The New York Times', ago: '2 hr ago',
               title: 'Area Man Unsure Whether He Is Watching TV or the TV Is Watching Him'},
  };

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
    if (document.hidden) { running = false; return; }
    const minGap = 1000 / Frame.fps - 2;
    if (now - lastAt >= minGap) {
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

  // ------------------------------------------------------------ WebGL
  function gl(canvas, fragment, opts = {}) {
    const g = canvas.getContext('webgl', {antialias: false, alpha: false, preserveDrawingBuffer: still !== null, ...opts});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    const prog = g.createProgram();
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
    const uT = g.getUniformLocation(prog, 'u_time'), uR = g.getUniformLocation(prog, 'u_res');
    return {
      gl: g, prog,
      draw(t) {
        g.viewport(0, 0, canvas.width, canvas.height);
        g.uniform1f(uT, t);
        g.uniform2f(uR, canvas.width, canvas.height);
        g.drawArrays(g.TRIANGLES, 0, 3);
      },
    };
  }

  // Inside the picker, the arrow keys still reach the picker.
  if (window.parent !== window) {
    addEventListener('keydown', e => window.parent.postMessage({frameKey: e.key}, '*'));
    addEventListener('pointermove', () => window.parent.postMessage({frameKey: 'move'}, '*'));
  }

  // On a TV, the screensaver (tvos/standby.js) shows a theme in a frame and
  // posts the room's real weather, music, lights and headline here, so the
  // cards stop showing the sample data. {bare: true} puts the cards away.
  const wxLow = wx.querySelector('.fr-wx-line .fr-muted'), wxSky = wx.querySelector('.fr-wx-line').firstChild;
  const npTitle = np.querySelector('.fr-np-title'), npArtist = np.querySelector('.fr-np-artist');
  const lightsLabel = lights.querySelector('.fr-label');
  const newsSrc = news.querySelector('.fr-news-src'), newsTitle = news.querySelector('.fr-news-title');
  const shown = (card, on) => { card.style.display = on ? '' : 'none'; };
  function live(d) {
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
  if (window.parent !== window) addEventListener('message', e => {
    if (e.source !== window.parent || !e.data || typeof e.data !== 'object') return;
    if (e.data.room) live(e.data.room);
    if (typeof e.data.bare === 'boolean') document.documentElement.classList.toggle('fr-bare', e.data.bare);
  });

  window.Frame = {
    stage, scene, overlay, cards, data, fps: 60, still,
    loop(fn) {
      loops.push(fn);
      start();
    },
    onMinute(fn) { minuteFns.push(fn); fn(new Date()); },
    gl,
    el,
  };
})();
