# Working on Jarvis

## What we are building

**A very helpful AI assistant with a stage.** Both halves matter, and the
second one is what makes him not a smart speaker.

*Very helpful* is the bar, and it is higher than "correct". He answers the
person in front of him, he answers fast, and he does the thing rather than
describing how it could be done. When a rule and a helpful answer disagree,
the rule needs a floor under it. Almost every bad day with Jarvis has been him
going quiet, and none has been him being too eager.

*With a stage* is the difference. He owns a screen and can put anything on it:
a text card, a live web page, an image, the 8-bit face, a whole browser he can
drive and grow from a card to fullscreen. So the right answer is often shown
and spoken together, never read aloud when it should be displayed. A wall of
speech is a failure of the stage. Ask what belongs on the screen before you
write another sentence for him to say.

The stage lives in two places: `web/os.html` (built from `ui/`: one screen, no
chrome but a clock and a settings gear; the room's own deck at rest, the
circle when Chris talks) and `BurseStage/` (the native app, which
owns a real `WKWebView` so a site cannot refuse to load and a panel can
actually animate).

Read **"The assistant he is asking for"** at the top of `README.md` before
changing how he behaves: nine rules, each one the residue of a bug that cost
a day. `ARCHITECTURE.md` is the target shape. `QA.md` is the human checklist
for the last physical inch.

## Ask before you touch the room

- **The TV is shared.** Chris watches it. Pushing stage state used to switch
  the input and take the screen off him. Ask first, every time.
- **The input is his, not Jarvis's.** Since 2026-09-19 nothing moves the TV to
  HDMI 2 unless Chris says so or presses it in the app. `firetv.his_screen()`
  decides, and a lit panel showing anything but the Mini is his: Netflix and
  YouTube run on the Fire TV itself, so `current_input()` answers `None` and
  that counts as him watching. New code that reaches the television passes
  `asked=True` only if a person is behind it. Everything else paints the stage
  and lets it wait behind the programme.
- **One exception, in the living room only: its idle rule.** Chris,
  2026-11-03: when nobody uses the PS5 or watches anything, the living room
  TV goes back to its screensaver. `homectl/livingidle.py` reads the TV once
  a minute while it is lit. It acts only on a clear sign that nobody is
  there: Amazon's own screensaver is up, the PS5 rests, or a video on the
  PC has sat paused for 10 minutes with no press. A playing video, an app
  on the Fire TV and a PS5 that is on are never touched. `touch
  var/living-idle-off` stops it. Do not add another reason to move the
  input without asking him.
- **And one in the bedroom: Amazon's Home goes back to Jarvis.** Chris,
  2026-11-04: a reboot left the TV on Amazon's Home, and its own 14 minute
  sleep timer turned it black. `homectl/bedroomhold.py` moves a lit TV to
  HDMI 2 after 5 minutes on Amazon's Home with no key, or when Amazon's own
  screensaver is up. It never wakes a dark TV and never touches a Fire TV
  app or another input. `touch var/bedroom-hold-off` stops it.
- **And one when Chris leaves home: the rooms go dark.** Chris,
  2026-12-02: "When I leave home ... my room turns off at least. Assuming
  the TV is not being watched and the same goes for the living room."
  `homectl/leavehome.py` waits until his phone has said away for 5
  minutes. Then the bedroom lights go off, and a TV goes off only when the
  TV-off watch (`homectl/savings.py`) says it sat on a screensaver or idle
  for 15 minutes. The living room lights go off only with its TV. Nothing
  turns back on when he comes home. `touch var/leave-home-off` stops it,
  and `var/leave_home.jsonl` has every act.
- **In the bedroom, lights off is the master.** Chris, 2026-12-25: "make it
  so that the lights off in the morning is like master". Every bedroom light
  turned off by hand in the hour before a sunrise, or during it, skips that
  alarm. Nothing on a clock may light the bedroom in the morning except his
  own alarms (`homectl/alarms.py`): the 8:00 Deep Work look is gone, because
  it lit the room while he slept, on weekends too. A new thing that fades a
  light over more than a few seconds must stop when another program sets
  that light (`fade._overruled`). `design/WAKE_AND_SLEEP.md` has the story.
- **The living room TV is shared too, and it is a Fire TV, not the LG.**
  On 2026-10-04 `homectl/lgtv.py` and `POST /living-tv` were built for an LG
  found on the Wi-Fi (192.168.1.101). That LG is someone else's TV in the
  apartment: the P3 names its own screen "Fire TV" (192.168.1.161 that day).
  Never run `pair`, and never press Connect in the phone's power sheet: it
  puts "Accept?" on the LG. `on`, `off` and `input` refuse without a
  pairing, so they send nothing. The living room needs the bedroom's way
  (adb, as in `homectl/firetv.py`), and that is not built. Before code for
  a device, read which device it is from the machine plugged into it.
