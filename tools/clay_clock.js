/*
  Clay clock (99-clay-clock): the time as big soft 3D digits in Puff
  flower's look. Chris, 2026-10-27: "I want the time to be the main thing",
  the digits "big, soft, puffy 3D shapes made of the same clay as the
  knots, with the flower's colours flowing through them", and "when a digit
  changes, it morphs into the next one with a smooth animation (bulge,
  melt, twist). It must not just swap or cut."

  Each digit is one fat tube drawn along one stroke, as a pen would write
  it, so every digit is the same kind of thing: a line of N points. A
  change moves each point of the old digit to the same point of the new
  one. The change starts at the stroke's beginning and runs along it, so
  the new digit seems to pour into place. On the way the tube swells (the
  bulge), the digit turns a little on its upright (the twist), and each
  point goes a touch past its place and settles back, like soft clay (the
  melt). A digit that comes or goes (9 to 10, 12 to 1) shrinks to nothing
  or grows out of nothing.

  The digits are real 3D models (a mesh), not a shader that searches every
  pixel for the shape, so the living room PC draws them sharp at the
  screen's own pixels. Only a digit that is changing is built again.

  They are painted like the knots, not lit (Chris, 2026-10-30, on the
  knots: "it is not shiny or reflective of light in appearance", then "try
  it on the clock now"): the reel's ten colours run along each tube, and
  change only a little across it. No lamp, no creases, no shine.

  tools/glow_themes.py writes this file into the theme's page.
  Clay.start(glsl, slots) draws in a canvas of its own over the theme's
  ground. glsl is the frame's shared shader code with the Bloom look in it.
  slots says where each digit stands (see the page).
*/
(function () {
  const TAU = Math.PI * 2;
  const W = .56;          // a digit's stroke is W wide and 1 high, before the tube
  const R = .16;          // the tube's radius: fat, like the iPad mini's tubes
  const N = 180, AROUND = 44, CAP = 10;   // points along a stroke, around the tube, in each round end
  const CAM = 4.2;        // the camera's distance; the screen is 2 high where the digits stand. Close, with a wide lens, so a view from above shows depth (far away it only squashed the digits)

  // ------------------------------------------------------------ the strokes
  // Each digit, as a pen writes it: lines and arcs (degrees, x right, y up).
  const unit2 = ([x, y]) => { const l = Math.hypot(x, y) || 1; return [x / l, y / l]; };
  function stroke(...parts) {
    const out = [];
    for (const p of parts) {
      // A line's corners are rounded off (a curve from `round` before the
      // corner to `round` after it), so the fat tube never folds on itself.
      if (p.line) {
        const q = p.line, rc = p.round ?? .16, go = (a, b) => { for (let k = 0; k <= 80; k++) out.push([a[0] + (b[0] - a[0]) * k / 80, a[1] + (b[1] - a[1]) * k / 80]); };
        let from = q[0];
        for (let i = 1; i < q.length - 1; i++) {
          const c = q[i], u1 = unit2([c[0] - q[i - 1][0], c[1] - q[i - 1][1]]), u2 = unit2([q[i + 1][0] - c[0], q[i + 1][1] - c[1]]);
          const d = Math.min(rc, Math.hypot(c[0] - q[i - 1][0], c[1] - q[i - 1][1]) * .45, Math.hypot(q[i + 1][0] - c[0], q[i + 1][1] - c[1]) * .45);
          const a = [c[0] - u1[0] * d, c[1] - u1[1] * d], b = [c[0] + u2[0] * d, c[1] + u2[1] * d];
          go(from, a);
          for (let k = 1; k <= 60; k++) { const f = k / 60, g = 1 - f; out.push([g * g * a[0] + 2 * g * f * c[0] + f * f * b[0], g * g * a[1] + 2 * g * f * c[1] + f * f * b[1]]); }
          from = b;
        }
        go(from, q[q.length - 1]);
      }
      if (p.arc) {
        const [cx, cy, rx, ry, a0, a1, sq = 2] = p.arc, n = 240;
        for (let k = 0; k <= n; k++) {
          const a = (a0 + (a1 - a0) * k / n) * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
          // sq above 2 squares the curve off a little (a superellipse).
          out.push([cx + rx * Math.sign(c) * Math.abs(c) ** (2 / sq), cy + ry * Math.sign(s) * Math.abs(s) ** (2 / sq)]);
        }
      }
    }
    return out;
  }
  const flip = pts => pts.map(([x, y]) => [W - x, 1 - y]);
  // The 6 starts with a tail that curls down at the upper right, so it
  // never reads as a 0 (Chris, 2026-10-27: "make the 6 more obvious", then
  // a longer straight tail was "too long").
  // The 9 is the same stroke upside down.
  const SIX = stroke({arc: [.29, .5, .29, .5, 42, 270]}, {arc: [.29, .29, .28, .29, 270, 505]});
  // Written like joined handwriting (Chris, 2026-10-27: "taller and a bit
  // more abstract looking, more cursive"): the 0 loops on past where it
  // began, the 3 and the 5 curl back up, and the digits that end at the
  // foot flick a tail out toward the next one.
  const GLYPHS = {
    0: stroke({arc: [.28, .5, .28, .5, 90, 480, 2.4]}),
    1: stroke({line: [[.0, .68], [.36, 1], [.3, .08]], round: .2}, {arc: [.42, .08, .12, .1, 180, 310]}),
    2: stroke({arc: [.28, .72, .27, .28, 165, -35]}, {line: [[.5, .56], [0, 0], [.62, .02]]}, {arc: [.62, .14, .12, .12, 270, 370]}),
    3: stroke({arc: [.27, .765, .245, .235, 160, -90]}, {arc: [.28, .27, .28, .27, 90, -205]}),
    4: stroke({line: [[.47, -.02], [.47, 1], [-.04, .33], [.7, .33]], round: .2}, {arc: [.7, .43, .1, .1, 270, 380]}),
    5: stroke({line: [[.58, 1.02], [.07, 1], [.05, .58]]}, {arc: [.27, .33, .28, .33, 125, -205]}),
    6: SIX,
    7: stroke({line: [[-.04, .9], [.1, 1], [.56, 1], [.2, 0]], round: .18}, {arc: [.32, .04, .12, .1, 200, 320]}),
    // The 8 is two round loops, one stroke: round the top loop, then round
    // the bottom one, meeting at the waist.
    8: stroke({arc: [.28, .755, .22, .245, -90, 270]}, {arc: [.28, .255, .28, .255, 90, -270]}),
    9: flip(SIX),
  };

  // Even steps along a line, then round its corners so the tube never kinks.
  function even(raw, n) {
    const s = [0];
    for (let i = 1; i < raw.length; i++) s.push(s[i - 1] + Math.hypot(raw[i][0] - raw[i - 1][0], raw[i][1] - raw[i - 1][1]));
    const L = s[s.length - 1], out = [];
    for (let k = 0, j = 0; k < n; k++) {
      const want = L * k / (n - 1);
      while (j < raw.length - 2 && s[j + 1] < want) j++;
      const f = (want - s[j]) / (s[j + 1] - s[j] || 1);
      out.push([raw[j][0] + (raw[j + 1][0] - raw[j][0]) * f, raw[j][1] + (raw[j + 1][1] - raw[j][1]) * f]);
    }
    return out;
  }
  function round(pts, passes) {
    let p = pts;
    for (let k = 0; k < passes; k++)
      p = p.map((q, i) => i === 0 || i === p.length - 1 ? q : [(p[i - 1][0] + 2 * q[0] + p[i + 1][0]) / 4, (p[i - 1][1] + 2 * q[1] + p[i + 1][1]) / 4]);
    return p;
  }
  // A digit: N points about its middle, and how open each point's tube is.
  // Every digit leans to the right, like handwriting (Chris, 2026-10-27,
  // with the iPad mini's wallpaper of fat looping tubes: "push the numbers
  // closer together almost like cursive").
  // STRETCH makes them taller; Chris tried 1.4 and said "don't make it as
  // tall" (2026-10-27).
  // And each is a knot (Chris, 2026-10-27: "imagine the knots were actually
  // the numbers"): the stroke comes toward you as it goes (DEPTH, with a
  // slow wave on it), so where it crosses itself the later part passes over
  // the earlier one, as a knot's strands do.
  const SLANT = .28, STRETCH = 1, TALL = STRETCH + 2 * R, DEPTH = .17;
  // A 6 is the other way round: its stem and tail lie on top and its loop
  // tucks in behind, or the loop covers the stem and it reads as a 0.
  // The 8 closes on itself, so its depth rises and falls back: the top
  // loop leans toward you, the bottom one away, and they meet at the waist.
  const deep = (s, way = 1) => (way === 0 ? 1.4 * DEPTH * Math.sin(TAU * s) : way * DEPTH * (2 * s - 1)) + .05 * Math.sin(TAU * s * 1.5);
  const WAY = {6: -1, 8: 0};
  // Every digit is the same height as the camera sees it (Chris,
  // 2026-10-27: "make sure all the numbers are the same height"). Rounding
  // the corners lowers some tops, and from above a part that comes toward
  // you sits higher, so each digit is measured as seen from PITCH and
  // fitted to the same top and foot.
  const PITCH = -.5;
  function shape(raw, key) {
    const p = even(round(even(raw, 600), 60), N).map(([x, y], i) => [x - W / 2 + (y - .5) * STRETCH * SLANT, (y - .5) * STRETCH, deep(i / (N - 1), WAY[key] ?? 1)]);
    const c = Math.cos(PITCH), sn = Math.sin(PITCH), seen = q => c * q[1] - sn * q[2];
    const lo = Math.min(...p.map(seen)), hi = Math.max(...p.map(seen));
    for (const q of p) {
      const want = (-.5 + (seen(q) - lo) / (hi - lo)) * STRETCH * c;
      q[1] = (want + sn * q[2]) / c;
    }
    // Where each point is in the colour loop. The 8 starts, turns from one
    // loop to the other and ends at its waist, so each loop runs out and
    // back and all three meet in one colour.
    const col = p.map((_, i) => { const u = i / (N - 1); return WAY[key] === 0 ? (1 - Math.cos(2 * TAU * u)) / 2 : u; });
    return {p, col};
  }

  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  // The way along the line at point i, and two ways across it: A in the
  // digit's plane, B toward you. The line never runs straight at you, so
  // this never twists.
  function frame(p, i) {
    const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)];
    let T = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const l = Math.hypot(...T) || 1;
    T = T.map(v => v / l);
    let A = [-T[1], T[0], 0];
    const la = Math.hypot(A[0], A[1]) || 1;
    A = [A[0] / la, A[1] / la, 0];
    const B = [T[1] * A[2] - T[2] * A[1], T[2] * A[0] - T[0] * A[2], T[0] * A[1] - T[1] * A[0]];
    return [T, A, B];
  }
  const ring = (A, B, a) => { const c = Math.cos(a), s = Math.sin(a); return [A[0] * c + B[0] * s, A[1] * c + B[1] * s, A[2] * c + B[2] * s]; };

  const SHAPES = {};
  for (const k of Object.keys(GLYPHS)) SHAPES[k] = shape(GLYPHS[k], k);
  // A colon dot is a stroke too: a tiny upright one, so it is a ball.
  const DOT = (() => {
    const p = [];
    for (let i = 0; i < N; i++) p.push([0, (i / (N - 1) - .5) * .02, 0]);
    return {p, col: p.map(() => .5)};
  })();

  // ------------------------------------------------------------ the change
  const SPREAD = .45;     // how far behind the start of a stroke its end follows
  // Past the place and back, like soft clay (a spring with a small bounce).
  function settle(k) {
    if (k <= 0) return 0;
    if (k >= 1) return 1;
    const c = 1.25, u = k - 1;
    return 1 + (c + 1) * u * u * u + c * u * u;
  }
  // One digit's line at a moment of its change: from a to b, k from 0 to 1.
  // A digit that comes or goes shrinks toward its middle and its tube thins
  // to nothing.
  function blend(a, b, k, out) {
    for (let i = 0; i < N; i++) {
      const s = i / (N - 1);
      const ki = Math.max(0, Math.min(1, k * (1 + SPREAD) - s * SPREAD));
      const e = settle(ki), swell = Math.sin(Math.PI * Math.min(1, ki));
      const A = a ? a.p[i] : null, B = b ? b.p[i] : null;
      const pa = A || B.map(v => v * .05), pb = B || A.map(v => v * .05);
      for (let c = 0; c < 3; c++) out.p[i][c] = pa[c] + (pb[c] - pa[c]) * e;
      // The bulge: the tube swells as each point travels, most at half way.
      const ra = a ? 1 : 0, rb = b ? 1 : 0;
      out.r[i] = (ra + (rb - ra) * Math.min(1, e)) * (1 + .3 * swell);
      const ca = (a || b).col[i], cb = (b || a).col[i];
      out.c[i] = ca + (cb - ca) * Math.min(1, Math.max(0, e));
      out.k[i] = ki;
    }
    out.a = a; out.b = b;
  }

  // ------------------------------------------------------------ the mesh
  // One topology for every digit: rings round the line, a round end where
  // the stroke starts, and at its end the tube cut open, as on the knots: a
  // soft lip, the hollow inside going darker, and its floor. Only the
  // points move.
  const LIP = 8, INSIDE = 14, WALL = .72, HOLLOW = .5;   // HOLLOW: how deep you see in, in tube widths
  const RINGS = CAP + N + LIP + INSIDE + 2, VERTS = RINGS * AROUND;
  const INDEX = (() => {
    const idx = [];
    for (let j = 0; j < RINGS - 1; j++) for (let k = 0; k < AROUND; k++) {
      const a0 = j * AROUND + k, a1 = j * AROUND + (k + 1) % AROUND, b0 = a0 + AROUND, b1 = a1 + AROUND;
      idx.push(a0, b0, a1, a1, b0, b1);
    }
    return new Uint16Array(idx);
  })();
  // Fill pos, nrm, ao and s for a line `l` ({p, r, k, a, b}).
  function fill(l, buf) {
    const {pos, nrm, ao, s} = buf;
    let v = 0;
    // A ring: its centre, the frame there, its radius, its normal as so much
    // straight out (nr) and so much along the line (nt), the point it
    // belongs to, and how dark it is: 1 out in the open, less in the hollow.
    const put = (c, F, rad, nr, nt, i, shade) => {
      const [T, A, B] = F;
      for (let k = 0; k < AROUND; k++) {
        const d = ring(A, B, TAU * k / AROUND);
        for (let q = 0; q < 3; q++) pos[v * 3 + q] = c[q] + d[q] * rad;
        const n = [d[0] * nr + T[0] * nt, d[1] * nr + T[1] * nt, d[2] * nr + T[2] * nt], nl = Math.hypot(...n) || 1;
        for (let q = 0; q < 3; q++) nrm[v * 3 + q] = n[q] / nl;
        ao[v] = shade ?? 1;
        s[v] = l.c[i];
        v++;
      }
    };
    const at = (c, T, k) => [c[0] + T[0] * k, c[1] + T[1] * k, c[2] + T[2] * k];
    const f0 = frame(l.p, 0), f1 = frame(l.p, N - 1), end = l.p[N - 1];
    // The round start: a half ball from its tip to the tube.
    for (let j = CAP; j >= 1; j--) {
      const f = j / CAP * Math.PI / 2, rad = R * l.r[0];
      put(at(l.p[0], f0[0], -rad * Math.sin(f)), f0, rad * Math.cos(f), Math.cos(f), -Math.sin(f), 0);
    }
    for (let i = 0; i < N; i++) put(l.p[i], frame(l.p, i), R * l.r[i], 1, 0, i);
    // A colon dot ends round, like its start: the rings that make a cut
    // end make the other half of the ball.
    if (l.flat) {
      const E = LIP + INSIDE + 2;
      for (let j = 1; j <= E; j++) {
        const f = j / E * Math.PI / 2, rad = R * l.r[N - 1];
        put(at(end, f1[0], rad * Math.sin(f)), f1, rad * Math.cos(f), Math.cos(f), Math.sin(f), N - 1, 1);
      }
      return;
    }
    // The cut end: a soft rounded lip from the outside to the inside.
    const Ro = R * l.r[N - 1], Ri = Ro * WALL, m = (Ro + Ri) / 2, w = (Ro - Ri) / 2;
    for (let j = 1; j <= LIP; j++) {
      const f = Math.PI * j / LIP;
      put(at(end, f1[0], w * Math.sin(f)), f1, m + w * Math.cos(f), Math.cos(f), Math.sin(f), N - 1, l.flat ? 1 : 1 - .25 * j / LIP);
    }
    // The inside, darker the deeper it goes, and the floor you can just see.
    let back = N - 1;
    for (let len = 0; back > 0 && len < HOLLOW * 4 * R; back--) len += dist(l.p[back], l.p[back - 1]);
    for (let j = 0; j < INSIDE; j++) {
      const i = Math.round(N - 1 - (N - 1 - back) * j / (INSIDE - 1)), f = j / (INSIDE - 1);
      put(l.p[i], frame(l.p, i), R * l.r[i] * WALL, -1, 0, i, l.flat ? 1 : .72 * (1 - f) ** 1.6 + .06);
    }
    const fb = frame(l.p, back);
    put(l.p[back], fb, R * l.r[back] * WALL, 0, 1, back, l.flat ? 1 : .06);
    put(l.p[back], fb, 0, 0, 1, back, l.flat ? 1 : .05);
  }
  const newLine = () => ({p: Array.from({length: N}, () => [0, 0, 0]), r: new Float32Array(N), k: new Float32Array(N), c: new Float32Array(N), a: null, b: null});

  // Rotation matrices, column by column, as WebGL reads them.
  const rx = a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, c, s, 0, -s, c]; };
  const ry = a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 1, 0, s, 0, c]; };
  const mm = (A, B) => {
    const o = new Array(9);
    for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = A[r] * B[c * 3] + A[3 + r] * B[c * 3 + 1] + A[6 + r] * B[c * 3 + 2];
    return o;
  };

  // The knots' look (tools/knots.js): the reel's ten colours run along the
  // tube in long bands, from the stroke's round start to its open end, and
  // slide on, so a colour pours out of the hollow end. RUN is how much of
  // the colour loop one digit holds, end to end: about half, so a digit
  // shows three or four wide bands, as a knot's strand does.
  const RUN = .5;
  // The reel's colours, as the knots wear them (tools/knots.js, REEL): the
  // ten colours (screen values), where each starts on the loop, the ease
  // from one to the next, and how fast the colour crowds toward an edge.
  const LOOK = {
    col: [[.2216, .3443, .9482], [.5941, .6868, .88], [.7138, .7027, .546], [.2469, .5447, .1021], [.8437, .6222, .6364],
      [.9972, .4425, .5642], [.8839, .1004, .218], [.3363, .1189, .2152], [.1101, .1241, .2075], [.1537, .2426, .6416]],
    pos: [0, .0592, .1376, .2736, .4262, .5077, .587, .6751, .7711, .8853],
    smooth: .7989, gam: 1.4557,
  };
  // As on the knots: ACROSS, how much of the loop lies between a tube's
  // middle and its edge (the reel's stem, as it looks in his recording); DIM,
  // how much the pale colours are dimmed on the dark ground, the light only,
  // not the colour, so nothing turns grey.
  const ACROSS = .075, DIM = 3.5;
  const lin = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
  const VERT = `attribute vec3 a_pos;attribute vec3 a_nrm;attribute float a_ao;attribute float a_s;
uniform mat3 u_rot;uniform vec3 u_off;uniform float u_scale;uniform mat4 u_proj;
varying vec3 v_n;varying vec3 v_p;varying float v_ao;varying float v_s;
void main(){vec3 w=u_rot*(a_pos*u_scale)+u_off;v_p=w;v_n=u_rot*a_nrm;v_ao=a_ao;v_s=a_s*${RUN.toFixed(3)};
gl_Position=u_proj*vec4(w-vec3(0.,0.,${CAM.toFixed(1)}),1.);}`;


  // u_col: the ten colours in linear light, each with its place on the loop.
  // v_ao: how dark the hollow end is there (1 out in the open).
  const FRAG = glsl => `precision highp float;uniform float u_time;uniform vec2 u_res;uniform float u_hue;uniform vec4 u_col[10];
${glsl}
// The Bloom code asks for a shape; the mesh needs none.
float map(vec3 p){return 1.;}
varying vec3 v_n;varying vec3 v_p;varying float v_ao;varying float v_s;
// A place on the loop of ten colours, in linear light.
vec3 loopc(float x){x=fract(x);
vec4 a=u_col[9];a.w-=1.;vec4 b=u_col[0];
for(int j=0;j<10;j++){vec4 p=u_col[j];if(p.w<=x){a=p;b=j<9?u_col[j+1]:vec4(u_col[0].xyz,1.);}}
float w=clamp((x-a.w)/max(b.w-a.w,1e-5),0.,1.);w+=${LOOK.smooth.toFixed(4)}*(w*w*(3.-2.*w)-w);
return mix(a.xyz,b.xyz,w);}
// 0 where the surface faces the camera squarely, 1 at its edge.
float ring(float c){return pow(max(acos(clamp(c,0.,.9999))/1.5707963,1e-6),${LOOK.gam.toFixed(4)});}
// The colour c with its lightness times q and its colour kept (OKLab).
vec3 dim(vec3 c,float q){vec3 m=pow(max(vec3(dot(c,vec3(.4122214708,.5363325363,.0514459929)),dot(c,vec3(.2119034982,.6806995451,.1073969566)),dot(c,vec3(.0883024619,.2817188376,.6299787005))),0.),vec3(1./3.));
m+=(q-1.)*dot(m,vec3(.2104542553,.7936177850,-.0040720468));m=m*m*m;
return vec3(dot(m,vec3(4.0767416621,-3.3077115913,.2309699292)),dot(m,vec3(-1.2684380046,2.6097574011,-.3413193965)),dot(m,vec3(-.0041960863,-.7034186147,1.7076147010)));}
void main(){t=u_time;r=u_res;v=gl_FragCoord.xy/u_res;
vec3 n=normalize(v_n),rd=normalize(v_p-vec3(0.,0.,${CAM.toFixed(1)}));
vec3 c=loopc(v_s+u_hue-t*BLOOM_SPEED+${ACROSS.toFixed(4)}*ring(dot(n,-rd)))*v_ao;
c=dim(c,pow(1.+${DIM.toFixed(4)}*dot(c,vec3(.2126,.7152,.0722)),-1./3.));
gl_FragColor=vec4(bloomScreen(c)+grain()*.29,1.);}`;

  // ------------------------------------------------------------ the clock
  // slots: [{x, y, z, size, kind: 'digit' or 'dot', hue, ms}] in stage pixels
  // (the stage is 1920x1080); size is a digit's height with its tube, ms
  // how long its change takes. text(date) gives each digit slot its digit
  // ('' for none). `shift(date)` moves the whole clock sideways in stage
  // pixels, so a clock with one digit fewer stays in the middle.
  function start(glsl, opts) {
    const F = window.Frame, {slots, text, shift = () => 0} = opts;
    const k = document.createElement('canvas');
    k.className = 'clay';
    F.scene.append(k);
    const still = new URLSearchParams(location.search).has('still');
    const g = k.getContext('webgl', {antialias: true, alpha: true, premultipliedAlpha: true, depth: true, preserveDrawingBuffer: still || Boolean(opts.keep)});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Clay shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    const prog = g.createProgram();
    g.attachShader(prog, compile(g.VERTEX_SHADER, VERT));
    g.attachShader(prog, compile(g.FRAGMENT_SHADER, FRAG(glsl)));
    g.linkProgram(prog);
    if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error('Clay link: ' + g.getProgramInfoLog(prog));
    g.useProgram(prog);
    const L = name => g.getAttribLocation(prog, name);
    const A = {pos: [L('a_pos'), 3], nrm: [L('a_nrm'), 3], ao: [L('a_ao'), 1], s: [L('a_s'), 1]};
    const ib = g.createBuffer();
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib);
    g.bufferData(g.ELEMENT_ARRAY_BUFFER, INDEX, g.STATIC_DRAW);
    const U = name => g.getUniformLocation(prog, name);
    const uRot = U('u_rot'), uOff = U('u_off'), uScale = U('u_scale'), uProj = U('u_proj'), uT = U('u_time'), uR = U('u_res'), uHue = U('u_hue');
    g.uniform4fv(U('u_col'), LOOK.col.flatMap((c, j) => [lin(c[0]), lin(c[1]), lin(c[2]), LOOK.pos[j]]));
    g.enable(g.DEPTH_TEST);

    // The floor's shadow under each digit: a soft dark patch on the floor
    // the digits stand on, tilted with the view, so the eye reads the clock
    // as seen from above.
    const SHADOW_V = `attribute vec2 a_q;uniform mat3 u_rot;uniform vec3 u_off;uniform vec2 u_size;uniform mat4 u_proj;varying vec2 v_q;
void main(){v_q=a_q;vec3 w=u_rot*vec3(a_q.x*u_size.x,0.,a_q.y*u_size.y)+u_off;gl_Position=u_proj*vec4(w-vec3(0.,0.,${CAM.toFixed(1)}),1.);}`;
    const SHADOW_F = `precision mediump float;varying vec2 v_q;uniform float u_dark;
void main(){float d=length(v_q);float a=u_dark*(1.-smoothstep(.15,1.,d));gl_FragColor=vec4(vec3(.01,.01,.03)*a,a);}`;
    const sprog = g.createProgram();
    g.attachShader(sprog, compile(g.VERTEX_SHADER, SHADOW_V));
    g.attachShader(sprog, compile(g.FRAGMENT_SHADER, SHADOW_F));
    g.linkProgram(sprog);
    if (!g.getProgramParameter(sprog, g.LINK_STATUS)) throw new Error('Clay shadow link: ' + g.getProgramInfoLog(sprog));
    const sq = g.createBuffer();
    g.bindBuffer(g.ARRAY_BUFFER, sq);
    g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), g.STATIC_DRAW);
    const SU = name => g.getUniformLocation(sprog, name);
    const sRot = SU('u_rot'), sOff = SU('u_off'), sSize = SU('u_size'), sProj = SU('u_proj'), sDark = SU('u_dark'), sQ = g.getAttribLocation(sprog, 'a_q');

    // Each slot keeps its own buffers and its change.
    const made = slots.map(sl => {
      const buf = {pos: new Float32Array(VERTS * 3), nrm: new Float32Array(VERTS * 3), ao: new Float32Array(VERTS), s: new Float32Array(VERTS)};
      const gl = {};
      for (const key of Object.keys(A)) { gl[key] = g.createBuffer(); g.bindBuffer(g.ARRAY_BUFFER, gl[key]); g.bufferData(g.ARRAY_BUFFER, buf[key], g.DYNAMIC_DRAW); }
      return {sl, buf, gl, line: newLine(), from: null, to: null, at: -1e9, shown: undefined, dirty: true, sign: 1};
    });
    const upload = m => {
      fill(m.line, m.buf);
      for (const key of Object.keys(A)) { g.bindBuffer(g.ARRAY_BUFFER, m.gl[key]); g.bufferSubData(g.ARRAY_BUFFER, 0, m.buf[key]); }
    };

    // The screen's own pixels, and the same safety net as the knots: a TV
    // whose graphics fall below about 23 frames a second gets the digits
    // drawn a fifth smaller, again if need be, never under half.
    let quality = 1, ema = 0, last = 0, judged = 0;
    const born = performance.now();
    function size() {
      const now = performance.now();
      if (last && now - last < 500) ema = ema ? ema * .9 + (now - last) * .1 : now - last;
      last = now;
      if (!still && !opts.keep && now - born > 3000 && now - judged > 1500) {
        judged = now;
        if (ema > Math.max(1000 / F.fps, 34) * 1.3 && quality > .5) { quality = Math.max(.5, quality * .8); ema = 0; }
      }
      const px = F.pixels(1920, 1080, k) * quality, w = Math.round(1920 * px), h = Math.round(1080 * px);
      if (k.width !== w || k.height !== h) { k.width = w; k.height = h; document.documentElement.dataset.clay = w + 'x' + h; }
    }

    // Stage pixels to the camera's units at the digits: the screen is 2 high.
    const ux = x => (x - 960) / 540, uy = y => (540 - y) / 540;
    // The clock turns about its own middle. ?pitch= and ?yaw= try another
    // view, for a picture.
    const qv = new URLSearchParams(location.search);
    const VIEW = {pitch: Number(qv.get('pitch') ?? PITCH), yaw: Number(qv.get('yaw') ?? 0)};
    const VIEW_C = [0, uy(opts.middle ?? 520)];
    let slide = null;
    function draw(t, date) {
      if (!k.offsetParent && !still && !opts.keep) return;   // put away under the TV's home screen
      size();
      const ms = date.getTime(), W = k.width, H = k.height;
      const digits = text(date);
      // The whole clock glides to its new middle over a second.
      const want = shift(date);
      if (!slide) slide = {from: want, to: want, at: ms};
      if (want !== slide.to) slide = {from: slide.from + (slide.to - slide.from) * Math.min(1, (ms - slide.at) / 1000), to: want, at: ms};
      const sk = Math.min(1, (ms - slide.at) / 1000), dx = slide.from + (slide.to - slide.from) * (sk * sk * (3 - 2 * sk));
      g.viewport(0, 0, W, H);
      g.clearColor(0, 0, 0, 0);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      const f = CAM, a = W / H, near = CAM - 3, far = CAM + 3;
      const proj = [f / a, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0];
      g.useProgram(prog);
      g.uniformMatrix4fv(uProj, false, proj);
      g.uniform1f(uT, t);
      g.uniform2f(uR, W, H);
      // The view: the camera stands a little above the clock, straight in
      // front of it, and looks down at it, so the digits lean back and you
      // see their tops (Chris, 2026-10-27: "like we are above the clock a
      // little bit, and we are looking down at it"; a view from off to one
      // side was not it). It drifts a little, as the knots turn (every
      // period divides an hour).
      const view = mm(rx(VIEW.pitch + .03 * Math.sin(TAU * t / 60)), ry(VIEW.yaw + .05 * Math.sin(TAU * t / 90)));
      let n = 0;
      const jobs = [];
      for (const m of made) {
        const sl = m.sl, dur = sl.ms || 1100;
        let kk = 1;
        if (sl.kind === 'digit') {
          const want = digits[n++] ?? '';
          if (m.shown === undefined) { m.shown = m.to = want; m.from = want; m.at = -1e9; }
          else if (want !== m.to) {
            // A change while one is on its way starts from where it is now.
            m.from = m.to; m.to = want; m.at = ms; m.sign = -m.sign;
          }
          kk = Math.min(1, Math.max(0, (ms - m.at) / dur));
          const changing = kk < 1 || m.dirty;
          if (changing) {
            const a = m.from === '' ? null : SHAPES[m.from], b = m.to === '' ? null : SHAPES[m.to];
            if ((!a && !b) || (!b && kk >= 1)) { m.dirty = false; m.gone = true; continue; }
            blend(kk < 1 ? a : b, b, kk < 1 ? kk : 1, m.line);
            m.gone = false;
            upload(m);
            m.dirty = kk < 1;
          }
          if (m.gone || (m.to === '' && kk >= 1)) continue;
        } else if (m.dirty) {
          blend(DOT, DOT, 1, m.line);
          m.line.flat = true;
          upload(m);
          m.dirty = false;
        }
        // The twist: a digit turns on its upright as it changes, and back.
        const sw = Math.sin(Math.PI * kk), sc = sl.size / 540 / TALL;
        // At rest each digit turns a little on its upright, slowly, each in
        // its own time. It never rocks or bobs, so the tops stay in a line.
        const rest = .06 * Math.sin(TAU * t / 9 + sl.x * .01);
        const own = mm(ry(rest + .5 * sw * m.sign), rx(-.12 * sw));
        // The digits overlap like joined handwriting, each a little nearer
        // than the one before, so the later one lies on top. Nearer is drawn
        // smaller by as much, so it looks the same size. A changing digit
        // comes a little toward you.
        const z = (sl.z || 0) + .25 * sw, near = (CAM - z) / CAM;
        // The view turns where each digit stands; its step toward you comes
        // after, so the steps never move a digit on the screen.
        const P = [ux(sl.x + dx) - VIEW_C[0], uy(sl.y) - VIEW_C[1], 0];
        const w = [view[0] * P[0] + view[3] * P[1] + view[6] * P[2], view[1] * P[0] + view[4] * P[1] + view[7] * P[2], view[2] * P[0] + view[5] * P[1] + view[8] * P[2]];
        const turn = v => [view[0] * v[0] + view[3] * v[1] + view[6] * v[2], view[1] * v[0] + view[4] * v[1] + view[7] * v[2], view[2] * v[0] + view[5] * v[1] + view[8] * v[2]];
        // The foot of the digit, on the floor, a little below the tube.
        const F = turn([P[0], uy(sl.y + sl.size / 2 + 14) - VIEW_C[1], 0]);
        jobs.push({m, sl, rot: mm(view, own), scale: sc * near, hue: sl.hue || 0,
          off: [(w[0] + VIEW_C[0]) * near, (w[1] + VIEW_C[1]) * near, w[2] + z],
          foot: [F[0] + VIEW_C[0], F[1] + VIEW_C[1], F[2]], lift: sw});
      }
      // The shadows first, on the floor, with nothing written to depth.
      g.useProgram(sprog);
      g.uniformMatrix4fv(sProj, false, proj);
      g.uniformMatrix3fv(sRot, false, view);
      g.enable(g.BLEND);
      g.blendFunc(g.ONE, g.ONE_MINUS_SRC_ALPHA);
      g.depthMask(false);
      g.bindBuffer(g.ARRAY_BUFFER, sq);
      for (const key of Object.keys(A)) g.disableVertexAttribArray(A[key][0]);
      g.enableVertexAttribArray(sQ);
      g.vertexAttribPointer(sQ, 2, g.FLOAT, false, 0, 0);
      for (const j of jobs) {
        if (j.sl.kind !== 'digit') continue;
        const u = j.sl.size / 540 / TALL;
        g.uniform3f(sOff, ...j.foot);
        g.uniform2f(sSize, .62 * u, .34 * u);
        // A digit that lifts as it changes casts a lighter shadow.
        g.uniform1f(sDark, .5 * (1 - .4 * j.lift));
        g.drawArrays(g.TRIANGLE_STRIP, 0, 4);
      }
      g.disableVertexAttribArray(sQ);
      g.depthMask(true);
      g.disable(g.BLEND);
      g.useProgram(prog);
      for (const j of jobs) {
        g.uniformMatrix3fv(uRot, false, j.rot);
        g.uniform1f(uScale, j.scale);
        g.uniform1f(uHue, j.hue);
        g.uniform3f(uOff, ...j.off);
        for (const key of Object.keys(A)) {
          const [loc, sz] = A[key];
          g.bindBuffer(g.ARRAY_BUFFER, j.m.gl[key]);
          g.enableVertexAttribArray(loc);
          g.vertexAttribPointer(loc, sz, g.FLOAT, false, 0, 0);
        }
        g.drawElements(g.TRIANGLES, INDEX.length, g.UNSIGNED_SHORT, 0);
      }
    }
    return {draw, canvas: k};
  }

  window.Clay = {start, GLYPHS, SHAPES, N, R, W, TALL};
})();
