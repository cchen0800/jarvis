"""A theme that stops drawing heals itself, and each fault leaves a row.

Chris, 2026-11-03: "the themes always sometimes fail... sometimes the screen
in the background is just black. So we need a way to make sure this doesn't
happen and the themes are showing reliably."

What these tests hold:

- every theme's frame (design/screensavers/frame.js) posts a beat: frames
  drawn, WebGL pictures lost, a few pixels read, any red error;
- a WebGL picture that is lost and comes back is built again in place, with
  no reload, and draws;
- a picture that stays lost, a page that never beats, a picture that is
  all black, a theme that throws and a picture that never loads are
  reloaded, and on the second fault the flow of light stands
  in, and the theme is tried again later;
- a theme dark by design, a paused theme, a hidden page and a TV with an
  older frame.js are never at fault;
- the bedroom's page sends each fault to the Mini, which keeps one row in
  var/theme_faults.jsonl, and the living room PC writes one line.

The pages run in headless Chrome with WebGL through `tools/headless.py`. No
TV and no room is touched. The watchdog's clock is sped up by the test page
(tests/fixtures/pages/theme-watchdog.html), so a beat is 0.4 s, not 5.
"""
from __future__ import annotations

import functools
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests import support  # noqa: F401  dev profile before actuator imports
from homectl import devmode
from tools import headless
import server

ROOT = Path(__file__).resolve().parent.parent
REAL_FILE = server.THEME_FAULTS_FILE
FIXTURE_THEMES = ROOT / "tests" / "fixtures" / "themes"


class Themes(http.server.SimpleHTTPRequestHandler):
    """The repo over HTTP. /tvos/themes/ is the test themes first, then the real ones."""

    def translate_path(self, path: str) -> str:
        if path.startswith("/tvos/themes/"):
            name = path[len("/tvos/themes/"):].split("?")[0]
            own = FIXTURE_THEMES / name
            path = ("/tests/fixtures/themes/" if own.is_file() else "/design/screensavers/") + name
        return super().translate_path(path)

    def log_message(self, *args) -> None:
        pass


# Loses the theme's big WebGL picture. `back` ms after the loss is seen, it
# asks for it back (none: it stays lost).
LOSE = """const c=themeCanvas(),g=c.getContext('webgl'),ext=g.getExtension('WEBGL_lose_context');
  window.restored=0;c.addEventListener('webglcontextrestored',()=>{restored++;});
  if(%(back)s!==null) c.addEventListener('webglcontextlost',()=>setTimeout(()=>ext.restoreContext(),%(back)s),{once:true});
  ext.loseContext();"""


