"""A light show on a wall: the two floor lamps and the strip behind the TV
in the living room, the strip, the light bars and the bulb in the bedroom,
painted as one moving picture.

Chris, 2026-10-09, with six colour bulbs for the two lamps beside the TV:
"These lights will provide the ability for a very beautiful effect, I want
really vivid and cool light animations."

The bedroom's light show (homectl/lightshow.py) gives each light one colour
and counts the lights off in a row. This wall has more to say than a row: a
column of three bulbs up each side of the TV and fifteen pieces of strip
around it. So a show here is a picture. It is a small pure function: a place
on the wall and the seconds elapsed in, a colour out. Each bulb and each
piece of strip takes the colour of the picture where it sits
(data/lamps.json, data/strips.json), so a wave that leaves the left lamp is
seen crossing the TV and arriving at the right one.

The TV is not part of it. Nothing here opens a page, wakes the screen or
moves its input: the lights play by themselves under whatever he is watching.

Chris, 2026-10-14: "make sure that the TV backlights for both TVs are just
as smooth. Actually all lights are just as smooth as what we did for living
room Govees. Focus on when I click an animation it starts immediately." So
the bedroom plays the same shows (it had none), the strips take a frame at
the lamp bulb's own pace, and a tap moves the room at once (see _play).

How fast each light can follow:

- A strip on the local network takes a colour per piece at each tick of a
  lamp bulb's own engine, 37 times a second (homectl/strip.py, the "razer"
  stream). A strip can take 45 (strip.MIN_GAP_S). At 20 a second, the old
  pace, a fast show moved the strip in steps that the lamps beside it do not
  show.
- A bulb on the local network takes ten colours a second.
- A lamp bulb plays the show by itself, as a small program inside the bulb
  (homectl/lampprog.py). It draws that about 36 times a second, one small
  level at a time: the only motion on these bulbs Chris has called good
  ("it looks good", 2026-10-12). The program reaches the bulb over
  Bluetooth from the living room PC (homectl/lampble.py). See "The lamp
  bulbs' own programs" in _Run.
- When the PC cannot be reached, the bulb is fed over Matter
  (homectl/matter.py) instead. It takes a command only when its Wi-Fi
  wakes, every 0.41 s, so it is sent a colour with a fade every 1.2 to
  2.5 s, timed to a wake, and glides between them in steps of a tenth of a
  second. He called every feed "jagged". See MATTER_WAKE_S below.
- A light that only answers through Govee's cloud cannot be sent a picture:
  Govee stops answering a light that gets more than ten changes a minute,
  and every cloud call comes out of the day's 10,000. It takes one colour of
  the picture every eight seconds or so. It drifts. The status names it.

How fast a show moves is his: a slider on the phone (speed, set_speed). A
show that is playing takes a new speed at once.

The rules every borrower of the lights keeps (lightshow.py, fxlights.py):

- The room is read first and put back after.
- A light Chris sets by hand in the middle is his. It takes no more of the
  show and is not "put back" over what he chose.
- A show has an end: two hours unless he says, eight at most.
- Nothing flashes. A show is one row of close colours that flows down the
  lamps, at one brightness.
  (Four shows lay their colours on the wall another way, and he asked for
  each one: Lava, Halo, Tide and Northern lights. See "shows" below.)
- A show that died with the server (a deploy restarts it) is not left on the
  wall: the look from before is kept in var/wallshow.json and put back when
  the server starts.
"""
from __future__ import annotations

import json
import math
import re
import threading
import time

from . import cloud, config, devmode, express, fade, lampble, lampprog, lamps, lan, lights, matter, newyear, strip, themebeats
from .livingroom_gateway import Gateway

TICK_S = lampprog.TICK_S  # a strip frame at each tick of a lamp bulb's engine: 37 a second
# A bulb or bar on the local network. At 10 colours a second, all day, Govee
# emailed "abnormal requests" for the bars (2026-10-18) and the bedroom bulb
# (10-19), then "connection exception" for each, and said it would cut them
# off. One a second is ten times fewer.
BULB_S = 1.0            # a bulb on the local network takes a colour this often
RESEND_S = 10.0         # a bulb is sent its colour again this often: UDP drops packets
CHECK_S = 0.2           # how often the show looks at "did he set a light by hand"
# A show comes in from what each light wore, over this long. It used to come
# in from black, so a tap first made the room go dark.
FADE_IN_S = 1.5
CROSS_S = 2.0           # one show fades into the next
# A theme's show and the picture on the screen (homectl/themelights.py). While
# the TV's screensaver shows a theme, the TV page reads its own picture at the
# place of each piece of the strip and sends those colours here (screen_frame).
# The strip then wears the screen, and the lamps beside it the theme's row.
SCREEN_FRESH_S = 0.5    # a screen frame older than this is the page gone quiet
SCREEN_FADE_S = 1.0     # the strip glides from the show's colours to the screen's, and back
# A cloud light (the Arch lamp) gets one colour when a show starts and keeps
# it. It took a new colour every 8 seconds before, and it jumps to each one
# with no fade: at 10x the Arch lamp went blue, white, blue, and Chris called
# it "flickering non-stop" (2026-10-28).
CLOUD_EACH_S = 8.0      # the colour is the middle one of the show's next this many seconds
CLOUD_GAP_S = 1.5       # and all the cloud lights together, one call per this
CLOUD_FLOOR = 1500      # cloud calls left today below which a show spends no more
# A Matter bulb (a lamp bulb) is fed the picture as a chain of fades that
# never ends: each colour is sent with a fade, and the next colour lands
# before that fade is over. The bulb is always on its way to a colour, so its
# light never stops and never hops.
#
# What the bulb does, measured on the six H600B on 2026-10-12 (the bulb's own
# reports and reads over Matter, design/LAMPS.md "How fast a light can follow"):
# - Its Wi-Fi sleeps. It wakes every 0.41 s (four beacons of the router) and
#   takes a command only then. A command sent at any other moment waits at
#   the router for the next wake. Nothing sent to it keeps it awake.
# - Inside a fade it moves its colour one small step every 0.106 s, by
#   itself, asleep or not. A fade of ten "tenths" is ten steps: 1.06 s.
# - A new colour in the middle of a fade starts a new fade from where the
#   light is. A fade that ends before the next colour lands leaves the light
#   standing still until it does.
# So the feed keeps time with the bulb. A colour leaves MATTER_AHEAD_S before
# the wake it is meant for. It is the picture at the moment its fade would
# end. The fade is one wake longer than the wait to the next colour, so a
# command that lands a wake late still finds the light moving.
#
# The ways that failed, with every bulb answering "ok" the whole time:
# - A colour and a level sent together: the bulb draws one and drops the
#   other. So a show sets the level once, waits, and then sends colours only.
# - Plain colours with no fade, one at each wake. Chris, 2026-10-12, with
#   the speed turned up: "the lights do not transition. They go like dun dun
#   dun. There's no like flow between the colors".
# - A one second fade once a second, sent by this machine's clock and not by
#   the bulb's wakes. Each colour landed up to 0.4 s early or late, so a bulb
#   stood still about eight times in 24 s, for up to 0.7 s. Chris: "It looks
#   kind of jagged still. Like a much faster dun dun dun."
# A level or a white sent into a fade is lost, so the last fade is stopped
# (matter.stop_colour) before a bulb is given back.
MATTER_WAKE_S = 0.4096  # a lamp bulb takes a command only when its Wi-Fi wakes, this often
MATTER_TICK_S = 0.106   # inside a fade the bulb moves its colour one step, this often
MATTER_AHEAD_S = 0.2    # a colour leaves this long before the wake it is meant for
MATTER_ANSWER_S = 0.015  # an answer comes back this long after the wake that took the command
MATTER_WAKES = (3, 6)   # a new colour every this many wakes: the fastest show, the slow ones
MATTER_LOOK = 3.0       # a fade looks ahead at most one part in this many of the row's run
MATTER_LEVEL = 100      # every lamp bulb holds this level for the whole show
MATTER_SETTLE_S = 1.5   # after the level, this long before the first colour
MATTER_MISSES = 4       # this many commands with no answer, and the bulb goes back to the cloud
MATTER_REST_S = 9.0     # the longest a bulb's last command is waited for when the show lets go
LOOK_AGAIN_S = (5.0, 12.0)  # after the room is put back, each lamp bulb's light is checked this long after (its glide back takes up to 4 s)
SNAPSHOT_WAIT_S = 3.2    # a lamp bulb that does not answer is read from Govee, and that takes a second more
# A lamp bulb that plays the show as its own program (see _Run._score).
PROGRAM_AHEAD_S = 1.2   # a new speed or show starts on the bulbs this far ahead: the program has to reach them
PACE_SETTLE_S = 0.3     # the Speed bar sends many values as it moves. The last one counts.
DEFAULT_MIN, MIN_MIN, MAX_MIN = 120.0, 0.05, 480.0
DEFAULT = "aurora"
CENTRE = (0.5, 0.5)     # a light with no known place takes the middle of the picture
SAVED_FILE = config.APP_DIR / "var" / "wallshow.json"
# How fast the shows move, by room. Chris, 2026-10-12: "Put a slider so I can
# adjust the speed in the app". 1 is the pace a show is written for. The top
# was 4x until 2026-10-14, when he asked for "up to 10x for all of the lights".
SPEED_FILE = config.APP_DIR / "var" / "wallshow_speed.json"
SPEED_MIN, SPEED_MAX, SPEED_DEFAULT = 0.25, 10.0, 1.0

RGB = tuple[float, float, float]


# ---------------------------------------------------------------- colour
# Colours here are 0..1 floats, and how bright a colour is counts: (0.5, 0, 0)
# is red at half brightness.

