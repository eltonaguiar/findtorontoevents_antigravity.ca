#!/usr/bin/env python3
"""
Batch forward validation of ALL CANDIDATE strategies with trade ledgers.
Loads trades from strategies_hub.json, splits IS/OOS at 2024-01-01.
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
            try:
                returns.append(float(pct))
            except:
                pass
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

    candidates = [r for r in rows if r.get("status") == "CANDIDATE"]
    print(f"Forward-validating {len(candidates)} CANDIDATE strategies...\n")

    results = {}
    confirmed = []
    refuted = []
    inconclusive = []

    for r in candidates:
        sid = r.get("id", "?")
        ev = r.get("evidence", {})
        trades = ev.get("trades", [])
        asset_class = r.get("asset_class", "?")

        if not trades:
            results[sid] = {"id": sid, "asset_class": asset_class, "verdict": "SKIP",
                           "reason": "no trades in ledger", "oos_n": 0}
            continue

        all_returns = get_returns(trades)
        full_stats = compute_stats(all_returns)

        in_sample, oos = split_trades(trades)
        is_returns = get_returns(in_sample)
        oos_returns = get_returns(oos)

        is_stats = compute_stats(is_returns)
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
            reason = f"OOS t={t_oos} between 0 and 1.5"
            inconclusive.append((sid, asset_class, n_oos, t_oos))

        results[sid] = {
            "id": sid, "asset_class": asset_class,
            "full_n": full_stats["n"], "full_t": full_stats["t_stat"], "full_pf": full_stats["pf"],
            "is_n": is_stats["n"], "is_t": is_stats["t_stat"],
            "oos_n": n_oos, "oos_t": t_oos, "oos_pf": oos_stats["pf"], "oos_mean": oos_stats["mean_net_pct"],
            "verdict": v, "reason": reason
        }

        status_symbol = {"CONFIRMED": "✓", "REFUTED": "✗", "INCONCLUSIVE": "~", "SKIP": "-"}
        print(f"  {sid:35s} {status_symbol.get(v, '?')} full_n={full_stats['n']:4d} full_t={str(full_stats['t_stat']):>6s}  oos_n={n_oos:4d} oos_t={str(t_oos):>6s}  PF={str(oos_stats['pf']):>6s}  {v}")

    # Write report
    report_path = os.path.join(REPO, "reports/fwd_val_batch_all.json")
    with open(report_path, "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n=== FORWARD VALIDATION SUMMARY ===")
    print(f"  CONFIRMED:     {len(confirmed)}")
    print(f"  REFUTED:       {len(refuted)}")
    print(f"  INCONCLUSIVE:  {len(inconclusive)}")
    print(f"  SKIP:          {sum(1 for r in results.values() if r['verdict'] == 'SKIP')}")
    print(f"  TOTAL:         {len(results)}")

    if confirmed:
        print(f"\n=== CONFIRMED STRATEGIES ===")
        for sid, ac, n, t, pf in sorted(confirmed, key=lambda x: -x[3]):
            print(f"  {sid:35s} {ac:12s} OOS n={n:4d} t={t} PF={pf}")

    if refuted:
        print(f"\n=== REFUTED STRATEGIES ===")
        for sid, ac, n, t in sorted(refuted, key=lambda x: x[3]):
            print(f"  {sid:35s} {ac:12s} OOS n={n:4d} t={t}")

    # Asset class coverage
    print(f"\n=== ASSET CLASS COVERAGE (CONFIRMED) ===")
    ac_set = set()
    for sid, ac, n, t, pf in confirmed:
        ac_set.add(ac)
    print(f"  {len(ac_set)} asset classes: {', '.join(sorted(ac_set))}")

    print(f"\nReport: {report_path}")

if __name__ == "__main__":
    main()
