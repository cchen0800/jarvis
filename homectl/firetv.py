"""Control the Insignia Fire TV (Fire OS) over ADB.

The TV lives at FIRETV_ADDR (default 192.168.1.125:5555) with ADB debugging
enabled and this Mac authorized. The Mac Mini is plugged into HDMI 2, which
Fire OS calls HW5 (dumpsys tv_input maps HW4/HW5/HW6 to hdmi_port 1/2/3).

Selecting an input is one request to the TV's own switch service
(`_direct`), the one Amazon's on-screen picker hands its pick to. It takes
the same request from adb, so nothing opens on the screen. The living room
TV has the same service (`livingtv.py` says what was measured there). A
direct tune intent needs the com.amazon.tv.permission.TUNE_INPUT permission,
which adb does not have. When the service refuses or the TV does not move,
KEYCODE_TV_INPUT opens the picker and the choice is walked with the D-pad,
as it was until 2026-10-11. current_input() reads which input is actually on
screen, so every switch is verified instead of assumed.

macOS quirk: a detached adb server loses Local Network permission, so a call
that could not reach the TV retries once through a fresh connect, and a
kill-server only when the TV answers and adb still cannot reach it. A TV off
the network gets no repair at all (_on_network). Slow path costs ~2 s. A
shell command that only found nothing (grep exits 1) reached the TV, and is
left alone: see _link_down.
"""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import threading
import time

from . import config, devmode, keysend, tvlock

ADB = "/opt/homebrew/bin/adb"
TV = config.ENV.get("FIRETV_ADDR", "192.168.1.125:5555")
# Keys through one program kept running on the TV (homectl/keysend.py), in
# milliseconds. `input keyevent` is the fallback and still works alone.
_FAST = keysend.Sender(ADB, TV, "bedroom")
MINI_HW = "HW5"                       # HDMI 2, where the Mac Mini lives
HDMI = {"hdmi1": "HW4", "hdmi2": "HW5", "hdmi3": "HW6"}
PORT = {"HW4": 1, "HW5": 2, "HW6": 3}   # Fire OS id -> the socket's own label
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
# The TV's own input picker hands its pick to this service.
SWITCHER = "com.amazon.tv.inputpreference.service/.KaminoInputSwitchService"
# Amazon's numbers for the HDMI sockets, as that service reads them.
INPUT_TYPE = {"HW4": 2, "HW5": 3, "HW6": 4}
# About 14 seconds of reads. The living room TV's slowest change took 17.
DIRECT_READS = 40
KIOSK_MARK = "var/kiosk"              # pkill pattern for the TV browser
# His home page is the OS, the same screen "go home" lands on. Turning the TV
# on used to open /stage instead, so the two ways into the room disagreed and
# a cold turn-on showed the old UI. /os yields to /stage by itself the moment
# any non-os kind is published (a text card, an image, the face), so nothing
# display can do is lost by landing here.
HOME_PATH = "/os"
HOME_URL = f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}{HOME_PATH}"
# Fire OS exposes the panel level as a 0-255 setting, but clamps anything
# under 10 up to 10. 102 is this TV's normal level.
BRIGHT_NORMAL = 102
BRIGHT_MIN = 10


def _link_down(code: int, out: str, err: str) -> bool:
    """True when adb could not reach the TV, as opposed to a shell command on
    the TV that ran and found nothing.

    The difference was missing, and it was expensive. "Which input is on" is
    a grep, and grep exits 1 when the TV shows one of its own apps and no
    input at all. That counted as a dead link, so every poll restarted the
    adb server: about every seven seconds for as long as Chris watched the
    TV's own YouTube, 54,000 restarts in five weeks (adb's log on the Mini,
    2026-10-02). Each restart drops the link for a second, and a volume key
    sent in that second was late, lost or sent twice.

    Measured the same night: the grep that finds nothing is exit 1 with no
    words at all, and a call cut off by a dying server is exit 255.

    adb says its own troubles on stderr. What the TV answered (`out`) is
    never searched for these words: an app named "offline" on the screen is
    not a dead link.

    A negative code is adb killed before it ran. On 2026-11-01 every helper
    the server started crashed from 03:18 on (see `_spawn_check` in
    server.py), each call came back empty with no words, and an empty read
    is "off": the phone showed a lit TV as off and Turn on failed all day.

    The TV writes "Failed to write while dumping service" when the grep
    after a dumpsys stops reading early. That is the TV, not adb.
    """
    if code < 0:
        return True
    said = "\n".join(l for l in err.lower().splitlines()
                     if "failed to write while dumping" not in l)
    if ("offline" in said or "not found" in said or "no route" in said
            or "cannot connect" in said or "no devices" in said
            or "daemon not running" in said):
        return True
    return code == 255 or (code != 0 and bool(said.strip()))


# One repair at a time. Two adb servers started in the same moment fight over
# the port and one of them aborts, which is the pile of adb crash reports on
# the Mini.
_REPAIR = threading.Lock()
_REPAIRED = {"at": 0.0, "killed": 0.0}
# The adb server is shared with the living room TV (livingtv.py). A restart
# cuts its link too, so a restart waits at least this long after the last one.
KILL_EVERY = 60.0


def _on_network(timeout: float = 1.0) -> bool:
    """True when the TV's adb port answers this process.

    A TV that is off the network has nothing to repair. The repair used to
    restart the adb server anyway, on every poll: 8,096 restarts on
    2026-10-23, one every 9 seconds for six days, with the bedroom TV off
    the network. Each one cut the living room TV's link, and the phone said
    "The living room TV is not answering" while that TV was on."""
    host, _, port = TV.rpartition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def _repair() -> bool:
    """Bring the link to this TV back. False when the TV is not on the
    network, so the caller does not try again.

    A fresh connect to this TV alone comes first: it leaves the living room
    TV's link alone. The server restart is for the macOS fault in the module
    note, where the TV answers this process and adb still cannot reach it."""
    with _REPAIR:
        if time.time() - _REPAIRED["at"] < 2.0:
            return True                 # another thread has just done it
        if not _on_network():
            return False
        subprocess.run([ADB, "disconnect", TV], capture_output=True, timeout=10)
        p = subprocess.run([ADB, "connect", TV], capture_output=True,
                           text=True, timeout=10)
        said = f"{p.stdout or ''} {p.stderr or ''}".lower()
        if "connected to" not in said and time.time() - _REPAIRED["killed"] >= KILL_EVERY:
            subprocess.run([ADB, "kill-server"], capture_output=True, timeout=10)
            subprocess.run([ADB, "connect", TV], capture_output=True, timeout=10)
            _REPAIRED["killed"] = time.time()
        time.sleep(0.8)
        _REPAIRED["at"] = time.time()
        return True


