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
    smiski: "Smiski",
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
    ? ".home-clock,.tv-page .small-clock,.room-chip,.more-tile,.tv-page .page-heading,.light-chip,.light-card"
    : ".remote-header,.modes";
  // What rises into place, in order, when a screen arrives. Rows on the TV
  // (the groups on More services) come in as rows, tiles one by one.
  const STAGGER = tv
    ? ".home-time,.home-chips .chip,.focus-row,[data-services=main] > button,.pair-line,.tv-page .page-heading,.service-groups > section,#light-status,.room-looks,.light-card,.refresh-key"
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
      radius = (tile.closest(".compact,.app-row") ? 14 : 16) / k;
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
    // Pointer moves wait 30 ms to be joined into one; anything else goes now.
    if (!busy) setTimeout(flush, ["move", "scroll"].includes(action.type) ? 30 : 0);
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
    // The tiles cannot hold the focus while the P3 browser is away. Once
    // they can, Home's focused tile takes the real focus back.
    if (tv && tab === "apps" && document.activeElement === document.body)
      tileFor(focusedServiceId)?.focus({ preventScroll: true });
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
  // "more" stands for the More services tile at the end of the TV's app row.
  // rowFocusId is the last place in that row, so Home lands back on it.
  let rowFocusId = "netflix";
  const tileFor = (id) =>
    id === "more" ? $(".more-tile") : $(`[data-service="${id}"]`);
  function focusService(id) {
    focusedServiceId = id;
    const b = tileFor(id);
    for (const t of $$("[data-service],.more-tile"))
      t.classList.toggle("is-focused", t === b);
    if (b?.closest(".app-row")) rowFocusId = id;
    for (const caption of $$("[data-focused-caption]")) {
      const name = b?.getAttribute("aria-label") || "";
      if (caption.textContent === name) continue;
      caption.textContent = name;
      if (tv) freshen(caption, 8, 220);
    }
    if (tv) {
      scrollRow(b);
      placeRing(b);
    }
  }
  // The home row slides so the focused tile stays near the third place.
  // One step is a 256 px tile plus a 24 px gap. The track starts 96 px in,
  // and the last tile stops short of the right edge.
  // The theme's layout may change the tile's size and the row's length
  // (tvos/skins.js, row).
  const ROW_STEP = 280;
  function scrollRow(tile) {
    const track = tile?.closest(".app-track");
    if (!track) return;
    const r = window.JarvisSkins?.row?.() || { step: ROW_STEP, view: 1728, w: 256, lead: 2 };
    const items = [...track.children].filter((e) => e.matches("button")),
      i = items.indexOf(tile),
      max = Math.max(0, items.length * r.step - (r.step - r.w) - r.view + 48),
      shift = Math.min(Math.max((i - r.lead) * r.step, 0), max);
    track.style.transform = `translateX(${-shift}px)`;
  }
  // The TV's focus highlight: one ring per screen that glides from tile to
  // tile. It is placed from layout offsets (in the 1920 x 1080 stage), so the
  // stage's scale and the tiles' own lift do not throw it off. On Home the
  // ring lives inside the sliding row, so it slides with the tiles.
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
      if (!except || !except.contains(host)) ring.classList.remove("is-on");
  }
  // Where the ring sits around a tile. A tile on the home row grows 8% in
  // place, with the ring 7 px outside it. Other tiles lift 5 px and grow
  // 2.5%, with the ring 9 px outside.
  function ringPlace(tile, host, rise = 0) {
    const { x, y } = offsetIn(tile, host);
    return tile.closest(".app-row")
      ? {
          pad: 14,
          at: `translate(${x - 7}px, ${y - 7 + rise}px) scale(1.08)`,
        }
      : {
          pad: 18,
          at: `translate(${x - 9}px, ${y - 14 + rise}px) scale(1.025)`,
        };
  }
  function placeRing(tile) {
    const panel = tile?.closest("[data-panel]"),
      host = tile?.closest("[data-ring-host]") || panel;
    hideRings(host);
    if (!host || panel.hidden || !tile.offsetWidth) return;
    let ring = rings.get(host);
    if (!ring) {
      ring = document.createElement("i");
      ring.className = "focus-ring";
      ring.setAttribute("aria-hidden", "true");
      host.append(ring);
      rings.set(host, ring);
    }
    const { pad, at } = ringPlace(tile, host),
      // A ring that was not showing appears in place; one that was showing
      // glides there.
      jump = !ring.classList.contains("is-on");
    ring.classList.toggle("no-glide", jump);
    ring.classList.toggle("is-compact", Boolean(tile.closest(".compact")));
    ring.classList.toggle("is-row", Boolean(tile.closest(".app-row")));
    // A tile that wears the theme shows the highlight its own way.
    ring.classList.toggle("on-skin", tile.classList.contains("skin-tile"));
    ring.style.width = tile.offsetWidth + pad + "px";
    ring.style.height = tile.offsetHeight + pad + "px";
    ring.style.transform = at;
    if (jump) {
      void ring.offsetWidth;
      ring.classList.remove("no-glide");
      followRise(ring, tile, host);
    }
    ring.classList.add("is-on");
  }
  // When a screen is still rising in, a ring that appears rides up with its
  // tile (or the tile's row), on the same clock, instead of waiting at the
  // end point while the tile is still below it.
  function followRise(ring, tile, host) {
    let lead = null;
    for (let n = tile; n && n !== host && !lead; n = n.parentElement)
      lead = n
        .getAnimations()
        .find((a) => a.id === "rise" && a.playState !== "finished");
    if (!lead || reducedMotion.matches) return;
    const timing = lead.effect.getTiming(),
      a = ring.animate(
        [{ offset: 0, opacity: 0, transform: ringPlace(tile, host, RISE).at }],
        {
          duration: timing.duration,
          delay: timing.delay,
          easing: "cubic-bezier(.22,1,.36,1)",
          fill: "backwards",
        },
      );
    if (lead.startTime !== null) a.startTime = lead.startTime;
  }
  // A tile on the home row takes the focus when the pointer really moves
  // over it. The row slides under a pointer that is standing still, and
  // the browser then reports the pointer "entering" a new tile; that must
  // not steal the focus from the arrow keys.
  let pointerAt = null,
    pointerWas = null;
  document.addEventListener(
    "pointermove",
    (e) => {
      pointerWas = pointerAt;
      pointerAt = e.screenX + "," + e.screenY;
    },
    true,
  );
  function hoverFocus(tile, id) {
    tile.addEventListener("pointermove", () => {
      if (pointerAt === pointerWas) return;
      if (!tile.disabled) {
        if (document.activeElement !== tile) tile.focus({ preventScroll: true });
      } else if (!tile.classList.contains("is-focused")) focusService(id);
    });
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
            img.className = "skin-brand";
            b.append(img);
            // The tile wears the theme under Home (tvos/skins.js).
            window.JarvisSkins?.dress(b, s.id, "/logos/marks/");
          } else b.textContent = s.name;
          b.addEventListener("focus", () => focusService(s.id));
          if (tv && container.closest(".app-row")) hoverFocus(b, s.id);
          else if (tv)
            b.addEventListener("pointerenter", () => focusService(s.id));
          b.addEventListener("click", () => {
            focusService(s.id);
            feedback("Opening " + s.name + " on the TV");
            if (tv && connected) launchSegue(b);
            send({ type: "launch", service: s.id });
          });
          // The More services tile stays last in the home row.
          container.insertBefore(b, container.querySelector(".more-tile"));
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
      // Keys go to the focused tile, so the first screen holds the real
      // focus as well as the ring.
      if (tv && tab === "apps" && document.activeElement === document.body)
        tileFor(focusedServiceId)?.focus({ preventScroll: true });
      // The heading font can arrive after the first layout and move the
      // tiles a little, so the ring is placed again once it has.
      if (tv)
        document.fonts?.ready.then(() => placeRing(tileFor(focusedServiceId)));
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
      // Home lands on the last place in its row; other screens on their
      // first tile.
      const b =
        (mode === "apps" && tileFor(rowFocusId)) ||
        panel.querySelector("[data-service]");
      if (b) {
        b.focus({ preventScroll: true });
        // A tile that cannot take the focus (no P3 browser yet) still
        // shows the ring and its name.
        if (document.activeElement !== b)
          focusService(b.dataset.service || "more");
      } else panel.querySelector("button")?.focus();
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
    if (mode !== "livingroom" && lampsOpen()) closeLamps(false);
    // A theme under Home draws only while Home is the page that shows.
    if (tv) saver?.pause?.(mode !== "apps");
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
    // The six bulbs of the two floor lamps, top to bottom, left lamp first.
    lampBulbs = [],
    // The lamps' saved themes, and the names the TV may save one under.
    lampThemes = [],
    lampThemeNames = [],
    loadingLights = false,
    changingLights = false;
  const roomVisible = () => tv || tab === "livingroom";
  const shortName = (name) =>
    ({
      "Living room lamp": "Arch lamp",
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
  // A chip on the TV's home shows only what the dot cannot: the brightness
  // of a dimmable light that is on, or that the light is not answering.
  const chipValue = (l) =>
    l.reachable === false
      ? "Not answering"
      : l.on && /%$/.test(lightValue(l))
        ? lightValue(l)
        : "";
  const lightColor = (l) =>
    "#" + (/^[0-9a-f]{6}$/i.test(l.color) ? l.color : "ffa757");
  function paintChip(b, l) {
    b.style.setProperty("--light-color", lightColor(l));
    b.classList.toggle("is-away", l.reachable === false);
  }
  function powerButton(l, chip = false) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = chip ? "chip light-chip" : "toggle";
    b.dataset.lightPower = l.name;
    b.setAttribute("aria-pressed", String(Boolean(l.on)));
    b.setAttribute("aria-label", (l.on ? "Turn off " : "Turn on ") + l.name);
    if (chip) {
      const dot = document.createElement("span");
      dot.className = "chip-dot";
      dot.setAttribute("aria-hidden", "true");
      const name = document.createElement("span");
      name.className = "light-short-name";
      name.textContent = shortName(l.name);
      const value = document.createElement("span");
      value.className = "light-value";
      value.textContent = chipValue(l);
      b.append(dot, name, value);
      paintChip(b, l);
    } else {
      const track = document.createElement("span");
      track.className = "toggle-track";
      track.setAttribute("aria-hidden", "true");
      b.append(track);
    }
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
    const signature = JSON.stringify([
      lights.map((l) => [l.name, l.supports || []]),
      tv ? lampBulbs.map((b) => b.name) : [],
    ]);
    if (list.dataset.signature === signature) {
      paintLampsCard();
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
            if (value && value.textContent !== chipValue(l)) {
              value.textContent = chipValue(l);
              freshen(value, 6, 220);
            }
            if (b.classList.contains("light-chip")) paintChip(b, l);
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
      // On the TV, a light's chip on Home and its card on the room page share
      // a name, so the segue opens the chip into the card and back.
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
    // The two floor lamps are one card, first in the list. It opens the
    // Lamps menu ("the lamps", below).
    if (tv && lampBulbs.length && $("#lamps-menu")) list.prepend(lampsCard());
    list.classList.toggle("lm-four", list.children.length > 3);
    paintLampsCard();
    // Cards and rows that arrive after their screen did rise in one by one.
    if (!segueRun || !tv) {
      rise([...list.children].filter((e) => e.getClientRects().length), 40);
      if (tv)
        rise(
          [...$("#quick-lights").children].filter((e) => e.getClientRects().length),
          30,
        );
    }
    // A chip that held the focus comes back focused after a rebuild.
    if (tv && refocusLight) {
      const chip = [...$$(".light-chip")].find(
        (b) => b.dataset.lightPower === refocusLight,
      );
      if (chip && document.activeElement === document.body)
        chip.focus({ preventScroll: true });
    }
  }
  async function loadLights() {
    if (loadingLights || changingLights || !roomVisible() || !authenticated)
      return;
    loadingLights = true;
    try {
      const r = await api("/api/lights");
      lights = r.lights;
      lampBulbs = Array.isArray(r.lamps) ? r.lamps : [];
      lampThemes = Array.isArray(r.themes) ? r.themes : [];
      lampThemeNames = Array.isArray(r.themeNames) ? r.themeNames : [];
      renderLights();
      paintLamps();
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
  // The light chip that had the focus when a change began. Disabling a
  // button drops its focus, so the chip takes it back when the change ends.
  let refocusLight = null;
  async function setLight(patch) {
    if (changingLights) return;
    changingLights = true;
    const had = document.activeElement;
    refocusLight = had?.matches?.(".light-chip") ? had.dataset.lightPower : null;
    for (const el of $$(
      "[data-light-all],.light-card button,.light-card input,.light-chip",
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
        "[data-light-all],.light-card button,.light-card input,.light-chip",
      ))
        el.disabled = false;
      if (refocusLight && document.activeElement === document.body)
        [...$$(".light-chip")]
          .find((b) => b.dataset.lightPower === refocusLight)
          ?.focus({ preventScroll: true });
      await loadLights();
      refocusLight = null;
    }
  }
  $$("[data-light-all]").forEach((b) =>
    b.addEventListener("click", () =>
      setLight({ name: "all", on: b.dataset.lightAll === "on" }),
    ),
  );

  // ------------------------------------------------------------ the lamps
  // The two floor lamps beside the TV hold three colour bulbs each. Chris,
  // 2026-10-11, on a design for a screen of their own: "this should be in
  // lights for the living room as an expanded menu". So the lights page
  // shows them as one card, and the card opens the Lamps menu over the list.
  //
  // The menu is a picture of both lamps, where each bulb is a button, and a
  // button for everything a bulb does: power, brightness in ten steps, 36
  // colours (across is the colour, down is how pale), six whites, the eight
  // gradients, and Save as look. A remote press cannot be held, so nothing
  // is dragged. It opens with both lamps picked. OK on a bulb picks that
  // bulb alone, OK on another adds it, and a lamp button starts over.
  //
  // A press changes the picture at once and the lamps follow: each command
  // crosses from this P3 to the Mini, which takes about a second. Presses
  // wait in a line, and a newer value for the same bulbs takes the place of
  // one that has not left yet.
  const LM_PLACES = ["top", "middle", "bottom"],
    // Top, middle, bottom. The bottom bulb is a plain white, the white of a
    // light bulb, and the colour rises above it (Chris, 2026-10-10).
    LM_GRADIENTS = [
      ["Sunset", "ff3d7a", "ff9a5a"], ["Ember", "ff4a1e", "ff9a3c"],
      ["Candle", "ff9a45", "ffc27a"], ["Rose", "ff3d7a", "ffa0b4"],
      ["Ocean", "1e5bff", "5cc8ff"], ["Aurora", "1eb4ff", "3cf0a8"],
      ["Dusk", "7a35ff", "6a8cff"], ["Berry", "c832e6", "ff7ac8"],
    ],
    LM_FOOT = 2700,
    LM_HUES = [0, 25, 45, 60, 90, 130, 165, 190, 215, 240, 275, 320],
    LM_TINTS = [1, 0.6, 0.3],
    LM_WHITES = [2700, 3000, 3500, 4000, 5000, 6500],
    lmPicked = new Set(),
    lmQueue = [];
  let lmWhole = true, // what is picked came from a lamp button, not bulb by bulb
    lmBusy = false,
    lmBuilt = "";
  const lampsOpen = () => Boolean($("#lamps-menu")) && !$("#lamps-menu").hidden;
  // The list of names for a theme is open over the controls.
  const lmNaming = () => lampsOpen() && !$("#lm-names").hidden;
  const lmHue = (h, sat) => {
    const f = (n) => {
      const k = (n + h / 60) % 6;
      return 255 * (1 - Math.max(0, Math.min(k, 4 - k, 1)));
    };
    return [f(5), f(3), f(1)]
      .map((v) => Math.round(255 - sat * (255 - v)).toString(16).padStart(2, "0"))
      .join("");
  };
  // How the screen draws a white: as a white.
  const lmWhite = (k) =>
    k < 2900 ? "ffe0b8" : k < 3300 ? "ffe6c8" : k < 3800 ? "ffeed8" : k < 4500 ? "fff5e8" : k < 5800 ? "fbfaf4" : "eaf1ff";
  const lmHex = (b) =>
    b.color_temp ? lmWhite(b.color_temp) : /^[0-9a-f]{6}$/i.test(b.color || "") ? b.color : "ffc27a";
  const lmRgba = (hex, a) => {
    const n = parseInt(hex, 16);
    return `rgb(${n >> 16} ${(n >> 8) & 255} ${n & 255} / ${a})`;
  };
  const lmLit = (b) => Boolean(b.on) && b.reachable !== false;
  const lmTone = (b) =>
    lmLit(b) ? lmRgba(lmHex(b), 0.3 + (0.7 * (b.brightness ?? 100)) / 100) : "rgb(255 252 225 / 0.06)";
  const lmWears = (bulbs) =>
    `linear-gradient(180deg, ${bulbs.map((b, i) => lmTone(b) + " " + Math.round(((i + 0.5) / bulbs.length) * 100) + "%").join(", ")})`;
  const lmPlace = (b) => Math.max(0, LM_PLACES.findIndex((w) => b.name.toLowerCase().endsWith(" " + w)));
  const lmLamps = () => [...new Set(lampBulbs.map((b) => b.group))];
  const lmOf = (lamp) => lampBulbs.filter((b) => b.group === lamp);
  const lmChosen = () => lampBulbs.filter((b) => lmPicked.has(b.name));
  // A bulb reads back a colour a little off the one it was sent.
  const lmNear = (a, b) => {
    if (!/^[0-9a-f]{6}$/i.test(a || "") || !/^[0-9a-f]{6}$/i.test(b || "")) return false;
    const x = parseInt(a, 16), y = parseInt(b, 16);
    return [16, 8, 0].every((n) => Math.abs(((x >> n) & 255) - ((y >> n) & 255)) <= 24);
  };
  const lmHasGradient = (lamp, [, top, middle]) => {
    const mine = lmOf(lamp);
    return (
      mine.length === 3 && mine.every(lmLit) && !mine[0].color_temp && lmNear(mine[0].color, top) &&
      !mine[1].color_temp && lmNear(mine[1].color, middle) && Math.abs((mine[2].color_temp || 0) - LM_FOOT) <= 200
    );
  };
  // The names the Mini knows for what is picked, as few as will do: both
  // lamps, a whole lamp, one place in both lamps, then bulbs one by one.
  function lmNames() {
    const left = new Set(lmChosen().map((b) => b.name)), out = [], lamps = lmLamps();
    if (!left.size) return null;
    if (left.size === lampBulbs.length && lamps.length > 1) return ["the lamps"];
    const take = (name, bulbs) => {
      if (!bulbs.length || !bulbs.every((b) => left.has(b.name))) return;
      out.push(name);
      for (const b of bulbs) left.delete(b.name);
    };
    for (const lamp of lamps) take(lamp, lmOf(lamp));
    if (lamps.length > 1)
      for (const [i, place] of LM_PLACES.entries()) {
        const pair = lampBulbs.filter((b) => lmPlace(b) === i);
        if (pair.length === lamps.length) take("lamp " + place, pair);
      }
    return [...out, ...left];
  }
  async function lmRun() {
    if (lmBusy) return;
    lmBusy = true;
    changingLights = true; // no reading of the room lands on the picture meanwhile
    let said = "";
    try {
      while (lmQueue.length) {
        const job = lmQueue.shift();
        try {
          const r = await api(job.path, job.body);
          if (job.say) said = r.message || "";
          if (job.then) job.then(r);
        } catch (e) {
          feedback(e.message, true);
        }
      }
    } finally {
      lmBusy = false;
      changingLights = false;
    }
    if (said) feedback(said);
    // The bulbs have a moment to report what they wear before it is read.
    setTimeout(() => {
      if (!lmBusy) loadLights();
    }, 900);
  }
  function lmSend(path, body, extra = {}) {
    const last = lmQueue.at(-1), key = JSON.stringify(body.names || body.name || "");
    // A newer value for the same bulbs takes the place of one still waiting.
    if (last && last.path === path && last.key === key && path === "/api/lights/set") Object.assign(last.body, body);
    else lmQueue.push({ path, body, key, ...extra });
    lmRun();
  }
  // One change to what is picked: the picture first, then the lamps.
  function lmSet(patch, bulbs = lmChosen(), names = lmNames()) {
    if (!bulbs.length || !names) return;
    for (const b of bulbs) {
      Object.assign(b, patch);
      if (patch.color) delete b.color_temp;
      if (patch.color_temp) delete b.color;
    }
    paintLamps();
    paintLampsCard();
    lmSend("/api/lights/set", names.length === 1 ? { name: names[0], ...patch } : { names, ...patch });
  }
  function lmGradient(index) {
    // A gradient is for a whole lamp: every lamp with a bulb picked takes it.
    const lamps = lmLamps().filter((lamp) => lmOf(lamp).some((b) => lmPicked.has(b.name)));
    if (!lamps.length) return;
    const [, top, middle] = LM_GRADIENTS[index];
    for (const lamp of lamps)
      for (const b of lmOf(lamp)) {
        b.on = true;
        delete b.color;
        delete b.color_temp;
        if (lmPlace(b) === 2) b.color_temp = LM_FOOT;
        else b.color = lmPlace(b) ? middle : top;
      }
    paintLamps();
    paintLampsCard();
    const stops = [top, middle, LM_FOOT + "k"];
    if (lamps.length === lmLamps().length && lamps.length > 1) lmSend("/api/lights/gradient", { name: "the lamps", stops });
    else for (const lamp of lamps) lmSend("/api/lights/gradient", { name: lamp, stops });
  }
  const lmShort = (lamp) => lamp.replace(/\s*lamp$/i, "");
  const lmButton = (className, data, text = "") => {
    const b = document.createElement("button");
    b.type = "button";
    if (className) b.className = className;
    Object.assign(b.dataset, data);
    b.textContent = text;
    return b;
  };
  function lmBuild() {
    const lamps = lmLamps(), key = lampBulbs.map((b) => b.name).join("|");
    if (key === lmBuilt) return;
    lmBuilt = key;
    const lampEl = (lamp) => {
      const box = document.createElement("div"), glow = document.createElement("div"), shade = document.createElement("div");
      box.className = "lm-lamp";
      box.dataset.lamp = lamp;
      glow.className = "lm-glow";
      shade.className = "lm-shade";
      for (const b of lmOf(lamp)) {
        const btn = lmButton("lm-bulb", { bulb: b.name });
        const big = document.createElement("b"), place = document.createElement("span"), tick = document.createElement("i");
        place.textContent = LM_PLACES[lmPlace(b)];
        tick.className = "lm-tick";
        tick.textContent = "✓";
        btn.append(big, place, tick);
        btn.setAttribute("aria-pressed", "false");
        shade.append(btn);
      }
      box.append(glow, shade);
      return box;
    };
    const tvBox = document.createElement("div"), screen = document.createElement("div");
    tvBox.className = "lm-tv";
    screen.className = "lm-screen";
    screen.textContent = "TV";
    tvBox.append(screen);
    const kids = lamps.map(lampEl);
    if (kids.length === 2) kids.splice(1, 0, tvBox);
    $("#lm-room").replaceChildren(...kids);
    $("#lm-pick").replaceChildren(
      ...(lamps.length === 2
        ? [[lamps[0], lamps[0]], ["both", "Both lamps"], [lamps[1], lamps[1]]]
        : lamps.map((lamp) => [lamp, lamp])
      ).map(([pick, text]) => lmButton("", { pick }, text)),
    );
    $("#lm-level").replaceChildren(
      Object.assign(lmButton("lm-step", { by: "-5" }, "−"), { ariaLabel: "Dimmer" }),
      ...[10, 20, 30, 40, 50, 60, 70, 80, 90, 100].map((n) => lmButton("", { level: String(n) }, String(n))),
      Object.assign(lmButton("lm-step", { by: "5" }, "+"), { ariaLabel: "Brighter" }),
    );
    $("#lm-colours").replaceChildren(
      ...LM_TINTS.flatMap((tint) =>
        LM_HUES.map((hue) => {
          const c = lmHue(hue, tint), b = lmButton("", { color: c });
          b.style.setProperty("--c", "#" + c);
          b.setAttribute("aria-label", "Colour");
          return b;
        }),
      ),
    );
    $("#lm-whites").replaceChildren(
      ...LM_WHITES.map((k) => {
        const b = lmButton("", { k: String(k) }, k + " K");
        b.style.setProperty("--c", "#" + lmWhite(k));
        return b;
      }),
    );
    $("#lm-grads").replaceChildren(
      ...LM_GRADIENTS.map(([name, top, middle], i) => {
        const b = lmButton("", { grad: String(i) }, name);
        b.style.setProperty("--g", `linear-gradient(180deg,#${top},#${middle},#${lmWhite(LM_FOOT)})`);
        return b;
      }),
    );
  }
  function paintLamps() {
    if (!lampsOpen()) return;
    if (!lampBulbs.length) return closeLamps();
    lmBuild();
    for (const name of [...lmPicked]) if (!lampBulbs.some((b) => b.name === name)) lmPicked.delete(name);
    const now = lmChosen(), lit = now.filter(lmLit), lamps = lmLamps();
    const whole = (lamp) => lmOf(lamp).every((b) => lmPicked.has(b.name));
    for (const node of $$("#lm-room .lm-lamp")) {
      const mine = lmOf(node.dataset.lamp), on = mine.filter(lmLit);
      node.style.setProperty("--wears", lmWears(mine));
      node.style.setProperty("--glow", on.length ? String(0.16 + (0.3 * Math.max(...on.map((b) => b.brightness ?? 100))) / 100) : "0");
      node.querySelector(".lm-shade").classList.toggle("lm-whole", mine.length > 0 && whole(node.dataset.lamp));
    }
    for (const btn of $$("#lm-room .lm-bulb")) {
      const b = lampBulbs.find((x) => x.name === btn.dataset.bulb);
      if (!b) continue;
      const away = b.reachable === false, big = btn.firstElementChild;
      const shown = away ? "Offline" : b.on ? String(b.brightness ?? 100) : "Off";
      if (big.dataset.shown !== shown) {
        big.dataset.shown = shown;
        big.textContent = shown;
        if (!away && b.on) {
          const unit = document.createElement("small");
          unit.textContent = "%";
          big.append(unit);
        }
      }
      btn.classList.toggle("lm-off", !away && !b.on);
      btn.classList.toggle("lm-away", away);
      btn.setAttribute("aria-pressed", String(lmPicked.has(b.name)));
      btn.setAttribute("aria-label", b.name + ", " + (away ? "not answering" : b.on ? (b.brightness ?? 100) + "%" : "off"));
    }
    const all = now.length === lampBulbs.length;
    for (const btn of $$("#lm-pick button"))
      btn.setAttribute("aria-pressed", String(btn.dataset.pick === "both" ? all : !all && now.length === lmOf(btn.dataset.pick).length && whole(btn.dataset.pick)));
    const one = now.length === 1 ? now[0] : null, picked = [...new Set(now.map((b) => b.group))];
    const name = !now.length ? "Nothing picked"
      : all && lamps.length > 1 ? "Both lamps"
        : one ? one.group + ", " + LM_PLACES[lmPlace(one)]
          : picked.length === 1 && whole(picked[0]) ? picked[0]
            : now.length === 2 && lmPlace(now[0]) === lmPlace(now[1]) ? LM_PLACES[lmPlace(now[0])].replace(/^./, (c) => c.toUpperCase()) + " bulbs"
              : now.length + " bulbs";
    const level = lit.length ? Math.max(...lit.map((b) => b.brightness ?? 100)) : 0;
    $("#lm-name").textContent = name;
    $("#lm-line").textContent = !now.length ? "Press OK on a bulb"
      : (/^\d/.test(name) ? "" : (now.length === 1 ? "1 bulb" : now.length + " bulbs") + " · ") + (lit.length ? level + "%" : "Off");
    $("#lm-power").setAttribute("aria-pressed", String(lit.length > 0));
    $("#lm-power").setAttribute("aria-label", lit.length ? "Turn off" : "Turn on");
    $("#lm-level-now").textContent = !now.length ? "" : lit.length ? level + "%" : "Off";
    for (const btn of $$("#lm-level [data-level]")) btn.classList.toggle("lm-lit", Number(btn.dataset.level) <= level);
    // A colour or a white is marked when everything picked and lit wears it.
    for (const btn of $$("#lm-colours button"))
      btn.setAttribute("aria-pressed", String(lit.length > 0 && lit.every((b) => !b.color_temp && lmNear(b.color, btn.dataset.color))));
    for (const btn of $$("#lm-whites button"))
      btn.setAttribute("aria-pressed", String(lit.length > 0 && lit.every((b) => b.color_temp && Math.abs(b.color_temp - Number(btn.dataset.k)) <= 150)));
    for (const btn of $$("#lm-grads button"))
      btn.setAttribute("aria-pressed", String(picked.length > 0 && picked.every((lamp) => lmHasGradient(lamp, LM_GRADIENTS[btn.dataset.grad]))));
    paintMine();
  }
  // Mine: a theme is what the six bulbs wore, kept by name (Chris,
  // 2026-10-11: "add the ability to save presets as themes too"). A theme
  // is the two lamps only. One press puts it on. The last button saves what
  // the lamps wear now, under a name from a short list.
  const lmSame = (b, e) =>
    !e || (e.on === false ? !lmLit(b)
      : lmLit(b) && (e.color_temp ? Math.abs((b.color_temp || 0) - e.color_temp) <= 200 : !b.color_temp && lmNear(b.color, e.color))
        && Math.abs((b.brightness ?? 100) - (e.brightness ?? 100)) <= 4);
  const lmWearsTheme = (theme) => lampBulbs.length > 0 && lampBulbs.every((b) => lmSame(b, theme.bulbs[b.name]));
  function paintMine() {
    const row = $("#lm-mine");
    if (!row) return;
    const key = JSON.stringify(lampThemes);
    if (row.dataset.key !== key) {
      const held = document.activeElement?.dataset?.theme, add = document.activeElement?.dataset?.lmAdd;
      row.dataset.key = key;
      row.replaceChildren(
        ...lampThemes.map((theme) => {
          const b = lmButton("", { theme: theme.name }, theme.label);
          // Left half the left lamp, right half the right lamp, top to bottom.
          const half = (lamp, side) => {
            const stops = lmOf(lamp).map((bulb) => theme.bulbs[bulb.name]).map((e) => (!e || e.on === false ? "#2a2c33" : "#" + lmHex(e)));
            return `linear-gradient(180deg, ${(stops.length ? stops : ["#2a2c33"]).concat(stops.length < 2 ? stops : []).join(", ")}) ${side} / 50.5% 100% no-repeat`;
          };
          const lamps = lmLamps();
          b.style.setProperty("--g", lamps.length > 1 ? half(lamps[0], "left") + ", " + half(lamps[1], "right") : half(lamps[0], "left").replace("50.5%", "100%"));
          return b;
        }),
        lmButton("lm-add", { lmAdd: "1" }, lampThemes.length ? "+ Save" : "+ Save theme"),
      );
      // The row was drawn again: the press keeps its place.
      (held ? row.querySelector(`[data-theme="${held}"]`) : add ? row.querySelector("[data-lm-add]") : null)?.focus({ preventScroll: true });
    }
    for (const btn of row.querySelectorAll("[data-theme]")) {
      const theme = lampThemes.find((t) => t.name === btn.dataset.theme);
      btn.setAttribute("aria-pressed", String(Boolean(theme) && lmWearsTheme(theme)));
    }
  }
  function openNames() {
    const taken = new Set(lampThemes.map((t) => t.label.toLowerCase()));
    $("#lm-name-list").replaceChildren(
      ...lampThemeNames.map((name) => {
        const b = lmButton("", { name }, name);
        if (taken.has(name.toLowerCase())) {
          const note = document.createElement("small");
          note.textContent = "Replace";
          b.append(note);
        }
        return b;
      }),
    );
    $("#lm-names").hidden = false;
    // The first name no theme has yet, so OK twice saves a new one.
    ($$("#lm-name-list button").find((b) => !b.querySelector("small")) || $("#lm-name-list button"))?.focus({ preventScroll: true });
  }
  function closeNames(refocus = true) {
    if (!$("#lm-names") || $("#lm-names").hidden) return;
    $("#lm-names").hidden = true;
    if (refocus) $("#lm-mine [data-lm-add]")?.focus({ preventScroll: true });
  }
  function lmWear(name) {
    const theme = lampThemes.find((t) => t.name === name);
    if (!theme) return;
    for (const b of lampBulbs) {
      const e = theme.bulbs[b.name];
      if (!e) continue;
      delete b.color;
      delete b.color_temp;
      Object.assign(b, e.on === false ? { on: false } : { on: true, ...e });
    }
    paintLamps();
    paintLampsCard();
    lmSend("/api/lamps/theme", { name });
  }
  function lmKeep(label) {
    closeNames();
    if (!lampBulbs.some(lmLit)) return feedback("The lamps are off. Turn them on, then save.", true);
    // The row shows it at once. The Mini's own list takes its place when the room is read again.
    const bulbs = Object.fromEntries(lampBulbs.filter((b) => b.reachable !== false).map((b) =>
      [b.name, lmLit(b) ? { on: true, brightness: b.brightness ?? 100, ...(b.color_temp ? { color_temp: b.color_temp } : { color: lmHex(b) }) } : { on: false }]));
    const name = label.toLowerCase(), theme = { name, label, bulbs };
    lampThemes = lampThemes.some((t) => t.name === name) ? lampThemes.map((t) => (t.name === name ? theme : t)) : [...lampThemes, theme];
    paintMine();
    lmSend("/api/lamps/theme/save", { label }, { say: true });
  }
  // The card in the list: both lamps small, the power for both, and the way in.
  function lampsCard() {
    const card = document.createElement("article");
    card.className = "light-card lm-card";
    card.dataset.lamps = "1";
    const heading = document.createElement("div"), info = document.createElement("div"),
      name = document.createElement("strong"), state = document.createElement("small");
    heading.className = "light-heading";
    name.textContent = "Lamps";
    state.dataset.lmCardLine = "1";
    info.append(name, state);
    const power = lmButton("toggle", { lmCardPower: "1" }), track = document.createElement("span");
    track.className = "toggle-track";
    track.setAttribute("aria-hidden", "true");
    power.append(track);
    power.addEventListener("click", () => {
      const on = !lampBulbs.some(lmLit);
      lmSet({ on }, lampBulbs, lmLamps().length > 1 ? ["the lamps"] : lmLamps());
    });
    heading.append(info, power);
    const mini = document.createElement("div");
    mini.className = "lm-mini";
    for (const lamp of lmLamps()) {
      const i = document.createElement("i");
      i.dataset.lamp = lamp;
      mini.append(i);
    }
    const open = lmButton("lm-open primary", { lmOpen: "1" }, "Every bulb");
    open.addEventListener("click", openLamps);
    card.append(heading, mini, open);
    return card;
  }
  function paintLampsCard() {
    const card = $("#light-list .lm-card");
    if (!card) return;
    const lit = lampBulbs.filter(lmLit), up = lampBulbs.filter((b) => b.reachable !== false);
    card.querySelector("[data-lm-card-line]").textContent = !up.length ? "Not answering"
      : !lit.length ? "Off" : Math.max(...lit.map((b) => b.brightness ?? 100)) + "%";
    const power = card.querySelector("[data-lm-card-power]");
    power.setAttribute("aria-pressed", String(lit.length > 0));
    power.setAttribute("aria-label", (lit.length ? "Turn off" : "Turn on") + " the lamps");
    for (const i of card.querySelectorAll(".lm-mini i")) i.style.setProperty("--wears", lmWears(lmOf(i.dataset.lamp)));
    const mid = lit[Math.floor(lit.length / 2)];
    card.style.setProperty("--light-color", "#" + (mid ? lmHex(mid) : "ffa757"));
    card.style.setProperty("--glow", lit.length ? String((Math.max(...lit.map((b) => b.brightness ?? 100)) / 100) * 0.35) : "0");
  }
  function openLamps() {
    const menu = $("#lamps-menu");
    if (!menu || !lampBulbs.length) return;
    lmPicked.clear();
    for (const b of lampBulbs) lmPicked.add(b.name);
    lmWhole = true;
    menu.hidden = false;
    menu.closest(".tv-page").classList.add("lm-opened");
    paintLamps();
    ($('#lm-pick [data-pick="both"]') || $("#lm-pick button"))?.focus({ preventScroll: true });
    rise([...$$("#lamps-menu .lm-stage, #lamps-menu .lm-controls > *")], 30);
  }
  function closeLamps(refocus = true) {
    const menu = $("#lamps-menu");
    if (!menu || menu.hidden) return;
    menu.hidden = true;
    menu.closest(".tv-page").classList.remove("lm-opened");
    closeNames(false);
    if (refocus) $("#light-list [data-lm-open]")?.focus({ preventScroll: true });
  }
  if (tv && $("#lamps-menu")) {
    $("#lamps-menu").addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (!btn) return;
      const d = btn.dataset, now = lmChosen();
      if (d.theme) lmWear(d.theme);
      else if (d.lmAdd) openNames();
      else if (d.name) lmKeep(d.name);
      else if (btn.id === "lm-names-close") closeNames();
      else if (d.bulb) {
        // The first OK on a bulb picks that bulb alone. OK on another adds
        // it, and OK on a picked one lets it go. A lamp button starts over.
        if (lmWhole) {
          lmPicked.clear();
          lmPicked.add(d.bulb);
          lmWhole = false;
        } else if (lmPicked.has(d.bulb)) lmPicked.delete(d.bulb);
        else lmPicked.add(d.bulb);
        paintLamps();
      } else if (d.pick) {
        lmWhole = true;
        lmPicked.clear();
        for (const b of lampBulbs) if (d.pick === "both" || b.group === d.pick) lmPicked.add(b.name);
        paintLamps();
      } else if (d.lmAll) lmSet({ on: d.lmAll === "on" }, lampBulbs, lmLamps().length > 1 ? ["the lamps"] : lmLamps());
      else if (btn.id === "lm-power") lmSet({ on: !now.some(lmLit) });
      else if (d.level) lmSet({ on: true, brightness: Number(d.level) });
      else if (d.by) {
        const lit = now.filter(lmLit), level = lit.length ? Math.max(...lit.map((b) => b.brightness ?? 100)) : 0;
        lmSet({ on: true, brightness: Math.max(1, Math.min(100, level + Number(d.by))) });
      } else if (d.color) lmSet({ on: true, color: d.color });
      else if (d.k) lmSet({ on: true, color_temp: Number(d.k) });
      else if (d.grad) lmGradient(Number(d.grad));
      else if (btn.id === "lm-save")
        lmSend("/api/looks/save", {}, {
          say: true,
          then: () => {
            // The new look joins the row of looks on the lights page.
            roomLooks = undefined;
            $("#room-looks")?.replaceChildren();
          },
        });
      else if (btn.id === "lm-close") closeLamps();
    });
  }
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
      const hadPhotos = (ambient.wallpapers || []).length > 0;
      ambient = data;
      if (tv) loadStoryPhotos();
      if (tv) {
        renderWeather();
        renderBackdrop();
        updateSaverData();
        // A photo kept as the screensaver can rest under Home only once
        // the photos are here: the first answer puts it there.
        if (!hadPhotos && (ambient.wallpapers || []).length) restKept();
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
      while (storyPhotos.size > 40)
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
        ready = ["auto", "smiski", "generative", "aurora"].includes(kind);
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
    // The home clock is drawn in the screensaver's cells (tvos/standby.js),
    // so the big clock can grow out of it and shrink back onto it.
    const seat = window.JarvisStandby?.digits;
    for (const el of $$("[data-clock]")) {
      if (seat && el.closest(".home-clock")) seat(el, clock);
      else el.textContent = clock;
    }
    for (const el of $$("[data-ampm]"))
      el.textContent = parts.find((p) => p.type === "dayPeriod")?.value || "";
    const date = now.toLocaleDateString("en-US", {
      weekday: "long",
      month: "long",
      day: "numeric",
    });
    for (const el of $$("[data-date]")) el.textContent = date;
  }
  // The TV's home shows the weather on the date line: " · 61° Clear".
  function renderWeather() {
    if (!tv) return;
    const w = ambient.weather,
      line = w
        ? " · " +
          w.temp +
          "° " +
          w.sky.charAt(0).toUpperCase() +
          w.sky.slice(1) +
          (w.fresh === false ? " · last forecast" : "")
        : "";
    for (const el of $$("[data-weather-summary]"))
      if (el.textContent !== line) el.textContent = line;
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
    smiski: { scene: "smiski" },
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
      layouts: ambient.layouts || {},
      themePrefs: ambient.themePrefs || {},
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
    const savers = ["smiski", "generative", "aurora"];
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
  // The home screen's backdrop is the wallpaper last picked on the phone,
  // held still. Before any pick it is the first wallpaper the room has, and
  // with none at all it is a still night sky. Kept on this TV across reloads.
  let homeWallpaper = null;
  if (tv) {
    try {
      const saved = localStorage.getItem("jarvis-home-wallpaper");
      if (/^[a-f0-9]{16}$/.test(saved || "")) homeWallpaper = saved;
    } catch {}
  }
  let backdropSrc = null;
  function backdropPhoto() {
    const picked = (ambient.wallpapers || []).find((w) => w.id === homeWallpaper);
    const row = picked || wallpaperPool("bing")[0] || wallpaperPool("wallhaven")[0];
    return row ? safeImage(row.src, ["www.bing.com", "w.wallhaven.cc"]) : null;
  }
  // Two still pictures: the new one loads out of sight, then fades in on
  // top of the old one, which leaves once the fade is over.
  function renderBackdrop() {
    const src = backdropPhoto();
    if (src === backdropSrc) return;
    backdropSrc = src;
    const [a, b] = $$(".home-photo"),
      front = a.classList.contains("top") ? a : b,
      back = front === a ? b : a;
    if (!src) {
      for (const img of [a, b]) img.classList.remove("on", "top");
      return;
    }
    back.src = src;
    back
      .decode()
      .then(() => {
        if (backdropSrc !== src) return;
        back.classList.add("on", "top");
        front.classList.remove("top");
        setTimeout(() => {
          if (!front.classList.contains("top")) front.classList.remove("on");
        }, 900);
      })
      .catch(() => {});
  }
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
  // One Smiski clip held up, or one of the fifty themes by its id: the
  // screensaver (tvos/standby.js) takes these names as they are.
  const direct = (pick) =>
    /^smiski-(day|night|dark)$/.test(pick) || /^\d\d-[a-z0-9-]+$/.test(pick);
  // The screensaver this TV starts on. Smiski (Chris, 2026-10-02) until the
  // phone's Settings page picks another: a scene, a clip, a theme, or one
  // picture.
  let kept = { scene: "smiski" };
  if (tv) {
    try {
      const saved = JSON.parse(localStorage.getItem("jarvis-saver") || "null");
      if (saved && (SCENE_VIEWS[saved.scene] || direct(saved.scene)))
        kept = {
          scene: saved.scene,
          ...(/^[a-f0-9]{16}$/.test(saved.wallpaper || "")
            ? { wallpaper: saved.wallpaper }
            : {}),
        };
    } catch {}
  }
  function keepSaver(scene, wallpaper) {
    if (scene === "music" || !(SCENE_VIEWS[scene] || direct(scene))) return false;
    kept = { scene, ...(wallpaper ? { wallpaper } : {}) };
    try {
      localStorage.setItem("jarvis-saver", JSON.stringify(kept));
    } catch {}
    restKept();
    return true;
  }
  // A theme kept as the screensaver runs on under Home while the TV is
  // awake, for continuity (Chris, 2026-10-04): tvos/standby.js keeps its
  // frame in a layer under the page, and Home goes see-through over it.
  // Since 2026-10-09 a scene of the screensaver's own (Smiski, the flow,
  // the aurora, the sky, a photo) rests under Home the same way, so Home
  // always wears the screensaver it wakes from.
  function restKept() {
    if (!tv || !saver?.rest || sleeping()) return;
    const scene = SCENE_VIEWS[kept.scene] || (direct(kept.scene) ? { scene: kept.scene } : {});
    const photo = kept.wallpaper
      ? (ambient.wallpapers || []).find((w) => w.id === kept.wallpaper)?.src
      : undefined;
    saver.rest({ scene: scene.scene, photo });
  }
  // Start the kept screensaver. One that cannot show now (its pictures did
  // not load) gives way to Smiski, so an idle TV never stays lit.
  const sleepKept = () =>
    sleepStage(
      kept.scene,
      undefined,
      canSelectWallpaper(kept.scene, kept.wallpaper) ? kept.wallpaper : undefined,
    ) || sleepStage("smiski");
  // "auto" rotates the scenes.
  function sleepStage(pick = kept.scene, cycle, wallpaper) {
    if (
      !tv ||
      !saver ||
      (pick !== "auto" && !direct(pick) && !availableSavers().includes(pick))
    )
      return false;
    if (wallpaper && !canSelectWallpaper(pick, wallpaper)) return false;
    selectedWallpaper = wallpaper || null;
    if (wallpaper) {
      homeWallpaper = wallpaper;
      try {
        localStorage.setItem("jarvis-home-wallpaper", wallpaper);
      } catch {}
      renderBackdrop();
    }
    clearTimeout(wakeTimer);
    waking = false;
    activeSaver = pick;
    updateSaverData();
    // Both clocks say the same minute before one grows out of the other.
    tickClock();
    const scene = SCENE_VIEWS[pick] || (direct(pick) ? { scene: pick } : {});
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
    // The screensaver covers the switch to Home, so it happens at once and
    // first: the big clock needs the home clock in place to shrink onto.
    changeTab("apps", { instant: true });
    tickClock();
    saver.hide();
    // The screensaver brings Home in itself: the picture dissolves off it
    // and the big clock shrinks onto the home clock. An older standby.js
    // does not, so Home rises in the old way once that one has faded.
    const own = Boolean(window.JarvisStandby?.digits);
    wakeTimer = setTimeout(
      () => {
        waking = false;
        lastActivity = Date.now();
        if (!own) enterPanel($('[data-panel="apps"]'));
      },
      reducedMotion.matches ? 0 : own ? (window.JarvisStandby.awayMs || 560) : 650,
    );
    return true;
  }
  // Still stars for the night sky behind Home when there is no wallpaper.
  // They never twinkle: a home screen that never stops moving made a TV
  // here lag.
  function stars(container, count) {
    let seed = 7;
    const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < count; i++) {
      const star = document.createElement("i");
      star.className = "home-star";
      const size = random() < 0.15 ? 3 : random() < 0.5 ? 2 : 1.4;
      Object.assign(star.style, {
        left: random() * 100 + "%",
        top: random() * 78 + "%",
        width: size + "px",
        height: size + "px",
        opacity: String(0.35 + random() * 0.6),
      });
      container.append(star);
    }
  }

  // The lamps wear the theme the screensaver shows, and the strip behind the
  // TV its moving picture (homectl/themelights.py). This page says what its
  // screensaver shows; the server asks the Mini, and answers with the strip's
  // layout while the room follows the theme. Then the theme's picture at each
  // piece of the strip (tvos/standby.js `edge`) goes to the server, which
  // streams it to the strip (ThemeStrip in lightsync.mjs).
  let standbySaid = "",
    standbySaidAt = 0,
    stripBusy = false;
  // The app tiles wear the look of the theme under Home, or of the
  // screensaver while it shows (tvos/skins.js). The photos keep the brand
  // tiles.
  // A new layout moves the row, so it slides and the ring moves with it.
  const wearSkin = () => {
    const root = document.documentElement,
      was = root.dataset.skinFor;
    window.JarvisSkins?.wear(root, saver?.where?.()?.scene);
    if (root.dataset.skinFor === was) return;
    const on = $(".app-track .is-focused");
    if (on) {
      scrollRow(on);
      placeRing(on);
    }
  };
  async function sayStandby() {
    if (!saver?.edge) return;
    const on = sleeping() && !waking,
      view = on ? saver.where?.()?.scene || null : null;
    const key = JSON.stringify([on, view]);
    // While a screensaver shows, it asks every few seconds: the Mini is
    // asked only on a change and once a minute, so this costs nothing.
    if (key === standbySaid && (!on || Date.now() - standbySaidAt < 5000)) return;
    standbySaid = key;
    standbySaidAt = Date.now();
    try {
      const r = await api("/api/standby/state", { on, view });
      saver.edge(on && r.strip ? r.strip : null);
    } catch {
      saver.edge(null);
    }
  }
  function stripFrame(strips) {
    if (stripBusy) return;
    stripBusy = true;
    api("/api/standby/strip", { strips })
      .then((r) => {
        if (r.take === false) saver?.edge(null);
      })
      .catch(() => saver?.edge(null))
      .finally(() => {
        stripBusy = false;
      });
  }

  if (tv) {
    window.jarvisStage = {
      wake: wakeStage,
      // An app opened from the phone grows out of its tile, the same as a
      // press on the TV's own row (Chris, 2026-12-04: "it just kind of
      // flicks on the screen"). False when no tile for it shows.
      grow: (id) => {
        if (sleeping() || document.hidden) return false;
        const b = $$(`[data-service="${id}"]`).find((n) => n.getClientRects().length);
        if (!b) return false;
        launchSegue(b);
        return true;
      },
      // A screensaver asked for with no name is the one he picked on the
      // phone, never a default (Chris, 2026-12-02). "auto" is no one's
      // pick: an older browser.mjs sends it for a bare standby.
      sleep: (pick, cycle, wallpaper) =>
        pick && pick !== "auto" ? sleepStage(pick, cycle, wallpaper) : sleepKept(),
      canSelect: canSelectWallpaper,
      configure: configureAmbient,
      keep: keepSaver,
      // The phone's Previous and Next theme: the first press starts the
      // screensaver as last picked, each one after takes a step.
      step: (dir) => {
        if (!saver?.step) return null;
        if (!sleeping() || waking) {
          if (!(activeSaver && sleepStage(activeSaver))) sleepKept();
          return saver.where();
        }
        return saver.step(dir);
      },
      status: () => ({
        sleeping: sleeping() && !waking,
        scene: activeSaver,
        view: saver?.scene || null,
        rotating: activeSaver === "auto",
        idleMinutes,
        available: availableSavers(),
        wallpaper: selectedWallpaper,
        saver: kept.scene,
        saverWallpaper: kept.wallpaper || null,
      }),
    };
    // What the screensaver touches on Home as it comes and goes: the clock
    // its big clock grows out of, and the parts beside that clock, which
    // fade out of the big clock's way. The lights and the wallpaper hold
    // still under the picture. `rise` is the row of apps, which rises into
    // place on a wake and holds still coming up. `whole` is Home as one
    // thing, for a picture that is see-through. Nothing off Home.
    const homeParts = () =>
      tab === "apps"
        ? {
            clock: $(".home-clock [data-clock]"),
            parts: $$(".home-clock small,.home-date"),
            rise: $$(".app-row .app-track > button"),
            whole: $('[data-panel="apps"]'),
          }
        : {};
    saver =
      window.JarvisStandby?.mount({
        onWake: wakeStage,
        home: homeParts,
        onToggleLight(name) {
          const l = lights.find((item) => item.name === name);
          if (l) setLight({ name, on: !l.on });
        },
        onUnder(id) {
          document.body.classList.toggle("under", Boolean(id));
          wearSkin();
        },
        onEdge: stripFrame,
        // A theme that stopped drawing (tvos/standby.js, the watchdog). This
        // PC's server writes one line for it in its log.
        onThemeFault(info) {
          api("/api/standby/fault", { fault: info }).catch(() => {});
        },
      }) || null;
    restKept();
    wearSkin();
    setInterval(() => { sayStandby(); wearSkin(); }, 2500);
    $("#tv-ambient").addEventListener("click", () => sleepKept());
    const more = $(".more-tile");
    more.addEventListener("focus", () => focusService("more"));
    hoverFocus(more, "more");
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
    stars($(".home-stars"), 110);
    renderWeather();
    // The home clock turns over on the minute itself. It used to look every
    // 15 seconds, so it could be late, and a late clock changed its digits
    // at the press that started the screensaver.
    const everyMinute = () => {
      tickClock();
      setTimeout(everyMinute, 60000 - (Date.now() % 60000) + 30);
    };
    everyMinute();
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
          sleepKept();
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
          // OK and Back go to the screensaver too: a theme that took the
          // remote uses them (standby.js, themeKey). Unused, they wake the TV.
          const asleep = dir || { Enter: "enter", " ": "enter", Escape: "escape", Backspace: "back" }[e.key];
          if (name === "keydown" && sleeping() && !waking && asleep && saver.key(asleep)) {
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
    // Home has two places for the keys: the app row and the chips at the
    // top right. Up goes to the chips, Down comes back. Down on the row,
    // or Back anywhere on Home, starts the screensaver.
    const home = $('[data-panel="apps"]');
    const HINTS = {
      row: "Up for lights · Back for screensaver",
      chips: "Enter to choose · Down for apps",
    };
    let lastChip = null;
    function setZone(zone) {
      if (home.dataset.zone === zone) return;
      home.dataset.zone = zone;
      const hint = $("[data-home-hint]");
      hint.textContent = HINTS[zone];
      freshen(hint, 6, 200);
    }
    home.addEventListener("focusin", (e) => {
      if (e.target.closest(".home-chips")) {
        lastChip = e.target;
        setZone("chips");
      } else if (e.target.closest(".app-row")) setZone("row");
    });
    const usable = (list) =>
      list.filter((b) => !b.disabled && b.getClientRects().length);
    const rowTiles = () =>
      [...$(".app-track").children].filter((e) => e.matches("button"));
    function focusTile(tile) {
      if (!tile) return;
      if (!tile.disabled) tile.focus({ preventScroll: true });
      if (document.activeElement !== tile)
        focusService(tile.dataset.service || "more");
      setZone("row");
    }
    function moveRow(step) {
      const tiles = rowTiles(),
        at = Math.max(
          0,
          tiles.findIndex((t) => t.classList.contains("is-focused")),
        );
      focusTile(tiles[Math.max(0, Math.min(tiles.length - 1, at + step))]);
    }
    function homeKey(e) {
      const chips = usable($$(".home-chips .chip")),
        inChips = home.dataset.zone === "chips";
      if (e.key === "Enter") {
        // The phone's Enter arrives as a bare key press, which never clicks
        // a button by itself, so Enter clicks here. With nothing holding
        // the real focus (a chip was just rebuilt, say), it goes to what
        // the screen shows as focused.
        const target = e.target.closest?.("button,a")
          ? e.target
          : inChips
            ? lastChip
            : $(".app-track .is-focused");
        if (target && !target.disabled) target.click();
        return true;
      }
      if (inChips) {
        const at = chips.indexOf(
          chips.includes(document.activeElement) ? document.activeElement : lastChip,
        );
        if (e.key === "ArrowLeft")
          chips[Math.max(0, at - 1)]?.focus({ preventScroll: true });
        else if (e.key === "ArrowRight")
          chips[Math.min(chips.length - 1, at + 1)]?.focus({ preventScroll: true });
        else if (e.key === "ArrowDown") focusTile(tileFor(rowFocusId));
        else return e.key === "ArrowUp";
        return true;
      }
      if (e.key === "ArrowLeft") moveRow(-1);
      else if (e.key === "ArrowRight") moveRow(1);
      else if (e.key === "ArrowUp") {
        const chip = chips.includes(lastChip) ? lastChip : chips[0];
        chip?.focus({ preventScroll: true });
      } else if (e.key === "ArrowDown") sleepKept();
      else return false;
      return true;
    }
    // A wheel or trackpad moves along the row, one tile per 160 ms at most.
    let wheelAt = 0;
    home.addEventListener(
      "wheel",
      (e) => {
        e.preventDefault();
        const now = Date.now(),
          delta =
            Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
        if (!delta || now - wheelAt < 160) return;
        wheelAt = now;
        moveRow(delta > 0 ? 1 : -1);
      },
      { passive: false },
    );
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        // Back closes the Lamps menu first, then leaves the lights page.
        if (lmNaming()) closeNames();
        else if (lampsOpen()) closeLamps();
        else if (tab === "apps") sleepKept();
        else changeTab("apps");
        e.preventDefault();
        return;
      }
      if (
        tab === "apps" &&
        ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Enter"].includes(e.key)
      ) {
        if (homeKey(e)) e.preventDefault();
        return;
      }
      // The same for Enter on the other screens.
      if (e.key === "Enter") {
        const b = e.target.closest?.("button");
        if (b && !b.disabled) {
          e.preventDefault();
          b.click();
        }
        return;
      }
      if (!["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key))
        return;
      // The open Lamps menu keeps the arrows to itself: at its edge a press
      // stays where it is and does not jump to the page behind it.
      const inLamps = lampsOpen(),
        scope = lmNaming() ? $("#lm-names") : inLamps ? $("#lamps-menu") : $(`[data-panel="${tab}"]`),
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
      (best || (inLamps && scope.contains(current) ? current : buttons[0])).focus();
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
