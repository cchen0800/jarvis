"""Sound-reactive lighting driven by a microphone (the iPhone, via Camo or
Continuity Camera).

Only LAN lights react. Each frame is a UDP packet, which is free and instant;
the same thing over the cloud API would be far too slow and would burn the
entire daily quota in about a minute.

The level is normalised against a decaying rolling peak rather than a fixed
gain, so it looks right whether the room is quiet talking or loud music without
anyone tuning a threshold.
"""
from __future__ import annotations

import threading
import time

from . import config, express, lan, lights

SAMPLE_RATE = 48000
BLOCK = 2048                 # ~43 ms per analysis window
UPDATE_HZ = 22               # light frames per second
SILENCE_LEVEL = 0.004        # below this we treat the room as quiet
IDLE_AFTER = 2.5             # seconds of quiet before easing down
PEAK_DECAY = 0.9985          # rolling peak bleeds off so it re-scales
SMOOTHING = 0.35             # 0 = jittery, 1 = frozen

# Frequency split, in Hz. Bass drives red, mids green, highs blue.
BANDS = ((20, 250), (250, 2000), (2000, 12000))

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_state: dict = {}


def _pick_device(sd, preferred: str | None) -> tuple[int | None, str]:
    devices = sd.query_devices()
    inputs = [(i, d) for i, d in enumerate(devices) if d["max_input_channels"] > 0]
    if not inputs:
        raise RuntimeError("no audio input devices at all")
    if preferred:
        for i, d in inputs:
            if preferred.lower() in d["name"].lower():
                return i, d["name"]
        raise RuntimeError(f"no input matching {preferred!r}. "
                           f"Have: {', '.join(d['name'] for _, d in inputs)}")
    # Prefer the phone; a Teams virtual device is never what we want.
    for want in ("camo", "iphone", "continuity"):
        for i, d in inputs:
            if want in d["name"].lower():
                return i, d["name"]
    return inputs[0][0], inputs[0][1]["name"]


def _run(device: int | None, name: str, targets: list[dict], saved: dict,
         max_seconds: float) -> None:
    import numpy as np
    import sounddevice as sd

    ips = [t["ip"] for t in targets]
    for ip in ips:
        lan.turn(ip, True)

    freqs = np.fft.rfftfreq(BLOCK, 1 / SAMPLE_RATE)
    band_masks = [(freqs >= lo) & (freqs < hi) for lo, hi in BANDS]
    window = np.hanning(BLOCK)

    peak = 0.02
    smooth_level = 0.0
    smooth_rgb = np.zeros(3)
    last_sound = time.time()
    last_frame = 0.0
    last_colour = None
    began = time.time()
    frames = 0

    def callback(indata, frame_count, time_info, status):
        nonlocal peak, smooth_level, smooth_rgb, last_sound, last_frame, frames
        if _stop.is_set():
            raise sd.CallbackStop

        mono = indata[:, 0] if indata.ndim > 1 else indata
        if len(mono) < BLOCK:
            return
        chunk = mono[:BLOCK] * window

        rms = float(np.sqrt((chunk ** 2).mean()))
        peak = max(rms, peak * PEAK_DECAY, 0.005)
        level = min(1.0, rms / peak)

        spectrum = np.abs(np.fft.rfft(chunk))
        energies = np.array([float(spectrum[m].mean()) if m.any() else 0.0
                             for m in band_masks])
        total = energies.sum()
        rgb = energies / total if total > 1e-9 else np.array([0.34, 0.33, 0.33])

        smooth_level += (level - smooth_level) * (1 - SMOOTHING)
        smooth_rgb += (rgb - smooth_rgb) * (1 - SMOOTHING)

        if rms > SILENCE_LEVEL:
            last_sound = time.time()

        now = time.time()
        if now - last_frame < 1.0 / UPDATE_HZ:
            return
        last_frame = now
        frames += 1

        quiet_for = now - last_sound
        if quiet_for > IDLE_AFTER:
            # Ease down to a dim glow instead of flickering on noise floor.
            brightness, colour = 6, (60, 40, 90)
        else:
            brightness = int(6 + smooth_level * 94)
            boost = smooth_rgb / max(smooth_rgb.max(), 1e-6)
            colour = tuple(int(min(255, c * 255)) for c in boost)

        nonlocal last_colour
        for ip in ips:
            lan.brightness(ip, brightness, repeat=1)
        # Colour packets are only worth sending when the mix actually shifts;
        # brightness alone carries the beat and halves the packet rate.
        if last_colour is None or max(abs(a - b) for a, b in zip(colour, last_colour)) > 12:
            for ip in ips:
                lan.color(ip, *colour, repeat=1)
            last_colour = colour

        _state.update(level=round(smooth_level, 3), brightness=brightness,
                      colour=colour, quiet=quiet_for > IDLE_AFTER, frames=frames)

    try:
        with sd.InputStream(device=device, channels=1, samplerate=SAMPLE_RATE,
                            blocksize=BLOCK, dtype="float32", callback=callback):
            while not _stop.is_set():
                if max_seconds and time.time() - began > max_seconds:
                    break
                time.sleep(0.1)
    except Exception as e:
        _state["error"] = f"{type(e).__name__}: {e}"
    finally:
        express._restore(saved)
        _state["running"] = False


def start(device_name: str | None = None, max_seconds: float = 0) -> dict:
    """Begin reacting to sound. max_seconds=0 means run until stopped."""
    global _thread
    import sounddevice as sd

    with _lock:
        if _thread and _thread.is_alive():
            return {"ok": True, "already": True, **_state}

        device, name = _pick_device(sd, device_name)

        targets = [t for t in express._ambient_targets() if t["transport"] == "lan"]
        if not targets:
            return {"ok": False,
                    "error": "sound reaction needs LAN lights; none are available"}

        saved = express._snapshot([t["name"] for t in targets])
        _stop.clear()
        _state.clear()
        _state.update(running=True, device=name,
                      lights=[t["name"] for t in targets])
        _thread = threading.Thread(target=_run,
                                   args=(device, name, targets, saved, max_seconds),
                                   daemon=True)
        _thread.start()
        return {"ok": True, "started": True, "device": name,
                "lights": [t["name"] for t in targets]}


def stop() -> dict:
    global _thread
    with _lock:
        thread = _thread
    if not (thread and thread.is_alive()):
        return {"ok": True, "was_running": False}
    _stop.set()
    thread.join(timeout=5)
    with _lock:
        _thread = None
    return {"ok": True, "was_running": True, "frames": _state.get("frames", 0)}


def status() -> dict:
    with _lock:
        running = bool(_thread and _thread.is_alive())
    return {"running": running, **_state}


def devices() -> list[dict]:
    import sounddevice as sd
    return [{"index": i, "name": d["name"], "channels": d["max_input_channels"]}
            for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
