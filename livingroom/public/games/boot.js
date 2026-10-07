// One page for the menu and for each game: /games/ is the menu, and
// /games/tennis is tennis. The list is closed, so the address can only ever
// load one of these files.
import { run } from './kit.js';

export const GAMES = ['tennis', 'golf', 'brawl', 'rift', 'skate'];
const id = location.pathname.split('/').filter(Boolean)[1] || '';

async function boot() {
  // The board is drawn with these two fonts, so they load before the first picture.
  await Promise.all([document.fonts.load('600 30px "Geist"'), document.fonts.load('400 80px "Anton"')]).catch(() => {});
  if (GAMES.includes(id)) run((await import(`./${id}.js`)).default);
  else (await import('./hub.js')).default(GAMES);
}
boot();
