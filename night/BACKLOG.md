# Night backlog, 2026-12-09

Ranked, best first. A BUILD session takes the first `[ ]`. Marks: `[ ]` open,
`[~] n` in progress by session n, `[x] <sha>` done, `[!] reason` blocked,
`[?] question` needs Chris.

Chris's ask (2026-12-08, 23:00): "design an overnight loop aimed to
significantly improve the performance of all the applications. i want apps
and webpages to load with almost no time needed, i also want nice custom
features such as lights on at a certain time and what not." Then, 23:03:
"goal is to run it tonight, so start it right now".

## Rules for tonight

- **One item, its own commits.** Never mix two items in one commit. Every
  commit message ends with `Night-Item: <ID>` (above the Co-Authored-By
  line). If item B needs item A, say so in B's entry and its commits.
- **Speed items (`SP-`) need no switch,** because faster is what he asked
  for. They must keep the truth: a press that answers sooner still says no
  when the TV says no (12-06: a failed video key answered "ok", and that
  cost a whole fix pass).
- **Every `SP-` commit that changes code has a `Speed:` line**, for example
  `Speed: living tv:off 4387 ms -> 180 ms (tools/speed_probe.py, 20 runs)`.
  The gate rejects one without it.
- **Features (`FT-`) sit behind a switch** in a new Settings section called
  **Labs**, off by default. The first feature builds Labs: find how
  Settings stores a value with `grep` first (one store, no second one).
  Labels are one or two words, like a real app ("Timed lights").
- **The living room PC's files do not deploy with a push.** An item that
  changes `livingroom/` says so in its commit and the report marks it
  "needs the P3 copy".
- **Never a device's own limit.** No change to adb waits,
  `livingtv.ASK_AGAIN_AFTER`, Matter's `GAP_S`, Govee's rate, the bulb's
  wake. A test holds "a TV moving for 4 s is asked once".

## What the Mini measured (14 days to 2026-12-08, 560 presses)

The time the Mini took over each press, in ms. "Slowest tenth" means 1
press in 10 took this long or longer. "wifi" is the phone's home Wi-Fi line,
"web" is the public door (each press there costs another 100 to 260 ms in
Cloudflare, not counted here).

| Room | Door | Press | Count | Typical | Slowest tenth |
|---|---|---|---|---|---|
| living | web | tv:off | 4 | 4387 | 11226 |
| living | web | media:fullscreen | 5 | 1318 | 1424 |
| living | wifi | launch:youtube | 4 | 1133 | 2027 |
| living | wifi | media:fullscreen | 5 | 662 | 1202 |
| living | wifi | media:save | 4 | 479 | 511 |
| living | web | media:back | 6 | 478 | 933 |
| living | wifi | media:forward | 12 | 396 | 769 |
| living | wifi | media:comments | 20 | 396 | 618 |
| bedroom | wifi | media:comments | 22 | 393 | 400 |
| living | wifi | media:back | 9 | 387 | 654 |
| living | wifi | open: | 18 | 198 | 834 |
| bedroom | wifi | home: | 19 | 8 | 1787 |
| bedroom | wifi | launch:youtube | 7 | 6 | 1641 |
| bedroom | web | home: | 8 | 17 | 1195 |

Also: living room TV input took 7.4 s (12-01) and 11.9 s (12-02); bedroom
TV off took 8.1 s on 12-08 08:35. Half of all presses finish under 64 ms.
112 of 560 presses (1 in 5) went through the public door. The Mini is short
of memory (3.7 of 5 GB swap, load 13); that is Chris's decision, not
tonight's work.

## The probe (first, so every item is measured the same way)

- [x] a2fd3bef **CLOCK-01 Timing tests step aside when the laptop cannot keep time**
  (S), added by BUILD 18. With the screen asleep this laptop wakes a 10 ms
  sleep about 70 ms late, so seven lamp tests failed even when run alone,
  and the gate threw away the work of sessions 1 to 17. `tests/support.py`
  now measures the clock, and those seven tests skip only when it is late.
- [x] d57203e3 **PROBE-01a A speed probe for the living room TV off and input**
  (M). Session 7's probe, which the gate rejected only for a different
  commit in its batch, landed again by BUILD 18. Measured tonight, 8 runs:
  TV off typical 5043 ms, slowest tenth 10805 ms; input typical 4886 ms,
  slowest tenth 11585 ms (the Mini: 4387 and 11226 for TV off). Still
  open as PROBE-01b: the video keys and the bedroom.
