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

test('real browser: launcher, pairing, phone controls, trusted clicks, Unicode, scrolling and Home', {skip:!existsSync(binary),timeout:45000}, async t=> {
  const profile=mkdtempSync(join(tmpdir(),'jarvis-browser-'));
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const cdpPort=probe.address().port;await new Promise(resolve=>probe.close(resolve));
  const fixture=http.createServer((req,res)=> {res.setHeader('Content-Type','text/html');res.end('<!doctype html><title>Jarvis input fixture</title><body style="height:3000px"><script>document.addEventListener("keydown",e=>window.lastKey=e.key)</script><button id="click" oncontextmenu="window.rightClicked=event.isTrusted;event.preventDefault()" style="position:absolute;left:20px;top:20px;width:150px;height:70px" onclick="window.clicked=event.isTrusted">Click me</button><input id="text" style="position:absolute;left:20px;top:120px;width:300px;height:70px"><p style="position:absolute;top:500px">Scroll fixture</p></body>');});
  fixture.listen(0,'127.0.0.1');await once(fixture,'listening');
  const browser=new Browser({home:'',profile,port:cdpPort,headless:true,binary});
  const lightActions=[];
  const lights={snapshot:async()=>({ok:true,lights:[{name:'Living room lamp',room:'living room',supports:['turn','brightness','color'],on:true,brightness:40,color:'ff8800'},{name:'living room TV light',room:'living room',supports:['turn','brightness','color'],on:true,brightness:70,color:'6020ff'},{name:'Living room ikea lamp',room:'living room',supports:['turn'],on:true,brightness:100}]}),set:async patch=>{lightActions.push(patch);return {ok:true,message:'Control accepted'};}};
  const ambient={snapshot:async()=>({available:true,weather:{temp:61,sky:'clear',low:52,fresh:true},wallpapers:[],music:null})};
  const app=createApp({browser,lights,ambient,pairing:new Pairing()});app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  const base='http://127.0.0.1:'+app.server.address().port;browser.home=base+'/tv';
  t.after(async()=> {await browser.close();app.server.closeAllConnections();app.server.close();fixture.closeAllConnections();fixture.close();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  await until(()=>evalPage(browser,'document.querySelectorAll("[data-service]").length'),n=>n===26);
  assert.equal(await evalPage(browser,'document.querySelector("#tv-code").textContent'),app.pairing.pin);
  const homePages=await browser.pages();const home=homePages.find(p=>p.id===browser.homeId);const homeSession=await browser.session(home);
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1280,height:720,deviceScaleFactor:1,mobile:false});
  assert.equal(await evalPage(browser,'document.documentElement.scrollWidth<=innerWidth'),true);
  await until(()=>evalPage(browser,'document.querySelector("[data-temperature]").textContent'),s=>s==='61°');
  assert.equal(await evalPage(browser,'[...document.querySelectorAll("[data-services=main] img")].every(i=>i.complete&&i.naturalWidth>0)'),true,'logos are local images');
  await capture(homeSession,'tv');
  await homeSession.send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  assert.equal(await evalPage(browser,'document.querySelector(".pair-card").getBoundingClientRect().bottom<=1080'),true);
  await capture(homeSession,'tv-1080');
  await evalPage(browser,`document.querySelector('[data-mode=more]').click()`);
  await capture(homeSession,'tv-more');
  await evalPage(browser,`document.querySelector('[data-panel=more] [data-mode=apps]').click();document.querySelector('[data-mode=livingroom]').click()`);
  await until(()=>evalPage(browser,'document.querySelectorAll(".light-card").length'),n=>n===3);
  await capture(homeSession,'tv-room');
  await evalPage(browser,'window.jarvisStage.sleep("aurora")');
  await capture(homeSession,'standby-aurora');
  assert.equal(await browser.wake(),true);
  await until(()=>evalPage(browser,'document.querySelector("#standby").hidden'),Boolean);
  assert.equal(await evalPage(browser,'document.querySelector("[data-panel=apps]").hidden'),false);
  await evalPage(browser,'window.jarvisStage.sleep("generative")');
  await sleep(1000);await capture(homeSession,'standby-generative');
  await browser.input({type:'key',key:'enter'});
  await until(()=>evalPage(browser,'document.querySelector("#standby").hidden'),Boolean);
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
  assert.equal(await pe('document.querySelectorAll("[data-service]").length'),26);
  await capture(phoneSession,'phone-remote-390');
  await phoneSession.send('Emulation.setDeviceMetricsOverride',{width:320,height:720,deviceScaleFactor:1,mobile:true});
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true,'phone layout fits 320px');
  await capture(phoneSession,'phone-touchpad');
  await pe(`document.querySelector('[data-mode="apps"]').click()`);
  assert.equal(await pe('document.documentElement.scrollWidth<=innerWidth'),true);
  await capture(phoneSession,'phone-apps');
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
  await evalPage(browser,'scrollTo(0,0)');
  await browser.input({type:'move',dx:-1000,dy:-1000});await browser.input({type:'move',dx:50,dy:50});
  await pe(`(() => {const pad=document.querySelector('#touchpad');pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:10,clientX:50,clientY:100,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'window.rightClicked'),Boolean);
  await pe(`document.querySelector('#touchpad').dispatchEvent(new PointerEvent('pointerup',{pointerId:10,clientX:50,clientY:100,bubbles:true}));document.querySelector('[data-pad-mode=arrows]').click()`);
  await capture(phoneSession,'phone-arrows');
  await pe(`(() => {const pad=document.querySelector('#touchpad');pad.dispatchEvent(new PointerEvent('pointerdown',{pointerId:11,clientX:30,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointermove',{pointerId:11,clientX:100,clientY:100,bubbles:true}));pad.dispatchEvent(new PointerEvent('pointerup',{pointerId:11,clientX:100,clientY:100,bubbles:true}));})()`);
  await until(()=>evalPage(browser,'window.lastKey'),key=>key==='ArrowRight');
  assert.equal(await pe('document.querySelector("#pad-direction").textContent'),'Right');
  await pe(`document.querySelector('[data-action="home"]').click()`);
  await until(()=>browser.pages(),pages=>pages.length===1 && pages[0].id===browser.homeId);
  // Home also closes the remote tab in this QA profile; real phones are on
  // their own devices and never belong to the TV browser's tab set.
  assert.ok(homeSession);
});
