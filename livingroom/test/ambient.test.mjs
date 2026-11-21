import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { Ambient } from "../ambient.mjs";
import { createApp, Pairing, validateAction } from "../server.mjs";

test("the layouts the phone chose cross whole, and a fresh read can be asked for", async () => {
  // Chris, 2026-10-05: he picks where the time and the news stand on a
  // picture theme. The Mini keeps it and the TV page reads it from here.
  let now = 100,
    reads = 0,
    kept = {
      "74-cloud-door": "serif,rise,tl,tl,tl,br,off",
      "75-under-the-sky": "auto:2",
      "73-seaside-kitchen": '"><script>',
      "../x": "auto",
      "76-number": 5,
    };
  const ambient = new Ambient({
    clock: () => now,
    bridge: {
      request: async () => {
        reads++;
        return { ok: true, layouts: kept };
      },
    },
  });
  assert.deepEqual((await ambient.snapshot()).layouts, {
    "74-cloud-door": "serif,rise,tl,tl,tl,br,off",
    "75-under-the-sky": "auto:2",
  });
  kept = { "74-cloud-door": "auto" };
  now += 1000;
  assert.equal(Object.keys((await ambient.snapshot()).layouts).length, 2);
  assert.equal(reads, 1, "inside 45 seconds the old answer serves");
  // The phone starts the screensaver a moment after it saves a layout.
  ambient.stale();
  assert.deepEqual((await ambient.snapshot()).layouts, { "74-cloud-door": "auto" });
  assert.equal(reads, 2);
  for (const junk of [null, [], "x", 3]) {
    kept = junk;
    ambient.stale();
    assert.deepEqual((await ambient.snapshot()).layouts, {});
  }
});

test("ambient reads are shared, cached and survive a failed refresh", async () => {
  let now = 100,
    reads = 0,
    fail = false;
  const source = { weather: { temp: 60 }, wallpapers: [], music: null };
  const ambient = new Ambient({
    clock: () => now,
    bridge: {
      request: async (body) => {
        assert.deepEqual(body, { action: "ambient" });
        reads++;
        await new Promise((r) => setTimeout(r, 10));
        if (fail) throw new Error("private diagnostic");
        return { ok: true, ...source };
      },
    },
  });
  const [a, b] = await Promise.all([ambient.snapshot(), ambient.snapshot()]);
  assert.deepEqual(a, b);
  assert.equal(reads, 1);
  await ambient.snapshot();
  assert.equal(reads, 1);
  fail = true;
  now += 45001;
  const stale = await ambient.snapshot();
  assert.equal(stale.available, false);
  assert.equal(stale.weather.temp, source.weather.temp);
  assert.equal(stale.weather.fresh, false);
  assert.equal(stale.music, null);
  assert.equal(stale.error, undefined);
});

