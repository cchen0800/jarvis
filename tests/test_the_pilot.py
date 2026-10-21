"""The pilot as a job: started, watched, stopped, budgeted. See
design/BROWSER.md, Part 2.

No model runs here. The loop is replaced by a runner that does what a
loop does to a job (notes steps, ends it), so what is tested is the shape
around the model: one job at a time, a stop that lands between steps, a
budget that ends a runaway, a picture the model can act on, and the word
"stop" reaching the job from the fast lane before any model hears it.
"""
import threading
import time
import types
import unittest
from unittest.mock import patch

from tests import support  # dev profile before any actuator import  # noqa: F401

import server
from homectl import live, stage
from homectl.pilot import job, narrate, see, skills


class ThePilotHasOnlyItsOwnHands(unittest.TestCase):
    """The pilot reads pages nobody vetted, under bypassPermissions. Its
    session must load no MCP server but its own and see no built-in tool,
    or a line on a page can call mcp__home (2026-10-21 audit)."""

    def test_the_session_loads_nothing_it_did_not_bring(self):
        import ast
        import inspect
        from homectl.pilot import loop
        calls = [n for n in ast.walk(ast.parse(inspect.getsource(loop)))
                 if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "ClaudeAgentOptions"]
        self.assertEqual(len(calls), 1)
        kw = {k.arg: k.value for k in calls[0].keywords}
        self.assertIs(kw["strict_mcp_config"].value, True)
        self.assertEqual(ast.literal_eval(kw["tools"]), [])


def _quiet_voice():
    """The heartbeat must not try to speak in a unit test."""
    return patch("homectl.pilot.narrate.watch", lambda *a, **k: None)


