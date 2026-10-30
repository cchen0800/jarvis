#!/bin/zsh
# Build BurseStage.app on the Mini and install it.
#
# Run this ON the Mini, not over a plain ssh command that lacks a login shell:
# swift needs xcrun, and xcrun needs a working xcode-select.
#
#   ./build.sh          build + assemble into ./BurseStage.app
#   ./build.sh install  the above, then (re)load the LaunchAgent
set -e
cd "$(dirname "$0")"

APP="BurseStage.app"
BIN=".build/release/BurseStage"

echo "==> compiling"
swift build -c release

echo "==> assembling $APP"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp Info.plist "$APP/Contents/Info.plist"
cp "$BIN" "$APP/Contents/MacOS/BurseStage"

# With the app's own certificate (signing.sh), so a rebuild keeps the camera
# and microphone grants. Ad hoc on a machine without it, where every rebuild
# is a new app to macOS and asks again. A bundle either way: TCC holds no
# grant against a bare executable.
echo "==> signing"
./signing.sh sign "$APP"
codesign -dvv "$APP" 2>&1 | grep -E "Identifier|Authority|Signature" || true

if [[ "$1" == "install" ]]; then
  PLIST="$HOME/Library/LaunchAgents/com.chris.burse-stage.plist"
  echo "==> reloading $PLIST"
  launchctl unload "$PLIST" 2>/dev/null || true
  sleep 1
  launchctl load "$PLIST"
  echo "==> loaded"
fi

echo "==> done: $(pwd)/$APP"
