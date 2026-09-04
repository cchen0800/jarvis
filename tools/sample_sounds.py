#!/usr/bin/env python3
"""Record the sounds a snap detector has to learn, with the TV as the coach.

Two snaps are going to wake Jarvis. A detector needs to hear what Chris's
snaps sound like on the room's own microphone, and what they must NOT be
mistaken for: a clap, a knock, the keyboard, ordinary talk, and the room doing
nothing. This script asks for each of those in turn, on the stage, records it
from the StreamCam, checks it heard what it asked for, and files the clips.

    ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/sample_sounds.py'
    ... --quick        a third of the reps, to try the flow
    ... --only pad,padbtn   record only these takes (the rest are already in
                       var/snap_clips; the room take is the honest floor, so
                       keep it if the room has changed)
    ... --no-wake      leave the TV input alone (cards still land on the stage)
    ... --direct       open the microphone in this process (see below)

The microphone is the catch. macOS hands an ssh session digital silence from
the StreamCam, with no error: the first run kept a 20 s "room" clip whose peak
was exactly 0. The ears hear because they run as a LaunchAgent under
JarvisAgent.app, which holds the microphone grant. So by default this script
does not record itself: it writes a one-shot LaunchAgent that runs this same
file under that wrapper, then follows its log in the terminal and unloads it
when the take is done. --direct is what the child runs with, and what to use
from a Terminal on the Mini itself.

Clips land in var/snap_clips/<label>/ as 16 kHz mono WAV, one clip per take,
with var/snap_clips/manifest.jsonl saying what each one is and what the
transient counter heard in it. Run it more than once: every run adds.

This takes the TV. Chris runs it on purpose, so the cards wake the screen by
default; nothing else in the repo should copy that.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import sysconfig
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
from homectl import config, settings  # noqa: E402

RATE = 16000
CHUNK = 1280                  # 80 ms, the same frame the ears use
MIC = config.ENV.get("EARS_MIC_NAME", "streamcam")
OUT = config.APP_DIR / "var" / "snap_clips"
# The one-shot LaunchAgent that gives this script a microphone. Same wrapper
# and same shape as launchd/com.chris.jarvis-ears.plist, so the grant carries.
WRAPPER = config.APP_DIR / "JarvisAgent.app" / "Contents" / "MacOS" / "JarvisAgent"
LABEL = "com.chris.sample-sounds"
PLIST = config.APP_DIR / "var" / f"{LABEL}.plist"
LOG = config.APP_DIR / "var" / "sample_sounds.log"
DONE_MARK = "sampler exit"
HOMECTL = f"http://127.0.0.1:{config.ENV.get('HOMECTL_PORT', '18130')}"
TOKEN = config.ENV.get("HOMECTL_TOKEN", "")

# A snap is a click: one frame far above the room and gone by the next. The
# counter works in 10 ms frames and calls a frame an onset when it stands this
# far above the clip's own quiet parts and the frame before it did not.
FRAME_MS = 10
ONSET_OVER_FLOOR = 8.0        # x8 in amplitude, about 18 dB
ONSET_MERGE_MS = 60           # one snap rings for a few frames; count it once
SNAP_GAP_MS = (100, 900)      # two snaps this far apart are a double snap

# label, what the card says, seconds per take, how many takes, how many
# transients a take should hold (None: do not check), and a note for the
# manifest. The order is deliberate: the room first, so the floor is honest,
# then the thing we want, then the things it must not be.
STEPS = [
    ("room",  "Stay quiet", "The room with nobody doing anything.", 20, 1, 0),
    ("snap2", "Snap twice", "Two snaps, about half a second apart.", 3, 30, 2),
    ("clap",  "Clap once",  "One clap.", 3, 8, 1),
    ("knock", "Knock once", "Knock the desk or a door, once.", 3, 8, 1),
    ("keys",  "Type",       "Type on the keyboard the whole time.", 15, 1, None),
    ("talk",  "Talk",       "Say anything, normal voice, the whole time.", 15, 1, None),
    # The GameCube controller. It passes the snap rule outright and woke him
    # 126 times on 2026-09-03, so it is the loudest thing the rule gets wrong
    # and it needs its own recordings. Two takes, because the two sounds are
    # different: a game is a fast run of clicks, and a slow press is one
    # click on its own, which is the pair the rule actually has to refuse.
    ("pad",   "Play",       "Play on the controller, normally, the whole "
                            "time.", 20, 2, None),
    ("padbtn", "Press buttons", "Press one button at a time, about half a "
                                "second apart. Every button.", 15, 2, None),
    # Snaps from wherever the controller is. Measured 2026-09-03: the only
    # thing that separates a snap from a controller click is how loud it is,
    # by a factor of three, and every snap recording so far is from the desk
    # while the controller was somewhere else. So the gap might be the hand
    # or it might be the distance, and a threshold built on it would fail the
    # first time Chris snapped from the couch. These takes settle that.
    ("snapgame", "Snap twice", "From where you sit when you play. Two snaps, "
                               "half a second apart.", 3, 10, 2),
]
# Every ten double snaps the card sends him somewhere else in the room, so
# the detector learns a snap from across the room and not only from the desk.
PLACES = ["at the desk", "from the bed", "from the doorway", "by the window"]


def post(path: str, body: dict) -> None:
    try:
        req = urllib.request.Request(
            HOMECTL + path, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {TOKEN}"}, method="POST")
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:                 # the screen is a coach, not a gate
        print(f"  (stage: {e})")


class Card:
    """One text card on the stage, rewritten in place."""

    def __init__(self, wake: bool) -> None:
        self.wake = wake

    def show(self, title: str, body: str) -> None:
        post("/tv/show", {"kind": "text", "title": title, "body": body,
                          "hold": 600, "wake": self.wake})
        self.wake = False                  # take the TV once, not every card

    def home(self) -> None:
        post("/tv/show", {"kind": "home", "wake": False})


class Mic:
    """The StreamCam, read the way the ears read it, into a ring."""

    def __init__(self) -> None:
        import sounddevice as sd
        self.sd = sd
        self.idx = self.name = None
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0 and MIC in d["name"].lower():
                self.idx, self.name = i, d["name"]
                break
        if self.idx is None:
            raise SystemExit(f"no input device matching {MIC!r}")
        self.lock = threading.Lock()
        self.buf = np.zeros(0, dtype=np.int16)
        self.stop = threading.Event()

    def __enter__(self):
        self.stream = self.sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=CHUNK,
            device=self.idx)
        self.stream.start()
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=2)
        self.stream.stop()
        self.stream.close()

    def _pump(self) -> None:
        while not self.stop.is_set():
            data, _ = self.stream.read(CHUNK)
            pcm = np.frombuffer(bytes(data), dtype=np.int16)
            with self.lock:
                self.buf = np.concatenate([self.buf, pcm])[-RATE * 60:]

    def take(self, seconds: float) -> np.ndarray:
        """Discard what came before, wait, and return exactly this long."""
        with self.lock:
            self.buf = np.zeros(0, dtype=np.int16)
        deadline = time.time() + seconds + 0.2
        while time.time() < deadline:
            time.sleep(0.05)
        with self.lock:
            return self.buf[-int(seconds * RATE):].copy()


def transients(pcm: np.ndarray, rate: int = RATE) -> list[int]:
    """Where the clicks are, in milliseconds from the start of the clip.

    Pure and testable: tests/ synthesise clicks and count them here.
    """
    if pcm.size < rate // 10:
        return []
    x = pcm.astype(np.float32) / 32768.0
    n = int(rate * FRAME_MS / 1000)
    frames = x[: (x.size // n) * n].reshape(-1, n)
    peak = np.abs(frames).max(axis=1)
    # The floor is the quiet half of the clip, not its mean: a clip that is
    # mostly click would otherwise raise its own bar.
    floor = max(float(np.median(peak)), 0.002)
    hot = peak > floor * ONSET_OVER_FLOOR
    out: list[int] = []
    for i in range(1, len(hot)):
        if hot[i] and not hot[i - 1]:
            at = i * FRAME_MS
            if not out or at - out[-1] > ONSET_MERGE_MS:
                out.append(at)
    return out


def is_double_snap(onsets: list[int]) -> bool:
    if len(onsets) != 2:
        return False
    gap = onsets[1] - onsets[0]
    return SNAP_GAP_MS[0] <= gap <= SNAP_GAP_MS[1]


def save(label: str, pcm: np.ndarray, meta: dict) -> Path:
    folder = OUT / label
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{label}-{int(time.time() * 1000)}.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.astype(np.int16).tobytes())
    meta = dict(meta, label=label, path=str(path), at=time.time(),
                rms=float(np.sqrt(np.mean((pcm / 32768.0) ** 2))),
                peak=float(np.abs(pcm).max() / 32768.0))
    with open(OUT / "manifest.jsonl", "a") as f:
        f.write(json.dumps(meta) + "\n")
    return path


def verdict(expect: int | None, onsets: list[int]) -> tuple[bool, str]:
    """Did the take hold what the card asked for, and what to say about it."""
    if expect is None:
        return True, "got it"
    if expect == 0:
        return (not onsets, "quiet, good" if not onsets
                else f"heard {len(onsets)} bangs; once more, quieter")
    if expect == 2:
        if is_double_snap(onsets):
            return True, f"two snaps, {onsets[1] - onsets[0]} ms apart"
        if len(onsets) == 2:
            return False, f"two, but {onsets[1] - onsets[0]} ms apart; closer"
        return False, f"heard {len(onsets)}, not 2; once more"
    if len(onsets) == expect:
        return True, "got it"
    return False, f"heard {len(onsets)}, not {expect}; once more"


def countdown(card: Card, title: str, body: str, secs: int = 3) -> None:
    for n in range(secs, 0, -1):
        card.show(title, f"{body}   ·   in {n}")
        time.sleep(1)


class SnapWakeOff:
    """Hold the snap wake off for the length of the take.

    Without this the recording fights the room. Thirty double snaps is thirty
    wakes: Jarvis pops the OS over the coach card, and worse, he answers, so
    his own voice lands inside the clip that is supposed to be a snap. The
    controller takes are the same problem twice over, because a controller is
    what taught us the rule is wrong.

    It puts the setting back whatever happens, including a crash, because a
    room left unable to hear a snap is a bug Chris would find days later.
    """

    def __enter__(self):
        self.before = settings.get("snap_wake")
        try:
            settings.update({"snap_wake": False})
            print("snap wake held off for the take", flush=True)
        except Exception as e:
            print(f"could not hold the snap wake off ({e}); "
                  "he will wake during the take", flush=True)
        return self

    def __exit__(self, *exc):
        try:
            settings.update({"snap_wake": self.before})
            print(f"snap wake put back to {self.before}", flush=True)
        except Exception as e:
            print(f"COULD NOT PUT THE SNAP WAKE BACK ({e}). "
                  "Turn 'Two snaps wake him' back on in settings.", flush=True)
        return False


def run(quick: bool, wake: bool, only: set[str] | None = None) -> int:
    card = Card(wake)
    OUT.mkdir(parents=True, exist_ok=True)
    steps = [s for s in STEPS if not only or s[0] in only]
    if not steps:
        print(f"no such take. try: {', '.join(s[0] for s in STEPS)}")
        return 2
    kept = {label: 0 for label, *_ in steps}
    with SnapWakeOff(), Mic() as mic:
        print(f"recording from {mic.name} into {OUT}", flush=True)
        card.show("Sound check", "A few minutes of snaps, claps and quiet. "
                  "Do what the screen says.")
        # Digital silence is the failure that looks like a working mic. Catch
        # it here, before it coaches him through thirty snaps into nothing.
        probe = mic.take(1.5)
        if probe.size == 0 or int(np.abs(probe).max()) == 0:
            card.show("No microphone", "The StreamCam gave silence. Nothing "
                      "was recorded.")
            print("the microphone gave pure zeros. From ssh that is the "
                  "missing microphone grant: run without --direct so the "
                  "script goes through JarvisAgent.app.", flush=True)
            time.sleep(4)
            card.home()
            return 2
        time.sleep(2.5)
        for label, title, body, secs, reps, expect in steps:
            reps = max(1, reps // 3) if quick else reps
            done = tries = 0
            place = ""
            while done < reps and tries < reps * 2:
                if label == "snap2":
                    want = PLACES[min(done // 10, len(PLACES) - 1)]
                    if want != place:
                        place = want
                        card.show(f"Move {place}", "Take your time.")
                        time.sleep(6)
                tag = f"{done + 1} of {reps}" if reps > 1 else ""
                countdown(card, title, f"{body}  {tag}".strip(),
                          3 if secs <= 3 else 2)
                card.show(title, f"● recording{' ' + tag if tag else ''}")
                pcm = mic.take(secs)
                onsets = transients(pcm)
                ok, said = verdict(expect, onsets)
                tries += 1
                if ok:
                    done += 1
                    kept[label] += 1
                    save(label, pcm, {"onsets_ms": onsets, "place": place,
                                      "expect": expect})
                print(f"{label:6s} {tag:9s} {'ok ' if ok else 'no '} {said}"
                      f"  onsets={onsets}")
                card.show(title, ("✓ " if ok else "✗ ") + said)
                time.sleep(1.2)
        card.show("Done", ", ".join(f"{k} {v}" for k, v in kept.items()))
        time.sleep(5)
        card.home()
    print("\nkept:", json.dumps(kept))
    print(f"clips in {OUT}; the log is {OUT / 'manifest.jsonl'}")
    return 0


def _plist(args: list[str]) -> str:
    items = "".join(f"<string>{a}</string>" for a in
                    [str(WRAPPER), str(APP / "tools" / "sample_sounds.py"),
                     "--direct", *args])
    site = sysconfig.get_paths()["purelib"]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array>{items}</array>
  <key>EnvironmentVariables</key><dict>
    <key>PYTHONPATH</key><string>{site}</string>
    <key>HOME</key><string>{Path.home()}</string></dict>
  <key>WorkingDirectory</key><string>{APP}</string>
  <key>StandardOutPath</key><string>{LOG}</string>
  <key>StandardErrorPath</key><string>{LOG}</string>
  <key>RunAtLoad</key><true/>
</dict></plist>
"""


