"""The living room TV goes back to its screensaver when nobody is using it.

Chris, 2026-11-03: "the TV in the living room, if no one is using the PS5 or
actively watching stuff on it ... should always default back to the theme
screensaver." So this is the one thing that moves the living room TV with no
press behind it. The bedroom is not touched: its input stays Chris's alone
(firetv.his_screen).

Once a minute, while the panel was last seen lit, the rule reads what the TV
shows and asks if anyone uses it:

- Amazon's own screensaver is up: idle now. The TV starts it by itself after
  5 minutes with no press on its remote and no app keeping the screen on
  (its `screen_off_timeout`). An app that plays a video keeps the screen on,
  so a Fire TV app is never judged any other way: a film with no published
  playback state still holds the screen.
- The PS5 (HDMI 3): idle when the PS5 says it rests ("620 Server Standby" to
  a discovery request, which does not wake it), or it does not answer and
  the TV sees no picture on its socket. A PS5 that is on is in use: it rests
  itself after its own idle time, and then this rule acts.
- HDMI 1: idle when the TV sees no picture on that socket.
- The Jarvis PC (HDMI 2): its screensaver already up is done. Its Home is
  idle with no press for IDLE_S (its own 5 minute rule runs only while its
  Home page has focus). A game, the same. A feed (TikTok, Instagram, Ultra
  scroll) plays clip after clip by itself, so it is idle after FEED_IDLE_S
  with no press. A video or music is idle once it has been paused or gone,
  with no press, for IDLE_S. A video that plays is never idle.

Each verdict must hold on two reads in a row. Nothing happens within GRACE_S
of a press on the phone or on the TV's own remote, or of a change in what
the TV shows (someone just picked it), and not again for COOLDOWN_S after
the rule acted.

What it does: the PC shows the screensaver Chris picked for the room
({"type": "standby", "scene": <his pick>}, server._kept_standby; which
keeps the app's place first), then the TV turns to HDMI 2 if it is
elsewhere. Each time is one row in var/living_idle.jsonl.

`touch var/living-idle-off` stops it. LIVING_IDLE=off in .env does too.
"""
from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Callable

from . import config, devmode

IDLE_S = 10 * 60
FEED_IDLE_S = 20 * 60
GRACE_S = 3 * 60
COOLDOWN_S = 10 * 60
EVERY_S = 60.0
# The phone's app ids for the P3's endless feeds.
FEEDS = {"tiktok", "instagram", "reels", "shorts", "ultra"}
VAR = config.APP_DIR / "var"
OFF = VAR / "living-idle-off"
LOG = VAR / ("living_idle.dev.jsonl" if devmode.ACTIVE else "living_idle.jsonl")


# ------------------------------------------------------------------ the PS5

PS5_PORT = 9302
_SEARCH = b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030010\n"
_ps5 = {"host": None}


def ps5_state(timeout: float = 1.5) -> str | None:
    """"on", "rest", or None when no PS5 answered. A discovery request,
    which a PS5 answers from rest mode and which never wakes it."""
    targets = ["255.255.255.255", "192.168.1.255"] + ([_ps5["host"]] if _ps5["host"] else [])
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            s.settimeout(0.3)
            for t in targets:
                try:
                    s.sendto(_SEARCH, (t, PS5_PORT))
                except OSError:
                    pass
            end = time.time() + timeout
            while time.time() < end:
                try:
                    data, addr = s.recvfrom(2048)
                except socket.timeout:
                    continue
                said = data.decode("utf-8", "replace")
                if "host-type:PS5" not in said:
                    continue
                _ps5["host"] = addr[0]
                first = said.split("\n", 1)[0]
                if " 200 " in first:
                    return "on"
                if " 620 " in first:
                    return "rest"
    except OSError:
        return None
    return None


# --------------------------------------------------------------- the verdict

