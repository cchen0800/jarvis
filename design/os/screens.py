#!/usr/bin/env python3
"""The seven Jarvis OS screens. No chrome: a gradient, a centred deck of glass
pods, a wayfinder, and the pet working off to the side.

Nothing here is invented. Every pod is fed by a module that already exists in
this repo: lights/scenes/presets -> Rooms. spotify/firetv/sites/kiosk -> Media.
finhub -> Money. convo/live/speech/ears -> Voice. timers/attention/ambient ->
Automations. lan/cloud/costs/devmode -> Systems. express/stage -> the face.

Where a real number lives in FinHub and not in here, it is a .blank, not a guess.
"""
from build import write, screen, ic, face, pet

# ===========================================================================
# 1. HOME — the mouth is the anchor. Everything else is a pod around it.
# ===========================================================================
HOME_PODS = f'''      <div class="pod pod-bare w2" style="justify-content:center">
        <div class="row" style="gap:36px;align-items:center">
          {face('anchor')}
          <div class="col" style="gap:20px;min-width:0">
            <div class="col" style="gap:8px">
              <span class="eb">last exchange</span>
              <span class="bd-s" style="color:var(--ink-3);max-width:34ch">9:41 &middot;
                &ldquo;turn the bedroom down and put on something quiet&rdquo;</span>
            </div>
            <div class="dsp">Done.<br>Lights at 12%.</div>
            <span class="pill">Hold SPACE to talk</span>
          </div>
        </div>
      </div>

      <div class="pod pod-t" style="--tint:var(--t-live)">
        <div class="row"><span class="eb">bedroom</span><span class="sp"></span>
          <span class="dot dot-live"></span></div>
        <div class="row" style="align-items:baseline;gap:14px">
          <span class="stat">68&deg;</span>
          <span class="bd-s">3 of 4 lights</span>
        </div>
        <div class="col" style="gap:9px">
          <div class="meter"><i style="width:12%"></i></div>
          <div class="row"><span class="mono">brightness</span><span class="sp"></span>
            <span class="mono num">12%</span></div>
        </div>
        <span class="sp"></span>
        <div class="list" style="border-top:1px solid var(--line-quiet);padding-top:2px">
          <div><span class="bd-s" style="flex:1">Wind down</span>
            <span class="mono">holding</span></div>
        </div>
      </div>

      <div class="pod pod-t" style="--tint:var(--t-soft)">
        <div class="row"><span class="eb">playing</span><span class="sp"></span>
          {ic("speaker")}</div>
        <div class="col" style="gap:3px">
          <span class="hd-s">Holocene</span>
          <span class="bd-s">Bon Iver &middot; HomePod</span>
        </div>
        <span class="sp"></span>
        <div class="col" style="gap:8px">
          <div class="meter"><i style="width:34%"></i></div>
          <div class="row"><span class="mono num">1:54</span><span class="sp"></span>
            <span class="mono num">5:37</span></div>
        </div>
      </div>

      <div class="pod">
        <span class="eb">timer</span>
        <span class="stat num">19:04</span>
        <span class="bd-s">Ice on the knee</span>
        <span class="sp"></span>
        <div class="meter"><i style="width:78%;background:var(--t-live)"></i></div>
      </div>

      <div class="pod pod-q" style="gap:12px">
        <span class="eb">say the word</span>
        <div class="col" style="gap:9px;align-items:flex-start">
          <span class="pill pill-q">{ic("moon")} Good night</span>
          <span class="pill pill-q">{ic("tv")} Put it on the TV</span>
          <span class="pill pill-g">{ic("clock")} 20 minute timer</span>
        </div>
      </div>'''

