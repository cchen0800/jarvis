// The phone check of Smiski Island: real taps on the phone page (/island) in
// a browser with no window, against a pretend server it starts and stops
// itself. It does every line of part 3 of gameloop/BAR.md:
//
//   - one whole day by taps (news, pep talk, snack, pat, evening, sleep, the
//     next morning), at 320, 375, 430 and 768 wide, light and dark
//   - on every screen: nothing wider than the screen, nothing on top of
//     another thing, every button and every week's row (a summary) at
//     least 44 by 44, short button words
//   - no console error and no failed request
//   - a reload in the middle of a day comes back to the same step
//   - two fast taps on one button send one action
//   - a second person sees their own Smiski and cannot act for the first
//   - the first screen shows in under 1 second
//   - the Story tab: the 26 weeks, and a played day's own lines
//   - the Closet tab: every thing, a roll, its card, Wear, and off again
//   - a pat sends up a heart, a snack shows, a new card slides in (T018)
//   - it blinks; Loading, a failed first view with Try again, Offline, a
//     Story with no days, and no breath or blink with less motion (T018b)
//   - the weekend's vote on the island's Friday, a changed pick, and
//     Sunday's news (M004b)
//   - a picture of every screen in var/island-shots/
//
//   node tools/island_rpa.mjs --gate [--shots DIR]
//
// The server is server.Handler in the dev profile, like gameloop/serve.py,
// on a free port, with the island saved to a file in a temporary folder, so
// it never touches var/island.dev.json or another lane's pretend room. Each
// player is a test player (?as=) on a test clock (?at=), which the server
// takes only in the dev profile from this machine.
//
// It exits 1 when a check fails, and 2 when this machine cannot run it.
import { spawn } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { homedir, tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : undefined; };
const SHOTS = opt('--shots') || join(ROOT, 'var/island-shots');
if (!args.includes('--gate')) {
  console.error('usage: node tools/island_rpa.mjs --gate [--shots DIR]');
  process.exit(2);
}
mkdirSync(SHOTS, {recursive: true});

let chromium;
try { ({ chromium } = await import('playwright')); }
catch {
  const qa = join(homedir(), '.claude/skills/qa/scripts/x.js');
  try { ({ chromium } = createRequire(qa)('playwright')); }
  catch { console.error('Playwright is missing. Install it, or the qa skill, first.'); process.exit(2); }
}

let failed = 0;
const ok = (good, what, extra = '') => {
  if (!good) failed++;
  console.log(`${good ? 'ok  ' : 'FAIL'}  ${what}${extra ? '  (' + extra + ')' : ''}`);
};
const sleep = ms => new Promise(r => setTimeout(r, ms));

// ------------------------------------------------------------------ server
const freePort = () => new Promise((res, rej) => {
  const s = createServer();
  s.unref();
  s.on('error', rej);
  s.listen(0, '127.0.0.1', () => { const {port} = s.address(); s.close(() => res(port)); });
});

const LAUNCH = `
import os, sys
from pathlib import Path
sys.path.insert(0, os.getcwd())
import tests.support  # forces JARVIS_PROFILE=dev
from homectl import config, devmode, island_store
port = int(sys.argv[1])
config.ENV["HOMECTL_PORT"] = str(port)
config.ENV["HOMECTL_TOKEN"] = ""
config.ENV["BURSE_BIN"] = ""
assert devmode.ACTIVE, "the phone check must run in the pretend room"
import server
server.PORT = port
server.ISLAND_STORE = island_store.Store(Path(sys.argv[2]) / "island.dev.json")
server.QuietHTTPServer(("127.0.0.1", port), server.Handler).serve_forever()
`;

const PORT = await freePort();
const DIR = mkdtempSync(join(tmpdir(), 'island-rpa-'));
const BASE = `http://127.0.0.1:${PORT}`;
const srv = spawn(join(ROOT, '.venv/bin/python'), ['-c', LAUNCH, String(PORT), DIR],
                  {cwd: ROOT, stdio: ['ignore', 'ignore', 'pipe']});
let srvLog = '';
srv.stderr.on('data', d => { srvLog = (srvLog + d).slice(-2000); });
const stop = () => { try { srv.kill(); } catch { /* gone */ } rmSync(DIR, {recursive: true, force: true}); };
process.on('exit', stop);

let up = false;
for (let i = 0; i < 60 && !up; i++) {
  try { up = (await fetch(BASE + '/health')).ok; } catch { await sleep(250); }
}
if (!up) { console.error('The pretend server did not start.\n' + srvLog); process.exit(2); }
console.log(`the pretend server is on ${BASE}`);

// ------------------------------------------------------------------ helpers
const AT = {
  morning: '2026-10-09T09:00:00-07:00',
  evening: '2026-10-09T18:00:00-07:00',
  next: '2026-10-10T08:00:00-07:00',
};
const page_url = (who, at) => `${BASE}/island?as=${who}&at=${encodeURIComponent(at)}`;
const state = async (who, at) => (await fetch(`${BASE}/island/state?as=${who}&at=${encodeURIComponent(at)}`)).json();

// What a person sees on one screen: the step, the card and the buttons.
const seen = page => page.evaluate(() => {
  const vis = el => el && !el.hidden && el.offsetParent !== null;
  const t = id => (document.getElementById(id) || {}).textContent || '';
  return {
    first: vis(document.getElementById('first')),
    today: vis(document.getElementById('today')),
    step: t('step-name'), title: t('card-title'), text: t('card-text'), when: t('when'),
    picks: [...document.querySelectorAll('#picks .pick')].map(b => b.textContent),
    acts: [...document.querySelectorAll('#acts .act')].map(b => b.textContent),
    error: vis(document.getElementById('error')) ? t('error') : '',
  };
});