# A read of the panel gives up after this long. One read hung for 20 s
# during an Off on 2026-10-23, and the press waited with it.
READ_S = 4.0


def _adb(*args: str, retry: bool = True, timeout: float = 20) -> str:
    if devmode.faking("tv"):
        return devmode.adb(args)
    p = subprocess.run([ADB, "-s", TV, *args],
                       capture_output=True, text=True, timeout=timeout)
    if _link_down(p.returncode, p.stdout or "", p.stderr or ""):
        if retry and _repair():
            return _adb(*args, retry=False, timeout=timeout)
        blob = (p.stdout or "") + (p.stderr or "")
        raise RuntimeError(f"TV unreachable over adb: {blob.strip()[:200]}")
    return p.stdout or ""


def _route_changed() -> None:
    """Tell speech.py to re-ask the panel. The voice picks the TV or the Mac's
    own speaker from what the TV is showing, so any key that could move the
    screen has to expire that answer. Called from _key, which is the one
    funnel every power and input change goes through."""
    try:
        from . import speech
        speech.tv_route_changed()
    except Exception:
        pass


def _key(name: str, sure: bool = False) -> str:
    # Plain `input keyevent` only. The faster `cmd input` path is DEAD on this
    # firmware: it answers "No shell command implementation." on stderr with
    # exit code 0 and injects nothing, so it silently ate every key (wake,
    # sleep, and the whole input-picker walk). `input` spawns a short-lived
    # Java process per key (~1 s) but actually delivers it, which is the only
    # thing that matters.
    #
    # Best-effort: `input` can return nonzero with empty output on a momentary
    # adb hiccup, and a single dropped key must not crash a whole wake or
    # picker walk. Every caller either verifies by readback and retries, or
    # (wake/sleep) polls the panel state, so a lost key is recoverable.
    #
    # `sure` skips the fast program: a key it took can still go unpressed on
    # the TV (an Off on 2026-10-23), so a power key the panel did not obey
    # goes again this way. Answers which way the key went.
    way = "old"
    try:
        if not sure and not devmode.faking("tv") and _FAST.send([name]):
            way = "fast"
        else:
            _adb("shell", "input", "keyevent", name)
    except Exception:
        way = "lost"
    finally:
        # After the key, not before: a readback taken mid-walk must not get
        # cached as the answer for the seconds after the walk lands.
        _route_changed()
    return way


def _keys(*names: str) -> None:
    """Send several keys through ONE `input` call.

    The cost of a key here is the Java process Fire OS spawns for `input`,
    about 1.3 s, not the adb round trip. `input keyevent A B C` spawns that
    process once and delivers all three, so extra keys cost ~0.3 s each. A
    six-key picker walk drops from ~7.8 s to ~2.8 s.

    Best-effort, exactly like _key: every caller verifies by readback.
    """
    if not names:
        return
    if devmode.faking("tv"):
        for name in names:
            _key(name)
        return
    try:
        if not _FAST.send(names):
            _adb("shell", "input", "keyevent", *names)
    except Exception:
        pass


_SESSION_INPUT = ('dumpsys tv_input | sed -n "/sessionStateMap/,\\$p" '
                  '| grep -m1 "inputId:"')
# The panel, the app in front and the live input in one shell call: 0.21 to
# 0.25 s on this TV, against 0.1 s for each of the three alone (2026-10-23).
_READ = ('dumpsys display | grep -m1 mScreenState; '
         'dumpsys activity activities | grep -m1 ResumedActivity; '
         + _SESSION_INPUT)
# The phone's names for the inputs (web/remote.html, data-input).
INPUT_ID = {"HW5": "mini", "HW4": "hdmi1", "HW6": "hdmi3"}


def current_input() -> str | None:
    """Which input is on screen right now, as a Fire OS id like HW5, or None
    when a Fire TV app owns the screen instead of an input."""
    try:
        line = _adb("shell", _SESSION_INPUT)
    except Exception:
        return None
    for hw in PORT:
        if hw in line:
            return hw
    return None


# What the bedroom's hold rule (homectl/bedroomhold.py) reads, in one shell
# call: the panel, whether Amazon's own screensaver is up, how long since a
# key reached the TV, the app in front and the live input.
_USE_READ = ('dumpsys display | grep -m1 mScreenState; '
             'dumpsys power | grep -E "mWakefulness=|mLastUserActivityTime="; '
             'dumpsys activity activities | grep -m1 ResumedActivity; '
             + _SESSION_INPUT)
_SAYS_AGO = re.compile(r"mLastUserActivityTime=\d+ \((\d+) ms ago\)")
_SAYS_AWAKE = re.compile(r"mWakefulness=(\w+)")


def use_read() -> dict:
    """What the TV is doing, for the hold rule. `app` is "fire tv home" for
    Amazon's own Home. `press_ago` counts a key from its own remote and a
    key the phone sent. Raises when the TV does not answer."""
    out = _adb("shell", _USE_READ, timeout=READ_S)
    lines = out.splitlines()
    screen = "\n".join(l for l in lines if "mScreenState" in l)
    top = next((l for l in lines if "ResumedActivity" in l), "")
    session = next((l for l in lines if "inputId:" in l), "")
    if not screen:
        raise RuntimeError("the TV's answer had no screen state")
    pic = _picture(screen, top, session)
    awake = _SAYS_AWAKE.search(out)
    ago = _SAYS_AGO.search(out)
    return {"on": pic["on"], "hw": pic["hw"], "app": pic["app"],
            "dreaming": bool(awake and awake.group(1) == "Dreaming"),
            "press_ago": int(ago.group(1)) / 1000.0 if ago else None}


