# Screensaver themes

Fifty designs for the TV screensaver, for Chris to pick from. Each theme is one
HTML file that runs on its own. Open `index.html` to see them all, then open
one to watch it move.

**On the TVs (2026-10-02):** start the screensaver, then press Right. After the
four built-in scenes (flow, aurora, sky, photos) come all fifty themes, with
the name and number shown for a few seconds. `tvos/standby.js` shows a theme
in a frame and posts it the room's real weather, music, lights and headline,
so the cards stop showing the sample data. The bedroom serves this folder at
`/tvos/themes/`; the living room at `/themes/`, and the P3 needs a copy of it
in `public/themes/` (without `shots/`).

## One theme on every screen (2026-10-09)

Chris: "themes match when the screen is unlocked and match on remote app so
that the screensaver matches", and the home clock's font must be the lock
screen's. Four parts make it so:

- **The picture stays.** After a wake, whatever the screensaver showed stays
  under the TV's home screen: a theme (as since 2026-10-04) and now Smiski,
  the drawn scenes and the photos too (`tvos/standby.js`, `lie` and `rest`).
- **The type carries over.** A theme marks its clock `data-clock` and its date
  `data-date` (frame.js finds `.fr-clock`, a theme's own `*-hm` and `*-date`
  by itself). frame.js tells the TV page their font, and while the theme runs
  under the home screen, the home clock and date are set in it. A clock drawn
  on a canvas names its face with `Frame.face({family, weight, style})`
  (city.js does). The face loads in the page from Google Fonts, or from the
  TVs' own `tvos/fonts/` when it is one of those.
- **The words fade over.** Under the home screen a theme's words go by its own
  rules (`.fr-home X {display:none}`); frame.js reads those rules and fades
  each X out first, so the theme's clock hands over to the home clock.
- **The phone wears it.** The phone's background is a poster of what the TV
  shows asleep or rests on awake, else the room's pick. `posters/` holds three
  stills of every choice (the full 1920x1080, `-tall` for a phone held
  upright, `-tile` for the Themes page): `node tools/theme_posters.mjs [ids]`
  makes them, about 4 minutes for all. A new theme needs its posters (a test
  checks), or the phone falls back to the small tile.

**Favourites and deletes.** The phone's Themes page (Settings, Screensaver,
All themes; or `/#themes` on a laptop) stars and deletes themes. The Mini keeps
one list for both rooms (`var/theme_prefs.json`, `POST /wallpapers/themes`).
A favourite comes first on the phone and in both TVs' Left and Right; a
deleted theme leaves both, waits under Deleted, and can come back. Its files
stay in this folder: a room resting on it keeps it until another is picked.

## Living themes (71 onward)

From 2026-10-05 the themes after 70 are alive: the scene itself carries the
room's data. The news arrives inside the picture (a tower goes dark and its
rooftop band runs the story), the real weather is drawn on the scene, the
room's lights are things in it. `ALIVE.md` lists the twenty designs and the
web baselines; `ALIVE-BUILD.md` is the contract for building one.

A theme also keeps running under the TV's home screen once the screensaver
goes away, for continuity (Chris, 2026-10-04). The frame sits in a layer
under the page (`tvos/standby.js`, `.jsb-under`), the page goes see-through
where its wallpaper was, and the theme hears `{home: true}` so it hides its
clock and cards. An app over the home screen pauses it.

## The Smiski town (78)

`78-smiski-town.html` is a built file. `design/village/build_theme.py` writes
it from the town's own code in `design/village/`, with the Smiskis built
ahead of time inside the page (that is why it is 3 MB). Change the files
there and run the script again. Do not edit the page by hand.
`design/VILLAGE.md` is the plan.

## Living cities (79 to 83)

Chris, 2026-10-06, with a picture of a crowded sunlit city seen from a
cluttered room: five "permanent living cities", full screen, the news at the
side and not in the old cards, and something to do with the remote. They are
five places in one painted city: 79 High window (his picture, made wide),
80 Cloud deck, 81 Harbour shop, 82 Golden roof, 83 Blue hour.

A city is one painted backdrop and `city.js`, which makes it live. Nothing in
it is a loop of video, so it never repeats.

- **What moves:** cars on the roads, trains on the viaduct, a ferry in the
  harbour, aircraft at every distance, an airship or a flock of birds now and
  then, glints on glass, steam, lights on the masts, and the camera, which
  drifts a few pixels so no bright thing stays on the same dots.
- **The news is on a board that belongs to the room,** at the side: a green
  terminal types it (79), a split-flap board flaps it (80), a teleprinter
  prints it (81), a sign of small lamps runs it in (82), a lit shop sign
  flickers and comes back with it (83). The time, the weather and the song
  are on the same board, or on the city's own screens.
- **The city's screens are real:** one is the clock, one shows the story's
  photo, one the weather, one the song's cover. Each is laid on its four
  corners in the picture, so a screen seen from the side stays true.
- **The weather falls over the city.** Rain, snow, fog and storm. Above the
  clouds (80) no rain falls: the cloud thickens, and a storm flashes in it.
- **Lamps in the picture are the room's lights:** in the light's own colour
  when it is on, dim when it is off (the paper lanterns of 83, the bulbs of
  82).
- **No colour is laid over the picture by the hour.** 83 is painted just
  after sunset, with every window lit, and stays that way.

**The remote.** On the screensaver, with a city up:

| Key | What it does |
| --- | --- |
| Up | Looks closer: the camera moves to the first place and names it |
| Arrows | Go to the next place that way |
| OK | Does that place's thing: the next story, another weather for a minute, an airship, a train, a light on or off |
| Back | Goes out again (so does Down with no place below, and 40 quiet seconds) |

Before Up, every key does what it always did: Left and Right change the
theme, Down hides the board, OK wakes the TV. `tvos/standby.js` hands the keys
over (`themeKey`), and takes them back by itself from a theme that says
nothing for a minute. The phone's Previous and Next always change the theme.

**To make another city:**

1. Write what to paint in a text file and run
   `.venv/bin/python tools/picture_theme.py scene PICTURE city-NAME --ask-file ASK.txt`
   (about 25 cents). `PICTURE` is `pictures/city-window.jpg` made 1920 wide,
   so the new place is painted in the same style. Ask for: an empty sky and
   empty roads (the moving things are drawn), no words, two or three screens
   that are switched off and face the viewer, and one large blank board at the
   side, seen flat on. To change one thing in a backdrop, give the backdrop
   itself as `PICTURE` and say "change only one thing".
2. Copy a city page, name the picture, and open it with `?map`: the page
   draws a grid with its numbers, and every road, screen and place you have
   measured, over the picture. `./shot.sh NN-name.html 4 "&map&quiet"`.
