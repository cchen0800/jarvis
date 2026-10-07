// Grows the Smiskis of a list from scratch, one built figure for each entry
// (see DEMO in town.js for what an entry holds). This is the slow way: about
// 2 seconds for each Smiski. A TV theme uses figures built ahead of time
// (pack.js).
import * as THREE from 'three';
import {paint} from './ink.js';
import {makeSmiski, SKIN, SKIN_SHADE, FACE} from './smiski.js';

export function grow(list) {
  const skin = paint(SKIN, {shade: SKIN_SHADE});
  const face = new THREE.MeshBasicMaterial({color: FACE, side: THREE.DoubleSide});
  return list.map(f => makeSmiski({pose: f.pose, wear: f.wear, skin, mat: paint, ink: face, look: f.head}));
}
