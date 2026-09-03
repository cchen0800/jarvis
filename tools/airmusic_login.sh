#!/bin/bash
# Sign the room's Spotify player in, once, from the laptop.
#
# The room runs its own Spotify player so music can reach the HomePod
# (homectl/airmusic.py explains why it has to). librespot needs a real
# Spotify login, and Spotify only does that in a browser.
#
# The awkward part, and the reason this script exists: librespot has to run on
# the MINI, because that is where the credentials must end up, but Spotify
# sends the browser back to 127.0.0.1:5588 -- which on the laptop is the
# laptop. So this opens an ssh tunnel first, and the laptop's own 5588 becomes
# the Mini's. Then the redirect finds the listener that is waiting for it.
#
# Run it, click the link it prints, approve in the browser, and it stops on
# its own. Nothing is stored on the laptop.
set -euo pipefail

MINI="${MINI:-mac-mini}"
PORT=5588
CACHE=/Users/chris/apps/homectl/var/librespot
NAME="${AIRMUSIC_NAME:-Bedroom}"

if lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already busy on this laptop. Close whatever holds it."
  exit 1
fi

echo "Opening a tunnel to $MINI on $PORT..."
ssh -f -N -L "$PORT:127.0.0.1:$PORT" "$MINI"
tunnel=$(pgrep -f "ssh -f -N -L $PORT:127.0.0.1:$PORT $MINI" | head -1)
# shellcheck disable=SC2064
trap "kill $tunnel 2>/dev/null || true" EXIT

echo "Starting the sign-in on the Mini. Click the link below, approve it,"
echo "then this stops by itself. Ctrl-C is safe if it hangs."
echo
ssh -t "$MINI" "mkdir -p '$CACHE' && /opt/homebrew/bin/librespot \
  --name '$NAME' --enable-oauth --cache '$CACHE' \
  --backend pipe --device /dev/null" || true

echo
if ssh "$MINI" "test -f '$CACHE/credentials.json'"; then
  echo "Signed in. '$NAME' will appear in Spotify once the brain restarts."
  echo "Deploy with a push, then ask him to play something."
else
  echo "No credentials were saved. The sign-in did not finish."
  exit 1
fi
