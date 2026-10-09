"""The check of what the Mini's town costs (tools/island_town_cost.py) fails over a limit."""
import io
import unittest
from contextlib import redirect_stdout

from tests import support  # noqa: F401  (forces the dev profile)
from homectl import island_town
from tools import island_town_cost as cost


class TheTownHasALimit(unittest.TestCase):
    def test_a_number_over_its_limit_fails(self):
        ok = {"cpu": 0.05, "memory": 70.0, "bytes": 12.0, "lines": 100}
        self.assertEqual(cost.judge(ok, cost.LIMITS), [])
        for k in cost.LIMITS:
            faults = cost.judge(ok, {**cost.LIMITS, k: ok[k] - 0.001})
            self.assertEqual(len(faults), 1, k)
            self.assertTrue(faults[0].startswith(k + " "), faults)
        self.assertEqual(cost.judge({**ok, "lines": 0}, cost.LIMITS), ["the town wrote nothing"])

    @unittest.skipUnless(island_town.node(), "no node on this machine")
    def test_a_real_run_fails_with_each_limit_set_below_its_number(self):
        took = cost.measure(3)
        self.assertGreater(took["lines"], 30, took)    # 20 pictures a second
        self.assertGreater(took["cpu"], 0, took)
        self.assertGreater(took["memory"], 10, took)
        self.assertGreater(took["bytes"], 1, took)
        low = {k: took[k] / 2 for k in cost.LIMITS}
        self.assertEqual(len(cost.judge(took, low)), 3, took)
        self.assertEqual(cost.judge(took, {k: took[k] * 2 for k in cost.LIMITS}), [])

    @unittest.skipUnless(island_town.node(), "no node on this machine")
    def test_the_check_exits_1_under_a_low_limit(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cost.main(["--seconds", "2", "--memory", "1"])
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("FAIL: memory", out.getvalue())


if __name__ == "__main__":
    unittest.main()
