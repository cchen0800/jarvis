"""Stop ends an effect, and the room goes back to how it was.

Chris, 2026-10-04: "I also want the ability to pause any animation that I
send to the screen and that everything reverts back to the original state
including the lights."

What these hold. Stop ends the light pattern in the middle and puts every
light back at once, not when the pattern would have ended. A light Chris set
by hand in the middle stays his. Stop pressed while an effect is still on
its way starts no lights. The bedroom's echo stops saying the word. Each TV
page is told to stop, the phone hears what each room answered, and a guest
or another website cannot press it.
"""
from __future__ import annotations

import io
import json
import math
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, devmode, echo, fx, fxlights, lights, livingroom_gateway as gw

ROOT = Path(__file__).resolve().parent.parent
CHRIS = "chris@example.com"
AARON = "aaronmhung@gmail.com"
# Ten seconds of hits, a quarter second apart: far longer than any test waits.
LONG = [(i * 0.25, "ff2d55" if i % 2 else "1a8ed2", 100, 0.2) for i in range(40)]


def look() -> dict:
    return {d["name"]: (d["on"], tuple(d["rgb"]), d["brightness"]) for d in devmode.snapshot()["lights"]}


def warm_room() -> dict:
    devmode.reset()
    lights.clear_claims()
    for room in (config.DEFAULT_ROOM, config.LIVING_ROOM):
        lights.set_light("all", on=True, brightness=30, color="warm", room=room)
    lights.clear_claims()
    return look()


class Sink(io.BytesIO):
    def close(self) -> None:
        pass


def request(method: str, path: str, body: bytes = b"", headers: dict | None = None,
            peer: str = "127.0.0.1") -> tuple[int, dict | bytes]:
    h = object.__new__(server.Handler)
    h.wfile = Sink()
    h.rfile = io.BytesIO(body)
    h.request_version = "HTTP/1.1"
    h.requestline = f"{method} {path} HTTP/1.1"
    h.command = method
    h.path = path
    h.headers = dict({"Content-Length": str(len(body)), "Content-Type": "application/json"} if body else {},
                     **(headers or {}))
    h.client_address = (peer, 5555)
    h.close_connection = False
    h.server = None
    h._handle(method)
    head, _, out = h.wfile.getvalue().partition(b"\r\n\r\n")
    status = int(head.decode("latin-1").split("\r\n")[0].split(" ", 2)[1])
    try:
        return status, json.loads(out)
    except ValueError:
        return status, out


class TheLightsGoBackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.before = warm_room()
        p = patch.dict(fxlights.PATTERNS, {"confetti": LONG, "hearts": LONG})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: [fxlights.stop(r) for r in fxlights.ROOM])

    def test_stop_in_the_middle_puts_the_room_back_at_once(self) -> None:
        self.assertTrue(fxlights.prepare("bedroom", "confetti")()["ok"])
        time.sleep(0.4)
        self.assertNotEqual(look(), self.before, "the pattern is playing")
        t0 = time.time()
        got = fxlights.stop("bedroom")
        took = time.time() - t0
        self.assertEqual(got, {"ok": True, "stopped": True, "restored": True})
        self.assertLess(took, 2.0, "not the ten seconds the pattern had left")
        self.assertEqual(look(), self.before)
        time.sleep(0.6)
        self.assertEqual(look(), self.before, "and no later step paints over it")

    def test_stop_with_nothing_playing_changes_nothing(self) -> None:
        self.assertEqual(fxlights.stop("bedroom"), {"ok": True, "stopped": False, "restored": True})
        self.assertEqual(look(), self.before)

    def test_only_the_room_that_was_stopped(self) -> None:
        fxlights.prepare("bedroom", "confetti")()
        fxlights.prepare("living", "hearts")()
        time.sleep(0.4)
        fxlights.stop("bedroom")
        mid = look()
        bedroom = [n for n in mid if config.room_of(n) == config.DEFAULT_ROOM]
        living = [n for n in mid if config.room_of(n) == config.LIVING_ROOM]
        self.assertTrue(all(mid[n] == self.before[n] for n in bedroom))
        self.assertTrue(any(mid[n] != self.before[n] for n in living), "the living room plays on")

    def test_a_light_he_set_in_the_middle_stays_his(self) -> None:
        fxlights.prepare("bedroom", "confetti")()
        time.sleep(0.3)
        lights.set_light("Bedroom bulb", on=True, brightness=77, color="blue")
        fxlights.stop("bedroom")
        after = look()
        self.assertEqual(after["Bedroom bulb"][2], 77)
        self.assertEqual(after["Chris Light Bars"], self.before["Chris Light Bars"])

    def test_stop_before_the_lights_began_starts_none(self) -> None:
        # The room is read first and the TV is asked next. Stop pressed in
        # between must not be followed by a pattern.
        start = fxlights.prepare("bedroom", "confetti")
        time.sleep(0.02)
        fxlights.stop("bedroom")
        got = start()
        self.assertEqual(got, {"ok": False, "why": "stopped"})
        time.sleep(0.4)
        self.assertEqual(look(), self.before)
        self.assertTrue(fxlights.prepare("bedroom", "hearts")()["ok"], "and the room is free for the next one")

    def test_the_room_is_free_after_a_stop(self) -> None:
        fxlights.prepare("bedroom", "confetti")()
        time.sleep(0.2)
        fxlights.stop("bedroom")
        self.assertTrue(fxlights.prepare("bedroom", "hearts")()["ok"])


