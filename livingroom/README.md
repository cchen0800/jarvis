# Jarvis living room

An Apps first TV launcher and paired phone remote for the Windows P3. Runs
separately from the bedroom Jarvis. No npm dependencies; Node 22+ and Edge or
Chrome are enough. Streaming runs in each provider's real website, with its
own subscriptions, login and browser/DRM requirements. The catalogue includes
26 services; inclusion is not a claim that playback has been verified on the P3.

## Start on the P3

Sign into Windows, turn on the connected TV, and double-click **Start Jarvis.cmd**.
The browser opens full screen with Netflix, Hulu, YouTube, HBO Max, Disney+,
Prime Video, Apple TV, Paramount+ and Peacock, plus more services.

**One public entry point:** open `https://jarvis.leveragedxlabs.com`, sign in
with the existing owner Google account, and pick **Living room** from the room
button at the top. Since 2026-10-01 the Mini serves one phone remote for both
rooms (`web/remote.html` in this repo): the bare address opens it on the
bedroom and `/living-room/` on the living room. No P3 page or
file crosses the public door now, only the P3's API. Switching rooms never
wakes a TV or changes an input. The P3 must be running and reachable from the
Mini. Public access needs no pairing PIN.

The TV also shows its own local remote's address and a six-digit pairing code.
That remote is the P3's older page (`public/remote.html`), for the home wifi.
Connect the phone to the same home network, open that address in Safari or
Chrome, and enter the code. A native phone app is not required. Add the page
to the phone's home screen if desired. Pairing codes last ten minutes; the TV
refreshes them. Paired phones stay signed in for 30 days across restarts.
If the server is restarted, refresh the TV page before using its displayed code.

- **Remote:** one pad with Pointer and Arrows modes. Slide to move the pointer,
  tap to click, hold for right-click, and use two fingers to scroll. The dedicated
  wheel strip on the right scrolls with one finger: drag down to scroll down,
  drag up to scroll up. It springs back on release and never clicks or moves
  the TV pointer. Keyboard arrows/Page Up/Down also work while the strip is
  focused. In Arrows,
  swipe in a direction and tap to select. Back, Home, play/pause and volume sit
  below the pad. The P3 settings sheet has full screen, pointer speed,
  reconnect, ambient scenes and unpair. Website support for arrow navigation varies.
- **Apps:** nine main shortcuts, with 17 more services grouped in expandable
  lists. The TV uses the handoff's clock-and-grid layout with a dedicated
  living-room lights screen and a more-services screen.
- **Room:** individual lights, all on/off, brightness and five colour swatches
  where supported. The IKEA lamp's plug gets only on/off. Lighting remains
  available when the TV browser is disconnected.
- **Typing:** the bottom field opens Type on the TV / Ask Jarvis. Click an
  input on the TV first, then send phone text; Enter is optional. Text clears
  only after acceptance. Phone dictation uses the ordinary phone keyboard.
  “Open HBO Max”, “Go home”, “Pause”, “Find jazz on YouTube”, “Lights off” and
  “Dim lights to 30%” are deterministic commands. This does not connect to the
  bedroom's AI conversation or implement an always-on microphone.

## The intercom and the effects

The intercom in the phone remote's Settings sends a voice message or an
effect to this TV
(see `tvos/README.md`, "The intercom and the effects"). The Mini checks the
request and posts it to `POST /api/fx`, which only the Mini's key or a paired
phone may call. The server runs `tvos/fx.js` in the home page over DevTools,
as a person's press, so Chrome plays the sound with nobody tapping. With an
app in front, it also runs the script inside the app's page to draw there.

**The P3 copy needs `tvos/fx.js` in `public/`,** beside `media.js` and
`feed.js`. It is read on every call, so a copied file works with no restart.
`server.mjs` and `browser.mjs` do need a restart. Until the P3 has them, the
phone says "Living room: the P3 does not have the intercom files yet."

## Standby and live data

The screensaver is the bedroom's too: `tvos/standby.js` and `tvos/standby.css`,
with Widgets, Photos and Clock views (see `tvos/README.md`). The server reads
them from `../tvos/` in the repo; **the P3 copy needs them in `public/`, and
`tvos/fonts/*.woff2` in `public/fonts/`.** The old scene names still work and
each opens a view: Earth and Beyond open Photos with that pool, Outside and
Now Playing open Widgets on that card, Flow and Aurora open Clock.

The **Ambient** button on the P3's local remote opens a scene chooser with
animated previews. On the Mini's remote the scenes are under Settings,
Screensaver, and a wallpaper pick shows that picture as the screensaver. The
TV's Ambient button starts the rotating collection immediately.
Choose Flow, Aurora, Earth, Beyond, Outside or Now Playing to keep that scene,
or **Surprise me** for a collection that rotates every three minutes. Choosing
a scene returns Home and stops any streaming playback, just like Home.
Earth/Beyond need available artwork; Outside needs a forecast; Now Playing
needs current Spotify playback. The phone shows unavailable scenes explicitly.

