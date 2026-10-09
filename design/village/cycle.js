// Day and night on the island, as in Minecraft (Chris, 2026-10-07): the sky
// turns once every 20 minutes. 10 minutes of day, 1.5 of sunset, 7 of night,
// 1.5 of sunrise. It is how the island looks, not the story's calendar: a
// story day is still one real day.
//
// The hour comes from the real time, so both TVs and the phone show the same
// sky: the minutes since 1970, modulo 20. A day has 1440 minutes, a whole
// number of cycles, so that is also the minutes since midnight modulo 20.
// The island app has it (build_theme.py puts this file in the app only).
// Theme 78 as a screensaver keeps the day: on 2026-10-06 Chris chose no night
// look for the screensavers.
//
//   phase(ms)        the sky at a time (ms since 1970): what part of the
//                    cycle, how far into it, how dark, how warm, where the
//                    sun and the moon are. No clock is read here.
//   makeSky(canvas)  the sun, the moon, the stars and the tint, as plain page
//                    parts right over the canvas (under the names):
//                    {show(phase, row, inPicture, {w, h, discs})}
//   makeBodies(THREE, layer)   the sun and the moon in the 3D picture (the
//                    web page): {group, show(phase or null, row, w, h)}

export const PARTS = [['day', 10], ['sunset', 1.5], ['night', 7], ['sunrise', 1.5]];   // minutes each
export const CYCLE = PARTS.reduce((s, [, m]) => s + m, 0);   // 20 minutes

const ease = t => t * t * (3 - 2 * t);

// The sky at `ms`. `minute` is 0 to 20 into the cycle, `part` its name and
// `t` 0 to 1 into that part. `dark` is 0 by day and 1 at night, `warm` is 1
// in the middle of a sunset or a sunrise. `sun` and `moon` are 0 to 1 across
// the sky while they are up (rising at 0, setting at 1), or null.
export function phase(ms) {
  const minute = ((ms / 60000) % CYCLE + CYCLE) % CYCLE;
  let at = 0, part = PARTS[0][0], t = 0;
  for (const [name, m] of PARTS) {
    if (minute < at + m) { part = name; t = (minute - at) / m; break; }
    at += m;
  }
  const dark = part === 'day' ? 0 : part === 'night' ? 1 : part === 'sunset' ? ease(t) : 1 - ease(t);
  const warm = part === 'sunset' || part === 'sunrise' ? Math.sin(Math.PI * t) : 0;
  // The sun is up from the start of sunrise to the end of sunset (13
  // minutes), the moon from the start of sunset to the end of sunrise (10).
  const sunUp = (minute + 1.5) % CYCLE, moonUp = minute - 10;
  const sun = sunUp < 13 ? sunUp / 13 : null;
  const moon = moonUp >= 0 ? moonUp / 10 : null;
  return {minute, part, t, dark, warm, sun, moon};
}

// The tint over the picture, multiplied in: white by day, deep blue at night
// (never black, so the houses, the paths and the Smiskis read from the
// couch), and a warm orange in the middle of a sunset or a sunrise.
const DAY = [255, 255, 255], NIGHT = [92, 116, 196], WARM = [255, 168, 120];
export function tint(p) {
  return DAY.map((d, i) => {
    const c = d + (NIGHT[i] - d) * p.dark;
    return Math.round(c + (WARM[i] - c) * p.warm * 0.7);
  });
}

// Where a body (the sun or the moon) is on its arc, `k` 0 to 1 across: left
// to right on a stage `w` wide and `h` high, up from the sea line `row` and
// down again. [x, y] in the stage's dots.
// `clear` is the least it climbs at its top. The web page turns its camera,
// so its band of sky may be thin: without it a midday sun sat half under
// the sea line (Chris, 2026-10-09: "theres an issue with the sun"). With it
// the top of the path stands a whole disc above the sea, off the top of the
// picture if the sky is that thin.
export function arc(k, row, w = 1920, h = 1080, clear = 0) {
  return [Math.round((0.08 + 0.84 * k) * w), Math.round(row - Math.sin(Math.PI * k) * Math.max(clear, Math.min(row - 60, 420 * h / 1080)) + 40)];
}

