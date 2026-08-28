#!/usr/bin/env python3
"""Compose the Jarvis phone artboards.

One app, five screens, two reference sheets. The system lives in _sys.part so
there is a single place to fix the composition and it cannot drift between
boards, exactly as design/os/build.py does for the TV.

  python3 design/phone/build.py
"""
import pathlib

HERE = pathlib.Path(__file__).parent
HEAD = (HERE / "_head.part").read_text()
SYS = (HERE / "_sys.part").read_text()

W, H = 390, 844

# 24px grid, stroked, one weight. No emoji anywhere in this app.
ICONS = {
    "home":  '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.5 20v-5.5h5V20"/>',
    "bulb":  '<path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 1 3.6 10.8c-.6.5-.9 1-1 1.7H9.4c-.1-.7-.4-1.2-1-1.7A6 6 0 0 1 12 3z"/>',
    "tv":    '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8"/>',
    "gear":  '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
    "mic":   '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 12a6.5 6.5 0 0 0 13 0"/><path d="M12 18.5V21"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.2 2"/>',
    "sun":   '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M5 5l1.8 1.8M17.2 17.2 19 19M19 5l-1.8 1.8M6.8 17.2 5 19"/>',
    "moon":  '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "bell":  '<path d="M6 9a6 6 0 0 1 12 0c0 4 1.4 5.5 1.4 5.5H4.6S6 13 6 9z"/><path d="M10 18a2 2 0 0 0 4 0"/>',
    "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
    "arw":   '<path d="M5 12h13"/><path d="M12 6l6 6-6 6"/>',
    "play":  '<path d="M8 5.5v13l11-6.5z"/>',
    "pause": '<path d="M9 5v14M15 5v14"/>',
    "next":  '<path d="M6 5.5v13l9-6.5z"/><path d="M18 5v14"/>',
    "prev":  '<path d="M18 5.5v13l-9-6.5z"/><path d="M6 5v14"/>',
    "power": '<path d="M12 3v9"/><path d="M6.8 6.8a7.5 7.5 0 1 0 10.4 0"/>',
    "spkr":  '<rect x="6" y="3" width="12" height="18" rx="3"/><circle cx="12" cy="14" r="3"/><path d="M12 7h.01"/>',
    "vol":   '<path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z"/><path d="M16 9.2a4 4 0 0 1 0 5.6"/><path d="M18.8 6.5a8 8 0 0 1 0 11"/>',
    "cast":  '<path d="M3 19h.01"/><path d="M3 15.5A5.5 5.5 0 0 1 8.5 21"/><path d="M3 11a10 10 0 0 1 10 10"/><rect x="3" y="4" width="18" height="10" rx="2"/>',
    "wifi":  '<path d="M2 8.5a15 15 0 0 1 20 0"/><path d="M5 12a10.5 10.5 0 0 1 14 0"/><path d="M8.5 15.5a5.5 5.5 0 0 1 7 0"/><circle cx="12" cy="19" r="1"/>',
    "x":     '<path d="M6 6l12 12M18 6 6 18"/>',
    "chev":  '<path d="M9 6l6 6-6 6"/>',
    "wave":  '<path d="M3 12h2l2-6 3 12 3-9 2.5 5 2-2H21"/>',
    "cpu":   '<rect x="7" y="7" width="10" height="10" rx="1.5"/><path d="M11 2v3M15 2v3M11 19v3M15 19v3M2 11h3M2 15h3M19 11h3M19 15h3"/>',
    "type":  '<rect x="2.5" y="6" width="19" height="12" rx="2"/><path d="M6 9.5h.01M9.5 9.5h.01M13 9.5h.01M16.5 9.5h.01M6 14h12"/>',
    "stop":  '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/>',
    "check": '<path d="M4.5 12.5 9.5 17.5 19.5 7"/>',
}


def ic(name, cls=""):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'{ICONS[name]}</svg>')


def orb(d, state="", cls=""):
    """The mouth at any size. state is one of s-listen s-think s-speak s-wake s-gone."""
    return (f'<span class="breathe {state} {cls}" style="--d: {d}px">'
            f'<span class="orb"><i class="bloom"></i><i class="glow"></i>'
            f'<i class="haze"></i><i class="skin"></i><i class="grit"></i>'
            f'<i class="rim"></i></span></span>')