- **The Mini drives the real bedroom.** It was muted on 2026-08-30 so Chris
  could work on the laptop. Confirm that is still what he wants before waking
  anything there.
- **The laptop and the Mini share a wifi, a Govee account and a Spotify
  account.** An unsandboxed local run is not a test, it is a second Jarvis in
  the same bedroom. `JARVIS_PROFILE=dev` (via `./dev.sh`) is the default for a
  reason.
- **One public URL, and it is not yours to widen.** Since 2026-09-05 the phone
  app is at `jarvis.leveragedxlabs.com`, behind the shared Google login, so
  Chris's phone needs no Tailscale. It reaches port 18130 and nothing else.
  The ear, the stage and every other port stay Tailscale-only. The camera
  arrived on 2026-09-08 and listens on no port of its own: `guard.py` writes
  two days of the bedroom to `var/cam/clips` and sends movement to Telegram.
  Since 2026-09-09 the phone app plays those clips (`/cam`, `/cam/snap.jpg`,
  `/cam/clip`), behind the same token or Google login as the rest of the
  room, by Chris's choice. That is the footage crossing the network through
  the one gated door, and it is the only way it does.
  Since 2026-09-30, Chris explicitly chose both room remotes at this URL.
  The owner-only `/living-room/` routes through 18130 to the fixed LAN P3;
  its separate gateway key stays on those two machines. Since 2026-10-06
  Aaron has the same remote fixed to the living room, by Chris's choice
  (`design/ROOMS.md`, "Aaron has the remote"); no guest reaches the bedroom,
  and 18140/9225 are not public ports. Since 2026-10-09 friends play
  Smiski Island, by his choice, each with a Smiski of their own: the
  island's pages and routes, with no token in the page, and nothing of
  either room. Chris adds a friend's address in the remote's Settings
  ("Island friends", `POST /island-friends`, the owner's only);
  `homectl/island_friends.py` keeps the list beside the gate's list and
  writes the gate's list too. A friend goes on the friends' list BEFORE
  the gate's list, or the server reads him as an owner. Never add one to
  the gate's file by hand. Do not widen this
  beyond the approved room controls, and do not remove the
  `forward_auth` block from the Caddy route: `server.py` will refuse the
  request, but a route without it is a bug you would not see until it mattered.
  Since 2026-10-08 a second address, `island.leveragedxlabs.com`, opens
  Smiski Island's phone app, by Chris's choice ("i also want to access the
  smiski at island.leveragedxlabs.com"). It has the same Google login and
  the same port, and Caddy passes only `/` (which sends the browser to
  `/island/play`, the island itself) and paths that start with `/island`
  or `/games/island`; anything else there is a 404. The page knows it is
  the web island from its address, so `/` must redirect there, not show
  it in place. So a file the island's phone app loads needs a path that starts with
  `/island`. `ISLAND_PLAYERS` in `server.py` says who may play.
  Since 2026-11-20 friends staying over get the living room remote, by
  his choice ("give them access to jarvis on the p3 in the living room").
  Chris adds each Gmail in Settings ("House guests", `POST /house-guests`,
  the owner's only); `homectl/house_guests.py` writes the gate's list
  the same way as the island's, and the first visit shows the welcome
  tour (`web/welcome.html`). Same role as Aaron: no bedroom.
  He also chose an invite link that works on its own: `/join/<code>`
  skips the Google gate in Caddy (like `/presence/report`), and its code
  only adds a house guest. Three days, six people, one link at a time.
  Jarvis's own `public_url` permission stays `deny`, which is a different
  question and did not change.
  Since 2026-12-09 another way in: Muse (and any agent Chris approves) reaches
  the room through the agent door (`~/agent-door`, `door.leveragedxlabs.com`),
  by Chris's choice ("give muse control of homectl and be able to access the
  remote for me"). Lights, looks, music, both TV remotes, light shows, TJ's
  feeder, the HomePod and the intercom's typed lines and effects; never the
  camera. `POST /fx/say` exists for the door alone: it speaks an agent's
  typed line in Jarvis's voice on a TV after the chime (Chris: "can it speak
  for me, can we give it a voice?"). The door calls this server on
  loopback with `HOMECTL_TOKEN`, only on the routes in `ROUTES` in
  `~/agent-door/app/home.py`. A route renamed here breaks a door tool: check
  that list when you rename one.

## Verify with these, in this order

```
.venv/bin/python -m unittest discover -s tests -t .   # free, a few minutes
tools/panel_e2e.py                                    # 32 steps (journey + hands), free
tools/pilot_e2e.py                                    # wiki, 2048, the shop; model sessions, no money
tools/e2e.py                                          # 12 scenarios, costs a live session
```

**unittest, not pytest.** The system python has no `websockets`, so a bare
`pytest` collects nothing useful and looks like a pass. Always use the venv.

`tools/e2e.py` speaks through `tools/mouth.py`, which joins the room as an
ordinary client, so the wake model, the transcriber, the router and the agent
are all real. It is the only harness that proves the pieces connect.

The browser pilot (`homectl/pilot`, `design/BROWSER.md`) runs as a job the
voice starts with `browse(action="do", goal=...)`. Buying is off unless the
`buy` setting is on, and even then it asks out loud and waits for Chris's
own voice. Never switch `buy` on to test: `tools/pilot_e2e.py --only shop`
does it against the pretend shop and puts it back.

The phone remote (`web/remote.*`, `tvos/media.js`, `homectl/tvos.py`) has two
tools of its own. Both run on the laptop, and no TV, light or speaker is real.

```
tools/remote_real.py --phone       # the real server and the real TV app in a window, then taps on the phone page
node tools/remote_rpa.mjs --live   # taps on the phone page with a pretend TV: both rooms, and dark mode
```

Run `remote_real.py` before you call a remote change proven. The pretend TV
skips the step where `server.py` filters the TV page's answer (`_act_result`),
and a fault in that step passed every pretend check on 2026-10-02. It needs a
built TV app: `swift build -c release --package-path BurseStage`.
It runs out of sight: the window sits under the desktop picture, takes no focus
and makes no sound (`BURSE_HIDDEN`, `HiddenRun.swift`). Chris, 2026-12-21: a
game test on his screen while he works is "super annoying". Any new tool that
starts the TV app on this laptop sets it too, and `--show` is only for when he
asks to see it. When the game checks fail, run the old code once, not again and
again.

`tools/streaming_qa.py --rounds 5` presses the real YouTube, TikTok and
Instagram through the same chain, round after round, and prints how often
each check passed. Use it when a fault is in what a real site does. Nothing
there is signed in, so TikTok and Instagram put a sign-in sheet over the feed
after a clip or two, and those checks are counted as "not run". A small
window stays on top in the corner of this Mac while it runs.

`tools/ultra_qa.py` (the bedroom's TV app) and `node tools/ultra_living_qa.mjs`
(the living room's code in a hidden Chrome) press Ultra scroll on the real
TikTok and Reels, up to ten feeds, and read what each feed shows: its video,
the box of the page on screen, its clock and its dropped frames. Both run
with this Mac's screen locked.

`tools/phone_sim/sim.sh` opens the phone remote from the Home Screen of a
simulated iPhone, the way Chris opens it, and taps it. Use it when a fault
shows only on his iPhone: iOS shows a Home Screen page in its own way (a
shorter page, its own colour behind the status bar), and Safari, a Mac and
the Browser pane do not. The steps are at the top of the script.

The five games on both TVs (`livingroom/public/games/`, `design/GAMES.md`)
have their own checks. All of them run on the laptop with a hidden Chrome as
the TV, and no room is real. The bedroom's own engine (WebKit) is checked by
`tools/remote_real.py`, which opens every game in the real TV app. Keep this
Mac's screen awake while it runs: the screen saver stops the page drawing,
and every game check then fails.

```
cd livingroom && node --test test/games.test.mjs test/game-*.test.mjs   # the door, every game's rules, a real Chrome
node tools/remote_rpa.mjs --only games    # real taps on the phone's Games button and game pad
node tools/games_audit.mjs                # frame time, press delay and pictures of every screen
node tools/games_shots.mjs skate          # pictures of one game at chosen moments
```

A game takes taps only: a press reaches the TV page as a key that goes down
and up at once, so nothing can be held. Look at the pictures after any change
to how a game draws. A check cannot tell you that it looks wrong.

`tools/panel_probe/` opens a real site (YouTube, Netflix) in the TV app's
browser engine on the laptop, with the TV app's full screen script and
`tvos/media.js`. Use it when a fault shows only on a real site. The build
line and three examples are at the top of its `main.swift`.

## The record of presses

Since 2026-10-04 every press of the remote is one row in
`var/activity.jsonl` on the Mini, for both rooms, with what the TV showed
when the press arrived: the app, the page's title and address, and the
video's place. A screen that changes gets a row of its own, so an app that
closes by itself has a time (`homectl/activity.py`).

```
ssh mac-mini 'cd ~/apps/homectl && .venv/bin/python tools/activity_report.py'
```

**When Chris says a press did nothing, read this before the code.** The
report lists the faults first: the TV said no, a press had nothing to work
on, one button pressed again and again on a page that stayed the same, a
slow press, an app that closed with no press behind it. `--timeline` prints
every row in order, `--since 3h` and `--room living` narrow it.

- **It adds no work to a TV.** It writes only what the Mini already had: the
  bedroom's stage state, and the answers the phone's page asks for anyway.
  Do not add an act or a screenshot to it without asking Chris: a screen
  capture made the bedroom TV lag once.
- **It never holds what was typed.** A press is named from the closed lists
  in `homectl/tvos.py`. The text typed, the words searched and a pasted link
  stay out, and an address loses its query except the part that names the
  video. A new action type needs a name in `press_names`, or it reads as
  `other`.
- **The living room is seen only while a phone has its remote open.** Its
  status passes through the Mini then, and at no other time. A press made on
  the P3's own page never reaches the Mini and is not in the file.
- **A dev run writes `var/activity.dev.jsonl`**, so a test never reads as a
  real evening.

## The traps that are invisible in the code

- **`swift build` is not enough.** `BurseStage.app` goes stale and you test
  yesterday's binary. Run `BurseStage/build.sh`. Since 2026-10-30 it signs
  with the TV app's own certificate (`BurseStage/signing.sh`, made once on
  the Mini), so a rebuild keeps the camera and microphone grants. A machine
  without the certificate signs ad hoc, and there every rebuild is a new app
  that asks again. Check with `codesign -dvv BurseStage.app`: the Mini says
  `Authority=Burse Stage`, not `Signature=adhoc`.
- **`var/` is gitignored, so it does not deploy.** The trained wake verifier
  must be copied to the Mini by hand after every retrain.
- **Never re-initialise PortAudio.** `ears.py` and `speech.py` share a
  process. `Pa_Terminate` deafens Jarvis, and it presents as room noise.
- **A silent failure is the normal failure here.** A mic can report healthy
  while sending pure zeros. A cache can look fresh and be stale. When Jarvis
  "does not hear me", read the voice roster and the engagement clock before
  you doubt the microphone.
- **Report the observation, not the intent.** Do not tell Chris a light moved.
  Read `/state` and tell him what it says.
- **Jev is a guess with a network behind it.** `homectl/lanepick.py` sits
  between the regex lanes and the brain and may run a lights, music or TV
  command on a sure guess. It must never be the reason he goes quiet: a
  "not for Jarvis" verdict is logged, never acted on, and every failure
  falls through. `var/jev.jsonl` says what it guessed; `tools/jev_report.py`
  reads it. No `TYPESAFE_API_KEY` in `.env` means it is off.
- **A program left running on a Fire TV costs its HDMI.** Each TV has
  1.8 GB. On 2026-10-28, 33 leftover copies of the fast keys program
  (`homectl/keysend.py`) starved the living room TV. It killed its own
  HDMI player, and the PS5 dropped off the screen every half minute.
  Whatever Jarvis starts on a TV, Jarvis must stop. When a TV leaves an
  input with no press, run `tools/tv_health.py` on the Mini first.

## The living room lamps and light shows

Since 2026-10-09 the two floor lamps beside the living room TV hold three
colour bulbs each, and a light show plays one moving picture across both lamps
and the TV strip. `design/LAMPS.md` has the whole story and the set-up steps.

- **A lamp is three bulbs.** `data/lamps.json` names the six bulbs, their
  Govee ids and where each sits. "Left lamp" means its three bulbs
  (`homectl/lamps.py`), in a command, in a look and on the phone.
- **The plug is the lamp's power now, not a light.** Nothing switches
  "Living room ikea lamp" off but a press on it. All off and the looks leave
  it on, because a bulb with no power is off the Wi-Fi (`lights.feeds_lamps`).
- **The lamp bulbs are on Govee's newer list only.** The old list
  (`/v1/devices`) does not carry the H600B. `homectl/cloud.py` reads both and
  routes by the light, so call `cloud.control` and `cloud.state` as for any
  light. A test that stands in for `cloud.call` must stand in for
  `cloud._call_v2` too, or it calls Govee for real.
- **The lamp bulbs have no LAN Control. Matter is their local link.** A
  Matter server runs on the Mini outside this repo (`~/apps/matter-server`,
  port 5580 on the Mini's own address only) and `homectl/matter.py` talks to
  it. Send a bulb one command at a time and wait for its answer: sent
  faster, it stops answering until the Matter server is restarted. A
  command with no answer in 5 seconds can still land up to 15 seconds
  later, on top of a newer one, so `matter._command` makes a bulb's next
  command wait for the one before it. Do not send a bulb anything around
  it. `design/LAMPS.md`, "The Matter link".
- **A lamp bulb answers "ok" and drops a change.** A colour and a level sent
  together: it draws the second only. Send them one after the other with
  `matter.GAP_S` between (`matter.both` and `lights._apply_matter` do). To
  know what a bulb really shows, read Govee's state
  (`cloud._call_v2("/device/state")`), not Matter's.
- **A show is one soft gradient that flows down both lamps.** Chris,
  2026-10-11: no flashing, no colour hops, nothing like "the basic RGB
  setup". 2026-10-12: top bulb to bottom bulb, one way ("goes up to down for
  each lamp"). The strip wears the same colours at the same height. A new
  show is a row of close colours in `SHOWS` (`homectl/wallshow.py`), never
  a new kind of motion. The tests fail a show that jumps or goes around the
  rainbow.
- **Three themes flash a lamp bulb on purpose, because he asked.**
  2026-10-23: "moves/flashes maybe one light in each lamp next to the tv
  everytime something moves". Bounce, Laser spin and Orbit (64 to 66):
  one bulb flashes when the thing on the screen reaches its side, and the
  rest of the lamp stays dim. The flash is a start of the bulb's own round
  on a beat of the living room PC's clock, which the page counts too
  (`homectl/themebeats.py`, `design/LAMPS.md`, "Super themes"). The
  numbers live in the shader and in themebeats: change both, then run
  `node tools/super_theme_check.mjs`. A show still never flashes.
- **Clouds (69) moves a colour from one lamp to the other, because he
  asked.** 2026-10-24, from his own picture: "the colors starting at the
  lamp and ending at the other, utilize the govee strip as well". Three
  rows of clouds drift right, each bulb height wears one row as it passes
  its lamp, and the right lamp plays the left lamp's round late. No flash.
  The rows live in `data/clouds.json` only: the shader and the bulbs both
  read them (`design/LAMPS.md`, "Clouds").
- **Skyspace (07) is the sky on the TV and the room on the lamps, his
  pick.** 2026-10-26: "sky space is fine". The TV shows one calm sky
  colour, all six bulbs wear a room colour that sets it off, a new pair
  every 100 s. It replaced the old painted Skyspace under the same number.
  The pairs live in `data/skyspace.json` only. Its round is ten minutes,
  so a bulb joins it where the clock is (`lampble.JOIN_WALL_S`), not at
  its next start (`design/LAMPS.md`, "Skyspace").
- **Four shows go their own way, because he asked for each one.**
  2026-10-13: "a lava lamp version where colors go up and maybe alternate
  on both lights", and later that day "i want to make stunning shows",
  then "Build the Halo show", "Build the Tide show", "Build the Northern
  lights show". Lava's colours rise and its lamps take turns. Halo is one
  wheel of colour that turns round the TV. Tide is a wave that crosses the
  wall. Northern lights keeps violet high and green low (`up`, `turns`,
  `lay` and `bands` in `SHOWS`). Do not give another show these switches
  unless he asks. Show him an idea as a moving picture first: that is how
  he picked these.
- **Halo, Tide and Northern lights are quicker and wider, because he
  asked.** "the colors dont seem to move as much", then "All three" and
  "Both". They run at 1.5 times the other shows' pace (`QUICK`), with
  colours far apart. That is near the bulb's limit (about one whole
  colour change in 1.2 seconds), so wider colours there cost speed.
- **Northern lights is three programs, one for each bulb height.** They
  stay in step only because every loop takes the same time, tick for tick
  (`lampprog.compile_bands`). A change to its colours changes that: run
  the tests, they hold it.
- **How fast a show moves is his.** The phone has a Speed bar under the
  shows (0.25× to 10×, `wallshow.set_speed`, kept in
  `var/wallshow_speed.json`). Two paces he was given were "too slow". Do
  not pick a pace for him: change what 1× means only if he asks.
- **In a show a lamp bulb plays a program stored inside it.** No feed of
  colours glides on this bulb: Chris called seven of them jagged. A program
  moves the light one level at a time, 36 times a second, and of that he
  said "it looks good" (2026-10-12). The Mini writes the program from the
  show's row of colours (`homectl/lampprog.py`). The living room PC gives
  it to each bulb over Bluetooth and starts it again at every round, so
  the six stay in step (`homectl/lampble.py`, `livingroom/lampble/`). Do
  not go back to a feed. Play a change on the real lamps before a push,
  and judge it with a camera, not by the bulb's answers
  (`design/LAMPS.md`, "A show is a program inside each bulb").
- **The bulb drops a sealed Bluetooth packet that begins with the byte
  `a5`.** One packet in 256, and on one link the same one every time. It
  looks like a lost command. The sender changes an empty byte so no packet
  begins with it (`Sealed` and `Dodge` in `livingroom/lampble/lampble.cs`).
  New code that sends a bulb anything over Bluetooth goes through them.
- **The P3's part of the lamp programs does not arrive with a push.** It
  is Chris's step: copy `livingroom/lampble.mjs`, `server.mjs` and the
  `lampble` folder, and run `lampble\build.ps1` on the P3. A P3 without it
  answers "not found", and the bulbs are fed over Matter.
- **A lamp bulb the P3 cannot reach is fed over Matter, in time with its
  Wi-Fi.** The bulb takes a command only when it wakes, every 0.41
  seconds. The feed sends each colour to land at a wake, with a fade that
  is still running when the next colour lands (`_Run._follow`). It shows
  steps: "jagged still ... flickering kind of". Matter has no finer way.
  Do not try again: a colour as x and y (the bulb answers "ok" and its
  light does not change), the 16-bit hue (it has none), a soft fade
  setting in Govee's cloud (none), the local network (no answer)
  (`design/LAMPS.md`, "How fast a light can follow").
- **Never send a level or a white into a fade.** It is lost, and the bulb
  still answers "ok". Stop the fade first (`matter.stop_colour`), wait
  `matter.GAP_S`, then send. `lights.apply` does this for a bulb in a show
  (`lights.before_matter`). A bulb can also hold the right numbers and show
  the wrong colour: the same colour again changes nothing, a colour one
  step off and then the right one does.
- **To see what a lamp bulb is doing, ask the bulb.** Its own Matter numbers
  (`matter.state(node, live=True)`) are live. The Matter server's copy
  (`matter.state(node)`) can be two minutes old with nothing to say so: a
  show once read it as the room's look and put the room "back" on a show
  colour. Govee's read says what the light shows, and runs seconds late
  while a colour moves. When a bulb misbehaves, read the Matter server's
  log on the Mini first (`~/apps/matter-server/logs/server.log`): it has
  every command and its answer. Filter it by the date, it holds many days.
  `GET /wallshow` reads a show's status: a POST with no show starts one.
- **A light on Govee's cloud cannot be sent a picture.** In a show it takes
  one colour about every 8 seconds. Never fix it with faster cloud calls:
  Govee stops answering after ten a minute for a light. No show starts a
  bulb's own Govee scene now: they flash.
- **An effect (fireworks, confetti) plays on the lamps too.**
  `homectl/fxlights.py` feeds each bulb one change at a time and deals a
  fast pattern out lamp by lamp. Keep it that way: a pattern sent to a bulb
  step by step is the flood that stops it answering.
- **The living room TV has a Lamps menu, and a push does not deliver it.**
  The lights page on the P3 shows the lamps as one card that opens every
  bulb (`design/LAMPS.md`, "The Lamps menu on the TV"). It needs two copies
  by hand: `livingroom/bridge/lights_bridge.py` to
  `~/.local/lib/jarvis-livingroom/` on the Mini, and the P3's files, which
  is Chris's step.
- **A lamp theme is not a look.** A theme is the six bulbs only, saved from
  the Lamps menu under a name (`homectl/lampthemes.py`,
  `var/lamp_themes.json`). A look is the whole room. Do not fold one into
  the other: Chris chose "the two lamps only".
- **Look at a show without the room.** `preview_start remote-preview`, then
  `/room-sim#living` draws the wall from what the lights were sent.
- **A show is not a reason to touch the TV.** It moves lights only.

## The screensaver says each thing once

**The rule for every theme from 2026-10-27 on.** Chris: "I want the time to
be the main thing and then nice text font, the one used in the under the sky
theme ... I don't want any boxes. I want it to be all flat against the
screen and make all themes like that from now on."

- **The time is the biggest thing on the screen.** This replaces "the clock
  is never the hero" (2026-10-24, below), which is dead.
- **Every word is in Geist,** the font of 75 Under the sky (`"Geist"` in
  `design/screensavers/frame.css`): the date, the news, the weather with
  its days, the song and "For you".
- **No boxes:** no card, panel, blur or background behind any word. All of
  it is flat text on the picture, "For you" too.
- **The news and the weather in full:** the whole headline, the weather now
  and the coming days. Still one story at a time, and each thing once.
- **"For you" is the theme's to write.** A new theme says
  `data-for-you="own"` on its frame.js tag. The TV then keeps its panel
  away and sends the lines in `Frame.data.forYou` (`tvos/standby.js`,
  `ownForYou`). 99 Clay clock is the first.
- **The old themes keep the old rules until Chris asks.** Do not redo one
  without asking him first.

The rules before that day:

On 2026-10-12 every screensaver got three panels down its right side: a
forecast, "For you" (a few lines Jarvis would say unasked) and News. Chris
took two of them out the same evening: "there's like two news for a lot of
them", "i want the weather integrated with every theme and not covering up
stuff", "Ensure no redundancy". `tvos/README.md` ("For you, the one side
panel") has the whole story.

- **Never lay a box over a theme for something the theme can say.** A theme
  shows the weather and one story its own way. Give it the data
  (`Frame.days()` in `design/screensavers/frame.js`) and draw it in that
  theme's own weather. Before 2026-10-27, "For you" was the one panel.
- **Nothing is on the screen twice:** the time, the date, the weather, the
  story, the song. With the days on the screen, "For you" drops its own
  line about the weather.
- **"More news" means a longer rotation,** not a list. One story shows at a
  time, from sixteen real ones and three jokes (`STANDBY_STORIES`).
- **Look at a theme before a push, as a TV shows it.**
  `node tools/theme_audit.mjs OUT_DIR [id ...]` takes the pictures. The
  panel cannot read words drawn on a canvas, so a theme names where the
  panel may stand (`data-for-you` on its frame.js tag).
- **"Audit every theme" meant the themes of the last week** (71 to 98).
  The first fifty keep the frame's small weather card, with no days.
- **"For you" must never be empty because a model is down.**
  `homectl/suggest.py` keeps three kinds of line: what the agent sent on
  purpose (a notice at rung 1, a reminder due soon), a model's lines, and
  the same facts read by plain rules. The rules are the floor. Do not make
  a line depend on the model alone.
- **A TV is a screen a guest can see.** No amount of money, no drinks and no
  knee score reach it. Drinks and the knee never reach the model, and
  `_clean` drops a line with an amount in it. Put a new limit there, in
  code, not in the prompt. One exception, by Chris's choice on
  2026-10-28: the bedroom's weekday morning screen shows his Schwab,
  Robinhood and Wells Fargo balances (`design/WAKE_AND_SLEEP.md`). Nothing
  else on a TV, and nothing in "For you", shows money.
- **The model has no room in reach.** It is asked through the brain's
  `personal` profile, which has no light, speaker or TV behind it. The
  plain background profile is not that: its tools are only unlisted, and it
  can still call them.
- **Each ask starts a `claude` process on a Mini that is short of memory.**
  The model is asked only while the screensaver is up, only when the facts
  or the part of the day changed, and at most once in twenty minutes.
- **"For you" is the bedroom's only.** The living room is shared. Its bridge
  never asks for it.
- **The panel has no blur.**
- **Dead since 2026-10-27: "the clock is never the hero".** Chris,
  2026-10-24: "never make the time that big". The themes made before
  2026-10-27 still follow it. A new theme follows the rule at the top of
  this section.

## A theme that goes black heals itself

Chris, 2026-11-03: "sometimes the screen in the background is just black".
Every theme's frame (`design/screensavers/frame.js`) posts a beat every 5
seconds: frames drawn, WebGL pictures lost, a few pixels read, any red
error. The screensaver (`tvos/standby.js`, "the watchdog") reloads a theme
that goes silent for 20 s, or that is lost, frozen, black or broken on two
beats in a row. A second fault within ten minutes puts the flow of light in
its place for 3 minutes, then twice as long each time.

- **When Chris says the TV went black, read the record first.** The
  bedroom's faults are rows in `var/theme_faults.jsonl` on the Mini (a dev
  run writes `theme_faults.dev.jsonl`). The living room's are lines that
  start `theme fault:` in the P3 server's log.
- **"Blank" means every pixel read is black** (no channel above 3 of 255):
  a grid of 25 points, then 24 whole rows and 24 whole columns. Nostromo
  (18) is thin lines on rgb(10,8,5) and Pulsar (38) thin lines on pure
  black; points alone called both black. `node tools/theme_watch.mjs` runs
  every theme under the watchdog and must show no fault; `--hour 23` runs
  their night.
- **Never `getImageData` on a theme's own 2D canvas.** Chrome then draws
  it without the graphics card. The beat copies a few pixels into a small
  canvas of its own and reads that.
- **A WebGL picture is read only in a frame it drew.** After the frame is
  on the screen it reads as cleared, which looks black.
- **A paused theme or a hidden page is never at fault.** WebKit stops a
  hidden page's timers, so its silence says nothing.
- **A TV with an older `frame.js` is not watched.** The P3 gets its theme
  files by hand: copy `frame.js` with `standby.js`, or nothing heals there.

## Deploying

`git push` goes to two places at once: GitHub, and the Mini's bare repo, whose
hook restarts four daemons. **A push is a deploy.** No PRs, this is a solo
repo and the history has no merges.

**Push without asking, once the work is tested.** Chris, 2026-10-13, during
the lamp show work: "push and push automatically from now on". Until then
the rule was "push only when Chris asks", and a finished fix sat and waited
for the word. What a push still needs:

- **The tests first,** and for a lamp change a run on the real lamps.
- **One line to Chris** that says what went out.
- **A look at what is playing.** The deploy restarts the server and ends a
  light show. Read `GET /wallshow` before the push and start that show
  again after it.
- **His own hand for the P3.** A push does not reach the living room PC.

## The camera

`guard.py` is the eye: one ffmpeg on the StreamCam, three outputs off that
single capture (the HEVC archive, a grey PGM for motion, a JPEG for the
alert), a pruner that keeps 48 hours, and a Telegram message when something
moves while it is armed. Stdlib only and no homectl import, like
`watchdog.py`, so it survives the day the app code is broken.

- **The camera opens and sends nothing.** It is the microphone failure with
  a different device. ffmpeg lists every mode the StreamCam has, opens it,
  reports no error, and writes a zero byte clip forever at 0% CPU. Only
  `JarvisAgent.app` holds the grant, so the LaunchAgent runs through that
  bundle. `recording` in `var/cam/status.json` means "a clip grew in the last
  minute", never "ffmpeg is alive", because the second one is always true.
- **Read `var/cam/status.json`, do not reason about it.** It carries
  `recording`, `home_because`, `brightness`, `motion_score` and the alert
  count. Every question about the eye is answered there.
- **Look at the frame before you blame the TV.** `GUARD_IGNORE` blanks
  rectangles out of the motion frame for anything that moves on its own.
  On 2026-09-08 the camera saw the chair, the closet and the dresser, and
  the TV was not in shot at all, so no rectangle is set. If the camera
  moves, pull `var/cam/snap.jpg` and look again before an empty apartment
  sends alerts all afternoon.
- **Every ffmpeg output needs its own `-r`.** avfoundation cannot guess the
  camera's rate (one 3 MB frame fills the probe budget), so an output
  without one becomes a million frames a second of duplicates, and the
  other outputs starve behind it. That was the "camera has no clock" day.
- **`touch var/cam/off`** stops recording outright. That is the switch to
  reach for when the answer to "is the camera on" has to be no.
  `var/cam/home` and `var/cam/away` force the presence guess either way.
- **A Teams call borrows the camera.** Since 2026-10-29 Teams is a bedroom
  app, for calls (`rooms` in `tvos/apps.json`). The TV app writes
  `var/cam/call` before Teams gets the StreamCam and again every 15 s, and
  `guard.py` records nothing while it is under a minute old
  (`BurseStage/Sources/BurseStage/Calls.swift`). Only Teams gets the camera
  or the microphone in the TV app. macOS asks once, on the TV, for each;
  the grant survives a rebuild only while the app is signed with its own
  certificate (the `swift build` trap, above).
- **No alert unless Chris arms it.** Since 2026-10-12 the home or away guess
  sends nothing: it had called him out for two days while he sat in the
  room. `var/cam/armed` is the only switch. The phone's Camera sheet sets it
  ("Lockdown", `POST /cam/arm`, the owner's only), and so does "Lock down
  the bedroom" on the power sheet, which also turns the bedroom off. Since
  2026-12-21 ("make it easy for me to arm in the app") it is one tap: a
  Lock / Unlock pill on the Home screen's Camera row, and a padlock key
  beside the camera key on the asleep page (the screen when the TV is off). Alerts
  start a minute after the press, so he can leave first. Armed alerts on any
  movement, home or not. The guess still labels events in the report.
  Since 2026-12-20 Leave home (`homectl/leavehome.py`) is the one other
  thing that arms it, by his choice: five minutes after his phone says
  away. It writes `"by": "leave home"` into the armed file and disarms only
  that one when his phone says home. A Lockdown he switched on stays on.
- **Light on the wall is not movement.** Since 2026-12-19 each 10-pixel
  square of the motion frame has its own change of light taken out before
  anything is counted, and the bar is 3%. Tune it on real clips with
  `tools/cam_replay.py`, never by guessing: sun on the wall sent four
  alerts in 40 minutes to an empty room before.
- **A push does not restart the eye.** The deploy hook has no line for
  `guard.py`, so the Mini keeps running the old one. After a push that
  changes it: `launchctl kickstart -k gui/502/com.chris.jarvis-guard`, then
  `pgrep -fl "ffmpeg.*avfoundation"` and expect one pid, the one in
  `var/cam/status.json`.
- **Never open the camera by hand.** A second ffmpeg holding the device
  starves the recorder, and a stray one-shot capture that hangs keeps
  holding it after the shell that started it is gone.
