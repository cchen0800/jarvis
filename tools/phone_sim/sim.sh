#!/bin/zsh
# The phone remote opened from the iPhone's Home Screen, in the simulator.
#
# Chris opens the remote from a Home Screen bookmark, and iOS shows that page
# in its own way: on iOS 27 it lays the page out 68 points short and paints
# the body's colour behind the status bar. Neither shows in Safari, on a Mac,
# or in the Browser pane. On 2026-10-04 that was the black strip at the bottom
# of his screen and the fade at the top. This opens the same page the same
# way on a simulated iPhone and taps it, so a fault like that can be seen and
# measured here. Nothing real moves: the room is tools/remote_preview.py.
#
#   tools/phone_sim/sim.sh serve      the pretend room and the pass-through; leave it running
#   tools/phone_sim/sim.sh build      boot the simulator and build the tapper (once)
#   tools/phone_sim/sim.sh add        Safari, then Add to Home Screen (once per simulator)
#   tools/phone_sim/sim.sh open       quit the Home Screen app and open it from its icon
#   tools/phone_sim/sim.sh tap 302,860            a tap, in points from the top left
#   tools/phone_sim/sim.sh drag 210,500,-250      press at 210,500 and drag 250 points up
#   tools/phone_sim/sim.sh hold 90,700,0,-50,3    press at 90,700, drag 50 points up, hold 3 s
#   tools/phone_sim/sim.sh press 90,700,0.6       a finger down at 90,700 for 0.6 s, no move
#   tools/phone_sim/sim.sh turn wide [bundle id]  the phone on its side (landscape); `turn tall` upright
#   tools/phone_sim/sim.sh js "scrollTo(0, 0)"    run a script in the page
#   tools/phone_sim/sim.sh measure note           the page reports its sizes; prints the line
#   tools/phone_sim/sim.sh shot name              a screenshot, $OUT/name.png
#   tools/phone_sim/sim.sh tree [bundle id]       every element an app shows, $OUT/tree.txt
#
# The black strip: `open`, then `js "scrollTo(0, 0)"`, then `shot`. Without
# the rule in web/remote.css the last 68 points are black, and `measure`
# says ih 844 where the screen is 912. A tap on the Message box in Settings
# is at 130,566 on the iPhone Air.
#
# It needs Xcode with an iOS simulator (xcodebuild -downloadPlatform iOS,
# about 8 GB). The first `add` may meet Safari's welcome screens: use `tree`
# and `tap` to pass them. PHONE_SIM_OUT, PHONE_SIM_DEVICE and PHONE_SIM_PORT
# change the work folder (/tmp/phone_sim), the model (iPhone Air) and the port.
# PHONE_SIM_POOL names a wallpapers.json; without one the page has no picture.
set -u
HERE=${0:A:h}
ROOT=${HERE:h:h}
OUT=${PHONE_SIM_OUT:-/tmp/phone_sim}
MODEL=${PHONE_SIM_DEVICE:-iPhone Air}
PORT=${PHONE_SIM_PORT:-18978}
WEBAPP=com.apple.webapp
mkdir -p $OUT

device() { xcrun simctl list devices available | grep -m1 "^    $MODEL (" | grep -oE '[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}' }
pause() { perl -e "select(undef, undef, undef, $1)" }
step() {
  TEST_RUNNER_STEP=$1 TEST_RUNNER_NAME=${2:-} TEST_RUNNER_APP=${3:-com.apple.mobilesafari} TEST_RUNNER_AT=${4:-} TEST_RUNNER_OUT=$OUT \
    xcodebuild -project $OUT/tapper/Tapper.xcodeproj -scheme Taps -destination "platform=iOS Simulator,id=$(device)" \
    -derivedDataPath $OUT/dd test-without-building 2>&1 | grep -E "error:|TEST EXECUTE (SUCCEEDED|FAILED)"
}
page() { printf '// %s\n%s\n' "$(date +%s)$RANDOM" "$1" > $OUT/cmd.js; pause 2.2 }

case ${1:-} in
  serve)
    python=$ROOT/.venv/bin/python
    # var/ is not in git, so a worktree has none: take the main checkout's pictures.
    main=$(git -C $ROOT rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
    pool=()
    for list in ${PHONE_SIM_POOL:-} $ROOT/var/wallpapers.json ${main:h}/var/wallpapers.json; do
      [[ -f $list ]] && { pool=(--pool $list); break }
    done
    (cd $ROOT && exec $python tools/remote_preview.py $((PORT - 1)) $pool) &
    room=$!
    trap "kill $room 2>/dev/null" EXIT INT TERM
    python3 $HERE/proxy.py $OUT $PORT $((PORT - 1))
    ;;
  build)
    xcrun simctl boot "$(device)" 2>/dev/null; xcrun simctl bootstatus "$(device)" >/dev/null
    rm -rf $OUT/tapper && cp -R $HERE/tapper $OUT/tapper && python3 $OUT/tapper/project.py $OUT/tapper
    xcodebuild -project $OUT/tapper/Tapper.xcodeproj -scheme Taps -destination "platform=iOS Simulator,id=$(device)" \
      -derivedDataPath $OUT/dd build-for-testing 2>&1 | grep -E "error:|TEST BUILD (SUCCEEDED|FAILED)"
    ;;
  add)
    xcrun simctl openurl "$(device)" "http://127.0.0.1:$PORT/"; pause 6
    for name in MoreMenuButton ShareButton "View More" "Add to Home Screen" AddToHomeScreenAddButton; do step tap $name; pause 2; done
    ;;
  open)
    # Safari keeps its tab alive in the background, and that tab would answer too.
    xcrun simctl terminate "$(device)" com.apple.mobilesafari >/dev/null 2>&1
    xcrun simctl terminate "$(device)" $WEBAPP >/dev/null 2>&1
    step icon ${2:-Jarvis} com.apple.springboard; pause 5
    ;;
  tap) step tap "" ${3:-$WEBAPP} $2 ;;
  drag) step drag "" ${3:-$WEBAPP} $2 ;;
  hold) step hold "" ${3:-$WEBAPP} $2 ;;
  press) step press "" ${3:-$WEBAPP} $2 ;;
  turn) step turn ${2:-wide} ${3:-$WEBAPP} ;;
  tree) step tree "" ${2:-$WEBAPP}; echo $OUT/tree.txt ;;
  js) page "$2" ;;
  measure) page "__probe('${2:-now}')"; tail -1 $OUT/log.jsonl ;;
  shot) xcrun simctl io "$(device)" screenshot $OUT/${2:-shot}.png >/dev/null 2>&1 && echo $OUT/${2:-shot}.png ;;
  *) sed -n '2,33p' $0 ;;
esac