def sky(mood="m-dusk"):
    return (f'<div class="sky {mood}"><i class="a1"></i><i class="a2"></i><i class="a3"></i>'
            f'<i class="a4"></i><i class="a5"></i></div><div class="grain"></div>')


# id, label, icon
TABS = [("now", "Now", "home"), ("room", "Room", "bulb"),
        ("screen", "Screen", "tv"), ("setup", "Setup", "gear")]


def tabs(current):
    cells = []
    for tid, label, icon in TABS:
        on = " on" if tid == current else ""
        cells.append(f'<span class="tab{on}">{ic(icon)}<span>{label}</span></span>')
    return f'<div class="tabs">{"".join(cells)}</div>'


def dock(state="", eyebrow="listening", sub="for &ldquo;hey jarvis&rdquo;",
         level=False, cls=""):
    lvl = ('<span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>'
           if level else "")
    return (f'<div class="dock {cls}">{orb(44, state)}'
            f'<span class="col"><span class="dst">{eyebrow}</span>'
            f'<span class="dsb">{sub}</span></span>{lvl}{ic("chev", "")}</div>')


def screen(name, title, mood, bar_right, body, current, dock_html=None,
           w=W, h=H):
    """One phone frame: gradient, plate, empty status/indicator bands, tabs."""
    d = dock() if dock_html is None else dock_html
    return f'''<div class="phone" style="width: {w}px; height: {h}px">
{sky(mood)}
<div class="plate">
  <div class="notch"></div>
  <div class="bar"><span class="ttl">{title}</span><span class="sp"></span>{bar_right}</div>
  <div class="body">{body}</div>
  {d}
  {tabs(current)}
  <div class="ind"></div>
</div>
</div>'''


def wrap(inner, props=None, preview=(W, H)):
    props = props or {}
    props = dict(props)
    props["$preview"] = {"width": preview[0], "height": preview[1]}
    import json
    data = json.dumps(props).replace("&", "&amp;").replace("'", "&#39;")
    # The style block goes AFTER the root element, the way design/os/build.py
    # does it: a <style> ahead of the content makes the runtime treat it as the
    # root and the artboard paints blank white.
    return f'''{HEAD}
{inner}

<style>
{SYS}</style>
</x-dc>
<script data-dc-script data-props='{data}'>
class Component extends DCLogic {{}}
</script>
</body>
</html>
'''


def write(name, html, props=None, preview=(W, H)):
    (HERE / f"{name}.dc.html").write_text(wrap(html, props, preview))
    print(f"  {name}.dc.html")


# ===========================================================================
# NOW: the glance. What is true in the room, what is coming, what he last said.
# No orb in the hero on purpose: the mouth lives in the dock on every tab, and
# it only goes big on Talk. Two of them on one screen would be noise.
# ===========================================================================
def board_now():
    hero = f'''
  <div class="col" style="gap: 9px; padding: 2px 0 0">
    <span class="eb">right now</span>
    <span class="dsp">Good evening.</span>
    <span class="bd" style="font-size: 15px">The bedroom is in Wind Down.
      Two lights at 22%, and the TV is showing the Mini.</span>
  </div>'''

    duo = f'''
  <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; flex: 0 0 138px">
    <div class="pod pod-t t-live">
      <div class="row"><span class="eb">the room</span><span class="sp"></span>
        <span class="dot dot-live"></span></div>
      <span class="hd-s">Wind&nbsp;Down</span>
      <span class="bd-s">2 of 3 lights on</span>
      <div class="meter"><i style="width: 22%"></i></div>
      <span class="sp"></span>
      <span class="mono">22% &middot; 2200K</span>
    </div>
    <div class="pod pod-t t-soft">
      <div class="row"><span class="eb">on screen</span><span class="sp"></span>
        {ic("tv")}</div>
      <span class="hd-s">The&nbsp;Mini</span>
      <span class="bd-s">Jarvis OS, HDMI&nbsp;1</span>
      <span class="sp"></span>
      <div class="row"><span class="dot dot-live"></span><span class="mono">awake</span></div>
    </div>
  </div>'''

    def agenda(icon, title, sub):
        return f'''<div class="row" style="flex: 1 1 0; gap: 11px">
        <span style="width: 34px; height: 34px; flex: 0 0 34px; display: grid;
          place-items: center; border-radius: 50%; color: var(--tint);
          background: rgb(255 252 225 / .055); border: 1px solid var(--line-quiet)">{ic(icon)}</span>
        <span class="col" style="gap: 2px; min-width: 0">
          <span style="font-size: 15.5px; line-height: 1.2">{title}</span>
          <span class="bd-s" style="color: var(--ink-3)">{sub}</span></span></div>'''

    today = f'''
  <div class="pod pod-t t-live" style="flex: 0 0 152px">
    <div class="row"><span class="eb">today</span><span class="sp"></span>
      <span class="mono">what&rsquo;s next</span></div>
    <div class="col" style="flex: 1 1 auto; gap: 8px">
      {agenda("clock", "Laundry", "In 24 min &middot; 8:12 PM")}
      {agenda("sun", "Morning brief", "Waiting for you after 8:00")}
    </div>
  </div>'''

    latest = f'''
  <div class="pod pod-q" style="flex: 0 0 110px">
    <div class="row"><span class="eb" style="color: var(--ink-3)">latest from jarvis</span>
      <span class="sp"></span><span class="mono num">9 min ago</span></div>
    <span style="font-size: 17px; line-height: 1.32; letter-spacing: -.012em">
      &ldquo;Aaron paid the internet share. You are square through August.&rdquo;</span>
  </div>'''

    right = f'<span class="row" style="gap: 7px">{ic("wifi")}<span class="mono">mic here</span></span>'
    return screen("Main", "Jarvis", "m-dusk", right,
                  hero + duo + today + latest, "now")


