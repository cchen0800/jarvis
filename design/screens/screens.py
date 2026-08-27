#!/usr/bin/env python3
"""Every Jarvis OS artboard. Run me, then re-seed the canvas."""
from build import write, rail, top, bottom, icon, FACE

SKY = ('<div class="sky"><span class="m1"></span><span class="m2"></span>'
       '<span class="m3"></span><span class="m4"></span></div>')
GRAIN = '<span class="grain"></span>'

WAVE = '''<svg class="wave" viewBox="0 0 520 44" fill="none" aria-hidden="true">
  <defs><linearGradient id="wg" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#f4633c" stop-opacity="0"/>
    <stop offset=".22" stop-color="#f4633c"/><stop offset=".5" stop-color="#fccce4"/>
    <stop offset=".78" stop-color="#2b7cc1"/>
    <stop offset="1" stop-color="#2b7cc1" stop-opacity="0"/></linearGradient></defs>
  <path d="M0 22c40 0 44-13 70-13s32 20 62 20 38-22 68-22 40 18 68 18 36-16 66-16 40 13 70 13 42-8 76-8"
    stroke="url(#wg)" stroke-width="2" stroke-linecap="round"/>
</svg>'''

SKY_PROP = ('"sky":{"editor":"enum","options":["dawn","day","dusk","night"],'
            '"default":"dusk","section":"Background"}')
SKY_LOGIC = ("  renderVals() {\n"
             "    return { cls: 'sky-' + (this.props.sky ?? 'dusk') };\n  }")

STATE_PROP = ('"state":{"editor":"enum","options":["idle","listening","speaking"],'
              '"default":"speaking","section":"State"},'
              '"sky":{"editor":"enum","options":["dawn","day","dusk","night"],'
              '"default":"dusk","section":"Background"}')
STATE_LOGIC = ("  renderVals() {\n"
               "    const s = this.props.state ?? 'speaking';\n"
               "    return { cls: 's-' + s + ' sky-' + (this.props.sky ?? 'dusk'),\n"
               "             label: s };\n  }")

PANEL_CSS = '''
  .page { position: absolute; left: 200px; right: 26px; top: 92px; bottom: 78px;
    z-index: 6; display: flex; flex-direction: column; }
  .ph { display: flex; align-items: baseline; gap: 16px; }
  .ph h1 { margin: 0; font-size: 34px; font-weight: 600; letter-spacing: -.03em; }
  .ph .sub { font-size: 14px; color: var(--tx2); }
  .pnl { padding: 16px 18px; }
  .pnl .k { display: flex; align-items: center; gap: 8px; }
  .pnl .k svg { width: 14px; height: 14px; color: var(--tx3); }
  .bottom .dim { color: rgb(244 233 234 / .22); }
'''

# ------------------------------------------------------------------ 1. Home
QA = [("film", "Movie mode"), ("spark", "Deep work"), ("moon", "Wind down"),
      ("bulb", "Lights out"), ("media", "Play music"), ("clock", "Set a timer")]
qa = "".join(f'<span class="qa">{icon(k)}<em>{t}</em></span>' for k, t in QA)

home = f'''{SKY}{GRAIN}
{rail("home")}
{top()}

<div class="hero">
  <div class="hi">Good evening, Chris</div>
  <h1>How can I help?</h1>
  {WAVE}
</div>

<div class="glass upnext">
  <div class="k">Upcoming</div>
  <div class="ev"><i style="background:#f4633c"></i><span class="et">10:00</span>
    <span class="en">Team standup</span><span class="ew">in 18m</span></div>
  <div class="ev"><i style="background:#fccce4"></i><span class="et">13:00</span>
    <span class="en">Sherwood / EA sync</span><span class="ew">in 3h 18m</span></div>
  <div class="ev"><i style="background:#2b7cc1"></i><span class="et">17:30</span>
    <span class="en">Rehab &amp; skate</span><span class="ew">in 7h 48m</span></div>
</div>

<div class="glass ask">
  <div class="al">{icon("spark")}<span>Ask anything</span></div>
  <div class="ai">Say &ldquo;hey Jarvis&rdquo;, or type&hellip;</div>
  <div class="chips">
    <span class="chip">What did I miss?</span>
    <span class="chip">How is the book doing?</span>
    <span class="chip">Dim it for a film</span>
  </div>
</div>

<div class="col">
  <div class="glass pnl">
    <div class="k">{icon("bulb")} Environment</div>
    <div class="egrid">
      <span class="cell on"><em>Bars</em><b>On &middot; 62%</b></span>
      <span class="cell on"><em>Backlight</em><b>On &middot; 80%</b></span>
      <span class="cell on"><em>Lamp</em><b>On &middot; 40%</b></span>
      <span class="cell"><em>Bulb</em><b>Off</b></span>
    </div>
  </div>

  <div class="glass pnl">
    <div class="k">{icon("media")} Now playing</div>
    <div class="nprow">
      <span class="art"></span>
      <span class="nplines"><b>Weightless</b><em>Marconi Union</em></span>
    </div>
    <div class="bar"><span></span></div>
    <div class="times"><span>1:45</span><span>5:07</span></div>
  </div>

  <div class="glass pnl">
    <div class="k">{icon("systems")} Today</div>
    <div class="sgrid">
      <span><em>Spend</em><b>$1.84</b></span>
      <span><em>Kalshi</em><b class="pos">+$42</b></span>
      <span><em>Held</em><b>2</b></span>
      <span><em>Mini</em><b class="pos">Up</b></span>
    </div>
  </div>
</div>

<div class="quick">{qa}</div>
{bottom("Listening", "Home", "HomePod", "Connected", "38%")}'''

