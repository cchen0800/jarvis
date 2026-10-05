"""/echo Steven 🔥: the word fills the screen, he says it in every octave,
and the lights hit on every one.

Chris, 2026-09-02: a slash command to the Burse Telegram bot, "followed by a
single word, for example /echo Steven (and maybe an emoji), and basically the
word and emoji are spammed all across the screen like the echo effect in
iMessage, and Burse says the words at different octaves and the lights are
synced with when he says the word."

Three things happen together, and the timing is the whole joke:

- The screen. `stage.show("echo", ...)` puts the word and the emoji up as an
  overlay; the page (ui/src/stage.jsx, EchoOverlay) scatters forty copies
  across the frame over about two seconds, the way iMessage does it.
- The voice. The word is rendered once, then resampled: twice the rate is an
  octave up and a chipmunk, half the rate is an octave down and a giant. The
  speed changes with the pitch on purpose; that IS the voice-changer effect.
  Eight takes, a beat apart, on the TV's own output so there is no AirPlay
  lag to fight.
- The lights. Each take starts with a hit: every LAN light snaps to the next
  colour at full brightness and falls away over the length of the take. The
  hit is fired in the same thread, the instant before the audio is queued,
  so the two land together. The room is snapshotted first and restored at
  the end, like every other borrower.

The performance runs in a thread so the Telegram tool call returns at once.
One at a time: a second /echo waits for the first to finish.
"""
from __future__ import annotations

import re
import threading
import time
import wave
from pathlib import Path

from . import config, devmode, express, lan, lights, speech

# Octaves and fifths, in semitones, in the order they land: +12 is an octave
# up, -12 an octave down, +7 a fifth. The plain take comes back in the middle
# so the ear resets.
#
# Pitch only. The first version resampled, so the high takes were half the
# length and the low ones twice it, and Chris heard it: "some of the voices
# sound really disjointed." Every take is now the same length as his own
# voice saying the word, and they land on an even beat.
STEPS = (0, 12, -12, 7, -7, 12, 0, -12)
GAP_S = 0.12               # silence between takes
MIN_TAKE_S = 0.25          # a take shorter than this is a click, not a word
MAX_WORD = 24
MAX_EMOJI = 8
SCREEN_COUNT = 40          # copies the page scatters

# One colour per take, loud ones. The lights are the drum kit here.
PALETTE = ("ff2d55", "ffd60a", "1a8ed2", "30d158", "bf5af2", "ff9f0a",
           "64d2ff", "ff375f")

_EMOJI = re.compile(
    "["
    "\U0001F000-\U0001FAFF"        # pictographs, emoticons, symbols
    "☀-➿"                # misc symbols and dingbats
    "⬀-⯿"                # arrows, stars
    "️‍"                 # variation selector, zero-width joiner
    "\U0001F3FB-\U0001F3FF"        # skin tones
    "]+")

_lock = threading.Lock()           # one performance at a time
_thread: threading.Thread | None = None
_state: dict = {}
# One flag per performance that has not ended yet. stop() sets them all:
# the one playing, and one still waiting its turn.
_halts: list[threading.Event] = []
_NEVER = threading.Event()


def parse(text: str) -> dict:
    """Split "/echo Steven 🔥" into the word to say and the emoji to scatter.

    The command word comes off if it is there. Emoji are pulled out wherever
    they sit; what is left, up to three words, is the word. Either half may
    be empty, but not both."""
    t = " ".join(str(text or "").split())
    t = re.sub(r"^/?echo\b[\s:]*", "", t, flags=re.IGNORECASE)
    emoji = "".join(_EMOJI.findall(t))[:MAX_EMOJI]
    word = " ".join(_EMOJI.sub(" ", t).split()[:3]).strip()[:MAX_WORD]
    return {"word": word, "emoji": emoji}


def _render(word: str) -> tuple[list[float], int]:
    """The word once, as mono float samples and a rate. Whatever engine the
    room speaks with, so it is his voice that does the octaves."""
    import numpy as np
    path = speech.synthesize(word)
    try:
        with wave.open(str(path), "rb") as w:
            rate = w.getframerate()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if w.getnchannels() > 1:
                pcm = pcm.reshape(-1, w.getnchannels()).mean(axis=1)
        return (pcm.astype(np.float32) / 32768.0), rate
    finally:
        Path(path).unlink(missing_ok=True)