def his_screen() -> bool:
    """True when the panel is lit and showing something that is not the Mini.

    One question, one answer, for every door into the room. Chris, 2026-09-19:
    "jarvis keeps switching the tv away from the native youtube netflix apps to
    hdmi 2." The taste rule existed, but only inside the wake word, so every
    other path still seized the screen: the TV coming on, a card Burse painted,
    a page he wanted to show.

    current_input() answers None while a Fire TV app owns the screen, so the
    native apps and a foreign HDMI socket give the same answer, and it is the
    right one. Both are Chris watching. Neither is Jarvis's to take.

    A dark panel is NOT his: that is stale state behind a black screen, and
    claiming it is how the room comes back. An unreachable TV is unknown, not
    busy, because guessing "busy" from an adb hiccup would lock Jarvis out of
    his own screen with no way back.
    """
    try:
        if awake() is not True:
            return False
        return current_input() != MINI_HW
    except Exception:
        return False


def status() -> dict:
    try:
        wake = _adb("shell", "dumpsys power | grep -m1 mWakefulness")
        top = _adb("shell", "dumpsys activity activities | grep -m1 ResumedActivity")
    except Exception as e:
        return {"reachable": False, "error": str(e)}
    awake = "Awake" in wake
    showing = "unknown"
    if "PassthroughPlayerActivity" in top or "inputpreference.player" in top:
        hw = current_input()
        port = PORT.get(hw or "")
        showing = (f"hdmi {port}" + (" (the Mac Mini)" if hw == MINI_HW else "")
                   if port else "an hdmi input")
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


def _picture(screen: str, top: str, session: str) -> dict:
    """What the three dumpsys lines say, in the shape the phone reads."""
    line = next((l for l in screen.splitlines() if "mScreenState" in l), "")
    # Exact token: Fire OS also has OFF, DOZE and ON_SUSPEND.
    lit = line.split("=", 1)[1].strip() == "ON" if "=" in line else False
    hw = next((h for h in PORT if h in session), None)
    passthrough = "PassthroughPlayerActivity" in top or "inputpreference.player" in top
    app = next((name for name, pkg in APPS.items() if pkg in top), None)
    if not app and "com.amazon.tv.launcher" in top:
        app = "fire tv home"
    # The input counts while no Fire TV app of its own is in front: the
    # session list can keep an HDMI line under Netflix.
    shows_input = lit and hw is not None and (passthrough or not app)
    if passthrough or shows_input:
        port = PORT.get(hw or "")
        showing = (f"hdmi {port}" + (" (the Mac Mini)" if hw == MINI_HW else "")
                   if port else "an hdmi input")
    else:
        showing = app or "one of its own apps"
    return {"reachable": True, "awake": lit, "on": lit,
            "input": INPUT_ID.get(hw) if shows_input else None,
            "hw": hw if shows_input else None,
            "showing": showing if lit else "", "app": None if passthrough else app,
            "top": top.strip()[:160], "can_wake": True}


def read() -> dict:
    """The panel, its input and the app in front, in one adb call. This is
    the live picture the phone shows (homectl/tvwatch.py). Never raises."""
    if devmode.faking("tv"):
        lit = awake()
        if lit is None:
            return {"reachable": False, "awake": None, "on": None, "can_wake": True}
        top = _adb("shell", "dumpsys activity activities | grep -m1 ResumedActivity")
        session = _adb("shell", _SESSION_INPUT)
        return _picture(f"mScreenState={'ON' if lit else 'OFF'}", top, session)
    try:
        out = _adb("shell", _READ, timeout=READ_S)
    except Exception as e:
        return {"reachable": False, "awake": None, "on": None,
                "can_wake": bool(_mac()), "error": str(e)[:160]}
    _FAST.warm()
    if not _MAC["learned"]:
        _learn_mac()
    lines = out.splitlines()
    screen = "\n".join(l for l in lines if "mScreenState" in l)
    if not screen:
        # An answer with no screen line is not "off". A TV short of memory
        # drops part of its answer, and one such read at 01:31 on 2026-10-30
        # looked like the TV going off and on again. Ask once more.
        lit = awake()
        if lit is None:
            return {"reachable": False, "awake": None, "on": None,
                    "can_wake": True, "error": "the TV's answer had no screen state"}
        screen = f"mScreenState={'ON' if lit else 'OFF'}"
    top = next((l for l in lines if "ResumedActivity" in l), "")
    session = next((l for l in lines if "inputId:" in l), "")
    return _picture(screen, top, session)


# ------------------------------------------------------- the wake packet
# In standby this TV leaves the Wi-Fi (2026-10-23: off the network for six
# days while plugged in and "just off"). No adb key reaches it then. The
# living room Fire TV wakes its Wi-Fi to a wake packet (livingtv.py, live
# since 2026-10-15), so this one gets the same.
MAC = config.ENV.get("FIRETV_MAC", "a8:4a:63:c0:19:16")     # read 2026-10-23
MAC_FILE = config.APP_DIR / "var" / "tv_mac.json"
WOL_EVERY = 2.0         # a TV still off the Wi-Fi gets another packet this often
WAKE_NET_S = 40.0       # how long it gets to come back on the Wi-Fi
_MAC = {"learned": False}


def _mac() -> str:
    try:
        return json.loads(MAC_FILE.read_text()).get("mac") or MAC
    except Exception:
        return MAC


def _learn_mac() -> None:
    """The TV answered: keep its card number from the Mini's address table,
    so a new TV at the same address is woken by its own number."""
    _MAC["learned"] = True
    host = TV.rsplit(":", 1)[0]
    try:
        out = subprocess.run(["/usr/sbin/arp", "-n", host], capture_output=True,
                             text=True, timeout=3).stdout
    except Exception:
        return
    m = re.search(r" at ([0-9a-fA-F]{1,2}(?::[0-9a-fA-F]{1,2}){5}) ", out)
    if not m:
        return
    mac = ":".join(part.zfill(2) for part in m.group(1).lower().split(":"))
    if mac != _mac():
        try:
            MAC_FILE.parent.mkdir(parents=True, exist_ok=True)
            MAC_FILE.write_text(json.dumps({"mac": mac, "at": time.time()}))
        except OSError:
            pass


