// Tennis: the rules of the game in public/games/tennis.js, with no browser.
import test from 'node:test';
import assert from 'node:assert/strict';
import tennis, { create, step, makeBot, scoreText, project, PERFECT, GOOD, WEAK, LIMIT, LEN, HALF, NET } from '../public/games/tennis.js';
import { DT } from '../public/games/kit.js';

// Steps the game until `when(state)` is true, tapping what `taps(state)` says.
function until(s, when, taps = () => null, most = 60) {
  const seen = [];
  for (let i = 0; i < most * 60 && !when(s); i++) {
    const key = taps(s);
    step(s, DT, key ? { [key]: true } : {});
    seen.push(...s.events);
    s.events.length = 0;
  }
  assert.ok(when(s), 'the game never got there');
  return seen;
}
// One tap, `off` seconds from the moment the ring closes on the next ball that is yours.
function tapAt(off, key = 'right') {
  let done = null;
  return s => {
    const b = s.ball, mine = (s.phase === 'serve' && s.server === 0 && b.tossed) || (s.phase === 'rally' && b.by === 1 && b.live && !b.dead);
    if (!mine || done === b.due) return null;
    // 0.02 is the head start the game gives a press for its trip across the room.
    if (s.t >= b.due + 0.02 + off - DT / 2) { done = b.due; return key; }
    return null;
  };
}
function match(level, bot, seed, games = 0) {
  const s = create({ seed, level, games });
  let n = 0, hits = 0, points = 0;
  for (; !s.over && n < 3600 * 40; n++) {
    const input = {};
    for (const key of bot(s)) input[key] = true;
    step(s, DT, input);
    for (const e of s.events) { if (e.type === 'hit') hits++; if (e.type === 'point') points++; }
    s.events.length = 0;
  }
  assert.ok(s.over, 'a match must end');
  return { win: s.over.win, seconds: s.t, rally: hits / points };
}

test('the timing windows leave room for a press that crosses the house', () => {
  // A press takes 20 to 260 ms and wobbles by a few hundredths of a second.
  assert.ok(PERFECT >= 0.06 && GOOD >= 0.13 && WEAK > GOOD);
  assert.deepEqual(LIMIT.map(n => n > 0), [true, true, true]);
  assert.ok(LIMIT[0] > LIMIT[1] && LIMIT[1] > LIMIT[2] && LIMIT[2] >= 0.06);
});

test('a tap on the moment is Perfect, a little off is Good, far off misses', () => {
  for (const [off, word] of [[0, 'Perfect'], [-0.04, 'Perfect'], [0.1, 'Good'], [-0.11, 'Good'], [0.2, 'Close'], [-0.2, 'Close'], [-0.4, 'Too early']]) {
    const s = create({ seed: 4, level: 1 });
    until(s, x => x.grade, tapAt(off));
    assert.equal(s.grade.text, word, `a tap ${off}s off`);
  }
  // No tap at all: the toss comes down, and that is a fault.
  const s = create({ seed: 4 });
  const seen = until(s, x => x.faults === 1);
  assert.ok(seen.some(e => e.type === 'fault'));
  assert.equal(s.call.text, 'Fault');
});

test('two faults give the point away', () => {
  const s = create({ seed: 2 });
  until(s, x => x.phase === 'point');
  assert.deepEqual(s.points, [0, 1]);
  assert.equal(s.call.text, 'Double fault');
});

test('a better tap is a faster, wider shot', () => {
  const shot = off => {
    const s = create({ seed: 9, level: 1 });
    until(s, x => x.ball.by === 0 && x.ball.hitT > 0, tapAt(off, 'right'));
    // After the serve: play on until your first ground stroke, with the same tap.
    until(s, x => x.rally >= 3 || x.phase === 'point', tapAt(off, 'right'));
    return s.phase === 'point' ? null : { wide: s.ball.landX, flight: s.ball.landT - s.ball.hitT };
  };
  const best = shot(0), fair = shot(0.1);
  assert.ok(best && fair, 'both rallies reached a ground stroke');
  assert.ok(best.wide > fair.wide, 'Perfect lands nearer the line');
  assert.ok(best.flight < fair.flight, 'Perfect gets there sooner');
  assert.ok(best.wide <= HALF && best.wide > 3, 'and it is in');
});

test('the risky shots fail on a poor tap: a drop into the net, a smash long', () => {
  // Serve well, then meet the CPU's return with a poor tap on the risky key.
  // Some serves are aces, so try seeds until a rally gets that far.
  const rally = (key, kind) => {
    for (let seed = 1; seed < 40; seed++) {
      const s = create({ seed, level: 2 });
      until(s, x => x.ball.by === 0 && x.ball.hitT > 0, tapAt(0.1, 'up'));
      const seen = until(s, x => x.phase === 'point' || x.rally >= 3, tapAt(0.2, key));
      if (s.phase === 'point' || s.ball.kind !== kind || s.ball.press === 2) continue;
      seen.push(...until(s, x => x.phase === 'point', () => null));
      return { s, seen };
    }
    assert.fail('no rally reached a ' + kind);
  };
  const drop = rally('down', 'drop');
  assert.ok(drop.seen.some(e => e.type === 'net'), 'the weak drop shot found the net');
  assert.equal(drop.s.call.text, 'Net');
  assert.deepEqual(drop.s.points, [0, 1]);
  const smash = rally('ok', 'smash');
  assert.equal(smash.s.call.text, 'Out');
  assert.deepEqual(smash.s.points, [0, 1]);
});

