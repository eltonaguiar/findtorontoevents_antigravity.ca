"""Field-test report: per-slot n / mean / CI / kill status from a ledger.

Reads marks via ``ledger.read_marks(path)``, groups them by slot key
(``mark.get("slot") or mark.get("strategy")``) and, for each slot, computes
n, mean, standard error, a 95% confidence interval (mean +/- 1.96*sem) and
a kill status against caller-supplied thresholds such as
``{"min_n": 20, "min_mean": 0.0}``. Stdlib only.
"""

import math
from statistics import mean, stdev

from ledger import read_marks

Z95 = 1.96

# Numeric mark fields tried, in order, for the per-slot mean.
DEFAULT_VALUE_KEYS = ("pnl", "return", "value")

__all__ = ["slot_key", "analyze_slot", "analyze_ledger", "summary_table"]


def slot_key(mark):
    """Return mark.get('slot') or mark.get('strategy'), or None if neither."""
    return mark.get("slot") or mark.get("strategy")


def _value(mark, value_keys):
    """Return the first finite numeric value found under any value key."""
    for key in value_keys:
        if key not in mark:
            continue
        value = mark[key]
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)) and math.isfinite(value):
            return float(value)
    return None


def analyze_slot(slot, marks, value_keys=DEFAULT_VALUE_KEYS, thresholds=None):
    """Compute one report row for the marks of a single slot."""
    thresholds = dict(thresholds or {})
    values = [v for mark in marks if (v := _value(mark, value_keys)) is not None]
    n = len(values)
    if n > 1:
        m = mean(values)
        sem = stdev(values) / math.sqrt(n)
    elif n == 1:
        m = values[0]
        sem = 0.0
    else:
        m = 0.0
        sem = 0.0
    margin = Z95 * sem
    min_n = thresholds.get("min_n", 0)
    min_mean = thresholds.get("min_mean", float("-inf"))
    kill = n < min_n or m < min_mean
    return {
        "slot": slot,
        "n": n,
        "mean": m,
        "stderr": sem,
        "ci_lo": m - margin,
        "ci_hi": m + margin,
        "kill": bool(kill),
        "status": "KILL" if kill else "PASS",
    }


def analyze_ledger(path, thresholds=None, value_keys=DEFAULT_VALUE_KEYS):
    """Read a ledger and return one report row per slot, in first-seen order."""
    thresholds = dict(thresholds or {})
    groups = {}
    order = []
    for mark in read_marks(path):
        key = slot_key(mark)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(mark)
    return [analyze_slot(k, groups[k], value_keys, thresholds) for k in order]


def summary_table(rows):
    """Render report rows as a plain-text aligned table."""
    headers = ["slot", "n", "mean", "stderr", "ci_lo", "ci_hi", "status"]
    numeric = {1, 2, 3, 4, 5}
    body = []
    for r in rows:
        slot = "" if r["slot"] is None else str(r["slot"])
        body.append([
            slot,
            str(r["n"]),
            f"{r['mean']:.4f}",
            f"{r['stderr']:.4f}",
            f"{r['ci_lo']:.4f}",
            f"{r['ci_hi']:.4f}",
            r["status"],
        ])
    widths = [len(h) for h in headers]
    for row in body:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    lines = [" ".join(h.ljust(w) for h, w in zip(headers, widths))]
    lines.append(" ".join("-" * w for w in widths))
    for row in body:
        cells = [
            cell.ljust(w) if i not in numeric else cell.rjust(w)
            for i, (cell, w) in enumerate(zip(row, widths))
        ]
        lines.append(" ".join(cells))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys

    rows = analyze_ledger(sys.argv[1]) if len(sys.argv) > 1 else []
    print(summary_table(rows))
