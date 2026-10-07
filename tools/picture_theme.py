#!/usr/bin/env python3
"""Turn a picture Chris likes into a theme for the TV.

Chris, 2026-10-05: he finds a picture (Pinterest), hands it over, and it
becomes the backdrop of the TV, alive. A picture from there is the wrong
shape (tall) and too small, so the steps are:

    .venv/bin/python tools/picture_theme.py widen PICTURE seaside-kitchen
        Sends the picture to Google's image model, which paints the same
        scene wider, to 16:9. Writes, in design/screensavers/pictures/:
          seaside-kitchen-source.*   the picture as it came
          seaside-kitchen.jpg        3840x2160, the backdrop
          seaside-kitchen-soft.jpg   small and blurred, the glass of the cards
        --more "..." adds a sentence on what belongs at the sides.
        Costs about 25 cents on GEMINI_API_KEY (.env). Look at the result:
        run it again when the model changed the middle or drew something odd.

    .venv/bin/python tools/picture_theme.py clean PICTURE under-the-sky --turn left
        For a picture that is a poster: wide already (or wide once turned),
        with words printed on it. The image model paints the same picture
        sharp and without the words, and the theme sets the clock where the
        words were. Writes the same three files, for the same 25 cents.
        --turn left or right turns a picture that lies on its side first.

    Then write design/screensavers/NN-seaside-kitchen.html by hand from
    73-seaside-kitchen.html: measure where the picture shows the open air
    (`outside`), water and a sunbeam. Add the theme to themes.js.

    .venv/bin/python tools/picture_theme.py mask 73-seaside-kitchen
        Reads the `outside` places from the theme page and finds the sky and
        the sea inside them by colour, so rain and fog fall behind a plant
        or a window frame and not over it. Writes seaside-kitchen-outside.png.
        Free.

    .venv/bin/python tools/picture_theme.py read 74-cloud-door
        Reads the backdrop and writes two lines into the theme page: `map`
        (how bright and how busy each part of the picture is, so the words
        go where it is calm and take ink that reads there) and `ink` (a
        dark colour taken from the picture). Free.

    .venv/bin/python tools/picture_theme.py video CLIP 74-cloud-door
        Takes a clip of the picture moving (Chris makes it in his Gemini
        account from NAME.jpg: locked camera, 16:9, the last frame like the
        first) and writes pictures/cloud-door.mp4 the way a TV wants it:
        1920x1080, no sound, ready to start before it has all arrived. Then
        add `video: 'pictures/cloud-door.mp4'` to the theme page. Free.

    .venv/bin/python tools/picture_theme.py scene PICTURE city-harbour --ask-file ASK.txt
        For a new place in the world of a picture Chris likes (the living
        cities, city.js). The image model gets the picture as the style to
        copy and ASK.txt as what to paint, and paints a new 16:9 backdrop.
        Writes city-harbour.jpg and its soft copy. About 25 cents.

    .venv/bin/python tools/picture_theme.py thumb 73-seaside-kitchen
        Takes the screenshot and makes the tile the phone shows. Free.

Nothing here touches a TV or the room.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THEMES = ROOT / "design" / "screensavers"
PICTURES = THEMES / "pictures"
MODEL = "gemini-3-pro-image"
WIDEN = ("Extend this picture to the left and to the right so it becomes a wide 16:9 landscape "
         "picture of the same place. Keep everything that is in the picture now exactly as it is, "
         "in the same style, colours, light and brushwork, and keep it in the centre as the main "
         "subject. Continue the scene on both sides in the same style. {more} "
         "No people, no text, no watermark, no border.")
CLEAN = ("This is a small, soft copy of a photograph with words printed over it. Paint the same "
         "photograph again as a sharp wide 16:9 picture: everything in the same place, the same "
         "colours and light, with fine natural detail. Take away every word, number, line and mark "
         "printed over the picture, and fill those places with what lies behind them. {more} "
         "No text, no watermark, no border.")
TURN = {"left": "transpose=2", "right": "transpose=1"}
MASK_W, MASK_H = 960, 540      # the size picture.js draws the weather at


def key() -> str:
    """GEMINI_API_KEY from the environment, else from .env."""
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip("'\"")
    sys.exit("GEMINI_API_KEY is not in the environment or in .env")


def ffmpeg(*args: str, data: bytes | None = None) -> bytes:
    got = subprocess.run(["ffmpeg", "-v", "error", "-y", *args], input=data, capture_output=True)
    if got.returncode:
        sys.exit("ffmpeg: " + got.stderr.decode()[-400:])
    return got.stdout


def paint(args, ask: str, smooth: str = "", quality: str = "3", keep: bool = True) -> None:
    """Send the picture and what to do with it to the image model; write the backdrop and its soft copy."""
    from google import genai
    from google.genai import types

    src = Path(args.picture)
    PICTURES.mkdir(exist_ok=True)
    if keep:
        shutil.copyfile(src, PICTURES / f"{args.slug}-source{src.suffix.lower()}")
    turn = ["-vf", TURN[args.turn]] if getattr(args, "turn", None) else []
    png = ffmpeg("-i", str(src), *turn, "-f", "image2pipe", "-vcodec", "png", "-")
    client = genai.Client(api_key=key())      # held in a name: a client nobody holds closes before it sends
    got = client.models.generate_content(
        model=MODEL,
        contents=[types.Part.from_bytes(data=png, mime_type="image/png"), ask.replace("{more}", getattr(args, "more", ""))],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="16:9", image_size="4K")))
    wide = next((p.inline_data.data for p in got.candidates[0].content.parts if p.inline_data), None)
    if not wide:
        sys.exit(f"The model sent no picture ({got.candidates[0].finish_reason}).")
    out = PICTURES / f"{args.slug}.jpg"
    # The model's 16:9 is a little wider than a TV's: trim to the exact shape.
    ffmpeg("-i", "-", "-vf", "crop='min(iw,ih*16/9)':'min(ih,iw*9/16)',scale=3840:2160:flags=lanczos" + smooth,
           "-q:v", quality, str(out), data=wide)
    ffmpeg("-i", str(out), "-vf", "scale=384:216,gblur=sigma=5", "-q:v", "4", str(PICTURES / f"{args.slug}-soft.jpg"))
    print(f"wrote {out.relative_to(ROOT)} and its soft copy. Look at it before building on it.")


def widen(args) -> None:
    paint(args, WIDEN)


def clean(args) -> None:
    # A poster saved from Pinterest is heavily compressed, and the model
    # paints the blotches of that back in: they show in a plain sky on a big
    # screen. Smooth what is nearly flat and leave the edges, then add a
    # little grain so the smooth sky does not show bands.
    paint(args, CLEAN, ",bilateral=sigmaS=14:sigmaR=0.035,noise=alls=4:allf=u", quality="2")


def scene(args) -> None:
    # The picture is only the style here, so it is not kept beside each
    # backdrop: one copy of it is enough (pictures/city-source.*).
    paint(args, Path(args.ask_file).read_text().strip(), quality="2", keep=False)


def page(theme: str) -> tuple[Path, str]:
    html = THEMES / f"{theme}.html"
    if not html.is_file():
        sys.exit(f"No theme page {html.relative_to(ROOT)}")
    return html, re.sub(r"^\d\d-", "", theme)


def mask(args) -> None:
    import numpy as np

    html, slug = page(args.theme)
    found = re.search(r"outside:\s*(\[.*?\n\s*\]),", html.read_text(), re.S)
    if not found:
        sys.exit("The theme page lists no `outside` places.")
    num = r"\s*(\d*\.?\d+)\s*"
    places = [tuple(map(float, m)) for m in re.findall(rf"\[{num},{num},{num},{num}\]", found.group(1))]
    raw = ffmpeg("-i", str(PICTURES / f"{slug}.jpg"), "-vf", f"scale={MASK_W}:{MASK_H}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    a = np.frombuffer(raw, np.uint8).reshape(MASK_H, MASK_W, 3).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # Inside a pane, what is not a thing in front of it is open air: a leaf
    # is green, a shelf, a pot or a flower is warm and strong, a shadow is
    # dark. Sky, sea and cloud are what is left (a cloud in the sun is a warm
    # white, so "blue" alone loses the clouds).
    air = ~((g > b + 14) & (g > r + 4)) & (r - b < 50) & (r + g + b > 300)
    inside = np.zeros((MASK_H, MASK_W), bool)
    for x0, y0, x1, y1 in places:
        inside[round(y0 * MASK_H):round(y1 * MASK_H), round(x0 * MASK_W):round(x1 * MASK_W)] = True

    def soften(m):                 # the mean of each pixel and its eight neighbours
        p = np.pad(m.astype(np.float32), 1, mode="edge")
        return sum(p[y:y + MASK_H, x:x + MASK_W] for y in range(3) for x in range(3)) / 9

    m = soften(soften(air & inside) > .5)          # drop lone specks, then feather the edge
    rgba = np.dstack([np.full((MASK_H, MASK_W, 3), 255, np.uint8), (m * 255).astype(np.uint8)])
    out = PICTURES / f"{slug}-outside.png"
    ffmpeg("-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{MASK_W}x{MASK_H}", "-i", "-", str(out), data=rgba.tobytes())
    print(f"wrote {out.relative_to(ROOT)}: {m.mean() * 100:.0f}% of the picture is open air")


def measure(picture: Path) -> tuple[str, str]:
    """The map and the ink of a backdrop (picture.js says what they are for)."""
    import colorsys
    import numpy as np

    raw = ffmpeg("-i", str(picture), "-vf", "scale=320:180", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    a = np.frombuffer(raw, np.uint8).reshape(180, 320, 3).astype(float)
    grey = a @ np.array([.2126, .7152, .0722])
    cells = grey.reshape(18, 10, 32, 10).transpose(0, 2, 1, 3).reshape(576, 100)     # 32 by 18 cells of 10 by 10
    lum = np.clip(cells.mean(1), 0, 255).round().astype(int)
    busy = np.clip(cells.std(1) * 4, 0, 255).round().astype(int)                     # 64 of 255 is a strong edge
    # The ink: the colour the picture has most of, made dark. Each pixel
    # votes for its hue with the strength of its colour.
    hi, lo = a.max(2), a.min(2)
    strong = np.where(hi > 0, (hi - lo) / np.maximum(hi, 1), 0) * (hi / 255)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    hue = np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)
    angle = np.arctan2((np.sin(hue) * strong).sum(), (np.cos(hue) * strong).sum()) % (2 * np.pi)
    ink = colorsys.hls_to_rgb(angle / (2 * np.pi), .17, min(.75, .25 + strong.mean() * 1.6))
    return ("".join(f"{v:02x}" for v in [*lum, *busy]), "#" + "".join(f"{round(v * 255):02x}" for v in ink))


def read(args) -> None:
    html, slug = page(args.theme)
    hexmap, ink = measure(PICTURES / f"{slug}.jpg")
    text = re.sub(r"\n  (map|ink): '[^']*',", "", html.read_text())
    found = re.search(r"\n  image: '[^']*',", text)
    if not found:
        sys.exit("The theme page has no `image:` line to write under.")
    html.write_text(text[:found.end()] + f"\n  map: '{hexmap}',\n  ink: '{ink}'," + text[found.end():])
    print(f"wrote map and ink ({ink}) into {html.relative_to(ROOT)}")


def video(args) -> None:
    _, slug = page(args.theme)
    out = PICTURES / f"{slug}.mp4"
    # A clip from the Gemini app is 1280x720 with a sound track. A sharp
    # resize and a touch of sharpening hold up better on a big screen than
    # the browser's own stretch.
    ffmpeg("-i", args.clip, "-an", "-vf", "scale=1920:1080:flags=lanczos,unsharp=5:5:0.5:5:5:0.0",
           "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p", "-g", "48",
           "-movflags", "+faststart", str(out))
    print(f"wrote {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB). "
          f"Add video: 'pictures/{slug}.mp4' to {args.theme}.html")


def thumb(args) -> None:
    page(args.theme)
    subprocess.run(["./shot.sh", f"{args.theme}.html", "6", "&hour=12&quiet"], cwd=THEMES, check=True)
    subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "60", "-z", "180", "320",
                    f"shots/{args.theme}.jpg", "--out", f"thumbs/{args.theme}.jpg"],
                   cwd=THEMES, check=True, capture_output=True)
    print(f"wrote design/screensavers/thumbs/{args.theme}.jpg")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("widen", help="paint the picture wider, to 16:9 (about 25 cents)")
    w.add_argument("picture")
    w.add_argument("slug", help="the theme's name in the file names, e.g. seaside-kitchen")
    w.add_argument("--more", default="", help="a sentence on what belongs at the sides")
    w.set_defaults(run=widen)
    c = sub.add_parser("clean", help="paint a wide poster sharp and without its words (about 25 cents)")
    c.add_argument("picture")
    c.add_argument("slug", help="the theme's name in the file names, e.g. under-the-sky")
    c.add_argument("--turn", choices=sorted(TURN), help="turn a picture that lies on its side first")
    c.add_argument("--more", default="", help="a sentence on what to keep or leave out")
    c.set_defaults(run=clean)
    n = sub.add_parser("scene", help="paint a new place in the style of a picture (about 25 cents)")
    n.add_argument("picture", help="the picture whose style and world to copy")
    n.add_argument("slug", help="the backdrop's name in the file names, e.g. city-harbour")
    n.add_argument("--ask-file", required=True, help="a text file that says what to paint")
    n.set_defaults(run=scene)
    m = sub.add_parser("mask", help="find the sky and the sea inside the theme's `outside` places")
    m.add_argument("theme", help="e.g. 73-seaside-kitchen")
    m.set_defaults(run=mask)
    r = sub.add_parser("read", help="write the picture's map and ink into the theme page")
    r.add_argument("theme", help="e.g. 74-cloud-door")
    r.set_defaults(run=read)
    v = sub.add_parser("video", help="make a clip of the picture moving ready for a TV")
    v.add_argument("clip")
    v.add_argument("theme", help="e.g. 74-cloud-door")
    v.set_defaults(run=video)
    t = sub.add_parser("thumb", help="take the screenshot and make the phone's tile")
    t.add_argument("theme")
    t.set_defaults(run=thumb)
    args = ap.parse_args()
    if getattr(args, "slug", None) and not re.fullmatch(r"[a-z0-9-]{1,50}", args.slug):
        sys.exit("A slug is lower case letters, digits and dashes.")
    args.run(args)


if __name__ == "__main__":
    main()
