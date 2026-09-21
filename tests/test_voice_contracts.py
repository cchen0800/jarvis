from __future__ import annotations

import statistics
import time
import unittest
from unittest.mock import patch

from tests import support  # must precede server/actuator imports
import server
from homectl import devmode, firetv, live, stage
from homectl.voice_intents import is_go_home_command


class VoiceFastPathContractTests(unittest.TestCase):
    HOME_PHRASES = (
        "jarvis go home",
        "go back home",
        "show the home screen",
        "open jarvis ui on the tv",
        "please load the interface",
    )

    def test_home_phrases_are_deterministic_fast_lane_commands(self) -> None:
        with patch.object(server.threading, "Thread") as thread_cls:
            for phrase in self.HOME_PHRASES:
                with self.subTest(phrase=phrase):
                    self.assertEqual(server._fast_intent(phrase, speak=False), "Home.")
                    state = stage.state()
                    # Home is the room's own deck (news, numbers, a fact, a
                    # photo), or the circle alone when there is nothing worth
                    # a card. What must not change is that a home phrase
                    # lands somewhere ambient, never on whatever Burse
                    # happened to leave up.
                    self.assertIn(state["kind"], ("cards", "idle"))
                    if state["kind"] == "cards":
                        self.assertTrue(state["payload"]["ambient"])
                    # And home never expires into something else.
                    self.assertIsNone(state["expires_at"])
            self.assertEqual(thread_cls.return_value.start.call_count,
                             len(self.HOME_PHRASES))

    def test_exact_go_home_request_never_calls_the_model(self) -> None:
        written = []
        with (patch.object(server.threading, "Thread"),
              patch.object(server.config, "update_state"),
              patch.object(server, "_schedule_room_snapshot_refresh"),
              patch.object(server.speech, "say_cached"),
              patch.object(server.convo, "_append", written.append)):
            result = server.ask("Jarvis, go home", speak=False)
        self.assertEqual(result["source"], "fast-path")
        self.assertEqual(result["answer"], "Home.")
        self.assertEqual(len(written), 1)
        self.assertEqual(written[0]["session"], "ask/fast-path")
        self.assertEqual(written[0]["heard"], "Jarvis, go home")
        self.assertEqual(written[0]["said"], "Home.")
        self.assertNotIn("reply_ms", written[0])

    def test_home_state_dispatch_has_an_instant_latency_budget(self) -> None:
        timings = []
        with patch.object(server.threading, "Thread"):
            for _ in range(100):
                started = time.perf_counter()
                server._fast_intent("jarvis go home", speak=False)
                timings.append(time.perf_counter() - started)
        p95 = statistics.quantiles(timings, n=20)[18]
        self.assertLess(p95, 0.025, f"home dispatch p95 was {p95:.3f}s")

    def test_home_acknowledgement_is_prewarmed(self) -> None:
        self.assertIn("Home.", server.FAST_SPEECH_PREWARM)

    def test_zero_percent_voice_command_means_off(self) -> None:
        with patch.object(server.lights, "set_light") as set_light:
            answer = server._fast_intent("set the lights to zero percent",
                                         speak=False)
        self.assertEqual(answer, "Lights off.")
        set_light.assert_called_once_with("all", on=False)

    def test_one_through_100_percent_voice_commands_are_exact(self) -> None:
        with patch.object(server.lights, "set_light") as set_light:
            for level in range(1, 101):
                with self.subTest(level=level):
                    set_light.reset_mock()
                    answer = server._fast_intent(
                        f"set the lights to {level} percent", speak=False)
                    self.assertEqual(answer, f"Brightness {level}.")
                    set_light.assert_called_once_with(
                        "all", on=True, brightness=level)

    def test_spoken_brightness_numbers_stay_on_the_fast_lane(self) -> None:
        examples = {"one": 1, "eleven": 11, "twenty": 20,
                    "twenty one": 21, "fifty": 50,
                    "ninety nine": 99, "one hundred": 100}
        with patch.object(server.lights, "set_light") as set_light:
            for words, level in examples.items():
                with self.subTest(words=words):
                    set_light.reset_mock()
                    answer = server._fast_intent(
                        f"set the lights to {words} percent", speak=False)
                    self.assertEqual(answer, f"Brightness {level}.")
                    set_light.assert_called_once_with(
                        "all", on=True, brightness=level)

    def test_unrelated_home_word_does_not_trigger_navigation(self) -> None:
        self.assertIsNone(server._fast_intent("how far is home", speak=False))

    def test_live_go_home_is_a_dedicated_immediate_tool(self) -> None:
        tools = live.Tools()
        expected = {"ok": True, "screen": "home"}
        with patch.object(tools, "_server_post",
                          return_value=expected) as post:
            self.assertEqual(tools.run("go_home", {}), {"result": expected})
        post.assert_called_once_with("/home", {}, timeout=5)

    def test_live_tv_schema_cannot_confuse_home_with_fire_home(self) -> None:
        declarations = live.TOOLS[1]["function_declarations"]
        by_name = {item["name"]: item for item in declarations}
        self.assertIn("go_home", by_name)
        actions = by_name["tv"]["parameters"]["properties"]["action"]["enum"]
        self.assertNotIn("home", actions)
        self.assertIn("fire_home", actions)

    def test_legacy_live_tv_home_routes_to_the_dedicated_action(self) -> None:
        tools = live.Tools()
        expected = {"ok": True, "screen": "home"}
        with patch.object(tools, "_go_home", return_value=expected) as go_home:
            self.assertEqual(tools._tv({"action": "home"}), expected)
        go_home.assert_called_once_with({})

    def test_fire_tv_launcher_requires_the_explicit_fire_home_action(self) -> None:
        tools = live.Tools()
        with (patch.object(firetv, "jarvis_home") as jarvis,
              patch.object(firetv, "home", return_value={"ok": True}) as fire_home):
            self.assertEqual(tools._tv({"action": "fire_home"}), {"ok": True})
        fire_home.assert_called_once_with()
        jarvis.assert_not_called()

    def test_room_api_tv_home_uses_the_same_jarvis_home_contract(self) -> None:
        expected = {"ok": True, "screen": "home"}
        with patch.object(server, "_go_home_action",
                          return_value=expected) as go_home:
            self.assertEqual(server._tv_action({"action": "home"}), expected)
        go_home.assert_called_once_with()

    def test_go_home_action_publishes_before_starting_tv_work(self) -> None:
        events = []
        shown = {"version": 42}
        with (patch.object(server.stage, "show",
                           side_effect=lambda *a: events.append("show") or shown),
              patch.object(server, "_tv_acted",
                           side_effect=lambda: events.append("acted")),
              patch.object(server.threading, "Thread") as thread_cls):
            thread_cls.return_value.start.side_effect = lambda: events.append("start")
            out = server._go_home_action()
        self.assertEqual(events, ["show", "acted", "start"])
        self.assertEqual(out, {"ok": True, "screen": "home",
                               "stage_version": 42, "started": True})
        # The off-thread half is _home_offthread, not _ensure_stage alone:
        # publishing state does not reach a kiosk tab that has navigated away
        # to a full page, so the browser has to be driven home as well.
        thread_cls.assert_called_once_with(target=server._home_offthread,
                                           daemon=True)

    def test_home_offthread_shows_the_tab_before_the_slow_hardware(self) -> None:
        """Order matters, and it is browser first. Swapping the tab over CDP is
        instant and is what "go home" means to Chris; the panel wake and input
        switch can take ~20 s on a cold picker walk, and usually have nothing
        to do. Doing the hardware first left the video up and read as broken."""
        order = []
        with (patch.object(server, "_ensure_stage",
                           side_effect=lambda **kw: order.append(
                               "panel" if kw.get("asked") else "panel:unasked")),
              patch.object(server.kiosk, "go_home",
                           side_effect=lambda url: order.append(f"tab:{url}"))):
            server._home_offthread()
        self.assertEqual(order, [f"tab:http://127.0.0.1:{server.PORT}/os", "panel"])

    def test_home_still_fixes_the_panel_even_if_the_browser_step_fails(self) -> None:
        """The kiosk can be down or CDP can refuse. The wake and input switch
        must still run, or "go home" leaves a dark TV on the wrong input."""
        order = []
        with (patch.object(server, "_ensure_stage",
                           side_effect=lambda **kw: order.append(
                               "panel" if kw.get("asked") else "panel:unasked")),
              patch.object(server.kiosk, "go_home",
                           side_effect=RuntimeError("kiosk down"))):
            server._home_offthread()
        # "panel", not "panel:unasked": "go home" is Chris asking, so this is
        # one of the few paths allowed to take the TV off what he is watching.
        self.assertEqual(order, ["panel"])

    def test_one_breath_home_survives_a_mangled_wake_word(self) -> None:
        self.assertTrue(is_go_home_command("trevor burrus, go home."))
        self.assertTrue(is_go_home_command("Jarvis, take me back home"))
        self.assertTrue(is_go_home_command("open the Jarvis home screen"))
        self.assertFalse(is_go_home_command("how far is home"))


