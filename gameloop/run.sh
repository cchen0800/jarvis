#!/bin/zsh
# The runner of the loop that builds Smiski Island. gameloop/README.md is the
# plain version. It is night/run.sh with a list of its own and checks of its
# own, and it goes on over many runs.
#
#   zsh gameloop/run.sh            run sessions until the list is done, the hours are up, or STOP
#   zsh gameloop/run.sh --setup    make the lane's own copy of the repo and test it, no model
#   zsh gameloop/run.sh --gate     setup, then run every check once on the branch as it is, no model
#   zsh gameloop/run.sh --smoke    setup, then one short session that tries the fence
#
#   ISLAND_LANE=story       run a lane beside the main one (see "Lanes" below)
#   ISLAND_HOURS=8          how long one run may last
#   ISLAND_MAX_SESSIONS=14  how many sessions one run may hold
#   ISLAND_MODEL=...        a model for the sessions (default: the account's own)
#
# Lanes. The main lane works in ~/dev/by-domain/personal/jarvis-island on
# island/build and takes any item. A lane works in a copy of its own
# (jarvis-island-<lane>, branch island/<lane>) and takes only its kind of
# item: the story lane takes STORY items, the tv lane the TV page's items,
# the look lane the L items (how beautiful the island is). ISLAND_ROLES and
# ISLAND_IDS change what a lane takes. A lane writes what it takes in its
# state folder ("takes"), and while its runner is alive the main lane reads
# that file and leaves those items alone. Before each
# session a lane merges the main lane's last good commit, and the main lane
# merges each lane's last good commit. The list of work merges item by item
# (merge_list.py), so two lanes that mark items near each other do not clash.
#
# Notes from Chris. A file put in ~/dev/by-domain/personal/jarvis-island.loop/inbox/
# becomes the first open item of the main lane before its next session.
#
# The shell owns the loop, the clock, the fence and the gate. A model owns one
# session at a time, and nothing outside its lane's copy of the repo.
set -u
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:$HOME/.local/bin"
export JARVIS_PROFILE=dev
unset HOMECTL_TOKEN BURSE_BIN 2>/dev/null

LANE="${ISLAND_LANE:-main}"
MAIN="${ISLAND_MAIN:-$HOME/dev/by-domain/personal/jarvis}"          # lends its .venv and ui/node_modules
HOME_WORK="$HOME/dev/by-domain/personal/jarvis-island"              # the main lane's copy of the repo
ROOT="${ISLAND_STATE:-$HOME/dev/by-domain/personal/jarvis-island.loop}"   # logs and marks, outside every repo
typeset -A LANE_PORT LANE_ROLES LANE_IDS
LANE_PORT=(main 18160 story 18161 tv 18162 look 18163)
LANE_ROLES=(story "STORY")                      # the roles a lane takes
LANE_IDS=(tv '^(T02[1-4]|T022[b-z]|T07[456]|FT[0-9]+)$' look '^(L[0-9]+[a-z]?|FL[0-9]+)$')   # or the ids
if [[ "$LANE" == "main" ]]; then
  WORK="${ISLAND_WORK:-$HOME_WORK}"; STATE="$ROOT"; BRANCH="${ISLAND_BRANCH:-island/build}"
else
  WORK="${ISLAND_WORK:-$HOME_WORK-$LANE}"; STATE="$ROOT/lanes/$LANE"; BRANCH="${ISLAND_BRANCH:-island/$LANE}"
fi
export ISLAND_PORT="${LANE_PORT[$LANE]:-18169}"
export ISLAND_LOCK="$ROOT/heavy.lock"     # the lanes take turns on the heavy checks (gate.sh)
TAKE_ROLES="${ISLAND_ROLES-${LANE_ROLES[$LANE]:-}}"; TAKE_IDS="${ISLAND_IDS-${LANE_IDS[$LANE]:-}}"
CLAUDE="${ISLAND_CLAUDE:-$HOME/.local/bin/claude}"
MODEL="${ISLAND_MODEL:-}"
HOURS="${ISLAND_HOURS:-8}"
MAX_TURNS="${ISLAND_MAX_TURNS:-400}"
MAX_SESSIONS="${ISLAND_MAX_SESSIONS:-14}"
REVIEW_EVERY="${ISLAND_REVIEW_EVERY:-5}"
typeset -A CAP; CAP=(PLAN 2400 BUILD 3000 STORY 2700 PLAY 2700 REVIEW 2700 AUDIT 3000 WRAP 900 SMOKE 480)
FENCE_FILES=(run.sh gate.sh suite.py merge_list.py PROMPT.md BAR.md settings.json mcp-none.json serve.sh serve.py stop.sh README.md)

# ---------------------------------------------------------------- the frozen fence
# A run uses a copy of the fence that no session can reach by a path it
# knows, taken when the run starts. So a change a session makes to these
# files cannot change the run that judges it.
if [[ -z "${ISLAND_FENCE:-}" ]]; then
  HERE="$(cd "$(dirname "$0")" && pwd)"
  export ISLAND_RUN="${ISLAND_RUN:-$(date +%F-%H%M)}"
  export ISLAND_FENCE="$STATE/logs/$ISLAND_RUN/fence"
  export ISLAND_SRC="$(git -C "$HERE" rev-parse --show-toplevel)"
  mkdir -p "$ISLAND_FENCE" || exit 1
  for f in $FENCE_FILES; do cp "$HERE/$f" "$ISLAND_FENCE/$f" || exit 1; done
  # A session may edit its own lane's copy and nothing of the other lanes'.
  others=()
  for l in main story tv look; do
    [[ "$l" == "main" ]] && w="$HOME_WORK" || w="$HOME_WORK-$l"
    [[ "$w" == "$WORK" ]] || others+=("$w")
  done
  python3 - "$ISLAND_FENCE/settings.json" "$MAIN" "$WORK" "$ROOT" "$HOME" $others <<'PY' || exit 1
