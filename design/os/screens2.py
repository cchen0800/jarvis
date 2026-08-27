#!/usr/bin/env python3
"""Page two: the mouth itself, the lean-back state, the pet, and the two
reference sheets (motion and kit) that make the other ten buildable.

The two sheets are read at a desk, not across a room, so they take a wider deck
and drop the wayfinder. Everything else keeps the TV composition.
"""
from build import write, screen, sky, head, ic, face, pet, solo

# ===========================================================================
# 8. FACE — the mouth, its four layers, its four states, its exact ramp
# ===========================================================================
# every stop is a sample off the file Chris supplied
RAMP = [("#1782c6"), ("#1a8ed2"), ("#2c96d6"), ("#3f9ed9"), ("#6fa8d8"),
        ("#9db2d9"), ("#b9b8d8"), ("#ded3dc"), ("#f2e3e4"), ("#f7e6e5"),
        ("#f8dcd9"), ("#f6b9a6"), ("#f07a52"), ("#e64a22"), ("#cf3d19")]
ramp = "".join(f'''
            <div class="col" style="gap:7px;flex:1 1 0;min-width:0">
              <span style="height:34px;border-radius:3px;background:{h}"></span>
              <span class="mono" style="font-size:10.5px;letter-spacing:.02em">{h[1:]}</span>
            </div>''' for h in RAMP)

LAYERS = [("bloom", "The coral light escaping the bottom edge. Why it reads as a mouth."),
          ("glow", "The wide halo, off the same ramp."),
          ("haze", "A blurred copy just outside the skin. Stops the edge reading as a cut-out."),
          ("skin", "The squircle. Blurred 1.2px, and its eight radii warp on their own loop."),
          ("grit", "Film grain at two scales, drifting on four steps. Masked to the shape."),
          ("rim", "The specular on the top-left arc. A masked border, never a fill.")]
layers = "".join(f'''
            <div class="col" style="gap:6px;flex:1 1 0;min-width:0">
              <span class="mono" style="color:var(--tint)">{n}</span>
              <span class="bd-s" style="font-size:13.5px">{d}</span>
            </div>''' for n, d in LAYERS)

STATES = [("idle", "", "breathe 9s &middot; ramp 26s"),
          ("listening", "s-listen", "ramp &times;1.9 &middot; halo tightens"),
          ("thinking", "s-think", "ramp &times;0.34 &middot; halo swims"),
          ("speaking", "s-speak", "210 / 330 / 170 / 90 ms")]
states = "".join(f'''
            <div class="col {c}" style="gap:12px;align-items:center;flex:1 1 0">
              <div class="face sml"><span class="bloom"></span><span class="glow"></span>
                <span class="skin"></span><span class="rim"></span></div>
              <div class="col" style="gap:5px;align-items:center;text-align:center">
                <span class="eb">{n}</span>
                <span class="mono" style="font-size:10.5px">{t}</span>
              </div>
            </div>''' for n, c, t in STATES)

FACE_PODS = f'''      <div class="pod pod-bare h2 {{{{cls}}}}"
           style="align-items:center;justify-content:center;gap:20px">
        {face('big')}
        <span class="eb">{{{{label}}}}</span>
      </div>

      <div class="pod w2">
        <span class="eb">the ramp, sampled off your file</span>
        <div class="row" style="gap:3px;align-items:flex-end">{ramp}</div>
        <span class="bd-s">Fifteen stops. Nothing in the OS uses a colour that is not on
          this strip, and every screen's canvas is its last one.</span>
      </div>

      <div class="pod w2">
        <span class="eb">six layers</span>
        <div class="row" style="gap:18px;align-items:flex-start">{layers}</div>
      </div>

      <div class="pod pod-t w3" style="--tint:var(--t-self)">
        <div class="row"><span class="eb">the four states</span><span class="sp"></span>
          <span class="mono">express.py &middot; stage.py</span></div>
        <div class="row" style="gap:20px;align-items:flex-start">{states}</div>
      </div>'''

