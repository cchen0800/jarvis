# The journal of the days lane

Every session of the days lane (day and night on the island) adds one block
at the end. The main lane's journal is `JOURNAL.md`.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to.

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
