#!/bin/zsh
# gameloop/serve.sh start|stop|status   (the pretend room on 127.0.0.1:18160)
# The real server's own code, in the dev profile, with no key and no way to
# the Mini. The phone page of the island is at /island once it is built.
cd "$(dirname "$0")/.."
PID=var/island-serve.pid
PORT="${ISLAND_PORT:-18160}"
case "${1:-status}" in
  start)
    if [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; then echo "already running on :$PORT (pid $(cat $PID))"; exit 0; fi
    mkdir -p var
    ISLAND_PORT=$PORT nohup .venv/bin/python gameloop/serve.py > var/island-serve.log 2>&1 &
    for i in {1..40}; do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break; sleep 0.5; done
    if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then
      echo "the pretend room is on http://127.0.0.1:$PORT  (log: var/island-serve.log)"
    else
      echo "the server did not start; see var/island-serve.log"; tail -5 var/island-serve.log; exit 1
    fi;;
  stop)
    if [[ -f $PID ]]; then kill "$(cat $PID)" 2>/dev/null; rm -f $PID; echo "stopped"; else echo "not running"; fi;;
  status)
    if [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; then echo "running on :$PORT (pid $(cat $PID))"; else echo "not running"; fi;;
  *) echo "usage: gameloop/serve.sh start|stop|status"; exit 2;;
esac
