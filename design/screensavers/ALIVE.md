# Living themes: 20 proposals (2026-10-04)

**2026-10-05, later:** all twenty were built and shown, and Chris cut the
set down to two new families he wants worked on instead: the painted print
(`71-painted-sky.html`) and the glass desk (`72-glass-desk.html`). The
twenty are in git history at commit eec4787 if one is wanted back.

Chris, 2026-10-04: the next twenty themes must be alive. The scene itself
hands over the news, the weather and the song. A new headline is not a card
that fades in; something in the picture carries it on. Nothing is built yet.
This file is the shortlist to pick from.

## What "alive" means here

Every theme below answers three questions:

1. **What moves on its own** (the city breathes, workers walk, trains pass).
2. **How a new headline arrives** (a billboard swap, a courier, a sign flip).
3. **How weather and music show** (rain on the street, a window lit per beat).

The frame already gives a theme the room's real weather, music, lights and
one headline at a time (`frame.js`, `Frame.data`). One thing is missing for
living themes: a theme needs to hear *when* the headline changes, not just
read the current one. One small addition, `Frame.onData(fn)`, fires on each
new headline, song or weather reading. Build that first, then the themes.

## Baselines from the web

Each one is a thing that exists and works. The themes borrow from them.

- **Pixel City** (Shamus Young, 2009): a whole night skyline generated from nothing, windows lit at random. The model for a city that is never the same twice. https://shamusyoung.com/twentysidedtale/?p=2954
- **Living Worlds** (Mark Ferrari): pixel scenes where the sun rises in real time, storms pass, the moon crosses. The model for a day that matches the real clock. https://dcmpx.remotevs.com/com/pixfabrik/PL/livingworlds
- **YoWindow** and **DayCity**: a landscape that shows the real weather, with clouds, rain and fog drawn, not written. DayCity does it as an isometric city. https://www.pcworld.com/article/485811/yowindow.html , https://www.producthunt.com/p/daycity
- **Mini Motorways / Mini Metro**: flat, bright, stylised cities where traffic and trains run forever. The model for the look of a map that works. https://igf.com/mini-motorways
- **Townscaper / Tiny Glade**: a town that grows block by block with no goal. The model for a city that builds itself over the evening. https://pcgamer.com/townscaper-review
- **Animator vs Animation** (Alan Becker): stick figures that live inside a screen and use its windows and cursor as things. The model for the workers who carry the news. https://animatorvsanimation.fandom.com/wiki/Alan_Becker
- **Transfiguration** (Universal Everything): one walking figure that changes material as it walks. The model for a parade of figures that carry each card past. https://www.onassis.org/art/works/transfiguration
- **Wallace and Gromit's breakfast machine**: a Rube Goldberg chain that delivers one simple thing the hard way. The model for a contraption that prints the headline. https://thekidshouldseethis.com/post/josephs-machines-recreates-wallace-gromits-automated-breakfast-machine
- **Kurzgesagt**: flat vector shapes, bright colour, the little birds that act things out. The model for a clean cartoon look that stays readable at 1080p. https://www.skillshare.com/classes/Motion-Graphics-with-Kurzgesagt-%E2%80%93-Part-1/631970755
- **Times Square 4K screen** (Universal Everything): a city wall of screens, each one changing. The model for a billboard city. https://vimeo.com/112917767
- **Kinetic typography page transition** (Codrops): big letters that turn and come forward to reveal the next thing. The model for a headline swap with weight. https://tympanus.net/codrops/2021/09/29/kinetic-typography-page-transition
- **Alto's Odyssey / Monument Valley**: the moving landscape with weather and a fast day-night cycle, in a few flat colours. The model for a side-scrolling world. https://theinspirationgrid.com/altos-odyssey-a-stunning-new-game-by-team-alto

## The 20 themes

### Cities (8)

