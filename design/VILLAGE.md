# Smiski village

A small town on the TV where each person in the apartment has one Smiski.
You dress your Smiski from your phone. The town runs all day on both TVs.

Chris asked for this on 2026-10-06. The dragons are dropped. The Smiskis
come first, and the game (timers, daily choices, egg rolls, a cost for a
missed day) comes after the town works.

## What the first version does

This is the proof that it works (the POC). It has no game in it yet.

- **One Smiski each.** Chris, Megan and Aaron. The Google login already says
  who holds the phone, so nobody picks a name from a list.
- **A phone page, "My Smiski".** You turn your Smiski with a finger, pick
  an outfit piece for each place on the body, and give it a name.
- **A town on the TV.** A few small houses, a path, a lamp, a pond. The
  Smiskis walk, sit, wave, nap and look at each other.
- **A change shows in seconds.** Put a beanie on from the phone and the TV
  shows it within about 3 seconds.
- **The real hour and weather.** Day and night follow the clock. Rain falls
  when it rains outside.
- **They glow at night.** A real Smiski glows green in the dark. These glow
  when the room's lights are off.

## How a Smiski looks right

The guide is the drawing on the Smiski box (`design/village/ref/box.png`).
Chris sent it on 2026-10-06 and said the first try was "too 3d and not
proportional". He wants the box, "but a bit more 3d and less 2d".

- **Head:** a ball, about 40 percent of the height. No ears, no neck.
- **Face:** two small dark green dots, one thin bent line for the nose, and a
  small mouth that is flat under and arched over.
- **Body:** plump. The arms and legs are thick soft tubes with round ends.
  No hands, no fingers.
- **Colour:** pale mint green, a little darker near the edges and in folds.
- **Line:** a dark green line around each shape, as if drawn with a pen.

The body is still a true 3D model drawn live, not a video. A video cannot
change clothes. The model is one skin grown from blended round shapes. The
TV then draws it flat, like the box: one colour for each thing, a soft
darker tone, and the pen line on top.

## Outfits

Each Smiski has six places for a piece: head, face, body, feet, hand, back.

- **Streetwear:** beanie, hoodie, chunky trainers, chain, cross-body bag.
- **Zelda:** Link's green cap, tunic and belt, shield on the back, sword.
- **Skate:** helmet, knee pads, a board in the hand.

The first pieces are built by hand from simple shapes, so they fit the body
and bend with it. With Chris's yes, one piece is also made by an AI model
that turns a picture into a 3D object (a few cents on the fal.ai key). If
that piece looks good, new outfits get cheap to add. If not, the hand way
stays.

## Where it lives

- **TV:** a new screensaver theme. A theme already runs under the home
  screen, so the town is there whenever no app is open.
- **Phone:** a new page reached from the remote.
- **Mini:** one small file holds each person's Smiski
  (`var/village.json`), read and written through `/village`.
- **Shared drawing code:** `design/village/smiski.js` builds a Smiski,
  `ink.js` draws it and `town.js` builds the town, for both the TV and the
  phone, so the two always match. Since the town moves there are three
  more: `plan.js` (where each thing is and who lives there), `life.js`
  (what each Smiski does) and `folk.js` (shows them).
- **Aaron:** `/village` joins the short list of things a guest may reach.
  He still reaches nothing in the bedroom.

The 3D library (three.js) already runs on both TVs in theme 19. The town
keeps a copy of it in the repo, so the TV does not need the internet to
draw.

## Build order

Each step ends with something Chris can look at on the laptop.

1. **One bare Smiski.** No clothes, no town. Chris says yes or no to the
   look (see "The look"). Nothing else starts before this yes.
2. **Moves.** Breathe, walk, sit hugging the knees, wave, nap, peek.
3. **Outfits.** The six places, the three sets, and the one AI-made piece.
4. **The phone page.** Dress, name, save.
5. **The town.** The scene, the hour, the weather, the glow, everyone's
   Smiski.
6. **The TVs.** Only after Chris says yes. The living room computer needs
   its files copied by hand.

## How it is checked

- **Laptop first.** Every step runs in a browser on the laptop. No TV, no
  light and no speaker is touched.
- **The bedroom TV's engine.** `tools/panel_probe` runs the town in the same
  browser engine the bedroom TV uses, and counts the pictures per second.
- **Speed.** The bedroom TV shows 30 pictures a second, and the Mini is
  short of memory. The town draws at 1080p, 30 a second, with at most 4
  Smiskis. If the probe shows less than 30, the scene gets simpler.
- **Unit tests** for `/village`: who may save which Smiski, and what a
  guest may reach.

## The look

All pictures are in `design/village/shots/`. `design/village/shot.sh` takes
any of them again (the lines at its top say how).

**Chris picks C now.** He picked B first on 2026-10-06 and wanted C one
switch away. That evening he saw B on the living room TV and said "we want
shape C tho". B is called Drawn: the box, with a light side and a dark side
and a pen line. C is called Soft toy: no line, softer shade. A (flat) is
not offered. The town opens as C (`DEFAULT_LOOK` in `ink.js`), and B is the
one that is a switch away.

**The sun stands still** while the camera circles (`SUN` in `ink.js`, since
2026-10-07). It is high, and on the right when the camera looks from the
front. So the right side of a roof, a cap or a tree is warm and bright, and
the left side is a little cooler and darker, never black. Round the back the
shady side is on the right. `SUNNY` and `SHADY` in `ink.js` set the two
tints. `node design/village/sun_check.mjs` checks it with one box
(`sun.html`): two walls that differ, a shady wall that swaps sides half way
round, and a shady wall that stays soft. `game/shots/look-sun-front.jpg`
and `look-sun-back.jpg` show the town before (left) and after (right).

