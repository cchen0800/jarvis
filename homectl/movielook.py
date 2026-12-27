"""The Movie look, offered on the phone when a video plays, in either room.

On 25 Oct Chris started an HBO film and set the lights by hand 2 minutes
in. He asked for the room to help, and decided it starts as an offer, not
automatic (audit 2026-10-25, "The rules, ranked", rule 1). The phone shows
"Movie look?" under the video once a film app, or a video of 20 minutes or
more, has played 90 s after dark (web/remote.js movieOffer). Yes comes here.

Yes saves the room's lights and puts on the bedroom's Movie look, which has
no TV part, so the screen is never touched. The saved lights come back when
the app closes, after 2 minutes paused, or when the TV goes off. Any light
he set since wins: then nothing is put back. Every answer, Yes or Not now,
is a row in the record of presses, so after two weeks the count says
whether an "Always" button is worth it.

Since 2026-12-18 the living room has one too (Chris: "add the movie look
offer to the living room too"). Each room is its own MovieLook, with its own
look (the living room's is living_room_movie) and its own way to read its TV:
the living room's is read through the P3 (server.py _MOVIE_LIVING).
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import config, devmode

LOOK = "movie"
ROOM = config.DEFAULT_ROOM
PAUSE_S = 120.0      # paused this long, the film is over
CHECK_S = 20.0       # how often the watch reads the TV while the look is on
SETTLE_S = 3.0       # a close that comes with a look (Night) lands first


class MovieLook:
    def __init__(self, presets, lights, read_media: Callable[[], dict | None],
                 tv_awake: Callable[[], bool | None], app_open: Callable[[], bool],
                 note: Callable[..., None] | None = None, showing: Callable[[], bool] | None = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep,
                 room: str = ROOM, look: str = LOOK, tv_name: str = "bedroom TV"):
        self.presets, self.lights = presets, lights
        self.read_media, self.tv_awake, self.app_open = read_media, tv_awake, app_open
        self.note = note or (lambda *a, **k: None)
        self.showing = showing or (lambda: False)
        self.clock, self.sleep = clock, sleep
        self.room, self.look, self.tv_name = room, look, tv_name
        self.lock = threading.Lock()
        self.on = False
        self.saved: dict = {}
        self.scene: str | None = None
        self.set_at = 0.0
        self.paused_since: float | None = None
        self.state_file: Path | None = (
            None if devmode.ACTIVE
            else config.APP_DIR / "var" / f"movielook_{self.room.replace(' ', '_')}.json"
        )
        self._restore()

    def _persist(self) -> None:
        if not self.state_file:
            return
        try:
            if not self.on:
                self.state_file.unlink(missing_ok=True)
                return
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"on": True, "saved": self.saved, "scene": self.scene, "set_at": self.set_at}))
            tmp.replace(self.state_file)
        except OSError:
            pass

    def _restore(self) -> None:
        if not self.state_file:
            return
        try:
            data = json.loads(self.state_file.read_text())
            if isinstance(data, dict) and data.get("on") and isinstance(data.get("saved"), dict):
                self.on = True
                self.saved = data["saved"]
                self.scene = data.get("scene")
                self.set_at = float(data.get("set_at") or 0.0)
        except (OSError, ValueError):
            pass

    def status(self) -> dict:
        return {"on": self.on, "since": self.set_at if self.on else None}

    def answer(self, yes: bool) -> dict:
        """The phone's Yes or Not now."""
        self.note("movie_offer", answer="yes" if yes else "no")
        if not yes:
            return {"ok": True}
        return self.put_on()

    def put_on(self) -> dict:
        with self.lock:
            if self.on:
                return {"ok": True, "message": "Movie look"}
            if not self.app_open():
                return {"ok": False, "error": f"Nothing is playing on the {self.tv_name}."}
            try:
                saved = self.presets.snapshot(self.room)
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            scene = (config.read_state().get("room_scenes") or {}).get(self.room)
            got = self.presets.apply(self.look, chosen=True, room=self.room)
            self.on, self.saved, self.scene = True, saved, scene
            self.set_at, self.paused_since = self.clock(), None
            self._persist()
        threading.Thread(target=self._watch, daemon=True, name="movie-look").start()
        return {"ok": bool(got.get("ok", True)), "message": "Movie look"}

    def end(self, why: str) -> dict:
        """The film is over: put the saved lights back, unless a light was
        set since. Waits SETTLE_S first, so a look that came with the close
        (Night) has claimed its lights before they are compared."""
        with self.lock:
            if not self.on:
                return {"ok": True, "put_back": False}
            self.on = False
            saved, scene, set_at = self.saved, self.scene, self.set_at
            self._persist()
        self.sleep(SETTLE_S)
        changed = self._changed(saved, set_at)
        if changed:
            self.note("movie_look", ended=why, put_back=False)
            return {"ok": True, "put_back": False, "why": changed}
        got = self.presets.put_back(saved, self.room, scene=scene)
        self.note("movie_look", ended=why, put_back=True)
        return {"ok": bool(got.get("ok")), "put_back": True}

    def _changed(self, saved: dict, set_at: float) -> str:
        """Why the room is not Movie any more, or "" when it still is."""
        if (config.read_state().get("room_scenes") or {}).get(self.room) != self.look:
            return "another look was put on"
        if self.showing():
            return "a light show is playing"
        # The look claims each light as it lands; a claim after that is a
        # hand on a light.
        for name in saved:
            if self.lights.claimed_at(name) > set_at + 1.0:
                return f"{name} was changed"
        return ""

    def tick(self) -> str | None:
        """One look at the TV while the look is on. The reason the film is
        over, or None while it plays."""
        if self.tv_awake() is False:
            return "the TV went off"
        if not self.app_open():
            return "the app closed"
        m = self.read_media()
        if m is None:
            return None
        if m.get("paused"):
            self.paused_since = self.paused_since or self.clock()
            if self.clock() - self.paused_since >= PAUSE_S:
                return "paused for 2 minutes"
        else:
            self.paused_since = None
        return None

    def _watch(self) -> None:
        while self.on:
            self.sleep(CHECK_S)
            if not self.on:
                return
            try:
                why = self.tick()
            except Exception as e:
                print(f"movie look: {e}", file=sys.stderr)
                continue
            if why:
                self.end(why)
                return
