# Games on the TVs

Chris, 2026-10-07: "five new mini games for the Jarvis in the living room that
players can play on their remote. Tennis, golf, something like Brawlhalla,
something like League. Cool animations, simple, lightweight, beautiful, fun.
Fully test them."

Chris, later the same day: "put it on both tv's".

Five games are built: **Tennis, Golf, Brawl, Rift, Skate**, on both TVs. Each
one is a page the TV's own machine serves to its own TV: the P3 (the PC
behind the living room TV) and the Mini (the bedroom). The files are the same
ones, in `livingroom/public/games/`. The phone remote opens a game and becomes
a game pad while it is up.

See "Putting it on the TV" at the end for what is live.

## How to play

1. Open the remote on either room. On Home, tap **Games** (the first
   button in the row under the apps), then a game.
2. The TV shows the game's title screen. Up and Down choose a row, Left and
   Right change it, OK plays.
3. The phone shows a game pad: four arrows, OK, **Pause** and **Games**.
4. Pause (or the Back key) stops the game and offers Resume, Restart and
   Games. Games goes back to the list of five on the TV.
5. Home on the remote closes the game, the same as any app.

| Game | What it is | Left, Right | Up | Down | OK |
| --- | --- | --- | --- | --- | --- |
| Tennis | You against the CPU. Your player runs to the ball by itself. A ring closes on the spot where the ball will be: tap when it closes. | A shot to that side | Lob | Drop shot | Smash |
| Golf | Nine holes from above, 1 to 4 players taking turns on one remote. Aim, pick a club, then stop the meter. | Aim | Club up | Club down | Start the meter, then stop it |
| Brawl | A fight on a floating island, you against 1 or 3 CPU fighters. Each hit raises a number, and a higher number flies farther. Knock them off the edge. Three lives. | Dash | Jump (twice) | Drop, or slam from the air | Attack. Up then OK is an uppercut |
| Rift | One lane, two bases. Small soldiers march from each base. Walk forward with yours, break the two towers, then the crystal. Three heroes. | Step between Retreat, Hold and Advance | Spell 1 | Spell 2 | The big spell |
| Skate | A skateboard run through Los Angeles at sunset. 90 seconds, or three falls. Tricks in a row multiply the score. | In the air: Kickflip, Heelflip | Ollie. In the air: 360 Flip | Manual. In the air: Pop Shove-it | Push. In the air over a rail: grind |

## The one rule every game is built on: taps only

A press from the phone reaches the TV page as a key that goes down and up in
the same moment (`browser.mjs`, `input`). **Nothing can be held.** An arrow
held on the phone arrives as a new press every 140 ms, after a 420 ms wait.
A press takes about 20 ms on home Wi-Fi and 100 to 260 ms through the public
door, and the TV adds its own delay.

So each game is made for taps:

- **Tennis** has no running to do. The tap is the shot, and its timing is the
  skill. The best grade is a tap within 60 ms of the moment, and a tap within
  240 ms still returns an ordinary ball.
- **Golf** takes turns, so a late press costs nothing.
- **Brawl** moves in dash steps, one tap for one step, and keeps a tap for a
  moment if it comes early.
- **Rift** is about choices: go forward, hold, go back, and when to cast.
- **Skate's camera rides low and close behind him.** Chris, 2026-12-22:
  "Work on the skate more. I want it to be just like skate four." What
  was taken from that kind of game is the view (low, close, behind his
  shoulder, looking down the street, staying on the body in a fall) and a
  street closed in on both sides. The map, the skater and the screen are
  our own. The rules did not change.
- **Skate** rolls by itself. One tap is one trick, and the room to clear an
  obstacle is wide.

## Where it lives

- `livingroom/public/games/kit.js`: what the games share. The helpers for
  the words on screen, the sounds (made from tones, no sound files), and the
  runner: the title screen, Pause, the result, the best score, and the loop.
- `livingroom/public/games/world.js`: the 3D world every game is drawn in
  (see "The games are 3D" below).
