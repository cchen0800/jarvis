# Smiski Island: the list of work

The loop (`gameloop/`) takes the first open item, top to bottom. The plan is
`design/GAME.md`. "Ready" is `gameloop/BAR.md`. How the marks and the lines
work is in `gameloop/PROMPT.md`, under "The list and its marks".

An item's first line is `- [ ] ID ROLE Title`. The runner reads it. The
lines under it say what to build and when it is done.

## Step 1. The rules and a test player

At the end of this step a script plays 180 days in a few seconds, and weeks
1 and 2 of the story have their words.

- [x] T001 PLAN How the game is built: write design/village/game/HOW.md 97f346f
  One file that a session with no memory can build against.
  Done when: it gives, each with a real example: the shape of the saved
  island (the players, each Smiski, the calendar, the timers, the day's
  cards); every action a player can send and what each one answers; the two
  kinds of story file (the plan of a week: who, where, how hard, which tone
  fits; and the words of a week), with one whole day as an example; the
  routes and how the server knows who asks; the message the TV page takes;
  and where each file of the game lives. Every item below names paths that
  fit it.

- [x] T002 STORY The story bible: design/village/story/BIBLE.md fe67fef
  What every story session reads first, so 26 weeks sound like one story.
  Done when: each of the twelve named ones has a voice (how they talk, what
  they want, a running joke, three lines as examples); your Smiski's own
  voice is shown at confidence steps 1, 4, 7 and 10; each of the 26 weeks in
  `design/GAME.md` has an outline (Monday's wish, three small moments,
  Friday's big moment, the weekend's town event, who is in it, where, what
  it sets up, what it pays off); each place the story uses has a name, a
  node in `NODES` of `design/village/plan.js`, and the week it opens, in
  `design/village/story/places.json`; the twelve named ones, with the body
  each one plays, are in `design/village/story/cast.json` (both shapes are
  in `HOW.md`); there is a short list of words and habits to stay away from.

- [x] T003 BUILD The story's files, their loader, and the story check 3998bb9
  `homectl/island_story.py` loads and checks the story's files.
  `tools/island_story_check.py` is the check the gate runs.
  The check also proves that each place's node is in `NODES` of
  `design/village/plan.js`, read with `node`, as `HOW.md` shows.
  Done when: the check does every line of part 2 of `gameloop/BAR.md`; a
  test gives it one broken week for each kind of fault and sees it fail, and
  a good week passes; with no week written it passes and says so.

- [x] T004 BUILD The plan of all 180 days as data 5a7a565
  From the bible: for each day, who the moment is with, where, how hard it
  is, which tone fits, and what kind of day it is (a wish, a small moment,
  the big moment, a weekend, a feast). One file:
  `design/village/story/plan.json`, in the shape `HOW.md` gives.
  Done when: 180 days in 26 weeks with the names in `design/GAME.md`; every
  name is in the cast and every place is on the island; the story check
  reads it and passes.

- [x] T005 BUILD The rules: a Smiski and one day 015b4d2
  `homectl/island.py`. A new island. A new player's Smiski with a name and a
  house. The steps of a day: the news, the moment, the pep talk, the
  evening, sleep. Three traits, ten steps of confidence, hearts with each
  friend, mood, trust. How a moment's score is made and how it turns out
  (Great, OK, Oops), with a roll that comes from the seed. The steps,
  the evening at 17:00, the day that starts at 03:00 and `MONTH_ENDS` are
  in `HOW.md`, under "Time, days and the seed" and "One day".
  Done when: tests cover each step of a day and each way a moment can turn
  out; the same seed gives the same day; an action that does not fit the
  step is refused with a reason and changes nothing; the rules take the
  time as an argument and never read the clock.

- [x] T006 BUILD The rules: needs, care and timers 9df81f6
  Split: this part is Snack, Pat, and the mood the needs make. A low need
  makes a bad mood, and a bad mood makes the moment harder.
  Done when: tests cover a snack, a pat, the snack limit, care refused
  while asleep, the mood from the needs, and the bad mood's cost.

- [x] T006b BUILD The rules: Walk, and timers dd403d2
  Walk (to a place open by now). A timer ends on the first read after it.
  Done when: tests cover a walk, a timer that ends, and a walk to a place
  not open yet refused.

- [x] T006c BUILD The rules: needs that fall b091a50
  Rest, food, fun and friends fall over the day, and the Smiski looks after
  most of them itself. Practise waits for T034, as HOW.md's table says.
  Done when: tests cover each need falling and being looked after, and the
  mood follows.

- [x] T007 BUILD The rules: the night, and a missed day 6df300c
  The night is run by the first read after 3:00, with no timer of its own,
  and it catches up: one night for each 3:00 that went by. It ends timers,
  makes the morning's card, and picks the night's event (a dream, a
  visitor, the weather, mischief, a change in the town). The story counts
  days played, not days on the calendar. One day away, three, seven: what
  `design/GAME.md` says under "A missed day".
  Done when: tests cover a night, three nights caught up at once, each kind
  of event, and each length of time away; nothing is ever lost.

- [x] F001 BUILD A Smiski that hid needs a day of care, not one pat (P2) 490e44b
  Found by the review of 2026-10-07. `design/GAME.md`, "A missed day": after
  3 days away "it needs one day of care before the story goes on". Today one
  `pat` in `coax` turns the step to `news`, and the story goes on that same
  day. Make the day after a hide a care day: pats, snacks and a walk, no
  moment, and the story goes on the next day. The bar still wants the story
  to go on within 2 days of play after any time away. Ferry (7 days) starts
  at `coax` too, so it follows the same rule.
  Done when: a test misses 3 days, pats, and sees no pep talk offered that
  day; after the night the step is `news` and the story day is the one it
  left at; the same holds after 7 days; HOW.md says so.

