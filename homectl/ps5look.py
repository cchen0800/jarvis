"""The living room's Game look, put on when the PS5 wakes.

Chris, 2026-12-18: "when the PS five turns on ... the lights automatically go
into a preset light mode", and he picked Game, with the lights from before
coming back after. So this is not an offer: it acts by itself.

The PS5 is asked every POLL_S whether it is on (livingidle.ps5_state, one
discovery packet that a PS5 answers from rest mode and that never wakes it).
Only a change counts: the PS5 going from rest, off or unknown to on puts the
look on. A PS5 that is already on when this starts is left alone, and a
light changed while it plays stays changed, because the look is put on once
per wake.

The look is a MovieLook (homectl/movielook.py) for the living room with the
Game look, so the saved lights come back the same way: when the PS5 rests
or goes off, or the TV goes off. Any light set since wins, and then nothing
is put back. A light show playing in the living room is a choice too, so it
stays and the look is not put on. Lights only: the TV and its input are not
touched.
"""
from __future__ import annotations

import sys
import threading
import time
from typing import Callable

from . import devmode

POLL_S = 10.0
LOOK = "living_room_game"


class Ps5Look:
    def __init__(self, look, ps5: Callable[[], str | None], showing: Callable[[], bool] | None = None,
                 note: Callable[..., None] | None = None):
        self.look, self.ps5 = look, ps5
        self.showing = showing or (lambda: False)
        self.note = note or (lambda *a, **k: None)
        self.was: str | None = "unread"
        self.last: dict = {}

    def tick(self) -> str:
        """One read of the PS5. What it did, for the status."""
        now = self.ps5()
        was, self.was = self.was, now
        if was == "unread" or now != "on" or was == "on":
            return "nothing"
        if self.showing():
            self.note("ps5_look", did="kept the light show")
            return "kept the light show"
        got = self.look.put_on()
        did = "Game look" if got.get("ok") else f"failed: {got.get('error')}"
        self.note("ps5_look", did=did)
        return did

    def status(self) -> dict:
        return {"ps5": self.was if self.was != "unread" else None, "look": self.look.status(), **self.last}


_running: Ps5Look | None = None


def start(**kw) -> Ps5Look | None:
    """Ask the PS5 every POLL_S on its own thread. A dev run never does: the
    laptop shares the living room's network and lights."""
    global _running
    if devmode.ACTIVE or _running is not None:
        return _running
    _running = Ps5Look(**kw)

    def loop() -> None:
        while True:
            try:
                did = _running.tick()
                if did != "nothing":
                    _running.last = {"did": did, "at": time.time()}
            except Exception as e:
                print(f"ps5 look: {e}", file=sys.stderr)
            time.sleep(POLL_S)
    threading.Thread(target=loop, daemon=True, name="ps5-look").start()
    return _running


def state() -> dict:
    return _running.status() if _running else {"running": False}