# ===========================================================================
# TALK: the takeover. The dock's 44px mouth becomes 236px and nothing else on
# the screen competes with it, the same move the TV makes when he speaks.
# The tab bar goes: while he is talking there is nowhere else to be.
# ===========================================================================
def board_talk():
    transcript = '''
    <div class="col" style="align-items: center; gap: 15px; text-align: center">
      <span class="bd-s" style="color: var(--ink-3); font-size: 14px">
        &ldquo;what did aaron say about the internet bill&rdquo;</span>
      <span style="font-size: 21px; line-height: 1.34; letter-spacing: -.014em;
        text-wrap: pretty">He sent the $58.40 for August this morning.
        That clears the internet through the end of the month.</span>
    </div>'''

    bottom = f'''
    <div class="col" style="gap: 13px; padding-bottom: 4px">
      <div class="row" style="justify-content: center; gap: 10px">
        <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
        <span class="mono">speaking &middot; 0:04</span>
      </div>
      <div class="row" style="gap: 10px">
        <span class="pill pill-q" style="flex: 1 1 auto; min-height: 54px">
          {ic("stop")} Interrupt</span>
        <span class="pill pill-q pill-i" style="min-height: 54px; width: 54px">
          {ic("type")}</span>
      </div>
    </div>'''

    return f'''<div class="phone s-speak" style="width: {W}px; height: {H}px">
{sky("m-dusk")}
<div class="plate">
  <div class="notch"></div>
  <div class="bar"><span class="eb">answering</span><span class="sp"></span>
    <span class="pill pill-q pill-i">{ic("x")}</span></div>
  <div class="body" style="gap: 0; padding: 0 24px; justify-content: space-between">
    <div class="col" style="align-items: center; gap: 30px; padding-top: 22px">
      {orb(236, "")}
      {transcript}
    </div>
    {bottom}
  </div>
  <div class="ind"></div>
</div>
</div>'''


# ===========================================================================
# ROOM: the two real Govee lights in the bedroom and the eight real scenes
# out of homectl/scenes.py. No invented device, no invented scene.
# ===========================================================================
SCENES = [
    ("Deep work", "bright neutral", False), ("Trading", "cool blue-white", False),
    ("Wind down", "low and warm", True),    ("Movie", "backlight only", False),
    ("Workout", "bright and cold", False),  ("Evening", "warm and easy", False),
    ("Sleep", "everything off", False),     ("Night", "off, TV at its dimmest", False),
]
LIGHTS = [
    ("Chris Light Bars", "H6056", True, 22, "#ffb46b"),
    ("RGBIC TV Backlight", "H6167", True, 22, "#6020ff"),
    ("Bedroom bulb", "H6008", False, 0, None),
]