**Shadows fall away from that sun.** `FALL` in `ink.js` says where a
shadow lands for each unit of height. The ground picture (`town.js`) gives
each thing that stands a dark spot at its foot and a wider one that falls
that way, with a fade (`CAST`) that keeps its strength past the thing's
edge. Each Smiski has a soft spot that walks with it (`folk.js`). All of it
is painted once or drawn as one flat mesh, so a frame costs the TV nothing
more. `sun_check.mjs` also checks that a shadow falls on the shady side.
`game/shots/look-shadows-back.jpg` and `look-shadows-close.jpg` show
before (left) and after (right).

**The sea looks like water** (since 2026-10-07). Small light crests drift
on it, in short pieces, and fade out far away so they do not shimmer. The
sea turns a deeper blue (`pal.sea[3]`) as it goes away from the camera, and
it ends in a clean line at the pale sky, at the middle of `haze`. On the
side of the sun the water is a little brighter, with a few small sparkles.
Each small square of sea (0.8 wide) holds one sparkle at a random place
that blinks on its own clock, so the sparkles never stand in even rows
(they did until 2026-10-07, like a screen door, seen from the back and the
left). `node design/village/dots_check.mjs` photographs all four sides and
says WRONG where white dots on the sea share one step. A high sun's
reflection lands far out, so on the sun's side (where the flat way from the
camera to the water points toward the sun, `path`) the near sea has a glint
path of its own: the sparkles there are a little larger, lit longer and full
white. `node design/village/glint_check.mjs` says WRONG if, from the front,
the right half of the near sea does not show 20 more sparkles than the
left, or if they do not change in one second. It is all in the one sea shader in `town.js`, so a frame costs about the
same. `node design/village/sea_check.mjs` checks it from the front: light
crests, no dark blobs, a far sea darker than the near sea, a sharp line at
the sky, and crests that move in one second. `game/shots/look-sea-before.jpg`
and `look-sea-front.jpg` show before and after.

**The four short posts on the stone walk** by the pier are a warm grey
stone (`pal.bollard`), not black, since 2026-10-08: from the couch a dark
post read as a hole. `node design/village/bollard_check.mjs` says WRONG if
one is darker than the house doors from the front. The swing, the rails and
the windmill's axle keep the dark `pal.post`, so they keep a clear outline.
Their places are `BOLLARDS` in `plan.js`, read by both the town and the check.

**Street lamps look like toys** (since 2026-10-07). The 28 lamps stand
where `plan.js` puts them, but each is a thin post in soft sage green with
a cream globe (`pal.lamp` in `town.js`), not a dark pole.
`node design/village/lamp_check.mjs` checks from the front that no post is
darker than the house doors (it reads each post at two heights, so a Smiski
with a dark hat in front of one does not count). `game/shots/look-lamps-couch.jpg`
is the town at couch size.

**The stone walk ends cleanly** (since 2026-10-07). At each end of the quay
the ground is all stone or all earth, never a see-through mix, and the
earth starts right at the grass, so no sand shows between them. The switch
is where the shore is half quay (`stone` in `groundMap`, `town.js`), and the
grass's soft edge stops at the stone. `node design/village/quay_check.mjs`
checks both ends from the front: under 4 dots in 100 may be a mix.
`game/shots/look-quay-ends.jpg` shows the walk and its two ends.

**The grass meets the walk in one smooth line** (since 2026-10-08). Near the
shore the ground's rings of points bend with it: at every angle one ring
lies on the grass's edge and one on the water's (`bend` in `town.js`). So
where the grass edge moves in at each end of the quay, the drop to the stone
runs along the rings, not across them in teeth. The cliff's colours follow
the same edge on both sides of each slice. `node
design/village/slope_check.mjs` follows the grass's lower edge at each end
from the front and says WRONG if over 6 columns in 100 sit off the smooth
line (the page before had 9 and 17). `game/shots/look-quay-end-left.jpg` and
`look-quay-end-right.jpg` are the two ends at 3840 by 2160.

**The cliffs are soft bands** (since 2026-10-07). From the grass down to the
sea: a lip of grass, then three bands of earth, each a third of the cliff's
height and darker towards the sea, with a soft step between two (`CLIFF` and
`pal.earth`, `earth1`, `earth3` in `town.js`). Each slice of the ground's
picture is solid, so two slices that overlap draw no darker stripe. The old
see-through slices drew a soft stripe every 11 dots, and it shimmered as the
view turned. `node design/village/cliff_check.mjs` reads the cliff along the
shore at three heights, checks the bands get darker in two steps, and checks
20 pictures while the view turns. `game/shots/look-cliff-bands.jpg` shows it.

**The lawns have soft patches** (since 2026-10-07). Under the 340 small
spots, 60 large faint patches of a lighter and a darker green
(`pal.grass1`, `pal.grass3` in `town.js`) are painted once into the ground's
picture, so a frame costs nothing more. `node design/village/grass_check.mjs`
reads that picture itself (a canvas the page never shows), keeps the open
lawn in the sun, and evens it out over 5 squares of 24 dots, the way a couch
sees it. It asks for a spread of at least 14 between the light and the dark
lawn (it was 10.8 before, now 17.6) and no step over 7 between two squares
side by side. `game/shots/look-grass-patches.jpg` shows it.

**The grass is darker round each tree** (since 2026-10-07). `town.js` keeps
each tree's place and size, and the ground's picture paints a soft spot of
`pal.grass3` round each one, wider than its shadow. In the forest the spots
meet, so the floor there is the dark green itself. The picture keeps the trees
it drew (`trees` and `box` on the canvas), so `grass_check.mjs` compares the
grass just past each tree's shadow with open grass clear of every tree. It
asks for at least 6 darker at the middle tree (it was -1.9 before, now 9.6).
`game/shots/look-grass-trees.jpg` shows it.

**The rocks in the sea stand in groups** (since 2026-10-07). `ROCKS` in
`plan.js` puts 17 rocks in six small groups under the cliffs, each a big rock
with two or three smaller ones. Each rock has a thin flat ring of white foam
where it meets the water, fused with the rest, so a frame costs nothing more.
`node design/village/rock_check.mjs` reads the plan and fails a rock that
stands alone, more than eight groups, or a group of one size (before: 19
rocks in 19 groups). `game/shots/look-rock-groups.jpg` shows a group.

