"""Music on the HomePod, by way of a Spotify player the room owns.

Chris, 2026-09-02: "music should come out the homepod." That sounds like a
routing setting and it is not one, for two reasons that took a while to pin
down.

The HomePod is not a Spotify Connect speaker. Spotify's own device list on
the Mini holds three computers and no HomePod, so no amount of asking the
Spotify API to "play over there" can reach it. The other way in is AirPlay,
and AirPlay wants a stream: pyatv can send the HomePod a file or a pipe, but
Spotify is neither.

The obvious fix is also worse than it looks. Making the HomePod the Mini's
system output would carry music AND Jarvis's voice, and AirPlay buffers about
two seconds and cannot be cut mid-word, so every interruption would arrive
late and unstoppable. Conversation stays on HDMI. Music and speech need
different roads.

So the room runs its own Spotify player. `librespot` signs in to Chris's
account and appears in the Spotify app like any other speaker; its audio,
instead of going to a sound card, comes back as raw samples, gets packed into
a stream, and goes to the HomePod over AirPlay:

    librespot --backend pipe        raw 16-bit 44.1k stereo samples
      -> pump()                     real samples, or silence for the gaps
      -> ffmpeg -f flac             a container pyatv's decoder can read
      -> pyatv stream_file          AirPlay to "Main Bedroom"

Once it is up nothing else changes: `spotify.play(device=...)` already takes a
device name, and this is one more name in the list. `spotify.music_device`
picks it when it is there and falls back when it is not.

Three things about the stream are load-bearing, and all three were measured
on 2026-09-02 rather than reasoned about:

1. **FLAC, not WAV.** A WAV header has to state a length, and a live stream
   has none. ffmpeg writes no length down a pipe and miniaudio, which pyatv
   decodes with, refuses to start at all (`DecodeError -17`). Writing the
   header here works, but the biggest promise a 32-bit size field can make is
   3.4 hours of samples, and Chris plays music for longer than that. FLAC
   states no total length, is lossless, and costs less wifi. It was tested to
   the real HomePod before this module was written.

2. **Silence is audio.** librespot stops writing when nothing is playing, and
   a starved AirPlay stream drops the connection, so the first song after a
   pause would arrive on a dead link. The pump hands out silence whenever
   librespot has nothing, which holds the link open.

3. **Backpressure does the pacing, and it has to.** Nothing here has a clock.
   pyatv reads at the audio rate, so ffmpeg's output pipe fills, so ffmpeg
   stops reading, so the pump's `drain()` blocks. That chain is what keeps
   injected silence from running minutes ahead of the music: without it, a
   long pause would queue silence at disk speed and the next song would play
   late.
"""
from __future__ import annotations

import asyncio
import shutil
import sys
import threading
import time
from pathlib import Path

from . import airplay, config

# The name Chris sees in Spotify, and the speaker the samples end up on.
DEVICE_NAME = config.ENV.get("AIRMUSIC_NAME", "Bedroom")
SPEAKER = config.ENV.get("AIRMUSIC_SPEAKER",
                         config.ENV.get("ANNOUNCE_SPEAKER", "Main Bedroom"))
# librespot's own volume starts here. Spotify is the knob after that.
INITIAL_VOLUME = int(config.ENV.get("AIRMUSIC_VOLUME", "55"))
# What the HomePod itself is set to while music plays. Spotify's volume rides
# on top, so this is the room's ceiling rather than a listening level.
SPEAKER_VOLUME = float(config.ENV.get("AIRMUSIC_SPEAKER_VOLUME", "45"))
BITRATE = config.ENV.get("AIRMUSIC_BITRATE", "320")

LIBRESPOT = (config.ENV.get("LIBRESPOT_BIN") or shutil.which("librespot")
             or "/opt/homebrew/bin/librespot")
FFMPEG = (config.ENV.get("FFMPEG_BIN") or shutil.which("ffmpeg")
          or "/opt/homebrew/bin/ffmpeg")
CACHE = config.APP_DIR / "var" / "librespot"

