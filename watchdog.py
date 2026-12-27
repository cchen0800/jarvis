"""The one process whose job is to say the room is dead.

An audit on 2026-08-30 found three of the four daemons unloaded, the brain
agent disabled, and the stage binary four commits stale, and nothing anywhere
had told Chris. KeepAlive restarts a crash, but it cannot restart an unloaded
agent, and no restart policy tells a person anything. He found out by talking
to a dead room, which the README names as the worst failure this house has.

So this watches, and it only watches. It never loads an agent, never
restarts anything, never touches the room: an unloaded agent might be Chris
muting the Mini on purpose, and a watchdog that guesses wrong about that is
worse than none. It checks, it dedupes, and it tells him on Telegram.

Standalone on purpose: stdlib only, no homectl import. The watchdog must
keep working on the day the app code is the thing that is broken.

Checks, every WATCHDOG_INTERVAL_S (default 300):
- every LaunchAgent in WATCHDOG_AGENTS is loaded and not disabled
- the server answers /health on 127.0.0.1 (IPv4 by name: the house wifi
  advertises IPv6 with no route behind it)
- the ear accepts a connection on :18132, the brain on :18134
- the stage is hosting what the server believes it shows (/tv/report)
- the stage binary is newer than the last commit that touched its source
- any log over WATCHDOG_LOG_MAX_MB is rotated to .1 (the one write it does)

Telling him:
- WATCHDOG_TG_TOKEN + WATCHDOG_TG_CHAT send a Telegram message; unset, the
  faults go to this log only.
- One notice per fault per WATCHDOG_RENOTIFY_H hours, and one when it clears.
- Quiet hours (23:00-08:00) hold the phone buzz for morning. The fault is
  not marked sent, so it goes out on the first tick after 08:00.
- `touch var/watchdog.snooze` silences notifications for
  WATCHDOG_SNOOZE_H hours from the file's mtime: the dial for "I know, I
  did it on purpose" that is not the off switch.
- The power switch being off is context, not silence: a dead daemon is
  still reported, with a line saying quiet was chosen.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path


def _prefer_ipv4() -> None:
    """Sort IPv4 answers ahead of IPv6 so Telegram never stalls on broken IPv6."""
    real = socket.getaddrinfo
    if getattr(real, "_prefer_ipv4", False):
        return

    def wrapped(host, port, family=0, type=0, proto=0, flags=0):
        rows = real(host, port, family, type, proto, flags)
        return sorted(rows, key=lambda r: 0 if r[0] == socket.AF_INET else 1)

    wrapped._prefer_ipv4 = True  # type: ignore[attr-defined]
    socket.getaddrinfo = wrapped


_prefer_ipv4()

APP_DIR = Path(__file__).resolve().parent
VAR = APP_DIR / "var"
STATE_FILE = VAR / "watchdog.json"
SNOOZE_FILE = VAR / "watchdog.snooze"
POWER_FILE = VAR / "power.json"


def _load_env() -> dict:
    """The same shell-style .env homectl reads, parsed with no homectl."""
    env: dict[str, str] = {}
    path = APP_DIR / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in (chr(34), chr(39)):
                    v = v[1:-1]
                env[k.strip()] = v
    env.update(os.environ)
    return env


ENV = _load_env()
TOKEN = ENV.get("HOMECTL_TOKEN", "")
INTERVAL_S = float(ENV.get("WATCHDOG_INTERVAL_S", "300"))
RENOTIFY_H = float(ENV.get("WATCHDOG_RENOTIFY_H", "6"))
SNOOZE_H = float(ENV.get("WATCHDOG_SNOOZE_H", "12"))
LOG_MAX_MB = float(ENV.get("WATCHDOG_LOG_MAX_MB", "50"))
TG_TOKEN = ENV.get("WATCHDOG_TG_TOKEN", "")
TG_CHAT = ENV.get("WATCHDOG_TG_CHAT", "")
# The camera's recorder too: when it stopped, nothing said so, and the
# phone showed its last status as if it still recorded (2026-10-21 audit).
AGENTS = [a for a in ENV.get(
    "WATCHDOG_AGENTS",
    "com.chris.homectl,com.chris.jarvis-ears,com.chris.jarvis-brain,"
    "com.chris.homectl-watcher,com.chris.burse-stage,"
    "com.chris.jarvis-guard").split(",") if a]
STAGE_APP = Path(ENV.get(
    "WATCHDOG_STAGE_APP",
    str(Path.home() / "apps/homectl/BurseStage/BurseStage.app"
        "/Contents/MacOS/BurseStage")))
SERVER = "http://127.0.0.1:" + ENV.get("HOMECTL_PORT", "18130")
EARS_PORT = int(ENV.get("EARS_PORT", "18132"))
BRAIN_PORT = 18134
QUIET_FROM, QUIET_TO = 23, 8   # matches ambient.py's quiet hours


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the checks

def _launchctl(*args: str) -> tuple[int, str]:
    try:
        out = subprocess.run(["launchctl", *args], capture_output=True,
                             text=True, timeout=10)
        return out.returncode, out.stdout + out.stderr
    except Exception as e:
        return 1, str(e)


def check_agents() -> list[str]:
    faults = []
    uid = os.getuid()
    _, disabled = _launchctl("print-disabled", f"gui/{uid}")
    for label in AGENTS:
        if f'"{label}" => disabled' in disabled or \
                f'"{label}" => true' in disabled:
            faults.append(f"{label} is disabled: launchd will never start it")
            continue
        rc, _ = _launchctl("print", f"gui/{uid}/{label}")
        if rc != 0:
            faults.append(f"{label} is not loaded: it is not running and "
                          "KeepAlive cannot bring it back")
    return faults


def _http(path: str, timeout: float = 6.0) -> dict:
    req = urllib.request.Request(SERVER + path)
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def check_server() -> list[str]:
    try:
        _http("/health")
        return []
    except Exception as e:
        return [f"the server does not answer /health: {e}"]


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=4):
            return True
    except Exception:
        return False


def check_ports() -> list[str]:
    faults = []
    if not _port_open(EARS_PORT):
        faults.append(f"the ear accepts nothing on :{EARS_PORT}: "
                      "the room cannot hear")
    if not _port_open(BRAIN_PORT):
        faults.append(f"the warm brain accepts nothing on :{BRAIN_PORT}: "
                      "answers fall back to the slow path")
    return faults


def check_stage_report() -> list[str]:
    """The server's own comparison of what it asked for against what the
    appliance says it shows. A report the server cannot produce is a fault in
    the server, already caught above, so failures here stay quiet."""
    try:
        report = _http("/tv/report")
    except Exception:
        return []
    faults = []
    if report.get("hosting") is False:
        faults.append("the appliance is not hosting the stage: "
                      + str(report.get("because", "no reason given")))
    elif report.get("drawn") is False:
        faults.append("the stage page stopped drawing: "
                      + str(report.get("because", "no recent ack")))
    elif report.get("agrees") is False:
        faults.append("the TV disagrees with the server: "
                      + str(report.get("because", "state mismatch")))
    return faults


def check_camera(now: float | None = None) -> list[str]:
    """Alert if guard's status.json exists and recording stopped or went stale."""
    status_file = VAR / "cam" / "status.json"
    if not status_file.exists():
        return []
    now = time.time() if now is None else now
    try:
        row = json.loads(status_file.read_text())
        age = now - status_file.stat().st_mtime
    except (OSError, ValueError):
        return ["the camera status is unreadable: check var/cam/status.json"]
    if row.get("off") or row.get("call"):
        return []
    if age > 180:
        return [f"the camera stopped reporting: status is {int(age)}s old"]
    if row.get("recording") is False:
        return ["the camera is not recording: check guard.py and camera permission"]
    return []


