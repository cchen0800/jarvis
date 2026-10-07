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
const SUN = new THREE.Vector3(0.6, 0.7, 0.55).normalize();   // from the upper right, as on the box

const VERT = `
attribute float near;
varying vec3 vN; varying vec3 vP; varying float vNear;
void main() {
  vec4 p = modelViewMatrix * vec4(position, 1.0);
  vN = normalMatrix * normal; vP = p.xyz; vNear = near;
  gl_Position = projectionMatrix * p;
}`;
const FRAG = `
uniform vec3 uColor, uShade, uLight;
uniform float uRim, uRimK, uLit, uShine, uShineK, uNear;
varying vec3 vN; varying vec3 vP; varying float vNear;
void main() {
  vec3 n = normalize(vN);
  vec3 v = isOrthographic ? vec3(0.0, 0.0, 1.0) : normalize(-vP);
  float edge = 1.0 - smoothstep(0.0, 0.85, max(dot(n, v), 0.0));   // 1 at the outline of the shape
  float dark = 1.0 - smoothstep(-0.35, 0.55, dot(n, uLight));      // 1 on the side away from the light
  float fold = smoothstep(0.0, 0.7, vNear);                        // 1 deep in a fold or on the ground
  vec3 c = mix(uColor, uShade, clamp(uRim * uRimK * edge * edge + uLit * dark + uNear * fold, 0.0, 1.0));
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

// One picture in one look, for a page that draws once.
export function draw(renderer, scene, camera, lookName, opts) {
  setLook(lookName);
  const pen = inker(renderer);
  pen.render(scene, camera, opts);
  pen.dispose();
}