H = screen("home", "home", "{{stateLabel}}", HOME_PODS)
write("Main", H["body"],
      stage_cls=H["stage_cls"].replace("sky-dusk", "{{cls}}"),
      css='''
  /* two rows, the first sized for the mouth. Auto rows let the pill stack in
     row two dictate row one's height, which is what clipped the face. */
  .pods { grid-template-rows: 366px minmax(0, 1fr); }
  .face.anchor { width: 244px; height: 278px; flex: 0 0 auto; }
''',
      props=('"mood":{"editor":"enum","options":["dawn","day","dusk","night"],'
             '"default":"dusk","section":"Background"},'
             '"state":{"editor":"enum","options":["idle","listening","thinking","speaking"],'
             '"default":"speaking","section":"Face"}'),
      logic='''  renderVals() {
    const mood = this.props.mood ?? 'dusk';
    const st = this.props.state ?? 'speaking';
    const map = { idle: '', listening: 's-listen', thinking: 's-think', speaking: 's-speak' };
    return { cls: 'sky-' + mood + ' ' + map[st], stateLabel: st };
  }''')

# ===========================================================================
# 2. ROOMS — lights, scenes, presets. Bedroom only: that is the rule.
# ===========================================================================
LIGHTS = [("Bed left", 12, True), ("Bed right", 12, True),
          ("Desk", 34, True), ("Closet", 0, False)]
lights = "".join(f'''
          <div>
            <span class="dot" style="background:{'var(--t-live)' if on else 'var(--ink-4)'}"></span>
            <div class="col" style="flex:1 1 auto;gap:7px;min-width:0">
              <div class="row"><span style="font-size:16px">{n}</span><span class="sp"></span>
                <span class="mono num">{v}%</span></div>
              <div class="meter"><i style="width:{v}%"></i></div>
            </div>
          </div>''' for n, v, on in LIGHTS)

SCENES = [("Wind down", "moon", True), ("Reading", "bulb", False),
          ("Bright", "sun", False), ("Blackout", "moon", False)]
scenes = "".join(f'<span class="pill {"" if on else "pill-q"}">{ic(i)} {n}</span>'
                 for n, i, on in SCENES)

ROOMS_PODS = f'''      <div class="pod pod-t w2 h2" style="--tint:var(--t-live)">
        <div class="row"><span class="eb">lights</span><span class="sp"></span>
          <span class="mono">govee &middot; lan</span></div>
        <div class="list" style="flex:1 1 auto">{lights}</div>
      </div>

      <div class="pod">
        <span class="eb">scene</span>
        <div class="hd-s">Wind down<br>is holding.</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:9px">{scenes}</div>
      </div>

      <div class="pod pod-q">
        <span class="eb">the room, as jarvis sees it</span>
        <div class="col" style="gap:13px">
          <div class="row"><span class="dot dot-live"></span>
            <span class="bd" style="color:var(--ink)">Quiet for 26 minutes</span></div>
          <div class="row">{ic("moon")}<span class="bd">Sunset was 7:31</span></div>
          <div class="row">{ic("speaker")}<span class="bd">HomePod playing</span></div>
          <div class="row">{ic("tv")}<span class="bd">TV asleep</span></div>
        </div>
      </div>

      <div class="pod pod-q w3" style="gap:10px;padding:16px 22px">
        <div class="row"><span class="eb">hidden from jarvis, on purpose</span>
          <span class="sp"></span>
          <div class="row" style="gap:8px">
            <span class="blank">living room</span><span class="blank">kitchen</span>
            <span class="blank">hall</span></div>
        </div>
        <span class="bd-s">&ldquo;Lights off&rdquo; means the four above and nothing else.</span>
      </div>'''
R = screen("rooms", "bedroom", "Idle", ROOMS_PODS, sky_cls="sky-night")
write("Rooms", R["body"], stage_cls=R["stage_cls"])

# ===========================================================================
# 3. MEDIA — spotify, firetv, the kiosk sites
# ===========================================================================
QUEUE = [("Re: Stacks", "Bon Iver", "6:41"),
         ("The Night We Met", "Lord Huron", "3:28"),
         ("Motion Sickness", "Phoebe Bridgers", "3:57")]