def check_stage_binary() -> list[str]:
    """A push restarts the daemons but nothing rebuilds the Swift appliance,
    so the TV can run last week's stage with every other check green."""
    if not STAGE_APP.exists():
        return []                # this machine does not run the appliance
    try:
        out = subprocess.run(
            ["git", "-C", str(APP_DIR), "log", "-1", "--format=%ct",
             "--", "BurseStage/Sources", "BurseStage/Package.swift"],
            capture_output=True, text=True, timeout=10)
        committed = int(out.stdout.strip() or 0)
    except Exception:
        return []
    if committed and STAGE_APP.stat().st_mtime < committed:
        when = datetime.fromtimestamp(committed).strftime("%m-%d %H:%M")
        return ["the stage binary is older than its source: commits since "
                f"{when} are not on the TV. Run BurseStage/build.sh and "
                "kickstart com.chris.burse-stage"]
    return []


def check_hook() -> list[str]:
    """The deploy hook is installed by hand, so an edited tools/post-receive
    can sit undeployed forever while every push runs the old one."""
    installed = Path(ENV.get(
        "WATCHDOG_HOOK",
        str(Path.home() / "git/jarvis.git/hooks/post-receive")))
    ours = APP_DIR / "tools" / "post-receive"
    try:
        if installed.exists() and ours.exists() and \
                installed.read_bytes() != ours.read_bytes():
            return ["the installed deploy hook differs from tools/"
                    "post-receive: run tools/install-hook.sh"]
    except Exception:
        pass
    return []