home_css = '''
  .hero { position: absolute; left: 200px; right: 350px; top: 96px; z-index: 6;
    display: flex; flex-direction: column; align-items: center; }
  .hi { font-size: 15px; color: var(--tx2); }
  h1 { margin: 12px 0 0; font-size: 54px; font-weight: 600; letter-spacing: -.035em; }
  .wave { width: 380px; height: 40px; margin-top: 20px; opacity: .9; }

  .upnext { position: absolute; left: 200px; top: 300px; width: 214px;
    padding: 18px; z-index: 6; }
  .ev { display: grid; grid-template-columns: 6px 1fr; gap: 4px 10px;
    margin-top: 16px; align-items: baseline; }
  .ev i { width: 6px; height: 6px; border-radius: 50%; grid-row: span 3;
    align-self: start; margin-top: 6px; }
  .et { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10.5px;
    letter-spacing: .12em; color: var(--tx3); }
  .en { font-size: 14.5px; font-weight: 500; }
  .ew { font-size: 11.5px; color: var(--tx3); }

  .ask { position: absolute; left: 438px; top: 300px; width: 482px;
    padding: 20px 22px; z-index: 6; }
  .al { display: flex; align-items: center; gap: 9px; font-size: 13.5px;
    color: var(--tx2); }
  .al svg { width: 15px; height: 15px; color: var(--pink); }
  .ai { font-size: 19px; color: var(--tx3); margin-top: 18px; padding-bottom: 20px;
    border-bottom: 1px solid var(--line2); }
  .chips { display: flex; gap: 8px; margin-top: 16px; flex-wrap: wrap; }
  .chip { font-size: 12.5px; color: var(--tx2); border: 1px solid var(--line);
    border-radius: 100px; padding: 6px 13px; }

  .col { position: absolute; right: 26px; top: 92px; width: 306px; z-index: 6;
    display: flex; flex-direction: column; gap: 14px; }
  .pnl { padding: 16px 18px; }
  .pnl .k { display: flex; align-items: center; gap: 8px; }
  .pnl .k svg { width: 14px; height: 14px; color: var(--tx3); }

  .egrid { display: grid; grid-template-columns: 1fr 1fr; gap: 9px; margin-top: 14px; }
  .cell { border: 1px solid var(--line2); border-radius: 11px; padding: 10px 12px;
    display: flex; flex-direction: column; gap: 4px; }
  .cell em { font-style: normal; font-size: 11.5px; color: var(--tx3); }
  .cell b { font-size: 13px; font-weight: 500; }
  .cell.on { background: rgb(252 204 228 / .07); border-color: rgb(252 204 228 / .18); }

  .nprow { display: flex; align-items: center; gap: 12px; margin-top: 14px; }
  .art { width: 44px; height: 44px; border-radius: 8px; flex: 0 0 auto;
    background: linear-gradient(150deg, var(--azure), var(--ink2)); }
  .nplines { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  .nplines b { font-size: 15px; font-weight: 600; }
  .nplines em { font-style: normal; font-size: 12.5px; color: var(--tx2); }
  .bar { height: 3px; border-radius: 3px; background: rgb(244 233 234 / .13);
    margin-top: 14px; overflow: hidden; }
  .bar span { display: block; height: 100%; width: 34%; border-radius: 3px;
    background: linear-gradient(90deg, var(--coral), var(--pink)); }
  .times { display: flex; justify-content: space-between; margin-top: 7px;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10px;
    letter-spacing: .1em; color: var(--tx3); }

  .sgrid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px;
    margin-top: 14px; }
  .sgrid span { display: flex; flex-direction: column; gap: 5px; }
  .sgrid em { font-style: normal; font-size: 10.5px; color: var(--tx3); }
  .sgrid b { font-size: 15px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .pos { color: #7fd6a2; }

  .quick { position: absolute; left: 200px; right: 26px; bottom: 82px; z-index: 6;
    display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 10px; }
  .qa { display: flex; flex-direction: column; align-items: center; gap: 8px;
    padding: 14px 6px; border: 1px solid var(--line2); border-radius: 13px;
    background: rgb(244 233 234 / .03); }
  .qa svg { width: 20px; height: 20px; color: var(--pink); }
  .qa em { font-style: normal; font-size: 12px; color: var(--tx2); }
  .bottom .dim { color: rgb(244 233 234 / .22); }
'''
write("Main", home, home_css, props=SKY_PROP, logic=SKY_LOGIC, cls_hole=True)

# -------------------------------------------------------------- 2. Presence
presence = f'''{SKY}{GRAIN}
<div class="face big">{FACE}</div>
<div class="pmark">Jarvis</div>
<div class="pclock"><b>9:42</b><span>Thursday, August 27</span></div>
<div class="pstate"><span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>{{{{label}}}}</div>
<div class="pscene">Deep work &middot; 4 lights &middot; 62%</div>'''

