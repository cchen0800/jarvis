import http from 'node:http';
import { randomBytes, randomInt, timingSafeEqual } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync, existsSync, statSync, createReadStream } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { hostname, networkInterfaces } from 'node:os';
import { isIPv4, isIPv6 } from 'node:net';
import { catalog, groups, command, searchUrl } from './catalog.mjs';
import { Browser, keys } from './browser.mjs';
import { Lights, lightCommand, validateLight, validateGradient, validateTheme } from './lights.mjs';
import { Ambient } from './ambient.mjs';
import { LightSyncLauncher, MODES as LIGHTSYNC_MODES, ThemeStrip } from './lightsync.mjs';
import { findLampBle, validateLampBle } from './lampble.mjs';
import { VideoSync, validateVideoSync } from './videosync.mjs';

const ROOT=dirname(fileURLToPath(import.meta.url));
// The screensaver and its clock fonts are shared with the bedroom and live
// in tvos/. In the repo they are read from there; the P3's copy has them
// beside this file's own pages, in public/ and public/fonts/.
const shared=file => {
  const own=join(ROOT,'public',file);
  if(existsSync(own)) return own;
  const tvos=join(ROOT,'..','tvos',file);
  return existsSync(tvos)?tvos:own;
};
// The fifty screensaver themes the screensaver shows in a frame, at /themes/.
// In the repo they are design/screensavers; the P3's copy keeps them in
// public/themes/. A theme may load Google Fonts and cdnjs, and talk to nothing.
const THEME_FILE=/^\/themes\/(\d\d-[a-z0-9-]+\.html|(frame|picture|city)\.(js|css)|(themes|court|lettering)\.js)$/;
// What a theme made from a picture loads (picture.js): the backdrop, its
// blurred copy, the picture of where its sky is, and its loop of video.
const THEME_PICTURE=/^\/themes\/pictures\/(?![a-z0-9-]*-source\.)[a-z0-9-]+\.(jpg|png|mp4)$/;
const THEME_CSP="default-src 'self'; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob: https:; connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'";
const theme=file => {
  const own=join(ROOT,'public','themes',file);
  return existsSync(own)?own:join(ROOT,'..','design','screensavers',file);
};
// The five games (public/games/, design/GAMES.md). Each is a page this
// machine serves to its own TV: the phone names a game from this list and
// the address is ours. Nothing in a game talks to the network.
export const GAMES={tennis:'Tennis',golf:'Golf',brawl:'Brawl',rift:'Rift',skate:'Skate'};
const GAME_FILE=/^\/games\/[a-z]+\.(js|css)$/;
const GAME_CSP="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'";
// Smiski Island opens the way a game opens, from its own button, but it is
// not a sixth game: GAMES and the games' own lists stay five. The bedroom
// keeps the same two lists (ISLAND and OPENS in homectl/tvos.py).
export const ISLAND={island:'Island'};
const OPENS={...GAMES,...ISLAND};
// The island's page is built from theme 78, which loads three.js from cdnjs.
// It still talks to nothing.
const ISLAND_CSP=GAME_CSP.replace("script-src 'self';","script-src 'self' https://cdnjs.cloudflare.com;");
// Which game an address is: its id, "menu" for the list of games, or null.
export function gameAt(url,port) {
  let u;try {u=new URL(url);} catch {return null;}
  if(u.protocol!=='http:' || u.hostname!=='127.0.0.1' || Number(u.port)!==port) return null;
  const m=/^\/games\/?([a-z]*)$/.exec(u.pathname);
  return !m?null:!m[1]?'menu':Object.hasOwn(OPENS,m[1])?m[1]:null;
}
// The island's presses (design/village/game/HOW.md, "The message door"):
// the same rules as the bedroom's validate_island in homectl/tvos.py, so one
// phone page works against both rooms. One more kind, `state`, is the saved
// island, which lives on the Mini; the Mini sends it, and refuses it from a
// phone (server.py).
const ISLAND_LOOK={turn:[-360,360],tilt:[-90,90],zoom:[0.25,4]};
const ISLAND_DRAG=2**31-1,ISLAND_PLACE=/^[a-z0-9_-]{1,24}$/,ISLAND_STATE_MAX=32768;
const inRange=(v,lo,hi)=>typeof v==='number' && Number.isFinite(v) && v>=lo && v<=hi;
const plain=v=>Boolean(v) && typeof v==='object' && !Array.isArray(v);
export function validateIsland(action) {
  const given=['look','fly','steer','press','let_go','state'].filter(k=>Object.hasOwn(action,k));
  if(given.length!==1) throw new Error('An island press is one of look, fly, steer, press or let_go.');
  const kind=given[0],v=action[kind];
  if(kind==='look') {
    if(!plain(v)) throw new Error('A look is turn, tilt and zoom.');
    const look={};
    for(const k of Object.keys(ISLAND_LOOK)) if(Object.hasOwn(v,k)) look[k]=v[k];
    if(!Object.keys(look).length || !Object.entries(look).every(([k,x])=>inRange(x,...ISLAND_LOOK[k]))) throw new Error('A look is turn, tilt and zoom, each in its range.');
    // A drag's look is a change since that drag began: `drag` names the drag.
    if(Object.hasOwn(v,'drag')) {
      if(!Number.isInteger(v.drag) || v.drag<1 || v.drag>ISLAND_DRAG) throw new Error('A drag is a whole number.');
      look.drag=v.drag;
    }
    return {type:'island',look};
  }
  if(kind==='fly') {
    if(typeof v!=='string' || !ISLAND_PLACE.test(v)) throw new Error('Fly to a place on the island.');
    return {type:'island',fly:v};
  }
  if(kind==='steer') {
    if(!plain(v) || !inRange(v.x,-1,1) || !inRange(v.y,-1,1)) throw new Error('Steer with x and y from -1 to 1.');
    return {type:'island',steer:{x:v.x,y:v.y}};
  }
  // The button beside the stick (T031c): your Smiski does what fits the place.
  if(kind==='press') {
    if(v!==true) throw new Error('press is true.');
    return {type:'island',press:true};
  }
  if(kind==='state') {
    if(!plain(v) || JSON.stringify(v).length>ISLAND_STATE_MAX) throw new Error('The island state is one small object.');
    return {type:'island',state:v};
  }
  if(v!==true) throw new Error('let_go is true.');
  return {type:'island',let_go:true};
}
// The island's message door (the bedroom's IslandDoor in homectl/tvos.py).
// One slot each for look, steer, fly, press and let go, not a queue: a new press
// takes its slot. Each slot carries a counter `n`, so the page acts on a
// slot only when its `n` is new. The page gets at most one message each
// `gap` ms (50: 20 a second since 2026-10-10, as the bedroom's door), and the last press always goes, so the move that ends a drag is
// never lost. `send` is one way: nothing waits for the page.
export class IslandDoor {
  constructor(send,{gap=50,now=Date.now,later=(fn,ms)=>setTimeout(fn,ms)}={}) {
    Object.assign(this,{send,gap,now,later,n:0,slots:{},saved:null,waiting:false,sentAt:null});
  }
  put(press) {
    if(press.state) {this.saved=press.state;return this.soon();}
    this.n++;
    if(press.look) this.slots.look={n:this.n,...press.look};
    else if(press.fly) this.slots.fly={n:this.n,to:press.fly};
    else if(press.steer) this.slots.steer={n:this.n,who:'owner',...press.steer};
    else if(press.press) this.slots.press={n:this.n,who:'owner'};
    else this.slots.let_go={n:this.n};
    this.soon();
  }
  // The island opens fresh: no look or fly of the last time is acted on again.
  opened() {this.slots={};this.soon();}
  soon() {
    if(this.waiting) return;
    const wait=this.sentAt===null?0:this.sentAt+this.gap-this.now();
    this.waiting=true;
    if(wait>0) this.later(()=>this.flush(),wait); else this.flush();
  }
  flush() {
    this.waiting=false;this.sentAt=this.now();
    const msg={island:{...(this.saved || {}),...this.slots}};
    Promise.resolve().then(()=>this.send(msg)).catch(()=>{});
  }
}
// What makes a page a place to come back to, the same rules as the
// bedroom's (homectl/tvos.py, Recent). Since 2026-10-25 a place is a video
// or an episode with its second. A menu or a search is not where he was
// watching: Continue reopened a "fox" search from 11 Oct four times.
export const PLACE_MAX_AGE_S=12*3600;   // older than this, Continue opens the front page
export const TILE_RESUME_S=30*60;       // an app's own tile resumes a place this fresh
const PLACE_EDGE_S=10;                  // the first and last seconds are not worth a jump
const PLACE_READ_MS=600;                // the most a close waits for the video's second (a live page answers in ~70 ms)
const SEEK_WAIT_MS=45000;               // how long a resumed video may take to play again
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const RESUMES_ITSELF=new Set(['netflix','prime']);
const ANY_PAGE=new Set(['music','food']);
const SEARCH_PATH=/\/(?:search|results)(?:[/?]|$)/i;
const VIDEO_PATH=/\/(?:watch|shorts|video|videos|episode|episodes|play|player|live)(?:[/?]|$)|\/@[^/]+\/video\/|^https?:\/\/youtu\.be\//i;
export const isSearch=url=> {try {const u=new URL(url);return SEARCH_PATH.test(u.pathname) || u.searchParams.has('search_query');} catch {return false;}};
export const isVideoPage=url=>VIDEO_PATH.test(String(url || ''));
export function withSecond(url,pos) {
  const u=new URL(url);u.searchParams.delete('t');u.searchParams.delete('start');u.searchParams.set('t',`${Math.floor(pos)}s`);u.hash='';return u.toString();
}
export const cleanTitle=t=>String(t || '').trim().replace(/^\(\d+\)\s*/,'').replace(/\s*[-|·]\s*(?:YouTube|Netflix|Max|HBO Max|Prime Video|Hulu|Disney\+)\s*$/i,'').trim();
// The second worth coming back to, or null: not in the first ten seconds,
// and not in the last ten, where the video has ended.
export function second(at,length) {
  at=Number(at);length=Number(length) || 0;
  if(!Number.isFinite(at) || at<PLACE_EDGE_S || (length && length-at<=PLACE_EDGE_S)) return null;
  return Math.floor(at);
}
// Remembers the last few apps opened, newest first, with the page each one
// was left on, for the Continue row. Resume opens that page, not the app's
// front door. The page is the browser's own record (place), never a URL a
// remote sent, and it is only kept when it belongs to that app's own site.
// Since 2026-10-25 it keeps the second too (pos), so a video comes back where
// it was, not at 0:00.
export class Recent {
  constructor(file,clock=()=>Date.now()/1000) {
    this.file=file;this.clock=clock;this.rows=[];
    try {
      if(file && existsSync(file)) for(const row of JSON.parse(readFileSync(file,'utf8'))) {
        // Before 2026-10-01 the file was a bare list of ids.
        if(typeof row==='string' && catalog.some(s=>s.id===row)) this.rows.push({id:row});
        else if(row && typeof row==='object' && catalog.some(s=>s.id===row.id)) this.rows.push({id:row.id,...(row.url?{url:row.url,title:row.title || '',at:row.at,...(row.pos?{pos:row.pos}:{}),video:!!row.video}:{})});
      }
    } catch {}
    this.rows=this.rows.slice(0,6);
  }
  get ids() {return this.rows.map(r=>r.id);}
  add(id) {const row=this.rows.find(r=>r.id===id) || {id};this.rows=[row,...this.rows.filter(other=>other.id!==id)].slice(0,6);this.save();}
  // Where an app was when he left it. `video` is the page's own read
  // (tvos/media.js): true when a video was on, false when the page had
  // none, null when it did not answer. Kept: a video or episode page, any
  // page a video played on, any page of a music or food app but its front.
  // Leaving a search, a front page or a menu clears the older place.
  place(id,url,title='',{at=null,length=null,video=null}={}) {
    const service=catalog.find(s=>s.id===id);
    if(!service || appFor(url)!==id) return;
    const front=url.replace(/\/$/,'')===service.url.replace(/\/$/,'');
    const keep=!isSearch(url) && (video===true || (!front && (isVideoPage(url) || ANY_PAGE.has(service.group))));
    let row=this.rows.find(r=>r.id===id);
    if(!keep) {
      if(row?.url) {for(const k of ['url','title','at','pos','video']) delete row[k];this.save();}
      return;
    }
    if(!row) {row={id};this.rows=[row,...this.rows].slice(0,6);}
    Object.assign(row,{url:String(url).slice(0,2000),title:cleanTitle(title).slice(0,120),at:this.clock(),video:video===true || (!front && isVideoPage(url))});
    const pos=video===false ? null : second(at,length);
    if(pos===null) delete row.pos;else row.pos=pos;
    this.save();
  }
  fresh(id,maxAge=PLACE_MAX_AGE_S) {
    const row=this.rows.find(r=>r.id===id);
    return row?.url && this.clock()-Number(row.at || 0)<=maxAge ? row : null;
  }
  // The address that brings the app back where he left it, or null when no
  // place is under `maxAge` seconds old. YouTube opens at its second.
  urlFor(id,maxAge=PLACE_MAX_AGE_S) {
    const row=this.fresh(id,maxAge);
    if(!row) return null;
    return row.pos && id==='youtube' && isVideoPage(row.url) ? withSecond(row.url,row.pos) : row.url;
  }
  // [second, title] to jump to once the video plays again, for an app whose
  // address cannot carry a second. Null for YouTube and the apps that
  // resume by themselves.
  seekFor(id) {
    const row=this.fresh(id);
    return row?.pos && !(id==='youtube' && isVideoPage(row.url)) && !RESUMES_ITSELF.has(id) ? [row.pos,row.title || ''] : null;
  }
  resume() {return Object.fromEntries(this.rows.filter(r=>this.fresh(r.id)).map(r=>[r.id,{title:r.title || '',at:r.at,video:!!r.video,...(r.pos?{pos:r.pos}:{})}]));}
  save() {if(this.file) try {mkdirSync(dirname(this.file),{recursive:true});writeFileSync(this.file,JSON.stringify(this.rows));} catch {}}
}
// The arrow keys, and the tags a page's own highlight can sit on. HBO Max
// puts the keyboard on its <main> when a title page opens, which is a place,
// not a thing to press.
const ARROWS=new Set(['up','down','left','right']);
const ITEM_TAGS=new Set(['a','button','input','select','textarea','summary']);
const SKIP_LINK=/^\s*skip to\b/i;
// A second look at a page that says nothing is selected, this long after the first.
const SETTLE_MS=120;
export function appFor(url) {
  let host='';try {host=new URL(url).hostname.replace(/^www\./,'');} catch {return null;}
  return catalog.find(s=>{try {const h=new URL(s.url).hostname.replace(/^www\./,'');return host===h || host.endsWith('.'+h);} catch {return false;}})?.id || null;
}
// The app an address is the front door of: its own site first, so
// tv.youtube.com is YouTube TV though it ends in youtube.com.
function appAt(url) {
  let host='';try {host=new URL(url).hostname.replace(/^www\./,'');} catch {return null;}
  return catalog.find(s=>{try {return new URL(s.url).hostname.replace(/^www\./,'')===host;} catch {return false;}})
    || catalog.find(s=>s.id===appFor(url)) || null;
}
// Two addresses for one page: `www.` and a last slash do not count.
function samePage(a,b) {
  const key=u=>{try {const x=new URL(u);return [x.hostname.replace(/^www\./,''),x.pathname.replace(/\/+$/,''),x.search].join(' ');} catch {return String(u);}};
  return key(a)===key(b);
}
// Back by one rule on both TVs (2026-10-26; homectl/tvos.py has the same):
// the page behind, when it is the same app's; with none, the app's front
// page; from the front page, the TV's home. `to` is what the phone's Back
// key says. A page that is no app's keeps the browser's own Back (`go` is
// 'page'), and with nothing behind it there is nothing to say.
export function backPlan(state) {
  const behind=state?.behind;
  if(!state?.connected || !behind || !state.url) return null;
  const app=appAt(state.url);
  const named=(title,url)=> {
    const was=appAt(url);let name=cleanTitle(title);
    if(was && (!name || name.toLowerCase()==='home' || name.toLowerCase()===was.name.toLowerCase())) name=was.name;
    return name.slice(0,80);
  };
  if(!app) return behind.url ? {go:'page',to:named(behind.title,behind.url) || null} : null;
  if(behind.url && appAt(behind.url)?.id===app.id) return {go:'page',to:named(behind.title,behind.url)};
  if(!samePage(state.url,app.url)) return {go:'front',to:app.name,url:app.url};
  return {go:'home',to:'TV home'};
}
const SESSION_AGE=30*24*3600*1000;
export const MEDIA_VERBS=['status','toggle','pause','seek','back','forward','next','previous','skip','captions','fullscreen','exit_fullscreen','like','shuffle','comments','save','speed',
  // The videos a YouTube page shows, for the phone's own list, and a scroll
  // of the open comments (2026-10-25; homectl/tvos.py has the same).
  'list','comments_up','comments_down'];
