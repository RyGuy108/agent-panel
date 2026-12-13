"""Scorers turn one answer into labels.

brands -> which brands an answer mentions and in what order (the Mogura case)
code   -> whether an agent's code used the tool and passed a test, and if not,
          at which step it failed (the Xulux case)
regex  -> any yes/no labels from patterns
"""

import os
import re
import shlex
import subprocess
import sys
import tempfile

CODE_BLOCK = re.compile(r"```[ \t]*([A-Za-z0-9_+-]*)[ \t]*\n(.*?)```", re.S)

# Ordered from earliest to latest step, so a report can say where agents stop.
STAGES = ("no_code", "not_used", "error", "failed", "passed")


def _alias_pattern(alias):
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])", re.I)


class BrandScorer:
    def __init__(self, brands):
        if not brands:
            raise ValueError("brands scorer needs at least one brand")
        self.brands = {}
        for name, aliases in brands.items():
            pats = [_alias_pattern(a) for a in [name, *aliases]]
            self.brands[name] = pats

    def labels(self):
        return list(self.brands)

    def score(self, text):
        first = {}
        for name, pats in self.brands.items():
            hits = [m.start() for p in pats for m in [p.search(text)] if m]
            if hits:
                first[name] = min(hits)
        order = sorted(first, key=first.get)
        return {
            "labels": {name: name in first for name in self.brands},
            "positions": {name: order.index(name) + 1 for name in order},
        }


class RegexScorer:
    def __init__(self, labels):
        self.patterns = {k: re.compile(v, re.I | re.S) for k, v in labels.items()}

    def labels(self):
        return list(self.patterns)

    def score(self, text):
        return {"labels": {k: bool(p.search(text)) for k, p in self.patterns.items()}}


def extract_code(text, language="python"):
    blocks = CODE_BLOCK.findall(text)
    for lang, body in blocks:
        if lang.lower() in (language, "py" if language == "python" else language):
            return body
    return blocks[0][1] if blocks else None


class CodeScorer:
    """Runs the answer's code against a test in a scratch folder.

    This executes model-written code. Point `sandbox` at a container command
    (for example "docker run --rm --network none -v {dir}:/w -w /w python:3.12")
    when running untrusted suites.
    """

    def __init__(self, test, files=None, must_use=(), timeout=30, sandbox=""):
        self.test = test
        self.files = files or {}
        self.must_use = [re.compile(p) for p in must_use]
        self.timeout = timeout
        self.sandbox = sandbox

    def labels(self):
        return ["success"]

    def _run(self, cmd, cwd):
        python = "python" if self.sandbox else shlex.quote(sys.executable)
        argv = shlex.split(cmd.replace("{python}", python))
        if self.sandbox:
            argv = shlex.split(self.sandbox.replace("{dir}", shlex.quote(cwd))) + argv
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            r = subprocess.run(argv, cwd=cwd, env=env, capture_output=True,
                               text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return False, "timed out"
        return r.returncode == 0, (r.stderr or r.stdout)[-500:]

    def score(self, text):
        code = extract_code(text)
        if code is None:
            return self._result("no_code")
        if self.must_use and not all(p.search(code) for p in self.must_use):
            return self._result("not_used")
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "solution.py"), "w", encoding="utf-8") as f:
                f.write(code)
            for name, body in self.files.items():
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(body)
            ok, out = self._run("{python} -E -s -c 'import solution'", d)
            if not ok:
                return self._result("error", out)
            ok, out = self._run(self.test, d)
            return self._result("passed" if ok else "failed", out)

    @staticmethod
    def _result(stage, detail=""):
        return {"labels": {"success": stage == "passed"}, "stage": stage, "detail": detail}


def build(cfg):
    kind = cfg.get("type")
    if kind == "brands":
        return BrandScorer(cfg["brands"])
    if kind == "regex":
        return RegexScorer(cfg["labels"])
    if kind == "code":
        return CodeScorer(cfg["test"], cfg.get("files"), cfg.get("must_use", ()),
                          cfg.get("timeout", 30), cfg.get("sandbox", ""))
    raise ValueError(f"unknown scorer type '{kind}'")
