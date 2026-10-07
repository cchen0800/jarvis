#!/bin/zsh
# The gate: after each session, a shell script decides what stays.
#   gameloop/gate.sh <worktree> <branch> <base-sha> <last-good-sha> <forbidden-file> <logdir> <n> <state-dir> <mode>
# It prints the new last-good sha on stdout. Everything else goes to stderr.
#
# mode is one of:
#   session   a model's commits. Every rule holds. A failure saves the commits
#             as patches in <logdir>/rejected-<n>/ with WHY.txt, and resets
#             the branch to the last good commit. Exit 3.
#   between   a person's commits, made between two runs. The rules about
#             read-only paths and old tests do not hold, the checks do. A
#             failure resets nothing. Exit 3.
#   all       every check on the branch as it is, new commits or not. Resets
#             nothing.
#
# The island's own checks join the gate when their file first exists, and a
# check that was there at the last good commit may not go away. BAR.md says
# what each check must prove. Do not name a zsh variable `path`: it is PATH.
set -u
WORK="$1"; BRANCH="$2"; BASE="$3"; GOOD="$4"; FORBID="$5"; LOGDIR="$6"; N="$7"; STATE="$8"; MODE="${9:-session}"
FENCE="$(cd "$(dirname "$0")" && pwd)"
PY="$WORK/.venv/bin/python"
say() { print -r -- "gate[$N]: $1" >&2; }
cd "$WORK" || { print -r -- "$GOOD"; exit 1; }

if [[ "$MODE" == "session" ]]; then
  # 0. back on the loop's branch, whatever the session did
  cur=$(git branch --show-current)
  if [[ "$cur" != "$BRANCH" ]]; then
    say "the session left the branch on '$cur'; forcing $BRANCH"
    git checkout -f "$BRANCH" >/dev/null 2>&1
  fi
  # 1. work that was not committed: keep a patch, then clear the tree
  if [[ -n "$(git status --porcelain)" ]]; then
    git add -A -N . 2>/dev/null
    git diff HEAD > "$LOGDIR/$N-leftover.patch" 2>/dev/null
    git reset -q HEAD
    git checkout -q -- . 2>/dev/null
    git clean -fdq 2>/dev/null
    say "work that was not committed; saved to $N-leftover.patch and cleared"
  fi
elif [[ -n "$(git status --porcelain)" ]]; then
  say "the tree has changes that are not committed; commit them or clear them first"
  print -r -- "$GOOD"; exit 3
fi

# reject <why> [log-file]: the reason, and the end of the log that shows it
reject() {
  local why="$1" shown="${2:-}"
  mkdir -p "$LOGDIR/rejected-$N"
  { print -r -- "$why"; [[ -n "$shown" && -f "$shown" ]] && { print ""; tail -40 "$shown"; } } > "$LOGDIR/rejected-$N/WHY.txt"
  if [[ "$MODE" == "session" ]]; then
    git format-patch -q "$GOOD..HEAD" -o "$LOGDIR/rejected-$N" >/dev/null 2>&1
    git reset -q --hard "$GOOD"
    git clean -fdq 2>/dev/null
    say "THROWN OUT: $why (patches in rejected-$N/)"
  else
    say "FAILED: $why (nothing was reset; see rejected-$N/WHY.txt)"
  fi
  print -r -- "$GOOD"
  exit 3
}

new=$(git rev-list --count "$GOOD..HEAD" 2>/dev/null || echo 0)
if [[ "$new" == "0" && "$MODE" != "all" ]]; then
  if [[ "$(git rev-parse HEAD)" != "$(git rev-parse "$GOOD")" ]]; then
    say "HEAD does not come after the last good commit; resetting"
    [[ "$MODE" == "session" ]] && git reset -q --hard "$GOOD"
  fi
  say "no new commits"
  print -r -- "$GOOD"; exit 0
fi
say "$new new commit(s), mode $MODE"