def shown(tv: dict, p3: dict | None) -> str:
    """One name for what the TV shows. A change of it means someone picked
    something, so the rule waits."""
    if tv.get("dreaming"):
        return "dream"
    if tv.get("input") == "HDMI_2":
        p3 = p3 or {}
        if not p3.get("connected"):
            return "pc:down"
        if p3.get("sleeping"):
            return "pc:saver"
        if p3.get("game"):
            return "pc:game"
        return "pc:" + (p3.get("app") or "home")
    if tv.get("input"):
        return tv["input"]
    return "app:" + (tv.get("app") or "")


def verdict(tv: dict, p3: dict | None, ps5: str | None, quiet_s: float) -> tuple[bool, str]:
    """(idle, why) for one read. `quiet_s` is how long since the last press
    anyone made, on the phone or on the TV's remote."""
    p3 = p3 or {}
    if tv.get("dreaming"):
        return True, "the TV's own screensaver is up"
    where = tv.get("input")
    if where == "HDMI_3":
        if ps5 == "on":
            return False, "the PS5 is on"
        if ps5 == "rest":
            return True, "the PS5 rests"
        if tv.get("signal", {}).get("HDMI_3") in (1, 2):
            return True, "the PS5 is off and its socket has no picture"
        return False, "the PS5 did not answer"
    if where == "HDMI_1":
        if tv.get("signal", {}).get("HDMI_1") in (1, 2):
            return True, "HDMI 1 has no picture"
        return False, "HDMI 1 has a picture"
    if where == "HDMI_2":
        if not p3.get("connected"):
            return False, "the PC is not answering"
        if p3.get("sleeping"):
            return False, "the screensaver is up"
        app = p3.get("app")
        if p3.get("game") or not app:
            what = "a game" if p3.get("game") else "Home"
            return quiet_s >= IDLE_S, f"{what}, no press for {int(quiet_s // 60)} min"
        if app in FEEDS or p3.get("ultra"):
            return quiet_s >= FEED_IDLE_S, f"a feed, no press for {int(quiet_s // 60)} min"
        media = p3.get("media")
        if media and not media.get("paused"):
            return False, "a video plays"
        paused = p3.get("paused_s") or 0.0
        still = min(quiet_s, paused)
        return still >= IDLE_S, f"paused {int(paused // 60)} min, no press for {int(quiet_s // 60)} min"
    # A Fire TV app or the TV's own Home: only the TV's screensaver says so.
    return False, "an app on the TV"


# ----------------------------------------------------------------- the loop

