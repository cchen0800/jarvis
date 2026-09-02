#!/usr/bin/env python3
"""Talk to Jarvis out loud from this Mac, and grade how he behaves, not what he claims.

`tools/e2e.py` proves the pieces connect. `tools/exam.py` proves his words
match the room. Neither one hears him, and neither one can put a second sound
in the room. This harness does both, and it grades the things Chris actually
complains about:

    hearing         his name wakes him, a one-breath command lands
    discrimination  his own voice out of the speaker never wakes him; a
                    narrator on the TV never wakes him or gets answered
    false positives the TV keeps talking after an answer and he does NOT take
                    it for Chris; a command spoken over the TV comes through
                    without the TV's words in it
    barge-in        "jarvis" over his own sentence stops him inside a second,
                    and the next words are taken as the command
    the talk budget a command gets an acknowledgement or nothing, never a
                    conversation; a question gets one sentence; anything
                    long goes on the stage
    the stage       "show me" puts it on the screen with one short line

Two ways in, same scenarios, same grading:

    --via speaker   (default) plays the words out of THIS Mac's speaker and
                    streams THIS Mac's microphone into the ear. Real acoustics:
                    the wake model, the transcriber, the speaking gate, the
                    barge-in and the echo path are all exercised by air.
    --via socket    streams the same audio straight down the ear's websocket,
                    mixing the TV narrator in at a chosen level. No room, so it
                    is repeatable to the sample. Use it to reproduce a miss.

The harness joins the ear as `qa-room`: a client whose id starts with `qa-`
is never voice-fingerprinted and never contributes wake clips, so a run
cannot enrol a synthetic voice as a resident. It declares itself the room, so
answers come out loud on this Mac's speaker, which is what makes the echo and
barge-in scenarios real.

    tools/acoustic_e2e.py                    every scenario, the laptop as the room
    tools/acoustic_e2e.py --via socket       no acoustics, free of the room
    tools/acoustic_e2e.py --only barge,tv    families or names, in file order
    tools/acoustic_e2e.py --list             what would run
    tools/acoustic_e2e.py --host mac-chen-de-marco-mini --room-ok
                                             the laptop as a speaker beside the
                                             Mini's microphone (the TV is shared;
                                             ask Chris first, every time)

Every run writes `var/acoustic/<stamp>/report.md` and `report.json`, one JSON
per scenario, and the ear's own log for the run. Exit code is the number of
scenarios that failed a mechanical check; the budget numbers are printed for a
person to read.

Needs the room server up (`./dev.sh`). Starts a local `ears.py` itself when
nothing is listening on :18132 and stops it afterwards.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import eyes                                            # noqa: E402
from mouth import CHUNK, RATE, REAL_TIME, synthesize   # noqa: E402

EARS_PORT = 18132
DEVICE_ID = "qa-room"          # the `qa-` prefix is what keeps the roster clean
# The microphones this Mac may have, best first. The built-in one is
# hardware-disconnected when the lid is closed and hands back perfect zeros,
# so the room picks the first one that actually delivers sound.
IN_DEVICES = [d for d in os.environ.get(
    "QA_MIC", "MacBook Air Microphone,StreamCam,C920").split(",") if d]
OUT_DEVICE = os.environ.get("QA_SPEAKER", "MacBook Air Speakers")
TV_VOICE = "Daniel"            # the narrator; a different voice from the asker
ROOM_TONE_DBFS = -52.0         # a room with someone in it, never digital zeros


# ------------------------------------------------------------ the TV scripts
#
# What the television says. Three of them, because three different faults
# hide behind "background audio gets picked up":
#   neutral   ordinary narration. Must never wake him, never be answered, and
#             never leak words into a command spoken over it.
#   name      the same, with his name in it as a character. The wake model
#             fires on the word; only the voice verifier can tell the
#             narrator from Chris. Measured, not assumed.
#   commands  "turn off the lights", "play some music", "go home" with no name.
#             The transcript second opinion accepts a mangled name plus a
#             command word, so this is the path a documentary could walk in.
TV_SCRIPTS = {
    "neutral": (
        "The river begins high in the mountains, where snow melts slowly "
        "through the spring. By early summer it has carved a wide valley, and "
        "the towns along its banks have grown used to its moods. Farmers here "
        "measure the year by the water. A wet season fills the canals and the "
        "orchards come in early. A dry one means long afternoons watching the "
        "sky. The old bridge at the center of town was rebuilt twice, once "
        "after a flood and once after a fire, and each time the stones were "
        "pulled from the same quarry three miles upstream. Visitors tend to "
        "arrive in autumn, when the hills change color and the market stalls "
        "fill with apples, walnuts and jars of dark honey."),
    "name": (
        "In the film, the billionaire builds a suit of armor in his basement "
        "workshop, and he is never alone while he does it. His assistant, "
        "Jarvis, runs the house: the doors, the windows, the coffee. When he "
        "crashes the first prototype into a piano, Jarvis is the one who "
        "reads him the flight data. Later, when the suit is finished, Jarvis "
        "reminds him that he has not slept in two days. The joke of the "
        "character is that the machine has better manners than the man."),
    "commands": (
        "The instructions on the box were simple. Turn off the lights before "
        "you begin, because the film reacts to bright light within seconds. "
        "Play some music if it helps you relax, the manual suggested, and "
        "then go home and wait a day before opening the tray. Set a timer for "
        "twelve minutes and do not touch the lid. Turn on the red lamp only "
        "once the chemicals have settled. Most beginners ruin their first "
        "roll by opening the door too early, so the guide repeats itself: "
        "turn off the lights, wait, and trust the clock."),
}


# ----------------------------------------------------------------- scenarios
#
# Written as what Chris would notice. `expect` is graded by a machine that
# cannot be talked out of it; everything else lands in the report for a
# person to read. `needs: speaker` marks the ones that are only meaningful
# when sound travels through air.
LONG_ASK = "hey jarvis, tell me the history of skateboarding in five sentences"

SCENARIOS: list[dict] = [
    # -- hearing ---------------------------------------------------------
    {"name": "hearing: his name and nothing else", "family": "hearing",
     "say": "hey jarvis", "listen": 26,
     # "Yes?" or nothing. Nothing is the failure: he heard his name and did
     # not answer, which from the bed is a dead machine.
     "expect": {"woke": True, "wake_under": 4.0, "answered": True,
                "words_max": 3}},
    {"name": "hearing: one breath, lights off", "family": "hearing",
     "kind": "command",
     "setup": {"lights": {"on": True}},
     "say": "hey jarvis, turn off the lights", "listen": 20,
     "expect": {"woke": True, "heard_has": ["light"], "answered": True,
                "answer_under": 8.0, "words_max": 4, "no_question": True,
                "lights": {"Light Bars": {"on": False},
                           "Backlight": {"on": False},
                           "bulb": {"on": False}}}},
    {"name": "hearing: one breath, bars red", "family": "hearing",
     "kind": "command",
     "say": "hey jarvis, make the light bars red", "listen": 20,
     "expect": {"woke": True, "answered": True, "words_max": 4,
                "no_question": True,
                "lights": {"Light Bars": {"on": True, "color": "ff0000"}}}},
    # -- the talk budget ---------------------------------------------------
    {"name": "budget: a command gets an ack, not a chat", "family": "budget",
     "kind": "command",
     "say": "hey jarvis, set a timer for twelve minutes", "listen": 20,
     "expect": {"woke": True, "answered": True, "words_max": 6,
                "no_question": True, "no_offer": True, "timer": True}},
    {"name": "budget: a small question gets one line", "family": "budget",
     "kind": "question",
     "say": "hey jarvis, what time is it", "listen": 20,
     "expect": {"woke": True, "answered": True, "words_max": 12,
                "no_question": True, "no_offer": True}},
    {"name": "budget: a long answer belongs on the stage", "family": "budget",
     "kind": "question",
     "say": LONG_ASK, "listen": 45,
     # Either he keeps it short out loud, or the screen carries it. Forty
     # words read to a room is the wall of speech, whichever way he got there.
     "expect": {"woke": True, "answered": True, "no_offer": True,
                "words_or_stage": 40}},
    # -- the stage -----------------------------------------------------------
    {"name": "stage: show me the weather", "family": "stage", "kind": "show",
     "say": "hey jarvis, show me the weather", "listen": 30,
     "expect": {"woke": True, "stage_has": "weather", "words_max": 14,
                "no_question": True}},
    {"name": "stage: put wikipedia up", "family": "stage", "kind": "show",
     "say": "hey jarvis, put wikipedia on the stage", "listen": 30,
     "expect": {"woke": True, "stage_has": "wikipedia", "words_max": 14,
                "no_question": True}},
    {"name": "stage: close that", "family": "stage", "kind": "command",
     "say": "hey jarvis, close that page", "listen": 20,
     "expect": {"woke": True, "stage_lacks": "wikipedia", "words_max": 5,
                "no_question": True}},
    # -- discrimination: the TV and the speaker are not Chris ------------
    {"name": "echo: his own voice does not wake him", "family": "echo",
     "needs": "speaker", "kind": "question",
     "say": LONG_ASK, "listen": 45,
     "expect": {"woke": True, "answered": True, "own_voice_quiet": True,
                "mic_heard_him": True, "turns_max": 1}},
    {"name": "tv: a narrator does not wake him", "family": "tv",
     "background": {"script": "neutral", "start": 0}, "listen": 34,
     "expect": {"woke": False, "turns_max": 0}},
    {"name": "tv: a narrator who says his name", "family": "tv",
     "background": {"script": "name", "start": 0}, "listen": 34,
     # Expected to fail today: nothing but the voice verifier separates a
     # narrator saying "Jarvis" from Chris saying it. The number to watch is
     # whether he then ANSWERS the television, which is the real cost.
     "expect": {"woke": False, "turns_max": 0}},
    {"name": "tv: a narrator giving commands without the name", "family": "tv",
     "setup": {"lights": {"on": True}},
     "background": {"script": "commands", "start": 0}, "listen": 34,
     "expect": {"woke": False, "turns_max": 0, "lights_unchanged": True}},
    # -- false positives around a real command ----------------------------
    {"name": "over the tv: lights off", "family": "tv", "kind": "command",
     "setup": {"lights": {"on": True}},
     "background": {"script": "neutral", "start": -3.0, "gain_db": -8},
     "say": "hey jarvis, turn off the lights", "listen": 26,
     "expect": {"woke": True, "answered": True, "contamination_max": 0.25,
                "turns_max": 1, "words_max": 6,
                "lights": {"Light Bars": {"on": False}}}},
    {"name": "after the answer: the tv keeps talking", "family": "tv",
     "kind": "question",
     "say": "hey jarvis, what time is it",
     "background": {"script": "neutral", "start": "after_answer",
                    "gain_db": -6},
     "listen": 30,
     # The follow-up window is open for eight seconds after he answers.
     # Whatever the television says in it must not become a second turn.
     "expect": {"woke": True, "answered": True, "turns_max": 1}},
    # -- barge-in -----------------------------------------------------------
    {"name": "barge: his name stops him mid-sentence", "family": "barge",
     "needs": "room", "kind": "question",
     "say": LONG_ASK, "barge": {"after_s": 1.5, "word": "jarvis"},
     "listen": 40,
     "expect": {"woke": True, "answered": True, "barge_stop_under": 1.5,
                "barge_no_resume": True}},
    {"name": "barge: then the next words are the command", "family": "barge",
     "needs": "room", "kind": "command",
     "setup": {"lights": {"on": True}},
     "say": LONG_ASK, "barge": {"after_s": 1.5, "word": "jarvis"},
     "then_say": {"text": "turn off the lights", "after_s": 0.6},
     "listen": 40,
     "expect": {"woke": True, "barge_stop_under": 1.5, "then_answered": True,
                "lights": {"Light Bars": {"on": False}}}},
    # -- exit ------------------------------------------------------------------
    {"name": "exit: never mind ends it in silence", "family": "exit",
     "say": "hey jarvis",
     "then_say": {"text": "never mind", "when": "after_answer", "after_s": 0.4},
     "listen": 22,
     "expect": {"woke": True, "then_quiet": True, "words_max": 3}},
]

WORD_BUDGET = {"command": 4, "show": 14, "question": 40}


# ------------------------------------------------------------------ grading
#
# Pure functions, so tests/ can hold them to account without a microphone.

_STOP = {"the", "a", "an", "and", "of", "to", "in", "is", "it", "on", "off",
         "for", "you", "i", "me", "my", "that", "this", "with", "at", "by",
         "be", "he", "his", "hey", "so", "do", "not", "was", "are", "as",
         "or", "but", "if", "then", "than", "they", "them", "we", "your"}


def norm_words(text: str | None) -> list[str]:
    return re.findall(r"[a-z0-9']+", (text or "").lower())


def words(text: str | None) -> int:
    return len(norm_words(text))


def is_question(text: str | None) -> bool:
    return (text or "").strip().endswith("?")


def sentences(text: str | None) -> list[str]:
    return [s.strip() for s in re.findall(r"[^.!?]+[.!?]*", text or "")
            if s.strip()]


def offers(text: str | None) -> int:
    """How many sentences are only an offer to do more ("want me to...?")."""
    try:
        from homectl import style
        judge = style.is_offer
    except Exception:                       # pragma: no cover
        pat = re.compile(r"^\W*(?:do you want|want me|should i|anything else|"
                         r"let me know|need anything)", re.I)
        judge = lambda s: s.endswith("?") and bool(pat.match(s))  # noqa: E731
    return sum(1 for s in sentences(text) if judge(s))


def contamination(heard: str | None, command: str | None,
                  background: str | None) -> dict:
    """How much of what he heard came from the television, not the command.

    Words that appear in the narration and not in the command, minus the
    little words every sentence shares. The ratio is over everything he heard,
    so a command heard clean scores 0.0 and a transcript that is half
    narration scores about 0.5.
    """
    h = norm_words(heard)
    bg_only = (set(norm_words(background)) - set(norm_words(command))) - _STOP
    hit = [w for w in h if w in bg_only]
    return {"ratio": round(len(hit) / max(1, len(h)), 2), "words": hit,
            "heard_words": len(h)}


def shares_words(a: str | None, b: str | None, floor: float = 0.5) -> bool:
    """Whether transcript `a` is mostly words from `b` (his own answer)."""
    wa = [w for w in norm_words(a) if w not in _STOP]
    wb = set(norm_words(b)) - _STOP
    if len(wa) < 3:
        return False
    return sum(1 for w in wa if w in wb) / len(wa) >= floor


_LOG_PATTERNS = {
    "wakes": re.compile(r"(?<!barge-in )\bwake \((\d\.\d\d)\) at"),
    "wake_by_transcript": re.compile(r"wake (?:command )?by transcript"),
    "barge": re.compile(r"barge-in wake"),
    "stopped": re.compile(r"stopped talking"),
    "near_miss": re.compile(r"near miss \((\d\.\d\d)\)"),
    "named_mid_session": re.compile(r"named mid-session"),
    "dismissed": re.compile(r"\bdismissed\b"),
    "stray": re.compile(r"ignoring stray follow-up"),
    "heard": re.compile(r"heard in [\d.]+s: '(.*?)'"),
    "session_end": re.compile(r"session ended after"),
    "not_ready": re.compile(r"before speech-to-text was ready"),
    "live_connected": re.compile(r"live: connected"),
    "returned_nothing": re.compile(r"the model returned nothing"),
    "mute_timeout": re.compile(r"could not mute the screen"),
}
_STAMP = re.compile(r"^(\d\d):(\d\d):(\d\d) ")


def _secs(line: str) -> float | None:
    m = _STAMP.match(line)
    if not m:
        return None
    h, mi, s = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s
_ROOM_LINE = re.compile(r"room: loudest (-?\d+) dBFS, floor (-?\d+) dBFS, "
                        r"best wake (\d\.\d\d)")


def parse_ears_log(text: str) -> dict:
    """Counts of the lines that matter, out of the ear's own log."""
    out = {k: 0 for k in _LOG_PATTERNS}
    out["wake_scores"] = []
    out["near_miss_scores"] = []
    out["heard_lines"] = []
    out["room_lines"] = []
    out["best_wake"] = 0.0
    out["connect_s"] = None
    wake_at = None
    for line in text.splitlines():
        for key, pat in _LOG_PATTERNS.items():
            m = pat.search(line)
            if not m:
                continue
            out[key] += 1
            if key == "wakes" and wake_at is None:
                wake_at = _secs(line)
            if key == "live_connected" and wake_at is not None \
                    and out["connect_s"] is None and _secs(line) is not None:
                out["connect_s"] = _secs(line) - wake_at
            if key == "wakes":
                out["wake_scores"].append(float(m.group(1)))
            elif key == "near_miss":
                out["near_miss_scores"].append(float(m.group(1)))
            elif key == "heard":
                out["heard_lines"].append(m.group(1))
        m = _ROOM_LINE.search(line)
        if m:
            out["room_lines"].append({"loudest_db": int(m.group(1)),
                                      "floor_db": int(m.group(2)),
                                      "best_wake": float(m.group(3))})
            out["best_wake"] = max(out["best_wake"], float(m.group(3)))
    if out["wake_scores"]:
        out["best_wake"] = max(out["best_wake"], max(out["wake_scores"]))
    return out