if [[ "$MODE" == "session" ]]; then
  # 2. read-only paths: the fence itself, the plan, the room's own files
  touched=$(git diff --name-only "$GOOD" HEAD)
  bad=""
  while IFS= read -r p; do
    [[ -z "$p" ]] && continue
    while IFS= read -r f; do
      [[ -z "$f" ]] && continue
      if [[ "$f" == */ ]]; then [[ "$p" == "$f"* ]] && bad="$bad $p"
      else [[ "$p" == "$f" ]] && bad="$bad $p"; fi
    done < "$FORBID"
  done <<< "$touched"
  [[ -n "$bad" ]] && reject "it changed read-only path(s):$bad"

  # 3. a test that was there when the loop started may gain lines, never lose them
  while IFS=$'\t' read -r added deleted p_; do
    [[ -z "$p_" || "$p_" != tests/* ]] && continue
    [[ "$deleted" == "-" || "$deleted" == "0" ]] && continue
    if git cat-file -e "$BASE:$p_" 2>/dev/null; then
      reject "it took $deleted line(s) out of a test that was there before the loop: $p_"
    fi
  done < <(git diff --numstat "$GOOD" HEAD)
fi

# 4. keys and junk
if git diff "$GOOD" HEAD | grep -E -i '^\+.*(HOMECTL_TOKEN=.|GOVEE_API_KEY=.|GEMINI_API_KEY=.|sk-ant-|BEGIN (RSA|OPENSSH) PRIVATE)' >/dev/null; then
  reject "the change holds something that looks like a key"
fi
if git diff --name-only "$GOOD" HEAD | grep -E '^(var/|\.env|.*\.log$)' >/dev/null; then
  reject "the change holds the machine's own state (var/, .env or a log)"
fi

# 5. a check that was there may not go away
CHECKS=(design/village/map_check.mjs design/village/life_check.mjs design/village/build_theme.py design/village/bench.sh
  tools/island_story_check.py tools/island_sim.py tools/island_rpa.mjs)
for c in $CHECKS; do
  if git cat-file -e "$GOOD:$c" 2>/dev/null && [[ ! -f "$c" ]]; then reject "a check went away: $c"; fi
done

# The heavy checks take turns across lanes: two test runs or two test players
# at once slow each other down, and a check with a time limit then fails for
# no fault of the work. The lock is a folder, and holds the pid that owns it.
LOCK="${ISLAND_LOCK:-}"
if [[ -n "$LOCK" ]]; then
  until mkdir "$LOCK" 2>/dev/null; do
    owner=$(cat "$LOCK/pid" 2>/dev/null)
    [[ -n "$owner" ]] && ! kill -0 "$owner" 2>/dev/null && rm -rf "$LOCK"
    sleep 5
  done
  print -r -- $$ > "$LOCK/pid"
  trap 'rm -rf "$LOCK"' EXIT
  say "has the turn for the heavy checks"
fi

# Nothing of a session may still run, and the tests start with an empty var/,
# as the first test run did.
[[ -f gameloop/serve.sh ]] && zsh gameloop/serve.sh stop >/dev/null 2>&1
find "$WORK/var" -mindepth 1 -delete 2>/dev/null

# Words only: a change that touches nothing but the story and the game's own
# notes (design/village/story/, design/village/game/) cannot break the room's
# code or the TV page. It skips the server, the 2,700 unit tests and the TV
# checks, and runs the island's own tests and checks.
WORDS=0
if [[ "$MODE" != "all" ]]; then
  WORDS=1
  while IFS= read -r p; do
    [[ -z "$p" ]] && continue
    [[ "$p" == design/village/story/* || "$p" == design/village/game/* ]] || { WORDS=0; break; }
  done <<< "$(git diff --name-only "$GOOD" HEAD)"
fi

if (( WORDS )); then
  say "words only: the island's own tests"
  if ! "$PY" "$FENCE/suite.py" "$WORK" "$LOGDIR/$N-suite.log" --baseline "$STATE/baseline.json" --pattern 'test_island*.py' > "$LOGDIR/$N-island-tests.json" 2>"$LOGDIR/$N-suite.err"; then
    reject "the island's tests: $(cat "$LOGDIR/$N-island-tests.json")" "$LOGDIR/$N-suite.log"
  fi
  say "island tests: $(cat "$LOGDIR/$N-island-tests.json")"
else
  # 6. a fresh Python must load the server (a helper that was never added to git is the usual miss)
  if ! "$PY" -c "import tests.support, server" >/dev/null 2>"$LOGDIR/$N-import.err"; then
    reject "the server does not load in a fresh Python: $(tail -1 "$LOGDIR/$N-import.err")" "$LOGDIR/$N-import.err"
  fi

  # 7. the unit tests: no test fails that passed when the loop started, and none went missing
  say "running the unit tests"
  if ! "$PY" "$FENCE/suite.py" "$WORK" "$LOGDIR/$N-suite.log" --baseline "$STATE/baseline.json" > "$LOGDIR/$N-suite.json" 2>"$LOGDIR/$N-suite.err"; then
    reject "the unit tests: $(cat "$LOGDIR/$N-suite.json")" "$LOGDIR/$N-suite.log"
  fi
  say "unit tests: $(cat "$LOGDIR/$N-suite.json")"
fi
find "$WORK/var" -mindepth 1 -delete 2>/dev/null

# 8. the island's own checks. run_check <name> <file that turns it on> <seconds> <command...>
run_check() {
  local name="$1" need="$2" secs="$3"; shift 3
  [[ -f "$need" ]] || { say "check $name: not built yet"; return 0; }
  say "check $name"
  perl -e 'my $t = shift; setpgrp(0,0); my $pid = fork; if (!$pid) { exec @ARGV or die "exec: $!" }
    $SIG{ALRM} = sub { $SIG{TERM} = "IGNORE"; kill "TERM", -getpgrp(); sleep 3; kill "KILL", $pid; exit 124 };
    alarm $t; waitpid($pid, 0); exit(($? >> 8) || ($? & 127 ? 128 + ($? & 127) : 0));' \
    "$secs" "$@" > "$LOGDIR/$N-check-$name.log" 2>&1
  local rc=$?
  (( rc == 0 )) || reject "the check '$name' failed (exit $rc): $*" "$LOGDIR/$N-check-$name.log"
}
if (( ! WORDS )); then
run_check map   design/village/map_check.mjs  60  node design/village/map_check.mjs
run_check life  design/village/life_check.mjs 120 node design/village/life_check.mjs 600
fi

# The TV page is built from its parts. The page in git must be the page a
# fresh build gives, or a TV would get an old one.
if (( ! WORDS )) && [[ -f design/village/build_theme.py ]]; then
  say "check theme (the built TV page)"
  if ! python3 design/village/build_theme.py > "$LOGDIR/$N-check-theme.log" 2>&1; then
    git checkout -q -- . 2>/dev/null
    reject "the TV page does not build" "$LOGDIR/$N-check-theme.log"
  fi
  if ! git diff --quiet -- design/screensavers/78-smiski-town.html; then
    git diff --stat -- design/screensavers/78-smiski-town.html >> "$LOGDIR/$N-check-theme.log" 2>&1
    git checkout -q -- . 2>/dev/null
    reject "the TV page in git is not what a fresh build gives: run python3 design/village/build_theme.py and commit design/screensavers/78-smiski-town.html" "$LOGDIR/$N-check-theme.log"
  fi
  git checkout -q -- . 2>/dev/null
fi

# What one frame of the TV page costs on this laptop, at 3840 by 2160. A bench
# that cannot run (no graphics card to be had) is said out loud and let by.
if (( ! WORDS )) && [[ -f design/village/bench.sh ]]; then
  say "check frame (the cost of one frame)"
  sh design/village/bench.sh 200 2 > "$LOGDIR/$N-check-frame.log" 2>&1
  draw=$(python3 -c 'import json,sys
try: print(json.loads(sys.stdin.read().strip().splitlines()[-1])["draw"])
except Exception: print("")' < "$LOGDIR/$N-check-frame.log")
  if [[ -z "$draw" ]]; then say "check frame: the bench could not run; let by"
  elif python3 -c "import sys; sys.exit(0 if float('$draw') <= 8.0 else 1)"; then say "check frame: $draw ms"
  else reject "one frame of the TV page costs $draw ms at 3840 by 2160 on the laptop; the limit is 8" "$LOGDIR/$N-check-frame.log"
  fi
fi

run_check story tools/island_story_check.py 300 "$PY" tools/island_story_check.py
run_check sim   tools/island_sim.py         600 "$PY" tools/island_sim.py --gate
run_check phone tools/island_rpa.mjs        900 node tools/island_rpa.mjs --gate
[[ -f gameloop/serve.sh ]] && zsh gameloop/serve.sh stop >/dev/null 2>&1
find "$WORK/var" -mindepth 1 -delete 2>/dev/null
if [[ -n "$(git status --porcelain)" ]]; then
  say "a check left files behind; clearing them"
  git checkout -q -- . 2>/dev/null; git clean -fdq 2>/dev/null
fi

say "all checks pass"
git rev-parse HEAD
