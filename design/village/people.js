// Grows Smiskis from scratch: one built figure for each shape in a list (see
// KINDS in town.js for what a shape holds). This is the slow way, up to 2
// seconds for each shape. A TV theme uses figures built ahead of time
// (pack.js).
import * as THREE from 'three';
import {paint} from './ink.js';
import {makeSmiski, SKIN, SKIN_SHADE, FACE} from './smiski.js';

// `kinds` is {name: {pose, head, wear}}. Gives back {name: figure}.
export function grow(kinds) {
  const skin = paint(SKIN, {shade: SKIN_SHADE});
  const face = new THREE.MeshBasicMaterial({color: FACE, side: THREE.DoubleSide});
  return Object.fromEntries(Object.entries(kinds).map(([name, k]) =>
    [name, makeSmiski({pose: k.pose, wear: k.wear, skin, mat: paint, ink: face, look: k.head})]));
}
