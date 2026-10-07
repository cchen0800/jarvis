"""The saved island: one JSON file, written whole or not at all.

`var/island.json` on the Mini, `var/island.dev.json` in the dev profile, so
a test or the laptop never reads as a real day. The rules live in
homectl/island.py; this file only loads and saves what they make.

- **Whole or not at all.** A save writes a temporary file in the same
  folder and renames it over the old one. A crash leaves the old file.
- **Two requests at once both land.** `update` loads, changes and saves
  under one lock on `island.lock`, which holds across threads and
  processes.
- **An older version loads.** `UPGRADES` lifts it one version at a time. A
  newer version than this code knows is refused and left alone.
- **A broken file is never replaced in silence.** It moves aside to
  `island.broken-<time>.json`, a warning names it, and `broken` holds it.
"""
from __future__ import annotations

import datetime as dt
import fcntl
import json
import logging
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from . import config, devmode, island

FILE = config.APP_DIR / "var" / ("island.dev.json" if devmode.ACTIVE else "island.json")
LA = ZoneInfo("America/Los_Angeles")
log = logging.getLogger(__name__)


def _from_0(isl: dict) -> dict:
    """Version 0 had no version number."""
    return dict(isl, version=1)


# UPGRADES[n] lifts an island of version n to version n + 1.
UPGRADES: dict[int, Callable[[dict], dict]] = {0: _from_0}


class TooNew(RuntimeError):
    """The file is from a newer game than this code."""


class Store:
    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time):
        self.path = Path(path or FILE)
        self.clock = clock
        self.broken: Path | None = None
        self._threads = threading.Lock()

    @contextmanager
    def _lock(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._threads, self.path.with_suffix(".lock").open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def load(self) -> dict | None:
        """The saved island, or None when there is none (or it was broken and moved aside)."""
        try:
            text = self.path.read_text()
        except FileNotFoundError:
            return None
        try:
            isl = json.loads(text)
            if not isinstance(isl, dict):
                raise ValueError("not an object")
        except ValueError as e:
            self._move_aside(e)
            return None
        version = isl.get("version", 0)
        if version > island.VERSION:
            raise TooNew(f"{self.path.name} is version {version}; this game knows {island.VERSION}.")
        while version < island.VERSION:
            isl = UPGRADES[version](isl)
            version = isl["version"]
        return isl

    def _move_aside(self, why: Exception) -> None:
        stamp = dt.datetime.fromtimestamp(self.clock(), LA).strftime("%Y%m%d-%H%M%S")
        aside = self.path.with_name(f"{self.path.stem}.broken-{stamp}.json")
        os.replace(self.path, aside)
        self.broken = aside
        log.warning("island: %s did not parse (%s); moved it to %s and started fresh",
                    self.path.name, why, aside.name)

    def save(self, isl: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".island-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as fh:
                json.dump(isl, fh)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def update(self, change: Callable[[dict | None], dict]) -> dict:
        """Load, change and save under the lock. If `change` raises, nothing is written."""
        with self._lock():
            isl = change(self.load())
            self.save(isl)
            return isl