class Rule:
    """The rule and its memory. Each read goes through `tick`, so a test can
    give it any TV and any clock."""

    def __init__(self, *, seen: Callable[[], dict], read_tv: Callable[[], dict],
                 read_p3: Callable[[], dict | None], read_media: Callable[[], dict | None],
                 ps5: Callable[[], str | None], standby: Callable[[], dict],
                 to_pc: Callable[[], dict], phone_press: Callable[[], float],
                 clock: Callable[[], float] = time.time, log: Path | None = None):
        self.seen, self.read_tv, self.read_p3, self.read_media = seen, read_tv, read_p3, read_media
        self.ps5, self.standby, self.to_pc, self.phone_press = ps5, standby, to_pc, phone_press
        self.clock = clock
        self.log = log or LOG
        self.what = ""
        self.what_at = 0.0
        self.paused_at: float | None = None
        self.idle_reads = 0
        self.acted_at = 0.0
        self.last: dict = {}

    def off(self) -> bool:
        return OFF.exists() or str(config.ENV.get("LIVING_IDLE", "")).lower() in ("off", "0", "no")

    def _forget(self, why: str) -> dict:
        self.what, self.idle_reads, self.paused_at = "", 0, None
        self.last = {"idle": False, "why": why, "at": self.clock()}
        return self.last

    def tick(self) -> dict:
        now = self.clock()
        if self.off():
            return self._forget("switched off")
        seen = self.seen() or {}
        if seen.get("busy") or not seen.get("on"):
            return self._forget("the TV is busy" if seen.get("busy") else "the TV is off")
        tv = self.read_tv() or {}
        if tv.get("busy") or not tv.get("on"):
            return self._forget("the TV is busy" if tv.get("busy") else "the TV is off")
        p3 = self.read_p3()
        if p3 is not None and tv.get("input") == "HDMI_2" and p3.get("connected") \
                and not p3.get("sleeping") and p3.get("app") and not p3.get("game") \
                and p3.get("app") not in FEEDS and not p3.get("ultra"):
            p3 = dict(p3, media=self.read_media())
            playing = bool(p3["media"] and not p3["media"].get("paused"))
            if playing:
                self.paused_at = None
            elif self.paused_at is None:
                self.paused_at = now
            p3["paused_s"] = now - self.paused_at if self.paused_at is not None else 0.0
        else:
            self.paused_at = None
        what = shown(tv, p3)
        if what != self.what:
            self.what, self.what_at, self.idle_reads = what, now, 0
        tv_press = tv.get("press_ago")
        quiet = min(now - (self.phone_press() or 0.0),
                    tv_press if tv_press is not None else float("inf"))
        ps5 = self.ps5() if tv.get("input") == "HDMI_3" else None
        idle, why = verdict(tv, p3, ps5, quiet)
        self.idle_reads = self.idle_reads + 1 if idle else 0
        out = {"idle": idle, "why": why, "shows": what, "reads": self.idle_reads, "at": now}
        held = (None if not idle
                else "the PC is not answering" if not (p3 or {}).get("connected")
                else "a press a moment ago" if quiet < GRACE_S
                # Amazon's screensaver coming on is the TV's own verdict,
                # not a person picking something.
                else "it changed a moment ago" if now - self.what_at < GRACE_S and what != "dream"
                else "it acted a moment ago" if now - self.acted_at < COOLDOWN_S
                else "one more read first" if self.idle_reads < 2
                else None)
        if idle and not held:
            out["did"] = self._act(tv, p3, why)
        elif held:
            out["held"] = held
        self.last = out
        return out

    def _act(self, tv: dict, p3: dict | None, why: str) -> str:
        self.acted_at = self.clock()
        self.idle_reads = 0
        did = []
        if not (p3 or {}).get("sleeping"):
            got = self.standby() or {}
            did.append("screensaver" if got.get("ok", True) else f"screensaver failed: {got.get('error')}")
        if tv.get("input") != "HDMI_2":
            got = self.to_pc() or {}
            did.append("HDMI 2" if got.get("ok") and got.get("input") == "HDMI_2"
                       else f"HDMI 2 failed: {got.get('error') or got.get('said') or 'no answer'}")
        said = ", ".join(did) or "nothing to do"
        self._write({"t": round(self.acted_at, 3), "shows": self.what, "why": why, "did": said})
        return said

    def _write(self, row: dict) -> None:
        try:
            self.log.parent.mkdir(parents=True, exist_ok=True)
            with self.log.open("a") as f:
                f.write(json.dumps(row) + "\n")
        except Exception:
            pass
        if not devmode.ACTIVE:
            print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} living idle: {row["shows"]}, '
                  f'{row["why"]}: {row["did"]}', flush=True)


_rule: Rule | None = None


def start(**kw) -> Rule | None:
    """Run the rule once a minute on its own thread. A dev run never does:
    the laptop shares the living room's network."""
    global _rule
    if devmode.ACTIVE or _rule is not None:
        return _rule
    _rule = Rule(**kw)

    def loop() -> None:
        while True:
            try:
                _rule.tick()
            except Exception as e:
                _rule.last = {"idle": False, "why": f"read failed: {str(e)[:120]}", "at": time.time()}
            time.sleep(EVERY_S)
    threading.Thread(target=loop, daemon=True, name="living-idle").start()
    return _rule


def state() -> dict:
    """GET /living-idle: what the rule last saw, and whether it is on."""
    r = _rule
    return {"running": r is not None, "off": r.off() if r else None,
            "last": dict(r.last) if r else None,
            "idle_min": IDLE_S // 60, "feed_idle_min": FEED_IDLE_S // 60}