1. **Night skyline** (Pixel City). A generated city at night, slow camera drift. Headline: one tower's windows go dark floor by floor, then light up again spelling a short word, and the full headline rides a rooftop LED band. Weather: real rain streaks and fog. Music: a block of windows pulses with the song's bar.
2. **Isometric block** (DayCity, Townscaper). One tidy city block from above, cars and tiny people. Headline: a newspaper van pulls up, a figure drops a bundle, the card unfolds from the bundle. Weather: puddles, snow on roofs, long shadows by the real hour. Music: a rooftop party lights up while Spotify plays.
3. **Billboard city** (Times Square). A street of screens at dusk. Headline: the biggest screen glitches to the new story, the small ones show the picture, the weather, the song. Nothing is a card; everything is a screen in the scene.
4. **Train window** (Night train, Alto's). The side-scrolling view from a train. Headline: the train pulls into a station, the station sign reads the headline, then the train pulls out. Weather: it rains on the glass. Music: the song's name is the next stop on the strip above the window.
5. **Harbour** (Mini Motorways). Flat ships cross a flat bay. Headline: a ship comes in flying a flag with the paper's name, and a crane lifts the card off its deck. Weather: fog rolls in and hides the far shore. Lights: the lighthouse beam is the lamp's brightness.
6. **Growing town** (Townscaper). The town builds itself one house a minute all evening and clears at dawn. Headline: a new building goes up with the story on its scaffold banner. Weather: the colour of the sea.
7. **Blade Runner street** (cyberpunk, 1080p shader). Wet neon alley, steam, a slow flying car. Headline: a drone hangs a new sign over the alley. Music: the neon signs flicker in time with the song.
8. **Metro map** (Mini Metro). Lines pulse as trains run. Headline: a new station appears on a line, named with the headline, and the next train stops there. Weather: the map's background hue. Lights: one line per real light, lit when it is on.

### Little workers (6)

9. **The newsroom** (Alan Becker). Stick figures at desks. Headline: one runs to a printer, tears off the page, pins it to the wall as the card. Music: one wears headphones and nods. Weather: the window behind them.
10. **The sign crew** (Alan Becker). Figures on ladders peel the old poster off a wall and paste the new one up, strip by strip. Weather: a figure opens an umbrella when it rains.
11. **The breakfast machine** (Wallace and Gromit). A contraption spans the screen. Headline: a marble drops, a chain of levers runs, a typewriter at the end prints the headline. Weather: a windmill spins at the real wind speed. Music: a gramophone plays with the record spinning.
12. **The parade** (Transfiguration). One figure walks across the screen forever, changing material as it goes (stone, water, leaves). Headline: it carries a sign; the sign changes when the figure changes.
13. **Paper office** (Kurzgesagt). Flat colourful birds in a lab. Headline: a bird launches a paper plane that unfolds into the card. Weather: the bird outside the window dresses for it. Lights: the lab's lamps mirror the room's lamps.
14. **Lighthouse keeper** (bedroom, dim). One figure in a lighthouse at night. Headline: a boat passes with a lantern, the keeper writes the message in the logbook on the sill. Weather: the sea's mood. Music: the radio's dial glows.

### Nature that carries news (3)

15. **Pond** (Living Worlds). Real-time sky over a pond, reeds, dragonflies. Headline: a leaf floats in with the headline written on it, drifts, sinks. Weather: real rain rings on the water. Music: fireflies pulse to the beat.
16. **Mountain cable car** (Alto's). A cabin rides the wire across a valley. Headline: each cabin that arrives at the station carries one card. Weather: snow or sun on the peaks by the real reading.
17. **Garden plot** (Tiny Glade). A plot grows through the evening. Headline: a seed packet lands, a plant grows, its label is the story. Weather: the sprinkler or the sun lamp.

### Pure type and data, alive (3)

18. **Departures board** (kinetic type). An airport split-flap board. Every card is a row; letters flip one by one on each change, with the click. Weather, song, lights and headline are all rows.
19. **Rotating letters** (Codrops). The headline sits in huge faded letters behind everything. On a change the old letters turn and sink, the new ones turn and surface. Weather is the tint. Music is the letter spacing's breath.
20. **Ticker tower** (Times Square meets Test pattern). Vertical LED columns scroll the headline, the song and the weather as light, in white on black with one accent. A new story drops the column and fills it from the top.

## What to decide

- Pick the ones to build first. My order: 1, 9, 11, 18, 2, 3, 4, 10.
- The workers (9, 10, 13) need a drawn figure style. Stick figures (Becker) are cheapest and read well on a TV; flat birds (Kurzgesagt) look richer but cost more drawing time.
- `Frame.onData` comes first, so every theme hears a change the same way.
