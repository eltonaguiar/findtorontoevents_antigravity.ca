#!/usr/bin/env python3
"""Static schedule analysis for GitHub Actions workflows: zero API calls.

Computes, for every workflow whose `on:` declares `schedule`:

  * the true minimum gap between fires (from the cron itself, not a guess),
  * the declared `timeout-minutes` ceiling across its jobs,
  * whether a run can still be in flight when the next one is due
    (timeout > gap), which is the structural cause of a backlog that no
    amount of retrying fixes,
  * whether a cron fires at minute 0 (the window GitHub documents as its
    busiest, where scheduled runs are most likely to be delayed or dropped),
  * the largest declared timeout for a job with no timeout at all (the
    default is 360 minutes, which is longer than most of these intervals).

Usage:
    python3 tools/gha_cadence_static.py            # human report
    python3 tools/gha_cadence_static.py --json     # machine output
"""

import argparse
import glob
import json
import sys
from datetime import date, datetime, timedelta

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML required")

WORKFLOWS = ".github/workflows/*.yml"
DEFAULT_TIMEOUT = 360  # GitHub's default job timeout, in minutes
HORIZON_DAYS = 400


def field_values(spec, lo, hi):
    """Expand one cron field into the set of matching integers."""
    values = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, step_s = part.split("/", 1)
            step = int(step_s)
        if part in ("*", "?"):
            start, end = lo, hi
        elif "-" in part:
            a, b = part.split("-", 1)
            start, end = int(a), int(b)
        else:
            start = end = int(part)
        base = start
        values.update(v for v in range(start, end + 1) if (v - base) % step == 0)
    return values


def cron_fires(expr, horizon_days=HORIZON_DAYS, start=None):
    """All fire datetimes for a 5-field cron within the horizon."""
    parts = expr.split()
    if len(parts) != 5:
        return []
    minutes = field_values(parts[0], 0, 59)
    hours = field_values(parts[1], 0, 23)
    doms = field_values(parts[2], 1, 31)
    months = field_values(parts[3], 1, 12)
    dows = {d % 7 for d in field_values(parts[4], 0, 7)}
    dom_wild = parts[2] in ("*", "?")
    dow_wild = parts[4] in ("*", "?")

    day = (start or date(2026, 1, 1))
    fires = []
    for offset in range(horizon_days):
        d = day + timedelta(days=offset)
        if d.month not in months:
            continue
        cron_dow = (d.weekday() + 1) % 7  # cron: 0 = Sunday
        if dom_wild and dow_wild:
            day_ok = True
        elif dom_wild:
            day_ok = cron_dow in dows
        elif dow_wild:
            day_ok = d.day in doms
        else:
            # Standard cron ORs day-of-month and day-of-week when both are restricted.
            day_ok = d.day in doms or cron_dow in dows
        if not day_ok:
            continue
        for h in sorted(hours):
            for m in sorted(minutes):
                fires.append(datetime(d.year, d.month, d.day, h, m))
    return fires


def min_gap_minutes(exprs):
    """Smallest gap between consecutive fires across several cron expressions."""
    fires = []
    for e in exprs:
        fires.extend(cron_fires(e))
    fires.sort()
    if len(fires) < 2:
        return None
    return min((b - a).total_seconds() / 60 for a, b in zip(fires, fires[1:]))


def reusable_timeout(uses, with_inputs):
    """Effective timeout for a job that calls a reusable workflow.

    A job's own `timeout-minutes:` is the only thing GitHub enforces, but a
    caller that passes `with.timeout-minutes` is relying on the callee to set
    it. Reading only the caller's job key reported three false "unbounded"
    jobs; two of them were bounded this way. So resolve the chain instead of
    assuming absence.
    """
    if isinstance(with_inputs, dict) and isinstance(with_inputs.get("timeout-minutes"), int):
        return with_inputs["timeout-minutes"]
    if not isinstance(uses, str) or not uses.startswith("./"):
        return None
    path = uses[2:]
    try:
        callee = yaml.safe_load(open(path, encoding="utf-8", errors="replace")) or {}
    except (OSError, yaml.YAMLError):
        return None
    inputs = ((callee.get("on") or {}).get("workflow_call") or {}).get("inputs") or {}
    default = (inputs.get("timeout-minutes") or {}).get("default")
    return default if isinstance(default, int) else None


def analyse():
    rows = []
    for path in sorted(glob.glob(WORKFLOWS)):
        try:
            doc = yaml.safe_load(open(path, encoding="utf-8", errors="replace")) or {}
        except yaml.YAMLError as exc:
            rows.append({"file": path, "error": f"yaml: {exc}"})
            continue
        on = doc.get("on", doc.get(True)) or {}
        if not (isinstance(on, dict) and "schedule" in on):
            continue
        exprs = [c.get("cron") for c in (on.get("schedule") or [])
                 if isinstance(c, dict) and c.get("cron")]
        if not exprs:
            continue
        jobs = doc.get("jobs") or {}
        timeouts = []
        for job in jobs.values():
            if not isinstance(job, dict):
                timeouts.append(DEFAULT_TIMEOUT)
                continue
            own = job.get("timeout-minutes")
            if isinstance(own, int):
                timeouts.append(own)
                continue
            inherited = reusable_timeout(job.get("uses"), job.get("with"))
            timeouts.append(inherited if inherited else DEFAULT_TIMEOUT)
        declared = [t for t in timeouts if t != DEFAULT_TIMEOUT]
        declared = declared or []
        gap = min_gap_minutes(exprs)
        rows.append({
            "file": path,
            "crons": exprs,
            "gap_minutes": gap,
            "max_timeout": max(timeouts) if timeouts else DEFAULT_TIMEOUT,
            "implicit_timeout_jobs": sum(1 for t in timeouts if t == DEFAULT_TIMEOUT),
            "minute_zero": any(e.split()[0].lstrip("0") in ("", "0") for e in exprs),
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    rows = analyse()
    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    overlap = [r for r in rows if r.get("gap_minutes") and r["max_timeout"] > r["gap_minutes"]]
    overlap.sort(key=lambda r: -(r["max_timeout"] / r["gap_minutes"]))
    minute_zero = [r for r in rows if r.get("minute_zero")]

    print(f"scheduled workflows: {len(rows)}")
    print(f"fires at minute 0: {len(minute_zero)}")
    print(f"timeout exceeds its own gap (can overlap itself): {len(overlap)}\n")

    print("=== overlap risk (worst first) ===")
    for r in overlap:
        ratio = r["max_timeout"] / r["gap_minutes"]
        print(f"  x{ratio:>4.1f}  timeout {r['max_timeout']:>4}m  gap {r['gap_minutes']:>7.0f}m  "
              f"{r['file']}  {r['crons']}")

    print("\n=== minute-0 crons ===")
    for r in minute_zero:
        print(f"  {r['file']}  {r['crons']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
