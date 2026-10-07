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
| `server.py` | The routes `/island`, `/island/state`, `/island/act`, `/island/tv`. | T012b, T013 built; T026 |
| `web/island.html`, `web/island.js`, `web/island.css` | The phone page. | T013, T013b built; T014 on |
| `design/village/game.js` | The TV side: the player's Smiski in the town, scenes, names. A new part in `build_theme.py`. | T021, T022, T023 built; T022b on |
| `design/village/close.js` | The close camera's flight and Find. No `three`, so `life_check.mjs` runs it. | T024, T024b built |
| `tvos/standby.js` | Hands `/island/tv` to theme 78, and only to theme 78. | T026 |
| `tests/test_island_*.py` | One test file per part: `rules`, `care`, `night`, `store`, `story`, `door`, `sim`, `tv`. | each item |

| `livingroom/public/games/island.html` | The island app's TV page: theme 78's parts, built a second time by `build_theme.py` with `APP = true`. | T071 |
| `web/remote.html`, `web/remote.js`, `web/remote.css` | The Island button on Home, and the island's controller (the face named `island`). | T071, T072 |
| `homectl/tvos.py` | `island` in `GAMES`, and the `{type: "island", ...}` press in its closed list. | T071, T073 |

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

## The island app on the TV (T071 to T073b, T074 and T075 built; T076 and T077 planned)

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

**The message door.** A press from the phone is a tap that cannot be held.
A drag, a pinch and the stick are a stream of small moves, sent as presses
of one new type, in the closed list of `homectl/tvos.py`:

```json
{"type": "island", "look": {"turn": 0.4, "tilt": 30, "zoom": 1.5}}
{"type": "island", "fly": "c4"}
{"type": "island", "steer": {"x": 0.3, "y": -1}}
{"type": "island", "let_go": true}
```

- **Checked (T073).** `tvos.validate_island` takes exactly one of the four
  keys and drops any other key. `look` keeps only `turn` (-360 to 360),
  `tilt` (-90 to 90) and `zoom` (0.25 to 4), at least one of them, and
  `drag` when it is there (T030b, below). `fly` is
  a short name (`[a-z0-9_-]`, 1 to 24 letters). `steer` needs both `x` and
  `y`, each -1 to 1. `let_go` must be `true`. A bool is never a number.
  The record of presses names every island press `island`, with no numbers
  and no place.
