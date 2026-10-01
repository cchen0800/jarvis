# Jarvis living room

An Apps first TV launcher and paired phone remote for the Windows P3. Runs
separately from the bedroom Jarvis. No npm dependencies; Node 22+ and Edge or
Chrome are enough. Streaming runs in each provider's real website, with its
own subscriptions, login and browser/DRM requirements. The catalogue includes
26 services; inclusion is not a claim that playback has been verified on the P3.

**The screens live in `../tvos/`, shared with the bedroom** (see
`tvos/README.md`). This folder is the living room's server only. Copy the
whole repo to the P3, or at least `livingroom/` and `tvos/` side by side: the
server reads `../tvos/apps.json` and serves `../tvos/home.html` and
`../tvos/remote.html`.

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

- **Remote (the first tab):** a round pad of arrows with OK, plus Back, Home and play/pause on every tab.
- **Touchpad:** one finger moves the TV pointer, tap clicks, two fingers scroll.
  Click, right-click and Back buttons remain available. Adjust pointer speed.
- **Remote:** arrows, Select, Back, Escape, next field, play/pause, full screen,
  Windows volume and mute. Website support for arrow navigation varies.
- **Keyboard:** first click an input field on the TV, then send phone text.
  Enter is optional. Text clears only after the P3 accepts it; phone dictation
  can be used through the ordinary phone keyboard.
- **Living room:** individual lights, all on/off, brightness, colour and warm/cool
  white where supported. The IKEA lamp’s plug gets only on/off. Lighting
  remains available when the TV browser is disconnected.
- **Apps:** all 26 service shortcuts. “Open HBO Max”, “Go home”, “Pause” and
  “Find jazz on YouTube”, “Lights off” and “Dim lights to 30%” are deterministic commands; this version does not
  connect to the bedroom's AI conversation or implement an always-on microphone.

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
only read or change the three living-room lights, and list or put on
the living room's own looks. It cannot open a shell,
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
