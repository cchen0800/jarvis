"""The living room TV: a Fire TV, worked over adb as the bedroom's is.

The TV is "Chris's Fire TV" (model AFTDEC012E, Fire OS 8), at
LIVING_FIRETV_ADDR (default 192.168.1.161:5555). ADB Debugging is on and the
Mini is allowed on it since 2026-10-04. The Jarvis PC (the P3) is on HDMI 2
and the PS5 is on HDMI 3.

This module answers in the same shape as `lgtv.py`, which was built first
for an LG that turned out to be someone else's TV. `server.py` and the phone
page read that shape, so they did not have to change. On a dev run the
pretend TV is still the one in `lgtv.py`.

Fire OS names an HDMI socket by a hardware id, and the ids here are not the
bedroom's: HW2, HW3 and HW4 are HDMI 1, 2 and 3. The phone sees HDMI_1 to
HDMI_3.

Nothing here runs on a timer. Every call follows a press on the phone.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

from . import config, devmode, lgtv

ADB = "/opt/homebrew/bin/adb"
ADDR = config.ENV.get("LIVING_FIRETV_ADDR", "192.168.1.161:5555")
STORE = Path.home() / ".config" / "jarvis-livingroom" / "firetv.json"
SERVICE = "com.mediatek.tis/.HdmiInputService/"
PLAYER = ("com.amazon.tv.inputpreference.service/"
          "com.amazon.tv.inputpreference.player.PassthroughPlayerActivity")
PASSTHROUGH = "content://android.media.tv/passthrough/" + "com.mediatek.tis%2F.HdmiInputService%2F{hw}"
HW = {"HDMI_1": "HW2", "HDMI_2": "HW3", "HDMI_3": "HW4"}
ID = {hw: name for name, hw in HW.items()}
ROLES = {"pc": "HDMI_2", "ps5": "HDMI_3"}
TIMEOUT = 8
WAKE_WAIT = 30
OFF_SETTLE = 20
PAIR_WAIT = 60
# This TV refuses every input request adb can make (tried 2026-10-04), so the
# phone is given no inputs to offer. `on()` still asks for the Jarvis PC and
# reads back where the TV landed.
CAN_SWITCH = False

# One shell call reads the panel, the app in front and the live input.
_READ = ('dumpsys display | grep -m1 mScreenState; '
         'dumpsys activity activities | grep -m1 ResumedActivity; '
         'dumpsys tv_input | sed -n "/sessionStateMap/,\\$p" | grep -m1 "inputId:"')

_lock = threading.Lock()
_waking = threading.Lock()
_wake = {"at": 0.0, "ok": None}
_pairing = {"on": False}
_allowed = {"at": 0.0, "ok": False}


class Unreachable(Exception):
    pass


def _faked() -> bool:
    return devmode.faking("lgtv")


def _read() -> dict:
    try:
        data = json.loads(STORE.read_text())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write(patch: dict) -> dict:
    data = {**_read(), **patch}
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    tmp.chmod(0o600)
    tmp.replace(STORE)
    return data


def _roles() -> dict:
    saved = _read()
    return {"pc": saved.get("pc") or ROLES["pc"], "ps5": saved.get("ps5") or ROLES["ps5"]}


# ------------------------------------------------------------------ the link

def _run(*args: str, timeout: float = TIMEOUT) -> tuple[int, str]:
    p = subprocess.run([ADB, *args], capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _down(code: int, out: str) -> bool:
    """True when adb did not reach the TV at all. A shell command that only
    found nothing (grep exits 1) reached it."""
    low = out.lower()
    return any(w in low for w in ("device offline", "not found", "unauthorized", "no devices",
                                  "failed to connect", "connection refused", "closed",
                                  "cannot connect", "timed out"))


def _adb(*args: str, retry: bool = True) -> str:
    try:
        code, out = _run("-s", ADDR, *args)
    except subprocess.TimeoutExpired:
        code, out = 1, "timed out"
    if _down(code, out):
        if retry:
            try:
                _run("connect", ADDR, timeout=5)
            except Exception:
                pass
            return _adb(*args, retry=False)
        raise Unreachable(out.strip()[:160] or "no answer")
    return out


def _key(name: str) -> None:
    _adb("shell", "input", "keyevent", name)


def _state() -> str:
    """How adb sees the TV: "device" when allowed, "unauthorized" while the
    TV still asks, "" when it is not on the list."""
    try:
        _, out = _run("devices", timeout=5)
    except Exception:
        return ""
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == ADDR:
            return parts[1]
    return ""


# -------------------------------------------------------------- what it says

def _inputs(roles: dict) -> list[dict]:
    out = []
    for name in HW:
        label = "HDMI " + name[-1]
        out.append({"id": name, "label": label, "connected": True,
                    "name": "Jarvis" if name == roles["pc"] else "PS5" if name == roles["ps5"] else label})
    return out


def _read_tv() -> dict:
    out = _adb("shell", _READ)
    roles = _roles()
    lit = "mScreenState=ON" in out.replace(" ", "") and "ON_SUSPEND" not in out
    current = None
    if "PassthroughPlayerActivity" in out or "inputpreference.player" in out:
        current = next((ID[hw] for hw in ID if (SERVICE + hw) in out), None)
    inputs = _inputs(roles)
    # A TV told to sleep can read ON for a moment on its way down, so our
    # own Off is forgotten only after that moment has passed.
    off_at = _read().get("off_at")
    if lit and off_at and time.time() - off_at > OFF_SETTLE:
        _write({"off_at": None})
    showing = next((i["name"] for i in inputs if i["id"] == current), "an app on the TV")
    return {"ok": True, "reachable": True, "paired": True, "on": lit,
            "input": current if lit else None, "showing": showing if lit else "",
            "pc_input": roles["pc"], "ps5_input": roles["ps5"], "can_wake": True,
            "inputs": inputs if CAN_SWITCH else []}


def _failed(e: Exception) -> dict:
    off_at = _read().get("off_at")
    return {"ok": False, "reachable": False, "paired": paired(), "can_wake": True,
            "on": False if off_at else None, "error": str(e)[:160],
            "said": "The living room TV is off." if off_at
            else "The living room TV is not answering."}


def paired() -> bool:
    """True once the TV has allowed this machine. Asked of adb at most once
    in 30 seconds, and remembered after the first yes."""
    if _faked():
        return lgtv.paired()
    if _read().get("allowed"):
        return True
    if time.time() - _allowed["at"] > 30:
        _allowed.update(at=time.time(), ok=_state() == "device")
        if _allowed["ok"]:
            _write({"allowed": True, "addr": ADDR})
    return _allowed["ok"]


def status() -> dict:
    if _faked():
        return lgtv.status()
    if _pairing["on"]:
        return {"ok": False, "reachable": True, "paired": False, "pairing": True, "on": None,
                "said": "The living room TV is asking to allow Jarvis."}
    if not paired():
        return {"ok": False, "reachable": True, "paired": False, "on": None,
                "error": "The TV has not allowed this machine yet.",
                "said": "The living room TV needs one OK press first."}
    with _lock:
        try:
            return _read_tv()
        except Exception as e:
            return _failed(e)


# ------------------------------------------------------------------- presses

def _want(to: str) -> str | None:
    roles = _roles()
    key = "pc" if to in ("jarvis", "pc") else to
    return roles.get(key) or (to if to in HW else None)


def _switch(want: str) -> dict:
    """Ask the TV for one input and read back what it shows. The TV is the
    only one that says where it landed."""
    got = _read_tv()
    if got["on"] and got["input"] == want:
        return got
    _adb("shell", "am", "start", "-a", "android.intent.action.VIEW",
         "-d", PASSTHROUGH.format(hw=HW[want]), "-n", PLAYER, "-f", "0x10000000")
    for _ in range(12):
        time.sleep(0.5)
        got = _read_tv()
        if got["input"] == want:
            return got
    return {**got, "ok": False, "error": "The TV did not change input.",
            "said": "The living room TV stayed where it was."}


def switch(to: str) -> dict:
    if _faked():
        return lgtv.switch(to)
    want = _want(to)
    if not want:
        return {"ok": False, "error": "The TV has no input called that."}
    if not paired():
        return status()
    with _lock:
        try:
            return _switch(want)
        except Exception as e:
            return _failed(e)


def off() -> dict:
    if _faked():
        return lgtv.off()
    if not paired():
        return status()
    with _lock:
        try:
            if _read_tv()["on"]:
                _key("KEYCODE_SLEEP")
            _write({"off_at": time.time()})
            for _ in range(10):
                got = _read_tv()
                if not got["on"]:
                    return {**got, "on": False}
                time.sleep(0.5)
            return {**got, "ok": False, "error": "The TV did not turn off."}
        except Unreachable:
            # A TV that stops answering right after the sleep key went dark.
            if _read().get("off_at"):
                return {"ok": True, "reachable": False, "paired": True, "on": False,
                        "can_wake": True, "said": "The living room TV is off."}
            return _failed(Unreachable("no answer"))
        except Exception as e:
            return _failed(e)


def on(to: str | None = "pc", wait: float = WAKE_WAIT) -> dict:
    """Wake the TV, and turn it to the Jarvis PC once its panel is lit.
    Pass `to=None` to wake it and leave the input where it was."""
    if _faked():
        return lgtv.on(to, wait)
    if not paired():
        return status()
    if not _waking.acquire(blocking=False):
        return {"ok": True, "reachable": False, "paired": True, "on": None, "landing": True,
                "said": "The living room TV is already waking."}
    _wake.update(at=time.time(), ok=None)
    deadline = time.time() + wait
    last: dict = {}
    try:
        while True:
            with _lock:
                try:
                    last = _read_tv()
                    if not last["on"]:
                        _key("KEYCODE_WAKEUP")
                        time.sleep(0.4)
                        last = _read_tv()
                    if last["on"]:
                        want = _want(to) if to else None
                        if want:
                            last = _switch(want)
                        _write({"off_at": None})
                        _wake.update(ok=True)
                        return last
                except Exception as e:
                    last = _failed(e)
            if time.time() >= deadline:
                break
            time.sleep(1.5)
        _wake.update(ok=False)
        return {**last, "ok": False, "error": "The TV did not wake.",
                "said": "The living room TV did not turn on."}
    finally:
        _waking.release()


def show_jarvis(wait: float = WAKE_WAIT) -> dict:
    """An app opened from the phone: the TV comes on and shows the Jarvis PC."""
    if _faked():
        return lgtv.show_jarvis(wait)
    return on("pc", wait)


def wake_state() -> str:
    if _faked():
        return lgtv.wake_state()
    if time.time() - _wake["at"] > 300:
        return ""
    return {None: "waking", True: "woke", False: "failed"}[_wake["ok"]]


def set_inputs(ps5: str | None = None, pc: str | None = None) -> dict:
    patch = {k: v for k, v in (("ps5", ps5), ("pc", pc)) if v in HW}
    return _write(patch) if patch else _read()


def pair() -> dict:
    """Connect to the TV. The first time, the TV asks "Allow USB debugging?"
    on its own screen; this waits up to a minute for the OK."""
    if _faked():
        return lgtv.pair()
    _pairing["on"] = True
    try:
        deadline = time.time() + PAIR_WAIT
        while time.time() < deadline:
            try:
                _run("connect", ADDR, timeout=5)
            except Exception:
                pass
            if _state() == "device":
                _write({"allowed": True, "addr": ADDR})
                _allowed.update(at=time.time(), ok=True)
                break
            time.sleep(2)
    finally:
        _pairing["on"] = False
    return status()


if __name__ == "__main__":
    import sys
    cmd = (sys.argv[1:] or ["status"])
    fn = {"status": status, "pair": pair, "on": on, "off": off}.get(cmd[0])
    print(json.dumps(switch(cmd[1]) if cmd[0] == "switch" and len(cmd) > 1 else fn() if fn
                     else {"error": "status | pair | on | off | switch pc|ps5|HDMI_n"}, indent=1))
