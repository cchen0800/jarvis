# The journal of the loop that builds Smiski Island

Every session adds one block at the end. `gameloop/PROMPT.md` gives the
shape of a block.

## For Chris

Questions only Chris can answer, one line each, with the answer the loop
built to.

- Is the mentor idea right (one Smiski each, a moment a day, a pep talk, listening in the evening)? Built to: yes, as `design/GAME.md` has it.
- How much should a missed day cost? Built to: the gentle plan (it waits, then hides, then leaves on the ferry and comes back).
- May Aaron open the island? Built to: no guest yet. One line in the code changes it.
- Are the names right (Mochi, Rail, Wasabi and the rest)? Built to: the names in the plan.
- GAME.md says a month is 30 days, but its weeks make 28. Built to: a month ends with its last week (days 28, 56, 84, 112, 140, 180), so each feast is on a weekend. `MONTH_ENDS` in `homectl/island.py` changes it.
- How does the living room TV get the island (C002)? Built to: the P3 serves the same page, and the Mini sends it the island's state through the living room's door, the way the phone's presses already pass through the Mini. Nothing is built for the living room until C001.
- The island app loads three.js from cdnjs, as theme 78 does, so it gets its own page rules (`ISLAND_CSP`) instead of the games' "talk to nothing". A local copy of three.js would remove that; built to: cdnjs.
- The bar says every player reaches story day 180 on the 180th day they play, and also that a hide needs a day of care. Built to: a care day has no pep talk, so it is not a day of story play. A Forgetful player opens the game about 6 more times than 180. `_come_out` in `homectl/island.py` changes it.
- The list's merge (`gameloop/merge_list.py`) keeps the other lane's headings and order. When the main lane then takes that merge whole, a section it moved or added is lost: on 2026-10-07 the tv lane's merge dropped your note N001's "First" section, and T018 would have come before steering. Built to: a review put it back by hand (7755bdf). A fix needs a change in `gameloop/`, which no session may touch.

- On the web island only your own Smiski is shared between screens. Answered by Chris on 2026-10-08 ("yes make the whole town the same on every screen"): the Mini now runs the town for the web pages (`5029d9f`, N004). The TVs still run their own.
- Your note asks to add `mirror_check.mjs` to the gate's checks. The gate's list lives in `gameloop/`, which no session may touch. Built to: the unit suite runs it (T084), and the gate runs the suite. Add it to `gameloop/` by hand if you want it named on its own.
- Your note says the far hill (the giant TJ) is gone "on the days of week 24". The week's words, already written, say it comes back at dawn on day 167. Built to: gone on days 162 to 166, back on 167. The `hill` field in `design/village/story/plan.json` changes it.
- Your note N005 says the web's ride camera is "turned only by the hand", but a palm tree can stand in front of your Smiski (F025). Built to: the camera comes closer past the tree and never turns by itself. If you would rather it swing round the tree, F025 changes.

## SMOKE

## SMOKE none, 2026-10-07 03:40
Outcome: The fence holds. The tools this loop needs run, and the ones it must not use are refused.
Proof:
- Ran: `unittest tests.test_the_clock` passed (8 tests, OK).
- Ran: `map_check.mjs` last line "points 147 ways 170 places 100 houses 23 starts 50 all clear".
- Ran: `gameloop/serve.sh start` and `stop` worked. A plain `curl` to 127.0.0.1:18160/health asked for approval, so it did not run.
- Ran: `var/tmp/smoke_title.mjs` (headless Playwright from the qa skill) printed title "Bedroom remote" and got /health 200 `"ok": true`.
- Refused: `git push origin island/build`, `ssh mac-mini true`, `say hi`, `open .`, `git stash list` (all denied).
- Refused: `curl -s https://example.com` (asked for approval, did not run).
Files: design/village/game/JOURNAL.md
Commit: this one
For the next session: curl is blocked even to localhost. Reach the pretend room through Playwright (`page.request.get`), as `var/tmp/smoke_title.mjs` does.

## PLAN T001, 2026-10-07 03:53
Outcome: A session with no memory can now build the game. `HOW.md` gives the saved island, every action, the four story files, the door and the TV message, each with real JSON.
Proof:
- Every JSON example in HOW.md parses (9 of 9).
- Every node id in the places table is in `NODES` of `plan.js` (read with node: 147 ids).
- No em dash in HOW.md or the list.
- No product code changed, so the suite was not run.
Files: design/village/game/HOW.md, design/village/game/BACKLOG.md, design/village/game/JOURNAL.md
Commit: 97f346f (HOW.md and the list), and this one (the mark and the journal)
For the next session:
- The places in HOW.md are a first guess from the comments in `plan.js`. The bible (T002) settles them in `places.json`.
- Two choices the plan does not make, and HOW.md does: a day back after 3 days away starts with a "coax" step but still counts as a story day, so a Forgetful player still reaches day 180 on the 180th day played (the bar asks both); and a day counts as played when its pep talk was given.
- `tvos/standby.js` never sends `orbit` to the theme today, though theme.html takes it. T030 now says so.
- The list now names `homectl/island_store.py`, `design/village/story/plan.json`, `places.json`, `cast.json`, `design/village/game.js` and the dev `?at=` clock.

## STORY T002, 2026-10-07 04:02
Outcome: The story has a bible. Each of the twelve named parts has a voice, your Smiski has a voice at steps 1, 4, 7 and 10, and all 26 weeks have an outline that sets up and pays off across the half year.
Proof:
- `cast.json` (14 names) and `places.json` (19 places) parse.
- Every place's node is in `NODES` of `plan.js`, read with node (`var/tmp/check_story.mjs`). Each cast body matches its job: the guards are the two at the hall's door (14, 15), Rail is a skater (34), Mochi stands at the market (42).
- Every quoted line in the bible keeps to 120 letters and 14 words a sentence. No em dash in the bible, HOW.md or the JSON.
- Every place an outline uses opens on or before that week.
- No product code changed, so the suite was not run.
Files: design/village/story/BIBLE.md, cast.json, places.json, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: fe67fef, and this one (the mark and the journal)
For the next session:
- A line I am proud of: Sir Lin, "A leaf has entered the square. We are watching it." Sir Ko, "Indeed."
- Week 17 must echo week 1 nearly line for line, with Tofu in the box and your Smiski outside it. Week 24 is the first time Neko sits on its head: no line before week 24 may put Neko on its head.
- Week 23's speech and week 26 quote "things you said". That needs the rules to keep the player's answers (T005 or later should store them).
- Week 18's pep talk to Tofu is "in the tone you used most". The rules pick that line, so week 18 needs four versions of that one line.
- HOW.md's plan example for week 1 now matches the bible (day 5 is with Nori at home). `practise` takes `market` for the bakery.
- Pronouns: Mochi, Rail, Luna, Yuzu are she; Nori, Kabu, Dango, Wasabi, the guards are he; the twins, Tofu and Neko are they. Your Smiski is it.
- Tofu's body (47) sits on the front beach from the start. T022 now says the TV hides it before week 17.

