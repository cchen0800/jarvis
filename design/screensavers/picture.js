/*
  A theme made from one picture. Chris, 2026-10-05: he finds a picture he
  likes (Pinterest), it becomes the backdrop of the TV, and it is alive.
  tools/picture_theme.py turns a picture of any shape into the wide one a
  TV needs, and later into a loop of video. This file is the part every
  picture theme shares; a theme page is the picture's name and a few
  measurements:

    <link rel="stylesheet" href="frame.css"><link rel="stylesheet" href="picture.css">
    <script src="frame.js" data-id="73-seaside-kitchen" data-name="Seaside kitchen"></script>
    <script src="picture.js"></script>
    <script>Picture({image: 'pictures/seaside-kitchen.jpg', ...})</script>

  What Picture() takes. Every place is [left, top, right, bottom] as parts
  of the picture, 0 to 1:
    image    the picture, 16:9, in pictures/
    soft     the same picture small and blurred: the glass of the cards
    video    a clip of the picture moving, when one exists (tools/
             picture_theme.py video makes it from the clip Chris sends). It
             plays over the still picture, round and round. Until it plays,
             or without one, the still picture breathes in and out slowly.
    fade     how many seconds one round of the clip takes to fade into the
             next, 1.5 unless given. A clip that ends far from where it
             began (a cloud that has grown) takes longer (3).
    focus    [x, y], the point that slow move holds still
    outside  where the picture shows the open air (windows, a door). Rain,
             snow and fog are drawn there and nowhere else.
    mask     a picture of exactly which pixels in those places are sky and
             sea (tools/picture_theme.py mask makes it), so the weather
             falls behind a plant or a window frame, not over it
    water    where the sun glints on water
    air      one place indoors where dust drifts in the sunlight
    cards    false for a theme that sets its own words on the picture (a
             poster, 75-under-the-sky.html) in place of the glass cards.
             The page puts them in an element of class pic-ui, so they go
             away under the home screen.
    layout   where the words go and how they look and move (see below).
             Left out, it is the glass cards along the foot. 'auto' has
             the layout chosen for the picture.
    map      how bright and how busy each part of the picture is: 32 by 18
             cells, two hex digits each for brightness, then the same for
             detail (tools/picture_theme.py read writes it). 'auto' puts
             the words where the picture is calm, and each part takes
             dark or pale ink from what lies behind it.
    ink      the dark ink, a colour taken from the picture (read writes it)
    drift    how a still picture moves: 'breathe' (in and out), 'pan'
             (side to side) or 'push' (slowly closer and back)
    motion  the id of a <script type="x-shader/x-fragment"> in the page:
             a shader that moves the picture's own pixels, so nothing of
             the picture is redrawn (Chris, 2026-10-26: "it needs to have
             the same exact amount of detail and intricacy as the photo").
             It writes `void scene()` and reads t (seconds into the hour on
             this machine's clock, as the lamp bulbs count it), r (its
             canvas's size), v (0 to 1 from the bottom left) and u_pic (the
             picture). Its data-loop says how many seconds it takes to come
             round (a whole part of an hour); tools/picture_lamps.mjs asks
             the same shader what each lamp bulb sees. The still picture
             shows until its first frame, and stays without WebGL. ?at=SEC
             starts it at that second of the hour.

  A layout is seven choices. As an object:
    {look, motion, time, date, weather, news, song}
  or as text, in that order: 'poster,wipe,ml,ml,ml,br,bl'.
    look     glass (frosted cards), poster (heavy plain type), serif (a
             tall italic), fine (thin numbers, small capitals) or block
             (tall condensed capitals). Every look but glass sets the
             words straight on the picture.
    motion   how the words arrive, and how the minute and the story
             change: rise, fade, wipe, zoom or type
    time, date, weather, news, song
             one of nine places (tl tc tr, ml mc mr, bl bc br: top, middle
             or bottom, then left, centre or right), or off
  The phone can send another layout for the theme ({layout: ...} from the
  TV's page, or ?layout=... in the address); '' goes back to the theme's
  own. 'auto:2' is the second other layout chosen for the picture.
  PictureLayout (below) is the part that chooses; it needs no TV, so the
  phone can load this file and ask it the same question.

  What is alive without a video: real rain and snow fall outside its
  windows, the sea glints, dust drifts in the sun. ?sky=rain shows a weather
  (frame.js). No colour is ever laid over the picture: it shows as bright at
  midnight and in a storm as at noon (Chris, 2026-10-06: the hour's colour
  left a quarter of the brightness at night).
*/
(function () {
  const W = 1920, H = 1080, CW = 960, CH = 540;      // the weather is drawn at half size

  // ------------------------------------------------------------ the layout
  // The part that chooses where the words go. Nothing of the TV is in it.
  const SPOTS = ['tl', 'tc', 'tr', 'ml', 'mc', 'mr', 'bl', 'bc', 'br'];
  const PARTS = ['time', 'date', 'weather', 'news', 'song'];
  const LOOKS = ['glass', 'poster', 'serif', 'fine', 'block'];
  const MOTIONS = ['rise', 'fade', 'wipe', 'zoom', 'type'];
  const FOOT = {look: 'glass', motion: 'rise', time: 'bl', date: 'bl', weather: 'bl', news: 'br', song: 'bl'};
  // The arrangements 'auto' picks from, each drawn to be looked at:
  // where the time, the date, the weather, the news and the song go.
  const ARRANGE = ['bl,bl,bl,br,bl', 'tl,tl,tl,br,bl', 'tr,tr,tr,bl,br', 'ml,ml,ml,ml,bl', 'mr,mr,mr,mr,br', 'tc,tc,tc,bc,bc',
    'bc,bc,bc,tc,tc', 'tl,tr,bl,br,bc', 'br,br,br,bl,tl', 'mc,mc,mc,bc,tc', 'bl,tl,tl,br,tr', 'tr,tr,br,bl,tl', 'tl,bl,bl,tr,br'];
  // About how much room a part takes in each look, [wide, high], and how
  // far the look stands from the edge of the screen, [x, y]. The weather
  // is two rows: the weather now, and the next days under it.
  const ROOM = {
    glass: {edge: [72, 72], time: [430, 150], date: [430, 54], weather: [430, 100], news: [520, 190], song: [430, 72]},
    poster: {edge: [120, 104], time: [520, 140], date: [400, 96], weather: [520, 114], news: [440, 240], song: [400, 80]},
    serif: {edge: [112, 96], time: [600, 190], date: [420, 50], weather: [420, 98], news: [560, 250], song: [420, 56]},
    fine: {edge: [104, 92], time: [560, 180], date: [320, 44], weather: [320, 118], news: [480, 190], song: [360, 60]},
    block: {edge: [100, 84], time: [620, 240], date: [460, 66], weather: [420, 136], news: [480, 200], song: [420, 60]},
  };
  function hash(text) {
    let h = 2166136261;
    for (const c of String(text)) h = Math.imul(h ^ c.codePointAt(0), 16777619);
    return h >>> 0;
  }
  // 'a,b,...' or an object, made whole: anything missing or wrong comes from `base`.
  function parse(want, base) {
    const out = {...FOOT, ...(base || {})};
    const keys = ['look', 'motion', ...PARTS];
    const got = typeof want === 'string' ? Object.fromEntries(want.split(',').map((v, i) => [keys[i], v.trim()])) : (want || {});
    if (LOOKS.includes(got.look)) out.look = got.look;
    if (MOTIONS.includes(got.motion)) out.motion = got.motion;
    for (const k of PARTS) if (got[k] === 'off' || SPOTS.includes(got[k])) out[k] = got[k];
    return out;
  }
  const text = l => ['look', 'motion', ...PARTS].map(k => l[k]).join(',');
  // The map of the picture: 32 by 18 cells, brightness then detail, 0 to 255.
  const MW = 32, MH = 18, CELL = W / MW;
  function readMap(hex) {
    if (typeof hex !== 'string' || hex.length !== MW * MH * 4 || /[^0-9a-f]/i.test(hex)) return null;
    const at = i => parseInt(hex.substr(i * 2, 2), 16);
    return {lum: Array.from({length: MW * MH}, (_, i) => at(i)), busy: Array.from({length: MW * MH}, (_, i) => at(MW * MH + i))};
  }
  // What lies under a box of the screen: {lum, busy}, each cell counted by how much of it the box covers.
  function under(map, x0, y0, x1, y1) {
    let lum = 0, busy = 0, all = 0;
    for (let cy = 0; cy < MH; cy++) for (let cx = 0; cx < MW; cx++) {
      const w = Math.min(x1, (cx + 1) * CELL) - Math.max(x0, cx * CELL), h = Math.min(y1, (cy + 1) * CELL) - Math.max(y0, cy * CELL);
      if (w <= 0 || h <= 0) continue;
      lum += map.lum[cy * MW + cx] * w * h; busy += map.busy[cy * MW + cx] * w * h; all += w * h;
    }
    return all ? {lum: lum / all, busy: busy / all} : {lum: 128, busy: 0};
  }
  // About where each part stands: {part: [x0, y0, x1, y1]}. Parts that
  // share a place stand one under the other.
  function boxes(l) {
    const room = ROOM[l.look], out = {};
    for (const at of SPOTS) {
      const mine = PARTS.filter(k => l[k] === at);
      if (!mine.length) continue;
      const w = Math.max(...mine.map(k => room[k][0])), h = mine.reduce((sum, k) => sum + room[k][1], 0) + (mine.length - 1) * 26;
      const x = at[1] === 'l' ? room.edge[0] : at[1] === 'c' ? (W - w) / 2 : W - room.edge[0] - w;
      let y = at[0] === 't' ? room.edge[1] : at[0] === 'm' ? (H - h) / 2 : H - room.edge[1] - h;
      for (const k of mine) {
        const pw = room[k][0], px = at[1] === 'l' ? x : at[1] === 'c' ? (W - pw) / 2 : x + w - pw;
        out[k] = [px, y, px + pw, y + room[k][1]];
        y += room[k][1] + 26;
      }
    }
    return out;
  }
  // How badly a layout suits a picture. Low is good: every part lies on a
  // calm piece of it, clear of the thing the picture is about, and no two
  // groups touch. `hard` is the worst any one part has it, 0 to about 1.5.
  function cost(l, map, focus) {
    const all = boxes(l), bare = l.look !== 'glass';
    let sum = 0, hard = 0;
    for (const k of PARTS) {
      const b = all[k];
      if (!b) continue;
      if (map) {
        const u = under(map, ...b);
        // Neither ink reads on a middle grey, and small words are lost in detail.
        const mine = u.busy / 60 + (bare ? (1 - Math.abs(u.lum - 128) / 128) * .5 : 0);
        sum += mine * (k === 'time' ? 2 : 1);
        hard = Math.max(hard, mine);
      }
      if (focus && focus[0] * W > b[0] - 90 && focus[0] * W < b[2] + 90 && focus[1] * H > b[1] - 90 && focus[1] * H < b[3] + 90) sum += 3;
      for (const o of PARTS) {
        const c = all[o];
        if (c && o > k && l[o] !== l[k] && b[0] < c[2] + 30 && c[0] < b[2] + 30 && b[1] < c[3] + 30 && c[1] < b[3] + 30) sum += 4;
      }
    }
    return {sum, hard};
  }
  // A layout for one picture. The same picture gets the same layout on
  // every screen; n = 1, 2, ... asks for the next other one, and no two in
  // a row share a look or an arrangement. A picture too busy for bare words
  // gets them on glass.
  function choose(o) {
    const h = hash(o.seed || ''), map = typeof o.map === 'string' ? readMap(o.map) : o.map, used = new Set();
    let got = null;
    for (let n = 0; n <= (o.n || 0); n++) {
      const motion = MOTIONS.includes(o.motion) ? o.motion : MOTIONS[((h >>> 7) + n) % MOTIONS.length];
      // The calmest arrangement for a look, with one not used yet ahead of
      // one that was. Bare words are never put where one part cannot be read.
      const best = look => ARRANGE.map((a, i) => {
        const l = parse(look + ',' + motion + ',' + a), c = cost(l, map, o.focus);
        return {l, i, hard: c.hard, sum: c.sum + (hash(o.seed + '/' + i) % 100) / 100 * (map ? .2 : 3) + (used.has(i) ? 1.5 : 0)};
      }).filter(x => look === 'glass' || x.hard <= 1 || LOOKS.includes(o.look)).sort((x, y) => x.sum - y.sum)[0];
      got = best(LOOKS.includes(o.look) ? o.look : LOOKS[(h + n) % LOOKS.length]) || best('glass');
      if (used.size >= ARRANGE.length - 1) used.clear();
      used.add(got.i);
    }
    return got.l;
  }
  window.PictureLayout = {SPOTS, PARTS, LOOKS, MOTIONS, ARRANGE, FOOT, parse, text, choose, cost, boxes, readMap, under};
  if (!window.Frame) return;                         // loaded by the phone, for the part above alone

  const el = Frame.el;
  const ICON = {
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
    cloud: '<path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.3 1.5A3.5 3.5 0 0 0 7 18z"/>',
    rain: '<path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.3 1.5A3.5 3.5 0 0 0 7 15z"/><path d="M8 18l-1 3M12 18l-1 3M16 18l-1 3"/>',
    snow: '<path d="M7 15h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.3 1.5A3.5 3.5 0 0 0 7 15z"/><path d="M8 19h.01M12 21h.01M16 19h.01"/>',
    fog: '<path d="M4 9h16M4 13h16M6 17h12"/>',
  };
  const url = s => 'url("' + String(s).replace(/["\\\n]/g, '') + '")';

  window.Picture = function (cfg) {
    Frame.fps = 30;
    const root = document.documentElement, params = new URLSearchParams(location.search);

    // ---------------------------------------------------------- the picture
    const world = el('div', 'pic-world'), still = el('img', 'pic-img');
    still.alt = ''; still.src = cfg.image;
    const fx = el('canvas', 'pic-fx');
    world.append(still, fx);
    // The weather keeps its half-size units, drawn at the TV's own pixels
    // (K screen pixels a unit, 4 on a 4K TV), so rain and glints are crisp.
    const K = Frame.pixels(CW, CH, fx);
    fx.width = Math.round(CW * K); fx.height = Math.round(CH * K);
    const focus = cfg.focus || [.5, .5];
    world.style.transformOrigin = focus[0] * 100 + '% ' + focus[1] * 100 + '%';
    Frame.scene.append(world, el('div', 'pic-homeshade'));
    const moveIt = cfg.motion ? motion(cfg.motion, cfg.image, world, fx) : null;
    // How a still picture moves, there and back in 100 seconds (k goes 0 to 1 to 0).
    const drift = {
      pan: k => 'scale(1.035) translateX(' + ((k - .5) * 2.6).toFixed(4) + '%)',
      push: k => 'scale(' + (1 + .06 * k).toFixed(5) + ')',
    }[cfg.drift] || (k => 'scale(' + (1 + .028 * k).toFixed(5) + ')');

    // The loop of video, when the theme has one. Two players take turns,
    // the way the Smiski clips do (tvos/standby.js): the next starts a
    // little before the last one ends and fades in over it, so the loop
    // never jumps back to its first frame. The clip stops while an app
    // covers the home screen. Until it plays, the still picture shows.
    let moving = false;
    if (cfg.video && Frame.still === null) {
      const FADE = cfg.fade || 1.5;
      let front = 0, shown = true, parked = 0;
      const vids = [0, 1].map(() => {
        const v = el('video', 'pic-video');
        v.muted = v.defaultMuted = true; v.playsInline = true; v.preload = 'auto'; v.src = cfg.video;
        for (const a of ['muted', 'playsinline']) v.setAttribute(a, '');
        v.style.transitionDuration = FADE + 's';
        world.insertBefore(v, fx);
        return v;
      });
      const swap = () => {
        const old = vids[front]; front = 1 - front; const v = vids[front];
        v.currentTime = 0; v.play().catch(() => {});
        old.style.zIndex = 1; v.style.zIndex = 2; v.classList.add('on');
        clearTimeout(parked);
        parked = setTimeout(() => { old.classList.remove('on'); old.pause(); }, FADE * 1000 + 300);
      };
      for (const v of vids) {
        v.addEventListener('timeupdate', () => { if (shown && v === vids[front] && v.duration && v.duration - v.currentTime < FADE) swap(); });
        v.addEventListener('ended', () => { if (shown && v === vids[front]) swap(); });
      }
      vids[0].addEventListener('playing', () => { moving = true; vids[0].style.zIndex = 2; vids[0].classList.add('on'); world.style.transform = ''; }, {once: true});
      Frame.onRun(on => { shown = on; if (on) vids[front].play().catch(() => {}); else for (const v of vids) v.pause(); });
    }

    // ---------------------------------------------------------- the weather
    let kind = 'clear';
    function weather() { kind = Frame.sky(Frame.data.weather).kind; seed(); }

    // Rain and snow, outside the windows only. The sea's glints and the dust
    // in the sunbeam, under a clear sky, while the picture is still (a video
    // brings its own).
    const g = fx.getContext('2d');
    g.setTransform(K, 0, 0, K, 0, 0);
    const box = r => [r[0] * CW, r[1] * CH, (r[2] - r[0]) * CW, (r[3] - r[1]) * CH];
    const outside = (cfg.outside || []).map(box), water = (cfg.water || []).map(box), air = cfg.air ? box(cfg.air) : null;
    let mask = null;
    if (cfg.mask) { const m = new Image(); m.onload = () => { mask = m; }; m.src = cfg.mask; }
    const glints = [];
    for (const r of water) for (let n = Math.min(70, Math.max(3, Math.round(r[2] * r[3] / 260))); n > 0; n--)
      glints.push({x: r[0] + Math.random() * r[2], y: r[1] + Math.random() * r[3], p: Math.random() * 6.3, s: .5 + Math.random() * .9});
    const motes = [];
    if (air) for (let n = 0; n < 28; n++)
      motes.push({x: Math.random(), y: Math.random(), p: Math.random() * 6.3, v: .004 + Math.random() * .008, r: .7 + Math.random() * .9});
    let drops = [];
    function seed() {
      const n = kind === 'rain' ? 260 : kind === 'storm' ? 380 : kind === 'snow' ? 180 : 0;
      if (drops.length === n && drops.kind === kind) return;
      drops = [];
      drops.kind = kind;
      for (let i = 0; i < n; i++) drops.push({x: Math.random() * CW, y: Math.random() * CH, v: kind === 'snow' ? 14 + Math.random() * 18 : 300 + Math.random() * 180});
    }
    function draw(t, dt) {
      g.clearRect(0, 0, CW, CH);
      if (outside.length && drops.length) {
        g.save();
        g.beginPath(); for (const r of outside) g.rect(...r); g.clip();
        if (kind === 'snow') {
          g.fillStyle = 'rgba(255,255,255,.92)';
          for (const d of drops) { d.y += d.v * dt; d.x += Math.sin(t * .6 + d.v) * 6 * dt; if (d.y > CH) { d.y = -2; d.x = Math.random() * CW; } g.fillRect(d.x, d.y, 2, 2); }
        } else {
          g.strokeStyle = 'rgba(240,246,252,.5)'; g.lineWidth = 1; g.beginPath();
          for (const d of drops) { d.y += d.v * dt; d.x += d.v * .12 * dt; if (d.y > CH) { d.y = -10; d.x = Math.random() * CW; } g.moveTo(d.x, d.y); g.lineTo(d.x + 1.4, d.y + 11); }
          g.stroke();
        }
        if (mask) { g.globalCompositeOperation = 'destination-in'; g.drawImage(mask, 0, 0, CW, CH); }
        g.restore();
      }
      if (moving || (kind !== 'clear' && kind !== 'cloud')) return;
      for (const s of glints) {
        const a = Math.max(0, Math.sin(t * s.s + s.p)) ** 8;
        if (a > .03) { g.fillStyle = 'rgba(255,255,255,' + (a * .9).toFixed(2) + ')'; g.fillRect(s.x, s.y, 2 + a * 3, 1); }
      }
      if (air && kind === 'clear') for (const m of motes) {
        m.y -= m.v * dt; m.x += Math.sin(t * .2 + m.p) * .004 * dt;
        if (m.y < 0) { m.y = 1; m.x = Math.random(); }
        const a = .1 + .32 * Math.max(0, Math.sin(t * .45 + m.p));
        g.fillStyle = 'rgba(255,246,222,' + a.toFixed(2) + ')';
        g.beginPath(); g.arc(air[0] + m.x * air[2], air[1] + m.y * air[3], m.r, 0, 6.3); g.fill();
      }
    }

    // ---------------------------------------------------------- the words
    // The five parts, made once. A layout says where each one stands and
    // how the whole looks and moves; setLayout puts them there. A theme
    // with its own words (cards: false) has no layout until one is asked for.
    const clock = Frame.overlay.querySelector('.fr-clock') || document.querySelector('.fr-clock'), hm = clock.querySelector('.fr-hm');
    const P = {time: el('div', 'pic-p pic-time'), date: el('div', 'pic-p pic-date'), weather: el('div', 'pic-p pic-weather'),
      news: el('div', 'pic-p pic-story'), song: el('div', 'pic-p pic-track')};
    const src = el('div', 'src'), title = el('div', 'title');
    P.news.append(src, title);
    // The weather part is two rows: the weather now, and the next days
    // under it. The days are inside the part, so they go where it goes.
    const now = el('div', 'pic-now'), ahead = el('div', 'pic-days');
    P.weather.append(now, ahead);
    const ui = el('div', 'pic-ui pic-set');
    Frame.scene.append(ui);
    const map = PictureLayout.readMap(cfg.map), name = String(cfg.image || '').replace(/^.*\//, '');
    if (cfg.ink) root.style.setProperty('--ink-dark', cfg.ink);
    if (cfg.soft) root.style.setProperty('--soft', url(cfg.soft));
    const own = cfg.layout !== undefined ? cfg.layout : cfg.cards === false ? null : PictureLayout.FOOT;
    // The order the parts stand in when they share a place.
    const ORDER = {glass: ['time', 'date', 'weather', 'song', 'news'], poster: ['time', 'weather', 'news', 'date', 'song'],
      serif: ['time', 'date', 'weather', 'news', 'song'], fine: ['time', 'date', 'weather', 'news', 'song'],
      block: ['time', 'date', 'weather', 'news', 'song']};
    const glass = (cls, ...kids) => el('div', 'pic-glass pic-unit ' + cls, el('i', 'pic-bg'), el('i', 'pic-tint'), el('div', 'pic-body', ...kids));
    let layout = null, clockHome = null;

    function resolve(want) {
      if (want === null || want === undefined) return null;
      if (typeof want === 'string' && /^auto(:\d+)?$/.test(want))
        return PictureLayout.choose({map, focus: cfg.focus, seed: name, n: Number(want.split(':')[1] || 0)});
      return PictureLayout.parse(want);
    }
    function setLayout(want) {
      const next = resolve(want), key = next ? PictureLayout.text(next) : '';
      if (key === ui.dataset.layout) return;
      ui.dataset.layout = key;
      layout = next;
      root.classList.toggle('pic-set-on', Boolean(next));
      ui.className = 'pic-ui pic-set' + (next ? ' pic-look-' + next.look : '');
      ui.replaceChildren();
      if (!next) {                                   // back to the page's own words: the clock goes home
        if (clockHome) clockHome.parent.insertBefore(clock, clockHome.next);
        clockHome = null;
        return;
      }
      if (!clockHome) clockHome = {parent: clock.parentNode, next: clock.nextSibling};
      P.time.replaceChildren(clock);
      const cards = next.look === 'glass';
      for (const at of PictureLayout.SPOTS) {
        const mine = ORDER[next.look].filter(k => next[k] === at);
        if (!mine.length) continue;
        const spot = el('div', 'pic-spot');
        spot.dataset.at = at;
        for (const k of mine) P[k].classList.toggle('pic-unit', !cards || k === 'song');
        if (!cards) spot.append(...mine.map(k => P[k]));
        else {
          // On glass, the time, the date and the weather share one card; the story has its own; the song is a pill.
          const face = mine.filter(k => k !== 'news' && k !== 'song');
          if (face.length) spot.append(glass('pic-clock', ...face.map(k => P[k])));
          if (mine.includes('song')) spot.append(P.song);
          if (mine.includes('news')) spot.append(glass('pic-news', P.news));
        }
        ui.append(spot);
      }
      fillDate(new Date()); fillWeather(Frame.data.weather); fillSong(Frame.data.music); story(Frame.data.headline);
      fit();
      enter();
    }

    // Each look says the same things in its own way.
    const DAY = d => d.toLocaleDateString('en-US', {weekday: 'long'}), MONTH = d => d.toLocaleDateString('en-US', {month: 'long'});
    function fillDate(d) {
      if (!layout) return;
      const look = layout.look;
      if (look === 'poster') P.date.replaceChildren(el('span', 'n', String(d.getDate())),
        el('span', '', el('div', '', MONTH(d) + ", '" + String(d.getFullYear()).slice(2)), el('div', '', '( ' + DAY(d).toLowerCase() + ' )')));
      else if (look === 'block') P.date.replaceChildren(el('div', '', DAY(d)), el('div', '', MONTH(d) + ' ' + d.getDate()));
      else if (look === 'fine') P.date.textContent = d.toLocaleDateString('en-US', {weekday: 'short'}) + ' ' + String(d.getDate()).padStart(2, '0')
        + ' ' + d.toLocaleDateString('en-US', {month: 'short'});
      else P.date.textContent = DAY(d) + ', ' + MONTH(d) + ' ' + d.getDate();
    }
    function fillWeather(w) {
      P.weather.hidden = !w;
      if (!w || !layout) return;
      const look = layout.look, temp = Math.round(w.temp) + '°', sky = String(w.sky || ''), low = Number.isFinite(w.low) ? 'low ' + Math.round(w.low) + '°' : '';
      if (look === 'glass') {
        const s = Frame.sky(w), k = s.kind, name = k === 'storm' ? 'rain' : k === 'clear' ? (s.night ? 'moon' : 'sun') : k;
        now.innerHTML = '<svg viewBox="0 0 24 24">' + ICON[name] + '</svg>';
        now.append(el('b', '', temp), el('span', '', [sky, low].filter(Boolean).join(' · ')));
      } else if (look === 'poster') now.textContent = sky.toLowerCase() + ', ' + temp + '.';
      else if (look === 'serif') now.textContent = [sky + ', ' + temp, low].filter(Boolean).join(' · ');
      else now.replaceChildren(el('b', '', temp), ' ' + [sky, low].filter(Boolean).join(' · '));
      // The next days: each one its name and its high. picture.css sets
      // them in each look's own type. No forecast yet, no row.
      const days = Frame.days();
      ahead.hidden = !days.length;
      ahead.replaceChildren(...days.map(d => el('span', 'd', el('i', '', d.name), el('b', '', d.high + '°'))));
    }
    function fillSong(m) {
      const on = Boolean(m && m.track);
      P.song.hidden = !on;
      P.song.replaceChildren();
      if (!on || !layout) return;
      if (layout.look === 'glass') {
        const art = el('span', 'art');
        if (m.art) art.style.backgroundImage = url(m.art);
        P.song.append(art);
      }
      P.song.append(el('span', 't', m.track), el('span', 'a', m.artist || ''));
    }
    function story(h) {
      const on = Boolean(h && h.title), card = P.news.closest('.pic-glass');
      P.news.hidden = !on;
      if (card) card.hidden = !on;
      if (!on) return;
      src.replaceChildren(el('i'), h.source || '', el('span', 'ago', h.ago || ''));
      clearInterval(typing);
      title.textContent = h.title;
    }
    // The story written out a few letters at a time. The letters still to
    // come hold their room unseen, so no line moves while it is written.
    let typing = 0;
    function typeOut() {
      const full = title.textContent, done = el('span'), rest = el('span', 'rest', full), step = Math.max(1, Math.ceil(full.length / 48));
      let i = 0;
      title.replaceChildren(done, rest);
      clearInterval(typing);
      typing = setInterval(() => {
        i = Math.min(full.length, i + step);
        done.textContent = full.slice(0, i); rest.textContent = full.slice(i);
        if (i >= full.length) { clearInterval(typing); title.textContent = full; }
      }, 33);
    }

    // ---------------------------------------------------------- how the words move
    // Every move names both its ends, and waits inside its own frames: the
    // bedroom TV's browser jumps on a start delay, and freezes on an end
    // left for it to work out. The curve starts soft, for 30 pictures a second.
    const EASE = 'cubic-bezier(.4,0,.2,1)', OPEN = 'inset(-90px -90px -90px -90px)';
    const REST = {opacity: 1, transform: 'none', clipPath: OPEN}, UNSEEN = {opacity: 0, transform: 'none', clipPath: OPEN};
    const FROM = {rise: {...UNSEEN, transform: 'translateY(26px)'}, fade: UNSEEN, type: UNSEEN, zoom: {...UNSEEN, transform: 'scale(1.07)'},
      wipe: {...REST, clipPath: 'inset(-90px calc(100% + 90px) -90px -90px)'}};
    const AWAY = {rise: {...UNSEEN, transform: 'translateY(-14px)'}, fade: UNSEEN, type: UNSEEN, zoom: {...UNSEEN, transform: 'scale(.97)'},
      wipe: {...REST, clipPath: 'inset(-90px -90px -90px calc(100% + 90px))'}};
    // How long one part takes to arrive, and how long after the part before it starts, in milliseconds.
    const PACE = {rise: [900, 110], fade: [1500, 180], wipe: [1000, 140], zoom: [1300, 90], type: [700, 120]};
    function enter() {
      if (!layout || !ui.animate) return;
      const [takes, gap] = PACE[layout.motion], from = FROM[layout.motion];
      [...ui.querySelectorAll('.pic-unit')].forEach((n, i) => {
        const wait = 200 + i * gap, all = wait + takes;
        n.animate([{...from, offset: 0, easing: 'linear'}, {...from, offset: wait / all, easing: EASE}, {...REST, offset: 1}], {duration: all});
      });
      if (layout.motion === 'type' && !P.news.hidden) typeOut();
    }
    // One part goes and comes back changed: `put` runs while it is unseen.
    function change(node, put) {
      if (!layout || !node.animate || Frame.home) return put();
      const m = layout.motion, T = 1100;
      node.animate([{...REST, offset: 0, easing: EASE}, {...AWAY[m], offset: .36, easing: 'linear'},
        {...FROM[m], offset: .5, easing: EASE}, {...REST, offset: 1}], {duration: T});
      setTimeout(put, T * .43);
    }

    // ---------------------------------------------------------- glass and ink
    // Each card's glass shows the piece of the blurred picture that lies
    // behind it, so the card has to know where it stands on the screen.
    // A part with no card takes dark or pale ink from the picture behind
    // it, and a soft shade where the picture is busy or a middle grey.
    function fit() {
      const s = Frame.stage.getBoundingClientRect(), k = s.width / W;
      if (!k || !layout) return;
      for (const n of ui.querySelectorAll('.pic-glass')) {
        const r = n.getBoundingClientRect();
        n.firstChild.style.backgroundPosition = (-(r.left - s.left) / k).toFixed(0) + 'px ' + (-(r.top - s.top) / k).toFixed(0) + 'px';
      }
      if (layout.look === 'glass') return;
      for (const n of ui.querySelectorAll('.pic-unit')) {
        const r = n.getBoundingClientRect();
        if (!r.width) continue;
        const u = map ? PictureLayout.under(map, (r.left - s.left) / k, (r.top - s.top) / k, (r.right - s.left) / k, (r.bottom - s.top) / k) : {lum: 200, busy: 50};
        const need = Math.min(1, u.busy / 110 + Math.max(0, 1 - Math.abs(u.lum - 150) / 50) * .7);
        n.classList.toggle('pale', u.lum < 150);
        n.style.setProperty('--shade', (need < .25 ? 0 : Math.min(.4, need * .4)).toFixed(2));
      }
    }

    // ---------------------------------------------------------- what is asked for
    // ?layout=... in the address, or {layout: ...} from the TV's page, puts
    // another layout in place of the theme's own. '' is the theme's own.
    let asked = params.get('layout');
    const apply = () => setLayout(asked === null || asked === '' ? own : asked);
    if (window.parent !== window) addEventListener('message', e => {
      if (e.source !== window.parent || !e.data || typeof e.data !== 'object' || !('layout' in e.data)) return;
      const want = e.data.layout;
      asked = typeof want === 'string' || (want && typeof want === 'object') ? want : null;
      apply();
    });

    let first = true, shownTime = hm.textContent;
    Frame.onData((d, changed) => {
      if (changed.has('weather')) { weather(); fillWeather(d.weather); }
      if (changed.has('music')) fillSong(d.music);
      if (changed.has('headline')) {
        const h = d.headline;
        if (first || P.news.hidden || !(h && h.title)) story(h);
        else change(P.news, () => { story(h); if (layout && layout.motion === 'type') typeOut(); });
      }
      if (changed.has('home') && !Frame.home) enter();   // the screensaver came up: the words arrive
      first = false;
      fit();
    });
    Frame.onMinute(d => {
      fillWeather(Frame.data.weather); fillDate(d);
      const now = hm.textContent, was = shownTime;
      shownTime = now;
      if (layout && was && was !== now && !Frame.home) { hm.textContent = was; change(P.time, () => { hm.textContent = now; }); }
      fit();
    });
    addEventListener('resize', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
    // The page's own script runs to its end first, so a theme with its own
    // words has taken the clock before a layout that was asked for takes it.
    Promise.resolve().then(apply);
    let fitAt = 0;
    Frame.loop((t, dt) => {
      if (t > fitAt) { fitAt = t + 2; fit(); }       // a frame that had no size when it loaded gets its glass here
      if (!moving) world.style.transform = drift(.5 - .5 * Math.cos(t * 6.283 / 100));
      if (moveIt) moveIt(t);
      draw(t, dt);
    });
  };

  // The picture's own pixels, moved by the theme's shader (`motion` above).
  // Returns what draws one frame, or null when the shader cannot run.
  function motion(id, image, world, before) {
    const tag = document.getElementById(id);
    const cv = el('canvas', 'pic-motion');
    cv.width = W; cv.height = H;
    world.insertBefore(cv, before);
    let s;
    try {
      s = Frame.gl(cv, 'float t;vec2 r;vec2 v;uniform sampler2D u_pic;\n' + tag.textContent +
        '\nvoid main(){t=u_time;r=u_res;v=gl_FragCoord.xy/u_res;scene();}\n');
    } catch (e) {
      cv.remove();
      console.warn('The picture stays still:', e && e.message);
      return null;
    }
    // WebKit (the bedroom TV) can call a big picture loaded before it can be
    // drawn, and a shader given it then draws black. decode() waits.
    const img = new Image();
    let ready = false;
    img.src = image;
    (img.decode ? img.decode() : new Promise((ok, no) => { img.onload = ok; img.onerror = no; }))
      .then(() => { s.texture('u_pic', img); ready = true; }, () => cv.remove());
    const at = Number(new URLSearchParams(location.search).get('at'));
    const hour = () => (Date.now() % 3600000) / 1000;
    return t => {
      if (!ready) return;
      s.draw(at > 0 ? (at + t) % 3600 : hour());
      if (!cv.classList.contains('on')) cv.classList.add('on');
    };
  }
})();
