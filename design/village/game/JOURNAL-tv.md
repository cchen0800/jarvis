# The journal of the TV lane

Every session of the TV lane adds one block at the end. The main lane's
journal is `JOURNAL.md`, and the story lane's is `JOURNAL-story.md`.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to.

- Your Smiski can be any of the town's 50, a skater or a Link too, and it
  leaves that life for good. Built to: yes, any body the named ones do not
  use (`_pick_body` in `homectl/island.py`).
- The island on the TV draws 30 pictures a second, not 60, to keep the TV's work low. Built to: 30, and the plan's "20 ms apart" is checked as "1.2 beats apart" (40 ms).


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

## BUILD T023, 2026-10-07 08:44
Outcome: Your Smiski has its name over its head on the TV, in a small cream box with the Smiski green. A named one (Mochi, Rail, Sir Lin) shows its name only when the camera comes close. Nobody in a house has a name, and two names never lie on one another: yours first, then the nearest.
Proof:
- 4K picture looked at, close (zoom 3.5): Pip, Mochi, Rail, Sir Lin over their heads, no overlap. The capitals of "Mochi" and "Rail" measure 44 TV dots (bar: 28). Far view: only "Pip". Kept: `shots/tv-names.jpg`.
- The first close picture had Mayor Dango's name over both guards' and Wasabi's over Pip's. That made the rule that drops a name which would cover another.
- `life_check.mjs 600`: nothing wrong. Its new part fails on the old `game.js` (no `NAMES`), and with the hidden rule broken in a scratch copy it says "a name shows over a Smiski in its house".
- `map_check`: all clear. `bench.sh 200 2`: 3 ms a frame (no message, so no name).
- Whole suite: 2854 ran, 2 failed: `test_a_stream_that_throws_stops_asking` (known) and `test_the_script_and_style_are_served` (no `.env`: the empty token is a zero byte, and a font holds one). Neither touches the town.
Files: design/village/game.js (`NAMES`, `labels`, `makeTags`), design/village/theme.html (`where`, `.sk-name`), design/village/life_check.mjs
Commit: 04d0ceb
For the next session:
- The message now carries `name` on each named one (HOW.md). T026 must put `cast.json`'s `name` in it, or no named one has a name.
- A name that loses to a nearer one can blink in and out while two Smiskis pass. Not seen in a picture, only reasoned. If T028 sees it, keep a shown name a second longer.
- The picture script is in this block's place in HOW.md ("To measure"). Run it with Playwright from `~/.claude/skills/qa/scripts/x.js`, `channel: 'chrome'`, `--use-angle=metal`. In `theme.html`, `show(name, fade)` has a parameter called `name`: do not call a helper `name` there (it broke the page once).

## BUILD T024 (split only), 2026-10-07 08:48
Outcome: Nothing new on screen. T024 is split in the list: the camera's flight in, stay and way back stay T024, and the line of text is T024b.
Proof: none needed; the list only.
Files: design/village/game/BACKLOG.md
Commit: 7d9971a
For the next session: Node cannot import `orbit.js` (no `three`), so a check of the camera's path needs its math outside `orbit.js`, or a Chrome run. A `find` must act only when its `n` is new, like `scene`.

