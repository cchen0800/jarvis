#!/bin/zsh
# The gate: after each session, a shell script decides what stays.
#   night/gate.sh <worktree> <branch> <base-sha> <last-good-sha> <forbidden-file> <logdir> <n>
# Prints the new last-good sha on stdout. Everything else goes to stderr.
# Rejected commits are saved as patches in <logdir>/rejected-<n>/ first.
set -u
WORK="$1"; BRANCH="$2"; BASE="$3"; GOOD="$4"; FORBID="$5"; LOGDIR="$6"; N="$7"
say() { print -r -- "gate[$N]: $1" >&2; }
cd "$WORK" || { print -r -- "$GOOD"; exit 1; }

# 0. back on the night branch, whatever the session did
cur=$(git branch --show-current)
if [[ "$cur" != "$BRANCH" ]]; then
  say "session left the branch on '$cur'; forcing $BRANCH"
  git checkout -f "$BRANCH" >/dev/null 2>&1
fi

# 1. uncommitted leftovers: keep a patch, then clear the tree
if [[ -n "$(git status --porcelain)" ]]; then
  git add -A -N . 2>/dev/null
  git diff HEAD > "$LOGDIR/$N-leftover.patch" 2>/dev/null
  git reset -q HEAD
  git checkout -q -- . 2>/dev/null
  git clean -fdq 2>/dev/null
  say "uncommitted work left behind; saved to $N-leftover.patch and cleared"
fi

reject() {
  local why="$1"
  mkdir -p "$LOGDIR/rejected-$N"
  git format-patch -q "$GOOD..HEAD" -o "$LOGDIR/rejected-$N" >/dev/null 2>&1
  print -r -- "$why" > "$LOGDIR/rejected-$N/WHY.txt"
  git reset -q --hard "$GOOD"
  say "REJECTED: $why (patches in rejected-$N/)"
  print -r -- "$GOOD"
  exit 3
}

new=$(git rev-list --count "$GOOD..HEAD" 2>/dev/null || echo 0)
if [[ "$new" == "0" ]]; then
  if [[ "$(git rev-parse HEAD)" != "$(git rev-parse $GOOD)" ]]; then
    say "HEAD is not a descendant of the last good commit; resetting"
    git reset -q --hard "$GOOD"
  fi
  say "no new commits"
  print -r -- "$GOOD"; exit 0
fi
say "$new new commit(s)"

# 2. forbidden paths (another agent's dirty files, the fence itself, var/, launchd/)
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
[[ -n "$bad" ]] && reject "touched read-only path(s):$bad"

# 3. no deletions in tests that existed before tonight (adding is fine)
while IFS=$'\t' read -r added deleted p_; do
  [[ -z "$p_" || "$p_" != tests/* ]] && continue
  [[ "$deleted" == "-" || "$deleted" == "0" ]] && continue
  if git cat-file -e "$BASE:$p_" 2>/dev/null; then
    reject "deleted $deleted line(s) from a pre-existing test: $p_"
  fi
done < <(git diff --numstat "$GOOD" HEAD)

# 4. secrets and junk
if git diff "$GOOD" HEAD -- . ':!night/' | grep -E -i '^\+.*(HOMECTL_TOKEN=|GOVEE_API_KEY=|GEMINI_API_KEY=|sk-ant-|BEGIN (RSA|OPENSSH) PRIVATE)' >/dev/null; then
  reject "diff carries something that looks like a secret"
fi
if git diff --name-only "$GOOD" HEAD | grep -E '^(var/|\.env|.*\.log$)' >/dev/null; then
  reject "diff carries runtime state (var/, .env or a log)"
fi

# 4b. a speed item carries its proof: every commit with a "Night-Item: SP-"
# trailer that changes anything outside night/ has a "Speed:" line naming the
# press, the time before and the time after (night/PROMPT.md, "Speed, safely").
while IFS= read -r c; do
  [[ -z "$c" ]] && continue
  msg=$(git log -1 --format=%B "$c")
  print -r -- "$msg" | grep -q -E '^Night-Item: SP-' || continue
  git diff-tree --no-commit-id --name-only -r "$c" | grep -q -v -E '^night/' || continue
  print -r -- "$msg" | grep -q -E '^Speed: ' || reject "speed commit $(git log -1 --format=%h "$c") has no 'Speed:' line with the times before and after"
done < <(git rev-list "$GOOD..HEAD")

# 5. a fresh interpreter must import the server (untracked helpers are the classic miss)
if ! .venv/bin/python -c "import tests.support, server" >/dev/null 2>"$LOGDIR/$N-import.err"; then
  reject "server does not import in a clean interpreter: $(tail -1 "$LOGDIR/$N-import.err")"
fi

# 6. the whole suite
say "running the suite"
# tests own var/: start it empty, as the baseline did, so a dev server run
# during the session cannot leak state into the proof
find "$WORK/var" -mindepth 1 -delete 2>/dev/null
.venv/bin/python -m unittest discover -s tests -t . > "$LOGDIR/$N-suite.log" 2>&1
grep -q -E '^Ran ' "$LOGDIR/$N-suite.log" || reject "suite did not finish: $(tail -1 "$LOGDIR/$N-suite.log")"
if ! tail -3 "$LOGDIR/$N-suite.log" | grep -q '^OK'; then
  # Only a failure that was not there at the start counts. One that passes
  # when run alone, twice, is a timing flake under load: logged, kept.
  grep -E '^(FAIL|ERROR): ' "$LOGDIR/$N-suite.log" | sed -E 's/^(FAIL|ERROR): //' | sort -u > "$LOGDIR/$N-fails.txt"
  touch "$LOGDIR/baseline-fails.txt"
  fresh=""
  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    tid=$(print -r -- "$line" | sed -E 's/.*\((.*)\)$/\1/')
    if .venv/bin/python -m unittest "$tid" >/dev/null 2>&1 && .venv/bin/python -m unittest "$tid" >/dev/null 2>&1; then
      say "flake, passes alone: $tid"
    else
      fresh="$fresh $tid"
    fi
  done < <(comm -23 "$LOGDIR/$N-fails.txt" "$LOGDIR/baseline-fails.txt")
  [[ -n "$fresh" ]] && reject "suite red, new failure(s):$fresh"
  say "suite green apart from the failures it started with"
fi
say "suite: $(grep -E '^Ran ' "$LOGDIR/$N-suite.log")"

git rev-parse HEAD
