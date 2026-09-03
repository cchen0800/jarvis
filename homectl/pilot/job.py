"""One job at a time: start it, watch it, stop it.

A job is a goal in Chris's words and a thread working the page toward it.
Everything the thread learns lands on the job as it happens (the step log,
the one-line status, the end), so `status()` is what the voice, the
watchdog and a test all read, and none of them has to wait on the loop.

Stopping is a flag the loop reads between steps. The act in flight
finishes, nothing new starts, and the page stays where it is. A running
scroll is stopped at once, because that one does not wait for a step.
"""
from __future__ import annotations

import threading
import time
import uuid

from .. import config

MAX_STEPS = 40
MAX_SECONDS = 240.0

_LOCK = threading.Lock()
_CUR: dict | None = None

_LOG = config.APP_DIR / "var" / "pilot.log"


def _log(line: str) -> None:
    try:
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        with _LOG.open("a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
    except Exception:
        pass


def _new(goal: str, skill: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "goal": goal, "skill": skill,
            "status": "running", "started": time.time(), "ended": None,
            "steps": [], "line": "starting", "summary": "", "say": "",
            "needs": "", "stop_asked": "", "model": "", "waiting": None,
            "max_steps": MAX_STEPS, "max_seconds": MAX_SECONDS}


def start(goal: str, skill: str = "", runner=None, voice: bool = True) -> dict:
    """Begin a job. Returns at once with the job's id and a line to say.

    A job already running is stopped first: Chris said something new, and
    the new thing is what he wants. `runner` is the loop to run it with;
    the default is the model loop, and a test can hand in its own. `voice`
    is whether this job speaks its own ending: the live session says no,
    because it reports the result itself, in character.
    """
    global _CUR
    goal = " ".join((goal or "").split())[:400]
    if not goal:
        return {"ok": False, "why": "say what to do"}
    with _LOCK:
        old = _CUR
        if old and old["status"] == "running":
            old["stop_asked"] = "a new job replaced it"
            old["status"] = "stopped"
            old["ended"] = time.time()
        job = _new(goal, skill)
        _CUR = job
    _log(f"[{job['id']}] start: {goal!r}" + (f" ({skill})" if skill else ""))
    if runner is None:
        from . import loop
        runner = loop.run
    t = threading.Thread(target=_guard, args=(job, runner), daemon=True,
                         name=f"pilot-{job['id']}")
    t.start()
    try:
        from . import narrate
        narrate.watch(job, speak_end=voice)
    except Exception as e:
        _log(f"[{job['id']}] no voice: {e}")
    return {"ok": True, "id": job["id"], "started": True,
            "say": "On it."}


def _guard(job: dict, runner) -> None:
    try:
        runner(job)
    except Exception as e:
        _log(f"[{job['id']}] crashed: {type(e).__name__}: {e}")
        end(job, "failed", summary=f"it broke: {type(e).__name__}: {e}")
    finally:
        if job["status"] == "running":
            end(job, "failed", summary="the loop ended without saying why")


def current() -> dict | None:
    with _LOCK:
        return _CUR


def note(job: dict, line: str, act: dict | None = None) -> None:
    """The loop saying what it is doing. Six words, for the bar and the
    heartbeat; the act, for the log and the exam."""
    line = " ".join((line or "").split())[:80]
    job["line"] = line or job["line"]
    row = {"t": round(time.time() - job["started"], 1), "line": job["line"]}
    if act:
        row["act"] = {k: (v if not isinstance(v, str) else v[:120])
                      for k, v in act.items()}
    job["steps"].append(row)
    _log(f"[{job['id']}] {row['t']:6.1f}s {job['line']}"
         + (f" :: {act}" if act else ""))
    _bar(job["line"])


def _bar(text: str) -> None:
    """The line on the panel bar, best effort and off the loop's clock."""
    def go():
        try:
            from . import act as hands
            hands.note(text)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


def over_budget(job: dict) -> str:
    """Why this job must end now, or ""."""
    if job.get("stop_asked"):
        return f"stopped: {job['stop_asked']}"
    acts = sum(1 for s in job["steps"] if s.get("act"))
    if acts >= job["max_steps"]:
        return f"{job['max_steps']} steps is the budget"
    if time.time() - job["started"] >= job["max_seconds"]:
        return f"{int(job['max_seconds'])} seconds is the budget"
    return ""


def end(job: dict, status: str, summary: str = "", say: str = "",
        needs: str = "") -> None:
    if job.get("ended"):
        return
    job["status"] = status
    job["summary"] = (summary or "")[:600]
    job["say"] = (say or "")[:240]
    job["needs"] = (needs or "")[:300]
    job["ended"] = time.time()
    _log(f"[{job['id']}] {status}: {job['summary'] or job['say']}")
    _bar("")


def stop(why: str = "Chris said stop") -> dict:
    """Ask the running job to end. The flag is read between steps; the
    running scroll, which has no steps, is stopped here and now."""
    job = current()
    if not job or job["status"] != "running":
        return {"ok": True, "stopped": False, "why": "nothing is running"}
    job["stop_asked"] = why
    try:
        from . import act
        act.scroll_run("stop")
    except Exception:
        pass
    _log(f"[{job['id']}] stop asked: {why}")
    return {"ok": True, "stopped": True, "id": job["id"]}


def status() -> dict:
    job = current()
    if not job:
        return {"ok": True, "running": False, "status": "idle"}
    now = job["ended"] or time.time()
    out = {"ok": True, "running": job["status"] == "running",
           "id": job["id"], "status": job["status"], "goal": job["goal"],
           "skill": job["skill"], "line": job["line"],
           "for_s": round(now - job["started"], 1),
           "steps": len([s for s in job["steps"] if s.get("act")]),
           "summary": job["summary"], "say": job["say"], "needs": job["needs"],
           "model": job["model"],
           "waiting": (job.get("waiting") or {}).get("question", "") if job.get("waiting") else "",
           "recent": job["steps"][-6:]}
    return out
