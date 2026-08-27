#!/usr/bin/env python3
"""Compose the Jarvis OS artboards. One rail, one palette, one place to fix them."""
import pathlib

HERE = pathlib.Path(__file__).parent
HEAD = (HERE / "_head.part").read_text()
BASE = (HERE / "_os.part").read_text()

ICONS = {
 "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-5.5h5V20"/>',
 "rooms": '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8"/><path d="M12 17v4"/>',
 "media": '<circle cx="7" cy="18" r="3"/><circle cx="18" cy="16" r="3"/><path d="M10 18V6l11-2v12"/>',
 "money": '<path d="M4 18V9"/><path d="M9.5 18V5"/><path d="M15 18v-7"/><path d="M20.5 18V7"/><path d="M3 21h18"/>',
 "messages": '<path d="M20 12a7 7 0 0 1-7 7H8l-4 3v-4.5A7 7 0 0 1 4 12v-1a7 7 0 0 1 7-7h2a7 7 0 0 1 7 7z"/>',
 "auto": '<path d="M4 7h10"/><path d="M18 7h2"/><circle cx="16" cy="7" r="2"/><path d="M4 17h4"/><path d="M12 17h8"/><circle cx="10" cy="17" r="2"/>',
 "systems": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v2M15 2v2M9 20v2M15 20v2M2 9h2M2 15h2M20 9h2M20 15h2"/>',
 "wifi": '<path d="M2 8.5a15 15 0 0 1 20 0"/><path d="M5 12a10.5 10.5 0 0 1 14 0"/><path d="M8.5 15.5a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
 "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
 "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 12a6.5 6.5 0 0 0 13 0"/><path d="M12 18.5V21"/>',
 "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
 "bulb": '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 1 3.6 10.8c-.6.5-.9 1-1 1.7H9.4c-.1-.7-.4-1.2-1-1.7A6 6 0 0 1 12 3z"/>',
 "tv": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8"/>',
 "speaker": '<rect x="6" y="3" width="12" height="18" rx="3"/><circle cx="12" cy="14" r="3"/><path d="M12 7h.01"/>',
 "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.2 2"/>',
 "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
 "film": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 5v14M16 5v14M3 12h18"/>',
 "food": '<path d="M5 3v8a3 3 0 0 0 6 0V3"/><path d="M8 11v10"/><path d="M17 3c-1.6 1.4-2.5 3.4-2.5 5.5 0 1.7 1 2.5 2.5 2.5V21"/>',
}

NAV = [("home", "Home"), ("rooms", "Rooms"), ("media", "Media"), ("money", "Money"),
       ("messages", "Messages"), ("auto", "Automations"), ("systems", "Systems")]

FACE = '<span class="glow"></span><span class="pill"></span><span class="sheen"></span>'


def icon(name, cls=""):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'{ICONS[name]}</svg>')


def rail(active="home"):
    links = "".join(
        f'<a href="#" class="{"on" if k == active else ""}">{icon(k)}<span>{label}</span></a>'
        for k, label in NAV)
    return f'''<div class="rail">
  <div class="wm">Jarvis</div>
  <div class="badge face">{FACE}</div>
  <nav class="nav">{links}</nav>
  <div class="who"><i>C</i>Chris Chen</div>
</div>'''


def top(time="9:42", date="Thursday, August 27"):
    return f'''<div class="top">
  <div class="clk"><b>{time}</b><span>{date}</span></div>
  {icon("wifi")}{icon("gear")}
</div>'''


def bottom(left="Listening", note="", right="HomePod", extra="Connected", vol="38%"):
    tag = f'<span class="mono dim">{note}</span>' if note else ""
    return f'''<div class="bottom">
  <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
  <span class="st">{left}</span>
  {tag}
  <span class="sp"></span>
  <span class="mono">{right}</span><span class="mono ok">{extra}</span>
  <span class="mono">Vol {vol}</span>
</div>'''


def write(name, body, css="", stage_cls="", preview=(1280, 720),
          props="", logic="", cls_hole=False):
    """props: extra data-props entries (no braces). logic: renderVals body."""
    all_props = '"$preview":{"width":%d,"height":%d}' % preview
    if props:
        all_props = props + "," + all_props
    klass = "stage " + stage_cls + (" {{cls}}" if cls_hole else "")
    body_logic = ("class Component extends DCLogic {\n" + logic + "\n}"
                  if logic else "class Component extends DCLogic {}")
    doc = (HEAD
           + f'\n<div class="{klass.strip()}">\n{body}\n</div>\n\n<style>\n'
           + BASE + "\n" + css + "\n</style>\n</x-dc>\n\n"
           + f"<script data-dc-script data-props='{{{all_props}}}'>\n"
           + body_logic + "\n</script>\n</body>\n</html>\n")
    (HERE / f"{name}.dc.html").write_text(doc)
    print("wrote", name)
