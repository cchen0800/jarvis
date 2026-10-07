// The phone check of Smiski Island: real taps on the phone page (/island) in
// a browser with no window, against a pretend server it starts and stops
// itself. It does every line of part 3 of gameloop/BAR.md:
//
//   - one whole day by taps (news, pep talk, snack, pat, evening, sleep, the
//     next morning), at 320, 375, 430 and 768 wide, light and dark
//   - on every screen: nothing wider than the screen, nothing on top of
//     another thing, every button at least 44 by 44, short button words
//   - no console error and no failed request
//   - a reload in the middle of a day comes back to the same step
//   - two fast taps on one button send one action
//   - a second person sees their own Smiski and cannot act for the first
//   - the first screen shows in under 1 second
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
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs';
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
  const things = [...document.querySelectorAll('#app button, #app input, #app h1, #app h2, #app p, #app canvas, #app label, #who, #when, #step-name, #later, .needs > span')].filter(shown);
  for (const el of things) {
    const r = el.getBoundingClientRect();
    if (r.right > W + 1 || r.left < -1) faults.push(`${name(el)} runs off the screen`);
    if (el.tagName === 'BUTTON' && (r.width < 44 || r.height < 44)) faults.push(`${name(el)} is ${Math.round(r.width)} by ${Math.round(r.height)}`);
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

// Waits for the page to draw a view, after a goto or a tap.
const settle = async page => {
  await page.waitForFunction(() => !document.getElementById('first').hidden || !document.getElementById('today').hidden);
  await page.waitForLoadState('networkidle').catch(() => {});
  await sleep(250);
};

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
    ok(s.title === 'Out' && s.acts.includes('Snack') && s.acts.includes('Pat'), `${tag} a pep talk sends it out, with Snack and Pat`, s.acts.join(','));

    const food = (await state(who, AT.morning)).smiski.needs.food;
    await page.locator('#acts .act', {hasText: 'Snack'}).tap();
    s = await screen('snack');
    const food2 = (await state(who, AT.morning)).smiski.needs.food;
    ok(food2 > food && !s.error, `${tag} a snack fills food`, `${food} to ${food2}`);

    await page.locator('#acts .act', {hasText: 'Pat'}).tap();
    s = await screen('pat');
    ok(!s.error, `${tag} a pat`, s.error);

    await page.goto(page_url(who, AT.evening));
    s = await screen('evening');
    ok(s.title === 'How it went' && s.picks.length > 0, `${tag} the evening asks how it went`, s.title);
    await page.locator('#picks .pick').first().tap();
    s = await screen('answer');
    ok(s.acts.includes('Sleep') && s.picks.length === 0, `${tag} an answer leaves Sleep`, s.acts.join(','));
    await page.locator('#acts .act', {hasText: 'Sleep'}).tap();
    s = await screen('asleep');
    ok(s.title === 'Asleep', `${tag} Sleep puts it to bed`, s.title);

    await page.goto(page_url(who, AT.next));
    s = await screen('next-morning');
    ok(/Day 2/.test(s.when) && s.title === 'In the night', `${tag} the night runs and day 2 starts with the news`, s.when);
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
  await page.locator('#picks .pick').first().tap();
  await settle(page);
  const sent = posts.length;
  const food = (await state(who, AT.morning)).smiski.needs.food;
  await page.evaluate(() => {
    const b = [...document.querySelectorAll('#acts .act')].find(x => x.textContent === 'Snack');
    b.click(); b.click();
  });
  await settle(page);
  const s = await seen(page);
  ok(posts.length - sent === 1, 'two fast taps on Snack send one action', `${posts.length - sent} sent`);
  const food2 = (await state(who, AT.morning)).smiski.needs.food;
  ok(food2 > food && !s.error, 'and the snack counts once, with no error', `food ${food} to ${food2}${s.error ? ', ' + s.error : ''}`);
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
  await ctx.close();
}

await browser.close();
console.log(`pictures: ${SHOTS}`);
console.log(failed ? `${failed} check(s) failed` : 'all clear');
process.exit(failed ? 1 : 0);
