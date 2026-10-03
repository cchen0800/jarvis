// The P3 after a power cut (2026-10-03): Chrome took longer to open than the
// server waited, and the server ran with no TV attached until a person
// restarted it. These tests use a pretend Chrome, so no browser opens.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Browser } from '../browser.mjs';
import { attachTv } from '../server.mjs';

const HOME='http://127.0.0.1:1/tv';
const homePage={id:'home',type:'page',url:HOME};

// A Browser whose Chrome is pretend. `answers` is what the debugging port
// says on each look: 'closed' (Chrome is not up yet) or a list of pages. The
// last answer repeats.
function pretend(answers,options={}) {
  const browser=new Browser({home:HOME,profile:'/tmp/x',startWait:300,...options});
  const seen={launches:0,looks:0,sent:[]};
  browser.launch=()=> {seen.launches++;browser.process={kill() {}};};
  browser.pages=async()=> {
    const answer=answers[Math.min(seen.looks++,answers.length-1)];
    if(answer==='closed') throw new Error('connect ECONNREFUSED');
    return answer;
  };
  browser.session=async()=>({send:async(method,params)=> {
    seen.sent.push(method);
    if(method==='Browser.getWindowForTarget') return {windowId:1,bounds:{windowState:'normal'}};
    return {};
  }});
  return {browser,seen};
}

test('a slow Chrome is opened once, and the next start attaches to it',async ()=> {
  const answers=['closed'];
  const {browser,seen}=pretend(answers);
  await assert.rejects(browser.start(),/Browser did not start/);
  assert.equal(seen.launches,1);
  answers.push([homePage]);                       // Chrome is up now
  await browser.start();
  assert.equal(seen.launches,1,'the second start opens no second Chrome');
  assert.equal(browser.homeId,'home');
  assert.ok(seen.sent.includes('Browser.setWindowBounds'),'the window still fills the screen');
  assert.ok(seen.sent.includes('Page.bringToFront'));
});

test('start waits for a Chrome that opens inside the wait',async ()=> {
  const {browser,seen}=pretend(['closed','closed',[homePage]],{startWait:5000});
  await browser.start();
  assert.equal(seen.launches,1);
  assert.equal(browser.homeId,'home');
});

test('a Chrome this server opened is not taken for a stranger while its page loads',async ()=> {
  const blank={id:'home',type:'page',url:'about:blank'};
  const answers=['closed',[blank]];
  const {browser,seen}=pretend(answers);
  await assert.rejects(browser.start(),/Browser did not start/);
  answers.push([homePage]);
  await browser.start();
  assert.equal(seen.launches,1);
});

test('a browser that is not ours on the debugging port is still refused',async ()=> {
  const {browser,seen}=pretend([[{id:'other',type:'page',url:'https://example.com/'}]]);
  await assert.rejects(browser.start(),/in use by another browser/);
  assert.equal(seen.launches,0);
});

test('a Chrome that could not launch at all may be opened again',async ()=> {
  const {browser,seen}=pretend(['closed']);
  const launch=browser.launch;
  browser.launch=()=> {launch();browser.spawnError=new Error('spawn ENOENT');};
  await assert.rejects(browser.start(),/ENOENT/);
  browser.launch=launch;
  await assert.rejects(browser.start(),/Browser did not start/);
  assert.equal(seen.launches,2);
});

test('the server keeps trying until the TV attaches, and logs each reason once',async ()=> {
  let tries=0;
  const browser={start:async()=> {if(++tries<4) throw new Error('Browser did not start.');}};
  const lines=[],waits=[];
  const log={log:line=>lines.push(line),error:line=>lines.push(line)};
  assert.equal(await attachTv(browser,{every:5000,log,wait:async ms=> {waits.push(ms);}}),true);
  assert.equal(tries,4);
  assert.deepEqual(waits,[5000,5000,5000]);
  assert.deepEqual(lines,['Browser did not start. Trying again every 5 seconds.','Living-room browser connected.']);
});

test('the server stops trying when it shuts down',async ()=> {
  let tries=0,stopped=false;
  const browser={start:async()=> {tries++;throw new Error('Browser did not start.');}};
  const log={log() {},error() {}};
  assert.equal(await attachTv(browser,{log,wait:async()=> {if(tries===2) stopped=true;},stopped:()=>stopped}),false);
  assert.equal(tries,2);
});
