"""The lamp bulbs over Bluetooth, from the Mini's side.

A lamp bulb plays a show as a small program inside the bulb
(homectl/lampprog.py). The program reaches a bulb over Bluetooth, and the
living room PC (the P3) is the machine beside the lamps with a Bluetooth
radio. So the Mini writes each bulb's program and says when it starts, and
the P3 passes the lines on (livingroom/lampble.mjs, lampble/lampble.cs).

A Player holds the bulbs of one show:

- play     every bulb joins the loop at one moment, each at its own place
           in it, with no jump (see Player._lines). A bulb in `wall` keeps
           the beat of the living room PC's own clock instead, for a theme
           whose lamps flash with the screen (Player._wall_lines).
- freeze   a bulb leaves the show on one plain colour. He set it by hand.
- stop     every bulb gets a plain colour, which ends its program.

A bulb's own clock runs a little fast or slow: two bulbs were 0.2 s apart
after five minutes (camera, 2026-10-12). So the P3 starts each bulb's program
again at every round, at the moment the round begins. The bulb is at its
first colour at that moment, so nothing is seen, and it is back in step.

Nothing here knows what a show is. The show (homectl/wallshow.py) keeps the
time and asks. A bulb the P3 cannot reach is handed back to the show, which
feeds it over Matter the old way.
"""
from __future__ import annotations

import json
import math
import threading
import time

from . import devmode, lampprog
from .livingroom_gateway import Gateway

LEAD_S = 1.0            # a start is asked for this far ahead: the program has to reach the bulb first
SOONEST_S = 0.75        # a start the show asked for is kept when it is at least this far off
SWAP_S = 1.2            # the second program needs this long to reach a bulb that plays the first
FREEZE_WAIT_S = 1.2     # how long a bulb that leaves the show is waited for to say it has its colour
LINK_WAIT_S = 30.0      # a bulb whose link is not up after this is given up (see below)
LOAD_WAIT_S = 6.0       # the bulb says it has the program within a second, five tries at most
POLL_S = 1.5            # how often the bulbs' lines are read while a show plays
RETRIES = 2             # a bulb whose sender ended is linked again this many times
NO_SENDER_S = 600.0     # after the P3 says it has no sender, it is not asked again for this long
JOIN_WALL_S = 300.0     # a beat round longer than this is joined where the PC's clock is, not at its next start
MOST_LINES = 12         # livingroom/lampble.mjs refuses more for one bulb in one message
_no_sender_until = 0.0


def address(device: str | None) -> str | None:
    """A lamp bulb's Bluetooth address: its Govee id without the first two
    bytes, plus 2 (id 1B:EA:68:EE:8F:18:90:C4 is address 68EE8F1890C6)."""
    parts = str(device or "").split(":")
    if len(parts) != 8:
        return None
    try:
        return "%012X" % ((int("".join(parts[2:]), 16) + 2) & 0xFFFFFFFFFFFF)
    except ValueError:
        return None


class Door:
    """The way to the P3's lamp sender. tell() answers what the bulbs'
    senders printed since a mark, or None when the P3 cannot be reached."""

    def __init__(self, gateway: Gateway) -> None:
        self.gateway = gateway

    def tell(self, bulbs: dict[str, list[str]] | None = None, since: int = 0) -> dict | None:
        global _no_sender_until
        body = json.dumps({"bulbs": bulbs or {}, "since": since}).encode()
        status, data = self.gateway.lampble(body)
        if status in (404, 409):
            _no_sender_until = time.time() + NO_SENDER_S    # an older P3, or one with no sender built
        if status != 200:
            return None
        try:
            got = json.loads(data)
        except ValueError:
            return None
        return got if isinstance(got, dict) and got.get("ok") else None


def door() -> Door | None:
    """The door, or None: a pretend room has no P3, and so has a Mini with
    no living room set up."""
    if devmode.faking("lights") or time.time() < _no_sender_until:
        return None
    gateway = Gateway.from_file()
    return Door(gateway) if gateway is not None else None


