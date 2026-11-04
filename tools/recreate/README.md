# Recreate an animation in code

These tools take a screen recording of an abstract animation and find the numbers for a live shader that draws the same thing. The shader then runs on the TVs as a theme. The recording itself never plays on a TV (Chris, 2026-10-29: "no recreate it").

The first use was the Puff flower theme, copied from the "Eternal Bloom" reel.

## When it fits

- **Good fit:** a loop built from a few simple 3D shapes (balls, ovals, tubes) with a colour rule, like most abstract 3D reels.
- **Poor fit:** filmed footage, fine texture, smoke or liquid. The tools only fit shapes they can draw.

## How it works

1. **Read the frames.** `frames.py` reads the recording at a chosen rate and size and covers the phone app's overlays. Set `REEL` for a new video and move the overlay patches in `frames()` to suit it.
2. **Look hard before you fit.** Pull sharp single frames at full size and write down the parts: how many, what shape, how they move, how the colour falls on them. Most of the time on the flower went to fixing a wrong first look (see the lessons below).
3. **Write the model.** `flower.py` is the example. Some numbers are shared by every frame (the shapes, the camera, the colour loop); the rest are one row per frame (the pose, each petal's flip, each colour's place).
4. **Read colours back to loop places.** When the colours run through a loop of a few colours, `xmap.py` reads each pixel back to its place on the loop. Fitting to those places is far steadier than fitting to raw colour.
5. **Fit.** `fit.py` draws the model with `render.py`, compares it with the frames, and nudges every number downhill. Rules keep it honest: the head moves smoothly, each flip only counts up, neighbours stay close, and every number stays inside what the eye reads off the reel.
6. **Test one idea at a time on one frame.** `probe.py` fits one frame from chosen starts and prints the score. `errmap.py` shows where on the picture a pose loses. Settle a question here in two minutes, not in a 20 minute full fit.
7. **Set shapes by proportion, not by the fit.** When a shape looks wrong, find the moment (`findframe.py` takes any crop Chris sends), measure ratios on the reel at that moment (`lobes.py`: lobe width, how deep the lobes hang, how round their bottoms are, all as fractions), draw candidate shapes at the same moment, measure them the same way, and keep the closest. Then hold it in the fit with `PETAL=...`.
8. **Export and check.** `export.py` turns the fitted frames into a smooth loop (a curve through every frame, a gentle head sway, a slow steady turn, a seamless join) and writes the shader and the page script into `tools/`. `parity.py` draws rows of that loop with the fitter and with the real shader in Chrome and prints the difference. Under 1 step in 255 means the TV draws what the fitter drew.
9. **Watch it side by side.** `sbs.py` makes a video: the reel on the left, the theme's real shader on the right, the same moments.

## What carries over to the next animation

- **Reuse as is:** `render.py` (ovals and tubes, soft edges, colour loop, shapes that melt into each other), `xmap.py`, `clip.py`, `parity.py`, `sbs.py`, `probe.py`, `errmap.py`, `findframe.py`.
- **Reuse with small changes:** `frames.py` (the video and its overlays), `fit.py` (the rounds and the rules), `lobes.py` (what to measure depends on the shape).
- **Write new:** the model (like `flower.py`), its export (the shader and page script, like `export.py`), and your frame-by-frame reading of the motion.

## Commands

Run everything from this folder with the Mac's own `python3`, which has torch. `clip.py` runs with the repo's `.venv`, which the other tools call for you. You also need ffmpeg and Google Chrome.

```bash
cd tools/recreate
python3 fit.py X11 4 X10 all
python3 export.py O1
python3 parity.py O1 0 40 90 123
python3 sbs.py out/sbs.mp4
PACE=page python3 sbs.py out/sbs_page.mp4 10.4
python3 findframe.py ~/Downloads/crop.png
BLUE=1 python3 lobes.py reel.png theme.png
```

`fit.py NAME FPS FROM all` goes on from the fit `FROM`. Without `all`, it keeps the shapes and colours from `FROM` and starts each frame's pose again. Each full run takes 4 to 30 minutes. `PETAL="RB,PG,PY,long,wide,thick" python3 fit.py ...` holds the petal shape still. Fits land in `ck/`, pictures in `out/`.

## Lessons from the flower (2026-10-29 and 30)