queue = "".join(f'''
          <div>
            <span class="mono" style="flex:0 0 20px">{i + 1}</span>
            <span style="font-size:16px;flex:1 1 auto;min-width:0">{t}</span>
            <span class="bd-s" style="flex:0 0 148px">{a}</span>
            <span class="mono num">{d}</span>
          </div>''' for i, (t, a, d) in enumerate(QUEUE))

MEDIA_PODS = f'''      <div class="pod pod-t w2" style="--tint:var(--t-soft);padding:0;overflow:hidden">
        <div class="row" style="align-items:stretch;gap:0;height:100%">
          <div style="flex:0 0 200px;position:relative;
               background:linear-gradient(150deg,#0b6ba8,#b9b8d8 46%,#f07a52)">
            <span style="position:absolute;inset:0;background:radial-gradient(
              60% 50% at 30% 24%,rgb(255 255 255 / .34),transparent 70%)"></span>
          </div>
          <div class="col" style="flex:1 1 auto;padding:20px 22px;gap:16px;min-width:0">
            <span class="eb">now playing</span>
            <div class="col" style="gap:4px">
              <span class="hd" style="font-size:34px">Holocene</span>
              <span class="bd">Bon Iver &middot; Bon Iver</span>
            </div>
            <div class="col" style="gap:8px">
              <div class="meter"><i style="width:34%"></i></div>
              <div class="row"><span class="mono num">1:54</span><span class="sp"></span>
                <span class="mono num">5:37</span></div>
            </div>
            <div class="row" style="gap:9px">
              <span class="pill">{ic("pause")}</span>
              <span class="pill pill-q">{ic("next")}</span>
              <span class="sp"></span><span class="mono">HomePod</span>
            </div>
          </div>
        </div>
      </div>

      <div class="pod">
        <div class="row"><span class="eb">the tv</span><span class="sp"></span>
          <span class="mono">fire tv</span></div>
        <div style="aspect-ratio:16/9;border-radius:8px;border:1px solid var(--line);
             position:relative;overflow:hidden;background:#060512">
          <span style="position:absolute;inset:0;background:radial-gradient(
            50% 60% at 50% 60%,rgb(230 74 34 / .20),transparent 72%)"></span>
          <div class="face" style="position:absolute;left:50%;top:50%;
               transform:translate(-50%,-50%);width:46px;height:55px">
            <span class="bloom"></span><span class="glow"></span>
            <span class="skin"></span><span class="rim"></span></div>
        </div>
        <div class="row" style="gap:9px">
          <span class="pill pill-q">{ic("play")} Wake it</span>
          <span class="pill pill-g">{ic("arw")} Cast</span>
        </div>
      </div>

      <div class="pod w2">
        <div class="row"><span class="eb">up next</span><span class="sp"></span>
          <span class="mono">spotify</span></div>
        <div class="list">{queue}</div>
      </div>

      <div class="pod pod-q">
        <span class="eb">pinned to the tv</span>
        <div class="list">
          <div>{ic("wave")}<span class="bd" style="flex:1;color:var(--ink)">Kalshi board</span>
            <span class="mono">trade.</span></div>
          <div>{ic("run")}<span class="bd" style="flex:1;color:var(--ink)">Skate film room</span>
            <span class="mono">ollie.</span></div>
          <div>{ic("eye")}<span class="bd" style="flex:1;color:var(--ink)">The face</span>
            <span class="mono">/room</span></div>
        </div>
      </div>'''
M = screen("media", "media", "Idle", MEDIA_PODS)
write("Media", M["body"], stage_cls=M["stage_cls"])

# ===========================================================================
# 4. MONEY — finhub + kalshi. Real shape, bracketed numbers.
# ===========================================================================
SPARK = [22, 30, 26, 38, 34, 46, 41, 52, 48, 60, 55, 68, 62, 74, 70, 82, 78, 88, 84, 96]
spark = "".join(f'<i class="{"hi" if i > 14 else ""}" style="height:{v}%"></i>'
                for i, v in enumerate(SPARK))

POS = [("BTC above 64k", "Aug 31", "0.62", "+18%", True),
       ("Fed cuts in Sep", "Sep 18", "0.71", "+11%", True),
       ("ETH above 3.2k", "Aug 31", "0.41", "&minus;6%", False)]
