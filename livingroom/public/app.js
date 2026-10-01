(() => {
  "use strict";
  const $ = (s) => document.querySelector(s),
    $$ = (s) => [...document.querySelectorAll(s)];
  const tv = document.body.dataset.view === "tv";
  let connected = false,
    authenticated = false,
    busy = false,
    queue = [],
    polling = false,
    lastTitle = "",
    tab = tv ? "apps" : "remote",
    focusedServiceId = "netflix";
  const feedback = (text, error = false) => {
    $("#feedback").textContent = text;
    $("#feedback").classList.toggle("error", error);
    if (!tv) {
      $("#typing-feedback").textContent = text;
      $("#typing-feedback").classList.toggle("error", error);
    }
  };
  function pairingNeeded() {
    authenticated = false;
    connected = false;
    queue = [];
    if (!tv) {
      for (const d of $$("dialog[open]")) d.close();
      $("#pair-panel").hidden = false;
      $("#controls").hidden = true;
      $("#controls").disabled = true;
      $("#unpair").hidden = true;
      $("#remote-title").textContent = "{ jarvis }";
      $("#alive-dot").classList.remove("alive");
    }
    $("#connection").textContent = "Pair your phone with the TV.";
  }
  async function api(path, body) {
    const r = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      credentials: "same-origin",
      cache: "no-store",
      headers:
        body === undefined
          ? {}
          : { "Content-Type": "application/json", "X-Jarvis-Remote": "1" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(
        ["/api/ambient", "/api/command"].includes(path) ||
          path.startsWith("/api/lights")
          ? 30000
          : 10000,
      ),
    });
    const data = await r.json();
    if (!r.ok) {
      if (r.status === 401 && path !== "/api/pair") pairingNeeded();
      throw new Error(data.error || "P3 did not accept that control.");
    }
    return data;
  }
  async function flush() {
    if (busy || !queue.length || !connected) return;
    busy = true;
    const actions = queue.splice(0, 32);
    try {
      const r = await api("/api/actions", { actions });
      if (actions.some((a) => !["move", "scroll"].includes(a.type)))
        feedback(r.message || "Sent to P3.");
    } catch (e) {
      queue = [];
      connected = false;
      browserReady();
      feedback(e.message, true);
    } finally {
      busy = false;
      if (queue.length) setTimeout(flush, 0);
    }
  }
  function send(action) {
    if (!connected) {
      feedback("Connect to the P3 first.", true);
      return;
    }
    const last = queue.at(-1);
    if (
      ["move", "scroll"].includes(action.type) &&
      last?.type === action.type &&
      Math.abs(last.dx + action.dx) <= 2000 &&
      Math.abs(last.dy + action.dy) <= 2000
    ) {
      last.dx += action.dx;
      last.dy += action.dy;
    } else if (queue.length < 32) queue.push(action);
    else {
      feedback("Controls are catching up. Try again in a moment.", true);
      return;
    }
    if (!busy) setTimeout(flush, 30);
  }
  async function ordered(path, body) {
    if (path === "/api/command" && !connected) return api(path, body);
    while (busy || queue.length) {
      await flush();
      await new Promise((r) => setTimeout(r, 30));
      if (!connected) throw new Error("Connect to the P3 first.");
    }
    if (!connected) throw new Error("Connect to the P3 first.");
    busy = true;
    try {
      return await api(path, body);
    } finally {
      busy = false;
      if (queue.length) setTimeout(flush, 0);
    }
  }
  function browserReady() {
    for (const el of $$(
      "[data-key],[data-action],[data-service],#sensitivity,#standby-control",
    ))
      el.disabled = !connected;
    if (!tv) {
      const asking =
        $("[data-type-target=jarvis]").getAttribute("aria-pressed") === "true";
      for (const el of $$("#keyboard-form textarea,#keyboard-form button"))
        el.disabled = !connected && !asking;
      $("#touchpad").setAttribute("aria-disabled", String(!connected));
      $("#alive-dot").classList.toggle("alive", connected);
    }
  }
  async function status() {
    if (polling) return;
    polling = true;
    try {
      const s = await api("/api/status");
      authenticated = true;
      connected = s.connected;
      if (!tv) {
        $("#pair-panel").hidden = true;
        $("#controls").hidden = false;
        $("#controls").disabled = false;
        $("#unpair").hidden = false;
        $("#remote-title").textContent = "Living room";
      }
      browserReady();
      $("#connection").textContent = s.connected
        ? "Connected · " + (s.title || "P3 browser")
        : "P3 is online. Start Jarvis on its Windows desktop.";
      if (!s.connected)
        feedback("P3 is online. Start Jarvis on its Windows desktop.", true);
      if (s.title !== lastTitle) {
        lastTitle = s.title;
        queue = [];
      }
    } catch (e) {
      connected = false;
      browserReady();
      if (authenticated) {
        if (!tv) $("#controls").disabled = true;
        $("#connection").textContent =
          "P3 unreachable. Check Wi-Fi, then Reconnect.";
        feedback("P3 unreachable. Check Wi-Fi, then Reconnect.", true);
      }
    } finally {
      polling = false;
    }
  }
  async function display() {
    try {
      const s = await api("/api/display");
      authenticated = true;
      $("#tv-code").textContent = s.pin;
      const url =
        s.urls.find((u) =>
          /192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\./.test(u),
        ) || s.urls[0];
      $("#remote-url").textContent =
        url?.replace(/^http:\/\//, "") || "Open /remote on this P3";
      $("#remote-url").href = url || "/remote";
      await status();
      loadLights();
      loadAmbient();
    } catch (e) {
      $("#connection").textContent = e.message;
    }
  }
  function focusService(id) {
    focusedServiceId = id;
    for (const b of $$("[data-service]"))
      b.classList.toggle("is-focused", b.dataset.service === id);
    const b = $(`[data-service="${id}"]`);
    for (const caption of $$("[data-focused-caption]"))
      caption.textContent = b?.getAttribute("aria-label") || "";
  }
  async function loadCatalog() {
    try {
      const { services } = await api("/api/catalog");
      for (const container of $$("[data-services]"))
        for (const s of services.filter(
          (s) => s.group === container.dataset.services,
        )) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "service";
          b.dataset.service = s.id;
          b.setAttribute("aria-label", s.name);
          if (tv) {
            const img = document.createElement("img");
            img.src = "/logos/" + s.id + ".svg";
            img.alt = "";
            img.draggable = false;
            b.append(img);
          } else b.textContent = s.name;
          b.addEventListener("focus", () => focusService(s.id));
          if (tv) b.addEventListener("pointerenter", () => focusService(s.id));
          b.addEventListener("click", () => {
            focusService(s.id);
            feedback("Opening " + s.name + " on the TV");
            send({ type: "launch", service: s.id });
          });
          container.append(b);
        }
      for (const el of $$("[data-count]"))
        el.textContent = services.filter(
          (s) => s.group === el.dataset.count,
        ).length;
      focusService(focusedServiceId);
      browserReady();
    } catch (e) {
      feedback(e.message, true);
    }
  }
  function changeTab(mode) {
    tab = mode;
    for (const b of $$("[data-mode]"))
      b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
    for (const panel of $$("[data-panel]"))
      panel.hidden = panel.dataset.panel !== mode;
    loadLights();
    if (tv) {
      const b = $(`[data-panel="${mode}"] [data-service]`);
      if (b) b.focus();
      else $(`[data-panel="${mode}"] button`)?.focus();
    }
  }
  $$("[data-mode]").forEach((b) =>
    b.addEventListener("click", () => changeTab(b.dataset.mode)),
  );
  $$("[data-key]").forEach((b) =>
    b.addEventListener("click", () =>
      send({ type: "key", key: b.dataset.key }),
    ),
  );
  $$("[data-action]").forEach((b) =>
    b.addEventListener("click", () => send({ type: b.dataset.action })),
  );

  let lights = [],
    loadingLights = false,
    changingLights = false;
  const roomVisible = () => tv || tab === "livingroom";
  const shortName = (name) =>
    ({
      "Living room lamp": "Lamp",
      "living room TV light": "TV light",
      "Living room ikea lamp": "IKEA lamp",
    })[name] || name;
  const lightValue = (l) =>
    l.reachable === false
      ? "Not answering"
      : l.on
        ? (l.supports || []).some((s) => /brightness/i.test(s)) &&
          Number.isFinite(l.brightness)
          ? l.brightness + "%"
          : "On"
        : "Off";
  const swatches = [
    ["ffa757", "Warm white"],
    ["fffce1", "Soft white"],
    ["ff7a00", "Orange"],
    ["00dcff", "Cyan"],
    ["6020ff", "Violet"],
  ];
  function powerButton(l, quick = false) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = quick ? "quick-light" : "toggle";
    b.dataset.lightPower = l.name;
    b.setAttribute("aria-pressed", String(Boolean(l.on)));
    b.setAttribute("aria-label", (l.on ? "Turn off " : "Turn on ") + l.name);
    if (quick) {
      const name = document.createElement("span");
      name.className = "light-short-name";
      name.textContent = shortName(l.name);
      const value = document.createElement("span");
      value.className = "light-value";
      value.textContent = lightValue(l);
      b.append(name, value);
    }
    const track = document.createElement("span");
    track.className = "toggle-track";
    track.setAttribute("aria-hidden", "true");
    b.append(track);
    b.addEventListener("click", () => setLight({ name: l.name, on: !l.on }));
    return b;
  }
  function renderLights() {
    const list = $("#light-list");
    if (
      list.contains(document.activeElement) &&
      document.activeElement.matches("input")
    )
      return;
    list.replaceChildren();
    if (tv) $("#quick-lights").replaceChildren();
    for (const l of lights) {
      if (tv) $("#quick-lights").append(powerButton(l, true));
      const card = document.createElement("article");
      card.className = "light-card";
      card.dataset.light = l.name;
      card.style.setProperty(
        "--light-color",
        "#" + (/^[0-9a-f]{6}$/i.test(l.color) ? l.color : "ffa757"),
      );
      card.style.setProperty(
        "--glow",
        l.on ? String(((l.brightness ?? 100) / 100) * 0.35) : "0",
      );
      const heading = document.createElement("div");
      heading.className = "light-heading";
      const info = document.createElement("div"),
        name = document.createElement("strong"),
        state = document.createElement("small");
      name.textContent = shortName(l.name);
      state.textContent = tv ? l.name : lightValue(l);
      info.append(name, state);
      heading.append(info, powerButton(l));
      card.append(heading);
      const dim = (l.supports || []).some((s) => /brightness/i.test(s)),
        color = (l.supports || []).some((s) => /color/i.test(s));
      const big = document.createElement("div");
      big.className = "light-big";
      big.textContent =
        l.reachable === false
          ? "—"
          : dim
            ? String(l.on ? (l.brightness ?? "—") : 0)
            : l.on
              ? "On"
              : "Off";
      if (dim) {
        const unit = document.createElement("small");
        unit.textContent = "%";
        big.append(unit);
      }
      card.append(big);
      if (dim) {
        const wrap = document.createElement("label");
        wrap.className = "brightness-control";
        const label = document.createElement("span");
        label.className = "sr-only";
        label.textContent = "Brightness for " + l.name;
        const range = document.createElement("input");
        range.type = "range";
        range.min = 1;
        range.max = 100;
        range.step = 1;
        range.value = l.brightness ?? 60;
        range.setAttribute("aria-label", label.textContent);
        range.style.setProperty("--level", range.value + "%");
        range.addEventListener("input", () => {
          range.style.setProperty("--level", range.value + "%");
          big.firstChild.textContent = range.value;
        });
        range.addEventListener("change", () => {
          range.blur();
          setLight({ name: l.name, on: true, brightness: Number(range.value) });
        });
        wrap.append(label, range);
        card.append(wrap);
      }
      if (color) {
        const row = document.createElement("div");
        row.className = "light-swatches";
        const label = document.createElement("span");
        label.className = "eyebrow";
        label.textContent = "Colour";
        row.append(label);
        for (const [hex, label] of swatches) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "swatch";
          b.style.setProperty("--swatch", "#" + hex);
          b.setAttribute("aria-label", label + " for " + l.name);
          b.setAttribute(
            "aria-pressed",
            String(l.color?.toLowerCase() === hex),
          );
          b.addEventListener("click", () =>
            setLight({ name: l.name, on: true, color: hex }),
          );
          row.append(b);
        }
        card.append(row);
      }
      if (!dim && !color) {
        const note = document.createElement("p");
        note.className = "plug-note";
        note.textContent = tv
          ? "This lamp is on a smart plug, so it only turns on and off."
          : "Smart plug: on and off only.";
        card.append(note);
      }
      list.append(card);
    }
  }
  async function loadLights() {
    if (loadingLights || changingLights || !roomVisible() || !authenticated)
      return;
    loadingLights = true;
    try {
      const r = await api("/api/lights");
      lights = r.lights;
      renderLights();
      const text = lights.length
        ? lights.filter((l) => l.on).length +
          " of " +
          lights.length +
          " lights on"
        : "No living-room lights reported.";
      $("#light-status").textContent = text;
      if (tv) $("#quick-light-status").textContent = "";
    } catch (e) {
      $("#light-status").textContent = e.message;
      if (tv) $("#quick-light-status").textContent = e.message;
    } finally {
      loadingLights = false;
    }
  }
  async function setLight(patch) {
    if (changingLights) return;
    changingLights = true;
    for (const el of $$(
      "[data-light-all],.light-card button,.light-card input,.quick-light",
    ))
      el.disabled = true;
    try {
      const r = await api("/api/lights/set", patch);
      feedback(r.message);
    } catch (e) {
      feedback(e.message, true);
    } finally {
      changingLights = false;
      for (const el of $$(
        "[data-light-all],.light-card button,.light-card input,.quick-light",
      ))
        el.disabled = false;
      await loadLights();
    }
  }
  $$("[data-light-all]").forEach((b) =>
    b.addEventListener("click", () =>
      setLight({ name: "all", on: b.dataset.lightAll === "on" }),
    ),
  );
  $("#lights-refresh").addEventListener("click", loadLights);
  setInterval(() => {
    if (!document.hidden) loadLights();
  }, 30000);

  let ambient = { weather: null, wallpapers: [], music: null },
    ambientLoading = false;
  async function loadAmbient() {
    if (!tv || !authenticated || ambientLoading) return;
    ambientLoading = true;
    try {
      const data = await api("/api/ambient");
      ambient = data;
      renderWeather();
      updateSaverData();
    } catch {
      /* The clock and local savers always remain available. */
    } finally {
      ambientLoading = false;
    }
  }
  function tickClock() {
    const now = new Date(),
      parts = new Intl.DateTimeFormat("en-US", {
        hour: "numeric",
        minute: "2-digit",
        hour12: true,
      }).formatToParts(now);
    const clock = parts
      .filter(
        (p) =>
          (p.type !== "dayPeriod" && p.type !== "literal") ||
          (p.type === "literal" && p.value === ":"),
      )
      .map((p) => p.value)
      .join("");
    for (const el of $$("[data-clock]")) el.textContent = clock;
    for (const el of $$("[data-ampm]"))
      el.textContent = parts.find((p) => p.type === "dayPeriod")?.value || "";
    const date = now.toLocaleDateString("en-US", {
      weekday: "long",
      month: "short",
      day: "numeric",
    });
    for (const el of $$("[data-date]")) el.textContent = date;
  }
  function renderWeather() {
    const w = ambient.weather;
    const night = new Date().getHours() < 6 || new Date().getHours() >= 18;
    const condition = !w
      ? "unknown"
      : /rain|drizzle|showers|storm|snow/i.test(w.sky)
        ? "rain"
        : /cloud|overcast|fog/i.test(w.sky)
          ? "cloudy"
          : "clear";
    for (const sky of $$("[data-weather-sky]")) {
      sky.dataset.sky = night ? "night" : "day";
      sky.dataset.condition = condition;
    }
    const desc = w
      ? w.sky.charAt(0).toUpperCase() + w.sky.slice(1)
      : "Weather unavailable";
    const low = w && Number.isFinite(w.low) ? " · low " + w.low + "°" : "";
    if (tv) {
      $("[data-weather-period]").textContent = w
        ? w.fresh === false
          ? "Last forecast"
          : night
            ? "Tonight"
            : "Outside"
        : "Outside";
      $("[data-temperature]").textContent = w ? w.temp + "°" : "—";
      $("[data-weather-description]").textContent = desc + low;
      for (const el of $$("[data-weather-summary]"))
        el.textContent = w
          ? w.temp +
            "° " +
            desc +
            low +
            (w.fresh === false ? " · last forecast" : "")
          : "";
    }
  }
  function safeImage(src, hosts) {
    try {
      const u = new URL(src);
      return u.protocol === "https:" &&
        hosts.includes(u.hostname) &&
        !u.username &&
        !u.password &&
        !u.port
        ? u.href
        : null;
    } catch {
      return null;
    }
  }
  function updateSaverData() {
    for (const [kind, source, host] of [
      ["landscape", "bing", "www.bing.com"],
      ["futuristic", "wallhaven", "w.wallhaven.cc"],
    ]) {
      const pool = (ambient.wallpapers || []).filter(
        (w) => w.from === source && safeImage(w.src, [host]),
      );
      const image = $("#" + kind + "-art");
      if (pool.length) {
        const pick = pool[Math.floor(Date.now() / 180000) % pool.length];
        if (image.getAttribute("src") !== pick.src) image.src = pick.src;
        image.alt = pick.title || "";
      } else image.removeAttribute("src");
    }
    const m = ambient.music;
    if (m?.playing && safeImage(m.art, ["i.scdn.co"])) {
      $("#album-art").src = m.art;
      $("#track-name").textContent = m.track || "";
      $("#artist-name").textContent = m.artist || "";
    } else $("#album-art").removeAttribute("src");
    if (!$("#standby").hidden && !availableSavers().includes(activeSaver))
      rotateSaver();
  }
  const imageReady = (id) => {
    const img = $(id);
    return Boolean(img.getAttribute("src") && img.complete && img.naturalWidth);
  };
  function availableSavers() {
    const savers = ["generative", "aurora"];
    if (ambient.weather) savers.push("sky");
    if (imageReady("#landscape-art")) savers.unshift("landscape");
    if (imageReady("#futuristic-art")) savers.splice(1, 0, "futuristic");
    if (ambient.music?.playing && imageReady("#album-art"))
      savers.push("music");
    return savers;
  }
  let activeSaver = "generative",
    lastActivity = Date.now(),
    lastRotation = 0,
    waking = false,
    frame = 0;
  function rotateSaver(pick) {
    const list = availableSavers();
    activeSaver = list.includes(pick)
      ? pick
      : list[(list.indexOf(activeSaver) + 1) % list.length];
    for (const el of $$("[data-saver]"))
      el.classList.toggle("active", el.dataset.saver === activeSaver);
    lastRotation = Date.now();
    cancelAnimationFrame(frame);
    if (activeSaver === "generative" && !document.hidden) startGenerative();
  }
  function sleepStage(pick) {
    if (!tv || !$("#standby").hidden || waking) return false;
    $("#standby").hidden = false;
    rotateSaver(pick || "generative");
    loadAmbient();
    return true;
  }
  function wakeStage() {
    if (!tv || $("#standby").hidden) return false;
    if (waking) return true;
    waking = true;
    cancelAnimationFrame(frame);
    $("#standby").classList.add("waking");
    setTimeout(() => {
      $("#standby").hidden = true;
      $("#standby").classList.remove("waking");
      waking = false;
      lastActivity = Date.now();
      changeTab("apps");
    }, 450);
    return true;
  }
  function stars(container, count) {
    let seed = 7;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < count; i++) {
      const star = document.createElement("i");
      star.className = "star";
      const size = random() < 0.15 ? 3 : random() < 0.5 ? 2 : 1.4;
      Object.assign(star.style, {
        left: random() * 100 + "%",
        top: random() * 70 + "%",
        width: size + "px",
        height: size + "px",
      });
      star.style.setProperty("--twinkle", 2.2 + random() * 4 + "s");
      star.style.setProperty("--delay", -random() * 6 + "s");
      container.append(star);
    }
  }
  function startGenerative() {
    const c = $("#light-canvas"),
      ctx = c.getContext("2d"),
      W = 1920,
      H = 1080,
      colors = [
        "rgba(26,142,210,.55)",
        "rgba(255,252,225,.45)",
        "rgba(240,122,82,.6)",
        "rgba(157,178,217,.5)",
        "rgba(246,185,166,.5)",
      ];
    let seed = 7;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647,
      spawn = (p) => {
        const a = random() * Math.PI * 2,
          r = 260 + random() * 260;
        Object.assign(p, {
          x: W / 2 + Math.cos(a) * r,
          y: H / 2 + Math.sin(a) * r * 0.62,
          life: 200 + random() * 500,
          color: colors[Math.floor(random() * colors.length)],
        });
        return p;
      };
    const ps = Array.from({ length: 1700 }, () => spawn({}));
    ctx.globalCompositeOperation = "source-over";
    ctx.fillStyle = "#08080c";
    ctx.fillRect(0, 0, W, H);
    const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const step = (t) => {
      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "rgba(8,8,12,.075)";
      ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";
      const R = 330 + Math.sin(t * 0.0004) * 90,
        cx = W / 2 + Math.sin(t * 0.00013) * 120,
        cy = H / 2 + Math.cos(t * 0.00017) * 50;
      for (const p of ps) {
        const dx = p.x - cx,
          dy = (p.y - cy) / 0.62,
          d = Math.hypot(dx, dy) || 1,
          f =
            Math.sin(p.x * 0.003 + t * 0.0003) *
            Math.cos(p.y * 0.0035 - t * 0.0002) *
            4;
        p.x +=
          ((-dy / d) * 1.1 + Math.cos(f) * 0.9 - ((d - R) / d) * dx * 0.006) *
          1.5;
        p.y +=
          ((dx / d) * 1.1 * 0.62 +
            Math.sin(f) * 0.9 -
            ((d - R) / d) * dy * 0.006 * 0.62) *
          1.5;
        if (--p.life < 0 || p.x < 0 || p.x > W || p.y < 0 || p.y > H) spawn(p);
        ctx.fillStyle = p.color;
        ctx.fillRect(p.x, p.y, 1.8, 1.8);
      }
      if (
        !reduced &&
        activeSaver === "generative" &&
        !$("#standby").hidden &&
        !document.hidden &&
        !waking
      )
        frame = requestAnimationFrame(step);
    };
    if (reduced) for (let i = 0; i < 120; i++) step(i * 16);
    else frame = requestAnimationFrame(step);
  }
  function musicProgress() {
    const m = ambient.music;
    if (!m) return;
    const duration = m.duration_ms,
      at =
        (m.progress_ms || 0) +
        Math.max(0, Date.now() - (m.at || Date.now() / 1000) * 1000);
    $("#track-progress").hidden = !Number.isFinite(duration) || duration <= 0;
    if (duration > 0) {
      $("#music-progress").value = Math.min(1, at / duration);
      const fmt = (ms) =>
        Math.floor(ms / 60000) +
        ":" +
        String(Math.floor(ms / 1000) % 60).padStart(2, "0");
      $("#music-at").textContent = fmt(Math.min(duration, at));
      $("#music-total").textContent = fmt(duration);
    }
  }

  if (tv) {
    window.jarvisStage = { wake: wakeStage, sleep: sleepStage };
    const fit = () =>
      $("#tv-stage").style.setProperty(
        "--stage-scale",
        Math.min(innerWidth / 1920, innerHeight / 1080),
      );
    fit();
    addEventListener("resize", fit);
    for (const el of $$(".stars"))
      stars(
        el,
        el.closest(".weather-card") ? 24 : el.closest(".aurora") ? 70 : 110,
      );
    tickClock();
    renderWeather();
    setInterval(tickClock, 15000);
    setInterval(() => {
      if (!document.hidden) loadAmbient();
    }, 60000);
    setInterval(() => {
      if (!document.hidden && document.hasFocus()) {
        if ($("#standby").hidden && Date.now() - lastActivity >= 300000)
          sleepStage();
        else if (
          !$("#standby").hidden &&
          !waking &&
          Date.now() - lastRotation >= 180000
        ) {
          updateSaverData();
          rotateSaver();
        }
      }
      musicProgress();
    }, 1000);
    document.addEventListener("visibilitychange", () => {
      cancelAnimationFrame(frame);
      if (!document.hidden) {
        lastActivity = Date.now();
        if (!$("#standby").hidden) rotateSaver(activeSaver);
      }
    });
    for (const name of ["pointerdown", "keydown", "wheel"])
      document.addEventListener(
        name,
        (e) => {
          lastActivity = Date.now();
          if (wakeStage()) {
            e.preventDefault();
            e.stopImmediatePropagation();
          }
        },
        true,
      );
    document.addEventListener("pointermove", () => {
      lastActivity = Date.now();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        changeTab("apps");
        e.preventDefault();
        return;
      }
      if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key))
        return;
      const scope = $(`[data-panel="${tab}"]`),
        current = document.activeElement;
      if (current.matches("input,textarea")) return;
      const buttons = [...scope.querySelectorAll("button,input")].filter(
        (b) => !b.disabled && b.getClientRects().length,
      );
      if (!buttons.length) return;
      const pos = current.getBoundingClientRect(),
        cx = pos.x + pos.width / 2,
        cy = pos.y + pos.height / 2;
      let best = null,
        score = Infinity;
      for (const b of buttons) {
        if (b === current) continue;
        const r = b.getBoundingClientRect(),
          dx = r.x + r.width / 2 - cx,
          dy = r.y + r.height / 2 - cy;
        const along = {
            ArrowRight: dx,
            ArrowLeft: -dx,
            ArrowDown: dy,
            ArrowUp: -dy,
          }[e.key],
          across = ["ArrowLeft", "ArrowRight"].includes(e.key)
            ? Math.abs(dy)
            : Math.abs(dx);
        if (along > 4 && along + across * 3 < score) {
          best = b;
          score = along + across * 3;
        }
      }
      (best || buttons[0]).focus();
      e.preventDefault();
    });
    display();
    setInterval(display, 60000);
  } else {
    // Mobile Safari's keyboard resizes the visual viewport, rather than
    // always updating vh/dvh. Keep both sheets above the native keyboard.
    const fitSheets = () => {
      const v = window.visualViewport;
      document.documentElement.style.setProperty(
        "--visible-height",
        (v?.height || innerHeight) + "px",
      );
      document.documentElement.style.setProperty(
        "--keyboard-offset",
        Math.max(
          0,
          innerHeight - (v?.height || innerHeight) - (v?.offsetTop || 0),
        ) + "px",
      );
    };
    fitSheets();
    window.visualViewport?.addEventListener("resize", fitSheets);
    window.visualViewport?.addEventListener("scroll", fitSheets);
    addEventListener("resize", fitSheets);
    let padMode = "pointer",
      typeTarget = "tv";
    const code = $("#pair-code");
    function drawCode() {
      const value = code.value.replace(/\D/g, "").slice(0, 6);
      code.value = value;
      $$(".code-boxes span").forEach((el, i) => {
        el.textContent = value[i] || "";
        el.classList.toggle("current", i === Math.min(value.length, 5));
      });
    }
    code.addEventListener("input", drawCode);
    drawCode();
    $("#pair-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("#pair-error").textContent = "";
      const b = e.submitter || $("#pair-form button");
      b.disabled = true;
      try {
        await api("/api/pair", { pin: code.value });
        code.value = "";
        drawCode();
        await status();
        loadLights();
      } catch (err) {
        $("#pair-error").textContent = err.message;
      } finally {
        b.disabled = false;
      }
    });
    $("#device-settings").addEventListener("click", () =>
      $("#settings-sheet").showModal(),
    );
    $$("[data-close]").forEach((b) =>
      b.addEventListener("click", () => $("#" + b.dataset.close).close()),
    );
    for (const d of $$("dialog"))
      d.addEventListener("click", (e) => {
        if (e.target === d) {
          const r = d.getBoundingClientRect();
          if (
            e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom
          )
            d.close();
        }
      });
    $("#reconnect").addEventListener("click", async () => {
      await status();
      loadLights();
      $("#settings-sheet").close();
    });
    $("#unpair").addEventListener("click", async () => {
      try {
        await api("/api/unpair", {});
        pairingNeeded();
      } catch (e) {
        feedback(e.message, true);
      }
    });
    $("#standby-control").addEventListener("click", () => {
      send({ type: "standby" });
      $("#settings-sheet").close();
    });
    const speed = $("#sensitivity");
    try {
      const saved = Number(localStorage.getItem("jarvis-pointer-speed"));
      if (saved >= 0.5 && saved <= 3) speed.value = saved;
    } catch {}
    speed.addEventListener("input", () => {
      $("#speed-value").textContent = speed.value + "×";
      speed.style.setProperty(
        "--level",
        ((Number(speed.value) - 0.5) / 2.5) * 100 + "%",
      );
      try {
        localStorage.setItem("jarvis-pointer-speed", speed.value);
      } catch {}
    });
    speed.dispatchEvent(new Event("input"));
    function openTyping() {
      typeTarget = "tv";
      updateTarget();
      $("#typing-sheet").showModal();
      $("#keyboard-text").focus();
    }
    $("#open-typing").addEventListener("click", openTyping);
    function updateTarget() {
      for (const b of $$("[data-type-target]"))
        b.setAttribute(
          "aria-pressed",
          String(b.dataset.typeTarget === typeTarget),
        );
      $("#typing-help").textContent =
        typeTarget === "tv"
          ? "Click a field on the TV first. Your text goes there when you send it."
          : "Open a service, search YouTube, or change the living-room lights.";
      $("#keyboard-text").maxLength = typeTarget === "tv" ? 2000 : 500;
      $("#keyboard-text").placeholder =
        typeTarget === "tv"
          ? "Start typing…"
          : "Open HBO Max, or dim lights to 30%";
      $(".typing-keys").hidden = typeTarget !== "tv";
      $(".check").hidden = typeTarget !== "tv";
      for (const el of $$("#keyboard-form textarea,#keyboard-form button"))
        el.disabled = typeTarget === "tv" && !connected;
    }
    $$("[data-type-target]").forEach((b) =>
      b.addEventListener("click", () => {
        typeTarget = b.dataset.typeTarget;
        updateTarget();
        $("#keyboard-text").focus();
      }),
    );
    $("#keyboard-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const input = $("#keyboard-text"),
        text = input.value;
      if (!text.trim()) return;
      const b = e.submitter || $("#keyboard-form button");
      b.disabled = true;
      try {
        let accepted = true;
        if (typeTarget === "jarvis") {
          if (text.length > 500)
            throw new Error("Keep Jarvis requests under 500 characters.");
          const r = await ordered("/api/command", { text });
          feedback(r.message);
          accepted = !r.woke;
          if (tab === "livingroom") loadLights();
        } else {
          const actions = [{ type: "text", text }];
          if ($("#keyboard-enter").checked)
            actions.push({ type: "key", key: "enter" });
          const r = await ordered("/api/actions", { actions });
          accepted = !r.woke;
          feedback(
            r.woke
              ? "TV awake. Click a field, then send your text again."
              : "Text sent to TV.",
          );
        }
        if (accepted && input.value === text) input.value = "";
      } catch (err) {
        feedback(err.message, true);
      } finally {
        b.disabled = typeTarget === "tv" && !connected;
      }
    });
    const pad = $("#touchpad"),
      pointers = new Map();
    let start = null,
      last = null,
      multiple = false,
      distance = 0,
      held = false,
      holdTimer = 0,
      arrowTravel = { x: 0, y: 0 };
    function center() {
      const ps = [...pointers.values()];
      return ps.length
        ? {
            x: ps.reduce((n, p) => n + p.x, 0) / ps.length,
            y: ps.reduce((n, p) => n + p.y, 0) / ps.length,
          }
        : null;
    }
    function endGesture() {
      clearTimeout(holdTimer);
      pointers.clear();
      start = null;
      last = null;
      $("#touch-marker").hidden = true;
    }
    $$("[data-pad-mode]").forEach((b) =>
      b.addEventListener("click", () => {
        endGesture();
        padMode = b.dataset.padMode;
        pad.dataset.pad = padMode;
        for (const item of $$("[data-pad-mode]"))
          item.setAttribute("aria-pressed", String(item === b));
        $("#pad-direction").textContent = "";
        $("#pad-instruction").textContent =
          padMode === "pointer"
            ? "Slide to move · Tap to click"
            : "Swipe to move · Tap to select";
        $("#pad-detail").textContent =
          padMode === "pointer"
            ? "Two fingers to scroll · hold for right click"
            : "Hold and keep swiping to repeat";
        pad.setAttribute(
          "aria-label",
          padMode === "pointer"
            ? "Pointer: slide to move, tap to click, two fingers to scroll, hold to right click"
            : "Arrows: swipe to move, tap to select",
        );
      }),
    );
    const mark = (e) => {
      const r = pad.getBoundingClientRect();
      Object.assign($("#touch-marker").style, {
        left: e.clientX - r.left + "px",
        top: e.clientY - r.top + "px",
      });
      $("#touch-marker").hidden = false;
    };
    pad.addEventListener("contextmenu", (e) => e.preventDefault());
    pad.addEventListener("pointerdown", (e) => {
      if (e.target.closest("button") || !connected) return;
      e.preventDefault();
      try {
        pad.setPointerCapture(e.pointerId);
      } catch {}
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pointers.size === 1) {
        start = center();
        distance = 0;
        multiple = false;
        held = false;
        arrowTravel = { x: 0, y: 0 };
        if (padMode === "pointer")
          holdTimer = setTimeout(() => {
            if (pointers.size === 1 && distance < 10) {
              held = true;
              send({ type: "click", button: "right" });
            }
          }, 600);
      } else {
        multiple = true;
        clearTimeout(holdTimer);
      }
      last = center();
      mark(e);
    });
    pad.addEventListener("pointermove", (e) => {
      if (!pointers.has(e.pointerId)) return;
      pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      const next = center();
      if (!last) {
        last = next;
        return;
      }
      const dx = next.x - last.x,
        dy = next.y - last.y;
      distance += Math.hypot(dx, dy);
      if (distance > 10) clearTimeout(holdTimer);
      if (!held) {
        if (padMode === "arrows") {
          arrowTravel.x += dx;
          arrowTravel.y += dy;
          if (
            Math.max(Math.abs(arrowTravel.x), Math.abs(arrowTravel.y)) >= 36
          ) {
            const key =
              Math.abs(arrowTravel.x) > Math.abs(arrowTravel.y)
                ? arrowTravel.x > 0
                  ? "right"
                  : "left"
                : arrowTravel.y > 0
                  ? "down"
                  : "up";
            send({ type: "key", key });
            $("#pad-direction").textContent =
              key.charAt(0).toUpperCase() + key.slice(1);
            arrowTravel = { x: 0, y: 0 };
          }
        } else {
          const factor = pointers.size > 1 ? 2 : Number(speed.value);
          const bounded = (n) => Math.max(-2000, Math.min(2000, n * factor));
          send({
            type: pointers.size > 1 ? "scroll" : "move",
            dx: pointers.size > 1 ? -bounded(dx) : bounded(dx),
            dy: pointers.size > 1 ? -bounded(dy) : bounded(dy),
          });
        }
      }
      last = next;
      mark(e);
    });
    function lift(e, cancel) {
      if (!pointers.has(e.pointerId)) return;
      clearTimeout(holdTimer);
      pointers.delete(e.pointerId);
      if (!pointers.size) {
        if (!cancel && !multiple && !held && distance < 10 && start) {
          if (padMode === "arrows") send({ type: "key", key: "enter" });
          else send({ type: "click", button: "left" });
        }
        endGesture();
      } else last = center();
    }
    pad.addEventListener("pointerup", (e) => lift(e, false));
    pad.addEventListener("pointercancel", (e) => lift(e, true));
    pad.addEventListener("lostpointercapture", (e) => lift(e, true));
    addEventListener("blur", endGesture);
    pad.addEventListener("keydown", (e) => {
      const key = {
        ArrowLeft: "left",
        ArrowRight: "right",
        ArrowUp: "up",
        ArrowDown: "down",
        Enter: "enter",
      }[e.key];
      if (key && !e.target.closest("button")) {
        send({ type: "key", key });
        e.preventDefault();
      }
    });
    let lastWake = 0;
    document.addEventListener(
      "pointerdown",
      () => {
        if (!authenticated || !connected || Date.now() - lastWake < 1000)
          return;
        lastWake = Date.now();
        api("/api/wake", {}).catch(() => {});
      },
      true,
    );
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) {
        status();
        loadLights();
      } else endGesture();
    });
    status();
  }
  loadCatalog();
  setInterval(() => {
    if (!document.hidden) status();
  }, 3000);
})();
