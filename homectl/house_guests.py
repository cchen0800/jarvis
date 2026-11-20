"""House guests: friends staying over who get the living room remote.

Chris, 2026-11-20: "i have friends that are staying over and i want to give
them access to jarvis on the p3 in the living room where they are sleeping
... they create an account with their gmail and then they get access to
everything in the living room."

Chris types a friend's Gmail address in the remote's Settings ("House
guests", POST /house-guests). The friend then signs in with Google at
jarvis.leveragedxlabs.com, sees the welcome tour once (web/welcome.html),
and gets the same remote Aaron has: every panel, fixed to the living room,
nothing of the bedroom (server.py, LIVING_ROOM_REMOTE).

The rules are the island friends' rules (island/homectl/island_friends.py),
for the same reasons:

- **Two lists, in this order.** A guest must be on the gate's list
  (`emails.txt`, read by oauth2-proxy) to sign in at all, and server.py
  reads anyone on that list who is on no guest list as an OWNER. So an
  address goes on this list FIRST and on the gate's list second, and comes
  off the gate's list first and this list second.
- **This list lives beside the gate's list,** not in `var/`: a wiped
  `var/` must not turn every guest into an owner.
- **A list that cannot be read is `None`, never empty.** server.py then
  lets no one in as an owner through the public door until it is mended.
- **One address a line,** in both files. This list is written whole
  or not at all (`island_friends._write_list`), never emptied first. The gate's file is changed in
  place, never by a rename: oauth2-proxy watches the file it opened.

Who has seen the tour is kept in `var/`. Losing that file only shows the
tour again.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

from . import config, devmode
from .island_friends import _write_list   # whole or not at all

MOST = 12            # guests at most: a living room, not a hotel
EMAIL = re.compile(r"[a-z0-9][a-z0-9._+-]{0,62}@[a-z0-9][a-z0-9-]{0,62}(\.[a-z0-9-]{1,62}){1,4}")
log = logging.getLogger(__name__)


class Refused(ValueError):
    """An address that cannot be added or removed. The text is for Chris."""


def default_file(gate: str) -> Path:
    if gate and not devmode.ACTIVE:
        return Path(gate).parent / "house-guests.txt"
    return config.APP_DIR / "var" / "house_guests.dev.txt"


def welcomed_file() -> Path:
    name = "house_guests_welcomed.dev.json" if devmode.ACTIVE else "house_guests_welcomed.json"
    return config.APP_DIR / "var" / name


def _lines(path: Path) -> list[str]:
    return [line.strip().lower() for line in path.read_text().splitlines() if line.strip()]


class Guests:
    def __init__(self, path: Path, gate: Path | None = None, seen: Path | None = None) -> None:
        self.path, self.gate = path, gate
        self.seen = seen or welcomed_file()
        self._lock = threading.Lock()
        self._read: tuple[float, frozenset] | None = None

    def emails(self) -> frozenset | None:
        """Every guest, or None when the list is there and cannot be read."""
        try:
            stamp = self.path.stat().st_mtime
        except FileNotFoundError:
            return frozenset()
        except OSError as e:
            log.warning("house guests: %s cannot be read (%s)", self.path, e)
            return None
        if self._read is None or self._read[0] != stamp:
            try:
                found = frozenset(_lines(self.path))
            except (OSError, UnicodeDecodeError) as e:
                log.warning("house guests: %s cannot be read (%s)", self.path, e)
                return None
            if any(not EMAIL.fullmatch(e) for e in found):
                log.warning("house guests: %s holds a line that is not an address", self.path)
                return None
            self._read = (stamp, found)
        return self._read[1]

    def listing(self) -> list[dict]:
        """For the phone: each guest, and whether they have seen the tour."""
        seen = self._seen()
        return [{"email": e, "welcomed": e in seen} for e in sorted(self.emails() or ())]

    def add(self, email: str, in_the_house: frozenset) -> str:
        """Add one guest. `in_the_house` is everyone the gate lets in now,
        and every other guest list."""
        who = str(email or "").strip().lower()
        if not EMAIL.fullmatch(who) or len(who) > 120:
            raise Refused("That is not an email address.")
        with self._lock:
            now = self.emails()
            if now is None:
                raise Refused("The guest list cannot be read. Nothing changed.")
            if who not in now:
                if who in in_the_house:
                    # On the gate's list already: an owner, Aaron, or an
                    # island friend. Adding them here would change what
                    # they can reach without anyone asking.
                    raise Refused("That person can sign in already.")
                if len(now) >= MOST:
                    raise Refused(f"There are {MOST} guests. Remove one first.")
                kept = _lines(self.path) if self.path.exists() else []
                _write_list(self.path, kept + [who])
                self._read = None
                if who not in (self.emails() or ()):
                    raise Refused("The guest list did not take it. Nothing changed.")
            self._gate(lambda lines: lines if who in lines else lines + [who])
        return who

    def remove(self, email: str) -> str:
        who = str(email or "").strip().lower()
        with self._lock:
            now = self.emails()
            if now is None:
                raise Refused("The guest list cannot be read. Nothing changed.")
            if who not in now:
                raise Refused("That is not a house guest.")
            self._gate(lambda lines: [e for e in lines if e != who])
            _write_list(self.path, [e for e in _lines(self.path) if e != who])
            self._read = None
            self._forget(who)
        return who

    def _gate(self, change) -> None:
        """Change the gate's list in place, in one write."""
        if self.gate is None:
            return
        old = _lines(self.gate)
        new = change(list(old))
        if new == old:
            return
        if not new:
            raise Refused("That would empty the login list. Nothing changed.")
        with open(self.gate, "r+") as f:
            f.write("".join(e + "\n" for e in new))
            f.truncate()

    # ------------------------------------------------------------ the tour
    def _seen(self) -> dict:
        try:
            got = json.loads(self.seen.read_text())
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            return {}

    def welcomed(self, email: str) -> bool:
        return str(email or "").strip().lower() in self._seen()

    def mark_welcomed(self, email: str) -> None:
        who = str(email or "").strip().lower()
        if who not in (self.emails() or ()):
            return
        with self._lock:
            seen = self._seen()
            seen[who] = int(time.time())
            self.seen.parent.mkdir(parents=True, exist_ok=True)
            self.seen.write_text(json.dumps(seen, indent=1))

    def _forget(self, who: str) -> None:
        seen = self._seen()
        if seen.pop(who, None) is not None:
            self.seen.write_text(json.dumps(seen, indent=1))
