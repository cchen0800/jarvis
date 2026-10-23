"""Speak text on an AirPlay speaker (HomePod) using macOS TTS + pyatv."""
from __future__ import annotations

import asyncio
import hashlib
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import airplay, config, devmode

_QUIET_VOICE_DEFAULT = None   # macOS system voice

# The ears daemon reads this file and stays deaf while the timestamp inside is
# in the future. AirPlay keeps playing ~2 s after playback returns here, so
# every route pads the end stamp with SPEAK_TAIL_S.
SPEAK_FLAG = config.APP_DIR / "var" / "speaking_until"
SPEAK_TAIL_S = float(config.ENV.get("SPEAK_TAIL_S", "2.5"))
SPEECH_CACHE = config.APP_DIR / "var" / "speech_cache"
_SPEAK_WRITE_ERROR_REPORTED = False
_SPEAK_WRITE_ERROR_LOCK = threading.Lock()


def _mark_speaking(until: float) -> bool:
    """Publish the microphone gate, reporting a broken gate once per process."""
    global _SPEAK_WRITE_ERROR_REPORTED
    try:
        SPEAK_FLAG.write_text(f"{until:.2f}")
        return True
    except Exception as exc:
        with _SPEAK_WRITE_ERROR_LOCK:
            if not _SPEAK_WRITE_ERROR_REPORTED:
                _SPEAK_WRITE_ERROR_REPORTED = True
                print(f"speech: cannot write speaking flag: {exc}",
                      file=sys.stderr)
        return False


def clear_stale_speaking_flag(now: float | None = None,
                              max_future_s: float = 10.0) -> bool:
    """Clear a provisional playback stamp left behind by a dead server.

    Real tail stamps are only a few seconds ahead. Playback paths first write
    a two-minute provisional deadline, however, so a daemon killed mid-line
    used to restart with its microphone deliberately deaf for the remainder.
    A new server owns no playback from the dead process and may clear only that
    obviously provisional value.
    """
    now = time.time() if now is None else now
    try:
        until = float(SPEAK_FLAG.read_text())
    except Exception:
        return False
    if until <= now + max_future_s:
        return False
    if not _mark_speaking(0.0):
        return False
    print(f"speech: cleared stale speaking flag {until - now:.0f}s ahead",
          file=sys.stderr)
    return True


_KOKORO = None
_KOKORO_LOCK = threading.Lock()


def _kokoro():
    """Load the local Kokoro TTS once and keep it warm (onnxruntime, ~0.7 s
    load, then faster than realtime). Model files live in var/models/."""
    global _KOKORO
    with _KOKORO_LOCK:
        if _KOKORO is None:
            from kokoro_onnx import Kokoro
            models = config.APP_DIR / "var" / "models"
            _KOKORO = Kokoro(str(models / "kokoro-v1.0.onnx"),
                             str(models / "voices-v1.0.bin"))
        return _KOKORO


def _tmp_wav() -> Path:
    return Path(tempfile.gettempdir()) / (
        f"homectl-{os.getpid()}-{threading.get_ident()}-{time.time_ns()}.wav")


def _synth_kokoro(text: str) -> Path:
    import soundfile as sf
    from . import settings
    audio, sr = _kokoro().create(
        text,
        voice=config.ENV.get("KOKORO_VOICE", "bm_george"),
        speed=float(settings.get("speech_speed")))
    path = _tmp_wav()
    sf.write(str(path), audio, sr)
    return path


ELEVEN_API = "https://api.elevenlabs.io/v1"


