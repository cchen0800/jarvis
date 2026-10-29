"""Fast keys for a Fire TV: one program that stays running on the TV.

`adb shell input keyevent` starts a Java program on the TV for each call.
That costs about 1.3 s on the bedroom TV and 2 to 5 s on the living room's,
before the key goes in. A Sender keeps one program running instead: the
scrcpy server (vendor/scrcpy/), started with no picture, no sound and no
power-on, only its key channel. A key is then 14 bytes on a socket through
an adb forward, and it lands in milliseconds.

- Only server.py turns this on (`enable()`), so each TV runs one copy at
  most. Every other process keeps the old way. It names the TVs that get
  it (TV_FAST_KEYS in .env, "bedroom,living"): none until a TV has had its
  trial, because the program stays running on a TV that is short of memory.
- A fault never loses a key. `send()` answers False, and the caller sends
  the key the old way. Every caller already reads the TV back after a key.
- The program on the TV does NOT end when its socket closes. A restart of
  server.py and a TV that sleeps each left one copy running. On 2026-10-28
  the living room TV held 33 copies (about 950 MB of its 1.8 GB), killed
  its own HDMI player for memory, and dropped the PS5 every half minute.
  So each start stops every copy left on the TV first (`_sweep`), and a
  running program checks the TV every TIDY_S for any copy but its own
  (`tidy`). A copy found there is a new leak, and the log says so.
- After a failed start it waits RETRY_S before it tries again, so a TV that
  refuses the program costs one try, not one per key.
"""
from __future__ import annotations

import os
import random
import select
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

VERSION = "5.0.1"
JAR = Path(__file__).resolve().parent.parent / "vendor" / "scrcpy" / f"scrcpy-server-v{VERSION}"
REMOTE = f"/data/local/tmp/jarvis-keys-{VERSION}.jar"
START_S = 8.0       # the program takes 1 to 3 s to start on these TVs
ANSWER_S = 4.0      # from the connection to the program's first byte
RETRY_S = 120.0
SEND_S = 2.0
# A copy of the program on the TV. The [S] keeps the pattern from matching
# the shell line that carries it, which pkill would stop too.
LEFTOVER = "com.genymobile.scrcpy.[S]erver"
TIDY_S = 600.0
# The living room TV's own killer starts on its apps when free swap falls
# under 215 MB (its log, 2026-10-28). Its HDMI player is one of those apps.
SWAP_LOW_MB = 210

# Android's numbers for the keys this repo sends. A name not here goes the
# old way, so a new key never breaks: it is only slow until it is listed.
KEYCODES = {
    "KEYCODE_UNKNOWN": 0, "KEYCODE_HOME": 3, "KEYCODE_BACK": 4,
    "KEYCODE_DPAD_UP": 19, "KEYCODE_DPAD_DOWN": 20, "KEYCODE_DPAD_LEFT": 21,
    "KEYCODE_DPAD_RIGHT": 22, "KEYCODE_DPAD_CENTER": 23,
    "KEYCODE_VOLUME_UP": 24, "KEYCODE_VOLUME_DOWN": 25, "KEYCODE_POWER": 26,
    "KEYCODE_ENTER": 66, "KEYCODE_MENU": 82,
    "KEYCODE_MEDIA_PLAY_PAUSE": 85, "KEYCODE_MEDIA_STOP": 86,
    "KEYCODE_MEDIA_NEXT": 87, "KEYCODE_MEDIA_PREVIOUS": 88,
    "KEYCODE_MEDIA_REWIND": 89, "KEYCODE_MEDIA_FAST_FORWARD": 90,
    "KEYCODE_MEDIA_PLAY": 126, "KEYCODE_MEDIA_PAUSE": 127,
    "KEYCODE_VOLUME_MUTE": 164, "KEYCODE_SETTINGS": 176,
    "KEYCODE_TV_INPUT": 178, "KEYCODE_SLEEP": 223, "KEYCODE_WAKEUP": 224,
}

_state: dict = {"enabled": False, "rooms": None}


def enable(rooms=None) -> None:
    """Turn it on in this process, for the TVs named (None: every TV)."""
    _state.update(enabled=True, rooms=None if rooms is None else frozenset(rooms))


def enabled(label: str | None = None) -> bool:
    rooms = _state["rooms"]
    return _state["enabled"] and (label is None or rooms is None or label in rooms)


def keycode(name: str) -> int | None:
    if name.isdigit():
        return int(name)
    return KEYCODES.get(name)


