# Extensive scan - COMMODITY - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/commodity_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar: `reports/forward_observations.jsonl` contains **0** `=F` rows and no commodity pick carries a resolver/intrabar field, so an intrabar-true population does not exist here (see Open questions).

Units: every source is converted to **percent** PnL before pooling. `dashboard_data.json` and `KIMI_RISEOFTHECLAW/data/closed_picks.json` are already percent. `alpha_engine/data/closed_picks.json` **mixes units inside one file** (52 commodity rows are fractions, 73 are percent) and `multi_asset/data/multi_asset_closed.json` stores fractions - both were converted row-by-row, never per file: a row is multiplied by 100 only when its direction-aware `(exit-entry)/entry*100` recompute (or, when `exit_price` is missing, its `realized_pnl_pct` sibling) is exactly 100x the stored value. Verified example: `CL=F pnl_pct -0.03` vs recompute `-3.0%`; `GC=F pnl_pct -0.007481` vs `realized_pnl_pct -0.7481`. Rows with a non-zero PnL that could not be unit-verified would be quarantined rather than guessed - after the witness rule above, **0 rows are quarantined**.

Reclassification (the prior quant review's instruction that FUTURES contracts be moved into COMMODITY): a row is COMMODITY when its declared class says so, or when its symbol is a physical-commodity contract (`GC=F, SI=F, CL=F, HG=F, NG=F, ZW=F, ZC=F, KC=F` from the task scope, plus the commodity contracts actually present: `PL=F, PA=F, HE=F, ZS=F, SB=F, CT=F`). Equity-index and rate futures (`ES=F, NQ=F, YM=F, ZN=F, ...`) stay **out** of COMMODITY. Reclassified rows: **dashboard 69** (SI=F 9, PL=F 5, HE=F 6, ZW=F 7, PA=F 7, CL=F 10, NG=F 8, ZC=F 2, GC=F 9, HG=F 7, SB=F 1), **alpha_engine 8** (HE=F 1, PL=F 1, SI=F 1, ZW=F 2, GC=F 1, HG=F 1, PA=F 2), **multi_asset 23** (SI=F 10, GC=F 6, CL=F 4, HG=F 3) - before dedupe.

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, 50 COMMODITY + 4 FUTURES, 192 commodity-class rows walked, 71 closed with PnL (55 open excluded, 66 unknown-status excluded); `generated_at` 2026-11-22T04:00:19Z [SRC: dashboard]
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, 125 commodity rows, all closed with PnL - mtime 2026-11-20 [SRC: alpha_engine]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, 23 commodity rows, all closed with PnL - mtime 2026-11-19 [SRC: multi_asset]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, **0 commodity** (1,644 crypto + 745 forex only) - UNMEASURED [SRC: kimi]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, its only commodity-ish row is `ZN=F` (a Treasury future, **not** reclassified) - UNMEASURED

Ledger defects handled:

- **Duplicates:** the protocol key `(symbol, direction, timestamp, source_system)` removes **39** rows (alpha_engine 30 repeated emissions, multi_asset 9). First row wins.
- **Zero-PnL scratches:** 92 rows with `pnl == 0` (neither win nor loss): `futures_momentum` 73 (alpha_engine force-closed `FORCE_CLOSED_TOXIC` with `exit == entry`), `inverse_luxalgo_confluence` 14 (dashboard), `commodity_momentum` 2, and 3 singletons. `futures_momentum`'s WR 0.000 is therefore 0 wins / 25 losses / 73 scratches, not 98 losses.
- **Price-feed guards:** none triggered - the |PnL| <= 100% and exit/entry in [0.5, 2.0] guards are active in `commodity_scan.py` so a wrong-decimal row cannot silently re-enter.

**Pooled population: n = 180 closed COMMODITY picks with numeric PnL, 12 distinct symbols, 19 distinct strategies.** This is below the G2 CLASS gate (n >= 100 is met, but the pooled gate still fails on evidence - see below); per-symbol claims stay at the sub-population level.

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Protocol seed `20261203` gives [-1.668, -0.463]; the subtask seed `42` gives [-1.686, -0.430] - the seed changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all COMMODITY (pooled) | 180 | 0.111 | 0.318 | -1.015 | 0.000 | 1.082 | 0.073 | [-1.668, -0.463] | NO_EDGE_EVIDENCE |
| dashboard | 71 | 0.155 | 0.205 | -1.9205 | -1.000 | 0.763 | 0.089 | [-3.105, -0.954] | NO_EDGE_EVIDENCE |
| alpha_engine | 95 | 0.074 | 0.545 | -0.369 | 0.000 | 1.167 | 0.036 | [-1.237, +0.321] | NO_EDGE_EVIDENCE |
| multi_asset | 14 | 0.143 | 0.423 | -0.802 | -0.860 | 2.539 | 0.040 | [-2.059, +0.778] | INSUFFICIENT_N |
| kimi | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| institutional | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| LONG (all) | 61 | 0.295 | 1.517 | +0.438 | 0.000 | 2.191 | 0.196 | [-0.389, +1.259] | NO_EDGE_EVIDENCE |
| SHORT (all) | 119 | 0.017 | 0.032 | -1.759 | 0.000 | 0.672 | 0.005 | [-2.584, -1.034] | NO_EDGE_EVIDENCE |
| SI=F | 48 | 0.042 | 0.022 | -1.990 | 0.000 | 0.157 | 0.012 | [-3.677, -0.746] | NO_EDGE_EVIDENCE |
| PL=F | 40 | 0.025 | 0.047 | -0.992 | 0.000 | 0.515 | 0.004 | [-1.596, -0.452] | NO_EDGE_EVIDENCE |
| HG=F | 33 | 0.121 | 0.767 | -0.225 | 0.000 | 1.918 | 0.048 | [-1.195, +0.814] | NO_EDGE_EVIDENCE |
| GC=F | 17 | 0.118 | 2.342 | +0.495 | 0.000 | 8.196 | 0.033 | [-0.567, +1.896] | INSUFFICIENT_N |
| CL=F | 16 | 0.188 | 0.243 | -2.905 | -1.074 | 0.972 | 0.066 | [-6.834, +0.404] | INSUFFICIENT_N |
| NG=F | 10 | 0.000 | 0.000 | -2.485 | -1.001 | UNMEASURED | 0.000 | [-4.850, -0.807] | INSUFFICIENT_N |
| futures_momentum | 98 | 0.000 | 0.000 | -1.076 | 0.000 | UNMEASURED | 0.000 | [-1.475, -0.709] | NO_EDGE_EVIDENCE |
| ex `futures_momentum` | 82 | 0.244 | 0.525 | -0.941 | -0.067 | 1.128 | 0.164 | [-2.227, +0.247] | NO_EDGE_EVIDENCE |
| ex `SI=F` | 132 | 0.136 | 0.488 | -0.660 | 0.000 | 1.464 | 0.088 | [-1.322, -0.035] | NO_EDGE_EVIDENCE |
| ex zero-PnL scratches | 88 | 0.227 | 0.318 | -2.076 | -1.124 | 1.082 | 0.152 | [-3.400, -0.948] | NO_EDGE_EVIDENCE |
| score <50 | 164 | 0.067 | - | - | - | - | 0.040 | - | NO_EDGE_EVIDENCE |
| score 50-65 | 13 | 0.615 | - | - | - | - | 0.355 | - | INSUFFICIENT_N |
| score 65-80 | 2 | 0.500 | - | - | - | - | 0.095 | - | INSUFFICIENT_N |
| score >=80 | 1 | 0.000 | - | - | - | - | 0.000 | - | INSUFFICIENT_N |
| trust >=5 | 11 | 0.636 | - | +0.960 | - | - | 0.354 | - | INSUFFICIENT_N |
| trust 3-4 | 0 | UNMEASURED | - | - | - | - | - | - | INSUFFICIENT_N |
| trust <3 | 41 | 0.098 | - | -3.583 | - | - | 0.039 | - | NO_EDGE_EVIDENCE |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/commodity_scan.py`. `-` = not computed for that slice (the protocol's score/trust rows only require n and WR).

`top_symbol_pnl_share = 0.283` (SI=F; CL=F 0.217, HG=F 0.160, PL=F 0.124, NG=F 0.071). Direction split: 61 long / 119 short.

### Per-strategy (n >= 30, 1 strategy qualifies) - top 10 / bottom 10 by mean PnL

Only `futures_momentum` (n=98) reaches G1, so the top and bottom lists are the same single row:

| strategy | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| `futures_momentum` | 98 | 0.000 | 0.000 | -1.076 | 0.000 | NO_EDGE_EVIDENCE |

It is the worst strategy in the class by WR: 0 wins, 25 losses, 73 zero-PnL force-closes. The best strategies by mean are all far below G1: `commodity_rsi_divergence` n=12 WR 0.583 avg +0.788, `cta_commodity_momentum_term` n=3 avg +6.239, `futures_tsmom_winner` n=4 avg +2.121 - every one INSUFFICIENT_N.

### DSR estimate

Deflated Sharpe over the pooled per-trade PnL series, using [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (`returns_stats`, `sharpe_variance`, `deflated_sharpe_ratio`; Bailey & Lopez de Prado 2014) run read-only:

- per-trade Sharpe -0.242, SR variance 0.00269, skew -3.07, excess kurtosis +15.55, n = 180
- number of distinct strategies tested `N = 19` (the multiplicity count)
- **DSR probability = 0.0000** - the pooled Sharpe is far below what 19 trials of noise would produce. Not evidence of edge; evidence against one.

### Hypothesis verdicts

| hypothesis | cohort hi | cohort lo | verdict | why |
|---|---|---|---|---|
| H-M1: CL=F is the strongest liquid symbol (tournament: 61.97% WR, PF 3.44, n=71) | CL=F on the current ledger: n=16, WR 0.188, PF 0.243, wilson_lo 0.066, boot [-6.834, +0.404] | next best by mean: GC=F n=17 avg +0.495; the best symbol by mean is ZC=F avg +6.697 (n=2) | **INSUFFICIENT_N** (and the point estimate contradicts the claim) | CL=F has only 16 closed picks, so the pre-registered `n>=30 and wilson_lo > 50%` test cannot even be applied; its WR 18.8% and wilson_lo 6.6% are nowhere near the tournament's 61.97%. The tournament number is a backtest/tournament figure from `updates/2026-12-03-asset-class-ml-performance-report.md`, not a ledger observation, and the two are not comparable populations. |
| H-M2: single-strategy dependency | full class avg -1.015 (n=180) | ex top strategy `futures_momentum`: n=82, WR 0.244, PF 0.525, avg -0.941, wilson_lo 0.164, boot [-2.227, +0.247] | **FAIL** (no dependency - the class is negative either way) | Removing the strategy with 54.4% of the picks does **not** flip the mean: it stays negative (-0.941) and the bootstrap CI still straddles 0. The class does not hinge on one strategy; every version of it is negative. |
| H-M3: strategy diversification (>=3 strategies with n>=30, >=2 with positive expectancy) | strategies with n>=30: 1 | strategies with positive expectancy among those: 0 | **INSUFFICIENT_N** | Only `futures_momentum` reaches n>=30. The strategy population is long-tailed (19 strategies, 17 with n<15), so diversification cannot be demonstrated on this ledger. |

## Passing sub-populations

- none - no population in the metrics table has a gate verdict starting `PASS`. The nearest is trust >=5 (n=11, WR 0.636, avg +0.960) which is INSUFFICIENT_N, and LONG (n=61, WR 0.295) which has a positive mean but a wilson_lo of 0.196 and a CI straddling 0.

## Weak/falsified populations

- all COMMODITY (pooled) - n=180 - WR 0.111 - PF 0.318, avg -1.015, boot CI entirely negative; the class is negative on every cut tried - [SRC: pooled]
- SHORT (all) - n=119 - WR 0.017 - 2 wins in 119, PF 0.032, avg -1.759; the dominant direction is the dominant loser - [SRC: pooled]
- SI=F - n=48 - WR 0.042 - PF 0.022, avg -1.990, largest single-symbol share of |PnL| (0.283) - [SRC: pooled]
- PL=F - n=40 - WR 0.025 - PF 0.047, avg -0.992 - [SRC: pooled]
- HG=F - n=33 - WR 0.121 - PF 0.767, avg -0.225, CI straddles 0 - [SRC: pooled]
- `futures_momentum` - n=98 - WR 0.000 - PF 0.000; 73 of its 98 rows are zero-PnL force-closes, and the 25 realised outcomes are all losses - [SRC: alpha_engine + dashboard]
- CL=F - n=16 - WR 0.188, avg -2.905 - **contradicts** the prior "commodity trend on crude" claim (61.97% WR / PF 3.44) - [SRC: pooled]
- dashboard / alpha_engine / multi_asset as sources - every source with n>=30 is NO_EDGE_EVIDENCE with a negative mean; no source rescues the class - [SRC: per source rows]

## Suggested variations with pre-registered tests

One variant per passing or near-passing sub-population. Nothing here was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| **V-M1 Bollinger mean-reversion on GC=F / SI=F / HG=F** (near-passing: GC=F avg +0.495 PF 2.34, HG=F PF 0.767 - metals are the only sub-population with a non-negative mean at n>=16) | Metals mean-revert after short-term overextension; the current `vix_reversal`/momentum losses are the wrong side of it | Enter on close below the 20-bar lower Bollinger band (2 sigma), exit at the middle band or 10 bars; per-symbol wilson_lo vs 0.5 and boot_lo vs 0 on n>=30 per symbol | n>=30 per symbol AND wilson_lo>0.5 AND boot_lo>0; if the 3 symbols are pooled, require the pooled gate to hold at the Bonferroni-adjusted alpha for 3 tests |
| **V-M2 CTA cross-asset TSMOM as a secondary sleeve** (near-passing: `cta_commodity_momentum_term` n=3 avg +6.239, `futures_tsmom_winner` n=4 avg +2.121 - both positive but tiny) | Time-series momentum across the whole commodity complex (not one symbol) is the documented premium; the ledger's single-symbol momentum losses come from concentration, not from the signal | Vol-scaled 1/3/12-month TSMOM ensemble on 12 liquid contracts, monthly rebalance, no fixed TP/SL; evaluate on the pooled forward ledger | Pooled n>=100 AND wilson_lo>0.5 AND boot_lo>0 over at least 8 symbols, with no single symbol above 20% of |PnL| |

Multiple comparisons: 3 hypotheses + 12 symbols + 19 strategies + 4 score buckets + 3 trust buckets = **19 distinct strategies** counted for the DSR (the protocol's N). Every number above is exploratory; none clears a gate.

Least survivable number: **the pooled mean -1.015% per commodity pick (n=180, boot CI [-1.668, -0.463])** - it is the one number that survives every cut: removing the top strategy (-0.941), the top symbol (-0.660) or all zero-PnL scratches (-2.076) never brings it back to zero, and the DSR (0.0000 over 19 trials) says the class Sharpe is indistinguishable from - or worse than - noise. Any future commodity claim has to beat *that* number, not the tournament's CL=F 61.97%.

## Open questions

- **No intrabar-true population exists for commodities.** `reports/forward_observations.jsonl` has 0 `=F` rows and no commodity pick carries a resolver field, so every number here is ledger-derived. Settling it needs a bar-based re-resolution (`tools/pilot_forward_bridge.py` + `tools/crypto_bars.py` style) against real GC/SI/CL/HG bars.
- **CL=F is only n=16.** The H-M1 claim rests on a tournament backtest (n=71) that is not in the ledger. A comparison needs the tournament's pick list, which is not in the repo - UNMEASURED.
- **73 `FORCE_CLOSED_TOXIC` scratches** in `futures_momentum` hide whether the strategy was stopped out flat or never traded. With PnL 0 and `exit == entry`, the true outcome is unmeasurable from this ledger; the strategy's realised 25 outcomes are all losses either way.
- **Kimi and institutional have no commodity rows**, so the class is effectively two sources (dashboard + alpha_engine) carrying 92% of n.
- **Trust is populated on only 52 of 180 rows** with exactly two values (11 rows at trust 6, 41 at trust 2), so the trust curve is a two-point comparison, not a curve.