// Which episode of a show is on (tvos/media.js, episode), each part checked,
// since a page wrote it (server.py _episode_row is the same).
const episodeRow=ep=>{
  if(!ep || typeof ep!=='object') return null;
  const number=(v,most)=>Number.isFinite(v) && v>=0 && v<=most?Math.trunc(v):null;
  const row={show:String(ep.show || '').slice(0,120),season:number(ep.season,999),number:number(ep.number,9999),name:String(ep.name || '').slice(0,120)};
  return row.number!==null || row.name ? row : null;
};
// The video or the song, the way the phone reads it in both rooms
// (homectl/tvos.py _media_row is the same shape).
const mediaRow=got=>got?{app:got.app || null,kind:got.kind==='music'?'music':'video',title:got.title || '',artist:got.artist || '',
  at:got.at || 0,length:got.length || 0,paused:Boolean(got.paused),muted:Boolean(got.muted),skip:got.skip || null,next:Boolean(got.next),
  previous:Boolean(got.previous),captions:got.captions ?? null,fullscreen:Boolean(got.fullscreen),liked:got.liked ?? null,shuffle:got.shuffle ?? null,episode:episodeRow(got.episode),
  ad:Boolean(got.ad),ad_left:Number.isFinite(got.ad_left)?got.ad_left:null,
  // The page's address, so the Mini knows which video is on (homectl/autofull.py).
  url:typeof got.url==='string'?got.url.slice(0,300):''}:null;
