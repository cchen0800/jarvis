// Which episode of a show is on (tvos/media.js, episode). Chris, 2026-12-21:
// "for any app playing episodes like Netflix, HBO Max, can you display
// metadata about the actual episode number". The pages here are pretend, with
// the marks and the words each real site uses.
import test from 'node:test';
import assert from 'node:assert/strict';
import { mediaScript } from '../browser.mjs';

const leaf = t => ({innerText: t, textContent: t, children: [], getAttribute: () => null});
const box = (...kids) => {
  const n = {children: kids, innerText: kids.map(k => k.innerText).join(' '), getAttribute: () => null};
  kids.forEach(k => {k.parentElement = n;});
  return n;
};
function page(url, {title = '', media = null, by = {}, length = 1400, fetch, ld = [], any = []} = {}) {
  const at = new URL(url);
  const location = {hostname: at.hostname, pathname: at.pathname, search: at.search, hash: '', href: url};
  const v = {tagName: 'VIDEO', readyState: 4, currentTime: 60, duration: length, paused: false, muted: false, textTracks: [], currentSrc: 'blob:1',
    getBoundingClientRect: () => ({left: 0, top: 0, width: 1920, height: 1080, right: 1920, bottom: 1080})};
  const session = {metadata: media}, window = {fetch};
  const document = {title, querySelector: q => q.split(', ').map(k => by[k]).find(Boolean) || null,
    querySelectorAll: q => q === 'video, audio' ? [v] : q.includes('*="metadata" i]') ? any : q.includes('ld+json') ? ld.map(x => ({textContent: JSON.stringify(x)}))
      : q.split(', ').map(k => by[k]).filter(Boolean)};
  const fn = new Function('location', 'document', 'navigator', 'window', 'innerWidth', 'innerHeight', 'getComputedStyle', 'return (' + mediaScript() + ')')(
    location, document, {mediaSession: session}, window, 1920, 1080, () => ({display: 'block', visibility: 'visible', opacity: '1'}));
  return {read: () => fn('status', {}).episode, by, v, session, location, document, window};
}
const tick = () => new Promise(r => setTimeout(r, 5));
const answers = (body, seen = []) => async (url, how) => {seen.push([url, how]); return {ok: true, json: async () => body};};

test('Netflix: its own data names the season, and is asked for once', async () => {
  const seen = [], p = page('https://www.netflix.com/watch/70302158', {title: 'Netflix', fetch: answers({video: {type: 'show', title: 'Sword Art Online',
    seasons: [{seq: 1, episodes: [{id: 70302157, seq: 1, title: 'The World of Swords'}, {id: 70302158, seq: 2, title: 'Beater'}]}]}}, seen)});
  assert.equal(p.read(), null);
  await tick();
  assert.deepEqual(p.read(), {show: 'Sword Art Online', season: 1, number: 2, name: 'Beater'});
  p.read();
  assert.equal(seen.length, 1);
  assert.match(seen[0][0], /movieid=70302158$/);
});

test('Netflix: with no data, the words over the video do, and stay when they fade', async () => {
  const by = {'[data-uia="video-title"]': box(leaf('Banana Fish'), leaf('E1'), leaf('In Another Country')), '[data-uia="video-title"] h4': leaf('Banana Fish')};
  const p = page('https://www.netflix.com/watch/81218606', {title: 'Netflix', by, fetch: async () => ({ok: false})});
  const want = {season: null, number: 1, name: 'In Another Country', show: 'Banana Fish'};
  assert.deepEqual(p.read(), want);
  await tick();
  delete by['[data-uia="video-title"]'];
  assert.deepEqual(p.read(), want);
  p.location.pathname = '/watch/1';                       // another title: forgotten
  assert.equal(p.read(), null);
});

const HBO = {included: [{id: 's', type: 'show', attributes: {name: 'The Big Bang Theory'}},
  {id: 'v', type: 'video', attributes: {alternateId: 'aa-1', videoType: 'EPISODE', seasonNumber: 3, episodeNumber: 4, name: 'The Pirate Solution'},
    relationships: {show: {data: {id: 's'}}}}]};
test('HBO Max: its own data, and never the last title while the address lags', async () => {
  const p = page('https://www.hbomax.com/video/watch/aa-1', {media: {title: 'The Big Bang Theory'}, fetch: answers(HBO)});
  p.read(); await tick();
  assert.deepEqual(p.read(), {show: 'The Big Bang Theory', season: 3, number: 4, name: 'The Pirate Solution'});
  p.session.metadata = {title: 'Meet the Parents'};
  assert.equal(p.read(), null);
});

test('HBO Max: the words beside the title stand in when the data is refused', () => {
  const show = leaf('Nathan for You');
  box(show, box(leaf('S2 E3'), leaf('Souvenir Shop')));
  const p = page('https://www.hbomax.com/video/watch/bb', {media: {title: 'Nathan for You'}, by: {'[data-testid="player-ux-asset-title"]': show}, fetch: async () => ({ok: false})});
  assert.deepEqual(p.read(), {season: 2, number: 3, name: 'Souvenir Shop', show: 'Nathan for You'});
});