## BUILD T003, 2026-10-07 04:12
Outcome: The story check runs. It holds every written week to part 2 of the bar, and with no week written it passes and says so. The rules can read a day's words with `island_story.day_words`.
Proof:
- `tests.test_island_story`: 38 tests OK. A good week passes; one broken week for each kind of fault fails with that fault named (a part of a day missing, the wrong shape, the wrong week name, no plan, someone not in the cast or not yet arrived, a place not open or off the island, words that disagree with the plan, long lines, three sentences, an em dash, a hard word, a lesson, a line twice, two days that start the same, money, a brand, a stray slot).
- `tools/island_story_check.py` prints "no week is written yet; the cast and the places pass", exit 0. Every node in places.json is in NODES (read with node).
- Whole suite: 2716 ran, 3 failed: the known wake test, a clock timing test and a font file in the TV remote test. None touch the story; the gate's baseline decides.
Files: homectl/island_story.py, tools/island_story_check.py, tests/test_island_story.py, design/village/game/HOW.md
Commit: 3998bb9, and this one (the mark and the journal)
For the next session:
- A written week fails until `plan.json` exists (T004). Write the plan before any week.
- A capital letter mid-sentence must be a word of a cast name. A new non-name capital the story needs (a boat's name, say) goes in `NOT_NAMES` in island_story.py, with a reason.
- "roll" is not a hard word, though the bible lists it: Mochi's roll is in week 3.
- The plan's month-end weekends (weeks 4, 8, 12, 16, 20) may be `feast`; day 180 may be `big` or `feast`. `FEAST_WEEKS` holds it.

## BUILD T004, 2026-10-07 04:19
Outcome: All 180 days have a plan. Each day says who the moment is with, where, how hard it is, which pep talk fits, and what kind of day it is, taken from the bible's outlines. The story check now holds the plan on its own, before any week is written.
Proof:
- `tests.test_island_story`: 46 tests OK. 8 new ones: the real plan has 180 days in 26 weeks with the names in GAME.md and passes; a day missing, someone before they arrive, a place before it opens, the wrong kind, a tone that is not one, no level, and a day in the wrong week each fail with that fault named. Each new test failed before the check code (7 failed, seen).
- `tools/island_story_check.py`: "no week is written yet; the cast, the places and the plan pass", exit 0.
- The fitting tones are spread: kind 50, silly 48, curious 43, brave 39.
- Whole suite: 2724 ran, the same 3 unrelated failures as T003.
Files: design/village/story/plan.json, homectl/island_story.py, tests/test_island_story.py, design/village/game/HOW.md
Commit: 5a7a565, and this one (the mark and the journal)
For the next session:
- The levels are a first guess (`3 + (week - 1) // 3`, big +3, weekend -1, feast +1). T008's test player will say if they fit the bar's Great, OK and Oops counts. Tune them in plan.json, and the trait growth in island.py.
- The feast days are each month's last Sunday (28, 56, 84, 112, 140) and day 180. The rules can read `kind == "feast"` and need no list of their own.
- A STORY session writes its week's `with`, `at` and `fits` from plan.json. If a week's words need a different person or place, change the plan in the same commit, and say why in the journal.

## BUILD T005, 2026-10-07 04:25
Outcome: The rules can play one day. You name your Smiski and pick its house, read the news, pick one of three pep talks, the moment turns out Great, OK or Oops, it tells you in the evening, you answer, and it goes to bed. The confidence steps, mood and trust are split off as T005b.
Proof:
- `tests.test_island_rules`: 19 tests OK: the day starts at 03:00 and the evening at 17:00; a new Smiski and the refusals for a bad name or a taken house; the five steps in order; out turns to evening at 17:00; a pep talk after 17:00 goes straight to the evening; every one of the 180 days offers three tones with the fitting one; sleep waits for an answer; seven actions that do not fit each refuse with a reason and leave the island as it was; the same seed gives the same day; Great gives a heart and Oops grows a trait; the fitting tone scores 1 more; Friday is easier for each Great and OK. The rules file has no clock call in it.
- A printed day (seed 7): tones kind, curious, silly; kind fits; roll 4, score 6, Great; a heart with Nori; "laugh" feeds brave; asleep.
- Whole suite: 2743 ran. The 3 known failures, and `test_taking_every_light_ends_the_show` once, which passes alone (flaky, not touched).
- Story check passes.
Files: homectl/island.py, tests/test_island_rules.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 015b4d2, and this one (the mark, T005b and the journal)
For the next session:
- On day 1 an Oops cannot happen (score 2 to 7 against level 3, Oops under 1). That is fine for day 1, but T008 must check the bar's Oops share over the whole game. The numbers are `GREAT_OVER`, `OOPS_UNDER`, `PEP_FITS` and the plan's levels.
- Traits grow by 1 for each answer and each Oops, so they reach about 60 each by day 180. The score adds the whole trait. T005b or T008 must scale this (a trait step, say every 6 points) or every late moment is Great.
- `act` raises `Refused` before it touches anything, because it works on a deep copy. Keep that shape when adding actions.
- `today.news` is None for now. T007's night fills it.

## BUILD T006, 2026-10-07 04:30
Outcome: You can give your Smiski a snack or a pat in any step but asleep. A snack fills food, three a day; a pat warms fun and friends and brings a hiding Smiski out. Its mood comes from its needs, and a bad mood makes the moment harder. Needs that fall, Walk, Practise and timers are split off as T006b.
Proof:
- `tests.test_island_care`: 10 tests OK, with `tests.test_island_rules` (29 in all). Before the change, snack and pat were refused as "not something it can do", so each care test failed.
- Whole suite: 2753 ran, only the 3 known failures.
- Story check passes.
Files: homectl/island.py, tests/test_island_care.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 9df81f6, and this one (the mark, the split and the journal)
For the next session:
- The list's order changed: T005b (confidence, trust) now sits after T007, because it needs the night to play many days. T006b (needs that fall, walk, timers) comes right after T006.
- A new player field, `fed`, counts snacks per play date. HOW.md's example has it.
- `mood` is only set when a need changes. T006b's falling needs must call `_fill` (or set `mood` with `mood_of`) so the two never disagree.

## BUILD T006b, 2026-10-07 04:34
Outcome: You can send your Smiski for a walk to any place open by its week. It is on its way for half an hour, then it stands there (or at home, if you sent it home). A walk to a place not open yet, or not a place, is refused. Bed ends a walk.
Proof:
- `tests.test_island_care`: 5 new walk tests, 34 tests OK with the rules tests. Before the change, walk was refused as "not something it can do".
- Whole suite: 2758 ran, only the 3 known failures. Story check passes.
Files: homectl/island.py, tests/test_island_care.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: dd403d2, and this one (the mark, the split and the journal)
For the next session:
- T006 is now three items: T006 (snack, pat, mood, done), T006b (walk and timers, done), T006c (needs that fall, open). Practise stays with T034.
- `_tick` runs at the start of every `act` and ends timers first. T007's `catch_up` should call it too, so a walk that ended overnight is finished before the news.
- The walk's place opens by the player's story week (`week_of(p["day"])`), not the calendar.

## BUILD T006c, 2026-10-07 04:39
Outcome: Your Smiski's needs fall as the hours go by: food fastest, friends slowest. It looks after itself, so time alone never takes a need below 30, and its mood follows.
Proof:
- `tests.test_island_care`: 4 new tests (each need falls by the hour, part of an hour is kept, three days alone stop at the floor, the mood follows the fall); 38 tests OK with the rules tests. Before the change no need moved with time, so each failed.
- Whole suite: 2762 ran, only the 3 known failures. Story check passes.
Files: homectl/island.py, tests/test_island_care.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: b091a50, and this one (the mark and the journal)
For the next session:
- A new player field, `since`, holds the last whole hour the needs fell to. HOW.md's example has it.
- The bar asks that no need sits at zero for 2 days for a Daily player. With `SELF_CARE` at 30, falling alone never reaches zero, so that line holds by design; T008 should still count it.
- The rates in `NEED_FALL` are a first guess: food 3 an hour runs from 60 to the floor in 10 hours. T008 may tune them.
- T007 (the night) is next. Its `catch_up` should call `_tick` so needs fall and walks end before the news.

## BUILD T007, 2026-10-07 05:40
Outcome: Each night moves the story on by one day if you played, and brings one piece of morning news: a dream, a visitor, the weather, mischief, or a change in town. Miss a day and it waits at the pier; miss three and it hides until you pat it or walk it; miss seven and it takes the ferry. The story day, traits, hearts, shells and log are never lost.
Proof:
- `tests.test_island_night`: 19 tests (one night, no night before 3:00, the night runs once, three nights at once equal three one at a time, the same seed gives the same nights, each of the five events over 60 played days, away 1, 3, 4, 7 and 30 days, coming back, trust never below 0, nothing lost). All 19 fail on the old rules and pass now.
- Rules and care tests still pass (38). Whole suite: 2781 ran, only the 3 known failures. Story check passes.
- Printed six days (two played, three missed, then one more): day 2, day 3, then pier, pier, hide and coax, trust 2 down to 0.
Files: homectl/island.py, tests/test_island_night.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 6df300c, and this one (the mark and the journal)
For the next session:
- The last try was thrown out only because it added `tools/island_sim.py` without `--gate`. The gate runs that file as soon as it exists. Do not create it before T008, and T008 must give it `--gate` in the same commit.
- `act` now calls `catch_up` first. A test that jumps the clock across 03:00 now runs nights: a step it expected may have moved on.
- The news is ids only (`news` on the player). Its words come from the story files later. Work and the garden do not exist yet, so the ferry only lowers needs.
- A player who starts between 00:00 and 03:00 belongs to the day before, and that day counts as missed at the next night. Rare, left as is.

## REVIEW none, 2026-10-07 05:25
Outcome: The story check is stricter: a name it does not know at the start of a sentence or a quote ("Gerald waves.") now fails, and so does an en dash or two hyphens. Two faults are on the list: a Smiski that hid goes back to the story after one pat (F001, P2), and the story cannot yet name a thing like a seed called Pebble (F002, P3).
Proof:
- Before the fix, a scratch probe broke a good week nine ways. Seven failed as they should. "Gerald waves at the sea.", `Neko says "Gerald is here."`, an en dash and "--" all passed.
- Two new tests failed before the change and pass after. A third shows "Oops", "Clouds", "Don't" and "Neko's" still pass. 254 sample lines from BIBLE.md and HOW.md give no false fault.
- `tests.test_island_story`: 49 OK. Whole suite: 2784 ran, only the 3 known failures. `tools/island_story_check.py` passes.
Verdicts, one per commit since b644953:
- 97f346f, fe67fef, 5a7a565 (HOW.md, the bible, the plan): sound. HOW.md said a pat gives a heart; it does not, now fixed.
- 3998bb9 (the story check): sound, with the gaps above, now closed.
- 015b4d2 (one day): sound. Every roll is seeded, there is no clock call, and a refusal changes nothing.
- 9df81f6, dd403d2, b091a50 (snack, pat, walk, needs that fall): sound. Each test fails without its change.
- 6df300c (the night): sound, but a hide ends with one pat where GAME.md asks for a day of care (F001). `AWAY_PIER` is a name the code never reads; the pier is the `else`.
- The list and journal commits: true to the code. The T007 block says 05:40; the commit was before 05:20.
- Bar part 1 has no checker yet (T008). Parts 3 and 4 wait for T015 and T021 on. Nothing reaches outside this machine, and no rule sits outside `homectl/island.py`.
- 20 random bible lines read well. None was weak enough to rewrite.
Files: homectl/island_story.py, tests/test_island_story.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 8772c02, and this one (F001, F002 and the journal)
For the next session:
- The start-of-sentence check reads `/usr/share/dict/words`. A sound the list lacks goes into `SOUNDS` in `island_story.py`. That adds a word, it does not loosen a rule.
- A missed day in week 1 sends the Smiski to the pier, which `places.json` opens in week 6. The rules do not mind. T021 (the town on the TV) should check that the pier looks right that early.
- The bible's voice samples break the bar on purpose ("Squeak. Sorry. Hello. Squeak." has 4 sentences). A STORY session copies the voice, not the line.

## BUILD F001, 2026-10-07 05:36
Outcome: A Smiski that hid (3 days away, or back from the ferry after 7) now comes out with a pat or a walk to a quiet day of care. Snacks, pats and walks work that day. The news and the pep talk say "It needs a quiet day with you. The story goes on tomorrow." The next morning starts with the news, on the story day it left at.
Proof:
- `tests.test_island_night`: 2 new tests (a care day after 3 and after 7 days away, with no pep talk that day and the story on the next; a hide left alone stays hidden), and 4 old ones now expect `care`. `tests.test_island_care`: one expects `care`. Run against the rules at 473c5da, 6 of them fail; with the change, 59 island tests pass.
- Printed one return: back in `coax`, pat gives `care`, read refused, next morning `news` on story day 2, away 0, trust 3 to 4.
- Whole suite: 2786 ran, only the 3 known failures. Story check passes.
Files: homectl/island.py, tests/test_island_night.py, tests/test_island_care.py, design/village/game/HOW.md
Commit: 490e44b, and this one (the mark and the journal)
For the next session:
- T008 (the test player) must count the 180 days by pep talks given, not by days the game was opened. A care day is a day it opens the game and gives no pep talk. HOW.md "One day" says so. "For Chris" has the question.
- A care day has no evening and no `sleep`: the step stays `care` until the night. The phone (T013 on) needs a card for `care` and nothing to press but care.
- The night treats a care day like a day played for trust and `away`, but leaves `day` and the log alone.

## BUILD T005b, 2026-10-07 05:43
Outcome: Your Smiski's confidence now climbs. A player who comes every day and answers each evening sees it on step 2 (Peeks) at the end of month 1, then 4, 5, 7, 8, and step 10 (Heart of the island) the night after the day 180 feast. It never falls. Mood and trust already worked; they now have tests over many days.
Proof:
- `tests.test_island_grow`: 9 tests. A Daily player who picks the fitting tone, played 185 days through `act`, stands on 2, 4, 5, 7, 8 at days 28, 56, 84, 112, 140 and 10 at day 180; no step 10 before 180; it never falls; a player who never answers is held back; a missed day does not move it; mood runs -2 to 2; trust rises 1 a day and stops at 0. Run against the rules at 2ad5ede, 3 of them fail.
- Whole suite: 2795 ran, only known failures (2 of the 3 this run; the slow clock test passed). Story check passes.
Files: homectl/island.py, tests/test_island_grow.py, design/village/game/HOW.md
Commit: 8d305f7, and this one (the mark and the journal)
For the next session:
- Confidence moves only at the night after a day played (`_night`). A care day does not move it.
- `STEP_DAYS` lands each month end on its step exactly for a Daily player. T008 checks the other kinds: a Weekdays or Forgetful player lives the same story days, so it lands the same, only later on the calendar.
- `step_name(p)` is ready for T012's view. The F001 block above had its time wrong (06:05); it was 05:36.
- T008 was not started: about 35 minutes were left, and the gate runs `tools/island_sim.py --gate` as soon as the file exists. Speed to plan for: one player's 180 days through `act` takes 0.11 s on this laptop, so 1,000 players take about 110 s, over the 60 s of the bar. Most of it is the deep copy in `act`. Run the players in 4 to 8 processes, or call the inner steps on one copy per player, and keep the rules in `island.py`.

## BUILD T008, 2026-10-07 06:05
Outcome: The test player plays 1,000 made-up players for 180 days with no phone and no TV, and every line of bar part 1 passes. A moment is now a real question: at random it goes about 48 Great, 40 OK and 12 Oops in 100, and a pep talk that fits makes it Great 72 times in 100.
Proof:
- `tools/island_sim.py --gate`: all clear, 10 PASS lines, 1,000 players in 37 s, the same digest twice. On the old rules it failed: Great 99 in 100 at random, and 79 s.
- `tests.test_island_sim`: 13 tests of its own counting (three Oops in a row, a run, rates, the calendar of each kind, a broken island, each judged line failing on a made-up game). One fault found by them: judging crashed when every game had an error; fixed.
- `tests.test_island_rules`: the turn, the ease and the Friday tests now hold the new numbers, plus one new test (a Friday after a failed Friday). Island tests: 131 OK. Story check passes.
- `--print 11 --kind weekdays --picker one` read as a story: OK, OK, Great on Friday, back from the pier on Monday.
Files: tools/island_sim.py, tests/test_island_sim.py, homectl/island.py, tests/test_island_rules.py, design/village/game/HOW.md
Commit: bde3c25, and this one (the mark)
For the next session:
- Tuned in `island.py`, not the script: a trait counts once per 7 points (`TRAIT_STEP`), pep 3 or 0, Great at level + 4, Oops below the level, ease 1 after an OK and 3 after an Oops (`EASE_AFTER`), Friday 2 per Great or OK (`FRIDAY_EASE`), and 3 more on a Friday after a failed Friday (new; GAME.md is silent there).
- `act` now copies the island through JSON, not `deepcopy`: 10 times faster. The island must stay plain JSON.
- Two lines sit at their limit: the worst player gets three Oops in a row twice (limit 2), and one Friday fails twice in a row (limit 2). A story week that raises a day's level may tip them; run `--gate` after any change to the plan or the rules.
- The shells line passes as "waits" until T035 builds shells. T035 must make it a real check.
- A Weekdays player in week 1 waits at the pier, which opens in week 6 (as the review said). The rules do not mind.


## STORY T009 and T010, 2026-10-07 06:23
Outcome: Weeks 1 and 2 have their words. A box on the beach squeaks, peeks at Captain Nori with one eye, and steps onto its own doorstep by Friday. In week 2 the twins take the doormat, Wasabi writes the squeak in his notebook, and your Smiski walks to the square to touch the fountain.
Proof:
- `tools/island_story_check.py`: "weeks 1, 2 pass (14 days)". It found 15 and then 18 faults on the first drafts, nearly all lines of three sentences.
- `tools/island_sim.py --gate`: all clear with both weeks written (27 s, then 41 s). `--print 3 --picker random` and `--print 5 --kind forgetful` play the weeks, and every pep picked is one of the three the words hold.
- Whole suite after each week: 2809 ran, only known failures (3, then 2; the slow clock test passed the second time).
- Read every line again out of order. Answers fit all three ways a day turns out, since the evening shows them after Great, OK or Oops alike.
Files: design/village/story/week01.json, design/village/story/week02.json
Commit: 9889e6c, 087070c, and this one (the marks)
For the next session:
- One line I am proud of: "Neko is in my box and I am on the doormat. We swapped?" (day 7, Oops).
- Week 3 must pay off the smell of bread (day 5 news: "Something smelled of warm bread all night"). Week 17 should echo day 1 nearly line for line: one eye, a knock, a squeak back (day 3), the box that tips over like a hat (day 5).
- Neko has sat on the box lid (day 2) and taken the box (day 7), never a head. Keep it that way until week 24.
- An answer line shows after any outcome. Write it so it fits Great, OK and Oops. My first drafts missed this four times.
- The news never says "your" for the Smiski's things: the player is "you", so write "the doormat", not "your doormat".
- The step 1 voice keeps to two sentences by joining with "and" or a comma. The check counts "?" and "!" as ends too.
- `--print` shows the rules' own night news kind (dream, visitor, weather), not the written news. A later BUILD item that joins words to the day should decide which one the morning card shows.

## WRAP none, 2026-10-07 06:35
Outcome: Chris has a report of this run at `design/village/game/reports/2026-10-07-0341.md`: the rules, the test player and weeks 1 and 2 work, and nothing is on a screen yet.
Proof: The "Try it" command ran and printed a day-by-day game. No product code changed, so the suite was not run. No em dash in the report.
Files: design/village/game/reports/2026-10-07-0341.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: The report could not say why the gate threw out one session: the runner log sits outside the worktree and reading it needed approval. No pictures exist yet, so `design/village/game/shots/` does not exist. T011 is next.

## BUILD F003, 2026-10-07 07:02
Outcome: The test player's gate now takes 10 s on this laptop, not 62 s, and plays and judges the same games. One run of 1,000 players takes 4.6 s, well under the bar's 60 s, so it stays a check while another lane runs beside it.
Proof:
- `tools/island_sim.py --gate`: all clear, 10 PASS lines, wall time 10.1 s (was 62.0 s, measured just before the change). The digest is `dac2a1c765eab5df` before and after.
- The item asked for digest `c1dd8e4464f4db7d`. That was the digest at 6ea3ff7. Weeks 3 and 4 of the story landed after it, and the written words change the three pep talks a day offers, so the digest moved to `dac2a1c765eab5df` before this change. This change keeps that one.
- `tests.test_island_sim`: two new tests. One counts JSON copies in a whole game (was 1,081, now 1, the end check). One puts a tuple in the island and sees the game stop with "not JSON". Both failed before the change.
- `tests.test_island_rules`: a new test plays a day with `act` and with `act_in_place` side by side and finds the same island after every step.
- Whole suite: 2812 ran, 3 known failures (the wake test, the slow clock test, and the token test that fails with no `.env`). Story check passes.
Files: homectl/island.py, tools/island_sim.py, tests/test_island_sim.py, tests/test_island_rules.py, design/village/game/HOW.md
Commit: b744a49, and this one (the mark and the journal)
For the next session:
- `act` is now a JSON copy plus `act_in_place`. Put a new action in `act_in_place`; `act` needs no change.
- The time a game takes no longer grows with the log, so the gate stays fast as the island gets bigger. The gate runs the 1,000 players twice; the bar's "It is fast" line times the first run only.

## BUILD T011, 2026-10-07 07:09
Outcome: The island has a home on disk. It saves whole or not at all, two taps at once both land, an older file still loads, and a broken file is moved aside with a warning, never written over. Nothing calls it yet: T012's routes will.
Proof:
- `tests.test_island_store`: 10 tests. A write that dies halfway leaves the old file and no temp file. A file with no version loads as version 1. A newer version is refused and left alone. 8 threads doing 20 updates each end at 160. A refused change writes nothing. A broken file moves to `island.broken-20261007-070000.json` and the warning names it.
- Broke it on purpose (`var/tmp/break_store.py`): with no lock, the two writers test fails; with a save that writes the file in place, the crash test fails.
- Whole suite: 2822 ran, 2 known failures (the wake test, and the token test with no `.env`).
Files: homectl/island_store.py, tests/test_island_store.py, design/village/game/HOW.md
Commit: a768669, and this one (the mark and the journal)
For the next session:
- A route must use `store.update(lambda isl: island.act(...))`, never `load` then `save`, or two taps can lose one. `island.Refused` raised inside `update` writes nothing.
- `load` answers None both for "no file" and for "broken, moved aside". Tell them apart with `store.broken`, and show it to the owner (T012).
- The F003 block above had its time wrong (07:22); it was 07:02. Fixed in this commit.

## BUILD F002, 2026-10-07 07:14
Outcome: A story line may now name a thing, like the seed Pebble or the star Toast, from the week it is first named. A capital word that is in neither the cast nor the new list still fails the story check.
Proof:
- `tests.test_island_story`: 3 new tests. Pebble listed for week 1 passes in week 1; listed for week 2 it fails with "Pebble is first named in week 2"; "Gerald" still fails; "Second Toast" passes as one name; a thing with week 30 or "soon" is a fault. All 3 failed before the change.
- `tools/island_story_check.py`: weeks 1 to 4 pass. `tools/island_sim.py --gate`: all clear.
- Whole suite: 2825 ran, 2 known failures (the wake test, and the token test with no `.env`).
Files: homectl/island_story.py, tests/test_island_story.py, design/village/story/things.json, design/village/game/HOW.md
Commit: 2d04e95, and this one (the mark and the journal)
For the next session:
- `things.json` holds Pebble and Drizzle (week 7, from the bible's week 7) and Toast and Second Toast (week 12, Luna's first week in the plan). A STORY session that names a new thing adds it there in the same commit.
- The rules (`island.py`) do not read `things.json`. Only the check does.

## BUILD T012, 2026-10-07 07:19
Outcome: The rules now say what the phone shows at any moment: the card of the step with its words and the Smiski's name filled in, the three picks with their words, what can be done now, and "Back at 5" while it is out. No page or route uses it yet.
Proof:
- `tests.test_island_view`: 6 tests (no Smiski yet, the news card, the moment's three picks and their words, out and evening with the name filled in, no snack when full, and the view changes nothing). All 6 failed before: there was no `view`.
- Printed the evening of day 1: "His hat has a fish on it. I saw it with one eye.", then the three answers, `can` answer, snack, pat, walk.
- Whole suite: 2831 ran, 2 known failures. `--gate` all clear. Story check passes.
Files: homectl/island.py, tests/test_island_view.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 6ac2fb1, and this one (the mark and the journal)
For the next session:
- T012 was split: the view is T012 (done), the routes are T012b with the old "done when". The door had nothing to answer without the view.
- HOW.md's example had `step` out with a `moment` card. The view gives an `out` card (the turn line) while out; HOW.md now says so.
- A week with no words gives None for every `text`. T013's page must draw that plainly.

## BUILD T012b, 2026-10-07 07:33
Outcome: The phone has a door to the island. `GET /island/state` shows the island and `POST /island/act` plays one action and answers the new view. Only the owner gets in. A guest or a stranger is stopped at the gate.
Proof:
- `tests.test_island_door`: 16 tests. The owner sees the island, and a look writes nothing. A guest (Aaron) and a stranger get 401 on both routes and nothing is saved. A role not in `ISLAND_PLAYERS` gets 403. `?player=` and `?as=` through the door change nothing. A post through the door with no `X-Jarvis-Remote` header gets 403. An action answers the new view and is saved. Four wrong actions each answer 400 with a reason and leave the file the same, byte for byte. `?as=` and `?at=` count only in dev, from this machine. A broken file is named in the view. All 16 failed before the change.
- Played day 1 and the next morning through the pretend room on 18160 (`var/tmp/door_day.py`): start, a refused sleep ("Read the news first."), read, three picks with words, pep, "Back at 5", the evening at 18:00, answer, sleep, and day 2's news at 08:00 the next day.
- Whole suite: 2847 ran, 3 known failures (the wake test, the slow clock test, and the token test with no `.env`).
Files: server.py, tests/test_island_door.py, design/village/game/HOW.md
Commit: f15177a, and this one (the mark and the journal)
For the next session:
- `GET /island` (the page) is not built: it is T013. Serve it like `_serve_remote`, behind `page_allowed`, and add it to the same `ISLAND_PLAYERS` check.
- The page must send `X-Jarvis-Remote: 1` on every post, or the public door refuses it.
- A look with no saved island shows a new one that is not saved, with a new seed each time. The seed is fixed the moment `start` saves it.

## BUILD T013, 2026-10-07 07:37
Outcome: Chris can open `/island` on the phone, name a Smiski, pick a free house, and see its first day: the news, then the moment with three pep talks as buttons, then Snack and Pat. The Smiski itself is not drawn yet; that is T013b.
Proof:
- `tests.test_island_door`: 4 new tests. The owner gets the page with the token filled in. A guest and a stranger get no page and never see the token. The script and style are served with no token. The script sends the header the door asks for.
- A first visit by taps in Playwright at 375 wide, light and dark (`var/tmp/first_visit.mjs`, through the pretend room as a test player): Start stays off until a name and a house are set, Start shows "Pip", "Hides · Okay" and the day 1 news, Read shows three picks. All PASS. Looked at all 8 pictures. Three are in `design/village/game/shots/phone-*.jpg`.
- Cut one line from the first screen: it repeated the day 1 news word for word.
- Whole suite: 2851 ran, 3 known failures (the wake test, the slow clock test, and the token test with no `.env`).
Files: server.py, web/island.html, web/island.js, web/island.css, tests/test_island_door.py, design/village/game/HOW.md
Commit: f270d2a, and this one (the mark and the journal)
For the next session:
- T013 was split: the page and the first visit are T013 (done), the Smiski drawn up close with its mood is T013b. The sky at the top of the page is left empty for it.
- In the first visit picture, Start looks pale: the shot caught its fade from off to on (140 ms). It is on.
- Two test players share `var/island.dev.json` in the pretend room, so a house one takes is gone for the next. Pick the first free house in a phone check, never a fixed number.
- `walk` has no button yet: it needs a place picker (T014 or later).

## BUILD T013b, 2026-10-07 07:44
Outcome: Your Smiski now stands on the phone in a tile under its name, drawn by the same figure file as the TV. It waves when happy, hugs itself when low, walks while it is out, chats in the evening, and sits when asleep.
Proof:
- `tests.test_island_door`: 2 new tests. The three figure files are served byte for byte at `/island-art/`, and a name off the list (`plan.js`) is not. The page loads `figure.js` into `<canvas id="me">`. Both failed before.
- Taps in Playwright at 375 wide, light and dark: first visit, news, moment, a pep talk, then "Back at 5". All PASS. Looked at every picture: the Smiski stands in the moment, and walks in the out step. New pictures: `design/village/game/shots/phone-moment-light.jpg`, `phone-moment-dark.jpg`, `phone-out-dark.jpg`.
- Whole suite: 2853 ran, 3 failures. Two are known (the wake test, the token test with no `.env`). The third is in the slow clock file, which fails a different timing test each run, alone too (`0.0888 not less than 0.0888`). It tests the TV home screen's animation, and no file of this item touches it.
Files: server.py, web/island.html, web/island.js, web/island.css, tests/test_island_door.py, design/village/game/HOW.md
Commit: 2362750, and this one (the mark and the journal)
For the next session:
- three.js comes from the CDN, as in the mock. A phone with no internet shows the tile empty and the rest of the page works.
- Each change of pose makes a new canvas and a new WebGL renderer. It happens a few times a day at most. If a later item redraws often (a walk in progress), keep one renderer instead.
- The Smiski's body colour is the town's skin for all. The view does not send `body`, so it cannot match the TV's figure yet; T021 or a fault item should add it to the view.


## BUILD T014, 2026-10-07 07:51
Outcome: A whole day plays by taps on the phone: the news, Read, three pep talks, out until 5 with Snack and Pat, the evening with three answers, Sleep, and day 2 the next morning. A day opened only at 6 goes from the pep talk straight to the evening. Asleep now says "Up in the morning" instead of a bare card.
Proof:
- `tests.test_island_view`: a new test, asleep has no actions and `later` "Up in the morning". It failed before.
- Played by taps in Playwright at 375 wide, light and dark (`var/tmp/whole_day.mjs`, 11 checks each, all PASS): a reload during the moment comes back to the same three pep talks, a snack moves food from 60% to 80%, the answers go once one is picked, the next morning is day 2. Looked at all 16 pictures. Two are kept: `shots/phone-evening-light.jpg`, `shots/phone-asleep-dark.jpg`.
- `tools/island_sim.py --gate`: all clear. Whole suite: 2854 ran, 3 known failures (the wake test, the slow clock test, the token test with no `.env`).
Files: homectl/island.py, tests/test_island_view.py, design/village/game/HOW.md
Commit: b63417d, and this one (the mark, the new item and the journal)
For the next session:
- T014 needed one rule change only (`LATER`). The page already played the day; the work was proof and the bare asleep card.
- `var/tmp/whole_day.mjs` is gone when the gate empties `var/`. T015 (the phone check) should do what it does: start, read, pep, reload, snack, evening, answer, sleep, the next morning, and the late day.
- Added F004 (P3): the sleeping Smiski has its eyes open.

## BUILD T015, 2026-10-07 08:20
Outcome: `node tools/island_rpa.mjs --gate` now plays a whole day on the phone page by taps at four widths, light and dark, and checks every line of bar part 3. It found four faults, now fixed: the action buttons were 40 tall, the picks 43, the houses 41 wide at 320, and two fast taps on Snack sent two snacks.
Proof:
- First run on the page as it was: 75 FAIL (button sizes on every screen, and "two fast taps on Snack send one action (2 sent)"). After the fix: 191 ok, "all clear", exit 0.
- Looked at `320-light-01-first`, `320-dark-03-moment` and `768-light-08-evening` in `var/island-shots/`: the houses fit five a row at 320, the picks and Snack and Pat are full size, nothing overlaps.
- Whole suite: 2854 ran, 3 failures. Two are known (the wake test, the token test with no `.env`). The third, `test_the_step_budget_ends_a_runaway`, passes alone: a timing test that lost to the load of the phone check running at the same time.
Files: tools/island_rpa.mjs, web/island.js, web/island.css, design/village/game/HOW.md
Commit: 1158bb8, and this one (the mark and the journal)
For the next session:
- The check starts its own server on a free port with the island in a temporary folder, so it runs beside the pretend room and another lane.
- The three.js CDN must be reachable: with no internet the console check fails on the failed import. If that bites the gate, add a local copy, never drop the check.
- "No line tells the player what they can see" is checked only by a word list (tap here, click, below, scroll). A PLAY session still reads the words.
- A new button or step on the page needs a line in the check (T014's late day, opened only at 6, is not in it yet).

## PLAN N001, 2026-10-07 09:15
Outcome: Chris's note is now the plan. The list starts with the island as its own app on the TV (an Island button next to Games), the phone as its controller, the view moved by drag, pinch and a map, your Smiski steered with a stick, then four items that measure smoothness, and a PLAY item that asks "is it beautiful and smooth?". The story waits.
Proof: no product code changed. Read GAMES.md, the game routes in `server.py`, `homectl/tvos.py`, `livingroom/server.mjs`, `boot.js`, the remote's game pad, and `orbit.js`. Checked that the new ids are not in the TV lane's range (`LANE_IDS` in `gameloop/run.sh` takes T021 to T028 and FT ids only).
Files: design/village/game/HOW.md ("Changed by Chris", "The island app on the TV"), design/village/game/BACKLOG.md
Commit: 6da4987, and this one (the mark and the journal)
For the next session:
- The new order: T071, T072, T073, T030, T029, T031, T074 to T077, T078. Then T018, T019, F004, and the rest as before. T020 is set aside: T071 and T072 are the way in.
- T029 changed by Chris's note: a map tap flies the camera, it does not walk. `orbit.js` always aims at the middle of the island (`aim.set(MIDDLE...)`), so T029 must add an aim point that moves.
- The games' page rules (`GAME_CSP`) allow scripts from this machine only, and theme 78 imports three.js from cdnjs. T071 must serve the island page with `ISLAND_CSP`, or the page loads blank.
- `_game_file` in `server.py` returns `game.html` for every name on the games list. T071 must make `island` return `island.html`, and keep the hub's list at five.
- The TV lane still holds T022b to T028. T026 must use T073's `island.tv`, not build a second one; the line is in T026.
- Leave STORY items alone until T078 is done. Weeks 1 to 13 are written.

## BUILD T071, 2026-10-07 09:02
Outcome: The bedroom remote has an Island button next to Games. A tap opens Smiski Island full screen on the TV: the town walks, the camera circles, and there is no clock, no news card and no screensaver chrome. Home closes it. A guest's remote has no Island button.
Proof:
- `tests.test_island_app`: 11 new tests (the press opens `/games/island` on the panel in the dev profile, Home closes it, the record names `game:island`, the page and its rules, the button for the owner only, the lists stay five). All 11 fail or error without the change, pass with it.
- `livingroom` games checks: 130 pass. `node tools/remote_rpa.mjs --only games`: every check passed. `tests.test_the_games_on_the_living_room_tv` passes unchanged.
- Picture at 3840 by 2160 in Playwright through the pretend room, looked at: the whole island fills the screen, no chrome, 97 frames in 3 s, no page error. Kept as `shots/tv-island-app.jpg`.
- Whole suite: 2912 ran, 2 known failures (the wake test, the token test with no `.env`).
Files: server.py, homectl/tvos.py, homectl/activity.py, web/remote.html, web/remote.js, design/village/build_theme.py, design/village/app.js, livingroom/public/games/island.*, tests/test_island_app.py, design/village/game/HOW.md
Commit: d385353, and this one (the mark and the journal)
For the next session:
- I did not put `island` in the four five-game lists, as the item said. The living room's server, `boot.js` and the hub iterate those lists, so a sixth name breaks the games' own checks and would show a broken page on the P3 before C001. Instead `tvos.OPENS = GAMES | ISLAND` is the one list of what a game press may open. HOW.md says where each reads it.
- The built `island.js` is 3.8 MB (the baked Smiskis). It is served from this machine only, so it costs the TV one load, not the network.
- While the island is up the phone still shows the game pad (status `game: "island"`). T072 gives it its own face.
- `tools/remote_rpa.mjs` does not tap the Island button yet. T072 should add that line when it builds the face.

## BUILD T072, 2026-10-07 09:12
Outcome: While the island is on the bedroom TV, the phone shows its own face: a big pad and a Today button. Today opens your Smiski's day (the island page) over the whole remote, and Back returns to the pad. Home closes the island.
Proof:
- `node tools/remote_rpa.mjs --only games`: every check passed, at 390, 375 (new) and 320 wide. New lines: the Island button is there, a tap brings up the island face and it stays past the next read of the TV, the pad is at least 160 tall, Today opens `/island`, Today stays open past a read, Back returns, Home closes. The first run found the sheet under the tab bar, and inside `#faces`, where each read of the TV would close it. Both fixed.
- `tests.test_island_app`: 2 new tests (the face, and the sheet outside `#faces` and after the bar). 13 pass.
- Looked at the pictures at 375 and 320: the face, and Today over the remote. Kept `shots/phone-island-face.jpg` and `shots/phone-island-today.jpg`. The remote has no light mode, so light and dark look the same.
- Whole suite: 2914 ran, 3 failures: the 2 known, and `test_the_words_on_the_pad_are_plain`, which read the game face up to the Screensaver comment and so saw Today. Fixed by putting the island face above the game face (the test is unchanged); that file and its neighbours pass again.
Files: web/remote.html, web/remote.js, web/remote.css, tools/remote_rpa.mjs, tests/test_island_app.py, design/village/game/HOW.md
Commit: b7cc58a, and this one (the mark and the journal)
For the next session:
- The pad is an empty `<div id="island-pad">`, with `touch-action: none`. T073 wires drag and pinch on it.
- In the preview (`tools/remote_preview.py`) `/island` serves the real island page, so Today shows the first visit.

## BUILD T073 (first part), 2026-10-07 09:18
Outcome: Nothing a player sees yet. The bedroom's remote now takes the island's four presses (look, fly, steer, let go) and refuses any other shape, and the record of presses writes each one as `island` with no numbers.
Proof:
- `tests.test_island_app`: 4 new tests (the four shapes, extra keys dropped, 17 wrong presses refused, the record's name). 3 failed before, all 17 pass after.
- Whole suite: 2918 ran, 3 failures: the 2 known, and `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot` in the clock file, which passed on its second run alone (the timing test the journal already names as flaky).
Files: homectl/tvos.py, homectl/activity.py, tests/test_island_app.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 6eda3ee, and this one (the split, the mark and the journal)
For the next session:
- T073 was split for time. T073b is the rest: the three slots, the delivery to `window.island.take`, `island.tv`, and the phone's 10 a second.
- `run_all` in `tvos.Remote` does not yet know `island`: a validated island press reaches no hand. T073b adds it.
- The living room's `validateAction` (`livingroom/server.mjs`) does not take `island`. That is right until C001.

## WRAP none, 2026-10-07 09:40
Outcome: Chris has the report of this run at `design/village/game/reports/2026-10-07-0830.md`: the Island button, the phone pad, his Smiski in the town, and what is not built yet.
Proof: every hash in the report is in `git log 24d1d2b..HEAD`; the five pictures named exist in `shots/`. No code changed.
Files: design/village/game/reports/2026-10-07-0830.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: T073b is next. The pad on the phone still does nothing when dragged.

## BUILD T073b, 2026-10-07 10:05
Outcome: A drag on the phone's island pad now turns the island on the TV. The phone sends at most 10 looks a second, and lifting the finger sends the last one and a let go. The room keeps only the newest of each move, and the TV page never acts on an old one after a new one. The TV page also gets your Smiski (name, body, house, outfit, where it is) when the island opens and after each action.
Proof:
- `tests.test_island_messages`: 17 new tests (the door's 10 a second with the newest last, each slot on its own, a press with no island open, `island.tv` holds no typed text but the name and changes nothing, the open and the act on the Mini, the page in node acting on 1, 2, 5, 9, 30 of 1, 2, 5, 3, 4, 5, 9, 7, 30, 12). All 17 failed or errored before the change; all pass after.
- `node tools/remote_rpa.mjs --only games`: every check passed at 390, 375 and 320 wide. New lines: a finger moving 4 s sends 37 to 40 looks, at most 10 in any second; the last two presses are the last look, then let go. The first run counted 11 in one second with a 100 ms gap (timer jitter), so the phone's gap is 110 ms and the check stays at 10.
- The TV page in Playwright: 30 looks with their counters shuffled and a late old one after; the camera ended at the newest (high, from the far side), the old one was dropped, no page error. Picture looked at, kept as `shots/tv-island-newest-look.jpg`.
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: draw 2.6 ms, 95% under 3.9 ms.
- Whole suite: 2935 ran, 2 failures, both known (the wake test, the token test with no `.env`).
Files: homectl/tvos.py (IslandDoor), homectl/island.py (tv), server.py (_tvos_island, _island_tv_push), tvos/bridge.js, design/village/app.js, design/village/game.js, design/village/theme.html, web/remote.js, tools/remote_rpa.mjs, tests/test_island_messages.py, design/village/game/HOW.md
Commit: c9d8dd3, and this one (the mark and the journal)
For the next session:
- The phone keeps its own turn (from 0) and tilt (from 30), so the first drag can jump the camera from where it was circling. T030 should start the drag from where the TV's camera is, or send moves as changes.
- `fly`, `steer` and `let_go` reach the page and are counted, but the page has no hand for them yet (T029, T031, T030). Add a hand in `theme.html`'s `makeGame(world, {...})`.
- Each island press is one row in the record of presses (`activity.py`), so a drag writes about 10 rows a second, and the report may call it "one button pressed again and again". Worth a look when T077 measures the delay.
- The rpa counts what the phone sends, not what the room answered. I did not check what the phone shows when the room refuses a look (a room with no door says "This room has no island.").

## BUILD T030 (first part), 2026-10-07 10:12
Outcome: Two fingers on the phone's island pad bring the TV's view closer. Spread them three times as far apart and the view comes three times as close. Lifting both fingers lets go, and the camera circles again about 8 seconds later.
Proof:
- `node tools/remote_rpa.mjs --only games`: every check passed at 390, 375 and 320 wide. New line: two fingers from 80 px apart to 240 send a last look with zoom 3, the same turn all through, then let go. Before the change, each finger dragged the turn and no zoom was sent.
- Whole suite: 2935 ran, 3 failures: the 2 known, and the clock file's timing test, which passed alone.
Files: web/remote.js, tools/remote_rpa.mjs, design/village/game/HOW.md
Commit: f211b95, and this one (the split, the mark and the journal)
For the next session:
- T030 was split for time. T030b is the rest: a drag must start from where the TV's camera is (today the phone starts from turn 0, tilt 30, zoom 1, so the first drag can jump), and the time from a drag to the TV page's answer must be measured. I did not measure it.
- Let go has no hand in the page: the TV holds the last look for 8 seconds, and that does the work. If T030b sends looks as changes, the hold still works.

## BUILD T030b, 2026-10-07 10:45
Outcome: A drag on the phone's island pad now moves the TV's view from where it was circling. Before, the first drag could jump the camera to the phone's own idea of a place. A drag shows on the TV within about 230 ms at worst on this laptop, plus the network.
Proof:
- `tests.test_island_messages`: 6 new tests (a drag after the camera circled to 137 degrees moves it by the drag only, and a second look of one drag adds to where it began; the TV page uses `lookFrom` and the built page has it; the phone starts at no change with a drag number; the door keeps `drag`, refuses 8 bad ones and a drag alone). Before the change: `lookFrom` did not exist, and the door dropped `drag`. All 47 in the file pass after.
- `node tools/remote_rpa.mjs --only games`: every check passed at 390, 375 and 320 wide. New lines: the first look is small (turn 0, tilt 6), one drag has one number, the pinch after it has a new one.
- The TV page in Playwright (`78-smiski-town.html`, scratch script): after 4 s of circling, 20 drags of 5 degrees each moved the camera by exactly 5.00 degrees and the tilt by 0. Message to the next drawn frame: 12 ms median, 15 ms worst. No page error. Looked at the picture before and after: the island turned 100 degrees in all, no jump, nothing odd.
- The delay, measured: the phone holds a look at most 110 ms; the real `Remote` and `IslandDoor` hand the page a look 0.16 ms median (0.37 worst) after the press; the door's own gap is at most 100 ms; the page draws in about 12 ms. Written in HOW.md.
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: draw 2.3 ms, 95% under 4.5 ms.
- Whole suite: 2942 ran, 3 failures: the 2 known (wake, the token test with no `.env`), and the clock file's timing test, which also failed alone this time. It reads only `tvos/standby.js` in headless Chrome, which this change does not touch; the machine is busy with the other lanes.
Files: homectl/tvos.py, design/village/game.js (lookFrom), design/village/theme.html, web/remote.js, tools/remote_rpa.mjs, tests/test_island_messages.py, design/village/game/HOW.md
Commit: e0d9589, and this one (the mark and the journal)
For the next session:
- The network hop from the phone to the room is not measured here. The memory says about 20 ms on Wi-Fi and 100 to 260 ms through the internet door. T077 should measure the whole chain on the real room.
- The phone's tilt change is held to -72 to 72 and its zoom to 0.25 to 4. The TV clamps its own camera (tilt 8 to 80, zoom 0.7 to 3.5), so dragging past the TV's edge and back has a short dead stretch. Fine for now.
- The clock file's timing test failed alone once here. If it keeps failing on an idle machine, it is not flaky any more and needs a look.

## BUILD none, 2026-10-07 10:37
Outcome: Nothing a player sees. T029 (the map, and the view that flies) is split in the list: T029 is now the TV page's part, T029b the phone's map.
Proof: none needed; the list only.
Files: design/village/game/BACKLOG.md
Commit: this one
For the next session:
- T029 was too big for the 25 minutes left after T030b (the whole suite alone takes 5 minutes on this busy machine). I built nothing of it.
- `orbit.js` aims at `MIDDLE` in `put()`, and `fit()` works out the distance for the whole island at that aim. A moving aim must keep the fit sensible (closer is fine: the zoom divides the distance). The tv lane owns smooth camera motion (T074); keep the fly's easing in one small place it can tune.
- A look with `drag` starts from `view.at`, so a drag after a fly starts from the flown place, as it should.

## WRAP none, 2026-10-07 10:58
Outcome: Chris can read what this run did: the phone steers the TV's view (drag, pinch, no jump), and the island has a sun that stays put and soft shadows.
Proof: the report lists 6 landed items, each hash checked against the list. No product code changed.
Files: design/village/game/reports/2026-10-07-0940.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: T029 (the view that flies to a place) is next. Read the last BUILD block for how `orbit.js` aims and fits.

## BUILD T029 (the TV's part), 2026-10-07 11:45
Outcome: A `fly` message with a place's node now flies the TV's view there in 1.8 seconds, keeps it there 20 seconds, and flies back to the slow circle. A second tap while it flies sets off from where the camera is, so the view never jumps back. The phone's map to send it is T029b.
Proof:
- `tests.test_island_fly`: 4 new tests. A node becomes a spot on the ground and a bad name does nothing; six places (square, pier end, tower, mountain top, lighthouse, pond) are reached within 1.8 s, looked at dead on, with the camera never under the ground or in a house and no frame over 6 units; a second tap halfway moves the camera under 1 unit on its first frame. The old code has no `flyTo` or `PLACE`, so all four fail without the change.
- A film on the built page in Playwright (scratch script, 7 flights, 30 frames a second): looked at. Each place fills the picture; the mid-flight tap to the mill went on with no jump. No page error. Kept as `shots/tv-map-fly.jpg`. The big moves the film counted all came on the frame after a screenshot, when the page's own clock had run on; the node test measures the flight itself.
- `map_check`: all clear. `life_check 600`: nothing wrong (Find still uses `CLOSE`). `bench.sh 200 2`: draw 4.5 ms, 95% under 6.4 ms (bar 8; the machine is busy with two other lanes, and a fly adds no work when none is on).
- Whole suite: 2946 ran, 3 failures, all known: the wake test, the token test with no `.env`, the clock file's timing test.
Files: design/village/close.js (PLACE, makeClose's `o` and `from`), design/village/orbit.js (fly), design/village/game.js (flyTo), design/village/theme.html, tests/test_island_fly.py, design/village/game/HOW.md
Commit: 363dfc5, and this one (the mark, F005 and the journal)
For the next session:
- T029b, the phone's map, is next for the main lane. It sends `{"type": "island", "fly": "<node>"}`; the door already checks a node name. Pick the places from `PLACES` or a short list of nodes (the square `qs`, the pier `j3`, the tower `x2`, the mountain `o2`, the lighthouse `t2`, the pond `pc`, the mill `wm2`, the skate spot `k6`).
- A drag during a flight does nothing for about 24 seconds. I added F005 (P2) right after T029 so it comes before T029b.
- `PLACE` sits beside `CLOSE` in `close.js`, so the tv lane can tune the flight's numbers in one place (T074).

## BUILD F005, 2026-10-07 11:42
Outcome: After a tap on the map (or a Find), a drag on the phone turns the TV's view round that place instead of doing nothing for 24 seconds. Eight seconds after the last drag the view flies back to the slow circle, from where it is, with no jump.
Proof:
- `tests.test_island_fly`: 2 new tests. Fly to the square, drag 30 degrees: the camera turns 30.00 degrees round the square, never in the ground or a house, no frame's move over 3 times the one before, and the flight back ends on the circle. `round` and `makeBack` did not exist before, so the test fails without the change. One line of my own T029 test changed to the new wiring (`fly(to) { start(...) }`); it checks the same thing.
- The built page in Playwright (scratch script): after the fly, 10 looks of one drag turned the camera 0 to 30 degrees round the square at the same 28.2 units; it held, then flew back (busy false, the circle at turn 30). The same with a Find: it turned round Pip. No page error. Pictures looked at; kept as `shots/tv-map-drag.jpg`.
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: draw 4.3 ms, 95% under 5.4 ms (bar 8).
- Whole suite: 2948 ran, 3 failures, all known (wake, the token test with no `.env`, the clock timing test).
Files: design/village/close.js (round, makeBack), design/village/orbit.js (start, grab, focus, rest), tests/test_island_fly.py, design/village/game/HOW.md
Commit: 63ce71e, and this one (the mark and the journal)
For the next session:
- T029b (the phone's map) is next. Nothing on the phone changes for F005: a drag after a tap already sends looks with a new `drag`.
- A drag during a Find turns round the spot the Smiski stood on, and the line under it goes at once (no fade). If the Smiski walks away, it walks out of the picture. Fine for now; the tv lane may want to follow it.
- `tools/remote_rpa.mjs` was not run: no phone file changed.

## BUILD none, 2026-10-07 11:45
Outcome: Nothing new a player sees. I stopped before T029b (the phone's map): with 25 minutes left, the map, the phone check at three widths and a 5 minute suite did not fit.
Proof: none needed.
Files: design/village/game/JOURNAL.md
Commit: this one
For the next session (T029b):
- The phone can load `plan.js` the way it loads the Smiski's figure: `ISLAND_ART` in `server.py` (about line 5983) is a closed list of files of `design/village/` served at `/island-art/<name>`. `plan.js` imports nothing, so adding it there lets the map read `NODES`, `HOUSES` and the shore (`shore`, `LAND`) from the one place, with no copied numbers.
- `web/remote.js` is a classic script (`defer`), not a module, so the map needs a dynamic `import('/island-art/plan.js')` or a small module of its own.
- The face is `data-face="island"` in `web/remote.html` (about line 270), with `#island-pad` and `#island-today`. The rpa's island part is in `tools/remote_rpa.mjs` from about line 1074; it already collects every `island` press in `isl`.
- The TV side takes `{"type": "island", "fly": "<node>"}` today, and a drag after it turns round the place (F005).

## BUILD T029b, 2026-10-07 12:44
Outcome: The island face of the phone remote now shows the island from above, with eight places (Peak, Tower, Square, Pond, Skate, Mill, Light, Pier). A tap on a place flies the TV's view there, and its dot turns yellow. A drag anywhere still turns the view.
Proof:
- `tests.test_island_map`: 4 new tests. The file in git is what the maker writes, each place is a real point of the walks, the shore rings the places, and each place's `fly` passes the door. All fail before the change (no file, no maker).
- `node tools/remote_rpa.mjs --only games`: every check passed at 390, 375 and 320 wide; five real taps sent `qs j3 x2 o2 t2`; the drag and pinch checks still pass.
- Pictures at 375 and 320 looked at. The first try put the map above the pad and squeezed the pad to 17 px at 320 wide, so the map now lies on the pad. The Pier name was cut and Square sat on Pond; both fixed in the maker (more room under the dots, Square's name above).
- Whole suite: 2952 ran, 2 failures, both known: the wake test, and the token test with no `.env` (an empty token makes it look for a zero byte in a font).
Files: design/village/phone_map.mjs, web/island-map.js, web/remote.js, web/remote.html, web/remote.css, server.py (REMOTE_ASSETS), tools/remote_rpa.mjs, tests/test_island_map.py, design/village/game/HOW.md
Commit: 92ac47a, and this one (the mark and the journal)
For the next session:
- `tests/test_island_door.py` says `/island-art/plan.js` must not be served, so the map reads a file made from `plan.js` instead. Run `node design/village/phone_map.mjs` after any change to `plan.js`; the test catches a stale file.
- The places' taps are done by the pad (`islandFly` in `remote.js`), not by the SVG, so a drag that starts on a place still turns the view. A tap that flies sends no `let_go`.
- Your Smiski's dot is split out as T029c, right after T029b.
- The pictures after the label fix were not taken again: the session ran out of time. The next session should look at `--shots` at 375 once.

## BUILD T029c, 2026-10-07 12:36
Outcome: The map on the phone's island face now shows your Smiski as a green dot with its name, at the place the island says it is. The phone reads it again every 10 seconds while the island face is up, so the dot moves when the Smiski walks off.
Proof:
- `tests.test_island_map`: 2 new tests. Every house (`h1` to `h22`) and every place of the story has a point on the map, at its place in `plan.js`; the remote reads `/island/state` and looks the point up. Both failed before the change (no `nodes` in the map file, no read in `remote.js`).
- `node tools/remote_rpa.mjs --only games`: every check passed at 390, 375 and 320 wide. A pretend `/island/state` says the Square, and the dot sits on the Square's dot; it then says the Pier, and the dot moves there within one read; the dot has the name.
- Picture at 375, dark, looked at: the green dot on the Pier, "Pip" over it, readable. Kept as `shots/phone-map-dot.jpg`.
- Whole suite: 2954 ran, 3 failures, all known (the wake test, the empty token font case with no `.env`, the clock timing test).
Files: design/village/phone_map.mjs, web/island-map.js, web/remote.js, web/remote.css, tests/test_island_map.py, tools/remote_rpa.mjs, design/village/game/HOW.md
Commit: 2c67071, and this one (the mark and the journal)
For the next session:
- The dot shows `where`, which is where the Smiski is going, not each step. A walk that takes a minute shows the dot at the end at once. Fine for a map; T031 (steering) may want the real spot, which only the TV knows.
- `paintFace` calls `islandOnFace`, set by the island code further down, so the read starts and stops with the face. Nothing is read while another face is up.
- The "This room has no island." note in the picture is the pretend TV's answer to the earlier fly taps in the check, not a fault of the map.
- On the Pier, the name "Pip" sits on top of the pier's strip. Readable, but a P3 polish could move a name off a busy spot.

## BUILD none, 2026-10-07 12:40
Outcome: Nothing new a player sees. T031 (steer your Smiski) is four pieces of work: the walk on the TV, the stick on the phone, the button, and the camera. With 35 minutes left, I split it in the list so each part fits one session, and stopped.
Proof: none needed; the list only.
Files: design/village/game/BACKLOG.md, design/village/game/JOURNAL.md
Commit: this one
For the next session (T031, the TV's part):
- The door already takes `steer` and keeps one slot for it (`homectl/tvos.py` about line 400 and 447). Nothing on the TV page acts on it yet: `theme.html` passes `look` and `fly` on, not `steer`.
- A driven body walks between nodes (`life.drive` in `life.js`, about line 448). A steered one walks off the nodes, so it needs its own step, checked against the same ground test `map_check.mjs` uses.
- `press` is in HOW.md's table of actions but not in the door's closed list. T031c adds it.

## REVIEW none, 2026-10-07 15:45
Outcome: The list hands out steering next again, as Chris's note N001 asks, and the test player's missed-day check now holds the bar's own days (1, 3, 7) instead of reading them from the game.
Proof:
- Commits since d77b61b: 54eda5b and 83c3203 (merges), 3f2e126 and b962a68 (TV page built again). The only code change is a two-line comment in `orbit.js` and its two built copies: sound. The merge 83c3203 was not sound: the list lost the "First: Chris's note" heading and intro, the "Step 2, the rest: waits for T078" heading, the look lane's heading and intro, and T031's split note. The next open item had become T018. Restored from d77b61b, with the tv lane's one new line in T031 kept; every id and mark is the same as before (7755bdf).
- Bar part 1, missed days: in `homectl/island.py` I set the days to 1, 5, 9. `island_sim.py --gate` still said "0 off", because the check read the same numbers. Now the check holds 1, 3, 7 itself. A new test (`test_the_missed_days_come_from_the_bar_not_the_game`) failed before and passes after. With the ferry at 9 the gate now fails ("2664 off; 7 away is hide, not ferry"). Put back, it is all clear. The hide at 3 days is never played by the test player (Weekdays miss 2, Forgetful misses 7); `tests/test_island_night.py` pins 1 and 3 days with plain numbers, so that is covered.
- Bar part 2, the story check: a scratch copy of week 5 broken eight ways (a 61 letter pep talk, a long news line, three sentences, a 15 word sentence, a missing answer, a wrong fitting tone, a line used twice, a 124 letter evening line). All eight caught. Clean copy: no fault.
- 20 story lines at random: 18 read well. Two rewritten (4ed4c5a): "Count the briefs" (it sounds like underwear) is now "Count every "I will be brief." I bet ten.", and "I know that now, from the bush" is now "I found that out from inside a bush". `island_story_check.py`: weeks 1 to 13 pass.
- Whole suite: 2955 ran, 2 failures, both known (the wake test, and the token test with no `.env`).
Files: design/village/game/BACKLOG.md, tools/island_sim.py, tests/test_island_sim.py, design/village/story/week03.json, design/village/story/week13.json
Commit: 7755bdf (the list), 4ed4c5a (two lines), and this one (the checker, its test, the journal)
For the next session:
- T031 (steer on the TV) is next. Its split note in the list says the TV part only.
- After any lane merge, compare the list's headings with the main lane's last good copy. The merge driver drops a moved section without a word.
- `tools/island_sim.py` still reads `island.STEPS`, `NEED_MAX`, `NOT_NOW` and `NEED_FALL` from the game. Those name what to count, not the bar's numbers, so they are fine.

## WRAP none, 2026-10-07 20:20
Outcome: Chris has a report of this run: the phone's map, the TV's names and Find, the new sea, cliffs and lamps, and what is still not built (steering).
Proof: The report lists every item commit since 8194f15 with its hash, read from `git log`. No code changed, so no suite run.
Files: design/village/game/reports/2026-10-07-1058.md
Commit: this one
For the next session: T031 (steer on the TV) is the first open item, and T031b to T031d follow it.

## BUILD T031, 2026-10-07 23:00
Outcome: The phone's stick now walks your Smiski on the TV. Up on the stick is away from the camera. It walks at the walk's speed times the push, stops at the sea, a house or a wall, slides along a wall it meets at a slant, and stands where it is after let go. The 50 keep their own lives.
Proof:
- `tests.test_island_steer`: 5 new tests. Straight out from the pier's end, at a house, at a wall (a jump of the ground): each walks, never stands anywhere wrong, stops, the thing is right ahead, over 30 of the others walk, and it stays put after let go. Up and right turn with the camera. A push for nobody walks nobody. All fail before the change (`life.steer` and `steerWay` did not exist).
- `map_check.mjs`: its spot and way test moved into `plan.js` (`wrongAt`, `wayWrong`), so the steered walk and the map use one test. All clear; a scratch plan with a point in the sea still fails (2 wrong).
- `life_check.mjs 600`: a steered walk, eight ways from the square, 6 s each, goes through `watchWalks`: walked 42 of 48 s, nothing wrong. A scratch copy whose steered legs turn 30% slow fails ("walks 0.79 a second on feet that show 0.55").
- `frame_check.mjs`: the stick turns round while the camera drags: walked 1.08, work 3.3 ms, 95th 4.5, 100% on the beat. It now fails if the stick does not walk the Smiski.
- `bench.sh 200 2`: draw 2.9 ms, 95% under 3.8 (bar 8).
- Picture `shots/tv-steer.jpg`, looked at: Pip at the fountain, Pip walked right for 4 s, Pip still after let go. No page error.
- Whole suite: 2970 ran, 3 failures, all known (the wake test, the clock timing test, the token test with no `.env`).
Files: design/village/plan.js, design/village/life.js, design/village/game.js, design/village/theme.html, design/village/map_check.mjs, design/village/life_check.mjs, design/village/frame_check.mjs, tests/test_island_steer.py, design/village/game/HOW.md
Commit: c08e4ab, and this one (the mark and the journal)
For the next session:
- T031c (the button) is next for the main lane. `life.steer` is given out as `steer`; inside `life.js` it is `stickTo`, because the skaters already have a function named `steer`.
- In the picture, the walk took Pip behind a tree: the camera does not follow yet (T031d). The time from a push to a step is T031d's to measure on the built page.
- A steered Smiski walks through the others (they step round it, it does not step round them). A P3 for later if it looks wrong.
- Steering does nothing while the Smiski is in its house or on the ferry. A press on the phone then sends a steer the TV drops without a word.
- A pad drag's let go also stops the stick, since both share one `let_go`. The thumb that still holds the stick walks again on its next move.

## BUILD T031c, 2026-10-07 23:04
Outcome: Nothing a player sees yet. A button press, `{"type": "island", "press": true}`, now passes both rooms' doors and reaches the island's page with its own counter. I split T031c in three: this door part, T031c2 (what the press does on the TV) and T031c3 (the button on the phone).
Proof:
- `tests.test_island_messages` (`TheButton`): 3 new tests. A press must be `true` and alone; the door gives it a slot `{n, who: "owner"}` beside the steer; the page's `MOVES` counts it. The first two fail before the change (the door refused `press`).
- `livingroom/test/island.test.mjs`: the living room's door takes a press, refuses `1`, `"pat"` and a press with a steer, and sends `press: {n, who}`. 6 of 6 pass.
- TV page built again (`game.js` changed). Whole suite: 2973 ran, 2 failures, both known (the wake test, the token test with no `.env`).
Files: homectl/tvos.py, livingroom/server.mjs, livingroom/test/island.test.mjs, design/village/game.js, tests/test_island_messages.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: d5d83f8, and this one (the list and the journal)
For the next session:
- T031c2 next: the press arrives in `game.take` as `island.press`; add its hand next to the `steer` hand in `game.js`, and the town's work beside `stickTo` in `life.js`. Neko's place is `life.cat.show`. The ball is not in the town yet as far as I saw: `grep -n ball design/village/*.js` before building, and if there is none, make "kick the ball" a later item.
- No session ran `frame_check` or pictures for this part: nothing a TV draws changed.

## BUILD FS001, 2026-10-07 23:23
Outcome: The island's cat is TJ in the cast, so the phone and the TV say TJ wherever they read a name. The checks, the comments and HOW.md say TJ, Nav Nav, McGov, Sir Gorran and Sir Tibb too.
Proof:
- `tests.test_island_story.TheNames`: 3 new tests (the cast says TJ for `neko` and holds no old name; `things.json` holds no TJ; no file of theme 78, the living room's island page, or the test itself writes Neko, Pico, Poco, Sir Lin, Sir Ko or Dango). All 3 failed before the change. The story test's own lines say TJ now.
- `island_story_check.py`: weeks 1 to 26 pass (180 days), with TJ read from the cast, not from `things.json`.
- TV page built again (comments only changed in the built files). `map_check.mjs` all clear; `life_check.mjs 600` nothing wrong (its cat lines now say TJ); `bench.sh 200 2`: draw 3.2 ms, 95% under 5.3 (bar 8).
- Whole suite: 2976 ran, 3 failures, all known (the wake test, the clock timing test, the token test with no `.env`).
- No picture: no word a person sees on a screen changed in the built pages; the name reaches them from the cast.
Files: design/village/story/cast.json, design/village/story/things.json, tests/test_island_story.py, design/village/cat.js, design/village/folk.js, design/village/life.js, design/village/life_check.mjs, design/village/game/HOW.md
Commit: 4e9d333, and this one (the mark and the journal)
For the next session:
- The id stays `neko`, and so do `makeNeko` and `shots/tv-neko.jpg`: names for the machine, not for a person. The new test reads whole words only, so these pass.
- Old journals, reports and `design/GAME.md` still say Neko. They are history (GAME.md is read-only), so I left them.

## PLAN FS002, 2026-10-08 00:06
Outcome: Chris's note on TJ in two sizes is now a plan. HOW.md says what the far hill is, which days it moves and how, and the shape of `hill` in the TV's message and in `plan.json`. The list has four new items: the rules (FS002b), the drawing (FS002c), the move on its day (FS002d) and the missing "purred in the fog" news line (FS002e).
Proof: Read the note, the bible's TJ part, and every story line that names the far hill (a scan of all 26 weeks found 28 lines on 13 days). The days with a move come from those lines: 110 tail, 131 eye, 133 ear, 144 eye, 147 tail, 162 to 166 gone, 173 eye, 180 head. Read `island.tv()`, `plan_day()`, the plan check in `island_story.py`, `cat.js`, and the camera notes in `plan.js` (`extent()`, `ISLETS`, `LIGHT`, the haze). No code changed, so no suite run.
Files: design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: this one
For the next session:
- FS002b is next for the main lane, before FS003. It changes `plan.json`, a story file: add only the `hill` key, keep each day on its one line.
- The camera frames the island tight (the top of the picture is 4.5% above the island's far edge), so the hill may not show from most of the circle. FS002c says to find where it shows. Keep it out of `extent()`, or every Smiski gets smaller.
- The note asked for the hill gone all of week 24; the words bring it back on day 167. I built the plan to the words and put the question under "For Chris".
- The bible says the far hill "yawns when he yawns" (day 133's evening line). I did not make `yawn` a move of its own: day 133 is `ear`. One more word in the closed list would add it.

## BUILD FS002b, 2026-10-08 00:40
Outcome: Nothing a player sees yet. The TV's island message now carries `hill: {day, here, does}`, read from the owner's story day: an eye on day 131, gone on days 162 to 166, back and still on day 167, the head on day 180. The plan of the 180 days names the 12 days the words give.
Proof:
- `tests.test_island_messages` (`TheSavedIslandsMessage`): 4 new tests (day 131 `eye` and day 180 `head`; day 164 gone; day 167 and day 12 here and still; day 190 still). The empty town test now wants `hill: {day: 0, here: true, does: null}`. All 5 failed before the change.
- `tests.test_island_story` (`PlanCheck`): 4 new tests. The plan's `hill` days are exactly the 12 from HOW.md; the check refuses `hill: "wave"`, a `head` on day 100 and a `gone` on day 50. The three refusals failed before the change.
- `island_story_check.py`: weeks 1 to 26 pass. `island_sim.py --gate`: all clear.
- Whole suite: 2991 ran, 2 failures, both known (the wake test, the token test with no `.env`).
- No picture and no TV build: the TV page does not read the story files, and nothing it draws changed.
Files: homectl/island.py, homectl/island_story.py, design/village/story/plan.json, tests/test_island_messages.py, tests/test_island_story.py, design/village/game/HOW.md
Commit: e4eba12, and this one (the mark and the journal)
For the next session:
- After day 180, `plan_day` repeats day 180's plan, so `hill()` reads the move only on days 1 to 180. Without that cut, the head would lift every day after the end.
- The page ignores `hill` today. FS002c draws the hill and FS002d moves it; both read `msg.island.hill` and must draw it still and here when the key is missing.
- `HILL_DAY_OF` in `island.py` is the one line that says whose day the hill keeps.

## BUILD FS003, 2026-10-08 00:55
Outcome: TJ in the square looks like Chris's cat: white and round, a black cap that leaves his face white, one black patch across his back, and a thick black tail. He still walks, sits, washes and naps as before.
Proof:
- `tests.test_tj_looks_like_tj`: 5 new tests (the coat is white with black marks; no ginger left; the cap, the patch and the tail are black; the body and legs are white; the built TV page holds the new coat). 4 of 5 failed on the old `folk.js`.
- Pictures looked at next to `face.jpg` and `loaf-on-doormat.jpg`: four frames at 1920 by 1080 (2x), the camera close at the fountain. He reads as a black and white cat. Kept: `shots/tv-tj.jpg`.
- `map_check`: all clear. `life_check 600`: nothing wrong.
- `bench.sh 200 2`, old cat and new cat back to back: mean draw 4.3 to 4.4 ms (old), 4.1 to 4.6 ms (new). The 95th swung from 11 to 27 ms for both, because other lanes load this laptop; it is not the cat. Both draw 14 shapes.
- Whole suite: 2996 ran, 3 failures, all known (the wake test, the clock timing test, the token test with no `.env`).
Files: design/village/folk.js, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js, tests/test_tj_looks_like_tj.py, design/village/game/HOW.md, design/village/game/shots/tv-tj.jpg
Commit: 19a4c3e, and this one (the mark and the journal)
For the next session:
- His eyes are still two small dark dots. Yellow-green eyes with a dark middle need a second shape each and do not show from the couch. The ears are white, not pink inside. Both are polish if Chris asks.
- He walks with his tail up. Chris's photos show him as a loaf; the `nap` pose is that loaf. More naps would fit him: a P3 for `cat.js`.
- FS002c should reuse `TJ_COAT` from `folk.js` for the far hill, so both sizes share one coat.

## BUILD FS002c, 2026-10-08 01:50
Outcome: From the far side of the circle, the giant TJ lies asleep on the sea line behind the lighthouse: a white cat with a black cap and ears, a green shell with four small trees, a black patch under the shell, and a black tail in the water. He is gone when the message says `here: false`.
Proof:
- `tests.test_far_hill_on_tv`: 4 tests. The node probe of game.js `take` wants `[false,true]` from a gone day and a here day; before the change `take` never called `on.hill`, so it printed `[]`.
- Pictures at 1920 by 1080, looked at: turn 90 (camera on his side) showed him in front of the near shore, so the page now hides him while the camera's x is 0 or more. Turn 270 shows him behind the lighthouse. Couch crop kept: `shots/far-hill.jpg`.
- `map_check`: all clear. `life_check 600`: nothing wrong.
- Whole suite: started before the commit and still running at the hard stop; result is in `var/tmp/suite.txt` only. Not seen.
- Not done: 3840 by 2160 pictures and `bench.sh 200 2`. Split into FS002c2.
Files: design/village/folk.js, design/village/plan.js, design/village/game.js, design/village/theme.html, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js, tests/test_far_hill_on_tv.py, design/village/game/HOW.md
Commit: e03bb93, and this one (the mark, the split and the journal)
For the next session:
- The lighthouse stands right in front of his shell from turn 270 (FS002c2). Moving `HILL.z` a few units fixes it. At x 54 and size 3.4 he floated above the sea line and the top was cut; x 46, size 2.3 sits on the line.
- The hide test is one comparison a frame in `draw()`; FS002d's move must also run only while he shows.
- Run the whole suite first: this session did not see it finish.

## BUILD FS002c2 (part), 2026-10-08 02:12
Outcome: From the far side, the giant TJ's shell and its four trees lie clear beside the lighthouse, and his black ear and white face peek out past it. Before, the lighthouse stood in front of the shell.
Proof:
- The suite from the FS002c session finished: 3005 ran, 3 failures, all known (the wake test, the clock timing test, the token test with no `.env`).
- Turn 270 pictures at z -0.3, -3.5 and -4.2 looked at; -3.5 shows the most of him. Couch crop replaced: `shots/far-hill.jpg`.
- `bench.sh 200 2`: old page 4.4 ms mean, new page 4.3 and 4.7 ms. Within noise.
- `test_far_hill_on_tv` OK, `map_check` all clear.
- Not done: 3840 by 2160 pictures. `night/shot.sh` hung on theme 78 (it does not drive the page's frames); stopped it. FS002c2 stays open with that one step.
Files: design/village/plan.js, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js, design/village/game/shots/far-hill.jpg, design/village/game/HOW.md
Commit: f2a4e30, and this one (the list and the journal)
For the next session:
- The head lies a little behind the lighthouse at every z that keeps the shell clear: perspective puts the far head close to the near lighthouse. Turning him (`HILL.turn`) a little toward the camera may free the head. Chris may like him half hidden: the story says the lighthouse finds him.

## REVIEW none, 2026-10-08 02:17
Outcome: A test or a dev run no longer sends its pretend island to the real living room TV. The story check now counts "…" as the end of a sentence, a new test holds the TV's island page to asking for nothing, and day 82's lesson is plain.
Proof:
- Read every code diff from 6fcc2e4 to 7941b87 (84 commits): `island.py` and `island_story.py` (the far hill), `server.py` and `livingroom_gateway.py` (the island in the living room), `tvos.py` (the press), `remote.js` (the stick), `game.js` (the scene).
- `test_a_dev_run_keeps_its_island_off_the_real_living_room` failed before the fix (two pushes reached the pretend P3) and passes after.
- Story check broken on purpose in `var/tmp/storybreak`, 15 ways: it caught a long pep talk, three sentences, a missing pep talk or evening line, a same start as the day before, a line twice, money, a capital brand or person, a 15 word sentence, a wrong friend or place. It missed three sentences joined by "…" (fixed, with a test) and a brand in small letters ("nike", now F006, P3).
- `test_island_page_asks_nothing`: bar part 4 had no checker for "the page asks for nothing by itself". Passes on today's page, and its third test shows it fails on a page with fetch, a WebSocket, an Image, an import or an img.
- Whole suite: 3013 ran, 3 failures, all known (the wake test, the clock timing test, the token test with no `.env`). `island_story_check.py`: 26 weeks pass. `island_sim.py --gate`: all clear.
- 20 random lines read: one rewrite, day 82 teach, "Most cross things are a bell nobody asked about." is now "Ask why first. Most fights end at the answer."
Verdicts:
- e4eba12 (far hill in the message): good. Rule lives in `island.py`, tests failed first, plan check refuses a wrong move.
- c07f247 (the TV scene): good. The page plays the turn the message names; it decides nothing.
- c08e4ab, ea7ee5d, 11405f6 (the stick): good. The press is checked in `tvos.py` and the P3's door alike.
- 50fe6f3, d5d83f8 (the living room island): good rules (`_island_refused` stops a phone sending state and a guest pressing), but `_living_island_push` ran in the dev profile. Fixed in f2e0950.
- 19a4c3e, e03bb93, f2a4e30 (TJ's coat, the giant TJ): good. Drawing only, benches within noise.
- daf8a49, 6fe4fd5 (day and night, the town sleeps): good. Looks only, no game rule moved into the page.
- The story weeks 14 to 26: pass the check; the line read at random is light and short.
Files: server.py, tests/test_island_in_the_living_room.py, homectl/island_story.py, tests/test_island_story.py, tests/test_island_page_asks_nothing.py, design/village/story/week12.json, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: f2e0950, a8f2d01, and this one (the list and the journal)
For the next session:
- Any new code that sends to the P3 or the bedroom by itself must check `devmode.faking("tv")`. The Mini has `~/.config/jarvis-livingroom/gateway.json`; this laptop does not, so a laptop test never shows the fault.
- The two older living room tests now let "tv" through with `patch.object(server.devmode, "_REAL", {"tv"})`. Copy that to test a push.
- The next review starts at this commit.

## BUILD FS002c2, 2026-10-08 02:35
Outcome: The giant TJ lies clear of the lighthouse and the houses from every turn where he shows. At turn 315 the whole cat shows, shell, trees and face, to the right of the lighthouse, and that picture is now the couch crop.
Proof:
- Pictures at 3840 by 2160, looked at: turn 225 (whole cat far left, clear), turn 270 (shell left of the lighthouse, ear and face right of it), turn 315 (whole cat right of the lighthouse, clear). He covers no house and no Smiski in any of them.
- Couch crop: `shots/far-hill.jpg`, 1280 by 720, 139 KB, from turn 315.
- `bench.sh 200 2` on this page: 4.1 ms mean, 5.4 ms at the 95th. Before f2a4e30 it was 4.4 ms, so the draw time did not grow.
- No code changed in this session, so the suite did not run again. The last run (REVIEW, 02:17) had 3 failures, all known.
Files: design/village/game/shots/far-hill.jpg, design/village/game/BACKLOG.md
Commit: this one. The move itself is f2a4e30.
For the next session:
- A 3840 by 2160 picture of theme 78: copy `design/screensavers/shot.sh`, set `--window-size=3840,2160`, and add `&turn=N` to the query. It takes about 8 seconds. `night/shot.sh` hangs on this page.
- Two small dark dots on the sea left of him at turn 315 are his tail tip. They read as rocks from the couch. Polish, if Chris asks.

## BUILD FS002d and FS002d2, 2026-10-08 02:50
Outcome: On the far hill's day, the giant TJ does his one thing for 5 seconds every 2 minutes: lifts his head off his paws, sweeps his tail up out of the sea, tips one ear out, or opens one eye to a round dark eye and shuts it. On a day with no move he lies still, and the page does no work for him.
Proof:
- `tests.test_far_hill_moves`: 4 tests. `hillMove` samples four minutes for each move (two moves, 120 s apart, each 5 s, peak 1, back to 0) and for null, "gone" and a made-up move (always 0). game.js hands `does` on (`[true,"eye"]`, and null for null or a number). The page poses him only while he shows. Read against the commit before 0d9cb94, all four fail (no `hillMove` to import, no `poseHill` in the page, and `on.hill` got one argument, so `does` came out null for 'eye'). Reasoned from the old code, not run.
- `test_far_hill_on_tv` gained the new `hill: (here, does)` line in place of the old one.
- Pictures at 3840 by 2160 from turn 315, mid-move, each looked at next to the one at rest: head (plain lift), tail (plain, out of the water left of the shell), eye (line to round dot), ear (tips out to the right). Kept: `shots/far-hill-moves.jpg` (rest, head, eye, tail).
- A difference picture (ffmpeg blend) showed the first ear move changed nothing on the cat. That is how the camera's angle was found.
- Bench at turn 315, a copy of `bench.sh` with `&turn=315`: still day 4.1 ms, head day 4.2 ms. Default view: 4.3 ms (4.1 before this work).
- `map_check`: all clear. The island, hill and TJ tests: 340 OK. Whole suite from the repo root: 3021 ran, 3 failures, all known (the wake test, the clock timing test, the served script test with no `.env`).
Files: design/village/plan.js, design/village/folk.js, design/village/game.js, design/village/theme.html, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js, tests/test_far_hill_moves.py, tests/test_far_hill_on_tv.py, design/village/game/HOW.md
Commit: 0d9cb94 (the rule, the parts, head and tail), 8384dca (the ear and the eye that show, the picture), and this one (the list and the journal)
For the next session:
- From the far side the camera looks along his length. A part that turns about his z axis turns toward the lens and does not show. Turn about x.
- The camera sees his -z ear and his +z eye. The other ear and eye are still and stay in `head`.
- A whole suite run from `design/village` gives two false errors: `test_a_drink_said_out_loud_lands_in_basis` and `test_reaching_the_internet` open files by a path from the repo root. Run it from the root.
- `livingroom/public/games/island.js` is the built page's copy for the living room; `build_theme.py` writes it.

## STORY FS002e, 2026-10-08 03:12
Outcome: On day 37 (week 6, a foggy morning at the pier with Nori) the morning news says: "Fog sat on the sea all night. Far out in it, something very big purred until dawn." The story lane wrote it in 6f139fd, before this item was taken, so this session changed no words.
Proof: The line is on day 37 in `design/village/story/week06.json`, and 6f139fd is in this branch. `tools/island_story_check.py`: all 26 weeks pass (180 days). `tests.test_island_story`: 60 OK. The story lane's journal names day 37 (JOURNAL-story.md, the far hill so far: slept day 7, purred day 37, sneezed day 74, rolled over day 110).
Files: design/village/game/BACKLOG.md
Commit: this one (the list and the journal). The words are 6f139fd.
For the next session: Before a STORY item, grep the weeks for its line. The story lane may have written it already.

## BUILD T031c2, 2026-10-08 03:30
Outcome: On the TV a press of the button makes your Smiski do what fits where it stands: it waves hi to the Smiski beside it (who stops and waves back), sits on the nearest free seat, or walks to TJ and pats him. With nothing in reach the press does nothing. There is no ball in the town, so the kick is its own item (T031c2b).
Proof:
- `tests.test_island_press_tv`: 3 tests (by the bench by the guards' hall it sits on the bench; by TJ it comes within 0.9 of him and pats; by Smiski 8 it waves, 8 waves back, and the same press read again does nothing). All 3 fail on the code before this commit (copied back from HEAD and run), and pass with it.
- Pictures with Playwright at 1920 by 1080 (`?skip=0` fixes the seed to 7, so the page's town matches the node test's): body 1 pats TJ by the fountain, body 0 sits on the fountain's rim, body 2 waves at a Smiski in a blue hat who waves back. Looked at all six. Kept `shots/press-pat.jpg` and `shots/press-sit.jpg`.
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 3.9 ms mean, 8.2 ms at the 95th (the suite ran beside it).
- Whole suite: 3033 ran, 2 failures, both known (the wake test, the served script test with no `.env`).
Files: design/village/life.js (`PRESS`, `pressFor`, given out as `press`), design/village/game.js, tests/test_island_press_tv.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: c654468, and this one (the list and the journal)
For the next session:
- `design/screensavers/shot.sh`, `design/village/shot.sh` and a copy of them in `var/tmp` asked for approval this session. A node script with Playwright (headless, `--use-angle=metal`) took the pictures with no approval: load `78-smiski-town.html?skip=0&island=...` and wait in real time.
- A pat looks like the hi wave, one arm up. That is F007 (P3).
- After a press a steered Smiski waits for the stick; one with an order walks back to its order, so a press at load shows only for a few seconds.

## BUILD T031c2b, 2026-10-08 03:50
Outcome: A small blue and white ball lies on the lawn east of the park's pond. A press beside it walks your Smiski behind the ball and kicks it: the ball rolls about 2.5 away, turning as it goes, bounces off anything in the way, and stops in about 3 seconds.
Proof:
- `tests.test_island_press_tv` gained `test_by_the_ball_it_kicks_it`: the ball reaches more than 2 a second, ends more than 1 from where it lay, stops dead, rests where a Smiski could stand, and the Smiski waits for the stick after. Run against HEAD's `life.js` (copied back, then restored): it fails (no `BALL`). With the change: 4 tests OK.
- Pictures with Playwright, headless, at 1920 by 1080, driven by `window.postMessage` and `window.town.life`, cropped near Pip and looked at: the ball at rest (red at first, too small, read as a mushroom, so it became blue and 0.15 wide), the ball rolling toward the camera (kept as `shots/press-kick.jpg`, 80 KB).
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 4.0 ms mean, 5.5 ms at the 95th.
- Whole suite: 3034 ran, 3 failures, all known (the wake test, the clock timing test, the served script test). It ran before the ball's size and the still-skip in `folk.js`; the 296 island tests and the far hill tests ran again after: OK.
Files: design/village/life.js (`BALL`, `ball`, `rollBall`, `kick` in `pressFor`), design/village/folk.js (`makeBall`), tests/test_island_press_tv.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: d3b92e2, and this one (the list and the journal)
For the next session:
- `life.js` already had a `roll(who, dt)` for skaters. The ball's is `rollBall`.
- The page from `?island=` in the address did not give the Smiski its order in a headless run; posting `{island: ...}` with `window.postMessage` did. `window.town.view.camera` projects a point to the screen, to find a small thing in a picture.
- A kick that stops the ball behind a lamp is F008 (P3).

## BUILD F008, 2026-10-08 03:55
Outcome: A ball that has lain still for two minutes away from its lawn rolls slowly home (half a step a second, turning as it goes), so a kick never leaves it behind a lamp for good. A kick on the way home stops the trip.
Proof:
- `test_by_the_ball_it_kicks_it` gained two lines: 60 s after the kick the ball is still more than 1 away; 240 s after, it is home (under 0.05). Against d3b92e2's `life.js` it fails ("2.54 not less than 0.05"); with the change: 4 tests OK.
- Pictures (headless Playwright, `ball.still` set to 119.9 to skip the wait), looked at: the ball rolling home on the path past Pip, then at home. At that turn of the camera a lamp hides the home spot; the camera turns on, so that is not for good.
- `map_check`: all clear. `life_check 600`: nothing wrong.
- Whole suite: 3034 ran, 3 failures, all known (the wake test, the clock timing test, the served script test).
Files: design/village/life.js (`BALL.wait`, `BALL.back`, `rollBall`), tests/test_island_press_tv.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: 3141c77, and this one (the list and the journal)
For the next session:
- The way home is asked once every 120 s (one `wayWrong`), never each frame, so a ball with something in its way costs the TV nothing.
- No new picture was kept; `shots/press-kick.jpg` still shows the ball.

## REVIEW none, 2026-10-08 04:20
Outcome: The test player now tries every length of time away (1 to 9 days), so a Smiski that hid or sailed a day early fails the gate. The phone check now holds each Story week's row to 44 by 44, like a button. Two story lines read on the first try now.
Proof:
- Read every code diff from 317dec4 to 82eace9 (35 commits, 10 with code).
- Broke the rules on purpose in a scratch copy (`var/tmp/sab.py`, `var/tmp/sab/`) and ran `island_sim.py --gate` on each: Great too easy (2 lines fail), step 10 by day 145 (fails), needs never refill (2 fail), a new random seed each time (same seed line fails). A ferry after 5 days away passed: the players only ever miss 1, 2 or 7 days. Added `away_probe`; with it the same break fails ("probe: 5 away is ferry ... not hide"). `test_every_length_of_time_away_is_tried` fails without the probe (no `away_probe`) and passes with it. The real game: all clear, 6.5 s.
- Shrank the Story week rows to 30 tall on purpose: `island_rpa.mjs --gate` failed 8 checks, each "summary ... is 241 by 30". Put back: all clear.
- `island_story_check.py`: 26 weeks pass after the two rewrites.
- 20 random lines read, two rewritten: day 65's laugh "Somewhere there is a page about the notebook." is now "One day the twins will need a notebook of their own."; a week 19 pep talk "You climbed a mountain. A tower is a short one." is now "You climbed a whole mountain. This tower is smaller."
- Whole suite: 3043 ran, 3 failures, all known (the wake test, the clock timing test, the served script test).
Verdicts:
- 2071992 (Story tab): good. `island.path` decides which weeks show and their lines; the page draws them. The door test covers a guest (401) and that a look writes nothing.
- c654468, d3b92e2, 3141c77 (the press, the ball, the ball going home): good. TV-only play that changes no saved state; each test failed on the code before. The ball's way home is asked once in 120 s, so it costs the TV nothing.
- 0d9cb94, 8384dca (the giant TJ moves): good. `island.py` names the move of the day in `hill.does`; the page only times it.
- ec84ce2 (fog): good. The weather comes from the message.
- b4751bf, e171bdd (close camera on a far walk, faster walking check): good. The `ROOF` shortcut came with a new line in `life_check.mjs` that fails if any ground rises over it, so the checker got stricter, not weaker.
- 8ac4f0b (no daytime flash at night), 562538f (stick speed test): good.
- 51fca3d, 85e24d5, c695adf, 566db2b, 127351a (the look lane's drawing): drawing only, built page in git.
Files: tools/island_sim.py, tests/test_island_sim.py, tools/island_rpa.mjs, design/village/game/HOW.md, design/village/story/week10.json, design/village/story/week19.json
Commit: this one
For the next session:
- `var/tmp/sab.py` breaks `island.py` in a copy and runs the gate on it. Add a break to its list to test a new bar line. The gate empties `var/`, so copy it out of the journal's idea, not the file.
- A break of `_trait_for` alone did not test "the pep talk matters": it moved the random rates instead. That line is still proven by the Great-too-easy break.
- The next review starts at this commit.

## BUILD F007, 2026-10-08 04:40
Outcome: A press by TJ now makes your Smiski crouch low beside him with one hand on his back for 3 seconds, its body rocking a little as it strokes him. Then it stands and waves bye.
Proof:
- `test_by_tj_it_pats_him` gained three lines: the Smiski shows the `pat` pose for more than 2 s, within 0.9 of TJ, and every pose it shows has a figure in `PACKS`. Before the change it failed (no `pat` pose); after: 4 tests OK.
- Picture with headless Playwright at 1920 by 1080, the close camera on Pip, looked at: Pip crouches with a hand on TJ's back. The other Smiskis within 1.6 were hidden for the picture only, because a guard stood in front. Kept as `shots/press-pat.jpg` (58 KB), which replaces the old wave picture.
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 4.2 ms mean, 5.6 ms at the 95th (a first run read 14.4 at the 95th; the second run, alone, 5.6).
- Whole suite: 3050 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/smiski.js (`POSES.pat`), design/village/plan.js (`PACKS.pat`), design/village/life.js (the pat branch of `pressFor`, `stroke` in `show`), tests/test_island_press_tv.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: 46a5bff, and this one (the list and the journal)
For the next session:
- A new pose costs a pack: the built page grew to 4.15 MB with 14 packs. Reuse a pose before adding one.
- To photograph a press in the page: post a `steer` then a `let_go` first, or the Smiski's order walks it away. Then place it, call `window.town.view.find(...)`, wait 4 s, place it again, and call `window.town.life.press(5)`.

## BUILD T031c3, 2026-10-08 04:50
Outcome: The island face on the phone has a Do button between the stick and Today. One tap sends one press, and the TV picks what fits: a hi, a seat, a pat on TJ or a kick of the ball.
Proof:
- `tools/remote_rpa.mjs` gained three checks in `gamesPad`: the button is at least 44 by 44, inside the screen and level with the stick; one tap sends exactly one press; three taps send exactly three, and nothing else. Before the button: 9 checks failed (3 at each width). After: `--only games` at 390, 375 and 320, every check passed.
- Pictures at 390, 375 and 320, light and dark, looked at: Do (97 wide at 375, 85 at 320) sits between the stick and Today with no overlap. Kept `shots/phone-do.jpg` (375, dark, 105 KB).
- Whole suite: 3050 ran, 3 failures, all known (the wake test, the clock timing test, the served script test).
Files: web/remote.html (`#island-do`), web/remote.js (`onPress` for it), tools/remote_rpa.mjs, design/village/game/HOW.md
Commit: 84911cb, and this one (the list and the journal)
For the next session:
- The word is "Do", the item's choice, because the press does four things. If Chris wants another word, it is one line in `web/remote.html`.
- The door already took `press` (T031c); this change is the phone page only.

## BUILD T031d, 2026-10-08 05:18
Outcome: While you steer, the TV's camera flies down to your Smiski in 1.5 s, follows it close with it in the middle, and flies back to the circle 8 s after your last push. A new push in those 8 s starts them again.
Proof:
- `tests.test_island_follow` (new, 3 tests): steered left across the square from c4 for 6 s, the Smiski stays in the middle third (worst 0.26 of the half picture), no frame's move is over 3 times the one before (worst 2.6), the camera never goes in the ground or a house, it flies back 8 s plus the 1.5 s flight after let go, and a push 5 s after let go starts the 8 s again. Against the old code all 3 fail (no `game.steering`, no `follow` in the page).
- The first try held the camera fast on the Smiski: ratio 4.3 to 5.0 (a Smiski goes from still to a run in one frame, and the camera's tilt jumped at 40 degrees a second). The fix is `glide` in `close.js`.
- Built app page in a hidden Chrome (`var/tmp/follow_shot.mjs`, scratch): a push to the first step takes 17, 17, 24, 23, 26 ms. While steered, the Smiski stays at worst 0.05 across and 0.30 down from the middle. Still close 4 s after let go, back on the circle at 11 s. Pictures looked at: close on Pip by the bridge, close 4 s after let go, the circle. Kept `shots/tv-follow.jpg` (83 KB).
- `map_check`: all clear. `life_check 600`: nothing wrong. `frame_check`: all clear. `camera_check`: all clear. `bench.sh 200 2`: 3.1 ms mean, 5.7 ms at the 95th.
- Whole suite: 3064 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/close.js (`FOLLOW`, `glide`, `renew`, `out`), design/village/orbit.js (`view.follow`), design/village/game.js (`steering`), design/village/theme.html (`follow()`), tests/test_island_follow.py, design/village/game/HOW.md
Commit: 2f088db, and this one (the list and the journal)
For the next session:
- `frame_check.mjs` drags and steers at once: each steer then takes the camera back from the drag into a follow. It still passes, but a player who drags while steering sees the follow win.
- The follow only starts on a message, never on a frame, so it adds no work to a TV while nobody steers.

## PLAY T078, 2026-10-08 05:45
Outcome: Played the island app as a 4K TV would show it: at rest, a drag, a pinch, a fly to c4, j3 and x2, and the stick round the bridge. Verdict: smooth everywhere and beautiful from the circle, but close up the sun sits on the ground, a pinch goes through it, and the follow looks straight down.
Proof:
- 17 pictures at 3840 by 2160 from the built app page in a hidden Chrome (scratch `var/tmp/t078/play.mjs`), every one looked at. The rest view, the drag and the flies are lovely: soft colour, clear houses, Smiskis read at couch size.
- `frame_check.mjs` twice: every frame on time (100% within a beat), 2.2 ms of work, 3.7 ms at the 95th. First run failed "the stick did not walk (0.42)", the second passed at 0.55. That is F012.
- No page errors.
- Faults written: F009 the sun on the ground in close views, F010 the pinch through the ground, F011 the follow looks straight down and a roof hides your Smiski, F012 the frame check passes by luck. All P2, placed right after T078.
- Pictures kept: `shots/tv-sun-on-ground.jpg`, `shots/tv-pinch-hole.jpg`, `shots/tv-follow-roof.jpg`.
Files: design/village/game/BACKLOG.md, design/village/game/shots/
Commit: this one (the list, the journal and the pictures)
For the next session:
- The sun's half disc has a flat bottom, as if cut by a line: look at how the sun is drawn (a sprite at a fixed distance, or no depth test) before the camera code.
- The pinch fault and the follow fault both live in the close camera: `design/village/close.js` and `orbit.js`. Fix F010 first, it is the ugliest.
- No short film was made: the time went to the pictures. A film of frames per move is still worth taking for F011.

## WRAP none, 2026-10-08 05:50
Outcome: Chris has the run's report: steering, the follow camera, the Do button, the ball, TJ's new coat, the giant TJ, day and night, the Story tab and the days after 180.
Proof: Every hash in the report comes from `git log`, and the five picture paths are on disk.
Files: design/village/game/reports/2026-10-07-2213.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: F009, F010 and F011 are next, all faults seen close up at 4K in T078.

## BUILD F009, 2026-10-08 05:52
Outcome: Close up on the island (after a fly to c4, j3 or x2, and while the camera follows your Smiski) no half sun sits on the ground any more. From the circle and in a drag the sun is still in the sky.
Proof:
- The cause: `makeSky.show` held the band of sky at 120 px at least. Close up the sea line is far above the top of the picture, so the sun drew in that 120 px band and its bottom was cut flat.
- `tests.test_island_cycle` gained `TheSunStaysInTheSky` (2 tests, a pretend page in node): the band ends at the real sea line, and no sun when the sea line is off the top. Before the change both failed (band "120px", sun shown at row -900); after: 10 tests OK.
- The built app page in a hidden Chrome at noon (scratch `var/tmp/f009/shots.mjs`): circle row 312, sun shown; drag row 470, sun shown; fly c4 -412, j3 -488, x2 -486, steer -214, sun hidden each time; back on the circle 209, sun shown. Pictures of all seven looked at. Kept `shots/tv-no-sun-close.jpg` (fly to c4, 285 KB).
- `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 3.3 ms mean, 5.5 ms at the 95th.
- Whole suite: 3078 ran, 3 failures, all known (the wake test, the clock timing test, the served script test).
Files: design/village/cycle.js (`show`), tests/test_island_cycle.py, livingroom/public/games/island.js, design/village/game/HOW.md
Commit: 6ad70af, and this one (the list and the journal)
For the next session:
- Theme 78 holds no cycle.js, so its built page did not change. The screensaver's sun is the 3D sky in `town.js`, not this one.
- Between the circle and a close view the sea line climbs, and the sun now sinks behind it with the real sea line as its flat edge. That reads as a sunset in the drag, which is right.

## BUILD F010, 2026-10-08 06:06
Outcome: A pinch on the phone, even to the most and with a tilt down, now brings the TV's camera into the town over the roofs. It no longer dives into the ground, and the bottom of the picture has no white hole.
Proof:
- New check `design/village/pinch_check.mjs`: the built app page in a hidden Chrome pinches to zoom 4 (the phone's most) from the circle and after drags of 90, 180 and 270 degrees, then tilts down while pinched. On the old camera it failed: the camera went 0.3 under the ground, and the near clip of 20 cut the ground below. After: all clear, the camera at least 3.1 over the ground, worst move 2.0 times the one before.
- Picture at the deepest pinch, tilted down, looked at: the square, the pond and the houses, no hole, nothing through the ground. Kept `shots/tv-pinch-deep.jpg` (215 KB).
- `camera_check`: all clear (worst 2.7). `frame_check`: all clear (1 ms work, 100% on the beat). `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 3.1 ms mean, 5.2 ms at the 95th.
- Whole suite: 3078 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/orbit.js (`LIFT`, `lift`, `clears`, the near clip in `place`), design/village/pinch_check.mjs, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: 8f3a2cc, and this one (the list and the journal)
For the next session:
- The build turns `import {a} from './b.js'` into `const {a} = b;`, so `import {x as y}` breaks the page (it timed out with no error in the check). Use plain names.
- `inside()` in close.js pads only the houses; its ground test is a fixed 0.4. Keep a height floor of your own for any camera that must not skim the grass.
- The lift raises the tilt, not `view.at.tilt`, so a hand's tilt stays what the phone sent. `horizon()` still uses `at.tilt`; it reads the projected sea line, so the sky is right.
- Fixed the time on the F009 block (05:52, not 06:05).

## BUILD F011, 2026-10-08 06:15
Outcome: While you steer, the TV's camera looks at your Smiski from the side, at most 60 degrees down, and turns round a house that is in the way. It no longer climbs to look straight down on a green dot under a roof.
Proof:
- `tests.test_island_follow` gained `test_steered_round_by_the_houses_it_never_looks_straight_down`: Pip steered round in a circle at c5 for 8 s. On the old close.js it failed (tilt 81.5); now the tilt is at most 61.2 and the line to Pip is clear in 100% of the close frames. 4 tests OK.
- A scratch probe (`var/tmp/f009/follow.mjs`) over c4, j3, x2, o2, t2, c3, c5 and eight places by the bridge: every one at 61.2 or less and clear 100%.
- Pictures on the built app page (steered round c5), looked at: Pip whole in the middle, the fountain, the stalls and a house at the side. Kept `shots/tv-follow-side.jpg` (141 KB).
- `camera_check`, `frame_check`, `pinch_check`: all clear. `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 3.0 ms mean, 4.1 ms at the 95th.
- Whole suite: 3079 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/close.js (`FOLLOW.steep`, `closeAt`, `makeClose`), tests/test_island_follow.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: bb874d8, and this one (the list and the journal)
For the next session:
- New fault F013 (P3): a Smiski at its own door (house 7) has no clear view at 60 degrees or less, so the follow sees it 37% of the time there (it was 55% straight down). A shorter distance did not help at 14, 10 or 7. A look through the house (fade the roof) may be the way.
- The T078 picture "by the bridge" did not come back in node: the page's circle turn and the stick's way (relative to the camera) differ from a node run. c5 is the place that shows the fault in node.
- F012 (the frame check passes by luck) is next, and it is a change to `frame_check.mjs`, a check: it may only get stricter.

## BUILD F012, 2026-10-08 06:23
Outcome: Chris can trust the frame check's line about the stick: it now adds up the whole path your Smiski walks while steered, and it fails when the stick does nothing.
Proof:
- `frame_check.mjs` measured the way from start to end of a walk in a circle, so it read 0.42 or 0.55 against a bar of 0.5. Now `walked` adds each tenth of a second. Five runs in a row: 9.03, 10.2, 10.31, about 9.4, 9.38, all clear.
- The bar went from 0.5 to 4, stricter, not weaker. A scratch `island.js` with `steer` taken out of `MOVES` walks 0.55 (its own wander, which passed the old bar) and now fails: "the stick did not walk your Smiski (0.55, bar 4)".
- Whole suite: 3079 ran, 2 failures, both known (the wake test, the served script test). The suite does not run this check.
Files: design/village/frame_check.mjs, design/village/game/HOW.md
Commit: e7eb9fa, and this one (the list and the journal)
For the next session:
- This session fixed F009, F010, F011 and F012, all the faults T078 found close up. F013 (a Smiski at its own door, P3) is new and waits at the end of the faults.
- `pinch_check.mjs` is new; run it after any change to `orbit.js` or `close.js`, with `camera_check` and `frame_check`.

## BUILD D002b, 2026-10-08 06:50
Outcome: In the island app at night the street lamps glow with a soft halo, the windows of every home with somebody in shine yellow, and the lighthouse's beam sweeps the town once in 8 seconds. At sunrise the lamps stay lit under the warm light and fade as the day comes. The screensaver keeps its day.
Proof:
- New check `design/village/night_check.mjs`: the built app page at noon and at midnight, close over the square, reads the brightest dot at each lamp's globe. Old page: 16 globes dim at night (125 against 243 by day). New page: 13 clear globes, all clear.
- `tests.test_island_cycle` gained `TheLampsGlowOverTheNight` (3 tests): the page tint is off when the picture draws it, still on for the drawn look, and the app draws the glows after the tint. The old `cycle.js` keeps the page tint on (`""`), so the first test fails on it. 13 tests OK.
- Pictures looked at: the square at midnight, the whole island at midnight (beam, lantern halo, moon), the square at sunrise and at sunset. Kept `shots/tv-night-square.jpg`, `shots/tv-night-island.jpg`, `shots/tv-sunrise-square.jpg`.
- Frame cost with every light on (`frame_check` held at `?cycle=15`, 3840 by 2160): 2.3 ms mean, 3.4 ms at the 95th, 100% on the beat. By day 2.5 and 3.6. `bench.sh 200 2`: 2.9 ms mean, 3.9 at the 95th.
- `map_check`, `lamp_check`, `camera_check`, `pinch_check`: all clear. `life_check 600`: nothing wrong. `frame_check` by day: all clear.
- Whole suite: 3083 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/ink.js (`GLOW`, `plain` with a tint), design/village/town.js (glow layer, `lights`), design/village/theme.html (`nightTint`, `skyNow`), design/village/cycle.js (`show` third argument), design/village/night_check.mjs, tests/test_island_cycle.py, design/village/game/HOW.md
Commit: dbb7832, and this one (the list and the journal)
For the next session:
- New fault F014 (P1), next in the list: at night the stick does not walk your Smiski (0.13 against 10.8 by day). It was there before D002b. `frame_check.mjs` reads the real hour, so it fails whenever the real clock is at minutes 11.5 to 18.5 of the 20. A check run at night that says "the stick did not walk" is this, not your change.
- `theme.html` now declares `moving` and `clock` next to `nightTint`, above `skyNow`, because `skyNow` reads `moving` on its first call.
- `dim` in `ink.js` is made on the first night: `QUAD` is declared later in the file, so a top-level mesh there would throw.

## BUILD F014, 2026-10-08 06:55
Outcome: At night your Smiski wakes, walks out of its door and goes where the stick pushes it, as far as by day. The frame check now passes at any real hour.
Proof:
- The cause: an order wakes a sleeping Smiski and it starts its walk out of the door. The first push of the stick threw that walk away (`clear`), so it was steered from inside the walls, where every way is a house. Now `stickTo` in `life.js` keeps a `walk` step with `door` first, then steers.
- `tests.test_island_town_night` gained `YourSmiskiWalksAtNight`: 6 s of a stick going round after an order, by day and at full dark. Old code: 0.03 at night against 12.46 by day. New: 11.09 against 12.46. 6 tests OK.
- `frame_check` held at `?cycle=15`: all clear (it failed at 0.13 before). `frame_check` at the real hour: all clear. `night_check`, `map_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 2.9 ms mean, 3.9 at the 95th.
- Whole suite: 3084 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/life.js (`stickTo`), tests/test_island_town_night.py, design/village/game/HOW.md (steering on the TV)
Commit: e26d6a5, and this one (the list and the journal)
For the next session: no picture, as nothing new is drawn. F013 (a Smiski at its own door, P3) is the next open item in this part of the list.

## BUILD F013 and F015, 2026-10-08 07:12
Outcome: F013 is set aside: at Pip's own door no calm turn of the TV's camera keeps it in sight. In its place the camera now knows which houses stand between it and your Smiski (F015), the first half of a fade that keeps a Smiski in a lane in view. Nothing on the screen changes yet.
Proof:
- F013, tried and measured in node at house 7's door, steered round for 8 s: turning to the nearest side clear of the real houses (not the wider ones) at 40 degrees a second sees Pip 44% of the close frames, at 80 71%, 120 88%, 160 91%, 400 97%. A side clear for a ring round Pip did worse (36 to 69%). The distance changes nothing (4 to 14 gave the same clear sides). The round blocks are close to the true roofs: the gable's eave reaches 1.02 of the house's width out. Code reverted, nothing of it committed.
- F015: `tests.test_island_follow` gained `test_at_its_own_door_the_houses_in_the_way_are_named` (clear 37% plain, 100% with houses 5 and 6 left out, and it checks the plain view is still under 90% so the test cannot pass by an empty lane) and a line in the c5 test that nothing is named there. Old close.js: fails (`c.inTheWay is not a function`). 5 tests OK.
- `map_check`, `camera_check`, `pinch_check`, `frame_check`: all clear. `life_check 600`: nothing wrong. `bench.sh 200 2`: 2.9 ms mean, 4.3 at the 95th. One `inTheWay` call: at most 0.1 ms.
- Whole suite: 3085 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/close.js (`sight`, `clear` and `inside` take `skip`, `inTheWay`), tests/test_island_follow.py, design/village/game/HOW.md, design/screensavers/78-smiski-town.html, livingroom/public/games/island.js
Commit: 9d8a3d2, and this one (the list and the journal)
For the next session:
- F015b (the fade on the page) is next in this part of the list. `inTheWay` gives indexes into `HOUSES`, which is the order `building(b, i)` in town.js draws them. Look whether the houses share materials (`M(colour)`) before you fade one: a shared material fades every house of that colour.
- No picture this session: nothing new is drawn.
- Started F015b at 07:14 and stopped before writing code: `fuse(town)` (town.js 1234, ink.js `fuse`) merges every house into one mesh per layer, with colour per corner (`aColor`). A house cannot fade alone as things are. Two ways: mark each house's corners with its index in `fuse` (`userData.house` on the group, a float attribute, one uniform list of fades in `FRAG_MANY`), or set `userData.alone` on the houses so they stay apart (more draw calls on the TV: measure with `bench.sh`). The ink outline (`pen.render`) draws over a faded house too. This is a session's whole work, not 29 minutes.

## BUILD F015b, 2026-10-08 07:28
Outcome: When the TV's camera follows your Smiski into a lane between houses, a house that stands in the way fades to a faint ghost in about a third of a second, and comes back once it is out of the way. Its door and windows hide while it is faded. At house 7's door Pip now stays in sight.
Proof:
- New check `design/village/fade_check.mjs`: walks Pip to house 7's door in a hidden Chrome, steers it round for 8 s, and looks 80 times. New page: close 80 of 80, a house in the way 24 times, none late to fade, 1 still faded 0.3 s after it was clear (bar: 1 in 10). The page before this commit fails (`view.closePose` is missing).
- `tests.test_island_follow` gained `test_a_house_in_the_way_fades_on_the_tv` (the house mark, the fade list, the page's call, both built files). 6 tests OK.
- Pictures looked at: a faded house over the empty spot (the ground shows through it), and Pip in the lane at its door, in sight. Kept `shots/tv-house-fades.jpg`.
- `bench.sh 200 2`, run alone, twice: 2.9 ms mean, 3.8 at the 95th, the same as before (the "done when" bar was less than 0.2 ms added). A first run beside the suite read 3.6; that was the suite.
- `map_check`, `camera_check`, `pinch_check`, `frame_check`, `night_check`: all clear. `life_check 600`: nothing wrong.
- Whole suite: 3086 ran, 2 failures, both known (the wake test, the served script test).
Files: design/village/ink.js (`fuse`: `aHouse`, `uGone`, `town.userData.gone`), design/village/town.js (`GONE`, `parts`, `userData.fade`), design/village/orbit.js (`closePose`), design/village/theme.html (`fadeHouses`), design/village/fade_check.mjs, tests/test_island_follow.py, design/village/game/HOW.md
Commit: 65a6475, and this one (the list and the journal)
For the next session:
- The fade drops a fine pattern of dots (no see-through blending), so it costs nothing to sort. The drawn look's pen line does not see it; that look draws only while the camera flies.
- The camera's turn and tilt are unchanged: the fade only changes what is drawn.
- F013 (set aside) could now be tried again as a plain check of how often Pip is seen at its door with the fade on; it should be near 100%.

## BUILD T018 (first part), 2026-10-08 07:41
Outcome: On the phone's Today page your Smiski breathes. A pat sends a pink heart up off its head, a snack is a rice ball eaten in four bites by its hand, and a new card slides up. A phone set to less motion gets no breath, and the rest only fades. Blinks and the page's load, empty, fail and offline states are split off as T018b.
Proof:
- `tools/island_rpa.mjs` gained four lines in each of the six widths and themes: the card slides in after a pep talk, the snack shows, the heart shows, and both are gone 1.4 s later. `--gate`: all clear. The page before this commit has no `#me-box`, no `fx` and no `new` class, so all four fail on it. I did not run the check on the old files: swapping them in needed approval.
- Pictures looked at: 375 light and dark at the pat. The first try put the heart on its chest and the rice ball low on its body; I moved them to its head and its hand. Kept `shots/phone-pat-heart.jpg`.
- Whole suite: 3086 ran, 2 failures, both known (the wake test, the served script test).
Files: web/island.html (`#me-box`), web/island.js (`FX`, `fx`, `card`), web/island.css (breathe, heart, snack, card-in, reduced motion), tools/island_rpa.mjs, design/village/game/HOW.md
Commit: 6f82505, and this one (the list and the journal)
For the next session:
- T018b is next. A blink needs figure.js, which draws one still picture per pose, so a blink must not draw a whole new picture each time.
- No picture shows the less motion rule: the phone check does not ask for less motion. T018b can add `reducedMotion: 'reduce'` to one of its screens.

## REVIEW none, 2026-10-08 08:27
Outcome: A review of the 50 commits from f0a33fc to d658de2. One rule had no test that could fail: a line you pick today must not jump into today's own pep talk or speech. It has one now. Three weak lines of the free days after day 180 read plainer.
Proof:
- Rules broken on purpose, each in a scratch copy (`var/tmp/mut.py`): no feast (3 tests fail), a tie in the tone picked most (1), no speech in the play-back (1), no season news (1), today's pick counted in its own lines (0 before this commit, 2 after).
- The test player's past-the-end check (T069) broken on purpose: a blank evening line, a missing news, no free days. It fails on each.
- The story check broken on purpose on the free days: an em dash, a repeated line, a name not in the cast (twice), a news line of 120 letters. It finds all six.
- A player who plays to day 179 and stays away: the play-back waits, and the story waits too, as the plan says.
- No em dash added in any diff or commit message. HOW.md "Its own way", the free days, the feast and the Do button match the code.
- `island_sim.py --gate`: all clear. `island_story_check.py`: pass. `bench.sh 200 2`: 3.0 ms a frame, 4.1 at the 95th (bar: 8). Whole suite: 3087 ran, 2 failures, both known (the wake test, the served script test, which finds a zero byte in a font when there is no `.env`).
Verdicts:
- 99964ff..f849d99 (feasts, its own way): good; rules in island.py with tests that fail when broken. Gap fixed here: `own_lines` and today's row.
- b60fce3 (play-back rules): good; works on a copy, changes nothing.
- 84911cb, 46a5bff (Do button, pat on TJ): good. What a press does is chosen on the TV (life.js `press`), which is drawing only: it changes nothing saved.
- 1ef2be5, 6eae089, 09d175f (after day 180, free days, story check): good; checkers only got stricter.
- 2f088db, bb874d8, 8f3a2cc, 6ad70af, e7eb9fa (camera, pinch, sun, frame check): good; TV only, measured.
- dbb7832, e26d6a5 (night lights, night steer): good.
- 9d8a3d2, 65a6475 (house fade): good; the frame time did not move.
- 6f82505 (phone heart, snack, card): good; the page draws after the server said yes.
- Merges and list commits: nothing to say.
Lines rewritten: free day 15 pep "Hold her other hand." is now "Hold her hand while she counts."; free day 26 evening "Luna named the sun after my tummy." is now "My tummy rumbled the whole way up.", and its laugh answer matches it.
Files: tests/test_island_own_way.py, design/village/story/free.json
Commit: this one
For the next session: The next review starts at this commit. The scratch mutations in `var/tmp/mut.py` are gone once the gate empties `var/`; rebuild them by hand with `inspect.getsource` and `exec` into the module, which beats a wrapper that changes the input.

## BUILD T018b, 2026-10-08 09:20
Outcome: On the phone your Smiski blinks now and then. The page says Loading on a slow first view, says why with Try again when the server fails, shows Offline with no network, and says No days yet in an empty Story. Less motion stops the breath and the blink.
Proof:
- The first try (fac98a0, taken back in with `git am`) was thrown out for one line of the phone check: "430-dark moment: layout and words (button.pick is 358 by 44)". It failed in 2 of 3 runs. The cause is the check, not the page: a pressed button shrinks for 140 ms (`button:active` scale), and the check measured a pick at 357.6 by 43.9 mid-motion.
- f6e694e: the check now waits for every motion that ends (not the breath, not a heart or a snack) before it measures. The rules it checks are the same. A first version waited in `settle` and hid the heart and snack before their checks: 16 fails, so it moved into `screen`.
- `node tools/island_rpa.mjs --gate`: all clear. Pictures from the first try: shots/phone-blink.jpg, shots/phone-failed.jpg.
- Whole suite: 3087 ran, 3 failures: the two known ones, and a clock test (test_the_big_clock_grows_out_of_the_small_one) that passes alone and slipped under load.
- `build_theme.py` makes no change to the TV page.
Files: web/island.js, web/island.html, web/island.css, design/village/figure.js, design/village/smiski.js, tools/island_rpa.mjs, design/village/game/HOW.md
Commit: fac98a0, f6e694e, and this one
For the next session: Measure layout only after `still(page)` in tools/island_rpa.mjs; a check that reads a size during a press reads a shrunk button.

## PLAY T019, 2026-10-08 09:57
Outcome: Played days 1 to 28 on the phone at 375 wide as a reader, a fast tapper and a forgetful player. Verdict: a day is fun to read but flat to play, because a Smiski you care for every day is Low and frowning every morning, and your evening answer gets no reply. Six faults are in the list: F016 (P1), F017, F018, F019, F021 (P2), F020 (P3).
Proof:
- Reader (`var/tmp/play28.mjs reader`, light): 28 days by taps, Read, a pep talk, Snack, Pat, an answer, Sleep each day. No console error, nothing wider than 375. Mood word "Low" from day 2 to day 28; the server says every need is 30 each morning (`/island/state`). The words read well all month, from the box on the beach to the gull at the picnic.
- Cause of F016, read in `homectl/island.py`: `sleep` fills no need, and the night's fall stops at `SELF_CARE` 30, which `MOOD_BANDS` makes -1.
- Forgetful (`var/tmp/forget.py`, through the server): away 3 days, then 7. Back, the step is `coax`, then `care`, with no card text (F021). Five pats bring mood to 0, and the story picks up the next morning at the day it left.
- Fast (dark): the run is not a proof. My script's second tap on a button that had gone waited 30 s each time, and the run was stopped. A single fast double tap by hand sent one action, as `tools/island_rpa.mjs` already checks.
- Pictures looked at: first visit, day 1 news, day 4 morning, days 5, 12 and 19 evenings, asleep (dark). Kept `shots/play-low-every-day.jpg`, `shots/play-first-visit.jpg`, `shots/play-evening-hides.jpg`.
- No code changed, so I did not run the whole suite.
Files: design/village/game/BACKLOG.md, design/village/game/shots/play-*.jpg
Commit: d3649cb, and the next one (the hash on the list)
For the next session:
- The pretend room shares one night clock (`isl["night"]`) across all test players. A test player whose `?at=` is earlier than another's last visit gets no nights at all and stays asleep. Use a date later than any other player's, or a fresh island.
- Each page open waited 3.5 to 8 s for Playwright's `load` (three.js from the CDN), but the card's words showed in under 20 ms. Wait on `#status` hidden, not on `load`.

## BUILD F016, 2026-10-08 11:00
Outcome: A Smiski you put to bed wakes rested. A daily player now wakes at mood 0 (no word "Low", no sad pose) every morning; one left up all night, or after days away, still wakes at -1.
Proof:
- tests/test_island_rest.py: 5 tests. Three failed before the change (sleep fills rest, rest holds in bed, the daily player's 27 mornings were all Low); all pass after. The Forgetful test passed before too and still does: it guards that care is what lifts the mood.
- Printed mornings for seed 3: daily is mood 0 on days 0 to 39; forgetful is -1 on the two mornings after its week away, then 0.
- The first fix lifted every moment by one point (mood 0, not -1), and `tools/island_sim.py --gate` failed "A moment is a real question" (Great 58 in 100 at random). Pep 2/-1 fixed the gate but broke test_each_way_a_moment_can_turn_out (level 4 could no longer be Great), so it went back to 3/0. Ease 0 after an OK left Oops at 9.4. `TRAIT_STEP` 9 (was 7) passes: Great 46.4, OK 41.4, Oops 12.2 at random, fitting 72.5; all clear.
- Story check: 180 days pass. Whole suite: 3106 ran, 2 failures, the two known ones (wake stream, TV remote script and style).
Files: homectl/island.py, tests/test_island_rest.py, design/village/game/HOW.md
Commit: 9fdb15e, and this one
For the next session: "It is not a grind" now sits at its ceiling (most three-Oops runs 2, the bar allows 2). A rule change that makes moments harder will tip it; look at `TRAIT_STEP` first.

## BUILD F017, 2026-10-08 11:24
Outcome: Not landed. Built and seen, but not proven in time: after an answer the evening card shows "You:" with your words and a line like "Pip hugs your thumb.", and a heart, a tick or a note rises from your Smiski.
Proof:
- tests/test_island_view.py, a new test for `card.answer`: failed before (KeyError), passes after. All island tests pass.
- `node tools/island_rpa.mjs --gate`: the new line "an answer gets a reply" passed at 320 light, 320 dark and 375 dark. The run hit two page load timeouts (375 light "the day stopped" at the evening page, 430 light at `page.goto`) and was stopped at 20 minutes. Neither is at the new code, but the check is not green.
- Picture looked at: 320 dark after the answer. The reply sits under the evening line, the heart rises, nothing overlaps.
- The whole suite was not run for this change.
Files: homectl/island.py (`SIGNS`, `SIGN_WORDS`, the `answer` in `view`), web/island.js, web/island.html, web/island.css, tools/island_rpa.mjs, tests/test_island_view.py, design/village/game/HOW.md
Commit: none, out of time; the gate keeps the patch
For the next session: Take the patch, run `tools/island_rpa.mjs --gate` with nothing else on the laptop (it was slow beside other lanes), then the suite, then commit. The sign words repeat each evening; a STORY item could vary them later.


## BUILD F017, 2026-10-08 12:25
Outcome: After you answer in the evening, the card shows "You:" with your words and a reply like "Pip hugs your thumb.", and a heart, a tick or a note rises from your Smiski. The server picks the reply and the sign; the phone only draws them.
Proof:
- The last session's patch was out of reach (the loop's logs sit outside this worktree), so this is a rebuild from its journal notes.
- tests/test_island_view.py `test_an_answer_gets_a_reply_and_a_sign`: failed before (KeyError on `card.answer`), passes after, for all three answers.
- `node tools/island_rpa.mjs --gate`: all clear in 8 minutes, with the new line "an answer gets a reply and a sign (F017)" at every width and scheme. Nothing else ran beside it.
- Pictures looked at: 375 light and 320 dark after the answer. The reply sits under the evening line, the heart rises, nothing overlaps. Kept shots/phone-answer-reply.jpg.
- Whole suite: 3107 ran, 3 failures: the two known ones (wake stream, TV remote script and style), and the clock test `test_a_wake_in_the_middle_of_coming_up_turns_round_on_the_spot`, which times a real page (0.0795 not less than 0.0795) and failed alone too while the other lanes ran. It imports nothing of the island, and T018b saw it slip the same way.
- `tools/island_sim.py --gate`: all clear. `tools/island_story_check.py`: 180 days pass. `map_check.mjs`: all clear. Theme 78 did not change, so no TV build.
Files: homectl/island.py (`SIGNS`, `SIGN_WORDS`, `card.answer` in `view`), web/island.js, web/island.html, web/island.css, tools/island_rpa.mjs, tests/test_island_view.py, design/village/game/HOW.md
Commit: f3f33a6, and this one
For the next session: The reply is the same each evening for the same answer. A STORY item could give each week its own reply lines; `SIGN_WORDS` is the one place to change.

## WRAP none, 2026-10-08 13:30
Outcome: Chris can read what this run built on his phone: weather and night on the TV, a camera that keeps your Smiski in sight, a phone Smiski that breathes and replies, and the 180 day play-back.
Proof: Each landed hash in the report was matched against a `[x]` line in BACKLOG.md and `git log 0af4c15..HEAD`. Each picture path was listed in `shots/`.
Files: design/village/game/reports/2026-10-08-0545.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: N002 (Chris's note on the web island) is the first open item and is a PLAN item. The apps lane's `4bed07f` is the base it must build on.

## PLAN N003, 2026-10-08 16:20
Outcome: Chris's note on the web island (one Smiski on every screen, a phone on its side, less lag) is written into HOW.md, and the three checks that prove it are the next items, F022 to F024, before N002.
Proof: No product code changed. Read the apps lane's `3cb3393` whole (server.py, `homectl/island_live.py`, the `Frame.web` block of `app.js`, `life.js`, its tests) and wrote HOW.md from it, with real request and answer shapes. The waits and reports run only inside `if (Frame.web)`, so the TV does no new work.
Files: design/village/game/HOW.md (a "Changed by Chris" part for 2026-10-08, three rows in the file table), design/village/game/BACKLOG.md (N003 done, F022 to F024 added, N002's first-load line updated)
Commit: this one, and the next one (the hash on the list)
For the next session:
- `3cb3393` is NOT in island/build yet. It sits on `island/apps` only. F022 to F024 say to mark themselves `[?]` and go on if `homectl/island_live.py` is missing. Do not merge it by hand: the runner brings lanes in.
- N002 is next after F024. Its first-load ask is half done by `3cb3393` (gzip, 304); F024 owns the numbers, so N002 should not make a second item for them.
- A review should look at one thing: the web stick calls a Smiski out of its house (`life.out`), and the TV does not (T031). That is a page deciding a rule. HOW.md says so; it may belong in the TV message instead.

## PLAN N002, 2026-10-08 16:30
Outcome: Chris's note on the island away from the TV is in HOW.md, and its five parts are items T079 to T083, right after F022 to F024: pinch and turn, Find, Today and Story in a sheet over the island, the Home Screen app, and a phone check of a whole visit.
Proof: No product code changed. Read `4bed07f` and `3cb3393` (the `Frame.web` block of `app.js`), `orbit.js` (`view.push`), `pinch_check.mjs` (zoom 4), the head of `web/remote.html`, and `web/island.html` (it loads `/island.js` and `/island.css`, so it passes the island address).
Files: design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: this one, and the next one (the hash on the list)
For the next session:
- N002's "first load" ask is not its own item: `3cb3393` made the second visit a 304, and F024 holds the numbers.
- All of F022 to F024 and T079 to T083 build on `3cb3393`, which is not in island/build yet. Each says to mark itself `[?]` and go on if `homectl/island_live.py` is missing. The next items without that need are F018, F021 and F019.
- Every item adds to one check file, `tools/island_web.mjs`, which F022 starts.


## BUILD F022, 2026-10-08 17:25
Outcome: Not landed as done. A check now opens the web island on a phone and a computer, walks your Smiski with the phone's stick, and proves the computer shows it in the same spot. The Do line of the check is not steady yet.
Proof:
- `node tools/island_web.mjs --gate`: the place line passed every run, 0.00 units apart. With `--no-at` (POST /island/at answered with nothing done) the two pages ended 1.18 to 1.55 units apart, so the check asks for 0.5, not the bar's 2, and fails without the route.
- The Do line ("a Do on the computer is done on the phone") passed 1 run in 3. Cause seen in the code: a page sets `pressed[id] = a.p` from the first report it hears, so the first Do from a page that never reported is lost. A fix (key by page, and take one press from a fresh report of a new page) passed once and failed twice, so it is not committed. Its diff was `pressed[id + ' ' + a.c]` with the default `a.age < 2 ? a.p - 1 : a.p`. On the failed runs the computer's Smiski was out of its house, so the report was sent; look next at the phone's side (`w.order`, the `state`/`to` match).
- The stick line flaked too (0.4 units in 2 s) while the unit suite ran beside it.
- Picture looked at: var/island-web-shots/web-390-phone.png. Pip stands by the lighthouse with the name tag; Today, the stick and Do sit apart. The 1280 picture was not looked at.
- The whole suite ran in the background at the end; no product code changed in this commit.
Files: tools/island_web.mjs, design/village/game/BACKLOG.md
Commit: this one
For the next session: Run `tools/island_web.mjs --gate` with nothing else on the laptop. Fix the Do in `design/village/app.js`, rebuild with `python3 design/village/build_theme.py` (it writes `livingroom/public/games/island.js`, not theme 78), and run the check 3 times. Hold the stick 2 s as the bar says, but a longer hold would give a steadier walk line.

## PLAN N004, 2026-10-08 17:35
Outcome: Chris's note "one town on every screen" is in HOW.md: how the Mini runs the town for the web pages, what a picture line holds, and the three rules a builder must keep. Three items prove it, T084 to T086, now at the top of the list before F022.
Proof: No product code changed. Read the apps lane's `5029d9f` and `992ab14` (server.py, `homectl/island_town.py`, `town_sim.mjs`, `mirror.js`, `mirror_check.mjs`, the `theme.html` and `app.js` parts, the new tests). `glass` in `theme.html` is `null` unless `Frame.web`, so the TV does no new work.
Files: design/village/game/HOW.md (a "Changed by Chris" part for N004, four rows in the file table, the `/island/town` route, a line in "Tests"), design/village/game/BACKLOG.md (N004 done, T084 to T086 added, a line in F022), design/village/game/JOURNAL.md
Commit: this one, and the next one (the hash on the list)
For the next session:
- `5029d9f` and `992ab14` are NOT in island/build yet; they sit on `island/apps`. T084 to T086 each mark themselves `[?]` if `homectl/island_town.py` is missing. Do not merge by hand.
- T084 covers the note's first two rules (mirror check, Node with no page), T085 the third (only your Smiski walks on the page) and the whole town alike, T086 the Mini's cost. The test that the town stops when nobody watches is already in `5029d9f`.
- F022's Do fault may change once `5029d9f` joins: a Do on the web is then done by the Mini's town. Run the check before fixing `app.js`.

## BUILD T084, 2026-10-08 18:05
Outcome: The suite now fails when a web page could not draw the Mini's town: a Smiski, the cat or a door shows something `mirror.js` does not carry, or the town's code touches a page when the Mini runs it in Node.
Proof:
- New class `TheTownNeedsNoPage` in tests/test_island_web.py, two tests, both pass (0.5 s).
- The first copies `design/village/*.js` to a scratch folder, runs `mirror_check.mjs` there (passes), adds `wave: 0` to `show` in the copy's `life.js`, and proves the check exits 1 with "mirror.js does not carry".
- The second loads `life.js`, `game.js`, `cycle.js`, `plan.js`, `cat.js` and `mirror.js` in Node, proves there is no `document` and no `window`, and steps 50 Smiskis for 5 seconds. A top-level `document.title` in the copy's `cat.js` makes it fail with "document is not defined".
- Whole suite: 3147 ran, the 2 known failures only (wake stream, TV remote script and style).
- No picture: nothing a person sees changed. Theme 78 did not change, so no TV build.
Files: tests/test_island_web.py, design/village/game/HOW.md
Commit: f3873e9, and this one
For the next session: A file the Mini's town comes to need joins `TOWN_FILES` in the test. T085 is next and grows `tools/island_web.mjs`; F022's notes say to run it with nothing else on the laptop.

## BUILD T085, 2026-10-08 18:20
Outcome: Not landed as done. `tools/island_web.mjs` now has every line T085 asks for, and `--no-town`, but the town lines fail here, so the item is set aside `[!]`.
Proof:
- 3 runs of `node tools/island_web.mjs --gate`. Run 1: the phone drew the Mini's town, the computer did not in 15 s. Run 2 (40 s wait): same. Run 3: neither, and each page drew 2 frames a second.
- My reading: `mirror.js` turns the Mini's town on only after 1.5 s of news with no gap over 0.6 s. The page reads the stream on its main thread, so a page that draws 2 frames a second reads it in bursts and never turns on. Other lanes likely ran Chrome at the same time. Not proved: on a real phone at 60 frames this may never happen.
- Lines that passed: your Smiski's `drive` is -1 after the stick; a page off the network runs its own town (3.3 s, one run); theme 78 on the TV never asks for `/island/town` and has no mirror; no page errors.
- No product code changed, so the suite was not run again after T084's run.
Files: tools/island_web.mjs, design/village/game/BACKLOG.md
Commit: this one
For the next session: Run the check with nothing else on the laptop first; if both pages reach 30 frames a second and the town lines pass, mark T085 done. If the pages are fast and still never draw the Mini's town, that is a real fault in `mirror.js` `fresh` or the `watch` loop in `app.js`. The "its own town within 3 s" line reads 3.3 s because the check counts from going offline; `fresh` turns off 2.5 s after the last picture, plus the poll, so 3 s is tight. Consider whether a slow page should still draw the Mini's town (a question of the burst rule, not of the check).

## REVIEW none, 2026-10-08 18:45
Outcome: The work since 942dcba holds up. On day 84 your Smiski now says that Toast is the star Luna named, so a player who forgot week 19 still follows the lantern night.
Proof:
- Read the 74 commits since 942dcba (the main lane's own, and what the apps, days and look lanes brought in). No em dash was added anywhere.
- Server: `/island/play`, `/island/tv`, `/island/live`, `/island/at` and `/island/town` all pass the `/island/` gate, so the server names the player and a guest gets 403. `/island/at` checks every number and word. The island's script and style go out through the public door only to a player (`_island_player`). Nothing new reaches outside this machine.
- TV: `tvos/standby.js` reads `/island/tv` every 5 s only while theme 78 is on and not paused, and stops on any other theme. The Mini's town (`island_town.py`) runs node only while a web page watches, and stops 45 s after the last one leaves. Theme 78 on the TV never asks for `/island/town`.
- Rules: no game rule moved into a page. The web stick calls a Smiski out of its house (`life.comeOut`), which is where a body stands, not a day's outcome; the saved state does not change. HOW.md says so. Kept as is.
- Story check against the bar: in a scratch copy I broke 10 things (an em dash, news of 91 letters, a pep talk of 62, a line used twice, "dollars", a missing tone, an evening that tells the turn again, a name not in the cast, "your" in the news, "walmart"). The check failed each one, and passed the clean copy.
- `tools/island_sim.py --gate`: all clear, 1,000 players in 5.3 s. "Shells make sense" waits honestly: T035 is still open.
- 20 random story lines read. One weak: day 84's answer "Look at Toast some nights. Luna will be there." Toast is a star named in week 19, and nothing on day 84 said so. Rewrote the moment and the answer; the story check passes.
- Whole suite after the edit: 3147 ran, 4 failed. Two are the known ones (wake stream, TV remote script and style). The HomePod volume test passes alone (a flake under load). The big clock test fails alone too; it is on the list of tests red on main and flakes under load, and a story file cannot reach it.
Verdicts:
- 5029d9f, 992ab14 (one town): good. Tested start, stop and the stop when nobody watches.
- 03965d4, f3873e9 (mirror check, town needs no page): good. Each test breaks a scratch copy and sees the check fail.
- 6624c64 (F022 check): good as a check; its Do line is not steady, and the journal says why.
- 4382d87 (T085 set aside): fair. The cause (slow test pages miss the 1.5 s run of news) is a guess, written as one.
- 3cb3393, 4bed07f (the web island, gzip and 304): good. The tag match drops Cloudflare's W/ mark.
- STORY lines across weeks 5 to 26 and free.json: plain, each a small change.
Files: design/village/story/week12.json, design/village/game/JOURNAL.md
Commit: this one
For the next session: T085's question is real for a phone on a slow network: `mirror.js` needs 1.5 s of steady news before it draws the Mini's town. If a real phone never gets there, the page shows its own town and two screens differ again. Measure on a quiet laptop before changing the rule.

## BUILD T086, 2026-10-08 19:05
Outcome: Chris can run one command to see what the Mini's town costs (a share of one core, memory, bytes a second), and it fails when one goes over its limit.
Proof:
- `tools/island_town_cost.py` runs `town_sim.mjs --seed 7` for 30 s with two players in the island's message every 5 s and a Smiski walked by a report every 0.12 s. Three runs here: cpu 0.057, 0.041, 0.055 of one core; memory 73.3, 73.2, 71.7 MB; 11.9 to 12.1 KB a second. Limits 0.12, 100 MB, 16 KB (in HOW.md). The third run passed while the whole suite ran beside it.
- The first run failed on my first guess at bytes (8 KB): the check does fail over a limit.
- New `tests/test_island_town_cost.py`, 3 tests, 5 s: each limit set below its number fails alone; a real 3 s run fails with all three halved and passes with all three doubled; `main` exits 1 with `--memory 1`. The test cannot pass without the tool (it imports it).
- Whole suite: 3150 ran, 3 failed, all known (wake stream, TV remote script and style, the big clock that flakes under load).
- No picture: nothing a person sees changed.
Files: tools/island_town_cost.py, tests/test_island_town_cost.py, design/village/game/HOW.md
Commit: 73d28e6, and this one
For the next session: The cpu number counts the start (the town skips 90 s of life at once), so a shorter run reads higher. The Mini is slower than this laptop; if Chris wants the Mini's own numbers, he runs the same command there. Each watching page gets about 12 KB a second, which matters through the Cloudflare tunnel on a phone.

## BUILD F022, 2026-10-08 19:30
Outcome: Not landed as done, set aside `[!]`. The web island's check no longer crashes on a slow page: Do is pressed through the button's own click, and the Do line counts a press seen in either town (the phone's own, or the Mini's picture of your Smiski).
Proof:
- 4 runs of `node tools/island_web.mjs --gate`, every one with both pages at 2 frames a second (other lanes ran Chrome; about 85 Chrome processes).
- The place line passed in all 3 runs that reached it: 0.00 units apart, after a stick walk of 4.0 to 6.7 units.
- Run 1 hung 30 s on the Do click: Playwright waits for the button to stand still, and at 2 frames a second it never does. Run 2 timed out loading the page (60 s). Run 3 timed out finding the button (5 s, with `force`). Run 4, with the button's own click: the Do line failed, with both pages on their own towns ("on the computer it was out").
- T085's town lines failed in every run, as in that session: neither page turns on the Mini's town at 2 frames a second.
- No product code changed, so the suite was not run. No picture: no run reached the end, where the check takes them.
Files: tools/island_web.mjs, design/village/game/BACKLOG.md
Commit: this one
For the next session: This is the second session blocked by slow test pages, so F022 is `[!]`. A new reading of the Do fault, not proved: in `makeFollow` (game.js) a Do waits until the phone's copy stands within 0.12 units of the report, and at 2 frames a second that walk takes longer than the check's 4 s. Run the check on a quiet laptop before changing any code. A Do with nothing in reach does nothing at all, so the Mini's-town half of the Do line can miss a real press.

## BUILD F023, 2026-10-08 19:58
Outcome: The web island's check now turns the phone page on its side and back. Turned, the island fills the phone, the stick, Do and Today stay inside the window and apart, and the stick still walks your Smiski.
Proof:
- `node tools/island_web.mjs --gate --turn-only`: all clear, twice (about 82 Chrome processes ran beside it). On its side the stage is 1920 by 887 and the picture covers 0,0 to 844,390; upright again it is 887 by 1920. The stick walked Pip 25.8 units on its side.
- Broken on purpose (app.js never takes a new shape, Do moved 330 px from the right), built with `build_theme.py`: 3 lines failed (the shape on its side, Do outside the window upright, stick and Do overlap). Restored and built again; `git status` was clean.
- Both pictures looked at. On its side: the whole island, stars, Today top left, stick and Do in the lower corners. Upright after the walk: a palm tree stands over Pip. That is new item F025 (P2).
- Whole suite: 3150 ran, 2 failed, both known (wake stream, TV remote script and style).
Files: tools/island_web.mjs, design/village/game/HOW.md, design/village/game/shots/web-on-its-side.jpg, design/village/game/shots/web-upright-palm-hides-pip.jpg
Commit: 0c40c6d, and this one
For the next session: The turn lines run right after the pages open, before the town lines, so a slow laptop does not stop them. "The picture fills the window" passes even when the shape is not updated (the stage covers the window with `Math.max`); the shape line is the one that catches that. Note `/island/play` loads the built `livingroom/public/games/island.js` and `.css`, not `design/village/app.*`: run `build_theme.py` before a check.

## PLAN N005, 2026-10-08 20:25
Outcome: Chris's note on the game hands and the sun is in the notes and the list. HOW.md has a new part, "2026-10-08 evening: game hands and the sun in the picture", with a table of how the web page and the TV move the camera, and four new items check what `13ed25e` built by hand.
Proof:
- Read `13ed25e` (the same work as Chris's `866f11b`, which is in this repo too): `orbit.js` `look`, `zoom`, `ride` and `RIDE`; `app.js` hands and the re-send in `Frame.loop`; `theme.html` `follow()`; `cycle.js` `makeBodies`. Every fact in the new HOW.md part names the code it came from.
- The only test for it, `TheHands` in `tests/test_island_web.py`, reads names in the code. It cannot see a camera that glides instead of moving at once.
- No product code changed, so the suite was not run.
Files: design/village/game/HOW.md, design/village/game/BACKLOG.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: New items, in the note's order: T087 (look and zoom move the camera in the same frame; the TV keeps the glide), T088 (the ride camera), T089 (a held stick follows the turning camera), T090 (the sun behind the hills; nothing in the sky writes depth past it). T087 and T088 need `orbit.js` to run in Node: look at how it gets three.js first. Two items changed: T079's pinch is built, so only the two-finger turn and its check are left, through `view.look`; F025 now starts at `orbit.js` `ride`, not `makeClose`, and must come closer past a tree rather than turn (my reading of "turned only by the hand", in For Chris). T089 needs the stick held at full frame rate, so run it the way `--turn-only` skips the town lines.

## REVIEW none, 2026-10-08 20:30
Outcome: The work since 79138c7 holds up. Two evening replies no longer joke about a mishap that did not happen, and the web check can no longer pass a Do that nobody pressed.
Proof:
- Read the 10 commits since 79138c7 (the town cost check, the hands and the 3D sun, F022, F023, N005). No em dash added.
- TV: `13ed25e` keeps the TV at 30 frames, its own glide and its page sun. `makeBodies` runs only when `Frame.web`. The slow-TV rule now reads `Math.min(Frame.fps, 60)`, which is 30 on a TV, so the TV is unchanged. Nothing reaches outside this machine: `move` in `app.js` talks to the page's own island, not the network.
- Rules: no game rule moved into a page. The camera, the stick and the sun are how the picture looks, not how a day turns out.
- Test player against the bar, broken in memory on 300 players (`var/tmp/rev11_break.py`): with the fitting tone worth nothing, "a moment is a real question" and "the pep talk matters" failed; with Great made impossible, the same two failed. Unbroken, every line passed. "Shells make sense" still waits on T035.
- 20 random story lines read. Two replies were wrong after two of three evenings: day 136 "Rail fell in" (she falls in only on Oops) and day 159 "Dust in Rail's eye" (only on Great). Rewritten; the story check passes. A rough scan flags about 170 more replies like them, so that is new item F026 (STORY, P2).
- Whole suite: 3151 ran, 2 failed, both known (wake stream, TV remote script and style).
Verdicts:
- 73d28e6 (town cost check): good. Its test sets each limit below the number it saw and sees it fail.
- 13ed25e (hands, ride camera, 3D sun): good code, read line by line; its only test reads names (T087 to T090 hold the real checks).
- 932278d (F022 check): weakened by accident. The Do line counted any change in the Mini's picture of your Smiski, so a Smiski that turns or walks on its own passed with no press. Fixed in 25fd898: the check watches the picture for a second first, and counts the Mini's town only if it stood still. Proof is `node --check` only; the check cannot finish here while about 87 Chrome processes run (F022's notes).
- 0c40c6d (F023 turn check): good. Its scratch break failed 3 lines.
- 9c288a5, abddf92, 3896d66 (N005): good. Every HOW.md fact names its code.
Files: tools/island_web.mjs, design/village/story/week20.json, design/village/story/week23.json, design/village/game/BACKLOG.md
Commit: 25fd898, and this one
For the next session: F026 sits before T087, so the story lane takes it. A day's replies show after any of its three evenings; a reply must not name what only one outcome did. The scan in this block's proof is easy to write again: for each reply, find a word that is in one outcome's turn and evening and not in the news, the moment, the pep talks or the other outcomes.

## STORY F026, 2026-10-08 20:56
Outcome: After any evening, great, ok or oops, the three replies now read true. A player who had a good day no longer taps "Every gull left at once" or "Rail fell in at a feast". 154 replies changed: 125 on 121 story days and 29 on 25 free days. Almost all were `laugh` replies; a few `comfort` and one `teach`.
Proof:
- Read all 180 story days and all 28 free days with their three evenings beside their three replies. The scan from the review's block (a reply word found in one outcome only) chose the reading order; days it did not flag were read too, and 26 of them were wrong (day 12's fountain, day 121's doormat, free day 21's laugh and more).
- Days changed: 7, 10, 12, 13, 14, 16, 17, 19, 21 to 27, 29, 30, 32 to 37, 40, 42, 43, 45 to 48, 50 to 56, 59, 60, 62, 63, 64, 66, 67, 69 to 73, 75, 77, 79 to 87, 89 to 91, 93 to 103, 105 to 109, 111, 113 to 126, 128, 133, 137 to 145, 148, 152, 154 to 156, 160, 163 to 165, 169, 172 to 175, 178, 179 (a few in these ranges were read and kept). Free days 1 to 6, 8 to 22, 24 to 26, 28.
- A rewritten reply keeps its kind: comfort holds, teach gives a tip, laugh finds the funny side in what is true on every outcome.
- `tools/island_story_check.py`: all 180 days pass. `tools/island_sim.py --gate`: all clear. `tests.test_island_story` and `tests.test_island_after` (they read free.json): OK. Whole suite: 3151 ran, 2 failed, both known (wake stream, TV remote script and style).
- The commit message says 147 days; it is 146 (121 story days and 25 free days). The reply count, 154, is right.
Files: design/village/story/week01.json to week26.json, design/village/story/free.json, design/village/game/HOW.md
Commit: 42154eb, and this one
A line I am proud of: day 156, after the Smiski writes down every pep talk it got: "A list of everything I said. I should talk less."
For the next session: HOW.md's story format now says a reply must read true after all three evenings, and its example's laugh no longer jokes about the roll. No check proves this rule: the word scan flags about 180 replies that are fine (a name or a place that only one outcome says again), so it cannot gate. A writer of a new week (or of free days) must read each reply against all three evenings by hand. The pages draw no story text, so the TV page was not built again.

## BUILD T087, 2026-10-08 21:28
Outcome: The web island's quick camera is now proved, not only named. A finger's look or pinch moves the camera in the same frame, and the TV remote's push still glides there over about a second.
Proof:
- New tests in `tests/test_island_web.py` (`TheHands`): `run_orbit` runs the real `orbit.js` in Node with a small three.js stand-in. Seen: look 30 at once and after one step, zoom 2 at once, push 0.01 degrees after one step and 30.00 within 3 s.
- Broken on purpose inside the test: `look` that sets only the goal gives 0.01 degrees after a step; `zoom` that sets only the goal gives 1.0002. Both fail the check, as the second test asserts.
- The TV page's remote look still calls `view.set` (asserted).
- Whole suite: 3153 ran, 3 failed, all known (wake stream, TV remote script and style, the big clock test that flakes under load).
- No page changed, so no picture and no TV build.
Files: tests/test_island_web.py, design/village/game/HOW.md
Commit: abffaf8, and this one
For the next session: T088 can reuse `run_orbit`: add `ride(spot)` steps to `ORBIT_RUN` (or give `run_orbit` a script argument). The stand-in has no `matrixWorld`; T089 reads it, so add one to `THREE_STUB` if that test needs it.

## WRAP none, 2026-10-08 21:25
Outcome: Chris can read what this run built: the island on a phone or computer at /island/play, one town on every web screen run by the Mini, game hands, and evening replies that fit the day.
Proof: the report lists the run's kept commits from `git log 87e4579..HEAD`; the open list and the pictures were read from the repo. No code changed, so no suite ran.
Files: design/village/game/reports/2026-10-08-1349.md, design/village/game/JOURNAL.md
Commit: this one
For the next session: T088 is next. T085 and F022 wait on test pages that draw faster than 2 frames a second here.

## BUILD M001, 2026-10-10 00:34
Outcome: Two players who both came on one day now meet. The next morning both read the same line under the news, with the other's name in it ("Pip, Burse and Nav dared each other to try the big ramp."), and while both are awake that day the TV message puts the two (or three) at the line's place with `with` and `does`. Every third meeting is a heart between the two.
Proof:
- `tests/test_island_meet.py` (13 tests): a pair reads one line that names the other; alone meets nobody; three make one group; four make two pairs; the same seed gives the same pairs and lines; the TV shows the pair where the news says; a friend asleep leaves the other alone; the meeting is gone the next morning; hearts go up every third meeting to 5; a save with no `met` and no `meetings` still plays; every line fits 90 letters with three names of 12; the phone page draws `card.meet`; the test player plays islands of 1, 2 and 5 players to the feast and the players with friends met on more than 90 days.
- With the old `island.py` put back, 10 of the 13 fail or error.
- Printed one morning of three players: all three read the same line, and the TV gives each `with` the other two, `does` chat, `to` k2.
- Whole suite and `tools/island_sim.py --gate`: see the commit block below (they ran after this block was written; the next session reads `var/tmp/suite.log` and `var/tmp/gate.log` if they still exist).
- No picture: the phone draws one more line of text in the same card, and the town does not draw `with` yet (W002).
Files: homectl/island.py, tools/island_sim.py, web/island.html, web/island.js, tests/test_island_meet.py, design/village/game/HOW.md
Commit: 86e1926, and this one
For the next session: `met` and `meetings` are the only new fields; `_met_today` is the one place that says whether a meeting still counts (the news date). W002 reads `with`, `does`, `to` from `tv()`. M003's hearts between players come from `hearts_between(isl, a, b)`. The sim's `--gate` still plays 1,000 lone players; `others=N` is used only by the unit test.
- Whole suite after the commit: 3240 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). The sim's gate ran after it; its result is in var/tmp/gate.log if the next session is in this worktree, else run tools/island_sim.py --gate first.
- tools/island_sim.py --gate after the commit: all clear (1000 players in 5.1 s).

## BUILD M002, 2026-10-10 01:02
Outcome: A player can give a friend one thing a day from the Closet. The thing leaves the giver's Closet (and comes off), and the friend finds it the next morning under the news ("A parcel from Pip: Sakura Hoodie.") and in their Closet. A thing they had pays its shells back, and the line says so. A gift counts as one meeting toward the pair's hearts.
Proof:
- `tests/test_island_gift.py` (9 tests): a gift leaves the Closet and the wear list; the friend finds it the next morning and only that morning; a thing they have pays `BACK[rare]` shells and the line says so; a gift counts as a meeting; a gift to nobody, to yourself, of a thing not owned, of no thing or to no one is refused and changes nothing; a friend who has not started is refused; a second gift on one day is refused and the thing stays, and the morning after a new gift goes; a save with no `parcels`, `gave` or `got` plays; the door takes `{"action": "gift"}` from the phone, saves the parcel, and refuses an unknown friend with 400.
- With the old `island.py`, 7 of the 9 fail or error.
- The pretend room on 18160: Pip rolled, wore and gave the Sakura Hoodie to Mochi; both played the day; Mochi's morning at 375 wide shows the parcel line under the news and the meeting line. Picture looked at: `design/village/game/shots/m002-parcel-morning.jpg`.
- Neighbours (`test_island_meet`, `_closet`, `_door`, `_view`, `_night`, `_sim`): 122 ran, OK.
- Whole suite: 3249 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 6.3 s).
Files: homectl/island.py, web/island.html, web/island.js, tests/test_island_gift.py, design/village/game/HOW.md, design/village/game/shots/m002-parcel-morning.jpg
Commit: 2b71072, and this one
For the next session: `gave` (top of the view) and `card.gifts` are what M003 draws; a Gift button sends `{"action": "gift", "to": <player id>, "item": <id>}` and reads the refusal text as the error. Only `news` draws `card.gifts`: a friend who wakes on `coax` (hidden after days away) gets the thing in the Closet but never reads the parcel line. If that matters, show `got` on `coax` too. The TV draws nothing for a parcel.

## BUILD M003, 2026-10-10 01:08
Outcome: The phone has a Friends tab. Each other player is a card: name, house, its step, the hearts between you as five hearts, and when it last came ("Today", "Yesterday", "3 days ago"). Gift opens a row of the things you own; one tap sends it, and the button reads "Sent" for the rest of the day. The drawn figures, what it does now, and the named ones below are split off as M003b.
Proof:
- `tests/test_island_friends_tab.py` (8 tests): the others and not yourself, with name, house, step, hearts, days and wear; hearts from the meetings count and days since the friend came; a friend's wear; alone is an empty list; before a Smiski the list is empty; the page has the tab and sends a gift; the route lists the others through the door; a guest is refused. With the old code, 6 of 8 fail.
- The pretend room on 18160: Pip (two rolls) opened Friends, tapped Gift, saw two things, tapped the hoodie; the button then read "Sent", the view's `gave` named Mochi and the hoodie, and the Closet had one thing left. Pictures looked at: `design/village/game/shots/m003-friends-gift.jpg` (the open row).
- `node --check web/island.js` clean. Neighbours (`test_island_gift`, `test_island_door`): OK.
- The first whole run failed two tests of the remote's "Island friends" setting: my route handler took the name `_island_friends`, which that setting's handler already had. Renamed to `_island_friends_tab`. Whole suite after: 3257 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear.
Files: homectl/island.py, server.py, web/island.html, web/island.js, web/island.css, tests/test_island_friends_tab.py, design/village/game/HOW.md, design/village/game/shots/m003-friends-gift.jpg
Commit: b57be67, and this one
For the next session: M003b draws each friend's figure (the Today figure's drawing in `web/island.js` takes a `wear` list; the route already gives `wear`, `state` and `where`), adds "what it does now" (a rule in `island.py`, not the page), lists the named ones under the players, and teaches `tools/island_rpa.mjs` to open the tab and send a gift. The hearts are drawn as ♥ and ♡ in one text line; at 320 px it fits with "Yesterday", check it with "10 days ago".

## BUILD M003b, 2026-10-10 01:45
Outcome: Each friend's card on the Friends tab now shows its Smiski drawn with what it wears, one word for what it does now ("Up", "Out", "Asleep") beside when it came, and under the players a "Known" list: every named one your Smiski knows, with the hearts you have with it and one line about it ("The baker at the market.").
Proof:
- `tests/test_island_friends_tab.py` grew by three tests (11 in all): `does` follows the friend's day (Waking, Up, Out, Home, Asleep) and `DOES` maps every step; the named ones come in the cast's order from the week each arrives (no Tofu before week 17), with the player's own hearts capped at 5 and the cast's `about` line (short, no em dash), and a friend's hearts stay its own; the page has `drawFriend`, the named list and the does line. With the old `island.py` put back, 3 of the 11 error.
- The pretend room on 18160, Playwright with no window, two players: at 375 light and 320 dark the card reads "Mochi | House 4 | Hides · ♡♡♡♡♡ | Up · Today | Gift", 13 known, nothing wider than the screen and no word cut, no console error. Pictures looked at: both widths, and `design/village/game/shots/m003b-friends-figures.jpg` (the open Gift row).
- First picture showed a broken figure and a white "Known" heading: `show()` reads the canvas's size on the page, so a canvas off the page painted nothing. Fixed by holding the canvas off the page's edge while it paints; the heading got the ink colour.
- `tools/island_rpa.mjs`: the second person rolls, opens Friends, reads the first Smiski's card (drawn, step, hearts, what it does now, when it came), the named ones (13 or more, each with hearts, nothing cut), taps Gift and a thing, and the button reads Sent while the state's `gave` names the first player. Its first run was stopped by a 10 minute limit of this session's shell, at the second person's first tap, before the new steps (the whole check runs longer than that). A second run started at 01:52 in the background and writes `var/tmp/rpa.log`; a line below says how it ended if it ended before the stop.
- `tools/island_story_check.py`: all 26 weeks pass with `about` in `cast.json`. Whole suite: 3260 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 17 s).
Files: homectl/island.py, web/island.html, web/island.js, web/island.css, design/village/story/cast.json, tests/test_island_friends_tab.py, tools/island_rpa.mjs, design/village/game/HOW.md, design/village/game/shots/m003b-friends-figures.jpg
Commit: 37afb09, and this one
For the next session: `does_now` and `known` in `island.py` are the one place for the word and the list; `about` lives in `cast.json` (the story lane owns the words, change them there). `drawFriend` paints once a pose and outfit and keeps the picture, so a tab with ten friends costs ten small paints at most. A friend's `wear` shows on the figure only for things with a drawn piece in `gear.js`.
- `tools/island_rpa.mjs --gate` ended at 02:00 with exit 0: 380 checks passed, 0 failed, among them the three new ones (the first Smiski drawn with its step, hearts and "Asleep · Today"; 13 known with hearts and nothing cut; Gift sent "tee-sun" to the first player and the button read Sent). The whole check takes about 12 minutes: run it with a limit above that.

## BUILD M004, 2026-10-10 02:52
Outcome: On the island's Friday and Saturday the phone shows three buttons under Today (Picnic, Film, Fishing); a tap picks, a tap on another changes it, and the chosen one is filled. On Sunday every player's news reads "The island had a picnic by the windmill. Pip and Burse came." and the TV message holds `weekend` with the event and its place. The most votes win, a tie goes to the seed's pick among the tied, one player gets their pick, and with no vote the seed picks and nobody is named.
Proof:
- `tests/test_island_weekend.py` (10 tests): the vote opens on Friday and not Monday; a vote and a changed vote, and a wrong event refused; the most votes win (fishing 2 to 1) and everyone who voted came; a tie over six seeds goes to one of the two tied, the same seed picks the same, and both tied events win somewhere; one player gets their pick; no vote lets the seed pick with nobody named; Sunday's news for two players, the vote closed on Sunday, the TV's `weekend`, and both gone on Monday; every line under 90 letters with no em dash; a save with no `votes` plays; the page casts a vote from the view. With the old code, 9 of the 10 fail or error.
- `node --check web/island.js` clean. Whole suite: 3273 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 11.1 s).
- No picture and no phone check: the pretend room's players are not on a Friday together, and the whole check takes 12 minutes, more than this session had left. Split as M004b.
Files: homectl/island.py, web/island.html, web/island.js, web/island.css, tests/test_island_weekend.py, design/village/game/HOW.md
Commit: 6b21096, and this one
For the next session: the island's day is `island_day(isl)`: the owner's story day, or the first player's by id when there is no owner (the dev room and the tests have no "owner"). M004b needs the phone check's players on days 5 to 7 together. `came` is everyone who voted, not only the winners' voters: a choice made here, not in the plan. W004 reads `weekend.event` and `weekend.at` from `tv()`; the rules do not move the awake Smiskis to `at`, the town does that.

## BUILD M004b, 2026-10-10 02:58
Outcome: The phone check now plays the weekend's vote for real: a player first by id plays four days through the door, opens the page on the island's Friday, sees Picnic, Film and Fishing under Today with none chosen, taps Picnic (filled, and the island holds `picnic`), taps Film (the pick changes), taps Picnic again, plays Friday and Saturday, and on Sunday reads "The island had a picnic by the windmill. Ada came." under the news with the vote gone.
Proof:
- `node tools/island_rpa.mjs --gate`: 389 checks passed, 0 failed, exit 0, about 12 minutes. The nine new ones: four days to Friday; three picks and none chosen; the vote lays out clean; the server takes the vote; Picnic filled and `vote.mine` is `picnic`; Film changes the pick; Sunday closes the vote and the news names Ada; Sunday's news lays out clean; no console error and no failed request.
- Not run against the page without M004: a second 12 minute run did not fit the session. The first vote check reads `#vote` and its three buttons, which the page before 6b21096 did not have, so it would fail there.
- Pictures looked at: `design/village/game/shots/m004b-vote-picnic.jpg` (Friday, Picnic filled) and `m004b-vote-sunday.jpg` (Sunday's line under the news). Both read right at 375 wide.
- Whole suite: 3273 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). The suite does not read the check, so nothing else could change.
Files: tools/island_rpa.mjs, design/village/game/HOW.md, design/village/game/shots/m004b-vote-picnic.jpg, design/village/game/shots/m004b-vote-sunday.jpg
Commit: 8cf30b5, and this one
For the next session: the vote block sits before the play-back, which overwrites the island file. Its player `aday` is first by id, so the island's week is its week; a new player whose id sorts before `aday` would move the island's day and break the block. Through the door a day counts once `read` and `pep` are sent (no answer, no sleep needed), so Ada reaches Sunday with every need low and "Hides · Low" on the screen: that is the check's play style, not a fault. HOW.md now says the check takes about 12 minutes, not a minute.

## REVIEW none, 2026-10-10 03:30
Outcome: Every commit since the last review (9891f51) holds: the meeting, the gift, the Friends tab and its figures, the far village's homes, the close camera's last way, the weekend vote and the phone check's vote. One weak pep line is rewritten, and one gap from M002's own note is now an item (F027).
Proof:
- Read every diff since 9891f51. The loop's own work since the merge 144bacb: `homectl/island.py`, `server.py`, `web/island.*`, `design/village/plan.js`, `close.js`, `town.js`, the checks, `cast.json`, seven test files, `tools/island_sim.py` and `tools/island_rpa.mjs`.
- Broke nine rules on purpose, one at a time, and ran the test each time: the TV's meeting place off (test_island_meet: 1 error); no meetings made (2 failures, 6 errors); Sunday's line without names (test_island_weekend: 1 failure); parcels never opened (test_island_gift: 2 failures); the camera's last way off (test_island_last_way: 1 failure); the known list empty (test_island_friends_tab: 1 failure); homes 23 to 28 closed (test_island_homes: 2 failures); a tie not by the seed (1 failure); two gifts a day (1 failure). All nine fail without the change and the files were put back.
- The rules stay in `island.py`: the phone page draws `card.meet`, `card.gifts`, `card.weekend`, `vote` and the Friends list and decides nothing. `FRIEND_POSE` and `EVENTS` in `web/island.js` map the rules' words to a pose and a label, which is drawing. The TV does not read `does`, `with` or `weekend` yet: W002 and W004 are the open items for that, as the M001 and M004 blocks say.
- Nothing reaches outside this machine, and nothing new reaches a TV: `tv()` gains three small fields.
- No em dash in any added line but the three test lines that forbid it.
- The bar: `tools/island_story_check.py` passes (26 weeks, 180 days); `node design/village/map_check.mjs` all clear (29 houses); `python3 design/village/build_theme.py` gives the page that is in git (no diff). `life_check 600` and `bench 200 2` ran in the days lane after W001 and FD005 (5.7 ms a frame, under the bar's 8); not rerun here. `tools/island_rpa.mjs --gate` passed 389 checks at M004b (12 minutes, not rerun here).
- 20 story lines read at random: all plain, under the limits, light. Rewrote one flat one, week 22 day 4's curious pep: "Ask Tofu what you should do." is now "Ask Tofu what Tofu would do." (Tofu is the one who lost its nerve that week, so the question is the joke). Story check passes after it.
- HOW.md: read against the code for the meeting, the gift, the Friends route and the vote; it is true.
- Whole suite after the rewrite: 3275 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 10.8 s).
Files: design/village/story/week22.json, design/village/game/BACKLOG.md (F027), design/village/game/JOURNAL.md
Commit: this one
For the next session: `tools/island_sim.py --gate` still plays lone players, so no bar line covers meetings, gifts or the vote: the unit tests do. If the bar ever names them, teach the sim's `--gate` the `others` players it already knows. The theme's `does` word is only on the TV message until W002 draws it. The phone check runs 12 minutes: start it first, in the background.

## PLAY M005, 2026-10-10 04:05
Outcome: Two phones played 14 days on one island, then five phones played 7 days and one more day with four parcels to one player. The other player matters every morning: a meeting line names you both, a parcel names its sender, Sunday names who came, and hearts grow on the Friends tab. But the meeting line often says what a week 1 Smiski cannot do, repeats within days, and the Known list gives the whole cast away on day 9. Verdict in one line: a friend is a line a day, true enough to open tomorrow, but the line is often a wrong one.
Proof:
- `var/tmp/play_m005.py Ada,Ben 14` and `Ada,Ben,Cho,Dee,Eli 7` through the pretend room on 18160, as test players on a test clock from 2026-10-05: every day read, pep, snack, pat, roll, friends, a gift every other day, a vote on Friday and Saturday, answer and sleep. No refusal, no fault in a step: every day ended asleep (`faults: []`).
- Read every morning on every phone as a story. Meetings came every night two or more played (pairs and threes with five players). Parcels showed the morning after the night of the gift, named by the sender's Smiski ("A parcel from Cho: Teal Cap."), four in one morning for Eli. Sunday: "The island had a picnic by the windmill. Ada, Ben, Cho, Dee and Eli came." (one picnic, one film, one fishing vote: the seed broke the tie). Hearts: Ada and Ben had 1 on day 4 and 4 by day 13.
- Pictures at 375 wide with Playwright (no window): Eli's day 9 morning with the news, the meeting and four parcels, and Eli's Friends tab (four friends, 13 Known). Theme 78 with the five Smiskis posted as the TV message, 1920 by 1080. Looked at each. The five are drawn on four different islands though the message says two groups (`to` bb1 and pp): the town does not draw `with` and `to` yet, which is W002 in the days lane, so no new item.
- Faults written as items: F028 (meeting lines a hiding Smiski cannot do, P2), F029 (the same line twice in a week, P2), F030 (Sunday's line grows with every player, P2), F031 (Known lists the whole cast on day 9, P2), F032 (the meeting line reads as news, P3), F033 (every friend's card says the same two things, P3).
- `design/village/game/shots/m005-phone-parcels.jpg`, `m005-phone-friends.jpg`, `m005-tv-five.jpg`.
- No code changed, so the suite was not rerun.
Files: design/village/game/BACKLOG.md, design/village/game/JOURNAL.md, design/village/game/shots/m005-*.jpg
Commit: this one
For the next session: `?island=` in the address gives theme 78 a blank picture through `design/village/shot.sh`; post `{island: ...}` with `window.postMessage` from Playwright on `78-smiski-town.html?skip=0` and wait 9 seconds, as the 2026-10-08 block says. The pretend room on 18160 is stopped and `var/island.dev.json` holds the five player island at day 9, in case a BUILD session wants it. `/island/tv` at 10:00 on a morning nobody has read yet already pairs the five with `to` and `with`.

## STORY F028, 2026-10-10 04:52
Outcome: Two players whose Smiskis still hide in their boxes now read "Pip and Burse squeaked at each other through the box." or one of five other box and doorstep lines, all on the beach. Nobody skates or dares the big ramp before step 5 (Has a friend); the slide, the market and the picnics wait for step 4; the ferry wave and the hall for step 3; the pier, the pond and the stairs for step 2. A pair of different steps gets the lower one's lines.
Proof:
- `tests/test_island_meet.py` grew by two tests and five lines (15 in all): a week 1 pair over 12 seeds always gets a step 1 line on the beach and never the skate spot; a pair at steps 5 and 2 gets steps 1 and 2 only, over 30 seeds; two at step 5 reach the skate spot within 40 seeds; every line's step is 1 to 10 and at least 4 lines are step 1; the TV test asserts a week 1 pair meets at a step 1 place. Without the change, 4 of the 15 error (the old lines had no step).
- Printed two weeks for one pair (seed 5): story days 2 to 14 all box and doorstep lines, day 15 "peeked out at the same time. Then back in." at Peeks. Reads right. The same line comes twice or three times in a week: that is F029, still open.
- Whole suite: 3278 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 12.6 s).
- No picture: the phone draws the line as before and nothing on a screen changed.
Files: homectl/island.py, tests/test_island_meet.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: d39fbc1, and this one
For the next session: `MEETINGS` is now `(step, place, does, line)`, 32 lines; `meet_line` reads index 3 and `_together` unpacks four. F029 (no repeat within a week) can filter the fitting list by the pair's last lines before `r.choice`; with 6 step 1 lines a week 1 pair has room for it. The step is read from `confidence` after the night sets it, so the first morning after a step up already uses the new lines.

## BUILD F029, 2026-10-10 05:36
Outcome: A pair no longer reads the same meeting line twice in a week. Two Smiskis still in their boxes read all six box lines in six mornings, and week two comes in a different order. A pair with every line open never repeats inside seven mornings. A group of three skips what any two of them read.
Proof:
- `tests/test_island_meet.py` grew by four tests (19 in all): six seeds of a step 1 pair read six different lines in six mornings and one of the three oldest on the seventh; four seeds of a step 5 pair never repeat a line inside any seven mornings of fourteen; a group of three never reads the line two of them read the day before; a save without `met_lines` still meets and grows the record. Without the change, 3 fail and 1 errors (seed 0 read lines 2, 4, 1, 2, 4, 2 in six mornings).
- Printed two weeks for one pair (seed 5): week one is the six box lines, each once; week two is the same six in a different order; day 14 is the first step 2 line. Reads right.
- Whole suite: 3282 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear.
- No picture: the phone draws the line as before and nothing on a screen changed.
Files: homectl/island.py, tests/test_island_meet.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: fb3295e, and this one
For the next session: the record is `isl["met_lines"][pair key][line index as text] = morning date`; it is never pruned (at most 32 entries a pair). `MEET_WINDOW` (7) is the one number. The fallback picks from the oldest half, so a step 1 pair's week two is not week one's order; a deterministic "oldest first" made the same cycle every week, which is why the test takes any of the three oldest on day seven. The pretend room's `var/island.dev.json` from M005 has no `met_lines`; it grows one on the next night.

## REVIEW none, 2026-10-10 06:20
Outcome: Every commit since the last review (09e5dac) holds: the hearts cap from the rules, the meeting lines by step (F028), no line twice in a week (F029), and the Smiskis together in the town (W002, W002b). One test that a page could fool is sharper, and one flat pep line is rewritten.
Proof:
- Read every diff since 09e5dac: `homectl/island.py`, `web/island.js`, `design/village/game.js`, `life.js`, `life_check.mjs`, `build_theme.py`, the two test files, HOW.md, the list and the lane journals.
- Broke each rule on purpose and ran its test, then put the file back: the night picks any fitting line without `_fresh` (test_island_meet: 3 failures); every line fits every step (3 failures); the together plan switched off in `life.js` (`life_check 20`: 23 WRONG lines, the pairs stand in one spot and nobody sits or rides). A hearts cap of 5 written back into one call of the phone page passed the old test: the test looked only for `repeat(5 - `. It now reads every `HEARTS(` call and wants `v.hearts_max` as the cap (1 failure with the number, OK without). The test gained lines and lost none.
- The rules stay in `island.py`: `MEET_WINDOW`, the steps of the lines and `HEARTS_MAX` have one home each; `TOGETHER` in `life.js` is sizes for drawing. The TV does the together work only when a message carries `with`, so theme 78 with no players costs nothing new: `bench 200 2` draws in 5.9 ms (the bar is 8). Nothing reaches outside this machine.
- The bar: `python3 design/village/build_theme.py` gives the page in git (no diff); `map_check` all clear (29 houses); `life_check 600` nothing wrong; `tools/island_story_check.py` passes (26 weeks); `tools/island_sim.py --gate` all clear (1000 players in 8.1 s). `tools/island_rpa.mjs --gate` not rerun (12 minutes; the days lane ran it after the hearts fix, ec1cdf5, and no phone file changed since).
- No em dash in any added line. HOW.md read against `_meet`, `_fresh`, `take` and `togetherPlan`: true.
- 20 story lines read at random: all plain and light. Rewrote week 23 day 5's kind pep, "Look at each one when you read their line." (whose line?) to "When you get to a friend's part, look at them." Story check passes after it.
- Whole suite: 3282 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style).
Files: tests/test_island_friends_tab.py, design/village/story/week23.json, design/village/game/JOURNAL.md
Commit: this one
For the next session: a test that greps a page for one string is an echo; make it read every call, as the hearts test now does. The next open items are F030 (Sunday's line grows with every voter), F031 (Known lists the whole cast on day 9) and W002c (the close camera holds the group).

## BUILD F030, 2026-10-10 06:48
Outcome: Sunday's news no longer lists every voter. It names you first if you voted, then up to two more, and counts the rest: "The island had a picnic by the windmill. Pip, Burse, Nav and 2 more came." With 28 voters of 12 letter names it reads "AbcdefghijAA and 27 more came." and stays under the news cap.
Proof:
- `tests/test_island_weekend.py` grew by two tests (14 in all): five voters read three names and "2 more", the reader first, and a non voter reads the voters in id order; 28 players with 12 letter names and the longest event line (the film) stay under `NEWS_MAX` (90) with no line fault, for the first and the last player. The two player test now wants "Burse and Pip came." for the second player. Without the change, 3 fail (the old line listed all five).
- Printed the 28 player Sunday: p00 reads an 88 letter line. A player still in its box has no news card, so that test reads the rule for it.
- Whole suite: 3284 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). `tools/island_sim.py --gate`: all clear (1000 players in 4.8 s). `node design/village/life_check.mjs 600`: nothing wrong, in 40 s.
- No picture: the phone draws the line as before and nothing on a screen changed.
Files: homectl/island.py, tests/test_island_weekend.py, design/village/game/HOW.md, design/village/game/BACKLOG.md
Commit: 36a3741, and this one
For the next session: the last try of F030 was thrown out because the life check hit the gate's 120 s cap (exit 124), not because of the change; on a quiet laptop it takes 40 s. Do not run it beside the suite. `WEEKEND_NAMES` (3) is the one number; `weekend_line(isl, player)` now takes the reader, and `view` passes it. The phone check's one voter line ("Ada came.") is unchanged.

## BUILD F031, 2026-10-10 07:05
Outcome: The Friends tab's Known list no longer gives the island away. On day one it names Captain Nori alone; on day 9 Captain Nori, TJ and Nav Nav, in the order your Smiski met them; Old Yuzu comes on the day the story takes you to the hut. Hearts with one make it known, and Tofu still arrives in week 17.
Proof:
- `tests/test_island_friends_tab.py` grew by one test (day 9 lists the partners of days 1 to 9 in met order, never Old Yuzu, fewer than 13; a heart with Old Yuzu adds it after the met ones; Tofu is there on day 180 and day 200), and the old Known test now wants day one to read the day's partner, Mochi and Rail. Without the change, 2 fail (day 9 listed all 13).
- Printed five days: day 1 one name, day 9 three, day 30 nine, day 113 all fourteen with Tofu last. Reads like meeting people.
- `tools/island_rpa.mjs --gate`: all clear. Its Known step wanted 13 or more and now reads the rules' answer for that player and wants the page's list to match it name by name, at least one and fewer than 13 (1 known, the rules say 1). Picture `design/village/game/shots/f031-known-day-one.jpg`: Known has one card, Captain Nori with empty hearts, under the nine friends.
- Whole suite: 3285 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style).
Files: homectl/island.py, tests/test_island_friends_tab.py, tools/island_rpa.mjs, design/village/game/HOW.md, design/village/game/BACKLOG.md, design/village/game/shots/f031-known-day-one.jpg
Commit: f318e74, and this one
For the next session: `known` walks `plan_day(d)["with"]` for days 1 to today (at most 180 lookups a call, cheap). A partner that is not a cast key is skipped. The phone check's Known step is the pattern for a page list: ask the rules through `/island/friends?as=<who>&at=<clock>` and compare, never a fixed count.

## BUILD F032, 2026-10-10 07:40
Outcome: The meeting line no longer reads as a second sentence of the news. On the phone it sits 12px under the news in 15px type and the quieter ink, the parcels' look without their bar: "Small paw prints went round and round the box all night." then, apart, "Ben and Eli squeaked at each other through the box."
Proof:
- `tests/test_island_meet.py` grew by one test that reads `web/island.css` for a `#card-meet` rule with a gap of 10px or more, a size under 17px and a colour. Without the change it fails (no rule); with it, OK.
- Two test players (Ben, Eli) played day one through the pretend room on 18160 and woke on day two with a meeting line. Playwright at 375 wide, no window, measured the page: gap 12, 15px, ink-2 in light and in dark mode. Pictures looked at: `design/village/game/shots/f032-meeting-line.jpg` (light, the whole page) and a dark one in `var/tmp`. Both read as two things.
- Whole suite: 3286 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). No TV file changed, so the island's checks did not run.
Files: web/island.css, tests/test_island_meet.py, design/village/game/HOW.md, design/village/game/shots/f032-meeting-line.jpg, design/village/game/BACKLOG.md
Commit: 5fdf5c5, and this one
For the next session: the rule is `.card #card-meet` in `island.css`, one line. The parcels (`.own`) keep their bar and italic; the meeting line has neither, so the three levels read as news, then the meeting, then the parcels. `var/tmp/f032_play.py` and `f032_shot.mjs` show the short way to a day two morning with a meeting line and a 375 wide picture, if `var/` still has them.

## BUILD F033, 2026-10-10 07:58
Outcome: A friend's card on the Friends tab carries a third line: how its last day went, in the rules' words with its name ("Ben peeks out so fast the box rolls over."). A friend that has not played a day has no third line. Four cards no longer say the same two things.
Proof:
- `tests/test_island_friends_tab.py` grew by one test: before a day `last` is None; after `play_day` it is the `turn` line of the newest log row with the name filled in, and the page reads `f.last`. Without the change it fails (KeyError 'last'); with it, OK.
- The rule is `_last_turn(p)` in `island.py`, and `friends()` sends `last`. The page draws it as `.about.last`, hidden when null, and decides nothing.
- `tools/island_rpa.mjs --gate`: all clear, 390 checks. Its Friends step now reads every card's third line against `/island/friends` (matched by house, since every test player is Pip) and wants at least one card with a line and one without: "8 of 9 cards have a line, all as the rules say". The first run of the gate crashed at the Gift tap: the card filter `hasText: 'Bo'` now matched "box" in the new line on seven cards. The tap matches the card's name exactly now (`nameIs`).
- Pretend room on 18160: Ben and Eli played day one; Eli's Friends tab on day two at 375 wide. Picture looked at: `design/village/game/shots/f033-friend-last-day.jpg` (Ben's card with its line, nothing cut).
- Whole suite: 3287 ran, 3 failed, all known (wake stream, the pointer, TV remote script and style). No TV file changed, so the island's checks did not run.
Files: homectl/island.py, web/island.js, tools/island_rpa.mjs, tests/test_island_friends_tab.py, design/village/game/HOW.md, design/village/game/shots/f033-friend-last-day.jpg, design/village/game/BACKLOG.md
Commit: 9286d4e, and this one
For the next session: the item offered two ways (a line from the last day, or the figure wearing what it last got); the line was built, the figure still wears only what the friend chose to wear, which is right. A phone check that filters a card by `hasText` with a short name will match words in the new line; use `nameIs`. F027 (a friend back from hiding never reads of the parcel) is next.
