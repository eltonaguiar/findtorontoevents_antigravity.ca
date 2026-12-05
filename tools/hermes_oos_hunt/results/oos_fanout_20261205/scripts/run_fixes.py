#!/usr/bin/env python3
"""Run FX fix batteries: prints per-rule verdicts, writes evidence jsonl + results JSON."""
import os, json, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from fx_lib import battery, fmt
import fx_strategies as S

RESULTS = {}


def run(rule_id, trades):
    t0 = time.time()
    res = battery(rule_id, trades)
    RESULTS[rule_id] = res
    print(fmt(res) + f"   [{time.time()-t0:.1f}s]")
    return res


print("=" * 100)
print("FX-02 family (zscore 200d fade) — cost 25bps")
run("FX-02_baseline", S.zscore_fade(rule="FX-02_baseline"))
run("FX-02_trendgate", S.zscore_fade(trend_gate=True, rule="FX-02_trendgate"))
run("FX-02_confirm2", S.zscore_fade(confirm2=True, rule="FX-02_confirm2"))
run("FX-02_eurusd", S.zscore_fade(pairs=["EURUSD=X"], rule="FX-02_eurusd"))
run("FX-02_entry15", S.zscore_fade(z_entry=1.5, rule="FX-02_entry15"))

print("=" * 100)
print("FX-06 usdjpy risk proxy — VIX from FRED")
run("FX-06_proxy_novix", S.usdjpy_risk(use_vix=False, rule="FX-06_proxy_novix"))
run("FX-06_vix20", S.usdjpy_risk(use_vix=True, vix_th=20.0, rule="FX-06_vix20"))
run("FX-06_vix25", S.usdjpy_risk(use_vix=True, vix_th=25.0, rule="FX-06_vix25"))

print("=" * 100)
print("FX-01 / FX_CARRY carry — FRED 10y yields")
run("FX-01_carry_top2", S.carry_topk(k=2, rule="FX-01_carry_top2"))
run("FX_CARRY_shortrate", S.carry_shortrate(k=2, rule="FX_CARRY_shortrate"))
run("FX-01_carry_top3", S.carry_topk(k=3, rule="FX-01_carry_top3"))
run("FX_CARRY_top2_prevmo", S.carry_topk(k=2, use_prev_month=True, rule="FX_CARRY_top2_prevmo"))

print("=" * 100)
print("FX-08 triangular relative value")
run("FX-08_triangular", S.triangular_rel_value(rule="FX-08_triangular"))
run("FX-08_triangular_dev1pct", S.triangular_rel_value(dev_entry=0.01, rule="FX-08_triangular_dev1pct"))

print("=" * 100)
print("FX-05 COT currency-only fade")
run("FX-05_cot_ccy", S.cot_currency_fade(rule="FX-05_cot_ccy"))

print("=" * 100)
print("RSI(2) family")
run("HERMES-01_rsi2", S.rsi2_rev(rule="HERMES-01_rsi2"))
run("HERMES-01_rsi5", S.rsi2_rev(entry_long=5.0, exit_hi=90.0, rule="HERMES-01_rsi5"))
run("FOREX_CONNORS_RSI2", S.connors_rsi2(rule="FOREX_CONNORS_RSI2"))
run("HERMES-FX-RSI2", S.connors_rsi2(hold=2, rule="HERMES-FX-RSI2"))

print("=" * 100)
print("FOREX_EURUSD_TREND")
run("FOREX_EURUSD_TREND", S.eurusd_trend())

print("=" * 100)
print("CH cluster")
run("CH-A3_month_end_long", S.month_end_fx_long())
run("FX-09_month_end_rebalance", S.fx09_month_end_rebalance())
run("FX-10_doji_break", S.fx10_doji_break())
run("CH-B3_tsmom_12_1", S.tsmom_12_1())
run("CH-B5_cs_mom", S.fx_cs_mom())

print("=" * 100)
print("FX-05 COT variants")
run("FX-05_cot_ccy_p95", S.cot_currency_fade(percentile=0.95, rule="FX-05_cot_ccy_p95"))
run("FX-05_cot_ccy_hold10", S.cot_currency_fade(hold=10, rule="FX-05_cot_ccy_hold10"))

with open(os.path.join(HERE, "fix_battery_results.json"), "w", encoding="utf-8") as f:
    json.dump(RESULTS, f, indent=1, default=str)
print("\nwrote fix_battery_results.json")
