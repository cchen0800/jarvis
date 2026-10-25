import { spawn, execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { resolve, join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
export const keys = {
  up:['ArrowUp','ArrowUp',38], down:['ArrowDown','ArrowDown',40],
  left:['ArrowLeft','ArrowLeft',37], right:['ArrowRight','ArrowRight',39],
  enter:['Enter','Enter',13], escape:['Escape','Escape',27],
  tab:['Tab','Tab',9], backspace:['Backspace','Backspace',8],
  space:[' ','Space',32], play_pause:['MediaPlayPause','MediaPlayPause',179],
};
// Ultra scroll's feeds play their sound. UNMUTE runs in every feed page and
// turns a muted, playing video back on; Chrome allows that once the page has
// had a press, which UNMUTE_NOW gives it (sent with userGesture).
const UNMUTE=`setInterval(()=>{for(const v of document.querySelectorAll('video')) if(v.muted && !v.paused) v.muted=false;},1000);`;
// Every feed page lays out at this one size for as long as it is up, and a
// new feed or a lost one only changes how far each page is shrunk. Resizing
// the pages made each added feed lay out every page again and restart every
// video (Chris, 2026-10-02: "its laggy"). The bedroom uses the same size.
export const ULTRA_PAGE={w:608,h:1080};
// Ultra scroll's like, comments, save and pause, shared with the bedroom
// (tvos/feed.js). In the repo it is read from tvos/; the P3's copy keeps it
// in public/. Read on every press, so a copied file works without a restart.
const HERE=dirname(fileURLToPath(import.meta.url));
export function feedScript() {
  for(const file of [join(HERE,'public','feed.js'),join(HERE,'..','tvos','feed.js')])
    if(existsSync(file)) return readFileSync(file,'utf8').trim();
  throw new Error('The feed buttons are missing on this P3. Copy tvos/feed.js to public/.');
}
const UNMUTE_NOW=`for(const v of document.querySelectorAll('video')) if(!v.paused) v.muted=false;`;

// The phone's video controls, shared with the bedroom (tvos/media.js). In
// the repo it is read from tvos/; the P3's copy keeps it in public/. Read on
// every call, so a copied file works without a restart.
export function mediaScript() {
  for(const file of [join(HERE,'public','media.js'),join(HERE,'..','tvos','media.js')])
    if(existsSync(file)) return readFileSync(file,'utf8').trim();
  throw new Error('The video controls are missing on this P3. Copy tvos/media.js to public/.');
}
// The intercom and the effects, shared with the bedroom (tvos/fx.js). In the
// repo it is read from tvos/; the P3's copy keeps it in public/. Read on
// every call, so a copied file works without a restart.
export function fxScript() {
  for(const file of [join(HERE,'public','fx.js'),join(HERE,'..','tvos','fx.js')])
    if(existsSync(file)) return readFileSync(file,'utf8').trim();
  throw new Error('The effects are missing on this P3. Copy tvos/fx.js to public/.');
}
export const mediaCall=(script,verb,arg={})=>`(\n${script}\n)(${JSON.stringify(verb)},${JSON.stringify(arg)})`;

export class CDP {
  constructor(url) { this.socket = new WebSocket(url); this.pending = new Map(); this.id = 0;
    this.ready = new Promise((resolve,reject) => {
      const timer = setTimeout(() => { this.socket.close(); reject(new Error('Browser connection timed out.')); },4000);
      this.socket.addEventListener('open',()=> {clearTimeout(timer);resolve();},{once:true});
      this.socket.addEventListener('error',()=> {clearTimeout(timer);reject(new Error('Browser connection failed.'));},{once:true});
    });
    this.socket.addEventListener('message',event => {
      let result; try { result = JSON.parse(event.data); } catch { return; }
      const pending = this.pending.get(result.id); if (!pending) return;
      clearTimeout(pending.timer); this.pending.delete(result.id);
      if (result.error) pending.reject(new Error(result.error.message)); else pending.resolve(result.result || {});
    });
    this.socket.addEventListener('close',()=> {
      for (const p of this.pending.values()) { clearTimeout(p.timer); p.reject(new Error('Browser tab closed.')); }
      this.pending.clear();
    });
  }
  async send(method,params={}) {
    await this.ready;
    if (this.socket.readyState !== WebSocket.OPEN) throw new Error('Browser tab disconnected.');
    const id = ++this.id;
    return new Promise((resolve,reject) => {
      const timer = setTimeout(()=> {this.pending.delete(id);reject(new Error('Browser did not answer '+method+'.'));},5000);
      this.pending.set(id,{resolve,reject,timer});
      try {this.socket.send(JSON.stringify({id,method,params}));} catch (e) {clearTimeout(timer);this.pending.delete(id);reject(e);}
    });
  }
  close() { this.socket.close(); }
}

export class Browser {
  // startWait is how long start() looks for the browser's home page. After a
  // power cut the P3's Chrome took longer than the old 10 seconds (2026-10-03).
  constructor({home,profile,port=9225,headless=false,binary,volumeScript,startWait=60000}) {
    Object.assign(this,{home,profile,port,headless,volumeScript,startWait});
    // Windows' volume, by key and by number (volume.ps1).
    this.volumeOn=process.platform==='win32' && Boolean(volumeScript);
    this.base = 'http://127.0.0.1:'+port; this.sessions = new Map(); this.cursor = {x:400,y:300};
    // Chrome first since 2026-10-02 (Chris's pick); Edge is the fallback.
    // Edge plays 4K on Netflix and Chrome stops at 1080p.
    this.binary = binary || (process.platform === 'win32' ? [
      join(process.env.ProgramFiles || 'C:\\Program Files','Google/Chrome/Application/chrome.exe'),
      join(process.env['ProgramFiles(x86)'] || 'C:\\Program Files (x86)','Microsoft/Edge/Application/msedge.exe'),
    ].find(existsSync) : '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome');
    // On the P3 each browser keeps its own profile folder, so Chrome never
    // opens the folder that holds Edge's sign-ins. The Mac keeps one folder.
    if (process.platform === 'win32' && /chrome\.exe$/i.test(this.binary || '')) this.profile = profile + '-chrome';
  }
  async http(path,method='GET') {
    const result = await fetch(this.base+path,{method,signal:AbortSignal.timeout(2500)});
    if (!result.ok) throw new Error('Browser rejected request.');
    const body = await result.text(); try {return JSON.parse(body);} catch {return body;}
  }
  async pages() { return (await this.http('/json/list')).filter(page => page.type === 'page'); }
  async session(page) {
    const cached = this.sessions.get(page.id);
    if (cached?.socket.readyState === WebSocket.OPEN) return cached;
    const url = new URL(page.webSocketDebuggerUrl);
    if (!['127.0.0.1','localhost'].includes(url.hostname) || Number(url.port) !== this.port)
      throw new Error('Refusing a browser connection outside this P3.');
    const session = new CDP(url.href); await session.ready; this.sessions.set(page.id,session); return session;
  }
  // Opens the TV's browser. start() calls this one time only: a second
  // start() after a slow launch looks for that browser again and never opens
  // a second one.
  launch() {
    if (!this.binary || !existsSync(this.binary)) throw new Error('Edge or Chrome was not found.');
    mkdirSync(this.profile,{recursive:true});
    // Chrome dropped --disable-session-crashed-bubble; --hide-crash-restore-bubble
    // is what keeps "Restore pages?" off the TV after a real crash now.
    const args = ['--remote-debugging-address=127.0.0.1','--remote-debugging-port='+this.port,
      '--user-data-dir='+resolve(this.profile),'--no-first-run','--disable-session-crashed-bubble',
      '--hide-crash-restore-bubble',
      '--new-window',...(this.headless ? ['--headless=new','--window-size=1280,800'] : ['--start-fullscreen']),this.home];
    // Detached, because on Windows node puts a child in a job that dies
    // with node. Every server restart killed the TV's browser: the app on
    // screen closed, and Chrome came back asking "Restore pages?" (2026-10-02).
    // Detached, it outlives the server, and the next start() reattaches.
    this.process = spawn(this.binary,args,{stdio:'ignore',detached:!this.headless});
    if(!this.headless) this.process.unref();
    this.process.once('error',e => {this.spawnError=e;});
  }
  async start() {
    let existing;
    try { existing = await this.pages(); } catch {}
    const atHome = () => existing?.some(page => page.url === this.home);
    // A browser that this server opened is ours, even before its page loads.
    if (existing && !this.process && !atHome())
      throw new Error('Debugging port is in use by another browser. Close that browser or choose a different CDP port.');
    if (!existing && !this.process) this.launch();
    if (this.process) {
      const end = Date.now()+this.startWait;
      while (!atHome() && Date.now() < end) {
        // A browser that could not launch at all may be opened again.
        if (this.spawnError) {const error=this.spawnError;this.spawnError=null;this.process=null;throw error;}
        await sleep(250);
        try {existing = await this.pages();} catch {}
      }
    }
    const home = existing?.find(page=>page.url === this.home);
    if (!home) throw new Error('Browser did not start. Run Start Jarvis from the signed-in Windows desktop.');
    this.homeId = home.id; this.activeId = home.id;
    await this.fill(await this.session(home),home.id);
    if(this.process)await (await this.session(home)).send('Page.bringToFront');
    else {
      // Reattaching after an app update must preserve the programme on screen.
      this.lastFocus=0;
      const {page}=await this.active();
      if(page.id!==home.id)this.mediaId=page.id;
    }
  }
  // The TV's window fills the whole screen: no tabs, no address bar, no
  // taskbar. --start-fullscreen counts only when Chrome launches, and on
  // 2026-10-02 the reattached window sat maximized with all three showing.
  // A window that is maximized must go back to normal before it can fill.
  async fill(session,targetId) {
    if(this.headless) return;
    try {
      const {windowId,bounds}=await session.send('Browser.getWindowForTarget',{targetId});
      if(bounds?.windowState==='fullscreen') return;
      if(bounds?.windowState!=='normal') await session.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'normal'}});
      await session.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'fullscreen'}});
    } catch {}   // never the reason the TV does not start or go home
  }
  async active() {
    const pages = await this.pages();
    if (!pages.some(p=>p.id === this.homeId)) throw new Error('Jarvis browser is not connected. Restart Start Jarvis.');
    let page = pages.find(p=>p.id === this.activeId) || pages.find(p=>p.id===this.homeId);
    // OAuth/login and links can open a new tab. Use the focused tab in this
    // dedicated browser profile, not a stale streaming tab underneath it.
    if (!this.lastFocus || Date.now()-this.lastFocus > 500) {
      for (const candidate of [page,...pages.filter(p=>p.id !== page.id)]) {
        try {
          const read = await (await this.session(candidate)).send('Runtime.evaluate',{expression:'document.hasFocus()',returnByValue:true});
          if (read.result?.value) {page=candidate;break;}
        } catch {}
      }
      this.activeId=page.id; this.lastFocus=Date.now();
    }
    return {page,session:await this.session(page)};
  }
  async navigate(url) {
    if (this.ultraFeeds) await this.ultraClose();
    const pages = await this.pages();
    if (!pages.some(p=>p.id===this.homeId)) throw new Error('Start the Jarvis browser first.');
    let page = pages.find(p=>p.id===this.mediaId);
    if (!page) {page=await this.http('/json/new?'+encodeURIComponent(url),'PUT');this.mediaId=page.id;}
    const session = await this.session(page);
    const result = await session.send('Page.navigate',{url});
    if (result.errorText) throw new Error(result.errorText);
    await session.send('Page.bringToFront');this.activeId=page.id;this.lastFocus=0;
    await this.fill(session,page.id);
    this.cursor={x:400,y:300};
    return {message:'Opened website',url}; // Playback/subscription status is not inferred.
  }
  async wake() {
    const {page,session}=await this.active();
    if(page.id!==this.homeId)return false;
    const result=await session.send('Runtime.evaluate',{expression:'Boolean(window.jarvisStage?.wake())',returnByValue:true});
    return Boolean(result.result?.value);
  }
  async standby(scene='auto',wallpaper) {
    if(wallpaper) {
      const home=(await this.pages()).find(p=>p.id===this.homeId);
      if(!home)throw new Error('Start the Jarvis browser first.');
      const check=await (await this.session(home)).send('Runtime.evaluate',{expression:`Boolean(window.jarvisStage?.canSelect(${JSON.stringify(scene)},${JSON.stringify(wallpaper)}))`,returnByValue:true});
      if(!check.result?.value)return {message:'That wallpaper is unavailable. Refresh the gallery.'};
    }
    await this.homePage();
    const {session}=await this.active();
    const result=await session.send('Runtime.evaluate',{expression:`window.jarvisStage?.sleep(${JSON.stringify(scene)},undefined,${JSON.stringify(wallpaper)})`,returnByValue:true});
    return {message:result.result?.value===false?'That scene is unavailable. Try Aurora or Flow.':wallpaper?'Wallpaper selected. Loading on the TV.':'Ambient on the TV.'};
  }
  // The phone's Previous and Next theme. The screensaver lives on the home
  // page, so a playing app closes first, the way standby() does it.
  async themeStep(step) {
    const {page}=await this.active();
    if(page.id!==this.homeId) await this.homePage();
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home)throw new Error('Start the Jarvis browser first.');
    const read=await (await this.session(home)).send('Runtime.evaluate',{expression:`window.jarvisStage?.step?.(${step===-1?-1:1})`,returnByValue:true});
    const t=read.result?.value;
    if(!t)throw Object.assign(new Error('The living room TV page is older than this remote. Copy the new one to the P3.'),{status:409});
    return {message:`${t.name} · ${t.n} of ${t.of}`,theme:t};
  }
  async ambientSettings(idleMinutes) {
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home)throw new Error('Start the Jarvis browser first.');
    const session=await this.session(home);
    await session.send('Runtime.evaluate',{expression:`window.jarvisStage?.configure(${idleMinutes})`});
    return {message:idleMinutes?`Ambient starts after ${idleMinutes} idle minutes.`:'Automatic ambient is off.'};
  }
  // The screensaver this TV starts on when it sits idle, as picked on the
  // phone's Settings page. The TV page keeps it; nothing changes on screen.
  async keepSaver(scene,wallpaper) {
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home)throw new Error('Start the Jarvis browser first.');
    const read=await (await this.session(home)).send('Runtime.evaluate',{expression:`window.jarvisStage?.keep?.(${JSON.stringify(scene)},${JSON.stringify(wallpaper)})`,returnByValue:true});
    if(read.result?.value===undefined)throw Object.assign(new Error('The living room TV page is older than this remote. Copy the new one to the P3.'),{status:409});
    if(!read.result.value)throw Object.assign(new Error('That screensaver is not on the living room TV.'),{status:409});
    return {message:'Screensaver saved.'};
  }
  async homePage() {
    const pages = await this.pages();
    const home=pages.find(p=>p.id===this.homeId);
    if (!home) throw new Error('Start the Jarvis browser first.');
    // This profile belongs to the living-room screen. Home stops its media,
    // including a player opened in a new tab, while preserving login cookies.
    for (const page of pages.filter(p=>p.id!==home.id)) {
      await this.http('/json/close/'+page.id); this.sessions.get(page.id)?.close();this.sessions.delete(page.id);
    }
    const homeSession=await this.session(home);
    await homeSession.send('Page.bringToFront');this.activeId=home.id;this.mediaId=null;this.lastFocus=0;this.ultraFeeds=null;
    await this.fill(homeSession,home.id);
    return {message:'Home'};
  }
  async status() {
    try {
      const {page}=await this.active();
      const home=(await this.pages()).find(p=>p.id===this.homeId);
      const read=await (await this.session(home)).send('Runtime.evaluate',{expression:'window.jarvisStage?.status()',returnByValue:true});
      return {connected:true,title:page.title,url:page.url,ambient:read.result?.value || null};
    }
    catch {return {connected:false,title:'Start Jarvis on the P3 desktop',url:null};}
  }
  // Smiski Island's message door (IslandDoor in server.mjs): the newest
  // look, steer and fly, run in the open page as window.island.take(msg).
  // One way: nothing waits for the page, and a page that is not the island
  // has no window.island, so it does nothing.
  async island(msg) {
    const {page,session}=await this.active();
    if(page.id===this.homeId) return false;
    await session.send('Runtime.evaluate',{expression:`(window.island && window.island.take(${JSON.stringify(msg)}), true)`,returnByValue:true});
    return true;
  }
  // The video card: run tvos/media.js in the playing tab. Null on the home
  // page, whose screensaver clips are videos too and not what is on.
  async media(verb,arg={}) {
    const {page,session}=await this.active();
    if(page.id===this.homeId) return null;
    const script=mediaScript();
    const run=async(v,a)=>{
      const read=await session.send('Runtime.evaluate',{expression:mediaCall(script,v,a),returnByValue:true,userGesture:true});
      if(read.exceptionDetails) throw new Error('This player did not take that. Use its on-screen control.');
      return read.result?.value || {ok:false,why:'The page did not answer.'};
    };
    let got=await run(verb,arg);
    if(got.retry) {await sleep(400);got=await run(verb,{...arg,again:true});}
    // `all` also hands back a feed's read, which says whether its comments
    // are open; without it a page with no film reads as nothing.
    if(verb==='status') return got.ok && (got.found || arg.all) ? got : null;
    if(!got.ok) throw Object.assign(new Error(got.why ? got.why[0].toUpperCase()+got.why.slice(1)+'.' : 'The video did not answer.'),{status:409});
    // A read of the list and a scroll of the comments change nothing a look
    // after them would see.
    if(['list','comments_up','comments_down'].includes(verb)) return got;
    // The page asked for a real key: YouTube Shorts step with the arrow
    // keys, and a script cannot press one. The first Down after a Short
    // opens from a link is lost (the bedroom TV, 2026-10-04), so the room
    // looks at the clip before the key and after it, and a key that changed
    // nothing is pressed once more. A Short changes about 0.3 s after its key.
    if(got.key==='up' || got.key==='down') {
      const clip=async()=>{const r=await run('status',{});return r.ok ? `${r.title}|${r.length}` : null;};
      const was=await clip();
      press: for(let n=0;n<2;n++) {
        await this.input({type:'key',key:got.key});
        const end=Date.now()+750;
        do {await sleep(50);const c=await clip();if(c!==null && c!==was) break press;} while(Date.now()<end);
        if(was===null) break;
      }
    }
    // A beat, then look: play() and a seek settle on their own time.
    await sleep(350);
    const now=await run('status',{});
    return {...got,...(now.ok?now:{}),say:got.say};
  }
  // Video sync (videosync.mjs): tvos/videosync.js in the playing tab, about
  // 20 times a second, in a script world of its own that the site can
  // neither see nor call into (as the bedroom's VideoSync.swift does). The
  // tab in front is looked up again once a second, not on every read.
  // Nothing runs on the home page, whose screensaver clips are videos too
  // and not what is on, or over ultra scroll's feeds. A page that loads
  // anew has lost its world, and the next read makes another.
  async videoRead(script,layout) {
    const v=this.videoTab ||= {at:0};
    if(Date.now()-v.at>1000) {
      v.at=Date.now();
      const page=this.ultraFeeds?null:(await this.active()).page;
      if(page?.id!==v.page?.id) Object.assign(v,{page,context:null});
    }
    if(!v.page || v.page.id===this.homeId) return {ok:true,state:'none',app:false};
    // A new copy of the script (a file copied to the P3) is put in again.
    if(script!==v.script) Object.assign(v,{script,copy:createHash('sha1').update(script).digest('hex').slice(0,12)});
    const copy=v.copy;
    const call=`typeof window.__jarvisVideoSyncRun==='function' && window.__jarvisVideoSyncCopy===${JSON.stringify(copy)}`
      +` ? window.__jarvisVideoSyncRun(${JSON.stringify(layout)}) : 'define'`;
    for(let n=0;n<2;n++) {
      try {
        const session=await this.session(v.page);
        if(!v.context) {
          const tree=await session.send('Page.getFrameTree');
          v.context=(await session.send('Page.createIsolatedWorld',{frameId:tree.frameTree.frame.id,worldName:'jarvis-videosync'})).executionContextId;
        }
        let read=await session.send('Runtime.evaluate',{expression:call,contextId:v.context,returnByValue:true});
        if(read.result?.value==='define') {
          // Not window.__jarvisVideoSync: the script keeps its own memory there.
          const define=`window.__jarvisVideoSyncRun=(\n${script}\n);window.__jarvisVideoSyncCopy=${JSON.stringify(copy)};`;
          read=await session.send('Runtime.evaluate',{expression:define+call,contextId:v.context,returnByValue:true});
        }
        if(read.exceptionDetails) return {ok:false,state:'error',why:read.exceptionDetails.text || 'the script failed',app:true};
        const got=read.result?.value;
        return got && typeof got==='object' ? {...got,app:true} : {ok:false,state:'error',why:'the page did not answer',app:true};
      } catch(error) {
        // The page loaded anew (its world is gone) or the tab closed.
        v.context=null;
        if(n) {v.at=0;throw error;}
      }
    }
  }
  // The intercom and the effects (tvos/fx.js). The home page always makes
  // the sound: it is ours, it never closes, and no streaming site's rules
  // apply to it. With an app in front, the app's page gets the same script
  // to draw the picture (and to say an echo's word, since a page in front
  // keeps time and one behind does not). Sent as a person's press, which is
  // what lets Chrome play sound that nobody tapped for.
  async fx(spec) {
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home) throw new Error('Start the Jarvis browser first.');
    const script=fxScript();
    const call=(verb,arg)=>`${script}\n;window.jarvisFx.${verb}(${JSON.stringify(arg)})`;
    const {page,session}=await this.active();
    const feeds=Boolean(this.ultraFeeds), covered=feeds || page.id!==home.id;
    if(covered && !feeds) {
      const {clip,...picture}=spec;
      session.send('Runtime.evaluate',{expression:call('run',{...picture,quiet:true}),returnByValue:true,userGesture:true}).catch(()=>{});
    }
    const mine={...spec,draw:!covered,...(covered && !feeds?{speak:false}:{})};
    const read=await (await this.session(home)).send('Runtime.evaluate',{expression:call('start',mine),returnByValue:true,awaitPromise:true,userGesture:true});
    if(read.exceptionDetails) throw new Error('The TV page could not run the effect.');
    return read.result?.value || {ok:false,why:'the TV page did not answer'};
  }
  // Stop: the home page ends its picture and every sound, and an app in
  // front ends the picture it was drawing and lets its own sound back up.
  async fxStop() {
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home) throw new Error('Start the Jarvis browser first.');
    const stop=`${fxScript()}\n;window.jarvisFx.stop()`;
    const {page,session}=await this.active();
    if(page.id!==home.id) session.send('Runtime.evaluate',{expression:stop,returnByValue:true}).catch(()=>{});
    const read=await (await this.session(home)).send('Runtime.evaluate',{expression:stop,returnByValue:true});
    if(read.exceptionDetails) throw new Error('The TV page could not stop the effect.');
    return read.result?.value || {ok:false,why:'the TV page did not answer'};
  }
  // What the page on screen has selected, for an app that moves its own
  // highlight with the arrow keys (server.mjs wakeHighlight): the page's
  // address, the selected thing's tag ('' for nothing) and its words, which
  // tell a "Skip to Main Content" link from a tile.
  async selected() {
    const {page,session}=await this.active();
    const read=await session.send('Runtime.evaluate',{expression:"(()=>{const a=document.activeElement;return a && a!==document.body?{tag:a.tagName.toLowerCase(),text:(a.innerText || a.value || '').replace(/\\s+/g,' ').trim().slice(0,80)}:{tag:'',text:''};})()",returnByValue:true});
    const got=read.result?.value || {};
    return {url:page.url || '',tag:got.tag || '',text:got.text || ''};
  }
  // The phone's picture of the TV: one small still of the page on screen.
  // Asked for, never streamed. A playing film shows black in it (the
  // studios' rule), so it is for menus.
  async shot(width=960) {
    const {session}=await this.active();
    const size=await session.send('Runtime.evaluate',{expression:'({w:innerWidth,h:innerHeight})',returnByValue:true});
    const {w=1920,h=1080}=size.result?.value || {};
    const got=await session.send('Page.captureScreenshot',{format:'jpeg',quality:60,optimizeForSpeed:true,
      clip:{x:0,y:0,width:w,height:h,scale:Math.min(1,width/w)}});
    return Buffer.from(got.data,'base64');
  }
  async cursorOverlay(session) {
    const {x,y}=this.cursor;
    await session.send('Runtime.evaluate',{expression:`(() => {
      const parent=document.fullscreenElement || document.body; if (!parent) return;
      let dot=document.getElementById('__jarvis_pointer');
      if (!dot) {dot=document.createElement('div');dot.id='__jarvis_pointer';dot.setAttribute('aria-hidden','true');}
      if (dot.parentNode!==parent) parent.appendChild(dot);
      dot.style.cssText='position:fixed;pointer-events:none;width:14px;height:14px;border:2px solid white;border-radius:50%;background:#211f39;box-shadow:0 0 0 1px #211f39;z-index:2147483647;left:${x}px;top:${y}px;transform:translate(-50%,-50%);';
      clearTimeout(window.__jarvis_pointer_timer);window.__jarvis_pointer_timer=setTimeout(()=>dot.remove(),1800);
    })()`});
  }
  // The volume keys go to one PowerShell that stays open (volume.ps1 -Serve).
  // Starting one for each press cost 0.4 s (measured on the P3, 2026-10-02):
  // PowerShell's own start, then compiling the key code. Five quick taps
  // took two seconds, one after the other, and every other press waited
  // behind them (Chris, 2026-10-02: "sound is very buggy"). When the open
  // one cannot be used, the press goes the old way.
  async volumeKey(key) {
    if(!this.volumeOneByOne) {
      try {
        this.volumeShellUp().stdin.write(key+'\n');
        // A key moves the number, and nothing here knows by how much.
        if(this.volumeNow) this.volumeNow.at=0;
        return;
      } catch {this.volumeShell=null;}
    }
    await exec('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',this.volumeScript,'-Action',key],{timeout:8000,windowsHide:true});
  }
  // The one PowerShell that stays open, started when it is first needed.
  volumeShellUp() {
    if(!this.volumeShell) {
      const shell=this.spawnVolume();
      const gone=()=>{if(this.volumeShell===shell) {this.volumeShell=null;this.volumeHeard('');}};
      // A shell that ends at once is an older volume.ps1 with no -Serve.
      const born=Date.now();
      shell.on('exit',code=>{gone();if(code && Date.now()-born<5000) this.volumeOneByOne=true;});
      shell.on('error',()=>{gone();this.volumeOneByOne=true;});
      shell.stdin.on('error',gone);
      // Its answers to "get" and "set N": one line each, in the order asked.
      let rest='';
      shell.stdout?.on('data',chunk=>{
        rest+=chunk;
        for(let end;(end=rest.indexOf('\n'))>=0;rest=rest.slice(end+1)) this.volumeHeard(rest.slice(0,end).trim());
      });
      this.volumeShell=shell;
    }
    return this.volumeShell;
  }
  spawnVolume() {
    return spawn('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',this.volumeScript,'-Serve'],{windowsHide:true,stdio:['pipe','pipe','ignore']});
  }
  // The volume as a number, for the phone's slider (volume.ps1 "get" and
  // "set N"): Windows' own volume, 0 to 100, set in one step. An older
  // volume.ps1 answers nothing; after one ask with no answer, this says so
  // at once and the phone falls back to the keys.
  volumeHeard(line) {
    const ask=this.volumeAsks?.shift();
    const m=/^level (\d{1,3}) ([01])$/.exec(line);
    if(m) this.volumeNow={level:Math.min(100,Number(m[1])),muted:m[2]==='1',at:Date.now()};
    if(!ask) return;
    clearTimeout(ask.timer);
    if(m) this.volumeHasLevel=true;
    ask.done(m?{level:this.volumeNow.level,max:100,muted:this.volumeNow.muted}:null);
  }
  volumeAsk(line,wait=this.volumeHasLevel?2500:12000) {
    // The first ask also pays for PowerShell's start and its compile.
    if(this.volumeOneByOne || this.volumeHasLevel===false) return Promise.resolve(null);
    return new Promise(done=>{
      const ask={done};
      ask.timer=setTimeout(()=>{
        const at=this.volumeAsks.indexOf(ask);
        if(at>=0) this.volumeAsks.splice(at,1);
        // Never answered once: this volume.ps1 has no numbers.
        if(this.volumeHasLevel===undefined) this.volumeHasLevel=false;
        done(null);
      },wait);
      (this.volumeAsks ||= []).push(ask);
      try {this.volumeShellUp().stdin.write(line+'\n');}
      catch {this.volumeShell=null;this.volumeHeard('');}
    });
  }
  // Ask Windows now. null where the volume has no number.
  volumeLevel() {return this.volumeOn?this.volumeAsk('get'):Promise.resolve(null);}
  volumeSet(level) {return this.volumeOn?this.volumeAsk('set '+Math.max(0,Math.min(100,Math.round(level)))):Promise.resolve(null);}
  // What was last heard, with its age in seconds: asks nothing.
  volumeKnown() {
    const now=this.volumeNow;
    return now?{level:now.level,max:100,muted:now.muted,age:Math.round((Date.now()-now.at)/100)/10}:null;
  }
  // The pad's Full screen button: the video's own full screen, on or off.
  // It used to send F11, which is Chrome's key, not the video's: a press
  // took the whole window out of full screen and showed Chrome's tabs and
  // the Windows taskbar on the TV (Chris, 2026-10-02). With no video on the
  // page, the window is only made to fill the TV again. Returns what the
  // video does now, or null when there is none.
  async fullscreenKey() {
    const {page,session}=await this.active();
    let got=null;
    if(page.id!==this.homeId) {
      const read=await session.send('Runtime.evaluate',{expression:'Boolean(document.fullscreenElement || document.webkitFullscreenElement)',returnByValue:true});
      try {got=await this.media(read.result?.value ? 'exit_fullscreen' : 'fullscreen');}
      catch(error) {if(error.status!==409) throw error;}   // 409: no video on this page
    }
    if(!got) await this.fill(session,page.id);
    return got;
  }
  async input(action) {
    if (['volume_up','volume_down','mute'].includes(action.key)) {
      if (process.platform !== 'win32' || !this.volumeScript) throw new Error('System volume is available on the Windows P3.');
      await this.volumeKey(action.key);
      return;
    }
    if (action.type==='key' && action.key==='fullscreen') {await this.fullscreenKey();return;}
    const {session}=await this.active();
    if (action.type==='move') {
      const size=await session.send('Runtime.evaluate',{expression:'({w:innerWidth,h:innerHeight})',returnByValue:true});
      const {w=1280,h=720}=size.result?.value || {};
      this.cursor.x=Math.max(0,Math.min(w-1,this.cursor.x+action.dx));
      this.cursor.y=Math.max(0,Math.min(h-1,this.cursor.y+action.dy));
      await session.send('Input.dispatchMouseEvent',{type:'mouseMoved',...this.cursor});
      await this.cursorOverlay(session);
    } else if (action.type==='click') {
      if (Number.isFinite(action.x)) {
        // A tap on the phone's picture: the pointer jumps there first.
        const size=await session.send('Runtime.evaluate',{expression:'({w:innerWidth,h:innerHeight})',returnByValue:true});
        const {w=1280,h=720}=size.result?.value || {};
        this.cursor={x:Math.round(action.x*(w-1)),y:Math.round(action.y*(h-1))};
        await session.send('Input.dispatchMouseEvent',{type:'mouseMoved',...this.cursor});
        await this.cursorOverlay(session);
      }
      const button=action.button || 'left';
      await session.send('Input.dispatchMouseEvent',{type:'mousePressed',...this.cursor,button,buttons:button==='right'?2:1,clickCount:1});
      await session.send('Input.dispatchMouseEvent',{type:'mouseReleased',...this.cursor,button,buttons:0,clickCount:1});
    } else if (action.type==='scroll') {
      await session.send('Input.dispatchMouseEvent',{type:'mouseWheel',...this.cursor,deltaX:action.dx,deltaY:action.dy});
    } else if (action.type==='text') {
      await session.send('Input.insertText',{text:action.text});
    } else if (action.type==='key') {
      // Through the shared video script, which seeks Netflix through its own
      // player: setting currentTime there stops the film with an error.
      if (['play_pause','rewind','forward'].includes(action.key)) {
        const verb={play_pause:'toggle',rewind:'back',forward:'forward'}[action.key];
        const got=await this.media(verb,{seconds:10});
        if(!got) throw new Error('Open an app first.');
      } else if (action.key==='back') {
        const history=await session.send('Page.getNavigationHistory');
        if (history.currentIndex>0) await session.send('Page.navigateToHistoryEntry',{entryId:history.entries[history.currentIndex-1].id});
        else {
          await session.send('Input.dispatchKeyEvent',{type:'rawKeyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
          await session.send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
        }
      } else {
        const [key,code,windowsVirtualKeyCode]=keys[action.key];
        const params={key,code,windowsVirtualKeyCode,...(process.platform==='win32'?{nativeVirtualKeyCode:windowsVirtualKeyCode}:{})};
        await session.send('Input.dispatchKeyEvent',{type:'rawKeyDown',...params});
        await session.send('Input.dispatchKeyEvent',{type:'keyUp',...params});
      }
    }
  }
  // ------------------------------------------------------------ ultra scroll
  // One to ten TikTok or Reels feeds side by side (Chris, 2026-10-02). Both
  // sites refuse to load inside another page, so each feed is a window of its
  // own, tiled over the TV. They share this profile's sign-ins. Feeds already
  // up keep playing; only new ones load. Every feed plays its sound.
  ultraState() {return this.ultraFeeds?.ids.length ? {service:this.ultraFeeds.service,count:this.ultraFeeds.ids.length} : null;}
  async ultra(url,count,service) {
    const pages=await this.pages();
    const home=pages.find(p=>p.id===this.homeId);
    if(!home) throw new Error('Start the Jarvis browser first.');
    if(this.ultraFeeds && this.ultraFeeds.service!==service) await this.ultraClose();
    if(!this.ultraFeeds) {
      // The app that was open goes, the way opening another app replaces it.
      for(const page of pages.filter(p=>p.id!==home.id)) await this.closePage(page.id);
      this.mediaId=null;this.ultraFeeds={service,ids:[],placed:new Map()};
    }
    const feeds=this.ultraFeeds;
    feeds.ids=feeds.ids.filter(id=>pages.some(p=>p.id===id));   // closed by hand
    while(feeds.ids.length>count) await this.closePage(feeds.ids.pop());
    const homeSession=await this.session(home);
    while(feeds.ids.length<count) {
      // A blank window first, so the page is set up before the site loads:
      // its size, and the script that keeps its sound on.
      const {targetId}=await homeSession.send('Target.createTarget',{url:'about:blank',newWindow:true});
      feeds.ids.push(targetId);
      const session=await this.session(this.feedPage(targetId));
      if(!this.ultraEdge) {
        // The window's frame: its bar on top and its thin edges. Every feed
        // window has the same one, so it is read once, before any shrinking.
        const m=(await session.send('Runtime.evaluate',{expression:'({ow:outerWidth,oh:outerHeight,iw:innerWidth,ih:innerHeight})',returnByValue:true})).result?.value;
        const side=m && m.ow>=m.iw ? Math.round((m.ow-m.iw)/2) : 0;
        this.ultraEdge={side,bar:m && m.oh>=m.ih ? Math.max(0,m.oh-m.ih-side) : 0};
      }
      // Sites mute a video that starts without a tap; this unmutes it again
      // once the page has had a press (see ultraWake).
      await session.send('Page.addScriptToEvaluateOnNewDocument',{source:UNMUTE}).catch(()=>{});
      await this.ultraSize(session,1);
      await session.send('Page.navigate',{url});
      for(const ms of [4000,10000]) setTimeout(()=>this.ultraWake(targetId).catch(()=>{}),ms);
    }
    await this.ultraPlace(homeSession);
    this.activeId=feeds.ids[0];this.lastFocus=0;
    return {message:'Ultra scroll on the TV',ultra:this.ultraState()};
  }
  feedPage(id) {return {id,webSocketDebuggerUrl:`ws://127.0.0.1:${this.port}/devtools/page/${id}`};}
  async closePage(id) {
    try {await this.http('/json/close/'+id);} catch {}
    this.sessions.get(id)?.close();this.sessions.delete(id);
  }
  async ultraClose() {
    for(const id of this.ultraFeeds?.ids || []) await this.closePage(id);
    this.ultraFeeds=null;
  }
  // The grid that makes each 9:16 video the widest: ten feeds are two rows
  // of five. The same rule as the bedroom's UltraGrid.swift.
  static ultraGrid(n,w,h) {
    let best={rows:1,cols:Math.max(1,n)},widest=0;
    for(let rows=1;rows<=3;rows++) {
      const cols=Math.ceil(n/rows);
      if((rows-1)*cols>=n) continue;
      const video=Math.min(w/cols,(h/rows)*9/16);
      if(video>widest+0.5) {best={rows,cols};widest=video;}
    }
    return best;
  }
  // The page stays ULTRA_PAGE; only the shrink changes. A small window
  // would otherwise get the phone page, which asks for the app.
  async ultraSize(session,scale) {
    await session.send('Emulation.setDeviceMetricsOverride',{width:ULTRA_PAGE.w,height:ULTRA_PAGE.h,deviceScaleFactor:0,mobile:false,scale});
  }
  async ultraPlace(homeSession) {
    const {ids,placed}=this.ultraFeeds;
    const read=await homeSession.send('Runtime.evaluate',{expression:'({x:screen.availLeft||0,y:screen.availTop||0,w:screen.availWidth,h:screen.availHeight})',returnByValue:true});
    const screen=read.result?.value || {x:0,y:0,w:1920,h:1080};
    const {rows,cols}=Browser.ultraGrid(ids.length,screen.w,screen.h);
    const w=screen.w/cols,h=screen.h/rows;
    // Each window is the page shrunk to fit its cell, in the cell's middle.
    const scale=Math.min(w/ULTRA_PAGE.w,h/ULTRA_PAGE.h);
    const pw=Math.round(ULTRA_PAGE.w*scale),ph=Math.round(ULTRA_PAGE.h*scale);
    const tiles=ids.map((id,i)=>{
      const row=Math.floor(i/cols),col=i%cols;
      const inRow=row===rows-1?ids.length-row*cols:cols;
      const x=screen.x+(screen.w-inRow*w)/2+col*w,y=screen.y+row*h;
      return {id,row,left:Math.round(x+(w-pw)/2),top:Math.round(y+(h-ph)/2)};
    });
    const {side,bar}=this.ultraEdge || {side:0,bar:0};
    // Bottom row first, so each row above is drawn over the window bar of
    // the row below it. The top row's bar sits above the screen. A window
    // that stays put is only raised, never resized.
    for(const tile of [...tiles].sort((a,b)=>b.row-a.row)) {
      const session=await this.session(this.feedPage(tile.id));
      const spot=[tile.left,tile.top,pw,ph].join();
      if(placed.get(tile.id)!==spot) {
        const {windowId}=await session.send('Browser.getWindowForTarget',{targetId:tile.id});
        if(!placed.has(tile.id)) await session.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'normal'}});
        await session.send('Browser.setWindowBounds',{windowId,bounds:{left:tile.left-side,top:tile.top-bar,width:pw+2*side,height:ph+bar+side}});
        await this.ultraSize(session,scale);
        placed.set(tile.id,spot);
      }
      await session.send('Target.activateTarget',{targetId:tile.id}).catch(()=>{});
    }
    for(const id of placed.keys()) if(!ids.includes(id)) placed.delete(id);
  }
  // A press the page counts as a person's, so its sound may play.
  async ultraWake(id) {
    const session=await this.session(this.feedPage(id));
    await session.send('Runtime.evaluate',{expression:UNMUTE_NOW,userGesture:true});
  }
  async ultraNext(way,feed) {
    const ids=this.ultraFeeds?.ids || [];
    if(!ids.length) throw new Error('Ultra scroll is not on.');
    const targets=feed==='all'?ids:ids.slice(feed-1,feed);
    if(!targets.length) throw new Error('There is no feed '+feed+'.');
    const [key,code,windowsVirtualKeyCode]=keys[way==='prev'?'up':'down'];
    const params={key,code,windowsVirtualKeyCode,...(process.platform==='win32'?{nativeVirtualKeyCode:windowsVirtualKeyCode}:{})};
    await Promise.all(targets.map(async id=>{
      const session=await this.session(this.feedPage(id));
      await session.send('Input.dispatchKeyEvent',{type:'rawKeyDown',...params});
      await session.send('Input.dispatchKeyEvent',{type:'keyUp',...params});
      await session.send('Runtime.evaluate',{expression:UNMUTE_NOW,userGesture:true}).catch(()=>{});
    }));
    return {message:'Control sent'};
  }
  // Like, comments, save or pause on one feed or all, with the first
  // feed's own words back, and "on 3 feeds" when there were more.
  async ultraDo(verb,feed) {
    const ids=this.ultraFeeds?.ids || [];
    if(!ids.length) throw new Error('Ultra scroll is not on.');
    const targets=feed==='all'?ids:ids.slice(feed-1,feed);
    if(!targets.length) throw new Error('There is no feed '+feed+'.');
    const expression=`(\n${feedScript()}\n)(${JSON.stringify(verb)})`;
    const said=await Promise.all(targets.map(async id=>{
      const session=await this.session(this.feedPage(id));
      const read=await session.send('Runtime.evaluate',{expression,returnByValue:true,userGesture:true}).catch(e=>({error:e}));
      return read.result?.value || {ok:false,why:'the page did not answer'};
    }));
    const good=said.filter(x=>x.ok);
    if(!good.length) {const why=said[0].why || 'the page did not answer';throw new Error(why[0].toUpperCase()+why.slice(1)+'.');}
    return {message:(good[0].say || 'Done')+(targets.length>1?` on ${good.length} feeds`:'')};
  }
  async close() {for(const session of this.sessions.values()) session.close();this.sessions.clear();this.process?.kill();}
}
