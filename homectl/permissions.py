"""A yes is for one action: permission decisions in code, never in prose.

Jarvis is about to text other people, place calls and buy things. Each of
those needs Chris's yes first, and the yes has to mean exactly one thing:
this recipient and this body, this number and this plan, this order at this
total. A yes a model could stretch over a slightly different action is not
a permission boundary.

Three words, and only code says them:

- allow    the policy lets this capability through, or Chris approved this
           exact action and the approval is fresh and unused;
- confirm  Chris has to say yes to this exact action, shown to him plainly;
- deny     no yes exists for this. There is no confirm path.

An approval is bound to a fingerprint of the exact action, is single-use,
expires in minutes, and can only be given by Chris. Approvals and their use
live in var/approvals.jsonl, append-only, so a restart between the yes and
the act loses nothing and permits nothing twice.

The browser pilot's ceremony (design/BROWSER.md, Part 4) keeps its own yes
words and buy caps; when it lands it hands the order it read from the page
to `approve` and the click to `use`, so the two agree on what "yes" meant.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager

from . import config

FILE = config.APP_DIR / "var" / "approvals.jsonl"

DEFAULT_TTL_S = 120       # a yes is good for two minutes
MAX_TTL_S = 600           # and never more than ten
ROTATE_AT = 4000          # lines; the record is rewritten past this
KEEP = 1000               # most recent lines kept by a rewrite, plus live approvals

CHRIS = "chris"

# capability -> allow | confirm | deny. Anything not here is denied. A model
# never adds to this table; a person does, in a commit.
POLICY: dict[str, str] = {
    "read": "allow",                # look at a page, a file, the room
    "screen": "allow",              # put something on the stage
    "message_chris": "allow",       # a text to Chris himself
    "message_other": "confirm",     # anyone else: exact recipient and body
    "call": "confirm",              # exact number and plan
    "purchase": "confirm",          # exact item and total
    "browser_click": "confirm",     # exact URL, ref and visible label
    "queue_clear": "confirm",       # the one queue action that cannot be undone
    "secret_field": "deny",         # passwords, cards, codes: never typed
    "public_url": "deny",           # Jarvis never publishes one himself. Chris
                                    # opened jarvis.leveragedxlabs.com by hand
                                    # on 2026-09-05; that is his door, not a
                                    # licence for this one. See README.
    "delete_context": "deny",       # his context directory is not Jarvis's to erase
}

_LOCK = threading.RLock()


class NotChris(PermissionError):
    """Only Chris approves. The refusal is recorded."""


class NotApprovable(PermissionError):
    """A denied capability has no confirm path, so no yes can exist for it."""


def now() -> float:
    return time.time()


# ------------------------------------------------------------- fingerprints

def fingerprint(capability: str, action: dict) -> str:
    """The identity of one exact action. Same keys in any order, same
    values, same fingerprint; one character different, a different one."""
    canon = json.dumps({"capability": str(capability), "action": action},
                       sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode()).hexdigest()[:32]


def describe(capability: str, action: dict) -> str:
    """What to show Chris: the exact action, in plain words."""
    parts = [f"{k}: {v}" for k, v in sorted((action or {}).items())]
    return f"{capability}: " + "; ".join(parts) if parts else str(capability)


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
        if isinstance(row, dict) and row.get("kind"):
            rows.append(row)
    return rows


def _append(row: dict, rows: list[dict]) -> None:
    with FILE.open("a") as fh:
        fh.write(json.dumps(row) + "\n")
    rows.append(row)
    if len(rows) > ROTATE_AT:
        _rotate(rows)


def _rotate(rows: list[dict]) -> None:
    """Keep the tail, and every line of an approval that could still be
    used. A rewrite must never turn a fresh yes into a missing one."""
    approvals = _fold(rows)
    live = {a["id"] for a in approvals.values() if _live(a)}
    tail = rows[-KEEP:]
    keep_ids = live
    kept = [r for r in rows if r.get("id") in keep_ids] + \
           [r for r in tail if r.get("id") not in keep_ids]
    kept.sort(key=lambda r: r["at"])
    fd, tmp = tempfile.mkstemp(dir=str(FILE.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            for r in kept:
                fh.write(json.dumps(r) + "\n")
        os.replace(tmp, FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    rows[:] = kept


def _fold(rows: list[dict]) -> dict[str, dict]:
    """Approvals by id, with their used/revoked marks applied."""
    out: dict[str, dict] = {}
    for row in rows:
        kind, aid = row["kind"], row.get("id")
        if kind == "approved":
            out[aid] = dict(row, used_at=None, revoked_at=None)
        elif kind == "used" and aid in out:
            out[aid]["used_at"] = row["at"]
        elif kind == "revoked" and aid in out:
            out[aid]["revoked_at"] = row["at"]
    return out


def _live(approval: dict, t: float | None = None) -> bool:
    t = now() if t is None else t
    return (approval.get("used_at") is None and approval.get("revoked_at") is None
            and float(approval.get("expires_at") or 0) > t)


def _why_not(approval: dict) -> str:
    if approval.get("revoked_at") is not None:
        return "the yes was revoked"
    if approval.get("used_at") is not None:
        return "the yes was already used"
    return "the yes expired"


# ---------------------------------------------------------------- decisions

def _decision(decision: str, capability: str, fp: str, show: str,
              reason: str, expires_at=None, approval_id=None) -> dict:
    return {"decision": decision, "capability": str(capability),
            "fingerprint": fp, "show": show, "reason": reason,
            "expires_at": expires_at, "approval_id": approval_id, "at": now()}


def _decide(capability: str, action: dict, approvals: dict[str, dict]) -> dict:
    fp = fingerprint(capability, action)
    show = describe(capability, action)
    rule = POLICY.get(str(capability), "deny")
    if rule == "allow":
        return _decision("allow", capability, fp, show, "policy: allowed")
    if rule == "deny":
        return _decision("deny", capability, fp, show,
                         "policy: denied, there is no confirm path")
    matching = [a for a in approvals.values() if a["fingerprint"] == fp]
    for a in sorted(matching, key=lambda a: a["at"], reverse=True):
        if _live(a):
            return _decision("allow", capability, fp, show,
                             f"approved by {a['by']} for this exact action",
                             expires_at=a["expires_at"], approval_id=a["id"])
    reason = ("needs a yes from Chris for this exact action"
              if not matching else
              f"needs a new yes: {_why_not(max(matching, key=lambda a: a['at']))}")
    return _decision("confirm", capability, fp, show, reason)


def decide(capability: str, action: dict) -> dict:
    """What would happen. Reads only; nothing is consumed or recorded."""
    with _locked():
        return _decide(capability, action, _fold(_rows()))


def use(capability: str, action: dict) -> dict:
    """The decision at the moment of acting. An allow that rests on a yes
    consumes that yes; every outcome is written down. The caller acts only
    on "allow"."""
    with _locked():
        rows = _rows()
        d = _decide(capability, action, _fold(rows))
        if d["approval_id"]:
            _append({"kind": "used", "id": d["approval_id"],
                     "fingerprint": d["fingerprint"], "capability": capability,
                     "at": d["at"]}, rows)
        else:
            _append({"kind": "decided", "decision": d["decision"],
                     "fingerprint": d["fingerprint"], "capability": capability,
                     "reason": d["reason"], "at": d["at"]}, rows)
        return d


# ---------------------------------------------------------------- approvals

def approve(fp: str, by: str, ttl_s: float = DEFAULT_TTL_S,
            shown: str = "", capability: str = "") -> dict:
    """Chris said yes to the exact action with this fingerprint. Good for
    ttl_s seconds, once. Anyone else saying yes is refused and recorded."""
    with _locked():
        rows = _rows()
        if str(by).strip().lower() != CHRIS:
            _append({"kind": "refused", "fingerprint": fp, "by": str(by),
                     "capability": capability, "at": now()}, rows)
            raise NotChris(f"only Chris can approve; this came from {by!r}")
        if capability and POLICY.get(capability, "deny") == "deny":
            raise NotApprovable(f"{capability}: denied by policy, no yes applies")
        try:
            ttl = float(ttl_s)
        except (TypeError, ValueError):
            ttl = DEFAULT_TTL_S
        ttl = min(max(ttl, 1.0), MAX_TTL_S)
        t = now()
        row = {"kind": "approved", "id": uuid.uuid4().hex[:12],
               "fingerprint": fp, "capability": capability, "by": CHRIS,
               "shown": str(shown or "")[:400], "at": t, "expires_at": t + ttl}
        _append(row, rows)
        return dict(row)


def revoke(approval_id: str, by: str = "") -> dict:
    """Take a yes back. Chris changes his mind, or "stop" lands."""
    with _locked():
        rows = _rows()
        approvals = _fold(rows)
        a = approvals.get(approval_id)
        if a is None:
            return {"ok": False, "why": "no such approval"}
        row = {"kind": "revoked", "id": approval_id, "fingerprint": a["fingerprint"],
               "by": str(by), "at": now()}
        _append(row, rows)
        return {"ok": True, "id": approval_id}


def pending(capability: str | None = None) -> list[dict]:
    """Live approvals, newest first: what Chris has said yes to that has not
    been acted on yet."""
    with _locked():
        live = [a for a in _fold(_rows()).values() if _live(a)]
    if capability:
        live = [a for a in live if a.get("capability") == capability]
    return sorted(live, key=lambda a: a["at"], reverse=True)