**The boats float** (since 2026-10-08). `BOATS` and `HULL` in `plan.js` hold
the five boats. Under each, still while the boat rocks, lies a soft dark patch
of water (its shadow), and two thin white rings grow out from its edge to half
again its size every 3 seconds and fade, half a cycle apart. The patch and the
rings are see-through, so they are not fused: three small meshes per boat, 15
in all, and `tick` sets each ring's size and how clear it is.
`node design/village/boat_check.mjs` reads the sea round each boat in open
water from the front, in six pictures half a second apart. It asks the water
just past the hull to be 12 darker than plain sea, a ring 16 lighter, and the
light to move from one distance to another by 15 (before: at most 2.9, 11.1
and 6.4; now 34 to 50, 23 to 26, and 28 to 36). From the front the blue and
the yellow boat count; the red one by the pier has the pier in its plain sea.
`game/shots/look-boats-float.jpg` shows two boats, 1.5 seconds apart.

**One command runs every look check:** `node design/village/look_check.mjs`
runs the nine checks above (sun, sea, lamps, stone walk, cliffs, grass,
rocks, sparkles in rows, boats) and ends
with "all clear". The gate runs none of them, so run it after any change to
theme 78, and add each new look check to its list.

- `compare.jpg`: the box beside the same pose drawn as A, B and C.
- `poses.jpg`: the bare Smiski in six poses, drawn as B.
- `town.jpg`: the picture a 65 inch TV shows, as C. `town-drawn.jpg` is
  the same picture as B.
- `town-real.jpg`: a part of that picture at 1920 by 1080 dots, as large as
  it is on a 34 inch desk monitor in the real size view.
- `town-grass.jpg`: the TV picture with green grass in place of the cream
  ground. Chris has not asked for it. It is one word in the address.

These are stills: nothing moves, the outfits are simple shapes, and no TV
has drawn them.

**First try, the same day, rejected.** Five looks lit like real objects:
`lamp`, `shelf`, `clay`, `glow`, `block` (their pictures are still in
`shots/`). Chris said no to all five: too 3D, and the Smiski had the wrong
shape. The code for them is gone.

## The sky, the view and the size

Chris asked for all three on 2026-10-06, after he saw the town from the
side under a coral sky.

- **Sky:** "blue. Very blue." It is `#1479f2`, with a few white clouds.
- **View:** "more like clash of clans like that point of view". The camera
  looks from the front and from above (35 degrees down) and has no lens, so
  a Smiski at the back is as big as one at the front. The town is now an
  island in the sky. The sky shows around it, because a view from above has
  no sky over the ground. The two side houses stand corner on, as buildings
  do in that game.
- **Size:** a standing Smiski is 2 inches tall on the glass of a 65 inch
  TV. He first said "presentable at sixty-five inch TVs with the characters
  averaging maybe like 3 inches in height". He saw 3 inches on the living
  room TV the same evening and said "theyre a little too big". The number
  is `TALL` in `town.js`.

What 2 inches means in numbers. A 65 inch TV is 56.7 inches wide and 31.9
inches tall. So a Smiski is about one sixteenth of the picture's height: 68
dots on a 1080p picture, 136 on a 4K one. The island with its 50 Smiskis
fills the TV (see "A town of 50").

**One rule for every screen.** The 2 inches stay the same. A larger TV shows
more sky around the island and a smaller TV shows less town. The page takes
the TV's size as `?tv=65` and the height as `?tall=2`. No TV sends its size
yet, so every TV shows the 65 inch picture, stretched to fit: a 55 inch TV
shows a Smiski at about 1.7 inches.

**Two ways to look on a screen that is not the TV.** Chris: "Keep it
actually the same height as on this screen as it would be on a sixty five
inch screen". `town.html` has a second switch for this:

- **Real size:** a Smiski is 2 inches on this screen too. The window shows
  only a part of the TV's picture. Drag to move around.
- **Whole TV:** the TV's whole picture, made small enough to fit.

A page cannot ask a screen how big it is. So `town.html` lists the screens
Chris uses by their dots: his 34 inch desk monitor (3440 by 1440) and a
MacBook Air. On any other screen, give `?screen=` in inches. With no size
known, the page shows Whole TV only. That is also right on the TV itself,
where the two views are the same.

**Not settled.** Chris has not seen 2 inches on the TV. If it is still
wrong, change `TALL` and build again. The ground is still the cream of the
box (`?ground=grass` on the laptop page shows green).

**Found while building it.** From above, a hat covered the eyes. A hat now
tilts with its head (`headFrame` in `smiski.js`), and each Smiski in the
town looks up a little.

## A town of 50

Chris, 2026-10-06, after he saw the first town on the living room TV:
"theyre a little too big, i also want like a town of 50 of them" and "i
want it to eventually look like a city". Built the same evening, on the
laptop.

- **The Smiskis are 2 inches**, down from 3.
- **The island is one and a half times as wide and as deep.** A main
  street runs from left to right and a cross street from back to front.
  They meet at a square with a fountain.
- **Nine houses.** Four face the main street, one stands at each side, and
  three stand at the back. The back three have two floors, and the one in
  the middle is the hall.
- **A park and a skate spot** at the front: a pond with a bench on the
  left, a court with a ramp and a rail on the right.
- **50 Smiskis.** They walk the streets, talk in the square, stand at
  doors, sit with their feet at the pond, ride boards at the skate spot.
  About a third wear nothing, as on the box. The rest wear streetwear in
  12 colours. Three are Link, in green, red and blue: two stand at the
  hall's door.

**Tall things stand at the back.** The camera looks from above, so a house
hides the ground behind it for about 4 units (three Smiskis). The front of
the town is open, and no Smiski stands close behind another.

