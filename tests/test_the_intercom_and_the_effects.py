"""The intercom and the effects (homectl/fx.py, homectl/fxlights.py).

Chris, 2026-10-03: "an intercom feature where I can speak to either the
living room TV or my TV. Just like Apple HomePod", then "other fun little
features", and "consider using the room lights too".

What these hold. A voice clip is measured before it goes anywhere, and
silence is refused, because a microphone can open and send only zeros. The
list of effects is closed. Each TV gets the clip the way it can take it: the
bedroom an address, the living room the bytes. The phone is told what each
room answered, never that something was "sent". The lights play along and
the room comes back, a light Chris set by hand stays his, and a light that
is only on Govee's cloud is never touched. A guest and another website get
nothing.
"""
from __future__ import annotations

import base64
import io
import json
import math
import struct
import time
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile before actuator imports
import server
from homectl import config, devmode, fx, fxlights, lights, livingroom_gateway as gw

ROOT = Path(__file__).resolve().parent.parent
CHRIS = "chris@example.com"
AARON = "aaronmhung@gmail.com"


def voice(seconds: float = 1.0, amp: int = 9000) -> bytes:
    """A stand-in for what the phone records: a 220 Hz tone."""
    n = int(fx.RATE * seconds)
    return b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * 220 * i / fx.RATE)))
                    for i in range(n))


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
    h.headers = dict({"Content-Length": str(len(body))} if body else {}, **(headers or {}))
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


class PretendP3:
    """The living room's P3, as the gateway sees it."""

    def __init__(self, status: int = 200, answer: dict | None = None) -> None:
        self.status, self.answer, self.got = status, answer or {"ok": True}, []

    def fx(self, body: bytes):
        self.got.append(json.loads(body)["fx"])
        return self.status, json.dumps(self.answer).encode()


class TheClipTests(unittest.TestCase):
    def test_a_voice_is_measured(self) -> None:
        m = fx.measure(voice(1.5))
        self.assertEqual(m["seconds"], 1.5)
        self.assertEqual(len(m["peaks"]), fx.BARS)
        self.assertEqual(max(m["peaks"]), 1.0)

    def test_silence_is_refused_and_says_so(self) -> None:
        with self.assertRaisesRegex(ValueError, "silence"):
            fx.measure(bytes(fx.RATE * 2))

    def test_a_tap_is_not_a_message(self) -> None:
        for clip in (b"", voice(0.1)):
            with self.assertRaisesRegex(ValueError, "Hold the button"):
                fx.measure(clip)

    def test_longer_than_the_limit_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "longer"):
            fx.measure(bytes(fx.MAX_BYTES + 2))

    def test_the_wav_is_one_any_browser_plays(self) -> None:
        pcm = voice(0.5)
        with wave.open(io.BytesIO(fx.wav(pcm)), "rb") as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, fx.RATE))
            self.assertEqual(w.readframes(w.getnframes()), pcm)

    def test_clips_are_kept_a_short_while_and_only_a_few(self) -> None:
        now = [100.0]
        clips = fx.Clips(keep=2, seconds=60, clock=lambda: now[0])
        a, b, c = clips.put(b"a"), clips.put(b"b"), clips.put(b"c")
        self.assertIsNone(clips.get(a))
        self.assertEqual((clips.get(b), clips.get(c)), (b"b", b"c"))
        now[0] += 61
        self.assertIsNone(clips.get(c))
        self.assertIsNone(clips.get("../etc/passwd"))


