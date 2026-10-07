#!/usr/bin/env python3
"""Builds the Smiski town as a TV theme: design/screensavers/78-smiski-town.html.

A TV theme must be one page (the TVs' servers hand out a theme's page and
nothing beside it), and it must not make the TV wait. So this script:

1. Opens bake.html in Chrome with no window. That page grows one Smiski for
   each shape in the town (a pose with an outfit, KINDS in town.js) and
   writes them out as plain values. The town's 50 Smiskis are those shapes
   again, in other colours.
2. Puts ink.js, town.js and pack.js into the page, each in its own scope.
3. Writes theme.html with both inside it.

    python3 design/village/build_theme.py          # 60 cells
    python3 design/village/build_theme.py 88       # finer Smiskis, a bigger page

Run it again after a change to any of those files, to the town's shapes or
its list of Smiskis (KINDS and SPOTS in town.js) or to an outfit in smiski.js.
"""
import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parent / "screensavers" / "78-smiski-town.html"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PARTS = ["ink", "town", "pack"]  # in the order they need each other


def bake(cells):
    """The Smiskis, built ahead of time, as the text bake.html wrote."""
    dom = subprocess.run(
        [CHROME, "--headless=new", "--use-angle=metal", "--enable-unsafe-swiftshader",
         "--allow-file-access-from-files", "--virtual-time-budget=20000", "--dump-dom",
         f"file://{HERE}/bake.html?cells={cells}"],
        capture_output=True, text=True, timeout=240).stdout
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
    points = sum(len(part["p"]) * 3 // 4 // 6 for figure in baked["figures"].values() for part in figure)
    print(f"{OUT.relative_to(HERE.parent.parent)}: {len(page) / 1e6:.2f} MB, {baked['count']} Smiskis "
          f"from {len(baked['figures'])} shapes, {points} points, {cells} cells")


if __name__ == "__main__":
    main()
