"""The living room TV, an LG, worked over the Wi-Fi: power, and which input.

The bedroom TV is a Fire TV and `firetv.py` works it over adb. The living
room TV is an LG, and this file is its `firetv.py`: on, off, which input it
shows, switch to that one. The phone remote's power key reaches it through
`POST /living-tv` in server.py.

The living room TV has two things plugged into it: the P3 (the PC that runs
the Jarvis screen) and the PS5. Nothing else in this repo can move it between
them, because a PC never tells a TV "switch to me". The TV itself can be told.

An LG webOS TV keeps a websocket open on port 3001. A client says who it is,
the TV puts "Accept?" on the screen once, and from then on a stored key gets
straight in. After that it is plain questions and answers: which inputs are
there, which one is showing, switch to that one, turn off.

Five things to know before changing this file:

- **The TV is shared.** Nothing here runs on its own. Every switch comes from
  a button Chris pressed (see `the-tv-input-is-his` in the notes).
- **A TV that is off does not answer at all.** Its socket is gone, so "off"
  and "unplugged" look the same from here. `status()` says `reachable: False`
  and `on: None` (not known). It says `on: False` only when the TV said so
  itself, or when this file turned it off and it has been silent since.
- **Off cannot hear the websocket, so on is a different door.** `on()` sends
  a wake packet to the TV's network card (Wake-on-LAN). The TV obeys it only
  with "Turn on via Wi-Fi" switched on in its own settings. Nothing here can
  read that setting; a TV that stays dark after `on()` is how it shows.
- **The wake packet needs the card's number (the MAC), and only a TV that is
  on gives it up.** It is learned two ways while the TV answers, and kept in
  the store for the day the TV is off: off this machine's address table,
  and from the TV's own software page. Two ways, because a Mac can hide its
  address table from a program (the laptop did on 2026-10-04, macOS 27),
  and the TV's page may name its cable card while it is on the Wi-Fi. The
  wake goes to every number learned.
- **The key is one machine's.** It lives in ~/.config/jarvis-livingroom, next
  to the P3 gateway's key, outside the repo and outside var/, so a deploy or a
  new worktree does not lose it. Pair once on each machine that runs this.
"""
from __future__ import annotations

import json
import re
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path

from . import devmode

STORE = Path.home() / ".config/jarvis-livingroom/lgtv.json"
PORT = 3001
TIMEOUT = 6
# A status read is a poll, and a TV that is off never answers. On the home
# Wi-Fi a TV that is on answers in well under a second.
QUICK = 2.5
# How long the TV leaves "Accept?" on the screen before it gives up.
PAIR_WAIT = 60
# How long a TV may take from the wake packet to answering its socket.
WAKE_WAIT = 30
# How long a TV may take to go dark after it was told to turn off.
OFF_SETTLE = 20
# How often the wake packet is sent again while the TV stays silent.
WAKE_EVERY = 5
# A search of the Wi-Fi costs three seconds. One a minute is enough to find a
# TV whose address changed, without three more seconds on every poll of a TV
# that is simply off.
SEARCH_EVERY = 60
# The TV's own name for the service a remote app talks to. Asking for it by
# name means only an LG TV answers, not every speaker on the Wi-Fi.
SSDP_ST = "urn:lge-com:service:webos-second-screen:1"
# By its full path: a daemon's PATH is short, and not the same on every Mac.
ARP = "/usr/sbin/arp" if Path("/usr/sbin/arp").exists() else "arp"
# A whole card number, aa:bb:cc:dd:ee:ff, and not a piece of a longer one.
MAC_RE = re.compile(r"(?<![0-9a-f:-])(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}(?![0-9a-f:-])", re.I)
# How long before the TV is asked for its own card number again, when it
# gave none.
ASK_TV_EVERY = 3600

# What we ask the TV to let us do. The TV shows this list on the Accept screen
# as plain permissions; it is the short one, only inputs and power.
REGISTER = {
    "forcePairing": False,
    "pairingType": "PROMPT",
    "manifest": {
        "appVersion": "1.1",
        "manifestVersion": 1,
        "permissions": [
            "CONTROL_INPUT_TV", "CONTROL_POWER", "CONTROL_TV_SCREEN", "LAUNCH",
            "READ_APP_STATUS", "READ_INPUT_DEVICE_LIST", "READ_POWER_STATE",
            "READ_RUNNING_APPS", "READ_TV_CURRENT_TIME", "TEST_OPEN",
            "TEST_PROTECTED", "WRITE_NOTIFICATION_TOAST",
        ],
    },
}
# Power states that mean the picture is off, though the TV still answers.
DARK = {"suspend", "active standby", "power off", "screen off"}

