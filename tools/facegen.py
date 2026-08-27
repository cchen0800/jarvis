#!/usr/bin/env python3
"""Generate the face clip library with Fal, offline, once.

WHY A LIBRARY AND NOT PER-SENTENCE. Image-to-video takes tens of seconds to a
few minutes and bills per call, while Jarvis answers in about two seconds. A
clip per reply would mean a dead screen and a metered bill on every turn. So
the states are generated once, cached in var/face/, and web/os.html cross-fades
between them off the flags stage.py already exposes. The CSS orb stays the
floor underneath: it is what plays when a clip is missing, when the Mini is
cold, or for a state nobody generated.

    python3 tools/facegen.py seed              # build the seed still only
    python3 tools/facegen.py gen speaking      # one state
    python3 tools/facegen.py gen --all         # every state
    python3 tools/facegen.py gen --all --dry   # print the bill, call nothing
    python3 tools/facegen.py pack              # var/face -> web/face, web-sized

This is a dev-machine tool, not part of the server. It needs numpy and Pillow
(the system python3 has both) and never runs on the Mini.
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent.parent
OUT = HERE / "var" / "face"

# Kling v3 Pro image-to-video. $0.112/sec with audio off (0.168 with), 3-15s.
# The parameter is start_image_url, not image_url, and the aspect ratio is
# inferred from the seed rather than passed.
MODEL = "fal-ai/kling-video/v3/pro/image-to-video"
RATE_PER_SEC = 0.112

# ---------------------------------------------------------------------------
# the seed still
#
# Built here rather than screenshotted, for two reasons: the browser hands back
# a scaled capture, and the file Chris supplied is a different crop (a tall pill
# on a light ground) from the squircle the OS actually draws. This reproduces
# the CSS orb in os.css exactly, at full resolution, so the clips animate the
# shape that is really on screen.
# ---------------------------------------------------------------------------
CANVAS = "#090822"        # the ramp's own last stop: the orb's foot
SIZE = 1024               # 1:1, so Kling infers a square and the app can box it

# the fifteen stops, sampled off the supplied file. Same list as os.css.
RAMP = [
    (0.00, "#1782c6"), (0.07, "#1a8ed2"), (0.16, "#2c96d6"), (0.26, "#3f9ed9"),
    (0.35, "#6fa8d8"), (0.42, "#9db2d9"), (0.48, "#b9b8d8"), (0.55, "#ded3dc"),
    (0.61, "#f2e3e4"), (0.67, "#f7e6e5"), (0.74, "#f8dcd9"), (0.81, "#f6b9a6"),
    (0.88, "#f07a52"), (0.94, "#e64a22"), (1.00, "#cf3d19"),
]
ORB_W, ORB_H = 620, 702   # 0.883, the same proportion as the 452x512 in the app
SUPER_N = 4.2             # superellipse exponent: the squircle, not a stadium


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def build_seed(path: pathlib.Path) -> pathlib.Path:
    import numpy as np
    from PIL import Image, ImageFilter

    def superellipse(w, h, n):
        """|x|^n + |y|^n <= 1, antialiased by measuring the implicit function."""
        yy, xx = np.mgrid[0:h, 0:w]
        x = (xx - (w - 1) / 2) / ((w - 1) / 2)
        y = (yy - (h - 1) / 2) / ((h - 1) / 2)
        d = np.abs(x) ** n + np.abs(y) ** n
        # a ~1.5px feather, so the silhouette is diffuse the way the CSS 1.2px
        # blur makes it, instead of a hard cut
        return np.clip((1.0 - d) * (min(w, h) / 3.0), 0.0, 1.0)

    def place(w, h, scale=1.0):
        """The ramp inside the squircle, composed onto the FULL canvas.

        Both halves have to reach canvas size, and the colour is the half that
        is easy to get wrong. Blurring an alpha inside its own orb-sized
        rectangle leaves the blur non-zero where the rectangle ends, which
        paints a hard seam; composing at canvas size fixes that for the alpha.
        But the RGB has to span the canvas too, because the blurred alpha
        spreads OUTSIDE the orb and multiplies against whatever colour is
        there. Leave the colour black out there and the glow stops dead at the
        rectangle's edge, which is the same visible seam by another route. So
        the ramp is evaluated for every row of the canvas, clamped to its end
        stops above and below the orb.
        """
        w, h = int(w * scale), int(h * scale)
        x0, y0 = (SIZE - w) // 2, (SIZE - h) // 2

        t = np.clip((np.arange(SIZE) - y0) / max(1, h - 1), 0.0, 1.0)
        stops = np.array([q for q, _ in RAMP])
        cols = np.array([_rgb(c) for _, c in RAMP], dtype=float)
        col = np.empty((SIZE, 3))
        for ch in range(3):
            col[:, ch] = np.interp(t, stops, cols[:, ch])
        rgb = np.repeat(col[:, None, :], SIZE, axis=1)

        a = np.zeros((SIZE, SIZE))
        a[y0:y0 + h, x0:x0 + w] = superellipse(w, h, SUPER_N)
        return rgb, a

    def blur(a, radius):
        from PIL import Image as I
        return np.asarray(I.fromarray(np.uint8(a * 255)).filter(
            ImageFilter.GaussianBlur(radius)), dtype=float) / 255.0

    def screen(dst, rgb, a, gain):
        a = (a * gain)[..., None]
        return 255.0 - (255.0 - dst) * (255.0 - rgb * a) / 255.0

    # a soft window that is 1 across the middle and 0 at the border, so no
    # blurred layer can ever leave an edge against the canvas
    yy0, xx0 = np.mgrid[0:SIZE, 0:SIZE]
    edge = np.minimum.reduce([xx0, yy0, SIZE - 1 - xx0, SIZE - 1 - yy0]) / (SIZE * 0.08)
    window = np.clip(edge, 0.0, 1.0)

    base = np.zeros((SIZE, SIZE, 3), dtype=float) + np.array(_rgb(CANVAS), dtype=float)

    rgb, alpha = place(ORB_W, ORB_H)

    # glow: the same ramp, blurred wide and scaled out. The light around the
    # shape is always the light inside it.
    g_rgb, g_a = place(ORB_W, ORB_H, 1.08)
    base = screen(base, g_rgb, blur(g_a, 48) * window, 0.58)

    # haze: a tight blurred copy just outside the skin, so the silhouette does
    # not read as a vector cut-out
    h_rgb, h_a = place(ORB_W, ORB_H, 1.02)
    base = screen(base, h_rgb, blur(h_a, 20) * window, 0.30)

    # the bloom under the foot: the loudest thing in the supplied file, and the
    # reason it reads as a mouth. Off-centre, because in the original it leans left.
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    cx, cy = SIZE * 0.47, SIZE / 2 + ORB_H * 0.42
    r = np.sqrt(((xx - cx) / (ORB_W * 0.80)) ** 2 + ((yy - cy) / (ORB_H * 0.34)) ** 2)
    bl = np.clip(1.0 - r, 0, 1) ** 1.6
    base = screen(base, np.zeros((SIZE, SIZE, 3)) + np.array(_rgb("#ee5424"), dtype=float),
                  bl * window, 1.0)

    # the skin itself, on top and opaque
    a3 = alpha[..., None]
    base = base * (1 - a3) + rgb * a3

    # film grain. The supplied file is a photographed gradient, not a vector.
    rs = np.random.default_rng(7)          # fixed seed: the still is reproducible
    noise = rs.normal(0, 7.0, (SIZE, SIZE, 1))
    base = np.clip(base + noise, 0, 255)

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.uint8(base)).save(path, optimize=True)
    print(f"seed  {path}  {SIZE}x{SIZE}  {path.stat().st_size // 1024} KB")
    return path


# ---------------------------------------------------------------------------
# the states
#
# One prompt per state. They are deliberately about LIGHT and MATERIAL, never
# about a face or a mouth: the moment a prompt says "mouth" or "eyes" the model
# tries to grow one, and the shape stops being Chris's. Every prompt also pins
# the two things that must not drift, the squircle and the colour ramp, because
# a clip that invents a new palette cannot cross-fade with the CSS orb.
# ---------------------------------------------------------------------------
# "frosted glass" was a mistake on the first pass: Kling rendered actual glass,
# and by second three the orb had water caustics rippling across it and a raised
# 3D bevel round its edge. Striking, but it stops being a flat panel of light,
# so it can no longer cross-fade with the CSS orb and the silhouette is not
# Chris's any more. The look now names light and forbids material.
LOOK = ("Futuristic, modern, minimal. A flat panel of pure emitted light, "
        "perfectly smooth, like a backlit gradient screen. No surface, no "
        "material, no thickness. Fine film grain, deep navy void. "
        "No objects, no text, no faces. Locked-off camera, no movement.")

KEEP = ("The single rounded-square light form stays centred, keeps its exact "
        "proportions and its exact top-to-bottom colour ramp: cyan blue at the "
        "top, pale pink through the middle, hot coral orange glowing at the "
        "bottom edge.")

STATES = {
    "idle": ("The light inside the form swells and settles almost "
             "imperceptibly, drifting like a held note. Utterly calm, barely "
             "moving.", 10),
    "listening": ("The form holds very still and its glow tightens and "
                  "brightens, drawing inward, attentive and waiting.", 8),
    "thinking": ("Bands of light drift and cross slowly inside the form, "
                 "colour shifting through it as if working something out.", 8),
    # brightness modulation, not surface motion: "rippling through the glass"
    # is what grew the caustics.
    "speaking": ("The light inside the form brightens and dims in short uneven "
                 "pulses, like speech. The coral band at its foot flares and "
                 "settles with each pulse. The form itself does not move.", 5),
    "wake": ("The form ignites from darkness: light blooms up from the bottom "
             "edge and fills it until it is fully lit.", 5),
    "sleep": ("The light drains slowly downward out of the form until only a "
              "faint coral ember remains at the bottom edge.", 5),
}


def prompt_for(state: str) -> str:
    motion, _ = STATES[state]
    return f"{motion} {KEEP} {LOOK}"


def _key() -> str:
    """FAL_KEY, from the environment or from ~/LeveragedLabs/.env."""
    for name in ("FAL_KEY", "Fal_KEY", "FAL_API_KEY"):
        if os.environ.get(name):
            return os.environ[name]
    for env in (pathlib.Path.home() / "LeveragedLabs" / ".env",
                pathlib.Path.home() / "reelforge" / ".env"):
        if not env.exists():
            continue
        for line in env.read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip().lower() in ("fal_key", "fal_api_key") and v.strip():
                return v.strip().strip('"').strip("'")
    sys.exit("no FAL_KEY found (checked the environment, "
             "~/LeveragedLabs/.env and ~/reelforge/.env)")


def _req(url, key, data=None, method=None):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(url, data=body, method=method or ("POST" if body else "GET"))
    r.add_header("Authorization", f"Key {key}")
    if body:
        r.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"fal {e.code} on {url}\n{e.read().decode()[:600]}")


def upload(path: pathlib.Path, key: str) -> str:
    """Put the seed in fal storage and return its URL.

    A data: URI works for some models and not others, and a 1MB seed inlined
    into every request is wasteful anyway, so it is uploaded once and the URL
    reused for every state.
    """
    init = _req("https://rest.alpha.fal.ai/storage/upload/initiate", key,
                {"content_type": "image/png", "file_name": path.name})
    put = urllib.request.Request(init["upload_url"], data=path.read_bytes(), method="PUT")
    put.add_header("Content-Type", "image/png")
    with urllib.request.urlopen(put, timeout=300):
        pass
    print(f"seed uploaded  {init['file_url'][:78]}...")
    return init["file_url"]


def generate(state: str, seed_url: str, key: str) -> pathlib.Path:
    motion, secs = STATES[state]
    out = OUT / f"{state}.mp4"
    args = {
        "start_image_url": seed_url,
        "prompt": prompt_for(state),
        "duration": str(secs),
        # Jarvis's voice is ElevenLabs. A model inventing its own audio track
        # would play under him, and audio-on costs 50% more for a track that
        # gets muted anyway.
        "generate_audio": False,
        # the material words are load-bearing: without them the first pass
        # grew glass, water caustics and a bevelled 3D edge.
        "negative_prompt": ("glass, ice, water, liquid, ripples, caustics, "
                            "refraction, reflection, bevel, rim highlight, 3D "
                            "object, thickness, surface texture, bubbles, "
                            "face, eyes, mouth, teeth, person, character, "
                            "text, letters, watermark, logo, hands, "
                            "camera shake, zoom, pan, cut, scene change, "
                            "extra shapes, blur, distort, low quality"),
        "cfg_scale": 0.5,
    }
    print(f"\n{state}: {secs}s  ${secs * RATE_PER_SEC:.2f}")
    sub = _req(f"https://queue.fal.run/{MODEL}", key, args)
    status_url, result_url = sub["status_url"], sub["response_url"]

    t0 = time.time()
    while True:
        st = _req(status_url, key)
        if st.get("status") == "COMPLETED":
            break
        if st.get("status") in ("FAILED", "ERROR"):
            sys.exit(f"{state} failed: {json.dumps(st)[:500]}")
        print(f"  {st.get('status', '?').lower()}  {int(time.time() - t0)}s", flush=True)
        time.sleep(10)

    res = _req(result_url, key)
    url = (res.get("video") or {}).get("url")
    if not url:
        sys.exit(f"{state}: no video in result: {json.dumps(res)[:400]}")
    OUT.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=600) as r:
        out.write_bytes(r.read())
    print(f"  -> {out}  {out.stat().st_size // 1024} KB  in {int(time.time() - t0)}s")
    return out


# ---------------------------------------------------------------------------
# packing for the web
#
# Kling returns 1440x1440 at ~7MB for five seconds. The orb is drawn at about
# 452px on screen, so that is roughly ten times the pixels and twenty times the
# bytes actually needed, and the Fire TV has to decode all of it. Packing drops
# it to 720x720 and a sane bitrate.
#
# The loops are also made into PALINDROMES here: forward then reversed, so a
# plain loop attribute is seamless. Kling has no loop flag and its last frame
# never matches its first, which without this shows as a visible jump every few
# seconds on the state the screen holds most of the time.
#
# wake and sleep are deliberately NOT palindromed: they are transitions with a
# direction, and a wake that plays backwards is a sleep.
# ---------------------------------------------------------------------------
WEB = HERE / "web" / "face"
LOOPING = ("idle", "listening", "thinking", "speaking")


def pack() -> None:
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not on PATH; needed to pack the clips for the web")
    WEB.mkdir(parents=True, exist_ok=True)
    for state in STATES:
        src = OUT / f"{state}.mp4"
        if not src.exists():
            print(f"skip {state}: no {src.name} yet")
            continue
        dst = WEB / f"{state}.mp4"
        if state in LOOPING:
            vf = ("[0:v]scale=720:720,split[a][b];[b]reverse[r];"
                  "[a][r]concat=n=2:v=1:a=0[v]")
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
                   "-filter_complex", vf, "-map", "[v]"]
        else:
            cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
                   "-vf", "scale=720:720"]
        cmd += ["-an", "-c:v", "libx264", "-preset", "slow", "-crf", "27",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)]
        subprocess.run(cmd, check=True)
        a, b = src.stat().st_size // 1024, dst.stat().st_size // 1024
        print(f"pack {state:10s} {a:>6} KB -> {b:>5} KB"
              f"{'  (palindrome)' if state in LOOPING else ''}")
    total = sum(f.stat().st_size for f in WEB.glob("*.mp4")) // 1024
    print(f"\nweb/face/ is {total} KB for {len(list(WEB.glob('*.mp4')))} clips")


def main(argv):
    cmd = argv[0] if argv else "help"
    seed_path = OUT / "seed.png"

    if cmd == "seed":
        build_seed(seed_path)
        return

    if cmd == "pack":
        pack()
        return

    if cmd != "gen":
        print(__doc__)
        return

    rest = argv[1:]
    dry = "--dry" in rest
    rest = [a for a in rest if a != "--dry"]
    names = list(STATES) if ("--all" in rest or not rest) else rest
    for n in names:
        if n not in STATES:
            sys.exit(f"unknown state {n!r}; have {', '.join(STATES)}")

    total = sum(STATES[n][1] for n in names) * RATE_PER_SEC
    print(f"{MODEL}\n{len(names)} clip(s): {', '.join(names)}"
          f"\n{sum(STATES[n][1] for n in names)}s total at ${RATE_PER_SEC}/s "
          f"= ${total:.2f}")
    if dry:
        for n in names:
            print(f"\n--- {n} ({STATES[n][1]}s) ---\n{prompt_for(n)}")
        return

    key = _key()
    if not seed_path.exists():
        build_seed(seed_path)
    seed_url = upload(seed_path, key)
    for n in names:
        generate(n, seed_url, key)
    print(f"\ndone. {len(names)} clip(s) in {OUT}, about ${total:.2f} spent.")


if __name__ == "__main__":
    main(sys.argv[1:])
