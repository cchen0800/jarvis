from __future__ import annotations

import plistlib
import py_compile
import re
import unittest
from pathlib import Path

from tests import support  # must precede server/actuator imports
import server


ROOT = Path(__file__).resolve().parent.parent


class SystemWiringContractTests(unittest.TestCase):
    def test_every_python_component_compiles(self) -> None:
        sources = [p for p in ROOT.rglob("*.py")
                   if not ({".venv", "graphify-out"} & set(p.parts))]
        self.assertGreater(len(sources), 30)
        for path in sources:
            with self.subTest(path=path.relative_to(ROOT)):
                py_compile.compile(str(path), doraise=True)

    def _plists(self) -> list[dict]:
        out = []
        for path in sorted((ROOT / "launchd").glob("*.plist")):
            with path.open("rb") as fh:
                out.append(plistlib.load(fh))
        return out

    def test_every_launch_agent_starts_at_login_and_comes_back(self) -> None:
        """Whatever a daemon runs, it restarts on its own. A room appliance
        that dies quietly at 3am is indistinguishable from a broken one.

        KeepAlive is the usual way. StartInterval is the other one, and it is
        for a job that must not be relaunched the instant Chris quits it by
        hand: the Mini would be arguing with him. Such a job still comes back
        on the next tick, so one of the two must be set."""
        agents = self._plists()
        self.assertGreaterEqual(len(agents), 5)
        for data in agents:
            with self.subTest(label=data["Label"]):
                self.assertTrue(data["RunAtLoad"])
                self.assertTrue(data.get("KeepAlive")
                                or data.get("StartInterval"))

    def test_the_python_daemons_point_at_repo_entrypoints(self) -> None:
        entrypoints = set()
        for data in self._plists():
            args = data["ProgramArguments"]
            if len(args) < 2 or not args[1].endswith(".py"):
                continue          # the Swift appliance, checked separately
            script = Path(args[1]).name
            entrypoints.add(script)
            self.assertTrue((ROOT / script).is_file(), script)
        self.assertEqual(entrypoints,
                         {"server.py", "ears.py", "brain.py", "watcher.py",
                          "watchdog.py", "guard.py"})

    def test_the_stage_appliance_launches_the_signed_bundle(self) -> None:
        """A bare binary cannot hold a TCC grant, only a bundle id can. That is
        the entire reason BurseStage is an .app rather than an executable, so a
        plist pointing straight at the binary would silently lose the
        microphone and the screen permission on the next rebuild."""
        stage = [d for d in self._plists()
                 if d["Label"] == "com.chris.burse-stage"]
        # More than one, on purpose: the Mini runs the appliance and the
        # MacBook runs the same binary as a front door. Same service, same
        # label, one per machine, and the paths differ because the home
        # directories do. What must hold for every one of them is the bundle.
        self.assertGreaterEqual(len(stage), 1)
        for data in stage:
            binary = data["ProgramArguments"][0]
            with self.subTest(binary=binary):
                self.assertIn("BurseStage.app/Contents/MacOS/", binary)

    def test_every_registered_static_asset_exists(self) -> None:
        for url_path in server.STATIC_FILES:
            with self.subTest(url_path=url_path):
                self.assertTrue((ROOT / "web" / url_path.lstrip("/")).is_file())

    def test_every_tv_and_phone_page_exists(self) -> None:
        pages = {"index.html", "mic.html", "jarvis.html", "room.html",
                 "os.html"}
        self.assertTrue(pages <= {p.name for p in (ROOT / "web").glob("*.html")})

    def test_there_is_exactly_one_stage_page(self) -> None:
        """The stage spent its life as three generations of UI: a retired
        kiosk page at /tv, a designed OS nothing could reach at /os, and a
        wireframe on the actual TV. One renderer now, and the old ones must
        not quietly come back."""
        names = {p.name for p in (ROOT / "web").glob("*.html")}
        self.assertNotIn("tv.html", names)
        self.assertNotIn("stage.html", names)
        source = (ROOT / "server.py").read_text()
        # Since 2026-09-30 the appliance's /stage is the TV OS launcher
        # (tvos/home.html with tvos/bridge.js); the old OS still answers /tv.
        self.assertIn('stage=path == "/stage"', source)
        self.assertIn('"/tv": "os.html"', source)

    def test_ui_endpoint_literals_have_server_routes(self) -> None:
        source = "\n".join(p.read_text() for p in (ROOT / "ui" / "src").glob("*.js*"))
        get_paths = set(re.findall(r"useEndpoint\(['\"]([^'\"]+)", source))
        post_paths = set(re.findall(r"post\(['\"]([^'\"]+)", source))
        known_get = set(server.ROUTES["GET"])
        known_post = set(server.ROUTES["POST"])
        self.assertFalse({p.split("?", 1)[0] for p in get_paths} - known_get)
        self.assertFalse({p.split("?", 1)[0] for p in post_paths} - known_post)

    def test_dedicated_home_endpoint_is_registered(self) -> None:
        self.assertIn("/home", server.ROUTES["POST"])

    def test_the_stage_is_one_screen(self) -> None:
        """The OS had seven screens and a deck of pods. On 2026-09-01 Chris
        asked for it bare: one screen, a circle that swells when he speaks, a
        gear that opens settings, and nothing else. The deck must not come
        back, and the one piece of chrome must exist."""
        src = ROOT / "ui" / "src"
        self.assertFalse((src / "screens.jsx").exists())
        self.assertFalse((src / "Shell.jsx").exists())
        self.assertTrue((src / "Circle.jsx").exists())
        self.assertTrue((src / "Settings.jsx").exists())
        built = (ROOT / "web" / "os.html").read_text()
        for needle in ("circle", "gear", "Settings", "/mic/inputs", "/settings"):
            self.assertIn(needle, built)

    def test_the_settings_sheet_only_uses_routes_that_exist(self) -> None:
        """The sheet draws itself from GET /settings and writes back through
        POST /settings; the microphone picker rides /mic/inputs both ways."""
        for path in ("/settings", "/settings/voices", "/mic/inputs"):
            self.assertIn(path, server.ROUTES["GET"])
        for path in ("/settings", "/mic/inputs", "/stage/ack"):
            self.assertIn(path, server.ROUTES["POST"])

if __name__ == "__main__":
    unittest.main()
