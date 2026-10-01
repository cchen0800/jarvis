// Read-only deployment check. Invalid writes must be rejected before hardware.
import assert from 'node:assert/strict';
import { Lights, lightNames } from '../lights.mjs';
const lights=Lights.fromFile();
for(const body of [{action:'set',name:'Bedroom bulb',on:false},{action:'snapshot',room:'bedroom'},{action:'set',room:'everywhere',on:false}]) {
  const result=await lights.request(body);assert.equal(result.ok,false,'Mini must enforce scope independently of the P3 UI');
}
const result=await lights.snapshot();
assert.equal(result.lights.length,3);
assert.ok(result.lights.every(light=>light.room==='living room' && lightNames.includes(light.name)));
console.log('P3 connection verified: three living-room lights; bedroom and room override requests rejected. No lights switched.');