- `livingroom/public/games/body.js`: a person who can be put in any pose,
  the same person as a loose body that falls, and sparks and broken pieces.
- `livingroom/public/games/<game>.js`: one file for each game.
- `livingroom/public/games/hub.js`: the list of games. The game you are on
  plays itself across the whole screen behind the five names.
- `livingroom/public/games/game.html`, `games.css`, `boot.js`: one page for
  the list and for every game. `/games/` is the list, `/games/tennis` is tennis.
- `livingroom/server.mjs`: the door. `GAMES` is the closed list. The phone
  sends `{type: 'game', id: 'tennis'}` (no id opens the list) and the address
  is the P3's own, never the phone's. The status says which game is up
  (`game`), and `games` is in `features` when the files are there.
- `web/remote.html`, `remote.js`, `remote.css`: the Games button, the five
  names, and the game pad (the face named `game`).
- `server.py` (`LIVING_TAKES_TV`): opening a game brings the TV to the Jarvis
  screen, the way opening an app does. A key in a game never does.
- `homectl/activity.py`: the record of presses names a game from the closed
  list (`game:golf`), and the screen row says which game is up.

A game is not in `tvos/apps.json`. That list is public websites only, and a
game is the TV's own page.

### The bedroom

- `server.py` serves the same files at `/games/` to the Mini's own TV app
  only (`_game_file`): a request from another machine, or through the public
  door, gets 404. `_tvos_game` opens the page full screen, the way an app
  opens.
- `homectl/tvos.py` takes the same `{type: 'game', id}` press (`GAMES` is
  its closed list), says `game` in the status, and lists `games` in
  `features` when the files are there.
- Back in a game is Escape there too. The game is read only off a panel the
  room opened as a game: the last read of the page can be of the game
  before, and the Mini's other pages share its address.

### Back stays inside a game

The browser's own Back would leave a game for whatever the tab showed before
it (Netflix, say). So while a game is up, the P3 turns the remote's Back into
Escape (`run` in `server.mjs`), and the game treats Escape as Pause.

### A game talks to nothing

Each page is served with rules that let it load from the P3 only and connect
to nothing (`GAME_CSP`). There are no pictures and no sound files: everything
on screen is drawn by code, and every sound is made from tones.

## How a game is written

A game is three functions and a few facts (`tennis.js` is the pattern):

- `create(opts)` makes the starting state, a plain object.
- `step(state, dt, input)` is the rules, one sixtieth of a second at a time.
  `input.left` is true for the one step in which a tap arrived.
- `draw(g, state, view)` shows that state: the world in 3D, then the words
  over it on a board of 1920 by 1080.

The rules never touch the page. That is what lets `node --test` play whole
games with no browser. Three more things follow from it:

- **The same seed and the same taps give the same game.** Every dice roll in
  the rules comes from `rnd(state)`.
- **Each game has a practice player** (`bot`). It plays behind the title
  screen and behind the list of games, and it plays the checks.
- **The picture is checked without a screen.** The checks run every game's
  whole drawing code on a canvas that draws nothing, so a mistake in it throws.

## The games are 3D

Chris, 2026-12-21: "Rework all of the games to be much more 3D rendered and
more impressive, more like an actual video game. As similar as you can to
GTA 6 physics while keeping the resources idle. Or not as intense."

So each game is now a real 3D place with a sun, shadows, fog, a sky and a
soft glow round bright things. The rules did not change at all: the same
`create` and `step`, the same levels, the same checks. Only `draw` changed.

- **Two canvases.** The world is painted on `#world` by the graphics card
  (WebGL 2). The words (score, meter, key hints) stay on `#stage`, a clear
  sheet over it. A hit shakes the world, and the words stay still to be read.
- **A game describes a frame, it does not paint it.** `draw` starts with
  `sc.look({...})` (the camera, the sun, the sky), then names shapes: boxes,
  balls, rods, discs, and shapes it built once. `Scene` only writes numbers
  down, so the whole picture code still runs in `node --test` with no screen.
  `Renderer` is the only part that needs a graphics card.