presence_css = '''
  /* Presence is lean-back: no rail, no panels. The face and the time only.
     The frame is the orb's own foot colour, so the face has no edges. */
  .face.big { left: 50%; top: 50%; width: 300px; height: 520px;
    margin: -260px 0 0 -150px; }
  .pmark { position: absolute; top: 34px; left: 44px; z-index: 8; font-size: 19px;
    font-weight: 600; letter-spacing: -.02em; color: var(--tx2); }
  .pclock { position: absolute; top: 30px; right: 44px; z-index: 8; text-align: right; }
  .pclock b { display: block; font-size: 40px; font-weight: 600; letter-spacing: -.03em;
    line-height: 1; font-variant-numeric: tabular-nums; }
  .pclock span { font-size: 12px; color: var(--tx3); }
  .pstate { position: absolute; left: 50%; bottom: 66px; transform: translateX(-50%);
    z-index: 8; display: flex; align-items: center; gap: 12px;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 11px;
    letter-spacing: .22em; text-transform: uppercase; color: var(--tx2); }
  .lvl { display: flex; align-items: flex-end; gap: 3px; height: 15px; }
  .lvl i { width: 3px; border-radius: 2px; background: var(--pink);
    animation: lv .7s ease-in-out infinite alternate; }
  .lvl i:nth-child(1) { height: 5px;  animation-delay: -.42s; }
  .lvl i:nth-child(2) { height: 11px; animation-delay: -.16s; }
  .lvl i:nth-child(3) { height: 8px;  animation-delay: -.60s; }
  .lvl i:nth-child(4) { height: 13px; animation-delay: -.30s; }
  .lvl i:nth-child(5) { height: 6px;  animation-delay: -.05s; }
  .s-idle .lvl i { animation: none; background: var(--tx3); }
  .pscene { position: absolute; left: 50%; bottom: 34px; transform: translateX(-50%);
    z-index: 8; font-size: 12.5px; color: var(--tx3); }
'''
write("Presence", presence, presence_css, props=STATE_PROP, logic=STATE_LOGIC,
      cls_hole=True)

# ---------------------------------------------------------- 3. Conversation
convo = f'''{SKY}{GRAIN}
{rail("home")}
{top()}
<div class="face conv">{FACE}</div>

<div class="talk">
  <div class="turn you"><span class="tk">You</span>
    <span class="tt">Turn the lights down and put something on that isn&rsquo;t words.</span></div>
  <div class="turn me"><span class="tk">Jarvis</span>
    <span class="tt">Bedroom is down to forty percent and I&rsquo;ve started Weightless
      on the HomePod. Want the bars off too?</span></div>
</div>

<div class="tools">
  <span class="tool"><b>lights.set</b><em>bedroom &middot; 40%</em><i>0.4s</i></span>
  <span class="tool"><b>music.play</b><em>Weightless</em><i>1.1s</i></span>
</div>

<div class="live"><span class="dot"></span>0:38 live &middot; closes at 0:45 quiet</div>
{bottom("Speaking", "Conversation", "Phone", "Barge-in on", "38%")}'''

convo_css = '''
  .face.conv { left: 232px; top: 50%; width: 190px; height: 330px;
    margin-top: -190px; }
  .talk { position: absolute; left: 476px; right: 40px; top: 130px; z-index: 6;
    display: flex; flex-direction: column; gap: 28px; }
  .turn { display: flex; flex-direction: column; gap: 10px; padding-left: 16px;
    border-left: 2px solid var(--line); }
  .tk { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10px;
    letter-spacing: .22em; text-transform: uppercase; color: var(--tx3); }
  .tt { font-size: 18px; line-height: 1.45; color: var(--tx2); text-wrap: pretty; }
  .turn.me { border-left-color: var(--pink); }
  .turn.me .tk { color: var(--pink); }
  .turn.me .tt { font-size: 27px; font-weight: 500; letter-spacing: -.02em;
    line-height: 1.36; color: var(--tx); }
  .tools { position: absolute; left: 476px; bottom: 96px; z-index: 6;
    display: flex; gap: 10px; }
  .tool { display: inline-flex; align-items: center; gap: 11px; border-radius: 100px;
    border: 1px solid var(--line); padding: 8px 15px;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10.5px;
    letter-spacing: .08em; }
  .tool b { color: var(--pink); font-weight: 500; }
  .tool em { font-style: normal; color: var(--tx2); }
  .tool i { font-style: normal; color: var(--tx3); }
  .live { position: absolute; right: 40px; bottom: 96px; z-index: 6;
    display: flex; align-items: center; gap: 10px;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10.5px;
    letter-spacing: .16em; text-transform: uppercase; color: var(--tx3); }
  .live .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--coral);
    animation: lv2 1.3s ease-in-out infinite; }
  @keyframes lv2 { 50% { opacity: .25; } }
  .bottom .dim { color: rgb(244 233 234 / .22); }
'''
write("Conversation", convo, convo_css, stage_cls="s-speaking sky-dusk")

# --------------------------------------------------------- 4. Morning brief
brief = f'''{SKY}{GRAIN}
{rail("home")}
{top("8:34", "Thursday, August 27")}
<div class="face bf">{FACE}</div>

<div class="bhead"><div class="k">Morning brief</div><h1>Good morning, Chris.</h1></div>
<p class="btext">Two messages came in overnight, both from Aaron about the utilities
split. Your Kalshi book closed up forty-two dollars yesterday. Nothing on the calendar
before eleven, so the morning is yours. One thing worth doing first: last week&rsquo;s
Sherwood timesheet is still open.</p>

<div class="glass held">
  <div class="k">Held while you slept</div>
  <div class="m"><b>Aaron</b><em>Sent the August water bill, your half is $31</em><i>01:14</i></div>
  <div class="m"><b>Aaron</b><em>Also the internet renews Friday</em><i>01:16</i></div>
</div>

<div class="bstrip">
  <span class="bt"><em>Woke into</em><b>Deep work</b><i>Alarm 08:30</i></span>
  <span class="bt"><em>Kalshi</em><b>$4,182.50</b><i class="pos">+$42.10</i></span>
  <span class="bt"><em>Net worth</em><b>$96,410</b><i class="pos">+$2,240</i></span>
  <span class="bt"><em>Bills open</em><b>3</b><i>$412 due</i></span>
</div>
{bottom("Reading your brief", "Morning brief", "TV", "HDMI 1", "38%")}'''

