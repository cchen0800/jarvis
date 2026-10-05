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