## BUILD T024, 2026-10-07 09:05
Outcome: Find works on the TV. A new `find` flies the camera down to your Smiski in 2.5 seconds, stays 15 seconds close enough that it is a fifth of the picture, follows it as it walks, then flies back up to the slow circle. With no message the view circles as before.
Proof:
- `life_check.mjs 600`: "close camera: 300 flights, 14 from the Smiski, a house in the way 0.7% of the stay", nothing wrong. It finds all 50 Smiskis from six places round the circle while the town lives: never under the ground or in a house, 15 s close, the aim on the feet, and Find acts once per counter and never with no message. Without the change the check cannot even load (`close.js` is new).
- Broken on purpose (`var/tmp/broke.mjs`, no rise over roofs): 2 of 300 flights go into a house or the ground. An earlier version that turned round a house instead of rising failed the check 119 times; that is why it rises.
- Pictures looked at, 3840 by 2160: the way in (over the square), the stay (Pip in the middle, name over its head, twice as it walks), the way out (half way up), and the circle after (as before). The first stay picture was half white: the camera cut away everything nearer than 20 units. Fixed by a near limit of a quarter of the distance while close. Kept: `shots/tv-find-in.jpg`, `tv-find-stay.jpg`, `tv-find-out.jpg`.
- `map_check`: all clear. `bench.sh 200 2`: 2.8 ms a frame, 3.7 at the 95th (bar: 8), with no message, so no flight.
- Whole suite: 2901 ran, 3 failed, the same three as T021 to T023 (`test_a_stream_that_throws_stops_asking`, the clock test, `test_the_script_and_style_are_served`). None touches the town.
Files: design/village/close.js (new part, before orbit), design/village/orbit.js (`find`, `busy`), design/village/game.js (`find`, `spot`), design/village/theme.html (`seek`), design/village/build_theme.py (PARTS), design/village/life_check.mjs
Commit: d73ee22
For the next session:
- T024b (the line) can read `view.busy()` and `closeK` for when to show and fade it. The line is in the `scene`/`find` message's `line`; `game.js` does not keep it yet.
- T025 starts a scene's close camera with the same `view.find(() => play.spot(body))`. For two Smiskis, aim at the point between them: `makeClose` takes any spot function.
- In the drawn look, the inked picture is drawn every frame for the 20 s of a flight. `bench.sh` does not measure that; T028 should watch it on a TV look.
- A Smiski in its own doorway is under its roof from every side, so "a house in the way" is never 0.

## BUILD T024b, 2026-10-07 09:11
Outcome: While the close camera is on your Smiski, the find's line sits at the bottom of the TV in a cream box with green letters, like the names. It comes in as the camera arrives and goes as it leaves.
Proof:
- 4K pictures looked at: the stay ("Pip waved at the fountain and nobody waved back.", small letters about 35 TV dots, capitals about 54; bar: 28), the way in (no line), and the circle after (no line). The first way-in picture had the line half see-through over the lamp posts; it now fades in over the last 15% of the flight only. Kept: `shots/tv-find-line.jpg`.
- `life_check.mjs 600`: nothing wrong. New lines: a find with no line has '', a long line is kept and cut to 70 letters, and the font meets 28 TV dots. They fail on d73ee22 (`find()` returned only the body, `LINE` did not exist).
- `map_check`: all clear. `bench.sh 200 2`: 2.5 ms a frame (bar: 8).
- Whole suite: 2901 ran, 3 failed, the same three as T024. None touches the town.
Files: design/village/game.js (`LINE`, `find()` gives `{body, line}`), design/village/close.js (`p.k`), design/village/orbit.js (`closeness`), design/village/theme.html (`said`, `sayLine`, `.sk-line`), design/village/life_check.mjs
Commit: 267cc4f
For the next session:
- T025 sets the same box from a `scene`'s `line`. Keep one box (`said` in `theme.html`); a scene that arrives during a find should replace the text and start its own flight.
- A line longer than about 60 letters runs wide on the TV. The story check should hold TV lines to 60; that is for the story lane to judge.

## WRAP none, 2026-10-07 09:32
Outcome: The report for Chris on this run of the TV lane is written: six items landed, nothing thrown out, nothing pushed.
Proof: every hash in the report is in `git log`; the five pictures it names are in `shots/`.
Files: design/village/game/reports/2026-10-07-0806-tv.md, design/village/game/JOURNAL-tv.md
Commit: this one
For the next session: T026 is the step that lets Chris see his Smiski on a real screen without a test page. Until it lands, every TV item is proven by pictures only.