def wake_packet() -> bool:
    from . import wol
    return wol.send(_mac(), TV.rsplit(":", 1)[0])


def _back_on_wifi(deadline: float) -> bool:
    """Send wake packets until the TV's adb port answers, or the deadline."""
    sent = 0.0
    while time.time() < deadline:
        if time.time() - sent >= WOL_EVERY:
            wake_packet()
            sent = time.time()
        if _on_network(timeout=0.5):
            subprocess.run([ADB, "connect", TV], capture_output=True, timeout=5)
            return True
        time.sleep(0.25)
    return False


def awake() -> bool | None:
    """True or False while the TV answers, None when it cannot be reached.
    One cheap adb call, so the wake watcher can poll it often. Reads the
    panel (mScreenState), not mWakefulness: wakefulness stays "Awake" for a
    while after the screen goes dark, which made a sleeping TV look on."""
    try:
        line = _adb("shell", "dumpsys display | grep -m1 mScreenState", timeout=READ_S)
        if not devmode.faking("tv"):
            _FAST.warm()
        if "mScreenState" in line:
            # Exact token: Fire OS also has OFF, DOZE, and ON_SUSPEND, and
            # the transition out of ON lags the key by a few seconds.
            return line.split("=", 1)[1].strip() == "ON"
        return "Awake" in _adb("shell", "dumpsys power | grep -m1 mWakefulness")
    except Exception:
        return None


def power(on: bool) -> dict:
    if tvlock.locked():
        return tvlock.refuse("power")
    # Both keys are idempotent (SLEEP stays asleep, WAKEUP stays awake), which
    # is why they are used instead of KEYCODE_POWER: POWER is a TOGGLE, and any
    # double-delivery (e.g. _key's cmd-input-then-input fallback) cancels out.
    # Both need the plain `input keyevent` path, which _key falls back to when
    # `cmd input` answers "No shell command implementation." on this firmware.
    #
    # Read before you write. A dumpsys readback costs ~0.1 s; `input keyevent`
    # costs ~1.3 s because Fire OS spawns a Java process for it. So the panel
    # is asked what it is doing before it is told to change: a TV that is
    # already in the wanted state costs a tenth of a second instead of a key.
    if not on:
        lit = awake()
        if lit is False:
            return {"ok": True, "tv": "off", "via": "already off"}
        if lit is None and not devmode.faking("tv") and not _on_network():
            return {"ok": True, "tv": "off", "via": "off the Wi-Fi"}
        t0 = time.time()
        ways = [_key("KEYCODE_SLEEP")]
        for i in range(24):         # confirm the panel actually went dark
            if awake() is False:
                return {"ok": True, "tv": "off", "key": "+".join(ways),
                        "s": round(time.time() - t0, 2)}
            if i in (6, 16):
                # Still lit after 1.5 s: the key again, the sure way.
                ways.append(_key("KEYCODE_SLEEP", sure=True))
            time.sleep(0.25)
        return {"ok": False, "tv": "on", "key": "+".join(ways),
                "error": "The TV did not turn off."}
    lit = awake()
    if lit:
        return {"ok": True, "tv": "on", "via": "already on"}
    via = "key"
    if lit is None and not devmode.faking("tv") and not _on_network():
        # Asleep past the reach of adb. The packet brings its Wi-Fi back.
        if not _back_on_wifi(time.time() + WAKE_NET_S):
            return {"ok": False, "tv": "unknown",
                    "error": "The TV did not come back on the Wi-Fi. "
                             "Turn it on with its own remote once."}
        via = "wake packet"
        if awake():
            return {"ok": True, "tv": "on", "via": via}
    _key("KEYCODE_WAKEUP")
    # Poll tightly: the readback is cheap, so a long sleep here is pure added
    # latency between the panel lighting and Jarvis saying so.
    for i in range(60):
        if awake():
            return {"ok": True, "tv": "on", "via": via}
        if i in (10, 30):
            _key("KEYCODE_WAKEUP", sure=True)   # once more, the sure way
        time.sleep(0.2)
    return {"ok": False, "tv": "unknown",
            "error": "the TV did not wake; it may need the remote once"}


def on() -> dict:
    """What "TV on" means in this room: wake the panel AND land it on the
    Mac Mini's input (HDMI 2), which is Jarvis's home screen. Waking a TV
    that then sits on some other socket is half the job."""
    if tvlock.locked():
        return tvlock.refuse("on")
    if devmode.faking("tv"):
        devmode.tv(power=True, input=MINI_HW, app=None, page=HOME_URL)
        return {"ok": True, "tv": "on", "home": "opened",
                "input": "hdmi 2 (the Mac Mini)", "via": "sim"}
    sw = None
    lit = awake()
    if lit is None and not _on_network():
        # Asleep past the reach of adb. The packet brings its Wi-Fi back.
        if not _back_on_wifi(time.time() + WAKE_NET_S):
            return {"ok": False, "tv": "unknown",
                    "error": "The TV did not come back on the Wi-Fi. "
                             "Turn it on with its own remote once."}
        lit = awake()
    if not lit and _direct(MINI_HW, lit=True):
        # One request: the panel wakes onto HDMI 2. The old way (a wake key,
        # its wait, then the change) took 6 to 23 s.
        sw = {"ok": True, "input": "hdmi 2 (the Mac Mini)", "via": "one request"}
    else:
        woke = power(True)
        if not woke.get("ok"):
            return woke
        sw = switch_input("mini", asked=True)
    # The input can be on HDMI 2 yet show black, because the browser that
    # draws his home page is not running. Make sure it is. Never relaunch a
    # kiosk that is already on the stage or the OS: that would blank a screen
    # he is using.
    if _kiosk_home_running():
        home = "already up"
    else:
        home = "opened" if _launch_kiosk(HOME_URL) else "retired"
    out = {"ok": bool(sw.get("ok")), "tv": "on", "home": home}
    out.update({k: v for k, v in sw.items() if k not in ("ok",)})
    return out


def home() -> dict:
    if tvlock.locked():
        return tvlock.refuse("home")
    """Open the Fire OS/Insignia launcher, not Jarvis's Home screen."""
    _key("KEYCODE_HOME")
    return {"ok": True}


