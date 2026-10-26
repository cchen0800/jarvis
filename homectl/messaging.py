"""The outbox: one written message to Chris, sent once, whatever the transport.

Telegram uses Chris's established alert chat. The durable outbox prevents
repeating an external effect after a restart or an uncertain response. Dev
mode loads only the fake transport.

The rules are structural:

- Every send is keyed. A key that already reached `sent`, `delivered` or
  `uncertain` is returned, not sent again. A retry is a person's decision
  (`retry`), and only a `failed` record can take one.
- A record left at `sending` by a process that died is `uncertain`, never
  resent. Nothing here retries an external effect because it is unsure
  whether the first one landed.
- `failed` never reads as sent. A timeout is a failure with that reason.
- In dev the only transport that loads is the fake. A real name is refused,
  and no Telegram request is made.

The outbox is var/outbox.jsonl, append-only, one line per state change, the
same convention as jobs.jsonl. Reads replay the file.
"""
from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager

from . import config, devmode, style

FILE = config.APP_DIR / "var" / "outbox.jsonl"

STATES = ("cancelled", "queued", "sending", "sent", "delivered", "failed", "uncertain")
SETTLED = frozenset({"sent", "delivered", "uncertain"})

# Every real transport shares the same outbox and simulator gate.
from .telegram import TelegramTransport
REAL_TRANSPORTS: dict[str, type] = {"telegram": TelegramTransport}

_LOCK = threading.RLock()
_TRANSPORT = None


class TransportError(RuntimeError):
    """The transport did not deliver, and said so."""


class TransportTimeout(TransportError):
    """The transport did not answer in time."""


class Uncertain(TransportError):
    """The transport may have delivered; the reply was lost."""


class RealTransportRefused(RuntimeError):
    """Dev mode, or a name nobody has built."""


class NotRetryable(ValueError):
    """Only a failed record may be retried."""


def now() -> float:
    return time.time()


# -------------------------------------------------------------- transports

class FakeTransport:
    """Deterministic stand-in for a phone channel. `mode` picks the story:
    ok, fail, timeout, or uncertain (delivered, then lost the reply)."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.sent: list[dict] = []
        self.attempts = 0

    def send(self, message: dict) -> str:
        self.attempts += 1
        if self.mode == "fail":
            raise TransportError("refused by the fake transport")
        if self.mode == "timeout":
            raise TransportTimeout("no answer from the fake transport")
        self.sent.append(dict(message))
        if self.mode == "uncertain":
            raise Uncertain("the fake transport lost the reply after sending")
        return f"fake-{len(self.sent)}"


def transport():
    """The one transport this process may use. Dev loads only the fake."""
    global _TRANSPORT
    if _TRANSPORT is not None:
        return _TRANSPORT
    name = (config.ENV.get("MESSAGING_TRANSPORT")
            or os.environ.get("MESSAGING_TRANSPORT", "")).strip().lower()
    if not name:
        if devmode.faking("messages"):
            name = "fake"
        else:
            raise TransportError("no MESSAGING_TRANSPORT is configured")
    if name in ("fake", "sim"):
        _TRANSPORT = FakeTransport()
    elif devmode.faking("messages"):
        raise RealTransportRefused(
            f"dev mode: {name!r} may not load, only the fake transport can")
    elif name in REAL_TRANSPORTS:
        _TRANSPORT = REAL_TRANSPORTS[name]()
    else:
        raise RealTransportRefused(
            f"no transport named {name!r}; picking one is Chris's decision")
    return _TRANSPORT


# ------------------------------------------------------------------ the file

@contextmanager
def _locked():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        with FILE.with_suffix(".lock").open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _rows() -> list[dict]:
    try:
        text = FILE.read_text()
    except OSError:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("key") and row.get("state"):
            rows.append(row)
    return rows


def _append(row: dict) -> None:
    with FILE.open("a") as fh:
        fh.write(json.dumps(row) + "\n")


def _fold(rows: list[dict]) -> dict[str, dict]:
    """Latest line per key, in first-seen order."""
    out: dict[str, dict] = {}
    for row in rows:
        out[row["key"]] = dict(row)
    return out


def _row(record: dict, **changes) -> dict:
    row = {k: record.get(k) for k in ("key", "to", "kind", "body", "job_id",
                                       "state", "attempts", "receipt",
                                       "error", "urgent", "expires_at")}
    row.update(changes)
    row["at"] = now()
    return row


# ------------------------------------------------------------------- sending

def _attempt(record: dict) -> dict:
    """One try at the transport, written down before and after."""
    if not delivery_allowed(record):
        queued = _row(record, state="queued", error="waiting for delivery window")
        _append(queued)
        return queued
    sending = _row(record, state="sending", attempts=record["attempts"] + 1,
                   receipt=None, error=None)
    _append(sending)
    state, receipt, error = "sent", None, None
    try:
        receipt = transport().send(dict(sending))
    except Uncertain as exc:
        state, error = "uncertain", str(exc)
    except TransportTimeout as exc:
        state, error = "failed", f"timeout: {exc}"
    except Exception as exc:                        # a transport must not crash a job
        state, error = "failed", str(exc)
    done = _row(sending, state=state, receipt=receipt, error=error)
    _append(done)
    return done


def lookup(key: str) -> dict | None:
    with _locked():
        return _fold(_rows()).get(key)


def send(to: str, body: str, key: str, kind: str = "text",
         job_id: str = "", urgent: bool = False, expires_at: float | None = None) -> dict:
    """Send once. The same key twice returns the first record."""
    with _locked():
        records = _fold(_rows())
        record = records.get(key)
        if record is not None:
            if record["state"] == "sending":
                # A process died mid-send. We do not know; say so, do not resend.
                record = _row(record, state="uncertain",
                              error="interrupted mid-send; delivery unknown")
                _append(record)
            return record
        fresh = {"key": str(key), "to": str(to), "kind": str(kind),
                 "body": style.plain(body), "job_id": str(job_id or ""),
                 "state": "sending", "attempts": 0, "receipt": None,
                 "error": None, "urgent": bool(urgent), "expires_at": expires_at}
        return _attempt(fresh)


def retry(key: str) -> dict:
    """A person's decision to try a failed send again."""
    with _locked():
        record = _fold(_rows()).get(key)
        if record is None:
            raise NotRetryable(f"no message with key {key!r}")
        if record["state"] != "failed":
            raise NotRetryable(
                f"{key}: state is {record['state']!r}; only failed retries")
        return _attempt(record)