- [x] (BUILD 25, video keys) **PROBE-01 A speed probe** (M). `tools/speed_probe.py`, run in the dev
  profile against the fakes the tests already use. It times the server's
  answer for each press in the table above (both rooms), 20 runs each, and
  prints count, typical and slowest tenth in ms, plus `--json`. The fakes
  must wait the way the real device waits (a napping living room TV takes
  about 4 s to answer adb; a video page lands in about 50 ms), or every
  number reads 0. Take the delays from the code's comments and the tests,
  and write each one at the top of the probe with where it came from.
  Seam: `tests/support.py`, `homectl/livingtv.py`, `homectl/tvos.py`,
  `tvos/media.js` (the `want` reads). No switch, no `Speed:` line (it is a
  tool). Done when: the probe prints a row per press, and its shape matches
  the table (TV off in seconds, video keys near 400 ms, clicks near 10 ms).
  Landed (BUILD 25): `tools/speed_probe_media.mjs` runs the real
  `tvos/media.js` on a pretend page through the living room's own loop, and
  `speed_probe.py` adds its rows. Comments, save, back, forward and play or
  pause on a film: about 114 ms each (they all name a `want`). A forward in
  Spotify: 352 ms (no `want`, the old beat). The bedroom's Home and launch
  are not in it: they belong to SP-03.

## Speed

- [x] **SP-01 Living room TV off and input answer at once** (M). 4.4 s
  typical, 11.2 s slowest tenth; input 7 to 12 s. The press waits inline
  for the TV (`homectl/livingtv.py`, `ASK_AGAIN_AFTER` near line 129, the
  loop near line 629). Promise: the phone hears "on its way" within 300 ms,
  then the truth once the TV confirms, through the status the phone already
  reads. A TV that never confirms ends as "did not turn off" on the phone.
  Do not change the waits themselves. Done when: the probe shows tv:off and
  input under 300 ms with a fake TV that takes 4 s, and a test proves the
  TV that never moves ends in the "did not" status.
  - [x] 4c47181b **SP-01a The Off** (BUILD 19, from session 7's patches 0002
    and 0004). The phone hears back at once with the press mark on, the live
    picture says when the TV went dark, and a TV that stays lit ends as
    `"off": "failed"` ("The TV did not turn off."). Server and phone only.
    CRITIC 24 (ab27e0d0): leave home and All off read that early "ok" as
    done, so they now pass `wait` and hear how the Off ended. Any new caller
    that acts on the answer must pass `wait` too.
  - [x] f6349ebb **SP-01b The input** (BUILD 19, finishing session 7's
    unfinished try). 5358 ms to 295 ms on the probe. A TV that never shows
    the input ends as `"input_failed"` ("The TV did not switch.").