// The videos a YouTube page shows (tvos/media.js, list), each checked, since
// a page wrote them (homectl/tvos.py _list_row and server.py _video_row).
const short=(v,n)=>String(v ?? '').slice(0,n);
const videoRow=v=>{
  if(!v || typeof v!=='object' || !/^[\w-]{11}$/.test(String(v.id || ''))) return null;
  const list=String(v.list || ''),length=String(v.length || '');
  return {id:v.id,title:short(v.title,200),channel:short(v.channel,80),views:short(v.views,40),age:short(v.age,40),
    length:/^\d{1,3}(:\d\d){1,2}$/.test(length)?length:'',live:Boolean(v.live),short:Boolean(v.short),
    list:/^[\w-]{2,64}$/.test(list)?list:'',mix:Boolean(v.mix)};
};
const videoRows=list=>(Array.isArray(list)?list.slice(0,40):[]).map(videoRow).filter(Boolean);
const listRow=got=>got && got.ok!==false ? {page:/^[a-z]{1,12}$/.test(got.page || '')?got.page:'',signed:Boolean(got.signed),
  playing:/^[\w-]{11}$/.test(got.playing || '')?got.playing:'',
  videos:videoRows(got.videos),
  // The TV's own picks while a video is on, and whether newer ones are coming.
  home:videoRows(got.home),home_wait:Boolean(got.home_wait)} : null;
const loopback = address => ['127.0.0.1','::1','::ffff:127.0.0.1'].includes(address);
export function addresses() {
  return Object.values(networkInterfaces()).flat().filter(item=>item.family==='IPv4' && !item.internal).map(item=>item.address);
}
// Ultra scroll: one to ten short-video feeds side by side. The phone names
// the site and the address is ours. The bedroom keeps the same table in
// homectl/tvos.py.
// The buttons the ultra remote presses inside a feed (tvos/feed.js).
export const ULTRA_DO=['like','comments','save','pause'];
export const ULTRA={tiktok:{name:'TikTok',url:'https://www.tiktok.com/foryou'},reels:{name:'Reels',url:'https://www.instagram.com/reels/'}};
// A link pasted on the phone, made safe to open on the TV: a public web page
// only, never one of this house's machines. The bedroom keeps the same rule
// (homectl/tvos.py checked_link).
const PRIVATE_V4=[[0,8],[10,8],[100.64,10],[127,8],[169.254,16],[172.16,12],[192.0,24],[192.168,16],[198.18,15],[224,3]];
function publicV4(host) {
  const n=host.split('.').map(Number);
  const value=((n[0]<<24)>>>0)+(n[1]<<16)+(n[2]<<8)+n[3];
  return !PRIVATE_V4.some(([base,bits])=>{
    const b=String(base).split('.').map(Number);while(b.length<4) b.push(0);
    const start=((b[0]<<24)>>>0)+(b[1]<<16)+(b[2]<<8)+b[3];
    const mask=bits===0?0:(0xffffffff<<(32-bits))>>>0;
    return ((value & mask)>>>0)===((start & mask)>>>0);
  });
}
export function checkedLink(text) {
  if(typeof text!=='string' || !text.trim() || text.length>2000) throw new Error('Paste a web link.');
  let raw=text.trim();
  if(!/^[a-z][a-z0-9+.-]*:\/\//i.test(raw)) {
    if(/^[a-z][a-z0-9+.-]*:/i.test(raw) && !/^[^/:]+:\d/.test(raw)) throw new Error('Only web links open on the TV.');
    raw='https://'+raw;
  }
  let u;try {u=new URL(raw);} catch {throw new Error('That link has no web address in it.');}
  if(!['http:','https:'].includes(u.protocol)) throw new Error('Only web links open on the TV.');
  if(u.username || u.password) throw new Error('A link with a password in it stays off the TV.');
  const host=u.hostname.toLowerCase().replace(/\.$/,'');
  if(!host) throw new Error('That link has no web address in it.');
  if(host.startsWith('[') || isIPv6(host)) throw new Error('That link points inside the house.');
  if(isIPv4(host)) {if(!publicV4(host)) throw new Error('That link points inside the house.');}
  else if(!host.includes('.') || host==='localhost' || /^(0x[0-9a-f]*|\d+)$/i.test(host.split('.').pop())
    || /\.(local|localhost|lan|home|internal|arpa)$/.test(host)) throw new Error('That link points inside the house.');
  return u.href;
}
// The intercom and the effects (tvos/fx.js). The Mini checks what the phone
// asked for (homectl/fx.py) and sends it here; this checks it again, since
// this machine answers for its own TV. A closed list, the same as the Mini's.
export const FX_VOICES=['normal','chipmunk','giant','robot','echo'];
export const FX_BURSTS=['confetti','fireworks','hearts','balloons'];
export const FX_SOUNDS=['airhorn','rimshot','trombone','applause','crickets'];
export const FX_MAX_BODY=2*1024*1024;      // up to 30 seconds of voice, as text
// What the TV page says of a theme that stopped drawing (tvos/standby.js,
// the watchdog), in its own words only: the bedroom keeps the same row
// (server.py _theme_fault).
const THEME_FAULT_WHY=['silent','lost','error','frozen','blank','picture'];
export function validateThemeFault(fault) {
  if(!fault || typeof fault!=='object' || Array.isArray(fault)) throw new Error('Invalid theme fault.');
  const {theme,why,did}=fault;
  if(typeof theme!=='string' || !/^\d\d-[a-z0-9-]{1,57}$/.test(theme) || !THEME_FAULT_WHY.includes(why) || !['reload','fallback'].includes(did))
    throw new Error('Invalid theme fault.');
  const beat=fault.beat && typeof fault.beat==='object'?fault.beat:{};
  const number=v=>typeof v==='number' && Number.isFinite(v)?Math.max(0,Math.min(1e6,Math.round(v))):null;
  return {at:new Date().toISOString(),room:'living',theme,why,did,faults:number(fault.faults),under:Boolean(fault.under),
    frames:number(beat.frames),lost:number(beat.lost),losses:number(beat.losses),blank:typeof beat.blank==='boolean'?beat.blank:null,
    pic:number(beat.pic),error:typeof beat.error==='string'?beat.error.replace(/[\x00-\x1f\x7f]/g,' ').slice(0,200):''};
}