def tone(seconds: float = 0.4, rate: int = 24000):
    import numpy as np
    t = np.arange(int(rate * seconds)) / rate
    return (0.5 * np.sin(2 * math.pi * 220 * t)).astype(np.float32), rate


class TheEchoStopsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        echo.prewarm()

    def setUp(self) -> None:
        self.before = warm_room()
        self.addCleanup(echo.stop)

    def test_it_stops_saying_the_word_and_the_lights_go_back(self) -> None:
        with patch.object(echo, "_render", return_value=tone(0.4)):
            echo.start("Steven", "")
            time.sleep(0.7)                       # one or two of the eight takes
            t0 = time.time()
            got = echo.stop()
            took = time.time() - t0
        self.assertTrue(got["stopped"] and got["restored"])
        self.assertLess(took, 2.0)
        said = [s for s in devmode.snapshot()["said"] if s.get("via") == "echo"]
        self.assertLess(len(said), len(echo.STEPS), "it did not say all eight")
        bedroom = {n: v for n, v in look().items() if config.room_of(n) == config.DEFAULT_ROOM}
        self.assertEqual(bedroom, {n: self.before[n] for n in bedroom})
        self.assertTrue(echo.status().get("stopped"))
        self.assertFalse(echo.status()["running"])

    def test_stop_with_no_echo_is_nothing(self) -> None:
        echo.wait(1)
        self.assertEqual(echo.stop(), {"ok": True, "stopped": False})

    def test_the_next_echo_plays_whole(self) -> None:
        with patch.object(echo, "_render", return_value=tone(0.05)):
            echo.start("a", "")
            time.sleep(0.1)
            echo.stop()
            devmode._SAID.clear()
            echo.start("b", "")
            echo.wait()
        said = [s for s in devmode.snapshot()["said"] if s.get("via") == "echo"]
        self.assertEqual(len(said), len(echo.STEPS))


class PretendP3:
    def __init__(self, status: int = 200, answer: dict | None = None) -> None:
        self.status, self.answer, self.stops = status, answer or {"ok": True}, 0

    def fx_stop(self):
        self.stops += 1
        return self.status, json.dumps(self.answer).encode()


class EachRoomIsToldTests(unittest.TestCase):
    def setUp(self) -> None:
        self.before = warm_room()
        self.acts: list[dict] = []
        self.p3 = PretendP3()
        self.page = {"ok": True, "now": "stopped"}
        for p in (patch.dict(fxlights.PATTERNS, {"confetti": LONG}),
                  patch.object(server, "_act", side_effect=self.act),
                  patch.object(gw.Gateway, "from_file", side_effect=lambda: self.p3)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: [fxlights.stop(r) for r in fxlights.ROOM])

    def act(self, payload: dict, timeout: float | None = None) -> dict:
        self.acts.append(payload)
        return dict(self.page)

    def test_both_rooms_stop_and_the_lights_are_back(self) -> None:
        fxlights.prepare("bedroom", "confetti")()
        fxlights.prepare("living", "confetti")()
        time.sleep(0.4)
        out = server._fx_stop({"to": "both"})
        self.assertEqual((out["ok"], out["message"]), (True, "Stopped."))
        self.assertEqual(self.acts, [{"do": "tvos_fx_stop"}])
        self.assertEqual(self.p3.stops, 1)
        self.assertEqual(out["rooms"]["bedroom"]["lights"], "back")
        self.assertEqual(out["rooms"]["living"]["lights"], "back")
        self.assertEqual(look(), self.before)

    def test_no_room_named_means_both(self) -> None:
        server._fx_stop({})
        self.assertEqual((len(self.acts), self.p3.stops), (1, 1))

    def test_only_the_room_asked_for(self) -> None:
        server._fx_stop({"to": "living"})
        self.assertEqual((self.acts, self.p3.stops), ([], 1))
        with self.assertRaises(ValueError):
            server._fx_stop({"to": "garage"})

    def test_the_bedroom_echo_is_stopped_too(self) -> None:
        with patch.object(server.echo_mod, "stop", return_value={"ok": True, "stopped": True, "restored": True}) as stop:
            out = server._fx_stop({"to": "bedroom"})
        stop.assert_called_once()
        self.assertEqual(out["rooms"]["bedroom"]["lights"], "back")

    def test_a_tv_page_that_does_not_answer_is_said_and_the_lights_still_go_back(self) -> None:
        fxlights.prepare("bedroom", "confetti")()
        time.sleep(0.3)
        self.page = {"ok": False, "answered": False}
        out = server._fx_stop({"to": "bedroom"})
        self.assertFalse(out["ok"])
        self.assertIn("did not answer", out["error"])
        self.assertEqual(look(), self.before, "the lights do not wait for the page")

    def test_a_p3_that_has_no_stop_yet_is_said(self) -> None:
        self.p3 = PretendP3(404, {"error": "No such route."})
        out = server._fx_stop({"to": "both"})
        self.assertTrue(out["ok"] and out["partial"])
        self.assertEqual(out["message"], "Stopped. Living room: the P3 does not have Stop yet.")

    def test_what_the_phone_is_told(self) -> None:
        self.assertEqual(fx.stopped({"bedroom": {"ok": True}})["message"], "Stopped.")
        both_down = fx.stopped({"bedroom": {"ok": False, "why": "the TV page did not answer."},
                                "living": {"ok": False, "why": "the P3 is off or not answering"}})
        self.assertFalse(both_down["ok"])
        self.assertEqual(both_down["error"],
                         "Bedroom: the TV page did not answer. Living room: the P3 is off or not answering.")


