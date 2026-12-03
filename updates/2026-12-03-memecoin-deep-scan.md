# Memecoin deep scan - 2026-12-03

**Status:** read-only (`SELECT`/`SHOW`/`DESCRIBE` only). No writes, no orders. Produced by
`trading_scan/db_extended_scan.py --memecoin` plus bounded Python-side aggregation over
`ejaguiar1_memecoin` on `mysql.50webs.com`. No credential appears in this file. NOTE: the
`trading_scan/` directory was later removed from the workspace by an external process (it was never
git-tracked); the numbers below were produced while it existed.

---

## 1. Schema inventory

58 tables, ~42,969 rows in total (`information_schema` estimates). Largest tables:

| Table | ~Rows | Cols | Outcome columns present |
|---|---|---|---|
| `psi_ohlcv_cache` | 17,715 | 12 | pair (price cache, no PnL) |
| `bt100_results` | 8,000 | 23 | pair, created_at |
| `psi_tournament` | 3,616 | 10 | created_at |
| `pump_forensics_scans` | 3,471 | 28 | pair, pnl_pct, resolved_at |
| `psi_results` | 2,400 | 21 | pair |
| `mc_scan_log` | 2,255 | 12 | pair, created_at |
| `he_backtest` | 848 | 17 | pair, created_at |
| `ae_results` | 848 | 15 | pair, created_at, strategy_name |
| `science_engine_picks` | 588 | 18 | pair, pnl_pct, resolved_at |
| `mc_winners` | 476 | 17 | pair, pnl_pct, resolved_at |

Smaller outcome-bearing tables: `bt100_picks` 381, `algo_battle_preds` 196, `tv_signals` 158,
`ae_signals` 94, `ah_signals` 54, `he_signals` 52, `pp_picks` 43, `algo_predictions` 29,
`ke_signals` 15, `psi_signals` 12, `ai_personal_predictions` 9, `ec_signals` 9, `ai_predictions` 6,
`sf_signals` 3, `tp_picks` 3, `spike_detector_alerts` 2.

The DB is small and looks archival: the newest resolved outcomes are from early May 2026.

## 2. Row counts and date range

- Outcome rows with a non-null PnL and timestamp: **1,314** across **614** (label, symbol) keys.
- Date range (`resolved_at`/`created_at`): **2026-02-11 01:46:37 .. 2026-05-04 18:32:07**.

## 3. Per (strategy, symbol) statistics with n>=30

Method: n = closed rows with numeric PnL, deduplicated per key; WR = share with PnL > 0; PF = gross
profit / gross loss (UNMEASURED when there is no loss); thirds-positive = how many of the 3
chronological thirds have a positive mean PnL; Wilson lower bound at 95%; template guard = a key whose
PnL takes <= 2 distinct values is flagged as unmeasured.

**Exactly one key reaches n>=30, and it is a template:**

| # | strategy | symbol | n | WR | PF | avg | wilson_lo | thirds+ | distinct_pnl | template |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | BUY | SIREN_USDT | 31 | 0.000 | UNMEASURED | 0.000 | 0.000 | 0/3 | 1 | **YES** |

All 31 rows carry the same PnL value, so its 0% WR is a recording constant, not evidence of a losing
strategy. **601 of 614 keys are templates** - almost the entire DB records a single PnL value per key,
so the DB cannot support a strategy-level ranking on its own. The top-20/bottom-20 ranking is therefore
empty: there is no non-template key with n>=30.

Labels are also coarse (`BUY` 33 keys, `LEAN_BUY` 62 keys); they look like signal actions, not
strategy names, and no single symbol dominates (top-symbol share: `BUY` 0.030, `LEAN_BUY` 0.016).

### 3.1 The 8 tables without a label column