export function validateFx(fx) {
  if(!fx || typeof fx!=='object' || Array.isArray(fx)) throw new Error('Invalid effect.');
  const id=typeof fx.id==='string' && /^[a-f0-9]{1,32}$/.test(fx.id)?fx.id:randomBytes(6).toString('hex');
  if(fx.kind==='intercom') {
    const b64=fx.clip?.b64,seconds=fx.seconds;
    if(!FX_VOICES.includes(fx.voice)) throw new Error('Invalid voice.');
    if(typeof b64!=='string' || b64.length<64 || b64.length>1400000 || !/^[A-Za-z0-9+/]+={0,2}$/.test(b64)) throw new Error('Invalid clip.');
    if(typeof seconds!=='number' || !Number.isFinite(seconds) || seconds<=0 || seconds>31) throw new Error('Invalid clip.');
    const peaks=Array.isArray(fx.peaks)?fx.peaks.slice(0,64).map(v=>Math.max(0,Math.min(1,Number(v) || 0))):[];
    return {id,kind:'intercom',voice:fx.voice,seconds,peaks,clip:{b64}};
  }
  if(fx.kind==='message') {
    if(typeof fx.text!=='string' || !fx.text.trim() || fx.text.length>120) throw new Error('Invalid message.');
    return {id,kind:'message',text:fx.text.trim()};
  }
  if(fx.kind==='echo') {
    const word=typeof fx.word==='string'?fx.word.trim():'',emoji=typeof fx.emoji==='string'?fx.emoji.trim():'';
    if((!word && !emoji) || word.length>24 || emoji.length>32) throw new Error('Invalid echo.');
    const whole=(v,lo,hi,d)=>Number.isFinite(v)?Math.max(lo,Math.min(hi,Math.round(v))):d;
    return {id,kind:'echo',word,emoji,count:whole(fx.count,8,80,40),takes:whole(fx.takes,0,8,word?8:0),
      hold:Number.isFinite(fx.hold)?Math.max(2,Math.min(30,fx.hold)):7,speak:fx.speak===true};
  }
  if(fx.kind==='burst' && FX_BURSTS.includes(fx.name)) return {id,kind:'burst',name:fx.name};
  if(fx.kind==='sound' && FX_SOUNDS.includes(fx.name)) return {id,kind:'sound',name:fx.name};
  if(fx.kind==='volume' && Number.isFinite(fx.level)) return {id,kind:'volume',level:Math.max(0,Math.min(100,Math.round(fx.level))),muted:fx.muted===true,quiet:true};
  // Jarvis's answer to the phone's Ask button (homectl/fx.py answer()).
  if(fx.kind==='answer') {
    const flat=v=>typeof v==='string'?v.replace(/\s+/g,' ').trim():'';
    const heard=flat(fx.heard),text=flat(fx.text);
    if(!text || text.length>600 || heard.length>160) throw new Error('Invalid answer.');
    return {id,kind:'answer',heard,text,quiet:true};
  }
  throw new Error('Unsupported effect.');
}
const linkName=url=>{const id=appFor(url);return id?catalog.find(s=>s.id===id).name:new URL(url).hostname.replace(/^www\./,'');};
// What the screensaver can show by name: its scenes, one Smiski clip held
// up, or one of the fifty themes by its id. "auto" and Now playing are for
// tonight, not for keeping.
const SAVER_SCENES=['smiski','smiski-day','smiski-night','smiski-dark','landscape','futuristic','generative','aurora','sky'];
const saverScene=(scene,tonight) => typeof scene==='string' && (SAVER_SCENES.includes(scene) || /^\d\d-[a-z0-9-]{1,56}$/.test(scene) || (tonight && ['auto','music'].includes(scene)));
const saverWallpaper=({scene,wallpaper}) => typeof wallpaper==='string' && /^[a-f0-9]{16}$/.test(wallpaper) && ['landscape','futuristic'].includes(scene);
export function validateAction(action) {
  if (!action || typeof action !== 'object' || Array.isArray(action)) throw new Error('Invalid action.');
  if (['move','scroll'].includes(action.type)) {
    for (const key of ['dx','dy']) if (!Number.isFinite(action[key]) || Math.abs(action[key])>2000) throw new Error('Invalid movement.');
    return {type:action.type,dx:action.dx,dy:action.dy};
  }
  if (action.type==='click' && ['left','right'].includes(action.button || 'left')) {
    const out={type:'click',button:action.button || 'left'};
    // A tap on the phone's picture of the TV: where, as a share of the screen.
    if('x' in action || 'y' in action) {
      for(const k of ['x','y']) if(typeof action[k]!=='number' || !Number.isFinite(action[k]) || action[k]<0 || action[k]>1) throw new Error('Tap inside the picture of the TV.');
      Object.assign(out,{x:action.x,y:action.y});
    }
    return out;
  }
  if (action.type==='open') return {type:'open',url:checkedLink(action.url)};
  if (action.type==='text' && typeof action.text==='string' && action.text.length<=2000) return {type:'text',text:action.text};
  if (action.type==='key' && (Object.hasOwn(keys,action.key) || ['back','rewind','forward','fullscreen','volume_up','volume_down','mute'].includes(action.key))) return {type:'key',key:action.key};
  if (action.type==='home') return {type:action.type};
  // The phone's volume slider: the volume as a number.
  if (action.type==='volume') {
    if(typeof action.level!=='number' || !Number.isFinite(action.level) || action.level<0 || action.level>100) throw new Error('Invalid volume.');
    return {type:'volume',level:Math.round(action.level)};
  }
  if (action.type==='theme') {
    if(action.step!==1 && action.step!==-1) throw new Error('Invalid theme step.');
    return {type:'theme',step:action.step};
  }
  // The phone's video card, the same verbs as the bedroom's (homectl/tvos.py).
  if (action.type==='media') {
    if(!MEDIA_VERBS.includes(action.verb)) throw new Error('Unsupported video control.');
    if(action.verb!=='seek') return {type:'media',verb:action.verb};
    if(typeof action.to!=='number' || !Number.isFinite(action.to) || action.to<0 || action.to>86400) throw new Error('Invalid time.');
    return {type:'media',verb:'seek',to:action.to};
  }
  if (action.type==='lightsync') {
    if(action.mode!==undefined && !LIGHTSYNC_MODES.includes(action.mode)) throw new Error('Invalid light sync effect.');
    return {type:'lightsync',...(action.mode?{mode:action.mode}:{})};
  }
  if (action.type==='standby') {
    if(action.scene!==undefined && !saverScene(action.scene,true)) throw new Error('Invalid ambient scene.');
    if(action.wallpaper!==undefined && !saverWallpaper(action)) throw new Error('Invalid wallpaper.');
    return {type:action.type,...(action.scene?{scene:action.scene}:{}),...(action.wallpaper?{wallpaper:action.wallpaper}:{})};
  }
  // Things set once on the phone's Settings page: how long the TV waits
  // before its screensaver starts, and which screensaver that is.
  if (action.type==='ambient_settings') {
    if(action.saver!==undefined) {
      if(!saverScene(action.saver,false)) throw new Error('Invalid screensaver.');
      if(action.wallpaper!==undefined && !saverWallpaper({scene:action.saver,wallpaper:action.wallpaper})) throw new Error('Invalid wallpaper.');
      return {type:action.type,saver:action.saver,...(action.wallpaper?{wallpaper:action.wallpaper}:{})};
    }
    if(![0,2,5,10,15].includes(action.idleMinutes)) throw new Error('Invalid ambient delay.');
    return {type:action.type,idleMinutes:action.idleMinutes};
  }
  if (action.type==='ultra') {
    const count=action.count ?? 1;
    if (!Object.hasOwn(ULTRA,action.service)) throw new Error('Ultra scroll takes TikTok or Reels.');
    if (!Number.isInteger(count) || count<1 || count>10) throw new Error('Ultra scroll shows 1 to 10 feeds.');
    return {type:'ultra',service:action.service,count};
  }
  if (action.type==='ultra_next') {
    const way=action.way ?? 'next',feed=action.feed ?? 'all';
    if (!['next','prev'].includes(way)) throw new Error('Ultra scroll goes to the next or the previous video.');
    if (feed!=='all' && !(Number.isInteger(feed) && feed>=1 && feed<=10)) throw new Error('Pick a feed from 1 to 10, or all of them.');
    return {type:'ultra_next',way,feed};
  }
  if (action.type==='ultra_do') {
    const feed=action.feed ?? 'all';
    if (!ULTRA_DO.includes(action.do)) throw new Error('Ultra scroll takes like, comments, save or pause.');
    if (feed!=='all' && !(Number.isInteger(feed) && feed>=1 && feed<=10)) throw new Error('Pick a feed from 1 to 10, or all of them.');
    return {type:'ultra_do',do:action.do,feed};
  }
  if (action.type==='island') return validateIsland(action);
  if (action.type==='game') {
    if(action.id!==undefined && !Object.hasOwn(OPENS,action.id)) throw new Error('Unknown game.');
    return {type:'game',...(action.id?{id:action.id}:{})};
  }
  if (action.type==='launch') {
    const service=catalog.find(s=>s.id===action.service); if (!service) throw new Error('Unknown streaming service.');
    if (action.query!==undefined) {
      if (typeof action.query!=='string' || !action.query.trim() || action.query.length>500) throw new Error('Enter a short search.');
      if (!service.search) throw new Error(service.name+' has no search page.');
      return {type:'launch',service:service.id,query:action.query.trim()};
    }
    // Resume is a flag, never a URL: the page comes from the browser's own record.
    // Fresh is a long press on a tile: the app's front page, never the place.
    return {type:'launch',service:service.id,...(action.resume===true ? {resume:true} : action.fresh===true ? {fresh:true} : {})};
  }
  throw new Error('Unsupported control.');
}

export class Pairing {
  constructor({file,clock=Date.now}={}) {
    this.clock=clock;this.file=file;this.sessions=new Map();this.attempts=new Map();this.rotate();
    if (file && existsSync(file)) {
      try {for(const [token,expires] of JSON.parse(readFileSync(file,'utf8'))) if (/^[a-f0-9]{64}$/.test(token) && expires>clock()) this.sessions.set(token,expires);} catch {}
    }
  }
  rotate() {this.pin=String(randomInt(0,1000000)).padStart(6,'0');this.pinExpires=this.clock()+10*60*1000;}
  display() {if(this.clock()>=this.pinExpires) this.rotate();return this.pin;}
  issue() {
    for(const [token,expires] of this.sessions) if(expires<=this.clock()) this.sessions.delete(token);
    if(this.sessions.size>=64) this.sessions.delete(this.sessions.keys().next().value);
    const token=randomBytes(32).toString('hex');this.sessions.set(token,this.clock()+SESSION_AGE);this.save();return token;
  }
  save() {if(this.file) {mkdirSync(dirname(this.file),{recursive:true});writeFileSync(this.file,JSON.stringify([...this.sessions]),{mode:0o600});}}
  verify(token) {return Boolean(token && this.sessions.get(token)>this.clock());}
  pair(pin,address) {
    let attempt=this.attempts.get(address);
    if(!attempt || this.clock()-attempt.start>10*60*1000) attempt={start:this.clock(),count:0};
    if(this.attempts.size>1024) this.attempts.clear();
    this.attempts.set(address,attempt);if(attempt.count>=8) throw Object.assign(new Error('Too many attempts. Wait ten minutes.'),{status:429});
    attempt.count++;
    const value=String(pin || '');
    if(this.clock()>=this.pinExpires || !/^\d{6}$/.test(value) || !timingSafeEqual(Buffer.from(value),Buffer.from(this.pin)))
      throw Object.assign(new Error('That code is wrong or expired. Use the code shown on the TV.'),{status:401});
    this.attempts.delete(address);return this.issue();
  }
}