pos = "".join(f'''
          <div>
            <span class="dot" style="background:{'var(--up)' if u else 'var(--dn)'}"></span>
            <span style="font-size:16px;flex:1 1 auto;min-width:0">{n}</span>
            <span class="mono">{d}</span>
            <span class="num" style="flex:0 0 56px;text-align:right;font-size:16px">{p}</span>
            <span class="num {'up' if u else 'dn'}"
              style="flex:0 0 64px;text-align:right;font-size:16px">{c}</span>
          </div>''' for n, d, p, c, u in POS)

MONEY_PODS = f'''      <div class="pod pod-t w2" style="--tint:var(--t-data)">
        <div class="row"><span class="eb">net worth</span><span class="sp"></span>
          <span class="mono">finhub &middot; read only</span></div>
        <div class="row" style="align-items:flex-end;gap:28px">
          <div class="col" style="gap:10px">
            <span class="blank">from finhub</span>
            <span class="bd-s" style="max-width:30ch">FinHub holds the real figure.
              Jarvis reads it and never stores it.</span>
          </div>
          <span class="sp"></span>
          <div class="spark" style="flex:0 0 268px">{spark}</div>
        </div>
      </div>

      <div class="pod">
        <span class="eb">today</span>
        <span class="stat num up">+$212</span>
        <div class="rule"></div>
        <div class="col" style="gap:11px">
          <div class="row"><span class="mono">open</span><span class="sp"></span>
            <span class="num" style="font-size:16px">3</span></div>
          <div class="row"><span class="mono">at risk</span><span class="sp"></span>
            <span class="num" style="font-size:16px">$1,840</span></div>
          <div class="row"><span class="mono">cash</span><span class="sp"></span>
            <span class="blank">finhub</span></div>
        </div>
      </div>

      <div class="pod w2">
        <div class="row"><span class="eb">open positions</span><span class="sp"></span>
          <span class="mono">kalshi</span></div>
        <div class="list">{pos}</div>
      </div>

      <div class="pod pod-q">
        <div class="row">{ic("lock")}<span class="eb">what he says out loud</span></div>
        <span class="bd-s">Position counts, resolved P&amp;L, and anything already public.
          Never balances, never account numbers, and never while the TV is casting.</span>
        <div class="rule"></div>
        <span class="mono">tailnet only &middot; the mic cannot open this</span>
      </div>'''
MO = screen("money", "money", "Idle", MONEY_PODS)
write("Money", MO["body"], stage_cls=MO["stage_cls"])

# ===========================================================================
# 5. VOICE — the conversation. convo/live/speech/ears.
# ===========================================================================
TURNS = [
    ("you", "9:38", "what&rsquo;s the knee feeling like on the plan this week"),
    ("jarvis", "9:38", "Week nine. Two rehab sessions and one skate session. You have "
                       "logged both rehab days; the skate day is Saturday."),
    ("you", "9:40", "move it to sunday"),
    ("jarvis", "9:40", "Moved. Saturday is clear."),
]
turns = "".join(f'''
          <div class="col" style="gap:7px;align-items:{'flex-end' if w == 'you' else 'flex-start'}">
            <div class="row" style="gap:9px">
              {'' if w == 'you' else '<span class="dot"></span>'}
              <span class="mono">{w}</span><span class="mono num">{t}</span></div>
            <div style="max-width:52ch;
                 padding:{'11px 18px' if w == 'you' else '0'};
                 border-radius:{'100px' if w == 'you' else '0'};
                 border:{'1px solid var(--line)' if w == 'you' else '0'};
                 font-size:{'16px' if w == 'you' else '22px'};
                 line-height:{'1.5' if w == 'you' else '1.34'};
                 letter-spacing:{'0' if w == 'you' else '-.012em'};
                 color:{'var(--ink-2)' if w == 'you' else 'var(--ink)'}">{txt}</div>
          </div>''' for w, t, txt in TURNS)

