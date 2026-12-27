"""The room keeps two days of itself, and tells him when he arms it.

One camera, one ffmpeg, three outputs from that single capture. The StreamCam
can only be opened once, so everything downstream has to come off the same
stream:

- the archive: 1080p30 HEVC at one megabit, cut into five minute files named
  by the clock. Two days of that measured 18 GB on 2026-09-08 (0.84 Mbps
  in a lit room, the camera giving 13 real frames a second), and the pruner deletes
  anything older, so the disk cost never grows.
- the motion frame: a 160x90 grey PGM, twice a second. PGM because this file
  imports nothing, and Python cannot decode a JPEG without help. Sixteen
  hundred pixels is plenty to see a person cross a room.
- the alert frame: a 960 wide JPEG, once a second, so a Telegram message can
  carry a picture of whatever moved instead of the word "motion".

Standalone on purpose, like watchdog.py: stdlib only, no homectl import. The
eye has to keep working on the day the app code is the thing that is broken.

Two traps this file exists to survive:

- **A camera opens and sends nothing.** Over SSH, ffmpeg enumerates every
  mode the StreamCam has, opens the device, and then writes a zero byte file
  forever. It is the mic failure again: the device is fine, the process has
  no camera grant, and nothing anywhere says so. So `recording` in the
  status file is not "ffmpeg is alive", it is "a clip grew in the last
  minute". Run this as the LaunchAgent under JarvisAgent.app, which is the
  bundle that owns the grant.
- **The TV is in shot and it animates all day.** Jarvis draws on that screen
  whether or not anyone is home, and a changing screen is motion by any
  honest measure. GUARD_IGNORE blanks rectangles out of the motion frame.
  Without it, an empty apartment sends alerts all afternoon.

Away is a guess, so it is a slow one. Any of three things means home: a
device on the MAC list answers on the LAN, Jarvis heard a conversation
recently, or `var/cam/home` exists. None of them for GUARD_AWAY_AFTER_MIN
minutes is away. `var/cam/away` forces away for a test, and `var/cam/off`
stops the recording outright, which is the switch to reach for when the
answer to "is the camera on" has to be no.

The guess no longer sends anything. On 2026-10-12 it had called him out for
two days while he sat in the room, and every movement reached his phone. So
an alert needs `var/cam/armed`, which only he sets (the phone's Camera
sheet, POST /cam/arm). Not armed is silent, whatever the guess says. Armed
alerts on any movement, whatever the guess says. Away still labels the
events in the report.

A Teams call on the bedroom TV borrows the camera (2026-10-29). The TV app
writes `var/cam/call` before Teams gets the camera and writes it again every
15 seconds while the call runs (BurseStage/Sources/BurseStage/Calls.swift).
While it is fresh, nothing is recorded. A file older than CALL_FRESH_S is a
call that ended without saying so, and the recording comes back.
"""
from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import uuid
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

FFMPEG = ENV.get("GUARD_FFMPEG", "/opt/homebrew/bin/ffmpeg")
DEVICE = ENV.get("GUARD_DEVICE", "0")
SIZE = ENV.get("GUARD_SIZE", "1920x1080")
FPS = ENV.get("GUARD_FPS", "30")
# The archive keeps 15 a second. The camera asks for 30 but sends about 13
# in a lit room, so at 30 more than half the archive's frames were copies
# the encoder still had to take (ffmpeg's own count, 2026-12-19).
ARCHIVE_FPS = ENV.get("GUARD_ARCHIVE_FPS", "15")
BITRATE = ENV.get("GUARD_BITRATE", "1M")
MAXRATE = ENV.get("GUARD_MAXRATE", "1200k")
BUFSIZE = ENV.get("GUARD_BUFSIZE", "2400k")
STATS_PERIOD_S = ENV.get("GUARD_STATS_PERIOD_S", "60")
SEGMENT_S = int(ENV.get("GUARD_SEGMENT_S", "300"))
# The live picture: small and often, for the phone to watch as video. Ten a
# second at 640 wide is about 200 KB a second, which the tunnel carries and a
# phone can decode; the archive and the alert frame are untouched by it.
LIVE_FPS = ENV.get("GUARD_LIVE_FPS", "10")
LIVE_WIDTH = ENV.get("GUARD_LIVE_WIDTH", "640")
LIVE_QUALITY = ENV.get("GUARD_LIVE_QUALITY", "7")
# The H.264 copy go2rtc turns into WebRTC, for the one view that has to be
# quick rather than universal. UDP, and never TCP: a socket nothing is
# reading drops packets, where a pipe nothing is reading stalls ffmpeg and
# takes the recorder down with it. An empty GUARD_WEBRTC_SINK turns the
# whole output off, and the camera goes on recording exactly as before.
# Off unless .env names a sink, since 2026-12-19: only the old /app panel
# asks for WebRTC, and it shows the MJPEG picture when WebRTC does not come.
# Left on, it resized and encoded 15 frames a second all day for nobody.
# GUARD_WEBRTC_SINK=udp://127.0.0.1:8890?pkt_size=1316 turns it back on.
WEBRTC_SINK = ENV.get("GUARD_WEBRTC_SINK", "")
WEBRTC_WIDTH = ENV.get("GUARD_WEBRTC_WIDTH", "960")
WEBRTC_FPS = ENV.get("GUARD_WEBRTC_FPS", "15")
WEBRTC_BITRATE = ENV.get("GUARD_WEBRTC_BITRATE", "1500k")
KEEP_H = float(ENV.get("GUARD_KEEP_H", "48"))