_lock = threading.Lock()
# One wake at a time. A second press while the first still waits for the TV
# joins it, it does not start another half minute of knocking.
_waking = threading.Lock()
_searched = 0.0
# The last wake: when it was sent and whether the TV answered. None while
# the wait is still running.
_wake: dict = {"at": 0.0, "ok": None}
# True while Accept is on the TV's screen. A status read in that minute must
# not wait behind it.
_pairing = False
# The dev profile's pretend TV: two inputs, on, showing the P3.
# `wakes` False is a TV with "Turn on via Wi-Fi" off; `delay` is how many
# seconds the pretend TV takes to wake; `silent` is a TV that stopped
# answering for no reason this room knows.
_FAKE = {"on": True, "input": "HDMI_1", "paired": True, "wakes": True, "delay": 0,
         "silent": False}
_FAKE_INPUTS = [{"id": "HDMI_1", "label": "PC", "connected": True},
                {"id": "HDMI_2", "label": "PlayStation 5", "connected": True}]


class NotPaired(RuntimeError):
    """The TV does not know this machine yet. Someone has to press Accept."""


# ------------------------------------------------------------------ the store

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


# ---------------------------------------------------------------- finding it

def discover(timeout: float = 3.0) -> str | None:
    """Ask the Wi-Fi for an LG TV by its service name. Its address, or None."""
    ask = ("M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n"
           'MAN: "ssdp:discover"\r\nMX: 1\r\nST: ' + SSDP_ST + "\r\n\r\n").encode()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.5)
    try:
        for _ in range(2):
            try:
                sock.sendto(ask, ("239.255.255.250", 1900))
            except OSError:
                pass
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                packet, sender = sock.recvfrom(4096)
            except OSError:
                continue
            if SSDP_ST in packet.decode(errors="replace"):
                return sender[0]
    finally:
        sock.close()
    return None


def _host(fresh: bool = False) -> str | None:
    """The TV's address. The router hands it out, so it is found, never typed:
    the last one that worked first, a new search when that one is gone."""
    global _searched
    saved = _read().get("ip")
    if saved and not fresh:
        return saved
    if saved and time.time() - _searched < SEARCH_EVERY:
        return None
    _searched = time.time()
    found = discover()
    if found and found != saved:
        _write({"ip": found})
    return found or None


