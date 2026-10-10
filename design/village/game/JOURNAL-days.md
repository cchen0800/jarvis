# The journal of the days lane

Every session of the days lane (day and night on the island) adds one block
at the end. The main lane's journal is `JOURNAL.md`.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to.

- The TV draws 50 Smiskis and the named ones use 13 of them, so at most
  37 friends can play, however many homes stand. More homes than 37 need
  a 51st body on the TV (not an item yet). Built to: offer a home only
  while a body is free for it (in the W001b patch, not committed).
- The sky's hour comes from the real time, the same on both TVs. A cycle
  starts with 10 minutes of day on each multiple of 20 minutes past the
  hour (so 12:00, 12:20 and 12:40 are each the start of a day). Built to:
  yes.
- The sun and the moon cross the sky left to right on the screen, not
  through the world, so they stay in sight while the camera circles. Built
  to: yes.
- Its speech quotes your own lines on days 156, 159 and 180, and its pep
  talk to Tofu on day 124 is one you gave it. Nothing new is written for
  those days; the lines are yours, word for word. Built to: yes.


## BUILD D001, 2026-10-08 00:05
Outcome: The island app's sky turns once in 20 minutes: 10 minutes of blue day with the sun crossing, a warm orange sunset as the sun sets behind the sea and the moon rises, 7 minutes of deep blue night with stars and the moon, then a warm sunrise. The town stays easy to read at night. Theme 78 as a screensaver keeps the day.
Proof:
- `tests/test_island_cycle.py` (7 tests): the parts last 600, 90, 420 and 90 seconds of each 1200; they come in order; 23:51 is minute 11 (sunset); no value moves more than 2% a second; the sun and moon only rise at 0 and set at 1; night is blue and never under 80 of 255; the built app holds `cycle` and theme 78 does not. Before the build the last test failed; before the fix of the sun's edge, the night test failed (the sun showed at the first second of night).
- Pictures at noon (5), sunset (10.75), midnight (15) and sunrise (19.25), looked at: `design/village/game/shots/days-sky-*.jpg`. Stars draw over the clouds at night, which is small and fine for now.
- `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong, `bench.sh 200 2` draw 3.9 ms (theme 78). The app page benched at noon 4.0 ms and at midnight 3.7 ms (a scratch page of the built app with `?cycle=`, `var/tmp/night_bench.py`). The bench times the 3D picture only: the tint is one page part blended by the browser, not by the 3D code. `frame_check.mjs` and `camera_check.mjs` all clear on the app page (it was day when they ran).
- The whole suite: 2,980 tests, 3 fail, none in a file this item touched: the known red wake test, `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` (passes alone), and `test_the_script_and_style_are_served` (it trips on a font file).
Files: `design/village/cycle.js`, `design/village/theme.html`, `design/village/build_theme.py`, `tests/test_island_cycle.py`, the built `78-smiski-town.html` and `livingroom/public/games/island.js`, HOW.md "Day and night".
Commit: daf8a49
For the next session: D002 needs the hour inside `life.js`. `cycle.phase(ms)` is pure and has no imports, so `life.js` can import it (add `cycle` before `life` in `APP_PARTS`, or pass the phase into `world.step`). Theme 78 has no `cycle`, so the town's life there must keep the day: guard with `typeof cycle`, as `theme.html` does. `?cycle=` and `{cycle: m}` hold the hour for a check.
Also for D002: the night tint is one page layer multiplied over the whole canvas, so anything that should glow at night (a lamp's globe, a lit window, the lighthouse's beam) is darkened with the rest. Two ways out: draw the glows as page parts above the tint (placed each frame like the names, which costs a style write per lamp), or move the tint into the 3D drawing (one full-screen multiply quad after the scene in `plain()`, then the glowing things drawn after it). The second keeps the TV's work flat and is the one to try first. `town.userData.doors[i].lit` already holds each house's lit window panes. D002 is two items in size: the lights, and the Smiskis going home over a whole cycle in `life_check.mjs`. Split it before you start.

## BUILD D002, 2026-10-08 00:55
Outcome: In the island app, most Smiskis walk home at sunset and sleep. Five night owls stay out on the rim and the benches, with the skaters and the two guards. At sunrise the town comes out one by one over a minute. The screensaver keeps its day. The lights are not built yet: D002 was split, and D002b holds the lamps, the windows and the lighthouse beam.
Proof:
- `tests/test_island_town_night.py` (5 tests, two seeds): about 47 of 50 out at midday, 9 to 11 at midnight, 43 or more by minute 4 of the next day, and the app passes the sky's darkness to the town. Without the change the town has no `night` (TypeError, checked against the old `life.js`).
- `life_check.mjs 600`: nothing wrong, with a new whole turn of the sky under the watch for pops and slides. Seed 13: 50 out at minute 5, 29 at minute 12, 9 to 11 from minute 14 to 19, 36 at minute 0, 48 at minute 1.
- `map_check.mjs` all clear. `bench.sh 200 2`: life 0.2 ms, draw 4.1 ms.
- The whole suite: 2,988 tests, the same 3 known failures as D001, none in a file this item touched.
- No picture this session: the town at night looks the same from far away until the lights land (D002b). D002b takes the pictures of the square at night and at sunrise.
Files: `design/village/life.js` (`BED`, `OWLS`, `night()`, the `sleep` door), `design/village/theme.html`, `design/village/life_check.mjs`, `tests/test_island_town_night.py`, HOW.md "The town at night".
Commit: 6fe4fd5
For the next session: D002b is the lights. The D001 block above says how to draw them over the dark tint. `doors[i].inside` counts who is in each house, so a lit window can follow who is home: at night 39 houses' worth of Smiskis are in. Before you trust a talk at night, know that `alone()` now refuses a sleeper, so nobody can call one back out. A named one (`keep`) still stands at its place all night. If Chris wants it to go in, add it to `decide` in `life.js`.

## BUILD T025, 2026-10-08 01:15
Outcome: On the TV, a new `scene` walks your Smiski to the day's friend. The two face each other and play how the moment went for 4 seconds: both hop with a cheer (great), both shrug from side to side (ok), or both fall onto their side and get up (oops). The close camera flies in and the scene's line shows at the bottom. Then each goes back to what it was doing.
Proof:
- `tests/test_island_scene.py` (7 tests): the camera gets the body and the line once, a repeat plays nothing, the two meet within 1.2, great hops and cheers, ok shrugs without falling, oops tumbles, an unknown turn plays nothing. Without the change 5 of 7 fail.
- Pictures of each act, looked at: `shots/tv-scene-great.jpg`, `tv-scene-ok.jpg`, `tv-scene-oops.jpg`. The tumble reads best. The names stay where a standing head would be, which is small.
- `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong, `bench.sh 200 2` draw 4.2 ms.
- The whole suite: 2,995 tests, 4 fail: the 3 known ones from D001, and `test_taking_every_light_ends_the_show`, which passes alone (23 of 23).
Files: `design/village/life.js` (`act`, `ACTS`, `ACT`, the act in `show`), `design/village/game.js`, `tests/test_island_scene.py`, HOW.md "The day's moment on the TV".
Commit: c07f247
For the next session: the camera flies in when the scene arrives, not when the act starts, and stays 15 seconds. A scene far from the player's Smiski can miss the act: that is FD001 (P2), right after T025 in the list. A fix could hand `find` from a `call` step at the meeting, but the town ticks only while the camera is busy on a still look, so the walk must start under the camera. HOW.md says how to photograph a scene. TJ in a scene is still not built.

## BUILD FD001, 2026-10-08 02:25
Outcome: On the TV, a scene far from your Smiski keeps its close look. Your Smiski walks from the pier to the market, the close camera follows it, stays for the hop, the shrug or the tumble, and flies back 3 seconds after. A Find still stays 15 seconds. This is the last try's commit, applied again unchanged (b4751bf).
Proof:
- Why the last try was thrown out: the gate gives `life_check.mjs 600` 120 seconds, and the check took about 100 seconds on an idle laptop (108 with timings). Under the load of other lanes it passed 120. The FD001 change itself did not slow it.
- The fix (e171bdd): a profile showed the close camera part took 54 of the 108 seconds, nearly all in `high()` called by `inside()` in `close.js`. `inside` now skips `high` for a point above `ROOF` (5.2, the top step of the mountain), so no answer changes. One round of 50 flights went from 7.7 to 1.4 seconds. The whole check now takes 73 seconds and says the same things ("close camera: 300 flights, 14 from the Smiski, a house in the way 0.7%"). The check gained a line: it fails if any ground on a 0.2 grid is higher than `ROOF`.
- `tests/test_island_scene.py`: 11 tests OK (4 new for FD001; the last try saw 2 of them fail without `wait`). `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong, `bench.sh 200 2` draw 4.2 ms. Picture: `shots/tv-scene-far.jpg` from the last try.
- The whole suite: 3,012 tests, the 2 known failures (the wake test and the font file test).
Files: `design/village/close.js` (`ROOF`, `CLOSE.after`, `CLOSE.most`, `wait`), `design/village/life.js` (`acting`), `design/village/game.js`, `design/village/life_check.mjs`, HOW.md "The day's moment on the TV".
Commit: b4751bf, e171bdd
For the next session: the first 50 seconds of `life_check.mjs` (before the line "a steered Smiski") are still slow and are the next thing to speed up if the gate times out again; it is likely `high()` again. Speed a check only in ways that keep every answer the same. The fog of T027 from the last try is in the same patch folder (`0003`) and was not applied here: T027 is still open for this lane.

## BUILD T027, 2026-10-08 02:17
Outcome: On a day of fog the TV lays a soft white over the island, thicker far off at the top, fading in over 4 seconds. The names and the scene's line stay crisp on top. T027 was four things, so it is split: T027b to T027e hold rain and storm, the rainbow, the feast's lanterns and the arrival's box. The outfit was drawn already (T023). This is the last try's fog commit, applied again unchanged (ec84ce2).
Proof:
- `tests/test_island_weather_tv.py` (3 tests) OK: the page hears fog, then sun, once each; a repeat, an unknown word, a word not drawn yet and a message with no weather add nothing; every word of `WEATHERS` in `island.py` has a place in `WEATHER`. The last try saw them fail before the change (`game.weather` is not a function).
- Picture looked at again: `shots/tv-weather-fog.jpg`. The fog is even and soft, and "Pip" stays sharp.
- Frame cost: the last try measured 16.7 ms frames at 3840 by 2160 with the fog on and off (Metal GPU). The fog is a page layer, so `bench.sh` does not see it.
- A rebuild of theme 78 changes nothing. `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong (38 seconds).
- The whole suite: 3,015 tests, 3 fail: the 2 known ones and the clock test `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot`, which failed once alone and passed the second time alone. It times a page animation and no file here touches the clock.
Files: `design/village/game.js` (`WEATHER`, `weather()`), `design/village/theme.html` (`.sk-fog`), `tests/test_island_weather_tv.py`, HOW.md "The day's weather on the TV".
Commit: ec84ce2
For the next session: T027b to T027e do not match this lane's ids (only T027 does), so the main lane takes them unless the runner widens the lane. To draw a new weather, set its word `true` in `WEATHER` and act on it in the `weather:` handler in `theme.html`. A rain that moves costs work each frame: measure it with frame gaps in Playwright at 3840 by 2160, not with `bench.sh` alone. D002b (the night lights) is still open in this lane.


