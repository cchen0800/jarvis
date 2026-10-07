/*
  A tennis match that plays itself. Chris, 2026-10-07, with a picture of a
  blue court seen from straight above: "create some type of basic logic
  that can simulate random tennis game."

  This file is the match and nothing else: no drawing, no page. The theme
  (84-blue-court.html) draws what it finds here, and a test runs a
  thousand points of it without a screen.

  What is real in it:
    the court    in metres, x along its length with the net at x = 0, y
                 across it. A singles court: 23.77 long, 8.23 wide.
    the ball     flies under gravity, loses speed at each bounce, and stops
                 at the net when it is too low there.
    the players  have a top speed and take time to start. A ball one of
                 them cannot run to in time is a winner for the other.
    each shot    is a choice (rally, attack, defend, a short ball) aimed at
                 a spot. The aim is never exact: a player who had to run
                 misses by more. So a ball goes long, wide or into the net
                 by the same rule that lands the good ones.
    the serve    goes to the box across the court. A first serve is fast
                 and misses often, a second is slow and safe.
    the score    15, 30, 40, deuce, advantage; games; a tiebreak at six
                 games all; best of three sets. The players change ends
                 after each odd game. When the match is over they meet at
                 the net and leave, and two new players walk on.

  Use:
    const m = Court.Match({seed: 7});   // no seed: a new match every time
    m.step(1 / 120);                    // move the match on by that many seconds
    m.players, m.ball, m.score, m.call, m.note, m.events (take them out
    as you read them), m.stats
*/
(function (root) {
  'use strict';
  const HALF = 11.885, SING = 4.115, DBL = 5.485, SVC = 6.4, POST = 5.94, G = 9.81;
  const TOSS = .92;                         // seconds from the toss to the racket
  const netH = y => .914 + .156 * Math.min(1, Math.abs(y) / 5.03);
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const hyp = Math.hypot;

  const NAMES = ['Chen', 'Moreno', 'Lindqvist', 'Okafor', 'Tanaka', 'Dubois', 'Kowalski', 'Hale', 'Pereira', 'Rossi',
    'Ito', 'Bauer', 'Reyes', 'Silva', 'Adeyemi', 'Marlow', 'Castell', 'Varga', 'Quinn', 'Sato', 'Ferrand', 'Okoye',
    'Brandt', 'Lund', 'Mbeki', 'Arce', 'Volkov', 'Haddad', 'Park', 'Nilsen'];
  const KITS = 6;                           // how many sets of clothes the page has

  function rng(seed) {                      // the same seed plays the same match
    let a = seed >>> 0;
    return () => {
      a = a + 0x6D2B79F5 | 0;
      let t = Math.imul(a ^ a >>> 15, 1 | a);
      t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }

  // ------------------------------------------------------------ the score
  function Score(first) {
    return {games: [[0, 0]], sets: [0, 0], pts: [0, 0], tb: false, tbFirst: 0, server: first, over: false, winner: -1};
  }
  // Player i wins a point. Says what that point decided.
  function award(s, i) {
    const j = 1 - i, out = {game: false, set: false, match: false, ends: false};
    const g = s.games[s.games.length - 1];
    s.pts[i]++;
    if (s.tb) {
      const total = s.pts[0] + s.pts[1];
      if (s.pts[i] >= 7 && s.pts[i] - s.pts[j] >= 2) {
        g[i]++; out.game = out.set = true;
        s.tb = false; s.pts = [0, 0]; s.server = 1 - s.tbFirst;
      } else {
        if (total % 2 === 1) s.server = 1 - s.server;
        out.ends = total % 6 === 0;
        return out;
      }
    } else {
      if (!(s.pts[i] >= 4 && s.pts[i] - s.pts[j] >= 2)) return out;
      g[i]++; out.game = true;
      s.pts = [0, 0]; s.server = 1 - s.server;
      if (g[i] >= 6 && g[i] - g[j] >= 2) out.set = true;
      else if (g[0] === 6 && g[1] === 6) { s.tb = true; s.tbFirst = s.server; }
    }
    out.ends = (g[0] + g[1]) % 2 === 1;
    if (out.set) {
      s.sets[i]++;
      if (s.sets[i] === 2) { s.over = true; s.winner = i; out.match = true; out.ends = false; }
      else s.games.push([0, 0]);
    }
    return out;
  }
  const PT = ['Love', '15', '30', '40'];
  // The score as an umpire says it, the server's points first.
  function say(s, names) {
    const a = s.pts[s.server], b = s.pts[1 - s.server];
    if (s.tb) return a === b ? a + ' all' : a + ' – ' + b;
    if (a >= 3 && b >= 3) return a === b ? 'Deuce' : 'Advantage ' + names[a > b ? s.server : 1 - s.server];
    if (a === b) return a ? PT[a] + ' all' : 'Love all';
    return PT[a] + ' – ' + PT[b];
  }
  // One player's points as a scoreboard shows them.
  function points(s, i) {
    const a = s.pts[i], b = s.pts[1 - i];
    if (s.tb) return String(a);
    if (a >= 3 && b >= 3) return a > b ? 'AD' : '40';
    return ['0', '15', '30', '40'][Math.min(a, 3)];
  }
  // What the next point can decide.
  function stake(s) {
    let best = '';
    for (const i of [0, 1]) {
      const c = JSON.parse(JSON.stringify(s)), o = award(c, i);
      if (o.match) return 'Match point';
      if (o.set) best = 'Set point';
      else if (o.game && !best && i !== s.server) best = 'Break point';
    }
    return best;
  }

  // ------------------------------------------------------------ the match
  function Match(opt) {
    opt = opt || {};
    const R = rng(opt.seed == null ? (Date.now() ^ Math.random() * 0x7fffffff) : opt.seed);
    const rnd = (a, b) => a + (b - a) * R();
    const gauss = () => { let u = 0; for (let i = 0; i < 6; i++) u += R(); return (u - 3) / .7071; };

    const m = {
      t: 0, phase: 'enter', at: 0, players: [], score: null, call: '', note: '', events: [],
      second: false, shots: 0, box: 1, plan: null, result: null, wait: 0, matches: 0, shook: 0,
      ball: {x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, live: false, play: false, held: null, roll: false, serve: false, bounces: 0, last: 0, t0: 0, mode: ''},
      stats: {points: 0, shots: 0, aces: 0, firstIn: 0, firstTried: 0, doubles: 0, outs: 0, nets: 0, winners: 0, games: 0, sets: 0, matches: 0, longest: 0},
      HALF, SING, DBL, SVC, POST, netH,
    };
    const names = () => m.players.map(p => p.name);
    const tell = e => { m.events.push(e); if (m.events.length > 200) m.events.shift(); };
    const go = phase => { m.phase = phase; m.at = m.t; };

    function person(side, used, kits) {
      let name, kit;
      do name = NAMES[Math.floor(R() * NAMES.length)]; while (used.includes(name));
      do kit = Math.floor(R() * KITS); while (kits.includes(kit));
      used.push(name); kits.push(kit);
      const x = side * rnd(2.4, 3.4);
      return {
        name, side, kit, x, y: 14.2, vx: 0, vy: 0, face: -Math.PI / 2, ph: R() * 6, crouch: 0, swing: null,
        hand: R() < .16 ? -1 : 1,               // 1 holds the racket in the right hand
        steady: rnd(.85, 1.2), power: rnd(.93, 1.07), vmax: rnd(5, 6), acc: rnd(6.5, 8.5), aggr: rnd(.25, .75), react: rnd(.2, .32),
        tx: x, ty: 14.2, pace: 2.2, due: null, path: [], here: false,
      };
    }
    function fresh() {
      const used = [], kits = [];
      m.players = [person(-1, used, kits), person(1, used, kits)];
      m.score = Score(R() < .5 ? 0 : 1);
      m.second = false; m.call = ''; m.note = ''; m.plan = null;
      m.ball.live = false; m.ball.held = null;
      m.matches++;
      for (const p of m.players) p.path = [[p.side * 3.2, 8.4]];
      place(2.1);
      go('enter');
      tell({type: 'match'});
    }

    // Where the two stand for the next point.
    function place(pace) {
      const s = m.score, sv = m.players[s.server], rc = m.players[1 - s.server];
      const right = (s.pts[0] + s.pts[1]) % 2 === 0;      // the server's right side comes first
      const ry = -sv.side * (right ? 1 : -1);
      m.box = -ry;                                        // the box across the court
      sv.tx = sv.side * (HALF + .4); sv.ty = ry * 1.1;
      rc.tx = rc.side * (HALF + (m.second ? .1 : .7)); rc.ty = m.box * 2.9;
      for (const p of m.players) { p.pace = pace; p.due = null; p.swing = null; }
    }

    // ---------------------------------------------------------- the players
    function move(p, dt) {
      let tx = p.tx, ty = p.ty;
      if (p.path.length) {
        [tx, ty] = p.path[0];
        if (hyp(tx - p.x, ty - p.y) < .5) { p.path.shift(); if (p.path.length) [tx, ty] = p.path[0]; else { tx = p.tx; ty = p.ty; } }
      }
      const dx = tx - p.x, dy = ty - p.y, d = hyp(dx, dy);
      let v = p.pace;
      if (p.due != null) v = clamp(d / Math.max(.06, p.due - m.t) * 1.15, d > .15 ? 1.2 : 0, p.vmax);
      if (p.path.length < 2) v = Math.min(v, Math.sqrt(2 * 6 * d));          // slow down to stop
      const wx = d > 1e-3 ? dx / d * v : 0, wy = d > 1e-3 ? dy / d * v : 0;
      let ax = wx - p.vx, ay = wy - p.vy;
      const a = hyp(ax, ay), lim = p.acc * dt * (p.due != null ? 1 : .6);
      if (a > lim) { ax *= lim / a; ay *= lim / a; }
      p.vx += ax; p.vy += ay;
      p.x += p.vx * dt; p.y += p.vy * dt;
      const sp = hyp(p.vx, p.vy);
      p.ph += sp * dt * 3.9;
      p.here = !p.path.length && d < .35;

      // Where the player looks: at the ball in a point, the way of the walk between points.
      const b = m.ball, busy = m.phase === 'rally' || m.phase === 'ready' || m.phase === 'toss';
      let want = p.side < 0 ? 0 : Math.PI;
      if (busy && m.score.server === m.players.indexOf(p) && m.phase !== 'rally') want = Math.atan2(m.box * 2 - p.y, -p.side * 5 - p.x) + p.hand * p.side * -.55;
      else if (busy && b.live && hyp(b.x - p.x, b.y - p.y) > 1.5) want = Math.atan2(b.y - p.y, b.x - p.x);
      else if (!busy && sp > .7) want = Math.atan2(p.vy, p.vx);
      else if (m.phase === 'over') want = p.side < 0 ? 0 : Math.PI;
      let da = want - p.face;
      da = Math.atan2(Math.sin(da), Math.cos(da));
      p.face += da * Math.min(1, dt * (busy ? 9 : 5));
      const low = m.phase === 'rally' ? .45 : (m.phase === 'ready' || m.phase === 'toss') && m.players[1 - m.score.server] === p ? .75 : 0;
      p.crouch += (low - p.crouch) * Math.min(1, dt * 5);
    }
    // The time a player needs to cover d metres from a start.
    function need(p, d) {
      const dacc = p.vmax * p.vmax / (2 * p.acc);
      return d < dacc ? Math.sqrt(2 * d / p.acc) : p.vmax / p.acc + (d - dacc) / p.vmax;
    }

    // ---------------------------------------------------------- the ball
    function launch(b, to, tf) {
      b.vx = (to.x - b.x) / tf; b.vy = (to.y - b.y) / tf; b.vz = (-b.z + .5 * G * tf * tf) / tf;
    }
    function atNet(b) {                       // how high the ball is when it comes to the net
      const tn = -b.x / b.vx;
      if (!(tn > 0)) return null;
      return {t: tn, y: b.y + b.vy * tn, z: b.z + b.vz * tn - .5 * G * tn * tn};
    }
    // Aim the ball at a spot, a little more slowly until it clears the net.
    // `sure` is false for the shot that is to end in the net.
    function send(b, to, tf, sure, spare) {
      launch(b, to, tf);
      for (let n = atNet(b); n && n.z < netH(n.y) + spare && tf < 2.8; n = atNet(b)) { tf += .04; launch(b, to, tf); }
      if (!sure) {
        const n = atNet(b);
        if (n) b.vz = (netH(n.y) - rnd(.06, .4) - b.z + .5 * G * n.t * n.t) / n.t;
      }
      b.live = true; b.play = true; b.held = null; b.roll = false; b.bounces = 0; b.mode = '';
    }
    function flight(dt) {
      const b = m.ball;
      if (b.held != null) {
        const p = m.players[b.held], c = Math.cos(p.face), s = Math.sin(p.face), tau = m.t - b.t0;
        if (b.mode === 'toss') {
          b.x = p.x + c * .38; b.y = p.y + s * .38;
          b.z = 1.25 + 6 * tau - .5 * G * tau * tau;
        } else {
          // In the hand, or bounced on the ground before a serve.
          b.x = p.x + c * .42 - s * p.hand * .22; b.y = p.y + s * .42 + c * p.hand * .22;
          const u = tau / .5;
          b.z = tau >= 0 && u < b.dribbles ? .82 * Math.pow(2 * (u % 1) - 1, 2) : .95;
        }
        return;
      }
      if (!b.live) return;
      const x0 = b.x, y0 = b.y, z0 = b.z;
      if (b.roll) {
        const k = Math.max(0, 1 - 1.5 * dt);
        b.vx *= k; b.vy *= k;
        b.x += b.vx * dt; b.y += b.vy * dt;
        return;
      }
      b.x += b.vx * dt; b.y += b.vy * dt;
      b.z += b.vz * dt - .5 * G * dt * dt;
      b.vz -= G * dt;
      if (x0 * b.x <= 0 && x0 !== b.x) {      // the net
        const u = x0 / (x0 - b.x), yn = y0 + (b.y - y0) * u, zn = z0 + (b.z - z0) * u;
        if (Math.abs(yn) < POST && zn < netH(yn)) {
          b.x = Math.sign(x0 || -b.vx) * .06; b.y = yn; b.z = Math.max(0, zn);
          b.vx *= -.1; b.vy *= .25; b.vz = Math.min(b.vz, 0) * .3;
          tell({type: 'net', y: yn, z: zn});
          if (b.play) ended(b.serve ? 'fault' : 'net', 1 - b.last);
        }
      }
      if (b.z <= 0 && b.vz < 0) {
        b.z = 0; b.vz *= -.74; b.vx *= .68; b.vy *= .68;
        b.bounces++;
        tell({type: 'bounce', x: b.x, y: b.y, n: b.bounces, play: b.play});
        if (b.vz < .7) { b.vz = 0; b.roll = true; }
        if (b.play) landed();
      }
    }
    function landed() {
      const b = m.ball, hitter = m.players[b.last], tol = .035;        // a ball on the line is good
      if (b.bounces === 1) {
        const over = Math.sign(b.x) === -hitter.side;
        const good = b.serve
          ? over && Math.abs(b.x) <= SVC + tol && b.y * m.box >= -tol && b.y * m.box <= SING + tol
          : over && Math.abs(b.x) <= HALF + tol && Math.abs(b.y) <= SING + tol;
        if (!good) ended(b.serve ? 'fault' : 'out', 1 - b.last);
        else if (b.serve && !m.second) m.stats.firstIn++;
      } else ended(b.serve ? 'ace' : 'winner', b.last);
    }

    // ---------------------------------------------------------- the shots
    // The other player works out where to meet the ball, and whether there is time.
    function receive(i, react) {
      const p = m.players[i], b = m.ball;
      m.plan = null;
      const n = atNet(b);
      if (!n || (Math.abs(n.y) < POST && n.z < netH(n.y))) return;       // it will not cross
      const tb = (b.vz + Math.sqrt(b.vz * b.vz + 2 * G * b.z)) / G;
      const bx = b.x + b.vx * tb, by = b.y + b.vy * tb;
      const ux = b.vx * .68, uy = b.vy * .68, uz = -.74 * (b.vz - G * tb), t2 = 2 * uz / G;
      const sp = hyp(ux, uy) || 1, fx = -ux / sp, fy = -uy / sp;          // the player faces the ball
      const rx = -fy, ry = fx;                                           // the player's right
      let best = null;
      for (const frac of [.2, .28, .36, .44, .52, .6, .7, .8, .9]) {
        const tau = t2 * frac, z = uz * tau - .5 * G * tau * tau;
        if (z < .25 || z > 2) continue;
        const cx = bx + ux * tau, cy = by + uy * tau;
        if (Math.abs(cx) > HALF + 4.2 || Math.abs(cy) > DBL + 3) continue;      // the fence is there
        for (const kind of ['fh', 'bh']) {
          const k = (kind === 'fh' ? 1 : -1) * p.hand;
          const sx = cx - rx * k * .72, sy = cy - ry * k * .72;
          const d = hyp(sx - p.x, sy - p.y), avail = tb + tau - react;
          const slack = avail - need(p, d), stretch = avail - need(p, Math.max(0, d - .9));
          const cost = d + (kind === 'bh' ? .45 : 0) + 2.5 * Math.max(0, .55 - z) + 2.5 * Math.max(0, z - 1.5) + (slack < 0 ? 50 - 20 * stretch : 0);
          if (!best || cost < best.cost) best = {cost, kind, sx, sy, cx, cy, z, tc: m.t + tb + tau, slack, stretch};
        }
      }
      if (!best) return;
      const reach = best.slack >= 0 || best.stretch >= 0;
      m.plan = {i, tc: best.tc, reach, kind: best.kind, sx: best.sx, sy: best.sy, rush: best.slack >= 0 ? clamp(1 - best.slack / .45, 0, 1) : 1, x: best.cx, y: best.cy, z: best.z};
      p.tx = best.sx; p.ty = best.sy; p.due = best.tc;
      p.swing = reach ? {kind: best.kind, t0: best.tc - .34, tc: best.tc, t1: best.tc + .42} : null;
    }
    // Player i meets the ball and chooses the next shot.
    function strike(pl) {
      const i = pl.i, p = m.players[i], o = m.players[1 - i], b = m.ball, s = p.side, rush = pl.rush;
      b.x = pl.x; b.y = pl.y; b.z = pl.z;
      const open = o.y > 0 ? -1 : 1;                        // the side the other player is not on
      const inside = Math.abs(b.x) < HALF - 1.5;            // a short ball: a chance to attack
      let depth, lat, speed, kind = 'rally';
      const roll = R();
      if (rush > .7 && R() < .65) { kind = 'defend'; depth = rnd(7, 9.6); lat = rnd(-1.6, 1.6); speed = rnd(12, 15); }
      else if (roll < (p.aggr * .5 + (inside ? .3 : 0)) * (1 - rush)) { kind = 'attack'; depth = rnd(8.4, 10.7); lat = (R() < .8 ? open : -open) * rnd(2.7, 3.7); speed = rnd(24, 29) * p.power; }
      else if (roll > .955 && Math.abs(o.x) > HALF && inside) { kind = 'drop'; depth = rnd(1.8, 3.6); lat = rnd(-3, 3); speed = rnd(8.5, 10.5); }
      else { depth = rnd(7.4, 10.3); lat = (R() < .62 ? open : -open) * rnd(.8, 3.2); speed = rnd(18, 22) * p.power; }
      const tired = 1 + Math.max(0, m.shots - 14) * .06;    // a very long rally gets harder to keep up
      const sd = (.46 + .85 * rush + (kind === 'attack' ? .24 : 0)) * tired / p.steady;
      const to = {x: -s * (depth + gauss() * sd), y: lat + gauss() * sd * .75};
      const fail = R() < (.016 + .06 * rush + (kind === 'drop' ? .1 : 0)) * tired / p.steady;
      send(b, to, hyp(to.x - b.x, to.y - b.y) / speed, !fail, .22);
      b.last = i; b.serve = false;
      m.shots++;
      tell({type: 'hit', by: i, kind, stroke: pl.kind, x: b.x, y: b.y, z: b.z});
      p.tx = s * (HALF + .9); p.ty = clamp(lat * .28, -1.4, 1.4); p.due = null; p.pace = 3.3;
      receive(1 - i, o.react);
    }
    function serve() {
      const i = m.score.server, p = m.players[i], s = p.side, b = m.ball, first = !m.second;
      const kind = R();
      const lat = first ? (kind < .4 ? rnd(3, 3.8) : kind < .8 ? rnd(.3, 1) : rnd(1.6, 2.4)) : rnd(1.2, 2.9);
      const sd = (first ? .8 : .32) / p.steady;
      const to = {x: -s * ((first ? rnd(4.8, 6.05) : rnd(4.2, 5.4)) + gauss() * sd), y: m.box * (lat + gauss() * sd * .75)};
      const speed = (first ? rnd(29, 36) : rnd(20, 24)) * p.power;
      const fail = R() < (first ? .09 : .03) / p.steady;
      b.held = null;
      send(b, to, hyp(to.x - b.x, to.y - b.y) / speed, !fail, .1);
      b.last = i; b.serve = true;
      m.shots = 1;
      if (first) m.stats.firstTried++;
      tell({type: 'hit', by: i, kind: 'serve', stroke: 'serve', x: b.x, y: b.y, z: b.z});
      p.tx = s * (HALF + .8); p.ty = 0; p.due = null; p.pace = 3;
      receive(1 - i, m.players[1 - i].react + (first ? .08 : .02));
      go('rally');
    }

    // ---------------------------------------------------------- the point
    const CALLS = {fault: 'Fault', out: 'Out', net: 'Net', ace: 'Ace', winner: ''};
    function ended(why, winner) {
      const b = m.ball;
      b.play = false;
      m.plan = null;
      for (const p of m.players) {              // both let the ball go and slow to a stop
        p.due = null; p.pace = 1.6;
        if (p.swing && m.t < p.swing.t0) p.swing = null;
        p.tx = p.x + p.vx * .25; p.ty = p.y + p.vy * .25;
      }
      if (why === 'fault' && m.second) why = 'double';
      m.result = {why, winner};
      m.call = why === 'double' ? 'Double fault' : CALLS[why] || m.call;
      tell({type: 'call', why, winner, text: m.call});
      m.wait = why === 'fault' ? 1.2 : 1.9;
      go('dead');
    }
    function settle() {
      const {why, winner} = m.result, st = m.stats;
      if (why === 'fault') {                  // the first serve missed: one more
        m.second = true;
        place(1.6);
        go('set');
        return;
      }
      m.second = false;
      st.points++; st.shots += m.shots; st.longest = Math.max(st.longest, m.shots);
      if (why === 'ace') st.aces++;
      if (why === 'double') st.doubles++;
      if (why === 'out') st.outs++;
      if (why === 'net') st.nets++;
      if (why === 'winner') st.winners++;
      const out = award(m.score, winner), name = m.players[winner].name;
      if (out.game) st.games++;
      if (out.set) st.sets++;
      if (out.match) st.matches++;
      m.call = out.match ? 'Game, set and match ' + name : out.set ? 'Game and set ' + name : out.game ? 'Game ' + name : say(m.score, names());
      m.note = out.match ? '' : stake(m.score);
      tell({type: 'score', winner, ...out});
      m.ball.live = false;
      if (out.match) {
        for (const p of m.players) { p.tx = p.side * .75; p.ty = 0; p.pace = 1.9; p.path = []; }
        go('over');
      } else if (out.ends) {
        m.players.forEach((p, k) => {
          const lane = 6.7 + k * .8;
          p.path = [[p.side * 1.3, lane], [-p.side * 1.3, lane]];
          p.side = -p.side;
        });
        place(2.1);
        go('ends');
      } else { place(2.4); go('set'); }
    }

    const PH = {
      enter() { if (m.players.every(p => p.here) || m.t - m.at > 16) go('set'); },
      ends() { if (m.players.every(p => p.here) || m.t - m.at > 22) go('set'); },
      set() {
        if (!(m.players.every(p => p.here) || m.t - m.at > 9)) return;
        const b = m.ball;
        b.live = true; b.play = false; b.held = m.score.server; b.mode = 'hand'; b.roll = false;
        b.dribbles = m.second ? 1 : 1 + Math.floor(R() * 3);
        b.t0 = m.t + .35;
        b.vx = b.vy = b.vz = 0;
        m.wait = .35 + b.dribbles * .5 + rnd(.45, 1);
        if (!m.second && !m.call) m.call = say(m.score, names());
        go('ready');
      },
      ready() {
        if (m.t - m.at < m.wait) return;
        const p = m.players[m.score.server], b = m.ball;
        b.mode = 'toss'; b.t0 = m.t;
        p.swing = {kind: 'serve', t0: m.t, tc: m.t + TOSS, t1: m.t + TOSS + .5};
        go('toss');
      },
      toss() { if (m.t - m.at >= TOSS) serve(); },
      rally() {
        const pl = m.plan;
        if (!pl || m.t < pl.tc) return;
        m.plan = null;
        const p = m.players[pl.i];
        // The sum said there was time. The legs have the last word.
        if (pl.reach && m.ball.play && hyp(p.x - pl.sx, p.y - pl.sy) < 1.3) strike(pl);
        else if (p.swing && m.t < p.swing.tc + .05) p.swing = null;
      },
      dead() { if (m.t - m.at >= m.wait) settle(); },
      over() {
        if (m.players.every(p => p.here) && !m.shook) { m.shook = m.t; tell({type: 'shake'}); }
        if ((m.shook && m.t - m.shook > 2.6) || m.t - m.at > 14) {
          m.shook = 0;
          for (const p of m.players) { p.path = [[p.side * 2.6, 8.2]]; p.tx = p.side * 2.8; p.ty = 14.4; p.pace = 2; }
          go('leave');
        }
      },
      leave() { if (m.players.every(p => p.here) || m.t - m.at > 16) fresh(); },
    };

    m.step = dt => {
      m.t += dt;
      for (const p of m.players) move(p, dt);
      flight(dt);
      PH[m.phase]();
    };
    m.points = i => points(m.score, i);
    m.say = () => say(m.score, names());
    fresh();
    return m;
  }

  const Court = {Match, Score, award, say, points, stake, HALF, SING, DBL, SVC, POST, netH, KITS, TOSS};
  if (typeof module !== 'undefined' && module.exports) module.exports = Court;
  else root.Court = Court;
})(typeof window !== 'undefined' ? window : globalThis);
