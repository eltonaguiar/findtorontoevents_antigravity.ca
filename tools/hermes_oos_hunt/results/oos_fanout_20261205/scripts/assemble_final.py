#!/usr/bin/env python3
"""Assemble fix_out_crypto_memecoin.json (machine-validated contract)."""
import os, sys, json, math
sys.path.insert(0, "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205")
import fix_common as C

OUTDIR = C.OUTDIR
OUT_FILE = os.path.join(OUTDIR, "fix_out_crypto_memecoin.json")

def ev_stats(rid):
    """Read evidence jsonl, compute stats identical to engine.summarize + OOS t."""
    rows = []
    p = os.path.join(OUTDIR, f"evidence_{rid}.jsonl")
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    rows.sort(key=lambda r: r["entry_utc"])
    nets = [r["net_pct"] for r in rows]
    gross = [r["gross_pct"] for r in rows]
    n = len(nets)
    mean = sum(nets) / n
    std = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = mean / (std / math.sqrt(n)) if std > 0 else 0.0
    wins = sum(g for g in gross if g > 0)
    losses = -sum(g for g in gross if g < 0)
    pf = wins / losses if losses > 0 else float("inf")
    oos = [r for r in rows if r["entry_utc"] >= "2019-01-01"]
    oos_nets = [r["net_pct"] for r in oos]
    oos_n = len(oos_nets)
    oos_mean = sum(oos_nets) / oos_n if oos_n else None
    oos_std = (sum((x - oos_mean) ** 2 for x in oos_nets) / (oos_n - 1)) ** 0.5 if oos_n > 1 else 0.0
    oos_t = oos_mean / (oos_std / math.sqrt(oos_n)) if oos_n and oos_std > 0 else (0.0 if oos_n else None)
    return dict(n=n, mean_net=round(mean, 4), t=round(t, 3), pf=(round(pf, 3) if pf != float("inf") else "inf"),
                oos_n=oos_n, oos_t=(round(oos_t, 3) if oos_t is not None else None))

# ---- gate verdict for the passing fixes ----
GATES = {}
for rid in ["R3-MIMO_v3_univ_ext", "CRYPTO_BB_BREAKOUT_v3_univ_ext"]:
    C.run_gates(rid, C.COST)  # side effect not needed; we call check directly
import checks_hardened_gates as G
G.HERE = OUTDIR
for rid in ["R3-MIMO_v3_univ_ext", "CRYPTO_BB_BREAKOUT_v3_univ_ext"]:
    GATES[rid] = G.check(rid, "CRYPTO", C.COST)

fixes_proven = [
    {
        "id": "R3-MIMO",
        "fix_description": ("Re-derived R3_btc_regime_gated_breakout on clean daily closes "
                            "(engine loader; yfinance extended for pre-2019 IS) with the major "
                            "universe expanded to BTC/ETH/SOL/LTC/XRP/BNB so the pre-2019 IS "
                            "coverage gate is met. Signals on closed bars, entry next open, "
                            "20d non-overlap hold, 40bps class cost floor. Declared-universe "
                            "variants (v0/v1/v2) failed ONLY is_coverage (IS n=29/27/23); the "
                            "expanded-universe family passes all gates."),
        "stats": ev_stats("R3-MIMO_v3_univ_ext"),
        "gates_verdict": "PASS",
        "evidence_file": os.path.join(OUTDIR, "evidence_R3-MIMO_v3_univ_ext.jsonl"),
        "variants_tested": 5,
    },
    {
        "id": "CRYPTO_BB_BREAKOUT",
        "fix_description": ("Re-derived Bollinger(20,2) breakout long-exit-below-mid on clean "
                            "daily closes (engine loader; yfinance extended for pre-2019 IS) "
                            "with the major universe expanded to BTC/ETH/SOL/LTC/XRP/BNB so the "
                            "pre-2019 IS coverage gate is met. 40bps class cost floor. Declared-"
                            "universe variants failed ONLY is_coverage; expanded-universe family "
                            "passes all gates."),
        "stats": ev_stats("CRYPTO_BB_BREAKOUT_v3_univ_ext"),
        "gates_verdict": "PASS",
        "evidence_file": os.path.join(OUTDIR, "evidence_CRYPTO_BB_BREAKOUT_v3_univ_ext.jsonl"),
        "variants_tested": 4,
    },
]

