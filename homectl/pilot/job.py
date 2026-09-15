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
_BOOT = uuid.uuid4().hex[:10]
_RECOVERED = False

_LOG = config.APP_DIR / "var" / "pilot.log"


def _log(line: str) -> None:
    try:
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        with _LOG.open("a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {line}\n")
    except Exception:
        pass


def _durable_enabled() -> bool:
    """The dev pilot is disposable; the room pilot is ledger-backed."""
    return str(config.ENV.get("JARVIS_PROFILE") or "").strip().lower() != "dev"


def _recover_stale() -> None:
    """Turn browser jobs from an earlier server process into honest failures."""
    global _RECOVERED
    if _RECOVERED or not _durable_enabled():
        return
    try:
        from .. import jobs as ledger, results
        for old in ledger.active():
            if old.get("kind") != "browser":
                continue
            if old.get("requested_by") == f"pilot:{_BOOT}":
                continue
            results.finish(old["id"], error="the server restarted while the browser job was running",
                           event_id=f"restart:{old['id']}")
        _RECOVERED = True
    except Exception as e:
        _log(f"durable recovery failed: {type(e).__name__}: {e}")


def _durable_start(job: dict) -> None:
    if not _durable_enabled():
        return
    _recover_stale()
    from .. import jobs as ledger
    ledger.request("browser", job["goal"], requested_by=f"pilot:{_BOOT}",
                   limits={"deadline_s": job["max_seconds"] + 45},
                   job_id=job["id"])
    ledger.start(job["id"], event_id=f"start:{job['id']}")
    job["_durable"] = True


def _durable_note(job: dict, line: str, act: dict | None = None) -> None:
    if not job.get("_durable"):
        return
    try:
        from .. import jobs as ledger
        row = ledger.get(job["id"])
        if row and row.get("state") == "running":
            ledger.progress(job["id"], note=line,
                            steps=len([s for s in job["steps"] if s.get("act")]),
                            act=act or {})
    except Exception as e:
        _log(f"[{job['id']}] durable progress failed: {type(e).__name__}: {e}")


def durable_wait(job: dict, question: str) -> None:
    if not job.get("_durable"):
        return
    try:
        from .. import jobs as ledger
        row = ledger.get(job["id"])
        if row and row.get("state") == "running":
            ledger.wait_for_chris(job["id"], question,
                                  event_id=f"wait:{job['id']}:{int(time.time() * 1000)}")
    except Exception as e:
        _log(f"[{job['id']}] durable wait failed: {type(e).__name__}: {e}")


def durable_resume(job: dict) -> None:
    if not job.get("_durable"):
        return
    try:
        from .. import jobs as ledger
        row = ledger.get(job["id"])
        if row and row.get("state") == "waiting_for_chris":
            ledger.start(job["id"], event_id=f"resume:{job['id']}:{int(time.time() * 1000)}")
    except Exception as e:
        _log(f"[{job['id']}] durable resume failed: {type(e).__name__}: {e}")


def _durable_end(job: dict) -> None:
    if not job.get("_durable"):
        return
    try:
        from .. import jobs as ledger, results
        if job["status"] == "done":
            results.finish(job["id"], {"summary": job["summary"],
                                       "say": job["say"],
                                       "steps": len(job["steps"])},
                           event_id=f"finish:{job['id']}")
        elif job["status"] == "stopped":
            ledger.cancel(job["id"], by=job["summary"] or "stopped",
                          event_id=f"cancel:{job['id']}")
        else:
            results.finish(job["id"], error=job["summary"] or job["status"],
                           event_id=f"finish:{job['id']}")
    except Exception as e:
        _log(f"[{job['id']}] durable end failed: {type(e).__name__}: {e}")


def _new(goal: str, skill: str) -> dict:
    return {"id": uuid.uuid4().hex[:8], "goal": goal, "skill": skill,
            "status": "running", "started": time.time(), "ended": None,
            "steps": [], "line": "starting", "summary": "", "say": "",
            "needs": "", "stop_asked": "", "model": "", "waiting": None,
            "max_steps": MAX_STEPS, "max_seconds": MAX_SECONDS,
            "_done": threading.Event(), "_durable": False}