- [ ] **SP-02 Video keys answer when the page shows it** (M). Comments, back,
  forward and save take about 400 ms: only full screen (`tvos/media.js`
  near line 932) and play/pause return a `want`, and a press with no `want`
  keeps a single read at the 0.35 s cap. Give each of these keys a `want`
  that names what the page looks like afterwards (the 11-13 fix, see
  `three waits` in git log `266fbef1`). Keep 0.39 s as the cap. Say in the
  commit whether the living room path runs this file on the P3. Done when:
  the probe shows media:comments under 120 ms with a page that lands in
  50 ms, and a key whose page never changes still answers no.
  - [x] **SP-02a Comments** (BUILD 21). Every comments press (TikTok, Reels,
    a YouTube Short, the YouTube panel) now says what the page will show,
    `{comments: true}` or false. 352 ms to 114 ms on the living room loop
    with a page that lands in 50 ms. 114, not 120: the loop's first look is
    at 40 ms and the next at 110 ms, which is the floor. One file,
    `tvos/media.js`, read by both rooms (the bedroom's `readSettled` and
    the P3's `browser.mjs`); the P3 needs its copy by hand.
  - [x] **SP-02b Save** (BUILD 21). A feed's read now says whether the clip
    on screen is saved (`saved`, off the site's own button), and the press
    waits for `{saved: ...}`. 353 ms to 114 ms on the living room loop.
  - [ ] **SP-02c Why back and forward stay slow in the living room** (S).
    They already carry `{at: ...}`, and the P3's `browser.mjs` reads it
    since 2026-11-19, yet the Mini still saw 384 and 396 ms there. Check
    whether the P3 runs that copy before changing code (needs the P3, so
    likely Chris's morning).
    BUILD 25 lead: the probe shows back and forward on a film at 114 ms
    with today's media.js, but a jump in Spotify or Apple Music
    (`tvos/media.js`, the music branch near line 308) names no `want`, so
    it waits the flat 350 ms. If the slow ones in the living room were
    music, give that branch `{at: ...}`.
  - [x] (BUILD 25) **SP-02d A jump in Spotify or Apple Music** (S). The
    music branch of `tvos/media.js` now names `{at: ...}` for back, forward
    and a seek. 352 ms to 114 ms on `tools/speed_probe.py`. The P3 needs
    `tvos/media.js` by hand; the bedroom's `readSettled` reads any `want`,
    not run on a WKWebView tonight.
- [ ] **SP-03 Bedroom Home and YouTube: the slow tenth** (M). Typical 6 to
  8 ms, but 1 in 10 takes 1.6 to 1.8 s. Find what makes it slow: the 300 ms
  double-press wait (his own ask of 12-04: keep it), a stale place read
  (`PLACE_FRESH_S`), a stage move. Fix only a wait that is pure delay.
  Done when: the probe reproduces a slow case and shows it gone.
- [ ] **SP-04 First press after the phone wakes takes the Wi-Fi line** (M).
  1 press in 5 goes the public way. Hiding the page closes the line
  (`web/remote.js`, the visibility handler near line 6848); 12-06 kept it
  over a lock under 12 s and retries at 2 s. Start the line on
  `pageshow`/`visibilitychange` before the first tap, and send the status
  reads over it too. Proof in `tests/test_the_wifi_line.py` and the preview
  (`tools/remote_preview.py`; a hidden pane needs `document.hidden`
  overridden). Done when: a press 1 s after the page shows again goes over
  the line in the preview.
- [ ] **SP-05 The phone remote draws sooner** (M). The service worker
  (`web/remote-sw.js`) keeps a copy of the page. Time the first draw from
  that copy in headless Chrome, then move startup work in `web/remote.js`
  that the first screen does not need to after the first draw. Done when:
  a headless timing shows first draw before and after.

## Features (behind Labs, off by default)

- [x] (BUILD 22; CRITIC 24 fix 36810cee: a row added or switched on after
  its minute waits for its next day) **FT-01a Timed lights: the clock** (M). He named this one. Labs switch
  "Timed lights", off. `homectl/routines.py`: rows of {name, time "HH:MM" or
  "sunset" with minutes before or after, days, room bedroom or living, what:
  a look, a lamp theme, a light show, or off}, kept in `var/routines.json`.
  One thread ticks like `homectl/wake.py` does: each row's day is stamped so
  a restart never fires it twice, and a row more than 10 minutes late is
  skipped, never fired late. It calls the same functions the phone's
  presses call (find them with `grep`: looks, `lampthemes`, `wallshow`, all
  off), never a second path. Sunset comes from a standard-library formula
  for West LA (34.05, -118.44), with no network. Routes `GET/POST
  /routines`, the owner's only (the same check as `POST /cam/arm`). It never
  touches a TV. Done when: tests prove a row fires once at its minute with a
  fake clock, skips its days off, does not fire twice after a restart, does
  nothing while the Labs switch is off, and sunset on 2026-12-09 in West LA
  is 16:45, give or take 3 minutes.
  Landed: `homectl/routines.py`, switch `timed_lights` (its row carries
  `"group": "labs"` for FT-01b's Labs section), `server._ROUTINE_DOERS`,
  `tests/test_timed_lights.py`. A row's thing is `what` plus `name_of`.
- [ ] **FT-01b Timed lights: the phone** (M), needs FT-01a. The Labs section
  in Settings, and a "Timed lights" sheet from the Lights row: the list, add
  (a time or sunset, day chips, room, what), delete, and an on/off for each
  row. Done when: headless shots in light and dark show the sheet, and a tap
  in the preview adds a row the server stores.
- [ ] **FT-02 Wind-down** (M), needs FT-01a. A new "what" for a timed row:
  the bedroom lights fade to warm over 30 minutes, using the fade the lights
  already have. Night, or any light press, ends it. Done when: tests show
  the steps and the stop on a press.
- [ ] **FT-03 Weekend morning** (M). The 8:35 wake rings on weekdays only
  (`homectl/wake.py`, `next_alarm`, `_today_alarm`, `change`). Add a
  weekend time of its own, with the same sunrise; balances stay weekday
  only. Labs switch "Weekend morning", off, and no time set until he sets
  one. Done when: tests show a Saturday rings at the weekend time, and
  weekdays are unchanged.
- [x] (BUILD 25) **FT-04 Show on a timer** (S), needs FT-01a. A timed row's "what" can
  be a light show with an end time: start it, stop it at the end. A show
  moves lights only, never the TV. Done when: tests show it starts and stops
  at the right minutes.
  Landed: a show row takes `until` "HH:MM" (an end at or before the start
  is the next morning). The stop happens only if that day's start really
  ran, and `server._routine_show` stops only the show the row started, so
  a show Chris picked since plays on. Same Labs switch, "Timed lights".
  FT-01b's sheet needs an end field for a show.
- [ ] **FT-05 Scrub bar for YouTube on the phone** (M). The record shows
  runs of 10 to 37 Forward taps. A bar under the video keys jumps to a place
  in one move (the `{at: 92}` want already exists). Labs switch "Scrub bar",
  off. Bedroom first; say if the living room needs the P3 copy. Done when:
  the preview shows a drag landing at the right second.

## Not tonight

- **Keep the last apps alive behind Home.** Needs the Mini's memory freed
  first (Chris's decision on Docker's cap).
- **Come-home lights.** Reverses his 12-02 rule that nothing turns back on
  when he comes home. Only if he asks.