def let_go(addresses, ends=()) -> bool:
    """Tell the P3 to hold none of these bulbs. For a server that starts and
    finds a show the last server left on the wall. A bulb in `ends` has no
    look to go back to: it gets a warm white first, which ends the program
    it plays by itself, as Player.stop gives such a bulb. "still" alone
    only stops the P3 starting the program again at every round."""
    way, addresses, ends = door(), list(addresses), set(ends)
    if way is None or not addresses:
        return False
    return way.tell({a: (look_lines(None)[:1] if a in ends else ["still"]) + ["quit"]
                     for a in addresses}) is not None


def look_lines(look: dict | None) -> list[str]:
    """A saved look as lines for a bulb: one plain colour or white, which
    ends a program, and the level. A look with no colour gets a warm white."""
    look = look or {}
    colour = look.get("color") if isinstance(look.get("color"), dict) else None
    if colour and any(colour.get(ch) for ch in ("r", "g", "b")):
        lines = ["colour %d %d %d" % tuple(max(0, min(255, int(colour.get(ch) or 0))) for ch in ("r", "g", "b"))]
    else:
        lines = ["white %d" % max(2000, min(9000, int(look.get("colorTemInKelvin") or 2700)))]
    if look.get("on") and look.get("brightness"):
        lines.append("level %d" % max(1, min(100, int(look["brightness"]))))
    return lines


