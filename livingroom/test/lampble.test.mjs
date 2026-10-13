import test from 'node:test';
import assert from 'node:assert/strict';
import { EventEmitter, once } from 'node:events';
import { PassThrough } from 'node:stream';
import { createLampBle, validateLampBle } from '../lampble.mjs';
import { createApp } from '../server.mjs';

// The lamp bulbs over Bluetooth, on the living room PC's side. The Mini
// writes each bulb's lines (homectl/lampble.py); this machine checks them
// and passes them to one lampble.exe a bulb. No test here has a radio: a
// pretend program stands in for lampble.exe.

const KEY='a'.repeat(64),TOP='68EE8F1890C6',MID='E072A15B588E';
const tick=()=>new Promise(resolve=>setImmediate(resolve));

function pretend() {
  const made=[];
  const spawn=(exe,args)=> {
    const child=Object.assign(new EventEmitter(),{stdin:new PassThrough(),stdout:new PassThrough(),said:[],killed:false,args,exe});
    child.stdin.on('data',chunk=>child.said.push(...String(chunk).split('\n').filter(Boolean)));
    child.kill=()=> {child.killed=true;child.emit('exit',null);};
    made.push(child);
    return child;
  };
  return {spawn,made};
}

test('Only the lines a bulb takes go through',()=> {
  const load='load a3000109019304ffe9ff000005182dff a3ffe9ff0000052dff';
  // The last packet of a program can hold one byte.
  assert.ok(validateLampBle({bulbs:{[TOP]:['load a3000109019304ffe9ff000005182dff a3ffff']}}));
  const good={bulbs:{[TOP]:['fast','colour 12 63 255','white 2700','level 100',load,'beat 1791870493428 10770 1791877693428','then','still','read','quit']}};
  assert.deepEqual(validateLampBle(good),{bulbs:good.bulbs,since:0});
  assert.deepEqual(validateLampBle({since:7}),{bulbs:{},since:7},'no bulbs: a read of what they said');
  for(const line of ['raw 3301ff','plain 00','colour 1 2','level','beat 1 2 3','load zz','load a3','fast; quit','glide x 1 2 3 4 5',''])
    assert.throws(()=>validateLampBle({bulbs:{[TOP]:[line]}}),/Invalid lamp bulb command/,line);
  assert.throws(()=>validateLampBle({bulbs:{'68:EE:8F:18:90:C6':['read']}}),/address/);
  assert.throws(()=>validateLampBle({bulbs:{[TOP]:'read'}}),/command/);
  assert.throws(()=>validateLampBle({bulbs:[]}),/Invalid lamp bulbs/);
  assert.throws(()=>validateLampBle({bulbs:Object.fromEntries(Array.from({length:9},(_,i)=>['00000000000'+i,['read']]))}),/too many/);
  assert.throws(()=>validateLampBle({since:-1}),/mark/);
});

test('A bulb gets one program, its lines in order, and what it prints is kept by number',async()=> {
  const {spawn,made}=pretend();
  let clock=1000;
  const ble=createLampBle({exe:'lampble.exe',spawn,now:()=>clock});
  const first=ble.tell({bulbs:{[TOP]:['fast','level 100'],[MID]:['fast']}});
  assert.equal(made.length,2);
  assert.deepEqual(made[0].args,[TOP]);
  await tick();
  assert.deepEqual(made[0].said,['fast','level 100']);
  assert.deepEqual(first.bulbs[TOP],{alive:true,out:[]});
  made[0].stdout.write('1791870488243 up turn=15.0\n1791870488300 level sent\n');
  made[1].stdout.write('1791870488250 up turn=15.0\n');
  await tick();await tick();
  clock=2000;
  const all=ble.state();
  assert.equal(all.now,2000);
  assert.equal(all.born,1000);
  assert.deepEqual(all.bulbs[TOP].out.map(([,line])=>line),['1791870488243 up turn=15.0','1791870488300 level sent']);
  assert.equal(all.seq,3);
  ble.tell({bulbs:{[TOP]:['read']}});
  assert.equal(made.length,2,'the same program takes the next line');
  made[0].stdout.write('1791870489000 is power=1 level=100 shows=049604000000 turn=15.0\n');
  await tick();await tick();
  const fresh=ble.state(all.seq);
  assert.deepEqual(fresh.bulbs[TOP].out.map(([,line])=>line),['1791870489000 is power=1 level=100 shows=049604000000 turn=15.0']);
  assert.deepEqual(fresh.bulbs[MID].out,[],'nothing new from the other bulb');
});