def message(code: int, action: int) -> bytes:
    """One key message, as the scrcpy server reads it: type 0 (a key),
    the action (0 down, 1 up), the key, the repeat count, the modifiers."""
    return struct.pack(">BBiii", 0, action, code, 0, 0)


def press(code: int) -> bytes:
    return message(code, 0) + message(code, 1)


def command(scid: int) -> str:
    return (f"CLASSPATH={REMOTE} app_process / com.genymobile.scrcpy.Server {VERSION}"
            f" scid={scid:08x} log_level=warn tunnel_forward=true"
            " video=false audio=false control=true"
            " send_device_meta=false send_dummy_byte=true"
            " cleanup=false power_on=false clipboard_autosync=false")


def tidy_script(scid: int) -> str:
    """For the TV's own shell: stop each copy of the program whose line does
    not carry this scid, then print the TV's free memory."""
    return (f"for p in $(pgrep -f '{LEFTOVER}'); do"
            f" tr '\\0' ' ' < /proc/$p/cmdline | grep -q 'scid={scid:08x}'"
            " || { kill $p && echo stopped $p; }; done;"
            " grep -E '^(MemAvailable|SwapFree):' /proc/meminfo; true")


class Sender:
    def __init__(self, adb: str, serial: str, label: str):
        self.adb = adb
        self.serial = serial
        self.label = label
        self._lock = threading.Lock()
        self._warming = threading.Lock()
        self._sock: socket.socket | None = None
        self._proc: subprocess.Popen | None = None
        self._port: int | None = None
        self._scid: int | None = None
        self._failed_at = 0.0
        self._tidying = threading.Lock()
        self._tidied_at = 0.0
        self.error = ""
        self.sent = 0
        self.starts = 0
        self.strays = 0
        self.memory: dict = {}

    # ------------------------------------------------------------ the API

    def send(self, names) -> bool:
        """True when every key went to the program on the TV. False means
        nothing was sent this way: send the keys the old way. Never raises:
        a fault here must cost speed, never a key."""
        try:
            return self._send(names)
        except Exception as e:
            self.error = f"send: {e}"[:160]
            return False

    def _send(self, names) -> bool:
        if not enabled(self.label):
            return False
        codes = [keycode(n) for n in names]
        if not codes or any(c is None for c in codes):
            return False
        # A key never waits for the program to start (1 to 8 s). It goes the
        # old way now, and the program starts behind it for the next key: on
        # 2026-10-23 a bedroom Off waited 11 s for a start after the TV slept.
        if not self._alive():
            self.warm()
            return False
        with self._lock:
            if not self._ready():
                return False
            try:
                self._sock.sendall(b"".join(press(c) for c in codes))
            except OSError as e:
                self._drop(f"send: {e}")
                return False
            self.sent += len(codes)
            return True

    def warm(self) -> None:
        """Start the program in the background, so the next key does not
        wait for it. Free when it already runs or a start failed lately."""
        if not enabled(self.label) or self._recently_failed():
            return
        # The link itself, not the process: an adb shell can outlive the
        # socket it carried, and then nothing would ever start it again.
        if self._alive():
            self._tidy_soon()
            return
        if not self._warming.acquire(blocking=False):
            return

        def run():
            try:
                with self._lock:
                    self._ready()
            finally:
                self._warming.release()
        threading.Thread(target=run, daemon=True, name=f"keysend-{self.label}").start()

    def close(self) -> None:
        with self._lock:
            self._drop("")

    def state(self) -> dict:
        return {"running": self._alive(), "sent": self.sent, "starts": self.starts,
                "strays": self.strays, "memory": self.memory, "error": self.error}

    def tidy(self) -> int | None:
        """Stop every copy of the program on the TV but this one, and read the
        TV's free memory. Answers how many processes it stopped, or None when
        it could not ask. The start's sweep should leave none to stop."""
        scid = self._scid
        if scid is None:
            return None
        try:
            out = self._adb("shell", tidy_script(scid), timeout=8)
        except Exception:
            return None
        stopped = 0
        for line in out.splitlines():
            parts = line.split()
            if parts[:1] == ["stopped"]:
                stopped += 1
            elif len(parts) >= 2 and parts[0] in ("MemAvailable:", "SwapFree:") and parts[1].isdigit():
                key = "available_mb" if parts[0] == "MemAvailable:" else "swap_free_mb"
                self.memory[key] = int(parts[1]) // 1024
        if stopped:
            self.strays += stopped
            print(f"keysend {self.label}: stopped {stopped} leftover processes on the TV",
                  file=sys.stderr)
        if self.memory.get("swap_free_mb", SWAP_LOW_MB) < SWAP_LOW_MB:
            print(f"keysend {self.label}: the TV is short of memory"
                  f" ({self.memory['swap_free_mb']} MB swap free) and may drop an input",
                  file=sys.stderr)
        return stopped

    def _tidy_soon(self) -> None:
        if time.time() - self._tidied_at < TIDY_S:
            return
        if not self._tidying.acquire(blocking=False):
            return
        self._tidied_at = time.time()

        def run():
            try:
                self.tidy()
            finally:
                self._tidying.release()
        threading.Thread(target=run, daemon=True, name=f"keysend-tidy-{self.label}").start()

    # ------------------------------------------------------------ the link

    def _recently_failed(self) -> bool:
        return time.time() - self._failed_at < RETRY_S

    def _alive(self) -> bool:
        s, p = self._sock, self._proc
        if s is None or p is None or p.poll() is not None:
            return False
        try:
            # The program sends nothing after its first byte, so anything
            # to read here is the socket closing.
            readable, _, _ = select.select([s], [], [], 0)
            if readable and not s.recv(64, socket.MSG_PEEK):
                return False
        except (OSError, ValueError):
            # ValueError: another thread closed the socket a moment ago, and
            # its number is -1 now. Read as gone, never thrown at a key.
            return False
        return True

    def _ready(self) -> bool:
        if self._alive():
            return True
        if self._sock is not None or self._proc is not None:
            self._drop("the TV program stopped")
        if self._recently_failed():
            return False
        try:
            self._start()
            return True
        except Exception as e:
            self._failed_at = time.time()
            self._drop(f"start: {e}")
            print(f"keysend {self.label}: {self.error}", file=sys.stderr)
            return False

    def _adb(self, *args: str, timeout: float = 8) -> str:
        p = subprocess.run([self.adb, "-s", self.serial, *args],
                           capture_output=True, text=True, timeout=timeout)
        if p.returncode != 0:
            raise RuntimeError(((p.stdout or "") + (p.stderr or "")).strip()[:160]
                               or f"adb {args[0]} failed")
        return p.stdout or ""

    def _push(self) -> None:
        size = JAR.stat().st_size
        try:
            there = self._adb("shell", f"stat -c %s {REMOTE} 2>/dev/null").strip()
        except RuntimeError:
            there = ""
        if there != str(size):
            self._adb("push", str(JAR), REMOTE, timeout=60)

    def _sweep(self) -> None:
        """Stop every copy of the program on the TV. One Sender per TV starts
        it, so a copy there before a start is a leftover. A sweep that fails
        never stops the start: the TV is then likely gone, and the start fails
        on its own."""
        try:
            self._adb("shell", f"pkill -f '{LEFTOVER}'; true", timeout=8)
        except Exception:
            pass

    def _start(self) -> None:
        self._push()
        self._sweep()
        # The Mini's pid in the top bits, so a program left on the TV can
        # be traced to the process that started it.
        scid = ((os.getpid() & 0xFFFF) << 15) | random.getrandbits(15)
        self._scid = scid
        # The first tidy waits a full TIDY_S: the sweep has just run.
        self._tidied_at = time.time()
        self._proc = subprocess.Popen(
            [self.adb, "-s", self.serial, "shell", command(scid)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._port = int(self._adb("forward", "tcp:0", f"localabstract:scrcpy_{scid:08x}").strip())
        deadline = time.time() + START_S
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError("the TV program quit as it started")
            s = socket.create_connection(("127.0.0.1", self._port), timeout=2)
            # adb takes the connection even before the program listens, and
            # then closes it at once. The program, once there, sends one byte.
            # A wait for that byte must not time out and retry: the program
            # takes one connection only, and a closed one ends it.
            s.settimeout(ANSWER_S)
            try:
                first = s.recv(1)
            except socket.timeout:
                s.close()
                raise RuntimeError("the TV program did not answer")
            if first == b"\x00":
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                s.settimeout(SEND_S)
                self._sock = s
                self.starts += 1
                self.error = ""
                print(f"keysend {self.label}: running", file=sys.stderr)
                return
            s.close()
            time.sleep(0.15)
        raise RuntimeError(f"the TV program did not start in {START_S:.0f} s")

    def _drop(self, why: str) -> None:
        if why:
            self.error = why
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._proc is not None:
            if self._proc.poll() is None:
                self._proc.terminate()
                try:
                    self._proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
            self._proc = None
        if self._port is not None:
            try:
                self._adb("forward", "--remove", f"tcp:{self._port}", timeout=4)
            except Exception:
                pass
            self._port = None