// The sky's own parts, over the canvas: the tint, then the stars, the sun and
// the moon in the band of sky above the sea. They are page parts, not part of
// the 3D picture, so they cost the TV almost nothing: one style change each a
// frame, and only when the value changes.
export function makeSky(canvas) {
  let after = canvas;
  const make = (css) => { const d = document.createElement('div'); d.style.cssText = css; after.after(d); after = d; return d; };
  const shade = make('position:absolute;inset:0;mix-blend-mode:multiply;pointer-events:none');
  const band = make('position:absolute;left:0;top:0;width:100%;overflow:hidden;pointer-events:none');
  const stars = document.createElement('div');
  // 70 stars at fixed places (the same on every TV), one dot each, over the
  // top of a stage `w` wide and `h` high (a phone held tall has more sky).
  // With `round` (the web page) they slide as the camera turns, as the sun
  // and the moon do. They are sown again one stage to the right, so the
  // picture shows two halves of one pattern that repeats round the sky
  // every stage's width: a sky 10 stages wide would be a 19,000 dot layer.
  let sown = '';
  const sow = (w, h, round = 0) => {
    if (sown === `${w}x${h}x${round}`) return;
    sown = `${w}x${h}x${round}`;
    let seed = 9;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, dots = [], tall = 520 * h / 1080;
    for (let i = 0; i < 70; i++) {
      const x = Math.round(rnd() * w), y = Math.round(rnd() * tall), big = rnd() < 0.2 ? 2 : 1;
      dots.push(`${x}px ${y}px 0 ${big}px #fff`);
      if (round) dots.push(`${x + w}px ${y}px 0 ${big}px #fff`);
    }
    stars.style.boxShadow = dots.join(',');
  };
  stars.style.cssText = 'position:absolute;left:0;top:0;width:2px;height:2px;border-radius:50%;opacity:0';
  sow(1920, 1080);
  const disc = (css) => { const d = document.createElement('div'); d.style.cssText = 'position:absolute;left:0;top:0;border-radius:50%;' + css; band.append(d); return d; };
  band.append(stars);
  const sun = disc('width:150px;height:150px;margin:-75px;background:radial-gradient(circle,#fffbe6 0 52%,#ffe08a 62%,rgba(255,214,120,0) 72%)');
  const moon = disc('width:110px;height:110px;margin:-55px;background:#f4f1e2;box-shadow:inset -22px -10px 0 #d9d4bd,0 0 40px 8px rgba(244,241,226,.35)');
  let last = {};
  const set = (el, key, v) => { if (last[key] !== v) { last[key] = v; el.style[key.split(':')[1]] = v; } };
  const place = (k, row, w, h) => { const [x, y] = arc(k, row, w, h); return `translate(${x}px,${y}px)`; };
  return {
    // `row` is how far down the stage the sea meets the sky. Close up it is
    // above the top of the picture: then there is no sky, and the sun and
    // moon are not drawn (F009: a band held at 120 px put a half sun on the
    // ground). Between, the sea line cuts them as they sink.
    // `inPicture` is true when the 3D picture draws the tint itself (ink.js
    // `plain`, D002b): then this layer stays off, or the town is dark twice.
    // `w` and `h` are the stage's size (1920 by 1080 on a TV). `discs: false`
    // leaves the sun and moon to the 3D picture (makeBodies). `turn` and
    // `across` (the camera's turn, and how many degrees the picture spans
    // from side to side) turn the stars with the camera.
    show(p, row, inPicture = false, {w = 1920, h = 1080, discs = true, turn = null, across = 0} = {}) {
      row = Math.max(0, Math.round(row));
      const round = turn !== null && across > 0;
      sow(w, h, round);
      if (round) set(stars, 'stars:transform', `translateX(${Math.round(((turn / across * w) % w + w) % w) - w}px)`);
      const [r, g, b] = tint(p);
      set(shade, 'shade:background', `rgb(${r},${g},${b})`);
      set(shade, 'shade:display', (p.dark || p.warm) && !inPicture ? '' : 'none');
      set(band, 'band:height', row + 'px');
      set(stars, 'stars:opacity', (p.dark * p.dark).toFixed(2));
      const up = row > 0 && discs;
      set(sun, 'sun:display', p.sun === null || !up ? 'none' : '');
      if (p.sun !== null && up) set(sun, 'sun:transform', place(p.sun, row, w, h));
      set(moon, 'moon:display', p.moon === null || !up ? 'none' : '');
      if (p.moon !== null && up) set(moon, 'moon:transform', place(p.moon, row, w, h));
    },
  };
}

