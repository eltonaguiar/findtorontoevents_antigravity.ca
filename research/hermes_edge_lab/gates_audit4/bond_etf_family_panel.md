# BOND/ETF New-Family Panel Audit (gates_audit4)

**Families:** F1 credit-spread proxy (HYG/LQD ratio → TLT/SPY risk-on/off) · F2 duration momentum (TLT/AGG/IEF cross-sectional 21-session rank, long top/short bottom) · F3 rate-hedged bond momentum (TLT vs 20d SMA). **Engine:** `bond_etf_engine.py` (hub-identical). **Host:** eltonsgx10 (branch `strategy-exploration-round2`). **Run:** 2026-12-04.

## 1. Engine contract (fixed)

- Signal evaluated at close of session t using data through close t; entry at OPEN of t+1.
- One position at a time; stop executes intraday before time exit on the same bar (low/high tie-break). Time exit at close after max_hold sessions. (All specs here: stop=None → time exit only.)
- Transaction cost: **5 bps round-trip per closed trade** (hub constant `COST_BPS=5.0`, charged once per closed trade — identical to vol/curve/macro engines).
- PnL per closed trade (%), t-stat clustered by entry date (t = mean_cl/(sd_cl/√n_cl)).
- **IS window:** entries in [2019-01-01, 2024-01-01). **OOS window:** entries ≥ 2024-01-01.
- Gate: **CANDIDATE only if IS AND OOS both pass n≥100, t≥2, PF≥1.2, net>0 after cost.** BLOCKED = required symbol OHLCV not in cache. ELIMINATED = IS n≥100 and IS mean net ≤0. Otherwise ACCUMULATING.
- Deterministic: no RNG; rows sorted by Date; single pass.

## 2. Data cache used (all cached daily OHLCV, no new downloads)