def board_room():
    cards = []
    for label, desc, on in SCENES:
        cls = "pill" if on else "pill pill-q"
        tone = "var(--ink)" if on else "var(--ink-2)"
        cards.append(f'''<span class="{cls}" style="min-height: 52px; width: auto;
          flex-direction: column; align-items: flex-start; justify-content: center;
          gap: 2px; padding: 0 14px; border-radius: 12px">
          <span style="font-size: 15px; font-weight: 600; color: {tone}">{label}</span>
          <span class="bd-s" style="font-size: 11.5px; color: var(--ink-3)">{desc}</span></span>''')

    scenes = f'''
  <div class="pod pod-t t-live" style="flex: 0 0 auto">
    <div class="row"><span class="eb">scene</span><span class="sp"></span>
      <span class="mono">wind down &middot; 6:40 pm</span></div>
    <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px">
      {"".join(cards)}
    </div>
  </div>'''

    rows = []
    for name, model, on, pct, swatch in LIGHTS:
        chip = (f'<span style="width: 15px; height: 15px; border-radius: 5px; flex: 0 0 auto;'
                f' background: {swatch}; border: 1px solid var(--line)"></span>' if swatch else
                '<span style="width: 15px; height: 15px; flex: 0 0 auto"></span>')
        dot = "var(--t-live)" if on else "var(--ink-4)"
        rows.append(f'''<div style="height: 52px">
        <span class="dot" style="background: {dot}"></span>
        <span class="col" style="flex: 1 1 auto; gap: 6px; min-width: 0">
          <span class="row"><span style="font-size: 15px; white-space: nowrap;
            overflow: hidden; text-overflow: ellipsis">{name}</span><span class="sp"></span>
            <span class="mono num">{str(pct) + "%" if on else "off"}</span></span>
          <div class="meter"><i style="width: {pct}%"></i></div></span>{chip}</div>''')

    lights = f'''
  <div class="pod" style="flex: 0 0 auto">
    <div class="row"><span class="eb">lights</span><span class="sp"></span>
      <span class="mono">govee &middot; 3 devices</span></div>
    <div class="list" style="flex: 1 1 auto">{"".join(rows)}</div>
  </div>'''

    note = '''
  <div class="pod pod-q" style="flex: 0 0 auto; padding: 9px 16px">
    <div class="row"><span class="blank">living room</span>
      <span class="bd-s" style="font-size: 12px">Hidden from Jarvis, on purpose.</span></div>
  </div>'''

    right = '<span class="pill pill-q" style="min-height: 36px; padding: 0 14px; font-size: 13px">All off</span>'
    return screen("Room", "The bedroom", "m-dusk", right,
                  scenes + lights + note, "room")


# ===========================================================================
# SCREEN: the Fire TV. The five apps firetv.py actually knows, the two inputs
# it actually switches between, and the panel brightness it actually sets.
# The plate is the Mini running /os: the TV looking back at you.
# ===========================================================================
APPS = ["Spotify", "Netflix", "YouTube", "Hulu", "Disney+"]


