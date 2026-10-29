import { readFileSync, existsSync } from 'node:fs';

// The one app list both TVs share (tvos/apps.json). Public service entry
// points, never arbitrary URLs supplied by a remote.
const sharedFile=new URL('../tvos/apps.json',import.meta.url);
// A standalone P3 package carries the same catalogue beside this module.
const shared=JSON.parse(readFileSync(existsSync(sharedFile)?sharedFile:new URL('./apps.json',import.meta.url),'utf8'));
// An app with `rooms` is only in those rooms. Teams is the bedroom's only:
// this room is shared, and a call is his.
export const catalog=shared.apps.filter(s=>!s.rooms || s.rooms.includes('living'));
export const groups=shared.groups.filter(g=>catalog.some(s=>s.group===g.id));

const norm = text => text.toLowerCase().replace(/\+/g,' plus ').replace(/[^a-z0-9]+/g,' ').trim();
const ASK = '^(?:hey jarvis[, ]+|jarvis[, ]+)?';
const escape = text => text.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
// Every name the app goes by, as one pattern over the raw text, so the words
// searched for keep their own spelling ("jazz & bossa nova").
const aliasPattern = service => '(?:' + [...new Set([service.name,...(service.aliases || [])])].sort((a,b)=>b.length-a.length)
  .map(name => escape(name).replace(/\\\+/g,'(?:\\+|\\s*plus)').replace(/ /g,'\\s+')).join('|') + ')';
// "Find X on Netflix", "search Netflix for X", "look up X on Hulu".
export function searchWords(text, service) {
  const alias = aliasPattern(service), tail = '[.!?]?\\s*$';
  const found = text.trim().match(new RegExp(ASK + '(?:find|search(?: for)?|look up|play|watch)\\s+(.+?)\\s+on\\s+(?:the\\s+)?' + alias + tail,'i'))
    || text.trim().match(new RegExp(ASK + 'search\\s+(?:the\\s+)?' + alias + '\\s+for\\s+(.+?)' + tail,'i'));
  return found ? found[1].trim() : null;
}
// The app's own search page for these words. The template lives in apps.json,
// so a remote names an app and some words, never an address.
export function searchUrl(service, query) { return service.search.replace('{q}', encodeURIComponent(query)); }

export function command(text) {
  if (typeof text !== 'string' || !text.trim() || text.length > 500) throw new Error('Enter a short request.');
  const normalized = norm(text);
  if (/^(?:jarvis )?(?:go |take me )?(?:back )?home$/.test(normalized)) return {type:'home'};
  if (/^pause$|^play$|^play pause$/.test(normalized)) return {type:'key', key:'play_pause'};
  const candidates = catalog.flatMap(service => [service.name, ...(service.aliases || [])]
    .map(alias => ({service, alias:norm(alias)})))
    .sort((a,b) => b.alias.length - a.alias.length);
  const match = candidates.find(item => (' '+normalized+' ').includes(' '+item.alias+' '));
  if (!match) throw new Error('Try “Open HBO Max”, “Go home”, or “Find Severance on Netflix”.');
  const words = searchWords(text, match.service);
  if (words) {
    if (!match.service.search) throw new Error(match.service.name+' has no search page. Try “Open '+match.service.name+'”.');
    return {type:'launch', service:match.service.id, query:words};
  }
  // Avoid launching a service merely mentioned in an unsupported request.
  if (!/^(?:hey jarvis |jarvis )?(?:open|launch|start|watch|put on)\b/.test(normalized))
    throw new Error('I can open apps and search inside them. Try “Open '+match.service.name+'”.');
  return {type:'launch', service:match.service.id};
}