ROOT = Path(ENV.get("GUARD_ROOT", str(VAR / "cam")))
CLIPS = ROOT / "clips"
MOTION_PGM = ROOT / "motion.pgm"
SNAP_JPG = ROOT / "snap.jpg"
LIVE_JPG = ROOT / "live.jpg"
STATUS_FILE = ROOT / "status.json"
OFF_FILE = ROOT / "off"
CALL_FILE = ROOT / "call"
HOME_FILE = ROOT / "home"
AWAY_FILE = ROOT / "away"
ARMED_FILE = ROOT / "armed"

# Home is any ONE of these answering. Entries are MACs (resolved through the
# ARP table) or plain IPs. An iPhone on a private WiFi address keeps a stable
# MAC per network, which is why the MAC is the better key.
HOME_DEVICES = [d.strip().lower() for d in ENV.get("GUARD_HOME_DEVICES", "").split(",") if d.strip()]
# 62078 is iTunes WiFi sync, which every iPhone answers and almost nothing
# else does. 7000 is AirPlay, 22 is a Mac.
PROBE_PORTS = [int(p) for p in ENV.get("GUARD_PROBE_PORTS", "62078,7000,22").split(",")]
AWAY_AFTER_MIN = float(ENV.get("GUARD_AWAY_AFTER_MIN", "10"))
CONVERSATION = VAR / "conversation.jsonl"

MOTION_DELTA = int(ENV.get("GUARD_MOTION_DELTA", "28"))
# 3% of the frame, in squares of 10 pixels whose own change of light is
# taken out first (motion_score). Sun on the wall reached 2.4% that way at
# its worst on 2026-12-19; a person walking scored 3% to 6%.
MOTION_AREA = float(ENV.get("GUARD_MOTION_AREA", "0.03"))
MOTION_WIDTH = 160
BLOCK = 10
MOTION_HITS = int(ENV.get("GUARD_MOTION_HITS", "2"))
DARK_MEAN = float(ENV.get("GUARD_DARK_MEAN", "14"))
SETTLE_S = float(ENV.get("GUARD_SETTLE_S", "20"))
# Rectangles blanked out of the motion frame, as `x,y,w,h` fractions of the
# frame, separated by semicolons. The TV lives in one of these.
IGNORE = ENV.get("GUARD_IGNORE", "")

# One alert a minute at most. At five, an intruder had five quiet minutes
# after the first photo (2026-12-19: "lockdown mode").
COOLDOWN_MIN = float(ENV.get("GUARD_ALERT_COOLDOWN_MIN", "1"))
ALERTS_PER_H = int(ENV.get("GUARD_ALERTS_PER_H", "20"))
PUBLIC_URL = ENV.get("GUARD_PUBLIC_URL", "https://jarvis.leveragedxlabs.com")
TG_TOKEN = ENV.get("GUARD_TG_TOKEN") or ENV.get("WATCHDOG_TG_TOKEN", "")
TG_CHAT = ENV.get("GUARD_TG_CHAT") or ENV.get("WATCHDOG_TG_CHAT", "")

TICK_S = 0.5
PRUNE_EVERY_S = 60.0
PRESENCE_EVERY_S = 30.0
STATUS_EVERY_S = 5.0
CALL_FRESH_S = 60.0     # the TV app writes the call file every 15 s


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the picture

def parse_pgm(blob: bytes) -> tuple[int, int, bytes] | None:
    """Width, height and pixels of a binary PGM, or None if it is half written.

    ffmpeg overwrites this file in place twice a second, so a read that lands
    mid-write returns a short buffer. Every caller treats that as "no frame
    this tick" rather than as a change, because a truncated frame differs
    from the last one in every pixel and would read as a room full of people.
    """
    if not blob.startswith(b"P5"):
        return None
    fields: list[int] = []
    i = 2
    while len(fields) < 3 and i < len(blob):
        while i < len(blob) and blob[i : i + 1].isspace():
            i += 1
        if blob[i : i + 1] == b"#":
            while i < len(blob) and blob[i : i + 1] != b"\n":
                i += 1
            continue
        start = i
        while i < len(blob) and not blob[i : i + 1].isspace():
            i += 1
        if start == i:
            return None
        try:
            fields.append(int(blob[start:i]))
        except ValueError:
            return None
    if len(fields) < 3:
        return None
    i += 1                      # the single whitespace byte before the pixels
    width, height, _maxval = fields
    if width <= 0 or height <= 0:
        return None
    pixels = blob[i : i + width * height]
    if len(pixels) < width * height:
        return None
    return width, height, pixels


