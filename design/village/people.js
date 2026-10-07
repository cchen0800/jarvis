// Grows Smiskis from scratch: one built figure for each pack in a list (see
// PACKS in plan.js for what a pack holds). This is the slow way, a few
// seconds for each pack. A TV theme uses figures built ahead of time
// (pack.js), and so does the laptop's page when a build has been made.
import * as THREE from 'three';
import {paint} from './ink.js';
import {makeSmiski, SKIN, SKIN_SHADE, FACE} from './smiski.js';

// `packs` is {name: {pose, head, wear}}. Gives back {name: figure}.
export function grow(packs) {
  const skin = paint(SKIN, {shade: SKIN_SHADE});
  const face = new THREE.MeshBasicMaterial({color: FACE, side: THREE.DoubleSide});
  return Object.fromEntries(Object.entries(packs).map(([name, k]) =>
    [name, makeSmiski({pose: k.pose, wear: k.wear, skin, mat: paint, ink: face, look: k.head})]));
}
