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

## Living themes (51 onward)

From 2026-10-05 the themes after 50 are alive: the scene itself carries the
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

The TVs are a Mac Mini (Safari's engine) and a small Windows PC (Edge), both at 1920x1080.

- **Move only the scene.** The clock and the cards never animate every frame: a moving blur behind glass cards made the TV lag before.
- **Draw a shader at half size** (960x540) and let the page scale it up, unless the theme needs sharp detail.
- **Use `Frame.loop`**, never your own `requestAnimationFrame`, so a hidden page stops drawing.
- **Load nothing from the internet** except Google Fonts and the libraries on cdnjs. No pictures from other sites.
- **Keep bright pixels moving.** A still white shape for hours marks the panel.
