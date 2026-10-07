# The journal of the look lane

Every session of the look lane adds one block at the end. `gameloop/PROMPT.md`
gives the shape of a block.

## For Chris

Questions only Chris can answer, one line each, with the answer the lane
built to.

- Where should the sun stand: over the town's back hill (morning look) or low to one side (late afternoon)? Built to: high and to one side, a little warm, so the town stays bright.

## PLAY L001, 2026-10-07 09:58
Outcome: The island now has a list of nine things that keep it from looking beautiful, L002 to L010, most visible first. Verdict: cute and bright from far away, but up close it looks like a toy on a plastic tray, because the light comes from the camera and nothing casts a shadow.
Proof: four pictures at 3840 by 2160 (turn 0, 90, 180, 270), two crops at couch size, and 20 frames one second apart of the circle, all looked at; no page errors; the circle turns with no jump and a frame cost 1.6 ms of page time on this laptop. Compared with `design/village/shots/island-big-four-sides.jpg` (same island, same look) and `design/village/ref/box.png`.
Files: design/village/game/BACKLOG.md, design/village/game/shots/look-front-4k.jpg, look-couch-crop.jpg, look-circle-20s.jpg
Commit: ec53318
For the next session: the light is in `ink.js` (`light`, a vector "as the camera sees it"), so L002 means turning the world sun into camera space each frame, not a new light object. The painted shadows are in `town.js` near line 240 (`spot(...)`, strength 0.34). The sea shader is in `town.js` near line 254. The safety check refuses `&` and loops in a shell line and refuses scratch shell scripts; a scratch Playwright file run with `node` works: `var/tmp/look/shoot.mjs` (gone after the gate) opened `design/screensavers/78-smiski-town.html?still=6&keep&turn=N` at 1920 by 1080 with deviceScaleFactor 2, waited 9 s, and took the picture. `night/shot.sh` at 3840 by 2160 never finished (software drawing). Not this lane's, for the tv lane: the dark hats on many Smiskis read as black dots at couch size (`folk.js`).

## BUILD L002, 2026-10-07 10:22
Outcome: The island has a sun that stays put, high and on the right of the front view. Roofs, mushroom caps, stairs and trees now have a warm bright side and a cooler, softer side, and round the back the shady side is on the other hand. The change is gentle: from the front it shows most on roofs and caps, because most house fronts face the camera.
Proof: new `node design/village/sun_check.mjs` (one box in `sun.html`, seen from 45 and 225 degrees) failed on the old code (walls 0.903 and 0.903, then 0.726 and 0.726, shady side did not swap) and passes now (0.853 / 0.934 from the front right, 0.758 / 0.666 from the back left). Town crop at couch size: brightness 181.5 against 181.4 for `shots/look-couch-crop.jpg` and 180.6 before, so no darker. Pictures at 3840 by 2160 from turn 0, 90 and 180, all looked at. map_check all clear, life_check 600 nothing wrong, bench.sh 200 2 exit 0 (draw 3.9 to 4.5 ms). Unit suite: 2918 ran, 2 fail, both not mine (the known wake test, and a font test that fails with no `.env`).
Files: design/village/ink.js, design/village/sun.html, design/village/sun_check.mjs, design/VILLAGE.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js (built), design/village/game/shots/look-sun-front.jpg, look-sun-back.jpg
Commit: 2c892bf
For the next session: L001 was wrong that the light came from the camera: `SUN` was already fixed in the world, but it pointed between the front and the right wall, so both walls the camera sees most were fully lit and the front looked flat. The ramp is now `smoothstep(-0.9, 0.8, ...)`, wider, so a wall that half faces the sun is half lit. `build_theme.py` also writes `livingroom/public/games/island.js`; commit it with the theme. For L003, the sun is `(0.75, 0.65, 0.2)` before it is made length 1, so a shadow on the ground falls to the left (towards -x) and a little to the back.

## BUILD L003, 2026-10-07 10:34
Outcome: Houses, trees, lamps, the umbrellas and every walking Smiski now sit on a soft shadow that falls away from the sun of L002 (to the left from the front, to the right from the back). It is clearest on sand and at the foot of trees; from far away it stays soft.
Proof: `sun_check.mjs` gained a line: a shadow (`FALL`) falls on the side of the shady wall; without the change the page cannot load `FALL` and draws nothing, so the check fails. Pictures at 3840 by 2160 from turn 0 and 180, a couch-size crop of each and a close crop, all looked at: lamp feet, the mushroom house, the stairs, pines, round trees, the umbrella and the Smiskis on the beach show shadows. The town crop from the front is 177.8 bright, against 181.5 after L002, darker only by the shadows. map_check all clear, life_check 600 nothing wrong, bench.sh 200 2 exit 0 (draw 4.5 ms, 95th 7.2). Unit suite: 2918 ran, 3 fail, none mine: the known wake test, the font test that fails with no `.env`, and `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot`, a timing test of the TV clock (`tvos/standby.js` on a fixture page) that passed at 10:13 and failed twice at 10:30 with no change to `tvos/` or `tests/` in this lane; the laptop was busy with 4K pictures.
Files: design/village/ink.js (FALL), design/village/town.js (CAST and the two spots), design/village/folk.js (the Smiski spot), design/village/sun.html, design/village/sun_check.mjs, design/VILLAGE.md, design/village/game/shots/look-shadows-back.jpg, look-shadows-close.jpg
Commit: 82b6ac2
For the next session: the house shadows are hard to see from the front, because the front camera looks at the side of a house where its shadow is hidden behind it, and FALL points left and back. Do not darken them more for that: from the back and the sides they read well. If the clock test above still fails on the main lane's next run, it is the laptop's load, not the island.

## WRAP none, 2026-10-07 10:43
Outcome: Chris has a one-page report of this run: the sun, the shadows, and the list of nine looks, with five pictures and the next three items.
Proof: the report names only commits in `git log cb2dfb9..HEAD`; every picture it lists is in `design/village/game/shots/`.
Files: design/village/game/reports/2026-10-07-0949-look.md
Commit: this one
For the next session: L004 (the sea) is next. The sea shader is in `town.js` near line 254, and the sun is `(0.75, 0.65, 0.2)` before it is made length 1, so a glint must sit on that side.