F = screen("home", "the face", "{{label}}", FACE_PODS, takeover=False)
write("Face", F["body"],
      stage_cls=F["stage_cls"],
      css='''
  .face.big { width: 232px; height: 276px; }
  .face.sml { width: 66px; height: 79px; }
''',
      props=('"state":{"editor":"enum","options":["idle","listening","thinking","speaking"],'
             '"default":"speaking","section":"Face"}'),
      logic='''  renderVals() {
    const st = this.props.state ?? 'speaking';
    const map = { idle: '', listening: 's-listen', thinking: 's-think', speaking: 's-speak' };
    return { cls: map[st], label: st };
  }''')

# ===========================================================================
# 9. PRESENCE — the lean-back state. Nobody is driving the screen.
# ===========================================================================
PRESENCE = f'''{sky()}
  <div class="deck" style="align-items:center;justify-content:center;gap:44px">
    <div class="face tv"><span class="bloom"></span><span class="glow"></span>
      <span class="skin"></span><span class="rim"></span></div>
    <div class="col" style="align-items:center;gap:15px">
      <span class="bigclock num">9:42</span>
      <span class="sub" style="color:var(--ink-2)">{{{{line}}}}</span>
    </div>
  </div>

  <div class="chin" style="position:absolute;left:180px;bottom:82px;z-index:6">
    <span class="lvl"><i></i><i></i><i></i><i></i><i></i></span>
    <span class="mono" style="margin-left:13px">{{{{label}}}}</span>
  </div>
  <div class="chin" style="position:absolute;right:180px;bottom:82px;z-index:6">
    <span class="mono">bedroom</span>
    <span class="mono" style="margin-left:20px">68&deg;</span>
    <span class="mono" style="margin-left:20px;color:var(--up)">mic armed</span>
  </div>
  {pet('work')}
{solo()}
  <div class="grain"></div>'''

write("Presence", PRESENCE, stage_cls="sky-dusk t-self {{cls}}",
      css='''
  .face.tv { width: 296px; height: 352px; }
  .bigclock { font-size: 104px; line-height: .9; letter-spacing: -.038em; font-weight: 600; }
  /* nobody is driving the screen, so he is the only thing in it that is busy.
     Held back from the deck's own presence, but not to a smudge. */
  .pet-corner { opacity: .62; }
''',
      props=('"state":{"editor":"enum","options":["idle","listening","thinking","speaking"],'
             '"default":"idle","section":"Face"}'),
      logic='''  renderVals() {
    const st = this.props.state ?? 'idle';
    const map = { idle: '', listening: 's-listen', thinking: 's-think', speaking: 's-speak' };
    const line = {
      idle: 'Wind down is holding.',
      listening: 'Go ahead.',
      thinking: 'Checking the calendar.',
      speaking: 'Saturday is clear. I moved the skate session to Sunday.',
    };
    return { cls: map[st], label: st, line: line[st] };
  }''')

# ===========================================================================
# 10. PET — the little guy. Same figure as the site, same gradient as the mouth.
# ===========================================================================
POSES = [("work", "Working", "The default. He leans in and settles on a 5.4s loop that "
                             "shares no period with the face.", "always"),
         ("set", "Setting it down", "He puts one lit block down. The entrance: it plays "
                                    "once when the OS boots.", "boot, once"),
         ("run", "Fetching", "A long task is running. He crosses the screen and comes back "
                             "when it resolves.", "any job over 4s"),
         ("away", "Away", "Quiet for 20 minutes. He walks off and the screen goes to "
                          "the face alone.", "ambient")]
poses = "".join(f'''
      <div class="pod" style="gap:11px">
        <div style="flex:1 1 auto;display:flex;align-items:flex-end;justify-content:center;
             min-height:122px">
          <span class="pet plate"><img src="pet-{p}.webp" alt="">
            {'<span class="desk"></span>' if p == 'work' else ''}</span>
        </div>
        <div class="col" style="gap:7px">
          <div class="row"><span class="eb">{n}</span><span class="sp"></span>
            <span class="mono">{w}</span></div>
          <span class="bd-s" style="font-size:13.5px">{d}</span>
        </div>
      </div>''' for p, n, d, w in POSES)