# librespot's pipe backend, in its own words: signed 16-bit, 44.1 kHz, stereo.
RATE, CHANNELS, BITS = 44100, 2, 16
FRAME = CHANNELS * BITS // 8
CHUNK = 8192
# How long to wait for librespot before deciding this moment is silence. Long
# enough not to punch a hole in a track that is merely being slow, short
# enough that a pause does not stall the AirPlay link.
STARVE_S = 0.25
# A link that dies gets rebuilt, but not in a tight loop.
RETRY_S = 5.0


def available() -> bool:
    """True when both halves of the pipeline are installed."""
    return bool(LIBRESPOT and Path(LIBRESPOT).exists()
                and FFMPEG and Path(FFMPEG).exists())


def missing() -> list[str]:
    """Which programs are not here, for an error worth reading."""
    out = []
    if not (LIBRESPOT and Path(LIBRESPOT).exists()):
        out.append("librespot")
    if not (FFMPEG and Path(FFMPEG).exists()):
        out.append("ffmpeg")
    return out


def signed_in() -> bool:
    """True when librespot has credentials cached, so it can start on its own.

    The one-time sign-in is Chris's to do, in his own browser: see `oauth_cmd`.
    Without it librespot is visible only on the local network and has to be
    handed a session by the Spotify app, which is not something a bedroom can
    do at three in the morning.
    """
    return (CACHE / "credentials.json").exists()


def oauth_cmd() -> str:
    """The one command Chris runs once, to let the room hold a Spotify login."""
    return (f'{LIBRESPOT} --name "{DEVICE_NAME}" --enable-oauth '
            f'--cache "{CACHE}" --backend pipe --device /dev/null')


