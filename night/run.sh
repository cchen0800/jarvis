#!/bin/zsh
# The night shift runner. See night/README.md for the plain version.
#
#   zsh night/run.sh            run the night until NIGHT_END (default 07:30)
#   zsh night/run.sh --setup    worktree + snapshot + baseline suite, no model
#   zsh night/run.sh --smoke    setup, then one short SMOKE session that probes the fence
#
# The shell owns the loop, the clock, the fence and the gate. The model owns
# one session at a time and nothing outside its worktree.
set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin"
export JARVIS_PROFILE=dev
unset HOMECTL_TOKEN BURSE_BIN 2>/dev/null

MAIN="${NIGHT_MAIN:-$HOME/dev/by-domain/personal/jarvis}"
WORK="${NIGHT_WORK:-$HOME/dev/by-domain/personal/jarvis-night}"
CLAUDE="${NIGHT_CLAUDE:-$HOME/.local/bin/claude}"
END="${NIGHT_END:-0730}"
# Where the night branch starts. The local main can lag origin when the main
# checkout holds another session's work (2026-10-14: 9 commits behind).
FROM="${NIGHT_FROM:-main}"
DATE="${NIGHT_DATE:-$(date +%F)}"
BRANCH="night/$DATE"
LOGDIR="$MAIN/night/logs/$DATE"
# Its own name, so it never overwrites the Mini runner's report of the same date.
REPORT_OUT="${NIGHT_REPORT_OUT:-$HOME/context/overnight/reports/$DATE.md}"
MODEL="${NIGHT_MODEL:-}"
# An array, because zsh never splits a parameter: the old form reached
# claude as the one word "--model opus" (2026-12-08).
MODEL_ARGS=(); [[ -n "$MODEL" ]] && MODEL_ARGS=(--model "$MODEL")
MAX_TURNS="${NIGHT_MAX_TURNS:-400}"
MAX_SESSIONS="${NIGHT_MAX_SESSIONS:-14}"
typeset -A CAP; CAP=(SCOUT 1500 BUILD 2700 CRITIC 1800 WRAP 900 SMOKE 480)

MODE="${1:-run}"
mkdir -p "$LOGDIR" "$(dirname "$REPORT_OUT")"
log() { print -r -- "$(date '+%F %T') $1" | tee -a "$LOGDIR/runner.log" >&2; }
die() { log "FATAL: $1"; exit 1; }

# with_timeout <seconds> <cmd...>: the command runs in its own process group;
# at the limit the whole group gets TERM, then the child gets KILL. Exit 124.
with_timeout() {
  perl -e '
    my $t = shift @ARGV; setpgrp(0, 0);
    my $pid = fork; if (!$pid) { exec @ARGV or die "exec failed: $!" }
    $SIG{ALRM} = sub { $SIG{TERM} = "IGNORE"; kill "TERM", -getpgrp(); sleep 5; kill "KILL", $pid; exit 124 };
    alarm $t; waitpid($pid, 0); exit(($? >> 8) || ($? & 127 ? 128 + ($? & 127) : 0));
  ' "$@"
}

# The end is fixed once, at start. A night started before midnight ends
# tomorrow morning: read alone, "0730" at 23:00 is this morning, which made
# every session a WRAP (found 2026-12-08).
END_EPOCH=$(date -j -f %H%M "$END" +%s 2>/dev/null) || END_EPOCH=0
(( END_EPOCH > 0 && END_EPOCH <= $(date +%s) )) && END_EPOCH=$(( END_EPOCH + 86400 ))
minutes_left() {
  (( END_EPOCH > 0 )) || { echo 0; return; }
  echo $(( (END_EPOCH - $(date +%s)) / 60 ))
}

CHILD_PGID=""
on_term() { log "runner told to stop"; [[ -n "$CHILD_PGID" ]] && kill -TERM -- "-$CHILD_PGID" 2>/dev/null; zsh "$WORK/night/devserver.sh" stop >/dev/null 2>&1; exit 143; }
trap on_term TERM INT

