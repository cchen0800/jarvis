#!/usr/bin/env python3
"""Builds the Smiski town as a TV theme: design/screensavers/78-smiski-town.html.

A TV theme must be one page (the TVs' servers hand out a theme's page and
nothing beside it), and it must not make the TV wait. So this script:

1. Opens bake.html in Chrome with no window. That page grows one Smiski for
   each pose, with every piece a Smiski could wear (a pack, PACKS in plan.js),
   and writes them out as plain values. Each of the town's 50 Smiskis is those
   packs again, with only its own pieces on, in its own colours.
2. Puts ink.js, plan.js, orbit.js, town.js, pack.js, life.js and folk.js into the page,
   each in its own scope. The app alone also gets cycle.js, day and night.
3. Writes theme.html with both inside it.
4. Writes the same town as an app, for the Island button on the remote
   (APP = True): livingroom/public/games/island.html, .css and .js. The app
   fills the screen with no clock, no news cards and no screensaver moves.
   Its page holds no inline code, so the TV serves it under ISLAND_CSP.
5. Writes the built Smiskis to baked.js as well (not kept in git), so the
   laptop's own page, town.html, opens at once.

    python3 design/village/build_theme.py          # 60 cells
    python3 design/village/build_theme.py 88       # finer Smiskis, a bigger page

Run it again after a change to any of those files, or to a pose, an outfit
piece or the face in smiski.js.
"""
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "screensavers" / "78-smiski-town.html"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
APP = True   # also write the island app (step 4)
APP_DIR = HERE.parent.parent / "livingroom" / "public" / "games"
PARTS = ["ink", "plan", "close", "orbit", "town", "pack", "cat", "life", "items", "game", "gear", "folk"]  # in the order they need each other
APP_PARTS = PARTS + ["cycle", "mirror"]   # the app alone has day and night (cycle.js), and draws the Mini's town on the web (mirror.js); theme 78 keeps the day


def bake(cells):
    """The Smiskis, built ahead of time, as the text bake.html wrote."""
    dom = subprocess.run(
        [CHROME, "--headless=new", "--use-angle=metal", "--enable-unsafe-swiftshader",
         "--allow-file-access-from-files", "--virtual-time-budget=60000", "--dump-dom",
         f"file://{HERE}/bake.html?cells={cells}"],
        capture_output=True, text=True, timeout=600).stdout
    wrong = re.search(r'<pre id="err">(.*?)</pre>', dom, re.S)
    if wrong and wrong.group(1).strip():
        sys.exit("bake.html said: " + wrong.group(1).strip()[:500])
    out = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    if not out or not out.group(1).strip():
        sys.exit("bake.html wrote nothing. Open it in a browser to see why.")
    baked = json.loads(out.group(1))  # proves it is whole
    return json.dumps(baked, separators=(",", ":")), baked


def scoped(name):
    """One of the shared files as `const name = (() => {...})();`.

    The file's `import` lines become reads from the files before it, and its
    `export` names become the keys of what the scope gives back.
    """
    src = (HERE / f"{name}.js").read_text()
    names = re.findall(r"^export (?:const|let|function) (\w+)", src, re.M)
    src = re.sub(r"^import \* as THREE from 'three';\n", "", src, flags=re.M)
    src = re.sub(r"^import \{([^}]+)\} from '\./(\w+)\.js';",
                 lambda m: f"const {{{m.group(1)}}} = {m.group(2)};", src, flags=re.M)
    left = re.search(r"^import .*$", src, re.M)
    if left:
        sys.exit(f"{name}.js loads something a TV theme cannot carry: {left.group(0)}")
    src = re.sub(r"^export ", "", src, flags=re.M)
    return f"const {name} = (() => {{\n{src}\nreturn {{{', '.join(names)}}};\n}})();\n"


def main():
    cells = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    text, baked = bake(cells)
    code = "".join(scoped(name) for name in PARTS)
    page = (HERE / "theme.html").read_text()
    for mark in ("/*CODE*/", "/*BAKED*/null"):
        if page.count(mark) != 1:
            sys.exit(f"theme.html must hold {mark} once.")
    page = page.replace("/*CODE*/", code).replace("/*BAKED*/null", text)
    script = page.split('<script type="module">', 1)[1].rsplit("</script>", 1)[0]
    if "</script" in script or "<!--" in script:
        sys.exit("The code holds text that would end the page's script early.")
    OUT.write_text(page)
    if APP:
        app = (HERE / "theme.html").read_text().replace("/*CODE*/", "".join(scoped(name) for name in APP_PARTS))
        app = app.replace("/*BAKED*/null", text)
        write_app(app, app.split('<script type="module">', 1)[1].rsplit("</script>", 1)[0])
    (HERE / "baked.js").write_text("// Built by build_theme.py. Not kept in git.\nexport default " + text + ";\n")
    points = sum(len(part["p"]) * 3 // 4 // 6 for figure in baked["packs"].values() for part in figure)
    print(f"{OUT.relative_to(HERE.parent.parent)}: {len(page) / 1e6:.2f} MB, {baked['count']} Smiskis "
          f"from {len(baked['packs'])} packs, {points} points, {cells} cells")


def write_app(page, script):
    """The island app: the theme's town and its style, with app.js for a frame
    and app.css for the web page's hands."""
    style = page.split("<style>", 1)[1].split("</style>", 1)[0]
    stage = (".fr-stage{position:absolute;left:50%;top:50%;width:1920px;height:1080px;overflow:hidden}\n"
             ".fr-scene{position:absolute;inset:0;overflow:hidden}\n")
    (APP_DIR / "island.css").write_text(
        "/* BUILT FILE: design/village/build_theme.py. */\n"
        "html,body{margin:0;height:100%;background:#1479f2;overflow:hidden;cursor:none}\n" + stage + style.lstrip()
        + (HERE / "app.css").read_text())
    (APP_DIR / "island.js").write_text(
        "// BUILT FILE: design/village/build_theme.py writes it from app.js and theme 78.\n"
        + (HERE / "app.js").read_text() + script)
    (APP_DIR / "island.html").write_text(
        '<!doctype html><html><head><meta charset="utf-8"><title>Smiski Island</title>\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        "<!-- BUILT FILE. design/village/build_theme.py writes this page. -->\n"
        '<link rel="stylesheet" href="/games/island.css">\n'
        '</head><body class="island-app">\n'
        '<script type="module" src="/games/island.js"></script>\n'
        "</body></html>\n")


if __name__ == "__main__":
    main()
