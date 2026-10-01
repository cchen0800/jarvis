# Jarvis TV OS

Both rooms share `apps.json`, and **the public site is the remote**: since
2026-10-01 `https://jarvis.leveragedxlabs.com` opens straight onto the phone
remote in this folder, with a Bedroom / Living room picker at the top. The
living room is the same page pointed at the Mini's gateway to the P3
(`/remote?room=livingroom`); the P3's own page, with its ambient scenes and
wallpaper gallery, is still at `/living-room/`. The old phone panel keeps
`/app` for what the remote does not do yet (the camera, settings, money).
Pick an app on the home screen, and it fills that room's TV and plays there.
Chris chose this on 2026-09-30: everything plays inside Jarvis. For a Fire TV
app on the bedroom TV, use the Fire TV's own remote.

The look comes from the design handoff `design_handoff_livingroom` (Living
Room TV, Phone Remote, Standby), built on the phone-v2 colours.

## What is in this folder

- `apps.json`: the one list of apps (30 services), with each tile's colours and, where the app has one, its search page (`search`, with `{q}` for the words). Both rooms read it.
- `home.html`: the TV. It has three screens: the home screen, the lights screen and More services. Both rooms have a screensaver.
- `remote.html`: the phone remote, with three tabs: Remote, Apps and Room, and a TV sheet behind the device name.
- `os.js`, `os.css`: the code and style for both pages.
- `fonts/`: Geist, stored here so the P3 needs no internet to show it.

## The TV screens

- **Home:** the clock, the weather and the room on the left: the room's lights, then Continue (the last apps, with the page each was left on). Nine apps on the right, with More services above them.
- **Lights** (both rooms since 2026-10-01): a row of looks, then one card for each light, with a big brightness number, a slider and five colours. The bedroom's three lights are named the way Chris says them (Lamp, Light bars, TV backlight). The living room's IKEA lamp is a plug, so it only switches.
- **More services:** the other 21 apps, in four groups: more movies and shows, free, live TV and sports, music.
- **Screensaver:** after 5 minutes with no remote press, the screen goes black and one coloured orb wanders over it. The strip behind the TV uses the orb as its light (see Light sync). A room without light sync, or an orb that does not start in 5 seconds, gets three moving pictures instead, with the clock and the weather: flowing light, aurora and night sky, changing every 3 minutes. Any key or pointer wakes it.

The TV is drawn at 1920×1080 and scaled to fit, so it looks the same on a 4K
panel and inside the bedroom's browser window. The arrow keys move to the
nearest thing in that direction, and the remote's pointer highlights whatever
it rests on.

## The phone remote

- **Remote:** one pad for two jobs. On Pointer, slide to move, tap to click, two fingers to scroll, and hold to right-click (living room). The pad has a trackpad's gain: slow for precision, further when you flick. On Arrows, swipe for arrow keys and tap for Select.
- **Below the pad:** Back and Home, then rewind 10 s, Play / pause and forward 10 s, then volume. Back presses Escape when the page has nothing to go back to.
- **The field at the bottom:** opens a typing sheet. "Type on the TV" sends text to the box picked on the TV. "Ask Jarvis" takes "Open Hulu", "find Severance on Netflix" (any app with a search page), "search Hulu for the bear", or the lights: "lights off", "lamp 30%", "movie".
- **Apps:** nine app buttons, with the app now playing outlined in coral. The other services fold out below.
- **Room:** the looks, All on, All off, and each light's switch, slider and colours. A look sets every light at once; the one the room is in is lit.
- **The TV sheet:** tap the device name (P3 or Mini). In the bedroom: TV on, TV off, the input (Mini, HDMI 1, HDMI 3) and a sleep timer (off, 30, 60, 90 minutes: the app closes and the TV goes dark). Both rooms: Full screen, Screensaver, pointer speed, Reconnect; Light sync and Unpair where the room has them.

The pages never ask which room they are in. Each server fills in where its
API lives, the room name, whether the phone pairs with a code, and the
bedroom's token. Each room's status lists what it can do, and the remote
hides every button the room does not have.

## The two rooms

| | Living room | Bedroom |
|---|---|---|
| Server | `livingroom/server.mjs` on the Windows P3 | `server.py` on the Mini |
| Where apps play | Edge, full screen | The Jarvis screen's own browser, edge to edge |
| Phone remote | `jarvis.leveragedxlabs.com` → Living room (through the gateway), or `http://<P3>:18140/remote` on the wifi with a six-digit code | `jarvis.leveragedxlabs.com` (or `/remote` on the wifi with the token) |
| Copy protection | Edge supports Widevine and PlayReady | Apple FairPlay only (Hulu was tested and plays) |
| Left side of home | The living room lights | The bedroom lights, then Continue |
| Weather | Open-Meteo, straight from the P3 | The room's own forecast (`homectl/weather.py`) |

## How the bedroom behaves

