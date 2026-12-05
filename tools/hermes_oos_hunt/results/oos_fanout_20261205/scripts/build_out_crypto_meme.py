#!/usr/bin/env python3
"""Build scan_out_crypto_memecoin.json (paper-only live scan output)."""
import json, os, datetime

OUT_DIR = r"C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205"
OUT = os.path.join(OUT_DIR, "scan_out_crypto_memecoin.json")
now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

cache = {  # last full bar close refs (from repo cache CSVs)
    "CRYPTO": {"BTCUSDT": 51918.2, "ETHUSDT": 1576.78, "SOLUSDT": 65.63, "BNBUSDT": 506.77},
    "MEMECOIN": {"DOGEUSDT": 0.05558, "SHIBUSDT": 3.44e-06, "PEPEUSDT": 3.25e-06},
}
cache_path = {
    "CRYPTO": "C:/Users/zerou/fte_repo/data/cache/ooshunt/CRYPTO/<SYM>.csv",
    "MEMECOIN": "C:/Users/zerou/fte_repo/data/cache/ooshunt/MEMECOIN/<SYM>.csv",
}

def gate_detail(strategy, cls, stats, fails):
    parts = [f"status={stats['n']}, mean_net={stats['mean_net_pct']}%, t={stats['t']}, PF={stats['pf']}, WR={stats['wr']}%, skew={stats['skew']}, IS n={stats['is_n']}, OOS n={stats['oos_n']}, OOS mean={stats['oos_mean']}%, tail5%drop_mean={stats['tail_mean_after_drop_top5']}% (need >0), net_edge_min={stats['net_edge_min_pct']}%"]
    parts.append("FAILING GATES: " + ", ".join(fails))
    return "; ".join(parts)

crypto_fails = []
r5_fails = ["net_edge (0.1954% < 0.60%)", "tail (top-5% drop mean -0.9034% <= 0)", "is_coverage (pre-2019 n=20 < 30)"]
crypto_fails.append({
    "strategy": "R5_crypto_rsi_rev", "reason": "BACKTEST_GATES_FAIL (fires=true, not enterable)",
    "detail": "Signal FIRES at 2026-12-04 close on all 4 majors (RSI14 17.0/24.2/27.7/23.4 <28, close<SMA200, 3 consecutive red days). "
              + gate_detail("R5_crypto_rsi_rev", "CRYPTO",
                            {"n":133,"mean_net_pct":0.1954,"t":0.244,"pf":1.162,"wr":50.4,"skew":0.27,
                             "is_n":20,"oos_n":113,"oos_mean":1.3461,"tail_mean_after_drop_top5":-0.9034,
                             "net_edge_min_pct":0.6}, r5_fails)
              + f" Quote basis: {cache_path['CRYPTO']} last bar 2026-12-04 (BTC {cache['CRYPTO']['BTCUSDT']}, ETH {cache['CRYPTO']['ETHUSDT']}, SOL {cache['CRYPTO']['SOLUSDT']}, BNB {cache['CRYPTO']['BNBUSDT']}). Never entered: gates fail.",
})
r6_fails = ["tail (top-5% drop mean -0.0191% <= 0)"]
crypto_fails.append({
    "strategy": "R6_crypto_rp_mom", "reason": "TAIL_GATE_FAIL + NO_SIGNAL",
    "detail": "Signal NOT firing at last Friday 2026-12-04 close: all four 90d momenta negative (BTC -34.97%, ETH -36.43%, SOL -36.39%, BNB -33.89%) => scores<0, no positive-score names (base rule enters all positive-score names Monday open). "
              + gate_detail("R6_crypto_rp_mom", "CRYPTO",
                            {"n":925,"mean_net_pct":1.4165,"t":4.223,"pf":1.731,"wr":55.0,"skew":1.65,
                             "is_n":47,"oos_n":878,"oos_mean":1.5201,"tail_mean_after_drop_top5":-0.0191,
                             "net_edge_min_pct":0.6}, r6_fails)
              + " Funding-overlay study (merged_r6_funding.py): yearly weekly means decay 2021 +3.94 -> 2026 -2.08; clustered t=2.48; treat edge as decaying. Quote basis: cache last bar 2026-12-04.",
})
r18_fails = ["is_coverage (pre-2019 n=12 < 30) -> UNVERIFIABLE_IS"]
crypto_fails.append({
    "strategy": "R18_crypto_monthly_rp_mom", "reason": "IS_COVERAGE_FAIL (UNVERIFIABLE_IS)",
    "detail": "Monthly cadence: no pending monthly decision at today's scan (last completed month-end signal was 2026-11-30 close -> entry 2026-12-01 open, already historical; next decision 2026-12-31). Current cross-section also shows negative 90d momentum across all majors. "
              + gate_detail("R18_crypto_monthly_rp_mom", "CRYPTO",
                            {"n":213,"mean_net_pct":6.6812,"t":2.135,"pf":2.091,"wr":53.1,"skew":8.84,
                             "is_n":12,"oos_n":201,"oos_mean":7.1963,"tail_mean_after_drop_top5":0.8066,
                             "net_edge_min_pct":0.6}, r18_fails)
              + " Hub status ACCUMULATING (not eliminated) but gates fail; not enterable.",
})

