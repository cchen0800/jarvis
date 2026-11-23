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
  video   a clip to light the words from, instead of a scene drawn in code
          (Chris, 2026-11-22: Letter clouds should "match the under the sky
          theme photo as closely as possible"). The scene then calls pic(p)
          for the clip's colour at p, filling the screen. The clip plays and
          each round fades into the next over fade seconds (3). image is a
          still to show until the clip's first frame is ready.
  photo   true: the clip itself fills the screen, sharp, behind the words, and
          the words take a tone that stands out from it (light on the sky,
          navy on the bright cloud). bg then dims the clip; inkAlpha is how
          strong the words are (0.6); contrast stretches the clip (1).
  symbols the share of letters that turn into a symbol for a moment (0, off).
          Chris, 2026-11-23: "make the letters change more, incorporate more
          symbols, give it a super cool look". Each one flickers through
          symbols flicker times a second (7), then turns back into its letter.
  sweep   seconds for one band of symbols to cross the screen (0, none). Match
          it to the scene's own sweep of light, and the light seems to decode
          the words as it passes. symInk is the symbols' tint on the sky.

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
uniform sampler2D uPicA, uPicB; uniform float uMix, uPhoto, uInk, uCon;
uniform float uT, uA, uSym, uSym0, uSymN, uFlick, uSweep; uniform vec3 uSymInk;
out vec4 o;
// A whole-number hash: steady over hours, where sin() of a big number is not.
float hu(uvec3 v){ v = v * 1664525u + 1013904223u; v.x += v.y*v.z; v.y += v.z*v.x; v.z += v.x*v.y;
  v ^= v >> 16u; v.x += v.y*v.z; return float(v.x & 0xffffffu) / 16777216.; }
void main(){
  vec2 cell = floor(gl_FragCoord.xy / uCell);
  vec2 local = fract(gl_FragCoord.xy / uCell);
  ivec2 ic = ivec2(min(cell, uGrid - 1.));
  vec4 s = texelFetch(uScene, ic, 0);
  float idx = float(texelFetch(uText, ic, 0).r);
  // Symbols: a few letters at a time flicker through symbols and back, and
  // a band of them rides the sweep of light across the screen.
  float sym = 0.;
  if (uSym > 0.) {
    uvec2 uc = uvec2(ic);
    float k = floor(uT * uFlick + hu(uvec3(uc, 7u)) * 9.);
    uint ku = uint(k);
    vec2 q = vec2((cell.x + .5) / uGrid.x * uA, (cell.y + .5) / uGrid.y);
    float band = 0.;
    if (uSweep > 0.) {
      float along = dot(q, normalize(vec2(1., .55)));
      float at = fract(uT / uSweep) * (uA + 1.6) - 0.6;
      band = exp(-pow((along - at) / 0.07, 2.)) * 0.75;
    }
    float chance = uSym * (idx > 0.5 ? 1. : 0.35) + band * (idx > 0.5 ? 1. : 0.5);
    if (hu(uvec3(uc, ku)) < chance) {
      idx = uSym0 + floor(hu(uvec3(uc.yx, ku + 101u)) * uSymN);
      sym = 1.;
    }
  }
  float reg = texture(uAtlas, vec2((idx + local.x) / uN, local.y * 0.5)).r;
  float bold = texture(uAtlas, vec2((idx + local.x) / uN, 0.5 + local.y * 0.5)).r;
  float m = mix(reg, bold, smoothstep(0.35, 0.7, s.a));
  // Bright scene lights the words; the dark leaves them dim, never gone.
  float g = dot(s.rgb, vec3(0.299,0.587,0.114));
  vec3 hue = mix(vec3(g), s.rgb, uSat);
  vec3 ink = min(hue * mix(1.1, 0.22 + 1.2*s.a, uPop) + 0.02, vec3(1.));
  ink = max(ink, uFloor);
  ink = mix(ink, uSymInk, sym * 0.7);
  vec3 bg = s.rgb * mix(0.55, uBg, uPop);
  o = vec4(mix(bg, ink, m), 1.);
  if (uPhoto > 0.5) {
    // The clip itself, sharp, behind the words; the words take the tone
    // that stands out from it: light on the sky, navy on the bright cloud.
    vec2 uv = gl_FragCoord.xy / (uGrid * uCell); uv.y = 1. - uv.y;
    vec3 photo = mix(texture(uPicA, uv).rgb, texture(uPicB, uv).rgb, uMix);
    photo = clamp((photo - 0.5) * uCon + 0.5, 0., 1.);
    vec3 light = min(s.rgb * 1.3 + 0.16, vec3(1.));
    vec3 navy = mix(vec3(0.043, 0.22, 0.314), s.rgb * 0.45, 0.25);
    float onCloud = smoothstep(0.74, 0.88, g);
    vec3 word = mix(light, navy, onCloud);
    // A symbol glows in its own tint on the sky and stays navy on the cloud.
    word = mix(word, mix(uSymInk, navy * 0.8, onCloud), sym);
    o = vec4(mix(photo * uBg, word, m * min(1., uInk * (1. + 0.6 * sym))), 1.);
  }
}`;

  // ---------- the words ----------
  // The symbols come after the letters; only a theme with symbols shows them.
  const SYMS = "░▒▓█▀▄▌▐■□▪◆◇○●◢◣◤◥▲▼◀▶╱╲╳┼╋─│═║╬※×÷±≈≠<>{}[]|~^_\\=";
  const TEXT = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;'\"!?&%°·/-()$+#@*";
  const CHARS = TEXT + SYMS;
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
      stage: '#0d141b', ink: '#eef3f7', shadow: 'rgba(13,20,27,.9)', clock: 'left:120px;top:96px', cols: 200, pop: .85,
      symbols: 0, flicker: 7, sweep: 0, symInk: [0.62, 0.95, 1.0] }, o);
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
    // A clip to light the words: two textures, the round playing and the next
    // one fading in. pic(p) samples four points inside each letter's cell,
    // so a big clip shrunk to a few letters does not sparkle.
    const PIC = opt.video || opt.image ? `
uniform sampler2D uPicA, uPicB; uniform float uMix;
vec3 picAt(sampler2D t, vec2 p){
  vec2 uv = vec2(p.x / uA, 1. - p.y), d = 0.25 / uRes;
  return (texture(t, uv + vec2(-d.x,-d.y)).rgb + texture(t, uv + vec2(d.x,-d.y)).rgb
        + texture(t, uv + vec2(-d.x, d.y)).rgb + texture(t, uv + vec2(d.x, d.y)).rgb) * 0.25;
}
vec3 pic(vec2 p){ return mix(picAt(uPicA, p), picAt(uPicB, p), uMix); }
` : '';
    const P1 = prog(HEAD + PIC + opt.scene + tail(opt)), P2 = prog(DRAW);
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
    const picTex = [tex(gl.LINEAR), tex(gl.LINEAR)];
    let clips = [], mixing = 0;
    if (opt.image) {
      const im = new Image();
      im.onload = () => picTex.forEach(t => { gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im); });
      im.src = opt.image;
    }
    if (opt.video) {
      clips = [0, 1].map(() => {
        const v = document.createElement('video');
        v.muted = true; v.playsInline = true; v.preload = 'auto'; v.src = opt.video;
        v.setAttribute('muted', ''); v.setAttribute('playsinline', '');
        return v;
      });
      clips[0].play().catch(() => {});
    }
    window.Letters.clips = () => clips;   // for a look from the console
    // The round playing is clips[0]. Near its end the next one starts and
    // fades in; when the old one ends the two swap places.
    function stepClips() {
      if (!clips.length) return;
      const [a, b] = clips, fade = opt.fade || 3, dur = a.duration;
      if (a.paused && !a.ended && a.readyState >= 2) a.play().catch(() => {});
      mixing = 0;
      if (dur && a.currentTime > dur - fade) {
        if (b.paused) { b.currentTime = 0; b.play().catch(() => {}); }
        mixing = Math.min(1, (a.currentTime - (dur - fade)) / fade);
      }
      if (a.ended || mixing >= 1) { a.pause(); clips = [b, a]; picTex.reverse(); mixing = 0; }
      const show = (v, t) => { if (v.readyState >= 2) { gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, v); } };
      show(clips[0], picTex[0]);
      if (mixing > 0) show(clips[1], picTex[1]);
    }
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
          frame[i] = settle[i] < 0 || e >= settle[i] ? target[i] : 1 + Math.floor(Math.random() * ((opt.symbols ? CHARS : TEXT).length - 1));
        uploadText(frame);
        if (e > FLIP_S) { flipStart = -1; shown = target.slice(); }
      }
      gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, cols, rows);
      gl.useProgram(P1.p);
      gl.uniform2f(P1.u.uRes, cols, rows); gl.uniform1f(P1.u.uT, t);
      gl.uniform1f(P1.u.uA, (cols * cellW) / (rows * cellH));
      if (PIC) {
        stepClips();
        gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, picTex[0]); gl.uniform1i(P1.u.uPicA, 3);
        gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D, picTex[1]); gl.uniform1i(P1.u.uPicB, 4);
        gl.uniform1f(P1.u.uMix, mixing);
        gl.activeTexture(gl.TEXTURE0);
      }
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
      gl.uniform1f(P2.u.uPhoto, opt.photo ? 1 : 0); gl.uniform1f(P2.u.uInk, opt.inkAlpha || 0.6); gl.uniform1f(P2.u.uCon, opt.contrast || 1);
      gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, picTex[0]); gl.uniform1i(P2.u.uPicA, 3);
      gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D, picTex[1]); gl.uniform1i(P2.u.uPicB, 4);
      gl.uniform1f(P2.u.uMix, mixing); gl.activeTexture(gl.TEXTURE0);
      gl.uniform1f(P2.u.uT, t); gl.uniform1f(P2.u.uA, (cols * cellW) / (rows * cellH));
      gl.uniform1f(P2.u.uSym, opt.symbols); gl.uniform1f(P2.u.uSym0, TEXT.length);
      gl.uniform1f(P2.u.uSymN, [...SYMS].length); gl.uniform1f(P2.u.uFlick, opt.flicker);
      gl.uniform1f(P2.u.uSweep, opt.sweep); gl.uniform3f(P2.u.uSymInk, ...opt.symInk);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    });
  }

  window.Letters = { run };
})();