**How 50 are made from a few.** Until the town moved, the page held 17
built figures, each a pose with an outfit, and showed each several times in
other colours. A Smiski that moves needs the same clothes in every pose, so
this changed: see "How a Smiski is built now" in the next part.

**Towards a city.** Not built. The plan of the town is a few lists at the
top of `town.js` (streets, houses, spots), so more streets and taller
houses are more lines in those lists. Three things change when it grows:
a taller house hides more behind it, an island that is larger than the TV's
picture needs a camera that moves over it, and more Smiskis need more
shapes or they start to look alike.

## The town is alive

Chris, 2026-10-06, late in the evening, about the village: "now make this
village move make every charachter have a life effeciently like in gta
kinda, NPC behaviour". Then: "Make them interact with each other too. Maybe
they're doing jobs together or maybe they're walking together or talking or
interacting but they're also doing their own thing. So it's like an actual
city."

Built the same night, on the laptop. It is the same village: the houses,
the streets and the camera did not change. Nothing reached a TV.

**What each Smiski has.**

- **A home.** One of the eight houses, about six to a house. The three
  Links live in the hall.
- **Friends.** The ones it lives with, and two from the rest of the town.
- **A job.** 43 are plain townsfolk, 4 are skaters, 2 Links guard the
  hall's door, and the third Link roams.
- **Four likes**, each stronger or weaker: company, play, its home, work.
  They set how often it picks each thing below.

**What a Smiski does on its own.** When it has nothing to do, it picks one:

- **Walks** to some other part of the town and stands there a moment.
- **Sits**: on a bench, on the rim of the fountain, at the pond with its
  feet at the water, or on the grass (some fall asleep there).
- **Looks out** over the edge of the island, at either end of the main
  street.
- **Watches the skaters**, and cheers when one lands a trick.
- **Goes home.** It walks in at its own door and comes out a while later.

**What they do together.**

- **Stop and talk.** Two friends who pass each other stop, turn to each
  other and talk. One greets with a wave. Strangers do it too, less often.
- **Go on together.** After that talk, half the time the two walk side by
  side to a bench, the fountain, the pond or a lookout, sit down there and
  talk some more.
- **Sit beside a friend.** One who sees a friend sitting alone goes and
  takes the seat next to it.
- **Stand in a ring.** One calls one or two friends to a corner of the
  square, and they stand in a ring and talk.
- **Play tag** in the park: one chases, the others run, a touch swaps them.
- **Carry boxes.** Two fetch boxes at the hall and carry them, one behind
  the other, to two houses. Then they talk at the hall's door.
- **Sweep.** One takes the broom from the hall, sweeps once round the
  square and puts it back.

**The skaters** ride laps of the court, go up the ramp and swing round at
the top, hop onto the rail and slide along it, hop with a full turn, stop
at the edge for a rest and say hello to someone who watches. Now and then
one rides out into the town and back. **The two guards** take turns to
march once round the square.

**A small bubble** shows over the head of the one who is talking (three
dots), one who cheers (!), and one who sleeps (z). Chris has not asked for
the bubbles. They are there so a talk can be read from the sofa.

**The town opens from the still picture.** Every Smiski starts where it
stood in the picture Chris liked, and goes on from there. The same second
of the town looks the same on every run.

### How it stays cheap

Chris asked for "efficiently". Four things do it.

- **The town is drawn once and kept.** The page keeps the picture of the
  town and how far away each dot of it is. On each frame it shows that
  picture and draws only the 50 Smiskis over it. A Smiski that walks
  behind a house or a lamp is hidden by it. (`keeper` in `ink.js`.)
- **A Smiski is not bent, it is swapped.** Each pose is a figure built
  ahead of time. A step is two of them shown in turn, and the other foot
  is the same figure as a mirror picture. So a walk costs no more than
  standing.
- **The life is short lists of steps.** "Walk there, turn, sit for 40
  seconds." No thinking on every frame. It takes 0.02 thousandths of a
  second a frame for all 50 (`life.js`).
- **Who is near whom is checked three times a second**, not 30.

Measured on the laptop (Apple M5): one frame costs half a thousandth of a
second at the TV's full sharpness (3840 by 2160), with the wait for the
graphics card counted. A TV theme may spend 4.

Measured on the living room TV (2026-10-06, its computer's built-in Intel
UHD 770 graphics): one frame costs 7.7 thousandths of a second at 3840 by
2160, with the wait for the graphics card counted. That is about double
the 4 a theme may spend, and a quarter of the 33 a frame has. The TV shows
a steady 30 pictures a second at full sharpness. See "On the living room
TV".

**If a TV cannot keep up**, the page draws fewer dots by itself: after 6
slow seconds in a row it goes from 2 dots for each dot of the stage to
1.5, then to 1. The Smiskis keep moving.

### How a Smiski is built now

- **A pack is one pose with every piece on.** The body, the face, and all
  the clothes a Smiski could wear in that pose (`PACKS` in `plan.js`).
- **One Smiski is each pack with only its own pieces showing**, in its own
  colours. So it keeps its hoodie when it sits down.
- **13 packs:** stand, step, wave, talk, sit on the ground, sit on a seat,
  hug the knees, carry, carry on the march, ride a board, and three for
  Link (on guard, and one for each leg on the march).
- **A new mix of pieces needs no build.** A new piece or a new pose does.
- **The TV page is 3.7 MB** (it was 3 MB).

### How to check it

```
node design/village/life_check.mjs 3600     # an hour of the town, no picture
python3 design/village/build_theme.py       # builds the TV page
design/village/bench.sh                     # what a frame costs on this machine
```

- **`life_check.mjs`** runs the town's life alone and fails if a Smiski
  leaves the island, stands in the pond or in a house, or walks on the spot
  for 20 seconds. It also prints the share of time spent on each thing.
  Two hours ran clean on 2026-10-06. About a quarter of the time is
  walking, a quarter talking, and 46 or 47 of the 50 are out of doors.
- **`?skip=120`** in the address of the theme or of `town.html` opens the
  town two minutes into its day, for a picture of a later moment.
