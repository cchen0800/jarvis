"""One colour per segment on the Govee strips, streamed fast enough to animate.

Chris, 2026-10-01: "make some cool pulsing with different colors on the TV
screen that extend out into the lights." Every other light feature here paints
a whole strip one colour (glow.py, lightshow.py). This one paints each segment
on its own, so a ring of colour can leave the screen at the top left and be
seen on the wall behind the top left of the TV a moment later.

The wire is Govee's "razer" LAN command, the one their desktop DreamView app
and Razer Chroma use. It is not in Govee's published LAN docs. The bytes come
from LedFx (ledfx/devices/govee.py) and OpenRGB, who worked them out:

- Every packet is 0xBB 0x00 <size> <command> <data...> <xor of all bytes>,
  base64'd into {"msg": {"cmd": "razer", "data": {"pt": ...}}}, sent over UDP
  to port 4003 like every other LAN command.
- Command 0xB1 with data 0x01 starts streaming mode, 0x00 ends it.
- Command 0xB0 is one frame: a stretch flag, a colour count, then r, g, b for
  each segment. The size byte is 0xFA, which is what LedFx sends and what
  their testing found works; the strip reads the count byte, not the size.
- With no frame for about a minute, the strip leaves streaming mode on its
  own and goes back to what it showed before. A crash cannot leave it stuck.

The bedroom strip (H6167) is on LedFx's list of strips known to work. The
living room one is the same model, but it is cloud only until LAN Control is
switched on for it in the Govee app. The cloud can set segments one call at a
time (cloud.segment_colours), which is enough for a still calibration
picture and nowhere near enough for animation.

Where each segment sits around the TV lives in data/strips.json, and comes
from a photo of the calibration pattern (tools/strip_calibrate.py).
"""
from __future__ import annotations

import base64
import colorsys
import json
import re
import threading
import time
from pathlib import Path

from . import config, devmode, express, fade, lan, lights, lightshow

LAYOUT_FILE = config.APP_DIR / "data" / "strips.json"

START = 0xB1
FRAME = 0xB0
# What LedFx sends in the size slot of a frame. A true size was tried by
# them and broke some strips; 0xFA works on every strip they list.
FRAME_SIZE = 0xFA
MAX_SEGMENTS = 80           # one UDP packet; no strip here has close to this


def _xor(data: bytes) -> int:
    out = 0
    for b in data:
        out ^= b
    return out


def _packet(command: int, data: bytes, size: int | None = None) -> bytes:
    head = bytes([0xBB, 0x00, len(data) if size is None else size, command])
    body = head + data
    return body + bytes([_xor(body)])


def start_packet(on: bool = True) -> bytes:
    """BB 00 01 B1 01 0A to start streaming, BB 00 01 B1 00 0B to stop."""
    return _packet(START, bytes([1 if on else 0]))


def frame_packet(colours: list[tuple[int, int, int]],
                 stretch: bool = False) -> bytes:
    """One frame: segment i wears colours[i]."""
    if not colours:
        raise ValueError("a frame needs at least one colour")
    if len(colours) > MAX_SEGMENTS:
        raise ValueError(f"at most {MAX_SEGMENTS} segments in one frame")
    data = bytearray([1 if stretch else 0, len(colours)])
    for r, g, b in colours:
        data += bytes([_byte(r), _byte(g), _byte(b)])
    return _packet(FRAME, bytes(data), size=FRAME_SIZE)


def _byte(v) -> int:
    return max(0, min(255, int(round(float(v)))))


def _pt(blob: bytes) -> dict:
    return {"cmd": "razer", "data": {"pt": base64.b64encode(blob).decode()}}


# The turn (lan.claim) each strip's latest stream began on. A glide out of
# an older stream that finds a newer one leaves the strip to it.
_began: dict[str, int] = {}
GLIDE_FPS = 25


def begin(ip: str) -> None:
    """Put the strip in streaming mode. Sent twice: UDP drops packets. A
    stream is a new owner: a glide on the strip stops (lan.claim)."""
    _began[ip] = lan.claim(ip)
    lan._send(ip, _pt(start_packet(True)), repeat=2)


def end(ip: str) -> None:
    """Leave streaming mode. The strip goes back to what it showed before."""
    lan._send(ip, _pt(start_packet(False)), repeat=2)


def frame(ip: str, colours: list[tuple[int, int, int]], repeat: int = 1) -> None:
    lan._send(ip, _pt(frame_packet(colours)), repeat=repeat)


