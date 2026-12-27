"""Focused unit tests for the YouTube, UX, and reliability deep-dive fixes."""
from __future__ import annotations

import asyncio
import json
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

from tests import support  # noqa: F401  dev profile before actuator imports
from tests.test_aaron_has_the_living_room_remote import AARON, CHRIS, ask
import server
import watchdog
from homectl import (
    autofull,
    bedroomhold,
    house_guests,
    island_friends,
    livingroom_gateway as gw,
    matter,
    rtc,
    tvos,
    wake,
    ytsearch,
)

VID = "s3iVFJoxrYc"
URL = "https://www.youtube.com/watch?v=" + VID
GUEST = "guest.deepdive@gmail.com"


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeChannel:
    def __init__(self):
        self.readyState = "open"
        self.sent = []

    def send(self, text):
        self.sent.append(json.loads(text))


class AutofullTests(unittest.TestCase):
    def setUp(self):
        autofull._RUN.clear()
        self.addCleanup(autofull._RUN.clear)

    def test_skips_pre_roll_ad_then_presses_when_video_plays(self):
        clock, presses = Clock(), []
        full = {"on": False}

        def read():
            if clock.t < 2.0:
                return {"ok": True, "found": True, "url": URL, "paused": False, "ad": True}
            return {"ok": True, "found": True, "url": URL, "paused": False, "ad": False, "fullscreen": full["on"]}

        def press():
            presses.append(clock.t)
            full["on"] = True

        autofull._RUN["bedroom"] = VID
        why = autofull.run("bedroom", VID, read, press, sleep=clock.sleep, now=clock.now)
        self.assertEqual(why, "full")
        self.assertEqual(len(presses), 1)
        self.assertGreaterEqual(presses[0], 2.0 + autofull.FULL_PLAYED_S)

    def test_empty_read_does_not_reset_playing_since(self):
        clock, presses = Clock(), []
        calls = {"n": 0}
        full = {"on": False}

        def read():
            calls["n"] += 1
            if calls["n"] == 2:
                return {}
            return {"ok": True, "found": True, "url": URL, "paused": False, "fullscreen": full["on"]}

        def press():
            presses.append(clock.t)
            full["on"] = True

        autofull._RUN["bedroom"] = VID
        why = autofull.run("bedroom", VID, read, press, sleep=clock.sleep, now=clock.now)
        self.assertEqual(why, "full")
        self.assertEqual(len(presses), 1)
        self.assertLessEqual(presses[0], autofull.FULL_PLAYED_S + 0.5)


class TvosTests(unittest.TestCase):
    def test_launch_resume_triggers_autofull(self):
        from tests.test_the_tv_os_remote import FakeHands, remote as make
        hands = FakeHands()
        r = make(hands)
        r.recent.place("youtube", URL, "My Video", at=45, length=300, video=True)
        with patch.object(autofull, "follow") as follow:
            r.run_all([{"type": "launch", "service": "youtube", "resume": True}])
        follow.assert_called_once()
        self.assertEqual(follow.call_args[0][0], "bedroom")
        self.assertIn(VID, follow.call_args[0][1])

    def test_fullscreen_surfaces_real_error(self):
        from tests.test_the_tv_os_remote import FakeHands, remote as make
        hands = FakeHands()
        r = make(hands)
        r.hands.media = lambda verb, *a, **k: (
            {"ok": True, "fullscreen": False} if verb == "status"
            else {"ok": False, "why": "The video did not go full screen."}
        )
        got = r._fullscreen()
        self.assertFalse(got["ok"])
        self.assertIn("did not go full screen", got["error"])

    def test_fullscreen_keeps_no_video_message(self):
        from tests.test_the_tv_os_remote import FakeHands, remote as make
        hands = FakeHands()
        r = make(hands)
        r.hands.media = lambda verb, *a, **k: (
            {"ok": True, "fullscreen": False} if verb == "status"
            else {"ok": False, "why": "Nothing is playing on this page"}
        )
        got = r._fullscreen()
        self.assertTrue(got["ok"])
        self.assertEqual(got["message"], "No video on this page")

    def test_leaving_during_ad_does_not_save_ad_position(self):
        from tests.test_the_tv_os_remote import FakeHands, remote as make
        hands = FakeHands()
        hands.panel = lambda: {"open": True, "src": URL, "url": URL, "title": "Song", "opened": 1}
        hands.place_now = lambda: {
            "ok": True, "found": True, "url": URL, "title": "Song", "ad": True, "at": 12, "length": 15
        }
        r = make(hands)
        r._leaving("remote")
        entry = r.recent.resume().get("youtube") or {}
        self.assertIsNone(entry.get("at"))


