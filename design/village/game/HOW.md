# How Smiski Island is built

This is the map for a session with no memory. The plan is `design/GAME.md`.
"Ready" is `gameloop/BAR.md`. This file says where each part lives, what
shape its data has, and how the parts talk. Every example here is real JSON
or Python that a session can copy.

When code and this file disagree, the code is wrong or this file is stale.
Fix one of them in the same commit. A part marked **(planned)** is not built
yet: build it to the shape given here, then remove the mark.

## Where each file lives

| Path | What it holds | Item |
|---|---|---|
| `homectl/island.py` | Every rule: a day, a moment, care, the night, time away. No I/O, no clock. | T005 to T007; a day, care and the night built |
| `homectl/island_store.py` | Reads and writes the saved island. The only file that touches disk. | T011 |
| `homectl/island_story.py` | Loads the story files, and checks them. | T003, built |
| `design/village/story/BIBLE.md` | The voices, the 26 week outlines, the words to avoid. | T002 |
| `design/village/story/cast.json` | The twelve named ones: name, home, body, the week they arrive. | T002 |
| `design/village/story/places.json` | The places the story uses, each tied to a spot in `plan.js`. | T002 |
| `design/village/story/things.json` | The things the story names (a seed, a star), each with the week it is first named. | F002, built |
| `design/village/story/plan.json` | The plan of all 180 days: who, where, how hard, which tone fits. | T004, built |
| `design/village/story/week01.json` to `week26.json` | The words of each week. | T009 on |
| `tools/island_story_check.py` | The story check (bar part 2). | T003, built |
| `tools/island_sim.py` | The test player (bar part 1). | T008 |
| `tools/island_rpa.mjs` | The phone check (bar part 3). | T015 |
| `server.py` | The routes `/island`, `/island/state`, `/island/act`, `/island/tv`. | T012b, T013, T026 built |
| `web/island.html`, `web/island.js`, `web/island.css` | The phone page. | T013, T013b built; T014 on |
| `design/village/game.js` | The TV side: the player's Smiski in the town, scenes, names. A new part in `build_theme.py`. | T021, T022, T023, T025 built; T022b on |
| `design/village/close.js` | The close camera's flight, Find, and the follow of a steered Smiski. No `three`, so `life_check.mjs` runs it. | T024, T024b, T031d built |
| `design/village/cycle.js` | Day and night: the sky's hour from the time, the tint, the sun, the moon and the stars. The app only. | D001 built |
| `tvos/standby.js` | Hands `/island/tv` to theme 78, and only to theme 78. | T026 built |
| `tests/test_island_*.py` | One test file per part: `rules`, `care`, `night`, `store`, `story`, `door`, `sim`, `tv`. | each item |

| `livingroom/public/games/island.html` | The island app's TV page: theme 78's parts, built a second time by `build_theme.py` with `APP = true`. | T071 |
| `web/remote.html`, `web/remote.js`, `web/remote.css` | The Island button on Home, and the island's controller (the face named `island`). | T071, T072 |
| `homectl/tvos.py` | `island` in `GAMES`, and the `{type: "island", ...}` press in its closed list. | T071, T073 |
| `design/village/app.js` (`if (Frame.web)`), `design/village/app.css` | The web island at `/island/play`: stick, Do, keys, Today link, one Smiski on every screen. | apps lane 4bed07f, 3cb3393 |
| `homectl/island_live.py` | Where each player's Smiski stands now, in memory, for `POST /island/at` and `GET /island/live`. | apps lane 3cb3393 |
| `tests/test_island_web.py` | The web island's door, its files, `/island/at`, `/island/live` and `/island/town`. | apps lane |
| `design/village/town_sim.mjs` | The one town the Mini runs for the web pages: `life.js` with no picture, in Node. | apps lane 5029d9f |
| `design/village/mirror.js` | What a picture of the town carries (`pack`, `changes`), and how a web page draws it (`makeMirror`). | apps lane 5029d9f, 992ab14 |
| `design/village/mirror_check.mjs` | A second town that only draws the pictures shows what the first shows. | apps lane 5029d9f |
| `homectl/island_town.py` | Starts `town_sim.mjs` for the first page, stops it 45 s after the last, hands its lines to `GET /island/town`. | apps lane 5029d9f |
| `tools/island_town_cost.py` | What the Mini's town costs in 30 s (a core, memory, bytes), and a limit on each. | T086 built |

All of these are **(planned)** until the item in the last column is done.
A row that says "built" is done.

## Changed by Chris

### 2026-10-07: mechanics first, as an app of its own on the TV

Chris, at 08:20: "I want the actual game mechanics to work first, before we
even, you know, implement the story. I kind of want to be able to have the
island on the TV. I can control where we are on my phone. I want characters
walking around. I want it to look very beautiful and smooth. And then we can
add character to the game." At 08:30: "add it as its own app in jarvis".

What this changes:

- **The order.** First the island as an app on the TV, moved from the
  phone, with the town walking about, and smooth. Then the story's parts
  (the day's moment, the pep talk, the evening, the Today polish). The list
  has the new items at the top, T071 to T078, then T030, T029, T031.
- **No new words.** The story lane is stopped. Weeks 1 to 13 are written and
  stay. No STORY item runs until T078 is done.
- **The Today page stays.** `web/island.html` is built and keeps working. It
  opens from inside the island's controller, as a tab of it.
- **Theme 78 stays the screensaver.** The app is a second page made from the
  same files. A change to `design/village/` shows in both.
- **A map tap flies the view.** In the plan, a tap on the map was a walk.
  Now it moves the TV's camera there. A walk by tap waits for later.

### 2026-10-08: the island on a phone or a computer, away from the TV (N002)

Chris, 13:05 to 13:15: "i also want to access the smiski at
island.leveragedxlabs.com", "like an app that we can use to visit the
islands when we are away from the tv", "i want to see and interact with
the island on the website".

The apps lane built the first version (`4bed07f`): `/island/play` serves
the TV's island page to a player. On the web (`location.pathname ===
'/island/play'`, or `?web`) `app.js` gives the stage the window's shape,
reads `GET /island/tv` every 10 seconds, and adds a stick, Do, the keys
(arrows or W A S D, Space or E) and a Today link to `/island`. N003 then
made it one island on every screen (below).

What this changes, in build order (T079 to T083 in the list):

- **Pinch and turn (T079).** On the web page a pinch zooms the island and
  two fingers turn it. One finger still drags. A pinch never fights a
  drag. Since N005 (below) the pinch is built, through `view.zoom`, not
  `view.push`; two fingers that turn round each other do not turn the view
  yet.
- **Find (T080).** A button flies the camera to your Smiski, as the
  remote's Find does (the close camera, `close.js`).
- **Today and Story inside the page (T081).** A sheet over the island holds
  the Today page (`web/island.html`, which loads `/island.js` and
  `/island.css`, so it passes the island address). The player never leaves
  the island to play the day. Closing the sheet shows the island as it was.
- **The Home Screen (T082).** The island is an app of its own, "Island",
  with a manifest and an icon under `/island/`, and a start address of
  `/island/play`. The remote's head (`web/remote.html`) shows how.
- **A phone check (T083).** `tools/island_web.mjs` (begun by F022) also
  opens the page at 390 wide, sees the island drawn, holds the stick and
  sees your Smiski walk out in the square, presses Do, opens Today and
  closes it. The first load's bytes and the frame cost are F024's.

Facts that hold: the address passes only `/` and paths that start with
`/island` or `/games/island`, so every file the page loads needs such a
path. Only a player (`ISLAND_PLAYERS`) loads it. The TV's own island page
and the remote's island face stay as they are.

### 2026-10-08: the web island is one island, on its side, and quick (N003)

Chris, at 14:45, after he played `/island/play` on his phone and his
computer: "Make it so that it works on landscape mode on my phone", "It's
kinda laggy", and "When I load it up on my computer and my phone and I move
[on] my phone, it's two different states. They need to be the same state."

The apps lane built all three by hand in `3cb3393`, and it is live on the
Mini (`6265bd7`). The main lane takes that commit in through the runner. If
`homectl/island_live.py` is not in your tree, the hand-in has not joined yet.

What this changes:

- **One Smiski on every screen.** Each page still runs its own town
  (`life.js`). Only the player's own Smiski is shared. The page whose stick
  walks it sends where it stands to `POST /island/at`, up to 8 times a
  second while it moves and once when it stops. Every page waits on
  `GET /island/live` and walks that Smiski to the same spot. One far off
  (more than 6 units) or inside a house is put there at once
  (`life.put(i, x, z, aim)`). A Do pressed on one page is done on the
  others (the count `p`). The rest of the town is each page's own, so two
  screens can show the other 49 Smiskis in different places. That is
  accepted for now. (Changed by N004, below: the Mini now runs the whole
  town for the web pages.)
- **A report ends with its order.** Each report carries the order it was
  made under (`state` and `to` from `GET /island/tv`). When the game gives
  that Smiski a new order, every page drops the report and the town's plan
  takes the Smiski back.
- **Memory only.** `homectl/island_live.py` keeps the reports in memory. A
  restart forgets them, and each page places the Smiski by its order again.
  It is a place on the ground, not a rule of the game, so it does not live
  in `homectl/island.py`.
- **The web stick calls your Smiski out.** On the web page a stick press
  brings a Smiski that is in its house out of the door (`life.out(i)`). On
  the TV a Smiski that is in stays in (T031). The difference is the page's,
  not the game's.
- **On its side.** A turned phone gives the picture its new shape at once
  (`orbit.shape(aspect)`, `Frame.onShape(W, H)`), with no reload. A drag or
  pinch on the picture never scrolls or zooms the page. On a short screen
  the stick and Do are smaller (`app.css`). `node tools/island_web.mjs
  --gate` proves it (F023): it turns the phone page from 390 by 844 to 844
  by 390 and back, and each time the page has not loaded again, the stage
  takes the new shape, the picture covers the window, the stick, Do and
  Today lie inside the window and over none of the others, and on its side
  the stick walks your Smiski. `--turn-only` runs only these lines and
  stops (about 30 s), which a busy laptop still passes.
- **Quick.** The web page draws 60 frames a second (`Frame.fps`; the TV
  stays at 30), and drops one more step of sharpness if a phone cannot keep
  up. Through the public door `island.js` (4 MB) goes gzipped (about 2 MB)
  with a version tag (`ETag`), so a second visit gets 304 and no body
  (`_island_web_file` in `server.py`). Nothing of this runs on a TV: the
  waits and reports run only inside `if (Frame.web)`.

The proof the apps lane gave was by hand (two pages, a simulated iPhone).
F022 to F024 put each of the three into a check.

| Route | Answers |
|---|---|
| `POST /island/at` | `{"ok": true, "seq": 12}`. Body: `{"x": 3.2, "z": -8.5, "aim": 1.57, "vx": 0, "vz": 0, "go": false, "p": 2, "c": "k3j9x0aa", "state": "walk", "to": "c4"}`. A place past 400 units, or not a number, is a 400. |
| `GET /island/live?after=12&wait=25` | Waits up to 25 s for news after `seq` 12, then `{"seq": 13, "at": {"owner": {"x": 3.2, "z": -8.5, ..., "seq": 13, "age": 0.04}}}`. |

Both sit behind the same door as `/island/state`. The server names the
player, so a page moves only its own player's Smiski.

### 2026-10-08: one town on every screen (N004)

Chris, in the evening: "yes make the whole town the same on every screen".
Until then each web page ran its own town, so only the players' own
Smiskis matched (N003, above). The apps lane built it by hand in `5029d9f`
and `992ab14`. The main lane takes those commits in through the runner. If
`homectl/island_town.py` is not in your tree, the hand-in has not joined
yet: an item that needs it marks itself `[?]` and the session takes the
next one.

How it works:

- **The Mini runs one town for the web.** `homectl/island_town.py` starts
  `node design/village/town_sim.mjs` when the first page asks
  `GET /island/town`, and stops it 45 seconds (`IDLE`) after the last page
  leaves, so it costs nothing while nobody looks. The town is `life.js`
  with no picture, 40 steps a second. It hears the island's message
  (`GET /island/tv`) every 5 seconds and at once after a change, and each
  player's place from `POST /island/at`.
- **A picture is one line of JSON, 20 a second.** A whole picture (`"k": 1`)
  goes out once a second; between them a line carries only what changed.
  Numbers are hundredths. About 23 KB a second on a busy day.

  ```
  {"t": 12.35, "k": 1, "f": [[320, -850, 157, "walk", 0], ...], "c": [...], "b": [...], "d": [[0, 0], ...]}
  {"t": 12.4, "f": {"7": [325, -849, 157, "walk", 0]}}
  ```

  `f` is each Smiski's `show` (x, z, turn, pose, hidden + flipped, then y,
  lean, roll, squash, bubble, carry, height only when not the usual), `c`
  the cat, `b` the ball, `d` the doors. `mirror.js` (`packOne`, `pack`,
  `changes`) is the one place that says it.
- **The page draws that picture, 0.15 s behind the news** (`LATE`), gliding
  from one picture to the next (`makeMirror` in `mirror.js`, used by
  `theme.html` only when `Frame.web`). It turns the Mini's town on after
  1.5 s of pictures with no gap over 0.6 s, and off after 2.5 s with none;
  then the page runs its own town again and asks again. News that comes in
  bursts never turns it on.
- **Your own Smiski answers the stick at once.** While the stick is held,
  the page walks that one Smiski in its own town (`life.stepOne(i, dt)`,
  `window.town.drive`), and reports its place. The Mini's town walks its
  copy to the same spot (`makeFollow` in `game.js`, shared by the Mini and
  the page). A Do is done by the Mini's town once its copy stands where the
  page has it.
- **The TVs do not change.** They run their own town as before. The mirror
  is built into theme 78 too, but `glass` is `null` unless `Frame.web`, so
  a TV does no new work and never asks `/island/town`.

What a builder must know (Chris's note):

- **A new thing the town shows needs a place in `mirror.js`.** A web page
  draws only what a picture carries. `node design/village/mirror_check.mjs`
  fails when `show` gains a field the picture lacks. Run it after a change
  to `life.js`, `cat.js` or `folk.js`. T084 puts it in the suite.
- **The town's code runs in Node with no page:** `life.js`, `game.js`,
  `cycle.js`, `plan.js`, `cat.js`. No `document` and no `window` at the
  top of a module. T084 checks it.
- **A web page walks only your own Smiski itself,** while the stick is
  held. Everything else on a web page comes from the Mini. T085 checks it.
- **What the Mini's town costs (built, T086).**
  `.venv/bin/python tools/island_town_cost.py` runs
  `node design/village/town_sim.mjs --seed 7` for 30 s as the Mini does:
  two players in the island's message every 5 s, and one Smiski walked by
  a report every 0.12 s. It prints three numbers and exits 1 when one is
  over its limit (`LIMITS` in the tool; `--cpu`, `--memory`, `--bytes`
  set one for a run). First runs on this laptop, 2026-10-08:

  | Number | First runs | Limit |
  |---|---|---|
  | `cpu`: share of one core, start included | 0.057, 0.041 | 0.12 |
  | `memory`: most memory held, MB | 73.3, 73.2 | 100 |
  | `bytes`: written a second, KB (each page gets this) | 11.9, 12.1 | 16 |

  The Mini is slower than this laptop, so its share of a core is higher.
  A change to `life.js`, `mirror.js` or `town_sim.mjs` runs this check.
  Test: `tests/test_island_town_cost.py` (a 3 s run, and a limit set below
  the number fails).

| Route | Answers |
|---|---|
| `GET /island/town` | `text/event-stream`, one `data: <picture line>` per event, until the town stops. A player only; a guest or stranger gets the door's answer. A page that just came in starts at the next whole picture. |

### 2026-10-08 evening: game hands and the sun in the picture (N005)

Chris: "the screen needs to react instantly to my swipe, on the phone and
in browser i want it to feel like PUBG mobile level of control", and "also
there is a sun glitch". Built by hand and live on the Mini in `866f11b`
(the same work is `13ed25e` on this branch). Tested so far only by
`TheHands` in `tests/test_island_web.py`, which reads the code for names,
not what the camera does. T087 to T090 add checks that do.

**Proved (T087).** `tests/test_island_web.py` `run_orbit` runs the real
`orbit.js` in Node, beside the real `plan.js` and `close.js`, with a small
three.js of its own (`THREE_STUB`: a camera with real sums for `lookAt` and
`project`, nothing drawn). After `look(30, 0)` the turn is 30 degrees on at
once and still 30 after one step; after `zoom(2)` the zoom is 2; a
`push(30, 0)` moves 0.01 degrees in the first step and is there within 3 s.
A copy of `orbit.js` whose `look` or `zoom` sets only the goal fails it.
T088 can add its `ride` steps to `ORBIT_RUN` the same way.

The web page and the TV now move the camera in two different ways:

| | Web page (`Frame.web`) | TV |
|---|---|---|
| A finger or the remote's pad | `view.look(turn, tilt)` and `view.zoom(times)`: the camera moves in the same frame, as far as the finger moved | `view.push` and `view.set`: a goal the camera glides after (`EASE`) |
| The stick walks your Smiski | `view.ride(spot)`: behind the Smiski, turned only by the hand | `view.follow` (`close.js` `FOLLOW`), as before |
| Back to the circle | 30 s after the last push or look (`RIDE.idle`) | 8 s after the last push |
| Frames a second | as many as the screen shows, up to 120 | 30 |
| The sun and the moon | in the 3D picture (`cycle.js` `makeBodies`, on `ink.js`'s GLOW layer) | page discs, as before |

How it works:

- **The whole screen takes the hands** (`app.js`). A thumb that lands on
  the lower left (left of 45% across, below 35% down) is the stick, where
  it lands. Any other finger, or the mouse, turns the view: 300 degrees
  across the long side of the screen, and down as it is drawn down. Two
  fingers pinch (`view.zoom(after / before)`). The wheel zooms. `app.js`
  never calls `view.push`; `TheHands` checks that.
- **The game camera** (`orbit.js` `ride`, numbers in `RIDE`). It flies
  down behind the Smiski in 0.45 s, 16 units back on a wide screen and
  further on a tall phone, at a tilt of 26 (12 to 78 by hand). A pinch
  takes it from 6 to 48 units. While it rides, `push` turns into `look`
  and `zoom`. `theme.html` `follow()` picks `ride` or `follow` by
  `Frame.web`.
- **A held stick follows the camera** (`app.js`). The walk goes the way
  the drawn camera faces (`game.js` `steerWay`), so when the camera turns
  more than 1 degree with the stick held, the page sends the same push
  again. It reads the turn from `view.camera.matrixWorld`, because that is
  the camera `steerWay` reads.
- **The sun and the moon in the picture** (`cycle.js` `makeBodies`). Each
  is a flat square drawn at the far end of the depth (0.99999), with
  `depthWrite: false` and `renderOrder: -5`, so a cloud, a hill or the
  lighthouse in front covers it. It is cut at the line where the sea meets
  the sky. Low in the sky the sun is warmer. The TV page has no bodies
  (`bodies` is `null` unless `Frame.web`).

What a builder must know (Chris's note):

- **Keep `push` and `set` (the glide) for the TV remote.** Do not move the
  web page back to them, and do not give the TV `look` or `ride`.
- **The TV keeps `close.js` `FOLLOW`** for a walking Smiski. A fix to the
  web's camera goes in `ride`, and a fix to the TV's in `follow`.
- **A new thing in the sky must not write depth beyond the clouds,** or
  the sun shows through it. Give it `depthWrite: false`, or draw it nearer
  than the clouds.
- **The ride camera turns only by the hand.** So F025 (a tree in front of
  your Smiski) brings the camera closer past the tree, and never turns it
  by itself. That is the loop's reading of "turned only by the hand"; it
  is in "For Chris".

### 2026-10-07: TJ is a small cat up close and a giant cat far out at sea

Chris, in his own words: "island cat is gonna be TJ like my actual cat (i
want him to be a big cat in the distance and also like a turtle spirit
kinda in avatar". He chose: the everyday small cat in the square stays, and
far out at sea lies a giant TJ, old and calm. Your Smiski slowly works out
they are the same cat. Photos of his real cat are in
`design/village/story/tj/`.

What this changes (FS002 planned it; FS002b to FS002e build it):

- **The far hill.** Past the lighthouse, out at sea, lies a hill shaped like
  a sleeping cat, with a shell like a turtle's on its back and a few trees
  on the shell. It has TJ's marks: white, a black cap on the head, one black
  patch on the back that the shell grows from, and a bushy black tail that
  lies in the water. The town calls it the far hill.
- **Still on most days.** On 7 story days it does one small slow thing:
  an ear turns, one eye opens and blinks, the tail moves, or (day 180 only)
  it lifts its head. On days 162 to 166 it is gone from the sea, while the
  small TJ is lost. It is back on day 167, when the news says so.
- **The rules say which.** `plan.json` holds a `hill` field on those days
  (see `plan.json` below), `island.tv()` puts it in the TV's message as
  `hill`, and the TV page draws what it says. The page holds no list of
  days.
- **Cheap.** A handful of shapes, built once. No work at all while it is
  still. A move runs a few seconds about every two minutes, only on its day.
- **Choice made without Chris:** his note says the hill is gone "on the
  days of week 24". The words of week 24 (already written) say it is back
  at dawn on day 167, so it is gone on days 162 to 166 only. The story's
  words win, because they are what the player reads.

## The island app on the TV (T071 to T077 built)

The island opens the way a game opens (`design/GAMES.md`). Read that file
first. The parts below follow it, and say where the island differs.

**Opening it** (built, T071). The remote's Home has an **Island** button
next to Games (`#open-island` in `web/remote.html`, `data-only="bedroom"`).
`server.py` (`_serve_remote`) cuts it out of the page, between its
`<!--island-->` marks, for a guest's locked copy and for anyone
`ISLAND_PLAYERS` does not name. A tap sends `{"type": "game", "id":
"island"}`. The island is not a sixth game: the five-game lists of
GAMES.md stay five, so the TV's list of games and the living room (which
waits for C001) do not change. Instead `homectl/tvos.py` keeps
`ISLAND = {"island": "Island"}` and `OPENS = GAMES | ISLAND`, and every
place that takes or names a game press reads `OPENS`: `validate`,
`game_at`, the status's `title`, and `activity.OPENS`, so the record of
presses names it `game:island`. The status says `game: "island"` while it
is up, so the phone shows the game pad until T072 gives it its own face.
Home on the remote closes it, as for any app. Checked by
`tests/test_island_app.py`.

