"""Bounded background work that outlives one answer.

A scout run, a phone call, a text Jarvis is waiting on: each is a job. The
truth about a job lives in one append-only ledger, var/jobs.jsonl, one event
per line. Nothing about a job is kept in a module global, so a daemon that
dies and comes back reads exactly the jobs it had, in the state they were in.
Before this, only timers and the TV queue survived a restart; every other
piece of work vanished with its process, and "I'm still looking" became
silence.

The rules are structural, not prose:

- Every event carries the shared envelope: event_id, job_id, event, at, seq,
  payload. The events are requested, started, progress, waiting_for_chris,
  completed, failed and cancelled.
- Every state change is in TRANSITIONS. An event the table does not allow
  raises InvalidTransition and writes nothing. Terminal states are terminal.
- Every job has a deadline. A queued or running job past it is failed with
  the reason "deadline" the next time anyone reads the ledger, by a real
  event on disk, so a job can never sit silently `running` for a day. A job
  waiting on Chris is not running; it waits until he answers or cancels it.
- Replaying an event with an event_id the job has seen is a no-op, and a
  request with a job_id that exists returns that job. A webhook delivered
  twice makes one job and one result.
- "Stop" is a ledger write and a wake-up, never a plan. `stop()` cancels
  every live job in one call and sets the in-process signal a worker blocks
  on (`watch`). A worker in another process asks `should_stop`, a cheap
  read of the file. No model is anywhere on that path.

Reads replay the file each time. The ledger is small, and the alternative
is a cache that can be fresh-looking and stale, which this room has had
enough of. Writers hold one lock across threads and processes, the way
config.mutate_state does.
"""
from __future__ import annotations

import fcntl
import json
import os
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager

from . import config

FILE = config.APP_DIR / "var" / "jobs.jsonl"

DEFAULT_DEADLINE_S = 600          # ten minutes, unless the caller says otherwise
MAX_DEADLINE_S = 6 * 3600         # nothing runs unwatched for longer than this
ROTATE_AT = 4000                  # lines; the ledger is rewritten past this
KEEP_FINISHED = 200               # finished jobs that survive a rewrite

STATES = ("queued", "running", "waiting_for_chris", "completed", "failed",
          "cancelled")
TERMINAL = frozenset({"completed", "failed", "cancelled"})
EVENTS = ("requested", "started", "progress", "waiting_for_chris",
          "completed", "failed", "cancelled")

# event -> {state the job is in: state it moves to}. "requested" is not
# here: it creates a job and has no prior state.
TRANSITIONS: dict[str, dict[str, str]] = {
    "started": {"queued": "running", "waiting_for_chris": "running"},
    "progress": {"running": "running"},
    "waiting_for_chris": {"running": "waiting_for_chris"},
    "completed": {"running": "completed"},
    "failed": {"queued": "failed", "running": "failed",
               "waiting_for_chris": "failed"},
    "cancelled": {"queued": "cancelled", "running": "cancelled",
                  "waiting_for_chris": "cancelled"},
}

_LOCK = threading.RLock()
# In-process wake-ups for workers blocked on a job. Convenience only: the
# ledger is the truth, and should_stop() reads it.
_WATCHERS: dict[str, threading.Event] = {}


class InvalidTransition(ValueError):
    """The ledger refused an event. Nothing was written."""


def now() -> float:
    return time.time()


def is_terminal(job: dict) -> bool:
    return job.get("state") in TERMINAL


# ------------------------------------------------------------------- the file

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
    """Every event on disk, oldest first. A corrupt line is one lost event,
    not a lost ledger."""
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
        if isinstance(row, dict) and row.get("job_id") and row.get("event"):
            rows.append(row)
    return rows


def _append(row: dict, rows: list[dict]) -> None:
    with FILE.open("a") as fh:
        fh.write(json.dumps(row) + "\n")
    rows.append(row)
    if len(rows) > ROTATE_AT:
        _rotate(rows)


def _rotate(rows: list[dict]) -> None:
    """Rewrite the ledger with every unfinished job and the most recently
    finished KEEP_FINISHED. The oldest finished jobs are gone; that is the
    point of a bound."""
    jobs, _ = _fold_all(rows)
    finished = sorted((j for j in jobs.values() if is_terminal(j)),
                      key=lambda j: j["updated_at"], reverse=True)
    keep = {j["id"] for j in jobs.values() if not is_terminal(j)}
    keep.update(j["id"] for j in finished[:KEEP_FINISHED])
    kept = [r for r in rows if r["job_id"] in keep]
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


