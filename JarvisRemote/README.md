# Jarvis for iPhone

The phone remote as a native iPhone app. It opens `jarvis.leveragedxlabs.com`
full screen, keeps your Google sign-in, and taps the iPhone's real haptic
engine on every button. The remote itself is still `web/remote.*` on the
Mini, so a change there reaches the app with no rebuild.

It also does four things a web page cannot:

- **Volume buttons:** the iPhone's own buttons turn the TV up and down while the
  remote is open, and the remote's volume slider comes up to show the level.
  Music playing on the phone keeps them for the phone.
- **Siri:** "Pause the TV with Jarvis", "Open Netflix on the TV with Jarvis",
  "TV volume down with Jarvis", "TV home with Jarvis". No setup needed.
- **Control Center and Lock Screen buttons:** Play or pause, TV home, Mute and
  Jarvis remote. Each one asks which TV when you add it.
- **Share sheet:** share a link from Safari or YouTube to Jarvis, then pick a TV.

Siri, the buttons and the share sheet talk to the Mini over the home Wi-Fi,
about 20 ms, with this phone's own key (see "Faster at home"). Away from home
they say so; the app itself still works through the public door. "The TV"
means the room the remote was last on.

## Put it on the iPhone

1. Open `JarvisRemote.xcodeproj` in Xcode.
2. Xcode > Settings > Accounts: add your Apple ID once.
3. Click each of the three targets (JarvisRemote, JarvisControls, JarvisShare) >
   Signing & Capabilities > Team: pick your name. All three need the same team,
   because they share one Keychain group for the key.
4. Plug in the iPhone (or pick it over Wi-Fi) as the run destination, then press Run.
5. First time only, on the iPhone: Settings > Privacy & Security > Developer Mode on,
   then Settings > General > VPN & Device Management > trust your Apple ID.

A free Apple ID signs the app for 7 days; press Run again to renew it.
A paid developer account ($99 a year) signs it for a year.

To add the buttons: open Control Center, press and hold an empty spot, tap
Add a Control, search for Jarvis. For the Lock Screen: press and hold the Lock
Screen, tap Customize, then tap one of the two buttons at the bottom.

## Sign in

The first launch shows the Google sign-in, the same one Safari shows. The app
says it is Safari, because Google refuses sign-in inside apps that do not.
If Google still refuses, that is the thing to fix next.

## Faster at home

Through the public door, every press goes out to Cloudflare and back: 100 to
260 ms. At home the app talks to the Mini straight over the Wi-Fi instead,
about 20 ms. That covers both rooms, because the living room remote goes
through the Mini too (the Mini reaches the P3 in about 10 ms).

- **The key:** after the first Google sign-in, the app asks the Mini for a key
  of its own and keeps it in the Keychain. It is not the Mini's control token.
- **Each time the app opens:** it knocks on the Mini's Wi-Fi address with the
  key. An answer means the Wi-Fi; no answer within 1.2 s means the public door.
- **The first time at home,** iOS asks to let Jarvis find devices on the local
  network. Say Allow, or the app always takes the public door.
- **To forget the phone:** `POST /device/forget {"name": "iPhone"}` on the Mini,
  or delete `var/devices.json` to forget every device. The app then signs in
  through Google again and gets a new key.
- **The Mini's side** is `homectl/devices.py`.
- **The website gets the same speed** without the app (since 2026-10-02). It
  opens a WebRTC data channel to the Mini over the Wi-Fi (`homectl/rtc.py`).
  Settings > Connection says "Wi-Fi" with the time a press takes, or "Internet".

## What the app adds to the page

- **Haptics:** `remote.js` posts `{haptic: 'tap'}` to the `jarvis` handler.
- **Volume buttons:** `remote.js` posts `{volumeKeys: true}` when the room has a
  volume; the app answers each press with `jarvisRemote.key('volume_up')`
  (`VolumeKeys.swift`). The page moves its slider two steps for a press where
  the room's volume has a number, and sends the key where it has none. It
  posts `{room: 'living'}` on a room change.
- **No browser bars:** the page draws under the notch and home bar itself.
- **Links:** the remote and Google stay in the app; anything else opens in Safari.
- **A retry screen** when the Mini does not answer.

## Where the code is

- `JarvisRemote/`: the app. `RemoteScreen.swift` (the page, the Wi-Fi door),
  `VolumeKeys.swift`, `Shortcuts.swift` (Siri's phrases).
- `Shared/`: in all three targets. `Vault.swift` (the key, the Wi-Fi address and
  the last room, in one Keychain group), `Jarvis.swift` (one press to the Mini),
  `Intents.swift` (what Siri and the buttons can ask).
- `JarvisControls/`: the Control Center and Lock Screen buttons.
- `JarvisShare/`: the share sheet.

Build check without signing:

```bash
xcodebuild -project JarvisRemote/JarvisRemote.xcodeproj -target JarvisRemote -sdk iphoneos CODE_SIGNING_ALLOWED=NO build
```
