# Jarvis TV OS

Both rooms share `apps.json` and the same public entry point. The bedroom
uses the home screen and remote in this folder; the P3 uses
`livingroom/public/`, with its animated ambient scenes and wallpaper gallery.
Each remote has a Bedroom / Living room selector at
`https://jarvis.leveragedxlabs.com`. Pick an app on the home screen, and it
fills that room's TV and plays there. The phone is the remote.
Chris chose this on 2026-09-30: everything plays inside Jarvis. For a Fire TV
app on the bedroom TV, use the Fire TV's own remote.

The look comes from the design handoff `design_handoff_livingroom` (Living
Room TV, Phone Remote, Standby), built on the phone-v2 colours.

## What is in this folder

- `apps.json`: the one list of apps (26 services), with each tile's colours. Both rooms read it.
- `home.html`: the TV. It has three screens: the home screen, the lights screen and More services. The living room also has a screensaver.
- `remote.html`: the phone remote, with three tabs: Remote, Apps and Room.
- `os.js`, `os.css`: the code and style for both pages.
- `fonts/`: Geist, stored here so the P3 needs no internet to show it.

## The TV screens

- **Home:** the clock, the weather and the room on the left. Nine apps on the right, with More services above them.
- **Lights** (living room): a row of looks (Movie, Hangout, Chill and the rest), then one card for each light, with a big brightness number, a slider and five colours. The IKEA lamp is a plug, so it only switches.
- **More services:** the other 17 apps, in three groups.
- **Screensaver** (living room only): after 5 minutes with no remote press, three moving pictures take turns, with the clock and the weather. These are flowing light, aurora and night sky, and they change every 3 minutes. Any key or pointer wakes it.

The TV is drawn at 1920×1080 and scaled to fit, so it looks the same on a 4K
panel and inside the bedroom's browser window. The arrow keys move to the
nearest thing in that direction, and the remote's pointer highlights whatever
it rests on.

## The phone remote

- **Remote:** one pad for two jobs. On Pointer, slide to move, tap to click, two fingers to scroll, and hold to right-click (living room). On Arrows, swipe for arrow keys and tap for Select.
- **Below the pad:** Back, Home, Play/pause and volume. Back presses Escape when the page has nothing to go back to.
- **The field at the bottom:** opens a typing sheet. "Type on the TV" sends text to the box picked on the TV. "Ask Jarvis" takes "Open Hulu", "find jazz on YouTube" or "lights off".
- **Apps:** nine app buttons, with the app now playing outlined in coral. The other services fold out below.
- **Room** (living room): the looks, All on, All off, and each light's switch, slider and colours. A look sets every light at once; the one the room is in is lit.
- **Settings:** tap the device name (P3 or Mini) for Full screen, Screensaver, pointer speed, Reconnect and Unpair.

The pages never ask which room they are in. Each server fills in where its
API lives, the room name, whether the phone pairs with a code, and the
bedroom's token. Each room's status lists what it can do, and the remote
hides every button the room does not have.

## The two rooms

| | Living room | Bedroom |
|---|---|---|
| Server | `livingroom/server.mjs` on the Windows P3 | `server.py` on the Mini |
| Where apps play | Edge, full screen | The Jarvis screen's own browser, edge to edge |
| Phone remote | `http://<P3>:18140/remote`, six-digit pairing code | Jarvis app, Screen tab, Remote button (or `/remote`) |
| Copy protection | Edge supports Widevine and PlayReady | Apple FairPlay only (Hulu was tested and plays) |
| Left side of home | The living room lights | Continue: the last apps opened |
| Weather | Open-Meteo, straight from the P3 | The room's own forecast (`homectl/weather.py`) |

## How the bedroom behaves

- **The launcher is the whole screen.** Since 2026-09-30 the Jarvis screen app opens `/stage`, and `/stage` is `home.html` plus `bridge.js`. The old stage (the circle, answers and drawings, `web/os.html`) is gone from the TV. `/tv` and `/os` still serve it for other uses.
- **`bridge.js` is the link to the app.** It opens and closes the app panel when the room says so, and it passes on every command for the panel. It also takes the remote's presses while no app is open (`tvos_key`, `tvos_point`, `tvos_click`, `tvos_standby`).
- **Opening an app** fills the whole screen with no bar, corners or shadow, and keeps it for up to 3 hours. You pressed it, so the TV switches to the Mini.
- **Home** closes the app and shows the launcher.
- **A locked TV** never gets the whole screen. Apps open at half size. The lock is off since Megan moved out.
- **The highlight follows a class, not the browser's focus style.** WebKit only draws `:focus` while its window has the keyboard, and the bedroom's panel often doesn't. For the same reason the ring has no animation: a hidden window pauses it.
- **A push that touches `tvos/` reloads the screen app.** The deploy hook restarts it, so the TV shows the new launcher.

## Not built yet

- **Logos:** the tiles show each service's name in its brand colours. Add a `logo` path in `apps.json` and the tile uses the image instead.
- **Two screensavers need images:** Landscape (Bing) and Futuristic (Wallhaven) need the wallpaper pool, which lives on the Mini. Now Playing needs Spotify. The P3 has neither, so only the three drawn screensavers ship.

The bedroom's checks live in `homectl/tvos.py`, with tests in
`tests/test_the_tv_os_remote.py`. The living room's are in `livingroom/test/`.
