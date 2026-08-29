#!/bin/zsh
# Run BurseStage on the MacBook, as a front door to the Burse on the Mini.
#
# Same binary as the room appliance, different posture. The Mini owns a
# television and is the room: it holds the microphone permanently and answers
# out loud on the room speaker. The laptop is a device in someone's hand: it
# opens a window, borrows the microphone while it is running, gives it back
# when it quits, and says the answer through its own speaker.
#
#   ./laptop.sh run        build and run in the foreground (do this first)
#   ./laptop.sh install    build, install to ~/apps/burse-stage, load at login
#   ./laptop.sh stop       unload the LaunchAgent
#   ./laptop.sh status     what the app says it is actually doing
#
# Run `run` before `install`. The first launch is when macOS asks for the
# microphone, and a prompt is easier to answer with the app in front of you
# than with launchd having started it in the background.
set -e
cd "$(dirname "$0")"

DEST="$HOME/apps/burse-stage"
PLIST="$HOME/Library/LaunchAgents/com.chris.burse-stage.plist"
SRC_PLIST="../launchd/com.chris.burse-stage-laptop.plist"
MINI="mac-chen-de-marco-mini"

# The laptop's posture, in one place. The plist repeats these for launchd,
# which cannot read a shell script.
export BURSE_STAGE_URL="http://$MINI:18130/stage"
export BURSE_WAKE_URL="ws://$MINI:18132"
export BURSE_WINDOW="${BURSE_WINDOW:-1180x760}"
export BURSE_ROOM=0
export BURSE_MIC_ID="${BURSE_MIC_ID:-macbook-air}"
export BURSE_MIC_NAME="${BURSE_MIC_NAME:-MacBook Air}"
export BURSE_REPORT_DIR="$DEST"

case "${1:-run}" in
  status)
    echo "==> $DEST/status.json"
    cat "$DEST/status.json" 2>/dev/null || echo "no report: the app is not running"
    exit 0 ;;
  stop)
    launchctl unload "$PLIST" 2>/dev/null || true
    pkill -f "BurseStage.app/Contents/MacOS/BurseStage" 2>/dev/null || true
    echo "==> stopped"
    exit 0 ;;
esac

# Refuse early rather than opening a window onto nothing. Every "it is not
# responding" so far has been a reachability problem wearing a costume.
if ! curl -fsS -m 4 "http://$MINI:18130/health" >/dev/null; then
  echo "cannot reach homectl at $MINI:18130." >&2
  echo "the Mini is off, or this machine is off the tailnet." >&2
  exit 1
fi

./build.sh

case "$1" in
  install)
    mkdir -p "$DEST"
    rm -rf "$DEST/BurseStage.app"
    cp -R BurseStage.app "$DEST/BurseStage.app"
    cp "$SRC_PLIST" "$PLIST"
    launchctl unload "$PLIST" 2>/dev/null || true
    sleep 1
    launchctl load "$PLIST"
    echo "==> installed and loaded; log at $DEST/stage.log"
    ;;
  *)
    mkdir -p "$DEST"
    echo "==> running in the foreground; ctrl-c to stop"
    exec ./BurseStage.app/Contents/MacOS/BurseStage
    ;;
esac
