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

The input changes with one request to the TV's own switch service
(`_direct`). The TV's input list hands its pick to that service, and the
service takes the same request from adb, so nothing opens on the screen. On
the real TV, 2026-10-11: 7 changes out of 7, in 1, 2, 7, 9, 10, 10 and 17
seconds. The request itself lands in 0.2 seconds. The wait is the TV: it has
1.8 GB of memory, and it often kills the helper program its service asks for
the list of inputs (`com.android.providers.tv`) and has to start it again.
The TV's own remote waits on the same thing.

Every other direct request is refused, so do not try these again: a start
of the TV's input player (needs TUNE_INPUT), its three "show inputs"
requests (LAUNCH_INPUTS, SET_UPDATE_INPUT_STATE), the Alexa switch receiver
(SEND_DATA_TO_ALEXA), the `amazoninputswitchservice` call (SET_INPUT_SWITCH),
the keys KEYCODE_TV_INPUT_HDMI_n, and a write to /dev/input.

The old way is kept for a TV that refuses the request: `_walk` opens the
input list the remote opens, reads it (`uiautomator dump` names each row and
says which one has focus), moves one read at a time, and presses OK only on a
row it has just read. That took 12 to 37 seconds on 2026-10-07, because each
key starts a program on the TV (1.5 seconds) and each read takes 2.4 or more.
The list picks the row with focus by itself after 5 seconds with no key.

Turning the TV to the PS5's socket wakes the PS5 over HDMI, and a PS5 that
has just woken pulls the TV back to itself once. That is the two of them,
not this module.

The phone's living room volume is this TV's own since 2026-10-13 ("the
volume", at the end).

A TV asleep for a while stops answering adb and ping, and only its Wi-Fi chip
still answers the network's address question (seen 2026-10-06, 10-12 and
10-15). A Wake-on-LAN packet to its card number wakes it: on 2026-10-15 at
22:05 it answered ping 2 seconds after one packet, adb a moment later, and
the panel was lit. So on() sends one when the TV does not answer.

Nothing here runs on a timer. Every call follows a press on the phone.
"""
from __future__ import annotations

import json
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

from . import config, devmode, keysend, lgtv

ADB = "/opt/homebrew/bin/adb"
ADDR = config.ENV.get("LIVING_FIRETV_ADDR", "192.168.1.161:5555")
STORE = Path.home() / ".config" / "jarvis-livingroom" / "firetv.json"
SERVICE = "com.mediatek.tis/.HdmiInputService/"
PLAYER = ("com.amazon.tv.inputpreference.service/"
          "com.amazon.tv.inputpreference.player.PassthroughPlayerActivity")
HW = {"HDMI_1": "HW2", "HDMI_2": "HW3", "HDMI_3": "HW4"}
ID = {hw: name for name, hw in HW.items()}
ROLES = {"pc": "HDMI_2", "ps5": "HDMI_3"}
TIMEOUT = 8
WAKE_WAIT = 30
OFF_SETTLE = 20
PAIR_WAIT = 60
# False gives the phone no inputs to offer. It was False from 2026-10-04 to
# 2026-10-06, while no input change worked on this TV.
CAN_SWITCH = True
# The TV's own input list hands its pick to this service.
SWITCHER = "com.amazon.tv.inputpreference.service/.KaminoInputSwitchService"
# Amazon's numbers for the HDMI sockets, as that service reads them.
TYPE = {"HDMI_1": 2, "HDMI_2": 3, "HDMI_3": 4}
# 12 to 17 seconds of reads. The slowest change seen took 17.
DIRECT_READS = 24
PANEL = "com.amazon.tv.quicksettings"
# One read of the panel takes about 4 seconds on the TV.
PANEL_SETTLE = 1.5
PANEL_WAIT = 18
# A walk of the list took 16 to 37 seconds on 2026-10-07. The phone waits 60.
SWITCH_WAIT = 45
BUSY_WAIT = 3
# The TV's Wi-Fi card number, for the wake packet. Read from the Mini's
# address table on 2026-10-04 (and again whenever the TV answers: _learn_mac).
MAC = config.ENV.get("LIVING_FIRETV_MAC", "0c:79:55:20:a4:17")
WOL_EVERY = 2.0         # a TV that still does not answer gets another packet this often
WAKE_READS = 10         # reads after a wake key, a quarter second apart
NOT_LISTED = "The TV did not show that input."
NOT_OPEN = "The TV did not open its inputs."
DUMP = "uiautomator dump /sdcard/jarvis-panel.xml >/dev/null 2>&1; cat /sdcard/jarvis-panel.xml"

# One shell call reads the panel, the app in front and the live input.
_READ = ('dumpsys display | grep -m1 mScreenState; '
         'dumpsys activity activities | grep -m1 ResumedActivity; '
         'dumpsys tv_input | sed -n "/sessionStateMap/,\\$p" | grep -m1 "inputId:"')

_FAST = keysend.Sender(ADB, ADDR, "living")
_lock = threading.Lock()
_waking = threading.Lock()
_wake = {"at": 0.0, "ok": None}
_pairing = {"on": False}
_allowed = {"at": 0.0, "ok": False}
_seen: dict = {}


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
    found nothing (grep exits 1) reached it. A negative code is adb killed
    before it ran (firetv._link_down)."""
    if code < 0:
        return True
    low = out.lower()
    return any(w in low for w in ("device offline", "not found", "unauthorized", "no devices",
                                  "failed to connect", "connection refused", "closed",
                                  "cannot connect", "timed out"))


