# Extensive scan - FUTURES - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/futures_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar: no FUTURES-labelled pick carries a resolver/intrabar field and `reports/forward_observations.jsonl` contains no `=F` rows, so an intrabar-true FUTURES population does not exist here (see Open questions).

Units: every source is converted to **percent** PnL before pooling, row by row (never per file). `dashboard_data.json` is already percent. `alpha_engine/data/closed_picks.json`, `multi_asset/data/multi_asset_closed.json` and `multi_asset/data/institutional_closed.json` store fractions on these rows and were multiplied by 100 when the direction-aware `(exit-entry)/entry*100` recompute (or the `realized_pnl_pct` sibling when `exit_price` is missing) was exactly 100x the stored value. Verified examples: `ES=F pnl_pct -0.025` vs recompute `-2.5%`; `ZN=F pnl_pct -0.008789` vs `realized_pnl_pct -0.8789`. Of the 14 kept rows, 5 were converted and 9 were already percent; 0 rows were quarantined (the |PnL| <= 100% and exit/entry in [0.5, 2.0] guards are active).

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, **4 FUTURES** (ES=F, NQ=F, GC=F, HG=F) - `generated_at` 2026-11-22T04:00:19Z [SRC: dashboard]. Its `picks.active_raw` (4,287 rows) holds 14 more FUTURES rows, all OPEN or EXPIRED with `pnl_pct == 0` - excluded from every metric (4 open, 0 closed) [SRC: dashboard].
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, **4 FUTURES** (ES=F, NQ=F, GC=F, HG=F) - mtime 2026-11-20 [SRC: alpha_engine]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, **28 FUTURES**, all closed with PnL - mtime 2026-11-19 [SRC: multi_asset]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, **1 FUTURES** (ZN=F) - mtime 2026-11-19 [SRC: institutional]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, **0 FUTURES** (1,644 crypto + 745 forex only) - UNMEASURED [SRC: kimi]

Ledger defects handled:

- **Duplicates:** the protocol key `(symbol, direction, timestamp, source_system)` removes **3** rows from the kept population (multi_asset ZN=F re-resolutions), **9** from the excluded commodity rows and **12** from the full FUTURES-labelled set. First row wins. Every count below is deduped.
- **Zero-PnL scratches:** 7 of the 14 kept rows have `pnl == 0` - all 6 YM=F `inverse_luxalgo_confluence` EXPIRED rows (`exit == 0`, `entry = 0.1374`) and 1 ZN=F EXPIRED row (`exit == entry`). They are neither wins nor losses. 3 more excluded commodity rows are scratches.
- **Price-feed guards:** none triggered, but two rows are visibly mislabelled or mispriced and are disclosed rather than silently cleaned: the YM=F rows carry `entry_price 0.1374` (a Dow future trades ~40,000) and the ES=F rows carry `entry 7614` / `exit 7423.65` (an S&P future was ~6-7k; 7614 is plausible for ES in this snapshot, but the ES=F label on the *alpha_engine* copy is the same trade re-emitted).

**Population:** 35 FUTURES-labelled closed picks with numeric PnL. **21 are excluded** as commodity contracts already counted in the COMMODITY report (GC=F 6, HG=F 5, CL=F 5, SI=F 4, NG=F 1). **14 are kept** (ES=F 2, NQ=F 2, ZN=F 4, YM=F 6). The kept population is far below the G1 SUBPOP gate (n >= 30), so every number is INSUFFICIENT_N by construction.

## Reclassification map

Every symbol present on a FUTURES-labelled row, with its proposed destination. "Rows" counts deduped closed picks.

