"""Leave home, and the switch that turns both rooms off.

Chris, 2026-12-02: "When I leave home ... my room turns off at least.
Assuming the TV is not being watched and the same goes for the living room.
And then in the power button option, I want an all-off master button for
both rooms."

**Leaving.** His phone's Shortcut says home or away (homectl/presence.py).
Once nobody is home for AWAY_WAIT_S (a phone at the edge of the geofence
says away and home again within minutes):

- The bedroom lights go off, once for each time he leaves.
- A TV goes off when the TV-off watch (homectl/savings.py) says it would:
  lit, on a screensaver or idle for 15 minutes, and nobody home. A TV
  showing something that plays is never touched. The bedroom's is his own
  room. The living room's is shared, so its lights go off only together
  with its TV: a TV that sat on the screensaver for 15 minutes is a room
  nobody is sitting in. A living room TV that is already off says nothing
  about Aaron, so its lights stay as they are.

Nothing turns back on when he comes home. `touch var/leave-home-off` stops
the rule. Every act is a row in var/leave_home.jsonl.

**The master switch** (`everything_off`) is a person's press on the phone:
both TVs and every light in both rooms, at once. The lamp plug stays on, as
with every All off (lights.feeds_lamps).
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from . import config, devmode

AWAY_WAIT_S = 5 * 60
OFF_FLAG = config.APP_DIR / "var" / "leave-home-off"
LOG = config.APP_DIR / "var" / ("leave_home.dev.jsonl" if devmode.ACTIVE else "leave_home.jsonl")
ROOMS = ("bedroom", "living")
LIGHT_ROOM = {"bedroom": "bedroom", "living": "living room"}


def _ok(got) -> bool:
    return isinstance(got, dict) and got.get("ok") is not False


class Rule:
    """Each minute through `tick`, so a test can give it any clock and room."""

    def __init__(self, *, home: Callable[[], bool | None], judged: Callable[[], dict | None],
                 tv_off: Callable[[str], dict], lights_off: Callable[[str], dict],
                 clock: Callable[[], float] = time.time, log: Path | None = None,
                 off_flag: Path | None = None):
        self.home, self.judged = home, judged
        self.tv_off, self.lights_off = tv_off, lights_off
        self.clock = clock
        self.log = log or LOG
        self.off_flag = off_flag or OFF_FLAG
        self.away_since: float | None = None
        self.done: set[str] = set()
        self.last: dict = {}

    def tick(self) -> dict:
        now = self.clock()
        if self.off_flag.exists():
            self.last = {"at": now, "state": "switched off"}
            return self.last
        try:
            home = self.home()
        except Exception:
            home = None
        # Home, or not known: nothing happens, and the next leave starts over.
        if home is not False:
            self.away_since, self.done = None, set()
            self.last = {"at": now, "state": "home" if home else "not known"}
            return self.last
        if self.away_since is None:
            self.away_since = now
        away_s = now - self.away_since
        if away_s < AWAY_WAIT_S:
            self.last = {"at": now, "state": "away, waiting", "away_min": int(away_s // 60)}
            return self.last
        acted = []
        if "bedroom lights" not in self.done:
            got = self._do("bedroom lights", self.lights_off, "bedroom")
            acted.append(("bedroom lights", got))
        judged = self.judged() or {}
        for room in ROOMS:
            seen = judged.get(room) or {}
            # The watch's own verdict: lit, unused for 15 min, nobody home.
            if not (seen.get("would_off") and seen.get("because") == "nobody is home"):
                continue
            got = self._do(f"{room} tv", self.tv_off, room, why=seen.get("why", ""))
            acted.append((f"{room} tv", got))
            if room == "living" and _ok(got):
                acted.append(("living lights", self._do("living lights", self.lights_off, "living room")))
        self.last = {"at": now, "state": "away", "away_min": int(away_s // 60),
                     "acted": [a for a, _ in acted]}
        return self.last

    def _do(self, what: str, fn: Callable[[str], dict], room: str, why: str = "") -> dict:
        try:
            got = fn(room)
        except Exception as e:
            got = {"ok": False, "error": str(e)[:160]}
        ok = _ok(got)
        # Lights go once per leave. A TV can come on again while he is out
        # (the morning screen, a press in the living room) and go off again.
        if ok and what.endswith("lights"):
            self.done.add(what)
        self._write({"t": round(self.clock(), 3), "did": what, "ok": ok,
                     **({"why": why} if why else {}),
                     **({} if ok else {"error": str(got.get("error") or got.get("said") or "")[:160]})})
        return got

    def _write(self, row: dict) -> None:
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a") as f:
                f.write(json.dumps(row) + "\n")
        except OSError:
            pass


_rule: Rule | None = None


def start(every_s: float = 60.0, **kw) -> Rule | None:
    """Look once a minute on its own thread. A dev run never does."""
    global _rule
    if devmode.ACTIVE or _rule is not None:
        return _rule
    _rule = Rule(**kw)

    def loop() -> None:
        while True:
            try:
                _rule.tick()
            except Exception as e:
                _rule.last = {"at": time.time(), "error": str(e)[:120]}
            time.sleep(every_s)
    threading.Thread(target=loop, daemon=True, name="leavehome").start()
    return _rule


def state() -> dict:
    r = _rule
    return {"running": r is not None, "switched_off": OFF_FLAG.exists(),
            "wait_min": AWAY_WAIT_S // 60, "last": dict(r.last) if r else None}


def everything_off(*, tv_off: Callable[[str], dict], lights_off: Callable[[str], dict],
                   rooms: tuple[str, ...] = ROOMS) -> dict:
    """The TVs and lights of these rooms (both, or just one), all at once.
    A TV can take ten seconds to say it went dark, so they go side by side."""
    rooms = tuple(r for r in ROOMS if r in rooms) or ROOMS
    jobs = {f"{room} tv": (tv_off, room) for room in rooms}
    jobs |= {f"{room} lights": (lights_off, LIGHT_ROOM[room]) for room in rooms}

    def run(fn, arg):
        try:
            return fn(arg)
        except Exception as e:
            return {"ok": False, "error": str(e)[:160]}
    with ThreadPoolExecutor(len(jobs)) as pool:
        futures = {k: pool.submit(run, fn, arg) for k, (fn, arg) in jobs.items()}
        parts = {k: f.result() for k, f in futures.items()}
    missed = [k for k, got in parts.items() if not _ok(got)]
    names = {"bedroom tv": "bedroom TV", "living tv": "living room TV",
             "bedroom lights": "bedroom lights", "living lights": "living room lights"}
    said = ("Everything is off." if not missed
            else "Off, except the " + " and the ".join(names[k] for k in missed) + ".")
    return {"ok": not missed, "said": said, "missed": missed,
            "parts": {k: {"ok": _ok(v), **({"error": v.get("error")} if isinstance(v, dict) and v.get("error") else {})}
                      for k, v in parts.items()}}
