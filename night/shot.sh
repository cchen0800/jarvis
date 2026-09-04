#!/bin/zsh
# Photograph a page with headless Chrome. No window opens, no sound.
#   night/shot.sh <url-or-file> <out.png> [WIDTHxHEIGHT] [wait-ms]
# Example: night/shot.sh web/os.html night/logs/shots/os.png 1920x1080 4000
set -e
src="$1"; out="$2"; size="${3:-1920x1080}"; wait="${4:-4000}"
[[ -z "$src" || -z "$out" ]] && { echo "usage: night/shot.sh <url-or-file> <out.png> [WxH] [wait-ms]"; exit 2; }
case "$src" in
  http://*|https://*|file://*) url="$src" ;;
  *) url="file://$(cd "$(dirname "$src")" && pwd)/$(basename "$src")" ;;
esac
mkdir -p "$(dirname "$out")"
profile="${TMPDIR:-/tmp}/night-chrome-profile"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --headless=new --disable-gpu --hide-scrollbars --mute-audio --no-first-run \
  --user-data-dir="$profile" --window-size="${size/x/,}" \
  --virtual-time-budget="$wait" --screenshot="$out" "$url" 2>/dev/null
ls -la "$out"
