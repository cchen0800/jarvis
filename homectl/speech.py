"""Speak text on an AirPlay speaker (HomePod) using macOS TTS + pyatv."""
from __future__ import annotations

import asyncio
import os
import subprocess
import tempfile
import time
from pathlib import Path

from . import config

_QUIET_VOICE_DEFAULT = None   # macOS system voice

# The ears daemon reads this file and stays deaf while the timestamp inside is
# in the future. AirPlay keeps playing ~2 s after playback returns here, so
# every route pads the end stamp with SPEAK_TAIL_S.
SPEAK_FLAG = config.APP_DIR / "var" / "speaking_until"
SPEAK_TAIL_S = float(config.ENV.get("SPEAK_TAIL_S", "2.5"))


def _mark_speaking(until: float) -> None:
    try:
        SPEAK_FLAG.write_text(f"{until:.2f}")
    except Exception:
        pass


def synthesize(text: str, voice: str | None = None, rate: int | None = None) -> Path:
    path = Path(tempfile.gettempdir()) / f"homectl-{os.getpid()}-{abs(hash(text)) % 99999}.wav"
    cmd = ["say", "--file-format=WAVE", "--data-format=LEI16@44100", "-o", str(path)]
    if voice:
        cmd += ["-v", voice]
    if rate:
        cmd += ["-r", str(rate)]
    cmd.append(text)
    subprocess.run(cmd, check=True, capture_output=True, timeout=90)
    return path


_SPEAKER_IPS: dict[str, str] = {}


def _match(found, want: str):
    for conf in found:
        if conf.name.strip().lower() == want:
            return conf
    for conf in found:
        if want in conf.name.strip().lower():
            return conf
    return None


async def _find(loop, speaker: str):
    """Resolve a speaker, trying its last known IP first (a targeted scan takes
    ~1 s; a full network scan takes 6 s and used to run on every announcement)."""
    import pyatv
    want = speaker.strip().lower()

    ip = _SPEAKER_IPS.get(want) or config.read_state().get("speaker_ips", {}).get(want)
    if ip:
        conf = _match(await pyatv.scan(loop, hosts=[ip], timeout=2.5), want)
        if conf:
            return conf

    found = await pyatv.scan(loop, timeout=6)
    conf = _match(found, want)
    if conf:
        _SPEAKER_IPS[want] = str(conf.address)
        st = config.read_state()
        st.setdefault("speaker_ips", {})[want] = str(conf.address)
        config.write_state(st)
        return conf
    names = ", ".join(c.name for c in found) or "none found"
    raise ValueError(f"No speaker named {speaker!r}. Visible: {names}")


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


def _play_on_device(audio: Path, want: str) -> bool:
    """Play a WAV on a specific CoreAudio output (the TV over HDMI) without
    touching the system output, so music stays on the HomePod."""
    try:
        import wave

        import numpy as np
        import sounddevice as sd
        want = want.strip().lower()
        dev = None
        for i, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] > 0 and want in d["name"].lower():
                dev = i
                break
        if dev is None:
            return False
        with wave.open(str(audio), "rb") as w:
            frames = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
            if w.getnchannels() > 1:
                frames = frames.reshape(-1, w.getnchannels())
            sd.play(frames, w.getframerate(), device=dev, blocking=True)
        return True
    except Exception:
        return False


def _tv_ready() -> bool:
    """The TV renders the Mini's HDMI audio only while it shows the Mini's
    input. Anything else (other input, TV off, adb down) means fall back."""
    try:
        from . import firetv
        return firetv._showing_hdmi()
    except Exception:
        return False


def _say_system(text: str, voice: str | None, rate: int | None) -> dict:
    """Play through the Mini's system output (the HomePod once it is selected
    in Sound settings). Ducks Spotify around the announcement. No pyatv."""
    audio = synthesize(text, voice or _QUIET_VOICE_DEFAULT, rate)
    resumed = False
    try:
        dev = config.ENV.get("SPEECH_DEVICE", "")
        if dev and _tv_ready():
            _mark_speaking(time.time() + 120)
            try:
                played = _play_on_device(audio, dev)
            finally:
                _mark_speaking(time.time() + float(
                    config.ENV.get("SPEAK_TAIL_LOCAL_S", "0.7")))
            if played:
                return {"ok": True, "speaker": dev, "said": text}
        try:
            from . import spotify
            if spotify.TOKENS.exists() and spotify.current().get("playing"):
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
    finally:
        audio.unlink(missing_ok=True)


def say(text: str, speaker: str | None = None, volume: float | None = None,
        voice: str | None = None, rate: int | None = None) -> dict:
    if not text or not text.strip():
        raise ValueError("Nothing to say.")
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


async def _scan(loop):
    import pyatv
    found = await pyatv.scan(loop, timeout=6)
    return [{"name": c.name, "address": str(c.address),
             "model": str(c.device_info.model)} for c in found]


def speakers() -> list[dict]:
    return asyncio.run(_scan(asyncio.get_event_loop_policy().new_event_loop()))