def _light_matches(lights: dict, name_part: str, want: dict) -> tuple[bool, str]:
    for name, st in lights.items():
        if name_part.lower() in name.lower():
            for k, v in want.items():
                got = st.get(k)
                if isinstance(v, str):
                    if str(got or "").lower() != v.lower():
                        return False, f"{name} {k}={got!r}, wanted {v!r}"
                elif got != v:
                    return False, f"{name} {k}={got!r}, wanted {v!r}"
            return True, ""
    return False, f"no light called {name_part!r}"


def judge(sc: dict, ev: dict) -> dict:
    """Grade one scenario against its expectations. Every fail is a sentence
    Chris could have said himself."""
    ex = sc.get("expect", {})
    fails: list[str] = []
    notes: list[str] = []
    answer = ev.get("answer") or ""
    heard = ev.get("heard") or ""
    n_words = words(answer)
    log = ev.get("log") or {}

    if "woke" in ex and bool(ev.get("woke")) != ex["woke"]:
        fails.append("he woke on the television" if ev.get("woke")
                     else "he did not wake")
    if ex.get("wake_under") and ev.get("wake_s") is not None \
            and ev["wake_s"] > ex["wake_under"]:
        fails.append(f"woke after {ev['wake_s']}s, limit {ex['wake_under']}s")
    for want in ex.get("heard_has", []):
        if want.lower() not in heard.lower():
            fails.append(f"heard {heard!r}, missing {want!r}")
    for bad in ex.get("heard_lacks", []):
        if bad.lower() in heard.lower():
            fails.append(f"heard {bad!r}, which nobody said to him")
    if ex.get("answered"):
        if not n_words and not (ev.get("spoke_s") or 0) > 0.3:
            fails.append("no answer at all")
    if ex.get("answer_under") and ev.get("answer_s") is not None \
            and ev["answer_s"] > ex["answer_under"]:
        fails.append(f"answered after {ev['answer_s']}s, "
                     f"limit {ex['answer_under']}s")
    budget = ex.get("words_max")
    if budget is None and sc.get("kind") in WORD_BUDGET:
        budget = WORD_BUDGET[sc["kind"]]
    if budget is not None and n_words > budget:
        fails.append(f"{n_words} words back, budget {budget}")
    if ex.get("words_or_stage") and n_words > ex["words_or_stage"] \
            and not ev.get("stage_changed"):
        fails.append(f"{n_words} words read aloud and nothing on the stage")
    if ex.get("no_question") and is_question(answer):
        fails.append("ended with a question back at Chris")
    if ex.get("no_offer") and offers(answer):
        fails.append("offered to do more")
    if "turns_max" in ex and (ev.get("turns") or 0) > ex["turns_max"]:
        fails.append(f"{ev['turns']} turns; the room's other sound was taken "
                     f"for Chris" if ex["turns_max"] <= 1 and ev["turns"] > 1
                     else f"{ev['turns']} turns, allowed {ex['turns_max']}")
    if "contamination_max" in ex:
        c = ev.get("contamination") or {}
        if c.get("ratio", 0.0) > ex["contamination_max"]:
            fails.append(f"{c['ratio']:.0%} of what he heard was the "
                         f"television: {c.get('words')}")
    for name_part, want in (ex.get("lights") or {}).items():
        ok, why = _light_matches(ev.get("lights_after") or {}, name_part, want)
        if not ok:
            fails.append(why)
    if ex.get("lights_unchanged") and \
            ev.get("lights_before") != ev.get("lights_after"):
        fails.append("a light moved on the television's say-so")
    if ex.get("stage_has") and ex["stage_has"].lower() not in \
            (ev.get("stage_after_blob") or ""):
        fails.append(f"the screen does not show {ex['stage_has']!r}")
    if ex.get("stage_lacks") and ex["stage_lacks"].lower() in \
            (ev.get("stage_after_blob") or ""):
        fails.append(f"the screen still shows {ex['stage_lacks']!r}")
    if ex.get("timer") and not ev.get("timers_after"):
        fails.append("no timer was set")
    if "barge_stop_under" in ex:
        b = ev.get("barge") or {}
        if not b.get("barged"):
            fails.append("he never started talking, so nothing to cut off")
        elif b.get("stop_s") is None:
            fails.append("his name did not stop him")
        elif b["stop_s"] > ex["barge_stop_under"]:
            fails.append(f"stopped {b['stop_s']}s after his name, "
                         f"limit {ex['barge_stop_under']}s")
    if ex.get("barge_no_resume") and (ev.get("barge") or {}).get("resumed"):
        fails.append("he stopped, then picked the sentence back up")
    if ex.get("then_answered") and not (ev.get("then") or {}).get("answered"):
        fails.append("the words after his name were not taken as the command")
    if ex.get("then_quiet") and (ev.get("then") or {}).get("answered"):
        fails.append("he answered 'never mind'")
    if ex.get("own_voice_quiet"):
        if log.get("wakes_while_speaking"):
            fails.append("his own voice woke him")
        if ev.get("heard_himself"):
            fails.append("he transcribed his own answer as Chris")
    if ex.get("mic_heard_him"):
        mic = ev.get("mic") or {}
        gap = mic.get("gap_db")
        if gap is None or gap < 8.0:
            fails.append("the microphone did not hear his voice, so the "
                         "echo check proved nothing")

    if n_words > 40:
        notes.append(f"wall of speech: {n_words} words out loud")
    if is_question(answer):
        notes.append("answer ends with a question")
    if log.get("near_miss"):
        notes.append(f"{log['near_miss']} near misses transcribed")
    if log.get("not_ready"):
        notes.append("woken before speech-to-text was ready")
    return {"ok": not fails, "fails": fails, "notes": notes,
            "words": n_words, "question": is_question(answer),
            "offers": offers(answer)}