PET_PODS = f'''      <div class="pod pod-bare w3" style="gap:12px">
        <span class="eb">the pet</span>
        <div class="hd">He was always the same gradient as the mouth.</div>
        <span class="bd" style="max-width:88ch">Lifted straight out of
          <span class="mono" style="text-transform:none;letter-spacing:.02em">leveragedxlabs-site/public/</span>
          &mdash; the figure who presses the tablet and makes the dome bloom. He never
          speaks and he never blocks: if he is the only thing moving, nothing is wrong.</span>
      </div>
{poses}'''
P = screen("home", "the pet", "Idle", PET_PODS, sky_cls="sky-day", petpose="run")
write("Pet", P["body"], stage_cls=P["stage_cls"],
      css='''
  /* cap the PLATES by height, not width: the poses range from 180x315 to
     660x510, so a width cap makes the tall ones three times the height of the
     wide ones and the row stops fitting. */
  .pet.plate { width: fit-content; max-width: 100%; }
  .pet.plate img { width: auto; max-width: 100%; max-height: 122px;
    animation-duration: 6.2s; }
  .pet-corner { right: 40px; bottom: 40px; width: 150px; opacity: .32; }
''')

# ===========================================================================
# 11. MOTION — the sheet that turns these CSS loops into Framer Motion
# ===========================================================================
MOTION = [
    ("Idle breathe", "the face rises and swells",
     "breathe 9s ease-in-out infinite",
     "animate={{ y: [0,-6,0], scale: [1,1.026,1] }}\n"
     "transition={{ duration: 9, ease: 'easeInOut', repeat: Infinity }}"),
    ("The ramp", "colour travels through the shape",
     "ramp 26s alternate",
     "animate={{ backgroundPositionY: ['12%','88%'] }}\n"
     "transition={{ duration: 26, repeat: Infinity, repeatType: 'reverse' }}"),
    ("Speaking", "four loops here, ONE envelope there",
     "jaw .21s + gpulse .33s\n+ flick .17s + trav .09s",
     "const jaw = useMotionValue(1)                       // 1 .. 1.09\n"
     "useAnimationFrame(() =&gt; jaw.set(1 + rms(analyser) * .09))\n"
     "style={{ scaleY: jaw, scaleX: useTransform(jaw, v =&gt; 2 - v) }}"),
    ("The takeover", "he speaks, everything else goes",
     "opacity + scale, 620 / 720ms\ncubic-bezier(.22, 1, .36, 1)",
     "&lt;motion.div animate={{ opacity: speaking ? 0 : 1 }} /&gt;  // deck + pet\n"
     "&lt;motion.div animate={speaking ? { opacity: 1, scale: 1, y: 0 }\n"
     "  : { opacity: 0, scale: .94, y: 16 }} /&gt;               // the orb"),
    ("Corner warp", "the silhouette is never twice the same",
     "warp, 8 radii over 6 stops\n19s idle -&gt; 2.7s speaking",
     "// 8 radii do not interpolate as one string. Keep this in\n"
     "// CSS with --wp, or drive eight useMotionValue()s."),
    ("The pet", "leans in, settles",
     "work 5.4s ease-in-out infinite",
     "animate={{ rotate: [0,-0.7,0.45,0], y: [0,-1.5,0.5,0] }}\n"
     "transition={{ duration: 5.4, times: [0,0.28,0.62,1],\n"
     "              repeat: Infinity, ease: 'easeInOut' }}"),
    ("The gradient", "five masses, five periods",
     "sky1..5, 68 / 84 / 76 / 92 / 58s",
     "// keep this one in CSS: five viewport-sized layers driven\n"
     "// from JS is the one place motion actually costs you."),
]
mot = "".join(f'''
          <div style="align-items:flex-start;gap:0;padding:7px 0">
            <div class="col" style="flex:0 0 168px;gap:3px;min-width:0">
              <span style="font-size:16px;color:var(--ink)">{n}</span>
              <span class="bd-s" style="color:var(--ink-3);font-size:13px">{d}</span>
            </div>
            <pre class="code" style="flex:0 0 208px">{here}</pre>
            <pre class="code hi" style="flex:1 1 auto;min-width:0">{there}</pre>
          </div>''' for n, d, here, there in MOTION)

