// The phone remote that changes with the TV (Chris, 2026-10-02): the living
// room's half. A pasted link opens on the TV but never one of the house's
// own machines, a tap on the phone's picture clicks that spot, the picture is
// one still per ask, and a press that goes somewhere new wakes the screen and
// goes instead of only waking it.
import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { readFileSync } from 'node:fs';
import { createApp, checkedLink, validateAction } from '../server.mjs';
import { Browser, mediaScript, mediaCall } from '../browser.mjs';

test('a pasted link opens only when it is a public web page',()=> {
  assert.equal(checkedLink('youtu.be/abc'),'https://youtu.be/abc');
  assert.equal(checkedLink(' tiktok.com/@a/video/1 '),'https://tiktok.com/@a/video/1');
  assert.equal(checkedLink('https://8.8.8.8/x'),'https://8.8.8.8/x');
  for(const bad of ['http://127.0.0.1:18140/','localhost:3000','https://192.168.1.142/','https://10.0.0.1',
    'https://172.20.1.1/','https://100.70.1.1/','https://[::1]/','http://0x7f.1/','http://2130706433/',
    'https://x.0x7f/','https://tv.local/','javascript:alert(1)','mailto:a@b.com','ftp://x.com',
    'https://u:p@x.com','',null,'x'.repeat(2001)])
    assert.throws(()=>checkedLink(bad),undefined,String(bad));
  assert.deepEqual(validateAction({type:'open',url:'youtube.com/watch?v=1'}),{type:'open',url:'https://youtube.com/watch?v=1'});
  assert.throws(()=>validateAction({type:'open',url:'http://127.0.0.1/'}));
});

test('a tap on the picture is a share of the screen',()=> {
  assert.deepEqual(validateAction({type:'click',x:0.5,y:0.25}),{type:'click',button:'left',x:0.5,y:0.25});
  assert.deepEqual(validateAction({type:'click'}),{type:'click',button:'left'});
  for(const bad of [{type:'click',x:1.5,y:0},{type:'click',x:0.5},{type:'click',x:'0.5',y:0.5},{type:'click',x:NaN,y:0.5}])
    assert.throws(()=>validateAction(bad),undefined,JSON.stringify(bad));
});

test('the browser moves the pointer to the tapped spot before it clicks',async ()=> {
  const sent=[];
  const session={send:async(method,params)=> {
    sent.push([method,params]);
    if(method==='Runtime.evaluate' && /innerWidth/.test(params.expression)) return {result:{value:{w:1001,h:501}}};
    return {result:{}};
  }};
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x'});
  browser.active=async()=>({page:{id:'p'},session});
  await browser.input({type:'click',button:'left',x:0.5,y:0.2});
  const mouse=sent.filter(([m])=>m==='Input.dispatchMouseEvent').map(([,p])=>[p.type,p.x,p.y]);
  assert.deepEqual(mouse,[['mouseMoved',500,100],['mousePressed',500,100],['mouseReleased',500,100]]);
});

test('the picture is one small JPEG of the page on screen',async ()=> {
  const sent=[];
  const session={send:async(method,params)=> {
    sent.push([method,params]);
    if(method==='Runtime.evaluate') return {result:{value:{w:1920,h:1080}}};
    if(method==='Page.captureScreenshot') return {data:Buffer.from('jpeg').toString('base64')};
    return {};
  }};
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x'});
  browser.active=async()=>({page:{id:'p'},session});
  const jpeg=await browser.shot();
  assert.equal(jpeg.toString(),'jpeg');
  const shot=sent.find(([m])=>m==='Page.captureScreenshot')[1];
  assert.equal(shot.format,'jpeg');
  assert.equal(shot.clip.scale,0.5);
});

test('links, the picture and a press that goes somewhere wake the screen and go',async t=> {
  const seen=[];let asleep=true;
  const browser={status:async()=>({connected:true,title:'Home',url:'http://127.0.0.1:1/tv'}),home:'http://127.0.0.1:1/tv',
    wake:async()=> {const was=asleep;asleep=false;seen.push({wake:was});return was;},
    navigate:async url=> {seen.push({url});return {url};},
    homePage:async()=> {seen.push({home:true});return {message:'Home'};},
    shot:async()=>Buffer.from([0xff,0xd8,1,2]),
    input:async action=> {seen.push(action);}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie)=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await fetch(base+'/api/shot')).status,401);
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  // A link while the screensaver runs wakes it and opens, in one press.
  const opened=await (await post('/api/actions',{actions:[{type:'open',url:'https://www.youtube.com/watch?v=abc'}]},cookie)).json();
  assert.equal(opened.message,'Opened YouTube');
  assert.deepEqual(seen.slice(0,2),[{wake:true},{url:'https://www.youtube.com/watch?v=abc'}]);
  // Any other press while asleep only wakes.
  asleep=true;seen.length=0;
  const woke=await (await post('/api/actions',{actions:[{type:'key',key:'enter'}]},cookie)).json();
  assert.equal(woke.woke,true);assert.deepEqual(seen,[{wake:true}]);
  // The picture.
  const shot=await fetch(base+'/api/shot',{headers:{Cookie:cookie}});
  assert.equal(shot.status,200);assert.equal(shot.headers.get('content-type'),'image/jpeg');
  assert.deepEqual([...new Uint8Array(await shot.arrayBuffer())],[0xff,0xd8,1,2]);
  // A tap on it reaches the browser with its spot.
  seen.length=0;
  assert.equal((await post('/api/actions',{actions:[{type:'click',x:0.25,y:0.75}]},cookie)).status,200);
  assert.deepEqual(seen.at(-1),{type:'click',button:'left',x:0.25,y:0.75});
  // The recent row takes an app's link.
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  assert.equal(status.recent[0],'youtube');
});

