import { readFileSync, existsSync } from 'node:fs';

// The one app list both TVs share (tvos/apps.json). Public service entry
// points, never arbitrary URLs supplied by a remote.
const sharedFile=new URL('../tvos/apps.json',import.meta.url);
// A standalone P3 package carries the same catalogue beside this module.
const shared=JSON.parse(readFileSync(existsSync(sharedFile)?sharedFile:new URL('./apps.json',import.meta.url),'utf8'));
export const groups=shared.groups;
export const catalog=shared.apps;

export function command(text) {
  if (typeof text !== 'string' || !text.trim() || text.length > 500) throw new Error('Enter a short request.');
  const normalized = text.toLowerCase().replace(/\+/g,' plus ').replace(/[^a-z0-9]+/g,' ').trim();
  if (/^(?:jarvis )?(?:go |take me )?(?:back )?home$/.test(normalized)) return {type:'home'};
  if (/^pause$|^play$|^play pause$/.test(normalized)) return {type:'key', key:'play_pause'};
  const candidates = catalog.flatMap(service => [service.name, ...(service.aliases || [])]
    .map(alias => ({service, alias:alias.toLowerCase().replace(/\+/g,' plus ').replace(/[^a-z0-9]+/g,' ').trim()})))
    .sort((a,b) => b.alias.length - a.alias.length);
  const match = candidates.find(item => (' '+normalized+' ').includes(' '+item.alias+' '));
  if (!match) throw new Error('Try “Open HBO Max”, “Go home”, or “Find jazz on YouTube”.');
  if (match.service.id === 'youtube') {
    const search = text.match(/^(?:hey jarvis[, ]+|jarvis[, ]+)?(?:find|search(?: for)?|play)\s+(.+?)\s+on\s+youtube[.!?]?$/i);
    if (search) return {type:'launch', service:'youtube', query:search[1]};
  }
  // Avoid launching a service merely mentioned in an unsupported request.
  if (!/^(?:hey jarvis |jarvis )?(?:open|launch|start|watch|put on)\b/.test(normalized))
    throw new Error('I can open services and search YouTube. Try “Open '+match.service.name+'”.');
  return {type:'launch', service:match.service.id};
}
