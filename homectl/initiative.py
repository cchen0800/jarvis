"""The gate every unprompted act passes through.

Burse decides what is worth saying. This decides how loudly he may say it, and
it is not a suggestion. The rung he asks for is clamped to the ceiling before
anything happens, and the clamp is reported back to him so he cannot quietly
route around it by picking a different channel.

That reversal is earned. The panel size rule spent four attempts living in a
docstring: Burse quoted it back correctly, identified his own violation, and
then violated it again. A rule the model can read is a suggestion. A rule the
system enforces is a rule.

The ladder, cheapest first:

    0  memory   write it down, change nothing in the room
    1  screen   it joins the ambient deck, he sees it if he glances
    2  signal   a light pulse or a glyph, he looks up
    3  message  his phone buzzes
    4  speak    out loud in the room, right now

The rung follows the consequence of being ignored, not how interesting the
finding is. That judgement is Burse's. Everything below is the enforcement.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time

from . import config, style

CEILING_FILE = config.APP_DIR / "var" / "rung-ceiling"
LOG_FILE = config.APP_DIR / "var" / "initiative.jsonl"

# Absent file means 1: the screen and nothing louder. A fresh install must not
# be able to phone him, because nobody has tuned the thresholds yet.
DEFAULT_CEILING = 1
MAX_RUNG = 4
LOG_KEEP = 500          # rotate rather than grow without bound
NOTICING_H = 12.0       # how far back the ambient screen looks

# How long the same thing stays said, per rung. Louder means longer, because a
# repeated phone buzz is the failure people actually uninstall an assistant
# over, while a repeated card on a screen is close to free.
SUPPRESS_H = {0: 6.0, 1: 6.0, 2: 12.0, 3: 24.0, 4: 24.0}

RUNGS = {0: "memory", 1: "screen", 2: "signal", 3: "message", 4: "speak"}
DID = {
    0: "wrote it down, nothing changed in the room",
    1: "put it on the ambient screen",
    2: "pulsed the room",
    3: "handed it back for his phone",
    4: "said it out loud",
}

class _Dry(Exception):
    """A dry run reaches the log and no further."""


_lock = threading.Lock()


def _key(text: str) -> str:
    """What counts as the same thing said twice.

    Deliberately strict equality on normalised text rather than anything
    cleverer. A changed number makes a new key, which is exactly right: "down
    12%" and "down 25%" are different news and both deserve to land, while
    "Kalshi moved" and "kalshi moved." are the same sentence typed twice.
    """
    return " ".join(str(text or "").lower().split()).strip(".,!?;:")


# -------------------------------------------------------------------- ceiling

def ceiling() -> int:
    """The highest rung allowed right now.

    Read at the moment of use, never cached. Chris changes this from the phone
    while Burse is mid-thought, and a cached ceiling is a ceiling that does not
    apply until a restart.
    """
    try:
        raw = CEILING_FILE.read_text().strip()
    except OSError:
        return DEFAULT_CEILING
    try:
        return max(0, min(MAX_RUNG, int(raw)))
    except ValueError:
        # A corrupt file must read as quiet, not as permission.
        return DEFAULT_CEILING


def set_ceiling(rung: int, by: str = "") -> dict:
    """Raise or lower the ceiling. Chris's call and only his."""
    rung = max(0, min(MAX_RUNG, int(rung)))
    CEILING_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(CEILING_FILE.parent))
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(str(rung))
        os.replace(tmp, CEILING_FILE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return {"ok": True, "ceiling": rung, "means": RUNGS[rung], "by": by}


# ------------------------------------------------------------------------ log

def log(row: dict) -> None:
    """Append one line. A thing he did not log is a thing Chris cannot correct.

    Logging is not Burse's responsibility. notice() does it on every path,
    including the paths where nothing visible happened, because a suppressed
    notice is exactly the one worth reading back.
    """
    row = dict(row, at=time.time())
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        try:
            with LOG_FILE.open("a") as fh:
                fh.write(json.dumps(row) + "\n")
        except OSError:
            return
        _rotate()


def _rotate() -> None:
    try:
        lines = LOG_FILE.read_text().splitlines()
    except OSError:
        return
    if len(lines) <= LOG_KEEP * 2:
        return
    keep = "\n".join(lines[-LOG_KEEP:]) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(LOG_FILE.parent))
    with os.fdopen(fd, "w") as fh:
        fh.write(keep)
    os.replace(tmp, LOG_FILE)


def recent(limit: int = 40, hours: float = 72.0) -> list[dict]:
    """What Burse has done on his own lately, newest first."""
    try:
        lines = LOG_FILE.read_text().splitlines()
    except OSError:
        return []
    cut = time.time() - hours * 3600.0
    out = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if float(row.get("at", 0)) < cut:
            break
        out.append(row)
        if len(out) >= limit:
            break
    return out


