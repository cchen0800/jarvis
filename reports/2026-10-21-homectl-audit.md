# homectl audit, 2026-10-21

Nine readers went through the whole system, one part each. I checked every
serious finding against the code myself, fixed 25 of them with tests,
and list the rest below, worst first. The branch is
`claude/homectl-architecture-qa-a7b7bd`. Nothing is pushed.

## Test results

| Check | Before | After |
|---|---|---|
| Unit tests (`.venv/bin/python -m unittest discover -s tests -t .`) | 3,817 run, 2 failed | 3,851 run, 0 failed, 5 skipped |
| Living room tests (`cd livingroom && node --test test/*.test.mjs`) | 230 run, 1 failed (a timing flake) | 230 run, 0 failed |
| Phone remote robot (`node tools/remote_rpa.mjs --live`) | not run | 376 of 377 pass |

- **The one robot failure is older than this branch.** "YouTube, back home
  from a video: a menu again" runs on the live youtube.com and stays on
  `/watch`. It fails the same way, 3 of 3, on the untouched code. Worth a
  look: it may mean Back from a YouTube video no longer reaches the menu.
- **The 5 skipped tests** need the speech model file, which a worktree does
  not have.

- **The wake test** had failed since 2026-09-10. It needs a speech model file
  that a worktree does not have. It now skips without the file and passes
  with it.
- **The clock test** failed because this laptop is on Vienna time. The clock
  line said "Los Angeles" but read the machine's clock. Fixed in the code.
- **The living room lamps test** failed under load: the TV page reports its
  screensaver once a minute, and that report landed inside the test's window.
  The test now ignores it. It passed 3 of 3 alone before the change.

## How the system fits together

One Mac Mini runs the house. The bedroom TV is plugged into it. The living
room has a Windows PC (the P3) beside its own TV. Chris's phone is the remote
for both.

- **server.py, port 18130.** The room's one API and the phone remote's
  backend. It is a threaded HTTP server: one thread per request. It owns the
  bedroom's screen state, the press record, the light shows, the camera's
  pages and the island. The public address (`jarvis.leveragedxlabs.com`)
  reaches it through Cloudflare, then Caddy, then the Google login.