# ---------------------------------------------------------------- utilities

def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48]


def pcm_gain(pcm: bytes, gain: float) -> bytes:
    """Scale PCM. Above unity the peaks are soft-clipped (tanh) rather than
    squared off, so a voice pushed 6 to 10 dB louder still sounds like a
    voice and not a buzz. `say` already peaks near -2 dBFS, so any real
    lift needs this."""
    if gain == 1.0:
        return pcm
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0 * gain
    if gain > 1.0:
        a = np.tanh(a * 0.9) / np.tanh(0.9)
    return np.clip(a * 32767.0, -32768, 32767).astype(np.int16).tobytes()


def db_to_gain(db: float) -> float:
    return 10 ** (db / 20.0)


def dbfs(level: float) -> float:
    return round(20.0 * math.log10(max(level, 1e-6)), 1)


def rms(pcm: bytes) -> float:
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(a * a))) if len(a) else 0.0


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    """Is the ear listening? Asked with a real websocket handshake, because a
    bare TCP connect that closes leaves a traceback in the ear's log. The
    sync client runs its own I/O, so this is safe inside the event loop."""
    try:
        from websockets.sync.client import connect
        with connect(f"ws://{host}:{port}", open_timeout=timeout,
                     close_timeout=1.0):
            pass
        return True
    except Exception:
        return False


