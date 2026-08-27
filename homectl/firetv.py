"""Control the Insignia Fire TV (Fire OS) over ADB.

The TV lives at FIRETV_ADDR (default 192.168.1.125:5555) with ADB debugging
enabled and this Mac authorized. The Mac Mini is plugged into the port
labelled HDMI 2, which Fire OS reports as the connected input HW4.

macOS quirk: a detached adb server loses Local Network permission, so every
call retries once through a fresh kill-server + connect. Slow path costs ~2 s.
"""
from __future__ import annotations

import subprocess
import time

from . import config

ADB = "/opt/homebrew/bin/adb"
TV = config.ENV.get("FIRETV_ADDR", "192.168.1.125:5555")
MINI_HW = "HW4"                       # the port labelled HDMI 2
# Only HDMI 2 is verified: it is the port with something in it, and Fire OS
# reports that one connected as HW4. The other two sit empty, so their ids are
# an assumption, not a reading.
HDMI = {"hdmi2": "HW4", "hdmi1": "HW5", "hdmi3": "HW6"}
APPS = {
    "spotify": "com.spotify.tv.android",
    "netflix": "com.netflix.ninja",
    "youtube": "com.amazon.firetv.youtube",
    "hulu": "com.hulu.plus",
    "disney": "com.disney.disneyplus",
}
PASSTHROUGH = ("content://android.media.tv/passthrough_input/"
               "com.mediatek.tvinput%2F.hdmi.HDMIInputService%2F{hw}")
PLAYER = ("com.amazon.tv.inputpreference.service/"
          "com.amazon.tv.inputpreference.player.PassthroughPlayerActivity")
KIOSK_MARK = "var/kiosk"              # pkill pattern for the TV browser
# Fire OS exposes the panel level as a 0-255 setting, but clamps anything
# under 10 up to 10. 102 is this TV's normal level.
BRIGHT_NORMAL = 102
BRIGHT_MIN = 10


def _adb(*args: str, retry: bool = True) -> str:
    p = subprocess.run([ADB, "-s", TV, *args],
                       capture_output=True, text=True, timeout=20)
    blob = (p.stdout or "") + (p.stderr or "")
    bad = (p.returncode != 0 or "offline" in blob or "not found" in blob
           or "no route" in blob.lower() or "cannot connect" in blob.lower())
    if bad:
        if retry:
            subprocess.run([ADB, "kill-server"], capture_output=True, timeout=10)
            subprocess.run([ADB, "connect", TV], capture_output=True, timeout=10)
            time.sleep(0.8)
            return _adb(*args, retry=False)
        raise RuntimeError(f"TV unreachable over adb: {blob.strip()[:200]}")
    return p.stdout or ""


def _key(name: str) -> None:
    _adb("shell", "input", "keyevent", name)


def status() -> dict:
    try:
        wake = _adb("shell", "dumpsys power | grep -m1 mWakefulness")
        top = _adb("shell", "dumpsys activity activities | grep -m1 ResumedActivity")
    except Exception as e:
        return {"reachable": False, "error": str(e)}
    awake = "Awake" in wake
    showing = "unknown"
    if "PassthroughPlayerActivity" in top or "inputpreference.player" in top:
        showing = "hdmi input (the Mac Mini is HDMI 2)"
    else:
        for app, pkg in APPS.items():
            if pkg in top:
                showing = app
                break
        else:
            if "com.amazon.tv.launcher" in top:
                showing = "fire tv home"
    return {"reachable": True, "awake": awake, "showing": showing,
            "top": top.strip()[:160]}


def awake() -> bool | None:
    """True or False while the TV answers, None when it cannot be reached.
    One cheap adb call, so the wake watcher can poll it often."""
    try:
        return "Awake" in _adb("shell", "dumpsys power | grep -m1 mWakefulness")
    except Exception:
        return None