# ----------------------------------------------------------------- the replay

def _fold(job: dict | None, row: dict) -> dict | None:
    event, payload, at = row["event"], row.get("payload") or {}, row["at"]
    if event == "requested":
        limits = dict(payload.get("limits") or {})
        return {"id": row["job_id"], "kind": payload.get("kind", ""),
                "goal": payload.get("goal", ""), "state": "queued",
                "created_at": at, "updated_at": at, "limits": limits,
                "deadline": at + float(limits.get("deadline_s",
                                                  DEFAULT_DEADLINE_S)),
                "progress": {}, "result": None, "error": None,
                "requested_by": payload.get("requested_by", ""),
                "seq": row.get("seq", 1)}
    if job is None:
        return None
    if event == "started":
        job["state"] = "running"
    elif event == "progress":
        job["progress"].update(payload.get("progress") or {})
    elif event == "waiting_for_chris":
        job["state"] = "waiting_for_chris"
        job["progress"]["question"] = payload.get("question", "")
    elif event == "completed":
        job["state"] = "completed"
        job["result"] = payload.get("result")
    elif event == "failed":
        job["state"] = "failed"
        job["error"] = payload.get("error") or {"reason": "failed"}
    elif event == "cancelled":
        job["state"] = "cancelled"
        job["error"] = {"reason": "cancelled", "by": payload.get("by", "")}
    else:
        return job
    job["updated_at"] = at
    job["seq"] = row.get("seq", job["seq"])
    return job


def _fold_all(rows: list[dict]) -> tuple[dict[str, dict], dict[str, set]]:
    jobs: dict[str, dict] = {}
    seen: dict[str, set] = {}
    for row in rows:
        jid = row["job_id"]
        job = _fold(jobs.get(jid), row)
        if job is None:
            continue
        jobs[jid] = job
        if row.get("event_id"):
            seen.setdefault(jid, set()).add(row["event_id"])
    return jobs, seen


def _envelope(job_id: str, event: str, payload: dict, seq: int,
              event_id: str | None) -> dict:
    return {"event_id": event_id or uuid.uuid4().hex, "job_id": job_id,
            "event": event, "at": now(), "seq": seq, "payload": payload}


def _settle(job: dict) -> None:
    """A job that is over frees whoever was waiting on it."""
    if is_terminal(job):
        event = _WATCHERS.get(job["id"])
        if event is not None:
            event.set()


def _sweep(rows: list[dict], jobs: dict[str, dict]) -> None:
    """Fail every queued or running job whose deadline has passed. A real
    event, so the file and the answer agree."""
    t = now()
    for job in list(jobs.values()):
        if job["state"] in ("queued", "running") and job["deadline"] < t:
            row = _envelope(job["id"], "failed", {
                "error": {"reason": "deadline", "deadline": job["deadline"],
                          "state_was": job["state"]},
                "by": "deadline"}, job["seq"] + 1, None)
            _append(row, rows)
            _fold(job, row)
            _settle(job)


def _load() -> tuple[list[dict], dict[str, dict], dict[str, set]]:
    rows = _rows()
    jobs, seen = _fold_all(rows)
    _sweep(rows, jobs)
    return rows, jobs, seen


def _copy(job: dict) -> dict:
    return json.loads(json.dumps(job))


# ------------------------------------------------------------------ the doors

def request(kind: str, goal: str, requested_by: str = "",
            limits: dict | None = None, job_id: str | None = None) -> dict:
    """Ask for a job. The same job_id asked twice is the same job."""
    limits = dict(limits or {})
    try:
        deadline_s = float(limits.get("deadline_s") or 0)
    except (TypeError, ValueError):
        deadline_s = 0
    if deadline_s <= 0:
        deadline_s = DEFAULT_DEADLINE_S
    limits["deadline_s"] = min(deadline_s, MAX_DEADLINE_S)
    with _locked():
        rows, jobs, _ = _load()
        if job_id and job_id in jobs:
            return _copy(jobs[job_id])
        jid = job_id or uuid.uuid4().hex[:12]
        row = _envelope(jid, "requested", {
            "kind": str(kind), "goal": str(goal)[:500],
            "requested_by": str(requested_by), "limits": limits}, 1, None)
        _append(row, rows)
        return _copy(_fold(None, row))


