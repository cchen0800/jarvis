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
    veil     how thick the grey of bad weather lies, 1 unless given. A
             picture that is all sky takes less (.6), or fog hides it whole.
    water    where the sun glints on water
    air      one place indoors where dust drifts in the sunlight
    cards    false for a theme that sets its own words on the picture (a
             poster, 75-under-the-sky.html) in place of the glass cards.
             The page puts them in an element of class pic-ui, so they go
             away under the home screen, and reads the class pic-night on
             the page for its pale ink.
    pale     how dim the hour and the weather make the picture before the
             ink turns pale: the sum of the colour laid over it, 330 unless
             given (deep night only). Words set straight on the picture
             need more (580), or dark ink sinks into a rain sky.

  What is alive without a video: the real hour colours the picture (pink at
  dawn, plain at midday, gold in the evening, deep blue at night), the real
  weather shows outside its windows, the sea glints, dust drifts in the sun.
  ?hour=21 shows an hour; ?sky=rain shows a weather (frame.js).
*/
(function () {
  const W = 1920, CW = 960, CH = 540;                // the weather is drawn at half size
  const el = Frame.el;
  const mix = (a, b, f) => a.map((c, i) => c + (b[i] - c) * f);
  // The colour laid over the picture at each hour. White changes nothing.
  const HOURS = [[0, [50, 64, 116]], [4.8, [50, 64, 116]], [6.3, [255, 200, 180]], [8.5, [255, 255, 255]],
    [16.3, [255, 255, 255]], [18.2, [255, 210, 154]], [19.3, [198, 130, 140]], [20.4, [50, 64, 116]], [24, [50, 64, 116]]];
  const WEATHER = {clear: [255, 255, 255], cloud: [216, 222, 230], rain: [170, 180, 196], storm: [130, 140, 162],
    snow: [208, 215, 226], fog: [228, 231, 234]};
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
    const fx = el('canvas', 'pic-fx'); fx.width = CW; fx.height = CH;
    world.append(still, fx);
    const focus = cfg.focus || [.5, .5];
    world.style.transformOrigin = focus[0] * 100 + '% ' + focus[1] * 100 + '%';
    const grade = el('div', 'pic-grade');
    Frame.scene.append(world, grade, el('div', 'pic-homeshade'));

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

    // ---------------------------------------------------------- the hour and the weather
    let kind = 'clear', night = false;
    function tone() {
      const d = new Date(), q = params.get('hour');
      const hour = q !== null ? Number(q) : d.getHours() + d.getMinutes() / 60;
      let i = 1; while (i < HOURS.length - 1 && HOURS[i][0] <= hour) i++;
      const [h0, c0] = HOURS[i - 1], [h1, c1] = HOURS[i];
      const byHour = mix(c0, c1, Math.min(1, Math.max(0, (hour - h0) / (h1 - h0))));
      kind = Frame.sky(Frame.data.weather).kind;
      const c = byHour.map((v, k) => Math.round(v * WEATHER[kind][k] / 255));
      night = c[0] + c[1] + c[2] < (cfg.pale || 330);
      root.style.setProperty('--tone', 'rgb(' + c.join(' ') + ')');
      grade.style.display = c.every(v => v > 252) ? 'none' : '';
      root.classList.toggle('pic-night', night);
      seed();
    }

    // Rain, snow and fog, outside the windows only. The sea's glints and the
    // dust in the sunbeam, by day and under a clear sky, while the picture
    // is still (a video brings its own).
    const g = fx.getContext('2d');
    const box = r => [r[0] * CW, r[1] * CH, (r[2] - r[0]) * CW, (r[3] - r[1]) * CH];
    const outside = (cfg.outside || []).map(box), water = (cfg.water || []).map(box), air = cfg.air ? box(cfg.air) : null;
    let mask = null;
    if (cfg.mask) { const m = new Image(); m.onload = () => { mask = m; }; m.src = cfg.mask; }
    const veil = cfg.veil == null ? 1 : cfg.veil;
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
      if (outside.length && kind !== 'clear') {
        g.save();
        g.beginPath(); for (const r of outside) g.rect(...r); g.clip();
        // A grey veil takes the summer blue out of the sky; fog is the veil alone, thick.
        g.fillStyle = kind === 'fog' ? 'rgb(236,240,243)' : kind === 'cloud' ? 'rgb(206,214,224)' : kind === 'snow' ? 'rgb(222,228,236)' : 'rgb(176,188,204)';
        g.globalAlpha = veil * (kind === 'fog' ? .66 : kind === 'cloud' ? .3 : kind === 'snow' ? .42 : .44);
        g.fillRect(0, 0, CW, CH);
        g.globalAlpha = 1;
        if (kind === 'snow') {
          g.fillStyle = 'rgba(255,255,255,.92)';
          for (const d of drops) { d.y += d.v * dt; d.x += Math.sin(t * .6 + d.v) * 6 * dt; if (d.y > CH) { d.y = -2; d.x = Math.random() * CW; } g.fillRect(d.x, d.y, 2, 2); }
        } else if (drops.length) {
          g.strokeStyle = 'rgba(240,246,252,.5)'; g.lineWidth = 1; g.beginPath();
          for (const d of drops) { d.y += d.v * dt; d.x += d.v * .12 * dt; if (d.y > CH) { d.y = -10; d.x = Math.random() * CW; } g.moveTo(d.x, d.y); g.lineTo(d.x + 1.4, d.y + 11); }
          g.stroke();
        }
        if (mask) { g.globalCompositeOperation = 'destination-in'; g.drawImage(mask, 0, 0, CW, CH); }
        g.restore();
      }
      if (moving || night || (kind !== 'clear' && kind !== 'cloud')) return;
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

    // ---------------------------------------------------------- the cards
    const none = () => {};
    let fit = none, setWeather = none, setSong = none, setStory = none;
    if (cfg.cards !== false) (function () {
      const glass = (cls, ...kids) => el('div', 'pic-glass ' + cls, el('i', 'pic-bg'), el('i', 'pic-tint'), el('div', 'pic-body', ...kids));
      const wx = el('div', 'pic-wx');
      const clock = glass('pic-clock', Frame.overlay.querySelector('.fr-top'), wx);
      const song = el('div', 'pic-song'); song.hidden = true;
      const dock = el('div', 'pic-dock', clock, song);
      const src = el('div', 'src'), title = el('div', 'title');
      const news = glass('pic-news', src, title); news.hidden = true;
      const ui = el('div', 'pic-ui', dock, news);
      Frame.scene.append(ui);
      if (cfg.soft) for (const n of ui.querySelectorAll('.pic-bg')) n.style.backgroundImage = url(cfg.soft);
      // Each card's glass shows the piece of the blurred picture that lies
      // behind it, so the card has to know where it stands on the screen.
      fit = function () {
        const s = Frame.stage.getBoundingClientRect(), k = s.width / W || 1;
        for (const n of ui.querySelectorAll('.pic-glass')) {
          const r = n.getBoundingClientRect();
          n.firstChild.style.backgroundPosition = (-(r.left - s.left) / k).toFixed(0) + 'px ' + (-(r.top - s.top) / k).toFixed(0) + 'px';
        }
      };
      setWeather = function (w) {
        wx.hidden = !w;
        if (!w) return;
        const k = Frame.sky(w).kind, name = k === 'storm' ? 'rain' : k === 'clear' ? (night ? 'moon' : 'sun') : k;
        wx.innerHTML = '<svg viewBox="0 0 24 24">' + ICON[name] + '</svg>';
        const temp = el('b', '', Math.round(w.temp) + '°'), rest = el('span', '', [w.sky, Number.isFinite(w.low) ? 'low ' + Math.round(w.low) + '°' : ''].filter(Boolean).join(' · '));
        wx.append(temp, rest);
      };
      setSong = function (m) {
        const on = Boolean(m && m.track);
        song.hidden = !on;
        song.replaceChildren();
        if (!on) return;
        const art = el('span', 'art'); if (m.art) art.style.backgroundImage = url(m.art);
        song.append(art, el('span', 't', m.track), el('span', 'a', m.artist || ''));
      };
      setStory = function (h, animate) {
        news.hidden = !(h && h.title);
        if (news.hidden) return;
        src.replaceChildren(el('i'), h.source || '', el('span', 'ago', h.ago || ''));
        title.textContent = h.title;
        if (animate && title.animate) for (const n of [src, title])
          n.animate([{opacity: 0, transform: 'translateY(10px)'}, {opacity: 1, transform: 'none'}], {duration: 600, easing: 'cubic-bezier(.2,.8,.2,1)'});
      };
    })();

    let first = true;
    Frame.onData((d, changed) => {
      if (changed.has('weather')) { tone(); setWeather(d.weather); }
      if (changed.has('music')) setSong(d.music);
      if (changed.has('headline')) setStory(d.headline, !first);
      first = false;
      fit();
    });
    Frame.onMinute(() => { tone(); setWeather(Frame.data.weather); fit(); });
    addEventListener('resize', fit);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
    let fitAt = 0;
    Frame.loop((t, dt) => {
      if (t > fitAt) { fitAt = t + 2; fit(); }       // a frame that had no size when it loaded gets its glass here
      if (!moving) world.style.transform = 'scale(' + (1 + .028 * (.5 - .5 * Math.cos(t * 6.283 / 100))).toFixed(5) + ')';
      draw(t, dt);
    });
  };
})();
