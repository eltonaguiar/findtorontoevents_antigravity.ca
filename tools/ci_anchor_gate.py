#!/usr/bin/env python3
"""Standalone anchor-stamp CI gate for fte (source of record).

Verifies that the four anchor rows in docs/strategy_hub/strategies_hub.json
carry the canonical benchmark stamps, and that every row with a benchmark
object carries an ann_method provenance stamp.  Designed to run on
ubuntu-latest with no SPY cache — it only reads the hub JSON and compares
stored values against fixed constants within a 0.10 pp tolerance.

Canonical values (from origin/main's fixed generator, full-history class panels):
  HERMES-N07: 8.6 LAGS_BENCHMARK
  PC-09:      10.7 BEATS_BENCHMARK  (IWC micro-cap baseline; SPY before 2026-12-08)
  BOND_TLT_TREND: -0.1 BEATS_BENCHMARK  (TLT price baseline over 2004-01-23..2026-05-07)
      Until 2026-12-06 this read 8.7 LAGS: the TLT panel was missing from the cache, so the
      benchmark silently fell back to SPY. The panel cache was repaired at 2026-12-06 23:00Z and
      the four class baselines (TLT/GLD/BTC/EURUSD) now resolve; hand-recomputed TLT buy-and-hold
      over the row's own window is -0.09%/yr, matching the stored -0.1. A regression back to the
      SPY fallback now FAILS this gate (stored would be ~8.7, expected -0.1).
  ETF-SWEEP-1: 9.0 BEATS_BENCHMARK

This file is the ONLY authority for those four stamps.  AUTHORITY_CHANGED below
is the date the canon last moved; `--print-canon` dumps the values and that date
so a cron prompt or a page quoting an older number is visibly stale instead of
plausibly current.  Markdown prose is checked against this same dict by
tools/anchor_prose_check.py (tests/test_anchor_canon_prose.py).

A cache-less regen silently falls back to a 10y yfinance series and deflates
these stamps (e.g. N07 3.6 BEATS instead of 8.6 LAGS).  Exits non-zero on any
mismatch so a stale hub is refused before it can be committed/deployed.
"""

import json
import sys

CANONICAL = {
    "HERMES-N07": {"bench": 8.6, "verdict": "LAGS_BENCHMARK"},
    # 2026-12-08: 10.7 BEATS, not 11.9 LAGS. PC-09 is a PENNY row and PENNY now
    # benchmarks against IWC (micro-cap buy-and-hold) instead of SPY - the equity
    # index flattered a sub-$3 micro-cap rule. Hand-recomputed from the published
    # panel (docs/strategy_hub/class_benchmarks/IWC_1d.csv, 2009-12-28..2026-01-30)
    # = 10.72%/yr, so the row's own 11.2%/yr BEATS by +0.5. A regression to the SPY
    # fallback reads ~11.9 LAGS and fails here, which is the point of the anchor.
    "PC-09": {"bench": 10.7, "verdict": "BEATS_BENCHMARK"},
    # 2026-12-06: -0.1 BEATS, not 8.7 LAGS. 8.7 was the SPY fallback mistakenly used for the
    # TLT baseline while the TLT panel was absent; with the panel restored the row benchmarks
    # against TLT itself (hand-checked -0.09%/yr over its own 2004-2026 window).
    "BOND_TLT_TREND": {"bench": -0.1, "verdict": "BEATS_BENCHMARK"},
    "ETF-SWEEP-1": {"bench": 9.0, "verdict": "BEATS_BENCHMARK"},
}

# The date the canon last moved.  Printed on every run and by --print-canon, so a
# prompt, page or COMS note that quotes a different value can be dated: anything
# older than this is a SPY-fallback-era stamp, not a competing authority.
#   2026-12-06  BOND_TLT_TREND: 8.7 LAGS -> -0.1 BEATS (TLT panel restored)
#   2026-12-08  PC-09:         11.9 LAGS -> 10.7 BEATS (PENNY now benchmarks IWC)
AUTHORITY_CHANGED = "2026-12-08"

TOLERANCE = 0.10  # percentage points


def canon():
    """The four anchor stamps, as id -> {bench, verdict} (copy, not the object)."""
    return {aid: dict(spec) for aid, spec in CANONICAL.items()}


def canon_banner():
    """One line naming the authority, the date it changed, and the stamps."""
    stamps = ", ".join(
        "{0} {1} {2}".format(aid, spec["bench"], spec["verdict"].replace("_BENCHMARK", ""))
        for aid, spec in CANONICAL.items())
    return ("Canon authority: tools/ci_anchor_gate.py  |  AUTHORITY_CHANGED = {0}  |  {1}"
            .format(AUTHORITY_CHANGED, stamps))


def canon_document():
    """Machine-readable canon for prompt/page checks (--print-canon)."""
    return {
        "authority": "tools/ci_anchor_gate.py",
        "authority_changed": AUTHORITY_CHANGED,
        "tolerance_pp": TOLERANCE,
        "anchors": canon(),
        "note": ("A value that differs from these was recorded before AUTHORITY_CHANGED "
                 "(SPY-fallback era) and is superseded, not canonical."),
    }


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


OOS_MIN_DATED_TRADES = 75  # 60/40 split with >=30 per side needs >=75 trades


def _trade_entry_key(trade):
    """Resolve a trade's entry date across the key families the ledgers use."""
    if not isinstance(trade, dict):
        return None
    for key in ("entry_ts", "entry_date", "entry_utc"):
        if trade.get(key):
            return key
    return None


