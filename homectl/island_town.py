"""One town for every screen.

Chris, 2026-10-08: "make the whole town the same on every screen". Each web
page used to run the town itself, so two screens showed two towns. Now this
machine runs one town while a page watches: `node design/village/town_sim.mjs`,
the same town code with no picture. It writes how the town looks 20 times a
second, one line of JSON each (design/village/mirror.js says what is in a
line), and every page draws those lines (GET /island/town).

The town starts when the first page watches and stops IDLE seconds after the
last one leaves, so it costs nothing while nobody looks. It is told the
island's message (orders, names, weather) every few seconds and at once after
a change, and where each player's Smiski stands whenever a page reports it
(homectl/island_live.py).

A page that just came in starts at the next whole picture (a line with
"k":1, one a second). A page too slow to keep up starts again at the next
whole picture, too. If the town cannot start, or stops, the watch ends and
the page runs its own town as before.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Callable, Iterator

IDLE = 45.0          # seconds the town runs on after the last page leaves
TELL = 5.0           # seconds between the island's message, told again
RETRY = 30.0         # seconds before a town that would not start is tried again
KEPT = 80            # lines kept for a page to catch up from (4 seconds)
QUIET = 10.0         # a town that writes nothing this long is taken as stopped
NODE = ("/opt/homebrew/bin/node", "/usr/local/bin/node")


def node() -> str | None:
    """The node program, or None where there is none."""
    return shutil.which("node") or next((n for n in NODE if Path(n).is_file()), None)


class Town:
    def __init__(self, script: Path, island: Callable[[], dict], reports: Callable[[], dict],
                 cmd: list[str] | None = None, idle: float = IDLE) -> None:
        self.script, self.island, self.reports = script, island, reports
        self.cmd, self.idle = cmd, idle
        self._cond = threading.Condition()
        self._proc: subprocess.Popen | None = None
        self._lines: deque[tuple[int, bool, bytes]] = deque(maxlen=KEPT)
        self._seq = 0
        self._watchers = 0
        self._left = 0.0
        self._failed = -1e9
        self._write = threading.Lock()

    # ---- the town's program ----
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self) -> bool:
        """Start the town. Called with the condition held."""
        if self.running():
            return True
        if time.monotonic() - self._failed < RETRY:
            return False
        cmd = self.cmd or ([node() or "", str(self.script)])
        try:
            if not cmd[0]:
                raise FileNotFoundError("node")
            self._proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.DEVNULL, cwd=str(self.script.parent))
        except OSError:
            self._proc, self._failed = None, time.monotonic()
            return False
        self._lines.clear()
        proc = self._proc
        threading.Thread(target=self._read, args=(proc,), daemon=True, name="island-town-read").start()
        threading.Thread(target=self._keep, args=(proc,), daemon=True, name="island-town-keep").start()
        return True

    def _read(self, proc: subprocess.Popen) -> None:
        """Every line the town writes, kept for the pages."""
        for raw in proc.stdout:
            line = raw.strip()
            if not line.startswith(b"{"):
                continue
            with self._cond:
                self._seq += 1
                self._lines.append((self._seq, b'"k":1' in line[:40], line))
                self._cond.notify_all()
        with self._cond:
            if self._proc is proc:
                # It stopped by itself: not tried again at once.
                self._proc, self._failed = None, time.monotonic()
            self._cond.notify_all()

    def _keep(self, proc: subprocess.Popen) -> None:
        """Tell the town the island's message now and then, and stop it when nobody watches."""
        first = True
        while proc.poll() is None:
            try:
                self._say(proc, {"island": self.island(), **({"at": self.reports()} if first else {})})
            except Exception:
                pass   # the next turn tells it again
            first = False
            time.sleep(TELL)
            with self._cond:
                if self._proc is proc and self._watchers == 0 and time.monotonic() - self._left > self.idle:
                    self._proc = None
                    break
        self._end(proc)

    def _say(self, proc: subprocess.Popen, what: dict) -> None:
        with self._write:
            try:
                proc.stdin.write(json.dumps(what, separators=(",", ":"), default=str).encode() + b"\n")
                proc.stdin.flush()
            except (OSError, ValueError):
                pass   # it stopped: the reader says so

    @staticmethod
    def _end(proc: subprocess.Popen) -> None:
        try:
            proc.stdin.close()   # the town stops when its stdin closes
        except OSError:
            pass
        try:
            proc.wait(2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(2)
        try:
            proc.stdout.close()
        except OSError:
            pass

    def tell(self, what: dict) -> None:
        """Something the town should hear now (a new place, the island after a change). Nothing if it is not running."""
        proc = self._proc
        if proc is not None and proc.poll() is None:
            self._say(proc, what)

    def tell_island(self) -> None:
        if self.running():
            try:
                self.tell({"island": self.island()})
            except Exception:
                pass

    def stop(self) -> None:
        with self._cond:
            proc, self._proc = self._proc, None
            self._cond.notify_all()
        if proc is not None:
            self._end(proc)

    # ---- a page that watches ----
    def watch(self, longest: float = 1800.0) -> Iterator[bytes]:
        """The town's lines for one page, from the next whole picture on.

        Ends when the town stops or cannot start, or after `longest`
        seconds (the page asks again)."""
        with self._cond:
            if not self._start():
                return
            self._watchers += 1
            proc, seen, started = self._proc, self._seq, False
        until = time.monotonic() + longest
        try:
            while time.monotonic() < until:
                with self._cond:
                    waited = time.monotonic()
                    while self._proc is proc and self._seq == seen:
                        if not self._cond.wait(1.0) and time.monotonic() - waited > QUIET:
                            return
                    if self._proc is not proc:
                        return
                    new = [l for l in self._lines if l[0] > seen]
                    # Lines were dropped while this page was slow: a whole picture first.
                    if started and new and new[0][0] != seen + 1:
                        started = False
                    seen = self._seq
                for _, whole, line in new:
                    if not started:
                        if not whole:
                            continue
                        started = True
                    yield line
        finally:
            with self._cond:
                self._watchers -= 1
                self._left = time.monotonic()
