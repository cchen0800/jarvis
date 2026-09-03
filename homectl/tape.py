"""The last few minutes of the room, on disk, so a bug has audio under it.

Chris, 2026-09-02, asked for the rolling buffer rather than a clip taken at
the moment he complains: "rolling buffer, so the audio before I complain is
there too". That is the right shape, because of when the complaint arrives.
By the time he says "log a bug, you didn't hear me", the thing worth hearing
is already thirty seconds in the past. A recorder that starts when he asks
records the silence after the failure.

So this keeps a rolling tape and throws away everything older than the
window. Nothing is archived, nothing accumulates: at any moment there are the
last two minutes of the bedroom and nothing else. `bugs.py` cuts a clip out of
it when a bug is filed, and that clip is the only audio that outlives the
window.

**It has to be free.** It runs inside the audio callback, in the same process
as the wake model and the speaker, so it may not allocate much, may not block
and may never raise. The whole cost is one `write()` per second of 32 KB, to
a file kept open, with no fsync. Chunks land in a small list and are flushed
on a wall-clock tick; a segment is closed and a stale one deleted on rotation.
Every public call is wrapped, and a failure turns the tape off for the rest
of the process rather than taking the ears down with it: a bug report is worth
less than hearing him.

**It records only when Jarvis is listening.** `ears.on_chunk` taps it after
the standby check, so the switch that turns him off turns the tape off too.
`room_audio` in settings turns it off on its own, with him still listening.

Headerless int16 mono at 16 kHz, one segment file per ten seconds, named for
the millisecond it started. `index.jsonl` says how many samples each segment
holds and what its loudest sample was, so "the microphone was sending pure
zeros" is readable without opening a single WAV -- which is the failure that
looks exactly like a quiet room, and the reason `peak` is here at all.

Lives in `var/tape/`, which is gitignored and machine-local: this is the room's
audio and it does not sync, does not deploy and does not leave the Mini.
"""
from __future__ import annotations

import json
import threading
import time
import wave
from pathlib import Path

import numpy as np

from . import config

RATE = 16000
SEGMENT_S = 10.0               # one file per ten seconds of room
FLUSH_S = 1.0                  # ...written a second at a time
KEEP_S = 120.0                 # the whole tape: two minutes, then it is gone
# What a clip carries when a bug is filed. Before, because the failure is
# already in the past by the time he complains about it.
CLIP_BEFORE_S = 45.0
CLIP_AFTER_S = 0.0
MAX_CLIP_S = 120.0
# A clip this much shorter than asked for is a segment boundary, not a fact
# about the tape. Anything more is worth telling him.
SHORT_ENOUGH_S = 1.0

DIR = config.APP_DIR / "var" / "tape"
INDEX = DIR / "index.jsonl"

_LOCK = threading.Lock()
_pending: list = []            # chunks not yet written
_pending_n = 0                 # samples in _pending
_file = None                   # the open segment
_seg_at = 0.0                  # when it started, wall clock
_seg_n = 0                     # samples written to it
_flushed_at = 0.0
_peak_seen = 0.0               # loudest sample in the open segment
_broken = ""                   # set once, and the tape stays off


def on() -> bool:
    """Off means off: no file is opened and no chunk is kept."""
    if _broken:
        return False
    try:
        from . import settings
        return bool(settings.get("room_audio"))
    except Exception:
        return True            # a missing setting must not silence the tape


def _seg_path(at: float) -> Path:
    return DIR / f"seg-{int(at * 1000)}.raw"


def _free_seg_path(at: float) -> tuple[Path, float]:
    """A segment path nothing is using, and the stamp that goes with it.

    The name carries the millisecond the segment started, which collides:
    two segments can open inside the same millisecond when a stalled
    microphone catches up in a burst, and `open("wb")` then TRUNCATES the
    earlier one. That is silent loss of the audio this whole module exists
    to keep, and it showed up as a tape holding under two seconds of a
    six-second room. A clock stepped backwards by NTP does the same thing.
    So the stamp walks forward a millisecond at a time until the name is
    free. In the room segments are ten seconds apart and this never loops.
    """
    stamp = at
    for _ in range(2000):
        path = _seg_path(stamp)
        if not path.exists():
            return path, stamp
        stamp += 0.001
    return _seg_path(stamp), stamp


def _index(row: dict) -> None:
    with INDEX.open("a") as f:
        f.write(json.dumps(row) + "\n")


