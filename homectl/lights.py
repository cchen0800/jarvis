"""One light API over two transports: LAN when available, cloud otherwise."""
from __future__ import annotations

import re
import threading
import time

from . import cloud, config, devmode, lan

NAMED_COLOURS = {
    "red": (255, 0, 0), "green": (0, 255, 0), "blue": (0, 0, 255),
    "white": (255, 255, 255), "warm": (255, 170, 90), "coolwhite": (200, 220, 255),
    "orange": (255, 120, 0), "amber": (255, 150, 20), "yellow": (255, 210, 0),
    "purple": (150, 40, 240), "violet": (120, 60, 230), "pink": (255, 90, 160),
    "cyan": (0, 220, 255), "magenta": (255, 0, 180), "teal": (0, 150, 140),
    "lime": (140, 255, 40), "crimson": (200, 20, 40),
}


def parse_colour(value: str) -> tuple[int, int, int]:
    v = str(value).strip().lower()
    if v in NAMED_COLOURS:
        return NAMED_COLOURS[v]
    m = re.fullmatch(r"#?([0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    m = re.fullmatch(r"(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})", v)
    if m:
        return tuple(min(255, int(m.group(i))) for i in (1, 2, 3))  # type: ignore
    raise ValueError(
        f"Cannot read colour {value!r}. Use a name ({', '.join(sorted(NAMED_COLOURS))}), "
        "#RRGGBB, or R,G,B."
    )


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ------------------------------------------------------------------- claims
# When a deliberate room command last set each light: a thing Chris said, a
# tool call, a scene. Animation frames go through apply() and never stamp it.
#
# This is what tells a borrowed look from a chosen one. voicelight, attention
# and express all snapshot the lights, paint over them, and put the old look
# back. Without this registry that hand-back also undoes any colour Chris
# asked for mid-conversation, which is why "make the lights yellow" used to
# flick yellow and then snap back to whatever they were before he spoke.
_CLAIMED: dict[str, tuple[float, dict]] = {}
_CLAIMED_LOCK = threading.Lock()


def claim(names, look: dict | None = None) -> None:
    """Mark these lights as deliberately set, now, and remember the look asked
    for. Animation must not call this."""
    now = time.time()
    look = {k: v for k, v in (look or {}).items() if v is not None}
    with _CLAIMED_LOCK:
        for n in names:
            _CLAIMED[_norm(str(n))] = (now, dict(look))


def claimed_at(name: str) -> float:
    """When a room command last set this light. 0.0 if one never has."""
    with _CLAIMED_LOCK:
        return _CLAIMED.get(_norm(str(name)), (0.0, {}))[0]


def claimed_look(name: str) -> dict:
    """What that command asked for, so a borrower letting go can re-assert it.
    An animation frame can land on top of the command in the moment between
    the two, and the light must end where Chris put it, not mid-sweep."""
    with _CLAIMED_LOCK:
        return dict(_CLAIMED.get(_norm(str(name)), (0.0, {}))[1])


def inventory(refresh: bool = False) -> list[dict]:
    """Every light Jarvis controls, with the transport that will be used.

    Lights outside the bedroom are dropped here, and here only. Everything
    downstream reads this list, so one filter keeps them out of scenes, out of
    "all lights", out of room state, and out of anything he can say.
    """
    if devmode.faking("lights"):
        return devmode.inventory()
    on_lan = lan.discover(refresh=refresh)
    out = []
    for d in cloud.devices(refresh=refresh):
        if config.light_hidden(d["deviceName"]):
            continue
        lan_info = on_lan.get(d["device"])
        out.append({
            "name": d["deviceName"],
            "id": d["device"],
            "model": d["model"],
            "transport": "lan" if lan_info else "cloud",
            "ip": lan_info["ip"] if lan_info else None,
            "supports": d.get("supportCmds", []),
        })
    return out


def resolve(name: str, refresh: bool = False) -> dict:
    if config.light_hidden(name):
        # Say why, rather than "no light matches" followed by a list. Jarvis
        # reads this back, and the reason is the useful half.
        raise ValueError(f"{name} is not in the bedroom, so it is not one of "
                         "the lights Jarvis controls.")
    items = inventory(refresh=refresh)
    want = _norm(name)
    exact = [d for d in items if _norm(d["name"]) == want]
    if len(exact) == 1:
        return exact[0]
    hits = [d for d in items if want in _norm(d["name"])]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ValueError(f"No light matches {name!r}. Known: "
                         + ", ".join(d["name"] for d in items))
    raise ValueError(f"{name!r} is ambiguous: " + ", ".join(d["name"] for d in hits))


def targets(name: str | None) -> list[dict]:
    """A single light by name, or every light when name is None/'all'."""
    if name is None or str(name).strip().lower() in ("all", "*", "everything"):
        return inventory()
    return [resolve(name)]


