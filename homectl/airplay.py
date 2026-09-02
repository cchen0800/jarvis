"""One AirPlay link per speaker, opened on first use and kept open.

An announcement is a burst: the brief is a dozen sentences, a timer is a line
and a follow-up. Every line used to pay pyatv's full price on its own, a scan
of the network (about 1 s to a remembered address, 6 s cold) and a fresh
connection, which put dead air between sentences and made the HomePod the
slow speaker. The link scans and connects once, streams each clip on that
connection, and lets go after ANNOUNCE_LINK_IDLE_S of silence so the speaker's
volume goes back to what Chris had.

pyatv opens and tears down the RTSP stream inside every stream_file call, so
an idle link holds no audio session: music from another sender is not blocked
while the link waits.

pyatv wants one event loop for the scan, the connection and every stream, so
the link owns a thread that runs that loop for the life of the process.
Callers block on play() the way they block on afplay.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import sys
import threading
from pathlib import Path

from . import config

IDLE_S = float(config.ENV.get("ANNOUNCE_LINK_IDLE_S", "90"))
# A targeted scan of one remembered address, then the whole network.
SCAN_KNOWN_S = 2.5
SCAN_ALL_S = 6.0
# A clip longer than this is not an announcement; something is stuck.
PLAY_TIMEOUT_S = 120.0
# The speaker needs a moment to apply a volume before audio starts.
VOLUME_SETTLE_S = 0.4

# Addresses seen this process, in front of the ones in the state file.


class NoSpeaker(LookupError, ValueError):
    """The named speaker is not on the network. Not worth a retry."""


_ADDRESSES: dict[str, str] = {}


def _pyatv():
    import pyatv
    return pyatv


def match(found, want: str):
    """The speaker whose name is `want`, else the first whose name contains it."""
    want = want.strip().lower()
    for conf in found:
        if conf.name.strip().lower() == want:
            return conf
    for conf in found:
        if want in conf.name.strip().lower():
            return conf
    return None


def known_address(want: str) -> str | None:
    """The address this speaker answered from last time, if any."""
    want = want.strip().lower()
    return (_ADDRESSES.get(want)
            or config.read_state().get("speaker_ips", {}).get(want))


def remember(want: str, address: str) -> None:
    """Keep the address so the next announcement scans one host, not the LAN."""
    want = want.strip().lower()
    _ADDRESSES[want] = address

    def _remember(state: dict) -> None:
        known = dict(state.get("speaker_ips") or {})
        known[want] = address
        state["speaker_ips"] = known

    try:
        config.mutate_state(_remember)
    except Exception:
        pass


async def find(speaker: str):
    """Resolve a speaker on the running loop: its last address first."""
    pyatv = _pyatv()
    loop = asyncio.get_running_loop()
    want = speaker.strip().lower()
    ip = known_address(want)
    if ip:
        conf = match(await pyatv.scan(loop, hosts=[ip], timeout=SCAN_KNOWN_S),
                     want)
        if conf:
            return conf
    found = await pyatv.scan(loop, timeout=SCAN_ALL_S)
    conf = match(found, want)
    if conf is None:
        names = ", ".join(c.name for c in found) or "none found"
        raise NoSpeaker(f"No speaker named {speaker!r}. Visible: {names}")
    remember(want, str(conf.address))
    return conf


class Link:
    """A connection to one AirPlay speaker that outlives the line it plays."""

    def __init__(self, speaker: str, volume: float | None = None,
                 idle_s: float = IDLE_S) -> None:
        self.speaker = speaker
        self.volume = volume          # the level announcements play at
        self.idle_s = idle_s
        self.opened = 0               # connections made, for the log and tests
        self.last_error = ""
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._atv = None
        self._name: str | None = None
        self._prior: float | None = None    # the speaker's level before us
        self._level: float | None = None    # the level we last set
        self._idle: asyncio.TimerHandle | None = None
        # One announcement at a time on one connection, or two callers
        # interleave their sentences on the speaker.
        self._lock = threading.Lock()

    # ------------------------------------------------------------ the thread
    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        if self._loop is None:
            self._loop = asyncio.new_event_loop()
            self._thread = threading.Thread(
                target=self._loop.run_forever, name=f"airplay:{self.speaker}",
                daemon=True)
            self._thread.start()
        return self._loop

    def _run(self, coro, timeout: float):
        fut = asyncio.run_coroutine_threadsafe(coro, self._ensure_loop())
        try:
            return fut.result(timeout=timeout)
        except concurrent.futures.TimeoutError:
            fut.cancel()
            raise TimeoutError(
                f"{self.speaker} did not finish in {timeout:.0f} s")

    # ------------------------------------------------------- inside the loop
    async def _open(self) -> None:
        if self._atv is not None:
            return
        pyatv = _pyatv()
        conf = await find(self.speaker)
        atv = await pyatv.connect(conf, asyncio.get_running_loop())
        self._atv, self._name = atv, conf.name
        self._level = None
        self.opened += 1
        try:
            # A property, not a coroutine. See speech._play for the bug.
            self._prior = float(atv.audio.volume)
        except Exception:
            self._prior = None

    async def _set_level(self, level: float | None) -> None:
        if level is None or level == self._level or self._atv is None:
            return
        try:
            await self._atv.audio.set_volume(max(0.0, min(100.0, float(level))))
            await asyncio.sleep(VOLUME_SETTLE_S)
            self._level = level
        except Exception as e:
            # Speaking matters more than the level it comes out at.
            print(f"airplay: {self.speaker}: volume not set ({e})",
                  file=sys.stderr)

    async def _close(self) -> None:
        self._cancel_idle()
        atv, self._atv = self._atv, None
        if atv is None:
            return
        if self._prior is not None and self._level is not None:
            try:
                await atv.audio.set_volume(self._prior)
            except Exception:
                pass
        self._prior = self._level = None
        try:
            pending = atv.close()
            if pending:
                await asyncio.wait(pending, timeout=5)
        except Exception:
            pass

    def _cancel_idle(self) -> None:
        if self._idle is not None:
            self._idle.cancel()
            self._idle = None

    def _arm_idle(self) -> None:
        self._cancel_idle()
        loop = asyncio.get_running_loop()
        self._idle = loop.call_later(
            self.idle_s, lambda: loop.create_task(self._close()))

    async def _play(self, path: Path, volume: float | None) -> str:
        for attempt in (1, 2):
            try:
                await self._open()
                await self._set_level(self.volume if volume is None else volume)
                await self._atv.stream.stream_file(str(path))
                self._arm_idle()
                return self._name or self.speaker
            except NoSpeaker:
                raise
            except Exception as e:
                # The connection can die between announcements: the speaker
                # rebooted, or another sender took it. Open a fresh one and
                # try the line once more before giving up on the speaker.
                self.last_error = f"{type(e).__name__}: {e}"
                await self._close()
                if attempt == 2:
                    raise
        raise RuntimeError("unreachable")

    async def _stop(self) -> None:
        if self._atv is not None:
            await self._atv.remote_control.stop()

    # ------------------------------------------------------------- the door
    def play(self, path: Path, volume: float | None = None,
             timeout: float = PLAY_TIMEOUT_S) -> str:
        """Stream one clip and block until it has been sent. Returns the
        speaker's own name. Raises when the speaker cannot be reached."""
        with self._lock:
            try:
                return self._run(self._play(Path(path), volume), timeout)
            except TimeoutError:
                self.close()
                raise

    def stop(self) -> None:
        """Cut the clip that is streaming now. Nothing to cut is not an error."""
        if self._atv is None:
            return
        try:
            self._run(self._stop(), 5)
        except Exception:
            pass

    def close(self) -> None:
        """Let the speaker go now rather than after the idle window."""
        if self._loop is None:
            return
        try:
            self._run(self._close(), 10)
        except Exception:
            pass

    @property
    def connected(self) -> bool:
        return self._atv is not None

    def status(self) -> dict:
        return {"speaker": self.speaker, "connected": self.connected,
                "name": self._name, "opened": self.opened,
                "last_error": self.last_error}