// The layout checks of one screen. Returns a list of faults, empty if none.
const layout = page => page.evaluate(() => {
  const faults = [];
  const W = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > W + 1) faults.push(`the page is ${document.documentElement.scrollWidth} wide on a ${W} screen`);
  const shown = el => {
    if (el.closest('[hidden]')) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
  };
  const name = el => el.id ? '#' + el.id : `${el.tagName.toLowerCase()}.${el.className || ''} "${(el.textContent || '').trim().slice(0, 20)}"`;
  const things = [...document.querySelectorAll('#app button, #app summary, #app input, #app h1, #app h2, #app p, #app canvas, #app label, #who, #when, #step-name, #later, .needs > span')].filter(shown);
  for (const el of things) {
    const r = el.getBoundingClientRect();
    if (r.right > W + 1 || r.left < -1) faults.push(`${name(el)} runs off the screen`);
    if (['BUTTON', 'SUMMARY'].includes(el.tagName) && (r.width < 44 || r.height < 44)) faults.push(`${name(el)} is ${Math.round(r.width)} by ${Math.round(r.height)}`);
    if (el.tagName === 'BUTTON' && el.scrollWidth > el.clientWidth + 1) faults.push(`${name(el)} cuts its words`);
  }
  for (let i = 0; i < things.length; i++) for (let j = i + 1; j < things.length; j++) {
    const a = things[i], b = things[j];
    if (a.contains(b) || b.contains(a)) continue;
    const p = a.getBoundingClientRect(), q = b.getBoundingClientRect();
    const x = Math.min(p.right, q.right) - Math.max(p.left, q.left);
    const y = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
    if (x > 1 && y > 1) faults.push(`${name(a)} and ${name(b)} overlap`);
  }
  // The words on a button: one word or a short noun. A pick's label is its
  // <em>; the line under it is the story's.
  const labels = [...document.querySelectorAll('#app button')].filter(shown)
    .map(b => (b.querySelector('em') || b).textContent.trim());
  for (const l of labels) if (l.split(/\s+/).length > 2) faults.push(`the button "${l}" is more than two words`);
  const text = document.getElementById('app').innerText;
  const NARRATE = /\b(tap|click|press) (here|below|the|a|to)\b|\bbelow\b|\bscroll\b/i;
  if (NARRATE.test(text)) faults.push(`a line tells the player what to do with the page: "${text.match(NARRATE)[0]}"`);
  return faults;
});

// ------------------------------------------------------------------ browser
let browser;
try { browser = await chromium.launch({headless: true}); }
catch (e) { console.error('Playwright has no browser to start: ' + String(e.message).split('\n')[0]); process.exit(2); }

const open = async (width, scheme) => {
  const ctx = await browser.newContext({viewport: {width, height: width >= 768 ? 1024 : 760}, colorScheme: scheme,
                                        deviceScaleFactor: 2, hasTouch: true, isMobile: width < 768});
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()); });
  page.on('pageerror', e => errors.push('page: ' + e.message));
  page.on('requestfailed', r => errors.push(`request failed: ${r.url()} ${r.failure()?.errorText || ''}`));
  page.on('response', r => { if (r.status() >= 400) errors.push(`request ${r.status()}: ${r.url()}`); });
  const posts = [];
  page.on('request', r => { if (r.method() === 'POST') posts.push(r.postData()); });
  return {ctx, page, errors, posts};
};

// Waits for the page to draw a view, after a goto or a tap. After the first
// load, 'networkidle' is already reached and returns at once, so this does
// not wait for a tap's POST: a step that reads the island after a tap waits
// for that answer itself (waitForResponse).
const settle = async page => {
  await page.waitForFunction(() => ['first', 'today', 'story', 'closet'].some(id => !document.getElementById(id).hidden));
  await page.waitForLoadState('networkidle').catch(() => {});
  await sleep(250);
};

// A pressed button shrinks for 140 ms and a new card slides in. The layout
// is measured at rest: this waits for every motion that ends (not the breath,
// and not a heart or a snack, which go once played and are checked after).
const still = page => page.evaluate(() => Promise.all(document.getAnimations()
  .filter(a => Number.isFinite(a.effect?.getComputedTiming().endTime) && !a.effect?.target?.closest?.('.fx'))
  .map(a => a.finished.catch(() => {}))));