def noticing(hours: float = NOTICING_H) -> list[dict]:
    """The rung-1 notices the ambient screen should be showing.

    This is what makes the home screen his resting face: it holds whatever he
    is currently noticing rather than a fixed dashboard nobody chose.
    """
    seen, out = set(), []
    for row in recent(limit=60, hours=hours):
        if row.get("rung") != 1 or not row.get("text"):
            continue
        if row.get("dry") or row.get("suppressed"):
            continue
        key = row["text"].strip().lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


# --------------------------------------------------------------------- notice

def _said_before(key: str, rung: int) -> str | None:
    """How long ago this exact thing went out at this volume or louder."""
    window = SUPPRESS_H.get(rung, 24.0) * 3600.0
    now = time.time()
    for row in recent(limit=120, hours=window / 3600.0):
        if row.get("dry") or row.get("suppressed"):
            continue
        if row.get("rung", -1) < rung or _key(row.get("text", "")) != key:
            continue
        mins = (now - float(row.get("at", now))) / 60.0
        return f"{int(mins)}m ago" if mins < 90 else f"{int(mins / 60)}h ago"
    return None


def notice(text: str, rung: int, reason: str = "", watching: str = "",
           urgent: bool = False, dry: bool = False) -> dict:
    """Do one unprompted thing, at the loudest rung the room currently allows.

    Returns what actually happened, not what was asked for. When the rung is
    clamped the caller is told plainly, because the failure mode here is Burse
    being told "no" on the speak channel and then saying it in his reply
    anyway, which is the same interruption by a different door.
    """
    from . import ambient, express, standby

    # The house style is applied here rather than asked for in a prompt. This
    # is also the text handed back for his phone, so the one channel that
    # cannot be filtered downstream gets clean text going in.
    text = style.plain(text)
    asked = max(0, min(MAX_RUNG, int(rung)))
    cap = ceiling()
    rung = min(asked, cap)
    notes = []

    if rung < asked:
        notes.append(f"clamped from {asked} to {rung}, the ceiling is {cap}")

    # Already said it? Nothing in the ladder stops the same notice firing every
    # four hours forever, and initiative_log() being readable is not the same
    # as it being read. Escalation still gets through: this only suppresses a
    # repeat at the same volume or quieter.
    said = _said_before(_key(text), rung) if text and not dry else None
    if said is not None:
        rung = 0
        notes.append(f"already told him {said}")

    # Off is off. It outranks the ceiling and it outranks urgent. Since
    # 2026-10-25 "Helpful reminders" is its own switch: on, a notice may still
    # reach the screen (For you), and nothing louder while the room is off.
    if standby.is_off():
        from . import settings
        if settings.get("proactive") and rung >= 1:
            rung = 1
            notes.append("the room is off: the screen only")
        else:
            rung = 0
            notes.append("the room is off")
    elif rung >= 2 and ambient.is_quiet() and not urgent:
        # A muted room does not flash either: the pulse follows the same
        # permission as the words. Learned the hard way from 76 suppressed
        # events that still turned every bedroom light on overnight.
        rung = min(rung, 1)
        notes.append("quiet hours, held to the screen")

    did, hand_back, message = DID[rung], None, None
    if dry:
        did = "nothing, this was a dry run"
    try:
        if dry:
            raise _Dry
        if rung == 2:
            express.signal("alert" if urgent else "message")
        elif rung == 3:
            # Configured rooms deliver through the durable outbox. Older
            # installations can still hand the message back to Burse.
            if config.ENV.get("MESSAGING_TRANSPORT"):
                import hashlib
                from . import messaging
                key = hashlib.sha256(_key(text).encode()).hexdigest()[:24]
                message = messaging.send("chris", text,
                    f"notice:{time.strftime('%Y-%m-%d')}:{key}",
                    kind="proactive", urgent=urgent)
                did = "phone message " + message["state"]
                if message["state"] in ("failed", "uncertain"):
                    notes.append(message.get("error") or "delivery not confirmed")
            else:
                hand_back = text
        elif rung == 4:
            ambient.announce(text, signal="alert", urgent=urgent)
    except _Dry:
        pass
    except Exception as exc:                                  # never lose the log
        did = f"failed: {exc}"
        notes.append("the channel errored")

    log({"rung": rung, "asked": asked, "ceiling": cap, "text": text[:400],
         "reason": reason[:200], "watching": watching[:120],
         "urgent": bool(urgent), "did": did, "dry": bool(dry),
         "suppressed": said is not None})

    return {"ok": message is None or message["state"] in ("sent", "delivered", "queued"),
            "delivery": message["state"] if message is not None else None,
            "rung": rung, "asked_for": asked, "ceiling": cap,
            "clamped": rung < asked, "did": did, "dry": bool(dry),
            "already_said": said, "say_on_channel": hand_back,
            "why": "; ".join(notes) if notes else "",
            "reminder": ("Do not deliver this by another channel. The rung is "
                         "the whole decision." if rung < asked else "")}