def _resample(pcm, ratio: float):
    """Play `ratio` times faster: pitch and speed together. The fallback
    when the real pitch shifter is not available."""
    import numpy as np
    n = max(1, int(len(pcm) / ratio))
    return np.interp(np.linspace(0, len(pcm) - 1, n),
                     np.arange(len(pcm)), pcm).astype(np.float32)


def _pitch(pcm, rate: int, semitones: int):
    """The same word at another pitch, the same length. librosa's phase
    vocoder; if it is missing or fails, the resampler, which at least says
    the word."""
    import numpy as np
    if semitones == 0:
        return np.asarray(pcm, dtype=np.float32)
    try:
        import warnings
        import librosa
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out = librosa.effects.pitch_shift(np.asarray(pcm, dtype=np.float32),
                                              sr=rate, n_steps=semitones)
        return np.asarray(out, dtype=np.float32)
    except Exception:
        return _resample(pcm, 2 ** (semitones / 12))


def _takes(pcm, rate: int) -> list:
    """One clip per step, each a future. The shifts are computed on one
    worker, in playing order, while the first take (his own voice, nothing
    to compute) is already sounding; the loop waits on each as it comes to
    it. Each distinct shift is computed once, so eight takes cost four."""
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="echo-pitch")
    cache: dict = {}
    out = []
    for semis in STEPS:
        if semis not in cache:
            cache[semis] = pool.submit(_pitch, pcm, rate, semis)
        out.append((semis, cache[semis], rate))
    pool.shutdown(wait=False)
    return out


def prewarm() -> None:
    """librosa compiles its vocoder on first use, which took 2.8 s on the
    laptop. Pay that at service start, off-thread, so the first /echo of the
    day is not a word followed by three seconds of nothing."""
    try:
        import numpy as np
        t = np.arange(2400) / 24000
        _pitch((0.2 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), 24000, 12)
    except Exception:
        pass


def _trim(pcm, rate: int):
    """Cut the silence the engines pad a single word with, so the takes
    come one on the heels of the last."""
    import numpy as np
    loud = np.flatnonzero(np.abs(pcm) > 0.02)
    if len(loud) == 0:
        return pcm
    lo = max(0, loud[0] - int(rate * 0.03))
    hi = min(len(pcm), loud[-1] + int(rate * 0.08))
    return pcm[lo:hi]


