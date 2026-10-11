import { spawn } from 'node:child_process';
import { readFileSync, existsSync, mkdtempSync, openSync, closeSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export const lightNames=['Living room lamp','living room TV light','Living room ikea lamp'];
// The two floor lamps beside the TV hold three colour bulbs each. The TV's
// Lamps menu sets any of the six, a whole lamp, both lamps, or one place in
// both ("lamp top"). The Mini's helper holds the same list (bridge/lights_bridge.py).
export const lamps=['Left lamp','Right lamp'],lampPlaces=['top','middle','bottom'];
export const lampBulbs=lamps.flatMap(lamp=>lampPlaces.map(place=>lamp+' '+place));
export const lampNames=[...lampBulbs,...lamps,'the lamps',...lampPlaces.map(place=>'lamp '+place)];
export function validateLight(body) {
  const invalid=()=>{throw Object.assign(new Error('Invalid living-room light control.'),{status:400});};
  if(!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).some(k=>!['name','names','on','brightness','color','color_temp'].includes(k)))invalid();
  // `names` is the Lamps menu's: bulbs picked one by one, set together.
  const many=Object.hasOwn(body,'names');
  if(many && (Object.hasOwn(body,'name') || !Array.isArray(body.names) || !body.names.length || body.names.length>lampBulbs.length || new Set(body.names).size!==body.names.length || body.names.some(n=>!lampNames.includes(n))))invalid();
  const name=body.name ?? 'all';if(!many && name!=='all' && !lightNames.includes(name) && !lampNames.includes(name))invalid();
  const patch=many?{names:[...body.names]}:{name};
  for(const key of ['on','brightness','color','color_temp'])if(Object.hasOwn(body,key))patch[key]=body[key];
  if(Object.keys(patch).length===1)invalid();
  if(Object.hasOwn(patch,'on') && typeof patch.on!=='boolean')invalid();
  for(const [key,low,high] of [['brightness',1,100],['color_temp',2000,9000]])if(Object.hasOwn(patch,key) && (!Number.isInteger(patch[key]) || patch[key]<low || patch[key]>high))invalid();
  if(Object.hasOwn(patch,'color') && (typeof patch.color!=='string' || !/^[a-f0-9]{6}$/i.test(patch.color)))invalid();
  if(name===lightNames[2] && Object.keys(patch).some(k=>!['name','on'].includes(k)))throw Object.assign(new Error('The IKEA lamp’s plug only supports on/off.'),{status:400});
  return patch;
}
// A lamp's bulbs from top to bottom: a colour each, or a white ("2700k").
export function validateGradient(body) {
  if(!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).some(k=>!['name','stops'].includes(k)) || ![...lamps,'the lamps'].includes(body.name)
    || !Array.isArray(body.stops) || !body.stops.length || body.stops.length>3 || body.stops.some(s=>typeof s!=='string' || !/^(?:[a-f0-9]{6}|[2-9]\d{3}k)$/i.test(s)))
    throw Object.assign(new Error('Choose a lamp and its colours.'),{status:400});
  return {name:body.name,stops:body.stops.map(s=>s.toLowerCase())};
}
// A theme is what the six lamp bulbs wore, kept by name. The TV has no
// keyboard, so it saves under one of these names (the Mini holds the same list).
export const themeNames=['Cozy','Focus','Night','Party','Movie','Morning','Dinner','Chill'];
export function validateTheme(body,saving=false) {
  const bad=()=>{throw Object.assign(new Error(saving?'Choose a name for the theme.':'Choose a lamp theme.'),{status:400});};
  if(!body || typeof body!=='object' || Array.isArray(body))bad();
  if(saving) {if(Object.keys(body).some(k=>k!=='label') || !themeNames.includes(body.label))bad();return {label:body.label};}
  if(Object.keys(body).some(k=>k!=='name') || typeof body.name!=='string' || !/^[a-z0-9_]{1,40}$/.test(body.name))bad();
  return {name:body.name};
}
// A look is named, never described: the Mini owns what each one does.
export function validateLook(body) {
  if(!body || typeof body!=='object' || Array.isArray(body) || Object.keys(body).some(k=>k!=='name') || typeof body.name!=='string' || !/^[a-z0-9_]{1,40}$/.test(body.name))
    throw Object.assign(new Error('Choose a living-room look.'),{status:400});
  return {name:body.name};
}
export function lightCommand(text) {
  if(typeof text!=='string' || text.length>500)return null;
  const s=text.toLowerCase().replace(/[.!?]$/,'').trim().replace(/^(?:hey )?jarvis[, ]+/, '');
  const subject='(?:all (?:the )?)?(?:(?:living room|living-room) )?lights';
  let m=s.match(new RegExp('^(?:turn |switch )?(?:the )?'+subject+' (on|off)$')) || s.match(new RegExp('^(?:turn|switch) (on|off) (?:the )?'+subject+'$'));
  if(m)return {name:'all',on:m[1]==='on'};
  m=s.match(new RegExp('^(?:dim|set) (?:the )?'+subject+' (?:to )?(\\d{1,3})(?:%| percent)?$'));
  if(m)return validateLight({name:'all',on:true,brightness:Number(m[1])});
  return null;
}
export class Lights {
  constructor({config,rpc}={}) {this.config=config;this.rpc=rpc;}
  static fromFile(file=process.env.JARVIS_LIGHTS_CONFIG || (process.platform==='win32'?join(process.env.ProgramData || 'C:\\ProgramData','JarvisLivingRoom','lights.json'):'')) {
    return new Lights({config:file && existsSync(file)?JSON.parse(readFileSync(file,'utf8')):undefined});
  }
  async request(body) {
    if(this.rpc)return this.rpc(body);
    const c=this.config;if(!c)throw new Error('Living-room lights are not connected yet.');
    return new Promise((resolve,reject)=> {
      const payload=Buffer.from(JSON.stringify(body),'utf8').toString('base64');
      const sshArgs=['-F','none','-n','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','IdentitiesOnly=yes','-o','IdentityAgent=none','-o','ConnectTimeout=5','-o','UserKnownHostsFile='+c.knownHostsFile,'-i',c.keyFile,c.sshUser+'@'+c.sshHost,'lights:'+payload];
      // Windows OpenSSH stalls with Node's overlapped pipe handles. Plain
      // temporary file handles work in both the desktop and SSH sessions.
      const folder=process.platform==='win32'?mkdtempSync(join(tmpdir(),'jarvis-lights-')):null;
      const outputFile=folder && join(folder,'output'),errorFile=folder && join(folder,'error');
      const handles=folder?[openSync(outputFile,'w'),openSync(errorFile,'w')]:null;
      let child;
      try {child=spawn(c.sshBinary || 'ssh',sshArgs,{windowsHide:true,stdio:handles?['ignore',...handles]:['ignore','pipe','pipe']});}
      finally {if(handles)handles.forEach(closeSync);}
      const cleanup=()=>{if(folder)try {rmSync(folder,{recursive:true,force:true});}catch {}};
      let output='',failed=false;
      const fail=()=>{if(failed)return;failed=true;clearTimeout(timer);child.kill();reject(new Error('Living-room light controller is unavailable.'));};
      const timer=setTimeout(fail,23000);
      child.on('error',fail);child.stderr?.resume();
      child.stdout?.on('data',chunk=>{output+=chunk;if(output.length>32768)fail();});
      child.on('close',code=> {
        clearTimeout(timer);
        try {
          if(failed)return;
          if(code!==0)return fail();
          if(outputFile)output=readFileSync(outputFile,'utf8');
          if(output.length>32768)return fail();
          resolve(JSON.parse(output));
        } catch {fail();} finally {cleanup();}
      });
    });
  }
  async snapshot() {
    const r=await this.request({action:'snapshot'});if(!r.ok)throw new Error(r.error || 'Cannot read living-room lights.');
    return {ok:true,scene:typeof r.scene==='string'?r.scene:null,lights:(r.lights || []).filter(l=>l.room==='living room' && lightNames.includes(l.name)),
      // The six lamp bulbs, in their own list: the home row keeps its three lights.
      lamps:(Array.isArray(r.lamps)?r.lamps:[]).filter(l=>l && lampBulbs.includes(l.name)),
      // The lamps' saved themes: a name, a label and what each bulb wore.
      themes:(Array.isArray(r.themes)?r.themes:[]).filter(t=>t && /^[a-z0-9_]{1,40}$/.test(t.name) && t.bulbs && typeof t.bulbs==='object').slice(0,12)
        .map(t=>({name:t.name,label:String(t.label || t.name).slice(0,20),bulbs:Object.fromEntries(Object.entries(t.bulbs).filter(([n])=>lampBulbs.includes(n)))})),
      themeNames};
  }
  async looks() {
    const r=await this.request({action:'looks'});if(!r.ok)throw new Error(r.error || 'Cannot read the living-room looks.');
    return {ok:true,looks:(r.looks || []).filter(l=>l && typeof l.name==='string' && /^[a-z0-9_]{1,40}$/.test(l.name))};
  }
  async look(body) {
    const {name}=validateLook(body);const r=await this.request({action:'look',name});if(!r.ok)throw new Error(r.error || 'The look did not take. Refresh to check the room.');
    return {ok:true,message:r.message || 'Look accepted. Refreshing room state.'};
  }
  async set(body) {
    const patch=validateLight(body);const r=await this.request({action:'set',...patch});if(!r.ok)throw new Error(r.error || 'Light control failed. Refresh to check the room.');
    return {ok:true,message:'Light control accepted. Refreshing room state.'};
  }
  async gradient(body) {
    const patch=validateGradient(body);const r=await this.request({action:'gradient',...patch});if(!r.ok)throw new Error(r.error || 'The gradient did not take. Refresh to check the room.');
    return {ok:true,message:'Gradient accepted. Refreshing room state.'};
  }
  async theme(body) {
    const r=await this.request({action:'theme',...validateTheme(body)});if(!r.ok)throw new Error(r.error || 'The theme did not take. Refresh to check the room.');
    return {ok:true,message:typeof r.message==='string'?r.message.slice(0,80):'Theme is on.'};
  }
  async saveTheme(body) {
    const r=await this.request({action:'theme_save',...validateTheme(body,true)});if(!r.ok)throw new Error(r.error || 'The theme was not saved.');
    return {ok:true,message:typeof r.message==='string'?r.message.slice(0,80):'Saved.'};
  }
  // The room as it is now, kept as a look. The Mini names it ("Lamps", "Lamps 2").
  async save() {
    const r=await this.request({action:'save'});if(!r.ok)throw new Error(r.error || 'The look was not saved.');
    return {ok:true,message:typeof r.message==='string'?r.message.slice(0,80):'Saved.',name:typeof r.name==='string'?r.name:null};
  }
}