test("ambient, wake and standby preserve pairing and CSRF boundaries", async (t) => {
  let reads = 0,
    wakes = 0,
    standby = 0;
  const choices = [],
    delays = [],
    keeps = [];
  const browser = {
    status: async () => ({ connected: true }),
    wake: async () => {
      wakes++;
      return false;
    },
    standby: async (scene) => {
      standby++;
      choices.push(scene);
      return { message: "Standby" };
    },
    ambientSettings: async (delay) => {
      delays.push(delay);
      return { message: "Saved" };
    },
    keepSaver: async (scene, wallpaper) => {
      keeps.push([scene, wallpaper]);
      return { message: "Screensaver saved." };
    },
  };
  const app = createApp({
    browser,
    pairing: new Pairing(),
    ambient: {
      snapshot: async () => {
        reads++;
        return { weather: null, wallpapers: [], music: null };
      },
    },
  });
  app.server.listen(0, "127.0.0.1");
  await once(app.server, "listening");
  t.after(() => {
    app.server.closeAllConnections();
    app.server.close();
  });
  const base = "http://127.0.0.1:" + app.server.address().port;
  const cookie = "jarvis_remote=" + app.pairing.issue();
  assert.equal((await fetch(base + "/api/ambient")).status, 401);
  assert.equal(reads, 0);
  assert.equal(
    (await fetch(base + "/api/ambient", { headers: { Cookie: cookie } }))
      .status,
    200,
  );
  assert.equal(reads, 1);
  const post = (path, body, headers = {}) =>
    fetch(base + path, {
      method: "POST",
      headers: {
        Origin: base,
        "Content-Type": "application/json",
        "X-Jarvis-Remote": "1",
        Cookie: cookie,
        ...headers,
      },
      body: JSON.stringify(body),
    });
  assert.equal(
    (await post("/api/wake", {}, { Origin: "https://evil.example" })).status,
    403,
  );
  assert.equal(wakes, 0);
  assert.equal((await post("/api/wake", {})).status, 200);
  assert.equal(wakes, 1);
  assert.equal(
    (
      await post("/api/actions", {
        actions: [{ type: "standby" }, { type: "shell" }],
      })
    ).status,
    400,
  );
  assert.equal(standby, 0);
  assert.equal(
    (await post("/api/actions", { actions: [{ type: "standby" }] })).status,
    200,
  );
  assert.equal(standby, 1);
  const beforeWake = wakes;
  browser.wake = async () => {
    wakes++;
    return true;
  };
  const consumed = await post("/api/actions", {
    actions: [
      { type: "key", key: "enter" },
      { type: "launch", service: "netflix" },
    ],
  });
  assert.equal(consumed.status, 200);
  assert.equal((await consumed.json()).woke, true);
  assert.equal(wakes, beforeWake + 1, "the whole wake batch is consumed");
  browser.wake = async () => {
    wakes++;
    return false;
  };
  for (const scene of [
    "auto",
    "aurora",
    "generative",
    "sky",
    "landscape",
    "futuristic",
    "music",
  ]) {
    assert.equal(
      (await post("/api/actions", { actions: [{ type: "standby", scene }] }))
        .status,
      200,
    );
    assert.equal(choices.at(-1), scene);
  }
  assert.throws(() =>
    validateAction({ type: "standby", scene: "https://evil.example" }),
  );
  assert.deepEqual(
    validateAction({
      type: "standby",
      scene: "landscape",
      wallpaper: "0123456789abcdef",
    }),
    { type: "standby", scene: "landscape", wallpaper: "0123456789abcdef" },
  );
  assert.throws(() =>
    validateAction({
      type: "standby",
      scene: "landscape",
      wallpaper: "https://evil.example",
    }),
  );
  assert.throws(() =>
    validateAction({
      type: "standby",
      scene: "aurora",
      wallpaper: "0123456789abcdef",
    }),
  );
  // The phone's Settings page: one Smiski clip or one of the fifty themes,
  // shown now, and kept as what the TV starts on when it sits idle.
  for (const scene of ["smiski-day", "smiski-night", "smiski-dark", "12-moon-sea"]) {
    assert.deepEqual(validateAction({ type: "standby", scene }), { type: "standby", scene });
    assert.deepEqual(validateAction({ type: "ambient_settings", saver: scene }), {
      type: "ambient_settings",
      saver: scene,
    });
  }
  assert.deepEqual(
    validateAction({ type: "ambient_settings", saver: "landscape", wallpaper: "0123456789abcdef" }),
    { type: "ambient_settings", saver: "landscape", wallpaper: "0123456789abcdef" },
  );
  for (const bad of [
    { type: "standby", scene: "12-Moon Sea" },
    { type: "standby", scene: "../server" },
    { type: "ambient_settings", saver: "auto" },
    { type: "ambient_settings", saver: "music" },
    { type: "ambient_settings", saver: "https://evil.example" },
    { type: "ambient_settings", saver: "aurora", wallpaper: "0123456789abcdef" },
    { type: "ambient_settings", saver: "12-moon-sea", wallpaper: "0123456789abcdef" },
  ])
    assert.throws(() => validateAction(bad), JSON.stringify(bad));
  assert.equal(
    (
      await post("/api/actions", {
        actions: [{ type: "ambient_settings", saver: "12-moon-sea" }],
      })
    ).status,
    200,
  );
  assert.deepEqual(keeps.at(-1), ["12-moon-sea", undefined]);
  for (const idleMinutes of [0, 2, 5, 10, 15]) {
    assert.equal(
      (
        await post("/api/actions", {
          actions: [{ type: "ambient_settings", idleMinutes }],
        })
      ).status,
      200,
    );
    assert.equal(delays.at(-1), idleMinutes);
  }
  assert.throws(() =>
    validateAction({ type: "ambient_settings", idleMinutes: -1 }),
  );
  assert.throws(() =>
    validateAction({ type: "ambient_settings", idleMinutes: "2" }),
  );
  assert.equal(
    (
      await post(
        "/api/actions",
        { actions: [{ type: "ambient_settings", idleMinutes: 2 }] },
        { Origin: "https://evil.example" },
      )
    ).status,
    403,
  );
  for (const path of [
    "/logos/../server.mjs",
    "/fonts/../../server.mjs",
    "/logos/no-such-service.svg",
  ])
    assert.equal((await fetch(base + path)).status, 404);
  const svg = await fetch(base + "/logos/netflix.svg");
  assert.equal(svg.status, 200);
  assert.equal(svg.headers.get("content-type"), "image/svg+xml");
  // An app named with digits has its logo too (2048, Chris 2026-11-20).
  assert.equal((await fetch(base + "/logos/2048.svg")).status, 200);
  const font = await fetch(base + "/fonts/geist.woff2");
  assert.equal(font.status, 200);
  assert.equal(font.headers.get("content-type"), "font/woff2");
});

test('private gateway requires both its key and configured source; paired remotes remain independent', async t => {
  const key='a'.repeat(64);
  const app=createApp({browser:{status:async()=>({connected:true})},gateway:{key,peers:['127.0.0.1']}});
  app.server.listen(0,'127.0.0.1');await once(app.server,'listening');
  t.after(()=>{app.server.closeAllConnections();app.server.close();});
  const base='http://127.0.0.1:'+app.server.address().port;
  assert.equal((await fetch(base+'/api/status',{headers:{'X-Jarvis-Gateway':key}})).status,200);
  assert.equal((await fetch(base+'/api/status',{headers:{'X-Jarvis-Gateway':'b'.repeat(64)}})).status,401);
  assert.equal((await fetch(base+'/api/status')).status,401);
  const cookie='jarvis_remote='+app.pairing.issue();
  assert.equal((await fetch(base+'/api/status',{headers:{Cookie:cookie}})).status,200);
  app.server.closeAllConnections();
  const wrongPeer=createApp({browser:{status:async()=>({connected:true})},gateway:{key,peers:['192.168.1.142']}});
  wrongPeer.server.listen(0,'127.0.0.1');await once(wrongPeer.server,'listening');
  t.after(()=>{wrongPeer.server.closeAllConnections();wrongPeer.server.close();});
  assert.equal((await fetch('http://127.0.0.1:'+wrongPeer.server.address().port+'/api/status',{headers:{'X-Jarvis-Gateway':key}})).status,401);
});
