import math
import random
import unittest

from agentpanel import stats


class Stats(unittest.TestCase):
    def test_wilson_known_value(self):
        lo, hi = stats.wilson(8, 10)
        self.assertAlmostEqual(lo, 0.4902, places=3)
        self.assertAlmostEqual(hi, 0.9433, places=3)

    def test_wilson_edges(self):
        lo, hi = stats.wilson(0, 20)
        self.assertEqual(lo, 0.0)
        self.assertGreater(hi, 0.1)
        self.assertEqual(stats.wilson(0, 0), (0.0, 1.0))

    def test_wilson_covers_true_rate(self):
        rng = random.Random(1)
        covered = 0
        for _ in range(2000):
            k = sum(rng.random() < 0.3 for _ in range(50))
            lo, hi = stats.wilson(k, 50)
            covered += lo <= 0.3 <= hi
        self.assertGreater(covered / 2000, 0.93)

    def test_runs_needed(self):
        self.assertEqual(stats.runs_needed(0.05), 385)
        self.assertLess(stats.runs_needed(0.05, 0.1), 385)
        with self.assertRaises(ValueError):
            stats.runs_needed(0)

    def test_two_proportion(self):
        diff, p = stats.two_proportion(50, 100, 50, 100)
        self.assertEqual(diff, 0)
        self.assertAlmostEqual(p, 1.0)
        diff, p = stats.two_proportion(20, 100, 45, 100)
        self.assertAlmostEqual(diff, 0.25)
        self.assertLess(p, 0.001)
        self.assertAlmostEqual(stats.two_proportion(45, 100, 20, 100)[1], p)

    def test_benjamini_hochberg(self):
        keep = stats.benjamini_hochberg([0.001, 0.04, 0.03, 0.5], q=0.05)
        self.assertEqual(keep, [True, False, False, False])
        keep = stats.benjamini_hochberg([0.01, 0.02, 0.03], q=0.05)
        self.assertEqual(keep, [True, True, True])
        self.assertEqual(stats.benjamini_hochberg([]), [])


if __name__ == "__main__":
    unittest.main()
