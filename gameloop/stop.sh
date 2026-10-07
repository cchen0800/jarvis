#!/bin/zsh
# Stop the island loop: every lane, or one.
#   zsh gameloop/stop.sh                 every lane, now
#   zsh gameloop/stop.sh story           the story lane only, now
#   zsh gameloop/stop.sh --after [lane]  after the session that runs now (each lane still writes its report)
ROOT="${ISLAND_STATE:-$HOME/dev/by-domain/personal/jarvis-island.loop}"
HOME_WORK="$HOME/dev/by-domain/personal/jarvis-island"
after=0; [[ "${1:-}" == "--after" ]] && { after=1; shift; }
only="${1:-}"
for dir in "$ROOT" "$ROOT"/lanes/*(N/); do
  [[ "$dir" == "$ROOT" ]] && lane=main || lane=${dir:t}
  [[ -n "$only" && "$only" != "$lane" ]] && continue
  touch "$dir/STOP"
  pid=$(cat "$dir/runner.pid" 2>/dev/null)
  if (( after )); then
    [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null && echo "the $lane lane stops after the session that runs now."
    continue
  fi
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid"; echo "the $lane lane stopped (runner $pid)."; fi
  rm -f "$dir/runner.pid"
  [[ "$lane" == main ]] && w="$HOME_WORK" || w="$HOME_WORK-$lane"
  [[ -f "$w/gameloop/serve.sh" ]] && zsh "$w/gameloop/serve.sh" stop >/dev/null 2>&1
done
echo "What each lane kept is on its branch (island/build, island/<lane>). Logs: $ROOT/logs and $ROOT/lanes/<lane>/logs."
