"""A job is over: store the result once, tell Chris once.

`finish` is the one door for "this job ended", whatever closed it: a worker
thread, a retried webhook, a process that came back and replayed its last
step. It leans on two idempotent halves: `jobs.apply` ignores an event_id it
has already seen, and `messaging.send` ignores a key it has already settled.
Two finishes with the same event_id are one result and one message.

Written results are complete. The spoken side, if any, is one orienting
sentence and lives with whoever is speaking, not here.
"""
from __future__ import annotations

from . import jobs, messaging

TO = "chris"
KIND = "job_result"


def _render(value, indent: str = "") -> list[str]:
    if isinstance(value, dict):
        lines = []
        for k, v in value.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{indent}{k}:")
                lines.extend(_render(v, indent + "  "))
            else:
                lines.append(f"{indent}{k}: {v}")
        return lines
    if isinstance(value, list):
        return [f"{indent}- {v}" if not isinstance(v, (dict, list))
                else "\n".join(_render(v, indent + "  ")) for v in value]
    if value is None or value == "":
        return []
    return [f"{indent}{value}"]


def body_for(job: dict) -> str:
    """The whole result, in plain words, with the job's id at the end so
    "that result" can be found again."""
    if job["state"] == "completed":
        lines = [f"Done: {job['goal']}"]
        lines.extend(_render(job.get("result")))
    else:
        reason = (job.get("error") or {}).get("reason", "it failed")
        lines = [f"Could not finish: {job['goal']}", f"What went wrong: {reason}"]
    lines.append(f"Job {job['id']}")
    return "\n".join(lines)


def finish(job_id: str, result=None, error: str | None = None,
           event_id: str | None = None) -> dict:
    """End a job and report it. Replaying the same event_id changes nothing.

    Returns {"job", "message", "replayed"}. Raises jobs.InvalidTransition
    when the job is unknown or already ended by a different event.
    """
    event_id = event_id or f"finish:{job_id}"
    before = jobs.get(job_id)
    if before is None:
        raise jobs.InvalidTransition(f"no such job: {job_id!r}")
    if error is not None:
        job = jobs.fail(job_id, error, event_id=event_id)
    else:
        job = jobs.complete(job_id, result, event_id=event_id)
    key = f"job:{job_id}:{event_id}"
    existed = messaging.lookup(key) is not None
    message = messaging.send(TO, body_for(job), key, kind=KIND, job_id=job_id)
    return {"job": job, "message": message,
            "replayed": jobs.is_terminal(before) and existed}
