// The last three apps wait behind Home (Chris, 2026-12-18): a real Chrome,
// three small sites on three addresses, and the Browser that drives the P3.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser, PARK_MAX } from '../browser.mjs';

const binary=process.env.JARVIS_TEST_BROWSER || (process.platform==='win32'?'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const read=async(browser,id,expression)=> {
  const page=(await browser.pages()).find(p=>p.id===id);
  return (await (await browser.session(page)).send('Runtime.evaluate',{expression,returnByValue:true})).result?.value;
};

test('real browser: the last three apps wait behind Home, paused, and come back with no load',{skip:!existsSync(binary),timeout:60000},async t=> {
  const profile=mkdtempSync(join(tmpdir(),'jarvis-park-'));
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const port=probe.address().port;await new Promise(r=>probe.close(r));
  // Every load of a page is counted, so a page that comes back without a load is seen.
  let loads=0;
  const site=http.createServer((req,res)=> {
    res.setHeader('Content-Type','text/html');
    if(req.url==='/tv') return res.end('<!doctype html><title>Home</title><body>Home</body>');
    loads++;
    res.end(`<!doctype html><title>${req.headers.host}</title><body>app<script>window.born=Math.random()</script></body>`);
  });
  site.listen(0,'127.0.0.1');await once(site,'listening');
  const at=site.address().port;
  const browser=new Browser({home:`http://127.0.0.1:${at}/tv`,profile,port,headless:true,binary});
  t.after(async()=> {await browser.close();site.closeAllConnections();site.close();await sleep(300);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  // Four sites: 127.0.0.1, localhost, and two names under .localhost.
  const sites=[`http://127.0.0.1:${at}/a`,`http://localhost:${at}/b`,`http://one.localhost:${at}/c`,`http://two.localhost:${at}/d`];
  const tabs=[];
  for(const url of sites) {
    await browser.navigate(url,{park:true});
    tabs.push(browser.activeId);
    assert.notEqual(browser.activeId,browser.homeId,'the app is in front');
    await browser.homePage({park:true});
    assert.equal(browser.activeId,browser.homeId,'Home is in front');
  }
  assert.equal(PARK_MAX,3);
  assert.deepEqual(browser.parkedTabs.map(t=>t.id),tabs.slice(1).reverse(),'the newest three wait, the oldest is let go');
  assert.equal((await browser.pages()).length,4,'Home and three apps');
  const born=await read(browser,tabs[1],'window.born');
  const before=loads;
  assert.ok(await browser.unpark(url=>url.includes('localhost:'+at+'/b')),'the oldest of the three comes back');
  assert.equal(browser.activeId,tabs[1]);
  assert.equal(await read(browser,tabs[1],'window.born'),born,'the same page, not a new one');
  assert.equal(loads,before,'nothing loaded');
  // From inside that app, another parked one: the one on screen waits in its place.
  assert.ok(await browser.unpark(url=>url.includes('two.localhost')));
  assert.equal(browser.activeId,tabs[3]);
  assert.deepEqual(browser.parkedTabs.map(t=>t.id),[tabs[1],tabs[2]]);
  // The same site again from inside it loads in place, with no second tab.
  await browser.navigate(`http://two.localhost:${at}/e`,{park:true});
  assert.equal(browser.activeId,tabs[3]);
  assert.equal((await browser.pages()).length,4);
  // The screensaver's way home lets every app go.
  await browser.homePage();
  assert.deepEqual(browser.parkedTabs,[]);
  assert.equal((await browser.pages()).length,1);
});
