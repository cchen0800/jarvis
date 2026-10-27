/*
  Soft knots (99-soft-knots): three of the same soft knot in Puff flower's
  look. Chris, 2026-10-26, with a picture of a pale blue clay knot: "lets
  make another theme like this with another chiller gradient in the
  background that works the living room p3 lights", then "three of these
  exact knots, one in frame two that look too big for the frame", and "they
  are all the same size". On 2026-10-27: "make this the same color and exact
  style of the rose ... i like this style and want to make variations of
  the flower like this knot".

  The knots are real 3D models (a mesh), not a shader that searches every
  pixel for the shape the way Puff flower does. The living room PC drew Puff
  flower at only 1195x672; a mesh costs it little, so the knots stay sharp
  at the screen's own pixels.

  The knot is an overhand knot: a trefoil cut open at one lobe, its two ends
  drawn out. One end is rounded and the other is cut open, so you see that
  the tube is hollow, as in his picture. Each knot wears the flower's ten
  colours (bloomTone() in tools/bloom_look.glsl): they run along the tube
  from the rounded end to the open one and slide on, as a colour climbs the
  flower's stem.

  tools/glow_themes.py writes this file into the theme's page.
  Knots.start(glsl, clock) draws them in a canvas of their own over the
  theme's ground. glsl is the frame's shared shader code with the Bloom look
  in it; clock(t) turns the frame's time into seconds of the hour, the clock
  the lamps keep. Every motion's period divides an hour, so the hour
  starting again is not seen.
*/
(function () {
  const TAU = Math.PI * 2;
  const KNOT = {
    gap: .9,        // half the lobe cut away to open the knot, in the trefoil's turn
    push: .3,       // how far the two ends are drawn out, down and apart
    lobe: .12,      // one lobe a little bigger than the others, as in his knot
    deep: 2,        // how deep the knot is, front to back
    tube: .66,      // the tube's radius (the closest two strands pass is 1.44)
    wall: .74,      // the hollow end's inside, as a share of the tube's radius
    hollow: 1.3,    // how far into the tube the hollow end can be seen
  };
  const ALONG = 560, AROUND = 72, CAP = 14, LIP = 8, INSIDE = 22;
  // How the knots change shape. Chris, 2026-10-27: "have the knots kind of
  // morph shape a little more ... bulging or twisting". Bulges travel down
  // each tube from the rounded end; the tube's round is a little oval, and
  // the oval turns along the tube and over time, so the tube looks twisted
  // like a soft rope; and the whole knot wrings a little, its top turning
  // one way while its bottom turns the other. A tube grows only as far as
  // the room beside it allows, so two strands never pass through each
  // other. Seconds per round; every one divides an hour.
  const MORPH = {
    bulge: .16, bulges: 2, bulgeEvery: 15,   // a share of the radius; along one knot; seconds
    oval: .1, turns: 2, ovalEvery: 24,       // a share of the radius; along one knot; seconds
    wring: .04, wringEvery: 40,              // radians per unit of height; seconds
  };
  const GROW = (1 + MORPH.bulge) * (1 + MORPH.oval) - 1;
  const CAM = 8;     // the camera's distance; the screen is 2 high where the knots stand
  const FIT = .8;    // a knot's farthest point from its middle, in screen half heights

  // Where each knot stands and how it turns. Screen units: the screen is 2
  // high and 3.56 wide, the middle at 0. The middle knot fits; the left one
  // runs a little off the left edge, low, and the right one a little off the
  // right edge, high, so the clock at the bottom right stays clear. Chris,
  // 2026-10-27: "put more of the other knots in view". They come no closer
  // than about a tenth of a screen height, bulges and all.
  const KNOTS = [
    {x: -1.42, y: -.5, spin: 1.2, way: 1, tilt: .62, turn: .28, ph: 0, hue: .37},
    {x: .02, y: -.04, spin: 3.4, way: -1, tilt: .55, turn: -.22, ph: 2.1, hue: 0},
    {x: 1.45, y: .52, spin: 5.3, way: 1, tilt: .68, turn: .3, ph: 4.2, hue: .71},
  ];
  // Seconds per round of each motion; every one divides an hour.
  const SPIN = 900, TILT = 240, TURN = 300, DRIFT_X = 450, DRIFT_Y = 360;

  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = a => mul(a, 1 / Math.hypot(a[0], a[1], a[2]));

  // The centre line: a trefoil cut open at its bottom lobe. Near the cut the
  // two ends are drawn down and apart, so they hang free of each other.
  function line(n) {
    const T = u => [Math.sin(u) + 2 * Math.sin(2 * u), Math.cos(u) - 2 * Math.cos(2 * u), -KNOT.deep * Math.sin(3 * u)];
    const u0 = Math.PI + KNOT.gap, u1 = 3 * Math.PI - KNOT.gap, out = [];
    for (let i = 0; i <= n; i++) {
      const p = T(u0 + (u1 - u0) * i / n);
      const e = Math.min(i, n - i) / n, w = Math.max(0, 1 - e / .16) ** 2;
      p[1] -= KNOT.push * w;
      p[0] -= Math.sign(i - n / 2) * .5 * w;
      const k = 1 + KNOT.lobe * Math.cos(Math.atan2(p[1], p[0]) - 2.6);
      p[0] *= k; p[1] *= k;
      out.push(p);
    }
    return out;
  }

  // The same line at even steps along its length.
  function even(raw, n) {
    const s = [0];
    for (let i = 1; i < raw.length; i++) s.push(s[i - 1] + Math.hypot(...sub(raw[i], raw[i - 1])));
    const L = s[s.length - 1], out = [];
    for (let k = 0, j = 0; k < n; k++) {
      const want = L * k / (n - 1);
      while (j < raw.length - 2 && s[j + 1] < want) j++;
      const f = (want - s[j]) / (s[j + 1] - s[j] || 1);
      out.push(add(raw[j], mul(sub(raw[j + 1], raw[j]), f)));
    }
    return {pts: out, step: L / (n - 1)};
  }

  // A frame at each point that turns as little as it can along the line, so
  // the tube never twists (the double reflection method).
  function frames(pts) {
    const n = pts.length, T = [];
    for (let i = 0; i < n; i++) T.push(unit(sub(pts[Math.min(n - 1, i + 1)], pts[Math.max(0, i - 1)])));
    let r = unit(cross(T[0], Math.abs(T[0][1]) < .9 ? [0, 1, 0] : [1, 0, 0]));
    const R = [r];
    for (let i = 0; i < n - 1; i++) {
      const v1 = sub(pts[i + 1], pts[i]), c1 = dot(v1, v1);
      const rL = sub(r, mul(v1, 2 / c1 * dot(v1, r))), tL = sub(T[i], mul(v1, 2 / c1 * dot(v1, T[i])));
      const v2 = sub(T[i + 1], tL), c2 = dot(v2, v2);
      r = c2 > 1e-12 ? sub(rL, mul(v2, 2 / c2 * dot(v2, rL))) : rL;
      R.push(r);
    }
    return {T, R, S: R.map((r, i) => cross(T[i], r))};
  }

  // The mesh: rings of points round the line, joined into triangles.
  function build() {
    const {pts, step} = even(line(4000), ALONG);
    // Stand the knot on its middle.
    const lo = [0, 1, 2].map(k => Math.min(...pts.map(p => p[k]))), hi = [0, 1, 2].map(k => Math.max(...pts.map(p => p[k])));
    const mid = lo.map((v, k) => (v + hi[k]) / 2);
    for (const p of pts) { p[0] -= mid[0]; p[1] -= mid[1]; p[2] -= mid[2]; }
    const {T, R, S} = frames(pts);
    const Rt = KNOT.tube, Rin = Rt * KNOT.wall, last = pts.length - 1;
    const pos = [], nrm = [], ao = [], idx = [];
    const along = [], mid3 = [], tan = [], wave = [], free = [], L = last * step;
    // How much each part of the tube may grow before it meets another
    // strand: half the gap to the nearest strand that is not its own
    // neighbour, as a share of the radius, smoothed along the tube.
    const near = pts.map((p, i) => {
      let best = 1e9;
      for (let j = 0; j < pts.length; j++) if (Math.abs(i - j) * step > 3 * Rt) best = Math.min(best, Math.hypot(...sub(p, pts[j])));
      return best;
    });
    const room = near.map((_, i) => {
      let sum = 0, n = 0;
      for (let j = Math.max(0, i - 6); j <= Math.min(last, i + 6); j++) { sum += Math.min(near[j], near[i] + .05); n++; }
      return Math.max(0, Math.min(1, .9 * (sum / n / (2 * Rt) - 1) / GROW));
    });
    let prev = -1;
    // A ring: a centre, the frame there, a radius, and its normal as so
    // much straight out from the line (nr) and so much along it (nt). s is
    // how far along the tube it stands, which picks its colour.
    // centre is the point a ring grows from as the tube bulges.
    function ring(c, i, rad, nr, nt, {shade, join = true, s = i * step, centre = pts[i]} = {}) {
      const at = pos.length / 3;
      for (let k = 0; k < AROUND; k++) {
        const a = TAU * k / AROUND, d = add(mul(R[i], Math.cos(a)), mul(S[i], Math.sin(a)));
        pos.push(...add(c, mul(d, rad)));
        nrm.push(...unit(add(mul(d, nr), mul(T[i], nt))));
        ao.push(shade === undefined ? -1 : shade);
        along.push(s / L);
        mid3.push(...centre); tan.push(...T[i]); free.push(room[i]);
        // Each point's part of the bulge and the oval, worked out once:
        // the shader turns them with the time and needs no sine of its own.
        const b = TAU * MORPH.bulges * s / L, o = 2 * (a - TAU * MORPH.turns * s / L);
        wave.push(Math.sin(b), Math.cos(b), Math.sin(o), Math.cos(o));
      }
      if (join && prev >= 0) for (let k = 0; k < AROUND; k++) {
        const a0 = prev + k, a1 = prev + (k + 1) % AROUND, b0 = at + k, b1 = at + (k + 1) % AROUND;
        idx.push(a0, b0, a1, a1, b0, b1);
      }
      prev = at;
    }
    // The rounded end: a half ball, from its tip to the tube.
    for (let j = CAP; j >= 1; j--) {
      const f = j / CAP * Math.PI / 2;
      ring(sub(pts[0], mul(T[0], Rt * Math.sin(f))), 0, Rt * Math.cos(f), Math.cos(f), -Math.sin(f), {s: -Rt * Math.sin(f), centre: pts[0]});
    }
    // The tube.
    for (let i = 0; i <= last; i++) ring(pts[i], i, Rt, 1, 0);
    // The cut end: a soft rounded lip from the outside to the inside.
    const m = (Rt + Rin) / 2, w = (Rt - Rin) / 2, end = pts[last];
    for (let j = 1; j <= LIP; j++) {
      const f = Math.PI * j / LIP;
      ring(add(end, mul(T[last], w * Math.sin(f))), last, m + w * Math.cos(f), Math.cos(f), Math.sin(f), {shade: 1 - .25 * j / LIP, s: L + w * Math.sin(f), centre: end});
    }
    // The inside of the hollow end, darker the deeper it goes, and the
    // bottom you can just see.
    const deep = Math.min(last, Math.round(KNOT.hollow / step));
    for (let j = 0; j <= INSIDE; j++) {
      const i = last - Math.round(deep * j / INSIDE), f = j / INSIDE;
      ring(pts[i], i, Rin, -1, 0, {shade: .72 * (1 - f) ** 1.6 + .06});
    }
    const bottom = last - deep;
    ring(pts[bottom], bottom, Rin, 0, 1, {shade: .06, join: false});
    ring(pts[bottom], bottom, 0, 0, 1, {shade: .05});

    // Shade where the tube passes close to itself (ambient occlusion),
    // measured once: the knot only turns as a whole, so it never changes.
    const coarse = [];
    for (let i = 0; i <= last; i += 5) coarse.push(pts[i]);
    if (coarse[coarse.length - 1] !== pts[last]) coarse.push(pts[last]);
    const dist = p => {
      let best = 1e9;
      for (let i = 0; i < coarse.length - 1; i++) {
        const a = coarse[i], ab = sub(coarse[i + 1], a), ap = sub(p, a);
        const h = Math.max(0, Math.min(1, dot(ap, ab) / dot(ab, ab)));
        const d = Math.hypot(...sub(ap, mul(ab, h)));
        if (d < best) best = d;
      }
      return best - Rt;
    };
    for (let v = 0; v < ao.length; v++) {
      if (ao[v] >= 0) continue;
      const p = pos.slice(v * 3, v * 3 + 3), n = nrm.slice(v * 3, v * 3 + 3);
      let occ = 0, weight = 1;
      for (let k = 1; k <= 5; k++) {
        const h = .07 + .16 * k;
        occ += (h - Math.min(h, dist(add(p, mul(n, h))))) * weight;
        weight *= .72;
      }
      ao[v] = Math.max(0, Math.min(1, 1 - 1.15 * occ));
    }
    // The farthest any point reaches, grown as far as it may.
    let far = 0;
    for (let v = 0; v < pos.length; v += 3) {
      const c = mid3.slice(v, v + 3), o = sub(pos.slice(v, v + 3), c);
      far = Math.max(far, Math.hypot(...add(c, mul(o, 1 + free[v / 3] * GROW))));
    }
    return {pos: new Float32Array(pos), nrm: new Float32Array(nrm), ao: new Float32Array(ao), s: new Float32Array(along),
      c: new Float32Array(mid3), t: new Float32Array(tan), q: new Float32Array(wave), m: new Float32Array(free),
      idx: new Uint16Array(idx), far, length: L, line: pts, tube: Rt, room, count: idx.length};
  }

  // Rotation matrices, column by column, as WebGL reads them.
  const rx = a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, c, s, 0, -s, c]; };
  const ry = a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 1, 0, s, 0, c]; };
  const rz = a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, -s, c, 0, 0, 0, 1]; };
  const mm = (A, B) => {
    const o = new Array(9);
    for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = A[r] * B[c * 3] + A[3 + r] * B[c * 3 + 1] + A[6 + r] * B[c * 3 + 2];
    return o;
  };

  const f3 = x => x.toFixed(4);
  const VERT = `attribute vec3 a_pos;attribute vec3 a_nrm;attribute float a_ao;attribute float a_s;
attribute vec3 a_c;attribute vec3 a_t;attribute vec4 a_q;attribute float a_m;
uniform mat3 u_rot;uniform vec3 u_off;uniform float u_scale;uniform mat4 u_proj;uniform float u_len;
uniform vec4 u_q;uniform float u_wring;
varying vec3 v_n;varying vec3 v_p;varying float v_ao;varying float v_s;
void main(){
// A bulge travelling down the tube, and an oval round that turns along it:
// the sine and cosine of (place - time), from the point's own (a_q) and the
// frame's (u_q).
float sb=a_q.x*u_q.y-a_q.y*u_q.x,cb=a_q.y*u_q.y+a_q.x*u_q.x;
float so=a_q.z*u_q.w-a_q.w*u_q.z,co=a_q.w*u_q.w+a_q.z*u_q.z;
float g=1.+${f3(MORPH.bulge)}*sb,dg=${f3(MORPH.bulge * TAU * MORPH.bulges)}*cb;
float h=1.+${f3(MORPH.oval)}*co,dhth=${f3(-2 * MORPH.oval)}*so,dhs=${f3(2 * MORPH.oval * TAU * MORPH.turns)}*so;
float k=1.+a_m*(g*h-1.);
vec3 o=a_pos-a_c,p=a_c+o*k,n=a_nrm;float rb=length(o);
// The surface leans where the radius changes, so the light follows it.
if(rb>1e-4){vec3 d=o/rb;
vec3 lean=-(rb*a_m*(dg*h+g*dhs)/u_len)*a_t-(a_m*g*dhth/k)*cross(a_t,d);
n=normalize(n+(dot(n,d)<0.?-1.:1.)*lean);}
// The whole knot wrings: each height turns by its own small angle.
float w=u_wring*p.y,cw=1.-.5*w*w;
p.xz=vec2(cw*p.x+w*p.z,-w*p.x+cw*p.z);n.xz=vec2(cw*n.x+w*n.z,-w*n.x+cw*n.z);
vec3 q=u_rot*(p*u_scale)+u_off;v_p=q;v_n=u_rot*n;v_ao=a_ao;v_s=a_s;
gl_Position=u_proj*vec4(q-vec3(0.,0.,${CAM.toFixed(1)}),1.);}`;

  // Puff flower's look (tools/bloom_look.glsl, in glsl): the flower's ten
  // colours run along the tube from the rounded end to the open one and
  // slide on, so each colour pours out of the hollow end. RUN is how much
  // of the colour loop one knot holds, end to end.
  const RUN = 1.0;
  const FRAG = glsl => `precision highp float;uniform float u_time;uniform vec2 u_res;uniform float u_hue;
${glsl}
// No shape to march here: the mesh carries its own creases (v_ao).
float map(vec3 p){return 1.;}
varying vec3 v_n;varying vec3 v_p;varying float v_ao;varying float v_s;
void main(){t=u_time;r=u_res;v=gl_FragCoord.xy/u_res;
vec3 n=normalize(v_n),rd=normalize(v_p-vec3(0.,0.,${CAM.toFixed(1)}));
vec3 c=bloomTone(v_s*${RUN.toFixed(3)}+u_hue-t*BLOOM_SPEED,n,rd,v_ao);
gl_FragColor=vec4(bloomScreen(c)+grain()*.29,1.);}`;

  // Where a knot stands and how it is turned at s seconds into the hour.
  function pose(q, s) {
    const rot = mm(ry(q.turn + .2 * Math.sin(TAU * s / TURN + q.ph)),
      mm(rx(q.tilt + .14 * Math.sin(TAU * s / TILT + q.ph * 1.3)), rz(q.spin + q.way * TAU * s / SPIN)));
    return {rot, off: [q.x + .035 * Math.sin(TAU * s / DRIFT_X + q.ph), q.y + .03 * Math.sin(TAU * s / DRIFT_Y + q.ph * 1.7), 0]};
  }

  function start(glsl, clock) {
    const F = window.Frame;
    const k = document.createElement('canvas');
    k.className = 'knots';
    F.scene.append(k);
    const still = new URLSearchParams(location.search).has('still');
    const g = k.getContext('webgl', {antialias: true, alpha: true, premultipliedAlpha: true, depth: true, preserveDrawingBuffer: still});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Knots shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    const prog = g.createProgram();
    g.attachShader(prog, compile(g.VERTEX_SHADER, VERT));
    g.attachShader(prog, compile(g.FRAGMENT_SHADER, FRAG(glsl)));
    g.linkProgram(prog);
    if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error('Knots link: ' + g.getProgramInfoLog(prog));
    g.useProgram(prog);
    const mesh = build();
    const attr = (name, data, size) => {
      const b = g.createBuffer();
      g.bindBuffer(g.ARRAY_BUFFER, b);
      g.bufferData(g.ARRAY_BUFFER, data, g.STATIC_DRAW);
      const loc = g.getAttribLocation(prog, name);
      g.enableVertexAttribArray(loc);
      g.vertexAttribPointer(loc, size, g.FLOAT, false, 0, 0);
    };
    attr('a_pos', mesh.pos, 3);
    attr('a_nrm', mesh.nrm, 3);
    attr('a_ao', mesh.ao, 1);
    attr('a_s', mesh.s, 1);
    attr('a_c', mesh.c, 3);
    attr('a_t', mesh.t, 3);
    attr('a_q', mesh.q, 4);
    attr('a_m', mesh.m, 1);
    const ib = g.createBuffer();
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib);
    g.bufferData(g.ELEMENT_ARRAY_BUFFER, mesh.idx, g.STATIC_DRAW);
    const U = name => g.getUniformLocation(prog, name);
    const uRot = U('u_rot'), uOff = U('u_off'), uScale = U('u_scale'), uProj = U('u_proj'), uT = U('u_time'), uR = U('u_res'), uHue = U('u_hue'), uLen = U('u_len'), uQ = U('u_q'), uWring = U('u_wring');
    const scale = FIT / mesh.far;
    g.enable(g.DEPTH_TEST);

    // The screen's own pixels. A TV whose graphics fall below about 23
    // frames a second gets the knots a fifth smaller, again if need be, and
    // never under half: a safety net, since a mesh this size is light work.
    let quality = 1, ema = 0, last = 0, judged = 0;
    const born = performance.now();
    function size() {
      const now = performance.now();
      if (last && now - last < 500) ema = ema ? ema * .9 + (now - last) * .1 : now - last;
      last = now;
      if (!still && now - born > 3000 && now - judged > 1500) {
        judged = now;
        if (ema > Math.max(1000 / F.fps, 34) * 1.3 && quality > .5) { quality = Math.max(.5, quality * .8); ema = 0; }
      }
      const px = F.pixels(1920, 1080, k) * quality, w = Math.round(1920 * px), h = Math.round(1080 * px);
      if (k.width !== w || k.height !== h) { k.width = w; k.height = h; document.documentElement.dataset.knots = w + 'x' + h; }
    }
    function draw(t) {
      size();
      const s = clock(t), W = k.width, H = k.height;
      g.viewport(0, 0, W, H);
      g.clearColor(0, 0, 0, 0);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      // A narrow lens: the screen is 2 high at the knots, CAM away.
      const f = CAM, a = W / H, near = CAM - 3, far = CAM + 3;
      g.uniformMatrix4fv(uProj, false, [f / a, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0]);
      g.uniform1f(uT, s);
      g.uniform2f(uR, W, H);
      g.uniform1f(uScale, scale);
      g.uniform1f(uLen, mesh.length);
      const b = TAU * s / MORPH.bulgeEvery, o = 2 * TAU * s / MORPH.ovalEvery;
      g.uniform4f(uQ, Math.sin(b), Math.cos(b), Math.sin(o), Math.cos(o));
      g.uniform1f(uWring, MORPH.wring * Math.sin(TAU * s / MORPH.wringEvery));
      for (const q of KNOTS) {
        const {rot, off} = pose(q, s);
        g.uniformMatrix3fv(uRot, false, rot);
        g.uniform1f(uHue, q.hue);
        g.uniform3f(uOff, ...off);
        g.drawElements(g.TRIANGLES, mesh.count, g.UNSIGNED_SHORT, 0);
      }
    }
    F.loop(t => draw(t));
    return {mesh, draw};
  }

  window.Knots = {start, build, pose, KNOT, KNOTS, MORPH, FIT};
})();
