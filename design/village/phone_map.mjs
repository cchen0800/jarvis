// The small map of the island on the phone (T029b), made from plan.js so the
// phone keeps no numbers of its own.
//   node design/village/phone_map.mjs           writes web/island-map.js
//   node design/village/phone_map.mjs --print   prints it (the test compares)
// Run it after a change to plan.js. A tap on a place sends `fly` with its
// node, and the TV's view flies there (orbit.js, close.js PLACE).
// x runs left to right, z from the back of the island to the pier.
import {writeFileSync} from 'node:fs';
import {NODES, PIER, shore} from './plan.js';

// The places on the map, by the point of the walks the view flies to. A
// third word puts the name above the dot, clear of a close neighbour.
const PLACES = [
  ['Peak', 'o2'], ['Tower', 'x2'], ['Square', 'qs', 'up'], ['Pond', 'pc'],
  ['Skate', 'k6'], ['Mill', 'wm2'], ['Light', 't2'], ['Pier', 'j3'],
];

const r1 = v => Math.round(v * 10) / 10;
const ring = Array.from({length: 72}, (_, i) => shore(i / 72 * 2 * Math.PI).map(r1));
const places = PLACES.map(([name, node, up]) => ({name, node, x: r1(NODES[node][0]), z: r1(NODES[node][1]), ...(up ? {up: true} : {})}));
// Every point of the walks, so the phone puts your Smiski's dot at the
// `where` that /island/state gives (T029c).
const nodes = Object.fromEntries(Object.entries(NODES).map(([k, [x, z]]) => [k, [r1(x), r1(z)]]));
const pier = [r1(PIER.x - PIER.wide / 2), r1(PIER.z0), r1(PIER.wide), r1(PIER.z1 - PIER.z0)];
const xs = [...ring.map(p => p[0]), ...places.map(p => p.x)], zs = [...ring.map(p => p[1]), ...places.map(p => p.z + 5), PIER.z1];   // + 5: room for a name under a dot
const pad = 2, x0 = Math.floor(Math.min(...xs) - pad), z0 = Math.floor(Math.min(...zs) - pad);
const box = [x0, z0, Math.ceil(Math.max(...xs) + pad) - x0, Math.ceil(Math.max(...zs) + pad) - z0];

const text = `// Made by design/village/phone_map.mjs from plan.js. Do not edit by hand.
window.ISLAND_MAP = ${JSON.stringify({box, shore: ring, pier, places, nodes})};
`;
if (process.argv.includes('--print')) process.stdout.write(text);
else writeFileSync(new URL('../../web/island-map.js', import.meta.url), text);
