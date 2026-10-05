import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { readFileSync } from 'node:fs';
import { Browser } from '../browser.mjs';
import { createApp, validateAction } from '../server.mjs';

// The volume as a number, for the phone's slider. Chris, 2026-10-04: "it
// shouldn't be the plus or minus. It should actually be a slider", and
// "focus on increasing the speed". The number is Windows' own volume, read
// and set by the PowerShell that stays open (volume.ps1 "get" and "set N").

const KEY='a'.repeat(64);
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
// A stand-in for volume.ps1 -Serve. With `numbers` it answers "get" and
// "set N" the way the real one does; without, it is the older script, which
// presses keys and answers nothing.
function pretendShell(browser,{numbers=true,level=30}={}) {
  const shells=[];
  browser.volumeOn=true;
  browser.spawnVolume=()=> {
    const handlers={},out={},written=[];
    const shell={written,level,handlers,on:(name,fn)=>{handlers[name]=fn;},
      stdout:{on:(name,fn)=>{out[name]=fn;}},
      stdin:{on:()=>{},write:line=> {
        written.push(line);
        const said=line.trim(),set=/^set (\d{1,3})$/.exec(said);
        if(!numbers || !(said==='get' || set)) return;
        if(set) shell.level=Number(set[1]);
        // The answer is what the level was when this line was read. It
        // arrives a moment later and in two pieces, as a pipe may give it.
        const now=shell.level;
        setTimeout(()=>{out.data?.('level '+now);out.data?.(' 0\n');},5);
      }}};
    shells.push(shell);return shell;
  };
  return shells;
}

test('a level is checked before anything moves',()=> {
  assert.deepEqual(validateAction({type:'volume',level:34.6}),{type:'volume',level:35});
  for(const bad of [{type:'volume'},{type:'volume',level:'40'},{type:'volume',level:-1},{type:'volume',level:101},{type:'volume',level:NaN}])
    assert.throws(()=>validateAction(bad),/Invalid volume/,JSON.stringify(bad));
});

test('the volume is read and set as a number through the one PowerShell',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  const shells=pretendShell(browser);
  assert.equal(browser.volumeKnown(),null,'nothing is known before the first read');
  assert.deepEqual(await browser.volumeLevel(),{level:30,max:100,muted:false});
  assert.deepEqual(await browser.volumeSet(47.4),{level:47,max:100,muted:false});
  assert.deepEqual(await browser.volumeSet(400),{level:100,max:100,muted:false},'held to the range');
  await browser.volumeKey('volume_up');
  assert.equal(shells.length,1,'the keys and the numbers share one PowerShell');
  assert.deepEqual(shells[0].written,['get\n','set 47\n','set 100\n','volume_up\n']);
  assert.equal(browser.volumeHasLevel,true);
  const known=browser.volumeKnown();
  assert.equal(known.level,100);
  assert.ok(known.age>1000,'a key press makes the number old, so the phone asks again');
});

test('answers come back in the order they were asked',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  pretendShell(browser);
  const got=await Promise.all([browser.volumeSet(10),browser.volumeSet(20),browser.volumeLevel()]);
  assert.deepEqual(got.map(g=>g.level),[10,20,20]);
});

test('an older volume.ps1 with no numbers is found once, and never waited on again',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  const shells=pretendShell(browser,{numbers:false});
  assert.equal(await browser.volumeAsk('get',60),null);
  assert.equal(browser.volumeHasLevel,false);
  const t0=Date.now();
  assert.equal(await browser.volumeSet(50),null);
  assert.ok(Date.now()-t0<20,'no second wait');
  await browser.volumeKey('volume_down');
  assert.deepEqual(shells[0].written,['get\n','volume_down\n'],'the keys still go');
});

test('off Windows the volume has no number',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  if(process.platform!=='win32') assert.equal(await browser.volumeLevel(),null);
});

