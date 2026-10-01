"""The bedroom half of the TV OS: the phone remote and the home screen.

The living room (livingroom/server.mjs) and the bedroom share one front end
(tvos/home.html, tvos/remote.html, tvos/os.js) and one small protocol: a
catalog, a status, and a list of actions. This module is the bedroom's
reading of that protocol. It checks every action before anything moves, then
hands each one to `Hands`, which server.py fills with the stage functions it
already has. Nothing here talks to the screen, the TV or the network itself,
so the whole module is testable without a room.

What an action means in the bedroom:

- launch: the service fills the whole screen in the stage's browser panel.
  A person pressed it, so the TV may turn to the Mini (asked=True).
- home: close any app. The launcher (tvos/home.html) is the TV's own page
  since 2026-09-30, so closing the app is going home.
- ambient: home, then the launcher's screensaver.
- key, move, click, scroll, text: real keys and clicks in the app's panel,
  or, with no app open, the launcher's own acts (tvos_key, tvos_point,
  tvos_click), which tvos/bridge.js hands to the page.
- volume_up, volume_down, mute: the television's own volume.
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from homectl import config

APPS_FILE = config.APP_DIR / "tvos" / "apps.json"
RECENT_FILE = config.APP_DIR / "var" / "tvos_recent.json"

# Names the remote sends, mapped to the panel's own key names
# (BurseStage/Sources/BurseStage/BrowserPanel+Acts.swift).
PANEL_KEYS = {
    "up": "arrowup", "down": "arrowdown", "left": "arrowleft",
    "right": "arrowright", "enter": "enter", "escape": "escape",
    "tab": "tab", "backspace": "backspace", "space": "space",
}
# Keys that are not keystrokes in the page.
SPECIAL_KEYS = ("back", "play_pause", "fullscreen", "volume_up",
                "volume_down", "mute")
FEATURES = ("volume", "ambient", "fullscreen", "standby", "lightsync")
LIMIT = 2000          # the biggest single move or scroll, in phone pixels


def _load() -> dict:
    return json.loads(APPS_FILE.read_text())


_CATALOG = _load()
APPS: list[dict] = _CATALOG["apps"]
GROUPS: list[dict] = _CATALOG["groups"]
BY_ID = {app["id"]: app for app in APPS}


def catalog() -> dict:
    return {"services": APPS, "groups": GROUPS}


def app_for(url: str) -> str | None:
    """Which app a page belongs to, by its host, or None."""
    from urllib.parse import urlparse
    host = (urlparse(url or "").hostname or "").removeprefix("www.")
    if not host:
        return None
    for app in APPS:
        h = (urlparse(app["url"]).hostname or "").removeprefix("www.")
        if host == h or host.endswith("." + h):
            return app["id"]
    return None


# ------------------------------------------------------------------ checking

def validate(action) -> dict:
    """One action, checked, or ValueError. The same rules as the living
    room's validateAction, so one phone page works against both rooms."""
    if not isinstance(action, dict):
        raise ValueError("Invalid action.")
    kind = action.get("type")
    if kind in ("move", "scroll"):
        out = {"type": kind}
        for k in ("dx", "dy"):
            v = action.get(k)
            if (not isinstance(v, (int, float)) or isinstance(v, bool)
                    or v != v or abs(v) > LIMIT):
                raise ValueError("Invalid movement.")
            out[k] = float(v)
        return out
    if kind == "click":
        if action.get("button", "left") != "left":
            raise ValueError("Right click is not available on this TV.")
        return {"type": "click", "button": "left"}
    if kind == "text":
        text = action.get("text")
        if not isinstance(text, str) or not text or len(text) > LIMIT:
            raise ValueError("Send up to 2000 characters of text.")
        return {"type": "text", "text": text}
    if kind == "key":
        key = action.get("key")
        if key not in PANEL_KEYS and key not in SPECIAL_KEYS:
            raise ValueError("Unsupported key.")
        return {"type": "key", "key": key}
    if kind in ("home", "ambient", "lightsync"):
        return {"type": kind}
    if kind == "launch":
        app = BY_ID.get(action.get("service"))
        if not app:
            raise ValueError("Unknown streaming service.")
        query = action.get("query")
        if query is not None:
            if (app["id"] != "youtube" or not isinstance(query, str)
                    or not query.strip() or len(query) > 500):
                raise ValueError("Only YouTube search is supported.")
            return {"type": "launch", "service": app["id"], "query": query.strip()}
        return {"type": "launch", "service": app["id"]}
    raise ValueError("Unsupported control.")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("+", " plus ")).strip()


_ASK = re.compile(r"^(?:hey jarvis[, ]+|jarvis[, ]+)?")
_SEARCH = re.compile(r"^(?:hey jarvis[, ]+|jarvis[, ]+)?(?:find|search(?: for)?|play)\s+"
                     r"(.+?)\s+on\s+youtube[.!?]?$", re.I)


