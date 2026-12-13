"""Runs every (model, prompt, sample) once, in parallel, under a rate limit."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import providers, scorers


class RateLimiter:
    """Allows at most `per_minute` calls per minute across threads."""

    def __init__(self, per_minute):
        self.interval = 60.0 / per_minute if per_minute else 0.0
        self.lock = threading.Lock()
        self.next_at = 0.0

    def wait(self):
        if not self.interval:
            return
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_at)
            self.next_at = start + self.interval
        if start > now:
            time.sleep(start - now)


def plan(suite, done=frozenset()):
    for spec in suite.models:
        for p in suite.prompts:
            for s in range(suite.runs):
                if (spec, p.id, s) not in done:
                    yield spec, p, s


def run(suite, store, run_id, workers=4, per_minute=60, note="", log=print):
    store.start_run(run_id, suite.name, note)
    scorer = scorers.build(suite.scorer)
    todo = list(plan(suite, store.done(run_id)))
    clients = {}
    for spec in suite.models:
        clients[spec] = providers.resolve(spec, suite.params.get("fake"))
    limiter = RateLimiter(per_minute)
    counts = {"ok": 0, "error": 0}
    lock = threading.Lock()

    def one(job):
        spec, prompt, sample = job
        client, model = clients[spec]
        if not isinstance(client, providers.Fake):
            limiter.wait()
        try:
            text = client.complete(model, suite.system, prompt.text, sample)
            result = scorer.score(text)
            store_args = (text, result, None)
        except providers.ProviderError as e:
            store_args = (None, None, str(e))
        with lock:
            store.put(run_id, spec, prompt.id, prompt.group, sample, *store_args)
            counts["error" if store_args[2] else "ok"] += 1

    if todo:
        log(f"{len(todo)} samples to run ({len(suite.models)} models, "
            f"{len(suite.prompts)} prompts, {suite.runs} runs each)")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, todo))
    return counts