**Ambient → Browse wallpapers** opens a gallery of up to 32 Bing photographs
and 32 curated Wallhaven artworks from the Mini's existing collection. Newest
additions appear first, with titles and photographer/location credits when
provided. The Mini's existing ambient clock refreshes the pool; the living-room
helper only reads it. Choose an individual picture to pin it, or **Rotate
collection** for a picture change every three minutes. Photos slowly zoom and
crossfade. Ambient has its own full-viewport layer, so photographs fill any
screen shape with `object-fit: cover`; edges crop instead of stretching or
leaving bars. Clock and credits scale to remain within the display. Gallery selection accepts only a known wallpaper ID, never a URL.
Missing source data leaves the local Flow and Aurora scenes available.

The launcher enters ambient after five minutes with no input, only while the
launcher itself is visible and focused. Set **Start when idle** to 2, 5, 10 or
15 minutes, or only manually. This preference is saved on the TV and shared
with paired phones. Small pointer jitter is ignored. Idle ambient never
interrupts a streaming tab. The collection includes landscape, futuristic art, generative
light, aurora, Spotify now playing and the outdoor sky. Missing or failed image
sources and stopped Spotify playback are skipped. The local generative and
aurora scenes work without a network. Any key, click or phone touch wakes to
Apps through a soft 650 ms dissolve; the wake control and its remaining batch
are consumed. Tab changes crossfade and slide, tiles enter in a stagger,
focus glides, switches move smoothly, lists expand and sheets ease in/out.
Artwork changes blend rather than flash. Animation pauses in
background tabs, and reduced-motion preferences are respected.

`/api/ambient` is paired and read-only. The forced Mini helper reads the existing
`/weather` endpoint, wallpaper pool, and Spotify current-playback readout. It
returns only forecast fields, approved image URLs and track display metadata.
A fixed Spotify track-metadata GET supplies duration when the Mini's existing
login is available; otherwise the progress bar is omitted. Tokens stay on the
Mini. These reads do not change playback or bedroom hardware. Ambient requests use a separate cached path from lighting and input.
A failed refresh marks the cached forecast as old and hides now-playing.
The sky follows the real forecast's condition and the P3's local day/night.

Geist is bundled for offline use under its [OFL license](public/fonts/OFL.txt).
Each of the 26 catalogue IDs has a local 16:9 SVG tile containing real brand
artwork from service websites, official publisher app icons, or (for The Roku
Channel) Wikimedia Commons. The bedroom launcher serves this same collection
at `/tvos/logos/`; the living-room launcher uses `/logos/`. Original sources,
publisher identities and artwork hashes are recorded in `public/logos/sources.json`.
These are packaged assets, not external image slots; names remain accessible
labels, and the bedroom tiles fall back to text if an asset cannot load.

The TV pointer is drawn in the browser, not the Windows desktop. Controls
are restricted to Jarvis's dedicated browser profile. Home closes its other
tabs (stopping playback) and brings the launcher back. Ordinary browsing,
account dialogs, and streaming remain under each website's control. Play/pause
works when a visible media element is accessible; otherwise use the player's
on-screen button. Full screen is F11; some players also have their own button.

Browser logins and paired-phone sessions live under
`%LOCALAPPDATA%\JarvisLivingRoom`, separately for each Windows user. Use the
same signed-in user each time to retain streaming logins. Closing the console
stops the server. No logon task, Windows account change, or TV input switching
is installed automatically.

`Install-LogonTask.ps1` (run as administrator) adds the one task that Chris
asked for on 2026-10-03: `JarvisLivingRoom` starts the server when
`SHERWOOD\cchen` signs in, and starts nothing if a server already runs. It is
installed on the P3. After a power cut, sign in at the TV and the home screen
comes back. To start the server by hand, run **Start Jarvis.cmd** on the
desktop, or `C:\Users\Public\restart-jarvis-livingroom.ps1` over ssh. One
run is enough. The server opens the browser one time, waits up to 60 seconds
for it, and then looks for it again every 5 seconds until the TV attaches.

## Light sync

An animation on the TV that carries on into the Govee strip behind it. The
page is the bedroom's (`tvos/lightsync.html`); `lightsync.mjs` serves it and
streams each frame to the strip. It is separate from `server.mjs` and never
touches it. It listens on 127.0.0.1:18142 only, and it only sends to the
strip, so Windows has no firewall question to ask.

**Light sync** on the phone remote (under Ambient) puts it on the TV. The
P3 server starts the helper first if it is not running, so the button also
works after a reboot. The button shows only on a P3 that has the helper.