@unittest.skipUnless(headless.Chrome.available(), "no Chrome on this machine")
class TheWatchdogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Themes, directory=str(ROOT)))
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        cls.chrome = headless.Chrome(size=(960, 540), webgl=True).__enter__()
        cls.chrome.goto(cls.page())
        if not cls.chrome.evaluate("Boolean(document.createElement('canvas').getContext('webgl'))"):
            cls.tearDownClass()
            raise unittest.SkipTest("no WebGL in this Chrome")

    @classmethod
    def tearDownClass(cls):
        cls.chrome.__exit__(None, None, None)
        cls.web.shutdown()
        cls.web.server_close()

    @classmethod
    def page(cls, **q) -> str:
        query = "&".join(f"{k}={v}" for k, v in q.items())
        return f"http://127.0.0.1:{cls.web.server_address[1]}/tests/fixtures/pages/theme-watchdog.html?{query}"

    def start(self, theme: str, wait: bool = True, **q) -> None:
        self.chrome.goto(self.page(**q))
        self.js("saver.show({scene:%s});%s" % (json.dumps(theme), "if(!await opened()) throw new Error('no beat');" if wait else ""))

    def js(self, body: str):
        return self.chrome.evaluate("(async()=>{%s})()" % body)

    def health(self) -> dict:
        return self.js("return saver.health();")

    def test_a_theme_beats_and_its_pixels_are_read(self) -> None:
        self.start("12-moon-sea")
        self.js("await wait(1800);")
        h = self.health()
        self.assertTrue(h["watching"])
        self.assertGreaterEqual(h["beats"], 3)
        last = h["last"]
        self.assertGreater(last["frames"], 0)
        self.assertEqual((last["lost"], last["error"], last["pic"]), (0, "", 0))
        self.assertIs(last["blank"], False, "the moon's sea is read, and it is not black")
        self.assertEqual(h["faults"], [])

    def test_a_lost_picture_comes_back_in_place_and_draws(self) -> None:
        self.start("12-moon-sea", beat=1500)
        self.js("themeFrame().dataset.mark='first';" + LOSE % {"back": 50} + """
          for(let i=0;i<40 && !restored;i++) await wait(100);
          await wait(3400);""")
        self.assertEqual(self.js("return restored;"), 1)
        h = self.health()
        self.assertEqual(self.js("return themeFrame().dataset.mark;"), "first", "no reload: the picture was built again")
        self.assertEqual(h["faults"], [])
        self.assertEqual(h["last"]["lost"], 0)
        self.assertGreater(h["last"]["frames"], 0)
        self.assertIs(h["last"]["blank"], False, "it draws its picture again, not black")
        self.assertTrue(any(b["losses"] for b in self.js("return beats;")), "a beat counted the loss")

    def test_a_picture_that_stays_lost_is_reloaded(self) -> None:
        self.start("12-moon-sea")
        self.js("themeFrame().dataset.mark='first';" + LOSE % {"back": "null"} + "await wait(2200);")
        faults = self.js("return faults;")
        self.assertEqual([(f["why"], f["did"], f["theme"]) for f in faults], [("lost", "reload", "12-moon-sea")])
        self.assertGreaterEqual(faults[0]["beat"]["lost"], 1)
        self.js("await wait(1600);")
        self.assertNotEqual(self.js("return themeFrame()?.dataset.mark || '';"), "first", "a new frame")
        h = self.health()
        self.assertEqual((h["theme"], h["last"]["lost"]), ("12-moon-sea", 0))
        self.assertIs(h["last"]["blank"], False)

    def test_a_theme_that_kept_its_own_handles_is_reloaded_after_a_loss(self) -> None:
        # Three candles sets a value of its own through s.gl each frame: a
        # picture built again from here would have lost it.
        self.start("44-three-candles")
        self.js(LOSE % {"back": 50} + "await wait(2400);")
        self.assertEqual([(f["why"], f["did"]) for f in self.js("return faults;")], [("lost", "reload")])

    def test_a_page_that_never_beats_is_reloaded_then_the_flow_stands_in(self) -> None:
        self.start("98-test-silent", wait=False, silent=2000, bench=2500)
        self.js("await wait(5200);")
        faults = self.js("return faults;")
        self.assertEqual([(f["why"], f["did"]) for f in faults], [("silent", "reload"), ("silent", "fallback")])
        self.assertEqual(self.js("return [saver.where().scene, Boolean(themeFrame())];"), ["flow", False])
        self.assertEqual(self.health()["bench"], {"theme": "98-test-silent", "n": 1})
        # After the bench the theme is tried again, and benched for twice as long.
        self.js("await wait(2600);")
        self.assertEqual(self.js("return saver.where().scene;"), "98-test-silent", "tried again")
        self.js("await wait(2400);")
        self.assertEqual(self.js("return saver.where().scene;"), "flow")
        self.assertEqual(self.health()["bench"], {"theme": "98-test-silent", "n": 2})
        # A person who picks it again tries it at once.
        self.js("saver.show({scene:'98-test-silent'});")
        self.assertEqual((self.js("return saver.where().scene;"), self.health()["bench"]), ("98-test-silent", None))

    def test_a_black_picture_is_caught(self) -> None:
        self.start("97-test-black")
        self.js("await wait(3000);")
        faults = self.js("return faults;")
        self.assertEqual([(f["why"], f["did"]) for f in faults], [("blank", "reload"), ("blank", "fallback")])
        self.assertIs(faults[0]["beat"]["blank"], True)
        self.assertGreater(faults[0]["beat"]["frames"], 0, "it drew frames, and they were black")
        self.assertEqual(self.js("return saver.where().scene;"), "flow")

    def test_a_theme_that_throws_is_reloaded(self) -> None:
        self.start("93-test-throws")
        self.js("await wait(2000);")
        faults = self.js("return faults;")
        self.assertEqual([(f["why"], f["did"]) for f in faults][:1], [("error", "reload")])
        self.assertIn("the scene broke", faults[0]["beat"]["error"])
        self.assertEqual(faults[0]["beat"]["frames"], 0, "and it drew nothing more")

    def test_a_picture_that_never_arrives_is_reloaded(self) -> None:
        self.start("92-test-no-picture")
        self.js("await wait(2000);")
        faults = self.js("return faults;")
        self.assertEqual([(f["why"], f["did"]) for f in faults][:1], [("picture", "reload")])
        self.assertEqual(faults[0]["beat"]["pic"], 1)
        self.assertGreater(faults[0]["beat"]["frames"], 0, "its loop ran; only the picture was missing")

    def test_a_dark_theme_by_design_is_not_flagged(self) -> None:
        # Thin lines on a flat ground of rgb(6,6,9), as Nostromo (18) draws:
        # the watchdog once read that as a black screen.
        self.start("96-test-dark")
        self.js("await wait(4000);")
        looked = [b["blank"] for b in self.js("return beats;") if b["blank"] is not None]
        self.assertGreaterEqual(len(looked), 6)
        self.assertNotIn(True, looked)
        self.assertEqual(self.health()["faults"], [])
        # It really is dark: nearly every pixel is the ground.
        ground = self.js("""const c=themeCanvas(),d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;let n=0;
          for(let i=0;i<d.length;i+=4) if(d[i]===6 && d[i+1]===6 && d[i+2]===9) n++;
          return n/(d.length/4);""")
        self.assertGreater(ground, 0.98)

    def test_thin_lines_on_pure_black_are_not_flagged(self) -> None:
        # Pulsar (38): the grid of points misses its lines on most beats, so
        # the frame reads whole rows and columns before it says black.
        self.start("94-test-lines")
        missed = self.js("""const c=themeCanvas(),g=c.getContext('webgl'),px=new Uint8Array(4);let all=0;
          for(let k=0;k<20;k++) {await new Promise(r=>requestAnimationFrame(r));let black=true;
            for(let i=0;i<5;i++) for(let j=0;j<5;j++) {g.readPixels(Math.floor((i+.15+Math.random()*.7)/5*c.width),Math.floor((j+.15+Math.random()*.7)/5*c.height),1,1,g.RGBA,g.UNSIGNED_BYTE,px);if(px[0]>3) black=false;}
            if(black) all++;}
          return all;""")
        self.assertGreater(missed, 8, "the points alone would call it black on most beats")
        self.js("await wait(4000);")
        looked = [b["blank"] for b in self.js("return beats;") if b["blank"] is not None]
        self.assertGreaterEqual(len(looked), 6)
        self.assertNotIn(True, looked)
        self.assertEqual(self.health()["faults"], [])

    def test_a_paused_theme_and_a_hidden_page_are_never_at_fault(self) -> None:
        self.start("98-test-silent", wait=False, silent=1500)
        self.js("saver.pause(true);await wait(3000);")
        self.assertEqual(self.js("return faults;"), [], "paused under an app")
        self.js("""Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});
          document.dispatchEvent(new Event('visibilitychange'));saver.pause(false);await wait(3000);""")
        self.assertEqual(self.js("return faults;"), [], "a hidden page")
        self.js("""delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));await wait(2400);""")
        self.assertEqual([f["why"] for f in self.js("return faults;")], ["silent"], "seen again, its silence counts")

    def test_a_theme_with_an_older_frame_is_not_watched(self) -> None:
        self.start("95-test-old", wait=False, silent=1500)
        self.js("await wait(3200);")
        h = self.health()
        self.assertTrue(h["old"])
        self.assertEqual((h["faults"], self.js("return saver.where().scene;")), ([], "95-test-old"))