def look_rgb(look: dict | None) -> tuple[int, int, int] | None:
    """The one colour a saved look shows, or None for a light that was off."""
    if not look or not look.get("on"):
        return None
    if look.get("colorTemInKelvin"):
        return fade.kelvin_rgb(look["colorTemInKelvin"])     # a white, whatever colour it reports beside it
    colour = look.get("color") if isinstance(look.get("color"), dict) else {}
    rgb = tuple(int(colour.get(k, 0) or 0) for k in ("r", "g", "b"))
    return rgb if any(rgb) else fade.kelvin_rgb(4000)


def glide_out(ip: str, cols: list, look: dict | None, seconds: float = fade.STREAM_OUT_S) -> bool:
    """End a stream softly: its last picture glides to the look the strip
    goes back to, and then the stream ends. The end used to show the old
    picture at once. A strip that was off glides to black and is switched off
    before the end, so its old picture never flashes up.

    False when a newer stream began on the strip meanwhile: it is that
    stream's now, and no end is sent."""
    mine = lan.claim(ip)
    to = look_rgb(look)
    target = to or (0, 0, 0)
    n = max(1, round(seconds * GLIDE_FPS))
    began = time.time()
    for i in range(1, n + 1):
        time.sleep(max(0.0, began + i * seconds / n - time.time()))
        if not lan.holds(ip, mine):
            break
        f = fade.ease(i / n)
        frame(ip, [fade.mix(c, target, f) for c in cols])
    if _began.get(ip, 0) > mine:
        return False
    if to is None:
        lan.turn(ip, False)
    end(ip)
    return True


# ------------------------------------------------------------ calibration

# Segment 0 is white so the photo shows where the strip starts. The rest walk
# the rainbow from red to magenta, stopping short of red again, so the order
# of the colours shows which way the strip runs and the colour steps show how
# many segments each side of the TV has.
CALIBRATION_STOP_HUE = 300 / 360

_HUE_NAMES = ((15, "red"), (40, "orange"), (65, "yellow"), (95, "lime"),
              (140, "green"), (165, "teal"), (195, "cyan"), (225, "sky blue"),
              (255, "blue"), (280, "violet"), (320, "magenta"), (345, "pink"),
              (360, "red"))


def hue_name(degrees: float) -> str:
    d = degrees % 360
    for top, name in _HUE_NAMES:
        if d < top:
            return name
    return "red"


def calibration_colours(n: int) -> list[tuple[str, tuple[int, int, int]]]:
    """(name, rgb) for each of n segments: white, then red through magenta."""
    out: list[tuple[str, tuple[int, int, int]]] = [("white", (255, 255, 255))]
    rest = max(1, n - 1)
    for i in range(n - 1):
        h = CALIBRATION_STOP_HUE * i / max(1, rest - 1)
        r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
        out.append((hue_name(h * 360),
                    (round(r * 255), round(g * 255), round(b * 255))))
    return out


# ----------------------------------------------------------------- layout

def layouts() -> dict:
    """data/strips.json: which strips exist and where each segment sits."""
    try:
        return json.loads(Path(LAYOUT_FILE).read_text()).get("strips", {})
    except (OSError, ValueError):
        return {}


def segment_points(layout: dict) -> list[tuple[float, float]]:
    """Where each segment sits, in screen units.

    The screen runs 0..1 across and 0..1 down. A strip behind the TV sits just
    outside that box, and a light bar beside it further out. A layout is a list
    of runs, each a straight line from one point to another holding some
    segments, in the order the strip numbers them. A segment's point is the
    middle of its share of the run.
    """
    pts: list[tuple[float, float]] = []
    for run in layout.get("runs", []):
        (x0, y0), (x1, y1) = run["from"], run["to"]
        n = int(run["n"])
        for k in range(n):
            f = (k + 0.5) / n
            pts.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f))
    return pts


# ------------------------------------------------------------------- sync
# The light sync page (tvos/lightsync.html) draws the animation and works out
# each segment's colour itself, from the same picture, so the screen and the
# strips can never disagree. It posts those colours here many times a second
# and this passes each frame straight to the strip. The page is the clock:
# when it stops posting (closed, crashed, the panel went home), the strips
# leave streaming mode and get their old look back.
#
# The same rules as every other borrower of the lights (lightshow.py):
# - The look before the first frame is saved and put back after the last.
# - A strip Chris sets himself mid-sync is his. It stops taking frames on the
#   spot and is not "restored" over what he chose.
# - Glow and the voice lights yield while it runs, through the light show's
#   flag, which carries a timestamp so a crash cannot leave it stuck.
# Unlike glow, it wakes a strip that is off: a person opened the page.

