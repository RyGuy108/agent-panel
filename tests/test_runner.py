import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from agentpanel import cli, report, runner, suite
from agentpanel.store import Store

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "examples")


def load(name):
    return suite.load(os.path.join(EX, name))


class Runner(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "p.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_resume_skips_done_samples(self):
        s = load("headphones.json")
        s.runs = 5
        store = Store(self.db)
        quiet = lambda *a: None
        first = runner.run(s, store, "r1", log=quiet)
        again = runner.run(s, store, "r1", log=quiet)
        self.assertEqual(first["ok"], 2 * 7 * 5)
        self.assertEqual(again["ok"], 0)
        s.runs = 6
        more = runner.run(s, store, "r1", log=quiet)
        self.assertEqual(more["ok"], 2 * 7)
        store.close()

    def test_rates_match_profile(self):
        s = load("headphones.json")
        store = Store(self.db)
        runner.run(s, store, "r", log=lambda *a: None)
        rows, _ = report.summarize(store.results("r"))
        sony_a = [r for r in rows if r["model"] == "fake:model-a" and r["label"] == "Sony"]
        for r in sony_a:
            self.assertLessEqual(r["low"], 0.85)
            self.assertGreaterEqual(r["high"], 0.85 - 0.1)
            self.assertIn("prompt_low", r)
        store.close()

    def test_compare_finds_real_change_only(self):
        store = Store(self.db)
        quiet = lambda *a: None
        runner.run(load("headphones.json"), store, "before", log=quiet)
        runner.run(load("headphones.json"), store, "same", log=quiet)
        runner.run(load("headphones_after.json"), store, "after", log=quiet)
        # Identical profiles: different seeds are not used, so answers repeat exactly.
        same = report.compare(store.results("before"), store.results("same"))
        self.assertTrue(all(r["status"] == "same" for r in same))
        rows = report.compare(store.results("before"), store.results("after"))
        moved = {(r["model"], r["label"]) for r in rows if r["status"] == "up"}
        self.assertIn(("fake:model-b", "Nothing"), moved)
        self.assertFalse(any(r["model"] == "fake:model-a" and r["status"] in ("up", "down")
                             for r in rows))
        store.close()

    def test_compare_ignores_sampling_noise(self):
        # Same true rates, different samples: nothing should be called a change.
        s1 = load("headphones.json")
        s2 = load("headphones.json")
        for p in s2.prompts:
            p.text += " "  # new prompt text gives new fake samples, same profile
            p.id = p.id  # keep ids aligned with the first run
        store = Store(self.db)
        quiet = lambda *a: None
        runner.run(s1, store, "a", log=quiet)
        runner.run(s2, store, "b", log=quiet)
        rows = report.compare(store.results("a"), store.results("b"))
        self.assertFalse([r for r in rows if r["status"] in ("up", "down")])
        store.close()

    def test_code_suite_stages(self):
        s = load("devtool.json")
        s.runs = 10
        store = Store(self.db)
        runner.run(s, store, "c", log=lambda *a: None)
        rows, stages = report.summarize(store.results("c"))
        self.assertEqual(sum(stages[("fake:agent-v1", "upload")].values()), 20)
        v1 = next(r for r in rows if r["model"] == "fake:agent-v1")
        v2 = next(r for r in rows if r["model"] == "fake:agent-v2")
        self.assertGreater(v2["rate"], v1["rate"])
        store.close()

    def test_cli_end_to_end(self):
        path = os.path.join(EX, "headphones.json")
        out = io.StringIO()
        html = os.path.join(self.tmp.name, "r.html")
        with redirect_stdout(out):
            self.assertEqual(cli.main(["run", path, "--db", self.db, "--run", "x"]), 0)
            self.assertEqual(cli.main(["report", "--db", self.db, "--run", "x", "--html", html]), 0)
            self.assertEqual(cli.main(["report", "--db", self.db, "--run", "x", "--json"]), 0)
            self.assertEqual(cli.main(["plan", "--margin", "0.1"]), 0)
        self.assertIn("97 samples", out.getvalue())
        with open(html) as f:
            self.assertIn("<svg", f.read())

    def test_bad_suite(self):
        with self.assertRaises(ValueError):
            suite.parse({"name": "x", "models": [], "groups": [], "scorer": {}})


if __name__ == "__main__":
    unittest.main()