On the P3 it lives in `C:\Users\Public\JarvisLightSync`, with the same
folders as this repo (`livingroom\`, `tvos\`, `data\`), plus
`lightsync.json` holding the strip's address. By hand:

```
node lightsync.mjs --ip 192.168.1.98
node lightsync.mjs --open --mode pulse
```

`--ip` is the strip's address; the Mini's `var/lan.cache.json` knows it.
**Home** on the remote closes the tab, and the strip goes back to its old
look 2 seconds later.

## Networking

Port 18140 serves the local launcher and remote. A Windows firewall rule may
be needed for this port on the **Private** network, limited to **LocalSubnet**.
Do not forward it from the internet. HTTP is intended for the trusted home
network; use a trusted HTTPS endpoint/VPN before using it outside that network.
The browser debugging port 9225 binds to localhost and must not be exposed.
The public Jarvis door still terminates only on the Mini's port 18130, behind
Caddy's existing Google gate. `homectl/livingroom_gateway.py` admits only the
owner's normal authorised requests, forwards a closed list of APIs (status,
catalogue, lights, ambient, looks, actions, command and wake) to a configured
private P3 address, and never forwards caller cookies,
bearer tokens, arbitrary URLs, the PIN/display page, or browser debugging.
Public POSTs require the exact public Origin, JSON and `X-Jarvis-Remote: 1`.
Existing guests keep their previous light-only permissions.

Provision one shared random 32-byte hex key in private files (never in Git):
Mini `~/.config/jarvis-livingroom/gateway.json`, mode 0600:
`{"target":"http://P3_LAN_IP:18140","key":"64_HEX_CHARACTERS"}`.
P3 `%ProgramData%\JarvisLivingRoom\gateway.json`, readable only by its desktop
user, SYSTEM and Administrators:
`{"key":"64_HEX_CHARACTERS","peers":["MINI_LAN_IP"]}`.
`JARVIS_GATEWAY_CONFIG` can override the P3 config path. P3 accepts the key only
from a listed peer; ordinary paired phones remain independent. Remove either
config to revoke the public connection. No router port forwarding is needed.

The controller rejects unpaired actions, cross-origin requests, unexpected
Host headers, arbitrary URLs/keys, oversized requests and input queues. The
pairing code can only be read through a loopback request on the P3. Phone
sessions use an HttpOnly, SameSite=Strict cookie. Input contents are not logged.

## Living-room lights connection

The P3 uses a separate SSH key to a forced command on the Mini. That key can
read or change the three living-room lights and read the ambient data described
above. It cannot open a shell,
forward ports, read the bedroom, or retrieve the main Jarvis token. Requests
are validated on both machines and every change forces `room: living room`
and `strict: true`. Light settings are read back from `/room`; a control
acknowledgement is displayed as accepted, not as proof the bulb changed.

The Mini helper lives at `~/.local/lib/jarvis-livingroom/lights_bridge.py` and
uses the existing controller on localhost port 18130. The forced helper itself needs no daemon restart. Copy `bridge/lights_bridge.py` there, then run
`Install-Lights.ps1` on the P3 with the Mini LAN address and its verified SSH
host key. Authorize the printed public key in the Mini's `authorized_keys`:

```text
restrict,command="/usr/bin/python3 /Users/chris/.local/lib/jarvis-livingroom/lights_bridge.py" ssh-ed25519 PUBLIC_KEY jarvis-livingroom-scoped
```

Run the installer as the Windows account used for the TV. Its private key
stays in that account's `.ssh` directory. Server configuration lives in
`%ProgramData%\JarvisLivingRoom\lights.json`; `JARVIS_LIGHTS_CONFIG` can point
to another file. If the Mini's LAN address changes, update that configuration
and the pinned `mini_known_hosts` address. Remove the tagged authorized key
to revoke the P3's light access. On the installed P3,
`node test/check-installed-lights.mjs` verifies room scoping and reads all
three lights without switching them. Refresh reads actual light state without
changing the room. Unreachable devices are shown as “Not answering”.

## Development and checks

```sh
cd livingroom
npm test
python3 -m unittest discover -s test -p "*_test.py"
node server.mjs --host 127.0.0.1 --headless
```

Headless mode is for isolated browser testing, not streaming. `--port`,
`--cdp-port`, `--browser` and `--state-dir` can override local defaults. Refuses
to attach to another browser using the debugging port. On a Mac, the default
is Chrome in `/Applications`; on the P3 the default is Chrome since
2026-10-02, with Edge as the fallback. Chrome keeps its own profile folder
(`browser-chrome`), so Edge's sign-ins stay in `browser`. Netflix plays 4K
only in Edge. Do not start it
from SSH and expect a visible TV: Windows needs the signed-in desktop session.