// ------------------------------------------------------------------ one whole day
async function wholeDay(width, scheme) {
  const tag = `${width}-${scheme}`;
  const who = `p${width}${scheme[0]}`;
  const {ctx, page, errors} = await open(width, scheme);
  let n = 0;
  const screen = async label => {
    await settle(page);
    const file = join(SHOTS, `${tag}-${String(++n).padStart(2, '0')}-${label}.png`);
    await page.screenshot({path: file, fullPage: true});
    await still(page);
    const faults = await layout(page);
    ok(faults.length === 0, `${tag} ${label}: layout and words`, faults.slice(0, 3).join('; '));
    return seen(page);
  };
  try {
    await page.goto(page_url(who, AT.morning));
    let s = await screen('first');
    ok(s.first, `${tag} the first visit asks for a name and a house`);
    await page.fill('#name', 'Pip');
    await page.locator('#houses .house').first().tap();
    await page.locator('#start').tap();
    s = await screen('news');
    ok(s.today && /Day 1/.test(s.when) && s.title === 'In the night' && s.acts.includes('Read'), `${tag} Start shows the news of day 1`, s.title);

    await page.locator('#acts .act', {hasText: 'Read'}).tap();
    s = await screen('moment');
    ok(s.picks.length === 3, `${tag} Read shows three pep talks`, String(s.picks.length));

    await page.reload();
    const again = await screen('moment-reload');
    ok(again.title === s.title && JSON.stringify(again.picks) === JSON.stringify(s.picks), `${tag} a reload comes back to the same step`);

    await page.locator('#picks .pick').first().tap();
    s = await screen('out');
    ok(await page.evaluate(() => document.getElementById('card').classList.contains('new')), `${tag} the new card slides in (T018)`);
    ok(s.title === 'Out' && s.acts.includes('Snack') && s.acts.includes('Pat'), `${tag} a pep talk sends it out, with Snack and Pat`, s.acts.join(','));

    const food = (await state(who, AT.morning)).smiski.needs.food;
    await page.locator('#acts .act', {hasText: 'Snack'}).tap();
    s = await screen('snack');
    const food2 = (await state(who, AT.morning)).smiski.needs.food;
    ok(food2 > food && !s.error, `${tag} a snack fills food`, `${food} to ${food2}`);
    ok(await page.locator('#me-box .fx.snack').count() === 1, `${tag} the snack shows by your Smiski (T018)`);

    await page.locator('#acts .act', {hasText: 'Pat'}).tap();
    s = await screen('pat');
    ok(!s.error, `${tag} a pat`, s.error);
    ok(await page.locator('#me-box .fx.heart').count() === 1, `${tag} a pat sends up a heart (T018)`);
    await page.waitForTimeout(1400);
    ok(await page.locator('#me-box .fx').count() === 0, `${tag} the heart and the snack go once played (T018)`);

    await page.goto(page_url(who, AT.evening));
    s = await screen('evening');
    ok(s.title === 'How it went' && s.picks.length > 0, `${tag} the evening asks how it went`, s.title);
    await page.locator('#picks .pick').first().tap();
    s = await screen('answer');
    ok(s.acts.includes('Sleep') && s.picks.length === 0, `${tag} an answer leaves Sleep`, s.acts.join(','));
    const heard = (await state(who, AT.evening)).card.answer || {};
    const shown = await page.evaluate(() => ({box: !document.getElementById('card-reply').hidden,
      you: document.getElementById('reply-you').textContent, it: document.getElementById('reply-it').textContent}));
    ok(heard.reply && shown.box && shown.it === heard.reply && shown.you === 'You: ' + heard.you
       && await page.locator(`#me-box .fx.${heard.sign}`).count() === 1,
       `${tag} an answer gets a reply and a sign (F017)`, `${shown.it} / ${heard.reply} / ${heard.sign}`);
    await page.locator('#acts .act', {hasText: 'Sleep'}).tap();
    s = await screen('asleep');
    ok(s.title === 'Asleep', `${tag} Sleep puts it to bed`, s.title);

    // The Closet: a roll costs shells and gives one thing, and Wear puts it on.
    // It is here, on the day's own evening: a tap on the next day would move
    // the one island's clock on for the test players that start after this one.
    const closet = () => page.evaluate(() => ({
      shells: +document.getElementById('shells').textContent, count: document.getElementById('closet-count').textContent,
      things: document.querySelectorAll('#items .thing').length, have: document.querySelectorAll('#items .thing:not(.none)').length,
      on: document.querySelectorAll('#items .thing.on').length, cost: +document.getElementById('roll').textContent.replace(/\D/g, ''),
      off: document.getElementById('roll').disabled, today: !document.getElementById('today').hidden}));
    await page.locator('.tab', {hasText: 'Closet'}).tap();
    await page.waitForSelector('#closet:not([hidden]) .thing');
    await screen('closet');
    const c0 = await closet();
    ok(c0.things >= 100 && c0.have === 0 && !c0.today && !c0.off && c0.cost > 0 && c0.shells >= c0.cost && c0.count === `0 of ${c0.things}`,
       `${tag} the Closet shows every thing, none found yet, and shells for a roll`, JSON.stringify(c0));
    await page.locator('#roll').tap();
    await page.waitForSelector('#reveal:not([hidden])');
    await still(page);
    await page.screenshot({path: join(SHOTS, `${tag}-${String(++n).padStart(2, '0')}-roll.png`)});
    const card = await page.evaluate(() => {
      const r = document.getElementById('prize').getBoundingClientRect(), t = id => document.getElementById(id).textContent;
      return {name: t('reveal-name'), rarity: t('reveal-rarity'), note: t('reveal-note'), wear: !document.getElementById('reveal-wear').hidden,
              fits: r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0 && r.bottom <= innerHeight + 1,
              small: [...document.querySelectorAll('#reveal button')].filter(b => !b.hidden).map(b => b.getBoundingClientRect()).filter(b => b.width < 44 || b.height < 44).length};
    });
    ok(card.name && card.rarity && card.note === 'New' && card.wear && card.fits && card.small === 0,
       `${tag} a roll shows what came out on a card that fits the screen`, JSON.stringify(card));
    await page.locator('#reveal-wear').tap();
    await page.waitForSelector('#items .thing.on');
    await screen('closet-one');
    const c1 = await closet();
    ok(c1.shells === c0.shells - c0.cost && c1.have === 1 && c1.on === 1 && c1.count === `1 of ${c0.things}`
       && await page.evaluate(() => document.getElementById('reveal').hidden),
       `${tag} the roll costs its shells, the thing is in the Closet, and Wear puts it on`, JSON.stringify(c1));
    await page.locator('#items .thing.on').tap();
    await page.waitForFunction(() => !document.querySelector('#items .thing.on'));
    ok((await closet()).have === 1, `${tag} a tap on a thing it wears takes it off`);
    await page.locator('.tab', {hasText: 'Today'}).tap();
    s = await screen('today-after-closet');
    ok(s.today && s.title === 'Asleep', `${tag} Today comes back from the Closet`, s.title);

    await page.goto(page_url(who, AT.next));
    s = await screen('next-morning');
    ok(/Day 2/.test(s.when) && s.title === 'In the night', `${tag} the night runs and day 2 starts with the news`, s.when);

    // The Story tab: the 26 weeks as a path, and day 1's own lines in week 1.
    const path = (await (await fetch(`${BASE}/island/story?as=${who}&at=${encodeURIComponent(AT.next)}`)).json());
    const day1 = path.weeks[0].days[0];
    await page.locator('.tab', {hasText: 'Story'}).tap();
    await page.waitForSelector('#path .week');
    await screen('story');
    const st = await page.evaluate(() => ({
      today: !document.getElementById('today').hidden,
      weeks: [...document.querySelectorAll('#path > .week')].map(w => ({
        cls: w.className, name: w.querySelector('.wk b').textContent,
        days: [...w.querySelectorAll('.day')].map(d => d.innerText)})),
    }));
    ok(st.weeks.length === 26 && !st.today, `${tag} Story shows the 26 weeks in place of Today`, String(st.weeks.length));
    ok(st.weeks[0].cls.includes('done') === false && st.weeks[0].days.length === 1 && /Day 1/i.test(st.weeks[0].days[0] || '')
       && ['pep', 'turn', 'evening', 'answer'].every(k => (st.weeks[0].days[0] || '').includes(day1[k])),
       `${tag} week 1 keeps day 1's own lines`, (st.weeks[0].days[0] || '').slice(0, 60));
    ok(st.weeks.slice(1).every(w => w.cls.includes('later') && w.days.length === 0 && w.name)
       && st.weeks[1].name === path.weeks[1].name,
       `${tag} a week not reached shows its name only`, st.weeks[1]?.name);
    await page.locator('.tab', {hasText: 'Today'}).tap();
    s = await screen('today-again');
    ok(s.today && s.title === 'In the night', `${tag} Today comes back from Story`, s.title);

  } catch (e) {
    ok(false, `${tag} the day stopped`, String(e.message).split('\n')[0]);
  }
  ok(errors.length === 0, `${tag} no console error and no failed request`, errors.slice(0, 3).join('; '));
  await ctx.close();
}