test('the score reads the way tennis reads', () => {
  const s = create({ seed: 1 });
  const read = (a, b) => { s.points = [a, b]; return scoreText(s); };
  assert.deepEqual(read(0, 0), ['0', '0']);
  assert.deepEqual(read(1, 0), ['15', '0']);
  assert.deepEqual(read(2, 3), ['30', '40']);
  assert.deepEqual(read(3, 3), ['40', '40']);
  assert.deepEqual(read(4, 3), ['AD', '']);
  assert.deepEqual(read(5, 6), ['', 'AD']);
  assert.deepEqual(read(6, 6), ['40', '40']);
});

test('four points with two clear win a game, the serve changes hands, and the match ends at the target', () => {
  const s = create({ seed: 3, level: 0, games: 1 });   // first to 2 games
  const bot = makeBot(0.03, 0);
  let games = 0, servers = [s.server];
  for (let n = 0; !s.over && n < 3600 * 20; n++) {
    const input = {};
    for (const key of bot(s)) input[key] = true;
    step(s, DT, input);
    for (const e of s.events) if (e.type === 'point' && e.game) { games++; servers.push(s.server); }
    s.events.length = 0;
  }
  assert.ok(s.over);
  assert.equal(Math.max(...s.games), 2);
  assert.equal(s.games[0] + s.games[1], games);
  assert.equal(s.over.win, s.games[0] === 2);
  assert.match(s.over.sub, /^\d games to \d$/);
  for (let i = 1; i < servers.length; i++) assert.notEqual(servers[i], servers[i - 1], 'the serve changes after each game');
});

test('the ball stays in the building and the players stay on their own side', () => {
  const s = create({ seed: 12, level: 2, games: 2 }), bot = makeBot(0.14);
  for (let n = 0; !s.over && n < 3600 * 30; n++) {
    const input = {};
    for (const key of bot(s)) input[key] = true;
    step(s, DT, input);
    s.events.length = 0;
    const b = s.ball;
    assert.ok(b.y > -6 && b.y < LEN + 6 && Math.abs(b.x) < 30 && b.z > -0.5 && b.z < 14, `ball at ${b.x}, ${b.y}, ${b.z}`);
    assert.ok(s.me.y < NET - 1 && s.cpu.y > NET + 1);
    const [x, y] = project(s.me.x, s.me.y);
    assert.ok(x > 60 && x < 1860 && y > 600 && y < 1012, `your player is on the screen, not at ${x.toFixed(0)}, ${y.toFixed(0)}`);
  }
});

test('Easy is easier than Hard, and a steady hand beats a shaky one', () => {
  const rate = (level, wobble) => { let wins = 0; for (let i = 0; i < 30; i++) if (match(level, makeBot(wobble), i * 13 + 5).win) wins++; return wins / 30; };
  const easy = rate(0, 0.2), normal = rate(1, 0.2), hard = rate(2, 0.2);
  assert.ok(easy >= normal && normal >= hard, `Easy ${easy}, Normal ${normal}, Hard ${hard}`);
  assert.ok(easy > 0.9, 'a casual player wins on Easy');
  assert.ok(hard < 0.6, 'and does not walk through Hard');
  assert.ok(rate(2, 0.07) > 0.85, 'a sharp player can beat Hard');
  assert.ok(rate(1, 0.3) < rate(1, 0.12), 'timing is what wins');
});

test('a rally is short enough to follow and a match fits an evening', () => {
  let rally = 0, seconds = 0;
  for (let i = 0; i < 20; i++) { const got = match(1, makeBot(0.14), i * 7 + 2, 1); rally += got.rally / 20; seconds += got.seconds / 20; }
  assert.ok(rally > 3 && rally < 9, `about ${rally.toFixed(1)} hits a point`);
  assert.ok(seconds > 90 && seconds < 600, `about ${seconds.toFixed(0)} seconds for first to 2`);
});

test('the game says what the runner needs', () => {
  assert.equal(tennis.id, 'tennis');
  assert.deepEqual(tennis.options.map(o => o.key), ['level', 'games']);
  const peek = tennis.peek(create({ seed: 1 }));
  assert.deepEqual(Object.keys(peek).sort(), ['ballBy', 'due', 'games', 'live', 'over', 'phase', 'points', 'rally', 'server']);
});
