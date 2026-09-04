"""Who is talking, and what Jarvis has learned about them.

Three jobs, all of them serving one rule: Jarvis answers the person who called
him, and stays out of everything else the room says.

1. **Telling voices apart.** Every captured utterance becomes a small
   fingerprint. Two fingerprints from the same throat sit close together; two
   people sit apart. That is enough to answer the only question the room
   actually asks: is more than one person talking right now? When the answer
   is yes the addressing rules tighten, and Jarvis needs his name before he
   says anything at all.

   Be honest about what this is. It is a cepstral fingerprint, not a
   speaker-verification network: one microphone, one room, short utterances.
   It separates two adults in a bedroom reliably and it will confuse a cold
   with a whisper. Every threshold is set so the failure mode is "a voice I
   do not know", which makes Jarvis quieter, never chattier.

2. **Learning a voice over time.** A confident match nudges that speaker's
   centroid toward the new utterance, so the fingerprint tracks Chris rather
   than the one afternoon he enrolled. The voice with the most turns is
   presumed to be Chris until something names it otherwise.

3. **Keeping wake clips.** `openwakeword` trains a custom verifier from clips
   that already fire the base model, which is the "learn my voice" Siri does.
   Nothing in this repo used to write audio to disk, so there was no training
   set to train it on. Every wake now leaves its clip in var/wake_clips/, and
   tools/train_verifier.py turns a folder of them into that second gate.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import wave

import numpy as np

from . import config

FILE = config.APP_DIR / "var" / "voices.json"
CLIP_DIR = config.APP_DIR / "var" / "wake_clips"

RATE = 16000
# A fingerprint needs real speech in it. Below this there is not enough voiced
# audio to say anything, and a guess here is worse than "I do not know".
MIN_VOICED_S = 0.45
# Cosine similarity between fingerprints. Above MATCH it is the same person;
# below NEW_BELOW it is someone else. In between is deliberately nobody: the
# utterance still counts as a voice in the room, but it never moves a
# centroid, because a half-match poisons one faster than anything else.
MATCH = 0.80
NEW_BELOW = 0.72
# How far a matched utterance moves the centroid. Low, so one shouted sentence
# cannot redefine a voice.
LEARN_RATE = 0.12
# How long a voice counts as still being in the room.
PRESENT_S = 120.0
# How many utterances a voice needs before it counts as a second PERSON.
#
# One is a cough, a passing car, or Chris shouting his own name in a way the
# fingerprint did not recognise as him. He was split into three voices in two
# minutes that way, the room read as crowded, and Jarvis answered "there are
# other people in the room, so I am staying out of it" to the only person in
# it. Two people in a room are having a conversation, and a conversation is
# more than one sentence.
CROWD_UTTERANCES = 2
RECENT_KEEP = 60
NOTES_KEEP = 24
CLIPS_KEEP = 400

_lock = threading.RLock()
_cache: dict | None = None
_mtime = -1.0


# ------------------------------------------------------------- the fingerprint

def _mel_filters(n_mels: int, n_fft: int, rate: int) -> np.ndarray:
    """A mel filterbank, built here so this module needs only numpy.

    librosa is in requirements and would do this in one call, but it drags
    numba in behind it, and this runs inside the ears process where an extra
    second of import is a second of deafness after every restart.
    """
    def to_mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def to_hz(m):
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)

    edges = to_hz(np.linspace(to_mel(50.0), to_mel(rate / 2.0), n_mels + 2))
    bins = np.floor((n_fft + 1) * edges / rate).astype(int)
    bank = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
    for m in range(n_mels):
        left, centre, right = bins[m], bins[m + 1], bins[m + 2]
        if centre == left:
            centre = left + 1
        if right <= centre:
            right = centre + 1
        for k in range(left, min(centre, bank.shape[1])):
            bank[m, k] = (k - left) / (centre - left)
        for k in range(centre, min(right, bank.shape[1])):
            bank[m, k] = (right - k) / (right - centre)
    return bank


N_FFT = 512           # 32 ms at 16 kHz
HOP = 160             # 10 ms
N_MELS = 40
N_CEPS = 13
_BANK = _mel_filters(N_MELS, N_FFT, RATE)
_WINDOW = np.hamming(N_FFT).astype(np.float32)
# The DCT-II matrix, precomputed. Coefficient 0 is loudness and is dropped, so
# the fingerprint does not change when someone leans closer to the microphone.
_DCT = np.array([[np.cos(np.pi * k * (2 * n + 1) / (2 * N_MELS))
                  for n in range(N_MELS)] for k in range(N_CEPS)],
                dtype=np.float32)


def embed(pcm: np.ndarray) -> np.ndarray | None:
    """A unit-length fingerprint of one voice, or None if there is not enough
    speech in the audio to make an honest one."""
    if pcm is None or len(pcm) < int(0.3 * RATE):
        return None
    audio = pcm.astype(np.float32) / 32768.0
    frames = 1 + (len(audio) - N_FFT) // HOP
    if frames < 20:
        return None
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(frames)[:, None]
    block = audio[idx] * _WINDOW
    power = np.abs(np.fft.rfft(block, n=N_FFT)) ** 2
    energy = power.sum(axis=1)
    # Keep every frame within 30 dB of the loudest and drop the rest. Room
    # tone between words carries the room's fingerprint, not the speaker's.
    #
    # Deliberately a distance from the peak rather than a distance from the
    # median: a steadily-voiced stretch has almost no spread, so a median rule
    # threw away every frame of it and the fingerprint came back empty.
    if not np.any(energy > 0):
        return None
    keep = energy > max(energy.max() * 1e-3, 1e-9)
    if keep.sum() < MIN_VOICED_S * RATE / HOP:
        return None
    mel = np.log(power[keep] @ _BANK.T + 1e-10)
    ceps = mel @ _DCT.T
    vec = np.concatenate([ceps.mean(axis=0), ceps.std(axis=0)])
    norm = float(np.linalg.norm(vec))
    if not np.isfinite(norm) or norm < 1e-6:
        return None
    return (vec / norm).astype(np.float32)


def similarity(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    if a.shape != b.shape:
        return 0.0
    return float(np.dot(a, b))


# ------------------------------------------------------------------- the store

def _blank() -> dict:
    return {"speakers": {}, "recent": [], "next": 1}


def _load() -> dict:
    global _cache, _mtime
    with _lock:
        try:
            mtime = FILE.stat().st_mtime
        except OSError:
            if _cache is None:
                _cache = _blank()
            return _cache
        if mtime != _mtime or _cache is None:
            try:
                row = json.loads(FILE.read_text())
                row.setdefault("speakers", {})
                row.setdefault("recent", [])
                row.setdefault("next", len(row["speakers"]) + 1)
                _cache, _mtime = row, mtime
            except Exception:
                _cache = _blank()
        return _cache


def _save(row: dict) -> None:
    global _cache, _mtime
    with _lock:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(FILE.parent), suffix=".tmp")
        with os.fdopen(fd, "w") as fh:
            json.dump(row, fh)
        os.replace(tmp, FILE)
        _cache, _mtime = row, -1.0


# --------------------------------------------------------------- who is there

def identify(vec) -> tuple[str, float]:
    """Best match for a fingerprint. Returns ("", 0.0) when nothing is close."""
    if vec is None:
        return "", 0.0
    row = _load()
    best, score = "", 0.0
    for sid, sp in row["speakers"].items():
        sim = similarity(vec, sp.get("centroid") or [])
        if sim > score:
            best, score = sid, sim
    return best, score


def observe(pcm: np.ndarray, text: str = "", enrol: bool = True,
            background: bool = False) -> dict:
    """Fold one heard utterance into what Jarvis knows about the room.

    Returns {"speaker": id or "", "name": str, "score": float, "new": bool}.
    An empty speaker id means the audio was too short or too quiet to judge,
    which is different from a voice nobody recognises: the first says nothing
    about the room, the second says there is someone new in it.

    `enrol` is permission to CHANGE the roster, and room audio does not get
    it. Two things it therefore may not do. It may not mint a person: a
    captured utterance is somebody saying something, while overheard audio is
    a fragment of a room, and Chris shouting picked up eleven fragments that
    became a second resident. And it may not teach one either, which is the
    harder lesson: a fragment that half-matches still drags the centroid
    towards itself, so an existing voice slowly turns into whatever the room
    keeps making, and then attracts more of it. Three voices in this house had
    hundreds of turns between them and almost no words. That is what a voice
    looks like after months of being taught by a television.

    `background` says the room is playing something. A voice that cannot be
    placed while a television is on tells you nothing about who is in the
    room, so it is not written down at all. Without this the television is
    permanently a second person: every unplaceable fragment counted as a
    stranger, the room read as crowded, and Chris's reply window collapsed
    from twelve seconds to two and a half for as long as anything was on.
    """
    vec = embed(pcm)
    if vec is None:
        return {"speaker": "", "name": "", "score": 0.0, "new": False,
                "reason": "not enough voice in it"}
    with _lock:
        row = _load()
        sid, score = identify(vec)
        created = False
        if score >= MATCH:
            sp = row["speakers"][sid]
            if enrol:
                centre = np.asarray(sp["centroid"], dtype=np.float32)
                moved = (1 - LEARN_RATE) * centre + LEARN_RATE * vec
                moved = moved / max(float(np.linalg.norm(moved)), 1e-6)
                sp["centroid"] = [round(float(x), 5) for x in moved]
                # Turns are sentences somebody said TO Jarvis. Counting
                # overheard fragments here made the number meaningless: one
                # voice reached three hundred turns on a hundred words, so
                # nothing downstream could tell a person from a noise.
                sp["turns"] = int(sp.get("turns", 0)) + 1
            sp["last"] = time.time()
        elif score < NEW_BELOW and enrol:
            sid = f"v{row['next']}"
            row["next"] += 1
            created = True
            row["speakers"][sid] = {
                "name": "", "centroid": [round(float(x), 5) for x in vec],
                "turns": 1, "first": time.time(), "last": time.time(),
                "notes": [], "words": 0}
        else:
            # Close enough to be somebody and not close enough to say who, or
            # nobody at all and not allowed to say so. Either way the voice
            # counts as present without moving any centroid.
            sid = ""
        if sid:
            sp = row["speakers"][sid]
            sp["words"] = int(sp.get("words", 0)) + len(text.split())
            sp["last"] = time.time()
        if background and not sid:
            # Something is playing and this voice could not be placed. That is
            # the television, and a television is not a person in the room.
            _save(row)
            return {"speaker": "", "name": "", "score": round(score, 3),
                    "new": False, "reason": "unplaceable over the room's noise"}
        row["recent"].append({"sid": sid, "at": time.time(),
                              "score": round(score, 3)})
        row["recent"] = row["recent"][-RECENT_KEEP:]
        _save(row)
    return {"speaker": sid, "name": name_of(sid), "score": round(score, 3),
            "new": created}


def present(window_s: float = PRESENT_S) -> list[str]:
    """Every distinct voice heard inside the window, newest first.

    An unrecognised voice counts once, under "": one stranger and one stranger
    talking twice are the same fact for the rule that reads this.
    """
    cutoff = time.time() - window_s
    seen: list[str] = []
    for row in reversed(_load()["recent"]):
        if row["at"] < cutoff:
            break
        if row["sid"] not in seen:
            seen.append(row["sid"])
    return seen


def talkers(window_s: float = PRESENT_S) -> list[str]:
    """Voices that have actually been talking in the window, newest first.

    Deliberately not `present`. A voice heard once is in the room; it is not
    yet a person Jarvis has to work around, and treating it as one is how a
    stray sound gags him.
    """
    cutoff = time.time() - window_s
    counts: dict[str, int] = {}
    order: list[str] = []
    for row in reversed(_load()["recent"]):
        if row["at"] < cutoff:
            break
        sid = row["sid"]
        if sid not in counts:
            counts[sid], _ = 0, order.append(sid)
        counts[sid] += 1
    return [sid for sid in order if counts[sid] >= CROWD_UTTERANCES]


def crowded(window_s: float = PRESENT_S) -> bool:
    """True when more than one voice has been talking lately.

    This is the whole point of the module. Two people in a room are having a
    conversation with each other, and Jarvis is not in it unless he is named.
    """
    return len(talkers(window_s)) > 1


def primary() -> str:
    """The voice presumed to be Chris: named, or else the one that talks most.

    He lives here and nobody else says a fraction as much, so turn count is a
    better answer than an enrolment ritual he would have to remember to do.
    """
    row = _load()
    named = [sid for sid, sp in row["speakers"].items()
             if (sp.get("name") or "").lower() == "chris"]
    if named:
        return named[0]
    if not row["speakers"]:
        return ""
    return max(row["speakers"].items(), key=lambda kv: kv[1].get("turns", 0))[0]


def chris_voice() -> str:
    """The explicitly named Chris voice, for authorization boundaries.

    `primary()` deliberately guesses the resident from turn counts so casual
    conversation can feel natural before naming. Money may not rest on that
    guess: no voice explicitly named Chris means no voice authorization.
    """
    row = _load()
    return next((sid for sid, sp in row["speakers"].items()
                 if (sp.get("name") or "").strip().lower() == "chris"), "")


def name_of(sid: str) -> str:
    if not sid:
        return ""
    sp = _load()["speakers"].get(sid) or {}
    if sp.get("name"):
        return sp["name"]
    return "Chris" if sid == primary() else ""


def label(sid: str, name: str) -> dict:
    """Put a name to a voice. The phone panel does this; so can Jarvis."""
    with _lock:
        row = _load()
        if sid not in row["speakers"]:
            raise ValueError(f"no voice called {sid}")
        row["speakers"][sid]["name"] = str(name).strip()[:40]
        _save(row)
    return roster()


def note(sid: str, text: str) -> dict:
    """Something learned about how this person talks or what they want.

    Facts about Chris's life belong in the journal; this is only the shape of
    the person in the room, which is what makes the next reply sound like it
    is aimed at them.
    """
    text = " ".join(str(text).split())[:200]
    if not text or not sid:
        return {"ok": False, "reason": "nothing to note"}
    with _lock:
        row = _load()
        sp = row["speakers"].get(sid)
        if sp is None:
            return {"ok": False, "reason": "unknown voice"}
        notes = [n for n in sp.get("notes", []) if n.get("text") != text]
        notes.append({"text": text, "at": time.time()})
        sp["notes"] = notes[-NOTES_KEEP:]
        _save(row)
    return {"ok": True, "speaker": sid, "note": text}


def profile(sid: str) -> dict:
    sp = dict(_load()["speakers"].get(sid) or {})
    sp.pop("centroid", None)
    sp["id"] = sid
    sp["name"] = name_of(sid)
    return sp


def roster() -> dict:
    """Everything known, without the vectors. This is what the panel shows."""
    row = _load()
    out = []
    for sid in sorted(row["speakers"], key=lambda s: -row["speakers"][s].get(
            "turns", 0)):
        out.append(profile(sid))
    return {"speakers": out, "present": present(), "crowded": crowded(),
            "primary": primary()}


def context_line() -> str:
    """One sentence for the live model about who it is talking to."""
    here = present(60.0)
    talking = talkers(60.0)
    if len(talking) > 1:
        who = ", ".join(n for n in (name_of(s) for s in talking) if n)
        who = f"{who} and at least one other voice" if who else "several voices"
        # He is only ever asked for this line because his name was just said.
        # Telling him to stay silent until someone says his name is therefore
        # a contradiction, and he resolved it the wrong way: he refused the
        # person who called him and explained why.
        return (f"There is more than one person in the room right now ({who})."
                " You were called by name, so this conversation is yours."
                " Answer the person who called you, and stay out of anything"
                " else the room says.")
    sid = here[0] if here else ""
    if not sid:
        return ("The voice in the room is not one you recognise. Be brief and "
                "do not assume it is Chris.") if here else ""
    sp = profile(sid)
    line = f"You are talking to {sp['name'] or 'someone you have heard before'}."
    notes = "; ".join(n["text"] for n in (sp.get("notes") or [])[-4:])
    return line + (f" What you have learned about them: {notes}" if notes else "")


def forget(sid: str) -> dict:
    with _lock:
        row = _load()
        row["speakers"].pop(sid, None)
        row["recent"] = [r for r in row["recent"] if r["sid"] != sid]
        _save(row)
    return roster()


# ------------------------------------------------------------ the wake clips

def save_clip(pcm: np.ndarray, kind: str = "wake", speaker: str = "") -> str:
    """Keep the audio that fired the wake word, for training a verifier later.

    Cheap: 1.5 s of 16 kHz mono is 48 KB, and the folder is capped. Without
    this there is no way to teach the wake word Chris's voice specifically,
    which is the only real fix for a room that false-triggers.
    """
    try:
        CLIP_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{kind}-{int(time.time() * 1000)}{('-' + speaker) if speaker else ''}.wav"
        path = CLIP_DIR / name
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.astype(np.int16).tobytes())
        clips = sorted(CLIP_DIR.glob("*.wav"))
        for old in clips[:-CLIPS_KEEP]:
            old.unlink(missing_ok=True)
        return str(path)
    except Exception:
        return ""


def clips() -> dict:
    try:
        files = sorted(CLIP_DIR.glob("*.wav"))
    except Exception:
        files = []
    return {"count": len(files), "dir": str(CLIP_DIR),
            "newest": files[-1].name if files else ""}