for (const width of [320, 375, 430, 768]) for (const scheme of ['light', 'dark']) await wholeDay(width, scheme);

// ------------------------------------------------------------------ the first screen is quick
{
  const {ctx, page} = await open(375, 'light');
  const t0 = Date.now();
  await page.goto(page_url('quick', AT.morning));
  await page.waitForFunction(() => !document.getElementById('first').hidden || !document.getElementById('today').hidden);
  const ms = Date.now() - t0;
  ok(ms < 1000, 'the first screen shows in under 1 second', `${ms} ms`);
  await ctx.close();
}

// ------------------------------------------------------------------ two fast taps act once
{
  const who = 'twice';
  const {ctx, page, posts} = await open(375, 'light');
  await page.goto(page_url(who, AT.morning));
  await settle(page);
  await page.fill('#name', 'Bo');
  await page.locator('#houses .house').first().tap();
  await page.locator('#start').tap();
  await settle(page);
  await page.locator('#acts .act', {hasText: 'Read'}).tap();
  await settle(page);
  // The pick's POST must be answered before the Snack taps. While it is on
  // its way the page drops a tap, as it should, so a Snack tapped too soon
  // sent nothing, and the pick's own late POST was counted as the Snack's:
  // "1 sent, food 60 to 60" now and then (FL017).
  const answer = action => page.waitForResponse(r => r.request().method() === 'POST' && r.url().includes('/island/act')
    && (!action || (r.request().postData() || '').includes(`"${action}"`)), {timeout: 10000})
    .then(r => r.status(), () => 'none');
  const picked = answer();
  await page.locator('#picks .pick').first().tap();
  ok(await picked === 200, 'the server answers the pick', `status ${await picked}`);
  await settle(page);
  const sent = posts.length;
  const food = (await state(who, AT.morning)).smiski.needs.food;
  // The food is read only once the server has answered the Snack.
  const answered = answer('snack');
  await page.evaluate(() => {
    const b = [...document.querySelectorAll('#acts .act')].find(x => x.textContent === 'Snack');
    b.click(); b.click();
  });
  const reply = await answered;
  ok(reply === 200, 'the server answers the Snack', `status ${reply}`);
  await settle(page);
  const s = await seen(page);
  ok(posts.length - sent === 1, 'two fast taps on Snack send one action', `${posts.length - sent} sent`);
  const food2 = (await state(who, AT.morning)).smiski.needs.food;
  // One snack fills food by SNACK_FOOD, read from the rules so the number
  // keeps one home. "More than before" passed with two snacks counted.
  const rules = readFileSync(join(ROOT, 'homectl/island.py'), 'utf8');
  const one = +rules.match(/^SNACK_FOOD = (\d+)/m)[1], top = +rules.match(/^NEED_MAX = (\d+)/m)[1];
  ok(food2 === Math.min(top, food + one) && !s.error, 'and the snack counts once, with no error', `food ${food} to ${food2}, one snack is ${one}${s.error ? ', ' + s.error : ''}`);
  await page.screenshot({path: join(SHOTS, 'twice-snack.png'), fullPage: true});
  await ctx.close();
}

