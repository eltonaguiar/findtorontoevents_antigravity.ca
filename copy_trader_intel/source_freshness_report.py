#!/usr/bin/env python3
"""copy_trader_intel/source_freshness_report.py

Staleness watchdog for Copy Trader Intelligence data files.

WHY: the copy-trader-intelligence workflow runs green yet many per-source data
files have gone un-updated for weeks (e.g. binance/htx/dydx picks frozen since
2026-10, and 68 files untouched since 2026-05-23). Because the workflow wraps
each scraper step in `continue-on-error: true`, a dead feed is invisible: the
job still succeeds. This script makes staleness visible and fails the run when
an EXPECTED-ACTIVE source is older than the allowed threshold.

Design:
- `active_sources`: the sources the workflow is supposed to refresh every run.
  Files in this list with age > `max_age_days` are treated as a hard failure.
- `known_static`: files that are legitimately one-time/long-lived (research
  pulls, strategy profiles, trader databases) and are NOT expected to change
  every run. They are reported but never fail the run.
- Anything else is reported as informational (age only, no fail).

Output: writes `copy_trader_intel/data/source_freshness.json` (a manifest the
dashboard/audit can read) and prints a human-readable table. Exit code 1 if
any active source is stale.
"""
import json
import os
import sys
from datetime import datetime, timezone

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
MAX_AGE_DAYS = int(os.environ.get("CT_MAX_AGE_DAYS", "7"))

# Sources that MUST be refreshed by the copy-trader run. If any of these is
# older than MAX_AGE_DAYS, the run fails loudly.
ACTIVE_SOURCES = [
    "active_picks.json",
    "binance_picks.json",
    "bitget_picks.json",
    "bybit_picks.json",
    "bingx_picks.json",
    "clone_active_picks.json",
    "coinglass_picks.json",
    "consensus_active_picks.json",
    "copin_picks.json",
    "dex_picks.json",
    "dydx_picks.json",
    "gains_picks.json",
    "gate_picks.json",
    "gmx_picks.json",
    "highscore_active_picks.json",
    "htx_picks.json",
    "hyperliquid_picks.json",
    "multi_asset_bond_picks.json",
    "okx_picks.json",
    "polymarket_picks.json",
    "variation_active_picks.json",
]

# Files that are legitimately long-lived; reported but never fail.
KNOWN_STATIC = [
    "backtest_results.json",
    "closed_trades.json",
    "consensus_backtest.json",
    "copytrader_database.json",
    "extracted_strategies.json",
    "health_report.json",
    "learned_strategies.json",
    "multi_asset_dashboard_data.json",
    "multi_asset_scores.json",
    "pick_rejection_log.json",
    "quality_backtest_results.json",
    "scored_picks.json",
    "strategy_profiles.json",
    "technical_analysis.json",
    "trader_dna_profiles.json",
    "trader_performance.json",
    "unified_copytrade_candidates.json",
    "unified_trader_research.json",
    "wallet_strategy_profiles.json",
]


def age_days(json_file: str):
    try:
        mtime = os.path.getmtime(json_file)
    except OSError:
        return None
    dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
    return (datetime.now(tz=timezone.utc) - dt).total_seconds() / 86400.0


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    manifest = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "max_age_days": MAX_AGE_DAYS,
        "entries": [],
        "stale_active": [],
        "verdict": "ok",
    }
    failed = False

    files = sorted(f for f in os.listdir(DATA_DIR) if f.endswith(".json"))
    for f in files:
        full = os.path.join(DATA_DIR, f)
        age = age_days(full)
        entry = {"file": f, "age_days": round(age, 2) if age is not None else None}
        if f in ACTIVE_SOURCES:
            entry["class"] = "active"
            if age is not None and age > MAX_AGE_DAYS:
                entry["status"] = "STALE"
                manifest["stale_active"].append(f)
                failed = True
            else:
                entry["status"] = "fresh" if age is not None else "missing"
        elif f in KNOWN_STATIC:
            entry["class"] = "static"
            entry["status"] = "ok"
        else:
            entry["class"] = "other"
            entry["status"] = "info"
        manifest["entries"].append(entry)

    manifest["verdict"] = "FAIL" if failed else "ok"
    with open(os.path.join(DATA_DIR, "source_freshness.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(f"Copy Trader source freshness report (max age {MAX_AGE_DAYS}d):")
    for e in manifest["entries"]:
        flag = {"STALE": "!!!", "fresh": "ok", "ok": "ok", "info": "  ", "missing": "??"}.get(e["status"], "  ")
        print(f"  [{flag}] {e['class']:<8} age={str(e['age_days']):>7}  {e['file']}")

    if failed:
        print("\n::error::STALE ACTIVE SOURCES (no fresh data for >{}d):".format(MAX_AGE_DAYS))
        for f in manifest["stale_active"]:
            print(f"::error::  {f}")
        sys.exit(1)
    print("\nAll active sources fresh.")
    sys.exit(0)


if __name__ == "__main__":
    main()