export function createApp({browser,lights=new Lights(),ambient=new Ambient({bridge:lights}),pairing=new Pairing(),port=18140,hosts,gateway,recent=new Recent(),lightsync=null,lampble=null,themeStrip=new ThemeStrip({lights,launcher:lightsync}),videoSync}={}) {
  if(!browser) throw new Error('Browser adapter required.');
  // Video sync: the strip copies the video that plays (videosync.mjs). It
  // needs the light sync helper to stream, and a browser that can read a tab.
  if(videoSync===undefined) videoSync=lightsync && browser.videoRead?new VideoSync({browser,launcher:lightsync}):null;
  // The names this PC answers to. Its own addresses are read again when an
  // unknown one comes (at most once a second): they change when its cable
  // comes and goes (Wi-Fi 192.168.1.51, the cable .148), and on 2026-10-15
  // at 22:03 a server started on the Wi-Fi said "Unknown host." to the
  // Mini at the cable's address, so no press from the phone reached the TV.
  const allowedHosts=new Set(hosts || ['localhost','127.0.0.1','[::1]',hostname().toLowerCase(),...addresses()]);
  let ownHosts=new Set(),ownAt=0;
  const knownHost=name=> {
    if(allowedHosts.has(name)) return true;
    if(hosts) return false;
    if(Date.now()-ownAt>1000) {ownHosts=new Set(addresses());ownAt=Date.now();}
    return ownHosts.has(name);
  };
  let tail=Promise.resolve(),queued=0;
  function enqueue(work) {
    if(queued>=32) throw Object.assign(new Error('Too many controls waiting. Please try again.'),{status:429});
    queued++;
    const next=tail.then(work);tail=next.catch(()=>{}).finally(()=>{queued--;});return next;
  }
  // The island's door: its presses skip the queue of the browser's work, so
  // a drag never waits behind a page that is loading (as the volume does).
  const island=new IslandDoor(msg=>browser.island?.(msg));
  let islandSeen={at:0,up:false};
  async function islandUp() {
    if(Date.now()-islandSeen.at>1500) islandSeen={at:Date.now(),up:await gameNow()==='island'};
    return islandSeen.up;
  }
  async function islandPress(actions) {
    if(!browser.island) throw new Error('This P3 has no island yet.');
    if(actions.some(a=>!a.state) && !await islandUp()) throw Object.assign(new Error('Open the island first.'),{status:409});
    for(const a of actions) island.put(a);
    return {message:'Control sent'};
  }
  async function run(action) {
    if(action.type==='island') return islandPress([action]);
    if(action.type==='ambient_settings')return action.saver?browser.keepSaver(action.saver,action.wallpaper):browser.ambientSettings(action.idleMinutes);
    // The screensaver, the theme arrows and Light sync close the app too, so
    // each saves its place first (they saved nothing before 2026-10-25).
    if(action.type==='standby') {ambient.stale?.();await leaving('screensaver');return browser.standby(action.scene,action.wallpaper);}
    // Light sync (lightsync.mjs): the page opens like an app, so Home ends it.
    if(action.type==='lightsync') {
      if(!lightsync) throw new Error('Light sync is not set up on this P3.');
      await lightsync.ensure();
      await leaving('light sync');
      return {...await browser.navigate(lightsync.url(action.mode)),message:'Light sync on the TV'};
    }
    // A theme step goes to the screensaver itself; waking would end it.
    if(action.type==='theme') {await leaving('theme');return browser.themeStep(action.step);}
    // The volume is Windows' own: it needs no page and wakes nothing.
    if(action.type==='volume') {
      const got=await browser.volumeSet?.(action.level);
      if(!got) throw Object.assign(new Error('This TV takes the volume one step at a time.'),{status:409});
      return {message:'Volume '+got.level,volume:got};
    }
    // Reading the video never wakes the screen.
    if(action.type==='media' && action.verb==='status') {
      // Whether comments are open rides beside the card: a feed has no
      // card, and its comments still open and close.
      const got=await browser.media?.('status',{all:true});
      return {media:mediaRow(got && got.found!==false ? got : null),comments:Boolean(got && got.comments)};
    }
    if(action.type==='media' && action.verb==='list') {
      let got=null;
      try {got=await browser.media?.('list');} catch(error) {if(error.status!==409) throw error;}
      return {list:listRow(got)};
    }
    // Pause, and never play: the Mini sends it when the TV itself goes off,
    // so the film does not play on into a dark TV. It never wakes the
    // screen, and a page with nothing playing is already what was asked for.
    if(action.type==='media' && action.verb==='pause') {
      let got=null;
      try {got=await browser.media?.('pause',{seconds:10});} catch(error) {if(error.status!==409) throw error;}
      return {message:got ? got.say || 'Paused' : 'Nothing was playing',media:mediaRow(got)};
    }
    // A press that goes somewhere new (an app, a link, Home) wakes the
    // screen and goes; any other press only wakes it.
    if(['launch','open','ultra','home','game'].includes(action.type)) {woke=null;await browser.wake?.();}
    else if(await browser.wake?.())return {woke:true,message:'Living room is awake.'};
    if(action.type==='media') {
      if(!browser.media) throw new Error('This P3 has no video controls yet.');
      if(action.verb==='skip') return skip();
      let got;
      try {got=await browser.media(action.verb,{seconds:10,...(action.verb==='seek'?{to:action.to}:{})});}
      catch(error) {
        // Next during an ad presses Skip when the ad offers it.
        if(action.verb==='next' && error.got?.ad && error.got.skippable) return skip();
        throw error;
      }
      if(!got) throw new Error('Open an app first.');
      if(action.verb==='comments_up' || action.verb==='comments_down') return {comments:true};
      return {message:got.say || 'Sent',media:mediaRow(got),...(typeof got.comments==='boolean'?{comments:got.comments}:{})};
    }
    // The pad's Full screen button: the video's own full screen, on or off.
    if(action.type==='key' && action.key==='fullscreen' && browser.fullscreenKey) {
      const got=await browser.fullscreenKey();
      return got ? {message:got.say || 'Full screen',media:mediaRow(got)} : {message:'No video on this page'};
    }
    // Home parks the app behind the home page, paused, so the same app
    // comes back as it was (browser.mjs park). One Home and Resume on
    // 22 Oct cost a 2:56 ad, about 15 Skip presses and the song.
    if(action.type==='home') {await leaving('remote');return browser.homePage({park:true});}
    // A game, or the list of games with no id. It opens like an app, so
    // Home ends it.
    if(action.type==='game') {
      await leaving();
      const got=await browser.navigate(gamesUrl()+(action.id || ''));
      if(Object.hasOwn(ISLAND,action.id)) {islandSeen={at:Date.now(),up:true};island.opened();}
      else islandSeen={at:0,up:false};
      return {...got,message:action.id?OPENS[action.id]:'Games'};
    }
    // Back in a game is the game's own Back (its pause, or its way out to
    // the list). The browser's Back would leave for the page before it.
    if(action.type==='key' && action.key==='back' && await gameNow()) {
      await browser.input({type:'key',key:'escape'});
      return {message:'Control sent'};
    }
    // Back on an app's first page: its front page, then the TV's home
    // (backPlan). Before 2026-10-26 it pressed Escape there, or went back
    // into the app opened before this one, which shared the tab.
    if(action.type==='key' && action.key==='back' && !browser.ultraState?.()) {
      const plan=backPlan(await browser.status().catch(()=>null));
      if(plan?.go==='front') return {...await browser.navigate(plan.url),message:'Back to '+plan.to};
      if(plan?.go==='home') {await leaving('remote');return {...await browser.homePage({park:true}),message:'TV home'};}
    }
    if(action.type==='ultra') {
      if(!browser.ultra) throw new Error('This TV has no ultra scroll.');
      if(!browser.ultraState()) await leaving();
      const n=action.count,name=ULTRA[action.service].name;
      return {...await browser.ultra(ULTRA[action.service].url,n,action.service),message:`${n} ${name} feed${n===1?'':'s'}`};
    }
    if(action.type==='ultra_next') {
      if(!browser.ultraNext) throw new Error('This TV has no ultra scroll.');
      return browser.ultraNext(action.way,action.feed);
    }
    if(action.type==='ultra_do') {
      if(!browser.ultraDo) throw new Error('This TV has no feed buttons yet.');
      return browser.ultraDo(action.do,action.feed);
    }
    // Over ultra scroll, up and down move every feed. A scroll is left alone:
    // the wheel sends one every 100 ms, which would skip a video each time.
    if(browser.ultraState?.()) {
      if(action.type==='key' && ['up','down'].includes(action.key)) return browser.ultraNext(action.key==='up'?'prev':'next','all');
      // Back closes a feed's open comments, and with nothing open it leaves
      // for Home: there is no page behind the grid to go back to.
      if(action.type==='key' && action.key==='back') {
        const got=await browser.ultraDo?.('back','all').catch(()=>null);
        if(got) return got;
        await leaving();return browser.homePage();
      }
      if(action.type==='scroll') return {message:'Control sent'};
    }
    if(action.type==='open') {
      browser.grow?.(appFor(action.url)).catch(()=>{});
      await leaving();
      const result=await browser.navigate(action.url),id=appFor(action.url);
      if(id) recent.add(id);
      return {...result,message:'Opened '+linkName(action.url)};
    }
    if(action.type==='launch') {
      const service=catalog.find(item=>item.id===action.service);
      const plain=!action.query && !action.fresh;
      // The app on screen, tapped again: nothing is sent. Resume on 22 Oct
      // reloaded the song that was playing, and put an ad in front of it.
      if(plain) {
        let now=null;try {now=await browser.status();} catch {}
        if(now?.connected && now.url && now.url!==browser.home && appFor(now.url)===service.id)
          return {message:service.name+' is on',same:true};
      }
      // Its tile grows to fill the screen while the app loads behind Home.
      browser.grow?.(service.id).catch(()=>{});
      await leaving('remote');
      // The app Home parked comes back as it was, at its second, with no
      // page load and no ad. A long press (fresh) or a search loads anew.
      // Since 2026-12-18 the last three apps wait there, so any of them.
      const mine=url=>appFor(url || '')===service.id;
      if(plain && browser.unpark && mine(browser.parkedUrl?.(mine))) {
        const back=await browser.unpark(mine).catch(()=>null);
        if(back) {recent.add(service.id);return {...back,message:'Back to '+service.name};}
      }
      // A tile resumes a place under 30 minutes old; Continue, one under 12 hours.
      const place=plain ? recent.urlFor(service.id,action.resume ? PLACE_MAX_AGE_S : TILE_RESUME_S) : null;
      const url=action.query ? searchUrl(service,action.query) : place || service.url;
      const result=await browser.navigate(url,{park:true});recent.add(service.id);
      const seek=place && recent.seekFor(service.id);
      if(seek) seekWhenBack(...seek);
      return {...result,message:'Opened '+service.name+' website'};
    }
    // A click or OK can take the page's highlight away, so the next arrow may wake it again.
    if(action.type==='click' || (action.type==='key' && action.key==='enter')) woke=null;
    // OK in a feed of short videos plays or pauses the video on screen.
    if(action.type==='key' && action.key==='enter' && await okIsPlayPause()) {
      const got=await browser.media('toggle',{seconds:10});
      if(!got) throw new Error('Open an app first.');
      return {message:'Play / pause'};
    }
    await browser.input(action);
    if(action.type==='key' && ARROWS.has(action.key)) await wakeHighlight();
    return {message:'Control sent'};
  }
  // After an arrow key in an app that moves its own highlight (`arrows` in
  // apps.json, HBO Max): if the arrow selected nothing, one Tab puts the
  // highlight on the page. The same rule as the bedroom's _wake_highlight
  // in homectl/tvos.py: the arrow goes first, and a playing film gets no
  // Tab, because it would land on the player's own buttons. A page with
  // nothing selected always gets its Tab, after a second look 120 ms later
  // (the page may be between two tiles). One Tab for a page, kept by the
  // page's address, left the arrows dead on the bedroom TV on 2026-10-04:
  // HBO Max closed and opened again has the same address. That rule now
  // holds only while a thing that is no tile is selected (a title page's
  // <main>), which is where a second Tab would walk the highlight.
  const gamesUrl=()=>'http://127.0.0.1:'+server.address().port+'/games/';
  async function gameNow() {
    try {return gameAt((await browser.status()).url,server.address().port);} catch {return null;}
  }
  let woke=null;
  async function wakeHighlight() {
    if(!browser.selected) return;
    let now;try {now=await browser.selected();} catch {return;}
    if(!catalog.find(s=>s.id===appFor(now.url))?.arrows) return;
    if(!now.tag) {
      await new Promise(done=>setTimeout(done,SETTLE_MS));
      try {now=await browser.selected();} catch {return;}
    }
    if(ITEM_TAGS.has(now.tag)) {woke=null;return;}
    if(now.tag && woke===now.url) return;
    if(await browser.media?.('status').catch(()=>null)) return;
    woke=now.url;
    await browser.input({type:'key',key:'tab'});
    // HBO Max's first Tab stop is a small "Skip to Main Content" link. OK on
    // it and one more Tab land on the banner (the bedroom TV, 2026-10-03).
    let first;try {first=await browser.selected();} catch {return;}
    if(first.tag==='a' && SKIP_LINK.test(first.text || '')) {
      await browser.input({type:'key',key:'enter'});
      await browser.input({type:'key',key:'tab'});
    }
  }
  // OK in a feed of short videos (`feed` in apps.json: TikTok, Instagram
  // Reels) plays or pauses the video on screen, because the site's own OK
  // does nothing. A real Enter still goes in when the page has a link, a
  // button or a box selected. The same rule as the bedroom's
  // _ok_is_play_pause in homectl/tvos.py.
  async function okIsPlayPause() {
    if(!browser.selected || !browser.media) return false;
    let now;try {now=await browser.selected();} catch {return false;}
    return Boolean(catalog.find(s=>s.id===appFor(now.url))?.feed) && !ITEM_TAGS.has(now.tag);
  }
  // About to close or replace the app: remember the page and the second it
  // was on, so Continue can bring it back there. Read from the browser,
  // never from the phone: Chrome's own address follows autoplay, and one
  // read of the video (tvos/media.js) gives the second. `why` names who
  // closed it, in a log line when nothing could be saved.
  async function leaving(why='remote') {
    try {
      const state=await browser.status();
      if(!state.connected || !state.url || state.url===browser.home) return;
      const id=appFor(state.url);
      if(!id) return;
      const read=await Promise.race([browser.media?.('status',{all:true}).catch(()=>null),sleep(PLACE_READ_MS).then(()=>null)]);
      const video=read ? read.found!==false : null;
      const ad=Boolean(read?.ad);
      recent.place(id,state.url,(read?.found!==false && read?.title) || state.title || '',{at:ad?null:read?.at,length:ad?null:read?.length,video});
      if(!recent.fresh(id)) console.log(`leaving (${why}): ${id} kept no place, it was not a video page`);
    } catch(e) {console.log(`leaving (${why}): nothing saved: ${e.message}`);}
  }
  // Skip, as a real click on the site's own button, then a look, the same
  // as the bedroom (homectl/tvos.py Remote._skip). YouTube ignores a
  // script's click: 23 of 27 Skip presses on 22 Oct left the ad playing.
  async function skip() {
    let at;
    try {at=await browser.media('skip_at',{});}
    catch(error) {
      // An older media.js on this P3 does not know skip_at: the old press.
      if(/skip_at/.test(error.message)) {const got=await browser.media('skip',{});return {message:got.say || 'Skipped',media:mediaRow(got)};}
      throw error;
    }
    const x=Number(at?.click?.x),y=Number(at?.click?.y);
    if(!(x>=0 && x<=1 && y>=0 && y<=1)) throw Object.assign(new Error('The page did not say where its Skip button is.'),{status:409});
    await browser.input({type:'click',button:'left',x,y});
    let now=null;
    for(const end=Date.now()+2000;Date.now()<end;) {
      await sleep(300);
      now=await browser.media('status',{}).catch(()=>null);
      if(now && !now.ad) return {message:'Skipped',media:mediaRow(now)};
    }
    if(now?.ad) throw Object.assign(new Error('The ad would not skip.'),{status:409});
    return {message:'Skipped',media:mediaRow(now)};
  }
  // Jump to `pos` once the resumed video plays again, for an app whose
  // address cannot carry a second. It waits for the same title, so an ad in
  // front of the film does not take the jump. The press has answered already.
  function seekWhenBack(pos,title) {
    const end=Date.now()+SEEK_WAIT_MS;
    const look=async()=> {
      while(Date.now()<end) {
        await sleep(1000);
        let got=null;try {got=await browser.media('status',{});} catch {continue;}
        if(!got?.found) continue;
        const same=!title || cleanTitle(got.title)===title;
        if(same && Number(got.at || 0)<pos-PLACE_EDGE_S) {await browser.media('seek',{to:pos}).catch(()=>{});return;}
        if(same) return;
      }
    };
    look().catch(()=>{});
  }
  // Lighting is independent of the TV browser; a slow bulb cannot stall the touchpad.
  let lightTail=Promise.resolve(),lightQueued=0;
  function lightWork(work) {
    if(lightQueued>=4) throw Object.assign(new Error('Lights are catching up. Please try again.'),{status:429});
    lightQueued++;const next=lightTail.then(work);lightTail=next.catch(()=>{}).finally(()=>lightQueued--);return next;
  }
  const server=http.createServer(async (req,res)=> {
    const respond=(status,body,headers={}) => {
      res.writeHead(status,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store',
        'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',...headers});res.end(typeof body==='string' || Buffer.isBuffer(body)?body:JSON.stringify(body));
    };
    try {
      let origin;
      try {origin=new URL('http://'+req.headers.host);} catch {return respond(403,{error:'Unknown host.'});}
      if(!knownHost(origin.hostname.toLowerCase()) || (origin.port && Number(origin.port)!==server.address()?.port)) return respond(403,{error:'Unknown host.'});
      const path=new URL(req.url,origin).pathname;
      const cookie=(req.headers.cookie || '').split(';').map(part=>part.trim()).find(part=>part.startsWith('jarvis_remote='))?.slice(14);
      const peer=req.socket.remoteAddress?.replace(/^::ffff:/,'');
      const gatewaySent=req.headers['x-jarvis-gateway'];
      const trustedGateway=Boolean(gateway?.key && /^[a-f0-9]{64}$/.test(gateway.key) && gateway.peers?.includes(peer) && typeof gatewaySent==='string' && gatewaySent.length===gateway.key.length && timingSafeEqual(Buffer.from(gatewaySent),Buffer.from(gateway.key)));
      const authorised=pairing.verify(cookie) || trustedGateway;
      const sessionCookie=token => 'jarvis_remote='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+SESSION_AGE/1000;
      if(req.method==='GET' && THEME_FILE.test(path)) {
        const name=path.slice('/themes/'.length),file=theme(name);
        if(!existsSync(file))return respond(404,{error:'No such theme.'});
        const type=name.endsWith('.css')?'text/css':name.endsWith('.js')?'text/javascript':'text/html';
        return respond(200,readFileSync(file,'utf8'),{'Content-Type':type+'; charset=utf-8','Content-Security-Policy':THEME_CSP});
      }
      // The screensaver's Smiski clips: tvos/video/ in the repo, public/video/
      // on the P3. Chrome seeks and loops a <video> by byte ranges, so a
      // Range header gets the part it asked for. Each clip is a few MB.
      if(req.method==='GET' && THEME_PICTURE.test(path) && !path.endsWith('.mp4')) {
        const file=theme(path.slice('/themes/'.length));
        if(!existsSync(file))return respond(404,{error:'No such picture.'});
        return respond(200,readFileSync(file),{'Content-Type':path.endsWith('.png')?'image/png':'image/jpeg','Cache-Control':'max-age=300'});
      }
      if(req.method==='GET' && (/^\/video\/[a-z0-9-]+\.mp4$/.test(path) || THEME_PICTURE.test(path))) {
        const file=path.startsWith('/themes/')?theme(path.slice('/themes/'.length)):shared(path.slice(1));
        if(!existsSync(file))return respond(404,{error:'No such video.'});
        const size=statSync(file).size,head={'Content-Type':'video/mp4','Accept-Ranges':'bytes','Cache-Control':'max-age=300'};
        const m=/^bytes=(\d*)-(\d*)$/.exec(req.headers.range || '');
        if(!m || (m[1]==='' && m[2]==='')) {
          res.writeHead(200,{...head,'Content-Length':size});
          return createReadStream(file).pipe(res);
        }
        const first=m[1]===''?Math.max(0,size-Number(m[2])):Number(m[1]),last=m[1]===''||m[2]===''?size-1:Math.min(Number(m[2]),size-1);
        if(first>=size || first>last)return respond(416,'',{...head,'Content-Range':'bytes */'+size});
        res.writeHead(206,{...head,'Content-Range':`bytes ${first}-${last}/${size}`,'Content-Length':last-first+1});
        return createReadStream(file,{start:first,end:last}).pipe(res);
      }
      // frame.css asks for the clock fonts at /tvos/fonts/, the bedroom's address.
      if(req.method==='GET' && (/^\/logos\/[a-z0-9]+\.svg$/.test(path) || /^(\/tvos)?\/fonts\/[a-zA-Z0-9.-]+\.(woff2|ttf)$/.test(path))) {
        const file=shared(path.replace(/^\/tvos/,'').slice(1));
        if(!existsSync(file))return respond(404,{error:'No such asset.'});
        return respond(200,readFileSync(file),{'Content-Type':path.endsWith('.svg')?'image/svg+xml':path.endsWith('.woff2')?'font/woff2':'font/ttf'});
      }
      // The one-colour logo a theme paints in its own ink (tools/logo_marks.mjs).
      if(req.method==='GET' && /^\/logos\/marks\/[a-z0-9]+\.png$/.test(path)) {
        const file=join(ROOT,'public',path.slice(1));
        if(!existsSync(file))return respond(404,{error:'No such asset.'});
        return respond(200,readFileSync(file),{'Content-Type':'image/png','Cache-Control':'max-age=86400'});
      }
      if(req.method==='GET' && ['/','/remote','/tv','/style.css','/app.js','/standby.css','/standby.js','/skins.css','/skins.js','/skins-data.js'].includes(path)) {
        const file=path==='/tv'?'tv.html':path==='/'||path==='/remote'?'remote.html':path.slice(1);
        const type=file.endsWith('.css')?'text/css':file.endsWith('.js')?'text/javascript':'text/html';
        return respond(200,readFileSync(shared(file),'utf8'),{'Content-Type':type+'; charset=utf-8',
          'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://www.bing.com https://w.wallhaven.cc https://th.wallhaven.cc https://i.scdn.co; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"});
      }
      // The games: one page for the list and for each game, and its scripts.
      const gameHere=req.method==='GET' && gameAt('http://127.0.0.1:'+server.address().port+path,server.address().port);
      if(req.method==='GET' && (gameHere || GAME_FILE.test(path))) {
        const name=GAME_FILE.test(path)?path.slice('/games/'.length):Object.hasOwn(ISLAND,gameHere)?'island.html':'game.html',file=join(ROOT,'public','games',name);
        if(!existsSync(file)) return respond(404,{error:'No such game.'});
        const type=name.endsWith('.css')?'text/css':name.endsWith('.js')?'text/javascript':'text/html';
        return respond(200,readFileSync(file,'utf8'),{'Content-Type':type+'; charset=utf-8','Content-Security-Policy':name==='island.html'?ISLAND_CSP:GAME_CSP});
      }
      if(req.method==='GET' && path==='/api/catalog') return respond(200,{services:catalog,groups});
      if(req.method==='GET' && path==='/api/display') {
        if(!loopback(req.socket.remoteAddress)) return respond(403,{error:'Pairing codes are only shown on the P3 screen.'});
        const token=authorised?cookie:pairing.issue();
        return respond(200,{pin:pairing.display(),expires:pairing.pinExpires,urls:[...new Set([hostname().toLowerCase(),...addresses()])].map(host=>'http://'+host+':'+server.address().port+'/remote')},{'Set-Cookie':sessionCookie(token)});
      }
      if(req.method==='GET' && path==='/api/lights') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        return respond(200,await lightWork(()=>lights.snapshot()));
      }
      if(req.method==='GET' && path==='/api/ambient/photo') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        const index=Number(new URL(req.url,origin).searchParams.get('i'));
        try {return respond(200,await ambient.photo(index));}
        catch(error) {return respond(error.status || 503,{error:error.status?error.message:'Picture unavailable.'});}
      }
      if(req.method==='GET' && path==='/api/ambient') {
        if(!authorised)return respond(401,{error:'Pair your phone with the TV.'});
        return respond(200,await ambient.snapshot());
      }
      if(req.method==='GET' && path==='/api/looks') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        return respond(200,await lightWork(()=>lights.looks()));
      }
      // A still of the page on the TV, for the phone's picture: one per ask.
      if(req.method==='GET' && path==='/api/shot') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        if(!browser.shot) return respond(409,{error:'This P3 cannot take a picture of the TV yet.'});
        const jpeg=await enqueue(()=>browser.shot());
        return respond(200,jpeg,{'Content-Type':'image/jpeg'});
      }
      if(req.method==='GET' && path==='/api/status') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        const state=await enqueue(()=>browser.status());
        // What this room can do, so the shared remote shows only real controls.
        const features=['pairing','lights','looks','lamps','fullscreen','right_click','standby','search','media','themes','links',...(browser.shot?['picture']:[]),...(process.platform==='win32'?['volume']:[]),...(browser.volumeHasLevel?['volume_level']:[]),...(lightsync?['lightsync']:[]),...(videoSync?['videosync']:[]),...(lampble?['lampble']:[]),...(browser.ultra?['ultra']:[]),...(browser.selected?['arrows']:[]),...(browser.selected && browser.media?['feed']:[]),...(browser.media?['feed_buttons','feed_speed']:[]),...(existsSync(join(ROOT,'public','games','game.html'))?['games']:[]),...(browser.island && existsSync(join(ROOT,'public','games','island.html'))?['island']:[])];
        const app=state.connected && state.url && !state.url.startsWith(browser.home || '\0')?appFor(state.url):null;
        const game=state.connected && state.url?gameAt(state.url,server.address().port):null;
        const atHome=state.connected && browser.home && state.url===browser.home;
        const volume=browser.volumeKnown?.();
        // Where Back goes, for the phone's Back key to say (backPlan).
        const {behind,...seen}=state,plan=app && !game && !browser.ultraState?.() ? backPlan(state) : null;
        return respond(200,{...seen,...(atHome?{title:'Home'}:{}),room:'Living room',device:'P3',features,app,recent:recent.ids,resume:recent.resume(),ultra:browser.ultraState?.() || null,game,...(volume?{volume}:{}),...(plan?.to?{back:{to:plan.to}}:{})});
      }
      // The volume asked of Windows now, for the moment the slider opens.
      if(req.method==='GET' && path==='/api/volume') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        const got=await browser.volumeLevel?.();
        if(!got) return respond(409,{ok:false,error:'This TV takes the volume one step at a time.'});
        return respond(200,{ok:true,...got});
      }
      if(req.method==='POST') {
        // Same-origin JSON + an explicit header prevent forms, CSRF and DNS
        // rebinding from turning a paired phone into an unauthorised remote.
        if(req.headers.origin!==origin.origin || req.headers['x-jarvis-remote']!=='1' || !(req.headers['content-type'] || '').startsWith('application/json')) return respond(403,{error:'Use the Jarvis remote page.'});
        // Only a voice clip is large, and only a paired sender may send one.
        if(path==='/api/fx' && !authorised) return respond(401,{error:'Pair your phone with the TV.'});
        const most=path==='/api/fx'?FX_MAX_BODY:16384;
        let raw='';
        for await (const chunk of req) {raw+=chunk;if(Buffer.byteLength(raw)>most) return respond(413,{error:'Request too large.'});}
        let body;try {body=JSON.parse(raw);} catch {return respond(400,{error:'Invalid JSON.'});}
        if(path==='/api/pair') {
          const token=pairing.pair(body?.pin,req.socket.remoteAddress);
          return respond(200,{ok:true},{'Set-Cookie':sessionCookie(token)});
        }
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        if(path==='/api/unpair') {pairing.sessions.delete(cookie);pairing.save();return respond(200,{ok:true},{'Set-Cookie':'jarvis_remote=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'});}
        if(path==='/api/wake')return respond(200,{ok:true,woke:await enqueue(()=>browser.wake?.() || false)});
        // The Mini took the strip back from the screensaver (wallshow.py, _pc_lets_go).
        // A video the strip was copying lets go too, and its stream stops now.
        if(path==='/api/standby/strip-off') {
          if(!trustedGateway) return respond(403,{ok:false,error:'Only the Mini says that.'});
          await videoSync?.drop();
          return respond(200,themeStrip.drop());
        }
        // Video sync: the Mini says whether to read the playing video, and
        // whether its colours may go to the strip (homectl/videosync.py).
        // The answer is what the video is now: playing, none, protected.
        if(path==='/api/videosync') {
          if(!trustedGateway) return respond(403,{ok:false,error:'Only the Mini says that.'});
          if(!videoSync) return respond(409,{ok:false,error:'This P3 has no light sync helper, so the strip cannot copy a video.'});
          return respond(200,await videoSync.tell(validateVideoSync(body)));
        }
        // The TV page's screensaver: the lamps wear a theme, and the strip its
        // picture (ThemeStrip in lightsync.mjs). This PC's own page only.
        if(path==='/api/standby/state' || path==='/api/standby/strip') {
          if(!loopback(req.socket.remoteAddress)) return respond(403,{ok:false,error:'Only the TV page says what its screensaver shows.'});
          // A video the strip is copying keeps it: one sender at a time.
          if(path==='/api/standby/strip' && videoSync?.streaming()) return respond(200,{ok:true,take:true});
          return respond(200,path==='/api/standby/state'?await themeStrip.report(body):themeStrip.frame(body));
        }
        // A theme that stopped drawing on this TV (tvos/standby.js, the
        // watchdog): one line in this server's log, for the next black screen.
        if(path==='/api/standby/fault') {
          if(!loopback(req.socket.remoteAddress)) return respond(403,{ok:false,error:'Only the TV page says a theme failed.'});
          console.log('theme fault: '+JSON.stringify(validateThemeFault(body?.fault)));
          return respond(200,{ok:true});
        }
        if(path==='/api/lights/set') {
          const patch=validateLight(body);return respond(200,await lightWork(()=>lights.set(patch)));
        }
        if(path==='/api/looks/apply') return respond(200,await lightWork(()=>lights.look(body)));
        // The Lamps menu on the TV: a gradient for a lamp, and the room kept as a look.
        if(path==='/api/lights/gradient') {
          const patch=validateGradient(body);return respond(200,await lightWork(()=>lights.gradient(patch)));
        }
        if(path==='/api/looks/save') return respond(200,await lightWork(()=>lights.save()));
        // A theme is the two lamps only: put one on, or keep what they wear now.
        if(path==='/api/lamps/theme') {
          const patch=validateTheme(body);return respond(200,await lightWork(()=>lights.theme(patch)));
        }
        if(path==='/api/lamps/theme/save') {
          const patch=validateTheme(body,true);return respond(200,await lightWork(()=>lights.saveTheme(patch)));
        }
        if(path==='/api/actions') {
          if(!Array.isArray(body?.actions) || !body.actions.length || body.actions.length>32) return respond(400,{error:'Send 1–32 controls.'});
          const actions=body.actions.map(validateAction); // Validate ALL before any side effect.
          const all=async()=> {let last;for(const action of actions) {last=await run(action);if(last?.woke)break;}return last;};
          // The slider's levels need no page, so they never wait behind a press that does.
          const result=actions.every(a=>a.type==='volume')?await all():actions.every(a=>a.type==='island')?await islandPress(actions):await enqueue(all);
          return respond(200,{ok:true,...result});
        }
        // The lamp bulbs over Bluetooth (lampble.mjs). Only the Mini says what a bulb plays:
        // a paired phone does not, and this PC's own pages do not.
        if(path==='/api/lampble') {
          if(!trustedGateway) return respond(403,{ok:false,error:'Only the Mini reaches the lamp bulbs.'});
          if(!lampble) return respond(409,{ok:false,error:'This P3 has no lamp sender yet.'});
          return respond(200,lampble.tell(validateLampBle(body)));
        }
        if(path==='/api/fx') {
          const spec=validateFx(body?.fx);
          if(!browser.fx) return respond(409,{ok:false,error:'This P3 has no effects yet.'});
          const got=await enqueue(()=>browser.fx(spec));
          if(!got?.ok) return respond(409,{ok:false,error:got?.why || 'the TV page did not start it'});
          return respond(200,{ok:true,...(got.audio==='suspended'?{note:'The living room TV page could not play sound'}:{})});
        }
        if(path==='/api/fx/stop') {
          if(!browser.fxStop) return respond(409,{ok:false,error:'This P3 has no effects yet.'});
          const got=await enqueue(()=>browser.fxStop());
          if(!got?.ok) return respond(409,{ok:false,error:got?.why || 'the TV page did not stop it'});
          return respond(200,{ok:true});
        }
        if(path==='/api/command') {
          const lamp=lightCommand(body?.text);
          if(lamp)return respond(200,await lightWork(()=>lights.set(lamp)));
          const action=validateAction(command(body?.text));
          return respond(200,{ok:true,...await enqueue(()=>run(action))});
        }
      }
      return respond(404,{error:'No such route.'});
    } catch(error) {
      const status=error.status || (/Invalid|Unknown|Unsupported|Only YouTube|Enter a|Try |I can/.test(error.message)?400:503);
      if(!res.headersSent) respond(status,{ok:false,error:error.message});else res.end();
    }
  });
  server.requestTimeout=35000;server.headersTimeout=10000;
  server.on('close',()=>videoSync?.close());
  return {server,pairing,run,enqueue,videoSync};
}

