// The frame for Smiski Island as an app on the TV (T071). The theme's own
// frame (design/screensavers/frame.js) brings a clock, news cards and the
// screensaver's messages. The app needs none of them: only a 1920 by 1080
// stage scaled to the screen, and a loop that rests while the page is
// hidden. build_theme.py puts this file in front of the town's code.
// ?still=8 runs until 8 seconds, then holds still (for a picture).
window.Frame = (() => {
  const params = new URLSearchParams(location.search);
  const still = params.has('still') ? Number(params.get('still') || 8) : null;
  const stage = document.createElement('div');
  stage.className = 'fr-stage';
  const scene = document.createElement('div');
  scene.className = 'fr-scene';
  stage.append(scene);
  document.body.append(stage);
  const fit = () => {
    const s = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transform = `translate(-50%,-50%) scale(${s})`;
  };
  fit();
  addEventListener('resize', fit);

  const loops = [];
  let running = false, t0 = performance.now(), lastAt = 0;
  function frame(now) {
    if (document.hidden) { running = false; return; }
    if (now - lastAt >= 1000 / Frame.fps - 2) {
      const dt = lastAt ? Math.min(.1, (now - lastAt) / 1000) : 1 / 60;
      lastAt = now;
      const t = (now - t0) / 1000;
      for (const fn of loops) fn(t, dt);
      if (still !== null && t >= still) { running = false; document.documentElement.dataset.still = 'done'; return; }
    }
    requestAnimationFrame(frame);
  }
  function start() {
    if (running || document.documentElement.dataset.still) return;
    running = true;
    lastAt = 0;
    requestAnimationFrame(frame);
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) start(); });
  return {stage, scene, still, fps: 60, app: true, loop(fn) { loops.push(fn); start(); }};
})();

// The island's message door (T073b): the room's machine calls
// window.island.take(msg) in this page (tvos/bridge.js). It reaches the
// theme's own message listener, so the app and the screensaver read one shape.
// It notes when it took each message, as the clock's time in ms, with the
// counters of the slots in it (`took`, the last 100), so
// tools/island_touch.mjs can time a tap on the phone to the TV.
window.island = {took: [], take(msg) {
  if (!msg || typeof msg !== 'object') return;
  const m = msg.island || {}, n = {};
  for (const k of ['look', 'fly', 'steer', 'let_go']) if (m[k]) n[k] = m[k].n;
  this.took.push({at: performance.timeOrigin + performance.now(), n, to: m.fly && m.fly.to});
  if (this.took.length > 100) this.took.shift();
  dispatchEvent(new MessageEvent('message', {data: msg}));
}};
