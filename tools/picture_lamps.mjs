#!/usr/bin/env node
// What each lamp bulb wears while a moving picture theme is on the TV.
//
// Chris, 2026-10-25, with his own pictures: "design a few themes tonight
// that follow these photos, sync them to the lights". A theme like
// 99-smear.html moves its picture's own pixels with a shader (Picture's
// `motion`, design/screensavers/picture.js) on the hour's clock. Each lamp
// bulb wears the moving picture beside it: this asks that same shader, in
// a hidden Chrome, what it draws at each bulb's place every half second of
// one round, and writes that track to data/picture_lamps.json.
// homectl/themebeats.py picks the few colours a bulb's round can hold and
// makes the bulbs' rounds, which the living room PC starts on the
// same clock the page counts, so the lamps keep time with the screen with
// no message between them.
//
//   node tools/picture_lamps.mjs            every theme with a motion shader
//   node tools/picture_lamps.mjs 99-smear   one
//
// Run it again after changing a theme's shader, its data-bulbs or its
// picture, then the tests. No room is touched: the page runs in a hidden
// Chrome on this machine.
import {readFileSync, readdirSync, writeFileSync, existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {homedir} from 'node:os';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const THEMES = join(ROOT, 'design', 'screensavers');
const OUT = join(ROOT, 'data', 'picture_lamps.json');
const STEP = .5;            // seconds between two looks at the picture
const BOX = [.26, .12];     // the patch of picture a bulb wears, in screen heights
const K = 16;               // looks inside that patch, averaged

function theme(id) {
  const html = readFileSync(join(THEMES, id + '.html'), 'utf8');
  const tag = /<script type="x-shader\/x-fragment" id="motion"([^>]*)>([\s\S]*?)<\/script>/.exec(html);
  if (!tag) return null;
  const attr = name => (new RegExp(name + '="([^"]*)"').exec(tag[1]) || [])[1];
  const image = /\n\s*image: '([^']+)'/.exec(html);
  const loop = Number(attr('data-loop')), bulbs = JSON.parse(attr('data-bulbs') || 'null');
  if (!image || !(loop > 0) || 3600 % loop || !Array.isArray(bulbs) || bulbs.length !== 6) throw new Error(id + ': needs an image, a data-loop that divides an hour and six data-bulbs');
  const file = join(THEMES, image[1]);
  // What the track was made from: the shader, where the bulbs look, the round
  // and the picture. A test makes the same fingerprint from the page, so a
  // theme changed without running this tool again fails it.
  const made = createHash('sha256').update(tag[2]).update(attr('data-bulbs')).update(attr('data-loop')).update(readFileSync(file)).digest('hex').slice(0, 16);
  return {id, src: tag[2], loop, bulbs, image: file, made};
}

const want = process.argv.slice(2);
const ids = want.length ? want : readdirSync(THEMES).filter(f => /^\d\d-[a-z0-9-]+\.html$/.test(f)).map(f => f.slice(0, -5));
const found = ids.map(theme).filter(Boolean);
if (!found.length) { console.error('No theme with a motion shader.'); process.exit(1); }

let pw;
try { pw = await import('playwright'); }
catch { pw = createRequire(join(homedir(), '.claude/skills/qa/scripts/x.js'))('playwright'); }
const chrome = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await pw.chromium.launch({headless: true, executablePath: existsSync(chrome) ? chrome : undefined,
  args: ['--use-angle=metal', '--enable-unsafe-swiftshader']});
const page = await browser.newPage();
await page.setContent('<!doctype html><body>');