3. `?look=2` opens on the third place. A shot at 16 seconds catches a new
   story arriving. `?sky=rain` shows a weather.
4. Add the line to `themes.js` (group `Cities`) and make the tile.

**The living room's P3 needs:** `city.js`, `city.css`, the five pages,
`pictures/city-*.jpg` (not `city-source.webp`), the five tiles, `themes.js`,
and the new `standby.js` and `app.js` (the keys).

## Four pictures that live (84 to 87)

Chris, 2026-10-07, with four pictures: "Design a bunch for these photos. For
the tennis one, I want you to actually create some type of basic logic that
can simulate random tennis game." Each is one page with its script inside.
Nothing in them is a loop of video. They use the TV's own fonts only.

- **84 Blue court.** A tennis court seen from straight above. The match is
  real and is in its own file, `court.js`, with no drawing in it: a ball
  under gravity, a net, two players with a top speed, shots aimed at a spot
  and missed by chance, serves, faults, and the true score (games, deuce, a
  tiebreak, best of three sets). The players change ends, and two new ones
  walk on after each match. The page draws each player from one set of
  joints with heights: seen from above it is the body, and pushed along the
  sun's line it is the long shadow. The words are in a building's shade at
  the left.
- **85 High pasture.** The meadow painted wide with its animals taken out
  (`tools/picture_theme.py widen`). A flock of seven sheep is drawn on it
  and lives: they graze, look up, walk and stay together. Wind crosses the
  grass, and a hawk turns over the peak.
- **86 Warm and cool.** Two wheels of stacked paper that turn against each
  other like gears, drawn with plain shapes. The white part is where the
  two cross.
- **87 Soft dune.** One shader (`Frame.gl`). A machine with no graphics chip
  gets the same picture, still.

**The remote.** `frame.js` now has `Frame.remote(fn)` and `Frame.take(mode)`
for any theme (the cities keep their own code). Each of these four asks for
Up alone. After Up it holds every key and shows what each does in a small
strip. Down or Back gives the keys back, and so do 40 seconds with no press.

| Theme | Left and Right | OK | Up again |
| --- | --- | --- | --- |
| Blue court | watch one player, or the ball | slow motion | closer |
| High pasture | send the flock that way | a gust of wind | |
| Warm and cool | change the colours | a wave | |
| Soft dune | change the colours | a wave | |

The colours a person picks stay (the page keeps them in the browser's own
store, one per TV).

**To look at the match:** `84-blue-court.html?seed=7` plays the same match
each time, `&skip=40` starts 40 seconds in, `&speed=3` plays it fast,
`&look=2` opens it close. `tests/test_four_pictures_come_alive.py` plays
twelve whole matches without a screen and checks the score against the
rules.

**What the living room PC needs:** the four pages, `court.js`, `frame.js`,
`themes.js`, `pictures/high-pasture.jpg`, the four tiles in `thumbs/`, and
the new `server.mjs` (it hands out `court.js`).

## Live LA (88)

`88-live-la.html` shows pictures that are minutes old, from two public
sources. It is the one theme that loads pictures from other sites.

- **The backdrop** is the GOES-West weather satellite's picture of Southern
  California (NOAA, free, no key). A new one arrives every 5 minutes. At
  night it shows city lights and low cloud, by day true colour.
- **The dots** are Caltrans road cameras in LA, each at its real place on
  the map. The card at the top right shows the next working camera every
  20 seconds. A camera's picture is 320x260 and renews every 2 minutes.
- **Most cameras are down at any moment** (182 of 478 worked on 2026-10-07).
  A dead one sends a white "Temporarily Unavailable" card, and a few send
  the same old picture for days. The page reads each picture's pixels and
  skips both kinds. The list of 41 cameras is in the page; to change it,
  take names from `https://cwwp2.dot.ca.gov/data/d7/cctv/cctvStatusD07.json`.
- **No rule changed.** Both TVs' theme pages already allow https pictures
  (`THEME_CSP` in `server.py` and `livingroom/server.mjs`). They forbid
  outside video and any fetch, so live video would need that rule widened.
- **The map fit** (`toSat` in the page) turns a latitude and longitude into
  a pixel of the 2400 pixel satellite picture. It was fitted to five points
  of the coast. If NOAA moves or resizes the picture, the dots land wrong.
- **To check it in the bedroom TV's engine**, serve the repo with the TV's
  page rule as a header and open the page with `tools/panel_probe`. A page
  opened from a hidden browser pane loads nothing: the theme waits until it
  is shown.

## Ten from Chris's Pinterest (89 to 98, 2026-10-09)

Chris asked for "ten more themes that are very thoughtful and artistic" from
his Pinterest. Each comes from one pin (`pictures/<slug>-source.png`), painted
wide to 3840x2160 with `tools/picture_theme.py scene`. Group "Pinterest".

- **89 Cloud strips:** one cloud on cobalt, cut into strips that drift out of line.
- **90 Flower plain:** white towers on a plain of orange grass, the flowers in the wind.
- **91 Summer stairs:** a boy on concrete stairs under a summer cloud that grows.
- **92 Glass basin:** a running tap into a glass basin; OK turns the tap off.
- **93 Capsule room:** a glass bedroom over a night city; rain runs down the glass.
- **94 Poolside:** a pool over a city at dusk, set as a 1980s album cover.
- **95 Japan fish:** koi in a palette card's colours, drawn in code.
- **96 Sanctuary:** a cottage whose chimney smoke becomes one huge cloud.
- **97 Ink harbour:** a harbour in blue ink, a ferry on a timetable, a harbour log.
- **98 Summer window:** an empty classroom, curtains in the breeze, the time in chalk.

**A shader that copies a picture waits for `img.decode()`.** WebKit (the
bedroom TV) can call a large picture loaded before it can be drawn. The copy
then comes out empty and the shader draws black. 90, 91, 92, 96 and 98 wait,
and 92 and 96 try the copy again once a second while it is empty. WebKit also
keeps a theme page in its cache: add `?v=<random>` when you test again.

## Gradients and shapes that light the room (51 to 63, 2026-10-15)

Chris turned down ten scenic picture themes the same morning: "i want more
either beautiful gradients or really cool almost Psychedelic animations that
work with the lights". He picked these thirteen from a page of moving
previews, each shown with its TV strip and lamps beside it. Group
"Gradients" (51 to 56) and group "Shapes" (57 to 63).

- **A new theme goes at the end of `themes.js`.** The phone and both TVs list
  themes newest first by their place in that file, not by number. These
  took the free numbers 51 to 63, and sorted by number they sat under
  twenty-eight older themes, where he did not find them.