// The sun and the moon in the 3D picture, for the web page (Chris,
// 2026-10-08: "there is a sun glitch"). As page parts they lay over the
// picture, so the moon covered the clouds and a rising sun covered the
// hills. Here each is a flat square drawn at the far end of the picture's
// depth: a cloud, a hill or the lighthouse in front covers it. It is cut at
// the line where the sea meets the sky, as the page parts were, and it sits
// on the GLOW layer (ink.js `plain`), so the night's tint does not darken
// it. Low in the sky the sun is warmer. `THREE` comes from the page, so this
// file still loads in Node (town_sim.mjs reads `phase`).
// How far round the sky the web page's sun and moon go from rising to
// setting, in degrees of the camera's turn.
export const BODY_SPAN = 120;

export function makeBodies(THREE, layer) {
  const QUAD = `uniform vec2 uAt, uHalf; varying vec2 vUv; varying float vY;
    void main() { vUv = position.xy; vec2 p = uAt + position.xy * uHalf; vY = p.y; gl_Position = vec4(p, 0.99999, 1.0); }`;
  const body = paint => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: {uAt: {value: new THREE.Vector2()}, uHalf: {value: new THREE.Vector2()}, uCut: {value: 0}, uWarm: {value: 0}},
      vertexShader: QUAD,
      fragmentShader: `uniform float uCut, uWarm; varying vec2 vUv; varying float vY;
        void main() { if (vY < uCut) discard; ${paint} }`,
    }));
    m.frustumCulled = false; m.renderOrder = -5; m.visible = false;
    m.layers.set(layer);
    return m;
  };
  // The page's sun: a 150 dot disc, white to gold, its edge fading out.
  const sun = body(`float d = length(vUv);
    vec3 core = vec3(1.0, 0.984, 0.902), mid = vec3(1.0, 0.878, 0.541), rim = vec3(1.0, 0.839, 0.471);
    vec3 c = d < 0.733 ? core : d < 0.875 ? mix(core, mid, (d - 0.733) / 0.142) : mix(mid, rim, min(1.0, (d - 0.875) / 0.141));
    gl_FragColor = vec4(mix(c, vec3(1.0, 0.66, 0.4), uWarm * 0.55), 1.0 - smoothstep(0.875, 1.0, d));`);
  // The page's moon: a 110 dot disc, shaded on its right, with a soft halo.
  const moon = body(`vec2 p = vUv * 2.0; float r = length(p);
    vec3 lit = vec3(0.957, 0.945, 0.886), dim = vec3(0.851, 0.831, 0.741);
    vec3 c = r < 1.0 && length(p - vec2(-0.4, 0.18)) > 1.0 ? dim : lit;
    gl_FragColor = vec4(c, max(1.0 - smoothstep(0.97, 1.0, r), 0.35 * (1.0 - smoothstep(0.78, 1.51, r))));`);
  const group = new THREE.Group();
  group.add(sun, moon);
  const far = new THREE.Vector3(), ahead = new THREE.Vector3();
  return {
    group,
    // `p` is the sky now (`phase`), or null to draw neither; the rest as
    // makeSky's `show`. With `camera`, each one keeps its own place in the
    // world, so it moves across the picture as the camera turns (Chris,
    // 2026-10-09: "make the sun move when i turn the camera"). Its way over
    // the sky spans BODY_SPAN degrees round, and at its top it stands where
    // the camera looks at turn 0. Off to the side or behind, it is not drawn.
    show(p, row, w, h, camera = null) {
      row = Math.max(0, Math.round(row));
      if (camera) camera.getWorldDirection(ahead);
      for (const [m, k, half, disc] of [[sun, p && p.sun, 75, 75], [moon, p && p.moon, 110, 55]]) {
        m.visible = row > 0 && typeof k === 'number';
        if (!m.visible) continue;
        let [x, y] = arc(k, row, w, h, disc + 52);
        const u = m.material.uniforms;
        if (camera) {
          const a = (180 - (k - 0.5) * BODY_SPAN) * Math.PI / 180;
          far.set(Math.sin(a), 0, Math.cos(a));
          if (far.dot(ahead) <= 0) { m.visible = false; continue; }
          far.multiplyScalar(1000).add(camera.position).project(camera);
          x = (far.x + 1) / 2 * w;
          if (Math.abs(far.x) > 1 + half / w * 2) { m.visible = false; continue; }
        }
        u.uAt.value.set(x / w * 2 - 1, 1 - y / h * 2);
        u.uHalf.value.set(half / w * 2, half / h * 2);
        u.uCut.value = 1 - row / h * 2;
      }
      sun.material.uniforms.uWarm.value = p && typeof p.sun === 'number' ? Math.max(0, 1 - Math.sin(Math.PI * p.sun) * 3) : 0;
    },
  };
}