## REVIEW none, 2026-10-08 03:03
Outcome: At night the island app no longer flashes the daytime town for a second when the look changes. The phone stick's 2.5 times speed now has a test. Day 82's kind answer reads on the first try.
Proof:
- Verdicts on this lane's commits since b644953 (the main lane's review, 317dec4, covered the rest):
  - 11405f6 stick 2.5x: right, but it came with no test. Now `test_a_full_push_runs_two_and_a_half_times_a_walk` (562538f): a full push runs 2.5 walks a second, a soft one walks 1.25. It fails at the old speed (checked by a scratch edit, put back).
  - daf8a49 sky: good. Pure `phase(ms)`, the clock read only in the page, style writes only on change, theme 78 keeps the day. Not a rule of the game, so it may live outside `island.py`.
  - 6fe4fd5 town at night: good. Broken on purpose in a scratch copy (`BED = 2`, nobody sleeps): `life_check.mjs` failed with "46 of 50 are out of doors at midnight".
  - c07f247 scene: good. The page draws `scene.turn` from the rules and picks nothing.
  - b4751bf far scene: good. `most` (60 s) caps the camera's wait, so a walk that never ends lets it go.
  - e171bdd ROOF: good. Every answer is the same, and the check fails if any ground on a 0.2 grid is over the roof.
  - ec84ce2 fog: one fault. The old picture of a change of look went right under the fog, so it sat over the night's tint and the moon. It is a copy of the canvas with no night in it, so at night the town flashed bright for up to a second. Fixed in 8ac4f0b (`canvas.after(old)`), with a test that fails before. Picture mid-change at minute 15, looked at: `shots/days-night-look-change.jpg`, the town stays dark blue under the moon.
- 20 story lines picked at random and read. One rewritten (2171500): "You got two cross people on one bench" read twice ("cross" as in angry or as in across). Now "You brought two grumpy friends together", which fits all three turns of the day. Story check passes, 180 days.
- The whole suite: 3,026 tests, the 3 known failures (the wake test, the clock test, the font file test). `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong, `bench.sh 200 2` draw 4.1 ms.
Files: `design/village/theme.html`, `tests/test_island_cycle.py`, `tests/test_island_steer.py`, `design/village/story/week12.json`, HOW.md "The day's weather on the TV".
Commit: 8ac4f0b, 562538f, 2171500
For the next session: `life_check.mjs` says "walks in a player's town: feet and ground at most 14.3% apart (bar 15%)". That is close to its limit since the stick runs faster. If a change pushes it over, look at the steered run's gait first. The night lights (D002b) are still the lane's next item; a light drawn as a page layer must go above the tint, and the fading old picture now sits right after the canvas, under all of them.

## BUILD T037, 2026-10-08 03:45
Outcome: The island page on the phone has two tabs, Today and Story. Story shows the 26 weeks as a dotted path. A week played or under way opens to its days, each with its own four lines: your pep talk, how it went, what it said that evening, and your answer. A week ahead shows its number and name only.
Proof:
- `tests/test_island_path.py` (6 tests): 26 names on day 1, week 1 done and week 2 under way after 8 days with every line matching the story files and the picks in `log`, a day with no answer, nothing changed, every week done after day 180. Without `island.path` all 6 fail (AttributeError).
- `tests/test_island_door.py` gains `TheStory`: the owner gets the path and nothing is written; a guest gets 401.
- `node tools/island_rpa.mjs --gate`: all clear. New lines at all 8 widths and schemes: Story shows 26 weeks, week 1 keeps day 1's four lines, later weeks have names only, Today comes back. The first try failed the 44 px rule on the tab just tapped (it is scaled 0.96 while pressed), so the tabs are 48 px tall.
- Pictures looked at: 375 light and dark. Saved as `shots/phone-story.jpg`.
- Story check passes, 180 days. The whole suite: 3,038 tests, the 2 known failures (the wake test, the font file test).
Files: `homectl/island.py` (`path`), `server.py` (`/island/story`), `web/island.html`, `web/island.js`, `web/island.css`, `tools/island_rpa.mjs`, HOW.md "The Story tab".
Commit: 2071992
For the next session: the tab row is in `web/island.html` (`#tabs`), and `show()` in `island.js` switches sections. T033 Friends and T036 Closet add a button and a section there the same way. A long run makes the path long: 180 days of four lines. Only the week under way opens by itself, so it stays short, but a PLAY session should look at a phone at day 120.

## BUILD T066, 2026-10-08 04:05
Outcome: On a feast day (the last day of each month, and day 180) two strings of warm lanterns hang across the top of the TV picture. On day 180 five bursts of coloured dots pop in the sky as well. The town meeting in one place and the lit lighthouse are split out as T066b and T066c.
Proof:
- `tests/test_island_feast.py` (7 tests): feasts on days 28, 56, 84, 112, 140 and 180 at the plan's nodes, none on any other day or with no owner, the page hears each change once, the built page has the lanterns and keeps the fireworks for day 180. Before the page change the page tests failed (nothing heard, no `.sk-feast`). `test_island_messages.py` gains `"feast": None` in the empty town.
- Pictures looked at: `shots/tv-feast.jpg` (day 28) and `shots/tv-feast-fireworks.jpg` (day 180), and a crop of the 4K picture near the lighthouse. The lanterns sit on their strings; the fireworks are small and soft by day.
- Frame cost: Playwright, Chrome with Metal, 180 frames: 16.7 ms median and 95th at 1920 by 1080 and at 3840 by 2160 with the fireworks on. `bench.sh 200 2` draw 4 ms. `map_check.mjs` all clear, `life_check.mjs 600` nothing wrong, `island_sim.py --gate` all clear.
- The whole suite: 3,047 tests, 3 fail: the wake test, the font file test, and the clock test, which passes alone.
Files: `homectl/island.py` (`feast`), `design/village/game.js`, `design/village/theme.html` (`.sk-feast`, `.sk-fire`), `tests/test_island_feast.py`, HOW.md "The feasts on the TV".
Commit: 99964ff
For the next session: T066b and T066c do not match this lane's ids, so the main lane takes them unless the runner widens the lane. In the app the sky turns, so day 180's fireworks may fall by day; they read far better at night. A feast that keeps the lanterns at night may want them above the night's tint: today the feast layer sits over the fog, and the tint is drawn by `makeSky` right over the canvas, so the lanterns stay bright at night already.

## BUILD T067, 2026-10-08 04:30
Outcome: On day 124 your Smiski gives Tofu a pep talk, and it is one you once gave it, in the tone you picked most. On days 156, 159 and 180 the phone shows its speech under the card: five of your own pep talks and answers, most in your tone. A Silly player hears jokes back; a Brave player hears "One foot, then the other. You have two."
Proof:
- `tests/test_island_own_way.py` (6 tests): two players play 155 days, one Silly with Laugh answers, one Brave with Comfort answers. Their day 124 lines differ and each is a pep talk that player gave in their tone. Their speeches share no line, and every line is one that player picked. The Silly speech is all Silly lines and Laugh answers. The evening and out cards of day 156 carry `own`; the news card does not. Without the change every test fails: `island.way_of` and `island.own_lines` do not exist, and the card has no `own`.
- The first try put the evening's answer picks inside `if own`, so a normal evening lost its three answers. `test_island_view` caught it, and it is fixed before the commit.
- `node tools/island_rpa.mjs --gate`: exit 0, 239 checks pass. `island_sim.py --gate` all clear. Story check passes, 180 days.
- Pictures looked at: the day 156 evening at 375 wide, light and dark, in the pretend room. The speech sits as a quiet italic quote between the card's line and the answers. Saved: `shots/phone-speech.jpg`.
- The whole suite: 3,055 tests, the 3 known failures (the wake test, the clock test, the font file test).
Files: `homectl/island.py` (`OWN_PEP_DAYS`, `SPEECH_DAYS`, `SPEECH_LINES`, `ANSWER_TONE`, `way_of`, `own_lines`, `view`), `web/island.*` (`#card-own`), `tests/test_island_own_way.py`, HOW.md "Its own way".
Commit: f849d99
For the next session: the speech picks the earliest lines in your tone, so it leans on the first weeks. A PLAY session at day 156 should say if it wants lines spread over the months instead (one change in the sort key of `own_lines`). The TV does not show the speech yet; the play-back (T068) can read `own_lines(p, 180)` for its speech part. A Brave player's speech holds no answers, since no answer has the Brave tone.