- **`?probe`** makes the theme wait for the graphics card on each frame.
  `window.town` then holds the real cost of a frame on that machine. This
  is how to measure a TV.

### What it does not do yet

- **In the Drawn look the Smiskis stand still.** The pen line would have to
  be drawn again for the whole picture on every frame. Soft toy, the look
  Chris picked, moves.
- **Only the living room TV has it** (since 2026-10-06, 9:52 PM), as the
  island town. The village that fills the screen (below) is on the laptop
  only. Nothing is pushed, so the Mini and the bedroom TV still hold the
  still town.
- **No day and night.** The town does not follow the real hour yet.
- **A walk is four pictures.** It reads as small quick steps. A smoother
  walk needs more built poses.
- **Skaters never get off the board, and a Link cannot sit.** Their packs
  hold only those poses.
- **No new clothes.** The baggy pants and the rockers of the city goal are
  not built. With packs, a new piece is one more entry in a pack.

## The village fills the screen

Chris, 2026-10-06, late evening, with the island town on his screen:

> "remove these from this view, the whole thing should be dedicated to the
> village, lets make the village much bigger, i want it to take all the
> screen, it should be floating either, it should look like land and
> smiskis should be able to go into houses"

Then, while it was being built: "make it a bit more urban, less foresty
(just a lil bit) focus on making easy on the eyes but more dynamic
houseing", "taller buildings as well", and after the first picture: "tilt
it more so we can see the sky kind of so it's a little more flat. We still
want to see some sky in the frame."

What changed (built the same night, on the laptop only):

