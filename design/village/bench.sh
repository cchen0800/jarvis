#!/bin/sh
# What one frame of the Smiski town costs on this machine, in thousandths of
# a second. It opens the built TV theme with no window, runs its frames by
# hand and waits for the graphics card after each one.
#   ./bench.sh            300 frames, 2 dots for each dot of the stage (3840 by 2160)
#   ./bench.sh 300 1      the same at 1 dot (1920 by 1080)
# A TV's own numbers: open the theme there with ?probe and read window.town.
cd "$(dirname "$0")"
frames="${1:-300}"; px="${2:-2}"
page="../screensavers/78-smiski-town.html"; tmp="../screensavers/.bench-$$.html"
python3 - "$page" "$tmp" "$frames" <<'PY'
import sys
page, tmp, frames = sys.argv[1:4]
bench = """<pre id="bench"></pre><script type="module">
const t = window.town, n = %s, life = [], all = [];
for (let i = 0; i < 60; i++) t.tick(1 / 30);   // warm up: every pose has been shown once
for (let i = 0; i < n; i++) {
  const a = performance.now(); t.life.step(1 / 30); const b = performance.now(); t.tick(0);
  life.push(b - a); all.push(performance.now() - b);
}
const mid = v => v.slice().sort((x, y) => x - y)[v.length >> 1], top = v => v.slice().sort((x, y) => x - y)[Math.floor(v.length * 0.95)];
const gl = document.querySelector('.sk-town canvas').getContext('webgl2'), ext = gl.getExtension('WEBGL_debug_renderer_info');
document.getElementById('bench').textContent = JSON.stringify({frames: n, life: +mid(life).toFixed(3), draw: +mid(all).toFixed(2), draw95: +top(all).toFixed(2),
  dots: gl.drawingBufferWidth + 'x' + gl.drawingBufferHeight, card: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : '?'});
</script></body>""" % frames
open(tmp, 'w').write(open(page).read().replace('</body>', bench))
PY
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --use-angle=metal --enable-unsafe-swiftshader \
  --window-size=1920,1080 --dump-dom "file://$PWD/$tmp?quiet&probe&px=$px" 2>/dev/null \
  | grep -o '<pre id="\(bench\|fr-error\)">[^<]*' | sed 's/<pre id="[a-z-]*">//'
rm -f "$tmp"