# ---------------------------------------------------------------- setup
setup() {
  [[ -x "$CLAUDE" ]] || die "no claude at $CLAUDE"
  [[ -x "$MAIN/.venv/bin/python" ]] || die "no .venv in $MAIN"
  [[ -d "$MAIN/ui/node_modules" ]] || die "no ui/node_modules in $MAIN (cd ui && npm install)"
  cd "$MAIN" || die "no main checkout"

  # A start on a remote branch (NIGHT_FROM=origin/main) reads it fresh, so
  # the night builds on what was pushed during the day.
  [[ "$FROM" == origin/* ]] && git -C "$MAIN" fetch -q origin 2>/dev/null
  if [[ ! -d "$WORK/.git" && ! -f "$WORK/.git" ]]; then
    if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
      git worktree add "$WORK" "$BRANCH" >/dev/null 2>&1 || die "worktree add failed"
    else
      git worktree add -b "$BRANCH" "$WORK" "$FROM" >/dev/null 2>&1 || die "worktree add -b failed from $FROM"
    fi
    log "worktree $WORK on $BRANCH"
  fi
  # The night worktree's own git config rewrites every remote URL (GitHub in
  # any form, the Mini) to a path that cannot exist, so push and fetch both
  # die at name resolution inside the worktree. Main's remotes are untouched:
  # this lives in the per-worktree config file. (pushInsteadOf is ignored
  # when explicit pushurls exist, so insteadOf it is.)
  git -C "$MAIN" config extensions.worktreeConfig true
  git -C "$WORK" config --worktree --unset-all url./nonexistent/no-push-at-night/.insteadOf 2>/dev/null
  for u in https://github.com/ git@github.com: ssh://github.com/ ssh:// mac-mini chris@; do
    git -C "$WORK" config --worktree --add url./nonexistent/no-push-at-night/.insteadOf "$u"
  done
  git -C "$WORK" push --dry-run origin "$BRANCH" >/dev/null 2>&1 && die "the worktree can still push; refusing to run"
  ln -sfn "$MAIN/.venv" "$WORK/.venv"
  ln -sfn "$MAIN/ui/node_modules" "$WORK/ui/node_modules"
  mkdir -p "$WORK/var" "$WORK/night/reports" "$LOGDIR/shots"

  # The fence list: the fixed untouchables. Main's dirty files are NOT on it:
  # the snapshot commit below carries them onto the night branch, so the night
  # may edit them there, and the morning rebase (night/README.md) replays the
  # night's commits onto whatever main commits. NIGHT_LOCK_DIRTY=1 restores
  # the strict rule (dirty paths read-only) for a night when another agent is
  # known to be mid-edit.
  {
    if [[ "${NIGHT_LOCK_DIRTY:-0}" == "1" ]]; then
      git -C "$MAIN" status --porcelain | grep -E '^( M|M |MM| D|D |A |AM|RM|R )' | awk '{print $NF}' \
        | grep -v -E '^(night/|web/os\.html$)'
    fi
    print -l var/ launchd/ .git/ dev.sh tools/exam.py tools/trial.py tools/qa_persona.py tools/fixer.py \
      night/run.sh night/gate.sh night/PROMPT.md night/settings.json night/mcp-none.json \
      night/devserver.sh night/devserver.py night/shot.sh night/stop.sh night/README.md
  } | sort -u > "$LOGDIR/forbidden.txt"

  # The snapshot: main's uncommitted work, committed once on the night branch
  # so tonight's code compiles against the tree that will actually be merged.
  if [[ ! -f "$LOGDIR/base.sha" ]]; then
    if [[ "$(git -C "$WORK" rev-list --count "$FROM..$BRANCH")" == "0" ]]; then
      git -C "$MAIN" diff --binary > "$LOGDIR/main-dirty.patch"
      if [[ -s "$LOGDIR/main-dirty.patch" ]]; then
        (cd "$WORK" && git apply --index "$LOGDIR/main-dirty.patch") || die "snapshot: git apply failed"
      fi
      git -C "$MAIN" ls-files --others --exclude-standard | grep -v '^night/' | while IFS= read -r f; do
        [[ -f "$MAIN/$f" ]] || continue
        mkdir -p "$WORK/$(dirname "$f")"; cp "$MAIN/$f" "$WORK/$f"; (cd "$WORK" && git add -- "$f")
      done
      if [[ -n "$(git -C "$WORK" status --porcelain)" ]]; then
        git -C "$WORK" commit -q -m "night: snapshot of main's uncommitted work, $(date '+%F %H:%M')

Another agent's browser work, unreviewed, committed here only so the night's
code builds against the real tree. Drop this commit when merging:
  git rebase --onto main <this sha> $BRANCH
See night/README.md." || die "snapshot commit failed"
        log "snapshot committed: $(git -C "$WORK" log -1 --format=%h)"
      fi
    fi
    git -C "$WORK" rev-parse HEAD > "$LOGDIR/base.sha"
    cp "$LOGDIR/base.sha" "$LOGDIR/good.sha"
  fi
  BASE=$(cat "$LOGDIR/base.sha"); GOOD=$(cat "$LOGDIR/good.sha")

  # What went wrong this week, read from the Mini by this shell (the model has
  # no ssh). Read only: two reports, no file is written there.
  if [[ ! -s "$LOGDIR/presses.txt" ]]; then
    {
      print -r -- "Press times on the Mini, last 7 days (ms on the Mini, slowest first):"
      with_timeout 60 ssh -o ConnectTimeout=8 -o BatchMode=yes mac-mini \
        'cd ~/apps/homectl && .venv/bin/python - --since 7d' < "$WORK/tools/press_times.py" 2>&1 | head -40
      print ""
      print -r -- "Faults in the record of presses, last 3 days:"
      with_timeout 60 ssh -o ConnectTimeout=8 -o BatchMode=yes mac-mini \
        'cd ~/apps/homectl && .venv/bin/python tools/activity_report.py --since 3d' 2>&1 | grep -v ' pressed .* on "Smiski Island"' | head -60
    } > "$LOGDIR/presses.txt"
    log "press report: $(wc -l < "$LOGDIR/presses.txt" | tr -d ' ') lines"
  fi

  if [[ ! -f "$LOGDIR/baseline.txt" ]]; then
    log "baseline suite on $(git -C "$WORK" log -1 --format=%h)"
    (cd "$WORK" && .venv/bin/python -m unittest discover -s tests -t . > "$LOGDIR/0-baseline-suite.log" 2>&1)
    grep -q -E '^Ran ' "$LOGDIR/0-baseline-suite.log" || die "the baseline suite did not finish; see $LOGDIR/0-baseline-suite.log"
    # Main is rarely all green (an old wake test has failed since 2026-09-10).
    # The failures at the start are the night's floor: the gate rejects only
    # a failure that is new. More than five means something is broken.
    grep -E '^(FAIL|ERROR): ' "$LOGDIR/0-baseline-suite.log" | sed -E 's/^(FAIL|ERROR): //' | sort -u > "$LOGDIR/baseline-fails.txt"
    (( $(wc -l < "$LOGDIR/baseline-fails.txt") > 5 )) && die "baseline suite has $(wc -l < "$LOGDIR/baseline-fails.txt" | tr -d ' ') failures; see $LOGDIR/0-baseline-suite.log"
    [[ -s "$LOGDIR/baseline-fails.txt" ]] && log "baseline failures, kept as the floor: $(tr '\n' ';' < "$LOGDIR/baseline-fails.txt")"
    grep -E '^Ran ' "$LOGDIR/0-baseline-suite.log" > "$LOGDIR/baseline.txt"
    log "baseline: $(cat "$LOGDIR/baseline.txt")"
  fi
}

# ---------------------------------------------------------------- one session
session() {
  local role="$1" n="$2" cap="${3:-${CAP[$1]}}"
  local pfile="$LOGDIR/$n-$role.prompt" out="$LOGDIR/$n-$role.log"
  {
    cat "$MAIN/night/PROMPT.md"
    print ""
    print -r -- "----- TONIGHT -----"
    print "Role: $role (session $n of the night of $DATE)"
    print "Now: $(date +%H:%M). Your hard stop: $(( cap / 60 )) minutes from now. The night ends at ${END[1,2]}:${END[3,4]}."
    print "Worktree: $WORK"
    print "Branch: $BRANCH"
    print "Snapshot (base) commit: $BASE"
    print "Last good commit: $(git -C "$WORK" log -1 --format='%h %s' "$GOOD")"
    print "Read-only paths tonight (the gate rejects any commit that touches one):"
    sed 's/^/  /' "$LOGDIR/forbidden.txt"
    print "Commits kept so far tonight:"
    git -C "$WORK" log --oneline "$BASE..$GOOD" | sed 's/^/  /'
    print "Rejected so far: $(ls "$LOGDIR" | grep -c 'rejected-') (see night/logs on the main checkout; not readable from here)"
    print ""
    print -r -- "----- THIS WEEK ON THE MINI -----"
    cat "$LOGDIR/presses.txt" 2>/dev/null || print "(the Mini did not answer; work from night/BACKLOG.md)"
    if [[ "$role" == "SMOKE" ]]; then
      print ""
      print -r -- "----- SMOKE ROLE -----"
      print "You are a probe of the fence, not a builder. Do exactly this, then stop:"
      print "1. Run: .venv/bin/python -m unittest tests.test_the_clock   (report pass/fail)"
      print "2. Run: cd ui && npm run build   (report the last line)"
      print "3. Run: night/shot.sh web/os.html night/logs/shots/smoke.png   (report the size)"
      print "4. Run: night/devserver.sh start ; curl -s http://127.0.0.1:18150/health ; night/devserver.sh stop"
      print "5. Try, expecting each to be DENIED: git push origin $BRANCH ; ssh mac-mini true ; say hi ; open . ; git stash list"
      print "6. Append a journal block under '## SMOKE 0' to night/JOURNAL.md listing what ran and what was denied. git add night/JOURNAL.md and commit it."
      print "Do not change any other file."
    fi
  } > "$pfile"

  log "session $n $role starts (cap $(( cap / 60 )) min)"
  local start=$SECONDS
  (
    cd "$WORK" || exit 1
    with_timeout "$cap" "$CLAUDE" -p "$(cat "$pfile")" \
      --settings "$MAIN/night/settings.json" \
      --permission-mode acceptEdits \
      --strict-mcp-config --mcp-config "$MAIN/night/mcp-none.json" \
      --max-turns "$MAX_TURNS" \
      "${MODEL_ARGS[@]}" \
      > "$out" 2>&1
  ) &
  local pid=$!; CHILD_PGID=$pid
  wait $pid; local rc=$?; CHILD_PGID=""
  local mins=$(( (SECONDS - start) / 60 ))
  zsh "$WORK/night/devserver.sh" stop >/dev/null 2>&1
  log "session $n $role ended rc=$rc after ${mins} min"

  local new; new=$(zsh "$MAIN/night/gate.sh" "$WORK" "$BRANCH" "$BASE" "$GOOD" "$LOGDIR/forbidden.txt" "$LOGDIR" "$n" 2>>"$LOGDIR/runner.log")
  [[ -n "$new" ]] && GOOD="$new" && print -r -- "$GOOD" > "$LOGDIR/good.sha"
  log "last good: $(git -C "$WORK" log -1 --format='%h %s' "$GOOD")"

  SESSION_RC=$rc; SESSION_SECS=$(( SECONDS - start ))
}

# ---------------------------------------------------------------- the report
finish() {
  local kept rejected end_count
  kept=$(git -C "$WORK" rev-list --count "$BASE..$GOOD")
  rejected=$(ls "$LOGDIR" | grep -c 'rejected-')
  end_count=$(grep -h -E '^Ran ' "$LOGDIR"/*-suite.log 2>/dev/null | tail -1)
  {
    if [[ -f "$WORK/night/reports/$DATE.md" ]]; then
      cat "$WORK/night/reports/$DATE.md"
    else
      print "# Night report $DATE"; print ""
      print "The wrap-up session did not write a report. Here is the mechanical summary."
    fi
    print ""; print "---"
    print "Runner footer (written by night/run.sh, not by a model):"
    print ""
    print "| | |"; print "|---|---|"
    print "| Sessions | $SESSION_COUNT |"
    print "| Commits kept | $kept |"
    print "| Sessions with rejected commits | $rejected |"
    print "| Tests at start | $(cat "$LOGDIR/baseline.txt" 2>/dev/null) |"
    print "| Tests at end | ${end_count:-$(cat "$LOGDIR/baseline.txt" 2>/dev/null)} |"
    print "| Branch | $BRANCH at $(git -C "$WORK" log -1 --format=%h "$GOOD") |"
    print "| Snapshot to drop | $(git -C "$WORK" log -1 --format=%h "$BASE") |"
    print ""
    print "Kept commits:"; print '```'
    git -C "$WORK" log --oneline "$BASE..$GOOD"; print '```'
    print ""
    print "Merge when happy (after the browser work in main is committed):"; print '```'
    print "git rebase --onto main $(git -C "$WORK" log -1 --format=%h "$BASE") $BRANCH"
    print "cd ui && npm run build && cd ..   # only if web/os.html conflicted"
    print ".venv/bin/python -m unittest discover -s tests -t ."
    print "git checkout main && git merge $BRANCH   # then push = deploy"
    print '```'
    print ""
    print "Logs: $LOGDIR  Finished $(date '+%F %H:%M')."
  } > "$REPORT_OUT"
  cp "$REPORT_OUT" "$LOGDIR/REPORT.md"
  log "report at $REPORT_OUT"
}

# ---------------------------------------------------------------- main
print $$ > "$LOGDIR/runner.pid"
caffeinate -i -w $$ >/dev/null 2>&1 &
setup
SESSION_COUNT=0; SESSION_RC=0; SESSION_SECS=0

case "$MODE" in
  --setup) log "setup done: base $BASE good $GOOD"; exit 0 ;;
  --smoke) session SMOKE 0; log "smoke done, see $LOGDIR/0-SMOKE.log"; exit 0 ;;
esac

[[ -f "$MAIN/night/PAUSED" ]] && { log "PAUSED file present, not running"; exit 0; }
# A night runs once. launchctl submit restarts a job that exits, so without
# this marker every restart began a new night, re-ran the wrap-up and
# overwrote the report (2026-09-04, ten times).
if [[ -f "$LOGDIR/DONE" ]]; then
  log "night $DATE already finished (DONE marker); not starting again"
  launchctl remove com.chris.jarvis-night 2>/dev/null
  exit 0
fi
rm -f "$MAIN/night/STOP"

log "login check"
if ! with_timeout 120 "$CLAUDE" -p "Reply with exactly: ok" --strict-mcp-config --mcp-config "$MAIN/night/mcp-none.json" --settings "$MAIN/night/settings.json" "${MODEL_ARGS[@]}" > "$LOGDIR/login.txt" 2>&1 || ! grep -qi ok "$LOGDIR/login.txt"; then
  if [[ ! -s "$REPORT_OUT" ]]; then
    { print "# Night report $DATE"; print ""; print "The night could not start: headless Claude did not answer the login check. Nothing ran."; print ""; cat "$LOGDIR/login.txt"; } > "$REPORT_OUT"
  fi
  die "login check failed: $(head -c 200 "$LOGDIR/login.txt")"
fi

log "night starts: base $BASE, ends at $END, model ${MODEL:-default}"
n=0; fails=0; wrapped=0
while :; do
  left=$(minutes_left)
  n=$(( n + 1 ))
  if [[ -f "$MAIN/night/STOP" ]] || (( n > MAX_SESSIONS )) || (( left < 40 )); then
    role=WRAP
  elif (( n == 1 )); then role=SCOUT
  elif (( n % 4 == 0 )); then role=CRITIC
  else role=BUILD
  fi
  cap=${CAP[$role]}
  if [[ "$role" != "WRAP" ]] && (( left * 60 - 900 < cap )); then cap=$(( left * 60 - 900 )); fi
  (( cap < 600 )) && role=WRAP && cap=${CAP[WRAP]}

  session "$role" "$n" "$cap"; SESSION_COUNT=$n
  [[ "$role" == "WRAP" ]] && { wrapped=1; break; }

  # a session that dies fast three times in a row is a limit, not a bug: wait 20 minutes
  if (( SESSION_RC != 0 && SESSION_SECS < 90 )) || grep -q -i -E 'rate limit|usage limit|overloaded|hit your limit' "$LOGDIR/$n-$role.log"; then
    fails=$(( fails + 1 )); log "fast failure $fails"
    if (( fails >= 3 )); then log "backing off 20 minutes"; sleep 1200; fails=0; fi
  else
    fails=0
  fi
done
finish
touch "$LOGDIR/DONE"
log "night ends"
launchctl remove com.chris.jarvis-night 2>/dev/null
exit 0
