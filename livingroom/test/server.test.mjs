import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import http from 'node:http';
import { createApp, Pairing, validateAction, backPlan } from '../server.mjs';
import { Browser } from '../browser.mjs';
import { catalog, command, groups } from '../catalog.mjs';

test('service launches and YouTube searches resolve without guessing URLs',()=> {
  assert.equal(catalog.length,35);assert.equal(new Set(catalog.map(s=>s.id)).size,35);
  assert.deepEqual(command('Open Twitter'),{type:'launch',service:'x'});
  // Teams is the bedroom's only (`rooms` in apps.json): this room is shared.
  assert.ok(!catalog.some(s=>s.id==='teams'));assert.ok(!groups.some(g=>g.id==='calls'));
  assert.throws(()=>command('Open Teams'));
  assert.deepEqual(command('Open Uber Eats'),{type:'launch',service:'ubereats'});
  assert.deepEqual(command('Open HBO Max'),{type:'launch',service:'hbo'});
  assert.deepEqual(command('Open Disney Plus'),{type:'launch',service:'disney'});
  assert.deepEqual(command('Open YouTube TV'),{type:'launch',service:'youtubetv'});
  assert.deepEqual(command('Find jazz & bossa nova on YouTube'),{type:'launch',service:'youtube',query:'jazz & bossa nova'});
  assert.deepEqual(command('Go home'),{type:'home'});
  assert.throws(()=>command('cancel my Netflix subscription'));
  assert.throws(()=>command('open https://evil.example'));
  assert.throws(()=>validateAction({type:'launch',service:'https://evil.example'}));
  assert.throws(()=>validateAction({type:'key',key:'constructor'}));
  assert.throws(()=>validateAction({type:'move',dx:Infinity,dy:0}));
  assert.deepEqual(validateAction({type:'launch',service:'netflix',query:'a'}),{type:'launch',service:'netflix',query:'a'});
  assert.throws(()=>validateAction({type:'launch',service:'peacock',query:'a'}));   // no search page
  assert.deepEqual(command('Find Severance on Netflix'),{type:'launch',service:'netflix',query:'Severance'});
  assert.deepEqual(command('search hulu for the bear'),{type:'launch',service:'hulu',query:'the bear'});
  assert.throws(()=>command('find Poker Face on Peacock'),/no search page/);
  assert.deepEqual(validateAction({type:'launch',service:'hulu',resume:true}),{type:'launch',service:'hulu',resume:true});
  assert.deepEqual(validateAction({type:'launch',service:'hulu',resume:'yes'}),{type:'launch',service:'hulu'});
  assert.deepEqual(validateAction({type:'key',key:'rewind'}),{type:'key',key:'rewind'});
});

test('pairing expires, throttles guesses and persists only unexpired sessions',()=> {
  let now=100;const folder=mkdtempSync(join(tmpdir(),'jarvis-pair-'));const file=join(folder,'sessions.json');
  try {
    const pairing=new Pairing({file,clock:()=>now});
    const token=pairing.pair(pairing.pin,'phone');assert.ok(pairing.verify(token));
    assert.ok(new Pairing({file,clock:()=>now}).verify(token));
    for(let i=0;i<8;i++)assert.throws(()=>pairing.pair('not a code','guesser'));
    assert.throws(()=>pairing.pair(pairing.pin,'guesser'),e=>e.status===429);
    now+=600001;assert.throws(()=>pairing.pair(pairing.pin,'phone'));
    pairing.display();assert.ok(pairing.pair(pairing.pin,'phone'));
    now+=31*24*3600*1000;assert.equal(pairing.verify(token),false);
    assert.equal(new Pairing({file,clock:()=>now}).sessions.size,0);
  } finally {rmSync(folder,{recursive:true,force:true});}
});

