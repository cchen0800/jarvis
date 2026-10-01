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

The TV shows the phone remote's local address and a six-digit pairing code.
Connect the phone to the same home network, open that address in Safari or
Chrome, and enter the code. A native phone app is not required. Add the page
to the phone's home screen if desired. Pairing codes last ten minutes; the TV
refreshes them. Paired phones stay signed in for 30 days across restarts.
If the server is restarted, refresh the TV page before using its displayed code.

- **Remote:** one pad with Pointer and Arrows modes. Slide to move the pointer,
  tap to click, hold for right-click, and use two fingers to scroll. In Arrows,
  swipe in a direction and tap to select. Back, Home, play/pause and volume sit
  below the pad. The P3 settings sheet has full screen, pointer speed,
  reconnect, standby and unpair. Website support for arrow navigation varies.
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

## Standby and live data

The launcher enters standby after five minutes with no input, only while the
launcher itself is visible and focused. P3 settings → Standby enters it manually.
It rotates every three minutes through landscape, futuristic art, generative
light, aurora, Spotify now playing and the outdoor sky. Missing or failed image
sources and stopped Spotify playback are skipped. The local generative and
aurora scenes work without a network. Any key, click or phone touch wakes to
Apps through a 450 ms fade; the wake control is consumed. Animation pauses in
background tabs, and reduced-motion preferences are respected.

`/api/ambient` is paired and read-only. The forced Mini helper reads the existing
`/weather` endpoint, wallpaper pool, and Spotify current-playback readout. It
returns only forecast fields, approved image URLs and track display metadata.
A fixed Spotify track-metadata GET supplies duration when the Mini's existing
login is available; otherwise the progress bar is omitted. Tokens stay on the
Mini. No playback, bedroom control, main server code or public route changes
are made. Ambient requests use a separate cached path from lighting and input.
A failed refresh marks the cached forecast as old and hides now-playing.
The sky follows the real forecast's condition and the P3's local day/night.

Geist is bundled for offline use under its [OFL license](public/fonts/OFL.txt).
Each catalogue ID has a local 16:9 SVG tile. Brand paths come from
[Simple Icons](https://github.com/simple-icons/simple-icons); unavailable logos
use outlined Geist identification wordmarks. Asset provenance is recorded in
`public/logos/sources.json`. These are packaged assets, not external image slots.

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

## Networking

Port 18140 serves the local launcher and remote. A Windows firewall rule may
be needed for this port on the **Private** network, limited to **LocalSubnet**.
Do not forward it from the internet. HTTP is intended for the trusted home
network; use a trusted HTTPS endpoint/VPN before using it outside that network.
The browser debugging port 9225 binds to localhost and must not be exposed.
The existing Jarvis public URL and bedroom server are untouched.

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
uses the existing controller on localhost port 18130. No daemon restart or
public route is needed. Copy `bridge/lights_bridge.py` there, then run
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
is Chrome in `/Applications`; on the P3 the default is Edge. Do not start it
from SSH and expect a visible TV: Windows needs the signed-in desktop session.
