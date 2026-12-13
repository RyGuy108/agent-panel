"""SQLite store. One row per (run, model, prompt, sample), so an interrupted run resumes."""

import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run TEXT PRIMARY KEY, suite TEXT, started REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS samples (
  run TEXT, model TEXT, prompt TEXT, grp TEXT, sample INTEGER,
  text TEXT, result TEXT, error TEXT, created REAL,
  PRIMARY KEY (run, model, prompt, sample)
);
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def start_run(self, run, suite, note=""):
        self.db.execute("INSERT OR IGNORE INTO runs VALUES (?,?,?,?)", (run, suite, time.time(), note))
        self.db.commit()

    def runs(self):
        return self.db.execute("SELECT run, suite, started, note FROM runs ORDER BY started").fetchall()

    def done(self, run):
        rows = self.db.execute(
            "SELECT model, prompt, sample FROM samples WHERE run=? AND error IS NULL", (run,))
        return {(m, p, s) for m, p, s in rows}

    def put(self, run, model, prompt, group, sample, text, result, error=None):
        self.db.execute(
            "INSERT OR REPLACE INTO samples VALUES (?,?,?,?,?,?,?,?,?)",
            (run, model, prompt, group, sample, text,
             json.dumps(result) if result is not None else None, error, time.time()))
        self.db.commit()

    def results(self, run):
        rows = self.db.execute(
            "SELECT model, prompt, grp, sample, result FROM samples "
            "WHERE run=? AND error IS NULL ORDER BY model, prompt, sample", (run,))
        return [(m, p, g, s, json.loads(r)) for m, p, g, s, r in rows]

    def errors(self, run):
        return self.db.execute(
            "SELECT model, prompt, sample, error FROM samples WHERE run=? AND error IS NOT NULL",
            (run,)).fetchall()