IDLE_S = 2.0            # no frame for this long and the sync is over
DEFAULT_LEAD_S = -0.4   # strips trail the screen by this much, unless the layout says
MIN_GAP_S = 1 / 45      # frames closer than this are dropped, per strip
BRIGHTNESS = max(1, min(100, int(config.ENV.get("STRIP_BRIGHTNESS", "100") or 100)))
_HEX_FRAME = re.compile(r"^(?:[0-9a-fA-F]{6}){1,%d}$" % MAX_SEGMENTS)


def _colours(raw) -> list[tuple[int, int, int]]:
    """A frame for one strip: "rrggbbrrggbb..." or [[r, g, b], ...]."""
    if isinstance(raw, str):
        if not _HEX_FRAME.match(raw):
            raise ValueError("a frame is 1 to 80 colours as rrggbb hex")
        return [(int(raw[i:i + 2], 16), int(raw[i + 2:i + 4], 16),
                 int(raw[i + 4:i + 6], 16)) for i in range(0, len(raw), 6)]
    if isinstance(raw, list) and 0 < len(raw) <= MAX_SEGMENTS:
        out = []
        for c in raw:
            if not (isinstance(c, (list, tuple)) and len(c) == 3):
                raise ValueError("a colour is [r, g, b]")
            out.append(tuple(_byte(v) for v in c))
        return out
    raise ValueError("a frame is 1 to 80 colours")


def page_layout(room: str | None = None) -> dict:
    """What the page needs: each strip in this room, where its segments sit,
    and whether it can take frames (LAN) or not (cloud only)."""
    want = config.resolve_room(room)
    try:
        inv = {d["name"]: d for d in lights.inventory(room=want)}
    except Exception:
        inv = {}
    out, lead = [], None
    for name, lay in layouts().items():
        if config.resolve_room(lay.get("room")) != want:
            continue
        if lead is None and isinstance(lay.get("lead_s"), (int, float)):
            lead = float(lay["lead_s"])
        d = inv.get(name)
        live = bool(d and (d.get("transport") == "lan" or devmode.faking("lights")))
        why = None if live else (
            "not in the light list" if d is None else
            "cloud only: switch on LAN Control for it in the Govee app")
        out.append({"name": name, "segments": int(lay.get("segments", 0)),
                    "calibrated": bool(lay.get("calibrated")),
                    "points": [[round(x, 4), round(y, 4)]
                               for x, y in segment_points(lay)],
                    "live": live, "why": why})
    # How far the strips trail this room's screen (negative) or lead it.
    # The screen is slower than the strips, by however long this TV spends
    # on its own picture, so each TV has its own number.
    return {"ok": True, "room": want, "strips": out,
            "lead_s": DEFAULT_LEAD_S if lead is None else lead}


class Dark(ValueError):
    """Every strip asked for is off, and the caller may not turn one on."""