// The shared script (tvos/media.js) in a small pretend page: enough DOM for
// full screen and a music player's bar.
function page({host='www.youtube.com',fullscreen=null,buttons=[],metadata=null,video=null}={}) {
  const nodes=buttons.map(b=>({tagName:'BUTTON',...b,
    getAttribute:k=>b.attrs?.[k] ?? null,getBoundingClientRect:()=>({width:10,height:10}),
    click() {this.clicked=(this.clicked||0)+1;},shadowRoot:null,innerText:b.text||''}));
  const document={
    fullscreenElement:fullscreen,
    querySelector(q) {return this.querySelectorAll(q)[0] || null;},
    querySelectorAll(q) {
      if(q==='video, audio') return video?[video]:[];
      if(q==='*') return nodes;
      return nodes.filter(n=>q.split(',').some(part=>n.match?.(part.trim())));
    },
    exitFullscreen() {this.exited=true;},
  };
  return {location:{hostname:host,pathname:'/x'},document,navigator:{mediaSession:{metadata}},window:{}};
}
const run=(env,verb,arg={})=>new Function('location','document','navigator','window',
  'return '+mediaCall(mediaScript(),verb,arg))(env.location,env.document,env.navigator,env.window);

test('full screen and its way out are two buttons, never a toggle',()=> {
  const video={tagName:'VIDEO',readyState:4,currentTime:5,duration:100,paused:false,textTracks:[],
    getBoundingClientRect:()=>({width:800,height:450}),parentElement:{requestFullscreen() {video.asked=true;}}};
  const flat=page({host:'example.com',video});
  assert.equal(run(flat,'status').fullscreen,false);
  assert.equal(run(flat,'exit_fullscreen').say,'Not full screen');
  assert.equal(run(flat,'fullscreen').say,'Full screen');assert.ok(video.asked);
  const full=page({host:'example.com',video,fullscreen:{}});
  assert.equal(run(full,'status').fullscreen,true);
  assert.equal(run(full,'fullscreen').say,'Already full screen');
  assert.equal(run(full,'exit_fullscreen').say,'Full screen off');assert.ok(full.document.exited);
});

test('a music player is read off its own bar, and its buttons are pressed',()=> {
  const sel=(id,extra={})=>({match:q=>q===`[data-testid="${id}"]`,...extra});
  const env=page({host:'open.spotify.com',metadata:{title:'Song',artist:'Band'},buttons:[
    sel('control-button-playpause',{attrs:{'aria-label':'Pause'}}),
    sel('control-button-skip-forward',{attrs:{'aria-label':'Next'}}),
    sel('control-button-skip-back',{attrs:{'aria-label':'Previous'}}),
    sel('control-button-shuffle',{attrs:{'aria-label':'Enable shuffle','aria-checked':'false'}}),
  ]});
  const now=run(env,'status');
  assert.equal(now.kind,'music');assert.equal(now.title,'Song');assert.equal(now.artist,'Band');
  assert.equal(now.paused,false);assert.equal(now.next,true);assert.equal(now.previous,true);assert.equal(now.shuffle,false);
  assert.equal(run(env,'next').say,'Next song');
  assert.equal(run(env,'shuffle').say,'Shuffle on');
  assert.equal(run(env,'pause').ok,true);
  assert.equal(run(env,'captions').ok,false);
});

test('the shared script is the one the P3 copy reads',()=> {
  assert.equal(mediaScript(),readFileSync(new URL('../../tvos/media.js',import.meta.url),'utf8').trim());
});

test('the TV window fills the screen, from maximized too',async ()=> {
  const sent=[];let state='maximized';
  const session={send:async(method,params)=> {
    sent.push([method,params]);
    if(method==='Browser.getWindowForTarget') return {windowId:7,bounds:{windowState:state}};
    return {};
  }};
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x'});
  await browser.fill(session,'home');
  assert.deepEqual(sent.filter(([m])=>m==='Browser.setWindowBounds').map(([,p])=>p.bounds.windowState),['normal','fullscreen']);
  sent.length=0;state='fullscreen';
  await browser.fill(session,'home');
  assert.equal(sent.filter(([m])=>m==='Browser.setWindowBounds').length,0,'a full window is left alone');
  await browser.fill({send:async()=>{throw new Error('closed');}},'home');   // never throws
});

