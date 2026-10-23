#!/usr/bin/env python3
"""Validate and QA every action Jarvis can call.

Jarvis reaches the room through the `mcp__home` toolset (brain.py). This walks
that whole surface, every tool and every sub-action, against the dev simulator,
and prints a pass/fail table. `display` rides the real HTTP path to a server
this script boots on a scratch port, so the tool's own wire format is tested,
not just the stage code underneath it.

    python3 tools/qa_actions.py

Exit code is the number of failures, so CI can gate on it.
"""
from __future__ import annotations

import http.server
import json
import re
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import support  # noqa: E402  sets JARVIS_PROFILE=dev, asserts sim
from homectl import (config, devmode, express as express_mod, firetv,  # noqa: E402
                     lights, scenes)
import server  # noqa: E402

# The exact tools Jarvis is allowed, straight from brain.py, minus say, which
# is disallowed there. This is the contract this file promises to cover.
JARVIS_TOOLS = ("list_lights", "light_state", "display", "music", "tv",
                "set_light", "list_scenes", "apply_scene", "express",
                "light_show", "tv_glow", "list_speakers", "cloud_quota")
JARVIS_BLOCKED = ("say",)


# --- results ---------------------------------------------------------------
PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
_rows: list[tuple[str, str, str, str]] = []


def record(tool: str, action: str, status: str, note: str = "") -> None:
    _rows.append((tool, action, status, note))


def check(tool: str, action: str, fn, *, expect=None) -> None:
    """Run one action. PASS unless it raises or expect(result) is falsy."""
    try:
        result = fn()
        if expect is not None and not expect(result):
            record(tool, action, FAIL, f"unexpected result: {str(result)[:80]}")
            return
        note = str(result)[:70] if result is not None else ""
        record(tool, action, PASS, note.replace("\n", " "))
    except Exception as e:
        record(tool, action, FAIL, f"{type(e).__name__}: {e}".replace("\n", " "))


def until(condition, timeout: float, step: float = 0.02) -> bool:
    """Wait for condition() to come true. False if it never does.

    A fixed sleep was a flake here. Anything that runs on its own thread --
    a light show painting frames, the room being handed back afterwards --
    takes as long as the machine gives it, and a full-suite run does not give
    much. This asserts the same thing and only waits when it has to, so the
    healthy walk gets faster, not slower."""
    deadline = time.time() + timeout
    while True:
        if condition():
            return True
        if time.time() >= deadline:
            return False
        time.sleep(step)