class TheFaultIsRecordedTests(unittest.TestCase):
    FAULT = {"theme": "12-moon-sea", "why": "lost", "did": "reload", "faults": 1, "under": False,
             "beat": {"frames": 0, "loops": 1, "lost": 1, "losses": 1, "blank": None, "pic": 0,
                      "error": "Shader: \x1bcompile failed\n" + "x" * 400}}

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "theme_faults.jsonl"
        patch = mock.patch.object(server, "THEME_FAULTS_FILE", self.file)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def rows(self) -> list[dict]:
        return [json.loads(line) for line in self.file.read_text().splitlines()] if self.file.exists() else []

    def test_one_row_for_each_fault_in_the_watchdogs_words(self) -> None:
        row = server._theme_fault("bedroom", self.FAULT)
        self.assertEqual(self.rows(), [row])
        self.assertEqual({k: row[k] for k in ("room", "theme", "why", "did", "faults", "frames", "lost", "blank")},
                         {"room": "bedroom", "theme": "12-moon-sea", "why": "lost", "did": "reload", "faults": 1,
                          "frames": 0, "lost": 1, "blank": None})
        self.assertLessEqual(len(row["error"]), 200)
        self.assertNotIn("\x1b", row["error"])
        self.assertNotIn("\n", row["error"])

    def test_a_fault_not_in_its_words_is_dropped(self) -> None:
        for bad in (None, [], "lost", {**self.FAULT, "theme": "../../etc"}, {**self.FAULT, "why": "bored"},
                    {**self.FAULT, "did": "reboot"}, {**self.FAULT, "theme": "smiski"}):
            with self.subTest(bad=bad):
                self.assertIsNone(server._theme_fault("bedroom", bad))
        self.assertEqual(self.rows(), [])
        row = server._theme_fault("bedroom", {**self.FAULT, "beat": {"frames": float("inf"), "lost": True, "error": 7}})
        self.assertEqual((row["frames"], row["lost"], row["error"]), (None, None, ""))

    def test_the_file_keeps_its_last_megabyte(self) -> None:
        self.file.write_text("x" * (server.THEME_FAULTS_MAX_BYTES + 1))
        server._theme_fault("bedroom", self.FAULT)
        self.assertEqual(len(self.rows()), 1)
        self.assertTrue(self.file.with_name(self.file.name + ".1").exists())

    def test_the_bedroom_page_sends_it_with_its_state(self) -> None:
        with mock.patch.object(server, "_theme_lights") as lights:
            got = server._tvos_standby_state({"on": True, "view": "flow", "fault": {**self.FAULT, "did": "fallback"}})
        self.assertEqual(got, {"ok": True})
        self.assertEqual([(r["room"], r["did"]) for r in self.rows()], [("bedroom", "fallback")])
        lights.assert_called()
        with mock.patch.object(server, "_theme_lights"):
            server._tvos_standby_state({"on": True, "view": "flow"})
        self.assertEqual(len(self.rows()), 1, "no fault, no row")

    # 2026-12-10: every new WebGL picture on the bedroom TV was lost from
    # the start until the TV app was restarted. The Mini restarts it.
    def restart(self, row: dict, at: float = 1e9):
        run = mock.Mock(return_value=mock.Mock(returncode=0, stderr=""))
        with mock.patch.object(server, "STAGE_RESTART_FILE", Path(self.tmp.name) / "stage_restart.json"):
            return server._stage_restart_for(row, run=run, now=lambda: at), run

    def test_a_picture_lost_twice_on_the_screensaver_restarts_the_tv_app(self) -> None:
        row = server._theme_fault("bedroom", {**self.FAULT, "did": "fallback"})
        did, run = self.restart(row)
        self.assertTrue(did)
        self.assertEqual(run.call_args.args[0][:3], ["launchctl", "kickstart", "-k"])
        self.assertTrue(run.call_args.args[0][3].endswith("/com.chris.burse-stage"))
        self.assertEqual(self.rows()[-1]["did"], "restart")
        # Not again inside six hours, and again after.
        self.assertEqual(self.restart(row, at=1e9 + 3600)[0], False)
        self.assertEqual(self.restart(row, at=1e9 + server.STAGE_RESTART_GAP_S + 1)[0], True)

    def test_nothing_else_restarts_it(self) -> None:
        for change in ({"did": "reload"}, {"why": "blank", "did": "fallback"}, {"did": "fallback", "under": True}):
            with self.subTest(change=change):
                did, run = self.restart(server._theme_fault("bedroom", {**self.FAULT, **change}))
                self.assertFalse(did)
                run.assert_not_called()
        did, run = self.restart(server._theme_fault("living", {**self.FAULT, "did": "fallback"}))
        self.assertFalse(did, "the living room is Chrome on another machine")

    def test_a_test_run_never_restarts_the_real_tv_app(self) -> None:
        with mock.patch.object(server, "_theme_lights"), mock.patch.object(server, "_stage_restart_for") as restart:
            server._tvos_standby_state({"on": True, "view": "flow", "fault": {**self.FAULT, "did": "fallback"}})
        restart.assert_not_called()

    def test_the_red_box_stays_away_while_the_picture_is_lost(self) -> None:
        frame = (ROOT / "design" / "screensavers" / "frame.js").read_text()
        self.assertIn("if (pictureLost()) { quietError = quietError || String(text); console.error(text); return; }", frame)
        self.assertIn("error: (box ? box.textContent.trim() : quietError)", frame)

    def test_both_tv_pages_hand_the_fault_on(self) -> None:
        os_js = (ROOT / "tvos" / "os.js").read_text()
        self.assertIn("onThemeFault(info) {", os_js)
        self.assertIn("sayStandby(true,info);", os_js)
        self.assertIn("...(fault?{fault}:{})", os_js)
        app = (ROOT / "livingroom" / "public" / "app.js").read_text()
        self.assertIn('api("/api/standby/fault", { fault: info })', app)

    def test_a_dev_run_keeps_its_own_file(self) -> None:
        # A test or the laptop never writes the Mini's real record.
        self.assertTrue(devmode.ACTIVE)
        self.assertEqual(REAL_FILE.name, "theme_faults.dev.jsonl")


if __name__ == "__main__":
    unittest.main()