- **homectl/**, the package (about 42,000 lines). The parts that matter most:
  - Lights: `lights.py` is the one way to set a light. It sends over the
    local network (`lan.py`), Matter for the six lamp bulbs (`matter.py`),
    Govee's cloud (`cloud.py`) or the plug (`kasa.py`).
  - Shows: `wallshow.py` runs a show in each room on its own thread.
    `lampprog.py` turns a show into a program a lamp bulb plays by itself,
    and `lampble.py` sends it to the bulbs through the P3 over Bluetooth.
  - TVs: `firetv.py` (bedroom Fire TV over adb), `livingtv.py` (living room
    Fire TV over adb), `tvos.py` (the bedroom remote's presses), `stage.py`
    (what the bedroom screen shows).
  - Record of presses: `activity.py` writes `var/activity.jsonl`.
  - Screensaver words: `suggest.py` ("For you"), `weather.py`, `today.py`.
  - Island: `island.py` (rules), `island_store.py` (one file, locked),
    `island_friends.py` (who may play).
  - Pet feeder: `feeder.py`, over the local network to a Tuya feeder.
- **guard.py**, the camera recorder. One ffmpeg, a pruner that keeps 48
  hours, Telegram alerts only when armed. A push does not restart it.
- **watchdog.py** watches the other processes and tells Chris on Telegram.
- **brain.py, port 18134.** A Claude session the screensaver and the old
  voice side ask. **mcp_server.py** gives Claude sessions the room's tools.
- **ears.py, live.py, speech.py**: the voice side. Chris dropped the spoken
  assistant on 2026-10-01, but these still run and still reach the room.
- **livingroom/** runs on the P3: its own server (port 18140), the lamp
  senders and Chrome. A push does not reach it.
- **web/remote.js** is the phone remote: one page for both rooms, about 5,700
  lines in one shared scope.

What talks to what: the phone calls server.py. server.py calls the bedroom
TV over adb, the lights over the LAN, Matter and the cloud, and the P3
through `livingroom_gateway.py`. The P3 drives the living room's Chrome and
the lamp bulbs' Bluetooth. Everything keeps its state as files in `var/`.

## Fixed on this branch

Each fix has a test that fails on the old code and passes on the new.

1. **The brain could run shell commands and edit files.** `brain.py`. Its
   list of tools only skipped the permission prompt; it did not limit the
   tools. With every permission check off, Bash, Write and Edit were live
   next to web pages it reads. It now sees only Read, Glob, Grep, WebSearch
   and WebFetch, plus the room's tools.
2. **The browser pilot could call the room's tools.** `homectl/pilot/loop.py`.
   It loaded every tool server in the Claude config, the room's among them,
   while it read untrusted pages. It now loads only its own.
3. **The feeder could drop food up to six times for one tap.** `feeder.py`.
   The feeder library sends "drop N" again on every 5 second wait for an
   answer, up to 5 more times, while the log counts one. It now sends once
   and confirms by reading the feeder after. An offline feeder also read as
   fed and used up the day's limit; now it reads as "not answering". **This
   needs one real feed before a push** (see "What I could not check").
4. **An internet outage turned off every light.** `cloud.py`. After the
   hour's saved list ran out, a failed Govee call crashed the code that
   lists the lights, so local LAN and Matter lights failed too. It now keeps
   the saved list and asks Govee again in 5 minutes, not on every read.
5. **Money, drinks and knee scores reached the bedroom TV.** `suggest.py`.
   The filter only caught a currency sign or the word "dollars" next to a
   number. "Aaron owes you 340", "knee 5 out of 10" and "Pay rent, 2,450"
   all passed. A private notice also went into the model's prompt. The new
   filter catches 17 sample lines and keeps 14 normal ones ("5k run",
   "knee extensions, 3 sets", "Rent day in 3 days"). A Kalshi price move
   ("down 12 points") still shows, because a test says it should.
6. **A model reply in words emptied "For you".** `suggest.py`. Prose or a
   broken list counted as "nothing matters", and the panel stayed empty
   until the facts changed. The rules' lines now stay.
7. **"Where you stopped the video" never showed.** `suggest.py` read `at`;
   the queue stores `position_s`.
8. **A guest could open the island on the living room TV by hand.**
   `server.py`, `_island_refused`. A request with one bad byte could not be
   read here, so it passed; the P3 reads it fine. It is now refused.
9. **A friend could read as an owner for a moment.** `island_friends.py`.
   The friends' list was emptied and then written. A request in that moment,
   or a deploy that killed the server in it, saw no friends, so every friend
   on the login list was an owner. It is now written whole or not at all.
10. **The living room PC could run one press twice.** `livingroom_gateway.py`.
    When the P3 was slow (over 10 s), the Mini sent the same press to the
    P3's second address, which is the same PC. It now retries only when the
    press never left.
11. **The press record kept the words Chris searched for.** `activity.py`.
    Twelve of fifteen search pages kept the words in the address, and the
    page title ("words - YouTube") kept them again. Both are gone now.
12. **Typed YouTube searches went into the server log**, letter by letter.
    `server.py`. Hidden now, like the token.
13. **The island's stick flooded the press record.** `activity.py`. It sends
    about 18 times a second and read as "Island pressed N times". It is not
    a press now, like the pointer.
14. **A guest could overwrite a bedroom scene.** `server.py`. The guard
    compared "Movie Night" with the stored "movie_night". It now compares
    the stored form.
15. **The sleep timer turned a dark bedroom TV on.** `tvos.py`, `server.py`.
    When it fired, it went home with leave to wake the TV and move its
    input, then turned it off. And the phone's Off key never cancelled it.
    It now closes the app quietly, and Off cancels it.
16. **The music streamer leaked two processes every 13 seconds** while the
    HomePod was away. `airmusic.py`. That is about 500 an hour on a Mini
    short of memory.
17. **One request could tie up the server.** `server.py`. No size limit on a
    request body (100 MB through Cloudflare), and no time limit on a silent
    connection. Now 16 MB and 120 seconds. A long poll is not affected.
18. **The watchdog said "back to normal" while the server was still down.**
    `watchdog.py`. A change in the error text made a new fault. It also now
    watches the camera recorder, which it did not.
19. **One lost request froze the lamps on the old show.** `lampble.py`. A
    speed change whose request was lost left the bulbs marked "told", and
    nothing ever told them again. Now they go back and are told again.
20. **A show started right after a deploy fought the restart.**
    `wallshow.py`, `server.py`. The restart puts the room back from a saved
    look. A show started in those seconds got its bulbs "let go", saved
    half-restored colours, and lost its own record. It now waits.
21. **The camera would overwrite an hour of footage on 1 November.**
    `guard.py`, `server.py`. Clips were named by local time with no offset,
    so the hour from 01:00, which runs twice, reused the first hour's names.
    Names now carry the offset (`-0700`), and every reader sorts by time.
    **Restart guard on the Mini after the push**, before 1 November.
22. **The phone said "Recording, armed" over a dead recorder.** `server.py`.
    It now says "Guard is not running." when the status file is a minute
    old.
23. **"Turn off the floor lamp" cut the lamps' power.** `lights.py`,
    `lamps.py`. The words named the plug. They now mean the bulbs.
24. **A Govee timeout in one light ended a whole look** after the other
    lights were sent, with no TV half and an error. `lights.py`.
25. **Small ones.** `/weather?days=10` gave 1 day (`server.py`). The clock
    line used the machine's time zone (`ambient.py`).

## Fixed on 2026-10-23, after the audit

Nine light and show findings from the list below, each with a test that
fails on the code before the fix. Branch `claude/loving-franklin-5ffd05`,
on top of d473bbba. Not pushed, and not yet seen on the real lamps.

1. **A screensaver's show no longer feeds the lamp bulbs live colours.**
   With no sender on the P3, a lamp bulb now stays out of a theme's show:
   not read, not powered, sent nothing. A show Chris starts still feeds it
   over Matter, as before. `wallshow.py` (`_unfed`).
2. **The mood clock waits for a show Chris started.** A show writes its
   name and end into its record on disk, and the watcher reads it
   (`wallshow.his_show`). Starting a show also counts as his hand on the
   lights (`last_manual_at`), as the old bedroom show always did.
3. **A start while the last show ends waits for it.** The new show reads
   the room after the old one has put it back, and the old end no longer
   erases the new show's record.
4. **After a deploy, every bulb the show held stops.** A bulb with no saved
   look gets a warm white over Bluetooth, which ends its program. The
   record now lists the show's lights for this.
5. **An idle sender is linked again, not lost.** Its "idle", "end" and exit
   count as one ending. `lampble.py`.
6. **The plug is not trusted after it goes off,** and every command in the
   8 s while the bulbs boot is sent again. `lights.py`.
7. **A lamp theme, a saved look and an effect ask each bulb itself** for
   its look (`get_state(live=True)`), never the Matter server's copy alone.
8. **A LAN scan that hears nothing keeps the map,** and a quiet scan is not
   run again for every caller. `lan.py`.
9. **The old bedroom show sends a LAN light one change a second at most,**
   and only what changed. `lightshow.py`.

## The phone remote, fixed on 2026-10-23

Eight remote faults from the lists below, on the branch
`claude/goofy-greider-5c9237`, which sits on this one. Each has a check in
`tools/remote_rpa.mjs` ("the phone, after a slip") or `tests/`, and each
check fails on the old code (`--js` runs the robot on an old copy of
`web/remote.js`).

1. **Wake could open the app under the finger.** The click that Wake's guard
   ate still reached the app, a moment later, through the haptic layer's
   own timer. That timer now skips an eaten click.
2. **One failed status read showed Off and refused every key.** The last
   good status now stands for 15 seconds.
3. **Holding a scene closed its sheet again** when the finger lifted. The
   lift's click is now eaten, as Wake's is.
4. **Typing on the TV went out of step after one failed request.** The phone
   now knows what the TV's box holds, and the next letter types what was
   lost.
5. **A failed YouTube search showed nothing after the first list.** The old
   list now goes, and the reason shows.
6. **"Search Netflix" opened YouTube's recent searches.** The app is now set
   before the box takes the focus.
7. **A show speed could go to the other room.** Each room now sends its own.
8. **A living room Mute sent with another press muted Windows.** The server
   now sends the volume to the TV and the rest to the P3.

**What the simulated iPhone showed.** iOS sends no click at all when the
page changes under the finger: not after Wake, and not after a hold that
opens a sheet. So faults 1 and 3 do not happen there even on the old code,
and the fixed code behaves the same. Chrome does send that click, which is
how the robot finds both. Wake opened 4 apps in 4 taps on Chris's iPhone on
2026-10-09, so a real phone may still send it at some timings.

## Still open, worst first

### Needs your decision

- **Anyone on the login list is an owner unless named otherwise.**
  `server.py:329`. Emptying `HOMECTL_ISLAND_EMAILS` to shut out the two
  built-in island friends makes them owners, with the camera. A missing
  friends' file does the same for friends added in Settings. A list of
  owner addresses would close this.
- **Owner actions through the public door have no cross-site check.**
  `server.py:8672`. Only six routes ask for the `X-Jarvis-Remote` header.
  A page on any other `*.leveragedxlabs.com` site could post `/cam/arm`
  (alerts off), `/feeder`, `/tv` or `/settings` with Chris's Google login.
  The fix is to ask for the header on every POST through the door, and add
  it to `web/index.html`, which does not send it.
- **Night turns a dark bedroom TV on.** `presets.py:537`. It wakes the TV to
  paint it black. The reason was that the TV was the speaker for the voice
  assistant, which is gone.
- **A theme show changes the lights while the TV shows Netflix.**
  `themelights.py:137`. The check reads "is the TV awake", not "is it
  showing the Mini".

### Security and privacy

- **A text from anyone reaches the brain with the room's tools** when "Read
  texts aloud" is on (default off). `watcher.py:88`.
- **Any voice in the room can say "yes" to a pilot purchase or a mail send.**
  `server.py:2050`, `pilot/ceremony.py:110`. The yes from the ear skips the
  voice check. `buy` is off by default; the mail click is not.
- **The brain's "personal" profile can read all of `~/context`.**
  `brain.py:62`. Only a prompt line keeps finances out of "For you".
- **`/photo` follows redirects anywhere, has no size limit and passes any
  content type.** `server.py:1620`. Aaron can call it.
- **A process on the Mini can claim to be the login gate.** `server.py:8061`.
  Loopback plus a made-up `X-Forwarded-For` header counts as the gate.
- **The MCP door writes money records with no confirm**, while the live door
  asks. `mcp_server.py:895`.
- **A friend's player id is an unkeyed hash of their address**, so a friend
  can test a guessed address. `server.py:302`.

### Wrong behaviour in normal use

- **Every Home press fetches the weather, news and money** for a deck the TV
  never draws, while it holds the remote's lock. `server.py:5392`.
- **An unreachable bedroom TV restarts the shared adb server every 5 s**,
  which drops the living room's link too. `firetv.py:93`.
- **Burse and the brain can both run one spoken command**, for example two
  skips or two feeds. `server.py:3001`.
- **The model is asked while nobody can see the screen.** `server.py:6715`.
- **A lamp bulb Chris sets by hand can get the show's colour a few seconds
  later**, while its link is still coming up. `lampble.py:194`.
- **"For you" can show weather twice**, because the model's weather lines
  are not marked as weather, and the list is cut to 3 before weather lines
  are dropped. `suggest.py:416`, `suggest.py:463`.
- **Yesterday's forecast is "today" for 15 minutes after midnight**, and
  for days during an outage. `weather.py:95`.
- **A timer set for a clock time fires an hour off on 1 November.**
  `timers.py:49`.
- **A missing island friend never shows at the pier or on the ferry.**
  `island.py:1058`.
- **A removed island friend keeps their house forever**, and the island has
  28 houses. `island_friends.py:33`.

### Edge cases and slow leaks

- Lights: reads of port 4002 steal each other's replies (`lan.py:220`); a
  cloud light spends 4 to 5 calls a tap against a limit of 10 a minute
  (`lights.py:592`).
- Shows: a stall sends a burst of strip frames (`wallshow.py:1588`).
- TV: the phone's own video read lifts Night's black frame
  (`tvos.py:1000`); the TV can move to HDMI 2 after an adb blip
  (`firetv.py:728`); two living room presses log as "other"
  (`activity.py:172`); names like `127.0.0.1.nip.io` pass the link check
  (`tvos.py:625`).
- Camera and feeder: a feed whose log write fails is never counted
  (`feeder.py:190`); an unconfirmed meal plan is shown as saved
  (`feeder.py:302`); log rotation renames a file a process still writes
  (`watchdog.py:218`); a failed Telegram alert still starts the cooldown
  (`guard.py:837`); ffmpeg's restart wait never resets (`guard.py:613`).
- Island: a house of `true` or `2.0` is accepted (`island.py:279`); a hung
  town process is never replaced while a page watches (`island_town.py:111`);
  position reports never expire (`island_live.py:83`).
- Voice side: asking for the brief at night reads it aloud and cancels the
  morning one (`server.py:2940`); `/say` and pilot narration skip the off
  switch and quiet hours (`speech.py`); `tv page` moves the input, then
  answers that the kiosk is retired (`firetv.py:856`).

## What I could not check

- **The live room.** The safety check blocked my read-only look at the
  Mini's logs and press record. Every finding here is from the code and
  local tests, not from what the room logged today.
- **The feeder change** sends without waiting for the feeder's answer. The
  pretend feeder in the tests passes. Only a real feed proves the real one
  takes it. If it does not, the phone says "Sent, but it did not confirm",
  and TJ's own meal plan is not affected.
- **The iPhone-only remote faults** need `tools/phone_sim/sim.sh` or a real
  phone.
- **`tools/remote_real.py` and `tools/e2e.py`** were not run. The first
  opens the TV app on this Mac; the second costs a live session.