test('a film has no episode, and a refusal is not asked again at once', async () => {
  let n = 0;
  const p = page('https://www.hbomax.com/video/watch/cc', {title: 'Elf', media: {title: 'Elf'}, fetch: async () => {n++; return {ok: false};}});
  for (let i = 0; i < 4; i++) {assert.equal(p.read(), null); await tick();}
  assert.equal(n, 1);
});

for (const [name, url, by, want] of [
  ['Hulu', 'https://www.hulu.com/watch/1', {'.PlayerMetadata__titleText': leaf('The Bear'), '.PlayerMetadata__subTitle': leaf('S1 E2- Hands • TV-MA')}, ['The Bear', 1, 2, 'Hands']],
  ['Peacock', 'https://www.peacocktv.com/watch/playback/vod/_/1', {'[data-testid="pff-metadata-title"]': leaf('All Her Fault'), '[data-testid="pff-additional-metadata"]': box(leaf('S1 E8'), leaf('Episode 8'), leaf('TVMA'))}, ['All Her Fault', 1, 8, 'Episode 8']],
  ['Peacock with no name', 'https://www.peacocktv.com/watch/playback/vod/_/1', {'[data-testid="pff-metadata-title"]': leaf('The Office'), '[data-testid="pff-additional-metadata"]': box(leaf('S2 E1'), leaf('TVPG'))}, ['The Office', 2, 1, '']],
  ['Prime Video', 'https://www.primevideo.com/detail/1', {'.atvwebplayersdk-title-text': leaf('Fallout'), '.atvwebplayersdk-subtitle-text': leaf('Season 1, Ep. 2 The Target')}, ['Fallout', 1, 2, 'The Target']],
  ['Apple TV', 'https://tv.apple.com/us/show/pachinko/1', {'.video-metadata .title': leaf('Pachinko'), '.video-metadata .subtitle-text': leaf('S1, E2 · Chapter Two')}, ['Pachinko', 1, 2, 'Chapter Two']],
]) test(name + ': the words over the video', () => {
  const e = page(url, {by}).read();
  assert.deepEqual([e.show, e.season, e.number, e.name], want);
});

test('Disney+: the player says it', () => {
  const by = {'disney-web-player': {mediaPlayer: {mediaPlaybackCriteria: {metadata: {title: {text: 'Andor'}, subtitle: {text: 'S1:E3 Reckoning'}}}}}};
  assert.deepEqual(page('https://www.disneyplus.com/play/1', {by}).read(), {season: 1, number: 3, name: 'Reckoning', show: 'Andor'});
});

test('Paramount+ and Crunchyroll: the page describes its own episode, never the last one', () => {
  const ld = [{'@type': 'TVEpisode', url: 'https://www.paramountplus.com/shows/video/x1/', name: 'Pilot', episodeNumber: '1', partOfSeason: {seasonNumber: '2'}, partOfSeries: {name: 'Evil'}}];
  assert.deepEqual(page('https://www.paramountplus.com/shows/video/x1/', {ld}).read(), {show: 'Evil', season: 2, number: 1, name: 'Pilot'});
  assert.equal(page('https://www.paramountplus.com/shows/video/x2/', {ld, title: 'Another'}).read(), null);
});

test('any other site: its own title, when that says S1 E2', () => {
  assert.deepEqual(page('https://tubitv.com/tv-shows/1', {title: 'Merlin - S01:E02 - Valiant'}).read(), {season: 1, number: 2, name: 'Valiant', show: 'Merlin'});
  assert.equal(page('https://tubitv.com/movies/1', {title: 'Heat (1995)'}).read(), null);
});

test('the last episode\'s words wait when the next one has begun', () => {
  const by = {'[data-testid="metadata-title"]': leaf('The Office'), '[data-testid="metadata-description"]': leaf('S2 E1 The Dundies')};
  const p = page('https://www.peacocktv.com/watch/playback/vod/_/1', {by});
  assert.equal(p.read().number, 1);
  p.location.pathname = '/watch/playback/vod/_/2'; p.v.duration = 1290;
  assert.equal(p.read(), null);
  by['[data-testid="metadata-description"]'] = leaf('S2 E2 Sexual Harassment');
  assert.equal(p.read().number, 2);
});

test('YouTube is left alone, and "Next episode" is about another one', () => {
  assert.equal(page('https://www.youtube.com/watch?v=abcdefghijk', {title: 'Pod S1 E2 - YouTube'}).read(), null);
  const by = {'.PlayerMetadata__titleText': leaf('The Bear'), '.PlayerMetadata__subTitle': leaf('Next episode: S1 E3')};
  assert.equal(page('https://www.hulu.com/watch/1', {by}).read(), null);
});

test('a site that renamed its boxes: labels that agree are believed, a list is not', () => {
  const url = 'https://www.hulu.com/watch/9';
  assert.deepEqual(page(url, {any: [box(leaf('The Bear'), leaf('S1 E2')), box(leaf('S1 E2'), leaf('Hands'))]}).read(), {season: 1, number: 2, name: 'Hands', show: ''});
  assert.equal(page(url, {any: [leaf('S1 E1 System'), leaf('S1 E2 Hands'), leaf('S1 E3 Brigade')]}).read(), null);
});
