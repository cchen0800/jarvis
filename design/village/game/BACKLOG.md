# Smiski Island: the list of work

The loop (`gameloop/`) takes the first open item, top to bottom. The plan is
`design/GAME.md`. "Ready" is `gameloop/BAR.md`. How the marks and the lines
work is in `gameloop/PROMPT.md`, under "The list and its marks".

An item's first line is `- [ ] ID ROLE Title`. The runner reads it. The
lines under it say what to build and when it is done.

## First: Chris's ask of 2026-10-10, a life together

Chris, 2026-10-10: "i still need to make sure that the smikis have a life
together and that our users have stories", then, on the list of what is
missing, "build all of these in an over night loop".

What is true today: each friend that Chris adds has a Smiski and a house of
their own, and all 180 days of story play for each of them. But every
player's story is alone. No other player's Smiski is in it, and in the town
the players' Smiskis pass each other and do nothing together. These items
fix that. They come before every other open item.

Two builders share them. The main lane takes the M items (the rules in
`homectl/island.py` and the phone page `web/island.*`). The days lane takes
the W items (what the town draws: `design/village/`). Both build to this
shape, so neither waits for the other:

- In the message the TV page takes (`tv()` in `homectl/island.py`), each
  entry of `smiskis` may hold `with` (a list of the ids of the players'
  Smiskis it is with now; absent or empty when it is alone) and `does` (one
  word for what they do together: `chat`, `sit`, `skate`, `picnic`, `fish`
  or `walk`). The place is `to`, as today.
- The message may hold `weekend`: `{"event": "picnic" | "film" | "fishing",
  "at": "<a node in NODES of plan.js>"}` on the days the weekend's event
  happens, and nothing on other days.

Rules for all of them. A page never shows another player's email: a friend
is named by their Smiski's name and house. No player can read or change
another player's needs, shells, answers or story lines. An island with one
player works as it does today. Every rule of the game stays in
`homectl/island.py`. `HOW.md` says what was built.

- [x] M001 BUILD Two players who both came meet, and each one's news says so 86e1926
  The rules pair the players who came on the same day. Three players make
  one group of three; a player alone meets nobody. Both of a pair get the
  same line in the next morning's news, with the friend's Smiski named
  ("Pip and Burse sat on the pier until the lamps came on."), from a set of
  at least 24 written lines, each with a place id from `places.json` and a
  `does` word. The line sits beside the day's own news and does not replace
  it. While both are awake that day, `tv()` gives each of the two `with`,
  `does` and the same `to`. Each meeting adds to a heart count between the
  two players, 0 to 5, one heart for every third meeting.
  Done when: tests cover a pair (both news lines agree and name the other),
  three players, a player alone, the same seed giving the same pairs, a
  save from before this item, and that `tv()` shows the pair the news
  names; the test player (`tools/island_sim.py`) plays islands of 1, 2 and
  5 players and its bar still passes; no line is longer than the story
  check allows.

- [x] M002 BUILD Gifts: give a friend a thing from your Closet 2b71072
  A `gift` action with `to` (the friend) and `item` (a thing you own). The
  thing leaves your Closet, and comes off if your Smiski wears it. The
  friend finds it in the next morning's news ("A parcel from Pip: Blue
  Umbrella.") and in their Closet. A thing they have already pays them its
  shells back, as a roll does. One gift a day for each player. Each gift
  adds one meeting to the heart count of M001.
  Done when: tests cover a gift sent, a gift found the next morning, a
  thing the friend has, a gift to nobody, to yourself, of a thing you do
  not own, a second gift on one day, and a friend who has not started;
  the phone page can send one (M003 gives it a button; until then a test
  through the door is enough).

- [x] M003 BUILD The Friends tab: the other players, hearts, and a Gift button b57be67
  A fourth tab on the phone page, Friends: the other players, each with its
  name, its house, its step ("Says hi"), the hearts between you (0 to 5),
  and when it last came ("Today", "2 days ago"). A Gift button on a friend
  opens a row of the things you own; a tap on one sends it (M002), and the
  button reads "Sent" for the rest of the day. `GET /island/friends` gives
  the list from the rules (`island.friends`).
  Done when: tests cover the list (the others and not yourself, hearts,
  days since it came, what it wears, alone, before a Smiski), the route and
  a guest refused, and that the page has the tab and sends a gift; a
  picture of the tab was looked at and is in `design/village/game/shots/`.
  Split 2026-10-10 01:06: the rest is M003b.

- [x] M003b BUILD The Friends tab: drawn figures, what it does now, the named ones 37afb09
  Each friend's Smiski drawn with what it wears (as the Today figure is
  drawn) and what it does now. Under the players, the named ones your
  Smiski knows, each with its hearts and one line about them (the old
  T033). The words on the page are one word or a short name, as on the
  other tabs.
  Done when: the tab shows what the rules hold and nothing else; the phone
  check (`tools/island_rpa.mjs`) opens the tab with two players, reads a
  friend, and sends a gift; nothing on the page cuts its words at 320 px;
  a picture of the tab was looked at and is in `design/village/game/shots/`.

- [x] M004 BUILD The shared weekend: the island votes 6b21096
  On Friday and Saturday each player picks one of three for Sunday: a
  picnic, a film night, a fishing contest. The pick can change until the
  day ends. The one with the most votes happens. A tie goes to the seed's
  pick. With one player, their pick happens; with no vote, the seed picks.
  On Sunday every player's news says what happened and names who came,
  and `tv()` holds `weekend`. Today shows the vote on Friday and Saturday
  as three plain buttons.
  Done when: tests cover a vote, a changed vote, a tie, one player, no
  vote, and Sunday's news for two players; the phone check casts a vote.
  Split 2026-10-10 02:50: the phone check's vote is M004b.

- [x] M004b BUILD The phone check casts a vote 8cf30b5
  `tools/island_rpa.mjs` brings a player to the island's Friday (the
  island's day is the first player's by id when there is no owner, so the
  check's players must be on day 5 to 7 together), taps Picnic, sees it
  filled and `vote.mine` set, and reads Sunday's line on the news.
  Done when: the check has the steps and `--gate` passes with them.

- [x] M005 PLAY Two players for two weeks, and five players for one (see the journal, 2026-10-10 04:05)
  Play two phones against one island for 14 days (the pretend room, days
  moved on by the clock the tests use), then five players for 7 days. Send
  gifts, vote, read each morning's news on both phones, and look at the
  town with both Smiskis in it. Ask of each day: did the other player
  matter today? Would I open it tomorrow to see what my friend did?
  Done when: each fault is an item with what you saw and a "Done when";
  the best three pictures are in `design/village/game/shots/`; the journal
  has a verdict in one line.

- [x] F028 STORY P2 A meeting line says what a hiding Smiski cannot do yet d39fbc1
  Day 2, both Smiskis still in their boxes and too shy to peek: "Ada and
  Ben rode the skate spot until the stars came." Day 3: "smelled every
  bread at the market." Day 9, step Hides: "Ben, Dee and Eli took turns on
  the slide. Twice." The story says they cannot leave the doorstep, and
  the meeting says they skated. Seen in M005 (2026-10-10). Done when: each
  line in `MEETINGS` has the lowest step it fits, the night picks only
  lines at or under the lower step of the two (weeks 1 and 2 stay at the
  boxes, the doorsteps and the beach: a squeak through cardboard, two
  boxes side by side), and a test fails when a week 1 pair gets a line
  from the skate spot.

- [x] F029 BUILD P2 A pair reads the same meeting line twice in a week fb3295e
  Ada and Ben: "waved at the ferry from the quay" on day 6 and again on
  day 7; "sat on the stairs and watched the sea" on days 4 and 13; "talked
  in the square until it got dark" on days 11 and 14. In the five player
  week Ada read "took turns on the slide. Twice." on days 3 and 4. Seen in
  M005. Done when: a pair never reads a line it read in the last seven
  days while another fits (the seed skips them), and a test fails without it.

- [x] F030 BUILD P2 Sunday's line grows with every player who voted 36a3741
  With five players: "The island had a picnic by the windmill. Ada, Ben,
  Cho, Dee and Eli came." With 28 players and long names it is a
  paragraph, past `NEWS_MAX`. Seen in M005. Done when: the line names at
  most three (you first, if you came) and says "and 25 more came", stays
  under `NEWS_MAX` with 28 players of 12 letters, and a test fails without it.

- [x] F031 BUILD P2 Known lists the whole cast on day 9 f318e74
  The Friends tab's Known list on day 9 names all 13: Old Yuzu "in the hut
  on the mountain", Luna "at the tower in the evening", Mayor Dorbo, both
  guards, each with no hearts, before the story has shown one of them.
  It gives the island away and reads like a database. Seen in M005. Done
  when: Known lists only the ones your Smiski has met (a day's `with` so
  far, or hearts above 0), in the order it met them, Tofu from week 17 as
  now, and a test fails when day 9 lists Old Yuzu.

- [x] F032 BUILD P3 The meeting line reads as a second sentence of the news 5fdf5c5
  On the phone the meeting line sits straight under the news in the same
  type, so "The doormat walked off in the night. It is on the slide at the
  playground. Ben, Dee and Eli took turns on the slide. Twice." reads as
  one story (`shots/m005-phone-parcels.jpg`). Done when: the meeting line
  stands apart (a gap, or the parcels' quieter style), seen in a picture.

- [x] F033 BUILD P3 Every friend's card says the same two things 9286d4e
  Four friends, four cards, each "Hides · ♥♥♡♡♡" and "Waking · Yesterday"
  over the same bare figure (`shots/m005-phone-friends.jpg`). Nothing says
  what the friend did yesterday, and the figure of one that got four
  parcels wears none of them. Done when: a card carries one line from the
  friend's last day (its moment's outcome, from `island.py`), or the
  figure wears what it last got, and the phone check reads it.

- [ ] F027 BUILD P3 A friend back from hiding never reads of the parcel
  Only the morning's news draws `card.gifts`. A friend whose Smiski wakes
  on `coax` (hidden after three days away) finds the gift in the Closet
  with no word about who sent it. Found by the review of 2026-10-10 03:30,
  from M002's own note. Done when: the parcel line shows on the `coax`
  card too (or the day after, on the first news), a test fails without it,
  and the phone page draws it.