def check_oos_rows(hub):
    """Fail if a row with enough dated trades has no out-of-sample split block.

    apply_oos_split() needs >=40 trades, a 60/40 cut and >=30 per side, i.e.
    >=75 dated trades.  The split used to key on entry_ts/exit_ts only, so every
    ledger stamped entry_date/entry_utc was silently skipped and rendered as
    "no data" instead of "untested".  A regen from a stale checkout reintroduces
    that silently, so this gate asserts the invariant structurally.
    """
    strategies = hub.get("strategies", hub.get("rows", []))
    missing = []
    date_keyed = 0
    for s in strategies:
        trades = (s.get("evidence") or {}).get("trades") or []
        dated = [t for t in trades if _trade_entry_key(t)]
        if len(dated) < OOS_MIN_DATED_TRADES:
            continue
        keys = {_trade_entry_key(t) for t in dated}
        is_date_keyed = bool(keys & {"entry_date", "entry_utc"})
        if is_date_keyed:
            date_keyed += 1
        if not s.get("oos"):
            missing.append({
                "id": s.get("id", "<no-id>"),
                "n": len(dated),
                "key_family": "date" if is_date_keyed else "ts",
            })
    return missing, date_keyed


BENCH_SANITY_CAP = 5000.0  # |strat_ann_pct| above this is the additive-compound bug class


def check_bench_method(hub):
    """Fail if the per-row benchmark method regressed to capital-double-counting.

    benchmark_vs_spy() now stamps per-row ann_method and an overlapping_holds
    flag, and for rules whose hold spans overlap near-daily entries it chains
    only non-overlapping legs.  A regen from a pre-fix checkout keeps every
    anchor valid while restoring the additive compounded figure (observed:
    HERMES-CRYPTO-MTF20-50 205,978 %/yr instead of 36.8), so this gate asserts
    the method structurally: every benchmarked row must carry overlapping_holds,
    overlapping rows must name the chain method, and no annualised figure may
    exceed the sanity cap.
    """
    strategies = hub.get("strategies", hub.get("rows", []))
    failures = []
    n_overlap = 0
    n_bench = 0
    for s in strategies:
        b = s.get("benchmark")
        if not isinstance(b, dict):
            continue
        n_bench += 1
        sid = s.get("id", "<no-id>")
        if "overlapping_holds" not in b:
            failures.append(sid + ": missing overlapping_holds")
            continue
        if b.get("overlapping_holds") is True:
            n_overlap += 1
            method = str(b.get("ann_method") or "")
            if not method.startswith("non-overlapping chain"):
                failures.append(sid + ": overlapping_holds=True but ann_method is not the chain method")
        try:
            ann = abs(float(b.get("strat_ann_pct")))
        except (TypeError, ValueError):
            ann = None
        if ann is not None and ann > BENCH_SANITY_CAP:
            failures.append("{0}: |strat_ann_pct|={1:.0f} exceeds sanity cap {2:.0f}".format(sid, ann, BENCH_SANITY_CAP))
    return failures, n_bench, n_overlap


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
    if "--print-canon" in sys.argv[1:]:
        # No hub needed: this is the answer to "what is canon, and since when?".
        print(json.dumps(canon_document(), indent=2, sort_keys=True))
        return 0

    hub_path = sys.argv[1] if len(sys.argv) > 1 else "docs/strategy_hub/strategies_hub.json"
    check_am = "--check-ann-method" in sys.argv[1:]
    check_bm = "--check-bench-method" in sys.argv[1:]

    print(canon_banner())
    print("A prompt or page quoting any other value is STALE as of {0}, not current."
          .format(AUTHORITY_CHANGED))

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

    check_oos = "--check-oos-rows" in sys.argv[1:]
    if check_oos:
        missing_oos, date_keyed = check_oos_rows(hub)
        total_oos = sum(1 for s in hub.get("strategies", hub.get("rows", [])) if s.get("oos"))
        print(f"oos split check: {total_oos} row(s) carry an OOS block; "
              f"{date_keyed} date-keyed row(s) have >= {OOS_MIN_DATED_TRADES} dated trades")
        if missing_oos:
            print(f"  MISSING OOS on {len(missing_oos)} row(s) with >= {OOS_MIN_DATED_TRADES} dated trades:")
            for m in missing_oos[:20]:
                print(f"    {m['id']} (n={m['n']}, {m['key_family']}-keyed)")
            if len(missing_oos) > 20:
                print(f"    ... and {len(missing_oos) - 20} more")
            ok = False
        else:
            print("oos split check: OK (every row with enough dated trades has a holdout)")

    if check_bm:
        bm_failures, n_bench, n_overlap = check_bench_method(hub)
        print("benchmark method check: {0} benchmarked row(s), {1} overlapping-hold row(s)".format(n_bench, n_overlap))
        if bm_failures:
            print("  METHOD REGRESSIONS on {0} row(s):".format(len(bm_failures)))
            for f in bm_failures[:20]:
                print("    " + f)
            if len(bm_failures) > 20:
                print("    ... and {0} more".format(len(bm_failures) - 20))
            ok = False
        else:
            print("benchmark method check: OK (every benchmarked row carries overlapping_holds; overlapping rows use the non-overlapping chain)")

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
        print(f"GATE FAILURES DETECTED (anchor mismatches {len(failures)}/{len(CANONICAL)}; "
              "see the check lines above for the failing section)")
        sys.exit(1)
    print("All anchor stamps verified: OK")
    sys.exit(0)


if __name__ == "__main__":
    main()
