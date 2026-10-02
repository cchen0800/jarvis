# Jarvis for iPhone

The phone remote as a native iPhone app. It opens `jarvis.leveragedxlabs.com`
full screen, keeps your Google sign-in, and taps the iPhone's real haptic
engine on every button. The remote itself is still `web/remote.*` on the
Mini, so a change there reaches the app with no rebuild.

## Put it on the iPhone

1. Open `JarvisRemote.xcodeproj` in Xcode.
2. Xcode > Settings > Accounts: add your Apple ID once.
3. Click the JarvisRemote target > Signing & Capabilities > Team: pick your name.
4. Plug in the iPhone (or pick it over Wi-Fi) as the run destination, then press Run.
5. First time only, on the iPhone: Settings > Privacy & Security > Developer Mode on,
   then Settings > General > VPN & Device Management > trust your Apple ID.

A free Apple ID signs the app for 7 days; press Run again to renew it.
A paid developer account ($99 a year) signs it for a year.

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

## What the app adds to the page

- **Haptics:** `remote.js` posts `{haptic: 'tap'}` to the `jarvis` handler.
- **No browser bars:** the page draws under the notch and home bar itself.
- **Links:** the remote and Google stay in the app; anything else opens in Safari.
- **A retry screen** when the Mini does not answer.

Build check without signing:

```bash
xcodebuild -project JarvisRemote/JarvisRemote.xcodeproj -target JarvisRemote -sdk iphoneos CODE_SIGNING_ALLOWED=NO build
```
