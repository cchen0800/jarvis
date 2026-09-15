"""The pilot's voice while it works, and its one line when it is done.

A job is a long silence by nature, and silence is the failure this house
cares about most. So: if nothing has been said for a while and the pilot
has moved on to a new step, the room says the step out loud, in a few
words. Not every step; a person watching a screen does not want a running
commentary, they want to know the machine has not died.

The final line is spoken here only when nobody else will: a job started by
the voice session is reported by the voice session, which knows how to say
it in character. A job started from Telegram or a test has this.
"""
from __future__ import annotations

import threading
import time

QUIET_S = 8.0


def _wants_voice() -> bool:
    try:
        from .. import settings
        return bool(settings.get("pilot_voice"))
    except Exception:
        return True


def watch(job: dict, speak_end: bool) -> None:
    """Run beside the job until it ends."""
    t = threading.Thread(target=_watch, args=(job, speak_end), daemon=True,
                         name=f"pilot-voice-{job['id']}")
    t.start()


def _watch(job: dict, speak_end: bool) -> None:
    from . import act
    last_spoke = time.time()
    last_line = job.get("line", "")
    while job["status"] == "running":
        time.sleep(0.5)
        line = job.get("line") or ""
        now = time.time()
        if (line and line != last_line and now - last_spoke >= QUIET_S
                and _wants_voice()):
            act.say(line)
            last_spoke = now
            last_line = line
    # The ending is also the invitation to ask for the next job. Wait until
    # the worker has released the browser before announcing it.
    done = job.get("_done")
    if done is not None:
        done.wait()
    if speak_end and _wants_voice():
        said = job.get("say") or job.get("summary") or ""
        if job["status"] == "stuck" and job.get("needs"):
            said = job["needs"]
        if said:
            act.say(said[:240])
