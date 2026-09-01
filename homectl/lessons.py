"""What the room taught him: tool lessons, and a phrasebook for Chris.

The model wakes up identical every session, so anything learned has to live
outside it (LEARNING.md). The journal keeps facts about the world. This
module keeps the two prompt-space stores:

- ``lessons/<tool>.md``: rules of thumb for using one tool, learned from its
  failures. "Play one song inside its album context, or the queue dies."
- ``lessons/chris.md``: the phrasebook, what Chris's words mean. "The lamp is
  the bedroom bulb." It rides the system prompt rather than a tool
  description, because it changes how a sentence is read before any tool is
  chosen.

Capture already happened: convo.jsonl carries every tool call with an ``ok``
flag, and every re-ask is two turns sitting next to each other. The 03:30
distill reads that evidence and proposes lines. This module is the mechanical
half that makes self-written prompt text safe to run unattended: filename
sanitising, per-line caps, dates, twin detection, expiry, eviction. The model
proposes, this file enforces. The live model in the bedroom never writes
here.

Files sit under the same root as the journal, so dev runs write the sandbox,
Syncthing carries them between machines, and a deploy cannot erase them: they
never lived in the repo.
"""
from __future__ import annotations

import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

# The reserved name: not a tool, the file about Chris himself.
PHRASEBOOK = "chris"

MAX_LINES = 4          # per tool: enough to steer, too few to ramble
PHRASEBOOK_LINES = 12  # how Chris talks is worth more room
MAX_CHARS = 120        # one line, one rule
EXPIRE_DAYS = 30       # a tool lesson nobody re-observes was noise
PHRASEBOOK_DAYS = 120  # a preference that works stops generating evidence
REASK_S = 90.0         # a repeat inside this window means "you got it wrong"

_LINE = re.compile(r"^- \[(\d{4}-\d{2}-\d{2})\] (.+)$")


def _dir() -> Path:
    from . import journal
    return journal._root() / "lessons"


def _safe(name: str) -> str:
    """A lesson name becomes a filename, and the distiller picked it. Strip
    it to the shape a tool name actually has, so a mangled or hostile name
    cannot leave the lessons folder."""
    return re.sub(r"[^a-z0-9_]", "", str(name).lower())[:40]


def _caps(name: str) -> tuple[int, int]:
    if name == PHRASEBOOK:
        return PHRASEBOOK_LINES, PHRASEBOOK_DAYS
    return MAX_LINES, EXPIRE_DAYS


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", str(text).casefold()).strip()


def _alike(a: str, b: str, ratio: float, overlap: float) -> bool:
    if a == b:
        return True
    if SequenceMatcher(None, a, b).ratio() >= ratio:
        return True
    ta, tb = set(a.split()), set(b.split())
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= overlap


def _twin(a: str, b: str) -> bool:
    """The same rule reworded should refresh the old line, not join it.
    Tight on purpose: distinct rules often share a sentence frame ("play X
    inside Y"), and a loose match here silently evaporates one of them."""
    return _alike(a, b, ratio=0.85, overlap=0.65)


def _reask(a: str, b: str) -> bool:
    """Chris repeating himself, loosely: he rewords freely when the first
    try failed him. False positives are fine, the distiller judges."""
    return _alike(a, b, ratio=0.6, overlap=0.5)


def _corrective(key: str) -> bool:
    """Chris saying the last answer was wrong, in normalised text: the
    strongest signal there is, and the only one that teaches the phrasebook
    on its own. Loose on purpose; the distiller judges."""
    if key in ("no", "nah", "undo", "wrong"):
        return True
    if key.startswith(("no ", "nah ", "wrong ", "undo ")):
        return True
    return any(m in key for m in ("not that", "not the", "i said", "i meant",
                                  "the other", "turn it back", "put it back"))


def _epoch(day: str) -> float:
    try:
        return time.mktime(time.strptime(day, "%Y-%m-%d"))
    except (ValueError, OverflowError):
        return 0.0                     # an unreadable date reads as ancient


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def _rows(name: str) -> list[dict]:
    try:
        text = (_dir() / f"{name}.md").read_text()
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        m = _LINE.match(line.strip())
        if m:
            out.append({"day": m.group(1), "text": m.group(2)})
    return out


def _fresh(rows: list[dict], name: str, today: str) -> list[dict]:
    _, days = _caps(name)
    cutoff = _epoch(today) - days * 86400.0
    return [r for r in rows if _epoch(r["day"]) >= cutoff]


def _write(name: str, rows: list[dict]) -> None:
    path = _dir() / f"{name}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f"# {name} — learned in this room\n\n"
    body += "".join(f"- [{r['day']}] {r['text']}\n" for r in rows)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(body)
    tmp.replace(path)


def observe(name: str, line: str, day: str | None = None) -> dict:
    """One lesson in, mechanically bounded. A twin refreshes its date rather
    than joining; a full file evicts its oldest line to make room. The only
    caller is the distiller (and a test)."""
    name = _safe(name)
    if not name:
        return {"error": "no name to learn under"}
    text = re.sub(r"^[-•*]\s*", "", " ".join(str(line).split()))[:MAX_CHARS]
    text = text.strip()
    if not text:
        return {"error": "nothing to learn"}
    day = day or _today()
    limit, _ = _caps(name)
    rows = _fresh(_rows(name), name, day)
    key = _key(text)
    for r in rows:
        if _twin(key, _key(r["text"])):
            r["day"] = max(r["day"], day)      # ISO dates compare as strings
            _write(name, rows)
            return {"ok": True, "name": name, "refreshed": r["text"],
                    "lines": len(rows)}
    rows.append({"day": day, "text": text})
    rows.sort(key=lambda r: r["day"])
    while len(rows) > limit:
        rows.pop(0)                            # the oldest pays for the new
    _write(name, rows)
    return {"ok": True, "name": name, "lines": len(rows)}


