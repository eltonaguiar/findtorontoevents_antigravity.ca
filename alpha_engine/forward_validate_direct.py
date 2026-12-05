#!/usr/bin/env python3
"""
Forward-validate top CANDIDATE strategies via OOS split.
Splits each backtest ledger into in-sample (pre-2024) and OOS (2024+).
Computes OOS-only stats and returns verdict.
"""
import json, os
import numpy as np
from datetime import datetime

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"
REPORT_DIR = os.path.join(REPO, "reports")

CANDIDATES = [
    "etf_mom_126_3_42_21",
    "etf_sector_rot_63",
    "ma_cross_ribbon_qqq",
    "crypto_btc_trend",
    "crypto_macd_cross",
    "bond_credit_spread_v2",
]

def compute_stats(returns):
    if len(returns) == 0:
        return {"n": 0, "mean_net_pct": None, "t_stat": None, "pf": None, "sharpe": None, "win_rate": None}
    n = len(returns)
    mean = float(np.mean(returns))
    std = float(np.std(returns, ddof=1)) if n > 1 else 0.0
    t_stat = float(mean / (std / np.sqrt(n))) if std > 0 and n > 1 else 0.0
    wins = returns[returns > 0]
    losses = returns[returns < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) > 0 and losses.sum() != 0 else float('inf') if len(wins) > 0 else 0.0
    sharpe = float(mean / std * np.sqrt(252)) if std > 0 else 0.0
    win_rate = float(len(wins) / n) if n > 0 else 0.0
    return {"n": n, "mean_net_pct": round(mean, 6), "t_stat": round(t_stat, 3),
            "pf": round(pf, 3), "sharpe": round(sharpe, 3), "win_rate": round(win_rate, 3)}

def split_trades(trades, split_date="2024-01-01"):
    """Split trades into in-sample and OOS based on entry_ts."""
    in_sample = []
    oos = []
    split_dt = datetime.strptime(split_date, "%Y-%m-%d")

    for t in trades:
        entry = t.get("entry_ts", t.get("entry_date", ""))
        if isinstance(entry, str):
            try:
                entry_dt = datetime.strptime(entry[:10], "%Y-%m-%d")
            except:
                entry_dt = None
        elif hasattr(entry, 'year'):
            entry_dt = entry
        else:
            entry_dt = None

        if entry_dt is None:
            in_sample.append(t)
            continue

        if entry_dt < split_dt:
            in_sample.append(t)
        else:
            oos.append(t)

    return in_sample, oos

def get_returns(trades):
    """Extract net_pct from trades."""
    returns = []
    for t in trades:
        pct = t.get("net_pct", t.get("net_return_pct", None))
        if pct is not None:
            returns.append(float(pct))
    return np.array(returns)

def verdict(oos_stats, required_n=5):
    n = oos_stats.get("n", 0)
    t = oos_stats.get("t_stat", None)

    if n < required_n:
        return "INCONCLUSIVE", f"OOS n={n} < required {required_n}"

    if t is None:
        return "INCONCLUSIVE", "No t-stat available"

    if t > 1.5:
        return "CONFIRMED", f"OOS t={t} > 1.5, edge replicates forward"
    elif t < 0:
        return "REFUTED", f"OOS t={t} < 0, edge disappeared forward"
    else:
        return "INCONCLUSIVE", f"OOS t={t} between 0 and 1.5, edge weakened but not negated"

def main():
    results = {}

    for sid in CANDIDATES:
        ledger_path = os.path.join(REPORT_DIR, f"{sid}_ledger.json")

        # Try alternate names
        if not os.path.exists(ledger_path):
            # Try with underscores
            alt_paths = [
                os.path.join(REPORT_DIR, f"{sid.replace('-', '_')}_ledger.json"),
                os.path.join(REPORT_DIR, f"{sid.upper()}_ledger.json"),
                os.path.join(REPORT_DIR, f"{sid.lower()}_ledger.json"),
            ]
            for p in alt_paths:
                if os.path.exists(p):
                    ledger_path = p
                    break

        if not os.path.exists(ledger_path):
            print(f"  {sid}: LEDGER NOT FOUND at {ledger_path}")
            results[sid] = {"error": "ledger not found"}
            continue

        with open(ledger_path) as f:
            ledger = json.load(f)

        trades = ledger.get("trades", [])
        if not trades:
            print(f"  {sid}: NO TRADES in ledger")
            results[sid] = {"error": "no trades"}
            continue

        # Full sample stats
        all_returns = get_returns(trades)
        full_stats = compute_stats(all_returns)

        # Split
        in_sample, oos = split_trades(trades, "2024-01-01")
        is_returns = get_returns(in_sample)
        oos_returns = get_returns(oos)

        is_stats = compute_stats(is_returns)
        oos_stats = compute_stats(oos_returns)

        v, reason = verdict(oos_stats)

        result = {
            "id": sid.upper(),
            "full_sample": full_stats,
            "in_sample_pre_2024": is_stats,
            "oos_post_2024": oos_stats,
            "verdict": v,
            "reason": reason,
            "oos_n": oos_stats["n"],
            "oos_t": oos_stats["t_stat"],
            "split_date": "2024-01-01",
        }
        results[sid] = result

        print(f"  {sid.upper():35s} FULL n={full_stats['n']:4d} t={full_stats['t_stat']}")
        print(f"  {'':35s} IS   n={is_stats['n']:4d} t={is_stats['t_stat']}")
        print(f"  {'':35s} OOS  n={oos_stats['n']:4d} t={oos_stats['t_stat']} PF={oos_stats['pf']}")
        print(f"  {'':35s} VERDICT: {v} ({reason})")
        print()

    # Write combined report
    report_path = os.path.join(REPORT_DIR, "fwd_val_report.json")
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nReport written to {report_path}")

    # Summary
    print("\n=== FORWARD VALIDATION SUMMARY ===")
    confirmed = sum(1 for r in results.values() if r.get("verdict") == "CONFIRMED")
    refuted = sum(1 for r in results.values() if r.get("verdict") == "REFUTED")
    inconclusive = sum(1 for r in results.values() if r.get("verdict") == "INCONCLUSIVE")
    errors = sum(1 for r in results.values() if "error" in r)
    print(f"  CONFIRMED: {confirmed}")
    print(f"  REFUTED: {refuted}")
    print(f"  INCONCLUSIVE: {inconclusive}")
    print(f"  ERRORS: {errors}")

    for sid, r in results.items():
        if "error" in r:
            print(f"  {sid}: ERROR - {r['error']}")
        else:
            print(f"  {r['id']:35s} {r['verdict']:14s} OOS n={r['oos_n']} t={r['oos_t']}")

if __name__ == "__main__":
    main()
