"""The TV-off rule, watching only: when would a TV go off to save power?

Chris, 2026-11-14: the TVs and lights cost about $83 a month, and he wants
the TVs on only when people are home ("ok build it now"). Before anything
turns a TV off, this writes down when it WOULD have, so the saving and any
wrong call are read from a week of real evenings, not guessed.

It makes no read of its own. Once a minute it looks at what the two room
rules already read (livingidle and bedroomhold, each once a minute while
its TV is lit), the bedroom screensaver's own report, and the phones'
home or away word (homectl/presence.py).

A TV is "unused" when it is lit and shows a screensaver (Jarvis's or
Amazon's), or the living room rule calls it idle. A TV would go off when it
has been unused for UNUSED_S and:

- nobody is home, by the phones; or
- (living room only) it is night, NIGHT_FROM to NIGHT_TO.

The bedroom has no night window: Night keeps that TV on as the speaker, and
the 8:35 sunrise needs it awake.

One row per change, and one every HEARTBEAT_S, in var/savings.jsonl.
`tools/savings_report.py` reads it. Nothing here touches a TV.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import config, devmode

UNUSED_S = 15 * 60
NIGHT_FROM, NIGHT_TO = 1, 8          # hours, local time
EVERY_S = 60.0
HEARTBEAT_S = 30 * 60
# The room rules' first read after a restart comes before the server has
# seen either TV, and says "off" for a lit TV. Not counted until then.
WARMUP_S = 150
LOG = config.APP_DIR / "var" / ("savings.dev.jsonl" if devmode.ACTIVE else "savings.jsonl")
# Rated or guessed watts while lit (Jarvis memory, living-room-power-cost),
# and the price of one more kWh on his LADWP bill of 2026-11-06.
WATTS = {"living": 150, "bedroom": 80}
PRICE_KWH = 0.36

# Jarvis's Home on the bedroom TV with no press this long is unused too.
# 2026-11-16: the morning screen sat lit on Home from 08:35 with nobody
# home, and the screensaver never comes up over it.
HOME_IDLE_S = 15 * 60

LIVING_UNUSED = ("the screensaver is up", "the TV's own screensaver is up")


def living_view(last: dict | None) -> tuple[bool | None, bool, str]:
    """(lit, unused, why) from livingidle's last read. lit None: not known."""
    if not last:
        return None, False, "no read yet"
    why = str(last.get("why", ""))
    if why == "the TV is off":
        return False, False, why
    if why in ("switched off", "the TV is busy") or why.startswith("read failed"):
        return None, False, why
    return True, bool(last.get("idle")) or why in LIVING_UNUSED, why


def bedroom_view(last: dict | None, saver_on: bool,
                 home_quiet_s: float | None = None) -> tuple[bool | None, bool, str]:
    """(lit, unused, why) from bedroomhold's last read, the screensaver, and
    how long Jarvis's Home has had no press (None: not on Home)."""
    if not last:
        return None, False, "no read yet"
    why = str(last.get("why", ""))
    if why == "the TV is off":
        return False, False, why
    if why in ("switched off", "the TV is busy") or why.startswith("read failed"):
        return None, False, why
    if why == "Amazon's screensaver is up":
        return True, True, why
    if why == "on Jarvis":
        if saver_on:
            return True, True, "Jarvis's screensaver is up"
        if home_quiet_s is not None and home_quiet_s >= HOME_IDLE_S:
            return True, True, f"Jarvis's Home, no press for {int(home_quiet_s // 60)} min"
        return True, False, "on Jarvis, in use"
    return True, False, why


def night(now: float) -> bool:
    h = datetime.fromtimestamp(now).hour
    return NIGHT_FROM <= h < NIGHT_TO