- **The phone (built, T073b).** A drag on `#island-pad` (`web/remote.js`)
  sends `{"type": "island", "look": {"turn", "tilt"}}` through the
  remote's own `send`. It holds the newest look and sends one each
  `ISLAND_GAP` (110 ms, so a late timer never makes 11 in a second). Lifting
  the finger sends the last look, then `{"let_go": true}`. Checked by
  `tools/remote_rpa.mjs --only games` (a finger that moves for 4 s: at most
  10 looks in any second, the last look and then let go).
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
- **Pinch (built, T030).** Two fingers on the pad change only `zoom`:
  the zoom when they landed times how far they spread, held to the door's
  range (0.25 to 4); the TV holds its camera to 0.7 to 3.5. The finger that stays when one lifts drags on from
  where it is. Let go goes when the last finger lifts. The TV holds a look
  8 seconds (`orbit.js` `hold`), and the last look leaves at most 110 ms
  before let go, so the camera circles again about 8 seconds after let go.
  Checked by `tools/remote_rpa.mjs --only games` (two fingers from 80 px
  apart to 240: zoom 3, the turn unchanged, then let go).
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
  it `look` (to `view.set`) and `fly` (T029, below). `steer` (T031) and
  `let_go` (T030) have no hand in the page yet. After a look, `orbit.js`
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
  island is up. The page asks for nothing by itself. T026 adds `named`,
  `scene` and the weather to this same function.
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
| The camera eases and never jumps | In a film of frames, no frame's camera move is more than 3 times the one before it; a fly takes 0.8 to 2 s, and starts and ends slow | T074 built (the fly's time: T074b) |
| A walk looks smooth | No Smiski moves more than 0.4 in one frame while it is in sight; a walker's speed is within 15% of the speed its steps show | T075 built (the stride against the drawn legs: FT003) |
| The frame rate holds | Frame work 8 ms at most (`bench.sh`), and 95% of frames 20 ms apart or less, with 50 walking and the camera moving | T076 |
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
- **Not yet.** `fly` (T029) has no hand in the page, so the 0.8 to 2 s
  flight is not measured. T074b adds it to this check once T029 lands.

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
copy that moves a sitter by 1 now and then fails it. It cannot tell if a
`stride` is wrong for the drawn legs (FT003).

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
- **`house`:** an index into `HOUSES` in `design/village/plan.js`, 1 to 22.
  Index 0 is the hall, so it is never a home. Two players never share one.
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
- **`tones`:** how often each tone was picked. It shapes how it talks (T067).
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
each `TRAIT_STEP` (7) points, so the score keeps pace with the plan's level,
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
- **Each night, island wide:** `weather` is rolled from `WEATHERS` with
  `rng(isl, "island", 0, "weather:<date>")`.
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
| `dress` | `wear`: pieces it owns | not `asleep` | changes `wear` | T036 |
| `find` | none | always | the TV's camera flies to it | T024 |
| `look` | `turn`, `tilt`, `zoom` | always | moves the TV's camera (newest wins) | T030 |
| `steer` | `x`, `y` (-1 to 1) | not `asleep`, not away | pushes it on the TV | T031 |
| `press` | none | while steering | the button that fits the place | T031 |
| `open`, `buy` | none | a box in hand; enough shells | a thing from a blind box | T035 |
| `gift` | `to` (player id), `item` | owns the item | in their news tomorrow | T050 |
| `vote` | `event`: `picnic`, `film`, `fishing` | the weekend | the island's choice | T049 |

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
  "later": "Back at 5"
}
```

What is built (T012): `island.view(isl, player, now)`. It works on a JSON
copy and runs the nights and the clock on it (`catch_up`, `_tick`), so it
shows the truth at `now` and changes nothing. A route calls it after
`act`, or alone for `GET /island/state`.

- **`card`** by step: `news` has the news; `moment` has the moment, `with`
  (a cast id) and `at` (a node); `out` has the turn line of today; `evening`
  has the evening line of today; `coax`, `care` and `asleep` have only
  `kind`. `{name}` is filled with the Smiski's name.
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

## The story files

Ids: a named one is its lower case id from `cast.json` (`mochi`, `nori`,
`rail`, `wasabi`, `yuzu`, `kabu`, `pico`, `poco`, `lin`, `ko`, `dango`,
`luna`, `tofu`, `neko`). A place is its id from `places.json`. A tone is
`brave`, `kind`, `curious` or `silly`.

### `cast.json`

Three of the fourteen, as the file has them:

```json
{
  "mochi": {"name": "Mochi", "home": "market", "body": 42, "arrives": 1},
  "tofu":  {"name": "Tofu", "home": "beach", "body": 47, "arrives": 17},
  "neko":  {"name": "Neko", "home": "square", "body": null, "arrives": 1}
}
```

`body` is the index into `CAST` in `plan.js` of the town Smiski that plays
this one (Neko is a cat, so it has none). Each body was picked by where it
stands when the town opens: Mochi (42) at the market stall, the guards (14,
15) at the hall's door, Rail (34) a skater. `home` is a place id. `arrives`
is a week. Tofu's body (47) sits on the front beach from the start, so the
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
        "laugh": "A rolling box! Nori must think you are a game."
      }
    }
  ]
}
```

- `pep` has three of the four tones, and always the one that fits.
- The Smiski's own name is never written in. A line says `{name}`, and
  the rules fill it in.
