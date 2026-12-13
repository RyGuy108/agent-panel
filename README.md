# agent-panel

How often does an AI model recommend your brand, or get your developer tool working? One answer tells you almost nothing. In a SparkToro and Gumshoe study, the same prompt gave the same list of brands less than 1 time in 100.

agent-panel asks each model the same prompts many times. It reports each rate with a 95% interval and says how many samples a trustworthy number needs. It also tells you which rates really changed between two runs.

It covers two use cases:

- **Brand visibility:** which brands an answer mentions and in what order, with aliases (`WH-1000XM5` counts as Sony).
- **Agent success with a devtool:** the agent's code runs against a test, and every failure is labeled with the step where the agent stopped: no code, didn't use the tool, code doesn't import, test failed, or passed.

Standard library only. Python 3.9+.

## Quick start

```bash
pip install .
agent-panel run examples/headphones.json --run before
agent-panel run examples/headphones_after.json --run after
agent-panel compare --before before --after after --changed
agent-panel run examples/devtool.json --run dev
agent-panel report --run dev --html dev.html
agent-panel plan --margin 0.05
```

The examples use `fake:` models, so they run offline. For real models, set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` and name models like `anthropic:claude-sonnet-4-5` or `openai:gpt-5`.

Example compare output:

```
model          group             label        before   after      p  status
fake:model-b   budget            Nothing        4.2%   23.3%  0.000  up
fake:model-b   budget            Sennheiser    34.2%   23.3%  0.064  needs more runs
fake:model-b   noise-cancelling  Nothing        6.9%   39.4%  0.000  up
```

Example devtool output:

```
Where agents stopped (code scorer):
  fake:agent-v1 / upload: no_code 9, not_used 7, error 5, failed 11, passed 18 (of 50)
  fake:agent-v2 / upload: no_code 2, not_used 3, error 0, failed 11, passed 34 (of 50)
```

## Suites

A suite is a JSON file:

```json
{
  "name": "headphones",
  "models": ["anthropic:claude-sonnet-4-5", "openai:gpt-5"],
  "runs": 40,
  "system": "",
  "groups": [{"name": "budget", "prompts": ["Best cheap wireless headphones?"]}],
  "scorer": {"type": "brands", "brands": {"Sony": ["WH-1000XM5"], "Bose": []}}
}
```

Scorers:

- `brands`: `{"brands": {"Name": ["alias", ...]}}`. Matches whole words, ignoring case.
- `regex`: `{"labels": {"label": "pattern"}}`.
- `code`: `{"test": "{python} -E -s test_task.py", "files": {...}, "must_use": ["acme_sdk"], "timeout": 30, "sandbox": ""}`. The answer's first code block becomes `solution.py`, next to the files you list.

The code scorer runs model-written code. For untrusted suites, set `sandbox` to a container prefix, for example `docker run --rm --network none -v {dir}:/w -w /w python:3.12`.

## How the numbers work

- **Rate interval:** a Wilson score interval over all samples in a group.
- **Prompt spread:** for groups with 3 or more prompts, a second interval resamples prompts first and then samples within each prompt. Answers to one prompt are correlated, so this interval is the honest one when a few prompts were run many times.
- **Samples needed:** `plan` and `report` give the number of samples a rate needs for a chosen margin. A ±5% interval needs up to 385.
- **Compare:** a two-proportion z-test for each rate, then Benjamini-Hochberg across all of them. A rate counts as changed only if it survives that correction and moved by at least `--min-effect` (10% by default). A big move that isn't significant is reported as `needs more runs`.

## Storage

Results go to SQLite (`panel.db` by default), one row per model, prompt and sample. If a run stops partway, run the same `--run` id again and it picks up from there. Raising `runs` in the suite and re-running adds only the new samples.

## Tests

```bash
python -m unittest discover -s tests -t . -v
```