def _segments() -> list[dict]:
    """Every segment still on disk, oldest first, with what the index knows.

    The index is the record, the files are the audio, and they disagree after
    a crash: a segment closed but never indexed, or indexed and then pruned.
    The files win, because they are the thing that can be played.
    """
    def _stamp(path: Path) -> int:
        try:
            return int(path.stem.split("-", 1)[1])
        except Exception:
            return 0

    try:
        # By the stamp, not the string: the filename is only digits today,
        # and ordering the tape wrong would splice a clip out of order.
        files = sorted(DIR.glob("seg-*.raw"), key=_stamp)
    except Exception:
        return []
    known = {}
    try:
        for line in INDEX.read_text().splitlines()[-400:]:
            try:
                row = json.loads(line)
            except Exception:
                continue
            known[row.get("file")] = row
    except Exception:
        pass
    out = []
    for path in files:
        try:
            at = int(path.stem.split("-", 1)[1]) / 1000.0
            size = path.stat().st_size
        except Exception:
            continue
        row = dict(known.get(path.name) or {})
        row.update({"file": path.name, "at": at, "samples": size // 2,
                    "path": str(path)})
        out.append(row)
    return out


def _prune(now: float) -> None:
    """Drop the oldest segments until the tape is back under the window.

    Counted in SAMPLES, not in wall clock. The two are the same while the
    microphone delivers in real time and they come apart the moment it does
    not: a stalled input that catches up in a burst wrote eight seconds of
    audio into one wall-clock second, and a tape measured by the clock then
    holds far more room than it is allowed to. The samples are what is on
    disk, so the samples are what the cap is about.
    """
    segs = _segments()
    total = sum(s["samples"] for s in segs)
    cap = int(KEEP_S * RATE)
    for seg in segs:                        # oldest first
        if total <= cap:
            break
        try:
            Path(seg["path"]).unlink(missing_ok=True)
            total -= seg["samples"]
        except Exception:
            break


def _close(now: float) -> None:
    global _file, _seg_n, _seg_at
    if _file is None:
        return
    try:
        _file.close()
    except Exception:
        pass
    try:
        _index({"file": _seg_path(_seg_at).name, "at": _seg_at,
                "samples": _seg_n, "closed_at": now,
                "peak": _peak_seen, "wrote_s": round(_seg_n / RATE, 2)})
    except Exception:
        pass
    _file, _seg_n, _seg_at = None, 0, 0.0


def feed(chunk) -> None:
    """One chunk of microphone, from the audio callback. Never raises.

    Called about twelve times a second. Everything expensive waits for the
    flush tick, so the common path is a list append and an integer add.
    """
    global _pending, _pending_n, _flushed_at, _peak_seen, _broken
    if _broken:
        return
    try:
        if not on():
            if _file is not None:
                with _LOCK:
                    _close(time.time())
                    _pending, _pending_n = [], 0
            return
        now = time.time()
        with _LOCK:
            _pending.append(np.asarray(chunk, dtype=np.int16))
            _pending_n += len(chunk)
            if now - _flushed_at < FLUSH_S:
                return
            _flush(now)
    except Exception as e:
        # The ears matter more than the tape. Off for the life of the
        # process, with the reason readable in the bug report that misses it.
        _broken = f"{type(e).__name__}: {e}"
        try:
            with _LOCK:
                _close(time.time())
        except Exception:
            pass


def _flush(now: float) -> None:
    """Write what is pending. Holds _LOCK."""
    global _pending, _pending_n, _file, _seg_at, _seg_n, _flushed_at, _peak_seen
    _flushed_at = now
    if not _pending:
        return
    block = np.concatenate(_pending)
    _pending, _pending_n = [], 0
    # The segment's start is the wall clock of its FIRST sample, so the clock
    # is set back by what is already in hand rather than at the flush.
    start = now - len(block) / RATE
    if _file is not None and _seg_n >= SEGMENT_S * RATE:
        _close(now)
        _prune(now)
    if _file is None:
        DIR.mkdir(parents=True, exist_ok=True)
        path, _seg_at = _free_seg_path(start)
        _seg_n = 0
        _peak_seen = 0.0
        _file = path.open("wb")
    _file.write(block.tobytes())
    _file.flush()
    _seg_n += len(block)
    if block.size:
        _peak_seen = max(_peak_seen, float(np.abs(block).max()) / 32768.0)


def status() -> dict:
    """What the tape holds right now, for /room and the bug report."""
    if _broken:
        return {"ok": False, "why": f"the tape stopped: {_broken}"}
    if not on():
        return {"ok": False, "why": "room audio is off in settings"}
    segs = _segments()
    if not segs:
        return {"ok": True, "seconds": 0.0, "segments": 0,
                "why": "nothing recorded yet (the ears are elsewhere)"}
    now = time.time()
    held = sum(s["samples"] for s in segs) / RATE
    return {"ok": True, "seconds": round(held, 1), "segments": len(segs),
            "oldest_s_ago": round(now - segs[0]["at"], 1),
            "keep_s": KEEP_S,
            "peak": max((s.get("peak") or 0.0) for s in segs)}


