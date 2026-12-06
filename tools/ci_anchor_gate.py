#!/usr/bin/env python3
"""Standalone anchor-stamp CI gate for fte (source of record).

Verifies that the four anchor rows in docs/strategy_hub/strategies_hub.json
carry the canonical benchmark stamps, and that every row with a benchmark
object carries an ann_method provenance stamp.  Designed to run on
ubuntu-latest with no SPY cache — it only reads the hub JSON and compares
stored values against fixed constants within a 0.10 pp tolerance.

Canonical values (from origin/main's fixed generator, full-history SPY cache):
  HERMES-N07: 8.6 LAGS_BENCHMARK
  PC-09:      11.9 LAGS_BENCHMARK
  BOND_TLT_TREND: 8.7 LAGS_BENCHMARK
  ETF-SWEEP-1: 9.0 BEATS_BENCHMARK

A cache-less regen silently falls back to a 10y yfinance series and deflates
these stamps (e.g. N07 3.6 BEATS instead of 8.6 LAGS).  Exits non-zero on any
mismatch so a stale hub is refused before it can be committed/deployed.
"""

import json
import sys

CANONICAL = {
    "HERMES-N07": {"bench": 8.6, "verdict": "LAGS_BENCHMARK"},
    "PC-09": {"bench": 11.9, "verdict": "LAGS_BENCHMARK"},
    "BOND_TLT_TREND": {"bench": 8.7, "verdict": "LAGS_BENCHMARK"},
    "ETF-SWEEP-1": {"bench": 9.0, "verdict": "BEATS_BENCHMARK"},
}

TOLERANCE = 0.10  # percentage points


def load_hub(hub_path):
    try:
        with open(hub_path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"HUB FILE MISSING: {hub_path}", file=sys.stderr)
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"HUB FILE NOT JSON: {hub_path}: {e}", file=sys.stderr)
        sys.exit(1)


def check_anchors(hub):
    failures = []
    strategies = hub.get("strategies", hub.get("rows", []))
    rows = {s.get("id"): s for s in strategies}

    for aid, spec in CANONICAL.items():
        row = rows.get(aid)
        if row is None:
            failures.append({
                "anchor": aid,
                "status": "MISSING_ROW",
                "stored_bench": "",
                "stored_verdict": "",
                "expected_bench": spec["bench"],
                "expected_verdict": spec["verdict"],
            })
            continue

        bench_obj = row.get("benchmark") if isinstance(row.get("benchmark"), dict) else None
        bench_stored = bench_obj.get("bench_ann_pct") if bench_obj else None
        verdict_stored = bench_obj.get("verdict") if bench_obj else None

        bench_ok = False
        if bench_stored is not None:
            try:
                bench_ok = abs(float(bench_stored) - spec["bench"]) <= TOLERANCE
            except (ValueError, TypeError):
                bench_ok = False

        verdict_ok = verdict_stored == spec["verdict"] if verdict_stored is not None else False

        if not bench_ok or not verdict_ok:
            failures.append({
                "anchor": aid,
                "status": "MISMATCH" if (bench_stored is not None or verdict_stored is not None) else "MISSING_BENCHMARK",
                "stored_bench": str(bench_stored) if bench_stored is not None else "",
                "stored_verdict": str(verdict_stored) if verdict_stored is not None else "",
                "expected_bench": spec["bench"],
                "expected_verdict": spec["verdict"],
            })
    return failures


def check_ann_method(hub):
    """Fail if any row with a benchmark object lacks benchmark.ann_method."""
    missing = []
    strategies = hub.get("strategies", hub.get("rows", []))
    for s in strategies:
        b = s.get("benchmark")
        if b is None:
            continue
        if not isinstance(b, dict) or not b.get("ann_method"):
            missing.append(s.get("id", "<no-id>"))
    return missing


FWD_IDS = [
    "CR-05", "CR-09", "EQ-03", "EQ-04", "EQ-05",
    "ET-02", "ET-03", "ET-04", "ET-05", "ET-07",
]


def check_fwd_window(hub):
    """Fail if any canonical forward_window declaration is missing from the hub.

    The forward_window flags are submitter intent to track a row forward.  A
    regen from a stale checkout (or one that loses the dedupe union) silently
    drops them while leaving anchors valid — this gate closes that gap.
    """
    strategies = hub.get("strategies", hub.get("rows", []))
    present = {s.get("id") for s in strategies if s.get("forward_window")}
    missing = [i for i in FWD_IDS if i not in present]
    return missing


FWD_IDS = [
    "CR-05", "CR-09", "EQ-03", "EQ-04", "EQ-05",
    "ET-02", "ET-03", "ET-04", "ET-05", "ET-07",
]


def check_fwd_window(hub):
    """Fail if any canonical forward_window declaration is missing from the hub.

    The forward_window flags are submitter intent to track a row forward.  A
    regen from a stale checkout (or one that loses the dedupe union) silently
    drops them while leaving anchors valid — this gate closes that gap.
    """
    strategies = hub.get("strategies", hub.get("rows", []))
    present = {s.get("id") for s in strategies if s.get("forward_window")}
    missing = [i for i in FWD_IDS if i not in present]
    return missing


def print_table(failures):
    headers = ["Anchor", "Status", "Stored Bench", "Stored Verdict", "Expected Bench", "Expected Verdict"]
    widths = [16, 20, 14, 18, 15, 18]

    def fmt_row(cells):
        return " | ".join(f"{str(c):<{widths[i]}}" for i, c in enumerate(cells))

    print(f"\n{'Anchor Stamp CI Gate Report'.center(sum(widths) + 3 * (len(widths) - 1))}")
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))
    print(fmt_row(headers))
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))

    if not failures:
        for aid in CANONICAL:
            print(fmt_row([aid, "OK", str(CANONICAL[aid]["bench"]), CANONICAL[aid]["verdict"],
                           str(CANONICAL[aid]["bench"]), CANONICAL[aid]["verdict"]]))
    else:
        for f in failures:
            print(fmt_row([f["anchor"], f["status"], f["stored_bench"], f["stored_verdict"],
                           str(f["expected_bench"]), f["expected_verdict"]]))
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))


def main():
    hub_path = sys.argv[1] if len(sys.argv) > 1 else "docs/strategy_hub/strategies_hub.json"
    check_am = "--check-ann-method" in sys.argv[1:]

    hub = load_hub(hub_path)
    failures = check_anchors(hub)
    print_table(failures)
    ok = not failures

    check_fwd = "--check-fwd-window" in sys.argv[1:]
    if check_fwd:
        missing_fwd = check_fwd_window(hub)
        print(f"forward_window declaration check: {len(missing_fwd)} missing of {len(FWD_IDS)} declared ids")
        if missing_fwd:
            print("  missing fwd ids: " + ", ".join(missing_fwd))
            ok = False
        else:
            print("forward_window declaration check: OK (all 10 declared ids present)")

    if check_am:
        missing = check_ann_method(hub)
        print(f"ann_method stamp check: {len(missing)} row(s) with a benchmark but no ann_method")
        if missing:
            print("  missing stamps on: " + ", ".join(missing[:20]))
            if len(missing) > 20:
                print(f"  ... and {len(missing) - 20} more")
            ok = False
        else:
            print("ann_method stamp check: OK (all benchmarked rows stamped)")

    if not ok:
        print(f"ANCHOR STAMP FAILURES DETECTED ({len(failures)}/{len(CANONICAL)})")
        sys.exit(1)
    print("All anchor stamps verified: OK")
    sys.exit(0)


if __name__ == "__main__":
    main()