| Symbol | File | Coverage |
|--------|------|----------|
| TLT | `data/cache/hub_scan/TLT_1d.csv` | 2002-07-30 → 2026-12-04 (6128 rows) |
| HYG | `data/cache/hub_scan/HYG_1d.csv` | 2007-04-11 → 2026-12-04 (4946 rows) |
| LQD | `data/cache/hub_scan/LQD_1d.csv` | 2002-07-30 → 2026-12-04 (6128 rows) |
| IEF | `data/cache/hub_scan/IEF_1d.csv` | 2002-07-30 → 2026-12-04 (6128 rows) |
| SPY | `data/cache/hub_scan/SPY_1d.csv` | 1993-01-29 → 2026-12-04 (8521 rows) |
| AGG | `data/cache/hub_scan/AGG_1d.csv` | **NOT FOUND** (verified: data/, data/cache/hub_scan, data/research_cache, combined_book/data, data_lake, data_pipeline, daily-feed/data, data/cache/fred, whole-repo find for agg.csv/agg_1d.csv/*.parquet) |

No NaN in open/high/low/close for any used symbol. Each symbol 1993 rows for 2019-01-01 → 2026-12-04.

## 3. Pre-declared specs (14; before backtest)

| ID | Fam | Sym | Side | Signal | Hold |
|----|-----|-----|------|--------|------|
| B1a | F1 | SPY | long | HYG/LQD ratio > 20d SMA (risk-on) | 21 |
| B1b | F1 | TLT | long | HYG/LQD ratio < 20d SMA (risk-off) | 21 |
| B1c | F1 | SPY | long | HYG/LQD 5-session change > 0 | 10 |
| B1d | F1 | TLT | long | HYG/LQD 5-session change < 0 | 10 |
| B1e | F1 | SPY | long | HYG/LQD 21-session change > 0 | 21 |
| B1f | F1 | TLT | long | HYG/LQD 21-session change < 0 | 21 |
| B2a | F2 | – | long | rank21 top of TLT/AGG/IEF | 21 |
| B2b | F2 | – | short | rank21 bottom of TLT/AGG/IEF | 21 |
| B3a | F3 | TLT | long | TLT close > 20d SMA | 21 |
| B3b | F3 | TLT | short | TLT close < 20d SMA | 21 |
| B3c | F3 | TLT | long | TLT close > 20d SMA | 10 |
| B3d | F3 | TLT | short | TLT close < 20d SMA | 10 |
| B3e | F3 | TLT | long | TLT 21-session return > 0 | 21 |
| B3f | F3 | TLT | short | TLT 21-session return < 0 | 21 |

F2 declared as cross-sectional rank (long top / short bottom) but **BLOCKED on data**: AGG daily OHLCV is not in the cache, so the rank universe cannot be built. B2a/B2b are marked BLOCKED, not run.

## 4. Backtest results (engine-computed, verified by independent re-simulation — 5/5 specs match exactly)

| ID | Fam | Sym | Side | Hold | n | mean net% | t_cl | PF | OOS n | OOS mean% | OOS t | maxDD% | verdict |
|----|-----|-----|------|------|---|-----------|------|----|--------|-----------|-------|--------|---------|
| B1a | F1 | SPY | long | 21 | 188 | 0.769 | 2.30 | 1.60 | 29 | 1.418 | 2.16 | -40.3 | ACCUMULATING |
| B1b | F1 | TLT | long | 21 | 186 | -0.050 | -0.17 | 0.97 | 25 | -0.276 | -0.46 | -43.6 | ACCUMULATING |
| B1c | F1 | SPY | long | 10 | 412 | 0.315 | 2.28 | 1.36 | 61 | 0.717 | 2.57 | -35.6 | ACCUMULATING |
| B1d | F1 | TLT | long | 10 | 405 | -0.057 | -0.42 | 0.95 | 61 | -0.432 | -1.32 | -55.7 | ELIMINATED |
| B1e | F1 | SPY | long | 21 | 179 | 0.776 | 2.38 | 1.63 | 27 | 1.912 | 3.70 | -47.9 | ACCUMULATING |
| B1f | F1 | TLT | long | 21 | 171 | 0.183 | 0.63 | 1.14 | 24 | -0.876 | -1.41 | -38.5 | ACCUMULATING |
| B2a | F2 | – | long | 21 | 0 | – | – | – | 0 | – | – | – | BLOCKED |
| B2b | F2 | – | short | 21 | 0 | – | – | – | 0 | – | – | – | BLOCKED |
| B3a | F3 | TLT | long | 21 | 228 | 0.165 | 0.70 | 1.13 | 25 | -0.526 | -1.00 | -33.5 | ACCUMULATING |
| B3b | F3 | TLT | short | 21 | 225 | 0.167 | 0.68 | 1.13 | 30 | 0.014 | 0.02 | -42.9 | ACCUMULATING |
| B3c | F3 | TLT | long | 10 | 416 | 0.014 | 0.11 | 1.01 | 45 | -0.489 | -1.35 | -40.5 | ACCUMULATING |
| B3d | F3 | TLT | short | 10 | 417 | -0.052 | -0.45 | 0.95 | 56 | -0.173 | -0.57 | -49.1 | ACCUMULATING |
| B3e | F3 | TLT | long | 21 | 211 | 0.103 | 0.36 | 1.07 | 24 | -0.982 | -1.36 | -38.7 | ACCUMULATING |
| B3f | F3 | TLT | short | 21 | 203 | 0.037 | 0.14 | 1.03 | 28 | 0.133 | 0.25 | -44.8 | ACCUMULATING |

### IS vs OOS detail (entry-date split; IS 2019-01-01..2023-12-31, OOS ≥ 2024-01-01)

| ID | IS n | IS mean% | IS t | IS PF | OOS n | OOS mean% | OOS t | OOS PF |
|----|------|----------|------|-------|-------|-----------|-------|--------|
| B1a | 48 | 1.085 | 1.38 | 1.79 | 29 | 1.418 | 2.16 | 3.03 |
| B1b | 48 | -0.221 | -0.36 | 0.87 | 25 | -0.276 | -0.46 | 0.80 |
| B1c | 101 | 0.454 | 1.43 | 1.48 | 61 | 0.717 | 2.57 | 2.23 |
| B1d | 100 | -0.159 | -0.53 | 0.87 | 61 | -0.432 | -1.32 | 0.64 |
| B1e | 46 | 1.205 | 1.64 | 1.82 | 27 | 1.912 | 3.70 | 9.19 |
| B1f | 42 | 0.404 | 0.62 | 1.30 | 24 | -0.876 | -1.41 | 0.49 |
| B3a | 45 | 0.021 | 0.03 | 1.01 | 25 | -0.526 | -1.00 | 0.60 |
| B3b | 45 | 1.313 | 2.10 | 2.28 | 30 | 0.014 | 0.02 | 1.01 |
| B3c | 83 | -0.023 | -0.07 | 0.98 | 45 | -0.489 | -1.35 | 0.60 |
| B3d | 86 | 0.280 | 0.98 | 1.30 | 56 | -0.173 | -0.57 | 0.83 |
| B3e | 39 | 0.243 | 0.32 | 1.14 | 24 | -0.982 | -1.36 | 0.52 |
| B3f | 45 | 0.499 | 0.72 | 1.31 | 28 | 0.133 | 0.25 | 1.13 |

## 5. Verdicts

- **F1 (credit-spread proxy):** no CANDIDATE. The risk-on legs (B1a/B1c/B1e) are positive across both IS and OOS with OOS t 2.16–3.70, but all fail the gate on n (OOS n 27–61 < 100; IS n 46–101). **Top candidate: B1c** (HYG/LQD 5-session change >0 → long SPY, hold 10): n=412, IS n=101, OOS n=61, OOS mean +0.72%, OOS t 2.57; the largest n and the only spec with IS n≥100 + OOS t>2. B1e has the strongest OOS signal (t 3.70, +1.91%/trade) but only 27 OOS trades. Risk-off TLT legs (B1b/B1d/B1f) are weak-to-negative → B1d ELIMINATED.
- **F2 (duration momentum):** BLOCKED — AGG daily OHLCV not in cache (TLT/IEF present). Cannot build the 3-asset rank universe.
- **F3 (rate-hedged bond momentum):** no CANDIDATE; all ACCUMULATING. SMA-based TLT legs are marginal (PF ~1.13, t<0.7); hold-10 variants are ~noise; short legs (B3b/B3d) show modest IS edge but no OOS confirmation.

## 6. Caveats (honest)

- OOS n is small for all 21-session-hold specs (24–30 trades over 2024–2026), so the n≥100 OOS gate is structurally hard for monthly-ish turnover; verdicts are "ACCUMULATING (small n/weak stats)", not eliminations.
- TLT short legs charge the same 5 bps round-trip; no borrow-cost/rebate modeled.
- HYG/LQD ratio uses raw close prices (not total-return adjusted); HYG history starts 2007, so F1 pre-2007 is excluded by the ratio index.
- Max drawdown is computed on the compounded closed-trade PnL curve (exit-date marking), not a marked-to-market daily equity curve.
- 2026-12-04 bar is included as cached; entry at open of t+1 means a 2026-12-03 signal enters at the 2026-12-04 open.

## 7. Artifacts

- Engine: `research/hermes_edge_lab/gates_audit4/bond_etf_engine.py` (exact code, deterministic; also embedded in results JSON `meta.engine_script`).
- Specs: `research/hermes_edge_lab/gates_audit4/bond_etf_specs.json`.
- Results: `research/hermes_edge_lab/gates_audit4/bond_etf_family_results.json` (all metrics, cache file paths, engine code).
- Independent verification: `/tmp/verify_bond.py` re-simulation → 5/5 specs match exactly (B1c, B1e, B3a, B3b, B3d).
