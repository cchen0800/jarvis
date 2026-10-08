// The drawn look: the Smiski box, with a little more depth.
//
// The box is a flat drawing. Each shape is one colour, a little darker near
// its edge, with a dark green line around it. This file draws a 3D scene that
// way, in three steps:
//   1. Colour. Each thing is its flat colour, darker near its edge, in folds
//      and on the side away from the light. How much is set by the look.
//   2. Shape. The same scene again, kept as "which way does this point face"
//      and "how far away is it".
//   3. Line. Where step 2 jumps (one thing ends and another starts, or a
//      surface folds), the picture gets a dark line.
//
// There is one look at a time for the whole page, and it can change while the
// page runs: setLook('toy', 0.6) fades to the other look in 0.6 seconds.
// Nothing is built again for that. A look is only five numbers.
//
// Colours go to the screen as they are written, with no camera-style
// correction, so '#d5e5cb' on the page is '#d5e5cb' in the file.
import * as THREE from 'three';

THREE.ColorManagement.enabled = false;

// rim: how dark the edges of a shape get. lit: how dark the side away from
// the light gets. near: how dark a fold gets (under an arm, at the ground).
// line: the outline, 1 is the width on the box and 0 is none. shine: a soft
// bright spot, as on a vinyl toy.
//   toy   "C": no line, like a soft toy. Chris's pick since he saw the town on
//         the TV the evening of 2026-10-06 ("we want shape C tho").
//   soft  "B": the box, with a pen line and a light and a dark side. His
//         first pick that day. It stays one flip away.
//   box   the flattest ("A"), the closest to the box. Not offered as a choice.
export const LOOKS = {
  soft: {name: 'Drawn', rim: 0.4, lit: 0.55, near: 0.75, line: 1.0, shine: 0},
  toy: {name: 'Soft toy', rim: 0.2, lit: 0.9, near: 0.9, line: 0, shine: 0.05},
  box: {name: 'Flat', rim: 0.55, lit: 0.0, near: 0.5, line: 1.0, shine: 0},
};
export const DEFAULT_LOOK = 'toy';
const PARTS = ['rim', 'lit', 'near', 'line', 'shine'];

// The look on screen now. Every material reads these same five numbers, so a
// change here changes every thing at once.
const now = Object.fromEntries(PARTS.map(k => [k, {value: LOOKS[DEFAULT_LOOK][k]}]));
let from = null, goal = LOOKS[DEFAULT_LOOK], spent = 0, span = 0, name = DEFAULT_LOOK;

// Change the look. With seconds, it fades there (call tick() each frame).
// A name that is not a look gives the default one. Answers the look now set.
export function setLook(look, seconds = 0) {
  if (!LOOKS[look]) look = DEFAULT_LOOK;
  name = look; goal = LOOKS[look];
  if (seconds > 0) { from = Object.fromEntries(PARTS.map(k => [k, now[k].value])); spent = 0; span = seconds; }
  else { from = null; for (const k of PARTS) now[k].value = goal[k]; }
  return look;
}
export const lookNow = () => name;
// Move a fade on by dt seconds. Answers true while the picture still changes.
export function tick(dt) {
  if (!from) return false;
  spent += dt;
  const t = Math.min(spent / span, 1), e = t * t * (3 - 2 * t);
  for (const k of PARTS) now[k].value = from[k] + (goal[k] - from[k]) * e;
  if (t >= 1) from = null;
  return true;
}

const light = {value: new THREE.Vector3(0, 0, 1)};   // towards the light, as the camera sees it
// The sun stands still in the world while the camera circles: high, and from
// the right of the front view, so every house has a sunny wall and a shady
// one, and the shady one swaps sides when the camera is round the back.
export const SUN = new THREE.Vector3(0.75, 0.65, 0.2).normalize();
// Where a shadow falls on flat ground, for each unit of height of the thing
// that casts it: [x, z]. Away from the sun, so to the left and a little back.
export const FALL = [-SUN.x / SUN.y, -SUN.z / SUN.y];