class TheListIsClosedTests(unittest.TestCase):
    def test_what_the_phone_may_ask_for(self) -> None:
        self.assertEqual(fx.validate({"kind": "message", "text": "  Dinner   is ready "})["text"], "Dinner is ready")
        echo = fx.validate({"kind": "echo", "text": "/echo Steven 🔥"})
        self.assertEqual((echo["word"], echo["emoji"], echo["takes"]), ("Steven", "🔥", 8))
        self.assertEqual(fx.validate({"kind": "burst", "name": "fireworks"})["name"], "fireworks")
        self.assertEqual(fx.validate({"kind": "sound", "name": "trombone"})["name"], "trombone")

    def test_anything_else_is_refused(self) -> None:
        for bad in (None, [], {"kind": "open", "url": "https://example.com"}, {"kind": "burst", "name": "lasers"},
                    {"kind": "sound", "name": "../x"}, {"kind": "message", "text": "x" * 121},
                    {"kind": "message", "text": "   "}, {"kind": "echo", "text": ""},
                    {"kind": "intercom", "clip": {"url": "https://example.com/a.wav"}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                fx.validate(bad)

    def test_only_the_spec_goes_on(self) -> None:
        spec = fx.validate({"kind": "burst", "name": "hearts", "clip": {"url": "x"}, "draw": False, "to": "both"})
        self.assertEqual(set(spec), {"kind", "name", "id"})

    def test_each_send_has_an_id_of_its_own(self) -> None:
        a, b = (fx.validate({"kind": "burst", "name": "hearts"})["id"] for _ in range(2))
        self.assertNotEqual(a, b)

    def test_the_rooms(self) -> None:
        self.assertEqual(fx.targets("both"), ["bedroom", "living"])
        self.assertEqual(fx.targets("living"), ["living"])
        for bad in (None, "kitchen", "all"):
            with self.assertRaises(ValueError):
                fx.targets(bad)

    def test_the_tv_script_knows_every_name(self) -> None:
        script = (ROOT / "tvos" / "fx.js").read_text()
        for name in (*fx.BURSTS, *fx.SOUNDS):
            self.assertRegex(script, rf"\b{name}\(", name)
        for voice_name in fx.VOICES:
            self.assertIn(voice_name, script)

    def test_the_living_room_keeps_the_same_list(self) -> None:
        theirs = (ROOT / "livingroom" / "server.mjs").read_text()
        for names in (fx.VOICES, fx.BURSTS, fx.SOUNDS):
            self.assertIn("[" + ",".join(f"'{n}'" for n in names) + "]", theirs)


class WhatThePhoneIsToldTests(unittest.TestCase):
    def test_both_took_it(self) -> None:
        out = fx.summary({"bedroom": {"ok": True}, "living": {"ok": True}})
        self.assertEqual((out["ok"], out["message"]), (True, "On both TVs."))
        self.assertNotIn("partial", out)

    def test_one_did_not_and_it_is_named(self) -> None:
        out = fx.summary({"bedroom": {"ok": True}, "living": {"ok": False, "why": "the P3 is off or not answering"}})
        self.assertEqual(out["message"], "On the bedroom TV. Living room: the P3 is off or not answering.")
        self.assertTrue(out["ok"] and out["partial"])

    def test_none_did_is_an_error(self) -> None:
        out = fx.summary({"living": {"ok": False, "why": "the P3 is off or not answering"}})
        self.assertFalse(out["ok"])
        self.assertEqual(out["error"], "Living room: the P3 is off or not answering.")

    def test_a_dark_tv_is_said(self) -> None:
        out = fx.summary({"bedroom": {"ok": True, "note": "The bedroom TV is off, so nobody sees or hears it"}})
        self.assertIn("The bedroom TV is off", out["message"])
        self.assertTrue(out["partial"])


# A pattern short enough for a test: five hits in under a second.
QUICK = [(i * 0.15, c, 90, 0.1) for i, c in enumerate(("ff2d55", "ffd60a", "1a8ed2", "30d158", "bf5af2"))]


def quick_patterns():
    return patch.dict(fxlights.PATTERNS, {name: QUICK for name in fxlights.PATTERNS})


class ThePatternsTests(unittest.TestCase):
    def test_every_effect_has_a_pattern_in_time_order(self) -> None:
        for name in ("chime", "echo", *fx.BURSTS, *fx.SOUNDS):
            steps = fxlights.timeline(fxlights.PATTERNS[name])
            self.assertTrue(steps, name)
            self.assertEqual([s[0] for s in steps], sorted(s[0] for s in steps), name)
            self.assertTrue(all(1 <= level <= 100 for _, _, level in steps), name)
            self.assertLess(steps[-1][0], 6, name)

    def test_the_times_are_the_ones_the_tv_draws_on(self) -> None:
        script = (ROOT / "tvos" / "fx.js").read_text()
        self.assertIn("const CHIME = [0, 0.45];", script)
        self.assertIn("const ROCKETS = [0.9, 1.7, 2.5, 3.3];", script)
        self.assertEqual([round(at, 2) for at, *_ in fxlights.PATTERNS["chime"]], [0, 0.45])
        self.assertEqual([at for at, c, *_ in fxlights.PATTERNS["fireworks"] if c == "ffffff"], [0.9, 1.7, 2.5, 3.3])

class TheLightsPlayAlongTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        lights.clear_claims()
        for room in (config.DEFAULT_ROOM, config.LIVING_ROOM):
            lights.set_light("all", on=True, brightness=30, color="warm", room=room)
        lights.clear_claims()
        self.before = self.look()
        quick = quick_patterns()
        quick.start()
        self.addCleanup(quick.stop)
        self.addCleanup(lambda: [fxlights.wait(r) for r in fxlights.ROOM])

    @staticmethod
    def look() -> dict:
        return {d["name"]: (d["on"], tuple(d["rgb"]), d["brightness"]) for d in devmode.snapshot()["lights"]}

    def test_the_bedroom_plays_and_comes_back(self) -> None:
        got = fxlights.prepare("bedroom", "confetti")()
        self.assertTrue(got["ok"])
        self.assertEqual(set(got["lights"]), {"Chris Light Bars", "RGBIC TV Backlight", "Bedroom bulb"})
        time.sleep(0.3)
        mid = self.look()
        self.assertTrue(all(mid[n] != self.before[n] for n in got["lights"]), "every bedroom light moved")
        living = [n for n in mid if config.room_of(n) == config.LIVING_ROOM]
        self.assertTrue(living and all(mid[n] == self.before[n] for n in living), "the living room stayed as it was")
        fxlights.wait("bedroom")
        self.assertEqual(self.look(), self.before)

    def test_a_light_he_set_in_the_middle_stays_his(self) -> None:
        fxlights.prepare("bedroom", "fireworks")()
        time.sleep(0.3)
        lights.set_light("Bedroom bulb", on=True, brightness=77, color="blue")
        fxlights.wait("bedroom")
        after = self.look()
        self.assertEqual(after["Chris Light Bars"], self.before["Chris Light Bars"])
        self.assertEqual(after["Bedroom bulb"][2], 77, "his brightness was not painted over")
        self.assertNotEqual(after["Bedroom bulb"][1], self.before["Bedroom bulb"][1], "nor was his blue put back to warm")

    def test_a_step_that_lands_on_his_command_is_undone(self) -> None:
        support.skip_if_the_clock_stretches(self)
        # lights.set_light changes the light and writes the claim a moment
        # later. A step of the pattern in between painted over his light, and
        # then nothing put it right (a full run of the suite caught it,
        # 2026-10-03). Here the two halves are a quarter second apart.
        bulb = next(t for t in fxlights.targets("bedroom") if t["name"] == "Bedroom bulb")
        ask = {"on": True, "brightness": 77, "color": "blue"}
        for when in (0.2, 0.62):                      # mid-pattern, and on its last step
            with self.subTest(when=when):
                lights.clear_claims()
                fxlights.prepare("bedroom", "fireworks")()
                time.sleep(when)
                lights.apply(bulb, **ask)
                time.sleep(0.12)
                self.assertNotEqual(self.look()["Bedroom bulb"][2], 77, "a step did land on it")
                lights.claim(["Bedroom bulb"], look=ask)
                fxlights.wait("bedroom")
                self.assertEqual(self.look()["Bedroom bulb"][2], 77)
                lights.set_light("Bedroom bulb", on=True, brightness=30, color="warm", claim_look=False)

    def test_one_at_a_time_in_a_room(self) -> None:
        self.assertTrue(fxlights.prepare("bedroom", "hearts")()["ok"])
        second = fxlights.prepare("bedroom", "confetti")()
        self.assertFalse(second["ok"])
        self.assertIn("still playing", second["why"])
        self.assertTrue(fxlights.prepare("living", "confetti")()["ok"], "the other room is free")

    def test_a_cloud_light_and_a_plug_never_play(self) -> None:
        room = [{"name": "Living room lamp", "transport": "cloud", "driver": "govee"},
                {"name": "living room TV light", "transport": "lan", "ip": "192.0.2.9", "driver": "govee"},
                {"name": "Living room ikea lamp", "transport": "lan", "driver": "kasa"}]
        with patch.object(devmode, "faking", return_value=False), \
                patch.object(lights, "inventory", return_value=room):
            self.assertEqual([t["name"] for t in fxlights.targets("living")], ["living room TV light"])

    def test_no_pattern_while_a_light_show_has_the_lights(self) -> None:
        with patch.object(fxlights.lightshow, "showing", return_value=True):
            got = fxlights.prepare("bedroom", "confetti")()
        self.assertFalse(got["ok"])
        self.assertEqual(self.look(), self.before)

    def test_a_tv_that_refused_starts_no_lights(self) -> None:
        start = fxlights.prepare("bedroom", "confetti")
        start.cancel()
        self.assertTrue(fxlights.prepare("bedroom", "hearts")()["ok"], "the room was handed back")


class EachTvGetsItTests(unittest.TestCase):
    def setUp(self) -> None:
        devmode.reset()
        self.acts: list[dict] = []
        self.p3 = PretendP3()
        for p in (quick_patterns(),
                  patch.object(server, "_act", side_effect=self.act),
                  patch.object(gw.Gateway, "from_file", return_value=self.p3),
                  patch.object(server, "_bedroom_misses", return_value=None),
                  patch.object(server.echo_mod, "start", return_value={"takes": 8, "seconds": 7.9})):
            self.started = p.start()
            self.addCleanup(p.stop)
        self.addCleanup(lambda: [fxlights.wait(r) for r in fxlights.ROOM])

    def act(self, payload: dict, timeout: float | None = None) -> dict:
        self.acts.append(payload)
        return {"ok": True, "now": "audio running"}

    def test_the_bedroom_gets_an_address_and_the_living_room_the_bytes(self) -> None:
        pcm = voice(1.0)
        out = server._intercom_send(pcm, "both", "robot")
        self.assertEqual(out["message"], "On both TVs.")
        mine = self.acts[0]["fx"]
        self.assertEqual((self.acts[0]["do"], mine["kind"], mine["voice"]), ("tvos_fx", "intercom", "robot"))
        clip_id = mine["clip"]["url"].removeprefix("/intercom/clip?id=")
        self.assertEqual(server._FX_CLIPS.get(clip_id), fx.wav(pcm))
        theirs = self.p3.got[0]
        self.assertEqual(base64.b64decode(theirs["clip"]["b64"]), fx.wav(pcm))
        self.assertEqual(theirs["id"], mine["id"])

    def test_only_the_room_asked_for(self) -> None:
        server._fx_action({"to": "living", "kind": "burst", "name": "hearts"})
        self.assertEqual((len(self.acts), len(self.p3.got)), (0, 1))
        server._fx_action({"to": "bedroom", "kind": "sound", "name": "airhorn"})
        self.assertEqual((len(self.acts), len(self.p3.got)), (1, 1))

    def test_a_bad_room_or_voice_moves_nothing(self) -> None:
        for to, who in (("attic", "normal"), ("both", "opera")):
            with self.assertRaises(ValueError):
                server._intercom_send(voice(), to, who)
        with self.assertRaises(ValueError):
            server._intercom_send(bytes(fx.RATE * 2), "both", "normal")
        self.assertEqual((self.acts, self.p3.got), ([], []))

    def test_the_echo_keeps_the_bedroom_voice_and_the_browser_speaks_next_door(self) -> None:
        out = server._fx_action({"to": "both", "kind": "echo", "text": "Steven 🔥"})
        self.assertTrue(out["ok"])
        self.assertIs(self.acts[0]["fx"]["speak"], False)
        self.assertIs(self.p3.got[0]["speak"], True)
        self.started.assert_called_once_with("Steven", "🔥")

    def test_a_tv_page_that_does_not_answer_is_said(self) -> None:
        with patch.object(server, "_act", return_value={"ok": False, "answered": False}):
            out = server._fx_action({"to": "bedroom", "kind": "burst", "name": "confetti"})
        self.assertFalse(out["ok"])
        self.assertIn("did not answer", out["error"])
        self.assertTrue(fxlights.prepare("bedroom", "hearts")()["ok"], "its lights were handed back")
        fxlights.wait("bedroom")

    def test_a_p3_without_the_new_files_is_said(self) -> None:
        self.p3.status, self.p3.answer = 404, {"error": "No such route."}
        out = server._fx_action({"to": "both", "kind": "burst", "name": "confetti"})
        self.assertTrue(out["ok"] and out["partial"])
        self.assertIn("Living room: the P3 does not have the intercom files yet", out["message"])

    def test_no_gateway_is_said(self) -> None:
        with patch.object(gw.Gateway, "from_file", return_value=None):
            out = server._fx_action({"to": "living", "kind": "sound", "name": "applause"})
        self.assertEqual(out["error"], "Living room: the living room connection is not set up.")

    def test_a_dark_bedroom_tv_is_said_and_never_woken(self) -> None:
        with patch.object(server, "_bedroom_misses", return_value="The bedroom TV is off, so nobody sees or hears it"), \
                patch.object(server.firetv, "power") as power, patch.object(server.firetv, "switch_input") as switch:
            out = server._fx_action({"to": "bedroom", "kind": "message", "text": "Dinner is ready"})
        self.assertEqual(out["message"], "On the bedroom TV. The bedroom TV is off, so nobody sees or hears it.")
        power.assert_not_called()
        switch.assert_not_called()

    def test_a_page_with_no_sound_is_said(self) -> None:
        with patch.object(server, "_act", return_value={"ok": True, "now": "audio suspended"}):
            out = server._fx_action({"to": "bedroom", "kind": "sound", "name": "rimshot"})
        self.assertIn("could not play sound", out["message"])

    def test_the_lights_wait_for_the_tv(self) -> None:
        seen = {}

        def act(payload: dict, timeout: float | None = None) -> dict:
            seen["busy_while_the_tv_starts"] = "bedroom" in fxlights._busy
            seen["moved_before_the_tv"] = any(d["brightness"] != 30 for d in devmode.snapshot()["lights"]
                                              if config.room_of(d["name"]) == config.DEFAULT_ROOM)
            return {"ok": True, "now": "audio running"}

        lights.set_light("all", on=True, brightness=30, color="warm")
        with patch.object(server, "_act", side_effect=act):
            out = server._fx_action({"to": "bedroom", "kind": "burst", "name": "fireworks"})
        self.assertTrue(out["rooms"]["bedroom"]["lights"]["ok"])
        self.assertEqual(seen, {"busy_while_the_tv_starts": True, "moved_before_the_tv": False})


class TheDoorTests(unittest.TestCase):
    def setUp(self) -> None:
        for p in (patch.object(server, "sso_emails", return_value=frozenset({CHRIS, AARON})),
                  patch.object(server, "_intercom_send", return_value={"ok": True, "message": "On both TVs."}),
                  patch.object(server, "_fx_action", return_value={"ok": True, "message": "On both TVs."})):
            p.start()
            self.addCleanup(p.stop)
        self.door = {"X-Forwarded-For": "203.0.113.9", server.SSO_HEADER: CHRIS}

    def test_the_phone_posts_what_it_recorded(self) -> None:
        status, out = request("POST", "/intercom?to=both&voice=giant", voice(0.5),
                              dict(self.door, **{"X-Jarvis-Remote": "1"}))
        self.assertEqual((status, out["message"]), (200, "On both TVs."))
        server._intercom_send.assert_called_once()
        self.assertEqual(server._intercom_send.call_args.args[1:], ("both", "giant"))

    def test_another_website_cannot_use_his_login(self) -> None:
        for path, body in (("/intercom?to=both", voice(0.5)), ("/fx", b'{"to":"both","kind":"burst","name":"confetti"}')):
            status, out = request("POST", path, body, self.door)
            self.assertEqual(status, 403, path)
        server._intercom_send.assert_not_called()
        server._fx_action.assert_not_called()

    def test_a_guest_gets_nothing(self) -> None:
        # A guest with only the lights page. With the living room remote
        # (Aaron, 2026-10-06) these reach the living room TV and no other:
        # tests/test_aaron_has_the_living_room_remote.py.
        guest = dict(self.door, **{server.SSO_HEADER: AARON, "X-Jarvis-Remote": "1"})
        with patch.object(server, "REMOTE_GUEST_EMAILS", frozenset()):
            for method, path, body in (("POST", "/intercom?to=living", voice(0.5)),
                                       ("POST", "/fx", b'{"to":"living","kind":"burst","name":"confetti"}'),
                                       ("GET", "/intercom/clip?id=abc", b"")):
                status, _ = request(method, path, body, guest)
                self.assertEqual(status, 401, path)
        # The clip the bedroom TV plays stays shut to him with the remote too.
        status, _ = request("GET", "/intercom/clip?id=abc", b"", guest)
        self.assertEqual(status, 401)

    def test_a_stranger_on_the_wifi_gets_nothing(self) -> None:
        with patch.object(server, "TOKEN", "the-real-token"):
            status, _ = request("POST", "/intercom?to=both", voice(0.5), peer="192.168.1.77")
            self.assertEqual(status, 401)
            status, _ = request("GET", "/intercom/clip?id=abc", peer="192.168.1.77")
            self.assertEqual(status, 401)

    def test_too_long_is_refused_before_it_is_read(self) -> None:
        with patch.object(server, "TOKEN", ""):       # the machine itself, as the TV app is
            status, out = request("POST", "/intercom?to=both", b"x", {"Content-Length": str(fx.MAX_BYTES + 2)})
        self.assertEqual(status, 413)

    def test_the_tv_page_fetches_its_clip_once_known(self) -> None:
        clip_id = server._FX_CLIPS.put(fx.wav(voice(0.5)))
        with patch.object(server, "TOKEN", ""):
            status, body = request("GET", f"/intercom/clip?id={clip_id}")
            self.assertEqual(status, 200)
            self.assertEqual(body[:4], b"RIFF")
            self.assertEqual(request("GET", "/intercom/clip?id=nope")[0], 404)

    def test_the_phone_cannot_post_to_the_p3_past_this_machine(self) -> None:
        self.assertIsNone(gw.remote_path("/living-room/api/fx", "POST"))

    def test_the_tv_page_and_the_phone_page_carry_it(self) -> None:
        self.assertIn("/tvos/fx.js", server.TVOS_ASSETS)
        self.assertIn("fx.js", (ROOT / "tvos" / "home.html").read_text())
        self.assertIn("tvos_fx", (ROOT / "tvos" / "bridge.js").read_text())
        # Chris, 2026-10-03: "don't add it as a tab add it in the settings
        # tab". The intercom is the first thing in Settings, and the bar has
        # no tab of its own for it.
        page = (ROOT / "web" / "remote.html").read_text()
        settings = page[page.index('data-panel="settings"'):]
        settings = settings[:settings.index("</section>")]
        for part in ('id="talk-hold"', 'id="talk-to"', 'id="talk-voices"', 'id="talk-form"',
                     'id="talk-echo"', 'id="talk-bursts"', 'id="talk-sounds"'):
            self.assertIn(part, settings)
        self.assertLess(settings.index("<h2>Intercom</h2>"), settings.index("<h2>Scenes</h2>"))
        self.assertNotIn('data-tab="talk"', page)
        self.assertNotIn('data-panel="talk"', page)


if __name__ == "__main__":
    unittest.main()