def _launchctl(*args: str) -> int:
    return subprocess.run(["launchctl", *args], capture_output=True).returncode


def launch(args: list[str]) -> int:
    """Run this script under JarvisAgent.app via launchd, and follow its log.

    The child owns the microphone and the screen; this process only relays
    what it prints. Ctrl-C here unloads the child and gives the screen back,
    so a stopped run never leaves a card on the TV.
    """
    if not WRAPPER.exists():
        print(f"no {WRAPPER}; pass --direct to record in this process")
        return 1
    domain = f"gui/{os.getuid()}"
    PLIST.write_text(_plist(args))
    LOG.write_text("")
    _launchctl("bootout", f"{domain}/{LABEL}")
    if _launchctl("bootstrap", domain, str(PLIST)) != 0:
        print(f"launchctl could not start {LABEL}; is this the Mini?")
        return 1
    print(f"started {LABEL} under JarvisAgent.app; following {LOG.name}\n",
          flush=True)

    def stop(*_):
        _launchctl("bootout", f"{domain}/{LABEL}")
        Card(False).home()
        print("\nstopped; the screen is back to home")
        raise SystemExit(130)

    signal.signal(signal.SIGINT, stop)
    code = 1
    with open(LOG) as f:
        while True:
            line = f.readline()
            if not line:
                time.sleep(0.2)
                continue
            if line.startswith(DONE_MARK):
                code = int(line.split()[-1])
                break
            print(line, end="", flush=True)
    _launchctl("bootout", f"{domain}/{LABEL}")
    return code


def main() -> int:
    args = sys.argv[1:]
    if "--direct" not in args:
        return launch([a for a in args if a != "--direct"])
    code = 1
    try:
        only = None
        for i, a in enumerate(args):
            if a == "--only" and i + 1 < len(args):
                only = {x.strip() for x in args[i + 1].split(",") if x.strip()}
        code = run(quick="--quick" in args, wake="--no-wake" not in args,
                   only=only)
    finally:
        # The parent, following the log from ssh, stops on this line.
        print(f"{DONE_MARK} {code}", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
