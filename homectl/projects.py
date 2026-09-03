"""What Chris is working on, and where he left off.

"Where was I?" is the question every context switch costs him. The answer
used to live in three places none of which the room could see: the git tree
on the laptop, the Claude Code session that was open, and his own head. This
module is one record of all three, kept where both machines can read it.

Three kinds of record, per project:

- **The snapshot** (`snapshot.<host>.json`): what the repo looked like the
  last time this host looked. Branch, uncommitted files, recent commits, and
  the title and last words of the Claude Code session that was open on it.
  Written by `snapshot()` on the machine that has the checkout, which is the
  laptop; a Claude Code Stop hook runs it after every turn, so the record is
  seconds old by the time Chris walks into the bedroom. One file per host, so
  the laptop and the Mini never overwrite each other through Syncthing.

- **The log** (`log.jsonl`): what Chris said about the project. Ideas
  ("add an idea to this project"), wrap-ups ("I'm done, wrap this up"), the
  next step, an unresolved problem, a decision. Append-only, every line
  stamped with when, by whom and from where. `forget` appends too; nothing
  is ever edited in place, so a voice model can write here safely.

- **The registry** (`registry.json`): the projects themselves. Seeded by
  `scan()` from the repos under `~/dev/by-domain` and `~/apps`, keyed by the
  name of the git remote so the laptop's `jarvis` and the Mini's `homectl`
  are one project. Paths are per host.

`where_was_i()` reads all three and never fills a gap with a guess: a next
step is either on the record with a date, or the answer says there is none.
Anything older than a day is labelled with its age; older than three, stale.

The root is Jarvis's corner of the life OS, `~/context/jarvis/projects/`,
which Syncthing carries between the laptop and the Mini. Tests and dev runs
land in `var/dev-context/` through the same switch `journal` uses, so a test
never files a fake work session into Chris's real OS.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

from . import journal

HOST = socket.gethostname().split(".")[0].lower() or "unknown"


def host_label(host: str | None) -> str:
    """The machine in Chris's words. Hostnames are `mac-408` and
    `demarco2024`; he says the laptop and the Mini."""
    h = (host or "").lower()
    if not h:
        return "an unknown machine"
    if "mini" in h or "demarco" in h:
        return "the Mini"
    return "the laptop"

# Where the repos live on each machine. Non-repo folders count too: the life
# OS itself is a project Chris spends hours in.
SCAN_GLOBS = ("dev/by-domain/*/*", "apps/*")
SCAN_DIRS = ("context",)
SKIP_NAMES = {"clients", "node_modules", ".venv"}

# Two names that are one project. The laptop checkout is `jarvis`, the
# Mini's is `homectl`, and the remote is called jarvis.
ALIASES = {"homectl": "jarvis"}

# Record kinds the log accepts from a voice tool. Everything else is refused.
KINDS = ("idea", "next", "problem", "decision", "fact", "session", "focus",
         "forget")

STALE_AFTER_S = 3 * 86400
OLD_AFTER_S = 86400
# Two projects touched this close together are "this project" in equal
# measure, so the tool asks instead of guessing.
AMBIGUOUS_WITHIN_S = 20 * 60
GIT_TIMEOUT_S = 4.0
SESSION_TAIL_BYTES = 256 * 1024

_LOCK = threading.RLock()


def _root() -> Path:
    return journal._root() / "projects"


def _registry_file() -> Path:
    return _root() / "registry.json"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


# --------------------------------------------------------------------------
# the registry


def _git(path: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(path), *args],
                             capture_output=True, text=True,
                             timeout=GIT_TIMEOUT_S)
    except Exception:
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def _is_repo(path: Path) -> bool:
    return (path / ".git").exists()


def slug_for(path: Path) -> str:
    """The project's one name across machines: the remote's, else the folder's."""
    remote = _git(path, "remote", "get-url", "origin") if _is_repo(path) else ""
    name = ""
    if remote:
        name = remote.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1]
        if name.endswith(".git"):
            name = name[:-4]
    name = (name or path.name).lower()
    name = re.sub(r"[^a-z0-9]+", "-", name).strip("-") or path.name.lower()
    return ALIASES.get(name, name)