def retire(name: str, line: str) -> dict:
    """Take a lesson out: the distiller saw it contradicted, or the fixer
    promoted it to code, where rules belong."""
    name = _safe(name)
    key = _key(line)
    rows = _rows(name)
    kept = [r for r in rows if not _twin(key, _key(r["text"]))]
    if len(kept) == len(rows):
        return {"ok": False, "name": name, "note": "no such lesson"}
    _write(name, kept)
    return {"ok": True, "name": name, "retired": len(rows) - len(kept)}


def lines(name: str, day: str | None = None) -> list[str]:
    """Current lines for one name, oldest first, expiry applied on read."""
    name = _safe(name)
    return [r["text"] for r in _fresh(_rows(name), name, day or _today())]


def catalog(day: str | None = None) -> dict[str, list[str]]:
    """Everything currently learned, for the distiller's prompt: it refreshes
    what today re-confirmed and retires what today contradicted."""
    try:
        files = sorted(_dir().glob("*.md"))
    except OSError:
        return {}
    out = {}
    for p in files:
        got = lines(p.stem, day)
        if got:
            out[p.stem] = got
    return out


def inject(decl: dict, day: str | None = None) -> dict:
    """A tool declaration with its lessons appended to the description.

    Returns a json-deep copy the way live._panel_only does, because the input
    is usually live.TOOLS, a module global that must never learn by mutation.
    A declaration with nothing learned passes through untouched."""
    got = lines(decl.get("name", ""), day)
    if not got:
        return decl
    out = json.loads(json.dumps(decl))
    out["description"] = (str(out.get("description", "")).rstrip()
                          + "\nLearned in this room:\n"
                          + "\n".join(f"- {t}" for t in got))
    return out


def inject_all(groups: list, day: str | None = None) -> list:
    """live.tools_here() output, with every declaration taught. Groups that
    carry no declarations (google_search and friends) pass through as-is."""
    out = []
    for g in groups:
        decls = g.get("function_declarations") if isinstance(g, dict) else None
        if not decls:
            out.append(g)
            continue
        out.append({**g,
                    "function_declarations": [inject(f, day) for f in decls]})
    return out


def phrasebook(day: str | None = None) -> str:
    """The system-prompt block: how to read Chris. Empty string when nothing
    is learned yet, so callers can just `if block:`."""
    got = lines(PHRASEBOOK, day)
    if not got:
        return ""
    return ("WHAT HIS WORDS MEAN (learned in this room; when a line here "
            "conflicts with a guess, the line wins):\n"
            + "\n".join(f"- {t}" for t in got))


def evidence(day: str | None = None) -> list[str]:
    """The day's raw material for the distiller, read back from channels the
    model does not author: tool calls that returned errors, read-backs that
    disagree with the adapter's claim, Chris correcting him, and Chris
    re-asking nearly the same thing inside 90 seconds, which means the first
    answer failed him even when every tool reported ok. The wording keeps
    the evidence graded (LEARNING.md): "returned an error" is a claim about
    the adapter, "the read-back disagrees" is a claim about the room. Plain
    dated lines, no interpretation; interpreting is the distiller's job."""
    from . import convo
    day = day or _today()
    turns = [r for r in convo.read(600, since_hours=30)
             if r.get("kind") == "turn"
             and time.strftime("%Y-%m-%d",
                               time.localtime(r.get("t", 0))) == day]
    out: list[str] = []
    prev: dict | None = None
    for r in turns:
        stamp = time.strftime("%H:%M", time.localtime(r.get("t", 0)))
        heard = str(r.get("heard") or "")
        said = str(r.get("said") or "")
        for t in r.get("tools") or []:
            if not t.get("ok", True):
                out.append(f'{stamp} tool {t.get("name")} returned an error: '
                           f'{str(t.get("error") or "")[:120]} '
                           f'(he said: "{heard[:90]}"; '
                           f'jarvis said: "{said[:90]}")')
            seen = t.get("observed") or {}
            if seen.get("matched") is False:
                out.append(f'{stamp} tool {t.get("name")} said done but the '
                           f'read-back disagrees: {json.dumps(seen)[:120]} '
                           f'(he said: "{heard[:90]}")')
        if prev is not None:
            dt = r.get("t", 0) - prev.get("t", 0)
            a, b = _key(str(prev.get("heard") or "")), _key(heard)
            ran = ", ".join(t.get("name", "?")
                            for t in prev.get("tools") or []) or "nothing"
            first = str(prev.get("said") or "")[:90]
            if 0 < dt <= REASK_S and a and b and _corrective(b):
                out.append(f'{stamp} he corrected within {int(dt)}s: '
                           f'"{heard[:90]}" (first try heard: "{a[:90]}"; '
                           f'ran: {ran}; answered: "{first}")')
            elif 0 < dt <= REASK_S and a and b and _reask(a, b):
                out.append(f'{stamp} he re-asked within {int(dt)}s: '
                           f'"{heard[:90]}" (first try ran: {ran}; answered: '
                           f'"{first}")')
        prev = r
    return out