def start(goal: str, skill: str = "", runner=None, voice: bool = True) -> dict:
    """Begin a job. Returns at once with the job's id and a line to say.

    A second job is refused while one is running. Marking the old job stopped
    and immediately starting another let their threads share the same panel,
    click gate and model session until the first one noticed its flag.
    `runner` is the loop to run it with;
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
        if old and not old.get("_done", threading.Event()).is_set():
            return {"ok": False,
                    "why": ("another browser job is already running"
                            if old["status"] == "running" else
                            "the previous browser job is still disconnecting"),
                    "id": old["id"], "running": True}
        job = _new(goal, skill)
        try:
            _durable_start(job)
        except Exception as e:
            _log(f"durable start failed: {type(e).__name__}: {e}")
            return {"ok": False, "why": "the durable job ledger is unavailable"}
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
        job["_done"].set()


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
    _durable_note(job, job["line"], act)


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
    _durable_end(job)
    _bar("")


def stop(why: str = "Chris said stop") -> dict:
    """Ask the running job to end. The flag is read between steps; the
    running scroll, which has no steps, is stopped here and now."""
    job = current()
    if not job or job["status"] != "running":
        if _durable_enabled():
            try:
                from .. import jobs as ledger
                browser = [j for j in ledger.active() if j.get("kind") == "browser"]
                stopped = []
                for row in browser:
                    stopped.extend(ledger.stop(by=why, job_id=row["id"])["stopped"])
                if stopped:
                    return {"ok": True, "stopped": True, "id": stopped[0]}
            except Exception as e:
                _log(f"durable stop failed: {type(e).__name__}: {e}")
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
    _recover_stale()
    job = current()
    if not job:
        if _durable_enabled():
            try:
                from .. import jobs as ledger
                latest = next((j for j in ledger.list_jobs()
                               if j.get("kind") == "browser"), None)
                if latest:
                    state = latest["state"]
                    progress = latest.get("progress") or {}
                    error = (latest.get("error") or {}).get("reason", "")
                    return {"ok": True,
                            "running": state in ("queued", "running",
                                                 "waiting_for_chris"),
                            "id": latest["id"], "status": {
                                "queued": "running", "running": "running",
                                "waiting_for_chris": "running",
                                "completed": "done", "cancelled": "stopped",
                                "failed": "failed"}.get(state, state),
                            "goal": latest.get("goal", ""), "skill": "",
                            "line": progress.get("note", ""), "for_s": 0,
                            "steps": progress.get("steps", 0),
                            "summary": ((latest.get("result") or {}).get("summary", "")
                                        if isinstance(latest.get("result"), dict)
                                        else latest.get("result") or error),
                            "say": ((latest.get("result") or {}).get("say", "")
                                    if isinstance(latest.get("result"), dict) else ""),
                            "needs": "", "model": "", "waiting":
                            progress.get("question", ""), "recent": []}
            except Exception as e:
                _log(f"durable status failed: {type(e).__name__}: {e}")
        return {"ok": True, "running": False, "status": "idle"}
    now = job["ended"] or time.time()
    # A terminal result is available before the worker releases the panel
    # and model session. Pollers must keep waiting through that cleanup or
    # their next request is refused as "still disconnecting".
    disconnecting = job["status"] != "running" and not job["_done"].is_set()
    out = {"ok": True, "running": job["status"] == "running" or disconnecting,
           "disconnecting": disconnecting,
           "id": job["id"], "status": job["status"], "goal": job["goal"],
           "skill": job["skill"], "line": job["line"],
           "for_s": round(now - job["started"], 1),
           "steps": len([s for s in job["steps"] if s.get("act")]),
           "summary": job["summary"], "say": job["say"], "needs": job["needs"],
           "model": job["model"],
           "waiting": (job.get("waiting") or {}).get("question", "") if job.get("waiting") else "",
           "recent": job["steps"][-6:]}
    return out
