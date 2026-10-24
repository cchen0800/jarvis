"""One live picture of each TV's power and input, kept by the Mini for the phone.

Until 2026-10-23 the phone asked each TV about its power and input once every
30 seconds, and after its own presses. A TV turned on or off with its own
remote, or from the other phone, kept the old picture on the phone for up to
half a minute. The press record has Turn on pressed seven times in five
minutes on 2026-10-17, by someone who could not tell it had worked.

Now one Watch per TV reads the TV in the background:

- every FAST_S while a phone is looking (a `wait()` in the last LOOK_S), while
  a press is on its way, and for AFTER_S after one;
- every `slow` seconds otherwise.

A phone holds one request open (`wait`) and gets the answer the moment the
picture changes. A press marks the TV busy first (`begin`), so both phones
show "Waking..." at once, and `end` reads the TV before it clears the mark,
so no phone sees the old state between the two.

The read itself belongs to the TV's own module (firetv.read, livingtv.status):
this file only decides when to read and who to tell.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

FAST_S = 1.5        # a status read costs the TV 0.2 to 0.4 s (measured 2026-10-23)
LOOK_S = 40.0       # a phone that held a wait this recently is still looking
AFTER_S = 20.0      # fast reads for this long after a press ends
WAIT_MAX_S = 25.0   # under the 30 s the phone waits for an answer

# What a change is. A read that differs only in its clock is the same picture.
MEANING = ("reachable", "on", "awake", "input", "showing", "app", "paired",
           "wake", "sleep_at")


class Watch:
    def __init__(self, room: str, read: Callable[[], dict], slow: float):
        self.room = room
        self._read = read
        self.slow = slow
        self._cond = threading.Condition()
        self._kick = threading.Event()
        self._state: dict = {}
        self._busy: dict | None = None
        self._version = 0
        self._looking_until = 0.0
        self._acted_at = 0.0
        self._read_at = 0.0
        self._reading = threading.Lock()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------ the loop

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True,
                                            name=f"tvwatch-{self.room}")
            self._thread.start()

    def _loop(self) -> None:
        while True:
            self.refresh()
            self._kick.wait(self.interval())
            self._kick.clear()

    def interval(self) -> float:
        now = time.time()
        if (self._busy or now < self._looking_until
                or now - self._acted_at < AFTER_S):
            return FAST_S
        return self.slow

    def refresh(self) -> dict:
        """Read the TV now and tell every waiter when the picture changed.
        One read at a time: a second caller gets the read already on its way."""
        if not self._reading.acquire(blocking=False):
            with self._reading:
                pass
            return self.seen()
        try:
            try:
                got = dict(self._read() or {})
            except Exception as e:      # the TV's module answers; this is a guard
                got = {"reachable": False, "error": str(e)[:160]}
            got["at"] = time.time()
            self._put(got)
            return self.seen()
        finally:
            self._reading.release()

    def _put(self, got: dict) -> None:
        with self._cond:
            changed = _meaning(got) != _meaning(self._state)
            self._state = got
            self._read_at = got.get("at", time.time())
            if changed:
                self._version += 1
                self._cond.notify_all()

    # ------------------------------------------------------------ the API

    def seen(self) -> dict:
        """The last picture, with its age, the press on its way and a
        version that changes with every change worth showing."""
        with self._cond:
            out = dict(self._state)
            out["busy"] = dict(self._busy) if self._busy else None
            out["version"] = self._version
        out["age"] = round(max(0.0, time.time() - out.get("at", 0.0)), 1) if out.get("at") else None
        return out

    def fresh(self, max_age: float) -> dict:
        """A picture no older than max_age seconds: the last one, or a new read."""
        if time.time() - self._read_at <= max_age and self._state:
            return self.seen()
        return self.refresh()

    def wait(self, after: int | None, timeout: float = WAIT_MAX_S) -> dict:
        """The picture once its version is not `after`, or after `timeout`.
        A phone that waits is looking, so the TV is read fast meanwhile."""
        timeout = max(0.0, min(float(timeout), WAIT_MAX_S))
        first = time.time() + LOOK_S
        if first > self._looking_until:
            fast_now = time.time() >= self._looking_until and not self._busy
            self._looking_until = first
            if fast_now:
                self._kick.set()        # the first look: do not wait out a slow gap
        with self._cond:
            if after is None or after != self._version:
                pass
            else:
                self._cond.wait_for(lambda: self._version != after, timeout)
        return self.seen()

    def kick(self) -> None:
        self._kick.set()

    def begin(self, what: str, to: str | None = None) -> None:
        """A press is on its way: every phone shows it now."""
        with self._cond:
            self._busy = {"what": what, "to": to, "since": time.time()}
            self._version += 1
            self._cond.notify_all()
        self._kick.set()

    def end(self) -> None:
        """The press is done. Read the TV first, then clear the mark, as one
        change, so no phone sees the old picture in between."""
        self._acted_at = time.time()
        # After any read already on its way: one that left before the press
        # landed would otherwise put the old picture back after this one.
        with self._reading:
            try:
                got = dict(self._read() or {})
            except Exception as e:
                got = {"reachable": False, "error": str(e)[:160]}
            got["at"] = time.time()
            with self._cond:
                self._busy = None
                self._state = got
                self._read_at = got["at"]
                self._version += 1
                self._cond.notify_all()
        self._kick.set()

    def acting(self, what: str, to: str | None = None):
        """`with watch.acting("on"):` around a press."""
        return _Acting(self, what, to)


class _Acting:
    def __init__(self, watch: Watch, what: str, to: str | None):
        self.watch, self.what, self.to = watch, what, to

    def __enter__(self):
        self.watch.begin(self.what, self.to)
        return self

    def __exit__(self, *exc):
        self.watch.end()
        return False


def _meaning(state: dict) -> tuple:
    return tuple(state.get(k) for k in MEANING)
