"""A suite is a JSON file: which models, how many runs, prompt groups and a scorer."""

import hashlib
import json
from dataclasses import dataclass, field


@dataclass
class Prompt:
    id: str
    group: str
    text: str


@dataclass
class Suite:
    name: str
    models: list
    runs: int
    prompts: list
    scorer: dict
    system: str = ""
    params: dict = field(default_factory=dict)


def _pid(group, text):
    return group + ":" + hashlib.sha1(text.encode()).hexdigest()[:8]


def load(path):
    with open(path, encoding="utf-8") as f:
        return parse(json.load(f))


def parse(raw):
    for key in ("name", "models", "groups", "scorer"):
        if key not in raw:
            raise ValueError(f"suite is missing '{key}'")
    prompts = []
    for g in raw["groups"]:
        for text in g["prompts"]:
            prompts.append(Prompt(id=_pid(g["name"], text), group=g["name"], text=text))
    if not prompts:
        raise ValueError("suite has no prompts")
    runs = int(raw.get("runs", 20))
    if runs < 1:
        raise ValueError("runs must be at least 1")
    return Suite(
        name=raw["name"],
        models=list(raw["models"]),
        runs=runs,
        prompts=prompts,
        scorer=raw["scorer"],
        system=raw.get("system", ""),
        params=raw.get("params", {}),
    )