- **No clock and no cards.** The whole picture is the village. (He pointed
  at the cards. The clock went too, by his reason "dedicated to the
  village". One line in `theme.html` brings it back.)
- **Land, not an island.** The ground goes past the left, the right and
  the front of the picture. At the back it ends in low green hills, with a
  strip of very blue sky and four clouds above them. Nothing floats.
- **A flatter camera:** 26 degrees down, not 35 (`TILT` in `plan.js`). A
  Smiski is still 2 inches tall on a 65 inch TV: the page measures it again
  for the new angle.
- **About twice the town:** 21 houses and the barn instead of 9, plus 8
  tall buildings in a back row and 4 in its gaps. Houses have one to four
  floors, four roof shapes (two slopes, a point, a mushroom cap, flat with a
  water tank or plants on top), different widths, balconies, and striped
  awnings on the shops. Soft colours, and the back row is paler so it stays
  behind.
- **New places:** a lower street, a market with two stalls, a farm with two
  fields and a barn, and tables under the trees. Only a few trees.
- **Smiskis go into houses.** The door swings open, the Smiski walks into
  the dark doorway and is gone, and the door shuts. Its windows light up
  while somebody is in. Two friends can go in together.
- **New things to do:** keep a stall, buy at one (and talk with the
  keeper), tend the fields, sit at a table, call on a friend at home, and
  leave town by a road and come back later. The box carriers now take boxes
  from the barn to the market and to a house.
- **Another moment each time.** The page starts the day from a new dice
  each minute, 90 seconds in, so the Smiskis are never where the plan put
  them.

Checked: an hour of the life with no picture, nothing wrong (about 30% of
the time walking, 17% talking, 36 to 50 of the 50 out of doors). One frame
costs 0.6 thousandths of a second on the laptop at the TV's full size
(`bench.sh`). Not on a TV yet. The picture is `shots/village-land.jpg`.

### Back to the island, lower in the picture

The land version is gone again. Chris, after its picture: "No, I want even
more blue. Make it somewhat like the original island actually." Then: "Make
the original island but make it fill the bottom of the screen and then keep
the same scale of people on it."

The first try made the island bigger than the picture: it ran off the left,
the right and the bottom, with a farm and a market on the new ground. He
stopped it: "No make it like we so we can see the full island still.
Basically just do the original island but push it down to the ground more."

What it is now (on the laptop only, not on a TV):

- **The first island**, the same size and the same nine houses, pond, skate
  spot and trees, seen at 35 degrees again. A Smiski is 2 inches tall.
- **Low and in the middle.** The camera moved so the island sits in the
  middle from left to right, with its earth about 10 dots above the bottom
  edge. That is as low as it goes with the whole island in the picture. Its
  top edge is about 300 dots from the top, where it was about 170, so there
  is more sky over it, with five clouds, and two more low beside it.
- **It does not bob.** The first island floated up and down a few dots.
  This one stays still, so its earth never touches the edge.
- **Kept from the land version:** no clock and no cards, the doors that
  open and the windows that light up, two friends who go in together, a
  visit to a friend's home, and another moment of the day each time the
  page opens.
- **Gone with the land:** the farm, the barn, the market, the tables, the
  roads out of town and the tall back row. They need more ground than the
  island has. The game plan below still counts on more houses: they come
  when the town grows, as part of the game.

Checked: an hour of the life with no picture, nothing wrong. One frame costs
0.9 thousandths of a second on the laptop at the TV's full size. The picture
is `shots/island-low.jpg`.

## The island in the sea, and the view that circles it

This is the island now. It is on the laptop only. No TV shows it and it is
not pushed.

Chris, 2026-10-06, with a picture of the island of the game Tomodachi Life:
"I want it like this angle exaclty but the view is always slowly rotating
around the island and the smiskis are all around the island". Then: "I want
the island to be larger and longer and have levels to it just like the
screenshot I showed you. I Want it rich and full of space and detail". And
on 2026-10-07, after he saw that long island: "Now is good, but I want the
island to have you know, different topography as well", "Make it twice the
size".

What it is:

- **Twice the ground.** The island is about 60 units long and 37 deep. The
  one before was 41 by 26.
- **The ground goes up and down.** A mountain of three steps with a rock
  peak and snow on it. The heights, two steps with the lookout tower. A rock
  at the right end with the lighthouse. Three soft hills: one with a forest,
  one with a windmill. A valley between the mountain and the heights.
- **Water on the island.** A stream starts in a small lake on top of the
  mountain, falls down three waterfalls, runs under a bridge on the main
  street, through the pond, and over the beach to the sea.
- **Three beaches** with palms and sunshades (front left, front right, and
  one at the back of the valley), a stone quay with a pier, cliffs, two
  small islands and five boats.
- **23 houses, high and low.** Three stand in a row on the mountain, one
  higher up, three on the heights, two face the harbour.
- **Stairs.** Six stone stairs join the levels. A Smiski climbs them one
  step at a time.
- **The camera circles the island**, once in five minutes, and keeps the
  whole island in the picture. Drag turns it by hand and the wheel comes
  closer. A message `{orbit: {turn, tilt, zoom}}` does the same from
  outside. That is the door for a phone remote.

What it costs you: a standing Smiski is a little over 1 inch tall on the 65
inch TV. It was 2 inches on the first island and about 1.6 on the long one.
The whole island stays in view, so a bigger island means smaller Smiskis.

How it is built:

- `village/plan.js` holds the island as plain numbers: its edge, the steps
  of the high ground, the stairs, the stream, every house, and every point
  a Smiski can walk to. `high(x, z)` gives the height of the ground at any
  place.
- `village/town.js` draws it. All still shapes are one mesh, and the
  colours of the ground are one picture seen from above.
- `village/orbit.js` is the camera.
- `village/life.js` moves the 50 Smiskis on a flat map. `village/folk.js`
  lifts each one to the ground under its feet.

Checked on the laptop:

- `node village/map_check.mjs` says "all clear": no point, way or house is
  in the sea, in the stream, inside a house or up a wall with no stairs.
- `node village/life_check.mjs 3600` runs an hour of the town with no
  picture: "nothing wrong".
- One frame costs 3.5 thousandths of a second at the TV's full size
  (`./village/bench.sh 200 2`). A frame may cost 33. Not measured on a TV.
  If a TV is slow, the page draws fewer dots by itself.

The pictures are `village/shots/island-big-four-sides.jpg`,
`island-big-mountain.jpg` and `island-big-harbour.jpg`.

## The game: the story, the goal and each day

**Replaced on 2026-10-07 by `design/GAME.md`.** Chris gave the game a new
centre: you are the mentor of one shy Smiski, with a story of 180 days.
The text below is the first plan, kept for its ideas (needs, the box, the
vote). Where the two differ, `GAME.md` counts.

Chris, the same message: "lets start working on the mechanics and the goal
and narrative behind this village as well as the daily stuff we need to do,
lets make a goal to make this as engaging as possible myb like Sims as
well, elements of that."

This is the plan. None of it is built. It keeps his answers from earlier
that day: everyone in the apartment plays, a short visit each day with more
on a day you want it, growth by waiting timers, one choice a day, an egg to
roll for a power-up, and a missed day that costs something real.

### The story

Smiskis are shy. In the real toys' story they hide in corners and come out
only where they feel safe. Ours have built a village behind the TV. Each
of us has one Smiski there: it lives in its own house, wears what you pick
and has its own friends. When the village feels like home, more Smiskis
move in. When nobody looks after it, they get shy and hide, and some move
away.

### The goal

A town of 50 happy Smiskis that fills the land. The steps on the way:

- **Hamlet:** our own Smiskis and a few neighbours, the square, the first
  houses.
- **Village (20 Smiskis):** the market and the farm open.
- **Town (35):** the skate spot, the tables, the back row.
- **Full town (50):** every house full, and every Smiski happy for a week.
  A festival on the TV, then the seasons start.

### What each Smiski has (the part from the Sims)

- **Four needs:** sleep, food, fun and friends. Each one drops slowly
  through the day. A Smiski fills them by itself where the town has the
  place: it sleeps at home, eats at the market or the tables, skates or
  plays tag, and talks.
- **A mood, from its needs:** happy, fine, shy or sad. It shows on the TV.
  A happy Smiski bounces and waves. A shy one hides behind a house and
  peeks out.
- **Friends** grow from time spent together. Best friends meet every day.
  Two best friends can move in together.
- **A job and a skill.** Farmer, stall keeper, skater, builder, guard. A
  job earns coins for the town. A skill grows with practice, and it shows:
  a better skater lands bigger tricks, a better farmer grows bigger crops.

### Each day: one to three minutes on the phone

1. **Open today's box.** Real Smiskis come in boxes you cannot see into.
   Ours too: one free box a day, with a piece of clothing, a thing for your
   house, or now and then a new Smiski who wants to move in. Some are rare,
   and each set has one secret one. Each day in a row makes the next box a
   little better. (This is the egg roll from his earlier answer.)
2. **Plan your Smiski's day.** One tap: work at the market, skate, visit a
   friend, or stay home. It then does that on the TV all day.
3. **Vote on the town's choice.** One question a day for the whole
   apartment, such as "Build the bakery or the playground?". The most
   votes win.
4. **Collect** what the town made since yesterday: coins from the jobs and
   food from the farm. Coins pay for new houses and places. A building
   takes some hours, and the builders work on it on the TV.
5. **Send a gift** to someone else's Smiski, if you want. It finds it at
   its door.

### When nobody comes

- **One day:** the Smiskis get shy. Fewer come out, and some hide.
- **Three days:** one packs a bag and sits at the edge of town.
- **Five days:** it leaves. A box can win it back.

### The TV is where it happens

A choice on the phone shows on the TV: your Smiski goes to work, the new
house goes up, a new Smiski walks in from the edge of town with a bag. The
phone keeps a short list of town news for when you were away, such as
"Moss and Pip are best friends now".

### What to build, in order

1. **Needs and moods in the life.** On the TV only, no phone yet. A sleepy
   Smiski goes home, a hungry one goes to the market, a shy one hides.
2. **One saved town on the Mini.** Both TVs show the same town, and it
   goes on from where it was instead of starting again.
3. **Your own Smiski:** a Village page on the phone to pick it, dress it,
   see its needs and plan its day. This is the first thing Chris asked
   for.
4. **The daily box and the town's choice.**
5. **Coins, building and growth.**

### For Chris to decide

- **Start small, or start full.** My pick: start with 12 Smiskis in the
  middle of the town and grow to 50, because the growth is the goal. The
  cost: the TV looks emptier for the first weeks. The other way: all 50
  from day one, and the game is about moods, friends and clothes.

## The city idea: asked for, tried, set aside

All on 2026-10-06, late in the evening. The village above is the town.

**What Chris asked for.** He called it "the eventual goal" and said "save
that". His words:

> make it look much more urban. The aspect ratio is good and the sizing of
> things is also good, but what we're looking for here is more of an urban
> downtown New York graffiti-filled environment. We want the skate park to
> be a bigger element in this land. I want to see high-rises with graffiti
> on the outsides of them. I want to see alleyways. I want it all to just
> feel a little more dark and a little more gritty. And I'd like the
> people, the actual Smiski characters, to be wearing some cool clothes
> like baggy pants. I want them to be look like metal band rockers and
> just in general a more diverse group of Smiskis.

For a first step he asked for less: "for now just make this more look
urban kind of like sims".

**What was tried.** A clean city on the same island, with the same camera
and the same 2 inches: an avenue with lane marks and crossings, two side
streets, eleven buildings (shops with awnings in front, towers of up to
six floors behind), a park with a fountain and a basketball court, a skate
park about four times as large, and five cars.

**What he said.** He saw the first picture and said "go back to the
original design". Of the village he said "i liked this one". He gave no
reason.

**Where things are now.**

- **The village is the town.** The code, the TV theme's page and both TVs
  are as they were. The city reached no TV.
- **The city try is kept** on the branch `claude/smiski-city-try` (one
  commit, not pushed). Its picture is `design/village/shots/town.jpg` on
  that branch. It is not finished: the TV page was never built from it.
- **Do not start the city again unasked.** If he asks, find out first
  what he liked in the village. A guess, not his words: the round, soft
  houses and the cream ground look like Smiski, and a grid of grey streets
  and boxes does not.
- **The people part of the goal stands on its own.** Baggy pants, rocker
  outfits and a more mixed crowd need no city. He has not asked for them
  as a next step.

**Found while building the try.** These hold for any taller town.

- **A tower can be about 5 units tall, which is four Smiskis.** A taller
  one at the back of the island goes off the top of the TV's picture. A
  real high-rise needs smaller things or a camera that moves.
- **Only a front wall and a roof show.** The camera looks straight from
  the front, so side walls are seen edge on. An alley shows as a strip of
  ground between two roofs.
- **A car hides the sidewalk behind it**, about as deep as the sidewalk
  is wide.

## On the living room TV

**Live since 2026-10-06, 7:48 PM.** Chris: "can you put it on the living
room tv first". The town is screensaver theme 78, Smiski town, and it is
that TV's picked screensaver. The bedroom TV does not have it.

**The town of 50 is live there since 8:17 PM the same evening.** Chris:
"yes put it on the living room tv". It replaced the first town (four
Smiskis at 3 inches, drawn as B), which he had judged on the glass.

**The moving town is live there since 9:52 PM the same evening.** Chris:
"yes put it on the tv". What the TV's own page said, read three times over
40 seconds:

- **It runs at 30 pictures a second.** The time from one frame to the next
  is 33.3 thousandths of a second, which is the full rate.
- **It is as sharp as the TV:** 3840 by 2160. The page did not lower its
  sharpness.
- **One frame costs 7.7 thousandths of a second**, with the wait for the
  graphics card counted (30 frames drawn in a row, each one waited for).
  The page's own share of that is 0.9. The rule for a theme is 4, so the
  town is over it. A frame has 33, so the town uses a quarter.
- **The town lives:** 43 to 48 of the 50 were out of doors, 10 to 25 of
  them walking. It drew in 0.7 seconds. No error.
- **Not checked: the home screen with the town under it.** The town keeps
  moving there, under the glass cards. If the home screen or the remote
  feels slow, draw the town one step less sharp (`px` 1.5 in `theme.html`,
  a little over half the dots).
- **Before this copy the TV's pick was theme 77**, the blue hill town.
  Somebody chose it on the phone after 8:17 PM.
- **The way back:** the still town's page is in
  `JarvisLivingRoom\backup-20261006-smiski-alive` on the living room
  computer.
- **The picture:** `design/village/shots/living-room-tv-alive.jpg` is the
  page's own picture of itself.

What the TV's own page said after the second copy (read from the page, not
from the glass):

