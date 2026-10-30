# Jarvis (homectl)

A voice agent that lives in a bedroom on a Mac Mini. It hears a wake word
through a phone's mic, thinks with Claude, talks through the TV, plays music
on a HomePod, runs Govee lights, controls a Fire TV over ADB, and paints
anything onto the TV screen. Built 2026-08-26.

Repo: github.com/cchen0800/jarvis (private). Primary dev happens on the
MacBook Air; `git push` backs up to GitHub and deploys to the Mini (bare repo
`~/git/jarvis.git`, post-receive hook restarts the four daemons).

There are three doors, and each has its own lock. The wifi is shared and a
camera is coming, so every lock is code, not this sentence.

**The wifi.** A page that carries the control token (`/app`, `/jarvis`,
`/stage`, `/tv`, `/os`, `/room-sim`) is served only to the machine itself or
to a client that sends the token (`/app?token=<HOMECTL_TOKEN>`; phone
bookmarks carry it), the API takes it by header or query, an empty token
authorises loopback only, and the ear refuses a remote hello without it.

**Tailscale.** Still there, still works, and still the only way to reach the
ear, the stage or any port but 18130 from outside the flat.

**The public door**, added 2026-09-05 at `jarvis.leveragedxlabs.com`, because
needing Tailscale on a phone to turn off a light was the thing Chris actually
hated. It is the Mini's shared Caddy, gated by the same Google login as
FinHub and Basis. It reaches `:18130` only, so the phone app is public and
the owner can select Bedroom or Living room through that same Google login.
The living-room remote at `/living-room/` reaches the LAN P3 through a fixed,
owner-only gateway on 18130; the P3 has no public listener.

That gate is not the only lock, and this is the part to be careful with: the
request arrives from Caddy, so its address is `127.0.0.1`, which is the one
address `page_allowed` used to trust with no token at all. A proxied request
is therefore judged on its own rule and inherits nothing from that address.
The gate in front must name the person, and the name must be on the list
`oauth2-proxy` itself reads, so the list stays in one place. A client on the
wifi that invents `X-Forwarded-For` stays on the token rule, because only the
machine itself can be `127.0.0.1`. No gate, no header, no match, 401.

**And that second lock was the only one.** On 2026-09-06 Megan signed in with
Google, walked through the gate, and Jarvis refused her: the gate had
`email_domains = [ "*" ]` in its config, and a `*` there overrides the
allow-list, so the list was loaded, watched and ignored while every Google
account on earth got in. Jarvis said no because Jarvis reads that list
itself; FinHub, Basis, the CRM and the rest read nothing and would have
served their whole page. The gate is fixed (the list is now the only rule)
and each app names who it answers to in the Caddyfile as well, because a gate
can fail and one lock is not a lock.

Megan is on the list now, at Chris's ask, and she is on it for this app only.
The Caddyfile keeps her out of the others. And the refusal she read was JSON
telling her to append `<HOMECTL_TOKEN>` to the address, which is both useless
and alarming, so someone the gate named and this room did not now gets a page
that says so in words.

Jarvis himself still may not publish a URL: `public_url` stays `deny` in
`homectl/permissions.py`. That rule is about what the agent may do on his
own, and it did not change. This door is Chris's, opened by hand.

## Living-room P3 launcher and phone remote

`livingroom/` is a separate Windows/Node controller for the Lenovo P3. Its
Apps first launcher opens 26 streaming services in Edge, and a paired phone
provides a touchpad, remote, keyboard, service shortcuts and a Living room
tab for lights, brightness and colour. Simple commands open services or
control the living-room lights. It keeps its own browser profile and does not drive the bedroom
TV, lights or microphone. See [livingroom/README.md](livingroom/README.md)
for setup, pairing, networking and the limits of website playback. Start it
from a signed-in Windows desktop, not an SSH session. Since 2026-10-01
`https://jarvis.leveragedxlabs.com` is the TV remote itself (`tvos/`), with a
room picker: the bedroom at `/`, the living room at `/remote?room=livingroom`
through the gateway. The P3's own page stays at `/living-room/`, and the old
phone panel at `/app`. The Google-gated living-room remote needs no local
pairing code; local LAN pairing continues independently.

## Music curation

Jarvis can inspect saved Spotify playlists and albums with `music(library)`;
a name/artist narrows the results and a returned URI opens track samples.
`music(curate)` replaces the current playback context with a real library
selection. Chris's explicit preference in `data/music_preferences.json` is
peaceful music at home, starting with his **bassanova** playlist. A specific
request takes precedence. An unclear mood or ambiguous selection gets one
short question, without starting a guessed album.

“Change the music” and rejection of the style go through curation; “next song”
still skips one track. Curation avoids the current track and prefers a
different artist among the available samples. Confirmation waits for Spotify
to report a different playing track in the requested context. Skip also
checks track identity, and failure reaches the spoken reply. Library reads
cache for six hours; session startup reads only local preferences.

Playlist parsing supports Spotify's [renamed playlist fields](https://developer.spotify.com/documentation/web-api/tutorials/february-2026-migration-guide)
and the legacy fields. This is library metadata and explicit preference-based
selection, not audio analysis or automatic mood detection. These commands
change playback, not the contents of saved playlists.

## Camera clip reports

The phone app's **Room → Camera** view includes a Sentry report of all retained
clips, with total motion events, activity while away, day and activity filters,
and a CSV export of the complete history. Select a clip to see its event times;
tap an event to start playback two seconds before the movement.

`guard.py` records five-minute segments by default (`GUARD_SEGMENT_S=300`) and
keeps the existing 48-hour window. A stop or restart may leave a shorter clip.
Motion observations are saved beside each MP4 in a JSON file, including the
observed interval and low-light limitations. Nearby movement is grouped into
one event; activity is recorded at home as well as away. Existing Telegram
alerts still follow the away and cooldown rules.

Older clips without event history remain visible as **Activity not recorded**.
They are not retroactively analyzed. Clip durations are estimates from file
timestamps, with the original segment limit preserved for older recordings.
The clip and its activity report expire together. All camera routes keep the
existing authentication.

Deploy both `guard.py` and `server.py` with `web/index.html`; restart the guard
and server. If the Mini's `.env` explicitly sets `GUARD_SEGMENT_S=600`, change
it to `300` so it does not override the new default. The report's segment size
comes from the running guard's status.

## The assistant he is asking for

Nobody wrote this brief in advance. Every rule below is the residue of a
complaint or a bug, so read it before changing how he behaves. Each one of
these cost a day to learn.

**Answer him.** Nearly every bad day with Jarvis has been him going quiet, and
none has been him being too eager. A television enrolled itself as three
residents and the crowd rule gagged him. A reply window closed mid-sentence,
and the only way to reopen it was the name he was already halfway past saying.
A microphone delivered pure zeros for an hour while every status line said
healthy. From the bed all three look identical: the machine is broken. So any
signal that can silence him needs a floor under it, and **being named outranks
every other rule**. The safe direction here is one way.

**Do not butt in.** The same coin, other face. He lives alone, so a second
voice in the room is a conversation he is not part of. The fix is never an
instruction to the model, which will read it and then answer anyway. Close the
microphone: room audio reaches the model only while he is engaged, so there is
nothing to be polite about ignoring. Gate the ear, not the tongue.

**Make the rule structural, not written.** A rule the model can read is a
suggestion. A tool that is not there is a rule. He used to invent search URLs
and get dead pages, so `stage_search` now takes a site name and a query and
builds the URL itself. He used to guess which result was third, so `pick` takes
a description and scrolls to look. Both bugs closed for good, and neither
needed a paragraph in a prompt.

**Report what happened, not what was intended.** He once answered "bedroom bulb
is on now" without ever calling the light tool, and the bulb stayed off. A
confirmation of something that did not happen is worse than an error.
Every panel action now returns `landed`, which is a fresh read of the page
after the click, not a restatement of the click. If a claim can be checked, the
code checks it before he says it.

**Show it, do not read it aloud.** He has a screen, so a list, a price, a map
or a page belongs on it, with one spoken sentence pointing at it. Speech is the
worst way to deliver anything a person needs to scan or keep. A long answer
read to the room is a failure of the stage, not a triumph of the model.

**Answer the small thing instantly.** "Lights off" must not wait on a language
model. Regex fast lanes in `server.py` run lights, looks, music and the TV with
no model call at all, and the model only sees what the fast lanes decline. A
one-second light and a four-second answer feel like two different machines, and
that is the point.

**Keep it in the room.** The wake word, the transcriber, and the voice
fingerprint all run on the machine. Nothing is billed while the room is quiet,
nothing leaves the house to turn on a lamp, and there is no public URL, ever.
The cloud is for thinking, not for hearing.

**Recover without him.** He should never have to open a terminal to fix a
microphone. When the mic goes to digital silence, `ears.py` restarts the
appliance itself, twice at most, and writes down why. Anything that fails
silently must either heal itself or say so in a log line that names the
observation, not the guess.

**Short out loud, complete in writing.** A spoken answer that runs three
sentences is one sentence too long, and he will talk over it. The same brevity
rules on Telegram made him thin and useless, so tone gives way to substance
when the two disagree. Cut words, never content.

