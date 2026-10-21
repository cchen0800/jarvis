"""The island's friends: who may play Smiski Island besides the owner.

Chris, 2026-10-09: "give me a quick place to add emails (in the jarvis app)
and once i add it there they can login and begin their character". The
phone remote's Settings has the place (web/remote.js); this file keeps the
list and puts each address on the Google gate's own list.

- **Two lists, in this order.** A friend must be on the gate's list
  (`emails.txt`, read by oauth2-proxy) to sign in at all. server.py reads
  anyone on that list who is not a known guest as an OWNER of the house.
  So an address goes on the friends' list FIRST and on the gate's list
  second, and comes off the gate's list first and the friends' list
  second. At no moment is a friend on the gate's list only.
- **The friends' list lives beside the gate's list,** not in `var/`: a
  wiped `var/` must not turn every friend into an owner.
- **A list that cannot be read is `None`, never empty.** server.py then
  lets no one in as an owner through the public door until it is mended.
- **One address a line, nothing else,** in both files. The gate's file has
  two readers (oauth2-proxy and server.py) and takes no comments. It is
  changed in place, never by a rename: oauth2-proxy watches the file it
  opened.
"""
from __future__ import annotations

import logging
import os
import re
import threading
from pathlib import Path

from . import config, devmode

MOST = 60            # friends at most: far more than the town has houses
EMAIL = re.compile(r"[a-z0-9][a-z0-9._+-]{0,62}@[a-z0-9][a-z0-9-]{0,62}(\.[a-z0-9-]{1,62}){1,4}")
log = logging.getLogger(__name__)


class Refused(ValueError):
    """An address that cannot be added or removed. The text is for Chris."""


def default_file(gate: str) -> Path:
    if gate and not devmode.ACTIVE:
        return Path(gate).parent / "island-friends.txt"
    return config.APP_DIR / "var" / "island_friends.dev.txt"


def _lines(path: Path) -> list[str]:
    return [line.strip().lower() for line in path.read_text().splitlines() if line.strip()]


def _write_list(path: Path, emails: list[str]) -> None:
    """The friends' list, whole or not at all. A write in place empties the
    file first, and a request read in that moment (or a deploy that killed
    the server in it) saw no friends, so every friend on the gate's list
    read as an owner. Nothing watches this file, so a rename is safe here
    (the gate's own file is the one that must be changed in place)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "w") as f:
            f.write("".join(e + "\n" for e in emails))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Friends:
    def __init__(self, path: Path, gate: Path | None = None, first: frozenset = frozenset()) -> None:
        self.path, self.gate, self.first = path, gate, frozenset(first)
        self._lock = threading.Lock()
        self._seen: tuple[float, frozenset] | None = None

    def emails(self) -> frozenset | None:
        """Every friend, or None when the list is there and cannot be read."""
        try:
            stamp = self.path.stat().st_mtime
        except FileNotFoundError:
            return self.first
        except OSError as e:
            log.warning("island friends: %s cannot be read (%s)", self.path, e)
            return None
        if self._seen is None or self._seen[0] != stamp:
            try:
                found = frozenset(_lines(self.path))
            except (OSError, UnicodeDecodeError) as e:
                log.warning("island friends: %s cannot be read (%s)", self.path, e)
                return None
            if any(not EMAIL.fullmatch(e) for e in found):
                log.warning("island friends: %s holds a line that is not an address", self.path)
                return None
            self._seen = (stamp, found)
        return self._seen[1] | self.first

    def listing(self) -> list[dict]:
        """For the phone: each friend, and `fixed` for one written in the code."""
        return [{"email": e, "fixed": e in self.first} for e in sorted(self.emails() or ())]

    def add(self, email: str, in_the_house: frozenset) -> str:
        """Add one friend. `in_the_house` is everyone the gate lets in now."""
        who = str(email or "").strip().lower()
        if not EMAIL.fullmatch(who) or len(who) > 120:
            raise Refused("That is not an email address.")
        with self._lock:
            now = self.emails()
            if now is None:
                raise Refused("The friends list cannot be read. Nothing changed.")
            if who not in now:
                if who in in_the_house:
                    # On the gate's list and not a friend: an owner or a guest
                    # of the house. Adding them here would take the house away.
                    raise Refused("That person is in the house already.")
                if len(now) >= MOST:
                    raise Refused(f"The island has {MOST} friends. Remove one first.")
                kept = _lines(self.path) if self.path.exists() else []
                _write_list(self.path, kept + [who])
                self._seen = None
                if who not in (self.emails() or ()):
                    raise Refused("The friends list did not take it. Nothing changed.")
            self._gate(lambda lines: lines if who in lines else lines + [who])
        return who

    def remove(self, email: str) -> str:
        who = str(email or "").strip().lower()
        with self._lock:
            now = self.emails()
            if now is None:
                raise Refused("The friends list cannot be read. Nothing changed.")
            if who not in now:
                raise Refused("That is not a friend of the island.")
            if who in self.first:
                raise Refused("That friend is written in the code.")
            self._gate(lambda lines: [e for e in lines if e != who])
            _write_list(self.path, [e for e in _lines(self.path) if e != who])
            self._seen = None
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
