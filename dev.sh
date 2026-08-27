#!/bin/zsh
# Run Jarvis on this laptop against a simulated room.
#
# The brain, the tools and the web pages are the real ones. The lights, the
# TV and Spotify are faked, and web/room.html draws what they were asked to
# do. Nothing here touches the bedroom.
#
#   ./dev.sh                 server + room simulator
#   ./dev.sh talk            + a live conversation, no wake word needed
#   ./dev.sh --real lights   drive the actual Govee lights as well
set -e
cd "$(dirname "$0")"

PY=.venv/bin/python
[[ -x $PY ]] || { echo "no .venv here; run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }

if [[ "$1" == "--real" ]]; then
  export JARVIS_DEV_REAL="$2"
  echo "WARNING: driving the real $2. The Mini controls the same room."
fi

export JARVIS_PROFILE=dev
PORT=$(grep -E '^HOMECTL_PORT=' .env 2>/dev/null | cut -d= -f2)
PORT=${PORT:-18130}

grep -qE '^JARVIS_PROFILE=dev' .env 2>/dev/null || {
  echo "note: .env has no JARVIS_PROFILE=dev, using the exported one"; }

# A stale server on this port would answer instead of the one being tested.
lsof -ti :$PORT | xargs kill 2>/dev/null || true
sleep 0.5

echo "room simulator  http://localhost:$PORT/room-sim"
echo "phone panel     http://localhost:$PORT/app"
echo "TV stage        http://localhost:$PORT/stage"
echo
open "http://localhost:$PORT/room-sim" 2>/dev/null || true

if [[ "$1" == "talk" ]]; then
  # The server holds the room and the pages; the live session holds the
  # conversation. Both are needed, so start the server behind the talk.
  $PY server.py > var/dev-server.log 2>&1 &
  trap "kill $! 2>/dev/null" EXIT
  sleep 2
  echo "Wear headphones: this laptop has no echo cancellation, so on"
  echo "speakers Jarvis hears himself and cuts himself off."
  echo
  exec $PY livetest.py
fi

exec $PY server.py