// The shader's own answer: one column for each half second of the round,
// K rows for each bulb (looks spread over its patch).
async function probe(th) {
  const pic = 'data:image/jpeg;base64,' + readFileSync(th.image).toString('base64');
  return page.evaluate(async ({th, pic, STEP, BOX, K}) => {
    const N = Math.round(th.loop / STEP), H = 6 * K;
    const c = document.createElement('canvas'); c.width = N; c.height = H;
    const gl = c.getContext('webgl', {preserveDrawingBuffer: true});
    const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}'));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, 'precision highp float;uniform float u_time;uniform vec2 u_res;\n' +
      'float t;vec2 r;vec2 v;uniform sampler2D u_pic;\n' + th.src + `
uniform vec2 u_at[6];uniform vec2 u_box;
void main(){float col=floor(gl_FragCoord.x),row=floor(gl_FragCoord.y);
float b=floor(row/${K}.),k=mod(row,${K}.);
vec2 at=u_at[0];for(int i=1;i<6;i++){if(float(i)==b)at=u_at[i];}
vec2 j=(vec2(mod(k,4.),floor(k/4.))/3.-.5)*u_box;
t=col*${STEP};r=vec2(1920.,1080.);v=vec2(at.x+j.x/(16./9.),at.y+j.y);scene();}`));
    gl.bindAttribLocation(p, 0, 'a'); gl.linkProgram(p); gl.useProgram(p);
    const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const img = new Image(); img.src = pic; await img.decode();
    const tx = gl.createTexture(); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tx);
    for (const [k2, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k2, v);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.uniform1i(gl.getUniformLocation(p, 'u_pic'), 1);
    gl.uniform2fv(gl.getUniformLocation(p, 'u_at'), th.bulbs.flat());
    gl.uniform2f(gl.getUniformLocation(p, 'u_box'), BOX[0], BOX[1]);
    gl.viewport(0, 0, N, H); gl.drawArrays(gl.TRIANGLES, 0, 3);
    const px = new Uint8Array(N * H * 4); gl.readPixels(0, 0, N, H, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const out = [];
    for (let bulb = 0; bulb < 6; bulb++) {
      const series = [];
      for (let i = 0; i < N; i++) {
        const m = [0, 0, 0];
        for (let k = 0; k < K; k++) { const o = ((bulb * K + k) * N + i) * 4; for (let ch = 0; ch < 3; ch++) m[ch] += px[o + ch] / 255 / K; }
        series.push(m);
      }
      out.push(series);
    }
    return out;
  }, {th: {src: th.src, loop: th.loop, bulbs: th.bulbs}, pic, STEP, BOX, K});
}

// A bulb shows a colour, not a picture: richer, and never grey or black.
function forBulb([r, g, b]) {
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b);
  if (mx <= 0) return [0, 0, .06];
  const s = (mx - mn) / mx, top = Math.max(mx, .45), s2 = Math.min(1, s * 2.1 + .12);
  return [r, g, b].map(x => { const n = x * top / mx; return Math.max(0, Math.min(1, top - (top - n) * (s2 / Math.max(s, 1e-3)))); });
}

const old = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : {};
const themes = old.themes || {};
for (const th of found) {
  const looks = await probe(th);
  const hex = c => c.map(x => Math.round(x * 255).toString(16).padStart(2, '0')).join('');
  themes[th.id] = {made: th.made, loop: th.loop, step: STEP,
    bulbs: looks.map((series, i) => ({side: i < 3 ? 0 : 1, height: i % 3, track: series.map(forBulb).map(hex).join('')}))};
  console.log(th.id, 'six bulbs,', looks[0].length, 'colours each');
}
await browser.close();
writeFileSync(OUT, JSON.stringify({
  _about: [
    "What each lamp bulb wears while a moving picture theme is on the TV, written by tools/picture_lamps.mjs from the theme's own shader. Do not edit by hand: change the theme and run the tool.",
    "A bulb: side 0 is the left lamp, height 0 the top bulb. track is the colour beside it every `step` seconds of a round on the hour's clock, six hex digits each. homectl/themebeats.py picks the few a bulb's round can hold, and the round starts again every `loop` seconds."
  ],
  themes: Object.fromEntries(Object.entries(themes).sort()),
}, null, 1) + '\n');
console.log('wrote data/picture_lamps.json');