def _to_wav(pcm, rate: int) -> Path:
    import numpy as np
    path = speech._tmp_wav()
    clip = np.clip(pcm * 32767, -32767, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(clip.tobytes())
    return path


def _hit(targets: list[dict], colour: str, seconds: float, fake: bool,
         halt: threading.Event = _NEVER) -> None:
    """One drum hit on the lights: full brightness in the new colour, then a
    fall to a glow over the length of the take. LAN and the simulator only;
    a cloud light cannot move this fast and is left to the snapshot."""
    rgb = lights.parse_colour(colour)
    steps = 6
    dwell = max(0.03, seconds / steps)
    for i in range(steps):
        if halt.is_set():
            return                      # stopped: the room is being put back
        level = round(100 - (100 - 18) * (i / (steps - 1)))
        for t in targets:
            try:
                if t.get("transport") == "lan" and not fake:
                    if i == 0:
                        lan.color(t["ip"], *rgb, repeat=1)
                    lan.brightness(t["ip"], level, repeat=1)
                else:
                    lights.apply(t, on=True, brightness=level,
                                 color=f"{rgb[0]},{rgb[1]},{rgb[2]}" if i == 0 else None)
            except Exception:
                pass
        halt.wait(dwell)


def _light_targets() -> list[dict]:
    fake = devmode.faking("lights")
    return [t for t in lights.inventory() if t.get("transport") == "lan" or fake]


def takes_for(word: str) -> int:
    return len(STEPS) if word else 0


def hold_for(word: str) -> float:
    """How long the screen should keep the echo up: long enough for every
    take, then a breath. Estimated before the audio exists, because the
    stage goes up first."""
    per_take = 0.55                       # a one-word take, on average
    return round(2.5 + takes_for(word) * (per_take + GAP_S), 1)


def _perform(word: str, emoji: str, halt: threading.Event = _NEVER) -> None:
    fake_lights = devmode.faking("lights")
    fake_speaker = devmode.faking("speaker")
    targets = _light_targets()
    saved = express._snapshot([t["name"] for t in targets])
    for t in targets:
        if t.get("transport") == "lan" and not fake_lights:
            try:
                lan.turn(t["ip"], True)
            except Exception:
                pass

    takes: list[tuple[int, object, int]] = []
    if word:
        try:
            pcm, rate = _render(word)
            pcm = _trim(pcm, rate)
            takes = _takes(pcm, rate)
            _state["spoke"] = True
        except Exception as e:
            _state["spoke"] = False
            _state["error"] = f"{type(e).__name__}: {e}"

    dev = None
    if takes and not fake_speaker:
        dev, _state["speaker"] = speech._output_target()
    speech._mark_speaking(time.time() + 30)
    try:
        beats = takes or [(0, None, 0)] * min(4, len(PALETTE))
        hits: list[threading.Thread] = []
        for i, (semis, clip, rate) in enumerate(beats):
            if halt.is_set():
                _state["stopped"] = True
                break
            if clip is not None and hasattr(clip, "result"):
                clip = clip.result()          # the shift, when the worker has it
            colour = PALETTE[i % len(PALETTE)]
            secs = (max(MIN_TAKE_S, len(clip) / rate) if clip is not None
                    else 0.45)
            # The hit first, in its own thread, then the audio: the light
            # is instant and the speaker is a few milliseconds behind it.
            hit = threading.Thread(target=_hit, args=(targets, colour, secs, fake_lights, halt),
                                   daemon=True)
            hit.start()
            hits.append(hit)
            if clip is None or fake_speaker:
                if clip is not None:
                    devmode.said(f"{word} ({semis:+d})", via="echo")
                halt.wait(secs)
            else:
                path = _to_wav(clip, rate)
                try:
                    played = dev is not None and speech._play_on_device(path, dev)
                    if not played:
                        import subprocess
                        subprocess.run(["afplay", str(path)], check=False,
                                       timeout=30)
                finally:
                    path.unlink(missing_ok=True)
            _state["takes_done"] = i + 1
            halt.wait(GAP_S)
    finally:
        speech._mark_speaking(time.time() + 0.3)
        # No hit may paint after the room is put back.
        for hit in hits[-2:]:
            hit.join(1.0)
        if not halt.is_set():
            time.sleep(0.15)
        express._restore(saved)
        _state.update(running=False, ended=time.time())


def _run(word: str, emoji: str, halt: threading.Event | None = None) -> None:
    halt = halt or threading.Event()
    try:
        with _lock:
            if halt.is_set():
                return                  # stopped while it waited its turn
            _state.clear()
            _state.update(running=True, word=word, emoji=emoji,
                          since=time.time(), takes=takes_for(word), takes_done=0)
            try:
                _perform(word, emoji, halt)
            except Exception as e:
                _state.update(running=False, error=f"{type(e).__name__}: {e}")
    finally:
        if halt in _halts:
            _halts.remove(halt)


def start(word: str, emoji: str) -> dict:
    """Say it and light it, off-thread. The caller has already put it on the
    screen. Returns at once so the Telegram tool call does."""
    global _thread
    word = str(word or "").strip()[:MAX_WORD]
    emoji = str(emoji or "").strip()[:MAX_EMOJI]
    if not word and not emoji:
        raise ValueError("echo needs a word or an emoji")
    halt = threading.Event()
    _halts.append(halt)
    _thread = threading.Thread(target=_run, args=(word, emoji, halt), daemon=True,
                               name="echo")
    _thread.start()
    return {"ok": True, "word": word, "emoji": emoji, "takes": takes_for(word),
            "seconds": hold_for(word)}


def stop(timeout: float = 4.0) -> dict:
    """End the echo now: no more takes, and the lights go back as they were.
    A take that is already sounding ends by itself (under a second). Answers
    when the room is put back: {"ok", "stopped": one was playing}."""
    live = list(_halts)
    for halt in live:
        halt.set()
    t = _thread
    if not live or t is None or not t.is_alive():
        return {"ok": True, "stopped": False}
    t.join(timeout)
    return {"ok": True, "stopped": True, "restored": not t.is_alive()}


def wait(timeout: float = 20.0) -> None:
    """For the tests and the QA walk: block until the performance ends."""
    t = _thread
    if t:
        t.join(timeout=timeout)


def status() -> dict:
    out = dict(_state)
    out["running"] = bool(_thread and _thread.is_alive())
    return out
