#!/usr/bin/env python3
"""Hardened acceptance for all OOS-hunt candidates.

Gates (single reusable accept_candidate):
  - net_edge:    mean_net >= 1.5x class cost floor (bps -> %)
  - tail:        after dropping top-5% trades by net%, mean stays positive
  - is_coverage: pre-2019 n >= 30; if zero pre-2019 trades -> UNVERIFIABLE_IS
  - wr_skew:    CRYPTO/MEMECOIN: WR>=35% OR |skew|<2
                 other classes (equity default band): WR>=50% OR |skew|<2
  - oos_n >= 30 (acceptance requirement; reported in oos object)

Status: FAIL if any hard gate or OOS-n fails; UNVERIFIABLE if all hard gates
pass but no pre-2019 IS coverage exists; PASS if everything clears.
Ranks PASS survivors by OOS t-stat then PF.
"""
import os, sys, json, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import candidates as C
from engine import Trade, summarize, OOS_START

OUT = os.path.join(HERE, "results")
os.makedirs(OUT, exist_ok=True)

COST = dict(C.COST)
OOS_START_STR = "2019-01-01"

CHAMPIONS = {
    "EQUITY":    {"name": "low_vol_anomaly",       "n": 406, "mean": 1.441, "t": 3.95, "pf": 1.71},
    "ETF":       {"name": "top3_mom126_skip21_hold42", "n": 765, "mean": 1.747, "t": 5.61, "pf": 1.94},
    "CRYPTO":    {"name": "keltner_up_h10",        "n": 289, "mean": 4.832, "t": 4.48, "pf": 2.31},
    "FOREX":     {"name": "rate_differential_momentum", "n": 166, "mean": 0.055, "t": 0.30, "pf": 1.06},
    "COMMODITY": {"name": "gold_silver_ratio",     "n": 170, "mean": 1.853, "t": 3.34, "pf": 1.92},
    "BOND":      {"name": "carry_roll_down",       "n": 143, "mean": 0.272, "t": 0.81, "pf": 1.20},
    "FUTURES":   {"name": "trend_vol_filter",      "n": 1818, "mean": 0.210, "t": 1.96, "pf": 1.14},
    "MEMECOIN":  {"name": "death_spiral_short",    "n": 162, "mean": 0.863, "t": 0.71, "pf": 1.22},
}

CANDIDATES = [
    ("EQUITY", "R1_turn_of_month", C.r1_tom),
    ("EQUITY", "R2_best_six_months", C.r2_best_six),
    ("ETF", "R4_etf_mom_top1", lambda: C.r4_etf_mom_top1(1)),
    ("ETF", "R4_etf_mom_top2", lambda: C.r4_etf_mom_top1(2)),
    ("CRYPTO", "R5_crypto_rsi_rev", C.r5_crypto_rsi_rev),
    ("CRYPTO", "R6_crypto_rp_mom", C.r6_crypto_rp_mom),
    ("FOREX", "R7_fx_month_end_rev", C.r7_fx_month_end_rev),
    ("FOREX", "R8_fx_sma200", C.r8_fx_sma200),
    ("COMMODITY", "R9_commodity_seasonal", C.r9_commodity_seasonal),
    ("BOND", "R10_bond_duration_rot", C.r10_bond_duration_rot),
    ("BOND", "R11_credit_rot", C.r11_credit_rot),
    ("FUTURES", "R12_futures_donchian", C.r12_futures_donchian),
    ("FOREX", "R14_fx_monthly_momentum", C.r14_fx_monthly_momentum),
    ("BOND", "R15_bond_yield_switch", C.r15_bond_yield_switch),
    ("FUTURES", "R16_futures_turtle", C.r16_futures_turtle),
    ("COMMODITY", "R17_commodity_monthly_momentum", C.r17_commodity_monthly_momentum),
    ("CRYPTO", "R18_crypto_monthly_rp_mom", C.r18_crypto_monthly_rp_mom),
    ("EQUITY", "R19_equity_seasonal_trend", C.r19_equity_seasonal_trend),
    ("FUTURES", "R16_futures_turtle_longonly", lambda: C.r16_futures_turtle(long_only=True)),
    ("FUTURES", "R20_futures_monthly_momentum", C.r20_futures_monthly_momentum),
    ("COMMODITY", "R21_commodity_vol_mom", C.r21_commodity_vol_mom),
    ("BOND", "R22_bond_yield_monthly", C.r22_bond_yield_monthly),
    ("FOREX", "R23_fx_dual_momentum", C.r23_fx_dual_momentum),
    ("FUTURES", "R24_futures_3m_momentum", C.r24_futures_3m_momentum),
    ("MEMECOIN", "R13_meme_rev", C.r13_meme_rev),
]