def jarvis_home() -> dict:
    """Put Jarvis Home on screen and select the Mini's HDMI input.

    Voice tools use ``home`` to mean Jarvis's own home.  Keep the Fire OS
    launcher available through :func:`home`, but never route the unqualified
    room command there: that strands Chris outside Jarvis's UI.
    """
    if tvlock.locked():
        return tvlock.refuse("jarvis_home")
    from . import stage

    shown = stage.show("os", {"screen": "home"})
    tv = on()
    return {
        "ok": bool(tv.get("ok")),
        "screen": "home",
        "stage_version": shown["version"],
        "tv": tv,
    }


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


_VOLUME_KEY = {"up": "KEYCODE_VOLUME_UP", "down": "KEYCODE_VOLUME_DOWN",
               "mute": "KEYCODE_VOLUME_MUTE"}


def volume(action: str) -> dict:
    if tvlock.locked():
        return tvlock.refuse("volume")
    key = _VOLUME_KEY[action]
    _key(key)
    return {"ok": True, "volume": action}


# The remote's volume keys. A key costs this TV about a second (the Java
# process Fire OS starts for `input`), so five quick taps on the phone took
# five seconds, one after the other, and every other press of the remote
# waited behind them (Chris, 2026-10-02: "sound is very buggy"). The taps are
# now collected: the first leaves at once, and the ones that arrive while it
# is on its way ride together in one call (see _keys: about 0.3 s each).
VOLUME_BATCH = 8            # keys in one call
# A held key repeats seven times a second (web/remote.js), which is faster
# than this TV takes them. No more wait than fit in one call, so the volume
# stops within about two seconds of the finger lifting instead of running on
# for as long as the hold lasted.
VOLUME_WAITING = VOLUME_BATCH
_VOLUME_COND = threading.Condition()
_VOLUME_TAPS: list[str] = []
_VOLUME = {"thread": None}
_UNDOES = {"up": "down", "down": "up", "mute": "mute"}


# Told the level the TV is at after a change from the remote, so the TV can
# draw it over whatever is on screen (server.py sets it). Never the reason
# a volume change fails.
on_level = None


def _landed(level: int, top: int) -> None:
    if on_level is None:
        return
    try:
        on_level(round(100 * level / max(1, top)))
    except Exception as e:
        _note(f"the volume bar did not go: {e}")


def volume_soon(action: str) -> dict:
    """Take a volume tap and answer at once; a worker sends it."""
    if tvlock.locked():
        return tvlock.refuse("volume")
    if action not in _VOLUME_KEY:
        raise KeyError(action)
    with _VOLUME_COND:
        if _VOLUME_TAPS and _VOLUME_TAPS[-1] == _UNDOES[action]:
            _VOLUME_TAPS.pop()          # an up and a down that have not left yet
        elif len(_VOLUME_TAPS) < VOLUME_WAITING:
            _VOLUME_TAPS.append(action)
        worker = _VOLUME["thread"]
        if worker is None or not worker.is_alive():
            worker = threading.Thread(target=_volume_worker, daemon=True, name="tv-volume")
            _VOLUME["thread"] = worker
            worker.start()
        _VOLUME_COND.notify()
    return {"ok": True, "volume": action}


def _volume_worker() -> None:
    while True:
        with _VOLUME_COND:
            while not _VOLUME_TAPS:
                _VOLUME_COND.wait()
            batch = _VOLUME_TAPS[:VOLUME_BATCH]
            del _VOLUME_TAPS[:VOLUME_BATCH]
        _keys(*[_VOLUME_KEY[a] for a in batch])
        _LEVEL["at"] = 0.0              # the number last read is old now
        if on_level is not None and "mute" not in batch:
            with _VOLUME_COND:
                more = bool(_VOLUME_TAPS)
            if not more:                # the last of the taps: show where it landed
                got = volume_level()
                if got.get("ok"):
                    _landed(got["level"], got.get("max") or 100)


# ------------------------------------------------------ the volume, by number
# The phone's volume slider (web/remote.js) sets a number instead of pressing
# a key many times. On this TV the volume is Android's music stream, 0 to 100
# (`media volume --stream 3 --get`, read on 2026-10-02 and 2026-10-04).
#
# There are two ways to set it, and they differ by ten times in speed:
#
# - The slow way, `media volume --set N --get`. Fire OS starts a Java process
#   for it: 1.03 s a call, measured twice on 2026-10-04. The link itself
#   answers in 0.07 s, so the whole second is that process starting.
# - The quick way, `service call audio ...`. It is a small native program,
#   so it costs about the 0.07 s of the link. It names the audio service's
#   functions by number, and those numbers belong to one firmware. A wrong
#   number is another function. So the quick way is used only after
#   volume_calibrate() has checked three of the numbers against what the slow
#   way reads, and only on the firmware it was checked on. Until then, and
#   after any firmware update, the slow way carries it.
#
# Either way the newest number wins: while one call is on its way, a newer
# level replaces the one waiting, so the TV ends on where the thumb stopped.
VOLUME_STREAM = "3"
VOLUME_FILE = config.APP_DIR / "var" / "tv_volume.json"
# Android 9's audio service, by number (IAudioService.aidl, in order).
_AUDIO = {"set": 7, "get": 12, "min": 13, "max": 14}
_SAYS_LEVEL = re.compile(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]")
_SAYS_PARCEL = re.compile(r"Result: Parcel\(\s*([0-9a-fA-F]{8})(?:\s+([0-9a-fA-F]{8}))?")
# What was last read or set: the level, its range, and when.
_LEVEL: dict = {"level": None, "low": 0, "high": 100, "at": 0.0,
                "fast": None, "set_missed": 0}
_LEVEL_COND = threading.Condition()
_LEVEL_WANT: list[int] = []         # at most one: the newest level asked for
_LEVEL_WORKER: dict = {"thread": None}
_LEVEL_BUSY = {"n": 0}              # 1 while a level is on its way to the TV
SET_MISSES = 2          # after this many sets that did not take, keys carry it
KEYS_AT_MOST = 24       # the most keys one move of the slider may turn into


