#!/bin/zsh
# night/devserver.sh start|stop|status   (simulated room on 127.0.0.1:18150)
cd "$(dirname "$0")/.."
PID=var/night-devserver.pid
PORT="${NIGHT_PORT:-18150}"
case "${1:-status}" in
  start)
    if [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; then echo "already running on :$PORT (pid $(cat $PID))"; exit 0; fi
    mkdir -p var
    NIGHT_PORT=$PORT nohup .venv/bin/python night/devserver.py > var/night-devserver.log 2>&1 &
    for i in {1..30}; do curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && break; sleep 0.5; done
    echo "night devserver on http://127.0.0.1:$PORT  (pages: /os /app /room-sim ; log: var/night-devserver.log)";;
  stop)
    if [[ -f $PID ]]; then kill "$(cat $PID)" 2>/dev/null; rm -f $PID; echo "stopped"; else echo "not running"; fi;;
  status)
    if [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; then echo "running on :$PORT (pid $(cat $PID))"; else echo "not running"; fi;;
  *) echo "usage: night/devserver.sh start|stop|status"; exit 2;;
esac
