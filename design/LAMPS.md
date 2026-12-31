# The living room lamps and their light shows

*Written 2026-10-09 in the simulated room. The bulbs went into the lamps on
2026-10-10, and "What the real bulbs turned out to be" below is from that
evening.*

Chris bought six Govee colour bulbs (model H600B, the small E12 size) for the
two tall floor lamps that stand left and right of the living room TV. Each
lamp holds three bulbs, one above the other, behind a white shade. He asked
for "really vivid and cool light animations".

## What he gets

- **Two lamps, not six bulbs.** The phone shows "Left lamp" and "Right lamp".
  A change to a lamp goes to its three bulbs.
- **Shows.** Thirteen of them. Nine are one soft gradient that flows down
  both lamps, top bulb to bottom bulb, with the strip behind the TV in the
  same colours at the same height: Aurora, Sunset, Ocean, Ember, Dusk,
  Rose, Forest, Glacier, Candle. Four lay their colours on the wall
  another way, and he asked for each one: Lava (the colours rise, the
  lamps take turns), Halo (one wheel of colour turns round the TV), Tide
  (a wave crosses the wall) and Northern lights (violet high, green low,
  a shimmer). See "Four shows go their own way". They are on the phone
  remote, under Lights, in the living room.
- **A Speed bar under the shows.** He sets how fast the shows move, and a
  show that is playing follows his finger. See "How fast a show moves".
- **Looks that use the lamps.** Movie, Hangout, Chill, Game, Party, Bright and
  Off say what the lamps do. A coloured look gives a lamp a gradient, both
  lamps the same. The bottom bulb is a plain warm white, the white of a
  light bulb (2700 K). The colour begins at the middle bulb and deepens at
  the top. Chris asked for both rules on 2026-10-10: three unrelated colours
  read as three blocks through one shade ("it looks dumb"), and "start with
  white at the bottom ... then continue with the gradients at the top".
- **Controls on the phone.** One row sets both lamps. Under the list: eight
  gradients for a lamp, a bar for any colour, a bar for any white, and twelve
  colours. A lamp follows the finger while it drags, because the Mini
  reaches the bulbs directly over Matter. `lights.set_gradient` is the one
  call behind a gradient tile. A tile's last stop is `2700k`, a white: the
  bulb that lands on it is set to its own white light, not a colour mix.
- **A screen of their own.** Chris, 2026-10-10: "make a whole custom screen
  for the controls of the two light bars". The Lamps card on the Lights tab
  opens it. See "The Lamps screen" below.

## What the real bulbs turned out to be (2026-10-10)

- **Govee's old list does not have them.** Govee keeps two lists of an
  account's lights. Jarvis read the old one, and the H600B is only on the
  newer one. `homectl/cloud.py` now reads both, and sends a command for such
  a light through the newer API.
- **The H600B has no LAN Control.** Chris's screenshot of a bulb's settings
  page in the Govee app (firmware 1.00.11, hardware 4.01.01) shows Device
  Safety, Wi-Fi Settings and Matter, and no LAN switch. The Mini's own
  questions to the bulbs got no answer either. So Govee's cloud is the only
  way Jarvis has to these bulbs today.
- **Each bulb has 63 moving scenes built in**, and one call starts one. That
  is how a lamp animates without the local network.