def _media_volume(*extra: str) -> tuple[int, int, int] | None:
    """The slow way. Answers (level, lowest, highest), or None when the TV
    said nothing that reads as a level."""
    out = _adb("shell", "media", "volume", "--stream", VOLUME_STREAM, *extra)
    m = _SAYS_LEVEL.search(out)
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def _audio_call(code: int, *args: str) -> int | None:
    """The quick way: one function of the audio service, by number. Answers
    its number (0 for a function that answers nothing), or None when the
    service refused or said nothing."""
    out = _adb("shell", "service", "call", "audio", str(code), *args)
    m = _SAYS_PARCEL.search(out)
    if not m or int(m[1], 16) != 0:
        return None
    return int(m[2], 16) if m[2] else 0


def _firmware() -> str:
    return _adb("shell", "getprop", "ro.build.fingerprint").strip()


def _fast() -> bool:
    """True when the quick way was checked on the firmware the TV runs now.

    Asked of the file once, and again when the file changes: the check can
    be run from a shell on the Mini (volume_calibrate), and the server that
    is already running takes it up on the next change of the volume."""
    try:
        written = VOLUME_FILE.stat().st_mtime
    except OSError:
        written = 0.0
    if _LEVEL["fast"] is None or written != _LEVEL.get("file_at"):
        _LEVEL.update(fast=False, file_at=written)
        try:
            saved = json.loads(VOLUME_FILE.read_text())
            if saved.get("fast") is True and saved.get("codes") == _AUDIO:
                now = _firmware()
                _LEVEL["fast"] = bool(now) and now == saved.get("firmware")
        except Exception:
            pass
    return bool(_LEVEL["fast"])


def _remember(level: int, low: int | None = None, high: int | None = None) -> None:
    _LEVEL.update(level=int(level), at=time.time())
    if low is not None and high is not None and high > low:
        _LEVEL.update(low=int(low), high=int(high))


def _note(text: str) -> None:
    """One line in the room's log for a volume the TV was set to, so "the
    sound jumped" can be read back. Never in a test run or on the laptop."""
    if config.ENV.get("JARVIS_PROFILE") != "dev":
        print(f'{time.strftime("%d/%b/%Y %H:%M:%S")} tv: {text}', file=sys.stderr)


def volume_calibrate() -> dict:
    """Check the quick way against the slow one. Three reads, and the sound
    does not change.

    The top of the range is asked first. No other function of the service
    answers 100, so a firmware whose numbers differ is found on that read,
    before anything else is asked. All three must agree with the slow way;
    then the quick way is kept for this firmware (VOLUME_FILE)."""
    truth = _media_volume("--get")
    if not truth:
        return {"ok": False, "why": "the TV did not say its volume"}
    level, low, high = truth
    _remember(level, low, high)
    for name, want in (("max", high), ("min", low), ("get", level)):
        got = _audio_call(_AUDIO[name], "i32", VOLUME_STREAM)
        if got != want:
            _LEVEL["fast"] = False
            VOLUME_FILE.unlink(missing_ok=True)     # an older yes is no longer true
            return {"ok": False, "fast": False, "level": level,
                    "why": f"the quick way read {got} where the TV says {want} "
                           f"({name}), so the slider keeps the slow way"}
    firmware = _firmware()
    if not firmware:
        return {"ok": False, "fast": False, "why": "the TV did not say its firmware"}
    VOLUME_FILE.parent.mkdir(parents=True, exist_ok=True)
    VOLUME_FILE.write_text(json.dumps({"fast": True, "firmware": firmware, "codes": _AUDIO,
                                       "checked": time.strftime("%Y-%m-%d %H:%M")}, indent=1))
    _LEVEL.update(fast=True, file_at=VOLUME_FILE.stat().st_mtime)
    return {"ok": True, "fast": True, "level": level, "range": [low, high]}


def volume_known() -> dict | None:
    """The level last read or set, with its age in seconds. Asks the TV
    nothing. None before the first read."""
    if _LEVEL["level"] is None:
        return None
    return {"level": _LEVEL["level"], "max": _LEVEL["high"],
            "age": round(max(0.0, time.time() - _LEVEL["at"]), 1)}


def volume_level() -> dict:
    """Ask the TV its volume now: {"ok", "level", "max"}."""
    try:
        if _fast():
            level = _audio_call(_AUDIO["get"], "i32", VOLUME_STREAM)
            if level is not None and _LEVEL["low"] <= level <= _LEVEL["high"]:
                _remember(level)
                return {"ok": True, "level": level, "max": _LEVEL["high"]}
        got = _media_volume("--get")
    except Exception as e:
        return {"ok": False, "why": f"the TV did not say its volume: {e}"}
    if not got:
        return {"ok": False, "why": "the TV did not say its volume"}
    _remember(*got)
    return {"ok": True, "level": got[0], "max": got[2]}


def volume_set_soon(level: int) -> dict:
    """Take a level for the TV and answer at once; a worker sends it. A
    newer level replaces one that has not left yet."""
    if tvlock.locked():
        return tvlock.refuse("volume")
    level = max(_LEVEL["low"], min(_LEVEL["high"], int(level)))
    with _LEVEL_COND:
        _LEVEL_WANT[:] = [level]
        worker = _LEVEL_WORKER["thread"]
        if worker is None or not worker.is_alive():
            worker = threading.Thread(target=_level_worker, daemon=True, name="tv-volume-level")
            _LEVEL_WORKER["thread"] = worker
            worker.start()
        _LEVEL_COND.notify()
    return {"ok": True, "volume": level, "max": _LEVEL["high"]}


def _level_waiting() -> bool:
    with _LEVEL_COND:
        return bool(_LEVEL_WANT)


def _level_worker() -> None:
    while True:
        with _LEVEL_COND:
            while not _LEVEL_WANT:
                _LEVEL_COND.wait()
            level = _LEVEL_WANT.pop()
            _LEVEL_BUSY["n"] = 1
        try:
            _volume_send(level)
            if not _level_waiting() and _LEVEL["level"] is not None:
                _landed(_LEVEL["level"], _LEVEL["high"] or 100)
        except Exception as e:
            _note(f"volume {level} did not go: {e}")
        with _LEVEL_COND:
            _LEVEL_BUSY["n"] = 0
            _LEVEL_COND.notify_all()        # volume_settle is waiting on this


