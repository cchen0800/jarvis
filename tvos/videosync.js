// The strip behind the TV copies the video on the screen.
//
// Chris, 2026-10-24: "Is it possible to have a similar effect as the Govee
// strips that mimic the color on the screen?" The strips already copy what
// Jarvis draws itself (light sync, the theme screensavers), because those
// pages know their own colours. This one reads a video on any site. The TV
// app runs it inside the page that plays, about 20 times a second, and sends
// what it gives back to the strip (homectl/videosync.py).
//
// It shrinks the picture the video shows now onto a small canvas, and
// averages the stretch of picture nearest each piece of the strip. A piece
// sits just outside the screen (data/strips.json). The video is read as if it
// filled the screen, so the top of the picture lights the top of the wall.
//
// - The film is the biggest video on the page with a picture, if it covers a
//   sixth of the window or more. None: state 'none', and the strip goes back
//   to its own look.
// - Netflix, HBO Max, Disney+ and Apple TV lock their picture (DRM). Only the
//   TV can show it, and a page reads black. State 'protected', no colours.
// - A video from another site that does not allow a read: state 'locked'.
// - Black bars inside the film (a wide film in a 16:9 picture) are left out,
//   so the strip wears the film, not the bars.
// - The strip trails the screen by lead_s: the TV takes that long over its
//   picture. The screensaver's strip does the same (tvos/standby.js).
// - A colour follows the picture within about a tenth of a second, so one
//   noisy frame does not flash the wall.
//
// It keeps what it needs between calls on window. The bedroom's TV app and
// the living room PC (livingroom/browser.mjs videoRead) run it in a script
// world of their own, which the site cannot see. It never waits and never
// throws.
//
//   (<this file>)({strips: [{name, points: [[x, y], ...]}], lead_s: -0.4})
//   -> {ok: true, state: 'playing', paused, strips: {name: 'rrggbb...'}, send, ms}
//
// `send` is true for a frame worth sending: new colours, or the same ones
// again after a second, which keeps the strip in its streaming mode.
(function (cfg) {
  'use strict';
  var H = 36;                 // the small picture is this many pixels high
  var MIN_SHARE = 1 / 6;      // a video must cover this much of the window
  var DEPTH = 0.16;           // how far in from the edge a piece reads, as a share of the picture's height
  var SPAN_MOST = 0.25;       // a piece reads at most this far each way along its edge
  var FOLLOW_S = 0.1;         // a colour gets most of the way to the picture's in this long
  var MORE_COLOUR = 1.25;     // colours a little stronger, as a light shows them weaker than a screen
  var BAR_DARK = 20;          // a row with nothing brighter than this (0 to 255) is a black bar
  var BAR_MOST = 0.3;         // a bar is never more than this share of the picture
  var BAR_HOLD_MS = 3000;     // a bar is the smallest seen in this long, so a dark scene is not cut
  var KEEP_MS = 1000;         // the same colours go again this often

  var S = window.__jarvisVideoSync || (window.__jarvisVideoSync = {colour: {}, queue: [], bars: [], last: '', sentAt: 0, key: ''});
  var now = performance.now();
  try {
    var strips = ((cfg && cfg.strips) || []).filter(function (s) {
      return s && typeof s.name === 'string' && s.points && s.points.length;
    }).slice(0, 4);
    if (!strips.length) return {ok: false, state: 'none', why: 'no strip to send to'};
    var key = JSON.stringify(strips);
    if (key !== S.key) { S.key = key; S.colour = {}; S.queue = []; S.last = ''; }
    var lag = Math.max(0, Math.min(1500, -1000 * (isFinite(cfg.lead_s) ? cfg.lead_s : -0.4)));

    var v = film();
    if (!v) { S.queue = []; return {ok: true, state: 'none'}; }
    if (v.mediaKeys || v.webkitKeys) { S.queue = []; return {ok: true, state: 'protected'}; }

    var w = Math.max(16, Math.min(128, Math.round(H * v.videoWidth / v.videoHeight)));
    var canvas = S.canvas || (S.canvas = document.createElement('canvas'));
    if (canvas.width !== w) canvas.width = w;
    if (canvas.height !== H) canvas.height = H;
    var g = S.g || (S.g = canvas.getContext('2d', {willReadFrequently: true}));
    g.imageSmoothingEnabled = true;
    g.imageSmoothingQuality = 'low';   // 'medium' cost 1 to 2 ms more a read in WebKit (tools/panel_probe/videosync.json)
    g.drawImage(v, 0, 0, w, H);
    var px;
    try { px = g.getImageData(0, 0, w, H).data; }
    catch (e) { S.queue = []; return {ok: true, state: 'locked'}; }

    var box = content(px, w, H, now);
    var dt = S.at ? Math.min(0.5, (now - S.at) / 1000) : 1;
    var follow = S.at ? 1 - Math.exp(-dt / FOLLOW_S) : 1;
    S.at = now;
    var frame = {};
    strips.forEach(function (s) {
      var spans = alongEach(s.points), hex = '';
      s.points.forEach(function (p, i) {
        var c = stronger(mean(px, w, box, p, spans[i]));
        var id = s.name + ':' + i, was = S.colour[id];
        var c2 = was ? [0, 1, 2].map(function (j) { return was[j] + (c[j] - was[j]) * follow; }) : c;
        S.colour[id] = c2;
        hex += c2.map(byte).join('');
      });
      frame[s.name] = hex;
    });

    // The TV shows this picture lag ms from now. The strip shows a colour at
    // once, so it gets the frame from lag ms ago.
    S.queue.push({at: now, frame: frame});
    var out = null;
    while (S.queue.length && now - S.queue[0].at >= lag) out = S.queue.shift();
    var ms = Math.round((performance.now() - now) * 10) / 10;
    if (!out) return {ok: true, state: 'playing', paused: Boolean(v.paused), send: false, ms: ms};
    var said = JSON.stringify(out.frame);
    var send = said !== S.last || now - S.sentAt >= KEEP_MS;
    if (send) { S.last = said; S.sentAt = now; }
    return {ok: true, state: 'playing', paused: Boolean(v.paused), strips: out.frame, send: send, ms: ms};
  } catch (e) {
    return {ok: false, state: 'error', why: String((e && e.message) || e).slice(0, 200)};
  }

  // The film: the biggest video with a picture that covers enough of the
  // window. A video the page has put in full screen covers all of it.
  function film() {
    var best = null, most = 0;
    var all = document.querySelectorAll('video');
    for (var i = 0; i < all.length; i++) {
      var m = all[i];
      if (!(m.readyState >= 2) || !m.videoWidth || !m.videoHeight) continue;
      var s = share(m);
      if (s >= MIN_SHARE && s > most) { best = m; most = s; }
    }
    return best;
  }
  function share(m) {
    var full = document.fullscreenElement || document.webkitFullscreenElement;
    if (full && (full === m || (full.contains && full.contains(m)))) return 1;
    var r = m.getBoundingClientRect();
    var W = window.innerWidth || 1, Hh = window.innerHeight || 1;
    var x = Math.max(0, Math.min(r.right, W) - Math.max(r.left, 0));
    var y = Math.max(0, Math.min(r.bottom, Hh) - Math.max(r.top, 0));
    return x * y / (W * Hh);
  }

  // The part of the small picture that is film, without black bars. A bar
  // is on both sides at once (top and bottom, or left and right), about the
  // same size, and the smallest seen lately: a dark sky is not a bar.
  function content(px, w, h, at) {
    var dark = function (x0, y0, x1, y1) {
      for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) {
        var j = (y * w + x) * 4;
        if (px[j] > BAR_DARK || px[j + 1] > BAR_DARK || px[j + 2] > BAR_DARK) return false;
      }
      return true;
    };
    var most = function (n) { return Math.floor(n * BAR_MOST); };
    var t = 0, b = 0, l = 0, r = 0;
    while (t < most(h) && dark(0, t, w, t + 1)) t++;
    while (b < most(h) && dark(0, h - 1 - b, w, h - b)) b++;
    while (l < most(w) && dark(l, 0, l + 1, h)) l++;
    while (r < most(w) && dark(w - 1 - r, 0, w - r, h)) r++;
    var pair = function (a, z) { return a >= 2 && z >= 2 && Math.abs(a - z) <= 2; };
    var seen = {at: at, t: pair(t, b) ? t : 0, b: pair(t, b) ? b : 0, l: pair(l, r) ? l : 0, r: pair(l, r) ? r : 0, w: w};
    S.bars = S.bars.filter(function (x) { return at - x.at <= BAR_HOLD_MS && x.w === w; });
    S.bars.push(seen);
    var least = function (k) { return Math.min.apply(null, S.bars.map(function (x) { return x[k]; })); };
    return {x0: least('l'), y0: least('t'), x1: w - least('r'), y1: h - least('b')};
  }

  // How far along its edge each piece reads: half the way to the next piece
  // on the same edge, so the pieces share the edge between them.
  function alongEach(points) {
    var sides = points.map(side);
    return points.map(function (p, i) {
      var a = along(p, sides[i]), gap = Infinity;
      points.forEach(function (q, k) {
        if (k !== i && sides[k] === sides[i]) gap = Math.min(gap, Math.abs(along(q, sides[k]) - a));
      });
      return Math.max(0.03, Math.min(SPAN_MOST, isFinite(gap) ? gap / 2 : SPAN_MOST));
    });
  }
  function side(p) {
    var x = p[0], y = p[1];
    if (x >= 1) return 'right';
    if (x <= 0) return 'left';
    if (y <= 0) return 'top';
    if (y >= 1) return 'bottom';
    var d = [[x, 'left'], [1 - x, 'right'], [y, 'top'], [1 - y, 'bottom']].sort(function (a, z) { return a[0] - z[0]; });
    return d[0][1];
  }
  function along(p, s) {
    var x = Math.max(0, Math.min(1, p[0])), y = Math.max(0, Math.min(1, p[1]));
    return s === 'top' || s === 'bottom' ? x : y;
  }

  // The average colour of the film near one piece of the strip.
  function mean(px, w, box, p, span) {
    var s = side(p), a = along(p, s);
    var cw = box.x1 - box.x0, ch = box.y1 - box.y0;
    if (cw < 2 || ch < 2) return [0, 0, 0];
    var deep = DEPTH * ch;             // in pixels, the same both ways
    var u0, u1, v0, v1;                // the area, in pixels of the small picture
    if (s === 'top' || s === 'bottom') {
      u0 = box.x0 + (a - span) * cw; u1 = box.x0 + (a + span) * cw;
      v0 = s === 'top' ? box.y0 : box.y1 - deep; v1 = s === 'top' ? box.y0 + deep : box.y1;
    } else {
      v0 = box.y0 + (a - span) * ch; v1 = box.y0 + (a + span) * ch;
      u0 = s === 'left' ? box.x0 : box.x1 - deep; u1 = s === 'left' ? box.x0 + deep : box.x1;
    }
    var x0 = Math.max(box.x0, Math.floor(u0)), x1 = Math.min(box.x1, Math.max(x0 + 1, Math.ceil(u1)));
    var y0 = Math.max(box.y0, Math.floor(v0)), y1 = Math.min(box.y1, Math.max(y0 + 1, Math.ceil(v1)));
    var c = [0, 0, 0], n = 0;
    for (var y = y0; y < y1; y++) for (var x = x0; x < x1; x++) {
      var j = (y * w + x) * 4;
      c[0] += px[j]; c[1] += px[j + 1]; c[2] += px[j + 2]; n++;
    }
    return n ? [c[0] / n, c[1] / n, c[2] / n] : [0, 0, 0];
  }

  // The same brightness, a little more colour.
  function stronger(c) {
    var hi = Math.max(c[0], c[1], c[2]), lo = Math.min(c[0], c[1], c[2]);
    if (hi <= 0 || hi === lo) return c;
    var s = Math.min(1, (hi - lo) / hi * MORE_COLOUR), lo2 = hi * (1 - s);
    return c.map(function (v) { return lo2 + (v - lo) / (hi - lo) * (hi - lo2); });
  }
  function byte(v) {
    var n = Math.max(0, Math.min(255, Math.round(v)));
    return (n < 16 ? '0' : '') + n.toString(16);
  }
})
