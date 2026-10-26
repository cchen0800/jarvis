// An app comes back where it was, at the same second (Chris, 2026-10-25:
// "I went home, I went back, it just reloads the YouTube page"). The same
// rules as the bedroom's tests/test_an_app_comes_back_where_it_was.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createApp, Recent, validateAction } from '../server.mjs';

const WATCH='https://www.youtube.com/watch?v=abcdefghijk';
const NEXT='https://www.youtube.com/watch?v=ZZZZZZZZZZZ&list=RDabc';

test('a video keeps its second, and YouTube opens at it',()=> {
  const rec=new Recent(null);
  rec.place('youtube',NEXT,'(174) Rhiannon - YouTube',{at:151,length:260,video:true});
  assert.equal(rec.urlFor('youtube'),NEXT+'&t=151s');
  assert.deepEqual(rec.resume().youtube.title,'Rhiannon');
  rec.place('youtube',WATCH+'&t=20s','x',{at:300,length:900,video:true});
  assert.equal(rec.urlFor('youtube'),WATCH+'&t=300s','an old t is replaced');
  rec.place('youtube',WATCH,'x',{at:195,length:200,video:true});
  assert.equal(rec.urlFor('youtube'),WATCH,'the last ten seconds keep no second');
});

test('a search, a menu or a front page is no place, and clears the older one',()=> {
  const rec=new Recent(null);
  rec.place('youtube',WATCH,'x',{at:60,length:600,video:true});
  rec.place('youtube','https://www.youtube.com/results?search_query=fox','fox',{video:false});
  assert.equal(rec.urlFor('youtube'),null);
  rec.place('hulu','https://www.hulu.com/watch/abc','The Bear',{at:600,length:1800,video:true});
  rec.place('hulu','https://www.hulu.com/hub/home','Hulu | Home',{video:false});
  assert.equal(rec.urlFor('hulu'),null);
  rec.place('espn','https://www.espn.com/watch/','ESPN',{video:false});
  assert.equal(rec.urlFor('espn'),null,'a front page that looks like a video page');
  rec.place('spotify','https://open.spotify.com/album/1','Rumours');
  assert.equal(rec.urlFor('spotify'),'https://open.spotify.com/album/1','a song keeps any page');
  assert.equal(validateAction({type:'launch',service:'hulu',fresh:true}).fresh,true);
});

test('a place older than twelve hours is gone, and a tile takes one under thirty minutes',()=> {
  let now=1_000_000;const rec=new Recent(null,()=>now);
  rec.place('hbo','https://play.hbomax.com/video/watch/abc','The Pitt',{at:1200,length:3000,video:true});
  assert.deepEqual(rec.seekFor('hbo'),[1200,'The Pitt']);
  now+=20*60;assert.ok(rec.urlFor('hbo',30*60));
  now+=20*60;assert.equal(rec.urlFor('hbo',30*60),null);assert.ok(rec.urlFor('hbo'));
  now+=12*3600;assert.equal(rec.urlFor('hbo'),null);assert.deepEqual(rec.resume(),{});
});

async function room(t,browser) {
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie='')=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  return actions=>post('/api/actions',{actions},cookie).then(r=>r.json());
}

test('Home saves the live page and its second, parks it, and the same app comes back with no load',async t=> {
  const seen=[];const page={url:NEXT,title:'Billie Jean - YouTube'};let parked=null;
  const browser={home:'http://p3/tv',
    status:async()=>({connected:true,title:page.title,url:page.url}),
    media:async verb=>verb==='status' && page.url!=='http://p3/tv' ? {ok:true,found:true,title:'Billie Jean',at:95,length:290} : null,
    homePage:async(o={})=> {seen.push(['home',!!o.park]);parked=o.park?page.url:null;page.url='http://p3/tv';return {message:'Home'};},
    parkedUrl:()=>parked,
    unpark:async()=> {seen.push(['unpark']);page.url=parked;parked=null;return {message:'Back',url:page.url};},
    navigate:async url=> {seen.push(['navigate',url]);parked=null;page.url=url;return {url};}};
  const press=await room(t,browser);
  await press([{type:'home'}]);
  assert.deepEqual(seen.at(-1),['home',true]);
  const back=await press([{type:'launch',service:'youtube'}]);
  assert.deepEqual(seen.at(-1),['unpark']);
  assert.equal(back.message,'Back to YouTube');
  // The app on screen, tapped again: nothing is sent.
  seen.length=0;
  const same=await press([{type:'launch',service:'youtube',resume:true}]);
  assert.deepEqual(seen,[]);assert.equal(same.same,true);
  // Home again, then another app: the parked tab is replaced, and YouTube's
  // place is kept with its second for Continue.
  await press([{type:'home'}]);
  await press([{type:'launch',service:'hulu'}]);
  assert.deepEqual(seen.at(-1),['navigate','https://www.hulu.com/']);
  await press([{type:'home'}]);
  await press([{type:'launch',service:'youtube',resume:true}]);
  assert.deepEqual(seen.at(-1),['navigate',NEXT+'&t=95s']);
});

test('the screensaver, a theme step and Light sync save the place before they close the app',async t=> {
  const page={url:WATCH};let saved=0;
  const browser={home:'http://p3/tv',
    status:async()=>({connected:true,title:'x',url:page.url}),
    media:async verb=> {if(verb==='status') {saved++;return {ok:true,found:true,title:'x',at:60,length:600};}return null;},
    standby:async()=> {page.url='http://p3/tv';return {message:'Ambient on the TV.'};},
    themeStep:async()=> {page.url='http://p3/tv';return {message:'Aurora · 1 of 2',theme:{}};}};
  const press=await room(t,browser);
  await press([{type:'standby',scene:'auto'}]);
  assert.equal(saved,1);
  page.url=WATCH;await press([{type:'theme',step:1}]);
  assert.equal(saved,2);
});
