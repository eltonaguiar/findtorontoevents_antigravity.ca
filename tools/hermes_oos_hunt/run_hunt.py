#!/usr/bin/env python3
"""Run all OOS-hunt candidates, summarize, compare vs hub champions, write evidence."""
import os, sys, json, csv, datetime
import candidates as C
from engine import summarize, bnh_benchmark, CACHE_SERIES, get_series

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(OUT, exist_ok=True)

# Hub champions (best live, n>=100) per class from strategies.html render 2026-12-04
CHAMPIONS = {
    "EQUITY":    {"name": "low_vol_anomaly",      "n": 406, "mean": 1.441, "t": 3.95, "pf": 1.71},
    "ETF":       {"name": "top3_mom126_skip21_hold42", "n": 765, "mean": 1.747, "t": 5.61, "pf": 1.94},
    "CRYPTO":    {"name": "keltner_up_h10",       "n": 289, "mean": 4.832, "t": 4.48, "pf": 2.31},
    "FOREX":     {"name": "rate_differential_momentum", "n": 166, "mean": 0.055, "t": 0.30, "pf": 1.06},
    "COMMODITY": {"name": "gold_silver_ratio",    "n": 170, "mean": 1.853, "t": 3.34, "pf": 1.92},
    "BOND":      {"name": "carry_roll_down",      "n": 143, "mean": 0.272, "t": 0.81, "pf": 1.20},
    "FUTURES":   {"name": "trend_vol_filter",     "n": 1818, "mean": 0.210, "t": 1.96, "pf": 1.14},
    "MEMECOIN":  {"name": "death_spiral_short",   "n": 162, "mean": 0.863, "t": 0.71, "pf": 1.22},
}

CANDIDATES = [
    ("EQUITY", "R1_turn_of_month", C.r1_tom),
    ("EQUITY", "R2_best_six_months", C.r2_best_six),
    ("ETF", "R4_etf_mom_top1", lambda: C.r4_etf_mom_top1(1)),
    ("ETF", "R4_etf_mom_top2", lambda: C.r4_etf_mom_top1(2)),
    ("CRYPTO", "R5_crypto_rsi_rev", C.r5_crypto_rsi_rev),
    ("CRYPTO", "R6_crypto_rp_mom", C.r6_crypto_rp_mom),
    ("CRYPTO", "R6_crypto_rp_mom_top3", C.r6_crypto_rp_mom_top3),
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

def fmt(x, nd=2):
    return "-" if x is None else f"{x:.{nd}f}"

lines = []
lines.append("# OOS-hunt candidate results")
lines.append(f"generated {datetime.datetime.now().isoformat(timespec='seconds')}")
lines.append("")
lines.append("| class | candidate | n | mean_net% | t | PF | WR% | OOS n | OOS mean | OOS t | CAGR% | B&H ann% | vs champion |")
lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")

winners = []
evidence_all = []
for cls, rid, fn in CANDIDATES:
    try:
        trades = fn()
    except Exception as e:
        import traceback; traceback.print_exc()
        lines.append(f"| {cls} | {rid} | ERR {e} |")
        continue
    s = summarize(trades)
    if s is None:
        lines.append(f"| {cls} | {rid} | 0 trades |")
        continue
    bh = bnh_benchmark(trades)
    champ = CHAMPIONS[cls]
    # comparison
    oos = s["oos"]
    oos_n = oos["n"] if oos else 0
    oos_mean = oos["mean"] if oos else None
    oos_t = oos["t"] if oos else None
    beats = (s["mean_net"] > 0 and s["t"] >= 2 and s["pf"] >= 1.2 and s["n"] >= 30
             and oos_n >= 30 and oos_t is not None and oos_t >= 1.5
             and s["mean_net"] >= champ["mean"] * 1.25)
    vs = f"BEATS {champ['name']}" if beats else "no"
    lines.append(f"| {cls} | {rid} | {s['n']} | {fmt(s['mean_net'])} | {fmt(s['t'])} | "
                 f"{fmt(s['pf'])} | {fmt(s['wr'],1)} | {oos_n} | {fmt(oos_mean)} | {fmt(oos_t)} | "
                 f"{fmt(s['cagr'])} | {fmt(bh)} | {vs} |")
    ev = dict(cls=cls, rule=rid, n=s["n"], mean_net=s["mean_net"], t=s["t"],
              pf=s["pf"], wr=s["wr"], oos=oos, cagr=s["cagr"], bh_ann=bh,
              beats_champion=beats, champion=champ["name"],
              champion_mean=champ["mean"], cost_bps_rt={"EQUITY":30,"ETF":30,"CRYPTO":40,
              "MEMECOIN":40,"FOREX":25,"COMMODITY":30,"BOND":30,"FUTURES":30}[cls])
    evidence_all.append(ev)
    if beats:
        winners.append(ev)

with open(os.path.join(OUT, "candidate_results.md"), "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")

with open(os.path.join(OUT, "candidate_evidence.json"), "w", encoding="utf-8") as f:
    json.dump(evidence_all, f, indent=2, default=str)

print("\n".join(lines))
print("\nWINNERS:", len(winners))
for w in winners:
    print(" ", w["cls"], w["rule"], "mean", round(w["mean_net"],3), "t", round(w["t"],2),
          "OOS", w["oos"]["n"], round(w["oos"]["mean"],3), "beats", w["champion"])