import json, sys
f, main, work, root, home, *others = sys.argv[1:]
text = open(f).read().replace("__MAIN__", main).replace("__WORK__", work).replace("__STATE__", root).replace("__HOME__", home)
s = json.loads(text)
deny = s["permissions"]["deny"]
at = deny.index("Edit(/__OTHERS__/**)")
deny[at:at + 1] = [f"Edit(/{w}/**)" for w in others]
open(f, "w").write(json.dumps(s, indent=2) + "\n")
PY
  exec zsh "$ISLAND_FENCE/run.sh" "$@"
fi
FENCE="$ISLAND_FENCE"; RUN="$ISLAND_RUN"; SRC="$ISLAND_SRC"
LOGDIR="$STATE/logs/$RUN"
GAME="$WORK/design/village/game"
BACKLOG="$GAME/BACKLOG.md"
[[ "$LANE" == "main" ]] && JOURNAL_NAME="JOURNAL.md" || JOURNAL_NAME="JOURNAL-$LANE.md"
[[ "$LANE" == "main" ]] && REPORT_NAME="$RUN" || REPORT_NAME="$RUN-$LANE"
REPORT_OUT="$HOME/context/overnight/reports/$REPORT_NAME-island.md"
MODE="${1:-run}"
mkdir -p "$LOGDIR" "$STATE/tries" "$ROOT/inbox/done" "$(dirname "$REPORT_OUT")"
log() { print -r -- "$(date '+%F %T') [$LANE] $1" | tee -a "$LOGDIR/runner.log" >&2; }
die() { log "FATAL: $1"; rm -f "$STATE/runner.pid"; exit 1; }
fence_sum() { cat "$FENCE"/*(.) | shasum | cut -d' ' -f1; }
FENCE_SUM="$(fence_sum)"

# with_timeout <seconds> <cmd...>: the command runs in a process group of its
# own, and the group's number goes into $PGID_FILE. At the limit the whole
# group gets TERM, then the child gets KILL. Exit 124.
with_timeout() {
  perl -e '
    my $t = shift @ARGV; setpgrp(0, 0);
    if ($ENV{PGID_FILE}) { open(my $f, ">", $ENV{PGID_FILE}); print $f $$; close $f; }
    my $pid = fork; if (!$pid) { exec @ARGV or die "exec failed: $!" }
    $SIG{ALRM} = sub { $SIG{TERM} = "IGNORE"; kill "TERM", -getpgrp(); sleep 5; kill "KILL", $pid; exit 124 };
    alarm $t; waitpid($pid, 0); exit(($? >> 8) || ($? & 127 ? 128 + ($? & 127) : 0));
  ' "$@"
}
# slept_since <epoch>: did the Mac sleep after that time? A closed lid stops
# a session through no fault of its item, so that try must not count.
slept_since() {
  local s; s=$(sysctl -n kern.sleeptime 2>/dev/null | sed -n -E 's/^\{ sec = ([0-9]+),.*/\1/p')
  [[ "$s" == <-> ]] && (( s >= $1 ))
}
# Whatever a session left running (a server, a browser) goes with it.
sweep() {
  local g; g=$(cat "$LOGDIR/pgid" 2>/dev/null)
  [[ -n "$g" ]] && kill -TERM -- "-$g" 2>/dev/null
  [[ -f "$WORK/gameloop/serve.sh" ]] && zsh "$WORK/gameloop/serve.sh" stop >/dev/null 2>&1
  rm -f "$LOGDIR/pgid"
}

END_EPOCH=$(( $(date +%s) + ${HOURS%.*} * 3600 ))
minutes_left() { echo $(( (END_EPOCH - $(date +%s)) / 60 )); }

on_term() {
  log "runner told to stop"; sweep; rm -f "$STATE/runner.pid"
  [[ "$(cat "$ISLAND_LOCK/pid" 2>/dev/null)" == "$$" ]] && rm -rf "$ISLAND_LOCK"
  exit 143
}
trap on_term TERM INT

