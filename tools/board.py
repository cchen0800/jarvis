#!/usr/bin/env python3
"""A Pinterest board becomes themes for the TV.

Chris, 2026-10-05: he pins a picture, and the TV has a new theme made from
it, with no chat in between. This tool does every step tools/picture_theme.py
does by hand, for one picture or for each new pin on a board:

    .venv/bin/python tools/board.py pins BOARD
        Lists the pins on a public board, newest first, and says which ones
        are themes already. BOARD is the board's address, for example
        https://www.pinterest.com/NAME/BOARD-NAME/. Free.

    .venv/bin/python tools/board.py run [BOARD] [--max 2]
        Makes a theme from each pin that is not one yet, oldest first, at
        most --max of them (2 unless given, so one run cannot spend much).
        The board's address is kept in var/board.json after the first run.

    .venv/bin/python tools/board.py make PICTURE
        Makes a theme from one picture: a file, or the address of one.

    .venv/bin/python tools/board.py clip 76-some-theme
        Makes the loop of video for a theme that has none yet.

    .venv/bin/python tools/board.py prompt 76-some-theme
        Prints the words the video model gets for a theme, to make the clip
        by hand in another tool. Free.

What `make` does, and what each step costs:
  1. A model looks at the picture: a name, one sentence about it, whether
     words are printed on it, whether it lies on its side, and what in it
     should move. (Google gemini-flash-latest, well under a cent.)
  2. The picture becomes a wide, sharp backdrop. A tall one is painted
     wider; one with words is painted without them; a small one is painted
     sharp. (Google gemini-3-pro-image, about 25 cents.) A picture that is
     wide, large and clean already is only resized, free.
  3. The model looks at the backdrop: where its subject is, and whether it
     is all open air (rain and fog fall across the whole of such a picture).
  4. The loop of video. fal.ai's Veo 3.1 Fast gets the backdrop as the
     first frame and as the last frame, so the clip ends where it began and
     loops with no jump. 8 seconds at 1080p with no sound: 80 cents.
     FAL_VIDEO_MODEL in .env names another model. Without FAL_KEY in .env
     this step is left out and the theme is a still picture that breathes.
  5. The theme page, its line in themes.js, its screenshot and the phone's
     tile. The layout is 'auto': picture.js chooses the look and the places
     that suit the picture.

So one pin costs about 1 dollar and 5 cents with video, 25 cents without.
The themes land in design/screensavers/, beside the ones made by hand.
Nothing here touches a TV or the room: a theme reaches a TV with a push.

A theme's id starts with two digits, so there is room for themes up to 99.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import picture_theme as pt  # noqa: E402

ROOT = pt.ROOT
THEMES = pt.THEMES
PICTURES = pt.PICTURES
STATE = ROOT / "var" / "board.json"
LOOK_MODEL = "gemini-flash-latest"
FAL_MODEL = "fal-ai/veo3.1/fast/first-last-frame-to-video"
FAL_QUEUE = "https://queue.fal.run/"
FAL_WAIT_S = 900
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")

FIRST_LOOK = """Look at this picture. It will become the backdrop of a TV. Answer in JSON with these keys:
"name": two or three plain words that name the picture, like "Cloud door" or "Seaside kitchen". No quotes inside.
"pitch": one plain sentence, at most 30 words, that says what the picture shows.
"words": true if words, numbers, a logo or a watermark are printed over the picture, else false.
"turn": "left" if the picture lies on its side and must be turned counter-clockwise to stand upright, "right" if it must be turned clockwise, else "none".
"motion": one sentence that names the two or three things in this picture that would move in a slow, calm loop of video, and how. Example: "The cloud billows slowly upward and the water ripples." Name only things that are in the picture."""

SECOND_LOOK = """Look at this wide picture. Answer in JSON with these keys:
"focus": [x, y], the centre of the main subject of the picture, each a number from 0 to 1 (x from the left edge, y from the top edge).
"open_air": true if the whole picture is outdoors under the open sky, with no walls, windows or roof in it, else false."""

MOTION_RULES = (" The camera is locked off and does not move, zoom or shake. Nothing new comes into the picture and "
                "nothing leaves it. No people, no text. The motion is slow, calm and natural. The last frame is "
                "the same as the first frame, so the clip loops.")

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>{name}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="frame.css">
<link rel="stylesheet" href="picture.css">
</head><body>
<script src="frame.js" data-id="{id}" data-name="{name}"></script>
<script src="picture.js"></script>
<script>
// {pitch}
// Made by tools/board.py on {day}{source}. The layout is chosen for the
// picture (picture.js, 'auto'). What should move in its loop of video:
// motion: {motion}
Picture({{
  image: 'pictures/{slug}.jpg',
  map: '{map}',
  ink: '{ink}',
  soft: 'pictures/{slug}-soft.jpg',{video}
  focus: [{fx}, {fy}],{air}
  layout: 'auto',
}});
</script>
</body></html>
"""


