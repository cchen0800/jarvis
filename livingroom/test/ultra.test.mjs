// Ultra scroll's three rules since 2026-10-25, in both rooms: only the video
// shows, an added feed is there at once, and no two feeds play the same video.
// Chris: "the whole entire thing is not cropped properly, i just want to see
// the video only", "when i add reels or toks it takes too long", "when i add
// multiple they all lag and start on the same one".
//
// The real sites are tools/ultra_qa.py (the bedroom) and
// tools/ultra_living_qa.mjs (this room). These hold the parts that need no
// site: tvos/ultra.js on a page built the way TikTok builds its feed, the
// crop each window is given, and the rule that moves a feed off a repeat.
import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import net from 'node:net';
import { once } from 'node:events';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Browser, ULTRA_PAGE, ultraScript } from '../browser.mjs';

const binary=process.env.JARVIS_TEST_BROWSER || (process.platform==='win32'?'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe':'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));

// TikTok's feed as read off the live page on 2026-10-25: the video sits in a
// wrapper of no height, inside boxes of the video's own size, beside a caption
// layer just as big, a blurred backdrop canvas and a progress line. The
// address names the video the way Reels' does.
const FEED=`<!doctype html><title>Feed fixture</title>
<style>body{margin:0;background:#111;width:608px;height:1080px}
#card{position:absolute;left:88px;top:158px;width:430px;height:765px}
.full{position:absolute;inset:0}#wrap{position:absolute;left:0;top:0;width:430px;height:0}
video{position:absolute;left:0;top:0;width:430px;height:765px;background:#333}
#caption{position:absolute;inset:0;color:#fff}#caption p{position:absolute;bottom:20px;margin:0}
#bar{position:absolute;left:0;top:748px;width:430px;height:16px}#buttons{position:absolute;left:534px;top:622px;width:42px;height:300px}</style>
<div id="card"><canvas class="full" id="backdrop" width="10" height="10"></canvas>
<div class="full" id="player"><div class="full" id="still"><img alt="" src="data:image/gif;base64,R0lGODlhAQABAAAAACw="></div>
<div id="wrap"><video muted playsinline></video></div><div id="play">Play</div></div>
<div id="caption"><p>julia delgiorno · i'm scared</p></div><div id="bar"></div></div>
<div id="buttons">Like Comment Save</div>`;

test('the feed script finds the video, hides what sits on it, and names it',{skip:!existsSync(binary),timeout:40000},async t=> {
  const page=http.createServer((req,res)=> {res.setHeader('Content-Type','text/html');res.end(FEED);});
  page.listen(0,'127.0.0.1');await once(page,'listening');
  const probe=net.createServer();probe.listen(0,'127.0.0.1');await once(probe,'listening');const port=probe.address().port;await new Promise(r=>probe.close(r));
  const profile=mkdtempSync(join(tmpdir(),'jarvis-ultra-'));
  const browser=new Browser({home:`http://127.0.0.1:${page.address().port}/reels/DeAbC123/`,profile,port,headless:true,binary});
  t.after(async()=> {await browser.close();page.closeAllConnections();page.close();await sleep(300);rmSync(profile,{recursive:true,force:true});});
  await browser.start();
  const session=await browser.session((await browser.pages()).find(p=>p.id===browser.homeId));
  await session.send('Emulation.setDeviceMetricsOverride',{width:ULTRA_PAGE.w,height:ULTRA_PAGE.h,deviceScaleFactor:1,mobile:false});
  const run=async verb=>(await session.send('Runtime.evaluate',{expression:`(\n${ultraScript()}\n)(${JSON.stringify(verb)},true)`,returnByValue:true})).result.value;
  const got=await run('tick');
  assert.deepEqual(got.rect,[88,158,430,765],'the video\'s own box, found through a wrapper of no height');
  assert.equal(got.id,'DeAbC123','a Reels video is named by its address');
  assert.equal(got.open,false);
  const hidden=async id=>(await session.send('Runtime.evaluate',{expression:`getComputedStyle(document.getElementById(${JSON.stringify(id)})).visibility`,returnByValue:true})).result.value;
  assert.equal(await hidden('caption'),'hidden','the caption over the video is hidden, though it is the video\'s full size');
  assert.equal(await hidden('bar'),'hidden','and the progress line');
  assert.equal(await hidden('play'),'hidden','and the play button');
  assert.equal(await hidden('still'),'visible','the still that stands in while the video loads stays');
  assert.equal(await hidden('backdrop'),'visible','and the blurred backdrop');
  assert.equal(await hidden('buttons'),'visible','what is beside the video is left alone: the crop leaves it out');
  // A sheet over the page (comments, a sign-in) shows the page whole.
  await session.send('Runtime.evaluate',{expression:`document.body.insertAdjacentHTML('beforeend','<div role="dialog" style="position:fixed;inset:200px 40px">Log in to TikTok</div>')`});
  assert.equal((await run('tick')).open,true);
});

test('a window shows the video\'s box filled edge to edge, or the whole page under a sheet',async()=> {
  const sent=[];
  const session={send:async(method,params)=> {sent.push(params);return {};}};
  const b=Object.create(Browser.prototype);
  const feed={crop:[33,76,453,809],open:false,fit:''};
  await b.ultraFit(session,feed,480,853);
  const v=sent[0].viewport,s=sent[0].scale,k=v.scale*s;
  assert.equal(sent[0].width,608,'the page keeps its one size, so it never lays out again');
  assert.ok(Math.abs(v.width*k-480)<0.01 && Math.abs(v.height*k-853)<0.01,'the box fills the window both ways');
  assert.ok(v.x>=33-0.5 && v.x+v.width<=33+453+0.5 && v.y>=76-0.5 && v.y+v.height<=76+809+0.5,'and shows nothing from outside the video');
  await b.ultraFit(session,feed,480,853);
  assert.equal(sent.length,1,'the same fit is not sent twice');
  feed.open=true;
  await b.ultraFit(session,feed,480,853);
  assert.equal(sent[1].viewport,undefined,'a sheet over the page: the page whole');
});

test('a feed on a video another feed showed first moves on, a few times at most',async()=> {
  const b=Object.create(Browser.prototype), pressed=[];
  b.ultraKey=async(id,way)=> {pressed.push([id,way]);};
  b.ultraFeeds={owner:new Map()};
  const f=()=>({video:'',skips:0,skippedAt:0,backAt:0});
  const one=f(),two=f();
  b.ultraFollow('one',one,'v1');
  b.ultraFollow('two',two,'v1');
  assert.deepEqual(pressed,[['two','next']],'the second feed on the same video moves on');
  b.ultraFollow('one',one,'v1');
  assert.equal(pressed.length,1,'the first one stays');
  b.ultraFollow('two',two,'v1');
  assert.equal(pressed.length,1,'not again before the page has moved');
  two.skippedAt=0;two.backAt=Date.now();
  b.ultraFollow('two',two,'v1');
  assert.equal(pressed.length,1,'a video he went back to on purpose stays');
  two.backAt=0;
  for(let i=0;i<10;i++) {two.skippedAt=0;b.ultraFollow('two',two,'v1');}
  assert.equal(two.skips,6,'six moves at most, so two feeds on the same list never loop');
  b.ultraFollow('two',two,'v2');
  assert.equal(b.ultraFeeds.owner.get('v2'),'two','a new video belongs to the feed that showed it');
});