def _eleven_request(path: str, body: dict | None = None,
                    query: dict | None = None, timeout: float = 25.0) -> bytes:
    import urllib.parse
    import urllib.request
    key = config.ENV.get("ELEVENLABS_API_KEY", "")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY missing from .env")
    url = ELEVEN_API + path + ("?" + urllib.parse.urlencode(query)
                               if query else "")
    import json as _json
    req = urllib.request.Request(
        url, data=_json.dumps(body).encode() if body is not None else None,
        headers={"xi-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def eleven_voices() -> list[dict]:
    """The account's voice library, for auditioning."""
    import json as _json
    data = _json.loads(_eleven_request("/voices"))
    out = []
    for v in data.get("voices", []):
        labels = v.get("labels") or {}
        out.append({"name": v.get("name"), "id": v.get("voice_id"),
                    "accent": labels.get("accent"), "age": labels.get("age"),
                    "gender": labels.get("gender"),
                    "use": labels.get("use_case") or labels.get("description")})
    return out


# The account's voice library, cached. Picking a voice out loud must not pay
# a round trip to ElevenLabs in the middle of a spoken turn.
_CATALOG: dict = {"at": 0.0, "voices": []}


def voice_catalog(fresh: bool = False) -> list[dict]:
    if fresh or not _CATALOG["voices"] or time.time() - _CATALOG["at"] > 600:
        _CATALOG["voices"] = eleven_voices()
        _CATALOG["at"] = time.time()
    return _CATALOG["voices"]


def short_name(full: str) -> str:
    """ElevenLabs names carry a blurb: "Eric - Smooth, Trustworthy". Chris says
    "Eric". Both dashes appear in the library, so split on either."""
    for sep in (" - ", " \u2013 ", " \u2014 "):
        if sep in full:
            return full.split(sep, 1)[0].strip()
    return full.strip()


def _key(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def match_voice(name: str, voices: list[dict] | None = None) -> dict | None:
    """Find a voice by the name Chris says. Exact short name wins, then a
    prefix, then anywhere in the full name, so "the smooth one" still lands."""
    want = _key(name)
    if not want:
        return None
    voices = voices if voices is not None else voice_catalog()
    for test in (lambda v: _key(short_name(v["name"])) == want,
                 lambda v: _key(short_name(v["name"])).startswith(want),
                 lambda v: want in _key(v["name"])):
        for v in voices:
            if test(v):
                return v
    return None


def set_voice(name: str) -> dict:
    """Change the voice Jarvis speaks in. Refuses an unknown name with the
    list, rather than picking something close and surprising him."""
    from . import settings
    voices = voice_catalog()
    hit = match_voice(name, voices)
    if hit is None:
        return {"ok": False, "error": f"no voice called {name!r}",
                "choices": [short_name(v["name"]) for v in voices]}
    settings.update({"voice_id": hit["id"], "engine": "elevenlabs"})
    return {"ok": True, "voice": short_name(hit["name"]),
            "gender": hit.get("gender"), "accent": hit.get("accent"),
            "id": hit["id"]}


def current_voice() -> dict:
    """Who he sounds like right now."""
    from . import settings
    want = settings.get("voice_id")
    for v in voice_catalog():
        if v["id"] == want:
            return {"voice": short_name(v["name"]), "gender": v.get("gender"),
                    "accent": v.get("accent"), "id": v["id"]}
    return {"voice": None, "id": want}


def _synth_eleven(text: str, voice_id: str | None = None) -> Path:
    """Render one line with ElevenLabs. Asks for raw PCM (no decoder needed);
    if the account's plan refuses that format, falls back to mp3 and converts
    with afconvert, which ships with macOS."""
    from . import settings
    voice_id = voice_id or settings.get("voice_id")
    if not voice_id:
        raise RuntimeError("no ElevenLabs voice chosen")
    body = {"text": text,
            "model_id": config.ENV.get("ELEVEN_MODEL", "eleven_flash_v2_5"),
            "voice_settings": {
                "stability": float(config.ENV.get("ELEVEN_STABILITY", "0.4")),
                "similarity_boost": float(
                    config.ENV.get("ELEVEN_SIMILARITY", "0.75")),
                "speed": float(settings.get("speech_speed"))}}
    path = _tmp_wav()
    try:
        raw = _eleven_request(f"/text-to-speech/{voice_id}", body,
                              {"output_format": "pcm_24000"})
        import wave
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(24000)
            w.writeframes(raw)
        return path
    except Exception:
        mp3 = _eleven_request(f"/text-to-speech/{voice_id}", body,
                              {"output_format": "mp3_44100_128"})
        src = path.with_suffix(".mp3")
        src.write_bytes(mp3)
        try:
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@44100",
                            str(src), str(path)],
                           check=True, capture_output=True, timeout=30)
        finally:
            src.unlink(missing_ok=True)
        return path


def synthesize(text: str, voice: str | None = None, rate: int | None = None) -> Path:
    # Engines degrade rather than go silent: ElevenLabs (network, paid) falls
    # back to Kokoro (local), which falls back to the macOS voice.
    from . import settings
    engine = settings.get("engine")
    if not voice:
        if engine == "elevenlabs":
            try:
                return _synth_eleven(text)
            except Exception:
                pass
        if engine in ("elevenlabs", "kokoro"):
            try:
                return _synth_kokoro(text)
            except Exception:
                pass
    path = _tmp_wav()
    cmd = ["say", "--file-format=WAVE", "--data-format=LEI16@44100", "-o", str(path)]
    if voice:
        cmd += ["-v", voice]
    if rate:
        cmd += ["-r", str(rate)]
    cmd.append(text)
    subprocess.run(cmd, check=True, capture_output=True, timeout=90)
    return path


def _cached_audio(text: str, voice: str | None = None,
                  rate: int | None = None) -> Path:
    """Render once, then reuse the WAV so common acknowledgments start fast."""
    # The engine, its voice, and the speed are part of the key, or a cached
    # phrase would keep playing in the old voice after Chris changes one.
    from . import settings
    engine = (f"{settings.get('engine')}|{settings.get('voice_id')}"
              f"|{settings.get('speech_speed'):.2f}"
              f"|{config.ENV.get('KOKORO_VOICE', '')}")
    key = hashlib.sha256(
        f"{engine}\0{voice or ''}\0{rate or ''}\0{text}".encode()).hexdigest()[:24]
    path = SPEECH_CACHE / f"{key}.wav"
    if path.exists():
        return path
    SPEECH_CACHE.mkdir(parents=True, exist_ok=True)
    rendered = synthesize(text, voice, rate)
    try:
        try:
            rendered.replace(path)
        except OSError:
            if not path.exists():
                raise
        return path
    finally:
        rendered.unlink(missing_ok=True)


# Speaker names and addresses live in airplay. The pyatv route below still
# connects per line; announce() below keeps one link open instead.
_match = airplay.match


async def _find(loop, speaker: str):
    """Resolve a speaker, trying its last known address first."""
    return await airplay.find(speaker)


async def _play(path: Path, speaker: str, volume: float | None):
    import pyatv
    loop = asyncio.get_running_loop()
    conf = await _find(loop, speaker)
    atv = await pyatv.connect(conf, loop)
    prior = None
    try:
        if volume is not None:
            # atv.audio.volume is a PROPERTY, not a coroutine. Calling it raises
            # TypeError, which previously aborted the whole volume block and left
            # every announcement playing at the speaker's existing level.
            try:
                prior = float(atv.audio.volume)
            except Exception:
                prior = None
            await atv.audio.set_volume(max(0.0, min(100.0, float(volume))))
            await asyncio.sleep(0.4)   # let the speaker apply it before audio starts
        await atv.stream.stream_file(str(path))
        if prior is not None:
            try:
                await atv.audio.set_volume(prior)
            except Exception:
                pass
        return conf.name
    finally:
        atv.close()


# ---------------------------------------------------------- persistent output
# One stream per device, opened once and kept open. Opening a fresh stream per
# sentence made HDMI pop at every boundary ("crackly"): the TV mutes and
# unmutes around each stream start. A live stream that plays zeros between
# sentences never gives it the chance.

_OUT = {"stream": None, "dev": None, "buf": bytearray(),
        "lock": threading.Lock(), "last": 0.0}
_OUT_RATE = 48000
_FADE = int(_OUT_RATE * 0.004)          # 4 ms edge ramps kill residual clicks
# Every open and close of the stream goes through this. earcon() and the
# sentence player are different threads and used to race here: each opened a
# stream while the other's was still running, and two live streams drain the
# one shared buffer. Each device then gets alternate slices of the same line,
# which is what the voice coming out of the Mini and the TV at once, both of
# them static, actually was.
_STREAM_LOCK = threading.RLock()
# The TV's power or input moved, so the open stream is on the wrong device.
# Set by tv_route_changed(); cleared by _refresh_devices().
_DEVICES_STALE = [False]
# How long a silent stream may hold its device. The stream is persistent so
# that HDMI does not pop between sentences, but held forever it also outlives
# the TV: Chris powers the panel off with the remote, CoreAudio tears the
# device down under a stream nobody closed, and the noise that comes back when
# he powers it on is that corpse. Nothing calls tv_route_changed() for a remote
# press, so the only reliable release is time. Far longer than a pause between
# sentences, far shorter than a TV goes dark for.
_OUT_IDLE_S = float(config.ENV.get("SPEECH_STREAM_IDLE_S", "45"))
_REAPER = [None]


def _out_callback(outdata, frames, time_info, status) -> None:
    want = frames * 2
    with _OUT["lock"]:
        take = bytes(_OUT["buf"][:want])
        del _OUT["buf"][:want]
    if len(take) < want:
        take += b"\x00" * (want - len(take))
    outdata[:] = take


def _close_stream() -> None:
    """Drop the open stream and make sure it is really dead.

    Order matters. The reference goes first, so nothing can hand the dying
    stream out; abort() then cuts the callback synchronously instead of
    draining; and a close() that raises still leaves the slot empty. The old
    code closed best-effort and kept the reference, so a close that failed
    (the TV's HDMI device vanishes the moment the panel sleeps) left a live
    stream pulling from the shared buffer beside its replacement.

    The buffer goes too: samples rendered for one device must not replay on
    the next one."""
    with _STREAM_LOCK:
        stream, _OUT["stream"], _OUT["dev"] = _OUT["stream"], None, None
        if stream is None:
            return
        for step in (stream.abort, stream.close):
            try:
                step()
            except Exception:
                pass
        with _OUT["lock"]:
            _OUT["buf"].clear()


def _refresh_devices() -> None:
    """Let go of the output device after the TV's power or input moved.

    Closing is all we do. The obvious next step is re-initialising PortAudio,
    because it reads CoreAudio's device table once and never looks again, so
    an index cached from boot can name an output the sleeping TV took away.
    We tried that and it cost the room its ears: Pa_Terminate invalidates
    EVERY stream in the process, and ears.py holds the StreamCam open in the
    same process as this code. Turning the TV off killed the microphone with
    `Invalid stream pointer`. There is no safe process-wide re-init while
    anything else is capturing, so a stale table is the lesser problem: the
    voice falls back to the Mac's own speaker and says the line."""
    if not _DEVICES_STALE[0]:
        return
    with _STREAM_LOCK:
        if not _DEVICES_STALE[0]:
            return
        _DEVICES_STALE[0] = False
        _close_stream()


def _reap_idle_stream() -> None:
    """Close the stream once it has been silent for _OUT_IDLE_S."""
    while True:
        time.sleep(1.0)
        with _STREAM_LOCK:
            if _OUT["stream"] is None:
                _REAPER[0] = None
                return
            idle = time.time() - _OUT["last"] > _OUT_IDLE_S
            with _OUT["lock"]:
                idle = idle and not _OUT["buf"]
            if idle:
                _close_stream()
                _REAPER[0] = None
                return


def _out_stream(dev: int):
    """The open stream for this device, building it on first use."""
    import sounddevice as sd
    with _STREAM_LOCK:
        _OUT["last"] = time.time()
        if _OUT["stream"] is not None and _OUT["dev"] == dev:
            return _OUT["stream"]
        _close_stream()
        stream = sd.RawOutputStream(samplerate=_OUT_RATE, channels=1,
                                    dtype="int16", device=dev,
                                    callback=_out_callback)
        stream.start()
        _OUT.update(stream=stream, dev=dev)
        if _REAPER[0] is None and _OUT_IDLE_S > 0:
            _REAPER[0] = threading.Thread(target=_reap_idle_stream, daemon=True)
            _REAPER[0].start()
        return stream


_EARCON = {"pcm": None}


def earcon(kind: str = "heard") -> None:
    """A short tone straight into the open stream: the instant confirmation
    that he heard you. No network, no TTS, no file read after the first call,
    so it lands in about a millisecond while the model is still thinking."""
    import numpy as np
    if _EARCON["pcm"] is None:
        # Two soft sine blips, quiet and short. Deliberately not a beep: it
        # sits under the voice that follows rather than announcing itself.
        def blip(freq, ms, amp):
            n = int(_OUT_RATE * ms / 1000)
            t = np.arange(n) / _OUT_RATE
            env = np.minimum(1.0, np.minimum(np.arange(n), n - np.arange(n))
                             / (0.012 * _OUT_RATE))
            return np.sin(2 * np.pi * freq * t) * env * amp
        gap = np.zeros(int(_OUT_RATE * 0.035))
        tone = np.concatenate([blip(660, 70, 0.16), gap, blip(880, 90, 0.13)])
        _EARCON["pcm"] = (tone * 32767).astype(np.int16).tobytes()
    try:
        with _STREAM_LOCK:
            # Join the stream that is already open rather than picking a
            # target. This runs on the wake-word thread, so choosing again
            # here could move the device under a line that is mid-play.
            if _OUT["stream"] is None:
                idx, _ = _output_target()
                if idx is None:
                    return
                _out_stream(idx)
            with _OUT["lock"]:
                _OUT["buf"].extend(_EARCON["pcm"])
    except Exception:
        pass


# ------------------------------------------------------------ where voice goes
# Two outputs, in order of preference: the TV while it is really showing the
# Mini, and otherwise the Mac's own speaker. The room is never silent because
# one of them happens to be off.
# Match on the model name alone, not "Mac mini Speakers". macOS localises the
# device: on the Mini it is "Mac mini的揚聲器", so every English name missed it
# and the voice fell through to afplay on whatever Sound settings pointed at.
# The model name is the one part that survives the locale.
NEAR_DEVICES = config.ENV.get(
    "SPEECH_DEVICE_NEAR", "Mac mini,Mac Studio,MacBook,iMac,Built-in Output")


def _find_output(want: str):
    """Index of the first output device whose name contains want."""
    import sounddevice as sd
    want = want.strip().lower()
    if not want:
        return None
    for i, d in enumerate(sd.query_devices()):
        if d["max_output_channels"] > 0 and want in d["name"].lower():
            return i
    return None


def _resolve_output(want: str):
    idx = _find_output(want)
    if idx is not None:
        return idx
    if devmode.faking("tv"):
        # No TV on this machine. Use its own speakers so the pipeline, the
        # rate and the timing stay exactly the ones the Mini will run.
        return _default_output()
    return None


def _near_output():
    """The Mac's own speaker: the output that works with the TV off. Tries
    each configured name in turn, because the built-in device is called
    something different on every model."""
    for want in NEAR_DEVICES.split(","):
        idx = _find_output(want)
        if idx is not None:
            return idx
    if devmode.faking("tv"):
        return _default_output()
    return None


def _device_label(idx: int) -> str:
    try:
        import sounddevice as sd
        return str(sd.query_devices()[idx]["name"])
    except Exception:
        return f"output {idx}"


def _output_target() -> tuple[int | None, str]:
    """The output this line belongs on, and the name to report.

    The TV wins whenever it is awake on the Mini's input, because that is
    where Chris is looking. The moment it is not, the voice moves to the
    Mac's own speaker rather than to whatever Sound settings happen to point
    at, which used to be the HomePod or the sleeping TV, i.e. silence."""
    _refresh_devices()
    tv = config.ENV.get("SPEECH_DEVICE", "")
    if tv and _tv_ready():
        idx = _resolve_output(tv)
        if idx is not None:
            return idx, tv
    idx = _near_output()
    if idx is not None:
        return idx, _device_label(idx)
    return None, ""


def stop_playback() -> None:
    """Cut whatever is playing on the per-device path, mid-word. Dropping the
    buffer silences the persistent stream inside one block. The afplay
    fallback path cannot be cut; that is accepted."""
    with _OUT["lock"]:
        _OUT["buf"].clear()
    try:
        import sounddevice as sd
        sd.stop()
    except Exception:
        pass
    # The announcement link streams from its own thread; cut that too.
    for link in list(_LINKS.values()):
        link.stop()
    _mark_speaking(time.time() + 0.2)


def _play_on_device(audio: Path, dev: int) -> bool:
    """Play a WAV on one specific CoreAudio output (the TV over HDMI, or the
    Mac's own speaker) without touching the system output, so music stays on
    the HomePod."""
    try:
        import wave

        import numpy as np
        with wave.open(str(audio), "rb") as w:
            frames = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            rate = w.getframerate()
            if w.getnchannels() > 1:
                frames = frames.reshape(-1, w.getnchannels()).mean(axis=1)
        # Everything joins the one running stream at one rate, so the engines
        # (ElevenLabs 24 kHz, macOS 44.1 kHz) can differ without a reopen.
        if rate != _OUT_RATE and len(frames):
            n = int(len(frames) * _OUT_RATE / rate)
            frames = np.interp(np.linspace(0, len(frames) - 1, n),
                               np.arange(len(frames)),
                               frames.astype(np.float32))
        pcm = np.asarray(frames, dtype=np.float32)
        if len(pcm) > 2 * _FADE:
            ramp = np.linspace(0.0, 1.0, _FADE, dtype=np.float32)
            pcm[:_FADE] *= ramp
            pcm[-_FADE:] *= ramp[::-1]
        clip = np.clip(pcm, -32767, 32767).astype(np.int16).tobytes()
        _out_stream(dev)
        with _OUT["lock"]:
            _OUT["buf"].extend(clip)
        # Block like sd.play did, so SentenceSpeaker keeps its pacing. A
        # cleared buffer (barge-in) ends the wait early.
        while True:
            with _OUT["lock"]:
                left = len(_OUT["buf"])
            if left == 0:
                break
            time.sleep(0.03)
        time.sleep(0.05)
        return True
    except Exception:
        # Drop whatever was queued. The caller retries this line on another
        # device, and half of it must not still be playing here when it does.
        _close_stream()
        return False


def _default_output():
    """This machine's selected output. The simulated room speaks through it,
    so the whole TV pipeline runs unchanged with no TV attached."""
    try:
        import sounddevice as sd
        idx = sd.default.device[1]
        return idx if idx is not None and idx >= 0 else None
    except Exception:
        return None


# Asking the TV what it is showing costs two adb calls (~1 s on the slow path).
# SentenceSpeaker asks once per sentence, which put a whole second of dead air
# between clauses. The answer cannot change inside one answer, so cache it.
_TV_READY_TTL = float(config.ENV.get("TV_READY_TTL_S", "4.0"))
# How many probes have to disagree with the standing answer before the voice
# moves. Only applies to a change homectl did not make itself.
_TV_CONFIRM = int(config.ENV.get("TV_READY_CONFIRM", "2"))
# [checked at, answer, trust the next probe, disagreeing probes so far]
_TV_READY = [0.0, False, True, 0]


def _tv_ready(fresh: bool = False) -> bool:
    """The TV renders the Mini's HDMI audio only while it shows the Mini's
    input. Anything else (other input, TV off, adb down) means fall back.

    An unprompted change of answer has to be said twice. When Chris powers the
    panel on with the remote, adb answers unreliably for several seconds while
    it reconnects, and every flip moved the voice to a different device. A
    change homectl made itself calls tv_route_changed(), which trusts the next
    probe outright, so a deliberate input switch is still immediate."""
    if devmode.faking("tv"):
        return True      # the simulated TV is always showing the Mini
    now = time.time()
    if not fresh and now - _TV_READY[0] < _TV_READY_TTL:
        return _TV_READY[1]
    try:
        from . import firetv
        # The Mini's input specifically: any-hdmi used to pass while the TV sat
        # on an empty socket, and voice went nowhere.
        ready = firetv._showing_hdmi(firetv.MINI_HW)
    except Exception:
        ready = False
    _TV_READY[3] = 0 if ready == _TV_READY[1] else _TV_READY[3] + 1
    if _TV_READY[2] or _TV_READY[3] >= _TV_CONFIRM:
        answer, _TV_READY[3] = ready, 0
    else:
        answer = _TV_READY[1]
    _TV_READY[0], _TV_READY[1], _TV_READY[2] = time.time(), answer, False
    return answer


def tv_route_changed() -> None:
    """Anything that switches the TV's input or power calls this, so the next
    line asks the panel again instead of trusting a stale answer, and takes
    that answer at face value. The device list is stale too: the Mini's HDMI
    output comes and goes with the panel."""
    _TV_READY[0], _TV_READY[2], _TV_READY[3] = 0.0, True, 0
    _DEVICES_STALE[0] = True


def _play_system_audio(audio: Path, text: str) -> dict:
    """Play a rendered WAV on the TV when it is showing the Mini, and on the
    Mac's own speaker when it is not."""
    resumed = False
    if devmode.ACTIVE:
        devmode.said(text, via="tv" if devmode.faking("tv") else "real")
    dev, name = _output_target()
    if dev is not None:
        _mark_speaking(time.time() + 120)
        try:
            played = _play_on_device(audio, dev)
            if not played:
                # The TV's HDMI output can be gone by the time we open it.
                # Say the line on the Mac's own speaker rather than falling
                # through to afplay, which targets the system output, i.e.
                # the same dead TV.
                near = _near_output()
                if near is not None and near != dev:
                    dev, name = near, _device_label(near)
                    played = _play_on_device(audio, dev)
        finally:
            _mark_speaking(time.time() + float(
                config.ENV.get("SPEAK_TAIL_LOCAL_S", "0.7")))
        if played:
            return {"ok": True, "speaker": name, "said": text}
    try:
        from . import spotify
        if (not devmode.faking("music") and spotify.TOKENS.exists()
                and spotify.current().get("playing")):
            spotify.pause()
            resumed = True
    except Exception:
        resumed = False
    _mark_speaking(time.time() + 120)
    try:
        subprocess.run(["afplay", str(audio)], check=True, timeout=120)
    finally:
        _mark_speaking(time.time() + SPEAK_TAIL_S)
    if resumed:
        try:
            from . import spotify
            spotify.play()
        except Exception:
            pass
    return {"ok": True, "speaker": "system output", "said": text}


def _say_system(text: str, voice: str | None, rate: int | None) -> dict:
    """Play through the Mini's system output (the HomePod once it is selected
    in Sound settings). Ducks Spotify around the announcement. No pyatv."""
    audio = synthesize(text, voice or _QUIET_VOICE_DEFAULT, rate)
    try:
        return _play_system_audio(audio, text)
    finally:
        audio.unlink(missing_ok=True)


def say_cached(text: str, speaker: str | None = None,
               voice: str | None = None, rate: int | None = None) -> dict:
    """Speak a short repeated phrase without paying macOS TTS startup again."""
    if config.ENV.get("SPEECH_ROUTE", "") != "system":
        return say(text, speaker=speaker, voice=voice, rate=rate)
    audio = _cached_audio(text, voice or _QUIET_VOICE_DEFAULT, rate)
    return _play_system_audio(audio, text)


def prewarm(texts: list[str]) -> None:
    """Populate the short-phrase cache in the background at service start."""
    if config.ENV.get("SPEECH_ROUTE", "") != "system":
        return
    for text in dict.fromkeys(t.strip() for t in texts if t.strip()):
        try:
            _cached_audio(text, _QUIET_VOICE_DEFAULT, None)
        except Exception:
            pass


class SentenceSpeaker:
    """Queue complete streamed sentences while the model keeps generating."""

    _END = re.compile(r"[.!?][\"']?(?:\s+|$)")
    # The first thing he says should leave as soon as it is a speakable
    # phrase, not when the sentence finally lands a full stop. Waiting for
    # punctuation on a long opening line cost most of a second of dead air.
    _CLAUSE = re.compile(r"[,;:][\"']?\s+")
    FIRST_MIN_WORDS = 3

    def __init__(self, speaker: str | None = None) -> None:
        self.speaker = speaker
        self.buffer = ""
        self.streamed = ""
        self.spoke_real = False   # anything said yet that was not an offer
        self.submitted: list[str] = []
        self.errors: list[str] = []
        self._render_queue: queue.Queue[str | None] = queue.Queue()
        self._play_queue: queue.Queue[tuple[str, Path | None] | None] = queue.Queue()
        self._render_thread = threading.Thread(
            target=self._render_worker, daemon=True)
        self._play_thread = threading.Thread(
            target=self._play_worker, daemon=True)
        self._render_thread.start()
        self._play_thread.start()

    def _render_worker(self) -> None:
        from . import style
        while True:
            sentence = self._render_queue.get()
            if sentence is None:
                self._play_queue.put(None)
                return
            # Sentence by sentence, so a streamed answer drops the offer
            # without waiting to find out it was the last one. `say` applies
            # the same rule for every path that does not stream, and the
            # SPEECH_ROUTE=system branch below never reaches `say`.
            #
            # `spoke_real` is the streaming form of no_offer's last guard: an
            # offer is dropped once something worth hearing has gone out, and
            # kept when it is all there is, because a question is a poor
            # answer and silence is a worse one.
            if style.is_offer(sentence):
                if self.spoke_real:
                    continue
            elif sentence.strip():
                self.spoke_real = True
            try:
                if config.ENV.get("SPEECH_ROUTE", "") == "system":
                    audio = synthesize(sentence, _QUIET_VOICE_DEFAULT, None)
                else:
                    audio = None
                self._play_queue.put((sentence, audio))
            except Exception as e:
                self.errors.append(str(e))

    def _play_worker(self) -> None:
        while True:
            item = self._play_queue.get()
            if item is None:
                return
            sentence, audio = item
            try:
                if audio:
                    try:
                        _play_system_audio(audio, sentence)
                    finally:
                        audio.unlink(missing_ok=True)
                else:
                    say(sentence, speaker=self.speaker)
            except Exception as e:
                self.errors.append(str(e))

    def cancel(self) -> None:
        """Barge-in: drop every queued sentence and cut the one playing."""
        self.cancelled = True
        for q_ in (self._render_queue, self._play_queue):
            while True:
                try:
                    q_.get_nowait()
                except queue.Empty:
                    break
        self._render_queue.put(None)
        stop_playback()

    def feed(self, delta: str) -> None:
        if not delta or getattr(self, "cancelled", False):
            return
        self.streamed += delta
        self.buffer += delta
        while True:
            match = self._END.search(self.buffer)
            if not match and not self.submitted:
                clause = self._CLAUSE.search(self.buffer)
                if clause and len(self.buffer[:clause.end()].split()) >= self.FIRST_MIN_WORDS:
                    match = clause
            if not match:
                return
            sentence = self.buffer[:match.end()].strip()
            self.buffer = self.buffer[match.end():]
            if sentence:
                self.submitted.append(sentence)
                self._render_queue.put(sentence)

    def finish(self, final_text: str) -> dict:
        if getattr(self, "cancelled", False):
            self._render_thread.join(timeout=10)
            self._play_thread.join(timeout=10)
            return {"ok": False, "sentences": len(self.submitted),
                    "errors": ["cancelled"]}
        final_text = final_text.strip()
        if not self.streamed:
            remainder = final_text
        elif final_text == self.streamed.strip():
            remainder = self.buffer.strip()
        else:
            # The final SDK message is authoritative. If no sentence has begun,
            # discard preview deltas; otherwise finish only their unsent tail.
            remainder = (final_text if not self.submitted else self.buffer.strip())
        if remainder:
            self.submitted.append(remainder)
            self._render_queue.put(remainder)
        self._render_queue.put(None)
        self._render_thread.join(timeout=120)
        self._play_thread.join(timeout=120)
        return {"ok": not self.errors,
                "sentences": len(self.submitted),
                "errors": self.errors}


def say(text: str, speaker: str | None = None, volume: float | None = None,
        voice: str | None = None, rate: int | None = None) -> dict:
    if not text or not text.strip():
        raise ValueError("Nothing to say.")
    # Every spoken path converges here, so the house style is applied once
    # rather than trusted to each caller. An em dash also makes the voice
    # engine pause in a place a person would not.
    from . import style
    text = style.plain(text)
    # "Anything else?" and its costumes. The persona file bans them and the
    # model wrote six of them into one evening's exam anyway, so the rule gets
    # a floor under it here. See style.no_offer.
    text = style.no_plumbing(style.no_offer(text))
    if devmode.faking("speaker") and config.ENV.get("SPEECH_ROUTE", "") != "system":
        # No HomePod on this machine: render it locally instead of scanning
        # the network for an AirPlay target that is not here.
        devmode.said(text, via="sim-speaker")
        return _say_system(text, voice, rate)
    if config.ENV.get("SPEECH_ROUTE", "") == "system":
        return _say_system(text, voice, rate)
    speaker = speaker or config.DEFAULT_SPEAKER
    if volume is None:
        volume = config.DEFAULT_ANNOUNCE_VOLUME
    audio = synthesize(text, voice or _QUIET_VOICE_DEFAULT, rate)
    try:
        _mark_speaking(time.time() + 120)
        try:
            name = asyncio.run(_play(audio, speaker, volume))
        finally:
            _mark_speaking(time.time() + SPEAK_TAIL_S)
        return {"ok": True, "speaker": name, "said": text}
    finally:
        audio.unlink(missing_ok=True)


def hush(asked: bool = False) -> str:
    """Why the room must not speak now, or "" when it may.

    Off is off for every voice, asked or not. Quiet hours hold back only what
    nobody asked for; an answer to Chris speaks at any hour. say() and
    announce() read neither switch, and ambient.announce always read both,
    so the doors that came straight here did not: /say, the MCP say tool and
    the pilot's narration spoke through the off switch and at 3 AM
    (2026-10-21 audit). Those doors ask this first."""
    from . import standby
    if standby.is_off():
        return "Jarvis is off"
    if not asked:
        from . import ambient
        if ambient.is_quiet():
            return "quiet hours"
    return ""


# ------------------------------------------------------------ announcements
# Anything nobody talks back to (the brief, a timer, a message) goes to the
# room speaker over one kept-open AirPlay link, and falls back to say()'s TV
# path when the speaker is not there. Conversation never comes here: AirPlay
# runs ~2 s behind and cannot be cut mid-word, so an answer on it is an answer
# Chris cannot interrupt. Under SPEECH_ROUTE=system (the Mini since
# 2026-09-03) announcements take the TV path too; see far_speaker.
_LINKS: dict[str, airplay.Link] = {}
_LINKS_LOCK = threading.Lock()
_FAR_DOWN = [False]     # the speaker failed last time; say so once per streak


def far_speaker(speaker: str | None = None) -> str:
    """The AirPlay speaker announcements go to, or "" when they stay on the
    TV path: nothing configured, a dev profile that must not scan the
    bedroom's network for a speaker that is not here, or SPEECH_ROUTE=system.

    Chris, 2026-09-03: everything Jarvis says plays where the picture is. The
    HomePod had been carrying the brief, the timers and a browser job's
    ending ("API Error: 529 Overloaded", read out loud) while conversation
    went to the TV, so his voice came from two places. With the system route
    the HomePod is for music. A caller that names a speaker still gets it.
    """
    want = (speaker or "").strip()
    if not want:
        if config.ENV.get("SPEECH_ROUTE", "") == "system":
            return ""
        want = config.ENV.get("ANNOUNCE_SPEAKER", "").strip()
    if not want or devmode.faking("speaker"):
        return ""
    return want


def _link(speaker: str) -> airplay.Link:
    with _LINKS_LOCK:
        link = _LINKS.get(speaker.lower())
        if link is None:
            link = airplay.Link(speaker, volume=config.DEFAULT_ANNOUNCE_VOLUME)
            _LINKS[speaker.lower()] = link
        return link


def far_status() -> dict:
    """What the announcement link is doing, for /health and the exam."""
    want = far_speaker()
    link = _LINKS.get(want.lower()) if want else None
    if link is None:
        return {"speaker": want or None, "connected": False}
    return link.status()


def announce(text: str, speaker: str | None = None, volume: float | None = None,
             voice: str | None = None, rate: int | None = None) -> dict:
    """Say something nobody talks back to.

    Announcements ride the kept-open link to ANNOUNCE_SPEAKER (the HomePod).
    When the speaker cannot be reached, the same rendered clip goes down
    say()'s TV path instead, so a missing HomePod costs nothing but the
    better sound. The result says which happened.
    """
    far = far_speaker(speaker)
    if not far:
        return say(text, speaker=speaker, volume=volume, voice=voice, rate=rate)
    if not text or not text.strip():
        raise ValueError("Nothing to say.")
    from . import style
    text = style.no_plumbing(style.no_offer(style.plain(text)))
    audio = synthesize(text, voice or _QUIET_VOICE_DEFAULT, rate)
    try:
        link = _link(far)
        _mark_speaking(time.time() + 120)
        try:
            name = link.play(audio, volume=volume)
        except Exception as e:
            # Release the gate the far attempt held; the TV path stamps its own.
            _mark_speaking(time.time())
            if not _FAR_DOWN[0]:
                _FAR_DOWN[0] = True
                print(f"announce: {far} unreachable ({e}); using the TV path",
                      file=sys.stderr)
            out = _play_system_audio(audio, text)
            out["fell_back_from"] = far
            out["error"] = str(e)
            return out
        _mark_speaking(time.time() + SPEAK_TAIL_S)
        if _FAR_DOWN[0]:
            _FAR_DOWN[0] = False
            print(f"announce: {far} is back", file=sys.stderr)
        return {"ok": True, "speaker": name, "said": text, "via": "airplay"}
    finally:
        audio.unlink(missing_ok=True)


async def _scan():
    import pyatv
    # The loop pyatv scans on must be the one this coroutine is running on.
    # Handing it a freshly built loop while asyncio.run drove a different one
    # made every scan die with "attached to a different loop", so listing
    # speakers has been failing outright, not slowly.
    found = await pyatv.scan(asyncio.get_running_loop(), timeout=6)
    return [{"name": c.name, "address": str(c.address),
             "model": str(c.device_info.model)} for c in found]


def speakers() -> list[dict]:
    return asyncio.run(_scan())
