/*
  A living city. Chris, 2026-10-06: a picture of a crowded sunlit city seen
  from a cluttered room, and "permanent living cities" for the TVs, full
  screen, the news at the side and not in the old cards, and something to do
  with the remote. One painted backdrop fills the screen (tools/
  picture_theme.py scene paints it), and this file makes it live: nothing
  here is a loop of video, so the city never repeats.

    <link rel="stylesheet" href="frame.css"><link rel="stylesheet" href="city.css">
    <script src="frame.js" data-id="79-high-window" data-name="High window"></script>
    <script src="city.js"></script>
    <script>City({image: 'pictures/city-window.jpg', ...})</script>

  What moves on its own: cars on the roads, trains on the railway, small
  aircraft at every distance, now and then an airship or a flock of birds,
  sun glints on glass, steam from roofs and from the kettle, lights that
  blink on the masts, and the camera, which never quite holds still.

  Where the room's data lives. Nothing sits in a card:
    the board    one thing at the side of the room carries the news: a
                 green terminal, a split-flap board, a sheet of printed
                 paper, a sign of small lamps or a lit shop sign. A new
                 story arrives the way that thing would bring it (it types,
                 flaps, prints, scrolls or flickers).
    the screens  the city's own advertising screens show the time, the
                 story's photo, the song's cover and the weather. The rest
                 of the time they run adverts.
    the weather  rain, snow, fog and storm fall over the city itself.
    the days     the next four days (Frame.days) stand in the city's own
                 weather, never in a box over it (Chris, 2026-10-12). The
                 city's weather screen shows them, each day's name and
                 high. The temperature now is said once, beside the time.
                 A city with no weather screen puts the days under the
                 time on its clock screen. A weather screen with no days
                 to show is the sign of the sky alone.
    the lamps    lamps in the room are the room's real lights: lit in the
                 light's own colour, dim when it is off.

  The remote. On the screensaver, Up looks closer: the camera moves to a
  place in the city and names it. The arrows go from place to place, OK
  does that place's thing (the next story, another weather, an airship, a
  train, a light on or off), Back goes out again. tvos/standby.js hands the
  keys over; opened alone in a browser the keyboard does the same.

  What City() takes. Every point is in the picture's own pixels, as if the
  picture were 1920 by 1080:
    image    the backdrop, 16:9, in pictures/
    night    true for a city after sunset: cars and aircraft carry lights
    haze     'r,g,b' of the far air; far aircraft take this colour
    pal      the colours of the adverts
    window   the outline of the open air. Everything out of doors is drawn
             inside it, so an aircraft goes behind the wall of the room.
    cover    outlines of things in front of the view (a telescope, a plant)
    board    {kind, quad, clock, ...}: the news carrier. quad is its four
             corners, top left first, clockwise. clock: false leaves the
             time off it (a screen in the city shows it then).
    screens  [{quad, show, haze, glow}]: show is clock, news, song, weather
             or ads
    roads    [{path, cars, lanes, low}]: path is points [x, y, size], size being
             the length of a car there, so a far car is small and slow. low is
             for a road seen from near the ground: cars are drawn from the side.
    rails    [{path, cars, every, hide}]: the same kind of path for a train
    air      {x0, x1, top, horizon, count}: the band of sky aircraft cross
    ships    {y: [from, to], size: [from, to]}: where an airship crosses
    birds    {y: [from, to]}
    glints   [[x0, y0, x1, y1, how many]]: boxes of city where glass glints
    water    [[x0, y0, x1, y1, how many]]: boxes of sea that sparkle
    beacons  [[x, y, colour, seconds, size]]: lights that blink
    steam    [{at, size, indoors}]: where steam rises
    mist     [{box, n, alpha, size, speed}]: slow drifting cloud or haze
    dust     [x0, y0, x1, y1, how many]: dust in the sunlight of the room
    lamps    [{at, r}]: the room's lights, first lamp for the first light
    places   [{name, at, zoom, role, lamp, text, act}]: where Up looks. role
             is news, weather, song, sky, rail, light or view.
    under    'cloud' for a city above the clouds: no rain falls there
    days     where the next days stand: 'weather' (the weather screen),
             'clock' (the clock screen) or 'board' (the paper board prints
             them; the other boards do not). Left out, it is the weather
             screen, or the clock screen in a city that has none.

  ?map draws every one of these over the picture with a grid, to measure a
  new city by. ?look=2 opens on the third place. ?sky=rain is frame.js's.
  No colour is laid over the picture by the hour (Chris, 2026-10-06).
*/
(function () {
  'use strict';
  const W = 1920, H = 1080, TAU = Math.PI * 2;
  const R = Math.random;
  const rnd = (a, b) => a + R() * (b - a);
  const pick = list => list[Math.floor(R() * list.length)];
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const lerp = (a, b, u) => a + (b - a) * u;
  // A soft start and a soft stop: the bedroom TV shows a hard start as a jump.
  const smooth = u => { u = clamp(u, 0, 1); return u * u * u * (u * (u * 6 - 15) + 10); };
  const dist = (a, b) => Math.hypot(b[0] - a[0], b[1] - a[1]);
  const params = new URLSearchParams(location.search);
  const el = Frame.el;

  function sheet(w, h) {
    const c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
    return c;
  }
  const rgb = hex => { const n = parseInt(hex.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const mix = (a, b, u) => `rgb(${Math.round(lerp(a[0], b[0], u))},${Math.round(lerp(a[1], b[1], u))},${Math.round(lerp(a[2], b[2], u))})`;

  // A soft round spot of one colour, drawn once and reused: glows, steam, mist.
  const spots = new Map();
  function spotOf(color) {
    let c = spots.get(color);
    if (!c) {
      c = sheet(64, 64);
      const x = c.getContext('2d'), gr = x.createRadialGradient(32, 32, 0, 32, 32, 32);
      gr.addColorStop(0, `rgba(${color},1)`); gr.addColorStop(.4, `rgba(${color},.42)`); gr.addColorStop(1, `rgba(${color},0)`);
      x.fillStyle = gr; x.fillRect(0, 0, 64, 64);
      spots.set(color, c);
    }
    return c;
  }
  function spot(g, color, x, y, rx, ry, a) {
    g.globalAlpha = a;
    g.drawImage(spotOf(color), x - rx, y - ry, rx * 2, ry * 2);
  }
  function rounded(g, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    g.beginPath();
    g.moveTo(x + r, y); g.lineTo(x + w - r, y); g.quadraticCurveTo(x + w, y, x + w, y + r);
    g.lineTo(x + w, y + h - r); g.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    g.lineTo(x + r, y + h); g.quadraticCurveTo(x, y + h, x, y + h - r);
    g.lineTo(x, y + r); g.quadraticCurveTo(x, y, x + r, y);
    g.closePath();
  }

  // ------------------------------------------------------------ words
  function wrap(g, text, max) {
    const out = [];
    let line = '';
    for (let word of String(text).split(/\s+/).filter(Boolean)) {
      while (g.measureText(word).width > max && word.length > 2) {      // a word wider than the line is cut
        let n = word.length - 1;
        while (n > 1 && g.measureText(word.slice(0, n) + '-').width > max) n--;
        if (line) { out.push(line); line = ''; }
        out.push(word.slice(0, n) + '-');
        word = word.slice(n);
      }
      const next = line ? line + ' ' + word : word;
      if (line && g.measureText(next).width > max) { out.push(line); line = word; } else line = next;
    }
    if (line) out.push(line);
    return out;
  }
  function cut(g, text, max) {
    if (g.measureText(text).width <= max) return text;
    let t = String(text);
    while (t.length > 1 && g.measureText(t + '…').width > max) t = t.slice(0, -1);
    return t.trimEnd() + '…';
  }
  // The largest of `sizes` at which the text fits the room; the smallest, cut short, when none does.
  function fit(g, text, max, room, sizes, font, lead) {
    let size = sizes[sizes.length - 1], lines = [];
    for (const s of sizes) {
      g.font = font(s);
      lines = wrap(g, text, max);
      size = s;
      if (lines.length * s * lead <= room) return {size, lines};
    }
    const n = Math.max(1, Math.floor(room / (size * lead)));
    if (lines.length > n) { lines.length = n; lines[n - 1] = cut(g, lines[n - 1] + ' …', max); }
    return {size, lines, short: true};
  }
  const plain = text => String(text || '').replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, '-');

  // ------------------------------------------------------------ a path with a size
  // A road or a railway: points [x, y, size]. at(d) is the place d pixels
  // along it, with the size there and the way it points.
  function track(points) {
    const seg = [];
    let len = 0;
    for (let i = 1; i < points.length; i++) {
      const a = points[i - 1], b = points[i], l = dist(a, b);
      seg.push({a, b, l, from: len});
      len += l;
    }
    return {
      len,
      at(d) {
        d = clamp(d, 0, len);
        let s = seg[0];
        for (const q of seg) { if (d >= q.from) s = q; else break; }
        const u = s.l ? (d - s.from) / s.l : 0;
        return {x: lerp(s.a[0], s.b[0], u), y: lerp(s.a[1], s.b[1], u), s: lerp(s.a[2], s.b[2], u), ang: Math.atan2(s.b[1] - s.a[1], s.b[0] - s.a[0])};
      },
    };
  }

  // ------------------------------------------------------------ a flat shape in the picture
  // A board or a screen in the picture is seen from the side, so its sheet
  // must be bent onto four corners (top left first, clockwise). The page's
  // own 3D transform would do it, but the bedroom TV's engine and the
  // living room's do not agree on it everywhere, so the sheet is bent here
  // with plain drawing: cut into cells, each cell drawn straight.
  // square(q) is the map from a unit square to the four corners.
  function square(q) {
    const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q;
    const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3, dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
    const den = dx1 * dy2 - dx2 * dy1, g = (dx3 * dy2 - dx2 * dy3) / den, h = (dx1 * dy3 - dx3 * dy1) / den;
    return {a: x1 - x0 + g * x1, b: x3 - x0 + h * x3, c: x0, d: y1 - y0 + g * y1, e: y3 - y0 + h * y3, f: y0, g, h};
  }
  function warp(g, src, q, n) {
    const m = square(q), sw = src.width, sh = src.height;
    const at = (u, v) => { const w = m.g * u + m.h * v + 1; return [(m.a * u + m.b * v + m.c) / w, (m.d * u + m.e * v + m.f) / w, w]; };
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
      const u0 = i / n, u1 = (i + 1) / n, v0 = j / n, v1 = (j + 1) / n, uc = (u0 + u1) / 2, vc = (v0 + v1) / 2;
      const [cx, cy, w] = at(uc, vc);
      // How the sheet runs at the middle of the cell: one step across, one step down.
      const ax = (m.a - cx * m.g) / w, ay = (m.d - cy * m.g) / w, bx = (m.b - cx * m.h) / w, by = (m.e - cy * m.h) / w;
      g.save();
      if (n > 1) {
        // The cell's own outline, grown a little, so no seam shows between cells.
        g.beginPath();
        [[u0, v0], [u1, v0], [u1, v1], [u0, v1]].forEach(([u, v], k) => {
          const [px, py] = at(u, v), far = Math.hypot(px - cx, py - cy) || 1, x = px + (px - cx) / far * .8, y = py + (py - cy) / far * .8;
          if (k) g.lineTo(x, y); else g.moveTo(x, y);
        });
        g.closePath(); g.clip();
      }
      g.transform(ax / sw, ay / sw, bx / sh, by / sh, cx - ax * uc - bx * vc, cy - ay * uc - by * vc);
      const sx = Math.max(0, Math.floor(u0 * sw) - 2), sy = Math.max(0, Math.floor(v0 * sh) - 2), ex = Math.min(sw, Math.ceil(u1 * sw) + 2), ey = Math.min(sh, Math.ceil(v1 * sh) + 2);
      g.drawImage(src, sx, sy, ex - sx, ey - sy, sx, sy, ex - sx, ey - sy);
      g.restore();
    }
  }
  // A sheet to draw on, and the part of the page that shows it bent onto
  // the corners q: {src, x, w, h, S, el, show()}. Draw on x in a w by h
  // space, then show().
  function laid(world, q, cls, scale) {
    const w = Math.round((dist(q[0], q[1]) + dist(q[3], q[2])) / 2), h = Math.round((dist(q[0], q[3]) + dist(q[1], q[2])) / 2), S = scale(w);
    const xs = q.map(p => p[0]), ys = q.map(p => p[1]);
    const x0 = Math.floor(Math.min(...xs)) - 1, y0 = Math.floor(Math.min(...ys)) - 1, x1 = Math.ceil(Math.max(...xs)) + 1, y1 = Math.ceil(Math.max(...ys)) + 1;
    const el = sheet((x1 - x0) * S, (y1 - y0) * S), src = sheet(w * S, h * S), out = el.getContext('2d');
    el.className = cls;
    Object.assign(el.style, {left: x0 + 'px', top: y0 + 'px', width: x1 - x0 + 'px', height: y1 - y0 + 'px'});
    world.append(el);
    const to = q.map(p => [(p[0] - x0) * S, (p[1] - y0) * S]);
    // How far the shape is from a slanted box: the more, the more cells.
    const bend = Math.hypot(q[0][0] + q[2][0] - q[1][0] - q[3][0], q[0][1] + q[2][1] - q[1][1] - q[3][1]);
    const n = clamp(Math.ceil(Math.sqrt(bend / 1.2)), 1, 10);
    return {el, src, x: src.getContext('2d'), w, h, S, show() { out.clearRect(0, 0, el.width, el.height); warp(out, src, to, n); }};
  }
  function outline(g, pts) {
    g.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]);
    g.closePath();
  }

  // ------------------------------------------------------------ pictures from the room
  // The story's photo and the song's cover. One that will not load is left out.
  const loaded = new Map();
  function photo(url, then) {
    if (!url) return null;
    let p = loaded.get(url);
    if (!p) {
      p = {img: new Image(), ok: false};
      p.img.onload = () => { p.ok = p.img.naturalWidth > 8; then(); };
      p.img.src = url;
      loaded.set(url, p);
      if (loaded.size > 24) loaded.delete(loaded.keys().next().value);
    }
    return p.ok ? p.img : null;
  }
  function cover(x, img, w, h) {
    const s = Math.max(w / img.naturalWidth, h / img.naturalHeight), iw = img.naturalWidth * s, ih = img.naturalHeight * s;
    x.drawImage(img, (w - iw) / 2, (h - ih) / 2, iw, ih);
  }

  const SKY_WORD = {clear: 'Clear', cloud: 'Cloud', rain: 'Rain', snow: 'Snow', fog: 'Fog', storm: 'Storm'};
  const AD_WORDS = ['ラーメン', 'コーヒー', 'ソーダ', 'レコード', 'カメラ', 'ミルク', 'おやすみ', 'いい天気'];
  const FLAPS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:.,'-/&?!°%+$\"♪";
  const ROLES = {
    news: ['ニュース', 'Next story'], weather: ['天気', 'Change the weather'], song: ['音楽', 'Light it up'],
    sky: ['空港', 'Send an airship'], rail: ['電車', 'Call a train'], light: ['あかり', 'Switch'], view: ['眺め', ''],
  };

  window.City = function City(cfg) {
    Frame.fps = 30;
    const root = document.documentElement;
    const night = Boolean(cfg.night), mapping = params.has('map');
    const pal = cfg.pal || ['#ff4f8b', '#ff8a3d', '#2fd3c9', '#ffd84a', '#f4efe6', '#3b6cf0'];
    const hazeRGB = (cfg.haze || '196,218,236').split(',').map(Number), darkRGB = night ? [22, 26, 44] : [44, 58, 78];
    const sign = cfg.sign || '"Big Shoulders Display", "Anton", sans-serif';
    const kana = cfg.kana || '"Dela Gothic One", "Hiragino Sans", "Yu Gothic", sans-serif';
    const framed = window.parent !== window;
    // The time is painted on the city's signs, so the TV's home screen is
    // told their face to wear (frame.js, Frame.face).
    Frame.face?.({family: sign.split(',')[0].replace(/"/g, '').trim(), weight: 800, style: 'normal'});

    // ---------------------------------------------------------- the picture and the canvas
    const world = el('div', 'city-world');
    const backdrop = new Image();
    backdrop.alt = ''; backdrop.decoding = 'async'; backdrop.src = cfg.image;
    world.append(backdrop);
    const cv = document.createElement('canvas');
    cv.className = 'city-cv';
    Frame.scene.append(world, cv, el('div', 'city-homeshade'));
    const g = cv.getContext('2d');
    // The canvas has the screen's own dots, up to twice the picture's, so a
    // car is sharp on a 4K TV. A TV that cannot keep up draws fewer.
    let k = 1, lower = 1;
    function size() {
      const s = Math.min(innerWidth / W, innerHeight / H) || 1;
      k = clamp(s * (devicePixelRatio || 1), 1, 2) * lower;
      // Setting a canvas's size wipes it, so only a real change does.
      if (cv.width !== Math.round(W * k)) { cv.width = Math.round(W * k); cv.height = Math.round(H * k); }
      cv.style.width = W + 'px'; cv.style.height = H + 'px';
    }
    size();
    addEventListener('resize', size);

    // ---------------------------------------------------------- the room's data
    const now = {time: '', ampm: '', day: '', date: ''};
    let story = null, music = null, weather = null, lights = [], sky = {kind: 'clear', night: false, wind: 0};
    let days = [];                             // the next days, from Frame.days()
    const shows = name => (cfg.screens || []).some(s => s.show === name);
    const daysOn = cfg.days || (shows('weather') ? 'weather' : shows('clock') ? 'clock' : 'board');
    let skyPick = null, skyPickUntil = 0;      // a weather chosen with the remote, for a while
    const kindNow = () => skyPick || sky.kind;
    const bare = () => root.classList.contains('fr-bare');

    // ---------------------------------------------------------- the camera
    // At rest it drifts a few pixels, slowly, so no bright thing stays on
    // the same dots for hours. Looking at a place, it moves there.
    const cam = {x: W / 2, y: H / 2, z: 1};
    let look = -1, move = null, lookAt = 0;
    const places = () => (cfg.places || []).filter(p => p.role !== 'light' || lights[p.lamp || 0]);
    function aim(t) {
      const p = look >= 0 ? places()[look] : null;
      if (mapping) return {x: W / 2, y: H / 2, z: 1};
      if (p) return {x: p.at[0] + 5 * Math.sin(t / 7), y: p.at[1] + 3 * Math.sin(t / 9 + 1), z: p.zoom || 1.8};
      return {x: W / 2 + 18 * Math.sin(t / 47), y: H / 2 + 10 * Math.sin(t / 61 + 1), z: 1.04 + .012 * Math.sin(t / 53)};
    }
    function camera(t) {
      const to = aim(t);
      if (move) {
        const u = smooth((t - move.t0) / move.dur);
        cam.x = lerp(move.from.x, to.x, u); cam.y = lerp(move.from.y, to.y, u);
        // The zoom moves along its ratio, so going in feels as fast as coming out.
        cam.z = move.from.z * Math.pow(to.z / move.from.z, u);
        if (u >= 1) move = null;
      } else { cam.x = to.x; cam.y = to.y; cam.z = to.z; }
      cam.x = clamp(cam.x, W / 2 / cam.z, W - W / 2 / cam.z);
      cam.y = clamp(cam.y, H / 2 / cam.z, H - H / 2 / cam.z);
      world.style.transform = `translate(${(W / 2 - cam.x * cam.z).toFixed(2)}px,${(H / 2 - cam.y * cam.z).toFixed(2)}px) scale(${cam.z.toFixed(4)})`;
    }
    const glide = (t, dur) => { move = {from: {...cam}, t0: t, dur}; };

    // ---------------------------------------------------------- the open air
    const air = new Path2D();
    if (cfg.window) outline(air, cfg.window); else air.rect(0, 0, W, H);
    for (const c of cfg.cover || []) outline(air, c);

    // ---------------------------------------------------------- cars
    const CAR_DAY = ['#f4efe6', '#e7e1d4', '#fbfaf6', '#f4efe6', '#dfe3e6', '#2f3a48', '#55606e', '#8f9aa6', '#a9b2ba', '#c9553f', '#3f8f9a', '#e2a93f'];
    const CAR_NIGHT = ['#3a4258', '#2b3145', '#4a516a', '#6a5a66', '#33485a'];
    const roads = (cfg.roads || []).map(r => {
      const tr = track(r.path), lanes = r.lanes || 2, cars = [];
      const born = (c, anywhere) => {
        c.dir = r.oneway ? 1 : (R() < .5 ? 1 : -1);
        c.lane = Math.floor(R() * lanes);
        c.d = anywhere ? rnd(0, tr.len) : (c.dir > 0 ? 0 : tr.len);
        c.v = rnd(1.5, 2.6) * (r.speed || 1);
        c.len = rnd(.9, 1.15) * (R() < .12 ? 1.7 : 1);       // one in eight is a van or a bus
        c.color = pick(night ? CAR_NIGHT : CAR_DAY);
        c.wait = anywhere ? 0 : rnd(0, 5);
      };
      for (let i = 0; i < (r.cars || 10); i++) { const c = {}; born(c, true); cars.push(c); }
      return {
        tr,
        step(dt) {
          for (const c of cars) {
            if (c.wait > 0) { c.wait -= dt; continue; }
            c.d += c.dir * c.v * tr.at(c.d).s * dt;
            if (c.d < 0 || c.d > tr.len) born(c, false);
          }
        },
        draw() {
          for (const c of cars) {
            if (c.wait > 0) continue;
            const p = tr.at(c.d), L = p.s * c.len, wd = Math.max(1.2, p.s * .46);
            const a = clamp(Math.min(c.d, tr.len - c.d) / (tr.len * .07), 0, 1);
            const off = c.dir * (c.lane + .5) * p.s * (r.gap || .62);
            g.save();
            g.translate(p.x - Math.sin(p.ang) * off, p.y + Math.cos(p.ang) * off);
            if (r.low) {
              // A road seen from low down: a car is a small box seen from its side, leaning a little with the road.
              const lean = Math.atan(Math.tan(p.ang)) * .3;
              g.rotate(lean); if (Math.cos(p.ang) * c.dir < 0) g.scale(-1, 1);
            } else g.rotate(p.ang + (c.dir < 0 ? Math.PI : 0));
            const paint = night ? c.color : mix(rgb(c.color), hazeRGB, clamp(.5 - p.s / 30, .05, .45));
            if (r.low) {
              g.globalAlpha = a * .3; g.fillStyle = '#0a1020'; g.fillRect(-L / 2, wd * .4, L, wd * .22);         // its shadow
              g.globalAlpha = a; g.fillStyle = paint;
              rounded(g, -L / 2, -wd * .5, L, wd * .9, wd * .2); g.fill();
              g.fillStyle = 'rgba(18,28,44,.65)'; g.fillRect(L * .1, -wd * .38, L * .32, wd * .36);               // the cab's glass
              if (L > 8) { g.fillStyle = '#1a2230'; g.beginPath(); g.arc(-L * .28, wd * .4, wd * .2, 0, TAU); g.arc(L * .28, wd * .4, wd * .2, 0, TAU); g.fill(); }
            } else {
              g.globalAlpha = a * .3; g.fillStyle = '#0a1020';
              g.fillRect(-L / 2 + L * .05, -wd / 2 + wd * .35, L, wd);                 // its shadow
              g.globalAlpha = a; g.fillStyle = paint;
              if (L > 7) { rounded(g, -L / 2, -wd / 2, L, wd, wd * .32); g.fill(); } else g.fillRect(-L / 2, -wd / 2, L, wd);
              if (L > 6) { g.fillStyle = 'rgba(18,28,44,.6)'; g.fillRect(-L * .16, -wd * .36, L * .38, wd * .72); }   // the glass
            }
            if (night) {
              g.fillStyle = '#fff1c4'; g.fillRect(L / 2 - L * .08, -wd * .42, L * .1, wd * .25); g.fillRect(L / 2 - L * .08, wd * .17, L * .1, wd * .25);
              g.fillStyle = '#ff4a3d'; g.fillRect(-L / 2, -wd * .42, L * .07, wd * .84);
              g.globalCompositeOperation = 'lighter';
              spot(g, '255,236,190', L * .9, 0, L * .7, wd * 1.1, a * .34);              // the light on the wet road
              g.globalCompositeOperation = 'source-over';
            }
            g.restore();
          }
        },
      };
    });

    // ---------------------------------------------------------- trains
    const rails = (cfg.rails || []).map(r => {
      const tr = track(r.path), n = r.cars || 6, hide = r.hide || [];
      let on = false, head = 0, dir = 1, due = rnd(4, 20);
      const body = rgb(r.color || '#efe9dc');
      return {
        tr,
        go() { if (on) return; on = true; dir = r.oneway ? 1 : -dir; head = dir > 0 ? 0 : tr.len; },
        step(dt) {
          if (!on) { due -= dt; if (due <= 0) { this.go(); due = rnd(...(r.every || [45, 110])); } return; }
          head += dir * (r.speed || 3.4) * tr.at(head).s * dt;
          // It is gone when its last car has left the far end.
          let d = head;
          for (let i = 0; i < n; i++) d -= dir * tr.at(d).s * 4.5;
          if (dir > 0 ? d > tr.len : d < 0) on = false;
        },
        draw() {
          if (!on) return;
          let d = head;
          for (let i = 0; i < n; i++) {
            const p = tr.at(d), L = p.s * 4.2, ht = p.s;
            const inside = d >= 0 && d <= tr.len && !hide.some(([a, b]) => d >= a && d <= b);
            if (inside) {
              const a = clamp(Math.min(d, tr.len - d) / (tr.len * .04), 0, 1);
              g.save();
              g.translate(p.x, p.y); g.rotate(p.ang + (dir < 0 ? Math.PI : 0));
              g.globalAlpha = a;
              g.fillStyle = mix(body, hazeRGB, r.haze || 0);
              rounded(g, -L, -ht, L, ht, ht * (i === 0 ? .45 : .16)); g.fill();
              g.fillStyle = night ? '#ffd98a' : 'rgba(28,40,58,.75)';
              g.fillRect(-L * .94, -ht * .78, L * .88, ht * .3);                       // the windows
              g.fillStyle = r.stripe || '#e0603c';
              g.fillRect(-L, -ht * .3, L, ht * .12);
              if (night) { g.globalCompositeOperation = 'lighter'; spot(g, '255,214,140', -L / 2, -ht * .6, L * .6, ht * 1.3, a * .3); g.globalCompositeOperation = 'source-over'; }
              g.restore();
            }
            d -= dir * p.s * 4.5;
          }
        },
      };
    });

    // ---------------------------------------------------------- aircraft
    const A = cfg.air;
    const flyers = [];
    function fly(f, anywhere) {
      const z = Math.pow(R(), 1.7);            // 0 is far, 1 is near; most are far
      f.z = z; f.dir = R() < .5 ? 1 : -1;
      f.size = lerp(A.far || 2.2, A.near || 13, z);
      f.v = lerp(9, 115, Math.pow(z, 1.3)) * rnd(.8, 1.25);
      f.y = z < .45 ? A.horizon - rnd(6, (A.horizon - A.top) * .5) : rnd(A.top + 20, A.horizon + (A.drop || 0) * z);
      f.slope = rnd(-.05, .05);
      f.x = anywhere ? rnd(A.x0, A.x1) : (f.dir > 0 ? A.x0 - 50 : A.x1 + 50);
      f.wait = anywhere ? 0 : rnd(0, 7);
      f.ph = rnd(0, TAU);
    }
    if (A) for (let i = 0; i < (A.count || 12); i++) { const f = {}; fly(f, true); flyers.push(f); }
    function drawFlyer(f, t) {
      const s = f.size, a = lerp(.4, .96, f.z);
      g.save();
      g.translate(f.x, f.y + Math.sin(t * .8 + f.ph) * s * .14);
      if (f.dir < 0) g.scale(-1, 1);
      if (s > 3) {                                                             // what it leaves in the air
        const tr = g.createLinearGradient(-s * 8, 0, -s, 0);
        tr.addColorStop(0, 'rgba(255,255,255,0)'); tr.addColorStop(1, `rgba(255,255,255,${.42 * a})`);
        g.fillStyle = tr; g.fillRect(-s * 8, -s * .05, s * 7, s * .1);
      }
      g.globalAlpha = a;
      g.fillStyle = mix(hazeRGB, darkRGB, lerp(.3, .96, f.z));
      g.beginPath(); g.ellipse(0, 0, s * 1.15, s * .3, 0, 0, TAU); g.fill();
      g.beginPath(); g.moveTo(-s * .85, 0); g.lineTo(-s * 1.35, -s * .52); g.lineTo(-s * .5, -s * .08); g.fill();
      if (night) {
        if (Math.sin(t * 5 + f.ph) > .3) { g.globalCompositeOperation = 'lighter'; spot(g, '255,90,70', -s * 1.1, -s * .3, s * .9, s * .9, a); }
        g.globalCompositeOperation = 'lighter'; spot(g, '255,240,200', s * 1.1, 0, s * .8, s * .8, a * .9);
      } else { g.fillStyle = 'rgba(255,255,255,.9)'; g.fillRect(s * .2, -s * .2, s * .5, s * .1); }
      g.restore();
    }

    // ---------------------------------------------------------- airships and birds
    let ship = null, shipDue = rnd(25, 70), flock = null, flockDue = rnd(12, 50);
    function launch() {
      if (ship || !cfg.ships || !A) return false;
      const dir = R() < .5 ? 1 : -1, s = rnd(...cfg.ships.size);
      ship = {dir, s, x: dir > 0 ? A.x0 - s : A.x1 + s, y: rnd(...cfg.ships.y), v: rnd(15, 24), ph: rnd(0, TAU)};
      return true;
    }
    function drawShip(t) {
      const s = ship.s, far = clamp(1 - (s - 60) / 200, .25, .8);
      const top = mix([247, 242, 230], hazeRGB, far * .6), mid = mix([214, 222, 230], hazeRGB, far * .6), low = mix([120, 142, 168], hazeRGB, far * .5);
      g.save();
      g.translate(ship.x, ship.y + Math.sin(t * .35 + ship.ph) * 3);
      if (ship.dir < 0) g.scale(-1, 1);
      g.globalAlpha = .96;
      g.fillStyle = low;                                                       // the tail
      g.beginPath(); g.moveTo(-s * .36, 0); g.lineTo(-s * .54, -s * .14); g.lineTo(-s * .47, 0); g.lineTo(-s * .54, s * .14); g.fill();
      const gr = g.createLinearGradient(0, -s * .15, 0, s * .15);
      gr.addColorStop(0, top); gr.addColorStop(.55, mid); gr.addColorStop(1, low);
      g.fillStyle = gr;
      g.beginPath(); g.ellipse(0, 0, s * .5, s * .145, 0, 0, TAU); g.fill();
      g.save(); g.clip();
      g.globalAlpha = .8;
      g.fillStyle = pal[0]; g.fillRect(-s * .1, -s * .2, s * .09, s * .4);
      g.fillStyle = pal[2]; g.fillRect(s * .01, -s * .2, s * .035, s * .4);
      g.restore();
      g.fillStyle = mix(darkRGB, hazeRGB, far * .5);                           // the cabin
      rounded(g, -s * .09, s * .13, s * .18, s * .045, s * .02); g.fill();
      if (night) { g.globalCompositeOperation = 'lighter'; spot(g, '255,220,150', 0, s * .15, s * .12, s * .06, .9); }
      g.restore();
    }
    function drawFlock(t) {
      g.save();
      g.strokeStyle = night ? 'rgba(20,24,44,.8)' : 'rgba(40,52,74,.75)'; g.lineWidth = Math.max(1, flock.s * .16); g.lineCap = 'round';
      for (const b of flock.birds) {
        const x = flock.x + b.dx, y = flock.y + b.dy + Math.sin(t * 1.3 + b.ph) * 3, up = Math.sin(t * 8 + b.ph) * .7, w = flock.s * b.k;
        g.beginPath(); g.moveTo(x - w, y - w * up); g.quadraticCurveTo(x - w * .4, y - w * .15, x, y); g.quadraticCurveTo(x + w * .4, y - w * .15, x + w, y - w * up); g.stroke();
      }
      g.restore();
    }

    // ---------------------------------------------------------- small lights and steam
    const glints = [];
    for (const [x0, y0, x1, y1, n] of cfg.glints || []) for (let i = 0; i < n; i++) glints.push({box: [x0, y0, x1, y1], x: rnd(x0, x1), y: rnd(y0, y1), at: -rnd(0, 6), life: rnd(1, 3)});
    const sparkles = [];
    for (const [x0, y0, x1, y1, n] of cfg.water || []) for (let i = 0; i < n; i++) sparkles.push({box: [x0, y0, x1, y1], x: 0, y: 0, at: -99, life: 1, w: 8});
    const puffs = [];
    const vents = (cfg.steam || []).map(s => ({...s, due: 0}));
    const mist = [];
    for (const m of cfg.mist || []) for (let i = 0; i < (m.n || 4); i++) {
      const [x0, y0, x1, y1] = m.box;
      mist.push({m, x: rnd(x0, x1), y: rnd(y0, y1), rx: rnd(...(m.size || [180, 420])), dir: m.speed < 0 ? -1 : 1, ph: rnd(0, TAU)});
    }
    const dust = [];
    if (cfg.dust) for (let i = 0; i < cfg.dust[4]; i++) dust.push({x: rnd(cfg.dust[0], cfg.dust[2]), y: rnd(cfg.dust[1], cfg.dust[3]), ph: rnd(0, TAU), v: rnd(2, 7), r: rnd(.8, 1.8)});
    const drops = Array.from({length: 280}, () => ({x: R() * (W + 300) - 150, y: R() * H, v: rnd(.8, 1.2), ph: rnd(0, TAU)}));
    let flash = 0, flashDue = 6;
    const rings = [];

    // ---------------------------------------------------------- the city's screens
    // The frame's small drawing of a sky (Frame.dayIcon), drawn on a sheet
    // in the colour the sheet strokes with. s is its size.
    const skyMarks = new Map();
    function skyMark(x, kind, cx, cy, s) {
      let paths = skyMarks.get(kind);
      if (!paths) { paths = [...Frame.dayIcon(kind).querySelectorAll('path')].map(p => new Path2D(p.getAttribute('d'))); skyMarks.set(kind, paths); }
      x.save();
      x.translate(cx - s / 2, cy - s / 2); x.scale(s / 24, s / 24);
      x.lineWidth = 2; x.lineCap = 'round'; x.lineJoin = 'round';
      for (const p of paths) x.stroke(p);
      x.restore();
    }
    const repaint = () => { for (const s of screens) s.stale = true; board && board.touch(); };
    const ADS = [
      (x, w, h, t, s) => {            // a disc that crosses two colours
        x.fillStyle = pal[s % pal.length]; x.fillRect(0, 0, w, h);
        x.fillStyle = pal[(s + 2) % pal.length]; x.beginPath(); x.moveTo(w * .55, 0); x.lineTo(w, 0); x.lineTo(w, h); x.lineTo(w * .3, h); x.fill();
        x.fillStyle = pal[(s + 4) % pal.length]; x.beginPath(); x.arc(w * (.5 + .22 * Math.sin(t * .5 + s)), h * .5, h * .3, 0, TAU); x.fill();
      },
      (x, w, h, t, s) => {            // stripes that slide
        x.fillStyle = pal[(s + 1) % pal.length]; x.fillRect(0, 0, w, h);
        x.fillStyle = pal[(s + 3) % pal.length];
        const step = h * .28, off = (t * 14 + s * 9) % (step * 2);
        for (let y = -step * 2 + off; y < h + w; y += step * 2) { x.beginPath(); x.moveTo(0, y); x.lineTo(w, y - w * .5); x.lineTo(w, y - w * .5 + step); x.lineTo(0, y + step); x.fill(); }
      },
      (x, w, h, t, s) => {            // a word and a row of bars
        x.fillStyle = pal[(s + 2) % pal.length]; x.fillRect(0, 0, w, h);
        const word = AD_WORDS[s % AD_WORDS.length];
        x.fillStyle = '#10131c'; x.textBaseline = 'middle'; x.textAlign = 'center';
        let px = h * .46; x.font = `${px}px ${kana}`;
        const wide = x.measureText(word).width; if (wide > w * .84) { px *= w * .84 / wide; x.font = `${px}px ${kana}`; }
        x.fillText(word, w / 2, h * .46);
        x.fillStyle = pal[(s + 5) % pal.length];
        for (let i = 0; i < 7; i++) x.fillRect(w * (.1 + i * .12), h * .82, w * .07, h * .06 * (1 + Math.sin(t * 2 + i + s)));
        x.textAlign = 'left';
      },
      (x, w, h, t, s) => {            // dots that breathe
        x.fillStyle = '#10131c'; x.fillRect(0, 0, w, h);
        const n = 7, cell = w / n;
        for (let j = 0; j * cell < h; j++) for (let i = 0; i < n; i++) {
          x.fillStyle = pal[(i + j + s) % pal.length];
          x.beginPath(); x.arc(cell * (i + .5), cell * (j + .5), cell * (.2 + .16 * Math.sin(t * 1.4 + i * .7 + j * .9 + s)), 0, TAU); x.fill();
        }
      },
    ];
    const PAINT = {
      clock(x, w, h, t) {
        const gr = x.createLinearGradient(0, 0, 0, h);
        gr.addColorStop(0, '#0c1424'); gr.addColorStop(1, '#172742');
        x.fillStyle = gr; x.fillRect(0, 0, w, h);
        x.fillStyle = pal[2]; x.fillRect(0, 0, w, h * .035);
        x.textBaseline = 'alphabetic'; x.textAlign = 'center';
        // With the next days at its foot, the time stands a little smaller above them.
        const list = daysOn === 'clock' ? days : [], n = list.length;
        const px = h * (n ? .5 : .62);
        x.font = `800 ${px}px ${sign}`;
        const [hh, mm] = now.time.split(':'), wh = x.measureText(hh).width, wm = x.measureText(mm).width, gap = px * .2, all = wh + gap + wm;
        const left = (w - all) / 2 - w * .04, base = h * (n ? .5 : .64);
        x.textAlign = 'left'; x.fillStyle = '#f7f3e6';
        x.fillText(hh, left, base); x.fillText(mm, left + wh + gap, base);
        x.globalAlpha = Math.floor(t) % 2 ? .25 : 1;
        x.fillRect(left + wh + gap * .36, base - px * .5, gap * .3, gap * .3); x.fillRect(left + wh + gap * .36, base - px * .22, gap * .3, gap * .3);
        x.globalAlpha = 1;
        x.font = `800 ${h * .15}px ${sign}`; x.fillStyle = pal[0];
        x.fillText(now.ampm, left + all + w * .02, base - px * .46);
        x.font = `700 ${h * (n ? .112 : .125)}px ${sign}`; x.fillStyle = '#b9c8de'; x.textAlign = 'center';
        const wx = weather ? '   ' + Math.round(weather.temp) + '° ' + (SKY_WORD[kindNow()] || '').toUpperCase() : '';
        x.fillText(cut(x, now.day + wx, w * .92), w / 2, h * (n ? .67 : .9));
        x.textAlign = 'left';
        if (n) {
          // The next days in one row: each day's name, then its high.
          x.globalAlpha = .3; x.fillRect(w * .06, h * .735, w * .88, Math.max(1, h * .008)); x.globalAlpha = 1;
          const cell = w * .9 / n, small = `700 ${h * .1}px ${sign}`, big = `800 ${h * .15}px ${sign}`, between = h * .035;
          list.forEach((d, i) => {
            const name = d.name.toUpperCase(), high = d.high + '°';
            x.font = small; const wn = x.measureText(name).width;
            x.font = big; const wd = x.measureText(high).width;
            const at = w * .05 + cell * (i + .5) - (wn + between + wd) / 2;
            x.fillStyle = '#f7f3e6'; x.fillText(high, at + wn + between, h * .925);
            x.font = small; x.fillStyle = '#b9c8de'; x.fillText(name, at, h * .925);
          });
        }
      },
      news(x, w, h, t, sc) {
        const img = story && photo(story.photo, repaint);
        if (img) cover(x, img, w, h);
        else {
          x.fillStyle = pal[sc.n % pal.length]; x.fillRect(0, 0, w, h);
          x.fillStyle = '#10131c'; x.textBaseline = 'top';
          const f = fit(x, plain(story.title).toUpperCase(), w * .88, h * .5, [h * .19, h * .16, h * .135, h * .115], s => `800 ${s}px ${sign}`, 1);
          f.lines.forEach((line, i) => x.fillText(line, w * .06, h * .27 + i * f.size));
        }
        const gr = x.createLinearGradient(0, h * .62, 0, h);
        gr.addColorStop(0, 'rgba(8,10,18,0)'); gr.addColorStop(1, 'rgba(8,10,18,.88)');
        x.fillStyle = gr; x.fillRect(0, h * .62, w, h * .38);
        x.fillStyle = '#e8402f'; x.fillRect(w * .06, h * .08, h * .36, h * .14);
        x.fillStyle = '#fff'; x.textBaseline = 'middle'; x.font = `800 ${h * .11}px ${sign}`;
        x.fillText('LIVE', w * .06 + h * .07, h * .155);
        x.font = `700 ${h * .115}px ${sign}`; x.fillStyle = '#f7f3e6';
        x.fillText(cut(x, plain(story.source).toUpperCase(), w * .88), w * .06, h * .89);
      },
      song(x, w, h, t, sc) {
        const img = photo(music.art, repaint);
        if (img) cover(x, img, w, h);
        else {
          const gr = x.createLinearGradient(0, 0, w, h);
          gr.addColorStop(0, pal[0]); gr.addColorStop(1, pal[5 % pal.length]);
          x.fillStyle = gr; x.fillRect(0, 0, w, h);
          x.fillStyle = '#fff'; x.textBaseline = 'top'; x.font = `800 ${h * .2}px ${sign}`;
          wrap(x, plain(music.track).toUpperCase(), w * .88).slice(0, 2).forEach((line, i) => x.fillText(cut(x, line, w * .88), w * .06, h * .1 + i * h * .2));
        }
        x.fillStyle = 'rgba(8,10,18,.55)'; x.fillRect(0, h * .74, w, h * .26);
        x.fillStyle = '#fff';
        const n = 16, bw = w * .9 / n;
        for (let i = 0; i < n; i++) {
          const v = .2 + .8 * Math.abs(Math.sin(t * (2.2 + (i % 5) * .55) + i * 1.9 + sc.n));
          x.fillRect(w * .05 + i * bw, h * .96 - v * h * .18, bw * .6, v * h * .18);
        }
      },
      weather(x, w, h, t) {
        const kind = kindNow(), dark = sky.night || kind === 'storm';
        const bg = {clear: dark ? ['#0e1a3a', '#27407a'] : ['#2b8cf0', '#8fd2ff'], cloud: ['#6f8cab', '#b9cbdc'], rain: ['#24406e', '#4f77a8'],
          snow: ['#8fa9cc', '#dfe9f4'], fog: ['#a9b6c2', '#dfe4e8'], storm: ['#141a30', '#3a3f66']}[kind];
        const gr = x.createLinearGradient(0, 0, 0, h);
        gr.addColorStop(0, bg[0]); gr.addColorStop(1, bg[1]);
        x.fillStyle = gr; x.fillRect(0, 0, w, h);
        if (kind === 'rain' || kind === 'storm') { x.strokeStyle = 'rgba(255,255,255,.5)'; x.lineWidth = h * .012; for (let i = 0; i < 14; i++) { const px = ((i * 73 + t * 90) % (w * 1.2)), py = (i * 41 + t * 260) % h; x.beginPath(); x.moveTo(px, py); x.lineTo(px - h * .05, py + h * .14); x.stroke(); } }
        if (kind === 'snow') { x.fillStyle = '#fff'; for (let i = 0; i < 16; i++) { x.beginPath(); x.arc((i * 67 + Math.sin(t + i) * 10) % w, (i * 37 + t * 30) % h, h * .018, 0, TAU); x.fill(); } }
        // The next days fill the screen: each day's name and its high. The
        // temperature now is beside the time, so it is not here again.
        const list = daysOn === 'weather' ? days : [], n = list.length;
        x.fillStyle = x.strokeStyle = '#fff'; x.textBaseline = 'alphabetic';
        if (!n) {
          // No days to show: the sign of the sky alone, with no number and no word.
          const s = Math.min(w, h);
          if (kind === 'clear') { x.fillStyle = dark ? '#f4f0dc' : '#ffd84a'; x.beginPath(); x.arc(w / 2, h / 2, s * .26, 0, TAU); x.fill(); }
          else skyMark(x, kind, w / 2, h / 2, s * .64);
          return;
        }
        x.fillStyle = 'rgba(10,18,38,.42)'; x.fillRect(0, 0, w, h);       // a darker sky, so the small numbers read
        x.fillStyle = '#fff';
        if (h > w * 1.1) {                   // a tall screen: one day to a row
          const row = h / n;
          list.forEach((d, i) => {
            const base = row * (i + .5) + w * .13;
            if (i) { x.globalAlpha = .26; x.fillRect(w * .08, row * i - .5, w * .84, 1); }
            x.globalAlpha = .86; x.textAlign = 'left'; x.font = `700 ${w * .2}px ${sign}`;
            x.fillText(d.name.toUpperCase(), w * .09, base - w * .02);
            x.globalAlpha = 1; x.textAlign = 'right'; x.font = `800 ${w * .36}px ${sign}`;
            x.fillText(d.high + '°', w * .95, base);
          });
        } else {                             // a wide screen: one day to a column, with its sky where there is room
          const col = w / n, mark = col >= 46;
          // One size for every high: the largest at which the widest fits its column.
          let px = h * (mark ? .34 : .42);
          x.font = `800 ${px}px ${sign}`;
          const widest = Math.max(...list.map(d => x.measureText(d.high + '°').width));
          if (widest > col * .8) px *= col * .8 / widest;
          list.forEach((d, i) => {
            const cx = col * (i + .5), high = d.high + '°';
            if (i) { x.globalAlpha = .26; x.fillRect(col * i - .5, h * .12, 1, h * .76); }
            x.globalAlpha = .86; x.textAlign = 'center'; x.font = `700 ${h * (mark ? .17 : .21)}px ${sign}`;
            x.fillText(d.name.toUpperCase(), cx, h * (mark ? .24 : .32));
            x.globalAlpha = 1;
            if (mark) skyMark(x, d.kind, cx, h * .45, h * .27);
            x.font = `800 ${px}px ${sign}`;
            x.fillText(high, cx + px * .07, h * (mark ? .91 : .84));
          });
        }
        x.textAlign = 'left';
      },
    };
    // Each screen is a sheet bent onto its four corners in the picture, like
    // the board (laid), so a screen seen from the side stays true.
    const screens = (cfg.screens || []).map((sc, n) => {
      const sheetOf = laid(world, sc.quad, 'city-screen', w => clamp(Math.round(360 / w), 2, 5)), {x, w, h, S, el: c} = sheetOf;
      if (sc.glow) c.style.boxShadow = `0 0 ${Math.round(h * .45)}px rgb(${night ? '255 170 210' : '255 255 255'} / ${sc.glow})`;
      let was = '', drawn = -9, ad = n, adUntil = rnd(6, 14), blink = -9, hidden = false;
      const s = {
        n, stale: true,
        draw(t) {
          let show = sc.show || 'ads';
          if ((show === 'news' && !story) || (show === 'song' && !music) || (show === 'weather' && !weather)) show = 'ads';
          if (bare() && show !== 'ads') show = 'ads';
          // A screen may stay as it is painted until it has something to show.
          const hide = show === 'ads' && sc.idle === 'paint';
          if (hide !== hidden) { hidden = hide; c.style.opacity = hide ? 0 : 1; }
          if (hide) return;
          if (show === 'ads' && t > adUntil) { ad++; adUntil = t + rnd(9, 17); }
          const key = show + (show === 'ads' ? ad : show === 'news' ? story.title : show === 'song' ? music.track : '');
          if (key !== was) { was = key; blink = t; s.stale = true; }
          const cutIn = clamp(1 - (t - blink) / .5, 0, 1);       // a new picture cuts in through a white flash
          // A weather screen moves only while rain or snow falls on it.
          const still = show === 'weather' && !['rain', 'storm', 'snow'].includes(kindNow());
          const every = cutIn > 0 ? 0 : show === 'clock' ? 1 : show === 'news' || still ? 4 : .12;
          if (!s.stale && t - drawn < every) return;
          s.stale = false; drawn = t;
          x.setTransform(S, 0, 0, S, 0, 0); x.globalAlpha = 1; x.textAlign = 'left';
          if (show === 'ads') ADS[(ad + n) % ADS.length](x, w, h, t, ad + n * 3); else PAINT[show](x, w, h, t, s);
          x.globalAlpha = 1;
          if (cutIn > 0) { x.fillStyle = `rgba(255,255,255,${cutIn * .8})`; x.fillRect(0, 0, w, h); }
          if (sc.haze) { x.fillStyle = `rgba(${hazeRGB.join(',')},${sc.haze})`; x.fillRect(0, 0, w, h); }      // the air between it and the room
          sheetOf.show();
        },
      };
      return s;
    });

    // ---------------------------------------------------------- the board
    // The news carrier at the side of the room. Each kind draws the same few
    // facts its own way, on a sheet twice the size it shows at, and says
    // whether it is still moving (then it is drawn again next frame).
    const KINDS = {
      // A green terminal: the old story is wiped by a line, the new one is typed.
      terminal: {blend: 'screen', tick: 2, paint(x, w, h, st, t, b) {
        const ink = b.ink || '#a4ffd0', dim = b.dim || '#5fd0a2', u = w / 230, pad = 15 * u, cw = w - pad * 2, age = t - st.at;
        const mono = s => `${Math.round(s)}px "VT323", "DotGothic16", ui-monospace, monospace`;
        x.fillStyle = 'rgba(110,255,185,.08)'; x.fillRect(0, 0, w, h);
        x.textBaseline = 'top'; x.shadowColor = ink; x.shadowBlur = 5 * u;
        let y = pad;
        x.font = mono(25 * u); x.fillStyle = dim; x.fillText('NEWS', pad, y);
        x.font = `${Math.round(15 * u)}px "DotGothic16", ${kana}`; x.fillText('ニュース', pad + 54 * u, y + 5 * u);
        if (Math.floor(t * 2) % 2) { x.fillStyle = ink; x.fillRect(w - pad - 11 * u, y + 6 * u, 11 * u, 11 * u); }
        y += 30 * u;
        if (st.clock) {
          x.font = mono(104 * u); x.fillStyle = ink; x.fillText(st.time, pad - 2 * u, y - 14 * u);
          const tw = x.measureText(st.time).width;
          x.font = mono(27 * u); x.fillStyle = dim; x.fillText(st.ampm, pad + tw + 6 * u, y + 4 * u);
          y += 78 * u;
          x.fillText(cut(x, st.day + (st.wx ? '  ' + st.wx.temp + ' ' + st.wx.sky.toUpperCase() : ''), cw), pad, y);
          y += 32 * u;
        }
        const rule = at => { x.fillStyle = dim; for (let i = 0; i < cw; i += 8 * u) x.fillRect(pad + i, at, 4 * u, 2 * u); };
        rule(y); y += 10 * u;
        const foot = st.song ? 36 * u : 0, top = y, room = h - pad - foot - top;
        const wiping = age < .45 && st.old, s = wiping ? st.old : st.story;
        let busy = false;
        if (s) {
          x.save();
          const line = top + room * clamp(age / .45, 0, 1);
          if (wiping) { x.beginPath(); x.rect(0, line, w, h); x.clip(); }
          x.font = mono(25 * u); x.fillStyle = dim;
          x.fillText(cut(x, plain([s.source, s.ago].filter(Boolean).join(' · ')).toUpperCase(), cw), pad, y);
          const f = fit(x, plain(s.title), cw, room - 30 * u, [44, 40, 36, 33, 30, 27].map(v => v * u), mono, .92);
          x.font = mono(f.size); x.fillStyle = ink;
          const typed = wiping || age > 60 ? 1e9 : Math.floor((age - .45) * 52);
          let seen = 0, cx = pad, cy = y + 30 * u;
          f.lines.forEach((text, i) => {
            const part = text.slice(0, Math.max(0, typed - seen));
            if (part) { x.fillText(part, pad, y + 30 * u + i * f.size * .92); cx = pad + x.measureText(part).width; cy = y + 30 * u + i * f.size * .92; }
            seen += text.length + 1;
          });
          busy = typed < seen;
          if (!wiping && (busy || Math.floor(t * 2) % 2)) x.fillRect(cx + 2 * u, cy + f.size * .12, f.size * .42, f.size * .72);
          x.restore();
          if (wiping) { x.fillStyle = ink; x.fillRect(pad, line, cw, 3 * u); busy = true; }
        }
        if (st.song) {
          rule(h - pad - foot + 4 * u);
          x.font = mono(25 * u); x.fillStyle = dim;
          x.fillText(cut(x, '♪ ' + plain(st.song.track) + ' - ' + plain(st.song.artist), cw), pad, h - pad - 24 * u);
        }
        x.shadowBlur = 0;
        x.globalCompositeOperation = 'destination-out'; x.fillStyle = 'rgba(0,0,0,.3)';       // the lines of the tube
        for (let i = 0; i < h; i += 3) x.fillRect(0, i, w, 1);
        x.globalCompositeOperation = 'source-over';
        return busy;
      }},

      // A split-flap board: every letter that changes flaps through the alphabet to its new one.
      flap: {blend: 'normal', tick: 0, paint(x, w, h, st, t, b) {
        const pad = w * .035, cols = b.cols || 16, cw = (w - pad * 2) / cols, ch = cw * 1.52, rows = Math.floor((h - pad * 2) / ch);
        const fill = (text, n = cols) => plain(text).toUpperCase().slice(0, n).padEnd(n);
        const want = [];
        if (st.clock) {
          const deg = st.wx ? st.wx.temp : '';
          want.push([fill(st.time + st.ampm, cols - deg.length) + deg, 1], [fill(st.day), 0], [fill(st.wx ? st.wx.sky + (st.wx.low ? ' LOW ' + st.wx.low : '') : ''), 0], [fill(''), 0]);
        }
        const foot = st.song ? [[fill(''), 0], [fill('♪ ' + st.song.track), 2], [fill(st.song.artist), 0]] : [];
        if (st.story) {
          want.push([fill([st.story.source, st.story.ago.replace(/ ago$/, '')].filter(Boolean).join(' ')), 1]);
          const lines = [];
          let line = '';
          for (let word of plain(st.story.title).toUpperCase().split(/\s+/)) {
            while (word.length > cols) { if (line) { lines.push(line); line = ''; } lines.push(word.slice(0, cols - 1) + '-'); word = word.slice(cols - 1); }
            if (line && (line + ' ' + word).length > cols) { lines.push(line); line = word; } else line = line ? line + ' ' + word : word;
          }
          if (line) lines.push(line);
          const room = rows - want.length - foot.length;
          if (lines.length > room) { lines.length = Math.max(1, room); lines[lines.length - 1] = lines[lines.length - 1].slice(0, cols - 3) + '...'; }
          for (const l of lines) want.push([fill(l), 0]);
        }
        while (want.length < rows - foot.length) want.push([fill(''), 0]);
        want.push(...foot);
        const first = !st.cells;
        st.cells = st.cells || [];
        let busy = false;
        x.textBaseline = 'middle'; x.textAlign = 'center';
        x.font = `600 ${Math.round(ch * .82)}px "Barlow Condensed", "Big Shoulders Display", sans-serif`;
        for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
          const i = r * cols + c, to = FLAPS.includes(want[r][0][c]) ? want[r][0][c] : ' ';
          const cell = st.cells[i] || (st.cells[i] = {from: to, to, t0: 0});
          const stepNow = () => Math.max(0, Math.floor((t - cell.t0) / .042));
          const span = (FLAPS.indexOf(cell.to) - FLAPS.indexOf(cell.from) + FLAPS.length) % FLAPS.length;
          let ch0 = stepNow() >= span ? cell.to : FLAPS[(FLAPS.indexOf(cell.from) + stepNow()) % FLAPS.length];
          if (to !== cell.to) {
            if (first) { cell.from = cell.to = ch0 = to; }
            else { cell.from = ch0; cell.to = to; cell.t0 = t + r * .07 + c * .014; }
          }
          const moving = ch0 !== cell.to;
          busy = busy || moving;
          const px = pad + c * cw, py = pad + r * ch;
          x.fillStyle = '#1a1b1f'; rounded(x, px + .8, py + 1, cw - 1.6, ch - 2, 2.5); x.fill();
          x.fillStyle = '#25262b'; x.fillRect(px + .8, py + 1, cw - 1.6, (ch - 2) / 2);
          if (ch0 !== ' ') { x.fillStyle = want[r][1] === 1 ? '#ffd34d' : want[r][1] === 2 ? '#8fe3d6' : '#f4f0e6'; x.fillText(ch0, px + cw / 2, py + ch * .54); }
          if (moving) { x.fillStyle = 'rgba(0,0,0,.42)'; x.fillRect(px + .8, py + 1, cw - 1.6, (ch - 2) / 2); }
          x.fillStyle = '#08080a'; x.fillRect(px + .8, py + ch / 2 - .6, cw - 1.6, 1.2);
        }
        x.textAlign = 'left';
        return busy;
      }},

      // A teleprinter: the old sheet runs down and out, and the new one comes
      // out of the machine a line at a time.
      paper: {blend: 'multiply', tick: 0, snap: true, paint(x, w, h, st, t, b) {
        const age = t - st.at, line = 27, feed = st.old ? Math.min(Math.ceil(h / line), Math.floor(age / .058)) * line : h;
        const busy = feed < h;
        if (busy && st.snap) x.drawImage(st.snap, 0, feed + (Math.floor(age / .058) % 2), w, h);
        x.save();
        x.beginPath(); x.rect(0, 0, w, Math.min(h, feed)); x.clip();
        x.translate(busy ? (Math.floor(age / .058) % 2) * .6 : 0, feed - h);
        const ink = b.ink || '#17171c', red = '#c8371f', u = Math.max(w / 380, .8), pad = 24 * u, cw = w - pad * 2;
        const type = s => `700 ${Math.round(s)}px "Courier Prime", "Courier New", monospace`, head = s => `${Math.round(s)}px "Anton", "Big Shoulders Display", sans-serif`;
        x.textBaseline = 'top'; x.fillStyle = ink;
        let y = pad * 1.5;
        if (st.clock) {
          x.font = head(118 * u); x.fillText(st.time, pad - 3 * u, y - 16 * u);
          const tw = x.measureText(st.time).width;
          x.font = type(24 * u); x.fillText(st.ampm, pad + tw + 10 * u, y + 2 * u);
          y += 112 * u;
          x.font = type(22 * u); x.fillText(st.day, pad, y);
          if (st.wx) { const wx = st.wx.temp + ' ' + st.wx.sky.toUpperCase(); x.fillText(wx, w - pad - x.measureText(wx).width, y); }
          y += 36 * u;
          if (st.days.length) {
            // The next days, typed as a small table under the date: the names, then the highs.
            const col = cw / st.days.length;
            st.days.forEach((d, i) => {
              x.font = type(18 * u); x.fillText(d.name.toUpperCase(), pad + i * col, y);
              x.font = head(29 * u); x.fillText(d.high + '°', pad + i * col, y + 20 * u);
            });
            y += 60 * u;
          }
        }
        x.fillRect(pad, y, cw, 5 * u); x.fillRect(pad, y + 9 * u, cw, 1.5 * u);
        y += 26 * u;
        const footH = st.song ? 96 * u : 0;
        if (st.story) {
          x.font = type(21 * u);
          x.fillText(cut(x, plain(st.story.source).toUpperCase(), cw - 120 * u), pad, y);
          if (st.story.ago) {                                                      // how old it is, stamped in red
            x.save();
            x.translate(w - pad - 62 * u, y + 10 * u); x.rotate(-.07);
            x.strokeStyle = red; x.fillStyle = red; x.lineWidth = 2.5 * u;
            const ago = st.story.ago.replace(/ ago$/, '').toUpperCase();
            x.font = type(18 * u);
            const sw = x.measureText(ago).width + 18 * u;
            rounded(x, -sw / 2, -15 * u, sw, 30 * u, 5 * u); x.stroke();
            x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText(ago, 0, 1 * u);
            x.restore();
          }
          y += 40 * u;
          const f = fit(x, plain(st.story.title).toUpperCase(), cw, h - y - footH - pad, [64, 58, 52, 46, 41, 36, 32].map(v => v * u), head, 1.1);
          x.font = head(f.size); x.fillStyle = ink; x.textBaseline = 'top';
          f.lines.forEach((text, i) => x.fillText(text, pad, y + i * f.size * 1.1));
        }
        if (st.song) {
          const fy = h - pad - footH + 14 * u;
          x.fillRect(pad, fy, cw, 1.5 * u);
          x.font = type(18 * u); x.fillText('NOW PLAYING', pad, fy + 14 * u);
          x.font = head(32 * u); x.fillText(cut(x, plain(st.song.track).toUpperCase(), cw), pad, fy + 36 * u);
          x.font = type(19 * u); x.fillText(cut(x, plain(st.song.artist), cw), pad, fy + 72 * u);
        }
        x.restore();
        return busy;
      }},

      // A sign of small lamps: the old story runs off to the left, the new one runs in from the right.
      led: {blend: 'screen', tick: 0, paint(x, w, h, st, t, b) {
        const wide = w > h, u = wide ? h / 470 : w / 380, pad = 24 * u, cw = w - pad * 2 - (b.right || 0), age = t - st.at;
        const dots = (s, wt = 900) => `${wt} ${Math.round(s)}px "Doto", "DotGothic16", monospace`;
        const lit = (color, blur) => { x.fillStyle = color; x.shadowColor = color; x.shadowBlur = blur * u; };
        x.fillStyle = 'rgba(255,190,90,.07)';                                      // the unlit lamps
        for (let yy = 6 * u; yy < h; yy += 7 * u) for (let xx = 6 * u; xx < w; xx += 7 * u) x.fillRect(xx, yy, 2.2 * u, 2.2 * u);
        x.textBaseline = 'top';
        let y = pad;
        if (st.clock) {
          lit('#fff3d6', 10); x.font = dots((wide ? 104 : 124) * u);
          x.fillText(st.time, pad - 4 * u, y - 12 * u);
          const tw = x.measureText(st.time).width, side = pad + tw + 16 * u;
          lit(pal[0], 8); x.font = dots(28 * u); x.fillText(st.ampm, wide ? side : pad + tw + 10 * u, y);
          if (wide) {
            lit('#ffb62e', 7); x.font = dots(29 * u); x.fillText(cut(x, st.day, pad + cw - side), side, y + 32 * u);
            if (st.wx) { lit('#73e9ff', 7); x.fillText(cut(x, st.wx.temp + ' ' + st.wx.sky.toUpperCase(), pad + cw - side), side, y + 66 * u); }
            y += 104 * u;
          } else {
            y += 122 * u;
            lit('#ffb62e', 7); x.font = dots(32 * u); x.fillText(st.day, pad, y);
            y += 42 * u;
            if (st.wx) { lit('#73e9ff', 7); x.fillText(cut(x, st.wx.temp + ' ' + st.wx.sky.toUpperCase(), cw), pad, y); y += 42 * u; }
          }
        }
        lit('#ff5d73', 6);
        for (let i = 0; i < cw; i += 14 * u) x.fillRect(pad + i, y + 6 * u, 6 * u, 6 * u);
        y += 28 * u;
        const footH = st.song ? (wide ? 46 : 84) * u : 0, room = h - y - footH - pad;
        const half = .75, leaving = age < half && st.old, s = leaving ? st.old : st.story;
        let busy = false;
        if (s) {
          // The words move in steps of one lamp, as a real sign does.
          const u2 = leaving ? smooth(age / half) : 1 - smooth((age - half) / 1.1), dx = Math.round((leaving ? -u2 : (age > 60 ? 0 : u2)) * w / (8 * u)) * 8 * u;
          busy = age < half + 1.1;
          x.save();
          x.beginPath(); x.rect(0, y, w, room); x.clip();
          x.translate(dx, 0);
          lit('#ff5d73', 6); x.font = dots(27 * u);
          x.fillText(cut(x, plain([s.source, s.ago.replace(/ ago$/, '')].filter(Boolean).join(' · ')).toUpperCase(), cw), pad, y);
          const f = fit(x, plain(s.title).toUpperCase(), cw, room - 40 * u, [50, 46, 42, 38, 34, 31, 28].map(v => v * u), dots, 1.1);
          lit('#ffb62e', 7); x.font = dots(f.size);
          f.lines.forEach((text, i) => x.fillText(text, pad, y + 38 * u + i * f.size * 1.1));
          x.restore();
        }
        if (st.song) {
          const fy = h - pad - footH + 10 * u, song = '♪ ' + plain(st.song.track).toUpperCase();
          lit('#8dffa0', 6); x.font = dots(28 * u);
          if (wide) x.fillText(cut(x, song + '  ' + plain(st.song.artist).toUpperCase(), cw), pad, fy);
          else {
            x.fillText(cut(x, song, cw), pad, fy);
            lit('#5fbf74', 5); x.font = dots(24 * u, 700);
            x.fillText(cut(x, plain(st.song.artist).toUpperCase(), cw), pad, fy + 40 * u);
          }
        }
        x.shadowBlur = 0;
        return busy;
      }},

      // A lit shop sign: the tube flickers, and the new story is on it when it comes back.
      lightbox: {blend: 'multiply', tick: 0, paint(x, w, h, st, t, b) {
        const u = Math.max(w / 380, .8), pad = 22 * u, cw = w - pad * 2, age = t - st.at;
        const heavy = s => `${Math.round(s)}px "Dela Gothic One", "Anton", sans-serif`, small = s => `500 ${Math.round(s)}px "DM Mono", ui-monospace, monospace`;
        const ink = '#16131c', red = b.red || '#d8321f', teal = b.teal || '#0c7f84';
        // Off, on, off, on: the times the tube is dark while a story changes.
        const dark = st.old && [[0, .09], [.14, .34], [.4, .47], [.62, .9]].some(([a, c]) => age >= a && age < c);
        const s = st.old && age < .34 ? st.old : st.story, busy = Boolean(st.old) && age < 1.9;
        // After the last flicker the parts come on one after another.
        const on = n => !st.old || age > 60 || age < .34 || age > .9 + n * .22;
        x.textBaseline = 'top';
        let y = pad;
        if (st.clock && on(0)) {
          x.fillStyle = red; rounded(x, pad, y, cw, 150 * u, 14 * u); x.fill();
          x.globalCompositeOperation = 'destination-out';
          x.font = heavy(104 * u); x.textAlign = 'center'; x.fillStyle = '#000';
          x.fillText(st.time, w / 2 - 16 * u, y + 2 * u);
          const tw = x.measureText(st.time).width;
          x.font = small(22 * u); x.textAlign = 'left'; x.fillText(st.ampm, w / 2 - 16 * u + tw / 2 + 6 * u, y + 26 * u);
          x.globalCompositeOperation = 'source-over';
        }
        if (st.clock) {
          y += 166 * u;
          if (on(0)) {
            x.fillStyle = ink; x.font = small(23 * u); x.fillText(st.day, pad, y);
            if (st.wx) { x.fillStyle = teal; const wx = st.wx.temp + ' ' + st.wx.sky.toUpperCase(); x.font = heavy(22 * u); x.fillText(wx, w - pad - x.measureText(wx).width, y - 3 * u); }
          }
          y += 40 * u;
        }
        x.fillStyle = ink; x.fillRect(pad, y, cw, 4 * u);
        y += 20 * u;
        let footH = st.song ? 104 * u : 0;
        if (s) {
          // A long story takes the song's room: the story matters more.
          const sizes = [46, 42, 38, 34, 31, 28].map(v => v * u), title = plain(s.title);
          let f = fit(x, title, cw, h - y - 36 * u - footH - pad, sizes, heavy, 1.2);
          if (f.short && footH) { footH = 0; f = fit(x, title, cw, h - y - 36 * u - pad, sizes, heavy, 1.2); }
          if (on(1)) {
            x.fillStyle = red; x.font = small(21 * u);
            x.fillText(cut(x, plain([s.source, s.ago].filter(Boolean).join(' · ')).toUpperCase(), cw), pad, y);
            x.fillStyle = ink; x.font = heavy(f.size);
            f.lines.forEach((text, i) => x.fillText(text, pad, y + 34 * u + i * f.size * 1.2));
          }
        }
        if (st.song && footH && on(2)) {
          const fy = h - pad - footH + 10 * u;
          x.fillStyle = ink; rounded(x, pad, fy, cw, 94 * u, 12 * u); x.fill();
          x.globalCompositeOperation = 'destination-out'; x.fillStyle = '#000';
          x.font = heavy(27 * u); x.fillText(cut(x, '♪ ' + plain(st.song.track), cw - 32 * u), pad + 16 * u, fy + 12 * u);
          x.font = small(20 * u); x.fillText(cut(x, plain(st.song.artist).toUpperCase(), cw - 32 * u), pad + 16 * u, fy + 56 * u);
          x.globalCompositeOperation = 'source-over';
        }
        if (dark) { x.globalCompositeOperation = 'source-over'; x.fillStyle = 'rgba(52,46,70,.62)'; x.fillRect(0, 0, w, h); }
        return busy;
      }},
    };

    const board = cfg.board && (() => {
      const b = cfg.board, kind = KINDS[b.kind];
      const sheetOf = laid(world, b.quad, 'city-board city-board-' + b.kind, () => 2), {x, w, h, S, src, el: c} = sheetOf;
      c.style.mixBlendMode = kind.blend;
      const snap = kind.snap ? sheet(w * S, h * S) : null;
      const st = {story: null, old: null, at: -99, clock: b.clock !== false, snap};
      let dirty = true, busy = false, lastTick = -1;
      return {
        el: c,
        touch() { dirty = true; },
        story(s, t, quiet) {
          if (JSON.stringify(s) === JSON.stringify(st.story)) return;
          const title = s && st.story && s.title !== st.story.title;
          if (snap && title && !quiet) { const sx = snap.getContext('2d'); sx.clearRect(0, 0, snap.width, snap.height); sx.drawImage(src, 0, 0); }
          st.old = title && !quiet ? st.story : null;
          st.story = s; st.at = title && !quiet ? t : -99;
          dirty = true;
        },
        draw(t) {
          const tick = kind.tick ? Math.floor(t * kind.tick) : 0;
          if (!dirty && !busy && tick === lastTick) return;
          dirty = false; lastTick = tick;
          st.time = now.time; st.ampm = now.ampm; st.day = now.day;
          st.wx = weather ? {temp: Math.round(weather.temp) + '°', sky: SKY_WORD[kindNow()] || '', low: Number.isFinite(weather.low) ? Math.round(weather.low) + '°' : ''} : null;
          st.song = music;
          st.days = daysOn === 'board' ? days : [];
          x.setTransform(S, 0, 0, S, 0, 0);
          x.globalCompositeOperation = 'source-over'; x.globalAlpha = 1; x.shadowBlur = 0; x.textAlign = 'left';
          x.clearRect(0, 0, w, h);
          busy = Boolean(kind.paint(x, w, h, st, t, b));
          sheetOf.show();
        },
      };
    })();

    // ---------------------------------------------------------- the room's lights
    // A lamp in the picture is one of the room's real lights. Lit, it takes
    // the light's colour and glows; off, it goes dim. These are parts of
    // the page over the picture, because only they can tint what is painted.
    const lampEls = (cfg.lamps || []).map(lamp => {
      const r = lamp.r || 60, tint = el('i', 'city-lamp'), halo = el('i', 'city-lamp-glow');
      for (const [n, k] of [[tint, 1.5], [halo, 3.2]]) Object.assign(n.style, {left: lamp.at[0] - r * k + 'px', top: lamp.at[1] - r * k + 'px', width: r * k * 2 + 'px', height: r * k * 2 + 'px'});
      world.append(tint, halo);
      return {tint, halo};
    });
    function lamps() {
      lampEls.forEach(({tint, halo}, i) => {
        const l = lights[i], c = l && /^#[0-9a-f]{6}$/i.test(l.color || '') ? rgb(l.color) : [255, 179, 107];
        const strong = Math.max(...c) - Math.min(...c) > 60;      // a white light leaves the lamp as it is painted
        tint.className = 'city-lamp' + (!l ? '' : l.on ? (strong ? ' on' : '') : ' off');
        halo.className = 'city-lamp-glow' + (l && l.on ? ' on' : '');
        tint.style.setProperty('--c', `rgb(${c.join(' ')})`); halo.style.setProperty('--c', `rgb(${c.join(' ')} / .5)`);
      });
    }

    // ---------------------------------------------------------- looking closer
    const vig = el('div', 'city-vig');
    const capKick = el('div', 'city-cap-k'), capName = el('div', 'city-cap-n'), capText = el('div', 'city-cap-d'), capAct = el('div', 'city-cap-a');
    const cap = el('div', 'city-cap', capKick, capName, capText, capAct);
    const ret = el('div', 'city-ret', el('i'), el('i'), el('i'), el('i'));
    const pips = el('div', 'city-pips');
    const hint = el('div', 'city-hint', el('b', '', '▲'), 'Look around');
    Frame.scene.append(vig);
    Frame.overlay.append(ret, cap, pips, hint);
    let canKeys = !framed, hinted = false, capFor = '';
    const tell = msg => { if (framed) try { window.parent.postMessage(msg, location.origin === 'null' ? '*' : location.origin); } catch {} };
    const say = () => tell({keys: Frame.home || !(cfg.places || []).length ? '' : look >= 0 ? 'all' : 'up'});
    function caption() {
      const list = places(), p = list[look];
      if (!p) return;
      const role = ROLES[p.role] || ROLES.view, l = lights[p.lamp || 0];
      capKick.textContent = `${String(look + 1).padStart(2, '0')} / ${String(list.length).padStart(2, '0')}  ${role[0]}`;
      capName.textContent = p.name;
      const kind = kindNow();
      const text = {
        news: story ? [[story.source, story.ago].filter(Boolean).join(' · '), story.title] : ['', 'No news yet'],
        weather: weather ? [(SKY_WORD[kind] || '') + (skyPick ? ', for a minute' : ''), Math.round(weather.temp) + '°' + (Number.isFinite(weather.low) ? '   low ' + Math.round(weather.low) + '°' : '')] : ['', SKY_WORD[kind]],
        song: music ? [music.artist, music.track] : ['', 'Nothing is playing'],
        light: l ? [l.on ? 'On' : 'Off', l.name + (l.on && l.value && l.value !== 'On' ? '   ' + l.value : '')] : ['', ''],
        sky: ['', p.text || ''], rail: ['', p.text || ''], view: ['', p.text || ''],
      }[p.role] || ['', ''];
      capText.replaceChildren(el('small', '', text[0]), el('span', '', text[1]));
      const act = p.role === 'light' && l ? (l.on ? 'Switch off' : 'Switch on') : p.act || role[1];
      capAct.replaceChildren(...(act ? [el('b', '', 'OK'), act] : []));
      pips.replaceChildren(...list.map((_, i) => el('i', i === look ? 'on' : '')));
      // The frame stands on the place itself, wherever the camera could put it.
      const big = p.role === 'light' ? [300, 300] : [760, 440], sx = (p.at[0] - cam.x) * cam.z + W / 2, sy = (p.at[1] - cam.y) * cam.z + H / 2;
      Object.assign(ret.style, {left: clamp(sx - big[0] / 2, 20, W - big[0] - 20) + 'px', top: clamp(sy - big[1] / 2, 20, H - big[1] - 20) + 'px', width: big[0] + 'px', height: big[1] + 'px'});
    }
    function go(i, t) {
      const list = places();
      if (!list.length || Frame.home) return;
      const far = look < 0 ? 1 : clamp(dist(list[look].at, list[i].at) / 900, .5, 1);
      look = i; lookAt = t;
      glide(t, 1.1 + far * .9);
      root.classList.add('city-looking');
      cap.classList.remove('on'); ret.classList.remove('on');
      capFor = '';
      hint.classList.remove('on');
      say();
    }
    function leave(t) {
      if (look < 0) return;
      look = -1;
      glide(t, 2.2);
      root.classList.remove('city-looking');
      cap.classList.remove('on'); ret.classList.remove('on');
      say();
    }
    let clock = 0;                // the loop's time, for a key that arrives between frames
    function key(name) {
      const t = clock, list = places();
      if (!list.length || Frame.home) return;
      if (look < 0) { if (name === 'up') go(0, t); return; }
      lookAt = t;
      if (name === 'back' || name === 'escape' || name === 'backspace') return leave(t);
      if (name === 'enter' || name === 'space') return act(t);
      const here = list[look].at, way = {left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1]}[name];
      if (!way) return;
      let best = -1, score = 1e9;
      list.forEach((p, i) => {
        if (i === look) return;
        const dx = p.at[0] - here[0], dy = p.at[1] - here[1], along = dx * way[0] + dy * way[1], across = Math.abs(dx * way[1]) + Math.abs(dy * way[0]);
        if (along < 30) return;
        const sc = along + across * 2.2;
        if (sc < score) { score = sc; best = i; }
      });
      if (best >= 0) go(best, t); else if (name === 'down') leave(t);
    }
    const PICKS = ['rain', 'snow', 'fog', 'storm', null];
    function act(t) {
      const p = places()[look];
      if (!p) return;
      if (p.role === 'news') { if (framed) tell({story: 1}); else nextSample(); }
      if (p.role === 'weather') {
        const list = PICKS.filter(k => k !== sky.kind && !(cfg.under === 'cloud' && k === 'snow'));
        skyPick = list[(list.indexOf(skyPick) + 1) % list.length]; skyPickUntil = t + 75;
        repaint();
      }
      if (p.role === 'song') for (let i = 0; i < 4; i++) rings.push({x: p.at[0], y: p.at[1], t0: t + i * .22, c: rgb(pal[i % pal.length]).join(',')});
      if (p.role === 'sky') { if (!launch()) for (const f of flyers.slice(0, 5)) { fly(f, false); f.wait = R() * 1.5; f.z = rnd(.6, 1); f.size = lerp(A.far || 2.2, A.near || 13, f.z); f.v = rnd(90, 150); f.y = p.at[1] + rnd(-90, 60); } else { ship.y = p.at[1] + rnd(-40, 20); } }
      if (p.role === 'rail') rails.forEach(r => r.go());
      if (p.role === 'light') {
        const l = lights[p.lamp || 0];
        if (l) { l.on = !l.on; lamps(); if (framed) tell({light: l.key || l.name}); }
      }
      capFor = '';
    }
    // Alone in a browser there is no TV to ask for the next story.
    const SAMPLES = [
      {source: 'Reuters', ago: '35 min ago', title: 'Scientists Confirm the Moon Is Still Up There, Doing Fine'},
      {source: 'The Guardian', ago: '1 hr ago', title: 'City Council Votes to Make Tuesdays Slightly Longer'},
      {source: 'Bloomberg', ago: '3 hr ago', title: 'Markets Rally After Someone Finally Says the Quiet Part Out Loud, and Nobody Can Quite Believe How Long It Took Them to Do It'},
    ];
    let sample = 0;
    function nextSample() { story = SAMPLES[sample++ % SAMPLES.length]; board && board.story(story, clock); repaint(); capFor = ''; }

    if (framed) addEventListener('message', e => {
      if (e.source !== window.parent || !e.data || typeof e.data !== 'object') return;
      if (e.data.keys === true) { canKeys = true; say(); }
      if (typeof e.data.key === 'string') key(e.data.key);
    });
    else addEventListener('keydown', e => {
      const name = {ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'enter', ' ': 'enter', Escape: 'escape', Backspace: 'back'}[e.key];
      if (name) { e.preventDefault(); key(name); }
    });

    // ---------------------------------------------------------- what the room says
    let first = true;
    Frame.onData((data, changed) => {
      if (changed.has('weather')) { weather = data.weather; sky = Frame.sky(data.weather); days = Frame.days(); }
      if (changed.has('music')) music = data.music && data.music.track ? data.music : null;
      if (changed.has('lights')) { lights = (data.lights || []).map(l => ({...l})); lamps(); }
      if (changed.has('headline')) {
        story = data.headline && data.headline.title ? data.headline : null;
        board && board.story(story && {source: story.source || '', ago: story.ago || '', title: story.title}, clock, first);
      }
      if (changed.has('home')) { if (Frame.home) leave(clock); say(); }
      first = false;
      repaint();
      capFor = '';
    });
    Frame.onMinute(d => {
      const h = d.getHours();
      now.time = (h % 12 || 12) + ':' + String(d.getMinutes()).padStart(2, '0');
      now.ampm = h < 12 ? 'AM' : 'PM';
      now.day = d.toLocaleDateString('en-US', {weekday: 'short'}).toUpperCase() + ' ' + d.getDate() + ' ' + d.toLocaleDateString('en-US', {month: 'short'}).toUpperCase();
      sky = Frame.sky(weather);
      repaint();
    });
    // A letter drawn before its font arrived is drawn again when it has.
    for (const f of cfg.fonts || []) document.fonts.load(f, 'Aa09°♪ ニュース' + AD_WORDS.join('')).then(repaint, () => {});
    document.fonts.ready.then(repaint);
    setTimeout(repaint, 3000); setTimeout(repaint, 12000);
    new MutationObserver(repaint).observe(root, {attributes: true, attributeFilter: ['class']});
    say();
    if (params.has('look')) setTimeout(() => go(clamp(Number(params.get('look')) || 0, 0, Math.max(0, places().length - 1)), clock), 0);

    // ---------------------------------------------------------- one frame
    let slowFor = 0;
    Frame.loop((t, dt) => {
      clock = t;
      // A TV that falls behind for six seconds draws fewer dots from then on.
      slowFor = dt > 1 / 30 * 1.45 ? slowFor + dt : Math.max(0, slowFor - dt * 2);
      if (slowFor > 6 && lower > .5) { lower = lower > .75 ? .75 : .5; slowFor = 0; size(); }
      if (skyPick && t > skyPickUntil) { skyPick = null; repaint(); capFor = ''; }
      if (look >= 0 && t - lookAt > 40) leave(t);
      camera(t);

      // The words under a place arrive once the camera has.
      if (look >= 0 && !move && capFor !== String(look)) { capFor = String(look); caption(); cap.classList.add('on'); ret.classList.add('on'); }
      if (canKeys && !hinted && !Frame.home && t > 2 && look < 0 && (cfg.places || []).length && !mapping && Frame.still === null) { hinted = true; hint.classList.add('on'); setTimeout(() => hint.classList.remove('on'), 9000); }

      const kind = kindNow(), wind = clamp((sky.wind || 0) / 30, 0, 1), blow = (.25 + wind) * (cfg.blow || 1);
      for (const r of roads) r.step(dt);
      for (const r of rails) r.step(dt);
      for (const f of flyers) {
        if (f.wait > 0) { f.wait -= dt; continue; }
        f.x += f.dir * f.v * dt; f.y += f.dir * f.slope * f.v * dt;
        if (f.x < A.x0 - 70 || f.x > A.x1 + 70) fly(f, false);
      }
      if (cfg.ships && A) {
        if (ship) { ship.x += ship.dir * ship.v * dt; if (ship.x < A.x0 - ship.s * 1.2 || ship.x > A.x1 + ship.s * 1.2) ship = null; }
        else if ((shipDue -= dt) <= 0) { launch(); shipDue = rnd(140, 320); }
      }
      if (cfg.birds && A) {
        if (flock) { flock.x += flock.dir * flock.v * dt; flock.y += flock.rise * dt; if (flock.x < A.x0 - 200 || flock.x > A.x1 + 200) flock = null; }
        else if ((flockDue -= dt) <= 0) {
          const dir = R() < .5 ? 1 : -1, n = Math.floor(rnd(4, 10)), s = rnd(...(cfg.birds.size || [5, 9]));
          flock = {dir, s, v: rnd(46, 80), rise: rnd(-6, 3), x: dir > 0 ? A.x0 - 100 : A.x1 + 100, y: rnd(...cfg.birds.y),
            birds: Array.from({length: n}, (_, i) => ({dx: -dir * i * s * rnd(2.2, 3.4), dy: (i % 2 ? 1 : -1) * i * s * rnd(.6, 1.3), ph: rnd(0, TAU), k: rnd(.8, 1.15)}))};
          flockDue = rnd(...(cfg.birds.every || [50, 160]));
        }
      }
      for (const v of vents) {
        if ((v.due -= dt) > 0) continue;
        v.due = rnd(.12, .3) / (v.rate || 1);
        const s = v.size || 1;
        puffs.push({x: v.at[0] + rnd(-2, 2) * s, y: v.at[1], vx: (blow * 16 + rnd(-3, 3)) * s * (v.indoors ? .15 : 1), vy: -rnd(9, 17) * s, r: rnd(2.5, 4) * s, grow: rnd(4, 7) * s, t0: t, life: rnd(2.6, 4.6), in: Boolean(v.indoors), a: v.alpha || .26});
      }
      for (let i = puffs.length - 1; i >= 0; i--) {
        const p = puffs[i];
        p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.grow * dt;
        if (t - p.t0 > p.life) puffs.splice(i, 1);
      }

      g.setTransform(1, 0, 0, 1, 0, 0);
      g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
      g.clearRect(0, 0, cv.width, cv.height);
      g.setTransform(k * cam.z, 0, 0, k * cam.z, k * (W / 2 - cam.x * cam.z), k * (H / 2 - cam.y * cam.z));

      // ---- out of doors, behind the wall of the room
      for (const s of screens) s.draw(t);
      g.save();
      g.clip(air, 'evenodd');
      g.globalCompositeOperation = 'lighter';
      for (const s of glints) {
        let u = (t - s.at) / s.life;
        if (u > 1) { s.x = rnd(s.box[0], s.box[2]); s.y = rnd(s.box[1], s.box[3]); s.at = t + rnd(0, 5); s.life = rnd(.8, 2.6); u = -1; }
        if (u < 0) continue;
        const a = Math.sin(u * Math.PI) ** 2, r = night ? 5 : 7;
        spot(g, night ? '255,214,150' : '255,252,236', s.x, s.y, r, r, a * .9);
        if (!night) { g.globalAlpha = a * .8; g.fillStyle = '#fff'; g.fillRect(s.x - 5, s.y - .4, 10, .8); g.fillRect(s.x - .4, s.y - 5, .8, 10); }
      }
      for (const s of sparkles) {
        let u = (t - s.at) / s.life;
        if (u > 1 || u < -50) { s.x = rnd(s.box[0], s.box[2]); s.y = rnd(s.box[1], s.box[3]); s.at = t + rnd(0, 3); s.life = rnd(.5, 1.6); s.w = lerp(5, 22, (s.y - s.box[1]) / (s.box[3] - s.box[1])); u = -1; }
        if (u < 0) continue;
        g.globalAlpha = Math.sin(u * Math.PI) * .75; g.fillStyle = '#fff';
        g.fillRect(s.x - s.w / 2, s.y, s.w, Math.max(1, s.w * .09));
      }
      g.globalCompositeOperation = 'source-over';
      for (const r of roads) r.draw();
      for (const r of rails) r.draw();
      g.globalCompositeOperation = 'lighter';
      for (const [bx, by, color, period, r = 9] of cfg.beacons || []) {
        const a = Math.max(0, Math.sin(t * TAU / (period || 2.4) + bx)) ** 6;
        if (a > .02) spot(g, rgb(color || '#ff4a3d').join(','), bx, by, r, r, a);
      }
      for (const m of rings) {
        const u = (t - m.t0) / 1.8;
        if (u < 0 || u > 1) continue;
        g.globalAlpha = (1 - u) * .8; g.strokeStyle = `rgb(${m.c})`; g.lineWidth = 3 * (1 - u) + .5;
        g.beginPath(); g.arc(m.x, m.y, 12 + u * 150, 0, TAU); g.stroke();
      }
      while (rings.length && t - rings[0].t0 > 2) rings.shift();
      g.globalCompositeOperation = 'source-over';
      for (const p of puffs) if (!p.in) { const u = (t - p.t0) / p.life; spot(g, '255,255,255', p.x, p.y, p.r, p.r, Math.sin(u * Math.PI) * p.a); }
      const thick = kind === 'fog' ? 2.6 : kind === 'cloud' || kind === 'rain' || kind === 'storm' ? 1.5 : 1;
      for (const b of mist) {
        const m = b.m, [x0, , x1] = m.box, span = x1 - x0 + b.rx * 2;
        b.x += (m.speed || 5) * (.4 + wind) * dt;
        if (b.x > x1 + b.rx) b.x -= span; if (b.x < x0 - b.rx) b.x += span;
        spot(g, m.color || '255,255,255', b.x, b.y + Math.sin(t * .07 + b.ph) * 8, b.rx, b.rx * (m.flat || .28), clamp((m.alpha || .14) * thick, 0, .75) * (.75 + .25 * Math.sin(t * .11 + b.ph)));
      }
      if (kind === 'fog' && cfg.under !== 'cloud') for (let i = 0; i < 6; i++) spot(g, hazeRGB.join(','), ((i * 421 + t * (9 + i * 2)) % (W + 900)) - 450, 300 + i * 95, 620, 190, .34);
      for (const f of flyers) if (f.wait <= 0) drawFlyer(f, t);
      if (ship) drawShip(t);
      if (flock) drawFlock(t);
      if (cfg.under !== 'cloud' && (kind === 'rain' || kind === 'storm')) {
        const n = kind === 'storm' ? 280 : 190, slope = .12 + wind * .5;
        // Pale rain is lost on a pale sky: by day it is the grey blue of wet air.
        g.strokeStyle = night ? 'rgba(190,210,255,.42)' : `rgba(${cfg.rain || '58,84,120'},.4)`; g.lineWidth = 1.2; g.globalAlpha = 1;
        g.beginPath();
        for (let i = 0; i < n; i++) {
          const d = drops[i], len = 26 * d.v;
          d.y += 1150 * d.v * dt; d.x -= 1150 * d.v * slope * dt;
          if (d.y > H) { d.y -= H + len; d.x = R() * (W + 300) - 50; }
          g.moveTo(d.x, d.y); g.lineTo(d.x - len * slope, d.y + len);
        }
        g.stroke();
      }
      if (cfg.under !== 'cloud' && kind === 'snow') {
        g.fillStyle = '#fff';
        for (let i = 0; i < 170; i++) {
          const d = drops[i];
          d.y += 62 * d.v * dt; d.x += (Math.sin(t * .9 + d.ph) * 16 - wind * 60) * dt;
          if (d.y > H) { d.y -= H; d.x = R() * W; }
          g.globalAlpha = .55 + .4 * d.v % 1; g.beginPath(); g.arc(d.x, d.y, 1.4 + (i % 4) * .7, 0, TAU); g.fill();
        }
      }
      if (kind === 'storm') {
        if ((flashDue -= dt) <= 0) { flash = 1; flashDue = rnd(5, 16); }
        if (flash > .01) {
          g.globalAlpha = 1; g.fillStyle = `rgba(235,240,255,${flash * .32})`;
          if (cfg.under === 'cloud') { g.globalCompositeOperation = 'lighter'; spot(g, '225,232,255', W * (.3 + .4 * Math.sin(flashDue * 9)), cfg.air ? cfg.air.horizon + 110 : H * .7, 520, 150, flash * .8); g.globalCompositeOperation = 'source-over'; }
          else g.fillRect(0, 0, W, H);
          flash *= Math.pow(.004, dt);
        }
      }
      g.restore();

      // ---- in the room
      g.globalCompositeOperation = 'source-over';
      for (const p of puffs) if (p.in) { const u = (t - p.t0) / p.life; spot(g, '255,255,255', p.x, p.y, p.r, p.r * 1.2, Math.sin(u * Math.PI) * p.a); }
      if (cfg.dust) {
        g.fillStyle = night ? '#ffe2b0' : '#fffbe8';
        for (const d of dust) {
          d.x += Math.sin(t * .3 + d.ph) * 3 * dt + d.v * .25 * dt; d.y -= d.v * dt * .5;
          if (d.y < cfg.dust[1]) { d.y = cfg.dust[3]; d.x = rnd(cfg.dust[0], cfg.dust[2]); }
          g.globalAlpha = .28 + .26 * Math.sin(t * .7 + d.ph);
          g.beginPath(); g.arc(d.x, d.y, d.r, 0, TAU); g.fill();
        }
      }
      g.globalAlpha = 1;
      if (board) board.draw(t);
      if (mapping) drawMap();
    });

    // ---------------------------------------------------------- ?map
    // Everything measured, drawn over the picture, to check a city by eye.
    function drawMap() {
      g.setTransform(k, 0, 0, k, 0, 0);
      g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
      g.font = '11px ui-monospace, monospace'; g.textBaseline = 'top'; g.lineWidth = 1;
      for (let x = 0; x <= W; x += 60) { g.strokeStyle = x % 240 ? 'rgba(255,255,255,.18)' : 'rgba(255,255,255,.5)'; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); }
      for (let y = 0; y <= H; y += 60) { g.strokeStyle = y % 240 ? 'rgba(255,255,255,.18)' : 'rgba(255,255,255,.5)'; g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke(); }
      const tag = (text, x, y, color) => { g.fillStyle = 'rgba(0,0,0,.75)'; g.fillRect(x, y, g.measureText(text).width + 6, 14); g.fillStyle = color; g.fillText(text, x + 3, y + 1); };
      for (let x = 0; x <= W; x += 120) for (let y = 0; y <= H; y += 120) tag(x + ',' + y, x + 2, y + 2, '#fff');
      const poly = (pts, color, name) => { g.strokeStyle = color; g.lineWidth = 2; g.beginPath(); outline(g, pts); g.stroke(); if (name) tag(name, pts[0][0] + 4, pts[0][1] + 4, color); };
      if (cfg.window) poly(cfg.window, '#39e6ff', 'window');
      (cfg.cover || []).forEach((c, i) => poly(c, '#ff5ad1', 'cover ' + i));
      (cfg.screens || []).forEach((s, i) => poly(s.quad, '#ffe14a', i + ' ' + (s.show || 'ads')));
      if (cfg.board) poly(cfg.board.quad, '#7dff8a', 'board');
      const line = (r, color, name) => {
        g.strokeStyle = color; g.lineWidth = 2; g.beginPath();
        r.path.forEach((p, i) => i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1])); g.stroke();
        for (const p of r.path) { g.fillStyle = color; g.fillRect(p[0] - p[2] / 2, p[1] - 2, p[2], 4); }
        tag(name, r.path[0][0] + 6, r.path[0][1] + 6, color);
      };
      (cfg.roads || []).forEach((r, i) => line(r, '#ffffff', 'road ' + i));
      (cfg.rails || []).forEach((r, i) => line(r, '#ff9a3d', 'rail ' + i));
      if (A) { g.strokeStyle = '#9fb4ff'; g.setLineDash([8, 6]); g.strokeRect(A.x0, A.top, A.x1 - A.x0, A.horizon - A.top); g.setLineDash([]); tag('air (top to horizon)', A.x0 + 4, A.horizon - 16, '#9fb4ff'); }
      const boxes = (list, color, name) => (list || []).forEach((b, i) => { g.strokeStyle = color; g.strokeRect(b[0], b[1], b[2] - b[0], b[3] - b[1]); tag(name + ' ' + i, b[0] + 2, b[1] + 2, color); });
      boxes(cfg.glints, '#fff48a', 'glint'); boxes(cfg.water, '#8ad8ff', 'water'); boxes((cfg.mist || []).map(m => m.box), '#d0d0d0', 'mist');
      if (cfg.dust) boxes([cfg.dust], '#ffcf8a', 'dust');
      const dot = (p, color, name) => { g.fillStyle = color; g.beginPath(); g.arc(p[0], p[1], 5, 0, TAU); g.fill(); tag(name, p[0] + 8, p[1] - 6, color); };
      (cfg.beacons || []).forEach((b, i) => dot(b, '#ff5a4d', 'beacon ' + i));
      (cfg.steam || []).forEach((s, i) => dot(s.at, '#ffffff', 'steam ' + i));
      (cfg.lamps || []).forEach((l, i) => { dot(l.at, '#ffb36b', 'lamp ' + i); g.strokeStyle = '#ffb36b'; g.beginPath(); g.arc(l.at[0], l.at[1], l.r || 60, 0, TAU); g.stroke(); });
      (cfg.places || []).forEach((p, i) => {
        const z = p.zoom || 1.8;
        g.strokeStyle = '#ff3df0'; g.setLineDash([4, 4]); g.strokeRect(p.at[0] - W / 2 / z, p.at[1] - H / 2 / z, W / z, H / z); g.setLineDash([]);
        dot(p.at, '#ff3df0', 'place ' + i + ' ' + p.name);
      });
    }

    return {key, go: i => go(i, clock), leave: () => leave(clock)};
  };
})();
