#!/usr/bin/env python3
"""Turn each .dc.html into a standalone page so it can be measured.

The artboards are static HTML plus CSS; the only Design-Component parts are the
<helmet>, the <x-dc> wrapper and the {{holes}}. Strip the first two, fill the
holes with the defaults the logic would return, and what is left renders in any
browser — which is what lets overflow be measured instead of eyeballed.
"""
import pathlib
import re

HERE = pathlib.Path(__file__).parent
OUT = HERE / "_preview"
OUT.mkdir(exist_ok=True)

# the seeded canvas resolves images out of its files record; a stripped preview
# resolves them off disk, so they have to sit beside the page or the pet is
# silently a broken image and looks like a styling bug.
for img in HERE.glob("*.webp"):
    (OUT / img.name).write_bytes(img.read_bytes())

# what renderVals() returns for its defaults
HOLES = {
    "Main":     {"cls": "sky-dusk s-speak", "stateLabel": "speaking"},
    "Face":     {"cls": "s-speak", "label": "speaking"},
    "Presence": {"cls": "", "label": "idle", "line": "Wind down is holding."},
}

for f in sorted(HERE.glob("*.dc.html")):
    name = f.name[:-len(".dc.html")]
    src = f.read_text()

    body = src.split("</helmet>", 1)[1]
    body = body.split("</x-dc>", 1)[0]
    for k, v in HOLES.get(name, {}).items():
        body = body.replace("{{" + k + "}}", v)
    # any hole left is a bug worth seeing rather than hiding
    left = re.findall(r"\{\{(\w+)\}\}", body)
    if left:
        print(f"  !! {name}: unfilled holes {sorted(set(left))}")

    (OUT / f"{name}.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>%s</title>\n"
        "<style>html,body{margin:0;background:#000}</style>\n%s\n" % (name, body))
    print("preview", name)