const VERT = `
attribute float near;
varying vec3 vN; varying vec3 vP; varying float vNear;
void main() {
  vec4 p = modelViewMatrix * vec4(position, 1.0);
  vN = normalMatrix * normal; vP = p.xyz; vNear = near;
  gl_Position = projectionMatrix * p;
}`;
// How the sun tints a colour: a little warm where it shines, and a little
// blue and green where it does not, so a shady side stays soft, not grey.
const TINT = `
const vec3 SUNNY = vec3(1.07, 1.04, 0.97);
const vec3 SHADY = vec3(0.86, 0.91, 0.98);`;
const FRAG = `${TINT}
uniform vec3 uColor, uShade, uLight;
uniform float uRim, uRimK, uLit, uShine, uShineK, uNear;
varying vec3 vN; varying vec3 vP; varying float vNear;
void main() {
  vec3 n = normalize(vN);
  vec3 v = isOrthographic ? vec3(0.0, 0.0, 1.0) : normalize(-vP);
  float edge = 1.0 - smoothstep(0.0, 0.85, max(dot(n, v), 0.0));   // 1 at the outline of the shape
  float dark = 1.0 - smoothstep(-0.9, 0.8, dot(n, uLight));        // 1 on the side away from the light
  float fold = smoothstep(0.0, 0.7, vNear);                        // 1 deep in a fold or on the ground
  vec3 c = mix(uColor, uShade, clamp(uRim * uRimK * edge * edge + uLit * dark + uNear * fold, 0.0, 1.0));
  c *= mix(vec3(1.0), mix(SUNNY, SHADY, dark), uLit);             // a warm sunny side, a cool shady side
  c += uShine * uShineK * pow(max(dot(n, normalize(uLight + v)), 0.0), 14.0);
  gl_FragColor = vec4(c, 1.0);
}`;

// The darker tone of a colour: deeper and a little richer. Yellow goes
// towards orange and green towards blue, as a painter would mix them.
export function shadeOf(color) {
  const h = {};
  new THREE.Color(color).getHSL(h);
  const turn = h.h > 0.08 && h.h < 0.2 ? -0.03 : h.h >= 0.2 && h.h < 0.6 ? 0.02 : -0.01;
  return new THREE.Color().setHSL((h.h + turn + 1) % 1, Math.min(h.s * 1.2 + 0.05, 1), h.l * 0.78);
}

// The material for one colour. `shade` names its darker tone (else it is
// worked out). `rim` and `shine` make this one thing more or less so.
export function paint(color, o = {}) {
  return new THREE.ShaderMaterial({
    vertexShader: VERT, fragmentShader: FRAG,
    uniforms: {
      uColor: {value: new THREE.Color(color)}, uShade: {value: o.shade ? new THREE.Color(o.shade) : shadeOf(color)},
      uLight: light, uRim: now.rim, uLit: now.lit, uNear: now.near, uShine: now.shine,
      uRimK: {value: o.rim ?? 1}, uShineK: {value: o.shine ?? 1},
    },
  });
}

// A soft dark patch on the ground under a thing. It is on layer 1, so it gets
// no outline.
export function blob(color, w, d, alpha = 0.55) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, d), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: {uColor: {value: new THREE.Color(color)}, uAlpha: {value: alpha}},
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform vec3 uColor; uniform float uAlpha; varying vec2 vUv;
      void main() { float a = smoothstep(1.0, 0.2, length(vUv - 0.5) * 2.0); gl_FragColor = vec4(uColor, a * a * uAlpha); }`,
  }));
  m.rotation.x = -Math.PI / 2;
  m.layers.set(1);
  return m;
}

// The same soft patches for many things that move: one draw for all of them.
// `count` patches; put each with setMatrixAt (its place, and how wide and how
// deep it is), then set instanceMatrix.needsUpdate.
export function blobs(color, count, alpha = 0.55) {
  const geo = new THREE.PlaneGeometry(1, 1);
  geo.rotateX(-Math.PI / 2);
  const m = new THREE.InstancedMesh(geo, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false,
    uniforms: {uColor: {value: new THREE.Color(color)}, uAlpha: {value: alpha}},
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * instanceMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform vec3 uColor; uniform float uAlpha; varying vec2 vUv;
      void main() { float a = smoothstep(1.0, 0.2, length(vUv - 0.5) * 2.0); gl_FragColor = vec4(uColor, a * a * uAlpha); }`,
  }), count);
  m.layers.set(1);
  m.frustumCulled = false;
  return m;
}

