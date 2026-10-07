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