// ------------------------------------------------------------------ each person has their own Smiski
{
  const {ctx, page} = await open(375, 'light');
  const before = await state('twice', AT.morning);
  await page.goto(page_url('other', AT.morning));
  let s = await seen(page).then(async x => (await settle(page), seen(page)));
  ok(s.first, 'a second person sees their own first visit, not the first Smiski');
  await page.screenshot({path: join(SHOTS, 'other-first.png'), fullPage: true});
  await page.fill('#name', 'Tam');
  await page.locator('#houses .house').first().tap();
  await page.locator('#start').tap();
  await settle(page);
  await page.locator('#acts .act', {hasText: 'Read'}).tap();
  await settle(page);
  s = await seen(page);
  await page.screenshot({path: join(SHOTS, 'other-moment.png'), fullPage: true});
  const after = await state('twice', AT.morning);
  const mine = await state('other', AT.morning);
  ok(mine.smiski && mine.smiski.name === 'Tam', 'the second person plays their own Smiski', mine.smiski?.name);
  ok(JSON.stringify(after.smiski) === JSON.stringify(before.smiski) && after.step === before.step,
     'and nothing they do moves the first Smiski');
  ok(!(mine.houses || []).includes(before.smiski.house) || mine.smiski.house !== before.smiski.house,
     'and they cannot take the first one\'s house');

  // The Friends tab (M003, M003b): the first Smiski is a card with a drawn
  // figure, its step, hearts, what it does now and when it came; the named
  // ones it knows are under it. A roll gives Tam a thing, and Gift sends it.
  await page.locator('.tab', {hasText: 'Closet'}).tap();
  await page.waitForSelector('#closet:not([hidden]) #roll');
  await page.locator('#roll').tap();
  await page.waitForSelector('#reveal:not([hidden])');
  await page.locator('#reveal-done').tap();
  await page.locator('.tab', {hasText: 'Friends'}).tap();
  await page.waitForSelector('#friends-list .friend img.fig[src^="data:image"]');
  await still(page);
  await page.screenshot({path: join(SHOTS, 'other-friends.png'), fullPage: true});
  const friends = await page.evaluate(() => ({
    cards: [...document.querySelectorAll('.friend')].map(li => ({
      name: li.querySelector('.who b').textContent, house: li.querySelector('.who span').textContent,
      about: li.querySelector('.about').textContent, now: li.querySelector('.now').textContent,
      pic: li.querySelector('img.fig').naturalWidth > 0, gift: li.querySelector('.gift').textContent,
      last: li.querySelector('.last').hidden ? null : li.querySelector('.last').textContent,
      off: li.querySelector('.gift').disabled})),
    known: [...document.querySelectorAll('.known')].map(li => li.innerText.replace(/\n/g, ' | ')),
    cut: [...document.querySelectorAll('#friends b, #friends span, #friends .about')].filter(e => e.scrollWidth > e.clientWidth + 1).length,
  }));
  const card = friends.cards.find(c => c.name === before.smiski.name);
  ok(card && card.house === `House ${before.smiski.house}` && card.pic && /♥|♡/.test(card.about)
     && /^(Asleep|Waking|Up|Out|Home|Hiding|Resting) · (Today|Yesterday|\d+ days ago)$/.test(card.now)
     && card.gift === 'Gift' && !card.off,
     'the Friends tab shows the first Smiski drawn, with its step, hearts and what it does now', JSON.stringify(friends.cards));
  // F031: it knows only the ones it has met, so the list is short on day one and matches the rules' answer.
  const rulesFriends = await (await fetch(`${BASE}/island/friends?as=other&at=${encodeURIComponent(AT.morning)}`)).json();
  const named = rulesFriends.named || [];
  // F033: the card's third line is how the friend's last day went, as the rules say it, or nothing before a day.
  // Names repeat (every test player is Pip), so a card is matched to the rules by its house.
  const ruleLastOf = c => (rulesFriends.friends.find(f => `House ${f.house}` === c.house) || {}).last || null;
  const lastMatch = friends.cards.every(c => c.last === ruleLastOf(c) && (c.last === null || (c.last.length > 0 && !c.last.includes('{name}'))));
  const lastLines = friends.cards.filter(c => c.last !== null).length;
  ok(lastMatch && lastLines >= 1 && friends.cards.length > lastLines,
     'and each card says how its last day went, as the rules say it, and nothing before a first day',
     `${lastLines} of ${friends.cards.length} cards have a line, all as the rules say: ${lastMatch}`);
  ok(friends.known.length >= 1 && friends.known.length < 13 && friends.known.length === named.length
     && friends.known.every((k, i) => k.startsWith(named[i].name) && /♥|♡/.test(k)) && friends.cut === 0,
     'and only the named ones it has met, in that order, each with hearts and one line, nothing cut',
     `${friends.known.length} known (the rules say ${named.length}), ${friends.cut} cut`);
  // The card by its exact name: a card's last day line may hold the name inside a word ("Bo" in "box").
  const nameIs = n => page.locator('.friend').filter({has: page.locator('.who b', {hasText: new RegExp(`^${n}$`)})}).first();
  await nameIs(before.smiski.name).locator('.gift').tap();
  await page.waitForSelector('.friend .give .thing');
  const sent = page.waitForResponse(r => r.url().includes('/island/act') && r.request().method() === 'POST');
  await page.locator('.friend .give .thing').first().tap();
  await sent;
  await page.waitForFunction(() => [...document.querySelectorAll('.friend .gift')].some(b => b.textContent === 'Sent'));
  await page.screenshot({path: join(SHOTS, 'other-gift-sent.png'), fullPage: true});
  const gave = (await state('other', AT.morning)).gave;
  ok(gave && gave.to === 'twice' && (await page.locator('.friend .gift', {hasText: 'Sent'}).count()) === 1,
     'Gift sends a thing to the first player, and the button reads Sent', JSON.stringify(gave));
  await ctx.close();
}

