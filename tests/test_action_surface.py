"""Every action Jarvis can call must survive one round against the simulator.

The detailed table lives in tools/qa_actions.py; this gate folds it into the
main QA run so a broken tool fails `./qa.py`, not just a hand-run script.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from tests import support  # noqa: F401  dev profile before any actuator import

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import qa_actions  # noqa: E402


class ActionSurfaceContractTests(unittest.TestCase):
    def test_every_jarvis_action_passes_against_the_simulator(self) -> None:
        rows = qa_actions.run()
        self.assertTrue(rows, "the walk recorded no actions")
        failures = [(t, a, note) for t, a, status, note in rows
                    if status == qa_actions.FAIL]
        self.assertEqual(failures, [], f"failing actions: {failures}")

    def test_the_walk_covers_the_whole_allowed_toolset(self) -> None:
        rows = qa_actions.run()
        walked = {t for t, *_ in rows}
        for tool in qa_actions.JARVIS_TOOLS:
            self.assertIn(tool, walked, f"{tool} was never exercised")


if __name__ == "__main__":
    unittest.main()
