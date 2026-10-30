import test from 'node:test';
import assert from 'node:assert/strict';
import net from 'node:net';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser, fxScript } from '../browser.mjs';
import { createApp, Pairing, validateFx, FX_MAX_BODY } from '../server.mjs';

// The intercom and the effects (tvos/fx.js), on the living room's side. The
// Mini checks what the phone asked for and sends it here (homectl/fx.py);
// this machine checks it again, runs the shared script in its home page for
// the sound, and in the app's page for the picture when an app is in front.

const binary=process.env.JARVIS_TEST_BROWSER || (process.platform==='win32'?'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const KEY='a'.repeat(64);
// Two seconds of a 220 Hz tone as a WAV, the way the Mini sends a voice.
function clip(seconds=2) {
  const n=16000*seconds,pcm=Buffer.alloc(n*2),head=Buffer.alloc(44);
  for(let i=0;i<n;i++) pcm.writeInt16LE(Math.round(8000*Math.sin(2*Math.PI*220*i/16000)),i*2);
  head.write('RIFF',0);head.writeUInt32LE(36+pcm.length,4);head.write('WAVEfmt ',8);head.writeUInt32LE(16,16);
  head.writeUInt16LE(1,20);head.writeUInt16LE(1,22);head.writeUInt32LE(16000,24);head.writeUInt32LE(32000,28);
  head.writeUInt16LE(2,32);head.writeUInt16LE(16,34);head.write('data',36);head.writeUInt32LE(pcm.length,40);
  return Buffer.concat([head,pcm]).toString('base64');
}

test('The effect list is closed, and only what the page takes goes on',()=> {
  assert.deepEqual(validateFx({id:'ab12',kind:'burst',name:'hearts',clip:{b64:'x'},draw:false}),{id:'ab12',kind:'burst',name:'hearts'});
  assert.deepEqual(validateFx({id:'ab12',kind:'sound',name:'airhorn'}),{id:'ab12',kind:'sound',name:'airhorn'});
  assert.deepEqual(validateFx({id:'ab12',kind:'message',text:' Dinner is ready '}),{id:'ab12',kind:'message',text:'Dinner is ready'});
  assert.deepEqual(validateFx({id:'ab12',kind:'echo',word:'Steven',emoji:'🔥',count:40,takes:8,hold:7.9,speak:true}),
    {id:'ab12',kind:'echo',word:'Steven',emoji:'🔥',count:40,takes:8,hold:7.9,speak:true});
  assert.equal(validateFx({kind:'echo',emoji:'🔥',count:9999,hold:900}).count,80,'a count is clamped');
  const voice=validateFx({id:'ab12',kind:'intercom',voice:'robot',seconds:2,peaks:[0.5,7,'x'],clip:{b64:clip(1),url:'https://evil.example/a.wav'}});
  assert.deepEqual(Object.keys(voice.clip),['b64'],'never an address: the page loads nothing');
  assert.deepEqual(voice.peaks,[0.5,1,0]);
  assert.match(validateFx({kind:'burst',name:'hearts'}).id,/^[a-f0-9]{12}$/,'a send with no id gets one');
  assert.deepEqual(validateFx({id:'ab12',kind:'volume',level:142.6,muted:'yes',url:'x'}),{id:'ab12',kind:'volume',level:100,muted:false,quiet:true},'a level is clamped');
  assert.deepEqual(validateFx({id:'ab12',kind:'answer',heard:' what  time ',text:'It is seven.',url:'x'}),{id:'ab12',kind:'answer',heard:'what time',text:'It is seven.',quiet:true},'an answer is text only, and quiet');
  for(const bad of [null,[],{kind:'open',url:'https://evil.example'},{kind:'burst',name:'lasers'},{kind:'sound',name:'../x'},
    {kind:'message',text:''},{kind:'volume'},{kind:'volume',level:'loud'},{kind:'message',text:'x'.repeat(121)},{kind:'echo',word:'',emoji:''},{kind:'echo',word:'x'.repeat(25)},
    {kind:'answer',text:''},{kind:'answer',text:'x'.repeat(601)},{kind:'answer',heard:'x'.repeat(161),text:'ok'},{kind:'answer',text:7},
    {kind:'intercom',voice:'opera',seconds:2,clip:{b64:clip(1)}},{kind:'intercom',voice:'normal',seconds:2,clip:{b64:'<script>alert(1)</script>'.repeat(4)}},
    {kind:'intercom',voice:'normal',seconds:2,clip:{url:'https://evil.example/a.wav'}},{kind:'intercom',voice:'normal',seconds:99,clip:{b64:clip(1)}}])
    assert.throws(()=>validateFx(bad),JSON.stringify(bad)?.slice(0,80));
});

test('The shared script is found, and running it twice is safe',()=> {
  const script=fxScript();
  assert.match(script,/window\.jarvisFx\s*=/);
  const window={},document={hidden:true,body:null};
  const run=new Function('window','document','performance','requestAnimationFrame',script+'\n;return window.jarvisFx;');
  const first=run(window,document,{now:()=>0},()=>0);
  assert.equal(run(window,document,{now:()=>0},()=>0),first,'the second run keeps the first');
  assert.deepEqual(first.status(),{v:4,audio:'none',layers:0,voices:0});
  assert.deepEqual(first.stop(),{ok:true,layers:0,voices:0},'a stop with nothing playing is nothing');
});

// Chris, 2026-10-04: "the ability to pause any animation that I send to the
// screen". The Mini asks this machine to stop its TV (homectl server.py
// _fx_stop_living); the lights are the Mini's own to put back.
test('Stop reaches the TV page, and only the Mini or a paired phone may press it',async t=> {
  let stops=0,answer={ok:true,layers:2,voices:0};
  const browser={status:async()=>({connected:true,title:'Test'}),fx:async()=>({ok:true}),fxStop:async()=> {stops++;return answer;}};
  const app=createApp({browser,gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(extra={})=>fetch(base+'/api/fx/stop',{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY,...extra},body:'{}'});
  assert.equal((await post({'X-Jarvis-Gateway':''})).status,401,'no key, no stop');
  assert.equal((await post({Origin:'https://evil.example'})).status,403);
  assert.equal(stops,0);
  const good=await post();
  assert.equal(good.status,200);assert.deepEqual(await good.json(),{ok:true});assert.equal(stops,1);
  answer={ok:false,why:'the TV page did not answer'};
  const failed=await post();
  assert.equal(failed.status,409);assert.equal((await failed.json()).error,'the TV page did not answer');
  // A P3 that has the effects and not yet the stop says so.
  const old=createApp({browser:{status:browser.status,fx:browser.fx},gateway:{key:KEY,peers:['127.0.0.1']}});old.server.listen(0,'127.0.0.1');await once(old.server,'listening');
  t.after(()=> {old.server.closeAllConnections();old.server.close();});
  const at='http://127.0.0.1:'+old.server.address().port;
  const r=await fetch(at+'/api/fx/stop',{method:'POST',headers:{Origin:at,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY},body:'{}'});
  assert.equal(r.status,409);
});

test('Only the Mini or a paired phone may send one, and a TV page that fails is said',async t=> {
  const seen=[];let answer={ok:true,audio:'running'};
  const browser={status:async()=>({connected:true,title:'Test'}),fx:async spec=> {seen.push(spec);return answer;}};
  const app=createApp({browser,gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(body,extra={})=>fetch(base+'/api/fx',{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY,...extra},body:typeof body==='string'?body:JSON.stringify(body)});
  assert.equal((await post({fx:{kind:'burst',name:'hearts'}},{'X-Jarvis-Gateway':''})).status,401,'no key, no effect');
  assert.equal((await post({fx:{kind:'burst',name:'hearts'}},{Origin:'https://evil.example'})).status,403);
  assert.equal((await post({fx:{kind:'burst',name:'lasers'}})).status,400);assert.deepEqual(seen,[]);
  const good=await post({fx:{id:'ab12',kind:'intercom',voice:'giant',seconds:2,peaks:[1],clip:{b64:clip(2)}}});
  assert.equal(good.status,200);assert.deepEqual(await good.json(),{ok:true});
  assert.equal(seen[0].voice,'giant');assert.ok(seen[0].clip.b64.length>80000,'a voice far larger than a press gets through');
  assert.equal((await post('{"fx":"'+'x'.repeat(FX_MAX_BODY)+'"}')).status,413);
  // Other routes keep their small limit.
  const big=await fetch(base+'/api/actions',{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY},body:JSON.stringify({actions:[{type:'text',text:'x'.repeat(17000)}]})});
  assert.equal(big.status,413);
  answer={ok:true,audio:'suspended'};
  assert.match((await (await post({fx:{kind:'sound',name:'airhorn'}})).json()).note,/could not play sound/);
  answer={ok:false,why:'the clip did not decode'};
  const failed=await post({fx:{kind:'sound',name:'airhorn'}});
  assert.equal(failed.status,409);assert.equal((await failed.json()).error,'the clip did not decode');
  const old=createApp({browser:{status:browser.status},gateway:{key:KEY,peers:['127.0.0.1']}});old.server.listen(0,'127.0.0.1');await once(old.server,'listening');
  t.after(()=> {old.server.closeAllConnections();old.server.close();});
  const r=await fetch('http://127.0.0.1:'+old.server.address().port+'/api/fx',{method:'POST',headers:{Origin:'http://127.0.0.1:'+old.server.address().port,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY},body:JSON.stringify({fx:{kind:'burst',name:'hearts'}})});
  assert.equal(r.status,409);
});

test('real browser: the voice plays from the home page, and an effect draws over an app whose rules forbid inline script',{skip:!existsSync(binary),timeout:60000},async t=> {
  const profile=mkdtempSync(join(tmpdir(),'jarvis-fx-'));
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const cdpPort=probe.address().port;await new Promise(resolve=>probe.close(resolve));
  const browser=new Browser({home:'',profile,port:cdpPort,headless:true,binary});
  const app=createApp({browser,pairing:new Pairing(),gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  const base='http://127.0.0.1:'+app.server.address().port;browser.home=base+'/tv';
  t.after(async()=> {await browser.close();app.server.closeAllConnections();app.server.close();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  const post=fx=>fetch(base+'/api/fx',{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY},body:JSON.stringify({fx})}).then(async r=>[r.status,await r.json()]);
  const on=async(id,expression)=> {
    const page=(await browser.pages()).find(p=>p.id===id);
    return (await (await browser.session(page)).send('Runtime.evaluate',{expression,returnByValue:true})).result?.value;
  };
  const state='({...window.jarvisFx.status(),canvas:Boolean(document.getElementById("__jarvis_fx"))})';

  // At home: the page draws, and its sound runs with no tap.
  assert.deepEqual(await post({id:'a1',kind:'intercom',voice:'robot',seconds:2,peaks:[0.2,1,0.6],clip:{b64:clip(2)}}),[200,{ok:true}]);
  await sleep(700);
  assert.deepEqual(await on(browser.homeId,state),{v:4,audio:'running',layers:1,voices:1,canvas:true});
  assert.deepEqual(await post({id:'a1',kind:'intercom',voice:'robot',seconds:2,peaks:[1],clip:{b64:clip(2)}}),[200,{ok:true}],'the same send again is taken');
  assert.equal(await on(browser.homeId,'window.jarvisFx.status().layers'),1,'and plays once');
  assert.deepEqual(await post({id:'a2',kind:'intercom',voice:'normal',seconds:2,clip:{b64:Buffer.from('not a sound file at all, only words '.repeat(4)).toString('base64')}}),
    [409,{ok:false,error:'the clip did not decode'}],'a clip the page cannot play is said, not swallowed');
  for(const [i,name] of ['confetti','fireworks','hearts','balloons'].entries()) assert.equal((await post({id:'b'+i,kind:'burst',name}))[0],200,name);
  for(const name of ['airhorn','rimshot','trombone','applause','crickets']) assert.equal((await post({kind:'sound',name}))[0],200,name);
  assert.equal((await post({id:'b9',kind:'echo',word:'Steven',emoji:'🔥',count:40,takes:8,hold:3,speak:true}))[0],200);
  assert.equal((await post({id:'b8',kind:'message',text:'Dinner is ready'}))[0],200);
  await sleep(300);
  assert.ok(await on(browser.homeId,'window.jarvisFx.status().layers')>=6,'the bursts, the echo and the message are all up');
  // Stop, the way the Mini asks for it: everything ends at once.
  const stop=()=>fetch(base+'/api/fx/stop',{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY},body:'{}'}).then(async r=>[r.status,await r.json()]);
  assert.deepEqual(await stop(),[200,{ok:true}]);
  assert.deepEqual(await on(browser.homeId,state),{v:4,audio:'running',layers:0,voices:0,canvas:false},'the picture and the voice are gone, and the canvas left the page');
  await sleep(700);
  assert.equal(await on(browser.homeId,'window.jarvisFx.status().layers'),0,'and nothing that was waiting its turn starts after');
  assert.deepEqual(await post({id:'b10',kind:'burst',name:'confetti'}),[200,{ok:true}],'the next effect plays as usual');
  await sleep(200);
  assert.equal(await on(browser.homeId,'window.jarvisFx.status().layers'),1);
  await stop();

  // An app in front. The P3's own remote page stands in for a streaming
  // site: its rules forbid inline script and inline style.
  await browser.navigate(base+'/remote');await sleep(800);
  assert.deepEqual(await post({id:'c1',kind:'burst',name:'hearts'}),[200,{ok:true}]);
  await sleep(500);
  assert.deepEqual(await on(browser.mediaId,state),{v:4,audio:'none',layers:1,voices:0,canvas:true},'the app page draws and makes no sound');
  assert.deepEqual(await on(browser.homeId,state),{v:4,audio:'running',layers:0,voices:0,canvas:false},'the home page makes the sound and draws nothing');
  // Stop with an app in front: the app's page stops drawing too.
  assert.deepEqual(await stop(),[200,{ok:true}]);
  await sleep(300);
  assert.deepEqual(await on(browser.mediaId,state),{v:4,audio:'none',layers:0,voices:0,canvas:false},'the app page stopped drawing');
  // The volume bar (Chris, 2026-10-27): drawn over the app, one bar however
  // many levels come, and no sound anywhere.
  for(const [i,level] of [30,34,38].entries()) assert.deepEqual(await post({id:'v'+i,kind:'volume',level}),[200,{ok:true}]);
  await sleep(300);
  assert.deepEqual(await on(browser.mediaId,state),{v:4,audio:'none',layers:1,voices:0,canvas:true},'one bar over the app, and no sound');
  assert.equal(await on(browser.homeId,'window.jarvisFx.status().voices'),0,'the home page made no sound for it');
  await sleep(2800);
  assert.deepEqual(await on(browser.mediaId,state),{v:4,audio:'none',layers:0,voices:0,canvas:false},'the bar goes by itself');
  await browser.homePage({park:true});
});

test('real browser: an app opened from Home loads behind Home, and the last app never shows first',{skip:!existsSync(binary),timeout:60000},async t=> {
  const http=await import('node:http');
  const slow=http.createServer((req,res)=>setTimeout(()=>{res.writeHead(200,{'Content-Type':'text/html'});res.end('<title>'+req.url+'</title><p>'+req.url);},700));
  slow.listen(0,'127.0.0.1');await once(slow,'listening');
  const site='http://127.0.0.1:'+slow.address().port;
  const profile=mkdtempSync(join(tmpdir(),'jarvis-fx-'));
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const cdpPort=probe.address().port;await new Promise(resolve=>probe.close(resolve));
  const browser=new Browser({home:'',profile,port:cdpPort,headless:true,binary});
  const app=createApp({browser,pairing:new Pairing(),gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  browser.home='http://127.0.0.1:'+app.server.address().port+'/tv';
  t.after(async()=> {await browser.close();app.server.closeAllConnections();app.server.close();slow.close();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  const href=async()=> {
    const page=(await browser.pages()).find(p=>p.id===browser.mediaId);
    return (await (await browser.session(page)).send('Runtime.evaluate',{expression:'location.pathname',returnByValue:true})).result?.value;
  };
  await browser.navigate(site+'/first');
  assert.equal(await href(),'/first');
  await browser.homePage({park:true});
  assert.equal(browser.activeId,browser.homeId);
  const t0=Date.now();
  await browser.navigate(site+'/second');
  assert.equal(await href(),'/second','the new page was in before the tab came to the front');
  assert.equal(browser.activeId,browser.mediaId);
  assert.ok(Date.now()-t0<2500,'and it never waits long');
});