## BUILD T022b, 2026-10-07 10:05
Outcome: Neko, a small ginger cat, lives in the square on the TV. It walks round the fountain with its tail up, sits, washes a paw, naps as a loaf, and hops up on the back of the fountain's rim to sit there.
Proof:
- `life_check.mjs 600`: nothing wrong. Neko walked 89 units, on the rim 24% of the time; walk, sit, wash and nap all seen. New checks: Neko stays in the square, never in the fountain's water or wall, sits on the rim only at the back (no seat there), stops only at the back half of its ring, and one seed gives one cat. On the old `life.js` the check says "the town has no cat". With the back-only rule switched off it says "Neko stops at the front of the fountain".
- The first pictures showed a Smiski walking over the napping cat: the Smiskis cross the ring at the front on the way to the rim's seats. That made the back-only rule.
- Pictures looked at, 3840 by 2160, the camera flown close to the cat from its side: walking (kept: `shots/tv-neko.jpg`), napping, sitting on the rim, washing. One rim picture had Neko hidden behind a Link and was not kept.
- `map_check`: all clear. `bench.sh 200 2`: 2.6 ms a frame, 4.6 at the 95th (bar: 8).
- Whole suite: 2901 ran, 2 failed: `test_a_stream_that_throws_stops_asking` and `test_the_script_and_style_are_served`, the same known two. Neither touches the town.
Files: design/village/cat.js (new part, before life), design/village/life.js (`life.cat`), design/village/folk.js (`makeNeko`, `CAT_POSES`), design/village/life_check.mjs, design/village/build_theme.py (PARTS)
Commit: 68f3090
For the next session:
- To film Neko: `t.view.set({turn: cat.where().a * 180 / Math.PI, hold: 999}); t.view.find(() => [cat.show.x, cat.show.y, cat.show.z])`, then `t.tick(1/30)` 120 times. Camera turn and the cat's angle use the same degrees, so this puts the camera on the cat's side.
- Nobody steps round Neko. A Smiski walking a long way round the square can still pass through it for a moment while it walks the front. If T028 sees it, make the cat wait.
- Neko on a head (the bible's joke, week 24) needs T025's scenes: `cat.js` would take a "sit on body N" order like `life.keep`.

## BUILD FT001, 2026-10-07 10:08
Outcome: Two pictures show Old Yuzu and Luna at their places, made with the close camera: Old Yuzu on the steps at the hut's door with the name over the head, Luna asleep on the grass at the tower's foot.
Proof: 3840 by 2160 pictures looked at (`shots/tv-yuzu-hut.jpg`, `shots/tv-luna-tower.jpg`), made with `?island=` naming body 21 at `h4` and body 26 at `x2`, then `view.find` on each body. The camera sits almost straight over both, because roofs stand near each place and it rises over them (T024's rule).
Files: design/village/game/shots/tv-yuzu-hut.jpg, design/village/game/shots/tv-luna-tower.jpg, design/village/game/BACKLOG.md (FT002)
Commit: 1a721c7
For the next session: FT002 is new: Luna, sitting and seen from above, is under `NAMES.close` and has no name. A fix could measure the figure from its head to its feet along the screen, or give a named one a name whenever the close camera is on it. The script was a copy of the Neko one (block above) with `view.find` on `life.folk[body].show`.

## BUILD FT002, 2026-10-07 10:20
Outcome: Luna, asleep by the tower and seen from straight above by the close camera, now has the name over the head. A named one's name shows when its figure looks big on the screen in any direction, not only up and down.
Proof:
- `life_check.mjs 600`: nothing wrong. New case: a camera straight over the town, close, shows Mochi's name; far, shows none. On the old rule it said: close up from straight above Mochi's name should show: "".
- 4K picture looked at: Luna at the tower with "Luna" over the head (`shots/tv-luna-tower.jpg`, replaced).
- `map_check`: all clear. `bench.sh 200 2`: 2.7 ms a frame, 6.2 at the 95th (bar: 8).
- Whole suite: 2901 ran, 2 failed, the same known two.
Files: design/village/game.js (`labels`), design/village/life_check.mjs, design/village/game/HOW.md
Commit: 1a0bc10
For the next session: the flat length counts a little more than the height from the circling camera (about 8% at its tilt), so a named one may show its name a little further out than before. T028 should judge that from the couch.

## WRAP none, 2026-10-07 10:36
Outcome: The report for Chris on this run of the TV lane is written: three items landed (Neko, the Yuzu and Luna pictures, names from above), nothing thrown out, nothing pushed.
Proof: every hash in the report is in `git log 04d3072..HEAD`; the three pictures it names are in `shots/`.
Files: design/village/game/reports/2026-10-07-0949-tv.md, design/village/game/JOURNAL-tv.md
Commit: this one
For the next session: the lane's next items are T074 to T076 (smooth camera, walks, frame rate). T025 and T026 belong to the main lane now.

## BUILD T074, 2026-10-07 11:40
Outcome: The island's camera on the TV never jumps now. A drag or a pinch from the phone, the return to the circle after let go, and a find all speed up and slow down gently. Before, each look from the phone (10 a second) snapped the camera, so a drag looked like a stutter.
Proof:
- New check `node design/village/camera_check.mjs`: films the built theme 78 at 30 frames a second in a hidden Chrome through a circle, a drag, a pinch, a let go and a find. Real page: all clear, worst frame 2.7 times the one before (bar: 3), find in and out 2.5 s each, ending at 0.2% and 1% of top speed. Page before this change: 52 times at every look of the drag, and the find's way back stopped hard (14% of top speed). Scratch copy with the ease turned off: 10 and 25 times. Scratch copy with an unsmoothed find: 17 times, a fast start and a hard stop.
- `map_check`: all clear. `life_check.mjs 600`: nothing wrong (the close camera's 300 flights still pass). `bench.sh 200 2`: 4.2 ms a frame, 5.0 at the 95th (bar: 8).
- Picture of the built page at 1920 by 1080 looked at: the island draws as before.
- Whole suite: 2942 ran, 2 failed, the same known two.
Files: design/village/orbit.js (`EASE`, `follow`, `view.goal`, `set({now})`), design/village/close.js (`closeK` ease), design/village/camera_check.mjs (new), design/village/game/HOW.md ("The camera eases")
Commit: f02da59
For the next session:
- Anything that used `view.set` to place the camera for a picture now glides there. Add `now: true` for an instant move, or tick a few seconds.
- The check runs on theme 78. The app page's `livingroom/public/games/island.js` is built from the same `orbit.js` and `close.js` and gets its messages through the same window listener (`app.js`), so the film holds for it too.
- T074b (the fly's 0.8 to 2 s) waits for T029. Its id is outside this lane's pattern, so the main lane takes it with T029.
- In this loop a new shell check asked for approval on each run; a `node` check did not. Write new checks as `.mjs`.

## BUILD T075, 2026-10-07 11:50
Outcome: The town already walked clean, and now a check keeps it so: `life_check.mjs` fails any Smiski that pops across the screen in one frame, or whose legs turn faster or slower than it moves.
Proof:
- `life_check.mjs 600`: nothing wrong. The town at 30 steps a second: biggest move in one frame 0.17 (bar 0.4), legs and ground at most 6.8% apart over a second (bar 15%). A player's town at 15 steps: 0.32 and 14.3%.
- Scratch copies: a sitter moved by 1 now and then fails ("Smiski 44 pops 1.00 in one frame"); legs that turn 25% slow fail ("walks 0.79 a second on feet that show 0.59"). A copy with the walk's stride cut to 0.45 passes, because the check reads the same stride the legs use. That is FT003, new.
- `map_check`: all clear. `camera_check`: all clear. `bench.sh 200 2`: 2.7 ms a frame, 4.2 at the 95th (one run while the suite ran gave 17.4 at the 95th; the run after gave 4.2).
- Whole suite: 2942 ran, 2 failed, the same known two.
Files: design/village/life_check.mjs (`watchWalks`), design/village/life.js (`GAITS` exported), design/village/game/HOW.md ("A walk looks smooth")
Commit: 863b92b
For the next session:
- T031 (steering) must run its steered Smiski through `watchWalks` too. The item says so now.
- The 14% cases in the player's town are a walker whose legs run ahead of the ground for about a second. Look at one in a film before you call it a fault: it is inside the bar.
- T076 is next in this lane: the frame rate while you steer and look. Steering is not built, so it can measure the camera moving and the 50 walking, and leave the steer part with T031.

## BUILD T076, 2026-10-07 12:41
Outcome: The island app on the TV keeps its beat of 30 pictures a second while the phone drags, pinches, lets go and finds, with the 50 walking. A new check times every frame in real time and fails if a frame works too long or comes late.
Proof:
- `node design/village/frame_check.mjs` on the built app page, 3840 by 2160, hidden Chrome, 31 s, about 930 frames: work 1.7 to 2.7 ms in the middle frame (bar: 8), 4.6 to 4.8 at the 95th; 98.2 to 100% of frames within 40 ms of the one before (bar: 95%). The drag moves the camera 161.
- Scratch copies: 12 ms added to each frame fails ("a frame works 14.2 ms"); a 60 ms stall on one frame in ten fails ("91.8% of frames come within 40 ms"). A 30 ms stall on 12% of frames still passes, because it does not miss the beat.
- `bench.sh 200 2`: 2.5 ms a frame, 3.6 at the 95th (bar: 8). `map_check`: all clear. `camera_check`: all clear.
- Whole suite: 2948 ran, 3 failed: the known two, and `test_the_script_and_style_are_served`, which fails in any worktree with no `.env` (an empty token makes it look for a zero byte in a font). My commit touches no served file.
Files: design/village/frame_check.mjs (new), design/village/game/HOW.md ("The frame rate holds"), design/village/game/BACKLOG.md (T031 note)
Commit: 9ded4d9
For the next session:
- The plan says "95% of frames 20 ms apart". The island draws 30 a second on purpose (`Frame.fps = 30` in theme.html), so 20 ms can never hold. The check uses the same rule in beats: 1.2 beats, 40 ms. The question is under "For Chris".
- The check serves `livingroom/public` itself through Playwright's `page.route`, so it needs no pretend room. Pass a scratch `island.js` as the argument to test a broken copy.
- T031 must send `steer` through `frame_check.mjs` too; the item says so now.

## BUILD FT003, 2026-10-07 15:45
Outcome: The island's check now fails a walk, a lug or a march whose step is longer or shorter than the drawn legs reach, so a Smiski cannot glide or shuffle against its own feet.
Proof:
- `life_check.mjs 60`: nothing wrong; stride over the drawn legs: walk 1.06, lug 0.94, march 1.03 (bar: within 0.15).
- Scratch copies: walk stride 0.45 fails ("a walk turn covers 0.45 but the drawn legs reach 0.59"); walk stride 0.81 fails the same way.
- The 600 s run, `map_check` and the whole suite were still running at the hard stop. This commit changes only the check and the docs, no page and no rule.
Files: design/village/life_check.mjs (`feetApart`, `drawn`), design/village/game/HOW.md ("A walk looks smooth"), design/village/game/BACKLOG.md (FT003 split, FT003b new)
Commit: see the list's FT003 line
For the next session:
- The three earlier tries most likely died on `baked.js`: it is one 3.5 MB line, and a grep that matches it fills the session. Exclude it from every grep.
- FT003b: run (0.8, 1.37 of the drawn reach) and sweep (0.42, 0.72) are outside 15% today. Look at a film of each before picking a band.
- After the commit: `life_check.mjs 600` nothing wrong (walk 1.06, lug 0.94, march 1.03); `map_check` all clear; whole suite 2954 ran, 3 failed, the same three as T076 (the known two, and the served-script test that fails with no `.env`).

## BUILD T031b, 2026-10-07 16:40
Outcome: The phone's island face has a round stick left of Today. Push it and the phone sends `steer` with the way you push, at most ten a second, and a let go when the thumb lifts. The TV does nothing with it yet: that is T031.
Proof:
- `node tools/remote_rpa.mjs --only games --port 18163`: all 156 checks passed at 390, 375 and 320 wide. Each of four pushes (right, left, up, down) ends on a steer within 0.02 of that way, sends at most 10 a second, ends with a let go, and sends no look or fly. The drag, pinch and map checks still pass with the stick there.
- Without the stick the new checks fail (no `#island-stick` to find). The first try made the pad 134 px high at 320 by 568, under the bar of 160; a 72 px stick on a phone under 640 px high gives 166.
- Pictures at 375 (thumb held up and right) and 320 looked at: the knob follows the thumb, nothing overlaps. Saved as `shots/phone-stick-375.jpg`.
- Whole suite: 2954 ran, 4 failed. The known three, and `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` and `test_it_sees_a_change_nobody_pressed...`, which both pass when run alone (54 tests, OK). They are timing tests and touch none of my files.
Files: web/remote.js (`stickAt`, `stickHeld` in `islandSend`), web/remote.html, web/remote.css (`.island-stick`), tools/remote_rpa.mjs, design/village/game/HOW.md ("The stick")
Commit: ea7ee5d
For the next session:
- The pretend room answers each island press with "This room has no island." in a toast (seen in the 375 picture). It is the dev room, not the stick; the drag shows it too.
- Steer and look share one timer, and one let go ends both. If T031 needs the stick's let go apart from the camera's, the door needs a new key.
- The rpa run needs `--port` away from 18149 if another lane runs it at the same time.

## BUILD T074b, 2026-10-07 22:08
Outcome: The camera check now films a fly to five places on the phone's map, and the way back to the circle. A fly that is too quick, too slow, or that sets off or stops hard now fails the check. The real fly passes: 1.8 s each way, soft at both ends.
Proof:
- `node design/village/camera_check.mjs`: all clear, 2742 frames. To c4, j3, x2, o2, t2: 1.8 s each, first and last frames at most 0.3% of the top speed; back from t2: 1.8 s, last frame 2%. Worst frame 2.7 times the one before (the drag, as before).
- Scratch copies of the built page (`var/tmp/break_fly.py`): a 0.3 s fly fails ("takes 0.30 s", 21 times the frame before); a 3 s fly fails ("takes 3.03 s"), and passed the check before this change; a fly with no ease fails ("sets off fast", "stops hard").
- No page changed, so no new picture; the fly itself is in `shots/tv-map-fly.jpg` from T029.
- Whole suite: 2955 ran, 2 failed, the known two (the wake test and the served-script test with no `.env`).
Files: design/village/camera_check.mjs, design/village/game/HOW.md ("The fly")
Commit: 6d2ce06
For the next session:
- Four of the five flies set off from a place, not the circle (each is sent 3 s after the one before arrived), so the check covers a second tap mid-visit too.
- `find` and `fly` share `closeK`'s ease in `close.js`; the way back after a hand uses `makeBack`'s own smoothstep, which this check does not film (a drag after a fly is `tests.test_island_fly`).
- T077 is next in this lane: it needs the TV page to note the time it took each message. Not started.

## BUILD T077, 2026-10-07 22:40
Outcome: A tap on the phone's island map or a drag on its pad reaches the TV page in about 6 to 12 ms in the middle. A new tool runs the whole chain, phone page to server to TV page, and fails when touches get slow.
Proof:
- `node tools/island_touch.mjs --port 18162`, 30 taps and 30 drags, two runs. First: middle 12.4 ms, 95% 74.7 ms, worst 125.6 ms. Second: middle 5.8 ms, 95% 36.7 ms, worst 191.4 ms. Bar: 60 and 120. Both all clear.
- Scratch copies of the TV page: each message taken 100 ms late fails ("half the touches take 107.0 ms", exit 1). With the new note taken out (the change undone), every touch fails ("never reached the TV", exit 1).
- `map_check` all clear; `frame_check` all clear (work 2.8 ms, 100% on the beat); `camera_check` all clear. `bench.sh 200 2`: first run 23.8 ms at the 95th, the second 6.3 (bar 8). Theme 78's page did not change, so the first run was the laptop.
- Whole suite: 2955 ran, 3 failed. The known two, and the clock test in `test_the_big_clock_grows_out_of_the_small_one`, which times `tvos/standby.js` (not touched) and failed the same way in T031b.
- No picture: nothing a person sees changed.
Files: design/village/app.js (`window.island.took`), livingroom/public/games/island.js (built), tools/island_touch.mjs (new), design/village/game/HOW.md ("A touch is timed")
Commit: fbbb19f
For the next session:
- The tool plays the part of BurseStage with a Playwright `evaluate`. The real app's `evaluateJavaScript` and the network to the Mini are not in the number.
- The tail is uneven (worst 126 and 191 ms in two runs, each one touch). The 95th sits well under the bar. If it creeps up, look first at the TV page's frame holding up `take`, then at `IslandDoor.GAP`.
- The phone in the pretend room opens on the "off" face, and the stage keeps the island up between runs. The tool handles both.

## WRAP none, 2026-10-07 22:45
Outcome: The report for Chris on this run's TV lane is written: the phone's stick, the fly check and the touch check.
Proof: The report lists the lane's three commits of this run (ea7ee5d, 6d2ce06, fbbb19f), each checked against its journal block and the list. No code changed.
Files: design/village/game/reports/2026-10-07-1621-tv.md
Commit: this one
For the next session: The lane has no item left. T025 and T026 are the next TV items, and both are main lane items until the runner gives them to this lane.
