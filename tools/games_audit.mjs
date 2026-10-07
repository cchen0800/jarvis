#!/usr/bin/env node
// The audit of the five games, on this Mac with no TV: for each game, how
// long a frame takes, how long a press takes to reach the page, whether the
// page wrote any error, and a set of pictures to look at.
//
// It starts the living room's own server with a hidden Chrome as its TV
// (the same way tools/games_shots.mjs does) and sends every press through
// POST /api/actions, the request the phone's presses end in.
//
//   node tools/games_audit.mjs                       all five
//   node tools/games_audit.mjs tennis golf           some of them
//   node tools/games_audit.mjs --out /tmp/audit      where the pictures go
//
// Pictures: <out>/<game>-title.jpg, -play-1.jpg to -play-4.jpg, -paused.jpg,
// -over.jpg, and <out>/menu.jpg. It exits 1 when a game fails a limit.
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { stage } from './games_shots.mjs';
import { GAMES } from '../livingroom/server.mjs';

const args = process.argv.slice(2);
const out = resolve(args.includes('--out') ? args[args.indexOf('--out') + 1] : join(tmpdir(), 'jarvis-games-audit'));
const picked = args.filter((a, i) => !a.startsWith('--') && args[i - 1] !== '--out');
const ids = picked.length ? picked : Object.keys(GAMES);
// A TV shows a new picture every 16.7 ms. The P3 is slower than this Mac,
// so a frame here must take a small part of that.
const FRAME_MEAN = 4, FRAME_WORST = 14, PRESS_MS = 60, LATE = 3;

const tv = await stage();
let failed = 0;
const rows = [];
const mid = list => [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];
try {
  await tv.act({ type: 'game' });
  await tv.until('window.jarvisHub && jarvisHub.ready');
  await tv.sleep(900);
  await tv.shot(join(out, 'menu.jpg'));

  for (const id of ids) {
    const row = { game: id }, before = tv.errors.length;
    await tv.act({ type: 'game', id });
    await tv.until(`window.jarvisGame && jarvisGame.id === '${id}' && jarvisGame.scene === 'title'`);
    await tv.read(`location.replace('/games/${id}?seed=11')`).catch(() => {});
    await tv.sleep(300);
    await tv.until('window.jarvisGame && jarvisGame.scene === "title"');
    await tv.read('jarvisGame.advance(4)');
    await tv.sleep(500);
    await tv.shot(join(out, id + '-title.jpg'));

    // How long a press takes: from the request leaving here to the key
    // arriving in the page. On the title screen Left and Right change an
    // option, which harms nothing.
    await tv.read(`window.__keys = []; addEventListener('keydown', e => __keys.push([e.key, Date.now()]), true); 1`);
    await tv.act({ type: 'key', key: 'up' });
    const took = [];
    for (let i = 0; i < 24; i++) {
      const t0 = Date.now();
      await tv.act({ type: 'key', key: i % 2 ? 'left' : 'right' });
      const seen = await tv.read('__keys.at(-1)');
      took.push(seen[1] - t0);
      await tv.sleep(25);
    }
    row.press = mid(took);
    row.pressWorst = Math.max(...took);
    row.keys = await tv.read('__keys.length');
    // A press from the remote must count as a person's press, or the page stays silent.
    row.sound = await tv.read('jarvisGame.sound');
    await tv.act({ type: 'key', key: 'down' });

    await tv.act({ type: 'key', key: 'enter' });
    await tv.until('jarvisGame.scene === "play"');
    // Four pictures across the first minute, with the practice player playing.
    let n = 0;
    for (const seconds of [2, 6, 14, 30]) {
      if (await tv.read('jarvisGame.scene') !== 'play') break;
      await tv.read(`jarvisGame.advance(${seconds / 2}, true)`);
      await tv.sleep(150);
      await tv.shot(join(out, `${id}-play-${++n}.jpg`));
    }
    if (await tv.read('jarvisGame.scene') === 'play') {
      // Ten seconds of real play: what the page spends on a frame, and
      // whether the screen ever waited for one.
      await tv.read('window.__seen = null; jarvisGame.watch(10).then(got => { window.__seen = got; }); 1');
      const seen = await tv.until('window.__seen', 15000);
      Object.assign(row, { frame: seen.work, worst: seen.workWorst, gap: seen.gap, late: seen.late, frames: seen.frames });
      await tv.act({ type: 'key', key: 'back' });
      await tv.until('jarvisGame.scene === "paused"');
      await tv.sleep(500);
      await tv.shot(join(out, id + '-paused.jpg'));
      await tv.act({ type: 'key', key: 'back' });
    }
    for (let i = 0; i < 90 && await tv.read('jarvisGame.scene') === 'play'; i++) await tv.read('jarvisGame.advance(30, true)');
    row.ended = await tv.read('jarvisGame.scene') === 'over';
    await tv.sleep(1700);
    await tv.shot(join(out, id + '-over.jpg'));
    row.result = row.ended ? await tv.read('jarvisGame.state().over.title') : 'did not end';
    row.errors = tv.errors.length - before;

    const bad = [];
    if (!(row.frame <= FRAME_MEAN)) bad.push(`a frame takes ${row.frame} ms of work (limit ${FRAME_MEAN})`);
    if (!(row.worst <= FRAME_WORST)) bad.push(`the slowest frame took ${row.worst} ms of work (limit ${FRAME_WORST})`);
    if (!(row.late <= LATE)) bad.push(`${row.late} of ${row.frames} frames came late`);
    if (!(row.press <= PRESS_MS)) bad.push(`a press takes ${row.press} ms (limit ${PRESS_MS})`);
    if (row.keys !== 25) bad.push(`${row.keys} of 25 presses reached the page`);
    if (row.sound !== 'running') bad.push(`the page's sound is ${row.sound}`);
    if (!row.ended) bad.push('the practice player did not finish a game');
    if (row.errors) bad.push(`${row.errors} page error(s)`);
    row.verdict = bad.length ? 'FAIL: ' + bad.join('; ') : 'ok';
    if (bad.length) failed++;
    rows.push(row);
  }
} finally {
  await tv.close();
}
console.log('\ngame     work ms    slowest   late frames   press ms (worst)   presses   result            verdict');
for (const r of rows) console.log(`${r.game.padEnd(8)} ${String(r.frame ?? '-').padEnd(10)} ${String(r.worst ?? '-').padEnd(9)} ${`${r.late ?? '-'} of ${r.frames ?? '-'}`.padEnd(13)} ${`${r.press} (${r.pressWorst})`.padEnd(18)} ${`${r.keys}/25`.padEnd(9)} ${String(r.result).slice(0, 16).padEnd(17)} ${r.verdict}`);
if (tv.errors.length) console.log('\nPAGE ERRORS:\n' + tv.errors.join('\n'));
console.log('\npictures: ' + out);
process.exit(failed || tv.errors.length ? 1 : 0);