`ah_signals`, `ai_predictions`, `bt100_picks`, `ec_signals`, `he_signals`, `psi_signals`,
`pump_forensics_scans`, `sf_signals` have `pair`, `pnl_pct` and `resolved_at` but no strategy column.
Scanned with the table name as the label: **445 rows, 100 keys, date range 2026-02-14 .. 2026-04-16**,
pooled WR 0.476, PF 0.959, avg -0.396, thirds 2/3, 392 distinct PnL values (not a template). No single
key reaches n>=30.

## 4. Comparison with the memecoin-labelled rows in `ejaguiar1_stocks`

Prior scan (`updates/2026-12-03-db-consistency-scan.md`, section 4.2): asset class `memecoin`, n=162,
WR 0.346, PF 0.535, avg -0.644, 0/3 thirds positive.

Recomputed today from the same three sources (`at_pick_outcomes`, `at_signal_outcomes`,
`trading_picks` in `ejaguiar1_stocks`):

| Definition | n | WR | PF | avg | wilson_lo | thirds+ | distinct |
|---|---|---|---|---|---|---|---|
| prior scan (asset_class `memecoin`) | 162 | 0.346 | 0.535 | -0.644 | 0.277 | 0/3 | - |
| `asset_class = 'memecoin'` only, dedup on (symbol, strategy, ts) | 203 | 0.404 | 0.771 | -0.341 | 0.339 | 0/3 | 165 |
| `asset_class IN ('memecoin','meme')`, same dedup | 211 | 0.355 | 0.302 | -1.386 | 0.294 | 0/3 | 166 |
| `memecoin|meme`, dedup incl. direction (4-part key) | 249 | 0.357 | 0.446 | -1.254 | - | 0/3 | - |
| **all USDT-symbol rows**, same dedup | **40,330** | **0.426** | **1.089** | **0.089** | **0.422** | **2/3** | **10,275** |

The n=162 figure is **not reproducible exactly** from the current data (three plausible definitions give
203, 211 and 249); the cause is not resolvable read-only - the prior scan applied an asset-class filter
whose exact normalisation is not recorded, and rows have been added since. All variants agree in
direction: **negative, 0/3 thirds positive, WR ~0.35-0.40, PF below 1**.

- The **memecoin DB is uninformative** (601/614 keys are templates, 1 key at n>=30 which is itself a
  template, last outcome May 2026).
- The **USDT-symbol rows in `ejaguiar1_stocks`** are the only large memecoin-relevant sample (n=40,330,
  WR 0.426, PF 1.089, 2/3 thirds, wilson_lo 0.422). It still fails the coin-flip gate
  (wilson_lo <= 0.50) and mixes many strategies, so it is a population description, not an edge.
  Largest contributors: `luxalgo_confluence` (n=10,633, WR 0.459, PF 1.129),
  `short_dominant_engine` (n=1,804, WR 0.508, PF 1.293),
  `st_fear_greed_contrarian (Revival)` (n=1,903, WR 0.307, PF 0.372),
  `volume_spike_breakout` (n=948, WR 0.178, PF 0.392),
  `Crypto RSI Scout` (n=815, WR 0.064, PF 0.118).

## 5. Template-outcome guard

A key is a template when its PnL takes <= 2 distinct values. In this DB that is **601/614 keys**, i.e.
98%. The guard excludes templates from the ranking, which is why the ranking is empty. This is the
same failure mode documented for `at_pick_outcomes` in the prior scan, but far more extreme.

## 6. Open questions

| # | Question | Decision taken | What would settle it |
|---|---|---|---|
| 1 | Why is almost every memecoin key a constant PnL? | Treat as unmeasured; exclude from ranking | resolver audit of how `pnl_pct` is written |
| 2 | Has the memecoin DB been abandoned? | Note last outcome 2026-05-04 | check the writer job that populates it |
| 3 | Which n=162 definition did the prior scan use? | Report all variants; do not claim a match | re-read the prior tool's exact asset-class filter |
| 4 | Is the USDT population in `ejaguiar1_stocks` a memecoin edge? | No - wilson_lo 0.422 <= 0.50 | per-strategy forward test at n>=30 |