**A job, not a click.** Anything on a web page that takes more than a step or
two is handed to the pilot (`homectl/pilot`) as one goal in Chris's words,
and the pilot works the page while the voice keeps talking. The voice model
used to drive a page one click per turn, four seconds a click, and a ten
step job was a minute of him waiting on a model built to talk. His own
words stay instant: "scroll", "back", "stop", "bigger" are fast lanes, and
"stop" ends a job before any model hears it. Buying is behind a ceremony
and a cap, never behind a prompt. See `design/BROWSER.md`.

What he is not: a chatbot with a speaker, a smart-home app with a personality,
or something that needs supervising. He is an appliance. The test is whether
Chris can stop thinking about him.

## Components

- **server.py** (`:18130`) - the room API. Regex fast lanes run plain
  commands (lights, scenes, music, TV) with no model call. A sentence the
  lanes miss gets a tenth-of-a-second guess from Jev first (see "The
  quick guess" below). Everything else goes to the warm brain. Owns the
  TV stage state.
- **ears.py** (`:18132`) - wake word ("hey jarvis", openwakeword) + local
  STT (Parakeet on MLX). The phone page streams 16 kHz PCM over a WebSocket.
  Ducks Spotify while listening; deaf while Jarvis's own voice plays.
  The camera's own microphone has an off switch ("Room microphone" in the
  phone panel): off closes the capture stream and drops the local ear out of
  the arbitration, so the room genuinely hears nothing. It is the half of a
  pair - the other half is the button below.
- **`POST /listen`** - hold to talk, and the way in when the room microphone
  is off. The phone records while the button is held, resamples to 16 kHz and
  posts the whole clip; `homectl/listen.py` hands it to ears.py, which owns
  the only speech model in the house, and the sentence then goes through the
  same `/ask` router the Talk screen's text box uses. HTTP on purpose: the
  ear's port is Tailscale-only, and this works from anywhere through the one
  public door. Since 2026-10-29 the phone remote's **Ask** key (top row,
  beside power) is this button, in both rooms. It sends `room=` (the room
  the remote is on): a light or a look with no room named means that room
  (`config.asked_from`), and from the living room the bedroom's TV, screen
  and music lanes are skipped and the model is told the room. `show=1` puts
  a model's answer on that room's TV as a card (`tvos/fx.js`, kind
  `answer`), unless it names money or health (`suggest.private`). The
  owner's only: not on a guest's remote, not in `REMOTE_PATHS`.
- **brain.py** (`127.0.0.1:18134`) - one warm Claude Agent SDK session
  (haiku). No-tool answers in ~2 s. Recycles after 30 min idle or 40 turns.
- **mcp_server.py** - MCP tools for the brain: lights, scenes, say, tv,
  music (Spotify), display (put text/html/image/url/face on the TV).
- **watcher.py** - Messages/call watcher. A burst becomes one spoken
  announcement with the sender's real name, gated by `homectl/ambient.py`.
  Texts are off by default ("Read texts aloud" in the phone panel): by
  2026-09-04 he had read 153 of them into the room, purchase codes included,
  and Chris asked him to stop. Missed calls follow "Spoken announcements".
- **watchdog.py** - the one process whose job is to say the room is dead:
  agents loaded, `/health`, the ear and brain ports, the stage report, the
  stage binary's freshness against its source, the installed deploy hook. It
  watches and only watches (an unloaded agent might be Chris muting the room
  on purpose), tells Chris on Telegram once per fault per six hours, holds
  the buzz through quiet hours, and rotates any log past 50MB.
  `touch var/watchdog.snooze` is the "I know, on purpose" dial.
- **homectl/standby.py** - the off switch. One fact everything that can make
  noise on its own reads first. See *Being addressed, and the off switch*.
- **homectl/voices.py** - who is talking. A local voice fingerprint per
  utterance, so Jarvis knows when Chris is not alone and tightens up.
- **homectl/ambient.py** - when Jarvis speaks first: quiet hours
  (23:00-08:00, lights-only, words held for morning), the clock-driven
  room mood, and the morning brief that waits for Chris to stir.
- **homectl/presets.py** - the saved looks, in `var/presets.json`. Seeded
  once from `scenes.SCENES`, Chris's from then on. `scenes.py` is now a
  thin front over it. A saved look is speakable the moment it is saved.
- **homectl/lightshow.py** - the light show. "Put on a light show", "do a
  wave with the lights", "make the lights dance": six named shows (medley,
  wave, rainbow, party, fire, ocean) that run about thirty seconds and then
  put the room back. The thread lives in the server, so "stop the light
  show" works from any door. A light Chris touches mid-show is his.