def _on_network(timeout: float = 1.0) -> bool:
    """True when the TV's adb port answers. A TV off the Wi-Fi is told so in
    a second, not after a connect that waits five (firetv._on_network)."""
    host, _, port = ADDR.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def _adb(*args: str, retry: bool = True) -> str:
    try:
        code, out = _run("-s", ADDR, *args)
    except subprocess.TimeoutExpired:
        code, out = 1, "timed out"
    if _down(code, out):
        if retry and _on_network():
            try:
                # Back from deep sleep, adb still holds the old link as
                # "offline", and connect only says "already connected": it
                # cost 13 s of a 22 s wake on 2026-10-23. Drop it first.
                if "offline" in out.lower():
                    _run("disconnect", ADDR, timeout=5)
                _run("connect", ADDR, timeout=5)
            except Exception:
                pass
            return _adb(*args, retry=False)
        raise Unreachable(out.strip()[:160] or "no answer")
    return out


def _mac() -> str:
    return _read().get("mac") or MAC


def wake_packet() -> bool:
    """One Wake-on-LAN packet to the TV: to its own address, and to the
    whole network in case its address moved. False when no card number."""
    from . import wol
    return wol.send(_mac(), ADDR.rsplit(":", 1)[0])


def _learn_mac() -> None:
    """The TV answered: keep its card number from the Mini's address table,
    so a new TV at the same address is woken by its own number."""
    host = ADDR.rsplit(":", 1)[0]
    try:
        out = subprocess.run(["/usr/sbin/arp", "-n", host], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return
    m = re.search(r" at ([0-9a-fA-F]{1,2}(?::[0-9a-fA-F]{1,2}){5}) ", out)
    if not m:
        return
    mac = ":".join(part.zfill(2) for part in m.group(1).lower().split(":"))
    if mac != _read().get("mac"):
        _write({"mac": mac})


def _key(name: str, sure: bool = False) -> None:
    _keys(name, sure=sure)


def _keys(*names: str, sure: bool = False) -> None:
    """Through the program kept running on the TV when it is up
    (homectl/keysend.py), in milliseconds. Each `input keyevent` costs this
    TV 2 to 5 s, and it stays the way when that program is not there, or
    when `sure` asks for it: a key the program took can still go unpressed
    on the TV (a bedroom Off on 2026-10-23)."""
    if sure or not _FAST.send(names):
        _adb("shell", "input", "keyevent", *names)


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
    _FAST.warm()
    roles = _roles()
    lit = "mScreenState=ON" in out.replace(" ", "") and "ON_SUSPEND" not in out
    current = None
    if "PassthroughPlayerActivity" in out or "inputpreference.player" in out:
        current = next((ID[hw] for hw in ID if (SERVICE + hw) in out), None)
    inputs = _inputs(roles)
    # A TV told to sleep can read ON for a moment on its way down, so our
    # own Off is forgotten only after that moment has passed.
    saved = _read()
    off_at = saved.get("off_at")
    if lit and off_at and time.time() - off_at > OFF_SETTLE:
        _write({"off_at": None})
    # Kept for when the TV stops answering: in standby it leaves the Wi-Fi
    # a few seconds after it goes dark, whoever turned it off. Written only
    # when it changes.
    if saved.get("dark") != (not lit):
        _write({"dark": not lit})
    showing = next((i["name"] for i in inputs if i["id"] == current), "an app on the TV")
    got = {"ok": True, "reachable": True, "paired": True, "on": lit,
           "input": current if lit else None, "showing": showing if lit else "",
           "pc_input": roles["pc"], "ps5_input": roles["ps5"], "can_wake": True,
           "inputs": inputs if CAN_SWITCH else []}
    _seen.clear()
    _seen.update(got)
    return got


def _asleep() -> bool:
    """True when a TV that does not answer is off: we turned it off, or its
    panel was dark the last time it answered. A TV that went quiet while lit
    stays unknown, so a Wi-Fi blip never hides a film's buttons."""
    saved = _read()
    return bool(saved.get("off_at") or saved.get("dark"))


def _failed(e: Exception) -> dict:
    asleep = _asleep()
    return {"ok": False, "reachable": False, "paired": paired(), "can_wake": True,
            "on": False if asleep else None, "error": str(e)[:160],
            "said": "The living room TV is off." if asleep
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
    # An input change holds the TV for up to half a minute. A read that
    # arrives meanwhile gets the last answer, not a wait that runs out.
    if not _lock.acquire(timeout=BUSY_WAIT):
        return dict(_seen) if _seen else _failed(Unreachable("busy"))
    try:
        return _read_tv()
    except Exception as e:
        return _failed(e)
    finally:
        _lock.release()


# ------------------------------------------------------------------- presses

def _want(to: str) -> str | None:
    roles = _roles()
    key = "pc" if to in ("jarvis", "pc") else to
    return roles.get(key) or (to if to in HW else None)


def _panel() -> tuple[list[str], int | None]:
    """The rows of the TV's input panel, top to bottom, and the index of the
    row that has focus. No rows when the panel is not up yet."""
    try:
        code, out = _run("-s", ADDR, "shell", DUMP, timeout=12)
    except subprocess.TimeoutExpired:
        return [], None
    if _down(code, out):
        raise Unreachable(out.strip()[:160] or "no answer")
    if PANEL not in out or "list_container" not in out:
        return [], None
    rows, focus = [], None
    for node in re.findall(r"<node ([^>]*)>", out.split("list_container", 1)[1]):
        text = re.search(r'\btext="([^"]*)"', node)
        if not text or not text.group(1):
            continue
        if 'focused="true"' in node:
            focus = len(rows)
        rows.append(text.group(1))
    return rows, focus


def _row(rows: list[str], want: str) -> int | None:
    """Where `want` (HDMI_3) sits in the panel, which writes it HDMI3."""
    flat = [re.sub(r"[^A-Z0-9]", "", r.upper()) for r in rows]
    key = want.replace("_", "")
    return flat.index(key) if key in flat else None


def _panel_open() -> bool:
    return PANEL in _adb("shell", "dumpsys window | grep -m1 mCurrentFocus")


def _stayed(got: dict, why: str) -> dict:
    # A panel left open would sit over the picture until it timed out.
    try:
        if _panel_open():
            _key("KEYCODE_BACK")
    except Exception:
        pass
    return {**got, "ok": False, "error": why, "said": "The living room TV stayed where it was."}


def _walk(want: str) -> str:
    """Open the panel, bring focus to the row for `want` and press OK.
    Answers "" when OK was pressed, or why it was not."""
    if not _panel_open():
        _key("KEYCODE_TV_INPUT")
        time.sleep(PANEL_SETTLE)
    # The panel shows its title first and its rows up to 15 seconds later.
    deadline = time.time() + PANEL_WAIT
    rows, focus = _panel()
    while not rows and time.time() < deadline:
        # A key the TV dropped opened no panel: ask again, do not wait.
        if not _panel_open():
            return NOT_OPEN
        time.sleep(0.4)
        rows, focus = _panel()
    target = _row(rows, want)
    if target is None:
        return NOT_LISTED if rows else NOT_OPEN
    # OK is pressed only on a row that a read has just named. A key the TV
    # drops costs one more read, never a press on the wrong row.
    for _ in range(6):
        if focus == target:
            break
        step = 1 if focus is None else abs(target - focus)
        down = focus is None or target > focus
        _keys(*(["KEYCODE_DPAD_DOWN" if down else "KEYCODE_DPAD_UP"] * step))
        rows, focus = _panel()
        if _row(rows, want) != target:
            return "The TV closed its inputs."
    else:
        return "The TV did not reach that input."
    # The panel closes by itself after some seconds with no key. An OK sent
    # after that would go to the picture under it: the PS5 or the PC.
    if not _panel_open():
        return "The TV closed its inputs."
    _key("KEYCODE_DPAD_CENTER")
    return ""


def _direct(want: str) -> dict | None:
    """Ask the TV's own switch service for one input, and read until the TV
    shows it. None when the TV refused the request or never moved."""
    out = _adb("shell", "am", "start-foreground-service", "-n", SWITCHER,
               "--ei", "inputType", str(TYPE[want]))
    if "Starting service" not in out or "Error" in out:
        return None
    for _ in range(DIRECT_READS):
        got = _read_tv()
        if got["on"] and got["input"] == want:
            return got
        time.sleep(0.25)
    return None


def _switch(want: str) -> dict:
    """Turn the TV to one input and read back what it shows: by one request
    to its switch service, or through its input list when that fails. The
    TV is the only one that says where it landed."""
    got = _read_tv()
    if got["on"] and got["input"] == want:
        return got
    got = _direct(want) or _read_tv()
    if got["on"] and got["input"] == want:
        return got
    why, deadline = "", time.time() + SWITCH_WAIT
    for _ in range(3):
        if why == NOT_LISTED or (why and time.time() > deadline):
            break
        why = _walk(want)
        if why:
            continue
        for _ in range(14):
            time.sleep(0.5)
            got = _read_tv()
            if got["input"] == want:
                return got
        why = "The TV did not change input."
    return _stayed(got, why)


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
            for i in range(24):
                got = _read_tv()
                if not got["on"]:
                    return {**got, "on": False}
                if i in (6, 16):
                    # Still lit after a second and a half: the key again,
                    # the sure way. Sleep is not a toggle, so two are safe.
                    _key("KEYCODE_SLEEP", sure=True)
                time.sleep(0.25)
            return {**got, "ok": False, "error": "The TV did not turn off."}
        except Unreachable:
            # A TV that stops answering right after the sleep key went dark.
            if _asleep():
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
    packet_at = 0.0
    try:
        while True:
            with _lock:
                try:
                    last = _read_tv()
                    if packet_at:
                        _learn_mac()
                    want = _want(to) if to else None
                    if not last["on"] and want:
                        # One request wakes the panel straight onto the
                        # input: lit in 0.6 s, on Jarvis in 1.0 s on the real
                        # TV (2026-10-23), with no key.
                        last = _direct(want) or last
                    if not last["on"]:
                        _key("KEYCODE_WAKEUP")
                        # The panel lights a second or two after the key.
                        # Read often meanwhile: a read costs 0.3 s.
                        for _ in range(WAKE_READS):
                            time.sleep(0.25)
                            last = _read_tv()
                            if last["on"]:
                                break
                    if last["on"]:
                        if want:
                            last = _switch(want)
                        _write({"off_at": None})
                        _wake.update(ok=True)
                        return last
                except Exception as e:
                    last = _failed(e)
                    # Asleep past the reach of adb: a wake packet brings its
                    # Wi-Fi back, and the next round wakes the panel.
                    if isinstance(e, Unreachable) and time.time() - packet_at >= WOL_EVERY:
                        wake_packet()
                        packet_at = time.time()
            if time.time() >= deadline:
                break
            time.sleep(0.5 if packet_at else 1.0)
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


# ---------------------------------------------------------------- the volume
# The TV's own volume, the number its remote turns: Android's music stream,
# 0 to 100. Until 2026-10-13 the phone's living room slider set the P3's
# Windows volume instead. That did nothing while the PS5 was on screen, and
# nothing in Jarvis reached the TV's own number (Chris: "the buttons don't
# seem to work"). The TV's remote turned this same number that evening,
# seven presses from 27 to 20 ("adjustSuggestedStreamVolume" in
# `dumpsys audio`), so this is the knob he means.
#
# Measured on the real TV on 2026-10-13: `cmd media_session volume --set`
# is a native call and lands in 0.14 s. Fire OS 8 has no `media` program,
# and the `--get` of that call prints nothing here, so the level is read
# from `dumpsys audio` (0.19 s). A set and its read go in one call.
#
# Mute has no quick call: it is the TV's own key, a second or more here.
#
# The P3's Windows volume stays at 100, so the TV's number is the only one.
VOLUME_STREAM = "3"
_VOLUME_READ = ('dumpsys audio | sed -n "/- STREAM_MUSIC:/,/Devices:/p" '
                '| grep -E "Muted:|Max:|streamVolume:"')
_SAYS_VOLUME = re.compile(r"streamVolume:\s*(\d+)")
_SAYS_TOP = re.compile(r"Max:\s*(\d+)")
_SAYS_MUTED = re.compile(r"Muted:\s*(true|false)")
_VOLUME_ADJ = {"up": "raise", "down": "lower"}
# What was last read or set, and when.
_level: dict = {"level": None, "max": 100, "muted": None, "at": 0.0}


def has_volume() -> bool:
    """True when the phone's living room volume is this TV's: a real TV
    that has allowed this machine. A dev run's pretend TV has none, so a
    dev run keeps the pretend P3's volume."""
    return not _faked() and paired()


def _heard(out: str) -> None:
    m = _SAYS_VOLUME.search(out)
    if not m:
        raise Unreachable("the TV did not say its volume")
    top, muted = _SAYS_TOP.search(out), _SAYS_MUTED.search(out)
    _level.update(level=int(m[1]), at=time.time(),
                  max=int(top[1]) if top and int(top[1]) > 0 else 100,
                  muted=muted[1] == "true" if muted else None)


def _volume_now() -> dict:
    out = {"level": _level["level"], "max": _level["max"]}
    if _level["muted"] is not None:
        out["muted"] = _level["muted"]
    return out


def _no_volume(e: Exception) -> dict:
    said = "The living room TV is off." if _asleep() else \
        "The living room TV is not answering."
    return {"ok": False, "error": said, "why": str(e)[:160]}


def volume_known() -> dict | None:
    """The level last read or set, with its age in seconds, for the phone's
    status. Asks the TV nothing. None before the first read."""
    if _level["level"] is None:
        return None
    return {**_volume_now(), "age": round(max(0.0, time.time() - _level["at"]), 1)}


def volume_level() -> dict:
    """Ask the TV its volume now: {"ok", "level", "max", "muted"}."""
    try:
        _heard(_adb("shell", _VOLUME_READ))
    except Exception as e:
        return _no_volume(e)
    return {"ok": True, **_volume_now()}


def volume_set(level: int) -> dict:
    """Set the TV's volume, and answer what the TV says it is after."""
    level = max(0, min(_level["max"], int(level)))
    try:
        _heard(_adb("shell", f"cmd media_session volume --stream {VOLUME_STREAM} "
                             f"--set {level}; {_VOLUME_READ}"))
    except Exception as e:
        return _no_volume(e)
    if _level["level"] != level:
        return {"ok": False, "error": f"The TV stayed at {_level['level']}.",
                "volume": _volume_now()}
    return {"ok": True, "message": f"Volume {level}", "volume": _volume_now()}


BRIGHT_MIN = 10        # the darkest a Fire TV's backlight goes over adb
_bright_fake = {"level": 255}


def brightness(level: int | None = None) -> dict:
    """Read or set the panel brightness, 10 to 255, the bedroom's way
    (firetv.brightness), and answer what the TV says after."""
    if _faked():
        if level is not None:
            _bright_fake["level"] = max(BRIGHT_MIN, min(255, int(level)))
        return {"ok": True, "brightness": _bright_fake["level"]}
    read = "settings get system screen_brightness"
    send = read if level is None else \
        f"settings put system screen_brightness {max(BRIGHT_MIN, min(255, int(level)))}; {read}"
    try:
        said = _adb("shell", send).strip().splitlines()
    except Exception as e:
        return _no_volume(e)
    if not said or not said[-1].strip().isdigit():
        return {"ok": False, "error": "The living room TV did not say its brightness."}
    return {"ok": True, "brightness": int(said[-1].strip())}


def volume_key(action: str) -> dict:
    """One press of a volume key: "up" or "down" one step, or "mute"."""
    if action == "mute":
        send = "input keyevent KEYCODE_VOLUME_MUTE"
    elif action in _VOLUME_ADJ:
        send = f"cmd media_session volume --stream {VOLUME_STREAM} --adj {_VOLUME_ADJ[action]}"
    else:
        raise KeyError(action)
    try:
        _heard(_adb("shell", f"{send}; {_VOLUME_READ}"))
    except Exception as e:
        return _no_volume(e)
    said = ("Muted" if _level["muted"] else "Sound on") if action == "mute" \
        else f"Volume {_level['level']}"
    return {"ok": True, "message": said, "volume": _volume_now()}


if __name__ == "__main__":
    import sys
    cmd = (sys.argv[1:] or ["status"])
    fn = {"status": status, "pair": pair, "on": on, "off": off}.get(cmd[0])
    print(json.dumps(switch(cmd[1]) if cmd[0] == "switch" and len(cmd) > 1 else fn() if fn
                     else {"error": "status | pair | on | off | switch pc|ps5|HDMI_n"}, indent=1))