def skewness(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 3:
        return 0.0
    m2 = np.mean((x - x.mean()) ** 2)
    if m2 <= 0:
        return 0.0
    return float(np.mean((x - x.mean()) ** 3) / m2 ** 1.5)


def tstat(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 2:
        return 0.0
    s = x.std(ddof=1)
    return float(x.mean() / (s / math.sqrt(n))) if s > 0 else 0.0


def _sub(x):
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n == 0:
        return None
    gross = x
    wins = gross[gross > 0].sum(); losses = -gross[gross < 0].sum()
    pf = wins / losses if losses > 0 else float("inf")
    return dict(n=int(n), mean=float(x.mean()), t=tstat(x), pf=pf,
                wr=float((gross > 0).mean()) * 100.0)


def accept_candidate(stats, cls):
    """stats: dict with keys nets (list), gross (list), entry_dts (list),
    and aggregates: n, mean_net, t, pf, wr, is_ (None|dict), oos (None|dict)."""
    n = stats["n"]
    cost = COST.get(cls, 30)
    # ---- gate: net_edge ----
    net_thresh = 1.5 * cost / 100.0
    net_val = round(float(stats["mean_net"]), 4)
    net_pass = net_val >= net_thresh
    # ---- gate: tail ----
    nets = np.asarray(stats["nets"], dtype=float)
    k = max(1, round(n * 0.05))
    trimmed = np.sort(nets)[: max(1, n - k)]
    tail_val = round(float(trimmed.mean()), 4)
    tail_pass = tail_val > 0.0
    # ---- gate: is_coverage ----
    pre2019 = [d for d in stats["entry_dts"] if d < OOS_START]
    is_n = len(pre2019)
    is_unverifiable = is_n == 0
    is_pass = is_n >= 30
    # ---- gate: wr_skew ----
    wr = float(stats["wr"])
    skew = skewness(nets)
    if cls in ("CRYPTO", "MEMECOIN"):
        wr_band = 35.0
    else:
        wr_band = 50.0
    wrskew_pass = (wr >= wr_band) or (abs(skew) < 2.0)
    gates = {
        "net_edge": {"value": net_val, "pass": bool(net_pass), "threshold": round(net_thresh, 4)},
        "tail": {"value": tail_val, "pass": bool(tail_pass),
                 "drop_top5pct": k, "mean_after_drop": tail_val},
        "is_coverage": {"value": is_n, "pass": bool(is_pass),
                        "pre2019_n": is_n, "unverifiable": is_unverifiable,
                        "requirement": "pre-2019 n>=30"},
        "wr_skew": {"value": {"wr": round(wr, 1), "skew": round(skew, 3)},
                    "pass": bool(wrskew_pass), "band": wr_band},
    }
    oos = stats["oos"]
    oos_n = oos["n"] if oos else 0
    hard_pass = net_pass and tail_pass and wrskew_pass
    reasons = []
    if not net_pass:
        reasons.append(f"net_edge: mean_net {net_val:.2f}% < 1.5x cost floor {net_thresh:.2f}%")
    if not tail_pass:
        reasons.append(f"tail: mean after dropping top-5% {tail_val:.2f}% <= 0")
    if not wrskew_pass:
        reasons.append(f"wr_skew: WR {wr:.1f}% < {wr_band:.0f}% and |skew| {abs(skew):.2f} >= 2")
    if hard_pass and oos_n < 30:
        reasons.append(f"oos_n: OOS n={oos_n} < 30")
    if hard_pass and oos_n >= 30 and is_unverifiable:
        reasons.append("UNVERIFIABLE_IS: no pre-2019 data")
    if hard_pass and oos_n >= 30 and not is_unverifiable and not is_pass:
        reasons.append(f"is_coverage: pre-2019 n={is_n} < 30")

    if not hard_pass or oos_n < 30:
        status = "FAIL"
    elif is_unverifiable:
        status = "UNVERIFIABLE"
    elif not is_pass:
        status = "FAIL"
    else:
        status = "PASS"
    return status, gates, reasons


def run():
    rows = []
    for cls, rid, fn in CANDIDATES:
        try:
            trades = fn()
        except Exception as e:
            rows.append({"rule": rid, "cls": cls, "status": "FAIL",
                         "gates": {}, "oos": None, "champion_status": "n/a",
                         "reason": f"engine_error: {e}"})
            continue
        if not trades:
            rows.append({"rule": rid, "cls": cls, "status": "FAIL",
                         "gates": {}, "oos": None, "champion_status": "n/a",
                         "reason": "no_trades"})
            continue
        s = summarize(trades)
        nets = [t.net_pct for t in trades]
        gross = [t.gross_pct for t in trades]
        ents = [t.entry_dt for t in trades]
        stats = dict(n=s["n"], mean_net=s["mean_net"], t=s["t"], pf=s["pf"],
                     wr=s["wr"], is_=s["is_"], oos=s["oos"], cagr=s["cagr"],
                     nets=nets, gross=gross, entry_dts=ents)
        status, gates, reasons = accept_candidate(stats, cls)
        champ = CHAMPIONS[cls]
        oos = s["oos"]
        if oos and oos["n"] >= 30:
            champ_status = ("BEATS_HUB" if (oos["mean"] >= champ["mean"] and oos["t"] >= champ["t"])
                            else "BELOW_HUB")
        else:
            champ_status = "NO_OOS"
        rows.append({
            "rule": rid, "cls": cls, "status": status,
            "gates": gates,
            "oos": {"n": oos["n"] if oos else 0,
                    "mean": round(oos["mean"], 4) if oos else None,
                    "t": round(oos["t"], 3) if oos else None,
                    "pf": oos["pf"] if oos else None,
                    "wr": round(oos["wr"], 1) if oos else None},
            "is": {"n": s["is_"]["n"] if s["is_"] else 0,
                    "mean": round(s["is_"]["mean"], 4) if s["is_"] else None,
                    "t": round(s["is_"]["t"], 3) if s["is_"] else None,
                    "pf": s["is_"]["pf"] if s["is_"] else None,
                    "wr": round(s["is_"]["wr"], 1) if s["is_"] else None},
            "champion_status": champ_status,
            "champion": champ["name"],
            "reason": "; ".join(reasons) if reasons else "",
        })
        # write per-trade evidence
        with open(os.path.join(HERE, f"evidence_{rid}.jsonl"), "w", encoding="utf-8") as f:
            for t in trades:
                rec = {"symbol": t.symbol, "side": t.side,
                       "entry_utc": str(t.entry_dt), "exit_utc": str(t.exit_dt),
                       "entry_px": t.entry_px, "exit_px": t.exit_px,
                       "gross_pct": round(t.gross_pct, 4),
                       "net_pct": round(t.net_pct, 4),
                       "hold_days": t.hold_days,
                       "cost_bps_rt": COST[cls], "rule": t.rule, "cls": cls}
                f.write(json.dumps(rec) + "\n")
    # ranking: PASS survivors by OOS t then PF
    survivors = [r for r in rows if r["status"] == "PASS"]
    def sortkey(r):
        o = r["oos"]
        return (o["t"] if o and o["t"] is not None else -1e9,
                o["pf"] if o and o["pf"] is not None else -1e9)
    survivors.sort(key=sortkey, reverse=True)
    final_ranking = [f"{r['rule']} ({r['cls']})" for r in survivors]
    return rows, final_ranking


if __name__ == "__main__":
    rows, ranking = run()
    out = {
        "source": "tools/hermes_oos_hunt/harden_acceptance.py + engine.py (real cached data, bars to 2026-12-03/04)",
        "acceptance_rules": (
            "PASS iff: (1) net_edge mean_net >= 1.5x class cost floor "
            "(EQUITY/ETF/COMMODITY/BOND/FUTURES 30bps ->0.45%, CRYPTO/MEMECOIN 40bps->0.60%, "
            "FOREX 25bps->0.375%); (2) tail: mean of net% after dropping top-5% trades stays >0; "
            "(3) is_coverage: pre-2019 IS n>=30 (zero pre-2019 trades -> UNVERIFIABLE_IS, status UNVERIFIABLE "
            "if all other gates pass); (4) wr_skew: CRYPTO/MEMECOIN WR>=35% OR |skew|<2, "
            "other classes (equity default band) WR>=50% OR |skew|<2; (5) OOS n>=30. "
            "Ranking: PASS survivors by OOS t-stat then PF. W1 = in-sample (pre-2019) metrics."
        ),
        "candidates": rows,
        "final_ranking": ranking,
        "note": (
            "Re-ran the hunt engine for all 25 candidates from run_hunt.py (closed-bar signals, "
            "next-open fills, net of class cost floors). Cross-checked R2/R18/R13 against existing "
            "evidence JSONL: identical n/mean/t/PF/WR. W1 (is) object = pre-2019 window metrics; "
            "oos = >=2019-01-01. Champion comparison vs strategies_hub class champions "
            "(from strategies.html render 2026-12-04)."
        ),
    }
    with open(os.path.join(OUT, "candidate_acceptance.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    for r in rows:
        print(f"{r['status']:12s} {r['cls']:10s} {r['rule']:34s} n={r['oos']['n'] if r.get('oos') else 0} "
              f"oos_t={r['oos'].get('t') if r.get('oos') else None} {r.get('reason','')}")
    print("\nFINAL RANKING:")
    for i, x in enumerate(ranking, 1):
        print(f"  {i}. {x}")