brief_css = '''
  .face.bf { left: 214px; top: 116px; width: 132px; height: 228px; }
  .bhead { position: absolute; left: 386px; top: 122px; z-index: 6; }
  .bhead h1 { margin: 12px 0 0; font-size: 42px; font-weight: 600;
    letter-spacing: -.03em; }
  .btext { position: absolute; left: 386px; top: 226px; width: 520px; z-index: 6;
    margin: 0; font-size: 21px; line-height: 1.48; color: rgb(244 233 234 / .88);
    text-wrap: pretty; }
  .held { position: absolute; right: 26px; top: 116px; width: 274px; padding: 16px 18px;
    z-index: 6; }
  .m { display: flex; flex-direction: column; gap: 4px; margin-top: 14px;
    padding-left: 12px; border-left: 2px solid rgb(244 99 60 / .5); }
  .m b { font-size: 13px; font-weight: 600; }
  .m em { font-style: normal; font-size: 12.5px; line-height: 1.4; color: var(--tx2); }
  .m i { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 9.5px; letter-spacing: .12em; color: var(--tx3); }
  .bstrip { position: absolute; left: 386px; right: 26px; bottom: 92px; z-index: 6;
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
  .bt { display: flex; flex-direction: column; gap: 6px; padding-left: 14px;
    border-left: 1px solid var(--line); }
  .bt em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 9.5px; letter-spacing: .2em; text-transform: uppercase; color: var(--tx3); }
  .bt b { font-size: 21px; font-weight: 600; font-variant-numeric: tabular-nums; }
  .bt i { font-style: normal; font-size: 12px; color: var(--tx2); }
  .pos { color: #7fd6a2; }
  .bottom .dim { color: rgb(244 233 234 / .22); }
'''
write("MorningBrief", brief, brief_css, stage_cls="s-speaking sky-dawn")

# --------------------------------------------------------------- 5. Ambient
ambient = f'''{SKY}{GRAIN}
<div class="face amb">{FACE}</div>
<div class="abig"><b>2:41</b><span>Thursday, August 27</span></div>
<div class="afacts">
  <div class="ar"><em>Room</em><b>Wind down</b></div>
  <div class="ar"><em>Lights</em><b>1 on &middot; 12% &middot; 2200K</b></div>
  <div class="ar"><em>Quiet</em><b>Until 08:00</b></div>
  <div class="ar"><em>Alarm</em><b>08:30 &middot; weekdays</b></div>
  <div class="ar"><em>Held</em><b>2 messages</b></div>
</div>'''

ambient_css = '''
  /* Ambient is the room just being a room. Nothing brighter than the lamp,
     nothing that asks to be acted on. Half the contrast of every other screen. */
  .stage { background: #07061a; }
  .face.amb { right: -120px; bottom: -190px; width: 460px; height: 800px;
    opacity: .40; }
  .abig { position: absolute; left: 84px; top: 236px; z-index: 8; }
  .abig b { display: block; font-size: 156px; font-weight: 600; letter-spacing: -.055em;
    line-height: .86; color: rgb(244 233 234 / .52);
    font-variant-numeric: tabular-nums; }
  .abig span { display: block; margin-top: 22px;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 12px;
    letter-spacing: .3em; text-transform: uppercase; color: rgb(244 233 234 / .26); }
  .afacts { position: absolute; right: 110px; top: 250px; width: 340px; z-index: 8;
    display: flex; flex-direction: column; }
  .ar { display: flex; align-items: baseline; gap: 18px; padding: 15px 0;
    border-bottom: 1px solid rgb(244 233 234 / .05); }
  .ar em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10px; letter-spacing: .22em; text-transform: uppercase;
    color: rgb(244 233 234 / .24); width: 84px; flex: 0 0 auto; }
  .ar b { font-size: 17px; font-weight: 400; color: rgb(244 233 234 / .60); }
'''
write("Ambient", ambient, ambient_css, stage_cls="sky-night")

# ----------------------------------------------------------------- 6. Night
night = '''<span class="ember"></span>
<div class="nt">2:41</div>
<div class="nl">Night &middot; 2 held until morning &middot; alarm 08:30</div>'''
night_css = '''
  /* The blackout. This frame is painted first, then the TV goes into standby,
     so it is what shows when the panel comes back. Nothing may light the room. */
  .stage { background: #000; }
  .ember { position: absolute; left: 50%; top: 50%; width: 300px; height: 520px;
    margin: -260px 0 0 -150px; border-radius: 999px; filter: blur(76px); opacity: .16;
    background: linear-gradient(180deg, #f4633c, #8f9cd6 40%, #0365a7 60%, #090822 100%);
    animation: slow 15s ease-in-out infinite; }
  @keyframes slow { 50% { opacity: .07; transform: scale(1.06); } }
  .nt { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
    z-index: 8; font-size: 86px; font-weight: 400; letter-spacing: -.04em;
    color: rgb(244 233 234 / .11); font-variant-numeric: tabular-nums; }
  .nl { position: absolute; left: 50%; top: 59%; transform: translateX(-50%);
    z-index: 8; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10.5px; letter-spacing: .26em; text-transform: uppercase;
    color: rgb(244 233 234 / .08); white-space: nowrap; }
'''
write("Night", night, night_css)

# ----------------------------------------------------------------- 7. Rooms
LIGHTS = [("Light bars", "On", "62%", "2700K", True),
          ("TV backlight", "On", "80%", "RGBIC", True),
          ("Desk lamp", "On", "40%", "2200K", True),
          ("Corner bulb", "Off", "", "", False),
          ("Strip", "On", "35%", "Warm", True)]