- **Scenery is built once.** A stadium or a street is thousands of boxes.
  `Builder` melts them into one shape when the game starts, and that one
  shape is drawn each frame. Only what moves is described again.
- **A person is a pose.** `human(sc, pose, look)` takes where the hands and
  feet are and works out the knees and elbows. Every game's people use it.
- **The physics is in the picture, never in the rules.** The rules say "he
  was knocked out". The picture decides how the body lands: `Ragdoll` is a
  person as loose weights on sticks, under gravity. `Sparks3` throws pieces
  that tumble, bounce and lie there. The same seed and taps still give the
  same game, because none of this feeds back into `step`.
- **It is not GTA 6.** That is a console game with a studio behind it. What
  these have of it is weight: bodies that go limp and fall, things that
  break into pieces, a camera that lags and catches up.
- **A slow machine gets a lighter picture by itself.** Three levels: full
  (smooth edges, sharp shadows, glow), lighter (softer shadows, 80% size),
  lightest (no shadows, no glow, 60% size). The page drops one level when
  frames come late. If the lighter picture is no quicker, the TV itself is
  the slow part (a TV at 30 pictures a second), and the full picture comes
  back and stays. `?q=0`, `?q=1` or `?q=2` on the address fixes the level.
- **Nothing is loaded.** No pictures, no models, no library: every shape and
  every shader is written in `world.js`. The page still talks to nothing.

To add a sixth game: write `<game>.js`, then add its name to `GAMES` in
`livingroom/server.mjs`, `GAMES` in `boot.js`, the buttons in
`web/remote.html` and `GAMES` in `homectl/tvos.py` (the record of presses
reads that one). A check fails until all four lists agree.

The page writes what is up on its canvas's class (`is-title`, `is-play`,
`is-paused`, `is-over`, `is-list`, and `loud` once it may play sound). That
is how a check with no way into the page reads it, through the TV app's own
`dom` read.

## How it is checked

```
cd livingroom && node --test test/games.test.mjs test/game-*.test.mjs
.venv/bin/python -m unittest tests.test_the_games_on_the_living_room_tv
node tools/remote_rpa.mjs --only games
node tools/games_audit.mjs --out /tmp/games-audit
```

- **`games.test.mjs`** is the door and the contract. Which addresses and
  presses the server takes. Every game played to its end by its practice
  player, with wild presses, and with no presses. Then a real Chrome as the
  TV, driven by the same requests the phone sends: the list, each game,
  Pause, and the way back out.
- **`game-<name>.test.mjs`** is each game's own rules.
- **`test_the_games_on_the_living_room_tv.py`** is the Mini's half: the
  phone names a game and never an address, and the record knows a game.
- **`remote_rpa.mjs --only games`** taps the real phone page at two phone
  sizes against a pretend TV: the button, the five names, each key of the
  pad, a held arrow, Pause, Games, Home. Both rooms.
- **`remote_real.py`** opens every game in the bedroom's real TV app (its
  own browser engine, WebKit) through the real server: the list, each title
  screen, OK, five taps, sound, Pause, and Home.
- **`games_audit.mjs`** measures each game on a hidden TV: the time one frame
  takes, the time a press takes to reach the page, and whether the page wrote
  an error. It saves pictures of every screen to look at.
- **`games_shots.mjs <game>`** takes pictures of one game at chosen moments.

### What the checks found on 2026-10-07 (laptop, hidden Chrome as the TV)

| Game | Work for one frame | Late frames in 10 s | A press reaches the page in | Its own checks |
| --- | --- | --- | --- | --- |
| Tennis | 0.3 ms | 0 of 599 | 2 ms | 11 |
| Golf | 0.4 ms | 0 of 599 | 2 ms | 23 |
| Brawl | 0.5 ms | 0 of 599 | 2 ms | 23 |
| Rift | 0.7 ms | 0 of 599 | 2 ms | 23 |
| Skate | 0.7 ms | 0 of 599 | 2 ms | 22 |