- **Made by one tool.** `tools/glow_themes.py` writes all thirteen pages
  from `tools/glow_themes.json` (the shaders he saw, word for word). Change
  a theme there and run it again. Never edit a page by hand.
- **The room wears the theme.** Each row in `themes.js` has `lights`: five
  colours, top of the room first. While the theme is on the bedroom TV, the
  room plays them as a slow light show (`homectl/themelights.py`).
- **A theme does not take the lights** when he started a show himself, when
  every light in the room is off, or within 15 minutes of him setting a
  light by hand (`themelights.may_take`).
- **The living room shows the themes, and its lights do not follow yet.**
  The living room PC does not tell the Mini which theme is up.
- **What he turned down:** noise "psychedelic" patterns (Liquid,
  Kaleidoscope, Wormhole, Oil slick), neon line rave shapes other than
  Laser fan, clay blobs, coils, and contours that were "too circular".

## The clock inside the picture (70 and 76, 2026-10-24)

Chris sent Pinterest pins of gradient art and asked for "really cool text in
the background that's gonna serve as the time and the weather". The Gradient
Lab (`../gradient-lab.html`, published at
claude.ai/artifact/Ktwi5uhk8H6874enpyGnot) showed eight looks, and he picked
two: "2 and 5". **70 Dot flow** builds the clock from the same square dots
as the picture, in red. **76 Bokeh** puts the clock behind soft dots that
blur it like a lens as they drift over it.

- **The clock stays the frame's size and place:** 128 px, top left. Chris,
  on the lab's first version: "never make the time that big, rmr this is
  gonna be on a tv and there are other things we are displaying which
  include the news". That rule ended on 2026-10-27 (see "The rule for every
  new theme" below); these two keep it until he asks.
- **`lettering.js` does the work.** It paints the clock and the date into a
  picture that the shader reads (`T(uv)`: the clock sharp, the clock
  blurred, the date, and a quiet patch around every word). The story, the
  weather and the song stay words on the page at the foot, so the TV can
  read them and the frame fades them for the home screen. The clock fades
  out of the shader at the same time.
- **The words are as sharp as the picture.** They are painted at the
  picture's own pixels, up to 3840 wide ("make the graphics as 4K as
  possible").
- **The blur is plain code.** WebKit (the bedroom TV) ignored a canvas blur,
  and stretched a small copy back with no smoothing. So the blurred clock came
  out sharp and to one side: a ghost of the minutes in Bokeh. Check a change
  in WebKit too (`tools/theme_strip_check.mjs --webkit` draws there).
- **A new look is a recipe:** five colours (mixed in OKLab), a `scene()`,
  and a face for the clock. The lab has six more he has not picked.

## The rule for every new theme (2026-10-27)

Chris: "I want the time to be the main thing and then nice text font, the
one used in the under the sky theme ... I don't want any boxes. I want it to
be all flat against the screen and make all themes like that from now on."

- **The time is the biggest thing on the screen.**
- **Every word is in Geist** (`"Geist"`, in `frame.css`): the date, the
  whole headline, the weather now with the coming days, the song, "For you".
- **No boxes:** no card, panel, blur or background behind a word.
- **"For you" is the theme's:** say `data-for-you="own"` on the frame.js
  tag, and draw `Frame.data.forYou` (up to three `{kind, title, body}`,
  `changed.has('forYou')` in `onData`). The TV then shows no panel.
- **Each thing once,** as before.
- **Old themes stay as they are** until Chris asks for one to be redone.

## Clay clock (99, 2026-10-27)

The first theme made to that rule. The time is three groups of big soft clay
digits in Puff flower's colours (hours, minutes, and seconds at seven tenths
of the height), and when a digit changes it melts into the next one. Chris
shaped it over one evening:

- **"big, soft, puffy 3D shapes made of the same clay as the knots"** and
  **"when a digit changes, it morphs into the next one ... It must not just
  swap or cut."** Each digit is one fat tube along one stroke, the way a pen
  writes it (`tools/clay_clock.js`, written into the page). Every stroke
  has the same 180 points, so a change moves each point of the old digit
  to the same point of the new one. The change starts where the pen starts
  and runs along the stroke; on the way the tube swells, the digit turns on
  its upright, comes toward you, and goes a touch past its place before it
  settles. A digit that comes or goes (9 to 10) shrinks to nothing.
- **"push the numbers closer together almost like cursive"**, with the iPad
  mini's wallpaper of fat looping tubes: the digits lean right, overlap, and
  each lies a little in front of the one before. The 0 loops past its
  start, the 3 and 5 curl back, and the digits that end at the foot flick a
  tail toward the next one. He tried them taller and said "don't make it as
  tall".
- **"imagine the knots were actually the numbers"**: each stroke comes toward
  you as it goes, so where it crosses itself one part passes over the
  other; the end of each stroke is cut open and hollow, like a knot's; the
  colours run along the tube in long bands and slide on.
- **"like we are above the clock a little bit, and we are looking down at
  it"**: the camera stands straight in front, a little above (`PITCH`), with
  a wide lens, and each digit casts a soft shadow on the floor. A far
  camera only squashed the digits; the floor is what reads as "above".
  `?pitch=` and `?yaw=` try other views. A view from off to one side was
  not it.
- **"make sure all the numbers are the same height"**: each digit is measured
  as the camera sees it and fitted to one top and one foot, and nothing
  bobs or rocks.
- **"make the background darker ... a beautiful dark something"**: near
  black navy with indigo, wine and deep teal glows drifting over it, light
  words, and a soft pale edge on the clay so its dark bands still stand out.
- **The 6 and the 8 needed care.** A 6 with its loop in front read as a 0:
  its stem lies on top now. An 8 drawn as one crossing figure eight read as
  an S: it is two round loops, its depth rises and falls back so the top
  meets, and its colour runs out and back on each loop so no line shows.
- **The words** are the theme's own (`CLAY_WORDS` in `tools/glow_themes.py`):
  the date top left, "For you" top right, the whole story bottom left, the
  weather with four days and the song bottom right. Geist, flat, once each.
- **Pictures and clips:** `?time=10:49:58` starts the clock at that time.
  With `?still=0.05&keep`, `clayClock.clay.draw(t, clayClock.now(t))` draws
  any moment, so a clip can be made frame by frame.

## The Bloom look: Puff flower and its variations (99, 2026-10-27)