def registry() -> dict:
    return _read_json(_registry_file(), {}) or {}


def _save_registry(reg: dict) -> None:
    _write_atomic(_registry_file(), json.dumps(reg, indent=1, sort_keys=True))


def register(path: str | Path, name: str = "", aliases: list[str] | None = None,
             host: str | None = None) -> dict:
    """One project into the registry, this host's path attached. Idempotent."""
    host = host or HOST
    p = Path(path).expanduser().resolve()
    slug = slug_for(p)
    with _LOCK:
        reg = registry()
        row = reg.get(slug) or {"slug": slug, "name": name or p.name,
                                "paths": {}, "aliases": [],
                                "added_at": time.time()}
        row["paths"][host] = str(p)
        words = {slug, p.name.lower(), row["name"].lower()}
        words.update(a.lower() for a in (aliases or []))
        words.update(k for k, v in ALIASES.items() if v == slug)
        row["aliases"] = sorted(w for w in words if w)
        reg[slug] = row
        _save_registry(reg)
    return row


def scan(home: Path | None = None) -> dict:
    """Find the projects on this machine and register them. Cheap enough to
    run on every snapshot, so a new repo is known the first time it is
    worked in."""
    home = home or Path.home()
    found = []
    for pattern in SCAN_GLOBS:
        for p in sorted(home.glob(pattern)):
            if p.is_dir() and p.name not in SKIP_NAMES \
                    and not p.name.startswith("."):
                found.append(p)
    for name in SCAN_DIRS:
        p = home / name
        if p.is_dir():
            found.append(p)
    for p in found:
        register(p)
    return registry()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def resolve(name: str | None) -> dict | None:
    """The project Chris named, by slug, alias or a word of its name. None
    when nothing matches; the caller decides between "this project" and
    asking."""
    q = _norm(name or "")
    if not q:
        return None
    reg = registry()
    if q.replace(" ", "-") in reg:
        return reg[q.replace(" ", "-")]
    for row in reg.values():
        if q in (_norm(a) for a in row.get("aliases", [])):
            return row
    words = set(q.split())
    best, best_n = None, 0
    for row in reg.values():
        have = set()
        for a in row.get("aliases", []) + [row.get("name", "")]:
            have.update(_norm(a).split())
        n = len(words & have)
        if n > best_n:
            best, best_n = row, n
    return best


# --------------------------------------------------------------------------
# the snapshot: git plus the Claude Code session that was open


def _claude_sessions_dir(path: Path) -> Path:
    return Path.home() / ".claude" / "projects"


