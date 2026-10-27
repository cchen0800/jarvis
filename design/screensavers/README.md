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
can wear. Puff flower and Soft knots wear it now.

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
- **`thumbs/NN-name.jpg`** is the 320x180 tile the phone's Settings page shows for a theme. A new theme needs one, or its tile is blank:
  `sips -s format jpeg -s formatOptions 60 -z 180 320 shots/NN-name.jpg --out thumbs/NN-name.jpg`.
  A Smiski clip's still is made the same size from the clip:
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