- **It drew.** The page is `78-smiski-town.html`, the canvas is 3840 by
  2160 (the TV's full sharpness), and the island is in it.
- **It took half a second** (495 thousandths) from the page's start to the
  finished town, on the living room computer's built-in graphics (Intel
  UHD 770). The first town took 1.07 seconds: it drew a pen line, and look
  C has none.
- **It moves.** The island floats up and down a few dots and the four
  clouds sway. The Smiskis stand still.
- **It shows the room's real data:** the clock, the weather, the lights
  and a headline, on the frame's cards.
- **No error.** `design/village/shots/living-room-tv.jpg` is the page's
  own picture of itself.

How it got there:

- **One page.** `design/village/build_theme.py` writes
  `design/screensavers/78-smiski-town.html` (1.7 MB then, 3 MB with the
  town of 50) from `theme.html`, `ink.js`, `town.js` and `pack.js`. The
  Smiskis are built ahead of time on the laptop (`bake.html`) and kept
  inside the page.
- **Drawn once.** The town is drawn one time into one canvas. After that
  the page only moves that canvas and the clouds, so a frame costs almost
  nothing.
- **Placed by a script.** The files went to
  `C:\Users\Public\jarvis-staging-smiski` on the living room computer,
  and `place.ps1` there copied them into the live folder. The old theme
  list is in `JarvisLivingRoom\backup-20261006-smiski`. Before the first
  copy the TV showed the screensaver with theme 75, Under the sky. Before
  the second copy somebody had picked theme 73, Seaside kitchen, on the
  phone. The script picks the town again each time it runs.

