#!/usr/bin/env python3
"""Turn each .dc.html into a standalone page so the layout can be measured.

The artboards are static HTML plus CSS: the only Design-Component parts are the
<helmet> and the <x-dc> wrapper. Strip those two and what is left renders in
any browser, which is what lets overflow be measured instead of eyeballed.
The contact sheet frames each board at its exact canvas.json size, so anything
that does not fit shows up as a scrollbar rather than as a surprise later.
"""
import json
import pathlib

HERE = pathlib.Path(__file__).parent
OUT = HERE / "_preview"
OUT.mkdir(exist_ok=True)

SIZES = {a["file"][:-len(".dc.html")]: (a["w"], a["h"], a.get("title", ""))
         for a in json.loads((HERE / "canvas.json").read_text())["artboards"]}
ORDER = ["Main", "Talk", "Room", "Screen", "Setup", "States", "Kit"]

for name in ORDER:
    src = (HERE / f"{name}.dc.html").read_text()
    body = src.split("</helmet>", 1)[1].split("</x-dc>", 1)[0]
    (OUT / f"{name}.html").write_text(
        f"<!doctype html><meta charset='utf-8'><title>{name}</title>\n"
        "<style>html,body{margin:0;background:#090822}</style>\n" + body + "\n")
    print("preview", name)

cells = []
for name in ORDER:
    w, h, title = SIZES[name]
    cells.append(
        f'<figure style="margin:0"><figcaption>{title or name}'
        f'<b>{w}&times;{h}</b></figcaption>'
        f'<iframe src="{name}.html" width="{w}" height="{h}" scrolling="no"></iframe></figure>')

(OUT / "index.html").write_text(f"""<!doctype html><meta charset="utf-8">
<title>Jarvis phone: contact sheet</title>
<style>
  body {{ margin: 0; padding: 34px; background: #17161f;
    font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; color: #8a8798; }}
  .sheet {{ display: flex; align-items: flex-start; gap: 34px; flex-wrap: wrap; }}
  figcaption {{ display: flex; justify-content: space-between; gap: 16px;
    padding: 0 2px 9px; text-transform: uppercase; letter-spacing: .1em; }}
  figcaption b {{ color: #46445a; font-weight: 400; }}
  iframe {{ border: 0; display: block; border-radius: 18px; background: #090822; }}
</style>
<div class="sheet">{''.join(cells)}</div>
""")
print("contact sheet -> _preview/index.html")