VOICE_PODS = f'''      <div class="pod w2 h2">
        <div class="row"><span class="eb">this morning</span><span class="sp"></span>
          <span class="mono">gemini live &middot; 22 turns</span></div>
        <div class="col" style="gap:22px;flex:1 1 auto">{turns}</div>
        <div class="rule"></div>
        <div class="row" style="gap:13px">
          <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
          <span class="sub" style="color:var(--ink-3)">listening&hellip;</span>
          <span class="sp"></span>
          <span class="pill">SPACE decides the turn</span>
        </div>
      </div>

      <div class="pod pod-bare" style="align-items:center;justify-content:center;gap:20px">
        {face('mid')}
        <div class="col" style="align-items:center;gap:7px">
          <span class="eb">listening</span>
          <span class="bd-s" style="text-align:center;max-width:24ch">Push to talk.
            A pause does not end your turn, the key does.</span>
        </div>
      </div>

      <div class="pod pod-q">
        <span class="eb">this turn</span>
        <div class="list">
          <div><span class="mono" style="flex:1">route</span>
            <span class="bd-s">Gemini Live</span></div>
          <div><span class="mono" style="flex:1">voice</span>
            <span class="bd-s">ElevenLabs</span></div>
          <div><span class="mono" style="flex:1">latency</span>
            <span class="bd-s num">1.9 s</span></div>
          <div><span class="mono" style="flex:1">cost</span>
            <span class="bd-s num">$0.006</span></div>
        </div>
      </div>'''
V = screen("voice", "voice", "Listening", VOICE_PODS, stage="s-listen")
write("Voice", V["body"], stage_cls=V["stage_cls"],
      css='''
  .face.mid { width: 128px; height: 152px; }
''')

# ===========================================================================
# 6. AUTOMATIONS — timers, attention, ambient
# ===========================================================================
RULES = [
    ("Wind down", "Sunset plus 90 minutes", "Bedroom to 12%, quiet playlist", True),
    ("Good night", "&ldquo;good night&rdquo;, or 00:30", "Everything off, TV to standby", True),
    ("Wake", "Weekdays 7:10", "Lights to 40% over 12 minutes", True),
    ("Ice the knee", "After a logged skate session", "20 minute timer, then a nudge", True),
    ("Ambient", "Quiet for 20 minutes", "The face only, half contrast", True),
    ("Standby", "No motion for 45 minutes", "TV off, mic stays armed", False),
]
rules = "".join(f'''
          <div>
            <span class="dot {'dot-live' if on else ''}"
              style="background:{'var(--up)' if on else 'var(--ink-4)'}"></span>
            <span style="font-size:16px;flex:0 0 148px;
              color:{'var(--ink)' if on else 'var(--ink-3)'}">{n}</span>
            <span class="bd-s" style="flex:0 0 232px">{w}</span>
            <span class="bd-s" style="flex:1 1 auto;color:var(--ink-3);min-width:0">{d}</span>
            <span class="mono">{'on' if on else 'paused'}</span>
          </div>''' for n, w, d, on in RULES)

AUTO_PODS = f'''      <div class="pod pod-t w3" style="--tint:var(--t-live)">
        <div class="row"><span class="eb">automations</span><span class="sp"></span>
          <span class="mono">five running, one paused</span></div>
        <div class="list">{rules}</div>
      </div>

      <div class="pod">
        <span class="eb">running now</span>
        <div class="col" style="gap:16px">
          <div class="col" style="gap:8px">
            <div class="row"><span class="bd" style="flex:1;color:var(--ink)">Ice the knee</span>
              <span class="mono num">19:04</span></div>
            <div class="meter"><i style="width:78%"></i></div>
          </div>
          <div class="col" style="gap:8px">
            <div class="row"><span class="bd" style="flex:1;color:var(--ink)">Wind down ramp</span>
              <span class="mono num">04:12</span></div>
            <div class="meter"><i style="width:31%"></i></div>
          </div>
        </div>
      </div>

      <div class="pod pod-q">
        <span class="eb">what woke him today</span>
        <div class="list">
          <div><span class="mono num" style="flex:0 0 50px">7:10</span>
            <span class="bd-s" style="flex:1">Wake rule</span></div>
          <div><span class="mono num" style="flex:0 0 50px">9:38</span>
            <span class="bd-s" style="flex:1">Wake word</span></div>
          <div><span class="mono num" style="flex:0 0 50px">9:41</span>
            <span class="bd-s" style="flex:1">Space held</span></div>
        </div>
      </div>

      <div class="pod pod-q">
        <span class="eb">never on his own</span>
        <span class="bd-s">Spend money, send a message, unlock anything, or touch a room
          that is not the bedroom. Those need you to say it, out loud, that turn.</span>
      </div>'''
