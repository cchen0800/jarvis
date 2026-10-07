#!/bin/sh
# Take a 1920x1080 picture of a page in this folder: a .png and a .jpg.
#   ./shot.sh page compare                        writes shots/compare.png from compare.html
#   ./shot.sh page town '?bare=1&size=1920x1080' town            writes shots/town.png: what a 65 inch TV shows
#   ./shot.sh page town '?bare=1&size=1920x1080&look=soft' town-drawn    the same town in the other look (a pen line)
#   ./shot.sh page town '?bare=1&size=1920x1080&view=real&ppi=109.7' town-real    a part of it, at real size on a 34 inch monitor
# The town grows 17 Smiski shapes first. Add &cells=48 for a quick, coarse picture.
# Prints ERROR lines when the page reported an error.
cd "$(dirname "$0")"
mkdir -p shots
[ "$1" = page ] || { echo "usage: ./shot.sh page NAME ['?query'] [OUT]"; exit 2; }
url="file://$PWD/$2.html$3"; out="shots/${4:-$2}.png"
chrome="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$chrome" --headless=new --use-angle=metal --enable-unsafe-swiftshader --hide-scrollbars \
  --allow-file-access-from-files --window-size=1920,1167 --virtual-time-budget=9000 \
  --run-all-compositor-stages-before-draw --screenshot="$out" "$url" >/dev/null 2>&1
"$chrome" --headless=new --use-angle=metal --enable-unsafe-swiftshader --allow-file-access-from-files \
  --window-size=1920,1167 --virtual-time-budget=9000 --dump-dom "$url" 2>/dev/null \
  | grep -o '<pre id="err">[^<]*' | sed 's/<pre id="err">//'
ffmpeg -y -loglevel error -i "$out" -vf crop=1920:1080:0:0 "$out.tmp.png" && mv "$out.tmp.png" "$out"
# The .png is for looking at closely and stays out of git. The .jpg is kept.
sips -s format jpeg -s formatOptions 82 "$out" --out "${out%.png}.jpg" >/dev/null
ls -la "$out" | awk '{print $5" bytes  '"$out"'"}'
