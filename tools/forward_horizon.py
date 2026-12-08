#!/usr/bin/env python3
"""A FIXED horizon for every pre-registered forward test, derived from its filed evidence.

`docs/FORWARD_CLAIM_RULES.md` names an **evidence kill**: "at the fixed horizon, the
sample minimum or the pre-declared criterion is unmet -> remain research-only; no
post-hoc extension, no relabelling". Measured 2026-12-08, no forward test declared a
horizon, so that rule was unevaluable on every published surface:

  * `docs/strategy_hub/kyt_preregistrations.json` fixes the gate (min_closed_trades,
    t_min, pf_min) per test but no date at which an unmet sample becomes a failure;
  * the only date the page could print came from `progress.eta_date`, which is
    extrapolated from REALIZED pace -- a stalling test pushes its own deadline out
    every time it stalls, so the rule can never fire;
  * `FORWARD_CLAIM_RULES.md` also says "extending a horizon after seeing the result
    is the failure mode these rules exist to prevent", and with no filed horizon
    there was nothing to extend: any later date would have been the first one.

This module derives the horizon from the FILED in-sample evidence only, so it cannot
be fitted to a forward result:

    rate_per_day = in_sample.n / span_days(in_sample.first..last)
    implied_days = ceil(min_closed_trades / rate_per_day)
    horizon_days = clamp(implied_days, MIN_DAYS, MAX_DAYS)
    end_date     = forward_start + horizon_days

`MIN_DAYS` keeps a fast rule from being judged on a couple of weeks; `MAX_DAYS` caps
the wait so that a rule whose own trade rate could not produce the sample for many
years is judged at the cap rather than in 2039. A test that files no in-sample span
gets the cap with `method="default_cap"` and no implied figure -- never an invented
one.

The block is FROZEN once written: `check()` re-derives it from the same filed inputs
and fails when the two disagree, so editing `in_sample` (or the horizon itself) after
registration is visible as a defect instead of silently moving the deadline -- the
same defect class as moving a Bonferroni denominator.

State (evaluated against the artifact's own generated_at, never wall clock):

    N_MET         closed forward trades >= min_closed_trades  -> the ordinary gate decides
    EVIDENCE_KILL now >= end_date and n < min_closed_trades    -> remain research-only
    PRE_HORIZON   now < end_date and n < min_closed_trades     -> not yet due

Usage:

    python3 tools/forward_horizon.py --check                 # registry blocks reproduce
    python3 tools/forward_horizon.py --print                 # derived blocks, no writes
    python3 tools/forward_horizon.py --stamp --declared-at 2026-12-08T21:00:00Z
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFS = os.path.join(ROOT, "docs", "strategy_hub", "kyt_preregistrations.json")
DEFS_REVIEW = os.path.join(ROOT, "docs", "kyt_preregistrations.json")

MIN_DAYS = 180
MAX_DAYS = 1825
METHODS = ("rate_derived", "rate_derived_capped", "default_cap")
DECISION_RULE = ("at end_date, closed forward trades < min_closed_trades -> evidence kill: "
                 "remain research-only, no extension (an extension after seeing the result "
                 "is equivalent to adding trials)")


def _d(s):
    return datetime.date.fromisoformat(str(s)[:10])


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def parse_span_days(ins):
    """In-sample span in calendar days from `first`/`last` or a `window` "a..b" string."""
    ins = ins or {}
    first, last = ins.get("first"), ins.get("last")
    if not (first and last):
        win = str(ins.get("window") or "")
        if ".." in win:
            a, b = win.split("..", 1)
            first, last = a.strip(), b.strip()
    if not (first and last):
        return None
    try:
        return (_d(last) - _d(first)).days
    except (TypeError, ValueError):
        return None


def _min_closed(gate):
    gate = gate or {}
    v = gate.get("min_closed_trades", gate.get("min_n"))
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def derive(test, declared_at=None):
    """The frozen horizon block for one registry test, from that test's filed inputs."""
    fs = test.get("forward_start")
    if not fs:
        raise ValueError("%s: no forward_start, cannot derive a horizon" % test.get("id"))
    min_n = _min_closed(test.get("gate"))
    if not min_n:
        raise ValueError("%s: no gate.min_closed_trades/min_n, cannot derive a horizon"
                         % test.get("id"))
    ins = test.get("in_sample") or {}
    n_ins = ins.get("n")
    span = parse_span_days(ins)
    implied = None
    if isinstance(n_ins, (int, float)) and n_ins > 0 and span and span > 0:
        implied = int(math.ceil(min_n * span / float(n_ins)))
    if implied is None:
        horizon_days, method = MAX_DAYS, "default_cap"
    elif implied > MAX_DAYS:
        horizon_days, method = MAX_DAYS, "rate_derived_capped"
    else:
        horizon_days, method = max(MIN_DAYS, implied), "rate_derived"
    end = _d(fs) + datetime.timedelta(days=horizon_days)
    return {
        "end_date": end.isoformat(),
        "horizon_days": horizon_days,
        "method": method,
        "min_closed_trades": min_n,
        "in_sample_n": n_ins,
        "span_days": span,
        "implied_days": implied,
        "forward_start": str(fs)[:10],
        "decision_rule": DECISION_RULE,
        "declared_at": declared_at,
        "derived_by": "tools/forward_horizon.py",
    }