MOTION_BODY = f'''{sky()}
  <div class="deck" style="gap:16px">
    <div class="row" style="align-items:flex-end;gap:28px">
      <div class="col" style="gap:8px">
        <span class="eb">motion</span>
        <div class="hd">Every loop, as Framer Motion.</div>
      </div>
      <span class="sp"></span>
      <div class="pod pod-q" style="flex:0 0 430px;padding:13px 16px;gap:0">
        <span class="bd-s">CSS here, because an artboard cannot import a library. The
          right column ships. <b style="color:var(--ink);font-weight:500">The face&rsquo;s
          four speaking loops become one value driven by the audio envelope</b>, so the
          mouth moves with the words, not near them.</span>
      </div>
    </div>

    <div class="pod pod-t" style="--tint:var(--t-soft);flex:1 1 auto;padding:6px 22px 10px">
      <div class="row" style="padding:12px 0 10px;border-bottom:1px solid var(--line)">
        <span class="mono" style="flex:0 0 168px">what moves</span>
        <span class="mono" style="flex:0 0 208px">in these boards</span>
        <span class="mono" style="flex:1 1 auto;color:var(--tint)">in the app</span>
      </div>
      <div class="list">{mot}</div>
    </div>

      <div class="row" style="gap:34px;align-items:flex-start;padding-top:14px;
           border-top:1px solid var(--line)">
        <div class="col" style="gap:8px;flex:0 0 400px">
          <span class="eb">the one spring</span>
          <pre class="code hi">const SPRING = {{ type: 'spring', stiffness: 420,
                 damping: 34, mass: 0.9 }}</pre>
        </div>
        <div class="col" style="gap:8px;flex:1 1 auto;min-width:0">
          <span class="eb">reduced motion</span>
          <pre class="code hi">const calm = useReducedMotion()
// face: hold the ramp, drop the jaw · pet: one still frame, no loop</pre>
        </div>
      </div>
  </div>
  <div class="grain"></div>'''
write("Motion", MOTION_BODY, stage_cls="sheet sky-night t-soft")

# ===========================================================================
# 12. KIT — the tokens, so the other eleven are buildable
# ===========================================================================
SW = [("canvas", "#090822", "the mouth&rsquo;s foot"),
      ("pod", "#0c0a22", "glass, 40%"),
      ("ink", "#fffce1", "cream, never #fff"),
      ("azure", "#1a8ed2", "data"),
      ("peri", "#b9b8d8", "soft"),
      ("pink", "#f8dcd9", "self"),
      ("coral", "#f07a52", "live"),
      ("flame", "#e64a22", "action")]
sw = "".join(f'''
          <div class="col" style="gap:8px;flex:1 1 0;min-width:0">
            <span style="height:52px;border-radius:8px;background:{h};
              border:1px solid var(--line-quiet)"></span>
            <div class="col" style="gap:2px">
              <span class="mono" style="font-size:11px;color:var(--ink-2)">{n}</span>
              <span class="mono" style="font-size:10.5px">{h[1:]}</span>
              <span class="bd-s" style="font-size:12px;color:var(--ink-4)">{u}</span>
            </div>
          </div>''' for n, h, u in SW)

TYPE = [("display", "60 / .94 / -.025em", '<span class="dsp">Done.</span>'),
        ("head", "40 / 1.04 / -.015em", '<span class="hd">Wind down is holding.</span>'),
        ("sub", "24 / 1.24", '<span class="sub">Bon Iver on the HomePod</span>'),
        ("body", "17 / 1.5", '<span class="bd">Quiet for 26 minutes.</span>'),
        ("mono", "11.5 / .11em / caps", '<span class="mono">mic armed</span>')]
