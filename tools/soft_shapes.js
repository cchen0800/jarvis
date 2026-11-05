/*
  Soft shapes: abstract shapes in Puff flower's look. Chris, 2026-11-05:
  "design a few really beautiful shapes that match the shape we have for the
  current flower ... the rotating moving one ... other similar stuff to
  that, but more abstract shapes".

  A shape is a set of soft parts: balls (any oval), slabs (a box with round
  edges and round corners) and rings. Each part is a real 3D model (a mesh),
  as in Soft knots, so the living room PC draws them sharp at the screen's
  own pixels. A theme's scene says where every part stands at each moment.

  The colour is the flower's own rule, with the numbers fitted to Chris's
  recording (tools/puff_flower.js, its D, fit O1 of 2026-11-03). Each point
  is a place on a loop of ten colours: the part's colour place, plus SPAN
  times how far the surface turns away from the camera's line tilted up by
  LIFT. So the bands wrap over each soft part the way they wrap over a petal,
  and a part that turns runs through the colours. No light, no shine and no
  shadow: the colour does all the work. The loop is dimmed to DIM in linear
  light, as the flower's page dims it.

  Where one part lies over another, the front part melts into the one behind
  over SOFT pixels in from its edge, on a picture 1842 tall, as on the
  flower (Chris, 2026-10-30: "make the merge not as obvious"). Against the
  ground the edge stays sharp. The melt is the knots' three drawings: the
  depth of the nearest surface, the colour of the surface behind it, then
  the screen.

  How far in from its own edge a point is: a ball is an oval made from a
  round ball, so it is measured on the round ball, where the distance from
  the edge is exact, then made the oval's size. A slab or a ring shows its
  edge only on a round edge of radius r, where a point turned from the
  camera by a is r(1 - sin a) in from the edge.

  SoftShapes.start(scene) draws a scene in a canvas of its own over the
  theme's ground:
    scene.meshes  {name: {kind: 'ball'} | {kind: 'slab', size: [x, y, z],
                  edge, corner} | {kind: 'ring', R, r}}
    scene.count   how many parts
    scene.frame(s, parts)  fills parts[i] for s seconds: {mesh, m (a 3x3
                  matrix, column by column: the part's turn and size),
                  o (where it stands), place, span, along, hide}
    scene.night   dims the pale colours as Soft knots does, for a dark
                  ground: true for the knots' strength, or a number
    scene.size    the whole shape larger or smaller about scene.centre
    scene.soft    the melt for this shape, in pixels on a picture 1842 tall
                  (SOFT when left out): thin parts melt over less
  Screen units: the screen is 2 high at the shapes, the middle at 0, and the
  camera stands CAM in front, a lens close to the flower's.
*/
(function () {
  const TAU = Math.PI * 2;
  // The flower's colour (tools/puff_flower.js, D): col, the ten colours as
  // screen values; pos, where each starts on the loop; smooth, the ease from
  // one to the next; gam, how fast the bands crowd toward an edge; lift, the
  // camera's line tilted up, in radians; dim, the page's dimming.
  const LOOK = {
    col: [[.2216, .3443, .9482], [.5941, .6868, .88], [.7138, .7027, .546], [.2469, .5447, .1021], [.8437, .6222, .6364],
      [.9972, .4425, .5642], [.8839, .1004, .218], [.3363, .1189, .2152], [.1101, .1241, .2075], [.1537, .2426, .6416]],
    pos: [0, .0592, .1376, .2736, .4262, .5077, .587, .6751, .7711, .8853],
    smooth: .7989, gam: 1.9649, lift: .3511, dim: .85,
  };
  // The same ten colours, with the pale and green part of the loop made
  // short, and each colour fading to the next in OKLab, a space where a
  // fade keeps its colour. Two rounds of judges (2026-11-05): "green and
  // khaki take over whole frames", then "green cores inside pink rims ...
  // reads as watermelon". On the flower green is a thin seam between bold
  // red, pink and navy; on parts that rest a while it filled whole faces.
  // Here cream and green take 4% of the loop between them, so they pass
  // as a seam, and a straight fade from green to pink, which runs through
  // khaki in screen light, is too short to see.
  const POS = [0, .04, .075, .095, .115, .2, .36, .52, .68, .84];
  const SOFT = 24;
  const CAM = 4;
  // On a dark ground the pale colours read as light shining on the shape:
  // each keeps 1 / (1 + NIGHT_DIM times its light) of its light in OKLab,
  // as on Soft knots (tools/knots.js, DIM).
  const NIGHT_DIM = 3.5;
  const GRAIN = .07 * .29 / 2;

  const f4 = x => x.toFixed(4);
  // A screen colour in OKLab.
  const lab = c => {
    const [r, g, b] = c.map(x => x <= .04045 ? x / 12.92 : Math.pow((x + .055) / 1.055, 2.4));
    const l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b),
      s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
    return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s,
      .0259040371 * l + .7827717662 * m - .808675766 * s];
  };

  // ---------------------------------------------------------------- meshes
  // Each mesh: p, the point; n, its normal; a, where it lies along the part
  // (-1 to 1 along a ball or a slab, 0 to 1 round a ring); and the triangles.
  function grid(nu, nv, at) {
    const p = [], n = [], a = [], idx = [];
    for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
      const o = at(i / nu, j / nv);
      p.push(...o.p); n.push(...o.n); a.push(o.a);
    }
    for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) {
      const k = j * (nu + 1) + i;
      idx.push(k, k + 1, k + nu + 1, k + 1, k + nu + 2, k + nu + 1);
    }
    return orient({p, n, a, idx});
  }
  // Each triangle wound the same way seen from outside, so the faces turned
  // away can be left out.
  function orient(m) {
    const {p, n, idx} = m;
    for (let t = 0; t < idx.length; t += 3) {
      const [i, j, k] = [idx[t] * 3, idx[t + 1] * 3, idx[t + 2] * 3];
      const e1 = [p[j] - p[i], p[j + 1] - p[i + 1], p[j + 2] - p[i + 2]], e2 = [p[k] - p[i], p[k + 1] - p[i + 1], p[k + 2] - p[i + 2]];
      const c = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
      const w = c[0] * (n[i] + n[j] + n[k]) + c[1] * (n[i + 1] + n[j + 1] + n[k + 1]) + c[2] * (n[i + 2] + n[j + 2] + n[k + 2]);
      if (w < 0) { const x = idx[t + 1]; idx[t + 1] = idx[t + 2]; idx[t + 2] = x; }
    }
    return m;
  }
  // A round ball of radius 1. An oval is this ball with its size in m.
  function ball() {
    return grid(96, 48, (u, v) => {
      const th = u * TAU, ph = v * Math.PI, s = Math.sin(ph);
      const q = [s * Math.cos(th), Math.cos(ph), -s * Math.sin(th)];
      return {p: q, n: q, a: q[0]};
    });
  }
  // A ring round the y axis: R from the middle to the tube's middle, r the
  // tube's radius.
  function ring(R, r) {
    return grid(160, 36, (u, v) => {
      const ph = u * TAU, th = v * TAU, c = Math.cos(ph), s = Math.sin(ph);
      const n = [Math.cos(th) * c, Math.sin(th), -Math.cos(th) * s];
      return {p: [(R + r * Math.cos(th)) * c, r * Math.sin(th), -(R + r * Math.cos(th)) * s], n, a: u};
    });
  }
  // A slab: a box of half sizes x, y, z whose edges are round (radius edge)
  // and whose corners seen from above are round too (radius corner, at least
  // edge). Every point of a box face is moved onto the slab: the nearest
  // point of the slab's core, then edge out along the way it points. The
  // face's points crowd toward its edges, where the slab bends.
  function slab([hx, hy, hz], edge, corner) {
    corner = Math.max(corner || edge, edge);
    const ax = hx - corner, az = hz - corner, rc = corner - edge, hb = hy - edge;
    const core = q => {
      const y = Math.max(-hb, Math.min(hb, q[1]));
      let x = Math.max(-ax, Math.min(ax, q[0])), z = Math.max(-az, Math.min(az, q[2]));
      const dx = q[0] - x, dz = q[2] - z, d = Math.hypot(dx, dz);
      if (d > rc && d > 0) { x += dx / d * rc; z += dz / d * rc; } else { x = q[0]; z = q[2]; }
      return [x, y, z];
    };
    // A coordinate across a face, -1 to 1, to a place on it, crowded at the ends.
    const crowd = t => Math.sign(t) * (1 - Math.pow(1 - Math.abs(t), 2.2));
    const out = {p: [], n: [], a: [], idx: []};
    const faces = [[0, 1, 2], [0, 2, 1], [1, 2, 0]];
    for (const [i, j, k] of faces) for (const side of [1, -1]) {
      const g = grid(40, 40, (u, v) => {
        const h = [hx, hy, hz], q = [0, 0, 0];
        q[i] = crowd(2 * u - 1) * h[i]; q[j] = crowd(2 * v - 1) * h[j]; q[k] = side * h[k];
        const c = core(q), d = [q[0] - c[0], q[1] - c[1], q[2] - c[2]], l = Math.hypot(...d) || 1;
        const n = d.map(x => x / l);
        return {p: c.map((x, m) => x + n[m] * edge), n, a: (c[0] + n[0] * edge) / hx};
      });
      const base = out.p.length / 3;
      out.p.push(...g.p); out.n.push(...g.n); out.a.push(...g.a);
      for (const x of g.idx) out.idx.push(base + x);
    }
    return out;
  }

  // ---------------------------------------------------------------- matrices
  // 3x3, column by column, as WebGL reads them.
  const M = {
    rx: a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, c, s, 0, -s, c]; },
    ry: a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 1, 0, s, 0, c]; },
    rz: a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, -s, c, 0, 0, 0, 1]; },
    // Turn by a about the unit axis u.
    axis: (u, a) => {
      const [x, y, z] = u, c = Math.cos(a), s = Math.sin(a), t = 1 - c;
      return [t * x * x + c, t * x * y + s * z, t * x * z - s * y, t * x * y - s * z, t * y * y + c, t * y * z + s * x,
        t * x * z + s * y, t * y * z - s * x, t * z * z + c];
    },
    size: (x, y, z) => [x, 0, 0, 0, y, 0, 0, 0, z],
    mul: (A, B) => {
      const o = new Array(9);
      for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = A[r] * B[c * 3] + A[3 + r] * B[c * 3 + 1] + A[6 + r] * B[c * 3 + 2];
      return o;
    },
    // A x B x C ..., the last one applied first.
    of: (...ms) => ms.reduce((a, b) => M.mul(a, b)),
    apply: (A, v) => [0, 1, 2].map(r => A[r] * v[0] + A[3 + r] * v[1] + A[6 + r] * v[2]),
    inv: A => {
      const [a, b, c, d, e, f, g, h, i] = A;
      const A0 = e * i - f * h, B0 = -(d * i - f * g), C0 = d * h - e * g, det = a * A0 + b * B0 + c * C0;
      const k = 1 / det;
      return [A0 * k, -(b * i - c * h) * k, (b * f - c * e) * k, B0 * k, (a * i - c * g) * k, -(a * f - c * d) * k,
        C0 * k, -(a * h - b * g) * k, (a * e - b * d) * k];
    },
    t: A => [A[0], A[3], A[6], A[1], A[4], A[7], A[2], A[5], A[8]],
    det: A => A[0] * (A[4] * A[8] - A[7] * A[5]) - A[3] * (A[1] * A[8] - A[7] * A[2]) + A[6] * (A[1] * A[5] - A[4] * A[2]),
  };

  // ---------------------------------------------------------------- timing
  // Soft steps for a scene's moves. ease: a move that starts and ends at
  // rest (10x^3 - 15x^4 + 6x^5, as the flower's wave). surge: a push that
  // is fastest a fifth of the way in and comes to a long soft stop, as the
  // flower's gusts (its speed goes as u(1-u)^4).
  const clamp01 = x => Math.max(0, Math.min(1, x));
  const ease = x => { x = clamp01(x); return x * x * x * (10 + x * (-15 + 6 * x)); };
  const surge = x => { x = clamp01(x); const m = 1 - x; return 1 - m * m * m * m * m * (1 + 5 * x); };
  const smooth = x => { x = clamp01(x); return x * x * (3 - 2 * x); };

  // ---------------------------------------------------------------- shaders
  const VERT = `attribute vec3 a_p;attribute vec3 a_n;attribute float a_a;
uniform mat3 u_M;uniform mat3 u_N;uniform vec3 u_o;uniform mat4 u_proj;
varying vec3 v_n;varying vec3 v_p;varying vec3 v_u;varying float v_a;
void main(){vec3 q=u_M*a_p+u_o;v_p=q;v_n=u_N*a_n;v_u=a_p;v_a=a_a;
gl_Position=u_proj*vec4(q-vec3(0.,0.,${CAM.toFixed(1)}),1.);}`;

  // u_pass: 0 the nearest surface's depth, into u_near; 1 the surface
  // behind it, its colour and how fully it counts, into u_back; 2 the
  // screen, each part melted into the one behind it; 3 the screen with no
  // melt. u_look: the falloff power, the ease, the melt in pixels, and the
  // pixels a unit spans at the camera's distance.
  const FRAG = night => `precision highp float;
uniform vec4 u_col[10];uniform vec4 u_look;uniform vec2 u_res;uniform float u_pass;
uniform sampler2D u_back;uniform sampler2D u_near;uniform float u_seed;
uniform mat3 u_M;uniform mat3 u_Mi;uniform vec4 u_x;uniform float u_rho;
varying vec3 v_n;varying vec3 v_p;varying vec3 v_u;varying float v_a;
const vec3 EYE=vec3(0.,0.,${CAM.toFixed(1)});
// OKLab to linear light.
vec3 unlab(vec3 c){vec3 m=vec3(c.x+.3963377774*c.y+.2158037573*c.z,c.x-.1055613458*c.y-.0638541728*c.z,c.x-.0894841775*c.y-1.2914855480*c.z);m=m*m*m;
return vec3(dot(m,vec3(4.0767416621,-3.3077115913,.2309699292)),dot(m,vec3(-1.2684380046,2.6097574011,-.3413193965)),dot(m,vec3(-.0041960863,-.7034186147,1.7076147010)));}
vec3 loopc(float x){x=fract(x);
vec4 a=u_col[9];a.w-=1.;vec4 b=u_col[0];
for(int j=0;j<10;j++){vec4 p=u_col[j];if(p.w<=x){a=p;b=j<9?u_col[j+1]:vec4(u_col[0].xyz,1.);}}
float w=clamp((x-a.w)/max(b.w-a.w,1e-5),0.,1.);w+=u_look.y*(w*w*(3.-2.*w)-w);
return max(unlab(mix(a.xyz,b.xyz,w)),0.);}
vec3 srgb(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
vec3 dim(vec3 c,float q){vec3 m=pow(max(vec3(dot(c,vec3(.4122214708,.5363325363,.0514459929)),dot(c,vec3(.2119034982,.6806995451,.1073969566)),dot(c,vec3(.0883024619,.2817188376,.6299787005))),0.),vec3(1./3.));
m+=(q-1.)*dot(m,vec3(.2104542553,.7936177850,-.0040720468));m=m*m*m;
return vec3(dot(m,vec3(4.0767416621,-3.3077115913,.2309699292)),dot(m,vec3(-1.2684380046,2.6097574011,-.3413193965)),dot(m,vec3(-.0041960863,-.7034186147,1.7076147010)));}
float speck(){return fract(sin(dot(floor(gl_FragCoord.xy*1080./u_res.y)+u_seed,vec2(127.1,311.7)))*43758.5453)-.5;}
// 0 where the surface faces the line squarely, 1 square to it, about 4 facing away.
float ang(float c){return pow(max(acos(clamp(c,-.9999,.9999))/1.5707963,1e-6),u_look.x);}
vec4 pack(float z){vec4 e=fract(z*vec4(1.,255.,65025.,16581375.));return e-e.yzww*vec4(1./255.,1./255.,1./255.,0.);}
float unpack(vec4 e){return dot(e,vec4(1.,1./255.,1./65025.,1./16581375.));}
void main(){
vec2 uv=gl_FragCoord.xy/u_res;float z=(EYE.z-v_p.z-1.4)/5.2;
if(u_pass<.5){gl_FragColor=pack(z);return;}
vec3 n=normalize(v_n),rd=normalize(v_p-EYE);float c=dot(n,-rd);
float near=u_pass<2.5?unpack(texture2D(u_near,uv)):2.;
if(u_pass<1.5){if(z<=near+1e-4)discard;}
else if(near<1.&&z<near-1e-4)discard;
vec3 lv=normalize(-rd*${f4(Math.cos(LOOK.lift))}+vec3(0.,${f4(Math.sin(LOOK.lift))},0.));
vec3 col=loopc(u_x.x+u_x.y*ang(dot(n,lv))+u_x.z*v_a)*${f4(LOOK.dim)};
${night ? `col=dim(col,pow(1.+${f4(night)}*dot(col,vec3(.2126,.7152,.0722)),-1./3.));` : ''}
col=srgb(col);
// How far in from its own edge this point is, in the scene's units.
float e;
if(u_rho>0.)e=u_rho*(1.-sqrt(max(1.-c*c,0.)));
else{vec3 u=normalize(v_u),dl=normalize(u_Mi*rd);float k=dot(u,dl);vec3 up=u-k*dl;float l=length(up);
e=(1.-l)*length(u_M*(up/max(l,1e-5)));}
float s=.01+.99*smoothstep(0.,u_look.z,e*u_look.w/(EYE.z-v_p.z));
if(u_pass<1.5){gl_FragColor=vec4(col,s);return;}
if(u_pass<2.5){vec4 B=texture2D(u_back,uv);float w2=B.a*(1.-s);
col=(col*s+B.rgb*w2)/max(s+w2,1e-4);}
gl_FragColor=vec4(col${night ? `+${f4(2 * GRAIN)}*speck()` : ''},1.);}`;

  function start(scene) {
    const F = window.Frame;
    const k = document.createElement('canvas');
    k.className = 'shapes';
    F.scene.append(k);
    const still = new URLSearchParams(location.search).has('still');
    const g = k.getContext('webgl', {antialias: true, alpha: true, premultipliedAlpha: true, depth: true, preserveDrawingBuffer: still});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Shapes shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    const prog = g.createProgram();
    g.attachShader(prog, compile(g.VERTEX_SHADER, VERT));
    g.attachShader(prog, compile(g.FRAGMENT_SHADER, FRAG(scene.night === true ? NIGHT_DIM : +scene.night || 0)));
    g.linkProgram(prog);
    if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error('Shapes link: ' + g.getProgramInfoLog(prog));
    g.useProgram(prog);
    const U = name => g.getUniformLocation(prog, name);
    const u = {};
    for (const name of ['u_M', 'u_N', 'u_Mi', 'u_o', 'u_x', 'u_rho', 'u_proj', 'u_res', 'u_look', 'u_pass', 'u_seed']) u[name] = U(name);
    const L = {p: g.getAttribLocation(prog, 'a_p'), n: g.getAttribLocation(prog, 'a_n'), a: g.getAttribLocation(prog, 'a_a')};
    for (const l of Object.values(L)) g.enableVertexAttribArray(l);

    // The meshes, once.
    const meshes = {};
    for (const [name, m] of Object.entries(scene.meshes)) {
      const d = m.kind === 'ball' ? ball() : m.kind === 'ring' ? ring(m.R, m.r) : slab(m.size, m.edge, m.corner);
      const buf = data => { const b = g.createBuffer(); g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, new Float32Array(data), g.STATIC_DRAW); return b; };
      const ib = g.createBuffer();
      g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib);
      g.bufferData(g.ELEMENT_ARRAY_BUFFER, new Uint16Array(d.idx), g.STATIC_DRAW);
      if (d.p.length / 3 > 65535) throw new Error('Shapes mesh too big: ' + name);
      meshes[name] = {p: buf(d.p), n: buf(d.n), a: buf(d.a), ib, count: d.idx.length,
        rho: m.kind === 'ring' ? m.r : m.kind === 'slab' ? m.edge : 0};
    }
    // The ten colours, once: in OKLab, and where each starts on the loop.
    g.uniform4fv(U('u_col'), LOOK.col.flatMap((c, j) => [...lab(c), POS[j]]));
    g.uniform1i(U('u_back'), 0);
    g.uniform1i(U('u_near'), 1);
    g.enable(g.DEPTH_TEST);
    g.depthFunc(g.LESS);
    g.enable(g.CULL_FACE);
    g.cullFace(g.BACK);

    const tex = () => {
      const t = g.createTexture();
      g.bindTexture(g.TEXTURE_2D, t);
      for (const [p, v] of [[g.TEXTURE_MIN_FILTER, g.NEAREST], [g.TEXTURE_MAG_FILTER, g.NEAREST], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, p, v);
      return t;
    };
    const melt = {near: tex(), back: tex(), depth: g.createRenderbuffer(), fbNear: g.createFramebuffer(), fbBack: g.createFramebuffer(), w: 0, h: 0, ok: true};
    function fitMelt(W, H) {
      if (melt.w === W && melt.h === H) return melt.ok;
      melt.w = W; melt.h = H; melt.ok = true;
      g.bindRenderbuffer(g.RENDERBUFFER, melt.depth);
      g.renderbufferStorage(g.RENDERBUFFER, g.DEPTH_COMPONENT16, W, H);
      for (const [fb, t] of [[melt.fbNear, melt.near], [melt.fbBack, melt.back]]) {
        g.bindTexture(g.TEXTURE_2D, t);
        g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, W, H, 0, g.RGBA, g.UNSIGNED_BYTE, null);
        g.bindFramebuffer(g.FRAMEBUFFER, fb);
        g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0);
        g.framebufferRenderbuffer(g.FRAMEBUFFER, g.DEPTH_ATTACHMENT, g.RENDERBUFFER, melt.depth);
        melt.ok = melt.ok && g.checkFramebufferStatus(g.FRAMEBUFFER) === g.FRAMEBUFFER_COMPLETE;
      }
      g.bindFramebuffer(g.FRAMEBUFFER, null);
      return melt.ok;
    }
    function into(fb, clear, back, near) {
      g.bindFramebuffer(g.FRAMEBUFFER, fb);
      g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, back);
      g.activeTexture(g.TEXTURE1); g.bindTexture(g.TEXTURE_2D, near);
      g.viewport(0, 0, k.width, k.height);
      g.clearColor(...clear);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
    }

    // The screen's own pixels; a TV whose graphics fall below about 23
    // frames a second gets the shapes a fifth smaller, and never under half.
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
      if (k.width !== w || k.height !== h) { k.width = w; k.height = h; document.documentElement.dataset.shapes = w + 'x' + h; }
    }

    const parts = Array.from({length: scene.count}, () => ({}));
    let bound = null;
    function drawParts(pass) {
      g.uniform1f(u.u_pass, pass);
      for (const q of parts) {
        if (q.hide) continue;
        const mesh = meshes[q.mesh];
        if (bound !== mesh) {
          bound = mesh;
          g.bindBuffer(g.ARRAY_BUFFER, mesh.p); g.vertexAttribPointer(L.p, 3, g.FLOAT, false, 0, 0);
          g.bindBuffer(g.ARRAY_BUFFER, mesh.n); g.vertexAttribPointer(L.n, 3, g.FLOAT, false, 0, 0);
          g.bindBuffer(g.ARRAY_BUFFER, mesh.a); g.vertexAttribPointer(L.a, 1, g.FLOAT, false, 0, 0);
          g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, mesh.ib);
        }
        g.uniformMatrix3fv(u.u_M, false, q.m);
        g.uniformMatrix3fv(u.u_Mi, false, q.mi);
        g.uniformMatrix3fv(u.u_N, false, q.nm);
        g.uniform3f(u.u_o, q.o[0], q.o[1], q.o[2]);
        g.uniform4f(u.u_x, q.place, q.span, q.along || 0, 0);
        g.uniform1f(u.u_rho, mesh.rho * Math.cbrt(Math.abs(M.det(q.m))));
        g.drawElements(g.TRIANGLES, mesh.count, g.UNSIGNED_SHORT, 0);
      }
    }
    function draw(t) {
      size();
      const W = k.width, H = k.height, a = W / H, f = CAM, near = CAM - 2.7, far = CAM + 2.7;
      scene.frame(t, parts);
      const z = scene.size || 1, c = scene.centre || [0, 0, 0];
      for (const q of parts) {
        if (q.hide) continue;
        if (z !== 1) { q.m = q.m.map(x => x * z); q.o = q.o.map((x, n) => c[n] + (x - c[n]) * z); }
        q.mi = M.inv(q.m);
        q.nm = M.t(q.mi);
      }
      g.uniformMatrix4fv(u.u_proj, false, [f / a, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0]);
      g.uniform2f(u.u_res, W, H);
      g.uniform4f(u.u_look, LOOK.gam, LOOK.smooth, (scene.soft ?? SOFT) * H / 1842, CAM * H / 2);
      g.uniform1f(u.u_seed, (t * 7 % 1) * 91);
      bound = null;
      if (fitMelt(W, H)) {
        into(melt.fbNear, [1, 1, 1, 1], null, null);
        drawParts(0);
        into(melt.fbBack, [0, 0, 0, 0], null, melt.near);
        drawParts(1);
        into(null, [0, 0, 0, 0], melt.back, melt.near);
        drawParts(2);
      } else {
        into(null, [0, 0, 0, 0], null, null);
        drawParts(3);
      }
    }
    F.loop(t => draw(t));
    return {draw, parts};
  }

  // ---------------------------------------------------------------- scenes
  // The five shapes. Every move's round divides an hour, so the hour
  // starting again is never seen. ROUND: the seconds of one round, as the
  // flower's 15 second loop.
  const ROUND = 15;
  const V = {
    norm: v => { const l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; },
    cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    add: (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k],
    scl: (a, k) => [a[0] * k, a[1] * k, a[2] * k],
  };
  // A part's own x, y and z axes, each as long as the part is that way.
  const cols = (x, y, z) => [...x, ...y, ...z];
  // A push that comes every `every` seconds from `off` and lasts `dur`: how
  // many pushes are done at t, the one under way counted by its share.
  // Pushes may overlap, so a move never has to wait for a round to end.
  const train = (t, every, off, dur, f = surge) => {
    const n = Math.floor((t - off) / every);
    if (n < 0) return 0;
    let done = 0;
    for (let j = Math.max(0, n - 3); j <= n; j++) done += f((t - off - j * every) / dur);
    return done + Math.max(0, n - 3);
  };

  const scenes = {
    // Soft stack: eight fat soft square slabs, each turned a little past the
    // one below. A twist runs up the stack and winds it up, a second runs up
    // after it, then two run down from the top and wind it back, so the
    // round's two halves differ. Each slab turns a quarter a twist, a little
    // after its neighbour. The colour runs down the stack as one band and
    // pours on with every twist, half the loop, quicker than the turn, so
    // it rests on red to maroon or on navy to blue and only passes the
    // green seam. (Judges, 2026-11-05: "7 or 8
    // fatter slabs with bigger corner radii", "one colour band down the
    // whole stack", "the twist repeats every 7.5 seconds".)
    stack: (at = {}) => {
      const N = 8, W = .32, T = .066, GAP = .142, X = at.x ?? 0, Y = at.y ?? 0, TILT = .42;
      const DUR = 2.8, LAG = .16, REST = .12;
      const lean = M.of(M.rz(-.03), M.rx(TILT));
      // Each twist: when it starts in the round, which way it turns, and
      // whether it climbs (1) or falls (-1).
      const TWISTS = [[0, 1, 1], [3.75, 1, 1], [7.5, -1, -1], [11.25, -1, -1]];
      return {
        size: at.size, centre: [X, Y, 0],
        meshes: {slab: {kind: 'slab', size: [W, T, W], edge: T * .97, corner: .15}},
        count: N,
        frame(t, parts) {
          for (let i = 0; i < N; i++) {
            let turn = 0, pour = 0, bump = 0;
            for (const [off, way, climb] of TWISTS) {
              const step = (climb > 0 ? i : N - 1 - i) * LAG;
              turn += way * train(t, ROUND, off + step, DUR);
              pour += train(t, ROUND, off + step * .3, DUR * .7);
              const x = ((t - off - step) % ROUND + ROUND) % ROUND / DUR;
              if (x < 1) bump += Math.sin(Math.PI * Math.min(1, x * 1.6)) * (1 - x);
            }
            const puff = 1 + .05 * bump;
            const m = M.of(lean, M.ry(turn * Math.PI / 2 + i * REST), M.size(puff, 1, puff));
            const o = M.apply(lean, [0, (i - (N - 1) / 2) * GAP + .016 * bump, 0]);
            parts[i] = {mesh: 'slab', m, o: [o[0] + X, o[1] + Y, o[2]], place: 1 - i * .045 - .5 * pour, span: .4};
          }
        },
      };
    },

    // Petal orb: 36 fat petals laid on a ball like the scales of a cone, on
    // the golden angle, each lifted a little at its tip so it lies over the
    // next and does not cut through it. They lift further from the top
    // down, as if the ball breathes out, then settle back from the bottom
    // up. The colour falls in one band from top to bottom and pours on as
    // the ball opens and closes. The ball turns once a minute and nods.
    orb: (at = {}) => {
      const N = 36, RAD = .4, LEN = .25, WID = .19, TH = .085, REST = .2, OPEN = .5, X = at.x ?? -.9, Y = at.y ?? 0;
      const GOLD = Math.PI * (3 - Math.sqrt(5));
      const pts = Array.from({length: N}, (_, i) => {
        const y = .96 - 1.92 * (i + .5) / N, r = Math.sqrt(1 - y * y), a = i * GOLD;
        const n = [r * Math.cos(a), y, r * Math.sin(a)], east = V.norm(V.cross([0, 1, 0], n));
        return {n, y, east, north: V.cross(n, east)};
      });
      return {
        size: at.size, centre: [X, Y, 0],
        meshes: {petal: {kind: 'ball'}},
        count: N,
        frame(t, parts) {
          const s = ((t % ROUND) + ROUND) % ROUND, k = Math.floor(t / ROUND);
          const spin = M.of(M.rx(.32 + .08 * Math.sin(TAU * t / 30)), M.ry(TAU * t / 60));
          pts.forEach((p, i) => {
            const f = (1 - p.y) / 2;
            const o1 = smooth((s - 1 - f * 3) / 2.6), o2 = smooth((s - 8.5 - (1 - f) * 3) / 2.6);
            const al = REST + OPEN * (o1 - o2) * (.5 + .5 * Math.sin(Math.PI * (.15 + .7 * (1 - Math.abs(p.y)))));
            const along = V.add(V.scl(p.north, Math.cos(al)), p.n, Math.sin(al));
            const up = V.add(V.scl(p.north, -Math.sin(al)), p.n, Math.cos(al));
            const size = .72 + .28 * Math.sqrt(1 - p.y * p.y);
            const m = M.of(spin, cols(V.scl(along, LEN * size), V.scl(up, TH * size), V.scl(p.east, WID * size)));
            const o = M.apply(spin, V.add(V.scl(p.n, RAD), along, LEN * size * .62));
            parts[i] = {mesh: 'petal', m, o: [o[0] + X, o[1] + Y, o[2]], place: .64 + .3 * f - .5 * (o1 + o2) - k, span: .4};
          });
        },
      };
    },

    // Soft rings: three fat soft rings, one inside the next. Each keeps
    // turning over out of their shared plane, the outer one first, about
    // one way and then about the other; the pushes are long and overlap,
    // so the rings never lie flat together (judges, 2026-11-05: "looks like
    // a dartboard", "never lie flat into a target"). The whole set turns
    // once a minute. Rings of different sizes round one middle never touch.
    rings: (at = {}) => {
      const RS = [.8, .56, .32], TUBE = .105, X = at.x ?? 0, Y = at.y ?? 0;
      return {
        size: at.size, centre: [X, Y, 0], soft: 16,
        meshes: Object.fromEntries(RS.map((R, i) => ['ring' + i, {kind: 'ring', R, r: TUBE}])),
        count: RS.length,
        frame(t, parts) {
          const base = M.of(M.rz(.14), M.rx(Math.PI / 2 - .62), M.ry(TAU * t / 60));
          RS.forEach((R, i) => {
            const a1 = train(t, ROUND, .2 + i * .5, 8.5), a2 = train(t, ROUND, 7.7 + (RS.length - 1 - i) * .5, 8.5);
            const w = i % 2 ? -1 : 1;
            const m = M.of(base, M.axis([1, 0, 0], TAU * a1 * w + .5 * w), M.axis([0, 0, 1], -TAU * a2 * w + .3));
            parts[i] = {mesh: 'ring' + i, m, o: [X, Y, 0], place: .3 + i * .13 - .5 * (a1 + a2), span: .36};
          });
        },
      };
    },

    // Pinwheel: sixteen fat soft blades round a soft middle, big, with its
    // middle near the corner, so part of it rises into the screen like a
    // sun. Twice a round a twist runs round the ring: each blade turns half
    // over about its own length, a little after the one before, and grows a
    // little as it turns. The blades start clear of the middle, so their
    // roots never cross into thin slivers. The wheel turns once a minute.
    pinwheel: (at = {}) => {
      const N = 16, LEN = .7, WID = .16, TH = .085, X = at.x ?? 1.2, Y = at.y ?? -.38;
      const view = M.of(M.rx(.36), M.ry(.24));
      return {
        size: at.size, centre: [X, Y, 0],
        meshes: {blade: {kind: 'ball'}},
        count: N + 1,
        frame(t, parts) {
          const spin = TAU * t / 60;
          for (let i = 0; i < N; i++) {
            const a = spin + TAU * i / N;
            let twist = 0, bump = 0;
            for (const off of [.4, 7.9]) {
              twist += train(t, ROUND, off + 3 * i / N, 2.6, ease);
              const x = ((t - off - 3 * i / N) % ROUND + ROUND) % ROUND / 2.6;
              if (x < 1) bump += Math.sin(Math.PI * x);
            }
            const dir = [Math.cos(a), Math.sin(a), 0], side = [-Math.sin(a), Math.cos(a), 0], len = LEN * (1 + .05 * bump);
            const blade = M.of(M.axis(dir, Math.PI * twist + .5), cols(V.scl(dir, len / 2), V.scl(side, WID), [0, 0, TH]));
            const c = V.scl(dir, len * .5 + .1);
            const o = M.apply(view, [c[0], c[1], c[2] + .03 * bump]);
            parts[i] = {mesh: 'blade', m: M.of(view, blade), o: [o[0] + X, o[1] + Y, o[2]], place: .56 + .12 * Math.sin(TAU * i / N) - twist / 2, span: .42};
          }
          // The middle: a soft dome in the navy of the loop, over the roots.
          const o = M.apply(view, [0, 0, .04]);
          parts[N] = {mesh: 'blade', m: M.of(view, M.size(.15, .15, .085)), o: [o[0] + X, o[1] + Y, o[2]], place: .7, span: .12};
        },
      };
    },

    // Soft wreath: sixteen fat petals side by side in one ring, each
    // pointing out from the middle, each turned about the ring a little
    // more than the one before, so the ring winds once round as it goes.
    // Twice a round the wreath rolls inside out, a half turn, like a smoke
    // ring, the roll running round it, and the colour pours on with it.
    // Petals side by side round a ring never cut through each other,
    // whichever way each one turns. The wreath lies tilted toward you and
    // turns once a minute.
    wreath: (at = {}) => {
      const N = 16, R = .6, LEN = .25, WID = .115, TH = .12, X = at.x ?? 0, Y = at.y ?? .4;
      return {
        size: at.size, centre: [X, Y, 0], soft: 12,
        meshes: {petal: {kind: 'ball'}},
        count: N,
        frame(t, parts) {
          const view = M.of(M.rx(.82), M.rz(.08), M.ry(-TAU * t / 60));
          for (let i = 0; i < N; i++) {
            const ph = TAU * i / N;
            // The roll reaches each petal a little after the one before.
            const roll = train(t, ROUND / 2, .3 + 1.6 * i / N, 3.4) / 2;
            const th = TAU * (i / N + roll);
            const out = [Math.cos(ph), 0, Math.sin(ph)], tan = [-Math.sin(ph), 0, Math.cos(ph)];
            const len = V.add(V.scl(out, Math.cos(th)), [0, 1, 0], Math.sin(th));
            const flat = V.cross(tan, len);
            const m = M.of(view, cols(V.scl(len, LEN), V.scl(flat, TH), V.scl(tan, WID)));
            const o = M.apply(view, V.scl(out, R));
            parts[i] = {mesh: 'petal', m, o: [o[0] + X, o[1] + Y, o[2]], place: .55 + .2 * Math.sin(ph) - roll, span: .42};
          }
        },
      };
    },
  };

  window.SoftShapes = {start, scenes, LOOK, POS, SOFT, CAM, ROUND, M, ease, surge, smooth, clamp01, TAU};
})();
