"""A light program for a lamp bulb: the show, written the way the bulb plays it.

A lamp bulb (Govee H600B) can hold a small program and play it by itself: a
loop of steps, each one "fade to this colour at this speed". It draws that
loop one small level at a time, about 36 times a second, with no radio link.
A feed of colours can never do that on this bulb: sent over Matter the light
changes 5 times a second, and over Bluetooth 15 times a second at uneven
moments (design/LAMPS.md, "A show is a program inside each bulb"). Chris,
2026-10-12, of six bulbs that played a program: "it looks good". Of every
feed before it: "jagged".

So a show's row of colours becomes one program, and every bulb plays the same
program from a different place in the loop. One show keeps its colours at
their own height (Northern lights): each height has a program of its own,
and all of them take the same time. This module is the arithmetic and
touches no light:

- compile_show   a row of colours and a loop time -> a Program
- compile_bands  a pair of colours for each height -> a Program for each
- compile_keys   colours at moments of a round that is cut short -> a Program
                 (a theme whose lamps flash, homectl/themebeats.py)
- Program.at     the colour a bulb shows at a moment of the loop
- Program.steps  the loop as the bulb is sent it, from any moment of the loop
- packets        those steps as Bluetooth packets

What the bulb does with a program, measured with a camera at 60 frames a
second on 2026-10-12:

- A step is 8 bytes: ff, speed, level, hold, 00, red, green, blue. A program
  is the byte 93, the number of steps, and the steps. It loops for ever.
- A step's speed is the speed at which the bulb LEAVES that step's colour.
- On the way to the next colour each of red, green and blue moves by itself,
  one level at a time, until it is there. The way ends when the last one
  arrives. So a way takes as long as its biggest change.
- The bulb counts in ticks of 27.06 ms. At speed e9 a level takes one tick.
  Each speed below takes one tick more a level (e8 two, e7 three). ea moves
  two levels in a tick, eb three. ff is a strobe: nothing here goes near it.
- A way of N levels at K ticks a level takes (N + 1) x K + 1 ticks: the bulb
  shows each colour of the way for K ticks, the first and the last too, and
  takes one tick to turn to the next step. Loops of 2, 4 and 12 steps at
  eight speeds all came out within a tenth of a tick of that.
- The tick is 27.06 ms while a quick Bluetooth link is held to the bulb,
  and 26.4 ms with no link: the radio takes the bulb's time. The living
  room PC holds a quick link for the whole show, so the first one counts.
- A program sent to a bulb does not disturb the one it plays. The new one
  starts when the bulb is told to start.
- A program's numbers are plain light, and a plain colour's numbers are not:
  the plain colour 64 is as bright as the program's 24 (LEVEL below).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

TICK_S = 0.02706        # the bulb's tick, while a quick Bluetooth link is held to it
FULL = 0xff             # a step's level byte: the bulb's own level decides how bright the lamp is
PLAIN_LOOP = 0x93       # the kind of program this module writes: a loop of colour steps
SLOWEST = 0x80          # one level every 2.9 s. Nothing slower is asked of a bulb.
FASTEST = 0xee          # six levels in a tick. A whole fade still takes a fifth of a second.
FLASH = 0xf2            # above this a fade is a flash, and a show never flashes: refused everywhere
MOST_STEPS = 12         # the longest program Govee's own scenes use

Levels = tuple[int, int, int]

# A plain colour number and the program level that shows the same light.
_PLAIN = (0, 32, 64, 96, 128, 160, 192, 224, 255)
_LEVEL = (0, 13, 24, 36, 63, 98, 141, 192, 255)


def _along(x: float, xs: tuple, ys: tuple) -> float:
    if x <= xs[0]:
        return float(ys[0])
    for i in range(len(xs) - 1):
        if x <= xs[i + 1]:
            return ys[i] + (ys[i + 1] - ys[i]) * (x - xs[i]) / (xs[i + 1] - xs[i])
    return float(ys[-1])


def level(plain: float) -> int:
    """The program level that is as bright as this plain colour number."""
    return round(_along(plain, _PLAIN, _LEVEL))


def plain(lvl: float) -> int:
    """The plain colour number that is as bright as this program level."""
    return round(_along(lvl, _LEVEL, _PLAIN))


def levels(rgb) -> Levels:
    return tuple(level(ch) for ch in rgb)   # type: ignore


def plains(lv) -> tuple[int, int, int]:
    return tuple(plain(ch) for ch in lv)    # type: ignore


def per_level(speed: int) -> float:
    """Seconds a channel takes for one level at this speed byte."""
    if speed <= 0xe9:
        return (0xea - speed) * TICK_S
    return TICK_S / (speed - 0xe8)


def _ticks(speed: int, far: int) -> int:
    """Ticks a way of `far` levels takes at this speed byte, with the wait
    at its two ends."""
    if speed <= 0xe9:
        each = 0xea - speed
        return (far + 1) * each + 1
    return math.ceil(far / (speed - 0xe8)) + 2


def _speed_for(seconds_a_level: float) -> int:
    """The speed byte whose pace is nearest to this one."""
    return min(range(SLOWEST, FASTEST + 1),
               key=lambda s: abs(math.log(per_level(s) / max(seconds_a_level, 1e-6))))


def _far(a: Levels, b: Levels) -> int:
    return max(abs(x - y) for x, y in zip(a, b))


@dataclass(frozen=True)
class Program:
    """A loop of colours in program levels. speeds[i] is the speed byte at
    which the bulb leaves points[i] for the next point (the last one leads
    back to the first).

    `cut_ms` makes a round that is cut short: the living room PC starts the
    program again every cut_ms, before the bulb has played it to its end.
    The bulb jumps to the first step at each start, so the first step can be
    a flash (homectl/themebeats.py). The rest of the loop must last longer
    than the cut, or the bulb would fade back into the first step by itself."""
    points: tuple[Levels, ...]
    speeds: tuple[int, ...]
    cut_ms: int = 0

    def __post_init__(self) -> None:
        if not 2 <= len(self.points) <= MOST_STEPS or len(self.points) != len(self.speeds):
            raise ValueError("a program is 2 to %d steps, with a speed for each" % MOST_STEPS)
        for point, speed in zip(self.points, self.speeds):
            if len(point) != 3 or not all(0 <= ch <= 255 for ch in point):
                raise ValueError("a colour is three numbers from 0 to 255")
            if not 0 <= speed <= FLASH:
                raise ValueError("speed %02x would flash" % speed)
        if self.cut_ms and sum(self._ways[:-1]) * 1000 <= self.cut_ms:
            raise ValueError("a round cut at %d ms must not reach its last way first" % self.cut_ms)

    def _next(self, i: int) -> Levels:
        return self.points[(i + 1) % len(self.points)]

    @cached_property
    def _ways(self) -> tuple[float, ...]:
        return tuple(_ticks(self.speeds[i], _far(p, self._next(i))) * TICK_S
                     for i, p in enumerate(self.points))

    def ways(self) -> list[float]:
        """Seconds each way takes, from each point to the next."""
        return list(self._ways)

    @cached_property
    def loop_ms(self) -> int:
        """One round of the loop, in whole milliseconds. Everything that
        keeps time with a bulb uses this number, so nothing drifts. A round
        that is cut short lasts until the cut."""
        return self.cut_ms or max(1, round(sum(self._ways) * 1000))

    @property
    def loop_s(self) -> float:
        return self.loop_ms / 1000

    def place(self, s: float) -> tuple[int, float]:
        """Where the loop is at s seconds into a round: which way, and how
        many levels along it (not a whole number)."""
        ways = self.ways()
        s = (s % self.loop_s) * (1.0 if self.cut_ms else sum(ways) / self.loop_s)
        for i, secs in enumerate(ways):
            if s < secs or i == len(ways) - 1:
                return i, min(s / per_level(self.speeds[i]), float(_far(self.points[i], self._next(i))))
            s -= secs
        return 0, 0.0

    def when(self, i: int, moved: float) -> float:
        """The moment of a round at which the loop is this many levels along
        way i. The other way round from place()."""
        ways = self.ways()
        i %= len(ways)
        s = sum(ways[:i]) + moved * per_level(self.speeds[i])
        return (s * (1.0 if self.cut_ms else self.loop_s / sum(ways))) % self.loop_s

    def _colour(self, i: int, moved: float) -> tuple[float, float, float]:
        a, b = self.points[i], self._next(i)
        return tuple(x + math.copysign(min(abs(y - x), moved), y - x) for x, y in zip(a, b))    # type: ignore

    def at(self, s: float) -> tuple[float, float, float]:
        """The colour the bulb shows at s seconds into a round, in program
        levels: each channel one level at a time until it is there."""
        return self._colour(*self.place(s))

    def steps(self, s: float = 0.0) -> tuple[list[tuple], float]:
        """The loop as steps (speed, level, hold, colour), written so that
        its first step is the colour of moment s. A bulb that is started
        shows its first step at once, so this is how a bulb joins the loop
        anywhere with no jump. Also the moment the first step really is:
        a bulb's colour is whole levels, so it is the next whole level at or
        after s, and the bulb is started that much later."""
        n = len(self.points)
        i, moved = self.place(s)
        whole = math.ceil(moved - 1e-6)
        far = _far(self.points[i], self._next(i))
        if whole >= far:
            i, whole = (i + 1) % n, 0
        order = [(i + 1 + k) % n for k in range(n)]         # the points after the cut, ending with point i
        out = [(self.speeds[j], FULL, 0, self.points[j]) for j in order]
        if whole > 0:
            cut = tuple(round(ch) for ch in self._colour(i, whole))
            out.insert(0, (self.speeds[i], FULL, 0, cut))
        else:
            out = out[-1:] + out[:-1]                       # the cut is point i itself
        return out, self.when(i, whole)


def _full(rgb) -> tuple[float, float, float]:
    top = max(rgb)
    return tuple(ch * 255 / top for ch in rgb) if top > 0 else (0.0, 0.0, 0.0)   # type: ignore


def compile_show(stops, loop_s: float, most: int = MOST_STEPS - 1) -> Program:
    """A show's row of colours as a program. `stops` are plain colours
    (0..255), top of the row to its end. The loop runs down the row and back,
    as the show does, in about loop_s seconds. `most` is how many points the
    loop may have: one step is kept free, so a bulb can join anywhere.

    Each stop is a point. More points are put on the longest ways, so the
    path stays near the row's own mix of colours. Each way gets the speed
    that gives it its share of the loop. The row moves at an even pace by
    its plain numbers, which is slow where the light is dark and fast where
    it is bright: a dark level is a much bigger step to the eye."""
    row = [_full(stop) for stop in stops]
    if len(row) < 2:
        raise ValueError("a show is a row of two colours or more")
    # (place along the row, colour in levels): the way down.
    down: list[tuple[float, Levels]] = [(float(k), levels(c)) for k, c in enumerate(row)]

    def mixed(u: float) -> Levels:
        k = min(int(u), len(row) - 2)
        return levels(_full(tuple(a + (b - a) * (u - k) for a, b in zip(row[k], row[k + 1]))))

    while 2 * (len(down) - 1) + 2 <= most:
        gaps = [(_far(down[k][1], down[k + 1][1]), k) for k in range(len(down) - 1)]
        far, k = max(gaps)
        if far < 8:
            break
        u = (down[k][0] + down[k + 1][0]) / 2
        down.insert(k + 1, (u, mixed(u)))
    # Down and back: the same points, the same speeds.
    loop = down + down[-2:0:-1]
    points, speeds = [], []
    whole = 2.0 * (len(row) - 1)
    for k, (u, colour) in enumerate(loop):
        nxt_u, nxt = loop[(k + 1) % len(loop)]
        share = abs(nxt_u - u) / whole
        far = _far(colour, nxt)
        if far == 0:
            continue                    # two points of one colour: the bulb would stand still there
        points.append(colour)
        speeds.append(_speed_for(loop_s * share / far))
    return Program(tuple(points), tuple(speeds))


HOLD_FAR = 2            # a hold drifts by this many levels and back: a way of no levels is never asked for
HOLD_AFTER_S = 0.5      # the last colour of a cut round is held this long past the cut


def _speed_near(far: int, seconds: float) -> int:
    """The speed byte at which a way of `far` levels takes nearest to
    `seconds`, from the slowest to the quickest a program may have."""
    want = seconds / TICK_S
    return min(range(SLOWEST, FLASH + 1), key=lambda sp: (abs(_ticks(sp, far) - want), -sp))


def compile_keys(keys, cut_s: float) -> Program:
    """A round that is cut short, from colours at moments of it.

    `keys` are (seconds into the round, plain colour), in order, the first
    at 0. The bulb is started again every cut_s, and a start jumps to the
    first colour at once: that is how a lamp bulb flashes on the beat. From
    each key the bulb fades to the next one, and arrives at that key's
    moment as near as whole ticks allow (each way makes up for the one
    before, so the error never adds up). A key of nearly the colour before
    it is a hold. A bulb is never asked to stand still on one colour (a way
    of no levels), so a hold drifts HOLD_FAR levels and back, too slowly to
    be seen. The last colour is held past the cut, so the fade back to the
    first colour is never played: the next start comes first."""
    if not keys or keys[0][0] != 0:
        raise ValueError("a round's first key is at its start")
    if any(b[0] <= a[0] for a, b in zip(keys, keys[1:])) or keys[-1][0] >= cut_s:
        raise ValueError("a round's keys come one after another, before the cut")
    longest = _ticks(SLOWEST, HOLD_FAR) * TICK_S     # one drift of a hold lasts at most this long
    path: list[tuple[float, Levels]] = [(0.0, levels(keys[0][1]))]

    def hold(until: float) -> None:
        start, here = path[-1]
        top = max(range(3), key=lambda ch: here[ch])
        step = -HOLD_FAR if here[top] > 255 - HOLD_FAR else HOLD_FAR
        aside = tuple(ch + (step if k == top else 0) for k, ch in enumerate(here))
        parts = max(1, math.ceil((until - start) / longest))
        for j in range(1, parts + 1):
            path.append((start + (until - start) * j / parts, aside if j % 2 else here))   # type: ignore

    for at, colour in keys[1:]:
        there = levels(colour)
        if _far(path[-1][1], there) >= HOLD_FAR:
            path.append((float(at), there))
        else:
            hold(float(at))
    hold(cut_s + HOLD_AFTER_S)
    points = [colour for _, colour in path]
    speeds, clock = [], 0.0
    for (_, here), (until, there) in zip(path, path[1:]):
        speed = _speed_near(_far(here, there), until - clock)
        speeds.append(speed)
        clock += _ticks(speed, _far(here, there)) * TICK_S
    # The way back to the first colour. Played only when a start is missed.
    speeds.append(_speed_near(max(1, _far(points[-1], points[0])), 1.0))
    return Program(tuple(points), tuple(speeds), cut_ms=round(cut_s * 1000))


def compile_bands(bands, loop_s: float, most: int = MOST_STEPS - 1) -> tuple[Program, ...]:
    """A show whose colours stay at their own height (Northern lights): one
    program for each band. A band is two plain colours that are near each
    other. Its program swings from the first to the second and back, in
    about loop_s seconds.

    Bulbs that play different bands have to stay in step, so every band's
    loop takes the same time, tick for tick. A way takes as long as its
    biggest change (see the top of this file). So every band is given the
    same biggest change, the smallest one among them: a band that swings
    further has its second colour pulled back along its own line. Then every
    band gets its points at the same places along that line, and the same
    speeds.

    When the loop needs a mix of two speeds, a way near a turn of the swing
    takes the slower one, so the swing eases into its turn."""
    pairs = [(levels(_full(a)), levels(_full(b))) for a, b in bands]
    if not pairs:
        raise ValueError("a show has a band or more")
    far = min(_far(a, b) for a, b in pairs)
    if far < 2:
        raise ValueError("a band is two colours that differ")
    parts = max(1, min(most // 2, far))
    marks = [round(far * j / parts) for j in range(parts + 1)]
    marks += marks[-2:0:-1]                 # the way out, and the same places on the way back
    ways = [abs(marks[(k + 1) % len(marks)] - mark) for k, mark in enumerate(marks)]
    ticks = loop_s / TICK_S

    def loop(speeds) -> int:
        return sum(_ticks(speed, way) for speed, way in zip(speeds, ways))

    # The quickest speed, the same on every way, whose loop is not shorter
    # than the one asked for. Then the ways in the middle of the swing take
    # the next speed up, a pair at a time (a way out and the same way back),
    # while that brings the loop nearer.
    speed = next((sp for sp in range(FASTEST, SLOWEST, -1) if loop([sp] * len(ways)) >= ticks), SLOWEST)
    speeds = [speed] * len(ways)
    for j in sorted(range(parts), key=lambda j: (-min(j, parts - 1 - j), -j)):
        if speed >= FASTEST:
            break
        quicker = list(speeds)
        quicker[j] = quicker[len(ways) - 1 - j] = speed + 1
        if abs(loop(quicker) - ticks) < abs(loop(speeds) - ticks):
            speeds = quicker
    out = []
    for a, b in pairs:
        was = _far(a, b)
        end = tuple(x + round((y - x) * far / was) for x, y in zip(a, b))
        out.append(Program(tuple(tuple(x + round((y - x) * mark / far) for x, y in zip(a, end)) for mark in marks),
                           tuple(speeds)))
    return tuple(out)


def blob(steps) -> bytes:
    """Steps as the bulb stores them."""
    out = bytes([PLAIN_LOOP, len(steps)])
    for speed, lvl, hold, (r, g, b) in steps:
        out += bytes([0xff, speed, lvl, hold, 0x00, r, g, b])
    return check(out)


def check(data: bytes) -> bytes:
    """Refuse a program that is not well formed or that would flash. A
    program cut short by a shell mistake once made two bulbs flicker."""
    if len(data) < 10 or data[0] != PLAIN_LOOP:
        raise ValueError("not a program")
    n = data[1]
    if not 1 <= n <= MOST_STEPS or len(data) != 2 + 8 * n:
        raise ValueError("the length does not fit the step count")
    for i in range(n):
        step = data[2 + 8 * i: 10 + 8 * i]
        if step[0] != 0xff or step[4] != 0x00:
            raise ValueError("a step is not well formed")
        if step[1] > FLASH:
            raise ValueError("speed %02x would flash" % step[1])
    return data


def packets(steps) -> list[str]:
    """The program as Bluetooth packets, in hex: a3, the packet's number
    (ff for the last), and 17 bytes. The data starts with 01, the number of
    packets and 01. That last 01 is this bulb's: with 02, which open tools
    use for light strips, the bulb restarted itself."""
    data = blob(steps)
    count = math.ceil((3 + len(data)) / 17)
    body = bytes([0x01, count, 0x01]) + data
    chunks = [body[i:i + 17] for i in range(0, len(body), 17)]
    return ["a3%02x%s" % (0xff if i == len(chunks) - 1 and i > 0 else i, chunk.hex())
            for i, chunk in enumerate(chunks)]
