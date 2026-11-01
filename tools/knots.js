/*
  Soft knots (99-soft-knots): three of the same soft knot in the colours of
  the Eternal Bloom reel. Chris, 2026-10-26, with a picture of a pale blue
  clay knot: "lets make another theme like this with another chiller
  gradient in the background that works the living room p3 lights", then
  "three of these exact knots, one in frame two that look too big for the
  frame", and "they are all the same size". On 2026-10-27: "make this the
  same color and exact style of the rose ... i like this style and want to
  make variations of the flower like this knot". On 2026-10-30, after Puff
  flower became the reel recreated: "I want the same exact type of
  animation. You gotta transform that one to this one."

  The knots are real 3D models (a mesh), not a shader that searches every
  pixel for the shape the way Puff flower does. The living room PC drew Puff
  flower at only 1195x672; a mesh costs it little, so the knots stay sharp
  at the screen's own pixels.

  The knot is an overhand knot: a trefoil cut open at one lobe, its two ends
  drawn out. One end is rounded and the other is cut open, so you see that
  the tube is hollow, as in his picture.

  The colour is the flower's rule (REEL, from tools/puff_flower.js): each
  point is a place on a loop of ten colours. The place is a colour place
  that slides over time, plus a little along the tube, plus a little
  across it (ACROSS): a knot is a tube, so it takes the reel's stem's rule,
  not the petals'. Each tube changes colour only softly toward its edges,
  and its colour flows along it: painted like the reel, yet still round
  (Chris, 2026-10-30: "they look too 3d ... it is not shiny or reflective
  of light in appearance", then "add a tad more definition"). No light, no
  shine, no shadow. The pale colours are dimmed most (DIM) so on the night
  ground they do not look lit, and the knots carry the reel's fine grain.
  The colour place slides as the reel's petals do, in surges and
  pauses, and the surge runs along the tube from the rounded end to the
  open one. Where the tube passes over itself, the front part melts into
  the part behind over SOFT pixels in from its edge, as the flower's petals
  do; against the ground its edge stays sharp.

  tools/glow_themes.py writes this file into the theme's page.
  Knots.start(clock) draws them in a canvas of their own over the theme's
  ground. clock(t) turns the frame's time into seconds of the hour, the
  clock the lamps keep. Every motion's period divides an hour, so the hour
  starting again is not seen.
*/
(function () {
  const TAU = Math.PI * 2;
  const KNOT = {
    gap: .9,        // half the lobe cut away to open the knot, in the trefoil's turn
    push: .3,       // how far the two ends are drawn out, down and apart
    lobe: .12,      // one lobe a little bigger than the others, as in his knot
    deep: 2,        // how deep the knot is, front to back
    tube: .66,      // the tube's radius (the closest two strands pass is 1.44)
    wall: .74,      // the hollow end's inside, as a share of the tube's radius
    hollow: 1.3,    // how far into the tube the hollow end can be seen
  };
  const ALONG = 560, AROUND = 72, CAP = 14, LIP = 8, INSIDE = 22;
  // How the knots change shape. Chris, 2026-10-27: "have the knots kind of
  // morph shape a little more ... bulging or twisting". Bulges travel down
  // each tube from the rounded end; the tube's round is a little oval, and
  // the oval turns along the tube and over time, so the tube looks twisted
  // like a soft rope; and the whole knot wrings a little, its top turning
  // one way while its bottom turns the other. A tube grows only as far as
  // the room beside it allows, so two strands never pass through each
  // other. Seconds per round; every one divides an hour.
  const MORPH = {
    bulge: .16, bulges: 2, bulgeEvery: 15,   // a share of the radius; along one knot; seconds
    oval: .1, turns: 2, ovalEvery: 24,       // a share of the radius; along one knot; seconds
    wring: .04, wringEvery: 40,              // radians per unit of height; seconds
  };
  const GROW = (1 + MORPH.bulge) * (1 + MORPH.oval) - 1;
  const CAM = 8;     // the camera's distance; the screen is 2 high where the knots stand
  // A knot's farthest point from its middle, in screen half heights, opened
  // as far as it goes. .8 before the knots opened and turned right round;
  // .72 keeps the three apart through the hour.
  const FIT = .72;

  // The reel's colour, as fitted to Chris's recording for Puff flower
  // (tools/puff_flower.js, its D, 2026-10-30). col: the ten colours (screen
  // values) and pos: where each starts on the loop; smooth: the ease from
  // one to the next; gam: how fast the bands crowd toward an edge. place:
  // the petals' colour place (their average) in each fitted row, 15 rows a
  // second of the reel; it falls 5 whole loops each time round.
  // flip: how far the petals have turned (their average, in radians) in
  // each row; a half turn opens, shuts and opens a petal, and a round holds
  // two whole turns.
  const REEL = {
    col: [[.2216, .3443, .9482], [.5941, .6868, .88], [.7138, .7027, .546], [.2469, .5447, .1021], [.8437, .6222, .6364],
      [.9972, .4425, .5642], [.8839, .1004, .218], [.3363, .1189, .2152], [.1101, .1241, .2075], [.1537, .2426, .6416]],
    pos: [0, .0592, .1376, .2736, .4262, .5077, .587, .6751, .7711, .8853],
    smooth: .7989, gam: 1.4557, rows: 15, drop: 5,
    place: [
      .818, .764, .703, .638, .573, .505, .434, .365, .3, .237, .176, .117, .061, .007, -.045, -.097, -.148,
      -.199, -.248, -.292, -.333, -.37, -.403, -.429, -.449, -.464, -.475, -.482, -.485, -.486, -.488, -.492,
      -.495, -.502, -.515, -.534, -.558, -.586, -.62, -.658, -.701, -.748, -.798, -.852, -.911, -.976, -1.051,
      -1.133, -1.219, -1.304, -1.395, -1.488, -1.573, -1.644, -1.704, -1.754, -1.794, -1.82, -1.833, -1.837,
      -1.838, -1.835, -1.828, -1.818, -1.811, -1.804, -1.797, -1.794, -1.797, -1.804, -1.815, -1.836, -1.868,
      -1.909, -1.958, -2.017, -2.088, -2.169, -2.255, -2.341, -2.43, -2.521, -2.608, -2.686, -2.757, -2.822,
      -2.879, -2.929, -2.97, -3.005, -3.035, -3.059, -3.078, -3.093, -3.105, -3.113, -3.118, -3.121, -3.121,
      -3.109, -3.1, -3.113, -3.152, -3.193, -3.235, -3.278, -3.322, -3.366, -3.412, -3.457, -3.504, -3.55,
      -3.598, -3.645, -3.693, -3.742, -3.79, -3.839, -3.888, -3.937, -3.986, -4.035, -4.084, -4.133],
    flip: [
      .384, .553, .885, 1.244, 1.498, 1.664, 1.789, 1.888, 1.974, 2.029, 2.069, 2.115, 2.178, 2.245, 2.32,
      2.406, 2.506, 2.619, 2.735, 2.849, 2.958, 3.068, 3.185, 3.315, 3.452, 3.6, 3.765, 3.957, 4.179, 4.404,
      4.603, 4.772, 4.922, 5.054, 5.165, 5.246, 5.307, 5.367, 5.439, 5.511, 5.589, 5.686, 5.807, 5.946, 6.106,
      6.292, 6.519, 6.778, 7.039, 7.273, 7.495, 7.704, 7.884, 8.022, 8.116, 8.183, 8.242, 8.301, 8.349, 8.394,
      8.447, 8.51, 8.579, 8.653, 8.729, 8.806, 8.887, 8.975, 9.073, 9.175, 9.288, 9.421, 9.585, 9.777, 9.982,
      10.185, 10.395, 10.613, 10.814, 10.977, 11.1, 11.195, 11.272, 11.337, 11.38, 11.412, 11.447, 11.493,
      11.542, 11.597, 11.66, 11.734, 11.815, 11.906, 12.009, 12.126, 12.254, 12.385, 12.52, 12.683, 12.834,
      12.927, 12.948, 12.959, 12.964, 12.965, 12.962, 12.954, 12.945, 12.932, 12.919, 12.904, 12.89, 12.876,
      12.863, 12.852, 12.844, 12.839, 12.838, 12.841, 12.85, 12.864, 12.886, 12.914],
  };
  // The knots play at PACE of the reel's pace (Chris, 2026-10-30: "slow down
  // the knots, study the cadence of the original reel, mirror that"). At .7
  // a knot moves every 3.2 s, as the flower on the TV does (it plays at .8,
  // and its own moves come further apart than the knots' colour and shape
  // together). The knots keep the hour's clock, so their round is the nearest
  // that divides an hour: 3600 / 305, 11.80 s.
  const PACE = .7;
  const LOOP = 3600 / Math.round(3600 / (REEL.place.length / REEL.rows / PACE));
  // The surge reaches the open end WAVE seconds after the rounded end, so it
  // runs along the tube; the reel's petals take their turn about as fast,
  // over a ring of about as many petal widths as a knot has tube widths (21).
  // ALONG: the stem's colour along a tube, .105 of the loop over its 12 tube
  // widths, so about .19 over a knot.
  const WAVE = 1.2, ALONG_LOOP = .19, STEPS = 16;
  // ACROSS: how much of the loop lies between a tube's middle and its edge.
  // A petal's is .226 and swells; the flower fit gives the stem .035, which
  // on the knots measured a little flatter than the stem in Chris's
  // recording. Measured straight across tubes, from the centre line to near
  // the edge, .075 changes as much as the reel's stem: a soft fall toward
  // the edges and no bright line at the rim (that comes back by .1).
  const ACROSS = .075;
  // The knot opens and shuts in time with the flower. Chris, 2026-10-30:
  // "The shape of the knots needs to move." Opened, the knot's centre line
  // stands LOOSE farther out from its middle, so its loops are that much
  // bigger; shut, it pulls back in tight. The tube keeps its thickness. The
  // reel's petals rest in the bud (a turn of BUD past flat) and surge a half
  // turn between rests, so the knot opens over one surge and shuts over the
  // next, twice a round, and rests when the petals rest (see open()). The
  // change runs along the tube, WAVE seconds from the rounded end to the
  // open one. (Before 10-30 it opened and shut once a surge, with a quarter
  // second snap open: twice the flower's moves, and jolty.)
  const LOOSE = .3, BUD = 2.1;
  // The colour pours POUR of the reel's way each surge: 3 whole loops a
  // round, not 5, so it keeps the reel's surges and rests but moves slower.
  const POUR = .6;
  // Where one part lies over another, the front part melts into the one
  // behind over SOFT pixels in from its edge, on a picture 1842 tall, as on
  // the flower (Chris, 2026-10-30: "make the merge not as obvious").
  const SOFT = 24;
  // The reel's flower is darker than its pale ground; on the night ground
  // the same colours are ten times lighter than the ground, and the pale
  // ones (cream, pale blue, pink) read as light shining on the knot. Chris,
  // 2026-10-30: "they look too bright ... like they have too much light on
  // them". So each colour keeps 1 / (1 + DIM times its light) of its light:
  // the pale ones about 40%, the strong ones about 60%, the dark ones 85%,
  // so the darks still show. The lightest tenth of a knot falls from 70 to
  // 48 of 100, its middle from 55 to 42. Only the light falls, not the
  // colour (dim(), in OKLab, a space where lightness and colour are apart):
  // dimmed plainly, a pale colour turns grey, and greys on a tube read as
  // shine. Grey parts: 28% of a knot dimmed plainly, 13% now, as the reel.
  const DIM = 3.5;
  // The reel's flower carries a fine grain and its ground none. The night
  // ground here has the Bloom module's grain, so the knots wear the same:
  // one speck a pixel of a 1080 screen, up to GRAIN either way, a new
  // pattern every frame.
  const GRAIN = .07 * .29 / 2;

  // Where each knot stands and how it turns. Screen units: the screen is 2
  // high and 3.56 wide, the middle at 0. The middle knot fits; the left one
  // runs a little off the left edge, low, and the right one a little off the
  // right edge, high, so the clock at the bottom right stays clear. Chris,
  // 2026-10-27: "put more of the other knots in view". Opening, turning and
  // bulging, they come no closer than .06 (3% of the screen's height) over
  // the hour. late: how far
  // behind the first knot each one plays the reel, as a share of its round,
  // so the three surge in turn and never wear the same colours at once.
  const KNOTS = [
    {x: -1.42, y: -.5, spin: 1.2, way: 1, tilt: .62, turn: .28, ph: 0, late: 0},
    {x: .02, y: -.04, spin: 3.4, way: -1, tilt: .55, turn: -.22, ph: 2.1, late: 1 / 3},
    {x: 1.45, y: .52, spin: 5.3, way: 1, tilt: .68, turn: .3, ph: 4.2, late: 2 / 3},
  ];
  // Seconds per round of each motion; every one divides an hour. Each knot
  // turns right round once every TURN seconds, so it shows all its sides,
  // and tips TUMBLE radians toward you and away every TILT seconds; the
  // three are a third of a turn apart (ph). Slow enough that a knot nearly
  // rests between its moves, as the flower does (were 40 s and 30 s, which
  // kept it moving at half its top speed all the time).
  const SPIN = 900, TILT = 60, TURN = 120, DRIFT_X = 450, DRIFT_Y = 360;
  const TUMBLE = .35;

  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const unit = a => mul(a, 1 / Math.hypot(a[0], a[1], a[2]));

  // The centre line: a trefoil cut open at its bottom lobe. Near the cut the
  // two ends are drawn down and apart, so they hang free of each other.
  function line(n) {
    const T = u => [Math.sin(u) + 2 * Math.sin(2 * u), Math.cos(u) - 2 * Math.cos(2 * u), -KNOT.deep * Math.sin(3 * u)];
    const u0 = Math.PI + KNOT.gap, u1 = 3 * Math.PI - KNOT.gap, out = [];
    for (let i = 0; i <= n; i++) {
      const p = T(u0 + (u1 - u0) * i / n);
      const e = Math.min(i, n - i) / n, w = Math.max(0, 1 - e / .16) ** 2;
      p[1] -= KNOT.push * w;
      p[0] -= Math.sign(i - n / 2) * .5 * w;
      const k = 1 + KNOT.lobe * Math.cos(Math.atan2(p[1], p[0]) - 2.6);
      p[0] *= k; p[1] *= k;
      out.push(p);
    }
    return out;
  }

  // The same line at even steps along its length.
  function even(raw, n) {
    const s = [0];
    for (let i = 1; i < raw.length; i++) s.push(s[i - 1] + Math.hypot(...sub(raw[i], raw[i - 1])));
    const L = s[s.length - 1], out = [];
    for (let k = 0, j = 0; k < n; k++) {
      const want = L * k / (n - 1);
      while (j < raw.length - 2 && s[j + 1] < want) j++;
      const f = (want - s[j]) / (s[j + 1] - s[j] || 1);
      out.push(add(raw[j], mul(sub(raw[j + 1], raw[j]), f)));
    }
    return {pts: out, step: L / (n - 1)};
  }

  // A frame at each point that turns as little as it can along the line, so
  // the tube never twists (the double reflection method).
  function frames(pts) {
    const n = pts.length, T = [];
    for (let i = 0; i < n; i++) T.push(unit(sub(pts[Math.min(n - 1, i + 1)], pts[Math.max(0, i - 1)])));
    let r = unit(cross(T[0], Math.abs(T[0][1]) < .9 ? [0, 1, 0] : [1, 0, 0]));
    const R = [r];
    for (let i = 0; i < n - 1; i++) {
      const v1 = sub(pts[i + 1], pts[i]), c1 = dot(v1, v1);
      const rL = sub(r, mul(v1, 2 / c1 * dot(v1, r))), tL = sub(T[i], mul(v1, 2 / c1 * dot(v1, T[i])));
      const v2 = sub(T[i + 1], tL), c2 = dot(v2, v2);
      r = c2 > 1e-12 ? sub(rL, mul(v2, 2 / c2 * dot(v2, rL))) : rL;
      R.push(r);
    }
    return {T, R, S: R.map((r, i) => cross(T[i], r))};
  }

  // The mesh: rings of points round the line, joined into triangles.
  function build() {
    const {pts, step} = even(line(4000), ALONG);
    // Stand the knot on its middle.
    const lo = [0, 1, 2].map(k => Math.min(...pts.map(p => p[k]))), hi = [0, 1, 2].map(k => Math.max(...pts.map(p => p[k])));
    const mid = lo.map((v, k) => (v + hi[k]) / 2);
    for (const p of pts) { p[0] -= mid[0]; p[1] -= mid[1]; p[2] -= mid[2]; }
    const {T, R, S} = frames(pts);
    const Rt = KNOT.tube, Rin = Rt * KNOT.wall, last = pts.length - 1;
    const pos = [], nrm = [], dark = [], ends = [], idx = [];
    const along = [], mid3 = [], tan = [], wave = [], free = [], L = last * step;
    // How much each part of the tube may grow before it meets another
    // strand: half the gap to the nearest strand that is not its own
    // neighbour, as a share of the radius, smoothed along the tube. The
    // nearest is the nearest the knot ever brings it as it opens and shuts
    // (96 moments of a round). A ring never grows past its own share of
    // that gap, so two strands that grow toward each other still miss.
    const near = pts.map(() => 1e9), apart = Math.ceil(3 * Rt / step);
    for (let k = 0; k < 96; k++) {
      const q = pts.map((p, i) => mul(p, 1 + LOOSE * reel(k * LOOP / 96 - WAVE * i / last)[1]));
      for (let i = 0; i <= last; i++) for (let j = i + apart + 1; j <= last; j++) {
        const dx = q[i][0] - q[j][0], dy = q[i][1] - q[j][1], dz = q[i][2] - q[j][2], d = Math.sqrt(dx * dx + dy * dy + dz * dz);
        if (d < near[i]) near[i] = d;
        if (d < near[j]) near[j] = d;
      }
    }
    const room = near.map((_, i) => {
      let sum = 0, n = 0;
      for (let j = Math.max(0, i - 6); j <= Math.min(last, i + 6); j++) { sum += Math.min(near[j], near[i] + .05); n++; }
      return Math.max(0, Math.min(1, .9 * (sum / n / (2 * Rt) - 1) / GROW, .75 * (near[i] / (2 * Rt) - 1) / GROW));
    });
    let prev = -1;
    // A ring: a centre, the frame there, a radius, and its normal as so
    // much straight out from the line (nr) and so much along it (nt). s is
    // how far along the tube it stands, which picks its colour.
    // centre is the point a ring grows from as the tube bulges. shade
    // darkens the inside of the hollow end, the one place the knot is
    // darker than its colour. cut: 1 on the cut end and its inside, which
    // never melt and never count as the part behind.
    function ring(c, i, rad, nr, nt, {shade = 1, cut = 0, join = true, s = i * step, centre = pts[i]} = {}) {
      const at = pos.length / 3;
      for (let k = 0; k < AROUND; k++) {
        const a = TAU * k / AROUND, d = add(mul(R[i], Math.cos(a)), mul(S[i], Math.sin(a)));
        pos.push(...add(c, mul(d, rad)));
        nrm.push(...unit(add(mul(d, nr), mul(T[i], nt))));
        dark.push(shade);
        ends.push(cut);
        along.push(s / L);
        mid3.push(...centre); tan.push(...T[i]); free.push(room[i]);
        // Each point's part of the bulge and the oval, worked out once:
        // the shader turns them with the time and needs no sine of its own.
        const b = TAU * MORPH.bulges * s / L, o = 2 * (a - TAU * MORPH.turns * s / L);
        wave.push(Math.sin(b), Math.cos(b), Math.sin(o), Math.cos(o));
      }
      if (join && prev >= 0) for (let k = 0; k < AROUND; k++) {
        const a0 = prev + k, a1 = prev + (k + 1) % AROUND, b0 = at + k, b1 = at + (k + 1) % AROUND;
        idx.push(a0, b0, a1, a1, b0, b1);
      }
      prev = at;
    }
    // The rounded end: a half ball, from its tip to the tube.
    for (let j = CAP; j >= 1; j--) {
      const f = j / CAP * Math.PI / 2;
      ring(sub(pts[0], mul(T[0], Rt * Math.sin(f))), 0, Rt * Math.cos(f), Math.cos(f), -Math.sin(f), {s: -Rt * Math.sin(f), centre: pts[0]});
    }
    // The tube.
    for (let i = 0; i <= last; i++) ring(pts[i], i, Rt, 1, 0);
    // The cut end: a soft rounded lip from the outside to the inside.
    const m = (Rt + Rin) / 2, w = (Rt - Rin) / 2, end = pts[last];
    for (let j = 1; j <= LIP; j++) {
      const f = Math.PI * j / LIP;
      ring(add(end, mul(T[last], w * Math.sin(f))), last, m + w * Math.cos(f), Math.cos(f), Math.sin(f), {shade: 1 - .25 * j / LIP, s: L + w * Math.sin(f), centre: end, cut: 1});
    }
    // The inside of the hollow end, darker the deeper it goes, and the
    // bottom you can just see.
    const deep = Math.min(last, Math.round(KNOT.hollow / step));
    for (let j = 0; j <= INSIDE; j++) {
      const i = last - Math.round(deep * j / INSIDE), f = j / INSIDE;
      ring(pts[i], i, Rin, -1, 0, {shade: .72 * (1 - f) ** 1.6 + .06, cut: 1});
    }
    const bottom = last - deep;
    ring(pts[bottom], bottom, Rin, 0, 1, {shade: .06, join: false, cut: 1});
    ring(pts[bottom], bottom, 0, 0, 1, {shade: .05, cut: 1});

    // The farthest any point reaches, opened and grown as far as it may.
    let far = 0;
    for (let v = 0; v < pos.length; v += 3) {
      const c = mid3.slice(v, v + 3), o = sub(pos.slice(v, v + 3), c);
      far = Math.max(far, Math.hypot(...add(mul(c, 1 + LOOSE), mul(o, 1 + free[v / 3] * GROW))));
    }
    return {pos: new Float32Array(pos), nrm: new Float32Array(nrm), dark: new Float32Array(dark), cut: new Float32Array(ends),
      s: new Float32Array(along), c: new Float32Array(mid3), t: new Float32Array(tan), q: new Float32Array(wave), m: new Float32Array(free),
      idx: new Uint16Array(idx), far, length: L, line: pts, tube: Rt, room, count: idx.length};
  }

  // Rotation matrices, column by column, as WebGL reads them.
  const rx = a => { const c = Math.cos(a), s = Math.sin(a); return [1, 0, 0, 0, c, s, 0, -s, c]; };
  const ry = a => { const c = Math.cos(a), s = Math.sin(a); return [c, 0, -s, 0, 1, 0, s, 0, c]; };
  const rz = a => { const c = Math.cos(a), s = Math.sin(a); return [c, s, 0, -s, c, 0, 0, 0, 1]; };
  const mm = (A, B) => {
    const o = new Array(9);
    for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = A[r] * B[c * 3] + A[3 + r] * B[c * 3 + 1] + A[6 + r] * B[c * 3 + 2];
    return o;
  };

  const f3 = x => x.toFixed(4);
  const VERT = `attribute vec3 a_pos;attribute vec3 a_nrm;attribute float a_dark;attribute float a_cut;attribute float a_s;
attribute vec3 a_c;attribute vec3 a_t;attribute vec4 a_q;attribute float a_m;
uniform mat3 u_rot;uniform vec3 u_off;uniform float u_scale;uniform mat4 u_proj;uniform float u_len;
uniform vec4 u_q;uniform float u_wring;uniform float u_place[${STEPS + 1}];uniform float u_open[${STEPS + 1}];
varying vec3 v_n;varying vec3 v_p;varying vec3 v_c;varying vec4 v_x;
void main(){
// A bulge travelling down the tube, and an oval round that turns along it:
// the sine and cosine of (place - time), from the point's own (a_q) and the
// frame's (u_q).
float sb=a_q.x*u_q.y-a_q.y*u_q.x,cb=a_q.y*u_q.y+a_q.x*u_q.x;
float so=a_q.z*u_q.w-a_q.w*u_q.z,co=a_q.w*u_q.w+a_q.z*u_q.z;
float g=1.+${f3(MORPH.bulge)}*sb,dg=${f3(MORPH.bulge * TAU * MORPH.bulges)}*cb;
float h=1.+${f3(MORPH.oval)}*co,dhth=${f3(-2 * MORPH.oval)}*so,dhs=${f3(2 * MORPH.oval * TAU * MORPH.turns)}*so;
float k=1.+a_m*(g*h-1.);
// Where this point stands along the tube, in the steps of the wave: the
// reel's moment here is as long ago as the point stands from the rounded end.
float f=clamp(a_s,0.,1.)*${STEPS.toFixed(1)};int i=int(min(floor(f),${(STEPS - 1).toFixed(1)}));float u=f-float(i);
// The knot opens and shuts: its centre line stands farther from the middle.
vec3 c=a_c*(1.+${f3(LOOSE)}*mix(u_open[i],u_open[i+1],u));
// Only the round grows oval; along the tube (the rounded end's tip) a point
// moves with the bulge alone, so the tip stays one point.
vec3 o=a_pos-a_c,n=a_nrm;float ax=dot(o,a_t),rb=length(o);
vec3 p=c+(o-a_t*ax)*k+a_t*ax*(1.+a_m*(g-1.));
// The surface leans where the radius changes, so the colour bands follow it.
if(rb>1e-4){vec3 d=o/rb;
vec3 lean=-(rb*a_m*(dg*h+g*dhs)/u_len)*a_t-(a_m*g*dhth/k)*cross(a_t,d);
n=normalize(n+(dot(n,d)<0.?-1.:1.)*lean);}
// The whole knot wrings: each height turns by its own small angle. The
// centre line turns with its ring.
float w=u_wring*p.y,cw=1.-.5*w*w;
p.xz=vec2(cw*p.x+w*p.z,-w*p.x+cw*p.z);n.xz=vec2(cw*n.x+w*n.z,-w*n.x+cw*n.z);
c.xz=vec2(cw*c.x+w*c.z,-w*c.x+cw*c.z);
vec3 q=u_rot*(p*u_scale)+u_off;v_p=q;v_n=u_rot*n;v_c=u_rot*(c*u_scale)+u_off;
// The colour place here; the span is the stem's, the same everywhere.
v_x=vec4(mix(u_place[i],u_place[i+1],u)+${f3(ALONG_LOOP)}*a_s,${f3(ACROSS)},a_dark,a_cut);
gl_Position=u_proj*vec4(q-vec3(0.,0.,${CAM.toFixed(1)}),1.);}`;

  // The reel's colour rule, per pixel. u_col: the ten colours in linear
  // light, each with its place on the loop. u_look: the falloff power, the
  // ease, the melt in pixels, and the pixels a unit spans at the camera's
  // distance. u_pass says what this drawing is for: 0 the nearest surface's
  // depth, into u_near; 1 the surface behind it, its colour and how fully
  // it counts, into u_back; 2 the screen, each part melted into the one
  // behind it; 3 the screen with no melt.
  const FRAG = `precision highp float;
uniform vec4 u_col[10];uniform vec4 u_look;uniform vec2 u_res;uniform float u_pass;
uniform sampler2D u_back;uniform sampler2D u_near;uniform float u_seed;
varying vec3 v_n;varying vec3 v_p;varying vec3 v_c;varying vec4 v_x;
const vec3 EYE=vec3(0.,0.,${CAM.toFixed(1)});
// A place on the loop of ten colours, in linear light.
vec3 loopc(float x){x=fract(x);
vec4 a=u_col[9];a.w-=1.;vec4 b=u_col[0];
for(int j=0;j<10;j++){vec4 p=u_col[j];if(p.w<=x){a=p;b=j<9?u_col[j+1]:vec4(u_col[0].xyz,1.);}}
float w=clamp((x-a.w)/max(b.w-a.w,1e-5),0.,1.);w+=u_look.y*(w*w*(3.-2.*w)-w);
return mix(a.xyz,b.xyz,w);}
vec3 srgb(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
// The colour c with its lightness times q and its colour kept: OKLab's
// lightness moves each of its three cube-rooted cone responses alike.
vec3 dim(vec3 c,float q){vec3 m=pow(max(vec3(dot(c,vec3(.4122214708,.5363325363,.0514459929)),dot(c,vec3(.2119034982,.6806995451,.1073969566)),dot(c,vec3(.0883024619,.2817188376,.6299787005))),0.),vec3(1./3.));
m+=(q-1.)*dot(m,vec3(.2104542553,.7936177850,-.0040720468));m=m*m*m;
return vec3(dot(m,vec3(4.0767416621,-3.3077115913,.2309699292)),dot(m,vec3(-1.2684380046,2.6097574011,-.3413193965)),dot(m,vec3(-.0041960863,-.7034186147,1.7076147010)));}
float speck(){return fract(sin(dot(floor(gl_FragCoord.xy*1080./u_res.y)+u_seed,vec2(127.1,311.7)))*43758.5453)-.5;}
// 0 where the surface faces the camera squarely, 1 at its edge.
float ring(float c){return pow(max(acos(clamp(c,0.,.9999))/1.5707963,1e-6),u_look.x);}
// A depth kept in a colour, and read back. Nothing there reads as over 1.
// The depth is the distance from the camera, as a share of the lens's
// reach from 3 in front of the knots to 3 behind them.
vec4 pack(float z){vec4 e=fract(z*vec4(1.,255.,65025.,16581375.));return e-e.yzww*vec4(1./255.,1./255.,1./255.,0.);}
float unpack(vec4 e){return dot(e,vec4(1.,1./255.,1./65025.,1./16581375.));}
void main(){
vec2 uv=gl_FragCoord.xy/u_res;float z=(EYE.z-v_p.z-3.)/6.;
if(u_pass<.5){gl_FragColor=pack(z);return;}
vec3 n=normalize(v_n),rd=normalize(v_p-EYE);float c=dot(n,-rd);
float near=u_pass<2.5?unpack(texture2D(u_near,uv)):2.;
// The surface behind is the nearest one past the nearest; the far side of a
// tube and the hollow end never count. On the screen, a point in front of
// the nearest surface is a part's edge reaching into a pixel whose middle
// lies on the part behind: that part shows there, already melted.
if(u_pass<1.5){if(c<=0.||v_x.w>.5||z<=near+1e-4)discard;}
else if(near<1.&&z<near-1e-4)discard;
vec3 col=loopc(v_x.x+v_x.y*ring(c))*v_x.z;
col=srgb(dim(col,pow(1.+${f3(DIM)}*dot(col,vec3(.2126,.7152,.0722)),-1./3.)));
// How far in from its own edge this point is, in pixels. The tube is round
// across, so a point turned from the camera by a is r(1 - sin a) in from
// the edge, r the tube's radius there; this holds where the tube bends
// toward the camera too. A part counts fully a melt's width in from its
// edge.
float s=1.;
if(v_x.w<.5){float e=length(v_p-v_c)*(1.-sqrt(max(1.-c*c,0.)));
s=.01+.99*smoothstep(0.,u_look.z,e*u_look.w/(EYE.z-v_p.z));}
if(u_pass<1.5){gl_FragColor=vec4(col,s);return;}
// Near its edge a part gives way to the one behind, as on the flower.
if(u_pass<2.5){vec4 B=texture2D(u_back,uv);float w2=B.a*(1.-s);
col=(col*s+B.rgb*w2)/max(s+w2,1e-4);}
gl_FragColor=vec4(col+${f3(2. * GRAIN)}*speck(),1.);}`;

  // The reel's colour place s seconds into the hour, and how open
  // its flower is, with the flower's straight steps between its fitted rows.
  // Each round the place falls REEL.drop whole loops and the petals turn
  // twice right round, so the rounds join with no jump.
  function reel(s) {
    const N = REEL.place.length, k = Math.floor(s / LOOP), f = (s - k * LOOP) / LOOP * N;
    // (At the very start of a round, rounding can put f a hair under 0.)
    const i = Math.max(0, Math.min(Math.floor(f), N - 1)), u = Math.max(0, f - i), j = i + 1 < N ? i + 1 : 0;
    const p1 = j ? REEL.place[j] : REEL.place[0] - REEL.drop, f1 = j ? REEL.flip[j] : REEL.flip[0] + 2 * TAU;
    return [POUR * (REEL.place[i] + (p1 - REEL.place[i]) * u - REEL.drop * k),
      open(REEL.flip[i] + (f1 - REEL.flip[i]) * u)];
  }
  // How open the knot is at a petal turn. The reel's petals rest in the bud
  // (BUD past flat) and surge a half turn between rests, so the knot shuts
  // over one surge and opens over the next: 0 at one bud, 1 at the next,
  // eased both ways. It moves when the flower moves and rests when it rests.
  function open(turn) {
    return .5 - .5 * Math.cos(turn - BUD);
  }

  // Where a knot stands and how it is turned at s seconds into the hour.
  function pose(q, s) {
    const rot = mm(ry(q.turn + q.way * TAU * s / TURN + q.ph),
      mm(rx(q.tilt + TUMBLE * Math.sin(TAU * s / TILT + q.ph)), rz(q.spin + q.way * TAU * s / SPIN)));
    return {rot, off: [q.x + .035 * Math.sin(TAU * s / DRIFT_X + q.ph), q.y + .03 * Math.sin(TAU * s / DRIFT_Y + q.ph * 1.7), 0]};
  }

  function start(clock) {
    const F = window.Frame;
    const k = document.createElement('canvas');
    k.className = 'knots';
    F.scene.append(k);
    const still = new URLSearchParams(location.search).has('still');
    const g = k.getContext('webgl', {antialias: true, alpha: true, premultipliedAlpha: true, depth: true, preserveDrawingBuffer: still});
    if (!g) throw new Error('WebGL is not available');
    const compile = (type, src) => {
      const s = g.createShader(type);
      g.shaderSource(s, src);
      g.compileShader(s);
      if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error('Knots shader: ' + g.getShaderInfoLog(s));
      return s;
    };
    const prog = g.createProgram();
    g.attachShader(prog, compile(g.VERTEX_SHADER, VERT));
    g.attachShader(prog, compile(g.FRAGMENT_SHADER, FRAG));
    g.linkProgram(prog);
    if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error('Knots link: ' + g.getProgramInfoLog(prog));
    g.useProgram(prog);
    const mesh = build();
    const attr = (name, data, size) => {
      const b = g.createBuffer();
      g.bindBuffer(g.ARRAY_BUFFER, b);
      g.bufferData(g.ARRAY_BUFFER, data, g.STATIC_DRAW);
      const loc = g.getAttribLocation(prog, name);
      g.enableVertexAttribArray(loc);
      g.vertexAttribPointer(loc, size, g.FLOAT, false, 0, 0);
    };
    attr('a_pos', mesh.pos, 3);
    attr('a_nrm', mesh.nrm, 3);
    attr('a_dark', mesh.dark, 1);
    attr('a_cut', mesh.cut, 1);
    attr('a_s', mesh.s, 1);
    attr('a_c', mesh.c, 3);
    attr('a_t', mesh.t, 3);
    attr('a_q', mesh.q, 4);
    attr('a_m', mesh.m, 1);
    const ib = g.createBuffer();
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, ib);
    g.bufferData(g.ELEMENT_ARRAY_BUFFER, mesh.idx, g.STATIC_DRAW);
    const U = name => g.getUniformLocation(prog, name);
    const uRot = U('u_rot'), uOff = U('u_off'), uScale = U('u_scale'), uProj = U('u_proj'), uR = U('u_res'), uLen = U('u_len'), uQ = U('u_q'), uWring = U('u_wring');
    const uPlace = U('u_place'), uOpen = U('u_open'), uSeed = U('u_seed'), uLook = U('u_look'), uPass = U('u_pass');
    // The ten colours, once: linear light, and where each starts on the loop.
    const lin = c => c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4);
    g.uniform4fv(U('u_col'), REEL.col.flatMap((c, j) => [lin(c[0]), lin(c[1]), lin(c[2]), REEL.pos[j]]));
    g.uniform1i(U('u_back'), 0);
    g.uniform1i(U('u_near'), 1);
    const scale = FIT / mesh.far;
    g.enable(g.DEPTH_TEST);
    g.depthFunc(g.LESS);

    // Two pictures for the melt, each the knots drawn once more: the depth
    // of the nearest surface at each pixel, then the colour of the surface
    // behind it. Where the graphics cannot make them, the knots are drawn
    // without the melt.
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
    // One picture's drawing: where it goes, what it starts as, and which
    // pictures it reads (unit 0 the surface behind, unit 1 the depth).
    function into(fb, clear, back, near) {
      g.bindFramebuffer(g.FRAMEBUFFER, fb);
      g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, back);
      g.activeTexture(g.TEXTURE1); g.bindTexture(g.TEXTURE_2D, near);
      g.viewport(0, 0, melt.w || k.width, melt.h || k.height);
      g.clearColor(...clear);
      g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
    }

    // The screen's own pixels. A TV whose graphics fall below about 23
    // frames a second gets the knots a fifth smaller, again if need be, and
    // never under half: a safety net, since a mesh this size is light work.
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
      if (k.width !== w || k.height !== h) { k.width = w; k.height = h; document.documentElement.dataset.knots = w + 'x' + h; }
    }
    // Each knot's pose and its colour places through the wave, once a frame.
    const each = KNOTS.map(() => ({place: new Float32Array(STEPS + 1), open: new Float32Array(STEPS + 1), rot: null, off: null}));
    function knots(pass) {
      g.uniform1f(uPass, pass);
      KNOTS.forEach((q, n) => {
        const e = each[n];
        g.uniformMatrix3fv(uRot, false, e.rot);
        g.uniform3f(uOff, ...e.off);
        g.uniform1fv(uPlace, e.place);
        g.uniform1fv(uOpen, e.open);
        g.drawElements(g.TRIANGLES, mesh.count, g.UNSIGNED_SHORT, 0);
      });
    }
    function draw(t) {
      size();
      const s = clock(t), W = k.width, H = k.height;
      // A narrow lens: the screen is 2 high at the knots, CAM away.
      const f = CAM, a = W / H, near = CAM - 3, far = CAM + 3;
      g.uniformMatrix4fv(uProj, false, [f / a, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, 2 * far * near / (near - far), 0]);
      g.uniform2f(uR, W, H);
      g.uniform1f(uScale, scale);
      g.uniform1f(uLen, mesh.length);
      g.uniform4f(uLook, REEL.gam, REEL.smooth, SOFT * H / 1842, CAM * H / 2);
      g.uniform1f(uSeed, (s * 7 % 1) * 91);
      const b = TAU * s / MORPH.bulgeEvery, o = 2 * TAU * s / MORPH.ovalEvery;
      g.uniform4f(uQ, Math.sin(b), Math.cos(b), Math.sin(o), Math.cos(o));
      g.uniform1f(uWring, MORPH.wring * Math.sin(TAU * s / MORPH.wringEvery));
      KNOTS.forEach((q, n) => {
        const e = each[n], at = s + q.late * LOOP, base = Math.floor(reel(at)[0]);
        Object.assign(e, pose(q, s));
        // The rounded end plays the reel now, the open end WAVE seconds ago:
        // its colour, and how open the knot stands there.
        for (let j = 0; j <= STEPS; j++) {
          const [p, o] = reel(at - WAVE * j / STEPS);
          e.place[j] = p - base; e.open[j] = o;
        }
      });
      if (fitMelt(W, H)) {
        into(melt.fbNear, [1, 1, 1, 1], null, null);
        knots(0);
        into(melt.fbBack, [0, 0, 0, 0], null, melt.near);
        knots(1);
        into(null, [0, 0, 0, 0], melt.back, melt.near);
        knots(2);
      } else {
        into(null, [0, 0, 0, 0], null, null);
        g.viewport(0, 0, W, H);
        knots(3);
      }
    }
    F.loop(t => draw(t));
    return {mesh, draw};
  }

  // A knot's centre line s seconds into the hour, every few points, where
  // the screen shows it (screen units, the screen 2 high), with the tube's
  // radius there, grown as far as it may. The same steps as the vertex
  // shader, for the checks that no two strands ever meet.
  function spine(q, s, mesh, every = 4) {
    const {rot, off} = pose(q, s), at = s + q.late * LOOP, scale = FIT / mesh.far, last = mesh.line.length - 1;
    const w = MORPH.wring * Math.sin(TAU * s / MORPH.wringEvery), out = [];
    for (let i = 0; i <= last; i += every) {
      const c = mul(mesh.line[i], 1 + LOOSE * reel(at - WAVE * i / last)[1]);
      const a = w * c[1], cw = 1 - .5 * a * a, d = [cw * c[0] + a * c[2], c[1], -a * c[0] + cw * c[2]];
      const p = [0, 1, 2].map(k => (rot[k] * d[0] + rot[3 + k] * d[1] + rot[6 + k] * d[2]) * scale + off[k]);
      const near = CAM / (CAM - p[2]);
      out.push({x: p[0] * near, y: p[1] * near, r: mesh.tube * (1 + GROW * mesh.room[i]) * scale * near, c, i});
    }
    return out;
  }

  window.Knots = {start, build, pose, reel, spine, KNOT, KNOTS, MORPH, REEL, FIT, LOOP, LOOSE, WAVE, GROW};
})();
