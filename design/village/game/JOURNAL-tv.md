# The journal of the TV lane

Every session of the TV lane adds one block at the end. The main lane's
journal is `JOURNAL.md`, and the story lane's is `JOURNAL-story.md`.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to.

- Your Smiski can be any of the town's 50, a skater or a Link too, and it
  leaves that life for good. Built to: yes, any body the named ones do not
  use (`_pick_body` in `homectl/island.py`).


## BUILD T021, 2026-10-07 08:20
Outcome: Your Smiski is one of the 50 on the TV. It lives in your house and wears your outfit, and it walks to a place, sits at the end of the pier, hides behind its house and peeks out, goes indoors, or waves at the end of the pier and is gone. With no message the town is the screensaver it was.
Proof:
- `life_check.mjs 600`: "198 of 198 orders reached; a way behind 22 of 22 homes", nothing wrong. It drives a skater's, a Link's and two folks' bodies through every state from each home.
- Broken on purpose in a scratch copy (hide walks straight to the back of the house): the check says 655 things wrong.
- `map_check.mjs`: all clear. `bench.sh 200 2`: 3.4 ms a frame (bar: 8), the town's life 0.2 ms.
- Pictures looked at: walk (at the fountain), pier (sits alone at the end; the first try had three Smiskis on one spot, fixed by taking the town's own pier seats), hide (peeks out behind the mushroom house), home and ferry (out of sight). Kept: `shots/tv-pier.jpg`, `shots/tv-hide.jpg`.
- Whole suite: 2854 ran, 3 failed. Two are the known ones. `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` passed alone (14 of 14), and it does not touch the town.
Files: design/village/game.js, design/village/life.js (`drive`, `HIDE_WAYS`, `PIER_SPOTS`), design/village/folk.js, design/village/theme.html, design/village/build_theme.py, design/village/life_check.mjs
Commit: 8092280
For the next session:
- To photograph your Smiski, open the built page with `?skip=150&spin=0&keep&island=<JSON>` in Playwright (real Chrome, `--use-angle=metal`), call `window.town.tick(0)`, and project `window.town.life.folk[body]` with `window.town.view.camera` to find it. The default view keeps the pier's end at the bottom edge; T024's close camera is what will frame it well.
- A helmet or a board shows only in the `ride` pose (`PACKS` in `plan.js`), so a walker in `["helmet"]` looks bare. T027 owns that.
- `practise` and `out` are plain walks for now. T025 gives them acts.

## BUILD T022, 2026-10-07 08:30
Outcome: The named Smiskis keep to their places on the TV: Mochi at the market, Captain Nori by the lighthouse, Wasabi at the square, Kabu by his field, Pico and Poco at the playground, Mayor Dango with the two guards at the hall, Old Yuzu at the hut, Luna at the tower, Rail on the court. Tofu is off the island until the message gives it a place. Neko the cat is split off as T022b.
Proof:
- `life_check.mjs 600`: each one on foot is near its point 590 to 600 of 600 s; Tofu hidden before it arrives and on its beach after; nothing wrong.
- Broken on purpose in a scratch copy: no keeping, and the check names six who wander off (Mochi 58 of 600 s); no own step, and it says "pico and poco stood in one spot for 28 of 600 s". The first picture had shown that pile-up.
- `map_check`: all clear. `bench.sh 200 2`: 2.7 to 3.8 ms a frame.
- Pictures looked at (`shots/tv-named.jpg`): Mochi, Nori, Rail, Wasabi, Kabu, Pico, Poco found at their places; the hall three in a retake from above. Yuzu and Luna are off the frame or behind the slope at every angle I tried: FT001, after T024's close camera.
- Whole suite: 2854 ran, 3 failed, the same three as T021 (the clock test passed alone).
Files: design/village/life.js (`keep`, `keepPlan`, `release`), design/village/game.js, design/village/life_check.mjs
Commit: aaac5b6
For the next session:
- The message's `named` is now `{id: {body, at}}` (HOW.md). T026 must build it from `cast.json` and `places.json` in `homectl/island.py`, with `at: null` for Tofu before week 17.
- The full suite failed `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` twice in a row here, and it passed alone each time. It touches no town file.