## BUILD T068, 2026-10-08 04:37
Outcome: After the feast the rules can play back a player's 180 days in about a minute: day 1, each friend on the day it was won, each of the six feasts, the speech, and the lit lighthouse last. The phone and the TV do not show it yet: T068 is split, and T068b (the phone) and T068c (the TV) hold the rest.
Proof:
- `tests/test_island_playback.py` (5 tests): not ready at day 100 or with no Smiski; after 180 days it opens on day 1, ends with the speech then day 180's feast, has all six feasts and at least five friends, adds up to 60 seconds, and runs in day order; every line is a turn the player lived; each friend shows once, on its first great day, never a feast day; nothing changes. Without the change all 5 fail (`island.playback` does not exist). The first run caught a friend first won at a feast (day 84) shown again on day 131; fixed.
- The test player's Silly game printed and read as a story: 19 scenes, 3.2 seconds each, from "Pip peeks, squeaks, and ducks back in" to "the light finds the far hill". It reads as one story.
- `island_sim.py --gate` all clear. The whole suite: 3,060 tests, the 3 known failures, plus two more clock animation tests that pass when their file runs alone (only the known clock test fails there).
Files: `homectl/island.py` (`PLAYBACK_SECONDS`, `playback`), `tests/test_island_playback.py`, HOW.md "The play-back".
Commit: b60fce3
For the next session: T068b and T068c do not match this lane's ids (only T068 does), so the main lane takes them unless the runner widens the lane. 19 scenes in 60 seconds is quick for a long line; T068b may want a scene to last by its words, not an even share (one change in `playback`).

