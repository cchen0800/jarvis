#!/usr/bin/env node
// Pictures of the three screens every game shares: the title, Pause and the
// result. Same hidden TV as tools/games_shots.mjs.
//
//   node tools/games_panels.mjs tennis --out /tmp/x
import { join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { stage } from './games_shots.mjs';

const args = process.argv.slice(2), game = args[0] || 'tennis';
const out = resolve(args.includes('--out') ? args[args.indexOf('--out') + 1] : join(tmpdir(), 'jarvis-games'));
const tv = await stage();
try {
  await tv.act({ type: 'game', id: game });
  await tv.until('window.jarvisGame && jarvisGame.scene === "title"');
  await tv.read('jarvisGame.advance(3)');
  await tv.sleep(700);
  console.log(await tv.shot(join(out, game + '-title.jpg')));
  await tv.act({ type: 'key', key: 'enter' });
  await tv.until('jarvisGame.scene === "play"');
  await tv.read('jarvisGame.advance(5, true)');
  await tv.act({ type: 'key', key: 'back' });
  await tv.until('jarvisGame.scene === "paused"');
  await tv.sleep(600);
  console.log(await tv.shot(join(out, game + '-paused.jpg')));
  await tv.act({ type: 'key', key: 'back' });
  // The practice player takes the game to its end.
  for (let i = 0; i < 80 && await tv.read('jarvisGame.scene') === 'play'; i++) await tv.read('jarvisGame.advance(30, true)');
  await tv.sleep(1600);
  console.log(await tv.shot(join(out, game + '-over.jpg')), await tv.read('jarvisGame.scene'), JSON.stringify(await tv.read('jarvisGame.state().over')));
  if (tv.errors.length) { console.error('PAGE ERRORS:\n' + tv.errors.join('\n')); process.exitCode = 1; }
} finally {
  await tv.close();
}
