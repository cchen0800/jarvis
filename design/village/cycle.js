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
//                    {show(phase, row, inPicture)}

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
  // 70 stars at fixed places (the same on every TV), one dot each.
  let seed = 9, dots = [];
  const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  for (let i = 0; i < 70; i++) dots.push(`${Math.round(rnd() * 1920)}px ${Math.round(rnd() * 520)}px 0 ${rnd() < 0.2 ? 2 : 1}px #fff`);
  stars.style.cssText = `position:absolute;left:0;top:0;width:2px;height:2px;border-radius:50%;box-shadow:${dots.join(',')};opacity:0`;
  const disc = (css) => { const d = document.createElement('div'); d.style.cssText = 'position:absolute;left:0;top:0;border-radius:50%;' + css; band.append(d); return d; };
  band.append(stars);
  const sun = disc('width:150px;height:150px;margin:-75px;background:radial-gradient(circle,#fffbe6 0 52%,#ffe08a 62%,rgba(255,214,120,0) 72%)');
  const moon = disc('width:110px;height:110px;margin:-55px;background:#f4f1e2;box-shadow:inset -22px -10px 0 #d9d4bd,0 0 40px 8px rgba(244,241,226,.35)');
  let last = {};
  const set = (el, key, v) => { if (last[key] !== v) { last[key] = v; el.style[key.split(':')[1]] = v; } };
  // Where a body is on its arc: left to right, up from the sea and down again.
  const arc = (k, row) => `translate(${Math.round((0.08 + 0.84 * k) * 1920)}px,${Math.round(row - Math.sin(Math.PI * k) * Math.min(row - 60, 420) + 40)}px)`;
  return {
    // `row` is how far down the 1080 high stage the sea meets the sky. Close
    // up it is above the top of the picture: then there is no sky, and the
    // sun and moon are not drawn (F009: a band held at 120 px put a half sun
    // on the ground). Between, the sea line cuts them as they sink.
    // `inPicture` is true when the 3D picture draws the tint itself (ink.js
    // `plain`, D002b): then this layer stays off, or the town is dark twice.
    show(p, row, inPicture = false) {
      row = Math.max(0, Math.round(row));
      const [r, g, b] = tint(p);
      set(shade, 'shade:background', `rgb(${r},${g},${b})`);
      set(shade, 'shade:display', (p.dark || p.warm) && !inPicture ? '' : 'none');
      set(band, 'band:height', row + 'px');
      set(stars, 'stars:opacity', (p.dark * p.dark).toFixed(2));
      const up = row > 0;
      set(sun, 'sun:display', p.sun === null || !up ? 'none' : '');
      if (p.sun !== null && up) set(sun, 'sun:transform', arc(p.sun, row));
      set(moon, 'moon:display', p.moon === null || !up ? 'none' : '');
      if (p.moon !== null && up) set(moon, 'moon:transform', arc(p.moon, row));
    },
  };
}
