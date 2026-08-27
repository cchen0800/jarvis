#!/usr/bin/env python3
"""Watch the Mac for things worth signalling, and pulse the bedroom lights.

Sources:
  Messages   ~/Library/Messages/chat.db                  new incoming messages
  Calls      ~/Library/Application Support/CallHistoryDB new incoming calls

Both need Full Disk Access for whichever binary runs this. Without it the files
exist but every read fails, so the watcher says so once and keeps retrying
rather than dying, and starts working the moment access is granted.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from homectl import config, express

CHAT_DB = Path.home() / "Library" / "Messages" / "chat.db"
CALL_DB = (Path.home() / "Library" / "Application Support" / "CallHistoryDB"
           / "CallHistory.storedata")

POLL_SECONDS = 3
QUIET_SECONDS = 20          # one pulse per burst, not one per message
APPLE_EPOCH = 978307200     # Apple counts seconds from 2001-01-01


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


class Source:
    """One thing being watched. Reports how many new events since last check."""

    def __init__(self, name: str, path: Path, signal: str):
        self.name, self.path, self.signal = name, path, signal
        self.high_water: int | None = None
        self.warned = False
        self.last_fired = 0.0

    def available(self) -> bool:
        return self.path.exists()

    def query(self, conn: sqlite3.Connection) -> list[tuple]:
        raise NotImplementedError

    def poll(self) -> int:
        if not self.available():
            return 0
        try:
            conn = read_only(self.path)
        except Exception as e:
            if not self.warned:
                log(f"{self.name}: cannot open ({e}). "
                    "Grant Full Disk Access to this python binary. Still retrying.")
                self.warned = True
            return 0
        try:
            rows = self.query(conn)
        except Exception as e:
            if not self.warned:
                log(f"{self.name}: query failed ({e}). Likely Full Disk Access. Retrying.")
                self.warned = True
            return 0
        finally:
            conn.close()

        if self.warned:
            log(f"{self.name}: access working now.")
            self.warned = False

        if not rows:
            return 0
        newest = max(r[0] for r in rows)
        if self.high_water is None:
            # First successful read just establishes a baseline, so restarting
            # the watcher never replays history as a flurry of pulses.
            self.high_water = newest
            log(f"{self.name}: baseline at {newest}")
            return 0
        fresh = [r for r in rows if r[0] > self.high_water]
        self.high_water = max(self.high_water, newest)
        return len(fresh)


class Messages(Source):
    def query(self, conn):
        return conn.execute(
            "SELECT ROWID FROM message "
            "WHERE is_from_me = 0 AND ROWID > ? ORDER BY ROWID DESC LIMIT 50",
            (self.high_water or 0,)).fetchall() or conn.execute(
            "SELECT MAX(ROWID) FROM message WHERE is_from_me = 0").fetchall()


class Calls(Source):
    def query(self, conn):
        cutoff = time.time() - APPLE_EPOCH - 3600
        return conn.execute(
            "SELECT Z_PK FROM ZCALLRECORD WHERE ZORIGINATED = 0 AND ZDATE > ? "
            "ORDER BY Z_PK DESC LIMIT 20", (cutoff,)).fetchall()


def main() -> int:
    sources = [
        Messages("messages", CHAT_DB, "message"),
        Calls("calls", CALL_DB, "call"),
    ]
    log("watcher started; sources: " + ", ".join(
        f"{s.name}{'' if s.available() else ' (missing)'}" for s in sources))

    while True:
        for src in sources:
            try:
                count = src.poll()
            except Exception as e:
                log(f"{src.name}: unexpected {type(e).__name__}: {e}")
                continue
            if not count:
                continue
            if time.time() - src.last_fired < QUIET_SECONDS:
                log(f"{src.name}: {count} new, still inside quiet window")
                continue
            src.last_fired = time.time()
            log(f"{src.name}: {count} new -> signal '{src.signal}'")
            try:
                express.signal(src.signal)
            except Exception as e:
                log(f"  signal failed: {e}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
