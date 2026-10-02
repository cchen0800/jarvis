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

## What the app adds to the page

- **Haptics:** `remote.js` posts `{haptic: 'tap'}` to the `jarvis` handler.
- **No browser bars:** the page draws under the notch and home bar itself.
- **Links:** the remote and Google stay in the app; anything else opens in Safari.
- **A retry screen** when the Mini does not answer.

Build check without signing:

```bash
xcodebuild -project JarvisRemote/JarvisRemote.xcodeproj -target JarvisRemote -sdk iphoneos CODE_SIGNING_ALLOWED=NO build
```
