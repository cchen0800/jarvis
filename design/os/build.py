#!/usr/bin/env python3
"""Compose the Jarvis OS artboards.

No chrome. Every screen is a gradient with a centred DECK of glass PODS on it,
so there is one place to fix the composition and it cannot drift between pages.
"""
import pathlib

HERE = pathlib.Path(__file__).parent
HEAD = (HERE / "_head.part").read_text()
SYS = (HERE / "_sys.part").read_text()

# 24px grid, stroked, one weight. No emoji anywhere in the OS.
ICONS = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-5.5h5V20"/>',
    "rooms": '<path d="M4 20V9.5L12 4l8 5.5V20"/><path d="M9.5 20v-6h5v6"/>',
    "media": '<circle cx="7" cy="18" r="3"/><circle cx="18" cy="16" r="3"/><path d="M10 18V6l11-2v12"/>',
    "money": '<path d="M4 18V9"/><path d="M9.5 18V5"/><path d="M15 18v-7"/><path d="M20.5 18V7"/><path d="M3 21h18"/>',
    "voice": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 12a6.5 6.5 0 0 0 13 0"/><path d="M12 18.5V21"/>',
    "auto": '<path d="M4 7h9"/><path d="M17 7h3"/><circle cx="15" cy="7" r="2"/><path d="M4 17h4"/><path d="M12 17h8"/><circle cx="10" cy="17" r="2"/>',
    "systems": '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v2M15 2v2M9 20v2M15 20v2M2 9h2M2 15h2M20 9h2M20 15h2"/>',
    "wifi": '<path d="M2 8.5a15 15 0 0 1 20 0"/><path d="M5 12a10.5 10.5 0 0 1 14 0"/><path d="M8.5 15.5a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
    "bulb": '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 1 3.6 10.8c-.6.5-.9 1-1 1.7H9.4c-.1-.7-.4-1.2-1-1.7A6 6 0 0 1 12 3z"/>',
    "tv": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8"/>',
    "speaker": '<rect x="6" y="3" width="12" height="18" rx="3"/><circle cx="12" cy="14" r="3"/><path d="M12 7h.01"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.2 2"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "sun": '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.8 1.8M17.2 17.2 19 19M19 5l-1.8 1.8M6.8 17.2 5 19"/>',
    "play": '<path d="M8 5.5v13l11-6.5z"/>',
    "pause": '<path d="M9 5v14M15 5v14"/>',
    "next": '<path d="M6 5.5v13l9-6.5z"/><path d="M18 5v14"/>',
    "film": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M8 5v14M16 5v14M3 12h18"/>',
    "lock": '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    "arw": '<path d="M5 12h13"/><path d="M12 6l6 6-6 6"/>',
    "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
    "run": '<circle cx="13.5" cy="4.5" r="1.6"/><path d="M9 20l2.5-5-2-3 3-4 2.5 3.5H18"/><path d="M11.5 12 7 11l-2 4"/>',
    "cpu": '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M11 2v3M15 2v3M11 19v3M15 19v3M2 11h3M2 15h3M19 11h3M19 15h3"/>',
    "cloud": '<path d="M7 18a4 4 0 0 1-.4-8 5.5 5.5 0 0 1 10.6 1.3A3.5 3.5 0 0 1 17 18z"/>',
    "eye": '<path d="M2 12s3.8-6 10-6 10 6 10 6-3.8 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.6"/>',
    "wave": '<path d="M3 12h2l2-6 3 12 3-9 2.5 5 2-2H21"/>',
}

# id, label, icon, tint
NAV = [
    ("home",    "Home",        "home",    "self"),
    ("rooms",   "Rooms",       "rooms",   "live"),
    ("media",   "Media",       "media",   "soft"),
    ("money",   "Money",       "money",   "data"),
    ("voice",   "Voice",       "voice",   "soft"),
    ("auto",    "Automations", "auto",    "live"),
    ("systems", "Systems",     "systems", "data"),
]
TINT = {k: t for k, _, _, t in NAV}


def ic(name, cls=""):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'{ICONS[name]}</svg>')


def face(cls=""):
    """The mouth. Six layers, in paint order: bloom, glow, haze, skin, grit, rim."""
    return (f'<div class="face {cls}"><span class="bloom"></span>'
            f'<span class="glow"></span><span class="haze"></span>'
            f'<span class="skin"></span><span class="grit"></span>'
            f'<span class="rim"></span></div>')


def solo():
    """The speaking takeover: the orb alone, hidden until .s-speak is on the stage."""
    return f'  <div class="solo">{face()}</div>'


def pet(pose="work", cls="pet-corner"):
    desk = '<span class="desk"></span>' if pose == "work" else ""
    return f'<span class="pet {cls}"><img src="pet-{pose}.webp" alt="">{desk}</span>'


def sky():
    return ('  <div class="sky"><i class="a1"></i><i class="a2"></i><i class="a3"></i>'
            '<i class="a4"></i><i class="a5"></i></div>')


def head(where, state, time="9:42", date="Thursday, 27 August", extra=""):
    return f'''    <div class="head">
      <div class="col">
        <span class="clk num">{time}</span>
        <span class="dt">{date}</span>
      </div>
      <span class="sp"></span>
      <div class="col" style="align-items:flex-end;gap:9px">
        <span class="eb">{where}</span>
        <div class="row" style="gap:11px">
          <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
          <span class="bd-s" style="color:var(--ink-2)">{state}</span>
        </div>
        {extra}
      </div>
    </div>'''


def way(active="home"):
    links = "".join(
        f'<a href="#" class="{"on" if k == active else ""}">{ic(i)}'
        f'<span>{label}</span></a>' for k, label, i, _ in NAV)
    return f'    <div class="way">{links}</div>'


def screen(active, where, state, pods, time="9:42", date="Thursday, 27 August",
           sky_cls="sky-dusk", stage="", extra="", petpose="work", takeover=True):
    """A complete TV screen: gradient, centred deck, wayfinder, the pet.

    takeover=False for the boards that document the states rather than being in
    one — otherwise a hidden 512px orb animates there for nothing.
    """
    return dict(
        stage_cls=f"{sky_cls} t-{TINT[active]} {stage}".strip(),
        body=f'''{sky()}
  <div class="deck">
{head(where, state, time, date, extra)}
    <div class="pods">
{pods}
    </div>
{way(active)}
  </div>
  {pet(petpose)}
{solo() if takeover else ""}
  <div class="grain"></div>''')


TINT_CSS = """
  .t-self { --tint: var(--t-self); } .t-live { --tint: var(--t-live); }
  .t-soft { --tint: var(--t-soft); } .t-data { --tint: var(--t-data); }
"""


def write(name, body, css="", stage_cls="", preview=(1440, 900), props="", logic=""):
    """props: extra data-props entries, no outer braces. logic: renderVals body."""
    all_props = '"$preview":{"width":%d,"height":%d}' % preview
    if props:
        all_props = props + "," + all_props
    klass = ("stage " + stage_cls).strip()
    cls = ("class Component extends DCLogic {\n" + logic + "\n}") if logic \
        else "class Component extends DCLogic {}"
    doc = (HEAD
           + f'\n<div class="{klass}">\n{body}\n</div>\n\n<style>\n'
           + SYS + TINT_CSS + css + "\n</style>\n</x-dc>\n\n"
           + f"<script data-dc-script data-props='{{{all_props}}}'>\n"
           + cls + "\n</script>\n</body>\n</html>\n")
    (HERE / f"{name}.dc.html").write_text(doc)
    print("wrote", name)