class Sync:
    """One light sync at a time, fed by the page, ended by its silence."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._targets: dict[str, dict] = {}     # name -> inventory entry
        self._saved: dict = {}
        self._sent_at: dict[str, float] = {}
        self._yielded: set[str] = set()
        self._last = 0.0
        self._since = 0.0
        self._frames = 0
        self._watch: threading.Thread | None = None
        self.fake = devmode.faking("lights")
        self.last_frame: dict[str, list] = {}   # for status and the tests

    # -- the page's side
    def frame(self, payload: dict, wake: bool = True) -> dict:
        """One frame. `wake` False: a strip that is off stays off, and with
        every strip off nothing starts (Dark). The video sync asks that
        (homectl/videosync.py): a person opened the light sync page, but a
        video playing is nobody asking for the light."""
        strips = (payload or {}).get("strips")
        if not isinstance(strips, dict) or not strips:
            raise ValueError("send {strips: {name: colours}}")
        frames = {str(n): _colours(c) for n, c in strips.items()}
        now = time.time()
        with self._lock:
            if not self._targets:
                self._begin_locked(set(frames), now, wake)
            self._last = now
            lightshow._flag(now + IDLE_S + 1)
            sent = []
            for name, cols in frames.items():
                d = self._targets.get(name)
                if d is None or name in self._yielded:
                    continue
                if lights.claimed_at(name) > self._saved.get(name, {}).get("_claimed_at", 0.0):
                    # He took it back. Stop painting it, and leave it his.
                    self._yielded.add(name)
                    self._saved.pop(name, None)
                    if not self.fake:
                        end(d["ip"])
                    continue
                if now - self._sent_at.get(name, 0.0) < MIN_GAP_S:
                    continue
                self._sent_at[name] = now
                self.last_frame[name] = cols
                if not self.fake:
                    frame(d["ip"], cols)
                sent.append(name)
            self._frames += 1
            return {"ok": True, "sent": sent, "yielded": sorted(self._yielded)}

    def stop(self) -> dict:
        with self._lock:
            was = bool(self._targets)
            self._end_locked()
        return {"ok": True, "was_running": was}

    def let_go(self, names) -> list[str]:
        """Another sender has these strips now: a light show that the video
        sync hands the strip to (homectl/videosync.py). They leave the sync
        with no stop packet, which would end the new sender's stream, and no
        look is put back over its picture. The show puts the strip back at
        its own end. Answers the strips it let go."""
        with self._lock:
            gone = [n for n in names if n in self._targets]
            for name in gone:
                self._targets.pop(name)
                self._saved.pop(name, None)
            return gone

    def status(self) -> dict:
        with self._lock:
            return {"running": bool(self._targets),
                    "strips": sorted(self._targets),
                    "yielded": sorted(self._yielded),
                    "frames": self._frames,
                    "since": self._since or None,
                    "idle_s": round(time.time() - self._last, 2) if self._last else None}

    # -- inside the lock
    def _begin_locked(self, names: set[str], now: float, wake: bool = True) -> None:
        lays = layouts()
        inv = {d["name"]: d for d in lights.inventory(room=config.EVERYWHERE)}
        targets = {n: inv[n] for n in names
                   if n in lays and n in inv
                   and (inv[n].get("transport") == "lan" or self.fake)}
        if not targets:
            raise ValueError("none of those strips can stream: they need LAN "
                             "Control and an entry in data/strips.json")
        saved = express._snapshot(list(targets))
        if not wake:
            for name in [n for n in targets if saved.get(n, {}).get("on") is False]:
                targets.pop(name)
                saved.pop(name, None)
            if not targets:
                raise Dark("the strip is off")
        self._saved = saved
        for d in targets.values():
            try:
                lights.apply(d, on=True, brightness=BRIGHTNESS)
            except Exception:
                pass
            if not self.fake:
                # LedFx found a strip woken from off flickers when the start
                # packet lands on top of the power-on. A tenth of a second
                # between them is their fix.
                time.sleep(0.1)
                begin(d["ip"])
        self._targets, self._since, self._frames = targets, now, 0
        self._yielded, self._sent_at = set(), {}
        self._watch = threading.Thread(target=self._watchdog, daemon=True,
                                       name="strip-sync")
        self._watch.start()

    def _end_locked(self) -> None:
        if not self._targets:
            return
        saved, self._saved = self._saved, {}
        gliding = []
        for name, d in self._targets.items():
            if name in self._yielded or self.fake:
                continue
            cols = self.last_frame.get(name)
            if cols and isinstance(saved.get(name), dict) and saved[name].get("reachable", True):
                gliding.append((name, d["ip"], cols))
            else:
                end(d["ip"])
        self._targets = {}
        lightshow._flag(None)
        # Streaming mode hands back the old picture on its own. The restore
        # makes sure, and also puts back the brightness from before. The
        # picture glides to the look first (glide_out).
        threading.Thread(target=_hand_back, args=(gliding, saved), daemon=True,
                         name="strip-restore").start()

    def _watchdog(self) -> None:
        while True:
            time.sleep(0.25)
            with self._lock:
                if not self._targets:
                    return
                if time.time() - self._last > IDLE_S:
                    self._end_locked()
                    return


def _hand_back(gliding: list, saved: dict) -> None:
    """Glide each strip out of its stream, then put the room's look back."""
    for name, ip, cols in gliding:
        try:
            if not glide_out(ip, cols, saved.get(name)):
                saved.pop(name, None)       # a new stream has it
        except Exception:
            end(ip)
    express._restore(saved)


SYNC = Sync()