- [x] W001 BUILD More homes: the far village opens 040ac3c
  The island has 22 homes, so the 23rd friend has none. Open the six
  closed houses of the far village (`FAR_HOUSES` in
  `design/village/plan.js`) as homes 23 to 28. Houses 1 to 22 keep their
  numbers, so a saved island is unchanged. The rules read the count of
  homes from one list that a test holds equal to `plan.js`. A Smiski
  whose home is on the far island walks there and back by the ways that
  exist. The first visit on the phone still picks a house in one tap.
  (Split 2026-10-10: the other islands' homes are W001b.)
  Done when: `map_check.mjs` and `life_check.mjs` pass with a player's
  Smiski living in each new home; a test starts 28 players and each gets
  a different home; a picture of a new home with its Smiski at the door
  was looked at.

- [x] FD005 BUILD P2 The close camera's last way up never ends in a tall building d74945b
  Seen 2026-10-10 in `life_check.mjs` while W001b added houses to the
  city. When no side round a Smiski is clear (`closeAt` in `close.js`
  tries 25 turns at 5 tilts), the camera takes "the last way": straight
  above at tilt 80, 14 away. In the city that point can be inside the
  tall tower (a Smiski in the plaza) or the 18 floor glass building (one
  on the city's beach), and the check says "the camera is in a house".
  The town has nothing that tall, so the last way was always safe there.
  A new house that takes the last clear side turns this on, which is why
  W001b could not add a row along the sea walk or at the left end of it.
  Done when: the last way checks `inside` too and goes higher, or to the
  nearest clear turn at tilt 80, so no pose `closeAt` returns is inside a
  block; a test in `life_check.mjs` or a unit test puts a Smiski at the
  tall tower's foot and at the city's beach with every side blocked and
  sees the camera outside every block; then W001b goes on.

- [!] W001b BUILD More homes: the other islands, to 40 homes (2026-10-10 03:40: set aside again, each try moved `life_check` to a new fault: seven city houses gave "finding 47 from 60 degrees, the camera is in a house at 5.3 s" and "player 11 told pier from home 3"; three houses behind the back street gave "player 23 is in the sea at 27.78, -16.55"; the patch of the three house try, which passed `map_check` and the unit tests for 31 players, is in the gate's saved patches; the steps are in JOURNAL-days.md. 2026-10-10 03:00: open again, FD005 is fixed in d74945b; before that it was blocked twice by FD005: each try at a row of city houses took the close camera's last clear side and it rose into a tall building; the patch of the try that passed `map_check` with 7 city homes is in the gate's saved patches and in JOURNAL-days.md)
  Add homes on Palm Key and the city, to at least 40 homes in all, after
  house 28. A home that no way reaches is not offered. Each new house
  stands on flat ground on its own island (`map_check.mjs` measures a
  house with `far` on the far island; a house on another island needs
  its own measure), with a way to a lane. The town's own 50 keep to the
  town's houses (`TOWN_HOUSES` in `plan.js`).
  Done when: `map_check.mjs` and `life_check.mjs` pass with a player's
  Smiski living in each new home; `tests/test_island_homes.py` starts 40
  players and each gets a different home; a picture of a new home with
  its Smiski at the door was looked at.

- [x] W002 BUILD Two players' Smiskis do something together in the town (2026-10-10: chat, walk and sit are built; the poses for skate, picnic and fish, and the close camera that holds both, are W002b) e7a4e49
  When the message gives two or three Smiskis `with` each other, they walk
  to `to`, stand or sit facing each other, and act out `does`: `chat` and
  `walk` (talk, wave, a pat, side by side), `sit` (on a bench or the
  ground, side by side), `skate` (both ride; one with no ride from the
  Closet runs beside), `picnic` and `fish` (the poses the town has). They
  keep what they wear. Their names show as today. When one is yours, the
  close camera holds both in the picture. When `with` ends, each goes back
  to its own day. Build to the shape above; until M001 joins this lane,
  feed the town a made-up message (the page takes `?island=`).
  Done when: `life_check.mjs` has a case with two and with three together
  and nobody stands in a wall or in each other; one frame still costs 8 ms
  at most; a sheet of pictures (each `does`, two and three Smiskis) was
  looked at and is in `design/village/game/shots/`.

- [x] W002b BUILD Together in the town: skate, picnic, fish, and the chat keeps off the court (2026-10-10: the poses and the court are built; the close camera that holds the whole group is W002c) 4937946
  The rest of W002. `skate`: both ride round the point (one with no ride
  from the Closet runs beside). `picnic` and `fish`: the poses the town
  has, side by side. A chat's ring keeps off the skate court when the
  point is beside it (k7).
  Done when: `life_check.mjs` has a case for each of the three, nobody in
  a wall or in each other; a frame still costs 8 ms at most; pictures of
  each, two and three Smiskis, were looked at and are in
  `design/village/game/shots/`.

- [x] W002c BUILD The close camera holds the whole group 9bec943 (the built page: ce874d5)
  When one of the group is yours and a Find or the day's moment brings
  the close camera, it holds the whole group in the picture (today it
  frames your Smiski alone, and a friend is in the picture only by luck:
  `shots/w002b-close-2.jpg` has both, `shots/w002-chat-2.jpg` has Burse
  half behind Pip). `found` in `game.js` carries one body; a group needs
  a middle and a wider `far` in `close.js`.
  Done when: `life_check.mjs` runs a close flight at a pair who chat and
  a trio who picnic and fails when one of the group is outside the
  camera's view or behind another; one close camera picture with the
  whole group in it was looked at and is in `design/village/game/shots/`.

- [x] FD006 BUILD P2 Names of Smiskis side by side do not cover each other 97a4ab7
  Three who picnic side by side 0.6 apart (`shots/w002b-picnic-3.jpg`)
  and two who fish (`shots/w002b-fish-2.jpg`) get name tags that lie over
  one another: "Burse" is hidden under "Pip" and "Mochi Jr". The tags are
  placed in `game.js` (the names over the heads).
  Done when: a check in `life_check.mjs` or the camera check places the
  names for three Smiskis 0.6 apart at the close camera's size and fails
  when two tags overlap by more than a quarter; the picnic picture was
  taken again and looked at.

- [x] W003 BUILD The feast: everyone in one place, the players' Smiskis too db78a79
  On a feast day the town walks to the feast's node (`feast.at` in the
  message) and stays there, standing and sitting round it, while the
  lanterns hang. Every player's Smiski that is awake is among them, near
  the middle, with its name. Night still sends most to bed. (This is the
  old T066b.)
  Done when: `life_check.mjs` counts at least 35 of 50 within reach of
  the feast's node on a feast day, and every awake player's Smiski there;
  the frame cost passes; a picture of a feast with three players' Smiskis
  was looked at.

- [x] W004 BUILD The weekend's event in the town 9316592
  When the message holds `weekend`, the town shows it at `at`: a picnic
  (cloths and baskets on the grass, Smiskis sitting round them), a film
  night (a white sheet between two posts, rows of Smiskis sitting, after
  dark), a fishing contest (a row on the pier with rods). Every player's
  Smiski that is awake is there. Build to the shape above; until M004
  joins this lane, feed the town a made-up message.
  Built: the gathering, the poses and the facing by event (HOW.md, "The
  weekend's event in the town"). The things are W004b.
- [ ] W004b BUILD The weekend's things on the ground
  The picnic's cloths and baskets on the grass round the windmill, the film
  night's white sheet between two posts up the open way from the square,
  and a rod in each fisher's hands on the pier. Drawn only while the event
  is on, nothing when it is not. Done when: a picture of each of the three
  shows its things, and `bench.sh 200 2` stays under its bar. P2.
  Done when: `life_check.mjs` has a case for each event; the frame cost
  passes; a picture of each event was looked at.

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

- [x] FS001 BUILD P2 The cat's name is TJ on every screen 4e9d333
  Chris named the island's cat TJ on 2026-10-07, after his own cat (it was
  Neko). The story's words say TJ from week 1. `cast.json` still says
  `"name": "Neko"`, because `tests/test_island_story.py` writes Neko in its
  own lines and checks them against the real cast. `things.json` holds
  `"TJ": 1` until this lands, so the story check takes the name. TJ is "he".
  The other new names are in `cast.json` already, with the same ids: Nav Nav
  (`pico`), McGov (`poco`), Sir Gorran (`lin`), Sir Tibb (`ko`), Mayor Dorbo
  (`dango`).
  Done when: `cast.json` says `"name": "TJ"` for `neko` (the id stays
  `neko`); `"TJ"` is out of `things.json`; the test's own lines say TJ; a
  page, a check or a comment that writes an old name by hand (Neko, Pico,
  Poco, Sir Lin, Sir Ko, Dango) says the new one; the story check and the
  island's tests pass.

- [x] FS002 PLAN Chris's note: TJ is a small cat up close and a giant cat far out at sea 500c7d3
  Chris, 2026-10-07, in his own words: "island cat is gonna be TJ like my
  actual cat (i want him to be a big cat in the distance and also like a
  turtle spirit kinda in avatar". Asked how TJ shows up in the story, he
  chose: the everyday small cat stays, and on big nights a giant TJ shows
  far off, old and calm. Your Smiski slowly works out they are the same cat.

  What the story says (the story hand writes the words; the days are in
  `design/village/game/JOURNAL-story.md`):
  - Far out at sea, past the lighthouse, lies a hill shaped like a sleeping
    cat, with a shell like a turtle's on its back and trees on the shell.
    The town calls it the far hill and does not look at it much.
  - The morning news hints at it in months 1 to 4: it slept, it purred in
    the fog, it rolled over.
  - From week 19 your Smiski sees it clearly, from Luna's tower. It opens
    one eye and blinks slowly, which is cat for hello.
  - In week 24 the small TJ is gone for a day, and the far hill is gone from
    the sea too. Both are back the next morning.
  - On day 180 the lighthouse's light finds it. It lifts its head and blinks
    at the whole island.

  How TJ looks (Chris sent photos of his cat at 23:27; they are in
  `design/village/story/tj/`, and the marks are in FS003): the giant TJ has
  the same marks as the small one. A white hill with a black cap on its
  head, one black patch on its back that the shell grows from, and a bushy
  black tail that lies in the water. Look at the photos before you draw.

  For the TV: one very big cat, lying down, far enough out that it never
  covers the town, drawn with few shapes so it costs almost nothing (rule
  12). It is still on most days. On a day the story names it does one small
  slow thing: an ear turns, one eye opens, the tail moves. On the days of
  week 24 it is not there.
  Done when: the note is turned into changes in HOW.md and into items (what
  the rules' message says about the far hill each day, how it is drawn, a
  picture that was looked at from the couch), and the journal says what
  changed.

- [x] FS002b BUILD The rules say what the far hill does each day e4eba12
  The far hill is the giant TJ out at sea (HOW.md, "Changed by Chris",
  2026-10-07, TJ in two sizes). Add `hill` to the days of `plan.json` that
  HOW.md lists under `plan.json` (110, 131, 133, 144, 147, 162 to 166, 173,
  180). `island_story.py` checks it: one of `gone`, `ear`, `eye`, `tail`,
  `head`; `head` on day 180 only; `gone` in week 24 only. `island.tv()`
  adds `hill: {day, here, does}` from the owner's story day.
  Done when: a test shows `tv()` gives `does: "eye"` on day 131, `here:
  false` on day 164, `here: true, does: null` on day 167 and on a day with
  no `hill`, and `{"day": 0, ...}` with no players; the story check fails on
  a `hill: "wave"`, a `head` on day 100 and a `gone` on day 50; the story
  check and the island's tests pass; HOW.md loses its two "(planned,
  FS002b)" marks.

- [x] FS003 BUILD P2 The small TJ looks like Chris's cat 19a4c3e
  The cat in the square is drawn ginger today (`makeNeko` in
  `design/screensavers/78-smiski-town.html`). Chris sent four photos of
  his real cat TJ on 2026-10-07 and said "make him look like this". The
  photos are in `design/village/story/tj/`: `face.jpg`, `loaf-on-doormat.jpg`,
  `side.jpg` and `sitting.jpg`. Look at them before you draw. His marks:
  - **White and very fluffy** all over: a round, wide body, a thick ruff on
    the chest, white legs and paws.
  - **A black cap** on top of the head, from between the ears down the
    back of the head, like a hat pulled low. A small white mark splits the
    cap at the front, above the eyes.
  - **One big black patch** across the middle of his back, behind the
    shoulders. It shows on both sides.
  - **A black tail**, very bushy, as thick as a fox's.
  - **Yellow-green eyes** with big dark middles, a pink nose, pink inside
    the ears.
  - **A calm, flat stare.** He looks at you and does not care.
  He likes high places (the top of a shelf, a cat tree) and loafs on a
  doormat with his paws tucked under. A loaf pose fits him better than a
  sit. Keep it to few shapes (rule 12): a white body, a black cap, a black
  patch and a black tail are four shapes in two colours.
  Done when: the cat in the square is white with the black cap, the back
  patch and the black tail; a picture from the couch was looked at next to
  `face.jpg` and `loaf-on-doormat.jpg`; the frame time did not grow.

- [x] FS002c BUILD The far hill lies in the sea on the TV e03bb93
  Draw the giant TJ in theme 78 (a new part, or in `town.js` beside the
  islets): a white cat lying down, head on its paws, a black cap, a turtle's
  shell on its back with three or four small trees, a black patch round the
  shell's foot, and a bushy black tail in the water. Look at the photos in
  `design/village/story/tj/` first, and use FS003's marks. It sits on the
  line from the island through the lighthouse (`LIGHT` in `plan.js`), far
  past `ISLETS`, and is NOT in `extent()`, so the camera's fit and a
  Smiski's size do not change. The frame shows little sea behind the far
  shore, so it may show only on part of the circle: that is fine, but find
  where it shows and look at it there. The haze may soften it; its outline
  must still read as a cat. Few shapes (rule 12): one or two meshes built
  once, no work on a frame while it is still. It reads `msg.island.hill`:
  gone when `here` is false, here and still with no `island` key. Both the
  screensaver and the island app draw it.
  Done when: pictures at 3840 by 2160 from the side where it shows, and a
  couch crop, were looked at and one is in `game/shots/far-hill.jpg`; it
  never covers a house or a Smiski; a test shows it is hidden when `here`
  is false; `map_check`, `life_check 600` and `bench.sh 200 2` pass and the
  draw time grew by under 0.3 ms.
  Split 2026-10-08: this part is the drawing, its place, and hiding it when
  gone (a test, a 1920 by 1080 picture and a couch crop). FS002c2 holds the
  rest.

- [x] FS002c2 BUILD P2 The far hill stands clear of the lighthouse, measured f2a4e30
  FS002c put the giant TJ at `HILL` in plan.js, on the line through the
  lighthouse, so from the far side (turn 270) the lighthouse stands right in
  front of his shell and hides half of it (`game/shots/far-hill.jpg`). Move
  `HILL.z` a little to one side, or turn him, so the head and the shell show
  beside the lighthouse. Find the turns where he shows (he hides while the
  camera's x is 0 or more) and check he never covers a house or a Smiski.
  Done when: pictures at 3840 by 2160 from two turns where he shows, and a
  couch crop, were looked at, one replaces `game/shots/far-hill.jpg`, and
  `bench.sh 200 2` before and after shows the draw time grew under 0.3 ms.
  2026-10-08 02:10: f2a4e30 moved him to z -3.5, so the shell and trees lie
  clear left of the lighthouse and his ear and face peek out right of it.
  Bench at 3840: 4.4 ms before, 4.3 and 4.7 ms after (noise, the laptop is
  shared). Left: the 3840 by 2160 pictures. `night/shot.sh` hangs on theme
  78 because it does not run the page's frames; use the frame trick in
  `design/screensavers/shot.sh` with a 3840 window.

- [x] FS002d BUILD The far hill moves on its day 0d9cb94
  On a day whose `hill.does` is `ear`, `eye`, `tail` or `head`, the far
  hill does that one slow thing for 4 to 6 seconds about every two minutes:
  an ear turns, one eye opens and closes slowly (cat for hello), the tail
  sweeps once through the water, or the head lifts and lowers. Only while
  theme 78 is on screen, and nothing on a day with `does: null`.
  Done when: a test drives the page with each `does` and sees the part move
  and come back to rest; a page with `does: null` changes nothing for a
  whole minute; a picture of each move, mid-move, was looked at; the frame
  time on a move day stays within the bar.
  Split 2026-10-08 03:05: this part is the rule of time (`hillMove` and
  `HILL_MOVE` in plan.js), the four parts that can move (folk.js `makeHill`
  and `poseHill`), and `does` from the message to the page, with
  `tests/test_far_hill_moves.py`. FS002d2 holds the look of each move.

- [x] FS002d2 BUILD P2 Each move of the far hill reads from the couch 8384dca
  At turn 315 the head lift and the tail sweep are plain (the tail lifts out
  of the water to the left of the shell). The ear and the eye showed no
  change at first. The cause: the camera looks along his length, so an ear
  that turns about z turns toward the lens, and the moving eye was the one on
  the far side of his face. Check each move from 225, 270 and 315. Pictures: `var/tmp/shot/big.sh 315 out.png 8 '&hill=tail'` style
  (copy of `design/screensavers/shot.sh` at 3840 by 2160 with `&turn=` and
  `&hill=`); `?hill=` puts the move at its middle in a still picture.
  Done when: a picture of each move, mid-move, next to one at rest, was looked
  at and the move is plain in a couch crop; `bench.sh 200 2` on a move day
  (`?hill=head`) stays within 0.3 ms of a still day.

- [x] FS002e STORY The far hill purrs in the fog, once, in months 2 or 3 6f139fd
  Chris's note and the bible say the morning news hints at the far hill in
  months 1 to 4: it slept (day 7), it purred in the fog, it rolled over
  (day 110). The purr is not written. Change one morning `news` line in
  weeks 5 to 12 that sets up nothing, to say fog came in and something out
  at sea purred. The plan of the day does not change.
  Done when: one news line in weeks 5 to 12 names a purr out at sea in the
  fog; `tools/island_story_check.py` passes; the story lane's journal says
  which day.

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

- [x] T031 BUILD Steer your Smiski on the TV c08e4ab
  A stick and one button on the controller. Your Smiski (T021) walks where
  you push, through T073's door as `steer`. It stays on ground a Smiski can
  stand on, by the same test `map_check.mjs` uses. The camera follows. The
  button does what fits the place: say hi, sit, kick the ball, pat the cat.
  The town's 50 keep walking about. `frame_check.mjs` (T076) sends steers
  through its run too, and still passes.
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

- [x] T031b BUILD The stick on the phone ea7ee5d
  A stick on the island face that sends `{"type": "island", "steer": {x, y}}`
  at most once each `ISLAND_GAP`, and `let_go` when the thumb lifts. It must
  not break the drag, the pinch or the map's taps (`web/remote.js`).
  Done when: `tools/remote_rpa.mjs --only games` pushes the stick four ways
  at 390, 375 and 320 wide and sees the right `steer` presses; a picture at
  375 was looked at.

- [x] T031c BUILD The button does what fits the place d5d83f8
  One button beside the stick. Add `press` to the door's closed list
  (`validate_island` in `homectl/tvos.py`) with its slot. On the TV, your
  Smiski says hi to the nearest one, sits on a free seat, kicks the ball,
  or pats the cat, whichever is nearest and fits.
  The living room has a second copy of the door (`validateIsland` and
  `IslandDoor` in `livingroom/server.mjs`, HOW.md "Which TV"): add `press`
  there too, with a case in `livingroom/test/island.test.mjs`.
  Done when: a test puts it by a seat, the ball and Neko, and the press
  does the right thing at each; pictures were looked at.
  Split 2026-10-07: T031c is the door's part only: `press` in both doors,
  with its slot, and the page counts it (`MOVES` in `game.js`). Done when:
  each door takes `{"type": "island", "press": true}` and refuses any other
  value, and the page's message carries `press: {n, who}`.
  T031c2 is the TV's part and T031c3 the phone's button.

- [x] T031c2 BUILD The press does what fits the place, on the TV c654468
  Split from T031c. `{"press": {"n", "who"}}` in the page (`game.js`
  `MOVES` already counts it) makes your Smiski say hi to the nearest one,
  sit on a free seat, kick the ball, or pat Neko, whichever is nearest and
  fits. The town's work goes in `life.js`, beside `steer`.
  Done when: a node test puts it by a seat, the ball and Neko, and the
  press does the right thing at each; pictures were looked at.
  Split 2026-10-08: the town has no ball, so this item is the hi, the seat
  and TJ (`tests.test_island_press_tv`). The ball is T031c2b.

- [x] T031c2b BUILD A ball in the park that the press kicks d3b92e2
  The town has no ball yet (`grep -i ball design/village/*.js` finds
  none). Put one small ball on the park's grass, drawn in `folk.js` or
  `theme.html`, that rolls and slows when kicked. Add `ball` to the
  press's choices in `life.js` (`PRESS`, `pressFor`), nearest wins.
  Done when: `tests.test_island_press_tv` gains a case by the ball and the
  ball rolls; a picture was looked at. P3.

- [x] F008 BUILD The ball can stop out of sight and never goes home 3141c77
  A kick toward the camera from the ball's start stops it at about
  [-2.4, 8.7], behind a lamp and a bush from the TV's usual view (the
  rolling picture `shots/press-kick.jpg` shows it; the stopped one does
  not). It stays wherever it stops, for good. P3.
  Done when: a ball that has lain still a few minutes rolls slowly back to
  `BALL.at`, or it never stops where a lamp or bush hides it; a test and a
  picture show it.

- [x] F007 BUILD A pat on TJ looks like a wave 46a5bff
  `shots/press-pat.jpg`: your Smiski stands by TJ and lifts one arm in
  the air, the same as its hi. A pat should bend down over him. P3.
  Done when: the pat has its own pose low over TJ, and a picture shows it.

- [x] T031c3 BUILD The button beside the stick on the phone 84911cb
  Split from T031c. One button beside `#island-stick` in `web/remote.html`
  that sends `{"type": "island", "press": true}` through the remote's
  `send`, once a tap. Its word is one short verb ("Hi" or "Do").
  Done when: `tools/remote_rpa.mjs --only games` taps it at 390, 375 and
  320 wide and sees one `press` a tap; a picture at 375 was looked at.

- [x] T031d BUILD The camera follows the steered one 2f088db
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

- [x] T074b BUILD A fly takes 0.8 to 2 seconds and starts and ends slow 6d2ce06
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

- [x] T076 BUILD The frame rate holds while you steer and look 9ded4d9
  `bench.sh` on the app page, with 50 walking, your Smiski steered and the
  camera moving.
  Done when: frame work is 8 ms at most, and 95% of frames are 20 ms apart
  or less on this laptop in a hidden Chrome; the numbers are in the journal.

- [x] T077 BUILD A touch reaches the TV fast, and a check keeps it so fbbb19f
  A tool that taps the controller with Playwright in the pretend room and
  times each tap to the TV page's answer (the page notes the time it took a
  message).
  Done when: half the taps answer under 60 ms and 95% under 120 ms on this
  laptop; the tool exits 1 above that; the numbers are in the journal.

- [x] T078 PLAY Is it beautiful and smooth? (faults F009 to F012)
  Look at it as Chris would: open the island from the remote, drag, pinch,
  fly to three places, steer your Smiski round the square. Pictures at
  3840 by 2160 and a crop at couch size, and a short film made of frames
  of each move.
  Done when: each fault is an item, and the journal has a verdict in one
  line on the question "is it beautiful and smooth?".

- [x] F009 BUILD P2 The sun shows on the ground in every close view 6ad70af
  Seen in T078 (`shots/tv-sun-on-ground.jpg`): after a fly to c4, j3 or x2,
  and while the camera follows your Smiski, a pale half sun with a flat
  bottom sits on the playground, on the shore or on a house. It looks like
  a sticker. From the circle it is right, in the sky.
  Done when: pictures after a fly to c4, j3 and x2 and while steering show
  no sun on the ground or a house, and the sun is still in the sky from
  the circle and in the drag.

- [x] F010 BUILD P2 A pinch goes through the ground 8f3a2cc
  Seen in T078 (`shots/tv-pinch-hole.jpg`): a pinch of 20 looks (zoom 1 to
  2.2) from the circle brings the camera down into the town. The bottom of
  the picture is a white hole, the stone steps show through, and the sun
  sits in front of the houses.
  Done when: a check pinches to the most the phone sends from the circle
  and from three turns, and no frame has the camera under the ground or
  inside a house; a picture at the deepest pinch was looked at.

- [x] F011 BUILD P2 The follow looks straight down, and a roof hides your Smiski bb874d8
  Seen in T078 (`shots/tv-follow-roof.jpg`): steered round in a circle by
  the bridge for 4 s, the camera looks straight down from very close. Your
  Smiski is a green blob half under a mushroom roof, and you see no
  houses, no sky and no sense of where it is.
  Done when: while steered the camera looks down at most about 60 degrees,
  from far enough that a house beside it shows, and a picture by the
  mushroom houses shows your Smiski whole.

- [x] F012 BUILD P2 The frame check's stick test passes by luck e7eb9fa
  Seen in T078: `frame_check.mjs` failed once with "the stick did not walk
  your Smiski (0.42)" and passed on the next run with 0.55, against a bar
  of 0.5. The stick turns in a circle, so the Smiski ends near where it
  began. Do not lower the bar.
  Done when: the check measures the whole path walked (or steers one way
  for part of the time), so five runs in a row pass with room to spare.

- [x] D001 BUILD The sky turns from day to night every 20 minutes daf8a49
  One clock for the cycle: a pure function of the time, in a small file
  that the TV page and a node test both import. By day the sun crosses the
  sky; by night the moon does, and stars come out. The light, the sky and
  the sea go warm at sunset and sunrise and deep blue at night, never
  black: the houses, the paths and the Smiskis still read from the couch.
  `build_theme.py` writes the game with the cycle and theme 78 without it.
  A test or a picture can set the hour (a query on the page, or a message).
  Done when: a node test proves the four parts last 10, 1.5, 7 and 1.5
  minutes and join with no jump; pictures at noon, sunset, midnight and
  sunrise were looked at; the screensaver build stays in day; the frame
  cost (T076's `bench.sh`) passes at night.

- [x] D002 BUILD The town at night: most Smiskis go home, a few night owls stay out 6fe4fd5
  Split on 2026-10-08: this part is the Smiskis, D002b the lights.
  At sunset most Smiskis walk home. A few night owls stay out by the
  fountain and on the benches. At sunrise they come out. Your Smiski can
  still be steered at night. A named one stays at its place.
  Done when: `life_check.mjs` holds a whole cycle (most of the town indoors
  at midnight, out again by mid-morning, nobody stuck, no pop and no
  slide).

- [x] D002b BUILD The town at night: lamps, lit windows, the lighthouse beam dbb7832
  At sunset the lamp posts and the windows light, and the lighthouse turns
  its beam. The night tint darkens everything under it, so the glows must
  be drawn after it (see the D001 journal block). The day's scene (T025)
  still plays at night, under the lamps.
  Done when: pictures of the square at night and at sunrise were looked
  at; the frame cost passes with every light on.

- [x] F014 BUILD P1 At night the stick does not walk your Smiski, so the frame check fails 7 minutes in 20 e26d6a5
  Seen in D002b: `frame_check.mjs` opens the app page with no `?cycle=`, so
  it plays at the real hour. At 06:38 (minute 18, night) it failed: "the
  stick did not walk your Smiski (0.13, bar 4)". The same check held at
  `?cycle=15` fails on the page from before D002b too, and passes by day
  (10.8). HOW.md says a player's Smiski stays up at night (`who.order`),
  so a steer should still walk it.
  Done when: steered at `?cycle=15` your Smiski walks as far as by day
  (a test proves it), and `frame_check.mjs` passes at any hour.

- [!] F013 BUILD P3 A steer that starts at your Smiski's own door is seen only part of the time (no turn of the camera fixes it: in that lane the clear sides move faster than a calm camera can turn, see F015)
  Seen in F011: with Pip at the door of house 7 (8.2, 1.6, -12.2) and
  steered round, no pose of 60 degrees or less sees Pip clear at a distance
  of 14, 10 or 7. The follow now holds 60 and sees Pip in 37% of the close
  frames (it was 55% at 80 degrees, straight down).
  Done when: steered round from its own door for 8 s, the line to the
  Smiski is clear in at least 90% of the close frames, and the tilt stays
  at most 63.

- [x] F015 BUILD P3 The TV's camera knows which houses stand between it and your Smiski 9d8a3d2
  First part of the fade below: `close.js` names the houses on the line.
  Done when: steered round from house 7's door for 8 s, the line with the
  named houses left out is clear in at least 90% of the close frames, and
  nothing is named at c5 (a test proves it).

- [x] F015b BUILD P3 A roof between the TV's camera and your Smiski fades, so a Smiski in a lane between houses stays in sight 65a6475
  Seen in F013: at house 7's door three houses stand within 2 units of
  Pip. At 60 degrees the clear sides are 15 to 60 degrees wide and swing
  round as Pip walks. Turning to the nearest clear side at 40 degrees a
  second sees Pip 44% of the time, 120 a second 88%, 160 a second 91%: a
  whip pan. The distance does not matter (4 to 14 gave the same sides),
  and the round block is close to the true roof (the gable's eave reaches
  1.02 of the house's width out). A house that fades while it is in the
  way is how other games solve it.
  Done when: steered round from house 7's door for 8 s, every house that
  crosses the line to Pip fades within 0.3 s and comes back once it is
  clear (a test reads the fade from the town); the camera's turn speed and
  tilt stay as they are; a picture shows Pip through a faded roof; and
  `bench.sh 200 2` adds less than 0.2 ms.

## Step 2, the rest: waits for T078

- [x] T018 BUILD Today feels alive 6f82505
  Your Smiski breathes. A pat makes a heart. A snack is eaten. A card
  slides in. It moves less for a person who asked for less motion.
  (Split: blinks and the page's states are T018b.)
  Done when: each of those has a picture or a test, and the phone check
  still passes.

- [x] T018b BUILD Your Smiski blinks, and the phone page says when it loads, has nothing, fails or is offline fac98a0
  The blink needs figure.js to draw the eyes shut now and then without a
  new picture each time (look at `show` in design/village/figure.js). The
  states: a first load that takes time, a view with nothing to show, an
  error from the server, and no network (`navigator.onLine`, the
  `offline` and `online` events).
  Done when: each of those has a picture or a test, and the phone check
  still passes.

- [x] T019 PLAY Play days 1 to 28 on the phone, as three people d3649cb
  Done when: each fault is an item in this list, and the journal has a
  verdict in one line on the question "is a day fun?".

- [x] F016 BUILD P1 A Smiski you care for every day is not Low every morning 9fdb15e
  Seen 2026-10-08 (T019, `shots/play-low-every-day.jpg`): a player who
  read, gave a pep talk, a snack, a pat and an answer on each of 28 days
  had all four needs at 30 and the mood word "Low" from day 2 to day 28,
  with the sad hug pose each morning. Two causes in `homectl/island.py`:
  nothing fills rest (`sleep` sets the step only), and a night's fall
  takes every need down to `SELF_CARE` (30), which is mood -1. A low mood
  also makes each moment harder, so the best player is punished.
  Done when: sleep fills rest; a Daily test player who snacks and pats
  once a day wakes at mood 0 or more on each of days 2 to 28; a Forgetful
  one still wakes lower; a test fails before the change.

- [x] F017 BUILD P2 Your answer in the evening gets no reply f3f33a6
  Seen in T019: after you pick Comfort, Teach or Laugh, the card stays the
  same, the three picks vanish, and Sleep shows. Nothing says your Smiski
  heard you, so the best moment of the day ends flat.
  Done when: after an answer the card shows a short reply or a small
  sign from your Smiski (a heart, a nod, a line), drawn from what the
  server says, and the phone check has a line for it.

- [x] N003 PLAN Chris's note: # The web island: three fixes the apps lane is making now 83175c8
  # The web island: three fixes the apps lane is making now

  Chris, 2026-10-08 14:45, after playing the web island (island.leveragedxlabs.com, /island/play) on his phone and his computer:
  "Make it so that it works on landscape mode on my phone", "It's kinda laggy",
  and "When I load it up on my computer and my phone and I move [on] my phone,
  it's two different states. They need to be the same state."

  The apps lane (the session that built /island/play) is building these three now,
  by hand, and hands them in through `lanes/apps/good.sha` as before:

  1. **One Smiski on every screen.** The page that steers your Smiski sends where it
     stands to the server, and every other page shows it there.
     New routes under `/island/` in `server.py`.
  2. **Landscape on a phone** in the browser.
  3. **Less lag** on a phone: frame rate and load size.

  Until the apps lane hands them in, leave these alone so the two lanes do not clash:
  the `if (Frame.web)` block and the web sizing in `Frame` (`design/village/app.js`),
  `design/village/app.css`, and the `/island/play` route in `server.py`.
  The other polish in N002 (pinch and two-finger turn, Find, Today inside the
  page, the Home Screen icon) is still main's. Build it after the hand-in, on
  top of it.

  **Handed in, 15:35:** the apps lane's `3cb3393` (in `lanes/apps/good.sha`) holds all three, and it is live on the Mini in `6265bd7`. New in the town: `life.put(i, x, z, aim)` and `life.out(i)`; `orbit.shape(aspect)`; `Frame.onShape`. New routes: `POST /island/at`, `GET /island/live` (`homectl/island_live.py`). The rest of N002 is main's again, built on top of this.
  Done when: the note is turned into changes in HOW.md and items at the top of this list,
  in the order it asks, and the journal says what changed.

- [x] N004 PLAN Chris's note: ## One town on every screen (apps lane, 2026-10-08 evening) 7640dbf
  ## One town on every screen (apps lane, 2026-10-08 evening)

  Chris: "yes make the whole town the same on every screen". The Mini now runs
  the town for the web pages, and a web page draws its picture instead of
  running its own (`design/village/town_sim.mjs`, `mirror.js`,
  `homectl/island_town.py`, `GET /island/town`). The TVs still run their own town.

  What a builder must know:
  - **A new thing the town shows needs a place in `mirror.js`.** A web page
    draws only what a picture carries: each Smiski's `show`, the cat's `show`,
    the ball and the doors. `node design/village/mirror_check.mjs` fails when
    `show` gains a field the picture lacks. Run it after a change to
    `life.js`, `cat.js` or `folk.js`, and add it to the gate's checks.
  - **The town's code must still run in Node with no page** (`life.js`,
    `game.js`, `cycle.js`, `plan.js`, `cat.js`): no `document`, no `window`
    at the top of a module.
  - **A web page walks only your own Smiski itself** (`life.stepOne`), while
    the stick is held. Everything else on a web page comes from the Mini.
  Done when: the note is turned into changes in HOW.md and items at the top of this list,
  in the order it asks, and the journal says what changed.

- [x] T084 BUILD The suite fails when the web pages could not draw the town f3873e9
  From N004: "A new thing the town shows needs a place in `mirror.js`" and
  "The town's code must still run in Node with no page". See HOW.md
  "2026-10-08: one town on every screen". The gate's own list of checks
  lives in `gameloop/`, which no session may touch, so the suite carries
  them. Start only once `homectl/island_town.py` is in your tree; if it is
  not, mark this `[?]` "waits for the apps lane's 5029d9f" and take the next
  item.
  Done when: a test in `tests/test_island_web.py` runs
  `node design/village/mirror_check.mjs` and fails on its faults (skipped
  only where there is no node); a second test imports `life.js`, `game.js`,
  `cycle.js`, `plan.js`, `cat.js` and `mirror.js` in Node with no
  `document` and no `window` and steps a town; in a scratch copy, a new
  field in `show` in `life.js` makes the first fail, and a top-level
  `document.title` in `cat.js` makes the second fail; HOW.md "Tests" says so.

- [!] T085 BUILD Two web screens show the whole town alike, and only your Smiski walks on the page. Set aside: the check's lines are written (tools/island_web.mjs), but headless Chrome here drew 2 frames a second, so the page read the town's news in bursts and mirror.js never turned the Mini's town on, on either page, in 3 runs
  From N004: "make the whole town the same on every screen" and "A web page
  walks only your own Smiski itself, while the stick is held. Everything
  else on a web page comes from the Mini." Grows `tools/island_web.mjs`
  (begun by F022). Start only once `homectl/island_town.py` is in your
  tree; if it is not, mark this `[?]` "waits for the apps lane's 5029d9f".
  Done when: the check opens `/island/play` at 390 by 844 and 1280 by 800,
  waits for both to draw the Mini's town (`window.town.mirror.fresh`), and
  reads every Smiski, the cat and the ball on both: none more than 0.1
  units apart; with `--no-town` (`GET /island/town` answers nothing, in the
  check's own server) the same line fails; while the stick is held only
  your Smiski is stepped by the page (`drive` is its body, and is -1 after
  it lets go); a page whose news stops runs its own town within 3 s and
  draws the Mini's again when the news comes back; theme 78 opened without
  `?web` never asks `/island/town`; a picture of each page is looked at.

- [x] T086 BUILD The Mini's town has a cost and a limit in a check 73d28e6
  From N004. The Mini runs short of memory (load 14 on 2026-10-02), and
  `town_sim.mjs` is a Node program that runs 40 steps a second while any
  page watches. Start only once `homectl/island_town.py` is in your tree;
  if it is not, mark this `[?]`.
  Done when: a check (in `design/village/bench.sh` or its own file) runs
  `node design/village/town_sim.mjs --seed 7` for 30 s with the island's
  message fed in, and prints and limits its share of one core, its memory
  and the bytes it writes a second; the limits are the first run's numbers
  plus a margin, written in HOW.md; the check fails when the limit is set
  below the number. (That the town stops when nobody watches is already
  tested in `5029d9f`.)

- [!] F022 BUILD P2 Two screens show your Smiski in one place, and a check proves it (set aside 2026-10-08 19:30: blocked twice for one reason, the test pages draw 2 frames a second on this laptop; the place line passed 0.00 units apart in 3 runs of 3, the Do line failed with both pages on their own towns)
  Chris's ask from N003: "They need to be the same state." The apps lane
  built it (`3cb3393`, see HOW.md "2026-10-08: the web island is one
  island") and proved it by hand only. Start only once `homectl/island_live.py`
  is in your tree; if it is not, mark this `[?]` "waits for the apps lane's
  3cb3393" and take the next item. Build the web island's robot check here
  (`tools/island_web.mjs`, Playwright with no window, against the pretend
  room), so N002's phone check grows the same file.
  Done when: the check opens `/island/play` twice (390 by 844 and 1280 by
  800), holds the stick on the first for 2 s, and sees your Smiski on the
  second within 2 units of the first's spot 1.5 s after the first stops;
  a Do on the second is seen on the first; the check fails with
  `POST /island/at` turned off in a scratch copy; a picture of each page
  is looked at.
  2026-10-08 16:41 session: `tools/island_web.mjs` is begun and committed
  (`--no-at` turns the route off). The place line holds: 0.00 units apart
  with the news, 1.2 to 1.6 apart without it, so the check asks for 0.5.
  Still open: the Do line passed 1 run in 3. A page drops the first report
  from a page it never heard from (`pressed[id] ?? a.p` in `app.js`), and a
  try at a fix is in the journal. The stick walk is short (0.4 to 2 units
  in 2 s), so its line flakes under load.
  2026-10-08 17:30 (N004): once the apps lane's `5029d9f` joins, a Do on a
  web page is done by the Mini's town, not by the page's count `p`
  (HOW.md "one town on every screen"). Run the check again on that tree
  before you fix `pressed[id]` in `app.js`: the fault may be gone, or may
  have moved.
  2026-10-08 19:30 session: the Do is now pressed through the button's own
  click (Playwright never saw the button "stable" at 2 frames a second and
  hung), and the Do line counts a press seen either in the phone's own town
  or in the Mini's picture of your Smiski (a new pose, a turn, a step). A
  page that loads slowly gets 120 s. Run it again on a quiet laptop: if
  both pages reach 30 frames a second, the Do line is the only open part.

- [x] F023 BUILD P2 Turned on its side, the island fills the phone 0c40c6d
  Chris's ask from N003: "works on landscape mode on my phone". Built in
  `3cb3393` (`orbit.shape`, `Frame.onShape`, the short screen in `app.css`)
  and seen once on a simulated iPhone by hand. Add it to `tools/island_web.mjs`.
  Done when: the check opens `/island/play` at 390 by 844, turns it to 844
  by 390 and back with no reload (a mark on `window` survives), the canvas
  fills the window each time, the stick, Do and Today lie fully inside the
  window and on no other, the stick still walks your Smiski on its side,
  and both pictures are looked at and one kept in `shots/`.

- [x] N005 PLAN Chris's note: ## 2026-10-08 evening: game hands and the 3D sun (live, 866f11b) abddf92
  ## 2026-10-08 evening: game hands and the 3D sun (live, 866f11b)
  - On the web page a finger moves the camera in the same frame: `orbit.js` `look` and `zoom`. Keep `push` and `set` (the glide) for the TV remote.
  - While the stick walks a Smiski, the web page's camera is `orbit.js` `ride` (behind it, turned only by the hand, back to the circle 30 s after the last push or look). The TV keeps close.js FOLLOW. theme.html `follow()` picks by `Frame.web`.
  - `app.js` re-sends a held push when the drawn camera turns (it reads `view.camera.matrixWorld`, because steerWay reads the drawn camera).
  - On the web page the sun and the moon are in the 3D picture (`cycle.js makeBodies`, on ink.js's GLOW layer). The TV keeps the page discs. A new thing in the sky must not write depth beyond the clouds, or the sun shows through it.
  Done when: the note is turned into changes in HOW.md and items at the top of this list,
  in the order it asks, and the journal says what changed.

- [x] F026 STORY P2 Your reply in the evening fits the day, however the moment went 42154eb
  Seen by the review of 2026-10-08 20:30. A day has three evenings (great,
  ok, oops) but one set of replies (`answers`), shown after any of them
  (`homectl/island.py` `card`). Many `laugh` replies, and some others,
  joke about what happened in one outcome only. After a Great evening the
  player can tap "Every gull left at once" (day 144), "A fish bigger than
  the far hill" after an Oops (day 142), or "Rail fell in at a feast" (day
  140) on a day she stayed dry. The review fixed days 136 and 159. A rough
  scan (an answer word found in one outcome's turn and evening, and
  nowhere else that day) flags about 170 replies in weeks 1 to 26; many
  are fine, so read each by hand.
  Done when: every reply in `week*.json` and `free.json` reads true after
  each of the three evenings of its day, a rewritten reply keeps its kind
  (comfort holds, teach gives a tip, laugh finds the funny side), the
  story check passes, and the journal lists the days changed.

- [x] T087 BUILD A finger moves the web island's camera in the same frame, and the TV keeps its glide, with a check abffaf8
  From N005: "On the web page a finger moves the camera in the same frame:
  `orbit.js` `look` and `zoom`. Keep `push` and `set` (the glide) for the
  TV remote." Built in `13ed25e`; `TheHands` only reads names. See HOW.md
  "2026-10-08 evening: game hands".
  Done when: a test in `tests/test_island_web.py` runs `orbit.js` in Node
  (with three.js from the page's own copy, or a stub, no page); after one
  `look(30, 0)` the camera's turn has moved 30 degrees in that same step,
  and after `zoom(2)` its zoom is doubled in that step; a `push(30, 0)`
  moves it less than half way in one step and all the way within 3 s of
  steps; in a scratch copy, `look` that sets only the goal makes the test
  fail; the TV page's handler for the remote's look still calls `view.set`.

- [ ] T088 BUILD The web island's game camera rides behind your Smiski, with a check
  From N005: "While the stick walks a Smiski, the web page's camera is
  `orbit.js` `ride` (behind it, turned only by the hand, back to the circle
  30 s after the last push or look). The TV keeps close.js FOLLOW.
  theme.html `follow()` picks by `Frame.web`."
  Done when: a test runs `orbit.js` in Node: after `ride(spot)` and 0.5 s
  of steps the camera stands behind the spot at `RIDE.far` (further at a
  tall aspect), it keeps that place when the spot walks, a `look` turns it
  and nothing else does, it flies back to the circle 30 s after the last
  look, and a look at 29 s starts the 30 s again; a second test proves
  theme 78 with no `?web` never calls `ride` (the TV); a picture of
  `/island/play` at 390 by 844 after a stick walk is looked at.

- [ ] T089 BUILD A held stick walks the way the turning camera faces, with a check
  From N005: "`app.js` re-sends a held push when the drawn camera turns
  (it reads `view.camera.matrixWorld`, because steerWay reads the drawn
  camera)."
  Done when: `tools/island_web.mjs` at 390 by 844 holds the stick up, turns
  the view 90 degrees with a second finger while it is held, and sees your
  Smiski's walk turn within 1 s to the camera's new way (its heading
  changes by 60 degrees or more); in a scratch copy with the re-send in
  `Frame.loop` removed and the theme built, the line fails; run it with
  `--turn-only`'s way of skipping the town lines, so a slow laptop does
  not stop it (see F022's notes).

- [ ] T090 BUILD The web island's sun and moon hide behind hills and clouds, with a check
  From N005: "On the web page the sun and the moon are in the 3D picture
  (`cycle.js makeBodies`, on ink.js's GLOW layer). The TV keeps the page
  discs. A new thing in the sky must not write depth beyond the clouds,
  or the sun shows through it."
  Done when: a test fails when any mesh in theme 78's sky or clouds writes
  depth at or beyond the bodies' depth (0.99999), and passes now; a second
  test proves theme 78 with no `?web` makes no bodies and keeps the page
  discs; pictures of `/island/play` at dawn (the sun low, a hill or the
  lighthouse in front of it), noon and night, upright and on its side, are
  looked at, and the dawn one is kept in `shots/`.

- [ ] F025 BUILD P2 On the phone, a tree never stands between the ride camera and your Smiski
  Seen by F023's check on 2026-10-08: after a stick walk, the phone page held
  upright shows Pip from close behind a palm tree, its leaves over most of
  Pip and the name tag (`shots/web-upright-palm-hides-pip.jpg`). `b571e9d`
  fixed this for the TV's close camera (`close.js`). Since N005 the web
  page's camera behind a walking Smiski is `orbit.js` `ride`, not
  `makeClose` (HOW.md "2026-10-08 evening: game hands"). The ride camera
  turns only by the hand, so it must not turn away from a tree by itself:
  it comes closer, past the tree, and goes back out when the tree is gone.
  Done when: after a stick walk on `/island/play` at 390 by 844, no tree
  stands between the camera and your Smiski (the tree question `b571e9d`
  added, asked of the ride camera, fails before the fix), the camera's
  turn is the same before and after it comes closer, and a picture is
  looked at.

- [ ] F024 BUILD P2 The web island stays quick on a phone, with numbers in a check
  Chris's ask from N003: "It's kinda laggy". Built in `3cb3393`: 60 frames
  on the web, one more sharpness step, a gzipped script with a version tag.
  No check holds a number for it yet. N002 asks the same for the first load
  and the frame cost, so this item owns both numbers.
  Done when: a check (in `tools/island_web.mjs`, or `design/village/bench.sh`
  for the frame) prints and limits: the script's bytes through the door
  gzipped (limit 2.5 MB), a second visit's answer (304, no body), and the
  frame cost on a 390 by 844 canvas at pixel ratio 3 (a limit set from
  the first run plus a margin, written in HOW.md); `/island/live` is never
  asked by the TV page (theme 78 with no `?web`); the check fails if the
  gzip is turned off in a scratch copy.

- [x] N002 PLAN Chris's note: The island on a phone or a computer, away from the TV: make the web page great 6523f7d
  The island on a phone or a computer, away from the TV: make the web page great

  Chris, 2026-10-08 13:05 to 13:15: "i also want to access the smiski at island.leveragedxlabs.com", "can we make a phone component", "like an app that we can use to visit the islands when we are away from the tv", "i want to see and interact with the island on the website".

  A first version is built and handed in (the apps lane, `4bed07f`): `/island/play` serves the TV's island page to a player. On the web (`location.pathname === '/island/play'`, or `?web`), `design/village/app.js` gives the stage the window's shape and the screen's sharpness, reads `GET /island/tv` every 10 seconds, and adds a stick, Do, the keys (arrows or W A S D, Space or E) and a Today link, which make the same moves the TV takes from the remote. A line says when there is no Smiski yet, or yours is at home and cannot walk. The style is `design/village/app.css`. Tests: `tests/test_island_web.py`. Read those first, and build on them, not beside them.

  Make it great on a phone. What is still missing:

  - A pinch zooms the island, and two fingers turn it. Today only one finger drags, and a pinch fights the drag.
  - Find: one tap flies the camera to your Smiski, as the remote's Find does.
  - Today and Story inside this page (a sheet over the island, or tabs), so a player never leaves the island to play the day. Today, the link goes to the separate `/island` page.
  - The first load: `island.js` is 4.2 MB with `no-store`, so a phone loads it again each visit. Make the second visit cheap (a version in the address and a long cache, as the remote's own files do), and keep a number and a limit for the first load in a check. (Since `3cb3393` the script goes gzipped with a version tag and a second visit gets 304. F024 holds the numbers in a check.)
  - The Home Screen: the island as an app of its own ("Island"), with a name, an icon and a start address that opens `/island/play`. The remote shows how (`web/manifest.webmanifest`, the head of `web/remote.html`).
  - A phone check: a robot opens `/island/play` at 390 wide, sees the island drawn, holds the stick and sees your Smiski walk (out in the square, not at its door), presses Do, opens Today and comes back; pictures were looked at; the frame cost on a phone-sized canvas has a number and a limit.

  Facts that hold:

  - The address `island.leveragedxlabs.com` is set up outside the loop. It has the same Google login as the remote, "/" goes to "/island", and it passes only "/" and paths that start with `/island` or `/games/island`. Every file this page loads needs such a path. Do not touch the Caddy file, DNS or the login gate.
  - Only a player may load it (`ISLAND_PLAYERS`). A guest gets nothing. "We" means more than one person will play; who else is Chris's choice (question C003), and the second player is T048.
  - The TV's own island page and the TV remote's island face stay as they are.
  Done when: the note is turned into changes in HOW.md and items at the top of this list,
  in the order it asks, and the journal says what changed.

- [ ] T079 BUILD Pinch and two fingers turn the web island
  From N002: "A pinch zooms the island, and two fingers turn it. Today only
  one finger drags, and a pinch fights the drag." See HOW.md "2026-10-08: the
  island on a phone". Build on `3cb3393` (it stops the page from zooming);
  if `homectl/island_live.py` is not in your tree, mark this `[?]`.
  Since N005 (`13ed25e`) the pinch is built through `view.zoom` in
  `app.js` `moved()`, so only the turn and the check are left. Use
  `view.look` for the turn, never `view.push` (N005).
  Done when: in `tools/island_web.mjs` at 390 by 844, two touches that move
  apart zoom the camera in (zoom goes up, never past its most), two touches that
  turn round each other turn it, one finger still drags, and the page itself
  never zooms; a picture after the pinch is looked at.

- [ ] T080 BUILD Find on the web island
  From N002: "one tap flies the camera to your Smiski, as the remote's Find
  does". Use the close camera in `design/village/close.js`, not a copy.
  Done when: a Find button sits with the stick and Do; one tap flies the
  camera to your Smiski, out in the square or at its door; the check taps
  it and sees the camera end near your Smiski; a picture at 390 wide and
  one on its side are looked at.

- [ ] T081 BUILD Today and Story open over the web island
  From N002: "Today and Story inside this page, so a player never leaves
  the island to play the day." Today the link goes to `/island`.
  Done when: Today opens a sheet over the island with the Today page in it
  (its Today and Story tabs work), closing it shows the island where it
  was with no reload, a pep talk made in the sheet shows on the island,
  and the check opens and closes it at 390 wide and on its side, with
  pictures looked at.

- [ ] T082 BUILD The island on the Home Screen as its own app
  From N002: "the island as an app of its own ("Island"), with a name, an
  icon and a start address that opens `/island/play`". The remote's head
  in `web/remote.html` and `web/manifest.webmanifest` show how. Every file
  path starts with `/island`.
  Done when: `/island/play` names a manifest under `/island/` with the name
  "Island", `start_url` `/island/play`, `display` `standalone` and an icon,
  plus an `apple-touch-icon`; a test in `tests/test_island_web.py` reads
  them through the door as a player and gets a 404 as a guest; the icon is
  looked at.

- [ ] T083 BUILD The web island's phone check walks a whole visit
  From N002's last ask. `tools/island_web.mjs` grows from F022 to F024 and
  T079 to T082.
  Done when: one run of the check at 390 by 844, light and dark, opens
  `/island/play`, sees the island drawn, holds the stick and sees your
  Smiski walk out in the square (not at its door), presses Do, opens Today
  and closes it, and passes; HOW.md says how to run it; the pictures are
  looked at and the best one kept in `shots/`.

- [ ] F018 BUILD P2 The word under the name reads like what your Smiski does now
  Seen in T019 (`shots/play-evening-hides.jpg`): "Hides · Low" while the card says Pip walked to the square
  and waved at the fountain (day 12), and "Hides" stays for 18 days. A
  player reads "Hides" as "it is hiding". The step names are GAME.md's,
  so keep them, and only show them as a step: for example "Step 1: Hides".
  Done when: the line under the name shows the step as a step, a picture
  at 375 shows it fits, and the phone check passes.

- [ ] F021 BUILD P2 Back after days away, the card has no words
  Seen in T019 as the player who forgets (away days 4 to 6, and 10 to
  16): the view's step is `coax`, then `care`, with `card.text` None, so
  the phone shows only "Hiding" over Snack, Pat and Walk. Nothing says
  your Smiski hid while you were gone, or that a pat brings it out. Five
  pats later it is still `care`, with no line, until the next morning.
  Done when: `coax` and `care` each have a short line in the view (from
  the story files, with `{name}`), the care day says when it comes out,
  and the phone check has a picture of both.

- [ ] F019 BUILD P2 The first visit says nothing of the game and picks a house by number
  Seen in T019 (`shots/play-first-visit.jpg`): a name box, 22 numbered
  buttons and Start, under a big empty blue band. No Smiski, no box on the
  beach, and no hint where house 9 is.
  Done when: the first visit shows the box on the beach (or your Smiski)
  in the empty band, one short line of what this is, and each house
  button says where it is (a place name or a small map); a picture at 375.

- [!] T020 BUILD A way in from the remote (folded into T071 and T072 by Chris's note N001: the Island button is the way in, and Today opens from the controller)
  One entry in `web/remote.html` that opens the island, for the owner only.
  Done when: the entry is there for the owner and not for a guest, and the
  remote's own checks still pass.

- [ ] F004 BUILD P3 A sleeping Smiski on the phone has its eyes open
  Seen 2026-10-07 in the asleep step (`shots/phone-asleep-dark.jpg`): it
  sits, but with the day's open eyes. `smiski.js` has no closed eyes.
  Done when: the asleep step draws it with its eyes shut, and the TV's
  figure is unchanged (`map_check`, `life_check` pass).

- [ ] F020 BUILD P3 The evening picture is the same wave every day, even with a frown
  Seen in T019: every evening of 28 days drew the same pose, a wave, with
  the same frown when the mood was Low (`POSE` in `web/island.js`:
  `evening` always chats). A sad day and a proud day look alike.
  Done when: the evening pose follows the mood (a hug when low, a wave at
  0, a hop or a big wave when happy), and the phone check passes.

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

- [x] T025 BUILD Scenes: the TV plays the day's moment c07f247
  The TV page takes a message with the island's state. Two Smiskis meet at
  the place. Each way it can turn out has its own small act (a hop, a shrug,
  a tumble). Then the close camera shows it.
  Done when: a test page sends each kind of message, and a picture of each
  scene was looked at.

- [x] FD001 STORY More free days after day 180 (P2) 6eae089
  Seen in T069: `story/free.json` has 7 free days, so day 188 says the
  same lines as day 181, word for word, every week. A player who comes
  back each day sees the buns and the pickle fort again after a week.
  Done when: `free.json` has at least 28 free days (a month with no
  repeat), and each passes the line rules (`tests/test_island_after.py`).

- [ ] T069b BUILD New boxes after day 180
  Needs T035 (shells and the blind box). After the feast a new box still
  comes on the ferry each week, with things not seen in the 180 days.
  Done when: the test player opens a box in each of the 60 days past the
  end that a box comes, and no box holds a thing it already has.

- [x] T026 BUILD The TV's home page hands the island to theme 78 f0f32ca
  A small `GET /island/tv`, and `tvos/standby.js` passes it on. Only while
  theme 78 is on the screen: one small read every few seconds, and nothing
  at all with another theme.
  `island.tv(isl, now)` in `homectl/island.py` is built by T073 (main
  lane): use it, do not build a second one.
  Done when: a test proves the read stops with another theme; the message
  is small; nothing a player typed but a name is in it.

- [x] FD002 BUILD P3 The TV message names the town's folk and the day's weather 49a80ca
  Left from T026: HOW.md promised `named` (each named one with a body, its
  node or null), `scene` and `weather` in `island.tv()`. The read and the
  route are built; the message holds `v`, `smiskis`, `hill`, `feast` only.
  Done when: `island.tv()` holds `named` and `weather`, a test proves the
  names come from `cast.json` and no typed text but a name is in it, and
  the message stays under 2 KB.

- [x] T027 BUILD What stays on the TV: fog ec84ce2
  Its outfit. The weather of the day (rain, fog, a rainbow). The lanterns
  of a feast. The new arrival's box on the beach.
  Split 2026-10-08: the outfit is drawn already (`wear`, T023). This part
  is the fog; T027b to T027e hold the rest.
  Done when: a picture of each was looked at, and the frame cost passes
  with each one on.

- [x] T027b BUILD What stays on the TV: rain and storm 33688bf
  `weather` `rain` or `storm` from the message (`WEATHER` in `game.js`).
  Rain must cost the TV next to nothing: a few drops, or a page layer.
  Done when: a picture of rain and of a storm was looked at, and the frame
  cost passes with each on.

- [x] T027c BUILD What stays on the TV: a rainbow bc9688b
  `weather` `rainbow`: a rainbow in the sky over the sea.
  Done when: a picture was looked at, and the frame cost passes with it on.

- [x] T027d BUILD What stays on the TV: the lanterns of a feast 99964ff
  `feast` in the message: lanterns over the square.
  Built in T066 (`.sk-feast`): two strings of lanterns sag across the sky
  over the whole town on every feast day. Proved again 2026-10-08.
  Done when: a picture was looked at, and the frame cost passes with them
  on.

- [x] T027e BUILD What stays on the TV: the new arrival's box on the beach a2950b1
  `arrival` in the message: a box on the beach.
  Done when: a picture was looked at, and the frame cost passes with it on.

- [x] FT001 BUILD P3 Old Yuzu and Luna in a picture at their places 1a721c7
  T022 left them proven by `life_check` (597 and 600 of 600 s near their
  points) but not by a picture: the hut and the tower sit high at the edge
  of the island, and the circling camera puts them off the frame or behind
  the slope. Needs T024's close camera.
  Done when: a picture of each, made with the close camera, was looked at.

- [x] T028 PLAY Look at the TV as a person on the couch 1aac16e
  Done when: each fault is an item, and the journal has a verdict in one
  line on the question "does it read on the TV?".

- [x] FD003 BUILD P2 A tree never hides your Smiski when the close camera finds it b571e9d
  Seen 2026-10-08 in `shots/tv-couch-find-tree.jpg` (3840 by 2160, a Find
  on Pip walking to `t2` by the lighthouse): the close camera stops with a
  round tree between it and Pip. Captain Nori is in plain sight, but Pip is
  only two feet under the tree, and the "Pip" tag floats on the leaves. The
  houses fade for this (F015b), the trees do not.
  Done when: in the same picture Pip's whole body shows (the tree fades, or
  the camera picks a side with no tree), and a check fails when a tree
  stands between the close camera and the player's Smiski at the end of the
  fly.

- [ ] FD004 BUILD P2 The friend in a great moment cheers, not sleeps
  Seen 2026-10-08 in `shots/tv-couch-scene.jpg` (a `great` scene with
  Captain Nori at `t2`, 14 seconds in): the line at the bottom says "Nori
  tips his hat and grins", but Nori sits on the ground with a "Z" bubble
  over his head, at midday. Pip is behind the tree (FD003), so it is not
  clear if the act had started. A couch sees the words and the picture
  disagree.
  Done when: a picture made during the act of a `great` scene shows the
  friend standing and hopping with no "Z", and `life_check.mjs` fails when
  the friend of a scene is asleep or sitting while the act plays.

- [x] FT002 BUILD P3 A named one keeps its name when the camera looks down 1a0bc10
  Seen 2026-10-07 in `shots/tv-luna-tower.jpg`: the close camera rose
  over the roofs near Luna's tower and looked almost straight down. Luna
  sat asleep, so the figure was short on the screen, under `NAMES.close`
  (60 stage dots), and Luna had no name. Old Yuzu, standing, kept it.
  Done when: a close picture of Luna asleep at the tower shows the name,
  and `life_check` holds a case of a named one seen from above.

## Step 4. Steer and look around

T029, T030 and T031 moved to Step 1b by Chris's note N001.

- [x] T032 PLAY Steer and look, as three people: faults FL006 to FL011, with the journal block of 2026-10-08 08:40
  Done when: each fault is an item, with a verdict in one line.

- [x] FT003 BUILD P3 A step's length matches the drawn legs a7142e0
  T075's check holds the body and the legs to one another: the legs turn
  by the ground moved divided by `stride` (`GAITS` in `life.js`). It
  cannot see if `stride` itself is wrong for the drawn figure: a copy with
  the walk's stride cut from 0.62 to 0.45 passed it. Read how far apart
  the feet are in the `walk` pose (`POSES` in `smiski.js`, plain numbers;
  never open `baked.js`, it is one 3.5 MB line) times `SIZE` in `plan.js`,
  and hold the walk, lug and march strides to two such steps. Split on
  2026-10-07 after three tries ended with no commit.
  Done when: `life_check.mjs` fails a copy whose walk stride is 30% off
  the drawn step, and passes the real one.
- [x] FT003b BUILD P3 A run and a sweep match the drawn legs too e6ea36d
  A run has a moment in the air, so its stride may be longer than two
  drawn steps; a sweep shuffles, so it may be shorter. Look at a film of
  each, pick the band that looks right, and add both to FT003's check.
  Done when: `life_check.mjs` holds the run and the sweep to their bands,
  and fails a copy with either one 30% off.
- [x] FL012 BUILD P1 The phone check fails now and then on the moment's picks e8a3b46
  `tools/island_rpa.mjs --gate` failed 2 runs of 3 with "430-light moment:
  layout and words (button.pick brave ... is 358 by 44)". The card slides
  in with a moving `translateY`, and in that 320 ms a 44 high pick measures
  43.999996. The gate threw out FT003b's first try for it.
  Done when: no pick measures under 44 while the card slides in, and the
  phone check passes.
- [x] FL017 BUILD P2 The phone check fails now and then on the double Snack tap 822a28b
  `tools/island_rpa.mjs --gate` failed 1 run of 3 in the review of
  2026-10-08 11:25 with "and the snack counts once, with no error (food 60
  to 60)", while "two fast taps on Snack send one action" passed. The check
  reads the island right after `settle()`, and the one POST may not have
  landed yet. A gate can throw out good work for it, as it did for FL012.
  Done when: the check waits for the Snack POST's answer before it reads
  the food, and the phone check passes 3 runs of 3.

## Step 5. Friends, work, boxes and shells

- [!] T033 BUILD The Friends tab, and hearts (replaced 2026-10-10 by M003, at the top of the list)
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
  Part built 2026-10-09 outside the loop (Chris asked in chat): shells, the
  roll and 128 things in five rarities (`design/village/items.js`, the
  closet part of `homectl/island.py`, `tests/test_island_closet.py`). A day
  heard out pays shells; walks, work and feasts do not yet. Left to build:
  the weekly box on the ferry, snacks, house things and charms.

- [ ] T036 BUILD The Closet tab
  The outfits that are built (`OUTFITS` in `design/village/plan.js`) and
  the ones from boxes. Opening a box is a small show.
  Done when: an outfit put on by taps shows on the phone and in the TV
  page's message; the phone check covers the tab.
  Built 2026-10-09 outside the loop (Chris asked in chat): the Closet tab
  with Roll, a card for what came out, and a tap to wear or take off
  (`web/island.*`). The shapes are `design/village/gear.js`; the town and
  the Today figure draw them. The phone check covers the tab. `OUTFITS` in
  plan.js is not in the Closet: the townsfolk keep those.

- [x] T037 BUILD The Story tab 2071992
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

- [!] T048 BUILD A second player (replaced 2026-10-10 by M001 and W002, at the top of the list)
  Each person the login names gets one Smiski and one house. When two came
  today, their Smiskis do something together on the TV.
  Done when: tests cover two players who never see or change each other's
  Smiski; a picture of the two together was looked at.

- [!] T049 BUILD The shared weekend (replaced 2026-10-10 by M004, at the top of the list)
  The island votes on the weekend's event: a picnic, a film night, a
  fishing contest. The one with the most votes happens.
  Done when: tests cover a vote, a tie, and a weekend with one player.

- [!] T050 BUILD Gifts (replaced 2026-10-10 by M002, at the top of the list)
  Send a snack or a box to another player's Smiski. It is in their news the
  next morning.
  Done when: tests cover a gift sent, a gift found, and a gift to nobody.

- [ ] T051 BUILD A missed day, seen
  One day: it sits at the end of the pier. Three: it hides behind its
  house. Seven: it leaves on the ferry, and it is on the ferry the day you
  come back. The phone says each one in a kind way.
  Done when: a picture of each on the TV page and on the phone was looked at.

- [!] T052 PLAY Two players for two weeks (replaced 2026-10-10 by M005, at the top of the list)
  Done when: each fault is an item, with a verdict in one line.

## Step 7. The rest of the story, the feast, the play-back

- [x] T053 STORY Week 14, "Stairs" 3d03c4e
- [x] T054 STORY Week 15, "The hut" d94ceb1
- [x] T055 STORY Week 16, "The top" 57baebe
- [x] T056 STORY Week 17, "A small box" 709a60b
- [x] T057 STORY Week 18, "My turn" 6fa856e
- [x] T058 STORY Week 19, "The umbrella" 34e0ff7
- [x] T059 STORY Week 20, "The boat race" 52e4af8
- [x] T060 STORY Week 21, "The light goes out" d4b5153
- [x] T061 STORY Week 22, "Who, me?" 10fbbee
- [x] T062 STORY Week 23, "The speech" 1e6a9bf
- [x] T063 STORY Week 24, "The cat" f6e08c7
- [x] T064 STORY Week 25, "The eve" 11f8bc5
- [x] T065 STORY Week 26, "The feast of lights" be2a69e

- [x] T066 BUILD The feasts 99964ff
  The end of each month is a feast on the island that every TV shows:
  lanterns, everyone in one place. Day 180: your Smiski lights the
  lighthouse, and there are fireworks. This part: the rules say the feast
  (`island.feast`, `feast` in the TV message), lanterns on every feast and
  fireworks on day 180. The town meeting and the lighthouse are T066b and
  T066c.
  Done when: a picture of each feast was looked at, and the frame cost
  passes during the fireworks.

- [!] T066b BUILD The feast: everyone in one place (replaced 2026-10-10 by W003, at the top of the list)
  On a feast day the town walks to the feast's node (`feast.at` in the
  message, from `island.feast`) and stays there, standing and sitting
  round it, while the lanterns hang. Night still sends most to bed.
  Done when: `life_check.mjs` counts at least 35 of 50 within reach of
  `feast.at` a minute after a feast arrives, and a picture was looked at.

- [ ] T066c BUILD Day 180: your Smiski lights the lighthouse
  On the last feast (`feast.last`) your Smiski walks to the lighthouse
  (`t2`) and its lamp comes on: a warm light at the top that the couch
  can see, under the fireworks.
  Done when: a picture at 3840 by 2160 shows the lit lamp, and the frame
  cost passes with it and the fireworks on.

- [x] T067 BUILD Its own way: the tones you used shape it f849d99
  The tones you picked most change how it talks. In week 18 it gives Tofu a
  pep talk in your tone. In week 23 its speech is made of lines you said.
  Done when: tests show two players with other habits get other lines, and
  the speech holds only lines that player picked.

- [x] T068 BUILD The play-back of 180 days: the rules
  After the feast the phone and the TV play its story back: the first day,
  each friend, each feast, in about one minute. This part is
  `island.playback`, the scenes and their seconds (HOW.md "The play-back").
  Done when: the play-back runs for the test player's game, and its scenes
  were read as a story. b60fce3

- [x] T068b BUILD The play-back on the phone
  A route serves `island.playback` (like `/island/story`), and after the
  feast the phone plays the scenes one by one, each for its `seconds`.
  Done when: the island check taps through it at day 181, and pictures of
  it were looked at at 375 wide, light and dark. 47eb04b

- [ ] T068c BUILD The play-back on the TV
  After the feast the TV's island message carries the scenes, and the TV
  shows each line over the island with the close camera on the friend.
  Done when: pictures of three scenes at 3840 by 2160 were looked at, and
  `bench.sh` shows no extra work on a day with no play-back.

- [x] T069 BUILD After day 180
  The island goes on: new boxes, the seasons, free days with no story, and
  room for a second story.
  Done when: the test player plays 60 days past the end with no error and
  no empty day. (Free days, seasons and room for a second story; the new
  boxes are T069b, since the box itself is T035 and not built.) 1ef2be5

- [x] T070 PLAY Read all 180 days as a player
  Done when: each fault is an item, with a verdict in one line on the
  question "is this one story?". Verdict: yes, one story, from the box on
  the beach to the lit lighthouse, and it pays off its small things (the
  fish hat, page four, Yuzu's stick, Toast). Faults FL013 to FL016.

- [x] FL013 STORY The news talks to you as if you were the Smiski (P2) b1a62eb
  You are the mentor, and the Smiski has its own name. Five news lines say
  "your": day 32 ("It had your name on it"), 63 ("to your doormat"), 120
  ("by your door"), 121 ("on your doormat") and 166 ("behind your
  house"). Every other news line says "the doormat" or uses `{name}`.
  Done when: no news line says "your" about the Smiski's things (use
  `{name}`), the story check fails a news line with "your" (a test puts
  one in and sees the fault), and all 26 weeks pass.

- [x] FL014 STORY The evening often tells the moment's result again (P2) f73e714
  On a great day the player reads the turn ("Sir Gorran says, Your sorry
  is accepted, formally. Sir Tibb says, Indeed.") and then, in the
  evening, almost the same sentence ("Sir Gorran accepted it formally, and
  Sir Tibb said indeed."). 22 days share half their words or more between
  `turn.great` and `evening.great`: 36, 42, 54, 55, 66, 73, 84, 98, 103,
  105, 108, 112, 118, 125, 139, 146, 154, 155, 158, 169, 175, 177. The
  good evenings add a thing the turn did not say (day 172: "I first saw it
  with one eye, from my box").
  Done when: on each of those days the evening adds a new thing (a
  feeling, a joke, a callback) and shares less than half its words with
  the turn, counted without small words, and the story check fails a day
  whose great evening is half the turn's words (a test proves it).

- [x] F006 BUILD The story check misses a brand in small letters (P3) bc5900f
  The review of 2026-10-08 put "Wasabi wore new nike shoes" into a week:
  the check passed it. It finds a brand or a real person only by a capital
  letter that is not in the cast.
  Done when: `island_story.py` holds a short list of brands and real
  places, a test puts "nike" and "disneyland" in a line and sees the
  fault, and all 26 weeks still pass.

- [ ] FL015 STORY Three lines read wrong on the first read (P3)
  Day 137, turn great: "Tofu peeks out and holds the rail." Rail is a
  friend, so it reads as Tofu holding Rail; say "the side". Day 61, turn
  great: "the new roll has its name" reads as the roll's own name, and the
  reveal is lost; say "{name}'s name". Day 74, turn great: "TJ stays on
  its doormat", but the evening says "my doormat", and it is the Smiski's.
  Done when: the three lines say what they mean on one read, and the story
  check passes.

- [ ] FL016 STORY Two stretches feel sad for more than one day (P3)
  The bar says never sad for more than one day. Mochi is quiet and cool
  with your Smiski from day 58 to day 62 ("She still did not talk much",
  "A nod is not a wave, I think"). TJ is gone from day 162 to day 165 ("It
  looks too flat, like a bed with nobody in it"). Each day has a joke in
  its oops line, but a player who has good days reads only the great and
  ok lines, and those stay low.
  Done when: from day 59 to 62 and from day 163 to 165, each great or ok
  evening has a light or funny turn in it, the plan of both weeks is
  unchanged, and the story check passes.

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

- [x] L006 BUILD The promenade and the cliff meet cleanly (P2) 5417d9e
  At the front, where the stone walk by the pier meets the cliff and the
  sand, the edge fades out and the cliff shows through the stone, like a
  smudge (`shots/look-front-4k.jpg`, left of the pier, and the bottom left
  of the couch crop). It looks broken.
  Done when: a crop at 3840 by 2160 of the stone walk's two ends shows a
  clean edge, with no see-through stone and no grey haze over the cliff.

- [x] L007 BUILD Cliffs with layers, not stripes (P3) 38b1501
  The cliff sides are one brown with thin hard stripes that shimmer as the
  camera turns. Draw them as two or three soft bands of earth and rock,
  darker toward the sea, with a lip of grass at the top.
  Done when: in a crop of a cliff at couch size, the stripes are gone, two
  or three bands show, and a 20 frame film shows no shimmer on the cliff.

- [!] L008 BUILD Grass with soft patches of colour (P3) three tries each ran past the time with no commit; split into L008a and L008b, which keep its "done when" between them
  All the grass is one flat green. Add large soft patches of lighter and
  darker green, darker near trees and lighter on the high ground, painted
  into the ground picture once, so a frame costs nothing more.
  Done when: in the front picture the grass shows at least three greens,
  with no hard edges between them, and `bench.sh 200 2` is unchanged.

- [x] L008a BUILD Large soft patches of light and dark green on the open grass (P3) 9e90c09
  The ground picture (`groundMap` in `town.js`) already lays 340 small soft
  spots and lighter knoll tops. Add a few dozen much larger, fainter patches
  of a lighter and a darker green, painted once, so the lawns read as three
  greens from the couch. Leave the trees for L008b.
  Done when: a new `grass_check.mjs` (added to `look_check.mjs`) reads a crop
  of open grass in the front picture, says WRONG on the page from before, and
  finds at least three greens with no hard edge; `bench.sh 200 2` is unchanged.

- [x] L008b BUILD Darker grass under and round the trees (P3) 6d02a1f
  `groundMap` does not know where the trees are; the `patches` it gets are
  the shadows of everything that stands. Pass the tree places in and paint a
  soft darker green round each, painted once.
  Done when: `grass_check.mjs` gains a line that the grass round a tree is
  darker than open grass nearby, it fails before the change, and
  `look_check.mjs` stays all clear.

- [x] L009 BUILD Rocks in the sea in small groups, with a ring of foam (P3) bc9afb2
  The grey rocks round the island stand at even gaps, like pebbles on a
  plate. Put them in a few small groups of different sizes, each with a
  thin ring of white foam where it meets the water. Only how they are drawn
  and grouped changes; the island's shape stays.
  Done when: in pictures from all four sides the rocks form groups, not a
  dotted line, and each group has a foam ring.

- [x] FL004 BUILD No grid of white dots on the sea from the back and the left (P2) 2ae4c00
  Seen from a quarter turn round (?turn=270) and from the back (?turn=180),
  a wide stretch of the sea on one side is covered in small white dots in
  even rows, like a screen door. It is there on the page from before
  9e90c09 too, so it comes from the sea's light crests or sparkle in
  `makeSea` (`town.js`), not from the rocks. From the front it does not show.
  The likely cause: `spark` is three sines multiplied on the sea's own
  grid, so wherever the sun's sheen is strong its peaks fall in even rows.
  Sparkles placed at random per small cell (a hash of the cell) would not.
  Done when: a check takes pictures at turn 0, 90, 180 and 270, finds no
  patch of the sea where white dots repeat in even rows, says WRONG on the
  page as it is now, and `sea_check.mjs` stays all clear.

- [x] L010 BUILD Boats float: a shadow and a ripple under each (P3) c566b88
  The little boats lie on the sea like stickers, with no shadow and no
  water round them.
  Done when: in a crop at couch size each boat has a darker patch under it
  and a light ring round it, and the ring moves in a film of two frames.

- [x] FL001 BUILD The sun glints on the sea where Chris can see it (P3) c695adf
  L004 gave the sea a sheen and sparkles toward the sun, but from the front
  the reflection of a high sun lands far out, so the sparkles are hard to
  see (`shots/look-sea-front.jpg`). Bring the glint nearer: a path of small
  sparkles on the sea on the sun's side, in the shader of `town.js`.
  Done when: in the front picture at 1920 by 1080 the right half of the
  near sea shows at least 20 small sparkles that the left half does not,
  and two frames one second apart show them change.
  The check is built: `node design/village/glint_check.mjs` (not yet in
  look_check, because it fails today). The page as it is: 8 more on the
  right. A first shader try reached 14 more; the journal (2026-10-08 01:12)
  has its lines and what to try next.

- [x] FL002 BUILD The small posts on the stone walk are not black (P3) 85e24d5
  After L005 the lamps are soft green, and the darkest things left in the
  front of the town are the short black posts along the stone walk by the
  pier, and the rails and swing posts (`pal.post`, '#3d4a44', in
  `town.js`). They read as black dots at couch size
  (`shots/look-lamps-couch.jpg`, bottom).
  Done when: in the front picture no post on the stone walk is darker than
  the house doors, and the swing and rails keep a clear outline.

- [x] FL003 BUILD The grass slope at each end of the stone walk is smooth (P3) 51fca3d
  After L006 the stone and the cliff meet in a clean line, but where the
  grass drops down to the stone at each end of the walk its edge is a row of
  small green teeth with a pale film over them (`shots/look-quay-ends.jpg`,
  left of the barrels and right of the crates). It comes from the ground's
  shape there (`soil` in `plan.js`, the quay's short wall blended with the
  cliff), not from its colours.
  Done when: in a crop at 3840 by 2160 of each end, the grass meets the stone
  in one smooth line, and `quay_check.mjs` and `map_check.mjs` stay all clear.

- [x] FL005 BUILD The giant TJ fades in and out as the camera circles, never pops (P3) pictures only, no code: the switch is at turn 181 and 359, and the hill is off the frame there
  Found in review on 2026-10-08. `theme.html` `draw()` shows the far hill
  only while `camera.position.x < 0`, so as the camera turns past each side
  view (about turn 90 and 270) the whole giant cat appears or vanishes in one
  frame. No picture proves it yet: from this laptop the picture tools gave a
  blank page that session. If the hill is off the edge of the frame at both
  side views, nobody sees the switch, and the item is done with two pictures
  that show it.
  Done when: pictures at turn 84 and 96 (and 264 and 276) show the hill
  either off the frame in both, or the same in both, or it fades over a few
  degrees of turn instead of in one frame.

- [ ] FL006 BUILD Your Smiski goes back to its own day a while after you let go of the stick (P2)
  Found in T032 on 2026-10-08. After let go, your Smiski stands on the
  spot where the stick left it, and stays there until the game gives a new
  order, which can be hours. On the built app page, nudged for 1.5 s and
  let go, Pip stood at (11.5, -6.3) for 90 s with its `steer` step on,
  while the other 49 walked. From the circling camera it looks stuck. The
  rule lives in `life.js` (`stickTo`, the `steer` step that never ends).
  Done when: 20 s or so after let go with no new push, your Smiski walks on
  from the nearest point to its own order (the number in one place in
  `life.js`), a new push before then still steers it, and a test in
  `tests.test_island_steer` or `life_check.mjs` fails without the change.

- [ ] FL007 BUILD A Do with nothing in reach still shows a small sign (P2)
  Found in T032 on 2026-10-08. A press with nothing near (no Smiski, seat,
  TJ or ball in `PRESS` reach) gives null, and your Smiski does nothing at
  all. Steered into the flower bed by the farm and pressed, Pip stood
  still (`shots/play-steer-ghost-roof.jpg`). The player cannot tell the
  press reached the TV, and taps again and again.
  Done when: a press with nothing in reach plays a short sign (a little hop
  or a look round, 1 s at most), the press test holds it, and a picture of
  it was looked at.

- [ ] FL008 BUILD A Do brings the camera to your Smiski (P2)
  Found in T032 on 2026-10-08. A Do while the stick is let go acts at once
  in the town, but the camera stays on its far circle, where your Smiski
  is a dot among 50. Pressed 11 s after let go, the camera was at
  (48, 44.7, 92.6) and the wave was too small to see.
  Done when: a press starts the same close follow as a push of the stick
  (`view.follow` in `theme.html`), with its 8 s and its flight back, and a
  picture after a press from the circle shows your Smiski close.

- [ ] FL009 BUILD On the phone's map, your Smiski's name never lies on a place's name (P2)
  Found in T032 on 2026-10-08. With Pip at the square, the green "Pip" sits
  on top of "Square" and both read as "SqPipre", at 390, 375 and 320 wide
  (`shots/play-phone-names-overlap.jpg`, from `tools/remote_rpa.mjs --only
  games`). "Mill" and "Light" also touch at 375.
  Done when: at 390, 375 and 320 wide no two names on `#island-map`
  overlap with your Smiski at each place, a check in `remote_rpa.mjs`
  fails without the change, and pictures were looked at.

- [ ] FL010 BUILD Your Smiski seen through a faded house keeps its own green (P3)
  Found in T032 on 2026-10-08. When a house between the camera and Pip
  fades to a ghost (F015b), its brown roof tints Pip a muddy orange, so it
  reads as another Smiski (`shots/play-steer-ghost-roof.jpg`).
  Done when: in a picture of Pip steered behind a faded house, its body is
  the same green as in the open, and `fade_check.mjs` stays all clear.

- [ ] FL011 BUILD Steered along a street, your Smiski shows its body, not only its head (P3)
  Found in T032 on 2026-10-08. Steered right for 3 s near its door, the
  follow looked down near its 60 degree limit with the yellow mushroom roof
  over the bottom third, and Pip was a round head on a shadow
  (`shots/play-steer-steep.jpg`). From the side (a1, b1, b3 of the play)
  it is cute and clear.
  Done when: a picture of the same walk shows Pip's body and legs below its
  head and no roof over a third of the frame, and `tests.test_island_follow`
  still passes.

## For Chris: not the loop's to do

- [?] C001 Put the game on a TV. It needs a yes for each TV, and a push is a deploy.
- [?] C002 How the living room TV gets the island. Its own machine (the P3) serves its pages, and the saved island is on the Mini.
- [?] C003 May Aaron open the island? Today he reaches the living room's remote only.
- [?] C004 Are the names right?