def command(text) -> dict:
    """Typed words into one action, deterministically. Mirrors the living
    room's catalog.mjs `command`, so the same sentence does the same thing in
    both rooms."""
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise ValueError("Enter a short request.")
    s = _norm(text)
    if re.fullmatch(r"(?:jarvis )?(?:(?:go |take me )?(?:back )?home|close it|put it away)", s):
        return {"type": "home"}
    if re.fullmatch(r"(?:jarvis )?(?:screensaver|ambient)", s):
        return {"type": "ambient"}
    if s in ("pause", "play", "play pause", "resume"):
        return {"type": "key", "key": "play_pause"}
    candidates = sorted(
        ((app, _norm(alias)) for app in APPS
         for alias in [app["name"], *app.get("aliases", [])]),
        key=lambda pair: -len(pair[1]))
    match = next((app for app, alias in candidates
                  if f" {alias} " in f" {s} "), None)
    if not match:
        raise ValueError("Try “Open Hulu”, “Go home”, or “Find jazz on YouTube”.")
    if match["id"] == "youtube":
        found = _SEARCH.match(text.strip())
        if found:
            return {"type": "launch", "service": "youtube", "query": found.group(1)}
    # A service merely mentioned is not a request to open it.
    if not re.match(r"^(?:hey jarvis |jarvis )?(?:open|launch|start|watch|put on)\b", s):
        raise ValueError(f"I can open services and search YouTube. Try “Open {match['name']}”.")
    return {"type": "launch", "service": match["id"]}


# ------------------------------------------------------------------- recent

class Recent:
    """The last six apps opened, newest first, for the Continue row."""

    def __init__(self, path: Path = RECENT_FILE):
        self.path = path
        self.lock = threading.Lock()
        try:
            ids = json.loads(path.read_text())
            self.ids = [i for i in ids if i in BY_ID][:6]
        except Exception:
            self.ids = []

    def add(self, app_id: str) -> None:
        with self.lock:
            self.ids = [app_id, *[i for i in self.ids if i != app_id]][:6]
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.write_text(json.dumps(self.ids))
            except OSError:
                pass


# -------------------------------------------------------------------- doing

@dataclass
class Hands:
    """The stage functions an action needs. server.py builds the real one;
    tests build one out of lists. Each returns the stage's own answer dict."""
    show_page: Callable[[str], dict]        # fill the screen with an app's URL
    home: Callable[[], dict]                # close any app: the launcher shows
    launcher: Callable[[dict], dict]        # an act for the launcher page itself
    panel: Callable[[], dict]               # {"open": bool, "src": str, "title": str}
    keys: Callable[[str], dict]             # panel key names, space separated
    type_text: Callable[[str], dict]
    click_at: Callable[[float, float], dict]
    pointer: Callable[[float, float], None]  # draw the pointer, fire and forget
    scroll: Callable[[str, float], None]     # "up"/"down", amount 0.1-1
    media: Callable[[str], dict]             # "toggle"
    nav: Callable[[str], dict]               # "back"
    fill: Callable[[], dict]                 # make the open panel full screen
    volume: Callable[[str], dict]            # "up", "down", "mute"
    # Light sync (tvos/lightsync.html) on the TV. Optional, so a room or a
    # test without strips leaves it out and the button never shows.
    lightsync: Callable[[], dict] | None = None