def env(name: str) -> str:
    """One value from the environment, else from .env, else ''. .env is read
    line by line and never run: some of its values hold spaces."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in (ROOT / ".env").read_text().splitlines():
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""


def fetch(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 60) -> bytes:
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"{url.split('?')[0]} answered {e.code}: {e.read()[:300].decode(errors='replace')}")


# ------------------------------------------------------------------ the board
def feed(board: str) -> str:
    """The address of a board's feed. Pinterest gives every public board one."""
    m = re.match(r"^(?:https?://)?(?:[a-z]+\.)?pinterest\.[a-z.]+/([A-Za-z0-9_-]+)/([A-Za-z0-9_%-]+)/?(?:\.rss)?$", board.strip())
    if not m:
        sys.exit("A board's address looks like https://www.pinterest.com/NAME/BOARD-NAME/")
    return f"https://www.pinterest.com/{m.group(1)}/{m.group(2).removesuffix('.rss')}.rss"


def pins(board: str) -> list[dict]:
    """The board's pins, newest first: [{id, link, image, title}]. `image`
    is the picture at its full size."""
    out = []
    for item in ET.fromstring(fetch(feed(board))).iter("item"):
        link = item.findtext("link") or ""
        pin = re.search(r"/pin/(\d+)", link)
        img = re.search(r'src="(https://i\.pinimg\.com/)\d+x(/[0-9a-f/]+\.(?:jpg|png|webp))"', item.findtext("description") or "")
        if pin and img:
            out.append({"id": pin.group(1), "link": link, "image": img.group(1) + "originals" + img.group(2),
                        "small": img.group(1) + "736x" + img.group(2), "title": (item.findtext("title") or "").strip()[:120]})
    return out


def state() -> dict:
    try:
        row = json.loads(STATE.read_text())
        if isinstance(row, dict):
            return {"board": row.get("board") or "", "made": dict(row.get("made") or {})}
    except (OSError, ValueError):
        pass
    return {"board": "", "made": {}}


def keep(row: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(row, indent=1))
    tmp.replace(STATE)