# --------------------------------------------------------------------------
# cutting a clip out of it

def clip(dest: Path, at: float | None = None, before_s: float = CLIP_BEFORE_S,
         after_s: float = CLIP_AFTER_S) -> dict:
    """The last `before_s` seconds of room, as a WAV at `dest`.

    Counted BACKWARDS FROM THE END OF THE TAPE, not from a wall clock.

    The first version mapped a timestamp onto a segment through its start
    stamp and the sample rate, and cut the wrong seconds the moment the two
    disagreed: asked for the last three seconds of an eight-second tape it
    returned the first eighty milliseconds. In the room that disagreement is
    normal, because a stalled microphone catches up in a burst and a flush is
    late under load. Cutting from the wrong place is worse than having no
    audio at all: he would hear the wrong half minute and draw a conclusion
    from it.

    So the end of the tape is the anchor. What he asked for is "the room just
    before I complained", the complaint is now, and the newest sample IS now.
    That holds however far the stamps have drifted. `ends_s_before` reports
    the drift instead of hiding it, and `after_s` is accepted only to say it
    could not be honoured: there is no audio from the future on a tape.
    """
    at = at or time.time()
    if _broken:
        return {"ok": False, "why": f"the tape stopped: {_broken}"}
    if not on():
        return {"ok": False, "why": "room audio is off in settings"}
    try:
        with _LOCK:
            _flush(time.time())      # his complaint is still in the buffer
    except Exception:
        pass
    segs = _segments()
    if not segs or not any(s["samples"] for s in segs):
        return {"ok": False, "why": "the tape is empty: nothing is listening "
                                    "on this machine (BurseStage owns the "
                                    "laptop microphone, ears.py the Mini)"}
    want = int(max(0.0, min(before_s, MAX_CLIP_S)) * RATE)
    if want <= 0:
        return {"ok": False, "why": "a clip of no seconds was asked for"}

    # Walk backwards, newest segment first, taking the tail of each until the
    # ask is met or the tape runs out.
    taken: list = []                 # (segment, first_sample, count)
    left = want
    for seg in reversed(segs):
        if left <= 0:
            break
        n = min(seg["samples"], left)
        if n <= 0:
            continue
        taken.append((seg, seg["samples"] - n, n))
        left -= n
    taken.reverse()

    parts, gaps, prev_end = [], [], None
    for seg, first, count in taken:
        try:
            with Path(seg["path"]).open("rb") as f:
                f.seek(first * 2)
                raw = f.read(count * 2)
        except Exception:
            continue
        if not raw:
            continue
        if prev_end is not None and seg["at"] - prev_end > 0.25:
            # A hole: the ears restarted, or a segment was pruned mid-read.
            # Named, because a clip that jumps is otherwise a bug report that
            # reads as Jarvis losing time.
            gaps.append({"seconds": round(seg["at"] - prev_end, 2)})
        parts.append(raw)
        prev_end = seg["at"] + seg["samples"] / RATE
    if not parts:
        return {"ok": False, "why": "the tape's segments could not be read"}

    body = b"".join(parts)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(dest), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(body)
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {e}"}

    pcm = np.frombuffer(body, dtype=np.int16)
    peak = float(np.abs(pcm).max()) / 32768.0 if pcm.size else 0.0
    newest = segs[-1]["at"] + segs[-1]["samples"] / RATE
    out = {"ok": True, "path": dest.name, "seconds": round(len(pcm) / RATE, 2),
           "asked_for_s": round(want / RATE, 1),
           "ends_s_before": round(max(0.0, at - newest), 1),
           "bytes": dest.stat().st_size, "peak": round(peak, 4)}
    if left / RATE > SHORT_ENOUGH_S:
        # Only a shortfall he would notice. A segment boundary and the chunk
        # size mean the tape never holds an exact number of seconds, and
        # flagging a tenth of a second as a short tape is noise on every
        # single report.
        out["short_by_s"] = round(left / RATE, 1)
        out["why"] = (f"the tape only held {out['seconds']}s of the "
                      f"{out['asked_for_s']}s asked for")
    if after_s > 0:
        out["after_s"] = 0.0
        out["no_after"] = "a tape has no audio from after the moment"
    if gaps:
        out["gaps"] = gaps
    if out["ends_s_before"] > 5:
        out["stale"] = True
        out["why"] = (f"the newest audio on the tape is "
                      f"{out['ends_s_before']}s old, so the microphone had "
                      "already stopped delivering before this was filed")
    if peak < 0.001:
        # The failure that looks exactly like a quiet room. A mic can report
        # healthy and send pure zeros, and this is the one place it shows.
        out["silent"] = True
        out["why"] = ("the microphone sent near-silence for this whole "
                      "window, which is a dead input, not a quiet room")
    return out