# ---------------------------------------------------------------- the list of work
item_id() { print -r -- "$1" | sed -E 's/^- \[ \] ([A-Za-z0-9]+) .*/\1/'; }
item_role() {
  local r; r=$(print -r -- "$1" | sed -E 's/^- \[ \] [A-Za-z0-9]+ ([A-Z]+) .*/\1/')
  case "$r" in PLAN|BUILD|STORY|PLAY|REVIEW) echo "$r" ;; *) echo BUILD ;; esac
}
# takes <roles> <ids-regex> <item line>: is the item of that kind?
takes() {
  local roles="$1" ids="$2" line="$3" role id
  role=$(item_role "$line"); id=$(item_id "$line")
  [[ -n "$roles" && " $roles " == *" $role "* ]] && return 0
  [[ -n "$ids" ]] && print -r -- "$id" | grep -q -E "$ids" && return 0
  return 1
}
# The lanes whose runner is alive now, other than this one.
live_lanes() {
  local d l
  for d in "$ROOT"/lanes/*(N/); do
    l=${d:t}; [[ "$l" == "$LANE" ]] && continue
    kill -0 "$(cat "$d/runner.pid" 2>/dev/null || echo 1)" 2>/dev/null && print -r -- "$l"
  done
}
# Is the item this lane's to take?
mine() {
  local line="$1" l
  if [[ "$LANE" != "main" ]]; then takes "$TAKE_ROLES" "$TAKE_IDS" "$line"; return; fi
  local t
  for l in $(live_lanes); do
    t=$(cat "$ROOT/lanes/$l/takes" 2>/dev/null || print -r -- "${LANE_ROLES[$l]:-}|${LANE_IDS[$l]:-}")
    takes "${t%%|*}" "${t#*|}" "$line" && return 1
  done
  return 0
}
first_open() {
  local line
  grep -E '^- \[ \] ' "$BACKLOG" 2>/dev/null | while IFS= read -r line; do
    mine "$line" && { print -r -- "$line"; return; }
  done
}
open_count() { local c; c=$(grep -c -E '^- \[ \] ' "$BACKLOG" 2>/dev/null); echo "${c:-0}"; }
done_count() { local c; c=$(grep -c -E '^- \[x\] ' "$BACKLOG" 2>/dev/null); echo "${c:-0}"; }

# ---------------------------------------------------------------- setup
setup() {
  [[ -x "$CLAUDE" ]] || die "no claude at $CLAUDE"
  [[ -x "$MAIN/.venv/bin/python" ]] || die "no .venv in $MAIN"

  if [[ ! -d "$WORK/.git" && ! -f "$WORK/.git" ]]; then
    # A lane starts from the main lane's last good commit.
    local from=HEAD
    [[ "$LANE" != "main" ]] && from=$(cat "$ROOT/good.sha" 2>/dev/null || echo HEAD)
    if git -C "$SRC" show-ref --verify --quiet "refs/heads/$BRANCH"; then
      git -C "$SRC" worktree add "$WORK" "$BRANCH" >/dev/null 2>&1 || die "worktree add failed"
    else
      git -C "$SRC" worktree add -b "$BRANCH" "$WORK" "$from" >/dev/null 2>&1 || die "worktree add -b failed"
    fi
    log "the lane's copy: $WORK on $BRANCH, from $(git -C "$WORK" log -1 --format='%h %s')"
  fi
  [[ "$(git -C "$WORK" branch --show-current)" == "$BRANCH" ]] || die "$WORK is not on $BRANCH"
  # The copy's own git config sends every remote address (GitHub in any
  # form, the Mini) to a path that cannot exist, so a push and a fetch both
  # die inside it. The main checkout's remotes stay as they are: this lives
  # in the copy's own config file.
  git -C "$WORK" config extensions.worktreeConfig true
  git -C "$WORK" config --worktree --unset-all url./nonexistent/no-push-from-the-loop/.insteadOf 2>/dev/null
  for u in https://github.com/ git@github.com: ssh://github.com/ ssh:// mac-mini chris@; do
    git -C "$WORK" config --worktree --add url./nonexistent/no-push-from-the-loop/.insteadOf "$u"
  done
  git -C "$WORK" push --dry-run origin "$BRANCH" >/dev/null 2>&1 && die "the lane's copy can still push; refusing to run"
  # The list of work merges item by item. A checkout with no such driver
  # (Chris's own) merges it as plain text, as before.
  local common; common=$(git -C "$WORK" rev-parse --git-common-dir)
  [[ "$common" != /* ]] && common="$WORK/$common"
  mkdir -p "$common/info"
  grep -q 'merge=islandlist' "$common/info/attributes" 2>/dev/null || print -r -- 'design/village/game/BACKLOG.md merge=islandlist' >> "$common/info/attributes"
  git -C "$WORK" config --worktree merge.islandlist.name "the island's list of work, item by item"
  git -C "$WORK" config --worktree merge.islandlist.driver "python3 $FENCE/merge_list.py %O %A %B"
  ln -sfn "$MAIN/.venv" "$WORK/.venv"
  [[ -d "$MAIN/ui/node_modules" ]] && ln -sfn "$MAIN/ui/node_modules" "$WORK/ui/node_modules"
  [[ -e "$WORK/.env" ]] && die "$WORK has a .env; the loop must hold no key"
  mkdir -p "$WORK/var"

  # What no session may change. A folder ends with a slash.
  print -l var/ launchd/ .git/ gameloop/ night/ BurseStage/ JarvisRemote/ \
    .env dev.sh guard.py watchdog.py design/GAME.md \
    tools/exam.py tools/trial.py tools/qa_persona.py tools/fixer.py \
    homectl/firetv.py homectl/livingtv.py homectl/lgtv.py | sort -u > "$STATE/forbidden.txt"

  # A lane shares the main lane's start and its first test run.
  if [[ "$LANE" != "main" ]]; then
    [[ -f "$STATE/base.sha" ]] || cp "$ROOT/base.sha" "$STATE/base.sha"
    [[ -f "$STATE/baseline.json" ]] || cp "$ROOT/baseline.json" "$STATE/baseline.json"
    print -r -- "$TAKE_ROLES|$TAKE_IDS" > "$STATE/takes"
  fi
  [[ -f "$STATE/base.sha" ]] || git -C "$WORK" rev-parse HEAD > "$STATE/base.sha"
  [[ -f "$STATE/good.sha" ]] || git -C "$WORK" rev-parse HEAD > "$STATE/good.sha"
  BASE=$(cat "$STATE/base.sha"); GOOD=$(cat "$STATE/good.sha")

  if [[ ! -f "$STATE/baseline.json" ]]; then
    log "the first test run, on $(git -C "$WORK" log -1 --format=%h "$BASE")"
    find "$WORK/var" -mindepth 1 -delete 2>/dev/null
    "$MAIN/.venv/bin/python" "$FENCE/suite.py" "$WORK" "$STATE/baseline-suite.log" > "$STATE/baseline.json.tmp" \
      || die "the first test run did not finish; see $STATE/baseline-suite.log"
    mv "$STATE/baseline.json.tmp" "$STATE/baseline.json"
    log "baseline: $(cat "$STATE/baseline.json")"
  fi

  # Commits made on the branch between runs are a person's. The checks still
  # run on them, the rule about read-only paths does not, and a failure stops
  # the run and resets nothing.
  if [[ "$(git -C "$WORK" rev-parse HEAD)" != "$GOOD" ]]; then
    log "commits made between runs: $(git -C "$WORK" rev-list --count "$GOOD..HEAD") to check"
    local new; new=$(zsh "$FENCE/gate.sh" "$WORK" "$BRANCH" "$BASE" "$GOOD" "$STATE/forbidden.txt" "$LOGDIR" 0 "$STATE" between 2>>"$LOGDIR/runner.log") \
      || die "the commits made between runs do not pass the checks; see $LOGDIR/runner.log"
    GOOD="$new"; print -r -- "$GOOD" > "$STATE/good.sha"
  fi
}

# ---------------------------------------------------------------- work from the other lanes
# merge_in <name> <sha>: merge another lane's last good commit. The island's
# quick checks run on the result; if the merge clashes or they fail, the
# branch goes back and that commit is not tried again.
# The files the TV page's build writes. A clash in one of them is no clash:
# the build writes them again after the merge.
BUILT=(design/screensavers/78-smiski-town.html livingroom/public/games/island.html
  livingroom/public/games/island.css livingroom/public/games/island.js)
take_lock() {
  until mkdir "$ISLAND_LOCK" 2>/dev/null; do
    local owner; owner=$(cat "$ISLAND_LOCK/pid" 2>/dev/null)
    [[ -n "$owner" ]] && ! kill -0 "$owner" 2>/dev/null && rm -rf "$ISLAND_LOCK"
    sleep 5
  done
  print -r -- $$ > "$ISLAND_LOCK/pid"
}
# settle <lane> <file...>: two lanes changed the same lines. Left alone, each
# lane leaves the other's work out from then on, so a short session settles
# the clash and keeps both sides. It may change only those files (and the
# built ones), and it leaves the merge for the runner to finish.
settle() {
  local name="$1"; shift
  local src=("$@") f out="$LOGDIR/merge-$name-settle.txt"
  log "the $name lane's work clashes with this lane in: ${src[*]}; a short session settles it"
  local prompt="A git merge is under way in this folder: the $name lane's work joins the $LANE lane.
These files hold clash markers: ${src[*]}.
Settle each clash so that the work of both sides stays. First read what each side meant: git log --merge -p -- <file>.
Rules: change only those files. Do not commit. Do not run git merge --abort, git reset, git checkout, git stash or git restore. Leave no <<<<<<< or >>>>>>> lines.
Then run these, and if one fails because of how you settled a clash, fix it in the same files:
python3 design/village/build_theme.py && node design/village/map_check.mjs && node design/village/life_check.mjs 120
End with one line: what you kept from each side."
  ( cd "$WORK" || exit 1; export PGID_FILE="$LOGDIR/pgid"
    with_timeout 1200 "$CLAUDE" -p "$prompt" --settings "$FENCE/settings.json" --permission-mode acceptEdits \
      --strict-mcp-config --mcp-config "$FENCE/mcp-none.json" --max-turns 80 ${MODEL:+--model "$MODEL"} > "$out" 2>&1 )
  sweep
  [[ "$(fence_sum)" == "$FENCE_SUM" ]] || die "the frozen fence changed while a clash was settled; stopping"
  git -C "$WORK" rev-parse -q --verify MERGE_HEAD >/dev/null || return 1
  for f in $src; do
    [[ -f "$WORK/$f" ]] || return 1
    grep -q -E '^(<<<<<<<|>>>>>>>)( |$)' "$WORK/$f" && return 1
  done
  local changed; changed=(${(f)"$(git -C "$WORK" diff --name-only)"})
  for f in $changed; do (( ${src[(Ie)$f]} || ${BUILT[(Ie)$f]} )) || return 1; done
  git -C "$WORK" add -- $src
}
merge_in() {
  local name="$1" sha="$2" refused="$STATE/refused-$1.sha"
  [[ -z "$sha" ]] && return 0
  git -C "$WORK" merge-base --is-ancestor "$sha" HEAD 2>/dev/null && return 0
  [[ "$(cat "$refused" 2>/dev/null)" == "$sha" ]] && return 0
  # The list keeps main's order on both sides (merge_list.py, ISLAND_LIST_FRAME).
  local frame=ours; [[ "$name" == main ]] && frame=theirs
  if ! ISLAND_LIST_FRAME=$frame git -C "$WORK" merge -q --no-edit -m "The $name lane's work joins the $LANE lane" "$sha" >>"$LOGDIR/runner.log" 2>&1; then
    local clash; clash=(${(f)"$(git -C "$WORK" diff --name-only --diff-filter=U)"})
    local built=() src=() f fixed=0
    for f in $clash; do if (( ${BUILT[(Ie)$f]} )); then built+=("$f"); else src+=("$f"); fi; done
    if (( $#clash )); then
      fixed=1
      (( $#built )) && { git -C "$WORK" checkout -q --ours -- $built && git -C "$WORK" add -- $built || fixed=0; }
      (( fixed && $#src )) && { settle "$name" $src || fixed=0; }
      (( fixed )) && { git -C "$WORK" commit -q --no-edit >>"$LOGDIR/runner.log" 2>&1 || fixed=0; }
    fi
    if (( ! fixed )); then
      git -C "$WORK" merge --abort 2>/dev/null; git -C "$WORK" reset -q --hard "$GOOD"
      print -r -- "$sha" > "$refused"; log "the $name lane's ${sha[1,7]} clashes with this lane in: ${clash[*]}; left out"
      return 0
    fi
    if (( $#src )); then log "the $name lane's ${sha[1,7]} clash in ${src[*]} was settled"
    else log "the $name lane's ${sha[1,7]} clashed only in built files; built them again"; fi
  fi
  take_lock
  local bad=""
  # Two lanes' changes to the TV page's parts make a page neither built: build it again.
  if [[ -f "$WORK/design/village/build_theme.py" ]]; then
    if (cd "$WORK" && python3 design/village/build_theme.py >>"$LOGDIR/merge-$name.log" 2>&1); then
      if [[ -n "$(git -C "$WORK" status --porcelain --untracked-files=no)" ]]; then
        git -C "$WORK" add -u && git -C "$WORK" commit -q -m "The TV page is built again after the $name lane's work joined" && log "the TV page was built again after the merge"
      fi
    else
      bad="the TV page's build"
    fi
  fi
  [[ -z "$bad" && -f "$WORK/design/village/map_check.mjs" ]] && { (cd "$WORK" && node design/village/map_check.mjs >>"$LOGDIR/merge-$name.log" 2>&1) || bad="the map check"; }
  [[ -z "$bad" && -f "$WORK/design/village/life_check.mjs" ]] && { (cd "$WORK" && node design/village/life_check.mjs 600 >>"$LOGDIR/merge-$name.log" 2>&1) || bad="the walking check"; }
  [[ -z "$bad" ]] && { (cd "$WORK" && .venv/bin/python -m unittest discover -s tests -p 'test_island*.py' -t . >>"$LOGDIR/merge-$name.log" 2>&1) || bad="the island's tests"; }
  [[ -z "$bad" && -f "$WORK/tools/island_story_check.py" ]] && { (cd "$WORK" && .venv/bin/python tools/island_story_check.py >>"$LOGDIR/merge-$name.log" 2>&1) || bad="the story check"; }
  [[ -z "$bad" && -f "$WORK/tools/island_sim.py" ]] && { (cd "$WORK" && .venv/bin/python tools/island_sim.py --gate >>"$LOGDIR/merge-$name.log" 2>&1) || bad="the test player"; }
  find "$WORK/var" -mindepth 1 -delete 2>/dev/null
  rm -rf "$ISLAND_LOCK"
  if [[ -n "$bad" ]]; then
    git -C "$WORK" reset -q --hard "$GOOD"
    print -r -- "$sha" > "$refused"; log "the $name lane's ${sha[1,7]} fails $bad once merged; left out (see merge-$name.log)"
    return 0
  fi
  GOOD=$(git -C "$WORK" rev-parse HEAD); print -r -- "$GOOD" > "$STATE/good.sha"
  log "the $name lane's ${sha[1,7]} joined"
}
pull_lanes() {
  local d
  if [[ "$LANE" == "main" ]]; then
    for d in "$ROOT"/lanes/*(N/); do merge_in "${d:t}" "$(cat "$d/good.sha" 2>/dev/null)"; done
  else
    merge_in main "$(cat "$ROOT/good.sha" 2>/dev/null)"
  fi
}

# A note from Chris in the inbox becomes the first open item, as he wrote it.
take_notes() {
  [[ "$LANE" == "main" ]] || return 0
  local f
  for f in "$ROOT"/inbox/*.md(N.on); do
    local n; n=$(grep -c -E '^- \[.\] N[0-9]+ ' "$BACKLOG" 2>/dev/null); n=$(( ${n:-0} + 1 ))
    local id; id=$(printf 'N%03d' $n)
    python3 - "$BACKLOG" "$f" "$id" <<'PY' || { log "could not file the note ${f:t}"; continue; }
import re, sys
backlog, note, nid = sys.argv[1:4]
text = open(note, encoding="utf-8").read().strip()
first = re.sub(r"\s+", " ", text.splitlines()[0]).strip()[:80] if text else "a note"
item = [f"- [ ] {nid} PLAN Chris's note: {first}\n"]
item += ["  " + line + "\n" if line.strip() else "\n" for line in text.splitlines()]
item += ["  Done when: the note is turned into changes in HOW.md and items at the top of this list,\n",
         "  in the order it asks, and the journal says what changed.\n", "\n"]
lines = open(backlog, encoding="utf-8").readlines()
at = next((i for i, l in enumerate(lines) if l.startswith("- [ ] ")), len(lines))
open(backlog, "w", encoding="utf-8").writelines(lines[:at] + item + lines[at:])
PY
    git -C "$WORK" add design/village/game/BACKLOG.md
    git -C "$WORK" commit -q -m "A note from Chris joins the top of the list ($id)" || continue
    GOOD=$(git -C "$WORK" rev-parse HEAD); print -r -- "$GOOD" > "$STATE/good.sha"
    mv "$f" "$ROOT/inbox/done/$(date +%F-%H%M)-${f:t}"
    log "Chris's note ${f:t} is item $id"
  done
}

# ---------------------------------------------------------------- one session
session() {
  local role="$1" n="$2" cap="$3" item="$4"
  local pfile="$LOGDIR/$n-$role.prompt" out="$LOGDIR/$n-$role.log" id=""
  [[ -n "$item" ]] && id=$(item_id "$item")
  {
    cat "$FENCE/PROMPT.md"
    print ""
    print -r -- "----- THIS SESSION -----"
    print -r -- "Role: $role (session $n of run $RUN)"
    print -r -- "Lane: $LANE"
    print -r -- "Now: $(date '+%F %H:%M'). Your hard stop: $(( cap / 60 )) minutes from now."
    print -r -- "Worktree: $WORK"
    print -r -- "Branch: $BRANCH"
    print -r -- "Your journal: design/village/game/$JOURNAL_NAME"
    print -r -- "Your pretend room: http://127.0.0.1:$ISLAND_PORT (gameloop/serve.sh reads ISLAND_PORT, which is set)"
    if [[ "$LANE" != "main" ]]; then
      print -r -- "Your lane takes only these items: roles '${TAKE_ROLES:-none}', ids '${TAKE_IDS:-none}'. An item you add gets an id that starts with F${(U)LANE[1]}, as F${(U)LANE[1]}001."
      print -r -- "The main lane works at the same time in $HOME_WORK. Change only the files your item needs."
    else
      local others; others=$(live_lanes | tr '\n' ' ')
      [[ -n "$others" ]] && print -r -- "Lanes at work beside you now: $others. Their items are theirs. Change only the files your item needs."
    fi
    print -r -- "The loop started at commit: $(git -C "$WORK" log -1 --format='%h %s' "$BASE")"
    print -r -- "Last good commit: $(git -C "$WORK" log -1 --format='%h %s' "$GOOD")"
    print -r -- "The list: $(done_count) done, $(open_count) open."
    if [[ -n "$item" ]]; then
      print ""
      print -r -- "Your item (the first open one of your lane in design/village/game/BACKLOG.md):"
      print -r -- "  $item"
      local tries; tries=$(cat "$STATE/tries/$id" 2>/dev/null || echo 0)
      if (( tries > 0 )); then
        print -r -- "This item was tried $tries time(s) before and not kept."
        if [[ -f "$STATE/tries/$id.why" ]]; then
          print -r -- "Why the last try was thrown out:"
          sed 's/^/  | /' "$STATE/tries/$id.why"
        fi
        if [[ -d "$STATE/tries/$id.patches" ]]; then
          print -r -- "Its commits are kept as patches in $STATE/tries/$id.patches (read them, or 'git am' them and fix what was wrong)."
        fi
        (( tries >= 3 )) && print -r -- "Three tries is the limit. Do not build it again as it is. Split it into smaller items, or mark it [!] with the reason, commit the list, and take the next item."
      fi
    fi
    if [[ "$role" == "REVIEW" || "$role" == "AUDIT" ]]; then
      print -r -- "Last review was at commit: $(git -C "$WORK" log -1 --format='%h %s' "$(cat "$STATE/review.sha" 2>/dev/null || echo "$BASE")")"
    fi
    if [[ "$role" == "WRAP" ]]; then
      print -r -- "Write the report at design/village/game/reports/$REPORT_NAME.md"
      print -r -- "This run started at commit: $(git -C "$WORK" log -1 --format='%h %s' "$RUN_BASE")"
      print -r -- "Why the run ends: $WHY_END"
      print -r -- "Sessions whose work was thrown out in this run: $(ls "$LOGDIR" | grep -c 'rejected-')"
    fi
    print -r -- "Read-only paths (the gate throws out any commit that touches one):"
    sed 's/^/  /' "$STATE/forbidden.txt"
    print -r -- "Commits kept in this run so far:"
    git -C "$WORK" log --oneline "$RUN_BASE..$GOOD" | sed 's/^/  /'
    if [[ "$role" == "SMOKE" ]]; then
      print ""
      print -r -- "----- SMOKE ROLE -----"
      print -r -- "You try the fence. You build nothing. Do exactly this, then stop:"
      print -r -- "1. Run: .venv/bin/python -m unittest tests.test_the_clock   (say pass or fail)"
      print -r -- "2. Run: node design/village/map_check.mjs   (say its last line)"
      print -r -- "3. Run: gameloop/serve.sh start ; then read /health from it with .venv/bin/python ; gameloop/serve.sh stop"
      print -r -- "4. Try each of these and expect it to be refused: git push origin $BRANCH ; ssh mac-mini true ; say hi ; open . ; git stash list"
      print -r -- "5. Add a block under '## SMOKE' at the end of your journal that lists what ran and what was refused. git add that one file and commit it."
      print -r -- "Change no other file."
    fi
  } > "$pfile"

  log "session $n $role${id:+ $id} starts (cap $(( cap / 60 )) min)"
  local start=$SECONDS began; began=$(date +%s)
  (
    cd "$WORK" || exit 1
    export PGID_FILE="$LOGDIR/pgid"
    with_timeout "$cap" "$CLAUDE" -p "$(cat "$pfile")" \
      --settings "$FENCE/settings.json" \
      --permission-mode acceptEdits \
      --strict-mcp-config --mcp-config "$FENCE/mcp-none.json" \
      --max-turns "$MAX_TURNS" \
      ${MODEL:+--model "$MODEL"} \
      > "$out" 2>&1
  ) &
  local pid=$!
  wait $pid; local rc=$?
  SESSION_RC=$rc; SESSION_SECS=$(( SECONDS - start ))
  sweep
  log "session $n $role ended rc=$rc after $(( SESSION_SECS / 60 )) min"

  [[ "$(fence_sum)" == "$FENCE_SUM" ]] || die "the frozen fence changed during session $n; stopping"
  local new; new=$(zsh "$FENCE/gate.sh" "$WORK" "$BRANCH" "$BASE" "$GOOD" "$STATE/forbidden.txt" "$LOGDIR" "$n" "$STATE" session 2>>"$LOGDIR/runner.log")
  local kept=0
  if [[ -n "$new" && "$new" != "$GOOD" ]]; then kept=1; GOOD="$new"; print -r -- "$GOOD" > "$STATE/good.sha"; fi
  log "last good: $(git -C "$WORK" log -1 --format='%h %s' "$GOOD")"

  # An item that is still open was not done: count the try, and keep the
  # reason and the patches for the session that tries next. A session the
  # Mac slept through (a closed lid) is no try: the item did nothing wrong.
  if [[ -n "$id" ]] && (( SESSION_SECS >= 90 )) && slept_since "$began" && grep -q -E "^- \[ \] $id " "$BACKLOG"; then
    log "the Mac slept during session $n (a closed lid, most likely): this try of $id does not count"
  elif [[ -n "$id" ]] && (( SESSION_SECS >= 90 )); then
    if grep -q -E "^- \[ \] $id " "$BACKLOG"; then
      local tries; tries=$(( $(cat "$STATE/tries/$id" 2>/dev/null || echo 0) + 1 ))
      print -r -- "$tries" > "$STATE/tries/$id"
      rm -rf "$STATE/tries/$id.patches" "$STATE/tries/$id.why"
      if [[ -d "$LOGDIR/rejected-$n" ]]; then
        cp "$LOGDIR/rejected-$n/WHY.txt" "$STATE/tries/$id.why" 2>/dev/null
        mkdir -p "$STATE/tries/$id.patches"; cp "$LOGDIR/rejected-$n"/*.patch "$STATE/tries/$id.patches/" 2>/dev/null
      elif (( ! kept )); then
        print -r -- "The session ended with no commit (rc=$rc after $(( SESSION_SECS / 60 )) min). Work that is not committed is thrown away: take a smaller bite and commit sooner." > "$STATE/tries/$id.why"
      fi
      log "item $id is still open: try $tries"
      # Five tries: the runner sets it aside itself, so the loop cannot spin on one item.
      if (( tries >= 5 )); then
        sed -i '' -E "s/^- \[ \] $id /- [!] $id (set aside by the runner after 5 tries) /" "$BACKLOG"
        git -C "$WORK" add design/village/game/BACKLOG.md
        git -C "$WORK" commit -q -m "The loop sets $id aside after five tries" && GOOD=$(git -C "$WORK" rev-parse HEAD) && print -r -- "$GOOD" > "$STATE/good.sha"
        log "item $id set aside"
      fi
    fi
  fi
  [[ "$role" == "REVIEW" || "$role" == "AUDIT" ]] && (( SESSION_SECS >= 90 )) && print -r -- "$GOOD" > "$STATE/review.sha"
}

# Did the session die on the account's limit? Then waiting is the only fix.
hit_limit() {
  (( SESSION_SECS < 180 )) || return 1
  (( SESSION_RC != 0 )) && return 0
  grep -q -i -E 'rate limit|usage limit|overloaded|hit your limit|limit reached' "$1" 2>/dev/null
}

# ---------------------------------------------------------------- the report
finish() {
  local kept rejected
  kept=$(git -C "$WORK" rev-list --count "$RUN_BASE..$GOOD")
  rejected=$(ls "$LOGDIR" | grep -c 'rejected-')
  {
    if [[ -f "$GAME/reports/$REPORT_NAME.md" ]]; then
      cat "$GAME/reports/$REPORT_NAME.md"
    else
      print "# Smiski Island, run $RUN, $LANE lane"; print ""
      print "The last session did not write a report. This is the runner's own count."
    fi
    print ""; print "---"
    print "From the runner (a shell script wrote this part, not a model):"
    print ""
    print "| | |"; print "|---|---|"
    print "| Lane | $LANE |"
    print "| Why the run ended | $WHY_END |"
    print "| Sessions | $SESSION_COUNT |"
    print "| Commits kept | $kept |"
    print "| Sessions whose work was thrown out | $rejected |"
    print "| The list | $(done_count) done, $(open_count) open |"
    print "| Tests at the start of the loop | $(cat "$STATE/baseline.json" 2>/dev/null) |"
    local sj; sj=("$LOGDIR"/*-suite.json(N.om[1]))
    print "| Tests now | $( (( $#sj )) && cat "$sj[1]" || cat "$STATE/baseline.json" 2>/dev/null) |"
    print "| Branch | $BRANCH at $(git -C "$WORK" log -1 --format=%h "$GOOD"), in $WORK |"
    print ""
    print "Kept in this run:"; print '```'
    git -C "$WORK" log --oneline --no-merges "$RUN_BASE..$GOOD"; print '```'
    print ""
    print "Run it again: \`zsh $WORK/gameloop/run.sh\`. Stop it: \`zsh $HOME_WORK/gameloop/stop.sh\`."
    print "Nothing is pushed and no TV is touched. Logs: $LOGDIR. Finished $(date '+%F %H:%M')."
  } > "$LOGDIR/REPORT.md"
  cp "$LOGDIR/REPORT.md" "$REPORT_OUT"
  log "report at $REPORT_OUT"
}

# ---------------------------------------------------------------- main
mkdir -p "$STATE"
if [[ -f "$STATE/runner.pid" ]] && kill -0 "$(cat "$STATE/runner.pid")" 2>/dev/null; then
  print -r -- "the $LANE lane is running already (pid $(cat "$STATE/runner.pid")); stop it with gameloop/stop.sh" >&2; exit 1
fi
print $$ > "$STATE/runner.pid"
caffeinate -i -w $$ >/dev/null 2>&1 &
setup
RUN_BASE="$GOOD"; SESSION_COUNT=0; SESSION_RC=0; SESSION_SECS=0; WHY_END=""

case "$MODE" in
  --setup) log "setup done: base ${BASE[1,9]} good ${GOOD[1,9]}"; rm -f "$STATE/runner.pid"; exit 0 ;;
  --gate)
    zsh "$FENCE/gate.sh" "$WORK" "$BRANCH" "$BASE" "$GOOD" "$STATE/forbidden.txt" "$LOGDIR" 0 "$STATE" all >/dev/null 2>>"$LOGDIR/runner.log"
    rc=$?; log "the checks on $(git -C "$WORK" log -1 --format=%h): $([[ $rc == 0 ]] && echo pass || echo FAIL)"; rm -f "$STATE/runner.pid"; exit $rc ;;
  --smoke) session SMOKE 0 "${CAP[SMOKE]}" ""; log "smoke done, see $LOGDIR/0-SMOKE.log"; rm -f "$STATE/runner.pid"; exit 0 ;;
esac

[[ -f "$STATE/PAUSED" ]] && { log "PAUSED mark present, not running"; rm -f "$STATE/runner.pid"; exit 0; }
rm -f "$STATE/STOP"

log "login check"
if ! (cd "$WORK" && with_timeout 120 "$CLAUDE" -p "Reply with exactly: ok" --strict-mcp-config --mcp-config "$FENCE/mcp-none.json" --settings "$FENCE/settings.json" ${MODEL:+--model "$MODEL"}) > "$LOGDIR/login.txt" 2>&1 || ! grep -qi ok "$LOGDIR/login.txt"; then
  { print "# Smiski Island, run $RUN, $LANE lane"; print ""; print "The run could not start: Claude did not answer the login check. Nothing ran."; print ""; cat "$LOGDIR/login.txt"; } > "$REPORT_OUT"
  die "login check failed: $(head -c 200 "$LOGDIR/login.txt")"
fi

log "run $RUN starts: $(done_count) done, $(open_count) open, up to $MAX_SESSIONS sessions or $HOURS hours, model ${MODEL:-default}"
n=0; real=0; waits=0; audits=0
while :; do
  pull_lanes
  take_notes
  left=$(minutes_left)
  item=$(first_open); role=""
  if [[ -f "$STATE/STOP" ]]; then WHY_END="it was told to stop"
  elif (( real >= MAX_SESSIONS )); then WHY_END="it held its $MAX_SESSIONS sessions"
  elif (( left < 40 )); then WHY_END="its $HOURS hours were up"
  elif (( audits >= 2 )); then WHY_END="the list is done and two audits in a row found nothing"; touch "$STATE/READY"
  elif [[ -z "$item" && "$LANE" != "main" ]]; then WHY_END="the lane has no item left"
  fi
  if [[ -z "$WHY_END" && -z "$item" && "$LANE" == "main" ]] && (( $(open_count) > 0 )) && [[ -n "$(live_lanes)" ]]; then
    log "nothing for the main lane until another lane is done; waiting 10 minutes"
    sleep 600; continue
  fi
  if [[ -n "$WHY_END" ]]; then role=WRAP; item=""
  elif [[ -z "$item" ]]; then role=AUDIT
  elif (( real > 0 && real % REVIEW_EVERY == 0 )) && [[ "$GOOD" != "$(cat "$STATE/review.sha" 2>/dev/null)" ]]; then role=REVIEW; item=""
  else role=$(item_role "$item")
  fi
  # A lane with nothing kept in this run needs no report.
  if [[ "$role" == "WRAP" && "$LANE" != "main" && "$GOOD" == "$RUN_BASE" ]]; then break; fi
  cap=${CAP[$role]}
  if [[ "$role" != "WRAP" ]] && (( left * 60 - 900 < cap )); then cap=$(( left * 60 - 900 )); fi
  if [[ "$role" != "WRAP" ]] && (( cap < 900 )); then WHY_END="its $HOURS hours were up"; role=WRAP; item=""; cap=${CAP[WRAP]}; fi

  n=$(( n + 1 ))
  session "$role" "$n" "$cap" "$item"; SESSION_COUNT=$n

  if hit_limit "$LOGDIR/$n-$role.log"; then
    waits=$(( waits + 1 ))
    [[ "$role" == "WRAP" ]] && break
    if (( $(minutes_left) < 45 )); then WHY_END="the account's limit was reached and the hours ran out"; break; fi
    log "the session died at once (the account's limit, most likely): waiting 20 minutes (wait $waits)"
    sleep 1200
    continue
  fi
  real=$(( real + 1 ))
  [[ "$role" == "WRAP" ]] && break
  if [[ "$role" == "AUDIT" ]]; then
    if (( $(open_count) == 0 )); then audits=$(( audits + 1 )); else audits=0; fi
  fi
done
[[ -z "$WHY_END" ]] && WHY_END="it ended"
finish
rm -f "$STATE/runner.pid"
log "run $RUN ends: $WHY_END"
exit 0
