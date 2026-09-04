#!/bin/bash
# Keep a Spotify Connect device in the bedroom, and keep it off the TV.
#
# The Spotify Web API is a remote control, not a speaker: `PUT /me/player/play`
# aims at a player that already exists and cannot make sound itself. On
# 2026-09-04 the Mini had no player at all, so every "play some music" Chris
# asked for that week failed at the last step, ninety seconds after he asked.
# Spotify.app was installed and had his login cached. It simply was not running.
#
# `open -g` is the whole trick, and the two obvious alternatives both failed
# on this macOS, both measured the same day:
#
#   - A login item cannot be hidden from a script. System Events accepts
#     `set hidden of login item "Spotify" to true` and reports false right
#     after, so on the next boot the app would open on the TV.
#   - `open -a Spotify -j`, documented as "launch hidden", came up frontmost
#     on the TV anyway.
#   - Hiding it afterwards with System Events works over ssh but HANGS from a
#     LaunchAgent, which has no Accessibility grant of its own and waits on a
#     prompt nobody can answer. The agent sat there with an empty log.
#
# `-g` asks for none of that. It needs no permission, it never takes the
# front, and BurseStage keeps the screen.
#
# This plays nothing. All it does is put "MAC CHEN DE MARCO MINI" back in
# Spotify's device list, which is what SPOTIFY_DEVICE in .env already names.
set -u

# The guard is load-bearing, and it is about the TV, not about tidiness.
# `open -g` declines the front only when it actually LAUNCHES the app. Run
# against one that is already up it sends a reopen event, and Spotify answers
# by activating itself: measured 2026-09-04, the app jumped onto the TV in
# front of the stage. So the running case must not call open at all.
#
# The cost of the guard is that a pgrep run while Spotify is quitting answers
# "yes" and this exits without a device. That is a test running quit-then-
# start in the same second, not anything that happens at login, and the
# hourly StartInterval covers it either way.
# `pgrep -x Spotify`, matching the executable's name, NOT `pgrep -f` against
# the path. -f matches any process whose command line merely CONTAINS the
# string, and that includes the shell of anyone testing this: on 2026-09-04
# it matched the ssh command running the test and reported Spotify as running
# while it was not, three times, which looked like a launchd bug for an hour.
if pgrep -x Spotify >/dev/null 2>&1; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') already running; leaving it alone"
    exit 0
fi

if ! open -g -a Spotify; then
    echo "$(date '+%Y-%m-%d %H:%M:%S') could not open Spotify.app"
    exit 1
fi

for _ in $(seq 1 20); do
    sleep 1
    if pgrep -x Spotify >/dev/null 2>&1; then
        echo "$(date '+%Y-%m-%d %H:%M:%S') Spotify is up in the background"
        exit 0
    fi
done

echo "$(date '+%Y-%m-%d %H:%M:%S') opened but no process appeared"
exit 1