class Remote:
    """The bedroom's remote: one pointer and one recent list per server.

    Since 2026-09-30 the launcher is the TV's own page and an app is a panel
    over it. So every press goes one of two places: to the app when one is
    open, or to the launcher when none is."""

    # Phone pixels to a fraction of the screen. A 300-pixel swipe at the
    # default speed crosses about a third of the TV.
    MOVE_SCALE = 1 / 1400

    def __init__(self, hands: Hands, recent: Recent | None = None):
        self.hands = hands
        self.recent = recent or Recent()
        self.x, self.y = 0.5, 0.5
        self.lock = threading.Lock()

    def status(self) -> dict:
        p = self.hands.panel()
        src = p.get("src") or ""
        app = app_for(src) if p.get("open") else None
        if not p.get("open"):
            title = "Home"
        else:
            title = p.get("title") or (BY_ID[app]["name"] if app else "A web page")
        return {"ok": True, "connected": True, "room": "Bedroom", "device": "Mini",
                "features": list(FEATURES), "app": app, "title": title,
                "url": (p.get("url") or src or None) if p.get("open") else None,
                "recent": list(self.recent.ids)}

    def run_all(self, actions: list) -> dict:
        if not isinstance(actions, list) or not 1 <= len(actions) <= 32:
            raise ValueError("Send 1-32 controls.")
        checked = [validate(a) for a in actions]   # all checked before any moves
        last: dict = {"ok": True, "message": "Sent."}
        with self.lock:
            for action in checked:
                last = self.run(action)
        return last

    def run(self, action: dict) -> dict:
        kind = action["type"]
        h = self.hands
        if kind == "launch":
            app = BY_ID[action["service"]]
            url = app["url"]
            if action.get("query"):
                from urllib.parse import quote
                url = "https://www.youtube.com/results?search_query=" + quote(action["query"])
            got = h.show_page(url)
            self.recent.add(app["id"])
            self.x, self.y = 0.5, 0.5
            return self._said(got, f"Opened {app['name']}")
        if kind == "home":
            self.x, self.y = 0.5, 0.5
            return self._said(h.home(), "Home")
        if kind == "lightsync":
            if h.lightsync is None:
                return {"ok": False, "message": "This room has no light sync."}
            self.x, self.y = 0.5, 0.5
            return self._said(h.lightsync(), "Light sync")
        if kind == "ambient":
            got = h.home()
            if got.get("ok") is False:
                return self._said(got, "Screensaver")
            return self._said(h.launcher({"do": "tvos_standby"}), "Screensaver")

        if kind == "key" and action["key"] in ("volume_up", "volume_down", "mute"):
            return self._said(h.volume(action["key"].removeprefix("volume_")),
                              "Volume " + action["key"].replace("volume_", ""))

        if kind == "move":
            self.x = max(0.0, min(1.0, self.x + action["dx"] * self.MOVE_SCALE))
            self.y = max(0.0, min(1.0, self.y + action["dy"] * self.MOVE_SCALE * 16 / 9))

        if not h.panel().get("open"):
            return self._on_launcher(action)

        if kind == "key":
            key = action["key"]
            if key == "play_pause":
                got = h.media("toggle")
                # "playing at 12:04 of 41:30", read back off the video.
                return self._said(got, (got or {}).get("say") or "Play / pause")
            if key == "back":
                got = h.nav("back") or {}
                if got.get("ok") and got.get("moved") is False:
                    # Nothing to go back to: Back closes a dialog or a menu
                    # instead, the way a TV remote's Back does.
                    return self._said(h.keys("escape"), "Back")
                return self._said(got, "Back")
            if key == "fullscreen":
                return self._said(h.fill(), "Full screen")
            return self._said(h.keys(PANEL_KEYS[key]), "Sent")
        if kind == "text":
            return self._said(h.type_text(action["text"]), "Typed")
        if kind == "move":
            h.pointer(self.x, self.y)
            return {"ok": True}
        if kind == "scroll":
            dy = action["dy"]
            if abs(dy) >= 1:
                h.scroll("down" if dy > 0 else "up", max(0.1, min(1.0, abs(dy) / 600)))
            return {"ok": True}
        if kind == "click":
            h.pointer(self.x, self.y)
            return self._said(h.click_at(self.x, self.y), "Clicked")
        raise ValueError("Unsupported control.")

    def _on_launcher(self, action: dict) -> dict:
        """A press with no app open. The launcher page does it itself."""
        kind, h = action["type"], self.hands
        if kind == "key":
            key = action["key"]
            if key in ("play_pause", "fullscreen"):
                return {"ok": True, "message": "Open an app first."}
            return self._said(h.launcher({"do": "tvos_key", "key": key}), "Sent")
        if kind == "move":
            h.launcher({"do": "tvos_point", "x": round(self.x, 4), "y": round(self.y, 4)})
            return {"ok": True}
        if kind == "click":
            return self._said(h.launcher({"do": "tvos_click", "x": round(self.x, 4),
                                          "y": round(self.y, 4)}), "Clicked")
        if kind == "scroll":
            return {"ok": True}
        if kind == "text":
            return {"ok": False, "error": "Open an app with a search box first."}
        raise ValueError("Unsupported control.")

    @staticmethod
    def _said(got: dict | None, message: str) -> dict:
        got = got or {}
        if got.get("ok") is False:
            # The stage's own reason, never a guess. needs_confirm and the
            # like arrive as words a person can act on.
            return {"ok": False, "error": got.get("why") or got.get("say") or "The screen refused that."}
        out = {"ok": True, "message": message}
        if got.get("tv_held"):
            # The stage's own reason (a locked TV, or a programme he is
            # watching), never a guess at what the TV is showing.
            why = str(got.get("tv") or "").strip()
            out["message"] = message + ". The TV stayed where it was" + (f": {why}" if why else ".")
            out["tv_held"] = True
        return out


# Drawn in the panel by the `hints` act, which runs whatever script it carries.
# A dot, not the system cursor: the stage hides the cursor on the TV.
POINTER_JS = """(function(fx, fy){
  var d = document.getElementById('__jarvis_pointer');
  if (!d) { d = document.createElement('div'); d.id = '__jarvis_pointer'; }
  var host = document.fullscreenElement || document.body || document.documentElement;
  if (d.parentNode !== host) host.appendChild(d);
  d.style.cssText = 'position:fixed;pointer-events:none;width:22px;height:22px;'
    + 'border:3px solid #fffce1;border-radius:50%;background:rgba(240,122,82,.85);'
    + 'box-shadow:0 0 0 2px rgba(0,0,0,.55);z-index:2147483647;transform:translate(-50%,-50%);'
    + 'left:' + (fx * innerWidth) + 'px;top:' + (fy * innerHeight) + 'px';
  clearTimeout(window.__jarvis_pointer_t);
  window.__jarvis_pointer_t = setTimeout(function(){ d.remove(); }, 2500);
  return {drawn: 1};
})"""


def pointer_js(x: float, y: float) -> str:
    return f"{POINTER_JS}({x:.4f}, {y:.4f})"
