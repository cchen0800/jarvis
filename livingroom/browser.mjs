import { spawn, execFile } from 'node:child_process';
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { resolve, join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
// Does this read of the page say what a press expects (tvos/media.js
// `want`)? A yes or no must match exactly. A time within 1.5 s is near
// enough, because a video that plays moves while the read is on its way.
export const says=(row,want)=>Object.entries(want).every(([key,asked])=>{
  const got=row[key];
  if(typeof asked==='boolean') return got===asked;
  if(typeof asked==='number') return typeof got==='number' && Math.abs(got-asked)<=1.5;
  return false;
});
// The longest a new app loads behind Home before it comes to the front.
export const LOAD_BEHIND_MS=1800;
// Apps kept paused behind Home, so the last few come back with no load
// (Chris, 2026-12-18: "keep your last three apps"). One tab each, most
// recent first; an app left longer than PARK_MAX_MS is let go.
export const PARK_MAX=3;
export const PARK_MAX_MS=60*60*1000;
const hostOf=url=> {try {return new URL(url).hostname.replace(/^www\./,'');} catch {return '';}};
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
// A spare feed waits silent, off the screen, until it comes on. Chrome
// has no way to mute one page, so this refuses the page's own play() while
// the hold is on, and pauses and mutes anything that starts anyway. It runs
// in the page's own world (where the site calls play), before the site does.
const HOLD=`(()=>{window.__jarvisUltraHold=true;if(window.__jarvisUltraHeld)return;window.__jarvisUltraHeld=true;
const play=HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play=function(){if(window.__jarvisUltraHold){this.muted=true;return Promise.reject(new DOMException('Held by the TV','NotAllowedError'));}return play.apply(this,arguments);};
const still=()=>{if(window.__jarvisUltraHold)for(const m of document.querySelectorAll('video,audio')){m.muted=true;if(!m.paused)m.pause();}};
new MutationObserver(still).observe(document,{childList:true,subtree:true});setInterval(still,200);})();`;
// Three spares, because he taps + three or four times in a row; never more
// than eleven feed windows in all.
const ULTRA_SPARES=3, ULTRA_WINDOWS=11;
// Where a feed waits when it is not on the TV: off the screen, at its size.
// Until 2026-11-04 a spare was minimized. On the P3 that showed: Windows
// drew each window shrinking to the taskbar and back, bar and all. And at
// 19:22 that day the second Reels feed, most likely a minimized spare
// coming back, was the last thing the TV's Chrome did before its graphics
// part froze for a minute and a half and Chrome started a new one.
const ULTRA_AWAY={left:-10000,top:0};
// Windows' taskbar goes while the feeds are up (taskbar.ps1).
const TASKBAR=join(HERE,'taskbar.ps1');
// Ultra scroll's eye in each feed (tvos/ultra.js), shared with the bedroom.
// In the repo it is read from tvos/; the P3's copy keeps it in public/. Read
// again after a few seconds, so a copied file works without a restart.
let ultraFile={at:0,text:''};
export function ultraScript() {
  if(Date.now()-ultraFile.at<5000 && ultraFile.text) return ultraFile.text;
  for(const file of [join(HERE,'public','ultra.js'),join(HERE,'..','tvos','ultra.js')])
    if(existsSync(file)) {ultraFile={at:Date.now(),text:readFileSync(file,'utf8').trim()};return ultraFile.text;}
  throw new Error('Ultra scroll is missing a file on this P3. Copy tvos/ultra.js to public/.');
}

// The phone's video controls, shared with the bedroom (tvos/media.js). In
// the repo it is read from tvos/; the P3's copy keeps it in public/. Cached
// for a few seconds so a copied file works without a restart and 4 Hz polls
// do not block the event loop with readFileSync on every call.
let mediaFile={at:0,text:''};
export function mediaScript() {
  if(Date.now()-mediaFile.at<5000 && mediaFile.text) return mediaFile.text;
  for(const file of [join(HERE,'public','media.js'),join(HERE,'..','tvos','media.js')])
    if(existsSync(file)) {mediaFile={at:Date.now(),text:readFileSync(file,'utf8').trim()};return mediaFile.text;}
  throw new Error('The video controls are missing on this P3. Copy tvos/media.js to public/.');
}
// The intercom and the effects, shared with the bedroom (tvos/fx.js). In the
// repo it is read from tvos/; the P3's copy keeps it in public/.
let fxFile={at:0,text:''};
export function fxScript() {
  if(Date.now()-fxFile.at<5000 && fxFile.text) return fxFile.text;
  for(const file of [join(HERE,'public','fx.js'),join(HERE,'..','tvos','fx.js')])
    if(existsSync(file)) {fxFile={at:Date.now(),text:readFileSync(file,'utf8').trim()};return fxFile.text;}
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
      const timer = setTimeout(()=> {
        this.pending.delete(id);
        // Close the wedged socket so the next call reconnects cleanly instead
        // of poisoning the serial queue behind dead promises.
        try { this.socket.close(); } catch {}
        reject(new Error('Browser did not answer '+method+'.'));
      },5000);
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
    const session = new CDP(url.href); await session.ready; this.sessions.set(page.id,session);
    session.socket.addEventListener('close',()=>{ if(this.sessions.get(page.id)===session) this.sessions.delete(page.id); },{once:true});
    // No scroll bars on the TV (Chris, 2026-10-25). --hide-scrollbars does it
    // for a Chrome this server launches. A Chrome that was already running
    // gets it here instead, from the page's next load, while this server is up.
    // Wait for its answer: a navigation sent before it carried no setting to
    // the new page one time in ten. Never more than a second.
    await Promise.race([session.send('Emulation.setScrollbarsHidden',{hidden:true}).catch(()=>{}),sleep(1000)]);
    return session;
  }
  // Opens the TV's browser. start() calls this one time only: a second
  // start() after a slow launch looks for that browser again and never opens
  // a second one.
  launch() {
    if (!this.binary || !existsSync(this.binary)) throw new Error('Edge or Chrome was not found.');
    mkdirSync(this.profile,{recursive:true});
    // Chrome dropped --disable-session-crashed-bubble; --hide-crash-restore-bubble
    // is what keeps "Restore pages?" off the TV after a real crash now.
    // --hide-scrollbars: no page on the TV shows a scroll bar (Chris,
    // 2026-10-25, over Prime Video). A wheel, the keys and the phone still scroll.
    const args = ['--remote-debugging-address=127.0.0.1','--remote-debugging-port='+this.port,
      '--user-data-dir='+resolve(this.profile),'--no-first-run','--disable-session-crashed-bubble',
      '--hide-crash-restore-bubble','--hide-scrollbars',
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
    // A server that stopped with Ultra scroll on left the taskbar hidden.
    this.taskbar(true,true);
    await this.fill(await this.session(home),home.id);
    await this.quiet(await this.session(home));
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
  // No site puts a notification on the TV: YouTube and the rest are told no
  // for every address, and they never ask. Windows' own pop-ups for the TV's
  // user were switched off on 2026-11-19 (Chris: "the Windows notifications
  // will show up, so find a way to block those"). The answer holds while
  // this server is connected, so it is given again at every start.
  async quiet(session) {
    if(this.headless) return;
    try {await session.send('Browser.setPermission',{permission:{name:'notifications'},setting:'denied'});}
    catch {}   // never the reason the TV does not start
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
  // `park`: an app of another site on screen is paused and kept behind,
  // the way Home keeps it, and the new one loads in a tab of its own.
  async navigate(url,{park=false}={}) {
    if (this.ultraFeeds) await this.ultraClose();
    let pages = await this.pages();
    const home=pages.find(p=>p.id===this.homeId);
    if (!home) throw new Error('Start the Jarvis browser first.');
    this.parkedTabs=this.liveParked(pages);
    let page = pages.find(p=>p.id===this.mediaId && !this.isParked(p.id)), fresh=false;
    if (page && park && page.id===this.activeId && hostOf(page.url) && hostOf(page.url)!==hostOf(url)) {
      await this.parkTab(page);page=null;
    }
    // A new tab is made behind the one in front, so neither Home nor the
    // last app's picture gives way to a white page while it loads.
    if (!page) {
      try {
        const id=(await (await this.session(home)).send('Target.createTarget',{url:'about:blank',background:true})).targetId;
        page=(await this.pages()).find(p=>p.id===id) || this.feedPage(id);
      } catch {
        page=await this.http('/json/new?'+encodeURIComponent(url),'PUT');fresh=true;
      }
      this.mediaId=page.id;
    }
    const session = await this.session(page);
    // A tab that is not in front (behind Home, or behind the app it
    // replaces) loads there and comes to the front once its page is in, or
    // after LOAD_BEHIND_MS at most. Brought to the front at once, the tab
    // behind Home showed the last app for a second (Chris, 2026-10-27).
    const behind=!fresh && page.id!==this.activeId;
    if (behind) await this.mark(session);
    const result = await session.send('Page.navigate',{url});
    if (result.errorText) throw new Error(result.errorText);
    if (behind) await this.loaded(session);
    // The tab goes from app to app, so its history holds the apps before
    // this one. Those pages are not behind this app's first page (behind).
    try {
      const h=await session.send('Page.getNavigationHistory');
      this.before=new Set(h.entries.slice(0,h.currentIndex).map(e=>e.id));
    } catch {this.before=new Set();}
    await session.send('Page.bringToFront');this.activeId=page.id;this.lastFocus=0;
    await this.fill(session,page.id);
    this.cursor={x:400,y:300};
    return {message:'Opened website',url}; // Playback/subscription status is not inferred.
  }
  // Mark the page a tab holds now, so the next one can be told from it
  // even at the same address.
  async mark(session) {
    try {await session.send('Runtime.evaluate',{expression:'window.__jarvisLeaving=true',returnByValue:true});}
    catch {}
  }
  // Wait until the tab holds a new page that is past its first parse.
  async loaded(session,most=LOAD_BEHIND_MS) {
    const end=Date.now()+most;
    while(Date.now()<end) {
      try {
        const read=await Promise.race([
          session.send('Runtime.evaluate',{expression:'[!window.__jarvisLeaving,location.href,document.readyState]',returnByValue:true}),
          sleep(400).then(()=>null)]);
        const [fresh,href,state]=read?.result?.value || [];
        if(fresh && href!=='about:blank' && state && state!=='loading') return true;
      } catch {}   // the page is between documents
      await sleep(80);
    }
    return false;
  }
  // The home page fades to black while the app loads behind it. Only while Home is in front; never waited on.
  async grow(id) {
    if(!id || this.activeId!==this.homeId) return false;
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home) return false;
    const read=await (await this.session(home)).send('Runtime.evaluate',{expression:`Boolean(window.jarvisStage?.grow?.(${JSON.stringify(id)}))`,returnByValue:true});
    return Boolean(read.result?.value);
  }
  async wake() {
    const {page,session}=await this.active();
    if(page.id!==this.homeId)return false;
    const result=await session.send('Runtime.evaluate',{expression:'Boolean(window.jarvisStage?.wake())',returnByValue:true});
    return Boolean(result.result?.value);
  }
  async standby(scene,wallpaper) {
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
  // `park` keeps the app's tab behind the home page, paused, so the same
  // app comes back as it was (unpark): the video at its second, no page
  // load, no ad (2026-10-25). Only the Home press parks. Every other way
  // home (the screensaver, a theme step) closes the app as before.
  async homePage({park=false}={}) {
    if (this.ultraFeeds) await this.ultraClose();
    const pages = await this.pages();
    const home=pages.find(p=>p.id===this.homeId);
    if (!home) throw new Error('Start the Jarvis browser first.');
    const media=park ? pages.find(p=>p.id===this.mediaId && p.id!==home.id && !this.isParked(p.id)) : null;
    this.parkedTabs=park ? this.liveParked(pages) : [];
    // Home comes to the front first, so the screen changes at once. The app
    // behind it is paused and the extra tabs close after (2026-12-04: they
    // came first, and a slow tab held Home back).
    const homeSession=await this.session(home);
    await homeSession.send('Page.bringToFront');this.activeId=home.id;this.mediaId=null;this.lastFocus=0;this.ultraFeeds=null;
    if(media) await this.parkTab(media,{close:false});
    // This profile belongs to the living-room screen. Home stops its media,
    // including a player opened in a new tab, while preserving login cookies.
    // A window that closed a moment ago may still be listed.
    for (const page of pages.filter(p=>p.id!==home.id && !this.isParked(p.id))) await this.closePage(page.id);
    await this.fill(homeSession,home.id);
    return {message:'Home'};
  }
  isParked(id) {return (this.parkedTabs || []).some(t=>t.id===id);}
  // The parked tabs still open and not too old; the old ones close.
  liveParked(pages) {
    const alive=new Set(pages.map(p=>p.id)),now=Date.now(),keep=[];
    for(const t of this.parkedTabs || []) {
      if(!alive.has(t.id)) continue;
      if(now-t.at>PARK_MAX_MS) {this.closePage(t.id);continue;}
      keep.push(t);
    }
    return keep;
  }
  // Pause an app and keep its tab behind, first in line. The same site
  // parked before is let go, and so is the oldest past PARK_MAX.
  async parkTab(page,{close=true}={}) {
    // Paused first, and only a video that was playing plays again later.
    let playing=false;
    try {
      const session=await this.session(page),script=mediaScript();
      const read=await session.send('Runtime.evaluate',{expression:mediaCall(script,'status',{}),returnByValue:true});
      const now=read.result?.value;
      playing=Boolean(now?.ok && now.found && !now.paused);
      if(playing) await session.send('Runtime.evaluate',{expression:mediaCall(script,'pause',{}),returnByValue:true,userGesture:true});
    } catch {}
    const host=hostOf(page.url),gone=[];
    const rest=(this.parkedTabs || []).filter(t=>t.id!==page.id && !(host && hostOf(t.url)===host && gone.push(t)));
    this.parkedTabs=[{id:page.id,url:page.url,playing,at:Date.now()},...rest];
    while(this.parkedTabs.length>PARK_MAX) gone.push(this.parkedTabs.pop());
    if(this.mediaId===page.id) this.mediaId=null;
    for(const t of gone) close ? await this.closePage(t.id) : this.closePage(t.id);
  }
  // The address of the app parked last, or of the newest one `match`
  // accepts; null when there is none.
  parkedUrl(match) {
    const t=(this.parkedTabs || []).find(t=>!match || match(t.url));
    return t?.url || null;
  }
  // A parked app back in front, as it was: the newest one `match` accepts,
  // or the last one parked. An app on screen goes behind in its place.
  // Null when its tab is gone.
  async unpark(match) {
    const parked=(this.parkedTabs || []).find(t=>!match || match(t.url));
    if(!parked) return null;
    this.parkedTabs=this.parkedTabs.filter(t=>t!==parked);
    const pages=await this.pages();
    const page=pages.find(p=>p.id===parked.id);
    if(!page) return null;
    const front=pages.find(p=>p.id===this.activeId && p.id!==this.homeId && p.id!==page.id && !this.isParked(p.id));
    if(front) await this.parkTab(front);
    const session=await this.session(page);
    await session.send('Page.bringToFront');this.activeId=page.id;this.mediaId=page.id;this.lastFocus=0;
    await this.fill(session,page.id);
    if(parked.playing) {
      try {await session.send('Runtime.evaluate',{expression:mediaCall(mediaScript(),'play',{}),returnByValue:true,userGesture:true});} catch {}
    }
    this.cursor={x:400,y:300};
    return {message:'Back',url:page.url};
  }
  // The page Back would go to in the open tab: its title and address, or
  // {} when this is the first page of the app (server.mjs backPlan).
  async behind(session) {
    const h=await session.send('Page.getNavigationHistory');
    const prev=h.currentIndex>0 ? h.entries[h.currentIndex-1] : null;
    if(!prev || this.before?.has(prev.id) || !/^https?:/i.test(prev.url || '')) return {};
    return {title:prev.title || '',url:prev.url};
  }
  async status() {
    try {
      const {page}=await this.active();
      const home=(await this.pages()).find(p=>p.id===this.homeId);
      const read=await (await this.session(home)).send('Runtime.evaluate',{expression:'window.jarvisStage?.status()',returnByValue:true});
      const behind=page.id===this.homeId ? null : await this.behind(await this.session(page)).catch(()=>null);
      return {connected:true,title:page.title,url:page.url,ambient:read.result?.value || null,...(behind?{behind}:{})};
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
    if(!got.ok) throw Object.assign(new Error(got.why ? got.why[0].toUpperCase()+got.why.slice(1)+'.' : 'The video did not answer.'),{status:409,got});
    // A read of the list and a scroll of the comments change nothing a look
    // after them would see, nor does finding the Skip button (skip_at).
    if(['list','comments_up','comments_down','skip_at'].includes(verb)) return got;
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
    // play() and a seek settle on their own time, so the answer is the page
    // read back. A press that says what it expects (tvos/media.js `want`)
    // is read until the page says it: six looks, 0.39 s at most. Before,
    // every press waited a flat 0.35 s for one read, and that was the whole
    // cost of a video button in the living room: 386 ms a press in the
    // record, where a click costs 40 ms (2026-11-19). The bedroom has done
    // this since 2026-11-13 (BrowserPanel.readSettled).
    const want=got.want;
    let now={};
    if(!want) {await sleep(350);now=await run('status',{});}
    else for(let look=0;look<6;look++) {
      await sleep(look===0?40:70);
      now=await run('status',{});
      if(now.ok && says(now,want)) break;
    }
    const out={...got,...(now.ok?now:{}),say:got.say};
    delete out.want;
    return out;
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
      const read=await session.send('Runtime.evaluate',{expression:`(()=>{const mp=document.querySelector('#movie_player');if(mp&&location.hostname.endsWith('youtube.com'))return mp.classList.contains('ytp-fullscreen');return Boolean(document.fullscreenElement||document.webkitFullscreenElement);})()`,returnByValue:true});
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
  // up keep playing; only new ones come on. Every feed plays its sound.
  //
  // Since 2026-10-25, the bedroom's three rules (UltraGrid.swift), from
  // tvos/ultra.js read in each feed twice a second, in a script world of its
  // own: only the video shows (Emulation's viewport is the video's box of the
  // page), an added feed is a spare already loaded (off the screen, and held
  // silent by HOLD), and no two feeds play the same video. Each feed is a
  // popup window, which may be any width: a normal window is never narrower
  // than 500 pixels, so five across the TV overlapped, and with only the
  // video showing, the overlap would show the page beside it.
  ultraState() {return this.ultraFeeds?.ids.length ? {service:this.ultraFeeds.service,count:this.ultraFeeds.ids.length} : null;}
  // One change to the grid at a time: a tap on + while the last one is
  // still placing windows, and a spare being made, wait their turn.
  ultraSerial(job) {
    const run=(this.ultraQueue || Promise.resolve()).then(job,job);
    this.ultraQueue=run.catch(()=>{});
    return run;
  }
  ultra(url,count,service) {return this.ultraSerial(()=>this.ultraNow(url,count,service));}
  async ultraNow(url,count,service) {
    const pages=await this.pages();
    const home=pages.find(p=>p.id===this.homeId);
    if(!home) throw new Error('Start the Jarvis browser first.');
    if(this.ultraFeeds && this.ultraFeeds.service!==service) await this.ultraCloseNow();
    let fresh=false;
    if(!this.ultraFeeds) {
      // The app that was open goes, the way opening another app replaces it.
      for(const page of pages.filter(p=>p.id!==home.id)) await this.closePage(page.id);
      this.mediaId=null;this.parkedTabs=[];fresh=true;
      this.ultraFeeds={service,url,ids:[],spares:[],feed:new Map(),owner:new Map(),placed:new Map()};
      this.taskbar(false);
    }
    const grid=this.ultraFeeds;
    const alive=new Set((await this.pages()).map(p=>p.id));
    grid.ids=grid.ids.filter(id=>alive.has(id));   // closed by hand
    grid.spares=grid.spares.filter(id=>alive.has(id));
    const homeSession=await this.session(home);
    while(grid.ids.length>count) await this.ultraRetire(grid.ids.pop());
    const coming=[];
    while(grid.ids.length<count) {
      const spare=grid.spares.find(id=>grid.feed.get(id)?.crop) ?? grid.spares[0];
      if(spare) {grid.spares=grid.spares.filter(id=>id!==spare);grid.ids.push(spare);coming.push(spare);}
      else grid.ids.push(await this.ultraOpen(homeSession,url,false));
    }
    if(this.ultraFeeds!==grid) throw new Error('Ultra scroll was closed.');
    await this.ultraPlace(homeSession);
    for(const id of coming) await this.ultraBringOn(id);
    this.activeId=grid.ids[0];this.lastFocus=0;
    if(!grid.ticker) {
      grid.ticker=setInterval(()=>{
        if(this.ultraFeeds!==grid) return clearInterval(grid.ticker);   // Home closed it
        for(const id of [...grid.ids,...grid.spares]) this.ultraCall(id,'tick');
      },500);
    }
    this.ultraSpareSoon(fresh?1200:500);
    return {message:'Ultra scroll on the TV',ultra:this.ultraState()};
  }
  feedPage(id) {return {id,webSocketDebuggerUrl:`ws://127.0.0.1:${this.port}/devtools/page/${id}`};}
  async closePage(id) {
    try {await this.http('/json/close/'+id);} catch {}
    this.sessions.get(id)?.close();this.sessions.delete(id);
  }
  // Home and every app close the grid, after a spare that is still being
  // made: it would be left behind, a window nobody asked for.
  // Since 2026-11-04 they do not wait for a change still in progress: when
  // the TV's Chrome froze, Home waited behind it and the phone said the P3
  // was offline. A window still being made closes itself (ultraOpen).
  ultraClose() {return this.ultraCloseNow();}
  async ultraCloseNow() {
    const grid=this.ultraFeeds;
    if(!grid) return;
    clearInterval(grid.ticker);clearTimeout(grid.sparing);
    this.ultraFeeds=null;
    await Promise.all([...grid.ids,...grid.spares].map(id=>this.closePage(id)));
    this.taskbar(true);
  }
  // Windows' taskbar, hidden while the feeds are up and shown again after
  // (taskbar.ps1). It runs beside the press and never fails one.
  taskbar(show,always=false) {
    if(this.headless || process.platform!=='win32' || !existsSync(TASKBAR) || (!always && Boolean(this.taskbarHidden)===!show)) return;
    this.taskbarHidden=!show;
    exec('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',TASKBAR,'-Action',show?'show':'hide'],{timeout:8000,windowsHide:true})
      .catch(e=>console.log('taskbar '+(show?'show':'hide')+': '+e.message));
  }
  // A popup window for one feed. A browser that will not open one gets a
  // normal window, as before 2026-10-25.
  async ultraWindow(homeSession) {
    const before=new Set((await this.pages()).map(p=>p.id));
    // Small, in the bottom corner, and moved off the screen at once.
    await homeSession.send('Runtime.evaluate',{expression:`window.open('about:blank','_blank','popup,noopener,left=99999,top=99999,width=100,height=100'),true`,userGesture:true}).catch(()=>{});
    for(let i=0;i<30;i++) {
      const page=(await this.pages()).find(p=>!before.has(p.id));
      if(page) return page.id;
      await sleep(50);
    }
    return (await homeSession.send('Target.createTarget',{url:'about:blank',newWindow:true})).targetId;
  }
  // A new feed, off the screen until ultraPlace puts it on. A spare is
  // held silent before its page loads. Home may close the grid meanwhile:
  // the new window then goes too, so no window is left that nobody asked for.
  async ultraOpen(homeSession,url,spare) {
    const grid=this.ultraFeeds;
    const id=await this.ultraWindow(homeSession);
    if(this.ultraFeeds!==grid) {await this.closePage(id);throw new Error('Ultra scroll was closed.');}
    const session=await this.session(this.feedPage(id));
    const feed={born:Date.now(),spare,crop:null,lastRead:null,open:false,video:'',skips:0,skippedAt:0,backAt:0,
      reading:false,at:null,playing:false,hold:null,edge:{side:0,bar:0},world:null,fit:''};
    grid.feed.set(id,feed);
    const {windowId}=await session.send('Browser.getWindowForTarget',{targetId:id});
    feed.edge=await this.ultraFrame(session,windowId);
    if(spare) feed.hold=(await session.send('Page.addScriptToEvaluateOnNewDocument',{source:HOLD}).catch(()=>({}))).identifier || null;
    // Sites mute a video that starts without a tap; this unmutes it again
    // once the page has had a press (the reading is sent as one).
    await session.send('Page.addScriptToEvaluateOnNewDocument',{source:UNMUTE}).catch(()=>{});
    await this.ultraFit(session,feed,ULTRA_PAGE.w,ULTRA_PAGE.h);
    await session.send('Page.navigate',{url});
    if(this.ultraFeeds!==grid) {await this.closePage(id);throw new Error('Ultra scroll was closed.');}
    return id;
  }
  // The window's frame: its bar on top and its thin edges, so ultraPlace can
  // put the bar above the screen or under the row above. It is read from a
  // window of a known size, once the page knows that size, and kept: every
  // popup has the same frame. Read straight after window.open, the P3's new
  // popup said it had no frame, and the bar stood over every feed (Chris,
  // 2026-11-04: "the window is like X minimize").
  async ultraFrame(session,windowId) {
    const W=400,H=700;
    await session.send('Browser.setWindowBounds',{windowId,bounds:{...ULTRA_AWAY,width:W,height:H}});
    if(this.ultraEdge) return this.ultraEdge;
    for(let i=0;i<30;i++) {
      const m=(await session.send('Runtime.evaluate',{expression:'({ow:outerWidth,oh:outerHeight,iw:innerWidth,ih:innerHeight})',returnByValue:true})).result?.value;
      if(m && Math.abs(m.ow-W)<=1 && Math.abs(m.oh-H)<=1 && m.iw>0 && m.ih>0 && m.iw<=m.ow && m.ih<=m.oh) {
        const side=Math.round((m.ow-m.iw)/2);
        return this.ultraEdge={side,bar:Math.max(0,Math.round(m.oh-m.ih-side))};
      }
      await sleep(50);
    }
    return {side:0,bar:0};
  }
  // A spare comes on screen (ultraPlace has moved its window there): its
  // hold is lifted and its video plays.
  async ultraBringOn(id) {
    const feed=this.ultraFeeds?.feed.get(id);
    if(!feed) return;
    feed.spare=false;
    const session=await this.session(this.feedPage(id));
    if(feed.hold) await session.send('Page.removeScriptToEvaluateOnNewDocument',{identifier:feed.hold}).catch(()=>{});
    feed.hold=null;
    await session.send('Runtime.evaluate',{expression:'window.__jarvisUltraHold=false',userGesture:true}).catch(()=>{});
    await this.ultraCall(id,'go',true);
  }
  // A feed taken away waits as a spare while there is room, so + brings it
  // back at once, on the video it was showing.
  async ultraRetire(id) {
    const grid=this.ultraFeeds, feed=grid.feed.get(id);
    grid.placed.delete(id);
    if(!feed || grid.spares.length>=ULTRA_SPARES) {grid.feed.delete(id);return this.closePage(id);}
    feed.spare=true;
    try {
      const session=await this.session(this.feedPage(id));
      await session.send('Runtime.evaluate',{expression:HOLD,userGesture:true});
      feed.hold=(await session.send('Page.addScriptToEvaluateOnNewDocument',{source:HOLD})).identifier || null;
      const {windowId}=await session.send('Browser.getWindowForTarget',{targetId:id});
      await session.send('Browser.setWindowBounds',{windowId,bounds:ULTRA_AWAY});
      grid.spares.unshift(id);
    } catch {grid.feed.delete(id);await this.closePage(id);}
  }
  // Keep three spares loaded, one new page at a time.
  ultraSpareSoon(ms) {
    const grid=this.ultraFeeds;
    if(!grid) return;
    clearTimeout(grid.sparing);
    grid.sparing=setTimeout(()=>this.ultraSerial(async()=>{
      if(this.ultraFeeds!==grid || !grid.ids.length) return;
      const want=Math.max(0,Math.min(ULTRA_SPARES,ULTRA_WINDOWS-grid.ids.length));
      while(grid.spares.length>want) {const id=grid.spares.pop();grid.feed.delete(id);await this.closePage(id);}
      if(grid.spares.length>=want) return;
      const home=(await this.pages()).find(p=>p.id===this.homeId);
      if(!home) return;
      const id=await this.ultraOpen(await this.session(home),grid.url,true);
      if(this.ultraFeeds!==grid) return this.closePage(id);
      grid.spares.push(id);
      this.ultraSpareSoon(1000);
    }).catch(()=>{}),ms);
  }
  // tvos/ultra.js in one feed, in its own script world, sent as a press so
  // the page may play sound. A page that loaded anew has lost its world, and
  // the next reading makes another.
  async ultraCall(id,verb,always=false) {
    const grid=this.ultraFeeds, feed=grid?.feed.get(id);
    if(!feed || (feed.reading && !always)) return;
    feed.reading=true;
    try {
      const session=await this.session(this.feedPage(id));
      if(!feed.world) {
        const tree=await session.send('Page.getFrameTree');
        feed.world=(await session.send('Page.createIsolatedWorld',{frameId:tree.frameTree.frame.id,worldName:'jarvis-ultra'})).executionContextId;
      }
      const read=await session.send('Runtime.evaluate',{expression:`(\n${ultraScript()}\n)(${JSON.stringify(verb)},${this.ultraQuiet?'true':'false'})`,
        contextId:feed.world,returnByValue:true,userGesture:true});
      if(read.exceptionDetails) {feed.world=null;return;}
      await this.ultraRead(id,feed,read.result?.value);
    } catch {feed.world=null;} finally {feed.reading=false;}
  }
  async ultraRead(id,feed,d) {
    const grid=this.ultraFeeds;
    if(!d || typeof d!=='object' || !grid?.feed.has(id)) return;
    let moved=false;
    if(Boolean(d.open)!==feed.open) {feed.open=Boolean(d.open);moved=true;}
    const r=d.rect;
    if(Array.isArray(r) && r.length===4) {
      const same=(a,b)=>a && b && a.every((v,i)=>Math.abs(v-b[i])<3);
      const inPage=r[2]>100 && r[3]>100 && r[0]>=-1 && r[1]>=-1 && r[0]+r[2]<=ULTRA_PAGE.w+1 && r[1]+r[3]<=ULTRA_PAGE.h+1;
      if(inPage && same(feed.lastRead,r) && !same(feed.crop,r)) {feed.crop=r;moved=true;}
      feed.lastRead=r;
    }
    feed.at=typeof d.t==='number' ? d.t : null;feed.playing=Boolean(d.playing);
    feed.dropped=d.dropped || 0;feed.frames=d.frames || 0;
    this.ultraFollow(id,feed,typeof d.id==='string' ? d.id : '');
    if(moved && !feed.spare && feed.tile) await this.ultraFit(await this.session(this.feedPage(id)),feed,...feed.tile);
  }
  // No two feeds on the same video: a feed on a video that another feed
  // showed first moves on. Not straight after a press of "previous" on it
  // (that video is wanted), and six times at most in a row.
  ultraFollow(id,feed,video) {
    if(!video) return;
    const owner=this.ultraFeeds.owner;
    if(video!==feed.video) {feed.video=video;if(!owner.has(video) || owner.get(video)===id) feed.skips=0;}
    const first=owner.get(video);
    if(first===undefined || first===id) {owner.set(video,id);return;}
    const now=Date.now();
    if(now-feed.backAt<4000 || feed.skips>=6 || now-feed.skippedAt<1200) return;
    feed.skips++;feed.skippedAt=now;
    this.ultraKey(id,'next').catch(()=>{});
  }
  async ultraKey(id,way) {
    const [key,code,windowsVirtualKeyCode]=keys[way==='prev'?'up':'down'];
    const params={key,code,windowsVirtualKeyCode,...(process.platform==='win32'?{nativeVirtualKeyCode:windowsVirtualKeyCode}:{})};
    const session=await this.session(this.feedPage(id));
    await session.send('Input.dispatchKeyEvent',{type:'rawKeyDown',...params});
    await session.send('Input.dispatchKeyEvent',{type:'keyUp',...params});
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
  // The page stays ULTRA_PAGE; only the shrink changes, so no page lays out
  // again. A small window would otherwise get the phone page, which asks for
  // the app. With the video's box known, the window shows that box alone,
  // filled edge to edge; with a sheet over the page, the whole page.
  async ultraFit(session,feed,pw,ph) {
    const s=Math.min(pw/ULTRA_PAGE.w,ph/ULTRA_PAGE.h), c=!feed.open && feed.crop;
    let viewport;
    if(c) {
      const k=Math.max(pw/c[2],ph/c[3]),w=pw/k,h=ph/k;
      viewport={x:c[0]+(c[2]-w)/2,y:c[1]+(c[3]-h)/2,width:w,height:h,scale:k/s};
    }
    const fit=JSON.stringify([s,viewport || null]);
    if(feed.fit===fit) return;
    feed.fit=fit;
    await session.send('Emulation.setDeviceMetricsOverride',{width:ULTRA_PAGE.w,height:ULTRA_PAGE.h,deviceScaleFactor:0,mobile:false,scale:s,...(viewport?{viewport}:{})});
  }
  async ultraPlace(homeSession) {
    const {ids,placed,feed}=this.ultraFeeds;
    // With the taskbar hidden the feeds fill the whole screen, which is the
    // TV's full-screen window.
    const read=await homeSession.send('Runtime.evaluate',{expression:this.taskbarHidden
      ? '({x:screenX,y:screenY,w:screen.width,h:screen.height})'
      : '({x:screen.availLeft||0,y:screen.availTop||0,w:screen.availWidth,h:screen.availHeight})',returnByValue:true});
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
    // Bottom row first, so each row above is drawn over the window bar of
    // the row below it. The top row's bar sits above the screen. A window
    // that stays put is only raised, never resized.
    for(const tile of [...tiles].sort((a,b)=>b.row-a.row)) {
      const session=await this.session(this.feedPage(tile.id)), f=feed.get(tile.id);
      const spot=[tile.left,tile.top,pw,ph].join();
      if(placed.get(tile.id)!==spot) {
        const {windowId}=await session.send('Browser.getWindowForTarget',{targetId:tile.id});
        if(!placed.has(tile.id)) await session.send('Browser.setWindowBounds',{windowId,bounds:{windowState:'normal'}});
        const {side,bar}=f?.edge || {side:0,bar:0};
        const want={left:tile.left-side,top:tile.top-bar,width:pw+2*side,height:ph+bar+side};
        await session.send('Browser.setWindowBounds',{windowId,bounds:want});
        placed.set(tile.id,spot);
        // A window kept on the screen against the ask shows its bar. Said
        // once in the P3's log, and in the report.
        const got=(await session.send('Browser.getWindowBounds',{windowId}).catch(()=>({}))).bounds;
        if(got && Math.abs(got.top-want.top)>2 && !this.ultraKept) {this.ultraKept=true;console.log('ultra: a window bar stays on the screen: asked top '+want.top+', got '+got.top);}
      }
      if(f) {f.tile=[pw,ph];await this.ultraFit(session,f,pw,ph);}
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
    const grid=this.ultraFeeds, ids=grid?.ids || [];
    if(!ids.length) throw new Error('Ultra scroll is not on.');
    const targets=feed==='all'?ids:ids.slice(feed-1,feed);
    if(!targets.length) throw new Error('There is no feed '+feed+'.');
    await Promise.all(targets.map(async id=>{
      const f=grid.feed.get(id);
      if(f) {f.skips=0;if(way==='prev') f.backAt=Date.now();}
      await this.ultraKey(id,way);
      await this.ultraWake(id).catch(()=>{});
    }));
    return {message:'Control sent'};
  }
  // Like, comments, save, pause or back on one feed or all, with the first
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
  // What each feed shows, as last read: for a test, and for the record.
  ultraReport() {
    const grid=this.ultraFeeds;
    if(!grid) return null;
    const row=id=>{const f=grid.feed.get(id) || {};return {video:f.video || '',crop:f.crop || null,open:Boolean(f.open),t:f.at ?? null,playing:Boolean(f.playing),dropped:f.dropped || 0,frames:f.frames || 0,skips:f.skips || 0,shown:!f.spare && Boolean(f.crop || f.open)};};
    return {feeds:grid.ids.map(row),spares:grid.spares.map(row),edge:this.ultraEdge || null,barKept:Boolean(this.ultraKept)};
  }
  async close() {for(const session of this.sessions.values()) session.close();this.sessions.clear();this.process?.kill();}
}