class Player:
    """The lamp bulbs of one show, each held by a sender on the P3."""

    def __init__(self, way: Door, until: float, on_lost=None, on_taken=None, clock=time.time) -> None:
        self.way, self.until, self.clock = way, until, clock
        self.on_lost, self.on_taken = on_lost, on_taken
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.bulbs: dict[str, dict] = {}        # name -> {address, state, tries}
        self.job: tuple | None = None           # (program, {name: moment of the loop at `ref`}, ref, start, each, wall)
        self.done: tuple | None = None          # the job the bulbs play now
        self.closed = False
        self.since, self.born = 0, None
        self.skew: tuple[float, float, float] | None = None     # (how long the best ask took, P3 clock - ours, when)
        self.news: list[tuple] = []             # (hook, name) for the show, told by this thread and outside the lock
        self.drop: list[str] = []               # bulbs the show has back: their senders are told to end
        self.longer: float | None = None        # a later end the playing bulbs are still to be told (extend)
        self.thread = threading.Thread(target=self._work, daemon=True, name="lampble")

    # -- what the show asks
    def add(self, name: str, addr: str) -> None:
        with self.lock:
            self.bulbs[name] = {"address": addr, "state": "new", "tries": 0}

    def play(self, program: lampprog.Program, moments: dict[str, float], ref: float, at: float | None = None,
             each: dict[str, lampprog.Program] | None = None, wall: dict[str, float] | None = None) -> None:
        """Every held bulb plays this program. moments[name] is where in the
        loop that bulb is at the moment `ref` (this machine's clock). `at`
        is the moment the bulbs are to start, for a program that takes
        over from one that plays: the start is then seen by nobody. With
        none, or one that is too soon, they start as soon as they can.

        `each` gives a bulb a program of its own in place of `program`, for
        a show whose colours stay at their own height. Every one of them
        must take the same time as `program`, or the bulbs drift apart.

        `wall` names the bulbs that keep time with the living room PC's
        clock, not with each other: a theme whose lamps flash when the
        screen does (homectl/themebeats.py). wall[name] is the second of
        the round at which that bulb's round starts, counted on that clock
        in whole rounds from 1970. Such a bulb plays its own program from
        `each`, of any length. A round longer than JOIN_WALL_S (Skyspace's
        ten minutes) is joined where that clock is, not at its next start."""
        with self.lock:
            if self.closed:
                return
            self.job = (program, dict(moments), ref, at, dict(each or {}), dict(wall or {}))
            if not self.thread.is_alive():
                try:
                    self.thread.start()
                except RuntimeError:
                    pass
        self.wake.set()

    def extend(self, until: float) -> None:
        """The show plays on to `until`. Each bulb was told when its starts
        end (the last number of its beat line), and a sender with no start
        left lets its bulb go two minutes later. So a show that goes on
        tells every playing bulb its new end, from this player's own thread
        (_lengthen). Until 2026-10-15 nothing did: a screensaver's show, which
        goes on a minute at a time, lost all six bulbs after its first end."""
        with self.lock:
            if self.closed or until <= self.until:
                return
            self.until = until
            self.longer = until
        self.wake.set()

    def _lengthen(self) -> None:
        """The same beat line again with the new end. The same first start
        and the same round, so a sender keeps its starts where they were:
        one that is past waits for the next round, never a jump."""
        with self.lock:
            until, self.longer = self.longer, None
            if until is None or self.skew is None or self.closed:
                return
            ends = round((until + self.skew[1]) * 1000)
            tell = {b["address"]: ["beat %d %d %d" % (b["beat"][0], b["beat"][1], ends)]
                    for b in self.bulbs.values() if b["state"] == "playing" and b.get("beat")}
        if tell:
            self._tell(tell)

    def playing(self) -> list[str]:
        with self.lock:
            return sorted(n for n, b in self.bulbs.items() if b["state"] == "playing")

    def holds(self, name: str) -> bool:
        with self.lock:
            return name in self.bulbs and self.bulbs[name]["state"] not in ("lost", "taken", "left")

    def freeze(self, name: str, rgb=None) -> bool:
        """This bulb leaves the show. With a colour it wears that colour,
        which ends its program. Nothing more is sent to it."""
        with self.lock:
            bulb = self.bulbs.get(name)
            if bulb is None or bulb["state"] in ("lost", "taken", "left"):
                return False
            bulb["state"] = "left"
            addr = bulb["address"]
            lines = (["colour %d %d %d" % tuple(rgb)] if rgb else ["still"]) + ["quit"]
            got = self._tell({addr: lines})
            # His own change goes to the bulb right after this. So wait for
            # the sender to say the colour is out: a colour that landed after
            # his would undo it.
            end = self.clock() + FREEZE_WAIT_S
            while got is not None and self.clock() < end:
                words = [(str(line).split(" ", 2) + [""])[1] for _, line in (got.get("bulbs") or {}).get(addr, {}).get("out") or []]
                if any(word in ("colour", "still", "end", "exit") for word in words):
                    return True
                time.sleep(0.05)
                got = self._tell()
            return False

    def stop(self, looks: dict[str, dict] | None = None, leave=()) -> None:
        """The show is over. Each bulb gets its look's colour over Bluetooth,
        which ends its program whatever Matter does next, and is let go. A
        bulb in `leave` is about to be set by somebody else: it gets the
        colour and no level."""
        with self.lock:
            self.closed = True
            tell = {}
            for name, bulb in self.bulbs.items():
                if bulb["state"] in ("lost", "taken", "left"):
                    continue
                bulb["state"] = "left"
                lines = look_lines((looks or {}).get(name))
                tell[bulb["address"]] = (lines[:1] if name in leave else lines) + ["quit"]
            if tell:
                self._tell(tell)
        self.wake.set()

    # -- the wire
    def _tell(self, bulbs: dict | None = None) -> dict | None:
        """One ask of the P3. Every answer also says what the P3's clock
        reads, and the quickest answers say it best."""
        t0 = self.clock()
        got = self.way.tell(bulbs, self.since)
        t1 = self.clock()
        if got is None:
            return None
        try:
            took, skew = t1 - t0, got["now"] / 1000.0 - (t0 + t1) / 2
        except (KeyError, TypeError):
            return None
        if self.skew is None or took <= self.skew[0] or t1 - self.skew[2] > 120:
            self.skew = (took, skew, t1)
        if got.get("born") != self.born:
            # A P3 server that started again holds no bulb: every one is linked again.
            if self.born is not None:
                with self.lock:
                    for bulb in self.bulbs.values():
                        if bulb["state"] in ("up", "told", "loaded", "playing"):
                            bulb["state"] = "new"
                    if self.done and not self.job:
                        self.job = self.done
            self.born = got.get("born")
        self.since = max(int(got.get("seq") or 0), 0)
        self._read(got.get("bulbs") or {})
        return got

    def _read(self, said: dict) -> None:
        """What each sender printed: "<the P3's clock> <word> ..."."""
        with self.lock:
            by_address = {b["address"]: (n, b) for n, b in self.bulbs.items()}
            for addr, row in said.items():
                if addr not in by_address:
                    continue
                name, bulb = by_address[addr]
                if bulb["state"] in ("lost", "taken", "left"):
                    continue
                for _, line in row.get("out") or []:
                    word = (str(line).split(" ", 2) + [""])[1]
                    if word == "up":
                        if bulb["state"] in ("new", "linking"):
                            bulb["state"] = "up"
                    elif word == "loaded":
                        if bulb["state"] == "told":
                            bulb["state"] = "loaded"
                    elif word == "started":
                        if bulb["state"] in ("told", "loaded"):
                            bulb["state"] = "playing"
                    elif word == "taken":
                        bulb["state"] = "taken"
                        self.news.append((self.on_taken, name))
                        self.drop.append(addr)
                        break
                    elif word in ("gone", "exit", "load-failed", "load-refused"):
                        # "gone": no link reached the bulb in four tries. The
                        # load words: it never took its program, on a second
                        # link too. Those bulbs go back to the show. A sender
                        # that ended while its bulb played is started again,
                        # a few times.
                        #
                        # A sender with nothing to do for two minutes says
                        # "idle", then "end", and its process exits: three
                        # lines of one ending, often read in one poll. Only
                        # the exit counts. Counted at "idle" too, the bulb
                        # was "new" by the exit, and the exit then counted
                        # it as lost (2026-10-21 audit).
                        bulb["tries"] += 1
                        bulb["script"] = False      # its waiting lines went with the sender
                        played = bulb["state"] in ("up", "told", "loaded", "playing")
                        if word == "exit" and played and bulb["tries"] <= RETRIES:
                            bulb["state"] = "new"
                            if self.done and not self.job and not self.closed:
                                self.job = self.done
                            continue
                        bulb["state"] = "lost"
                        self.news.append((self.on_lost, name))
                        self.drop.append(addr)
                        break

    def _tell_show(self) -> None:
        """Tell the show which bulbs it has to feed itself, or let be. Only
        this player's own thread does it, and never inside the lock: the
        show may ask this player for something in its answer."""
        with self.lock:
            news, self.news = self.news, []
            drop, self.drop = self.drop, []
        if drop:
            self.way.tell({addr: ["quit"] for addr in drop}, self.since)
        for hook, name in news:
            if hook is not None and not self.closed:
                try:
                    hook(name)
                except Exception:
                    pass

    def _give_up(self, states: tuple) -> None:
        """The bulbs in these states go back to the show, and the P3 is
        told to stop trying for them."""
        with self.lock:
            quit = {}
            for name, bulb in self.bulbs.items():
                if bulb["state"] in states:
                    bulb["state"] = "lost"
                    quit[bulb["address"]] = ["quit"]
                    self.news.append((self.on_lost, name))
            if quit:
                self.way.tell(quit, self.since)
        self._tell_show()

    def _until(self, ready, seconds: float) -> bool:
        """Read the bulbs' lines until `ready` says so. False when the time
        is up, the show ended, or the P3 stopped answering."""
        end = self.clock() + seconds
        while not self.closed:
            with self.lock:
                if ready():
                    return True
            if self.clock() >= end or self._tell() is None:
                return False
            self._tell_show()
            time.sleep(0.15)
        return False

    def _work(self) -> None:
        while not self.closed:
            with self.lock:
                job, self.job = self.job, None
            if job is None:
                self.wake.wait(POLL_S)
                self.wake.clear()
                self._lengthen()
                if not self.closed and self._tell() is None:
                    time.sleep(POLL_S)      # the P3 is away: the bulbs play on by themselves
                self._tell_show()
                continue
            self._run(job)
            self._tell_show()

    @staticmethod
    def _lines(program: lampprog.Program, want: float, at: float, until: float) -> list[str]:
        """What one bulb is told, to be `want` seconds into the loop at the
        moment `at` (the P3's clock) and to stay in step after it.

        A bulb that is started shows its program's first step at once. So
        it first gets the loop written from the colour it is to show at
        `at`, and one start: it joins anywhere, with no jump. That loop is
        one step longer than the loop itself, so it must not go on. While
        it plays, the bulb gets the loop written from its first colour (a
        program sent to a bulb does not disturb the one it plays), and a
        start at the moment the bulb comes to that colour. The bulb shows
        the colour for two ticks or more at that moment, so the start is
        not seen. The same start comes again at every round: the bulb's
        own clock drifts, and every bulb's round is the same length.

        The first step is the next whole level at or after `want`, and the
        bulb starts on it at `at`, not when the plan comes to it. So a bulb
        runs ahead of the plan by less than one level. To wait for the plan
        was worse: a bulb that plays a faster program moves on while it
        waits (a slow show holds a level for up to three seconds), and
        then jumps back."""
        steps, cut = program.steps(want)
        loop = program.loop_s
        first = at
        whole, _ = program.steps(0.0)
        ends = "%d" % round(until * 1000)
        if steps == whole:
            return ["load " + " ".join(lampprog.packets(whole)),
                    "beat %d %d %s" % (round(first * 1000), program.loop_ms, ends)]
        left = (loop - cut) % loop          # until the bulb comes to the loop's first colour
        if left < SWAP_S:
            # Too soon for the second program to reach the bulb: one more
            # round of the first, which is the longer loop.
            left += lampprog.Program(tuple(st[3] for st in steps), tuple(st[0] for st in steps)).loop_s
        return ["load " + " ".join(lampprog.packets(steps)), "beat %d 0 0" % round(first * 1000), "then",
                "load " + " ".join(lampprog.packets(whole)),
                "beat %d %d %s" % (round((first + left) * 1000), program.loop_ms, ends)]

    @staticmethod
    def _wall_lines(program: lampprog.Program, offset_s: float, at: float, until: float, fresh: bool) -> list[str]:
        """What one bulb is told to keep the beat of the PC's clock: its
        round starts at every whole round plus `offset_s`, from the first
        such moment at or after `at` (the PC's clock). A bulb that plays
        nothing yet first wears the dim colour the round ends on, so it does
        not show the last show's colour while it waits for its first beat. A
        bulb that plays already gets the program and the beat only: the new
        program waits in the bulb, and the beat lands where the old one did."""
        every, off = program.loop_ms, round(offset_s * 1000)
        first = math.ceil((at * 1000 - off) / every) * every + off
        whole, _ = program.steps(0.0)
        lines = ["colour %d %d %d" % lampprog.plains(program.points[-1])] if fresh else []
        return lines + ["load " + " ".join(lampprog.packets(whole)),
                        "beat %d %d %d" % (first, every, round(until * 1000))]

    def _run(self, job: tuple) -> None:
        program, moments, ref, wanted, each, wall = job
        # 1. Link the bulbs that no sender holds yet.
        with self.lock:
            new = {b["address"]: ["fast"] for b in self.bulbs.values() if b["state"] == "new"}
            for bulb in self.bulbs.values():
                if bulb["state"] == "new":
                    bulb["state"] = "linking"
        if (new and self._tell(new) is None) or self.skew is None:
            return self._give_up(("linking", "up", "loaded", "playing"))
        self.done = (program, moments, ref, None, each, wall)
        # 2. Each bulb gets the program as soon as its link is up, and joins
        #    the loop at its own place. A link takes 2 to 10 seconds when six
        #    are made at once, and no bulb waits for another. Bulbs that play
        #    already (a new speed) all start at the one moment the show asked for.
        #    A bulb that still takes the program before this one is waited
        #    for too: it gets this one when it has said so.
        end, told = self.clock() + LINK_WAIT_S, []
        while not self.closed and self.job is None:
            with self.lock:
                at = self.clock() + LEAD_S
                if wanted is not None and wanted >= self.clock() + SOONEST_S:
                    at = wanted
                skew, tell, before = self.skew[1], {}, {}
                for name, bulb in self.bulbs.items():
                    if bulb["state"] not in ("up", "loaded", "playing") or name not in moments or name in told:
                        continue
                    mine = each.get(name, program)
                    if name in wall and hasattr(mine, "lines"):
                        # A whole night's script (homectl/newyear.py): it has its own ends.
                        lines = mine.lines(at + skew, self.until + skew, fresh=bulb["state"] != "playing")
                    elif name in wall and mine.loop_s > JOIN_WALL_S and len(mine.points) < lampprog.MOST_STEPS:
                        # A long round with no flash (Skyspace, ten minutes):
                        # waiting for its next start would leave the bulb on
                        # the wrong colour for minutes. It joins the round
                        # where the PC's clock is, as a show's bulb joins its
                        # loop (one step more, so the round has a step to
                        # spare), and its start then lands on the PC's beat,
                        # less than one level early.
                        pc = at + skew
                        lines = self._lines(mine, (pc - wall[name]) % mine.loop_s, pc, self.until + skew)
                    elif name in wall:
                        lines = self._wall_lines(mine, wall[name], at + skew, self.until + skew,
                                                 fresh=bulb["state"] != "playing")
                    else:
                        want = (moments[name] + at - ref) % mine.loop_s
                        lines = self._lines(mine, want, at + skew, self.until + skew)
                    if bulb.get("script"):
                        # The rest of a night's script still waits in the
                        # sender, and new lines would wait behind it. "still"
                        # throws it away; the bulb plays on by itself.
                        lines = ["still"] + lines
                    bulb["script"] = hasattr(mine, "lines")
                    tell[bulb["address"]] = lines
                    # The beat that comes again every round, kept for extend.
                    again = [line.split() for line in lines if line.startswith("beat ") and line.split()[2] != "0"]
                    bulb["beat"] = (int(again[-1][1]), int(again[-1][2])) if again and not hasattr(mine, "lines") else None
                    before[name] = bulb["state"]
                    bulb["state"] = "told"
                    told.append(name)
                lost = bool(tell) and self._tell({a: rows[:MOST_LINES] for a, rows in tell.items()}) is None
                # The P3 takes MOST_LINES lines for a bulb at a time. The rest of a long script follows.
                for k in range(MOST_LINES, max(map(len, tell.values()), default=0), MOST_LINES):
                    more = {a: rows[k:k + MOST_LINES] for a, rows in tell.items() if rows[k:]}
                    if not lost and self._tell(more) is None and self._tell(more) is None:
                        break
                if lost:
                    # The lines did not reach the P3, so these bulbs were not
                    # told. Left "told", nothing ever told them again: one
                    # lost request at a speed change kept the lamps on the
                    # old program for the rest of the show (2026-10-21
                    # audit). They go back as they were and are told again
                    # on the next pass; a P3 that is away ends the wait below.
                    for name, state in before.items():
                        if self.bulbs.get(name, {}).get("state") == "told":
                            self.bulbs[name]["state"] = state
                    told = [n for n in told if n not in before]
                waiting = lost or any(b["state"] == "linking" or (b["state"] == "told" and n not in told)
                                      for n, b in self.bulbs.items())
            self._tell_show()
            if not waiting or self.clock() >= end:
                break
            time.sleep(0.15)
            if self._tell() is None:
                break
        # A bulb whose link is not up in time goes back to the show. A link
        # takes 2 to 10 seconds when six are made at once, and a bulb that no
        # link can reach says "gone" after four tries, sooner than this
        # limit. The limit was 10 seconds until 2026-10-13, when one bulb's
        # link came up a moment after it: that bulb was fed the jagged way
        # for the whole show. Not when
        # the wait ended because the show asked for something new (another
        # show, a new speed, a second tap): the next round goes on waiting
        # for it. On 2026-10-13 a second tap five seconds after the first
        # sent five bulbs of six back to the Matter feed for the whole show.
        if self.job is None:
            self._give_up(("linking",))
        # 3. Each bulb says it has the program, and then that it started.
        self._until(lambda: all(self.bulbs[n]["state"] != "told" for n in told) or self.job is not None, LOAD_WAIT_S)