**The page** (built, T071). `/games/island` serves
`livingroom/public/games/island.html` (`_game_file` in `server.py`).
`build_theme.py` writes it with `APP = True`, from the same `PARTS` as
theme 78, as three files: `island.html` (no inline code), `island.css` (the
theme's style and a 1920 by 1080 stage) and `island.js` (`design/village/
app.js`, then the theme's script). `app.js` stands in for the screensaver's
`frame.js`: a stage scaled to the screen and a loop that rests while the
page is hidden, with no clock, no news cards and no screensaver messages.
The `{island: ...}` and `{orbit: ...}` messages of the theme still work.
The page is served with `ISLAND_CSP`: `GAME_CSP` with
`https://cdnjs.cloudflare.com` added to `script-src` only. It connects to
nothing. Theme 78 is built as before. The built files are kept in git:
run `python3 design/village/build_theme.py` after a change to any part and
commit them with it.

**Which TV.** The bedroom first: the Mini holds the saved island and serves
its own TV. The living room's page is the same file on the P3, and the P3
gets it by hand (C001). Its state comes from the Mini through the room's
door, the same way the phone's presses for the living room pass through the
Mini today (C002, built to that answer).

- **Built 2026-10-07 (Chris: "Deploy again for both").** The P3 has a door
  of its own, a second copy of the bedroom's: `validateIsland` and
  `IslandDoor` in `livingroom/server.mjs`. It serves the page at
  `/games/island`, keeps the newest look, fly, steer and let go, and sends
  at most ten messages a second into the page (`island()` in
  `livingroom/browser.mjs`). Its tests are `livingroom/test/island.test.mjs`
  (`cd livingroom && node --test test/island.test.mjs`).
- **The saved island reaches the P3 as one more press**, `{"type": "island",
  "state": {...}}`, sent by the Mini when the island opens there and after
  each change on the phone page (`_living_island_push` in `server.py`). A
  phone may never send `state`, and a person the island is not open to may
  not open or press it (`_island_refused`). The tests are
  `tests/test_island_in_the_living_room.py`. A dev run sends nothing to
  the P3 (`devmode.faking("tv")`): its island is `island.dev.json`, and the
  Mini has the gateway file, so a test there would reach the real TV.
- **The Island button** shows in a room whose TV says it has the island
  (`data-needs="island"` in `web/remote.html`, feature `island` in each
  room's status).
- **A new key goes in both doors.** A press added to `validate_island` in
  `homectl/tvos.py` (T031c's `press`) is added to `validateIsland` and to
  `IslandDoor` in `livingroom/server.mjs` too, with a test on each side, or
  the living room's button does nothing.

**The message door.** A press from the phone is a tap that cannot be held.
A drag, a pinch and the stick are a stream of small moves, sent as presses
of one new type, in the closed list of `homectl/tvos.py`:

```json
{"type": "island", "look": {"turn": 0.4, "tilt": 30, "zoom": 1.5}}
{"type": "island", "fly": "c4"}
{"type": "island", "steer": {"x": 0.3, "y": -1}}
{"type": "island", "let_go": true}
```

- **Checked (T073).** `tvos.validate_island` takes exactly one of the
  keys (and `press`, below) and drops any other key. `look` keeps only `turn` (-360 to 360),
  `tilt` (-90 to 90) and `zoom` (0.25 to 4), at least one of them, and
  `drag` when it is there (T030b, below). `fly` is
  a short name (`[a-z0-9_-]`, 1 to 24 letters). `steer` needs both `x` and
  `y`, each -1 to 1. `let_go` must be `true`. A bool is never a number.
- **The button (T031c, the door's part, built).** `{"type": "island",
  "press": true}` is a fifth press: `press` must be `true`. Each door
  (`IslandDoor` in `homectl/tvos.py`, and `validateIsland` and
  `IslandDoor` in `livingroom/server.mjs`) keeps it a slot of its own,
  `"press": {"n": 43, "who": "owner"}`. The page counts it (`MOVES` in
  `game.js`, so a repeat does nothing) and hands it to the town
  (T031c2, "The press on the TV", below). On the phone it is Do
  (`#island-do` in `web/remote.html`, T031c3), between the stick and
  Today: one `send` a tap through `onPress`, never repeated while held.
  `tools/remote_rpa.mjs --only games` taps it once and three times at
  390, 375 and 320 wide. Checked by
  `tests.test_island_messages` (`TheButton`) and
  `livingroom/test/island.test.mjs`.
  The record of presses names every island press `island`, with no numbers
  and no place.
- **The phone (built, T073b).** A drag on `#island-pad` (`web/remote.js`)
  sends `{"type": "island", "look": {"turn", "tilt"}}` through the
  remote's own `send`. It holds the newest look and sends one each
  `ISLAND_GAP` (110 ms, so a late timer never makes 11 in a second). Lifting
  the finger sends the last look, then `{"let_go": true}`. Checked by
  `tools/remote_rpa.mjs --only games` (a finger that moves for 4 s: at most
  10 looks in any second, the last look and then let go).
- **The stick (built, T031b).** `#island-stick`, left of Today under the
  pad, 104 px wide (72 px on a phone under 640 px high, so the pad keeps
  160 px). The thumb's place from the middle becomes
  `{"type": "island", "steer": {"x": 1, "y": -0.02}}`: right and down are
  plus, the push is cut to the rim, two decimals. It shares the pad's
  `ISLAND_GAP` timer, so at most one steer and one look leave per gap.
  Lifting the thumb sends the last steer, then `{"let_go": true}`, and the
  knob slides home. The stick is a sibling of the pad, not inside it, so
  its touches never reach the drag, the pinch or the map. Checked by
  `tools/remote_rpa.mjs --only games` (four pushes at 390, 375 and 320
  wide: the last steer points the right way, at most 10 a second, let go
  last, and no look or fly). The TV walks your Smiski with it (T031, below).
- **A look is a change (built, T030b).** The phone sends each look as the
  change since the drag began, with the drag's number:
  `{"type": "island", "look": {"turn": 11.1, "tilt": -3.6, "zoom": 1, "drag": 830485297}}`.
  `turn` and `tilt` are degrees to add, `zoom` is times closer. A drag
  starts when the first finger lands, at no change and a new random
  `drag` (1 to 2^31 - 1, so a reloaded phone never repeats one). The door
  keeps `drag` and refuses one that is not a whole number in that range.
  The TV page (`game.js` `lookFrom`, used in `theme.html`) notes where its
  camera is at the first look of a new drag and adds the change to that,
  so a drag starts from where the camera was circling and never jumps. A
  look with no `drag` is a place, as before. Checked by
  `tests.test_island_messages` (a drag after the camera circled to 137
  degrees moves it by the drag only) and by `remote_rpa.mjs` (the first
  look is small, one drag has one number, the next touch a new one).
- **The delay (measured 2026-10-07, this laptop).** The phone holds a look
  at most 110 ms. The room's door hands the page a look 0.16 ms (median,
  worst 0.37 ms) after the press reaches it, when its last message left
  over 0.1 s before; otherwise it waits out that 0.1 s. The TV page draws
  the moved camera 12 ms (median, worst 15 ms) after the message. So a
  drag shows on the TV within about 230 ms at worst, plus the network.
- **A touch is timed (built, T077).** The TV page notes when it took each
  message: `window.island.took` (`design/village/app.js`), the last 100,
  each `{at, n, to}`, where `at` is the clock's time in ms
  (`performance.timeOrigin + performance.now()`), `n` holds the counters
  of the slots in the message (`{"fly": 12, "look": 11}`) and `to` is the
  fly's place. `tools/island_touch.mjs` runs the whole chain in the pretend
  room (`gameloop/serve.sh start` first): the phone page at 375 wide taps a
  place on the map and drags the pad, 30 of each, the real server takes
  each press through `IslandDoor` onto the stage, and the tool stands in
  for BurseStage: it waits on `/tv/state` and runs `window.island.take` in
  the TV page for each `island` act. A touch's time is from the phone's
  `pointerdown` to the TV page taking the first message with a new counter
  in that slot. Bar: half under 60 ms, 95% under 120 ms; it exits 1 above
  that, or when a touch never arrives in 2 s. `--script other.js` runs a
  scratch `island.js` on the TV page, `--port` and `--taps` change the
  room and the count. Measured 2026-10-07, this laptop: middle 12 ms, 95%
  at 75 ms, worst 126 ms. The network to the real TV is not in it.
- **Pinch (built, T030).** Two fingers on the pad change only `zoom`:
  the zoom when they landed times how far they spread, held to the door's
  range (0.25 to 4); the TV holds its camera to 0.7 to 3.5. The finger that stays when one lifts drags on from
  where it is. Let go goes when the last finger lifts. The TV holds a look
  8 seconds (`orbit.js` `hold`), and the last look leaves at most 110 ms
  before let go, so the camera circles again about 8 seconds after let go.
  Checked by `tools/remote_rpa.mjs --only games` (two fingers from 80 px
  apart to 240: zoom 3, the turn unchanged, then let go).
- **View (built 2026-10-10, Chris: "a control mode where i can zoom in and
  rotate around the island to view it just like on the website").** Two
  parts. On the TV, the camera stays where a drag or a pinch put it for
  five minutes (`VIEW_HOLD` and `holdFor` in `game.js`, passed to
  `view.set` as `hold` in `theme.html`); before, it went back to its
  circle after 8 seconds. A look with no `drag` is a place and still holds
  8 seconds. On the phone, the island face has a View key in the row
  (`#island-mode`): the stick and Do go, the pad is taller, and the key
  reads Play. Reset (`#island-reset`, shown in View) sends
  `{"type": "island", "look": {"zoom": 1}}`, a place, so the TV goes back
  out and circles again. The phone keeps the mode (`localStorage`
  `island-view`). The map stays on the pad in View: a tap on a place flies
  there, which is the way to see one place close. No new key in either
  door. Checked by `tests/test_island_view_mode.py` (the real `orbit.js`
  holds the view 280 s and lets go by 400 s) and `tools/remote_rpa.mjs
  --only games`.
- **A drag from the phone goes straight there (built 2026-10-10, Chris:
  "the pinch and the view is not as snappy as it is in the web browser").**
  The glide (`EASE`) gains speed slowly: one second into a quarter turn
  with a pinch to 3 times, the camera was 70 degrees behind and at 1.3
  times, and it needed 1.6 seconds more. `theme.html` now gives a look
  with a `drag` to `view.set` with `quick: true`, and `orbit.js` (`QUICK`)
  moves the camera in a straight line from where it is to that look, in
  the time between the last two looks (0.05 to 0.16 s, 0.09 for the first
  of a drag). Measured the same way: 6 degrees behind, at 2.8 times, there
  0.07 s after the last look, every frame the same size of step, and no
  slide after the finger stops. A look with no `drag`, the TV remote's
  `push` and the way back to the circle keep the glide. What is left of
  the delay is not the camera: how often the phone sends, how often the
  room's door passes a message on, and the network.
- **20 a second (built 2026-10-10, Chris: "raise the send rate to 20 times
  a second").** Every "10 a second" and "100 ms" above is now 20 and 50:
  `ISLAND_GAP` in `web/remote.js` is 55 ms, `IslandDoor.GAP` in
  `homectl/tvos.py` is 0.05 s, and the P3's `IslandDoor` in
  `livingroom/server.mjs` has `gap=50`. Looks, the stick and Do share it.
  The phone sends one request at a time (`flush` in `web/remote.js`), so
  through the public address, where a request takes 100 to 260 ms, the
  rate is the network's and not this number. On the home Wi-Fi line
  (Settings, Connection reads "Wi-Fi") the full 20 arrive.
- **The slots (built, T073b).** `tvos.IslandDoor` on the room's machine
  keeps one slot each for `look`, `fly`, `steer` and `let_go`, not a queue.
  Each press takes the next counter `n` (one counter for all four). It sends
  the page at most one message each `IslandDoor.GAP` (0.1 s), with every
  filled slot and the saved island in it, and the last press always goes.
  `Remote.run` puts an island press in the door only while the island is
  the app on the TV ("Open the island first." otherwise). A message looks
  like this:

  ```json
  {"island": {"v": 1, "smiskis": [{"id": "owner", "name": "Pip", "body": 17, "house": 7,
                                   "wear": [], "state": "home", "to": "h7"}],
              "look": {"n": 41, "turn": 11.1, "tilt": 26.4},
              "fly": {"n": 12, "to": "c4"},
              "steer": {"n": 40, "who": "owner", "x": 0.3, "y": -1},
              "let_go": {"n": 42}}}
  ```

- **The delivery (built, T073b).** `server.py` `_tvos_island` is the hand
  `Hands.island`: it puts `{"do": "island", "msg": msg}` on the stage, one
  way. `tvos/bridge.js` (`PANEL.island`) hands it to the app's page as a
  script, `window.island.take(msg)`, on the same native call a `media`
  press uses (`panelMedia`, id 0, so nothing waits). In the page,
  `design/village/app.js` makes `window.island.take` a window message, so
  the theme's own listener reads it, and the app and the screensaver read
  one shape.
- **Newest wins in the page (built, T073b).** `game.js` `makeGame(life,
  on)` acts on `look`, `fly`, `steer` or `let_go` only when its `n` is
  larger than the last one it acted on, so a late message never undoes a
  newer one, and the same slot sent again does nothing. `theme.html` gives
  it `look` (to `view.set`) and `fly` (T029, below). `steer` and
  `let_go` walk your Smiski (T031, below). After a look, `orbit.js`
  holds the view 8 seconds, then the camera circles again.
- **A fly (built, T029, the TV's part).** `{"fly": {"n": 12, "to": "c4"}}`
  flies the TV's camera to the node `c4` of `NODES` in `plan.js`.
  `game.flyTo(to)` makes the node a spot on the ground (`[x, high, z]`), or
  null for a name the island does not have, which does nothing. The page
  calls `view.fly(spot)` in `orbit.js`, which runs the close camera's
  flight (`close.js`) with the numbers `PLACE` instead of `CLOSE`: 34
  units off and 34 degrees down. It takes 1.8 seconds to get there, stays
  20 seconds, and takes 1.8 seconds back to the circle. So it keeps out of the ground and the houses
  the same way Find does. A new fly or Find while one flies sets off from
  where the camera is (`makeClose(spot, o, from)`), so a second tap never
  jumps the view back to the circle. Checked by
  `tests.test_island_fly`; a film of five flights is
  `shots/tv-map-fly.jpg` (the circle, the square, the pier end, the tower,
  the mountain top, the lighthouse). The phone's map is T029b.
- **Steering on the TV (built, T031, the TV's part).** A new `steer`
  walks the player's Smiski whose `id` is `who`. `game.steerWay(push,
  ahead)` turns the stick into a way on the ground: up on the stick is
  where the camera looks (`ahead`, from `theme.html`'s camera, flat on the
  ground), right is to the camera's right, and the push keeps its length
  (at most 1). `game.js` hands it to `life.steer(body, [x, z])` after the
  message's Smiskis are placed, so the first message may carry both. A
  newer `let_go` hands it `null`. In `life.js`, `steer` takes only a
  player's Smiski that is out (not in its house, not on the ferry). It
  leaves what it did (off a seat with its hop) and its plan becomes one
  `steer` step that never ends. One still on its walk out of a door (a
  `walk` step with `door`, as when an order wakes it at night) finishes
  that walk first, then steers (F014: steered from inside the walls, every
  way was a house, and it did not move at night). That step walks at the walk's speed times
  the push, with the walk's legs; a push under `STEER.dead` (0.15) stands
  still. Each step it tests the way from its feet to `STEER.reach` (0.3)
  past the step with `wayWrong` in `plan.js`, the same test
  `map_check.mjs` uses for the ways: the sea, the stream, a house, a thing
  that stands, a field, and a wall (the ground jumps more than `STAIR`,
  0.26, in 0.04). Where the whole way is wrong it tries only its part along
  x, then along z, so a push at a slant slides along a wall and a push
  straight at it stops. Standing somewhere `wrongAt` calls wrong (a rim
  seat, the pier's end), any way nearer its nearest point is fine. After
  let go it stands where it is until the game gives a new order; the same
  order again changes nothing (`drive`), and a new one walks on from the
  nearest point. A push with no news for `STEER.most` (30 s) is let go.
- **The press on the TV (built, T031c2).** A new `press` hands the
  player's body to `life.press(body)` after the message's Smiskis are
  placed and after the stick. In `life.js` the press picks the nearest
  thing within its reach in `PRESS`: another Smiski that is out and not on
  a board (`hi`, 1.6), a free seat whose pose is `perch` or `sit` (`sit`,
  3), TJ (`pat`, 3), or the ball (`kick`, 3). For `hi` it turns and waves for `PRESS.wave`
  (1.6 s), and the other one, if it is town folk with no order, stops,
  turns and waves back. For `sit` it walks to the seat and sits
  `PRESS.seconds` (20 s). For `pat` it walks to a spot 1.9 from the
  fountain's middle on TJ's side, faces him, crouches with one hand on his
  back for `PRESS.pat` (3 s, the `pat` pose in `smiski.js` and its pack
  in `PACKS`, F007), then stands and waves bye. A new pose needs both: a
  pose `show` names must be a key of `PACKS`, or the TV has no figure for
  it (the press test checks this). A steered
  Smiski then waits for the stick again (a `steer` step at the end of its
  plan); one with an order goes back to it. Nothing in reach: the press
  does nothing (`press` gives null). Checked by `tests.test_island_press_tv`.
- **The ball in the park (built, T031c2b).** `life.ball` is
  `{x, z, vx, vz, spin, ax, az}`, and `BALL` in `life.js` holds its rules:
  it starts at `BALL.at` ([-2.4, 6.2], the small lawn east of the pond),
  never rolls more than `BALL.room` (2.6) from there, has radius `BALL.r`
  (0.15), leaves a kick at `BALL.kick` (3.2 a second), and loses
  `BALL.slow` (1.3) of its speed each second, so a kick stops in about 3
  seconds and 2 to 2.5 away. It bounces back at half speed off the sea,
  a house, a thing, the pond or the stream (`wrongAt`) and off the edge of
  its room. A `kick` press walks the Smiski to a spot 0.3 behind the ball
  on its own side (straight over the lawn when `wayWrong` finds the way
  clear, by the paths if not), faces the ball, and kicks it straight on;
  then it stands 1 s and waits for the stick or goes back to its order.
  The kick is a `call` step that does nothing if the plan was thrown away
  or the ball is more than 0.6 off. `folk.js` (`makeBall`) draws it half
  blue, half white, turning as it rolls, with a soft shadow: three draws a frame,
  and no other work while it lies still. After `BALL.wait` (120 s) lying
  still away from home, it rolls straight back to `BALL.at` at
  `BALL.back` (0.5 a second), turning as it goes, unless `wayWrong` finds
  something in the way; then it waits another 120 s (F008). A kick on the
  way home stops the trip. Picture: `shots/press-kick.jpg`.
  The 50 keep their own lives; they walk round it, it does not walk round
  them. Checked by `tests.test_island_steer` (straight at the sea from the
  pier's end, at a house, at a wall: it walks, never stands anywhere
  wrong, stops, the thing is right ahead, the 50 keep walking, and it
  stands still after let go), by `life_check.mjs` (a steered walk eight
  ways from the square, through `watchWalks`) and by `frame_check.mjs` (the
  stick turns while the camera drags). `shots/tv-steer.jpg`: Pip at the
  fountain, Pip walked right for 4 s, Pip after let go. The phone's
  button is T031c.
- **The camera follows the steered one (built, T031d).** While the stick
  pushes, the TV's camera flies down to your Smiski in 1.5 s and follows
  it at Find's distance, and flies back to its circle 8 s after the last
  push. `game.steering()` is the body the stick pushes now, or null (after
  let go, or 30 s with no news). After each message `theme.html`'s
  `follow()` calls `view.follow(spot, wait)`, with `wait` "is it still
  pushed". `orbit.js` keeps a follow that is on, and starts a new one from
  where the camera is (a Find, a fly or a drag gives way to it).
  `close.js` `FOLLOW` holds the numbers: `stay` 8 and `after` 8, so the
  stay's clock stops while `wait()` is true; `renew` puts the clock back to
  the start of the 8 s on a new push. A steered Smiski starts and stops at
  once, so with `smooth` the aim and tilt glide after it (`glide`, rate 10,
  at most 20 units and 150 degrees a second each second) instead of
  holding it fast. Checked by `tests.test_island_follow`: across the square
  the Smiski stays in the middle third of the picture (worst 0.26), no
  frame's move is over 3 times the one before (worst 2.6, the ease of the
  way back), it flies back 8 s after let go, and a push during the 8 s
  starts them again. Measured on the built app page in a hidden Chrome
  (2026-10-08): a push to the first step takes 17 to 26 ms, one or two
  frames. `shots/tv-follow.jpg`: Pip close while steered past the bridge.
  The follow looks down at most `FOLLOW.steep` (60) degrees (F011). When a
  house blocks the view at that tilt, it turns round to a clear side
  (`closeAt` tries no tilt over `steep`) instead of climbing to 80 and
  looking straight down on a green dot. A Find keeps no `steep`, so it may
  still go to 80. Checked by `tests.test_island_follow`: steered round in a
  circle at c5 for 8 s, the tilt stays at most 63 (61.2 today; it was 81.5)
  and the line to Pip is clear in at least 95% of the close frames (100%).
  `shots/tv-follow-side.jpg`: Pip steered at c5, seen whole from the side.
  In a lane between houses, as at Pip's own door (house 7), no calm turn
  sees it: the clear sides are 15 to 60 degrees wide and swing round as it
  walks, and only a 160 degree a second whip pan kept up (F013). So
  `close.js` `inTheWay(pose)` names the houses (indexes into `HOUSES`)
  that stand on the line from the camera to the Smiski, for the page to
  fade (F015). `clear(pose, pad,
  skip)` and `inside(pt, pad, skip)` leave out the BLOCKS indexes in
  `skip`. At house 7's door, steered round for 8 s: clear 37% of the close
  frames, and 100% with houses 5 and 6 left out; at c4 and c5 nothing is
  named. One call costs at most 0.1 ms in node.
- **The last way is outside every block (built, FD005).** When no side
  round a Smiski is clear, `closeAt` ends with `lastWay`: from above at
  the steepest tilt (80, or `steep`), the turn nearest to the one asked
  whose eye is outside every block and above the ground, and, if every
  turn at 14 away is inside something, further off in steps of 2 up to 28.
  Before this it took the turn asked at 14 away with no check, and in the
  city that point can be inside the tall tower (a Smiski in the plaza) or
  the 18 floor glass building (one on the city's beach), which the town,
  with nothing that tall, never showed. `tests.test_island_last_way` rings
  a spot at the tower's foot, one on the city's beach and one in the
  square with 24 posts so no side is clear, and from 12 turns each sees
  the camera outside every block, at tilt 66 or more and at most 28 away.
- **A house in the way fades (built, F015b).** Each frame while the camera
  is close (Find or the stick), `fadeHouses` in theme.html asks
  `view.closePose()` (orbit.js) and gives `close.inTheWay(pose)` to
  `land.userData.fade(way, dt)` (town.js). Each named house eases to
  `GONE` (0.85, town.js) in about a third of a second, and back to solid
  when it is out of the way; its door and windows (`parts[i]`, in
  `moving`) hide while it is more than half gone. On the circle nothing is
  worked out. How: `building` marks each house's group
  `userData.house = i`; `fuse` (ink.js) gives each corner `aHouse` (i + 1,
  0 for the rest) and the town's mesh one list `uGone`, kept in
  `town.userData.gone`. The shader drops a fine pattern of dots as the
  house fades, so the house stays solid to the graphics card and needs no
  sorting. The drawn look's pen line does not see the fade (it draws only
  while the camera flies). Check: `node design/village/fade_check.mjs [island.js] [- out.png]`
  walks Pip to house 7's door in a real Chrome, steers it round for 8 s
  and looks 80 times: close in 80, a house in the way 24 times, none
  late to fade after 0.3 s in the way, one still faded 0.3 s after it was
  clear. On the page before F015b it fails. `shots/tv-house-fades.jpg`:
  Pip in the lane at its door, in sight.
- **The close camera looks round trees (built, FD003).** Trees do not fade:
  the camera picks a side with no tree, or rises. town.js plants the trees
  at random and keeps them in `town.userData.trees` (`[x, z, size]`); the
  page hands them to `close.plant(list)` once, and `close.TREES` holds them
  as round boxes (0.95 of the size across, 2 of the size high). `clear`
  then also fails a line that passes through leaves, up to half a unit
  from the Smiski's middle, so `closeAt` and the rise in `makeClose` see
  round a tree as round a house. Only trees within the camera's distance
  of the Smiski are tried. Before `plant`, TREES is empty and nothing
  changes. Check: `node design/village/tree_check.mjs [island.js] [- out.png]`
  walks Pip to `t2`, asks for a Find, and looks 25 times after the flight
  (`close.treeInTheWay(pose)`, which is true only when the trees and not
  a house block the line): a tree in the way in at most 2. With the
  `plant` line taken out of the built page it fails 25 of 25; with it,
  0. `shots/tv-find-no-tree.jpg`: Pip whole, beside the tree.
- **A drag after a fly (built, F005).** A look or a push while a flight
  flies or stays turns the camera round the point it was looking at, at
  the distance it had (`close.js` `round(at, focus)`; zoom divides the
  distance). Where that would put it in the ground or a house, it goes up
  over it. Eight seconds after the last look it flies back to the circle
  in 1.8 seconds (`makeBack`), from where it is, and the circle carries on
  at the turn the hand left. While a flight is on, `view.at` says where the
  flight has the camera (zoom 1), so `lookFrom` starts a drag there, and
  the circle's own place waits in `rest`; the sea's haze and the sky keep
  the circle's numbers, as before. A drag during a Find turns round the
  spot the Smiski stood on when the hand came, and its line goes. Checked
  by `tests.test_island_fly` (30 degrees round the square, no frame's
  move over 3 times the one before, never in the ground or a house, and
  back on the circle); `shots/tv-map-drag.jpg` is the square, the square
  turned 30 degrees, and the circle again.
- **The phone's map (built, T029b).** The island face of the remote draws
  the island from above on its pad: the shore, the pier, and eight places
  (Peak `o2`, Tower `x2`, Square `qs`, Pond `pc`, Skate `k6`, Mill `wm2`,
  Light `t2`, Pier `j3`). The numbers come from `plan.js` through
  `design/village/phone_map.mjs`, which writes `web/island-map.js`
  (`window.ISLAND_MAP = {box, shore, pier, places, nodes}`; x left to right, z
  from the back to the pier). Run it after a change to `plan.js` or to its
  list of places; `tests.test_island_map` fails when the file in git is
  not what it writes. The server serves it as a remote asset
  (`REMOTE_ASSETS`), not under `/island-art/`. The pad takes every touch:
  a finger that lands and lifts within 10 px, 28 px or nearer to a place's
  dot, sends `{"type": "island", "fly": "<node>"}` and no `let_go`; the dot
  turns yellow. Anything else is a drag, as before. Checked at 390, 375 and
  320 wide by `node tools/remote_rpa.mjs --only games` (five real taps,
  five flies with the right nodes).
- **Your Smiski's dot (built, T029c).** While the island face is up, the
  remote reads `GET /island/state` at once and then every 10 seconds
  (`ISLAND_READ` in `web/remote.js`), and never while another face is up.
  It draws a green dot with the Smiski's name at `ISLAND_MAP.nodes[smiski.where]`.
  `nodes` holds every point of the walks (`NODES` in `plan.js`, `h1` to
  `h22` among them), so any `where` the rules give has a place on the map;
  `tests.test_island_map` checks each house and each place of the story.
  On the ferry, or with no Smiski, there is no dot. The dot shows where the
  Smiski is going (`where`), not each step of its walk. A read that fails
  leaves the dot where it was. `remote_rpa.mjs --only games` answers
  `/island/state` itself: the Square, then the Pier, and the dot follows.
- **The saved island (built, T073b).** `island.tv(isl, now)` in
  `homectl/island.py` makes `{"v": 1, "smiskis": [...]}`: each player's
  `id`, `name`, `body`, `house`, `wear`, `state` and `to` (its `where`).
  The name is the only typed text in it. It works on a copy. `server.py`
  `_island_tv_push` puts it in the door when the island opens
  (`_tvos_game("island")`) and after each `POST /island/act` while the
  island is up. The page asks for nothing by itself. FD002 added `named`
  and `weather` to this same function; `scene` is not in it yet.
- Checked by `tests/test_island_messages.py`: 30 looks in a second send 10
  at most and the newest last; each slot keeps its own newest; the page
  (in node) acts on counters 1, 2, 5, 9, 30 of 1, 2, 5, 3, 4, 5, 9, 7, 30,
  12; the saved island's message holds no typed text but the name.

**The controller, as built (T072).** `faceNow()` in `web/remote.js` answers
`island` when the status says `game: "island"`. The face (`data-face="island"`
in `web/remote.html`, above the game face) holds `#island-pad`, an empty pad
that sends a look while a finger drags on it (T073b), and **Today**. Home is the dock's own key.
Today opens `#island-sheet`, which lays `/island` (the built
`web/island.html`) in an iframe over the whole remote, with a **Back**
button. The sheet sits after the bar, outside `#faces`: `paintFace` hides
every child of `#faces` that is not the face it wants, so a sheet inside it
closed on the next read of the TV. The remote has one look (dark); it has
no light mode. Checked by `node tools/remote_rpa.mjs --only games` at 390,
375 and 320 wide.

**The controller.** While the status says `game: "island"`, the remote shows
the face `island` (`web/remote.js`, as `game` shows the game pad). On it: a
pad you drag to turn the island and pinch to come closer, a small map of the
island made from `plan.js` (tap a place and the view flies there), the stick
and one button for your Smiski (T031), and a **Today** tab that opens the
built `web/island.html`.

**Smooth, in numbers** (each has its item, T074 to T077):

| What | The number to meet | Item |
|---|---|---|
| The camera eases and never jumps | In a film of frames, no frame's camera move is more than 3 times the one before it; a fly takes 0.8 to 2 s, and starts and ends slow | T074 built; the fly's time and ease: T074b built |
| A walk looks smooth | No Smiski moves more than 0.4 in one frame while it is in sight; a walker's speed is within 15% of the speed its steps show | T075 built; every gait's stride held to a band of the drawn legs (FT003, FT003b) |
| The frame rate holds | Frame work 8 ms at most (`bench.sh`), and 95% of frames 20 ms apart or less, with 50 walking and the camera moving | T076 built: 95% within 1.2 beats, since the page draws 30 a second (steering joined with T031) |
| A touch reaches the TV fast | From a tap on the phone page to the TV page's answer, on this laptop: half under 60 ms, 95% under 120 ms | T077 |

**The camera eases (built, T074).** A look, a pinch or a hand on the
laptop never moves the TV's camera itself. `view.set` and `view.push` in
`orbit.js` move `view.goal`; each frame the camera (`view.at`) follows the
goal with `follow()`, which speeds up and slows down by at most `EASE.turn`
(45) degrees a second each second round and down, and `EASE.zoom` (0.6) for
closeness. The slow circle turns the goal too, so a drag that starts while
the camera circles slows the circle down and turns it the other way with no
jump. `lookFrom` starts a drag from `view.at`, where the camera is.
`view.set({..., now: true})` puts the camera there at once, for a picture.
The find's flight (`closeK` in `close.js`) eases with a curve that has no
speed and no push at both ends, so it leaves the circle and comes back to
it softly.
- **The check.** `node design/village/camera_check.mjs [page]` opens the
  built theme 78 in a hidden Chrome and films the camera at 30 frames a
  second: a circle, a drag from the phone (10 looks a second), a pinch, a
  let go (the 8 second hold, then back to the circle), and a find. No
  frame may move more than 3 times the one before it; from still, the
  frame before counts as the circle's own move (0.069 a frame). Each leg of
  the find must start and end under a tenth of its top speed. Today: worst
  2.7 times (the start of the drag), find in and out 2.5 s each, first and
  last frames 0.2% and 1% of the top speed. On the page before T074 it said
  52 times at each look of the drag; a copy with the ease turned off says
  10 and 25 times; a copy with a find that does not ease says 17 times.
- **The fly (built, T074b).** After the find, the film sends a fly to five
  places on the map (`c4`, `j3`, `x2`, `o2`, `t2`), each 3 seconds after
  the one before arrived, so four of them set off from a place, not the
  circle. The last one stays its 20 seconds and flies back. Each way in, and
  the way back, must take 0.8 to 2 s (until `closeness()` is 1, or from
  the last 1 until it is 0) and start and end under a tenth of its top
  speed. Today: 1.8 s each, first and last frames at most 0.3% of the top
  speed, the way back ends at 2%. Scratch copies fail: a fly of 0.3 s
  ("takes 0.30 s", and 21 times the frame before), a fly of 3 s ("takes
  3.03 s"), and a fly with no ease ("sets off fast", "stops hard").
- **A pinch stays out of the town (built, F010).** On the circle a pinch
  of zoom 3.5 (the most `view.set` takes) and a tilt down would put the
  camera in the ground or a house. `place()` in `orbit.js` lifts it over
  them: `lift` is extra tilt, eased toward what keeps the camera
  `LIFT.low + LIFT.pad` (5) over the ground and 2 clear of every house
  (close.js `BLOCKS`), and never less than what keeps it 3 over the ground
  and out of every house. The near clip on the circle is half the camera's
  height over the ground (1 to 20), or the ground near the camera is cut
  away as a white hole. A flight's own pose sets its near clip (`show`), as
  before. `node design/village/pinch_check.mjs [island.js] [- out.png]`
  opens the app page, pinches to the phone's most (zoom 4) from the circle
  and after drags of 90, 180 and 270 degrees, tilts down while pinched, and
  lets go. A fault: a frame with the camera `inside`, a near clip as far as
  the ground below, or a move over 3 times the one before. Today: camera at
  least 3.1 over the ground, worst move 2.0 times. Before F010 it went 0.3
  under the ground with a near clip of 20.

**A walk looks smooth (built, T075).** A walker's legs turn by the ground it
moved divided by its gait's `stride` (`GAITS`, exported from `life.js`), in
the same step that moves it, so the feet do not slide. `watchWalks(town,
who, fps)` in `life_check.mjs` watches every Smiski each step: one in sight
that moves more than 0.4 in one step is a pop, and a walker whose legs and
ground differ by more than 15% over a second is a slide. It watches the
town at 30 steps a second for the whole run, and a player's town (the
orders to walk, go to the pier, hide and go home) at 15, twice the move of
a TV frame. Today, over 600 s: the biggest move in one frame 0.17 in the
town and 0.32 in the player's town; legs and ground at most 6.8% and 14.3%
apart. The 14% cases are a walker whose legs run a little ahead for a
second at the coarse 15 steps. A copy whose legs turn 25% slow fails it; a
copy that moves a sitter by 1 now and then fails it.

The check also holds each `stride` to the drawn legs (FT003). It reads the
feet of a gait's first picture from `POSES` in `smiski.js` as text (that
file loads the three.js library, which node here does not have), takes how far apart they are
front to back, times `SIZE` (1.3), and wants `stride` over two such gaps
inside the gait's band (`BANDS` in `life_check.mjs`). Walk, lug and march:
0.85 to 1.15. Run: 1.15 to 1.6, since a run leaves the ground and reaches
further. Sweep: 0.55 to 0.9, since a sweep shuffles. Today: walk 1.06, lug
0.94, march 1.03, run 1.37, sweep 0.72 of the drawn reach (0.585 each). A
copy with the walk at 0.45 or 0.81 fails, and so does one with the run or
the sweep 30% off either way (FT003b).
Never open `baked.js` to measure a pose: it is one 3.5 MB line.

**The frame rate holds (built, T076).** `node design/village/frame_check.mjs`
opens the app page (`livingroom/public/games/island.html`) in a hidden
Chrome at 3840 by 2160 with `?probe`, so a frame's work includes the
graphics card. The page's own loop runs in real time for 31 seconds while
the check sends looks through `window.island.take`: a 6 second drag, a 3
second pinch, a let go and a find, with the 50 walking. It times each frame
the town draws (`town.frames` grows). Bar: the middle frame's work is 8 ms
at most, and 95% of frames come at most 1.2 beats after the one before.
The town draws 30 a second (`Frame.fps = 30` in `theme.html`), so a beat is
33 ms and the bar is 40 ms. The plan's "20 ms" is the same rule at 60 a
second; the island does not draw at 60, because that doubles a TV's work.
It also fails if the drag does not move the camera. Today: 1.7 to 2.7 ms of
work, 95th 4.6 to 4.8; 98 to 100% of frames on the beat. A copy with 12 ms
added to each frame fails on work; a copy that stalls 60 ms on one frame in
ten fails on the beat (91.8%). Pass another `island.js` as the argument to
check a scratch copy. While it drags, the stick steers your Smiski round
in a circle (T031); the check fails if its whole path, each tenth of a
second added up, is not over 4 (F012). A circle ends near where it began,
so the way from start to end passed or failed by luck, and a Smiski the
stick never moved still wandered 0.55 on its own, over the old bar of 0.5.
Five runs on 2026-10-08: 9.0 to 10.3. A copy of `island.js` with no
`steer` in `MOVES` walks 0.55 and fails. Today, with the stick: work 1.6
to 2.2 ms, 95th 2.4 to 3.1, 100% on the beat.

## Time, days and the seed

- **The rules never read the clock.** Every function in `island.py` that
  needs the time takes `now`, an aware `datetime` in the island's time zone
  (`America/Los_Angeles`). `server.py` passes `datetime.now().astimezone()`.
  A test passes a fixed one.
- **A day starts at 03:00.** `island.play_date(now)` is the date of
  `now - 3 hours`. So 01:30 on Tuesday still belongs to Monday.
- **The evening starts at 17:00** (`EVENING_HOUR = 17` in `island.py`). A
  pep talk given before then leaves the Smiski "out" until 17:00. A pep talk
  given after 17:00 goes straight to the evening. That is how "a day opened
  only in the evening still works".
- **The story counts days played, not days on the calendar.** A day counts
  as played when its pep talk was given. Story day 40 is the 40th day the
  player gave a pep talk.
- **The shape of a week.** Story day `d` (1 to 180) is in week
  `(d - 1) // 7 + 1`. Its place in the week is `(d - 1) % 7`: 0 is Monday's
  wish, 1 to 3 are the small moments, 4 is Friday's big moment, 5 and 6 are
  the weekend. Week 26 has five days only, so day 180 is its Friday.
- **Months follow the weeks.** GAME.md says "days 1 to 30", but a month here
  ends with its last week, so its feast falls on a weekend: months end on
  days 28, 56, 84, 112, 140 and 180. The bar's "end of month N" means these
  days. This is in `MONTH_ENDS` in `island.py`, one line to change.
- **The same seed gives the same game.** The island has one `seed`. Every
  roll comes from `random.Random(f"{seed}:{player}:{day}:{what}")`, where
  `what` names the roll ("moment", "night", "box"). Never use the module
  `random` directly, and never use `hash()`: Python salts it per process.

## The saved island

One JSON file: `var/island.json` on the Mini, `var/island.dev.json` in the
dev profile (`homectl.devmode.ACTIVE`), chosen the way `homectl/activity.py`
chooses its log. `island_store.py` writes it to a temporary file in the same
folder and renames it over the old one, under a lock, so a crash leaves the
old file whole and two requests at once both land. A file that does not
parse is moved aside to `var/island.broken-<time>.json` and reported, never
replaced in silence.

What is built (T011): `island_store.Store(path=None, clock=time.time)`.

```python
from homectl import island, island_store
store = island_store.Store()               # FILE: island.json, or island.dev.json in dev
isl = store.load()                         # None when there is no file
isl = store.update(lambda isl: island.act(isl or island.new(seed), "owner", body, now))
```

- **`update(change)`** loads, calls `change`, and saves, all under a lock
  on `var/island.lock` (threads and processes). If `change` raises
  (`island.Refused`), nothing is written. A route uses `update`, never
  `load` then `save`.
- **`save(isl)`** writes `.island-*.tmp` in the same folder, fsyncs it and
  renames it over the file.
- **A version:** `load` lifts an older island through `UPGRADES[n]` (n to
  n + 1) until it reaches `island.VERSION`. A file with no `version` is
  version 0. A newer version raises `island_store.TooNew` and leaves the
  file alone. When `island.VERSION` goes up, add its step to `UPGRADES`.
- **A broken file:** `load` moves it to `island.broken-YYYYMMDD-HHMMSS.json`
  (LA time), logs a warning with that name, sets `store.broken`, and
  answers None. The route should show `store.broken` to the owner.

A whole island, one player on day 3, after the pep talk and before the
evening:

```json
{
  "version": 1,
  "seed": 7,
  "made": "2026-10-07T09:12:00-07:00",
  "night": "2026-10-09T03:00:00-07:00",
  "weather": "rain",
  "town": {"feast": null, "arrival": false, "stalls": 3},
  "players": {
    "owner": {
      "name": "Pip",
      "house": 7,
      "body": 17,
      "joined": "2026-10-07",
      "since": "2026-10-09T09:00:00-07:00",
      "day": 3,
      "step": "out",
      "date": "2026-10-09",
      "seen": "2026-10-09",
      "away": 0,
      "state": "walk",
      "where": "c4",
      "traits": {"brave": 2, "kind": 1, "curious": 1},
      "confidence": 1,
      "needs": {"rest": 70, "food": 55, "fun": 60, "friends": 35},
      "mood": 1,
      "trust": 3,
      "hearts": {"mochi": 1, "nori": 1},
      "tones": {"brave": 2, "kind": 1, "curious": 0, "silly": 0},
      "news": {"kind": "weather", "weather": "rain"},
      "today": {"day": 3, "news": "weather", "pep": "kind", "fits": true,
                "roll": 4, "score": 9, "turn": "great", "answer": null},
      "timers": [{"kind": "walk", "to": "c4", "ends": "2026-10-09T09:40:00-07:00"}],
      "shells": 4,
      "fed": {"date": "2026-10-09", "n": 1},
      "wear": ["tee", "beanie"],
      "closet": ["tee", "beanie"],
      "gave": {"date": "2026-10-09", "to": "mochi", "item": "beanie"},
      "parcels": [{"from": "mochi", "item": "hood-sakura", "date": "2026-10-09"}],
      "got": {"date": "2026-10-09", "items": [{"from": "Nori", "item": "tee", "new": true, "back": 0}]},
      "charms": [],
      "log": [
        {"day": 1, "pep": "brave", "turn": "ok", "answer": "comfort"},
        {"day": 2, "pep": "brave", "turn": "great", "answer": "laugh"}
      ]
    }
  }
}
```

What each field means:

- **`version`:** the shape of this file. Raise it when the shape changes,
  and teach `island_store.py` to load every older version.
- **`night`:** the last 03:00 the night ran for. See "The night".
- **`players`:** one entry per player, keyed by the player id that the door
  gives (see "The door"). Today there is one: `"owner"`.
- **`house`:** an index into `HOUSES` in `design/village/plan.js`, 1 to 28.
  Index 0 is the hall, so it is never a home. Two players never share one.
  Houses 1 to 22 stand in the town; 23 to 28 are the far village's six
  (W001), each with a way to the village's lane. `island.HOUSES` is the
  same list as `HOMES` in `plan.js`, and `tests/test_island_homes.py`
  holds them equal. The town's own 50 keep to the town's houses
  (`TOWN_HOUSES` in `plan.js`), so the far homes stay free for players.
- **`body`:** which of the 50 Smiskis of the town (an index into `CAST` in
  `plan.js`, 0 to 49) this player's Smiski replaces on the TV. The rules
  pick one that no named one uses, so the count of 50 stays.
- **`day`:** the story day, 1 to 180, then on past the end (T069).
- **`step`:** where the player is in today. One of `coax`, `care`, `news`,
  `moment`, `out`, `evening`, `asleep`. See "One day".
- **`date`:** the play date that `step` belongs to. **`seen`:** the last play
  date with any action.
- **`away`:** how many whole days in a row went by with no pep talk, as of
  the last night.
- **`state`:** what the TV shows it doing: `home`, `walk`, `pier` (waits at
  the end of the pier), `hide` (behind its house), `ferry` (away),
  `practise`, `out` (at today's moment). **`where`:** a node id from
  `NODES` in `plan.js`.
- **`traits`, `confidence`:** three traits; confidence is the step 1 to 10
  (`STEPS` in `island.py`: Hides, Peeks, Says hi, Joins in, Has a friend,
  Has a thing, Speaks up, Helps others, Leads, Heart of the island).
- **`needs`:** 0 to 100 each. **`mood`:** -2 to 2, made from the needs.
  **`trust`:** 0 or more, never below 0.
- **`hearts`:** 0 to 5 per named one, keyed by the id in `cast.json`.
- **`tones`:** how often each tone was picked. It shapes how it talks: see "Its own way".
- **`news`:** the morning's news, which the night writes (see "The night").
- **`today`:** the day in progress. `turn` is `great`, `ok` or `oops`.
  It is rolled when the pep talk is given and shown in the evening.
- **`timers`:** each has a `kind` (`walk`, `practise`, `seed`, `parcel`)
  and `ends`. A timer ends on the first read after `ends`.
- **`log`:** one short row per story day. The Story tab and the play-back
  read it. It holds ids and picks, never words: the words come from the
  story files.

The only text a player types is the name. It stays in this file and in the
TV message, and goes nowhere else.

## One day

`step` moves in this order. An action that does not fit the step is
refused with a reason and changes nothing.

1. **`coax`:** only after 3 or more days away. The Smiski hides. A pat or a
   walk brings it out, and then `step` is `care`.
   **`care`:** a day of care (F001, GAME.md "A missed day"). Snacks, pats
   and walks work; `read` and `pep` are refused with "It needs a quiet day
   with you. The story goes on tomorrow." The night after a care day sets
   `away` 0, trust + `TRUST_UP`, and the next day starts at `news` on the
   story day it left at. The story day does not move, and no log row is
   written. So the story goes on the second day you play after time away
   (bar part 1). A care day is not a story day played: the test player
   (T008) counts the 180 days by pep talks, not by days it opened the game.
2. **`news`:** the morning card. `read` moves on to `moment`.
3. **`moment`:** the day's card and three pep talks. `pep` rolls the moment,
   stores `today.turn`, and moves to `out`, or to `evening` after 17:00.
4. **`out`:** care and play any time. At 17:00 the next read moves it to
   `evening`.
5. **`evening`:** it tells how the moment went, and gives three answers.
   `answer` feeds a trait. Then `sleep` moves to `asleep`.
6. **`asleep`:** nothing until the night.

Care (`snack`, `pat`, `walk`, `dress`) works in every step but `asleep`.

What is built (T005): `island.new(seed)`, and `island.act(isl, player,
body, now)` for `start`, `read`, `pep`, `answer` and `sleep`. `act` works on
a copy (through JSON, so the island must stay plain JSON) and answers the
new island, so a refusal leaves the caller's island as it was.
`island.act_in_place(isl, player, body, now)` is the same step with no
copy: it answers None, and a refusal may leave `isl` half changed. Only the
test player uses it (F003: the copy was three quarters of its time). Before an action, `_tick(player, now)` moves `out` to
`evening` once it is 17:00 on the same play date.

```python
from homectl import island
isl = island.new(seed=7)
isl = island.act(isl, "owner", {"action": "start", "name": "Pip", "house": 7}, now)
isl = island.act(isl, "owner", {"action": "read"}, now)
island.day_tones(isl, "owner", 1)          # ["kind", "curious", "silly"]
isl = island.act(isl, "owner", {"action": "pep", "tone": "kind"}, now)
```

- **The three tones of a day** are the pep keys of its written week, or,
  with no words yet, the plan's `fits` and two others picked by the seed
  (`day_tones`). They come back in the order of `TONES`.
- **A new Smiski** has every trait at 0, trust 0, hearts `{}`, needs
  `NEEDS_START`, and a `body` picked by the seed from the 50 that no named
  one and no other player uses.
- **Care (T006):** `snack` adds `SNACK_FOOD` to food, `SNACKS_A_DAY` a
  play date, counted in the player's `fed` (snacks given on that play date). `pat` adds `PAT_FUN` and
  `PAT_FRIENDS`, and in `coax` moves to `care`. Both work in every step
  but `asleep`. Every change to a need sets `mood` with `mood_of(needs)`:
  the mean of the four needs, below 20 is -2, below 40 is -1, from 60 is 1,
  from 80 is 2 (`MOOD_BANDS`).
- **Walk (T006b):** `walk` with `to`, a place id open by the player's
  week. It sets `state` to `walk` and one `walk` timer that ends
  `WALK_MINUTES` later (a new walk replaces it), and adds `WALK_FUN`. The
  first `act` after `ends` moves `where` to the timer's node and `state` to
  `out`, or `home` at its own door (`_end_timers`, called by `_tick`).
  `sleep` drops a walk: it walks home to bed.
- **Needs that fall (T006c):** every `act` first runs `_fall`: each need
  drops `NEED_FALL[need]` for each whole hour since the player's `since`
  (an ISO time), and `since` moves on by those whole hours, so part of an
  hour is kept for later. Falling alone never takes a need below
  `SELF_CARE` (30): the Smiski looks after itself, and only care fills it
  higher. `mood` is set again after a fall.
- **Sleep fills rest (F016):** `sleep` sets rest to `SLEEP_REST` (100),
  and rest does not fall while the step is `asleep`, so a Smiski put to
  bed wakes at about rest 100 with the rest at 30: mood 0. One left up
  all night wakes at rest 30: mood -1. The moments had been tuned on the
  old mood of -1, so F016 made a trait count once per 9 points, not 7.
- **Confidence (T005b):** the night after a day played sets `confidence`
  with `confidence_of(p)`. Step n + 1 needs `STEP_DAYS[n]` story days lived
  (`day - 1`) and traits that add up to `TRAITS_PER_DAY` (0.75) of those
  days. Step 10 needs only day 180 lived, so it comes the night after the
  feast for every player. It never falls. A Daily player who answers each
  evening stands on 2, 4, 5, 7, 8, 10 at days 28, 56, 84, 112, 140, 180.
  One who never answers stays low, since only an Oops grows a trait then.
  `step_name(p)` gives the name from `STEPS` for the view.
- **Not built yet:** practise (T034);
  `view` (T012); the words of the night's news (the story files, later).

### How a moment turns out

From GAME.md, with the numbers in `island.py` (tuned there, never in the
test player):

```
score = trait(the fitting tone's trait) // TRAIT_STEP + mood + hearts(with) + pep + roll + ease
pep   = PEP_FITS (3) if the picked tone fits the day, else PEP_OTHER (0)
roll  = 0 to 5, from random.Random(f"{seed}:{player}:{day}:moment")
great if score >= level + GREAT_OVER (4); oops if score < level - OOPS_UNDER (0); else ok
```

The numbers were tuned by the test player (T008) against bar part 1: a
player who picks at random gets about 47 Great, 41 OK and 12 Oops in 100; one
who picks the tone that fits gets about 72 Great. A trait counts once for
each `TRAIT_STEP` (9) points, so the score keeps pace with the plan's level,
which climbs from 3 to 11 over the 180 days.

- **Tones and traits.** Brave feeds `brave`, Kind feeds `kind`, Curious
  feeds `curious`. Silly feeds the lowest of the three, and adds fun. The
  three answers feed: `comfort` to `kind`, `teach` to `curious`, `laugh`
  to `brave`. This table is `FEEDS` in `island.py`.
- **Ease** (`_ease`): on a small moment, `EASE_AFTER` after the day
  before: 1 after an OK, 3 after an Oops, so three Oops in a row are rare.
  On Friday, `FRIDAY_EASE` (2) for each Great and OK earlier in the week. It is
  added to the score, and read from `log`, so it needs no field of its own.
- **Great:** the friend of the day gains a heart. **OK:** it tries again in
  the week; the next small moment is a little easier. **Oops:** the trait
  grows anyway, and the next try is easier. Friday is easier by two for each
  Great and OK earlier in the week.
- **Confidence** rises with the story day and the traits, so that the bar's
  steps (2, 4, 5, 7, 8, 10 at the ends of the months) hold, and step 10
  comes only with the feast on day 180.

## The night

There is no timer. Every call into the rules starts with
`island.catch_up(island, now)`, which runs one night for each 03:00 that
went by since `island["night"]`, then sets `night` to the last one. Three
nights missed run as three nights at once. For each night and each player:

- **A day played** (a pep talk given): `day` goes up by one, `away` is 0,
  trust goes up.
- **A day not played:** `away` goes up by one, trust goes down (never below
  0). Away 1: `state` is `pier`. Away 3: `state` is `hide`, and tomorrow
  starts at `coax`. Away 7: `state` is `ferry`; its work and garden drop low.
  The day the player comes back, the news card says it came back on the
  ferry. Nothing is ever lost.
- **Timers** that ended are finished.
- **One event** is picked by the night's roll: a dream, a visitor, the
  weather, mischief, a change in the town. It becomes tomorrow's news.
- **Needs** fall, and the Smiski looks after most of them itself.
- `step` is `news` (or `coax`) for the new play date.

What is built (T007). `act` calls `catch_up` on its copy before anything
else, so a caller never has to. `catch_up` answers how many nights ran.

- **The first call** on an island with `night` null sets `night` to the
  03:00 that starts today's play date, and runs no night.
- **Which nights:** one for each play date from the day after `night` up to
  `play_date(now)`. A night runs for a player only if the player's `date`
  is the play date it closes, or older.
- **Each night, island wide:** `weather` is rolled from `DRY` (sun three
  times in five, fog, rainbow) with `rng(isl, "island", 0, "weather:<date>")`.
  No day is wet: Chris, 2026-10-10, "remove the rain from the game". A save
  from a wet day reads as sun (`dry()`), in the TV message and in the
  night's news. `WEATHERS` still lists every word the TV page can draw.
- **Each night, per player** (`_night`): timers that ended by 03:00 end,
  needs fall to 03:00, and a walk still going ends (it walks home).
- **A care day** means `step` is `care` at the night: `away` 0, `trust` +
  `TRUST_UP`, `state` `home` at its house, `day` the same. The news is an
  event, as after a day played.
- **Played** means `today` holds a pep talk for `day`. A day with a pep talk
  but no answer still counts: its log row has `answer` null. Then `day` + 1,
  `away` 0, `trust` + `TRUST_UP`, `state` `home` at its house.
- **Not played:** `away` + 1, `trust` - `TRUST_DOWN` (never below 0).
  `AWAY_PIER` (1): `state` `pier`, `where` the pier's node. `AWAY_HIDE`
  (3): `hide` at its house, and the step is `coax`. `AWAY_FERRY` (7):
  `ferry`, `where` the quay's node, every need at most `SELF_CARE`. Work
  and the garden are not built yet. Nothing else changes: the story day,
  traits, hearts, shells, closet and log all stay.
- **The news** of the morning is the player's `news` field. Away, it is
  `{"kind": "away", "days": 3, "state": "hide"}`. Else it is one event,
  rolled with `rng(isl, player, day, "night:<date>")` from `EVENTS`:
  `{"kind": "dream"}`, `{"kind": "visitor", "who": "nori"}` (one it has a
  heart with, or the plan's `with` of its day), `{"kind": "weather",
  "weather": "rain"}`, `{"kind": "mischief", "what": "hat"}` (`MISCHIEF`),
  or `{"kind": "town", "what": "stall"}` (`TOWN`; a stall raises
  `town.stalls` up to `STALLS_MAX`, an arrival sets `town.arrival`).
  `pep` copies `news.kind` into `today.news`.
- **Then** `today` is null, `date` is the new play date, `step` is `news`,
  or `coax` when `away` is `AWAY_HIDE` or more.
- **Coming back:** the first action of the day turns `pier` or `ferry` into
  `home` at its house (`_back`). In `coax`, a `pat` or a `walk` brings it
  out: `step` `care`, and `hide` turns to `home`. The night after, `step`
  is `news`.

```python
isl = island.act(isl, "owner", {"action": "sleep"}, at_2330)
island.catch_up(isl, three_days_later_at_9)   # 3 nights: day + 1, then away 2
isl["players"]["owner"]["news"]               # {"kind": "away", "days": 2, "state": "pier"}
```

### Two players who both came meet (built, M001)

The night pairs the players who came that day (a pep talk given). Three
make one group of three; four make two pairs; a player alone meets nobody.
`_meet` in `island.py` does it after the night's rows, with the island's
seed (`rng(isl, "island", 0, "meet:<date>")`), so the same seed gives the
same pairs. Each one of a group gets:

```json
"met": {"date": "2026-10-10", "with": ["friend1"], "line": 17}
```

`date` is the morning that tells of it, `with` the others' ids, `line` an
index into `MEETINGS` in `island.py`: 32 lines, each `(step, place, does,
line)`: the lowest step of confidence it fits (1 to 5), a place from
`places.json` and a `does` word (`chat`, `sit`, `skate`, `picnic`, `fish`
or `walk`). The night picks only lines at or under the lower step of the
group (F028), so two who still hide in their boxes squeak through the box
on the beach, and nobody skates before step 5 ("Has a friend"). The step
1 lines all sit at `beach`, where the boxes washed up. A line holds
`{who}`, filled with the names in id order so both read the same line
("Pip and Burse sat on the pier until the lamps came on."). A line is at most `MEET_MAX` (50) letters with `{who}`, so three
names of 12 fit the news limit of 90. A player alone that night loses its
`met`, so the line shows for one day only.

The island keeps a count for every pair in `meetings`, keyed by the two
ids sorted and joined with `|` (`"friend1|owner": 4`). `hearts_between(isl,
a, b)` is `min(HEARTS_MAX, count // MEET_EVERY)`: one heart for every
third meeting. A save from before this item has no `met` and no
`meetings`, and plays as before; the version did not change.

A pair does not read the same line twice in a week (F029). The island
keeps, for every pair, the morning each line was last read, in
`met_lines` under the same pair key:

```json
"met_lines": {"friend1|owner": {"17": "2026-10-10", "3": "2026-10-08"}}
```

`_fresh` in `island.py` drops from the fitting lines any that a pair of
the group read in the last `MEET_WINDOW` (7) days, and the seed picks
from the rest. When every fitting line is that recent (a step 1 pair has
six lines and seven mornings), it picks from the half read longest ago,
so week two does not come in week one's order. A group of three skips
what any two of them read. A save without `met_lines` plays as before.

- **The phone:** on the `news` step, `card.meet` holds the filled line
  beside `card.text`, the day's own news. The page draws it in
  `#card-meet` under the news and nothing else changes. Since F032 the
  line stands apart from the news: a 12px gap, 15px type and the quieter
  ink (`--ink-2`), the parcels' type without the bar, so the news and
  the meeting do not read as one story. The rule is `.card #card-meet`
  in `web/island.css`, and `tests/test_island_meet.py` reads it.
- **The TV:** while two or three who met are awake (`step` not `asleep`)
  on the day their news tells of it, `tv()` gives each of them `with` (the
  others' ids), `does`, and the same `to` (the node of the line's place).
  A friend asleep leaves the other alone. `_together` in `island.py` does
  it. The town draws it (W002, below).

### Two or three together in the town (built, W002, W002b and W002c)

`take` in `game.js` turns each `with` id into that player's body (through
the same `smiskis` list; an id not in it, or one with no body, is dropped)
and passes `with` (bodies) and `does` to `life.drive`. The order's key
holds the sorted bodies and `does`, so a message that only repeats changes
nothing, and a `with` that ends or changes is a new order. `togetherPlan`
in `life.js` makes the plan when `with` is not empty and the state is not
`home` or `ferry`. Each one knows the whole group and its own rank (the
bodies in order), so all of them work out the same spots with nobody told
twice (`TOGETHER` holds the sizes):

- **`sit`:** the seats (`sit` and `perch` places) within 3 of the point,
  nearest first, one per rank; a seat held by one of the group counts as
  free. Too few seats, and that one stands as below.
- **`walk`:** side by side, 0.6 apart on a line through the point, all
  looking the same way.
- **`skate` (W002b):** a lap of 8 points 1.1 round the point, each one
  starting at its own point of the lap (rank / n of the way round), so
  they never meet. One with a ride from the Closet (a thing whose slot is
  `ride`, read from `who.wear` through `ITEM`; `rides`) glides with the
  `ride` gait, the others `run`. If any point of the lap is in the sea or
  across a wall, it stands in the ring below instead.
- **`picnic` and `fish` (W002b):** they sit on the ground (`sit` pose)
  side by side, 0.6 apart, all looking the same way: the way out of 8
  where the ground 1.5 away is lowest and no wall is between (`openTurn`:
  the sea, the field's edge). One who fishes within 2 of the pond's edge
  looks at the pond. The hold is the `idle` look (the `about` look sways
  the body) and one who fishes does not wave.
- **`chat` and everything else:** a ring 0.55 round the point, facing the
  middle. A ring whose middle is within 0.85 of the skate court's edge is
  pushed off the court first (`offCourt`), so a chat at k7 stands on the
  path. A spot in the sea or across a wall becomes the point itself.

The stand is a short hold (6 to 14 s, `look: 'about'`), and half of them
wave for 1.6 s, so when the plan comes round again (`orderPlan` runs when
a told Smiski's plan is empty) they wave now and then. When `with` ends
each one gets a plain order again and walks off to it. They keep what they
wear. Their names show as on any day. `life.js` imports `items.js` for
`ITEM`, so `build_theme.py` puts `items` before `life` in `PARTS`.

**The close camera holds the whole group (W002c).** A Find on a Smiski
that is `with` friends, or a day's moment with a `with`, flies the camera
to the group, not to one of them. `game.js` puts the group's bodies in
`found.group` (yours first), `theme.html` hands `view.find` a third
argument that returns their feet, and `orbit.js` passes it to `makeClose`
as `group`. With a group, `makeClose` aims at the middle of their feet
(`middle`), stands off far enough that every one is within the middle
60% of the picture across and down (`fit`, never nearer than `CLOSE.far`
and never over three times it), and `closeAt` first looks for a turn
from which nobody stands behind another (`apart`: two bodies hide each
other when their middles are within half a unit across and 0.9 up, in
units at the aim's depth; the camera asks for a tenth more room than
that, so its pick still passes once the flight has eased in, and three
who sit 0.6 apart still pass face on). When no
turn is both clear and apart, the clear turn wins, as before. The lens is
`ORBIT.lens` from plan.js; the picture's shares are in `GROUP`. A pair
who chat 1.1 apart stays at 14 away; the camera moves off only for a
group spread wider than that, like two who skate a lap.

`life_check.mjs` finds a chat pair at k7 and a picnic trio at fa from 12
turns round the circle; while the camera is close every one of them must
be inside the middle part of the picture and nobody behind another, by
`seen` and `apart` from close.js. The old `makeClose` fails it: it aims at
one Smiski and a friend stands behind it from a turn in four.

`life_check.mjs` drives 11 and 23 to chat at k7, 11, 23 and 30 to sit at
the square, and 11 and 23 to walk at l5, 120 s each, through the same
watch for the sea and the houses; it fails when one is over 1.0 from the
point (3.2 for the seats round the fountain), when two stand within 0.3 of
one another, when not all three took a seat, when the two who walk are
not on one line, or when one who chats does not face the point. Then
(W002b) 11 and 23 skate at bb1 (11 wears `board-teal`), the three picnic
at fa and 11 and 23 fish at pc, 120 s each: it fails when a skater moved
under 0.3 in the last 10 s, when 11 does not `ride` or 23 does not `run`,
when a picnicker or fisher does not hold `sit`, when the first two are
not 0.6 apart (within 0.15), or when their turns differ by over 0.1; and
a chat at k7 fails when one stands on the skate court (less than 0.25
off its edge). Then `with` ends and it fails when one does not go back
to its own order.
Pictures: `shots/w002-chat-2.jpg`, `shots/w002-sit-3.jpg`,
`shots/w002-walk-2.jpg`, `shots/w002b-skate-2.jpg`,
`shots/w002b-picnic-3.jpg`, `shots/w002b-fish-2.jpg`,
`shots/w002b-close-2.jpg` (through Playwright on the built app with
`?quiet&cycle=5&skip=150&spin=0&keep`, an `island` message with the
group, 1200 ticks of 0.1 s, a `fly` to the point, then a `find`).
- **The test player** plays with friends: `play(seed, kind, picker,
  others=N)` starts N more players who come every day the first one comes.
  Test: `tests/test_island_meet.py`.

### The feast in the town (built, W003)

On a feast day the whole town walks to the feast's node and stays round it
while the lanterns hang. `take` in `game.js` hears `feast` ({at, last} or
null, as T066 sends it) and, each time it changes, calls `life.feast(at)`
(`setFeast` in `life.js`) before the page's own `on.feast` (the lanterns).

- **A spot each.** `FEAST` in `life.js` holds the numbers. Spot `k` lies on
  a sunflower spiral out from the node: `step` (0.62) times the square root
  of k + 1 away, at k times `turn` (2.4 rad). A spot in a wall or the sea
  is turned round the node up to three times (`feastSpot`), else it is the
  node itself. The town takes spots `inner` (4) + its number, so the first
  four are kept for players' Smiskis; an awake player's Smiski (its state
  is not `home`, `ferry` or `hide`) takes its rank among the awake ones,
  in the order of the bodies, so it stands near the middle with its name.
  The feast wins over `with`: friends who met still meet at the feast.
- **Standing and sitting.** `feastPlan` walks there, faces the middle, and
  holds for 6 to 14 s (one spot in `sit`, 3, sits on the ground), with a
  wave now and then; the plan comes round and the hold repeats. Night
  still sends most to bed: `decide` reads `bed` first, so only the owls,
  the guards, the skaters and the players' Smiskis stay at a night feast.
- **The switch.** `setFeast` drops the plan of anyone who stands or sits
  about (a hold with no talk) so they set off at once; a walk, a talk, a
  game or a ride on the train ends first. The far islands are 80 units
  away, so the last ones arrive about three minutes in. The end of the
  feast (`null`) does the same, and each goes back to its day or its order.
- **Checks.** `life_check.mjs` sends a feast at the square with three
  players' Smiskis (one at home): at least 35 of 50 within `reach` (5)
  three minutes in, each awake player's Smiski within `near` (2.2), the
  one at home still home, somebody sits, nobody in the sea or on one spot;
  at most 20 left at night and 20 three minutes after the feast ends.
  Pictures: `shots/w003-feast-wide.jpg`, `shots/w003-feast-3.jpg`.

### The weekend's event in the town (built, W004)

On the island's Sunday the town gathers at the event's node the way it does
for the feast. `take` in `game.js` hears `weekend` ({event, at}, as M004's
`tv()` sends it on Sunday only): a message with `smiskis` (the whole state)
and no `weekend` ends it, a message with neither keeps it. The feast wins
when both are set (`gather`). `life.feast(at, kind)` takes the event's name
as its second argument; `WEEKEND` in `life.js` says how each one looks:

- **picnic** (the windmill): the feast's spiral of spots, everyone sits,
  facing the middle.
- **film** (the square): the spiral, everyone sits and looks up the open way
  from the node (`openTurn`), where the sheet will stand.
- **fishing** (the pier): a row back along the pier from its end toward the
  quay, one each `gap` (0.42) on the two sides of the way in turn; everyone
  stands still and looks out to sea, no wave. When the row runs out of
  pier, a Smiski takes a spiral spot like the others.
- **Not drawn yet (W004b):** the cloths and baskets, the sheet and its two
  posts, the rods.
- **Check:** `life_check.mjs` sends a fishing contest at `j3` with two
  players: at least 30 of 50 within 12 of the pier's end three minutes in,
  nobody sits, all look one way, nobody in the sea or on one spot, both
  players in the row; then a picnic at `wm2`: at least 30 within 5 after
  four minutes, at most 2 standing; then a full message with no `weekend`
  sends them back (at most 20 left after 3 minutes).

### Gifts (built, M002)

A player gives a friend one thing from the closet a day. `_gift` in
`island.py` takes the action at any hour, like `roll` and `wear`:

```json
{"action": "gift", "to": "friend1", "item": "hood-sakura"}
```

It refuses a `to` that is not a player ("Nobody by that name lives here."),
yourself, a thing not in `closet`, and a second gift on one play date
("One gift a day. Tomorrow it can give another."). The thing leaves
`closet` and `wear` at once, and the giver keeps
`"gave": {"date": "2026-10-09", "to": "friend1", "item": "hood-sakura"}`.
The friend's `parcels` list holds it until their night:

```json
"parcels": [{"from": "owner", "item": "hood-sakura", "date": "2026-10-09"}]
```

`_open_parcels` runs at the end of `_night` for every parcel sent on or
before the night's play date. A new thing goes into the friend's `closet`;
a thing they have pays `BACK[rare]` shells, as a roll does. The opened
parcels sit in `"got": {"date": "<the morning>", "items": [{"from": "Pip",
"item": "hood-sakura", "new": true, "back": 0}]}` (`from` is the giver's
Smiski's name), and `gift_lines(p)` turns them into the morning's lines
while `got.date` is still `p["date"]`: "A parcel from Pip: Sakura Hoodie."
or "A parcel from Pip: Sakura Hoodie. It had one, so 25 shells back."
A gift adds one to the pair's `meetings` count, so it counts toward
M001's hearts. A save with no `parcels`, `gave` or `got` plays as before.

- **The phone:** on the `news` step, `card.gifts` holds the lines, drawn
  in `#card-gifts` under the meeting line. The view also answers
  `gave` (`{to, item}` for today, else `null`), so a Friends tab (M003)
  shows that the day's gift is sent (its Gift button reads "Sent").
- **The TV:** nothing. A parcel is a line on the phone.
  Test: `tests/test_island_gift.py`.

### The shared weekend (built, M004)

The island's week follows `island_day(isl)`: the owner's story day, or with
no owner the first player's (by id). Friday and Saturday are the days with
`(day - 1) % 7` in `VOTE_DAYS` (4, 5); Sunday is 6. `_weekend_sunday` names
the Sunday, or None past day 180 or when that Sunday is a feast.

On Friday and Saturday `vote` takes `{"action": "vote", "event": "picnic"}`
(`WEEKEND`: `picnic`, `film`, `fishing`) at any hour, like the closet. A new
pick replaces the old. It refuses another day ("The island votes on Friday
and Saturday.") and another event. The votes sit in the island, by the
Sunday's day number: `"votes": {"7": {"owner": "picnic", "friend1": "film"}}`.

On Sunday `weekend(isl)` answers `{"day": 7, "event": "picnic", "at": "wm2",
"came": ["friend1", "owner"]}`: the event with the most votes; a tie goes to
the seed's pick among the tied (`rng(isl, "island", sunday, "weekend")`),
and with no vote the seed picks one of the three. `came` is everyone who
voted, in id order. `WEEKEND_AT` names the place (the windmill, the square,
the pier). A save with no `votes` plays.

- **The phone:** the view answers `vote` on Friday and Saturday
  (`{"day": 7, "picks": [...], "mine": "picnic" | null}`), drawn as three
  buttons under Today ("Picnic", "Film", "Fishing"), the chosen one filled.
  On Sunday the `news` card has `weekend`: "The island had a picnic by the
  windmill. Pip and Burse came." (`WEEKEND_LINES`; no names when nobody voted).
  `weekend_line(isl, player)` names at most `WEEKEND_NAMES` (three) who
  came, the reader first if they came, then the rest as a count: "Pip,
  Burse, Nav and 2 more came." (F030). With long names it names fewer, so
  the line stays under `NEWS_MAX`: 28 players of 12 letters read
  "AbcdefghijAA and 27 more came." A player who did not vote reads the
  voters in id order.
- **The TV:** `tv()` holds `weekend: {"event": "picnic", "at": "wm2"}` on
  Sunday only. The town draws it (W004).
  Test: `tests/test_island_weekend.py`.
- **The phone check** (M004b): `tools/island_rpa.mjs` plays a player
  `aday` (first by id, so the island's week is its week) four days through
  the door, opens the page on its Friday (October 14 on its clock), sees
  the three picks with none chosen, taps Picnic (filled, `vote.mine` is
  `picnic`), taps Film (the pick changes), taps Picnic again, plays Friday
  and Saturday, and on Sunday reads "The island had a picnic by the
  windmill. Ada came." under the news with the vote gone. It runs before
  the play-back, which overwrites the island file.

### The Friends tab (built, M003 and M003b)

`GET /island/friends` answers `island.friends(isl, player, now)`: the
other players in id order, on a copy, after the night's catch-up, and the
named ones your Smiski knows.

```json
{"ok": true, "player": "owner", "smiski": "Pip",
 "friends": [{"id": "mochi", "name": "Mochi", "house": 8, "wear": ["hood-sakura"],
              "state": "home", "where": "h8", "step": "Hides", "does": "Out", "hearts": 1, "ago": 2,
              "last": "Mochi got the roll into the basket on the second try."}],
 "named": [{"id": "mochi", "name": "Mochi", "hearts": 2, "about": "The baker at the market."}],
 "hearts_max": 5}
```

`last` (F033) is how the friend's last played day went: the `turn` line
of its newest `log` row, filled with its name (`_last_turn`), or `null`
before its first day. The page draws it as a third line on the card
(`.about.last`), hidden when `null`, so four cards no longer say the same
two things.

`hearts_max` is `HEARTS_MAX`: the page draws the empty hearts up to it and
holds no number of its own (the review of 2026-10-10 03:42 found a 5 in
`island.js`).

`step` is the friend's step of confidence (`step_name`), `does` one word
for what it does now (`does_now`: `DOES` maps its step of the day, Asleep,
Waking, Up, Out, Home, Hiding, Resting), `hearts` is `hearts_between` (0
to 5), `ago` the days since its `seen` date (0 is today). `named` is
`known(isl, player)`: the ones your Smiski has met, in the order it met
them (F031). One is met on the first day it is the day's `with` in
`plan.json`, up to today, so day 9 lists Nori, Neko and Pico and not Old
Yuzu. After those come, in the cast's order, the ones the player has
`hearts` with, and the ones that arrive after week 1 once their `arrives`
week has come (Tofu from week 17). Each has the player's own `hearts` with
it (the `hearts` dict on the player, capped at 5) and `about`, the cast's
one line about it (`about` in `cast.json`). Before you have a Smiski,
`smiski` is null and both lists are empty. The phone check reads the
rules' answer and wants the page's list to match it, name by name.
The phone (`drawFriends` in `web/island.js`) draws one card a friend: its
figure (`window.drawFriend(pose, wear)` in `island.html` paints it once a
pose and outfit into a picture with the same `figure.js` as the Today
figure, on a canvas held off the page's edge while it paints, since
`show()` reads the canvas's size on the page; `FRIEND_POSE` in `island.js`
picks the pose from `does`), name, "House 8", "Hides · ♥♡♡♡♡", "Out ·
Today" (the page words `ago` as Today, Yesterday, N days ago), and a Gift
button. Gift opens a row of the things you own (from the closet already
drawn); a tap sends `{"action": "gift", "to": id, "item": id}` and the
tab is drawn again. When the view's `gave` is set, every Gift button is
off and the friend's reads "Sent". Under the players, "Known" lists the
named ones: name, hearts, the line. `tools/island_rpa.mjs` opens the tab
as the second person, reads the first Smiski's card and the named ones,
and sends a gift.
Test: `tests/test_island_friends_tab.py`.

## The actions

The phone sends one action at a time to `POST /island/act`. Every action
answers the whole new view (see "What the phone gets"), or a refusal.

```json
{"action": "pep", "tone": "kind"}
```

| Action | Fields | Allowed when | What it does | Item |
|---|---|---|---|---|
| `start` | `name` (1 to 12 letters), `house` (1 to 22, free) | the player has no Smiski | makes one on day 1, step `news` | T005 |
| `read` | none | step `news` | step `moment` | T005 |
| `pep` | `tone`, one of the day's three | step `moment` | rolls the moment; step `out` or `evening` | T005 |
| `answer` | `pick`: `comfort`, `teach` or `laugh` | step `evening` | feeds a trait | T005 |
| `sleep` | none | step `evening`, after `answer` | step `asleep` | T005 |
| `snack` | none | not `asleep`; `SNACKS_A_DAY` at most | food up | T006 |
| `pat` | none | not `asleep` | fun and friends up, so mood up; in `coax`, brings it out to a care day | T006 |
| `walk` | `to`: a place id from `places.json`, open by now | not `asleep`, not on the ferry | a walk timer; `state` `walk` | T006 |
| `practise` | `at`: `skate`, `pier`, `field` or `market` (the bakery), each open by now | step `out` or later | a 2 hour timer | T034 |
| `roll` | none | always; `ROLL_COST` shells | one thing from `items.json` into `closet`; `last` says which | T035 |
| `wear` | `item`: the id of a thing in `closet` | always | puts it on in place of what is in its slot, or takes it off | T036 |
| `find` | none | always | the TV's camera flies to it | T024 |
| `look` | `turn`, `tilt`, `zoom` | always | moves the TV's camera (newest wins) | T030 |
| `steer` | `x`, `y` (-1 to 1) | not `asleep`, not away | pushes it on the TV | T031 |
| `press` | none | while steering | the button that fits the place | T031 |
| `open`, `buy` | none | a box in hand; enough shells | a thing from a blind box | T035 |
| `gift` | `to` (player id), `item`: the id of a thing in `closet` | always; one a day | the thing leaves `closet` and `wear`; the friend opens it in the night (see "Gifts") | M002 |
| `vote` | `event`: `picnic`, `film`, `fishing` | the island's Friday and Saturday | the island's choice for Sunday (see "The shared weekend") | M004 |

A refusal is a `ValueError` raised in `island.py` (a subclass,
`island.Refused`). `server.py` already turns a `ValueError` from a handler
into `400 {"ok": false, "error": "<reason>"}`. The reason is a plain line a
player may see: "It is asleep. Come back in the morning."

```json
{"ok": false, "error": "It is asleep. Come back in the morning."}
```

## What the phone gets

`GET /island/state` and every `POST /island/act` answer the same thing:
`island.view(island, player, now)`. The page draws it and decides nothing.
`can` lists the actions that fit now, so a page never works that out. The
words are already looked up from the story files.

```json
{
  "ok": true,
  "player": "owner",
  "smiski": {"name": "Pip", "house": 7, "wear": ["tee", "beanie"],
             "state": "out", "where": "c4", "mood": 1,
             "needs": {"rest": 70, "food": 55, "fun": 60, "friends": 35},
             "confidence": 1, "step_name": "Hides", "trust": 3, "shells": 4},
  "day": 3, "week": 1, "week_name": "The box on the beach",
  "step": "out",
  "card": {"kind": "out", "text": "Pip waves one corner of the box at Nori."},
  "picks": [],
  "can": ["snack", "pat", "walk"],
  "later": "Back at 5",
  "gave": null
}
```

`gave` is today's gift, `{"to": "friend1", "item": "hood-sakura"}`, or
null (M002). On the `news` step the card may also carry `meet` (M001) and
`gifts` (M002), a list of lines.

What is built (T012): `island.view(isl, player, now)`. It works on a JSON
copy and runs the nights and the clock on it (`catch_up`, `_tick`), so it
shows the truth at `now` and changes nothing. A route calls it after
`act`, or alone for `GET /island/state`.

- **`card`** by step: `news` has the news; `moment` has the moment, `with`
  (a cast id) and `at` (a node); `out` has the turn line of today; `evening`
  has the evening line of today; `coax`, `care` and `asleep` have only
  `kind`. `{name}` is filled with the Smiski's name.
- **`card.answer`** (F017): once the evening is answered, the card holds
  `{"pick": "comfort", "you": "One eye on day one. That is plenty.",
  "reply": "Pip hugs your thumb.", "sign": "heart"}`. `you` is the words
  of your answer, `reply` comes from `SIGN_WORDS`, and `sign` from `SIGNS`
  (`heart`, `nod` or `note`). The phone shows "You: ..." and the reply under
  the evening line, and sends the sign up over the Smiski (`SIGN_FX` in
  `web/island.js`) right after the answer is taken.
- **A week with no words yet** gives None for every `text`. The page must
  draw that as a plain card, not as "None".
- **`can`** follows `ALLOWED` for the step, in the order of `CAN_ORDER`,
  less `snack` when it is full, `answer` once answered, and `sleep` before
  an answer. `find` and `dress` join when their items are built.
- **`later`** comes from `LATER`: "Back at 5" while `out`, "Up in the morning" while `asleep`, else None.

- `card.kind` is `coax`, `care`, `news`, `moment`, `out`, `evening` or `asleep`.
- `picks` holds the three choices when there is a choice: in `moment`,
  `[{"tone": "brave", "text": "..."}, ...]`; in `evening`,
  `[{"pick": "comfort", "text": "..."}, ...]`.
- A player with no Smiski gets `{"ok": true, "player": "owner", "smiski":
  null, "houses": [3, 5, 7, ...], "can": ["start"]}`.

### Its own way (built, T067)

The tones you pick most shape what it says. On a few days the `out` and
`evening` cards carry `own`: lines it says back, and every one is a line
that this player picked on an earlier day. The page draws them as a quote
under the card's text.

```json
"card": {"kind": "evening", "text": "I ran out of paper, so the rest is on my wall.",
         "own": ["Touch it and say tag. The fountain is it.",
                 "The fountain likes you. It said hi with its whole face.",
                 "Mochi did not see you. The bread did.",
                 "That roll had a busy morning.",
                 "Say hi to the box loaf first, for practice."]}
```

- **`island.way_of(p)`** is the tone picked most, from `p["tones"]`; a tie
  goes to the first in `TONES`, and None before the first pep talk.
- **`island.own_lines(p, day)`** gives the lines, or None on any other day.
  Only `log` rows of days before `day` count, so today's own pick is not in.
- **`OWN_PEP_DAYS` (124):** it gives Tofu a pep talk "like you do". One
  line: a pep talk you gave in your tone, the latest that went great, else
  the latest.
- **`SPEECH_DAYS` (156, 159, 180):** it writes the speech, reads it to its
  friends, and gives it at the feast. Up to `SPEECH_LINES` (5) of your pep
  talks and answers: your tone first, then the ones that went great, then
  the earliest, shown in day order. An answer has a tone by `ANSWER_TONE`
  (comfort kind, teach curious, laugh silly), so a Silly player's speech
  is all jokes. A Brave player's speech holds no answers, since no answer
  is Brave.
- To add a day, add it to one of the two lists. The words of the day need
  no change: they already say "like you do" and "the things you said".

### The play-back (rules T068, phone T068b built; TV T068c not yet)

`island.playback(isl, player, now)` gives the scenes that play back the
180 days after the feast. It works on a copy and writes nothing.
`GET /island/playback` serves it, behind the same door as `/island/story`
(owner only, `?as=` and `?at=` in the dev profile).

- **On the phone** (`web/island.js`, "The play-back"): opening the Story
  tab asks `/island/story` and `/island/playback` together. Once `ready`,
  a "180 days" row with Play sits at the top of Story. Play fills the
  screen with one scene at a time: its title by `kind` (`SCENES`: The
  first day, A new friend, A feast, The speech), "Day N", the `text`, or
  the speech's `lines` as a list. A bar for each scene fills for its
  `seconds`, then the next scene comes. A tap on the scene goes on at
  once, and Close (or the last scene's end) brings Story back. When the
  phone comes back online while a scene plays, the page reloads nothing:
  the scene keeps the screen.
- **It does not start by itself.** The plan says "after the feast the
  phone plays"; the page decides nothing, so it waits for a tap on Play
  instead of keeping track of whether it was seen.
- **The phone check** puts a whole Silly game in the island file for a
  player `fin` (made by `tests/test_island_own_way.play`), opens day 181
  at 375 wide, light and dark, and taps through it. It is the last check
  in `tools/island_rpa.mjs`, since it overwrites the file.

```json
{"ok": true, "player": "owner", "ready": true, "scenes": [
  {"kind": "first",  "day": 1,   "text": "Pip peeks, squeaks, and ducks back in. Nori waits.", "seconds": 3.2},
  {"kind": "friend", "day": 12,  "with": "neko", "text": "Pip walks all the way to the square and touches the fountain.", "seconds": 3.2},
  {"kind": "feast",  "day": 28,  "text": "Rail laughs when a gull grabs Pip's lunch, and Pip hides behind a basket.", "seconds": 3.2},
  {"kind": "speech", "day": 180, "lines": ["Touch it and say tag. The fountain is it.", "..."], "seconds": 3.2},
  {"kind": "feast",  "day": 180, "text": "Pip speaks, then lights the lamp, and the light finds the far hill.", "seconds": 3.2}]}
```

- **`ready`** once day 180 has a row in `log` (its answer, or the night
  after it). Before that `scenes` is `[]`.
- **The scenes,** in day order: day 1; each friend on the first day the
  moment with them went great (a friend won on day 1 or at a feast is not
  shown again); every feast (days 28, 56, 84, 112, 140, 180); and the speech
  (`own_lines(p, 180)`) just before day 180's feast, since that line says
  "speaks, then lights the lamp".
- **`text`** is the turn line the player lived that day, name filled.
- **`seconds`** is an even share of `PLAYBACK_SECONDS` (60). The test
  player's Silly game has 19 scenes, so about 3 seconds each.

### After day 180 (built, T069; new boxes not yet, T069b)

The island goes on after the feast. Each day past day 180 is a free day: a
small moment with a friend, three pep talks, how it went, an evening and
three answers, as on any story day. The rules are the same; only the words
come from `design/village/story/free.json`.

```json
{"seasons": {"spring": "Spring is here. ...", "summer": "...", "autumn": "...", "winter": "..."},
 "days": [{"kind": "free", "with": "mochi", "at": "market", "level": 6, "fits": "kind",
           "news": "...", "moment": "...", "pep": {"kind": "...", "silly": "...", "brave": "..."},
           "turn": {...}, "evening": {...}, "answers": {...}}, "..."]}
```

- **`island.free_day(day)`** is None for a day the plan covers. Past the
  plan's last day it gives `free.json`'s days in order, round and round
  (day 181 is the first, day 209 the first again: 28 free days, a month
  with no repeat and no friend two days in a row), with `day` set.
- **`plan_day(day)`** and **`day_words(day)`** in `island.py` give a free
  day's plan and words past the end. Every rule and page reads words
  through `island.day_words`, never `island_story.day_words` directly.
- **The seasons:** `news_of(p, day)` puts the season's line in the news on
  the first free day of each week (181, 188, ...). The season comes from
  the player's play date: March to May spring, June to August summer,
  September to November autumn, December to February winter (`SEASONS`).
- **The week's name** on the phone is `free.json`'s `week_name` ("Island
  days") past day 180; `free_day` puts it in the plan. The week number
  goes on counting (27, 28, ...).
- **No feast and no hill move** after day 180: `feast` and `hill` stop at
  `island_story.LAST_DAY`. Confidence stays at step 10.
- **Room for a second story:** add its plan days to `plan.json` and its
  week files (`week27.json` and on). A day the plan covers is no longer
  free, and the story check's 180 day count must grow with it.
- **The test player** plays 60 days past the end (`past_end_probe` in
  `tools/island_sim.py`, `PAST_END`): every card of every free day must
  have words. The gate line is "It goes on after day 180".
- **The story check** (`island_story.check`, the gate's
  `tools/island_story_check.py`) holds every free day and season line to the
  story's rules: line length and plain words, every name from the cast or
  `things.json`, and no line that a week or another free day has already.
  A named thing of the free days (Gus the turnip, the star Steve or Little
  Lamp) goes in `things.json` with week 26. Checked by
  `tests.test_island_story` (`FreeDayCheck`).

## The story files

Ids: a named one is its lower case id from `cast.json` (`mochi`, `nori`,
`rail`, `wasabi`, `yuzu`, `kabu`, `pico`, `poco`, `lin`, `ko`, `dango`,
`luna`, `tofu`, `neko`). A place is its id from `places.json`. A tone is
`brave`, `kind`, `curious` or `silly`.

### `cast.json`

Three of the fourteen, as the file has them:

```json
{
  "mochi": {"name": "Mochi", "home": "market", "body": 42, "arrives": 1, "about": "The baker at the market."},
  "tofu":  {"name": "Tofu", "home": "beach", "body": 47, "arrives": 17, "about": "New in month five. Lives at the beach."},
  "neko":  {"name": "TJ", "home": "square", "body": null, "arrives": 1, "about": "The island's cat."}
}
```

`body` is the index into `CAST` in `plan.js` of the town Smiski that plays
this one (TJ is a cat, so he has none). Each body was picked by where it
stands when the town opens: Mochi (42) at the market stall, the guards (14,
15) at the hall's door, Rail (34) a skater. `home` is a place id. `arrives`
is a week. `about` is the one line the Friends tab shows under its name
(M003b). Tofu's body (47) sits on the front beach from the start, so the
TV must hide it until week 17 (T021 on).

### `places.json`

Each place is a node id in `NODES` of `design/village/plan.js`, and the
story check proves it is there (`node --input-type=module -e "import * as
P from './design/village/plan.js'; ..."` reads them). `opens` is the week a
Smiski first dares to go, and the first week the bible's outlines use it.
The bible (T002) settled these 19; the file is the one place they live.

```json
{
  "home":       {"name": "home",           "node": "house", "opens": 1},
  "beach":      {"name": "the beach",      "node": "sr2",   "opens": 1},
  "square":     {"name": "the square",     "node": "qs",    "opens": 2},
  "playground": {"name": "the playground", "node": "pp",    "opens": 2},
  "market":     {"name": "the market",     "node": "c4",    "opens": 3},
  "hall":       {"name": "the hall",       "node": "h0",    "opens": 3},
  "pond":       {"name": "the pond",       "node": "pc",    "opens": 3},
  "skate":      {"name": "the skate spot", "node": "k2",    "opens": 5},
  "quay":       {"name": "the quay",       "node": "y1",    "opens": 5},
  "pier":       {"name": "the pier",       "node": "j3",    "opens": 6},
  "field":      {"name": "Kabu's field",   "node": "fa",    "opens": 7},
  "windmill":   {"name": "the windmill",   "node": "wm2",   "opens": 7},
  "back beach": {"name": "the back beach", "node": "bb1",   "opens": 10},
  "stairs":     {"name": "the stairs",     "node": "m0",    "opens": 14},
  "hut":        {"name": "Yuzu's hut",     "node": "h4",    "opens": 15},
  "lake":       {"name": "the lake",       "node": "o1",    "opens": 16},
  "peak":       {"name": "the top",        "node": "o2",    "opens": 16},
  "tower":      {"name": "Luna's tower",   "node": "x2",    "opens": 19},
  "lighthouse": {"name": "the lighthouse", "node": "t2",    "opens": 21}
}
```

`"house"` for `home` means the player's own door, node `h<house>`. The
bakery of GAME.md is Mochi's stall at the market.

### `things.json`

A thing the story gives a name: a seed, a star, a turnip. The key is the
name as the line writes it, the value the week it is first named. The story
check takes each word of the name as a name from that week on, and names
the fault ("Pebble is first named in week 7") in a week before. A capital
word in neither the cast nor this file still fails. A STORY session that
names a new thing adds it here, in the same commit as its week.

```json
{"Pebble": 7, "Drizzle": 7, "Toast": 12, "Second Toast": 12}
```

### `plan.json`: the plan of all 180 days

What the rules need to play a day with no words written. The test player
plays from this alone. The story check holds the words to it.

```json
{
  "weeks": [
    {"week": 1, "name": "The box on the beach", "month": 1,
     "event": "bonfire on the beach"}
  ],
  "days": [
    {"day": 1, "week": 1, "kind": "wish",  "with": "nori",  "at": "beach", "level": 3, "fits": "kind"},
    {"day": 2, "week": 1, "kind": "small", "with": "neko",  "at": "beach", "level": 3, "fits": "curious"},
    {"day": 5, "week": 1, "kind": "big",   "with": "nori",  "at": "home",  "level": 6, "fits": "brave"},
    {"day": 6, "week": 1, "kind": "weekend", "with": "nori", "at": "beach", "level": 2, "fits": "silly"}
  ]
}
```

`kind` is `wish`, `small`, `big`, `weekend` or `feast`. `level` is how hard
the moment is, on the same scale as the score. `fits` is the tone that
helps most.

`hill` (FS002b) is what the far hill does that day, and only the
days the words name it have one. It is one of `gone`, `ear`, `eye`, `tail`,
`head`. A day with no `hill` is still. The days, read from the words:

```json
{"day": 131, "week": 19, "kind": "big", "with": "luna", "at": "tower", "level": 12, "fits": "brave", "hill": "eye"}
```

The days that get one (day: hill): 110 tail (it rolled over), 131 eye (it
lifted an ear, Luna says "Him"), 133 ear, 144 eye (it looked up), 147 tail,
162 to 166 gone, 173 eye (it blinked at me), 180 head. Copy the other keys
of the day's line from the file as they are; only `hill` is new. Day 7 ("a hill
shaped like a cat slept too") and day 138 ("kept still") stay still. `head`
is day 180's alone. The story check refuses a value outside the list, a
`head` on another day, and a `gone` that is not in week 24. The list and those
two days are `HILL`, `HILL_HEAD_DAY` and `HILL_GONE_WEEK` in `island_story.py`.

What the built file holds (T004):

- **One line per week and per day**, so a diff shows one change per line.
- **The feast** is the Sunday of weeks 4, 8, 12, 16 and 20, and day 180 (the
  Friday of week 26). Week 26 has no weekend and no event.
- **The levels** start as a first guess: `3 + (week - 1) // 3` for a wish or
  a small moment, 3 more for the big moment, 1 less for a weekend, 1 more for
  a feast. So week 1 runs 2 to 6 and week 26 runs 11 to 14. The test player
  (T008) shows if they fit the bar, and a change goes here, in the data.
- **The twins** are two ids. A day "with the twins" names one of them,
  `pico` or `poco`.
- **The story check holds the plan** even before a week is written: 180
  days, each in its week, the right kind, a real tone, a whole number for
  the level, and nobody and no place before its week.

### `weekNN.json`: the words of a week

One file per week, two digits (`week01.json`). Each day repeats `with`,
`at` and `fits` from the plan, so the check can prove they agree. One whole
day:

```json
{
  "week": 1,
  "name": "The box on the beach",
  "days": [
    {
      "day": 1,
      "kind": "wish",
      "with": "nori",
      "at": "beach",
      "fits": "kind",
      "news": "A box washed up on the beach. Something inside it squeaks.",
      "moment": "Captain Nori knocks on the box. I want to peek out. One eye only.",
      "pep": {
        "brave": "One eye is a great start.",
        "kind": "He knocked so softly. He must be nice.",
        "silly": "Peek like a tiny submarine."
      },
      "turn": {
        "great": "{name} peeks out. Nori tips his hat and grins.",
        "ok": "{name} peeks, squeaks, and hides again. Nori waits.",
        "oops": "{name} peeks out so fast the box rolls over."
      },
      "evening": {
        "great": "He had a hat with a fish on it! I saw it with one eye.",
        "ok": "I saw his boots. Big boots. Tomorrow maybe his face.",
        "oops": "I rolled. The sky was where the sand was. I am fine."
      },
      "answers": {
        "comfort": "You were so brave for a first day.",
        "teach": "Next time, peek slowly. Like a sunrise.",
        "laugh": "Nori must think you are a box with ideas."
      }
    }
  ]
}
```

- `pep` has three of the four tones, and always the one that fits.
- `answers` show after any of the three evenings, so a reply must read
  true after Great, Ok and Oops. It may joke about the day, never about
  what only one outcome did (a fall, a lost hat). F026 checked every day
  by hand on 2026-10-08.
- The Smiski's own name is never written in. A line says `{name}`, and
  the rules fill it in.
- Bar part 2 gives the limits: news 90 letters, a pep talk 60, any other
  line 120, two sentences, 14 words a sentence, no em dash. A sentence
  ends at `.`, `!`, `?` or `…`.

### The loader and the story check (built, T003)

`homectl/island_story.py` holds both. The rules read the words with it, and
the check holds the words to the bar.

```python
from homectl import island_story
story = island_story.load()            # {"cast", "places", "plan" (None until T004), "weeks": {1: {...}}}
day = island_story.day_words(story, 3) # the words of story day 3, or None when its week is not written
result = island_story.check()          # {"faults": ["week 01 day 2 pep.kind: is 64 letters, more than 60"], "weeks": [1], "days": 7}
```

- **Run it:** `.venv/bin/python tools/island_story_check.py`. It prints each
  fault and exits 1, or prints what it checked and exits 0. With no week
  written it says "no week is written yet" and passes.
- **The week names** come from the numbered list under "The story" in
  `design/GAME.md` (`game_week_names()`), never from a copy.
- **A capital letter in the middle of a sentence is a name.** It must be a
  word of a cast name ("Captain", "Nori"), or "I", "OK", "Smiski" or a day of
  the week. That one test catches a real person and a brand.
- **A capital word that starts a sentence or a quote is a name too,** unless
  `/usr/share/dict/words` holds it (with -s, -es, -ed, -ing, -ly taken off,
  and "our" read as "or") or it is in `SOUNDS` ("Oops", "Hmm", "Yay"). So
  "Gerald waves." fails and "Clouds roll by." passes. A word with an
  apostrophe ("Don't") is let by. A Smiski sound the list lacks goes into
  `SOUNDS`, and a name goes into the cast.
- **No dash as a pause:** an em dash, an en dash (–) or two hyphens fail.
- **Nobody before they arrive:** the last word of each cast name ("Tofu")
  may not appear in a week before its `arrives`.
- **A written week needs `plan.json`** (built in T004). The words are held to the plan's
  `kind`, `with`, `at` and `fits`. A month's last weekend may be `weekend`
  or `feast`, and day 180 may be `big` or `feast`.
- **The hard words** are `HARD_WORDS` and `HARD_PHRASES`, from the bible's
  list. "roll" is left out, because Mochi's roll of bread is in week 3.
- **A day starts with its news.** Two days in a row may not share the first
  two words of the news (`START_WORDS`).
- **The news is not about you.** You are the mentor, and the Smiski has its
  own name. A news line, a free day's news and a season's line may not say
  "your" or "yours" (`NEWS_YOUR`). Name the Smiski's things with `{name}`:
  "TJ slept on {name}'s doormat".
- **A great evening says a new thing.** It may not tell the great turn
  again: `echo(turn, evening)` counts the words both lines have over the
  words either has, with the small words out (`ECHO_SMALL`), and
  `ECHO_MAX` (0.5) or more is a fault. Add a feeling, a joke or a callback:
  the turn "Tofu sits on the swing, and {name} gives one tiny push" has the
  evening "Tofu wants another go tomorrow. I will push a little less tiny."
- **No real brand or place, in any case.** A capital "Nike" already fails as
  no name in the cast. `BRANDS` catches the small one too: "new nike shoes"
  and "go to disneyland" fail with "names the real brand or place". The
  list is short on purpose. Add a word to it when a review finds one, and
  never a word the island uses for itself.
- **Every place's node is in `NODES`** of `plan.js`, read with `node`
  (`island_nodes()`).

## The door

`server.py` serves the game the way it serves the remote. Read
`sso_role`, `page_allowed` and `api_allowed` near its top first.

| Route | Answers | Item |
|---|---|---|
| `GET /island` | the phone page, with the token baked in like `_serve_remote` | T013, built |
| `GET /island/state` | the view | T012b, built |
| `POST /island/act` | the new view, or a refusal | T012b, built |
| `GET /island/tv` | the TV message (below) | T026, built |

- **Who asks.** The server, never the page, names the player. Before the
  handler runs, `_handle` puts `query["player"]` in, after popping any copy
  the client sent (as it does for `role`). Through the public door that is
  `sso_role(self._sso())`; on the Wi-Fi with the token, from this machine,
  or with a device key, it is the owner.
- **The owner only.** `ISLAND_PLAYERS = {OWNER: "owner"}` in `server.py`
  maps a role to a player id. A guest never gets this far: `api_allowed`
  refuses any path not on the guest's list with a 401. A role that is past
  the gate but not in `ISLAND_PLAYERS` is refused with a 403. That is
  the one line to change when Chris lets a guest in (C003), and T048 makes
  it map each person to their own id. None of the `/island` paths go in
  `GUEST_PATHS` or `REMOTE_PATHS`.
- **A test player and a test clock, in dev only.** When
  `devmode.ACTIVE` and the request is from loopback and not proxied,
  `?as=NAME` names the player and `?at=2026-10-09T18:00:00-07:00` sets
  `now`. Anywhere else both are dropped. The phone check and the tests use
  them to play two players and a whole day in seconds.
- **The handler** is two lines in `ROUTES`, the rest is in `island.py`:

```python
"/island/state": lambda q, b: _island(q, None),    # in ROUTES["GET"]
"/island/act":   lambda q, b: _island(q, b),       # in ROUTES["POST"]
```

What is built (T012b), in `server.py`:

- **`_handle` names the player** for any `/island/` path, before the
  handler runs. It pops `as`, `at` and `now` from the query, always. It puts
  `query["player"]` in from `ISLAND_PLAYERS`, and `query["now"]` only for a
  test clock. A role not in `ISLAND_PLAYERS` gets `403 {"ok": false,
  "error": "The island is not open to you yet."}`.
- **A post through the public door needs `X-Jarvis-Remote: 1`**, as the
  intercom does, or it gets a 403. The Google cookie rides on a post that
  another site starts, and that site cannot add the header. The phone page
  (T013) sends it on every post, the way `web/remote.js` does.
- **`_island(q, body)`** is the handler. A look (`GET /island/state`) loads
  the file and writes nothing; with no file it shows a new island that is
  not saved. An action runs `island.act` inside `ISLAND_STORE.update`, so a
  refusal writes nothing. Both answer `island.view` at `now`.
- **A new island's seed** is the time it was made, in whole seconds.
- **A broken file** adds `"broken": "island.broken-20261007-072537.json"`
  to the view, so the page can tell the owner the old island was kept.
- **The test clock** must carry its zone (`-07:00`). Without one it is a 400.
- **`ISLAND_STORE`** is one `island_store.Store()` in `server.py`. A door
  test patches it to a file in a temporary folder
  (`tests/test_island_door.py`).

A real day through the pretend room, as a test player:

```python
go("/island/act?as=pat&at=2026-10-09T09:00:00-07:00", {"action": "start", "name": "Pip", "house": 9})
go("/island/act?as=pat&at=2026-10-09T09:00:00-07:00", {"action": "sleep"})
# 400 {"ok": false, "error": "Read the news first."}
go("/island/state?as=pat&at=2026-10-10T08:00:00-07:00")
# 200, step "news", day 2 (after read, pep, answer and sleep on day 1)
```

- **The pretend room.** `gameloop/serve.sh start` serves all of this on
  `http://127.0.0.1:18160` in the dev profile, so it reads and writes
  `var/island.dev.json`. Reach it with `urllib.request` or Playwright, not
  `curl`.

## The phone page (built, T013)

`GET /island` serves `web/island.html` behind `page_allowed` and
`ISLAND_PLAYERS`, with `__TOKEN__` filled in. `/island.js` and
`/island.css` are in `ISLAND_ASSETS` in `server.py`, open like the remote's
script, because they hold no secret.

- **It draws the view and decides nothing.** With `smiski: null` it shows
  the first visit: a name box, the free `houses` as buttons, and Start
  (live once both are set). Otherwise it shows the name, `Day N`, the step
  name and the mood word, the four needs, the card, the `picks`, `later`,
  and a button for each action in `can` that has a word in `LABELS`
  (`walk` waits for its own item).
- **The words it adds** are labels only: the card titles in `TITLES`, the
  needs, and the mood word (`MOODS`, for mood -2 to 2).
- **A refusal** shows the server's `error` under the card, in plain words.
- **Every post sends `X-Jarvis-Remote: 1`**, and the token when it has one.
- **`?as=` and `?at=`** in the page's own address pass on to every call, so
  a phone check can open `/island?as=tester&at=2026-10-09T09:00:00-07:00`.
- **Light and dark** follow the phone (`prefers-color-scheme`).
- **The Smiski up close (T013b)** is drawn in `<canvas id="me">` by
  `design/village/figure.js`, the same file theme 78 is built from.
  `server.py` serves it, `ink.js` and `smiski.js` at `/island-art/<name>`
  (`ISLAND_ART`, a closed list, open like the page's script). three.js
  comes from the CDN by an import map, as in `mock-today.html`. The pose is
  picked in `island.js` (`POSE`): `out` walks, `evening` chats, `asleep`
  and `care` sit, `coax` hugs; otherwise it hugs when mood is below 0,
  waves above 0, and stands at 0. It paints again only when the pose or
  `wear` changes. The tile's colour is `--stage` in `island.css`.
- **The blink (built, T018b).** `drawSmiski` in `web/island.html` paints the
  pose twice: eyes open on `#me`, and eyes shut (`shut: true` in a figure of
  `show`, `makeSmiski({shut})` in smiski.js, a thin line where the dots
  were) once into a hidden canvas, which becomes a picture in `--shut` on
  `#me-box` and is thrown away. CSS `.me::after` lays it over the open one
  and shows it for a moment every 4.7 s (`blink`), twice in a row now and
  then. No frame is drawn between poses. Less motion: no blink. Theme 78
  never asks for `shut`, so the TV page is unchanged.
- **The page's states (built, T018b).** `#status` says "Loading" until the
  first view is drawn. If that first call fails, it shows the server's
  `error` (or "No connection. Try again.") with a **Try again** button
  (`#retry`). A failure after the first view still shows under the card
  (`#error`). `#offline` ("Offline") follows `navigator.onLine` and the
  `offline` and `online` events; back online, the page asks for the view
  again. Story with no days in any week shows `#story-empty` ("No days
  yet."). `tools/island_rpa.mjs` checks each one, and the blink, and
  less motion.
- **Today feels alive (built, T018).** The canvas sits in `#me-box` and breathes (CSS `breathe`,
  3.6 s). After the server says yes to a Pat or a Snack, `fx` in
  `island.js` (`FX`) puts a heart or a rice ball in the box: the heart
  rises from its head and fades in 1.1 s, the rice ball shrinks away in
  four bites by its hand in 1.2 s, and each removes itself at its end. A
  card whose kind or words changed gets the class `new` and slides up in
  320 ms; the same card drawn again stays still. With less motion asked
  for (`prefers-reduced-motion`), there is no breath, and the card, heart
  and rice ball only fade. All of it is drawing: nothing here asks the
  server or decides a rule. `tools/island_rpa.mjs` checks the slide after
  a pep talk, the snack, the heart, and that both are gone 1.4 s later.

### The Story tab (built, T037)

`GET /island/story` answers `island.path(isl, player, now)`, behind the
same door as `/island/state` (owner only, `?as=` and `?at=` in the dev
profile). It works on a copy and writes nothing. `GET /island/friends`
(M003, see "The Friends tab") stands behind the same door.

```json
{"ok": true, "player": "owner", "week": 2, "weeks": [
  {"week": 1, "name": "The box on the beach", "state": "done", "days": [
    {"day": 1, "pep": "One eye is a great start.",
     "turn": "Pip peeks out so fast the box rolls over.",
     "evening": "I rolled. The sky was where the sand was.",
     "answer": "One eye on day one. That is plenty."}]},
  {"week": 2, "name": "The doormat", "state": "now", "days": []},
  {"week": 3, "name": "Warm bread", "state": "later", "days": []}]}
```

- **`state`:** `done` before the story day's week, `now` for it, `later`
  after. After day 180 every week is `done`.
- **`days`:** one per `log` row of that week, in order, for `done` and
  `now` weeks. A `later` week has none. The lines are the words of the
  player's own picks: its `pep`, the `turn` and `evening` of its turn, and
  its `answer` (None when it went to bed untold). `{name}` is filled.
- **The page** (`web/island.html`) has three tabs, Today, Story and Closet,
  shown once the Smiski exists. Story fetches the path each time it opens. A
  `done` or `now` week with days is a `<details>` (the `now` one open); a
  week with no days is its number and name only. Friends joins the tab row
  when T033 is built.

### The Closet tab and the roll (built 2026-10-09)

Chris, 2026-10-09: "rolling for outfits and cool new stuff like skateboards,
light sabers, and outfits", then "build all the cool artifacts that we can
collect i want like 100 of them with different rarities".

- **The list is one file:** `design/village/items.js`. Each row is a thing:
  its id, its name, its slot (head, face, neck, top, back, hand, ride,
  shoes, friend), its shape, its rarity (0 Common to 4 Legendary) and its
  colours. There are 128.
- **After a change to the list, run two commands.**
  `python3 design/village/build_theme.py` builds the TV page. Then
  `node design/village/items_json.mjs --sheet` writes the list for the rules
  (`story/items.json`), the list for the phone (`web/island-items.js`) and
  one picture of each thing (`web/island-items.webp`). A test fails when the
  written lists and `items.js` differ.
- **The shapes** are `design/village/gear.js`: one small function for each
  kind of thing. Clothes that grow with the body (tee, hoodie, beanie,
  shoes, chain) are not there: `smiski.js` grows them, and the item gives
  the colour. A new kind of thing needs a function in `KINDS`.
- **Where a thing sits.** `bake.html` writes the joints of each pose (head,
  chest, hands) beside the built figures. `gear.js dress()` puts each thing
  on its joint. A ride (a board, a carpet, a cloud) lifts the figure, and
  only while it stands or walks. A thing in the hand is left out while the
  hands are busy (carry, hug, pat).
- **The rules** are the closet part of `homectl/island.py`. A roll costs
  `ROLL_COST` (25) shells. The dice are the island's own (`rng` with the
  roll's number), so one island always rolls the same things. `ODDS` in
  `items.js` sets the chance of each rarity: about 56, 27, 12, 4 and 1 in a
  hundred. After nine rolls with nothing Rare, the tenth is Rare or better
  (`PITY`). A thing it has pays shells back (`BACK`: 10 to 100).
- **Shells.** A new Smiski has 100 (`START_SHELLS`). The evening's answer
  pays 30, and 5 or 15 more for a day that went Okay or Great. A Smiski
  from before the closet gets its 100 the first time the closet is read
  (`closet()`). No money buys shells.
- **`view()` has `closet`:** `shells`, `cost`, `owned` (ids), `wear` (ids),
  `rolls`, `last` (`{n, item, new, back}` of the newest roll, or null) and
  `of` (how many things there are).
- **The page** (`web/island.js` `drawCloset`) draws every thing by slot. A
  thing not found yet is a faint tile. A new `last.n` shows the card once.
- **The town** gets the ids in `wear` of the TV message, as before.
  `game.js outfit()` turns them into grown clothes with colours and a list
  of shapes; `folk.js` dresses the player's figure with them.
- **Names.** A light sword is called a Light Sword. The other name belongs
  to a film company.

## The message the TV page takes

Theme 78 (`design/village/theme.html`) takes window messages today. Its
listener (`theme.html`, the `addEventListener('message', ...)` near line
151) reads three keys: `orbit` (passed to `view.set` in `orbit.js`: `turn`,
`tilt` 8 to 80, `zoom` 0.7 to 3.5, `hold` seconds, 8 by default), `layout`
and `look`. `tvos/standby.js` sends `{room, bare, home, run, layout}` from
`postTheme()`; it does not send `orbit` yet.

The game adds one key, `island`. `standby.js` reads `GET /island/tv` every
few seconds **only while theme 78 is the theme on screen**, and posts it
with the rest. With no `island` key the page is the screensaver it is
today. The page asks for nothing by itself.

As built (T026): `server.py` `_island_tv` answers `island.tv(isl, now)`
for the saved island, and writes nothing. `standby.js` `islandFeed({read,
post})` reads once when theme 78 opens, then every `ISLAND_EVERY` (5000 ms),
and stops the moment the theme turns, closes, or an app covers it
(`pause`). `postTheme()` adds `island` only while the frame is theme 78.
The read is the page's own: `tvos/os.js` passes
`islandRead: () => api('/island/tv')`, so it carries the bedroom's token.
The living room's page passes none, so the P3 reads nothing; the living
room gets the island by the push (`_living_island_push`). Test:
`tests/test_island_tv_read.py` runs the feed in node on a fake clock.
FD002 added `named` and `weather`; `scene` is not in it yet.

```json
{
  "island": {
    "v": 1,
    "smiskis": [
      {"id": "owner", "name": "Pip", "body": 17, "house": 7,
       "wear": ["tee", "beanie"], "state": "walk", "to": "c4"}
    ],
    "named": {"mochi": {"body": 42, "at": "c4", "name": "Mochi"},
              "tofu": {"body": 47, "at": null, "name": "Tofu"}},
    "scene": {"n": 12, "who": "owner", "with": "mochi", "at": "c4",
              "turn": "great", "line": "Pip said hi to Mochi!"},
    "find": {"n": 3, "who": "owner"},
    "look": {"n": 88, "turn": 0.4, "tilt": 30, "zoom": 1.5},
    "steer": {"n": 301, "who": "owner", "x": 0.3, "y": -1},
    "weather": "rain",
    "feast": null,
    "arrival": false,
    "hill": {"day": 131, "here": true, "does": "eye"}
  }
}
```

- **`with`, `does`** (M001) sit on a player's Smiski while it is with
  another player's Smiski: `{"id": "owner", ..., "to": "j3", "with":
  ["friend1"], "does": "sit"}`. Absent when it is alone. See "Two players
  who both came meet".
- **`hill`** (FS002b) is the far hill, the giant TJ out at sea.
  `day` is the owner's story day, `here` is `false` on days 162 to 166, and
  `does` is `null` (still) or one of `ear`, `eye`, `tail`, `head`, read
  from that day's `hill` in `plan.json`. With no players yet it is
  `{"day": 0, "here": true, "does": null}`. After day 180 it is still (`does: null`): the
  head lifts on day 180 alone. `island.hill()` makes it, and
  `HILL_DAY_OF` in `island.py` says whose day it keeps (the owner). With no `island` key at all
  (the plain screensaver) the page draws the hill still and here.
  On the page (FS002c): folk.js `makeHill()` builds the giant TJ once, in
  `TJ_COAT`, fused into five shapes, at `HILL` in plan.js (x 46, z -3.5, past the
  lighthouse; not in `extent()`). game.js `take` calls `on.hill(here)`;
  theme.html keeps the answer in `holder.dataset.hill` (`here` or `gone`)
  and, each frame, shows the hill only when it is here and the camera is
  on the far side (`camera.position.x < 0`). From its own side it would lie
  in front of the town. Test: `tests/test_far_hill_on_tv.py`.
  His move (FS002d): game.js calls `on.hill(here, does)`, with `does` a
  string or null. plan.js `hillMove(does, seconds)` gives 0 at rest and up
  to 1 mid-move: one move of `HILL_MOVE.for` (5) seconds every
  `HILL_MOVE.every` (120), starting 60 seconds into each round of the page's
  `clock`. A `does` not in `HILL_MOVE.does` is always 0. folk.js keeps four
  parts out of the hill's fuse (head, one ear, one eye, tail, each fused on
  its own: five draws in all) and `poseHill(hill, does, k)` turns them:
  the head rises 0.7 and tips up, the tail lifts out of the water and
  sweeps, the ear on his -z side tips out (about x: the camera looks along
  his length, so a turn about z does not show), and the eye on his +z side
  grows from a line to a round dark eye. From the far side the camera sees
  the -z ear and the +z eye; the other two stay still.
  theme.html poses him only while he shows, and skips the call while he is
  at rest and was at rest. `?hill=tail` puts a still picture mid-move.
  Test: `tests/test_far_hill_moves.py`.
- **`named`** (FD002) is made by `island.named(isl)` on the owner's story
  day (`HILL_DAY_OF`). Each named one with a body is at the node of its
  `home` place, and the friend of the day (`with` in `plan.json`) is at the
  node of the day's `at` place instead; a day `at` "home" puts it at the
  owner's door (`h<house>`, by `_node`). Before the week it `arrives`, `at`
  is `null`. The page keeps each one near that node (`life.keep`), so the
  town shows who lives where. About 900 bytes with one player. Test:
  `tests/test_island_tv_read.py`. **`weather`** is `isl["weather"]`.
- **`feast`** (T066) is `null` on most days. On the owner's story day that
  `plan.json` names a `feast` (days 28, 56, 84, 112, 140, 180) it is
  `{"day": 28, "at": "sr2", "last": false}`: `at` is the node of that day's
  place (`places.json`), and `last` is `true` on day 180 alone.
  `island.feast()` makes it and, like the hill, keeps `HILL_DAY_OF`'s day.
  The page part is "The feasts on the TV" below.
- **`arrival`** (T027e) is `isl["town"]["arrival"]` as a bool: `false`
  until a night's town event brings a new arrival, then `true` for good.
  game.js `take` calls `on.arrival(bool)` once each time it changes; a
  message with no `arrival` keeps what is there, and anything but `true` is
  no box. town.js builds a gift box with a red ribbon and a bow
  (`gift`, at `sand(40, 0.95)` on the right beach, twice a Smiski's height).
  It is not fused, so it can hide, and it is hidden until then;
  `town.userData.arrival(on)` shows it. Picture:
  `shots/tv-arrival-box.jpg` (a crop of 3840 by 2160). Frame cost: 16.7 ms
  median and 95th at both sizes, the same as with no box. Test:
  `tests/test_island_arrival_tv.py`.

- Each of `scene`, `find`, `look` and `steer` has a counter `n`. The page
  acts when `n` is new and ignores a repeat, so a read every few seconds
  never plays a scene twice.
- `state` is from the saved island. `to` is a node id in `NODES`.
- `named` holds each named one with a body (`cast.json`): `body`, and `at`,
  the node of its place (`places.json`), or `null` while it is not on the
  island (Tofu before week 17). The server decides `at`, so the TV page
  holds no story data. TJ has no body and is not in it. The small TJ is
  `makeCat` in `cat.js`; the giant TJ is the `hill` key.
- `name` on a Smiski and on a named one is the word over its head
  (T023). The page cuts it to 12 letters. A named one's `name` is its
  `name` in `cast.json`; FD002 put it in the message.
- The name is the only text a player typed. Nothing else a player typed is
  in the message.
- `look`, `fly`, `steer` and `let_go` take the faster path, the island's
  message door (T073b, "The island app on the TV" above), not this read.

## Theme 78, the parts the game joins

- **The build.** `design/village/build_theme.py` inlines
  `PARTS = ["ink", "plan", "close", "orbit", "town", "pack", "cat", "life", "game", "folk"]`
  into `theme.html` and writes `design/screensavers/78-smiski-town.html`.
  Commit the built page with every change. The island app is built from
  `APP_PARTS`, which is `PARTS` and `cycle` (day and night, below).
- **Day and night** (built, D001). `design/village/cycle.js` turns the sky
  once in 20 minutes, as in Minecraft: 10 minutes of day, 1.5 of sunset,
  7 of night, 1.5 of sunrise. `phase(ms)` gives `{minute, part, t, dark,
  warm, sun, moon}` from the time it is handed, never from the clock: the
  minutes since 1970 modulo 20, so both TVs and the phone show the same
  sky. `tint(p)` is the colour multiplied over the picture: white by day,
  `[92, 116, 196]` at night (deep blue, never black). `makeSky(canvas)`
  puts the tint, 70 stars, the sun and the moon as page parts right over
  the canvas and under the names. The sun and moon cross the band of sky
  above the sea (`view.horizon()`) and set behind it. The band ends at the
  real sea line and is never held to a least height: close up (a fly, a
  find, the follow) the sea line is above the top of the picture, so the
  band is 0 px and the sun, moon and stars are not drawn (F009). Only the app has it:
  theme 78 holds no `cycle`, so the screensaver keeps the day (Chris,
  2026-10-06). `theme.html` asks `typeof cycle` and draws the sky each
  frame of `Frame.loop`. For a check or a picture, `?cycle=15` or the
  message `{cycle: 15}` holds the sky at minute 15 of the 20 (midnight);
  `{cycle: null}` lets it turn again. Noon is 5, sunset 10.75, sunrise
  19.25. Tested by `tests/test_island_cycle.py`.
- **The town at night** (built, D002; the lights are D002b). `life.night(dark)`
  hands the town the sky's `dark` (0 to 1). Past `BED` (0.4, in `life.js`)
  each Smiski that is not up walks to its own door when its current thing
  ends and sleeps inside (a `hide` step with `night: true`). One already in
  its own home stays in. At sunrise each one comes out at its own time in
  the first minute (`id * 0.618 % 1 * 60` seconds). Up at night: the five
  folk in `OWLS` (they only sit on the rim, on a bench, or stroll), the
  skaters, the two guards, and a player's Smiski (`who.order`). Nobody up
  asks a sleeper to talk (`alone`). A named one (`keep`) stays at its place
  for now. `theme.html` calls `world.night(p.dark)` each frame with the sky,
  and once before `world.skip`, so a town opened at night is already in
  bed. Theme 78 has no `cycle` and never calls it, so its town keeps the
  day. With seed 13 about 47 of 50 are out by day, 11 at midnight, and 45
  to 48 a few minutes after sunrise. Checked by `life_check.mjs` (a whole
  turn of the sky, with the watch for pops and slides) and
  `tests/test_island_town_night.py`.
- **The lights at night** (built, D002b). In the soft toy look (`moving`)
  the night's tint is drawn in the 3D picture, not as a page layer:
  `plain(renderer, scene, camera, tint)` in `ink.js` draws the town without
  the `GLOW` layer (layer 2), multiplies the tint over the whole canvas with
  one flat square, then draws only the `GLOW` layer on top. On that layer:
  each lamp's globe, each lit window pane (`doors[i].lit`, shown while
  somebody is in), the lighthouse's lantern, and `town.userData.lights(k,
  t)`: a soft halo on each lamp and the lantern, and the beam (two pairs of
  crossed fans that turn once in 8 seconds). `k` is the sky's `dark`; under
  0.02 the halos and the beam are hidden, so by day they cost nothing.
  `theme.html` `skyNow()` sets `nightTint` and calls
  `turns.show(p, row, true)`, which turns the page tint off so the town is
  not dark twice. The drawn look keeps the page tint, and its glows are
  dimmed with the rest. Theme 78 never calls `lights` and has no tint. The
  pen pass sees `GLOW` too, so a lamp keeps its outline. Checked by
  `night_check.mjs` (a clear globe at midnight is at least 85% as bright
  as at noon) and `tests/test_island_cycle.py` (`TheLampsGlowOverTheNight`).
  To give a new thing a glow, `mesh.layers.set(GLOW)` before `fuse(town)`.
- **The town's Smiskis.** `CAST` in `plan.js` makes 50, by index 0 to 49,
  with `{id, x, z, turn, start, wear, job, home, friends}`. `makeLife` in
  `life.js` adds `node, place, plan, step, hidden, show`. A Smiski is told
  what to do through `who.plan`, a list of steps (`walk`, `hold`, `hop`,
  `face`, `call`, `hide`, `tag`, `skate`); when the list is empty,
  `decide(who)` picks something from `DO`.

### A player's Smiski in the town (built, T021)

- **`game.js`** has `makeGame(life)`, which gives `{take, mine}`.
  `take(msg.island)` reads `smiskis` and calls `life.drive` for each one.
  It decides nothing. `theme.html` makes one game next to the town's life
  and passes it every `island` message. For a check, `?island=<JSON>` in
  the address does the same once, before `?skip=` runs the town on.
- **`life.drive(body, {state, to, house, wear})`** in `life.js` takes the
  Smiski at `body` out of the town's own life for good: its job becomes
  `folk`, it has no friends and no board, and nobody stops it or calls it
  to join in. `house` (an index into `HOMES`) becomes its home. `wear` is
  `{piece: true}`, made by `outfit(list)` in `game.js`; `folk.js` makes its
  figures again when `wear` changes. The same order twice changes nothing,
  so a read every few seconds is free. A new order stops what it does and
  starts the new one; out of a house it walks through its door first, and
  from behind its house it walks back round the side first.
- **The states.** `walk`: to the node `to` (or its door), then it looks
  about there. `pier`: to one of the town's two spots at the end of the
  pier (`PIER_SPOTS`, places 57 and 58, one stands and one sits), or just
  short of them if both are taken. `hide`: round one side of its house to
  the back, and it peeks about. `HIDE_WAYS` in `life.js` holds the way for
  each house (all 28 homes have one). `home`: in through its door, out of
  sight. `ferry`: to the end of the pier, a wave, and gone. A first
  message that says `ferry` puts it out of sight at once. `practise` and
  `out` are a walk to `to` for now.
- **Any of the 50 can be a body.** The rules pick from all the bodies the
  named ones do not use, so a body can be a skater or a Link. `drive`
  makes it plain folk, and the player's outfit takes the place of its own.
- **An outfit piece shows only on a pose that has it.** The built figures
  (`PACKS` in `plan.js`) carry a helmet and a board only in the `ride`
  pose, so `wear: ["helmet"]` shows nothing on a walker yet. T027 owns
  outfits on the TV.
- **The named ones (T022).** `take` passes `named` to `life.keep(body,
  at)`. One on foot then sits or stands at a free spot within 2.6 of its
  point, or stands a step from the point (its own step, so Nav Nav and McGov
  do not stand in one another) and looks about. Nobody stops it on the
  way, but a friend may sit beside it and talk. A skater (Rail) stays on
  its court and the guards (Sir Gorran, Sir Tibb) at the hall's door, as before.
  `at: null` takes it off the island until a message gives it a place.
- **The check.** `life_check.mjs` keeps the named ones for 600 s and fails
  when one on foot is near its point less than 80% of the time, when Tofu
  shows before it arrives or is not on its beach after, or when two of them
  stand in one spot. It also drives one body through every state from
  each of the 28 homes, with a skater's, a Link's and two folks' bodies,
  and fails if it ends up in the wrong place, in the sea, or in a house.
  An order to or from a far village home gets 240 seconds, as one from
  another island does, since the way there crosses two bridges.
- **Names over heads (T023).** `labels(where)` in `game.js` gives the
  names to show now, each `{key, text, x, y}` in stage dots, and
  `makeTags(holder)` draws them as small boxes (`.sk-name` in
  `theme.html`) moved each frame. `where(x, y, z)` in `theme.html` turns a
  point of the town into a stage dot with the camera. A player's Smiski
  always has its name; a named one only when its figure is at least
  `NAMES.close` (60) stage dots tall, so only when the camera is near.
  The size is the larger of the figure's height on the screen and the
  same length laid flat on the ground, so a camera that looks straight
  down (the close camera over roofs) still gives a name (FT002,
  `shots/tv-luna-tower.jpg`);
  nobody hidden has one. The player's name goes first, then the nearest.
  A player's name that would cover one already placed moves up a name's
  height at a time, up to `NAMES.stack` (4) names high, so three who sit
  0.6 apart stack their names (FD006, `shots/fd006-picnic-3.jpg`); a
  named one's name that would cover one is left out instead. `NAMES.font`
  (30 stage dots) is the one size: capitals measure 44 dots on a 3840 by
  2160 picture, the bar asks for 28. With no message there is no name and
  no work. To measure: open the page at 3840 by 2160 with `?island=`,
  send `{orbit: {zoom: 3.5, tilt: 22, hold: 999, now: true}}` through `view.set`,
  and count the green rows inside each `.sk-name` box
  (`shots/tv-names.jpg`). `life_check.mjs` checks the rules with a plain
  camera.
- **TJ the cat (T022b; he was Neko until FS001).** `cat.js` has `makeCat(seed)`, which gives
  `{show, step, time, where}`. It needs no `three`. `makeLife` makes the
  cat and steps it with the town, so `life.cat` is always there and
  `skip` moves it too. The cat has its own dice (from the same seed), so
  the 50 live the same day with or without it. TJ walks a ring round the
  fountain (`CAT.walk`, 1.38 from its middle), sits, washes a paw, naps,
  and hops up on the back of the rim (`CAT.back`, 125 to 235 degrees,
  where no seat is). It stops only at the back (`CAT.rest`, 100 to 260
  degrees), because at the front the Smiskis cross its ring on the way
  to the rim's seats. `show` is `{x, y, z, turn, pose, step, tail}`, with
  a pose of `walk`, `sit`, `wash` or `nap`. `makeNeko` in `folk.js` draws
  it as 14 small round shapes (`CAT_POSES` holds each pose), about
  half as tall as a Smiski. Since FS003 it looks like Chris's cat
  (`design/village/story/tj/`): white, with a black cap that leaves the
  face white, one black patch across the back and a bushy black tail. The
  colours are `TJ_COAT` in `folk.js` (`shots/tv-tj.jpg`). It moves with its own soft patch on the ground. With it a
  frame costs 2.6 ms on this laptop (`bench.sh 200 2`; bar: 8). The town decides nothing about TJ from the
  message: the cat's lines in the story are words only, and TJ in a
  scene (sitting on a head, T025) is not built (`shots/tv-neko.jpg`). The code
  keeps the old word where it is a name for the machine (the id `neko`,
  `makeNeko`, `shots/tv-neko.jpg`); every word a person reads says TJ, and
  `tests.test_island_story.TheNames` fails on an old name in a page or a check.
### Find and the close camera (built, T024)

- **What a player sees.** A new `find` counter flies the TV's camera down
  to that player's Smiski in 2.5 seconds. It stays 15 seconds about 14
  units away, so the Smiski is a fifth of the picture's height, and
  follows it as it walks. Then it flies back up in 2.5 seconds to the
  circle, which waited where it was (`shots/tv-find-in.jpg`,
  `tv-find-stay.jpg`, `tv-find-out.jpg`).
- **`close.js`** holds all of it and needs no `three`. `CLOSE` holds the
  numbers (`far`, `tilt`, `up`, `fly`, `stay`). A pose is `{turn, tilt,
  far, aim}`, the way `orbit.js` puts its camera. `makeClose(spot)` gives
  `step(dt, circle)`, which returns the pose to use, or null when the
  flight is over. `BLOCKS` is each house and the tower, lighthouse and
  mill as an upright round box; `inside(point, pad)` and `clear(pose,
  pad)` test a point and a line of sight against them and the ground.
- **How it stays out of houses.** It starts at the turn nearest the
  circle's from which the Smiski is clear (`closeAt`). When a house comes
  near the line, it rises (at most 40 degrees a second) and comes down
  again; it turns only from 66 degrees up, above every roof. On the way
  in and out it keeps the circle's tilt until near, and goes up over
  anything it would cross. Houses count a unit wider and taller when it
  decides, so it rises early.
- **`orbit.js`:** `view.find(spot)` starts a flight (`view.fly(at)` the
  same to a place, with `PLACE`), `view.busy()` is
  true while it runs. While busy the camera's near limit drops from 20 to
  a quarter of its distance; without that the ground under the close
  camera is cut away (the first stay picture was half white).
- **`game.js`:** `take` keeps the last `find.n`; a new one sets the body,
  and `game.find()` hands it out once. `game.spot(body)` is where its feet
  are. A `find` for a Smiski that is not in `smiskis` does nothing.
  `theme.html` calls `seek()` after each message and once at load.
- **The line (built, T024b).** A `find`'s `line` (and a `scene`'s, T025)
  shows at the bottom while the camera is close: the names'
  cream and green (`.sk-name.sk-line`), `LINE.font` 36 stage dots (small
  letters 36 TV dots, capitals about 54; the bar asks for 28), cut to
  `LINE.most` (70) letters. It fades in over the last 15% of the way in
  and out over the first 15% of the way out (`view.closeness()`), so it
  never hangs half seen over a moving picture. `game.find()` returns
  `{body, line}`; a find with no `line` shows no box (`shots/tv-find-line.jpg`).
- **The drawn look** stands still, so the page draws each frame only while
  `view.busy()`. With no message nothing of this runs.
- **The check.** `life_check.mjs` finds each of the 50 Smiskis from six
  places round the circle while the town lives on: the camera must never
  be under the ground or in a house, must stay 15 seconds at 14 units
  following the feet, and a house may hide an out-of-doors Smiski for at
  most 30% of one stay and 3% of all (it is 0.7%). A Smiski in its own
  doorway is under its roof, which is why it is not 0. It also checks that
  `find` acts once per counter and never with no message.
- **To photograph it:** open the built page with `?skip=150&spin=0&keep&
  island=<JSON with find>` in Playwright (Chrome, `--use-angle=metal`,
  1920 by 1080 at 2 dots), then step `window.town.tick(0.1)` to the moment
  you want. The page's own clock also runs while busy, so a 4K picture
  lands a second or so later than asked.
- **Places and ground.** `NODES` holds 147 node ids (`h0` to `h22` are the
  doors). `wrongAt(x, z)` in `map_check.mjs` says if a Smiski can stand at
  a spot. Steering (T031) uses the same test.
- **Houses.** `HOUSES` in `plan.js`, 29 of them. `HOUSES[0]` is the hall;
  `HOUSES[4]` is the hut on the mountain; 23 to 28 (`far: true`) are the
  far village's, built with the town's and with the same doors. `map_check`
  measures a far house's place on the far island, not the town's.
- **Outfits.** `OUTFITS` in `plan.js` (not exported) lists sets of pieces:
  `tee, hoodie, beanie, cuff, shoes, soles, chain, helmet, board, tunic,
  cap, belt, boots, shield, sword`. `wear` holds these piece names.
- **The checks.** After any change: `python3 design/village/build_theme.py`,
  `node design/village/map_check.mjs`, `node design/village/life_check.mjs
  600`, `./design/village/bench.sh 200 2` (a frame costs 8 ms at most).

### The day's moment on the TV (built, T025)

- **What a player sees.** A new `scene` counter walks the player's
  Smiski to the node `at`, to a step from the named one `with` (by its
  id in `named`). It faces it, and the two play how the moment turned
  out for `ACT` (4) seconds: `great` both hop with a cheer bubble,
  `ok` both shrug from side to side, `oops` both tumble onto their side
  and get up again. The close camera flies in at once, as for a `find`,
  and the scene's `line` shows at the bottom (`shots/tv-scene-great.jpg`,
  `tv-scene-ok.jpg`, `tv-scene-oops.jpg`).
- **`life.act(i, j, at, turn)`** in `life.js` does it. `ACTS` (the three
  turns) and `ACT` are at the top of `life.js`. The other one joins when
  the player's Smiski arrives (a `call` step), so they act together. A
  skater on its board or one out of sight does not join. A Smiski that
  is not driven, is hidden (on the ferry), or a `turn` not in `ACTS`
  plays nothing. After the act each one goes back to its order or its
  place (`decide`).
- **`game.js`** keeps the last `scene.n`, so a repeat plays nothing, and
  hands `{body, line, wait}` to `game.find()` for the close camera.
- **The camera waits for the act (FD001).** `wait()` is `life.acting(b)`:
  true while the Smiski walks to its moment or plays it. The close camera
  (`makeClose(spot, CLOSE, from, wait)` in `close.js`) stops its clock
  `CLOSE.after` (3) seconds before the end of its stay while `wait()` is
  true, so a walk from the pier to the market (about 20 seconds) still
  ends close, the act plays, and 3 seconds later it flies back. It never
  stays more than `CLOSE.most` (60) seconds in all. A Find has no `wait`
  and stays its 15 seconds (`shots/tv-scene-far.jpg`).
- **What the act changes in a figure:** `show.y` (the hop), `show.roll`
  (the shrug, about 0.2; the tumble, 1.35). The figure is drawn the same.
  TJ in a scene is not built.
- **The check.** `tests/test_island_scene.py` runs the town in node with
  each turn and fails when the two do not meet, do not hop, shrug or
  tumble, when a repeat plays again, or when an unknown turn plays.
- **To photograph it:** open the built page with `?skip=150&spin=0&keep&
  island=<JSON without scene>`, post `{island: {..., scene}}` with
  `window.postMessage`, and step `window.town.tick(1/30)` about 3 seconds.

### The day's weather on the TV (fog, rain, storm and rainbow built, T027, T027b, T027c)

- **What a player sees.** On a day of `fog` a soft white lies over the
  whole picture, thicker far off at the top. It fades in and out over 4
  seconds. The names and the scene's line stay crisp on top of it
  (`shots/tv-weather-fog.jpg`).
- **`WEATHER`** in `game.js` holds each word of `WEATHERS` in
  `homectl/island.py`, with `true` for the ones the page draws: `sun` and
  all five words now. A word that is not in `WEATHER`, or one set to
  `false`, is a sunny day.
- **`game.take`** reads `weather` and calls `on.weather(word)` once each
  time the drawn word changes, so a read every few seconds does nothing.
  `game.weather()` gives the word drawn now. A message with no `weather`
  keeps what is there.
- **`theme.html`** draws it: `.sk-fog`, one still page layer right over
  the canvas and under the names. The picture that fades out when the look
  changes goes right after the canvas (`canvas.after(old)`), under the
  night's tint and the fog, because it is a copy of the canvas with no
  night or fog in it. It adds no work to the 3D drawing; at 3840 by
  2160 with the camera moving, frames stay at 16.7 ms with fog on and off.
- **Rain and a storm (T027b).** `.sk-rain`, a page layer after the fog:
  a light grey veil and two sheets of slanted drops (an SVG tile, `.sk-drops`
  and `.sk-drops.far`) that slide down by one tile and start again. A storm
  has a darker veil, faster drops, and `.sk-flash`, a pale flash of lightning
  about every 11 seconds. The layer is `display:none` on a dry day, so its
  drops cost nothing then; on a wet day only a transform moves, which the
  page compositor does. The handler sets its class to `sk-rain rain` or
  `sk-rain storm`, and it fades in over 4 seconds. Pictures:
  `shots/tv-weather-rain.jpg`, `shots/tv-weather-storm.jpg`.
- **A rainbow (T027c).** `.sk-bow`, a page layer after the rain: a band as
  high as the sky (its height is `view.horizon()` as a percent, set by
  `bowRow` each frame, and only while it shows), with one soft ring in it
  that stands on the sea line on the left. The band cuts the ring at the sea
  and at the top of the picture, and a mask fades its feet out, so a hill in
  front of it shows through. Nothing in it moves. It is `display:none` on any
  other day; the handler toggles its class `on`, and it fades in over 4
  seconds. It is a page layer, so it lies over the clouds and does not know
  the island; close up, with no sky, the band has no height and it is gone.
  The handler must not call `bowRow`: the `?island=` take runs before `view`
  exists. Picture: `shots/tv-weather-rainbow.jpg`. Frame cost: 16.7 ms
  median and 95th at 1920 by 1080 and 3840 by 2160, the same as a sunny day.
- **The check.** `tests/test_island_rainbow_tv.py`: the word reaches the
  page once each change, and both built pages (theme 78 and the living
  room's island) draw it and start it hidden. `tests/test_island_rain_tv.py`: rain and storm reach the
  page once each change, the built page has both and the flash, and the
  layer starts hidden. `tests/test_island_weather_tv.py`: each change heard once,
  every word of `WEATHERS` has a place in `WEATHER`, and the built page has
  the layer and the handler.

### The feasts on the TV (lanterns and fireworks built, T066)

- **What a player sees.** On a feast day two strings of warm lanterns sag
  across the top of the picture and fade in over 3 seconds
  (`shots/tv-feast.jpg`). On day 180 five bursts of coloured dots also pop
  in the sky, each on its own clock (`shots/tv-feast-fireworks.jpg`).
- **`game.take`** reads `feast` and calls `on.feast({at, last})` or
  `on.feast(null)` once each time it changes. A message with no `feast`
  key keeps what is there; a `feast` with no string `at` is none.
- **`theme.html`** builds `.sk-feast` once: an SVG for the two strings and
  17 `.sk-lantern` dots on the same curve, still, over the fog and under
  the names. `.sk-fire` holds the bursts; it is `display: none` unless the
  layer has the class `last`, so no feast but day 180's costs the TV a
  thing. A burst moves only `opacity` and `transform`.
- **Frame cost.** Playwright, Chrome with `--use-angle=metal`, 180 frames
  after 9 seconds: 16.7 ms median and 95th at 1920 by 1080 and at 3840 by
  2160, with the fireworks on. To photograph a feast, open the built page
  with `?bare=1&island=<JSON with feast>`.
- **Not built yet:** the town meeting at `feast.at` (T066b) and the lit
  lighthouse on day 180 (T066c).
- **The check.** `tests/test_island_feast.py`: the six feast days and
  their nodes, none on any other day or with no owner, each change heard
  once, and the built page has the layer and keeps the fireworks for the
  last feast.

## Tests

- **unittest, in the venv:** `.venv/bin/python -m unittest
  tests.test_island_rules` while working, the whole suite before a commit.
- **A rule's test** builds an island with `island.new(seed=7)`, plays it
  with `island.act(isl, "owner", {...}, now)`, and checks the result. It
  never touches `var/`.
- **A store test** points `island_store` at a temporary folder.
- **A door test** follows `tests/test_aaron_has_the_living_room_remote.py`:
  its `ask(path, who, body, headers)` sends a made-up request with the
  gate's headers through the real handler and reads the reply.
- **The test player** (`tools/island_sim.py`, T008) plays the game through
  `island.act_in_place` with no phone and no TV, and checks once at the end
  of each game that the island is still plain JSON. `--gate` plays 1,000
  players (three kinds, three ways to pick a tone) on every core, twice,
  and prints one PASS or FAIL for each line of bar part 1 (about 5 s for
  one run and 10 s for the whole gate on this laptop). `--print SEED --kind forgetful --picker random` prints one
  player's days, one line each. It counts 180 days by pep talks. Its own
  counting is tested in `tests/test_island_sim.py`. A number that changes
  how the game plays goes in `island.py`, never in the test player. Shells
  pass as "waits" until T035 builds them. The 1,000 players only ever miss
  1, 2 or 7 days, so `away_probe` also plays day 1, stays away each of 1 to
  9 days, and checks where the Smiski waits on the day the player comes
  back (pier, hide or ferry, by the bar's own numbers).
- **The phone check** (`node tools/island_rpa.mjs --gate`, T015) does part
  3 of the bar in about 12 minutes (run it with a limit above that). It starts `server.Handler` in the dev
  profile on a free port with `ISLAND_STORE` in a temporary folder, so it
  never touches `var/island.dev.json` or the pretend room on 18160. It plays
  one whole day by taps at 320, 375, 430 and 768 wide, light and dark, each
  as its own test player (`?as=p375l`) on a test clock (`?at=`: 09:00, then
  18:00, then 08:00 the next day). On every screen it checks that nothing
  is wider than the screen, nothing overlaps, every button and every
  Story week's row (a `<summary>`) is 44 by 44 or more, and a button's word (a pick's `<em>`) is two words at most. Then it
  times the first screen, taps Snack twice in one go (one post must leave),
  and plays a second person beside the first. After the next morning it
  opens Story and checks the 26 weeks, day 1's own four lines in week 1,
  later weeks with their names only, and Today again. Then a player first
  by id votes on the island's Friday and reads Sunday's news (M004b, "The
  shared weekend"). A picture of every screen goes
  to `var/island-shots/`. It exits 1 on a FAIL, 2 when this machine cannot
  run it. A new step or button on the page needs a line in it.
- **The one town** (N004): `node design/village/mirror_check.mjs` after any
  change to `life.js`, `cat.js`, `folk.js` or `mirror.js`. It runs a town
  and a second town that only draws its pictures, and fails when the two
  differ or `show` has a field a picture lacks. The suite runs it, so the
  gate runs it too: `TheTownNeedsNoPage` in `tests/test_island_web.py`
  copies `design/village/*.js` to a scratch folder, runs the check there,
  then adds a field to `show` in `life.js` and proves the check fails. Its
  second test loads `life.js`, `game.js`, `cycle.js`, `plan.js`, `cat.js`
  and `mirror.js` in Node with no `document` and no `window`, steps a town
  5 seconds, and proves a top-level `document.title` in `cat.js` fails it.
  A file the Mini's town needs joins `TOWN_FILES` there. Both skip where
  there is no node.
- **One action at a time.** `act()` in `island.js` ignores a tap while the
  last post is on its way, so two fast taps act once.