def _mac_of(host: str) -> str | None:
    """The network card number this machine has on file for an address it
    just talked to, as aa:bb:cc:dd:ee:ff. None when the table has none."""
    try:
        out = subprocess.run([ARP, "-n", host], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return None
    m = re.search(r"\b((?:[0-9a-f]{1,2}[:-]){5}[0-9a-f]{1,2})\b", out, re.I)
    if not m:
        return None
    # macOS drops a leading zero in each pair.
    return ":".join(part.zfill(2) for part in re.split(r"[:-]", m.group(1).lower()))


def _macs(saved: dict | None = None) -> list[str]:
    """Every card number on file for the TV: the one this machine saw it
    use first, then the ones the TV gave for itself."""
    saved = _read() if saved is None else saved
    out = []
    for mac in [saved.get("mac"), *(saved.get("macs") or [])]:
        if isinstance(mac, str) and MAC_RE.fullmatch(mac) and mac.lower() not in out:
            out.append(mac.lower())
    return out


def _ask_tv_for_macs(line) -> None:
    """Ask the TV for its own card number, once. Its software page carries
    one as `device_id`. A TV that gives none is asked again in an hour."""
    saved = _read()
    if saved.get("macs") or time.time() - (saved.get("asked_tv_at") or 0) < ASK_TV_EVERY:
        return
    found: list[str] = []
    try:
        page = line.ask("com.webos.service.update/getCurrentSWInformation")
        found = [m.lower().replace("-", ":") for m in MAC_RE.findall(json.dumps(page))]
    except Exception:
        pass
    _write({"asked_tv_at": time.time(), "macs": sorted(set(found))})


# ------------------------------------------------------------- talking to it

class _Line:
    """One open conversation with the TV. Short lived: open, ask, close."""

    def __init__(self, host: str, timeout: float = TIMEOUT):
        from websockets.sync.client import connect
        # The TV signs its own certificate, so there is nothing to check it
        # against. The line stays on the home Wi-Fi.
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.ws = connect(f"wss://{host}:{PORT}", ssl=ctx, open_timeout=timeout,
                          close_timeout=1, max_size=2 ** 20)
        self.timeout = timeout
        self.n = 0

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass

    def _answer(self, want: str, timeout: float) -> dict:
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise TimeoutError("The TV did not answer in time.")
            msg = json.loads(self.ws.recv(timeout=left))
            if msg.get("id") == want:
                return msg

    def register(self, key: str | None, wait: float = TIMEOUT) -> str:
        """Say who we are. Returns the key the TV knows us by.

        With a good key the TV answers at once. With none, or a stale one, it
        puts Accept on the screen and answers when someone presses it."""
        payload = dict(REGISTER)
        if key:
            payload["client-key"] = key
        self.ws.send(json.dumps({"type": "register", "id": "register_0", "payload": payload}))
        deadline = time.time() + wait
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise NotPaired("Nobody pressed Accept on the TV.")
            try:
                msg = self._answer("register_0", left)
            except TimeoutError:
                raise NotPaired("Nobody pressed Accept on the TV.") from None
            if msg.get("type") == "registered":
                return str(msg.get("payload", {}).get("client-key") or key or "")
            if msg.get("type") == "error":
                raise NotPaired(str(msg.get("error") or "The TV refused."))
            # Anything else is "the question is on the screen": keep waiting.

    def ask(self, uri: str, payload: dict | None = None) -> dict:
        self.n += 1
        ident = f"q{self.n}"
        self.ws.send(json.dumps({"type": "request", "id": ident, "uri": "ssap://" + uri,
                                 "payload": payload or {}}))
        msg = self._answer(ident, self.timeout)
        body = msg.get("payload") or {}
        if msg.get("type") == "error" or body.get("returnValue") is False:
            raise RuntimeError(str(msg.get("error") or body.get("errorText") or "The TV refused."))
        return body


def _open(prompt: bool = False, timeout: float = TIMEOUT) -> _Line:
    """A registered line to the TV. Without `prompt`, a machine the TV does not
    know is refused here and never puts a question on the screen."""
    saved = _read()
    key = saved.get("key")
    if not key and not prompt:
        raise NotPaired("This machine is not paired with the TV yet.")
    last = None
    for fresh in (False, True):
        host = _host(fresh=fresh)
        if not host:
            continue
        try:
            line = _Line(host, timeout)
        except Exception as e:
            last = e
            continue
        try:
            got = line.register(key, wait=PAIR_WAIT if prompt else TIMEOUT)
        except Exception:
            line.close()
            raise
        patch = {}
        if got and got != key:
            patch.update(key=got, ip=host, paired_at=time.time())
        # Asked once for an address, not on every poll.
        if not saved.get("mac") or saved.get("ip") != host:
            mac = _mac_of(host)
            if mac and mac != saved.get("mac"):
                patch.update(mac=mac, ip=host)
        if patch:
            _write(patch)
        return line
    raise ConnectionError(str(last) if last else "The TV was not found on the Wi-Fi.")


# ------------------------------------------------------------- what it shows

def _roles(inputs: list[dict]) -> dict:
    """Which input is the PS5 and which is the P3.

    The TV names an input after what is plugged in ("PlayStation 5", "PC"),
    so the first answer is read off those names. A P3 the TV gave no name
    is the one other thing plugged in, when there is exactly one.
    `set_inputs` overrides both."""
    saved = _read()
    ids = {i["id"] for i in inputs}
    out = {}
    for role, pattern in (("ps5", r"playstation|ps ?5"), ("pc", r"\bpc\b|jarvis|p3|computer")):
        pick = saved.get(role)
        if pick not in ids:
            pick = next((i["id"] for i in inputs if re.search(pattern, i["label"], re.I)), None)
        out[role] = pick
    if not out["pc"]:
        others = [i["id"] for i in inputs if i["connected"] and i["id"] != out["ps5"]]
        if len(others) == 1:
            out["pc"] = others[0]
    return out


def _name(i: dict, roles: dict) -> str:
    """What the phone calls an input: ours by what it is, the rest by the
    TV's own label."""
    if i["id"] == roles.get("pc"):
        return "Jarvis"
    if i["id"] == roles.get("ps5"):
        return "PS5"
    return i["label"]


def _showing(input_id: str | None, inputs: list[dict], roles: dict) -> str:
    if not input_id:
        return "an app on the TV"
    return next((_name(i, roles) for i in inputs if i["id"] == input_id), input_id)


def _listed(inputs: list[dict], roles: dict) -> list[dict]:
    return [{"id": i["id"], "label": i["label"], "connected": i["connected"],
             "name": _name(i, roles)} for i in inputs]


def _read_tv(line: _Line) -> dict:
    inputs = [{"id": d.get("id"), "label": str(d.get("label") or d.get("id")),
               "connected": bool(d.get("connected")), "app": d.get("appId")}
              for d in line.ask("tv/getExternalInputList").get("devices", []) if d.get("id")]
    front = line.ask("com.webos.applicationManager/getForegroundAppInfo").get("appId") or ""
    try:
        power = str(line.ask("com.webos.service.tvpower/power/getPowerState").get("state") or "")
    except Exception:
        power = ""
    current = next((i["id"] for i in inputs if i["app"] and i["app"] == front), None)
    roles = _roles(inputs)
    on = power.lower() not in DARK
    _ask_tv_for_macs(line)
    # A TV told to turn off can still say "Active" for a moment on its way
    # down, so our own Off is forgotten only after that moment has passed.
    off_at = _read().get("off_at")
    if on and off_at and time.time() - off_at > OFF_SETTLE:
        _write({"off_at": None})
    return {"ok": True, "reachable": True, "paired": True, "on": on, "power": power,
            "input": current, "showing": _showing(current, inputs, roles) if on else "",
            "ps5_input": roles["ps5"], "pc_input": roles["pc"],
            "can_wake": bool(_macs()),
            "inputs": _listed(inputs, roles)}


def _fake_status() -> dict:
    roles = {"ps5": "HDMI_2", "pc": "HDMI_1"}
    if not _FAKE["paired"]:
        return {"ok": False, "reachable": True, "paired": False, "faked": True, "on": None,
                "error": "This machine is not paired with the TV yet.",
                "said": "The living room TV needs one Accept press first."}
    if _FAKE["silent"]:
        return {"ok": False, "reachable": False, "paired": True, "faked": True, "on": None,
                "can_wake": True, "error": "timed out",
                "said": "The living room TV is off or not answering."}
    if not _FAKE["on"]:
        return {"ok": False, "reachable": False, "paired": True, "faked": True, "on": False,
                "can_wake": True, "error": "The TV is off.", "said": "The living room TV is off."}
    return {"ok": True, "reachable": True, "paired": True, "faked": True, "on": True,
            "power": "Active", "input": _FAKE["input"],
            "showing": _showing(_FAKE["input"], _FAKE_INPUTS, roles),
            "ps5_input": roles["ps5"], "pc_input": roles["pc"], "can_wake": True,
            "inputs": _listed(_FAKE_INPUTS, roles)}


def _failed(e: Exception) -> dict:
    if isinstance(e, NotPaired):
        return {"ok": False, "reachable": True, "paired": False, "on": None, "error": str(e),
                "said": "The living room TV needs one Accept press first."}
    saved = _read()
    # Silent after our own Off is off. Silent for no reason we know is not
    # called anything: the TV may be off, unplugged, or off the Wi-Fi.
    ours = bool(saved.get("off_at"))
    return {"ok": False, "reachable": False, "paired": bool(saved.get("key")),
            "on": False if ours else None, "can_wake": bool(_macs(saved)),
            "error": str(e) or type(e).__name__,
            "said": "The living room TV is off." if ours
            else "The living room TV is off or not answering."}


def paired() -> bool:
    """Whether the TV knows this machine. Read off the store, nothing sent."""
    if devmode.faking("lgtv"):
        return bool(_FAKE["paired"])
    return bool(_read().get("key"))


def status() -> dict:
    """What the TV says about itself: on or off, and which input it shows."""
    if devmode.faking("lgtv"):
        return _fake_status()
    if _pairing:
        return {"ok": False, "reachable": True, "paired": False, "pairing": True, "on": None,
                "said": "Press Accept on the living room TV."}
    with _lock:
        try:
            line = _open(timeout=QUICK)
        except Exception as e:
            return _failed(e)
        try:
            return _read_tv(line)
        except Exception as e:
            return _failed(e)
        finally:
            line.close()


def switch(to: str) -> dict:
    """Turn the TV to "ps5", to "pc" (the Jarvis screen), or to an input by its
    id. Answers with what the TV shows afterwards, read back from the TV."""
    want = str(to or "").strip()
    if devmode.faking("lgtv"):
        if not _FAKE["paired"] or not _FAKE["on"]:
            return _fake_status()
        target = {"ps5": "HDMI_2", "pc": "HDMI_1", "jarvis": "HDMI_1"}.get(want.lower(), want)
        if target not in {i["id"] for i in _FAKE_INPUTS}:
            return {"ok": False, "error": f"The TV has no input called {want}."}
        _FAKE.update(on=True, input=target)
        return _fake_status()
    with _lock:
        try:
            line = _open()
        except Exception as e:
            return _failed(e)
        try:
            return _switch(line, want)
        except Exception as e:
            return _failed(e)
        finally:
            line.close()


def _switch(line: _Line, want: str) -> dict:
    before = _read_tv(line)
    role = {"jarvis": "pc"}.get(want.lower(), want.lower())
    target = before.get(role + "_input") if role in ("ps5", "pc") else want
    if role in ("ps5", "pc") and not target:
        name = "the PS5" if role == "ps5" else "the Jarvis PC"
        return {**before, "ok": False,
                "error": f"The TV has not said which input is {name}.",
                "said": f"I do not know which input is {name} yet."}
    if target not in {i["id"] for i in before["inputs"]}:
        return {**before, "ok": False, "error": f"The TV has no input called {want}."}
    if before["input"] == target:
        return before
    line.ask("tv/switchInput", {"inputId": target})
    # The TV answers the switch before the picture moves.
    after = before
    for _ in range(8):
        time.sleep(0.4)
        after = _read_tv(line)
        if after["input"] == target:
            return after
    return {**after, "ok": False, "error": "The TV took the switch but did not move.",
            "said": "The TV did not switch."}


def off() -> dict:
    """Turn the TV off. With the PS5's Power Off Link on, the PS5 follows it
    into rest mode."""
    if devmode.faking("lgtv"):
        if not _FAKE["paired"]:
            return _fake_status()
        _FAKE["on"] = False
        return {"ok": True, "reachable": True, "paired": True, "faked": True, "on": False,
                "can_wake": True}
    with _lock:
        try:
            line = _open()
        except Exception as e:
            return _failed(e)
        try:
            line.ask("system/turnOff")
            # From here the TV is silent, and this is how status() knows the
            # silence is "off" and not "unplugged".
            _write({"off_at": time.time()})
            return {"ok": True, "reachable": True, "paired": True, "on": False,
                    "can_wake": bool(_macs())}
        except Exception as e:
            return _failed(e)
        finally:
            line.close()


# ------------------------------------------------------------- turning it on

def _wake_packet(mac: str) -> bytes:
    """Wake-on-LAN's one packet: six bytes of 0xFF, then the card's number
    sixteen times over."""
    raw = bytes.fromhex(re.sub(r"[^0-9a-fA-F]", "", mac))
    if len(raw) != 6:
        raise ValueError("not a network card number: " + mac)
    return b"\xff" * 6 + raw * 16


def _send_wake(macs: list[str], ip: str | None) -> int:
    """Send the wake packet to the whole Wi-Fi, once for each card number
    on file. A TV that is off has no address any more, so it cannot be sent
    to the TV alone. How many went."""
    packets = [_wake_packet(mac) for mac in macs]
    targets = ["255.255.255.255"]
    if ip and re.fullmatch(r"\d+\.\d+\.\d+\.\d+", ip):
        targets += [ip.rsplit(".", 1)[0] + ".255", ip]
    sent = 0
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(3):
            for host in targets:
                for port in (9, 7):
                    for packet in packets:
                        try:
                            sock.sendto(packet, (host, port))
                            sent += 1
                        except OSError:
                            pass      # one dead address does not stop the rest
            time.sleep(0.15)
    finally:
        sock.close()
    return sent


def on(to: str | None = "pc", wait: float = WAKE_WAIT) -> dict:
    """Wake the TV, and turn it to the Jarvis screen once it answers.

    Answers after the TV has answered, or after `wait` seconds without it.
    A press of the power key is what asks for the input: pass `to=None` to
    wake it and leave the input where it was."""
    if devmode.faking("lgtv"):
        if not _FAKE["paired"]:
            return _fake_status()
        _wake.update(at=time.time(), ok=None)
        if _FAKE["delay"]:
            time.sleep(_FAKE["delay"])
        if not _FAKE["wakes"]:
            _wake.update(ok=False)
            return {**_fake_status(), "ok": False, "error": "The TV did not wake.",
                    "said": "The living room TV did not turn on."}
        _FAKE["on"] = True
        if to in ("pc", "jarvis"):
            _FAKE["input"] = "HDMI_1"
        _wake.update(ok=True)
        return _fake_status()
    saved = _read()
    if not saved.get("key"):
        return _failed(NotPaired("This machine is not paired with the TV yet."))
    if not _waking.acquire(blocking=False):
        return {"ok": True, "reachable": False, "paired": True, "on": None, "landing": True,
                "said": "The living room TV is already waking."}
    try:
        return _on(saved, to, wait)
    finally:
        _waking.release()


def _on(saved: dict, to: str | None, wait: float) -> dict:
    _wake.update(at=time.time(), ok=None)
    deadline = time.time() + wait
    last: dict = {}
    knocked = 0.0
    macs = _macs(saved)
    while True:
        # A TV asleep on the Wi-Fi listens in short turns and can miss one
        # packet, so it is sent again every few seconds until the TV answers.
        if macs and time.time() - knocked >= WAKE_EVERY:
            knocked = time.time()
            _send_wake(macs, saved.get("ip"))
        with _lock:
            line = None
            try:
                line = _open(timeout=QUICK)
                last = _read_tv(line)
                if not last["on"]:
                    # Awake enough to answer, with the picture off.
                    try:
                        line.ask("com.webos.service.tvpower/power/turnOnScreen")
                    except Exception:
                        pass
                    last = _read_tv(line)
                if last["on"]:
                    if to and last.get(("pc" if to == "jarvis" else to) + "_input"):
                        last = _switch(line, to)
                    _write({"off_at": None})
                    _wake.update(ok=True)
                    return last
            except Exception as e:
                last = _failed(e)
            finally:
                if line:
                    line.close()
        if time.time() >= deadline:
            break
        time.sleep(1.5)
    _wake.update(ok=False)
    why = ("The TV did not wake. It needs \"Turn on via Wi-Fi\" switched on in its settings."
           if macs else
           "The TV has to be on once, so Jarvis can learn how to wake it.")
    return {**last, "ok": False, "on": last.get("on"), "error": why,
            "said": "The living room TV did not turn on."}


def show_jarvis(wait: float = WAKE_WAIT) -> dict:
    """Bring the TV to the Jarvis screen, for a press that put something on
    it: wake it when it is off, turn it when it shows another input.

    A TV already on the Jarvis screen is left alone. So is one that has not
    said which input the Jarvis PC is on: it is not guessed."""
    now = status()
    if not now.get("paired"):
        return now
    if now.get("on"):
        if not now.get("pc_input") or now.get("input") == now["pc_input"]:
            return now
        return switch("pc")
    return on(wait=wait)


def wake_state() -> str:
    """The last `on()`, for five minutes after it: "waking" while it waits
    for the TV, then "woke" or "failed". Empty when there was none."""
    if time.time() - _wake["at"] > 300:
        return ""
    return {None: "waking", True: "woke", False: "failed"}[_wake["ok"]]


def set_inputs(ps5: str | None = None, pc: str | None = None) -> dict:
    """Say by hand which input is which, when the TV's own names do not."""
    patch = {k: v for k, v in (("ps5", ps5), ("pc", pc)) if v}
    if patch and not devmode.faking("lgtv"):
        _write(patch)
    return status()


def pair() -> dict:
    """Put Accept on the TV and wait a minute for someone to press it.

    This is the one call here that draws on the screen, so only a person
    starts it: the Connect button on the phone remote, or
    `python -m homectl.lgtv pair`. Never a page load or a poll."""
    global _pairing
    if devmode.faking("lgtv"):
        _FAKE["paired"] = True
        return _fake_status()
    _pairing = True
    try:
        with _lock:
            try:
                line = _open(prompt=True)
            except Exception as e:
                return _failed(e)
            try:
                return _read_tv(line)
            except Exception as e:
                return _failed(e)
            finally:
                line.close()
    finally:
        _pairing = False


if __name__ == "__main__":
    import sys
    what = sys.argv[1] if len(sys.argv) > 1 else "status"
    if what == "pair":
        print("Look at the living room TV and press Accept. Waiting up to a minute.")
        out = pair()
    elif what == "switch" and len(sys.argv) > 2:
        out = switch(sys.argv[2])
    elif what == "inputs" and len(sys.argv) > 3:
        out = set_inputs(ps5=sys.argv[2], pc=sys.argv[3])
    elif what == "on":
        out = on()
    elif what == "off":
        out = off()
    else:
        out = status()
    print(json.dumps(out, indent=1))
