// The 100 things a Smiski can collect (Chris, 2026-10-09: "build all the cool
// artifacts that we can collect i want like 100 of them with different
// rarities", "rolling for outfits and cool new stuff like skateboards, light
// sabers, and outfits").
//
// This file is the one list. It holds no drawing, so it loads in Node:
// `node design/village/items_json.mjs` writes it out for the rules
// (design/village/story/items.json, read by homectl/island.py) and for the
// phone's page (web/island-items.js). gear.js draws each `kind`.
//
// A row: [id, name, slot, kind, rarity, colour, second colour, more].
//   id      never changes once a player may own it: a saved closet holds ids
//   slot    where it goes. A Smiski wears one thing in each slot.
//   kind    the shape gear.js builds, or a piece of clothing built into every
//           figure (CLOTH below): that one only takes the colour
//   rarity  0 common, 1 uncommon, 2 rare, 3 epic, 4 legendary
export const RARITIES = ['Common', 'Uncommon', 'Rare', 'Epic', 'Legendary'];
// How often a roll gives each rarity, in parts of 1000 (homectl/island.py).
export const ODDS = [560, 270, 120, 42, 8];
export const SLOTS = ['head', 'face', 'neck', 'top', 'back', 'hand', 'ride', 'shoes', 'friend'];
// Kinds that are clothing grown with the figure (smiski.js CLOTHES and
// EXTRAS, PACKS in plan.js): [the pieces it puts on, which take the colour].
export const CLOTH = {
  tee: ['tee'], hoodie: ['hoodie'], beanie: ['beanie', 'cuff'], kicks: ['shoes', 'soles'], chain: ['chain'],
};

