#!/bin/zsh
# The room's lights on the laptop keyboard.
#
#   ./keys.sh run              build and run in the foreground, log here
#   ./keys.sh --local run      the same, against a server on this machine
#   ./keys.sh install          build, install to ~/apps/jarvis-keys, load at login
#   ./keys.sh stop             unload the LaunchAgent
#   ./keys.sh status           loaded or not, and the last lines of its log
#   ./keys.sh keys             which number reaches which light, from the room
#
# ctrl+option+1, 2, 3 flip the bedroom lights in the order the room is laid
# out from the desk, and ctrl+option+4 flips all of them. The room decides the
# numbers (GET /lights/keys); main.swift only sends them.
#
# The agent asks macOS for no permission at all, so unlike BurseStage a
# rebuild loses nothing. `install` is enough; `run` is for watching it work.
set -e
cd "$(dirname "$0")"

DEST="$HOME/apps/jarvis-keys"
PLIST="$HOME/Library/LaunchAgents/com.chris.jarvis-keys.plist"
LABEL="com.chris.jarvis-keys"
MINI="mac-chen-de-marco-mini"

LOCAL=0
if [[ "$1" == "--local" || "$1" == "-l" ]]; then LOCAL=1; shift; fi

if (( LOCAL )); then
  HOST="127.0.0.1"; WHERE="this machine"
else
  HOST="$MINI";     WHERE="the Mini"
fi

# The room token: HOMECTL_TOKEN, the same one every other door takes. From
# the environment, or the repo's own .env (the laptop and the Mini share it).
if [[ -z "${JARVIS_TOKEN:-}" && -f ../.env ]]; then
  export JARVIS_TOKEN="$(sed -n 's/^HOMECTL_TOKEN=//p' ../.env | head -1)"
fi
export JARVIS_TOKEN="${JARVIS_TOKEN:-}"
export JARVIS_URL="${JARVIS_URL:-http://$HOST:18130}"
if [[ -z "$JARVIS_TOKEN" ]]; then
  echo "warning: no JARVIS_TOKEN and no HOMECTL_TOKEN in ../.env; the room will refuse every press." >&2
fi

case "${1:-run}" in
  status)
    if launchctl list "$LABEL" >/dev/null 2>&1; then
      echo "==> $LABEL is loaded"
    else
      echo "==> $LABEL is not loaded"
    fi
    echo "==> $DEST/keys.log"
    tail -n 12 "$DEST/keys.log" 2>/dev/null || echo "no log yet"
    exit 0 ;;
  stop)
    launchctl unload "$PLIST" 2>/dev/null || true
    pkill -x jarviskeys 2>/dev/null || true
    echo "==> stopped"
    exit 0 ;;
  keys)
    curl -fsS -m 6 -H "Authorization: Bearer $JARVIS_TOKEN" "$JARVIS_URL/lights/keys"
    echo
    exit 0 ;;
esac

# Refuse early rather than installing a thing that reaches nothing.
if ! curl -fsS -m 4 "$JARVIS_URL/health" >/dev/null; then
  echo "cannot reach the room at $JARVIS_URL." >&2
  if (( LOCAL )); then
    echo "start one here first:  ./dev.sh" >&2
  else
    echo "the Mini is off, or this machine is off the tailnet." >&2
  fi
  exit 1
fi

echo "==> building"
mkdir -p build
swiftc -O -framework AppKit -framework Carbon -o build/jarviskeys main.swift

case "$1" in
  install)
    mkdir -p "$DEST"
    launchctl unload "$PLIST" 2>/dev/null || true
    cp build/jarviskeys "$DEST/jarviskeys"

    # Generated, not copied, so the URL and the token have one source.
    cat > "$PLIST" <<PLIST_END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- Written by JarvisKeys/keys.sh. Edit that, not this. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$DEST/jarviskeys</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict>
    <key>JARVIS_URL</key><string>$JARVIS_URL</string>
    <key>JARVIS_TOKEN</key><string>$JARVIS_TOKEN</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>WorkingDirectory</key><string>$DEST</string>
  <key>StandardOutPath</key><string>$DEST/keys.log</string>
  <key>StandardErrorPath</key><string>$DEST/keys.log</string>
</dict>
</plist>
PLIST_END

    launchctl load "$PLIST"
    echo "==> installed, pointed at $WHERE; log at $DEST/keys.log"
    ;;
  *)
    echo "==> running in the foreground against $WHERE; ctrl-c to stop"
    exec ./build/jarviskeys
    ;;
esac