// ---- many still things as one mesh ----
// A town is hundreds of small shapes. Drawn one by one, each costs the TV a
// little work on every frame. fuse() makes one mesh of all the shapes under
// `root` that paint() coloured: each point then carries its own colour, its
// darker tone, and how much edge and shine it gets. The picture is the same.
// A thing marked userData.alone (and all inside it) is left as it is: a
// thing that moves. Things on layer 1 (no pen line) become a second mesh.
// A shape inside a group marked userData.house = i carries i + 1 in aHouse
// (0 for the rest), and uGone[i + 1] says how far that house has faded: 0
// solid, 1 gone. A faded house drops every other dot in a fine pattern, so
// it stays solid to the graphics card and needs no sorting (F015b).
const VERT_MANY = `
attribute float near; attribute vec3 aColor; attribute vec3 aShade; attribute vec2 aK;
varying vec3 vN; varying vec3 vP; varying float vNear; varying vec3 vColor; varying vec3 vShade; varying vec2 vK;
#ifdef HOUSES
attribute float aHouse; uniform float uGone[HOUSES]; varying float vGone;
#endif
void main() {
  vec4 p = modelViewMatrix * vec4(position, 1.0);
  vN = normalMatrix * normal; vP = p.xyz; vNear = near; vColor = aColor; vShade = aShade; vK = aK;
#ifdef HOUSES
  vGone = uGone[int(aHouse + 0.5)];
#endif
  gl_Position = projectionMatrix * p;
}`;
const FRAG_MANY = FRAG
  .replace('uniform vec3 uColor, uShade, uLight;', 'uniform vec3 uLight; varying vec3 vColor; varying vec3 vShade; varying vec2 vK;')
  .replace('uniform float uRim, uRimK, uLit, uShine, uShineK, uNear;', 'uniform float uRim, uLit, uShine, uNear;')
  .replace(/uColor/g, 'vColor').replace(/uShade/g, 'vShade').replace(/uRimK/g, 'vK.x').replace(/uShineK/g, 'vK.y')
  .replace('void main() {', `#ifdef HOUSES
varying float vGone;
#endif
void main() {
#ifdef HOUSES
  if (vGone > 0.0 && fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) < vGone) discard;
#endif`);
export function fuse(root) {
  root.updateMatrixWorld(true);
  const back = new THREE.Matrix4().copy(root.matrixWorld).invert(), sets = new Map();
  const houseOf = new Map();
  (function walk(o, house) {
    if (o.userData.alone) return;
    if (Number.isInteger(o.userData.house)) house = o.userData.house + 1;
    const u = o.isMesh && !o.isInstancedMesh && o.material.uniforms;
    if (u && u.uColor && u.uRimK && !o.material.transparent) {
      if (!sets.has(o.layers.mask)) sets.set(o.layers.mask, []);
      sets.get(o.layers.mask).push(o);
      houseOf.set(o, house);
    }
    for (const c of o.children) walk(c, house);
  })(root, 0);
  // One list of fades for all the meshes made here: root.userData.gone.
  const most = Math.max(0, ...houseOf.values());
  const gone = most ? {value: new Float32Array(most + 1)} : null;
  if (gone) root.userData.gone = gone.value;
  const made = [], v = new THREE.Vector3(), n = new THREE.Vector3(), place = new THREE.Matrix4(), turn = new THREE.Matrix3();
  for (const [mask, list] of sets) {
    let points = 0, corners = 0;
    for (const m of list) { points += m.geometry.attributes.position.count; corners += m.geometry.index ? m.geometry.index.count : m.geometry.attributes.position.count; }
    const at = new Float32Array(points * 3), face = new Float32Array(points * 3), shut = new Float32Array(points);
    const colour = new Uint8Array(points * 3), shade = new Uint8Array(points * 3), k = new Float32Array(points * 2), order = new Uint32Array(corners);
    const whose = new Float32Array(points), some = list.some(m => houseOf.get(m));
    let p = 0, c = 0;
    for (const m of list) {
      const g = m.geometry, P = g.attributes.position, N = g.attributes.normal, K = g.attributes.near, u = m.material.uniforms;
      place.multiplyMatrices(back, m.matrixWorld);
      turn.getNormalMatrix(place);
      const col = u.uColor.value, sh = u.uShade.value;
      for (let i = 0; i < P.count; i++) {
        v.fromBufferAttribute(P, i).applyMatrix4(place);
        n.fromBufferAttribute(N, i).applyMatrix3(turn).normalize();
        const q = p + i;
        at[q * 3] = v.x; at[q * 3 + 1] = v.y; at[q * 3 + 2] = v.z;
        face[q * 3] = n.x; face[q * 3 + 1] = n.y; face[q * 3 + 2] = n.z;
        shut[q] = K ? K.getX(i) : 0;
        colour[q * 3] = Math.round(col.r * 255); colour[q * 3 + 1] = Math.round(col.g * 255); colour[q * 3 + 2] = Math.round(col.b * 255);
        shade[q * 3] = Math.round(sh.r * 255); shade[q * 3 + 1] = Math.round(sh.g * 255); shade[q * 3 + 2] = Math.round(sh.b * 255);
        k[q * 2] = u.uRimK.value; k[q * 2 + 1] = u.uShineK.value;
        whose[q] = houseOf.get(m);
      }
      if (g.index) for (let i = 0; i < g.index.count; i++) order[c++] = p + g.index.getX(i);
      else for (let i = 0; i < P.count; i++) order[c++] = p + i;
      p += P.count;
    }
    for (const m of list) { m.removeFromParent(); m.geometry.dispose(); m.material.dispose(); }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(at, 3));
    geo.setAttribute('normal', new THREE.BufferAttribute(face, 3));
    geo.setAttribute('near', new THREE.BufferAttribute(shut, 1));
    geo.setAttribute('aColor', new THREE.BufferAttribute(colour, 3, true));
    geo.setAttribute('aShade', new THREE.BufferAttribute(shade, 3, true));
    geo.setAttribute('aK', new THREE.BufferAttribute(k, 2));
    geo.setIndex(new THREE.BufferAttribute(order, 1));
    if (some) geo.setAttribute('aHouse', new THREE.BufferAttribute(whose, 1));
    const mesh = new THREE.Mesh(geo, new THREE.ShaderMaterial({
      vertexShader: VERT_MANY, fragmentShader: FRAG_MANY,
      uniforms: {uLight: light, uRim: now.rim, uLit: now.lit, uNear: now.near, uShine: now.shine, ...(some ? {uGone: gone} : {})},
      defines: some ? {HOUSES: most + 1} : {},
    }));
    mesh.layers.mask = mask;
    mesh.frustumCulled = false;
    root.add(mesh);
    made.push(mesh);
  }
  return made;
}