# ------------------------------------------------------------------ the looks
def look(picture: bytes, ask: str) -> dict:
    """What the model says about a picture, as the JSON it was asked for."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=pt.key())
    got = client.models.generate_content(
        model=LOOK_MODEL,
        contents=[types.Part.from_bytes(data=picture, mime_type="image/jpeg"), ask],
        config=types.GenerateContentConfig(response_mime_type="application/json"))
    try:
        row = json.loads(got.text)
    except (TypeError, ValueError):
        sys.exit(f"The model did not answer in JSON: {str(got.text)[:200]}")
    return row if isinstance(row, dict) else {}


def small(path: Path, wide: int = 1024) -> bytes:
    """The picture as a small JPEG, which is all a look needs."""
    return pt.ffmpeg("-i", str(path), "-vf", f"scale='min({wide},iw)':-2", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "4", "-")


def size(path: Path) -> tuple[int, int]:
    got = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    w, h = (int(v) for v in got.stdout.strip().split(",")[:2])
    return w, h


# ------------------------------------------------------------------ the video
def fal_clip(frame: bytes, prompt: str, sleep=time.sleep) -> bytes:
    """A loop of video from fal.ai: the backdrop is the first frame and the
    last frame. Returns the clip as it comes (pt.video makes it ready)."""
    key = env("FAL_KEY")
    if not key:
        sys.exit("FAL_KEY is not in .env")
    model = env("FAL_VIDEO_MODEL") or FAL_MODEL
    picture = "data:image/jpeg;base64," + base64.b64encode(frame).decode()
    auth = {"Authorization": "Key " + key}
    body = {"prompt": prompt, "first_frame_url": picture, "last_frame_url": picture, "aspect_ratio": "16:9",
            "duration": "8s", "resolution": "1080p", "generate_audio": False}
    job = json.loads(fetch(FAL_QUEUE + model, json.dumps(body).encode(), {**auth, "Content-Type": "application/json"}, timeout=120))
    if not job.get("status_url") or not job.get("response_url"):
        sys.exit(f"fal.ai did not take the job: {str(job)[:300]}")
    print(f"  fal.ai took the job ({model}). A clip takes a few minutes.", flush=True)
    end = time.monotonic() + FAL_WAIT_S
    while True:
        status = json.loads(fetch(job["status_url"], headers=auth)).get("status")
        if status == "COMPLETED":
            break
        if status not in ("IN_QUEUE", "IN_PROGRESS"):
            sys.exit(f"fal.ai says the job is {status}")
        if time.monotonic() > end:
            sys.exit(f"fal.ai did not finish in {FAL_WAIT_S // 60} minutes. The job is {job.get('request_id')}.")
        sleep(6)
    done = json.loads(fetch(job["response_url"], headers=auth))
    url = (done.get("video") or {}).get("url")
    if not url:
        sys.exit(f"fal.ai finished with no video: {str(done)[:300]}")
    return fetch(url, timeout=300)


def motion_of(theme: str) -> str:
    html, _ = pt.page(theme)
    found = re.search(r"^// motion: (.+)$", html.read_text(), re.M)
    return (found.group(1).strip() if found else "Clouds drift slowly and light shifts gently.") + MOTION_RULES


def clip(args) -> None:
    html, slug = pt.page(args.theme)
    frame = pt.ffmpeg("-i", str(PICTURES / f"{slug}.jpg"), "-vf", "scale=1920:1080", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "-")
    raw = PICTURES / f".{slug}-raw.mp4"
    raw.write_bytes(fal_clip(frame, motion_of(args.theme)))
    try:
        pt.video(SimpleNamespace(clip=str(raw), theme=args.theme))
    finally:
        raw.unlink(missing_ok=True)
    text = html.read_text()
    if "\n  video: " not in text:
        html.write_text(re.sub(r"(\n  soft: '[^']*',)", rf"\1\n  video: 'pictures/{slug}.mp4',", text, count=1))
    print(f"{args.theme} has its loop of video.")


def prompt(args) -> None:
    print(motion_of(args.theme))


# ------------------------------------------------------------------ one theme
def next_id(slug: str) -> str:
    taken = [int(p.name[:2]) for p in THEMES.glob("[0-9][0-9]-*.html")]
    n = max(taken, default=0) + 1
    if n > 99:
        sys.exit("There is room for themes up to 99, and 99 is taken.")
    return f"{n:02d}-{slug}"


def list_theme(row: dict) -> None:
    """Adds a theme to themes.js, the list both TVs and the phone read."""
    path = THEMES / "themes.js"
    text = path.read_text()
    a, b = text.index("["), text.rindex("]") + 1
    rows = [r for r in json.loads(text[a:b]) if r.get("id") != row["id"]] + [row]
    path.write_text(text[:a] + json.dumps(rows, indent=1, ensure_ascii=False) + text[b:])


def make(args, source: str = "") -> str:
    """One picture to one theme. Returns the theme's id."""
    src = Path(args.picture)
    if re.match(r"^https?://", args.picture):
        src = PICTURES / (".incoming" + (Path(args.picture.split("?")[0]).suffix.lower() or ".jpg"))
        PICTURES.mkdir(exist_ok=True)
        src.write_bytes(fetch(args.picture))
    if not src.is_file():
        sys.exit(f"No picture at {src}")

    print("1. looking at the picture", flush=True)
    first = look(small(src), FIRST_LOOK)
    name = re.sub(r"[^A-Za-z0-9 '-]", "", str(args.name or first.get("name") or "Pinned picture")).strip()[:40] or "Pinned picture"
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "pinned-picture"
    if (PICTURES / f"{slug}.jpg").exists():
        slug = f"{slug}-{int(time.time()) % 100000}"
    turn = first.get("turn") if first.get("turn") in pt.TURN else None
    words = bool(first.get("words"))
    w, h = size(src)
    if turn:
        w, h = h, w
    print(f"   {name}: {w}x{h}, words on it: {'yes' if words else 'no'}{', turned ' + turn if turn else ''}", flush=True)

    job = SimpleNamespace(picture=str(src), slug=slug, turn=turn, more="")
    if w / h >= 1.6 and not words and w >= 2400:
        print("2. wide, large and clean already: resized, not painted", flush=True)
        PICTURES.mkdir(exist_ok=True)
        (PICTURES / f"{slug}-source{src.suffix.lower()}").write_bytes(src.read_bytes())
        out = PICTURES / f"{slug}.jpg"
        vf = (pt.TURN[turn] + "," if turn else "") + "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)',scale=3840:2160:flags=lanczos"
        pt.ffmpeg("-i", str(src), "-vf", vf, "-q:v", "2", str(out))
        pt.ffmpeg("-i", str(out), "-vf", "scale=384:216,gblur=sigma=5", "-q:v", "4", str(PICTURES / f"{slug}-soft.jpg"))
    elif w / h >= 1.6:
        print("2. painting it sharp" + (" and without its words" if words else "") + " (about 25 cents)", flush=True)
        pt.clean(job)
    else:
        print("2. painting it wider" + (" and without its words" if words else "") + " (about 25 cents)", flush=True)
        job.more = "Take away every word, number and logo printed over the picture." if words else ""
        pt.widen(job)
    if src.name.startswith(".incoming"):
        src.unlink(missing_ok=True)

    print("3. looking at the backdrop", flush=True)
    backdrop = PICTURES / f"{slug}.jpg"
    second = look(small(backdrop), SECOND_LOOK)
    focus = second.get("focus") if isinstance(second.get("focus"), list) and len(second["focus"]) == 2 else [.5, .5]
    fx, fy = (min(1.0, max(0.0, float(v))) for v in focus)
    hexmap, ink = pt.measure(backdrop)

    theme = next_id(slug)
    pitch = re.sub(r"\s+", " ", str(first.get("pitch") or name)).strip()[:240]
    motion = re.sub(r"\s+", " ", str(first.get("motion") or "")).strip()[:300] or "Clouds drift slowly and light shifts gently."
    page = dict(id=theme, name=name, slug=slug, pitch=pitch, motion=motion, map=hexmap, ink=ink, fx=round(fx, 3), fy=round(fy, 3),
                day=datetime.date.today().isoformat(), source=f", from {source}" if source else "", video="",
                air="\n  outside: [[0, 0, 1, 1]],\n  veil: .6," if second.get("open_air") is True else "")
    (THEMES / f"{theme}.html").write_text(PAGE.format(**page))

    if args.video and env("FAL_KEY"):
        print("4. the loop of video, from fal.ai (about 80 cents)", flush=True)
        clip(SimpleNamespace(theme=theme))
    else:
        print("4. no loop of video: " + ("left out" if not args.video else "FAL_KEY is not in .env") + ". The picture breathes.", flush=True)

    print("5. the list, the screenshot and the phone's tile", flush=True)
    list_theme({"id": theme, "name": name, "group": "Pictures", "family": "picture", "pitch": pitch})
    pt.thumb(SimpleNamespace(theme=theme))
    print(f"made {theme}. Look at design/screensavers/shots/{theme}.jpg before it goes to a TV.")
    return theme