def _claude_slug(path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def _latest_session_file(path: Path) -> Path | None:
    """The newest Claude Code transcript for this checkout, worktrees
    included: a worktree's transcripts sit in a sibling folder named after
    the main path."""
    base = _claude_sessions_dir(path)
    if not base.is_dir():
        return None
    prefix = _claude_slug(path)
    newest, newest_at = None, 0.0
    for d in base.iterdir():
        if d.name != prefix and not d.name.startswith(prefix + "--"):
            continue
        for f in d.glob("*.jsonl"):
            try:
                at = f.stat().st_mtime
            except OSError:
                continue
            if at > newest_at:
                newest, newest_at = f, at
    return newest


def _text_of(msg) -> str:
    content = (msg or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content
                        if isinstance(part, dict) and part.get("type") == "text")
    return ""


def _parse_iso(stamp: str) -> float | None:
    try:
        from datetime import datetime, timezone
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")) \
            .astimezone(timezone.utc).timestamp()
    except Exception:
        return None


def read_session(file: Path) -> dict:
    """What the transcript says Chris was doing: the title Claude Code gave
    the session, his first ask and his last one, and when. Reads the tail
    only; a long session is megabytes and the title repeats near the end."""
    out = {"file": str(file), "title": "", "first": "", "last": "",
           "started_at": None, "last_at": None, "branch": "", "cwd": ""}
    try:
        size = file.stat().st_size
        with file.open("rb") as f:
            if size > SESSION_TAIL_BYTES:
                f.seek(size - SESSION_TAIL_BYTES)
                f.readline()
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return out
    first_seen = None
    for line in tail.splitlines():
        try:
            o = json.loads(line)
        except Exception:
            continue
        kind = o.get("type")
        if kind == "custom-title" and o.get("customTitle"):
            out["title"] = str(o["customTitle"])
        elif kind == "ai-title" and o.get("aiTitle") and not out["title"]:
            out["title"] = str(o["aiTitle"])
        elif kind == "last-prompt" and o.get("lastPrompt"):
            out["last"] = " ".join(str(o["lastPrompt"]).split())[:300]
        elif kind == "user":
            text = " ".join(_text_of(o.get("message")).split())
            if not text or text.startswith("<"):
                continue
            at = _parse_iso(o.get("timestamp") or "")
            if first_seen is None:
                first_seen = text
                out["started_at"] = at
            out["last"] = text[:300]
            out["last_at"] = at or out["last_at"]
            out["branch"] = o.get("gitBranch") or out["branch"]
            out["cwd"] = o.get("cwd") or out["cwd"]
    out["first"] = (first_seen or "")[:300]
    if out["last_at"] is None:
        try:
            out["last_at"] = file.stat().st_mtime
        except OSError:
            pass
    return out


def _git_facts(path: Path) -> dict:
    if not _is_repo(path):
        return {"git": False}
    facts = {"git": True,
             "branch": _git(path, "rev-parse", "--abbrev-ref", "HEAD")}
    status = _git(path, "status", "--porcelain")
    dirty = [l[3:] for l in status.splitlines() if l.strip()]
    facts["dirty"] = dirty[:12]
    facts["dirty_count"] = len(dirty)
    commits = []
    for line in _git(path, "log", "-8", "--format=%h%x1f%ct%x1f%s").splitlines():
        parts = line.split("\x1f")
        if len(parts) == 3:
            commits.append({"sha": parts[0], "at": float(parts[1]),
                            "text": parts[2][:160]})
    facts["commits"] = commits
    facts["last_commit_at"] = commits[0]["at"] if commits else None
    worktrees = []
    for block in _git(path, "worktree", "list", "--porcelain").split("\n\n"):
        wt, branch = "", ""
        for line in block.splitlines():
            if line.startswith("worktree "):
                wt = line[9:]
            elif line.startswith("branch "):
                branch = line[7:].replace("refs/heads/", "")
        if wt and Path(wt).resolve() != path.resolve() and branch:
            worktrees.append(branch)
    facts["worktrees"] = worktrees[:8]
    return facts


def main_checkout(path: Path) -> Path:
    """A worktree belongs to its main checkout: one project, one record."""
    common = _git(path, "rev-parse", "--git-common-dir")
    if common:
        p = Path(common)
        if not p.is_absolute():
            p = path / p
        if p.name == ".git":
            return p.parent.resolve()
    return path.resolve()


def snapshot(path: str | Path | None = None) -> dict:
    """Look at one checkout and write down what it is doing. Run on the
    machine that has the checkout, after every Claude Code turn (the Stop
    hook) or by hand. Returns the record it wrote."""
    here = Path(path or os.getcwd()).expanduser().resolve()
    p = main_checkout(here)
    if not p.is_dir():
        return {"ok": False, "why": f"{p} is not a folder"}
    row = register(p)
    slug = row["slug"]
    rec = {"slug": slug, "host": HOST, "path": str(p), "at": time.time()}
    rec.update(_git_facts(p))
    if here != p and _is_repo(here) or (here / ".git").is_file():
        # He was in a worktree. The branch and the uncommitted files that
        # matter are the worktree's, not main's; the project is still one.
        inside = _git_facts(here)
        if inside.get("git"):
            rec["worktree"] = str(here)
            for key in ("branch", "dirty", "dirty_count", "commits",
                        "last_commit_at"):
                rec[key] = inside.get(key)
    session_file = _latest_session_file(p)
    rec["session"] = read_session(session_file) if session_file else None
    _write_atomic(_root() / slug / f"snapshot.{HOST}.json",
                  json.dumps(rec, indent=1))
    return {"ok": True, **rec}


def snapshots(slug: str) -> list[dict]:
    """Every host's snapshot of a project, newest first."""
    d = _root() / slug
    rows = []
    if d.is_dir():
        for f in d.glob("snapshot.*.json"):
            rec = _read_json(f, None)
            if isinstance(rec, dict) and rec.get("at"):
                rows.append(rec)
    rows.sort(key=lambda r: -float(r.get("at") or 0))
    return rows


# --------------------------------------------------------------------------
# the log: what Chris said


def _log_file(slug: str) -> Path:
    return _root() / slug / "log.jsonl"


def _append(slug: str, rec: dict) -> dict:
    rec = {"id": uuid.uuid4().hex[:8], "at": time.time(), "host": HOST, **rec}
    f = _log_file(slug)
    f.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, f.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def log(slug: str) -> list[dict]:
    """The live records, oldest first, with forgotten ones dropped."""
    rows = []
    try:
        for line in _log_file(slug).read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except Exception:
                continue
    except OSError:
        return []
    gone = {r.get("ref") for r in rows if r.get("kind") == "forget"}
    return [r for r in rows if r.get("kind") != "forget" and r.get("id") not in gone]


def _project_or_error(name: str | None) -> tuple[dict | None, dict | None]:
    """Named, or the one he is in. The error carries the choices, so the
    model asks a real question instead of guessing."""
    if name:
        row = resolve(name)
        if row:
            return row, None
        known = sorted(registry())
        return None, {"ok": False, "why": f"I do not know a project called "
                                          f"{name!r}",
                      "choices": known[:12],
                      "say": "Which project? " + ", ".join(known[:6]) + "."}
    found = active()
    if found.get("ambiguous"):
        names = [r["slug"] for r in found["ambiguous"]]
        return None, {"ok": False, "needs_clarification": True,
                      "choices": names,
                      "say": "Which one, " + " or ".join(names) + "?"}
    if not found.get("project"):
        return None, {"ok": False, "why": "no project has been touched yet",
                      "say": "I do not know which project you mean."}
    return found["project"], None


def note(kind: str, text: str, name: str | None = None, source: str = "voice",
         context: str = "") -> dict:
    """One line onto the project's record: an idea, the next step, an open
    problem, a decision, a fact. Short confirmation back, never a topic."""
    kind = (kind or "").strip().lower()
    if kind not in ("idea", "next", "problem", "decision", "fact", "focus"):
        return {"ok": False, "why": f"I can note an idea, next, problem, "
                                    f"decision or fact, not {kind!r}"}
    text = " ".join(str(text or "").split())[:600]
    if not text and kind != "focus":
        return {"ok": False, "why": "nothing to note"}
    row, err = _project_or_error(name)
    if err:
        return err
    rec = _append(row["slug"], {"kind": kind, "text": text, "source": source,
                                **({"context": context[:400]} if context else {})})
    render(row["slug"])
    what = {"idea": "Idea filed", "next": "Next step noted",
            "problem": "Problem noted", "decision": "Decision noted",
            "fact": "Noted", "focus": "Focused"}[kind]
    return {"ok": True, "id": rec["id"], "project": row["slug"], "kind": kind,
            "filed": text, "say": f"{what} under {row['name']}."}


def forget(ref: str, name: str | None = None) -> dict:
    """Retire one record by id. Nothing is deleted; the log says it was
    withdrawn and when, so an audit can still see it."""
    ref = (ref or "").strip()
    row, err = _project_or_error(name)
    if err:
        return err
    if ref not in {r.get("id") for r in log(row["slug"])}:
        return {"ok": False, "why": f"no record {ref!r} on {row['slug']}"}
    _append(row["slug"], {"kind": "forget", "ref": ref})
    render(row["slug"])
    return {"ok": True, "forgot": ref, "project": row["slug"], "say": "Forgotten."}


def wrap_up(name: str | None = None, changed: str = "", unresolved: str = "",
            next_step: str = "", source: str = "voice") -> dict:
    """Close a work session: what changed, what is open, what comes next.

    The git facts come from the record, never from the model: commits since
    the last wrap-up, the branch, what is uncommitted. Chris's own words for
    what changed and what is next ride alongside. A next step he did not say
    is not written, and the reply asks for it, because a made-up next step
    is the one thing "where was I" must never contain.
    """
    row, err = _project_or_error(name)
    if err:
        return err
    slug = row["slug"]
    local = row.get("paths", {}).get(HOST)
    snap = None
    if local and Path(local).is_dir():
        snap = snapshot(local)
    if not snap or not snap.get("ok"):
        snap = (snapshots(slug) or [None])[0]
    prev = [r for r in log(slug) if r.get("kind") == "session"]
    # Since the last wrap-up; with none on record, the last day's commits,
    # so the first wrap-up does not claim the whole history changed today.
    since = float(prev[-1]["at"]) if prev else time.time() - 86400
    commits = [c for c in (snap or {}).get("commits") or []
               if float(c.get("at") or 0) > since][:8]
    session = (snap or {}).get("session") or {}
    rec = {"kind": "session", "source": source,
           "changed": " ".join(str(changed or "").split())[:800],
           "unresolved": " ".join(str(unresolved or "").split())[:600],
           "next": " ".join(str(next_step or "").split())[:400],
           "branch": (snap or {}).get("branch") or session.get("branch") or "",
           "dirty_count": int((snap or {}).get("dirty_count") or 0),
           "commits": [c.get("text", "") for c in commits][:8],
           "objective": session.get("title") or session.get("first") or "",
           "snapshot_host": (snap or {}).get("host"),
           "snapshot_at": (snap or {}).get("at")}
    saved = _append(slug, rec)
    render(slug)
    parts = [f"Wrapped up {row['name']}"]
    if rec["branch"]:
        parts.append(f"on {rec['branch']}")
    bits = []
    if commits:
        bits.append(f"{len(commits)} commit{'s' if len(commits) != 1 else ''}")
    if rec["dirty_count"]:
        bits.append(f"{rec['dirty_count']} uncommitted file"
                    f"{'s' if rec['dirty_count'] != 1 else ''}")
    said = " ".join(parts) + (": " + ", ".join(bits) if bits else "") + "."
    out = {"ok": True, "id": saved["id"], "project": slug, "recorded": rec,
           "say": said}
    if not rec["next"]:
        out["ask"] = "What is the next step? (say it and I will note it)"
        out["say"] += " What is next on it?"
    return out


def act(b: dict | None = None) -> dict:
    """The write side of the voice tool, one dispatcher for both doors. The
    bedroom calls this directly; the room's route calls it too, so the two
    cannot drift. `where` is not here because it owns the screen."""
    b = b or {}
    action = (b.get("action") or "").strip().lower()
    name = (b.get("project") or "").strip() or None
    source = b.get("source") or "voice"
    if action in ("idea", "next", "problem", "decision", "fact"):
        return note(action, b.get("text") or "", name, source=source,
                    context=b.get("context") or "")
    if action in ("wrap_up", "wrap", "done"):
        return wrap_up(name, changed=b.get("changed") or "",
                       unresolved=b.get("unresolved") or "",
                       next_step=b.get("next") or b.get("next_step") or "",
                       source=source)
    if action == "forget":
        return forget(b.get("id") or b.get("text") or "", name)
    if action in ("facts", "know", "list"):
        return facts(name)
    if action == "projects":
        found = active()
        return {"ok": True, "projects": sorted(registry()),
                "active": (found.get("project") or {}).get("slug"),
                "ambiguous": [r["slug"] for r in found.get("ambiguous", [])]}
    if action == "snapshot":
        return snapshot(b.get("path") or None)
    return {"ok": False, "why": f"I cannot {action!r} on a project",
            "the_real_ones": ["where", "idea", "next", "problem", "decision",
                              "fact", "wrap_up", "forget", "facts", "projects"]}


# --------------------------------------------------------------------------
# reading it back


def _ago(at: float | None, now: float | None = None) -> str:
    if not at:
        return "at an unknown time"
    s = max(0.0, (now or time.time()) - float(at))
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} minutes ago"
    if s < 86400 * 2:
        h = int(s // 3600)
        return f"{h} hour{'s' if h != 1 else ''} ago"
    d = int(s // 86400)
    return f"{d} days ago"


def _activity_at(slug: str, snaps: list[dict] | None = None) -> float:
    """When the project was last touched, by any evidence at all."""
    best = 0.0
    for s in (snaps if snaps is not None else snapshots(slug)):
        sess = s.get("session") or {}
        for at in (sess.get("last_at"), s.get("last_commit_at"),
                   s.get("at") if s.get("dirty_count") else None):
            if at:
                best = max(best, float(at))
    for r in log(slug):
        if r.get("at"):
            best = max(best, float(r["at"]))
    return best


def active(now: float | None = None) -> dict:
    """"This project": the one touched most recently. Two touched within
    twenty minutes of each other are a question, not a guess."""
    now = now or time.time()
    reg = registry()
    scored = sorted(((_activity_at(slug), row) for slug, row in reg.items()),
                    key=lambda t: -t[0])
    scored = [(at, row) for at, row in scored if at > 0]
    if not scored:
        return {"project": None}
    top_at, top = scored[0]
    close = [row for at, row in scored[1:] if top_at - at < AMBIGUOUS_WITHIN_S]
    if close:
        return {"project": top, "ambiguous": [top] + close[:2],
                "at": top_at}
    return {"project": top, "at": top_at}


def where_was_i(name: str | None = None, now: float | None = None) -> dict:
    """The answer, from the record only.

    Newest snapshot for the objective and the git state, the log for what
    Chris said. Every item carries where it came from and when. A gap is
    reported as a gap: `next` is None when nobody wrote one down.
    """
    now = now or time.time()
    row, err = _project_or_error(name)
    if err:
        return err
    slug = row["slug"]
    snaps = snapshots(slug)
    snap = snaps[0] if snaps else {}
    session = snap.get("session") or {}
    rows = log(slug)
    sessions = [r for r in rows if r.get("kind") == "session"]
    last = sessions[-1] if sessions else None

    def tag(text: str, at, source: str) -> dict:
        return {"text": text, "at": at, "ago": _ago(at, now), "source": source,
                "old": bool(at) and (now - float(at)) > OLD_AFTER_S}

    objective = None
    if session.get("title") or session.get("first"):
        objective = tag(session.get("title") or session.get("first"),
                        session.get("last_at") or snap.get("at"),
                        f"Claude Code session on {host_label(snap.get('host'))}")
    elif last and last.get("objective"):
        objective = tag(last["objective"], last["at"], "last wrap-up")

    since = float(last["at"]) if last else 0.0
    changes = [tag(c["text"], c.get("at"), "git")
               for c in (snap.get("commits") or [])
               if float(c.get("at") or 0) > since][:6]
    if last and last.get("changed"):
        changes.insert(0, tag(last["changed"], last["at"], "wrap-up, his words"))

    nexts = [r for r in rows if r.get("kind") == "next"] + \
            [r for r in sessions if r.get("next")]
    nexts.sort(key=lambda r: float(r.get("at") or 0))
    nxt = None
    if nexts:
        r = nexts[-1]
        nxt = tag(r.get("text") or r.get("next"), r["at"], "his words")

    problems = [tag(r["text"], r["at"], "his words") for r in rows
                if r.get("kind") == "problem"][-3:]
    if last and last.get("unresolved"):
        problems.append(tag(last["unresolved"], last["at"], "wrap-up"))
    ideas = [r for r in rows if r.get("kind") == "idea"]

    as_of = max([float(snap.get("at") or 0)] + [float(r.get("at") or 0) for r in rows]) or None
    stale = bool(as_of) and (now - as_of) > STALE_AFTER_S
    last_words = None
    if session.get("last"):
        last_words = tag(session["last"], session.get("last_at"),
                         "the last thing he asked Claude Code")

    out = {"ok": True, "project": slug, "name": row["name"],
           "path": row.get("paths", {}).get(HOST) or next(iter(row.get("paths", {}).values()), ""),
           "paths": row.get("paths", {}),
           "as_of": as_of, "ago": _ago(as_of, now), "stale": stale,
           "host": snap.get("host"),
           "branch": snap.get("branch") or "",
           "dirty_count": int(snap.get("dirty_count") or 0),
           "dirty": snap.get("dirty") or [],
           "worktrees": snap.get("worktrees") or [],
           "objective": objective, "last_words": last_words,
           "changes": changes, "unresolved": problems, "next": nxt,
           "ideas": len(ideas),
           "last_wrap_up": tag(last.get("changed") or "(no words)", last["at"],
                               "wrap-up") if last else None}
    out["said"] = spoken(out)
    out["screen"] = screen(out)
    return out


def spoken(w: dict) -> str:
    """One breath. The screen carries the rest."""
    if not w.get("ok"):
        return w.get("say") or w.get("why") or "I do not know."
    when = w.get("ago") or ""
    head = f"{w['name']}, as of {when}" if when else w["name"]
    if w.get("host") and when:
        head += f" on {host_label(w['host'])}"
    if w.get("stale"):
        head += " (that is old)"
    obj = (w.get("objective") or {}).get("text") or ""
    nxt = (w.get("next") or {}).get("text") or ""
    bits = [head + "."]
    if obj:
        bits.append(f"You were on: {obj}.")
    if w.get("branch"):
        state = f"Branch {w['branch']}"
        if w.get("dirty_count"):
            state += f", {w['dirty_count']} uncommitted"
        bits.append(state + ".")
    if nxt:
        bits.append(f"Next: {nxt}.")
    else:
        bits.append("No next step is written down.")
    return " ".join(bits)


def screen(w: dict) -> dict:
    """The card for the TV: title and a few lines, every line dated."""
    if not w.get("ok"):
        return {"title": "Where was I", "body": w.get("say") or w.get("why") or ""}
    lines = []
    if w.get("objective"):
        o = w["objective"]
        lines.append(f"On: {o['text']}  ({o['ago']}, {o['source']})")
    if w.get("branch"):
        s = f"Branch {w['branch']}"
        if w.get("dirty_count"):
            s += f", {w['dirty_count']} uncommitted"
        if w.get("worktrees"):
            s += ", worktrees: " + ", ".join(w["worktrees"][:3])
        lines.append(s)
    for c in (w.get("changes") or [])[:4]:
        lines.append(f"Changed: {c['text']}  ({c['ago']})")
    for p in (w.get("unresolved") or [])[-2:]:
        lines.append(f"Open: {p['text']}  ({p['ago']})")
    if w.get("next"):
        lines.append(f"Next: {w['next']['text']}  ({w['next']['ago']})")
    else:
        lines.append("Next: nothing written down")
    if w.get("last_words"):
        lines.append(f"Last ask: {w['last_words']['text'][:120]}")
    if w.get("ideas"):
        lines.append(f"{w['ideas']} idea{'s' if w['ideas'] != 1 else ''} filed")
    title = w["name"]
    if w.get("stale"):
        title += " (stale)"
    return {"title": title, "body": "\n".join(lines)}


def facts(name: str | None = None, now: float | None = None) -> dict:
    """What he knows about a project, inspectable line by line, each with
    its id so one can be forgotten."""
    now = now or time.time()
    row, err = _project_or_error(name)
    if err:
        return err
    rows = []
    for r in log(row["slug"]):
        text = r.get("text") or r.get("changed") or r.get("next") or ""
        rows.append({"id": r.get("id"), "kind": r.get("kind"), "text": text,
                     "at": r.get("at"), "ago": _ago(r.get("at"), now),
                     "source": r.get("source", ""),
                     "old": (now - float(r.get("at") or now)) > 14 * 86400})
    return {"ok": True, "project": row["slug"], "records": rows[-40:],
            "snapshots": [{"host": s.get("host"), "at": s.get("at"),
                           "ago": _ago(s.get("at"), now)} for s in snapshots(row["slug"])]}


def card(now: float | None = None) -> dict | None:
    """One deck card: where he left off, if it was recent. Room-safe: the
    project's name and the next step, nothing from the ideas or the facts."""
    now = now or time.time()
    found = active(now)
    row = found.get("project")
    if not row or (now - float(found.get("at") or 0)) > STALE_AFTER_S:
        return None
    w = where_was_i(row["slug"], now)
    if not w.get("ok"):
        return None
    nxt = (w.get("next") or {}).get("text")
    obj = (w.get("objective") or {}).get("text")
    headline = f"{w['name']}: {nxt or obj or 'no notes yet'}"
    card = {"eyebrow": "where you left off", "headline": headline[:180],
            "meta": w.get("ago", "")}
    if w.get("branch"):
        card["body"] = f"branch {w['branch']}" + (
            f", {w['dirty_count']} uncommitted" if w.get("dirty_count") else "")
    return card


def render(slug: str) -> Path | None:
    """A readable page beside the log, for Chris and for /checkin. The log is
    the record; this is regenerated from it on every write."""
    row = registry().get(slug)
    if not row:
        return None
    rows = log(slug)
    out = [f"# {row['name']}", "",
           "Kept by Jarvis. The record is `log.jsonl`; this page is drawn "
           "from it. Say \"forget <id>\" to retire a line.", ""]
    for title, kind in (("Next", "next"), ("Ideas", "idea"),
                        ("Open problems", "problem"), ("Decisions", "decision"),
                        ("Facts", "fact")):
        picked = [r for r in rows if r.get("kind") == kind]
        if not picked:
            continue
        out.append(f"## {title}")
        for r in picked:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(r["at"])))
            out.append(f"- [{stamp}] {r.get('text', '')} `{r.get('id')}`")
        out.append("")
    sessions = [r for r in rows if r.get("kind") == "session"]
    if sessions:
        out.append("## Sessions")
        for r in sessions[-20:]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(r["at"])))
            line = f"- [{stamp}] {r.get('changed') or '(no words)'}"
            if r.get("branch"):
                line += f" · {r['branch']}"
            if r.get("commits"):
                line += f" · {len(r['commits'])} commits"
            if r.get("unresolved"):
                line += f" · open: {r['unresolved']}"
            if r.get("next"):
                line += f" · next: {r['next']}"
            out.append(line + f" `{r.get('id')}`")
        out.append("")
    path = _root() / slug / "notes.md"
    _write_atomic(path, "\n".join(out))
    return path


# --------------------------------------------------------------------------
# the command line, for the hook and for a human


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "where"
    arg = argv[2] if len(argv) > 2 else None
    if cmd == "snapshot":
        scan()
        out = snapshot(arg)
        print(json.dumps({k: out.get(k) for k in ("ok", "slug", "host", "branch",
                                                  "dirty_count", "at")}))
        return 0 if out.get("ok") else 1
    if cmd == "scan":
        print(json.dumps(sorted(scan()), indent=1))
        return 0
    if cmd == "where":
        w = where_was_i(arg)
        print(w.get("said") or w)
        if w.get("screen"):
            print()
            print(w["screen"]["body"])
        return 0 if w.get("ok") else 1
    if cmd == "facts":
        print(json.dumps(facts(arg), indent=1))
        return 0
    print("usage: python -m homectl.projects snapshot [path] | scan | "
          "where [project] | facts [project]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
