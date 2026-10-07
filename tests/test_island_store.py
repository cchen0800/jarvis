"""The saved island on disk (homectl/island_store.py).

Each test points the store at a temporary folder. Nothing here touches var/.
"""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import support  # noqa: F401  dev profile
from homectl import island, island_store


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "island.json"
        self.store = island_store.Store(self.path, clock=lambda: 1791381600.0)   # 2026-10-07 07:00 in LA

    def tearDown(self):
        self.dir.cleanup()

    def test_a_dev_run_keeps_its_own_file(self):
        self.assertEqual(island_store.FILE.name, "island.dev.json")

    def test_no_file_is_no_island(self):
        self.assertIsNone(self.store.load())

    def test_what_is_saved_loads(self):
        self.store.save(island.new(7))
        self.assertEqual(self.store.load(), island.new(7))

    def test_a_crash_in_the_middle_of_a_write_leaves_the_old_file_whole(self):
        self.store.save(island.new(7))
        before = self.path.read_bytes()
        with patch.object(island_store.json, "dump", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.store.save(island.new(8))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir() if p.suffix != ".lock"),
                         ["island.json"])

    def test_an_older_version_still_loads(self):
        old = island.new(7)
        del old["version"]                      # version 0: the shape before the version number
        self.path.write_text(json.dumps(old))
        isl = self.store.load()
        self.assertEqual(isl["version"], island.VERSION)
        self.assertEqual(isl["seed"], 7)

    def test_a_newer_version_is_refused_and_left_alone(self):
        new = dict(island.new(7), version=island.VERSION + 1)
        self.path.write_text(json.dumps(new))
        with self.assertRaises(island_store.TooNew):
            self.store.load()
        self.assertEqual(json.loads(self.path.read_text()), new)

    def test_two_writers_both_land(self):
        self.store.save(dict(island.new(7), count=0))
        start = threading.Barrier(8)

        def one():
            start.wait()
            for _ in range(20):
                self.store.update(lambda isl: dict(isl, count=isl["count"] + 1))
        threads = [threading.Thread(target=one) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.store.load()["count"], 160)

    def test_an_update_that_is_refused_writes_nothing(self):
        self.store.save(island.new(7))
        before = self.path.read_bytes()

        def refuse(isl):
            raise island.Refused("Read the news first.")
        with self.assertRaises(island.Refused):
            self.store.update(refuse)
        self.assertEqual(self.path.read_bytes(), before)

    def test_the_first_update_starts_from_nothing(self):
        isl = self.store.update(lambda isl: isl or island.new(9))
        self.assertEqual(isl["seed"], 9)
        self.assertEqual(self.store.load()["seed"], 9)

    def test_a_broken_file_is_moved_aside_and_reported(self):
        self.path.write_text('{"version": 1, "seed": ')
        with self.assertLogs("homectl.island_store", "WARNING") as logs:
            self.assertIsNone(self.store.load())
        aside = self.path.parent / "island.broken-20261007-070000.json"
        self.assertEqual(aside.read_text(), '{"version": 1, "seed": ')
        self.assertFalse(self.path.exists())
        self.assertIn(aside.name, logs.output[0])
        self.assertEqual(self.store.broken, aside)


if __name__ == "__main__":
    unittest.main()
