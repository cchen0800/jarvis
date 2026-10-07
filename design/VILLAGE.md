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
  phone, so the two always match.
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

**How 50 are made from 17.** A shape is a pose with an outfit (`KINDS` in
`town.js`). Each shape is built once. The town shows each shape several
times, each time turned another way and in other colours (`SPOTS` says
where, `stamp` in `pack.js` does the colours). So the TV page holds 17
built figures, not 50, and it is 3 MB.

**Towards a city.** Not built. The plan of the town is a few lists at the
top of `town.js` (streets, houses, spots), so more streets and taller
houses are more lines in those lists. Three things change when it grows:
a taller house hides more behind it, an island that is larger than the TV's
picture needs a camera that moves over it, and more Smiskis need more
shapes or they start to look alike.

## On the living room TV

**Live since 2026-10-06, 7:48 PM.** Chris: "can you put it on the living
room tv first". The town is screensaver theme 78, Smiski town, and it is
that TV's picked screensaver. The bedroom TV does not have it.

**The town of 50 is live there since 8:17 PM the same evening.** Chris:
"yes put it on the living room tv". It replaced the first town (four
Smiskis at 3 inches, drawn as B), which he had judged on the glass.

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

- **The phone does not list it.** The phone gets its theme list from the
  Mini, and the Mini does not have theme 78 until a push. To go back to
  another screensaver: Settings, Screensaver, pick any tile for the living
  room. To return to the town after that, run `place.ps1` again, or push.
- **The living room computer's theme list is ahead of main.** If another
  session copies main's `themes.js` there before a push, the town drops
  out of the list that Right walks through. Its page stays.
- **The bedroom TV.** Not asked for yet. Its engine and its 30 pictures a
  second are not tested with this theme.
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
  drawn once, then only moved. The cost of a frame is not measured.
  `tools/panel_probe` measures it in the bedroom TV's engine.
- **Growing a Smiski takes up to 2 seconds**, and the page is frozen for
  that time. Solved for the TV: each shape is built ahead of time. The
  laptop's `town.html` still grows the 17 shapes, at a coarser grain
  (`?cells=80`), so it opens in a few seconds.
- **A new outfit or a new pose needs a new build.** The TV page holds the
  17 shapes as they were built. A new colour needs no build. Dressing a
  Smiski from the phone in a new piece needs the TV to get a newly built
  shape some other way. Not designed.
- **A TV that is not 65 inches must say so.** The page takes it as `?tv=`.
  The living room TV is 65 inches. The bedroom TV's size is not written
  down anywhere yet.
- **A face is small on the TV.** At 2 inches a Smiski is 68 dots tall on a
  1080p picture, so an eye is about 2 dots. The page draws at twice the
  size and makes it small, which keeps the pen line smooth. That costs
  four times the work, and it is not measured on a TV.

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