- A TV shows a new picture every 16.7 ms, so a frame that takes under 1 ms
  of work leaves the P3 a lot of room. The laptop is faster than the P3, and
  this number does not include the time the graphics card takes to paint.
- The 2 ms is from the P3's own door to the page. The trip from the phone to
  the P3 comes on top: about 20 ms on home Wi-Fi.
- 200 living room checks pass (`node --test test/*.test.mjs`), 28 of them
  in `games.test.mjs`. The phone check passes at 390 and at 320 px wide.
- The practice player's results set the levels. Tennis: a steady hand wins
  on Easy and Normal, a shaky one loses on Hard. Brawl: the middle player
  wins 24 of 24 on Easy and Normal, and 6 of 24 on Hard. Rift: about 100%,
  55% and 25% on Easy, Normal and Hard. Golf: a steady player scores about
  5 under for nine holes, a shaky one about 1 under. Skate: about 80,000,
  35,000 and 9,000 points for a sure, a middling and a sloppy skater.

**What no check can say.** No person has played these with the real remote
on the real TV. The levels are set from the practice players, not from a
thumb. The sounds are checked by name and never heard. Golf may be too easy
for a steady hand (birdie is its normal score).

## Putting it on the TV

1. **The Mini** gets the phone's half and the bedroom's pages by a push
   (`web/remote.*`, `server.py`, `homectl/`, `livingroom/public/games/`). A
   push is a deploy. Until the P3 has its half, the living room's Games
   button stays hidden, because the P3 does not list `games` yet.
2. **The P3** gets its half by hand: copy `livingroom/server.mjs` and the
   folder `livingroom/public/games/` into `C:\Users\Public\JarvisLivingRoom`,
   then restart the server (`restart-jarvis-livingroom.ps1`). The folder has
   two new files since 2026-12-21, `world.js` and `body.js`: a P3 with the
   new games but without them shows a black page. The games use
   two fonts from `/tvos/fonts/`, which the P3 serves from `public/fonts`:
   `geist-latin.woff2` (or `geist.woff2`) and `anton-latin.woff2`. A missing
   font shows as plain letters, not as an error.
3. **Then look at a real TV.** What the laptop cannot show: how smooth a game
   is on each machine's own graphics, how late the TV draws a picture (its
   Game mode cuts that), and how tennis feels with the real delay of a press.

## 2048, the real website

Chris, 2026-11-20: "can you put 2048 the website version on the tv". It is
play2048.co itself, opened as one of the TV's apps in both rooms. It is not
one of the games above, and it is not the room's own copy in `web/2048.html`
(the browser pilot plays that one).

- **The phone opens it from Play**, the tile beside Ultra scroll. The face
  turns to Browse on the arrow pad (`keys` in `tvos/apps.json`).
- **Each arrow goes in as a real key**, with no Tab first. An app marked
  `arrows` (HBO Max) gets a Tab when nothing is selected; on 2048 that Tab
  would select "Play Tutorial", and OK would then press it.
- **OK is Enter.** With the welcome card up, OK starts the site's tutorial.
  The arrows work with the card up.
- **Checked:** a hidden Chrome took arrow keys through the living room's own
  key path and the score went up; `tools/remote_real.py` does the same in
  the real bedroom TV app; `tools/remote_rpa.mjs --only games` taps the Play
  tile and the arrows on the phone page.
- **The living room needs its `apps.json` and the logo copied to the P3**,
  then a server restart: the P3 reads the list of apps only when it starts.

## Not built

- **Two phones, two players.** Every phone sends the same keys, so the TV
  cannot tell two players apart. Golf takes turns on one remote. A second
  player in Tennis or Brawl needs the press to carry who sent it.
- **A Games tile on the TV's own home screen.** Today a game starts from the
  phone.