def power(on: bool) -> dict:
    _key("KEYCODE_WAKEUP" if on else "KEYCODE_SLEEP")
    return {"ok": True, "tv": "on" if on else "off"}


def home() -> dict:
    _key("KEYCODE_HOME")
    return {"ok": True}


def brightness(value: int | None = None) -> dict:
    """Read or set the panel brightness. The usable range is 10-255; Fire OS
    clamps lower values to 10, which is the darkest the backlight goes."""
    if value is None:
        raw = _adb("shell", "settings get system screen_brightness").strip()
        return {"ok": True, "brightness": int(raw) if raw.isdigit() else BRIGHT_NORMAL}
    level = max(BRIGHT_MIN, min(255, int(value)))
    _adb("shell", f"settings put system screen_brightness {level}")
    return {"ok": True, "brightness": level,
            "floor": level == BRIGHT_MIN}


def volume(action: str) -> dict:
    key = {"up": "KEYCODE_VOLUME_UP", "down": "KEYCODE_VOLUME_DOWN",
           "mute": "KEYCODE_VOLUME_MUTE"}[action]
    _key(key)
    return {"ok": True, "volume": action}


def _showing_hdmi() -> bool:
    try:
        top = _adb("shell",
                   "dumpsys activity activities | grep -m1 ResumedActivity")
        return ("inputpreference.player" in top
                or "PassthroughPlayerActivity" in top)
    except Exception:
        return False


def switch_input(which: str = "mini") -> dict:
    """Switch to an HDMI input. Direct launch is blocked by Android security,
    so this uses the TV's input toggle (returns to the last-used HDMI input,
    which in this room is essentially always the Mac Mini) and verifies."""
    if which not in ("mini", "mac", "computer") and which not in HDMI:
        raise ValueError(f"Unknown input {which!r}; use mini or hdmi1..hdmi3")
    _key("KEYCODE_WAKEUP")
    if _showing_hdmi():
        return {"ok": True, "input": "already on hdmi"}
    # ONE press only: the button is a hard toggle to the last-used input, so a
    # second press undoes the first (that bug shipped once; do not reintroduce it).
    _key("KEYCODE_TV_INPUT")
    for _ in range(3):
        time.sleep(1.6)
        if _showing_hdmi():
            return {"ok": True, "input": "last-used hdmi (the Mac Mini)",
                    "via": "input toggle"}
    return {"ok": False, "note": "toggle sent but could not confirm the switch"}


def launch(app: str) -> dict:
    pkg = APPS.get(app.strip().lower())
    if not pkg:
        raise ValueError(f"Unknown app {app!r}; know: {', '.join(APPS)}")
    _key("KEYCODE_WAKEUP")
    _adb("shell", "monkey", "-p", pkg, "1")
    return {"ok": True, "launched": app}


def show_page(url: str) -> dict:
    """Flip the TV to the Mini's input and open a fullscreen browser there."""
    switch_input("mini")
    # Chrome needs real time to release its profile lock; relaunching too
    # early hands the URL to the dying instance and nothing changes.
    subprocess.run(["pkill", "-f", KIOSK_MARK], capture_output=True)
    for _ in range(12):
        if subprocess.run(["pgrep", "-f", KIOSK_MARK],
                          capture_output=True).returncode != 0:
            break
        time.sleep(0.5)
    else:
        subprocess.run(["pkill", "-9", "-f", KIOSK_MARK], capture_output=True)
        time.sleep(1.0)
    subprocess.run(
        ["open", "-na", "Google Chrome", "--args", "--kiosk",
         "--remote-debugging-port=9223",
         f"--user-data-dir={config.APP_DIR}/{KIOSK_MARK}",
         "--no-first-run", "--disable-session-crashed-bubble", url],
        capture_output=True, timeout=15)
    return {"ok": True, "page": url}


def close_page() -> dict:
    subprocess.run(["pkill", "-f", KIOSK_MARK], capture_output=True)
    return {"ok": True, "page": "closed"}
