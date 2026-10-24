// A pretend living room PC for tools/videosync_living.py: the real P3
// server (livingroom/server.mjs) with a real headless Chrome as the TV, and a
// light sync helper whose strip is a list of packets. Nothing reaches a real
// strip, TV or PC.
//
//   node tools/videosync_p3.mjs --key <64 hex> [--port 18140] [--helper 18149]
//
// It prints one JSON line for each thing that happens ({"ready"}, then
// {"packet": "start"|"stop"|"turn"|"frame", "colours": [...]}) and takes one
// word a line on stdin: film (a film plays: red top, blue bottom), lock (the
// film locks its picture, as Netflix does), home, quit.
import http from 'node:http';
import { once } from 'node:events';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { Browser } from '../livingroom/browser.mjs';
import { createApp, Pairing } from '../livingroom/server.mjs';
import { createLightSync, LightSyncLauncher } from '../livingroom/lightsync.mjs';

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf(name); return i < 0 ? fallback : args[i + 1]; };
const port = Number(option('--port', 18140)), helperPort = Number(option('--helper', 18149)), key = option('--key');
if (!/^[a-f0-9]{64}$/.test(key || '')) throw new Error('--key takes 64 hex digits.');
const say = obj => process.stdout.write(JSON.stringify({ ...obj, at: Date.now() / 1000 }) + '\n');

const FILM = `<!doctype html><title>Film</title><style>html,body{margin:0;background:#000}video{width:100vw;height:100vh;display:block}</style>
<video muted autoplay playsinline></video><canvas width=320 height=180 hidden></canvas><script>
const c=document.querySelector('canvas'),g=c.getContext('2d'),v=document.querySelector('video');
(function paint(t){g.fillStyle='#e00000';g.fillRect(0,0,320,90);g.fillStyle='#0000e0';g.fillRect(0,90,320,90);g.fillStyle='rgb('+(t%2)+',0,0)';g.fillRect(0,0,1,1);requestAnimationFrame(paint);})(0);
v.srcObject=c.captureStream(30);v.play();
window.lockIt=async()=>{const a=await navigator.requestMediaKeySystemAccess('org.w3.clearkey',[{initDataTypes:['keyids'],videoCapabilities:[{contentType:'video/mp4; codecs="avc1.42E01E"'}]}]);
const w=document.createElement('video');w.muted=true;await w.setMediaKeys(await a.createMediaKeys());w.srcObject=v.srcObject;v.replaceWith(w);await w.play();return Boolean(w.mediaKeys);};
</script>`;
const site = http.createServer((req, res) => { res.setHeader('Content-Type', 'text/html'); res.end(FILM); });
site.listen(0, '127.0.0.1'); await once(site, 'listening');

const { server: helper } = createLightSync({ ip: '192.0.2.10', port: helperPort,
  layoutFile: fileURLToPath(new URL('../data/strips.json', import.meta.url)),
  send: blob => {
    const m = JSON.parse(blob).msg;
    if (m.cmd !== 'razer') return say({ packet: m.cmd });
    const p = Buffer.from(m.data.pt, 'base64');
    if (p[3] === 0xB1) return say({ packet: p[4] ? 'start' : 'stop' });
    const colours = [];
    for (let i = 0; i < p[5]; i++) colours.push([...p.subarray(6 + 3 * i, 9 + 3 * i)]);
    say({ packet: 'frame', colours });
  } });
helper.listen(helperPort, '127.0.0.1'); await once(helper, 'listening');

const profile = mkdtempSync(join(tmpdir(), 'jarvis-p3-'));
const cdp = http.createServer(); cdp.listen(0, '127.0.0.1'); await once(cdp, 'listening');
const cdpPort = cdp.address().port; await new Promise(r => cdp.close(r));
const browser = new Browser({ home: '', profile, port: cdpPort, headless: true });
const app = createApp({ browser, pairing: new Pairing(), port, gateway: { key, peers: ['127.0.0.1'] },
  lights: { snapshot: async () => ({ ok: true, lights: [] }), request: async () => ({ ok: true }) },
  ambient: { snapshot: async () => ({}) }, lightsync: new LightSyncLauncher({ script: 'unused', port: helperPort }) });
app.server.listen(port, '127.0.0.1'); await once(app.server, 'listening');
browser.home = `http://127.0.0.1:${port}/tv`;
await browser.start();

async function main() {
  const quit = async () => { await app.videoSync?.close(); await browser.close(); app.server.closeAllConnections(); app.server.close(); helper.close(); site.close(); try { rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch {} process.exit(0); };
  process.on('SIGTERM', quit);
  say({ ready: true });
  for await (const line of createInterface({ input: process.stdin })) {
    const word = line.trim();
    try {
      if (word === 'film') await browser.navigate(`http://127.0.0.1:${site.address().port}/`);
      else if (word === 'lock') {
        const { session } = await browser.active();
        await session.send('Runtime.evaluate', { expression: 'lockIt()', awaitPromise: true });
      } else if (word === 'home') await browser.homePage();
      else if (word === 'quit') return quit();
      say({ done: word });
    } catch (error) { say({ failed: word, error: error.message }); }
  }
  await quit();
}
main();