- Bar part 2 gives the limits: news 90 letters, a pep talk 60, any other
  line 120, two sentences, 14 words a sentence, no em dash.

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
| `GET /island/tv` | the TV message (below) | T026 |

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
    "arrival": false
  }
}
```

- Each of `scene`, `find`, `look` and `steer` has a counter `n`. The page
  acts when `n` is new and ignores a repeat, so a read every few seconds
  never plays a scene twice.
- `state` is from the saved island. `to` is a node id in `NODES`.
- `named` holds each named one with a body (`cast.json`): `body`, and `at`,
  the node of its place (`places.json`), or `null` while it is not on the
  island (Tofu before week 17). The server decides `at`, so the TV page
  holds no story data. Neko has no body and is not in it.
- `name` on a Smiski and on a named one is the word over its head
  (T023). The page cuts it to 12 letters. A named one's `name` is its
  `name` in `cast.json`; T026 puts it in the message.
- The name is the only text a player typed. Nothing else a player typed is
  in the message.
- `look`, `fly`, `steer` and `let_go` take the faster path, the island's
  message door (T073b, "The island app on the TV" above), not this read.

## Theme 78, the parts the game joins

- **The build.** `design/village/build_theme.py` inlines
  `PARTS = ["ink", "plan", "close", "orbit", "town", "pack", "cat", "life", "game", "folk"]`
  into `theme.html` and writes `design/screensavers/78-smiski-town.html`.
  Commit the built page with every change.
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
  each house (all 22 homes have one). `home`: in through its door, out of
  sight. `ferry`: to the end of the pier, a wave, and gone. A first
  message that says `ferry` puts it out of sight at once. `practise` and
  `out` are a walk to `to` for now; T025 gives them their own acts.
- **Any of the 50 can be a body.** The rules pick from all the bodies the
  named ones do not use, so a body can be a skater or a Link. `drive`
  makes it plain folk, and the player's outfit takes the place of its own.
- **An outfit piece shows only on a pose that has it.** The built figures
  (`PACKS` in `plan.js`) carry a helmet and a board only in the `ride`
  pose, so `wear: ["helmet"]` shows nothing on a walker yet. T027 owns
  outfits on the TV.
- **The named ones (T022).** `take` passes `named` to `life.keep(body,
  at)`. One on foot then sits or stands at a free spot within 2.6 of its
  point, or stands a step from the point (its own step, so Pico and Poco
  do not stand in one another) and looks about. Nobody stops it on the
  way, but a friend may sit beside it and talk. A skater (Rail) stays on
  its court and the guards (Sir Lin, Sir Ko) at the hall's door, as before.
  `at: null` takes it off the island until a message gives it a place.
- **The check.** `life_check.mjs` keeps the named ones for 600 s and fails
  when one on foot is near its point less than 80% of the time, when Tofu
  shows before it arrives or is not on its beach after, or when two of them
  stand in one spot. It also drives one body through every state from
  each of the 22 homes, with a skater's, a Link's and two folks' bodies,
  and fails if it ends up in the wrong place, in the sea, or in a house.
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
  nobody hidden has one. The player's name goes first, then the nearest,
  and a name that would cover one already placed is left out. `NAMES.font`
  (30 stage dots) is the one size: capitals measure 44 dots on a 3840 by
  2160 picture, the bar asks for 28. With no message there is no name and
  no work. To measure: open the page at 3840 by 2160 with `?island=`,
  send `{orbit: {zoom: 3.5, tilt: 22, hold: 999, now: true}}` through `view.set`,
  and count the green rows inside each `.sk-name` box
  (`shots/tv-names.jpg`). `life_check.mjs` checks the rules with a plain
  camera.
- **Neko the cat (T022b).** `cat.js` has `makeCat(seed)`, which gives
  `{show, step, time, where}`. It needs no `three`. `makeLife` makes the
  cat and steps it with the town, so `life.cat` is always there and
  `skip` moves it too. The cat has its own dice (from the same seed), so
  the 50 live the same day with or without it. Neko walks a ring round the
  fountain (`CAT.walk`, 1.38 from its middle), sits, washes a paw, naps,
  and hops up on the back of the rim (`CAT.back`, 125 to 235 degrees,
  where no seat is). It stops only at the back (`CAT.rest`, 100 to 260
  degrees), because at the front the Smiskis cross its ring on the way
  to the rim's seats. `show` is `{x, y, z, turn, pose, step, tail}`, with
  a pose of `walk`, `sit`, `wash` or `nap`. `makeNeko` in `folk.js` draws
  it as 12 small round shapes in ginger (`CAT_POSES` holds each pose), about
  half as tall as a Smiski, with its own soft patch on the ground. With it a
  frame costs 2.6 ms on this laptop (`bench.sh 200 2`; bar: 8). The town decides nothing about Neko from the
  message: the cat's lines in the story are words only, and Neko in a
  scene (sitting on a head, T025) is not built (`shots/tv-neko.jpg`).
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
- **The line (built, T024b).** A `find`'s `line` (and a `scene`'s, once
  T025 is built) shows at the bottom while the camera is close: the names'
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
- **Houses.** `HOUSES` in `plan.js`, 23 of them. `HOUSES[0]` is the hall;
  `HOUSES[4]` is the hut on the mountain.
- **Outfits.** `OUTFITS` in `plan.js` (not exported) lists sets of pieces:
  `tee, hoodie, beanie, cuff, shoes, soles, chain, helmet, board, tunic,
  cap, belt, boots, shield, sword`. `wear` holds these piece names.
- **The checks.** After any change: `python3 design/village/build_theme.py`,
  `node design/village/map_check.mjs`, `node design/village/life_check.mjs
  600`, `./design/village/bench.sh 200 2` (a frame costs 8 ms at most).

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
  pass as "waits" until T035 builds them.
- **The phone check** (`node tools/island_rpa.mjs --gate`, T015) does part
  3 of the bar in about a minute. It starts `server.Handler` in the dev
  profile on a free port with `ISLAND_STORE` in a temporary folder, so it
  never touches `var/island.dev.json` or the pretend room on 18160. It plays
  one whole day by taps at 320, 375, 430 and 768 wide, light and dark, each
  as its own test player (`?as=p375l`) on a test clock (`?at=`: 09:00, then
  18:00, then 08:00 the next day). On every screen it checks that nothing
  is wider than the screen, nothing overlaps, every button is 44 by 44 or
  more, and a button's word (a pick's `<em>`) is two words at most. Then it
  times the first screen, taps Snack twice in one go (one post must leave),
  and plays a second person beside the first. A picture of every screen goes
  to `var/island-shots/`. It exits 1 on a FAIL, 2 when this machine cannot
  run it. A new step or button on the page needs a line in it.
- **One action at a time.** `act()` in `island.js` ignores a tap while the
  last post is on its way, so two fast taps act once.
