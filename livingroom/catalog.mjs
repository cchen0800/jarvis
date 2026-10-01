// Public service entry points, never arbitrary URLs supplied by a remote.
export const catalog = [
  { id:'netflix', name:'Netflix', url:'https://www.netflix.com/', group:'main' },
  { id:'hulu', name:'Hulu', url:'https://www.hulu.com/', group:'main' },
  { id:'youtube', name:'YouTube', url:'https://www.youtube.com/', group:'main' },
  { id:'hbo', name:'HBO Max', url:'https://www.hbomax.com/', group:'main', aliases:['hbo','max'] },
  { id:'disney', name:'Disney+', url:'https://www.disneyplus.com/', group:'main', aliases:['disney','disney plus'] },
  { id:'prime', name:'Prime Video', url:'https://www.primevideo.com/', group:'main', aliases:['amazon prime','prime'] },
  { id:'apple', name:'Apple TV', url:'https://tv.apple.com/', group:'main', aliases:['apple tv plus'] },
  { id:'paramount', name:'Paramount+', url:'https://www.paramountplus.com/', group:'main', aliases:['paramount','paramount plus'] },
  { id:'peacock', name:'Peacock', url:'https://www.peacocktv.com/', group:'main' },
  { id:'crunchyroll', name:'Crunchyroll', url:'https://www.crunchyroll.com/', group:'more' },
  { id:'starz', name:'STARZ', url:'https://www.starz.com/', group:'more' },
  { id:'amc', name:'AMC+', url:'https://www.amcplus.com/', group:'more', aliases:['amc','amc plus'] },
  { id:'discovery', name:'discovery+', url:'https://www.discoveryplus.com/', group:'more', aliases:['discovery','discovery plus'] },
  { id:'mgm', name:'MGM+', url:'https://www.mgmplus.com/', group:'more', aliases:['mgm','mgm plus'] },
  { id:'britbox', name:'BritBox', url:'https://www.britbox.com/', group:'more' },
  { id:'shudder', name:'Shudder', url:'https://www.shudder.com/', group:'more' },
  { id:'tubi', name:'Tubi', url:'https://tubitv.com/', group:'free' },
  { id:'pluto', name:'Pluto TV', url:'https://pluto.tv/', group:'free', aliases:['pluto'] },
  { id:'roku', name:'The Roku Channel', url:'https://therokuchannel.roku.com/', group:'free', aliases:['roku'] },
  { id:'plex', name:'Plex', url:'https://watch.plex.tv/', group:'free' },
  { id:'youtubetv', name:'YouTube TV', url:'https://tv.youtube.com/', group:'live' },
  { id:'sling', name:'Sling TV', url:'https://www.sling.com/', group:'live', aliases:['sling'] },
  { id:'fubo', name:'Fubo', url:'https://www.fubo.tv/', group:'live' },
  { id:'directv', name:'DIRECTV', url:'https://stream.directv.com/', group:'live' },
  { id:'espn', name:'ESPN', url:'https://www.espn.com/watch/', group:'live', aliases:['espn plus'] },
  { id:'dazn', name:'DAZN', url:'https://www.dazn.com/', group:'live' },
];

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
