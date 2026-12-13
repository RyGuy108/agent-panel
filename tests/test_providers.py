import time
import unittest
from unittest import mock

from agentpanel import providers, runner


class Providers(unittest.TestCase):
    def test_anthropic_request_shape(self):
        seen = {}

        def fake_post(url, headers, body, **kw):
            seen.update(url=url, headers=headers, body=body)
            return {"content": [{"type": "text", "text": "hi"}, {"type": "tool_use"}]}

        with mock.patch.object(providers, "_post", fake_post):
            out = providers.Anthropic(key="k").complete("m", "sys", "q", 0)
        self.assertEqual(out, "hi")
        self.assertEqual(seen["headers"]["x-api-key"], "k")
        self.assertEqual(seen["body"]["system"], "sys")
        self.assertEqual(seen["body"]["messages"], [{"role": "user", "content": "q"}])

    def test_openai_request_shape(self):
        def fake_post(url, headers, body, **kw):
            self.assertEqual(body["messages"][0]["role"], "system")
            return {"choices": [{"message": {"content": "ok"}}]}

        with mock.patch.object(providers, "_post", fake_post):
            self.assertEqual(providers.OpenAI(key="k").complete("m", "s", "q", 0), "ok")

    def test_missing_key(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(providers.ProviderError):
                providers.Anthropic().complete("m", "", "q", 0)

    def test_resolve(self):
        client, model = providers.resolve("fake:x", {"x": {"answers": [[1, "a"]]}})
        self.assertEqual(model, "x")
        self.assertEqual(client.complete("x", "", "q", 0), "a")
        with self.assertRaises(ValueError):
            providers.resolve("nocolon")

    def test_fake_is_deterministic(self):
        f = providers.Fake({"m": {"brands": {"A": 0.5, "B": 0.5}}})
        self.assertEqual(f.complete("m", "", "q", 3), f.complete("m", "", "q", 3))

    def test_rate_limiter_spaces_calls(self):
        lim = runner.RateLimiter(1200)  # one call per 50 ms
        start = time.monotonic()
        for _ in range(5):
            lim.wait()
        self.assertGreaterEqual(time.monotonic() - start, 0.18)


if __name__ == "__main__":
    unittest.main()