FEEDER_FILE = VAR / "feeder_watch.json"
FEEDER_STALE_S = 3600          # older than this, the server is down: said above
FEEDER_OFFLINE_S = 2 * 3600    # the feeder off the Wi-Fi this long is a fault


def check_feeder(now: float | None = None) -> list[str]:
    """TJ's meals (the audit of 2026-10-25: no meal on record for four days,
    and nobody was told). homectl's feeder watch writes what it found to
    var/feeder_watch.json; this reads only that file. A meal that did not
    drop, and a feeder off the Wi-Fi for two hours, are faults. A missing
    or stale file says nothing: a dead server is its own fault."""
    now = time.time() if now is None else now
    try:
        row = json.loads(FEEDER_FILE.read_text())
    except (OSError, ValueError):
        return []
    if now - float(row.get("at") or 0) > FEEDER_STALE_S:
        return []
    out = []
    late = row.get("missed")
    if isinstance(late, dict) and late.get("time"):
        when = datetime.fromtimestamp(float(late.get("due") or now)).strftime("%a %H:%M")
        out.append(f"TJ's meal did not drop: the {late['time']} meal ({when}) is not on the "
                   "feeder's record. Look at his bowl, the feeder's plug and its Wi-Fi light.")
    since = row.get("offline_since")
    if since and now - float(since) >= FEEDER_OFFLINE_S:
        when = datetime.fromtimestamp(float(since)).strftime("%a %H:%M")
        out.append(f"TJ's feeder is off the Wi-Fi: since {when}. Meals still drop if it has "
                   "power, but nothing can read it or feed him.")
    return out


def rotate_logs() -> None:
    targets = list(APP_DIR.glob("*.log")) + [
        APP_DIR / "BurseStage" / "stage.log",
        VAR / "spotify-device.log",
    ]
    for logfile in targets:
        try:
            if not logfile.exists():
                continue
            if logfile.stat().st_size > LOG_MAX_MB * 1024 * 1024:
                rolled = logfile.with_suffix(logfile.suffix + ".1")
                # Copy-and-truncate keeps open launchd file descriptors valid
                # instead of leaking disk space on unlinked renamed inodes.
                shutil.copyfile(logfile, rolled)
                with open(logfile, "r+") as f:
                    f.truncate(0)
                log(f"rotated {logfile.name}")
        except Exception as e:
            log(f"could not rotate {logfile.name}: {e}")


# ------------------------------------------------------------- telling Chris

def _power_is_off() -> bool:
    try:
        return json.loads(POWER_FILE.read_text()).get("on") is False
    except Exception:
        return False              # a torn read means ON, same as standby.py


