import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import http from 'node:http';
import { createApp, Pairing, Weather, validateAction } from '../server.mjs';
import { catalog, command } from '../catalog.mjs';

test('service launches and YouTube searches resolve without guessing URLs',()=> {
  assert.equal(catalog.length,26);assert.equal(new Set(catalog.map(s=>s.id)).size,26);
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
  assert.throws(()=>validateAction({type:'launch',service:'netflix',query:'a'}));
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

test('the shared screens, the font and the weather are served',async t=> {
  const weather=new Weather({fetcher:async()=>({json:async()=>({current:{temperature_2m:66.4,weather_code:0},daily:{temperature_2m_max:[81.2],temperature_2m_min:[63.6]}})})});
  const browser={status:async()=>({connected:true,title:'Home',url:'x'}),navigate:async()=>({}),homePage:async()=>({}),input:async()=>{}};
  const app=createApp({browser,weather});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const tv=await fetch(base+'/tv');const page=await tv.text();
  assert.match(page,/data-api="\/api"/);assert.doesNotMatch(page,/__TVOS_|__TOKEN__/);
  const font=await fetch(base+'/fonts/geist-latin.woff2');
  assert.equal(font.headers.get('content-type'),'font/woff2');assert.ok((await font.arrayBuffer()).byteLength>10000);
  assert.deepEqual(await (await fetch(base+'/api/weather')).json(),{ok:true,temp:66,sky:'clear',high:81,low:64});
  const offline=new Weather({fetcher:async()=>{throw new Error('offline');}});
  assert.equal((await offline.now()).ok,false);
});
