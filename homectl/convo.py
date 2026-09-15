"""The conversation log: what Chris said, what Jarvis did, what he said back.

This exists to answer one question after the fact: where did that go wrong?
So it records a TURN, not a stream of fragments. The old log appended every
transcript delta as its own line ("off.", "Anything", "else?") with the same
timestamp, which is unreadable and hides exactly the mistakes worth finding.

A turn carries the timings that explain a bad experience (how long until he
started talking), the tools he reached for (the wrong tool is the commonest
failure), and any error. `flags` names the suspicious ones so a review can
lead with them instead of making Chris read everything.
"""
from __future__ import annotations

import json
import re
import threading
import time

from . import config

FILE = config.APP_DIR / "var" / "conversation.jsonl"
MAX_BYTES = 8 * 1024 * 1024        # roughly a month of talking; then it rolls

_LOCK = threading.Lock()

# What counts as worth a second look.
SLOW_REPLY_S = 3.0                 # he started talking this long after Chris
NO_REPLY_S = 0.0                   # said nothing at all

# A sentence that says the screen changed. Chris, 2026-09-04: "you said you
# put something on the screen but it didn't put anything on the screen." The
# turn was "Google how to talk dirty and give me examples"; he answered "I put
# some examples on the screen" and called no tool at all. Nothing can make a
# spoken sentence true after the fact, but the room can notice, flag the
# turn, and tell the model at once so the next sentence is the fix.
CLAIMS_SCREEN = re.compile(
    r"\b(on|onto|up on|to) (the|your) (screen|tv|stage|display)\b"
    r"|\bput (it|that|them|some|a few|the \w+|\w+) up\b"
    r"|\bpulled (it|that|them|some|a few|the \w+|\w+) up\b"
    r"|\bpulled up\b|\bloaded (it|that|them|up)\b"
    r"|\b(it's|its|it is|they're|they are) (showing|up|on) (now|there)\b",
    re.I)
# Every tool that can change what the screen shows. A turn that claims the
# screen and called none of these is a claim with nothing under it.
SCREEN_TOOLS = frozenset((
    "display", "show_on_tv", "visual_answer", "browse", "watch", "shape", "present", "fill_screen",
    "annotate", "tv", "go_home", "tv_queue", "point_at", "notice", "express",
    "emote", "weather", "project", "where_was_i", "finances", "health",
    "owes", "today", "recall"))


# The panel's own answer to an act, kept on the tool row: the element it hit
# and the page it landed on (server._landed), so `tools/audit.py` can put the
# claim and the landing side by side.
PANEL_KEYS = ("ref", "clicked", "chose", "label", "landed", "landed_title",
              "landed_note", "why", "matched")


def claimed_screen(said: str, tools: list[dict]) -> bool:
    """True when the words say the screen changed and no tool could have
    changed it."""
    if not said or not CLAIMS_SCREEN.search(said):
        return False
    return not any((t.get("name") or "") in SCREEN_TOOLS for t in tools)


def _archive() -> None:
    """Roll the full log into var/archive/, stamped, instead of overwriting
    one .jsonl.1: that kept exactly two months of history and silently ate
    the third, and learning (LEARNING.md) wants the long tail. Append-only
    history, rotation included."""
    stamp = time.strftime("%Y-%m-%d-%H%M%S", time.localtime())
    dest = FILE.parent / "archive" / f"conversation-{stamp}.jsonl"
    n = 1
    while dest.exists():               # an e2e day can roll twice a second
        dest = FILE.parent / "archive" / f"conversation-{stamp}.{n}.jsonl"
        n += 1
    dest.parent.mkdir(parents=True, exist_ok=True)
    FILE.replace(dest)


def _append(row: dict) -> None:
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        with _LOCK:
            if FILE.exists() and FILE.stat().st_size > MAX_BYTES:
                _archive()
            with FILE.open("a") as f:
                f.write(json.dumps(row) + "\n")
    except Exception:
        pass                        # logging must never break a conversation