def apply(job_id: str, event: str, payload: dict | None = None,
          event_id: str | None = None) -> dict:
    """Move one job by one event. The one function every door goes through.

    Refuses, and writes nothing, when the table does not allow the move.
    Returns the job unchanged when event_id was already applied to it.
    """
    if event not in TRANSITIONS:
        raise InvalidTransition(f"no such event: {event!r}")
    with _locked():
        rows, jobs, seen = _load()
        job = jobs.get(job_id)
        if job is None:
            raise InvalidTransition(f"no such job: {job_id!r}")
        if event_id and event_id in seen.get(job_id, ()):
            return _copy(job)
        if job["state"] not in TRANSITIONS[event]:
            raise InvalidTransition(
                f"{job_id}: {event!r} is not allowed from {job['state']!r}")
        row = _envelope(job_id, event, dict(payload or {}), job["seq"] + 1,
                        event_id)
        _append(row, rows)
        _fold(job, row)
        _settle(job)
        return _copy(job)


def start(job_id: str, event_id: str | None = None) -> dict:
    return apply(job_id, "started", event_id=event_id)


def progress(job_id: str, event_id: str | None = None, **fields) -> dict:
    """Progress readable without a model: plain fields like note, done,
    total."""
    return apply(job_id, "progress", {"progress": fields}, event_id=event_id)


def wait_for_chris(job_id: str, question: str,
                   event_id: str | None = None) -> dict:
    return apply(job_id, "waiting_for_chris", {"question": str(question)},
                 event_id=event_id)


def complete(job_id: str, result=None, event_id: str | None = None) -> dict:
    return apply(job_id, "completed", {"result": result}, event_id=event_id)


def fail(job_id: str, reason: str, event_id: str | None = None,
         **detail) -> dict:
    return apply(job_id, "failed",
                 {"error": dict(detail, reason=str(reason))},
                 event_id=event_id)


def cancel(job_id: str, by: str = "", event_id: str | None = None) -> dict:
    return apply(job_id, "cancelled", {"by": str(by)}, event_id=event_id)


# ------------------------------------------------------------------- stopping

def stop(by: str = "", job_id: str | None = None) -> dict:
    """"Stop." Cancel every live job, or the one named, and wake its workers.

    One ledger write per job and no model. A job already over is left as it
    is; nothing running is not an error. Returns what was stopped.
    """
    with _locked():
        rows, jobs, _ = _load()
        stopped = []
        for job in jobs.values():
            if is_terminal(job) or (job_id is not None and job["id"] != job_id):
                continue
            row = _envelope(job["id"], "cancelled", {"by": str(by)},
                            job["seq"] + 1, None)
            _append(row, rows)
            _fold(job, row)
            _settle(job)
            stopped.append(job["id"])
    return {"ok": True, "stopped": stopped, "by": str(by)}


def watch(job_id: str) -> threading.Event:
    """The signal a worker blocks on between steps. Set the moment the job
    is over, by stop, cancel, completion, failure or deadline. Already set
    for a job that is over or does not exist."""
    with _LOCK:
        event = _WATCHERS.get(job_id)
        if event is None:
            event = _WATCHERS[job_id] = threading.Event()
    should_stop(job_id)
    return event


def should_stop(job_id: str) -> bool:
    """True when the job is over, from the ledger. The question a worker in
    another process asks between steps; also sets this process's signal."""
    job = get(job_id)
    over = job is None or is_terminal(job)
    if over:
        event = _WATCHERS.get(job_id)
        if event is not None:
            event.set()
    return over


# ------------------------------------------------------------------ the reads

def get(job_id: str) -> dict | None:
    with _locked():
        _, jobs, _ = _load()
        job = jobs.get(job_id)
        return _copy(job) if job else None


def list_jobs() -> list[dict]:
    """Every job the ledger still holds, newest first."""
    with _locked():
        _, jobs, _ = _load()
        return [_copy(j) for j in sorted(jobs.values(),
                                         key=lambda j: j["created_at"],
                                         reverse=True)]


def active() -> list[dict]:
    """What is running, or waiting to: the answer to "what are you doing",
    with no model in the way."""
    return [j for j in list_jobs() if not is_terminal(j)]
