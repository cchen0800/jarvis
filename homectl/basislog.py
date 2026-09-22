"""One straight line from a sentence Chris said to a row in Basis.

homectl/health.py already has hands on Basis, but they run the coach's own
safety checks first and speak in an action vocabulary (`log_sleep`,
`log_drinks`, ...) that has no weight and no meal. This module is the plainer
door Chris asked for: one function per *kind* of thing he says out loud
("bench 3x8 at 135", "weight 178", "two drinks"), each one a direct POST to
Basis's own endpoint, mirroring the form fields `app/main.py` over there
actually reads. No parsing happens here — the calling model has already
turned the sentence into `kind` plus that kind's fields by the time `run`
sees it, and no validation happens here either, on purpose: Basis owns its
own rules (a meal saves with nothing in it, a bad number gets refused by
Basis, not guessed at up here), so this stays a courier, not a second coach.

A POST here never raises. Basis being unreachable is a fact about the room,
not a crash: it comes back as `{"error": "basis is down..."}`, the same shape
as every other refusal, so the model can say what happened instead of going
silent or taking the whole tool call down with it.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from . import config

TIMEOUT_S = 5


def _base() -> str:
    # 8791 is where the live app actually answers (`com.chris.basisweb`,
    # confirmed in the basis repo's own CLAUDE.md); 8790 is only the
    # `uvicorn --reload` port for running it by hand on a laptop.
    return config.ENV.get("BASIS_URL", "http://127.0.0.1:8791").rstrip("/")


def _post(path: str, form: dict) -> dict:
    data = urllib.parse.urlencode(
        {k: v for k, v in form.items() if v is not None and v != ""}
    ).encode()
    req = urllib.request.Request(
        _base() + path, data=data, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error") or body
        except Exception:
            detail = body
        return {"error": f"basis refused ({e.code}): {detail[:200]}"}
    except Exception as e:
        # Anything else — connection refused, DNS, timeout — is the app not
        # being there, not a bug in the request.
        return {"error": f"basis is down: {type(e).__name__}: {e}"}
    try:
        return json.loads(body) if body else {}
    except Exception:
        return {"raw": body[:200]}


# --------------------------------------------------------- one per kind

def log_weight(weight_lb: float | None = None) -> dict:
    return _post("/api/weight", {"weight_lb": weight_lb})


def log_set(exercise: str = "", weight_lb: float | None = None,
            reps: int | None = None, rir: int | None = None,
            letter: str | None = None) -> dict:
    return _post("/api/sets", {"exercise": exercise, "weight_lb": weight_lb,
                               "reps": reps, "rir": rir,
                               "letter": (letter or "").upper() or None})


def log_meal(note: str = "", meal_type: str = "") -> dict:
    return _post("/api/meals", {"note": note, "meal_type": meal_type})


def log_sleep(hours: float | None = None, day: str | None = None) -> dict:
    return _post("/api/sleep", {"hours": hours, "day": day})


def log_drink(count: int | None = 1) -> dict:
    return _post("/api/drinks", {"count": count})


def log_knee(during: int | None = None, next_am: int | None = None,
             note: str = "") -> dict:
    return _post("/api/knee", {"during": during, "next_am": next_am,
                               "note": note})


KINDS = {
    "weight": lambda a: log_weight(a.get("weight_lb")),
    "set": lambda a: log_set(a.get("exercise") or "",
                             weight_lb=a.get("weight_lb"), reps=a.get("reps"),
                             rir=a.get("rir"), letter=a.get("letter")),
    "meal": lambda a: log_meal(a.get("note") or "", a.get("meal_type") or ""),
    "sleep": lambda a: log_sleep(a.get("hours"), a.get("day")),
    "drink": lambda a: log_drink(a.get("count") if a.get("count") is not None
                                 else 1),
    "knee": lambda a: log_knee(a.get("during"), a.get("next_am"),
                               a.get("note") or ""),
}


def run(a: dict) -> dict:
    """The health_log tool, whichever door it came through.

    `kind` is the only thing that picks the endpoint; two doors calling the
    same dispatcher is what keeps them from drifting the way the lights and
    the music tools did before.
    """
    kind = str(a.get("kind") or "")
    fn = KINDS.get(kind)
    if fn is None:
        return {"error": f"no such kind {kind!r}", "kinds": sorted(KINDS)}
    return fn(a)
