"""Time the slow presses against a pretend TV that waits like the real one.

    .venv/bin/python tools/speed_probe.py            # 20 runs of each press
    .venv/bin/python tools/speed_probe.py --runs 5 --json

It runs the real code of a press (homectl/livingtv.py today) with only the
adb line swapped for a pretend TV. Nothing leaves this machine: no adb, no
wake packet, no network. It prints count, typical (the median) and slowest
tenth in ms, the same columns as tools/press_times.py, so a number here can
sit beside the Mini's.

Covered: living room TV off, the living room input (to Jarvis), and the
video keys (comments, save, back, forward, play and pause, and a forward in
Spotify). The video keys run in tools/speed_probe_media.mjs: the real
tvos/media.js on a pretend page that lands 50 ms after the press, through
the living room's own loop (livingroom/browser.mjs). They need node; without
it their rows are left out. Not yet: the bedroom's Home and launch.

How long the pretend TV takes, and where each number comes from:
"""
from __future__ import annotations

import argparse
import contextlib
import json
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests import support  # noqa: E402,F401  dev profile before any device import
from homectl import livingtv  # noqa: E402

# One adb read of the TV. livingtv.on(): "Read often meanwhile: a read costs 0.3 s."
READ_S = 0.3
# The sleep key to a dark panel. No comment in the code gives it, so it is set
# so the typical TV off here lands near the Mini's: 4387 ms typical over 14
# days (night/BACKLOG.md, "What the Mini measured"). 1 run in 10 takes 10 s,
# for the slowest tenth there (11226 ms).
DARK_AFTER_S = (3.6, 4.2)
DARK_SLOW_S = 10.0
# A request to the switch service to the input on screen. livingtv.py, above
# ASK_AGAIN_AFTER: "the TV moved 0.9 to 5.8 s after a request, and once it
# ignored one outright" (2026-11-20). 1 request in 10 is ignored here.
MOVE_S = (0.9, 5.8)
IGNORE_ONE_IN = 10
# A key through the program kept on the TV: "in milliseconds" (livingtv._keys).
KEY_S = 0.005

# livingtv.time is this same module, so the patch below would catch our own waits.
_sleep = time.sleep


class TimedTv:
    """A living room Fire TV that is lit on the PS5 and moves on a clock."""

    def __init__(self, rng: random.Random, scale: float = 1.0):
        self.rng, self.scale = rng, scale
        self.lock = threading.Lock()
        self.reset()

    def wait(self, s: float) -> None:
        _sleep(s * self.scale)

    def reset(self) -> None:
        self.lit, self.hw = True, "HW4"
        self.dark_at = None
        self.move = None  # (when, hw)
        self.asks = 0

    def key(self, names) -> bool:
        self.wait(KEY_S)
        if "KEYCODE_SLEEP" in names and self.dark_at is None:
            slow = self.rng.random() < 0.1
            after = DARK_SLOW_S if slow else self.rng.uniform(*DARK_AFTER_S)
            self.dark_at = time.monotonic() + after * self.scale
        return True

    def run(self, *args, timeout=8):
        if args[0] == "devices":
            return 0, f"{livingtv.ADDR}\tdevice\n"
        cmd = " ".join(args[2:])
        if "start-foreground-service" in cmd:
            self.wait(READ_S)
            self.asks += 1
            want = {2: "HW2", 3: "HW3", 4: "HW4"}[int(args[args.index("inputType") + 1])]
            if self.rng.randrange(IGNORE_ONE_IN) != 0:
                self.move = (time.monotonic() + self.rng.uniform(*MOVE_S) * self.scale, want)
            return 0, f"Starting service: Intent {{ cmp={livingtv.SWITCHER} (has extras) }}"
        if "keyevent" in cmd:
            self.key(args[args.index("keyevent") + 1:])
            return 0, ""
        self.wait(READ_S)
        now = time.monotonic()
        if self.dark_at is not None and now >= self.dark_at:
            self.lit = False
        if self.move and now >= self.move[0]:
            self.hw, self.move = self.move[1], None
        return 0, (f"  mScreenState={'ON' if self.lit else 'OFF'}\n"
                   f"    mResumedActivity: ActivityRecord{{1 u0 {livingtv.PLAYER} t1}}\n"
                   f"      inputId: {livingtv.SERVICE}{self.hw}\n")


def _row(room: str, press: str, ms: list[float]) -> dict:
    ms = sorted(ms)
    return {"room": room, "press": press, "n": len(ms), "median": round(statistics.median(ms)),
            "p90": round(ms[min(len(ms) - 1, int(len(ms) * 0.9))])}


