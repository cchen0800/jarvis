/*
  The letter engine for the word themes (2026-11-22). Chris, from a reel of an
  ASCII game: "make the letters actually say stuff ... hide the news articles
  in the letters, the weather, all that", and "i want it always moving".

  A theme is one moving scene drawn in words. Every letter on the screen is
  part of real text from the frame: the headlines, the weather, the next
  days, the song and the For you lines, in rows like a page. The scene does
  not pick the letters, it lights them: where the scene is bright the words
  are white and heavy, where it is dark they are dim. The clock says the time
  and the date, so the words leave those out (each thing once).

  Each page carries its own copy of this file (tools/letter_themes.py), the
  way the Future themes carry future.js, so neither TV's server needs a new
  file. Load it after frame.js, then call it once:

    Letters.run({
      scene: `vec3 scene(vec2 p) { ... }`,
      ...options
    })

  scene   GLSL for one function, vec3 scene(vec2 p): the colour of the scene
          at p. p.x runs from 0 at the left to uA at the right (uA is the
          screen's width over its height), p.y from 0 at the foot to 1 at the
          top. uT is the time in seconds. h2(p), noise(p) and fbm(p) are there
          to use. Keep the scene moving: Chris wants it always moving.
  lo, hi, gamma   how the scene's brightness becomes the words' brightness:
          below lo a word is at its dimmest, at hi it is white (0.25, 0.97, 1.5)
  floor   the dimmest a word goes, so the darkest place still reads ([.17,.21,.26])
  sat     how strongly the words wear the scene's colour (1.5)
  bg      each letter's cell is the scene's colour times this (0.10)
  stage   the colour behind everything ('#0d141b')
  ink     the clock's colour ('#eef3f7'); shadow its soft glow
  clock   CSS for where the clock stands on the 1920x1080 stage
  cols    letters across the screen (200; Chris, 2026-11-22: "more zoomed out
          ... more characters on the screen")

  ?lab shows a small panel (H hides it).
*/
(function () {
  const VERT = `#version 300 es
void main(){ vec2 p = vec2((gl_VertexID<<1)&2, gl_VertexID&2); gl_Position = vec4(p*2.-1., 0, 1); }`;

  const HEAD = `#version 300 es
precision highp float;
uniform vec2 uRes; uniform float uT; uniform float uA;
out vec4 o;
float h2(vec2 p){ return fract(sin(dot(p, vec2(127.1,311.7)))*43758.5453); }
float noise(vec2 p){ vec2 i=floor(p), f=fract(p); vec2 u=f*f*(3.-2.*f);
  return mix(mix(h2(i),h2(i+vec2(1,0)),u.x), mix(h2(i+vec2(0,1)),h2(i+1.),u.x), u.y); }
float fbm(vec2 p){ float v=0., a=.5; for(int i=0;i<6;i++){ v+=a*noise(p); p=mat2(1.6,1.2,-1.2,1.6)*p; a*=.5; } return v; }
`;

  const tail = o => `
uniform float uLo, uHi, uGamma;
void main(){
  vec2 p = vec2(gl_FragCoord.x / uRes.x * uA, gl_FragCoord.y / uRes.y);
  vec3 c = clamp(scene(p), 0., 1.);
  float l = dot(c, vec3(0.299,0.587,0.114));
  o = vec4(c, pow(clamp((l - uLo) / (uHi - uLo), 0., 1.), uGamma));
}`;

  const DRAW = `#version 300 es
precision highp float;
uniform sampler2D uScene; uniform sampler2D uAtlas; uniform highp usampler2D uText;
uniform vec2 uCell; uniform float uN; uniform vec2 uGrid; uniform float uPop;
uniform vec3 uFloor; uniform float uSat; uniform float uBg;
out vec4 o;
void main(){
  vec2 cell = floor(gl_FragCoord.xy / uCell);
  vec2 local = fract(gl_FragCoord.xy / uCell);
  ivec2 ic = ivec2(min(cell, uGrid - 1.));
  vec4 s = texelFetch(uScene, ic, 0);
  float idx = float(texelFetch(uText, ic, 0).r);
  float reg = texture(uAtlas, vec2((idx + local.x) / uN, local.y * 0.5)).r;
  float bold = texture(uAtlas, vec2((idx + local.x) / uN, 0.5 + local.y * 0.5)).r;
  float m = mix(reg, bold, smoothstep(0.35, 0.7, s.a));
  // Bright scene lights the words; the dark leaves them dim, never gone.
  float g = dot(s.rgb, vec3(0.299,0.587,0.114));
  vec3 hue = mix(vec3(g), s.rgb, uSat);
  vec3 ink = min(hue * mix(1.1, 0.22 + 1.2*s.a, uPop) + 0.02, vec3(1.));
  ink = max(ink, uFloor);
  vec3 bg = s.rgb * mix(0.55, uBg, uPop);
  o = vec4(mix(bg, ink, m), 1.);
}`;

  // ---------- the words ----------
  const CHARS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;'\"!?&%°·/-()$+#@*";
  const CODE = new Map([...CHARS].map((c, i) => [c, i]));
  // Curly quotes and long dashes in a headline become plain ones the font picture has.
  const chr = (...n) => new RegExp('[' + String.fromCharCode(...n) + ']', 'g');
  const SINGLE = chr(0x2018, 0x2019), DOUBLE = chr(0x201c, 0x201d), DASHES = chr(0x2013, 0x2014);
  const clean = s => String(s || '').normalize('NFKD').replace(/[̀-ͯ]/g, '')
    .replace(SINGLE, "'").replace(DOUBLE, '"').replace(DASHES, '-').toUpperCase();

  const stories = [];   // the latest headlines first, the last six seen
  function remember(h) {
    if (!h || !h.title) return;
    const i = stories.findIndex(s => s.title === h.title);
    if (i >= 0) stories.splice(i, 1);
    stories.unshift(h);
    stories.length = Math.min(stories.length, 6);
  }

  // The page of text: news first, the weather, the song and For you between
  // stories. The time and date are left out because the clock says them.
  function pageText() {
    const d = Frame.data, w = d.weather || {}, parts = [];
    const fy = (d.forYou || []).filter(x => x && x.title).slice(0, 3)
      .map(x => x.body ? `${x.title}. ${x.body}` : x.title);
    const weather = w.temp != null ? `${w.where || 'West LA'} ${w.temp}° ${w.sky || ''}${w.low != null ? ', low ' + w.low + '°' : ''}` : '';
    const days = Frame.daysLine ? Frame.daysLine({ sep: ' · ' }) : '';
    const song = d.music && d.music.track ? `Now playing ${d.music.track} by ${d.music.artist}` : '';
    const extras = [weather, days, ...fy, song].filter(Boolean);
    // The TV sends the story on show and the three after it; an older TV
    // sends one at a time, so the last six seen stand in.
    const sent = (d.headlines || []).filter(h => h && h.title);
    const list = sent.length ? sent : stories.length ? stories : [d.headline].filter(Boolean);
    // Every story and every line of the day shows at least once, taking turns.
    const n = Math.max(list.length, extras.length);
    for (let i = 0; i < n; i++) {
      const s = list[i % list.length];
      if (s) parts.push(`${s.source ? s.source + ': ' : ''}${s.title}`);
      if (extras.length) parts.push(extras[i % extras.length]);
    }
    return clean(parts.join(' · ') + ' · ');
  }

  // Lay the text out in rows, breaking only between words, and repeat it to
  // fill the screen. Row 0 is the top row. The screensaver draws a theme 12
  // pixels past each edge of the screen (so its minute step never shows an
  // edge), so the words keep one column clear at each side, or a row would
  // start "ATTS" for "WATTS".
  function layoutText(cols, rows) {
    const words = pageText().split(/\s+/).filter(Boolean);
    const grid = new Uint8Array(cols * rows);
    const side = 1, inner = cols - 2 * side;
    let r = 0, c = 0, k = 0, guard = 0;
    while (words.length && r < rows && guard++ < 200000) {
      const w = words[k++ % words.length];
      if (w.length > inner) continue;
      if (c + w.length > inner) { r++; c = 0; if (r >= rows) break; }
      for (let i = 0; i < w.length; i++) grid[r * cols + side + c + i] = CODE.get(w[i]) ?? 0;
      c += w.length + 1;
      if (c >= inner) { r++; c = 0; }
    }
    return grid;
  }

  // ---------- the font picture: a regular row and a bold row ----------
  // Geist Mono, the same on both TVs (the bedroom has Menlo, the P3 does not).
  const FONT = '"Geist Mono", Menlo, Consolas, ui-monospace, monospace';
  const GW = 24, GH = 40;
  function buildAtlas() {
    const a = document.createElement('canvas'); a.width = GW * CHARS.length; a.height = GH * 2;
    const g = a.getContext('2d');
    g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#fff';
    [500, 700].forEach((wt, row) => {
      g.font = `${wt} ${GH * 0.72}px ${FONT}`;
      [...CHARS].forEach((ch, i) => g.fillText(ch, i * GW + GW / 2, row * GH + GH / 2 + 1));
    });
    return a;
  }

  function run(o = {}) {
    const opt = Object.assign({ lo: .25, hi: .97, gamma: 1.5, floor: [.17, .21, .26], sat: 1.5, bg: .10,
      stage: '#0d141b', ink: '#eef3f7', shadow: 'rgba(13,20,27,.9)', clock: 'left:120px;top:96px', cols: 200, pop: .85 }, o);
    const lab = new URLSearchParams(location.search).has('lab');

    const css = document.createElement('style');
    css.textContent = `
.fr-stage{background:${opt.stage}}.fr-cards{display:none}.fr-shade{display:none}
.fr-top{left:auto;top:auto;${opt.clock};text-shadow:0 0 48px ${opt.shadow},0 0 12px ${opt.shadow}}
.fr-clock{font-family:"Geist","Helvetica Neue",Arial,sans-serif;font-size:200px;font-weight:700;letter-spacing:-.06em;line-height:.84;color:${opt.ink}}
.fr-ampm{font-family:"Geist","Helvetica Neue",Arial,sans-serif;font-size:40px;font-weight:700;letter-spacing:-.02em;text-transform:lowercase;color:${opt.ink};margin-left:14px}
.fr-date{font-family:"Geist","Helvetica Neue",Arial,sans-serif;font-size:40px;font-weight:700;letter-spacing:-.02em;text-transform:lowercase;color:${opt.ink};margin-top:22px}
#lt-panel{position:fixed;top:16px;right:16px;width:200px;padding:12px 14px;z-index:10;background:rgba(240,244,248,.86);border:1px solid rgba(11,56,80,.18);border-radius:12px;color:#0b3850;font:13px/1.4 -apple-system,system-ui,sans-serif;transition:opacity .2s,transform .2s}
#lt-panel.hidden{opacity:0;transform:translateY(-6px);pointer-events:none}
#lt-panel .row{display:flex;align-items:center;justify-content:space-between;margin:6px 0;gap:8px}
#lt-panel input{width:100px}
#lt-panel button{width:100%;margin-top:6px;padding:6px;border-radius:8px;border:1px solid rgba(11,56,80,.25);background:#fff;color:#0b3850;font:inherit;cursor:pointer}`;
    document.head.append(css);
    if (Frame.face) Frame.face({ family: 'Geist', weight: 700, style: 'normal' });

    const scene = Frame.stage.querySelector('.fr-scene');
    const cv = document.createElement('canvas');
    scene.appendChild(cv);
    const gl = cv.getContext('webgl2', { antialias: false, alpha: false, preserveDrawingBuffer: true });
    if (!gl) throw new Error('A word theme needs WebGL2');

    if (lab) {
      const p = document.createElement('div'); p.id = 'lt-panel';
      p.innerHTML = `<div class="row"><label>Size</label><input id="lt-cols" type="range" min="80" max="240" step="4" value="${opt.cols}"></div>
        <div class="row"><label>Pop</label><input id="lt-pop" type="range" min="0" max="1" step="0.05" value="${opt.pop}"></div>
        <button id="lt-story">Next story</button>`;
      document.body.appendChild(p);
      p.querySelector('#lt-cols').oninput = e => { opt.cols = +e.target.value; layout(); };
      p.querySelector('#lt-pop').oninput = e => { opt.pop = +e.target.value; };
      p.querySelector('#lt-story').onclick = () => Frame.nextStory();
      addEventListener('keydown', e => { if (e.key === 'h' || e.key === 'H') p.classList.toggle('hidden'); });
    }

    function sh(type, src) { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }
    function prog(fs) { const p = gl.createProgram(); gl.attachShader(p, sh(gl.VERTEX_SHADER, VERT)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(p);
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
      for (let i = 0; i < n; i++) { const a = gl.getActiveUniform(p, i); u[a.name] = gl.getUniformLocation(p, a.name); }
      return { p, u }; }
    const P1 = prog(HEAD + opt.scene + tail(opt)), P2 = prog(DRAW);
    gl.bindVertexArray(gl.createVertexArray());

    function tex(filter) {
      const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    }
    const atlasTex = tex(gl.LINEAR), sceneTex = tex(gl.NEAREST), textTex = tex(gl.NEAREST);
    const fbo = gl.createFramebuffer();
    function uploadAtlas() {
      gl.bindTexture(gl.TEXTURE_2D, atlasTex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, buildAtlas());
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    }
    uploadAtlas();
    if (document.fonts) Promise.all([document.fonts.load('500 28px "Geist Mono"'), document.fonts.load('700 28px "Geist Mono"')])
      .then(uploadAtlas, () => {});

    let W = 0, H = 0, cols = 0, rows = 0, cellW = 0, cellH = 0;
    let shown = null, target = null, flipStart = -1, settle = null;
    const FLIP_S = 1.4;
    function layout() {
      // Draw at the screen's own pixels: 3840 wide on a 4K TV, never more.
      const k = Math.min(Frame.pixels(1920, 1080, cv), 2);
      W = cv.width = Math.round(1920 * k); H = cv.height = Math.round(1080 * k);
      cols = opt.cols; cellW = W / cols; cellH = cellW * (GH / GW) * 0.92; rows = Math.ceil(H / cellH);
      gl.bindTexture(gl.TEXTURE_2D, sceneTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, cols, rows, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, sceneTex, 0);
      shown = null; refreshText(false);
    }
    function uploadText(grid) {
      // Texture row 0 is the bottom of the screen; the grid's row 0 is the top.
      const flipped = new Uint8Array(cols * rows);
      for (let r = 0; r < rows; r++) flipped.set(grid.subarray(r * cols, (r + 1) * cols), (rows - 1 - r) * cols);
      gl.bindTexture(gl.TEXTURE_2D, textTex);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8UI, cols, rows, 0, gl.RED_INTEGER, gl.UNSIGNED_BYTE, flipped);
    }
    function refreshText(animate) {
      target = layoutText(cols, rows);
      if (!animate || !shown || shown.length !== target.length) { shown = target.slice(); uploadText(shown); return; }
      settle = new Float32Array(target.length);
      for (let i = 0; i < target.length; i++) settle[i] = shown[i] === target[i] ? -1 : Math.random() * FLIP_S;
      flipStart = performance.now() / 1000;
    }
    addEventListener('resize', layout);

    Frame.onData((d, changed) => {
      if (changed.has('headline')) remember(d.headline);
      if (['headline', 'headlines', 'weather', 'music', 'forYou'].some(p => changed.has(p))) refreshText(!!shown);
    });
    layout();

    Frame.loop(t => {
      // A story arriving: changed letters flip through random ones, then settle.
      if (flipStart >= 0) {
        const e = performance.now() / 1000 - flipStart;
        const frame = new Uint8Array(target.length);
        for (let i = 0; i < target.length; i++)
          frame[i] = settle[i] < 0 || e >= settle[i] ? target[i] : 1 + Math.floor(Math.random() * (CHARS.length - 1));
        uploadText(frame);
        if (e > FLIP_S) { flipStart = -1; shown = target.slice(); }
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, cols, rows);
      gl.useProgram(P1.p);
      gl.uniform2f(P1.u.uRes, cols, rows); gl.uniform1f(P1.u.uT, t);
      gl.uniform1f(P1.u.uA, (cols * cellW) / (rows * cellH));
      gl.uniform1f(P1.u.uLo, opt.lo); gl.uniform1f(P1.u.uHi, opt.hi); gl.uniform1f(P1.u.uGamma, opt.gamma);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, W, H);
      gl.useProgram(P2.p);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, sceneTex); gl.uniform1i(P2.u.uScene, 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, atlasTex); gl.uniform1i(P2.u.uAtlas, 1);
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, textTex); gl.uniform1i(P2.u.uText, 2);
      gl.uniform2f(P2.u.uCell, cellW, cellH); gl.uniform1f(P2.u.uN, CHARS.length);
      gl.uniform2f(P2.u.uGrid, cols, rows); gl.uniform1f(P2.u.uPop, opt.pop);
      gl.uniform3f(P2.u.uFloor, opt.floor[0], opt.floor[1], opt.floor[2]);
      gl.uniform1f(P2.u.uSat, opt.sat); gl.uniform1f(P2.u.uBg, opt.bg);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    });
  }

  window.Letters = { run };
})();