cards = "".join(
    f'<div class="lc glass {"on" if on else ""}"><span class="ln">{n}</span>'
    f'<span class="lv">{v}</span><span class="ls">{b}{" &middot; " + k if k else ""}</span>'
    f'<span class="dial" style="--p:{b or "0%"}"></span></div>'
    for n, v, b, k, on in LIGHTS)
SCENES = ["Deep work", "Evening", "Wind down", "Movie", "Night", "Bright"]
scenes = "".join(f'<span class="sc{" cur" if s == "Deep work" else ""}">{s}</span>'
                 for s in SCENES)

rooms = f'''{SKY}{GRAIN}
{rail("rooms")}
{top()}
<div class="page">
  <div class="ph"><h1>Bedroom</h1><span class="sub">5 lights &middot; TV awake &middot; HomePod on AirPlay</span></div>
  <div class="lgrid">{cards}</div>
  <div class="k scl">Saved looks</div>
  <div class="scenes">{scenes}</div>
  <div class="dev">
    <span class="dv glass">{icon("tv")}<b>Fire TV</b><em>Awake &middot; HDMI 1</em></span>
    <span class="dv glass">{icon("speaker")}<b>HomePod</b><em>AirPlay &middot; vol 38</em></span>
    <span class="dv glass">{icon("mic")}<b>Phone mic</b><em>Streaming 16 kHz</em></span>
  </div>
</div>
{bottom("Idle", "Rooms", "HomePod", "Connected", "38%")}'''

rooms_css = PANEL_CSS + '''
  .lgrid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 12px;
    margin-top: 22px; }
  .lc { padding: 16px; display: flex; flex-direction: column; gap: 6px;
    position: relative; overflow: hidden; }
  .lc .ln { font-size: 13px; color: var(--tx2); }
  .lc .lv { font-size: 22px; font-weight: 600; }
  .lc .ls { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10px;
    letter-spacing: .12em; color: var(--tx3); }
  .lc .dial { position: absolute; left: 0; right: 0; bottom: 0; height: 3px;
    background: rgb(244 233 234 / .10); }
  .lc.on .dial::after { content: ""; position: absolute; left: 0; top: 0; bottom: 0;
    width: var(--p); background: linear-gradient(90deg, var(--coral), var(--pink)); }
  .lc.on { background: rgb(252 204 228 / .06); border-color: rgb(252 204 228 / .16); }
  .scl { margin-top: 30px; }
  .scenes { display: flex; gap: 9px; margin-top: 14px; flex-wrap: wrap; }
  .sc { font-size: 13px; color: var(--tx2); border: 1px solid var(--line);
    border-radius: 100px; padding: 8px 17px; }
  .sc.cur { background: rgb(252 204 228 / .10); border-color: rgb(252 204 228 / .3);
    color: var(--tx); }
  .dev { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
    margin-top: auto; }
  .dv { display: flex; align-items: center; gap: 12px; padding: 14px 16px; }
  .dv svg { width: 20px; height: 20px; color: var(--pink); flex: 0 0 auto; }
  .dv b { font-size: 14px; font-weight: 600; }
  .dv em { font-style: normal; font-size: 12px; color: var(--tx3); margin-left: auto; }
'''
write("Rooms", rooms, rooms_css, stage_cls="sky-day")

# ----------------------------------------------------------------- 8. Media
media = f'''{SKY}{GRAIN}
{rail("media")}
{top()}
<div class="page mpage">
  <div class="mrow">
    <span class="mart"></span>
    <div class="mmeta">
      <div class="k">Now playing &middot; HomePod</div>
      <h1 class="mt">Weightless</h1>
      <div class="ma">Marconi Union</div>
      <div class="mal">Ambient Transmissions Vol. 2</div>
      <div class="bar"><span></span></div>
      <div class="times"><span>1:45</span><span>5:07</span></div>
      <div class="mpills"><span class="chip">Ducks while listening</span>
        <span class="chip">Deep work</span><span class="chip">Vol 38</span></div>
    </div>
  </div>
  <div class="k qn">Up next</div>
  <div class="queue">
    <span class="q"><b>Substrata</b><em>Biosphere</em><i>6:12</i></span>
    <span class="q"><b>An Ending (Ascent)</b><em>Brian Eno</em><i>4:24</i></span>
    <span class="q"><b>Rhubarb</b><em>Aphex Twin</em><i>7:41</i></span>
  </div>
</div>
{bottom("Idle", "Media", "HomePod", "AirPlay", "38%")}'''

media_css = PANEL_CSS + '''
  .mrow { display: flex; align-items: center; gap: 40px; margin-top: 10px; }
  .mart { width: 240px; height: 240px; border-radius: 10px; flex: 0 0 auto;
    background: linear-gradient(150deg, #2b7cc1, #1b1323 70%);
    box-shadow: 0 28px 70px rgb(0 0 0 / .55); }
  .mmeta { min-width: 0; }
  .mt { margin: 12px 0 0; font-size: 48px; font-weight: 600; letter-spacing: -.035em;
    line-height: 1.02; }
  .ma { font-size: 21px; color: rgb(244 233 234 / .78); margin-top: 10px; }
  .mal { font-size: 13.5px; color: var(--tx3); margin-top: 6px; }
  .bar { height: 3px; border-radius: 3px; background: rgb(244 233 234 / .13);
    margin-top: 26px; overflow: hidden; max-width: 520px; }
  .bar span { display: block; height: 100%; width: 34%; border-radius: 3px;
    background: linear-gradient(90deg, var(--coral), var(--pink)); }
  .times { display: flex; justify-content: space-between; max-width: 520px;
    margin-top: 8px; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10.5px; letter-spacing: .1em; color: var(--tx3); }
  .mpills { display: flex; gap: 8px; margin-top: 20px; }
  .chip { font-size: 12px; color: var(--tx2); border: 1px solid var(--line);
    border-radius: 100px; padding: 6px 13px; }
  .qn { margin-top: 34px; }
  .queue { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
    margin-top: 14px; }
  .q { display: flex; align-items: baseline; gap: 12px; padding: 14px 0;
    border-top: 1px solid var(--line); }
  .q b { font-size: 14.5px; font-weight: 500; }
  .q em { font-style: normal; font-size: 12.5px; color: var(--tx3); }
  .q i { font-style: normal; margin-left: auto;
    font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10.5px;
    color: var(--tx3); }
'''
write("Media", media, media_css, stage_cls="sky-dusk")

