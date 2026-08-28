from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401
from homectl import dashboard, live


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.file_patch = patch.object(dashboard, "FILE", Path(self.tmp.name) / "home.json")
        self.file_patch.start()

    def tearDown(self) -> None:
        self.file_patch.stop()
        self.tmp.cleanup()

    def test_tasks_only_reach_home_when_explicitly_added(self) -> None:
        self.assertEqual(dashboard.tasks(), [])
        first = dashboard.add_task("Ship the home screen")
        dashboard.add_task("Call the dentist")
        self.assertEqual([row["text"] for row in dashboard.tasks()],
                         ["Ship the home screen", "Call the dentist"])
        dashboard.complete_task(first["task"]["id"])
        self.assertEqual([row["text"] for row in dashboard.tasks()],
                         ["Call the dentist"])

    def test_voice_tool_warns_that_home_tasks_are_room_visible(self) -> None:
        declarations = live.TOOLS[1]["function_declarations"]
        tool = next(row for row in declarations if row["name"] == "home_task")
        self.assertIn("anyone", tool["description"])
        self.assertIn("sensitive", tool["description"])

    def test_news_failure_returns_a_honest_empty_feed(self) -> None:
        with (patch.object(dashboard, "_NEWS_ITEMS", []),
              patch.object(dashboard, "_NEWS_AT", 0),
              patch.object(dashboard, "_fetch_feed", side_effect=OSError("offline"))):
            out = dashboard.news(force=True)
        self.assertEqual(out["items"], [])
        self.assertTrue(out["stale"])


if __name__ == "__main__":
    unittest.main()
