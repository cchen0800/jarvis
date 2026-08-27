"""Names for phone numbers and email addresses, from the Mac's own Contacts.

Messages stores only the raw handle ("+13105551234"), so an announcement would
say the digits out loud without this. The address book lives in one or more
SQLite files under ~/Library/Application Support/AddressBook. Reading them
needs Full Disk Access, which the watcher already has.

The whole book is small, so it is loaded once and refreshed hourly.
"""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

BOOK_DIR = Path.home() / "Library" / "Application Support" / "AddressBook"
REFRESH_S = 3600.0

_INDEX: dict[str, str] = {}
_LOADED_AT = 0.0


def _books() -> list[Path]:
    found = [BOOK_DIR / "AddressBook-v22.abcddb"]
    found += sorted(BOOK_DIR.glob("Sources/*/AddressBook-v22.abcddb"))
    return [p for p in found if p.exists()]


def _digits(value: str) -> str:
    """The last ten digits, which is what two spellings of a number share."""
    return re.sub(r"\D", "", value or "")[-10:]


def _display(first: str | None, last: str | None, org: str | None) -> str:
    name = " ".join(part for part in (first, last) if part)
    return name.strip() or (org or "").strip()


def _read(book: Path, index: dict[str, str]) -> None:
    conn = sqlite3.connect(f"file:{book}?mode=ro", uri=True, timeout=5)
    try:
        rows = conn.execute(
            "SELECT r.ZFIRSTNAME, r.ZLASTNAME, r.ZORGANIZATION, p.ZFULLNUMBER "
            "FROM ZABCDPHONENUMBER p JOIN ZABCDRECORD r ON p.ZOWNER = r.Z_PK"
        ).fetchall()
        for first, last, org, number in rows:
            key = _digits(number or "")
            name = _display(first, last, org)
            if len(key) == 10 and name:
                index.setdefault(key, name)
        rows = conn.execute(
            "SELECT r.ZFIRSTNAME, r.ZLASTNAME, r.ZORGANIZATION, e.ZADDRESS "
            "FROM ZABCDEMAILADDRESS e JOIN ZABCDRECORD r ON e.ZOWNER = r.Z_PK"
        ).fetchall()
        for first, last, org, address in rows:
            name = _display(first, last, org)
            if address and name:
                index.setdefault(address.strip().lower(), name)
    finally:
        conn.close()


def _index() -> dict[str, str]:
    global _INDEX, _LOADED_AT
    if _INDEX and time.time() - _LOADED_AT < REFRESH_S:
        return _INDEX
    index: dict[str, str] = {}
    for book in _books():
        try:
            _read(book, index)
        except Exception:
            continue          # a locked or unreadable source is not fatal
    if index or not _INDEX:
        _INDEX = index
        _LOADED_AT = time.time()
    return _INDEX


def is_shortcode(handle: str) -> bool:
    """Six digits or fewer means a service, not a person: codes, alerts, spam."""
    digits = re.sub(r"\D", "", handle or "")
    return bool(digits) and "@" not in (handle or "") and len(digits) <= 6


def name_for(handle: str, default: str | None = None) -> str:
    """A speakable name for a Messages handle. Falls back to something short."""
    handle = (handle or "").strip()
    if not handle:
        return default or "someone"
    index = _index()
    if "@" in handle:
        return index.get(handle.lower()) or default or handle.split("@")[0]
    key = _digits(handle)
    if key in index:
        return index[key]
    if default:
        return default
    if is_shortcode(handle):
        return "an automated number"
    return "an unknown number" if len(key) < 10 else f"{key[:3]} {key[3:6]} {key[6:]}"
