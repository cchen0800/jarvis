# Night backlog

Ranked, best first. A BUILD session takes the first `[ ]`. Marks: `[ ]` open,
`[~] n` in progress by session n, `[x] <sha>` done, `[!] reason` blocked,
`[?] question` needs Chris.

Chris's ask, 2026-10-14: "Do a code review and then design an overnight loop
where you adjust and fix any bugs you can find in the system and optimize for
performance in UX all around. Figure out how to increase speed safely across
the entire experience too."

This list came from a four-part code review on 2026-10-14 (the phone remote,
the server's press path, the TV pages and the living room PC, the lights) and
from seven days of the Mini's record of presses (`tools/press_times.py`). The
reviewers read code only. **Prove each bug with a failing test before you fix
it.** A bug you cannot make fail is not a bug tonight: mark it `[!] could not
reproduce` and move on.

## How fast presses are today (the Mini, 2026-10-07 to 10-14)

Median and the slowest tenth, in milliseconds, time spent on the Mini:

| Press | Median | Slowest tenth | Why (from the review) |
|---|---|---|---|
| Bedroom Back | 1280 | 1294 | The TV app waits a fixed 1.2 s before it answers |
| Bedroom Home | 1040 | 1500 to 2400 (once 17 s) | Home holds the press lock while it reads Spotify and adb |
| Bedroom video keys | 390 | 400 | The TV app waits a fixed 0.35 s before it reads the video |
| Bedroom Screensaver | 420 | 1100 to 2000 | Same path as Home |
| Living room input | 2600 | 18500 | Reads the whole TV state up to 24 times |
| Living room off | 3700 | | Waits up to 5 s for the panel to go dark |
| Arrows, OK, typing | 80 | 100 | Fine |

"Speed" in this list means one of these numbers goes down, measured, and
nothing else gets worse.

## Speed, safely: the three tiers

- **Tier A, a wait that guards nothing.** A fixed sleep before an answer
  (`asyncAfter(1.2)`). Replace it with "answer as soon as the thing happened,
  and never later than the old wait". The old number stays as the cap.
- **Tier B, work moved off the press.** A read, a log or a refresh that the
  press does not need to answer. Move it to a thread or after the answer.
  The test proves the press still reports what really happened.
- **Tier C, a device's own limit. Not tonight.** Matter's `GAP_S`, Govee's ten
  calls a minute, one command at a time per bulb, adb's repair wait, the
  bulb's 0.41 s wake. These were measured on real devices. A night with no
  devices cannot move them. Write the idea in the journal for Chris.

## Speed

1. [ ] **Back answers in under 300 ms, not 1.3 s.** Tier A.
   `BurseStage/Sources/BurseStage/BrowserPanel.swift:666` waits a fixed 1.2 s.
   Answer when the page's address changes (poll every 50 ms), cap 1.2 s.
   Proof: `swift build` passes; a Python test on `homectl/tvos.py` that the
   reply still carries the new page. Mark "not run on a WKWebView tonight":
   Chris runs `tools/remote_real.py` in the morning. Size S.
2. [ ] **Video keys answer in under 100 ms, not 390.** Tier A.
   `BrowserPanel.swift:567` and `:609` wait 0.35 s before reading the video.
   Play and pause change `paused` at once; a seek can wait for `seeked`,
   capped at 0.35 s. Same proof and morning note as item 1. Size S.
3. [ ] **Home and Screensaver stop holding every other press.** Tier B.
   `homectl/tvos.py:991` holds `Remote.lock` while `_stage_home`
   (`server.py:5310`) reads `_screen_data()` (Spotify, 15 s timeout) and
   switches the input over adb (20 s timeout). Copy `_go_home_action`: put
   the stage up now, run `_ensure_stage` on its own thread, answer from the
   cached screen data and refresh it on a thread. Proof: a test where the
   pretend Spotify takes 5 s and an arrow sent during Home answers in under
   200 ms. Size M.
4. [ ] **Living room input stops reading the whole TV 24 times.** Tier B.
   `homectl/livingtv.py` `_direct` repeats a three-command read. While
   waiting, read only the `tv_input` line, and lower the cap. Proof: a test
   with a pretend adb that counts commands and times them. Size M.
5. [ ] **Living room off answers when the key is sent.** Tier B. Answer with
   `landing: true`, as `on` does, and check the panel in the background. The
   phone already reads again (`web/remote.js:4810`). Size S.
6. [ ] **The phone reads the TV once at start, not twice.** `setRoom` polls,
   then `show('tv')` polls again (`web/remote.js:1163`). The bedroom page
   already arrives with a status inside it. Proof: `node tools/remote_rpa.mjs
   --live` with a request count. Size S.
7. [ ] **The Lights tab draws at once.** Run `/room` and `loadShows` together
   (`web/remote.js:3098`), and read the lights quietly after start so the
   first tap on Lights paints from memory. Size S.
8. [ ] **Fewer video reads.** On the Browse face a 3 s poll and a 4 s timer
   both read the video (`web/remote.js:676`, `:5338`), and the poll keeps
   going on Lights and TJ. One timer with an in-flight guard. Size S.
9. [ ] **The screensaver stops drawing scenes nobody sees.** A hidden scene
   is only `opacity: 0` (`tvos/standby.css:37`): Aurora and Sky keep animating
   under Smiski. Set `visibility: hidden` and pause the animations after the
   fade. Proof: `node tools/theme_audit.mjs` pictures before and after look
   the same; frame time from `node tools/games_audit.mjs`-style timing.
   Size S.
10. [ ] **The living room light sync reads its layout once.**
    `livingroom/lightsync.mjs:168` parses `data/strips.json` 30 times a
    second. Read it at start. Proof: `cd livingroom && node --test`. P3 copy
    is Chris's step. Size S.
11. [ ] **A light tap skips the plug check on the hot path.**
    `homectl/lights.py:799` waits up to 0.7 s for the plug every 30 s, and an
    unreachable plug costs it every time. Run it alongside, remember
    "unreachable" too. Tier B. Size S.
12. [ ] **The light list is built once per tap.** `lights.inventory()` runs 3
    to 5 times a tap and parses the cache files each time
    (`homectl/lights.py:322`). Keep it for about 1 s, refresh the Govee and
    Matter caches on a thread. Tier B. Size M.
13. [ ] **The test suite takes 1 minute, not 6.** It spent 353 s on the clock
    and 56 s of work on 2026-10-14: the rest is waiting. Find the ten slowest
    tests (`-v` with times) and remove real sleeps and real network waits
    (the `instant_latency_budget` test waits on a news fetch). Never delete a
    test or an assertion. Every night gets faster after this one. Size M.

## Bugs

14. [ ] **Two quick taps on a show tile start two shows.**
    `homectl/wallshow.py:1471-1484` checks for a running show, lets go of the
    lock, then builds a new one without checking again. The first show feeds
    the bulbs for up to 2 hours and nothing can stop it. Proof: a test that
    starts the same show from two threads and counts live runs. Size S.
15. [ ] **A show started while the last one is ending loses its lamp
    bulbs.** `wallshow.py:1473` with `:1454`. Join the ending run first.
    Size S.
16. [ ] **The bedroom light show floods Govee.** `homectl/lightshow.py:212`
    sends a cloud light a state read and three commands every 6 s: 40 calls
    a minute against Govee's 10. Send one colour call, as `wallshow._cloud`
    does. Size S.
17. [ ] **One failed status read turns the phone's remote off.**
    `web/remote.js:662` and `:1058` set the status to nothing on one failure,
    so the face shows Off and refuses taps. Keep the last status, mark it
    stale, show Off only after three failures in a row. Proof: remote_rpa with
    a pretend tunnel that drops one read. Size M.
18. [ ] **Typing drifts from the box after one failed press.**
    `web/remote.js:2963-2974` moves `typed` on even when the send was refused.
    Size S.
19. [ ] **A slow lights read undoes a fresh tap.** `web/remote.js:3088`,
    `:3109`. Drop a read that started before the last change. Size S.
20. [ ] **A late TV read shows On after Off.** `web/remote.js:728`. Number
    each read, drop an older answer. Size S.
21. [ ] **The microphone can stay open.** `web/remote.js:4229-4265`: a second
    tap while it opens starts a second stream. Size S.
22. [ ] **Living room volume: logged as instant, and the phone gives up
    first.** `homectl/livingroom_gateway.py:206` runs the volume before the
    record of presses starts its clock, so a slow press reads 0 ms. The volume
    can retry for 21 s while the phone stops at 8 s. Start the clock first; a
    2 s timeout with no retry, or the newest level wins
    (`firetv.volume_set_soon`). An error must answer 503, never forward the
    volume to the P3 (its Windows volume is pinned at 100). Size M.
23. [ ] **14 of the 19 living room stories never get a picture.**
    `livingroom/ambient.mjs:34` refuses an index above 4; the bridge sends
    19. P3 copy is Chris's step. Size S.
24. [ ] **Each reload of the TV page adds one more state loop.**
    `BurseStage/.../StateFeed.swift:43` starts a new loop on every "hello".
    Keep a running flag, reset `since` to 0. Compile only, morning note.
    Size S.
25. [ ] **Late volume answers on the P3 land on the next ask.**
    `livingroom/browser.mjs:436-452`. Number each ask. Size S.
26. [ ] **Small writes that can tear.** `homectl/cloud.py:138` (the Govee
    list, which can drop the six lamp bulbs for an hour), `livingtv._write`,
    `wallshow.set_speed`, `lightshow.py:192`. Temp file per writer, then
    rename. Size S.
27. [ ] **The home screen's parts jump on the bedroom TV.** `tvos/os.js:115`
    staggers with a WAAPI `delay`, the WebKit trap `tvos/README.md` names.
    Put the wait inside the keyframes. Size S.

## Not tonight (needs Chris, a device or his eyes)

- [?] **Card blur over moving scenes** (`tvos/standby.css:101`). The biggest
  frame-time win on the bedroom TV, but it changes the look. Show him a
  picture first.
- [?] **A shorter Matter gap, skipping "On" before a colour.** Tier C. Real
  lamps and a camera only.
- [?] **Status reads over the Wi-Fi line, not the tunnel** (saves 80 to 240 ms
  at home). Needs a new message in `homectl/rtc.py` and a real iPhone.
