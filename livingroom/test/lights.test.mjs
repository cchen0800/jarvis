import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { Lights, lightNames, lampBulbs, themeNames, validateLight, validateGradient, validateTheme, validateLook, lightCommand } from '../lights.mjs';
import { createApp } from '../server.mjs';

test('lighting commands have a closed room and bounded controls',()=> {
  assert.deepEqual(lightCommand('Turn off the living room lights'),{name:'all',on:false});
  assert.deepEqual(lightCommand('Lights on'),{name:'all',on:true});
  assert.deepEqual(lightCommand('Dim lights to 30%'),{name:'all',on:true,brightness:30});
  assert.equal(lightCommand('turn off bedroom lights'),null);
  assert.equal(lightCommand('turn off lights everywhere'),null);
  for(const patch of [{name:'Bedroom bulb',on:false},{room:'bedroom',on:false},{strict:false,on:true},{on:1},{brightness:101},{brightness:NaN},{color:'constructor'},{name:lightNames[2],brightness:30},{name:'all'}])assert.throws(()=>validateLight(patch));
});

test('bridge filters readouts and reports upstream partial failures',async()=> {
  const seen=[];const lights=new Lights({rpc:async body=> {
    seen.push(body);return body.action==='set'?{ok:false,error:'Partial failure'}:{ok:true,lights:[{name:lightNames[0],room:'living room',on:true},{name:'Bedroom bulb',room:'bedroom',on:true}]};
  }});
  assert.equal((await lights.snapshot()).lights.length,1);
  await assert.rejects(()=>lights.set({on:false}),/Partial failure/);
  assert.deepEqual(seen.at(-1),{action:'set',name:'all',on:false});
  await assert.rejects(()=>new Lights().snapshot(),/not connected/);
});

test('paired lighting works with the browser offline and rejects CSRF and room escape',async t=> {
  const seen=[];
  const lights=new Lights({rpc:async body=>{seen.push(body);return {ok:true,lights:[{name:lightNames[2],room:'living room',supports:['turn'],on:true}]};}});
  const app=createApp({browser:{status:async()=>({connected:false}),input:async()=>{throw Error('Browser unavailable');}},lights});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>{app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;let cookie='';
  const post=(path,body,origin=base)=>fetch(base+path,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await fetch(base+'/api/lights')).status,401);
  assert.equal((await post('/api/lights/set',{on:true})).status,401);
  const pair=await post('/api/pair',{pin:app.pairing.pin});cookie=pair.headers.get('set-cookie').split(';')[0];
  assert.equal((await fetch(base+'/api/lights',{headers:{Cookie:cookie}})).status,200);
  assert.equal((await post('/api/lights/set',{room:'bedroom',on:false})).status,400);
  assert.equal((await post('/api/lights/set',{on:false},'https://evil.example')).status,403);
  assert.equal((await post('/api/command',{text:'lights off'})).status,200);
  assert.deepEqual(seen.at(-1),{action:'set',name:'all',on:false});
});

