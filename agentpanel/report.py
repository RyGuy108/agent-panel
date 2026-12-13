"""Turns stored samples into rates with intervals, and compares two runs."""

import html
import random
from collections import defaultdict

from .stats import benjamini_hochberg, runs_needed, two_proportion, wilson


def _cells(results):
    """(model, group, label) -> {prompt: [0/1, ...]}"""
    cells = defaultdict(lambda: defaultdict(list))
    for model, prompt, group, _sample, res in results:
        for label, hit in res["labels"].items():
            cells[(model, group, label)][prompt].append(1 if hit else 0)
    return cells


def prompt_bootstrap(by_prompt, reps=1000, seed=0):
    """95% interval that treats prompts, not samples, as the unit.

    Answers to one prompt are correlated, so a group with a few prompts run many
    times is less certain than its sample count suggests. Resample prompts,
    then samples within each prompt.
    """
    rng = random.Random(seed)
    prompts = list(by_prompt.values())
    stats = []
    for _ in range(reps):
        hits = total = 0
        for _ in prompts:
            xs = prompts[rng.randrange(len(prompts))]
            draw = [xs[rng.randrange(len(xs))] for _ in xs]
            hits += sum(draw)
            total += len(draw)
        stats.append(hits / total)
    stats.sort()
    return (stats[int(0.025 * reps)], stats[int(0.975 * reps) - 1])


def summarize(results, margin=0.05):
    rows = []
    positions = defaultdict(list)
    stages = defaultdict(lambda: defaultdict(int))
    for model, _prompt, group, _s, res in results:
        for label, pos in res.get("positions", {}).items():
            positions[(model, group, label)].append(pos)
        if "stage" in res:
            stages[(model, group)][res["stage"]] += 1
    for key, by_prompt in sorted(_cells(results).items()):
        model, group, label = key
        k = sum(sum(v) for v in by_prompt.values())
        n = sum(len(v) for v in by_prompt.values())
        lo, hi = wilson(k, n)
        row = {
            "model": model, "group": group, "label": label,
            "k": k, "n": n, "rate": k / n if n else 0.0, "low": lo, "high": hi,
            "prompts": len(by_prompt),
            "spread": (min(sum(v) / len(v) for v in by_prompt.values()),
                       max(sum(v) / len(v) for v in by_prompt.values())),
            "runs_for_margin": runs_needed(margin, k / n if n else 0.5),
        }
        if len(by_prompt) >= 3:
            row["prompt_low"], row["prompt_high"] = prompt_bootstrap(by_prompt)
        if positions.get(key):
            row["mean_position"] = sum(positions[key]) / len(positions[key])
        rows.append(row)
    return rows, {k: dict(v) for k, v in stages.items()}


def compare(before, after, min_effect=0.10, q=0.05):
    """Which rates really moved between two runs.

    A change counts only if it is significant after a false discovery rate
    correction across every rate compared, and at least `min_effect` in size.
    A large move that is not significant is reported as 'needs more runs'.
    """
    a, b = _cells(before), _cells(after)
    keys = sorted(set(a) & set(b))
    rows = []
    for key in keys:
        k1 = sum(sum(v) for v in a[key].values())
        n1 = sum(len(v) for v in a[key].values())
        k2 = sum(sum(v) for v in b[key].values())
        n2 = sum(len(v) for v in b[key].values())
        diff, p = two_proportion(k1, n1, k2, n2)
        rows.append({"model": key[0], "group": key[1], "label": key[2],
                     "before": k1 / n1, "after": k2 / n2, "diff": diff, "p": p})
    keep = benjamini_hochberg([r["p"] for r in rows], q)
    for r, sig in zip(rows, keep):
        if sig and abs(r["diff"]) >= min_effect:
            r["status"] = "up" if r["diff"] > 0 else "down"
        elif abs(r["diff"]) >= min_effect:
            r["status"] = "needs more runs"
        else:
            r["status"] = "same"
    return rows


def pct(x):
    return f"{100 * x:5.1f}%"


def text_table(rows, stages=None, label_filter=None):
    out = [f"{'model':<28} {'group':<16} {'label':<16} {'rate':>7}  {'95% interval':<17} {'n':>5}  note"]
    for r in rows:
        if label_filter and r["label"] not in label_filter:
            continue
        note = []
        if "prompt_low" in r:
            note.append(f"across prompts {pct(r['prompt_low']).strip()}-{pct(r['prompt_high']).strip()}")
        if "mean_position" in r:
            note.append(f"avg position {r['mean_position']:.1f}")
        out.append(f"{r['model'][:28]:<28} {r['group'][:16]:<16} {r['label'][:16]:<16} "
                   f"{pct(r['rate'])}  {pct(r['low'])}-{pct(r['high']).strip():<8} {r['n']:>5}  "
                   + "; ".join(note))
    if stages:
        out.append("")
        out.append("Where agents stopped (code scorer):")
        for (model, group), counts in sorted(stages.items()):
            total = sum(counts.values())
            parts = [f"{s} {counts.get(s, 0)}" for s in
                     ("no_code", "not_used", "error", "failed", "passed")]
            out.append(f"  {model} / {group}: " + ", ".join(parts) + f" (of {total})")
    return "\n".join(out)


def compare_table(rows):
    out = [f"{'model':<28} {'group':<16} {'label':<16} {'before':>7} {'after':>7} {'p':>7}  status"]
    for r in rows:
        out.append(f"{r['model'][:28]:<28} {r['group'][:16]:<16} {r['label'][:16]:<16} "
                   f"{pct(r['before'])} {pct(r['after'])} {r['p']:7.3f}  {r['status']}")
    return "\n".join(out)


def html_report(rows, title):
    """One self-contained HTML page: a bar per rate with its interval."""
    bar_w, row_h = 360, 22
    parts = [f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>",
             "<style>body{font:14px system-ui;margin:24px;color:#222}"
             "h2{font-size:15px;margin:20px 0 6px}svg text{font-size:12px}</style>",
             f"<h1>{html.escape(title)}</h1>"]
    by_model_group = defaultdict(list)
    for r in rows:
        by_model_group[(r["model"], r["group"])].append(r)
    for (model, group), items in sorted(by_model_group.items()):
        items.sort(key=lambda r: -r["rate"])
        h = row_h * len(items) + 10
        parts.append(f"<h2>{html.escape(model)} &middot; {html.escape(group)}</h2>")
        parts.append(f'<svg width="{bar_w + 260}" height="{h}">')
        for i, r in enumerate(items):
            y = i * row_h + 4
            x0 = 150
            parts.append(f'<text x="0" y="{y + 13}">{html.escape(r["label"][:20])}</text>')
            parts.append(f'<rect x="{x0}" y="{y + 3}" width="{bar_w * r["rate"]:.1f}" '
                         f'height="12" fill="#5b8def"/>')
            lo, hi = x0 + bar_w * r["low"], x0 + bar_w * r["high"]
            parts.append(f'<line x1="{lo:.1f}" x2="{hi:.1f}" y1="{y + 9}" y2="{y + 9}" '
                         f'stroke="#222" stroke-width="1.5"/>')
            parts.append(f'<text x="{x0 + bar_w + 10}" y="{y + 13}">'
                         f'{100 * r["rate"]:.0f}% ({100 * r["low"]:.0f}-{100 * r["high"]:.0f}), '
                         f'n={r["n"]}</text>')
        parts.append("</svg>")
    return "\n".join(parts)