def outbox(limit: int | None = None) -> list[dict]:
    """Every message the outbox still holds, newest first."""
    with _locked():
        rows = sorted(_fold(_rows()).values(), key=lambda r: r["at"],
                      reverse=True)
    return rows[:limit] if limit else rows


def delivery_allowed(record: dict) -> bool:
    """Shared policy for the configured room outbox, including delayed sends."""
    personal = record.get("kind") in ("personal_reminder", "personal_result")
    if not personal and config.ENV.get("MESSAGING_POLICY", "0") != "1":
        return True
    from . import ambient, initiative, standby, settings
    if personal:
        if not settings.get("personal_enabled"):
            return False
    elif (standby.is_off() and not settings.get("proactive")) or initiative.ceiling() < 3:
        return False
    if ambient.is_quiet() and not record.get("urgent"):
        return False
    if record.get("kind") in ("proactive", "personal_reminder"):
        if not settings.get("proactive"):
            return False
        day = time.strftime("%Y-%m-%d", time.localtime(now()))
        sent = sum(1 for r in _fold(_rows()).values()
                   if r.get("kind") in ("proactive", "personal_reminder") and r.get("state") in SETTLED
                   and time.strftime("%Y-%m-%d", time.localtime(r["at"])) == day)
        if sent >= 2:
            return False
    return True


def drain(limit: int = 4, key_prefix: str = "") -> list[dict]:
    """Send deferred messages once. Failed/uncertain sends require an explicit retry."""
    with _locked():
        pending = [r for r in _fold(_rows()).values() if r["state"] == "queued"
                   and r['key'].startswith(key_prefix)]
        out = []
        for r in pending:
            if len(out) >= limit:
                break
            if r.get("expires_at") and r["expires_at"] <= now():
                done = _row(r, state="cancelled", error="delivery window expired")
                _append(done)
            elif delivery_allowed(r):
                out.append(_attempt(r))
        return out


def cancel(key: str):
    with _locked():
        record = _fold(_rows()).get(key)
        if record and record["state"] == "queued":
            _append(_row(record, state="cancelled", error="dismissed by Chris"))
