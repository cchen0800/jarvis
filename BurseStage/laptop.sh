#!/bin/zsh
# Run BurseStage on the MacBook, in one of two postures.
#
#   ./laptop.sh run              a front door to the Burse on the Mini
#   ./laptop.sh --local run      the whole appliance on this machine
#
# The default posture is a window onto the room: the stage it shows is the
# Mini's stage over the tailnet, and the microphone it borrows is the Mini's.
# Close the laptop and the room carries on without it.
#
# --local points everything at 127.0.0.1 instead. The stage, the wake gate and
# the answer are all here, so the machine needs no tailnet and no Mini. This is
# the posture the end-to-end tests run against, because a test that reaches
# over the network is testing the network.
#
#   run        build and run in the foreground (do this first)
#   install    build, install to ~/apps/burse-stage, load at login
#   stop       unload the LaunchAgent
#   status     what the app says it is actually doing
#
# Run `run` before `install`. The first launch is when macOS asks for the
# microphone, and a prompt is easier to answer with the app in front of you
# than with launchd having started it in the background.
set -e
cd "$(dirname "$0")"

DEST="$HOME/apps/burse-stage"
PLIST="$HOME/Library/LaunchAgents/com.chris.burse-stage.plist"
MINI="mac-chen-de-marco-mini"

LOCAL=0
if [[ "$1" == "--local" || "$1" == "-l" ]]; then LOCAL=1; shift; fi

if (( LOCAL )); then
  HOST="127.0.0.1"; WHERE="this machine"
else
  HOST="$MINI";     WHERE="the Mini"
fi

# The laptop's posture, in one place. `install` writes the plist from these
# same values rather than from a checked-in copy, because a second copy of a
# setting is a setting that drifts. BURSE_MIC_ID especially: ears.py pins the
# microphone to that id, so the app and the LaunchAgent must never disagree
# about who this machine is.
# The room token. The server refuses to hand a remote machine the stage page
# without it, and the ear refuses a remote hello without it. Loopback needs
# neither, so --local runs fine with it empty. Comes from BURSE_TOKEN, or the
# repo's own .env (the laptop and the Mini share the token).
if [[ -z "${BURSE_TOKEN:-}" && -f ../.env ]]; then
  export BURSE_TOKEN="$(sed -n 's/^HOMECTL_TOKEN=//p' ../.env | head -1)"
fi
export BURSE_TOKEN="${BURSE_TOKEN:-}"
if (( ! LOCAL )) && [[ -z "$BURSE_TOKEN" ]]; then
  echo "warning: no BURSE_TOKEN and no HOMECTL_TOKEN in ../.env." >&2
  echo "         the Mini will refuse the stage page and the microphone." >&2
fi

export BURSE_STAGE_URL="http://$HOST:18130/stage"
if (( ! LOCAL )) && [[ -n "$BURSE_TOKEN" ]]; then
  export BURSE_STAGE_URL="$BURSE_STAGE_URL?token=$BURSE_TOKEN"
fi
export BURSE_WAKE_URL="ws://$HOST:18132"
export BURSE_WINDOW="${BURSE_WINDOW:-1180x760}"
export BURSE_ROOM=0
export BURSE_MIC_ID="${BURSE_MIC_ID:-macbook-air}"
export BURSE_MIC_NAME="${BURSE_MIC_NAME:-MacBook Air}"
# Which physical input to listen on, matched loosely by name. Empty is the
# normal setting: the app ranks the inputs itself and takes the best one that
# opens, preferring anything a person plugged in over the built-in microphone,
# and never a virtual device like Microsoft Teams Audio or a Continuity iPhone.
# It picks again whenever the hardware changes, so a microphone plugged in
# later is simply used.
#
# Name one here only to overrule that. The built-in is the trap worth knowing:
# an Apple Silicon laptop DISCONNECTS it when the lid closes, so on a desk in
# clamshell it hands back perfect digital zeros and the house is deaf with
# nothing in the log to say why.
export BURSE_AUDIO_IN="${BURSE_AUDIO_IN:-}"
# How much to lift that input. A webcam on a monitor is far from the person
# talking and its preamp is quiet: Chris arrived at -56 dBFS, the wake word
# still fired, and the live model heard silence and answered nothing. A
# built-in microphone is inches away and needs none of that, so this is the
# webcam number and belongs with a webcam.
export BURSE_AUDIO_GAIN="${BURSE_AUDIO_GAIN:-8}"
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
if ! curl -fsS -m 4 "http://$HOST:18130/health" >/dev/null; then
  echo "cannot reach homectl at $HOST:18130." >&2
  if (( LOCAL )); then
    echo "start it here first:  ./dev.sh" >&2
  else
    echo "the Mini is off, or this machine is off the tailnet." >&2
  fi
  exit 1
fi

# The wake gate is a warning, not a refusal: the app reconnects on its own, so
# a gate that starts later simply begins working. But say so, because a silent
# missing gate is indistinguishable from a dead microphone.
if ! nc -z -G 2 -w 2 "$HOST" 18132 2>/dev/null; then
  echo "warning: no wake gate at $HOST:18132, so nothing will hear you." >&2
  echo "         the app will keep trying; start ears.py and it will connect." >&2
fi

./build.sh

case "$1" in
  install)
    mkdir -p "$DEST"
    rm -rf "$DEST/BurseStage.app"
    cp -R BurseStage.app "$DEST/BurseStage.app"

    # Generated, not copied. See the note on the exports above.
    cat > "$PLIST" <<PLIST_END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Written by BurseStage/laptop.sh. Edit that, not this. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>com.chris.burse-stage</string>
  <key>ProgramArguments</key>
  <array>
    <string>$DEST/BurseStage.app/Contents/MacOS/BurseStage</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>BURSE_STAGE_URL</key><string>$BURSE_STAGE_URL</string>
    <key>BURSE_WAKE_URL</key><string>$BURSE_WAKE_URL</string>
    <key>BURSE_TOKEN</key><string>$BURSE_TOKEN</string>
    <key>BURSE_WINDOW</key><string>$BURSE_WINDOW</string>
    <key>BURSE_ROOM</key><string>$BURSE_ROOM</string>
    <key>BURSE_MIC_ID</key><string>$BURSE_MIC_ID</string>
    <key>BURSE_MIC_NAME</key><string>$BURSE_MIC_NAME</string>
    <key>BURSE_AUDIO_IN</key><string>$BURSE_AUDIO_IN</string>
    <key>BURSE_AUDIO_GAIN</key><string>$BURSE_AUDIO_GAIN</string>
    <key>BURSE_REPORT_DIR</key><string>$DEST</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>WorkingDirectory</key><string>$DEST</string>
  <key>StandardOutPath</key><string>$DEST/stage.log</string>
  <key>StandardErrorPath</key><string>$DEST/stage.log</string>
</dict>
</plist>
PLIST_END

    launchctl unload "$PLIST" 2>/dev/null || true
    sleep 1
    launchctl load "$PLIST"
    echo "==> installed, pointed at $WHERE; log at $DEST/stage.log"
    ;;
  *)
    mkdir -p "$DEST"
    echo "==> running in the foreground against $WHERE; ctrl-c to stop"
    exec ./BurseStage.app/Contents/MacOS/BurseStage
    ;;
esac
