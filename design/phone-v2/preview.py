#!/usr/bin/env python3
"""Lay every board out on one plain page, no runtime, so a browser can measure
it: `.body` scrollHeight against clientHeight is the clip test. Writes
_preview.html beside the boards; gitignored.

  python3 design/phone-v2/preview.py
"""
import pathlib

HERE = pathlib.Path(__file__).parent
# One page per row, because the browser pane photographs a static snapshot
# and cannot scroll it: each page must fit the viewport it is shot at.
PAGES = {"_preview.html": ["Main", "Room", "Light", "TV"],
         "_preview2.html": ["Music", "Me", "Setup", "Mornings"],
         "_preview3.html": ["Desktop", "Talk"],
         "_preview4.html": ["Kit"]}

for page, names in PAGES.items():
    parts, css = [], ""
    for n in names:
        s = (HERE / f"{n}.dc.html").read_text()
        inner, rest = s.split("</helmet>", 1)[1].split("<style>", 1)
        css = rest.split("</style>", 1)[0]
        parts.append(f'<section id="{n}"><h1>{n}</h1>{inner}</section>')
    (HERE / page).write_text(
        '<!doctype html><meta charset="utf-8"><title>preview</title>\n'
        '<style>html,body{margin:0;background:#1a1a22;color:#888;font:12px ui-monospace;white-space:nowrap}'
        ' section{padding:20px;display:inline-block;vertical-align:top;white-space:normal}'
        ' h1{font-size:11px;font-weight:400;margin:0 0 8px} .f{outline:1px solid #333}\n'
        f'{css}</style>\n{"".join(parts)}')
    print(f"  {page}")