What is not done:

- **Pushed on 2026-10-06 (commit aa7595d).** The Mini has the theme's
  files, and its own reader lists the town first of 57 themes. So the
  phone's Settings has a tile for it: Settings, Screensaver, Themes. The
  push restarted nothing on the Mini. The living room computer's list is
  the same as main's again.
- **The bedroom TV.** The phone can pick the town for it now. Nobody has
  picked it there, and its engine and its 30 pictures a second are not
  tested with this theme. Its page keeps the theme list it loaded, so the
  Right key reaches the town only after that page loads again.
- **Chris has not said how the town of 50 looks on the glass.** A page can
  say what it draws. It cannot say whether the TV is on.

## The switch between Drawn and Soft toy

**In the code (done).** A look is five numbers in one table (`LOOKS` in
`design/village/ink.js`). `setLook('toy', 0.6)` fades the whole picture to
the other look in 0.6 seconds. Nothing is built again. The Soft toy look
also skips the line step, so it costs less to draw.

**On the laptop (done).** `design/village/town.html` has the switch in its
corner, beside the switch for Real size and Whole TV. To open it: start the
`screensavers` preview, then go to `/design/village/town.html`.

**In the phone's Settings (not built yet).** It cannot exist before the
town is a theme on the TVs, because Settings shows a theme's own controls
only for a theme the TVs have. It needs no new path:

- **Where Chris finds it:** Settings, Screensaver, Themes. With the Smiski
  town picked, two buttons show under the tiles: Drawn and Soft toy. This
  is the place where a picture theme shows the controls for its words.
- **Where the choice is kept:** the Mini already keeps one word for each
  theme (`var/theme_layouts.json`, `POST /wallpapers/layout`). The town's
  word is `soft` or `toy`. Both rooms share it.
- **How a TV hears it:** each TV already hands a theme its word, in the
  address when the theme opens and in a message when the word changes.
  The phone already nudges the TV after a save, so a flip shows in a few
  seconds. `town.html` reads that word today (checked on the laptop).
- **Who may flip it:** Chris and Megan. Aaron may not, because the word is
  shared with the bedroom. That is how picture themes work today.

The town is theme 78 now (see "On the living room TV"). Its page already
reads the word: `?layout=toy` in the address, or a message with `layout`.
What is left to change:

1. Done on 2026-10-06: `design/screensavers/78-smiski-town.html`, its line
   in `themes.js` (group `Alive`), and its two small pictures.
2. `homectl/wallpapers.py`: `set_layout` takes a word only for a picture
   theme today. Let the town keep `soft` or `toy`.
3. The rule for a valid word is written out in four files and a test keeps
   them the same: `homectl/wallpapers.py`, `tvos/standby.js`,
   `livingroom/ambient.mjs`, `livingroom/bridge/lights_bridge.py`, and
   `tests/test_a_pin_becomes_a_theme.py`.
4. `web/remote.html` and `web/remote.js`: the two buttons, shown when the
   town is the picked theme. They save through `laySave`, as the picture
   controls do.
5. The living room computer needs the new files copied by hand.

## What a TV theme must obey

Found on 2026-10-06. Each one changes how the town is built for a TV.

- **The servers hand out only a theme's own page and a few shared files.**
  Solved: `build_theme.py` packs the town's code into the one page.
- **A theme may load code only from cdnjs.** Solved: the 3D library is
  there. The round box is now written out in `town.js`. The other add-on
  grows a Smiski, and the TV page does not grow any.
- **A theme may spend 4 thousandths of a second on a frame.** The town is
  drawn once and kept, and each frame draws the 50 Smiskis over it. On the
  laptop that costs half a thousandth (see "How it stays cheap"). On the
  living room TV it costs 7.7, which is over the rule, and the TV still
  shows 30 pictures a second. The bedroom TV is not measured.
  `tools/panel_probe` measures it in the bedroom TV's engine.
- **Growing a Smiski takes up to 2 seconds**, and the page is frozen for
  that time. Solved for the TV: each shape is built ahead of time. The
  laptop's `town.html` still grows the 17 shapes, at a coarser grain
  (`?cells=80`), so it opens in a few seconds.
- **A new piece or a new pose needs a new build.** The TV page holds 13
  poses, each built with every piece on. A new colour, or a new mix of
  those pieces, needs no build. So the phone can dress a Smiski in any of
  the pieces the page already holds. A piece it does not hold needs a new
  build of the page.
- **A TV that is not 65 inches must say so.** The page takes it as `?tv=`.
  The living room TV is 65 inches. The bedroom TV's size is not written
  down anywhere yet.
- **A face is small on the TV.** At 2 inches a Smiski is 68 dots tall on a
  1080p picture, so an eye is about 2 dots. The page draws at twice the
  size and makes it small, which keeps the pen line smooth. That costs
  four times the work. The living room TV carries it (see "On the living
  room TV"). The bedroom TV is not measured.

## Choices still open

Each has a pick already. Chris changes any of them with one word.

- **Colour:** every Smiski is the classic green. Outfits tell them apart.
  (Other way: each person picks a body colour.)
- **Camera:** one fixed view from above, as Chris asked (see "The sky, the
  view and the size"). (Other way: the camera follows one Smiski at a time.)
- **Ground:** the cream of the Smiski box. (Other way: green grass, in
  `town-grass.jpg`.)
- **Players:** Chris, Megan, Aaron. (Other way: add a guest Smiski.)

## After the first version

Chris's answers from 2026-10-06, kept for the game that comes next:

- **Daily visit:** 30 seconds that count, and more to do on a day you want
  it.
- **Growth:** waiting timers, one small choice a day, and an egg you roll
  for a power-up.
- **A missed day costs something real.** Not only a dimmed light.