Chris, 2026-10-27, of Soft knots: "make this the same color and exact style
of the rose ... i like this style and want to make variations of the flower
like this knot". So the flower's look is one piece of code that any shape
can wear. Soft knots and Clay clock wear it now. Puff flower wore it first,
but since 2026-10-29 it is the reel recreated ("no recreate it, i want to do
this for other type of abstract animations"): 12 oval petals that flip
about their middles, a flat core and a stem, fitted frame by frame to
Chris's recording (`tools/recreate/`), and coloured by which way each point
of the surface faces, through a loop of colours. The page stretches the
reel's 10.3 seconds to a 15 second loop (Chris, 2026-11-03): the flower
spins as it opens, then lies open while every petal flips over once more
and a wave of flips runs from its left side to its right. Its colours are
drawn about 7% darker than the fit ("a little too shiny").
`tools/recreate/export.py` writes `tools/puff_flower.glsl` and
`tools/puff_flower.js`; never edit those two by hand.

- **The colours:** `tools/bloom_look.glsl`. Ten colours in a loop (blue,
  periwinkle, cream, green, pink, pink red, red, wine, near black, navy),
  measured from the reel he liked. A shape says where each point is in the
  loop, and the loop slides on (`BLOOM_SPEED`, a tenth of the loop a
  second). The flower counts up the stem and out from the head's middle.
  The knots count along the tube, so a colour pours out of the open end.
- **The light:** `bloomTone(x, n, rd, ao)` colours one point. x is its place
  in the loop, n which way it faces, rd the ray from the eye, ao how open
  it is (1 out in the open, 0 deep in a crease). A soft lamp from the upper
  right, darker creases, and a little lavender on tops that face up. A
  shape found by marching rays calls `bloomShade`, which works ao out
  itself. A mesh (triangles) bakes ao once, as `tools/knots.js` does.
- **The ground and the page:** the flat pale lavender grey (`BLOOM_BG`),
  grain at .29, dark words in Fredoka, and the time as round dots at the
  bottom right. In `tools/glow_themes.py` that is `BLOOM_HEAD`,
  `BLOOM_STYLE` and `DOT_CLOCK`.
- **The night side:** Soft knots turns it over ("like a night mode type of
  thing"): a deep ink blue ground just under the flower's darkest band,
  light words, and pale dots (`NIGHT_INKS` sets `window.DOT_INKS`).
- **A shape can move as well as colour.** Soft knots bulges and twists in
  its vertex shader (`MORPH` in `tools/knots.js`). Each point carries the
  sine and cosine of its own place, and the frame sends the time's, so the
  shader does no sine of its own: that kept the bedroom's engine at 85
  frames in 3 s instead of 31.

To make a new variation:

1. Model the shape. A mesh is light work for the living room PC; a shape
   found by marching rays (like the flower) costs it far more.
2. Give every point its place in the loop, so a colour travels along the
   shape, and slide it with `- t*BLOOM_SPEED`.
3. Colour each point with `bloomTone` (or `bloomShade`), then
   `bloomScreen`, then add `grain()*.29`.
4. Give the theme the page: `BLOOM_HEAD` in `HEAD`, `BLOOM_STYLE` in
   `STYLE`, `DOT_CLOCK` in `SCRIPT`, ink "dark" and Fredoka 500 in its row.
5. Put the new row at the end of `themes.js` by hand, and look at the shots.

## Soft knots in the reel's colours (99, 2026-10-30)

Chris, 2026-10-30, once Puff flower was the reel recreated: "I want the same
exact type of animation. You gotta transform that one to this one." So the
knots left the Bloom look above and took the flower's new colour rule. The
shapes, the places, the bulge and twist, the hour's clock, the night ground
and the lamps did not change.

- **The rule:** each point is a place on the flower's loop of ten colours.
  The place is a colour place that slides, plus a span times how far the
  surface is turned from the camera, plus a little along the tube. So the
  middle of a tube is one colour and the bands step out to its edges, as on
  the flower's stem and petals. No lamp, no shine, no crease shadow. Only
  the inside of the hollow end is darker.
- **The numbers:** `REEL` in `tools/knots.js`, copied from the flower's
  fitted `D` (`tools/puff_flower.js`): the ten colours, where each starts,
  the ease, the falloff power, the petals' span, and in each fitted row the
  petals' average colour place and the span's swell.
- **The motion:** the colour place slides as the reel's petals do, in surges
  and pauses, 5 loops every 10.34 s (the flower's .8 pace, made 3600 / 348
  so it divides the hour). The surge reaches the open end 1.2 s after the
  rounded end (`WAVE`), so it runs along the tube the way the flower's
  petals take their turn. The three knots play the round a third apart, so
  they never wear the same colours at once.
- **The melt:** where a tube passes over itself, the front part melts into
  the part behind over 24 pixels on a picture 1842 tall (`SOFT`), as on the
  flower; against the ground the edge stays sharp. Each frame draws the
  knots three times: the nearest surface's distance, then the surface just
  behind it, then the screen. A pixel's distance in from a tube's edge
  comes from how far the surface is turned from the camera, so no search
  is needed. In headless Chrome on the Mac, drawn back to back, the knots
  alone made about 700 frames a second before and 470 after at 1920x1080
  (350 and 245 at 4K); the page still shows its 60. Not yet measured on the
  living room PC.
- **What does not match:** the flower's dark colours (wine, near black,
  navy) sit on a pale ground there; on the knots' night ground they sink
  into it, so while a dark band passes, part of a knot fades out.

## Soft knots that open, shut and turn (99, 2026-10-30)

Chris, on the clip of the colour change: "The shape of the knots needs to
move." The colour moved, but the old spin and bulges read as still.

- **Opens and shuts like the flower.** The knot's centre line stands up to
  30% farther from its middle (`LOOSE`), so its loops grow, then pull back
  in tight. The tube keeps its thickness. It follows the flower's own petal
  turns (`REEL.flip`, fitted from the reel): open where the petals lie
  flat, tight where they shut into a bud. That is four times a round, in the
  reel's surges and pauses. The change runs along the tube with the colour,
  1.2 s from the rounded end to the open one, so the whole knot's size
  swings between 1.01 and 1.29 of its tight size. (Changed the same day:
  twice a round now, see the next section.)
- **Turns right round.** Each knot turns once every 40 s, so it shows all
  its sides, and tips .35 radians toward you and away every 30 s. The three
  are a third of a turn apart. Both divide the hour. (Now 120 s and 60 s,
  see the next section.)
- **Not tied to the colour's surges.** On the reel the petals' turns and
  the colour's surges barely line up (0.03), so the shape keeps moving while
  the colour pauses. The other way, the knot opening with each colour
  surge, is in the clip `out/soft-knots-alt.mp4` in the work folder: it
  moves in bursts, then everything stops at once.
- **Never meets itself or the others.** A strand opened in the wave comes
  no nearer another than 1.41 tube units (they touch at 1.32). Each ring's
  bulge is now capped by its own nearest strand over the whole round, as
  well as the smoothed one. Turning right round, the knots had to get
  smaller to keep apart: `FIT` .72, was .8. Over every quarter second of the
  hour the three stay at least .06 apart (3% of the screen's height), and
  the middle one reaches .79 of the half height.
- **Speed.** Headless Chrome on the Mac still shows 60 at 4K. Drawn back to
  back the knots alone made 234 a second at 4K after, 220 before (smaller
  knots cover fewer pixels), and 504 and 493 at 1920x1080.
- **Checks:** `test_no_strand_ever_meets_another` runs `Knots.spine()` in
  node: 120 moments of a round for each knot, every second of the hour for
  the three.

## Soft knots in the reel's rhythm (99, 2026-10-30)

Chris, on the clip of the knots opening and shutting: "slow down the knots,
Study the cadence of the original reel, mirror that, we want an ethereal
rythmn". So the knots were measured against the reel, second by second.

- **How it was measured.** Optical flow (how far each pixel moves from one
  frame to the next) over the thing alone, in its own size a second. Compare
  only at the same pixel size: the reel's head is about 805 px across, a
  knot about 520 px, and the same motion reads very differently at other
  sizes. A surge is a run above 30% of the top speed; a rest is the dip
  between two.
- **What the reel does.** It moves in breaths. At the flower's .8 pace a
  surge comes every 3.1 s, eases in over about 1.1 s and out over 1.1 s,
  then the picture rests at a fifth of its top speed. The petals stop almost
  dead in the bud (a turn of 2.1 past flat) four times a round, and hold
  near the end of the round. The flower on the TV: a surge every 3.2 s.
- **What the knots did.** At their fastest they moved 35% faster than the
  flower on the TV, with twice the reel's jolts (sudden changes of speed)
  and an uneven beat. They opened and shut once a petal surge, so twice as
  often as the flower moves; the old ease snapped them open in about a
  quarter second; and turning right round every 40 s kept them moving
  between surges. About half their motion was the colour.
- **What changed.** `open()`: a knot opens over one surge and shuts over
  the next, with an even ease, and rests where the petals rest. `TURN` 120
  s and `TILT` 60 s. `POUR` .6: the colour falls 3 loops a round, not 5, in
  the same surges and rests. `PACE` .7: the knots play the reel at .7 of
  its pace (the flower plays at .8), 11.80 s a round (3600 / 305), so a
  knot moves about as often as the flower.
- **Result.** Over 30 s, each knot now moves every 2.9 to 3.4 s (3.2 s on
  average, the same as the flower on the TV), eases in and out over about
  1.8 s (the flower 1.1 s), and rests at a sixth to a fifth of its top
  speed. Its top speed is .15 to .20 of its size a second: about half of
  before (.32 to .41) and a third under the flower on the TV (.27). Sudden
  changes of speed went down by about a quarter. In the work folder:
  `out/soft-knots-before-now.mp4` (12 s, before on the left) and
  `out/knots-speed.png`.

## His pictures, moving on their own pixels (99, 2026-10-26)

Chris sent two pictures: a couple on a green hill under a sky whose tree is
pixel-sorted into streaks, and a night sky seen through a ceiling of glass
panes full of pink clouds. "design a few themes tonight that follow these
photos, sync them to the lights". A first try drew them again as shaders,
and he stopped it: "it needs to have the same exact amount of detail and
intricacy as the photo i gave you". So **99 Smear** and **99 Sky panes** are
his pictures, painted wide to 4K by the image model with everything kept
(the couple too: the usual widen prompt says "No people", so these had their
own), and the motion moves the picture's own pixels.

- **`Picture({motion: 'motion'})`** names a `<script type="x-shader/x-fragment"
  id="motion">` in the page. Its `scene()` reads the picture as `u_pic` and
  writes where each screen pixel takes its colour from. `picture.js` draws it
  over the still picture on the hour's clock (`Date.now() % 3600000`), the
  clock the lamp bulbs keep, so the still shows until the first frame and
  stays without WebGL. `?at=SEC` starts it at a second of the hour.
- **Smear:** each row of the sky is pulled to the right and let go, in a
  two-minute wave down the sky, so the streaks stretch toward the right
  lamp and fall back. The hill, the couple and the town are never pulled.
- **Sky panes:** "make the sky panes move". You drift slowly under the
  ceiling: the ceiling and the ground are each moved as a flat plane in
  true perspective, so near panes sweep overhead and far ones hardly move.
  The view is 7% closer than the picture, so its sides never run out. A
  rose, then a gold, light crosses the panes once a minute.
- **The lamps wear the moving picture.** `data-bulbs` says where each of the
  six bulbs looks. `node tools/picture_lamps.mjs` runs the same shader in a
  hidden Chrome and records the colour there every half second of a round
  (`data/picture_lamps.json`); `homectl/themebeats.py` turns each track into
  a round a bulb can hold. Run the tool again after changing the shader,
  the bulbs or the picture: a test compares a fingerprint of all three.
- **Both themes are 99.** It was the last free two-digit number, and every
  room's code reads a theme id as two digits. The ids differ, so nothing
  breaks, but the next theme needs three-digit ids first: `server.py`,
  `homectl/wallpapers.py`, `homectl/themelights.py`, `tvos/standby.js`,
  `tvos/os.js`, `tools/board.py`, and on the living room PC `server.mjs`,
  `ambient.mjs`, `public/app.js` and the lights bridge.

## Themes from a picture (73 onward)

From 2026-10-05 a theme can be made from one picture Chris likes (he finds
them on Pinterest). The picture fills the screen and is the theme: real
rain and snow fall outside its windows, the sea glints and dust drifts in
the sun. No colour is laid over it by the hour or the weather, so it is as
bright at night as at noon (until 2026-10-06 a deep blue at night left a
quarter of the brightness, and Chris asked for no tint at all). The clock, the song and the story sit on glass
cards at the foot. Under the home screen the picture stays alone, with a
soft shade at the head and the foot so the home screen's text reads.

- **`picture.js` and `picture.css`** are the part every picture theme
  shares. A theme page is the picture's name and a few measured places
  (`73-seaside-kitchen.html` is the one to copy). Read the top of
  `picture.js` for what `Picture({...})` takes.
- **`pictures/`** holds each theme's files: `NAME.jpg` (3840x2160, the
  backdrop), `NAME-soft.jpg` (small and blurred, the glass of the cards),
  `NAME-outside.png` (which pixels are sky and sea, so rain falls behind a
  plant and not over it), `NAME-source.*` (the picture as it came, never
  served), and later `NAME.mp4` (a loop of the picture moving).
- **`tools/picture_theme.py`** makes them. `widen` sends a tall or small
  picture to Google's image model, which paints the same scene out to 16:9
  (about 25 cents on `GEMINI_API_KEY`). `clean` costs the same. `mask`,
  `video` and `thumb` are free.
- **A picture that is a poster** (wide, with words printed on it) takes
  another way: `clean` has the image model paint it sharp without the words,
  and the theme page sets the room's own words where the poster's were, in
  the poster's type. `Picture({cards: false})` leaves out the glass cards;
  `75-under-the-sky.html` is the one to copy.
- **The video is Chris's step.** He makes the clip in his own Gemini account
  from `NAME.jpg` (camera held still, the last frame like the first), and
  `tools/picture_theme.py video CLIP THEME` makes it ready for a TV. Then
  `Picture({video: ...})` plays it over the still picture, round and round.
  74 and 75 have their clips; 73 does not yet. `fade` in the theme page
  says how slowly one round fades into the next.
- **Each picture gets its own layout.** The time, the date, the weather, the
  story and the song are five parts. A layout says where each one stands
  (nine places, or off), which of five looks they wear (glass cards, or the
  words straight on the picture as poster, serif, fine or block type), and
  which of five ways they arrive and change (rise, fade, wipe, zoom, type).
  `layout: 'auto'` in the theme page has `picture.js` choose: the words go
  where the picture is calm, clear of its subject, and a picture too busy
  for bare words gets glass. Each part takes dark or pale ink from what
  lies behind it. `tools/picture_theme.py read THEME` writes the map that
  choice reads. To try one: `74-cloud-door.html?layout=serif,rise,tl,tl,tl,br,bl`
  or `?layout=auto:2` (the second other choice).
- **The phone moves the words.** Settings, Screensaver, Themes: with a
  picture theme picked, a small TV shows nine places. Pick a part (Time,
  Date, Weather, News, Song), then its place, or Hide; pick a look and a
  motion; Shuffle asks for the next layout chosen for the picture, Reset
  gives the theme its own back. The Mini keeps one line of text per theme
  (`var/theme_layouts.json`, `POST /wallpapers/layout`), the same for both
  rooms. The bedroom's page reads it in its screensaver data, the living
  room's through the P3's helper on the Mini, and `tvos/standby.js` hands
  it to the theme. Four files check that text against one pattern
  (`homectl/wallpapers.py` LAYOUT); a test keeps them the same.
- **A Pinterest board makes themes by itself.** `tools/board.py run BOARD`
  reads a public board's feed and, for each new pin, does every step above
  with no hand in it: a model names the picture and says what should move,
  the image model makes the backdrop, fal.ai makes a clip that starts and
  ends on the same frame (so the loop has no jump), and the theme page, its
  line in `themes.js` and its tile are written. About 1 dollar and 5 cents a
  pin; `FAL_KEY` in `.env`, or the theme is a still picture. Read the top of
  the file.
- **To watch the words move in the bedroom TV's browser engine:**
  `tools/panel_probe/picture-layout.json` on
  `tests/fixtures/pages/picture-theme.html` (the build line is at the top of
  `tools/panel_probe/main.swift`; serve the repo with `python3 -m http.server`).
  For each part it prints how many values the move passed through and its
  largest step. A move that jumps shows few values and one large step.
- **The living room's P3 needs the copy too:** `picture.js`, `picture.css`,
  the theme page and `pictures/` (without `-source`) in `public/themes/`.

## How a theme file is made

Every theme loads the same frame, so the clock and the cards are real parts
with sample data, not pictures:

```html
<!doctype html><html><head><meta charset="utf-8"><title>Liquid chrome</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="frame.css">
<style>/* :root variables, the scene, any .fr- restyling */</style>
</head><body>
<script src="frame.js" data-id="07-liquid-chrome" data-name="Liquid chrome"></script>
<script>/* draw into Frame.scene, move it with Frame.loop */</script>
</body></html>
```

- **`frame.js`** builds the stage, the clock, the cards and the loop. Read its top comment for the API. `Frame.onData(fn)` tells a theme when the headline, weather, music or lights change; `Frame.sky(w)` turns a weather reading into `clear`, `cloud`, `rain`, `snow`, `fog` or `storm`.
- Opened alone, a theme turns the sample stories over every 15 s. `?sky=rain` puts that weather in the sample; `?quiet` stops the turning.
- **`frame.css`** holds the default look and lists the variables a theme may set.
- **`shot.sh NN-name.html [seconds]`** writes `shots/NN-name.png` and prints any page error.
- **`thumbs/NN-name.jpg`** is the theme's card: the 640x360 picture the phone shows on Home's Themes row and on the Settings tiles. It shows the theme as the TV's screensaver does, with its own clock and words from the sample data, at 2 PM. A new theme needs one, or its tile is blank:
  `node tools/theme_posters.mjs --cards NN-name`. Make it again after any change to how the theme looks (Chris, 2026-11-03: the cards must "line up to what the theme is").
  A Smiski clip's still is 320x180, made from the clip:
  `ffmpeg -ss 3 -i tvos/video/NAME.mp4 -frames:v 1 -vf scale=320:180 -q:v 5 tvos/video/NAME.jpg`.

## Rules that keep the TV fast

The TVs are a Mac Mini (Safari's engine) and a small Windows PC (Chrome on Intel UHD 770 graphics, much slower than a Mac). Both screens are 3840x2160, so one unit of the 1920x1080 stage is 2 screen pixels.

- **Move only the scene.** The clock and the cards never animate every frame: a moving blur behind glass cards made the TV lag before.
- **Draw at the TV's own pixels.** A canvas drawn at 960 and stretched four times looked pixelated (Chris, 2026-10-15: "It's too pixelated on the TV screen"). `Frame.gl` sizes a shader to the screen by itself, and gives a slow TV a smaller picture within a second or two. A 2D canvas asks `Frame.pixels(W, H)` how many screen pixels one of its units is, sizes the canvas by it and scales its drawing (the top of `frame.js` has the three lines). A three.js theme passes it to `setPixelRatio`. Small pictures drawn once and stamped many times (dots, stars, tiles) are drawn at that size too, or they come out blurry.
- **Leave soft layers at their size.** A glow, a blur, haze, or grain built pixel by pixel in JS shows nothing more at 4K and costs the living room PC four to sixteen times the work.
- **Check it:** `node tools/theme_sharpness.mjs [ID]` prints each canvas's pixels against the screen's, and the frame times; `--webkit` for the bedroom's engine; `--crops DIR --at X,Y ID` puts the committed theme beside the new one. `tools/p3_theme_bench.mjs` times a theme on the living room PC's own graphics (its top comment says how).
- **Use `Frame.loop`**, never your own `requestAnimationFrame`, so a hidden page stops drawing.
- **Load nothing from the internet** except Google Fonts and the libraries on cdnjs. No pictures from other sites. The one exception is Live LA (88), whose whole point is two live public pictures.
- **Keep bright pixels moving.** A still white shape for hours marks the panel.

## Soft knots, dimmed for the night ground (99, 2026-10-30)

Chris: "they look too bright, the knots, like they have too much light on
them". The shader has no light at all, so this was measured, not guessed.

- **What the numbers showed.** The knots wear the reel's exact colours, at
  about its lightness (middle 49 to 55 of 100 against the reel's 54). The
  difference is the ground. The reel's flower is darker than its pale ground
  (ground 85); the knots are about ten times lighter than their night ground
  (ground 5). On a dark ground the pale colours (cream, pale blue, pink)
  read as light shining on the knot.
- **What changed.** `DIM` 3.5: each colour keeps 1 / (1 + 3.5 times its
  light) of its light. Pale colours keep about 40%, strong ones about 60%,
  dark ones 85%, so the navy and maroon still show. An even cut to 55% was
  tried and dropped: it darkened the darks as much and looked muddy.
- **Result.** Over three moments, the lightest tenth of a knot falls from 70
  to 48, the middle from 55 to 42, the darkest tenth from 22 to 20.

## Soft knots painted like the reel, not lit (99, 2026-10-30)

Chris, with a frame of the reel: "i feel like they look too 3d the original
flower is beautiful because it has like a 2d element while maintiang 3d
shape with a nice gradient and slight grain against the flower ... it is
not shiny or reflective of light in appearance".

- **What the flower fit says.** The fit to his recording gives each kind of
  shape its own colour rule. A petal's colour moves .226 of the loop from
  its middle to its edge (and that swells and shrinks). The stem, the
  reel's only tube, moves .035 across its width (`kf[3]`) and changes
  mostly along its length (.105 over the stem). The knots are tubes but
  wore the petal rule, six times the stem's change across.
- **What the pictures showed.** Measured straight across tubes (centre
  line to edge, in fifths of the radius), the colour moved 3, 5, 11, 18, 34
  on the knots and 1, 3, 5, 11, 21 on the reel's stem: nearly twice as
  much, bunched at the edges, with a thin bright line at the rim. That is
  how a round, shiny tube looks. The earlier dim made it worse. Dimmed
  plainly, the pale colours turned grey: 28% of a knot was grey against
  13% of the reel, and a grey middle with coloured edges reads as shine.
- **Grain.** The reel's flower carries a fine speckle and its ground none.
  The knots page was the other way round: grain on the ground, none on
  the knots.
- **What changed.** `REEL.across` .0352, the stem's span, for every point
  (the petals' span and its swell, `wide`, are gone from knots.js).
  `dim()` lowers only the lightness, in OKLab, so the colours stay clean.
  `GRAIN`: the knots wear the ground's grain, one speck a pixel at 1080.
- **Result.** Across a tube the colour now moves 2, 2, 3, 6, 14: a little
  flatter than the reel's stem, with no rim line. Grey parts 13%, as the
  reel. Lightness is unchanged from the dim (middle 42, lightest tenth 48).
- **Tried and dropped.** Keeping the petal rule with clean colour and grain
  still had the rim bands. An in-between span (.1) had them too.
- **Then "a tad more definition".** Chris: "add a tad more definition to
  it, just a little more 3d definiton, then a slight gradient". `ACROSS`
  (its own constant now, out of `REEL`) went from .035 to .075. Measured
  across tubes, .035 was a little flatter than the reel's stem in his
  recording; .075 matches it (2.8, 5.6, 10.7 from 20% to 80% of the way
  out, against the stem's 2.6, 5.3, 10.6). Each tube now falls softly in
  colour toward its edges. .1 brings the bright rim line back.

## Clay clock painted like the knots (99, 2026-10-30)

Chris, after the knots: "better, try it on the clock now". The clock wore
the older lit look (`bloomTone`: a lamp from the upper right, darker
creases where a tube passes near itself, lavender on tops that face up,
and a pale edge), in the older colour loop.

- **What changed.** The digits take the knots' rule: the reel's ten fitted
  colours (`LOOK`, the same numbers as `REEL` in tools/knots.js), run along
  each stroke as before (`RUN`), plus `ACROSS` .075 across the tube, then
  `DIM` 3.5 on the light only (OKLab), and the page's grain as before. The
  lamp, the creases (`creases()` is gone), the lavender and the pale edge
  are gone. The hollow end still goes dark inside (`a_ao` now holds only
  that). The floor shadows stay: they are on the floor, part of the view
  from above.
- **What it costs.** With no crease shading, a digit that crosses itself in
  one colour reads less clearly, most where dark colours meet (wine, near
  black, navy on the dark ground).
- **Tests.** test_clay_clock checks the knots' numbers are the clock's
  numbers and that no lamp, crease or lavender comes back.
- **Then a flat ground.** Chris: "make the background more of a flat color,
  like grey almost black". The ground shader (`Clay clock` in
  tools/glow_themes.json) is one flat #141414: no drifting glows, no grain
  (the reel's ground is clean; the grain is on the digits). The fade the
  frame lays under the words is off for this theme (`.fr-shade`), so the
  ground is the same grey edge to edge. The phone posters are now plain
  grey, since the digits hide under the home screen (the poster tool says
  "looks blank"; that is expected).
- **Then the time on the left.** Chris: "Put the time on the left side and
  put stuff on the right side". The clay time starts at the left margin
  (`LEFT` 96) at 264 tall (seconds 185, the same seven tenths), and every
  word is in one column at `COL_X` 1200, 624 wide, on one left edge: the
  date and For you at the top, the story and the weather at the foot
  (`.cc-col`, `.cc-foot`). Measured over 11:00:00 (the widest) the time ends
  76px short of the column. With one hour digit the time moves .86 of a
  digit left, not a whole one: a 1 is narrow, and 2 to 9 then land 64 to
  111px in, around the two-digit 1 at 88. The headline went to 32px and
  the weather days to 20px so the days fit the column.
- **Then the forecast round the time, and more news** (2026-10-31). Chris:
  "round the time with more stuff, you know, like news and a bigger
  expanded forecast". Above the time: the temperature now (72px, the
  biggest word, still a third of the digits) and the next twelve hours.
  Below it: today and the six days after, each with its low to high as a
  bar on the week's own scale, in the reel's blue to pink. At the right:
  the date, For you, four stories in full, the song at the foot. A story
  that does not fit (a long For you) stays out whole; it is never cut
  short. The time moved down to y 555, so it sits between the hours and
  the week: measured 152px clear above and 149px below, and 74px short of
  the column at its widest.
- **The data for it.** The TV only passed four days and one story. Now the
  server (`_tvos_weather`) and the living room bridge (`ambient`) pass seven
  days and the next twelve hours, `tvos/standby.js` sends a theme six days,
  the hours and the story on show with the three after it (`headlines`),
  and `frame.js` has `Frame.hours()`, `Frame.days()` up to six, a moon for
  a clear night hour, and the `headlines` part. On a TV that has not got
  the new `standby.js` yet the clock shows its one story and four days,
  and no sample story ever reaches a TV.
- **Then less weather** (2026-10-31). Chris: "too much weather". The
  twelve hours went; the weather now stays above the time and the week
  below it. The time moved up to y 475, halfway between them: measured
  227px clear above and 224px below. The TVs still send the hours
  (`Frame.hours()`), so they can come back without a TV change.
- **Then shorter** (2026-10-31). Chris: "condense the weather more so it
  is not as long". Five days, not seven: the Today column went (its high
  and low are in the line above), and each day is a 104px column, 32px
  apart, in smaller type. The row is 648px long, not 1028, and 158px tall,
  not 184. The time moved to y 487 to stay halfway: 237px clear above,
  239px below.

## Soft shapes: five abstract shapes in Puff flower's look (99, 2026-11-05)

Chris, 2026-11-05: "design a few really beautiful shapes that match the
shape we have for the current flower? the rotating moving one ... more
abstract shapes", with "a very minimalistic dashboard type of view" in
the type of Under the sky, "a constant font that looks really artistic".

- **The five.** Each is a 15 second round that comes back to the same
  place on the hour.
  - **Soft stack:** eight soft square slabs that twist up and back down.
  - **Petal orb:** 36 petals on a ball that breathe open from the top.
  - **Soft rings:** three rings, one inside the next, that keep turning
    over and never lie flat together.
  - **Pinwheel:** sixteen long petals round a soft hub, big at the
    bottom right.
  - **Soft wreath:** sixteen petals in a ring, each rolls over in turn.
- **The colour is the reel's.** The rule is Puff flower's fitted one:
  where each colour starts on the loop, the fade from one to the next in
  linear light, and the way a band crowds to an edge. The ten colours
  are measured on the reel itself (Chris's recording), with no dimming.
  Each was set so the pixels nearest it on the five match the reel's in
  lightness and colour strength within about 0.01 (two rounds of
  measuring). Each shape spreads its parts over about half the loop and
  each part runs a quarter of it, so a shape shows about 7 of the ten
  colours at once, as the reel does. The colour flows back through all
  ten 7 times a round. All five stand on the flower's pale blue grey
  ground (206, 215, 234) in its ink (#1b1a24).
- **Shapes in the background.** Behind each shape, five to seven smaller
  ones of the same kind (slabs, petals, rings) float clear of the words.
  Each turns once a minute, bobs a little, and fades 30 to 60% into the
  ground the deeper it stands (`SHAPE_BACK` in `tools/glow_themes.py`,
  `withBack` in `tools/soft_shapes.js`). They are plumper than the main
  parts: a thin part seen edge on reads as a sliver.
- **Why, 2026-11-05.** Chris on the first five: "the style doesnt match
  for any of these, look at the most recent flower, these look like too
  saturated". They had cream and green squeezed into 4% of the loop, an
  OKLab fade (which keeps a fade strong), and grounds of their own. Moved
  to the flower's own loop and ground, they measured as the flower does.
  Then: "I want more shapes in the background and it still looks super
  saturated. Look at the original reel." Measured, the reel has more
  colour than the flower theme (median OKLab chroma 0.138 against
  0.099). What the reel does not have is the theme's dark, muddy fades:
  the fit turned the reel's near white cream into khaki, and the page
  dims it all by 0.85. The reel also shows about 7 colours at once, where
  the five showed 4 in big even fields. Both are fixed by numbers.
- **The words.** Geist in one ink, small lines in the same ink at three
  quarters. The time is 188px, the weather sentence 64px, the date's day
  44px, the story 32px, the rest 26px. No box, card or blur. For you is
  the theme's own (`data-for-you="own"`). Three layouts: a two column
  block beside the shape (stack, orb, pinwheel), the words in two corners
  (rings), a band of words under the shape (wreath).
- **How they were judged.** Chris asked for the shapes to be validated
  by other people. Three rounds of independent judges (a motion
  designer, a typographer, a viewer) scored clips. Their fixes: green
  and khaki took over whole frames (that fix made the five too
  saturated, and Chris's eye overruled it); the pearls looked like "Christmas
  lights" and became the wreath; the rings looked "like a dartboard";
  the words needed one scale and a grid. Pinwheel was every judge's
  favourite.
- **The files.** `tools/soft_shapes.js` is the engine and the five
  scenes, written into each page. `tools/glow_themes.py` writes the five
  pages (the `SHAPES` block); never edit the pages by hand.
  `tests/test_soft_shapes.py` holds the rules above.

## Future: twenty modern themes (99, 2026-11-18)

Chris: "Make 20 new themes tonight ... futuristic, modernistic, look at
online for research. Don't do any of those basic 3D ... I want really cool
stuff." Group "Future", at the end of `themes.js`, with the strongest last
so they show first.

- **The twenty:** Chrome silk, Holo foil, Caustics, Cell glass, Corona,
  Dither sun, Glyph sea, Halftone moon, Pixel sort, Moire, Lidar, Waterfall,
  Thermal, Chladni, Flip grid, Silk lines, Fibre, Gyroid, Monolith, Frost.
  Each is one shader (Glyph sea and Frost also hand it a picture drawn once).
- **Where the ideas came from:** the 2026 trend lists (chrome and liquid
  metal, holographic finishes, liquid glass, dithering and ASCII, halftone,
  scientific and data imagery, kinetic Swiss graphics) and his own past
  picks (soft, a few colours at once, slow).
- **One word layer for all twenty:** `future.js`, Pinwheel's type in Geist
  under the rule for every new theme (the time is the biggest thing, no
  boxes, For you is the theme's own). Each page carries its own copy, so
  neither TV's server needs a new file name. Edit `future.js`, then run
  `.venv/bin/python tools/future_themes.py`.
- **Weakest, by our own look:** Thermal (close to the soft blobs he turned
  down) and Moire (dark, the orange can read brown). Delete either from the
  phone if he agrees.
- **Speed:** every one draws at 3840 wide at 60 fps on the laptop. None was
  timed on the living room PC. Gyroid (64 march steps) and Cell glass are the
  heaviest; Frame.gl gives a slow TV a smaller picture by itself.
- **Gyroid is a light theme** with dark words, so it is bright at night.