def _volume_send(level: int) -> None:
    """Set the TV to `level` by the quickest way that is known to work, and
    remember what the TV says it is at after."""
    was = _LEVEL["level"]
    if _fast():
        took = _audio_call(_AUDIO["set"], "i32", VOLUME_STREAM, "i32", str(level),
                           "i32", "0", "s16", "com.android.shell")
        if took is not None:
            if _level_waiting():            # a newer level is waiting: no time to look
                _remember(level)
                return
            if _audio_call(_AUDIO["get"], "i32", VOLUME_STREAM) == level:
                _remember(level)
                _note(f"volume {level} (was {was})")
                return
        # It answered and the level is not there: never trust it again here.
        _LEVEL["fast"] = False
        _note("the quick volume call did not take; using the slow one")
    if _LEVEL["set_missed"] < SET_MISSES:
        got = _media_volume("--set", str(level), "--get")
        if got:
            _remember(*got)
            if got[0] == level:
                _LEVEL["set_missed"] = 0
                _note(f"volume {level} (was {was})")
                return
            _LEVEL["set_missed"] += 1
            _note(f"asked for volume {level}, the TV says {got[0]}")
    # Setting by number does not work on this TV: press the key instead, the
    # way the old buttons did. Stops early when a newer level arrives.
    now = volume_level()
    if not now.get("ok"):
        return
    gap = level - now["level"]
    keys = [_VOLUME_KEY["up" if gap > 0 else "down"]] * min(abs(gap), KEYS_AT_MOST)
    for i in range(0, len(keys), VOLUME_BATCH):
        if _level_waiting():
            break
        _keys(*keys[i:i + VOLUME_BATCH])
    _LEVEL["at"] = 0.0
    _note(f"volume toward {level} with {len(keys)} keys")


def volume_settle(timeout: float = 5.0) -> None:
    """For the tests: wait until no level is waiting or on its way."""
    end = time.time() + timeout
    with _LEVEL_COND:
        while (_LEVEL_WANT or _LEVEL_BUSY["n"]) and time.time() < end:
            _LEVEL_COND.wait(0.05)


def _showing_hdmi(hw: str | None = None) -> bool:
    """True when an HDMI input is on screen. Pass hw to demand that one: the
    old any-input check happily reported success on the wrong socket."""
    try:
        top = _adb("shell",
                   "dumpsys activity activities | grep -m1 ResumedActivity")
        if ("inputpreference.player" not in top
                and "PassthroughPlayerActivity" not in top):
            return False
    except Exception:
        return False
    return current_input() == hw if hw else True


def _settle(seconds: float = 2.5) -> None:
    """Wait for the TV to be awake and interactive. Keys sent to a TV that is
    still coming out of standby land on whatever happens to have focus, which
    is how the picker used to end up on the wrong socket. A cold wake needs
    noticeably longer than a TV that was already on, and paying that here is
    far cheaper than sweeping the picker row afterwards."""
    cold = awake() is False
    for _ in range(12):
        if awake():
            break
        time.sleep(0.5)
    time.sleep(7.0 if cold else seconds)


def _direct(hw: str, lit: bool = False) -> bool:
    """Ask the TV's own switch service for one input, and read until the TV
    shows it. False when the TV refused the request or never moved, and the
    picker walk is then the way.

    The request also wakes a dark panel straight onto that input: lit in
    1.5 s and on HDMI 2 in 2.2 s on the real TV (2026-10-23), with no key.
    `lit` says the panel must be lit too, for a TV that was dark: its input
    list can still name the input it had before it slept."""
    try:
        out = _adb("shell", "am", "start-foreground-service", "-n", SWITCHER,
                   "--ei", "inputType", str(INPUT_TYPE[hw]))
    except Exception:
        return False
    finally:
        _route_changed()
    if "Starting service" not in out or "Error" in out:
        return False
    for _ in range(DIRECT_READS):
        if current_input() == hw and (not lit or awake()):
            # Again, so an answer read while the TV was between the two
            # inputs is not kept for the seconds after it lands.
            _route_changed()
            return True
        time.sleep(0.25)
    return False


# The order inputs appear in Amazon's on-screen picker, top to bottom. The
# HDMI sockets come first; HDMI2 (the Mac Mini) is always the top item. The
# walk drives focus to the top, then down to the wanted row.
PICKER_ORDER = ["HW5", "HW6", "HW4"]     # HDMI2, HDMI3, HDMI1