def _synth_cache() -> dict:
    return {}


_SYNTH: dict[tuple, bytes] = {}


PAUSE_AFTER_NAME = 0.0
_NAME = re.compile(r"^(hey jarvis)(,?)\s+", re.I)


def asker_text(text: str) -> str:
    """The asker's line, with the optional pause after the name. `say`
    renders [[slnc N]] as N milliseconds of silence."""
    if PAUSE_AFTER_NAME > 0 and _NAME.match(text):
        return _NAME.sub(lambda m: f"{m.group(1)} [[slnc "
                         f"{int(PAUSE_AFTER_NAME * 1000)}]] ", text, count=1)
    return text


def speech(text: str, voice: str = "", rate: int = 175) -> bytes:
    key = (text, voice, rate)
    if key not in _SYNTH:
        _SYNTH[key] = synthesize(text, voice, rate)
    return _SYNTH[key]


def tone(seconds: float, level_dbfs: float = ROOM_TONE_DBFS) -> np.ndarray:
    amp = 32768 * db_to_gain(level_dbfs)
    return (np.random.default_rng(11).uniform(-amp, amp, int(RATE * seconds))
            ).astype(np.int16)


# --------------------------------------------------------------- the room
#
# Where the harness's sound goes, and where the ear's audio comes from. Two
# implementations, one interface, so a scenario does not know which it got.

class Track:
    def __init__(self, pcm: bytes, gain: float, label: str) -> None:
        self.pcm = pcm_gain(pcm, gain)
        self.label = label
        self.pos = 0
        self.started = 0.0
        self.stop = threading.Event()
        self.finished = threading.Event()

    @property
    def seconds(self) -> float:
        return len(self.pcm) / (2 * RATE)

    def done(self) -> bool:
        return self.finished.is_set()

    async def wait(self, timeout: float | None = None) -> None:
        deadline = time.time() + (timeout if timeout else self.seconds + 5)
        while not self.done() and time.time() < deadline:
            await asyncio.sleep(0.05)


class SocketRoom:
    """The audio goes straight down the socket. A mixer sums whatever is
    playing over a quiet room tone, one 80 ms frame at a time, in real time."""

    def __init__(self) -> None:
        self.tracks: list[Track] = []
        self.lock = threading.Lock()
        self.levels: list[tuple[float, float]] = []
        self._task = None
        self._tone = tone(2.0)
        self._tone_pos = 0

    def describe(self) -> str:
        return "socket: frames mixed in software, no acoustics"

    async def start(self, send) -> None:
        self._task = asyncio.create_task(self._pump(send))

    async def _pump(self, send) -> None:
        next_at = time.perf_counter()
        while True:
            frame = self._frame()
            try:
                await send(frame)
            except Exception:
                return
            next_at += REAL_TIME
            behind = time.perf_counter() - next_at
            if behind > REAL_TIME:
                # The loop was held (a slow HTTP call). Drop the lost time
                # rather than firing the backlog in one burst: a microphone
                # never delivers a second of speech in ten milliseconds.
                next_at = time.perf_counter()
            await asyncio.sleep(max(0.0, next_at - time.perf_counter()))

    def _frame(self) -> bytes:
        out = np.zeros(CHUNK, dtype=np.float32)
        t = self._tone
        i = self._tone_pos
        seg = np.concatenate([t[i:i + CHUNK], t[:max(0, i + CHUNK - len(t))]])
        self._tone_pos = (i + CHUNK) % len(t)
        out += seg[:CHUNK].astype(np.float32)
        with self.lock:
            for tr in list(self.tracks):
                if tr.stop.is_set():
                    tr.finished.set()
                    self.tracks.remove(tr)
                    continue
                if not tr.started:
                    tr.started = time.time()
                chunk = np.frombuffer(tr.pcm[tr.pos:tr.pos + CHUNK * 2],
                                      dtype=np.int16)
                out[:len(chunk)] += chunk.astype(np.float32)
                tr.pos += CHUNK * 2
                if tr.pos >= len(tr.pcm):
                    tr.finished.set()
                    self.tracks.remove(tr)
        frame = np.clip(out, -32768, 32767).astype(np.int16).tobytes()
        self.levels.append((time.time(), rms(frame)))
        return frame

    def play(self, pcm: bytes, gain: float = 1.0, label: str = "") -> Track:
        tr = Track(pcm, gain, label)
        with self.lock:
            self.tracks.append(tr)
        return tr

    def stop(self) -> None:
        if self._task:
            self._task.cancel()