class Watch:
    """Each minute through `tick`, so a test can give it any room and clock."""

    def __init__(self, *, living: Callable[[], dict | None], bedroom: Callable[[], dict | None],
                 bedroom_saver: Callable[[], bool], home: Callable[[], bool | None],
                 bedroom_home_quiet: Callable[[], float | None] = lambda: None,
                 clock: Callable[[], float] = time.time, log: Path | None = None):
        self.living, self.bedroom, self.bedroom_saver, self.home = living, bedroom, bedroom_saver, home
        self.bedroom_home_quiet = bedroom_home_quiet
        self.clock = clock
        self.log = log or LOG
        self.unused_since: dict[str, float | None] = {"living": None, "bedroom": None}
        self.said: dict[str, tuple] = {}
        self.said_at: dict[str, float] = {}
        self.last: dict = {}
        self.started = clock()

    def judge(self, room: str, lit: bool | None, unused: bool, why: str,
              home: bool | None, now: float) -> dict:
        if lit and unused:
            if self.unused_since[room] is None:
                self.unused_since[room] = now
        elif lit is not None:
            self.unused_since[room] = None
        since = self.unused_since[room]
        unused_s = now - since if since is not None else 0.0
        reason = None
        if lit and unused and unused_s >= UNUSED_S:
            if home is False:
                reason = "nobody is home"
            elif room == "living" and night(now):
                reason = "night"
        return {"lit": lit, "unused": bool(lit and unused), "unused_min": int(unused_s // 60),
                "would_off": reason is not None, "because": reason, "why": why, "home": home}

    def tick(self) -> dict:
        now = self.clock()
        try:
            home = self.home()
        except Exception:
            home = None
        if now - self.started < WARMUP_S:
            views = {room: (None, False, "just started") for room in WATTS}
        else:
            views = {"living": living_view(self.living()),
                     "bedroom": bedroom_view(self.bedroom(), bool(self.bedroom_saver()),
                                             self.bedroom_home_quiet())}
        out = {}
        for room, (lit, unused, why) in views.items():
            got = self.judge(room, lit, unused, why, home, now)
            out[room] = got
            key = (got["lit"], got["unused"], got["would_off"], got["because"], got["home"])
            if key != self.said.get(room) or now - self.said_at.get(room, 0) >= HEARTBEAT_S:
                self.said[room], self.said_at[room] = key, now
                self._write({"t": round(now, 3), "room": room,
                             **{k: got[k] for k in ("lit", "unused", "would_off", "because", "home", "why")}})
        self.last = {"at": now, **out}
        return self.last

    def _write(self, row: dict) -> None:
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a") as f:
                f.write(json.dumps(row) + "\n")
        except OSError:
            pass


_watch: Watch | None = None


def start(**kw) -> Watch | None:
    """Look once a minute on its own thread. A dev run never does."""
    global _watch
    if devmode.ACTIVE or _watch is not None:
        return _watch
    _watch = Watch(**kw)

    def loop() -> None:
        while True:
            try:
                _watch.tick()
            except Exception as e:
                _watch.last = {"at": time.time(), "error": str(e)[:120]}
            time.sleep(EVERY_S)
    threading.Thread(target=loop, daemon=True, name="savings").start()
    return _watch


def state() -> dict:
    """GET /savings: what the watch saw last, and that it only watches."""
    w = _watch
    # It still acts on nothing itself. Since 2026-12-02 leavehome.py turns
    # a TV off on its "nobody is home" verdict (never on "night").
    return {"running": w is not None, "acts": False, "acted_on_by": "leavehome (nobody home only)",
            "unused_min": UNUSED_S // 60,
            "night": f"{NIGHT_FROM:02d}:00-{NIGHT_TO:02d}:00 (living room)",
            "last": dict(w.last) if w else None}


# ------------------------------------------------------------- the report

def summarise(rows: list[dict], end: float, gap_s: float = HEARTBEAT_S + 5 * 60) -> dict:
    """Hours lit, hours unused, hours a TV would have been off, per room.
    Each row holds until the next row for its room, at most `gap_s` (past
    that the server was down, and the time is not counted)."""
    out = {}
    for room in WATTS:
        mine = sorted((r for r in rows if r.get("room") == room), key=lambda r: r["t"])
        tot = {"seen_h": 0.0, "lit_h": 0.0, "unused_h": 0.0, "off_h": 0.0,
               "away_h": 0.0, "night_h": 0.0}
        for i, r in enumerate(mine):
            nxt = mine[i + 1]["t"] if i + 1 < len(mine) else end
            h = max(0.0, min(nxt - r["t"], gap_s)) / 3600
            if r.get("lit") is None:
                continue
            tot["seen_h"] += h
            if r.get("lit"):
                tot["lit_h"] += h
            if r.get("unused"):
                tot["unused_h"] += h
            if r.get("would_off"):
                tot["off_h"] += h
                tot["away_h" if r.get("because") == "nobody is home" else "night_h"] += h
        days = tot["seen_h"] / 24 or None
        kwh = tot["off_h"] * WATTS[room] / 1000
        tot = {k: round(v, 1) for k, v in tot.items()}
        tot["saved_usd"] = round(kwh * PRICE_KWH, 2)
        tot["saved_usd_month"] = round(kwh * PRICE_KWH / days * 30, 2) if days else None
        tot["lit_h_per_day"] = round(tot["lit_h"] / days, 1) if days else None
        out[room] = tot
    return out