def switch_input(which: str = "mini", asked: bool = False) -> dict:
    """Put an HDMI input on screen, HDMI 2 (the Mac Mini) by default.

    `asked` is Chris. The television moves for his own words or for a button
    in the app, and for nothing else. Everything that runs on its own (the TV
    powering on, the wake word, a card Burse decided to paint) leaves a
    programme he is watching alone and lets the stage update behind it. See
    his_screen(), which is the one place that decides whose screen it is.

    First one request to the TV's own switch service (`_direct`): no picker
    opens, and no key is sent. A TV that was dark is woken and given its
    settle first.

    When that fails, walk Amazon's on-screen input picker: the direct-tune
    intent and every other API need the TUNE_INPUT / LAUNCH_INPUTS permission,
    which adb is denied (a cold `am start` on the passthrough player raises
    SecurityException and does not switch). KEYCODE_TV_INPUT opens the picker
    with NO permission, and the choice is walked with the D-pad. The picker is
    a system overlay, so it never changes the resumed activity;
    current_input() reads the real HDMI session and is the only truth.

    The keys MUST reach the panel through the plain `input keyevent` injector
    (which _key falls back to): on this firmware `cmd input` answers "No shell
    command implementation." and drops the key, which is what silently broke
    this walk before. Focus is driven to the top of the list (UP clamps there)
    and then down to the target row, so it does not matter where the picker
    opens focused.
    """
    if tvlock.locked():
        return tvlock.refuse("switch_input")
    target = MINI_HW if which in ("mini", "mac", "computer") else HDMI.get(which)
    if target is None:
        raise ValueError(f"Unknown input {which!r}; use mini or hdmi1..hdmi3")
    label = f"hdmi {PORT[target]}" + (" (the Mac Mini)" if target == MINI_HW else "")
    if not asked and his_screen():
        return {"ok": False, "held": True, "wanted": label, "retry": False,
                "why": "Chris is watching something on the TV, so the input "
                       "stayed where it is",
                "say": "Do not say it is on the television. The stage has it, "
                       "and he can reach it from his phone or by asking for "
                       "the TV out loud.",
                "move_it": "he has to ask, or press the input in the app"}
    if devmode.faking("tv"):
        devmode.tv(power=True, input=target, app="input")
        return {"ok": True, "input": label, "via": "sim"}
    row = PICKER_ORDER.index(target) if target in PICKER_ORDER else 0

    # Ask before acting. Two cheap readbacks (~0.2 s together) decide whether
    # any of the expensive work below is needed at all. This used to sit after
    # a redundant wake key and a 2.5 s settle, so the overwhelmingly common
    # case (the TV is on and already on this input) paid ~3.9 s to discover it
    # had nothing to do.
    lit = awake()
    if lit and current_input() == target:
        return {"ok": True, "input": label, "via": "already there"}

    # Only wake a panel that is actually dark. on() calls power(True) first,
    # so this key was pure cost (~1.3 s) on every turn-on. The switch service
    # needs no settle, so the request goes the moment the panel is lit; the
    # old 7 s settle came first and was there only for the picker's keys.
    if not lit:
        # The request wakes a dark panel onto the input by itself.
        if lit is False and _direct(target, lit=True):
            return {"ok": True, "input": label, "via": "one request"}
        woke = power(True)
        if not woke.get("ok"):
            return {"ok": False, "wanted": label, "error": woke.get("error")}
        if current_input() == target:
            return {"ok": True, "input": label, "via": "already there"}

    if _direct(target):
        return {"ok": True, "input": label, "via": "direct"}

    # The picker's keys land on whatever has focus, so the TV gets its
    # settle here, before the walk. The request above needed none.
    _settle()
    if current_input() == target:
        return {"ok": True, "input": label, "via": "already there"}

    for attempt in range(2):
        _key("KEYCODE_TV_INPUT")          # opens the picker (no permission)
        time.sleep(1.8)
        # Attempt 0 batches the walk into one `input` call: Fire OS spawns one
        # Java process for the lot (~0.3 s per extra key instead of ~1.3 s).
        # Attempt 1 falls back to the proven one-key-at-a-time walk with its
        # pauses, in case this picker drops keys that arrive back to back.
        # Either way current_input() below is the only thing that decides
        # success, so the fast path can never quietly land on the wrong socket.
        walk = ["KEYCODE_DPAD_UP"] * 6 + ["KEYCODE_DPAD_DOWN"] * row
        if attempt == 0:
            _keys(*walk)
        else:
            for key in walk:
                _key(key)
                time.sleep(0.3)
        _key("KEYCODE_DPAD_CENTER")
        for _ in range(12):               # up to ~6s for the HDMI session
            time.sleep(0.5)
            if current_input() == target:
                return {"ok": True, "input": label,
                        "via": "picker" if attempt == 0 else "picker, retried"}

    landed = current_input()
    return {"ok": landed == target, "input": PORT.get(landed or "", landed),
            "wanted": label, "note": None if landed == target else
            "walked the picker but the input did not land"}


def launch(app: str) -> dict:
    if tvlock.locked():
        return tvlock.refuse("launch")
    pkg = APPS.get(app.strip().lower())
    if not pkg:
        raise ValueError(f"Unknown app {app!r}; know: {', '.join(APPS)}")
    _key("KEYCODE_WAKEUP")
    _adb("shell", "monkey", "-p", pkg, "1")
    return {"ok": True, "launched": app}


def _kiosk_home_running() -> bool:
    """True when the kiosk browser is up AND a tab is actually on his home
    page (the stage or the OS). Reads the browser over CDP, never the Chrome
    process cmdline: the cmdline keeps the launch URL after a tab navigates
    away, so a process check calls a browser sitting on a dead chrome://
    screen (or on youtube) 'home' and on() then leaves a blank or a video up.
    Only reused when a real home tab is live, so on() relaunches otherwise."""
    from . import kiosk
    try:
        return kiosk.alive() and any(
            kiosk._is_home(t.get("url", "")) for t in kiosk.pages())
    except Exception:
        return False


def _launch_kiosk(url: str) -> bool:
    """Open the fullscreen kiosk browser at url, killing any prior instance
    first. Chrome needs real time to release its profile lock; relaunching
    too early hands the URL to the dying instance and nothing changes.

    Returns False when the kiosk is retired, which is the normal case now.

    This is the SECOND way into that Chrome, and it is the one that bit.
    Retiring the kiosk in kiosk.py left this path wide open, so firetv.on()
    quietly relaunched the browser on top of BurseStage.app. The stage page
    then ran inside Chrome with no native bridge, the browser panel silently
    fell back to an iframe, and YouTube refused to connect. One switch, and
    every door has to read it."""
    from . import kiosk
    if not kiosk.ENABLED:
        return False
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
    return True


def show_page(url: str, asked: bool = False) -> dict:
    """Flip the TV to the Mini's input and open a fullscreen browser there.

    `asked` rides along to switch_input: opening a page is not a reason to
    take the television off something Chris is watching.

    The kiosk is asked first. It used to be asked after the input moved, so
    "tv page" took the screen off whatever Chris was watching and then said
    the kiosk was retired, which is every time now (2026-10-21 audit)."""
    from . import kiosk
    if not kiosk.ENABLED:
        return {"ok": False, "page": url, "why": "the kiosk is retired; "
                "BurseStage.app owns the screen. Use the browser panel."}
    if devmode.faking("tv"):
        devmode.tv(power=True, input=MINI_HW, app="page", page=url)
        return {"ok": True, "page": url, "simulated": True}
    sw = switch_input("mini", asked=asked)
    if sw.get("held") is True:
        return dict(sw, page=url)
    if not _launch_kiosk(url):
        return {"ok": False, "page": url, "why": "the kiosk did not start"}
    return {"ok": True, "page": url}


def close_page() -> dict:
    subprocess.run(["pkill", "-f", KIOSK_MARK], capture_output=True)
    return {"ok": True, "page": "closed"}