- **Bound the fit by what you see.** Left free, the fit always found a smooth blob seen from the side. It scored well on colour and looked nothing like the reel. Bounds on the view (40 to 55 degrees above) and on each flip fixed most of that.
- **Find the colour rule on sharp frames.** The rings on each petal follow its outline, centred in its middle. The first rule (rings round the point that faces the camera) slid the ring centre to the petal tip in steep views, so the fit avoided steep views.
- **Motion can turn one way only.** The petals keep turning, a half turn each cycle: they shut through a cup and open with the tops leaning in. Treating the flip as back and forth forbade half the real shapes.
- **Shut is not upright.** The shut flower is a bud, the petals leaning in at the top (a flip of about 2.1, not 1.57).
- **Dead end: try every pose on every frame.** Six minutes a frame, and the colour places it needs are wrong until the pose is right.
- **Count the parts on sharp frames, more than one.** The first model had 16 petals; four sharp open frames show 12 (Chris, 10-30: "less petals like the original"). With 16, the fit made thin, crowded petals.
- **Dead end: a last round on raw colour.** It blurred the rings and swelled the core every time (X7, X8, X9), so `fit.py` no longer runs it.
- **Dead end: more freedom for the shapes.** A free petal width swelled into blobs; a free "roll" just swapped width and thickness.
- **Speed.** The CPU beats the Mac's GPU (MPS) about 10 times here. Run long fits with `unsetopt BG_NICE` first, or zsh slows them. `torch.compile` fails on this Mac.
- **Timing.** ffmpeg's fps filter shows the 4-a-second frames 4/30 s late; `sbs.py` allows for it.
- **A small look change needs no new fit.** The tighter petal ends (later dropped, see the proportion lesson) went into `render.py`, `flower.py` and the shader, then straight to export. Try strengths side by side on sharp frames first: 0.6 already read as a leaf point from the side.
- **Dead end: lighting for a metal look.** A mirrored sky and sharp highlights (10-30) read as shiny plastic or chrome, and Chris said go back: what he calls metallic is the reel's own look, "a metallic smooth 2d gradient". The metal feel comes from the smooth colour rings, so work on those, not on lights. Also, a mirror finish shows every joint of the 12-tube stem.
- **Dead end: a stronger gradient by hand (10-30).** More colour bands per petal, bands bunched toward the edge (cartoon outlines), bands spaced evenly (bullseyes), and a second term that darkens surfaces turning from the camera. Chris: "too flat, revert". A colours-only refit with a check on the mix of colours (sorted pixels, so band position does not matter) brought that mix within 11 of 255 of the reel, against 16 before, but looked about the same. The fit mutes thin rims it cannot place exactly; the shapes, not the colour rule, are what hold the look back.
- **Measure the shape; never let the fit choose it (10-30).** Chris sent a crop of the reel ("make the petals this shape exactly, i want you to use the proportion method again"). At that moment the reel's front lobes have round bottoms (radius 0.43 of the lobe's width) and hang 0.36 of their width; X10's were pointed (0.24). Round ends, a narrower and puffier petal (length .30, width .18, thickness .19, was .30/.21/.16) gave 0.44 and 0.31. A free shape fit to the outline (P1) swelled into a cabbage; a refit with the shape held (X11) changed little and put a pale spot in the core, so the theme is X10b (X10 with the measured shape). The gap between lobes (0.17 of the head on the reel, 0.21 on mine) does not move with petal width: the ring sets it.
- **When Chris asks for a look, his eye wins over the numbers (10-30).** "Skinnier" (width .162 to .115) moves the lobes away from the reel's measures: they hang 0.68 of their width (reel 0.36) and their bottoms are narrower (radius 0.17, reel 0.43). Make the change he asks for, and tell him plainly what the measures say. "Slightly thinner" at 10% was too small to see ("no make the petals skinnier"), so make a shape change at least 25% when he asks for one.
- **More overlap without wider petals (10-30): pull the ring in, then scale the head back up.** Each petal's middle sits on the ring, so the gap between petal middles is the ring's length over 12. At ring .411 and width .115 the petals overlapped 7% of their width; at .37 they overlap 16%. Pulling the ring in alone shrank the head 7% (848 px), so `hs` (the whole head's size) went up by 909/848. Tried and not picked: longer petals (read as a daisy), each petal rolled 0.45 about its length (looked fatter from above), a wider petal (undid "skinnier").
- **Soft between shapes, sharp against the ground (10-30).** Close up, the reel's outer edge is sharp (2 px from ground to petal; mine was 4 px), but where one petal lies over another the line is a soft band about 20 px wide. Mine drew a crisp line there: the last colour ring at a petal's edge is only a few pixels wide. `render.composite(soft=)` lays the colours with a second, softer cover that fades each shape in from its edge over `flower.SOFT` pixels, and still takes the cover against the ground from the sharp one. The shader keeps the two nearest layers and lays every other one into the second (see the white specks, 11-03). Fading in only from the inside keeps the edge against the ground sharp. Tried 12, 24 and 40 px: 12 still read as a line, 40 smeared the petals together. `SOFT` is on for fits too.
- **Petal length and the middle are tied (10-30).** Each petal runs from the ring minus its length to the ring plus its length, so at a fixed flower width a shorter petal must start further from the middle: the blue core shows more. At .22 the bigger middle is close to the reel's dark middle in the cupped view, and the front lobes hang 0.52 of their width (reel 0.36, was 0.69). Match the flower's size on the widest row at three moments (2.63, 1.63, 0.63 s), not one: the side view alone barely changes with length and overshot the open view by 5%.
- **Speed is one number (10-30).** The table stays in the reel's seconds; the page steps through it at `flower.SPEED`. `parity.py` and `sbs.py` read it: `sbs.py` draws the theme at the reel's moments by default, `PACE=page` shows the TV's real speed.
- **Smooth playback matters as much as the fit.** Straight steps between fitted frames, a 1 s snap back at the loop's end and a fast turn all read as jerky (Chris, 10-30). At the seam, a turned ring means each petal takes the values of the petal it moved onto: get that direction wrong and every petal jumps once a loop. Check the seam: the loop's last state one step on must draw the same picture as its first.

## Where the flower stands (2026-10-30)

- **Matches:** the motion (open, shut, open, as a wave round the ring), the colour timing, the colour loop, the stem, the framing.
- **Changed for Chris (10-30):** smooth loop, the ring turns about 4 times slower, no stamens in the middle (`flower.MIDDLE`), the flat core stays as the dark blue well, 12 petals like the reel, petal shape set by the proportion method from his crop of the reel at 2.63 s: round ends (`flower.TIP` = 0), length .30, width .18, thickness .19 (X10b), then "slightly thinner": width .162, thickness .171 (X10c), then "no make the petals skinnier": width .115, 30% narrower (X10d), then "overlap them a bit more": the ring pulled in from .411 to .37 and the whole head scaled up 7.2% so it stays the reel's size (X10e; head 908 px against the reel's 909), then "make the merge not as obvious": where petals overlap, the front one melts into the one behind over 24 px in from its edge (`flower.SOFT`), the outer edge still sharp (X10e with SOFT 24), then "make the pedal shorter now about the same length as the one on the left. Slow down the animation a bit too": petal length .30 to .22 and the whole head 8.6% bigger so the flower stays the reel's width (X10f), then "so close, make the petals a tad bit skinnier": width .115 to .100 (X10g, on the theme; .092 began to read as separate petals when open), and the page plays at 0.8 of the reel's pace (`flower.SPEED`; the loop is 10.3 s, was 8.3 s).
- **Off:** the shut and half-shut flower comes out as a taller drum than the reel's flatter bud, and the colours are a little paler. The open flower matches closely.
- **Next:** fit at 30 frames a second from the 4-a-second fit, and look again at the petal shape on sharp frames.
- **Colour by the real surface, not the outline (11-03).** Rings from the middle of each petal's outline crowd every colour into a thin rim, so each petal reads as an outlined sticker (Chris: "the lines are too sharp"). The reel's bands follow which way the real surface faces, so they wrap over each puffy petal and run on across its neighbours (`flower.RULE = "normal"`). That only works on petals as wide as the reel's (about .23): on skinny ones the surface still turns away all at once at the edge. `COLOUR=1 python3 fit.py NEW 4 FROM all` refits the colours alone on a fixed shape.
- **Dead end: pinning a wider colour spread.** Held 1.6 or 2.2 times wider, the fit got worse and showed no more colours at once: it narrowed the falloff instead.
- **Oval petals by the proportion method (11-03): the theme is O1.** Chris: "petals need to be more like oval shaped". At the reel's 2.70 s, length .30, width .16, thickness .171 and ring .389 hang 0.33 of their width (reel 0.36) with round bottoms (radius 0.36, reel 0.42). The colours were then refit on that shape alone.