ty = "".join(f'''
          <div style="align-items:baseline">
            <span class="mono" style="flex:0 0 78px">{n}</span>
            <span class="mono" style="flex:0 0 148px;font-size:10.5px">{s}</span>
            <span style="flex:1 1 auto;min-width:0;overflow:hidden">{d}</span>
          </div>''' for n, s, d in TYPE)

KIT_BODY = f'''{sky()}
  <div class="deck" style="gap:20px">
    <div class="row" style="align-items:flex-end;gap:24px">
      <div class="col" style="gap:10px">
        <span class="eb">kit</span>
        <div class="hd">Three sources, one system.</div>
      </div>
      <span class="sp"></span>
      <div class="row" style="gap:14px;align-items:stretch">
        <div class="pod pod-q col" style="flex:0 0 214px;gap:6px;padding:14px 16px">
          <span class="mono" style="color:var(--t-self)">the mouth</span>
          <span class="bd-s" style="font-size:12.5px">Every hue. The canvas is its last
            stop, so the face dissolves into the screen.</span></div>
        <div class="pod pod-q col" style="flex:0 0 214px;gap:6px;padding:14px 16px">
          <span class="mono" style="color:var(--t-data)">leveragedxlabs</span>
          <span class="bd-s" style="font-size:12.5px">Type scale, 4px spacing, 100px pills,
            the 114.41&deg; gradient, four tints, no shadow.</span></div>
        <div class="pod pod-q col" style="flex:0 0 214px;gap:6px;padding:14px 16px">
          <span class="mono" style="color:var(--t-live)">gsap</span>
          <span class="bd-s" style="font-size:12.5px">Cream not white, outlined pills,
            &#123; curly &#125; eyebrows, hairlines.</span></div>
      </div>
    </div>

    <div class="pod" style="gap:14px">
      <span class="eb">palette &mdash; every value sampled off the supplied file</span>
      <div class="row" style="gap:10px;align-items:flex-start">{sw}</div>
    </div>

    <div class="row" style="gap:18px;align-items:stretch;flex:1 1 auto;min-height:0">
      <div class="pod" style="flex:1.35 1 0;padding:8px 22px 14px">
        <span class="eb" style="margin:14px 0 2px">type &mdash; inter tight, falling back to
          sf pro display</span>
        <div class="list">{ty}</div>
      </div>

      <div class="pod" style="flex:1 1 0">
        <span class="eb">controls</span>
        <div class="col" style="gap:15px">
          <div class="col" style="gap:9px">
            <span class="mono">primary &mdash; one per screen</span>
            <div class="row" style="gap:10px">
              <span class="pill">{ic("spark")} Ask Jarvis</span>
              <span class="pill">Hold SPACE</span></div>
          </div>
          <div class="col" style="gap:9px">
            <span class="mono">secondary</span>
            <div class="row" style="gap:10px">
              <span class="pill pill-q">{ic("moon")} Good night</span>
              <span class="pill pill-q">{ic("tv")} To the TV</span></div>
          </div>
          <div class="col" style="gap:9px">
            <span class="mono">quiet &middot; and a gap owed</span>
            <div class="row" style="gap:10px">
              <span class="pill pill-g">{ic("arw")} More</span>
              <span class="blank">from finhub</span></div>
          </div>
        </div>
      </div>
    </div>
  </div>
  <div class="grain"></div>'''
write("Kit", KIT_BODY, stage_cls="sheet sky-day t-data")

# ===========================================================================
# 13. SPEAKING — the takeover, as its own board so it can be seen without
#     flipping a tweak. The orb, the gradient, and nothing else.
# ===========================================================================
SPEAKING = f'''{sky()}
  <div class="solo">{face()}</div>
  <div class="grain"></div>'''
write("Speaking", SPEAKING, stage_cls="sky-dusk t-self s-speak",
      css='''
  /* No deck, no wayfinder, no clock, no pet: on this board they do not exist
     at all rather than being hidden, because this IS the state. The orb runs a
     little larger here than the transition lands it, so the board reads as the
     held moment rather than the arrival. */
  .solo .face { width: 486px; height: 550px; }
''')