def apply(light: dict, on: bool | None = None, brightness: int | None = None,
          color: str | None = None, color_temp: int | None = None) -> dict:
    """Push a change to one light. LAN is fire-and-forget; cloud reports errors."""
    # Govee accepts brightness 1..100. Expose the room-scale contract users
    # expect: zero is fully dark, so translate it to power-off instead of
    # clamping it up to a visible one percent.
    if brightness is not None and int(brightness) <= 0:
        on, brightness = False, None
    if devmode.faking("lights"):
        return devmode.apply_light(light["name"], on=on, brightness=brightness,
                                   color=color, color_temp=color_temp)
    use_lan = light["transport"] == "lan"
    applied, errors = [], []

    if not use_lan:
        # Govee accepts commands for offline lights and returns Success, so check
        # first rather than reporting a change that never happened.
        probe = cloud.state(light["id"], light["model"])
        offline = any(p.get("online") is False
                      for p in probe.get("data", {}).get("properties", []))
        if offline:
            return {"light": light["name"], "via": "cloud", "applied": [],
                    "errors": ["light is offline (Govee reports it disconnected); "
                               "commands would be silently dropped"],
                    "ok": False, "offline": True}

    def cloud_cmd(cmd, value, label):
        res = cloud.control(light["id"], light["model"], cmd, value)
        if res.get("code") == 200 or res.get("message") == "Success":
            applied.append(label)
        else:
            errors.append(f"{label}: {res.get('message', 'failed')}")

    turning_on = on is True or (on is None and (brightness is not None or color or color_temp))
    try:
        if turning_on:
            if use_lan:
                lan.turn(light["ip"], True); applied.append("on")
            else:
                cloud_cmd("turn", "on", "on")
        if brightness is not None:
            b = max(1, min(100, int(brightness)))
            if use_lan:
                lan.brightness(light["ip"], b); applied.append(f"brightness={b}")
            else:
                cloud_cmd("brightness", b, f"brightness={b}")
        if color:
            r, g, bl = parse_colour(color)
            if use_lan:
                lan.color(light["ip"], r, g, bl); applied.append(f"color={color}")
            else:
                cloud_cmd("color", {"r": r, "g": g, "b": bl}, f"color={color}")
        if color_temp is not None:
            if use_lan:
                lan.color_temp(light["ip"], int(color_temp)); applied.append(f"{color_temp}K")
            else:
                cloud_cmd("colorTem", int(color_temp), f"{color_temp}K")
        if on is False:
            if use_lan:
                lan.turn(light["ip"], False); applied.append("off")
            else:
                cloud_cmd("turn", "off", "off")
    except Exception as e:
        errors.append(str(e))

    return {"light": light["name"], "via": light["transport"],
            "applied": applied, "errors": errors, "ok": not errors}


def set_light(name: str | None, claim_look: bool = True, **kw) -> dict:
    """Set one light or every light. claim_look=False marks this as a hand-back
    rather than a command: express._restore passes it so putting a borrowed
    look back does not read as Chris choosing that look."""
    picked = targets(name)
    if len(picked) == 1:
        results = [apply(picked[0], **kw)]
    else:
        # "all" used to walk the room one light at a time, so the slowest
        # light (the cloud one, which pays a probe and a control call) set the
        # pace for every other. They are independent devices; treat them so.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(picked)) as pool:
            results = list(pool.map(lambda t: apply(t, **kw), picked))
    if claim_look:
        claim((t["name"] for t in picked), look=kw)
        # Chris moving a light by hand pauses the ambient mood schedule.
        config.update_state(last_manual_at=time.time())
    return {"ok": all(r["ok"] for r in results), "results": results}


def get_state(name: str) -> dict:
    light = resolve(name)
    if devmode.faking("lights"):
        return devmode.light_state(light["name"])

    # A LAN device must be read over LAN. Govee's cloud never sees LAN commands,
    # so its /devices/state keeps reporting the last cloud-set value forever.
    if light["transport"] == "lan":
        st = lan.status(light["ip"])
        if st is not None:
            out = {"name": light["name"], "transport": "lan", "reachable": True,
                   "online": True, "on": bool(st.get("onOff")),
                   "brightness": st.get("brightness")}
            colour = st.get("color") or {}
            if st.get("colorTemInKelvin"):
                out["colorTemInKelvin"] = st["colorTemInKelvin"]
            if colour:
                out["color"] = colour
            return out
        # Fall through to cloud if the device did not answer.

    res = cloud.state(light["id"], light["model"])
    if res.get("code") != 200:
        return {"name": light["name"], "reachable": False, "online": False,
                "error": res.get("message", "unreachable")}
    # "reachable" means the light will actually act on a command. Over cloud that
    # needs Govee's online flag to be true as well: the API happily returns 200
    # Success for an offline light and the command simply vanishes.
    out = {"name": light["name"], "transport": light["transport"],
           "reachable": True, "online": True}
    for prop in res.get("data", {}).get("properties", []):
        for k, v in prop.items():
            if k == "powerState":
                out["on"] = v == "on"
            elif k == "online":
                out["online"] = v in (True, "true")
                out["reachable"] = out["online"]
            elif k in ("brightness", "color", "colorTemInKelvin"):
                out[k] = v
    return out