def parse_ignore(spec: str, width: int, height: int) -> set[int]:
    """Pixel offsets to skip, from `x,y,w,h` fractions separated by `;`.

    A rectangle outside the frame is clamped rather than dropped, so a spec
    written against a 16:9 guess still masks something sensible.
    """
    skip: set[int] = set()
    for part in spec.split(";"):
        part = part.strip()
        if not part:
            continue
        try:
            fx, fy, fw, fh = (float(n) for n in part.split(","))
        except ValueError:
            log(f"ignoring unreadable GUARD_IGNORE rectangle: {part!r}")
            continue
        x0 = max(0, min(width, int(fx * width)))
        y0 = max(0, min(height, int(fy * height)))
        x1 = max(0, min(width, int((fx + fw) * width)))
        y1 = max(0, min(height, int((fy + fh) * height)))
        for y in range(y0, y1):
            row = y * width
            skip.update(range(row + x0, row + x1))
    return skip


def _blocks(width: int, height: int, skip: frozenset[int]) -> list[list[int]]:
    """The motion frame cut into BLOCK x BLOCK squares, masked pixels left
    out. Worked out once per frame size, not twice a second."""
    key = (width, height, skip)
    if key not in _BLOCK_CACHE:
        _BLOCK_CACHE.clear()
        out = []
        for by in range(0, height, BLOCK):
            for bx in range(0, width, BLOCK):
                idx = [y * width + x
                       for y in range(by, min(height, by + BLOCK))
                       for x in range(bx, min(width, bx + BLOCK))
                       if y * width + x not in skip]
                if idx:
                    out.append(idx)
        _BLOCK_CACHE[key] = out
    return _BLOCK_CACHE[key]


_BLOCK_CACHE: dict = {}


def motion_score(before: bytes, after: bytes, skip: set[int] = frozenset(),
                 delta: int = MOTION_DELTA,
                 width: int = MOTION_WIDTH) -> tuple[float, float]:
    """Fraction of pixels that changed, and the mean brightness of `after`.

    Each small square of the frame has its own brightness change taken out
    before anything is counted. A square that got lighter or darker all
    over is light, not a person: the camera's auto-exposure, a lamp coming
    on, or sun on the wall when a cloud passes. A person brings a new shape
    into a square, and a shape survives the subtraction.

    Until 2026-12-19 the whole frame shared one shift. Sun on the wall by
    the bed then sent four alerts in 40 minutes to an empty room (2.3% to
    4.8% of the frame). Replayed on six real clips, the squares took all of
    those to zero and still caught both people (tools/cam_replay.py).
    """
    if len(before) != len(after) or not after:
        return 0.0, 0.0
    n = len(after)
    height = n // width
    counted = 0
    changed = 0
    for idx in _blocks(width, height, frozenset(skip)):
        b = [before[i] for i in idx]
        a = [after[i] for i in idx]
        shift = (sum(a) - sum(b)) // len(idx)
        counted += len(idx)
        changed += sum(1 for x, y in zip(b, a) if abs((y - shift) - x) > delta)
    mean = sum(after) / n
    if not counted:
        return 0.0, mean
    return changed / counted, mean


def is_motion(score: float, mean: float, hits: int) -> bool:
    """A decision, kept separate from the pixels so a test can drive it.

    Three gates, and all of them are lessons. `mean` under DARK_MEAN is a
    dark room, where sensor noise alone clears any area threshold, so the
    honest answer is "cannot tell" rather than "someone is here". `hits`
    demands the change survive two frames in a row, which is half a second,
    because a single frame of compression noise is not a person. `area` is
    the size of the thing: 3% of the frame, after each square's own change
    of light is taken out, is a person crossing the room. It was 1.2% with
    one shift for the whole frame, and sun on the wall cleared that.
    """
    if mean < DARK_MEAN:
        return False
    return score >= MOTION_AREA and hits >= MOTION_HITS


# ---------------------------------------------------------------- the person

def _arp_table() -> dict[str, str]:
    """MAC to IP, from `arp -an`, with every MAC byte zero padded.

    macOS prints `0:15:5d:1:33:1`, and every other tool in the house writes
    `00:15:5d:01:33:01`. Padding both sides is the only way a MAC copied out
    of the router's page ever matches.
    """
    table: dict[str, str] = {}
    try:
        out = subprocess.run(["/usr/sbin/arp", "-an"], capture_output=True,
                             text=True, timeout=5).stdout
    except Exception as e:
        log(f"arp failed: {e}")
        return table
    for line in out.splitlines():
        found = re.search(r"\((\d+\.\d+\.\d+\.\d+)\) at ([0-9a-fA-F:]+)", line)
        if not found:
            continue
        ip, mac = found.group(1), found.group(2).lower()
        if mac.count(":") != 5:
            continue
        table[":".join(b.zfill(2) for b in mac.split(":"))] = ip
    return table


