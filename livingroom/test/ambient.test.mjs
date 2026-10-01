import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { Ambient } from "../ambient.mjs";
import { createApp, Pairing } from "../server.mjs";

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
  const browser = {
    status: async () => ({ connected: true }),
    wake: async () => {
      wakes++;
      return false;
    },
    standby: async () => {
      standby++;
      return { message: "Standby" };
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
  for (const path of [
    "/logos/../server.mjs",
    "/fonts/../../server.mjs",
    "/logos/no-such-service.svg",
  ])
    assert.equal((await fetch(base + path)).status, 404);
  const svg = await fetch(base + "/logos/netflix.svg");
  assert.equal(svg.status, 200);
  assert.equal(svg.headers.get("content-type"), "image/svg+xml");
  const font = await fetch(base + "/fonts/geist.woff2");
  assert.equal(font.status, 200);
  assert.equal(font.headers.get("content-type"), "font/woff2");
});
