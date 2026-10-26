#!/usr/bin/env node
// Ultra scroll in the living room's browser code, against the real TikTok
// and Reels, on this Mac. tools/ultra_qa.py is the bedroom's twin.
//
// The living room's TV is Chrome on the P3, driven by livingroom/browser.mjs.
// This runs that same code with a hidden Chrome on this Mac and no room
// behind it, presses what the phone presses, and reads what each feed shows
// (Browser.ultraReport: which video, the box of the page on screen, the
// video's clock). The hidden Chrome plays with this Mac's screen locked.
//
//   node tools/ultra_living_qa.mjs                 Reels, then TikTok
//   node tools/ultra_living_qa.mjs reels           one site
//   ULTRA_SHOTS=DIR node tools/ultra_living_qa.mjs a picture of each feed
//
// What it cannot see: the P3's windows. A hidden Chrome has no window bar
// and no Windows desktop, so where the windows sit is checked by numbers
// only (each one exactly its tile), never by eye. Nothing is signed in, so
// TikTok's sign-in sheet can stop a feed moving on: those checks are "not
// run", never passed. Every sound is off (--mute-audio).
//
// It exits 1 when a check failed.
import {spawn} from 'node:child_process';
import {createServer} from 'node:http';
import {mkdtempSync, mkdirSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {Browser} from '../livingroom/browser.mjs';

const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const SITES={reels:'https://www.instagram.com/reels/',tiktok:'https://www.tiktok.com/foryou'};
const INSTANT_S=1.5;
const only=process.argv.slice(2).filter(a=>a in SITES);
const shots=process.env.ULTRA_SHOTS;

// The TV's home page: one plain page the browser starts on.
const home=createServer((req,res)=>{res.writeHead(200,{'Content-Type':'text/html'});res.end('<!doctype html><title>Home</title><body style="background:#000">');});
await new Promise(r=>home.listen(0,'127.0.0.1',r));
const homeUrl=`http://127.0.0.1:${home.address().port}/`;

// A hidden Chrome that says it is an ordinary one: a site may turn away a
// browser that calls itself headless.
class Hidden extends Browser {
  launch() {
    const UA='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36';
    this.process=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',[
      '--remote-debugging-address=127.0.0.1','--remote-debugging-port='+this.port,'--user-data-dir='+this.profile,
      '--no-first-run','--headless=new','--window-size=1920,1080','--mute-audio','--user-agent='+UA,this.home],{stdio:'ignore'});
    this.process.once('error',e=>{this.spawnError=e;});
  }
}
const browser=new Hidden({home:homeUrl,profile:mkdtempSync(join(tmpdir(),'jarvis-ultra-living-')),port:9341,headless:true});
await browser.start();

let failed=0;
const ok=(good,what,extra='')=>{console.log(`  ${good?'ok  ':'FAIL'}  ${what}${extra!==''?`  (${extra})`:''}`);if(!good) failed++;return good;};
const skip=(what,why)=>console.log(`  --    ${what}  (not run: ${why})`);
const report=()=>browser.ultraReport() || {feeds:[],spares:[]};
const feeds=()=>report().feeds;
const until=async(test,ms=12000,every=100)=>{const end=Date.now()+ms;while(Date.now()<end){const got=await test();if(got) return got;await sleep(every);}return null;};
const videos=()=>feeds().map(f=>f.video);
const distinct=()=>{const v=videos();return v.every(Boolean) && new Set(v).size===v.length;};
const sparesReady=()=>{const s=report().spares;return s.length>=3 && s.every(x=>x.crop || x.open);};

async function add(site,n) {
  const t0=Date.now();
  try {await browser.ultra(SITES[site],n,site);} catch(e) {console.log('      the TV said: '+e.message);return null;}
  const shown=await until(()=>feeds().length>=n && feeds()[n-1].shown,20000,50);
  return shown?Math.round((Date.now()-t0)/10)/100:null;
}

async function picture(name) {
  if(!shots) return;
  mkdirSync(shots,{recursive:true});
  const grid=browser.ultraFeeds;
  for(const [i,id] of grid.ids.entries()) {
    const session=await browser.session(browser.feedPage(id));
    const {data}=await session.send('Page.captureScreenshot',{format:'jpeg',quality:70});
    writeFileSync(join(shots,`${name}-${i+1}.jpg`),Buffer.from(data,'base64'));
  }
}

// Where each window sits, read back from Chrome: the tile, and no wider.
async function windows() {
  const out=[];
  for(const id of browser.ultraFeeds.ids) {
    const session=await browser.session(browser.feedPage(id));
    const {bounds}=await session.send('Browser.getWindowForTarget',{targetId:id});
    out.push([bounds.left,bounds.top,bounds.width,bounds.height]);
  }
  return out;
}