def _answers(ip: str, timeout: float = 0.8) -> bool:
    for port in PROBE_PORTS:
        sock = socket.socket()
        sock.settimeout(timeout)
        try:
            sock.connect((ip, port))
            return True
        except Exception:
            pass
        finally:
            sock.close()
    return False


def _heard_recently() -> bool:
    """Jarvis had a conversation lately, so somebody is in the room.

    This is the signal that costs nothing and never lies about the room
    itself, and it covers the case that matters most: he is home, on the
    couch, with his phone off the WiFi.
    """
    try:
        return time.time() - CONVERSATION.stat().st_mtime < AWAY_AFTER_MIN * 60
    except OSError:
        return False


def look_for_him() -> tuple[bool, str]:
    """Is anyone home right now, and what said so."""
    if HOME_FILE.exists():
        return True, "var/cam/home is set"
    if AWAY_FILE.exists():
        return False, "var/cam/away is set"
    if _heard_recently():
        return True, "a conversation in the last few minutes"
    table = _arp_table()
    for entry in HOME_DEVICES:
        ip = entry if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", entry) else table.get(entry)
        if ip and _answers(ip):
            return True, f"{entry} answers at {ip}"
    if not HOME_DEVICES:
        return False, "no GUARD_HOME_DEVICES set, so only his voice counts"
    return False, "nothing on the device list answers"


# ---------------------------------------------------------------- the recorder

def ffmpeg_command() -> list[str]:
    """One capture, three outputs. See the module docstring for why.

    `-tag:v hvc1` is what makes the HEVC files open in QuickTime and Photos
    instead of showing a black rectangle, and it costs nothing.
    """
    cmd = [
        FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "warning",
        # One progress line a minute in guard.log. On a recorder that runs
        # for weeks this is the only cheap way to see the frame rate the
        # camera is really delivering, which is not the rate it was asked
        # for: ffprobe read the first clips as a million frames a second.
        "-stats", "-stats_period", str(STATS_PERIOD_S),
        # nv12 is one of the five formats the StreamCam actually offers, and
        # the one VideoToolbox wants. Left unset, ffmpeg asks for yuv420p,
        # is refused, and settles on uyvy422, paying for a conversion on
        # every frame of a stream that runs all day.
        "-f", "avfoundation", "-pixel_format", "nv12",
        "-video_size", SIZE, "-framerate", FPS,
        # Wall clock timestamps so every output's rate control has a real
        # clock, whatever the device hands over. This was NOT the fix for
        # the million frames a second clips; `-r` on the archive below was.
        "-use_wallclock_as_timestamps", "1", "-i", DEVICE,
        # 1. the archive
        # The archive must carry its own frame rate. Without `-r`, ffmpeg
        # takes the input's guess, and avfoundation cannot make one: probing
        # sees a single 3 MB nv12 frame inside its 5 MB budget, logs "not
        # enough frames to estimate rate", and the guess falls back to the
        # 1/1000000 timebase. The archive then became a million frames a
        # second: ffmpeg filled every gap between real frames with
        # duplicates until VideoToolbox choked at about 110 fps, ffprobe
        # read a two minute clip as 14 ms, segments never rolled, and the two
        # small outputs starved behind the storm and each wrote one frame.
        # One missing flag, four symptoms.
        "-map", "0:v", "-r", ARCHIVE_FPS, "-c:v", "hevc_videotoolbox", "-b:v", BITRATE,
        # VideoToolbox treats -b:v as a suggestion and shot to 2.1 Mbps
        # against a 1M target, which is 46 GB for two days rather than 22.
        # The ceiling is what actually binds it.
        "-maxrate", MAXRATE, "-bufsize", BUFSIZE,
        "-tag:v", "hvc1", "-g", "60", "-realtime", "1",
        "-force_key_frames", f"expr:gte(t,n_forced*{SEGMENT_S})",
        "-f", "segment", "-segment_time", str(SEGMENT_S),
        "-segment_format", "mp4",
        # A plain mp4 only gets its moov atom when the file closes, so a clip
        # interrupted by a crash, a reboot or a kill is not a short clip: it
        # is "moov atom not found" and nothing plays it at all. For a
        # security recorder the most valuable five minutes are exactly the
        # ones the interruption lands in. Fragmenting makes a truncated file
        # play up to the point it stops.
        "-segment_format_options",
        "movflags=+frag_keyframe+empty_moov+default_base_moof",
        "-reset_timestamps", "1", "-strftime", "1",
        # The clock's offset is in the name ("-0700"). On 2026-11-01 the
        # hour from 01:00 runs twice, and without it the second hour's clips
        # took the first hour's names and ffmpeg wrote over them.
        str(CLIPS / "%Y-%m-%d_%H-%M-%S%z.mp4"),
        # 2. the motion frame
        # Every small output drops frames BEFORE it resizes (`fps=` first in
        # the filter). With only `-r`, ffmpeg resized all 30 frames a second
        # from 1080p and then threw most away: four resizes of 30 frames for
        # pictures that need 2, 1, 10 and 15. On a test feed that was 47% of
        # a core; dropping first is 16% (2026-12-19).
        # `-r 2 -fps_mode cfr` rather than an `fps=2` filter: the output owns
        # its rate, so it does not depend on the input guess described above.
        "-map", "0:v", "-vf", "fps=2,scale=160:90,format=gray", "-r", "2",
        "-fps_mode", "cfr", "-update", "1", "-f", "image2", "-y",
        str(MOTION_PGM),
        # 3. the alert frame
        "-map", "0:v", "-vf", "fps=1,scale=960:-2", "-r", "1", "-fps_mode", "cfr",
        "-q:v", "5", "-update", "1", "-f", "image2", "-y", str(SNAP_JPG),
        # 4. the live picture, which /cam/live.mjpg sends on to the phone.
        # `-atomic_writing` writes a temporary file and renames it, and a
        # rename is atomic: the reader either gets the whole old frame or the
        # whole new one. Without it, ten rewrites a second of the same path
        # means the phone shows a picture that is grey below the middle
        # roughly every other frame.
        "-map", "0:v", "-vf", f"fps={LIVE_FPS},scale={LIVE_WIDTH}:-2", "-r", LIVE_FPS,
        "-fps_mode", "cfr", "-q:v", LIVE_QUALITY, "-update", "1",
        "-atomic_writing", "1", "-f", "image2", "-y", str(LIVE_JPG),
    ]
    if WEBRTC_SINK:
        cmd += [
            # 5. the quick one. H.264 because that is what a browser will
            # take over WebRTC, baseline because that is what every browser
            # takes, and a keyframe every second so the picture appears when
            # he opens the sheet instead of a second and a half later.
            # `-bf 0` matters more than it looks: a B frame cannot be shown
            # until the frame after it arrives, which is latency bought for
            # a bitrate saving nobody asked for.
            "-map", "0:v", "-vf", f"fps={WEBRTC_FPS},scale={WEBRTC_WIDTH}:-2",
            "-r", WEBRTC_FPS, "-fps_mode", "cfr",
            "-c:v", "h264_videotoolbox", "-profile:v", "baseline",
            "-b:v", WEBRTC_BITRATE, "-realtime", "1",
            "-g", WEBRTC_FPS, "-bf", "0",
            # Send each packet as it is made. The default holds them until a
            # buffer fills, which on a quiet room is most of a second.
            "-flush_packets", "1", "-muxdelay", "0", "-muxpreload", "0",
            "-f", "mpegts", WEBRTC_SINK,
        ]
    return cmd


