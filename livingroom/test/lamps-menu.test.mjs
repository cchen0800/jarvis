// The Lamps menu on the living room TV's lights page.
//
// Chris, 2026-10-11, on a design for a screen of the two floor lamps: "this
// should be in lights for the living room as an expanded menu". The lamps are
// one card in the list of lights, and the card opens a menu with every bulb.
//
// A real Chrome is the TV here. The presses are the phone remote's own: each
// one goes through the server to the page as a key. The room is pretend, and
// `seen` is what the Mini would be asked to do.
import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { Lights, lightNames, lamps, lampPlaces } from '../lights.mjs';

const binary = process.env.JARVIS_TEST_BROWSER || (process.platform === 'win32' ? 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe' : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');

function pretendRoom() {
  const room = lightNames.map((name, i) => ({ name, room: 'living room', supports: i === 2 ? ['turn'] : ['turn', 'brightness', 'color', 'colorTem'], reachable: true, on: true, brightness: 70, ...(i === 2 ? {} : { color: 'ff8a3c' }) }));
  const bulbs = lamps.flatMap(lamp => lampPlaces.map((place, i) => ({ name: lamp + ' ' + place, group: lamp, reachable: true, on: true, brightness: 70, ...(i === 2 ? { color_temp: 2700 } : { color: i ? '6a8cff' : '7a35ff' }) })));
  const looks = [{ name: 'living_room_movie', label: 'Movie' }], themes = [];
  const seen = [];
  const members = n => n === 'the lamps' ? bulbs : n.startsWith('lamp ') ? bulbs.filter(b => b.name.endsWith(n.slice(4))) : bulbs.filter(b => b.name === n || b.group === n);
  const put = (light, patch) => { Object.assign(light, patch); if (patch.color) delete light.color_temp; if (patch.color_temp) delete light.color; };
  const rpc = async body => {
    if (body.action === 'snapshot') return { ok: true, scene: null, lights: room, lamps: bulbs, themes };
    if (body.action === 'looks') return { ok: true, looks };
    // The page reports its screensaver by itself (lightsync.mjs ThemeStrip),
    // at a change and once a minute. It is not a press on the menu, and under
    // load it landed inside a press's window and failed the run.
    if (body.action === 'standby') return { ok: true, following: null };
    seen.push(body);
    if (body.action === 'save') { looks.push({ name: 'living_room_lamps', label: 'Lamps' }); return { ok: true, message: 'Saved as Lamps.', name: 'living_room_lamps' }; }
    if (body.action === 'gradient') for (const b of members(body.name)) { const stop = body.stops[lampPlaces.findIndex(place => b.name.endsWith(place))]; put(b, { on: true, ...(/k$/.test(stop) ? { color_temp: parseInt(stop, 10) } : { color: stop }) }); }
    if (body.action === 'theme_save') themes.push({ name: body.label.toLowerCase(), label: body.label, bulbs: Object.fromEntries(bulbs.map(b => [b.name, { on: true, brightness: b.brightness, ...(b.color_temp ? { color_temp: b.color_temp } : { color: b.color }) }])) });
    if (body.action === 'theme') for (const b of bulbs) put(b, themes.find(t => t.name === body.name).bulbs[b.name]);
    if (body.action === 'set') { const { action, name, names, ...patch } = body; for (const b of names ? names.flatMap(members) : members(name)) put(b, patch); }
    return { ok: true };
  };
  return { lights: new Lights({ rpc }), seen, bulbs };
}