// Keeps trying until the TV's browser is attached. After a power cut Chrome
// was slower than one try, and the server ran with no TV until a person
// restarted it (2026-10-03). browser.start() opens the browser one time only,
// so each later try looks for that same browser.
export async function attachTv(browser,{every=5000,log=console,wait=ms=>new Promise(done=>setTimeout(done,ms)),stopped=()=>false}={}) {
  let last;
  while(!stopped()) {
    try {await browser.start();log.log('Living-room browser connected.');return true;}
    catch(error) {
      // One line for each new reason, not one line for each try.
      if(error.message!==last) log.error(error.message+' Trying again every '+every/1000+' seconds.');
      last=error.message;
    }
    await wait(every);
  }
  return false;
}

async function main() {
  if(typeof WebSocket==='undefined') throw new Error('Node 22 or later is required.');
  const args=process.argv.slice(2);
  const option=(name,fallback) => {const i=args.indexOf(name);return i<0?fallback:args[i+1];};
  const port=Number(option('--port','18140')),cdpPort=Number(option('--cdp-port','9225'));
  for(const value of [port,cdpPort]) if(!Number.isInteger(value) || value<1024 || value>65535) throw new Error('Choose ports between 1024 and 65535.');
  if(port===cdpPort) throw new Error('HTTP and browser debugging ports must differ.');
  const state=resolve(option('--state-dir',process.platform==='win32' ? join(process.env.LOCALAPPDATA,'JarvisLivingRoom') : join(ROOT,'state')));
  const home='http://127.0.0.1:'+port+'/tv';
  let gateway;
  const gatewayFile=process.env.JARVIS_GATEWAY_CONFIG || (process.platform==='win32'?join(process.env.ProgramData || 'C:\\ProgramData','JarvisLivingRoom','gateway.json'):null);
  if(gatewayFile && existsSync(gatewayFile))gateway=JSON.parse(readFileSync(gatewayFile,'utf8'));
  const browser=new Browser({home,profile:join(state,'browser'),port:cdpPort,headless:args.includes('--headless'),binary:option('--browser',undefined),volumeScript:join(ROOT,'volume.ps1')});
  const lampble=findLampBle();
  const {server}=createApp({browser,lights:Lights.fromFile(),pairing:new Pairing({file:join(state,'sessions.json')}),port,gateway,recent:new Recent(join(state,'recent.json')),lightsync:LightSyncLauncher.find(),lampble});
  await new Promise((resolve,reject)=> {server.once('error',reject);server.listen(port,option('--host','0.0.0.0'),resolve);});
  console.log('Jarvis living room: http://'+hostname().toLowerCase()+':'+port+'/remote');
  console.log('Open the TV screen at '+home+'. Pairing code appears there.');
  // One read of the volume now: it starts the PowerShell that stays open,
  // and it tells the status whether this room's volume has a number.
  browser.volumeLevel().then(got=>console.log(got?'Volume: '+got.level+' of 100.':'Volume: keys only.')).catch(()=>{});
  let stopping=false;
  const stop=async()=> {stopping=true;lampble?.close();server.close();server.closeAllConnections();await browser.close();process.exit(0);};
  process.on('SIGINT',stop);process.on('SIGTERM',stop);
  if(args.includes('--open-tv') || args.includes('--headless')) {
    (async () => {
      while(!stopping) {
        await attachTv(browser,{stopped:()=>stopping});
        // Re-check periodically so a later Chrome crash recovers without a manual restart.
        while(!stopping) {
          await new Promise(done=>setTimeout(done,10000));
          try { await browser.pages(); } catch { break; }
        }
      }
    })();
  }
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) main().catch(error=> {console.error(error.message);process.exit(1);});
