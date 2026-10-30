"""The TV app keeps its camera and microphone grants across a rebuild.

Chris, 2026-10-30, to "Fix the TV app's signing so camera and mic stay
allowed?": "Yes, fix it".

Signed ad hoc, macOS knows the app by its exact bytes, so every rebuild asks
for the camera and the microphone again (on the TV, mid-call). Signed by one
fixed certificate, macOS's rule for the app reads "this bundle id, signed by
this certificate", and two different builds pass the same rule.

These run BurseStage/signing.sh with a scratch HOME, so the keychain they make
is a throwaway in a temporary folder and never the login keychain.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "BurseStage"
SIGNING = STAGE / "signing.sh"


@unittest.skipUnless(sys.platform == "darwin" and shutil.which("security"), "macOS signing only")
class TheTvAppKeepsItsGrantsTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.env = {**os.environ, "HOME": str(self.dir / "home")}
        (self.dir / "home").mkdir()

    def build(self, binary: str) -> Path:
        """A stand-in for build.sh's bundle: the real Info.plist, any binary."""
        app = self.dir / "BurseStage.app"
        shutil.rmtree(app, ignore_errors=True)
        (app / "Contents" / "MacOS").mkdir(parents=True)
        shutil.copy(STAGE / "Info.plist", app / "Contents" / "Info.plist")
        shutil.copy(binary, app / "Contents" / "MacOS" / "BurseStage")
        self.sh("sign", str(app))
        return app

    def sh(self, *args: str) -> str:
        out = subprocess.run([str(SIGNING), *args], env=self.env, cwd=STAGE,
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout + out.stderr

    @staticmethod
    def rule(app: Path) -> str:
        out = subprocess.run(["codesign", "-d", "-r-", str(app)], capture_output=True, text=True)
        return next(line for line in (out.stdout + out.stderr).splitlines() if "designated" in line)

    def test_build_signs_through_it(self) -> None:
        self.assertIn('./signing.sh sign "$APP"', (STAGE / "build.sh").read_text())
        self.assertNotIn("codesign --force --deep -s -", (STAGE / "build.sh").read_text())

    def test_two_builds_are_one_app_to_macos(self) -> None:
        made = self.sh()
        self.assertIn("Burse Stage", made)
        first = self.rule(self.build("/usr/bin/true"))
        second = self.rule(self.build("/usr/bin/false"))
        self.assertIn('identifier "com.chris.burse-stage" and certificate leaf = H"', first)
        self.assertEqual(first, second)
        self.assertIn("already made", self.sh())

    def test_a_machine_without_it_still_gets_a_runnable_app(self) -> None:
        app = self.build("/usr/bin/true")
        self.assertIn("cdhash", self.rule(app))
        subprocess.run(["codesign", "--verify", str(app)], check=True)


if __name__ == "__main__":
    unittest.main()