# ----------------------------------------------------------------- 9. Money
money = f'''{SKY}{GRAIN}
{rail("money")}
{top()}
<div class="page">
  <div class="ph"><h1>Money</h1><span class="sub">Kalshi and the books, read-only</span></div>
  <div class="mgrid">
    <div class="glass pnl kal">
      <div class="k">Kalshi &middot; equity</div>
      <div class="kbig">$4,182.50</div>
      <div class="kd pos">+$42.10 today &middot; +1.02%</div>
      <svg class="spark" viewBox="0 0 460 88" preserveAspectRatio="none">
        <defs><linearGradient id="sg" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stop-color="#2b7cc1"/><stop offset="1" stop-color="#fccce4"/>
        </linearGradient></defs>
        <polyline points="0,66 38,60 76,72 114,52 152,56 190,40 228,47 266,30 304,36 342,23 380,29 418,15 460,19"
          fill="none" stroke="url(#sg)" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
      <div class="pos-list">
        <span class="p"><b>Fed cuts in Sept</b><em>120 &times; 61&cent;</em><i class="pos">+$8.40</i></span>
        <span class="p"><b>LA high &gt; 88&deg; Fri</b><em>200 &times; 34&cent;</em><i class="neg">&minus;$6.00</i></span>
        <span class="p"><b>CPI above 2.9%</b><em>75 &times; 47&cent;</em><i class="pos">+$39.70</i></span>
      </div>
    </div>

    <div class="glass pnl net">
      <div class="k">Net worth &middot; August</div>
      <div class="nbig">$96,410</div>
      <div class="kd pos">+$2,240 vs last month</div>
      <div class="nrows">
        <span class="nr"><em>Liquid</em><b>$38,120</b></span>
        <span class="nr"><em>Investments</em><b>$71,540</b></span>
        <span class="nr"><em>Debt</em><b class="neg">&minus;$13,250</b></span>
        <span class="nr"><em>Owed to you</em><b>$310</b></span>
      </div>
      <div class="k bl">Open bills &middot; $412</div>
      <div class="nrows tight">
        <span class="nr"><em>Rent share</em><b>$285</b></span>
        <span class="nr"><em>Internet</em><b>$96</b></span>
        <span class="nr"><em>Water &middot; Aaron</em><b>$31</b></span>
      </div>
    </div>
  </div>
</div>
{bottom("Idle", "Money", "HomePod", "Connected", "38%")}'''

money_css = PANEL_CSS + '''
  .mgrid { display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px;
    margin-top: 20px; flex: 1 1 auto; min-height: 0; }
  .kbig { font-size: 54px; font-weight: 600; letter-spacing: -.04em; margin-top: 12px;
    font-variant-numeric: tabular-nums; }
  .nbig { font-size: 44px; font-weight: 600; letter-spacing: -.035em; margin-top: 12px;
    font-variant-numeric: tabular-nums; }
  .kd { font-size: 14px; margin-top: 10px; font-variant-numeric: tabular-nums; }
  .spark { display: block; width: 100%; height: 78px; margin-top: 16px;
    filter: drop-shadow(0 0 10px rgb(252 204 228 / .3)); }
  .pos-list { margin-top: 12px; }
  .p { display: flex; align-items: baseline; gap: 14px; padding: 11px 0;
    border-top: 1px solid var(--line2); font-variant-numeric: tabular-nums; }
  .p b { font-size: 13.5px; font-weight: 500; flex: 1 1 auto; color: var(--tx2); }
  .p em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10.5px; color: var(--tx3); }
  .p i { font-style: normal; font-size: 13.5px; font-weight: 500; width: 66px;
    text-align: right; }
  .nrows { margin-top: 14px; }
  .nr { display: flex; justify-content: space-between; align-items: baseline;
    padding: 10px 0; border-top: 1px solid var(--line2);
    font-variant-numeric: tabular-nums; }
  .nr em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10px; letter-spacing: .18em; text-transform: uppercase; color: var(--tx3); }
  .nr b { font-size: 16px; font-weight: 500; }
  .nrows.tight .nr { padding: 8px 0; }
  .bl { margin-top: 22px; }
  .pos { color: #7fd6a2; } .neg { color: var(--coral); }
'''
write("Money", money, money_css, stage_cls="sky-dusk")