# --- a real server on a scratch port, so display's HTTP path is exercised ---
def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def boot_server() -> "http.server.ThreadingHTTPServer":
    port = _free_port()
    # display() reads this to build its POST URL.
    config.ENV["HOMECTL_PORT"] = str(port)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def call_display(kind: str, content: str = "", title: str = "") -> dict:
    """A faithful copy of mcp_server.display's wire format."""
    body = {"kind": kind, "title": title}
    body[{"html": "html", "image": "src", "url": "src"}.get(kind, "body")] = content
    port = config.ENV.get("HOMECTL_PORT", "18130")
    # Send the token. The old comment here said auth is open under the dev
    # profile, which is only true on a machine whose .env has no
    # HOMECTL_TOKEN in it. Chris's laptop has one, so every display action
    # failed 401 and ./qa.py was red for a reason that was not about Jarvis.
    headers = {"Content-Type": "application/json"}
    token = config.ENV.get("HOMECTL_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}/tv/show",
        data=json.dumps(body).encode(),
        headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


# --- the walk --------------------------------------------------------------
def qa_lights() -> None:
    devmode.reset()
    names = [d["name"] for d in lights.inventory()]
    check("list_lights", "-", lambda: lights.inventory(),
          expect=lambda r: isinstance(r, list) and len(r) > 0)
    check("light_state", names[0], lambda: lights.get_state(names[0]),
          expect=lambda r: "on" in r)
    cases = {
        "on=True": dict(name="all", on=True),
        "on=False": dict(name="all", on=False),
        "brightness=50": dict(name=names[0], brightness=50),
        "brightness=0 (off)": dict(name=names[0], brightness=0),
        "color=red": dict(name=names[0], color="red"),
        "color=#00ff88": dict(name=names[0], color="#00ff88"),
        "color=10,20,30": dict(name=names[0], color="10,20,30"),
        "color_temp=3000K": dict(name=names[0], color_temp=3000),
    }
    for label, kw in cases.items():
        check("set_light", label, lambda kw=kw: lights.set_light(**kw),
              expect=lambda r: r.get("ok") is not False)
    # A stateful sanity assertion, not just "did not raise".
    lights.set_light("all", on=False)
    check("set_light", "all off -> every light off", lambda: None,
          expect=lambda _: all(not d["on"] for d in devmode.snapshot()["lights"]))


def qa_scenes() -> None:
    check("list_scenes", "-", lambda: scenes.list_scenes(),
          expect=lambda r: isinstance(r, list))
    for sc in scenes.list_scenes():
        name = sc["name"]
        check("apply_scene", name, lambda name=name: scenes.apply_scene(name),
              expect=lambda r: r.get("ok") is not False)


def qa_express() -> None:
    devmode.reset()
    for state in express_mod.STATES:
        check("express", state,
              lambda state=state: express_mod.express(state, hold=0.0),
              expect=lambda r: r.get("ok") is not False)
    check("express", "unknown -> error",
          lambda: express_mod.express("banana", hold=0.0),
          expect=lambda r: False)  # should raise; check() turns raise into PASS
    # invert: a raise is the correct behaviour here
    if _rows and _rows[-1][2] == FAIL and "Unknown state" in _rows[-1][3]:
        _rows[-1] = ("express", "unknown -> raises", PASS, "rejected as designed")


def qa_lightshow() -> None:
    """Every show paints the simulated room and then hands it back.

    Three things have to hold, and each waits for its own moment rather than
    sharing one sleep: the show paints at least one frame, the room actually
    looks different while it runs, and the room is exactly back to the
    starting look once it is stopped. A show that never paints, or never
    hands the room back, still fails -- it just takes the slow machine's
    word for when to look, instead of guessing."""
    from homectl import lightshow

    def look() -> dict:
        return {d["name"]: (d["on"], d["rgb"], d["brightness"])
                for d in devmode.snapshot()["lights"]}

    devmode.reset()
    lights.set_light("all", on=True, brightness=40, color="warm")
    before = look()
    for name in lightshow.SHOWS:
        def run(name=name):
            out = lightshow.start(name, seconds=lightshow.MIN_S)
            seen: dict = {"frames": 0, "moved": False}

            def painting() -> bool:
                seen["frames"] = lightshow.status().get("frames", 0)
                seen["moved"] = look() != before
                return seen["frames"] > 0 and seen["moved"]

            # Well under MIN_S: past that the show ends on its own and puts
            # the room back, and we would be watching a restored room for a
            # change that already came and went.
            until(painting, 2.0)
            lightshow.stop()
            # stop() joins the thread that restores, so the room is usually
            # back the moment it returns. A late frame or a slow join can
            # land after it, and that is a hand-back that arrived, not one
            # that never came.
            restored = until(lambda: look() == before, 5.0)
            return {"ok": bool(out.get("ok")) and seen["frames"] > 0
                    and seen["moved"] and restored,
                    "frames": seen["frames"], "moved": seen["moved"],
                    "restored": restored}
        check("light_show", name, run, expect=lambda r: r["ok"])
    check("light_show", "stop when idle -> not running",
          lambda: lightshow.stop(), expect=lambda r: r.get("was_running") is False)
    check("light_show", "unknown -> raises",
          lambda: lightshow.start("juggling"), expect=lambda r: False)
    if _rows[-1][2] == FAIL and "No show called" in _rows[-1][3]:
        _rows[-1] = ("light_show", "unknown -> raises", PASS, "rejected as designed")


def qa_glow() -> None:
    """The backlight takes the picture's colour while the setting is on, and
    goes back when it is off."""
    from unittest import mock
    from homectl import glow, settings
    devmode.reset()
    glow.reset()
    before = settings.get("glow")
    try:
        lights.set_light("all", on=True, brightness=40, color="warm")
        lights.clear_claims()
        settings.update({"glow": True})
        # This is an actuator contract walk, not a voice-light integration
        # test. A real speaking flag may be fresh because another suite test
        # just talked, so hold that independent borrower out of the result.
        with mock.patch("homectl.express._voice_flag_fresh", return_value=False):
            check("tv_glow", "on -> the backlight is tinted",
                  lambda: glow.on_ack("ff0000"),
                  expect=lambda r: r["glow"] == "painted" and r["lights"])
            check("tv_glow", "same colour again -> held",
                  lambda: glow.on_ack("ff0000"),
                  expect=lambda r: r["glow"] == "held")
        settings.update({"glow": False})
        check("tv_glow", "off -> put back",
              lambda: glow.on_ack("ff0000"), expect=lambda r: r["glow"] == "off")
    finally:
        settings.update({"glow": before})
        glow.reset()


def qa_music() -> None:
    from homectl import spotify as sp
    devmode.reset()
    cases = {
        "play frank ocean": lambda: sp.play(query="frank ocean"),
        "playlist Deep Focus": lambda: sp.play(playlist="Deep Focus"),
        "podcast the daily": lambda: sp.play_show("the daily"),
        "resume": lambda: sp.play(),
        "pause": lambda: sp.pause(),
        "next": lambda: sp.skip(),
        "previous": lambda: sp.skip(back=True),
        "volume 40": lambda: sp.set_volume(40),
        "current": lambda: sp.current(),
        "devices": lambda: sp.devices(),
        "playlists": lambda: sp.my_playlists(),
    }
    for label, fn in cases.items():
        check("music", label, fn, expect=lambda r: r is not None)


def qa_tv() -> None:
    devmode.reset()
    check("tv", "status", lambda: firetv.status(),
          expect=lambda r: "reachable" in r)
    check("tv", "on -> mini input",
          lambda: firetv.on(),
          expect=lambda r: r.get("ok") and devmode.snapshot()["tv"]["power"]
          and devmode.snapshot()["tv"]["input"] == firetv.MINI_HW)
    check("tv", "off -> standby", lambda: firetv.power(False),
          expect=lambda r: not devmode.snapshot()["tv"]["power"])
    firetv.power(True)
    check("tv", "home", lambda: firetv.home(), expect=lambda r: r.get("ok"))
    for which in ("mini", "hdmi1", "hdmi2", "hdmi3"):
        check("tv", f"input {which}",
              lambda which=which: firetv.switch_input(which, asked=True),
              expect=lambda r: r.get("ok") is not False)
    for app in ("spotify", "netflix", "youtube", "hulu", "disney"):
        check("tv", f"app {app}", lambda app=app: firetv.launch(app),
              expect=lambda r: r.get("ok"))
    check("tv", "app unknown -> raises",
          lambda: firetv.launch("solitaire"), expect=lambda r: False)
    if _rows[-1][2] == FAIL and "Unknown app" in _rows[-1][3]:
        _rows[-1] = ("tv", "app unknown -> raises", PASS, "rejected as designed")
    for v in ("up", "down", "mute"):
        check("tv", f"volume {v}", lambda v=v: firetv.volume(v),
              expect=lambda r: r.get("ok"))
    check("tv", "brightness read", lambda: firetv.brightness(),
          expect=lambda r: "brightness" in r)
    check("tv", "brightness set 102", lambda: firetv.brightness(102),
          expect=lambda r: r.get("brightness") == 102)
    # The kiosk is retired, so the page is refused, and the pretend TV says
    # so too rather than drawing a page the real room cannot open.
    from homectl import kiosk
    check("tv", "page (url)",
          lambda: firetv.show_page("http://127.0.0.1/x", asked=True),
          expect=lambda r: r.get("ok") if kiosk.ENABLED
          else "retired" in (r.get("why") or ""))
    check("tv", "page_close", lambda: firetv.close_page(),
          expect=lambda r: r.get("ok"))


def qa_display() -> None:
    devmode.reset()
    from homectl import stage
    # kind -> the stage kind(s) we expect to read back after the call.
    cases = [
        ("text", "The rent is due", "Rent", "text"),
        ("html", "<h1 style='color:#0ff'>hi</h1>", "", "html"),
        # A one pixel PNG, inline. The old placeholder was a local address
        # nothing serves, which passed only because nothing checked it; a
        # contract test that asserts a picture went up should use one that
        # exists, and should not need the network to say so.
        ("image", "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABC"
                  "AYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5E"
                  "rkJggg==", "", "image"),
        ("url", "http://127.0.0.1/page", "", "url"),
        ("dashboard", "", "", "dashboard"),
        ("black", "", "", "black"),
        ("face", "", "", "face"),
        # Clear hands the screen back to home, and home is not always empty.
        # The ambient deck carries whatever Burse is currently noticing, so a
        # cleared screen reads as "cards" whenever there is anything to show
        # and "idle" only when there is not. Both mean the same thing: nothing
        # is being held on the screen any more.
        ("clear", "", "", ("idle", "cards")),
    ]
    for kind, content, title, want in cases:
        def run(kind=kind, content=content, title=title, want=want):
            call_display(kind, content, title)
            got = stage.state().get("kind")
            ok = got in want if isinstance(want, tuple) else got == want
            if not ok:
                raise AssertionError(f"stage is {got!r}, expected {want!r}")
            return f"stage -> {got}"
        check("display", kind, run, expect=lambda r: True)


def qa_readonly_and_blocked() -> None:
    from homectl import cloud
    check("cloud_quota", "-", lambda: cloud.usage_today(),
          expect=lambda r: "remaining" in r and "limit" in r)
    # list_speakers is a live AirPlay scan (pyatv), never simulated. Off the
    # bedroom LAN there is nothing to find, so this is a SKIP, not a failure.
    try:
        import pyatv  # noqa: F401
        from homectl import speech
        check("list_speakers", "-", lambda: speech.speakers(),
              expect=lambda r: isinstance(r, list))
    except Exception:
        record("list_speakers", "-", SKIP, "pyatv/LAN not present on this host")
    # say is on Jarvis's disallowed list. Prove the wiring still says so. Read
    # the source, not _options(): the SDK it imports is Mini-only, absent here.
    brain_src = (ROOT / "brain.py").read_text()
    m = re.search(r"disallowed_tools\s*=\s*\[([^\]]*)\]", brain_src)
    blocked = bool(m) and "mcp__home__say" in m.group(1)
    record("say", "blocked for Jarvis",
           PASS if blocked else FAIL,
           "in brain.py disallowed_tools" if blocked else "NOT disallowed")


def qa_contract() -> None:
    """Guard against drift: the tools Jarvis is handed, and the tools the MCP
    server defines, must be exactly the set this file walks."""
    src = (ROOT / "mcp_server.py").read_text()
    defined = set(re.findall(r"@mcp\.tool\(\)\s*\ndef (\w+)\(", src))
    expected = set(JARVIS_TOOLS) | set(JARVIS_BLOCKED) | {"list_speakers"}
    missing = expected - defined
    record("contract", "every tool defined in mcp_server.py",
           PASS if not missing else FAIL,
           "ok" if not missing else f"missing {missing}")
    brain_src = (ROOT / "brain.py").read_text()
    ok_home = "mcp__home" in brain_src and "mcp__home__say" in brain_src
    record("contract", "brain grants mcp__home, blocks say",
           PASS if ok_home else FAIL, "brain.py allowed/disallowed lists")


def run() -> list[tuple[str, str, str, str]]:
    """Walk every action once and return the result rows. Boots and tears down
    its own server so both the CLI and the test suite can call it."""
    _rows.clear()
    srv = boot_server()
    try:
        qa_contract()
        qa_lights()
        qa_scenes()
        qa_express()
        qa_lightshow()
        qa_glow()
        qa_music()
        qa_tv()
        qa_display()
        qa_readonly_and_blocked()
    finally:
        srv.shutdown()
        srv.server_close()
    return list(_rows)


def main() -> int:
    try:
        run()
    except Exception:
        traceback.print_exc()

    width = max(len(t) for t, *_ in _rows)
    awidth = max(len(a) for _, a, *_ in _rows)
    fails = skips = 0
    print(f"\nJarvis action QA  (dev simulator, profile={config.ENV.get('JARVIS_PROFILE')})\n")
    for tool, action, status, note in _rows:
        if status == FAIL:
            fails += 1
        if status == SKIP:
            skips += 1
        mark = {"PASS": "ok ", "FAIL": "XX ", "SKIP": "-- "}[status]
        print(f"  {mark} {tool:<{width}}  {action:<{awidth}}  {note}")
    total = len(_rows)
    print(f"\n  {total - fails - skips}/{total} passed, "
          f"{fails} failed, {skips} skipped.")
    if devmode.ACTIVE:
        print("  Simulated room only; no real lights, TV, or music moved.")
    return fails


if __name__ == "__main__":
    sys.exit(main())
