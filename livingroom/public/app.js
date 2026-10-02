(() => {
  "use strict";
  const $ = (s) => document.querySelector(s),
    $$ = (s) => [...document.querySelectorAll(s)];
  const tv = document.body.dataset.view === "tv";
  const publicRemote = !tv && location.pathname.startsWith("/living-room/");
  const apiBase = publicRemote ? "/living-room" : "";
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const motion = (el, frames, duration = 360, delay = 0) => {
    if (!el || reducedMotion.matches) return null;
    return el.animate(frames, {
      duration,
      delay,
      easing: "cubic-bezier(.22,1,.36,1)",
      // A delayed motion holds its first frame while it waits. Without this
      // the element shows in place, vanishes, then rises.
      fill: delay > 0 ? "backwards" : "auto",
    });
  };
  const sceneNames = {
    auto: "Slow rotation",
    landscape: "Earth",
    futuristic: "Beyond",
    generative: "Flow",
    aurora: "Aurora",
    music: "Now playing",
    sky: "Outside",
  };
  function syncSegments() {
    for (const nav of $$(".segments")) {
      const items = [...nav.querySelectorAll("button")];
      nav.classList.toggle(
        "has-selection",
        items.some((b) => b.hasAttribute("aria-pressed")),
      );
      nav.style.setProperty("--segment-count", items.length);
      nav.style.setProperty(
        "--segment-index",
        Math.max(
          0,
          items.findIndex((b) => b.getAttribute("aria-pressed") === "true"),
        ),
      );
    }
  }
  // Pieces that fly between screens on their own during a segue (see the
  // view-transition-name rules in style.css, and the light rows below).
  // They must not also rise with the stagger, or they would move twice.
  const SHARED = tv
    ? ".room-plate .clock,.tv-page .small-clock,.watch-heading,.quick-room,.tv-page .page-heading,.light-card"
    : ".remote-header,.modes";
  // What rises into place, in order, when a screen arrives. Rows on the TV
  // (the groups on More services) come in as rows, tiles one by one.
  const STAGGER = tv
    ? ".room-plate > *,.watch-heading,[data-services=main] .service,.tv-page .page-heading,.service-groups > section,#light-status,.room-looks,.light-card,.refresh-key"
    : ".service,.light-card,.room-actions,.room-looks";
  // The rise has no end frame, so it ends on the element's own style. A
  // focused tile then lands lifted, instead of landing flat and popping up.
  const RISE = 14;
  function rise(elements, step = 30, duration = tv ? 420 : 340) {
    elements.slice(0, 24).forEach((el, i) => {
      const a = motion(
        el,
        // offset 0 makes this the first frame; a lone frame is the last.
        [{ offset: 0, opacity: 0, transform: `translateY(${RISE}px)` }],
        duration,
        Math.min(i, 8) * step,
      );
      if (a) a.id = "rise";
    });
  }
  function enterPanel(panel, direction = 1, photographed = false) {
    panel.getAnimations().forEach((a) => a.cancel());
    // A View Transition already slides the whole screen in. Without one,
    // the panel itself slides.
    if (!photographed)
      motion(
        panel,
        [
          {
            opacity: 0,
            transform: `translateY(12px) translateX(${direction * (tv ? 35 : 14)}px)`,
          },
          { opacity: 1, transform: "none" },
        ],
        tv ? 420 : 340,
      );
    rise(
      [...panel.querySelectorAll(STAGGER)].filter(
        (e) =>
          e.getClientRects().length &&
          !(photographed && (e.matches(SHARED) || e.querySelector(SHARED))),
      ),
    );
  }
  // Screen to screen. With the View Transitions API the browser photographs
  // the old screen, update() swaps the DOM, and style.css slides one into the
  // other. Without it, update() runs at once and the caller does the older
  // ghost-and-slide. A second press during a segue ends the first one at
  // once (the browser skips it), so a screen is never left half faded.
  const canSegue = typeof document.startViewTransition === "function";
  let segueRun = null;
  function segue(direction, update) {
    if (!canSegue || document.hidden) return false;
    const root = document.documentElement;
    root.dataset.segue = reducedMotion.matches
      ? "fade"
      : direction > 0
        ? "forward"
        : "back";
    let run;
    try {
      run = document.startViewTransition(() => update(true));
    } catch {
      delete root.dataset.segue;
      return false;
    }
    segueRun = run;
    const done = () => {
      if (segueRun !== run) return;
      segueRun = null;
      delete root.dataset.segue;
    };
    run.finished.then(done, done);
    // A skipped segue rejects `ready`. That is expected (a newer press won),
    // so it must not show up as an error on the TV's console.
    run.ready.catch(() => {});
    return true;
  }
  // While a segue plays, Chrome sends every click to the page's root, so a
  // tap would be lost. A press ends the segue at once (the new screen is
  // already in place underneath), and its click goes to what is under it.
  let pendingTap = null;
  document.addEventListener(
    "pointerdown",
    (e) => {
      if (!segueRun || e.target !== document.documentElement) return;
      const run = segueRun;
      pendingTap = {
        x: e.clientX,
        y: e.clientY,
        at: Date.now(),
        done: run.finished.catch(() => {}),
      };
      run.skipTransition();
    },
    true,
  );
  document.addEventListener(
    "click",
    (e) => {
      const tap = pendingTap;
      if (!tap || e.target !== document.documentElement) return;
      pendingTap = null;
      if (Date.now() - tap.at > 1000) return;
      e.stopImmediatePropagation();
      tap.done.then(() =>
        requestAnimationFrame(() => {
          const el = document
            .elementFromPoint(tap.x, tap.y)
            ?.closest("button,a,summary,label,select,textarea,input");
          if (!el || el.disabled) return;
          el.focus({ preventScroll: true });
          el.click();
        }),
      );
    },
    true,
  );
  function leavePanel(panel, direction) {
    if (reducedMotion.matches || !panel || !panel.getClientRects().length)
      return;
    // A short, inert visual snapshot lets outgoing content fade without
    // keeping a second interactive panel or duplicate DOM IDs alive.
    $$(".transition-ghost").forEach((e) => e.remove());
    const rect = panel.getBoundingClientRect(),
      clone = panel.cloneNode(true);
    for (const el of [clone, ...clone.querySelectorAll("*")]) {
      el.removeAttribute("id");
      for (const attr of [...el.attributes])
        if (attr.name.startsWith("data-") && attr.name !== "data-pad")
          el.removeAttribute(attr.name);
    }
    clone.classList.add("transition-ghost");
    clone.inert = true;
    clone.setAttribute("aria-hidden", "true");
    const parent = tv ? $("#tv-stage") : $(".remote-shell"),
      base = tv ? parent.getBoundingClientRect() : { left: 0, top: 0 },
      scale = tv ? base.width / 1920 : 1;
    Object.assign(clone.style, {
      position: tv ? "absolute" : "fixed",
      inset: "auto",
      left: (rect.left - base.left) / scale + "px",
      top: (rect.top - base.top) / scale + "px",
      width: rect.width / scale + "px",
      height: rect.height / scale + "px",
      margin: "0",
      zIndex: "4",
      pointerEvents: "none",
      overflow: "hidden",
    });
    parent.append(clone);
    clone.scrollTop = panel.scrollTop;
    const a = motion(
      clone,
      [
        { opacity: 1, transform: "none" },
        {
          opacity: 0,
          transform: `translateX(${-direction * 18}px) scale(.99)`,
        },
      ],
      200,
    );
    a.finished.catch(() => {}).finally(() => clone.remove());
  }
  // A short line of text that changed: the new words rise a few pixels and
  // fade in. Used for captions, values and status lines.
  function freshen(el, distance = 8, duration = 240) {
    if (!el || !el.getClientRects().length) return;
    el.getAnimations().forEach((a) => a.cancel());
    motion(
      el,
      [
        { opacity: 0, transform: `translateY(${distance}px)` },
        { opacity: 1, transform: "none" },
      ],
      duration,
    );
  }
  // Opening an app on the TV. The tile's picture grows from the tile to fill
  // the screen (tiles and the TV are both 16:9, so it only scales). The P3
  // then puts the app's tab in front. When Home brings this page back, the
  // picture shrinks back into its tile. If the app never takes the screen,
  // or any key reaches this page first, it shrinks back at once.
  const EASE = "cubic-bezier(.22,1,.36,1)";
  let launch = null;
  function tileFrame(tile) {
    const stage = $("#tv-stage").getBoundingClientRect(),
      r = tile.getBoundingClientRect(),
      s = stage.width / 1920,
      k = r.width / stage.width,
      radius = (tile.closest(".compact") ? 14 : 16) / k;
    return {
      transform: `translate(${(r.left - stage.left) / s}px, ${(r.top - stage.top) / s}px) scale(${k})`,
      clipPath: `inset(0 round ${radius}px)`,
    };
  }
  const giveBack = () =>
    setTimeout(() => {
      if (!document.hidden) endLaunch();
    }, 5000);
  function launchSegue(tile) {
    // The same tile pressed again while its picture is up: keep the picture
    // and wait again, rather than flash back to the tile and grow twice.
    if (launch?.tile === tile) {
      clearTimeout(launch.timer);
      launch.timer = giveBack();
      return;
    }
    endLaunch(true);
    if (!tile.getClientRects().length) return;
    const cover = document.createElement("div");
    cover.className = "launch-cover";
    cover.setAttribute("aria-hidden", "true");
    const picture = tile.querySelector("img");
    if (picture) cover.append(picture.cloneNode());
    $("#tv-stage").append(cover);
    const frames = reducedMotion.matches
      ? [{ opacity: 0 }, { opacity: 1 }]
      : [tileFrame(tile), { transform: "none", clipPath: "inset(0 round 0px)" }];
    cover.animate(frames, {
      duration: reducedMotion.matches ? 160 : 480,
      easing: EASE,
      fill: "backwards",
    });
    launch = { cover, tile, timer: giveBack() };
  }
  function endLaunch(instant = false) {
    const run = launch;
    if (!run) return;
    launch = null;
    clearTimeout(run.timer);
    const { cover, tile } = run;
    cover.getAnimations().forEach((a) => a.cancel());
    if (instant || document.hidden || !tile.getClientRects().length) {
      cover.remove();
      return;
    }
    const frames = reducedMotion.matches
      ? [{ opacity: 1 }, { opacity: 0 }]
      : [
          { transform: "none", clipPath: "inset(0 round 0px)", opacity: 1 },
          { ...tileFrame(tile), opacity: 1, offset: 0.85 },
          { ...tileFrame(tile), opacity: 0 },
        ];
    const a = cover.animate(frames, {
      duration: reducedMotion.matches ? 160 : 380,
      easing: EASE,
      fill: "forwards",
    });
    a.finished.catch(() => {}).finally(() => cover.remove());
  }
  let connected = false,
    authenticated = false,
    busy = false,
    queue = [],
    polling = false,
    lastTitle = "",
    tab = tv ? "apps" : "remote",
    focusedServiceId = "netflix";
  // On the TV the message is a toast: it rises in, stays four seconds (seven
  // for an error), then sinks away and empties. On the phone it is the
  // status line, which keeps its last words and only freshens when they change.
  let toastTimer = 0;
  const feedback = (text, error = false) => {
    const line = $("#feedback"),
      changed = line.textContent !== text;
    line.textContent = text;
    line.classList.toggle("error", error);
    if (tv) {
      clearTimeout(toastTimer);
      if (line.classList.contains("is-shown") && changed) freshen(line, 6, 200);
      line.classList.add("is-shown");
      toastTimer = setTimeout(
        () => {
          line.classList.remove("is-shown");
          toastTimer = setTimeout(() => {
            if (!line.classList.contains("is-shown")) line.textContent = "";
          }, 260);
        },
        error ? 7000 : 4000,
      );
      if (error) endLaunch();
    } else {
      if (changed) freshen(line, 6, 220);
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
      const arriving = $("#pair-panel").hidden;
      $("#pair-panel").hidden = false;
      if (arriving) enterPanel($("#pair-panel"));
      $("#controls").hidden = true;
      $("#controls").disabled = true;
      $("#unpair").hidden = true;
      $("#remote-title").textContent = "{ jarvis }";
      $("#alive-dot").classList.remove("alive");
    }
    $("#connection").textContent = "Pair your phone with the TV.";
  }
  async function api(path, body) {
    const r = await fetch(apiBase + path, {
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
      "[data-key],[data-action],[data-service],#sensitivity,#standby-control,#open-ambient,#ambient-delay,#tv-ambient,#shuffle-wallpapers",
    ))
      el.disabled = !connected;
    if (!tv) {
      const asking =
        $("[data-type-target=jarvis]").getAttribute("aria-pressed") === "true";
      for (const el of $$("#keyboard-form textarea,#keyboard-form button"))
        el.disabled = !connected && !asking;
      $("#touchpad").setAttribute("aria-disabled", String(!connected));
      $("#alive-dot").classList.toggle("alive", connected);
      renderSceneChoices();
      renderWallpaperGallery();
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
        const entering = $("#controls").hidden;
        // The pairing card slides away as the remote rises in behind it.
        if (entering) leavePanel($("#pair-panel"), 1);
        $("#pair-panel").hidden = true;
        $("#controls").hidden = false;
        $("#controls").disabled = false;
        $("#unpair").hidden = publicRemote;
        $("#remote-title").textContent = "Living room";
        // Light sync shows only on a P3 that has the helper (lightsync.mjs).
        $("#open-lightsync").hidden = !(s.features || []).includes("lightsync");
        if (entering) enterPanel($("#controls"));
        if (s.ambient) {
          $("#ambient-status").textContent = s.ambient.sleeping
            ? `${sceneNames[s.ambient.scene]} · on the TV`
            : s.ambient.idleMinutes
              ? `Starts after ${s.ambient.idleMinutes} idle minutes`
              : "Ready when you are";
          if (document.activeElement !== $("#ambient-delay"))
            $("#ambient-delay").value = s.ambient.idleMinutes;
          for (const b of $$("[data-scene]"))
            b.setAttribute(
              "aria-pressed",
              String(
                s.ambient.sleeping &&
                  b.dataset.scene ===
                    (s.ambient.rotating ? "auto" : s.ambient.scene),
              ),
            );
          for (const b of $$("[data-wallpaper]"))
            b.setAttribute(
              "aria-pressed",
              String(
                s.ambient.sleeping &&
                  b.dataset.wallpaper === s.ambient.wallpaper,
              ),
            );
        }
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
    for (const caption of $$("[data-focused-caption]")) {
      const name = b?.getAttribute("aria-label") || "";
      if (caption.textContent === name) continue;
      caption.textContent = name;
      if (tv) freshen(caption, 8, 220);
    }
    if (tv) placeRing(b);
  }
  // The TV's focus highlight: one ring per screen that glides from tile to
  // tile. It is placed from layout offsets (in the 1920 x 1080 stage), so the
  // stage's scale and the tiles' own lift do not throw it off.
  const rings = new Map();
  function offsetIn(el, host) {
    let x = 0,
      y = 0;
    for (let n = el; n && n !== host; n = n.offsetParent) {
      x += n.offsetLeft;
      y += n.offsetTop;
    }
    return { x, y };
  }
  function hideRings(except) {
    for (const [host, ring] of rings)
      if (host !== except) ring.classList.remove("is-on");
  }
  function placeRing(tile) {
    const host = tile?.closest("[data-panel]");
    hideRings(host);
    if (!host || host.hidden || !tile.offsetWidth) return;
    let ring = rings.get(host);
    if (!ring) {
      ring = document.createElement("i");
      ring.className = "focus-ring";
      ring.setAttribute("aria-hidden", "true");
      host.append(ring);
      rings.set(host, ring);
    }
    const { x, y } = offsetIn(tile, host),
      // A ring that was not showing appears in place; one that was showing
      // glides there.
      jump = !ring.classList.contains("is-on");
    ring.classList.toggle("no-glide", jump);
    ring.classList.toggle("is-compact", Boolean(tile.closest(".compact")));
    ring.style.width = tile.offsetWidth + 18 + "px";
    ring.style.height = tile.offsetHeight + 18 + "px";
    // The tile lifts 5 px and grows 2.5% when focused; the ring does too.
    const at = `translate(${x - 9}px, ${y - 14}px) scale(1.025)`;
    ring.style.transform = at;
    if (jump) {
      void ring.offsetWidth;
      ring.classList.remove("no-glide");
      followRise(ring, tile, host, x, y);
    }
    ring.classList.add("is-on");
  }
  // When a screen is still rising in, a ring that appears rides up with its
  // tile (or the tile's row), on the same clock, instead of waiting at the
  // end point while the tile is still below it.
  function followRise(ring, tile, host, x, y) {
    let lead = null;
    for (let n = tile; n && n !== host && !lead; n = n.parentElement)
      lead = n
        .getAnimations()
        .find((a) => a.id === "rise" && a.playState !== "finished");
    if (!lead || reducedMotion.matches) return;
    const timing = lead.effect.getTiming(),
      a = ring.animate(
        [
          {
            offset: 0,
            opacity: 0,
            transform: `translate(${x - 9}px, ${y - 14 + RISE}px) scale(1.025)`,
          },
        ],
        {
          duration: timing.duration,
          delay: timing.delay,
          easing: "cubic-bezier(.22,1,.36,1)",
          fill: "backwards",
        },
      );
    if (lead.startTime !== null) a.startTime = lead.startTime;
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
            if (tv && connected) launchSegue(b);
            send({ type: "launch", service: s.id });
          });
          container.append(b);
        }
      for (const el of $$("[data-count]"))
        el.textContent = services.filter(
          (s) => s.group === el.dataset.count,
        ).length;
      // The first time the tiles exist, the screen they belong to rises in.
      // This goes before the focus, so the ring can rise with its tile.
      const panel = tv && $(`[data-panel="${tab}"]`);
      if (panel && !panel.hidden) enterPanel(panel);
      focusService(focusedServiceId);
      browserReady();
      // The heading font can arrive after the first layout and move the
      // tiles a little, so the ring is placed again once it has.
      if (tv)
        document.fonts?.ready.then(() =>
          placeRing($(`[data-service="${focusedServiceId}"]`)),
        );
    } catch (e) {
      feedback(e.message, true);
    }
  }
  // Each switch gets a number. A segue's DOM step can run late (the browser
  // calls it after it photographs the old screen), so a step older than one
  // already shown does nothing, and the newest press always wins.
  let tabSeq = 0,
    tabShown = 0;
  function showPanel(mode, seq, previous, direction, photographed) {
    if (seq < tabShown) return;
    tabShown = seq;
    const panel = $(`[data-panel="${mode}"]`);
    for (const b of $$("[data-mode]"))
      b.setAttribute("aria-pressed", String(b.dataset.mode === mode));
    for (const p of $$("[data-panel]")) p.hidden = p.dataset.panel !== mode;
    if (tv) hideRings(panel);
    syncSegments();
    if (previous !== mode && direction) enterPanel(panel, direction, photographed);
    if (tv) {
      const b = panel.querySelector("[data-service]");
      if (b) b.focus();
      else panel.querySelector("button")?.focus();
    }
  }
  function changeTab(mode, { instant = false } = {}) {
    const previous = tab,
      panel = $(`[data-panel="${mode}"]`);
    if (!panel) return;
    const order = tv
        ? ["apps", "more", "livingroom"]
        : ["remote", "apps", "livingroom"],
      direction = Math.sign(order.indexOf(mode) - order.indexOf(previous)) || 1,
      seq = ++tabSeq;
    tab = mode;
    if (previous === mode || instant)
      showPanel(mode, seq, previous, instant ? 0 : direction, false);
    else if (
      !segue(direction, (photographed) =>
        showPanel(mode, seq, previous, direction, photographed),
      )
    ) {
      leavePanel($(`[data-panel="${previous}"]`), direction);
      showPanel(mode, seq, previous, direction, false);
    }
    loadLights();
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
    b.addEventListener("click", () =>
      setLight({
        name: l.name,
        on: !lights.find((item) => item.name === l.name)?.on,
      }),
    );
    return b;
  }
  function renderLights() {
    const list = $("#light-list");
    if (
      list.contains(document.activeElement) &&
      document.activeElement.matches("input")
    )
      return;
    const signature = JSON.stringify(
      lights.map((l) => [l.name, l.supports || []]),
    );
    if (list.dataset.signature === signature) {
      for (const l of lights) {
        const card = [...list.children].find(
          (el) => el.dataset.light === l.name,
        );
        for (const b of $$("[data-light-power]"))
          if (b.dataset.lightPower === l.name) {
            b.setAttribute("aria-pressed", String(Boolean(l.on)));
            b.setAttribute(
              "aria-label",
              (l.on ? "Turn off " : "Turn on ") + l.name,
            );
            const value = b.querySelector(".light-value");
            if (value && value.textContent !== lightValue(l)) {
              value.textContent = lightValue(l);
              freshen(value, 6, 220);
            }
          }
        card.style.setProperty(
          "--light-color",
          "#" + (/^[0-9a-f]{6}$/i.test(l.color) ? l.color : "ffa757"),
        );
        card.style.setProperty(
          "--glow",
          l.on ? String(((l.brightness ?? 100) / 100) * 0.35) : "0",
        );
        if (!tv)
          card.querySelector(".light-heading small").textContent =
            lightValue(l);
        const dim = (l.supports || []).some((s) => /brightness/i.test(s)),
          big = card.querySelector(".light-big"),
          shown =
            l.reachable === false
              ? "—"
              : dim
                ? String(l.on ? (l.brightness ?? "—") : 0)
                : l.on
                  ? "On"
                  : "Off";
        // The big number rolls up when the light really changed.
        if (big.firstChild.textContent !== shown) {
          big.firstChild.textContent = shown;
          freshen(big, 12, 260);
        }
        const range = card.querySelector("input[type=range]");
        if (range) {
          range.value = l.brightness ?? 60;
          range.style.setProperty("--level", range.value + "%");
        }
        for (const b of card.querySelectorAll(".swatch"))
          b.setAttribute(
            "aria-pressed",
            String(l.color?.toLowerCase() === b.dataset.color),
          );
      }
      return;
    }
    list.dataset.signature = signature;
    list.replaceChildren();
    if (tv) $("#quick-lights").replaceChildren();
    lights.forEach((l, i) => {
      // On the TV, a light's row on Home and its card on the room page share
      // a name, so the segue opens the row into the card and back.
      const shared = tv && !reducedMotion.matches ? `light-${i}` : "";
      if (tv) {
        const row = powerButton(l, true);
        if (shared) {
          row.style.viewTransitionName = shared;
          row.style.viewTransitionClass = "light";
        }
        $("#quick-lights").append(row);
      }
      const card = document.createElement("article");
      card.className = "light-card";
      card.dataset.light = l.name;
      if (shared) {
        card.style.viewTransitionName = shared;
        card.style.viewTransitionClass = "light";
      }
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
          b.dataset.color = hex;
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
    });
    // Cards and rows that arrive after their screen did rise in one by one.
    if (!segueRun || !tv) {
      rise([...list.children].filter((e) => e.getClientRects().length), 40);
      if (tv)
        rise(
          [...$("#quick-lights").children].filter((e) => e.getClientRects().length),
          30,
        );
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
      if (tv) updateSaverData();
      loadLooks(r.scene);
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
  let roomLooks;
  async function loadLooks(scene) {
    const row = $("#room-looks");
    if (!row) return;
    try {
      roomLooks ??= (await api("/api/looks")).looks;
      if (!Array.isArray(roomLooks) || !roomLooks.length) return;
      const building = !row.children.length;
      if (building)
        for (const look of roomLooks) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "key";
          button.dataset.look = look.name;
          button.textContent = look.label;
          button.title = look.desc || look.label;
          button.addEventListener("click", async () => {
            row.querySelectorAll("button").forEach((b) => (b.disabled = true));
            try {
              const result = await api("/api/looks/apply", { name: look.name });
              feedback(result.message);
            } catch (error) {
              feedback(error.message, true);
            } finally {
              row
                .querySelectorAll("button")
                .forEach((b) => (b.disabled = false));
              loadLights();
            }
          });
          row.append(button);
        }
      row.hidden = false;
      if (building && !segueRun) rise([...row.children], 25, 300);
      row
        .querySelectorAll("button")
        .forEach((b) =>
          b.setAttribute("aria-pressed", String(b.dataset.look === scene)),
        );
    } catch {
      /* Individual lights remain available if room looks are missing. */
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
  let renderWallpaperGallery = () => {};
  async function loadAmbient() {
    if (!authenticated || ambientLoading) return;
    ambientLoading = true;
    try {
      const data = await api("/api/ambient");
      ambient = data;
      if (tv) loadStoryPhotos();
      if (tv) {
        renderWeather();
        updateSaverData();
      } else {
        renderSceneChoices();
        renderWallpaperGallery();
      }
    } catch {
      /* The clock and local savers always remain available. */
    } finally {
      ambientLoading = false;
    }
  }
  // Each headline's picture comes on its own, one at a time, because the
  // link to the Mini carries at most 32 KB per answer. Kept by title.
  const storyPhotos = new Map();
  let loadingPhotos = false;
  async function loadStoryPhotos() {
    if (loadingPhotos) return;
    loadingPhotos = true;
    try {
      const list = ambient.headlines || [];
      for (let i = 0; i < list.length; i++) {
        if (storyPhotos.has(list[i].title)) continue;
        try {
          const r = await api("/api/ambient/photo?i=" + i);
          if (r.title) storyPhotos.set(r.title, r.src);
        } catch {
          break;
        }
      }
      while (storyPhotos.size > 20)
        storyPhotos.delete(storyPhotos.keys().next().value);
      updateSaverData();
    } finally {
      loadingPhotos = false;
    }
  }
  function renderSceneChoices() {
    if (!tv)
      $("#wallpaper-count").textContent =
        wallpaperPool("bing").length +
        " Bing photos · " +
        wallpaperPool("wallhaven").length +
        " art wallpapers";
    for (const b of $$("[data-scene]")) {
      const kind = b.dataset.scene,
        preview = b.querySelector(".scene-preview"),
        hint = b.querySelector("small");
      let src = null,
        ready = ["auto", "generative", "aurora"].includes(kind);
      if (["landscape", "futuristic"].includes(kind)) {
        const host = kind === "landscape" ? "www.bing.com" : "w.wallhaven.cc";
        src = (ambient.wallpapers || [])
          .map((w) => safeImage(w.src, [host]))
          .find(Boolean);
        ready = Boolean(src);
        hint.textContent = ready
          ? kind === "landscape"
            ? "Slow-moving landscapes"
            : "Art from other worlds"
          : "Artwork unavailable";
      } else if (kind === "sky") {
        ready = Boolean(ambient.weather);
        hint.textContent = ready
          ? ambient.weather.temp + "° · " + ambient.weather.sky
          : "Forecast unavailable";
      } else if (kind === "music") {
        src =
          ambient.music?.playing && safeImage(ambient.music.art, ["i.scdn.co"]);
        ready = Boolean(src);
        hint.textContent = ready
          ? ambient.music.track
          : "Play Spotify to enable";
      }
      if (src) preview.style.backgroundImage = `url("${src}")`;
      else preview.style.removeProperty("background-image");
      b.disabled = !connected || !ready;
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
      const temperature = $("[data-temperature]"),
        degrees = w ? w.temp + "°" : "—";
      if (temperature.textContent !== degrees) {
        temperature.textContent = degrees;
        freshen(temperature, 12, 320);
      }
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
  const wallpaperPool = (source) =>
    (ambient.wallpapers || []).filter(
      (w) =>
        w.from === source &&
        safeImage(w.src, [
          source === "bing" ? "www.bing.com" : "w.wallhaven.cc",
        ]),
    );
  function canSelectWallpaper(scene, id) {
    return (
      ["landscape", "futuristic"].includes(scene) &&
      wallpaperPool(scene === "landscape" ? "bing" : "wallhaven").some(
        (w) => w.id === id,
      )
    );
  }
  function wallpaperThumbnail(row) {
    const url = new URL(row.src);
    if (row.from === "bing" && url.pathname === "/th") {
      for (const [key, value] of Object.entries({ w: "480", h: "270", c: "7" }))
        url.searchParams.set(key, value);
      return url.href;
    }
    const match =
      row.from === "wallhaven" &&
      url.pathname.match(/\/wallhaven-([a-z0-9]{6})\.(?:jpg|png)$/i);
    return match
      ? `https://th.wallhaven.cc/small/${match[1].slice(0, 2)}/${match[1]}.jpg`
      : row.src;
  }
  // The screensaver is tvos/standby.js, shared with the bedroom: a moving
  // scene with small cards on top. This page decides when it starts and
  // stops and hands it the room. The phone still picks scenes by their old
  // names: each keeps its scene up, and Now Playing is a card on every one.
  const SCENE_VIEWS = {
    landscape: { scene: "photos", source: "bing" },
    futuristic: { scene: "photos", source: "wallhaven" },
    generative: { scene: "flow" },
    aurora: { scene: "aurora" },
    sky: { scene: "sky" },
    music: {},
  };
  const musicArt = () =>
    ambient.music?.playing && safeImage(ambient.music.art, ["i.scdn.co"]);
  function updateSaverData() {
    if (!saver) return;
    const pick = SCENE_VIEWS[activeSaver];
    const pool = pick?.source
      ? wallpaperPool(pick.source)
      : [...wallpaperPool("bing"), ...wallpaperPool("wallhaven")];
    saver.update({
      room: "Living room",
      weather: ambient.weather,
      music: musicArt() ? ambient.music : null,
      photos: pool.map((w) => ({ src: w.src, title: w.title, credit: w.credit })),
      headlines: (ambient.headlines || []).map((h) =>
        storyPhotos.get(h.title) ? { ...h, photo: storyPhotos.get(h.title) } : h,
      ),
      lights: lights
        .filter((l) => l.reachable !== false)
        .map((l) => ({
          key: l.name,
          name: shortName(l.name),
          on: Boolean(l.on),
          brightness: l.brightness,
          dimmable: (l.supports || []).some((x) => /brightness/i.test(x)),
          color: "#" + (/^[0-9a-f]{6}$/i.test(l.color) ? l.color : "ffa757"),
        })),
    });
  }
  function availableSavers() {
    const savers = ["generative", "aurora"];
    if (ambient.weather) savers.push("sky");
    if (wallpaperPool("bing").length) savers.unshift("landscape");
    if (wallpaperPool("wallhaven").length) savers.splice(1, 0, "futuristic");
    if (musicArt()) savers.push("music");
    return savers;
  }
  let activeSaver = "auto",
    lastActivity = Date.now(),
    waking = false,
    wakeTimer = 0,
    idleMinutes = 5,
    saver = null;
  let selectedWallpaper = null;
  const sleeping = () => Boolean(saver?.showing);
  if (tv) {
    try {
      const saved = Number(localStorage.getItem("jarvis-ambient-idle") ?? 5);
      if ([0, 2, 5, 10, 15].includes(saved)) idleMinutes = saved;
    } catch {}
  }
  function configureAmbient(value) {
    if (![0, 2, 5, 10, 15].includes(value)) return false;
    idleMinutes = value;
    lastActivity = Date.now();
    try {
      localStorage.setItem("jarvis-ambient-idle", value);
    } catch {}
    return true;
  }
  function sleepStage(pick = "auto", cycle, wallpaper) {
    if (!tv || !saver || (pick !== "auto" && !availableSavers().includes(pick)))
      return false;
    if (wallpaper && !canSelectWallpaper(pick, wallpaper)) return false;
    selectedWallpaper = wallpaper || null;
    clearTimeout(wakeTimer);
    waking = false;
    activeSaver = pick;
    updateSaverData();
    const scene = SCENE_VIEWS[pick] || {};
    const photo = wallpaper
      ? (ambient.wallpapers || []).find((w) => w.id === wallpaper)?.src
      : undefined;
    saver.show({ scene: scene.scene, photo });
    loadAmbient();
    return true;
  }
  function wakeStage() {
    lastActivity = Date.now();
    if (!tv || !sleeping()) return false;
    if (waking) return true;
    waking = true;
    saver.hide();
    // The screensaver covers the switch, so it happens at once; the screen
    // rises in as the screensaver fades.
    changeTab("apps", { instant: true });
    wakeTimer = setTimeout(
      () => {
        waking = false;
        lastActivity = Date.now();
        enterPanel($('[data-panel="apps"]'));
      },
      reducedMotion.matches ? 0 : 650,
    );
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

  if (tv) {
    window.jarvisStage = {
      wake: wakeStage,
      sleep: sleepStage,
      canSelect: canSelectWallpaper,
      configure: configureAmbient,
      status: () => ({
        sleeping: sleeping() && !waking,
        scene: activeSaver,
        view: saver?.scene || null,
        rotating: activeSaver === "auto",
        idleMinutes,
        available: availableSavers(),
        wallpaper: selectedWallpaper,
      }),
    };
    saver =
      window.JarvisStandby?.mount({
        onWake: wakeStage,
        onToggleLight(name) {
          const l = lights.find((item) => item.name === name);
          if (l) setLight({ name, on: !l.on });
        },
      }) || null;
    $("#tv-ambient").addEventListener("click", () => sleepStage());
    const fit = () => {
      $("#tv-stage").style.setProperty(
        "--stage-scale",
        Math.min(innerWidth / 1920, innerHeight / 1080),
      );
      document.documentElement.style.setProperty(
        "--ambient-scale",
        Math.min(innerWidth / 1920, innerHeight / 1080),
      );
    };
    fit();
    addEventListener("resize", fit);
    for (const el of $$(".stars"))
      stars(el, 24);
    tickClock();
    renderWeather();
    setInterval(tickClock, 15000);
    setInterval(() => {
      if (!document.hidden) loadAmbient();
    }, 60000);
    setInterval(() => {
      if (!document.hidden && document.hasFocus()) {
        if (
          !sleeping() &&
          idleMinutes > 0 &&
          Date.now() - lastActivity >= idleMinutes * 60000
        )
          sleepStage();
      }
    }, 1000);
    document.addEventListener("visibilitychange", () => {
      document.body.classList.toggle("motion-paused", document.hidden);
      if (document.hidden) return;
      lastActivity = Date.now();
      // Back from an app: its picture shrinks into the tile it came from.
      // Back without one (an app the phone opened): the screen settles in.
      if (launch) endLaunch();
      else if (!sleeping())
        motion(
          $(`[data-panel="${tab}"]`),
          [
            { opacity: 0, transform: "scale(1.015)" },
            { opacity: 1, transform: "none" },
          ],
          380,
        );
    });
    for (const name of ["pointerdown", "keydown", "wheel"])
      document.addEventListener(
        name,
        (e) => {
          lastActivity = Date.now();
          // A press that reaches this page means the app never took the
          // screen, so its opening picture gives the screen back.
          // A second press on the same tile opens it again, so its picture
          // stays up rather than shrinking under the new one.
          const again =
            launch &&
            e.target?.closest?.("[data-service]") === launch.tile &&
            (name === "pointerdown" || e.key === "Enter" || e.key === " ");
          if (launch && !document.hidden && !again) endLaunch();
          // Left and right switch the screensaver's views, up and down
          // flip its card. Any other press wakes the TV, and only wakes it.
          const dir = {
            ArrowLeft: "left",
            ArrowRight: "right",
            ArrowUp: "up",
            ArrowDown: "down",
          }[e.key];
          if (name === "keydown" && sleeping() && !waking && dir && saver.key(dir)) {
            e.preventDefault();
            e.stopImmediatePropagation();
            return;
          }
          if (wakeStage()) {
            e.preventDefault();
            e.stopImmediatePropagation();
          }
        },
        true,
      );
    let idlePointer = null;
    document.addEventListener("pointermove", (e) => {
      const point = { x: e.clientX, y: e.clientY };
      if (
        !idlePointer ||
        Math.hypot(point.x - idlePointer.x, point.y - idlePointer.y) >= 4
      ) {
        lastActivity = Date.now();
        idlePointer = point;
      }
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
    if (publicRemote) {
      $("#room-navigation").hidden = false;
      $("#room-select").addEventListener("change", (e) => {
        if (e.target.value === "bedroom") location.assign("/remote");
      });
    }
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
    let wallpaperSource = "bing";
    renderWallpaperGallery = function () {
      const gallery = $("#wallpaper-gallery"),
        pool = wallpaperPool(wallpaperSource).filter((w) =>
          /^[a-f0-9]{16}$/.test(w.id || ""),
        );
      const signature = JSON.stringify(pool);
      $("#gallery-count").textContent = pool.length
        ? `${pool.length} ${wallpaperSource === "bing" ? "Bing photographs" : "art wallpapers"}`
        : "No wallpapers available. Try again in a moment.";
      $("#shuffle-wallpapers").disabled = !connected || !pool.length;
      if (gallery.dataset.signature === signature) {
        for (const b of gallery.querySelectorAll("button"))
          b.disabled = !connected;
        return;
      }
      gallery.dataset.signature = signature;
      gallery.replaceChildren();
      for (const row of pool) {
        const button = document.createElement("button"),
          image = document.createElement("img"),
          title = document.createElement("span"),
          credit = document.createElement("small");
        button.type = "button";
        button.className = "wallpaper-choice";
        button.dataset.wallpaper = row.id;
        button.setAttribute("aria-pressed", "false");
        button.disabled = !connected;
        image.src = wallpaperThumbnail(row);
        image.addEventListener(
          "error",
          () => {
            if (image.getAttribute("src") !== row.src) image.src = row.src;
          },
          { once: true },
        );
        image.alt = "";
        image.loading = "lazy";
        image.decoding = "async";
        title.textContent =
          row.title ||
          (row.from === "bing" ? "Bing landscape" : "Curated artwork");
        credit.textContent =
          row.credit ||
          (row.from === "bing" ? "Bing photography" : "Wallhaven");
        button.append(image, title, credit);
        button.addEventListener("click", async () => {
          $("#wallpaper-feedback").textContent =
            "Selecting " + title.textContent + "…";
          try {
            const result = await ordered("/api/actions", {
              actions: [
                {
                  type: "standby",
                  scene: row.from === "bing" ? "landscape" : "futuristic",
                  wallpaper: row.id,
                },
              ],
            });
            $("#wallpaper-feedback").textContent = result.message;
            await status();
          } catch (e) {
            $("#wallpaper-feedback").textContent = e.message;
          }
        });
        gallery.append(button);
      }
      motion(
        gallery,
        [
          { opacity: 0, transform: "translateY(10px)" },
          { opacity: 1, transform: "none" },
        ],
        380,
      );
    };
    const code = $("#pair-code");
    function drawCode() {
      const value = code.value.replace(/\D/g, "").slice(0, 6);
      code.value = value;
      $$(".code-boxes span").forEach((el, i) => {
        const digit = value[i] || "";
        if (digit && el.textContent !== digit)
          motion(
            el,
            [{ transform: "scale(.9)", opacity: 0.4 }, { transform: "none", opacity: 1 }],
            180,
          );
        el.textContent = digit;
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
        // A wrong code shakes the boxes once, like a refused password.
        motion(
          $(".code-boxes"),
          [
            { transform: "none" },
            { transform: "translateX(-8px)", offset: 0.2 },
            { transform: "translateX(7px)", offset: 0.45 },
            { transform: "translateX(-4px)", offset: 0.7 },
            { transform: "none" },
          ],
          320,
        );
        freshen($("#pair-error"), 6, 200);
      } finally {
        b.disabled = false;
      }
    });
    const closingSheets = new WeakSet();
    function openSheet(d) {
      if (d.open) return;
      d.getAnimations().forEach((a) => a.cancel());
      d.showModal();
      motion(
        d,
        [
          { opacity: 0, transform: "translateY(48px) scale(.98)" },
          { opacity: 1, transform: "none" },
        ],
        480,
      );
    }
    function closeSheet(d) {
      if (!d.open || closingSheets.has(d)) return;
      closingSheets.add(d);
      d.getAnimations().forEach((a) => a.cancel());
      const a = motion(
        d,
        [
          { opacity: 1, transform: "none" },
          { opacity: 0, transform: "translateY(32px) scale(.985)" },
        ],
        230,
      );
      const finish = () => {
        d.close();
        closingSheets.delete(d);
      };
      if (a) a.finished.catch(() => {}).then(finish);
      else finish();
    }
    $("#device-settings").addEventListener("click", () =>
      openSheet($("#settings-sheet")),
    );
    $$("[data-close]").forEach((b) =>
      b.addEventListener("click", () => closeSheet($("#" + b.dataset.close))),
    );
    for (const d of $$("dialog")) {
      d.addEventListener("cancel", (e) => {
        e.preventDefault();
        closeSheet(d);
      });
      d.addEventListener("click", (e) => {
        if (e.target === d) {
          const r = d.getBoundingClientRect();
          if (
            e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom
          )
            closeSheet(d);
        }
      });
    }
    $("#reconnect").addEventListener("click", async () => {
      await status();
      loadLights();
      closeSheet($("#settings-sheet"));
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
      // The settings sheet sinks while the ambient sheet rises over it.
      closeSheet($("#settings-sheet"));
      openAmbient();
    });
    function openAmbient() {
      renderSceneChoices();
      openSheet($("#ambient-sheet"));
      loadAmbient();
      status();
    }
    $("#open-ambient").addEventListener("click", openAmbient);
    $("#open-wallpapers").addEventListener("click", () => {
      closeSheet($("#ambient-sheet"));
      renderWallpaperGallery();
      openSheet($("#wallpaper-sheet"));
      loadAmbient();
    });
    $$("[data-wallpaper-source]").forEach((b) =>
      b.addEventListener("click", () => {
        wallpaperSource = b.dataset.wallpaperSource;
        for (const item of $$("[data-wallpaper-source]"))
          item.setAttribute("aria-pressed", String(item === b));
        syncSegments();
        renderWallpaperGallery();
      }),
    );
    $("#shuffle-wallpapers").addEventListener("click", async () => {
      try {
        const result = await ordered("/api/actions", {
          actions: [
            {
              type: "standby",
              scene: wallpaperSource === "bing" ? "landscape" : "futuristic",
            },
          ],
        });
        $("#wallpaper-feedback").textContent = result.message;
        await status();
      } catch (e) {
        $("#wallpaper-feedback").textContent = e.message;
      }
    });
    $$("[data-scene]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          const r = await ordered("/api/actions", {
            actions: [{ type: "standby", scene: b.dataset.scene }],
          });
          $("#ambient-feedback").textContent = r.message;
          await status();
        } catch (e) {
          $("#ambient-feedback").textContent = e.message;
        }
      }),
    );
    $("#ambient-delay").addEventListener("change", async (e) => {
      const control = e.target;
      control.disabled = true;
      try {
        const r = await ordered("/api/actions", {
          actions: [
            { type: "ambient_settings", idleMinutes: Number(control.value) },
          ],
        });
        $("#ambient-feedback").textContent = r.message;
      } catch (err) {
        $("#ambient-feedback").textContent = err.message;
      } finally {
        await status();
        control.disabled = !connected;
      }
    });
    for (const details of $$(".apps-panel details")) {
      let a = null;
      details.querySelector("summary").addEventListener("click", (e) => {
        e.preventDefault();
        const from = details.getBoundingClientRect().height,
          expanding = !details.open || details.dataset.closing === "true";
        a?.cancel();
        details.dataset.closing = String(!expanding);
        details.open = true;
        const to = expanding
          ? details.getBoundingClientRect().height
          : details.querySelector("summary").getBoundingClientRect().height;
        details.style.overflow = "hidden";
        a = motion(
          details,
          [{ height: from + "px" }, { height: to + "px" }],
          360,
        );
        const current = a;
        const finish = () => {
          if (a !== current) return;
          details.open = expanding;
          details.style.removeProperty("overflow");
          delete details.dataset.closing;
          a = null;
        };
        if (a) a.finished.then(finish).catch(() => {});
        else finish();
      });
    }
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
      openSheet($("#typing-sheet"));
      $("#keyboard-text").focus();
    }
    $("#open-typing").addEventListener("click", openTyping);
    function updateTarget() {
      for (const b of $$("[data-type-target]"))
        b.setAttribute(
          "aria-pressed",
          String(b.dataset.typeTarget === typeTarget),
        );
      syncSegments();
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
    const wheel = $("#scroll-wheel"),
      thumb = $("#wheel-thumb");
    let wheelPointer = null,
      wheelY = 0,
      wheelOffset = 0;
    function endWheel(e) {
      if (e && e.pointerId !== wheelPointer) return;
      wheelPointer = null;
      wheelOffset = 0;
      wheel.classList.remove("scrolling");
      thumb.style.setProperty("--wheel-offset", "0px");
    }
    wheel.addEventListener("pointerdown", (e) => {
      if (!connected || wheelPointer !== null) return;
      e.preventDefault();
      e.stopPropagation();
      endGesture();
      wheelPointer = e.pointerId;
      wheelY = e.clientY;
      wheel.classList.add("scrolling");
      try {
        wheel.setPointerCapture(e.pointerId);
      } catch {}
    });
    wheel.addEventListener("pointermove", (e) => {
      if (e.pointerId !== wheelPointer) return;
      e.preventDefault();
      e.stopPropagation();
      const delta = e.clientY - wheelY;
      wheelY = e.clientY;
      wheelOffset = Math.max(-30, Math.min(30, wheelOffset + delta * 0.4));
      thumb.style.setProperty("--wheel-offset", wheelOffset + "px");
      if (delta)
        send({
          type: "scroll",
          dx: 0,
          dy: Math.max(-2000, Math.min(2000, delta * 5)),
        });
    });
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"])
      wheel.addEventListener(type, endWheel);
    wheel.addEventListener("keydown", (e) => {
      const delta = {
        ArrowDown: 120,
        ArrowUp: -120,
        PageDown: 500,
        PageUp: -500,
      }[e.key];
      if (delta) {
        e.preventDefault();
        e.stopPropagation();
        send({ type: "scroll", dx: 0, dy: delta });
      }
    });
    pad.addEventListener(
      "wheel",
      (e) => {
        if (!connected) return;
        e.preventDefault();
        const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
        send({
          type: "scroll",
          dx: Math.max(-2000, Math.min(2000, e.deltaX * unit)),
          dy: Math.max(-2000, Math.min(2000, e.deltaY * unit)),
        });
      },
      { passive: false },
    );
    addEventListener("blur", () => endWheel());
    $$("[data-pad-mode]").forEach((b) =>
      b.addEventListener("click", () => {
        endGesture();
        endWheel();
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
            ? "Scroll on the right · hold for right click"
            : "Hold and keep swiping to repeat";
        pad.setAttribute(
          "aria-label",
          padMode === "pointer"
            ? "Pointer: slide to move, tap to click, two fingers to scroll, hold to right click"
            : "Arrows: swipe to move, tap to select",
        );
        syncSegments();
        motion(
          $(".pad-hint"),
          [
            { opacity: 0, transform: "translateY(8px)" },
            { opacity: 1, transform: "none" },
          ],
          300,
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
      if (
        e.target.closest("button,#scroll-wheel") ||
        !connected ||
        wheelPointer !== null
      )
        return;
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
            freshen($("#pad-direction"), 4, 160);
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
      if (key && !e.target.closest("button,#scroll-wheel")) {
        send({ type: "key", key });
        e.preventDefault();
      }
    });
    let lastWake = 0;
    document.addEventListener(
      "pointerdown",
      (e) => {
        if (!authenticated || !connected || Date.now() - lastWake < 1000)
          return;
        if (
          e.target.closest(
            "#open-ambient,#standby-control,#ambient-sheet,#wallpaper-sheet",
          )
        )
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
      } else {
        endGesture();
        endWheel();
      }
    });
    status();
  }
  syncSegments();
  // Brief tactile feedback across control surfaces, without delaying actions.
  document.addEventListener("pointerdown", (e) => {
    const button = e.target.closest("button");
    if (button && !button.disabled)
      motion(
        button,
        [{ scale: "1" }, { scale: ".965", offset: 0.3 }, { scale: "1" }],
        320,
      );
  });
  reducedMotion.addEventListener("change", () => {
    if (reducedMotion.matches)
      document.getAnimations().forEach((a) => a.cancel());
  });
  // Decorative loops (the breathing glow, the turning orb, the stars) run
  // only while someone uses the screen. After 20 quiet seconds the body
  // gets .settled and style.css pauses them, so an idle screen, or Home
  // under the screensaver, costs the compositor nothing.
  let settleTimer = 0,
    lastStir = 0;
  function stir() {
    const now = Date.now();
    if (now - lastStir < 500) return;
    lastStir = now;
    document.body.classList.remove("settled");
    clearTimeout(settleTimer);
    settleTimer = setTimeout(
      () => document.body.classList.add("settled"),
      20000,
    );
  }
  for (const name of ["pointerdown", "pointermove", "keydown", "wheel"])
    document.addEventListener(name, stir, { capture: true, passive: true });
  stir();
  loadCatalog();
  setInterval(() => {
    if (!document.hidden) status();
  }, 3000);
})();