def clips() -> list[Path]:
    """Every clip, oldest first by when it was last written, so the last one
    is the one being written. By name it was wrong for an hour a year: in the
    hour that runs twice the names of the two hours sort into each other."""
    def written(clip: Path) -> tuple[float, str]:
        try:
            return clip.stat().st_mtime, clip.name
        except OSError:
            return 0.0, clip.name
    try:
        return sorted(CLIPS.glob("*.mp4"), key=written)
    except OSError:
        return []


class ClipActivity:
    """Persist observations beside each clip, independently of phone visits.

    Nearby motion samples form one event; an away/home change starts another.
    Atomic writes keep the phone from seeing a half-written report. Missing
    reports mean unknown activity, never a claim that an old clip was quiet.
    """

    def __init__(self):
        self.path: Path | None = None
        self.data: dict = {}
        self.next_write = 0.0

    def observe(self, now: float, motion: bool, mean: float,
                score: float, away: bool) -> None:
        files = clips()
        if not files:
            return
        clip = files[-1]
        try:
            st = clip.stat()
            if not st.st_size or now - st.st_mtime > 60:
                return
        except OSError:
            return
        path = clip.with_suffix(".json")
        if path != self.path:
            self.flush()
            self.path = path
            self.data = {"version": 1, "segment_seconds": SEGMENT_S,
                         "observed_from": now, "observed_until": now,
                         "samples": 0, "dark_samples": 0, "events": []}
            self.next_write = 0.0
        self.data["observed_until"] = now
        self.data["samples"] += 1
        self.data["dark_samples"] += int(mean < DARK_MEAN)
        if motion:
            events = self.data["events"]
            if events and now - events[-1]["until"] <= 10 and events[-1]["away"] == away:
                events[-1]["until"] = now
                events[-1]["peak"] = max(events[-1]["peak"], round(score, 5))
            else:
                events.append({"at": now, "until": now, "away": away,
                               "peak": round(score, 5)})
        if now >= self.next_write:
            self.flush()
            self.next_write = now + STATUS_EVERY_S

    def flush(self) -> None:
        if self.path is None or not self.path.with_suffix(".mp4").exists():
            return
        try:
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self.data))
            tmp.replace(self.path)
        except OSError as e:
            log(f"could not write clip activity: {e}")


def prune(now: float | None = None, keep_h: float | None = None) -> int:
    """Delete clips older than the window. Returns how many went.

    The newest file is the one being written, and its mtime is by definition
    fresh, so age alone is a safe test and no special case is needed.
    """
    now = time.time() if now is None else now
    keep_s = (KEEP_H if keep_h is None else keep_h) * 3600
    gone = 0
    for clip in clips():
        try:
            if now - clip.stat().st_mtime > keep_s:
                clip.unlink()
                clip.with_suffix(".json").unlink(missing_ok=True)
                gone += 1
        except OSError:
            pass
    return gone