test('looks are named, never described, and reach only the living room',async t=> {
  for(const body of [{name:'Movie'},{name:'movie',room:'bedroom'},{name:'../night'},{name:3},{},null])assert.throws(()=>validateLook(body));
  const seen=[];
  const lights=new Lights({rpc:async body=>{seen.push(body);
    if(body.action==='looks')return {ok:true,looks:[{name:'living_room_movie',label:'Movie'},{name:'Bad Name',label:'x'}]};
    if(body.action==='look')return {ok:true,message:'Movie is on.'};
    return {ok:true,scene:'living_room_movie',lights:[]};}});
  const app=createApp({browser:{status:async()=>({connected:false}),input:async()=>{}},lights});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>{app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;let cookie='';
  const post=(path,body)=>fetch(base+path,{method:'POST',headers:{Origin:base,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await fetch(base+'/api/looks')).status,401);
  assert.equal((await post('/api/looks/apply',{name:'living_room_movie'})).status,401);
  const pair=await post('/api/pair',{pin:app.pairing.pin});cookie=pair.headers.get('set-cookie').split(';')[0];
  const listed=await (await fetch(base+'/api/looks',{headers:{Cookie:cookie}})).json();
  assert.deepEqual(listed.looks.map(l=>l.name),['living_room_movie']);
  assert.equal((await post('/api/looks/apply',{name:'living_room_movie',room:'bedroom'})).status,400);
  const applied=await (await post('/api/looks/apply',{name:'living_room_movie'})).json();
  assert.equal(applied.message,'Movie is on.');
  assert.deepEqual(seen.at(-1),{action:'look',name:'living_room_movie'});
  assert.equal((await (await fetch(base+'/api/lights',{headers:{Cookie:cookie}})).json()).scene,'living_room_movie');
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  assert.ok(status.features.includes('looks'));
});

// The Lamps menu on the TV (Chris, 2026-10-11): the two floor lamps hold three
// colour bulbs each, and the menu sets any of the six.
test('the lamps take a closed list of names, colours and whites',()=> {
  assert.deepEqual(validateLight({name:'lamp top',color:'ff3d7a'}),{name:'lamp top',color:'ff3d7a'});
  assert.deepEqual(validateLight({names:['Left lamp top','Right lamp bottom'],on:false}),{names:['Left lamp top','Right lamp bottom'],on:false});
  for(const body of [{names:[],on:true},{names:'Left lamp top',on:true},{names:['Left lamp top','Left lamp top'],on:true},{names:['Left lamp top','Bedroom bulb'],on:true},
    {names:['Left lamp top',lightNames[0]],on:true},{names:['Left lamp top'],name:'all',on:true},{names:['Left lamp top']},{names:[...lampBulbs,'the lamps'],on:true},{name:'lamp side',on:true}])
    assert.throws(()=>validateLight(body),JSON.stringify(body));
  assert.deepEqual(validateGradient({name:'Left lamp',stops:['1E5BFF','5cc8ff','2700k']}),{name:'Left lamp',stops:['1e5bff','5cc8ff','2700k']});
  for(const body of [{name:'Left lamp top',stops:['ff0000']},{name:'all',stops:['ff0000']},{name:'Left lamp',stops:[]},{name:'Left lamp',stops:Array(4).fill('ff0000')},
    {name:'Left lamp',stops:['red']},{name:'Left lamp',stops:['99999k']},{name:'Left lamp',stops:[255]},{name:'Left lamp',stops:'ff0000'},{name:'Left lamp',stops:['ff0000'],room:'bedroom'},{name:'Left lamp'},null])
    assert.throws(()=>validateGradient(body),JSON.stringify(body));
});

test('the Lamps menu reads six bulbs, sets a gradient and keeps the room as a look',async t=> {
  const seen=[];
  const bulb=name=>({name,group:name.replace(/ \w+$/,''),on:true,brightness:70,color:'7a35ff'});
  const lights=new Lights({rpc:async body=>{seen.push(body);
    if(body.action==='save')return {ok:true,message:'Saved as Lamps.',name:'living_room_lamps',label:'Lamps',lights:{private:1}};
    if(body.action==='snapshot')return {ok:true,lights:[{name:lightNames[0],room:'living room',on:true}],lamps:[bulb('Left lamp top'),bulb('Bedroom bulb'),null,bulb('Right lamp bottom')]};
    return {ok:true};}});
  const app=createApp({browser:{status:async()=>({connected:false}),input:async()=>{}},lights});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>{app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;let cookie='';
  const post=(path,body,origin=base)=>fetch(base+path,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await post('/api/lights/gradient',{name:'Left lamp',stops:['ff0000']})).status,401);
  assert.equal((await post('/api/looks/save',{})).status,401);
  const pair=await post('/api/pair',{pin:app.pairing.pin});cookie=pair.headers.get('set-cookie').split(';')[0];
  const room=await (await fetch(base+'/api/lights',{headers:{Cookie:cookie}})).json();
  assert.equal(room.lights.length,1);
  assert.deepEqual(room.lamps.map(l=>l.name),['Left lamp top','Right lamp bottom']);
  assert.equal((await post('/api/lights/set',{names:['Left lamp top','Right lamp bottom'],brightness:40})).status,200);
  assert.deepEqual(seen.at(-1),{action:'set',names:['Left lamp top','Right lamp bottom'],brightness:40});
  assert.equal((await post('/api/lights/set',{names:['Bedroom bulb'],on:false})).status,400);
  assert.equal((await post('/api/lights/gradient',{name:'the lamps',stops:['1e5bff','5cc8ff','2700k']})).status,200);
  assert.deepEqual(seen.at(-1),{action:'gradient',name:'the lamps',stops:['1e5bff','5cc8ff','2700k']});
  assert.equal((await post('/api/lights/gradient',{name:'Bedroom bulb',stops:['ff0000']})).status,400);
  assert.equal((await post('/api/lights/gradient',{name:'Left lamp',stops:['ff0000']},'https://evil.example')).status,403);
  const saved=await (await post('/api/looks/save',{label:'ignored'})).json();
  assert.deepEqual(saved,{ok:true,message:'Saved as Lamps.',name:'living_room_lamps'});
  assert.deepEqual(seen.at(-1),{action:'save'});
  const status=await (await fetch(base+'/api/status',{headers:{Cookie:cookie}})).json();
  assert.ok(status.features.includes('lamps'));
});

// A theme is what the six lamp bulbs wore, kept by name (Chris, 2026-10-11:
// "add the ability to save presets as themes too"). The TV has no keyboard,
// so it saves under a name from a short list.
test('a lamp theme is saved under a listed name and put on by name',async t=> {
  assert.deepEqual(validateTheme({name:'night'}),{name:'night'});
  assert.deepEqual(validateTheme({label:'Night'},true),{label:'Night'});
  for(const body of [{name:'Night'},{name:'../night'},{name:3},{name:'night',room:'bedroom'},{},null])assert.throws(()=>validateTheme(body),JSON.stringify(body));
  for(const body of [{label:'Bedtime'},{label:'night'},{label:'Night',room:'bedroom'},{name:'night'},{},null])assert.throws(()=>validateTheme(body,true),JSON.stringify(body));
  const seen=[];
  const lights=new Lights({rpc:async body=>{seen.push(body);
    if(body.action==='snapshot')return {ok:true,lights:[],lamps:[],themes:[{name:'night',label:'Night',bulbs:{'Left lamp top':{on:true,color:'1e5bff'},'Bedroom bulb':{on:true}}},{name:'Bad Name',bulbs:{}},null]};
    return {ok:true,message:body.action==='theme'?'Night is on.':'Saved as Night.',themes:[{private:1}]};}});
  const app=createApp({browser:{status:async()=>({connected:false}),input:async()=>{}},lights});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');t.after(()=>{app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;let cookie='';
  const post=(path,body,origin=base)=>fetch(base+path,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json','X-Jarvis-Remote':'1',Cookie:cookie},body:JSON.stringify(body)});
  assert.equal((await post('/api/lamps/theme',{name:'night'})).status,401);
  assert.equal((await post('/api/lamps/theme/save',{label:'Night'})).status,401);
  const pair=await post('/api/pair',{pin:app.pairing.pin});cookie=pair.headers.get('set-cookie').split(';')[0];
  const room=await (await fetch(base+'/api/lights',{headers:{Cookie:cookie}})).json();
  assert.deepEqual(room.themes,[{name:'night',label:'Night',bulbs:{'Left lamp top':{on:true,color:'1e5bff'}}}]);
  assert.deepEqual(room.themeNames,themeNames);
  assert.deepEqual(await (await post('/api/lamps/theme',{name:'night'})).json(),{ok:true,message:'Night is on.'});
  assert.deepEqual(seen.at(-1),{action:'theme',name:'night'});
  assert.deepEqual(await (await post('/api/lamps/theme/save',{label:'Night'})).json(),{ok:true,message:'Saved as Night.'});
  assert.deepEqual(seen.at(-1),{action:'theme_save',label:'Night'});
  assert.equal((await post('/api/lamps/theme/save',{label:'Bedtime'})).status,400);
  assert.equal((await post('/api/lamps/theme',{name:'night'},'https://evil.example')).status,403);
});