- [x] T005b BUILD The rules: confidence steps, mood and trust 8d305f7
  Split from T005, and placed after T007: it needs the night to play many
  days. The ten steps of confidence (`STEPS` in `island.py`)
  rise with the story day and the traits; `confidence` stays 1 today. Mood
  is made from the needs (T006 moves the needs); trust rises with a day
  played (T007's night moves it). `view` names the step (`step_name`).
  Done when: a test plays a Daily player who picks the fitting tone and
  sees steps 2, 4, 5, 7, 8 at the ends of months 1 to 5 (one more or less
  is fine) and step 10 only after day 180; mood follows the needs, from -2
  to 2; trust is never below 0.

- [x] T008 BUILD The test player: tools/island_sim.py bde3c25
  A script that plays the game with no phone and no TV.
  Done when: `--gate` does every line of part 1 of `gameloop/BAR.md` and
  passes in under 60 seconds; `--print SEED` prints one player's 180 days as
  text, one day after the other; the numbers were tuned in the rules, not
  in the script; the script has tests of its own counting.

- [x] T009 STORY Week 1, "The box on the beach" 9889e6c
  Done when: the week's words are written, the story check passes, and the
  test player plays the week.

- [x] T010 STORY Week 2, "The doormat" 087070c
  Done when: as for week 1.

- [x] F003 BUILD The test player is too slow to be a check beside another lane (P1) b744a49
  `tools/island_sim.py --gate` took about 50 s alone, and 69 s while a
  second lane ran its own checks. The bar's limit is 60 s. Make the rules
  or the test player faster. Do not change what it plays or what it judges.
  Done when: `--gate` takes under 30 s on this laptop when nothing else
  runs, and its digest is the same as before (c1dd8e4464f4db7d).

- [x] T011 BUILD The saved island: one file, written whole or not at all a768669
  `homectl/island_store.py`. `var/island.json` on the Mini,
  `var/island.dev.json` in the dev profile. A version number. Two requests
  at once do not lose an action.
  Done when: tests show that a crash in the middle of a write leaves the old
  file whole, an older version still loads, two writers both land, and a
  broken file is moved aside and reported, never replaced in silence.

- [x] F002 BUILD The story may name a thing: a seed, a star, a boat (P3) 2d04e95
  Found by the review of 2026-10-07. The bible's own lines name things ("I
  called it Pebble", "That star is called Toast"), and the story check
  fails any capital word that is not in the cast. Add a short list of named
  things to the story's data (with the week each is first named), and let
  the check take those words as names. A STORY session that needs one
  before then rewrites the line without the name.
  Done when: a test names "Pebble" in its week and passes, names it a week
  early and fails, and names "Gerald" and still fails; HOW.md says where
  the list is.

## Step 2. The phone: Today

At the end of this step Chris can name a Smiski and play a day on a phone,
with weeks 1 to 4.

- [x] T012 BUILD What the phone gets: `island.view` 6ac2fb1
  Split from the door on 2026-10-07: the door has nothing to answer
  without it. `island.view(isl, player, now)` in `homectl/island.py`, the
  shape in HOW.md "What the phone gets": the card of the step with its
  words, the three picks, `can` and `later`. It changes nothing.
  Done when: tests show each step's card and picks, `can` without a snack
  when it is full, and that the view changes nothing.

- [x] T012b BUILD The door: /island, /island/state and /island/act f15177a
  In `server.py`, the way the remote's routes are done. Who asks is who the
  login names, never what the page says. The owner only, in one constant.
  In the dev profile, on this machine only, `?as=NAME` may name a test
  player and `?at=TIME` may set the clock, so the phone check can play a
  whole day and the night after it. `ISLAND_PLAYERS` is the one constant.
  Done when: tests cover the owner, a guest (refused), a stranger
  (refused), an action that answers with the new state, and a wrong action
  that answers with a reason and changes nothing.

- [x] T013 BUILD The phone page, first visit: name it, pick its house, see it f270d2a
  `web/island.html` with its script and its style. The look follows the
  remote (`web/remote.css`), so it feels like one app. Split on 2026-10-07:
  the page and the first visit are T013; drawing the Smiski is T013b.
  Done when: a test serves the page; a first visit by taps names a Smiski
  and gives it a house; pictures at 375 wide, light and dark, were looked at.

- [x] T013b BUILD The phone page draws your Smiski up close, with its mood 2362750
  In the empty sky at the top of `web/island.html`, drawn the way
  `design/village/game/mock-today.html` draws it (`figure.js`), its pose
  and face from `smiski.mood` and `step`. The look follows the remote.
  Done when: the Smiski shows on the first card after Start and on each
  step; pictures at 375 wide, light and dark, were looked at.

- [x] T014 BUILD Today: play one whole day by taps b63417d
  The news. The moment. Three pep talks. Snack and Pat. In the evening it
  tells its day and you pick an answer. Sleep. A day that is opened only in
  the evening plays these one after the other.
  Done when: a day can be played from first tap to sleep, a reload in the
  middle comes back to the same step, and pictures of each step were looked
  at.

- [x] T015 BUILD The phone check: tools/island_rpa.mjs 1158bb8
  Done when: `--gate` does every line of part 3 of `gameloop/BAR.md` and
  passes; it starts and stops its own pretend server on a free port; it
  leaves a picture of every screen in `var/island-shots/`.

- [x] T016 STORY Week 3, "Warm bread" 1a1960e
  Done when: as for week 1.

- [x] T017 STORY Week 4, "The picnic" e11a514
  Done when: as for week 1. The week ends with the first feast.

- [x] N001 PLAN Chris's note: Mechanics first, as an app of its own on the TV, moved from the phone, smooth. S 6da4987
  Mechanics first, as an app of its own on the TV, moved from the phone, smooth. Story later.

  Chris, 2026-10-07, in his own words. At 08:20: "I want the actual game mechanics to work first, before we even, you know, implement the story. I kind of want to be able to have the island on the TV. I can control where we are on my phone. I want characters walking around. I want it to look very beautiful and smooth. And then we can add character to the game." At 08:30: "add it as its own app in jarvis".

  Put these items at the top of the open list, before every other open item, in this order.

  0. Smiski Island is its own app in Jarvis, next to the Games. Read design/GAMES.md first: the five games are apps this way, and they are live on both TVs (the branch now holds that code, merged from the deployed main). Follow that pattern:
     - The remote's Home gets an Island button next to Games. A tap opens the island full screen on that room's TV, the way a game opens. Home on the remote closes it, as for any app.
     - The page is the TV's own page, served by the TV's own machine, as the games are (livingroom/public/ on the P3, server.py on the Mini). It draws the same island as theme 78, from the same files in design/village/. Theme 78 stays the screensaver.
     - While the island is up, the phone remote becomes the island's controller, a face of its own, as the game pad is.
     - A press from the phone is a tap that cannot be held (GAMES.md, "taps only"). A drag, a pinch and a stick need a stream of small moves: send them through the same door as a message, at most 10 a second, and the newest wins.
     - Add it to every list a game is in, so the checks agree (GAMES.md, "To add a sixth game").
  1. The island on the TV, in that app.
  2. The phone moves the TV's view. On the phone: drag to go round the island, pinch to come closer, and tap a place on a small map of the island to fly the view there. The TV's camera follows smoothly, and goes back to its slow circle when the phone lets go (T029, T030, and the part of T026 they need).
  3. Characters walking around. Your own Smiski is on the island among the 50, and you can steer it from the phone with a stick (T021 in the TV lane, then T031).
  4. Beautiful and smooth. Give each of these an item with a number to meet: the camera eases and never jumps; a walk looks smooth with no slide or pop; the frame rate on a TV holds steady; the time from a touch on the phone to a move on the TV page is measured and kept short. Add a PLAY item that looks at it as Chris would, in pictures and in a short film made of frames, and asks "is it beautiful and smooth?".
  5. Then character. The day's moment, the pep talk, the evening, the Today tab polish (T018 to T020) and every STORY item wait until 0 to 4 are done. The phone's Today tab that is built stays, inside the island's controller.

  The story lane is stopped. Weeks 1 to 13 or more are written. Keep them, and write no more words until 0 to 4 are done.
  Done when: the note is turned into changes in HOW.md and items at the top of this list,
  in the order it asks, and the journal says what changed.

## First: Chris's note of 2026-10-07, the island as an app, moved from the phone, smooth

Chris's note N001 put these first. `HOW.md`, "Changed by Chris" and "The
island app on the TV", gives the shapes. The day's moment, the pep talk,
the evening, the Today polish (T018 to T020) and every STORY item wait
until T078 is done.

- [x] T071 BUILD Island is an app next to Games, and opens full screen on the bedroom TV d385353
  The Island button on the remote's Home, owner only. `{type: "game", id:
  "island"}` opens `/games/island` full screen, the way a game opens, and
  Home closes it. `island` goes in the four lists of `design/GAMES.md` ("To
  add a sixth game"); the TV's list of games still shows five. The page is
  `livingroom/public/games/island.html`, built by `build_theme.py` from
  theme 78's parts with `APP = true`, served with `ISLAND_CSP`. Theme 78 is
  built as before. The living room waits for C001.
  Done when: tests show the press opens the page on the bedroom's panel in
  the dev profile, a guest's remote has no Island button, and the lists
  agree; `node tools/remote_rpa.mjs --only games` and the games checks
  pass; a picture of the page at 3840 by 2160 was looked at, with the town
  walking and no screensaver chrome.

- [x] T072 BUILD The phone becomes the island's controller b7cc58a
  While the status says `game: "island"`, the remote shows the face
  `island`, as it shows the game pad for a game: a pad to drag on, Home,
  and a Today tab that opens the built `web/island.html`. The pad sends
  nothing yet (T073).
  Done when: a tap test in `tools/remote_rpa.mjs` opens the island and sees
  the face, opens Today and comes back, and presses Home; pictures at 375
  wide, light and dark, were looked at.

- [x] T073 BUILD The island's presses are in the closed list 6eda3ee
  `{type: "island", look | fly | steer | let_go}` is checked by
  `tvos.validate_island`: exactly one of the four, each number in its range,
  a place a short name. `activity.py` names the press `island` with no
  numbers in the record.

- [x] T073b BUILD The island's message door, newest wins c9d8dd3
  One slot each for look, steer and fly on the room's machine, delivered to
  `window.island.take(msg)` in the page the way a `media` press reaches
  `tvos/media.js`. `island.tv(isl, now)` in `homectl/island.py` makes the
  saved island's message (the part of T026 the app needs), sent when the
  app opens and after each action. The phone sends at most 10 a second.
  Done when: a test sends 30 looks in one second and the page gets the
  newest, never an old one after a new one; the phone sends no more than
  10 a second while a finger moves; the state message holds no typed text
  but the name.

- [x] T030 BUILD Look around from the phone f211b95
  Drag on the controller's pad turns the island on the TV, pinch comes
  closer, through T073's door as `look`. Let go, and after 8 seconds the
  camera goes back to its circle. `theme.html` takes `{orbit: ...}`
  already; the app page takes the same through `window.island.take`.
  Done when: a test shows the newest push wins and old ones are dropped;
  the time from a drag to the TV page's answer is measured on this machine
  and written in the journal.
  Split for time. This first part: drag and pinch on the pad, and let go.
  The newest push wins is proven by T073b's tests.

- [x] T030b BUILD A drag starts where the TV's camera is e0d9589
  The phone keeps its own turn (from 0), tilt (from 30) and zoom (from 1),
  so the first drag can jump the camera from where it was circling. Start
  the drag from the camera's place (the TV page says it, or the look is
  sent as a change), and measure the time from a drag to the TV page's
  answer on this machine.
  Done when: a test drags once after the camera has circled a while and
  the camera moves by no more than the drag; the time from a drag to the
  TV page's answer is written in the journal.

- [x] T029 BUILD The map: tap a place and the view flies there 363dfc5
  Changed by Chris's note: a tap flies the TV's camera, it is not a walk.
  A small map of the island on the controller, made from
  `design/village/plan.js`, with the places and your Smiski's dot. A tap
  sends `fly` with the place's node. `orbit.js` aims at the middle of the
  island today: it gains an aim point that moves (the part of T024 this
  needs), and the camera never goes under the ground or through a house.
  Done when: a tap on each of five places flies the view there in a film
  of frames that was looked at; the phone check covers the map.
  Split for size. This first part is the TV page: `orbit.js` gains an aim
  that moves, and `theme.html`'s `makeGame` gets a `fly` hand (the node
  from plan.js), so a `fly` message flies the view there; a film of five
  flights, looked at. The phone's map is T029b.

- [x] F005 BUILD A drag after a map tap turns round the place, P2 63ce71e
  After a tap on the map the flight owns the TV's camera for about 24
  seconds, so a drag on the pad does nothing until it ends (`orbit.js`
  `step` returns before `at` is used). Chris taps a place and then wants to
  look round it. A look during a flight should end the stay and turn the
  camera round the flown place from where it is, with no jump, and let go
  should fly back to the circle after the usual 8 seconds.
  Done when: a test flies to `c4`, sends a drag of 30 degrees, and the
  camera turns 30 degrees round `c4` with no frame's move over 3 times the
  one before; the camera still never goes under the ground or into a house.

- [x] T029b BUILD The map on the phone 92ac47a
  A small map of the island on the controller, made from
  `design/village/plan.js`, with the places and your Smiski's dot. A tap
  sends `{"type": "island", "fly": <node>}` through the remote's `send`.
  Done when: `tools/remote_rpa.mjs --only games` taps five places and sees
  five `fly` presses with the right nodes, at 390, 375 and 320 wide; a
  picture of the map at 375 was looked at.

- [x] T029c BUILD Your Smiski's dot on the phone's map 2c67071
  Split from T029b. The map on the island face shows where your Smiski is
  now, from what `island.tv` already sends, and moves when it walks off.
  Done when: a test puts the Smiski at two places and the dot is at each;
  a picture at 375 was looked at.

- [ ] T031 BUILD Steer your Smiski on the TV
  A stick and one button on the controller. Your Smiski (T021) walks where
  you push, through T073's door as `steer`. It stays on ground a Smiski can
  stand on, by the same test `map_check.mjs` uses. The camera follows. The
  button does what fits the place: say hi, sit, kick the ball, pat the cat.
  The town's 50 keep walking about.
  Done when: a test walks it into the sea, a house and a wall and it stops
  at each; pictures of steering were looked at; the time from a push to a
  step is measured and written down.
  Split 2026-10-07 into four parts, each one session. T031 is now the TV's
  part only: a `steer` message (the door and its slot already pass it,
  `homectl/tvos.py`) walks your Smiski on the TV page, out of `life.drive`,
  and it stops at the sea, a house and a wall by the ground test of
  `map_check.mjs`. A steered walk goes through `watchWalks` in
  `life_check.mjs` (see T075's note). Done when: a node test walks it into
  the sea, a house and a wall and it stops at each, and the 50 keep walking.

- [ ] T031b BUILD The stick on the phone
  A stick on the island face that sends `{"type": "island", "steer": {x, y}}`
  at most once each `ISLAND_GAP`, and `let_go` when the thumb lifts. It must
  not break the drag, the pinch or the map's taps (`web/remote.js`).
  Done when: `tools/remote_rpa.mjs --only games` pushes the stick four ways
  at 390, 375 and 320 wide and sees the right `steer` presses; a picture at
  375 was looked at.

- [ ] T031c BUILD The button does what fits the place
  One button beside the stick. Add `press` to the door's closed list
  (`validate_island` in `homectl/tvos.py`) with its slot. On the TV, your
  Smiski says hi to the nearest one, sits on a free seat, kicks the ball,
  or pats the cat, whichever is nearest and fits.
  Done when: a test puts it by a seat, the ball and Neko, and the press
  does the right thing at each; pictures were looked at.

- [ ] T031d BUILD The camera follows the steered one
  While you steer, the TV's camera follows your Smiski as Find does
  (`close.js`), and flies back to its circle 8 seconds after the last push.
  Done when: a node test steers it across the square and it stays in the
  middle third of the picture with no frame's move over 3 times the one
  before; the time from a push to a step is measured on the built page and
  written in HOW.md; pictures of steering were looked at.

- [x] T074 BUILD The camera eases and never jumps f02da59
  Measured on the app page in a hidden Chrome, from the camera's place in
  each frame, during a drag, a let go, a pinch and a fly.
  Done when: a check fails a page whose camera jumps (made on purpose in a
  scratch copy) and passes the real one: no frame's move is more than 3
  times the one before it, and a fly takes 0.8 to 2 s and starts and ends
  slow.
  Split 2026-10-07: `fly` has no hand in the page until T029, so T074 is
  the drag, pinch, let go and find (`camera_check.mjs`). T074b is the fly.

- [ ] T074b BUILD A fly takes 0.8 to 2 seconds and starts and ends slow
  Needs T029 (the `fly` hand in `theme.html`). Add a fly to the film in
  `design/village/camera_check.mjs`, after the find.
  Done when: the check films a fly to five places, each takes 0.8 to 2 s,
  each starts and ends under a tenth of its top speed, and no frame moves
  more than 3 times the one before; a scratch copy whose fly jumps fails.

- [x] T075 BUILD A walk looks smooth, with no slide and no pop 863b92b
  Measured in `life_check.mjs` over 600 s, for the 50 and your steered
  Smiski.
  Done when: no Smiski in sight moves more than 0.4 in one frame, and a
  walker's speed is within 15% of the speed its steps show; the check
  fails a scratch copy that slides or pops.
  Built for the 50 and for a player's Smiski that the game drives. A
  steered Smiski (T031) is not built; T031 must walk it through
  `watchWalks` in `life_check.mjs` too.

- [ ] T076 BUILD The frame rate holds while you steer and look
  `bench.sh` on the app page, with 50 walking, your Smiski steered and the
  camera moving.
  Done when: frame work is 8 ms at most, and 95% of frames are 20 ms apart
  or less on this laptop in a hidden Chrome; the numbers are in the journal.

- [ ] T077 BUILD A touch reaches the TV fast, and a check keeps it so
  A tool that taps the controller with Playwright in the pretend room and
  times each tap to the TV page's answer (the page notes the time it took a
  message).
  Done when: half the taps answer under 60 ms and 95% under 120 ms on this
  laptop; the tool exits 1 above that; the numbers are in the journal.

- [ ] T078 PLAY Is it beautiful and smooth?
  Look at it as Chris would: open the island from the remote, drag, pinch,
  fly to three places, steer your Smiski round the square. Pictures at
  3840 by 2160 and a crop at couch size, and a short film made of frames
  of each move.
  Done when: each fault is an item, and the journal has a verdict in one
  line on the question "is it beautiful and smooth?".

## Step 2, the rest: waits for T078

- [ ] T018 BUILD Today feels alive
  Your Smiski breathes and blinks. A pat makes a heart. A snack is eaten.
  A card slides in. The page says so when it loads, when it has nothing, when
  it fails, and when the phone is offline. It moves less for a person who
  asked for less motion.
  Done when: each of those has a picture or a test, and the phone check
  still passes.

- [ ] T019 PLAY Play days 1 to 28 on the phone, as three people
  Done when: each fault is an item in this list, and the journal has a
  verdict in one line on the question "is a day fun?".

- [!] T020 BUILD A way in from the remote (folded into T071 and T072 by Chris's note N001: the Island button is the way in, and Today opens from the controller)
  One entry in `web/remote.html` that opens the island, for the owner only.
  Done when: the entry is there for the owner and not for a guest, and the
  remote's own checks still pass.

- [ ] F004 BUILD P3 A sleeping Smiski on the phone has its eyes open
  Seen 2026-10-07 in the asleep step (`shots/phone-asleep-dark.jpg`): it
  sits, but with the day's open eyes. `smiski.js` has no closed eyes.
  Done when: the asleep step draws it with its eyes shut, and the TV's
  figure is unchanged (`map_check`, `life_check` pass).

## Step 3. The TV shows it

At the end of this step your Smiski has a name on the TV, walks where the
game says, and gets a close scene for its moment.

- [x] T021 BUILD Your Smiski lives in the town 8092280
  In `design/village/life.js` and `folk.js`, and a new part
  `design/village/game.js` added to `PARTS` in `build_theme.py`, as
  `HOW.md` says. A player's Smiski takes the
  place of one of the 50 that has no name, so the count and the cost stay.
  It has its house and its outfit. It can be told: walk to a place, wait at
  the end of the pier, hide behind its house, be away.
  Done when: `life_check.mjs` knows the new states and passes; the frame
  cost is under the bar; a picture of each state was looked at.

- [x] T022 BUILD The twelve named ones are on the island aaac5b6 (Yuzu and Luna's pictures: FT001)
  Each is one of the 50, at its own place, as the bible says: Mochi at a
  market stall, Captain Nori at the lighthouse, Sir Lin and Sir Ko at the
  hall, Old Yuzu at the hut on the mountain, and so on. Neko the cat is a
  new small shape. The bodies are `body` in `design/village/story/cast.json`.
  Tofu's body (47) is not on the island before week 17.
  Done when: each one can be found in a picture at its place, and the
  island's checks and the frame cost pass.
  Split 2026-10-07: T022 is the eleven with a body (and Tofu's body kept
  off the island while the message says so); Neko is T022b.

- [x] T022b BUILD Neko the cat walks the square 68f3090
  A new small shape in `design/village/` (not one of the 50, so it adds a
  little to a frame), at the square, as `cast.json` says (`body: null`).
  Done when: Neko can be found in a picture at the square, and
  `life_check`, `map_check` and the frame cost pass.

- [x] T023 BUILD Names over heads 04d0ceb
  A small name over each player's Smiski. A named one shows its name when
  the camera is close.
  Done when: the name's letters meet the size in part 4 of the bar, in a
  picture that was looked at.

- [x] T024 BUILD The close camera, and Find d73ee22
  In `design/village/orbit.js`. The camera flies to one Smiski, stays about
  15 seconds with one line of text, and goes back to its circle.
  Done when: pictures of the way in, the stay and the way out were looked
  at; the camera never goes under the ground or through a house; with no
  message the view circles as it does today.
  Split 2026-10-07: T024 is the flight in, the stay that follows the
  Smiski, and the way back, started by `find` (its `n` new). T024b is the
  line of text. Node has no `three`, so `orbit.js` cannot be imported by a
  `.mjs` check: put the close pose's math (Smiski spot -> camera spot and
  aim) where a check can reach it without `three`, or prove the path in
  Chrome over many Smiskis and turns.

- [x] T024b BUILD The line under the close camera 267cc4f
  One line of text (the `scene` or `find` message's `line`) at the bottom
  while the close camera stays, in the names' cream and green
  (`.sk-name`), gone when the camera leaves.
  Done when: a 3840 by 2160 picture of the stay was looked at, and its
  letters are at least 28 dots high.

- [ ] T025 BUILD Scenes: the TV plays the day's moment
  The TV page takes a message with the island's state. Two Smiskis meet at
  the place. Each way it can turn out has its own small act (a hop, a shrug,
  a tumble). Then the close camera shows it.
  Done when: a test page sends each kind of message, and a picture of each
  scene was looked at.

- [ ] T026 BUILD The TV's home page hands the island to theme 78
  A small `GET /island/tv`, and `tvos/standby.js` passes it on. Only while
  theme 78 is on the screen: one small read every few seconds, and nothing
  at all with another theme.
  `island.tv(isl, now)` in `homectl/island.py` is built by T073 (main
  lane): use it, do not build a second one.
  Done when: a test proves the read stops with another theme; the message
  is small; nothing a player typed but a name is in it.

- [ ] T027 BUILD What stays on the TV
  Its outfit. The weather of the day (rain, fog, a rainbow). The lanterns
  of a feast. The new arrival's box on the beach.
  Done when: a picture of each was looked at, and the frame cost passes
  with each one on.

- [x] FT001 BUILD P3 Old Yuzu and Luna in a picture at their places 1a721c7
  T022 left them proven by `life_check` (597 and 600 of 600 s near their
  points) but not by a picture: the hut and the tower sit high at the edge
  of the island, and the circling camera puts them off the frame or behind
  the slope. Needs T024's close camera.
  Done when: a picture of each, made with the close camera, was looked at.

- [ ] T028 PLAY Look at the TV as a person on the couch
  Done when: each fault is an item, and the journal has a verdict in one
  line on the question "does it read on the TV?".

- [x] FT002 BUILD P3 A named one keeps its name when the camera looks down 1a0bc10
  Seen 2026-10-07 in `shots/tv-luna-tower.jpg`: the close camera rose
  over the roofs near Luna's tower and looked almost straight down. Luna
  sat asleep, so the figure was short on the screen, under `NAMES.close`
  (60 stage dots), and Luna had no name. Old Yuzu, standing, kept it.
  Done when: a close picture of Luna asleep at the tower shows the name,
  and `life_check` holds a case of a named one seen from above.

## Step 4. Steer and look around

T029, T030 and T031 moved to Step 1b by Chris's note N001.

- [ ] T032 PLAY Steer and look, as three people
  Done when: each fault is an item, with a verdict in one line.

- [ ] FT003 BUILD P3 A step's length matches the drawn legs
  T075's check holds the body and the legs to one another: the legs turn
  by the ground moved divided by `stride` (`GAITS` in `life.js`). It
  cannot see if `stride` itself is wrong for the drawn figure: a copy with
  the walk's stride cut from 0.62 to 0.45 passed it. Measure how far a
  foot reaches in the `step` pose (the packs in `baked.js`) and hold each
  gait's stride to it.
  Done when: `life_check.mjs` fails a copy whose walk stride is 30% off
  the drawn step, and passes the real one.

## Step 5. Friends, work, boxes and shells

- [ ] T033 BUILD The Friends tab, and hearts
  Who your Smiski knows, each with 0 to 5 hearts, and one line about them.
  Done when: the tab shows what the rules hold; the phone check covers it.

- [ ] T034 BUILD Practise and work
  The skate spot, the pier, the field, the bakery (place ids `skate`,
  `pier`, `field`, `market` in `places.json`). Two hours, then it is
  better at it and has one line about what happened.
  Done when: tests cover each place and its timer; the test player uses
  them and the bar still passes.

- [ ] T035 BUILD Shells and the blind box
  Walks, work and feasts give shells. A box comes on the ferry each week,
  and more can be bought with shells. A box holds one thing: an outfit
  piece, a snack, a thing for the house, or a charm. A charm helps once.
  Done when: tests cover each kind of thing and each charm; the bar's line
  about shells passes.

- [ ] T036 BUILD The Closet tab
  The outfits that are built (`OUTFITS` in `design/village/plan.js`) and
  the ones from boxes. Opening a box is a small show.
  Done when: an outfit put on by taps shows on the phone and in the TV
  page's message; the phone check covers the tab.

- [ ] T037 BUILD The Story tab
  The 26 weeks as a path. A week that is done keeps its own lines, day by
  day. A week that is not reached shows its name only.
  Done when: the tab shows a played week's lines; the phone check covers it.

- [x] T038 STORY Week 5, "Wheels" d8532e1
- [x] T039 STORY Week 6, "A quiet line" fecfbc9
- [x] T040 STORY Week 7, "Dirt and seeds" 201c897
- [x] T041 STORY Week 8, "Market day" a1917c4
- [x] T042 STORY Week 9, "The wrong word" 6b3f032
- [x] T043 STORY Week 10, "Next door" c5aee35
- [x] T044 STORY Week 11, "Sorry" 6b43e39
- [x] T045 STORY Week 12, "Lantern night" 3e4d255
- [x] T046 STORY Week 13, "Dry stones" 07d9930

- [ ] T047 PLAY Read months 1 to 3 as a player, and play one week of each on the phone
  Done when: each fault is an item, with a verdict in one line on the
  question "would I come back tomorrow?".

## Step 6. More than one player

- [ ] T048 BUILD A second player
  Each person the login names gets one Smiski and one house. When two came
  today, their Smiskis do something together on the TV.
  Done when: tests cover two players who never see or change each other's
  Smiski; a picture of the two together was looked at.

- [ ] T049 BUILD The shared weekend
  The island votes on the weekend's event: a picnic, a film night, a
  fishing contest. The one with the most votes happens.
  Done when: tests cover a vote, a tie, and a weekend with one player.

- [ ] T050 BUILD Gifts
  Send a snack or a box to another player's Smiski. It is in their news the
  next morning.
  Done when: tests cover a gift sent, a gift found, and a gift to nobody.

- [ ] T051 BUILD A missed day, seen
  One day: it sits at the end of the pier. Three: it hides behind its
  house. Seven: it leaves on the ferry, and it is on the ferry the day you
  come back. The phone says each one in a kind way.
  Done when: a picture of each on the TV page and on the phone was looked at.

- [ ] T052 PLAY Two players for two weeks
  Done when: each fault is an item, with a verdict in one line.

## Step 7. The rest of the story, the feast, the play-back

- [ ] T053 STORY Week 14, "Stairs"
- [ ] T054 STORY Week 15, "The hut"
- [ ] T055 STORY Week 16, "The top"
- [ ] T056 STORY Week 17, "A small box"
- [ ] T057 STORY Week 18, "My turn"
- [ ] T058 STORY Week 19, "The umbrella"
- [ ] T059 STORY Week 20, "The boat race"
- [ ] T060 STORY Week 21, "The light goes out"
- [ ] T061 STORY Week 22, "Who, me?"
- [ ] T062 STORY Week 23, "The speech"
- [ ] T063 STORY Week 24, "The cat"
- [ ] T064 STORY Week 25, "The eve"
- [ ] T065 STORY Week 26, "The feast of lights"

- [ ] T066 BUILD The feasts
  The end of each month is a feast on the island that every TV shows:
  lanterns, everyone in one place. Day 180: your Smiski lights the
  lighthouse, and there are fireworks.
  Done when: a picture of each feast was looked at, and the frame cost
  passes during the fireworks.

- [ ] T067 BUILD Its own way: the tones you used shape it
  The tones you picked most change how it talks. In week 18 it gives Tofu a
  pep talk in your tone. In week 23 its speech is made of lines you said.
  Done when: tests show two players with other habits get other lines, and
  the speech holds only lines that player picked.

- [ ] T068 BUILD The play-back of 180 days
  After the feast the phone and the TV play its story back: the first day,
  each friend, each feast, in about one minute.
  Done when: the play-back runs for the test player's game, and pictures of
  it were looked at.

- [ ] T069 BUILD After day 180
  The island goes on: new boxes, the seasons, free days with no story, and
  room for a second story.
  Done when: the test player plays 60 days past the end with no error and
  no empty day.

- [ ] T070 PLAY Read all 180 days as a player
  Done when: each fault is an item, with a verdict in one line on the
  question "is this one story?".

## The look: how beautiful the island is (the look lane)

Chris, 2026-10-07: "I want it to look very beautiful and smooth." The look
lane changes how the island is drawn: the light, the sea, the sky, the
ground, the trees, the houses, the softness of it all. It does not move
places (`plan.js`) or change how a Smiski walks (`life.js`, `folk.js`): the
tv lane owns those now. Each change keeps the frame cost under the bar.

- [x] L001 PLAY Look at the island as Chris would, and list what keeps it from being beautiful ec53318
  Take pictures at 3840 by 2160 from four sides, crops at the size a couch
  sees, and a short film made of frames (one picture a second for 20
  seconds) of the camera's circle. Put them next to the pictures Chris
  liked (`design/village/ref/`, and the Tomodachi Life island the theme
  matches) and next to `design/village/shots/island-big-four-sides.jpg`.
  Ask of each: what looks flat, cheap, harsh, busy, stiff or empty? What
  would a game artist change first?
  Done when: each thing is an item L002, L003 and on, with a BUILD role, a
  "done when" that a picture can prove, and the most visible first; the
  best three pictures are in `design/village/game/shots/`.

What L001 saw (2026-10-07, pictures in `shots/look-*.jpg`): the island is
bright, tidy and cute from far away, and the 20 second circle turns with no
jump. Up close it looks like a toy on a plastic tray: every face is lit the
same, nothing sits on the ground, and the sea is a flat blue with stains.
The items below go most visible first. Each one changes how a thing is
drawn, not where it stands.

- [x] L002 BUILD A sun that stays put: a sunny side and a shady side on every house, tree and hill (P2) 2c892bf
  Today the light comes from the camera (`ink.js`, `light` is "towards the
  light, as the camera sees it"), so every face the camera sees is lit, and
  the island looks flat from all four sides. Put the sun at a fixed place in
  the world, high and to one side, a little warm, and keep the shady side
  soft and blue-green, never black.
  Done when: in a 3840 by 2160 picture from the front and one from the back,
  the two walls of a house that the camera sees differ in brightness, and
  the shady side moves to the other wall when the camera has gone half way
  round; a crop of the town at couch size is no darker overall than
  `shots/look-couch-crop.jpg`; `bench.sh 200 2` still passes.

- [x] L003 BUILD Things sit on the ground: a soft shadow under each house, tree, lamp and Smiski (P2) 82b6ac2
  The shadows painted under things (`town.js`, "the soft shadow under each
  thing that stands", 0.34 strong) cannot be seen in a 4K picture: houses
  and trees look pasted on the grass. Make them darker, larger on the side
  away from the sun of L002, and give each Smiski a small round shadow that
  walks with it, drawn as a flat soft spot, not a shadow map.
  Done when: in a crop at couch size, every house, tree and walking Smiski
  has a visible soft shadow on the ground beside it; the frame cost from
  `bench.sh 200 2` stays under the bar.

- [x] L004 BUILD The sea looks like water: gentle waves, a glint of sun, deeper blue far out (P2) 973fb7e
  Today the sea is one flat blue with darker blobs that read as stains, the
  bottom third of the screen is empty blue, and the sea and the sky are the
  same blue, met by a blurred band. Keep it soft and cheap: small light
  crests that move, a few sparkles on the side toward the sun, a deeper
  colour away from the shore, and a thin clear line where the sea meets
  the sky.
  Done when: in a picture from the front, the sea shows light crests and no
  dark blobs, the far sea is darker than the near sea, and the horizon is a
  line, not a blur; two frames one second apart show the crests moving.

- [x] L005 BUILD Lamp posts that do not crowd the town (P2) af1af43
  28 black lamp posts stand along every street, and at couch size they read
  as dark sticks all over the town, the darkest thing in the picture. Keep
  where they stand (`plan.js` is not this lane's), but draw them thinner,
  shorter and in a soft dark green or warm brown with a cream lamp, so they
  look like toys and not like poles.
  Done when: in the front picture no lamp post is darker than the house
  doors, and in a couch crop the eye goes to the houses, not the posts.

- [ ] L006 BUILD The promenade and the cliff meet cleanly (P2)
  At the front, where the stone walk by the pier meets the cliff and the
  sand, the edge fades out and the cliff shows through the stone, like a
  smudge (`shots/look-front-4k.jpg`, left of the pier, and the bottom left
  of the couch crop). It looks broken.
  Done when: a crop at 3840 by 2160 of the stone walk's two ends shows a
  clean edge, with no see-through stone and no grey haze over the cliff.

- [ ] L007 BUILD Cliffs with layers, not stripes (P3)
  The cliff sides are one brown with thin hard stripes that shimmer as the
  camera turns. Draw them as two or three soft bands of earth and rock,
  darker toward the sea, with a lip of grass at the top.
  Done when: in a crop of a cliff at couch size, the stripes are gone, two
  or three bands show, and a 20 frame film shows no shimmer on the cliff.

- [ ] L008 BUILD Grass with soft patches of colour (P3)
  All the grass is one flat green. Add large soft patches of lighter and
  darker green, darker near trees and lighter on the high ground, painted
  into the ground picture once, so a frame costs nothing more.
  Done when: in the front picture the grass shows at least three greens,
  with no hard edges between them, and `bench.sh 200 2` is unchanged.

- [ ] L009 BUILD Rocks in the sea in small groups, with a ring of foam (P3)
  The grey rocks round the island stand at even gaps, like pebbles on a
  plate. Put them in a few small groups of different sizes, each with a
  thin ring of white foam where it meets the water. Only how they are drawn
  and grouped changes; the island's shape stays.
  Done when: in pictures from all four sides the rocks form groups, not a
  dotted line, and each group has a foam ring.

- [ ] L010 BUILD Boats float: a shadow and a ripple under each (P3)
  The little boats lie on the sea like stickers, with no shadow and no
  water round them.
  Done when: in a crop at couch size each boat has a darker patch under it
  and a light ring round it, and the ring moves in a film of two frames.

- [ ] FL001 BUILD The sun glints on the sea where Chris can see it (P3)
  L004 gave the sea a sheen and sparkles toward the sun, but from the front
  the reflection of a high sun lands far out, so the sparkles are hard to
  see (`shots/look-sea-front.jpg`). Bring the glint nearer: a path of small
  sparkles on the sea on the sun's side, in the shader of `town.js`.
  Done when: in the front picture at 1920 by 1080 the right half of the
  near sea shows at least 20 small sparkles that the left half does not,
  and two frames one second apart show them change.

- [ ] FL002 BUILD The small posts on the stone walk are not black (P3)
  After L005 the lamps are soft green, and the darkest things left in the
  front of the town are the short black posts along the stone walk by the
  pier, and the rails and swing posts (`pal.post`, '#3d4a44', in
  `town.js`). They read as black dots at couch size
  (`shots/look-lamps-couch.jpg`, bottom).
  Done when: in the front picture no post on the stone walk is darker than
  the house doors, and the swing and rails keep a clear outline.

## For Chris: not the loop's to do

- [?] C001 Put the game on a TV. It needs a yes for each TV, and a push is a deploy.
- [?] C002 How the living room TV gets the island. Its own machine (the P3) serves its pages, and the saved island is on the Mini.
- [?] C003 May Aaron open the island? Today he reaches the living room's remote only.
- [?] C004 Are the names right?