// The paint for ground whose colours are a picture seen from above (`map`).
// A slope that faces away from the light is darker, as with paint().
export function paintMap(map) {
  return new THREE.ShaderMaterial({
    uniforms: {tMap: {value: map}, uLight: light, uLit: now.lit},
    vertexShader: 'varying vec3 vN; varying vec2 vUv; void main() { vN = normalMatrix * normal; vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `${TINT} uniform sampler2D tMap; uniform vec3 uLight; uniform float uLit; varying vec3 vN; varying vec2 vUv;
      void main() {
        vec3 c = texture2D(tMap, vUv).rgb;
        float dark = 1.0 - smoothstep(-0.9, 0.8, dot(normalize(vN), uLight));
        c = mix(c, c * vec3(0.64, 0.70, 0.82), clamp(uLit * dark, 0.0, 1.0));
        gl_FragColor = vec4(c * mix(vec3(1.0), mix(SUNNY, SHADY, dark), uLit), 1.0);
      }`,
  });
}

// Draw a scene as it is, with no pen line: for a page whose camera moves, so
// that nothing of the picture can be kept from one frame to the next.
// `night` is the tint of the hour as [r, g, b] 0 to 255 (cycle.js `tint`),
// or null by day. At night the town is drawn without the things on the GLOW
// layer, the tint is multiplied over it, and then the glows are drawn on
// top: so a lamp, a lit window and the lighthouse's beam stay bright (D002b).
export const GLOW = 2;
let dim = null, dimScene = null, dimCam = null;   // made on the first night
function makeDim() {
  dim = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false, vertexShader: QUAD,
    fragmentShader: 'uniform vec3 uTint; void main() { gl_FragColor = vec4(uTint, 1.0); }',
    uniforms: {uTint: {value: new THREE.Vector3(1, 1, 1)}},
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.DstColorFactor, blendDst: THREE.ZeroFactor,
  }));
  dim.frustumCulled = false;
  dimScene = new THREE.Scene(); dimCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  dimScene.add(dim);
}
export function plain(renderer, scene, camera, night = null) {
  camera.updateMatrixWorld();
  camera.layers.enableAll();
  light.value.copy(SUN).transformDirection(camera.matrixWorldInverse);
  if (!night) { renderer.render(scene, camera); return; }
  camera.layers.disable(GLOW);
  renderer.render(scene, camera);
  const auto = renderer.autoClear;
  renderer.autoClear = false;
  if (!dim) makeDim();
  dim.material.uniforms.uTint.value.set(night[0] / 255, night[1] / 255, night[2] / 255);
  renderer.render(dimScene, dimCam);
  camera.layers.set(GLOW);
  renderer.render(scene, camera);
  renderer.autoClear = auto;
  camera.layers.enableAll();
}

const LINE = `
uniform sampler2D tColor, tShape, tDepth;
uniform vec2 uPx, uView;
uniform vec3 uInk;
uniform float uNear, uFar, uOrtho, uPxWorld, uLine, uStrength;
varying vec2 vUv;
float depthAt(vec2 uv) {
  float d = texture2D(tDepth, uv).x;
  return uOrtho > 0.5 ? uNear + d * (uFar - uNear) : uNear * uFar / (uFar - d * (uFar - uNear));
}
// Where a pixel is, as the camera sees it.
vec3 placeAt(vec2 uv, float z) {
  return vec3((uv * 2.0 - 1.0) * uView * (uOrtho > 0.5 ? 1.0 : z), -z);
}
void main() {
  vec4 c = texture2D(tColor, vUv);
  float z0 = depthAt(vUv);
  // The line is thinner on far things. Use the nearest thing around this
  // pixel, so the line has one width on both sides of an edge.
  float far = uLine / (uPxWorld * (uOrtho > 0.5 ? 1.0 : z0));   // the width here, in pixels, if this is the nearest thing
  float zMin = z0;
  for (int i = 0; i < 8; i++) {
    float a = float(i) * 0.7854;
    zMin = min(zMin, depthAt(vUv + vec2(cos(a), sin(a)) * max(far, 3.0) * 2.0 * uPx));
  }
  float r = clamp(uLine / (uPxWorld * (uOrtho > 0.5 ? 1.0 : zMin)), 0.8, 16.0);
  bool sky0 = z0 > uFar * 0.98;
  vec3 n0 = sky0 ? vec3(0.0, 0.0, 1.0) : normalize(texture2D(tShape, vUv).xyz * 2.0 - 1.0);
  vec3 p0 = placeAt(vUv, z0);
  float line = 0.0;
  for (int i = 0; i < 16; i++) {
    float a = float(i) * 0.7854 + (i < 8 ? 0.0 : 0.3927);
    float rr = i < 8 ? r : r * 0.5;
    // The middle of a real pixel, so its place and its distance belong together.
    vec2 uv = (floor((vUv + vec2(cos(a), sin(a)) * rr * uPx) / uPx) + 0.5) * uPx;
    float z1 = depthAt(uv);
    bool sky1 = z1 > uFar * 0.98;
    // A jump: the place next to this one is not on the flat surface through
    // this one. A wall or a floor seen from the side has no jump.
    float step = rr * uPxWorld * (uOrtho > 0.5 ? 1.0 : min(z0, z1));
    float jump = abs(dot(n0, placeAt(uv, z1) - p0)) - step * 0.7;
    line = max(line, smoothstep(0.0, step, jump));
    // A fold: the two places face different ways.
    if (!sky0 && !sky1) {
      vec3 n1 = normalize(texture2D(tShape, uv).xyz * 2.0 - 1.0);
      line = max(line, smoothstep(0.3, 0.55, 1.0 - dot(n0, n1)));
    }
  }
  // The line goes over the picture. Where the sky is see-through (a page
  // that draws its own sky behind the canvas), the line itself is not.
  float s = line * uStrength;
  gl_FragColor = vec4(mix(c.rgb, uInk, s), mix(c.a, 1.0, s));
}`;
const COPY = 'uniform sampler2D tColor; varying vec2 vUv; void main() { gl_FragColor = texture2D(tColor, vUv); }';
const QUAD = 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }';

// inker(renderer) keeps what the three steps need between frames.
//   const pen = inker(renderer);  then each frame  pen.render(scene, camera);
// `width` is how wide the line is in the scene's own units (a Smiski is about
// 1 tall), so a far thing gets a thinner line. With no line in the look
// (the toy look), steps 2 and 3 are skipped and a frame costs much less.
// `samples` is how many times each dot's edge is measured in step 1 (4 is
// smooth, 0 is the cheapest). A sky set see-through on the renderer
// (setClearColor(colour, 0)) stays see-through in the picture.
export function inker(renderer, {samples = 4} = {}) {
  const size = new THREE.Vector2(), bg = new THREE.Color(), normal = new THREE.MeshNormalMaterial();
  let colour = null, shape = null;
  const lines = new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false, vertexShader: QUAD, fragmentShader: LINE,
    uniforms: {
      tColor: {value: null}, tShape: {value: null}, tDepth: {value: null}, uPx: {value: new THREE.Vector2()}, uView: {value: new THREE.Vector2()},
      uInk: {value: new THREE.Color()}, uNear: {value: 1}, uFar: {value: 100}, uOrtho: {value: 0}, uPxWorld: {value: 0}, uLine: {value: 0}, uStrength: {value: 1},
    },
  });
  const copy = new THREE.ShaderMaterial({depthTest: false, depthWrite: false, vertexShader: QUAD, fragmentShader: COPY, uniforms: {tColor: {value: null}}});
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), lines);
  quad.frustumCulled = false;
  const flat = new THREE.Scene(), flatCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  flat.add(quad);

  function fit() {
    const w = size.x, h = size.y;
    renderer.getDrawingBufferSize(size);
    if (colour && size.x === w && size.y === h) return;
    if (colour) { colour.dispose(); shape.dispose(); }
    colour = new THREE.WebGLRenderTarget(size.x, size.y, {samples});
    // Fine numbers for the facing: with coarse ones, far ground seen from the
    // side reads as a jump and gets a faint green band.
    shape = new THREE.WebGLRenderTarget(size.x, size.y, {minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, type: THREE.HalfFloatType});
    shape.depthTexture = new THREE.DepthTexture(size.x, size.y);
  }

  return {
    render(scene, camera, {ink = '#2d6b3a', width = 0.0062} = {}) {
      fit();
      camera.updateMatrixWorld();
      light.value.copy(SUN).transformDirection(camera.matrixWorldInverse);
      renderer.getClearColor(bg);
      const seeThrough = renderer.getClearAlpha();

      camera.layers.enableAll();
      renderer.setRenderTarget(colour);
      renderer.clear();
      renderer.render(scene, camera);

      const line = now.line.value;
      if (line > 0.01) {
        camera.layers.set(0);
        camera.layers.enable(GLOW);   // a lamp and a window keep their pen line
        scene.overrideMaterial = normal;
        renderer.setRenderTarget(shape);
        renderer.setClearColor(0x8080ff, 1);
        renderer.clear();
        renderer.render(scene, camera);
        scene.overrideMaterial = null;
        renderer.setClearColor(bg, seeThrough);
        camera.layers.enableAll();

        const ortho = camera.isOrthographicCamera, u = lines.uniforms;
        const half = ortho ? (camera.top - camera.bottom) / 2 : Math.tan(camera.fov * Math.PI / 360);   // half the height of the view
        u.tColor.value = colour.texture; u.tShape.value = shape.texture; u.tDepth.value = shape.depthTexture;
        u.uPx.value.set(1 / size.x, 1 / size.y); u.uView.value.set(half * size.x / size.y, half);
        u.uInk.value.set(ink); u.uNear.value = camera.near; u.uFar.value = camera.far; u.uOrtho.value = ortho ? 1 : 0;
        u.uPxWorld.value = 2 * half / size.y;
        // While the look changes, the line keeps its width and fades, so it
        // does not end as a thin line that snaps off.
        u.uLine.value = width / 2 * Math.min(line * 2, 1); u.uStrength.value = Math.min(line * 2, 1);
        quad.material = lines;
      } else {
        copy.uniforms.tColor.value = colour.texture;
        quad.material = copy;
      }
      renderer.setRenderTarget(null);
      renderer.render(flat, flatCam);
    },
    dispose() {
      if (colour) { colour.dispose(); shape.dispose(); colour = shape = null; }
      lines.dispose(); copy.dispose(); quad.geometry.dispose(); normal.dispose();
    },
  };
}

// For a scene where most things stand still and a few move: the town and its
// Smiskis. Drawing the whole town 30 times a second costs too much for a TV.
//   const kept = keeper(renderer);
//   kept.keep(scene, camera)     draws what is in the scene now, once, and
//                                keeps the picture and how far away each dot is
//   kept.render(scene, camera)   each frame: shows the kept picture, then
//                                draws what is in the scene now over it
// A page hides the things that move for keep(), and the things that stand
// still for render(). A thing that moves behind a still one stays hidden,
// because the kept picture knows how far away each of its dots is.
// This is for a look with no pen line (the toy look): the line would have to
// be drawn again for the whole picture on every frame.
const BACK = `precision highp sampler2D;
uniform sampler2D tColor, tDepth; varying vec2 vUv;
void main() { gl_FragColor = texture2D(tColor, vUv); gl_FragDepth = texture2D(tDepth, vUv).x; }`;
export function keeper(renderer, {samples = 4} = {}) {
  const size = new THREE.Vector2();
  let colour = null, deep = null;
  const back = new THREE.ShaderMaterial({
    depthFunc: THREE.AlwaysDepth, vertexShader: QUAD, fragmentShader: BACK,
    uniforms: {tColor: {value: null}, tDepth: {value: null}},
  });
  const copy = new THREE.ShaderMaterial({depthTest: false, depthWrite: false, vertexShader: QUAD, fragmentShader: COPY, uniforms: {tColor: {value: null}}});
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), back);
  quad.frustumCulled = false;
  const flat = new THREE.Scene(), flatCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  flat.add(quad);
  const aim = camera => {
    camera.updateMatrixWorld();
    camera.layers.enableAll();
    light.value.copy(SUN).transformDirection(camera.matrixWorldInverse);
  };
  const drop = () => { if (colour) { colour.dispose(); deep.depthTexture.dispose(); deep.dispose(); colour = deep = null; } };

  return {
    keep(scene, camera) {
      drop();
      renderer.getDrawingBufferSize(size);
      aim(camera);
      // Colour: drawn with smooth edges into a work surface, then copied to a
      // plain one, so the work surface (four times the size) is not kept.
      const smooth = new THREE.WebGLRenderTarget(size.x, size.y, {samples});
      renderer.setRenderTarget(smooth);
      renderer.clear();
      renderer.render(scene, camera);
      colour = new THREE.WebGLRenderTarget(size.x, size.y, {depthBuffer: false, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter});
      copy.uniforms.tColor.value = smooth.texture;
      quad.material = copy;
      renderer.setRenderTarget(colour);
      renderer.render(flat, flatCam);
      smooth.dispose();
      // How far away each dot is.
      deep = new THREE.WebGLRenderTarget(size.x, size.y, {minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter});
      deep.depthTexture = new THREE.DepthTexture(size.x, size.y);
      renderer.setRenderTarget(deep);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      back.uniforms.tColor.value = colour.texture; back.uniforms.tDepth.value = deep.depthTexture;
    },
    render(scene, camera) {
      if (!colour) return;
      aim(camera);
      const auto = renderer.autoClear;
      renderer.autoClear = false;
      renderer.setRenderTarget(null);
      quad.material = back;
      renderer.render(flat, flatCam);   // every dot of the picture, and its distance: nothing to clear first
      renderer.render(scene, camera);
      renderer.autoClear = auto;
    },
    dispose() { drop(); back.dispose(); copy.dispose(); quad.geometry.dispose(); },
  };
}

// One picture in one look, for a page that draws once.
export function draw(renderer, scene, camera, lookName, opts) {
  setLook(lookName);
  const pen = inker(renderer);
  pen.render(scene, camera, opts);
  pen.dispose();
}
