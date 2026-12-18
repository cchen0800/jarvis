import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser } from '../browser.mjs';
import { createApp, Pairing } from '../server.mjs';

const binary=process.env.JARVIS_TEST_BROWSER || (process.platform==='win32'?'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function evalPage(browser,expression) {const {session}=await browser.active();const out=await session.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(out.exceptionDetails)throw new Error(out.exceptionDetails.text);return out.result?.value;}
async function until(read,check,ms=7000) {const end=Date.now()+ms;let value;while(Date.now()<end){value=await read();if(check(value))return value;await sleep(100);}throw new Error('Browser did not reach expected state: '+JSON.stringify(value));}
async function capture(session,name) {
  if(!process.env.JARVIS_QA_DIR)return;
  mkdirSync(process.env.JARVIS_QA_DIR,{recursive:true});
  const result=await session.send('Page.captureScreenshot',{format:'png'});
  writeFileSync(join(process.env.JARVIS_QA_DIR,name+'.png'),Buffer.from(result.data,'base64'));
}
async function fixtureImages(session) {
  session.socket.addEventListener('message',event=> {
    const message=JSON.parse(event.data);
    if(message.method==='Fetch.requestPaused') session.send('Fetch.fulfillRequest',{requestId:message.params.requestId,responseCode:200,responseHeaders:[{name:'Content-Type',value:'image/png'}],body:'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aHFAAAAAASUVORK5CYII='}).catch(()=>{});
  });
  await session.send('Fetch.enable',{patterns:[{urlPattern:'https://www.bing.com/jarvis-fixture-*'}]});
}

test('real browser: launcher, pairing, phone controls, trusted clicks, Unicode, scrolling and Home', {skip:!existsSync(binary),timeout:65000}, async t=> {
  const profile=mkdtempSync(join(tmpdir(),'jarvis-browser-'));
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const cdpPort=probe.address().port;await new Promise(resolve=>probe.close(resolve));
  const fixture=http.createServer((req,res)=> {res.setHeader('Content-Type','text/html');res.end('<!doctype html><title>Jarvis input fixture</title><body style="height:3000px"><script>document.addEventListener("keydown",e=>window.lastKey=e.key)</script><button id="click" oncontextmenu="window.rightClicked=event.isTrusted;event.preventDefault()" style="position:absolute;left:20px;top:20px;width:150px;height:70px" onclick="window.clicked=event.isTrusted">Click me</button><input id="text" style="position:absolute;left:20px;top:120px;width:300px;height:70px"><p style="position:absolute;top:500px">Scroll fixture</p></body>');});
  fixture.listen(0,'127.0.0.1');await once(fixture,'listening');
  const browser=new Browser({home:'',profile,port:cdpPort,headless:true,binary});
  const lightActions=[];
  const lights={snapshot:async()=>({ok:true,lights:[{name:'Living room lamp',room:'living room',supports:['turn','brightness','color'],on:true,brightness:40,color:'ff8800'},{name:'living room TV light',room:'living room',supports:['turn','brightness','color'],on:true,brightness:70,color:'6020ff'},{name:'Living room ikea lamp',room:'living room',supports:['turn'],on:true,brightness:100}]}),set:async patch=>{lightActions.push(patch);return {ok:true,message:'Control accepted'};}};
  const ambient={snapshot:async()=>({available:true,weather:{temp:61,sky:'clear',low:52,fresh:true},wallpapers:[{id:'1111111111111111',from:'bing',src:'https://www.bing.com/jarvis-fixture-one.jpg',title:'First photo',credit:'Photographer one'},{id:'2222222222222222',from:'bing',src:'https://www.bing.com/jarvis-fixture-two.jpg',title:'Second photo',credit:'Photographer two'}],music:null})};
  const app=createApp({browser,lights,ambient,pairing:new Pairing()});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  const base='http://127.0.0.1:'+app.server.address().port;browser.home=base+'/tv';
  t.after(async()=> {await browser.close();app.server.closeAllConnections();app.server.close();fixture.closeAllConnections();fixture.close();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  await until(()=>evalPage(browser,'document.querySelectorAll("[data-service]").length'),n=>n===33);
  assert.equal(await evalPage(browser,'document.querySelector("#tv-code").textContent'),app.pairing.pin);
  const homePages=await browser.pages();const home=homePages.find(p=>p.id===browser.homeId);const homeSession=await browser.session(home);
  await fixtureImages(homeSession);
  await homeSession.send('Page.reload');
  await until(()=>evalPage(browser,'document.querySelectorAll("[data-service]").length'),n=>n===33);
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  assert.equal(await evalPage(browser,'document.documentElement.scrollWidth<=innerWidth'),true);
  await until(()=>evalPage(browser,'document.querySelector(".home-date").textContent'),s=>s.includes('· 61° Clear'));
  assert.equal(await evalPage(browser,'[...document.querySelectorAll("[data-services=main] img")].every(i=>i.complete&&i.naturalWidth>0)'),true,'logos are local images');
  await capture(homeSession,'tv');
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  assert.equal(await evalPage(browser,'(() => {const r=document.querySelector("#tv-code").getBoundingClientRect(),u=document.querySelector("#remote-url").getBoundingClientRect();return r.width>0&&r.bottom<=1080&&r.right<=1920&&u.width>0&&u.bottom<=1080;})()'),true,'the pairing code and address stay on Home');
  await capture(homeSession,'tv-1080');
  // Home is one row of apps with light chips at the top right.
  await until(()=>evalPage(browser,'document.querySelectorAll(".home-chips .light-chip").length'),n=>n===3);
  assert.equal(await evalPage(browser,'document.querySelectorAll(".app-track > button").length'),10,'nine services and More services');
  await until(()=>evalPage(browser,'document.querySelector(".home-photo.on")?.src || ""'),src=>src.includes('jarvis-fixture-one'));
  await until(()=>evalPage(browser,'document.activeElement.dataset.service'),id=>id==='netflix');
  for (let i=0;i<5;i++) await browser.input({type:'key',key:'right'});
  assert.equal(await evalPage(browser,'document.activeElement.dataset.service'),'prime');
  assert.equal(await evalPage(browser,'document.querySelector(".app-track").style.transform'),'translateX(-840px)','the row slides so the focus sits third');
  assert.equal(await evalPage(browser,'document.querySelector(".focus-row [data-focused-caption]").textContent'),'Prime Video');
  await browser.input({type:'key',key:'up'});
  assert.equal(await evalPage(browser,'document.activeElement.dataset.lightPower'),'Living room lamp','Up goes to the light chips');
  await browser.input({type:'key',key:'right'});
  await browser.input({type:'key',key:'enter'});
  await until(async()=>lightActions.at(-1),a=>a?.name==='living room TV light' && a.on===false);
  lightActions.length=0;
  await browser.input({type:'key',key:'down'});
  assert.equal(await evalPage(browser,'document.activeElement.dataset.service'),'prime','Down comes back to the same tile');
  for (let i=0;i<9;i++) await browser.input({type:'key',key:'right'});
  assert.equal(await evalPage(browser,'document.activeElement.classList.contains("more-tile")'),true,'Right stops at More services');
  await browser.input({type:'key',key:'enter'});
  await until(()=>evalPage(browser,'document.querySelector("[data-panel=more]").hidden'),hidden=>hidden===false);
  await browser.input({type:'key',key:'escape'});
  await until(()=>evalPage(browser,'document.activeElement.classList.contains("more-tile")'),Boolean);
  await sleep(1200);
  assert.equal(await evalPage(browser,'document.getAnimations().filter(a=>a.effect?.getComputedTiming().iterations===Infinity && a.effect.target?.closest?.("[data-panel=apps]")).length'),0,'nothing on Home runs forever');
  await browser.input({type:'key',key:'escape'});
  await until(()=>evalPage(browser,'window.jarvisStage.status().sleeping'),Boolean);
  assert.equal(await browser.wake(),true,'Back on Home starts the screensaver');
  // Since 2026-10-09 the screensaver's scene stays under Home after a wake
  // (rested): only its clock and cards go.
  await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  await evalPage(browser,`document.querySelector('[data-mode=more]').click();document.querySelector('[data-panel=more] [data-mode=apps]').click();document.querySelector('[data-mode=livingroom]').click();document.querySelector('[data-panel=livingroom] [data-mode=apps]').click()`);
  await sleep(650);
  assert.equal(await evalPage(browser,'document.querySelectorAll("[data-panel]:not([hidden])").length'),1,'rapid transitions leave exactly one interactive panel');
  assert.equal(await evalPage(browser,'document.querySelectorAll(".transition-ghost").length'),0,'outgoing snapshots are cleaned up');
  await evalPage(browser,`document.querySelector('[data-mode=more]').click()`);
  await capture(homeSession,'tv-more');
  await evalPage(browser,`document.querySelector('[data-panel=more] [data-mode=apps]').click();document.querySelector('[data-mode=livingroom]').click()`);
  await until(()=>evalPage(browser,'document.querySelectorAll(".light-card").length'),n=>n===3);
  await capture(homeSession,'tv-room');
  await browser.standby('aurora');
  assert.equal((await browser.status()).ambient.rotating,false,'a chosen scene stays selected');
  await sleep(1300);
  await capture(homeSession,'standby-aurora');
  assert.equal(await browser.wake(),true);
  // Since 2026-10-09 the screensaver's scene stays under Home after a wake
  // (rested): only its clock and cards go.
  await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  assert.equal(await evalPage(browser,'document.querySelector("[data-panel=apps]").hidden'),false);
  await until(()=>evalPage(browser,'window.jarvisStage.status().available.includes("landscape")'),Boolean);
  const unavailable=await browser.standby('landscape','ffffffffffffffff');
  assert.match(unavailable.message,/unavailable/);
  assert.equal(await evalPage(browser,'window.jarvisStage.status().sleeping'),false,'unknown IDs cannot put the TV into ambient');
  await browser.standby('landscape','2222222222222222');
  await until(()=>evalPage(browser,`[...document.querySelectorAll('.jsb-photo.on')].map(n=>n.style.backgroundImage).join()`),bg=>bg.includes('jarvis-fixture-two'));
  assert.match(await evalPage(browser,'document.querySelector(".jsb-credit").textContent'),/Photographer two/);
  await until(()=>evalPage(browser,'document.querySelector(".home-photo.top")?.src || ""'),src=>src.includes('jarvis-fixture-two'));
  await evalPage(browser,'window.realNow=Date.now;Date.now=()=>window.realNow()+180001');
  await sleep(1150);
  assert.match(await evalPage(browser,`[...document.querySelectorAll('.jsb-photo.on')].map(n=>n.style.backgroundImage).join()`),/jarvis-fixture-two/,'selected photos stay pinned across a rotation interval');
  await evalPage(browser,'Date.now=window.realNow');
  for (const [width,height,name] of [[1600,1200,'wallpaper-4x3'],[2560,1080,'wallpaper-ultrawide'],[720,1280,'wallpaper-portrait']]) {
    await homeSession.send('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:false});
    await sleep(150);
    const coverage=await evalPage(browser,`(() => {const saver=document.querySelector('.jsb'),image=document.querySelector('.jsb-photo.on'),s=saver.getBoundingClientRect(),i=image.getBoundingClientRect(),clock=document.querySelector('.jsb-top .jsb-clock').getBoundingClientRect();return {root:saver.parentElement===document.body,full:s.left===0&&s.top===0&&s.width===innerWidth&&s.height===innerHeight,covered:i.left<=0&&i.top<=0&&i.right>=innerWidth&&i.bottom>=innerHeight,fit:getComputedStyle(image).backgroundSize,clock:clock.left>=0&&clock.top>=0&&clock.right<=innerWidth&&clock.bottom<=innerHeight};})()`);
    assert.deepEqual(coverage,{root:true,full:true,covered:true,fit:'cover',clock:true},name+' fills the viewport');
    await capture(homeSession,name);
  }
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  await browser.wake();await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  assert.equal(await evalPage(browser,'window.jarvisStage.sleep("music")'),false,'missing playback cannot show a fake music scene');
  await browser.ambientSettings(2);
  // The phone's Settings page picks the screensaver: a theme, kept across a
  // reload, is what an idle TV starts on.
  assert.equal((await browser.status()).ambient.saver,'smiski','Smiski until the phone picks');
  assert.deepEqual(await browser.keepSaver('12-moon-sea'),{message:'Screensaver saved.'});
  assert.equal((await browser.status()).ambient.sleeping,false,'keeping a screensaver does not start it');
  await homeSession.send('Page.reload');
  await until(()=>evalPage(browser,'window.jarvisStage?.status().idleMinutes'),n=>n===2);
  assert.equal((await browser.status()).ambient.idleMinutes,2,'idle preference persists on the TV and is visible to the remote');
  assert.equal((await browser.status()).ambient.saver,'12-moon-sea','the picked screensaver persists on the TV');
  await evalPage(browser,'window.realNow=Date.now;Date.now=()=>window.realNow()+121000');
  await until(()=>evalPage(browser,'window.jarvisStage.status().sleeping'),Boolean);
  await evalPage(browser,'Date.now=window.realNow');
  await until(()=>evalPage(browser,'document.querySelector(".jsb").dataset.scene'),s=>s==='12-moon-sea');
  assert.match(await evalPage(browser,'document.querySelector(".jsb-under iframe").src'),/\/themes\/12-moon-sea\.html$/,'an idle TV starts on the picked theme');
  await browser.wake();await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  // One Smiski clip, held up whatever the hour.
  await browser.standby('smiski-night');
  await until(()=>evalPage(browser,`[...document.querySelectorAll('.jsb-smiski video')].map(v=>v.getAttribute('src')||'').join()`),src=>src.includes('smiski-night.mp4'));
  assert.equal(await evalPage(browser,'document.querySelector(".jsb").dataset.scene'),'smiski');
  await browser.wake();await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  await assert.rejects(browser.keepSaver('music'),/not on the living room TV/);
  await browser.keepSaver('landscape','2222222222222222');
  assert.deepEqual([(await browser.status()).ambient.saver,(await browser.status()).ambient.saverWallpaper],['landscape','2222222222222222']);
  await browser.keepSaver('smiski');
  await browser.ambientSettings(5);
  await evalPage(browser,'window.jarvisStage.sleep("generative")');
  await sleep(1000);await capture(homeSession,'standby-generative');
  await browser.input({type:'key',key:'enter'});
  // Since 2026-10-09 the screensaver's scene stays under Home after a wake
  // (rested): only its clock and cards go.
  await until(()=>evalPage(browser,'document.querySelector(".jsb").hidden || document.querySelector(".jsb").classList.contains("rested")'),Boolean);
  assert.equal((await browser.pages()).length,1,'wake key is consumed, so it cannot launch a service');
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  await browser.navigate('http://127.0.0.1:'+fixture.address().port+'/');
  await until(()=>evalPage(browser,'document.title'),title=>title==='Jarvis input fixture');
  await browser.input({type:'move',dx:-360,dy:-260});await browser.input({type:'click',button:'left'});
  assert.equal(await evalPage(browser,'window.clicked'),true,'CDP delivers a trusted click to the page');
  await browser.input({type:'move',dx:0,dy:110});await browser.input({type:'click',button:'left'});
  await browser.input({type:'text',text:'café 🎬'});
  assert.equal(await evalPage(browser,'document.querySelector("#text").value'),'café 🎬');
  await browser.input({type:'move',dx:600,dy:200});await browser.input({type:'scroll',dx:0,dy:500});
  await until(()=>evalPage(browser,'scrollY'),y=>y>100);
  await browser.homePage();assert.equal((await browser.pages()).filter(p=>p.type==='page').length,1);
  await until(()=>evalPage(browser,'document.title'),title=>title==='Jarvis Living Room');

  // Exercise the actual phone page, including pairing and keyboard delivery.
  const phone=await browser.http('/json/new?'+encodeURIComponent(base+'/remote'),'PUT');const phoneSession=await browser.session(phone);
  await fixtureImages(phoneSession);
  const pe=async expression=> {const out=await phoneSession.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(out.exceptionDetails)throw new Error(out.exceptionDetails.text);return out.result?.value;};
  // This separate tab shares local browser cookies; revoke its auto-paired
  // TV cookie first so the phone UI must go through the pairing form.
  await pe(`fetch('/api/unpair',{method:'POST',headers:{'Content-Type':'application/json','X-Jarvis-Remote':'1'},body:'{}'})`);
  await phoneSession.send('Page.reload');
  await until(()=>pe('!document.querySelector("#pair-panel").hidden'),Boolean);
  await phoneSession.send('Emulation.setDeviceMetricsOverride',{width:390,height:844,deviceScaleFactor:1,mobile:true});
  await capture(phoneSession,'phone-pair');
  await pe(`document.querySelector('#pair-code').value=${JSON.stringify(app.pairing.pin)};document.querySelector('#pair-form').requestSubmit()`);
  await until(()=>pe('!document.querySelector("#controls").disabled'),Boolean);
  assert.equal(await pe('document.querySelectorAll("[data-service]").length'),32);
  await capture(phoneSession,'phone-remote-390');
  assert.equal(await pe('getComputedStyle(document.querySelector(".pad-modes")).position'),'absolute','pad mode switch stays at the top');
  await pe(`document.querySelector('#open-ambient').click()`);
  await until(()=>pe('document.querySelector("#ambient-sheet").open'),Boolean);
  await until(()=>pe('document.querySelector("[data-scene=sky]").disabled'),disabled=>disabled===false);
  assert.equal(await pe('document.querySelector("[data-scene=music]").disabled'),true,'Spotify scene requires real playback');
  await sleep(550);await capture(phoneSession,'phone-ambient');
  await pe(`document.querySelector('#open-wallpapers').click()`);
  await until(()=>pe('document.querySelectorAll("[data-wallpaper]").length'),n=>n===2);
  assert.equal(await pe('document.querySelector("#wallpaper-sheet").open'),true);
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true);
  await capture(phoneSession,'phone-wallpapers');
  await pe(`document.querySelector('[data-wallpaper-source=wallhaven]').click()`);
  assert.equal(await pe('document.querySelectorAll("[data-wallpaper]").length'),0);
  assert.equal(await pe('document.querySelector("#shuffle-wallpapers").disabled'),true);
  await pe(`document.querySelector('[data-close="wallpaper-sheet"]').click()`);
  await until(()=>pe('document.querySelector("#wallpaper-sheet").open'),open=>!open);
  await pe(`document.querySelector('[data-close="ambient-sheet"]').click()`);
  await until(()=>pe('document.querySelector("#ambient-sheet").open'),open=>!open);
  await phoneSession.send('Emulation.setDeviceMetricsOverride',{width:320,height:720,deviceScaleFactor:1,mobile:true});
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true,'phone layout fits 320px');
  await capture(phoneSession,'phone-touchpad');
  await pe(`document.querySelector('[data-mode="apps"]').click()`);
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true);
  await capture(phoneSession,'phone-apps');
  await pe(`document.querySelector('.apps-panel summary').click()`);
  await until(()=>pe('document.querySelector(".apps-panel details").open'),Boolean);
  await sleep(420);
  await pe(`document.querySelector('.apps-panel summary').click()`);
  await until(()=>pe('document.querySelector(".apps-panel details").open'),open=>!open);
  await phoneSession.send('Emulation.setEmulatedMedia',{features:[{name:'prefers-reduced-motion',value:'reduce'}]});
  await pe(`document.querySelector('[data-mode="remote"]').click();document.querySelector('#device-settings').click()`);
  assert.equal(await pe('document.querySelector("#settings-sheet").getAnimations().length'),0,'reduced motion skips sheet animations');
  await pe(`document.querySelector('[data-close="settings-sheet"]').click()`);
  assert.equal(await pe('document.querySelector("#settings-sheet").open'),false);
  await phoneSession.send('Emulation.setEmulatedMedia',{features:[]});
  await pe(`document.querySelector('[data-mode="livingroom"]').click()`);
  await until(()=>pe('document.querySelectorAll(".light-card").length'),n=>n===3);
  assert.equal(await pe('document.querySelectorAll(".light-card input[type=range]").length'),2,'a plug has no brightness or colour controls');
  assert.equal(await pe(`document.querySelector('[data-light="Living room ikea lamp"] .light-heading small').textContent`),'On','a smart plug never claims a brightness value');
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true,'room controls fit 320px');
  await capture(phoneSession,'phone-living-room');
  await pe(`document.querySelector('[data-light-all="off"]').click()`);
  await until(async()=>lightActions.at(-1),a=>a?.on===false);
  assert.deepEqual(lightActions.at(-1),{name:'all',on:false});
  await until(()=>pe('!document.querySelector("[data-light-all]").disabled'),Boolean);
  const originalStatus=browser.status.bind(browser);
  browser.status=async()=>({connected:false});
  await pe(`document.querySelector('#reconnect').click()`);
  await until(()=>pe('document.querySelector("#connection").textContent'),text=>text.includes('P3 is online'));
  assert.equal(await pe('document.querySelector("[data-light-all]").disabled'),false,'lights stay available without a browser');
  assert.equal(await pe('document.querySelector("[data-action=home]").disabled'),true);
  await pe(`document.querySelector('[data-light-all="on"]').click()`);
  await until(async()=>lightActions.at(-1),a=>a?.on===true);
  browser.status=originalStatus;await pe(`document.querySelector('#reconnect').click()`);
  await until(()=>pe('!document.querySelector("[data-action=home]").disabled'),Boolean);
  await browser.navigate('http://127.0.0.1:'+fixture.address().port+'/');
  await until(()=>evalPage(browser,'document.title'),title=>title==='Jarvis input fixture');
  await evalPage(browser,'document.querySelector("#text").focus()');
  await pe(`document.querySelector('#open-typing').click();document.querySelector('#keyboard-text').value='hello from phone';document.querySelector('#keyboard-form').requestSubmit(document.querySelector('#keyboard-form button'))`);
  await until(()=>evalPage(browser,'document.querySelector("#text").value'),text=>text==='hello from phone');
  await until(()=>pe('document.querySelector("#keyboard-text").value'),text=>text==='');
  await capture(phoneSession,'phone-typing');
  // Phone tap on the pad must be converted into a click on the TV page.
  await browser.input({type:'move',dx:-360,dy:-260});
  await pe(`document.querySelector('#typing-sheet').close();document.querySelector('[data-mode="remote"]').click();const pad=document.querySelector('#touchpad');pad.setPointerCapture=()=>{};pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:7,clientX:50,clientY:50,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointerup',{pointerId:7,clientX:50,clientY:50,bubbles:true}))`);
  await until(()=>evalPage(browser,'window.clicked'),value=>value===true);
  await pe(`(() => {const pad=document.querySelector('#touchpad');pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:8,clientX:50,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:9,clientX:100,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointermove',{pointerId:8,clientX:50,clientY:0,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointermove',{pointerId:9,clientX:100,clientY:0,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointercancel',{pointerId:8,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointercancel',{pointerId:9,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'scrollY'),value=>value>50);
  await evalPage(browser,'scrollTo(0,0);window.clicked=false;window.rightClicked=false');
  const cursorBefore={...browser.cursor};
  await pe(`(() => {const wheel=document.querySelector('#scroll-wheel');wheel.setPointerCapture=()=>{};for(const [type,y] of [['pointerdown',140],['pointermove',200],['pointerup',200]])wheel.dispatchEvent(new PointerEvent(type,{pointerId:19,clientX:300,clientY:y,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'scrollY'),value=>value>100);
  assert.deepEqual(browser.cursor,cursorBefore,'dedicated wheel never moves the TV pointer');
  assert.equal(await evalPage(browser,'window.clicked || window.rightClicked'),false,'wheel release cannot click');
  assert.equal(await pe('document.querySelector("#scroll-wheel").classList.contains("scrolling")'),false);
  await evalPage(browser,'scrollTo(0,0)');
  await browser.input({type:'move',dx:-1000,dy:-1000});await browser.input({type:'move',dx:50,dy:50});
  await pe(`(() => {const pad=document.querySelector('#touchpad');pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:10,clientX:50,clientY:100,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'window.rightClicked'),Boolean);
  await pe(`document.querySelector('#touchpad').dispatchEvent(new PointerEvent('pointerup',{pointerId:10,clientX:50,clientY:100,bubbles:true}));document.querySelector('[data-pad-mode=arrows]').click()`);
  await capture(phoneSession,'phone-arrows');
  await pe(`(() => {const pad=document.querySelector('#touchpad');pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:11,clientX:30,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointermove',{pointerId:11,clientX:100,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointerup',{pointerId:11,clientX:100,clientY:100,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'window.lastKey'),key=>key==='ArrowRight');
  assert.equal(await pe('document.querySelector("#pad-direction").textContent'),'Right');
  const parkedTab=browser.mediaId;
  await pe(`document.querySelector('[data-action="home"]').click()`);
  // Since 2026-10-25 Home parks the app's tab behind the home page, so the
  // same app comes back as it was. Every other tab closes: Home also closes
  // the remote tab in this QA profile; real phones are on their own devices
  // and never belong to the TV browser's tab set.
  await until(()=>browser.pages(),pages=>pages.length===2 && pages.some(p=>p.id===browser.homeId) && pages.some(p=>p.id===parkedTab));
  assert.equal(browser.activeId,browser.homeId,'the home page is in front');
  assert.ok(browser.parkedUrl(),'the app is parked');
  const back=await browser.unpark();
  assert.ok(back,'the parked app comes back');
  assert.equal(browser.activeId,parkedTab);
  // Since 2026-12-18 the last three apps wait behind Home. Another site
  // from inside this app: this one waits, paused, and the new one opens in
  // a tab of its own. Home keeps both, and either comes back with no load.
  const other='http://localhost:'+fixture.address().port+'/';
  await browser.navigate(other,{park:true});
  assert.notEqual(browser.activeId,parkedTab,'the new site is in front');
  assert.ok(browser.isParked(parkedTab),'the first app waits behind');
  const otherTab=browser.activeId;
  await browser.homePage({park:true});
  assert.deepEqual(browser.parkedTabs.map(t=>t.id),[otherTab,parkedTab]);
  await until(()=>browser.pages(),pages=>pages.length===3);
  assert.ok(await browser.unpark(url=>url.includes('127.0.0.1')),'the older app comes back');
  assert.equal(browser.activeId,parkedTab);
  assert.deepEqual(browser.parkedTabs.map(t=>t.id),[otherTab],'the other one still waits');
  await browser.homePage();
  await until(()=>browser.pages(),pages=>pages.length===1 && pages[0].id===browser.homeId);
  assert.ok(homeSession);
});
