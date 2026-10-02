#!/bin/sh
# Take a 1920x1080 screenshot of one theme, after it has run for T seconds.
#   ./shot.sh 07-liquid-chrome.html [T] [extra query, e.g. &demo]
# writes shots/07-liquid-chrome.png (full size, to look at) and
# shots/07-liquid-chrome.jpg (the picker's thumbnail), and prints ERROR lines when the page
# reported an error (frame.js shows them in red and puts ERROR in the title).
# Headless Chrome does not move requestAnimationFrame forward in virtual
# time, so the shot runs a copy of the page with a 33 ms timer in its place.
cd "$(dirname "$0")"
f="$1"; t="${2:-8}"; x="$3"; name="$(basename "$f" .html)"
tmp=".shot-$name-$$.html"
sed -e 's#<script src="frame.js"#<script>window.requestAnimationFrame=cb=>setTimeout(()=>cb(performance.now()),33)</script><script src="frame.js"#' "$f" > "$tmp"
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
budget=$(( (t + 4) * 1000 ))
"$chrome" --headless=new --use-angle=metal --enable-unsafe-swiftshader --hide-scrollbars \
  --window-size=1920,1080 --virtual-time-budget=$budget --run-all-compositor-stages-before-draw \
  --screenshot="shots/$name.png" "file://$PWD/$tmp?still=$t$x" >/dev/null 2>&1
"$chrome" --headless=new --use-angle=metal --enable-unsafe-swiftshader \
  --window-size=1920,1080 --virtual-time-budget=$budget --dump-dom "file://$PWD/$tmp?still=$t$x" 2>/dev/null \
  | grep -o '<pre id="fr-error">[^<]*' | sed 's/<pre id="fr-error">/ERROR /'
rm -f "$tmp"
sips -s format jpeg -s formatOptions 78 -Z 1280 "shots/$name.png" --out "shots/$name.jpg" >/dev/null
ls -la "shots/$name.png" | awk '{print $5" bytes  shots/'"$name"'.png"}'