test('HTTP pairing, CSRF, bounded input, action order, keyboard and home',async t=> {
  const seen=[];
  const browser={status:async()=>({connected:true,title:'Test browser'}),
    navigate:async url=> {seen.push({url});return {url};},
    homePage:async()=> {seen.push({home:true});return {message:'Home'};},
    input:async action=> {await new Promise(r=>setTimeout(r,5));seen.push(action);}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const get=path=>fetch(base+path);
  let cookie='';
  const post=(path,body,extra={})=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie,...extra},body:JSON.stringify(body)});
  assert.equal((await get('/api/status')).status,401);
  assert.equal((await post('/api/actions',{actions:[{type:'home'}]})).status,401);
  const pair=await post('/api/pair',{pin:app.pairing.pin});assert.equal(pair.status,200);
  assert.match(pair.headers.get('set-cookie'),/HttpOnly; SameSite=Strict/);cookie=pair.headers.get('set-cookie').split(';')[0];
  assert.equal((await get('/api/catalog')).status,200);
  assert.equal((await post('/api/actions',{actions:[{type:'home'}]},{Origin:'https://evil.example'})).status,403);
  assert.equal((await post('/api/actions',{actions:[{type:'home'}]},{'X-Jarvis-Remote':''})).status,403);
  const unknown=await new Promise((resolve,reject)=> {
    const request=http.get(base+'/api/status',{headers:{Host:'evil.example:'+app.server.address().port,Cookie:cookie}},response=> {response.resume();resolve(response.statusCode);});request.on('error',reject);
  });assert.equal(unknown,403);
  assert.equal((await post('/api/actions',{actions:[{type:'move',dx:1,dy:2},{type:'key',key:'evil'}]})).status,400);assert.deepEqual(seen,[]);
  assert.equal((await post('/api/actions',{actions:Array(33).fill({type:'home'})})).status,400);
  assert.equal((await post('/api/actions',{actions:[{type:'text',text:'x'.repeat(17000)}]})).status,413);
  const a=post('/api/actions',{actions:[{type:'move',dx:3,dy:4},{type:'click'}]});
  const b=post('/api/actions',{actions:[{type:'text',text:'café 🎬'},{type:'key',key:'enter'}]});
  assert.equal((await a).status,200);assert.equal((await b).status,200);
  assert.deepEqual(seen.map(s=>s.type),['move','click','text','key']);
  const search=await post('/api/command',{text:'find jazz & piano on youtube'});assert.equal(search.status,200);
  assert.equal(seen.at(-1).url,'https://www.youtube.com/results?search_query=jazz%20%26%20piano');
  assert.equal((await post('/api/actions',{actions:[{type:'home'}]})).status,200);assert.deepEqual(seen.at(-1),{home:true});
  assert.equal((await post('/api/unpair',{})).status,200);
  assert.equal((await post('/api/actions',{actions:[{type:'home'}]})).status,401);
});

test('Light sync: the remote button opens the page on the TV, only where the helper exists',async t=> {
  assert.deepEqual(validateAction({type:'lightsync'}),{type:'lightsync'});
  assert.deepEqual(validateAction({type:'lightsync',mode:'pulse'}),{type:'lightsync',mode:'pulse'});
  assert.throws(()=>validateAction({type:'lightsync',mode:'https://evil.example'}));
  const seen=[];
  const browser={status:async()=>({connected:true,title:'Test browser'}),navigate:async url=> {seen.push(url);return {url};}};
  const lightsync={ensure:async()=> {seen.push('ensure');},url:mode=>'http://127.0.0.1:18142/'+(mode?'?mode='+mode:'')};
  for(const [helper,expected] of [[lightsync,true],[null,false]]) {
    const app=createApp({browser,lightsync:helper});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
    t.after(()=> {app.server.closeAllConnections();app.server.close();});
    const base='http://127.0.0.1:'+app.server.address().port;
    const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
    const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
    const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
    assert.equal(status.features.includes('lightsync'),expected);
    const r=await post('/api/actions',{actions:[{type:'lightsync',mode:'orbit'}]},cookie);
    assert.equal(r.ok,expected,'a P3 without the helper says so');
  }
  assert.deepEqual(seen,['ensure','http://127.0.0.1:18142/?mode=orbit'],'the helper is started before the page opens');
});

