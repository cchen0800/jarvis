/*
  Lettering: the clock drawn inside a shader theme's picture, so the
  picture can build it from its own dots, blur it, or heat it.

  Chris, 2026-10-24, from the Gradient Lab (design/gradient-lab.html): "really
  cool text in the background that's gonna serve as the time and the
  weather", then "never make the time that big, rmr this is gonna be on a tv
  and there are other things we are displaying which include the news". So
  the clock keeps the frame's size and place (128 px, top left), and the
  story, weather and song stay words on the page at the foot, as the glow
  themes have them: the TV can read them, so For you steps aside, and the
  frame fades them for the home screen.

  A theme page loads frame.js, then this file, then its own script:

    Lettering({
      clock: {family: 'Archivo Black', weight: 400, size: 128, blur: 10},
      text: {family: 'Space Mono', weight: 700},   // the date and the words
      ink: [28, 28, 33],                           // the words' colour, and the home screen's
      pal: ['c9c7c0', '4fd0ea', ...],              // five colours, mixed in OKLab
      scene: `vec3 scene(){ ... }`,                // GLSL, below
      speed: 1,
    });

  The scene gets, besides what Frame.gl gives (u_time, u_res):
    t r v p   the time, the size, 0..1 across the screen, and the middle as 0
    T(uv)     vec4: r the clock, sharp; g the clock, blurred (by clock.blur
              TV pixels); b the date; a a calm zone round every word on the
              screen, the story at the foot too. All four go to 0 under the
              TV's home screen.
    calm(x)   0..1 from T(uv).a
    pal(x)    the five colours, mixed the way the eye sees them (OKLab)
    h n fbm grain bayer4 box

  The words are painted at the picture's own size, in steps up to 3840 wide,
  so they are as sharp as the picture on a 4K TV ("make the graphics as 4K
  as possible").
*/
(function () {
  const GLSL = `uniform sampler2D u_text;uniform sampler2D u_calm;uniform vec3 u_pal[5];uniform float u_words;
float t;vec2 r;vec2 v;vec2 p;
float h(vec2 q){return fract(sin(dot(q,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 q){vec2 i=floor(q),f=fract(q);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1.,0.)),f.x),mix(h(i+vec2(0.,1.)),h(i+1.),f.x),f.y);}
float fbm(vec2 q){float s=0.,a=.5;for(int i=0;i<5;i++){s+=a*n(q);q=q*2.03+vec2(1.7,9.2);a*=.5;}return s;}
vec3 srgb(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
vec3 lab(vec3 c){float l=c.x+.3963377774*c.y+.2158037573*c.z,m=c.x-.1055613458*c.y-.0638541728*c.z,s=c.x-.0894841775*c.y-1.291485548*c.z;l=l*l*l;m=m*m*m;s=s*s*s;
 return srgb(vec3(4.0767416621*l-3.3077115913*m+.2309699292*s,-1.2684380046*l+2.6097574011*m-.3413193965*s,-.0041960863*l-.7034186147*m+1.707614701*s));}
vec3 pal(float x){x=clamp(x,0.,1.)*4.;vec3 c=u_pal[0];for(int i=0;i<4;i++)c=mix(c,u_pal[i+1],clamp(x-float(i),0.,1.));return lab(c);}
vec4 T(vec2 uv){return vec4(texture2D(u_text,uv).rgb,texture2D(u_calm,uv).r)*u_words;}
float calm(vec4 x){return smoothstep(.03,.22,x.a);}
float grain(float k){return (h(floor(gl_FragCoord.xy)+fract(t*7.)*91.)-.5)*k;}
float bayer2(vec2 a){a=floor(a);return fract(dot(a,vec2(.5,a.y*.75)));}
float bayer4(vec2 a){return bayer2(.5*a)*.25+bayer2(a);}
float box(vec2 q,vec2 b,float k){q=abs(q)-b+k;return length(max(q,0.))+min(max(q.x,q.y),0.)-k;}
`;
  const MAIN = `
void main(){t=u_time;r=u_res;v=gl_FragCoord.xy/r;p=(v-.5)*vec2(r.x/r.y,1.);gl_FragColor=vec4(scene(),1.);}`;

  // The words follow the picture's size in these steps.
  const STEPS = [1280, 1920, 2560, 3840];
  const CLOCK_X = 96, CLOCK_Y = 72;   // the frame's own clock (frame.css, .fr-top)

  function oklab(hex) {
    const [R, G, B] = [0, 2, 4].map(i => parseInt(hex.substr(i, 2), 16) / 255)
      .map(u => u <= .04045 ? u / 12.92 : ((u + .055) / 1.055) ** 2.4);
    const l = Math.cbrt(.4122214708 * R + .5363325363 * G + .0514459929 * B);
    const m = Math.cbrt(.2119034982 * R + .6806995451 * G + .1073969566 * B);
    const s = Math.cbrt(.0883024619 * R + .2817188376 * G + .6299787005 * B);
    return [.2104542553 * l + .793617785 * m - .0040720468 * s,
            1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
            .0259040371 * l + .7827717662 * m - .808675766 * s];
  }

  const canvas2d = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };

  const ctx2d = c => c.getContext('2d', {willReadFrequently: true});

  // One pass of a running average, along rows (step 1) or columns (step w).
  function average(a, b, w, h, r, along) {
    const n = along === 'x' ? w : h, lines = along === 'x' ? h : w, step = along === 'x' ? 1 : w, k = 1 / (2 * r + 1);
    for (let j = 0; j < lines; j++) {
      const o = along === 'x' ? j * w : j, at = i => a[o + Math.min(n - 1, Math.max(0, i)) * step];
      let sum = 0;
      for (let i = -r; i <= r; i++) sum += at(i);
      for (let i = 0; i < n; i++) { b[o + i * step] = sum * k; sum += at(i + r + 1) - at(i - r); }
    }
  }
  // Blur what draw(ctx, scale) paints, white on black, by px (as CSS blur
  // does), and add it to one colour channel of dst, inside the box
  // [x, y, w, h] in dst pixels (all of dst when there is none). The blur is
  // three running averages each way, in plain code. Chrome's canvas blur
  // would do, but WebKit (the bedroom TV) ignored it, and stretched a small
  // copy back with no smoothing, so the blurred clock came out sharp and to
  // the side: a ghost of the minutes in Bokeh.
  const pads = {};
  function soft(dst, draw, S, px, channel, area) {
    const pad = pads[dst.width + 'x' + dst.height] ||= canvas2d(dst.width, dst.height), p = ctx2d(pad);
    p.globalCompositeOperation = 'source-over'; p.fillStyle = '#000'; p.fillRect(0, 0, pad.width, pad.height);
    p.globalCompositeOperation = 'lighter';
    draw(p, S);
    let [x0, y0, w, h] = area || [0, 0, dst.width, dst.height];
    x0 = Math.max(0, Math.floor(x0)); y0 = Math.max(0, Math.floor(y0));
    w = Math.min(dst.width - x0, Math.ceil(w)); h = Math.min(dst.height - y0, Math.ceil(h));
    if (w <= 0 || h <= 0) return;
    const src = p.getImageData(x0, y0, w, h).data, a = new Float32Array(w * h), b = new Float32Array(w * h);
    for (let i = 0; i < a.length; i++) a[i] = src[i * 4];
    const r = Math.max(1, Math.round(px));
    for (let pass = 0; pass < 3; pass++) { average(a, b, w, h, r, "x"); average(b, a, w, h, r, "y"); }
    const x = ctx2d(dst), out = x.getImageData(x0, y0, w, h), d = out.data;
    for (let i = 0; i < a.length; i++) d[i * 4 + channel] = Math.min(255, d[i * 4 + channel] + a[i]);
    x.putImageData(out, x0, y0);
  }

  window.Lettering = function (o) {
    const ink = o.ink || [28, 28, 33], rgb = `rgb(${ink.join(', ')})`;
    const css = document.createElement('style');
    css.textContent = `
:root{--ink:${rgb};--muted:rgb(${ink.join(' ')} / .68);--shade:none;--ui-font:"${o.text.family}",ui-sans-serif,system-ui,sans-serif}
.fr-top,.fr-cards{display:none}
.lt-words{position:absolute;left:96px;bottom:80px;max-width:1080px;display:flex;flex-direction:column;gap:20px;
  color:var(--ink);font-family:var(--ui-font);font-weight:${o.text.weight}}
.lt-story{display:flex;flex-direction:column;gap:10px;transition:opacity .9s ease,transform .9s ease}
.lt-story.out{opacity:0;transform:translateY(16px)}
.lt-src{font-size:17px;letter-spacing:.18em;text-transform:uppercase;color:var(--muted)}
.lt-title{font-size:42px;line-height:1.16;letter-spacing:-.01em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.lt-wx,.lt-np{font-size:22px;letter-spacing:.02em;color:var(--muted)}
.lt-np:empty{display:none}
.fr-home .lt-words{display:none}`;
    document.head.append(css);

    // The picture: drawn at 960x540, then at the screen's own pixels (Frame.gl).
    const c = document.createElement('canvas');
    c.width = 960; c.height = 540;
    Frame.scene.append(c);
    Frame.fps = 30;
    const s = Frame.gl(c, GLSL + o.scene + MAIN);
    s.set('u_words', 1);
    const gl = s.gl;
    gl.uniform3fv(gl.getUniformLocation(s.prog, 'u_pal'), new Float32Array(o.pal.flatMap(oklab)));

    // The words at the foot: the story, the weather with the next four days, the song.
    const box = document.createElement('div');
    box.className = 'lt-words';
    box.innerHTML = '<div class="lt-story"><div class="lt-src"></div><div class="lt-title"></div></div><div class="lt-wx"></div><div class="lt-np"></div>';
    Frame.overlay.append(box);
    const story = box.querySelector('.lt-story'), src = box.querySelector('.lt-src'), title = box.querySelector('.lt-title');

    // The clock and the date, in the texture's own pixels (S per TV pixel).
    const font = (x, f, px, track, S) => {
      x.font = `${f.style || 'normal'} ${f.weight} ${(px * S).toFixed(2)}px "${f.family}", sans-serif`;
      if ('letterSpacing' in x) x.letterSpacing = ((track || 0) * px * S).toFixed(2) + 'px';
    };
    const now = () => {
      const d = new Date();
      return {time: (d.getHours() % 12 || 12) + ':' + String(d.getMinutes()).padStart(2, '0'),
              date: d.toLocaleDateString('en-US', {weekday: 'long', month: 'long', day: 'numeric'})};
    };
    function clockAt(x, w, S, colour) {
      const k = o.clock;
      font(x, k, k.size, k.track, S);
      // The digits' height, from all ten so it never moves with the minute.
      // A face still loading can measure near nothing (headless Chrome did,
      // and the clock rose off the top), so a height under half the size is
      // not believed.
      const tall = x.measureText('0123456789').actualBoundingBoxAscent;
      const up = (tall > k.size * S * .5 ? tall : k.size * S * .72) / S;
      x.textAlign = 'left'; x.textBaseline = 'alphabetic'; x.fillStyle = colour;
      x.fillText(w.time, CLOCK_X * S, (CLOCK_Y + up) * S);
      wide = x.measureText(w.time).width / S;
      return CLOCK_Y + up;
    }
    function dateAt(x, w, S, colour, below) {
      font(x, o.text, 26, .02, S);
      x.textAlign = 'left'; x.textBaseline = 'top'; x.fillStyle = colour;
      x.fillText(w.date, CLOCK_X * S, (below + 22) * S);
    }
    // Where the words at the foot stand, line by line, in TV pixels.
    function lines() {
      const st = Frame.stage.getBoundingClientRect(), k = 1920 / (st.width || 1920), out = [];
      const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      for (let node = walk.nextNode(); node; node = walk.nextNode()) {
        if (!node.textContent.trim()) continue;
        range.selectNodeContents(node);
        for (const r of range.getClientRects()) out.push([(r.left - st.left) * k, (r.top - st.top) * k, r.width * k, r.height * k]);
      }
      return out;
    }

    let text = null, calm = null, step = 0, below = CLOCK_Y + o.clock.size * .72, wide = o.clock.size * 3;
    function paint() {
      const W = step, H = Math.round(W * 9 / 16), S = W / 1920, w = now();
      if (!text || text.width !== W) { text = canvas2d(W, H); calm = canvas2d(W / 4, Math.round(H / 4)); }
      const x = ctx2d(text);
      x.globalCompositeOperation = 'source-over'; x.fillStyle = '#000'; x.fillRect(0, 0, W, H);
      x.globalCompositeOperation = 'lighter';
      below = clockAt(x, w, S, '#f00');
      dateAt(x, w, S, 'rgba(0,0,255,.8)', below);
      // The blurred clock goes in green, worked out round the clock alone.
      const m = o.clock.blur * 3 + 8;
      soft(text, (y, k) => clockAt(y, w, k, '#fff'), S, o.clock.blur * S, 1,
        [(CLOCK_X - m) * S, (CLOCK_Y - m) * S, (wide + 2 * m) * S, (below - CLOCK_Y + 2 * m) * S]);
      s.texture('u_text', text);
      paintCalm();
    }
    function paintCalm() {
      if (!calm) return;
      const W = calm.width, S = W / 1920, w = now(), z = ctx2d(calm);
      z.globalCompositeOperation = 'source-over'; z.fillStyle = '#000'; z.fillRect(0, 0, W, calm.height);
      const where = lines();
      soft(calm, (y, k) => {
        clockAt(y, w, k, '#fff');
        dateAt(y, w, k, '#fff', below);
        y.fillStyle = '#fff';
        for (const [l, t, wd, ht] of where) y.fillRect(l * k, (t + ht * .15) * k, wd * k, ht * .7 * k);
      }, S, 24 * S, 0);
      s.texture('u_calm', calm);
    }

    // The words fade with the frame's, as the home screen comes and goes.
    let shown = 1, want = 1, lastAt = 0;
    const quick = () => matchMedia('(prefers-reduced-motion: reduce)').matches || Frame.still !== null;
    let swap = null;
    const tell = hd => { src.textContent = [hd.source, hd.ago].filter(Boolean).join(' · '); title.textContent = hd.title || ''; };
    Frame.onData((data, changed) => {
      if (changed.has('home')) { want = Frame.home ? 0 : 1; if (quick()) shown = want; }
      if (changed.has('headline') && data.headline) {
        if (!title.textContent) tell(data.headline);
        else {
          // The old story sinks away and the new one rises in its place.
          story.classList.add('out');
          clearTimeout(swap);
          swap = setTimeout(() => { tell(data.headline); story.classList.remove('out'); setTimeout(paintCalm, 950); }, 900);
        }
      }
      if (changed.has('weather')) {
        const wx = data.weather || {}, days = Frame.daysLine({n: 4});
        box.querySelector('.lt-wx').textContent = [wx.temp != null ? Math.round(wx.temp) + '° ' + (wx.sky || '') : '', days].filter(Boolean).join('   ·   ');
      }
      if (changed.has('music')) {
        const m = data.music;
        box.querySelector('.lt-np').textContent = m && m.track ? '♪ ' + m.track + (m.artist ? ' · ' + m.artist : '') : '';
      }
      if (step) requestAnimationFrame(paintCalm);
    });
    Frame.onMinute(() => { if (step) paint(); });
    if (window.ResizeObserver) new ResizeObserver(() => { if (step) paintCalm(); }).observe(box);

    // The TV's home screen wears the clock's face and ink.
    const face = {family: o.clock.family, weight: String(o.clock.weight), style: o.clock.style || 'normal', color: rgb};
    Frame.face({...face}, {family: o.text.family, weight: String(o.text.weight), style: 'normal', color: rgb});
    const faces = [`${face.style} ${face.weight} 64px "${face.family}"`, `normal ${o.text.weight} 64px "${o.text.family}"`];
    Promise.all(faces.map(f => document.fonts.load(f, '0123456789: AaMondayOctober').catch(() => {})))
      .then(() => { if (step) paint(); });

    const at = Number(new URLSearchParams(location.search).get('at') || 0);
    Frame.loop((t, dt) => {
      const goal = STEPS.find(k => k >= c.width) || STEPS[STEPS.length - 1];
      if (goal !== step) { step = goal; paint(); }
      if (shown !== want) {
        const pace = (want ? 620 : 380) / 1000, gap = lastAt ? Math.min(.1, dt || .033) : .033;
        shown = want > shown ? Math.min(want, shown + gap / pace) : Math.max(want, shown - gap / pace);
      }
      lastAt = t;
      s.set('u_words', shown * shown * (3 - 2 * shown));
      s.draw(t * (o.speed || 1) + (o.offset || 0) + at);
    });
    return s;
  };
})();