class Bridge:
    """librespot on one end, the HomePod on the other, for as long as it runs.

    One thread and one event loop, the way `airplay.Link` does it: pyatv wants
    the scan, the connection and the stream on the same loop for the life of
    the process.
    """

    def __init__(self, name: str = DEVICE_NAME, speaker: str = SPEAKER) -> None:
        self.name = name
        self.speaker = speaker
        self.started_at = 0.0
        self.streams = 0             # AirPlay streams opened, for the log
        self.last_error = ""
        self.silence_s = 0.0         # how much silence the link has carried
        self.audio_s = 0.0           # and how much of it was music
        self._procs: list = []
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop = False

    # ------------------------------------------------------------ the pieces
    def _librespot_argv(self) -> list[str]:
        return [LIBRESPOT,
                "--name", self.name,
                "--backend", "pipe",          # no --device: stdout is ours
                "--format", "S16",
                "--bitrate", BITRATE,
                "--initial-volume", str(INITIAL_VOLUME),
                "--cache", str(CACHE),
                "--device-type", "speaker",
                # Spotify's slider should mean loudness, not gain staging.
                "--volume-ctrl", "linear"]

    def _ffmpeg_argv(self) -> list[str]:
        return [FFMPEG, "-hide_banner", "-loglevel", "error",
                "-f", "s16le", "-ar", str(RATE), "-ac", str(CHANNELS),
                "-i", "pipe:0",
                # -0 is the fastest FLAC setting. This is a wifi link inside
                # one room, not an archive: spend nothing on compression.
                "-f", "flac", "-compression_level", "0", "pipe:1"]

    async def _spawn(self, argv: list[str], stdin=None):
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=stdin,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE)
        self._procs.append(proc)
        asyncio.create_task(self._drain(proc, Path(argv[0]).name))
        return proc

    async def _drain(self, proc, who: str) -> None:
        """Read a child's stderr for the life of it.

        Twice load-bearing: a full stderr pipe would block the player, and
        "Bad credentials" is only ever said there.
        """
        while True:
            line = await proc.stderr.readline()
            if not line:
                return
            text = line.decode(errors="replace").rstrip()
            if any(w in text for w in ("ERROR", "WARN", "error", "credential")):
                print(f"{who}: {text}", file=sys.stderr)
                if "ERROR" in text or "error" in text:
                    self.last_error = f"{who}: {text}"[-200:]

    # -------------------------------------------------------------- the pump
    async def pump(self, src: asyncio.StreamReader, dst) -> None:
        """librespot's samples into the encoder, with silence for the gaps.

        Returns when librespot itself goes away, which is the one case that
        must not be papered over: the run loop rebuilds both halves.
        """
        quiet = b"\x00" * CHUNK
        while not self._stop:
            try:
                chunk = await asyncio.wait_for(src.read(CHUNK), STARVE_S)
            except asyncio.TimeoutError:
                chunk = quiet
                self.silence_s += len(quiet) / (RATE * FRAME)
            else:
                if not chunk:
                    return                  # the player is gone
                self.audio_s += len(chunk) / (RATE * FRAME)
            dst.write(chunk)
            # The whole pacing story, in one line. See note 3 at the top.
            await dst.drain()

    # --------------------------------------------------------------- the run
    async def _serve(self) -> None:
        pyatv = airplay._pyatv()
        CACHE.mkdir(parents=True, exist_ok=True)
        player = await self._spawn(self._librespot_argv())
        encoder = await self._spawn(self._ffmpeg_argv(),
                                    stdin=asyncio.subprocess.PIPE)
        feed = asyncio.create_task(self.pump(player.stdout, encoder.stdin))

        # Everything after the two processes start is inside the finally.
        # A HomePod that could not be found (NoSpeaker) used to skip it, and
        # each retry left a librespot and an ffmpeg running: two more every
        # 13 s while the speaker was away, on a Mini short of memory.
        atv = None
        try:
            conf = await airplay.find(self.speaker)
            atv = await pyatv.connect(conf, asyncio.get_running_loop())
            self.streams += 1
            try:
                await atv.audio.set_volume(SPEAKER_VOLUME)
            except Exception as e:
                print(f"airmusic: {self.speaker} volume not set ({e})",
                      file=sys.stderr)
            print(f"airmusic: {self.name} -> {conf.name} ({conf.address})",
                  file=sys.stderr)
            await atv.stream.stream_file(encoder.stdout)
        finally:
            feed.cancel()
            if atv is not None:
                atv.close()
            await self._kill()

    async def _kill(self) -> None:
        procs, self._procs = self._procs, []
        for proc in procs:
            if proc.returncode is None:
                try:
                    proc.kill()
                except Exception:
                    pass

    async def _forever(self) -> None:
        while not self._stop:
            try:
                await self._serve()
            except airplay.NoSpeaker as e:
                self.last_error = str(e)
                print(f"airmusic: {e}", file=sys.stderr)
            except asyncio.CancelledError:
                await self._kill()
                raise
            except Exception as e:
                self.last_error = f"{type(e).__name__}: {e}"
                print(f"airmusic: link died: {e}", file=sys.stderr)
                await self._kill()
            if self._stop:
                return
            await asyncio.sleep(RETRY_S)

    # -------------------------------------------------------------- the door
    def start(self) -> dict:
        if not available():
            raise RuntimeError(
                f"airmusic needs {' and '.join(missing())}; "
                "brew install librespot ffmpeg")
        if self._thread and self._thread.is_alive():
            return self.status()
        self._stop = False
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run_loop, name="airmusic", daemon=True)
        self._thread.start()
        self.started_at = time.time()
        return self.status()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._forever())
        except asyncio.CancelledError:
            pass
        finally:
            self._loop.close()

    def stop(self) -> dict:
        self._stop = True
        for proc in list(self._procs):
            if proc.returncode is None:
                try:
                    proc.kill()
                except Exception:
                    pass
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)
        return self.status()

    def status(self) -> dict:
        up = bool(self._thread and self._thread.is_alive())
        return {"up": up, "name": self.name, "speaker": self.speaker,
                "installed": available(), "missing": missing(),
                "signed_in": signed_in(),
                "streams": self.streams,
                "for_s": int(time.time() - self.started_at) if up else 0,
                "minutes_of_music": round(self.audio_s / 60, 1),
                "silence_s": int(self.silence_s),
                "error": self.last_error}


BRIDGE = Bridge()


def status() -> dict:
    return BRIDGE.status()


def start() -> dict:
    return BRIDGE.start()


def stop() -> dict:
    return BRIDGE.stop()