| symbol | instrument | present (all statuses) | closed rows | destination | why (instrument + data observed) |
|---|---|---|---|---|---|
| GC=F | Gold | 9 | 6 | COMMODITY (excluded) | precious metal; already in the commodity report - 6 closed, all losses in multi_asset `vix_reversal`/`connors_rsi2` |
| SI=F | Silver | 10 | 4 | COMMODITY (excluded) | precious metal; 4 closed, all losses (multi_asset) |
| HG=F | Copper | 5 | 5 | COMMODITY (excluded) | industrial metal; 5 closed, 4 losses + 1 win (`futures_tsmom_winner`) |
| CL=F | Crude oil | 5 | 5 | COMMODITY (excluded) | energy; 5 closed (multi_asset + dashboard) |
| NG=F | Natural gas | 1 | 1 | COMMODITY (excluded) | energy; 1 closed scratch (EXPIRED, `exit == entry`) |
| ES=F | E-mini S&P 500 | 4 | 2 | EQUITY_INDEX | equity index; 2 closed (LOST -2.5, both copies of one trade) |
| NQ=F | E-mini Nasdaq-100 | 2 | 2 | EQUITY_INDEX | equity index; 2 closed (WON +4.0, both copies of one trade) |
| YM=F | E-mini Dow | 6 | 6 | EQUITY_INDEX (with a data caveat) | equity index by instrument, but `entry_price 0.1374` is not a Dow price - the 6 rows are EXPIRED scratches from `inverse_luxalgo_confluence` and carry no PnL information |
| ZN=F | 10-year T-Note | 7 | 4 | BOND | rate future; 4 closed, all losses (multi_asset `vix_reversal` x2, `extreme_oversold_bounce`; institutional `futures_mean_reversion`) |
| NKD=F | Nikkei 225 (dollar) | 2 | 0 | EQUITY_INDEX | equity index; both rows OPEN - excluded from metrics |
| ZB=F, ZF=F, ZT=F | Treasury futures | 0 | 0 | BOND | not present in the data |
| RTY=F | Russell 2000 | 0 | 0 | EQUITY_INDEX | not present in the data |
| 6E=F, 6J=F, DX=F | Currency futures | 0 | 0 | FOREX | not present in the data - FOREX is UNMEASURED |
| KC=F, ZW=F, ZC=F, PL=F, PA=F, HE=F, SB=F, ZS=F, ... | Other commodities | (not FUTURES-labelled) | - | COMMODITY | present in the ledgers but declared COMMODITY or class-less, so they never enter the FUTURES inventory; they are counted in the commodity report |