- **homectl/echo.py** - `/echo Steven 🔥` from the Burse Telegram bot. The
  word and the emoji scatter across the TV like the iMessage echo, his voice
  says the word eight times up and down the octaves, and the lights hit a new
  colour on every take. `burse/skills/echo/SKILL.md` is the OpenClaw skill
  behind the slash command; it goes through the model, which calls the
  `echo` MCP tool (OpenClaw's direct tool dispatch cannot see MCP tools).
  Install it in the Burse workspace on the Mini by hand, it is not part of
  the deploy.
- **homectl/glow.py** - TV glow. The light behind the TV takes the colour of
  the photo on the screen. The page samples the picture it is drawing (a
  screen capture is what made the TV lag) and sends one colour with its ack;
  this paints it. A setting (`glow`, off by default), flipped from the gear,
  the phone, "match the TV", or the `tv_glow` tool. It tints a light that is
  on and never wakes one, yields to a light show and the voice lights, and
  puts the light back when switched off. A look Chris picks is law over it
  (2026-09-10): a key, a phone tile or a spoken look switches the glow off
  and the TV light keeps the look. The clock's mood does not.
- **homectl/projects.py** - where he left off. One record per project in
  `~/context/jarvis/projects/<slug>/`, which Syncthing carries to the Mini:
  a snapshot of the checkout (branch, uncommitted files, recent commits, the
  title of the Claude Code session that was open) written by the laptop
  after every Claude Code turn (`tools/project_snapshot.py`, a Stop hook),
  and an append-only log of what Chris said about it (ideas, the next step,
  open problems, wrap-ups). "Where was I with Jarvis?" is a fast lane and
  the `where_was_i` tool: the card goes on the TV, one sentence is spoken,
  and a next step nobody wrote down is reported as missing, never invented.
  "Add an idea to this project" and "I'm done, wrap this up" are
  `project_note`. "This project" is the one touched last; two touched
  within twenty minutes are a question. See `design/CONTEXT.md`.
- **homectl/tvqueue.py** - the TV queue, in `var/tvqueue.json`. Links,
  searches and "queue this" (the page open on the stage) collect all day;
  "play the queue", "next video", "pause the video", "what's next" are fast
  lanes, the rest is the `tv_queue` tool through every door. Playing goes
  through the stage panel and reads back what landed; pausing writes the
  position down, so "resume what I was watching" goes back to it. Clearing
  needs a spoken yes. Titles come from YouTube's keyless oEmbed.
- **homectl/** - the package: `lights` `cloud` `scenes` `speech` `spotify`
  `firetv` `stage` `config` and friends.
- **web/index.html** - the phone panel: five tabs. Lights (per-light on/off,
  brightness, colour, white temperature), Looks (saved scenes), Panel, Talk,
  and Mic. Lights paints itself from one `GET /room` call. Panel is a manual
  control board: one button for every tool Jarvis can call (TV power, input,
  apps, volume, brightness; music; screen; signals; cloud quota and speakers),
  hitting the same HTTP routes his own tools use.
- **web/jarvis.html** - phone mic panel (orb UI).
- **web/os.html** - the stage at `/os`, `/stage` and `/tv`: a clock, a gear,
  the room's own rotating deck, and a circle that swells when Jarvis speaks.
  **It is a build artifact** - see *The OS* below.
- **launchd/** - the LaunchAgent plists (server, ears, brain, watcher, the
  stage, and `spotify-device`, which keeps a Spotify Connect player in the
  room because the Web API is a remote control and not a speaker).
- **tools/cdp_probe.py** - screenshot/inspect the kiosk Chrome through its
  local DevTools port (9223). This is how the agent verifies the TV.

## The quick guess (Jev, since 2026-09-20)

The regex fast lanes catch the sentence he says most; they cannot catch every
way he says it. "Make the lights brighter" missed by one word and cost 9.1
seconds through the brain; "turn everything off" cost 24. So between the lanes
and the brain there is now one guess.

**What it is.** Jev is a model from TypeSafe AI that does not write text. It
reads the sentence and answers typed questions about it in about a tenth of a
second: which lane was this (lights, music, TV, a website, a question, not for
Jarvis at all), and if it was a room command, which action. `homectl/jev.py`
is the one HTTP call; `homectl/lanepick.py` turns the answers into a decision;
`server._jev_intent` runs a sure decision with the same calls the regex lane
would have used, so the room cannot tell which one heard him.

**What it may do.** Only three lanes are ever acted on: lights (on, off,
brighter, dimmer, a named colour), music (pause, resume, next, previous) and
the TV (on, off, louder, quieter, mute). Everything else falls through to the
brain, and so does any guess below the bar ("How sure the guess must be" in
the phone panel, default 0.75), any action Jev calls "other", and any failure:
no key, no network, a slow reply (capped at 1.5 s), a bad answer.

**What it may never do.** Silence him. Jev also answers "was that even said to
Jarvis", and the answer goes in the log and nowhere else. A sentence Jev
thinks was the television still reaches the brain, because being quiet is the
failure this room has never forgiven.

**Turning it on.** `TYPESAFE_API_KEY` in the Mini's `.env` (the key comes from
typesafe.ai, waitlist as of September 2026). No key, and the room is exactly
as it was. The panel gear has the toggle and the bar. `JEV_MODEL` is pinned
to the version that answered on 2026-09-20 (`jev-1.13.0`) so the guesses do
not drift; move the pin on purpose, after reading the report. In the dev
profile Jev is off, like every other cloud, so a test run never leaves the
machine; `JARVIS_DEV_REAL=jev ./dev.sh` turns it on for a laptop session.

**Judging it.** Every guess is one row in `var/jev.jsonl`, acted on or not.
`.venv/bin/python tools/jev_report.py --days 7` says how often it was sure,
what it ran, how long it took, and what it saw but would not touch. If the
"not sure enough" list is full of sentences that look right, lower the bar; if
it ran something he did not mean, raise it or turn it off.

## Developing on the laptop

`JARVIS_PROFILE=dev` runs the whole agent with no hardware. The brain, the
tools, the prompts and the web pages are the real ones; only the last inch is
faked. Lights, the Fire TV and Spotify record what they were asked to do, and
`web/room.html` draws the result.

```
./dev.sh
```

- **`/room-sim`** - the simulated bedroom. Each Govee light is drawn in its
  own shape (the bars either side of the TV, the backlight blooming behind
  it, the lamp and the bulb at bed height) and glows at its actual colour and
  brightness. Beside it: now playing, what Jarvis said, and a live event log.
- **`homectl/devmode.py`** - the simulated room state, and the fake answers
  for adb and the Spotify API. Long-polled at `GET /dev/room`, cleared by
  `POST /dev/reset`.
- **`JARVIS_DEV_REAL=lights`** (or `./dev.sh --real lights`) lets one
  subsystem through to the real hardware while the rest stays simulated.

Why it is sandboxed by default: the laptop and the Mini share a wifi, a Govee
account and a Spotify account. An un-sandboxed local run is not a test, it is
a second Jarvis in the same bedroom, doubling announcements and eating one
daily cloud quota twice.

### Burse on the laptop, for real

The opposite of `dev.sh`. Nothing is simulated: the same appliance binary runs
in a window on the MacBook and talks to the one Burse on the Mini over the
tailnet. It is a front door, not a second agent.

```
BurseStage/laptop.sh run
```

`run` builds and runs in the foreground, which is when macOS asks for the
microphone. Answer that once, then `laptop.sh install` puts it in
`~/apps/burse-stage` and loads it at login. `laptop.sh status` prints what the
app says it is actually doing, and `laptop.sh stop` unloads it.

The same binary behaves differently on the two machines, and `BURSE_ROOM` is
the whole difference:

| | Mini (`BURSE_ROOM=1`) | MacBook (`BURSE_ROOM=0`) |
|---|---|---|
| Window | borderless, fullscreen on the TV | 1180x760, movable |
| Microphone | pinned permanently, it IS the dock | borrowed, given back on quit |
| Answer | out loud on the room speaker | this machine's own speaker |

That last row is the one that kept going wrong. The wake word fires on the
Mini either way, because that is where the ears are, so an answer used to be
delivered to the bedroom while Chris was sitting in another room. From the
laptop that is indistinguishable from a dead microphone. Both answer paths now
follow the asker: `say` text comes back on the socket and is spoken by
`Voice.swift`, and a live conversation streams his voice back as 24 kHz PCM
for `Speaker.swift` to play.

### The looks on the laptop keyboard

Since 2026-09-10 the phone's grid of looks answers to the number row, with
no wake word and no window. ctrl+option+1 through 9 put on the looks in the
order the phone shows them (Deep Work, Trading, Wind Down, Movie, Workout,
Evening, Sleep, Night, and whatever Chris saves next), so a press is the same
as tapping that tile.

```
JarvisKeys/keys.sh install
```

That builds `JarvisKeys/main.swift` with `swiftc`, puts it in
`~/apps/jarvis-keys`, and loads it at login as `com.chris.jarvis-keys`.
`keys.sh run` does the same in the foreground with the log on the terminal,
`keys.sh keys` asks the room which number is which, `keys.sh status` shows the
last presses, and `keys.sh stop` unloads it.

The agent knows nothing about the room. At launch it reads `GET /keys`, and
every press sends its number to `POST /keys/press`; `homectl/keys.py` decides
what a number means by reading the presets in the order he keeps them, so a
look added or dragged to a new place on the phone renumbers the keys with no
change on the laptop. `cli.py keys` and `cli.py press <n>` are the same two
calls from a shell on the Mini.

It uses Carbon's `RegisterEventHotKey` on purpose, because that is the one
global-shortcut API on macOS that asks for no Accessibility or Input Monitoring
grant. A rebuild loses nothing, which is the opposite of BurseStage and its
microphone.

**Echo cancellation is off**, on measured evidence rather than preference.
`setVoiceProcessingEnabled(true)` was meant to be the reason this is native
rather than a browser tab. On the MacBook it delivers perfect silence: the tap
fires, the converter succeeds, the frames leave, and every sample is a zero.
The same sentence played into the room, twice:

```
BURSE_AEC=1   taps 33   peak 0.000
BURSE_AEC=0   taps 47   peak 1.000
```

Giving the unit an output path to reference, the usual advice, made it worse:
taps went to zero. So the microphone is simply shut while Burse talks, which is
observable in `status.json` as `gate_stats.muted`. The cost is barge-in, and
`BURSE_DUPLEX=1` buys it back if you are wearing headphones.

`peak` in `status.json` exists because of that day. Counting frames proves
audio is flowing and says nothing about whether it is audio: 881 frames of
digital silence look exactly like 881 frames of a conversation from outside.

## QA

Run the safe component contracts before touching the room:

```
./qa.py
```

The runner forces the dev profile and covers voice fast lanes, every integer
light brightness from 0 through 100, TV power/input behavior, stage delivery,
and the Home dispatch latency budget. Then run [QA.md](QA.md) on the Mini for
the wake word, real light readback, TV panel/input, audio and across-the-room
visual checks that software cannot honestly simulate. The browser has its own
two: `tools/panel_e2e.py` for the hands (free) and `tools/pilot_e2e.py` for
the pilot, 2048 and the buying ceremony on the pretend shop (model sessions,
no money).

The profile lives in `.env`, which is gitignored, so `git push` can never
deploy dev mode to the Mini. Anything hardware-shaped - HDMI audio to the TV,
the Fire TV kiosk, the StreamCam, real echo behaviour - still has to be
verified there after a push.

## The bedroom, and nothing else

Jarvis is a bedroom agent, but the Govee account holds lights in other rooms
and he kept folding them into "all lights" and mentioning them unprompted.
`config.DEFAULT_EXCLUDED_LIGHTS` hides those, and `lights.inventory()` is the
one place that applies it. Everything downstream reads that list, so a hidden
light is absent from scenes, from "everything off", from the room summary the
brain is given, from the phone panel, and from anything he can say. Naming one
out loud gets the reason back ("not in the bedroom") rather than a list of
lights he does control. Override with `LIGHTS_EXCLUDE` in `.env`; an empty
value gives him the whole account again.

## His day

Until 2026-09-01 every turn carried the room (lights, screen, clock, who is
talking) and nothing carried the person. `homectl/today.py` writes Chris's
day as a few plain sentences from the sources that change daily, and three
mouths speak from it so they cannot disagree: the live persona's `TODAY`
block, the router's per-question parenthesis, and the morning brief, which
used to be composed blind. The deck gets two cards from the same facts (the
training row, last night's sleep). Cached five minutes.

- **`homectl/health.py`** - hands on Basis, the health coach on the same
  Mini (`~/apps/basis`). Reads come from `basis.db` read-only: sleep against
  the week, drinks against the cap of five, the last knee score and whether
  the morning-after number is still owed, which lift day is up, the weight
  trend. Today's row of the weekly plan comes from the newest
  `~/health/training/week-*.md`, matched by date, not row position. Writes
  go through Basis's own endpoints so its safety checks run. The `health`
  tool is on every door (`live.Tools`, `HTTPTools`, `/body` and `/body/log`,
  MCP `health` and `health_log`) and all of them end in `health.run`. No
  confirm step: a drink is not money, and the answer carries a fresh read.
  Not `/health`: that is the unauthenticated liveness probe.
- **Calendar facts without a calendar**: payday (15th and last day), rent
  day on the 1st and the purchases he holds for it, and the weekend, when
  Megan is usually over and the TV is hers.
- **FinHub and the home list** ride along: who owes him, what is unpaid,
  what is open on the TV to-do.
- **Nothing private on the screen.** Drinks and the knee stay spoken. The
  deck is visible to whoever is in the room.

Dev profile: `BASIS_DB` and `HEALTH_DIR` point at `var/dev-context/`, never
at the laptop's real files. Set them in `.env` to point at something else.

### Remembering once, finding it fast

`remember` files by reflex, which Chris asked for, and the cost was the
skateboard bearings in the inbox nine times in two days under four word
orders. It now dedupes on word overlap within seven days and answers
`already: true`. `recall` is the other direction with no model in it: it
scores every inbox and journal line by the words in the query and hands
back the best few, so "where did I put the bearings" is one local hop.
`ask_brain` stays for what recall does not hold.

## Night mode

The `night` scene is the blackout: every light off, a black stage kind on the
TV (nothing drawn at all), and the panel dropped to its dimmest. The TV stays
on. It is the speaker: `SPEECH_ROUTE=system` sends his voice out over HDMI,
and a TV in standby left Jarvis mute all night (that was how night mode worked
until 2026-09-01). So the room goes dark on a black frame, not on a sleeping
panel, and he can still answer from the dark.

A preset can still ask for standby (`tv.standby` in var/presets.json); night
just no longer does. The store carries a version, and version 2 strips standby
from the builtin night on every box the moment the code lands, so the Mini's
store did not need a hand edit.

The panel level is the Fire OS setting `system screen_brightness` over ADB;
102 is this TV's normal level and the power manager clamps anything under 10
up to 10, so 10 is the software floor. This TV exposes no vendor picture
service over ADB, so there is no backlight slider below that.

Any other scene restores the saved panel level and clears the stage back to
the clock. None of them wake the TV: that stays a deliberate act.

## The active screen

The screen the TV holds when Jarvis has nothing else up. It is one screen with
two views:

- **presence** - his face owns the frame, the clock sits small top right.
- **brief** - the face drops to a badge on the left, still animating, and the
  tiles come forward: now playing, Kalshi equity and today's P&L, the room
  scene, anything held for the morning, and the last thing he said out loud.

**"Home" means his screen, never Fire OS's app grid.** `firetv.home()` used to
send `KEYCODE_HOME`, so "go home" or "back to your screen" landed on the Amazon
launcher, and the model called it straight after a correct `watch stage` and
undid it (measured 2026-08-27). It now restores the stage, in one place that
all three dispatchers share. The launcher is still reachable as the `launcher`
action, which nothing Chris says by voice means.

`GET /screen` feeds the tiles. Spotify is cached 15 s and the read-only Kalshi
P&L dashboard (`PNL_API`, default `127.0.0.1:5054/api/overview`) 60 s, so the
page's 15 s poll costs nothing metered. Any change in that data brings the
tiles forward for 25 s, then the screen relaxes back to presence. `display`
with kind `dashboard` pins the tiles up; `clear` hands the screen back to him.

Jarvis always knows what is on it: `_screen_line()` turns the panel's own
power and input, the stage state, and the tile values into one sentence that
rides with every question, so "what's on the screen?" is answered from truth,
not memory. A dark panel or a TV parked on another input says so plainly,
and the stage is then reported as what Chris *would* see, never as what he
does. Power and input come from the wake watcher's poll, which is free but
lags a power or input change by up to `TV_POLL_SECONDS`.

## The browser pilot

`design/BROWSER.md` is the plan and the record. Two layers.

**The hands** are native acts in BurseStage (`BrowserPanel+Acts.swift`): a
real key press, a click at a point, a photograph of the panel, a wait, a
find, a scroll to a phrase, a running scroll, zoom, a dropdown pick, a line
on the panel bar, a read-only DOM probe, and whole-page media suspension for
confirmation windows. Keys and clicks are `NSEvent`s
handed to the web view's own `keyDown` and `mouseDown`: a synthetic key
cannot carry a `keyCode`, a synthetic click is untrusted, and through the
window they were delivered and ignored. Every act answers on
`/stage/act-result` with its id; the routes (`/stage/key`, `/stage/click-at`,
`/stage/shot` + `GET /stage/panel-shot`, `/stage/wait`, `/stage/find`,
`/stage/scroll-to`, `/stage/scroll-run`, `/stage/zoom`, `/stage/select`,
`/stage/note`, `/stage/dom`, `/stage/silence`) hand back the observation. The walker
(`browse.SNAPSHOT_JS`) carries a box for every element in the same fractions
a photo uses, values, states, headings, the visible text, and flags adverts.
The stage keeps a short queue of acts (`acts`), because one slot lost a key
press to the bar note that followed it. Acts carry a process epoch and the
stage page durably remembers the last dispatched id for that epoch, so a
server restart runs new ids while a UI/app reload never repeats old clicks.

**The pilot** (`homectl/pilot/`) is a loop over the hands: it looks at the
page (the tree as compact text, a photo when the layout is the meaning),
picks an act, runs it, looks again. It runs on the Claude Agent SDK like the
brain, with the hands as in-process tools, and it is a job: `/pilot/start`,
`/pilot/status`, `/pilot/stop`, and `/pilot/run` which holds until the end.
The voice's `browse` tool has one action for it, `do`, with the goal; the
live session's slow-tool race says "on it" and delivers the result when it
lands. After eight quiet seconds the room says the current step. Only one job
may own the page, including while the prior model session is disconnecting.
Forty steps or four minutes ends a runaway, with bounded SDK query, interrupt
and disconnect paths. The bar on the panel shows the step,
and a dot lands where the next click is going.

**Skills** are what the pilot knows about a kind of page: `amazon.py` (real
Amazon plus the pretend one at `/shop`) and
`game_2048.py`, which plays the room's own copy of the game (`web/2048.html`,
because the original site now draws its board in a canvas) with a local
expectimax and no model: a 256 tile in ninety seconds.

**Buying** is three tiers decided in code (`pilot/policy.py`): free
(reading, moving along), confirm (add to cart, a risky word, anything on his
mail or money: `confirm_click` asks him out loud and clicks on his yes), and
the ceremony (`place_order`: reads the order back from the review page,
total, address, card and delivery, waits for his yes under the caps, clicks,
reads the order number, files the receipt to `var/purchases.jsonl` and
`~/context/finances/purchases/`). Settings: `buy` (off by default),
`buy_limit` ($100; above it the yes must say the amount), `buy_day_limit`
($300). Only the Amazon adapter and local fake shop may place an order. The
line items and order facts come from adapter-owned checkout containers; the
approval binds the exact URL (including an SPA fragment), ref, label, items,
total, card, address, delivery and review hash, is single-use, and is checked
again in WebKit immediately before the click. The yes has to carry the voice
fingerprint made from that same utterance and match a voice explicitly named
Chris; page media is suspended while the question is open. Missing identity
or media suspension fails closed to the authenticated text control, and a no
with a yes in it is a no. Passwords, codes and cards are refused with no way
through, and Amazon's sign-in is done once by hand on the Mini's stage.

Harnesses: `tools/panel_e2e.py` (the hands, free), `tools/hands_spike.py`
(the four Phase 0 questions), `tools/pilot_e2e.py` (Wikipedia, 2048 and the
pretend shop with the ceremony; costs model sessions, spends no money).

## The OS

`/os` (also `/stage` and `/tv`) is one screen with no chrome: black, the time
and date dim in the top left, and a faint gear in the bottom right that opens
the settings sheet (the microphone input picker, then every row from
`homectl/settings.py`; Escape closes it). Everything else on it is content,
one thing at a time, and every change moves rather than cuts (Framer Motion).

**At rest** the room shows its own deck, built by `ambient.ambient_cards` and
repainted every five minutes by `ambient.screen_tick`: what he is noticing,
net worth, the Kalshi account, the last message, what is playing, four
headlines from the news feeds, the weather, a fun fact, and a full-bleed
photo that changes with every repaint. Notices stay first; the rest is
shuffled so it never opens on the same card. A card holds for 12 seconds.
Chris asked for this on 2026-09-01: more than the same three numbers going
round, and a screen that is never just a wall of text.

**When Chris talks to him** the deck steps aside and a cream circle comes up
alone. It breathes when idle, sits larger while he listens, flutters while he
thinks, and swells with a modelled speech envelope while he talks. The swell
is **synthesised**: Jarvis speaks through the HomePod, so the browser never
sees the waveform. A thing Chris ASKED to see (a text card, an image, a page)
stays up while he talks about it; only the room's own deck yields.

**He draws all day, with two hands.** `ambient.shape_tick` puts a drawing up
every ten minutes in the daytime and each one holds until the next, so there
is always something over the deck while the room is awake. It tosses a coin
between the hands, and no model draws either one.

*In three dimensions* (`homectl/shape.py`, `ui/src/shape.js`): a torus knot,
a tunnel of rings, a city the camera flies down. The page owns the camera,
the glow and the beat, and draws light on the black of the screen with no
frame round it. Chris, 2026-09-02: "no outline, just put it on top of the
black like the rest of the screen."

*Freehand* (`homectl/doodle.py`, `ui/src/doodle.js`): a fern, a skyline, a
cup of coffee, a line that wanders across the page and loops twice. Drawn in
ink, stroke by stroke, at the speed a hand moves. This one was deleted on
2026-09-02 and brought back on 2026-09-08, because Chris missed it: "Bring
back doodling. I like the doodling ... it kinda looked a little too robotic.
I kinda want something more actually elegant and cool."

Robotic was the renderer, not the drawings. The first version put the model's
path data on an SVG `d` attribute and swept a dash offset along it: one
width end to end, dead straight between the typed points, the same constant
speed on every stroke. So **the pen now lives in the page and the data stays
exact**. `doodle.py` emits a real circle and a real spiral; `doodle.js` gives
every stroke a tapered ribbon, two octaves of tremor, an overshoot where a
closed shape crosses its own start, rounded corners because no hand makes a
sharp one, ink that pools where the line turns, a wash that does not quite
sit inside its outline, and a pace that goes as the stroke's length to the
0.72 with a real gap while the pen travels. Never fake a hand in the data:
two hands fighting each other look like neither.

*About today* (`homectl/tabler.py`), which is the freehand hand pointed at
the news. Chris, 2026-09-08: "I like the doodles that were also
representative of things that were going on in this world, as if it was a
custom doodle every time." A recipe cannot do that, because a fern is a fern
and today is not. What today needs is a **vocabulary**: 4,231 Tabler line
icons (MIT, baked into `data/tabler.json`), named in plain English. A stroke
can be a name instead of path data (`{"icon": "rocket", "x": 40, "y": 45}`)
and the server turns it into path data before the page ever sees it, so the
renderer never learns an icon set exists. Tabler works and a prettier set
would not: it is 24 by 24 line art drawn for a 2px pen with round caps, which
is exactly what the pen above expects. Feed it anything filled or detailed
and you get clip art with the shakes.

So `ambient.shape_tick` takes a headline off the deck's own news feed, finds
the things in it that can be drawn, and arranges two or three of them on a
hand-drawn ground line. No model, nothing to wait for. Plenty of headlines
are about a council vote and hold nothing a pen can draw; those fall back to
a recipe rather than putting a blank on the television.

Both tools are offered to the model (`shape`, `doodle`) for when Chris asks
to see a thing, and `doodle` can name things from the vocabulary too.
`tools/doodle_lab.py` dumps the recipes to `ui/doodles.json` (`--news` dumps
topical scenes instead) and `ui/doodle.html` draws them on a laptop, so the
ink can be judged without taking the television off him.

**The brain can read the screen.** The page acks every card it draws to
`POST /stage/ack` with an `about` line; `stage.summary()` puts that in
`room_state.screen.on_screen`, with the rest of the deck under `deck` and the
current drawing under `drawing`. "What's that on the screen?" is answered from
what was drawn, never from what was meant.

- `speaking` and `listening` come off `/tv/state`, polled every **400ms**.
  `stage.py` reads those two flags from files in `_snap()` but does not bump
  `version`, so the version-gated long-poll alone noticed him talking up to
  **25 seconds** late.
- The ack also carries the frame rate the page is getting, so `/tv/report`
  can say whether the TV is drawing at all.

`POST /tv/show {"kind": "os"}` still works and lands on the circle; the old
`screen` name is accepted and ignored.

### The face clips

`tools/facegen.py` generates one clip per state with Kling v3 Pro on Fal and
packs them into `web/face/`, which the server still serves at
`/face/<state>.mp4`. Nothing plays them since the stage went bare on
2026-09-01; the clips and the tool stay because regenerating them costs money.

```
python3 tools/facegen.py gen --all --dry   # print the bill, call nothing
python3 tools/facegen.py gen --all         # about $5 at $0.112/s
python3 tools/facegen.py pack              # var/face -> web/face, web-sized
```

Four things learned the expensive way, all encoded in the tool:

- **Prompt light, never material.** The first pass said "volumetric light
  inside frosted glass" and Kling rendered actual glass: by second three the
  orb had water caustics running across it and a bevelled 3D edge. The negative
  prompt now bans glass, ice, water, caustics, refraction and bevels, and the
  positive prompt asks for "a flat panel of pure emitted light".
- **Never mention a mouth or a face.** Name either and the model tries to grow
  one. Every prompt pins the squircle and the fifteen-stop ramp instead,
  because a clip that invents its own palette cannot cross-fade with the CSS orb.
- **The seed is generated, not screenshotted.** `facegen.py seed` reproduces the
  CSS orb at 1024px with numpy, so the clips animate the shape actually on
  screen. The file in `design/face/` is a different crop (a tall pill on a light
  ground) and a browser capture comes back scaled.
- **The loops are palindromes.** Kling has no loop flag and its last frame never
  matches its first, so `pack` appends the reversed clip. `wake` and `sleep` are
  left alone: they are transitions with a direction.

The packed clips are committed (about 280KB each). The raw Kling output stays in
`var/face/` at roughly 7MB a clip and is gitignored; regenerating it costs money,
so keep it if you have it.

### Building it

`web/os.html` is **generated** from `ui/` and committed. Do not edit it by
hand. The Mini has no node on it and every other page in `web/` is a single
file the server can bake the token into, so the artifact is committed and the
deploy stays a plain rsync:

```
cd ui && npm install && npm run build
```

That writes `web/os.html` - one self-contained file, React and Framer Motion
inlined, nothing fetched at runtime. The entry is
`ui/os.html`, named that on purpose: Vite names its output after its entry, and
an entry called `index.html` overwrites `web/index.html`, the phone panel.

## Goodnight and the alarm

"Goodnight Jarvis" (also "night night", "off to bed", "I'm going to sleep")
runs the night preset from the fast lane: lights out, black frame, TV left on
at its dimmest so the speakers stay his, and a cached "Goodnight." back. It is
the preset, so editing night on the phone edits what goodnight does.

"Good morning Jarvis" (also "morning", "I'm up", "I'm awake") is the mirror,
added 2026-09-01 because the greeting used to go to the model, which took a
few seconds and sometimes just said hello back. It applies `AMBIENT_WAKE_SCENE`
to the lights, hands the panel its saved level back, brings the TV up on the
Mini, and answers a cached "Morning.". Only the bare greeting takes this lane;
"good morning, what's the weather" is a question for the model.

`ambient.wake_tick` is the other end. At the alarm it ends night mode: TV on
and back to the Mini's input, `AMBIENT_WAKE_SCENE` applied, tiles up. It runs
once a day, only while night mode is still in force, and skips if the tick is
more than 45 minutes late (the Mini was down, and nothing should wake him at
noon).

The alarm lives in the phone panel's settings sheet: **Morning alarm** on or
off, **Alarm time** (default 08:30) and **Alarm days** (default weekdays, so
nothing fires on Saturday or Sunday). Only the scene it wakes into is still a
machine fact, `AMBIENT_WAKE_SCENE`, default `deep_work`.

The morning brief still waits for Chris to stir. The alarm is the one thing
allowed to start the day on its own.

## Whose television is it

The input moves for two things: Chris saying so, and Chris pressing it in the
app. Nothing else. `firetv.his_screen()` is the one place that decides, and
every door asks it: a panel that is lit and showing anything other than the
Mini is his, and Jarvis leaves it alone.

Netflix and YouTube run on the Fire TV itself, so there is no HDMI session at
all and `current_input()` answers `None`. A native app and a foreign socket
therefore give the same answer, which is the right one. Both are Chris
watching. A **dark** panel is not his, because behind a black screen the input
is stale state rather than a programme, and claiming it is how the room comes
back. An **unreachable** TV is unknown, not busy: guessing "busy" from an adb
hiccup would lock Jarvis out of his own screen with no way back.

When the TV is held, the stage keeps painting behind it. The Mini's HDMI output
never stops rendering, so what Burse put up is waiting on the input whenever
Chris turns to it, and he can pull it up from his phone. The refusal carries
`held`, and `/tv/show` answers `tv_held` with a `say` line, because Burse
saying "it's on the TV" over a screen still playing Netflix is worse than him
saying nothing at all.

`switch_input(asked=True)` is the escape hatch, and the list of callers that
pass it is short on purpose: the app's input buttons, the `tv` tool with an
input named out loud, "switch the TV to the Mac", "go home", "turn on",
"show the clock", "show your face", and `firetv.on()`, which always means a
person asked for the television.

This is separate from `tv_lock`, which is the heavier switch: hands off the
hardware entirely, including power and volume, for when someone else is
watching. See *The television, when it is not his*.

### The TV coming on

The server polls the TV every 5 s over ADB. When it sees the TV go from asleep
to awake, it waits 6 s for the panel to land on whatever it resumes, then puts
his face up **if the TV came up on the Mini**. A wake within 45 s of one of his
own TV actions is skipped, so a page, an app or a dashboard he just opened is
never overwritten.

It used to flip the input too, and that was the bug: Chris turned the TV on to
watch something and five seconds later he was looking at HDMI 2. Powering on a
television is not a request for Jarvis.

## Live conversation (Gemini Live)

`LIVE_ENABLED=1` changes what the wake word starts. Instead of the
STT -> Claude -> TTS cascade, "hey jarvis" opens one Gemini Live
speech-to-speech session (`homectl/live.py`): no turn limit, real barge-in,
and the model hears tone rather than a transcript. There *is* a wake word
inside it now, as a gate on the microphone rather than a trigger - see
*Being addressed, and the off switch*.

Room commands arrive as function calls into the same homectl code the MCP
server uses. The session closes after 45 s of quiet (`LIVE_IDLE_S`) with a 600 s hard
ceiling, because cloud audio bills per token and an idle open session is pure
waste.

**Jarvis's voice moves to the phone for the duration, and this is the point.**
Echo cancellation can only cancel audio the canceller itself is playing. With
the mic on the phone and the voice on the TV, nothing holds both halves, so
Jarvis hears himself, reads it as an interruption, and cuts his own sentence
off. Every other assistant avoids this by putting the mic and the speaker in
one box; this does the same. `ears.py` pushes the 24 kHz PCM down the phone's
existing WebSocket and `web/jarvis.html` plays it through its AudioContext,
where the browser's `echoCancellation` can finally see it.

Announcements, the morning brief, and anything else nobody talks back to stay
on the TV and the HomePod through `speech.py`. Barge-in only matters mid
conversation, so only conversation pays the phone speaker's worse sound.

**Barge-in defaults OFF on the `tv` route** (`LIVE_BARGE_IN`). The bedroom mic
is a StreamCam in front of the TV, so it hears the TV too: every bit of room
noise reads as Chris starting a turn, and the model interrupts itself forever.
Measured 2026-08-27 with news playing, it answered the newsreader and re-fired
`watch youtube` on its own. Interruption comes from the wake word instead,
which is a deliberate act rather than any sound in the room. The `phone` route
keeps it on, where browser echo cancellation makes it work.

**A video mutes the uplink, not the ear.** `_pause_video()` runs once, when a
session opens, so a video started *during* the session kept playing, and the
mic fed it to Gemini as Chris never stopping. One session ran 215 s that way
and could not reach its 45 s idle close. While the TV is playing, `ears.py`
now feeds Gemini nothing and only scans for the wake word: "hey jarvis" over a
video pauses it and hands the turn back. It is polled every 5 s rather than
flagged, so a video that ends by itself, or one started with the remote,
self-heals.

Gotcha worth knowing: the SDK validates the Live config locally and is more
permissive than the endpoint. `proactivity` and `enable_affective_dialog` are
2.5-native-audio features and fail on this model. Probe fields, do not trust
`model_fields`.

## Audio routing

Music: Spotify -> Mini system output -> HomePod over AirPlay. Voice: rendered
per-device to the TV over HDMI (instant), because AirPlay buffers ~2 s and
that lag cannot be removed.

Voice picks its output in `speech._output_target()`, in this order:

1. **The TV**, whenever the panel is awake on the Mini's input (`SPEECH_DEVICE`).
2. **The Mac's own speaker** the rest of the time (`SPEECH_DEVICE_NEAR`, first
   matching name wins). This is the fix for the old silent fallback: the voice
   used to go to whatever Sound settings pointed at, which is the HomePod or
   the sleeping TV, so an answer with the TV off could land nowhere.
3. `afplay` on the system output, last resort, with music ducking.

`_tv_ready()` caches the panel readback for `TV_READY_TTL_S` (4 s). Asking
costs two adb calls and `SentenceSpeaker` asks once per sentence, which used to
put a second of dead air between clauses. Every `firetv._key()` expires the
cache, so a power or input change is seen on the next line.

### Announcements go to the HomePod

Everything above is conversation, where the 2 s AirPlay lag would cost
barge-in. Anything nobody talks back to (the morning brief, a timer, a
message, the MCP `say` tool, `/say`) goes through `speech.announce()`
instead, to `ANNOUNCE_SPEAKER` over one kept-open pyatv link
(`homectl/airplay.py`). pyatv used to scan the network and reconnect for
every line, 1 to 6 s of dead air per sentence; the link connects once,
streams each clip on that connection, and lets go after
`ANNOUNCE_LINK_IDLE_S` so the speaker's volume returns to what it was. A
dead connection is reopened once; a speaker that is not there sends the
same rendered clip down the TV path, and the result says `fell_back_from`.
Unset `ANNOUNCE_SPEAKER` and `announce()` is `say()`. `/health` reports the
link.

### One voice, one speaker

Chris turned the TV off (voice moved to the Mini, correct), turned it back on,
and got static out of the Mini and the TV at once. Four things had to be true
for that, and all four are now fixed:

1. **Two streams on one buffer.** `_out_stream()` swapped devices with no lock
   and closed the old stream best-effort. `earcon()` and the sentence player
   are different threads, and a `close()` on a device the TV took with it
   raises, so a live stream stayed beside its replacement. Both drained the one
   shared buffer, so each device played alternate slices of the same line: half
   the samples each, which is what the static was. `_STREAM_LOCK` serialises
   every open and close, and `_close_stream()` drops the reference first,
   `abort()`s, and clears the buffer.
2. **A stream on the wrong device.** `tv_route_changed()` now closes the open
   stream, so the next line opens fresh on whatever the panel is actually
   doing. **Closing is all it does.** The obvious next step is re-initialising
   PortAudio, which reads CoreAudio's device table once and never looks again,
   so an index cached from boot can name an output the sleeping TV took away.
   That was tried and it cost the room its ears: `Pa_Terminate` invalidates
   EVERY stream in the process, and `ears.py` holds the StreamCam open in the
   same process as `speech.py`. Turning the TV off killed the microphone with
   `Invalid stream pointer`. There is no safe process-wide re-init while
   anything else is capturing, so a stale table stays the lesser problem: the
   voice falls back to the Mac's own speaker and says the line.
3. **A stream that outlived the TV.** The stream is persistent so HDMI does not
   pop between sentences, but held forever it is still open when the panel goes
   dark. Nothing signals a remote press, so the only reliable release is time:
   `SPEECH_STREAM_IDLE_S` (45 s of silence) closes it.
4. **A flapping readback.** adb answers unreliably for seconds after the panel
   wakes, and every flip moved the voice. An answer homectl did not ask for now
   has to be said `TV_READY_CONFIRM` (2) times before the voice follows it; a
   change homectl made itself calls `tv_route_changed()` and is trusted at once.

A line the TV refuses is retried on the Mac's own speaker before `afplay`,
because `afplay` targets the system output, which is the same dead TV.

### The StreamCam is always on

The Mini's own microphone is the room's ears, and `ears.py`'s `capture_thread`
is the only thing holding it. A thread that exits leaves the room deaf until
the daemon restarts, so **nothing may end that loop**. It used to run
`stream.active` and `stream.close()` outside any `try`, and a PortAudio error
there (see point 2 above) escaped and killed the thread. Every step is inside
the `try` now: a failure logs, waits, and reopens. The only way out is a
reopen.

## The wake word and the screen

Saying "hey jarvis" fires `POST /tv/pop` (`server._tv_pop`), from the wake
handler in `ears.py`, on every wake, live mode or not. It claims the screen
with the OS at Home, which is where Chris interacts with Jarvis.

A **dark panel is always claimed**: it wakes, lands HDMI 2, and shows Home. The
taste rules that keep Jarvis off the screen (a tab he opened, another input)
only apply to a panel we know is lit, because behind a black screen they are
stale state, not a screen Chris is using. Quiet hours and an explicit blackout
hold either way. An unreachable TV counts as unknown, not busy. `_POP_LOCK`
keeps two wakes from walking the input picker at once, which is how the TV used
to land on the wrong socket.

These rules were right and they were also the only copy. Everything else that
reached the television (the TV powering on, a card Burse painted, a page he
opened) skipped straight past them, so the wake word politely declined the
screen and the next thing through the door took it anyway. `firetv.his_screen()`
is the same judgement moved somewhere every door has to pass it: see *Whose
television is it*.

## Being addressed, and the off switch

Chris's complaint, in his words: "we're having conversations in the room and
Jarvis just keeps butting in". Three separate things had to be true for that,
and each one has its own fix.

### The gate

Inside a Gemini Live session there is no wake word: the model hears every word
the room says and answers all of it. Worse, every reply pushed `_last_voice`
out again, so two people talking to each other could hold a billing session
open to its 600 s ceiling while Jarvis talked over both of them.

The fix is a gate on the microphone, not an instruction to the model. Room
audio reaches Gemini only while Jarvis is **engaged**, and `ears.py` asks
`LiveSession.engaged()` for every 80 ms frame. Outside it the audio is dropped
on the floor and the local wake model is scored instead. He is not being polite
about staying out of the conversation; he genuinely cannot hear it, there is
nothing to answer, and silence is not billed.

He is engaged when the wake word just fired (12 s, so a pause between "hey
Jarvis" and the request survives), while a transcript fragment says he is
mid-sentence, and for a **reply window** after his own voice leaves the room.
`address_mode` in the phone panel decides that window:

- **`smart`** (default) - `engage_s` seconds, 12 by default. Normal
  back-and-forth works: "and tomorrow?" needs no name.
- **`strict`** - 2.5 s, the pipeline's own settling time. Every turn needs the
  name. One question he asked himself still earns a full window, so "which
  lamp?" is answerable.
- **`always`** - the old behaviour, for when he is alone and wants it.

**Smart collapses to strict on its own the moment a second voice is in the
room.** That is the case Chris was complaining about, and it needs no setting.

The window is measured from when his voice *stops*, not from `turn_complete`:
that fires when the model finished generating, and on the TV route the sentence
player has not started yet, so a ten-second answer used to eat the whole window
before Chris had heard the end of it.

Saying "Jarvis" through a shut gate reopens it, and the 0.4 s pre-roll goes
with it, so a one-breath "Jarvis, lights off" survives. The session stays open
throughout, so re-engaging keeps the conversation's context rather than paying
to start a new one.

### Knowing who is in the room

`homectl/voices.py` fingerprints every stretch of speech the room produces,
addressed to Jarvis or not. Thirteen MFCCs, mean and standard deviation over
the voiced frames, unit length, compared by cosine. It is numpy only (librosa
would drag numba into the ears process), it stays on the Mini, it is
milliseconds per utterance, and it is never billed.

It answers one question: **is Chris alone?** A confident match nudges that
speaker's centroid, so a voice is learned over time rather than enrolled once.
The busiest voice is presumed to be Chris until the panel names it. Every
threshold is set so the failure mode is "a voice I do not know", which makes
Jarvis quieter, never chattier. Be honest about what it is not: a cepstral
fingerprint, not a speaker-verification network. It separates two adults in a
bedroom and it will confuse a cold with a whisper.

Two guards worth keeping:

- **Never fingerprint Jarvis.** On the phone voice route his own audio returns
  through this microphone; one enrolment of it would put a permanent second
  person in the room and gag him for good.
- **Measure voice, not samples.** The minimum utterance length counts voiced
  frames. Counting the trailing silence let a quarter-second cough clear the
  bar and enrol as a person.

`GET /voices` lists them; the setup tab names them. `voices.context_line()`
rides into the live session, so he is told who he is talking to.

### Learning the wake word

`openwakeword` runs a second gate trained on clips of one person saying the
wake word: the "learn my voice" every phone assistant has, and the only real
cure for a room that wakes on the television. Nothing here used to write audio
to disk, so there was no training set. Every wake now leaves its clip in
`var/wake_clips/` (48 KB each, capped at 400).

```
tools/train_verifier.py list     # what you have to work with
tools/train_verifier.py train    # -> var/wake_verifier.pkl
tools/train_verifier.py off      # back to the plain model
```

Sorting is the whole job and only Chris can do it: move the clips that are not
him into `var/wake_clips/other/`. `ears.py` picks the verifier up on its next
restart and says so in the log; a pickle that will not load falls back to the
plain model rather than leaving the room deaf.

One more thing about that pile, learned 2026-09-02: openwakeword does not run
the verifier as a second gate. Once the word model scores
`WAKE_VERIFIER_THRESHOLD`, it throws that score away and puts the verifier's
"is this Chris" probability in its place. At 0.15 the bar for the word had
quietly dropped to 0.15 and he woke on the television. Keep it at the wake
bar (0.5), and sort the pile with `tools/train_verifier.py sort` before you
train, because every false wake is in it labelled "Chris".

### Was that a voice at all

Added 2026-09-08. The wake model answers "did that sound like his name" and
cannot answer the question underneath it. A GameCube button, a knuckle on the
headboard and a fan bearing all arrive as sound and all get scored, and on
2026-09-02 six of thirty-eight wakes fired at room-noise level, opened a
session, muted the room for thirty seconds and came back with nought turns.
Real wakes score in the same band, 0.5 to 0.75, so no threshold separates
them: loudness and word-likeness are the only two axes the ear had, and both
sounds sit in the same place on both.

Silero VAD is a third axis. 2 MB, on the onnxruntime openwakeword already
loaded, answering one question every 32 ms: is a human vocal tract making
this sound? Measured here on Chris's own wake clips: a real "hey jarvis"
reads 1.00, two snaps 0.01, loud hiss 0.03, a 60 Hz hum 0.02, a quiet room
0.14. It costs 0.15 ms per 80 ms frame.

**A refused wake is demoted, not deleted.** It is set just under the bar,
which drops it into the near-miss branch, where Parakeet transcribes the last
1.6 s and the literal word wakes him anyway. So the worst this gate can cost
is 0.06 s of local speech-to-text, and it can never cost him his name.

What it deliberately cannot do:

- **It is not a speaker gate.** A television talking is speech and this says
  so. Telling Chris from the TV is the trained verifier's job, above.
- **It cannot hear past Jarvis.** His own voice returns through the same
  microphone, so the barge-in gate is no tighter than it was, only no longer
  open to a click.
- **It never touches the snaps.** A snap is precisely a sound with no voice
  in it, so a VAD in front of that rule would delete the feature. Whether a
  snap was a finger is `homectl/snapguard.py`, judged on what came back.
- **A confident wake goes through regardless** (`vad.TRUST`, 0.9). The false
  wakes worth stopping are all below it.

Every failure opens the gate: a missing model, a bad file, an exception
mid-frame, or `EARS_VAD=0` in `.env` (a line in that file, not a shell
variable: `config.ENV` never reads the environment). The room has forgiven a
false wake every time and has never forgiven him going quiet.

### Two snaps

Snap twice, about half a second apart, and he wakes as if you said his name.
`homectl/snaps.py` is a rule, not a model, measured on Chris's own snaps
against his claps, knocks, typing and talk: a snap comes out of quiet, has
most of its energy above 2 kHz, and is gone within 50 ms. A clap rings too
long, a knock is too dull, and speech is already loud before the burst. Two
snaps 150 to 900 ms apart wake him; one does nothing. It works over quiet
music, because the bar is 8x above the room's own last second, and a loud
film buries it the same way it buries his name. It was gated on "something
is playing" for one evening, which silently ate every snap over Spotify at
volume 12; a refused pair now always leaves a log line. The toggle is "Two
snaps wake him" on the phone panel.

The recordings it was measured on come from `tools/sample_sounds.py`, which
coaches the takes on the TV (see its docstring for why it must run through
JarvisAgent.app: an ssh session hears only zeros from the StreamCam).

Some things are not fingers. Chris's GameCube controller passed the rule
outright: the buttons are bright, they come out of quiet, and they stop dead.
On 2026-09-03 it woke him 126 times in a day, one every thirty-five seconds
while Chris played, and every one of those sessions came back with nought
turns.

He recorded the controller that evening, at the desk, at the same distance as
his snaps. The two sounds are the same shape: the same brightness, the same
centre pitch within 15 Hz, the same rolloff, both out of quiet and both gone
inside 50 ms. A button really does sound like a snap. It is only quieter, and
that is the whole difference: his snaps peak around 0.55 and the buttons
around 0.20, so `PEAK_MIN` went from 0.08 to 0.30 and refuses 13 of the
controller's 14 waking pairs while keeping 8 of his 10. It has to be that
absolute bar and not `OVER_FLOOR`, which separates them just as well on the
recordings and quietly breaks snapping over music, because quiet Spotify
lifts the floor a firm snap is measured against. Two tests pin both halves.

It costs range: a snap now has to land within roughly twice his desk distance
from the microphone, so the desk and the bed work and the far corner does
not. And it does not catch everything, so `homectl/snapguard.py` still grades
a snap by what it produced rather
than by how it sounded: a snap Chris meant is followed by Chris talking, and
a snap the room made is followed by silence. Three wakes in a row with
nothing said, and snaps stop working for ten minutes; each time it trips
again without a real one in between, the wait doubles, up to an hour. His
name is never gated by any of it, the log always says what refused and when
snaps come back, and a restart forgives everything, because a restart
usually means the room changed.

### "Exit"

"Exit", "never mind", "that's all", "go away" and their friends end the
conversation *wherever* they are said, not only inside a follow-up window, and
they cut his voice off mid-word rather than letting him sign off. Then
`EXIT_QUIET_S` (6 s) of real quiet: the transcript second opinion is generous
by design, and the sentence right after "exit" is usually the conversation
Chris turned back to, which is exactly what used to re-wake him. Only a clean,
confident wake score gets through, and it clears the dismissal at once.

The wider `END_WORDS` set stays follow-up-only. "Stop" said straight after the
wake word means stop the music far more often than it means dismiss.

### The switch

`homectl/standby.py` is one file, one fact: is Jarvis on duty? The power button
sits top right in the phone panel on every tab, and `power_on` rides
`/tv/state` beside `speaking` and `listening` so the OS screen learns about it
on the 400 ms poll rather than 25 seconds later on the version-gated long poll.

Off is hard, and deliberately different from the quiet after "exit". The wake
model is not scored, nothing is announced, not even the light pulse, nothing is
held for the morning, the ambient clock stops (no mood, no alarm, no brief),
and a session in flight is closed. **Only the app turns him back on**, because
the point of an off switch you can shout at is that it does not work. A corrupt
`var/power.json` reads as ON: a truncated write must never leave the room deaf
with no way to say so out loud.

## The room only flashes about what it may speak

`ambient.announce()` used to pulse the lights before it checked whether it was
allowed to say anything, so a muted room still lit up. One day's watcher log
held **76 events, every one suppressed as words, and every one still turned all
three bedroom lights on**, pulsed them cyan and turned them off: a spam text at
22:52, Dad at 02:26. Across a dark bedroom that reads as "the lights randomly
turn on", and it is worse than the announcement it stood in for, because
nothing explains it.

The permission is now one decision, taken before anything lights up: **if the
room may not say it out loud, it may not flash about it either.** Quiet hours
still hold the words for the morning brief. Urgent callers - the brief itself,
a timer Chris set - speak and pulse whatever the hour, because he asked for
those. `POST /signal` and `POST /express` are unaffected: a button Chris
presses is not an announcement.

`express.signal()` also serialises on `_PULSE_LOCK`. Two overlapping pulses is
not two flashes, it is a light left on: the second one snapshots the first
one's lit state and then faithfully restores it. A call (8 pulses, 2.8 s)
landing on a message did exactly that, and the watcher runs a worker thread per
burst per source.

**Watch the interaction with `announce`.** `AMBIENT_ANNOUNCE` in `.env` only
supplies the default; a value stored in `var/settings.json` wins. Fixing the
dead panel toggle therefore un-muted a room whose `.env` said `off`, because a
stale `"announce": true` was sitting in the settings file. If the room starts
talking after a deploy, read the setting, not the env.

## Colours

Whatever Chris calls a colour is a colour. `lights.parse_colour` takes, in
order: the room's own table (17 names tuned for these bulbs, so "yellow" is
255,210,0 rather than CSS's sickly 255,255,0), everyday words CSS never had
(mint, burgundy, terracotta, lilac), all 148 CSS names, `#RRGGBB`, and `R,G,B`
separated by commas *or spaces*. A leading modifier is applied to whatever
follows it: `dark red`, `pale sky blue`, `bright neon green`. Words that name
nothing are ignored rather than refused, so "a nice blue" is blue.

The voice fast lane hands it the whole phrase instead of matching against a
list of words baked into the regex. That list was the original 17, so "make
the lights turquoise" used to fall through to the model and come back as a
coin flip. Anything `parse_colour` refuses still falls through to the
brightness rules and then the model, so "set the lights to 50" is unaffected.

## Borrowed lights

`voicelight.py`, `attention.py` and `express.py` all do the same thing: take
the room's look, paint over it for a while, then put it back. `express._snapshot`
records the look, `express._restore` gives it back.

The catch is a command given while a light is borrowed. `lights.py` keeps a
claim registry for exactly this:

- **`lights.claim(names, look)`** records when a *deliberate* change happened
  and what it asked for. `set_light()` and `presets.apply()` claim.
- **`lights.apply()` never claims.** It is the animation path: orb frames, the
  attention ramp, express effects.
- **`_snapshot` stamps the claim onto the saved look**, and `_restore` skips
  any light whose claim has moved since. No borrower has to remember to opt
  in, so the guarantee holds for all four of them. `set_light(...,
  claim_look=False)` marks the hand-back itself as not a command.
- **voicelight drops a claimed light mid-frame**, stops painting it, and
  re-asserts `lights.claimed_look()` in case a sweep frame landed on top of the
  command in the previous 100 ms.

Without this, a colour set during a conversation reverted about a second after
Jarvis stopped talking, because the hand-back was older than the command. Only
the `VOICE_LIGHTS` reverted, which is why it looked like the command was
ignored rather than undone.

The clock-driven room mood in `ambient.py` is the one thing that still
repaints over a chosen colour, and deliberately so: it holds off for
`AMBIENT_MANUAL_GRACE_S` (2 hours) after anything Chris sets.

**Sound comes from wherever the picture is** (`homectl/audioout.py`). Spotify
and podcasts play on the HomePod; anything with a picture on the TV plays out
of the TV. The kiosk browser is the reason this exists: that Chrome runs on the
Mini and is only *displayed* over HDMI 2, so a YouTube video's audio followed
the Mini's system output to the HomePod. The picture was on the TV and the
sound was across the room. Chrome cannot route one tab, so the system output is
the only lever. Two owners move it: `sites.py` claims the TV when the kiosk
starts a video and hands it back when the stage returns, and `spotify.py`
claims the speaker before it plays.

**The one-way door, found the expensive way 2026-08-27.** macOS drops the
AirPlay device out of CoreAudio the moment it stops being the active output.
`SwitchAudioSource -a -t output` lists it while it is selected and not one
second later, so the tool that moves the output to the TV cannot move it back:
the HomePod is stranded until someone clicks it in System Settings. The HomePod
is also absent from Spotify Connect (only the Mini, the Fire TV and two
laptops), so the system output is the *only* way music reaches it.

The way back is GUI scripting of the Sound pane, which lists AirPlay speakers
whether or not they are connected. That needs **Accessibility** permission for
whatever process runs it (JarvisAgent.app for the daemons). Because that
permission can be revoked, `to_tv()` refuses to move anything until
`can_return()` has proved the trip home works. No one-way doors: the fallback
is video audio in the wrong room, never a broken speaker. Check it with
`cli.py audio`, and re-prove it after granting with `cli.py audio check`.

## Setup on a new machine

1. `python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt`
   (or install by hand; see imports). Copy `.env.example` to `.env`.
2. macOS TCC needs a real signed binary, not a venv symlink: build a
   JarvisAgent.app wrapping a COPY of the python binary, ad-hoc sign it, and
   grant it Local Network + Full Disk Access. The LaunchAgents run it with
   PYTHONPATH pointed at the venv's site-packages.
3. Copy `launchd/*.plist` to `~/Library/LaunchAgents` and `launchctl load`.
4. One-time: `cli.py spotify-auth` (PKCE, tokens land in `var/`), pair the
   Fire TV over ADB (developer mode), pick the HomePod as system output.
5. Voice (`SPEECH_ENGINE=kokoro`): download `kokoro-v1.0.onnx` and
   `voices-v1.0.bin` from the kokoro-onnx GitHub releases into `var/models/`.
   Falls back to the macOS `say` voice if missing.
6. The speech gate: `mkdir -p var/models && curl -sL -o
   var/models/silero_vad.onnx https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx`
   (2 MB). Missing, the ear works exactly as it did before it existed.

The full plan of record, decisions, and the expensive gotchas live in the
owner's context OS (`~/context/jarvis.md`, `HANDOFF-jarvis.md`), not here.

## Voice, saved answers and reminders (2026-09-14)

The deploy hook now installs and verifies the pinned Silero speech model before
restarting the ear. For a fresh local checkout, run
`.venv/bin/python tools/install_voice_models.py`. `/voice/health` is an
authenticated read of the ear's fresh status: model loaded, transcription
ready, active microphone and speech windows processed. `/health` remains the
small public liveness check.

Use **`EARS_LOCAL_FIRST=0`** for the room's streaming conversation. Enabling
the local-first experiment made general questions slower: it waits for a full
utterance and a local transcription before opening Live on a miss. It is
disabled on the Mini after the September 14 latency regression.

`EARS_LOCAL_FIRST=1` is an opt-in experiment that transcribes a completed utterance and tries
`/ask/fast`. Exact room commands and clock questions skip the conversational
model. A miss preserves the audio and opens the usual live conversation;
a failed action is reported instead of blindly executing it a second time.
Recognized requests are handed to Live without a duplicate transcription.
Live startup refreshes daily context in the background; dated same-day cached
facts can be used for up to thirty minutes. Exact/current facts remain available
through tools. The ear logs `wake_to_live_ms` (connection latency, not audible
response time).
The live audio buffer keeps at most one second of recent audio once the opening
utterance has been sent. Activity boundaries survive congestion.

`visual_answer` shows text, comparisons, checklists, timelines, charts or
progress with sources. Twenty answers survive restarts. Say **“previous
answer”**, **“keep this up”** (one hour), or **“send this to my phone”**. A screen
claim needs a recent acknowledgment for that answer; stale acknowledgments
no longer mean the page is drawing.

Phone delivery uses `MESSAGING_TRANSPORT=telegram`. The destination is Chris's
existing alert chat (`WATCHDOG_TG_TOKEN` and `WATCHDOG_TG_CHAT`), or dedicated
`MESSAGING_TG_TOKEN` / `MESSAGING_TG_CHAT` credentials. `MESSAGING_POLICY=1`
enforces power, initiative ceiling, quiet hours and at most two unsolicited
messages per day. Queued messages survive restarts; an uncertain send is never
automatically repeated. Long answers arrive as one text document.

Enable **Helpful reminders** in settings (`PROACTIVE_ENABLED=1` supplies the
initial default). `watch_reminder` saves a future deadline or an explicit text
condition on an HTTPS page, and supports list, snooze and dismiss. Page checks
run at most every five minutes. A morning prompt between 9 and noon uses only
today's recorded training plan, and skips it when today's workout is already
finished. Home-screen tasks are display items, not automatic daily phone
reminders; use an explicit watch to request a reminder for one. **“Pause reminders”**
and **“resume reminders”** act locally. Announcements remain a separate setting;
these reminders do not turn on unsolicited speech.

## Personal follow-through (2026-09-26)

Voice and the phone's **Talk** screen can now keep private personal items
through `personal_task`: a title, project, next action, priority, optional
follow-up time, and open/waiting/completed/dismissed status. These are separate
from the room-visible home list. An undated item stays on the list quietly;
a timed check-in sends once. Done, drop it, and later update the same item
and cancel or replace its queued notification.

For example, say “Track renewing my lease; the next step is reviewing the
offer,” “Check back on that tomorrow at 1,” or “Prepare a comparison of the
options tomorrow at 10.” These are example requests, not seeded commitments.
`get` retrieves saved preparation; `prepare` explicitly requests another pass.
Preparation leaves the real-world commitment open until Chris marks it done.

Requested preparation runs separately from live conversation with only Read,
Glob, Grep, WebSearch and WebFetch. It has no inherited MCP integrations,
shell, file editing, room controls, sending, booking or buying. Each session
has an eight-turn, four-minute, $0.50 SDK budget; at most two start per local
day and one runs at a time. Unfinished work after a restart is reported as
failed when its six-minute job deadline expires, never automatically replayed.
Quiet hours defer new starts. Result text is stored in the existing job ledger.

Personal work continues while the bedroom is off. Settings → **Personal
follow-through**, or “pause/resume personal tasks” in Talk, controls new work
and message delivery. Work already running can finish and be saved while
paused. **Helpful reminders** separately controls personal check-ins; they
share the two-per-day unsolicited-message limit. Explicitly requested work
results do not consume that limit. All personal messages respect quiet hours.

Results arrive through the configured Telegram outbox. Telegram is still
outbound-only: name the item in Jarvis Talk or by voice to change it. Nothing
automatically appears on the TV. `GET/POST /personal` requires the same owner
authentication as other private APIs; it is unavailable to guest roles.
The authoritative task store is the Mini's `var/personal.sqlite3`; dev uses
`var/dev-context/personal.sqlite3`. New items appear in conversation context
immediately. No automatic import of old journals or home tasks is performed.

The speech model distinguishes speech from noise. It does not identify Chris
against TV dialogue or provide acoustic echo cancellation. Those improvements
still need room recordings and measured interruption trials before changing
the trained verifier or the audio capture path.