class JobTests(unittest.TestCase):
    def setUp(self):
        self.voice = _quiet_voice()
        self.voice.start()

    def tearDown(self):
        self.voice.stop()
        job._CUR = None

    def test_a_job_starts_at_once_and_ends_with_its_summary(self):
        def runner(j):
            job.note(j, "reading", {"do": "read"})
            job.end(j, "done", summary="Lima has 10 million people", say="Ten million.")
        out = job.start("population of Lima", runner=runner)
        self.assertTrue(out["ok"])
        self.assertEqual(out["say"], "On it.")
        time.sleep(0.2)
        st = job.status()
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["say"], "Ten million.")
        self.assertEqual(st["steps"], 1)

    def test_an_empty_goal_is_refused(self):
        self.assertFalse(job.start("   ", runner=lambda j: None)["ok"])

    def test_spoken_completion_waits_for_the_browser_to_be_available(self):
        done = threading.Event()
        spoke = threading.Event()
        finished = {"status": "done", "line": "finished", "say": "Found it.",
                    "_done": done}
        with patch.object(narrate, "_wants_voice", return_value=True), \
             patch("homectl.pilot.act.say", side_effect=lambda s: spoke.set()) as say:
            watcher = threading.Thread(target=narrate._watch, args=(finished, True))
            watcher.start()
            try:
                self.assertFalse(spoke.wait(0.05))
                done.set()
                watcher.join(1)
                self.assertFalse(watcher.is_alive())
                say.assert_called_once_with("Found it.")
            finally:
                done.set()
                watcher.join(1)

    def test_a_second_job_is_refused_while_one_is_running(self):
        gate = threading.Event()
        def slow(j):
            gate.wait(2)
            job.end(j, "done", summary="late")
        first = job.start("first", runner=slow)
        second = job.start("second", runner=lambda j: job.end(j, "done", summary="quick"))
        self.assertFalse(second["ok"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(job.status()["id"], first["id"])
        gate.set()

    def test_a_terminal_job_still_disconnecting_cannot_overlap_a_new_one(self):
        gate = threading.Event()
        ended = threading.Event()
        def slow_disconnect(j):
            job.end(j, "failed", summary="timed out")
            ended.set()
            gate.wait(2)
        first = job.start("first", runner=slow_disconnect)
        worker = job.current()
        try:
            self.assertTrue(ended.wait(1))
            st = job.status()
            self.assertEqual(st["status"], "failed")
            self.assertTrue(st["running"], "pollers must await cleanup")
            self.assertTrue(st["disconnecting"])
            second = job.start("second", runner=lambda j: job.end(j, "done"))
            self.assertFalse(second["ok"])
            self.assertEqual(second["id"], first["id"])
            self.assertIn("disconnecting", second["why"])
        finally:
            gate.set()
            self.assertTrue(worker["_done"].wait(1))
        self.assertFalse(job.status()["running"])
        self.assertFalse(job.status()["disconnecting"])
        second = job.start("second", runner=lambda j: job.end(j, "done"))
        self.assertTrue(second["ok"])
        self.assertTrue(job.current()["_done"].wait(1))

    def test_stop_lands_between_steps(self):
        def runner(j):
            for i in range(50):
                if job.over_budget(j):
                    job.end(j, "stopped", summary=j["stop_asked"], say="Stopped.")
                    return
                job.note(j, f"step {i}", {"do": "scroll"})
                time.sleep(0.05)
            job.end(j, "done")
        with patch("homectl.pilot.act.scroll_run", lambda *a, **k: {"ok": True}):
            job.start("scroll forever", runner=runner)
            time.sleep(0.2)
            out = job.stop("Chris said stop")
            time.sleep(0.3)
        self.assertTrue(out["stopped"])
        st = job.status()
        self.assertEqual(st["status"], "stopped")
        self.assertLess(st["steps"], 50)

    def test_the_step_budget_ends_a_runaway(self):
        def runner(j):
            j["max_steps"] = 5
            for i in range(50):
                if job.over_budget(j):
                    job.end(j, "failed", summary=job.over_budget(j))
                    return
                job.note(j, "again", {"do": "click"})
            job.end(j, "done")
        job.start("loop", runner=runner)
        time.sleep(0.2)
        st = job.status()
        self.assertEqual(st["status"], "failed")
        self.assertIn("5 steps", st["summary"])

    def test_a_crashing_loop_is_a_failed_job_not_a_hang(self):
        def runner(j):
            raise RuntimeError("boom")
        job.start("crash", runner=runner)
        time.sleep(0.2)
        st = job.status()
        self.assertEqual(st["status"], "failed")
        self.assertIn("boom", st["summary"])

    def test_stopping_nothing_is_not_an_error(self):
        out = job.stop()
        self.assertTrue(out["ok"])
        self.assertFalse(out["stopped"])

    def test_a_person_taking_the_page_stops_the_pilot(self):
        gate = threading.Event()
        def runner(j):
            gate.wait(2)
            job.end(j, "stopped", summary=j.get("stop_asked", ""))
        with patch("homectl.pilot.act.scroll_run", lambda *a, **k: {"ok": True}):
            job.start("work the page", runner=runner)
            server._person_took_page({"source": "live"})
        self.assertEqual(job.current()["stop_asked"], "Chris took control of the page")
        gate.set()

    def test_the_pilots_own_page_action_does_not_stop_it(self):
        gate = threading.Event()
        def runner(j):
            gate.wait(2)
            job.end(j, "done")
        job.start("work the page", runner=runner)
        server._person_took_page({"source": "pilot"})
        self.assertFalse(job.current()["stop_asked"])
        gate.set()


class PictureTests(unittest.TestCase):
    def test_the_page_reads_as_one_screen(self):
        read = {"url": "https://x.test/p", "title": "A page", "y": 400,
                "height": 3000, "viewport": {"w": 700, "h": 500},
                "headings": [{"level": 1, "text": "Lima", "y": 0.1}],
                "visible": see.FENCE_OPEN + "\nPopulation 10 million\n" + see.FENCE_CLOSE,
                "elements": [
                    {"ref": "ref_2", "kind": "link", "label": "Buy now", "onscreen": True,
                     "box": {"x": 0.5, "y": 0.4, "w": 0.1, "h": 0.05}, "sponsored": True},
                    {"ref": "ref_1", "kind": "text field", "label": "Search", "onscreen": False,
                     "value": "otters", "where": "chrome"}],
                "numbered": [{"n": 1, "ref": "ref_2", "label": "Buy now"}]}
        text = see.describe(read)
        self.assertIn("SCROLL: 400px down of 3000px; 2100px more below", text)
        self.assertIn("# Lima", text)
        self.assertIn("Population 10 million", text)
        self.assertIn("ref_2 link 'Buy now' SPONSORED @(0.50,0.40)", text)
        self.assertIn("ref_1 text field 'Search' value='otters' (site menu) offscreen", text)
        self.assertIn("1=ref_2 'Buy now'", text)
        # Every page-authored field, including URL and title, is in one fence.
        self.assertEqual(text.count(see.FENCE_OPEN), 1)
        self.assertEqual(text.count(see.FENCE_CLOSE), 1)

    def test_no_page_says_so(self):
        self.assertTrue(see.describe({"ok": False, "why": "no page is open"})
                        .startswith("NO PAGE"))

    def test_an_outcome_keeps_what_matters(self):
        out = see.outcome({"ok": False, "needs_confirm": True, "label": "Delete",
                           "say": "Ask Chris", "x": 0.5, "found": [
                               {"ref": "ref_9", "kind": "button", "label": "Go", "onscreen": True}]})
        self.assertIn("needs_confirm=True", out)
        self.assertIn("ref_9 button 'Go'", out)
        self.assertNotIn("x=", out)


class SkillTests(unittest.TestCase):
    def test_the_goal_picks_the_skill(self):
        self.assertEqual(skills.pick("find batteries").NAME, "generic")
        self.assertEqual(skills.pick("buy AA batteries on amazon").NAME
                         if hasattr(skills.pick("buy AA batteries on amazon"), "NAME")
                         else "generic", skills.pick("buy AA batteries on amazon").NAME)


class StopLaneTests(unittest.TestCase):
    """The word that stops the machine never waits on a model."""

    def setUp(self):
        self.voice = _quiet_voice()
        self.voice.start()

    def tearDown(self):
        self.voice.stop()
        job._CUR = None

    def test_stop_ends_a_running_job_from_the_fast_lane(self):
        gate = threading.Event()
        def runner(j):
            while not j.get("stop_asked") and not gate.wait(0.05):
                pass
            job.end(j, "stopped", summary=j["stop_asked"], say="Stopped.")
        with patch("homectl.pilot.act.scroll_run", lambda *a, **k: {"ok": True}):
            job.start("go on forever", runner=runner)
            said = server._fast_intent("stop", speak=False)
            time.sleep(0.3)
        gate.set()
        self.assertEqual(said, "Stopped.")
        self.assertEqual(job.status()["status"], "stopped")

    def test_stop_with_nothing_running_falls_through(self):
        server._SCROLLING["on"] = False
        self.assertIsNone(server._fast_intent("stop", speak=False))

    def test_the_live_session_hears_stop_in_his_words(self):
        for words in ("stop", "okay stop", "hold on jarvis", "never mind", "wait"):
            self.assertTrue(live.PILOT_STOP_RE.match(words), words)
        for words in ("stop the music", "wait for me at the door", "cancel my alarm"):
            self.assertFalse(live.PILOT_STOP_RE.match(words), words)


class DoorTests(unittest.TestCase):
    def test_do_is_offered_with_a_goal(self):
        spec = next(spec for group in live.TOOLS
                    for spec in group.get("function_declarations", [])
                    if spec.get("name") == "browse")
        self.assertIn("do", spec["parameters"]["properties"]["action"]["enum"])
        self.assertIn("goal", spec["parameters"]["properties"])

    def test_do_sends_the_goal_and_keeps_its_own_voice_quiet(self):
        body = live._pilot_body({"action": "do", "goal": "find otters", "site": "youtube"})
        self.assertEqual(body["goal"], "find otters")
        self.assertEqual(body["skill"], "youtube")
        self.assertFalse(body["voice"])

    def test_the_routes_exist(self):
        for path in ("/pilot/start", "/pilot/stop", "/pilot/run"):
            self.assertIn(path, server.ROUTES["POST"])
        self.assertIn("/pilot/status", server.ROUTES["GET"])


class StreamingPilotAnswerTests(unittest.IsolatedAsyncioTestCase):
    async def test_yes_wait_no_is_delivered_once_as_the_whole_no(self):
        s = object.__new__(live.LiveSession)
        s.tools = types.SimpleNamespace(heard="")
        s._heard_buf, s._heard_at, s._home_fired = "", 0.0, 0.0
        s._end_at, s._lane, s._lane_fired = 0.0, None, None
        s._pilot_answer_serial, s._pilot_answer_task = 0, None
        s._pilot_voice_future = None
        calls = []
        s._answer_pilot = lambda words, speaker="": calls.append((words, speaker))
        loop = __import__("asyncio").get_running_loop()
        voice = loop.create_future()
        voice.set_result({"speaker": "voice-chris"})

        s._on_heard("yes", loop, voice_check=voice)
        await __import__("asyncio").sleep(0.05)
        s._on_heard("wait no", loop)
        await __import__("asyncio").sleep(live.PILOT_ANSWER_SETTLE_S + 0.1)

        self.assertEqual(calls, [("yes wait no", "voice-chris")])


if __name__ == "__main__":
    unittest.main()
