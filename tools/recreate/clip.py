"""Draw the theme's flower (its real shader and page script) as a clip:
clip.py OUT.mp4 START SECONDS FPS W H

Uses tools/puff_flower.glsl through glow_themes.shader() and
tools/puff_flower.js, the same code the TV runs, in headless Chrome.
STILL=1 draws it without the page's own spin (the fitter does not draw it).
"""
import base64, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import glow_themes as g  # noqa: E402

out, start, secs, fps, W, H = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
n = int(round(secs * fps))
html = """<!doctype html><html><body><canvas id=c width=%d height=%d></canvas><pre id=o></pre>
<script>const c=document.getElementById('c'),gl=c.getContext('webgl',{preserveDrawingBuffer:true,antialias:false});
const sh=(k,s)=>{const o=gl.createShader(k);gl.shaderSource(o,s);gl.compileShader(o);
if(!gl.getShaderParameter(o,gl.COMPILE_STATUS))document.title='SHADERFAIL '+gl.getShaderInfoLog(o);return o};
const p=gl.createProgram();gl.attachShader(p,sh(gl.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}'));
gl.attachShader(p,sh(gl.FRAGMENT_SHADER,'precision highp float;uniform float u_time;uniform vec2 u_res;\\n'+__FRAG__));
gl.linkProgram(p);gl.useProgram(p);const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);
gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
gl.uniform2f(gl.getUniformLocation(p,'u_res'),%d,%d);const T=gl.getUniformLocation(p,'u_time');
const s={gl,prog:p,draw:t=>{gl.useProgram(p);gl.uniform1f(T,t);gl.drawArrays(gl.TRIANGLES,0,3);}};
try{
__JS__
const f=[];for(let i=0;i<%d;i++){s.draw(%f+i/%f);f.push(c.toDataURL('image/png'));}
document.getElementById('o').textContent=f.join('\\n');}catch(e){document.title='JSFAIL '+e.message+' '+e.stack;}
</script></body></html>""" % (W, H, W, H, n, start, fps)
html = html.replace("__FRAG__", g.shader("Puff flower")).replace("__JS__", ("window.puffStill=true;" if os.environ.get("STILL") == "1" else "") + (ROOT / "tools" / "puff_flower.js").read_text())
page = Path(out).with_suffix(".html")
page.parent.mkdir(parents=True, exist_ok=True)
page.write_text(html)
chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
dom = subprocess.run([chrome, "--headless=new", "--use-angle=metal", "--virtual-time-budget=120000", "--dump-dom",
                      f"file://{page}"], capture_output=True, text=True).stdout
t = re.search(r"<title>(.*?)</title>", dom, re.S)
if t and ("FAIL" in t.group(1)):
    print(t.group(1)[:2000]); sys.exit(1)
print("page bytes", len(dom))
frames = re.findall(r"data:image/png;base64,([A-Za-z0-9+/=]+)", dom)
print(len(frames), "frames")
d = Path(out).with_suffix("")
d.mkdir(exist_ok=True)
for i, f in enumerate(frames):
    (d / f"{i:04d}.png").write_bytes(base64.b64decode(f))
if out.endswith(".mp4"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(d / "%04d.png"), "-c:v", "libx264",
                    "-pix_fmt", "yuv420p", "-crf", "18", out], check=True)
print("wrote", out)