Map summary: of 35 deduped FUTURES-labelled closed rows, **21 -> COMMODITY**, **4 -> BOND** (ZN=F), **10 -> EQUITY_INDEX** (ES=F 2, NQ=F 2, YM=F 6), **0 -> FOREX**, **0 KEEP**. The kept reclassified population is therefore 14 rows across 3 destinations and 4 symbols, and the "FUTURES" class is **empty after reclassification** - there is no residual instrument that is genuinely a futures-only asset class.

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Protocol seed `20261203` gives [-0.777, +1.154]; the subtask seed `42` gives [-0.724, +1.147] - the seed changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all FUTURES residual (kept) | 14 | 0.143 | 1.260 | +0.118 | 0.000 | 3.151 | 0.040 | [-0.777, +1.154] | INSUFFICIENT_N |
| residual ex zero-PnL scratches | 7 | 0.286 | 1.260 | +0.236 | -0.375 | 3.151 | 0.082 | [-1.509, +2.143] | INSUFFICIENT_N |
| all FUTURES-labelled (kept + excluded) | 35 | 0.171 | 0.966 | -0.031 | -0.077 | 3.058 | 0.081 | [-0.923, +0.971] | INSUFFICIENT_N |
| -> COMMODITY (incl. excluded rows) | 21 | 0.190 | 0.893 | -0.131 | -0.748 | 3.125 | 0.077 | [-1.502, +1.376] | INSUFFICIENT_N |
| -> BOND (ZN=F) | 4 | 0.000 | 0.000 | -0.337 | -0.234 | UNMEASURED | 0.000 | [-0.682, -0.046] | INSUFFICIENT_N |
| -> EQUITY_INDEX | 10 | 0.200 | 1.600 | +0.300 | 0.000 | 1.600 | 0.057 | [-1.000, +1.750] | INSUFFICIENT_N |
| -> EQUITY_INDEX ex YM=F | 4 | 0.500 | 1.600 | +0.750 | +0.750 | 1.600 | 0.150 | [-2.500, +4.000] | INSUFFICIENT_N |
| -> FOREX | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| KEEP | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| dashboard | 9 | 0.111 | 1.600 | +0.167 | 0.000 | 1.600 | 0.020 | [-0.833, +1.333] | INSUFFICIENT_N |
| alpha_engine | 2 | 0.500 | 1.600 | +0.750 | +0.750 | 1.600 | 0.095 | [-2.500, +4.000] | INSUFFICIENT_N |
| multi_asset | 2 | 0.000 | 0.000 | -0.234 | -0.234 | UNMEASURED | 0.000 | [-0.375, -0.092] | INSUFFICIENT_N |
| institutional | 1 | 0.000 | 0.000 | -0.879 | -0.879 | UNMEASURED | 0.000 | UNMEASURED | INSUFFICIENT_N |
| kimi | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| ES=F | 2 | 0.000 | 0.000 | -2.500 | -2.500 | UNMEASURED | 0.000 | [-2.500, -2.500] | INSUFFICIENT_N |
| NQ=F | 2 | 1.000 | INF | +4.000 | +4.000 | UNMEASURED | 0.342 | [+4.000, +4.000] | INSUFFICIENT_N |
| YM=F | 6 | 0.000 | UNMEASURED | 0.000 | 0.000 | UNMEASURED | 0.000 | [0.000, 0.000] | INSUFFICIENT_N |
| ZN=F | 4 | 0.000 | 0.000 | -0.337 | -0.234 | UNMEASURED | 0.000 | [-0.682, -0.046] | INSUFFICIENT_N |
| `futures_tsmom_winner` | 4 | 0.500 | 1.600 | +0.750 | +0.750 | 1.600 | 0.150 | [-2.500, +4.000] | INSUFFICIENT_N |
| `inverse_luxalgo_confluence` | 6 | 0.000 | UNMEASURED | 0.000 | 0.000 | UNMEASURED | 0.000 | [0.000, 0.000] | INSUFFICIENT_N |
| `futures_mean_reversion` | 2 | 0.000 | 0.000 | -0.439 | -0.439 | UNMEASURED | 0.000 | [-0.879, 0.000] | INSUFFICIENT_N |
| `vix_reversal` | 1 | 0.000 | 0.000 | -0.375 | -0.375 | UNMEASURED | 0.000 | UNMEASURED | INSUFFICIENT_N |
| `extreme_oversold_bounce` | 1 | 0.000 | 0.000 | -0.092 | -0.092 | UNMEASURED | 0.000 | UNMEASURED | INSUFFICIENT_N |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/futures_scan.py`.

`top_symbol_pnl_share = 0.638` (ES=F, 5.0 of 7.83 total |PnL|; NQ=F 0.255, ZN=F 0.086, YM=F 0.000). Direction split: 4 long / 4 short among rows with a direction (6 rows have none). Score buckets: all 9 scored kept rows fall in `<50` (WR 0.111) - INSUFFICIENT_N for every other bucket.

### Per-strategy (n >= 30, 0 strategies qualify) - top 10 / bottom 10 by mean PnL

No strategy reaches G1 (n >= 30). The largest is `inverse_luxalgo_confluence` at n=6 (mean 0.000, six scratches), then `futures_tsmom_winner` at n=4 (mean +0.750). The full ranked list is in the helper's output; every entry is INSUFFICIENT_N. There is no top/bottom table to read because there is no population big enough to rank.

### DSR estimate

Deflated Sharpe over the 14 kept per-trade PnL values via [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (Bailey & Lopez de Prado 2014), run read-only:

- per-trade Sharpe +0.063, SR variance 0.0665, skew +1.106, excess kurtosis +0.947, n = 14
- number of distinct strategies tested `N = 10` (the multiplicity count over all 35 FUTURES-labelled rows)
- **DSR probability = 0.092** - the observed Sharpe is indistinguishable from what 10 trials of noise would produce. Not evidence of edge.

### Hypothesis verdicts

| hypothesis | cohort | comparison | verdict | why |
|---|---|---|---|---|
| H-U1: the class is real - after reclassification, a residual FUTURES population of n>=30 with positive expectancy exists | kept residual: n=14, WR 0.143, avg +0.118, PF 1.260, wilson_lo 0.040, boot [-0.777, +1.154] | ex scratches: n=7, avg +0.236, boot [-1.509, +2.143] | **INSUFFICIENT_N** | n=14 is below G1 (30) and the bootstrap CI straddles 0 twice. The point estimate is positive only because NQ=F's two copies of one +4.0 trade outweigh ES=F's two copies of one -2.5 trade; the median is 0.000 |
| H-U2: the historical PF 0.08 was a labelling artifact - report the PF of each destination | COMMODITY (incl. excluded) PF 0.893, n=21; BOND PF 0.000, n=4; EQUITY_INDEX PF 1.600, n=10 | all FUTURES-labelled PF 0.966, n=35 | **INSUFFICIENT_N** (the mix is confirmed, the PF 0.08 is not reproduced) | every destination is under n=30 except none; the mixed bag does split into a negative-ish commodity/bond group and a positive index group. **PF 0.08 is not reproducible from this data**: `tools/asset_class_edge_review.py:65` shows `0.08` is that tool's FUTURES *event threshold* (a 8% move over a 10-day window), not a profit factor, and the prior report's own row also carried a contradicting "PF 1.09, n=52 (insufficient)" - the two cannot both be a measurement of the same population |
| H-U3: equity-index futures track equity - ES=F/NQ=F mean PnL should agree in sign with the equity class mean | EQUITY_INDEX n=10, avg +0.300; ES=F+NQ=F n=4, avg +0.750 | equity class mean **+0.758** (n=3307, from `updates/2026-12-03-extensive-scan-equity.md`) | **INSUFFICIENT_N (sign AGREE)** | both means are positive, so the sign agrees, but n=4/10 is far below G1 and this is **not a beta-adjusted test** - the equity mean is driven by a 1,524-row S&P-500 backtest over a rising market, while the futures rows are 2 duplicated trades |

## Passing sub-populations

- none - no population has a gate verdict starting `PASS`. Every FUTURES-labelled population is under n=30, so INSUFFICIENT_N is the only possible verdict.

## Weak/falsified populations

- all FUTURES residual - n=14 - WR 0.143 - PF 1.260 but mean +0.118 with a CI straddling 0 and median 0.000: the positive PF comes from two NQ=F rows that are one trade - [SRC: pooled]
- BOND (ZN=F) - n=4 - WR 0.000 - 4 losses out of 4, avg -0.337, CI [-0.682, -0.046] entirely below 0 - [SRC: multi_asset + institutional]
- YM=F - n=6 - WR 0.000 - six EXPIRED scratches with `entry_price 0.1374` (not a Dow price); the rows carry no usable PnL - [SRC: dashboard]
- ES=F - n=2 - WR 0.000 - avg -2.500, the largest single-symbol share of |PnL| (0.638) - [SRC: dashboard + alpha_engine]
- Prior claim "FUTURES PF 0.08, WR 5.9%, n=18, dead as a class" - **not reproduced**: the `0.08` is an event threshold in `tools/asset_class_edge_review.py`, and this scan measures PF 0.966 on n=35 labelled rows (PF 1.260 on the 14-row residual) - [SRC: pooled]

## Suggested variations with pre-registered tests

One variant per near-passing sub-population. Nothing here was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| **V-U1 Vol-targeted TSMOM on ES=F / NQ=F** (near-passing: EQUITY_INDEX avg +0.300, PF 1.600, ex-YM avg +0.750) | time-series momentum on equity-index futures is the documented premium and the current 2-row result is one trade, not an edge | 1/3/12-month vol-scaled TSMOM ensemble on ES=F and NQ=F, daily bars, monthly rebalance, no fixed TP/SL, forward paper 90 days | n>=30 per symbol AND wilson_lo>0.50 AND boot_lo>0; if both symbols are pooled, require the gate at the Bonferroni-adjusted alpha for 2 tests |
| **V-U2 Bond-futures carry + roll** (near-passing in the wrong direction: BOND n=4, all losses, but ZN=F is the only rate future with real PnL) | the ZN=F losses are the wrong signal (mean-reversion into a trend), while carry/roll-down is the actual rate-futures premium | long/short ZN=F by 3-month carry sign, weekly rebalance, vol-targeted, no fixed TP/SL, forward paper 90 days | n>=30 AND wilson_lo>0.50 AND boot_lo>0 |
| **V-U3 Data repair before any futures claim** (blocks both above) | the YM=F price corruption and the duplicated ES=F/NQ=F rows are what makes this class unmeasurable | rebuild the FUTURES inventory from a dedupe key that includes the price fields, and drop rows whose |entry| is outside the instrument's plausible range | a re-run of this report where 0 rows are flagged for price corruption and no symbol has 2 copies of one trade |

Multiple comparisons: 3 hypotheses + 4 symbols + 5 strategies were inspected, and 10 distinct strategies feed the DSR. Every number above is exploratory; none clears a gate.

Least survivable number: **the residual FUTURES mean +0.118% (n=14, boot CI [-0.777, +1.154], median 0.000)** - it is the number that survives every cut: it stays positive but straddles zero with the scratches removed (+0.236), collapses to -0.031 if the excluded commodity rows are added back, and the DSR (0.092 over 10 trials) says the class Sharpe is indistinguishable from noise. The only robust statement is **n=14 with a coin-flip win rate (wilson_lo 0.040)** - there is no futures edge to kill or to promote on this ledger.

## Open questions

- **No intrabar-true population exists for futures.** No FUTURES pick carries a resolver field and `reports/forward_observations.jsonl` has no `=F` rows, so every number here is ledger-derived. Settling it needs a bar-based re-resolution against real ES/NQ/ZN/YM bars.
- **n=14 is the whole class.** Any symbol-level claim is 1-6 rows, and the ES=F/NQ=F rows are two copies of one trade each (dashboard + alpha_engine), so the effective sample is closer to 5 independent trades.
- **YM=F is corrupted data.** Six rows with `entry_price 0.1374` and `exit 0` from `inverse_luxalgo_confluence`. Their true outcome is unmeasurable; they were kept as scratches rather than deleted so the count stays honest.
- **FOREX futures are absent.** 6E=F, 6J=F and DX=F do not appear on any FUTURES-labelled row, so the FUTURES -> FOREX destination is UNMEASURED rather than empty.
- **PF 0.08 has no traceable measurement.** It appears as an event threshold in `tools/asset_class_edge_review.py:65` and as a summary cell in `updates/2026-12-03-asset-class-ml-performance-report.md` (whose own row also says "PF 1.09, n=52 (insufficient)"). Which population either number came from is UNMEASURED.
- **Units:** 9 of the 14 kept rows are already percent and 5 are fractions converted with a per-row witness; a row stored as a fraction but read as percent would understate it 100x. No row was quarantined, but any consumer reading `pnl_pct` from alpha_engine or multi_asset directly must apply the same per-row check.
- **Costs:** the ledger PnL is gross. Futures carry commissions, exchange fees and roll slippage; none of the numbers here is net of them.