test('Ultra scroll: one to ten feeds of a named site, moved one at a time or all together',async t=> {
  assert.deepEqual(validateAction({type:'ultra',service:'tiktok'}),{type:'ultra',service:'tiktok',count:1});
  assert.deepEqual(validateAction({type:'ultra',service:'reels',count:10}),{type:'ultra',service:'reels',count:10});
  assert.throws(()=>validateAction({type:'ultra',service:'https://evil.example',count:2}));
  assert.throws(()=>validateAction({type:'ultra',service:'tiktok',count:11}));
  assert.throws(()=>validateAction({type:'ultra',service:'tiktok',count:2.5}));
  assert.deepEqual(validateAction({type:'ultra_next'}),{type:'ultra_next',way:'next',feed:'all'});
  assert.deepEqual(validateAction({type:'ultra_next',way:'prev',feed:3}),{type:'ultra_next',way:'prev',feed:3});
  assert.throws(()=>validateAction({type:'ultra_next',feed:0}));
  assert.throws(()=>validateAction({type:'ultra_next',way:'sideways'}));
  assert.deepEqual(validateAction({type:'ultra_do',do:'comments',feed:2}),{type:'ultra_do',do:'comments',feed:2});
  assert.deepEqual(validateAction({type:'ultra_do',do:'save'}),{type:'ultra_do',do:'save',feed:'all'});
  assert.throws(()=>validateAction({type:'ultra_do',do:'share'}));
  assert.throws(()=>validateAction({type:'ultra_do',do:'like',feed:11}));
  assert.deepEqual(Browser.ultraGrid(10,1920,1080),{rows:2,cols:5});
  assert.deepEqual(Browser.ultraGrid(4,1920,1080),{rows:1,cols:4});
  assert.deepEqual(Browser.ultraGrid(1,1920,1080),{rows:1,cols:1});
  const seen=[];let up=null,comments=false;
  const browser={status:async()=>({connected:true,title:'Test browser'}),
    ultra:async(url,count,service)=> {seen.push(['ultra',url,count]);up={service,count};return {};},
    ultraNext:async(way,feed)=> {seen.push(['next',way,feed]);return {};},
    ultraDo:async(verb,feed)=> {seen.push(['do',verb,feed]);if(comments) return {message:'Comments closed'};throw new Error('Nothing is open.');},
    homePage:async()=> {seen.push(['home']);up=null;return {message:'Home'};},
    ultraState:()=>up,input:async a=> {seen.push(['input',a.type]);}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const r=await (await post('/api/actions',{actions:[{type:'ultra',service:'reels',count:3}]},cookie)).json();
  assert.equal(r.message,'3 Reels feeds');
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  assert.ok(status.features.includes('ultra'));assert.deepEqual(status.ultra,{service:'reels',count:3});
  await post('/api/actions',{actions:[{type:'ultra_next',feed:2},{type:'key',key:'up'},{type:'scroll',dx:0,dy:300}]},cookie);
  assert.deepEqual(seen,[['ultra','https://www.instagram.com/reels/',3],['next','next',2],['next','prev','all']],
    'the address is the TV\'s own, Up moves every feed, and a wheel scroll skips nothing');
  // Back over the grid: open comments close; with nothing open, Home. On
  // 2026-10-25 it said "no panel is open" in the bedroom and did nothing.
  seen.length=0;comments=true;
  const closed=await (await post('/api/actions',{actions:[{type:'key',key:'back'}]},cookie)).json();
  assert.equal(closed.message,'Comments closed');
  comments=false;
  const left=await (await post('/api/actions',{actions:[{type:'key',key:'back'}]},cookie)).json();
  assert.equal(left.message,'Home');
  assert.deepEqual(seen,[['do','back','all'],['do','back','all'],['home']]);
  assert.equal(up,null,'the grid is gone');
});

test('Back by one rule on both TVs, and the phone is told where it goes',async t=> {
  // Chris, 2026-10-26: "back button is confusing and is hard to expect what
  // it will go back to". The page behind, if it is the same app's; with
  // none, the app's front page; from the front page, the TV's home.
  const at=(url,behind)=>backPlan({connected:true,url,behind});
  assert.deepEqual(at('https://www.youtube.com/watch?v=a',{title:'Recommended - YouTube',url:'https://www.youtube.com/feed/recommended'}),
    {go:'page',to:'Recommended'});
  assert.deepEqual(at('https://www.netflix.com/title/1',{title:'Home - Netflix',url:'https://www.netflix.com/browse'}),{go:'page',to:'Netflix'});
  // The tab goes from app to app: the app before is not behind this one.
  assert.deepEqual(at('https://www.netflix.com/title/1',{title:'YouTube',url:'https://www.youtube.com/'}),
    {go:'front',to:'Netflix',url:'https://www.netflix.com/'});
  assert.deepEqual(at('https://www.youtube.com/watch?v=a',{}),{go:'front',to:'YouTube',url:'https://www.youtube.com/'});
  assert.deepEqual(at('https://www.youtube.com/',{}),{go:'home',to:'TV home'});
  assert.equal(at('https://example.com/a',{}),null,'a page that is no app\'s keeps the browser\'s own Back');
  assert.equal(at('https://www.youtube.com/',undefined),null,'a P3 that does not read the history says nothing');

  const seen=[];let state={connected:true,title:'Video',url:'https://www.youtube.com/watch?v=a',behind:{}};
  const browser={status:async()=>state,ultraState:()=>null,
    navigate:async url=> {seen.push(['navigate',url]);state={connected:true,title:'YouTube',url,behind:{}};return {message:'Opened website',url};},
    homePage:async opts=> {seen.push(['home',opts]);state={connected:true,title:'Jarvis',url:'http://127.0.0.1/'};return {message:'Home'};},
    input:async a=> {seen.push(['input',a.type,a.key]);},media:async()=>null};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const status=async()=>(await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json());
  const back=async()=>(await (await post('/api/actions',{actions:[{type:'key',key:'back'}]},cookie)).json());
  let s=await status();
  assert.deepEqual(s.back,{to:'YouTube'});assert.equal('behind' in s,false,'the history stays on the P3');
  assert.equal((await back()).message,'Back to YouTube');
  assert.deepEqual((await status()).back,{to:'TV home'});
  assert.equal((await back()).message,'TV home');
  assert.deepEqual(seen,[['navigate','https://www.youtube.com/'],['home',{park:true}]]);
  // A page behind in the same app: the browser's own Back.
  seen.length=0;state={connected:true,title:'Video',url:'https://www.youtube.com/watch?v=b',behind:{title:'Recommended - YouTube',url:'https://www.youtube.com/feed/recommended'}};
  assert.deepEqual((await status()).back,{to:'Recommended'});
  await back();
  assert.deepEqual(seen,[['input','key','back']]);
});

test('The fifty screensaver themes are served for the screensaver frame, and nothing else',async t=> {
  const app=createApp({browser:{status:async()=>({connected:true})}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  for(const path of ['/themes/12-moon-sea.html','/themes/frame.js','/themes/frame.css','/themes/themes.js','/tvos/fonts/anton-latin.woff2']) {
    const res=await fetch(base+path);assert.equal(res.status,200,path);await res.arrayBuffer();
  }
  assert.match((await fetch(base+'/themes/12-moon-sea.html')).headers.get('content-security-policy'),/frame-ancestors 'self'/);
  for(const path of ['/themes/README.md','/themes/shot.sh','/themes/99-none.html','/themes/..%2Fserver.mjs']) {
    const res=await fetch(base+path);assert.notEqual(res.status,200,path);await res.arrayBuffer();
  }
});

test('A theme made from a picture gets its picture, and not the picture as it came',async t=> {
  const app=createApp({browser:{status:async()=>({connected:true})}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  for(const [path,type] of [['/themes/73-seaside-kitchen.html','text/html'],['/themes/picture.js','text/javascript'],['/themes/picture.css','text/css'],
    ['/themes/pictures/seaside-kitchen.jpg','image/jpeg'],['/themes/pictures/seaside-kitchen-soft.jpg','image/jpeg'],['/themes/pictures/seaside-kitchen-outside.png','image/png']]) {
    const res=await fetch(base+path);assert.equal(res.status,200,path);assert.match(res.headers.get('content-type'),new RegExp('^'+type),path);await res.arrayBuffer();
  }
  const clip=await fetch(base+'/themes/pictures/cloud-door.mp4',{headers:{Range:'bytes=0-1'}});
  assert.equal(clip.status,206);assert.equal(clip.headers.get('content-type'),'video/mp4');assert.equal((await clip.arrayBuffer()).byteLength,2);
  for(const path of ['/themes/pictures/seaside-kitchen-source.webp','/themes/pictures/none.jpg','/themes/pictures/none.mp4','/themes/pictures/..%2F..%2Fserver.mjs']) {
    const res=await fetch(base+path);assert.notEqual(res.status,200,path);await res.arrayBuffer();
  }
});

test('A living city gets its script, its style and its backdrop',async t=> {
  const app=createApp({browser:{status:async()=>({connected:true})}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  for(const [path,type] of [['/themes/79-high-window.html','text/html'],['/themes/city.js','text/javascript'],['/themes/court.js','text/javascript'],['/themes/city.css','text/css'],
    ['/themes/pictures/city-window.jpg','image/jpeg']]) {
    const res=await fetch(base+path);assert.equal(res.status,200,path);assert.match(res.headers.get('content-type'),new RegExp('^'+type),path);await res.arrayBuffer();
  }
  // The picture the cities were painted from stays at home.
  const res=await fetch(base+'/themes/pictures/city-source.webp');assert.notEqual(res.status,200);await res.arrayBuffer();
});

test('The Smiski clips are served from tvos/video, in byte ranges',async t=> {
  const app=createApp({browser:{status:async()=>({connected:true})}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  for(const name of ['smiski-day','smiski-night','smiski-dark']) {
    const res=await fetch(base+'/video/'+name+'.mp4');assert.equal(res.status,200,name);
    assert.equal(res.headers.get('content-type'),'video/mp4');await res.arrayBuffer();
  }
  const part=await fetch(base+'/video/smiski-day.mp4',{headers:{Range:'bytes=0-1'}});
  assert.equal(part.status,206);assert.equal((await part.arrayBuffer()).byteLength,2);
  assert.match(part.headers.get('content-range'),/^bytes 0-1\/\d+$/);
  for(const path of ['/video/none.mp4','/video/..%2Fserver.mjs','/video/smiski-day.mov']) {
    const res=await fetch(base+path);assert.notEqual(res.status,200,path);await res.arrayBuffer();
  }
});

test('an arrow that selects nothing wakes HBO Max\'s own highlight with one Tab',async t=> {
  // HBO Max moves its own ring with the arrow keys, but only once something
  // on its page is selected (seen on the bedroom TV, 2026-10-03). The arrow
  // goes first; a Tab follows only when nothing a person can press is
  // selected, once for a page, and never over a playing film.
  const seen=[];
  const page={url:'https://play.hbomax.com/',tag:'',film:false};
  const browser={status:async()=>({connected:true,title:'Test browser',url:page.url}),
    selected:async()=>({url:page.url,tag:page.tag}),
    media:async()=>page.film ? {ok:true,found:true} : null,
    navigate:async url=>({url}),
    input:async a=> {seen.push(a.type==='key'?a.key:a.type);if(a.key==='tab') page.tag='button';}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const press=async(...keys)=> {seen.length=0;await post('/api/actions',{actions:keys.map(k=>typeof k==='object'?k:k==='click'?{type:'click',button:'left'}:{type:'key',key:k})},cookie);return [...seen];};
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  assert.ok(status.features.includes('arrows'),'the phone may open HBO Max on Arrows here');

  assert.deepEqual(await press('down'),['down','tab'],'nothing was selected, so one Tab follows the arrow');
  assert.deepEqual(await press('down','right'),['down','right'],'the ring is on the page: the arrows are HBO Max\'s own');
  page.url='https://play.hbomax.com/show/8c11d041';page.tag='main';
  assert.deepEqual(await press('down'),['down','tab'],'a title page has its <main> selected, which is not a thing to press');
  page.tag='main';
  assert.deepEqual(await press('down','down'),['down','down'],'only one Tab for a page while a thing that is no tile is selected');
  assert.deepEqual(await press('click','down'),['click','down','tab'],'a click may take the ring away, so the next arrow may wake it');
  page.tag='main';
  assert.deepEqual(await press('down'),['down'],'still one Tab for this page');
  assert.deepEqual(await press('enter','down'),['enter','down','tab'],'OK on "Skip to Main Content" selects the whole page, so the next arrow may wake it');
  // The bedroom TV, 2026-10-04: a Tab went into HBO Max while it loaded and
  // selected nothing, and with one Tab for a page the arrows were dead.
  page.tag='main';await press('down');page.tag='';
  assert.deepEqual(await press('down'),['down','tab'],'a page with nothing selected always gets its Tab');
  page.tag='main';await press('down');
  assert.deepEqual(await press({type:'open',url:page.url},'down'),['down','tab'],'the same page opened again is a new page');
  // A page between two tiles: nothing at the first look, a tile at the second.
  let looks=0;const real=browser.selected;
  browser.selected=async()=>({url:page.url,tag:looks++ ? 'a' : ''});
  assert.deepEqual(await press('down'),['down'],'a second look, and no Tab');
  browser.selected=real;
  page.url='https://play.hbomax.com/video/watch/1/2';page.tag='';page.film=true;
  assert.deepEqual(await press('down'),['down'],'a playing film gets no Tab');
  page.url='https://www.netflix.com/browse';page.film=false;
  assert.deepEqual(await press('down','enter'),['down','enter'],'an app that is not marked gets the raw keys');
});

// A browser that answers like one page, and a paired phone that presses keys on it.
async function pressing(t,page,more={}) {
  const seen=[];
  const browser={status:async()=>({connected:true,title:'Test browser',url:page.url}),
    selected:async()=>({url:page.url,tag:page.tag,text:page.text || ''}),
    media:async verb=> {if(verb==='status') return page.film ? {ok:true,found:true} : null;seen.push('media '+verb);return {ok:true,found:false};},
    input:async a=> {seen.push(a.type==='key'?a.key:a.type);page.onKey?.(a.key);},...more};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const press=async(...keys)=> {seen.length=0;await post('/api/actions',{actions:keys.map(k=>({type:'key',key:k}))},cookie);return [...seen];};
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  return {press,status};
}

test('a Tab that lands on "Skip to Main Content" goes through it, so the first arrow wakes the banner',async t=> {
  // A fresh HBO Max page on the bedroom TV, 2026-10-03: the first Tab stop
  // is a small skip link, OK on it selects <main>, and a Tab from there
  // selects the banner. From the link itself the first row was three more
  // presses of Down.
  const page={url:'https://play.hbomax.com/',tag:'',text:''};
  page.onKey=key=> {
    if(key==='tab') Object.assign(page,page.tag?{tag:'a',text:'The Pitt Watch Now'}:{tag:'a',text:'Skip to Main Content'});
    else if(key==='enter' && page.text.startsWith('Skip')) Object.assign(page,{tag:'main',text:'Home'});
  };
  const {press}=await pressing(t,page);
  assert.deepEqual(await press('down'),['down','tab','enter','tab']);
  assert.equal(page.text,'The Pitt Watch Now','the highlight is on the banner');
  assert.deepEqual(await press('down','right'),['down','right'],'the next arrows are HBO Max\'s own');
  // A Tab that lands on a real thing stops there: OK is never pressed for him.
  Object.assign(page,{url:'https://play.hbomax.com/show/8c11d041',tag:'main',text:'',onKey:key=> {if(key==='tab') Object.assign(page,{tag:'button',text:'Skip to the end'});}});
  assert.deepEqual(await press('down'),['down','tab']);
});

test('OK in a feed of short videos plays or pauses, and a selected box still gets Enter',async t=> {
  // TikTok and Instagram Reels (`feed` in apps.json): Up and Down are the
  // site's own previous and next, and its OK does nothing. Chris pressed
  // Down, Down, OK, OK on TikTok on 2026-10-04.
  const page={url:'https://www.tiktok.com/foryou',tag:''};
  const {press,status}=await pressing(t,page);
  assert.ok(status.features.includes('feed'),'the phone may open TikTok on Arrows here');
  assert.deepEqual(await press('down','down','enter'),['down','down','media toggle'],'no Tab, and OK pauses');
  page.tag='section';
  assert.deepEqual(await press('enter'),['media toggle'],'a click leaves the video itself selected');
  for(const tag of ['input','button','a']) {page.tag=tag;assert.deepEqual(await press('enter'),['enter'],tag);}
  Object.assign(page,{url:'https://www.instagram.com/reels/Dd9NV9AjQ48/',tag:''});
  assert.deepEqual(await press('up','enter'),['up','media toggle'],'Reels too');
  Object.assign(page,{url:'https://www.youtube.com/watch?v=1',tag:''});
  assert.deepEqual(await press('enter'),['enter'],'an app that is not a feed gets Enter');
});

test('a P3 that cannot read the page keeps Enter and does not claim OK in a feed',async t=> {
  const {press,status}=await pressing(t,{url:'https://www.tiktok.com/foryou',tag:''},{selected:undefined});
  assert.ok(!status.features.includes('feed'));
  assert.deepEqual(await press('enter'),['enter']);
});

test('The TV page says what its screensaver shows, and sends the strip its picture',async t=> {
  const seen=[];
  const themeStrip={report:async body=> {seen.push(['report',body]);return {ok:true,strip:null};},frame:body=> {seen.push(['frame',body]);return {ok:true,take:false};}};
  const app=createApp({browser:{status:async()=>({connected:true})},themeStrip});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await post('/api/standby/state',{on:true,view:'51-grain-sun'})).status,401,'paired pages only');
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  assert.deepEqual(await (await post('/api/standby/state',{on:true,view:'51-grain-sun'},cookie)).json(),{ok:true,strip:null});
  assert.deepEqual(await (await post('/api/standby/strip',{strips:{a:'ffffff'}},cookie)).json(),{ok:true,take:false});
  assert.deepEqual(seen,[['report',{on:true,view:'51-grain-sun'}],['frame',{strips:{a:'ffffff'}}]]);
  assert.equal((await post('/api/standby/strip-off',{},cookie)).status,403,'only the Mini takes the strip back');
});