def board_screen():
    # The plate is the Mini running /os, drawn small: two of the gradient's own
    # masses, one pod outline, and the mouth in the corner. The TV looking back.
    plate = f'''<div style="width: 160px; height: 90px; flex: 0 0 auto; border-radius: 8px;
      border: 1px solid var(--line); overflow: hidden; position: relative; background: #060512">
      <span style="position: absolute; inset: 0; background:
        radial-gradient(54% 62% at 24% 22%, rgb(26 142 210 / .38), transparent 68%),
        radial-gradient(50% 56% at 78% 78%, rgb(230 74 34 / .30), transparent 70%)"></span>
      <span style="position: absolute; left: 10px; top: 10px; width: 56px; height: 26px;
        border-radius: 5px; border: 1px solid rgb(255 252 225 / .20)"></span>
      <span style="position: absolute; left: 10px; top: 42px; width: 34px; height: 26px;
        border-radius: 5px; border: 1px solid rgb(255 252 225 / .12)"></span>
      <span style="position: absolute; right: 9px; bottom: 8px">{orb(30, "")}</span>
    </div>'''

    onscreen = f'''
  <div class="pod pod-t t-soft" style="flex: 0 0 auto">
    <div class="row"><span class="eb">on screen</span><span class="sp"></span>
      <span class="row" style="gap: 6px"><span class="dot dot-live"></span>
      <span class="mono">awake</span></span></div>
    <div class="row" style="gap: 13px; align-items: stretch">
      {plate}
      <span class="col" style="flex: 1 1 auto; min-width: 0; justify-content: center; gap: 4px">
        <span class="hd-s">The Mini</span>
        <span class="bd-s">Jarvis OS &middot; HDMI&nbsp;1</span>
        <span class="mono" style="margin-top: 2px">fire tv &middot; 4k</span></span>
    </div>
    <div class="row" style="gap: 8px">
      <span class="pill pill-q pill-i">{ic("power")}</span>
      <span class="pill">{ic("cast")} The Mini</span>
      <span class="pill pill-q" style="padding: 0 15px; font-weight: 500">Fire TV</span>
    </div>
  </div>'''

    chips = "".join(
        f'<span class="pill pill-q" style="padding: 0 13px; font-size: 13.5px; '
        f'font-weight: 500; flex: 0 0 auto">{a}</span>' for a in APPS)
    apps = f'''
  <div class="pod" style="flex: 0 0 auto; padding: 14px 0 14px 16px">
    <div class="row" style="padding-right: 16px"><span class="eb">open an app</span>
      <span class="sp"></span><span class="mono">5 known</span></div>
    <div class="row" style="gap: 8px; overflow: hidden">{chips}</div>
  </div>'''

    def slider(label, value, pct, tint=""):
        return f'''<span class="col {tint}" style="gap: 0">
        <span class="row"><span class="bd-s">{label}</span><span class="sp"></span>
          <span class="val">{value}</span></span>
        <span class="sld"><span class="trk"><i style="width: {pct}%"></i></span>
          <span class="knb" style="left: {pct}%"></span></span></span>'''

    levels = f'''
  <div class="pod" style="flex: 0 0 auto">
    <span class="eb">levels</span>
    {slider("Volume", "18", 18, "t-soft")}
    {slider("Panel brightness", "102 / 255", 40, "t-data")}
  </div>'''

    right = f'<span class="row" style="gap: 7px">{ic("wifi")}<span class="mono">reachable</span></span>'
    return screen("Screen", "The TV", "m-dusk", right,
                  onscreen + apps + levels, "screen")


# ===========================================================================
# SETUP: the ten rows of homectl/settings.py, in his words, at 44px each.
# Mornings shows the alarm and announcements; the rest of the schema is one
# scroll below, which is what a settings page is.
# ===========================================================================
def board_setup():
    def slider(label, value, pct):
        return f'''<span class="col" style="gap: 0">
        <span class="row"><span class="bd-s">{label}</span><span class="sp"></span>
          <span class="val" style="color: var(--tint)">{value}</span></span>
        <span class="sld"><span class="trk"><i style="width: {pct}%"></i></span>
          <span class="knb" style="left: {pct}%"></span></span></span>'''

    def row(label, value, control=""):
        return f'''<div class="row" style="min-height: 44px">
        <span class="col" style="gap: 1px; min-width: 0; flex: 1 1 auto">
          <span style="font-size: 15px">{label}</span>
          <span class="bd-s" style="color: var(--ink-3); font-size: 12.5px">{value}</span></span>
        {control}</div>'''

    seg = ''.join(
        f'<span class="pill{"" if on else " pill-q"}" style="flex: 1 1 0; min-height: 44px;'
        f' padding: 0; font-size: 13.5px; border-radius: 10px">{name}</span>'
        for name, on in [("ElevenLabs", True), ("Local", False), ("macOS", False)])

    voice = f'''
  <div class="pod pod-t t-self pod-set">
    <span class="eb">his voice</span>
    <div class="row" style="gap: 6px">{seg}</div>
    {slider("Speaking speed", "1.12x", 84)}
  </div>'''

    ears = f'''
  <div class="pod pod-t t-data pod-set">
    <span class="eb">his ears</span>
    {slider("Wake sensitivity", "0.50", 50)}
    {row("Follow-up window", "Reply without saying his name again",
         '<span class="val">8s</span>')}
    {row("Microphone", "Other phones open as viewers",
         '<span class="pill pill-q" style="min-height: 36px; padding: 0 13px; font-size: 12.5px">This phone</span>')}
  </div>'''

    mornings = f'''
  <div class="pod pod-t t-live pod-set">
    <span class="eb">mornings</span>
    {row("Morning alarm", "Weekdays &middot; 8:30 &middot; TV back on the Mini",
         '<span class="tgl on"></span>')}
    {row("Spoken announcements", "He speaks up about texts and events",
         '<span class="tgl on"></span>')}
  </div>'''

    right = '<span class="mono" style="color: var(--up)">saved</span>'
    return screen("Setup", "Setup", "m-dusk", right, voice + ears + mornings, "setup")