def disk_bytes() -> int:
    total = 0
    for clip in clips():
        try:
            total += clip.stat().st_size
        except OSError:
            pass
    return total


def growing(within_s: float = 90.0) -> bool:
    """A clip actually grew lately.

    This, not a live PID, is the test for "recording". ffmpeg with no camera
    grant stays alive and healthy forever while writing a zero byte file, so
    a process check would report a working camera through the exact failure
    this house keeps hitting.
    """
    files = clips()
    if not files:
        return False
    try:
        newest = files[-1].stat()
    except OSError:
        return False
    return time.time() - newest.st_mtime < within_s and newest.st_size > 0


def ended(proc: subprocess.Popen, kill_after_s: float = 5.0) -> str:
    """Stop a child: SIGINT, a short wait, then SIGKILL. Returns a word for
    the log: what it took."""
    try:
        proc.send_signal(signal.SIGINT)
    except OSError:
        return "was already gone"
    try:
        proc.wait(timeout=kill_after_s)
        return "stopped on SIGINT"
    except subprocess.TimeoutExpired:
        pass
    try:
        proc.kill()
        proc.wait(timeout=kill_after_s)
        return "ignored SIGINT, died on SIGKILL"
    except subprocess.TimeoutExpired:
        return "survived SIGKILL"
    except OSError:
        return "was already gone"


def strays(exclude: int | None = None, ps_text: str | None = None) -> list[int]:
    """PIDs of ffmpeg processes on the camera writing into our clips folder,
    other than `exclude`. `ps_text` is for tests."""
    if ps_text is None:
        try:
            ps_text = subprocess.run(
                ["ps", "-axo", "pid=,command="], capture_output=True,
                text=True, timeout=5).stdout
        except Exception:
            return []
    found = []
    for line in ps_text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        pid, cmd = int(parts[0]), parts[1]
        if pid == exclude or pid == os.getpid():
            continue
        if "ffmpeg" in cmd and "avfoundation" in cmd and str(CLIPS) in cmd:
            found.append(pid)
    return found