class ScreenTruthContractTests(unittest.TestCase):
    """The line that rides with every question must describe the panel Chris
    is looking at, not just the stage the Mini is painting into it."""

    def setUp(self) -> None:
        devmode.reset()
        stage.show("text", {"title": "Rent", "body": "due friday"})

    def test_a_dark_panel_is_never_described_as_showing_the_stage(self) -> None:
        firetv.power(False)
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("off", line)
        self.assertNotIn("The TV is on", line)
        self.assertIn("Rent", line)          # the stage is still reported

    def test_night_mode_reads_as_one_state_not_two(self) -> None:
        stage.show("black")
        firetv.power(False)
        server._tv_observe()
        self.assertEqual(server._screen_line(),
                         "The TV is off and blacked out for night mode.")

    def test_a_live_mini_input_names_the_stage(self) -> None:
        firetv.on()
        stage.show("text", {"title": "Rent", "body": "due friday"})
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("The TV is on and showing the Mac Mini", line)
        self.assertIn("Rent", line)

    def test_another_input_says_chris_cannot_see_the_stage(self) -> None:
        firetv.on()
        firetv.switch_input("hdmi1")
        server._tv_observe()
        line = server._screen_line()
        self.assertIn("HDMI 1", line)
        self.assertIn("cannot see your stage", line)

    def test_an_unreachable_tv_reports_unknown_rather_than_guessing(self) -> None:
        with patch.object(server.firetv, "awake", return_value=None):
            server._tv_observe()
        line = server._screen_line()
        self.assertIn("unknown", line)
        self.assertNotIn("The TV is on", line)

    def test_a_stale_poll_expires_instead_of_freezing_on_old_news(self) -> None:
        firetv.on()
        server._tv_observe()
        server._TV_SEEN.update(at=time.time() - server.TV_SEEN_MAX_AGE - 1)
        self.assertIn("unknown", server._screen_line())

    def test_the_wake_watcher_is_what_keeps_the_cache_warm(self) -> None:
        firetv.power(False)
        server._TV_SEEN.update(awake=None, input=None, at=0.0)
        with patch.object(server.time, "sleep", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                server._tv_wake_worker()
        self.assertIs(server._tv_seen()["awake"], False)


if __name__ == "__main__":
    unittest.main()


class WakeClaimsTheScreenContractTests(unittest.TestCase):
    """Chris says the name most often with the TV off, and Home is where he
    interacts with Jarvis. A wake word then has to bring the screen back."""

    def setUp(self) -> None:
        devmode.reset()
        stage.show("idle")

    def _pop(self, **patches):
        with patch.object(server.ambient, "is_quiet", return_value=False):
            with patch("homectl.kiosk.mine",
                       return_value=patches.get("tab", "")):
                return server._tv_pop()

    def test_a_dark_tv_wakes_to_home(self) -> None:
        firetv.power(False)
        out = self._pop()
        self.assertTrue(out["popped"])
        self.assertTrue(out["woke"])
        self.assertEqual(stage.state()["kind"], "os")
        self.assertEqual(stage.state()["payload"], {"screen": "home"})
        tv = devmode.snapshot()["tv"]
        self.assertTrue(tv["power"])
        self.assertEqual(tv["input"], firetv.MINI_HW)

    def test_a_stale_tab_never_strands_a_dark_tv(self) -> None:
        # The kiosk browser outlives the panel, so a page Jarvis opened hours
        # ago used to veto every wake for as long as the tab stayed open.
        firetv.power(False)
        out = self._pop(tab="tab-42")
        self.assertTrue(out["popped"], out)

    def test_a_tab_he_is_reading_still_keeps_a_lit_screen(self) -> None:
        firetv.on()
        out = self._pop(tab="tab-42")
        self.assertFalse(out["popped"])
        self.assertEqual(out["why"], "a tab is open on the TV")

    def test_another_input_still_keeps_a_lit_screen(self) -> None:
        firetv.on()
        firetv.switch_input("hdmi1")
        out = self._pop()
        self.assertFalse(out["popped"])
        self.assertEqual(out["why"], "the TV is showing something else")

    def test_an_unreachable_tv_is_unknown_not_busy(self) -> None:
        with patch.object(server.firetv, "awake", return_value=None):
            out = self._pop()
        self.assertTrue(out["popped"], out)

    def test_a_blackout_stays_black_even_with_the_tv_off(self) -> None:
        firetv.power(False)
        stage.show("black")
        self.assertEqual(self._pop()["why"], "the screen is blacked out")

    def test_quiet_hours_never_light_the_room(self) -> None:
        firetv.power(False)
        with patch.object(server.ambient, "is_quiet", return_value=True):
            self.assertEqual(server._tv_pop()["why"], "quiet hours")

    def test_two_overlapping_wakes_only_walk_the_tv_once(self) -> None:
        # Two picker walks at once trade D-pad keys and land the wrong socket.
        firetv.power(False)
        server._POP_LOCK.acquire()
        try:
            self.assertEqual(self._pop()["why"], "already claiming the screen")
        finally:
            server._POP_LOCK.release()


class _FakeSoundDevice:
    """Just enough of sounddevice to exercise the output picker. The real
    module is not installed on the laptop, and the routing decision is pure
    name matching, so the device table is all the contract needs."""

    def __init__(self, names) -> None:
        self._names = list(names)
        self.opened: list["_FakeStream"] = []
        self.inits = 0
        self.close_raises = False

    def query_devices(self):
        return [{"name": n, "max_output_channels": 2} for n in self._names]

    def RawOutputStream(self, **kw):
        stream = _FakeStream(kw.get("device"), self.close_raises)
        self.opened.append(stream)
        return stream

    def _terminate(self):
        pass

    def _initialize(self):
        self.inits += 1

    @property
    def live(self):
        """The streams still able to pull from the shared buffer."""
        return [s for s in self.opened if s.running]


class _FakeStream:
    """An output stream that reports whether it is still draining."""

    def __init__(self, device, close_raises: bool) -> None:
        self.device = device
        self.running = False
        self._close_raises = close_raises

    def start(self) -> None:
        self.running = True

    def abort(self) -> None:
        self.running = False

    def close(self) -> None:
        if self._close_raises:
            raise OSError("device disappeared with the TV")
        self.running = False


class VoiceOutputRoutingContractTests(unittest.TestCase):
    """Where the voice comes out. The TV while it is showing the Mini, the
    Mac's own speaker the rest of the time, and never silence because Sound
    settings happen to point at a sleeping TV or an idle HomePod."""

    # The real name on the Mini. macOS localises it, which is exactly what
    # the English-only default used to miss.
    DEVICES = ("INSIGNIA-TV", "Mac mini\u7684\u63da\u8072\u5668", "Main Bedroom")

    def setUp(self) -> None:
        devmode.reset()
        from homectl import speech
        self.speech = speech
        speech.tv_route_changed()
        self._sd = _FakeSoundDevice(self.DEVICES)
        patcher = patch.dict("sys.modules", {"sounddevice": self._sd})
        patcher.start()
        self.addCleanup(patcher.stop)
        # devmode fakes the TV as always-ready; these tests are about the
        # real decision, so drive _tv_ready directly.
        faking = patch.object(self.speech.devmode, "faking",
                              side_effect=lambda what: what != "tv")
        faking.start()
        self.addCleanup(faking.stop)

    def _target(self, tv_ready: bool):
        with patch.object(self.speech, "_tv_ready", return_value=tv_ready):
            with patch.dict(self.speech.config.ENV,
                            {"SPEECH_DEVICE": "INSIGNIA-TV"}):
                return self.speech._output_target()

    def test_a_live_tv_gets_the_voice(self) -> None:
        idx, name = self._target(tv_ready=True)
        self.assertEqual(self.DEVICES[idx], "INSIGNIA-TV")
        self.assertEqual(name, "INSIGNIA-TV")

    def test_a_tv_that_is_off_hands_the_voice_to_the_mac(self) -> None:
        idx, name = self._target(tv_ready=False)
        self.assertEqual(self.DEVICES[idx], self.DEVICES[1])
        self.assertEqual(name, self.DEVICES[1])

    def test_an_english_only_name_would_have_missed_the_real_device(self) -> None:
        """Pins why the default matches the model name and not "Mac mini
        Speakers": the device is localised, and the English name is not a
        substring of it."""
        self.assertNotIn("mac mini speakers", self.DEVICES[1].lower())
        self.assertIn("mac mini", self.DEVICES[1].lower())

    def test_the_homepod_is_never_the_fallback(self) -> None:
        # "Main Bedroom" is the HomePod. Music lives there; the voice must not
        # wander onto it just because the TV went dark.
        _, name = self._target(tv_ready=False)
        self.assertNotEqual(name, "Main Bedroom")

    def test_a_mac_with_no_named_speaker_falls_through_to_afplay(self) -> None:
        self._sd._names = ["INSIGNIA-TV", "Main Bedroom"]
        idx, name = self._target(tv_ready=False)
        self.assertIsNone(idx)
        self.assertEqual(name, "")

    def test_the_tv_answer_is_cached_between_sentences(self) -> None:
        # Asking the panel costs two adb calls. SentenceSpeaker asks once per
        # sentence, which used to put a second of dead air between clauses.
        with patch("homectl.firetv._showing_hdmi", return_value=True) as probe:
            self.speech.tv_route_changed()
            for _ in range(5):
                self.assertTrue(self.speech._tv_ready())
        self.assertEqual(probe.call_count, 1)

    def test_a_key_sent_to_the_tv_expires_that_cache(self) -> None:
        with patch("homectl.firetv._showing_hdmi", return_value=True) as probe:
            self.speech.tv_route_changed()
            self.speech._tv_ready()
            firetv._key("KEYCODE_WAKEUP")     # the input may have just moved
            self.speech._tv_ready()
        self.assertEqual(probe.call_count, 2)


class OneVoiceOneSpeakerContractTests(unittest.TestCase):
    """Chris turned the TV off, heard the voice on the Mini, turned the TV
    back on, and got static out of both at once. Two output streams were
    alive on the one shared buffer, each playing alternate slices of the same
    line. Exactly one stream may ever be draining."""

    def setUp(self) -> None:
        devmode.reset()
        from homectl import speech
        self.speech = speech
        speech._close_stream()
        speech.tv_route_changed()
        speech._DEVICES_STALE[0] = False
        self._sd = _FakeSoundDevice(["INSIGNIA-TV", "Mac mini speakers"])
        patcher = patch.dict("sys.modules", {"sounddevice": self._sd})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(speech._close_stream)

    def test_moving_to_the_tv_kills_the_stream_on_the_mac(self) -> None:
        self.speech._out_stream(1)
        self.speech._out_stream(0)
        self.assertEqual([s.device for s in self._sd.live], [0])

    def test_a_close_that_fails_still_leaves_one_stream(self) -> None:
        # The TV's HDMI device vanishes when the panel sleeps, so close()
        # raising is the normal case, not the odd one. The old code swallowed
        # it and kept the dead stream's reference, leaving it running.
        self._sd.close_raises = True
        self.speech._out_stream(1)
        self.speech._out_stream(0)
        self.assertEqual([s.device for s in self._sd.live], [0])

    def test_a_swap_never_replays_the_old_devices_samples(self) -> None:
        self.speech._out_stream(1)
        with self.speech._OUT["lock"]:
            self.speech._OUT["buf"].extend(b"\x01\x02" * 100)
        self.speech._out_stream(0)
        with self.speech._OUT["lock"]:
            self.assertEqual(len(self.speech._OUT["buf"]), 0)

    def test_racing_threads_open_one_stream_between_them(self) -> None:
        # earcon() runs on the wake-word thread while the sentence player is
        # on its own. Both used to open a stream and both stayed alive.
        import threading
        start = threading.Barrier(6)

        def open_one(dev):
            start.wait()
            self.speech._out_stream(dev)

        threads = [threading.Thread(target=open_one, args=(i % 2,))
                   for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(self._sd.live), 1)

    def test_the_earcon_joins_the_open_stream_instead_of_choosing(self) -> None:
        # Picking a target here could move the device under a line already
        # playing, which is the swap that made the static.
        self.speech._out_stream(0)
        self.speech.earcon()
        self.assertEqual([s.device for s in self._sd.live], [0])

    def test_the_output_device_is_let_go_when_the_tv_moves(self) -> None:
        self.speech._out_stream(0)
        self.speech.tv_route_changed()
        self.speech._refresh_devices()
        self.assertEqual(self._sd.live, [])

    def test_letting_go_never_re_initialises_portaudio(self) -> None:
        # Pa_Terminate invalidates EVERY stream in the process, and ears.py
        # holds the StreamCam open in this one. Re-initialising here to
        # refresh the device table killed the microphone with `Invalid stream
        # pointer` the moment Chris turned the TV off. A stale device table is
        # the lesser problem: the voice falls back to the Mac's own speaker.
        self.speech._out_stream(0)
        self.speech.tv_route_changed()
        self.speech._refresh_devices()
        self.assertEqual(self._sd.inits, 0)

    def test_a_silent_stream_lets_go_of_the_device(self) -> None:
        # Held forever, the stream outlives the TV: the panel goes off, the
        # device is torn down under it, and what comes back is noise. Chris
        # uses the remote, which signals nothing, so time is the only release.
        self.speech._out_stream(0)
        self.speech._OUT["last"] = 0.0        # silent since the epoch
        deadline = time.time() + 4
        while self._sd.live and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual(self._sd.live, [])

    def test_a_line_still_playing_is_never_reaped(self) -> None:
        self.speech._out_stream(0)
        self.speech._OUT["last"] = 0.0
        with self.speech._OUT["lock"]:
            self.speech._OUT["buf"].extend(b"\x01\x02" * 100)
        time.sleep(2.5)
        self.assertEqual([s.device for s in self._sd.live], [0])
        with self.speech._OUT["lock"]:
            self.speech._OUT["buf"].clear()

    def test_an_unprompted_tv_answer_has_to_be_said_twice(self) -> None:
        # adb answers unreliably for seconds after Chris powers the panel on
        # with the remote. One flip used to move the voice mid-answer.
        faking = patch.object(self.speech.devmode, "faking",
                              side_effect=lambda what: what != "tv")
        faking.start()
        self.addCleanup(faking.stop)
        with patch("homectl.firetv._showing_hdmi", return_value=False):
            self.speech.tv_route_changed()
            self.assertFalse(self.speech._tv_ready())
        with patch("homectl.firetv._showing_hdmi", return_value=True):
            self.assertFalse(self.speech._tv_ready(fresh=True))
            self.assertTrue(self.speech._tv_ready(fresh=True))


class ColourIsLawContractTests(unittest.TestCase):
    """A colour Chris names is the law: the fast lane understands it, and
    nothing that borrows the lights is allowed to undo it."""

    SPOKEN = {
        "make all the lights yellow": (255, 210, 0),
        "make the lights turquoise": (64, 224, 208),
        "turn all the lights dark red": (139, 0, 0),
        "set the lights to warm white": (255, 170, 90),
        "make all the lights hot pink": (255, 105, 180),
        "jarvis make all the lights mint": (152, 255, 190),
        "make the lights burgundy please": (128, 0, 32),
        "make the lights a nice blue": (0, 0, 255),
    }

    def setUp(self) -> None:
        devmode.reset()

    def _bars(self):
        from homectl import lights
        c = lights.get_state("Chris Light Bars")["color"]
        return (c["r"], c["g"], c["b"])

    def test_every_spoken_colour_reaches_the_bulbs(self) -> None:
        for phrase, rgb in self.SPOKEN.items():
            with self.subTest(phrase=phrase):
                self.assertIsNotNone(server._fast_intent(phrase, speak=False),
                                     "fell through to the model")
                self.assertEqual(self._bars(), rgb)

    def test_a_number_is_still_brightness_not_a_colour(self) -> None:
        # The colour rule runs first and is now permissive, so it has to hand
        # anything that is not a colour back to the rules below it.
        for phrase, answer in (("set the lights to 50", "Brightness 50."),
                               ("set the lights to 50 percent", "Brightness 50."),
                               ("dim the lights", "Brightness 25."),
                               ("turn the lights off", "Lights off.")):
            with self.subTest(phrase=phrase):
                self.assertEqual(server._fast_intent(phrase, speak=False), answer)

    def test_every_borrower_hands_back_around_a_spoken_colour(self) -> None:
        # voicelight, attention, express and the sound-reactive mode all share
        # _snapshot/_restore. Whichever is holding the lights, the colour wins.
        from homectl import express, lights
        for phrase, rgb in self.SPOKEN.items():
            with self.subTest(phrase=phrase):
                devmode.reset()
                lights.set_light("all", on=True, color="warm",
                                 brightness=60, claim_look=False)
                saved = express._snapshot(["Chris Light Bars"])
                server._fast_intent(phrase, speak=False)
                express._restore(saved)
                self.assertEqual(self._bars(), rgb,
                                 "the hand-back undid a colour Chris chose")