class RtcTests(unittest.TestCase):
    def test_say_trims_results_instead_of_dropping_all(self):
        ch = FakeChannel()
        results = [{"id": f"v{i:010d}", "title": "T" * 1800, "channel": "Ch"} for i in range(45)]
        rtc._say(ch, {"id": "yt-1", "status": 200, "out": {"ok": True, "results": results}})
        self.assertEqual(len(ch.sent), 1)
        raw = json.dumps(ch.sent[0], separators=(",", ":"))
        self.assertLessEqual(len(raw), rtc.MAX_REPLY)
        got = ch.sent[0]["out"].get("results")
        self.assertIsInstance(got, list)
        self.assertGreater(len(got), 0)
        self.assertLess(len(got), len(results))


class YtSearchTests(unittest.TestCase):
    def setUp(self):
        ytsearch._cache.clear()
        self.addCleanup(ytsearch._cache.clear)

    def test_parse_lockup_view_model_and_tight_live_badge(self):
        answer = {
            "contents": {
                "twoColumnSearchResultsRenderer": {
                    "primaryContents": {
                        "sectionListRenderer": {
                            "contents": [
                                {
                                    "itemSectionRenderer": {
                                        "contents": [
                                            {
                                                "lockupViewModel": {
                                                    "contentType": "LOCKUP_CONTENT_TYPE_VIDEO",
                                                    "contentId": "abcdefghijk",
                                                    "metadata": {
                                                        "lockupMetadataViewModel": {
                                                            "title": {"content": "Lockup Hit"},
                                                            "metadata": {
                                                                "contentMetadataViewModel": {
                                                                    "metadataRows": [
                                                                        {"metadataParts": [{"text": {"content": "Chan"}}]},
                                                                        {"metadataParts": [{"text": {"content": "10K views"}}, {"text": {"content": "2d ago"}}]},
                                                                    ]
                                                                }
                                                            },
                                                        }
                                                    },
                                                    "contentImage": {
                                                        "thumbnailViewModel": {
                                                            "overlays": [
                                                                {
                                                                    "thumbnailBottomOverlayViewModel": {
                                                                        "badges": [{"thumbnailBadgeViewModel": {"text": "4:20"}}]
                                                                    }
                                                                }
                                                            ]
                                                        }
                                                    },
                                                }
                                            },
                                            {
                                                "videoRenderer": {
                                                    "videoId": "12345678901",
                                                    "title": {"simpleText": "Not actually live"},
                                                    "ownerText": {"simpleText": "Band"},
                                                    "badges": [{"metadataBadgeRenderer": {"label": "DELIVERY"}}],
                                                    "navigationEndpoint": {"commandMetadata": {"webCommandMetadata": {"url": "/watch?v=12345678901"}}},
                                                }
                                            },
                                        ]
                                    }
                                }
                            ]
                        }
                    }
                }
            }
        }
        parsed = ytsearch.parse(answer)
        self.assertEqual([v["id"] for v in parsed], ["abcdefghijk", "12345678901"])
        self.assertEqual(parsed[0]["title"], "Lockup Hit")
        self.assertFalse(parsed[1]["live"])

    def test_empty_results_expire_after_short_ttl(self):
        calls = {"n": 0}

        def fake_ask(q, background=False):
            calls["n"] += 1
            return {
                "contents": {
                    "twoColumnSearchResultsRenderer": {
                        "primaryContents": {"sectionListRenderer": {"contents": []}}
                    }
                }
            }

        fake_now = [1000.0]
        with patch.object(ytsearch, "_ask", side_effect=fake_ask), \
                patch.object(ytsearch.time, "monotonic", side_effect=lambda: fake_now[0]):
            ytsearch.search("empty query")
            self.assertEqual(calls["n"], 1)
            fake_now[0] += ytsearch.KEEP_EMPTY_S - 5
            ytsearch.search("empty query")
            self.assertEqual(calls["n"], 1)
            fake_now[0] += 10
            ytsearch.search("empty query")
            self.assertEqual(calls["n"], 2)


