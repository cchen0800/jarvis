// No scroll bars on the TV (Chris, 2026-10-25, over Prime Video). Two ways
// in: --hide-scrollbars when this server launches Chrome, and
// Emulation.setScrollbarsHidden on each page of a Chrome that was already
// running. Both run a real headless Chrome; a page is still scrollable.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser, CDP } from '../browser.mjs';

const binary=process.env.JARVIS_TEST_BROWSER || (process.platform==='win32'?'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const BAR='innerWidth-document.documentElement.clientWidth';

async function freePort() {
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');
  const port=probe.address().port;await new Promise(resolve=>probe.close(resolve));return port;
}
async function tallPage(t) {
  const site=http.createServer((req,res)=> {res.setHeader('Content-Type','text/html');res.end('<!doctype html><title>Tall</title><body style="height:4000px">A tall page</body>');});
  site.listen(0,'127.0.0.1');await once(site,'listening');
  t.after(()=> {site.closeAllConnections();site.close();});
  return 'http://127.0.0.1:'+site.address().port+'/';
}
async function read(browser,expression) {
  const {session}=await browser.active();
  return (await session.send('Runtime.evaluate',{expression,returnByValue:true})).result?.value;
}
async function settle(browser,url) {
  for(let i=0;i<40 && await read(browser,'location.href+document.readyState')!==url+'complete';i++) await sleep(100);
}

test('a Chrome this server launches shows no scroll bar, and the page still scrolls',{skip:!existsSync(binary),timeout:30000},async t=> {
  const url=await tallPage(t);
  const profile=mkdtempSync(join(tmpdir(),'jarvis-bars-'));
  const browser=new Browser({home:url,profile,port:await freePort(),headless:true,binary});
  t.after(async()=> {await browser.close();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  await settle(browser,url);
  assert.equal(await read(browser,BAR),0,'no scroll bar');
  assert.ok(await read(browser,'scrollTo(0,500),scrollY')>100,'the page still scrolls');
});

test('a Chrome that was already running loses its scroll bars on the next page',{skip:!existsSync(binary),timeout:30000},async t=> {
  const url=await tallPage(t);
  const profile=mkdtempSync(join(tmpdir(),'jarvis-bars-'));
  const port=await freePort();
  // Started the old way, with no --hide-scrollbars: the TV's Chrome before this change.
  const chrome=spawn(binary,['--headless=new','--remote-debugging-address=127.0.0.1','--remote-debugging-port='+port,'--user-data-dir='+profile,'--no-first-run','--window-size=1280,800',url],{stdio:'ignore'});
  t.after(async()=> {chrome.kill();await sleep(400);rmSync(profile,{recursive:true,force:true});});
  const browser=new Browser({home:url,profile,port,headless:true,binary});
  t.after(()=>browser.close());
  let pages=[];
  for(let i=0;i<60 && !pages.length;i++) {try {pages=await browser.pages();} catch {} if(!pages.length) await sleep(250);}
  browser.homeId=pages[0].id;browser.activeId=pages[0].id;
  // Read the bar first on a plain connection, before the server has a session on the page.
  const plain=new CDP(pages[0].webSocketDebuggerUrl);
  let before;
  for(let i=0;i<40;i++) {
    before=(await plain.send('Runtime.evaluate',{expression:`location.href===${JSON.stringify(url)} && document.readyState==='complete' ? ${BAR} : null`,returnByValue:true})).result?.value;
    if(before!==null) break;
    await sleep(100);
  }
  plain.close();
  // A Mac set to overlay scroll bars has none to hide; there is nothing to prove there.
  if(before===0) return t.skip('this machine draws no scroll bars');
  // The new tab loads the page once before the server reaches it, then
  // navigate() loads it again with the bars hidden: wait for that second load.
  await browser.navigate(url);
  // Read the app's own tab: a headless Chrome may say the first tab has the focus.
  const app=await browser.session((await browser.pages()).find(p=>p.id===browser.mediaId));
  const onApp=async expression=>(await app.send('Runtime.evaluate',{expression,returnByValue:true})).result?.value;
  let after;
  for(let i=0;i<40 && (after=await onApp(BAR))!==0;i++) await sleep(100);
  assert.equal(after,0,'no scroll bar after the server opens a page');
  assert.ok(await onApp('scrollTo(0,500),scrollY')>100,'the page still scrolls');
});