test('A program that ended is said so, and the next line starts a new one',async()=> {
  const {spawn,made}=pretend();
  const ble=createLampBle({exe:'lampble.exe',spawn,now:()=>5});
  ble.tell({bulbs:{[TOP]:['fast']}});
  made[0].emit('exit',2);
  const after=ble.state();
  assert.equal(after.bulbs[TOP].alive,false);
  assert.deepEqual(after.bulbs[TOP].out.at(-1)[1],'5 exit 2');
  ble.tell({bulbs:{[TOP]:['quit']}});
  ble.tell({bulbs:{[TOP]:['still']}});
  assert.equal(made.length,1,'a bulb nobody holds is not linked only to be let go');
  ble.tell({bulbs:{[TOP]:['fast']}});
  assert.equal(made.length,2);
});

test('No more than eight bulbs are held, and a close lets every bulb go',async()=> {
  const {spawn,made}=pretend();
  const ble=createLampBle({exe:'lampble.exe',spawn});
  for(let i=0;i<8;i++) ble.tell({bulbs:{['00000000000'+i]:['fast']}});
  assert.throws(()=>ble.tell({bulbs:{[TOP]:['fast']}}),/Too many/);
  ble.close();
  await tick();
  assert.ok(made.every(child=>child.said.includes('quit')));
});

async function post(port,path,body,headers={}) {
  const origin='http://127.0.0.1:'+port;
  const res=await fetch(origin+path,{method:'POST',headers:{Origin:origin,'X-Jarvis-Remote':'1','Content-Type':'application/json',...headers},body:JSON.stringify(body)});
  return {status:res.status,body:await res.json()};
}

test('Only the Mini reaches the lamp bulbs, and only with lines a bulb takes',async t=> {
  const {spawn,made}=pretend();
  const lampble=createLampBle({exe:'lampble.exe',spawn});
  const app=createApp({browser:{status:async()=>({connected:true})},gateway:{key:KEY,peers:['127.0.0.1']},lampble});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>app.server.close());
  const port=app.server.address().port,mini={'X-Jarvis-Gateway':KEY};
  const ok=await post(port,'/api/lampble',{bulbs:{[TOP]:['fast','read']}},mini);
  assert.equal(ok.status,200);
  assert.equal(ok.body.ok,true);
  assert.ok(ok.body.now>0);
  await tick();
  assert.deepEqual(made[0].said,['fast','read']);
  assert.equal((await post(port,'/api/lampble',{},mini)).status,200,'no bulbs: a read');
  assert.equal((await post(port,'/api/lampble',{bulbs:{[TOP]:['raw 3301ff']}},mini)).status,400);
  assert.equal((await post(port,'/api/lampble',{bulbs:{[TOP]:['read']}},{'X-Jarvis-Gateway':'b'.repeat(64)})).status,401);
  // A paired phone is let in to the remote, and still not to the bulbs.
  const cookie='jarvis_remote='+app.pairing.issue();
  app.pairing.pair(app.pairing.display(),'127.0.0.1');
  const phone=await post(port,'/api/lampble',{bulbs:{[TOP]:['read']}},{Cookie:cookie});
  assert.ok([401,403].includes(phone.status),'a phone got '+phone.status);
  assert.equal(made.length,1);
});

test('A PC with no sender says so',async t=> {
  const app=createApp({browser:{status:async()=>({connected:true})},gateway:{key:KEY,peers:['127.0.0.1']}});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>app.server.close());
  const got=await post(app.server.address().port,'/api/lampble',{bulbs:{[TOP]:['read']}},{'X-Jarvis-Gateway':KEY});
  assert.equal(got.status,409);
  assert.match(got.body.error,/no lamp sender/);
});
