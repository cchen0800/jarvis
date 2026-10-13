// The lamp bulbs over Bluetooth. A lamp bulb plays a small light program by
// itself, and draws it far finer than any feed of colours (design/LAMPS.md,
// "A show is a program inside each bulb"). This PC sits beside the lamps and
// has a Bluetooth radio. So the Mini writes the program and says when it
// starts, and this module passes each bulb's lines to one lampble.exe that
// holds that bulb (lampble/lampble.cs). Nothing here knows what a show is.
import {spawn as nodeSpawn} from 'node:child_process';
import {createInterface} from 'node:readline';
import {existsSync} from 'node:fs';
import {dirname, join} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT=dirname(fileURLToPath(import.meta.url));
const ADDRESS=/^[0-9A-F]{12}$/;
// What may be said to a bulb. Anything else is refused before a line is sent.
const SAY=[/^(fast|then|still|read|quit)$/,/^colour \d{1,3} \d{1,3} \d{1,3}$/,/^white \d{4,5}$/,/^level \d{1,3}$/,
  /^beat \d{13} \d{1,8} \d{1,13}$/,/^load( a3[0-9a-f]{4,36}){1,24}$/];

export function validateLampBle(body) {
  const bulbs=body?.bulbs ?? {};
  if(typeof bulbs!=='object' || bulbs===null || Array.isArray(bulbs)) throw new Error('Invalid lamp bulbs.');
  const entries=Object.entries(bulbs);
  if(entries.length>8) throw new Error('Invalid lamp bulbs: too many.');
  for(const [address,lines] of entries) {
    if(!ADDRESS.test(address)) throw new Error('Invalid lamp bulb address.');
    if(!Array.isArray(lines) || lines.length>12 || !lines.every(line=>typeof line==='string' && line.length<=1200 && SAY.some(rule=>rule.test(line)))) throw new Error('Invalid lamp bulb command.');
  }
  const since=body?.since ?? 0;
  if(!Number.isSafeInteger(since) || since<0) throw new Error('Invalid lamp bulb mark.');
  return {bulbs,since};
}

export function createLampBle({exe,spawn=nodeSpawn,now=Date.now,keep=160,most=8}={}) {
  const bulbs=new Map();      // address -> {child, alive, out: [[number, line], ...]}
  const born=now();           // a new server starts its line numbers again, and this says so
  let seq=0;
  const note=(bulb,line)=> {bulb.out.push([++seq,line.slice(0,240)]);if(bulb.out.length>keep) bulb.out.shift();};
  function open(address) {
    const child=spawn(exe,[address],{stdio:['pipe','pipe','ignore'],windowsHide:true});
    const bulb={child,alive:true,out:[]};
    const gone=why=> {if(bulb.alive) {bulb.alive=false;note(bulb,now()+' exit '+why);}};
    createInterface({input:child.stdout}).on('line',line=> {if(line.trim()) note(bulb,line.trim());});
    child.on('error',()=>gone('error'));
    child.on('exit',code=>gone(code ?? 'killed'));
    child.stdin.on('error',()=>{});
    bulbs.set(address,bulb);
    return bulb;
  }
  // Every line a bulb's program printed after the mark `since`, and this PC's clock.
  function state(since=0) {
    const out={};
    for(const [address,bulb] of bulbs) out[address]={alive:bulb.alive,out:bulb.out.filter(([n])=>n>since)};
    return {ok:true,now:now(),born,seq,bulbs:out};
  }
  // Lines for some bulbs. A bulb that no program holds gets one.
  function tell({bulbs:wanted={},since=0}={}) {
    for(const [address,lines] of Object.entries(wanted)) {
      let bulb=bulbs.get(address);
      if(!bulb?.alive) {
        if(lines.every(line=>line==='quit' || line==='still')) continue;
        if([...bulbs.values()].filter(held=>held.alive).length>=most) throw Object.assign(new Error('Too many lamp bulbs are held.'),{status:429});
        bulb=open(address);
      }
      for(const line of lines) bulb.child.stdin.write(line+'\n');
    }
    return state(since);
  }
  function close() {
    for(const bulb of bulbs.values()) {
      if(!bulb.alive) continue;
      try {bulb.child.stdin.write('quit\n');} catch {}
      setTimeout(()=> {if(bulb.alive) bulb.child.kill();},2500).unref?.();
    }
  }
  return {tell,state,close};
}

// The sender is built on this PC (lampble/build.ps1). No program, no Bluetooth shows.
export function findLampBle(exe=process.env.JARVIS_LAMPBLE_EXE || join(ROOT,'lampble','lampble.exe')) {
  return process.platform==='win32' && existsSync(exe)?createLampBle({exe}):null;
}
