import http from 'node:http';
import { randomBytes, randomInt, timingSafeEqual } from 'node:crypto';
import { readFileSync, writeFileSync, mkdirSync, existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { hostname, networkInterfaces } from 'node:os';
import { catalog, groups, command } from './catalog.mjs';
import { Browser, keys } from './browser.mjs';
import { Lights, lightCommand, validateLight } from './lights.mjs';

const ROOT=dirname(fileURLToPath(import.meta.url));
// The screens are shared with the bedroom (../tvos); this server only fills in
// where its API lives and that the phone pairs with a code.
const TVOS=join(ROOT,'..','tvos');
const PAGES={'/':'remote.html','/remote':'remote.html','/tv':'home.html','/os.css':'os.css','/os.js':'os.js'};
const FONTS=new Set(['/fonts/geist-latin.woff2','/fonts/geist-latin-ext.woff2']);
// The weather for the home screen and the screensaver, from Open-Meteo (no
// key, no account), kept for 15 minutes. West LA unless the env says otherwise.
export class Weather {
  constructor({lat=Number(process.env.WEATHER_LAT || 34.045),lon=Number(process.env.WEATHER_LON || -118.445),fetcher=fetch}={}) {Object.assign(this,{lat,lon,fetcher});this.cached=null;this.at=0;}
  static sky(code) {
    const c=Number(code);
    return c===0?'clear':c===1?'mostly clear':c===2?'partly cloudy':c===3?'overcast':[45,48].includes(c)?'fog':c>=51&&c<=57?'drizzle':c>=61&&c<=67?'rain':c>=71&&c<=77?'snow':c>=80&&c<=82?'showers':c>=85&&c<=86?'snow showers':c>=95?'thunderstorms':'unsettled';
  }
  async now() {
    if(this.cached && Date.now()-this.at<15*60*1000) return this.cached;
    try {
      const url='https://api.open-meteo.com/v1/forecast?latitude='+this.lat+'&longitude='+this.lon+'&current=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min&temperature_unit=fahrenheit&timezone=auto&forecast_days=1';
      const r=await this.fetcher(url,{signal:AbortSignal.timeout(8000)});const d=await r.json();
      this.cached={ok:true,temp:Math.round(d.current.temperature_2m),sky:Weather.sky(d.current.weather_code),high:Math.round(d.daily.temperature_2m_max[0]),low:Math.round(d.daily.temperature_2m_min[0])};
      this.at=Date.now();
    } catch {if(!this.cached) return {ok:false,error:'The forecast is not reachable.'};}
    return this.cached;
  }
}
export function page(file) {
  const text=readFileSync(join(TVOS,file),'utf8');
  if(!file.endsWith('.html')) return text;
  return text.replaceAll('__TVOS_API__','/api').replaceAll('__TVOS_ASSETS__','').replaceAll('__TVOS_ROOM__','Living room')
    .replaceAll('__TVOS_PAIRING__','1').replaceAll('__TVOS_TITLE__','Jarvis Living Room').replaceAll('__TOKEN__','').replaceAll('__TVOS_BRIDGE__','');
}
// Remembers the last few apps opened, newest first, for the Continue row.
export class Recent {
  constructor(file) {this.file=file;this.ids=[];try {if(file && existsSync(file)) this.ids=JSON.parse(readFileSync(file,'utf8')).filter(id=>catalog.some(s=>s.id===id)).slice(0,6);} catch {}}
  add(id) {this.ids=[id,...this.ids.filter(other=>other!==id)].slice(0,6);if(this.file) try {mkdirSync(dirname(this.file),{recursive:true});writeFileSync(this.file,JSON.stringify(this.ids));} catch {}}
}
export function appFor(url) {
  let host='';try {host=new URL(url).hostname.replace(/^www\./,'');} catch {return null;}
  return catalog.find(s=>{try {const h=new URL(s.url).hostname.replace(/^www\./,'');return host===h || host.endsWith('.'+h);} catch {return false;}})?.id || null;
}
const SESSION_AGE=30*24*3600*1000;
const loopback = address => ['127.0.0.1','::1','::ffff:127.0.0.1'].includes(address);
export function addresses() {
  return Object.values(networkInterfaces()).flat().filter(item=>item.family==='IPv4' && !item.internal).map(item=>item.address);
}
export function validateAction(action) {
  if (!action || typeof action !== 'object' || Array.isArray(action)) throw new Error('Invalid action.');
  if (['move','scroll'].includes(action.type)) {
    for (const key of ['dx','dy']) if (!Number.isFinite(action[key]) || Math.abs(action[key])>2000) throw new Error('Invalid movement.');
    return {type:action.type,dx:action.dx,dy:action.dy};
  }
  if (action.type==='click' && ['left','right'].includes(action.button || 'left')) return {type:'click',button:action.button || 'left'};
  if (action.type==='text' && typeof action.text==='string' && action.text.length<=2000) return {type:'text',text:action.text};
  if (action.type==='key' && (Object.hasOwn(keys,action.key) || ['back','volume_up','volume_down','mute'].includes(action.key))) return {type:'key',key:action.key};
  if (action.type==='home') return {type:'home'};
  if (action.type==='launch') {
    const service=catalog.find(s=>s.id===action.service); if (!service) throw new Error('Unknown streaming service.');
    if (action.query!==undefined && (service.id!=='youtube' || typeof action.query!=='string' || !action.query.trim() || action.query.length>500)) throw new Error('Only YouTube search is supported.');
    return {type:'launch',service:service.id,...(action.query ? {query:action.query}: {})};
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

export function createApp({browser,lights=new Lights(),pairing=new Pairing(),recent=new Recent(),weather=new Weather(),port=18140,hosts}={}) {
  if(!browser) throw new Error('Browser adapter required.');
  const allowedHosts=new Set(hosts || ['localhost','127.0.0.1','[::1]',hostname().toLowerCase(),...addresses()]);
  let tail=Promise.resolve(),queued=0;
  function enqueue(work) {
    if(queued>=32) throw Object.assign(new Error('Too many controls waiting. Please try again.'),{status:429});
    queued++;
    const next=tail.then(work);tail=next.catch(()=>{}).finally(()=>{queued--;});return next;
  }
  async function run(action) {
    if(action.type==='home') return browser.homePage();
    if(action.type==='launch') {
      const service=catalog.find(item=>item.id===action.service);
      const url=action.query ? 'https://www.youtube.com/results?search_query='+encodeURIComponent(action.query) : service.url;
      const result=await browser.navigate(url);recent.add(service.id);return {...result,message:'Opened '+service.name};
    }
    await browser.input(action);return {message:'Control sent'};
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
      if(!allowedHosts.has(origin.hostname.toLowerCase()) || (origin.port && Number(origin.port)!==server.address()?.port)) return respond(403,{error:'Unknown host.'});
      const path=new URL(req.url,origin).pathname;
      const cookie=(req.headers.cookie || '').split(';').map(part=>part.trim()).find(part=>part.startsWith('jarvis_remote='))?.slice(14);
      const authorised=pairing.verify(cookie);
      const sessionCookie=token => 'jarvis_remote='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+SESSION_AGE/1000;
      if(req.method==='GET' && Object.hasOwn(PAGES,path)) {
        const file=PAGES[path];
        const type=file.endsWith('.css')?'text/css':file.endsWith('.js')?'text/javascript':'text/html';
        return respond(200,page(file),{'Content-Type':type+'; charset=utf-8',
          'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"});
      }
      if(req.method==='GET' && FONTS.has(path))
        return respond(200,readFileSync(join(TVOS,path.slice(1))),{'Content-Type':'font/woff2','Cache-Control':'public, max-age=604800'});
      if(req.method==='GET' && path==='/api/weather') return respond(200,await weather.now());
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
      if(req.method==='GET' && path==='/api/looks') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        return respond(200,await lightWork(()=>lights.looks()));
      }
      if(req.method==='GET' && path==='/api/status') {
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        const state=await enqueue(()=>browser.status());
        // What this room can do, so the shared remote shows only real controls.
        const features=['pairing','lights','looks','fullscreen','right_click','standby',...(process.platform==='win32'?['volume']:[])];
        const app=state.connected && state.url && !state.url.startsWith(browser.home || '\0')?appFor(state.url):null;
        const atHome=state.connected && browser.home && state.url===browser.home;
        return respond(200,{...state,...(atHome?{title:'Home'}:{}),room:'Living room',device:'P3',features,app,recent:recent.ids});
      }
      if(req.method==='POST') {
        // Same-origin JSON + an explicit header prevent forms, CSRF and DNS
        // rebinding from turning a paired phone into an unauthorised remote.
        if(req.headers.origin!==origin.origin || req.headers['x-jarvis-remote']!=='1' || !(req.headers['content-type'] || '').startsWith('application/json')) return respond(403,{error:'Use the Jarvis remote page.'});
        let raw='';
        for await (const chunk of req) {raw+=chunk;if(Buffer.byteLength(raw)>16384) return respond(413,{error:'Request too large.'});}
        let body;try {body=JSON.parse(raw);} catch {return respond(400,{error:'Invalid JSON.'});}
        if(path==='/api/pair') {
          const token=pairing.pair(body?.pin,req.socket.remoteAddress);
          return respond(200,{ok:true},{'Set-Cookie':sessionCookie(token)});
        }
        if(!authorised) return respond(401,{error:'Pair your phone with the TV.'});
        if(path==='/api/unpair') {pairing.sessions.delete(cookie);pairing.save();return respond(200,{ok:true},{'Set-Cookie':'jarvis_remote=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'});}
        if(path==='/api/lights/set') {
          const patch=validateLight(body);return respond(200,await lightWork(()=>lights.set(patch)));
        }
        if(path==='/api/looks/apply') return respond(200,await lightWork(()=>lights.look(body)));
        if(path==='/api/actions') {
          if(!Array.isArray(body?.actions) || !body.actions.length || body.actions.length>32) return respond(400,{error:'Send 1–32 controls.'});
          const actions=body.actions.map(validateAction); // Validate ALL before any side effect.
          const result=await enqueue(async()=> {let last;for(const action of actions) last=await run(action);return last;});
          return respond(200,{ok:true,...result});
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
  server.requestTimeout=10000;server.headersTimeout=10000;
  return {server,pairing,run,enqueue};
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
  const browser=new Browser({home,profile:join(state,'browser'),port:cdpPort,headless:args.includes('--headless'),binary:option('--browser',undefined),volumeScript:join(ROOT,'volume.ps1')});
  const {server}=createApp({browser,lights:Lights.fromFile(),pairing:new Pairing({file:join(state,'sessions.json')}),recent:new Recent(join(state,'recent.json')),port});
  await new Promise((resolve,reject)=> {server.once('error',reject);server.listen(port,option('--host','0.0.0.0'),resolve);});
  console.log('Jarvis living room: http://'+hostname().toLowerCase()+':'+port+'/remote');
  console.log('Open the TV screen at '+home+'. Pairing code appears there.');
  if(args.includes('--open-tv') || args.includes('--headless')) {
    try {await browser.start();console.log('Living-room browser connected.');} catch(error) {console.error(error.message);}
  }
  const stop=async()=> {server.close();server.closeAllConnections();await browser.close();process.exit(0);};
  process.on('SIGINT',stop);process.on('SIGTERM',stop);
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) main().catch(error=> {console.error(error.message);process.exit(1);});