test('real browser: the lamps are a card on the lights page, and the card opens every bulb', { skip: !existsSync(binary), timeout: 90000 }, async t => {
  const { stage } = await import('../../tools/games_shots.mjs');
  const { lights, seen, bulbs } = pretendRoom();
  const tv = await stage({ lights });
  t.after(() => tv.close());
  const key = (...keys) => tv.act(...keys.map(k => ({ type: 'key', key: k })));
  const focus = selector => tv.read(`document.querySelector(${JSON.stringify(selector)}).focus()`);
  const at = () => tv.read(`(a => a.dataset.bulb || a.dataset.pick || a.dataset.level || a.dataset.grad || a.id || a.textContent.trim())(document.activeElement)`);
  const text = selector => tv.read(`document.querySelector(${JSON.stringify(selector)}).textContent`);
  // What the Mini was asked since the last look, once `n` requests are in.
  const sent = async n => { for (let i = 0; i < 40 && seen.length < n; i++) await tv.sleep(50); await tv.sleep(120); return seen.splice(0); };

  await tv.until('document.querySelector(\'[data-mode="livingroom"]\')');
  await tv.read('document.querySelector(\'[data-mode="livingroom"]\').click()');
  // The page slides over, and the card was drawn before it did: wait for the
  // card to be on the screen, and for the page to stop moving the focus.
  await tv.until('document.querySelector("#light-list .lm-card")?.getClientRects().length');
  for (let i = 0; i < 40; i++) {
    await focus('#light-list [data-lm-open]');
    await tv.sleep(200);
    if (await at() === 'Every bulb') break;
  }
  // One card for both lamps, beside the room's three lights. The six bulbs
  // are not six more cards.
  assert.deepEqual(await tv.read('[...document.querySelectorAll("#light-list .light-card strong")].map(s => s.textContent)'), ['Lamps', 'Arch lamp', 'TV light', 'IKEA lamp']);
  assert.equal(await tv.read('document.querySelector("#lamps-menu").hidden'), true);
  assert.equal(await tv.read('[...document.querySelectorAll("#light-list .light-card")].every(c => c.getBoundingClientRect().bottom <= 1080)'), true);

  // OK on the card's button opens the menu on both lamps.
  await focus('#light-list [data-lm-open]');
  await key('enter');
  await tv.until('!document.querySelector("#lamps-menu").hidden');
  assert.equal(await at(), 'both');
  assert.equal(await text('#lm-name'), 'Both lamps');
  assert.equal(await tv.read('document.querySelectorAll("#lm-room .lm-bulb").length'), 6);
  assert.equal(await tv.read('document.querySelectorAll("#lm-colours button").length'), 36);
  assert.equal(await tv.read('document.querySelector("#light-list").getClientRects().length'), 0, 'the list is under the menu, not beside it');
  // Every control is a button on the screen: a press cannot be held or dragged.
  assert.equal(await tv.read('document.querySelectorAll("#lamps-menu input").length'), 0);
  assert.equal(await tv.read('[...document.querySelectorAll("#lamps-menu button")].filter(b => b.getClientRects().length).every(b => { const r = b.getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= 1920 && r.bottom <= 1080; })'), true);

  // The arrows stay in the menu: at its edge a press stays where it is.
  await key('left');
  assert.equal(await at(), 'Left lamp');
  await key('left', 'left');
  assert.equal(await at(), 'Left lamp');
  await key('up');
  assert.equal(await at(), 'Left lamp bottom');

  // OK on a bulb picks that bulb alone. OK on the same place in the other
  // lamp adds it, and the Mini is sent one name for the pair.
  await key('up', 'up', 'enter');
  assert.equal(await text('#lm-name'), 'Left lamp, top');
  await focus('[data-bulb="Right lamp top"]');
  await key('enter');
  assert.equal(await text('#lm-name'), 'Top bulbs');
  await focus('#lm-level [data-level="40"]');
  await key('enter');
  assert.deepEqual(await sent(1), [{ action: 'set', name: 'lamp top', on: true, brightness: 40 }]);
  assert.equal(await at(), '40', 'the press keeps its place');
  assert.equal(await text('[data-bulb="Left lamp top"] b'), '40%');
  assert.equal(await text('[data-bulb="Left lamp middle"] b'), '70%');

  // Bulbs with no name in common go by their own names, in one request.
  await focus('[data-bulb="Right lamp top"]');
  await key('enter');
  await focus('[data-bulb="Right lamp bottom"]');
  await key('enter');
  await focus('#lm-whites [data-k="4000"]');
  await key('enter');
  assert.deepEqual(await sent(1), [{ action: 'set', names: ['Left lamp top', 'Right lamp bottom'], on: true, color_temp: 4000 }]);

  // A gradient is for a whole lamp, and its bottom bulb is a plain white.
  await focus('#lm-pick [data-pick="Left lamp"]');
  await key('enter');
  await focus('#lm-grads [data-grad="4"]');
  await key('enter');
  assert.deepEqual(await sent(1), [{ action: 'gradient', name: 'Left lamp', stops: ['1e5bff', '5cc8ff', '2700k'] }]);
  assert.equal(await tv.read('document.querySelector(\'#lm-grads [data-grad="4"]\').getAttribute("aria-pressed")'), 'true');
  assert.equal(await tv.read('[...document.querySelectorAll("#lm-grads button")].every(b => /2700|ffe0b8/.test(b.style.getPropertyValue("--g")))'), true);

  // Presses that come faster than the lamps answer are sent as the last value.
  await focus('#lm-pick [data-pick="both"]');
  await key('enter');
  await focus('#lm-level [data-by="5"]');
  await tv.read('(() => { for (let i = 0; i < 5; i++) document.activeElement.click(); })()');
  const fast = await sent(2);
  assert.ok(fast.length <= 2, 'five presses are not five requests');
  assert.equal(fast.at(-1).brightness, bulbs[0].brightness);
  assert.equal(await text('#lm-level-now'), bulbs[0].brightness + '%');

  // Mine: what the lamps wear now is kept as a theme, under a name from a
  // short list, because the TV has no keyboard. OK twice saves a new one.
  await focus('#lm-mine [data-lm-add]');
  await key('enter');
  assert.equal(await at(), 'Cozy');
  assert.equal(await tv.read('document.querySelectorAll("#lm-name-list button").length'), 8);
  await key('right', 'right', 'right', 'right', 'right');
  assert.equal(await at(), 'Party', 'the arrows stay in the list of names');
  await key('back');
  assert.equal(await tv.read('document.querySelector("#lm-names").hidden'), true);
  assert.equal(await tv.read('document.querySelector("#lamps-menu").hidden'), false, 'Back closes the list of names, not the menu');
  await key('enter', 'enter');
  assert.deepEqual(await sent(1), [{ action: 'theme_save', label: 'Cozy' }]);
  await tv.until('document.querySelector(\'#lm-mine [data-theme="cozy"]\')?.getAttribute("aria-pressed") === "true"');
  // The lamps change, and one press on the theme puts it back.
  await focus('#lm-colours button');
  await key('enter');
  await sent(1);
  assert.equal(await tv.read('document.querySelector(\'#lm-mine [data-theme="cozy"]\').getAttribute("aria-pressed")'), 'false');
  const kept = bulbs.map(b => b.color || b.color_temp);
  await tv.until('document.querySelector(\'#lm-mine [data-theme="cozy"]\')');
  await focus('#lm-mine [data-theme="cozy"]');
  await key('enter');
  assert.deepEqual(await sent(1), [{ action: 'theme', name: 'cozy' }]);
  assert.notDeepEqual(bulbs.map(b => b.color || b.color_temp), kept);
  await tv.until('document.querySelector(\'#lm-mine [data-theme="cozy"]\')?.getAttribute("aria-pressed") === "true"');

  // The room as it is now, kept as a look. It joins the looks on the lights page.
  await focus('#lm-save');
  await key('enter');
  assert.deepEqual(await sent(1), [{ action: 'save' }]);
  await tv.until('document.querySelector("#feedback").textContent === "Saved as Lamps."');

  // Back closes the menu and stays on the lights page. Back again leaves it.
  await key('back');
  await tv.until('document.querySelector("#lamps-menu").hidden');
  assert.equal(await tv.read('document.querySelector(\'[data-panel="livingroom"]\').hidden'), false);
  assert.equal(await at(), 'Every bulb');
  await tv.until('[...document.querySelectorAll("#room-looks button")].some(b => b.textContent.trim() === "Lamps")');
  await key('back');
  await tv.until('document.querySelector(\'[data-panel="livingroom"]\').hidden');
  assert.deepEqual(tv.errors.filter(e => !/favicon/.test(e)), []);
});