def _snoozed() -> bool:
    try:
        return time.time() - SNOOZE_FILE.stat().st_mtime < SNOOZE_H * 3600
    except OSError:
        return False


def _quiet_hours() -> bool:
    hour = datetime.now().hour
    return hour >= QUIET_FROM or hour < QUIET_TO


def _telegram(text: str) -> bool:
    if not (TG_TOKEN and TG_CHAT):
        return False
    try:
        data = urllib.parse.urlencode(
            {"chat_id": TG_CHAT, "text": text}).encode()
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            data=data, timeout=10)
        return True
    except Exception as e:
        log(f"telegram send failed: {e}")
        return False


def _state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    try:
        VAR.mkdir(exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(STATE_FILE)
    except Exception as e:
        log(f"could not save state: {e}")


def fault_key(fault: str) -> str:
    """What is wrong, without the error text that follows it."""
    return str(fault).split(": ", 1)[0]


def plan(faults: list[str], sent: dict, now: float,
         snoozed: bool, quiet: bool) -> dict:
    """Which faults go out, which clears go out, and the new sent map.

    Pure, so the dedupe rules are testable without a room: one notice per
    fault per RENOTIFY_H hours, a clear notice only for a fault that was
    announced, a snooze swallows everything, and quiet hours hold the
    notice rather than dropping it (nothing is marked sent, so the first
    tick after 08:00 delivers it: a dead room at 3am waits for morning).
    """
    # A fault is known by what is wrong, not by the error text after it: a
    # dead server that went from "refused" to "timed out" was a new fault,
    # and Chris got "back to normal" and "a problem" in one tick while it
    # was still down (2026-10-21 audit). A saved map with whole lines in it
    # folds onto the same names.
    current = {fault_key(f): f for f in faults}
    known: dict[str, float] = {}
    for f, t in sent.items():
        known[fault_key(f)] = max(t, known.get(fault_key(f), 0.0))
    cleared = [k for k in known if k not in current]
    fresh = [f for k, f in current.items()
             if k not in known or now - known[k] > RENOTIFY_H * 3600]
    new_sent = {k: t for k, t in known.items() if k in current}
    if snoozed or quiet:
        return {"notify": [], "clears": [], "sent": new_sent,
                "held": fresh, "cleared_quietly": cleared}
    for f in fresh:
        new_sent[fault_key(f)] = now
    return {"notify": fresh, "clears": cleared, "sent": new_sent,
            "held": [], "cleared_quietly": []}


def tick() -> None:
    faults = (check_agents() + check_server() + check_ports()
              + check_stage_report() + check_stage_binary() + check_hook()
              + check_feeder() + check_camera())
    rotate_logs()

    state = _state()
    now = time.time()
    for fault in faults:
        log(f"FAULT: {fault}")

    p = plan(faults, state.get("sent", {}), now, _snoozed(), _quiet_hours())
    if p["held"]:
        log("snoozed or quiet hours; holding the notice")
    if p["notify"]:
        lines = ["the room has a problem:"] + [f"- {f}" for f in p["notify"]]
        if _power_is_off():
            lines.append("(the power switch is off, so quiet is chosen; "
                         "these are still machine faults)")
        if not _telegram("\n".join(lines)):
            log("no telegram configured; the fault is only in this log")
            # Not marked sent: an unconfigured or failed channel must not eat
            # the notice, so it retries next tick instead of waiting RENOTIFY_H.
            for f in p["notify"]:
                p["sent"].pop(fault_key(f), None)
    if p["clears"]:
        _telegram("back to normal:\n"
                  + "\n".join(f"- {f}" for f in p["clears"]))

    state["sent"] = p["sent"]
    state["last_tick"] = now
    state["faults"] = sorted(set(faults))
    _save_state(state)


def main() -> int:
    log(f"watchdog up: {len(AGENTS)} agents, every {INTERVAL_S:.0f}s, "
        + ("telegram on" if TG_TOKEN and TG_CHAT else "log only"))
    while True:
        try:
            tick()
        except Exception as e:
            log(f"tick failed: {e}")
        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    sys.exit(main())
