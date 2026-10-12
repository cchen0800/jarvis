# Handoff: Home stays Home, and TikTok and Reels get their buttons and sound (2026-10-11, evening)

Chris: "Whenever I press the home button, it always flicks back to the home
screen and then back to the playback controls or whatever app I'm on and
then goes back to the home screen. [...] TikTok, I want the ability to open
up comments. In reels [...] comments as well, but then there's also the
issue of the audio being muted from the get go when I open up reels."

**Live on the Mini since 2026-10-11 (main `f1fba0a6`; Chris: "push it").
The living room P3 still has its old files. No press on a real TV has been
read back yet.**

- **Home flicker.** The phone draws Home at the press and reads the TV 300
  ms later. The TV had not closed its app yet, so the read named the app and
  the phone went back to the app's buttons until the next read. Now the
  phone keeps Home until the TV agrees, for six seconds at most (`homeSaid`
  and `homeHeld` in `web/remote.js`, the same hold the screensaver has). An
  app, a game or Ultra scroll opened in that time shows at once.
- **Like, Comments, Save and Pause** sit under the pad while TikTok or
  Instagram is the open app. They are media verbs (`comments` and `save`
  are new, `like` and `toggle` were there), so they ride the road the video
  buttons have in both rooms. `tvos/media.js` presses the site's own button
  on the clip in the middle of the screen. Comments pressed again closes
  them. A room says it can do this with the `feed_buttons` feature, so a
  P3 with old files shows no row.
- **Sound on Reels.** Reels starts every clip muted until its own speaker
  button is pressed. `tvos/media.js` now leaves a watch on a feed's page
  (`soundOn`). Once a second it turns the sound on for the clip on screen:
  Instagram's own speaker button first, which also covers every clip after
  it, and the clip itself if that did nothing. The watch starts with the
  phone's first look at the page, about three seconds after the app opens,
  so the phone's TV tab must be open then. A "mute" from the room stops it.
- **Checked on the real sites, signed out, at the TV's width** (the Claude
  browser, 2026-10-11): Instagram's "Audio is muted" button takes a scripted
  press and every clip's button then reads "Audio is playing"; the next clip
  played with sound. Instagram's Comment button opens a sign-in box for a
  visitor. TikTok's Comments opened 17 comments and its "exit" closed them.
- **2x (2026-10-12).** Chris: "a button for speed control for 2x speed on
  tik tok". A 2x key sits beside Type and Full screen while TikTok or
  Instagram is open, lit while the TV plays at 2x. It is the media verb
  `speed`, which the page switches between 2x and 1x, and a room lists
  `feed_speed`. TikTok puts each new clip back to 1x as it starts (the real
  site, 2026-10-12), so `tvos/media.js` keeps the speed on the page and
  gives it to a clip the moment it plays (`speedKeep`). An app that opens
  again starts at the site's own speed, and the key goes dark.
- **Not proven:** Reels' comments and Save for a signed in person (the same
  gap `tvos/feed.js` has), and the sound in the bedroom's own engine
  (WebKit). `tools/panel_probe` mutes every video, so it cannot prove it.
- **Tests:** `tests/test_a_feed_has_its_own_buttons.py` (13), two new tests
  in `livingroom/test/media.test.mjs`, and steps 13b and 13c in
  `tools/remote_rpa.mjs`. 13b serves the phone an old read for 1.2 seconds
  after Home; with the hold turned off it fails ("home then browse").