# ------------------------------------------------------------- 10. Messages
msgs = f'''{SKY}{GRAIN}
{rail("messages")}
{top()}
<div class="page">
  <div class="ph"><h1>Messages</h1><span class="sub">What the room heard, and what it said out loud</span></div>
  <div class="feed">
    <div class="fi glass"><span class="fw">Spoken</span>
      <b>Aaron says the water bill is in, your half is thirty-one dollars.</b>
      <em>09:12 &middot; announced on the HomePod</em></div>
    <div class="fi glass"><span class="fw">Spoken</span>
      <b>Two missed calls from Mom in the last ten minutes.</b>
      <em>08:40 &middot; urgent, interrupted the music</em></div>
    <div class="fi glass held"><span class="fw h">Held</span>
      <b>Aaron: also the internet renews Friday</b>
      <em>01:16 &middot; quiet hours, saved for the brief</em></div>
    <div class="fi glass held"><span class="fw h">Held</span>
      <b>Aaron: sent the August water bill</b>
      <em>01:14 &middot; quiet hours, saved for the brief</em></div>
  </div>
  <div class="rules">
    <span class="ru"><em>Quiet hours</em><b>23:00 &rarr; 08:00</b></span>
    <span class="ru"><em>Burst window</em><b>One announcement per sender</b></span>
    <span class="ru"><em>Urgent</em><b>Calls break through</b></span>
  </div>
</div>
{bottom("Idle", "Messages", "HomePod", "Connected", "38%")}'''

msgs_css = PANEL_CSS + '''
  .feed { display: flex; flex-direction: column; gap: 10px; margin-top: 20px; }
  .fi { padding: 15px 18px; display: grid; grid-template-columns: 78px 1fr;
    gap: 4px 16px; align-items: baseline; }
  .fw { grid-row: span 2; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 9.5px; letter-spacing: .2em; text-transform: uppercase;
    color: var(--pink); }
  .fw.h { color: var(--coral); }
  .fi b { font-size: 16px; font-weight: 500; }
  .fi em { font-style: normal; font-size: 12px; color: var(--tx3); }
  .fi.held { background: rgb(244 99 60 / .05); border-color: rgb(244 99 60 / .16); }
  .rules { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px;
    margin-top: auto; }
  .ru { display: flex; flex-direction: column; gap: 6px; padding-left: 14px;
    border-left: 1px solid var(--line); }
  .ru em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 9.5px; letter-spacing: .2em; text-transform: uppercase; color: var(--tx3); }
  .ru b { font-size: 15px; font-weight: 500; }
'''
write("Messages", msgs, msgs_css, stage_cls="sky-day")

# ---------------------------------------------------------- 11. Automations
auto = f'''{SKY}{GRAIN}
{rail("auto")}
{top()}
<div class="page">
  <div class="ph"><h1>Automations</h1><span class="sub">What the room does without being asked</span></div>
  <div class="agrid">
    <div class="glass pnl">
      <div class="k">{icon("clock")} Room mood</div>
      <div class="slots">
        <span class="sl"><i></i><b>08:00</b><em>Deep work</em></span>
        <span class="sl cur"><i></i><b>18:00</b><em>Evening</em></span>
        <span class="sl"><i></i><b>22:00</b><em>Wind down</em></span>
        <span class="sl"><i></i><b>23:00</b><em>Quiet hours begin</em></span>
      </div>
      <div class="hint">Skips any slot where the room is already dark.</div>
    </div>
    <div class="glass pnl">
      <div class="k">{icon("moon")} Morning</div>
      <div class="ar2"><em>Alarm</em><b>08:30</b></div>
      <div class="ar2"><em>Days</em><b>Weekdays</b></div>
      <div class="ar2"><em>Wakes into</em><b>Deep work</b></div>
      <div class="ar2"><em>Brief</em><b>Waits for you to stir</b></div>
      <div class="hint">The alarm is the only thing allowed to start the day.</div>
    </div>
    <div class="glass pnl">
      <div class="k">{icon("clock")} Timers</div>
      <div class="tm"><b>12:04</b><em>Pasta</em><span class="tb"><i style="width:62%"></i></span></div>
      <div class="tm"><b>41:20</b><em>Laundry</em><span class="tb"><i style="width:18%"></i></span></div>
      <div class="hint">Speak one and it lands here. Nothing else creates them.</div>
    </div>
  </div>
</div>
{bottom("Idle", "Automations", "HomePod", "Connected", "38%")}'''

auto_css = PANEL_CSS + '''
  .agrid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px;
    margin-top: 20px; flex: 1 1 auto; }
  .slots { margin-top: 16px; }
  .sl { display: flex; align-items: baseline; gap: 12px; padding: 12px 0;
    border-top: 1px solid var(--line2); }
  .sl i { width: 7px; height: 7px; border-radius: 50%; background: var(--tx3);
    flex: 0 0 auto; }
  .sl.cur i { background: var(--pink); box-shadow: 0 0 12px rgb(252 204 228 / .7); }
  .sl b { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 12px;
    letter-spacing: .1em; color: var(--tx2); font-variant-numeric: tabular-nums; }
  .sl em { font-style: normal; font-size: 14.5px; }
  .sl.cur em { color: var(--tx); font-weight: 500; }
  .ar2 { display: flex; justify-content: space-between; align-items: baseline;
    padding: 12px 0; border-top: 1px solid var(--line2); }
  .ar2:first-of-type { margin-top: 16px; }
  .ar2 em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 9.5px; letter-spacing: .2em; text-transform: uppercase; color: var(--tx3); }
  .ar2 b { font-size: 15px; font-weight: 500; }
  .tm { display: grid; grid-template-columns: 68px 1fr; gap: 4px 12px;
    margin-top: 18px; align-items: baseline; }
  .tm b { grid-row: span 2; font-size: 24px; font-weight: 600;
    font-variant-numeric: tabular-nums; }
  .tm em { font-style: normal; font-size: 13.5px; color: var(--tx2); }
  .tb { display: block; height: 3px; border-radius: 3px;
    background: rgb(244 233 234 / .12); overflow: hidden; }
  .tb i { display: block; height: 100%;
    background: linear-gradient(90deg, var(--coral), var(--pink)); }
  .hint { font-size: 12px; color: var(--tx3); margin-top: 18px; line-height: 1.45; }
'''
write("Automations", auto, auto_css, stage_cls="sky-dusk")