class Turn:
    """One exchange, assembled as it happens and written when it ends."""

    def __init__(self, session: str) -> None:
        self.session = session
        self.started = time.time()
        self.heard: list[str] = []
        self.said: list[str] = []
        self.tools: list[dict] = []
        self.errors: list[str] = []
        self.first_word: float | None = None
        self.heard_at: float | None = None
        self.barged = False

    def hear(self, text: str) -> None:
        if self.heard_at is None:
            self.heard_at = time.time()
        self.heard.append(text)

    def say(self, text: str, *, timed: bool = True) -> None:
        # Live calls this as the first transcript delta arrives, so it is a
        # genuine first-word measurement. The local ask wrapper only regains
        # control after synchronous playback has ended; it passes timed=False
        # rather than recording the end of speech as the beginning of it.
        if timed and self.first_word is None:
            self.first_word = time.time()
        self.said.append(text)

    def tool(self, name: str, args: dict, result, seconds: float) -> None:
        ok = not (isinstance(result, dict) and result.get("error"))
        row = {"name": name, "args": args, "ok": ok,
               "ms": round(seconds * 1000)}
        if not ok:
            row["error"] = str(result.get("error"))[:200]
            self.errors.append(f"{name}: {row['error']}")
        if isinstance(result, dict) and result.get("observed"):
            # The read-back beside the claim (LEARNING.md evidence grades):
            # `ok` says the adapter did not throw, `observed` says what the
            # room did. Any tool that verifies itself lands here.
            row["observed"] = result["observed"]
        if isinstance(result, dict) and any(
                k in result for k in ("ref", "clicked", "chose", "landed")):
            # What the panel did, beside what was asked of it. On 2026-09-04
            # the log held fifteen click rows with only their arguments, so a
            # morning review could not tell "clicked Continue" from "clicked
            # Continue with Apple by mistake". The click seam already hands
            # back the element and where the page went; keep them.
            for key in PANEL_KEYS:
                if result.get(key) not in (None, ""):
                    row[key] = str(result[key])[:200]
        self.tools.append(row)

    def error(self, text: str) -> None:
        self.errors.append(str(text)[:300])

    def empty(self) -> bool:
        return not (self.heard or self.said or self.tools or self.errors)

    def flags(self) -> list[str]:
        out = []
        heard = " ".join(self.heard).strip()
        # What the room actually said, not what the model generated. The
        # speech layer drops "anything else?" and its costumes on the way out
        # (style.no_offer), so recording the raw text here put sentences in
        # Chris's own log that nobody in the house ever heard. The log is what
        # a person and a harness both read to judge him; it has to be true.
        from . import style
        said = style.no_plumbing(style.no_offer(" ".join(self.said).strip()))
        if self.errors:
            out.append("error")
        if heard and not said and not self.tools:
            out.append("no-reply")
        if self.barged:
            out.append("interrupted")
        if self.heard_at and self.first_word:
            if self.first_word - self.heard_at > SLOW_REPLY_S:
                out.append("slow")
        if any(not t["ok"] for t in self.tools):
            out.append("tool-failed")
        if any((t.get("observed") or {}).get("matched") is False
               for t in self.tools):
            out.append("mismatch")     # the adapter said done; the room said no
        if claimed_screen(said, self.tools):
            out.append("claimed-screen")   # said the screen changed; nothing ran
        return out

    def write(self) -> None:
        if self.empty():
            return
        heard = " ".join(self.heard).strip()
        # What the room actually said, not what the model generated. The
        # speech layer drops "anything else?" and its costumes on the way out
        # (style.no_offer), so recording the raw text here put sentences in
        # Chris's own log that nobody in the house ever heard. The log is what
        # a person and a harness both read to judge him; it has to be true.
        from . import style
        said = style.no_plumbing(style.no_offer(" ".join(self.said).strip()))
        row = {"t": self.started, "session": self.session, "kind": "turn",
               "heard": heard, "said": said, "tools": self.tools,
               "errors": self.errors, "flags": self.flags()}
        if self.heard_at and self.first_word:
            row["reply_ms"] = round((self.first_word - self.heard_at) * 1000)
        row["turn_ms"] = round((time.time() - self.started) * 1000)
        _append(row)


def session_event(session: str, kind: str, **fields) -> None:
    _append({"t": time.time(), "session": session, "kind": kind, **fields})


def read(limit: int = 40, since_hours: float | None = None) -> list[dict]:
    """Recent turns, newest last."""
    try:
        lines = FILE.read_text().splitlines()
    except Exception:
        return []
    cutoff = time.time() - since_hours * 3600 if since_hours else 0
    rows = []
    for raw in lines[-2000:]:
        try:
            row = json.loads(raw)
        except Exception:
            continue
        if row.get("t", 0) < cutoff:
            continue
        rows.append(row)
    return rows[-limit:]


def problems(limit: int = 20, since_hours: float = 24) -> list[dict]:
    """Only the turns worth reviewing."""
    return [r for r in read(400, since_hours)
            if r.get("kind") == "turn" and r.get("flags")][-limit:]


def render(rows: list[dict]) -> str:
    """Human-readable, for the CLI and for Jarvis to read back."""
    out = []
    for r in rows:
        stamp = time.strftime("%H:%M:%S", time.localtime(r.get("t", 0)))
        if r.get("kind") != "turn":
            out.append(f"{stamp}  -- {r.get('kind')} "
                       f"{r.get('reason') or r.get('model') or ''}".rstrip())
            continue
        flags = r.get("flags") or []
        mark = (" [" + ", ".join(flags) + "]") if flags else ""
        out.append(f"{stamp}  chris: {r.get('heard') or '(nothing heard)'}{mark}")
        for t in r.get("tools") or []:
            state = "ok" if t.get("ok") else "FAILED"
            args = json.dumps(t.get("args") or {})[:80]
            out.append(f"           -> {t['name']}{args} {state} {t.get('ms')}ms")
        reply = r.get("reply_ms")
        timing = f"  ({reply}ms to first word)" if reply else ""
        out.append(f"           jarvis: {r.get('said') or '(said nothing)'}{timing}")
        for e in r.get("errors") or []:
            out.append(f"           !! {e}")
    return "\n".join(out)