def _c(code: str) -> RGB:
    return tuple(int(code[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore


def _clamp(v: float, low: float = 0.0, high: float = 1.0) -> float:
    return low if v < low else high if v > high else v


def _dim(colour: RGB, v: float) -> RGB:
    v = _clamp(v)
    return colour[0] * v, colour[1] * v, colour[2] * v


def _mix(a: RGB, b: RGB, f: float) -> RGB:
    f = _clamp(f)
    return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f,
            a[2] + (b[2] - a[2]) * f)


# ------------------------------------------------------------------ shows
# Each takes (x, y, t). The TV is the ruler: its screen is 0..1 across and
# 0..1 down, the left lamp stands at x -0.5 and the right one at x 1.46, and
# a lamp's bulbs run from y 0.3 (top) to y 1.3 (bottom). t is seconds.
#
# Every show is one thing: a gradient that travels. Chris, 2026-10-11, of
# the first nine shows (curtains, lightning, a colour hop every half second):
# "the colors dont move fluidly, i want the shows to have more of an artistic
# elegant flow like a gradient where the bulbs on each lamp shift colors up
# and down. i dont want the lights to flash different colors, its too corny
# and tacky like the basic RGB setup". And: "sync it with the tv lights as
# well".
#
# So a show is a short row of colours that sit next to each other (never the
# whole rainbow), laid down each lamp from top to bottom. Both lamps wear the
# same thing, and the strip behind the TV takes the same row at the same
# height, so the wall is one picture. Brightness never changes. Nothing
# flashes.
#
# The row flows one way: down. Chris, 2026-10-12, of a row that slid up and
# came back in a minute: "Too slow still", and "adjust it more so that the
# transition goes up to down for each lamp". So a colour comes in at a lamp's
# top bulb, reaches the middle bulb a few seconds later and then the bottom
# one. A swing that turned round read as three bulbs changing together.
#
# One show goes the other way, because he asked for it. Chris, 2026-10-13:
# "can you make a lava lamp version where colors go up and maybe alternate on
# both lights". In Lava a colour comes in at a lamp's bottom bulb and rises,
# and the two lamps take turns: the right lamp is half a loop behind the left
# one, so one lamp is warm while the other is cool. The strip behind the TV
# is the wall between them. Its left end is nearer the left lamp in time and
# its right end nearer the right lamp, so the picture is still one piece and
# a colour rises across the wall on a slant.
#
# Three more go their own way, and he picked each one from a moving picture
# of the wall. Chris, 2026-10-13: "think of a few more impressive elegant
# light visuals we can make with this technique that utilizes all of the
# lights on the wall, i want to make stunning shows". Then: "Build the Halo
# show", "Build the Tide show", "Build the Northern lights show".
#
# - Halo: one wheel of colour turns round the wall. A colour goes up the
#   left lamp, over the top of the TV, down the right lamp and back under
#   the TV (_around).
# - Tide: the row lies across the wall, so a colour leaves the left lamp,
#   crosses the strip and arrives at the right lamp. A lamp's top bulb is a
#   little ahead of its bottom one, so the wave crosses on a slant.
# - Northern lights: the colours stay at their own height, green low and
#   violet high, and a shimmer drifts across the wall. Each height swings
#   between two close colours (`bands`).
#
# These are still one soft gradient at one brightness. Nothing flashes.
#
# The same evening, with the three on the real lamps: "the colors dont seem
# to move as much". Asked which show and what should change, he picked "All
# three" and "Both" (wider colours and a quicker pace). So each of the three
# has colours that are far apart, and runs one and a half times as fast as
# the other shows at the same place on his Speed bar (QUICK). A lamp bulb
# fades about one whole colour change in 1.2 seconds and no faster, so a
# row with wider colours cannot also be much quicker than this: at 4x Halo
# and Tide are at the bulb's limit.

PASS_S = 8.0            # at speed 1, a colour takes this long from a lamp's top bulb to its bottom one
SPAN = 0.42             # how much of the row one lamp wears, top to bottom
MIDDLE_X = 0.48         # halfway between the two lamps, with the TV as the ruler
LAMPS_APART = 1.96      # the right lamp stands this far from the left one (-0.5 to 1.46)
LAMP_SIDE = 0.75        # a place further than this from the middle is a lamp, not the strip
ACROSS = 0.9            # in a show that crosses the wall, how much of the row lies between the two lamps
LEAN = 0.2              # and how much of the row a lamp's top bulb is ahead of its bottom one, for each unit down
QUICK = 1.5             # the pace of the three shows he asked to move more: this many times the other shows'


def _blend(stops: tuple[RGB, ...], u: float) -> RGB:
    """A place along a row of colours that runs out and back again, so u can
    keep growing (or falling) and never meets a seam. Plain mixing at a
    steady pace: the colours are neighbours, so halfway between two of them
    is a colour too, and a bulb is asked for steps of one size."""
    n = len(stops) - 1
    pos = (u % 2.0)
    pos = (2.0 - pos if pos > 1.0 else pos) * n
    i = min(int(pos), n - 1)
    return _mix(stops[i], stops[i + 1], pos - i)


def _full(colour: RGB) -> RGB:
    """The same colour at full strength. A show holds one brightness: a lamp
    bulb loses a level sent into a fade (see MATTER_WAKE_S), and a wall that
    pulses is the flicker Chris named on 2026-10-11."""
    top = max(colour)
    return colour if top <= 0 else (colour[0] / top, colour[1] / top, colour[2] / top)


def flow(*codes: str, pace: float = 1.0, up: bool = False, turns: bool = False, lay: str | None = None,
         bands: tuple = ()):
    """A show: these colours, top to bottom, flowing down the lamps. `pace`
    is for a show that is slower by nature (a candle). With `up` the colours
    rise. With `turns` the two lamps take turns. `lay` lays the row along the
    wall another way (see _rows). With `bands` the show has no one row: each
    height swings between its own two colours (see _band)."""
    stops = tuple(_full(_c(code)) for code in codes)
    each = tuple(tuple(_full(_c(code)) for code in band) for band in bands)
    rate = pace * SPAN / PASS_S         # rows of colour a second

    def picture(x: float, y: float, t: float) -> RGB:
        u = _rows(x, y, up, turns, lay) - t * rate
        if not each:
            return _full(_blend(stops, u))
        (i, j), f = _band(y, len(each))
        return _full(_mix(_blend(each[i], u), _blend(each[j], u), f))

    return picture


def _rows(x: float, y: float, up: bool = False, turns: bool = False, lay: str | None = None) -> float:
    """How far along the row of colours a place on the wall is. A place
    further along wears a colour later. In a show that flows down, a lamp's
    top bulb is at the row's start. With `up` its bottom bulb is, so the
    colours rise. The second part is how far the place is from the middle of
    the TV, so the two lamps match and the strip's ends lean toward them.

    With `turns` the right lamp is one whole row after the left one. The
    row runs out and back, so that is half the loop: when one lamp is at
    the row's start the other is at its end. A place between the lamps is
    between them in time.

    With the lay "around" the row goes round the wall, out and back in one
    turn, so the loop is one turn of the wheel. With "across" it lies from
    the left lamp to the right one, and a place lower down is a little
    further along."""
    if lay == "around":
        return 2.0 * _around(x, y)
    if lay == "across":
        return (x - (MIDDLE_X - LAMPS_APART / 2)) / LAMPS_APART * ACROSS + (y - 0.3) * LEAN
    rows = ((1.3 - y) if up else (y - 0.3)) * SPAN + 0.03 * abs(x - MIDDLE_X)
    if turns:
        rows += (x - MIDDLE_X) / LAMPS_APART
    return rows


def _around(x: float, y: float) -> float:
    """How far round the wall a place is, as a part of one turn. The turn
    starts at the left lamp's bottom bulb. It goes up that lamp (a quarter),
    over the top of the TV from left to right (a quarter), down the right
    lamp and back under the TV. A piece of the strip takes the side of the
    TV it sits on: the strip is a ring round the screen."""
    if abs(x - MIDDLE_X) > LAMP_SIDE:
        up = _clamp(1.3 - y)
        return 0.25 * up if x < MIDDLE_X else 0.5 + 0.25 * (1.0 - up)
    dx, dy, across, down = x - 0.5, y - 0.5, _clamp(x), _clamp(y)
    if abs(dx) >= abs(dy):
        return 0.25 * (1.0 - down) if dx < 0 else 0.5 + 0.25 * down
    return 0.25 + 0.25 * across if dy < 0 else 0.75 + 0.25 * (1.0 - across)


def _band(y: float, count: int) -> tuple[tuple[int, int], float]:
    """Which two bands a height lies between, and how far from the first to
    the second. The first band is at a lamp's top bulb and the last one at
    its bottom bulb, so each bulb is on one band. A piece of the strip is
    between two."""
    if count < 2:
        return (0, 0), 0.0
    h = _clamp(y - 0.3) * (count - 1)
    i = min(int(h), count - 2)
    return (i, i + 1), h - i


# name -> the picture, the name on the phone's tile, and the tile's colours.
# "scene" would name a Govee scene for a light that answers only through
# Govee's cloud. No show has one now: Govee's scenes move in their own way
# and flash, which is what he asked to be rid of. A cloud light takes the
# row's colour slowly instead.
def _show(label: str, *codes: str, pace: float = 1.0, up: bool = False, turns: bool = False,
          lay: str | None = None, bands: tuple = ()) -> dict:
    # A show of bands has no one row. Its tile wears the first colour of each band.
    codes = codes or tuple(band[0] for band in bands)
    return {"fn": flow(*codes, pace=pace, up=up, turns=turns, lay=lay, bands=bands), "label": label,
            "scene": None, "pace": pace, "codes": codes, "up": up, "turns": turns, "lay": lay, "bands": bands,
            "colours": (codes[0], codes[len(codes) // 2], codes[-1])}


SHOWS: dict[str, dict] = {
    "aurora":  _show("Aurora", "1ee68c", "14d2c8", "3c8cff", "8c5aff"),
    "sunset":  _show("Sunset", "5a3cff", "c83cc8", "ff5a6e", "ff9a3c", "ffc864"),
    "ocean":   _show("Ocean", "0a32c8", "1478ff", "1ec8f0", "78f0dc"),
    "ember":   _show("Ember", "c81e00", "e63c0a", "ff7814", "ffb43c"),
    "dusk":    _show("Dusk", "3c28c8", "7a35ff", "c850dc", "ff78aa"),
    "rose":    _show("Rose", "e6327a", "ff6496", "ffa0aa", "ffc8a0"),
    "forest":  _show("Forest", "0fb464", "3cc85a", "a0dc50", "e6d25a"),
    "glacier": _show("Glacier", "2864ff", "5ab4ff", "a0e6ff", "dcd2ff"),
    "candle":  _show("Candle", "ff6a1e", "ff9a45", "ffc27a", "ffdcaa", pace=0.75),
    # A lava lamp: the colours rise, and the two lamps take turns.
    "lava":    _show("Lava", "aa28ff", "ff2882", "ff4614", "ffa01e", up=True, turns=True),
    # One wheel of colour that turns round the TV: coral on one side of the
    # wall when azure is on the other, with rose, magenta and violet between.
    "halo":    _show("Halo", "ff6432", "ff3c6e", "ff3cff", "5a3cff", "1496ff", pace=QUICK, lay="around"),
    # A wave that crosses the wall from the left lamp to the right one:
    # violet and blue for deep water, cyan and green for the shallows.
    "tide":    _show("Tide", "6e28ff", "143cff", "1496ff", "14ffff", "14ff96", pace=QUICK, lay="across"),
    # Violet high, green low, and a swing that drifts across. Top band first:
    # violet to orchid, cyan to azure, lime to aqua.
    "northern": _show("Northern lights", pace=QUICK, lay="across",
                      bands=(("6e5aff", "e35bff"), ("14ffff", "1ea5ff"), ("8cf078", "20ffea"))),
}
# The shows these replaced, by the name someone may still say.
OLD_NAMES = {"fire": "candle", "neon": "dusk", "rainbow": "aurora",
             "storm": "glacier", "party": "rose"}


# A screensaver theme names a row of colours for the room (themes.js,
# `lights`), and the room plays it while the theme is on the screen
# (homectl/themelights.py). Such a show is kept here under "theme:<id>", and
# the phone's tiles do not list it.
THEME_PREFIX = "theme:"
HEX = re.compile(r"^[0-9a-f]{6}$")


def theme_show(theme_id: str, label: str, codes) -> str:
    """Keep a theme's row of colours as a show, and answer its name. The
    row is checked like any show's: four to six colours, top of the room
    first, plain hex."""
    row = tuple(str(c).strip().lower().lstrip("#") for c in (codes or ()))
    if not 2 <= len(row) <= 6 or not all(HEX.match(c) for c in row):
        raise ValueError(f"A theme's lights are 2 to 6 colours as hex, not {codes!r}.")
    name = THEME_PREFIX + theme_id
    if SHOWS.get(name, {}).get("codes") != row:
        spec = _show(str(label or theme_id)[:40], *row)
        spec["theme"] = theme_id
        # A theme whose lamp bulbs flash when the screen does: the rest of
        # the room still wears the row, and the bulbs play their own rounds.
        spec["beats"] = theme_id if themebeats.covers(theme_id) else None
        # A theme whose every light wears the screen beside it, on the TV's
        # own clock (Soft knots): the room's other lights take that picture,
        # not the row.
        spec["paint"] = themebeats.paint(theme_id)
        SHOWS[name] = spec
    return name


def playing(room: str | None = None) -> str | None:
    """The name of the show that plays in the room, or None."""
    try:
        where = _room(room)
    except ValueError:
        return None
    with _lock:
        run = _runs.get(where)
    if run is None or not run.thread.is_alive() or run.halt.is_set():
        return None
    return run.name


def extend(room: str | None, name: str, seconds: float) -> bool:
    """The show `name` plays on for `seconds` from now. False when it is not
    the show that plays in the room: then nothing changes."""
    where = _room(room)
    with _lock:
        run = _runs.get(where)
    if run is None or run.name != name or not run.thread.is_alive() or run.halt.is_set():
        return False
    run.until = max(run.until, time.time() + seconds)
    # The lamp bulbs were told when their starts end: tell them the new end,
    # or each one lets go of the show two minutes after the old one.
    if run.player is not None:
        run.player.extend(run.until)
    return True


def catalogue() -> list[dict]:
    """The shows, for the phone: a name to send back, a label, three colours."""
    return [{"name": name, "label": spec["label"], "colours": list(spec["colours"])}
            for name, spec in SHOWS.items() if not spec.get("theme")]


def pick(said: str | None) -> str:
    """The show he means: its name or its label. Nothing is the first one."""
    word = " ".join(str(said or "").strip().lower().split())
    if not word:
        return DEFAULT
    for name, spec in SHOWS.items():
        if word in (name, spec["label"].lower()):
            return name
    if word in OLD_NAMES:
        return OLD_NAMES[word]
    raise ValueError(f"No show called {said!r}. Shows: " + ", ".join(SHOWS) + ".")


def rooms() -> list[str]:
    """Where a show can play: a room with floor lamps in it, and a room with
    a strip behind its TV (the bedroom, since 2026-10-14). The rooms with
    lamps come first: a show asked for with no room plays there."""
    out: list[str] = []
    for bulb in lamps.bulbs():
        if bulb["room"] not in out:
            out.append(bulb["room"])
    for lay in strip.layouts().values():
        where = lay.get("room") if isinstance(lay, dict) else None
        if where and where not in out:
            out.append(where)
    return out


def _room(room: str | None) -> str:
    where = config.resolve_room(room) if room else (rooms() or [config.LIVING_ROOM])[0]
    if where not in rooms():
        raise ValueError(f"There are no lights for a light show in the {where}.")
    return where


def _pace(value) -> float:
    """A speed as a show takes it: a number between the slowest and the
    fastest. Anything else is the plain pace."""
    try:
        pace = float(value)
    except (TypeError, ValueError):
        return SPEED_DEFAULT
    if not math.isfinite(pace):
        return SPEED_DEFAULT
    return round(max(SPEED_MIN, min(SPEED_MAX, pace)), 3)


def speed(room: str | None = None) -> float:
    """How fast the shows move in this room. He sets it on the phone and it
    stays, for every show, until he moves it again."""
    try:
        kept = json.loads(SPEED_FILE.read_text())
    except (OSError, ValueError):
        return SPEED_DEFAULT
    value = kept.get(_room(room)) if isinstance(kept, dict) else None
    return SPEED_DEFAULT if value is None else _pace(value)


def set_speed(value, room: str | None = None) -> dict:
    """Keep a new speed for the room. A show that is playing takes it at
    once, from the place in the picture where it is: nothing jumps."""
    where, pace = _room(room), _pace(value)
    try:
        try:
            kept = json.loads(SPEED_FILE.read_text())
        except (OSError, ValueError):
            kept = {}
        kept = kept if isinstance(kept, dict) else {}
        kept[where] = pace
        SPEED_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SPEED_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(kept))
        tmp.replace(SPEED_FILE)
    except OSError:
        pass
    with _lock:
        run = _runs.get(where)
    if run is not None and run.thread.is_alive() and not run.halt.is_set():
        run.pace(pace)
    return status(where)


def _seconds(minutes) -> float:
    try:
        mins = float(minutes) if minutes not in (None, "") else DEFAULT_MIN
    except (TypeError, ValueError):
        mins = DEFAULT_MIN
    return max(MIN_MIN, min(MAX_MIN, mins)) * 60


def _bytes(colour: RGB) -> tuple[int, int, int]:
    return tuple(round(_clamp(ch) * 255) for ch in colour)  # type: ignore


def _split(colour: RGB) -> tuple[tuple[int, int, int] | None, int]:
    """A colour as a bulb takes it: the colour at full strength, and a
    brightness from 1 to 100. None for a colour too dark to have a hue."""
    v = _clamp(max(colour))
    if v < 0.004:
        return None, 1
    return _bytes(tuple(ch / v for ch in colour)), max(1, min(100, round(v * 100)))  # type: ignore


def _hues(r: int, g: int, b: int) -> tuple[int, int]:
    """A colour in a lamp bulb's own numbers: one of 254 hues around the
    wheel, and a saturation up to 254."""
    hue, sat = matter.hue_sat(r, g, b)
    return hue % 254, sat


def cast(room: str) -> list[dict]:
    """Every light that plays in this room, where it sits, and how fast it
    can follow. The plug is left out: it only switches, and the one thing a
    show does with it is switch it on when a lamp it powers is to play."""
    fake = devmode.faking("lights")
    lays = strip.layouts()
    out = []
    for light in lights.inventory(room=room):
        if light.get("driver") == "kasa":
            continue
        fast = fake or light.get("transport") == "lan"
        lay = lays.get(light["name"])
        if lay and fast:
            out.append({"light": light, "name": light["name"], "fast": True,
                        "points": strip.segment_points(lay)})
        else:
            out.append({"light": light, "name": light["name"], "fast": fast,
                        "matter": None if fast else light.get("matter"),
                        "point": lamps.point(light["name"]) or CENTRE})
    return out


def picture(show: str, t: float, room: str | None = None) -> dict:
    """What a show paints at one moment, without touching a light: {name:
    [r, g, b]} for a bulb and {name: [[r, g, b], ...]} for a strip. For the
    tests and for looking at a show before the bulbs are in."""
    fn = SHOWS[pick(show)]["fn"]
    out = {}
    for member in cast(_room(room)):
        if "points" in member:
            out[member["name"]] = [list(_bytes(fn(x, y, t))) for x, y in member["points"]]
        else:
            out[member["name"]] = list(_bytes(fn(*member["point"], t)))
    return out


# ----------------------------------------------------------------- runner

_lock = threading.Lock()
_runs: dict[str, "_Run"] = {}       # room -> the show playing there
_ended: dict[str, float] = {}       # a Matter bulb -> when a show last stopped its fade
ENDED_KEEP_S = 15.0
_last: dict[str, dict] = {}         # room -> how its last show ended


def _snapshot(names: list[str]) -> dict:
    """Each light's look, read side by side. A light that has not answered
    when the wait ends is left out: it still plays, and is not put back."""
    saved: dict = {}

    def read(name: str) -> None:
        got = express._snapshot([name])
        if got.get(name, {}).get("reachable", True):
            saved.update(got)
        # A Matter bulb's look comes from the Matter server's copy of it,
        # and that copy stands still for up to two minutes when the bulb's
        # reports stop (a bad Wi-Fi hour). On 2026-10-12 a show read three
        # such copies, 80 s old, as the room's look and put the room "back"
        # on a show colour. So the bulb is asked too, and its own answer
        # wins when it comes in time. A bulb that does not answer (one did
        # not at 16:30 that day, and its copy was a show colour again) is
        # read from Govee, which says what its light shows.
        if got.get(name, {}).get("transport") == "matter":
            try:
                light = lights.resolve(name, room=config.EVERYWHERE)
                node = light.get("matter")
                live = matter.state(node, live=True) if node else None
                if live is None and node and not devmode.faking("lights"):
                    live = _light_look(light)
            except Exception:
                live = None
            if live and name in saved:
                look = dict(saved[name])
                for key in ("color", "colorTemInKelvin"):
                    look.pop(key, None)
                look.update(live)
                saved[name] = look

    threads = [threading.Thread(target=read, args=(n,), daemon=True) for n in names]
    for th in threads:
        th.start()
    end = time.time() + SNAPSHOT_WAIT_S
    for th in threads:
        th.join(max(0.0, end - time.time()))
    return dict(saved)


def _plain(look: dict | None) -> dict:
    """The steady colour in a saved look, as a command: what a bulb wears
    in place of a moving scene."""
    look = look or {}
    colour = look.get("color") if isinstance(look.get("color"), dict) else None
    if colour and any(colour.get(ch) for ch in ("r", "g", "b")):
        return {"color": f"{colour.get('r', 0)},{colour.get('g', 0)},{colour.get('b', 0)}"}
    return {"color_temp": look.get("colorTemInKelvin") or 2700}


def _still(name: str, look: dict | None) -> None:
    """End a bulb's own moving scene with one steady colour. A bulb that is
    only switched off keeps its scene, and the next plain "on" would start
    it moving again."""
    plain = _plain(look)
    try:
        light = lights.resolve(name, room=config.EVERYWHERE)
        if devmode.faking("lights") or light.get("transport") != "cloud":
            lights.apply(light, **plain)
        elif "color" in plain:
            r, g, b = lights.parse_colour(plain["color"])
            cloud.control(light["id"], light["model"], "color", {"r": r, "g": g, "b": b})
        else:
            cloud.control(light["id"], light["model"], "colorTem", int(plain["color_temp"]))
    except Exception:
        pass


def _back(name: str, look: dict) -> None:
    mine = lights.claimed_at(name) <= look.get("_claimed_at", 0.0)
    if look.get("_scene") and not look.get("on") and look.get("reachable") and mine:
        _still(name, look)
    if look.get("_glide_from"):
        # A strip the show streamed: its last picture glides to the look,
        # then the stream ends (strip.glide_out). A newer stream keeps it.
        look = dict(look)
        ip, cols = look.pop("_glide_from")
        try:
            if not strip.glide_out(ip, cols, look):
                return
        except Exception:
            strip.end(ip)
    express._restore({name: look})


def _restore(saved: dict) -> None:
    """Put every light back at once. A light he set since is skipped by
    express._restore itself."""
    threads = [threading.Thread(target=_back, args=(name, look), daemon=True)
               for name, look in saved.items()]
    for th in threads:
        th.start()
    for th in threads:
        th.join(8)


def _light_look(light: dict) -> dict | None:
    """What a bulb's light shows, by Govee's own read of it. None when
    Govee does not say."""
    try:
        res = cloud.state(light["id"], light["model"])
    except Exception:
        return None
    if res.get("code") != 200:
        return None
    out: dict = {}
    for prop in res.get("data", {}).get("properties", []):
        for k, v in prop.items():
            if k in ("brightness", "color", "colorTemInKelvin"):
                out[k] = v
            elif k == "powerState":
                out["on"] = v == "on"
            elif k == "online" and not v:
                return None         # Govee has lost the bulb, and what it says is old
    return out if "brightness" in out else None


def _wears(got: dict, look: dict) -> bool:
    """True when a read of a bulb is the saved look, near enough: Govee and
    the bulb turn a colour into numbers a little differently."""
    if abs(int(got.get("brightness") or 0) - int(look.get("brightness") or 0)) > 2:
        return False
    want = look.get("color") if isinstance(look.get("color"), dict) else None
    if want and any(want.get(ch) for ch in ("r", "g", "b")):
        has = got.get("color") if isinstance(got.get("color"), dict) else None
        return bool(has) and all(abs(int(has.get(ch) or 0) - int(want.get(ch) or 0)) <= 14 for ch in ("r", "g", "b"))
    if look.get("colorTemInKelvin"):
        return abs(int(got.get("colorTemInKelvin") or 0) - int(look["colorTemInKelvin"])) <= 150
    return True


def _mend(name: str, look: dict) -> bool:
    """One lamp bulb, a few seconds after a show put it back: does its light
    wear the look? A bulb on a bad Wi-Fi link can answer "ok" to the level
    and the colour, hold the right numbers, and draw neither (2026-10-12:
    one bulb in 36 was left on a show colour at full level that way). The
    same look again is no change to such a bulb. So it gets real changes:
    each value one step off, and then right. True when it needed that.

    Only a bulb whose own numbers are the look is touched. Numbers that
    differ mean somebody changed it since, and that is theirs."""
    try:
        if not look.get("reachable") or not look.get("on"):
            return False
        if lights.claimed_at(name) > look.get("_claimed_at", 0.0):
            return False
        light = lights.resolve(name, room=config.EVERYWHERE)
        node = light.get("matter")
        if not node:
            return False
        says = matter.state(node, live=True)
        if says is None or not _wears(says, look):
            return False
        shows = _light_look(light)
        if shows is None or _wears(shows, look):
            return False
        pct = max(1, min(100, int(look.get("brightness") or 100)))
        matter.brightness(node, pct - 1 if pct > 1 else pct + 1)
        time.sleep(matter.GAP_S)
        matter.brightness(node, pct)
        time.sleep(matter.GAP_S)
        colour = look.get("color") if isinstance(look.get("color"), dict) else None
        if colour and any(colour.get(ch) for ch in ("r", "g", "b")):
            hue, sat = matter.hue_sat(*(int(colour.get(ch) or 0) for ch in ("r", "g", "b")))
            matter.color_hs(node, hue, sat - 3 if sat >= 3 else sat + 3)
            time.sleep(matter.GAP_S)
            matter.color_hs(node, hue, sat)
        elif look.get("colorTemInKelvin"):
            kelvin = int(look["colorTemInKelvin"])
            matter.color_temp(node, kelvin + 300)
            time.sleep(matter.GAP_S)
            matter.color_temp(node, kelvin)
        return True
    except Exception:
        return False


def _look_again(room: str, saved: dict) -> None:
    """After a show has put the room back, check each lamp bulb's light, and
    once more if one was wrong. It costs one cloud read for a bulb each
    time. It stops when another show starts."""
    done = 0.0
    for wait in LOOK_AGAIN_S:
        time.sleep(max(0.0, wait - done))
        done = wait
        try:
            if showing(room) or cloud.usage_today()["remaining"] < CLOUD_FLOOR:
                return
        except Exception:
            return
        mended: list[str] = []

        def check(name: str, look: dict) -> None:
            if _mend(name, look):
                mended.append(name)

        jobs = [threading.Thread(target=check, args=(name, look), daemon=True, name="wallshow-again")
                for name, look in saved.items() if look.get("transport") == "matter"]
        for th in jobs:
            th.start()
        for th in jobs:
            th.join(12)
        if not mended:
            return


def _remember(room: str, saved: dict | None, show: str | None = None, until: float | None = None,
              held=None) -> None:
    """Keep the look from before the show on disk while it plays. The record
    also names the show, when it ends and the lights it holds: the watcher
    reads the first two (his_show), and a server that starts again reads
    the third (_recover)."""
    try:
        try:
            kept = json.loads(SAVED_FILE.read_text())
        except (OSError, ValueError):
            kept = {}
        if saved is None:
            kept.pop(room, None)
        else:
            row: dict = {"at": time.time(), "saved": saved}
            if show:
                row["show"] = show
            if until:
                row["until"] = until
            if held is not None:
                row["lights"] = sorted(held)
            kept[room] = row
        if kept:
            SAVED_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = SAVED_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(kept, default=str))
            tmp.replace(SAVED_FILE)
        else:
            SAVED_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def his_show(room: str | None = None) -> str | None:
    """The show he started that plays in this room, or None. It reads the
    record on disk, so it answers in any process: the watcher's mood clock
    runs where no show plays, and its look used to end a show he had
    started (2026-10-21 audit). A screensaver's show is not his, and a
    record whose show is past its end is a server that died: neither counts."""
    try:
        where = _room(room)
        kept = json.loads(SAVED_FILE.read_text())
    except (OSError, ValueError):
        return None
    row = kept.get(where) if isinstance(kept, dict) else None
    show = row.get("show") if isinstance(row, dict) else None
    if not isinstance(show, str) or show.startswith(THEME_PREFIX):
        return None
    try:
        until = float(row.get("until") or 0.0)
    except (TypeError, ValueError):
        return None
    return show if until > time.time() else None


# Set while no recovery runs. A show started in the seconds after a restart
# used to start beside recover(): its restores landed on the new show's bulbs
# (each one let go of the show as if Chris had set it), the new show saved
# half-restored colours as the look to go back to, and the unlink at the end
# erased the new show's record (2026-10-21 audit). start() waits for it.
_recovered = threading.Event()
_recovered.set()
RECOVER_WAIT_S = 30.0
AFTER_WAIT_S = 30.0     # the longest a new show waits for the last one to put the room back


def recover_in_background() -> threading.Thread:
    """The server's way in: marked as running before the thread starts, so a
    start() that comes in first still waits."""
    _recovered.clear()
    t = threading.Thread(target=recover, name="wallshow-recover", daemon=True)
    t.start()
    return t


def recover() -> dict:
    """Server start: a show the last server was playing when it stopped never
    put the room back. Do that now, from the look kept on disk."""
    _recovered.clear()
    try:
        return _recover()
    finally:
        _recovered.set()


def _recover() -> dict:
    try:
        kept = json.loads(SAVED_FILE.read_text())
    except (OSError, ValueError):
        return {"ok": True, "recovered": []}
    back = []
    for room, row in (kept if isinstance(kept, dict) else {}).items():
        saved = row.get("saved") if isinstance(row, dict) else None
        if not isinstance(saved, dict):
            continue
        if not devmode.faking("lights"):
            try:
                for member in cast(room):
                    if "points" in member and member["name"] in saved:
                        strip.end(member["light"]["ip"])
            except Exception:
                pass
            # A lamp bulb plays its program by itself, and the living room PC
            # starts it again at every round. That must end before the room
            # is put back. A bulb the show held that has no look to go back
            # to (it did not answer when the show read the room) gets a warm
            # white, which ends its program: let go and nothing more, it
            # played on for good (2026-10-21 audit). A bulb he took back
            # in the middle is in neither list, and is his.
            try:
                held = row.get("lights")
                names = set(saved) | (set(held) if isinstance(held, list) else set())
                addrs = {b["name"]: lampble.address(b["device"]) for b in lamps.bulbs(room) if b["name"] in names}
                lampble.let_go(sorted(a for a in addrs.values() if a),
                               ends=sorted(a for n, a in addrs.items() if a and n not in saved))
            except Exception:
                pass
        _restore(saved)
        back.append(room)
    try:
        SAVED_FILE.unlink(missing_ok=True)
    except OSError:
        pass
    return {"ok": True, "recovered": back}


class _Run:
    """One show in one room, on its own thread."""

    def __init__(self, room: str, name: str, seconds: float, leave_out=()) -> None:
        self.room, self.name = room, name
        self.fn, self.was = SHOWS[name]["fn"], None
        # `leave_out` names lights another sender drives while this show
        # plays: the living room PC streams the strip from its screen.
        self.left_out = set(leave_out)
        self.cast = [m for m in cast(room) if m["name"] not in self.left_out]
        self.live = list(self.cast)
        self.fake = devmode.faking("lights")
        self.halt = threading.Event()
        self.mutex = threading.Lock()
        self.saved: dict = {}
        self.stamp: dict[str, float] = {}       # each light's claim when the show took it
        self.yielded: set[str] = set()
        self.leave: set[str] = set()            # lights a stop must not put back
        self.sent: dict[str, tuple] = {}
        self.scened: dict[str, str] = {}        # a cloud light, and the show whose scene it plays
        self.followers: dict[str, threading.Thread] = {}    # a Matter bulb, and the thread that feeds it
        self.player: lampble.Player | None = None           # the lamp bulbs that play the show by themselves
        self.programmed: set[str] = set()       # the bulbs the player holds
        self.scores: list[dict] = []            # the show as a program, and where each light is in its loop
        self.score_due: float | None = None     # when the program is to be written again (a new speed, a new show)
        self.away: set[str] = set()             # cloud lights Govee says are off the Wi-Fi
        self.held: set[str] = set()             # cloud lights that have their one colour of this show
        self.began = self.switched = time.time()
        self.until = self.began + seconds
        # Where the picture is: (seconds into the show when the speed was
        # last set, the picture's own time at that moment, the speed).
        self.clock = (0.0, 0.0, speed(room))
        self.frames = 0
        self.cloud_note: str | None = None
        self.taken: set[str] = set()            # the lights read and started: the slow ones join late
        self.taking: threading.Thread | None = None     # the thread that reads and starts the slow ones
        self.froms: dict[str, RGB] = {}         # what each light wore, where the show comes in from
        self.screen: dict[str, tuple[float, list]] = {}     # a strip, and the TV's last colours for it
        self.strip_cols: dict[str, list] = {}   # a strip, and the last picture the show sent it: it glides from there at the end
        self.screen_w: dict[str, tuple[float, float]] = {}  # a strip, how much of the screen it wears, and when
        self.after: _Run | None = None          # the last show in the room, if it was still ending
        self.over = False                       # set when the show begins to end: its record is not written again
        self.thread = threading.Thread(target=self._play, daemon=True,
                                       name=f"wallshow-{room}")

    def _keep(self) -> None:
        """Write this show's record to disk. The caller holds self.mutex.
        Nothing once the show has begun to end: its end erases the record,
        and a late write would leave a show on disk that is not playing."""
        if not self.over:
            _remember(self.room, self.saved, self.name, self.until, [m["name"] for m in self.live])

    # -- taking and giving back
    def _unfed(self, members: list[dict]) -> list[dict]:
        """The lights a screensaver's show may take. Such a show never feeds
        a lamp bulb live colours over Matter: fed that way a bulb moves in
        steps Chris called jagged (see _feed). So a lamp bulb the living
        room PC cannot give a program stays out of it from the start. It is
        not read, claimed, powered or sent anything, and keeps its look.
        Until 2026-10-21 such a bulb was fed live colours when the PC had
        no sender (audit). A show he starts takes every light."""
        if self.fake or not self.name.startswith(THEME_PREFIX) or not any(m.get("matter") for m in members):
            return members
        way = self.player is not None or lampble.door() is not None
        out = [m for m in members if not m.get("matter") or (way and lampble.address(m["light"].get("id")))]
        left = [m for m in members if not any(m is o for o in out)]
        if left:
            with self.mutex:
                self.live = [m for m in self.live if not any(m is x for x in left)]
            # Out of this show, as a light he took back is: a show he starts
            # next takes it again (switch).
            self.yielded.update(m["name"] for m in left)
        return out

    def _take(self, members: list[dict]) -> list[dict]:
        """Read these lights, mark them as the show's, and wake them.
        Answers the lights it took."""
        members = self._unfed(members)
        if not members:
            return []
        names = [m["name"] for m in members]
        # A glide still running on one of them (a look, a hand-back) stops:
        # its next step would land in the show.
        fade.cancel(names)
        # A lamp whose plug is off has no power: switch it on, and its bulbs
        # join the show when they are back on the Wi-Fi.
        if any(m["light"].get("group") for m in members):
            lights.power_lamps(self.room)
        saved = _snapshot(names)
        if self.halt.is_set():
            return []                       # stopped while they were read: nothing was changed
        # The show is a room command, so stamp it: any other borrower of
        # these lights lets go. Our own stamp must not block our own
        # restore, so the snapshot carries it.
        lights.claim(names)
        for name in names:
            self.stamp[name] = lights.claimed_at(name)
            if name in saved:
                saved[name]["_claimed_at"] = self.stamp[name]
        with self.mutex:
            self.saved.update(saved)
            self._keep()
        own = self._programs(members)
        for m in members:
            light = m["light"]
            try:
                if "points" in m:
                    for take in list(_strip_takers):
                        try:
                            take(self.room, m["name"])
                        except Exception:
                            pass
                    lights.apply(light, on=True, brightness=strip.BRIGHTNESS)
                    if not self.fake:
                        time.sleep(0.1)     # see strip.Sync._begin_locked
                        strip.begin(light["ip"])
                elif m["fast"] and not self.fake:
                    lan.turn(light["ip"], True)
                elif m["name"] in own:
                    pass                    # it plays the show by itself
                elif m.get("matter") and self.name.startswith(THEME_PREFIX):
                    pass                    # never fed live colours (_unfed): the PC went away in between
                elif m.get("matter"):
                    th = threading.Thread(target=self._follow, args=(m,), daemon=True,
                                          name="wallshow-matter")
                    self.followers[m["name"]] = th
                    th.start()
                elif not m["fast"]:
                    # A bulb's own scene plays at the level the bulb has, so
                    # the level is set first, the way the strip's is.
                    level = {"brightness": 100} if SHOWS[self.name].get("scene") else {}
                    self.away.discard(m["name"])
                    if lights.apply(light, on=True, **level).get("offline"):
                        self.away.add(m["name"])
            except Exception:
                pass
        self._scenes(members)
        with self.mutex:
            self.taken.update(names)
        return members

    # -- the lamp bulbs' own programs
    #
    # A lamp bulb draws a program of its own far finer than any feed of
    # colours (homectl/lampprog.py). So the show's row of colours is written
    # as one program, the loop down the row and back, and every bulb plays
    # that loop from its own place in it: a bulb lower in a lamp is a little
    # behind the one above, so the colour flows down. (In a show that rises
    # it is a little ahead, and in a show whose lamps take turns the right
    # lamp is half a loop behind the left one: _rows.) The strip behind the TV
    # is fed the same loop by this machine, so the wall stays one picture.
    #
    # In a show of bands (Northern lights) each height has a program of its
    # own, and all of them take the same time (lampprog.compile_bands). A
    # bulb plays the program of its height. A piece of the strip between two
    # heights wears a mix of the two.
    #
    # A "score" is that program with the moment it starts to count and where
    # in the loop each light is at that moment. A new speed is a new score:
    # the same colours with other speeds, begun at the place in the loop
    # where each light is, so nothing jumps.
    def _programs(self, members: list[dict]) -> set[str]:
        """Hand the lamp bulbs among these lights to the living room PC,
        which gives each bulb its program over Bluetooth. Answers the names
        it took. None when the room is pretend, the show has no row of
        colours, or this machine has no way to the PC: those bulbs are fed
        over Matter. A bulb the PC cannot reach comes back through _feed."""
        if self.fake or not SHOWS[self.name].get("codes"):
            return set()
        wanted = [(m, lampble.address(m["light"].get("id"))) for m in members if m.get("matter")]
        wanted = [(m, addr) for m, addr in wanted if addr]
        if not wanted:
            return set()
        if self.player is None:
            way = lampble.door()
            if way is None:
                return set()
            self.player = lampble.Player(way, self.until, on_lost=self._feed, on_taken=self._taken)
        for m, addr in wanted:
            self.player.add(m["name"], addr)
            self.programmed.add(m["name"])
            # The bulb is switched on and given the show's level the usual
            # way. A program plays at the level the bulb has.
            threading.Thread(target=matter.brightness, args=(m["matter"], MATTER_LEVEL), daemon=True,
                             name="wallshow-level").start()
            with self.mutex:
                if m["name"] in self.saved:
                    # A bulb that is only switched off keeps its program, and
                    # the next plain "on" would start it again (see _still).
                    self.saved[m["name"]]["_scene"] = True
        with self.mutex:
            self._keep()
        self.score_due = 0.0
        return {m["name"] for m, _ in wanted}

    def _loop_s(self) -> float:
        """How long the row takes to pass a bulb, down and back, at his speed."""
        pace = self.clock[2] * SHOWS[self.name].get("pace", 1.0)
        return 2.0 * PASS_S / (SPAN * max(pace, 0.01))

    def _score(self, at: float) -> bool:
        """Write the show as a program that counts from the moment `at`.
        Each light goes on from the place in the loop where it is."""
        spec = SHOWS[self.name]
        codes = spec.get("codes")
        if not codes:
            return False
        try:
            if spec.get("bands"):
                each = lampprog.compile_bands([[_bytes(_c(code)) for code in band] for band in spec["bands"]],
                                              self._loop_s())
                program = each[0]       # every band's loop takes the same time: the first keeps it for all
            else:
                each, program = (), lampprog.compile_show([_bytes(_c(code)) for code in codes], self._loop_s())
        except ValueError:
            return False
        last = self.scores[-1] if self.scores else None
        lay = (bool(spec.get("up")), bool(spec.get("turns")), spec.get("lay"))
        places = {}
        for m in self.cast:
            if "points" in m:
                places.update({(m["name"], j): point for j, point in enumerate(m["points"])})
            else:
                places[m["name"]] = m["point"]
        rows = {key: _rows(x, y, *lay) for key, (x, y) in places.items()}
        bands = {}
        for key, (_, y) in places.items() if each else ():
            (i, j), f = _band(y, len(each))
            bands[key] = (each[i], each[j], f)
        base = {}
        for key, down in rows.items():
            if last is None or key not in last["base"]:
                # A light this far along the row is this far behind in the loop.
                base[key] = (-down / 2.0 * program.loop_s) % program.loop_s
                continue
            was = last["base"][key] + at - last["at"]
            if last["show"] == self.name and last["program"].points == program.points:
                base[key] = program.when(*last["program"].place(was))      # the same place, at the new speed
            else:
                # Another show: the same part of the loop. A show that lays
                # the lights along its row another way (Lava) moves each
                # light to its place in the new lay.
                moved = (last["rows"].get(key, down) - down) / 2.0
                base[key] = ((was / last["program"].loop_s + moved) % 1.0) * program.loop_s
        score = {"at": at, "program": program, "base": base, "show": self.name, "rows": rows, "bands": bands,
                 "cross": last is not None and last["show"] != self.name, "asked": self._loop_s()}
        self.scores = self.scores[-2:] + [score]
        return True

    def _scored(self, key, moment: float) -> RGB | None:
        """The colour a light shows at a moment, by the program. None for a
        light the program does not know, and when there is no program."""
        scores = self.scores
        if not scores:
            return None
        at = len(scores) - 1
        while at > 0 and scores[at]["at"] > moment:
            at -= 1

        def colour(score: dict) -> RGB:
            s = score["base"][key] + moment - score["at"]
            band = score["bands"].get(key)
            if band is None:
                got = score["program"].at(s)
            else:
                first, second, f = band
                got = first.at(s) if f <= 0 else tuple(a + (b - a) * f for a, b in zip(first.at(s), second.at(s)))
            return tuple(lampprog.plain(ch) / 255 for ch in got)   # type: ignore

        if key not in scores[at]["base"]:
            return None
        now = colour(scores[at])
        since = moment - scores[at]["at"]
        if scores[at]["cross"] and at > 0 and since < CROSS_S and key in scores[at - 1]["base"]:
            now = _mix(colour(scores[at - 1]), now, since / CROSS_S)
        return now

    def _conduct(self, now: float) -> None:
        """The show's own thread calls this at every tick. When a program
        is due (the show began, a new speed, another show, a bulb came
        back) it is written and handed to the bulbs."""
        due = self.score_due
        if due is None or now < due or (self.player is None and not self.scores):
            return
        self.score_due = None
        again = bool(self.scores)
        last = self.scores[-1] if again else None
        # The same show at the same speed, by the loop that was asked for: the
        # loop a bulb plays is a little off it, as a program has whole ticks.
        asked = last.get("asked", last["program"].loop_s) if last is not None else 0.0
        same = (last is not None and last["show"] == self.name
                and abs(asked - self._loop_s()) < 0.02 * asked)
        at = None
        if not same:
            at = now + PROGRAM_AHEAD_S if again else self.began
            if not self._score(at):
                # A show with no row of colours: the bulbs are fed the old way.
                for name in sorted(self.programmed):
                    self._unprogram(name)
                    self._feed(name)
                return
        if self.player is None:
            return                          # no bulb plays it yet: the strip follows the new score alone
        score = self.scores[-1]
        self.player.until = self.until
        # In a show of bands a bulb plays the program of the band it is on.
        each = {n: (second if f >= 0.5 else first) for n, (first, second, f) in score["bands"].items()
                if n in self.programmed}
        # In a theme whose lamps flash with the screen, each bulb plays its
        # own round on the beat of the living room PC's clock.
        wall = {}
        for n, part in self._beats().items():
            if n in self.programmed:
                each[n], wall[n] = part.program, part.offset_s
        self.player.play(score["program"], {n: s for n, s in score["base"].items() if n in self.programmed},
                         score["at"], at=at if again else None, each=each, wall=wall)

    def _beats(self) -> dict:
        """{bulb name: its part} when the show is a theme whose lamp bulbs
        flash with the screen (homectl/themebeats.py), else {}. A bulb's
        part follows from where it sits: which lamp, and how high."""
        theme = SHOWS[self.name].get("beats")
        if not theme:
            return {}
        parts = themebeats.bulbs(theme)
        out = {}
        for m in self.cast:
            if m.get("matter") and "point" in m:
                part = parts.get(themebeats.place(*m["point"]))
                if part is not None:
                    out[m["name"]] = part
        return out

    def _feed(self, name: str) -> None:
        """The living room PC could not give this bulb its program. It is
        fed over Matter instead, the way every lamp bulb was before."""
        self.programmed.discard(name)
        if self.name.startswith(THEME_PREFIX):
            # A screensaver's show is not one he asked for, so it never feeds
            # a lamp bulb live colours: fed that way a bulb moves in steps he
            # called jagged. The bulb goes back to how it looked instead.
            with self.mutex:
                member = next((m for m in self.live if m["name"] == name), None)
                if member is None:
                    return
                self.live.remove(member)
                look = self.saved.pop(name, None)
                self._keep()
            self.yielded.add(name)
            if look and not self.halt.is_set():
                threading.Thread(target=_back, args=(name, look), daemon=True, name="wallshow-back").start()
            return
        with self.mutex:
            member = next((m for m in self.live if m["name"] == name and m.get("matter")), None)
        if member is None or self.halt.is_set() or name in self.followers:
            return
        th = threading.Thread(target=self._follow, args=(member,), daemon=True, name="wallshow-matter")
        self.followers[name] = th
        th.start()

    def _taken(self, name: str) -> None:
        """Somebody set this bulb with something that is not Jarvis (the
        Govee app): the bulb no longer plays its program. It is theirs, as
        a light he sets by hand is his."""
        self.programmed.discard(name)
        with self.mutex:
            member = next((m for m in self.live if m["name"] == name), None)
            if member is None:
                return
            self.live.remove(member)
            self.saved.pop(name, None)
            self._keep()
        self.yielded.add(name)

    def _unprogram(self, name: str) -> bool | None:
        """This bulb leaves the show on the colour it shows now. One plain
        colour over Bluetooth ends its program, and the PC lets it go. None
        for a bulb that plays no program, False when the PC did not answer."""
        if self.player is None or name not in self.programmed:
            return None
        self.programmed.discard(name)
        part = self._beats().get(name)
        if part is not None:
            return self.player.freeze(name, themebeats.colour(part, time.time() * 1000))
        colour = self._scored(name, time.time())
        return self.player.freeze(name, _bytes(colour) if colour else None)

    def _wakes(self) -> int:
        """How many wakes of a lamp bulb go by between two of its colours.
        A fade aims at where the picture will be when the fade ends, so it
        rounds the corner where the row of colours turns back. A fast show
        gets short fades, to keep that corner small. A slow show gets long
        ones: fewer joins, and the bulb is left alone for longer."""
        pace = self.clock[2] * SHOWS[self.name].get("pace", 1.0)
        run = PASS_S / (SPAN * max(pace, 0.01))     # seconds for the whole row to pass one bulb
        fewest, most = MATTER_WAKES
        return max(fewest, min(most, int(run / MATTER_LOOK / MATTER_WAKE_S) - 1))

    def _hold(self, moment: float, mine, clock) -> bool:
        """Wait for a moment. False when the bulb left the show, or he moved
        the Speed bar, before it came."""
        while True:
            left = moment - time.time()
            if left <= 0:
                return True
            if self.clock is not clock or not mine():
                return False
            time.sleep(min(0.05, left))

    def _follow(self, member: dict) -> None:
        """Feed one Matter bulb the picture: the level once, a wait, one
        plain colour, and then a chain of fades that keeps time with the
        bulb. Each colour lands when the bulb's Wi-Fi wakes. It is the
        picture at the moment its fade would end, and the next colour lands
        one wake before that moment, so the light is always on its way
        somewhere and never stands still. See MATTER_WAKE_S."""
        node, name = member["matter"], member["name"]
        last, misses, strays = None, 0, 0
        wake = None         # a moment this bulb woke: an answer comes just after a wake
        due = 0.0           # the next colour lands no sooner than this
        ends = 0.0          # when the fade now running is over

        def mine() -> bool:
            if self.halt.is_set():
                return False
            with self.mutex:
                return any(m is member for m in self.live)

        try:
            if not matter.brightness(node, MATTER_LEVEL):   # switches the bulb on too
                misses = 1
            if self.halt.wait(MATTER_SETTLE_S):
                return
            while mine():
                clock, now = self.clock, time.time()
                every, steps = 0, 0
                if wake is None:
                    land = now + MATTER_WAKE_S / 2      # the first colour is a plain one
                else:
                    every = self._wakes()
                    steps = math.ceil((every + 1) * MATTER_WAKE_S / MATTER_TICK_S)
                    # The first wake far enough off that the command is
                    # waiting at the router when it comes.
                    soonest = max(due, now + MATTER_AHEAD_S)
                    land = wake + math.ceil((soonest - wake) / MATTER_WAKE_S - 0.01) * MATTER_WAKE_S
                    if not self._hold(land - MATTER_AHEAD_S, mine, clock):
                        due = 0.0       # a new speed: aim again at the next wake
                        continue
                over = land + steps * MATTER_TICK_S
                rgb, _ = _split(self._colour(*member["point"], over + MATTER_TICK_S / 2 - self.began,
                                             time.time(), name))
                want = None if rgb is None else _hues(*rgb)
                if want is None or want == last:
                    due = land + MATTER_WAKE_S
                    if wake is None:
                        self.halt.wait(0.1)
                    continue
                if not matter.color_hs(node, *want, fade_s=steps / 10):
                    misses += 1
                    if misses >= MATTER_MISSES:
                        # The bulb stopped answering here. Govee's cloud still
                        # reaches it, so it takes the picture slowly, like a cloud light.
                        member["matter"] = None
                        self._scenes([member])
                        return
                    self.halt.wait(0.5)
                    continue
                heard = time.time() - MATTER_ANSWER_S
                misses, last = 0, want
                ends = max(over, heard + steps * MATTER_TICK_S)
                # A quarter of a wake early, so a small move of `wake` below
                # does not push the next colour a whole wake on.
                due = land + (every - 0.25) * MATTER_WAKE_S
                # An answer comes just after a wake, so each one says when
                # this bulb wakes. One that came at another moment (the bulb
                # looked in between its wakes) is left out, unless three in
                # a row say the rhythm itself has moved.
                if wake is None:
                    wake = heard
                    continue
                wake += round((heard - wake) / MATTER_WAKE_S) * MATTER_WAKE_S
                off = heard - wake
                if abs(off) < MATTER_WAKE_S / 5:
                    wake, strays = wake + 0.3 * off, 0
                else:
                    strays += 1
                    if strays >= 3:
                        wake, strays = heard, 0
        finally:
            # The show let this bulb go, most likely in the middle of a fade.
            # A level or a white sent into a fade is lost, so the fade is
            # stopped first (_rest waits for this).
            if time.time() < ends:
                if matter.stop_colour(node):
                    _ended[name] = time.time()
                    time.sleep(matter.GAP_S)
                else:
                    time.sleep(max(0.0, min(MATTER_REST_S - 2.0, ends - time.time())))

    def _rest(self, name: str) -> None:
        """Wait for a Matter bulb's last command to be answered and its last
        fade to end, so nothing of the show lands on top of what comes next
        and nothing that comes next is lost in a fade."""
        th = self.followers.pop(name, None)
        if th is not None and th is not threading.current_thread():
            # A bulb's answer can take two seconds. On the first real show
            # (2026-10-10) a two second wait let a late level land after the
            # room was put back, and two bulbs stayed at 66%.
            th.join(MATTER_REST_S)

    def _scenes(self, members: list[dict]) -> None:
        """Start each cloud light's own moving scene for this show. A light
        is marked before its call is made, so the slow colours below never
        land on top of a scene that is about to start."""
        want = SHOWS[self.name].get("scene")
        for m in members:
            name = m["name"]
            if m["fast"] or m.get("matter") or name in self.away or m["light"].get("driver") != "govee":
                continue
            if not want:
                self.scened.pop(name, None)
                continue
            self.scened[name] = self.name
            threading.Thread(target=self._scene, args=(m, self.name, want),
                             daemon=True, name="wallshow-scene").start()

    def _scene(self, member: dict, show: str, want: str) -> None:
        name, light = member["name"], member["light"]
        ok = False
        try:
            if cloud.usage_today()["remaining"] >= CLOUD_FLOOR:
                ok = cloud.scene(light["id"], light["model"], want).get("code") == 200
        except Exception:
            ok = False
        with self.mutex:
            if not ok:
                # No such scene for this model, or Govee said no: the light
                # takes the picture's colour slowly instead.
                if self.scened.get(name) == show:
                    self.scened.pop(name, None)
            elif name in self.saved and not self.saved[name].get("_scene"):
                self.saved[name]["_scene"] = True
                self._keep()

    def _let_go(self, member: dict, before: dict | None = None) -> None:
        """He set this light by hand: it leaves the show wearing what he
        asked for. A frame can land on top of his command in the moment
        between the two, so what he asked for is sent once more. A bulb in
        its own scene keeps moving unless it is given a colour, so a change
        that names none (a brightness) gets the colour from before the show."""
        name, light = member["name"], member["light"]
        self.yielded.add(name)
        self._rest(name)
        # A bulb in its own program keeps moving too, unless the plain
        # colour that ends the program reached it.
        moving = self._unprogram(name) is False
        if "points" in member:
            if self.fake:
                devmode.end_segments([name])
            else:
                strip.end(light["ip"])
        look = dict(lights.claimed_look(name) or {})
        if ((self.scened.pop(name, None) or moving) and look.get("on") is not False
                and not (look.get("color") or look.get("color_temp"))):
            look.update(_plain(before))
        if look:
            try:
                lights.apply(light, **look)
            except Exception:
                pass

    def release(self, name: str) -> None:
        """A change that is not the show's is about to go to this Matter
        bulb: he set it by hand. The bulb is in the middle of a fade, and a
        level sent into a fade is lost (lights.before_matter). So the bulb
        leaves the show here, and its fade is ended, before the change is
        sent. The caller sends the change: nothing is put back here, and
        the show does not put the bulb back at its end."""
        if threading.current_thread() is self.thread:
            return
        with self.mutex:
            member = next((m for m in self.live if m["name"] == name and m.get("matter")), None)
            if member is None:
                return
            self.live.remove(member)
            self.saved.pop(name, None)
            self._keep()
        self.yielded.add(name)
        self._rest(name)
        self._unprogram(name)

    def _check_claims(self) -> None:
        with self.mutex:
            # A light that is still being read has no stamp yet, and is not his.
            taken = [m for m in self.live if m["name"] in self.stamp
                     and lights.claimed_at(m["name"]) > self.stamp[m["name"]]]
            before = {}
            for m in taken:
                self.live.remove(m)
                before[m["name"]] = self.saved.pop(m["name"], None)
            if taken:
                self._keep()
        for m in taken:
            self._let_go(m, before.get(m["name"]))

    def switch(self, name: str, seconds: float) -> None:
        """Another show, without stopping: the old picture fades into the
        new one, and a light he had taken back joins in again."""
        now = time.time()
        with self.mutex:
            back = [m for m in self.cast if m["name"] in self.yielded]
            staying = list(self.live)
            if name != self.name:
                self.held = set()   # a cloud light takes one colour of the new show
            self.was, self.fn, self.name = self.fn, SHOWS[name]["fn"], name
            self.switched, self.until = now, now + seconds
        if self.player is not None or self.scores:
            self.score_due = now
        self._scenes(staying)
        # A light another sender drove (the living room PC streams the strip
        # while a theme plays) joins a show that is not that theme's.
        joining = [] if name.startswith(THEME_PREFIX) else [m for m in cast(self.room) if m["name"] in self.left_out]
        if joining:
            self.left_out = set()
            _pc_lets_go(self.room)
            took = self._take(joining)
            with self.mutex:
                self.cast.extend(joining)
                self.live.extend(took)
        if back:
            # A screensaver's show leaves out a lamp bulb it would have to
            # feed (_unfed): only the lights _take took join.
            took = self._take(back)
            with self.mutex:
                for m in took:
                    self.yielded.discard(m["name"])
                    self.live.append(m)
        with self.mutex:
            self._keep()            # the record names the show that plays now, and its end

    # -- the picture
    def pace(self, value: float) -> None:
        """A new speed, from now on. The picture goes on from where it is."""
        t = time.time() - self.began
        since, where, old = self.clock
        self.clock = (t, where + (t - since) * old, value)
        if self.player is not None or self.scores:
            self.score_due = time.time() + PACE_SETTLE_S

    def _colour(self, x: float, y: float, t: float, now: float, key=None) -> RGB:
        """The picture at a place, t seconds into the show. `key` names the
        light: when the lamp bulbs play a program, every light takes the
        program's colour, so the wall stays one picture. In a theme that
        paints every light, each light wears the screen beside it at that
        moment of the hour, as the TV draws it: his speed does not move it."""
        paint = SHOWS[self.name].get("paint")
        if paint is not None and getattr(paint, "absolute", False):
            # The New Year countdown reads the whole time, and how bright a
            # moment is belongs to its picture.
            return self._fade_in(tuple(ch / 255 for ch in paint(x, y, self.began + t)), t, key)     # type: ignore
        if paint is not None:
            got = paint(x, y, (self.began + t) % 3600.0)
            return self._fade_in(_full(tuple(ch / 255 for ch in got)), t, key)     # type: ignore
        if key is not None and self.scores:
            scored = self._scored(key, self.began + t)
            if scored is not None:
                return self._fade_in(scored, t, key)
        since, where, pace = self.clock
        at = where + (t - since) * pace     # the picture's own time: it runs at his speed
        colour = self.fn(x, y, at)
        if self.was is not None:
            f = (now - self.switched) / CROSS_S
            if f < 1.0:
                colour = _mix(self.was(x, y, at), colour, f)
            else:
                self.was = None
        return self._fade_in(colour, t, key)

    def _fade_in(self, colour: RGB, t: float, key) -> RGB:
        """The first moments of a show: each light goes from what it wore to
        the picture. The picture moves from the first frame, so a tap is
        seen at once, and the room never goes dark first."""
        if t >= FADE_IN_S:
            return colour
        name = key[0] if isinstance(key, tuple) else key
        if name is None:
            return _dim(colour, t / FADE_IN_S)
        return _mix(self._from(name), colour, max(0.0, t) / FADE_IN_S)

    def _from(self, name: str) -> RGB:
        """What a light wore before the show, as one colour at its
        brightness. Black for a light that was off, or that nobody read."""
        got = self.froms.get(name)
        if got is not None:
            return got
        with self.mutex:
            look = dict(self.saved.get(name) or {})
        got = (0.0, 0.0, 0.0)
        if look.get("on"):
            colour = look.get("color") if isinstance(look.get("color"), dict) else None
            try:
                if colour and any(colour.get(ch) for ch in ("r", "g", "b")):
                    rgb = tuple(_clamp(float(colour.get(ch) or 0) / 255) for ch in ("r", "g", "b"))
                else:
                    rgb = tuple(ch / 255 for ch in devmode.kelvin_to_rgb(int(look.get("colorTemInKelvin") or 2700)))
                got = _dim(rgb, _clamp(float(look.get("brightness") or 100) / 100))     # type: ignore
            except (TypeError, ValueError):
                got = (0.0, 0.0, 0.0)
        if name in self.taken:
            self.froms[name] = got      # read once it is known for certain
        return got

    def _play(self) -> None:
        try:
            if self.after is not None:
                # The last show is still putting the room back. This one
                # reads the room after that, so it never saves half-restored
                # colours as the look to go back to (start).
                self.after.thread.join(AFTER_WAIT_S)
                self.after = None
            if self.halt.is_set():
                return
            # A tap must move the room at once (Chris, 2026-10-14: "when I
            # click an animation it starts immediately"). A strip and a bulb
            # on the local network are read in a moment, and play from the
            # first frame. A lamp bulb and a cloud light take seconds to
            # read, and the lamp bulbs seconds more to link: they are read
            # and started from a thread of their own, and join as they come.
            # Before, every light waited for the slowest read.
            quick = [m for m in self.live if m["fast"]]
            later = [m for m in self.live if not m["fast"]]
            if later:
                self.taking = threading.Thread(target=self._take, args=(later,), daemon=True,
                                               name="wallshow-take")
                self.taking.start()
            if quick:
                self._take(quick)
            slow_at, slow_i, tick = 0.0, 0, 0
            bulb_at = check_at = 0.0
            self.began = time.time()
            # The lamp bulbs will play the show as a program, and the strip
            # wears the program's colours (see _score). The program is
            # written now, not when the bulbs are linked, so the strip plays
            # it from its first frame and never changes picture on the way.
            if (not self.fake and any(m.get("matter") for m in self.cast)
                    and SHOWS[self.name].get("codes") and lampble.door() is not None):
                self._score(self.began)
            while not self.halt.is_set():
                now = time.time()
                t = now - self.began
                if now >= self.until:
                    break
                if now >= check_at:
                    check_at = now + CHECK_S
                    self._check_claims()
                self._conduct(now)
                with self.mutex:
                    live = list(self.live)
                if not live and not (self.left_out and self.name.startswith(THEME_PREFIX)):
                    break       # a theme whose strip the PC drives plays on with no light of its own
                sim: dict = {}
                bulb_due = now >= bulb_at
                if bulb_due:
                    bulb_at = now + BULB_S
                    gap = newyear.bulb_gap(SHOWS[self.name].get("theme"), now)
                    if gap:     # the countdown: on the whole and half seconds of the clock
                        t += newyear.LAN_LEAD_S
                        early = newyear.LAN_LEAD_S - newyear.PICTURE_LATE_S
                        bulb_at = (math.floor((now + early + 0.01) / gap) + 1) * gap - early
                for m in live:
                    name, light = m["name"], m["light"]
                    if "points" in m:
                        cols = [_bytes(self._colour(x, y, t, now, (name, j))) for j, (x, y) in enumerate(m["points"])]
                        cols = self._screened(name, cols, now)
                        if self.fake:
                            sim[name] = {"segments": cols, "points": m["points"]}
                        else:
                            strip.frame(light["ip"], cols)
                            self.strip_cols[name] = cols
                    elif m["fast"] and bulb_due:
                        rgb, level = _split(self._colour(*m["point"], t, now, name))
                        last = self.sent.get(name, (None, None, 0.0))
                        rgb = rgb or last[0] or (255, 255, 255)
                        stale = now - last[2] > RESEND_S
                        if self.fake:
                            sim[name] = {"rgb": rgb, "brightness": level}
                        else:
                            if stale or rgb != last[0]:
                                lan.color(light["ip"], *rgb, repeat=1)
                            if stale or level != last[1]:
                                lan.brightness(light["ip"], level, repeat=1)
                        if stale or (rgb, level) != last[:2]:
                            self.sent[name] = (rgb, level, now)
                if sim:
                    devmode.show_frame(sim)
                slow = [m for m in live if not m["fast"] and not m.get("matter")
                        and m["name"] in self.taken and m["name"] not in self.away
                        and m["name"] not in self.held
                        and self.scened.get(m["name"]) != self.name]
                if slow and now >= slow_at:
                    slow_at = now + CLOUD_GAP_S
                    member = slow[slow_i % len(slow)]
                    self._cloud(member, t, now)
                    self.held.add(member["name"])
                    slow_i += 1
                tick += 1
                self.frames = tick
                self.halt.wait(max(0.0, self.began + tick * TICK_S - time.time()))
        finally:
            self._end()

    def take_screen(self, name: str, cols: list) -> bool:
        """The TV's colours for one strip of this show. False for a light
        that is not a strip of this show, or a frame of the wrong length."""
        member = next((m for m in self.cast if m["name"] == name and "points" in m), None)
        if member is None or len(cols) != len(member["points"]):
            return False
        with self.mutex:
            self.screen[name] = (time.time(), list(cols))
        return True

    def _screened(self, name: str, cols: list, now: float) -> list:
        """The strip's frame: the show's colours, or the screen's when the TV
        sends them. The change is a glide of SCREEN_FADE_S each way, so the
        strip never jumps when the screensaver starts or stops sending."""
        with self.mutex:
            got = self.screen.get(name)
        fresh = got is not None and now - got[0] <= SCREEN_FRESH_S
        w, at = self.screen_w.get(name, (0.0, now))
        step = max(0.0, now - at) / SCREEN_FADE_S
        w = min(1.0, w + step) if fresh else max(0.0, w - step)
        self.screen_w[name] = (w, now)
        if w <= 0.0 or got is None:
            return cols
        screen = got[1]
        return [tuple(round(a + (b - a) * w) for a, b in zip(show, seen)) for show, seen in zip(cols, screen)]

    def _cloud(self, member: dict, t: float, now: float) -> None:
        """One colour to one cloud light, off the frame clock: the call
        takes about a second and the other lights must not wait for it."""
        try:
            if cloud.usage_today()["remaining"] < CLOUD_FLOOR:
                self.cloud_note = "Govee's daily limit is nearly spent, so the slow lights hold their colour"
                return
        except Exception:
            return
        # This light holds each colour for seconds, so it must not be handed
        # a moment that lasts a tenth of one (a lightning stroke). Of five
        # moments across the time it will hold, it gets the middle one by
        # brightness.
        moments = sorted((self._colour(*member["point"], t + CLOUD_EACH_S * k / 4, now, member["name"])
                          for k in range(5)), key=max)
        rgb, _ = _split(moments[2])
        if rgb is None:
            return
        steady = getattr(SHOWS[self.name].get("paint"), "steady", None)
        if steady is not None:
            # The New Year countdown: this light has one colour for the whole
            # show, so it is a warm one, not whatever moment it was asked at.
            rgb, _ = _split(tuple(ch / 255 for ch in steady))
        light = member["light"]
        threading.Thread(
            target=lambda: cloud.control(light["id"], light["model"], "color",
                                         {"r": rgb[0], "g": rgb[1], "b": rgb[2]}),
            daemon=True, name="wallshow-cloud").start()

    def _end(self) -> None:
        if self.left_out:
            threading.Thread(target=_pc_lets_go, args=(self.room,), daemon=True, name="wallshow-pc").start()
        if self.taking is not None and self.taking is not threading.current_thread():
            # The slow lights may still be read. Their looks must be in hand
            # before the room is put back.
            self.taking.join(SNAPSHOT_WAIT_S + 2.0)
        with self.mutex:
            live, saved = list(self.live), dict(self.saved)
            self.live = []
            self.over = True
        if self.player is not None:
            # Each bulb gets its look's colour over Bluetooth first. That
            # ends its program for certain, and the PC lets the bulb go.
            try:
                self.player.stop({name: saved.get(name) for name in self.programmed}, leave=self.leave)
            except Exception:
                pass
            self.programmed = set()
        for name in list(self.followers):
            self._rest(name)
        gliding: list[tuple[str, str, list]] = []
        for m in live:
            if "points" in m:
                try:
                    if self.fake:
                        devmode.end_segments([m["name"]])
                    elif (self.strip_cols.get(m["name"]) and m["name"] not in self.leave
                          and isinstance(saved.get(m["name"]), dict)):
                        # The picture glides to the look, then the stream ends
                        # (strip.glide_out). A look he chose (leave) sets the
                        # strip itself, so that stream ends at once.
                        gliding.append((m["name"], m["light"]["ip"], self.strip_cols[m["name"]]))
                    else:
                        strip.end(m["light"]["ip"])
                except Exception:
                    pass
        playing = {m["name"] for m in live}
        for name in self.leave:
            look = saved.pop(name, None)
            if name in self.scened and name in playing:
                _still(name, look)
        # A bulb that did not answer when the show began has no look to go
        # back to. It must still stop moving.
        for m in live:
            if m["name"] in self.scened and m["name"] not in saved and m["name"] not in self.leave:
                _still(m["name"], None)
        for name, ip, cols in gliding:
            if isinstance(saved.get(name), dict):
                saved[name] = dict(saved[name], _glide_from=(ip, cols))
        _restore(saved)
        # A show started while this one ended waits for it (_play), and its
        # record is its own: erased here, it was lost (2026-10-21 audit).
        with _lock:
            newer = _runs.get(self.room) not in (None, self)
        if not newer:
            _remember(self.room, None)
        if not self.fake and any(look.get("transport") == "matter" for look in saved.values()):
            threading.Thread(target=_look_again, args=(self.room, saved), daemon=True,
                             name="wallshow-again").start()
        with _lock:
            if _runs.get(self.room) is self:
                _runs.pop(self.room, None)
                _last[self.room] = {"show": self.name, "ended": time.time(),
                                    "frames": self.frames}


def _pc_lets_go(room: str) -> None:
    """The living room PC stops streaming the strip from its screensaver, so
    the strip is the Mini's (or his) at once, never two senders at a time."""
    if devmode.faking("lights") or config.resolve_room(room) != config.LIVING_ROOM:
        return
    try:
        gateway = Gateway.from_file()
        if gateway is not None:
            gateway.strip_off()
    except Exception:
        pass


# Who else may stream a strip, told before a show begins its own stream
# there: the living room PC copies the video to its strip (videosync.py).
_strip_takers: list = []


def before_strip(take) -> None:
    """Call `take(room, name)` before a show starts to stream the strip
    `name`. It must stop any other sender to that strip and return only
    once that sender's stop has gone out: a stop packet that lands after
    the show's start ends the show's stream too."""
    if take not in _strip_takers:
        _strip_takers.append(take)


def _release(name: str) -> bool:
    """lights.apply asks this before it sends a Matter bulb a change. A show
    that is feeding the bulb lets it go and stops its fade. True when a show
    stopped this bulb's fade a moment ago, by this call or at the show's
    end: lights then sends the colour as two changes."""
    with _lock:
        runs = list(_runs.values())
    for run in runs:
        run.release(name)
    return time.time() - _ended.pop(name, 0.0) < ENDED_KEEP_S


lights.before_matter(_release)


def start(show: str | None = None, room: str | None = None, minutes=None, speed=None,
          leave_out=()) -> dict:
    """Put a show on. A show already playing in the room fades into the new
    one, and the room still goes back to how it looked before the first.
    `speed` sets the room's speed too, as set_speed does. `leave_out` names
    lights the show must not take (a new show only: one already playing
    keeps its lights)."""
    name, where, secs = pick(show), _room(room), _seconds(minutes)
    _recovered.wait(RECOVER_WAIT_S)
    if speed not in (None, ""):
        set_speed(speed, where)
    with _lock:
        run = _runs.get(where)
    if run is not None and run.thread.is_alive() and not run.halt.is_set():
        previous = run.name
        run.switch(name, secs)
        if run.thread.is_alive() and not run.halt.is_set():
            _his_hand(name, where)
            return dict(status(where), started=True, switched_from=previous)
    with _lock:
        before = _runs.get(where)
        run = _Run(where, name, secs, leave_out)
        if not run.cast:
            return {"ok": False, "error": f"No light in the {where} can play a show."}
        # The last show may still be ending (a stop a moment ago, or its end
        # came while this one was asked for). Putting the room back takes
        # seconds: a bulb's last fade is waited for. Started beside it, the
        # new show read half-restored colours as the look to go back to, and
        # the old end then erased the new show's record (2026-10-21 audit).
        # So the new show begins when the old one is over (_play).
        if before is not None and before.thread.is_alive():
            run.after = before
        _runs[where] = run
        run.thread.start()
    _his_hand(name, where)
    return dict(status(where), started=True)


def _his_hand(name: str, where: str | None = None) -> None:
    """A show he starts is his hand on the lights, as a light he sets is
    (lights.set_light): the clock's mood leaves the room alone for a while
    after (ambient.mood_tick), as lightshow.py has always said. A
    screensaver's show is not his."""
    if not name.startswith(THEME_PREFIX):
        config.hand_on_lights(where)


def screen_frame(room: str | None, strips, theme_only: bool = True) -> dict:
    """The TV's own picture at the strip's pieces, while its screensaver
    shows a theme. It goes on the strip only while that theme's show plays
    there: `take` False tells the page to stop sending. `theme_only` False:
    any show takes it, his own too. That is a video the strip copies
    (homectl/videosync.py): the show keeps the lamps, the strip wears the
    video, and only one sender ever drives the strip."""
    if not isinstance(strips, dict) or not strips or len(strips) > 4:
        raise ValueError("send {strips: {name: colours}}")
    frames = {str(n): strip._colours(c) for n, c in strips.items()}
    try:
        where = _room(room)
    except ValueError:
        return {"ok": True, "take": False}
    with _lock:
        run = _runs.get(where)
    if (run is None or not run.thread.is_alive() or run.halt.is_set()
            or (theme_only and not run.name.startswith(THEME_PREFIX))):
        return {"ok": True, "take": False}
    took = [name for name, cols in frames.items() if run.take_screen(name, cols)]
    return {"ok": True, "take": bool(took)}


def stop(room: str | None = None, leave=(), timeout: float = 8.0) -> dict:
    """End the room's show and put its lights back. `leave` names lights the
    caller is about to set itself (a look), which are not put back first."""
    where = _room(room)
    with _lock:
        run = _runs.get(where)
    if run is None or not run.thread.is_alive():
        return {"ok": True, "was_running": False}
    run.leave.update(leave)
    run.halt.set()
    if run.thread is not threading.current_thread():
        run.thread.join(timeout)
    return {"ok": True, "was_running": True, "show": run.name,
            "restored": not run.thread.is_alive()}


def showing(room: str | None = None) -> bool:
    try:
        where = _room(room)
    except ValueError:
        return False
    with _lock:
        run = _runs.get(where)
    return bool(run and run.thread.is_alive())


def status(room: str | None = None) -> dict:
    """What the phone draws: the shows, which one is on, and which lights
    cannot keep up."""
    where = _room(room)
    with _lock:
        run = _runs.get(where)
    out: dict = {"ok": True, "room": where, "shows": catalogue(), "running": False,
                 "show": None, "speed": speed(where), "speed_min": SPEED_MIN,
                 "speed_max": SPEED_MAX}
    if run is not None and run.thread.is_alive() and not run.halt.is_set():
        members = run.cast
        out.update(running=True, show=run.name, label=SHOWS[run.name]["label"],
                   remaining=round(max(0.0, run.until - time.time())),
                   yielded=sorted(run.yielded), frames=run.frames)
        if run.cloud_note:
            out["note"] = run.cloud_note
        # The lamp bulbs that play the show by themselves, as a program.
        out["program"] = run.player.playing() if run.player is not None else []
        # A theme whose lamp bulbs flash with the screen (homectl/themebeats.py).
        out["beats"] = SHOWS[run.name].get("beats")
        # The strips that wear the TV's own picture now (screen_frame), and
        # the lights another sender drives (the living room PC's strip).
        now = time.time()
        out["screen"] = sorted(n for n, (at, _) in dict(run.screen).items() if now - at <= SCREEN_FRESH_S)
        out["left_out"] = sorted(run.left_out)
    else:
        try:
            members = cast(where)
        except Exception:
            members = []
    out["lights"] = [m["name"] for m in members]
    own = set(run.scened) if out["running"] else set()
    away = set(run.away) if out["running"] else set()
    out["own"] = [m["name"] for m in members if m["name"] in own]
    out["away"] = [m["name"] for m in members if m["name"] in away]
    out["slow"] = [m["name"] for m in members
                   if not m["fast"] and not m.get("matter") and m["name"] not in own | away]
    if out["own"]:
        out["scene"] = SHOWS[run.name].get("scene")
    return out


# The lamp bulbs are linked before he taps (Chris, 2026-10-14: "when I click
# an animation it starts immediately"). A Bluetooth link to a bulb takes 2 to
# 10 seconds, and before this a show started with it: the strip moved at
# once and the lamps six to ten seconds later. The phone says when it shows a
# room's shows, and the living room PC links the bulbs then. With a link up,
# a tap starts the bulbs in about a second. The PC lets a bulb go when it has
# had nothing to play for two minutes (IdleMs in livingroom/lampble/lampble.cs),
# and the phone asks again while it shows the shows.
READY_EVERY_S = 60.0    # the PC is asked at most this often for one room
_ready_at: dict[str, float] = {}


def ready(room: str | None = None) -> dict:
    """Link the room's lamp bulbs now, so the next show starts at once. Only
    a link: no bulb is sent a colour, and its light does not change. Nothing
    is asked while a show plays: its bulbs are linked already."""
    where = _room(room)
    if showing(where):
        return {"ok": True, "room": where, "linking": [], "why": "a show is playing"}
    now = time.time()
    if now - _ready_at.get(where, 0.0) < READY_EVERY_S:
        return {"ok": True, "room": where, "linking": [], "why": "asked a moment ago"}
    names = {}
    for m in cast(where):
        addr = lampble.address(m["light"].get("id")) if m.get("matter") else None
        if addr:
            names[addr] = m["name"]
    way = lampble.door() if names else None
    if way is None:
        return {"ok": True, "room": where, "linking": []}
    _ready_at[where] = now
    threading.Thread(target=way.tell, args=({addr: ["fast"] for addr in names},), daemon=True,
                     name="wallshow-ready").start()
    return {"ok": True, "room": where, "linking": sorted(names.values())}


def wait(room: str | None = None, timeout: float = 10.0) -> None:
    """For the tests: block until the room's show has ended."""
    with _lock:
        run = _runs.get(_room(room))
    if run and run.thread is not threading.current_thread():
        run.thread.join(timeout)