test('the server sets it, says it in the status, and a level never waits behind a slow press',async t=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  const shells=pretendShell(browser);
  // Every page press on this stand-in takes 400 ms.
  let slow=0;
  browser.status=async()=>({connected:true,title:'Test',url:'https://example.com/'});
  browser.wake=async()=>false;
  browser.input=async()=>{slow++;await sleep(400);};
  const app=createApp({browser,gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const headers={Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY};
  const actions=list=>fetch(base+'/api/actions',{method:'POST',headers,body:JSON.stringify({actions:list})}).then(async r=>[r.status,await r.json()]);
  const get=path=>fetch(base+path,{headers:{'X-Jarvis-Gateway':KEY}}).then(async r=>[r.status,await r.json()]);

  let [status,body]=await get('/api/status');
  assert.equal(status,200);
  assert.ok(!body.features.includes('volume_level') && !body.volume,'before the first read the room does not claim a number');
  assert.deepEqual(await get('/api/volume'),[200,{ok:true,level:30,max:100,muted:false}]);
  [status,body]=await get('/api/status');
  assert.ok(body.features.includes('volume_level'));
  assert.equal(body.volume.level,30);

  const press=actions([{type:'key',key:'down'}]);          // 400 ms on the page
  await sleep(40);
  const t0=Date.now();
  assert.deepEqual(await actions([{type:'volume',level:55}]),[200,{ok:true,message:'Volume 55',volume:{level:55,max:100,muted:false}}]);
  assert.ok(Date.now()-t0<250,'the level did not wait for the press: '+(Date.now()-t0)+' ms');
  await press;
  assert.equal(slow,1);
  assert.equal(shells[0].level,55);
  assert.equal((await get('/api/volume'))[1].level,55);
  assert.equal((await fetch(base+'/api/volume')).status,401,'not for a stranger');
  assert.equal((await actions([{type:'volume',level:500}]))[0],400);
});

test('a room whose volume has no number says so, and the phone falls back to the keys',async t=> {
  const browser={status:async()=>({connected:true,title:'Test'}),wake:async()=>false,input:async()=>{}};
  const app=createApp({browser,gateway:{key:KEY,peers:['127.0.0.1']}});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const headers={Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1','X-Jarvis-Gateway':KEY};
  const r=await fetch(base+'/api/actions',{method:'POST',headers,body:JSON.stringify({actions:[{type:'volume',level:40}]})});
  assert.equal(r.status,409);
  assert.match((await r.json()).error,/one step at a time/);
  assert.equal((await fetch(base+'/api/volume',{headers:{'X-Jarvis-Gateway':KEY}})).status,409);
});

test('volume.ps1 reads and sets the speaker Windows plays through, and answers every ask',()=> {
  const ps1=readFileSync(new URL('../volume.ps1',import.meta.url),'utf8');
  assert.match(ps1,/GetMasterVolumeLevelScalar/);
  assert.match(ps1,/SetMasterVolumeLevelScalar/);
  assert.match(ps1,/\$name -eq 'get' -or \$name -match '\^set \(\\d\{1,3\}\)\$'/);
  assert.match(ps1,/\[Console\]::Out\.WriteLine\(\$said\); \[Console\]::Out\.Flush\(\)/);
  assert.match(ps1,/catch \{ \$said = 'level none' \}/,'an ask that fails still gets a line back');
  // The Core Audio interface must list its functions in Windows' own order:
  // a function out of place is another function.
  const order=['RegisterControlChangeNotify','UnregisterControlChangeNotify','GetChannelCount','SetMasterVolumeLevel(','SetMasterVolumeLevelScalar(',
    'GetMasterVolumeLevel(','GetMasterVolumeLevelScalar(','SetChannelVolumeLevel(','SetChannelVolumeLevelScalar(','GetChannelVolumeLevel(','GetChannelVolumeLevelScalar(','int SetMute(','int GetMute('];
  const body=ps1.slice(ps1.indexOf('interface IJarvisEndpointVolume'),ps1.indexOf('interface IJarvisDevice '));
  const at=order.map(name=>body.indexOf(name));
  assert.ok(at.every(i=>i>=0),'every function is declared');
  assert.deepEqual(at,[...at].sort((a,b)=>a-b));
});
