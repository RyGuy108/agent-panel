"""Model providers. Each turns (model, system, prompt, sample) into answer text.

Models are named "provider:model", for example "anthropic:claude-sonnet-4-5",
"openai:gpt-5" or "fake:baseline". Only the standard library is used.
"""

import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.request


class ProviderError(RuntimeError):
    pass


def _post(url, headers, body, retries=4, timeout=120):
    data = json.dumps(body).encode()
    delay = 2.0
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            retryable = e.code == 429 or e.code >= 500
            if not retryable or attempt == retries:
                detail = e.read().decode(errors="replace")[:300]
                raise ProviderError(f"HTTP {e.code} from {url}: {detail}") from None
        except urllib.error.URLError as e:
            if attempt == retries:
                raise ProviderError(f"could not reach {url}: {e.reason}") from None
        time.sleep(delay)
        delay *= 2


class Anthropic:
    url = "https://api.anthropic.com/v1/messages"

    def __init__(self, key=None, max_tokens=1024, temperature=1.0):
        self.key = key or os.environ.get("ANTHROPIC_API_KEY")
        self.max_tokens = max_tokens
        self.temperature = temperature

    def complete(self, model, system, prompt, sample):
        if not self.key:
            raise ProviderError("ANTHROPIC_API_KEY is not set")
        body = {
            "model": model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        out = _post(self.url, {
            "x-api-key": self.key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }, body)
        return "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")


class OpenAI:
    url = "https://api.openai.com/v1/chat/completions"

    def __init__(self, key=None, temperature=1.0):
        self.key = key or os.environ.get("OPENAI_API_KEY")
        self.temperature = temperature

    def complete(self, model, system, prompt, sample):
        if not self.key:
            raise ProviderError("OPENAI_API_KEY is not set")
        messages = ([{"role": "system", "content": system}] if system else [])
        messages.append({"role": "user", "content": prompt})
        out = _post(self.url, {
            "authorization": "Bearer " + self.key,
            "content-type": "application/json",
        }, {"model": model, "messages": messages, "temperature": self.temperature})
        return out["choices"][0]["message"]["content"] or ""


class Fake:
    """Deterministic stand-in model for demos and tests.

    profiles maps a model name to either
      {"brands": {"Bose": 0.8, ...}, "max_items": 5}  -> a shopping-style list, or
      {"answers": [[weight, "text"], ...]}             -> one weighted canned answer.
    """

    def __init__(self, profiles):
        self.profiles = profiles

    def complete(self, model, system, prompt, sample):
        prof = self.profiles.get(model)
        if prof is None:
            raise ProviderError(f"no fake profile for '{model}'")
        seed = int(hashlib.sha256(f"{model}|{prompt}|{sample}".encode()).hexdigest()[:16], 16)
        rng = random.Random(seed)
        if "brands" in prof:
            picked = [b for b, w in prof["brands"].items() if rng.random() < w]
            rng.shuffle(picked)
            picked = picked[: prof.get("max_items", 5)]
            if not picked:
                return "It depends on what you need. I'd compare a few options in store."
            lines = [f"{i}. {b}: a solid choice." for i, b in enumerate(picked, 1)]
            return "Here are some good options:\n" + "\n".join(lines)
        total = sum(w for w, _ in prof["answers"])
        r = rng.random() * total
        for w, text in prof["answers"]:
            r -= w
            if r <= 0:
                return text
        return prof["answers"][-1][1]


def resolve(spec, fake_profiles=None):
    """Split 'provider:model' and return (client, model)."""
    if ":" not in spec:
        raise ValueError(f"model '{spec}' should look like provider:model")
    provider, model = spec.split(":", 1)
    if provider == "anthropic":
        return Anthropic(), model
    if provider == "openai":
        return OpenAI(), model
    if provider == "fake":
        return Fake(fake_profiles or {}), model
    raise ValueError(f"unknown provider '{provider}'")