@contextlib.contextmanager
def pretend_living_tv(tv: TimedTv, scale: float = 1.0):
    """The real homectl/livingtv.py with only the TV swapped for `tv`, and
    its clock and waits shrunk by `scale`. Nothing leaves this machine."""
    with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
        for name, value in (
                ("_faked", lambda: False), ("paired", lambda: True), ("_run", tv.run),
                ("_on_network", lambda timeout=1.0: True), ("_follow", lambda: False),
                ("wake_packet", lambda: False), ("_learn_mac", lambda: None),
                ("STORE", Path(d) / "firetv.json"), ("LINK_LOG", Path(d) / "tvlink.jsonl"),
                ("_clock", lambda: time.monotonic() / scale)):
            stack.enter_context(patch.object(livingtv, name, value))
        stack.enter_context(patch.object(livingtv._FAST, "send", tv.key))
        stack.enter_context(patch.object(livingtv._FAST, "warm", lambda: None))
        stack.enter_context(patch.object(livingtv.time, "sleep", lambda s: _sleep(s * scale)))
        yield


@contextlib.contextmanager
def phone_off(scale: float = 1.0):
    """The Off the phone sends (server._living_tv_action), and a check that
    waits for its end. The P3 pause it sends after is not sent."""
    import server
    watch = server.TVWATCH["living"]

    def press() -> dict:
        return server._living_tv_action({"action": "off"})

    def settled() -> dict:
        deadline = time.monotonic() + 60
        while watch.seen().get("busy") and time.monotonic() < deadline:
            _sleep(0.01)
        return watch.seen()

    def ended(got: dict) -> bool:
        """True when the Off ended with the TV dark, as the phone sees it."""
        seen = settled()
        return got.get("ok") is not False and seen.get("on") is False and seen.get("off") != "failed"

    def press_input() -> dict:
        return server._living_tv_action({"action": "input", "value": "HDMI_2"})

    def landed(got: dict) -> bool:
        """True when the input press ended on HDMI 2, as the phone sees it."""
        seen = settled()
        return (got.get("ok") is not False and seen.get("input") == "HDMI_2"
                and not seen.get("input_failed"))

    with patch.object(server, "_living_actions", lambda *a, **k: {"ok": True}), \
            patch.object(server, "LIVING_ANSWER_WITHIN", server.LIVING_ANSWER_WITHIN * scale):
        yield press, ended, press_input, landed


def probe(runs: int = 20, scale: float = 1.0, seed: int = 9) -> list[dict]:
    """Time each covered press `runs` times. Answers one row per press, and
    each row also carries `ok`: how many runs the press worked. `tv:off` is
    the TV's own work; `tv:off phone` is the answer the phone gets, and its
    `ok` counts runs that ended dark on the live picture."""
    tv = TimedTv(random.Random(seed), scale)
    rows = []
    with pretend_living_tv(tv, scale), phone_off(scale) as (press, ended, press_input, landed):
        for name, act, good in (
                ("tv:off", livingtv.off,
                 lambda got: got.get("ok") is not False and got.get("on") is False),
                ("tv:input", lambda: livingtv.switch("pc"),
                 lambda got: got.get("ok") is not False and got.get("input") == "HDMI_2"),
                ("tv:off phone", press, ended),
                ("tv:input phone", press_input, landed)):
            ms, ok = [], 0
            for _ in range(runs):
                tv.reset()
                livingtv._write({"off_at": None, "dark": False})
                t0 = time.perf_counter()
                got = act()
                ms.append((time.perf_counter() - t0) * 1000 / scale)
                ok += bool(good(got))
            rows.append({**_row("living", name, ms), "ok": ok})
    return rows


MEDIA = Path(__file__).resolve().parent / "speed_probe_media.mjs"


def probe_media(runs: int = 20) -> list[dict]:
    """The video keys, one row each, from tools/speed_probe_media.mjs.
    Each row also names the `want` the press waited for (None: the flat
    0.35 s beat). No node, no rows."""
    node = shutil.which("node")
    if not node:
        return []
    out = subprocess.run([node, str(MEDIA), str(runs)], capture_output=True, text=True,
                         timeout=60 + runs * 10, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = probe(a.runs) + probe_media(a.runs)
    if a.json:
        print(json.dumps(rows, indent=1))
        return 0
    print(f"{'room':8} {'press':20} {'n':>4} {'typical ms':>11} {'slowest tenth':>14} {'said ok':>8}")
    for r in rows:
        print(f"{r['room']:8} {r['press']:20} {r['n']:>4} {r['median']:>11} {r['p90']:>14} {r['ok']:>8}")
    print("not covered yet: the bedroom's Home and launch (SP-03)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
