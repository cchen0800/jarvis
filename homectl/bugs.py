"""A bug Chris says out loud, written down with the evidence around it.

The bugs that cost this project days were never the ones with a stack trace.
They were "he didn't hear me" and "the light didn't move" and "the TV is
showing the wireframe" -- reported hours later, from memory, with nothing to
read. By then the frame on the screen had changed, the turn had rolled out of
the log, and the daemon that failed had restarted. The whole cost of those
bugs was that nobody wrote anything down at the second it happened.

So this is not an issue tracker. It is a **flight recorder with a sentence on
top**. Chris says "log a bug, the lights didn't turn off"; the sentence is his
words, and everything under it is what the room could actually see at that
second, gathered by the machine and never by the model:

- **the frame** -- `BurseStage/shot.jpg`, the stage's photograph of itself,
  copied out before it is overwritten. Its age is recorded with it, because
  the app rewrites that file every few seconds and a frame taken after the
  screen recovered is evidence of nothing. When it is stale, the record says
  how stale, and `stale_shot` is on the report.
- **the turns** -- the last half hour of `conversation.jsonl`: what Chris
  said, which tools were called with which arguments, which of them failed,
  how long the reply took, and any error. This is the single most useful
  record and it already existed; nothing read it after the fact.
- **the room** -- what every bulb reports, the scene, the TV, the music. "The
  light didn't turn off" is a different bug when the bulb says it is off.
- **the screen** -- what the room asked for, and what the appliance says it is
  really showing. That gap is its own family of bugs.
- **the build** -- host, profile, commit, branch, and the age of
  `BurseStage.app`. `swift build` is not enough, so a bug filed against a
  binary from yesterday has to be visibly filed against yesterday.
- **the logs** -- the tail of homectl, brain, ears and the stage.

Every piece is gathered under its own guard. A missing microphone, a dead
daemon or a database that will not open shortens the record; none of them may
lose Chris's sentence. That is the one rule here: **the report always lands.**
If SQLite itself fails, the row goes to `unfiled.jsonl` beside it and the
answer says so.

It is a real database, `bugs.db`, because a bug has a life after the report:
it is open, then fixed, and in between Chris asks "did I report this already"
and "what is still broken". Append-only text answers none of those. The
screenshots stay on disk beside it, one folder per bug, and the row holds the
path -- a database is for questions, not for JPEGs.

The root is Jarvis's corner of the life OS, `~/context/jarvis/bugs/`, which
Syncthing carries between the laptop and the Mini, so a bug reported in the
bedroom is on the laptop by the time Chris opens the repo. Dev runs and tests
land in `var/dev-context/` through the same switch `journal` uses.
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

from . import config, devmode, journal

HOST = socket.gethostname().split(".")[0].lower() or "unknown"

# What the report is about, in Chris's own vocabulary for the room. Free text
# is allowed; these are what "show me the light bugs" can group by.
AREAS = ("voice", "lights", "tv", "screen", "music", "brain", "room",
         "phone", "health", "other")
# How much it cost him. Deliberately three words, not a 1-5 scale: he says
# them out loud, and "P2" is not something anyone says.
SEVERITIES = ("annoying", "broken", "unusable")
STATUSES = ("open", "fixed", "wontfix", "cannot_reproduce")

# The frame is only evidence if it is from around the failure. The app
# rewrites it every BURSE_SHOT_S (3 s by default), so anything much older
# than this means the app is not photographing itself.
SHOT_FRESH_S = 30.0
# How far back the turns are worth reading. A bug is reported seconds to a
# couple of minutes after it happens; half an hour is generous and still
# small enough to read.
TURNS_WINDOW_H = 0.5
TURNS_LIMIT = 14
LOG_TAIL_LINES = 40
LOG_TAIL_BYTES = 64 * 1024
GIT_TIMEOUT_S = 4.0
# Two reports of the same thing within a day are one bug seen twice. Said
# again a week later it is worth its own row and its own frame.
DUPE_WITHIN_S = 86400
DUPE_OVERLAP = 0.6

_LOCK = threading.RLock()

_LOGS = {"homectl": "homectl.log", "brain": "brain.log", "ears": "ears.log",
         "stage": "BurseStage/stage.log", "watcher": "watcher.log"}


def _root() -> Path:
    return journal._root() / "bugs"


def _db_file() -> Path:
    return _root() / "bugs.db"


def _unfiled_file() -> Path:
    return _root() / "unfiled.jsonl"


# --------------------------------------------------------------------------
# the database

SCHEMA = """
CREATE TABLE IF NOT EXISTS bugs (
    id           TEXT PRIMARY KEY,
    at           REAL NOT NULL,
    happened_at  REAL,
    what         TEXT NOT NULL,
    area         TEXT,
    severity     TEXT,
    status       TEXT NOT NULL DEFAULT 'open',
    source       TEXT,
    host         TEXT,
    profile      TEXT,
    commit_sha   TEXT,
    branch       TEXT,
    heard        TEXT,
    said         TEXT,
    shot         TEXT,
    shot_age_s   REAL,
    audio        TEXT,
    audio_s      REAL,
    audio_peak   REAL,
    records      TEXT,
    seen         INTEGER NOT NULL DEFAULT 1,
    last_seen_at REAL,
    fixed_at     REAL,
    fix          TEXT
);
CREATE INDEX IF NOT EXISTS bugs_by_status ON bugs(status, at DESC);
CREATE INDEX IF NOT EXISTS bugs_by_at ON bugs(at DESC);
CREATE TABLE IF NOT EXISTS notes (
    bug     TEXT NOT NULL,
    at      REAL NOT NULL,
    text    TEXT NOT NULL,
    source  TEXT
);
CREATE INDEX IF NOT EXISTS notes_by_bug ON notes(bug, at);
"""


# Columns added to `bugs` after the table first shipped. CREATE TABLE IF NOT
# EXISTS is silent about a table that already exists with fewer columns, so a
# database written by an older Jarvis would take every insert and drop the new
# fields on the floor. Each of these is ALTERed in if it is missing.
LATER_COLUMNS = (
    ("audio", "TEXT"),
    ("audio_s", "REAL"),
    ("audio_peak", "REAL"),
)


def _connect() -> sqlite3.Connection:
    """WAL, like Basis, so the room writing a bug never blocks the CLI
    reading one. Created on first use, and grown in place after that."""
    path = _db_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.executescript(SCHEMA)
    have = {r["name"] for r in conn.execute("PRAGMA table_info(bugs)")}
    for name, kind in LATER_COLUMNS:
        if name not in have:
            conn.execute(f"ALTER TABLE bugs ADD COLUMN {name} {kind}")
    return conn


def _rows(sql: str, args: tuple = ()) -> list[dict]:
    try:
        with _connect() as conn:
            return [dict(r) for r in conn.execute(sql, args)]
    except Exception:
        return []


def _next_id(conn) -> str:
    """b-0001 and up. Readable out loud ("bug seven") and sortable, which a
    uuid is neither of."""
    row = conn.execute("SELECT id FROM bugs ORDER BY at DESC LIMIT 1").fetchone()
    n = 0
    if row:
        m = re.search(r"(\d+)$", row["id"] or "")
        n = int(m.group(1)) if m else 0
        top = conn.execute("SELECT COUNT(*) c FROM bugs").fetchone()["c"]
        n = max(n, int(top))
    return f"b-{n + 1:04d}"


# --------------------------------------------------------------------------
# the evidence

def _shot(dest: Path) -> dict:
    """The stage's own photograph of itself, copied out of the way.

    `BurseStage/shot.jpg` is one file the app overwrites, so it has to be
    copied now or it is gone. Its age decides whether it is evidence: the app
    rewrites it every few seconds, and a frame from after the screen
    recovered proves nothing. Both facts go on the record.
    """
    src = config.APP_DIR / "BurseStage" / "shot.jpg"
    if not src.exists():
        return {"ok": False, "why": "the stage has taken no photograph "
                                    "(BURSE_SHOT_S=0, or the app is not running)"}
    try:
        age = time.time() - src.stat().st_mtime
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return {"ok": True, "path": dest.name, "age_s": round(age, 1),
                "bytes": dest.stat().st_size, "stale": age > SHOT_FRESH_S,
                **({"why": f"the frame is {int(age)}s old, so it may show the "
                           "screen after it recovered"} if age > SHOT_FRESH_S else {})}
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def _audio(dest: Path) -> dict:
    """The room, from before he complained.

    The whole point of the rolling tape: by the time he says "you didn't hear
    me", the audio worth hearing is half a minute in the past. This cuts it
    out of the tape, and that clip is the only copy that outlives the
    two-minute window. `peak` is the payload -- near-silence here is a dead
    microphone, which reads exactly like a quiet room everywhere else in the
    system.
    """
    try:
        from . import tape
        return tape.clip(dest)
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def _turns() -> dict:
    """What was said and done just before the report. The bug already
    happened, so this window looks backwards, never forwards."""
    try:
        from . import convo
        rows = convo.read(TURNS_LIMIT, since_hours=TURNS_WINDOW_H)
        return {"ok": True, "window_h": TURNS_WINDOW_H, "count": len(rows),
                "turns": rows, "text": convo.render(rows)}
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}


def _room() -> dict:
    """Every bulb, the scene, the TV, the music: each under its own guard, so
    a dead Spotify token cannot cost us the light states."""
    def _lights():
        from . import lights
        return lights.snapshot()

    def _scene():
        from . import scenes
        return scenes.current()

    def _tv():
        from . import firetv
        return firetv.status()

    def _music():
        from . import spotify
        return spotify.current()

    out: dict = {}
    for name, fn in (("lights", _lights), ("scene", _scene),
                     ("tv", _tv), ("music", _music)):
        try:
            out[name] = fn()
        except Exception as e:
            out[name] = {"ok": False, "why": f"{type(e).__name__}: {e}"}
    return out


def _screen() -> dict:
    """What the room asked the screen for, and what the appliance says it is
    actually showing. Reported apart on purpose: the gap is the bug."""
    out: dict = {}
    try:
        from . import stage
        out["wanted"] = stage.summary()
    except Exception as e:
        out["wanted"] = {"ok": False, "why": f"{type(e).__name__}: {e}"}
    path = config.APP_DIR / "BurseStage" / "status.json"
    try:
        row = json.loads(path.read_text())
        row["age_s"] = round(time.time() - float(row.get("at") or 0), 1)
        out["reported"] = row
    except Exception as e:
        out["reported"] = {"ok": False, "why": f"the appliance has never "
                                               f"reported ({type(e).__name__})"}
    return out


def _git(*args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(config.APP_DIR), *args],
                             capture_output=True, text=True,
                             timeout=GIT_TIMEOUT_S)
    except Exception:
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def _build() -> dict:
    """Which Jarvis this was. The app bundle's age is here because
    `swift build` leaves `BurseStage.app` stale, so a bug can be filed
    against a binary from yesterday without anyone noticing."""
    out = {"host": HOST, "profile": devmode.PROFILE or "prod",
           "commit": _git("rev-parse", "--short", "HEAD"),
           "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
           "dirty": len([r for r in _git("status", "--porcelain").splitlines() if r])}
    app = config.APP_DIR / "BurseStage" / "BurseStage.app"
    try:
        binary = app / "Contents" / "MacOS" / "BurseStage"
        if binary.exists():
            out["app_built_h"] = round((time.time() - binary.stat().st_mtime) / 3600, 1)
    except Exception:
        pass
    return out


def _log_tails() -> dict:
    """The last few lines of each daemon. Read from the end: these files run
    to megabytes and a bug report must not read one into memory."""
    out = {}
    for name, rel in _LOGS.items():
        path = config.APP_DIR / rel
        try:
            size = path.stat().st_size
            with path.open("rb") as f:
                f.seek(max(0, size - LOG_TAIL_BYTES))
                text = f.read().decode("utf-8", "replace")
            lines = text.splitlines()[-LOG_TAIL_LINES:]
            if lines:
                out[name] = "\n".join(lines)
        except Exception:
            continue
    return out


def evidence() -> dict:
    """Everything the room can see about itself, right now.

    Called once per report, and never by the model: a bug report the model
    fills in is a bug report about what the model believed.

    Every slot is guarded HERE as well as inside itself. The inner guards
    were there first and were not enough: a gatherer that raised on its own
    way out took the whole report with it, which is the one failure this
    module is not allowed to have. A slot that blows up becomes a line saying
    so, and his sentence still lands.
    """
    out = {"at": time.time()}
    for name, fn in (("build", _build), ("room", _room), ("screen", _screen),
                     ("turns", _turns), ("logs", _log_tails)):
        try:
            out[name] = fn()
        except Exception as e:
            out[name] = {"ok": False, "why": f"{type(e).__name__}: {e}"}
    return out


# --------------------------------------------------------------------------
# writing one down

_STOP = {"the", "a", "an", "is", "are", "was", "were", "it", "its", "to",
         "of", "and", "in", "on", "at", "for", "with", "that", "this", "my",
         "when", "did", "not", "no", "he", "him", "his", "i", "me", "jarvis"}


def _words(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", str(text).lower())
            if w not in _STOP and len(w) > 2}


def _same_bug(a: str, b: str) -> bool:
    """The same complaint said twice, allowing for different words. Chris
    reports "he didn't hear me" five ways; five rows is five investigations
    of one bug."""
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return False
    return len(wa & wb) / max(1, min(len(wa), len(wb))) >= DUPE_OVERLAP


def _clean(value, allowed: tuple, default: str = "") -> str:
    v = str(value or "").strip().lower()
    return v if v in allowed else default


def _unfile(row: dict, why: str) -> dict:
    """The database would not open. His sentence still lands, in a file that
    needs nothing but a filesystem, and the answer says where."""
    path = _unfiled_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps({**row, "unfiled_why": why}) + "\n")
        where = str(path)
    except Exception as e:
        return {"ok": False, "why": f"the bug could not be written down: "
                                    f"{why}; and neither could the fallback ({e})"}
    return {"ok": True, "unfiled": True, "where": where, "why": why,
            "say": f"Written down, but not into the database: {why}. It is "
                   "in the unfiled file."}


def report(what: str, area: str = "", severity: str = "", source: str = "voice",
           heard: str = "", said: str = "", happened_at: float | None = None,
           now: float | None = None) -> dict:
    """File a bug, with everything the room can see at this second.

    `what` is Chris's sentence and the only thing that cannot be missing.
    Everything else is either gathered here or left blank; nothing is
    inferred from his words, because a guessed area is worse than none.
    """
    what = " ".join(str(what or "").split())
    if not what:
        return {"ok": False, "why": "a bug needs a sentence: what went wrong",
                "say": "Tell me what went wrong and I will write it down."}
    now = now or time.time()
    ev = evidence()
    row = {
        "at": now, "happened_at": float(happened_at) if happened_at else None,
        "what": what, "area": _clean(area, AREAS, ""),
        "severity": _clean(severity, SEVERITIES, ""), "status": "open",
        "source": source or "voice", "heard": heard or "", "said": said or "",
        "host": (ev.get("build") or {}).get("host") or HOST,
        "profile": (ev.get("build") or {}).get("profile")
                   or (devmode.PROFILE or "prod"),
        "commit_sha": (ev.get("build") or {}).get("commit") or "",
        "branch": (ev.get("build") or {}).get("branch") or "",
    }
    with _LOCK:
        try:
            conn = _connect()
        except Exception as e:
            return _unfile(row, f"{type(e).__name__}: {e}")
        try:
            with conn:
                # Said again about the same thing today: one bug, seen twice,
                # and the first report keeps its frame.
                for prior in conn.execute(
                        "SELECT id, what, seen FROM bugs WHERE at > ? AND "
                        "status = 'open' ORDER BY at DESC LIMIT 20",
                        (now - DUPE_WITHIN_S,)):
                    if _same_bug(what, prior["what"]):
                        conn.execute("UPDATE bugs SET seen = seen + 1, "
                                     "last_seen_at = ? WHERE id = ?",
                                     (now, prior["id"]))
                        conn.execute("INSERT INTO notes (bug, at, text, source) "
                                     "VALUES (?, ?, ?, ?)",
                                     (prior["id"], now, f"happened again: {what}",
                                      source))
                        seen = int(prior["seen"] or 1) + 1
                        return {"ok": True, "id": prior["id"], "again": True,
                                "seen": seen, "what": prior["what"],
                                "say": f"That is {prior['id']}, and this is "
                                       f"time {seen}."}
                bug_id = _next_id(conn)
                shot = _shot(_root() / bug_id / "shot.jpg")
                row["shot"] = f"{bug_id}/shot.jpg" if shot.get("ok") else None
                row["shot_age_s"] = shot.get("age_s")
                ev["shot"] = shot
                # The tape is two minutes long and then it is gone, so this
                # is the moment the audio either survives or does not.
                audio = _audio(_root() / bug_id / "room.wav")
                row["audio"] = f"{bug_id}/room.wav" if audio.get("ok") else None
                row["audio_s"] = audio.get("seconds")
                row["audio_peak"] = audio.get("peak")
                ev["audio"] = audio
                row["records"] = json.dumps(ev, default=str)
                row["last_seen_at"] = now
                conn.execute(
                    "INSERT INTO bugs (id, at, happened_at, what, area, severity,"
                    " status, source, host, profile, commit_sha, branch, heard,"
                    " said, shot, shot_age_s, audio, audio_s, audio_peak,"
                    " records, seen, last_seen_at) "
                    "VALUES (:id, :at, :happened_at, :what, :area, :severity,"
                    " :status, :source, :host, :profile, :commit_sha, :branch,"
                    " :heard, :said, :shot, :shot_age_s, :audio, :audio_s,"
                    " :audio_peak, :records, 1, :last_seen_at)",
                    {**row, "id": bug_id})
        except Exception as e:
            return _unfile(row, f"{type(e).__name__}: {e}")
        finally:
            conn.close()
    return {"ok": True, "id": bug_id, "what": what,
            "area": row["area"], "severity": row["severity"],
            "shot": shot, "stale_shot": bool(shot.get("stale")),
            "audio": audio, "silent_room": bool(audio.get("silent")),
            "turns_kept": ((ev.get("turns") or {}).get("count") or 0),
            "commit": row["commit_sha"],
            "say": _said_for(bug_id, shot, audio, ev)}


def _said_for(bug_id: str, shot: dict, audio: dict, ev: dict) -> str:
    """Two or three words plus the one thing that is actually unusual.

    He does not want the filing narrated. He does want to hear, in the room,
    when a piece of the evidence is no good, because that is the half he
    would otherwise find out about three days later while reading the bug.
    One caveat at most: the most alarming one wins.
    """
    if audio.get("silent"):
        # This is not a caveat, it is the answer. Near-silence across the
        # whole window is a dead input, and "he did not hear me" is solved.
        return (f"Logged as {bug_id}. The microphone sent silence for that "
                "whole window, so it is the input, not you.")
    if not shot.get("ok"):
        # A missing piece is worth hearing, but not at the price of dropping
        # the piece he DOES have. Both, in one line.
        if audio.get("ok"):
            return (f"Logged as {bug_id}. No screenshot, but "
                    f"{int(audio['seconds'])} seconds of room audio.")
        return f"Logged as {bug_id}. No screenshot: the stage is not " \
               "photographing itself."
    if shot.get("stale"):
        return f"Logged as {bug_id}, but the screenshot is " \
               f"{int(shot['age_s'])} seconds old."
    if audio.get("ok"):
        return (f"Logged as {bug_id}, with the screenshot and the "
                f"{int(audio['seconds'])} seconds of room before you said it.")
    n = (ev.get("turns") or {}).get("count") or 0
    if not n:
        return f"Logged as {bug_id}, with the screenshot."
    return f"Logged as {bug_id}, with the screenshot and the last {n} turns."


def note(bug_id: str, text: str, source: str = "voice") -> dict:
    """One more line on a bug already filed: what he tried, what he noticed."""
    text = " ".join(str(text or "").split())
    row = get(bug_id)
    if not row.get("ok"):
        return row
    if not text:
        return {"ok": False, "why": "a note needs some words"}
    try:
        with _connect() as conn:
            conn.execute("INSERT INTO notes (bug, at, text, source) "
                         "VALUES (?, ?, ?, ?)",
                         (row["bug"]["id"], time.time(), text, source))
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}
    return {"ok": True, "id": row["bug"]["id"], "say": "Added to that one."}


def resolve(bug_id: str, status: str = "fixed", fix: str = "",
            source: str = "voice") -> dict:
    """Close one out. `fix` is what actually fixed it, which is the half
    worth keeping: the next bug like it starts from that line."""
    status = _clean(status, STATUSES, "fixed")
    row = get(bug_id)
    if not row.get("ok"):
        return row
    bug = row["bug"]
    now = time.time()
    try:
        with _connect() as conn:
            conn.execute("UPDATE bugs SET status = ?, fixed_at = ?, fix = ? "
                         "WHERE id = ?",
                         (status, now if status != "open" else None,
                          " ".join(str(fix or "").split()), bug["id"]))
            if fix:
                conn.execute("INSERT INTO notes (bug, at, text, source) "
                             "VALUES (?, ?, ?, ?)",
                             (bug["id"], now, f"{status}: {fix}", source))
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}
    word = {"fixed": "Fixed", "wontfix": "Left alone",
            "cannot_reproduce": "Could not reproduce",
            "open": "Reopened"}[status]
    return {"ok": True, "id": bug["id"], "status": status,
            "say": f"{word}: {bug['what'][:60]}."}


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
    return f"{int(s // 86400)} days ago"


def _brief(row: dict, now: float | None = None) -> dict:
    """One bug without its records blob, which is kilobytes and never wanted
    in a list."""
    out = {k: row[k] for k in ("id", "at", "what", "area", "severity",
                              "status", "seen", "host", "commit_sha",
                              "branch", "fix", "fixed_at")
           if k in row}
    out["ago"] = _ago(row.get("at"), now)
    out["has_shot"] = bool(row.get("shot"))
    out["has_audio"] = bool(row.get("audio"))
    if row.get("audio_s"):
        out["audio_s"] = round(float(row["audio_s"]), 1)
    if row.get("audio") and (row.get("audio_peak") or 0) < 0.001:
        out["silent_room"] = True
    if row.get("shot_age_s") is not None and row["shot_age_s"] > SHOT_FRESH_S:
        out["stale_shot"] = True
    return out


def listing(status: str = "open", area: str = "", limit: int = 20,
            query: str = "", now: float | None = None) -> dict:
    """The bugs, newest first. `status` all reads every one; `query` matches
    his words, which is how "did I report this already" gets answered."""
    now = now or time.time()
    sql = ("SELECT id, at, what, area, severity, status, seen, host, "
           "commit_sha, branch, shot, shot_age_s, fix, fixed_at FROM bugs")
    where, args = [], []
    st = _clean(status, STATUSES + ("all", ""), "all")
    if st in STATUSES:
        where.append("status = ?")
        args.append(st)
    if _clean(area, AREAS):
        where.append("area = ?")
        args.append(_clean(area, AREAS))
    q = " ".join(str(query or "").split())
    if q:
        where.append("what LIKE ?")
        args.append(f"%{q}%")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY at DESC LIMIT ?"
    args.append(max(1, min(int(limit or 20), 100)))
    rows = [_brief(r, now) for r in _rows(sql, tuple(args))]
    counts = {r["status"]: r["c"] for r in
              _rows("SELECT status, COUNT(*) c FROM bugs GROUP BY status")}
    out = {"ok": True, "status": st, "bugs": rows, "counts": counts,
           "open": counts.get("open", 0)}
    out["say"] = _list_say(out)
    out["screen"] = screen_list(out)
    return out


def _list_say(out: dict) -> str:
    """The count and the newest one, and never a word about the screen.

    It said "it is on the screen" whether or not the card had landed, which
    is the same lie as reporting that a light moved. The card is either in
    front of him or it is not; the caller that pushed it is the only thing
    that knows, so it owns that sentence."""
    rows = out["bugs"]
    if not rows:
        return "Nothing open." if out["status"] == "open" else "Nothing filed."
    lead = rows[0]
    if len(rows) == 1:
        return f"One: {lead['what'][:70]}."
    n = out.get("open", 0) if out["status"] == "open" else len(rows)
    word = "open" if out["status"] == "open" else "filed"
    return f"{n} {word}. Newest: {lead['what'][:60]}."


def get(bug_id: str, with_records: bool = False,
        now: float | None = None) -> dict:
    """One bug and its notes. The records blob is left out unless asked for:
    it is the flight recorder, and it belongs in a terminal, not in a
    sentence."""
    wanted = str(bug_id or "").strip().lower()
    if not wanted:
        return {"ok": False, "why": "which bug"}
    if not wanted.startswith("b-") and wanted.isdigit():
        wanted = f"b-{int(wanted):04d}"       # "bug seven"
    rows = _rows("SELECT * FROM bugs WHERE id = ?", (wanted,))
    if not rows:
        return {"ok": False, "why": f"no bug called {wanted}",
                "say": f"I have nothing filed as {wanted}."}
    row = rows[0]
    bug = _brief(row, now)
    bug["heard"] = row.get("heard") or ""
    bug["said"] = row.get("said") or ""
    if row.get("shot"):
        bug["shot_path"] = str(_root() / row["shot"])
        bug["shot_age_s"] = row.get("shot_age_s")
    if row.get("audio"):
        bug["audio_path"] = str(_root() / row["audio"])
        bug["audio_peak"] = row.get("audio_peak")
    notes = _rows("SELECT at, text, source FROM notes WHERE bug = ? "
                  "ORDER BY at", (wanted,))
    out = {"ok": True, "bug": bug,
           "notes": [{**n, "ago": _ago(n["at"], now)} for n in notes]}
    if with_records:
        try:
            out["records"] = json.loads(row.get("records") or "{}")
        except Exception:
            out["records"] = {}
    out["say"] = (f"{bug['id']}, {bug['status']}, filed {bug['ago']}: "
                  f"{bug['what'][:80]}.")
    out["screen"] = screen_one(out)
    return out


def screen_one(out: dict) -> dict:
    """The card for the stage: the bug, then what was around it."""
    bug = out["bug"]
    lines = [bug["what"]]
    tail = [bug["status"]]
    if bug.get("severity"):
        tail.append(bug["severity"])
    if bug.get("area"):
        tail.append(bug["area"])
    tail.append(f"filed {bug['ago']}")
    if (bug.get("seen") or 1) > 1:
        tail.append(f"seen {bug['seen']}x")
    lines.append(", ".join(tail))
    if bug.get("commit_sha"):
        have = []
        have.append("screenshot" if bug.get("has_shot") else "no screenshot")
        if bug.get("has_audio"):
            have.append(f"{int(bug.get('audio_s') or 0)}s of room audio")
        lines.append(f"On {bug['commit_sha']} ({bug.get('branch') or '?'})"
                     + " -- " + ", ".join(have))
    if bug.get("silent_room"):
        lines.append("The microphone sent silence for that whole window.")
    for n in (out.get("notes") or [])[-3:]:
        lines.append(f"{n['text'][:110]}  ({n['ago']})")
    if bug.get("fix"):
        lines.append(f"Fix: {bug['fix'][:110]}")
    return {"title": f"Bug {bug['id']}", "body": "\n".join(lines)}


def screen_list(out: dict) -> dict:
    lines = []
    for b in out["bugs"][:8]:
        mark = "" if b["status"] == "open" else f" [{b['status']}]"
        seen = f" x{b['seen']}" if (b.get("seen") or 1) > 1 else ""
        lines.append(f"{b['id']}  {b['what'][:80]}{seen}{mark}  ({b['ago']})")
    if not lines:
        lines = ["Nothing filed."]
    title = "Open bugs" if out["status"] == "open" else "Bugs"
    return {"title": title, "body": "\n".join(lines)}


def act(b: dict | None = None) -> dict:
    """One dispatcher for every door: the route, the CLI, and both live
    tool classes. Written once so the bedroom and the chat cannot drift."""
    b = b or {}
    action = (b.get("action") or "report").strip().lower()
    source = b.get("source") or "voice"
    if action in ("report", "log", "file", "add", "new"):
        return report(b.get("what") or b.get("text") or "",
                      area=b.get("area") or "", severity=b.get("severity") or "",
                      source=source, heard=b.get("heard") or "",
                      said=b.get("said") or "",
                      happened_at=b.get("happened_at"))
    if action in ("list", "open", "bugs", "show"):
        return listing(status=b.get("status") or "open", area=b.get("area") or "",
                       limit=int(b.get("limit") or 20),
                       query=b.get("query") or b.get("text") or "")
    if action in ("get", "detail", "one"):
        return get(b.get("id") or b.get("text") or "",
                   with_records=bool(b.get("records")))
    if action in ("note", "comment"):
        return note(b.get("id") or "", b.get("text") or b.get("what") or "",
                    source=source)
    if action in ("resolve", "fixed", "fix", "close", "wontfix", "reopen"):
        status = {"fixed": "fixed", "fix": "fixed", "wontfix": "wontfix",
                  "reopen": "open"}.get(action) or b.get("status") or "fixed"
        return resolve(b.get("id") or "", status=status,
                       fix=b.get("fix") or b.get("text") or "", source=source)
    return {"ok": False, "why": f"I cannot {action!r} a bug",
            "the_real_ones": ["report", "list", "get", "note", "resolve"]}