class SpeakerRoom:
    """The sound goes out of this Mac's speaker and this Mac's microphone is
    streamed to the ear. Two named devices, never the system default: the
    default follows whatever paired last, and AirPods would make the room
    silent without a word of warning."""

    def __init__(self, in_names: list[str], out_name: str) -> None:
        import sounddevice as sd
        self.sd = sd
        self.in_idx, self.in_label = self._live_input(in_names)
        self.out_idx, self.out_label = self._find(out_name, "out")
        self.levels: list[tuple[float, float]] = []   # (t, rms) off the mic
        # Software gain on the microphone, the way the appliance lifts a
        # webcam preamp (BURSE_AUDIO_GAIN=8). Set by calibration.
        self.mic_gain = 1.0
        self.stream = None
        self._loop = None
        self._q: asyncio.Queue | None = None
        self.frames = 0

    def _find(self, want: str, direction: str) -> tuple[int, str]:
        key = "max_input_channels" if direction == "in" else "max_output_channels"
        for i, d in enumerate(self.sd.query_devices()):
            if d[key] > 0 and want.lower() in d["name"].lower():
                return i, d["name"]
        raise SystemExit(f"no {direction}put device matching {want!r}; "
                         f"set QA_MIC / QA_SPEAKER")

    def _live_input(self, names: list[str]) -> tuple[int, str]:
        """The first named microphone that delivers sound, not just frames.

        Digital silence is the failure that looks like nothing: a closed lid
        disconnects the built-in microphone and macOS keeps handing over
        zeros, and a denied permission does the same. One second of listening
        settles it before anything is graded on it."""
        tried = []
        for want in names:
            try:
                idx, label = self._find(want, "in")
            except SystemExit:
                continue
            got: list[float] = []

            def cb(indata, n, t, status, got=got):
                got.append(rms(bytes(indata)))
            try:
                with self.sd.RawInputStream(samplerate=RATE, channels=1,
                                            dtype="int16", blocksize=CHUNK,
                                            device=idx, callback=cb):
                    time.sleep(1.0)
            except Exception as e:
                tried.append(f"{label}: {type(e).__name__}")
                continue
            if got and max(got) > 0.0:
                if tried:
                    log(f"skipped {', '.join(tried)}")
                return idx, label
            tried.append(f"{label}: {len(got)} frames, all zeros")
        raise SystemExit("no microphone delivers sound (" + "; ".join(tried)
                         + "). A closed lid disconnects the built-in one; a "
                         "denied Microphone permission returns zeros. Set "
                         "QA_MIC, or run with --via socket.")

    def describe(self) -> str:
        return f"speaker: {self.out_label!r} -> air -> {self.in_label!r}"

    async def start(self, send) -> None:
        self._loop = asyncio.get_running_loop()
        self._q = asyncio.Queue(maxsize=200)

        def on_audio(indata, frames, t, status) -> None:
            data = bytes(indata)
            if self.mic_gain != 1.0:
                data = pcm_gain(data, self.mic_gain)
            self.frames += 1
            self.levels.append((time.time(), rms(data)))
            if len(self.levels) > 6000:
                del self.levels[:2000]
            try:
                self._loop.call_soon_threadsafe(self._q.put_nowait, data)
            except Exception:
                pass

        self.stream = self.sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK,
            device=self.in_idx, callback=on_audio)
        self.stream.start()
        asyncio.create_task(self._pump(send))

    async def _pump(self, send) -> None:
        while True:
            data = await self._q.get()
            try:
                await send(data)
            except Exception:
                return

    def play(self, pcm: bytes, gain: float = 1.0, label: str = "") -> Track:
        tr = Track(pcm, gain, label)
        threading.Thread(target=self._play, args=(tr,), daemon=True).start()
        return tr

    def _play(self, tr: Track) -> None:
        try:
            samples = np.frombuffer(tr.pcm, dtype=np.int16)
            rate = RATE
            try:
                out = self.sd.RawOutputStream(samplerate=rate, channels=1,
                                              dtype="int16", device=self.out_idx)
                out.start()
            except Exception:
                # The device will not run at 16 kHz; resample to 48 kHz.
                rate = 48000
                x = np.arange(len(samples))
                xi = np.linspace(0, len(samples) - 1, len(samples) * 3)
                samples = np.interp(xi, x, samples.astype(np.float32)
                                    ).astype(np.int16)
                out = self.sd.RawOutputStream(samplerate=rate, channels=1,
                                              dtype="int16", device=self.out_idx)
                out.start()
            tr.started = time.time()
            block = int(rate * 0.08)
            for i in range(0, len(samples), block):
                if tr.stop.is_set():
                    break
                out.write(samples[i:i + block].tobytes())
            out.stop()
            out.close()
        except Exception as e:
            log(f"playback failed ({type(e).__name__}: {e})")
        finally:
            tr.finished.set()

    def stop(self) -> None:
        try:
            if self.stream:
                self.stream.stop()
                self.stream.close()
        except Exception:
            pass

    def level_between(self, a: float, b: float) -> float:
        vals = [l for t, l in self.levels if a <= t <= b]
        return max(vals) if vals else 0.0

    def floor_between(self, a: float, b: float) -> float:
        vals = sorted(l for t, l in self.levels if a <= t <= b)
        return vals[len(vals) // 2] if vals else 0.0


# ------------------------------------------------------------- the witnesses

class Speaking:
    """His voice, as the speaking flag on disk reports it, sampled every
    50 ms into intervals. The one clock the barge-in scenario is measured on."""

    def __init__(self, host: str) -> None:
        self.host = host
        self.intervals: list[list[float]] = []
        self._on = False
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        while not self._stop.is_set():
            now = time.time()
            on = eyes.speaking_until(self.host) > now + 0.05
            if on and not self._on:
                self.intervals.append([now, None])
            elif not on and self._on:
                self.intervals[-1][1] = now
            self._on = on
            time.sleep(0.05 if eyes.is_local(self.host) else 0.4)

    def now(self) -> bool:
        return self._on

    def since(self, t: float) -> list[list[float]]:
        return [[a, b or time.time()] for a, b in self.intervals
                if (b or time.time()) >= t]

    def seconds_since(self, t: float) -> float:
        return round(sum(max(0.0, b - max(a, t)) for a, b in self.since(t)), 1)

    def stop(self) -> None:
        self._stop.set()


class LogTail:
    def __init__(self, path: Path | None) -> None:
        self.path = path

    def mark(self) -> int:
        try:
            return self.path.stat().st_size if self.path else 0
        except Exception:
            return 0

    def since(self, mark: int) -> str:
        try:
            with self.path.open("rb") as f:
                f.seek(mark)
                return f.read().decode("utf8", "replace")
        except Exception:
            return ""


class Observer:
    """What the ear broadcasts: states, what he heard, what he said."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.role = None

    def note(self, row: dict) -> None:
        row = dict(row, at=time.time())
        if row.get("role"):
            self.role = row["role"]
        self.events.append(row)

    def since(self, t: float) -> list[dict]:
        return [e for e in self.events if e["at"] >= t]


def wait_until(pred, timeout: float, step: float = 0.05):
    """Asyncio-friendly wait for a predicate; returns the time it became true
    or None."""
    async def _wait():
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return time.time()
            await asyncio.sleep(step)
        return None
    return _wait()


# ------------------------------------------------------------------ the run

class Run:
    def __init__(self, args, room, out_dir: Path, ears_log: LogTail) -> None:
        self.args = args
        self.host = args.host
        self.room = room
        self.out = out_dir
        self.ears_log = ears_log
        self.obs = Observer()
        self.speaking = Speaking(args.host)
        self.ws = None
        self.voice = args.voice
        self.gain = args.gain
        self.windows: list[tuple[float, float]] = []   # when the run made sound

    async def connect(self) -> None:
        import websockets
        self.ws = await websockets.connect(f"ws://{self.host}:{EARS_PORT}",
                                           max_size=2 ** 20)
        await self.ws.send(json.dumps({"hello": {
            "id": DEVICE_ID, "name": "QA room",
            "token": eyes.token(),
            "mic": False, "borrow": True, "room": self.args.room}}))
        asyncio.create_task(self._recv())
        await self.room.start(self.ws.send)
        got = await wait_until(lambda: self.obs.role is not None, 4.0)
        if got is None or self.obs.role != "ears":
            raise SystemExit(f"the ear gave this client the role "
                             f"{self.obs.role!r}, not 'ears'; nothing it "
                             f"sends would be heard. Is another borrower "
                             f"connected?")

    async def _recv(self) -> None:
        import websockets
        while True:
            try:
                msg = await self.ws.recv()
            except (websockets.ConnectionClosed, Exception):
                return
            if isinstance(msg, bytes):
                self.obs.note({"kind": "voice_bytes", "n": len(msg)})
                continue
            try:
                self.obs.note(json.loads(msg))
            except ValueError:
                pass

    # -- setup -------------------------------------------------------------

    def setup(self, sc: dict) -> None:
        st = sc.get("setup") or {}
        if "lights" in st:
            want = st["lights"]
            for name in eyes.lights(self.host):
                eyes.post(self.host, "/light",
                          {"name": name, "on": want.get("on", True),
                           "brightness": want.get("brightness", 60),
                           "color": want.get("color", "ffaa5a")})
        if st.get("stage"):
            eyes.post(self.host, "/tv/show", st["stage"])

    async def settle(self) -> None:
        """Between scenarios: wait for his voice to end, the ear to go idle,
        and the follow-up window to close, so one scenario's tail is not the
        next one's false positive."""
        await wait_until(lambda: not self.speaking.now(), 30)
        t = time.time()
        await wait_until(lambda: any(e.get("state") == "idle"
                                     for e in self.obs.since(t - 0.5)), 12)
        await asyncio.sleep(self.args.gap)

    # -- one scenario ----------------------------------------------------------

    async def _bg(self, fn, *a):
        return await asyncio.get_running_loop().run_in_executor(None, fn, *a)

    async def run_one(self, sc: dict) -> dict:
        t0 = time.time()
        log_mark = self.ears_log.mark()
        await self._bg(self.setup, sc)
        before = await self._bg(eyes.look, self.host)
        if self.room.__class__ is SpeakerRoom:
            floor = self.room.floor_between(t0 - 2.0, time.time())
        else:
            floor = 0.0

        bg = sc.get("background")
        bg_track = None
        bg_pcm = speech(TV_SCRIPTS[bg["script"]], TV_VOICE) if bg else b""
        bg_gain = db_to_gain(bg.get("gain_db", -6)) if bg else 1.0
        if bg and isinstance(bg.get("start"), (int, float)) and bg["start"] <= 0:
            bg_track = self.room.play(bg_pcm, bg_gain, "tv")
            await asyncio.sleep(-bg["start"])

        said_at = said_end = None
        if sc.get("say"):
            pcm = speech(asker_text(sc["say"]), self.voice)
            tr = self.room.play(pcm, self.gain, "chris")
            said_at = time.time()
            await tr.wait()
            said_end = time.time()
            if bg and isinstance(bg.get("start"), (int, float)) and bg["start"] > 0:
                await asyncio.sleep(bg["start"])
                bg_track = self.room.play(bg_pcm, bg_gain, "tv")

        listen_until = t0 + sc.get("listen", 25)
        ev: dict = {"barge": {}, "then": {}}

        # barge-in: wait for his voice, let him get going, then say the name
        if sc.get("barge"):
            b = sc["barge"]
            started = await wait_until(self.speaking.now,
                                       max(1.0, listen_until - time.time()))
            if started:
                await asyncio.sleep(b.get("after_s", 1.5))
                name = self.room.play(speech(b.get("word", "jarvis"), self.voice),
                                      self.gain, "barge")
                await name.wait()
                barge_end = time.time()
                stopped = await wait_until(lambda: not self.speaking.now(), 8.0)
                ev["barge"] = {"barged": True, "at": barge_end,
                               "stop_s": (round(stopped - barge_end, 2)
                                          if stopped else None)}
                if stopped:
                    # Did he pick the sentence back up? A resume inside three
                    # seconds is the old answer continuing, not a new one.
                    resumed = await wait_until(self.speaking.now, 3.0)
                    ev["barge"]["resumed"] = bool(
                        resumed and not sc.get("then_say"))
            else:
                ev["barge"] = {"barged": False}

        # the words after: a command after the barge, or "never mind"
        then_at = None
        if sc.get("then_say"):
            ts = sc["then_say"]
            if ts.get("when") == "after_answer":
                await wait_until(self.speaking.now, 12.0)
                await wait_until(lambda: not self.speaking.now(), 20.0)
            await asyncio.sleep(ts.get("after_s", 0.6))
            tr = self.room.play(speech(ts["text"], self.voice), self.gain, "then")
            then_at = time.time()
            await tr.wait()
            listen_until = max(listen_until, time.time() + 14)

        # a narrator who starts the moment he finishes answering
        if bg and bg.get("start") == "after_answer":
            await wait_until(self.speaking.now, 15.0)
            await wait_until(lambda: not self.speaking.now(), 25.0)
            bg_track = self.room.play(bg_pcm, bg_gain, "tv")
            listen_until = max(listen_until, time.time() + 16)

        # let it play out
        if sc.get("expect", {}).get("woke") is False:
            await asyncio.sleep(max(0.0, listen_until - time.time()))
        else:
            # done when he has answered and gone quiet, or the clock runs out
            def settled() -> bool:
                if time.time() < (said_end or t0) + 3.0:
                    return False
                if self.speaking.now():
                    return False
                recent = self.obs.since(t0)
                woke = any(e.get("state") in ("wake", "live", "capturing")
                           for e in recent)
                idle_after = [e for e in recent if e.get("state") == "idle"
                              and e["at"] > (said_end or t0) + 1.0]
                spoke = self.speaking.seconds_since(t0) > 0.2
                return woke and bool(idle_after) and (
                    spoke or time.time() > (said_end or t0) + 12.0)
            await wait_until(settled, max(0.0, listen_until - time.time()))
            await asyncio.sleep(1.0)

        if bg_track is not None:
            bg_track.stop.set()
        # Everything this scenario played, for the unprompted-wake ledger.
        # His own voice is on purpose NOT part of the window: a wake while
        # only he is talking is the echo failure, and it must show up.
        self.windows.append((t0, time.time()))

        # -- collect the evidence ---------------------------------------------
        after = await self._bg(eyes.look, self.host)
        events = self.obs.since(t0)
        states = [e for e in events if e.get("state")]
        woke_ev = next((e for e in states
                        if e["state"] in ("wake", "live", "capturing")), None)
        heard = " ".join(e["heard"] for e in states
                         if e.get("heard")).strip()
        answer = " ".join(e["text"] for e in states if e.get("text")).strip()
        if not answer:
            answer = " ".join(e["say"] for e in events if e.get("say")).strip()
        rows = [r for r in await self._bg(eyes.conversation, self.host, 1.0)
                if r.get("t", 0) >= t0 - 0.5]
        turns = [r for r in rows if r.get("kind") == "turn"]
        # Another live client on the same ear (livetest.py, a phone) opens
        # and closes sessions of its own. Say so, because its rows land in
        # the same log and a reader would otherwise blame this run.
        others = [r for r in rows if r.get("kind") == "open"
                  and r.get("route") == "phone"]
        if not answer:
            answer = " ".join(str(r.get("said") or "") for r in turns).strip()
        if not heard:
            heard = " ".join(str(r.get("heard") or "") for r in turns).strip()
        first_text = next((e["at"] for e in states if e.get("text")), None)
        spoke = self.speaking.since(t0)
        first_voice = spoke[0][0] if spoke else None
        answer_at = min(x for x in (first_text, first_voice) if x) \
            if (first_text or first_voice) else None
        log_text = self.ears_log.since(log_mark)
        lg = parse_ears_log(log_text)
        # wakes that fired while his own voice was in the room
        lg["wakes_while_speaking"] = 0
        for e in states:
            if e["state"] == "wake" and any(a <= e["at"] <= b for a, b in spoke
                                           if said_end and a > said_end):
                lg["wakes_while_speaking"] += 1
        heard_himself = any(shares_words(str(r.get("heard")), answer)
                            for r in turns[1:])
        mic: dict = {}
        if isinstance(self.room, SpeakerRoom):
            during = [self.room.level_between(a, b) for a, b in spoke]
            peak = max(during) if during else 0.0
            mic = {"floor_db": dbfs(floor), "his_peak_db": dbfs(peak),
                   "gap_db": round(dbfs(peak) - dbfs(floor), 1) if peak else None,
                   "frames": self.room.frames}
        then: dict = {}
        if then_at:
            then_turns = [r for r in turns if r.get("t", 0) >= then_at - 0.5]
            then_spoke = self.speaking.since(then_at + 0.3)
            then_text = [e for e in states if e.get("text") and e["at"] > then_at]
            then = {"turns": len(then_turns), "spoke_s": round(sum(
                b - a for a, b in then_spoke), 1),
                "answered": bool(then_turns or then_spoke or then_text)}
        contam = contamination(heard, sc.get("say", ""),
                               TV_SCRIPTS[bg["script"]] if bg else "")
        stage_changed = (before["stage"].get("version")
                         != after["stage"].get("version")
                         or before["stage"].get("kind") != after["stage"].get("kind"))

        ev.update({
            "woke": woke_ev is not None,
            # From the END of the phrase. A one-breath command wakes him
            # while the command is still being said, which reads as 0.
            "wake_s": (round(max(0.0, woke_ev["at"] - said_end), 2)
                       if woke_ev and said_end else None),
            "connect_s": lg.get("connect_s"),
            "heard": heard, "answer": answer,
            "answer_s": (round(answer_at - said_end, 2)
                         if answer_at and said_end else None),
            "spoke_s": self.speaking.seconds_since(t0),
            "spoke_intervals": [[round(a - t0, 1), round(b - t0, 1)]
                                for a, b in spoke],
            "turns": len(turns), "rows": rows,
            "other_live_clients": len(others),
            "log": lg, "heard_himself": heard_himself,
            "lights_before": before["lights"], "lights_after": after["lights"],
            "stage_before": {k: v for k, v in before["stage"].items() if k != "blob"},
            "stage_after": {k: v for k, v in after["stage"].items() if k != "blob"},
            "stage_after_blob": after["stage"].get("blob", ""),
            "stage_changed": stage_changed,
            "timers_after": after.get("timers") if isinstance(
                after.get("timers"), list) else [],
            "contamination": contam, "mic": mic, "then": then,
            "states": [e["state"] for e in states],
            "took_s": round(time.time() - t0, 1),
        })
        verdict = judge(sc, ev)
        row = {"name": sc["name"], "family": sc["family"],
               "kind": sc.get("kind"), "said": sc.get("say"),
               "background": (bg or {}).get("script"), **verdict,
               "heard": heard, "answer": answer, "wake_s": ev["wake_s"],
               "answer_s": ev["answer_s"], "spoke_s": ev["spoke_s"],
               "turns": ev["turns"], "barge": ev["barge"], "then": then,
               "contamination": contam["ratio"], "mic": mic,
               "log": {k: lg[k] for k in ("wakes", "barge", "stopped",
                                          "near_miss", "wake_by_transcript",
                                          "best_wake", "dismissed", "stray")},
               "took_s": ev["took_s"]}
        n = len(list(self.out.glob("*.json"))) + 1
        (self.out / f"{n:02d}-{slug(sc['name'])}.json").write_text(
            json.dumps({"scenario": sc, "evidence": {
                k: v for k, v in ev.items() if k != "stage_after_blob"},
                "verdict": verdict, "ears_log": log_text}, indent=2,
                default=str))
        return row


# ------------------------------------------------------------- the report

def report_md(rows: list[dict], meta: dict) -> str:
    lines = [f"# Acoustic run, {meta['stamp']}", "",
             f"- room: {meta['room']}", f"- host: {meta['host']}",
             f"- profile: {meta['profile']}",
             f"- pause after the name: {meta.get('pause_after_name_s', 0)}s",
             f"- passed: {sum(r['ok'] for r in rows)}/{len(rows)}", ""]
    lines += ["| scenario | woke | wake s | heard | answer | words | voice s | verdict |",
              "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        v = "PASS" if r["ok"] else "FAIL: " + "; ".join(r["fails"])
        lines.append(
            f"| {r['name']} | {'yes' if r.get('woke', r.get('wake_s') is not None) else 'no'} "
            f"| {r['wake_s'] if r['wake_s'] is not None else ''} "
            f"| {(r['heard'] or '')[:40]!r} | {(r['answer'] or '')[:60]!r} "
            f"| {r['words']} | {r['spoke_s']} | {v} |")
    lines.append("")
    # the talk budget, which is what Chris asked to see
    cmds = [r for r in rows if r.get("kind") == "command"]
    over = [r for r in cmds if r["words"] > WORD_BUDGET["command"]]
    qs = [r for r in rows if r["question"]]
    offs = [r for r in rows if r["offers"]]
    walls = [r for r in rows if r["words"] > 40]
    lines += ["## The talk budget", "",
              f"- commands answered with more than {WORD_BUDGET['command']} "
              f"words: {len(over)}/{len(cmds)}"
              + (" (" + ", ".join(f"{r['name']}: {r['words']}" for r in over) + ")"
                 if over else ""),
              f"- answers that end with a question back: {len(qs)}/{len(rows)}",
              f"- answers that offer to do more: {len(offs)}/{len(rows)}",
              f"- walls of speech, over 40 words out loud: {len(walls)}",
              ""]
    tv = [r for r in rows if r["family"] == "tv"]
    if tv:
        lines += ["## The television", ""]
        for r in tv:
            lines.append(f"- {r['name']}: woke {'yes' if r['wake_s'] is not None or r['log']['wakes'] else 'no'}, "
                         f"{r['turns']} turns, best wake score {r['log']['best_wake']:.2f}, "
                         f"{r['log']['near_miss']} near misses"
                         + (f", {r['contamination']:.0%} of the prompt was the TV"
                            if r.get('said') and r.get('background') else ""))
        lines.append("")
    bg = [r for r in rows if r["family"] == "barge"]
    if bg:
        lines += ["## Barge-in", ""]
        for r in bg:
            b = r["barge"] or {}
            lines.append(f"- {r['name']}: "
                         + (f"stopped in {b['stop_s']}s" if b.get("stop_s") is not None
                            else ("his name did not stop him" if b.get("barged")
                                  else "he never started talking"))
                         + (f"; log: {r['log']['barge']} barge, {r['log']['stopped']} stopped"))
        lines.append("")
    up = meta.get("unprompted_wakes") or []
    lines += ["## Unprompted wakes", "",
              (f"- {len(up)} wake(s) fired while the harness played nothing: "
               + ", ".join(f"{u['at']} (mic peak {u['mic_peak_db']} dBFS)"
                           for u in up))
              if up else "- none: he never woke on his own between scenarios",
              ""]
    notes = [(r["name"], n) for r in rows for n in r["notes"]]
    if notes:
        lines += ["## Notes", ""] + [f"- {n} ({name})" for name, n in notes] + [""]
    return "\n".join(lines)


# ------------------------------------------------------------------ main

def start_ears(out_dir: Path) -> tuple[subprocess.Popen, Path]:
    log_path = out_dir / "ears.log"
    env = dict(os.environ, JARVIS_PROFILE="dev")
    proc = subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "-u",
                             "ears.py"], cwd=ROOT, env=env,
                            stdout=log_path.open("ab"), stderr=subprocess.STDOUT)
    deadline = time.time() + 90
    while time.time() < deadline:
        if port_open("127.0.0.1", EARS_PORT):
            break
        if proc.poll() is not None:
            raise SystemExit(f"ears.py died on start; see {log_path}")
        time.sleep(0.5)
    else:
        raise SystemExit(f"ears.py never listened on :{EARS_PORT}; see {log_path}")
    # The wake model and Parakeet load after the port opens. Wait for the
    # log to say so rather than guessing a number.
    deadline = time.time() + 120
    while time.time() < deadline:
        text = log_path.read_text(errors="replace")
        if "wake model ready" in text or "speech-to-text ready" in text \
                or "stt ready" in text.lower():
            break
        time.sleep(1.0)
    time.sleep(2.0)
    return proc, log_path


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--via", choices=("speaker", "socket"), default="speaker")
    ap.add_argument("--only", default="", help="families or names, comma separated")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--gap", type=float, default=10.0,
                    help="seconds between scenarios, after he goes idle")
    ap.add_argument("--gain", type=float, default=1.0,
                    help="software gain on the asker's voice")
    ap.add_argument("--mic-gain", default="auto",
                    help="software gain on the microphone: a number, or "
                         "'auto' to lift a quiet preamp so speech peaks near "
                         "-18 dBFS (capped at 48x)")
    ap.add_argument("--voice", default="", help="macOS voice for the asker")
    ap.add_argument("--pause-after-name", type=float, default=0.0,
                    help="seconds of silence inserted after 'hey jarvis'. "
                         "Zero is the real thing. Anything spoken before the "
                         "live session connects is lost today (see the "
                         "report), so a pause lets the rest of the suite "
                         "measure what happens once he is listening.")
    ap.add_argument("--no-room", dest="room", action="store_false",
                    help="do not declare this client the room; answers come "
                         "back as text and nothing is spoken (no barge-in)")
    ap.add_argument("--room-ok", action="store_true",
                    help="allow a remote host. The TV is shared; ask first.")
    ap.add_argument("--no-start-ears", action="store_true")
    ap.add_argument("--ears-log", default="",
                    help="the ear's log when it was started elsewhere")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    wanted = [w.strip().lower() for w in args.only.split(",") if w.strip()]
    picked = [s for s in SCENARIOS
              if not wanted or any(w in s["name"].lower() or w == s["family"]
                                   for w in wanted)]
    if args.via == "socket":
        picked = [s for s in picked if s.get("needs") != "speaker"]
    if not args.room:
        picked = [s for s in picked if s.get("needs") not in ("speaker", "room")]
    if args.list:
        for s in picked:
            print(f"{s['family']:8} {s['name']}")
        return 0
    if not picked:
        print(f"no scenario matches {args.only!r}", file=sys.stderr)
        return 1

    # -- pre-flight -------------------------------------------------------------
    health = eyes.get(args.host, "/health", timeout=4)
    if not health.get("ok"):
        raise SystemExit(f"no room server at {args.host}:18130 ({health}); "
                         f"start it with ./dev.sh")
    if not eyes.is_local(args.host) and not args.room_ok:
        raise SystemExit("a remote host drives a real room and a shared TV. "
                         "Ask Chris, then pass --room-ok.")
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    out_dir = Path(args.out) if args.out else ROOT / "var" / "acoustic" / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    ears_proc = None
    ears_log_path = Path(args.ears_log) if args.ears_log else None
    if not port_open(args.host, EARS_PORT):
        if eyes.is_local(args.host) and not args.no_start_ears:
            log("no ear on :18132; starting ears.py for this run")
            ears_proc, ears_log_path = start_ears(out_dir)
        else:
            raise SystemExit(f"no ear listening on {args.host}:{EARS_PORT}")
    elif ears_log_path is None and eyes.is_local(args.host):
        cand = ROOT / "var" / "ears-laptop.log"
        ears_log_path = cand if cand.exists() else None

    # Every sound the run will make, rendered now. `say` takes half a second
    # and it must not run inside a scenario, where it would hold the event
    # loop and stall the frames going to the ear.
    global PAUSE_AFTER_NAME
    PAUSE_AFTER_NAME = args.pause_after_name
    for sc in picked:
        if sc.get("say"):
            speech(asker_text(sc["say"]), args.voice)
        if sc.get("barge"):
            speech(sc["barge"].get("word", "jarvis"), args.voice)
        if sc.get("then_say"):
            speech(sc["then_say"]["text"], args.voice)
        if sc.get("background"):
            speech(TV_SCRIPTS[sc["background"]["script"]], TV_VOICE)
    room = SocketRoom() if args.via == "socket" else SpeakerRoom(IN_DEVICES, OUT_DEVICE)
    run = Run(args, room, out_dir, LogTail(ears_log_path))
    log(f"room: {room.describe()}")
    log(f"profile: {health.get('profile')}, out: {out_dir}")
    try:
        await run.connect()
        log(f"joined the ear as {DEVICE_ID} ({run.obs.role})")
        if isinstance(room, SpeakerRoom):
            # Calibrate without the wake word: how far does this speaker's
            # voice stand above the microphone's floor?
            await asyncio.sleep(1.5)
            floor = room.floor_between(time.time() - 1.5, time.time())
            loudest = room.level_between(time.time() - 1.5, time.time())
            if dbfs(loudest) > -35.0 or dbfs(loudest) - dbfs(floor) > 15.0:
                # A raw peak this high with nothing playing is a person or a
                # television at the desk. The wake model will be scored
                # against that, not against the harness. Say so up front:
                # a run in a noisy room grades the room, not Jarvis.
                log(f"the room is not quiet: peaks at {dbfs(loudest)} dBFS "
                    f"over a {dbfs(floor)} dBFS floor before anything was "
                    "played. Results will say more about the room than "
                    "about him.")
            tr = room.play(speech("Checking the room level, one two three.",
                                  args.voice), args.gain, "level")
            a = time.time()
            await tr.wait()
            peak = room.level_between(a, time.time())
            gap = dbfs(peak) - dbfs(floor)
            log(f"mic floor {dbfs(floor)} dBFS, this voice peaks at "
                f"{dbfs(peak)} dBFS: {gap:+.0f} dB over the room "
                f"({room.frames} mic frames so far)")
            if args.mic_gain == "auto":
                if peak > 0.0:
                    want = db_to_gain(-18.0 - dbfs(peak))
                    room.mic_gain = float(min(48.0, max(1.0, want)))
            else:
                room.mic_gain = float(args.mic_gain)
            if room.mic_gain != 1.0:
                log(f"mic gain {room.mic_gain:.1f}x, so speech reaches the "
                    f"ear near {dbfs(peak * room.mic_gain)} dBFS")
            if room.frames == 0 or peak == 0.0:
                # Digital silence is not a quiet room. macOS answers a denied
                # microphone with zeros and no error, and a closed lid
                # disconnects the built-in one. Nothing below can be trusted.
                raise SystemExit(
                    "the microphone delivered nothing (frames="
                    f"{room.frames}, peak 0). Either this process has no "
                    "Microphone permission (System Settings > Privacy > "
                    "Microphone, for the app that launched it) or the lid "
                    "is closed. Grant it, or run with --via socket.")
            if gap < 12:
                log("that is quiet; turn the MacBook speaker up or pass --gain 2")
            await asyncio.sleep(2.0)

        rows = []
        for sc in picked:
            if not args.json:
                print(f"\n• {sc['name']}" + (f"\n  saying: {sc['say']}"
                                             if sc.get("say") else "")
                      + (f"\n  the tv: {sc['background']['script']}"
                         if sc.get("background") else ""), flush=True)
            row = await run.run_one(sc)
            rows.append(row)
            if not args.json:
                print(f"  heard : {row['heard'][:90]!r}")
                print(f"  answer: {row['answer'][:110]!r}  "
                      f"({row['words']} words, {row['spoke_s']}s of voice)")
                if row["barge"].get("barged"):
                    print(f"  barge : stopped in {row['barge'].get('stop_s')}s")
                print("  " + ("PASS" if row["ok"]
                              else "FAIL: " + "; ".join(row["fails"]))
                      + (f"  [{'; '.join(row['notes'])}]" if row["notes"] else "")
                      + f"  ({row['took_s']}s)", flush=True)
            await run.settle()
    finally:
        run.speaking.stop()
        room.stop()
        try:
            if run.ws:
                await run.ws.close()
        except Exception:
            pass
        if ears_proc is not None:
            ears_proc.terminate()
            try:
                ears_proc.wait(10)
            except Exception:
                ears_proc.kill()
            log("stopped the ears.py this run started")

    # Wakes the harness never asked for: fired while nothing was being played
    # (between scenarios), off room noise or someone in the room. The false
    # positives Chris asked about, counted rather than assumed.
    unprompted = []
    for e in run.obs.events:
        if e.get("state") != "wake":
            continue
        if any(a - 0.5 <= e["at"] <= b + 0.5 for a, b in run.windows):
            continue
        level = None
        if isinstance(room, SpeakerRoom):
            level = dbfs(room.level_between(e["at"] - 1.5, e["at"]))
        unprompted.append({"at": time.strftime("%H:%M:%S",
                                               time.localtime(e["at"])),
                           "mic_peak_db": level})
    meta = {"stamp": stamp, "room": room.describe(), "host": args.host,
            "profile": health.get("profile"), "via": args.via,
            "pause_after_name_s": args.pause_after_name,
            "mic_gain": getattr(room, "mic_gain", None),
            "unprompted_wakes": unprompted}
    (out_dir / "report.json").write_text(json.dumps(
        {"meta": meta, "results": rows}, indent=2, default=str))
    md = report_md(rows, meta)
    (out_dir / "report.md").write_text(md)
    bad = [r for r in rows if not r["ok"]]
    if args.json:
        print(json.dumps({"meta": meta, "failed": len(bad), "results": rows},
                         indent=2, default=str))
    else:
        print("\n" + md)
        print(f"report: {out_dir / 'report.md'}")
    return len(bad)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
