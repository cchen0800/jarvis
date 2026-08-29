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

# Ad-hoc, like JarvisAgent.app and BurseAgent.app. TCC will hold a grant against
# the bundle id even unsigned by a real identity; what it will not do is hold one
# against a bare executable, which is the whole reason this is a bundle.
echo "==> signing"
codesign --force --deep -s - "$APP"
codesign -dvv "$APP" 2>&1 | grep -E "Identifier|Signature" || true

if [[ "$1" == "install" ]]; then
  PLIST="$HOME/Library/LaunchAgents/com.chris.burse-stage.plist"
  echo "==> reloading $PLIST"
  launchctl unload "$PLIST" 2>/dev/null || true
  sleep 1
  launchctl load "$PLIST"
  echo "==> loaded"
fi

echo "==> done: $(pwd)/$APP"
