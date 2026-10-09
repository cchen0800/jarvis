// The one town every screen draws (Chris, 2026-10-08: "make the whole town
// the same on every screen"). The Mini runs this while a web page watches
// (homectl/island_town.py starts it and stops it): the town's own life
// (life.js) with no picture, 40 steps a second, and a picture of it as
// numbers 20 times a second (mirror.js), one line of JSON each, on stdout.
//
// It reads lines of JSON on stdin:
//   {"island": msg}   the island's message (GET /island/tv): orders, names, weather
//   {"at": {...}}     where each player's Smiski stands, from the page that
//                     steers it (homectl/island_live.py); the town walks it there
// and stops when stdin closes.
//
//   node design/village/town_sim.mjs            the Mini's town
//   node design/village/town_sim.mjs --seed 7   the same town every time, for a check
import {createInterface} from 'node:readline';
import {makeLife} from './life.js';
import {makeGame, makeFollow} from './game.js';
import {phase} from './cycle.js';
import {pack, changes, RATE, KEY} from './mirror.js';

const arg = name => { const i = process.argv.indexOf('--' + name); return i > 0 ? process.argv[i + 1] : undefined; };
const seed = Number(arg('seed')) || 1 + Math.floor(Date.now() / 60000) % 9973;
const world = makeLife({seed});
const play = makeGame(world, {});
const follow = makeFollow(world);
world.night(phase(Date.now()).dark);
world.skip(90);   // as a page does: the town is already about its day

let bodies = {}, news = {}, heard = 0, t = 0;
createInterface({input: process.stdin}).on('line', line => {
  let m;
  try { m = JSON.parse(line); } catch { return; }
  if (m && m.island && typeof m.island === 'object') {
    play.take(m.island);
    const all = Array.isArray(m.island.smiskis) ? m.island.smiskis.filter(s => s && typeof s.id === 'string') : [];
    bodies = Object.fromEntries(all.map(s => [s.id, {body: s.body, state: s.state ?? null, to: s.to ?? null}]));
  }
  if (m && m.at && typeof m.at === 'object') { news = m.at; heard = t; }
}).on('close', () => process.exit(0));

const STEP = 1 / 40;   // two steps for each picture
let last = performance.now(), owed = 0, sincePicture = 1, sinceWhole = KEY, sinceNight = 0, was = null;
setInterval(() => {
  const now = performance.now();
  owed += Math.min(0.5, (now - last) / 1000);
  last = now;
  while (owed >= STEP) {
    owed -= STEP; t += STEP; sincePicture += STEP; sinceWhole += STEP; sinceNight += STEP;
    follow(news, bodies, t - heard);
    world.step(STEP);
  }
  if (sinceNight > 5) { sinceNight = 0; world.night(phase(Date.now()).dark); }
  if (sincePicture < 1 / RATE - 1e-6) return;
  sincePicture = 0;
  const picture = pack(world), time = Math.round(t * 1000) / 1000;
  if (!was || sinceWhole >= KEY) { sinceWhole = 0; process.stdout.write(JSON.stringify({t: time, k: 1, ...picture}) + '\n'); }
  else process.stdout.write(JSON.stringify({t: time, ...changes(was, picture)}) + '\n');
  was = picture;
}, 1000 / 60);
process.stdout.on('error', () => process.exit(0));   // the Mini stopped reading