A = screen("auto", "automations", "Idle", AUTO_PODS)
write("Automations", A["body"], stage_cls=A["stage_cls"])

# ===========================================================================
# 7. SYSTEMS — lan, cloud, costs, devmode
# ===========================================================================
SVC = [("homectl", "the server", "up", "14d"),
       ("ears", "wake word + push to talk", "up", "14d"),
       ("stage", "speaking / listening flags", "up", "14d"),
       ("kiosk", "the TV browser, over CDP", "up", "3d"),
       ("live", "Gemini Live session", "idle", "&mdash;"),
       ("watcher", "the room", "up", "14d")]
svc = "".join(f'''
          <div>
            <span class="dot" style="background:{'var(--up)' if s == 'up' else 'var(--ink-4)'}"></span>
            <span class="mono" style="flex:0 0 86px;color:var(--ink)">{n}</span>
            <span class="bd-s" style="flex:1 1 auto;min-width:0">{d}</span>
            <span class="mono num" style="flex:0 0 42px;text-align:right">{u}</span>
          </div>''' for n, d, s, u in SVC)

SYS_PODS = f'''      <div class="pod pod-t w2 h2" style="--tint:var(--t-data)">
        <div class="row"><span class="eb">services</span><span class="sp"></span>
          <span class="mono">launchd &middot; all green</span></div>
        <div class="list" style="flex:1 1 auto">{svc}</div>
      </div>

      <div class="pod">
        <span class="eb">spend</span>
        <div class="row" style="align-items:baseline;gap:12px">
          <span class="stat num">$0.41</span>
          <span class="bd-s">of $2.00 today</span></div>
        <div class="meter"><i style="width:21%"></i></div>
        <div class="rule"></div>
        <div class="row"><span class="mono">this month</span><span class="sp"></span>
          <span class="num" style="font-size:16px">$7.86</span></div>
      </div>

      <div class="pod">
        <span class="eb">the two machines</span>
        <div class="col" style="gap:14px">
          <div class="col" style="gap:7px">
            <div class="row">{ic("cpu")}<span class="bd" style="flex:1;color:var(--ink)">Mac mini</span>
              <span class="mono" style="color:var(--up)">always on</span></div>
            <span class="bd-s" style="padding-left:27px">The server, the TV, the sites</span>
          </div>
          <div class="rule"></div>
          <div class="col" style="gap:7px">
            <div class="row">{ic("cpu")}<span class="bd" style="flex:1;color:var(--ink)">MacBook Air</span>
              <span class="mono">dev</span></div>
            <span class="bd-s" style="padding-left:27px">Where you build him</span>
          </div>
        </div>
      </div>

      <div class="pod pod-q w3" style="gap:11px">
        <div class="row">{ic("cloud")}<span class="eb">what leaves the house</span>
          <span class="sp"></span><span class="mono num">22 turns today &middot; 9 of them cloud</span></div>
        <span class="bd-s">Your words, when a turn routes to Gemini Live, and the text of a
          reply going to ElevenLabs. Nothing else: no audio is kept, no transcript is
          uploaded.</span>
      </div>'''
S = screen("systems", "systems", "Idle", SYS_PODS)
write("Systems", S["body"], stage_cls=S["stage_cls"])