# --------------------------------------------------------------- 12. Systems
systems = f'''{SKY}{GRAIN}
{rail("systems")}
{top()}
<div class="page">
  <div class="ph"><h1>Systems</h1><span class="sub">What Jarvis costs, and whether he is well</span></div>
  <div class="cgrid">
    <div class="glass pnl"><div class="k">Today</div><div class="cv">$1.84</div>
      <div class="cs">6 live sessions &middot; 41 turns</div></div>
    <div class="glass pnl"><div class="k">Month to date</div><div class="cv">$38.20</div>
      <div class="cs">day 27 of 31</div></div>
    <div class="glass pnl"><div class="k">Projected</div><div class="cv">$43.80</div>
      <div class="cs">at $1.41 a day</div></div>
    <div class="glass pnl"><div class="k">ElevenLabs</div><div class="cv">62%</div>
      <div class="cs">18,400 of 30,000 characters</div></div>
  </div>
  <div class="dcols">
    <div>
      <div class="k">Daemons</div>
      <div class="dg">
        <span class="dd ok"><i></i>server<em>:18130</em></span>
        <span class="dd ok"><i></i>ears<em>:18132</em></span>
        <span class="dd ok"><i></i>brain<em>:18134</em></span>
        <span class="dd warn"><i></i>watcher<em>restarted 04:12</em></span>
      </div>
    </div>
    <div>
      <div class="k">Wanted looking at</div>
      <div class="pl">
        <span class="pr"><em>04:12</em><b>watcher</b>Messages database locked, retried and recovered</span>
        <span class="pr"><em>23:48</em><b>live</b>Session hit the 600s ceiling and closed itself</span>
      </div>
    </div>
  </div>
</div>
{bottom("Idle", "Systems", "HomePod", "Connected", "38%")}'''

systems_css = PANEL_CSS + '''
  .cgrid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px;
    margin-top: 20px; }
  .cv { font-size: 38px; font-weight: 600; letter-spacing: -.03em; margin-top: 12px;
    font-variant-numeric: tabular-nums; }
  .cs { font-size: 12.5px; color: var(--tx2); margin-top: 8px; }
  .dcols { display: grid; grid-template-columns: 1fr 1.25fr; gap: 40px;
    margin-top: 34px; flex: 1 1 auto; }
  .dg { display: grid; grid-template-columns: 1fr 1fr; gap: 13px 20px; margin-top: 16px; }
  .dd { display: flex; align-items: baseline; gap: 10px; font-size: 15px; }
  .dd i { width: 8px; height: 8px; border-radius: 50%; flex: 0 0 auto;
    background: #7fd6a2; box-shadow: 0 0 12px rgb(127 214 162 / .6);
    transform: translateY(-2px); }
  .dd.warn i { background: var(--coral); box-shadow: 0 0 12px rgb(244 99 60 / .6); }
  .dd em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 10.5px; letter-spacing: .1em; color: var(--tx3); }
  .pl { margin-top: 16px; }
  .pr { display: grid; grid-template-columns: 54px 62px 1fr; gap: 14px;
    align-items: baseline; padding: 13px 0; border-top: 1px solid var(--line2);
    font-size: 14px; color: var(--tx2); }
  .pr em { font-style: normal; font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 11px; color: var(--tx3); font-variant-numeric: tabular-nums; }
  .pr b { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 10px;
    letter-spacing: .16em; text-transform: uppercase; color: var(--coral);
    font-weight: 500; }
'''
write("Systems", systems, systems_css, stage_cls="sky-night")

# --------------------------------------------------------------- 13. Source
source = '''<div class="srcwrap">
  <img src="orb-900.jpg" alt="the gradient Chris chose as the face">
  <div class="sinfo">
    <div class="k">The face, as supplied</div>
    <p>design/face/jarvis-orb.jpg. Every colour in this whole OS is sampled from
      this file, top to bottom.</p>
    <div class="ramp">
      <span style="background:#f4633c"></span><span style="background:#f1c7b8"></span>
      <span style="background:#f1dbe2"></span><span style="background:#fccce4"></span>
      <span style="background:#ebb9e2"></span><span style="background:#8f9cd6"></span>
      <span style="background:#2b7cc1"></span><span style="background:#0365a7"></span>
      <span style="background:#114563"></span><span style="background:#1c3944"></span>
      <span style="background:#201b25"></span><span style="background:#130c22"></span>
      <span style="background:#090822"></span>
    </div>
    <p class="fine">The canvas is #090822, the very bottom of this ramp, so the
      face has no edge: it comes out of the screen instead of sitting on it.</p>
  </div>
</div>'''
source_css = '''
  .stage { background: #090822; }
  .srcwrap { position: absolute; inset: 0; display: flex; align-items: center;
    gap: 60px; padding: 60px 70px; }
  .srcwrap img { height: 100%; width: auto; border-radius: 6px; flex: 0 0 auto; }
  .sinfo { min-width: 0; }
  .sinfo p { font-size: 15px; line-height: 1.55; color: var(--tx2); margin: 16px 0 0;
    max-width: 34em; text-wrap: pretty; }
  .sinfo .fine { font-size: 13.5px; color: var(--tx3); }
  .ramp { display: flex; height: 44px; border-radius: 6px; overflow: hidden;
    margin-top: 28px; }
  .ramp span { flex: 1 1 0; }
'''
write("Source", source, source_css)
