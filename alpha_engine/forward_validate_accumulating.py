#!/usr/bin/env python3
"""
Batch forward validation of ALL ACCUMULATING + OBSERVE strategies with trade ledgers.
"""
import json, os
import numpy as np
from datetime import datetime

REPO = "/home/eaguiar2015/findtorontoevents_antigravity.ca"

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

def get_returns(trades):
    returns = []
    for t in trades:
        pct = t.get("net_pct", t.get("net_return_pct", None))
        if pct is not None:
            try: returns.append(float(pct))
            except: pass
    return np.array(returns)

def split_trades(trades, split_date="2024-01-01"):
    in_sample = []
    oos = []
    split_dt = datetime.strptime(split_date, "%Y-%m-%d")
    for t in trades:
        entry = t.get("entry_ts", t.get("entry_date", t.get("date", "")))
        entry_dt = None
        if isinstance(entry, str):
            try: entry_dt = datetime.strptime(entry[:10], "%Y-%m-%d")
            except: pass
        elif hasattr(entry, 'year'):
            entry_dt = entry
        if entry_dt is None:
            in_sample.append(t)
        elif entry_dt < split_dt:
            in_sample.append(t)
        else:
            oos.append(t)
    return in_sample, oos

def main():
    with open(os.path.join(REPO, "docs/strategy_hub/strategies_hub.json")) as f:
        hub = json.load(f)
    rows = hub if isinstance(hub, list) else hub.get("strategies", hub.get("rows", []))

    # Get ACCUMULATING + OBSERVE with trades
    testable = [r for r in rows if r.get("status") in ("ACCUMULATING", "OBSERVE")
                and len(r.get("evidence", {}).get("trades", [])) > 0]

    print(f"Forward-validating {len(testable)} ACCUMULATING+OBSERVE strategies...\n")

    results = {}
    confirmed = []
    refuted = []
    inconclusive = []

    for r in testable:
        sid = r.get("id", "?")
        ev = r.get("evidence", {})
        trades = ev.get("trades", [])
        asset_class = r.get("asset_class", "?")

        all_returns = get_returns(trades)
        full_stats = compute_stats(all_returns)

        in_sample, oos = split_trades(trades)
        oos_returns = get_returns(oos)
        oos_stats = compute_stats(oos_returns)

        n_oos = oos_stats["n"]
        t_oos = oos_stats["t_stat"]

        if n_oos < 5:
            v = "INCONCLUSIVE"
            reason = f"OOS n={n_oos} < 5"
            inconclusive.append((sid, asset_class, n_oos, t_oos))
        elif t_oos is not None and t_oos > 1.5:
            v = "CONFIRMED"
            reason = f"OOS t={t_oos} > 1.5"
            confirmed.append((sid, asset_class, n_oos, t_oos, oos_stats["pf"]))
        elif t_oos is not None and t_oos < 0:
            v = "REFUTED"
            reason = f"OOS t={t_oos} < 0"
            refuted.append((sid, asset_class, n_oos, t_oos))
        else:
            v = "INCONCLUSIVE"
            reason = f"OOS t={t_oos}"
            inconclusive.append((sid, asset_class, n_oos, t_oos))

        results[sid] = {
            "id": sid, "asset_class": asset_class, "status": r.get("status"),
            "full_n": full_stats["n"], "full_t": full_stats["t_stat"], "full_pf": full_stats["pf"],
            "oos_n": n_oos, "oos_t": t_oos, "oos_pf": oos_stats["pf"],
            "verdict": v, "reason": reason
        }

        sym = {"CONFIRMED": "✓", "REFUTED": "✗", "INCONCLUSIVE": "~"}
        print(f"  {sid:35s} {sym.get(v, '?')} full_n={full_stats['n']:4d} full_t={str(full_stats['t_stat']):>6s}  oos_n={n_oos:4d} oos_t={str(t_oos):>6s}  {v}")

    # Write report
    report_path = os.path.join(REPO, "reports/fwd_val_accumulating.json")
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n=== ACCUMULATING+OBSERVE FORWARD VALIDATION SUMMARY ===")
    print(f"  CONFIRMED:     {len(confirmed)}")
    print(f"  REFUTED:       {len(refuted)}")
    print(f"  INCONCLUSIVE:  {len(inconclusive)}")
    print(f"  TOTAL:         {len(results)}")

    if confirmed:
        print(f"\n=== CONFIRMED ===")
        for sid, ac, n, t, pf in sorted(confirmed, key=lambda x: -x[3]):
            print(f"  {sid:35s} {ac:12s} OOS n={n:4d} t={t} PF={pf}")

    if refuted:
        print(f"\n=== REFUTED ===")
        for sid, ac, n, t in sorted(refuted, key=lambda x: x[3]):
            print(f"  {sid:35s} {ac:12s} OOS n={n:4d} t={t}")

    # Combined scorecard with CANDIDATE results
    print(f"\n=== COMBINED SCORECARD (CANDIDATE + ACCUMULATING + OBSERVE) ===")
    # Load CANDIDATE results
    cand_path = os.path.join(REPO, "reports/fwd_val_batch_all.json")
    if os.path.exists(cand_path):
        with open(cand_path) as f:
            cand_results = json.load(f)
        cand_confirmed = sum(1 for r in cand_results.values() if r.get("verdict") == "CONFIRMED")
        cand_refuted = sum(1 for r in cand_results.values() if r.get("verdict") == "REFUTED")
        cand_inconclusive = sum(1 for r in cand_results.values() if r.get("verdict") == "INCONCLUSIVE")
        print(f"  CANDIDATE:       {cand_confirmed} CONFIRMED, {cand_inconclusive} INCONCLUSIVE, {cand_refuted} REFUTED")

    print(f"  ACCUMULATING:    {len(confirmed)} CONFIRMED, {len(inconclusive)} INCONCLUSIVE, {len(refuted)} REFUTED")
    total_confirmed = len(confirmed) + (cand_confirmed if os.path.exists(cand_path) else 0)
    total_inconclusive = len(inconclusive) + (cand_inconclusive if os.path.exists(cand_path) else 0)
    total_refuted = len(refuted) + (cand_refuted if os.path.exists(cand_path) else 0)
    total_tested = total_confirmed + total_inconclusive + total_refuted
    print(f"  TOTAL:           {total_confirmed} CONFIRMED, {total_inconclusive} INCONCLUSIVE, {total_refuted} REFUTED")
    print(f"  TOTAL TESTED:    {total_tested}")
    print(f"  FORWARD-QUALIFIED (CONFIRMED+INCONCLUSIVE): {total_confirmed + total_inconclusive}")

    # Asset class coverage
    all_confirmed = confirmed + [(r["id"], r["asset_class"], r["oos_n"], r["oos_t"], r.get("oos_pf", 0))
                                  for r in cand_results.values() if r.get("verdict") == "CONFIRMED"] if os.path.exists(cand_path) else confirmed
    ac_set = set(ac for _, ac, _, _, _ in all_confirmed)
    print(f"  ASSET CLASSES (CONFIRMED): {len(ac_set)} — {', '.join(sorted(ac_set))}")

if __name__ == "__main__":
    main()