## The 15 second loop on the page (2026-11-03)

None of this is fitted. `export.py` adds it on top of the reel's motion, and its settings sit at the top of that file. `window.puffStill` (which `clip.py STILL=1` and `parity.py` set) turns all of it off, so the check against the fitter stays exact.

- **Open and spin together.** The spin starts when the petals stand straight up (6.58 s on the page) and comes in three pushes (`GUSTS`): fast first, then softer. The colours turn with the flower, as if painted on.
- **The open moment holds.** The reel's motion slows almost to a stop from 7.59 to 14.08 s. The colours keep flowing, a ripple runs round the petals and the head breathes.
- **One more flip, then a wave.** Every petal copies the reel's own last half turn (8.69 to 10.94 s). Then each petal flips half a turn on its own, the screen's left side first and the right side 1.2 s later (11.19 to 13.99 s). A half turn looks the same as none, and the total stays a whole number of turns, so the loop's end meets its start. Dead end: a domino round the ring read as separate snaps.
- **A little darker.** `DIM` .85 scales the colour loop in linear light, about 7% darker on screen.
- **White specks at the core's rim (11-03), fixed.** The shader kept only the two nearest shapes on a ray. Where two petal tips meet the core, their faint soft edges took both places, and the solid core behind them was dropped, so the ground showed through. The fitter's renderer lays every shape, so the fit never showed them. `lay()` in the shader now lays any further shape into the second place. It skips a shape behind both only once those two cover the point. Specks inside the flower went from 38 pixels to 0, the match with the fitter improved (worst pixel 125 to 53 of 255), and a 4K frame still costs 0.2 ms.
- **Not checked on the bedroom TV app (WebKit on the Mini).** The laptop's Chrome holds 60 frames a second.