# ===========================================================================
# STATES: the dock is the whole interface most of the time, so this is what
# it looks like in every state ears.py can put it in.
# ===========================================================================
STATES = [
    ("s-gone", "Disconnected", "The websocket dropped. The mouth is still there and the "
     "colour is out of it, the same read the TV gives.",
     ("no link", "reconnecting&hellip;", False, "off")),
    ("", "Idle", "The wake word model is running on this phone. This is 99% of the day.",
     ("listening", "for &ldquo;hey jarvis&rdquo;", False, "")),
    ("s-wake", "Wake", "He heard his name. A 660&rarr;880Hz chime plays and the halo jumps.",
     ("yes?", "go ahead", False, "")),
    ("s-listen", "Capturing", "Streaming 16kHz PCM in 80ms packets. The bars are the real level.",
     ("listening", "&ldquo;turn the bars down to twenty&rdquo;", True, "")),
    ("s-think", "Thinking", "The turn closed and he has not started answering. Everything speeds up.",
     ("thinking", "&ldquo;turn the bars down to twenty&rdquo;", False, "")),
    ("s-speak", "Answering", "Speaking out of this phone, so the browser can cancel its own echo. "
     "Tap to take it full screen.",
     ("answering", "Bars are at twenty percent.", True, "")),
]


def board_states():
    cells = []
    for state, name, why, (eb, sub, lvl, dcls) in STATES:
        cells.append(f'''<div class="col" style="gap: 0">
        <div class="row {state}" style="gap: 20px; align-items: center; height: 104px">
          {orb(88, "")}
          <span class="col" style="gap: 5px; min-width: 0">
            <span class="hd-s">{name}</span>
            <span class="bd-s" style="color: var(--ink-3); max-width: 30ch">{why}</span></span>
        </div>
        <div class="{state}" style="margin-top: 14px">
          {dock(state, eb, sub, lvl, dcls).replace('class="dock', 'style="margin: 0" class="dock')}
        </div></div>''')

    return f'''<div class="phone" style="width: 1120px; height: 700px">
{sky("m-dusk")}
<div style="position: absolute; inset: 0; z-index: 5; padding: 40px 40px 36px;
  display: flex; flex-direction: column; gap: 26px">
  <div class="col" style="gap: 8px">
    <span class="eb">the dock, in every state</span>
    <span class="hd">The orb is chrome now, not a screen.</span>
    <span class="bd" style="max-width: 92ch; font-size: 15px">It sits above the tabs on all four
      tabs and never leaves. Small always, huge only when he is actually talking. Each state below
      is a real one out of ears.py, with the copy the dock shows and the reason it exists.</span>
  </div>
  <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 30px 34px; flex: 1 1 auto">
    {"".join(cells)}
  </div>
</div>
</div>'''


