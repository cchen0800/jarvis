"""When something in the room is not a finger, stop answering it.

homectl/snaps.py decides what a snap SOUNDS like. This decides what a snap
TURNED OUT to be, which is the only question a rule about sound cannot ask.

Chris's GameCube controller passes the snap rule: the buttons are bright,
they come out of quiet, and they stop dead, which is the whole shape of a
snap. On 2026-09-03 it woke Jarvis 126 times in a day, roughly one every
thirty-five seconds while he played, and every one of those sessions came
back the same way: connected, fed twenty-odd seconds of room, nought turns,
nothing said.

That is the signal. A snap Chris meant is followed by Chris talking. A snap
the room made is followed by silence. So the guard counts the run of snap
wakes that produced no words, and after three it stops honouring snaps for a
while. Each time it trips again without a good one in between, the wait
doubles, up to an hour: a controller clicks all evening, and the guard should
not have to relearn that every ten minutes.

Deliberately NOT here:

- The wake word. Chris's name for him always works. This mutes one shortcut,
  never the ear.
- Any clearing on a word wake. It was tempting (he is clearly here, so let
  the snap work again), but the controller is still clicking, so it just buys
  three more false wakes per conversation and restarts the churn.
- Silence. Whatever refuses a pair of snaps says so in the log, with when
  they come back, because a silent no is the failure this room has never
  forgiven.

State lives in the process, so a restart forgives everything. That is the
right default: a restart usually means the room changed.
"""
from __future__ import annotations

import time

DUDS = 3                # snap wakes in a row with no words before it mutes
FIRST_S = 600.0         # the first wait, ten minutes
MAX_S = 3600.0          # the longest wait, an hour
FORGET_S = 7200.0       # no snap wake for two hours and the run is forgotten


class SnapGuard:
    def __init__(self) -> None:
        self.duds = 0
        self.muted_until = 0.0
        self.wait_s = FIRST_S
        self.last_wake = 0.0

    def allowed(self, now: float | None = None) -> bool:
        """May a double snap wake him right now?"""
        return (now or time.time()) >= self.muted_until

    def muted_for(self, now: float | None = None) -> float:
        """Seconds left on the mute, for the log line that refuses."""
        return max(0.0, self.muted_until - (now or time.time()))

    def woke(self, now: float | None = None) -> None:
        """A double snap just woke him."""
        now = now or time.time()
        if self.last_wake and now - self.last_wake > FORGET_S:
            self.duds, self.wait_s = 0, FIRST_S
        self.last_wake = now

    def settled(self, spoke: bool, now: float | None = None) -> float:
        """What the session that snap opened turned out to be.

        `spoke` is whether the model came back with anything at all. Returns
        the seconds just muted, or 0.0 for no change, so the caller can say so.
        """
        now = now or time.time()
        if spoke:
            self.duds, self.wait_s, self.muted_until = 0, FIRST_S, 0.0
            return 0.0
        self.duds += 1
        if self.duds < DUDS:
            return 0.0
        self.muted_until = now + self.wait_s
        muted = self.wait_s
        self.wait_s = min(self.wait_s * 2, MAX_S)
        self.duds = 0
        return muted


GUARD = SnapGuard()
