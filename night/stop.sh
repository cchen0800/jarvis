#!/bin/zsh
# Stop the night shift now: mark STOP, kill the runner and its session.
cd "$(dirname "$0")/.."
touch night/STOP
for f in night/logs/*/runner.pid(N); do
  pid=$(cat "$f"); [[ -n "$pid" ]] && kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
done
launchctl remove com.chris.jarvis-night 2>/dev/null
zsh ~/dev/by-domain/personal/jarvis-night/night/devserver.sh stop 2>/dev/null
echo "stopped. The report so far is in night/logs/<date>/ ; remove night/STOP before the next run."
