"""Video sync in the living room, end to end on this laptop, with pretend lights.

The phone's calls reach the Mini's real routes (server.py, in the dev
profile), the Mini's real video sync tells a real living room PC server
(livingroom/server.mjs, through tools/videosync_p3.mjs) over the real
gateway, that server's real Chrome reads a film in a world of its own, and
a pretend light sync helper writes down every packet the strip would get.
The living room TV is the dev profile's pretend one, and every light is
pretend. Nothing here reaches the P3, a TV or a strip.

    .venv/bin/python tools/videosync_living.py

It needs node 22 or later and Google Chrome, and port 18140 free on this
Mac (the gateway only talks to a PC on that port). It checks, in order:

1. The living room remote offers the switch (the PC says it can).
2. On, with a film playing, the strip wears the film: red at the top of
   the wall, blue at the bottom, and the strip was never turned on by it.
3. A light show the Mini plays keeps the strip: the PC stops first.
4. The show ends and the strip copies the film again.
5. A TV that is off gets nothing.
6. A film that locks its picture: the phone says so.
7. Off: the stop packet goes out before the phone gets its answer.
"""
from __future__ import annotations

import json
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import support  # noqa: E402,F401  dev profile before anything else
import server  # noqa: E402
from homectl import config, lgtv, livingroom_gateway as gw, videosync, wallshow  # noqa: E402

LIVING = config.LIVING_ROOM
PORT = 18152
failed: list[str] = []


def ok(good: bool, what: str, extra: object = "") -> bool:
    print(("  ok   " if good else "  FAIL ") + what + (f"  ({extra})" if extra not in ("", None) else ""))
    if not good:
        failed.append(what)
    return good


def until(test, seconds: float = 12.0, every: float = 0.1):
    end = time.time() + seconds
    while time.time() < end:
        got = test()
        if got:
            return got
        time.sleep(every)
    return test()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-videosync-"))
    key = secrets.token_hex(32)
    (tmp / "gateway.json").write_text(json.dumps({"target": "http://127.0.0.1:18140", "key": key}))
    gw.CONFIG = tmp / "gateway.json"
    videosync.FILE = tmp / "videosync.json"
    wallshow.SAVED_FILE = tmp / "wallshow.json"
    wallshow.SPEED_FILE = tmp / "wallshow_speed.json"

    pc = subprocess.Popen(["node", str(ROOT / "tools" / "videosync_p3.mjs"), "--key", key],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    events: list[tuple[float, dict]] = []

    def read() -> None:
        for line in pc.stdout:
            try:
                events.append((time.time(), json.loads(line)))
            except ValueError:
                print("  pc: " + line.rstrip())
    threading.Thread(target=read, daemon=True).start()

    def tell(word: str) -> None:
        pc.stdin.write(word + "\n")
        pc.stdin.flush()
        until(lambda: any(e.get("done") == word or e.get("failed") == word for _, e in events), 20)

    def packets(kind: str, since: float = 0.0) -> list[dict]:
        return [e for t, e in events if t >= since and e.get("packet") == kind]

    server.TOKEN = secrets.token_urlsafe(18)
    room = server.QuietHTTPServer(("127.0.0.1", PORT), server.Handler)
    threading.Thread(target=room.serve_forever, daemon=True).start()

    def call(path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            f"http://127.0.0.1:{PORT}{path}", data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "X-Jarvis-Remote": "1",
                     "Authorization": "Bearer " + server.TOKEN})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    try:
        if not until(lambda: any(e.get("ready") for _, e in events), 40):
            print("The pretend PC did not start:", events[-3:])
            return 2
        print("1. The living room remote offers the switch")
        status = call("/living-room/api/status")
        ok("videosync" in (status.get("features") or []), "the PC's status names videosync, so the Lights tab shows the switch")

        print("2. On, with a film playing, the strip wears the film")
        tell("film")
        began = time.time()
        got = call("/videosync", {"room": LIVING, "on": True})
        ok(got.get("on") is True, "the phone's switch is on")
        frames = until(lambda: len(packets("frame", began)) >= 10 and packets("frame", began), 15)
        ok(bool(frames), "the strip gets frames", f"{len(packets('frame', began))} frames")
        if frames:
            cols = frames[-1]["colours"]
            top, bottom = cols[3:8], cols[10:15]
            ok(all(c[0] > 150 and c[2] < 60 for c in top), "the top of the wall is red, as the top of the film", top[0])
            ok(all(c[2] > 150 and c[0] < 60 for c in bottom), "the bottom is blue", bottom[0])
        ok(not packets("turn", began), "the film never turned the strip on")
        state = until(lambda: call("/videosync?room=living%20room").get("state") == "playing", 6)
        ok(bool(state), "the phone hears that a film is copied")

        print("3. A light show the Mini plays keeps the strip")
        show_at = time.time()
        wallshow.start("ocean", room=LIVING)
        stopped = until(lambda: packets("stop", show_at), 5)
        ok(bool(stopped), "the PC stopped its stream")
        time.sleep(1.5)
        quiet = time.time()
        time.sleep(1.5)
        ok(not packets("frame", quiet), "no frame while the show plays")
        ok(call("/videosync?room=living%20room").get("note") == "A light show has the strip.", "the phone says why")

        print("4. The show ends and the strip copies the film again")
        wallshow.stop(LIVING)
        wallshow.wait(LIVING)
        after = time.time()
        ok(bool(until(lambda: len(packets("frame", after)) >= 5, 8)), "frames again")

        print("5. A TV that is off gets nothing")
        lgtv._FAKE["on"] = False
        videosync._seen.clear()
        off_at = time.time()
        ok(bool(until(lambda: packets("stop", off_at), 6)), "the stream stops")
        time.sleep(1.0)
        dark = time.time()
        time.sleep(2.0)
        ok(not packets("frame", dark), "no frame to a TV nobody sees")
        lgtv._FAKE["on"] = True
        videosync._seen.clear()
        back = time.time()
        ok(bool(until(lambda: packets("frame", back), 8)), "the TV comes back and so does the strip")

        print("6. A film that locks its picture")
        tell("lock")
        note = until(lambda: call("/videosync?room=living%20room").get("note"), 8)
        ok(note == "This app locks its picture, so the strip can't copy it.", "the phone says the strip can't copy it", note)

        print("7. Off hands the strip back before the phone has its answer")
        tell("film")
        until(lambda: call("/videosync?room=living%20room").get("state") == "playing", 8)
        until(lambda: packets("frame", time.time() - 0.5), 8)
        off = time.time()
        call("/videosync", {"room": LIVING, "on": False})
        answered = time.time()
        stops = until(lambda: packets("stop", off), 2)
        ok(bool(stops) and stops[0]["at"] <= answered, "the stop packet went out first",
           f"{(answered - stops[0]['at']) * 1000:.0f} ms before the answer" if stops else "no stop")
        time.sleep(1.5)
        ok(not packets("frame", answered + 0.3), "nothing after it")
    finally:
        try:
            pc.stdin.write("quit\n")
            pc.stdin.flush()
            pc.wait(10)
        except Exception:
            pc.kill()
        room.shutdown()
        wallshow.stop(LIVING)
    print()
    print("All good." if not failed else f"{len(failed)} failed: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
