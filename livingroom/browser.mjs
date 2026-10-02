import { spawn, execFile } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
export const keys = {
  up:['ArrowUp','ArrowUp',38], down:['ArrowDown','ArrowDown',40],
  left:['ArrowLeft','ArrowLeft',37], right:['ArrowRight','ArrowRight',39],
  enter:['Enter','Enter',13], escape:['Escape','Escape',27],
  tab:['Tab','Tab',9], backspace:['Backspace','Backspace',8],
  space:[' ','Space',32], play_pause:['MediaPlayPause','MediaPlayPause',179],
  fullscreen:['F11','F11',122],
};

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
  constructor({home,profile,port=9225,headless=false,binary,volumeScript}) {
    Object.assign(this,{home,profile,port,headless,volumeScript});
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
  async start() {
    let existing;
    try { existing = await this.pages(); } catch {}
    if (existing && !existing.some(page => page.url === this.home))
      throw new Error('Debugging port is in use by another browser. Close that browser or choose a different CDP port.');
    if (!existing) {
      if (!this.binary || !existsSync(this.binary)) throw new Error('Edge or Chrome was not found.');
      mkdirSync(this.profile,{recursive:true});
      const args = ['--remote-debugging-address=127.0.0.1','--remote-debugging-port='+this.port,
        '--user-data-dir='+resolve(this.profile),'--no-first-run','--disable-session-crashed-bubble',
        '--new-window',...(this.headless ? ['--headless=new','--window-size=1280,800'] : ['--start-fullscreen']),this.home];
      this.process = spawn(this.binary,args,{stdio:'ignore'});
      let spawnError; this.process.once('error',e => {spawnError=e;});
      for (let i=0;i<40;i++) {
        if (spawnError) throw spawnError;
        try {existing = await this.pages(); if (existing.some(page=>page.url === this.home)) break;} catch {}
        await sleep(250);
      }
    }
    const home = existing?.find(page=>page.url === this.home);
    if (!home) throw new Error('Browser did not start. Run Start Jarvis from the signed-in Windows desktop.');
    this.homeId = home.id; this.activeId = home.id;
    if(this.process)await (await this.session(home)).send('Page.bringToFront');
    else {
      // Reattaching after an app update must preserve the programme on screen.
      this.lastFocus=0;
      const {page}=await this.active();
      if(page.id!==home.id)this.mediaId=page.id;
    }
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
    const pages = await this.pages();
    if (!pages.some(p=>p.id===this.homeId)) throw new Error('Start the Jarvis browser first.');
    let page = pages.find(p=>p.id===this.mediaId);
    if (!page) {page=await this.http('/json/new?'+encodeURIComponent(url),'PUT');this.mediaId=page.id;}
    const session = await this.session(page);
    const result = await session.send('Page.navigate',{url});
    if (result.errorText) throw new Error(result.errorText);
    await session.send('Page.bringToFront');this.activeId=page.id;this.lastFocus=0;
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
  async ambientSettings(idleMinutes) {
    const home=(await this.pages()).find(p=>p.id===this.homeId);
    if(!home)throw new Error('Start the Jarvis browser first.');
    const session=await this.session(home);
    await session.send('Runtime.evaluate',{expression:`window.jarvisStage?.configure(${idleMinutes})`});
    return {message:idleMinutes?`Ambient starts after ${idleMinutes} idle minutes.`:'Automatic ambient is off.'};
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
    await (await this.session(home)).send('Page.bringToFront');this.activeId=home.id;this.mediaId=null;this.lastFocus=0;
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
  async input(action) {
    if (['volume_up','volume_down','mute'].includes(action.key)) {
      if (process.platform !== 'win32' || !this.volumeScript) throw new Error('System volume is available on the Windows P3.');
      await exec('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',this.volumeScript,'-Action',action.key],{timeout:8000,windowsHide:true});
      return;
    }
    const {session}=await this.active();
    if (action.type==='move') {
      const size=await session.send('Runtime.evaluate',{expression:'({w:innerWidth,h:innerHeight})',returnByValue:true});
      const {w=1280,h=720}=size.result?.value || {};
      this.cursor.x=Math.max(0,Math.min(w-1,this.cursor.x+action.dx));
      this.cursor.y=Math.max(0,Math.min(h-1,this.cursor.y+action.dy));
      await session.send('Input.dispatchMouseEvent',{type:'mouseMoved',...this.cursor});
      await this.cursorOverlay(session);
    } else if (action.type==='click') {
      const button=action.button || 'left';
      await session.send('Input.dispatchMouseEvent',{type:'mousePressed',...this.cursor,button,buttons:button==='right'?2:1,clickCount:1});
      await session.send('Input.dispatchMouseEvent',{type:'mouseReleased',...this.cursor,button,buttons:0,clickCount:1});
    } else if (action.type==='scroll') {
      await session.send('Input.dispatchMouseEvent',{type:'mouseWheel',...this.cursor,deltaX:action.dx,deltaY:action.dy});
    } else if (action.type==='text') {
      await session.send('Input.insertText',{text:action.text});
    } else if (action.type==='key') {
      if (action.key==='play_pause') {
        const result=await session.send('Runtime.evaluate',{expression:`(async () => {
          const media=[...document.querySelectorAll('video,audio')].find(v=>v.getClientRects().length);
          if(!media) return false;
          if(media.paused) await media.play(); else media.pause();return true;
        })()`,awaitPromise:true,returnByValue:true,userGesture:true});
        if(result.exceptionDetails) throw new Error('This player did not accept play/pause. Use its on-screen control.');
        if(!result.result?.value) throw new Error('No player was found. Use Touchpad to select the player’s play/pause button.');
      } else if (action.key==='rewind' || action.key==='forward') {
        const result=await session.send('Runtime.evaluate',{expression:`(() => {
          const media=[...document.querySelectorAll('video,audio')].find(v=>v.getClientRects().length);
          if(!media) return false;
          media.currentTime=${action.key==='rewind'?'Math.max(0,media.currentTime-10)':'Math.min(media.duration || 1e9,media.currentTime+10)'};return true;
        })()`,returnByValue:true,userGesture:true});
        if(!result.result?.value) throw new Error('No player was found. Use Touchpad to reach the player’s own controls.');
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
  async close() {for(const session of this.sessions.values()) session.close();this.sessions.clear();this.process?.kill();}
}