class Recorder:
    """Keeps exactly one ffmpeg alive, with a backoff so a broken camera
    does not become a spin loop."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.started_at = 0.0
        self.failures = 0
        self.next_try = 0.0

    def wanted(self) -> bool:
        return not OFF_FILE.exists() and not on_call()

    def poll(self) -> None:
        if self.proc and self.proc.poll() is not None:
            code = self.proc.returncode
            self.proc = None
            self.failures += 1
            wait = min(60.0, 2.0 * self.failures)
            self.next_try = time.time() + wait
            log(f"ffmpeg exited {code}; next try in {wait:.0f}s")
        if not self.wanted():
            self.stop("var/cam/off is set" if OFF_FILE.exists()
                      else "a call on the TV has the camera")
            return
        if self.proc is None and time.time() >= self.next_try:
            self.start()

    def start(self) -> None:
        CLIPS.mkdir(parents=True, exist_ok=True)
        # A second ffmpeg holding the StreamCam starves this one, and the
        # usual second ffmpeg is our own previous self, left behind by a
        # restart. Anything on the camera writing into our clips folder is
        # ours to kill.
        for pid in strays(exclude=self.proc.pid if self.proc else None):
            try:
                os.kill(pid, signal.SIGKILL)
                log(f"killed stray ffmpeg {pid} that still held the camera")
            except OSError:
                pass
        try:
            self.proc = subprocess.Popen(
                ffmpeg_command(), stdout=subprocess.DEVNULL,
                stderr=sys.stderr, stdin=subprocess.DEVNULL)
            self.started_at = time.time()
            log(f"ffmpeg started, pid {self.proc.pid}")
        except Exception as e:
            self.failures += 1
            self.next_try = time.time() + min(60.0, 2.0 * self.failures)
            log(f"ffmpeg would not start: {e}")

    def stop(self, why: str = "") -> None:
        if not self.proc:
            return
        log(f"stopping ffmpeg{': ' + why if why else ''}")
        # SIGINT is the polite one and ffmpeg closes the clip on it. But an
        # ffmpeg that is wedged ignores it, and on 2026-09-08 a restart left
        # the old one running for twenty minutes with the camera open, at
        # 17% CPU, as an orphan of launchd. Only SIGKILL moved it. So: ask
        # once, briefly, then kill, and say which one it took.
        how = ended(self.proc, kill_after_s=5.0)
        log(f"ffmpeg {self.proc.pid} {how}")
        self.proc = None

    def settling(self) -> bool:
        """The first seconds after a start, where auto-exposure is still
        hunting and every frame differs from the last one."""
        return time.time() - self.started_at < SETTLE_S


# ---------------------------------------------------------------- telling him

def whole_jpeg(path: Path, tries: int = 4) -> bytes | None:
    """The snapshot, but only once it is a complete JPEG.

    ffmpeg rewrites this file in place every second, so a read can catch it
    half finished. A JPEG ends with FFD9, which is a cheap and exact test for
    "the writer is done", and waiting a quarter second and looking again is
    cheaper than sending Chris a picture that is grey below the middle.
    """
    for _ in range(tries):
        try:
            blob = path.read_bytes()
        except OSError:
            blob = b""
        if len(blob) > 1024 and blob[:2] == b"\xff\xd8" and blob[-2:] == b"\xff\xd9":
            return blob
        time.sleep(0.25)
    return None


def _post(url: str, fields: dict[str, str], photo: bytes | None = None) -> bool:
    boundary = uuid.uuid4().hex
    body = bytearray()
    for key, value in fields.items():
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode()
        body += f"{value}\r\n".encode()
    if photo is not None:
        body += f"--{boundary}\r\n".encode()
        body += (b'Content-Disposition: form-data; name="photo"; '
                 b'filename="motion.jpg"\r\n')
        body += b"Content-Type: image/jpeg\r\n\r\n"
        body += photo + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        url, data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        urllib.request.urlopen(request, timeout=20)
        return True
    except Exception as e:
        log(f"telegram send failed: {e}")
        return False


def tell_him(text: str, photo: bytes | None = None) -> bool:
    if not (TG_TOKEN and TG_CHAT):
        log(f"no telegram configured; this alert is only in the log: {text}")
        return False
    base = f"https://api.telegram.org/bot{TG_TOKEN}"
    if photo is not None:
        return _post(f"{base}/sendPhoto", {"chat_id": TG_CHAT, "caption": text}, photo)
    return _post(f"{base}/sendMessage", {"chat_id": TG_CHAT, "text": text})


def arm_state(now: float | None = None) -> tuple[bool, float]:
    """Lockdown: (switched on, when alerts start).

    The phone writes `{"from": <time>}` into var/cam/armed: alerts start a
    minute after the press, so he can leave the room without setting them
    off. An empty file (made by hand, or before 2026-12-19) starts at once.
    """
    try:
        text = ARMED_FILE.read_text()
    except OSError:
        return False, 0.0
    try:
        start = float(json.loads(text).get("from") or 0.0)
    except (ValueError, AttributeError, TypeError):
        start = 0.0
    return True, start


def armed(now: float | None = None) -> bool:
    """He asked for alerts, and the minute to leave has passed. Nothing else
    switches them on."""
    on, start = arm_state()
    return on and (now or time.time()) >= start


def alert_text(clock: str, files: list[Path]) -> str:
    """The words under the photo. The clip is a link the phone opens behind
    the Google login. A bare file name was worse than none: Telegram read
    "...-0800.mp4" as a web address and the tap went nowhere."""
    text = f"Movement in the bedroom at {clock}."
    if files:
        text += f"\nClip: {PUBLIC_URL}/cam/clip?name={files[-1].name}"
    return text


def lockdown_phase(now: float | None = None) -> str:
    """"on", "waiting" (the minute to leave) or "off"."""
    if armed(now):
        return "on"
    return "waiting" if arm_state()[0] else "off"


def lockdown_change(before: str, after: str) -> str:
    """What to tell him when Lockdown moves, or "" for nothing. A press
    while it is already on starts a new minute to leave, and that is not
    "off"."""
    if after == "on":
        return "Lockdown is on. Movement in the bedroom now sends an alert."
    if after == "off" and before != "off":
        return "Lockdown is off."
    return ""


def on_call(now: float | None = None) -> bool:
    """A Teams call on the TV has the camera: the call file is fresh."""
    try:
        age = (now or time.time()) - CALL_FILE.stat().st_mtime
    except OSError:
        return False
    return age < CALL_FRESH_S


def may_alert(now: float, last_at: float, recent: list[float],
              cooldown_min: float = COOLDOWN_MIN,
              per_hour: int = ALERTS_PER_H) -> bool:
    """The throttle: one alert per cooldown, and a ceiling per hour.

    There are deliberately no quiet hours here. The watchdog holds a dead
    daemon until morning because a dead daemon can wait; someone moving
    through an empty apartment at three in the morning is the one message
    that must never be held.
    """
    if now - last_at < cooldown_min * 60:
        return False
    return len([t for t in recent if now - t < 3600]) < per_hour


# ---------------------------------------------------------------- the loop

def write_status(state: dict) -> None:
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        tmp = STATUS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2))
        tmp.replace(STATUS_FILE)
    except OSError as e:
        log(f"could not write status: {e}")


def main() -> int:
    ROOT.mkdir(parents=True, exist_ok=True)
    CLIPS.mkdir(parents=True, exist_ok=True)
    log(f"guard up: {SIZE}@{FPS} hevc {BITRATE}, keeping {KEEP_H:g}h in {CLIPS}")
    log(f"home devices: {HOME_DEVICES or 'none set, voice only'}; "
        f"telegram {'on' if TG_TOKEN and TG_CHAT else 'log only'}; "
        f"{'armed' if armed() else 'not armed, so no alerts'}")

    recorder = Recorder()
    activity = ClipActivity()
    stopping = False

    def bye(*_):
        nonlocal stopping
        stopping = True
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)

    previous: bytes | None = None
    skip: set[int] = set()
    frame_shape = (0, 0)
    hits = 0
    score = 0.0
    mean = 0.0
    home, why = True, "not checked yet"
    last_home_at = time.time()
    last_motion_at = 0.0
    last_alert_at = 0.0
    alerts: list[float] = []
    next_prune = 0.0
    next_presence = 0.0
    next_status = 0.0
    last_frame_mtime = 0

    calling = False
    # Lockdown says when it starts and when it ends, so the first message he
    # gets is not an intruder. Seeded from the file, so a restart says nothing.
    lock = lockdown_phase()

    while not stopping:
        now = time.time()
        recorder.poll()
        phase = lockdown_phase(now)
        if phase != lock:
            said = lockdown_change(lock, phase)
            lock = phase
            if said:
                log(said)
                tell_him(said)
            next_status = 0.0
        # The TV app waits for this status before Teams gets the camera, so
        # it is written at once, not at the next 5 seconds.
        if on_call(now) != calling:
            calling = not calling
            log("a call on the TV has the camera" if calling
                else "the call is over; recording again")
            next_status = 0.0

        if now >= next_presence:
            next_presence = now + PRESENCE_EVERY_S
            home, why = look_for_him()
            if home:
                last_home_at = now
        away = (now - last_home_at) > AWAY_AFTER_MIN * 60

        frame = None
        try:
            stamp = MOTION_PGM.stat().st_mtime_ns
            if stamp != last_frame_mtime and now - stamp / 1e9 < 5:
                if (stamp - last_frame_mtime) / 1e9 > 5:
                    previous = None
                    hits = 0
                frame = parse_pgm(MOTION_PGM.read_bytes())
                if frame:
                    last_frame_mtime = stamp
        except OSError:
            pass
        if frame:
            width, height, pixels = frame
            if (width, height) != frame_shape:
                frame_shape = (width, height)
                skip = parse_ignore(IGNORE, width, height)
                previous = None
                log(f"motion frame is {width}x{height}, "
                    f"{len(skip)} pixels ignored")
            if previous is not None and len(previous) == len(pixels):
                score, mean = motion_score(previous, pixels, skip, width=width)
                hits = hits + 1 if score >= MOTION_AREA else 0
                moving = is_motion(score, mean, hits)
                if recorder.settling() or OFF_FILE.exists():
                    hits = 0
                else:
                    activity.observe(now, moving, mean, score, away)
                if moving and hits:
                    last_motion_at = now
                    if armed(now) and may_alert(now, last_alert_at, alerts):
                        alerts[:] = [t for t in alerts if now - t < 3600]
                        if tell_him(alert_text(time.strftime('%-I:%M %p'),
                                               clips()), whole_jpeg(SNAP_JPG)):
                            last_alert_at = now
                            alerts.append(now)
                            log(f"alerted: score {score:.4f}, armed")
                        else:
                            log(f"alert send failed: score {score:.4f}, armed")
                    hits = 0
            previous = pixels

        if now >= next_prune:
            next_prune = now + PRUNE_EVERY_S
            gone = prune(now)
            if gone:
                log(f"pruned {gone} clip(s) older than {KEEP_H:g}h")

        if now >= next_status:
            next_status = now + STATUS_EVERY_S
            files = clips()
            write_status({
                "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "recording": growing(),
                "off": OFF_FILE.exists(),
                "call": calling,
                "armed": armed(now),
                "armed_from": arm_state()[1] or None,
                "ffmpeg_pid": recorder.proc.pid if recorder.proc else None,
                "ffmpeg_failures": recorder.failures,
                "clips": len(files),
                "segment_seconds": SEGMENT_S,
                "retention_hours": KEEP_H,
                "gigabytes": round(disk_bytes() / 1e9, 2),
                "oldest": files[0].name if files else None,
                "newest": files[-1].name if files else None,
                "home": not away,
                "home_because": why,
                "seconds_since_home": round(now - last_home_at),
                "frame": f"{frame_shape[0]}x{frame_shape[1]}",
                "ignored_pixels": len(skip),
                "motion_score": round(score, 5),
                "brightness": round(mean, 1),
                "too_dark_to_judge": mean < DARK_MEAN,
                "last_motion": (time.strftime("%H:%M:%S",
                                              time.localtime(last_motion_at))
                                if last_motion_at else None),
                "last_alert": (time.strftime("%H:%M:%S",
                                             time.localtime(last_alert_at))
                               if last_alert_at else None),
                "alerts_this_hour": len([t for t in alerts if now - t < 3600]),
            })

        time.sleep(TICK_S)

    activity.flush()
    recorder.stop("guard is shutting down")
    log("guard down")
    return 0


if __name__ == "__main__":
    sys.exit(main())
