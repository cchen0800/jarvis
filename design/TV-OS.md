# The TV OS: what it is, what was wrong, what gets built

Written 2026-10-01 night, before the build. Updated as each piece lands
(see "Status" at the bottom). Plain words on purpose: a reader who has never
opened this repo should follow it.

## What Jarvis is now

Two TVs, two phone remotes, one app. The bedroom TV is driven by the Mac
Mini (the `tvos/` pages inside the `BurseStage` app). The living room TV is
driven by a Windows PC called the P3 (`livingroom/`). Both read one list of
apps (`tvos/apps.json`). You pick an app on the TV or on your phone, it
fills the screen and plays there. Chris chose this on 2026-09-30 and dropped
the spoken assistant on 2026-10-01.

## Why the bedroom pointer lags

Each pointer move on the phone took this road to the bedroom screen:

1. Phone sends the move to the Mini (one HTTP request, through the public door).
2. The server waits 100 ms on a timer so it can merge moves.
3. It wraps the move as an "act" (a one-off event, like a scroll).
4. The BurseStage app learns about it on its next long poll.
5. The app hands the whole state to the launcher page.
6. The page sends the act back to the app as a message.
7. The app runs a script inside the Netflix page that draws a dot.

Steps 2 to 7 add 100 to 200 ms per frame, and the dot is only a drawing:
nothing on the page knows the mouse is there, so menus and buttons that
light up on hover do nothing. The living room has none of this. The P3
moves the real mouse in the browser directly (one hop), so hover works and
it feels instant.

**The fix:** the pointer becomes part of the screen state (where it is
now), not an event. The server keeps only the latest position, so a slow
screen never replays old moves. The app reads that position itself and
draws a native dot above the page, and sends a real mouse move into the
page so hover works. No timer, no detour through the page, no script
inside the streaming site. A click goes straight in too: the 250 ms
"finger" pause and the double check (built for the AI, which cannot see
the screen) are skipped when a person is holding the remote.

## What gets built tonight, in order

1. **Pointer.** As above. Server (`homectl/stage.py`, `server.py`,
   `homectl/tvos.py`), page (`tvos/bridge.js`) and app (Swift).
2. **Lights on the bedroom TV and remote.** The living room already has a
   Lights screen, a lights list on the home screen and a Room tab on the
   phone. The bedroom now gets the same, from the Mini's own light code.
3. **Resume where you left off.** "Continue" opens the page you were on
   (the show, not the app's front door). Both rooms. The remote only ever
   names an app; the saved page comes from the TV's own record.
4. **Search inside apps.** "Find Severance on Netflix" opens Netflix's own
   search for that word. Works for every app that has a search page. Both
   rooms, typed into "Ask Jarvis".
5. **Rewind and forward 10 s** on the remote, beside Play / pause. Both rooms.
6. **TV power, input and a sleep timer** on the bedroom remote's settings
   sheet. The Fire TV takes these over ADB; nothing moves the TV's input
   unless a person presses it. The living room TV cannot be controlled, so
   these buttons stay hidden there.
7. **Pointer acceleration** on the phone pad: slow for precision, fast
   when you flick, like a trackpad.
8. **More apps:** Spotify, Apple Music, Twitch, PBS.

## Rules kept

- The TV input is Chris's. A press in the app counts as him asking.
- A remote names an app id, never a web address.
- Nothing here changes how the screens look. New buttons use the styles
  that are already there.
- A push is a deploy, so nothing is pushed without Chris's word.
- The P3 copy of `livingroom/` is updated by hand; see the handoff.

## Status (2026-10-01, 09:10)

All eight pieces are built, tested and committed. Chris said "push it" at
09:03 and `edb94a5` is live on the Mini: the hook rebuilt the stage app and
restarted homectl, the ear, the watcher and the stage. The hook had first
refused (the Mini held a hand-copied version of the logos commit); those
files were saved to `~/apps/homectl-handcopy-logos-20261001.patch` on the
Mini, discarded, and the hook run by hand.

What was checked, and how:

- **Pointer lag:** measured on this laptop with the real server code and
  the rebuilt stage app. The dot lands 1 to 4 ms after the server has the
  position (it was 100 to 200 ms). A click answers in 6 ms (it was a peek,
  a quarter second, and a second peek). The native dot was photographed
  over the launcher and over YouTube.
- **Lights, Continue, TV sheet, sleep, Room tab:** driven in the browser
  pane against a scratch room (fake lights and TV). Screens matched the
  design: same tiles, same keys, only more of them.
- **Ask Jarvis:** "find severance on netflix" opened Netflix's search,
  "lights off" turned the room off, "movie" put on the Movie look,
  "search hulu for the bear" opened Hulu's search.
- **Tests:** 36 TV OS tests and 18 light-sync tests pass; the living room's
  11 node tests pass, including the one that drives a real headless Chrome.
  The whole Python suite has the same 3 failures as untouched main (the
  wake test and two date-bound doodle tests).

What is left for Chris:

1. Done: pushed and deployed at 09:03.
2. Done at 15:10: `livingroom/` from `origin/main` (00f3f57, which also
   holds the light-sync helper) and `apps.json` copied to the P3, the server
   restarted in the TV's session; it serves 30 apps and Edge kept the TV
   page. The old folder is `C:\Users\Public\JarvisLivingRoom.before-tvos-20261001`.
3. Try the search pages listed under "Not built yet" in `tvos/README.md`
   on a real TV; fix any template that lands on a front door.

**Added later the same day (Chris: "update the entire website to be the
new remote"):** `jarvis.leveragedxlabs.com` now opens on this remote. The
bare address is the bedroom remote; the picker's Living room is the same
page talking to the P3 through the gateway. The old panel stays at `/app`,
the P3's own page at `/living-room/`, and a guest at the bare address still
lands on his lights page. Live on the Mini as `03bf589` since 15:27, checked
there with the proxy headers for an owner, a guest and nobody.

Ideas not built, in the order they would matter:

- **Pick the nine apps on the home screen** from the phone (a favourites
  list in `var/`). Fire TV lets you reorder; this one is fixed.
- **A sleep timer and TV power for the living room.** The P3 can put its
  own display to sleep (`SC_MONITORPOWER`); the TV itself is IR only.
- **Jarvis's own apps as tiles:** 2048, the weather page, the camera for
  the living room TV. All exist as pages already.
  (Since 2026-10-07 the living room has five games of its own, opened
  from the phone and not from a tile: `design/GAMES.md`.)
- **A quick menu on the TV** on a long press of Home, once the panel can
  show the launcher's overlay above an app.