class TheDoorTests(unittest.TestCase):
    def setUp(self) -> None:
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "_fx_stop", return_value={"ok": True, "message": "Stopped."})):
            p.start()
            self.addCleanup(p.stop)
        self.door = {"X-Forwarded-For": "203.0.113.9", server.SSO_HEADER: CHRIS}

    def test_the_phone_presses_stop(self) -> None:
        status, out = request("POST", "/fx/stop", b'{"to":"both"}', dict(self.door, **{"X-Jarvis-Remote": "1"}))
        self.assertEqual((status, out["message"]), (200, "Stopped."))
        self.assertEqual(server._fx_stop.call_args.args[0], {"to": "both"})

    def test_another_website_cannot_press_it(self) -> None:
        status, _ = request("POST", "/fx/stop", b'{"to":"both"}', self.door)
        self.assertEqual(status, 403)
        server._fx_stop.assert_not_called()

    def test_a_guest_cannot_press_it(self) -> None:
        # A guest with only the lights page. With the living room remote
        # (Aaron, 2026-10-06) Stop reaches the living room TV and no other:
        # tests/test_aaron_has_the_living_room_remote.py.
        guest = dict(self.door, **{server.SSO_HEADER: AARON, "X-Jarvis-Remote": "1"})
        with patch.object(server, "REMOTE_GUEST_EMAILS", frozenset()):
            status, _ = request("POST", "/fx/stop", b'{"to":"living"}', guest)
        self.assertEqual(status, 401)
        server._fx_stop.assert_not_called()

    def test_the_phone_cannot_post_to_the_p3_past_this_machine(self) -> None:
        self.assertIsNone(gw.remote_path("/living-room/api/fx/stop", "POST"))


class ThePagesTests(unittest.TestCase):
    def test_the_tv_script_stops_the_sound_too(self) -> None:
        script = (ROOT / "tvos" / "fx.js").read_text()
        stop = script[script.index("    stop() {"):]
        stop = stop[:stop.index("    status()")]
        for part in ("master.disconnect()", "speechSynthesis.cancel()", "src.stop()", "layers = []",
                     "canvas.remove()", "back()"):
            self.assertIn(part, stop, part)

    def test_the_bedroom_page_takes_the_act_and_tells_the_open_app(self) -> None:
        bridge = (ROOT / "tvos" / "bridge.js").read_text()
        self.assertIn("a.do==='tvos_fx_stop'", bridge)
        self.assertIn("window.jarvisFx.stop()", bridge)

    def test_the_living_room_has_the_same_stop(self) -> None:
        self.assertIn("/api/fx/stop", (ROOT / "livingroom" / "server.mjs").read_text())
        self.assertIn("async fxStop()", (ROOT / "livingroom" / "browser.mjs").read_text())

    def test_the_phone_has_one_button_for_it_in_the_intercom(self) -> None:
        page = (ROOT / "web" / "remote.html").read_text()
        settings = page[page.index('data-panel="settings"'):]
        settings = settings[:settings.index("</section>")]
        self.assertIn('id="talk-stop"', settings)
        self.assertIn(">Stop</button>", settings)
        self.assertIn("'/fx/stop'", (ROOT / "web" / "remote.js").read_text())


if __name__ == "__main__":
    unittest.main()