// ------------------------------------------------------------------ the blink and the page's states (T018b)
{
  const anim = (page, id, part = null) => page.evaluate(([i, p]) => getComputedStyle(document.getElementById(i), p).animationName, [id, part]);
  const shutSeen = page => page.evaluate(() => /^url\("?data:image\/png/.test(getComputedStyle(document.getElementById('me-box'), '::after').backgroundImage));
  const {ctx, page} = await open(375, 'light');
  // Loading: the first view held back for a moment.
  await page.route('**/island/state*', async r => { await sleep(700); await r.continue(); });
  await page.goto(page_url('states', AT.morning));
  await page.waitForSelector('#status');
  const loading = await page.evaluate(() => !document.getElementById('status').hidden && document.getElementById('status-text').textContent);
  await page.screenshot({path: join(SHOTS, 'state-loading.png'), fullPage: true});
  ok(loading === 'Loading', 'a slow first view says Loading (T018b)', String(loading));
  await settle(page);
  ok(await page.evaluate(() => document.getElementById('status').hidden && !document.getElementById('first').hidden),
     'and Loading goes once the view is drawn (T018b)');
  await page.unroute('**/island/state*');

  // Failed: the server says no, the page says why, and Try again works.
  await page.route('**/island/state*', r => r.fulfill({status: 500, contentType: 'application/json',
                                                       body: JSON.stringify({ok: false, error: 'The island is asleep. Try again.'})}));
  await page.reload();
  await page.waitForSelector('#retry:not([hidden])');
  const failedText = await page.textContent('#status-text');
  await page.screenshot({path: join(SHOTS, 'state-failed.png'), fullPage: true});
  ok(failedText === 'The island is asleep. Try again.', 'a failed first view says why, with Try again (T018b)', failedText);
  await page.unroute('**/island/state*');
  await page.locator('#retry').tap();
  await settle(page);
  ok(await page.evaluate(() => document.getElementById('status').hidden && !document.getElementById('first').hidden),
     'and Try again draws the view (T018b)');

  // Offline: a pill at the top, gone when the network comes back.
  await ctx.setOffline(true);
  await page.waitForSelector('#offline:not([hidden])', {timeout: 2000}).catch(() => {});
  const off = await page.evaluate(() => !document.getElementById('offline').hidden);
  await page.screenshot({path: join(SHOTS, 'state-offline.png'), fullPage: true});
  ok(off, 'no network shows Offline (T018b)');
  await ctx.setOffline(false);
  await page.waitForSelector('#offline', {state: 'hidden', timeout: 2000}).catch(() => {});
  ok(await page.evaluate(() => document.getElementById('offline').hidden), 'and Offline goes when the network is back (T018b)');

  // Nothing yet: Story before the first evening has no days.
  await page.fill('#name', 'Pip');
  await page.locator('#houses .house').first().tap();
  await page.locator('#start').tap();
  await settle(page);
  await page.waitForTimeout(300);
  const blink = await anim(page, 'me-box', '::after');
  ok(/blink/.test(blink) && await shutSeen(page), 'your Smiski blinks: eyes shut painted, and shown now and then (T018b)', blink);
  await page.locator('.tab', {hasText: 'Story'}).tap();
  await page.waitForSelector('#path .week');
  await page.screenshot({path: join(SHOTS, 'state-empty.png'), fullPage: true});
  ok(await page.evaluate(() => !document.getElementById('story-empty').hidden), 'a Story with no days says No days yet (T018b)');
  await ctx.close();

  // Less motion: no breath and no blink.
  const calm = await browser.newContext({viewport: {width: 375, height: 760}, reducedMotion: 'reduce', deviceScaleFactor: 2});
  const p2 = await calm.newPage();
  await p2.goto(page_url('states', AT.morning));
  await settle(p2);
  ok(await anim(p2, 'me-box', '::after') === 'none' && await anim(p2, 'me') === 'none',
     'a phone set to less motion gets no breath and no blink (T018b)');
  await calm.close();
}

// The eyes shut, held still for a picture: the blink's other half.
{
  const {ctx, page} = await open(375, 'light');
  await page.goto(page_url('states', AT.morning));
  await settle(page);
  await page.addStyleTag({content: '.me::after { animation: none !important; opacity: 1 !important; }'});
  await sleep(300);
  await page.locator('#me-box').screenshot({path: join(SHOTS, 'state-blink.png')});
  await ctx.close();
}

// ------------------------------------------------------------------ the weekend's vote (M004b)
// The island's week is its first player's by id (there is no owner here), so
// a player "aday", first by id, plays four days through the door and opens
// the page on its Friday: three picks under Today, a tap fills Picnic, a tap
// on Film changes it. Then it plays Friday and Saturday, and Sunday's news
// says what happened and names it.
{
  const who = 'aday';
  const day = (d, h = 9) => `2026-10-${String(d).padStart(2, '0')}T${String(h).padStart(2, '0')}:00:00-07:00`;
  const door = async (at, body) => (await fetch(`${BASE}/island/act?as=${who}&at=${encodeURIComponent(at)}`,
    {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Jarvis-Remote': '1'}, body: JSON.stringify(body)})).json();
  // Day 1 is October 10, the morning after the whole days above; day 5, the
  // Friday, is October 14.
  const playDay = async d => {
    const v = await door(day(d), {action: 'read'});
    return door(day(d), {action: 'pep', tone: v.picks[0].tone});
  };
  const first = await state(who, day(10));
  const started = await door(day(10), {action: 'start', name: 'Ada', house: first.houses[0]});
  let played = started.ok;
  for (let d = 10; d < 14 && played; d++) played = (await playDay(d)).ok;
  ok(played && (await state(who, day(14))).vote?.mine === null, 'a player first by id plays four days to the island\'s Friday');

  const {ctx, page, errors} = await open(375, 'light');
  const votes = () => page.evaluate(() => ({
    shown: !document.getElementById('vote').hidden,
    picks: [...document.querySelectorAll('#vote-picks .act')].map(b => b.textContent),
    on: [...document.querySelectorAll('#vote-picks .act.on')].map(b => b.textContent),
    pressed: [...document.querySelectorAll('#vote-picks .act[aria-pressed="true"]')].map(b => b.textContent),
    line: document.getElementById('card-weekend').hidden ? '' : document.getElementById('card-weekend').textContent,
  }));
  const voted = () => page.waitForResponse(r => r.request().method() === 'POST' && r.url().includes('/island/act')
    && (r.request().postData() || '').includes('"vote"'), {timeout: 10000}).then(r => r.status(), () => 'none');
  try {
    await page.goto(page_url(who, day(14)));
    await settle(page);
    await page.screenshot({path: join(SHOTS, 'vote-friday.png'), fullPage: true});
    let v = await votes();
    ok(v.shown && JSON.stringify(v.picks) === '["Picnic","Film","Fishing"]' && v.on.length === 0,
       'Friday shows three picks for Sunday under Today, none chosen', JSON.stringify(v));
    const faults = await layout(page);
    ok(faults.length === 0, 'the vote lays out clean', faults.slice(0, 3).join('; '));
    let sent = voted();
    await page.locator('#vote-picks .act', {hasText: 'Picnic'}).tap();
    ok(await sent === 200, 'the server takes the vote');
    await settle(page);
    await still(page);
    await page.screenshot({path: join(SHOTS, 'vote-picnic.png'), fullPage: true});
    v = await votes();
    const mine = (await state(who, day(14))).vote?.mine;
    ok(JSON.stringify(v.on) === '["Picnic"]' && JSON.stringify(v.pressed) === '["Picnic"]' && mine === 'picnic',
       'a tap on Picnic fills it, and the island holds the vote', `${JSON.stringify(v.on)}, mine ${mine}`);
    sent = voted();
    await page.locator('#vote-picks .act', {hasText: 'Film'}).tap();
    await sent;
    await settle(page);
    v = await votes();
    ok(JSON.stringify(v.on) === '["Film"]' && (await state(who, day(14))).vote?.mine === 'film',
       'a tap on Film changes the pick', JSON.stringify(v.on));
    sent = voted();
    await page.locator('#vote-picks .act', {hasText: 'Picnic'}).tap();
    await sent;

    played = true;
    for (const d of [14, 15]) played = played && (await playDay(d)).ok;
    const sunday = await state(who, day(16));
    await page.goto(page_url(who, day(16)));
    await settle(page);
    await page.screenshot({path: join(SHOTS, 'vote-sunday.png'), fullPage: true});
    v = await votes();
    ok(played && !v.shown && sunday.vote === null && v.line === sunday.card.weekend
       && /^The island had a picnic by the windmill\. Ada came\.$/.test(v.line),
       'Sunday closes the vote and the news says what happened and who came', v.line || JSON.stringify(sunday.card));
    ok((await layout(page)).length === 0, 'Sunday\'s news lays out clean', (await layout(page)).join('; '));
  } catch (e) {
    ok(false, 'the vote stopped', String(e.message).split('\n')[0]);
  }
  ok(errors.length === 0, 'the vote: no console error and no failed request', errors.slice(0, 3).join('; '));
  await ctx.close();
}

// ------------------------------------------------------------------ the play-back
// The last check, since it puts a whole played game in the island file: a
// player "fin" with all 180 days, on the morning of day 181 (T068b).
{
  // Before the feast there is no play-back button.
  {
    const {ctx, page} = await open(375, 'light');
    await page.goto(page_url('states', AT.morning));
    await settle(page);
    await page.locator('.tab', {hasText: 'Story'}).tap();
    await page.waitForSelector('#path .week');
    await sleep(200);
    ok(await page.evaluate(() => document.getElementById('replay').hidden), 'before the feast Story has no play-back');
    await ctx.close();
  }
  const SEED = `
import json, sys
sys.path.insert(0, '.')
from tests.test_island_own_way import play
isl = play('silly', 'laugh', 180)
isl['players']['fin'] = isl['players'].pop('owner')
open(sys.argv[1], 'w').write(json.dumps(isl))
`;
  const {spawnSync} = await import('node:child_process');
  const seeded = spawnSync(join(ROOT, '.venv/bin/python'), ['-c', SEED, join(DIR, 'island.dev.json')], {cwd: ROOT, encoding: 'utf8'});
  ok(seeded.status === 0, 'a whole game of 180 days is ready to play back', (seeded.stderr || '').slice(-200));
  const DAY181 = '2027-04-07T09:00:00-07:00';
  const back = await (await fetch(`${BASE}/island/playback?as=fin&at=${encodeURIComponent(DAY181)}`)).json();
  ok(back.ready && back.scenes.length > 5, 'on day 181 the play-back is ready', `${back.scenes?.length} scenes`);
  for (const scheme of ['light', 'dark']) {
    const tag = `playback-375-${scheme}`;
    const {ctx, page, errors} = await open(375, scheme);
    try {
      await page.goto(page_url('fin', DAY181));
      await settle(page);
      await page.locator('.tab', {hasText: 'Story'}).tap();
      await page.waitForSelector('#replay:not([hidden])', {timeout: 3000});
      await sleep(400);
      await page.screenshot({path: join(SHOTS, `${tag}-story.png`)});
      // Only the new row is measured here: closed weeks still report boxes
      // in Chrome, so the whole Story cannot be measured with all 26 played.
      const row = await page.evaluate(() => {
        const r = document.getElementById('replay').getBoundingClientRect();
        return {w: r.width, h: r.height, left: r.left, right: r.right, W: document.documentElement.clientWidth};
      });
      ok(row.h >= 44 && row.left >= 0 && row.right <= row.W, `${tag} the play-back row is big enough to tap and fits`, JSON.stringify(row));
      await page.locator('#replay').tap();
      await page.waitForSelector('#film:not([hidden])');
      await sleep(400);
      const at = () => page.evaluate(() => ({title: document.getElementById('scene-title').textContent,
        day: document.getElementById('scene-day').textContent, text: document.getElementById('scene-text').textContent,
        lines: document.querySelectorAll('#scene-lines li').length,
        bars: document.querySelectorAll('#film-bars i').length, now: [...document.querySelectorAll('#film-bars i')].findIndex(b => b.className === 'now')}));
      let s = await at();
      await page.screenshot({path: join(SHOTS, `${tag}-first.png`)});
      ok(s.title === 'The first day' && s.day === 'Day 1' && s.text === back.scenes[0].text && s.bars === back.scenes.length,
         `${tag} it opens on day 1 with a bar for each scene`, JSON.stringify(s));
      const faults = await layout(page);
      ok(faults.length === 0, `${tag} a scene lays out clean`, faults.join('; '));
      // It goes on by itself after the scene's seconds.
      await sleep(back.scenes[0].seconds * 1000 + 600);
      s = await at();
      ok(s.now === 1 && s.day === 'Day ' + back.scenes[1].day, `${tag} the next scene comes after ${back.scenes[0].seconds} seconds`, JSON.stringify(s));
      // A tap goes on: tap through to the speech.
      const speech = back.scenes.findIndex(x => x.kind === 'speech');
      for (let n = 0; n < back.scenes.length && (await at()).now < speech; n++) await page.locator('#scene').tap();
      await sleep(400);
      s = await at();
      await page.screenshot({path: join(SHOTS, `${tag}-speech.png`)});
      ok(s.title === 'The speech' && s.lines === back.scenes[speech].lines.length && s.lines > 0,
         `${tag} a tap goes on, and the speech shows your own lines`, JSON.stringify(s));
      ok((await layout(page)).length === 0, `${tag} the speech lays out clean`, (await layout(page)).join('; '));
      await page.locator('#scene').tap();
      await sleep(400);
      await page.screenshot({path: join(SHOTS, `${tag}-last.png`)});
      if (await page.locator('#film').isVisible()) await page.locator('#scene').tap();
      ok(await page.evaluate(() => document.getElementById('film').hidden && !document.getElementById('story').hidden),
         `${tag} after the last scene the Story is back`);
      await page.locator('#replay').tap();
      await page.locator('#film-close').tap();
      ok(await page.evaluate(() => document.getElementById('film').hidden && !document.getElementById('tabs').hidden),
         `${tag} Close stops it`);
      // The phone comes back online while a scene plays: the scene keeps the
      // screen, and the Story does not draw itself under it.
      await page.locator('#replay').tap();
      await page.waitForSelector('#film:not([hidden])');
      await page.evaluate(() => dispatchEvent(new Event('online')));
      await sleep(800);
      const both = await page.evaluate(() => ({film: !document.getElementById('film').hidden,
        story: !document.getElementById('story').hidden, now: document.querySelector('#film-bars i.now') ? 1 : 0}));
      ok(both.film && !both.story && both.now === 1, `${tag} back online, the scene keeps the screen`, JSON.stringify(both));
      await page.locator('#film-close').tap();
    } catch (e) {
      ok(false, `${tag} the play-back stopped`, String(e.message).split('\n')[0]);
    }
    ok(errors.length === 0, `${tag} no console error and no failed request`, errors.slice(0, 3).join('; '));
    await ctx.close();
  }
}

await browser.close();
console.log(`pictures: ${SHOTS}`);
console.log(failed ? `${failed} check(s) failed` : 'all clear');
process.exit(failed ? 1 : 0);