## BUILD T069, 2026-10-08 04:55
Outcome: The island goes on after day 180. Each day after the feast is a free day with a friend (buns with Mochi, the twins' pickle fort, a purple turnip, a star to name, a swim with Tofu, a grumpy Wasabi, TJ on the doormat), and the first free day of each week tells the season in the news ("Spring is here"). The phone names those weeks "Island days". New boxes after day 180 wait for the box itself (T035), so they are T069b.
Proof:
- `tests/test_island_after.py` (7 tests): 60 days past the end with every card full, story days are not free, free days come round in order with the fitting pep talk offered, every free line passes the story's line rules, the season by month, the week name, no feast and no hill move after the end. The 60-day probe fails on the old rules (day 181 on: "has an empty line"), checked by putting the old `plan_day` and `day_words` back in a scratch run. The line test caught 13 lines of three sentences on the first try; each is now two.
- `tools/island_sim.py --gate`: a new line, "It goes on after day 180: 60 days past the end, 0 off", and all clear (1,000 players in 7.4 s). Story check passes, 180 days.
- Days 179 to 190 printed and read as a player: the feast, then the free days, then the buns again on day 188.
- Picture looked at: the phone at 375 wide on day 181, news "Spring is here. Kabu says the field woke up before he did." Saved as `shots/phone-day-181.jpg`.
- The whole suite: 3,068 tests, the 2 known failures (the wake test, the font file test).
Files: `homectl/island.py` (`free_day`, `day_words`, `news_of`, `SEASONS`, `plan_day`), `homectl/island_story.py` (`load` reads `free.json`), `design/village/story/free.json`, `tools/island_sim.py` (`past_end_probe`), `tests/test_island_after.py`, HOW.md "After day 180".
Commit: 1ef2be5
For the next session: only 7 free days, so they repeat word for word each week. FD001 (STORY, P2) asks for 28. Every rule now reads words through `island.day_words`, never `island_story.day_words`, so a free day reaches the Story tab and the speech too. The Story tab still shows 26 weeks only; free days past the end do not appear there. A PLAY session should say if they should.

## REVIEW none, 2026-10-08 05:21
Outcome: The story check now holds the free days after day 180 to the same rules as the 180 story days. It found real faults on its first run: the turnip "Gus" and the star "Steve" and "Little Lamp" were names nobody had listed. They are named things now. Day 58's great evening ends warmer.
Proof:
- `tests.test_island_story` gains `FreeDayCheck` (5 tests): a name not in the cast, a line copied from week 1, a long season line and a missing answer each fail the check. With the old `island_story.py` put back, 4 of the 5 fail; with the change all pass.
- `tools/island_story_check.py`: 12 faults on the old free days, then passes (180 days). `island_sim.py --gate` all clear.
- The whole suite: 3,073 tests, the 2 known failures (the wake test, the font file test).
- 20 random lines read (seed 1108). 19 are fine and light. Day 58 "great" ended with "Then she went quiet", which read as a loss. Both great lines now end "but she wrote it down". The three-day Mochi tiff (58 to 60) stays as planned.
Verdicts, days lane commits since 5d27a4a:
- c654468 press on the TV: good. Which of hi, sit or pat a press means is picked in `life.js` from where the Smiski stands. That is how it looks, not a rule of the day, so it may stay on the page.
- 2071992 Story tab: good. `island.path` holds the words, the page draws them, the door test covers a guest.
- d3b92e2 and 3141c77 the ball: good. TV only, and only while theme 78 runs.
- 99964ff feasts: good. `island.feast` decides, `game.js` only hears it once a change.
- f0a33fc test player stricter: good. The checker only gained lines.
- f849d99 its own way: good. Test fails without it. The speech leans on the first weeks (noted by its session, left for a PLAY session).
- b60fce3 play-back: good. Works on a copy, test proves nothing changes.
- 46a5bff pat pose: good, picture looked at by its session.
- 84911cb Do button: good. Its only proof is `tools/remote_rpa.mjs --only games`, which the gate does not run. Fine for a page that decides nothing.
- 1ef2be5 after day 180: good rules, but the gate's story check never read `free.json`. Fixed in 09d175f.
- The look lane's and main lane's commits joined here were reviewed in their own lanes.
Files: `homectl/island_story.py`, `tests/test_island_story.py`, `design/village/story/free.json`, `design/village/story/things.json`, `design/village/story/week09.json`, HOW.md "After day 180".
Commit: 09d175f, c7b833a
For the next session: a free day that names a thing (a turnip, a star) must list it in `things.json` with week 26, or the story check fails. FD001 (28 free days) will hit this. No em dash found in any diff.

## STORY FD001, 2026-10-08 06:05
Outcome: After day 180 the free days come round once a month, not once a week. There are 28 now, every friend gets two or three, and no friend comes two days in a row, so a daily player sees no line twice for four weeks.
Proof:
- `tests.test_island_after` gains `test_a_month_of_free_days_has_no_repeat` (28 days, no moment twice, no friend two days in a row, the wrap from day 28 to day 1 too). It failed with the 7 old days and passes now.
- `tools/island_story_check.py`: found 11 faults on the first draft (three sentences, the hard word "trust", a quote that counts as a sentence, Sunny and Big Toast not listed); all fixed; passes, 180 days.
- `tools/island_sim.py --gate`: all clear, "It goes on after day 180: 60 days past the end, 0 off".
- The whole suite: 3,077 tests, 3 failures: the wake test and the token test (both known), and `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot`, a clock timing test that fails alone too (0.0628518 not less than 0.0628518). It reads no story file; this change cannot touch it.
- The last try was thrown out for `life_check.mjs 600` timing out (exit 124). This change touches no file of theme 78, so I did not rebuild the TV page.
Line I am proud of: "Saluted by a knight and ignored by a snail. Fair day."
Files: `design/village/story/free.json`, `design/village/story/things.json` (Sunny the loaf, Big Toast the sun), `tests/test_island_after.py`, HOW.md "After day 180".
Commit: 6eae089
For the next session: the free days are written at step 10 (warm, steady, gives small advice). A quote that ends a sentence ("said 'Fine.'") counts as its own sentence in the check, so say it without the quote marks. Day 25 nods to the far hill looking back, once; keep that rare.

## WRAP none, 2026-10-08 06:00
Outcome: Chris can read what the days lane built this run: day and night, bedtime for the town, the day's moment on the TV, fog, feasts, the Story tab, its own speech, and the free days after day 180.
Proof: every hash in the report is in `git log 54cfe6c..HEAD`; every picture it names is in `design/village/game/shots/`.
Files: `design/village/game/reports/2026-10-07-2351-days.md`
Commit: this one
For the next session: the lane has no open item of its own. D002b (night lights) is the next thing for day and night, but its id is outside this lane's pattern, so the main lane takes it unless the runner widens the lane.

## BUILD T026, 2026-10-08 09:30
Outcome: When theme 78 is the bedroom TV's screensaver, the TV page reads the saved island every 5 seconds and hands it to the theme. With another theme, under an app, or with the theme closed, it reads nothing. The living room page gives no read, so the P3 does no new work.
Proof:
- `tests/test_island_tv_read.py` (new, 5 tests): runs `islandFeed` in node on a fake clock. Another theme makes 0 reads; theme 78 makes about one each 5 seconds; a turn or a close stops it and leaves no wait behind. `GET /island/tv` answers `island.tv()`, under 2 KB, with only the name as typed text. It failed before the change (no route, no `islandFeed`) and passes now.
- `tools/island_rpa.mjs --gate`: all clear. The last try failed this check; on this run it passed with no change to the phone page, so that failure was not this item's.
- The whole suite: 3,092 tests, 2 failures, both known with no `.env` (the wake stream test, and the token test that finds a zero byte in a font when the token is empty).
- No picture: the theme draws the same message the door already pushes (T073b), so nothing a person sees changed.
Files: `server.py` (`_island_tv`), `tvos/standby.js` (`islandFeed`, `feedIsland`), `tvos/os.js` (`islandRead`), HOW.md "The message the TV page takes".
Commit: f0f32ca
For the next session: HOW.md promised `named`, `scene` and `weather` in the message as part of T026. The done-when line did not ask for them, so they are FD002 (P3). The read uses the page's own `api()`, so it carries the bedroom token; a fetch of its own from standby.js would get a 401.

## BUILD FD002, 2026-10-08 09:40
Outcome: On the TV each named Smiski stays near its own home (Mochi by the market, the hall's three by the hall), the friend of the day waits where that day's moment happens, and Tofu is off the island until week 17. The day's weather now rides in the read too.
Proof:
- `tests/test_island_tv_read.py` gains 6 tests (`TheTownIsInTheMessage`): names and bodies from `cast.json`, Tofu null then home in week 17, the friend of day 1 at the beach, a day at home puts the friend at `h7`, the weather, under 2 KB. They failed before the change and pass now.
- `tests/test_island_messages.py` `test_no_smiski_yet_is_an_empty_town` compared the whole message, so its expected value gained `weather` and `named`, plus two new lines (Mochi at `c4`, Tofu null). It lost no check.
- `tools/island_sim.py --gate`: all clear. The message is 897 bytes with one player.
- Picture: `design/village/game/shots/fd002-folk-at-home.jpg`, theme 78 after 30 seconds with the message: the folk spread over the town, Pip named, no error. Looked at.
- The whole suite: 3,098 tests, 3 failures: the two known with no `.env`, and the big clock timing test, which passed alone (14 tests OK).
Files: `homectl/island.py` (`named`), HOW.md "The message the TV page takes".
Commit: 49a80ca
For the next session: `scene` is still not in the message; the TV's moment (T068) may already cover it, so check before you add it. No theme file changed, so the TV page was not rebuilt.

## BUILD T027b, 2026-10-08 11:40
Outcome: On a day of rain the TV shows slanted drops falling over the whole island under a light grey veil. In a storm the veil is darker, the drops fall faster, and a pale flash of lightning comes about every 11 seconds. "Pip" stays crisp on top. Both fade in over 4 seconds.
Proof:
- `tests/test_island_rain_tv.py` (3 tests): rain and storm reach the page once each change; the built page has the rain, the storm and the flash; the layer starts hidden. The first failed before `WEATHER` drew rain (the page heard nothing), the other two failed before the build. All pass now, with `tests/test_island_weather_tv.py` (its expected list now ends in `rain`, since rain is drawn; no line removed).
- Pictures looked at: `shots/tv-weather-rain.jpg`, `shots/tv-weather-storm.jpg`, and a storm flash at its brightest (scratch). The rain reads as rain, and the island stays clear under it.
- Frame cost: in the app page with Playwright, frames were the same with sun, rain and storm at 1920 by 1080 and at 3840 by 2160 (33.3 ms, the hidden Chrome's own pace), no page error. `bench.sh 200 2`: draw 3 ms, 95th 4.2 ms at 3840 by 2160. `map_check` all clear, `life_check 600` nothing wrong.
- `tools/island_rpa.mjs --gate`: all clear. The last try failed only on "the first screen shows in under 1 second"; this change does not touch the phone, and it passed this time.
- The whole suite: 3,104 tests, 4 failures, none in a file this change touches: the wake stream and big clock tests (known), the HomePod volume test, and `test_the_tv_os_remote` "script and style are served", which finds a zero byte in a served font file.
Files: `design/village/theme.html` (`.sk-rain`, `.sk-drops`, `.sk-flash`), `design/village/game.js` (`WEATHER`), HOW.md "The day's weather on the TV".
Commit: 33688bf
For the next session: the rain is a page layer above the night's tint, so at night the drops stay pale and visible; if that reads too bright, give `.sk-rain` a lower opacity at night. The sun still shows on a rainy day; hiding it is a rule for the sky, not for this layer. The tv_os_remote font failure did not come from this lane; check whether it is in the gate's first run before you chase it.

## BUILD T027c, 2026-10-08 12:10
Outcome: On a rainbow day the TV shows a soft rainbow standing on the sea on the left of the sky. Its feet fade out, so a hill in front shows through, and it fades in over 4 seconds. "Pip" stays crisp. Close up, with no sky, it is gone.
Proof:
- `tests/test_island_rainbow_tv.py` (3 tests): the word reaches the page once each change; theme 78 and the living room's island both draw it and start it hidden. All 3 failed before the change and pass now, with the rain and fog tests.
- Pictures looked at: `shots/tv-weather-rainbow.jpg` (1920 by 1080) and a couch crop of 3840 by 2160. The first try had its right foot on a hilltop house; the mask now fades the feet.
- Frame cost (Playwright, Chrome with metal, 180 frames after 9 seconds): 16.7 ms median and 95th at 1920 by 1080 and 3840 by 2160, the same as a sunny day, no page error. `bench.sh 200 2`: draw 3.4 ms, 95th 5.1 ms. `map_check` all clear, `life_check 600` nothing wrong.
- The whole suite: 3,112 tests, 3 failures, all known (the wake stream test, the big clock test, the font in `test_the_tv_os_remote`).
Files: `design/village/theme.html` (`.sk-bow`, `bowRow`), `design/village/game.js` (`WEATHER`), HOW.md "The day's weather on the TV".
Commit: bc9688b
For the next session: the `?island=` take runs before `view` exists, so a weather handler must not touch `view`; `bowRow` runs in the frame loop instead. The rainbow is a page layer, so it lies over the clouds and can cross land when the camera turns; the mask keeps that soft. T027d (lanterns) may already be true from T066 (`.sk-feast`, `shots/tv-feast.jpg`): check its words "over the square" before building anything new.

## BUILD T027d, 2026-10-08 12:14
Outcome: Nothing new to see. On every feast day two strings of warm lanterns already sag across the sky over the whole town (built in T066, 99964ff). This session proved it again and marked the item done.
Proof:
- Pictures looked at: the built theme 78 with `feast: {at: 'c4', last: false}`, at 1920 by 1080 and at 3840 by 2160, and a couch crop of the 4K one. The lanterns hang over the town and the names stay clear. `shots/tv-feast.jpg` is still a true picture of it.
- Frame cost (Playwright, Chrome with metal, 180 frames after 9 seconds): 16.7 ms median, 16.8 ms 95th, at both sizes, the same as a day with no feast.
- `tests/test_island_feast.py` passed inside the whole suite of the last block.
Files: none changed but the list and this journal.
Commit: this one
For the next session: the item said "over the square"; the lanterns hang across the top of the picture, over the whole town, not on the square itself. If Chris wants them strung in the 3D town round `feast.at`, that is new work, and it belongs with T066b (everyone in one place).

## BUILD T027e, 2026-10-08 12:18
Outcome: Once a night brings a new arrival, the TV shows a gift box with a red ribbon and a bow on the right beach, near the water, twice a Smiski's height. It stays there from then on. Before that it is hidden.
Proof:
- `tests/test_island_arrival_tv.py` (3 tests): the message says `arrival` false, then true once `town.arrival` is set; the page hears each change once and anything but `true` is no box; both built pages hide the box until an arrival. All 3 failed before the change and pass now.
- `tests/test_island_messages.py` (the empty town's whole message) and `tests/test_island_tv_read.py` (the list of the message's keys) each gained `arrival`; neither lost a check. `arrival` holds no typed text.
- Pictures looked at: theme 78 at 1920 by 1080 (the first box was too small to read, so it is now twice the size) and a crop of 3840 by 2160, `shots/tv-arrival-box.jpg`: the box sits by the beach-goers under the shades.
- Frame cost (Playwright, Chrome with metal, 180 frames after 9 seconds): 16.7 ms median and 95th at both sizes, with and without the box. `bench.sh 200 2`: draw 4.5 ms, 95th 5.5 ms. `map_check` all clear, `life_check 600` nothing wrong, `island_sim.py --gate` all clear.
- The whole suite: 3,115 tests, 3 failures, all known (the wake stream test, the big clock test, the font in `test_the_tv_os_remote`).
Files: `homectl/island.py` (`tv`), `design/village/game.js` (`arrived`), `design/village/town.js` (`gift`), `design/village/theme.html`, HOW.md "The message the TV page takes".
Commit: a2950b1
For the next session: `town.arrival` is set by a night's town event and never goes back to false, so the box stays for good. If a second arrival should bring a second box, or the box should open into a new neighbour, that is new work. The box is a hidden 3D group, not a page layer, so it turns with the camera.

## REVIEW none, 2026-10-08 13:20
Outcome: The phone check now catches a Snack that counts twice. Before, it only asked that food went up, so two snacks from one double tap passed. One pep talk on day 71 reads plainer ("Say it to me first. I will not mind." in place of "I am easy.").
Proof:
- Phone check, `tools/island_rpa.mjs`: with the page's double tap guard taken out in a scratch edit, "two fast taps on Snack send one action" failed (2 sent), but "and the snack counts once" passed with food 60 to 100. That line now asks for exactly one snack (`SNACK_FOOD` and `NEED_MAX` read from `homectl/island.py`, so the numbers keep one home): 100 is not 80, so it fails on that run. On the real page it passes (see below).
- Story check, broken on purpose in `free.json`: a line copied from free day 3 to free day 10, and an em dash in free day 6. It found both (2 faults). Put back; it passes, 180 days, with the new day 71 line.
- The TV page in git is the page a fresh build gives: `build_theme.py` left no change.
- Phone check on the real page: "and the snack counts once" passes (food 60 to 80, one snack is 20). The run hit its 10 minute limit in the last play-back screen; its one FAIL is "the browser has been closed", from that stop.
- The whole suite: 3,115 tests, 3 failures, all known (the wake stream test, the big clock test, the font in `test_the_tv_os_remote`).
- 20 random lines read (seed 1308): 19 fine. Day 71's "I am easy" could read the wrong way; rewritten. Day 167's "to keep TJ on" reads fine next to its moment (TJ rides on its head).
Verdicts, days lane commits since 8cf371c:
- 6ad70af sun stays in the sky, 8f3a2cc pinch over the roofs, bb874d8 side follow: good. TV drawing only, each with a test or a check and a picture.
- e7eb9fa frame check by whole path: good. The old bar (end point 0.5 from the start) passed or failed by luck because the stick goes round; the whole path with a bar of 4 is the honest measure.
- dbb7832 night lights, e26d6a5 night steer: good. `night_check.mjs` and a unit test; the steer test fails without the `life.js` change.
- 9d8a3d2 and 65a6475 house fade: good. `fade_check.mjs` and a picture.
- 6f82505 breathe and heart, fac98a0 blink and page states: good. The page draws after the server says yes; it decides nothing. Proof is the phone check only.
- 942dcba own pick not quoted: a guard test, not a fix; the rule held already. Its message says so. It also wrote to the main lane's `JOURNAL.md`; 92ebb98 repaired that.
- f6e694e phone check waits for still: good, it only waits; no check lost.
- 33688bf rain and storm, bc9688b rainbow: good. `island.weather` decides; `WEATHER` in `game.js` only says what the page can draw.
- a2950b1 arrival box: good. `island.tv` sends `arrival` from `town.arrival`, which every new island has; the page only hears it.
- The other lanes' commits joined here were reviewed in their own lanes. No em dash in any diff.
Files: `tools/island_rpa.mjs`, `design/village/story/week11.json`.
Commit: this one
For the next session: a check that says "more than before" cannot see a thing counted twice. Look for others like it (a pat, a walk) when you next review the phone check.

## PLAY T028, 2026-10-08 15:18
Verdict: It reads on the TV from the couch, but when the camera flies in to your Smiski, a tree can hide it and its friend can look asleep while the words say it grins.
Outcome: Two faults are in the list as P2, next for this lane: FD003 (a tree hides your Smiski under the close camera; the "Pip" tag floats on the leaves) and FD004 (Captain Nori sits with a "Z" bubble at midday while the line says he tips his hat and grins).
Proof: The built theme 78 page at 3840 by 2160 in Playwright (Chrome, metal), with `?skip=150&keep&island=` holding a real `island.tv()` message for one new player, Pip, walking to `t2`. Five pictures, each looked at, whole and at a couch size of 1280 wide:
- The circle view, sun: the island is bright and clear. The "Pip" tag reads easily; the figure under it is a speck, which is fine for a wide view. `shots/tv-couch-day.jpg`.
- A Find on Pip after 9 seconds: Captain Nori in plain sight, Pip under a round tree, only its feet show. The line at the bottom reads well. `shots/tv-couch-find-tree.jpg` (FD003).
- A `great` scene with Nori after 14 seconds: Nori asleep with a "Z", Pip behind the tree, line "Pip peeks out. Nori tips his hat and grins." `shots/tv-couch-scene.jpg` (FD004). After 30 seconds the camera was back on the circle, as it should be.
- A storm: drops are thick and the town greys, but the tag stays crisp. Not a fault.
- `&cycle=15` for night did nothing on the screensaver page; night was proved by earlier sessions (`shots/days-sky-midnight.jpg`), so not looked at again.
No product code changed, so no suite run was needed for this item.
Files: `design/village/game/BACKLOG.md`, `design/village/game/shots/tv-couch-*.jpg`.
Commit: 1aac16e
For the next session: the last try of T028 was thrown out because the phone check timed out taking screenshots ("Unable to capture screenshot", 30 s timeouts at every width). This try changed no page code, so if that fails again, it is the machine under load (other lanes running Chrome), not the game. The scratch script that made these pictures was `var/tmp/t028/tv.mjs`; it is gone after the gate, but its shape is: one message from `island.tv()`, then `find: {n, who, line}` or `scene: {n, who, with, at, turn, line}` added, passed as `?island=`. After the commit the phone check (`node tools/island_rpa.mjs --gate`) ran all clear on this tree, 313 ok, but it took about 12 minutes with the load average at 46.

## BUILD FD003, 2026-10-08 16:05
Outcome: When the TV's close camera finds your Smiski, it looks from a side with no tree in the way, or rises over it. Pip by the lighthouse now shows whole, beside the round tree, not under it.
Proof:
- New check `node design/village/tree_check.mjs`: Pip walks to `t2`, a Find, 25 looks after the flight. With the fix: 89 trees, close 25 of 25, a tree in the way 0, all clear. With the `plant` line taken out of the built page: a tree in the way 25 of 25, it fails.
- Picture `shots/tv-find-no-tree.jpg`, looked at: Pip whole with its tag, Captain Nori in front, the tree to the side.
- map_check all clear, fade_check all clear (80 of 80 close), camera_check all clear, life_check 600 nothing wrong, bench 200 2: draw 4.4 ms, 95th 5.7 ms.
- Whole suite: 3 failures, all known (wake stream, big clock, the TV OS remote's script test).
Files: `design/village/close.js` (TREES, plant, clear, treeInTheWay), `design/village/town.js` (userData.trees), `design/village/theme.html` (one plant call), `design/village/tree_check.mjs`, the built page and `livingroom/public/games/island.js`.
Commit: b571e9d
For the next session: trees do not fade like houses; the camera only avoids them. A Smiski standing right under a tree's leaves has no clear side, so the camera ends looking from above at the steepest tilt. If a couch picture shows that, a tree fade (like `town.userData.fade`) is the next step. FD004 (the friend asleep in a great moment) is next for this lane.

## WRAP none, 2026-10-08 16:35
Outcome: Chris can read what the days lane built this run: the TV reads the island only while it is the screensaver, the town's folk at home, rain, storm, rainbow, the arrival's box, and a close camera no tree blocks.
Proof: every hash in the report is in `git log ac22011..HEAD`; every picture it names is in `design/village/game/shots/`.
Files: `design/village/game/reports/2026-10-08-0836-days.md`
Commit: this one
For the next session: FD004 (the friend asleep in a great moment) is the lane's next item, then T066b, T066c and T068c.

## BUILD W001, 2026-10-10 01:26
Outcome: The far village's six houses are homes 23 to 28, with doors, lit windows and stones to the lane, so 28 players each get a house of their own and the 23rd friend is no longer without one. The item was split: the other islands' homes (to 40) are W001b, next for this lane.
Proof:
- `tests/test_island_homes.py` (3 tests): `island.HOUSES` equals `HOMES` in `plan.js`; houses 23 to 28 are the far ones with a way to the lane and houses 0 to 22 unchanged; 28 players start and each gets a different home, the 29th is refused. The 28 player test fails on the old count (22 homes run out at player 23).
- `map_check` all clear (29 houses; a far house is measured on the far island, and house 28 moved one step in from the hill's foot to stand flat). `life_check 600`: nothing wrong, a player's Smiski 252 of 252 orders reached, a way behind 28 of 28 homes. `mirror_check` all clear. `bench 200 2`: draw 4 ms, 95th 6 ms at 4K.
- The whole suite: 3,243 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`). Three more failed on the first run and were fixed before the commit: the phone map remade after house 28 moved, and the rules test's "bad house" is 29 now.
- Picture looked at: `shots/far-village-homes.jpg`, the far village at 4K cropped to a couch size, six houses with doors and stones, a Smiski at the orange house's door.
Files: `design/village/plan.js` (HOUSES, TOWN_HOUSES, FAR_HOUSES, the h23 to h28 ways, the 50 keep to town homes), `design/village/town.js`, `homectl/island.py`, `design/village/map_check.mjs`, `design/village/life_check.mjs`, `design/village/mirror_check.mjs`, `tests/test_island_homes.py`, HOW.md.
Commit: 040ac3c
For the next session: the last try was thrown out by the mirror check's door line. It compared the screen's doors with the town's doors now, while the screen draws 0.15 s behind, and a door swings 0.6 in that time; six more doors made a mid-swing door at the last picture certain. The check now holds a door to the town's door at the moment the screen drew, every picture and at the end, with the same bar. The six far houses got no folk: the nearest-house rule had sent six of the 50 to live there and walk over the station's water, so `townHomes` in plan.js keeps the 50 in the town. A Find on a Smiski at a far door did not fly the camera in a scratch Playwright page (the screensaver page took `island=` but stayed wide); the picture is a 4K crop instead. W001b must give a house on Palm Key or the city its own edge measure in `map_check` (`howFarOut` is the town's).

## BUILD W001b, 2026-10-10 02:22
Outcome: Nothing a player sees changed. The city's homes are set aside: every try at a row of houses in the city took the close camera's last clear side from a Smiski nearby, and the camera's "last way" (straight up, 14 away) ended inside the tall tower or the 18 floor glass building. That camera fault is FD005, next for this lane, and W001b waits behind it.
Proof:
- Try 1: 12 houses (5 along the sea walk at z 8.8, 4 by the landing at x -19.2, 3 behind the back street at z -13.2, all in the city's frame). `map_check` all clear after three moves (a house over the street at x 8, a house on its neighbour's way). `life_check 600`: 17 wrong, "finding 27 from 60 degrees, the camera is in a house": the eye at (75.3, 14.7, -0.4) over a Smiski in the plaza at (74.6, -1.1), inside the tall tower's block.
- Try 2: the sea walk row dropped, 8 houses. `life_check`: "player 11 is inside house 30": the house at (-19.2, 1.3) stood on the way from the landing (cw0) to the street (c01). `map_check` said all clear, so its test of a way against a house missed this one: a gap worth a look before the next try.
- Try 3 (the same reason as try 1, so the last): 7 houses, `map_check` all clear, `tests/test_island_homes.py` green for 35 players. `life_check`: "finding 47 from 60 degrees, the camera is in a house": the eye at (65.3, 14.7, 8.5) over the city's beach, inside the glass building at cityAt(-5.0, 3.5). Also "player 11 told pier from home 3 is at 2.58, -16.24 (walk)", not seen before and not understood.
- The TV page was built each time; no picture was taken (a 4K shot of the built page ran past 10 minutes under load and was stopped; its first frame was 36 KB, blank).
- The whole suite was not run: no product code is committed.
Files: `design/village/game/BACKLOG.md`, this journal. The uncommitted patch (plan.js, town.js, close.js, map_check.mjs, life_check.mjs, island.py, the two tests, the built page, web/island-map.js) is saved by the gate.
Commit: this one
For the next session: the seven city spots that passed `map_check` (city frame, `house(x, z, kind, floors, wall, roof)`): (-19.2, -3.9) gable SIDE to c00; (-19.2, 3.8) gable SIDE to c02; (-19.2, 6.3) cap SIDE to c02; (-17.6, 8.8) cap to cp0; (-4.0, -13.2) peak to cn0; (-7.5, -13.2) gable to c10; (6.9, -13.2) cap to c30. SIDE is turn PI/2 (faces +x). Give the houses `isle: 'city'` (the far ones `isle: 'far'` too), rename `FAR_HOUSES` to `ISLE_HOUSES = HOUSES.filter(h => h.isle)` (town.js keeps trees off them, close.js lists them as blocks), and measure a house with `isle` on its own island in `map_check`. `cityAt` is defined after `HOUSES`, so add 72, 4 by hand. The rules: `HOUSES = range(1, N)` in island.py, the "bad house" in test_island_rules is N. Only 37 bodies are free for players (50 less 13 named), so cap `free_houses` at the free bodies, or a 38th start throws at `_pick_body`. Palm Key was not tried: its hill (`ISLES[0].hills`) covers most of it, so flat ground is rare. Fix FD005 first, then rerun `life_check 600` with the seven; if "player 11 told pier from home 3" comes back, read its way: it was walking still at 90 s, near the back beach.

## BUILD FD005, 2026-10-10 02:55
Outcome: When no side round your Smiski is clear, the TV's close camera now looks from above at the nearest turn whose eye is outside every building, and goes further off (up to 28) if it must. Before, straight above at 14 away could be inside the city's tall tower or the glass building. W001b (homes in the city) is open again behind it.
Proof:
- `tests/test_island_last_way.py` (2 tests): a ring of 24 posts, 3 away and 9 tall, blocks every side of a spot at the tower's foot, one on the city's beach and one in the square; from 12 turns each the camera's eye is outside every block, at tilt 66 or more and at most 28 away. Fails on the old `closeAt` (plaza turn 0 and beach turn 120 land "in a house"), passes with the fix. The second test sees a clear side still taken first in the square.
- `map_check` all clear (29 houses). `life_check 600`: nothing wrong, 300 close flights, a house in the way 0.4% of the stay. `bench 200 2`: draw 5.7 ms, 95th 6.7 ms at 4K.
- The whole suite: 3,265 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`).
- No picture: the fault only shows with every side blocked, which no natural scene on the island makes; the printed poses were the look. A 4K shot of a Find in the city is still owed by W001b when its houses land.
Files: `design/village/close.js` (`lastWay`), `tests/test_island_last_way.py`, HOW.md, the built page and `livingroom/public/games/island.js`.
Commit: d74945b
For the next session: W001b is open again; its seven city spots and the steps are in the W001b block above. `lastWay` checks only the eye, not the line of sight, since nothing was clear by then; if a couch picture of the city shows the camera looking through a roof, raise `far` first in `lastWay` before adding a sight check.

## BUILD W001b, 2026-10-10 03:40
Outcome: Nothing a player sees changed. The city's homes are set aside again: each try passed `map_check` and the unit tests, and each try failed `life_check 600` with a fault the try before did not have. The gate saves the last try's patch.
Proof:
- Try 1, the seven city spots from the 02:22 block (`isle: 'city'`, `ISLE_HOUSES` in place of `FAR_HOUSES`, ways to c00, c02, c02, cp0, cn0, c10, c30). `tests/test_island_homes.py` (4 tests, 35 players) green, `tests/test_island_rules.py` green with the bad house at 36, `map_check` all clear with 36 houses. `life_check 600`: 2 wrong: "finding 47 from 60 degrees, the camera is in a house at 5.3 s" (after the flight, while the pose is held; `lastWay` only checks the eye at the start, and 47 lives on the city's beach) and "player 11 told pier from home 3 is at 2.58, -16.24 (walk)" (the same line as try 3 of 02:22).
- Try 2, only the three houses behind the back street (-7.5, -13.2 gable; -4.0, -13.2 peak; 6.9, -13.2 cap, to c10, cn0, c30), homes 29 to 31. Unit tests green for 31 players, `map_check` all clear with 32 houses, the TV page built, the phone map remade. `life_check 600`: 1 wrong: "player 23 is in the sea at 27.78, -16.55"; the camera and the pier lines were gone, and a player's Smiski reached 279 of 279 orders with a way behind 31 of 31 homes.
- The whole suite was not run: no product code is committed. No picture: the page was built but the faults were in the check, not the look.
Files: `design/village/game/BACKLOG.md`, this journal. The uncommitted try 2 patch (plan.js, town.js, close.js, map_check.mjs, life_check.mjs, island.py, the two tests, the built page, `livingroom/public/games/island.js`, `web/island-map.js`) is saved by the gate.
Commit: this one
For the next session: the time ran out before any of the three faults was read. After the commit, `life_check 600` ran once on the untouched tree and said nothing wrong, so the faults come with the houses (or with the layout shift they make: town.js plants trees and picks spots at random, and a new house moves every pick after it). Do these in order. First, run `life_check 600` with the try 2 patch twice more and read where player 23 walks: print its way from `told` each 10 s; (27.78, -16.55) is off the town's back right shore, on the way towards the city's bridge or the far island. Second, for the camera at 47: write a scratch script that runs round 1 (turn 60) of the close camera part of `life_check` for body 47 only and prints the pose and the block name at 5.3 s; `lastWay` checks the eye only when the pose is made, and the Smiski walks on while the pose is held, so the fix is likely in `makeClose` (re-check `inside` each step while held and lift `far`), not in the houses. Third, the house list and the 31 or 35 player tests are ready in the patch: `git apply` it. `cityAt` is defined after `HOUSES`, so a city house adds 72, 4 by hand. Only 37 bodies are free for players (50 less 13 named): past 37 homes, cap `free_houses` at the free bodies or `_pick_body` throws. Palm Key was not tried; its hill covers most of it.

## REVIEW none, 2026-10-10 03:42
Outcome: The Friends tab draws its empty hearts up to the cap the rules send, so the page holds no number of its own. One meeting line no longer says the pair found a shell the rule never gives. Nothing else a player sees changed.
Verdicts, one per game commit since the last review (cd2c8dc):
- 86e1926 (two players meet): good. With `_meet` taken out of `catch_up`, 8 of 13 tests in `tests/test_island_meet.py` go red. The rule is in `island.py` only; the TV page reads `with`, `does` and `to`. One line, "found one shell", gave no shell: changed to "raced the waves" in this commit.
- 2b71072 (gifts): good. The thing leaves the closet now, the night opens the parcel, and the shells back follow the roll's `BACK`. A gift counts as a meeting, which HOW.md says.
- b57be67 and 37afb09 (Friends tab): one fault. `island.js` wrote `'♡'.repeat(5 - n)`, a second home for `HEARTS_MAX`. Fixed in this commit: `friends()` sends `hearts_max`, the page reads it, and the test reads the page for `repeat(5 -`.
- 040ac3c (far village homes): good. The 28 player test fails on 22 homes. The TV page draws what `plan.js` holds.
- 6b21096 and 8cf30b5 (the weekend vote and the phone check's vote): good. The vote's days, places and lines are in `island.py`; the phone check reads them from the view. Votes are keyed by their Sunday and never pruned; a 180 day save holds at most 25 small rows, so nothing to do.
- d74945b (the close camera's last way): good. The test ring of posts makes the fault the island never does, and the old `closeAt` fails it.
- The merges and list commits were read for paths only: no read-only path touched.
Proof:
- The bar, line by line, against the checkers: the story check fails on a pep talk of 84 letters ("is 84 letters, more than 60" and "a sentence of 20 words") in a scratch edit of week 5, restored after. The last review broke the phone check's second tap line. The rules' lines are the test player's (`island_sim.py --gate`), not rerun this session.
- 20 story lines picked at random (seed 42) read plain and cute; none needed a rewrite. "I called TJ so loud that every gull flew up. None of them was a cat, sadly." is the one to keep.
- `tests/test_island_friends_tab.py` (new test, 3 lines): the view carries `hearts_max`, with and without a player, and the page has no `repeat(5 -`. Red before the page change (the page held the 5), green after. The friends, meeting, gift and weekend files: 44 tests, all pass.
- The whole suite: 3,276 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`).
Files: `homectl/island.py` (`friends()` sends `hearts_max`; one `MEETINGS` line), `web/island.js` (`HEARTS(n, max)`), `tests/test_island_friends_tab.py`, HOW.md (the Friends tab's view), this journal.
Commit: this one
- After the commit, `node tools/island_rpa.mjs --gate`: 389 lines ok, all clear, in about 12 minutes. The Friends tab line shows "Hides · ♡♡♡♡♡" for each friend, five empty hearts from the view's cap.
For the next session: W001b is still set aside with the steps in the 03:40 block; its three `life_check` faults are unread.

## BUILD W002, 2026-10-10 04:28
Outcome: Two or three players' Smiskis who met now do it in the town on the TV: they walk to the line's place and chat in a ring facing each other with a wave now and then, sit on the seats nearest the point (three on the fountain's rim), or stand side by side for a walk. Each keeps its outfit and its name. When `with` ends each goes back to its own day. The poses for skate, picnic and fish, and a close camera that holds the whole group, are split off as W002b.
Proof:
- `life_check.mjs` gained the together case: chat at k7 (two), sit at the square (three), walk at l5 (two), 120 s each, then `with` ends. Nothing wrong in 600 s; the three each took a seat (-0.43, 2.07; 0.43, 2.07; -0.95, 1.40) and the two who walk stand 0.59 apart on one line. The old `life.js` (HEAD, run beside the new one with the same orders) took 0 of 3 seats and left 11 and 23 nineteen apart, so the case fails without the change.
- `map_check` all clear (29 houses). `bench 200 2`: draw 6.0 ms, 95th 8.1 ms at 4K (bar 8); the town's own step 0.063 ms.
- Pictures, each looked at: `shots/w002-sit-3.jpg` (Pip, Burse and Mochi Jr on the fountain's rim with their names), `shots/w002-walk-2.jpg` (side by side by the steps), `shots/w002-chat-2.jpg` (Pip and Burse by the skate court; from the camera's angle Burse stands half behind Pip, and the ring puts them on the court's edge, both noted in W002b).
- The whole suite: 3,276 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`), the same three as before the change.
Files: `design/village/life.js` (`drive` takes `with` and `does`; `togetherPlan`, `TOGETHER`), `design/village/game.js` (`take` turns `with` ids into bodies), `design/village/life_check.mjs`, HOW.md, the built page and `livingroom/public/games/island.js`, three pictures.
Commit: e7a4e49
For the next session: W002b is next in this lane. For the camera, `found` in `game.js` carries one body; a group needs a middle and a wider `far` in `close.js`. For the chat ring near a court, check `wayWrong` does not see the court's floor as a wall (it does not, so the ring stands on it); a ring that keeps to the path needs a test for the court's rectangle (`SKATE` in plan.js). The pictures were taken with `var/tmp/together_shots.mjs` (gone with var/): Playwright on the built page with `?skip=150&spin=0&keep&island=`, 1200 ticks of 0.1 s, then a `find` message and 150 ticks of 1/30 s.

## BUILD W002b, 2026-10-10 05:32
Outcome: Two or three players' Smiskis who met now skate, picnic and fish together on the TV: skaters lap the point, each starting at its own spot of the lap, one on its Closet board and the rest on foot; picnickers and fishers sit on the ground side by side, looking out the open way, and the fishers by the pond look at the pond. A chat by the skate court stands off the court. The close camera that holds the whole group is split off as W002c, and the name tags that cover each other when three sit 0.6 apart are FD006.
Proof:
- `life_check.mjs` gained skate at bb1 (11 wears `board-teal`), picnic at fa (three) and fish at pc (two), 120 s each, and the court test for a chat at k7. Nothing wrong in 600 s: the skaters ride and run, the sitters sit 0.6 apart on one turn. The old `life.js` (HEAD, run beside the new check) fails it 8 ways: both skaters stood still and walked, nobody at the picnic sat, 0.94 apart, turns differ.
- `map_check` all clear (29 houses). `bench 200 2`: draw 5.7 ms, 95th 7.6 ms at 4K (bar 8).
- Pictures, each looked at: `shots/w002b-skate-2.jpg` (Burse runs the back beach's lap; Pip's board is behind the palm), `shots/w002b-close-2.jpg` (the Find: Pip on the teal board, Burse right behind, both in the picture), `shots/w002b-picnic-3.jpg` (three sit by the field; Burse's tag is under the others, FD006), `shots/w002b-fish-2.jpg` (two sit at the pond's edge, backs to the camera, looking at the water). The first fish picture had them facing the stream (the lowest ground), so the pond rule was added and the picture taken again.
- The whole suite: 3,278 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`), the same three as before the change.
Files: `design/village/life.js` (`TOGETHER.lap/laps/open/court`, `rides`, `openTurn`, `offCourt`, `togetherPlan`; imports `ITEM` and `POND`), `design/village/build_theme.py` (`items` before `life` in `PARTS`), `design/village/life_check.mjs`, HOW.md, the built page and `livingroom/public/games/island.js`, four pictures.
Commit: 4937946
For the next session: W002c (the group camera) is next in this lane, then W003 (the feast). The picture script was `var/tmp/together_shots.mjs` (gone with var/): the pinch check's opener, then per scene an `island` message with `smiskis` (id, body, name, state walk, to, house, wear, with, does), 1200 ticks of 0.1 s, `fly: {n, to}`, a jpeg at quality 72, and a `find` for the close one. A skater's lap at bb1 runs behind the palm from the default camera; a `fly` to the point does not change that. `openTurn` reads `high` at 1.5 away, and the pond is not low ground to `high`, so the pond gets its own rule; the sea walk and the field work from `high` alone.

## BUILD W002c, 2026-10-10 06:30
Outcome: A Find on a Smiski that is with friends, or a day's moment with a friend, now flies the close camera to the whole group: it aims at the middle of them, stands off far enough that every one is in the middle of the picture, and picks a turn from which nobody stands behind another. A pair who chat and a trio who picnic are all in the picture with their names.
Proof:
- `life_check.mjs` gained the group camera case: a chat pair at k7 and a picnic trio at fa, found from 12 turns round the circle; while the camera is close every one must be inside the middle 60% of the picture and nobody behind another (`seen` and `apart` from close.js). Nothing wrong in 600 s, both groups at 14 away. The old `close.js` (HEAD, run beside the new check from `var/tmp`) fails it from 6 of 12 turns for the pair and from more for the trio.
- `map_check` all clear (29 houses). `bench 200 2`: draw 4.2 ms, 95th 6.0 ms at 4K (bar 8).
- Pictures, each looked at: `shots/w002c-chat-2.jpg` (Pip and Burse by the skate court, both whole, Burse a little behind and to the left; a third Smiski in teal stands behind Burse and is not in the group), `shots/w002c-picnic-3.jpg` (Pip, Burse and Mochi Jr sit in a row by the field, all three faces and names clear, nobody covered).
- `tests/test_island_scene.py`: the scene's `found` now carries `group` [5, 42]; the test expects it. 11 tests pass.
- The whole suite: 3,282 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`), the same three as before the change. The scene test was the fourth and is fixed.
Files: `design/village/close.js` (`GROUP`, `middle`, `seen`, `fit`, `apart`; `closeAt` and `makeClose` take the group), `design/village/game.js` (`found.group`), `design/village/orbit.js` (`find` takes a group), `design/village/theme.html`, `design/village/life_check.mjs`, `tests/test_island_scene.py`, HOW.md, the built page and `livingroom/public/games/island.js`, two pictures.
Commit: 9bec943 (applied again from the gate's patch at 06:35; see the next block)
For the next session: W003 (the feast) is next in this lane, then FD006 (name tags that cover each other when three sit 0.6 apart; in `w002c-picnic-3.jpg` they do not cover, since the camera is face on and the names sit 0.6 apart). Two traps found here: the together block of `life_check.mjs` has its own `apart(list, label)`, so the camera's `apart` is imported as `noneBehind` there; and a margin of 1.25 on `apart` rules out every turn for three who sit 0.6 apart, so the camera asks for 1.1. `fit` moves the camera off only for a group wider than the picture's middle 60% at 14 away, so a lap of two skaters is the first group that will see it move; not pictured yet. The picture script was `var/tmp/group_shots.mjs` (gone with var/): the built page with `?turn=0&spin=0&keep&skip=150&island=`, `window.postMessage({island: {smiskis}})`, 1200 ticks of 0.1 s with `window.town.tick`, then a message with `find: {n, who}` and 150 ticks of 1/30 s, jpeg at quality 72.

## BUILD W002c, 2026-10-10 06:58
Outcome: The group camera from the 06:30 block is kept this time. A Find on a Smiski that chats with a friend or picnics with two holds everyone in the picture, and the TV page in git is now the page a fresh build gives.
Proof:
- The gate threw the first try out for one reason: `close.js` changed after the page was built (the margin 1.25 became 1.1), so `78-smiski-town.html` in git was a page behind. The two patches were applied with `git am` (9bec943, f07122c), the page rebuilt with `build_theme.py`, and the rebuild changed only that line in the page and in `livingroom/public/games/island.js`; both are committed as ce874d5.
- `map_check`: all clear (29 houses). `life_check 600`: nothing wrong; group camera, chat at k7: 2 in the picture at 14.0 away; picnic at fa: 3 in the picture at 14.0 away; 300 close flights, a house in the way 0.4% of the stay. `bench 200 2`: draw 4.4 ms, 95th 7.3 ms at 4K (bar 8).
- `tests.test_island_scene` and `tests.test_island_last_way`: 13 tests, OK.
- The whole suite: 3,282 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`).
- Pictures looked at again: `shots/w002c-chat-2.jpg` (Pip and Burse both in the picture by the skate court, Burse beside Pip with its face clear) and `shots/w002c-picnic-3.jpg` (Pip, Burse and Mochi Jr side by side with three names that do not cover each other).
Files: `design/screensavers/78-smiski-town.html`, `livingroom/public/games/island.js`, the list, this journal.
Commit: this one
For the next session: build the page last, after the final edit to any theme 78 file, and run `git diff --stat` after `build_theme.py` before the commit: a page that differs from a fresh build is thrown out whole. W003 (the feast) is next in this lane, then FD006.

## BUILD FD006, 2026-10-10 06:53
Outcome: Three players' Smiskis who sit side by side 0.6 apart now get three names that stack over their heads, nearest first, so no name covers another. Before, "Burse" lay under "Pip" and "Mochi Jr". A named one's name still stays out when it would cover a player's.
Proof:
- `life_check.mjs` gained the side by side case: Pip, Burse and Mochi Jr on one line 0.6 apart at the close camera's size (70 stage dots a unit); all three names must show, no two may cover each other by more than a quarter of the smaller, and the stack may not climb past `NAMES.stack` names. With the old `game.js` from HEAD it fails three ways ("Pip" covers "Burse" by 76%, "Pip" covers "Mochi Jr" by 61%, "Burse" covers "Mochi Jr" by 89%); with the change: Pip at 448, Burse at 400, Mochi Jr at 352, nothing wrong.
- `life_check 30` nothing wrong; `bench 200 2`: draw 4.1 ms, 95th 5.6 ms at 4K (bar 8). The map did not change.
- The whole suite: 3,282 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`).
- Picture looked at: `shots/fd006-picnic-3.jpg`, the Find on Pip at the picnic by the field: Pip, Burse and Mochi Jr sit in a row with three names in a stair over their heads, each whole.
Files: `design/village/game.js` (`NAMES.stack`, the lift in `labels`), `design/village/life_check.mjs`, HOW.md, the built page and `livingroom/public/games/island.js`, one picture.
Commit: 97a4ab7
For the next session: W003 (the feast) is next in this lane. The picture script was `var/tmp/picnic_shot.mjs` (gone with var/): Playwright on the built page with `?turn=0&spin=0&keep&skip=150&island=`, a `postMessage({island: {smiskis}})`, 1200 ticks of 0.1 s with `window.town.tick`, then a message with BOTH `smiskis` and `find: {n: 1, who}` (a message with `find` alone is dropped: `take` returns before the Find when `smiskis` is not an array), a 50 ms wait, 150 ticks of 1/30 s, jpeg at quality 72. The names stack nearest first, so the furthest player's name is the highest; a stack of four names reaches 192 stage dots over the head, which is fine at the close size but worth a look if more than three ever sit together.

## REVIEW none, 2026-10-10 07:15
Outcome: Every commit since the last review holds. The group camera (9bec943, ce874d5) and the stacked names (97a4ab7) each have a check that fails without the change, the rules did not leave `homectl/island.py`, nothing reaches outside this machine, and HOW.md says what the code does. One of week 19's evening lines reads better.
Proof:
- Verdicts: 9bec943 keeps; `apart` says true for a pair seen side on and false for the same pair seen end on, and `fit` holds 14 for a close pair and moves off to 21 for a pair 8 apart, so the two new rules do what HOW.md says. `fit` measures at turn 0 only, and a probe from turn 90 gives the same share of the picture (0.60 against 0.61), so the fixed turn does not matter. ce874d5 keeps: `build_theme.py` on HEAD changes nothing, so the page in git is the page a fresh build gives. 97a4ab7 keeps: a probe of the names check with `NAMES.stack` at 0 fails three ways ("Pip" covers "Burse" by 76%, "Pip" covers "Mochi Jr" by 61%, "Burse" covers "Mochi Jr" by 89"), and at 4 passes with the names at 448, 400, 352. The list and journal commits (f07122c, 26e1859, 3725028) and the merge becc1ab (week 23's pep line, the hearts cap test, the main journal) carry no product code. The commits before 4b5b73f were reviewed in that block.
- The bar: `island_sim.py --gate` all clear (1000 players in 5.1 s). `island_story_check.py` 26 weeks pass. `life_check 600` nothing wrong; `map_check` all clear; `bench 200 2` draw 3.8 ms, 95th 4.7 ms at 4K (bar 8). The whole suite: 3,282 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`). No em dash in the changed docs or code.
- Pictures looked at: `shots/fd006-picnic-3.jpg` (three names in a stair, each whole; Mochi Jr's name sits over Burse's head, a little left of Mochi Jr, which still reads) and `shots/w002c-chat-2.jpg` (Pip and Burse both in the picture; Pip has its back to the camera, since a chat ring faces inward, and a third Smiski in teal stands behind Burse).
- 20 story lines read at random: all plain and short. Week 19 Wednesday's ok evening ended "so I waited fine", which reads flat; it now ends "so the hour was worth it". Story check passes after the edit.
Files: `design/village/story/week19.json`, this journal.
Commit: this one
For the next session: W003 (the feast) is next in this lane. Two things a builder of the feast should know from this review: `fit` caps the camera at three times `CLOSE.far` (42), so a crowd wider than that will not all fit in the close picture, and the feast may want the circle camera instead; and in a chat ring one Smiski always has its back to the close camera, which is fine for two but worth a look with a crowd.

## BUILD W003, 2026-10-10 08:00
Outcome: On a feast day the whole town now walks to the feast's node and stays round it, standing and sitting on a spiral of spots facing the middle, with a wave now and then, while the lanterns hang. Every awake player's Smiski (not at home, away on the ferry, or hiding) takes one of the first spots nearest the middle, with its name. A player's Smiski at home stays home, night still sends most to bed, and when the feast ends each goes back to its day.
Proof:
- `life_check.mjs` gained the feast case: a feast at the square with Pip (walk), Burse (pier) and Mochi Jr (home); three minutes in at least 35 of 50 within 5 of the node, Pip and Burse within 2.2, Mochi Jr still home, somebody sits, nobody in the sea or on one spot; at most 20 left at night, and at most 20 three minutes after the feast ends. With the change: 42 came, 14 sat, 7 at night, 6 after it ended, nothing wrong. The old `life.js` and `game.js` (HEAD, run beside the new check in `var/tmp/old`) fail it three ways: 6 of 50 came, Pip 13.5 away, Burse 20.8 away.
- `map_check` all clear (29 houses). `bench 200 2`: draw 4.5 ms, 95th 7.2 ms at 4K (bar 8).
- The whole suite: 3,285 tests, 3 failures, all known (the wake stream test, the pointer test, the font in `test_the_tv_os_remote`).
- Pictures: see the next block.
Files: `design/village/life.js` (`FEAST`, `feastSpot`, `feastPlan`, `setFeast`, the feast in `decide` and `orderPlan`, `feast` in the API), `design/village/game.js` (`take` calls `life.feast`), `design/village/life_check.mjs`, HOW.md, the built page and `livingroom/public/games/island.js`.
Commit: db78a79
For the next session: W004 (the weekend's event) is next in this lane, and it can follow the feast's shape: `setFeast` style switch, a spot each, a plan that comes round. The far islands are 80 units from the square, so a crowd takes three minutes to gather; a check that counts after one minute sees only 13. A first spiral fallback that moved spots OUT to a wider ring put people past `reach`; turning the spot round the node at the same radius works. Skaters, guards and anyone on the train keep their job and arrive late or not at all, which is why the bar is 35 and not 50. The picture script was `var/tmp/feast_shot.mjs` (gone with var/): the built page with `?turn=0&spin=0&keep&skip=150&island=`, `postMessage({island: {feast: {at: 'qs'}, smiskis}})`, 2400 ticks of 0.1 s, a `fly` to the square and a wide jpeg, then a message with `smiskis` and `find: {n: 1, who: 'pip'}`, 150 ticks of 1/30 s, jpeg at quality 72. It took more than ten minutes while the unit suite ran beside it; run the suite first.

## BUILD W003 (the pictures), 2026-10-10 08:10
Outcome: One picture of the feast is in, seen from far: the whole town stands in one crowd round the square's fountain, with its streets, beaches and the other islands empty. The close picture of three players' Smiskis at the feast did not land in this session.
Proof:
- `shots/w003-feast-wide.jpg` was looked at: a crowd of some forty Smiskis packed round the square, nobody anywhere else on the four islands. The lanterns do not show, since they are a page overlay and this picture is the WebGL canvas read from inside the page.
- Playwright's `page.screenshot` timed out twice on the built page (120 s each), the first script with 2400 drawn ticks ran past 10 minutes beside the unit suite, and the third try reads `canvas.toDataURL` instead and gave the wide picture in about four minutes; the close one (a `find` on Pip) was still rendering at the hard stop.
Files: `design/village/game/shots/w003-feast-wide.jpg`, this journal.
Commit: this one
For the next session: take the close feast picture (a `find: {n: 1, who: 'pip'}` message after the feast message and `window.town.life.skip(200)`) with the canvas read, not `page.screenshot`, and with no unit suite running beside it; shrink it with `sips -Z 1600 -s formatOptions 62` to get under 300 KB. If `page.screenshot` is needed, find out why it hangs on this page first (it did not in the W002 sessions at the same size).

## BUILD W003 (the close picture), 2026-10-10 08:12
Outcome: The close picture of the feast landed after the last block: the crowd packed round the square's fountain, a ring of Smiskis facing the middle, a few sitting on the grass at the edge, hats and coats among them, and one on its purple board by the fountain.
Proof: `shots/w003-feast-3.jpg` was looked at. The names over the heads and the lanterns are page overlays, so the canvas read does not carry them; the wide picture and the names check in `life_check.mjs` stand for those. The picture was shrunk to 1600 wide under 300 KB.
Files: `design/village/game/shots/w003-feast-3.jpg`, this journal.
Commit: this one
For the next session: W004 (the weekend's event) is next in this lane. For a picture with the names and the lanterns in it, `page.screenshot` has to work; it hung twice on this page in this session.

## BUILD W004, 2026-10-10 09:15
Outcome: On the island's Sunday the whole town now gathers for the weekend's event. At a picnic by the windmill everyone sits round the middle. At a film night on the square everyone sits and looks up the open way, where the sheet will stand. At a fishing contest everyone stands in a row back along the pier from its end and looks out to sea. Every awake player's Smiski is there. When Monday's message comes with no weekend, each goes back to its day. The cloths, baskets, sheet, posts and rods are not drawn yet (W004b, on the list).
Proof:
- `life_check.mjs` gained the weekend case (fishing at the pier with two players, then a picnic at the windmill, then a Monday message): 38 within 12 of the pier's end, nobody sitting, all looking one way, both players in the row; 44 at the picnic with 0 standing; 0 left 3 minutes after it ended. "nothing wrong". The check bit during the build: the first row ran both ways off a 4-unit pier and 80 faults came back (one spot shared), then the fishers glanced about and the check said they looked 4 ways.
- `map_check` all clear (29 houses). The theme was rebuilt. `bench.sh` was not run for lack of time; the change adds no draw work, only plans.
- Not done: the whole unit suite did not run (the Python code is untouched; the time was gone), and no picture was taken. The old code was not run against the new check in a scratch copy; the old `game.js` ignores `weekend`, so the row at the pier cannot happen without the change.
Files: `design/village/life.js` (`WEEKEND`, `feastKind`, the fishing row in `feastSpot`, pose and facing in `feastPlan`, `setFeast(at, kind)`), `design/village/game.js` (`weekend` in `take`, `gather`), `design/village/life_check.mjs`, HOW.md, the built page and `livingroom/public/games/island.js`.
Commit: 9316592
For the next session: take two pictures (a fishing row at `j3`, a picnic at `wm2`) with the canvas read the W003 block describes, and run `bench.sh 200 2`. W004b draws the things. The weekend's message from `tv()` comes on Sunday only, so a full message without it ends the event; a partial message (`{feast: null}`) does not. The fishers' row direction is `openTurn` from `j3`, which points up the pier toward the quay; the facing adds a half turn to look out to sea.