const ROWS = [
  // ---- tops
  ['tee-sun', 'Sunny Tee', 'top', 'tee', 0, '#f2c53d'], ['tee-cherry', 'Cherry Tee', 'top', 'tee', 0, '#c0392b'],
  ['tee-ocean', 'Ocean Tee', 'top', 'tee', 0, '#24406e'], ['tee-mint', 'Mint Tee', 'top', 'tee', 0, '#2f9f8a'],
  ['tee-grape', 'Grape Tee', 'top', 'tee', 0, '#7a5bd0'], ['tee-gum', 'Bubblegum Tee', 'top', 'tee', 0, '#ef8fb0'],
  ['tee-cloud', 'Cloud Tee', 'top', 'tee', 0, '#f4f1ea'], ['tee-moss', 'Moss Tee', 'top', 'tee', 0, '#6f8f3a'],
  ['hood-night', 'Midnight Hoodie', 'top', 'hoodie', 0, '#26272d'], ['hood-ember', 'Ember Hoodie', 'top', 'hoodie', 0, '#e4572e'],
  ['hood-lagoon', 'Lagoon Hoodie', 'top', 'hoodie', 0, '#2f6f6a'], ['hood-royal', 'Royal Hoodie', 'top', 'hoodie', 0, '#5b3fb0'],
  ['hood-storm', 'Storm Hoodie', 'top', 'hoodie', 0, '#8a8f98'], ['hood-sakura', 'Sakura Hoodie', 'top', 'hoodie', 1, '#f4a6c0'],
  ['hood-honey', 'Honey Hoodie', 'top', 'hoodie', 1, '#f0a83c'], ['hood-snow', 'Snow Hoodie', 'top', 'hoodie', 1, '#fbfaf5'],
  // ---- shoes
  ['kicks-white', 'White Kicks', 'shoes', 'kicks', 0, '#f4f1ea', '#d9382c'], ['kicks-black', 'Black Kicks', 'shoes', 'kicks', 0, '#20222a', '#f4f1ea'],
  ['kicks-red', 'Red Kicks', 'shoes', 'kicks', 0, '#d9382c', '#f4f1ea'], ['kicks-gold', 'Gold Kicks', 'shoes', 'kicks', 2, '#e9b83a', '#fff3c4'],
  // ---- heads
  ['beanie-tomato', 'Tomato Beanie', 'head', 'beanie', 0, '#e4572e'], ['beanie-mustard', 'Mustard Beanie', 'head', 'beanie', 0, '#f2c53d'],
  ['beanie-ink', 'Ink Beanie', 'head', 'beanie', 0, '#26272d'], ['beanie-plum', 'Plum Beanie', 'head', 'beanie', 0, '#7a5bd0'],
  ['party-red', 'Red Party Hat', 'head', 'party', 0, '#e4572e', '#f2c53d'], ['party-blue', 'Blue Party Hat', 'head', 'party', 0, '#3f7fd6', '#f4f1ea'],
  ['party-pink', 'Pink Party Hat', 'head', 'party', 0, '#ef8fb0', '#7a5bd0'],
  ['cap-teal', 'Teal Cap', 'head', 'cap', 0, '#18b7a0', '#f4f1ea'], ['cap-red', 'Red Cap', 'head', 'cap', 0, '#d9382c', '#20222a'],
  ['cap-black', 'Black Cap', 'head', 'cap', 1, '#20222a', '#e9b83a'],
  ['straw', 'Straw Hat', 'head', 'brim', 1, '#e9c46a', '#c0392b', {wide: 0.3, tall: 0.11}],
  ['cowboy', 'Cowboy Hat', 'head', 'brim', 1, '#8a5a34', '#e9c46a', {wide: 0.33, tall: 0.15, curl: 1}],
  ['top-hat', 'Top Hat', 'head', 'tophat', 1, '#20222a', '#c0392b'], ['magic-hat', 'Magician Hat', 'head', 'tophat', 2, '#3a2a6b', '#e9b83a'],
  ['chef', 'Chef Hat', 'head', 'chef', 1, '#fbfaf5'], ['wizard', 'Wizard Hat', 'head', 'wizard', 2, '#2a4fb0', '#f2c53d'],
  ['witch', 'Witch Hat', 'head', 'wizard', 2, '#2a2433', '#7a5bd0', {brim: 1}], ['propeller', 'Propeller Cap', 'head', 'propeller', 2, '#3f7fd6', '#d9382c'],
  ['ears-cat', 'Cat Ears', 'head', 'ears', 1, '#26272d', '#ef8fb0', {sharp: 1}], ['ears-fox', 'Fox Ears', 'head', 'ears', 1, '#e07b2c', '#fbfaf5', {sharp: 1}],
  ['ears-bear', 'Bear Ears', 'head', 'ears', 1, '#8a5a34', '#e9c9a0'], ['ears-bunny', 'Bunny Ears', 'head', 'ears', 2, '#fbfaf5', '#ef8fb0', {long: 1}],
  ['horns', 'Little Horns', 'head', 'horns', 2, '#c0392b'], ['viking', 'Viking Helmet', 'head', 'viking', 2, '#9aa3ad', '#f4f1ea'],
  ['pirate', 'Pirate Hat', 'head', 'pirate', 2, '#20222a', '#f4f1ea'], ['mushroom', 'Mushroom Cap', 'head', 'mushroom', 2, '#d9382c', '#fbfaf5'],
  ['flowers', 'Flower Crown', 'head', 'flowers', 1, '#ef8fb0', '#f2c53d'], ['space', 'Space Helmet', 'head', 'space', 3, '#f4f1ea', '#3f7fd6'],
  ['halo', 'Halo', 'head', 'halo', 3, '#ffe27a'], ['crown-silver', 'Silver Crown', 'head', 'crown', 3, '#c9ced6', '#3f7fd6'],
  ['crown-gold', 'Crown of the Island', 'head', 'crown', 4, '#f0bd3a', '#d9382c'], ['tj-hat', 'TJ on Your Head', 'head', 'cat', 4, '#fbfaf5', '#26272d'],
  // ---- faces
  ['specs', 'Round Glasses', 'face', 'specs', 0, '#26272d'], ['shades', 'Sunglasses', 'face', 'shades', 1, '#20222a'],
  ['shades-heart', 'Heart Glasses', 'face', 'shades', 1, '#ef5f8f', '', {heart: 1}], ['patch', 'Eye Patch', 'face', 'patch', 1, '#20222a'],
  ['monocle', 'Monocle', 'face', 'monocle', 2, '#e9b83a'], ['shades-star', 'Star Shades', 'face', 'shades', 2, '#f2c53d', '', {star: 1}],
  ['visor', 'Laser Visor', 'face', 'visor', 3, '#ff3b3b'],
  // ---- necks
  ['scarf-red', 'Red Scarf', 'neck', 'scarf', 0, '#d9382c'], ['scarf-blue', 'Blue Scarf', 'neck', 'scarf', 0, '#3f7fd6'],
  ['scarf-green', 'Green Scarf', 'neck', 'scarf', 0, '#4f9d3f'], ['scarf-stripe', 'Stripy Scarf', 'neck', 'scarf', 1, '#f2c53d', '#26272d'],
  ['bow-red', 'Red Bow Tie', 'neck', 'bow', 0, '#c0392b'], ['bow-black', 'Black Bow Tie', 'neck', 'bow', 1, '#20222a'],
  ['chain-gold', 'Gold Chain', 'neck', 'chain', 1, '#e9b83a'], ['lei', 'Flower Necklace', 'neck', 'lei', 1, '#ef8fb0', '#f2c53d'],
  ['medal-bronze', 'Bronze Medal', 'neck', 'medal', 1, '#c98a4b', '#3f7fd6'], ['medal-silver', 'Silver Medal', 'neck', 'medal', 2, '#c9ced6', '#d9382c'],
  ['medal-gold', 'Gold Medal', 'neck', 'medal', 3, '#f0bd3a', '#7a5bd0'],
  // ---- backs
  ['pack-red', 'Red Backpack', 'back', 'backpack', 0, '#d9382c', '#f2c53d'], ['pack-blue', 'Blue Backpack', 'back', 'backpack', 0, '#3f7fd6', '#f4f1ea'],
  ['shell', 'Turtle Shell', 'back', 'shell', 1, '#4f9d3f', '#2f6f3a'], ['cape-red', 'Red Cape', 'back', 'cape', 1, '#d9382c'],
  ['cape-blue', 'Blue Cape', 'back', 'cape', 1, '#2a4fb0'], ['cape-hero', 'Hero Cape', 'back', 'cape', 2, '#5b3fb0', '#f0bd3a'],
  ['guitar', 'Guitar', 'back', 'guitar', 2, '#e07b2c', '#fbfaf5'], ['wings-bat', 'Bat Wings', 'back', 'wings', 2, '#3a2a4a', '', {bat: 1}],
  ['wings-fly', 'Butterfly Wings', 'back', 'wings', 2, '#f08a3c', '#26272d', {round: 1}], ['cape-night', 'Night Cape', 'back', 'cape', 3, '#1b1f3a', '#ffe27a', {stars: 1}],
  ['jetpack', 'Jetpack', 'back', 'jetpack', 3, '#c9ced6', '#ff8a2a'], ['wings-angel', 'Angel Wings', 'back', 'wings', 3, '#fbfaf5'],
  ['wings-dragon', 'Dragon Wings', 'back', 'wings', 4, '#c0392b', '#f0bd3a', {bat: 1, big: 1}],
  // ---- hands
  ['flower', 'Flower', 'hand', 'flower', 0, '#ef8fb0', '#f2c53d'], ['lolly-red', 'Cherry Lolly', 'hand', 'lolly', 0, '#d9382c', '#fbfaf5'],
  ['lolly-blue', 'Berry Lolly', 'hand', 'lolly', 0, '#3f7fd6', '#fbfaf5'], ['cone-pink', 'Strawberry Cone', 'hand', 'icecream', 0, '#f4a6c0'],
  ['cone-mint', 'Mint Cone', 'hand', 'icecream', 0, '#a8e0c4'], ['flag-red', 'Red Flag', 'hand', 'flag', 0, '#d9382c'],
  ['flag-blue', 'Blue Flag', 'hand', 'flag', 0, '#3f7fd6'], ['balloon-red', 'Red Balloon', 'hand', 'balloon', 0, '#e4572e'],
  ['balloon-blue', 'Blue Balloon', 'hand', 'balloon', 0, '#3f9fe6'], ['balloon-sun', 'Yellow Balloon', 'hand', 'balloon', 0, '#f2c53d'],
  ['balloon-heart', 'Heart Balloon', 'hand', 'balloon', 1, '#ef5f8f', '', {heart: 1}], ['brolly-red', 'Red Umbrella', 'hand', 'umbrella', 1, '#d9382c', '#fbfaf5'],
  ['brolly-sky', 'Sky Umbrella', 'hand', 'umbrella', 1, '#6fc3f0', '#fbfaf5'], ['rod', 'Fishing Rod', 'hand', 'rod', 1, '#a9774d', '#d9382c'],
  ['lantern', 'Lantern', 'hand', 'lantern', 1, '#ffd36b', '#26272d'], ['bubbles', 'Bubble Wand', 'hand', 'bubbles', 1, '#6fc3f0', '#ef8fb0'],
  ['wand', 'Star Wand', 'hand', 'wand', 2, '#ffe27a', '#7a5bd0'], ['sparkler', 'Sparkler', 'hand', 'sparkler', 2, '#fff1a8'],
  ['saber-green', 'Green Light Sword', 'hand', 'saber', 2, '#22f05a'], ['saber-blue', 'Blue Light Sword', 'hand', 'saber', 2, '#2f9bff'],
  ['saber-red', 'Red Light Sword', 'hand', 'saber', 2, '#ff2b2b'], ['saber-purple', 'Purple Light Sword', 'hand', 'saber', 3, '#b040ff'],
  ['trident', 'Sea Trident', 'hand', 'trident', 3, '#f0bd3a', '#3f9fe6'], ['saber-sun', 'Sun Blade', 'hand', 'saber', 3, '#ffc21e', '', {wide: 1}],
  ['saber-rainbow', 'Rainbow Blade', 'hand', 'saber', 4, '#ffffff', '', {rainbow: 1}],
  // ---- rides
  ['board-teal', 'Teal Skateboard', 'ride', 'board', 0, '#18b7a0'], ['board-orange', 'Orange Skateboard', 'ride', 'board', 0, '#e4572e'],
  ['board-sun', 'Yellow Skateboard', 'ride', 'board', 0, '#f2c53d'], ['board-grape', 'Purple Skateboard', 'ride', 'board', 0, '#7a5bd0'],
  ['board-check', 'Checker Skateboard', 'ride', 'board', 1, '#fbfaf5', '#20222a', {check: 1}], ['board-flame', 'Flame Skateboard', 'ride', 'board', 1, '#20222a', '#ff8a2a', {stripe: 1}],
  ['surf-sky', 'Sky Surfboard', 'ride', 'surf', 1, '#6fc3f0', '#fbfaf5'], ['surf-sunset', 'Sunset Surfboard', 'ride', 'surf', 1, '#f08a3c', '#f2c53d'],
  ['board-gold', 'Gold Skateboard', 'ride', 'board', 3, '#f0bd3a', '#fff3c4', {metal: 1}], ['carpet', 'Flying Carpet', 'ride', 'carpet', 3, '#8a2f6b', '#f0bd3a'],
  ['hover', 'Hoverboard', 'ride', 'hover', 3, '#e9edf2', '#4de1ff'], ['cloud', 'Little Cloud', 'ride', 'cloud', 4, '#fbfdff'],
  // ---- friends that float by its head
  ['fly', 'Butterfly Friend', 'friend', 'butterfly', 1, '#6fc3f0', '#26272d'], ['heart', 'Floating Heart', 'friend', 'heart', 1, '#ef5f8f'],
  ['firefly', 'Firefly', 'friend', 'firefly', 1, '#d8ff6b'], ['moon', 'Tiny Moon', 'friend', 'moon', 2, '#f4f1e2'],
  ['star', 'Lucky Star', 'friend', 'star', 2, '#ffe27a'], ['flame', 'Little Flame', 'friend', 'flame', 2, '#ff9a3c'],
  ['ghost', 'Ghost Friend', 'friend', 'ghost', 3, '#f4f8ff'], ['planet', 'Pocket Planet', 'friend', 'planet', 3, '#f08a3c', '#f2c53d'],
];

export const ITEMS = ROWS.map(([id, name, slot, kind, rare, c = '', c2 = '', more = {}], n) => ({id, name, slot, kind, rare, c, c2, n, ...more}));
export const ITEM = Object.fromEntries(ITEMS.map(it => [it.id, it]));