class PanelKeyAndGuestTests(unittest.TestCase):
    def test_human_allowed_on_checkout_url_but_pilot_blocked(self):
        with patch.dict(server._PANEL_TEXT, {"url": "https://www.amazon.com/gp/buy/spc/handlers/display.html"}), \
                patch.object(server, "_no_panel", return_value=None), \
                patch.object(server, "_act", return_value={"ok": True, "pressed": 1}) as act:
            blocked = server._panel_key({"text": "hello"})
            self.assertFalse(blocked["ok"])
            self.assertTrue(blocked.get("needs_ceremony"))
            allowed = server._panel_key({"text": "hello", "human": True, "confirm": True, "quick": True})
            self.assertTrue(allowed["ok"])
            self.assertTrue(act.call_args[0][0]["human"])

    def test_house_guest_refused_on_feeder_and_tagged_in_html_while_aaron_allowed(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        gate = Path(d.name) / "emails.txt"
        gate.write_text(f"{CHRIS}\n{AARON}\n")
        guests = house_guests.Guests(Path(d.name) / "house-guests.txt", gate=gate, seen=Path(d.name) / "welcomed.json")
        friends = island_friends.Friends(Path(d.name) / "island-friends.txt", gate=gate, first=frozenset())
        guests.add(GUEST, frozenset({CHRIS, AARON}))
        guests.mark_welcomed(GUEST)
        with patch.object(server, "sso_emails", lambda: frozenset(gate.read_text().split())), \
                patch.object(server, "HOUSE_GUESTS", guests), \
                patch.object(server, "ISLAND_FRIENDS", friends), \
                patch.object(server.feeder, "status", return_value={"ok": True, "state": "standby"}), \
                patch.object(server.feeder, "history", return_value={"ok": True, "meals": []}):
            self.assertEqual(ask("/feeder", GUEST)[0], 403)
            self.assertEqual(ask("/feeder/history", GUEST)[0], 403)
            self.assertEqual(ask("/feeder", AARON)[0], 200)
            status, _, html = ask("/living-room/", GUEST)
            self.assertEqual(status, 200)
            self.assertIn(b'data-guest="1"', html)


class WatchdogTests(unittest.TestCase):
    def test_failed_telegram_pops_fault_key_so_it_retries(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        state_file = Path(d.name) / "watchdog.json"
        with patch.object(watchdog, "STATE_FILE", state_file), \
                patch.object(watchdog, "check_agents", return_value=["com.chris.homectl is not loaded: stopped"]), \
                patch.object(watchdog, "check_server", return_value=[]), \
                patch.object(watchdog, "check_ports", return_value=[]), \
                patch.object(watchdog, "check_stage_report", return_value=[]), \
                patch.object(watchdog, "check_stage_binary", return_value=[]), \
                patch.object(watchdog, "check_hook", return_value=[]), \
                patch.object(watchdog, "check_feeder", return_value=[]), \
                patch.object(watchdog, "check_camera", return_value=[]), \
                patch.object(watchdog, "rotate_logs"), \
                patch.object(watchdog, "_snoozed", return_value=False), \
                patch.object(watchdog, "_quiet_hours", return_value=False), \
                patch.object(watchdog, "_telegram", return_value=False):
            watchdog.tick()
        saved = json.loads(state_file.read_text())
        self.assertEqual(saved["sent"], {})

    def test_check_stage_report_flags_drawn_and_agrees(self):
        with patch.object(watchdog, "_http", return_value={"hosting": True, "drawn": False, "because": "stale"}):
            self.assertEqual(len(watchdog.check_stage_report()), 1)
            self.assertIn("stopped drawing", watchdog.check_stage_report()[0])
        with patch.object(watchdog, "_http", return_value={"hosting": True, "drawn": True, "agrees": False, "because": "wrong"}):
            self.assertEqual(len(watchdog.check_stage_report()), 1)
            self.assertIn("disagrees", watchdog.check_stage_report()[0])

    def test_rotate_logs_uses_copytruncate(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        app = Path(d.name)
        var = app / "var"
        var.mkdir()
        logfile = app / "homectl.log"
        logfile.write_text("x" * 2048)
        ino_before = logfile.stat().st_ino
        with patch.object(watchdog, "APP_DIR", app), \
                patch.object(watchdog, "VAR", var), \
                patch.object(watchdog, "LOG_MAX_MB", 0.001):
            watchdog.rotate_logs()
        self.assertEqual(logfile.stat().st_ino, ino_before)
        self.assertEqual(logfile.stat().st_size, 0)
        self.assertEqual((app / "homectl.log.1").stat().st_size, 2048)


class WakeAndHoldTests(unittest.TestCase):
    def test_restore_run_restores_unexpired_sunrise(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        run_file = Path(d.name) / "wake_run.json"
        now = time.time()
        run_file.write_text(json.dumps({"state": "sunrise", "began": now - 60, "ring_at": now + 300, "alarm": "a1"}))
        with patch.object(wake, "RUN_FILE", run_file):
            with wake._lock:
                wake._run.clear()
            self.addCleanup(lambda: wake._run.clear())
            self.assertTrue(wake._restore_run(now))
            self.assertEqual(wake._run["state"], "sunrise")
            self.assertEqual(wake._run["alarm"], "a1")

    def test_tick_skips_alarm_when_nobody_home(self):
        row = {"id": "a1", "sunrise": 10, "tv": True, "music": True}
        with patch.object(wake, "_run", {}), \
                patch.object(wake, "_anyone_home", return_value=False), \
                patch.object(wake.alarms, "due", return_value=[(row, time.time() + 60, None)]), \
                patch.object(wake, "begin") as begin:
            did = wake.tick(time.time())
        begin.assert_not_called()
        self.assertEqual(did["why"], "nobody is home")

    def test_bedroomhold_backs_off_when_stuck_on_screensaver(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        t = [1000.0]
        calls = []

        def to_jarvis():
            calls.append(t[0])
            return {"ok": True}

        rule = bedroomhold.Rule(
            seen=lambda: {"on": True, "busy": False},
            read_tv=lambda: {"on": True, "dreaming": True},
            to_jarvis=to_jarvis,
            moved_at=lambda: 0.0,
            clock=lambda: t[0],
            log=Path(d.name) / "hold.jsonl",
        )
        rule.tick()
        t[0] += 60
        rule.tick()
        self.assertEqual(len(calls), 1)
        self.assertEqual(rule.fail_streak, 1)
        # Normal cooldown (10m) is now doubled to 20m after failure.
        t[0] += 11 * 60
        rule.tick()
        t[0] += 60
        rule.tick()
        self.assertEqual(len(calls), 1)
        t[0] += 10 * 60
        rule.tick()
        self.assertEqual(len(calls), 2)


class GatewayAndMatterTests(unittest.TestCase):
    def test_gateway_does_not_retry_post_on_timeout_and_returns_503(self):
        seen = []

        def opener(req, timeout=0):
            seen.append(req.full_url)
            raise TimeoutError("timed out")

        g = gw.Gateway("http://192.168.1.148:18140", "a" * 64, opener=opener,
                       also=["http://192.168.1.51:18140"])
        code, body, _, _ = g.request("/living-room/api/actions", "POST", b'{"actions":[]}')
        self.assertEqual(code, 503)
        self.assertEqual(len(seen), 1)

    def test_gateway_fails_over_get_and_preconnect_refused(self):
        seen = []

        def opener(req, timeout=0):
            seen.append(req.full_url)
            if "148" in req.full_url:
                raise urllib.error.URLError(ConnectionRefusedError("refused"))
            resp = MagicMock()
            resp.code = 200
            resp.headers = {"Content-Type": "application/json"}
            resp.read.return_value = b'{"ok":true}'
            resp.__enter__.return_value = resp
            resp.__exit__.return_value = False
            return resp

        g = gw.Gateway("http://192.168.1.148:18140", "b" * 64, opener=opener,
                       also=["http://192.168.1.51:18140"])
        code, _, _, _ = g.request("/living-room/api/status", "GET")
        self.assertEqual(code, 200)
        self.assertEqual(len(seen), 2)

    def test_matter_ask_cleans_waiting_on_timeout(self):
        loop = asyncio.new_event_loop()
        t = threading.Thread(target=loop.run_forever, daemon=True)
        t.start()
        self.addCleanup(lambda: (loop.call_soon_threadsafe(loop.stop), t.join(timeout=2)))

        async def hang(*args, **kwargs):
            mid = kwargs["mid"]
            matter._waiting[mid] = asyncio.get_running_loop().create_future()
            await asyncio.sleep(5)

        matter._waiting.clear()
        with patch.object(matter, "_connected", return_value=True), \
                patch.object(matter, "_loop", loop), \
                patch.object(matter, "_send", side_effect=hang):
            out = matter.ask("device_command", {"node_id": 1}, timeout=0.05)
        self.assertEqual(out["error_code"], -1)
        # Allow call_soon_threadsafe pop to execute on loop thread.
        asyncio.run_coroutine_threadsafe(asyncio.sleep(0.02), loop).result(timeout=1)
        self.assertEqual(matter._waiting, {})


if __name__ == "__main__":
    unittest.main()
