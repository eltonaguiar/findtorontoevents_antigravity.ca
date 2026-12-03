# Extensive scan - BOND - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/bond_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar: no BOND pick carries a resolver/intrabar field and `reports/forward_observations.jsonl` (432 rows) contains no bond symbol, so an intrabar-true BOND population does not exist here (see Open questions).

Units: every source is converted to **percent** PnL before pooling, row by row (never per file). `dashboard_data.json` is already percent. `alpha_engine/data/closed_picks.json`, `multi_asset/data/multi_asset_closed.json` and `multi_asset/data/institutional_closed.json` store fractions on these rows and were multiplied by 100 when the direction-aware `(exit-entry)/entry*100` recompute (or the `realized_pnl_pct` sibling when `exit_price` is missing) was exactly 100x the stored value. Verified examples: `ZN=F pnl_pct -0.003754` vs `realized_pnl_pct -0.3754`; `TLT pnl_pct 0.02` vs recompute `+2.0%` (80.22 -> 81.8244). Of the 49 kept rows, 3 were converted (2 alpha_engine TLT + 1 institutional ZN=F), 46 were already percent; 0 rows were quarantined (the |PnL| <= 100% and exit/entry in [0.5, 2.0] guards are active).

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, **40 BOND** (TLT 33, HYG 4, SHY 2, ZN=F 1) - `generated_at` 2026-11-22T04:00:19Z [SRC: dashboard]. Only the pick subtrees are read: `picks.recent_closed` 3,500 rows + `picks.active_raw` 4,287 + `picks.active` 13 = 7,800 rows, of which **76 are BOND** (40 closed, 36 open). The same file carries aggregate blocks that mention TLT/HYG - `systems/*/strategies/*/top_symbols`, `consensus.consensus_picks`, `cross_system_permutations.permutations[].closed_picks`, `pcg5_shadow_summary.gate_results`, `system_clean_metrics.multi_asset_scanner.top_symbols`, `summary.big_mover_monitor_3pct` - these are **not picks** and are excluded (walking them would double count and mix marks with outcomes).
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, **2 BOND** (TLT, `bond_duration_rotation`, `bond_tips_breakeven`) - mtime 2026-11-20 [SRC: alpha_engine]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, **6 BOND-ish** (ZN=F 5 declared FUTURES -> BOND, TLT 1 declared ETF) - mtime 2026-11-19 [SRC: multi_asset]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, **1 BOND-ish** (ZN=F declared FUTURES -> BOND) - mtime 2026-11-19 [SRC: institutional]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, **0 BOND** (1,644 crypto + 745 forex only) - UNMEASURED [SRC: kimi]
- Reclassified from the FUTURES subtask: the ZN=F rows (`updates/2026-12-03-extensive-scan-futures.md` reclassification map row `ZN=F -> BOND`, 4 closed kept) are **included here** - dashboard 1 (EXPIRED scratch), multi_asset 2, institutional 1. The other 4 ZN=F rows the futures report counted in its `-> BOND (ZN=F)` row were the multi_asset duplicates removed below.

Ledger defects handled:

- **Duplicates:** the protocol key `(symbol, direction, timestamp, source_system)` removes **4** rows - all multi_asset ZN=F `vix_reversal` re-resolutions sharing `timestamp 2026-03-11T04:26:08` and `source_system multi_asset_scanner` -, plus 1 TLT row (multi_asset `ema_stack_momentum`, identical key to the dashboard copy). First row wins. Every count below is deduped. The 4 ZN=F re-resolutions are the same trade recorded with 4 slightly different PnLs (-0.3754, -0.3615, -0.3754, -0.3615); keeping them undeduped would have inflated the rate-future losses 3x.
- **Missing timestamps:** both alpha_engine TLT rows carry no timestamp/entry_time field. They dedupe to key `NO_TS` but stay distinct because their `source_system` differs (`bond_duration_rotation` vs `bond_tips_breakeven`). They are also two copies of ONE trade: identical `entry_price 80.22` / `exit_price 81.8244` / `pnl +2.0`, and the dashboard holds the same trade under `alpha_engine / bond_tips_breakeven`. The dashboard copy shares the key so it deduped; the `bond_duration_rotation` copy did not and is still counted. The effective independent-sample count is therefore ~1 lower than n.
- **Zero-PnL scratch:** 1 of the 45 kept rows has `pnl == 0` - the ZN=F EXPIRED row (`exit == entry == 111.015625`, SHORT). Neither a win nor a loss.
- **Status/PnL contradictions:** 0 rows where a `WON`/`TP_HIT` status carries a negative PnL, but **1** row carries a `LOST` status with a positive PnL: `TLT ema_stack_momentum` (multi_asset_scanner), status `LOST`, `pnl_pct +0.131`. The PnL is used as recorded (the protocol measures PnL, and the status mark is the contradictory field), but that row's outcome label is unreliable.
- **Price-feed guards:** none triggered. The ZN=F rows carry real T-note prices (~111-112).

