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

    def test_all_four_launch_agents_point_at_repo_entrypoints(self) -> None:
        plists = sorted((ROOT / "launchd").glob("*.plist"))
        self.assertEqual(len(plists), 4)
        entrypoints = set()
        for path in plists:
            with path.open("rb") as fh:
                data = plistlib.load(fh)
            self.assertTrue(data["RunAtLoad"])
            self.assertTrue(data["KeepAlive"])
            script = Path(data["ProgramArguments"][1]).name
            entrypoints.add(script)
            self.assertTrue((ROOT / script).is_file(), script)
        self.assertEqual(entrypoints,
                         {"server.py", "ears.py", "brain.py", "watcher.py"})

    def test_every_registered_static_asset_exists(self) -> None:
        for url_path in server.STATIC_FILES:
            with self.subTest(url_path=url_path):
                self.assertTrue((ROOT / "web" / url_path.lstrip("/")).is_file())

    def test_every_tv_and_phone_page_exists(self) -> None:
        pages = {"index.html", "mic.html", "jarvis.html", "tv.html",
                 "room.html", "os.html"}
        self.assertTrue(pages <= {p.name for p in (ROOT / "web").glob("*.html")})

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

    def test_os_screen_registry_matches_the_voice_contract(self) -> None:
        source = (ROOT / "ui" / "src" / "screens.jsx").read_text()
        block = source.split("export const SCREENS = {", 1)[1].split("}\n", 1)[0]
        names = set(re.findall(r"^\s{2}([a-z]+):", block, re.MULTILINE))
        self.assertEqual(names,
                         {"home", "rooms", "media", "money", "voice",
                          "auto", "systems"})
        built = (ROOT / "web" / "os.html").read_text()
        for name in names:
            self.assertIn(name, built)


if __name__ == "__main__":
    unittest.main()