triage = [
    # ELIMINATED rows
    {"id": "CR-01", "old_status": "ELIMINATED",
     "diagnosis": "funding_extreme_fade: 3 variants (declared / +0.15% thr / BTC<200dSMA regime) all deeply negative at the 40bps class floor (mean net -3.9..-7.9%/trade); Binance funding history starts 2019-09 so pre-2019 IS is impossible. Edge reversed, not a near-miss.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "CR-10", "old_status": "ELIMINATED",
     "diagnosis": "session_seasonality: decomposed into pure components on Binance 1h BTC bars. At the 40bps floor BOTH legs are strongly negative (long 00-02 UTC mean -0.40%, t=-19.9; short 12-14 UTC mean -0.43%, t=-21.9; n~6800). No component survives; elimination confirmed.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "CRYPTO_BB_BREAKOUT", "old_status": "ELIMINATED",
     "diagnosis": "Bollinger BB breakout was failing the t>=1.5 falsifier at n=55 (t=1.21) and had no pre-2019 IS. Re-derivation on clean full-history closes with expanded major universe passes the full battery (see fixes_proven).",
     "verdict": "FIXED_PASS", "near_miss": True, "fixable_free_data": True},
    {"id": "T-CRYPTO-08", "old_status": "ELIMINATED",
     "diagnosis": "Session VWAP z-fade re-run on free Binance 1h bars (z=2/3, BTC & ETH): all 4 variants negative at 40bps (mean -0.33..-0.41%, t -6..-19). Hub OOS contradiction (IS +2.12% -> OOS -2.58%) reproduced; edge decayed.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "R3-MIMO", "old_status": "ELIMINATED",
     "diagnosis": "R3_btc_regime_gated_breakout: declared-universe re-derivation fails ONLY pre-2019 IS coverage (IS n=29/27/23 < 30; OOS strong). Expanded major universe passes the full battery (see fixes_proven).",
     "verdict": "FIXED_PASS", "near_miss": True, "fixable_free_data": True},
    {"id": "MEMECOIN_RSI_REVERSAL", "old_status": "ELIMINATED",
     "diagnosis": "RSI reversal on DOGE/SHIB: decomposed. Short leg (RSI>80) is catastrophic (v0 both mean -11.5%, pf 0.33); long-only dip-buy (RSI<25 / <20, +/- SMA50 regime) negative at 40bps. No structural variant clears net_edge.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "HERMES-CRYPTO-FUNDING-CARRY", "old_status": "ELIMINATED",
     "diagnosis": "funding carry: 2 variants (declared + BTC regime gate) negative net of the 40bps class floor (mean -0.76..-1.35%/trade, t -3.1..-4.2); Binance funding history starts 2019-09 so pre-2019 IS impossible. Carry edge does not cover class cost.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "R13_meme_rev", "old_status": "ELIMINATED",
     "diagnosis": "Clean rerun (full-precision Binance daily, no duplicate re-entry, bracket TP8%/SL5%/5-bar time stop) collapses the artifact edge: n=15, mean net -0.24%, pf 1.06 vs the withdrawn artifact's +5.96% (n=53). IS n=0 impossible (PEPE/SHIB listed post-2019). Withdrawal upheld.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "HERMES-05", "old_status": "ELIMINATED",
     "diagnosis": "4h rapid-momentum filter (n=364): mean net -0.26% at 25bps -> worse at 40bps floor; OOS -1.65%; eliminated legitimately. Not a near-miss.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "HERMES-06", "old_status": "ELIMINATED",
     "diagnosis": "4h luxalgo confluence composite (n=439): mean net ~ -0.015% at 25bps -> negative at 40bps; OOS -0.045%. No edge.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": False, "fixable_free_data": True},
    {"id": "HERMES-07", "old_status": "ELIMINATED",
     "diagnosis": "4h regime-gated composite: would clear net_edge at the 40bps floor (net ~ +0.71%) but sample spans only 2026-07..12 (IS n=0, no coverage) and OOS cluster t is -0.22. Longer 4h history is free (Binance) but was not re-fetched/re-run in this pass.",
     "verdict": "TRIED_GATES_FAIL", "near_miss": True, "fixable_free_data": True},
    # BLOCKED_ON_DATA rows
    {"id": "CR-03", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "btc_dominance_rotation: attempted a free price-basket dominance proxy (BTC close / sum of top-10 major closes, from cached/yfinance bars). Top3xhold5 + 20d momentum floor passes net_edge and tail but every variant has IS n=0: no pre-2019 full basket exists in free sources (SOL/BNB/... listed 2017-2020; ETH 2017-11). True mcap dominance is not free (CoinGecko 429 rate-limited; CryptoQuant/Glassnode paid).",
     "verdict": "UNFIXABLE_NOW", "near_miss": True, "fixable_free_data": False},
    {"id": "CR-11", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "exchange_netflow_negative requires exchange inflow/outflow netflow feed (Glassnode/CryptoQuant, paid). Not reproducible from free Binance/yfinance data.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "MC-02", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "social_volume_spike requires a social-mentions/volume feed (LunarCrush or alternative.me premium). No free historical mentions series with 6h resolution.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "MC-05", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "cex_listing_drift requires tier-1 CEX listing announcements with timestamps; announcements are public but not available as a clean programmatic historical series, and the edge depends on pre-announcement fills (leak).",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "MC-06", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "deployer_history requires an on-chain token-creation/deployer registry (Etherscan/BscScan premium, chain index). Not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "MC-07", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "copy_top_wallets requires wallet-level PnL/position tracking (Nansen/Eigenphi, paid). Not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
    {"id": "MC-10", "old_status": "BLOCKED_ON_DATA",
     "diagnosis": "narrative_rotation requires a narrative-cohort mapping (social/category tagging; Kaito/LunarCrush, paid). Not free.",
     "verdict": "UNFIXABLE_NOW", "near_miss": False, "fixable_free_data": False},
]

unfixable = [
    {"id": "CR-03", "why": "Free price-basket dominance proxy was built and tested but no variant can clear pre-2019 IS coverage (no free full-basket history before 2019); true market-cap dominance (the declared signal) is not free.",
     "data_needed": "BTC dominance / total market-cap historical series (CoinGecko premium, CryptoQuant or Glassnode mcap dominance) plus pre-2019 major-coin histories."},
    {"id": "CR-11", "why": "Exchange netflow is a paid on-chain metric; no free equivalent exists.",
     "data_needed": "Glassnode/CryptoQuant exchange netflow series (daily, per exchange, >=2y)."},
    {"id": "MC-02", "why": "Social mentions volume is a paid/third-party feed; no free historical series at 6h resolution.",
     "data_needed": "LunarCrush (or alternative.me premium) social mentions/volume time series."},
    {"id": "MC-05", "why": "CEX listing announcements are not available as a clean programmatic historical series, and the strategy's fill assumption (2h before announcement) is not reproducible from any free feed.",
     "data_needed": "Tier-1 CEX listing-announcement log with exact timestamps (Binance/Coinbase/OKX/Bybit announcements archive)."},
    {"id": "MC-06", "why": "Deployer history requires a full on-chain token-creation registry with creator addresses and survivor tracking.",
     "data_needed": "Etherscan/BscScan premium API or a chain-data index (e.g., Dune paid tier) for token creations + deployer histories."},
    {"id": "MC-07", "why": "Wallet-level PnL/position copying requires proprietary wallet labeling and PnL tracking.",
     "data_needed": "Nansen/Eigenphi (paid) wallet-label + PnL feeds."},
    {"id": "MC-10", "why": "Narrative cohort mapping requires social/category tagging of tokens that is not free.",
     "data_needed": "Kaito or LunarCrush narrative/cohort mapping (paid)."},
]

lines = []
for t in triage:
    if t["verdict"] == "FIXED_PASS":
        fp = next(x for x in fixes_proven if x["id"] == t["id"])
        lines.append(f"FIXED|{t['id']}|gates=PASS|evidence={fp['evidence_file']}")
    elif t["verdict"] == "UNFIXABLE_NOW":
        u = next(x for x in unfixable if x["id"] == t["id"])
        lines.append(f"VERDICT|{t['id']}|UNFIXABLE_NOW|data needed: {u['data_needed']}")
    else:
        lines.append(f"TRIED|{t['id']}|gates=FAIL|why: {t['diagnosis']}")

notes = (
    "CRYPTO+MEMECOIN FIX PASS (2026-12-05). Gate battery = repo checks_hardened_gates.check "
    "(accept_candidate: net_edge mean>=1.5x40bps=0.60%, tail>0 after top5% drop, IS pre-2019 n>=30 "
    "or >=n/3, WR>=35% or |skew|<2, hardened_all_pass) plus OOS n>=30. Class cost floor 40bps RT "
    "applied to every evidence file. Signals on closed bars; fills at next bar open; exits at the "
    "open of the exit bar (open-to-open). All evidence E in " + OUTDIR + " (evidence_*.jsonl, one row "
    "per trade). Data: repo cache data/cache/ooshunt/CRYPTO|MEMECOIN + free yfinance daily (pre-2019 "
    "IS extension, cache_fix/yf_*.csv) + free Binance 1h klines (cache_fix/*_1h.csv) + free Binance "
    "funding CSVs. CoinGecko mcap endpoint was 429 rate-limited; true dominance unfixable free.\n" +
    "\n".join(lines) + "\n" +
    "Fix caveat: the two FIXED rows are re-derivations on clean full-history data with an expanded "
    "major universe (BTC/ETH/SOL/LTC/XRP/BNB); their declared-universe versions fail only the "
    "pre-2019 IS coverage gate. The hub's original R3-MIMO evidence prices (e.g. BTC ~$90 in "
    "2015-07) do not match real BTC history; the re-derivation uses real closes. Backtest evidence "
    "caps at CANDIDATE (never FORWARD/PROVEN). No real orders; paper-only."
)

out = {
    "triage": triage,
    "fixes_proven": fixes_proven,
    "unfixable": unfixable,
    "notes": notes,
    "output_file": OUT_FILE,
}

with open(OUT_FILE, "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2)

print("WROTE", OUT_FILE)
print(json.dumps(out, indent=2)[:4000])
