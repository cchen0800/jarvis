# How to build a living theme

A living theme is a screensaver scene that carries the room's data inside the
picture. The news is not a card on top: something in the scene brings it in.
The weather is drawn on the scene. The room's lights are things in the scene.
Read `ALIVE.md` for the twenty designs and `51-night-skyline.html` for a
finished one. This file is the contract for building one.

## The file

One HTML file, `NN-name.html`, that loads `frame.css` and `frame.js` and
then its own script, exactly like the fifty themes before it (`README.md`).
The stage is 1920x1080. Put everything in `Frame.scene`. Do not add files:
no images, no extra scripts. Fonts come from `frame.css` (Anton, Nunito,
Instrument Serif, Bricolage Grotesque, Unbounded, Big Shoulders Display,
Geist) or Google Fonts. Libraries only from cdnjs, and only when a hand-drawn
canvas cannot do it.

## What the frame gives you

- `Frame.onData((data, changed) => ...)` runs once at once, and again each
  time the room's data changes. `changed` is a Set with some of `'headline'`,
  `'weather'`, `'music'`, `'lights'`, `'home'`. Build the scene's state from
  `data` here, and run the arrival animation when `changed.has('headline')`.
  The first call has every key in `changed`: show the first story without
  the arrival animation, then animate the ones after it.
- `data.headline` is `{source, ago, title, photo}` or null. `photo` is a URL
  the scene may show in an `<img>` or as a background. The title can be 120
  characters: wrap it, or scroll it, never clip it to nothing.
- `data.weather` is `{temp, low, sky, wind}` or null. `Frame.sky(data.weather)`
  gives `{kind, night, wind}`; `kind` is `clear`, `cloud`, `rain`, `snow`,
  `fog` or `storm`. Draw the kind. At least rain, snow, fog and clear must
  look different.
- `data.music` is `{track, artist, art, progress}` or null. `art` is a URL.
- `data.lights` is a list of `{name, on, color, value}`, at most three.
- `Frame.home` is true while the theme runs under the TV's home screen.
  The frame hides its clock and cards then (`html.fr-home`). The scene keeps
  going and the news keeps arriving. The home screen has a clock at the top
  left and a row of apps along the bottom 260 px, so keep the scene's text
  out of the top left corner, and expect the bottom to be covered.
- `Frame.loop((t, dt) => ...)` is the only animation loop. Set
  `Frame.fps = 30` unless the scene is very light.
- `Frame.onMinute(fn)` for things that follow the clock (the sky).

## Rules

1. **The scene carries the news.** Hide the frame's news card
   (`.fr-c-news{display:none}`) and put the story in the scene: on a sign, a
   paper, a board, a banner. The source and the title must both be readable
   from a sofa: title at least 26 px, on a plain or darkened ground.
2. **The arrival is the point.** A new story must arrive with a move that
   belongs to the scene and takes 1.5 to 4 seconds. The old story leaves
   first. Nothing fades in place.
3. **Weather is drawn, not written.** A small temperature somewhere in the
   scene is fine, but rain must fall and fog must hide things.
4. **The lights and the song have a place**, or hide those cards too. A
   theme that cannot use them hides them with `.fr-c-lights` and
   `.fr-c-music`. Never leave a card showing sample data beside a scene that
   draws the same thing.
5. **Keep the clock.** The frame's clock stays unless the scene draws its own
   in the same spot.
6. **Move only the scene.** Nothing in `.fr-overlay` animates every frame.
7. **Size every canvas yourself.** `frame.css` stretches any canvas inside
   the scene to the full stage. Set `canvas.style.width` and `height` to the
   pixel size you drew at (see `cv()` in `51-night-skyline.html`), or the
   layer is blown up and lands in the wrong place.
8. **Cheap every frame.** Draw a layer once to its own canvas, then move it
   with a transform. Particles (rain, snow) on one half-size canvas. No
   `filter: blur()` on anything that moves. No shadows redrawn per frame.
   Target: under 4 ms a frame on a 2018 laptop.
9. **Keep bright pixels moving.** A still white shape for hours marks the
   panel. Big bright areas drift or breathe.
10. **Readable, not glowing.** Chris: bloom hides detail. Crisp edges, flat
    colour, one or two accents.
11. **No internet** except Google Fonts and cdnjs. The TV's page forbids
    everything else.
12. **Write the comment at the top of the script** in plain words: what
    moves on its own, how a story arrives, how the weather shows, what the
    lights and the song do. Someone who has not seen it must be able to
    picture it.

## Check it

```
./shot.sh NN-name.html 6                 # the scene, settled
./shot.sh NN-name.html 16                # one second into a story arriving
./shot.sh NN-name.html 6 '&sky=rain'     # the weather: also snow, fog, storm
sips -s format jpeg -s formatOptions 60 -z 180 320 shots/NN-name.png --out thumbs/NN-name.jpg
```

Opened alone in a browser, the frame turns the sample stories over every 15
seconds, so a shot at 16 or 17 seconds catches the arrival. `shot.sh`
prints `ERROR` lines when the page threw. Look at every shot. A theme is
done when: no error, the story is readable in the 6 s shot, the 16 s shot
shows the arrival in progress, the rain shot shows rain, and the thumb
exists.

Do not edit `themes.js`, `frame.js`, `frame.css` or any other theme. Report
the entry for `themes.js` (`id`, `name`, `group`, `family`, `pitch`) when
the theme is done.