meme_fails = []
meme_fails.append({
    "strategy": "R13_meme_rev", "reason": "ELIMINATED (hub status) - never enter regardless of raw numbers",
    "detail": "Hub row R13_meme_rev status=ELIMINATED. Signal NOT firing at 2026-12-04 close: RSI14 DOGE 34.6 / SHIB 30.6 / PEPE 33.2 (all >=25, rule needs <25); all below 50d SMA though. "
              + gate_detail("R13_meme_rev", "MEMECOIN",
                            {"n":53,"mean_net_pct":5.9558,"t":5.97,"pf":11.589,"wr":79.2,"skew":0.18,
                             "is_n":0,"oos_n":53,"oos_mean":5.9558,"tail_mean_after_drop_top5":5.1757,
                             "net_edge_min_pct":0.6}, ["is_coverage (pre-2019 n=0 < 30) -> UNVERIFIABLE_IS", "status ELIMINATED"])
              + f" Quote basis: {cache_path['MEMECOIN']} last bar 2026-12-04 (DOGE {cache['MEMECOIN']['DOGEUSDT']}, SHIB {cache['MEMECOIN']['SHIBUSDT']}, PEPE {cache['MEMECOIN']['PEPEUSDT']}). Fires=false; eliminated row never entered.",
})

notes = (
    "Paper-only live scan, Saturday 2026-12-05 EST. CRYPTO and MEMECOIN markets OPEN (crypto 24/7). "
    "Cache freshness: all CRYPTO/MEMECOIN symbols used (BTC/ETH/SOL/BNB, DOGE/SHIB/PEPE) have last completed bar 2026-12-04 "
    "(>= required 2026-12-04) -> no refresh needed; no cache files modified. "
    "Signal evaluation used the engine's own code (candidates.py funcs + engine.load/rsi/sma) on CLOSED bars only, dropna applied "
    "(last full bar = 2026-12-04; no newer partial row present). "
    "Bar convention: daily klines are labeled by UTC open time, so bar 2026-12-04 closes 2026-12-05 00:00 UTC; next (forming) bar is "
    "2026-12-05, entry for a same-day signal would be next open = 2026-12-05 00:00 UTC. "
    "For R6 (weekly Friday signal) the last Friday is 2026-12-04 and entry would be Monday 2026-12-07 open. "
    "GATE VERDICTS (accept_candidate, CRYPTO/MEMECOIN floor 40bps => net_edge>=0.60%): R5 FAIL (net_edge 0.1954%, tail -0.9034%, IS n=20); "
    "R6 FAIL (tail -0.0191%); R18 FAIL (IS n=12 UNVERIFIABLE); R13 ELIMINATED + no IS. "
    "DUP check vs forward_book.json open picks [(strategy,symbol)]: R2_best_six_months x6, BOND-B1c/SPY, FOREX-F3/basket - none overlap with "
    "R5/R6/R18/R13 candidates. No new entries this scan: no gate-passing strategy currently fires. "
    "Line summary: GATEFAIL|R5_crypto_rsi_rev|net_edge+tail+is_coverage (fires=true) | NOSIGNAL|R6_crypto_rp_mom|all 90d momentum negative | "
    "GATEFAIL|R18_crypto_monthly_rp_mom|is_coverage (no pending monthly decision) | NOSIGNAL|R13_meme_rev|RSI<25 not hit (also ELIMINATED)."
)

payload = {
    "class_scans": [
        {
            "asset_class": "CRYPTO",
            "market_state": "OPEN (24/7, Saturday 2026-12-05)",
            "cache_last_bar": "2026-12-04",
            "entries": [],
            "gate_fail_checks": crypto_fails,
        },
        {
            "asset_class": "MEMECOIN",
            "market_state": "OPEN (24/7, Saturday 2026-12-05)",
            "cache_last_bar": "2026-12-04",
            "entries": [],
            "gate_fail_checks": meme_fails,
        },
    ],
    "notes": notes,
    "output_file": OUT,
}

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(payload, f, indent=2)
print("WROTE", OUT)
print(json.dumps(payload, indent=0, default=str))