async function run(site) {
  console.log('\n'+site);
  let t=await add(site,1);
  if(!ok(t!==null,'one feed comes on screen',`${t} s`)) return;
  const moves=!feeds()[0].open;
  if(moves) {
    const crop=await until(()=>feeds()[0]?.crop,8000);
    ok(crop && crop[2]<608 && crop[3]<1080 && Math.abs(crop[2]/crop[3]-9/16)<0.03,"the TV shows only the video's box of the page",`box ${JSON.stringify(crop)} of 608 by 1080`);
  } else skip("the TV shows only the video's box of the page",'a sheet is over the page');
  ok(await until(sparesReady,25000)!==null,'three spare feeds wait, loaded and silent',`${report().spares.length} spare(s)`);
  t=await add(site,2);
  ok(t!==null && t<=INSTANT_S,`a second feed is on screen at once (under ${INSTANT_S} s)`,`${t} s`);
  if(moves) ok(await until(distinct,8000)!==null,'the two feeds play two different videos',JSON.stringify(videos()));
  else skip('the two feeds play two different videos','the sign-in sheet stops a feed moving on');
  const t3=await add(site,3), t4=await add(site,4);
  ok(t3!==null && t3<=INSTANT_S,'a third feed, tapped straight after, is on screen at once',`${t3} s`);
  ok(t4!==null && t4<=INSTANT_S,'and a fourth, tapped straight after that, is on screen at once',`${t4} s`);
  const w=await windows();
  ok(w.every(b=>b[2]<500),'each window is its tile, narrower than a normal window may be',JSON.stringify(w));
  if(moves) {
    ok(await until(distinct,15000)!==null,'four feeds, four different videos',JSON.stringify(videos()));
    await sleep(3000);
    const a=feeds().map(f=>f.t);await sleep(2500);const b=feeds().map(f=>f.t);
    const still=a.map((x,i)=>x===null || b[i]===null || x===b[i]?i+1:0).filter(Boolean);
    ok(!still.length,"every feed's video is playing, none stands still",`clocks ${JSON.stringify(a)} then ${JSON.stringify(b)}`);
    // Lag: frames the videos dropped over 5 s, while the spares fill.
    const x=feeds();await sleep(5000);const y=feeds();
    const pairs=x.map((f,i)=>[f,y[i]]).filter(([p,q])=>q && p.video===q.video && q.frames>p.frames);
    const drawn=pairs.reduce((n,[p,q])=>n+q.frames-p.frames,0), lost=pairs.reduce((n,[p,q])=>n+Math.max(0,q.dropped-p.dropped),0);
    ok(drawn>0 && lost/drawn<0.03,'no lag: the videos drop under 3 in 100 frames',`${lost} of ${drawn} frames dropped, ${pairs.length} feeds measured`);
    const before=videos();
    await browser.ultraNext('next','all');
    const moved=await until(()=>videos().every((x,i)=>x && x!==before[i]) && distinct(),10000);
    const sheets=feeds().map((f,i)=>f.open?i+1:0).filter(Boolean);
    if(moved===null && sheets.length) skip('Next on all moves every feed, and they stay different',`a sign-in sheet came over feed(s) ${sheets}`);
    else ok(moved!==null,'Next on all moves every feed, and they stay different',`${JSON.stringify(before)} -> ${JSON.stringify(videos())}`);
  } else for(const what of ['four feeds, four different videos',"every feed's video is playing, none stands still",'Next on all moves every feed, and they stay different']) skip(what,'the sign-in sheet stops a feed moving on');
  // Ten, the most there can be, tapped up one after another.
  if(moves) {
    const slow=[];
    for(let n=5;n<=10;n++) if(((await add(site,n)) ?? 99)>INSTANT_S) slow.push(n);
    ok(feeds().length===10,'ten feeds come on screen',`slower than ${INSTANT_S} s: feeds ${slow.length?slow:'none'}`);
    ok(await until(distinct,30000)!==null,'ten feeds, ten different videos',`${new Set(videos()).size} different`);
    const x=feeds();await sleep(5000);const y=feeds();
    const pairs=x.map((f,i)=>[f,y[i]]).filter(([p,q])=>q && p.video===q.video && q.frames>p.frames);
    const drawn=pairs.reduce((n,[p,q])=>n+q.frames-p.frames,0), lost=pairs.reduce((n,[p,q])=>n+Math.max(0,q.dropped-p.dropped),0);
    ok(drawn>0 && lost/drawn<0.03 && pairs.length>=8,'no lag with ten: under 3 in 100 frames dropped',`${lost} of ${drawn} frames dropped, ${pairs.length} feeds measured`);
  }
  const top=feeds().length;
  await add(site,top-1);await sleep(1000);
  t=await add(site,top);
  ok(t!==null && t<=INSTANT_S,'- then + puts a feed back at once',`${t} s`);
  await picture(`living-${site}`);
  await browser.homePage();
  // Chrome lists a closed window for a moment after it goes.
  const alone=await until(async()=>(await browser.pages()).length===1,3000,200);
  ok(!browser.ultraState() && alone!==null,'Home closes every feed and every spare',`${(await browser.pages()).length} page(s) left`);
}

try {
  for(const site of only.length?only:Object.keys(SITES)) await run(site);
} finally {
  await browser.close();
  home.close();
}
console.log(failed?`\n${failed} failed`:'\nall passed');
process.exit(failed?1:0);