- **Two of the six were off the Wi-Fi** that evening: the bottom bulb of
  each lamp (the app's "Govee Smart Bulb 4" and one of its two "Govee Smart
  Bulb 3"). They shine warm white and take no command. The other four have
  their ids in `data/lamps.json`, from Chris's photo of the six colours.

## Setting the bulbs up

1. Add all six in the Govee app, each on the Wi-Fi. Any names.
2. Look for **LAN Control** in a bulb's settings and switch it on if it is
   there.
3. `tools/lamps_setup.py` lights each bulb its own colour: red, yellow,
   green, cyan, blue, magenta. Run it on the Mini: the laptop has no Govee
   key.
4. Chris says which colour is where, each lamp from top to bottom. A bulb
   that did not light is "dark".
5. `tools/lamps_setup.py --seen "red dark green, cyan magenta dark"` writes
   each bulb's Govee id into `data/lamps.json`. Commit and push. The lamps
   then show on the phone.

Also ask which lamp is still plugged into the smart plug, if either is.

## How a show works

Chris, 2026-10-11, of the first nine shows: "the colors dont move fluidly, i
want the shows to have more of an artistic elegant flow like a gradient where
the bulbs on each lamp shift colors up and down. i dont want the lights to
flash different colors, its too corny and tacky like the basic RGB setup".
Then: "sync it with the tv lights as well". So every show is now the same
kind of thing, and only the colours differ.

- **A show is a row of four or five colours** that sit close together, such
  as green, teal, blue and violet for Aurora. `SHOWS` in
  `homectl/wallshow.py` lists them.
- **A lamp shows a short piece of the row.** Its three bulbs are three
  neighbours on it, so a lamp is always a gradient, never three blocks.
- **The row flows down the lamp.** A colour comes in at the top bulb,
  reaches the middle bulb 4 seconds later and the bottom bulb 4 seconds
  after that (`PASS_S`, 8 seconds from top to bottom at speed 1; Candle is
  a quarter slower). It never turns round. Chris, 2026-10-12, of a row that
  slid up and came back in a minute: "Too slow still", and "adjust it more
  so that the transition goes up to down for each lamp". A swing that
  turned round looked like three bulbs changing together.
- **The colours change at one steady pace** along the row (`_blend` mixes
  in a straight line), so a lamp bulb is asked for steps of one size.
- **The row runs out and back, not around.** Its last colour never meets its
  first, so nothing jumps.
- **Both lamps are alike.** The left lamp and the right lamp wear the same
  colours at the same moment. (Not in Lava: see below.)
- **The strip behind the TV is the same picture.** A piece of the strip takes
  the colour for its height on the wall, so the strip's top matches the lamp
  tops. It moves with the lamps.
- **One brightness, the whole show.** Every colour is at full strength, and
  a lamp bulb is set to 100 percent once, at the start. A pulse in
  brightness read as flicker.

**Lava goes its own way.** Chris, 2026-10-13: "can you make a lava lamp
version where colors go up and maybe alternate on both lights". It is the
one show that does not flow down with both lamps alike, and it is so
because he asked for it:

- **The colours rise.** A colour comes in at a lamp's bottom bulb, reaches
  the middle bulb 4 seconds later and the top bulb 4 seconds after that
  (at speed 1, the same pace as the other shows).
- **The two lamps take turns.** The right lamp is half a loop behind the
  left one. The row runs from violet to amber, so one lamp is warm while
  the other is cool, and then they trade.
- **The strip is the wall between them.** Its left end is nearer the left
  lamp in time and its right end nearer the right lamp. So the wall is
  still one picture, and a colour rises across it on a slant.
- **In the code it is two switches on a show**, `up` and `turns`
  (`_show` and `_rows` in `homectl/wallshow.py`). A show that follows
  another keeps each light's part of the loop, and a show with another
  lay moves each light to its place in that lay (`_Run._score`).

**Four shows go their own way.** Lava was the first. On 2026-10-13 he
asked for more: "think of a few more impressive elegant light visuals we
can make with this technique that utilizes all of the lights on the wall,
i want to make stunning shows". He was shown five ideas as a moving
picture of the wall, and picked three: "Build the Halo show", "Build the
Tide show", "Build the Northern lights show". Each is still one soft
gradient at one brightness.

**The three move more, because he asked.** The same evening, with the
three on the real lamps: "the colors dont seem to move as much". Asked
which show and what should change, he picked "All three" and "Both"
(colours further apart, and a quicker pace). So each of the three has a
wide row, and runs one and a half times as fast as the other shows at
the same place on his Speed bar (`QUICK`, a `pace` of 1.5). That is near
the bulb's own limit: a lamp bulb fades about one whole colour change in
1.2 seconds and no faster (six levels in a tick, speed `ee`). At 4x Halo
and Tide ask a bulb for that most of the way round, so their loops come
out about a fifth longer than asked: Halo turns once in 7.8 seconds
(11.3 before), Tide's loop is 7.7 seconds (10.4 before). A colour moving
in a channel's top half costs the most levels (a level is linear light),
so the rows step along the edges of the colour cube, one channel at a
time, and no colour in them dims.

- **Halo: one wheel of colour turns round the TV.** A colour goes up the
  left lamp, over the top of the TV from left to right, down the right
  lamp and back under the TV. One turn is one loop (28 seconds at speed
  1, 7.8 at 4x). A lamp is a quarter of the turn, and so is each side of
  the strip, so two pieces on a short side of the TV can be a whole step
  of the row apart. The row is coral, rose, magenta, violet, azure: warm
  on one side of the wall when the other side is cool. It runs out and
  back in one turn, so the place opposite the row's first colour wears
  its last (`_around`, the lay "around").
- **Tide: a wave crosses the wall.** The row lies from the left lamp to
  the right one. What the left lamp wears, the middle of the TV wears
  after 0.22 of the loop and the right lamp after 0.45 of it (`ACROSS`).
  At 4x that is about 3.5 seconds from lamp to lamp. A lamp's bottom bulb
  is a tenth of the loop behind its top bulb (`LEAN`), so the wave
  crosses on a slant and a lamp never changes as one block. The row is
  violet and blue for deep water, then azure, cyan and green for the
  shallows.
- **Northern lights: the colours stay at their own height.** The top
  bulbs swing between violet and orchid, the middle bulbs between cyan
  and azure, the bottom bulbs between lime and aqua. The swing
  drifts across the wall the way Tide's wave does. A piece of the strip
  between two heights wears a mix of the two.
- **Northern lights is three programs, not one.** Each bulb height has
  its own (`bands` in `SHOWS`, `lampprog.compile_bands`). Bulbs that play
  different programs stay in step only when every loop takes the same
  time, and a bulb counts a way by its biggest change. So every band is
  given the same biggest change, the same points along its line and the
  same speeds: the three loops are the same length, tick for tick. A band
  that swings further has its second colour pulled back a little (one
  level of 255 with the colours it has now: each band swings 149 or 150
  levels). The first band's program
  keeps the time for all three, so a new speed and the next show work as
  for any show.
- **A band moves in small steps.** At 4x it moves one or two levels in a
  tick, so it is the smoothest of the three. When the loop needs two
  speeds, the slower one is at the two turns of the swing, so the swing
  eases into each turn. (Before he asked for more, each band swung half
  as far, and Northern lights moved a quarter as much as the other shows.)
- **Its lamp is a wider gradient.** The three bulbs span violet to green
  at once, so two neighbours can be up to a quarter of the colour wheel
  apart (a fifth is the limit for the other shows). They always stand in
  the wheel's order, which is what keeps it a gradient.
- **Two ideas were shown and not picked:** Bloom (colour starts behind the
  TV and spreads out to both lamps) and Lighthouse (a calm blue wall and
  one warm beam that turns round it). Bloom needs only a lay. Lighthouse
  is Halo's lay with one far colour in its row, which the "close colours"
  test refuses on purpose.
- **No idea changes brightness.** A pulse in brightness read as flicker.
- **Do not give another show these switches unless he asks.** A new show
  is still a row of close colours, and a test names the four that go
  their own way, and the three that are quicker.
- **A bulb the PC cannot reach rounds off more in the quick three.** The
  Matter feed's shortest fade is 1.7 seconds, and at 4x these three pass
  the row in about 3 seconds. That bulb does not reach the row's two ends.

No show uses a bulb's own Govee scene now. Those move in their own way,
and several of them flash. The code that starts one is still there
(`"scene"` in `SHOWS`), with a test, in case a scene is wanted again.

**The old names still answer.** Rainbow starts Aurora, Fire starts Candle,
Neon starts Dusk, Storm starts Glacier and Party starts Rose
(`OLD_NAMES`). Lava was an old name for Ember until 2026-10-13. It is a
show of its own now.

The TV is the ruler for "where it sits", the same as for Light sync: the
screen is 0 to 1 across and 0 to 1 down. The left lamp stands at -0.5 (half a
screen to the left) and the right lamp at 1.46. Those numbers came from
Chris's photo of the wall and live in `data/lamps.json`. The strip's pieces
are in `data/strips.json`.

The TV itself is not part of a show. Nothing opens a page, wakes the screen or
changes its input. The lights play under whatever he is watching.

## How fast a show moves

Chris, 2026-10-12: "Put a slider so I can adjust the speed in the app for
the light lamps."

- **The Speed bar is on the phone**, under the show tiles (Lights, living
  room). Its middle is 1×, the pace a show is written for. The left end is
  0.25× (32 seconds from a lamp's top to its bottom) and the right end is
  10× since 2026-10-14 (649c85e6; it was 4×, 2 seconds). A slow show tops
  out at the bulb's fastest. Each step along the bar is the same share faster.
- **The room keeps the speed**, for every show, in `var/wallshow_speed.json`
  on the Mini. A deploy does not forget it.
- **A show that is playing takes a new speed at once**, from the place in
  the picture where it is, so nothing jumps (`wallshow.set_speed`, and the
  show's own clock in `_Run.clock`).
- **`POST /wallshow/speed {speed, room}`** is the call. `GET /wallshow`
  answers with `speed`, `speed_min` and `speed_max`. Aaron may use it too,
  with the rest of the living room remote.
- **A new speed is a new program for each lamp bulb.** It starts on all
  six a second and a half after his finger rests, from the place in the
  picture where each bulb is. See "A show is a program inside each bulb".
  A bulb the living room PC cannot reach is fed over Matter and takes a
  new speed within half a second ("How fast a light can follow").

## The rules a show keeps

- **The room comes back.** The look from before the show is read first and
  put back when the show ends.
- **What he sets is his.** A lamp he changes by hand leaves the show and keeps
  his colour. A look or All off ends the show.
- **A show ends.** Two hours unless told otherwise, eight at most.
- **Nothing flashes, and nothing jumps.** A test holds every show to a
  change too small to see in a tenth of a second, and to a small step in
  two seconds. Another test fails a show whose colours go around the whole
  rainbow.
- **A restart does not leave it on the wall.** A deploy restarts the server.
  The look from before the show is kept in `var/wallshow.json` while it
  plays, and the next start puts it back.
- **Light sync wins the strip.** Light sync on the living room TV streams to
  the same strip from the P3. Starting it ends the show.

## How fast a light can follow

| The light answers on | What a show sends it | What it looks like |
| --- | --- | --- |
| The local network, a strip | A colour for each piece, 20 times a second | The picture, smooth |
| The local network, a bulb | A colour 10 times a second | The picture, smooth |
| Bluetooth from the P3 (the lamp bulbs in a show) | A program once, and a start at every round | The picture, one level at a time, 36 times a second. "it looks good" (see "A show is a program inside each bulb") |
| Matter (a lamp bulb the P3 cannot reach) | A colour with a fade every 1.2 to 2.5 seconds, timed to the bulb's own rhythm, the level once at the start | The picture, in small steps: the bulb moves one step about nine times a second by itself and never stands still. The steps show (see "What is left to see") |
| Govee's cloud only (the Arch lamp) | A colour about every 8 seconds | A slow drift |

**What a lamp bulb does.** Measured on the six H600B on 2026-10-12, from the
bulb's own reports over Matter and from pings:

- **Its Wi-Fi sleeps.** The bulb wakes every 0.41 seconds (four beacons of
  the router) and takes a command only then. A command sent at any other
  moment waits at the router for the next wake. The TV strip does not sleep,
  which is why it can take 20 colours a second.
- **Nothing keeps it awake.** A steady trickle of packets does not, and the
  router has no setting for it. The router asks sleeping devices to wake
  every 0.31 seconds, and the bulb keeps its own 0.41. So a different router
  or access point would not help.
- **Inside a fade it moves by itself.** One small step every 0.106 seconds,
  asleep or not. A fade of ten "tenths" is ten steps and takes 1.06 seconds.
- **A new colour in the middle of a fade starts a new fade from where the
  light is.** A fade that ends before the next colour lands leaves the light
  standing still until it does.
- **A level or a white sent into a fade is lost.** A level and then a colour
  sent into a running fade came out right 3 times of 30. With the fade
  stopped first (`matter.stop_colour`), 30 of 30.
- **The bulb can say "ok", hold the right numbers, and show the wrong
  colour.** Sending the same colour again changes nothing then, because to
  the bulb it is no change. A colour one step off, and then the right one,
  puts it right (30 of 30).

**How a lamp bulb is fed.** A show sends a lamp bulb its level once (100
percent), waits 1.5 seconds, sends one plain colour, and then a chain of
fades that never ends (`_Run._follow` in `homectl/wallshow.py`):

1. Each colour leaves 0.2 seconds before one of the bulb's wakes, so it is
   waiting at the router when the bulb looks. The bulb's answers come just
   after its wakes, so the answers say when the wakes are.
2. Each colour is the picture at the moment its fade would end.
3. The fade is one wake longer than the wait to the next colour. So the next
   colour lands while the light is still moving, and a command that lands a
   wake late still finds it moving.
4. A fast show gets a colour every 3 wakes (1.2 s) with a fade of 1.7 s. A
   slow show gets one every 6 wakes (2.5 s) with a fade of 3 s: fewer joins.
   A fade rounds the corner where the row of colours turns back, and a short
   fade keeps that corner small in a fast show (`_wakes`).
5. A new speed from the phone reaches every bulb at its next wake.

**Six other ways failed on the real lamps**, while every bulb answered "ok"
the whole time:

1. The first shows (2026-10-10): short fades back to back, colour and level
   together. Chris: "the colors dont move fluidly".
2. Long fades (2.8 s), a new one every 2.5 s, with a level beside each
   colour (2026-10-11). Chris: "they sit on one color, when i start an
   animation i dont see it".
3. Short fades (0.4 s) twice a second, with a level beside the colour now
   and then (2026-10-11). Chris: "jagged, rapid shifts between colors. And
   the lights kind of flicker a little bit".
4. Plain colours with no fade, one at each wake (2026-10-11 to 2026-10-12).
   Slow shows passed. With the Speed bar turned up, Chris: "the lights do
   not transition. They go like dun dun dun. There's no like flow between
   the colors ... There needs to be more granular changes between the
   colors."
5. A fade on each colour, sent faster than the fade is long (0.3 s fades
   three a second, 2026-10-12). Two bulbs lost the colour that put the room
   back, because it was sent into a fade.
6. A one second fade once a second, by this machine's clock (live from
   14:27 to the next push, 2026-10-12). Each colour landed up to 0.4 s early
   or late. Chris: "It could be a little smoother. It looks kind of jagged
   still. Like a much faster dun dun dun."

**The two feeds side by side** (Aurora at 4×, 70 seconds, the new feed on the
left lamp and feed 6 on the right, 2026-10-12). "Stood still" means a fade
had ended and the next one had not begun, for longer than 0.15 seconds:

| Feed | Colours sent to a bulb | Times a bulb stood still | Longest | Still in all |
| --- | --- | --- | --- | --- |
| 6, a second by the clock | 64 | 28 to 32 | 0.69 s | 10 s of 70 |
| Timed to the wakes | 52 | 0 or 1 | 0.13 s (once 1.3 s, a lost command) | 0.1 to 0.4 s |

**What is left to see.** Chris, 2026-10-12, of the feed that keeps time
with the bulb: "Still kind of rough. Lights are moving kind of jagged still
... it just looks like the lights are flickering kind of." The log of that
show was clean: a colour every 1.23 seconds on every bulb, and a bulb stood
still 2 to 8 times in 9 minutes. So the timing is right, and what he sees is
the bulb's own grain:

- **The bulb's light has coarse steps.** It turns a Matter hue into whole
  degrees (the hue times 360 over 255, rounded down) and a saturation into
  whole percent. Govee's read of two bulbs showed it. So a bulb has 254 hues
  and 100 saturations, and nothing between.
- **One hue step is easy to see.** By a model of the eye (the distance
  between two colours in OKLab), one hue step is 0.010 to 0.015 in every
  strong colour but pure red and pure green. Two patches side by side look
  different from about 0.02, and a sudden change in one light is easier to
  see than that. Pale colours have steps about half as big. This is a
  model: nobody has filmed a lamp yet.
- **So no speed is smooth.** A slow show is a small jump one to four times
  a second. A fast show is a step at every tick, 9 a second, which is the
  flicker. A new way to send the same numbers cannot fix it.
- **The picture is uneven too.** A row is mixed at a steady pace in red,
  green and blue, and that is not a steady pace to the eye. In Ocean at 4x
  a bulb drifts through the blues and then goes to pale aqua and back in
  about two seconds. Not fixed yet: pace the row by the eye's distance.

**Finer ways to send a colour over Matter and Govee's cloud, all closed
(2026-10-12). What works is a program inside the bulb, sent over
Bluetooth: see "A show is a program inside each bulb".**

- **Colour as x and y** (Matter MoveToColor, 65,000 steps). The bulb says
  it can, answers "ok", and its Matter numbers move. Its light does not
  change: Govee's read stayed on the old colour for three bulbs and nine
  colours.
- **The 16-bit hue** (Matter "enhanced hue"). The bulb does not have it.
- **A soft fade setting.** Govee's cloud knows none for this bulb
  ("devices not support this instance").
- **The local network.** The bulbs still do not answer Govee's scan. Only
  the two strips and the light bar do.

**The last fade is stopped before a bulb is given back.** A bulb in a show
is always in a fade. When a show stops, the follower stops the fade
(`matter.stop_colour`), waits `matter.GAP_S`, and only then is the room put
back. A stop takes about two seconds.

**A change by hand goes through the show first.** `lights.apply` calls
`lights.before_matter` hooks before it sends a Matter bulb anything. The
show's hook (`wallshow._release`) takes the bulb out of the show and stops
its fade, and then his level and his colour are sent to a bulb at rest.
Before the hook the same tap failed. On the real lamps with the hook, and
with one command at a time for a bulb (see "The Matter link"): his green at
60 percent held 6 times of 6, the tap took 1.6 to 1.9 seconds, and the
other five bulbs went back at the stop every time.

**Three instruments, and what each is good for.**

- **The bulb's own Matter numbers, asked for now** (`matter.state(node,
  live=True)`, a `read_attribute` through the Matter server) say where a
  fade is to the tenth of a second. They can be right while the light is
  wrong.
- **The Matter server's copy** (`matter.state(node)`, `get_node`) is what
  the bulb last reported. When a bulb's reports stop, the copy stands still
  for up to two minutes and nothing says so. Good for a page that asks
  every few seconds. Never the room's look.
- **Govee's read** (`cloud._call_v2("/device/state")`, ten a minute for a
  bulb) says what the light shows. It runs seconds late while a colour is
  moving, so it does not prove a bulb fell behind. An earlier note here said
  that fades sent close together "fall 2 to 3 seconds behind". That was the
  read being late.

When a bulb misbehaves, read the Matter server's log first
(`~/apps/matter-server/logs/server.log` on the Mini). It has every command
and its answer, each bulb that stopped reporting, and each bulb that left
the Wi-Fi.

**The room's look is read from the bulbs.** When a show starts it saves each
light's look, and puts that back at its end. For a lamp bulb the look is the
bulb's own answer (`wallshow._snapshot`). On 2026-10-12 three bulbs had
stopped reporting, the Matter server's copy of them was 80 seconds old and
still held the show before, and the next show put the room "back" on a show
colour at full level. A bulb that does not answer in 1.4 seconds is read
from Govee, which says what its light shows (one cloud call). That happened
at 16:30 the same day: one bulb did not answer, and its copy was a show
colour again. Only a bulb that neither can read keeps the copy.

**A colour goes back as two changes.** After a stopped fade a bulb can take
a colour's hue and keep the old saturation. So the colour is sent with the
saturation three steps off, and then right (`lights._apply_matter`,
`settle`).

**The lamps are looked at again after a show.** A bulb on a bad link can
answer "ok" to its level and its colour, hold the right numbers, and draw
neither. The same look sent again is no change to such a bulb. So 4 seconds
after the room is put back, each lamp bulb's numbers and Govee's read of its
light are compared with the look (`wallshow._look_again`). A bulb with the
right numbers and the wrong light gets each value one step off and then
right, and one more check 8 seconds later. A bulb whose numbers are not the
look is left alone: somebody changed it since. It costs one cloud read for
each bulb.

**Known gaps.**

- **A bad Wi-Fi hour.** On 2026-10-12 from about 15:36 the six bulbs lost 5
  to 45 of 100 pings and answered in one to three seconds, with nothing
  being sent to them. The strip and the plug were fine. In that state a
  show stutters and a stop takes 5 to 8 seconds. The cause was not found.
- **A bulb the check cannot ask.** A bulb that answers neither the Matter
  read nor Govee is not mended. It is right again at the next change.

Govee's cloud stops answering a light that gets more than ten changes a
minute, and all cloud calls together are capped at 10,000 a day. So a picture
cannot be sent through it. A show spends no cloud calls when fewer than
1,500 are left for the day.

The phone says which lights follow slowly and which are off the Wi-Fi.

**After a Govee scene, the bulb gets one steady colour.** A bulb that is
only switched off keeps its scene and would start moving again at the next
plain "on". No show starts a scene today, and the rule stays for the day one
does.

## The Matter link

Matter is a standard that lets a controller on the same Wi-Fi command a light
directly, with no cloud. It is the local way to these bulbs, built on
2026-10-10 after Chris asked for "the same instant connection".

- **The controller** is the Open Home Foundation's Matter server (the one
  Home Assistant uses). It lives on the Mini in `~/apps/matter-server`, not
  in this repo, and starts by itself (`com.chris.matter-server`). Only the
  Mini can reach it (127.0.0.1:5580). Keep it that way: whatever reaches
  that port commands every paired light.
- **It runs as a child of Python** (`~/apps/matter-server/run.py`). macOS
  lets a program talk on the Wi-Fi only with the "Local Network" permission.
  Python has it, node started alone does not, and then every send fails
  with "no route to host" and no bulb is ever found.
- **Jarvis's side** is `homectl/matter.py`. A light command for a paired
  bulb goes over Matter first and through Govee's cloud if the bulb does
  not answer there.
- **How fast it is, measured:** a bulb answers in 0.05 to 0.9 seconds,
  most often about 0.3.
- **A bulb says "ok" before it has drawn the change.** A change of another
  kind that reaches it in that time throws the first one away: a level
  after a colour, a colour after a level, a white after either. The bulb
  still answers "ok" to both. Measured on 2026-10-11 against Govee's own
  read of each bulb: sent at the same moment, the first was lost 15 times
  of 15; 0.2 seconds after the first answer, both were kept 60 times of 60.
  So a level and a colour for one bulb go one after the other with 0.3
  seconds between (`GAP_S` in `homectl/matter.py`). Every look sent them
  side by side until then, which is why the two lamps' middle bulbs could
  sit at different brightness after one look.
- **Govee's own read of a bulb tells the truth, Matter's can lie.** Matter
  reports what it was told. `cloud._call_v2("/device/state")` reports what
  the bulb's light holds, and it is the check to use (ten reads a minute
  for one bulb). The Matter server's copy of a bulb can also lag by seconds.
- **The H600B ignores the x and y colour command** (`MoveToColor`): Matter
  reports the new colour and the bulb stays as it was. Use hue and
  saturation.
- **One change at a time.** Sent ten a second without waiting, the bulb
  stopped answering and only a restart of the Matter server brought it back
  (`launchctl kickstart -k gui/$(id -u)/com.chris.matter-server`).
- **A command with no answer is not gone.** `matter.py` waits 5 seconds for
  an answer. The Matter server goes on sending for longer, and a bulb that
  was off the air takes the command when it is back: of 7,000 commands on
  2026-10-12, 20 were answered after more than 5 seconds, the latest after
  14. A newer command sent in that time lands at the same moment, and the
  bulb can take the old one last. That day a show's start level, 11 seconds
  old, landed on top of a level Chris had just set. So `matter._command`
  gives each bulb one command at a time, in the order asked, and a command
  waits for the one before it to be answered, up to 15 seconds after it was
  sent (`LATE_S`). A bulb that is off the air makes its own changes slow.
  It holds no other bulb up.

**Pairing a bulb** (once for each bulb, `tools/matter_pair.py` on the Mini):

1. Its number is on its Matter page in the Govee app (the bulb's page, the
   gear, Matter). The number never changes.
2. Switch the lamp off and on at its switch. For about 15 minutes after
   that the bulb says on the Wi-Fi that it can be paired. Without this step
   the pairing finds nothing.
3. `tools/matter_pair.py --pair <number>`. It takes about 15 seconds. Which
   lamp bulb it is, is read from the bulb's Wi-Fi address.

The Arch lamp is cloud only, so in a show it takes one colour of the
picture about every 8 seconds.

## A show is a program inside each bulb

Chris called seven ways of feeding the lamps jagged. On 2026-10-12 he
watched the six bulbs play Ocean from a small program stored in each bulb
and said: "it looks good". It is the first lamp motion he accepted. So a
lamp bulb in a show is not fed colours. It gets a program and plays it by
itself.

**Why a feed of colours cannot glide.** Filmed with a spare iPhone at 60
frames a second:

- **The bulb draws a small colour change at once, as one step.** It never
  smooths it.
- **Over Matter the light changes about 5 times a second.** Over Bluetooth
  it changes up to 15 times a second, at uneven moments, with holds of up
  to half a second. The bulb answers every colour, so its answers do not
  show what it draws.
- **The bulb's own program is fine-grained.** It moves the light one level
  at a time, about 36 times a second. No radio is needed while it plays.

**What a program is.** Read from Govee's public list of this bulb's scenes
(`https://app2.govee.com/appsku/v1/light-effect-libraries?sku=H600B`):

- **A loop of steps.** `93`, the number of steps, then 8 bytes a step:
  `ff SPEED LEVEL HOLD 00 R G B`. The bulb fades to each step's colour in
  turn and starts again. The shows use 12 steps at most, as Govee's own
  scenes do.
- **A step's speed is the speed at which the bulb leaves that step.**
- **The bulb counts in ticks.** A tick is 27.06 ms while a quick Bluetooth
  link is held to the bulb, and about 26.4 ms with no link (the radio
  takes some of the bulb's time).
- **Speed `e9` moves one level each tick.** Below it, one level every
  (`ea` - speed) ticks: `e8` is 2 ticks, `e6` is 4. Above it, more levels
  in one tick: `ea` 2, `eb` 3, `ec` 4. Above `f2` a fade is a flash: three
  places refuse it (`lampprog.check`, `Fault` in `lampble.cs`, and the
  compiler never writes one).
- **How long a way takes.** A way of N levels at K ticks a level takes
  (N + 1) x K + 1 ticks. A fast way at n levels a tick takes N / n ticks,
  rounded up, plus 2. This fits every loop that was filmed within a fifth
  of a tick (`_ticks` in `homectl/lampprog.py`).
- **Red, green and blue each move by themselves** until they are there. A
  way lasts as long as its biggest change.
- **A program's numbers are plain light. A plain colour's numbers are
  not.** The same light: plain 32, 64, 96, 128, 160, 192, 224, 255 is
  program level 13, 24, 36, 63, 98, 141, 192, 255. Measured on green with
  blue full. Red and blue are taken to be the same.

**How a show becomes a program** (`homectl/lampprog.py`):

- **The row of colours, out and back, is one loop.** At speed 1 a loop is
  38 seconds. At 4x it is 9.5 seconds, at 0.25x it is 152.
- **`compile_show` puts points on the row**: the show's own colours, then
  more points on the longest ways. It gives each way the speed that fits
  the loop's time.
- **The loop's real time is what the bulb's ticks make it**
  (`Program.loop_ms`). The strip behind the TV takes its colours from the
  same program (`_Run._scored`), so the strip and the bulbs agree.
- **A bulb lower in the lamp is later in the loop.** The middle bulb is a
  tenth of the loop behind the top bulb, and the bottom bulb a fifth
  (`wallshow._rows`).

**How a program reaches a bulb.** Over Bluetooth from the living room PC
(the P3), sealed like every command (see "Bluetooth to the lamp bulbs"):

- **In packets of 17 bytes.** The data is `01`, the number of packets,
  `01`, then the program. The packets are `a3 00 ...`, `a3 01 ...` and the
  last one `a3 ff ...`.
- **That third byte must be `01`.** With `02`, which open tools use for
  light strips, the bulb restarted itself.
- **The bulb answers only the last packet.** No answer means a packet was
  lost and the bulb holds a damaged program. Every packet goes again, five
  times at most. A damaged program is never started: one made two bulbs
  flicker for a minute.
- **A program that arrives does not disturb the one that plays.** The new
  one starts at the start packet (`33 05 04 96 04`) and not before.
- **A start jumps to the first step at once.**

**How six bulbs move as one.**

- **A bulb joins in two steps.** First it gets the loop written from the
  colour it should show at that moment, and one start. So it joins
  anywhere in the loop with no jump. That loop is one step longer than
  the show's loop, so it must not go on. While it plays, the bulb gets the
  show's loop, with a start at the moment the bulb comes to the loop's
  first colour (`Player._lines` in `homectl/lampble.py`).
- **The PC starts each bulb again at every round.** A bulb's own clock
  runs a little fast or slow: two bulbs were 0.18 seconds apart after five
  and a half minutes. At the loop's end the bulb stands on the first
  colour for two ticks or more, so a start at that moment is not seen.
- **Each start is a moment on the PC's clock.** The Mini learns how far
  the PC's clock is from its own from each answer, and names every moment
  in the PC's time.
- **Filmed, Ocean at 4x on all six:** each bulb's loop was 10.01 seconds
  against a planned 10.012. Every start was 1 to 5 ms late. No hop showed
  at any round's start: the biggest change in one frame there was 0.9 to
  1.9 camera units, the same as anywhere else in the loop.
- **Each bulb joins as soon as its own link is up.** A new link takes 2
  to 7 seconds, and no bulb waits for another.
- **A bulb starts at the moment it is asked to, on the next whole level.**
  It then runs ahead of the plan by less than one level. A bulb that
  waited for the plan moved on in its old program and jumped back.

**What the show does around it** (`_Run` in `homectl/wallshow.py`):

- **At the start** the lamp bulbs are handed to a `Player`, which holds
  them through the PC (`_programs`). Each bulb is switched on and set to
  100 percent the usual way: a program plays at the level the bulb has.
- **A bulb the PC cannot reach is fed over Matter**, the old way
  (`_feed`). So is every bulb when the PC is off, has no sender, or the
  room is pretend. The Mini asks a PC with no sender again after ten
  minutes.
- **A new speed** is a new program, from the place in the loop where each
  bulb is. It is written 0.3 seconds after his finger rests on the Speed
  bar and starts 1.2 seconds ahead, on all bulbs at one moment.
- **A bulb he sets by hand leaves the show.** Before his change goes out,
  the bulb gets one plain colour over Bluetooth, which ends its program,
  and its sender ends (`Player.freeze`).
- **A bulb somebody else set is theirs.** The sender asks the bulb what it
  shows every second and a half. A bulb that no longer plays its program
  gets no more starts ("taken").
- **Matter and a program.** A level sent over Matter keeps the program
  playing at the new level. A colour sent over Matter ends it.
- **At the end** each bulb gets its look's colour over Bluetooth, which
  ends the program whatever Matter does next, and then the usual restore.
- **A server that starts and finds a show on the wall** tells the PC to
  let every lamp bulb go (`lampble.let_go`) before it puts the room back.
- **A sender with nothing to do for two minutes ends by itself**, so a
  bulb is never held by a show that is gone.

**The pieces.**

- **On the Mini:** `homectl/lampprog.py` (the program, plain arithmetic),
  `homectl/lampble.py` (the `Player` and the door to the PC),
  `Gateway.lampble` in `homectl/livingroom_gateway.py`.
- **On the P3:** `POST /api/lampble` in `livingroom/server.mjs`, for the
  Mini's gateway key only. `livingroom/lampble.mjs` checks each line and
  runs one `lampble/lampble.exe ADDRESS` for each bulb.
  `livingroom/lampble/lampble.cs` is that program. Its commands are listed
  at its top.
- **A push does not deliver the P3's part.** That is Chris's step: copy
  `livingroom/lampble.mjs`, `server.mjs` and the `lampble` folder to the
  P3, then run `lampble\build.ps1` there (it uses the compiler Windows
  has). A P3 without it answers "not found", and the shows play over
  Matter as before. He placed this version on 2026-10-13 at 09:39.

**The bulb drops one sealed packet in 256.** Found 2026-10-13, after one
program in fifty never reached its bulb:

- **A sealed packet that begins with the byte `a5` gets no answer and does
  nothing.** The link is fine: the bulb still answers the next question.
  The proof: harmless questions sealed to begin with each of the 256
  bytes. The bulb answered 255 of them and not `a5`.
- **The first byte comes out of the sealing**, so it is chance, and on one
  link the same packet is lost every time it is sent. A second try does
  not help. A new link does, because it has a new key.
- **A command has empty bytes at its end, and the bulb does not read
  them.** A level, a colour and a start were all taken with one of them
  set. So the sender changes one empty byte until the sealed packet begins
  with another byte (`Sealed` in `lampble.cs`).
- **A program's packets have no empty byte.** The sender lowers one step's
  level from `ff` to `fe` in that packet, or changes a filler byte past
  the program's end (`Dodge`). A test build that changed half of all
  packets this way: 24 programs, each taken at the first try.

**Tried on the real lamps, 2026-10-13** (the real builder, player and
sender, through a staging copy on the P3):

- **240 joins in a row, each over a new link: every program was taken.**
  Before the `a5` fix about one join in 25 failed.
- **Ocean at 4x, then 1x, then 2x, then the stop:** every bulb took each
  new program and started within 5 ms of its moment. Asked what it showed,
  each bulb said "a program" during the show and its own look after the
  stop, colour and level, on 6 of 6.
- **The whole chain, filmed (09:42 and 09:49):** a copy of the code on
  the Mini, the Mini's own key, and the P3's live server. Ocean at 4x,
  then 1x, then 4x, then the stop. All six bulbs played 5 to 11 seconds
  after the start. No hop at either speed change: the biggest change in
  one frame there was 1.3 to 2.1 camera units, the same as inside the
  loop. Two programs had a packet changed to dodge `a5`, and both were
  taken at the first try. All six looks came back, by camera and by each
  bulb's own answer.
- **The strip moved with the lamps.** Its top led the top bulbs by about
  half a second, which is what its height on the wall says. The right
  lamp's bulbs were within 0.03 seconds of the left lamp's (the top pair
  reads 0.06 to 0.13 apart in every film, old and new).
- **Lava, 14:21, not filmed** (the spare phone faced the bedroom that
  afternoon, so there was no camera on the lamps). Lava from nothing, then
  Ocean, then Lava again, then the stop, at 4x, from a copy on the Mini.
  All six bulbs played 6 to 12 seconds after the start. By the moments the
  P3 really started each bulb, the middle bulb was 0.10 of the loop ahead
  of the top bulb and the bottom bulb 0.21, and the right lamp was 0.50 of
  the loop from the left one: the plan, within 0.002 of the loop (20 ms).
  Ocean after it was back to the flow down with both lamps alike. No
  packet was lost, and all six looks came back by each bulb's own answer.
  How the light looks is not measured: at 4x Lava's biggest step in one
  tick is the same size as Ocean's, by the numbers only.
- **Lava on the live server, 14:38.** All six bulbs played their program
  6 to 10 seconds after the start, each one's place in the loop as planned
  (read from the P3's lines, with nothing sent to a sender).
- **Halo, Tide and Northern lights on the live server, 19:46, not
  filmed.** He said "put it on my phone", so they were pushed first and
  played after, each for half a minute at 4x, one after the other. All six
  bulbs took their program 6 to 7 seconds after the first ask and 3
  seconds after each change of show. By the moments the P3 really started
  each bulb, every bulb's place in the loop was the plan within 0.009 of
  the loop (under a tenth of a second): Halo a quarter turn up the left
  lamp and a quarter down the right one, Tide the right lamp 0.45 of the
  loop behind the left. In Northern lights the six bulbs play three
  programs, and all six had the same round, 9.579 seconds. No trouble
  line from any sender, and all six looks came back by each bulb's own
  answer. How the light looks is his to say.

**Traps.**

- **A second ask in a show's first ten seconds once cost every bulb that
  had no link yet.** On 2026-10-13 a show was tapped twice, five seconds
  apart: five bulbs of six went to the Matter feed for the whole show. The
  player ended its wait for the links when the new ask came, and gave the
  waiting bulbs up. It now goes on waiting (`Player._run`). The same for a
  bulb that still takes the program before: it gets the new one when it
  has said so. A show that looks jagged on some bulbs: read
  `GET /wallshow`. A bulb that is not under `program` is on the Matter
  feed, and a stop and a new start links it again.
- **A link that took a moment over 10 seconds cost its bulb the show.**
  On 2026-10-13, after a deploy, five bulbs linked in 6 to 8 seconds and
  the left lamp's middle bulb in about 10.3. The player gave up on a link
  at 10 seconds, so that bulb was fed over Matter (jagged) for the whole
  show, and its sender was told to end just as its link came up ("up",
  "fast Success", "end"). The limit is 30 seconds now (`LINK_WAIT_S`). A
  bulb that no link reaches still says "gone" after four tries.
- **Do not tell a sender anything by hand while a show may be playing.**
  A "quit" from a test ended the six links of a show Chris had started 25
  seconds before, and his show fell back to the Matter feed. Ask the live
  server first (`GET /wallshow`), right before, and only read
  (`tell({}, mark)`) while a show plays.
- **Two commands closer than 47 ms: the bulb drops one.** The sender keeps
  that gap (`Gap`), except before a start, whose moment is the point.
- **A new program ends the starts of the one before.** One more of them
  would begin the new program at the old one's moment.
- **A white sent over Bluetooth leaves Matter's numbers on the last
  colour.** A show that starts next reads that bulb's look as a colour and
  puts the wrong look back: two bulbs came back blue after a trial that
  had set them white over Bluetooth alone. A show's own stop is followed
  by the Matter restore, which puts the numbers right. A tool that sets a
  white over Bluetooth must set it over Matter too.
- **A "quit" once threw away the colour and level sent just before it.**
  One bulb played on after the show and three kept the show's level. A
  bulb that leaves now loses only the show's own lines.
- **`ssh p3` runs PowerShell, and a program started that way gets no later
  input lines.** Node on the P3 does. Drive the sender through Node.
- **An ssh that is killed leaves `lampble.exe` on the P3**, still holding
  its link. `ssh p3 'taskkill /im lampble.exe /f'`.
- **A second link made inside the same program is unsure.** A new program
  links every time.
- **A link's key is not random.** Two bulbs linked in the same second got
  the same key. No second key can be had on one link.

**Not known yet.** Whether level `fe` changes a loop's time by a tick
(the camera was down when it was to be filmed). A program longer than 12
steps. The red and blue light tables. Speeds below `e6`. The slowest
shows by camera: at 0.25x a level can stand for a second or more.

## Bluetooth to the lamp bulbs

The link under the programs. Chris asked for the first trial on
2026-10-12: "try the bluetooth commands".

- **The P3 reaches all six bulbs.** It sits beside the lamps and has a
  Bluetooth radio. A bulb's Bluetooth name is `GVH600B` and four
  characters, and its address is its Govee id without the first two bytes,
  plus 2 (id `1B:EA:68:EE:8F:18:90:C4` is address `68:EE:8F:18:90:C6`,
  `lampble.address`).
- **The bulb takes no plain command.** Govee's old commands are accepted
  by the link and change nothing. Each link starts with a start-up
  exchange that gives a key for that link, and every command is sealed
  with the key: the first 16 bytes through AES, the last 4 through RC4.
  The way was worked out by others (github.com/bartekpacia/govee,
  openHAB's Govee binding).
- **The commands** (20 bytes, the last is the XOR of the rest, then
  sealed): a colour is `33 05 0d R G B`, a level is `33 04` and a percent,
  a white is `33 05 0d ff ff ff` and the kelvin in two bytes. `aa 05 01`
  asks what the bulb shows (`04 96 04` while a program plays), `aa 04` the
  level, `aa 01` the power.
- **One link a bulb.** The Govee app cannot reach a bulb by Bluetooth
  while the P3 holds it.
- **A link that says nothing for a few seconds is dropped.** The sender's
  question every second and a half holds it.
- **The link has turns.** Windows gives a link a turn every 45 ms. The
  sender asks for a quick link (15 ms, `fast`), and a start is then 1 to
  5 ms late.
- **A change over Bluetooth shows everywhere.** The bulb's Matter numbers
  and Govee's cloud follow it. Govee's cloud falls behind a fast stream.
- **The Bluetooth read is the light itself.** A bulb once held the right
  Matter numbers and the wrong light. The Bluetooth read showed the wrong
  light at once.
- **A Mac cannot do this from a shell.** macOS gives a shell no Bluetooth.
  PowerShell alone cannot either: it cannot hear a bulb's answers.

**The feeds that were tried first, and his words.** A colour 25 times a
second by the PC's clock: "still a bit jagged" (19:58). One colour at each
turn of the link, on a picture paced for the eye, beside the first feed:
"they look the same smoothness" (20:20). A quick link with fewer holds, 17
to 20 colours a second by the bulb's answers: "still looks kinda the same"
(21:03). The camera then showed why (see "Why a feed of colours cannot
glide" above). The feed tool (`tools/lamp_ble/`) is gone from the repo.

## The Lamps screen

The phone's Lights tab shows a card named Lamps in the living room. It opens
a full screen for the two floor lamps (`web/remote.js`, "the Lamps screen").

- **The picture.** Both lamps as they stand, the TV between them. A lamp is
  drawn as one shade in the colours its three bulbs wear, with each bulb's
  brightness written on it. The picture stays in view while the controls
  under it scroll.
- **Picking.** A tap on a bulb picks it. Two rows under the picture pick the
  same way: Both, Left or Right, and All, Top, Middle or Bottom. Both lamps
  are picked at first, so one move keeps them alike.
- **The controls set what is picked.** A power button. A brightness bar. A
  colour pad: across is the colour, down is how pale it is, so any colour is
  one touch. A bar for any white. The eight gradients, which always take a
  whole lamp.
- **One name for each pick.** A change goes to the Mini as one request:
  "the lamps", "Left lamp", "Left lamp top", or "lamp top" for the top bulb
  of both lamps (`lamps.members`). So a drag is one request at a time, and
  the bulbs follow the finger.
- **A bar waits before it sends.** The brightness bar and the white bar send
  only after a sideways move or a tap. A thumb that scrolls the screen past
  them changes nothing. The colour pad sends at the first touch.
- **Its style names start with `lp-`.** The first build named the colour pad
  `pad`, which is the TV touchpad's name, and the touchpad took its size and
  its rainbow. `tools/remote_rpa.mjs` caught it before a push, and a test
  now holds the rule.

## The Lamps menu on the TV

The living room TV's lights page shows the two lamps as one card, first in
the list. The card's button, "Every bulb", opens the Lamps menu over the
list. Chris, 2026-10-11, on the design in `design/tv-lamps/`: "this should be
in lights for the living room as an expanded menu". So it is not a screen of
its own and it has no tile on the home row.

- **Every control is a button.** A remote press cannot be held, so nothing is
  dragged. Brightness is ten steps with a 5% step at each end. Colour is 36
  buttons: across is the colour, down is how pale. White is six buttons.
- **Picking.** The menu opens with both lamps picked. OK on a bulb picks that
  bulb alone, OK on another adds it, OK on a picked one lets it go. Left
  lamp, Both lamps and Right lamp start the picking over.
- **A gradient is for a whole lamp.** Every lamp with a bulb picked takes it,
  white at the bottom.
- **Mine** is the row of saved themes ("Themes for the lamps", below).
- **Save as look** keeps the living room as it is now. The TV has no
  keyboard, so the Mini names it: "Lamps", then "Lamps 2". The phone can
  give it a better name. The look joins the row of looks on the lights page.
- **No row of light shows.** He said no to one here. The shows stay on the
  phone.
- **Back closes the menu**, then leaves the lights page. The arrows stay in
  the menu: at its edge a press stays where it is.
- **The picture changes at once and the lamps follow.** A press travels from
  the P3 to the Mini over a new ssh link, then to the bulb. Presses wait in
  a line, one request at a time, and a newer value for the same bulbs takes
  the place of one that has not left. That time is not measured on the real
  P3 yet. If it is slow, the fix is one link kept open, not faster presses.
- **The names it may send are a closed list**, held on both machines
  (`livingroom/lights.mjs`, `livingroom/bridge/lights_bridge.py`): the six
  bulbs, the two lamps, "the lamps", and "lamp top", "lamp middle", "lamp
  bottom". Bulbs with no name in common go as a list, and the Mini's helper
  sets the bulbs side by side (each bulb's own level and colour still go one
  after the other).
- **Its style names start with `lm-`**, for the reason the phone's start
  with `lp-`.
- **A push does not put it on the TV.** The Mini's helper is a file copied by
  hand to `~/.local/lib/jarvis-livingroom/lights_bridge.py`, and the P3's
  files are copied by Chris. Until both are done, the TV shows three lights
  and no Lamps card. An old helper with new P3 files is safe: the page gets
  no `lamps` list and draws no card.

`livingroom/test/lamps-menu.test.mjs` presses the menu in a real Chrome with
the remote's own keys and a pretend room.

## Themes for the lamps

Chris, 2026-10-11: "add the ability to save presets as themes too". A theme
is what the six bulbs wear, kept by name (`homectl/lampthemes.py`).

- **A theme holds the two lamps only.** His choice. Putting one on leaves the
  TV strip, the Arch lamp and the plug as they are. A look sets the whole
  room, and "Save as look" still does that.
- **The Mine row.** It is under the gradients in the TV's Lamps menu and on
  the phone's Lamps screen. A tile is drawn in what the two lamps wore, left
  half the left lamp. One press puts the theme on. The last tile saves what
  the lamps wear now.
- **A name from a short list.** The TV has no keyboard, so Save shows eight
  names: Cozy, Focus, Night, Party, Movie, Morning, Dinner, Chill. A name
  that is taken says "Replace". The phone shows the same names and a field
  for his own.
- **Delete is on the phone.** Edit on the Mine row turns a tap into a delete.
  The TV does not delete. Rename is not built: save under the new name and
  delete the old one.
- **Twelve at most.** The row on the TV holds that many.
- **Lamps that are off are not saved.** A bulb that does not answer is left
  out of the theme, never written down as off.
- **Where they are kept.** `var/lamp_themes.json` on the Mini. `var/` is not
  in git, so a push does not carry them. A dev run writes
  `var/lamp_themes.dev.json`.
- **The TV reads them with the room.** The Mini's helper sends the themes in
  the same answer as the lights, so the menu opens no second link.

## The room wears the screensaver

Chris, 2026-10-15, about the thirteen gradient and shape screensavers (51 to
63): "yes build 1 and 2". While one of them is on a TV:

- **The lamps play the screensaver's colours.** Each of these screensavers
  names five colours (`lights` in `design/screensavers/themes.js`). The lamps
  play them as a show, top bulb to bottom, from a program inside each bulb,
  like any show (`homectl/themelights.py`). They do not follow the picture
  frame by frame: fed live colours, a bulb moves in steps he called jagged.
- **The strip behind the TV copies the picture.** The screensaver draws its
  picture once more in small squares at the edge, next to each piece of the
  strip, and sends those colours 30 times a second (`edge` in
  `design/screensavers/frame.js`). They arrive 0.4 seconds late on purpose:
  the TV takes that long to show a picture. Light pill lends the pill itself
  (its edges are black), and Laser fan the brightest beam on the way in from
  each edge, as in the preview he picked from.
- **Bedroom:** the TV page sends the colours to the Mini, and the show puts
  them on the strip (`wallshow.screen_frame`), gliding over a second.
- **Living room:** the PC there says what its screensaver shows through the
  lights bridge (action `standby`), once on a change and once a minute. While
  the Mini says the room follows, the PC streams the strip itself through its
  light sync helper, and the Mini's show leaves the strip out.
- **When it does nothing:** no light in the room is on (the lamps' plug does
  not count), a show he started is playing, or he set a light by hand in the
  last 15 minutes. The room goes back to how it was when the screensaver goes.
- **A lamp bulb the PC cannot reach keeps its own look.** A show he taps still
  falls back to the live feed over Matter. A screensaver's show does not: he
  did not ask for it, and the live feed is the jagged one. On 2026-10-15 at
  20:16 every Bluetooth link to the six bulbs failed ("gone" from all six
  senders, Bluetooth on the PC reading OK, no system event), so the living
  room theme played the strip and the floor lamp only. The bulbs were
  advertising, and the same sender run by hand linked in 2.5 s, from ssh and
  from the desktop session alike. Turning the PC's Bluetooth adapter off and
  on (Chris said yes, 20:41) fixed it: senders started by the server linked
  again a minute later, and all six bulbs took their programs. Wait a minute
  after the adapter comes back before testing: a read 10 s after failed. The
  adapter also holds his Air75 keyboard and headphones, so ask first.
  Since 2026-12-31 the sender cures this by itself: after a failed try it
  listens for the bulb and tries again, and it says why the try failed
  ("retry heard after ..."). 24 links of 24 came up that night, 13 of them
  on a retry. The adapter reset is the last resort.
- **Read it, do not guess:** `GET /wallshow` lists `screen` (strips wearing
  the TV's picture), `left_out` (the strip the PC drives), `program` (bulbs on
  their own program) and `yielded` (bulbs given back). The PC's strip helper
  answers `http://127.0.0.1:18142/api/strip/status` on the PC.
- **Check it without a room:** `node tools/theme_strip_check.mjs` (add
  `--webkit` for the bedroom's engine) compares the colours each screensaver
  sends with the pixels it drew.

## The strip copies a video

Chris, 2026-10-24: "Is it possible to have a similar effect as like the
Govee strips that mimic the color on the screen?", then "yes build the first
one" (read the video inside the TV app, no new hardware). The strips already
copied what Jarvis draws itself (the section above, and light sync). This
copies a video on any site, in both rooms. The living room's way is at the
end of this section.

- **One switch for each room:** "Video sync" on the phone's Lights tab, under
  the shows. It is off until he turns it on (`var/videosync.json`). On turns
  the strip on if it was off.
- **How the picture is read.** While the switch is on and an app is open, the
  bedroom TV app runs `tvos/videosync.js` inside the page about 20 times a
  second, in a script world of its own that the site cannot see
  (`BurseStage/Sources/BurseStage/VideoSync.swift`). It shrinks the frame on
  screen to a small picture, about 64 by 36, and averages the stretch of
  picture nearest each piece of the strip. The video is read as if it filled
  the screen, so the top of the picture lights the top of the wall. Black bars
  inside a wide film are left out. Colours are made a little stronger, glide
  over a tenth of a second, and trail the screen by `lead_s`, as the
  screensaver's do.
- **Which video:** the biggest one with a picture that covers a sixth of the
  window or more. A muted preview in a corner is not it.
- **What it costs:** 5 to 7 ms of the page's time for each read on the
  laptop, 20 reads a second (`tools/panel_probe/videosync.json` on a real
  YouTube video). Reading the pixels back is 3 ms of that. No frame of the
  video was dropped, and the film kept time. The size of the small picture
  hardly matters, but the canvas's `'low'` smoothing saves 1 to 2 ms over
  `'medium'`. The Mini's number is `ms` under `videosync` in the TV app's
  `status.json`. How often to read is `EVERY_S` in `homectl/videosync.py`,
  so a slower pace needs no rebuild.
- **Where the colours go** (`homectl/videosync.py`): with a light show
  playing, through the show, which keeps the lamps, the bars and the bulb and
  puts the video on the strip (`wallshow.screen_frame` with `theme_only`
  False). With none, straight to the strip (`strip.SYNC`). A show he starts
  mid-video takes the strip's stream with no stop packet (`strip.SYNC.let_go`):
  a stop would end the show's stream too.
- **When it does nothing:** the switch is off; the strip is off (a video
  never turns it on); the TV is off or shows another input (asked over adb at
  most every 30 seconds); or the film locks its picture. Netflix, HBO Max,
  Disney+ and Apple TV use DRM, and a page reads their picture as black, so
  the phone says "This app locks its picture" and the strip keeps its look. A
  video from another site with no permission to be read says so too.
- **The video stops or closes:** the frames stop, and the strip has its own
  look back within two seconds.
- **Read it:** `GET /videosync?room=bedroom` (the switch, what the TV app last
  found, and the phone's line); `GET /tvos/api/strip/status` (the stream);
  `videosync` in the TV app's `status.json` (its last state, the cost of a
  read, frames sent); the TV app's log says when it starts and stops reading
  and why a read failed.
- **Checks:** `livingroom/test/videosync.test.mjs` (the script, on pretend
  pictures), `tests/test_the_strip_follows_the_video.py` (the room), and
  `tools/remote_real.py` (the real TV app reads a test film and the pretend
  strip gets twelve different colours).
- **Not built:** the Ultra scroll feeds, which have web views (and in the
  living room, windows) of their own.

### The living room

Built 2026-10-24. The living room PC plays the apps in Chrome, so it reads
the video and streams the strip itself. The colours never go to the Mini.

- **The same script, the same switch.** "Video sync" on the phone's Lights
  tab, with the living room picked, is the living room's switch
  (`var/videosync.json` on the Mini). The PC runs `tvos/videosync.js` in
  the tab in front about 20 times a second, in a script world of its own
  (`Page.createIsolatedWorld`, `browser.mjs` `videoRead`). The site cannot
  see it. Each frame worth sending goes to the light sync helper
  (`lightsync.mjs`, 127.0.0.1:18142) with `wake: false`, and the helper
  streams the strip. Nothing runs on the home page or over Ultra scroll.
- **The Mini tells the PC, every 2 seconds, through the gateway**
  (`POST /api/videosync`, the Mini's key only): read or not, send or not.
  That is one request on the home Wi-Fi. The other way, the PC asking the
  Mini through the lights bridge as the screensaver's strip does, costs an
  SSH login each time and would only notice the switch once a minute. The
  PC answers what the script found (`playing`, `none`, `protected`), and
  whether an app is open. The phone's line comes from that answer.
- **The PC sends only when the Mini says so.** The Mini says send while
  an app is open, the strip is on (read every 10 seconds), Chris has not
  set the strip by hand since it began, no light show plays there, and the
  TV answers, is lit and shows the PC (`livingtv.status()`, at most every
  30 seconds, and only while an app is open). Otherwise the PC reads once
  a second, only to say what plays.
- **A plan the Mini stops saying is over in 20 seconds,** so a Mini that
  restarts never leaves the strip streaming. At its start the Mini tells
  the PC again if the switch is on (`videosync.start()`).
- **A light show keeps the strip, and the PC stops first.** In the
  bedroom the show wears the video. Here the frames are on the PC and the
  show runs on the Mini, so the show keeps its own colours and the phone
  says "A light show has the strip." Before a show starts the strip's
  stream, it calls `wallshow.before_strip`. Video sync then tells the PC to
  stop and waits for the answer. The PC sends its stop packet before it
  answers, after any frame still on its way. Two seconds later, that stop
  would end the show's stream too.
- **One sender on the PC.** The screensaver's strip (`ThemeStrip`) runs on
  the home page and video sync never does. While a video was sent in the
  last 2.5 seconds, the screensaver's frames are not passed on. The Mini's
  `strip-off` stops the video's stream too.
- **Read it:** `GET /videosync?room=living%20room` (the switch, what the PC
  found, the phone's line). The answer of `POST /api/videosync` on the PC
  has `state`, `app`, `ms` (a read's cost) and `sent` (frames).
- **Checks:** `tests/test_the_strip_follows_the_video.py` (the Mini's
  side), `livingroom/test/videosync-pc.test.mjs` (the PC's side, and a real
  Chrome that reads a test film, then a Clear Key film as `protected`), and
  `tools/videosync_living.py` (the whole chain on the laptop: the phone's
  calls, the Mini, the gateway, a real PC server and Chrome, and a pretend
  strip).
- **The PC's files do not arrive with a push.** It needs `server.mjs`,
  `browser.mjs`, `lightsync.mjs` and the new `videosync.mjs` in
  `C:\Users\Public\JarvisLivingRoom`, `tvos/videosync.js` in its
  `public\`, and `lightsync.mjs` in `C:\Users\Public\JarvisLightSync\livingroom`,
  then a restart of the server. Until then the phone shows no switch for
  the living room.


## Super themes: a bulb flashes when the screen does

Chris, 2026-10-23: "design a few super themes for the living room that
utilize the lights and moves/flashes maybe one light in each lamp next to the
tv everytime something moves". He picked from moving previews
(claude.ai/artifact/WyMnTZKNUREbJVK6aox4u6): "build 1, 4, 5, 7 and 11".
Three of those have lamps that join in (`homectl/themebeats.py`):

- **Bounce (64):** a ball bounces round the screen and takes a new colour at
  every wall. When it hits a side, the bulb at that height in the lamp on
  that side flashes the new colour. Each bulb flashes once in the 24 s round.
- **Laser spin (65):** two beams turn once in 10 s from the middle of the
  screen. A bulb flashes pink as the pink beam points past it, and cyan
  half a turn later. Light runs up one lamp, over the TV and down the other.
- **Orbit (66):** three moons circle a planet, one at each bulb height. A
  bulb glows in its moon's colour as the moon swings out to its side. The
  moons take 9, 12 and 7.2 s.

How it works:

- **A flash is a start.** A bulb plays a round (`lampprog.compile_keys`)
  whose first step is the flash colour, then a fade back to the lamp's dim
  colour, then a hold. The PC starts the round again on every beat, and a
  start jumps to the first step at once. That is the only way a program
  bulb changes faster than a fade. A second flash in one round (Laser
  spin's cyan) is a fade up at the quickest speed a program may have
  (`FLASH`, about 0.7 s for a whole change), timed to peak as the beam
  passes. So pink snaps on and cyan swells on.
- **The round is cut, not played out.** Its hold lasts past the beat
  (`HOLD_AFTER_S`), so the bulb never fades back into the flash by itself.
  A missed beat shows as a slow fade into the flash, never as a stuck bulb.
- **The beat is on the PC's own clock.** A bulb's round starts at whole
  rounds counted from 1970, plus its own offset (`Player._wall_lines`). The
  theme's page runs in Chrome on the same PC and draws at the second of the
  hour (`Date.now() % 3600000`). Every round divides an hour. So the screen
  and the bulbs agree with no message between them, and the Speed bar does
  not change them.
- **A bulb that joins** first wears the dim colour, then waits for its first
  beat (up to one round). A bulb that plays already gets the new program
  and the same beat, so nothing is seen.
- **Only the lamp bulbs flash.** The strip still copies the screen (it
  flashes with the picture by itself), and every other light wears the
  theme's row of colours, as in any theme.
- **The bedroom plays the picture only.** It has no lamp bulbs, so its
  lights wear the row.
- **Two places hold the numbers:** the shader in `tools/glow_themes.json`
  and `homectl/themebeats.py`. `node tools/super_theme_check.mjs` freezes
  each theme at every flash in a hidden Chrome and looks for the ball, the
  beam or the moon at that bulb's side. Change a number in one place and
  the check fails until the other agrees.
- **Not seen on the real lamps yet.** No camera faces the living room. How
  late the TV shows a picture and how late a start reaches a bulb are each
  a few hundredths of a second, and were not measured.

### Clouds: a colour starts at one lamp and ends at the other

Chris, 2026-10-24, from his own picture of pastel clouds: "make the clouds a
variety of similar colors but with enough contrast and similarity move
across the screen with the colors starting at the lamp and ending at the
other, utilize the govee strip as well". He saw it first as a moving
preview (claude.ai/artifact/5yoCCA2PPpmycdQp5zQVQn).

- **Three rows of clouds drift right** (Clouds, 69): high clouds in cool
  pastels, middle ones warm (yellow to orange, pink to coral), low ones
  lilac and blush. Each row has its own pace (0.032, 0.045 and 0.06 screen
  heights a second) and comes round after 120, 90 and 72 s, each of which
  divides an hour. The three never line up the same way for 6 minutes.
- **Each bulb height follows one row.** The top bulb wears the high
  clouds, the bottom bulb the low ones. A bulb wears the cloud passing its
  lamp: the cloud's own colour on its right edge, then on its left edge,
  and blue sky in a gap. It glides from cloud to cloud and never flashes.
- **A lamp stands 0.35 screen heights beyond the screen's edge.** So the
  left lamp takes a cloud's colour a few seconds before the cloud comes on
  screen, and the right lamp after it leaves. The right lamp plays the left
  lamp's round, late by the time the row takes to drift from one lamp to
  the other (77, 55 and 41 s).
- **The strip's top run looks a third of the way down** (`Frame.edgeTop`
  in `design/screensavers/frame.js`), because the top of the picture is
  plain sky. The clouds cross the top of the strip too. The sides and the
  bottom wear the edge, as in every theme.
- **One list of clouds:** `data/clouds.json`. `tools/glow_themes.py`
  writes it into the shader (where the shader says `#CLOUDS`), and
  `homectl/themebeats.py` reads it for the bulbs. The pace, the places and
  the colours cannot disagree. The motion (a row moves `speed` times the
  second of the hour) is written in both, and `node
  tools/super_theme_check.mjs` looks at the screen as each cloud passes
  the middle: the colour there must be the cloud's.
- **Change a cloud:** edit `data/clouds.json`, run `python3
  tools/glow_themes.py`, then the tests
  (`tests/test_the_lamps_wear_the_clouds.py`) and the check. A row may
  hold four clouds at most, and each bulb's round must stay within 12
  steps: the tests say when it does not.

### Skyspace: the TV is the sky, the lamps are the room

Chris, 2026-10-26, from a page of eight moving previews of the wall
(claude.ai/artifact/6pAm3DzR2F9dn85jfDApvh): "sky space is fine". It
follows James Turrell's sky rooms, where hidden lights colour a room around
an opening to the sky, and the sky seems to change more than it does.

- **The TV shows one calm sky colour** (Skyspace, 07). A little lighter
  low down, a haze too faint to name, film grain. Nothing else moves.
- **All six bulbs wear the room colour**, a colour that sets the sky off:
  amber round a blue sky, rose round indigo, peach round violet, coral
  round teal, magenta round night, blue round a salmon afterglow. The top
  bulb is a touch lighter. Both lamps alike.
- **A new pair every 100 s**, gliding the whole way into the next, ten
  minutes in all. The longest way (blue to amber) goes round the colour
  wheel through pink, on the TV and on the bulbs, because a straight mix
  is grey in the middle.
- **The strip wears the sky,** as it wears every theme's edge. So the wall
  right round the TV glows sky, and the lamps glow room.
- **It took the place and the number of the first Skyspace** (07, a
  painted pink room with an opening, and a clock bigger than he wants).
  Same idea, done with the real room. Every theme number up to 98 was
  taken, and 99 is the one `tools/board.py` keeps for a picture theme.
- **One list:** `data/skyspace.json`. `tools/glow_themes.py` writes the
  skies into the shader (where it says `#SKYSPACE`), and
  `homectl/themebeats.py` reads the rooms for the bulbs.
- **A bulb joins the round where the clock is.** A super theme's bulb
  waits for its round's next start, which is fine for a 24 s round and
  wrong for a ten minute one. A beat round longer than five minutes
  (`lampble.JOIN_WALL_S`) is joined the way a show's bulb joins its loop:
  it starts at once on the colour of that moment, and from its first start
  on it keeps the PC's beat, less than one level early.
- **Checks:** `tests/test_skyspace_lights_the_room.py`, and `node
  tools/super_theme_check.mjs` looks at the middle of the screen as each
  pair begins (proven to fail when the TV's pace is off).

### Soft knots: every light in both rooms slides through the flower's colours

Chris, 2026-10-26: "give it the color scheme of the flower but like a darker
one, make the background a smooth gradient that is moving and synced up to
all the lights for both rooms". The next day the screen became Puff
flower's own look: "make this the same color and exact style of the rose".
So the TV shows three knots in the flower's ten colours on its pale ground,
and the lights kept the slide. The slide uses six of the flower's colours:
wine, rose, amber, moss, cobalt and indigo.

- **The slide goes from left to right.** A new colour reaches the left lamp
  every 100 s and the right lamp 100 s later. Six colours, ten minutes a
  loop. It is worked out as a gradient across the TV that no screen draws.
  Its front leans, so a top bulb is a few seconds ahead of the bottom one.
- **The lamps wear their edge.** All six bulbs play one round, each started
  when a colour reaches its edge at its height (`themebeats.knot_offset`).
  So a colour leaves the left lamp, passes behind the TV and lands on the
  right lamp 100 s later, and runs down each lamp from the top bulb.
- **Every other light wears the slide too.** This is the first theme that
  does not give the room's other lights its row of colours. The bedroom's
  bulb and light bars have no place on the wall, so they wear the middle of
  the slide (`themebeats.knot_paint`, `wallshow._Run._colour`). The strips
  copy the screen's edge, as for every theme. The Speed bar does not move
  any of it: the lights keep the hour's clock.
- **One list:** `data/knots.json`, read by `homectl/themebeats.py`.
- **Checks:** `tests/test_soft_knots_light_the_room.py`. The screen check
  (`tools/super_theme_check.mjs`) leaves it out: nothing on the screen
  draws the slide now.

### Smear and Sky panes: the lamps wear his moving pictures

Chris, 2026-10-25, with two of his own pictures: "design a few themes
tonight that follow these photos, sync them to the lights". The two themes
(99 Smear, 99 Sky panes) move the picture's own pixels with a shader on the
hour's clock (`design/screensavers/README.md`, "His pictures, moving").

- **Each bulb wears the picture beside it.** The page names where each of
  the six bulbs looks (`data-bulbs`). `node tools/picture_lamps.mjs` asks the
  same shader, in a hidden Chrome, what it draws there every half second of
  the two-minute round, and makes the colour richer, as a bulb shows colour
  and never grey. That track is `data/picture_lamps.json`.
- **A track becomes a round a bulb can hold** (`themebeats.picture_round`):
  the brightest moment and the one furthest from it, then the moment a
  straight fade misses most, again and again, as long as the bulb can play
  it (12 steps, no fade slower than its slowest). A bulb whose picture
  hardly changes holds its one colour in a 10 s round.
- **Sky panes:** the rose and gold light reaches the left lamp about 25 s
  before the right one. **Smear:** the left lamp wears where the streaks
  start, the right lamp catches their tips as they are pulled toward it,
  and the bottom bulbs wear the grass.
- **No flash.** Every bulb glides.

### New Year: the six bulbs are the count

Chris, 2026-12-31: "you should make the lamps countdown for new years".

- **The last minute:** the lit bulbs are the tens of seconds left. All six
  pulse every second, and one goes dark every ten seconds, from the top
  down, left then right. Two are left at 11 seconds.
- **Ten:** all six come back and hit every second.
- **Six to one:** the lit bulbs are the seconds left. The last is the right
  lamp's bottom bulb.
- **Midnight:** all six burst white, then colour, and again every ten
  seconds for ten minutes, with the fireworks on the TV.

Every bulb holds its own script, sent ahead (`homectl/newyear.py`, `lit` and
`parts`). A bulb's last hit and the dark after it are one program, so the
midnight program has seconds to load. A bulb that Bluetooth cannot reach is
fed over Matter: it pulses with the strip and does not count. The Mini links
missing bulbs again until 75 seconds before midnight, and never later.

## The phone's Lights tab is one screen

He called the tab "way too crowded" (2026-10-11) and picked layout A from
three wireframes.

- **Looks are one row and shows are one row.** Each slides sideways. The
  Speed bar sits under the shows (2026-10-12).
- **The lamps are the Lamps card.** They are not rows in the list as well.
- **A light's colour is behind a tap.** A tap on a row opens a sheet with its
  colour bar, white bar and swatches. A slide on the row is still brightness,
  and the bulb button is still power.
- **The sheet opens on the click, not when the finger lifts.** Opened on the
  lift, the sheet took that same tap's click on its shade and closed at once.
  A mouse did not show it. `tools/remote_rpa.mjs` taps with a finger and did.
- **The list waits while a finger is on a row.** The rows are drawn again on
  every read of the room, and a row swapped under a finger loses the tap.

## Effects on the lamps

The Intercom's effects (confetti, fireworks, hearts, balloons, the sounds,
the chime of a message) play a short light pattern in the room, on the same
beat as the TV (`homectl/fxlights.py`). Since 2026-10-10 the lamp bulbs play
it too, over the Matter link.

A pattern is a list of hits: a colour at full brightness, then a fall to a
glow. A fast light takes every hit and five steps of each fall. A lamp bulb
cannot. One change takes it about 0.4 seconds, so:

- **Each bulb has a feeder of its own.** It sends one change, waits for the
  answer, then sends the next. A bulb that falls behind skips to the newest
  hit.
- **Hits closer than 0.3 seconds are one hit.** A firework's white flash and
  its colour 0.09 seconds later reach a bulb as one hit, in the colour.
- **A fast pattern is dealt out lamp by lamp.** In confetti the left lamp
  takes one hit and the right lamp the next, so the room flashes on every
  beat and each bulb has time to fade.
- **The bulb fades by itself.** After a hit the bulb is sent one change: go
  to a glow over this many seconds.
- **A lamp is one colour at a time.** Its three bulbs take the same hits.
- **The room is put back after every bulb has answered.** A change that
  lands after the old look is back would stay.

The Arch lamp is on Govee's cloud only, so it does not play in an effect.

## Changes glide, they do not jump

Chris, 2026-10-28: make the lights feel premium, in both rooms. Until then
every look, every off and every hand-back after a show was a cut. Good
setups fade every change (Philips Hue 0.4 s, Lutron 0.75 s up and 2.5 s
down). `homectl/fade.py` holds the lengths:

| What changes | How long it glides |
|---|---|
| A look he picks, a lamp theme, a gradient tile | 1 s on, 2.5 s for a light the look puts out |
| All on, All off | 1 s on, 2.5 s off |
| A look the clock picks (08:00, 18:00, 22:00) | 60 s |
| Good night (ctrl+option+X, "good night") | 15 minutes to dark. The Night tile and the room key's hold stay 2.5 s |
| A show, an effect or the video sync gives a light back | 2 s |
| A strip's stream ends | its last picture glides to the look in 1 s, then the stream ends |
| A light set by hand (a colour, a drag, a slider) | no glide: it follows the finger |

How each light glides:
- **The bedroom bulb, the bars and both strips** have no fade of their own.
  A thread sends small steps, about ten a second, from what the light was
  last sent (`lan.last`) to the look. Colours mix round the colour wheel
  (OKLCh), so blue to amber passes through pink, not grey. Two whites glide
  as whites. A dark light comes on at its lowest level already in its new
  colour. Any other command for the light stops the glide (`lan.claim`).
- **A lamp bulb** fades by itself. Its level fades first, and its colour is
  sent once the level has landed (a change sent into another's fade is
  lost, see "The Matter link"). A short fade on a lamp bulb is at most 1 s
  a part, so a look's colour lands within about 2.5 s. A show that takes a
  bulb cancels a colour still to come (`fade.cancel`).
- **The Arch lamp and the plug** still jump: the cloud and a switch have no
  steps fine enough.
- **A glide to off** ends at the lowest level, then off. The level it had is
  kept in `var/fade_resume.json`, and the next "on" with no level gets it
  back.

Not seen on the real lights yet (2026-10-28). Not covered: the living
room strip's own stream from the PC (screensaver and video sync), which
the PC ends itself. A push in the middle of a 15 minute good night leaves
the lights where the glide had reached.

## The plug

One floor lamp is on the TP-Link smart plug ("Living room ikea lamp"). The
plug was that lamp's only switch while it held plain bulbs. A smart bulb with
no power is off the Wi-Fi, and it needs several seconds after the power
returns. So, once the bulbs are in the room:

- Nothing switches the plug off but a press on the plug itself. All off and
  the looks turn the bulbs off and leave the power on.
- Anything that lights a lamp switches the plug on first if it is off, then
  sends the bulbs their look once more after 8 seconds.

On the phone the plug's row reads "Lamp plug" from then on.

## See a show without the room

```
preview_start remote-preview        # or: .venv/bin/python tools/remote_preview.py
http://localhost:18147/room-sim#living     the wall, drawn from what the lights were sent
http://localhost:18147/living-room/        the phone remote: Lights, then a show
```

The simulated room has the six bulbs whether or not the Govee account does.
`wallshow.picture(show, seconds)` gives one moment of a show as plain numbers.

## Where things are

- `data/lamps.json`: the two lamps, the six bulbs, where each sits, each id.
- `homectl/lamps.py`: reads that file. "Left lamp" means three bulbs.
- `homectl/lampthemes.py`: the lamps' saved themes.
- `homectl/wallshow.py`: the shows and the runner.
- `homectl/lampprog.py`: a show's row of colours as a program for a bulb.
- `homectl/lampble.py`: the lamp bulbs of one show, held through the P3.
- `homectl/themebeats.py`: the super themes' flashes, one round per bulb.
- `livingroom/lampble.mjs`, `livingroom/lampble/`: the P3's side, one
  sender for each bulb.
- `homectl/fxlights.py`: the effects' light patterns, and a bulb's feeder.
- `homectl/lights.py`, "the lamps' power": the plug rules.
- `homectl/scenes.py`: what each living room look does with the lamps.
- `web/remote.js`, `rowsOf`, "the shows" and "the Lamps screen": the phone.
- `livingroom/public/app.js`, "the lamps": the TV's Lamps menu. Its markup
  is `#lamps-menu` in `tv.html`, and its styles are the `lm-` block in
  `style.css`.
- `web/room.html`: the simulated wall.
- `tools/lamps_setup.py`: which bulb is where.
- Tests: `tests/test_the_floor_lamps_are_two_lamps.py`,
  `tests/test_the_living_room_wall_puts_on_a_show.py`,
  `tests/test_an_effect_plays_on_the_lamps.py`,
  `tests/test_the_lamps_keep_themes.py`,
  `tests/test_a_lamp_bulb_plays_the_show_by_itself.py`,
  `tests/test_the_lamps_flash_with_the_screen.py`,
  `tests/test_the_lamps_wear_the_clouds.py`,
  `tests/test_skyspace_lights_the_room.py`,
  `livingroom/test/lampble.test.mjs`, `tools/super_theme_check.mjs`.

## Not built

- **The living room TV's home row** (on the P3) still shows three light
  chips. The lamps are on its lights page, as the Lamps card and its menu.
- **One ssh link kept open** between the P3 and the Mini. Each light command
  opens a new one today.
- **Light sync into the lamps.** The animation on the TV reaches the strip.
  It could reach the lamps too, as two columns beside the screen.
- **Things to judge by eye** on the real lamps: each show's colours, the
  flow down the lamp, and whether the feed that keeps time with the bulb
  is smooth at the fast end.
- **His eye on the slow speeds.** Below 1x a bulb holds one level for up
  to three seconds. The camera cannot say how that looks.
- **His eye on Lava, Halo, Tide and Northern lights.** None was filmed.
  He picked the last three from a picture on a screen, and a screen is
  not the lamps. Their colours and how far each one moves are his to
  judge.
- **The Speed bar on the living room TV's Lamps menu.** It is on the phone
  only.
- **A look costs about four cloud calls for each bulb** (a read, on, level,
  colour), so a look takes a few seconds to reach all six. The read could be
  dropped for a lamp.