- **Still to do for the living room.** `media.js` and `server.mjs` go on
  the P3, which is Chris's step. Until then its phone page shows no feed
  row, and Home there has the hold already (the phone page is the Mini's).
  The bedroom needed the push only: its TV page reads `media.js` again
  within a minute, with no restart of the TV app.

# Handoff: the living room TV changes input faster (2026-10-11, 01:45)

Chris: "the hdmi switch in the living room is way too slow".

**Live on the Mini since 2026-10-11 10:51 (main `c3a6752`; Chris: "push
it").** Proven on the real TV before the push, with the new module run by
hand on the Mini: PS5, Jarvis, PS5, Jarvis, four out of four, and the TV was
left on HDMI 2. No press has gone through the live server yet.

- **Why it was slow.** Jarvis opened the TV's own input list and stepped
  through it. Each key started a new program on the TV (1.5 seconds), and
  each read of the list took 2.4 seconds or more. Two presses on 2026-10-10
  took 18 and 10 seconds; on 2026-10-07 they took 12 to 37.
- **What it does now.** One request to the service inside the TV that the
  input list itself uses (`livingtv._direct`). No list opens. Seven changes
  took 1, 2, 7, 9, 10, 10 and 17 seconds.
- **Why it is not instant.** The request lands in 0.2 seconds. Then the TV's
  service asks another program on the TV for the list of inputs, and the TV
  (1.8 GB of memory) has often just killed that program to free memory. The
  TV's own remote waits on the same thing. Nothing found from adb skips it.
- **The old walk is the fallback** for a TV that refuses the request.
- **The input list picks by itself.** With no key for 5 seconds it switches
  to the row that has focus. A test that only opened the list moved the TV
  from AirPlay to HDMI 2 that way.
- **The PS5 wakes when the TV turns to it,** and a PS5 that has just woken
  pulls the TV back to HDMI 3 once. Both happen with the TV's own remote too.
- **Dead ends, each one refused by the TV:** listed at the top of
  `homectl/livingtv.py`. Two more that looked good: the TV's key tool
  (`monkey --port`) sends a key in 10 ms but cannot read the input list, and
  it stops when `uiautomator` runs beside it.
- **Tests:** 36 in `tests/test_the_living_room_fire_tv.py`. The whole suite
  is red only on the two known tests (the wake stream, the pointer).

# Handoff: five games on the living room TV (2026-10-07, night)

Chris: "five new mini games for the Jarvis in the living room that players
can play on their remote. Tennis, golf, something like Brawlhalla, something
like League. Cool animations, simple, lightweight, beautiful, fun. Fully test
them out."

**Built and checked on the laptop only. Nothing is on the P3, nothing is
pushed, and no TV has shown a game.** `design/GAMES.md` has all of it: how to
play, where the code is, how it is checked, and how to put it on the TV.

- **The games:** Tennis, Golf, Brawl (a fight on a floating island), Rift
  (one lane, two bases, three heroes) and Skate (Los Angeles at sunset, real
  trick names). Each is one file in `livingroom/public/games/`, drawn by
  code, with no pictures and no sound files.
- **How one starts:** Games on the remote's Home (living room only), then a
  game. The phone sends `{type: 'game', id}` and the P3 opens its own page.
  The remote becomes a game pad: four arrows, OK, Pause, Games.
- **The rule under all five:** a press reaches the TV page as a key that
  goes down and up at once. Nothing can be held. Each game is made for taps.
- **Checked:** 200 living room checks pass (130 of them new), plus 13 Python
  checks for the Mini's half, real taps on the phone page at two sizes, and
  an audit on a hidden TV: no late frame in 10 seconds of any game, and a
  press reaches the page in 2 ms.
- **Not known:** how they feel with the real remote on the real TV. The
  levels come from practice players, not from a person. No sound was heard.

## What is next, in order

1. **Ask Chris, then put it on the TV.** The Mini's half is a push
   (`web/remote.*`, `server.py`, `homectl/activity.py`). The P3's half is by
   hand: `livingroom/server.mjs` and the folder `livingroom/public/games/`,
   then a restart. Until the P3 has it, the Games button stays hidden.
2. **Play each one for five minutes** and write down what feels wrong. The
   first things to look at: tennis's timing with the TV's own delay (turn on
   the TV's Game mode), Brawl on Normal, and whether Golf is too easy.
3. **Two players** needs the press to say who sent it. Today every phone
   sends the same keys.

# Handoff: the screensaver comes up and goes away with one animation (2026-10-04, night)

Chris: "Can we add an animation, like a really nice, beautiful one when I hit
the wake button and get rid of the screensaver and vice versa when i set the
screensaver". Then: "push it and test on the bedroom tv".

**Live in the bedroom since 2026-10-04 23:03** (main `395e93b`, pushed at
23:02). The TV page was restarted at 23:03 with no app open, so it runs the
new `standby.js`. The living room is not updated: the P3 still runs the old
files.

## Then: "It's also a bit jagged and doesn't work as smoothly" (23:20)

Chris saw it on the bedroom TV, and said "copy it to the P3". The fix is
`338892c`. What went wrong, and only in the bedroom's browser engine
(WebKit, at 4K, 30 pictures a second):

- **A part that waited its turn jumped.** Each app and each card waited
  with a `delay`. WebKit hands such a part to the screen only when its wait
  ends, a frame or two late, and the part then skips the time it lost. With
  a curve that is fast at the start, that is a third of its way at once.
- **The move ran before it was seen.** The first picture took the page
  40 to 90 ms on this laptop (at a quarter of the TV's pixels), and the move
  was already under way.
- **The fix.** A part's wait is inside its own frames now, so every part is
  moving from the first moment and the screen runs all of them on one
  clock. Every part holds on its first frame until that frame is on the
  screen. The home wallpaper no longer moves (it made the page redraw the
  whole home screen at the start of a wake). A wake takes 0.7 s, not 0.56 s.
- **The bigger limit is the TV link.** The Mini sends the TV 30 pictures a
  second. Read on the Mini at 23:24: the TV also offers the same picture
  (3840 x 2160, looks like 1920 x 1080) at 60 Hz. That one setting would
  make every move on the bedroom TV twice as smooth. It is Chris's to change:
  on the Mini, System Settings, Displays, Refresh rate, 60 Hertz.
- **Proof on the laptop:** the 8 browser tests (one new: every part starts
  together, none has a delay), the same moves run in the TV app's own
  engine (`tools/panel_probe` on the test page: held, then all running from
  one start, then clean), 2,619 Python tests (the one failure is the wake
  test already red on main), 68 living room tests, and
  `tools/remote_real.py --phone` (every screensaver check passed; one
  volume slider check failed, TV 50 against phone 47, which this change
  does not touch).
- **Live in the living room, read at 2026-10-04 23:45.** This session's
  safety check refused the copy into the P3's live folder, so the three
  files and a script waited in `C:\Users\Public\jarvis-staging-anim`, and
  Chris ran the script. Read back after it: `standby.js`, `standby.css` and
  `app.js` in `JarvisLivingRoom\public` equal main byte for byte, the old
  three are in `JarvisLivingRoom\backup-20261004-anim`, the TV page reports
  the new file (`JarvisStandby.awayMs` is 700), the screensaver is back up
  as it was found, and nothing is left moving or hidden. No wake or sleep
  was pressed on that TV: nobody has seen the move there yet.
- **Loaded in the bedroom at 2026-10-04 23:47:51.** The push (23:32)
  restarted nothing, and YouTube was open until 23:46. Chris pressed Home,
  tried the screensaver and Wake at 23:46 on the old page, and said "dont
  see any difference really, shouldnt it be faster". The TV page was then
  restarted with no app open. The Mini serves the new `standby.js` with
  `no-store`, so the page has it. One round through the room's API after
  the restart: up in 0.18 s, Wake at once, TV left on Home. Chris has not
  judged the new version yet. The TV link is still 30 Hz (read 23:47).

## Then: "the tiles, they don't stay put" and "the time ... gets smaller" (2026-10-05, 00:00 to 02:30)

Chris, after he saw `338892c` on the bedroom TV: "all the stuff moves around
a little bit before the animation starts. Like the tiles, they don't stay
put. They kind of flicker a little bit. And I know it's flickering all over
in the remote app too. Also, the time should stay fixed, right? But it, it
moves, it gets smaller. The animation looks cool in itself, but it could be
slower. Overall, it needs another audit."

**Committed on this branch, not pushed. Both TVs still run `338892c`.**

The audit ran the real bedroom home page in the bedroom TV's own browser
engine on the laptop (`tools/panel_probe`, a room in the dev profile), frame
by frame, and compared still pictures at the start and end of each move.
Five faults, each one measured:

1. **The time jumped when one clock took over from the other.** The width
   of a digit's cell was measured from the font when the page started. On 1
   start in 5 the measure ran before the clock's font had loaded, and gave
   the stand-in font's width. Nothing measured again, so the two clocks had
   cells of two widths until the page restarted: 16 px apart on a 1080p
   picture. This is the best match for "it moves, it gets smaller". Nothing
   can read the TV page's own numbers, so whether the bedroom page was in
   that state is not known.
2. **The row of apps was made again a few seconds after every Home press.**
   Closing an app writes a new time into the list of what was watched. The
   home page saw a changed list at its next read (every 5 s) and built all
   ten tiles again, with every logo drawn afresh.
3. **The apps sank and rose one by one, quickly.** A third of a second
   each, one frame apart, before the picture had started to dissolve. At 30
   pictures a second that reads as a flicker ahead of the move.
4. **Each card popped in.** In WebKit a part whose last frame is left for
   the browser to work out stops moving when its style changes on the way,
   and jumps at the end. The row of cards is switched on just before its
   turn, so every card stayed invisible and then appeared at once. Chrome
   does not do this.
5. **The phone flipped between Home's buttons and the Screensaver's.** The
   phone draws the press at once and reads the TV half a second later. The
   TV page tells the room about its screensaver only after it has started
   it, so that read still had the old answer: Screensaver, Home,
   Screensaver. Wake did the reverse.

What changed:

- **The home screen holds still.** Its apps, lights and wallpaper are never
  moved or faded. The picture dissolves over them and off them. Only AM and
  the date beside the home clock fade, because the big clock grows through
  their place. Each page now says only `{clock, parts, whole}`.
- **Under a see-through picture the home screen fades as one**, in its
  place (`whole`). No picture is see-through on this branch. It is for the
  other session's themes that run under the page (see "Open", point 3).
- **Slower, with soft starts.** Coming up takes about 2.3 s (was 1.75), a
  wake 1.0 s (was 0.7). No curve starts at full speed.
- **The two clocks are one picture.** Cell widths are a written list
  (`CELLS` in `tvos/standby.js`). The big clock's shadow is the home
  clock's, made larger by the same amount. A home clock that still does not
  match is not stood in for: the big clock then fades in by itself.
- **Both ends of every part's move are written down** (`fly`).
- **The row keeps its tiles** (`renderRow` in `tvos/os.js`): a tile that
  stays is not touched, and a list that only has a new time changes nothing.
- **The home clock turns over on the minute** (both pages), so no digit
  changes at the press. The bedroom wallpaper does not change in the 3 s
  after a move starts.
- **The phone keeps its own word** about the screensaver until the TV
  agrees, 6 s at most (`saverSaid` in `web/remote.js`).

Proof, all on the laptop:

- **Still pictures at the four seams** (home against the first frame of
  coming up, its last frame against the screensaver at rest, and the same
  two for a wake), in the TV's engine, three runs: 29 to 62 pixels of 2
  million differ, by 8 of 255 at most. Before: 6,918 pixels at the clock by
  up to 231 of 255 on the bad start, and the whole row of cards.
- **Frame by frame in the TV's engine:** the picture, the clock and each
  card move steadily; no move ever has hold of an app; the stand-in clock
  was used on 8 fresh starts of 8.
- **14 browser tests** (6 new) in
  `tests/test_the_big_clock_grows_out_of_the_small_one.py`.
- **`node tools/remote_rpa.mjs --only saver`:** the old phone page fails
  (`screensaver > home > screensaver`), the new one passes, in both rooms.
  The pretend bedroom TV now tells the room 0.8 s late, as the real page
  does; one that told at once hid this fault.
- **The whole phone robot** (`--only phone`): every check passed.
- **The real chain** (`tools/remote_real.py --phone`): every screensaver
  check passed, and the phone's new check passed against the real TV app.
  Three scroll checks failed (see below).
- **2,630 Python tests**, three full runs: the wake test already red on
  main fails each time. One more test failed in two of the runs and passed
  alone each time: the light show test while a pretend room shared this
  folder's `var/`, and the timing test in the record of presses (line 214),
  which fails at random on untouched code.
- **68 living room tests** passed.

Not proven:

- **The look on either TV.** Nothing is pushed.
- **Three scroll checks failed in the real chain** ("a little at a time,
  and no jump", and two after it). They passed at 23:32. This change does
  not touch scrolling, and the laptop's screen was locked this time, which
  slows the TV app's frames. A control run on the code both TVs run now
  (`8c3f90e`), with the screen still locked, failed two of the same three.
  So the cause is the locked screen, not this change. Run the real chain
  again with the screen on before a push.

Open, and Chris's to say:

1. **One clock size or two.** The big clock still grows and shrinks by
   design. If "the time should stay fixed" means one size, the screensaver's
   clock or the home clock must change size for good.
2. **A push.** After it: restart the bedroom TV page with no app open, and
   stage the three files for the P3 with one command for Chris (the safety
   check refuses the copy into the P3's live folder).
3. **Local `main` holds another session's unpushed commit** (`eec4787`,
   twenty living themes). It changes `tvos/standby.js`, `tvos/os.js`,
   `tvos/standby.css` and the living room page too. Whoever lands second
   must rebase. The two were merged in a throwaway copy on 2026-10-05:
   - Two conflicts. In `tvos/standby.js` (`putAway` and the comment above
     `comeUp`): keep that commit's theme line and its `cover` helper, and
     this branch's comment. In `tvos/README.md`: keep both lists.
   - With the two together: 111 Python tests (the screensaver's, the TV
     remote's, the two rooms') and 68 living room tests passed. In the TV's
     engine, with theme 51 under the page: the home screen fades out as one
     in 0.9 s as the screensaver comes up, and back in on a wake. Without
     `whole` it would stay in full view for 2 s and then vanish at once,
     because that commit makes the picture see-through for a theme.

New in the tools:

- `PROBE_SEEN=1` for `tools/panel_probe`: the page counts as on screen with
  the laptop's screen locked or off. Without it the page is "hidden" and
  the screensaver skips every move.
- `tools/panel_probe/screensaver.json`: the screensaver's moves in the TV's
  engine, on the test page. The command is at the top of `main.swift`.
- `node tools/remote_rpa.mjs --only saver`.

## What it does

- **The clock is the hinge.** The home screen's small clock and the
  screensaver's big clock are the same clock, at the same top left corner.
  When the screensaver comes up, the big clock grows out of the small one.
  On a wake it shrinks back onto it.
- **What both TVs run now (`338892c`):** coming up takes about a second and
  a half. The apps sink away, the picture dissolves over the wallpaper, the
  clock grows, and the cards rise one after another. A wake takes 0.7 s:
  the cards drop, the picture dissolves, the clock shrinks, and the apps
  rise from the left.
- **What this branch does, not pushed:** the home screen holds still.
  Coming up takes about 2.3 s: the picture dissolves over the home screen,
  the clock grows, and the cards rise one after another. A wake takes one
  second: the cards drop, the picture dissolves off the home screen, and
  the clock shrinks.
- **The home screen takes presses from the first moment of a wake.**
- **A press in the middle turns it round** from where it is. Nothing starts
  over and nothing jumps.
- How it is built, and why: `tvos/README.md`, "Coming up and going away".

## A second fix in the same push

The phone's Previous and Next theme made the bedroom TV step, and then the
phone said "The screensaver did not answer." The server dropped the theme's
name from the TV's answer (`server._act_result`). Fixed in its own commit
(`416bfd0`). On the real TV the phone now hears "Photos · 5 of 55".

## What the real bedroom TV did (2026-10-04, 23:03 to 23:05)

Every press went through the room's own API on the Mini, the way the phone's
press does. The TV was on the Mini's input, on Home, with the screensaver up
(Photos). It was left the same way.

- **It comes up and wakes, three rounds in a row.** The TV page said "up"
  0.16 to 0.30 s after the press was answered, and "gone" at once on a wake.
  A wake press is answered in 0.03 s.
- **A wake in the middle of coming up** (0.35 s in) put it away, and the TV
  was on Home.
- **Next theme in the middle of a wake** (0.25 s in) brought it back, and the
  phone was told "Photos · 5 of 55".
- **The home screen took arrow presses after all of it.**
- **The moves are light on the Mini.** Percent of one core, read each second:

  | | the compositor | the page's graphics process | the page |
  | --- | --- | --- | --- |
  | Home, at rest | 1 | 0 | 0 |
  | Screensaver up and still (Photos) | 27 to 28 | 1 to 2 | 11 to 13 |
  | The second of a wake | 31 | 18 | 12 |
  | Coming up | 30 | 7 to 11 | 12 |

  The screensaver itself costs the compositor about 28 percent while it is
  up (the photo drifts). The moves add about a fifth of one core for one
  second. Nothing near the 100 to 400 percent that went with a laggy TV.
- **The first screensaver press after the TV page restarts took 3.25 s to
  answer.** The next two took 0.30 and 0.60 s. Not looked into.
- **The TV link is still 4K at 30 pictures a second**, so no move can be
  smoother than that until the Mini's display setting changes.

Before the push, on the laptop, on the code as pushed: 2,618 Python tests
(one failure, the wake test already red on main), 68 living room tests, and
`tools/remote_real.py --phone` (104 checks, every one passed).

## Still open

See "Open, and Chris's to say" in the section for 2026-10-05 above: one
clock size or two, the push, and the other session's unpushed commit.
**The living room has had `338892c` since 2026-10-04 23:45.** Chris ran the
staged script himself.

## Traps met

- **The browser pane cannot show it.** Its page counts as hidden, and
  `standby.js` skips every move on a hidden page. Use headless Chrome:
  `Page.startScreencast` gives real frames.
- **`top` cuts long process names**, so "the page's graphics process" read as
  zero at first. Read the process numbers from `ps`, then ask `top` by number.
- **Two tests fail at random on untouched code:** the remote's record of
  presses (`tests/test_the_remote_keeps_a_record.py`, line 214) and the
  living room's browser test (`livingroom/test/browser.test.mjs`, line 55).
  Neither is this change. Another session has them.
- **`tools/remote_real.py` uses ports 18151 and 18152.** Another session's
  run can hold them. Pass `--port`.
- **A locked laptop screen hides the page.** `tools/panel_probe` then sees
  no frames and the screensaver skips every move: pass `PROBE_SEEN=1`. The
  real chain's scroll checks fail with the screen locked.
- **A film made in Chrome proves nothing about the bedroom TV.** Chrome hid
  three faults that WebKit shows: a part with a delay, a frame left out, and
  a font measured too early.
- **The screensaver tests failed from 1:00 to 9:59.** The test page's home
  clock said 10:41 always, so it had four digits when the real time had
  three. It says the real time now.

---

# Handoff: scrolling, taps and the white screen in the bedroom (2026-10-04, night)

Chris: "there is a bug for youtube and general scrolling, using the pointer
doesnt actually select items, sometimes i move it to the element i want to
select, hit tap, and then it selects the wrong thing, and then for youtube
when i am scrolling, when i scroll down far enough, the page turns
completely black cause nothing is loading in, there are times when i launch
the app that the screen is just stuck at white as well".

**Live on the Mini since 2026-10-04 22:34** (main `91ef6de`; Chris: "push it
and test on the bedroom tv"). The hook rebuilt the TV app and restarted it,
the server, the ears and the watcher. The bedroom TV was on its home screen
with nothing playing. No error in `homectl.log` since.

## What the real bedroom TV showed (22:36 to 22:40, signed in)

Pressed through the room's own door, the way the phone presses, and read
back from the page and from the TV app's log.

- **Back on the first page.** YouTube opened on a search. Back answered
  "Back to YouTube" and the signed-in front page loaded (31 videos). Back
  again went to the search, and a third Back was Escape. The log has no
  `about:blank` since the new app started.
- **A long scroll.** 30 seconds down a search, at 3.3 screens a second: the
  page went 54 screens down, YouTube loaded 106 results on the way, and the
  page answered a question in 11 to 61 ms the whole time. 25 seconds down
  the home feed: 47 screens, 366 videos loaded. The TV app's own picture of
  the page showed a drawn page at the end of both.
- **Taps.** After a scroll, the pointer was slid to a result and tapped,
  four times. All four opened the video under the pointer, in 0.8 s each.
- **Pages start fast.** Four opens of YouTube took 184 to 451 ms to start
  (`panel started` in `stage.log`). No second try was needed.
- **Put back:** Home, then the screensaver. The TV stayed on the Mini's
  input the whole time.
- **Left behind:** the four taps opened four skateboarding videos for under
  a second each, then paused them. They are in Chris's YouTube history.

## What was wrong, and what changed

- **The white screen was the Back key.** The TV app keeps one browser for
  every app. When an app closes, the browser goes to an empty page. That
  empty page was white, and it stayed in the browser's history. So Back on
  the first page of an app went to it, and the TV sat white with the app
  still "open". The Mini's log has it seven times, three of them on
  2026-10-04, the last at 19:16 (`panel went back: about:blank`).
  - Back on the page an app opened on now goes to the app's own front page
    ("Back to YouTube"). On the front page, Back is Escape, as before.
  - Back never goes to a page from before the TV was last on Home.
  - The empty page is black now, so a slow site shows a black TV and not a
    white one while it loads.
  - A page that sends nothing for 5 seconds is asked for once more, and the
    log says how long each page took to start (`panel started ... in N ms`).
    At 19:37 that day YouTube sent nothing for 6.5 seconds and Chris gave
    up. The old log could not say why, and the cause is still not known.
- **A scroll was a row of jumps.** Each message from the phone moved the
  page a tenth of the screen or more in one go, ten times a second, and the
  TV app read the whole page after every jump. The bedroom TV draws 4K, so
  far down a long page the picture could not keep up.
  - The TV app now adds up what the phone asks for and scrolls a little each
    frame with real wheel events (`BrowserPanel+Wheel.swift`). It reads the
    page once, half a second after the scroll stops.
  - A list of its own under the pointer (a side panel, a chat) now scrolls.
    The old scroll moved the window and nothing else.
  - The speed is capped at 4 screens a second (`WHEEL_SPEED` in `server.py`).
    Lower it there if the bedroom TV still shows black; it needs a push, not
    a new build.
- **A tap moved the pointer.** A finger rolls a few pixels as it lands and
  lifts. The phone sent each pixel as a move, so the click landed a little
  off. The pointer now waits until the finger is 8 pixels from where it
  landed (`SLOP` in `web/remote.js`). The old rule also dropped a tap whose
  tremble added up to 10 pixels; that tap now clicks.
- **A tap now stops a scroll first,** so the click lands on what is on
  screen, not on what arrives a moment later.

## What is proven, and where

On the laptop, before the push: the real TV app in a window, the real
YouTube signed out.

- **Back:** reproduced the white page, then the same steps gave YouTube's
  front page. `tools/remote_real.py` checks it now.
- **Scroll:** with the same phone messages, the page was seen in 8 places a
  second before (each a quarter of a screen apart) and in 44 after (0.04 of
  a screen apart). It stops 0.2 s after the last message.
  `tools/remote_real.py` checks the wheel events, the distance, the single
  read after, the list under the pointer, and a turn the other way.
- **Taps:** 6 of 6 taps right after a scroll opened the video under the
  pointer. `tools/remote_rpa.mjs --live` (120 checks) and
  `tools/remote_real.py --phone` (78 checks) pass with the new pad code.
- **Black, not white:** a page held back for 4 seconds showed a black TV.
  A page held back for 9 seconds was asked for again at 5 and arrived.
- **The unit suite:** 2,540 tests, one failure, the wake test that is red on
  main.

## What is not proven

- **The black page, as the eye sees it.** Nobody has looked at the glass.
  The TV app's picture of the page is made by the page, not taken off the
  screen, so it cannot show a part the screen has not drawn yet. What is
  proven on the TV is that the page keeps up: it moved, loaded and answered
  the whole way down. If the TV still shows black, lower `WHEEL_SPEED` in
  `server.py` (4 screens a second); that needs a push and no new build.
- **The wrong video after a tap.** Never reproduced by pointing: the room's
  pointer and the click agree to the pixel. The two causes found are the
  finger's roll and a tap during a scroll, and both are fixed. One more was
  found and is NOT fixed, see below.
- **The living room.** None of the TV app changes reach it: the P3 moves a
  real mouse and a real wheel already. The tap rule reaches it, because it
  is in the phone page.

## Found and not fixed

- **YouTube's own preview can eat a tap.** Rest the pointer on a thumbnail
  for a second and YouTube plays a preview over it. The preview has a thin
  bar along its bottom edge for jumping in the clip. A tap on that bar jumps
  in the preview and opens nothing. It happened once in about eight taps on
  a thumbnail that the pointer had rested on. A real mouse does the same on
  a computer. A style that lets the tap through to the video was tried and
  could not be checked, because the preview would not start on demand in
  the test tool. Aim at the title, or tap again.
- **Continue brings back an older video.** After Next on YouTube, Home and
  then YouTube opened the video from before Next. The room's record of the
  address is from its last read of the page.
- **One run of `tools/remote_real.py` failed because a Netflix page showed
  up in its TV app.** Another session ran the same tool on this laptop at
  that minute. It passed when run alone, on another port. The cause was not
  found.

# Handoff: the living room power key aims at the wrong TV (2026-10-04, 21:50)

**The living room TV is a Fire TV. The power key built today speaks to an
LG, and the LG is someone else's TV.** Chris stood at the living room TV and
sent a photo of Fire TV's Settings screen, looking for "Turn on via Wi-Fi".

What was read that minute, with nothing sent to a TV:

- The P3 names its screen "Fire TV", maker TCL (`WmiMonitorID`).
- The bedroom TV (192.168.1.125, Insignia `AFTDCT31`) showed an HDMI input,
  not Settings. So the photo was the living room.
- "Chris's Fire TV" is on the Wi-Fi as model `AFTDEC012E` at 192.168.1.161.
  Its port 5555 was closed: ADB Debugging was off.
- The LG `55UA7700PUB` at 192.168.1.101 is another TV in the apartment.
  Nobody has said whose.

The mistake started on 2026-10-03: the PS5 notes say the LG was "assumed to
be the living room TV since the bedroom is a Fire TV". Nobody checked.

**What is live on the Mini and wrong** (main `2d89da1` and later):

- `GET`/`POST /living-tv` and `homectl/lgtv.py` aim at the LG.
- `on`, `off` and `input` refuse without a pairing key. They send nothing.
- **`pair` would put "Accept?" on the LG.** That is the Connect button in
  the living room's power sheet. Chris was told not to press it.
- The Off face's advice ("Turn on via Wi-Fi") names a setting a Fire TV
  does not have.

**What to do next:**

1. Chris turns on ADB Debugging on the living room TV: Settings, Device &
   Software, About, press the TV's name 7 times, Back, Developer Options.
2. Ask him, then run `adb connect 192.168.1.161:5555` on the Mini. The TV
   asks "Allow USB debugging?", and he ticks Always allow.
3. Read the TV before writing code: its Fire OS version, the names of its
   HDMI inputs, which input the P3 is on, and whether it answers while
   asleep. The bedroom's answers are in `homectl/firetv.py`.
4. Put `/living-tv` on adb and take it off the LG. The phone side carries
   over: the power key, the sheet, the Off face, the sleep timer and "an
   app opened from the phone brings the TV to the Jarvis PC".
5. Push only when Chris says so. Until then Connect stays a risk.

**Built the same night, not pushed (22:30):** `homectl/livingtv.py` works
the Fire TV over adb and answers in the shape `lgtv.py` did, so `server.py`
now calls it and the phone page kept its code. Chris turned on ADB Debugging
and allowed the Mini; `adb devices` there lists `192.168.1.161:5555 device`.
Read from the TV: Fire OS 8.1.8.5, HDMI 2 (`HW3`) is the Jarvis PC, HDMI 3
(`HW4`) is the PS5. The module's read of the real TV parses: on, HDMI_2,
"Jarvis". Tests: `tests/test_the_living_room_fire_tv.py`, 17.

**Not tried on the real TV:** Off, On and an input change. The input change
uses a direct "show this input" request, which the bedroom's older Fire OS
refuses; if this TV refuses it too, the module says "The TV did not change
input" and the bedroom's way (walk the TV's input list with arrow keys) is
the fallback to build. Ask Chris before each: they move his screen.

**Tried on the real TV, 2026-10-04 22:10 to 22:25 (Chris: "go ahead, try it"), with the module run from /tmp on the Mini:**
- Status reads in 0.2 to 0.3 s. Off works: 4.4 s, and the TV still answers adb while asleep (panel reads OFF). On works: 5.9 s, back on HDMI 2.
- **The input change does NOT work yet.** The direct request is refused (`SecurityException ... requires com.amazon.tv.permission.TUNE_INPUT`), and the keys `KEYCODE_TV_INPUT_HDMI_2`/`_3` do nothing.
- `KEYCODE_TV_INPUT` opens `com.amazon.tv.quicksettings`, a side panel whose rows `uiautomator` cannot see (only the word "INPUTS"), and `screencap` gives an empty file. A blind walk (6 up, N down, OK) landed on HDMI 1 and HDMI 3 once, then stayed on HDMI 2 three times in a row, so the rows are not where the bedroom's are and may run left to right. **Stop walking it blind: OK may have landed on a row that is not an input.**
- Not tried, found in the TV's own list of requests: `com.amazon.tv.inputpreference.service.action.SWITCH_AMAZON_INPUT` (`.StartAmazonInputActivity`), `...action.GAME_BOARD_INPUT_SWITCH_ACTIVITY`, `...action.LAUNCH_INPUTS` (`InputTabActivity`, a full-screen list that `uiautomator` may be able to read). The PS5's own HDMI link (it switches the TV to itself when it wakes) is the other way to HDMI 3.
- The TV was left on, on HDMI 2.

**Pushed 2026-10-04 22:40 (main `532423d`; Chris: "push it, then try the other three").** The Mini's own code reads the TV: paired, on, HDMI_2, "Jarvis". Then, on the real TV:
- **All three other requests are refused too.** `LAUNCH_INPUTS` and `SWITCH_AMAZON_INPUT` need `com.amazon.tv.inputpreference.permission.LAUNCH_INPUTS`; `GAME_BOARD_INPUT_SWITCH_ACTIVITY` needs `com.amazon.permission.SET_UPDATE_INPUT_STATE`. adb has neither. Dead end, do not retry.
- **The blind walk of the side panel is not usable.** Three more passes, one checking `mCurrentFocus` for `com.amazon.tv.quicksettings` before and after: the result did not follow the number of Down presses, the panel sometimes stayed open into the next try, and a try took 12 to 20 s. One thing held every time: panel open, 3 Up, OK lands on HDMI 2.
- Left on HDMI 2. Next idea, not tried: a photo of the panel from Chris so the walk is not blind, or the PS5's own HDMI link for HDMI 3.

**2026-10-04 22:55, Chris's photo of the Inputs screen:** a full screen titled "Inputs", one row left to right: HDMI2, HDMI3, HDMI1, Cable/Antenna, one more; "Media Player" on a second row. That is what the Input button on his own remote opens. It is NOT what `KEYCODE_TV_INPUT` opens over adb (a narrow panel on the right side, `com.amazon.tv.quicksettings`). A left-to-right walk of the adb panel (5 Left, N Right, OK) stayed on HDMI 2 five times out of five. So the adb key and the remote's key open different things; the photo's screen is likely the Home screen's own Inputs page, not yet reached over adb.

Every section below that says "the LG" describes the build for the wrong TV.

# Handoff: the volume slider, and Stop for effects (2026-10-04, evening)

Chris: "For the volume, it shouldn't be the plus or minus. It should actually
be a slider that pops up when I hit the volume button. Focus on increasing
the speed between the slider and the volume button. At the same time, I also
want the ability to pause any animation that I send to the screen and that
everything reverts back to the original state including the lights."

**Live in the bedroom since 2026-10-04 21:35** (main `1d00ae0`). Chris said
"push it and test on the bedroom tv". The TV page was restarted at 21:37 with
no app open, so it runs the new `bridge.js` and `fx.js`.

**Live in the living room since 2026-10-04 23:21.** Chris said "copy the
files to the P3", and ran the last step (the copy into place and the restart)
himself, because this session's safety check counts that step as a deploy.

## What changed

- **The dock has one volume key.** Touching it opens a slider over it. The
  same touch can slide it. Details and reasons: `tvos/README.md`, "The phone
  remote" and "The volume, as a number".
- **Both rooms take the volume as a number.** The bedroom over adb
  (`homectl/firetv.py`), the living room through Windows' own volume
  (`livingroom/volume.ps1`). A room that only has keys still works: the slide
  presses the key.
- **Stop** is a button at the top right of the Intercom section in Settings.
  It ends the picture, the sound and the voice on the TV, and puts the lights
  back as they were (`POST /fx/stop`).
- **The bedroom TV reads, 2026-10-04:** one `media volume` call costs 1.03 s.
  The link itself answers in 0.07 s. The firmware is Fire OS 7.7.1.5
  (`Amazon/duckie/duckie:9/PS7715.5585N`), Android 9.

## What the real bedroom TV did (2026-10-04, 21:35 to 21:42)

Every number below is a read from the TV or the lights, not what the room
said it did. The volume started at 26 and is back at 26.

- **The slow way works.** The first `media volume --set` this TV has had
  landed on the right level each time, 1.1 to 1.8 s after the send.
- **The quick way is on.** `firetv.volume_calibrate()` passed (top 100,
  bottom 0, level 26, sound unchanged) and wrote `var/tv_volume.json` on the
  Mini. After it, one change lands in 0.22 to 0.29 s, and a read costs 0.08
  to 0.11 s. The TV's own slow read agreed on every level: 28, 27, 26, 24, 26.
- **A slide lands on the last level.** Ten levels sent one after the other:
  the TV was on the last one 0.06 s after the last send.
- **Stop at Home.** Balloons changed the Light Bars and the Bedroom bulb.
  Stop, 2.3 s into a 5.6 s effect, answered "Stopped." in 1.8 s with
  `screen: clear` and `lights: back`. The lights read the same as before the
  effect, at 0.8 s and again at 5 s.
- **Stop over an app.** Hearts drawn over YouTube (seen in `/stage/shot`).
  Stop answered in 0.9 s, the next picture was clean, the lights read the
  same as before, and YouTube stayed open.
- **Stop for an echo.** Stop, 2.8 s into an eight take echo, answered in
  2.1 s. The Light Bars and the Bedroom bulb went back.
- **A false alarm to know about.** After the echo test the TV backlight read
  "not reachable" for about 3 minutes, then read on, 100 percent, the same
  colour as before. It is a cloud light, and an echo only plays on the LAN
  lights, so the echo never touched it. Govee's cloud stopped answering for
  it. Several light reads in a minute may be what did that (not checked).
- **The test closed TikTok.** It had been open and idle since 20:00. The TV
  was left on Home with the screensaver on.

Before the push, on the laptop: 2,470 Python tests (one failure, the wake
test that is already red on main), 67 living room tests, `tools/remote_rpa.mjs
--only phone` (148 checks) and `tools/remote_real.py --phone` (every check
passed).

## What the living room did (2026-10-04, 22:06 to 23:24)

- **Before the copy.** The P3's four files were the exact versions from
  before this work, so nothing of its own was lost. They are in
  `backup-20261004-slider`. The new ones were checked in a staging folder
  first (`C:\Users\Public\jarvis-staging-slider`, still there, safe to
  delete): no syntax error in `volume.ps1`, `node --check` on the scripts,
  and the new part of `volume.ps1` read Windows' volume on its first run on
  Windows ("level 44 0": 44, not muted). PowerShell there is 5.1.
- **After the restart (23:21:57).** The four live files equal main byte for
  byte. The log says "Volume: 44 of 100." and the error log is empty. The
  TV's Chrome kept its process (pid 26488 since 2026-10-03) and its page.
  The TV page was on Home with no app open, before and after.
- **The volume, through the Mini's door.** Status carries `volume_level` and
  the level. A read costs about 35 ms. Down to 42: on the level 0.16 s after
  the send. Five levels in 0.18 s: on the last one 0.02 s after the last
  send. Back to 44 in 0.05 s. A second program on the P3 then read 44 from
  Windows. Nothing was playing, so none of this made a sound.
- **Stop, with a real effect (23:27 to 23:30; Chris: "test an effect and
  stop on the living room tv").** The LG was on, and the TV page was on Home.
  - Balloons (5.6 s long), Stop 2.4 s in: the TV page said it was drawing for
    2.3 s, then nothing. A picture of the page in the middle shows the
    balloons, and one after shows a clean Home.
  - Hearts: the living room TV light went from 45 percent warm orange
    (`ff8a3c`) to the heart colour (`ff2d55`).
  - Fireworks (its lights play for 4.0 s), Stop 1.15 s in: "Stopped." and
    `lights: back` 0.9 s later. The light read 45 percent `ff8a3c` again
    2.1 s in, two seconds before the pattern would have ended by itself, and
    the same at 7 s.
  - Only the TV light plays there: it is the one living room light on the
    local network. The volume stayed at 44.
- **How the TV page was watched.** A small read-only node script on the P3
  asked the page over Chrome's own debug port (9225) what `jarvisFx.status()`
  said every 0.1 s, and took two pictures. It is
  `C:\Users\Public\jarvis-staging-slider\probe.mjs`. It changes nothing on
  the page.
- **A trap in the timing.** Most light patterns end in 2 to 3.5 s by
  themselves. A Stop sent 2 s in proves nothing about the lights: they would
  be back anyway. Use fireworks (4.0 s) and stop it in the first second.
- **A trap in the checking.** A POST to `/living-room/api/...` needs the
  `Origin` header the phone page sends (the Mini's own address, or the
  public one). Without it the door answers 403 "Use the Jarvis living-room
  remote.", which reads like a fault and is not one.

## Still open

1. **The slider under Chris's own thumb**, in both rooms. Every test above
   was sent by a script on the Mini. No finger has slid it on his iPhone
   against a real TV yet.
2. **A firmware update on the bedroom TV** turns the quick way off by
   itself (the check is tied to `PS7715.5585N`). Run
   `firetv.volume_calibrate()` on the Mini again: `cd ~/apps/homectl &&
   .venv/bin/python -c "from homectl import firetv;
   print(firetv.volume_calibrate())"`. Three reads, no change to the sound,
   no restart.

## Not done: the Netflix pop-up on the Mini

Chris sent a picture the same evening: every time Netflix loads, macOS asks
for the login keychain password ("Burse Stage wants to use ... Burse Stage
WebCrypto Master Key"). The cause, from the code: `BurseStage/build.sh` signs
the app with no identity (`codesign -s -`), so every rebuild is a new app to
macOS, and the keychain item made by an older build asks again. "Always
Allow" lasts until the next rebuild. Nothing was changed for it: this
session's safety check refused both the read of that keychain item on the
Mini and a test of the fix on the laptop. The two fixes to choose from are
written in `~/context/jarvis.md` ("The Netflix keychain pop-up").

## Traps met

- **A fixed-position box inside glass is placed inside the glass.** The
  slider is at the end of `<body>`, not in the dock, because the dock's blur
  makes it the box that `position: fixed` is measured from.
- **The pretend TV counted nothing.** The first volume tests passed with the
  quick way never checked, because the pretend adb did not record its volume
  calls. It records them now (`devmode.adb`).
- **`let round` broke `tvos/fx.js`.** The file has a `round()` function for
  rounded boxes. `node --check` finds this in a second.
- **The preview has no TV page**, so an effect and Stop each wait 3 s there
  and say the TV page did not answer. `tools/remote_real.py` is the check
  that has one.

# Handoff: the record of presses (2026-10-04, evening)

Chris: "do we have an audit log of all activity so we can record everything
and make improvements based on actual activity, logs should have good screen
awareness so we can see what I was seeing on the TV." There was none: the
bedroom kept the key's name in `homectl.log`, the living room kept nothing,
and nothing kept the screen. He chose the text rows and a report first, and
screenshots later only if the text leaves him guessing.

**Live on the Mini since 2026-10-04 20:09** (`6d049cb`, pushed when Chris
said "push"). The hook restarted the server, the ears and the watcher. The
file had its first two rows a second later: the start, and the bedroom TV
showing TikTok. No press on a real TV has been read back from it yet.

## What it is

- `homectl/activity.py`: the recorder, and the rules that find a fault.
- `tools/activity_report.py`: the report. Problems first, then counts, and
  `--timeline` for every row.
- `var/activity.jsonl` on the Mini. Two kinds of row: `press` (the keys by
  name, the TV's answer, the time the Mini took, the screen the press met)
  and `screen` (the screen changed, or the look 1.5 s after a press).
- The bedroom's presses reach it in `tvos.Remote.run_all`. The living
  room's are read in `server.py` `_living_watch` as they pass to the P3,
  and its TV's own power key in `_living_tv_press`. Nothing changes on the
  P3.

## How it was checked

- `tests/test_the_remote_keeps_a_record.py`, 40 tests. The whole suite:
  2533 tests, one failure, the wake test that is red on main.
- `tools/remote_real.py` (the real server, the real TV app in a window, the
  test pages): every check passed, and 33 presses landed in the file with
  the right app, title and video place beside each.
- On the Mini after the push: `/health` answered 200, no error in
  `homectl.log` since the start, and the report ran there.
- The living room's half ran against the real P3 at 20:31: a look at its
  screen and one press, both in the file.
- Not checked: a press on a real streaming site, in either room.

## Found on the way: the TV went off and the film played on

- **The fault.** Turning the living room TV off sends the P3 a pause
  (`server.py` `_living_tv_action`). The P3 checks every action against its
  own list, and `pause` was not on it, so it answered "Unsupported video
  control." and the film played on into a dark TV.
- **The fix, in code.** `pause` is a real control in both rooms' lists
  (`MEDIA_VERBS` in `livingroom/server.mjs` and `homectl/tvos.py`). On the
  P3 it never wakes the screen, it cannot start a video that was already
  paused, and a page with nothing playing answers "Nothing was playing".
  The record of presses names it `media:pause`.
- **Checked.** The P3's own tests (`node --test test/*.test.mjs` in
  `livingroom/`, 59 pass) and the Python suite (2534 tests, the one wake
  failure). `tests/test_the_living_room_tv.py` now checks that what the
  Mini sends is on the P3's list, which is the check that was missing.
- **Live in the living room since 2026-10-04 20:30** (main `9d6c87b`;
  Chris: "Do all of it now"). Three steps, in this order:
  1. Pushed. The hook restarted the Mini's server, ears and watcher.
  2. Four files copied to the P3 from main: `server.mjs`, `browser.mjs`,
     `apps.json` and `public\media.js`. The old ones are in
     `backup-20261004-pause`. This also took the TikTok, YouTube and HBO
     Max fixes of 2026-10-04 to the living room. The server was restarted
     at 20:28 with `restart-jarvis-livingroom.ps1`, while the TV showed
     only its home screen. The TV's Chrome kept its process.
  3. The Mini's `gateway.json` now asks the P3 at its Wi-Fi address,
     `http://192.168.1.52:18140`. The old file is beside it as
     `gateway.json.before-wifi-20261004`.
- **Read back.** Through the Mini's own door, the P3 answered the pause
  with 200 and "Nothing was playing" (it was "Unsupported video control."
  before), and its screensaver stayed asleep. The record of presses kept
  both rows, its first from the real P3.
- **Not seen:** a film that was playing stop when the TV goes off. That
  needs something playing and the LG turned off by the phone, and the LG is
  not connected to the Mini yet.
- **Watch for:** the Wi-Fi address can change, and it goes away if the
  cable returns and the Wi-Fi drops. The remote then says "The P3 is not
  answering" again. Put the backup file back, or set the new address.
- **That happened at 21:06 the same evening.** The cable returned, and the
  backup file is back in place since 21:23. See "The living room PC dropped
  off its cable" in the next section.

## What it does not do

- **No pictures.** Netflix and HBO Max protect their video, so a screenshot
  is black where the video is. Text first, by Chris's choice.
- **Arrows are not judged.** The file does not know which tile the
  highlight is on, so a dead arrow shows only when he gives up and presses
  something else. Reading the highlight costs an act on the TV page.
- **The living room between phone visits.** Nobody looks at that TV unless
  a phone has its remote open, so a change there has a time only then.
- **Aaron.** His presses on the P3's own page are not in the file. What he
  is watching is, if Chris opens the living room remote while it plays.
  Chris has been told, and has not said to change it.
# Handoff: the living room TV's power key (2026-10-04)

Chris: "can we set up the tv control in the living room tv just like my
bedroom". The bedroom's power key (on, off, input, sleep timer) works its
Fire TV. The living room had no such key, because nothing could talk to its
TV. That TV is an LG, and an LG takes all four over the Wi-Fi.

**Live on the Mini since 2026-10-04 18:56** (main `2d89da1`; Chris: "push
it"). The push restarted the server, the ear and the watcher. HBO Max stayed
open on the bedroom TV. **Proven on a pretend TV only: the real TV has not
been touched, and it is not connected yet.** Read on the Mini after the
push: `GET /living-tv` answers in 0.01 s with `paired: false` and sends
nothing to the TV, an unknown action does nothing, and the page carries the
power key in both rooms.

**Update, 20:30: the living room PC is reached again, over the Wi-Fi.** The
second way below was taken (see "the record of presses" above, "Found on the
way"). The wired link itself is still down.

**The living room PC dropped off its cable for six hours that day, and it
is back.** Not this work, but it broke the living room remote twice:

- **15:13 to 21:06 on 2026-10-04:** the P3's wired link was down (Chris
  plugged the cable back in). The P3 fell back to the Wi-Fi at
  192.168.1.52, and the Mini looked for it at 192.168.1.148, so the remote
  said "The P3 is not answering". The trading server on that PC had no
  network for the same six hours (`~/context/trading.md`).
- **20:28:** another session followed the P3 to the Wi-Fi (the section
  above). That worked until the cable returned: with both links up, the
  Mini's calls to the Wi-Fi address time out.
- **21:20, with Chris's word ("restart it"):** the P3's server was
  restarted with `restart-jarvis-livingroom.ps1`, with only the home screen
  on the TV. The server lists the addresses it answers to once, at start,
  and it had started on the Wi-Fi alone, so it said "Unknown host." to its
  cable address. Then the Mini's `gateway.json` went back to the cable
  address (the file from `gateway.json.before-wifi-20261004`; the Wi-Fi one
  is kept as `gateway.json.wifi-20261004`). No Mini restart: the file is
  read on each call.
- **Read back at 21:23, through the Mini's own door:** status 200 in 0.05 s,
  `connected: true`, title Home; 32 apps; the three lights listed.
- **When the remote says "The P3 is not answering" again:** sweep the Wi-Fi
  for port 18140 before starting anything. The P3 was up the whole time,
  at another address. The remote's own advice ("Start Jarvis on its
  desktop") is right for a PC that is off and wrong for one that moved.

## What changed

- **`homectl/lgtv.py`** (new): the LG's `firetv.py`. Status, on, off, switch
  input, and the one-time pairing. It started as the file of the same name
  on the PS5 branch (`bc98a00`, never pushed), which could read and switch
  the input only. That branch will hit a both-added conflict on this file
  when it is rebased: keep this one, it still has `status`, `switch`, `off`,
  `pair` and `set_inputs` under the same names.
- **`server.py`**: `GET` and `POST /living-tv` (`_living_tv_action`), owner
  only. The sleep timer for that TV lives here (`_LIVING_SLEEP`), because
  the P3 can close its app but cannot turn the TV off.
- **`web/remote.*`**: the power key shows in both rooms. One sheet, filled
  for the room it is on. The living room has the Off face now, with Turn on
  and the apps that wake the TV and open.
- **Opening an app brings the TV to it**, as in the bedroom. After the P3
  takes a press that opens an app, a link, Light sync or Ultra scroll, the
  Mini wakes the LG or turns it to the Jarvis PC (`_living_tv_follow` in
  `server.py`, `lgtv.show_jarvis`). It rides on all three ways a press
  arrives: the door (`livingroom_gateway.serve`), the Wi-Fi line
  (`_rtc_run`) and a scene (`_living_actions`). Nothing happens until the
  TV is connected.
- **Nothing on the P3 changed.** The Mini does all of it.

## How it was checked

- `tests/test_the_living_room_tv.py`: 62 tests, on a pretend TV that
  answers the way an LG does.
- `node tools/remote_rpa.mjs --only phone`: 95 checks passed, 19 of them
  new, with real taps on the living room TV's sheet (`livingTv`). The
  pretend TV is set up for each case through `POST /preview/lgtv`: not
  connected, will not wake, stopped answering.
- `tools/remote_real.py --phone`: 72 checks passed, the same count as
  before this work. It proves the bedroom's remote did not change; the LG
  is not part of that chain.
- The unit tests: 2,488 ran after the rebase onto main `c588b46`, and the
  one failure is the wake test that is already red on main
  (`test_a_stream_that_throws_stops_asking`).
- **The robot's port 18149 was held by another session's preview**, so the
  robot ran with `--port 18153`.

## What Chris has to do, once, at the living room TV

1. Open the remote on the living room, press the power key, press Connect,
   and press Accept on the TV with its own remote.
2. Switch on "Turn on via Wi-Fi" in the TV's settings. Without it Off works
   and On does not. The menu path in `livingroom/README.md` is from LG's
   manuals and was not checked on this model (55UA7700PUB).

## What is not known until the real TV is connected

- **Whether the TV wakes from the packet at all.** That needs the setting
  above, and nobody has looked whether the TV is on the Wi-Fi or a cable.
- **What the TV calls the P3's input.** "Jarvis" on the phone needs the TV to
  name it "PC", or the P3 to be the one other thing plugged in beside the
  PS5. If not: `python -m homectl.lgtv inputs <ps5> <pc>` on the Mini.
- **How the TV answers in its first seconds after Off.** The code allows 20
  seconds of it still saying "Active" (`OFF_SETTLE`).
- **Whether the Mini's server may send a broadcast.** The Govee lights
  already do from the same process, so it should.
- **Whether the card number it learns is the right one.** The wake packet
  needs the number of the TV's network card. It is read two ways while the
  TV answers: off the Mini's address table (`arp`), and from the TV's own
  software page (`device_id`). On this laptop (macOS 27) Python's `arp`
  came back empty though the shell's did not; on the Mini (macOS 26.2, over
  ssh) it answered. The wake goes to every number learned. After Connect,
  look for `mac` or `macs` in `~/.config/jarvis-livingroom/lgtv.json`.

Read from the laptop and the Mini on 2026-10-04 18:20, sending nothing: the
TV answers on port 3001 at 192.168.1.101, and the Mini has its card number.

# Handoff: TikTok, YouTube and HBO Max on the remote (2026-10-04)

Chris: "There are several bugs in the UX, such as TikTok, HBO Max, YouTube.
Figure it out, address them, then loop until smooth." He named no fault, so
each one below was found by pressing the real site in the TV app's own
browser on the laptop, and by reading his presses in the Mini's log
(`remote:` lines in `homectl.log`).

**Live on the bedroom TV, and pressed there, signed in.** Chris: "push it
and test on the bedroom tv." Three pushes on 2026-10-04: `2904ced` at 15:00
(the first eight fixes below), `4ee36f4` at 17:48 (three faults the real TV
showed), `448aa21` at 17:55 (a shorter wait). The living room's P3 has none
of it yet (see "What is left").

## What was wrong, and what changed

- **TikTok and Instagram: the phone swapped its arrows for playback buttons
  in mid scroll.** A clip over four minutes passed for a film (one TikTok
  clip in three). `tvos/media.js` never reports a film on those two sites.
- **TikTok and Instagram: OK did nothing.** His presses at 12:02 were Down,
  Down, OK, OK, then back to the pointer to pause. Apps marked `"feed": true`
  in `tvos/apps.json` now open on Arrows, and OK plays or pauses the clip on
  screen (`_ok_is_play_pause` in `homectl/tvos.py`, `okIsPlayPause` in
  `livingroom/server.mjs`). A selected search box or button still gets a
  real Enter.
- **YouTube: Full screen on a menu locked the page.** The press reached a
  player that YouTube keeps hidden on its home and results pages. The whole
  page was pinned, said "Full screen", showed nothing new, and could not
  scroll until Escape. Now it answers "No video on this page", and a page
  that an older press left pinned is let go.
- **YouTube Shorts: Next did nothing, and Full screen got stuck the same
  way.** Next and Previous on Shorts now ask the room for the real Down or
  Up key (`key` in the script's answer; `_panel_media` in `server.py` and
  `media()` in `livingroom/browser.mjs` press it). Full screen on a Short
  is refused in words.
- **YouTube: a Pause pressed as a video starts did not hold** (2 in 10 on
  the real site: the player started the video again). Pause and Play now go
  through YouTube's own player. 20 of 20 held after the change.
- **HBO Max: the first arrow landed on "Skip to Main Content"**, three
  presses of Down from the first row. When the waking Tab lands on a link
  that says "Skip to", the room presses OK and one more Tab, which lands on
  the banner (`SKIP_LINK`).
- **HBO Max: the phone never got its page title.** HBO Max opens at
  www.hbomax.com and moves to play.hbomax.com, and the server only trusted a
  title from the same host. The same app now counts (`_tvos_panel`).
- **TV app:** the room's question "what is selected" (`:focus`) is answered
  from the page's own record, so it works when the app's window does not
  have the keyboard. Three settings for tests only: `BURSE_QUIET` (every page
  muted), `BURSE_ZOOM` and `BURSE_FRONT` (a small window that stays on top).

## How it was checked

- `tools/streaming_qa.py --rounds 5`: the real YouTube, TikTok and Instagram
  through the real server and the real TV app on the laptop.
  Five rounds: every check that ran passed, 24 checks each round (13 on
  YouTube, 4 on TikTok, 7 on Instagram). Six checks could not run for a
  visitor (see below). A key press took 212 ms in the middle and 537 ms at
  the slowest, with no network to a phone in it.
- `tools/remote_real.py --phone`: the stand-in pages, with the page of tiles
  now behaving like HBO Max's fresh page (skip link, banner, rows).
  72 checks passed, with the robot tapping the phone page.
- Unit tests: 2,421 ran on the last commit, one failed, and it is the wake
  test that was already red on main
  (`test_a_stream_that_throws_stops_asking`). The living room's 58 node
  tests passed. New: `tests/test_a_feed_keeps_the_arrows.py`,
  `tests/test_youtube_full_screen_and_shorts.py`, and more cases in
  `tests/test_the_arrows_wake_the_apps_own_highlight.py`,
  `livingroom/test/media.test.mjs` and `livingroom/test/server.test.mjs`.
- The phone page itself, at phone size, against the real TikTok: the TikTok
  tile opened on Arrows, OK paused the clip, OK again played it, and the pad
  stayed up.
- A trap for the next test: `/stage/silence` suspends all playback, so a
  test that uses it sees every video paused. Use `BURSE_QUIET=1`.
- A trap in the node tests: the effects test with a real browser
  (`fx.test.mjs`, "Execution context was destroyed") failed 3 runs in 5 on
  this laptop and passed in the last full run. This work did not touch it.

## On the real bedroom TV, signed in (2026-10-04, 15:00 to 18:00)

Every press went in the way the phone sends it (`POST /tvos/api/actions` on
the Mini), and the page was read after each one.

**What worked as pushed (`2904ced`):**

- **TikTok.** 14 presses of Down moved 14 clips. 10 of those clips ran over
  four minutes (one ran 26 minutes), and the phone kept its arrows on every
  one. OK paused and OK again played, 4 times in 4. Up went back a clip. An
  arrow took about 75 ms and OK about 385 ms.
- **YouTube.** Pause and Play held, 6 presses in 6. A jump on the time bar
  landed at the right second. Full screen filled the screen and Window took
  it back, with both buttons. Full screen on a page of results and on a
  Short answered in words and pinned nothing.
- **HBO Max.** The first arrow landed on the banner, not on "Skip to Main
  Content", and the next on the first row. Right moved tile to tile. OK
  opened a title's page, and the arrows moved over Watch, My List and Rate
  there. The phone got HBO Max's own page title.

**Three faults the TV showed, fixed in `4ee36f4`, then pressed again:**

- **HBO Max: the arrows were dead after it was closed and opened again.**
  The room sent one Tab for a page to wake HBO Max's highlight, and knew
  the page by its address. HBO Max opened again has the same address, so it
  got no Tab. An arrow pressed while the page loaded did the same. Only OK
  brought the arrows back. Now a page with nothing selected always gets
  its Tab (`_wake_highlight`). After the fix: opened twice in a row, the
  first arrow landed on the banner both times, and an arrow pressed during
  the load did no harm.
- **Full screen on a page with no video sent him back to the app's first
  page.** It said "No video on this page" and then stretched the app's
  frame (`h.fill()`), which sends the app's first address to the TV app
  again, and the TV app loads it. Full screen on an HBO Max title page went
  to HBO Max's Home. It also cut the app's three hours on screen to one
  minute. The frame is left alone now. After the fix: he stayed on the
  title page with the highlight on "Watch S1 E1", and the clock still read
  three hours.
- **YouTube Shorts: the first press of Next did nothing**, when the Short
  was opened from a link (Continue, or a link from the phone). The first
  Down key on such a page is lost, five times in five. A Short opened with
  a click on its tile loses none. The room now reads the clip before the
  key and after it, and presses once more when nothing changed
  (`_step_key` in `server.py`). After the fix: the first Next moved the
  Short 3 times in 3, in about 1.6 s. Every later Next moved one Short and
  never two, 9 in 9, in 0.6 to 0.9 s (it was 1.4 s). From a click: 6 in 6,
  0.6 to 0.7 s.

**Things the TV showed that are not fixed:**

- **TikTok is signed out on the bedroom TV.** It opens with a sheet, "What
  would you like to watch on TikTok?", and TikTok puts the keyboard on its
  "Log in" button. So the first OK opens the log-in sheet. Back closes both
  sheets, and then the feed works as above. Chris has to sign in himself
  (TikTok offers a QR code). Nobody else can.
- **A Next pressed in the first second or two after a Short opens from a
  link does nothing.** The page is not ready, and both keys are lost. The
  next press works.
- **The TV page went quiet for about 90 s at 15:09**, right after Netflix
  opened: no answer to any press, then a burst. Not looked into. The Mini's
  load was 7 at the time (see the memory note "Mini is out of memory").
- **One test press went to Netflix.** Chris used the remote at 15:08 (Home,
  then Netflix) between two test runs, and the next run's first OK landed
  on Netflix's page at 15:09:47. The test scripts now stop when a film is
  playing, and print the last press in the journal before they start. They
  do not yet stop when the open app is not the one they opened.

## How to press the real TV again

Run on the Mini, in `~/apps/homectl`, with the room token read out of
`.env` by a script (do not `source` the file: one of its lines is not
shell). Before each run, read the last `remote:` line in `homectl.log`. A
recent press that is not yours means Chris is using the TV.

- `POST /tvos/api/actions {"actions": [...]}`: a press, as the phone sends it.
- `POST /stage/dom {"selector": ":focus"}`: what the page has selected.
- `POST /stage/media {"verb": "status"}`: the video, unfiltered (`paused`,
  `length`, `found`).
- `POST /stage/where`: the page's address and title, fresh. The address in
  `/tvos/api/status` is old after a move inside a site (an HBO Max title
  page, the next Short), so do not wait on it.
- `GET /tvos/api/shot`: a picture of the TV.
- `var/stage.json`: `held` and `expires_at`, the app's time left on screen.
- HBO Max has loaded when the status address holds `play.hbomax.com` and
  the page has four or more `main a[href]`. Its title comes back as the
  app's name before that, so the title is no sign of a loaded page.
- Put the screensaver back at the end: `{"type": "home"}`, then
  `{"type": "ambient"}`.

## What is left

- **The living room has the files since 2026-10-04 20:28** (copied with the
  pause fix, see the top of this file). Nobody has pressed these fixes on
  the living room TV. What this said before:
- **The living room.** Same code, tested with its own node tests only. The
  P3 needs `livingroom/server.mjs`, `livingroom/browser.mjs`,
  `tvos/apps.json` and `tvos/media.js` (into `public/`) copied, then
  `restart-jarvis-livingroom.ps1`. That TV is shared, so ask first.
- **Instagram Reels on a real TV.** Not pressed. On the laptop a script
  could not make a visitor's paused Reel play. Whether a signed-in Reel
  does the same is unknown.
- **TikTok after Chris signs in**, for the sheet that a visitor gets.

# Handoff: the intercom and the effects (2026-10-03)

Chris asked for an intercom to either TV from the phone, "just like Apple
HomePod", then for the old echo and "other fun little features", with the
room lights playing along. It is the first section of Settings on the phone
remote (Chris, the same day: "don't add it as a tab add it in the settings
tab"). What it does is in `tvos/README.md`, "The intercom and the effects".

- **Live in both rooms since 2026-10-03, about 15:48** (main `c7dc4ae`). Chris:
  "deploy it." It is proven by reads only. Nobody has sent a real message or
  effect yet, so no real TV, light or speaker has played one.
- **New files:** `homectl/fx.py` (what may be asked), `homectl/fxlights.py`
  (the light patterns), `tvos/fx.js` (the one script both TVs run),
  `tests/test_the_intercom_and_the_effects.py`, `livingroom/test/fx.test.mjs`.
- **Changed:** `server.py` (`POST /intercom`, `GET /intercom/clip`, `POST /fx`),
  `homectl/livingroom_gateway.py` (`Gateway.fx`), `tvos/bridge.js` and
  `tvos/home.html` (the bedroom TV page), `livingroom/server.mjs` and
  `browser.mjs` (`POST /api/fx`), `web/remote.*` (the Intercom section of Settings),
  `tools/remote_real.py` and `tools/remote_preview.py`.
- **No Swift change.** The bedroom's app page gets the script through the same
  door the video controls use (`panelMedia` with a script).

## What is proven, and what is not

- **Proven on the laptop:** the phone's recorder and upload (a pretend
  microphone in the preview); the living room path in a real headless Chrome,
  with pictures of every effect and the sound running with no tap; the real
  bedroom TV app (`tools/remote_real.py`): its page plays sound with no tap,
  fetches and decodes a clip, and the script lands inside an open app's page
  and leaves it after.
- **Not proven: that the bedroom TV app paints the picture.** On the laptop
  its window sat behind other windows, and WebKit gives a hidden page no
  frames. The same drawing code painted in Chrome. Look at the bedroom TV on
  the first try.
- **Not proven: an iPhone.** The hold button, the microphone prompt and the
  upload ran in desktop Chromium only.
- **Not proven: real lights.** The patterns ran on the simulator. Whether the
  Mini reaches the living room TV strip over the local network decides if the
  living room has any light at all in an effect.

## How it went live (2026-10-03), and how to do it again

Main had moved one commit (d249368), so the branch was rebased first. The
push was at 15:44:54, the bedroom TV app restart at 15:46:17 (the TV was on
Home, no app open), and the P3 restart at 15:48:24 (old files in
`backup-20261003-intercom`). Read back after: the Mini serves `fx.js`,
`bridge.js`, `remote.js` and `remote.css` byte for byte; the bedroom page
fetched the new `fx.js`; a bad effect name is refused by the Mini (400) and
by the P3 (400, "Unsupported effect."; the old server answered 404); the
public door still sends a caller with no login to Google; no error in
`homectl.log` since the push. An unkeyed POST to the P3 answers 401 on the
old server too, so that proves nothing.

1. Push to main. The hook restarts the server; `requirements.txt` did not change.
2. Restart the bedroom TV app, with no app open on the TV:
   `launchctl kickstart -k gui/$(id -u)/com.chris.burse-stage`. The TV page
   keeps the old `bridge.js` until then, and the phone says "the TV page did
   not answer".
3. Copy `livingroom/server.mjs`, `livingroom/browser.mjs` and `tvos/fx.js`
   (into `public/`) to the P3, and restart its server with
   `restart-jarvis-livingroom.ps1` while the TV is idle. Until then the phone
   says "Living room: the P3 does not have the intercom files yet", and the
   bedroom still works.

## Traps found on the way

- **The hold button sits in a panel that scrolls.** A thumb that lands on
  it to scroll would record the room and send it. A finger that moves more
  than 24 px in the first half second sends nothing (`talkDrop` in
  `web/remote.js`). A slow drift during a long hold still sends.
- **An effect sent in the same step that opens an app** reached the page before
  the app did, so nothing drew over the app. `bridge.js` now reads the state
  (`appOn`), and waits 700 ms for a page that is only now opening.
- **A hidden page never removed the canvas,** because only a drawn frame did.
  A timer removes it now (`sweep` in `fx.js`).
- **Telegram's `/echo` is broken on the TV OS, and was before this work.** It
  asks the stage for kind `echo`, which the launcher page does not draw, and
  the request closes an open app. Not fixed here: its tests pin the old
  behaviour. The fix is to send it down the new path (`_fx_send`).

# Handoff: one screensaver for both TVs (2026-10-01, evening)

Chris gave the design `design_handoff_livingroom_v2` and asked for the
screensaver and the clock fonts, in both rooms. Built as `tvos/standby.js`
and `tvos/standby.css` (Widgets, Photos, Clock; seven clock fonts in
`tvos/fonts/`, Anton the default, by his pick). Minimal and Full from the same
handoff are not built. Details: `tvos/README.md`, Screensaver.

- **Live on the Mini as `31c4ff8`** since 16:40. The hook did not restart
  the screen app, so `launchctl kickstart -k gui/$(id -u)/com.chris.burse-stage`
  was run by hand; `/stage` now loads `standby.js`.
- **Live on the P3** since 16:41: `livingroom/` from main, plus
  `tvos/standby.*` in `public/` and `tvos/fonts/*-latin.woff2` in
  `public/fonts/`. Old copy in `backup-20261001-standby`. Restarted with
  `restart-jarvis-livingroom.ps1`, then the TV page reloaded over CDP
  (port 9225), because Edge keeps the old page across a server restart.
- **Trap: the living room's bridge is an installed copy.** The P3's ssh key
  runs `~/.local/lib/jarvis-livingroom/lights_bridge.py` on the Mini, not
  the repo file, so a push never updates it. It was copied by hand
  (old one kept as `lights_bridge.before-headlines.py`); headlines reached
  the living room only after that.
- **Fixed on the way:** the bedroom's waking key or click also pressed the
  highlighted tile, so waking the screen opened an app.

**Update, 17:30: the redesign is live on both TVs (`2dc303f`).** Moving
scenes (flow, aurora, night sky, photos) with up to four small cards in a
line along the bottom, and headlines with pictures, two of them Onion
stories under a serious paper's name (Chris's gag; see `tvos/README.md`).
The bridge copy was reinstalled (old one: `lights_bridge.before-photos.py`).

- **Trap: a tar made on the Mac carries `._*` helper files.** The first P3
  copy left 74 of them, one named `._.`, which PowerShell cannot open, and
  the next backup step stopped on it. Build the tar with
  `COPYFILE_DISABLE=1 tar --exclude='._*'`, and delete a stray one with
  `cmd /c del "\\?\C:\Users\Public\JarvisLivingRoom\._."`.

# Handoff: the TV OS night build (2026-10-01)

Read this first. Older handoffs follow below (light sync, then the camera).

## What happened tonight

Chris asked for the bedroom pointer lag to go, and for the TV OS to become
a full home control app in the Fire TV mould, without changing how it
looks. Eight pieces were built; the plan, the measurements and what is
left are in `design/TV-OS.md`, and the user-facing description is in
`tvos/README.md`. Pushed to main and **live on the Mini as `edb94a5`**
since 2026-10-01 09:03, at Chris's word.

## The site is the remote (added 2026-10-01, afternoon)

`/` serves `tvos/remote.html` to an owner (through the door, or on the wifi
with the token); `/remote?room=livingroom` is the same page with
`data-api="/living-room/api"`, so the living room is driven through the
Mini's gateway and the P3 needs nothing new. A guest at `/` still gets the
302 to `/livingroom`, which is why that check runs before the page block.
`/app` is the old panel, `/living-room/` the P3's own remote. The manifest's
`start_url` is `/`, so a new home-screen icon opens the remote.

Live on the Mini as `03bf589` since 15:27 (the hook restarted homectl only;
the stage page was not bounced, and nothing in this change needs it).
Checked through the proxy headers on the Mini: an owner at `/` gets the
bedroom remote, `/remote?room=livingroom` carries the gateway address, a
guest at `/` gets the 302 and 403 at `/remote`, and no header gets 403.

## The one thing to know about the pointer

The pointer is **state** on the stage (`stage.point`), not an act. The
Swift app reads it on its own long poll (`StateFeed.onPointer`), draws a
native dot (`DoodleLayer.pointer`) and sends a real `mouseMoved` into the
panel (`BrowserPanel.glide`). A remote click is `click_at` with
`direct: true`, which skips the model's peek and quarter-second finger.
Do not put a timer, an act or a drawing script back in front of it: that
was the lag. Measured 1 to 4 ms behind the room on the laptop.

## How to deploy

1. Done. The push itself was refused by the hook ("SKIPPED: could not
   fast-forward") because the Mini's checkout held a hand-copied version of
   the logos commit. The fix: `git diff` into
   `~/apps/homectl-handcopy-logos-20261001.patch`, `git checkout --` the
   files, then run `~/git/jarvis.git/hooks/post-receive` by hand under
   `zsh -lc`. Check `git status` on the Mini before any push; a dirty tree
   there means the push lands nowhere.
2. Done at 15:10 on 2026-10-01: `livingroom/` from `origin/main` plus
   `tvos/apps.json` (as `apps.json` beside `catalog.mjs`) were copied to
   `C:\Users\Public\JarvisLivingRoom`, the old folder kept as
   `JarvisLivingRoom.before-tvos-20261001`. The server was restarted with
   `C:\Users\Public\restart-jarvis-livingroom.ps1` (run it over `ssh p3`
   with `powershell -File`): it stops the `server.mjs` node, registers a
   one-off scheduled task as `SHERWOOD\cchen` (Interactive, session 1),
   starts `node server.mjs --open-tv` hidden with logs in the app folder,
   and removes the task. Edge kept the TV page; the helper
   (`lightsync.mjs`) was not touched. Keep using that script: a server
   started from the ssh session lands in session 0 and cannot show Edge.

## How to test on the laptop

- `tests/support` makes the dev profile; a scratch room is
  `server.QuietHTTPServer(("127.0.0.1", 18139), server.Handler)` after
  `config.ENV["HOMECTL_PORT"] = "18139"`. Nothing reaches the bedroom.
- The stage app: `swift build -c release` in `BurseStage/`, then run
  `.build/release/BurseStage` with `BURSE_STAGE_URL=http://127.0.0.1:18139/stage
  BURSE_MIC=0 BURSE_ROOM=0 BURSE_SPEAK_HERE=0 BURSE_WINDOW=1280x720
  BURSE_REPORT_DIR=<scratch> BURSE_SHOT_S=2`. Its log prints
  `pointer N: X ms behind the room` on the first move after a quiet second.
- `/stage/shot` on a scratch server is 404: the photo goes to
  `BURSE_REPORT_DIR/shot.jpg`. It composites the two web views only, so the
  native dot is not in it; `screencapture -l <window id>` shows the dot
  (and black web views, which is WebKit not drawing a background window).
- A stale browser tab from another session may be attached to port 18139
  (it posts `/tvos/api/strip/frame`). It is harmless.

## Known failures that are not yours

`test_a_stream_that_throws_stops_asking` and the two
`test_idle_shapes_wait_their_turn` errors fail on untouched main too.

# Handoff: light sync (the TV picture carries on into the Govee strips)

Updated 2026-10-01, 16:10. The TV OS night build handoff above it is newer work by another session. The camera handoff
from 2026-09-08 and the older ones are kept below it.

## Goal

Chris asked for an animation on each TV that carries on past the edge of the
picture into the Govee strip behind that TV. A ring that leaves the screen at
the top left should light the wall behind the top left a moment later. He
wants it on **both TVs**, and **only the strips behind the TVs**: never the
light bars (his words, 2026-10-01: "just the strips on the TV").

## Current progress

- **Built and pushed.** Commits f638ece and 9a6b5f0 are on `main` (Chris said
  "Try to push again"). Branch `claude/govee-light-strip-animation-ec3bfe` is
  at the same commit.
- **Bedroom: running now.** Light sync opened on the bedroom TV at 01:10 with
  `POST /tvos/api/strip/show {"mode":"pulse"}`. The strip takes 27 frames a
  second. `GET /stage/shot` showed Pulse full screen. The panel holds for up to
  3 hours. The phone remote's Home closes it, and the strip gets its old look
  back 2 seconds after the page stops.
- **Layout is real, from photos.** `data/strips.json`, `calibrated: true`. Both
  strips have 12 segments and are wired the same way: segment 0 low on the
  right side, then up the right (0 to 1), right to left along the top (2 to 5),
  down the left (6 to 7), left to right along the bottom (8 to 11).
- **Living room strip is on the fast local path.** Chris switched on LAN
  Control at about 01:00. It answers at 192.168.1.98, device
  `19:08:EF:4C:C3:46:1A:31`.
- **Living room animation is not built.** See Next steps.
- **Other lights are off on purpose.** At 01:00 Chris asked for every light
  off but the TV strips: Chris Light Bars, Bedroom bulb, Living room lamp and
  Living room ikea lamp are off. Leave them off.

## Reverted 16:10: the orb screensaver

Chris asked at 15:30 for the light sync animations as screensavers: a black
screen with one coloured orb moving over it, and the strips lit by the orb.
It was built (683f42c), live on both TVs at 15:55, and reverted at 16:10
(8c25919) on his word: "Revert. The pulse looks terrible." He did not say
which part, so do not rebuild it without asking what looked wrong.

- **What it was:** a fifth effect, Orb, in `tvos/lightsync.js`. The orb
  slowly grew and shrank by 5%, and the strip segment nearest it glowed
  brightest. Both home screens framed `lightsync?saver` after the idle
  minutes. It is in git at 683f42c if he wants any part back.
- **The rules worth keeping** if a screensaver ever drives the strips: use
  only a strip that is already on, only while the bedroom TV is lit and on
  the Mini, never under an app or the night screen, hold a no for 30 s so
  the TV gets one adb question at most, and send no stop from a screensaver.
- **Undone on both TVs at 16:15.** Both orbs were running when Chris said
  it. Bedroom: pushed 8c25919, then `launchctl kickstart -k
  gui/$(id -u)/com.chris.burse-stage` (no app was open). Living room: the
  11 files restored from `backup-20261001-orb` in both P3 folders, the new
  test file deleted, hashes checked against the pre-orb copy, server
  restarted (pid 17900), home tab reloaded by CDP. Neither page offers the
  orb now, and neither strip is streaming.
- **Trap found:** the push restarted the Mini's server in the middle of a
  sync, so the step that puts the strip's old look back never ran, and the
  TV backlight stayed at 100%. It was set back to 85% by hand at 16:14 (all
  three bedroom lights are 85%, 5000 K). Any server restart during a light
  sync does this. Stop the sync first, or make the restore survive a restart.

## Done 01:40: the strips trail the screen

Chris, 01:12: the lights showed the colour about half a second before the
circle reached them. The screen is the slow path (WebKit, then the TV's own
picture processing); a strip shows its colour a few ms after the packet.
Fixed in a097f5a, deployed 01:40: each strip shows the picture from `lead_s`
seconds ago (`data/strips.json`, -0.4 for both TVs). Measured in the browser:
the strip follows the screen edge by 420 ms. A trailing strip also changes
effect when the screen did.

- **Tune it by eye** with Chris watching:
  `POST /tvos/api/strip/show {"mode":"pulse","lead":-0.5}`, then write the
  number that looks right into `lead_s` for that TV.
- **Game mode on the TV** would cut the TV's delay and the number with it.

## Done 01:32: the living room runs it too

- **`livingroom/lightsync.mjs`** (commit ee81b81, not pushed) runs on the P3
  from `C:\Users\Public\JarvisLightSync`, a folder of its own that mirrors
  the repo paths. It serves the shared page on 127.0.0.1:18142 and sends the
  same razer packets to the strip at 192.168.1.98. 26 frames a second; a
  CDP screenshot of the TV tab showed Pulse full screen.
- **Why separate:** the P3 runs `C:\Users\Public\JarvisLivingRoom`, an older
  UI that is not in this repo. Never copy `livingroom/server.mjs` over it.
- **It only sends UDP.** No discovery, no status reads, so Windows never
  asks a firewall question on the living room TV. The strip's address comes
  from `--ip`; the Mini's `var/lan.cache.json` knows it if DHCP moves it.
- **Started with `Invoke-CimMethod Win32_Process Create`** as the ssh user
  `chris`, so it outlives the ssh session. Log:
  `C:\Users\Public\JarvisLightSync\lightsync.log`. After a reboot the
  remote's button starts it again (as `cchen`), with the address from
  `C:\Users\Public\JarvisLightSync\lightsync.json`.
- **The living room remote has a Light sync button** (63c164d, deployed 09:09),
  under Ambient. It sends `{type: 'lightsync'}`; `server.mjs` calls
  `LightSyncLauncher` to start the helper if needed, then opens the page like
  an app. Pressed through the public door and checked: the TV switched, the
  strip took frames, Home let it go. The four replaced P3 files are backed
  up in `C:\Users\Public\JarvisLivingRoom\backup-20261001-lightsync`.
- **Restarting the P3 server:** it must run as `SHERWOOD\cchen` in the TV's
  session (session 1), or it gets the wrong browser profile and cannot show
  Edge. As the ssh user, register a one-off scheduled task with
  `New-ScheduledTaskPrincipal -UserId 'SHERWOOD\cchen' -LogonType Interactive`
  whose action is a hidden `Start-Process node server.mjs --open-tv`, stop the
  old node, run the task, then delete it. The server reattaches to the open
  Edge. Check the new `server.mjs` imports first.
- **The door's POST needs the remote page's headers:** `Origin:
  https://jarvis.leveragedxlabs.com`, `X-Jarvis-Remote: 1`, JSON.
- **Open it:** `node lightsync.mjs --open --mode pulse` in its `livingroom`
  folder (a new Edge tab through 127.0.0.1:9225). Home on the remote closes it.
- **To update the P3 copy:** `scp` the five files (`livingroom/lightsync.mjs`,
  `tvos/lightsync.html`, `tvos/lightsync.js`, `tvos/fonts/geist-latin.woff2`,
  `data/strips.json`) into the same paths, then restart the node process
  whose command line holds `lightsync.mjs`.

## What worked

- **Govee's "razer" LAN command streams one colour per segment.** Bytes from
  LedFx: start `uwABsQEK`, stop `uwABsQAL`, a frame is
  `BB 00 FA B0 00 <count> r g b ... <xor>`. The strip leaves streaming mode on
  its own after about a minute with no frame. All in `homectl/strip.py`.
- **One colour field for screen and strips.** `tvos/lightsync.js` computes
  each effect as colour at a place and a time. The screen draws it; each strip
  segment gets the colour at its place just outside the screen. Four effects:
  Pulse, Orbit, Tide, Heartbeat. Arrow keys change them; with no key press
  they change every 90 s.
- **The calibration photo.** `tools/strip_calibrate.py` paints segment 0
  white and the rest red to magenta, then puts the strips back. One photo of
  each TV was enough. Bright yellow and green wash to white in a phone photo,
  so read the order from the clearest colours.
- **Running a tool on the Mini without a deploy.** `~/tmp/stripcal` on the
  Mini is a scratch copy with `var` and `.env` linked to the real ones, so
  `~/apps/homectl` stays clean. `rsync -a --delete homectl data tools
  mac-mini:tmp/stripcal/`, then run with `~/apps/homectl/.venv/bin/python`.
- **Seeing the bedroom light at night.** `var/cam/snap.jpg` shows coloured
  light on the walls; that is how the light bars were seen to take the colours.
- **Previewing without the room.** Serve `server.Handler` on 18139 with
  `tests.support` imported first (fake lights). Open
  `/tvos/lightsync?preview`: the picture is small and the strips are drawn
  round it as glows.

## What did not work, and traps

- **The deploy hook SKIPPED the push.** Another session had left uncommitted
  edits in the Mini's live checkout at 01:03:57: an app-logo route in
  `server.py` (`/tvos/logos/`), one line in `tvos/os.js`, and 28 files in
  `livingroom/public/logos/`. With Chris's OK they were backed up to
  `~/tmp/logos-wip-other-session-20261001-0103.patch` on the Mini, stashed,
  the checkout fast-forwarded to 9a6b5f0, the edits put back unchanged, and
  homectl, jarvis-ears, homectl-watcher and burse-stage restarted, the brain
  recycled, `/health` OK. That session committed its logo work later
  (f3f6f70), and since 623d077 at 11:10 the Mini's checkout is clean and
  pushes deploy normally again.
- **Auto mode blocks `git push`** as a production deploy. Chris has to say so.
- **`pkill -f "tools/strip_calibrate.py"` over ssh also kills its own shell**
  (ssh exits 255). The calibration still put the strips back.
- **Two test runs in one worktree share `var/`.** A second run, or a preview
  page left open, makes the light show tests fail. On untouched `main`, 3
  failures are normal: two idle-shape errors and
  `test_a_stream_that_throws_stops_asking`. A worktree also needs `.env`
  linked, or two tests fail on an empty token.
- **Two drawing bugs, fixed:** Orbit had a hard step at the comet's head
  (the fade was on the wrong side), and dithering before the brightness curve
  turned the dark frames into a visible dot grid.

## Where things are

- `homectl/strip.py`: packets, layout, the frame streamer (`SYNC`).
- `homectl/cloud.py`: `segment_colours`, the cloud fallback (one call per colour).
- `tvos/lightsync.html`, `tvos/lightsync.js`: the page and the effects.
- `server.py`: `/tvos/lightsync`, `/tvos/api/strip/{layout,status,frame,stop,show}`.
- `homectl/tvos.py`, `tvos/remote.html`, `tvos/os.js`: the Light sync button
  in the phone remote's settings sheet (bedroom only, `features` has `lightsync`).
- `data/strips.json`, `tools/strip_calibrate.py`,
  `tests/test_the_strips_carry_the_picture.py` (15 tests), `tvos/README.md`
  section "Light sync".

## Next steps

1. Ask Chris how the timing looks on each TV, and tune `lead_s` per TV.
2. Nothing left on the buttons: both remotes have one.
3. All light sync work is pushed (623d077). **The P3 matches the repo's `livingroom/` and `tvos/apps.json` file for file since 11:20 on 2026-10-01**, the night build's search and resume included. The 11 files that copy replaced are in `C:\Users\Public\JarvisLivingRoom\backup-20261001-tvos-night`; `rooms-tv.png` exists only on the P3 and was left alone. The home tab was reloaded by CDP so the TV shows the new launcher.
4. **Open question: a server restart closes the app on screen.** Twice on 2026-10-01 the Light sync tab was gone right after the P3 server restarted, though `browser.start()` says a reattach keeps the programme. Nothing in `server.mjs` or `browser.mjs` calls `homePage()` at start. Find out before the next restart while someone is watching; until then restart only when the TV is idle, then reopen what was on.

---

# Handoff: the room camera

Updated 2026-09-08, late. This is the current handoff. The "next shape"
handoff that was current on 2026-09-02 is retained below it, and the
completed learning-loop handoff below that.

## Read this first: the stage is back on

- **BurseStage is loaded again** since 2026-09-10 09:02, at Chris's ask. It
  was off from 2026-09-08 22:58 so he could reach System Settings on the
  Mini. If it has to come off again, `launchctl unload` it WITHOUT `-w`, and
  the same `launchctl load ~/Library/LaunchAgents/com.chris.burse-stage.plist`
  puts it back. The TV is shared: ask him before either.

Camera alerts are ON since 2026-09-08 23:48, with both his phones as the
presence key. `var/cam/home` is gone and the two temporary `.env` values
(`GUARD_SEGMENT_S`, `GUARD_STATS_PERIOD_S`) are back at 600 and 60.

## Goal

Chris asked for two things: the StreamCam recording the bedroom 24 hours a
day with footage erased after two days, and a phone alert when something
moves while he is out. He chose 1080p HEVC after being shown the disk cost.

## Current progress

Done and deployed. Six commits, **none pushed**; a push is a deploy in this
repo, so pushing is Chris's call. 2f71756 is the fix that made the footage
real, and 6a352fb put the clips in the phone app (deployed by `scp` of
`server.py` and `web/index.html`, then `launchctl unload`/`load` of
`com.chris.homectl`, at 00:06 on 2026-09-09).

- **The phone plays the clips.** Room tab, the Camera cell under Light
  show: one line from `status.json`, then a sheet with the snapshot, why he
  counts as home, and the clips newest first. Tap one and it plays in
  place. Three read-only routes behind the usual token or Google login:
  `/cam`, `/cam/snap.jpg`, `/cam/clip?name=` (HTTP ranges, streamed a
  megabyte at a time; Safari asks for two bytes first). A clip name is the
  only thing the phone sends back, and a strict pattern is all it may say.
- **Chrome under the browser extension plays no `<video>` at all**, not even
  the orb. Do not debug the player there. AVFoundation says the clips are
  playable (30 s, 30 fps), and that is the iPhone's own answer.
- **One unrelated test fails after midnight:**
  `test_idle_shapes_wait_their_turn ... does_not_come_round_again`, on the
  untouched tree too. It picks "today's" topics and the date rolled over.

- One ffmpeg on the StreamCam with three outputs off the single capture: the
  HEVC archive in ten minute segments, a 160x90 grey PGM for motion twice a
  second, and a 960 wide JPEG for the alert picture once a second.
- A pruner deletes clips older than 48 hours, every minute.
- Movement while nobody is home sends a Telegram message with the picture,
  reusing the token pair `watchdog.py` already had. One alert per five
  minutes, six an hour, and deliberately no quiet hours.
- Presence is a slow guess: either of his phones answering on the LAN, or a
  conversation in the room, or `var/cam/home`, and none of them for ten
  minutes before anything is sent.
- Running on the Mini as the LaunchAgent `com.chris.jarvis-guard`, deployed
  by hand with `scp` to `~/apps/homectl/guard.py`.
- 1,774 tests, 43 in `tests/test_the_room_keeps_two_days_of_itself.py` and
  24 in `tests/test_the_footage_reaches_the_phone.py`.

Measured after the fix, in a lit room with Chris in the chair:

| clip length | frame rate | disk | two days |
|---|---|---|---|
| 30.000 s, 900 frames | 30 fps | 0.84 Mbps | 18 GB |

Chris was told 22 GB. The measured figure is under it.

## The clock fault, solved

`ffprobe` read the first clips as `avg_frame_rate=1000000/1`, a two minute
clip lasting 14 ms. It was one missing flag. The archive output had no
`-r`, so ffmpeg took the input's frame rate guess, and avfoundation cannot
make one: probing sees a single 3 MB nv12 frame inside its 5 MB budget,
logs "not enough frames to estimate rate", and the guess falls back to the
1/1000000 timebase. ffmpeg then filled every gap between real frames with
duplicates until VideoToolbox choked at about 110 fps.

That one fault was every symptom: the useless timeline, segments that never
rolled, and the two small outputs each writing one frame and starving
behind the storm. The four dead ends of the earlier evening (`fps=2`,
`-r 2 -fps_mode cfr`, wallclock timestamps, `-b:v` alone) were all
downstream of it and measured nothing. `-r 30` on the archive fixed all of
it, and a test now insists every output carries its own `-r`.

The camera delivers about 13 real frames a second in the evening light and
ffmpeg pads to 30 (`dup=` climbs by ~17 a second in the stats line). That
is the StreamCam's auto exposure, it is fine for a security archive, and
nobody should spend an evening on it.

## What worked

- **Running through `JarvisAgent.app`.** Only that bundle can open the
  camera.
- **Defining "recording" as a clip that grew in the last minute**, never as
  a live ffmpeg.
- **`ffprobe` on a finished clip** is the health check:
  `-show_entries stream=avg_frame_rate,duration -count_packets`. A 30 s
  clip must say 30 s.
- **Pulling frames out of the archive** to see the room:
  `ffmpeg -i clip.mp4 -vf "select=not(mod(n\,600)),scale=480:-2" -fps_mode passthrough /tmp/f_%03d.jpg`
  over ssh, no camera involved. The picture was always real; the
  duplicates were ffmpeg's.
- **`launchctl load` and `unload`** over ssh, without `-w`. Give the unload
  about 8 s before the load, or the new guard starts while the old one is
  still in its stop wait.
- **mDNS reverse lookup** to name a phone:
  `dig -x 192.168.1.162 @224.0.0.251 -p 5353` from the Mini answers
  `Chriss-iPhone.local.` in one line.

## What did not work

Do not spend the evening measuring these again.

- **`launchctl bootstrap` and `launchctl kickstart` over ssh.** Both fail
  with "125: Domain does not support specified action". `load` and `unload`
  work.
- **Opening the camera from ssh, at all.** ffmpeg opens the device, reports
  no error, and writes a zero byte file forever at 0.0% CPU. Every camera
  experiment goes through the LaunchAgent.
- **A one-shot `ffmpeg -f avfoundation` capture by hand.** It hangs and
  keeps holding the camera after the shell is gone.
- **Trusting SIGINT to stop ffmpeg.** The restart that deployed the fix left
  the old, wedged ffmpeg holding the camera for twenty minutes as an orphan
  of launchd, at 17% CPU, beside the new one. Only SIGKILL moved it.
  `stop()` now asks once, waits 5 s, then kills, and logs which it took;
  `start()` kills any stray ffmpeg on the camera that writes into our clips
  folder. After any restart, `pgrep -fl "ffmpeg.*avfoundation"` on the Mini
  must show exactly one pid, the one in `status.json`.
- **`mpdecimate` as a "is the picture frozen" test.** It kept 7 of 14,507
  frames of a real, still room, because a still room with sensor noise is
  below its threshold. Look at frames instead.

## The two questions, answered by measurement

- **Which phone is his: both.** `192.168.1.162` is `Chriss-iPhone.local`
  (MAC `c6:49:ff:d6:f2:01`) and `192.168.1.218` is `Chriss-iPhone-Air.local`
  (MAC `52:6c:5b:4b:bc:01`). Both MACs are in `GUARD_HOME_DEVICES` on the
  Mini's `.env`. `192.168.1.174` is someone else's iPhone. **The question
  left for Chris:** does he carry both? A phone that stays home keeps the
  guard thinking he is home, and alerts never fire. `home_because` in
  `status.json` names which device answered, so the log will show it.
- **Where the TV sits in the frame: it does not.** The camera sees the
  chair, the closet, the dresser and the edge of the bed, with something
  pink close to the lens on the left. `GUARD_IGNORE` stays empty. If the
  camera moves, pull `var/cam/snap.jpg` and look before an empty apartment
  sends alerts all afternoon.

## Next steps

1. **Put BurseStage back**, with Chris's say so.
2. **Push when Chris asks.** Six commits are waiting. The Mini already runs
   all of it by `scp`, so the push changes nothing in the room.
3. **Watch the first day of alerts.** `status.json` carries `last_alert`
   and `alerts_this_hour`; `guard.log` has the reason for each one. A
   false alert means the presence guess failed (a phone dropped off WiFi
   for ten minutes), and `AWAY_AFTER_MIN` is the knob.
4. **Optional:** the stats line in `guard.log` is `\r` separated, so the
   log is one enormous line a day. `tr "\r" "\n" < guard.log` reads it.

## How to verify

```
.venv/bin/python -m unittest discover -s tests -t .        # 1750, ~2 min
ssh mac-mini "cat ~/apps/homectl/var/cam/status.json"      # the eye's report
ssh mac-mini "pgrep -fl 'ffmpeg.*avfoundation'"            # exactly one pid
ssh mac-mini "cd ~/apps/homectl/var/cam/clips && /opt/homebrew/bin/ffprobe -v error -select_streams v -show_entries stream=avg_frame_rate,duration -of flat \$(ls *.mp4 | tail -2 | head -1)"
```

`status.json` is the answer to every question about the camera: `recording`,
`home_because`, `brightness`, `motion_score`, the clip count and the
gigabytes on disk. Read it. Do not reason about what the camera ought to be
doing, and do not tell Chris a thing is recording because ffmpeg is alive.

`touch var/cam/off` stops recording outright, and that is the switch to
reach for if the answer to "is the camera on" ever has to be no.

---

# Handoff: Jarvis's next shape

Updated 2026-09-02. Superseded by the camera handoff above, and retained
because none of it is finished. The completed learning-loop handoff is
retained below for historical context.

## Goal

Build the staged product described in [spec.md](spec.md): exceptional screen
presentation and highlighting, deeper companion context, two-way texting,
an enriched personal queue, curiosity and boredom behavior, a sandboxed Toy
Forge, and delegated outbound calling with a text report.

Builder Jarvis is already built and is not part of this project. Browser
navigation is being implemented concurrently and is an integration dependency,
not work for this agent.

## Current progress

- [spec.md](spec.md) is the approved product and technical scope, including
  stories, acceptance criteria, release proofs, non-goals, and deferred
  external-provider decisions.
- [NEXT_SHAPE_HARNESS.md](NEXT_SHAPE_HARNESS.md) is the execution contract for Claude: source order,
  story loop, safety rules, verification ladder, permission checkpoints,
  browser coordination, and completion gates.
- No product code was changed for this roadmap.
- The current checkout was already dirty with parallel browser work when these
  documents were written. `git status` must be read before any implementation.

## What worked

- Treating the stage as Jarvis's visual faculty, rather than adding more
  dashboard screens.
- Treating highlighting as semantic state that speech and every renderer can
  share.
- Extending the existing journal, context layer, stage, Messages watcher, and
  TV queue instead of designing replacements.
- Keeping the Curiosity Scout above the browser adapter: the browser owns
  navigation; Jarvis owns selection, memory, presentation, and taste.
- Making external side effects fake-first, exact-action permissioned,
  idempotent, and independently observed.

## What did not work, and should not be repeated

- A greenfield roadmap incorrectly treated Builder Jarvis and the TV queue as
  missing. Both exist; read [design/CONTEXT.md](design/CONTEXT.md).
- The referenced video pulled the scope toward calendar, email, CRM, invoices,
  Drive, model switching, and broad SaaS integrations. Chris explicitly
  excluded those. Only texting and delegated calling were deliberately kept.
- Folding browser implementation into this plan would collide with active
  work and duplicate a separate product. Use [design/BROWSER.md](design/BROWSER.md)
  only to honor its adapter boundary.
- Do not test external communication by actually sending or dialing. The real
  provider and first live journey are permission checkpoints.

## Next steps

1. Read `CLAUDE.md`, `NEXT_SHAPE_HARNESS.md`, and `spec.md` in that order.
2. Inspect the branch, worktrees, dirty files, and recent commits. Do not touch,
   stash, reset, stage, or commit the browser agent's work.
3. Use a separate worktree/branch or wait for the browser changes to land.
4. Establish the development-profile baseline with targeted tests and the full
   unit suite.
5. Start with the first unblocked Stage 0 story. State the observable pass
   condition before editing and follow the story loop in
   `NEXT_SHAPE_HARNESS.md`.
6. Stop at the first provider, credential, live-message, live-call, room, or
   deployment permission checkpoint and ask Chris.

## Previous handoff retained for history

---

# Handoff: the learning loop, night shift

Updated 2026-09-01, replacing the backend-sprint handoff (that work deployed
on 2026-08-31). This is the task list for the overnight loop on the
`lessons` branch. Read [LEARNING.md](LEARNING.md) first; it is the design
this list builds, and its build order is the source of truth if the two
ever disagree.

## Hard rules for the night

- **Ring 0 only.** `JARVIS_PROFILE=dev`, the simulated room. Never `--real`,
  never `talk real`, nothing on the Mini, no audio out, no live sessions.
- **Commit on `lessons`, never push.** A push is a deploy into the bedroom
  Chris is asleep in. No exceptions, including "just docs".
- **`git add` explicit files only.** The worktree carries an untracked
  `.venv` symlink (the venv is borrowed from the main checkout); `-A` or
  `.` would stage it.
- **The suite gates every commit.** `.venv/bin/python -m unittest discover
  -s tests -t .` green, every time. `tools/panel_e2e.py` when a change
  touches the panel or stage paths (it needs the dev server up).
- **One step, one story commit,** with its test. Blocked twice on the same
  step: write the blocker here, move to the next step.
- **Do not touch:** `tools/exam.py`, existing tests (adding is fine),
  `launchd/`, `BurseStage/` signing, anything under `var/` in the main
  checkout.

## The night's steps, in order

1. **Report-only distill step.** `journal.distill` gains a lessons pass:
   feed `lessons.evidence(day)` and `lessons.catalog()` to the brain, parse
   `name: line` proposals, `lessons.observe()` each, honor retirements.
   Brain down = skip quietly. A `## Lessons` section lands in the journal.
   `LESSONS_INJECT` is read nowhere yet. Tests mock `ambient.brain`.
2. **Injection behind the flag.** `tools_here()` maps through
   `lessons.inject_all()` and the live system prompt gains
   `lessons.phrasebook()`, both only when `LESSONS_INJECT=1` in config ENV.
   Tests prove both states, and that TOOLS the module global never mutates.
3. **Dated log archives.** `convo._append` rotates into
   `var/archive/conversation-<stamp>.jsonl` instead of overwriting one
   `.jsonl.1`. Learning needs history older than 8 MB.
4. **The fast lane writes a turn.** The `ears.py` fast path (`fast_home`)
   dispatches without a convo row, so the quickest actions are invisible
   to learning. Minimal, tested; this file runs the Mini's ear, so smallest
   possible diff.
5. **Outcome grading v1.** `lights.set_light` reads back the one light it
   set (the sim answers in dev) and returns `observed` beside `applied`,
   so the turn row carries what the room did, not what the API said.
   Deepest shared thing: both doors already call `lights.set_light`.
6. **Stretch: fixer scaffolding.** `tools/fixer.py` mechanical guards only:
   numstat checks (no deletions under tests/, scorer files untouched),
   diff cap, forbidden paths, review-branch naming. No headless sessions
   run tonight; guards get unit tests.

## Found live during the night, 09:03

The ~midnight push restarted the Mini's daemons, which un-muted the room
while Chris slept. At 02:15 a live session answered his "Good night" with
"Lights and TV are off" and ran **zero tools** (`tools: []`, flag
`interrupted`, t=1788246925 in the Mini's log): the claim without the act,
in the wild. Gated on request: lights off (read back), TV off + locked,
`power.json` off (by "claude: chris sleeping"); Chris re-enables from the
phone panel. Two fixes this suggests: a said-off-but-ran-nothing turn is
exactly the mismatch evidence rung 1 now records, and an interrupted
good-night should still finish its tool calls.

## Morning report, 2026-09-01

All six steps landed, stretch included, one commit each with its test.
Nothing blocked. Rebased onto main at `78dfa4b` (the silent-run session's
8 commits) with no conflicts; the merged suite is 791 green. Nothing was
pushed.

Review first, in this order:

1. `git log --oneline main..lessons` — eleven story commits.
2. [LEARNING.md](LEARNING.md) build order — steps 1-3 struck, 4 half done
   (lights read-back in; music and TV still open).
3. The 09:03 section above — the un-mute, the claim-without-act turn, and
   the gates now holding your room. Flip Jarvis back on from the phone
   panel when you are up.
4. Decide the merge: fold `lessons` onto main when you are happy, then a
   push deploys it. `LESSONS_INJECT` stays off either way until you have
   read a week of `## Lessons` sections in the journal.

## State when the night started

`lessons` branch at `c915adf`, 711 tests green. LEARNING.md reconciled with
the Codex review (record broadly, promote narrowly; evidence grades;
promotion by evidence; fixer on review branches). `homectl/lessons.py`
built and tested: observe/retire/lines/catalog, inject/inject_all,
phrasebook, evidence with corrections. Nothing wired into the room yet.

# Handoff: the next shape, Stage 0

Started 2026-09-02 on branch `claude/stage-0-story-loop-b0167e` (worktree
`.claude/worktrees/stage-0-story-loop-b0167e`). The contract is
`NEXT_SHAPE_HARNESS.md`, the scope is `spec.md`. Both still live uncommitted
in the main checkout beside the browser agent's dirty files, so this branch
does not carry them yet.

## Rules that held this session

- `JARVIS_PROFILE=dev` only. Nothing pushed, nothing on the Mini, no TV.
- The browser agent's dirty paths in main (`server.py`, `homectl/live.py`,
  `homectl/browse.py`, `mcp_server.py`, `homectl/pilot/`, the Swift panel
  files, `ui/src/bridge.js`, `web/os.html`, `tools/panel_e2e.py`) are not
  edited here. Stage 0 stays in new modules and new tests.
- `git add` explicit files only. The worktree carries an untracked `.venv`
  symlink to the main checkout's venv.

## Story log

### CORE-01: a background job survives a server restart and can be queried

Selected 2026-09-02. Observable promise: a job Jarvis started before the
server died is still there, with the same id, state and progress, when the
server comes back and is asked what is running. A job whose deadline passed
while nobody was watching does not read as `running`; it reads as `failed`
with the reason `deadline`.

- Seam: none exists. The nearest conventions are `initiative.log` (an
  append-only JSONL in `var/`) and `timers.py` (state that outlives the
  daemon). `homectl/jobs.py` is new and follows both.
- Files: `homectl/jobs.py`, `tests/test_a_job_survives_a_restart.py`.
- Waiting: the read-only `/jobs` HTTP route for the phone panel needs
  `server.py`, which the browser agent holds dirty. The domain function is
  the door for now; the route is one lambda once that work lands.
- Side effects: none. No transport, no room.

Landed 2026-09-02. `homectl/jobs.py` is an append-only JSONL ledger
(`var/jobs.jsonl`) with the shared event envelope (`event_id`, `job_id`,
`event`, `at`, `seq`, `payload`), a transition table, deadline expiry by a
real `failed` event, event_id replay as a no-op, and a bounded rewrite.
`jobs.apply` is the one function every door goes through; `get`,
`list_jobs` and `active` are the reads.

Observed: process A wrote a scout job (started, progress 2 of 3) and a call
job with a one-second deadline. Process B, a fresh interpreter, read the
scout job `running` with the same id and progress, and the call job
`failed` with reason `deadline`, matching the last line of the ledger file.

Proof: `tests/test_a_job_survives_a_restart.py` (17 tests, every allowed and
refused transition), neighbours `test_initiative` and
`test_the_log_keeps_its_history` green, full suite green (see commit).

Not done here: the `spec.md` checkbox. That file is untracked in the main
checkout, so this branch cannot tick it; tick CORE-01 when the spec lands.
The `/jobs` route still waits on `server.py`.

Next: CORE-02, replaying the same completion event does not send or store a
result twice. The ledger side is already idempotent by `event_id`; the story
needs the result-delivery side (a fake outbox) and its proof.

### CORE-02: replaying the same completion event does not send or store a result twice

Selected 2026-09-02. Observable promise: when a job finishes, Chris gets one
written result. If the finish arrives twice (a worker retried, a process
restarted and replayed its last step, a webhook delivered again), he still
gets one message and the ledger holds one result.

- Seam: `jobs.apply` already treats a repeated `event_id` as a no-op. The
  missing half is delivery. `initiative.notice` at rung 3 "hands back" text
  to Burse because homectl has no message transport of its own; the real
  transport is deferred decision 1 in `spec.md`. So the story adds the
  transport-independent outbox with a fake transport, and one function that
  finishes a job and reports it, which every door will call.
- Files: `homectl/messaging.py` (outbox, fake transport, dev-mode refusal
  of real transports), `homectl/results.py` (finish and report),
  `tests/test_a_result_is_sent_once.py`.
- Side effects: none. The fake transport is the only one that can load in
  dev, and there is no real one to load.

Landed 2026-09-02. `homectl/messaging.py` is the outbox (`var/outbox.jsonl`,
append-only, keyed by idempotency key, states sending/sent/delivered/failed/
uncertain) with `FakeTransport` (modes ok, fail, timeout, uncertain) and a
`transport()` loader that gives dev the fake only and refuses any real name.
`REAL_TRANSPORTS` is empty on purpose: deferred decision 1. `homectl/results.py`
has `finish(job_id, result, error, event_id)`, the one door for "this job
ended", which writes the ledger then the outbox under one key.

Observed: process A finished job `msg-42` and the fake transport sent one
message with receipt `fake-1`. Process B, a fresh interpreter, replayed the
same finish: `replayed=True`, the same record came back, B's transport sent
nothing, the outbox holds one record and the ledger one completed event.

Proof: `tests/test_a_result_is_sent_once.py` (15 tests: replay, fresh event
on a finished job, crash between ledger and outbox, fail/timeout/uncertain,
explicit retry, restart, envelope, dev-mode refusal). Full suite green.

Not done: quiet hours and the proactive ceiling on job results belong to
TXT-01/TXT-02; nothing reads `initiative.ceiling()` here yet. No door calls
`results.finish` yet because no job kind exists; the first one arrives with
Stage 3 or 4.

Next: CORE-03, "stop" reaches the active job without waiting on a model.

### CORE-03: "stop" reaches the active job without waiting on a model

Selected 2026-09-03. Observable promise: Chris says "stop" while a job is
running; the job ends as `cancelled` by him within a second, its worker
thread lets go at once, and no model was asked anything on the way.

- Seam: the fast lanes. `server._fast_intent` already stops the light show,
  the music and a running scroll with regexes and no model; the ear's
  `END_WORDS` end a conversation the same way. A job needs the same door.
- Files: `homectl/jobs.py` gains `stop()` (cancel every live job by a
  ledger write, wake every in-process worker) and the worker contract
  (`watch`, `should_stop`); `homectl/voice_intents.py` gains
  `is_stop_command`, the regex the lane will use;
  `tests/test_stop_reaches_the_job.py`.
- Waiting: the one line in `server._fast_intent` that calls `jobs.stop()`
  needs `server.py`, which the browser agent holds dirty. The ear's
  `_fast_dispatch` posts to a server route for the same reason.
- Side effects: none.

Landed 2026-09-03. `jobs.stop(by, job_id=None)` cancels every live job (or
the one named) by a ledger write and sets the in-process signal from
`jobs.watch(job_id)`; `jobs.should_stop(job_id)` is the cheap cross-process
read a worker makes between steps. Completion, failure and the deadline
sweep free watchers too. `voice_intents.is_stop_command` is the
whole-utterance regex for a bare "stop"/"cancel that"/"stop the search",
and it leaves "stop the music", "stop talking", "stop scrolling" and "stop
following the screen" to the lanes that already own them.

Observed: process A polled its job every 100 ms; process B heard "Jarvis,
stop.", recognised it as a stop command, and `jobs.stop` returned in under
a millisecond; A let go on its next poll with state `cancelled`, by chris.
No model was reachable in the test (brain patched to raise).

Proof: `tests/test_stop_reaches_the_job.py` (10 tests). Full suite green.

Still waiting: the one line in `server._fast_intent` that calls
`jobs.stop(by="chris")` when `is_stop_command` matches and `jobs.active()`
is not empty. Until then a spoken stop reaches the music and the light show
but not a job, because no job kind exists yet either.

Next: CORE-04, an approval is valid only for the exact action shown to Chris.

### CORE-04: an approval is valid only for the exact action shown to Chris

Selected 2026-09-03. Observable promise: Chris says yes to one exact thing
(this recipient, this body; this number, this plan). That yes lets exactly
that action through, once, for a short while. Anything else, a changed
word, a different recipient, a second attempt, a yes from someone else, or
a yes that has gone stale, comes back as "confirm" again, and the model
never gets to decide otherwise.

- Seam: the browser agent's `homectl/pilot/policy.py` (uncommitted in main)
  owns browser click tiers, the yes words and the buy caps. Nothing owns a
  fingerprinted, expiring, single-use approval that every capability can
  share, which is what spec.md's "permission decision" is. `homectl/
  permissions.py` is that, and the pilot's ceremony can hand its yes to it
  later through the adapter. `tvqueue.clear(confirm=True)` keeps its shape.
- Files: `homectl/permissions.py`, `tests/test_a_yes_is_for_one_action.py`.
- Side effects: none.

Landed 2026-09-03. `homectl/permissions.py`: `POLICY` (allow/confirm/deny
per capability, unknown is deny), `fingerprint(capability, action)` (sha256
of the canonical action, key order does not matter, one character does),
`decide` (read only), `use` (the decision at the moment of acting; an allow
that rests on a yes consumes it), `approve` (Chris only, TTL 120 s default,
600 s cap; anyone else is refused and the refusal recorded), `revoke`,
`pending`. Record in `var/approvals.jsonl`, append-only, bounded, and a
rewrite never drops a live yes.

Observed: process A asked about a text to another number, got `confirm`
with the exact recipient and body to show, and recorded Chris's yes for it.
Process B used it once (`allow`), then got `confirm` for the same action
("the yes was already used"), for a one-character change in the body, and
for another recipient. The file reads approved, used, decided x4.

Proof: `tests/test_a_yes_is_for_one_action.py` (17 tests). Full suite green.

Integration note for the browser agent: the pilot's ceremony keeps its yes
words and buy caps; when it lands, the order read from the review page is
the `action`, `approve` takes the yes, `use` guards the click.

## Stage 0 gate, 2026-09-03

Four stories, four commits, each with its test. Full suite 1400 green
(baseline was 1341). `QA.md` section 16 holds the human checks.

A connected journey across three interpreters (the daemon "dying" between
them): Chris asks for a text to Megan, gets `confirm` with the exact body,
says yes; a text job and a scout job start; after the restart both read
`running`; "Jarvis, stop the search." is a stop command and cancels the
scout only; the text's yes is used once and the job finishes with one
outbox message, receipt `fake-1`; after the second restart the replayed
finish sends nothing, the same text needs a new yes, and the ledger reads
scout cancelled by chris, text completed.

Open, and why:

- **Read-only status endpoints** (`/jobs`, `/jobs/<id>`, `/outbox`,
  `/approvals/pending`) and the fast-lane line for "stop" wait on
  `server.py`, which the browser agent holds dirty. Each is one lambda in
  the route table once that work lands. Until then the phone panel cannot
  see a job, so QA section 16 cannot be run.
- **Fake calling transport**: not built. No Stage 0 story uses it and the
  call state machine is Stage 6; building it now would be infrastructure
  with no accepted story, which the harness forbids. It ships with CALL-01.
- **`spec.md` checkboxes**: `spec.md` and `NEXT_SHAPE_HARNESS.md` are
  untracked in the main checkout, so this branch does not carry them and
  cannot tick CORE-01 to CORE-04. Tick them when the spec is committed.

Next: Stage 1 starts with VIS-01, "put that on screen" selects a layout and
keeps the prior screen in history. Its seam is `homectl/stage.py` and the
display tool, both clean here. Read `design/PRESENCE.md` and the stage
section of `ARCHITECTURE.md` first. Stage 0's endpoints and the stop lane
are the first things to wire once `server.py` is free.
