"""The bedroom TV goes back to Jarvis when it is left on Amazon's own Home.

Chris, 2026-11-04: the bedroom TV went black. It had rebooted by itself at
about 16:09, came back on Amazon's Home instead of HDMI 2, and its own sleep
timer (14 minutes, `sleep_timeout`) put it to sleep at 16:30. On HDMI 2 that
timer never runs: the TV sat on Jarvis's screensaver from 08:09 to the
reboot. He asked for the TV to stay on and on Jarvis ("Yes, build it").

So this is the bedroom's one move of the input with no press behind it.
Once a minute, while the panel was last seen lit, the rule reads the TV:

- Amazon's Home with no key for IDLE_S: back to Jarvis. Nobody uses Amazon's
  Home here: every app plays inside the TV app on HDMI 2.
- Amazon's own screensaver on anything but HDMI 2: the TV's own verdict that
  nobody is there. Back to Jarvis.
- A Fire TV app (Netflix, YouTube), HDMI 1 or HDMI 3: his. Never touched.
- A dark panel: never woken. It is off because he turned it off, or his
  sleep timer or Night did.

The verdict must hold on two reads in a row. Nothing happens within IDLE_S
of a key on the TV (its own remote, or the phone), or of Jarvis's own move
of the TV, and not again for COOLDOWN_S after the rule acted. Hands off
(tvlock) still refuses it inside firetv.on().

Each move is one row in var/bedroom_hold.jsonl.
`touch var/bedroom-hold-off` stops it. BEDROOM_HOLD=off in .env does too.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Callable

from . import config, devmode

IDLE_S = 5 * 60
COOLDOWN_S = 10 * 60
EVERY_S = 60.0
MINI_HW = "HW5"
VAR = config.APP_DIR / "var"
OFF = VAR / "bedroom-hold-off"
LOG = VAR / ("bedroom_hold.dev.jsonl" if devmode.ACTIVE else "bedroom_hold.jsonl")


def verdict(tv: dict, quiet_s: float) -> tuple[bool, str]:
    """(stray, why) for one read: stray means the TV is lit on nothing of
    his. `quiet_s` is how long since the last key or move."""
    if not tv.get("on"):
        return False, "the TV is off"
    if tv.get("hw") == MINI_HW:
        return False, "on Jarvis"
    if tv.get("dreaming"):
        return True, "Amazon's screensaver is up"
    if tv.get("hw"):
        return False, "another HDMI input"
    if tv.get("app") == "fire tv home":
        return quiet_s >= IDLE_S, f"Amazon's Home, no key for {int(quiet_s // 60)} min"
    return False, "an app on the TV"


class Rule:
    """The rule and its memory. Each read goes through `tick`, so a test can
    give it any TV and any clock."""

    def __init__(self, *, seen: Callable[[], dict], read_tv: Callable[[], dict],
                 to_jarvis: Callable[[], dict], moved_at: Callable[[], float],
                 clock: Callable[[], float] = time.time, log: Path | None = None):
        self.seen, self.read_tv, self.to_jarvis, self.moved_at = seen, read_tv, to_jarvis, moved_at
        self.clock = clock
        self.log = log or LOG
        self.stray_reads = 0
        self.acted_at = 0.0
        self.fail_streak = 0
        self.last: dict = {}

    def off(self) -> bool:
        return OFF.exists() or str(config.ENV.get("BEDROOM_HOLD", "")).lower() in ("off", "0", "no")

    def _forget(self, why: str) -> dict:
        self.stray_reads = 0
        self.last = {"stray": False, "why": why, "at": self.clock()}
        return self.last

    def tick(self) -> dict:
        now = self.clock()
        if self.off():
            return self._forget("switched off")
        seen = self.seen() or {}
        if seen.get("busy") or not seen.get("on"):
            return self._forget("the TV is busy" if seen.get("busy") else "the TV is off")
        tv = self.read_tv() or {}
        key = tv.get("press_ago")
        quiet = min(now - (self.moved_at() or 0.0),
                    key if key is not None else float("inf"))
        stray, why = verdict(tv, quiet)
        self.stray_reads = self.stray_reads + 1 if stray else 0
        out = {"stray": stray, "why": why, "reads": self.stray_reads, "at": now}
        cooldown = min(COOLDOWN_S * (2 ** min(self.fail_streak, 3)), 60 * 60)
        held = (None if not stray
                else "it acted a moment ago" if now - self.acted_at < cooldown
                else "one more read first" if self.stray_reads < 2
                else None)
        if stray and not held:
            out["did"] = self._act(why)
        elif held:
            out["held"] = held
        elif not stray and self.fail_streak:
            self.fail_streak = 0
        self.last = out
        return out

    def _act(self, why: str) -> str:
        self.acted_at = self.clock()
        self.stray_reads = 0
        got = self.to_jarvis() or {}
        if got.get("ok"):
            # Confirm the TV actually left Amazon's Home/screensaver; if it
            # stays stuck on the screensaver, back off so we do not spam acts.
            after = self.read_tv() or {}
            if after.get("dreaming") or after.get("app") == "fire tv home":
                self.fail_streak += 1
                did = "HDMI 2 (still on TV screen, backing off)"
            else:
                self.fail_streak = 0
                did = "HDMI 2"
        else:
            self.fail_streak += 1
            did = f"HDMI 2 failed: {got.get('error') or 'no answer'}"
        self._write({"t": round(self.acted_at, 3), "why": why, "did": did})
        return did

    def _write(self, row: dict) -> None:
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a") as f:
                f.write(json.dumps(row) + "\n")
        except Exception:
            pass
        if not devmode.ACTIVE:
            print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} bedroom hold: '
                  f'{row["why"]}: {row["did"]}', flush=True)


_rule: Rule | None = None


def start(**kw) -> Rule | None:
    """Run the rule once a minute on its own thread. A dev run never does:
    the laptop shares the bedroom's network."""
    global _rule
    if devmode.ACTIVE or _rule is not None:
        return _rule
    _rule = Rule(**kw)

    def loop() -> None:
        while True:
            try:
                _rule.tick()
            except Exception as e:
                _rule.stray_reads = 0
                _rule.last = {"stray": False, "why": f"read failed: {str(e)[:120]}", "at": time.time()}
            time.sleep(EVERY_S)
    threading.Thread(target=loop, daemon=True, name="bedroom-hold").start()
    return _rule


def state() -> dict:
    """GET /bedroom-hold: what the rule last saw, and whether it is on."""
    r = _rule
    return {"running": r is not None, "off": r.off() if r else None,
            "last": dict(r.last) if r else None, "idle_min": IDLE_S // 60}
