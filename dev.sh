#!/bin/zsh
# Run Jarvis on this laptop against a simulated room.
#
# The brain, the tools and the web pages are the real ones. The lights, the
# TV and Spotify are faked, and web/room.html draws what they were asked to
# do. Nothing here touches the bedroom.
#
#   ./dev.sh                 server + room simulator
#   ./dev.sh talk            push to talk, against the SIMULATED room
#   JARVIS_MIC=c920 ./dev.sh talk   talk through the webcam instead of the
#                            system input
#   ./dev.sh talk open       always listening, still simulated
#   ./dev.sh talk real       push to talk, against the REAL BEDROOM on the Mini
#   ./dev.sh --real lights   local server, but drive the actual Govee lights
set -e
cd "$(dirname "$0")"

PY=.venv/bin/python
[[ -x $PY ]] || { echo "no .venv here; run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"; exit 1; }

if [[ "$1" == "--real" ]]; then
  export JARVIS_DEV_REAL="$2"
  echo "WARNING: driving the real $2. The Mini controls the same room."
fi

export JARVIS_PROFILE=dev

# The laptop has several inputs and the system one follows whatever paired
# last, so name the microphone rather than trust the default.
MIC=()
[[ -n "$JARVIS_MIC" ]] && MIC=(--mic "$JARVIS_MIC")
PORT=$(grep -E '^HOMECTL_PORT=' .env 2>/dev/null | cut -d= -f2)
PORT=${PORT:-18130}

grep -qE '^JARVIS_PROFILE=dev' .env 2>/dev/null || {
  echo "note: .env has no JARVIS_PROFILE=dev, using the exported one"; }

# A stale server on this port would answer instead of the one being tested.
# -sTCP:LISTEN matters: without it lsof also matches OUTBOUND sockets to this
# port on other hosts, so a browser open on the Mini's stage made this kill the
# browser. Only something actually listening here is in the way.
lsof -ti :$PORT -sTCP:LISTEN | xargs kill 2>/dev/null || true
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

  # Tools go over HTTP to that server, not in-process. The simulated room
  # lives in the server's memory, so an in-process tool call would change a
  # room nobody is drawing and the simulator would sit there unmoved.
  TOKEN=$(grep '^HOMECTL_TOKEN=' .env | cut -d= -f2)
  REMOTE=(--remote --homectl "http://127.0.0.1:$PORT" --token "$TOKEN")

  if [[ "$2" == "real" ]]; then
    # Tools go to the Mini over the tailnet, so this moves actual lights,
    # actual music, and the actual TV. livetest prints the warning.
    exec $PY livetest.py --push --remote "${MIC[@]}"
  fi
  if [[ "$2" == "open" ]]; then
    echo "Always listening. Wear headphones: this laptop has no echo"
    echo "cancellation, so on speakers Jarvis hears himself and cuts himself off."
    echo
    exec $PY livetest.py "${REMOTE[@]}" "${MIC[@]}"
  fi
  echo "Push to talk. SPACE starts your turn, SPACE ends it, q quits."
  echo "Watch the room simulator react as you speak."
  echo
  exec $PY livetest.py --push "${REMOTE[@]}" "${MIC[@]}"
fi

exec $PY server.py
