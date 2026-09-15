import threading
import time
import unittest
from unittest.mock import patch
from datetime import datetime
from tests import support  # noqa: F401
from homectl import today


class VoiceContextTests(unittest.TestCase):
    def test_cold_context_does_not_wait_for_slow_sources_or_duplicate_refresh(self):
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        def slow():
            entered.set()
            release.wait(2)
            finished.set()
        with patch.object(today, '_CACHE', {'at': 0, 'facts': None}), \
             patch.object(today, '_REFRESH_LOCK', threading.Lock()), \
             patch.object(today, 'facts', side_effect=slow) as fetch:
            try:
                start = time.monotonic()
                self.assertEqual(today.cached_block(), '')
                self.assertLess(time.monotonic()-start, 0.1)
                self.assertTrue(entered.wait(1))
                self.assertEqual(today.cached_block(), '')
                self.assertEqual(fetch.call_count, 1)
            finally:
                release.set()
                self.assertTrue(finished.wait(1))
                with today._REFRESH_LOCK:
                    pass

    def test_recent_context_is_dated_and_yesterdays_is_not_used(self):
        now = time.time()
        stamp = datetime.fromtimestamp(now)
        row = {'day':stamp.strftime('%Y-%m-%d'), 'weekday':stamp.strftime('%A'), 'lines':['Known task']}
        with patch.object(today, '_CACHE', {'at':now-5, 'facts':row}):
            self.assertIn('Known task', today.cached_block(now))
            self.assertIn('Snapshot collected', today.cached_block(now))
            row['day']='2000-01-01'
            self.assertEqual(today.cached_block(now), '')
