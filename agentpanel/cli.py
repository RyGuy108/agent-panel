"""agent-panel command line."""

import argparse
import json
import sys
import time

from . import __version__, report, runner, suite as suite_mod
from .stats import runs_needed
from .store import Store


def cmd_run(a):
    s = suite_mod.load(a.suite)
    store = Store(a.db)
    run_id = a.run or time.strftime("%Y%m%d-%H%M%S")
    counts = runner.run(s, store, run_id, workers=a.workers, per_minute=a.per_minute, note=a.note)
    print(f"run {run_id}: {counts['ok']} new samples, {counts['error']} errors")
    for model, prompt, sample, err in store.errors(run_id)[:5]:
        print(f"  error {model} {prompt} #{sample}: {err}")
    rows, stages = report.summarize(store.results(run_id))
    print(report.text_table(rows, stages))
    store.close()
    return 1 if counts["error"] and not counts["ok"] else 0


def cmd_report(a):
    store = Store(a.db)
    results = store.results(a.run)
    if not results:
        print(f"no results for run '{a.run}'", file=sys.stderr)
        return 1
    rows, stages = report.summarize(results, margin=a.margin)
    if a.json:
        print(json.dumps({"rows": rows, "stages": {f"{m}|{g}": v for (m, g), v in stages.items()}},
                         indent=2))
    else:
        print(report.text_table(rows, stages, a.label))
        short = [r for r in rows if r["n"] < r["runs_for_margin"]]
        if short:
            print(f"\n{len(short)} rates have fewer samples than a ±{a.margin:.0%} interval needs "
                  f"(worst case {max(r['runs_for_margin'] for r in short)} samples).")
    if a.html:
        with open(a.html, "w", encoding="utf-8") as f:
            f.write(report.html_report(rows, f"agent-panel: {a.run}"))
        print(f"wrote {a.html}")
    store.close()
    return 0


def cmd_compare(a):
    store = Store(a.db)
    before, after = store.results(a.before), store.results(a.after)
    if not before or not after:
        print("both runs need results", file=sys.stderr)
        return 1
    rows = report.compare(before, after, min_effect=a.min_effect, q=a.q)
    total = len(rows)
    if a.changed:
        rows = [r for r in rows if r["status"] != "same"]
    print(report.compare_table(rows))
    moved = [r for r in rows if r["status"] in ("up", "down")]
    print(f"\n{len(moved)} rates moved by at least {a.min_effect:.0%} after correcting for "
          f"{total} comparisons.")
    store.close()
    return 2 if moved and a.fail_on_change else 0


def cmd_plan(a):
    n = runs_needed(a.margin, a.rate)
    print(f"{n} samples per rate for a ±{a.margin:.0%} interval"
          + (f" at a rate near {a.rate:.0%}" if a.rate != 0.5 else " (worst case)"))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="agent-panel",
                                description="How often do AI models pick or succeed with this?")
    p.add_argument("--version", action="version", version=f"agent-panel {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="sample every model on every prompt")
    r.add_argument("suite")
    r.add_argument("--db", default="panel.db")
    r.add_argument("--run", help="run id (default: timestamp); reuse it to resume")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--per-minute", type=float, default=60)
    r.add_argument("--note", default="")
    r.set_defaults(fn=cmd_run)

    rp = sub.add_parser("report", help="rates with 95%% intervals for one run")
    rp.add_argument("--db", default="panel.db")
    rp.add_argument("--run", required=True)
    rp.add_argument("--margin", type=float, default=0.05)
    rp.add_argument("--label", action="append", help="only these labels")
    rp.add_argument("--html")
    rp.add_argument("--json", action="store_true")
    rp.set_defaults(fn=cmd_report)

    c = sub.add_parser("compare", help="which rates really changed between two runs")
    c.add_argument("--db", default="panel.db")
    c.add_argument("--before", required=True)
    c.add_argument("--after", required=True)
    c.add_argument("--min-effect", type=float, default=0.10)
    c.add_argument("--q", type=float, default=0.05, help="false discovery rate")
    c.add_argument("--changed", action="store_true", help="hide rates that stayed the same")
    c.add_argument("--fail-on-change", action="store_true", help="exit 2 if anything moved (for CI)")
    c.set_defaults(fn=cmd_compare)

    pl = sub.add_parser("plan", help="how many samples a rate needs")
    pl.add_argument("--margin", type=float, default=0.05)
    pl.add_argument("--rate", type=float, default=0.5)
    pl.set_defaults(fn=cmd_plan)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