// Chris, 2026-10-02, after trying the TV himself: "full screen doesn't work
// sometimes." The pad's Full screen button sent F11, Chrome's own key, so a
// press took the whole window out of full screen and showed the tabs and the
// taskbar. It is now the video's own full screen, like the Video face's.
test('the pad\'s Full screen button is the video\'s full screen, on or off',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x'});
  browser.homeId='home';
  let full=false,video=true,filled=0;const asked=[];
  const session={send:async(method,params)=> {
    if(method==='Runtime.evaluate' && /fullscreenElement/.test(params.expression)) return {result:{value:full}};
    return {};
  }};
  browser.active=async()=>({page:{id:'app'},session});
  browser.media=async verb=> {
    asked.push(verb);
    if(!video) throw Object.assign(new Error('Nothing is playing on this page.'),{status:409});
    full=verb==='fullscreen';
    return {ok:true,found:true,say:full?'Full screen':'Full screen off',fullscreen:full};
  };
  browser.fill=async()=>{filled++;};
  assert.equal((await browser.fullscreenKey()).say,'Full screen');
  assert.equal((await browser.fullscreenKey()).say,'Full screen off');
  assert.deepEqual(asked,['fullscreen','exit_fullscreen']);
  assert.equal(filled,0,'the window is left alone while a video takes the press');
  // No video on the page: the window is only made to fill the TV again.
  video=false;
  assert.equal(await browser.fullscreenKey(),null);
  assert.equal(filled,1);
  // The same key through input(), and never a key to Chrome.
  const keysSent=[];
  session.send=async(method,params)=> {if(method==='Input.dispatchKeyEvent') keysSent.push(params.key);return {result:{value:false}};};
  await browser.input({type:'key',key:'fullscreen'});
  assert.deepEqual(keysSent,[]);
});

test('the Full screen key answers with what the video did',async t=> {
  let got={ok:true,found:true,say:'Full screen',fullscreen:true,title:'A film',at:5,length:600,paused:false};
  const browser={status:async()=>({connected:true,title:'YouTube',url:'https://www.youtube.com/watch?v=x'}),home:'http://127.0.0.1:1/tv',
    wake:async()=>false,fullscreenKey:async()=>got,input:async()=>{throw new Error('the key went to the page');}};
  const app=createApp({browser});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=> {app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  const post=(path,body,cookie)=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  const cookie=(await post('/api/pair',{pin:app.pairing.pin})).headers.get('set-cookie').split(';')[0];
  const on=await (await post('/api/actions',{actions:[{type:'key',key:'fullscreen'}]},cookie)).json();
  assert.equal(on.message,'Full screen');assert.equal(on.media.fullscreen,true);
  got=null;
  const none=await (await post('/api/actions',{actions:[{type:'key',key:'fullscreen'}]},cookie)).json();
  assert.equal(none.message,'No video on this page');
});

// "Sound is very buggy" (the same night). Every volume press started a new
// PowerShell and compiled the key code again, 0.4 s each time on the P3.
test('the volume keys share one PowerShell that stays open',async ()=> {
  const browser=new Browser({home:'http://127.0.0.1:1/tv',profile:'/tmp/x',volumeScript:'volume.ps1'});
  const shells=[];
  browser.spawnVolume=()=> {
    const handlers={},written=[];
    const shell={written,stdin:{write:line=>written.push(line),on:()=>{}},on:(name,fn)=>{handlers[name]=fn;},handlers};
    shells.push(shell);return shell;
  };
  for(const key of ['volume_up','volume_up','volume_down','mute']) await browser.volumeKey(key);
  assert.equal(shells.length,1,'one PowerShell for every press');
  assert.deepEqual(shells[0].written,['volume_up\n','volume_up\n','volume_down\n','mute\n']);
  // It ended (the P3 woke from sleep, say): the next press starts another.
  shells[0].handlers.exit(0);
  await browser.volumeKey('volume_up');
  assert.equal(shells.length,2);
  assert.deepEqual(shells[1].written,['volume_up\n']);
});

test('volume.ps1 takes one press, or stays open and takes a line for each',()=> {
  const ps1=readFileSync(new URL('../volume.ps1',import.meta.url),'utf8');
  assert.match(ps1,/\[switch\]\$Serve/);
  assert.match(ps1,/\[Console\]::In\.ReadLine\(\)/);
  assert.match(ps1,/\[JarvisVolume\]::Press\(\$keys\[\$Action\]\)/);
});