**Population:** 49 BOND-labelled closed picks with numeric PnL; **4 removed as duplicates** -> **45 kept** (TLT 35, HYG 4, SHY 2, ZN=F 4). 36 further BOND rows are open/unknown and excluded (all dashboard: TLT 17, IEF 8, SHY 4, TIP 2, JNK 1, GOVT 1, AGG 1, BND 1, TLH 1). Overlap with other reports: TLT is counted as ETF in the ETF report (TLT n=35 there), and the ZN=F rows are the ones the futures report reclassified here - this report does not add to the ETF count, it re-labels a subset of it.

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Protocol seed `20261203` gives [-0.235, +0.341]; the subtask seed `42` gives [-0.256, +0.356] - the seed changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all BOND (pooled) | 45 | 0.444 | 1.094 | +0.040 | -0.092 | 1.313 | 0.309 | [-0.235, +0.341] | NO_EDGE_EVIDENCE |
| bond ETFs only (ex ZN=F) | 41 | 0.488 | 1.178 | +0.076 | -0.092 | 1.308 | 0.343 | [-0.229, +0.390] | NO_EDGE_EVIDENCE |
| TLT | 35 | 0.486 | 1.227 | +0.101 | -0.092 | 1.299 | 0.330 | [-0.248, +0.465] | NO_EDGE_EVIDENCE |
| treasury_duration family (TLT+IEF+SHY...) | 37 | 0.514 | 1.279 | +0.118 | +0.131 | 1.212 | 0.359 | [-0.220, +0.466] | NO_EDGE_EVIDENCE |
| high_yield_credit (HYG) | 4 | 0.250 | 0.381 | -0.305 | -0.392 | 1.143 | 0.046 | [-0.987, +0.463] | INSUFFICIENT_N |
| rate_future (ZN=F) | 4 | 0.000 | 0.000 | -0.337 | -0.234 | UNMEASURED | 0.000 | [-0.682, -0.046] | INSUFFICIENT_N |
| SHY | 2 | 1.000 | INF | +0.410 | +0.410 | UNMEASURED | 0.342 | [+0.280, +0.540] | INSUFFICIENT_N |
| ex alpha_engine NO_TS rows | 43 | 0.419 | 0.883 | -0.051 | -0.203 | 1.119 | 0.284 | [-0.326, +0.226] | NO_EDGE_EVIDENCE |
| dashboard | 40 | 0.450 | 0.951 | -0.022 | -0.147 | 1.109 | 0.307 | [-0.314, +0.269] | NO_EDGE_EVIDENCE |
| alpha_engine | 2 | 1.000 | INF | +2.000 | +2.000 | UNMEASURED | 0.342 | [+2.000, +2.000] | INSUFFICIENT_N |
| multi_asset | 2 | 0.000 | 0.000 | -0.234 | -0.234 | UNMEASURED | 0.000 | [-0.375, -0.092] | INSUFFICIENT_N |
| institutional | 1 | 0.000 | 0.000 | -0.879 | -0.879 | UNMEASURED | 0.000 | UNMEASURED | INSUFFICIENT_N |
| kimi | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/bond_scan.py`.

`top_symbol_pnl_share = 0.877` (TLT: 34.7 of 39.6 total |PnL|; HYG 0.069, ZN=F 0.034, SHY 0.021). Direction split: **44 long / 1 short** among rows with a direction - the BOND population is a one-way long-duration bet, so it cannot distinguish a duration edge from a beta to falling yields. Score buckets (pooled): `<50` n=37 WR 0.432, `50-65` n=3 WR 0.667, `65-80` n=0, `>=80` n=0 - only the `<50` bucket is large enough to look at and it is below a coin flip.

### Per-strategy (n >= 30, 0 strategies qualify) - top / bottom by mean PnL

No strategy reaches G1 (n >= 30). Largest: `rsi-divergence-scout` n=7 (WR 0.286, avg -0.298), then `adx-trend-scout` n=5 (+0.042), `rs-breakout-scout` n=5 (+0.042), `betting-against-beta` n=5 (-0.387). The `bond_*` strategies the emitters actually run are n=1-2 each (`bond_tips_breakeven` n=2, `bond_duration_rotation` n=1, `bond_yield_momentum` n=1). Every entry is INSUFFICIENT_N.

### DSR estimate

Deflated Sharpe over the 45 kept per-trade PnL values via [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (Bailey & Lopez de Prado 2014), run read-only:

- per-trade Sharpe **+0.039** (mean PnL / stdev PnL), SR variance 0.0218, skew +0.452, excess kurtosis -1.187, n = 45
- number of distinct strategies tested `N = 18` (multiplicity count over all 49 BOND-labelled closed rows)
- **DSR probability = 0.056** - the observed Sharpe is indistinguishable from what 18 trials of noise would produce. Not evidence of edge.

### Hypothesis verdicts

| hypothesis | cohort | comparison | verdict | why |
|---|---|---|---|---|
| H-B1: the historical n=8 / PF 25.9 is meaningless - measure current n and state whether n>=100 (class) / n>=30 (sub-population) is reached | all BOND n=45, PF 1.094; TLT n=35, rate_future n=4 | prior claim n=8, PF 25.9 (`updates/2026-04-14-strategy-consistency-audit.md`; also `updates/2026-12-03-asset-class-ml-performance-report.md` row BOND 25.9) | **INSUFFICIENT_N** | n=45 < 100, so no class claim; the largest sub-population TLT n=35 clears 30. The prior PF 25.9 is **not reproduced** (current pooled PF 1.094): it came from `futures_momentum` on n=8 with one +5% trade, and the same audit trail already shows contradicting figures (PF 51.85 n=7, PF 0.66 n=11 in `reports/pr_reviews/pr938_synthesis_2026-05-12.md`). PF 25.9/51.85 are small-n artifacts of a no-loss denominator |
| H-B2: edge exists | pooled n=45, WR 0.444, wilson_lo 0.309, boot [-0.235, +0.341] | gates G1 n>=30 (PASS), G3 wilson_lo>0.50 (FAIL), G4 boot_lo>0 (FAIL) | **FAIL** | G1 passes, **G3 fails** (0.309 <= 0.5) and G4 fails (CI straddles 0). Median PnL is negative (-0.092) while the mean is positive - the positive mean is carried by a few large TLT winners |
| H-B3: bond picks are rate-beta in disguise | bond mean +0.040 (n=45) | equity class mean **+0.758** (n=3307, from `updates/2026-12-03-extensive-scan-equity.md`) | **INSUFFICIENT_N (sign INCONSISTENT with risk-off)** | both means are positive, i.e. the bond population did **not** move opposite to equity in this sample, which a risk-off/duration-hedge story would predict. But this is **NOT a correlation test**: no paired dates were aligned, no benchmark returns were joined to holding windows, and the equity mean is driven by a 1,524-row S&P-500 backtest over a rising market while the bond rows are 45 ledger picks over 2026-02..2026-11. The observation is only that the two means share a sign |

## Passing sub-populations

- none - no population has a gate verdict starting `PASS`. TLT (n=35) and the pooled class (n=45) are large enough to be tested but fail the coin-flip and expectancy gates; everything else is under n=30.

## Weak/falsified populations

- all BOND - n=45 - WR 0.444 - mean +0.040 but median -0.092 and boot CI straddling 0; PF 1.094 is a coin-flip-ish book, not a 25.9 edge - [SRC: pooled]
- TLT - n=35 - WR 0.486 - wilson_lo 0.330; the whole book is long duration (44 long / 1 short), so it is untestable against a short side - [SRC: dashboard]
- ZN=F (rate future) - n=4 - WR 0.000 - 3 losses + 1 scratch, avg -0.337, CI [-0.682, -0.046] entirely below 0 - [SRC: multi_asset + institutional + dashboard]
- HYG - n=4 - WR 0.250 - 3 losses of 4, avg -0.305: high-yield credit is the only bond family with a losing record - [SRC: dashboard]
- `betting-against-beta` - n=5 - WR 0.400 - avg -0.387, the worst strategy with n>=5 - [SRC: dashboard]
- `rsi-divergence-scout` - n=7 - WR 0.286 - avg -0.298, the largest strategy and it loses - [SRC: dashboard]
- Prior claim "BOND PF 25.9, WR 57%, n=8" - **not reproduced**: current pooled PF 1.094 on n=45; the 25.9 was one +5% trade on 8 picks - [SRC: pooled]

## Emitter expansion plan (main deliverable - data is thin)

Both named workflows exist and are active: [`etf-bond-scanner.yml`](.github/workflows/etf-bond-scanner.yml) (bond-scan job, weekdays `29 14 * * 1-5`, universe `alpha_engine/config.BOND_SYMBOLS` = 14 bond ETFs, 7 strategies in `bond-agent.yml`) and [`bond-agent.yml`](.github/workflows/bond-agent.yml) (weekdays `1 14 * * 1-5`, same universe + ZN=F/ZB=F reference tickers). A third emitter, `alpha-engine-bond.yml.disabled`, is disabled since 2026-05-31 as redundant. Observed output today: `alpha_engine/data/active_picks_bond.json` 4 open picks (SHY x3, JNK), `non_crypto_agent/data/bond_picks.json` 3 open picks (HYG, JNK, SHY) - **zero BOND closures from these strategies appear in any ledger**. `data_providers/` has no bond source at all (crypto only). `reports/cross_class_returns/BOND.json` is a TLT backtest-return series (instrument TLT, cost_bp 4.97), not picks.

n estimates are projections (symbols x strategies x emission probability x sessions), not measurements. 250 sessions ~ 1 trading year.

| action | what it adds | n estimate | code/workflow change needed | evidence gate it must pass |
|---|---|---|---|---|
| **A1. Route the existing emitters' picks into the closed ledger** (cheapest, highest yield) | closures for the 7 `bond_*` strategies already emitting on 14 ETFs - today none are closed anywhere | ~7 strategies x 14 symbols x 0.15 emission/scan x 250 = **~350-400 closed/yr** | ensure the outcome resolver closes BOND picks from `active_picks_bond.json` / `bond_picks.json` and the closures reach `dashboard_data.json`; the `bond_scanner` registry entry exists, the closure path is unverified | n>=30 per strategy, wilson_lo>0.5, boot_lo>0 |
| **A2. Rate futures ZN=F / ZB=F / ZF=F from the futures workflow** | ZN=F is already fetched for yield-curve signals; only 4 closed rows exist | 4 contracts x 2 strategies x 0.25 x 250 = **~125-150 closed/yr** | add the four Treasury contracts to the futures scanner strategy list; tag `asset_class=BOND` on emission; keep the fraction->percent unit check | n>=30, wilson_lo>0.5, boot_lo>0 |
| **A3. Re-label bond-ETF rows from the ETF/equity pipelines** | TLT n=35 already exists labelled ETF (35 in the ETF report); HYG/SHY/IEF small | **~50 closed immediately**, but **not additive** - it moves rows between reports, not new outcomes | classify bond ETFs as BOND at emission (dashboard already labels TLT BOND; multi_asset labels it ETF) | n>=30 per symbol, wilson_lo>0.5, boot_lo>0; report the ETF overlap explicitly |
| A4. Wire a bond data provider into `data_providers/` | no new picks by itself; removes the FRED-timeout failure mode (`SKIP_FRED` toggling) that can empty the emitters | 0 direct | add `data_providers/bond_data.py` wrapping `alpha_engine/bond_data_fred.py` with caching | 4 weeks with 0 skipped emitter runs |
| A5. Backfill before any new strategy | the existing history is the ceiling (35 TLT, 4 HYG, 2 SHY, 4 ZN=F) | 0 - a measurement, not an action | none | n/a |

Multiple comparisons: 3 hypotheses + 4 symbols + 3 families + 18 strategies + 4 score slices were inspected and 18 distinct strategies feed the DSR. Every number above is exploratory; none clears a gate.

## Suggested variations with pre-registered tests

One variant per plausible direction. Nothing here was implemented or run. `k = 3` variants, so a pass must clear the gates at Bonferroni-adjusted strictness (alpha 0.05/3) or be labelled exploratory.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| **V-B1 TLT trend-following with vol targeting** (direction: duration momentum - the only sub-population with n>=30) | TLT's ledger mean +0.101 is noise from long-only exposure, while a vol-scaled trend rule captures the duration premium without the drawdown | 12-month TSMOM on TLT, vol-target 10% annualised, daily bars, weekly rebalance, no fixed TP/SL, forward paper 90 days | n>=30 AND wilson_lo>0.50 AND boot_lo>0 after 2x costs; report the long-only TLT baseline (n=35, WR 0.486) side by side |
| **V-B2 bond-equity risk-parity overlay** (direction: the H-B3 rate-beta story) | if bond PnL is rate-beta in disguise, a risk-parity blend of TLT and SPY should have a higher Sharpe than either leg alone | daily paper rebalance TLT/SPY at inverse-vol weights, 60-day lookback, forward paper 90 days | blended Sharpe > max(TLT Sharpe, SPY Sharpe) over the same window AND n>=30 rebalances AND boot_lo>0 on the blend |
| **V-B3 carry on rate futures** (direction: the only short-side / rate-future exposure) | the ZN=F losses (n=4, all losses) are the wrong signal (mean reversion into a trend), while carry/roll-down is the actual rate-futures premium | long/short ZN=F and ZF=F by 3-month carry sign, weekly rebalance, vol-targeted, forward paper 90 days | n>=30 AND wilson_lo>0.50 AND boot_lo>0; must also beat the -0.337 avg of the current ZN=F rows |

## Open questions

- **No intrabar-true population exists for BOND.** No BOND pick carries a resolver field and `reports/forward_observations.jsonl` has no bond rows, so every number here is ledger-derived. Settling it needs a bar-based re-resolution against real TLT/IEF/HYG/ZN=F bars.
- **The book is one-sided.** 44 long / 1 short: the sample cannot separate a duration edge from simply being long bonds in a period when yields fell. A short-side population (inverse ETFs TBT/TMV or short rate futures) is needed and is essentially absent (TBT/TMV n=0).
- **Independent-sample count is below n.** The 2 alpha_engine TLT rows are copies of one trade (identical prices) and one of them is also the dashboard `bond_tips_breakeven` row; the 4 ZN=F vix_reversal rows were 4 recordings of one trade. Effective independent trades are closer to ~41 than 45.
- **TLT is double-labelled across reports.** The ETF report counts TLT n=35 as ETF; this report counts the same rows as BOND. Both are honest under their own membership rule but the two must never be summed.
- **One row's status contradicts its PnL** (`TLT ema_stack_momentum`: status LOST, pnl +0.131) and the alpha_engine TLT rows have no timestamp. A ledger repair would change the counts by at most 2 rows.
- **No bond data provider.** `data_providers/` has only `crypto_data.py`; bond prices come from yfinance inside the workflows and macro from FRED (`bond_data_fred.py`). FRED timeouts have emptied the emitters before (`SKIP_FRED` toggles in the workflows).
- **Costs:** the ledger PnL is gross. Bond ETFs carry spreads and commissions, rate futures carry roll slippage; none of the numbers here is net of them.

Least survivable number: **the pooled BOND mean +0.040% (n=45, boot CI [-0.235, +0.341], median -0.092)** - it survives every cut: it stays positive but straddles zero, flips negative when the two duplicated alpha_engine TLT rows are removed (-0.051, n=43), is already negative on the dashboard-only ledger (-0.022, n=40), and the DSR (0.056 over 18 trials) says the class Sharpe is indistinguishable from noise. The only robust statements are **n=45 with a coin-flip win rate (wilson_lo 0.309)** and **44 long / 1 short** - there is no bond edge to kill or to promote on this ledger, and the prior PF 25.9 is not reproduced.