def state(horizon, now, n):
    """N_MET / EVIDENCE_KILL / PRE_HORIZON for one test at `now` (date or ISO string)."""
    horizon = horizon or {}
    end = horizon.get("end_date")
    min_n = horizon.get("min_closed_trades")
    if not end or min_n is None:
        return "UNKNOWN"
    try:
        min_n = int(min_n)
        n = int(n or 0)
    except (TypeError, ValueError):
        return "UNKNOWN"
    if n >= min_n:
        return "N_MET"
    now_d = _d(now.isoformat()) if hasattr(now, "isoformat") else _d(now)
    return "EVIDENCE_KILL" if now_d >= _d(end) else "PRE_HORIZON"


def kill_verdict(horizon, n):
    """The published verdict once a test is past its fixed horizon below the minimum.

    A runner has no horizon, so it keeps answering INSUFFICIENT_N; the filed rule says
    the claim must be withdrawn instead. One derivation, so the writer and the page
    cannot phrase the kill differently.
    """
    hor = horizon or {}
    return ("FORWARD_EVIDENCE_KILL (n=%s < %s closed forward trades at the fixed horizon "
            "%s; remain research-only, no extension)"
            % (n or 0, hor.get("min_closed_trades"), hor.get("end_date")))


def check(defs, now=None):
    """Problems with the frozen horizon blocks. Empty list == every block reproduces."""
    problems = []
    for t in defs.get("tests") or []:
        tid = t.get("id")
        block = t.get("horizon")
        if not isinstance(block, dict):
            problems.append("%s: no horizon block - the evidence kill has no fixed date "
                            "to fire at (run --stamp)" % tid)
            continue
        try:
            want = derive(t, declared_at=block.get("declared_at"))
        except ValueError as exc:
            problems.append(str(exc))
            continue
        if block.get("method") not in METHODS:
            problems.append("%s: horizon.method %r is not one of %s"
                            % (tid, block.get("method"), list(METHODS)))
        for key in ("horizon_days", "end_date", "min_closed_trades", "method"):
            if block.get(key) != want[key]:
                problems.append("%s: horizon.%s=%r does not reproduce from the filed "
                                "evidence (%r) - the deadline moved after registration"
                                % (tid, key, block.get(key), want[key]))
        try:
            if _d(block.get("end_date")) != _d(block.get("forward_start")) + \
                    datetime.timedelta(days=int(block.get("horizon_days"))):
                problems.append("%s: horizon.end_date != forward_start + horizon_days"
                                % tid)
        except (TypeError, ValueError):
            problems.append("%s: horizon block has no parseable forward_start/end_date" % tid)
        hd = block.get("horizon_days")
        if isinstance(hd, int) and not (MIN_DAYS <= hd <= MAX_DAYS):
            problems.append("%s: horizon_days %d outside [%d, %d]"
                            % (tid, hd, MIN_DAYS, MAX_DAYS))
    if now is not None:
        for t in defs.get("tests") or []:
            st = state(t.get("horizon"), now, ((t.get("realized") or {}).get("n")))
            if st == "EVIDENCE_KILL":
                problems.append("%s: past its fixed horizon %s with fewer than %s closed "
                                "forward trades - evidence kill applies (research-only)"
                                % (t.get("id"), (t.get("horizon") or {}).get("end_date"),
                                   (t.get("horizon") or {}).get("min_closed_trades")))
    return problems


def stamp(defs, declared_at):
    """Return a copy of `defs` with every test's horizon block derived and frozen."""
    out = json.loads(json.dumps(defs))
    for t in out.get("tests") or []:
        t["horizon"] = derive(t, declared_at=declared_at)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--defs", default=None)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    ap.add_argument("--stamp", action="store_true")
    ap.add_argument("--declared-at", default=None)
    ap.add_argument("--now", default=None)
    a = ap.parse_args(argv)
    path = a.defs or (DEFS if os.path.exists(DEFS) else DEFS_REVIEW)
    defs = load(path)
    if a.show:
        for t in defs.get("tests") or []:
            print(json.dumps({"id": t.get("id"), "horizon": derive(t, a.declared_at)},
                             indent=1))
    if a.stamp:
        declared_at = a.declared_at or datetime.datetime.now(
            datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        new = stamp(defs, declared_at)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(new, indent=2, ensure_ascii=False) + "\n")
        print("stamped %d test(s) in %s (declared_at %s)"
              % (len(new.get("tests") or []), path, declared_at))
    if a.check:
        problems = check(defs, now=a.now)
        if problems:
            print("HORIZON BLOCK PROBLEMS:")
            for p in problems:
                print("  " + p)
            return 1
        print("OK %d horizon block(s) reproduce from the filed evidence"
              % len(defs.get("tests") or []))
    return 0


if __name__ == "__main__":
    sys.exit(main())