# ===========================================================================
# KIT: what a phone changes about the TV's system, and nothing else.
# ===========================================================================
def board_kit():
    typ = [("dsp", "32 / 1.02 / -.028 / 600", "Good evening."),
           ("hd", "24 / 1.1 / -.02 / 600", "The bedroom"),
           ("hd-s", "19 / 1.2 / -.015 / 500", "Wind Down"),
           ("bd", "16 / 1.42 / ink-2", "Two lights at 22%."),
           ("bd-s", "13.5 / 1.35 / ink-2", "In 24 min &middot; 8:12 PM"),
           ("mono", "10.5 / .11em / upper / ink-3", "govee &middot; 3 devices")]
    type_rows = "".join(
        f'<div style="height: 46px"><span class="mono" style="flex: 0 0 74px">.{c}</span>'
        f'<span class="{c}" style="flex: 1 1 auto">{s}</span>'
        f'<span class="mono num" style="flex: 0 0 auto">{m}</span></div>' for c, m, s in typ)

    tints = "".join(
        f'<div class="col t-{k}" style="gap: 8px"><span style="height: 44px; border-radius: 10px;'
        f' background: var(--tint)"></span><span class="eb">{k}</span>'
        f'<span class="bd-s" style="font-size: 12px; color: var(--ink-3)">{d}</span></div>'
        for k, d in [("live", "happening now"), ("data", "numbers"),
                     ("soft", "media and talk"), ("self", "Jarvis himself")])

    controls = f'''<div class="row" style="gap: 10px; flex-wrap: wrap">
      <span class="pill">{ic("spark")} Primary</span>
      <span class="pill pill-q">Quiet</span>
      <span class="pill pill-g">{ic("chev")} Ghost</span>
      <span class="pill pill-q pill-i">{ic("power")}</span>
      <span class="tgl on"></span><span class="tgl"></span>
      <span class="blank">a gap, not a guess</span></div>'''

    band = ('<span style="display: block; border: 1px dashed var(--line-loud); border-radius: 6px;'
            ' font-family: var(--mono); font-size: 10px; letter-spacing: .1em; text-transform: uppercase;'
            ' color: var(--ink-3); text-align: center; line-height: 1.9">')

    return f'''<div class="phone" style="width: 1120px; height: 880px">
{sky("m-dusk")}
<div style="position: absolute; inset: 0; z-index: 5; padding: 40px;
  display: flex; flex-direction: column; gap: 26px">
  <div class="col" style="gap: 8px">
    <span class="eb">the kit</span>
    <span class="hd">Four things change for a phone. Nothing else does.</span>
  </div>
  <div style="display: grid; grid-template-columns: 1fr 372px; gap: 26px; flex: 1 1 auto; min-height: 0">
    <div class="col" style="gap: 20px">
      <div class="pod">
        <div class="row"><span class="eb">type, stepped down from the tv</span><span class="sp"></span>
          <span class="mono">300mm, not 3m</span></div>
        <div class="list">{type_rows}</div>
      </div>
      <div class="pod">
        <span class="eb">the taxonomy, unchanged</span>
        <div style="display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px">{tints}</div>
      </div>
      <div class="pod">
        <span class="eb">controls, none under 44px</span>
        {controls}
      </div>
    </div>
    <div class="col" style="gap: 20px">
      <div class="pod" style="flex: 1 1 auto">
        <span class="eb">the frame, 390 &times; 844</span>
        <div class="col" style="gap: 7px; flex: 1 1 auto">
          {band}58 &mdash; left empty for the status bar</span>
          <span style="display: block; height: 46px; border: 1px solid var(--line); border-radius: 6px;
            font-family: var(--mono); font-size: 10px; letter-spacing: .1em; text-transform: uppercase;
            color: var(--ink-2); text-align: center; line-height: 4.4">46 &mdash; the bar</span>
          <span style="display: flex; flex: 1 1 auto; align-items: center; justify-content: center;
            border: 1px solid var(--line); border-radius: 6px; font-family: var(--mono); font-size: 10px;
            letter-spacing: .1em; text-transform: uppercase; color: var(--ink-2)">576 &mdash; the body, 20px gutters</span>
          <span style="display: block; height: 60px; border: 1px solid var(--line); border-radius: 100px;
            font-family: var(--mono); font-size: 10px; letter-spacing: .1em; text-transform: uppercase;
            color: var(--ink-2); text-align: center; line-height: 5.8">60 &mdash; the dock</span>
          <span style="display: block; height: 62px; border: 1px solid var(--line); border-radius: 6px;
            font-family: var(--mono); font-size: 10px; letter-spacing: .1em; text-transform: uppercase;
            color: var(--ink-2); text-align: center; line-height: 6">62 &mdash; four tabs, 97 wide each</span>
          {band}30 &mdash; left empty for the home indicator</span>
        </div>
        <span class="bd-s" style="font-size: 12.5px">The dashed bands stay empty. The phone paints
          its own status bar and home indicator on top, and a drawn copy would sit under the real one.</span>
      </div>
      <div class="pod pod-q">
        <span class="eb">icons</span>
        <div class="row" style="gap: 15px; flex-wrap: wrap; color: var(--ink-2)">
          {"".join(ic(n) for n in ["home", "bulb", "tv", "gear", "mic", "clock", "sun", "moon",
                                    "bell", "spark", "play", "pause", "next", "power", "vol",
                                    "cast", "wifi", "wave", "type", "stop"])}
        </div>
        <span class="bd-s" style="font-size: 12.5px">Stroked, 24px grid, 1.6 weight, one style.
          No emoji anywhere in this app.</span>
      </div>
    </div>
  </div>
</div>
</div>'''


def main():
    print("phone boards:")
    write("Main", board_now())
    write("Talk", board_talk())
    write("Room", board_room())
    write("Screen", board_screen())
    write("Setup", board_setup())
    write("States", board_states(), preview=(1120, 700))
    write("Kit", board_kit(), preview=(1120, 880))


if __name__ == "__main__":
    main()