- **The launcher is the whole screen.** Since 2026-09-30 the Jarvis screen app opens `/stage`, and `/stage` is `home.html` plus `bridge.js`. The old stage (the circle, answers and drawings, `web/os.html`) is gone from the TV. `/tv` and `/os` still serve it for other uses.
- **`bridge.js` is the link to the app.** It opens and closes the app panel when the room says so, and it passes on every command for the panel. It also takes the remote's presses while no app is open (`tvos_key`, `tvos_click`, `tvos_standby`), and moves the highlight under the pointer.
- **The pointer is state, not an event** (since 2026-10-01). `stage.point()` keeps only the newest position; the app reads it off its own poll, draws a native dot above everything and sends a real mouse move into the app, so menus that light up under a mouse do. Before, each move was a 100 ms timer, an act, and a script drawn inside the streaming site, and the dot was never a mouse. Measured on the laptop: 1 to 4 ms behind the room, from 100 to 200 ms. A remote click goes straight in too (`direct`): none of the peek, quarter-second finger and gates the model needs, because a person can see the screen.
- **Continue resumes the page an app was left on.** Before an app closes or another opens, the remote notes the page the TV reports (`Recent.place`), only when it is on that app's own site and not the front door. Resume opens it. The phone only ever names an app.
- **Opening an app** fills the whole screen with no bar, corners or shadow, and keeps it for up to 3 hours. You pressed it, so the TV switches to the Mini. TV on, TV off, the input and the sleep timer go to the Fire TV over ADB (`homectl/firetv.py`); a press in the app is a person asking, which is the only thing that may move the input.
- **Home** closes the app and shows the launcher.
- **A locked TV** never gets the whole screen. Apps open at half size. The lock is off since Megan moved out.
- **The highlight follows a class, not the browser's focus style.** WebKit only draws `:focus` while its window has the keyboard, and the bedroom's panel often doesn't. For the same reason the ring has no animation: a hidden window pauses it.
- **A push does not reload the screen app.** The deploy hook restarts the server only, and the TV keeps the old page. After a push that touches `tvos/`, run `launchctl kickstart -k gui/$(id -u)/com.chris.burse-stage` on the Mini, while no app is open on the TV.

## Light sync

An animation on the TV that carries on past the edge of the picture into the
Govee strip behind the TV and the light bars beside it. Start it with
**Light sync** on the phone remote: in the settings sheet in the bedroom, under Ambient in the living room. The left and
right arrows change the effect. Without a press, it changes every 90 seconds.

- **Pulse:** rings of colour start in the middle, cross the screen, light the wall, then reach the bars.
- **Orbit:** two comets chase each other round the frame.
- **Tide:** slow, calm bands of colour drifting outward.
- **Heartbeat:** a double beat that starts in the middle and travels out.
- **Orb:** a black screen with one coloured orb that wanders slowly over it and changes colour every few minutes. The strip segment nearest the orb glows brightest, and the far side of the TV only faintly, so the wall lights up where the orb goes.

**The screensaver is the orb** (since 2026-10-01). Each room's home screen puts the light sync page in a frame (`?saver`) when the TV has been idle, and removes it at the first press. Two seconds later the strip has its old look back. A screensaver starts with nobody pressing anything, so it asks first:

- **Only a strip that is on.** A screensaver never turns a light on in a room. The bedroom server checks (`homectl/strip.py`); the living room TV page names the strips that are on (`?lit=`).
- **Only while the bedroom TV shows the Mini.** Off, or on the Fire TV, is a no, and so is a TV that does not answer. The server asks the TV again every 15 seconds while the orb runs.
- **Never under an app or the night's black screen** in the bedroom.
- **Told no, it waits 30 seconds** before it asks again, so the TV gets one question every 30 seconds, not 30 a second.
- **No stop from the screensaver.** It goes quiet instead, so it cannot end a light sync that a person just opened.

How it works, in one line each:

- **One picture.** `lightsync.js` computes each effect as a colour at a place and a time. The screen draws it, and each strip segment gets the colour at the place where that segment sits, just outside the screen. The two cannot disagree.
- **Where the segments sit** is in `data/strips.json`. It comes from a photo of the calibration pattern: `tools/strip_calibrate.py` paints segment 0 white and the rest red to magenta.
- **The page is the clock.** It posts each frame to `/tvos/api/strip/frame` about 30 times a second. `homectl/strip.py` streams it to the strip over Govee's local "razer" command. Two seconds after the page stops posting, the strips get their old look back.
- **A strip you set yourself during a sync is yours.** It stops taking frames, and it keeps what you chose.
- **Only strips on LAN can animate.** The cloud takes a second for each change. Both TV strips have LAN Control on since 2026-10-01.
- **The living room runs the same page** from `livingroom/lightsync.mjs` on the P3, which sends the same packets. It is a helper of its own, because the P3 runs an older living room UI that is not in this repo.
- **The strips trail the screen.** The TV spends time on its picture before it shows it, and a strip shows its colour almost at once. On 2026-10-01 Chris saw the strips about half a second early. So each strip shows the picture from `lead_s` seconds ago (`data/strips.json`, -0.4 to start). To tune it by eye, open the page with `&lead=-0.5`, or post `{"lead": -0.5}` to `/tvos/api/strip/show`, then write the number that looks right into `lead_s`.
- **`/tvos/lightsync?preview`** shows the picture small, with the strips drawn round it as glows on a wall. Add `&dry` to send nothing. `&mode=pulse` holds one effect.

## Not built yet

- **Search pages not yet checked on a TV:** HBO Max, Disney+, Prime Video, Apple TV, Crunchyroll, Tubi, ESPN, PBS and Apple Music have `search` templates written from memory on 2026-10-01. A wrong one lands on the app's front door, nothing worse. Netflix, YouTube, Hulu, Spotify and Twitch are known good.
- **Logos for Spotify, Apple Music, Twitch and PBS** are drawn wordmarks, not the services' own artwork.
- **The P3 remote's Continue row** still opens the front door; its own page (`livingroom/public/app.js`) does not read `resume` yet. The living room server records and resumes already.
- **Two screensavers need images:** Landscape (Bing) and Futuristic (Wallhaven) need the wallpaper pool, which lives on the Mini. Now Playing needs Spotify. The P3 has neither, so only the three drawn screensavers ship.

The bedroom's checks live in `homectl/tvos.py`, with tests in
`tests/test_the_tv_os_remote.py`. The living room's are in `livingroom/test/`.
