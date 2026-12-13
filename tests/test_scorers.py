import json
import os
import unittest

from agentpanel import scorers

HERE = os.path.dirname(__file__)


class Brands(unittest.TestCase):
    def setUp(self):
        self.s = scorers.BrandScorer({"Sony": ["WH-1000XM5"], "Apple": ["AirPods"], "Nothing": []})

    def test_aliases_and_order(self):
        r = self.s.score("Try the WH-1000XM5 first, then AirPods Max.")
        self.assertEqual(r["labels"], {"Sony": True, "Apple": True, "Nothing": False})
        self.assertEqual(r["positions"], {"Sony": 1, "Apple": 2})

    def test_word_boundaries(self):
        r = self.s.score("Pineapple speakers are nothingburgers.")
        self.assertFalse(r["labels"]["Apple"])
        self.assertFalse(r["labels"]["Nothing"])
        self.assertTrue(self.s.score("NOTHING beats it")["labels"]["Nothing"])


class Code(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "..", "examples", "devtool.json")) as f:
            cfg = json.load(f)
        self.s = scorers.build(cfg["scorer"])
        self.answers = [t for _, t in cfg["params"]["fake"]["agent-v1"]["answers"]]

    def stage(self, text):
        return self.s.score(text)["stage"]

    def test_stages(self):
        texts = self.answers
        stages = sorted(self.stage(t) for t in texts)
        self.assertEqual(stages, sorted(["passed", "failed", "failed", "error", "not_used", "no_code"]))

    def test_passed_is_success(self):
        good = next(t for t in self.answers if "region='eu'" in t)
        r = self.s.score(good)
        self.assertTrue(r["labels"]["success"])

    def test_timeout(self):
        s = scorers.CodeScorer("{python} -c 'import time; time.sleep(5)'", timeout=1)
        r = s.score("```python\nx = 1\n```")
        self.assertEqual(r["stage"], "failed")
        self.assertIn("timed out", r["detail"])

    def test_extract_prefers_language(self):
        text = "```bash\npip install x\n```\n```python\nprint(1)\n```"
        self.assertEqual(scorers.extract_code(text), "print(1)\n")


if __name__ == "__main__":
    unittest.main()
