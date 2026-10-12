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
- **Shows.** Nine of them: Aurora, Sunset, Ocean, Ember, Dusk, Rose, Forest,
  Glacier, Candle. Each is one soft gradient that flows down both lamps,
  top bulb to bottom bulb, and the strip behind the TV wears the same
  colours at the same height. They are on the phone remote, under Lights,
  in the living room.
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
  colours at the same moment.
- **The strip behind the TV is the same picture.** A piece of the strip takes
  the colour for its height on the wall, so the strip's top matches the lamp
  tops. It moves with the lamps.
- **One brightness, the whole show.** Every colour is at full strength, and
  a lamp bulb is set to 100 percent once, at the start. A pulse in
  brightness read as flicker.

No show uses a bulb's own Govee scene now. Those move in their own way,
and several of them flash. The code that starts one is still there
(`"scene"` in `SHOWS`), with a test, in case a scene is wanted again.

**The old names still answer.** Rainbow starts Aurora, Lava starts Ember,
Fire starts Candle, Neon starts Dusk, Storm starts Glacier and Party starts
Rose (`OLD_NAMES`).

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
  4× (2 seconds). Each step along the bar is the same share faster.
- **The room keeps the speed**, for every show, in `var/wallshow_speed.json`
  on the Mini. A deploy does not forget it.
- **A show that is playing takes a new speed at once**, from the place in
  the picture where it is, so nothing jumps (`wallshow.set_speed`, and the
  show's own clock in `_Run.clock`).
- **`POST /wallshow/speed {speed, room}`** is the call. `GET /wallshow`
  answers with `speed`, `speed_min` and `speed_max`. Aaron may use it too,
  with the rest of the living room remote.
- **The lamps glide at every speed.** A lamp bulb gets one colour a second
  and fades to it by itself, so a faster show is a faster glide, not bigger
  hops. See "How fast a light can follow".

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
| Matter (the lamp bulbs) | One colour a second, each with a fade of one second, the level once at the start | The picture, as one glide: the bulb draws every shade between two colours by itself |
| Govee's cloud only (the Arch lamp) | A colour about every 8 seconds | A slow drift |

**How a lamp bulb is fed, and why.** A show sends a lamp bulb its level once
(100 percent), waits 1.5 seconds, sends one plain colour, and then one
colour a second, each with a fade of one second (`MATTER_FADE_S`). The bulb
glides from each colour to the next by itself. No level goes with a colour,
and a colour goes only when it is new to the bulb.

Five other ways failed on the real lamps, while every bulb answered "ok" the
whole time:

1. The first shows (2026-10-10): short fades back to back, colour and level
   together. Chris: "the colors dont move fluidly".
2. Long fades (2.8 s), a new one every 2.5 s, with a level beside each
   colour (2026-10-11). Chris: "they sit on one color, when i start an
   animation i dont see it".
3. Short fades (0.4 s) twice a second, with a level beside the colour now
   and then (2026-10-11). Chris: "jagged, rapid shifts between colors. And
   the lights kind of flicker a little bit".
4. Plain colours with no fade, as fast as a bulb answers, which is three a
   second (2026-10-11 to 2026-10-12). Slow shows passed. With the Speed bar
   turned up, Chris: "the lights do not transition. They go like dun dun
   dun. There's no like flow between the colors ... There needs to be more
   granular changes between the colors."
5. A fade on each colour, sent faster than the fade is long (0.3 s fades
   three a second, 0.5 s fades twice a second, 2026-10-12, by the bulbs'
   own read). Each new colour cuts the fade before it. The bulbs fell 2 to
   3 seconds behind, and two bulbs lost the colour that put the room back.

What works was found the same day with all six bulbs and Govee's read of
each: a one second fade, once a second. The light was between two of the
colours it was sent on most reads, it stayed the same distance behind for
the whole run, and it rested on the last colour. A half second fade every
0.8 seconds also held, with a short stop after each fade. So the rule is
that a fade must have its whole time before the next colour goes.

**A colour is where the picture will be when its fade ends.** A bulb also
starts a change about half a second after it is sent (`MATTER_LAG_S`). So
each colour is the picture one and a half seconds ahead, and the bulb is
with the strip the whole way.

**A bulb that fell behind glides, it does not jump.** An answer can take
two seconds. The next colour is where the picture is then, and it is a fade
like any other. So one show also glides into the next.

**The last fade ends before the room is put back.** A level or a white sent
into a fade is lost, or it cuts the fade. When a show stops, or he sets a
lamp by hand, the bulb's last fade is waited out first (`_follow` and
`_rest`). A stop takes up to a second and a half longer for that.

Played on the real lamps from a copy of this code before the push
(2026-10-12, each bulb's own read against the picture):

| Show and speed | Off the picture, middle case | Worst | Reads between two sent colours |
| --- | --- | --- | --- |
| Ocean, 4× | 3 degrees of the colour wheel | 9 | 20 of 38 |
| Sunset, 4× | 6 | 26 | 20 of 39 |
| Sunset, 1× | 2 | 9 | 21 of 35 |

The room went back exactly, all three times. A bulb set by hand in the
middle of Sunset at 4× (green, 60 percent) kept that colour, the other five
played on, and a stop left it alone. Chris's eyes so far: two paces of the
old swing were "too slow", and the plain steps were "dun dun dun" when fast.
He has not yet seen the glide.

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
  `tests/test_the_lamps_keep_themes.py`.

## Not built

- **The living room TV's home row** (on the P3) still shows three light
  chips. The lamps are on its lights page, as the Lamps card and its menu.
- **One ssh link kept open** between the P3 and the Mini. Each light command
  opens a new one today.
- **Light sync into the lamps.** The animation on the TV reaches the strip.
  It could reach the lamps too, as two columns beside the screen.
- **Things to judge by eye** on the real lamps: each show's colours, the
  flow down the lamp, and whether the glide is smooth at the fast end.
- **The Speed bar on the living room TV's Lamps menu.** It is on the phone
  only.
- **A look costs about four cloud calls for each bulb** (a read, on, level,
  colour), so a look takes a few seconds to reach all six. The read could be
  dropped for a lamp.