# ------------------------------------------------------------------ commands
def cmd_pins(args) -> None:
    row = state()
    board = args.board or row["board"]
    if not board:
        sys.exit("Give the board's address once: tools/board.py pins https://www.pinterest.com/NAME/BOARD-NAME/")
    for p in pins(board):
        print(f"{p['id']}  {row['made'].get(p['id'], 'not made yet'):28}  {p['title'][:60]}")


def cmd_run(args) -> None:
    row = state()
    board = args.board or row["board"]
    if not board:
        sys.exit("Give the board's address once: tools/board.py run https://www.pinterest.com/NAME/BOARD-NAME/")
    row["board"] = board
    fresh = [p for p in pins(board) if p["id"] not in row["made"]][::-1]
    if not fresh:
        keep(row)
        print("No new pins.")
        return
    print(f"{len(fresh)} new pins, making {min(len(fresh), args.max)}.")
    for p in fresh[:args.max]:
        row["made"][p["id"]] = make(SimpleNamespace(picture=p["image"], name="", video=args.video), source=p["link"])
        keep(row)


def cmd_make(args) -> None:
    make(args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pins", help="list the board's pins and which are themes already (free)")
    p.add_argument("board", nargs="?", default="")
    p.set_defaults(run=cmd_pins)
    r = sub.add_parser("run", help="make a theme from each new pin")
    r.add_argument("board", nargs="?", default="")
    r.add_argument("--max", type=int, default=2, help="how many pins one run may make (2)")
    r.add_argument("--no-video", dest="video", action="store_false", help="leave the loop of video out")
    r.set_defaults(run=cmd_run)
    m = sub.add_parser("make", help="make a theme from one picture (a file or an address)")
    m.add_argument("picture")
    m.add_argument("--name", default="", help="the theme's name, in place of the one the model gives")
    m.add_argument("--no-video", dest="video", action="store_false", help="leave the loop of video out")
    m.set_defaults(run=cmd_make)
    c = sub.add_parser("clip", help="make the loop of video for a theme, from fal.ai (about 80 cents)")
    c.add_argument("theme")
    c.set_defaults(run=clip)
    q = sub.add_parser("prompt", help="print the words the video model gets for a theme (free)")
    q.add_argument("theme")
    q.set_defaults(run=prompt)
    args = ap.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
