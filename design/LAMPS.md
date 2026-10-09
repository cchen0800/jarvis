# The living room lamps and their light shows

*Written 2026-10-09. Built and tested in the simulated room. The bulbs go into
the lamps on 2026-10-10, so no real bulb has played a show yet.*

Chris bought six Govee colour bulbs (model H600B, the small E12 size) for the
two tall floor lamps that stand left and right of the living room TV. Each
lamp holds three bulbs, one above the other, behind a white shade. He asked
for "really vivid and cool light animations".

## What he gets

- **Two lamps, not six bulbs.** The phone shows "Left lamp" and "Right lamp".
  A change to a lamp goes to its three bulbs.
- **Shows.** Nine moving pictures that play across both lamps and the strip
  behind the TV at once: Aurora, Sunset, Ocean, Lava, Neon, Rainbow, Fire,
  Storm, Party. They are on the phone remote, under Lights, in the living
  room.
- **Looks that use the lamps.** Movie, Hangout, Chill, Game, Party, Bright and
  Off now say what the lamps do. Game and Party give each bulb its own colour.

## The first evening: what to do when the bulbs are in

1. Screw the bulbs in and add all six in the Govee app. Any names.
2. In the Govee app, open each bulb's settings and switch on **LAN Control**.
   This is the one thing that decides how good a show looks (see "How fast a
   light can follow"). If the app shows no such switch for this bulb, say so.
3. Ask Claude to run step 1 of `tools/lamps_setup.py` on the Mini. Each bulb
   lights a different colour: red, yellow, green, cyan, blue, magenta.
4. Say which colour is where, or send one photo. For example: "left: red,
   green, blue. Right: yellow, cyan, magenta", each lamp from top to bottom.
5. Claude runs step 2, which writes each bulb's Govee id into
   `data/lamps.json`, and pushes. The lamps then show on the phone.

Also say which lamp is still plugged into the smart plug, if either is.

## How a show works

A show is a picture that moves. The code for one is a small function: a place
on the wall and the seconds elapsed go in, a colour comes out
(`homectl/wallshow.py`). Every bulb and every piece of the TV strip takes the
colour of the picture at the place where it sits. So a wave that leaves the
left lamp is seen crossing the TV and arriving at the right lamp.

The TV is the ruler for "where it sits", the same as for Light sync: the
screen is 0 to 1 across and 0 to 1 down. The left lamp stands at -0.5 (half a
screen to the left) and the right lamp at 1.46. Those numbers came from
Chris's photo of the wall and live in `data/lamps.json`. The strip's pieces
are in `data/strips.json`.

The TV itself is not part of a show. Nothing opens a page, wakes the screen or
changes its input. The lights play under whatever he is watching.

## The rules a show keeps

- **The room comes back.** The look from before the show is read first and
  put back when the show ends.
- **What he sets is his.** A lamp he changes by hand leaves the show and keeps
  his colour. A look or All off ends the show.
- **A show ends.** Two hours unless told otherwise, eight at most.
- **Nothing flashes fast.** The quickest change is a colour hop every half
  second (Party). Storm has one lightning stroke every few seconds. A test
  holds every show to at most three jumps in brightness in any second.
- **A restart does not leave it on the wall.** A deploy restarts the server.
  The look from before the show is kept in `var/wallshow.json` while it
  plays, and the next start puts it back.
- **Light sync wins the strip.** Light sync on the living room TV streams to
  the same strip from the P3. Starting it ends the show.

## How fast a light can follow

| The light answers on | It gets a new colour | What it looks like |
| --- | --- | --- |
| The local network, a strip | 20 times a second, each piece its own | Smooth |
| The local network, a bulb | 10 times a second | Smooth |
| Govee's cloud only | About every 8 seconds | A slow drift |

Govee's cloud stops answering a light that gets more than ten changes a
minute, and all cloud calls together are capped at 10,000 a day. So a light
without LAN Control cannot animate. It drifts, and the phone says which light
"follows slowly". A show stops spending cloud calls when fewer than 1,500 are
left for the day.

**Not known until the bulbs are in:** whether the H600B has LAN Control. It is
not on the public lists of Govee models that do (checked 2026-10-09). Its
sister models H6008 and H600A are. If it has none, the two ways forward are:

- **Matter.** The bulb speaks it over the Wi-Fi with no cloud. Jarvis has no
  Matter code today, so this is a new driver.
- **Govee's own moving scenes.** The bulb can animate by itself after one
  cloud call. Each bulb would move alone, not as one picture across the wall.

The Arch lamp is cloud only today, so it already drifts while the strip
moves.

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
- `homectl/wallshow.py`: the shows and the runner.
- `homectl/lights.py`, "the lamps' power": the plug rules.
- `homectl/scenes.py`: what each living room look does with the lamps.
- `web/remote.js`, `rowsOf` and "the shows": the phone.
- `web/room.html`: the simulated wall.
- `tools/lamps_setup.py`: which bulb is where.
- Tests: `tests/test_the_floor_lamps_are_two_lamps.py`,
  `tests/test_the_living_room_wall_puts_on_a_show.py`.

## Not built

- **The living room TV's own home page** (on the P3) still lists three lights.
  It can switch the lamps with All on and All off and with the looks, and it
  does not show them one by one.
- **Light sync into the lamps.** The animation on the TV reaches the strip.
  It could reach the lamps too, as two columns beside the screen.
- **Numbers to tune by eye** once real bulbs play: ten colours a second per
  bulb (`BULB_EVERY`), and each show's speed and brightness.
