# Extensive scan - ETF - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/etf_scan.py`. No scanner, trainer, bot, server or market-data download was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar (see Open questions).

Units: every source is converted to **percent** PnL before pooling. `dashboard_data.json` `pnl_pct` is already percent; `alpha_engine` `pnl_pct` is a fraction (x100); `multi_asset` and `institutional` `pnl_pct` are fractions (x100) while their `realized_pnl_pct` is already percent. The conversion was checked direction-aware against entry/exit prices wherever both exist: 645 of 645 comparable rows agree (the one dashboard exception is a stale auto-expired `XBI` row with `exit_price` 0.0 and PnL 0.0, kept as recorded).

ETF membership: a row is ETF when its `asset_class` is `ETF` or its symbol is a recognised ETF ticker (scope list `SPY, QQQ, IWM, XLF, GLD, TLT, XLE, ARKK, EEM, VTI` plus sector/leveraged ETFs that actually appear: `XLK, XLV, XLP, XLY, XLI, XBI, SLV, SOXX, SMH, TQQQ, DIA, EFA, JETS`). Rows whose `asset_class` is EQUITY are excluded first - they belong to the equity subtask even when the ticker is an ETF (mirror of the 9 ETF-labelled rows the equity report dropped).

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 12,021 collected closed rows, 964 EQUITY excluded, 800 ETF-ish (588 `ETF`, 33 `TLT` labelled `BOND`, 1 `QQQ` labelled `EQUITY`), 170 open excluded -> **630 kept**; `generated_at` 2026-11-22T04:00:19Z, file mtime 2026-11-22 [SRC: dashboard]
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, 8 EQUITY excluded, 14 ETF-ish (`SPY` 6, `EFA` 2, `TLT` 2, `QQQ`/`XLE`/`GLD`/`EEM` 1 each) -> **14 kept** - mtime 2026-11-20 [SRC: alpha_engine]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, 33 EQUITY excluded, 12 ETF (`XLF` 4, `GLD` 4, `XLK` 3, `TLT` 1) -> **12 kept before dedupe** - mtime 2026-11-19 [SRC: multi_asset]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, 5 EQUITY excluded, 8 ETF (`SPY` 2, `QQQ`/`XLF`/`XLV`/`XLP`/`XLY`/`XLE` 1 each) -> **8 kept before dedupe** - mtime 2026-11-19 [SRC: institutional]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, **zero ETF rows** (crypto/forex only) - **UNMEASURED** - mtime 2026-11-20 [SRC: kimi]

Deduplication key: `(symbol, direction, timestamp, source_system)`. 14 rows were removed: 9 multi_asset re-resolutions (XLF x3, GLD x3, XLK x2), 3 dashboard duplicates from `multi_asset_institutional` (XLE, SPY, XLY), 1 institutional exact dupe (SPY) and 1 alpha_engine dupe (`SPY`, empty timestamp). Disclosed: the alpha_engine dupe is only caught because the key ignores empty timestamps, and the multi_asset removals are re-resolutions of the same entry with different PnL - if the latest resolution is the truth, those values change (the pooled numbers barely move at n=650).

**Pooled population: n = 650 closed ETF picks with numeric PnL, 22 distinct symbols, 51 distinct strategies.** Closed-at span 2026-02-26 -> 2026-11-21. Status: 355 LOST, 277 WON, 10 CLOSED, 6 EXPIRED, 2 FLAT.

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples, fixed seed. The protocol seed `20261203` is used for the CI column; the subtask seed `42` is reported here too and changes nothing material: pooled [-0.168, +0.276] (seed 42) vs [-0.168, +0.271] (protocol seed).

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all ETF (pooled) | 650 | 0.429 | 1.044 | +0.049 | -0.688 | 1.366 | 0.392 | [-0.168, +0.271] | NO_EDGE_EVIDENCE |
| dashboard (live ledger) | 627 | 0.432 | 1.036 | +0.040 | -0.730 | 1.338 | 0.394 | [-0.177, +0.263] | NO_EDGE_EVIDENCE |
| alpha_engine | 13 | 0.462 | 3.168 | +1.789 | -0.024 | 3.696 | 0.232 | [-0.447, +4.252] | INSUFFICIENT_N |
| multi_asset | 3 | 0.333 | 0.016 | -0.574 | -0.573 | 0.033 | 0.061 | [-1.180, +0.033] | INSUFFICIENT_N |
| institutional | 7 | 0.143 | 0.230 | -2.107 | -3.380 | 1.378 | 0.026 | [-3.977, +0.311] | INSUFFICIENT_N |
| pooled ex dashboard | 23 | 0.348 | 1.215 | +0.295 | -0.361 | 2.277 | 0.188 | [-1.370, +2.056] | INSUFFICIENT_N |
| dashboard / kimi_riseoftheclaw | 598 | 0.435 | 0.997 | -0.004 | -0.806 | 1.296 | 0.396 | [-0.221, +0.207] | NO_EDGE_EVIDENCE |
| pooled ex kimi_riseoftheclaw | 52 | 0.365 | 1.625 | +0.661 | -0.017 | 2.309 | 0.248 | [-0.357, +1.832] | NO_EDGE_EVIDENCE |
| LONG | 646 | 0.432 | 1.050 | +0.056 | -0.688 | 1.366 | 0.394 | [-0.174, +0.286] | NO_EDGE_EVIDENCE |
| SHORT | 4 | 0.000 | - | -0.975 | -0.975 | UNMEASURED | 0.000 | [-1.950, +0.000] | INSUFFICIENT_N |
| SPY | 91 | 0.374 | 0.866 | -0.094 | - | - | 0.281 | - | NO_EDGE_EVIDENCE |
| QQQ | 81 | 0.481 | 1.134 | +0.121 | - | - | 0.376 | - | NO_EDGE_EVIDENCE |
| XLK | 66 | 0.455 | 1.062 | +0.075 | - | - | 0.340 | - | NO_EDGE_EVIDENCE |
| IWM | 65 | 0.354 | 0.576 | -0.426 | - | - | 0.249 | - | NO_EDGE_EVIDENCE |
| XLE | 63 | 0.508 | 1.354 | +0.409 | - | - | 0.388 | - | NO_EDGE_EVIDENCE |
| GLD | 52 | 0.423 | 1.297 | +0.351 | - | - | 0.299 | - | NO_EDGE_EVIDENCE |
| XLF | 52 | 0.462 | 1.259 | +0.163 | - | - | 0.333 | - | NO_EDGE_EVIDENCE |
| SOXX | 37 | 0.459 | 1.185 | +0.364 | - | - | 0.310 | - | NO_EDGE_EVIDENCE |
| TLT | 35 | 0.486 | 1.227 | +0.101 | - | - | 0.330 | - | NO_EDGE_EVIDENCE |
| rs-breakout-scout | 85 | 0.553 | 1.636 | +0.592 | +1.109 | 1.323 | 0.447 | [+0.002, +1.178] | PASS(+expectancy) |
| adx-trend-scout | 49 | 0.531 | 1.633 | +0.351 | +0.589 | 1.445 | 0.394 | [-0.071, +0.800] | NO_EDGE_EVIDENCE |
| momentum-factor | 34 | 0.500 | 1.040 | +0.040 | - | - | 0.341 | [-0.739, +0.804] | NO_EDGE_EVIDENCE |
| intermarket-flow-scout | 106 | 0.462 | 1.029 | +0.033 | - | - | 0.370 | [-0.464, +0.533] | NO_EDGE_EVIDENCE |
| rsi-divergence-scout | 57 | 0.386 | 0.898 | -0.156 | - | - | 0.271 | [-1.044, +0.713] | NO_EDGE_EVIDENCE |
| quality-minus-junk | 42 | 0.333 | 0.838 | -0.180 | - | - | 0.210 | [-0.890, +0.560] | NO_EDGE_EVIDENCE |
| dashboard score <50 | 557 | 0.418 | - | -0.092 | - | - | 0.378 | - | NO_EDGE_EVIDENCE |
| dashboard score 50-65 | 61 | 0.574 | 1.820 | +0.882 | +1.240 | 1.352 | 0.449 | [-0.005, +1.829] | NO_EDGE_EVIDENCE |
| dashboard score 65-80 | 3 | 1.000 | INF | +7.579 | - | UNMEASURED | 0.438 | - | INSUFFICIENT_N |
| dashboard score >=80 | 0 | - | - | - | - | - | - | - | INSUFFICIENT_N |
| trust >=5 | 198 | 0.515 | 1.460 | +0.474 | +0.296 | 1.374 | 0.446 | [+0.042, +0.920] | PASS(+expectancy) |
| trust 3-4 | 257 | 0.447 | 1.017 | +0.016 | -0.535 | 1.256 | 0.388 | [-0.245, +0.305] | NO_EDGE_EVIDENCE |
| trust <3 | 166 | 0.325 | 0.709 | -0.438 | -1.236 | 1.472 | 0.259 | [-0.903, +0.062] | NO_EDGE_EVIDENCE |
| ex top symbol (XLE) | 587 | 0.421 | 1.010 | +0.011 | -0.753 | 1.369 | 0.381 | [-0.211, +0.240] | NO_EDGE_EVIDENCE |
| ex top strategy (intermarket-flow-scout) | 544 | 0.423 | 1.047 | +0.053 | -0.677 | 1.402 | 0.382 | [-0.188, +0.288] | NO_EDGE_EVIDENCE |
| ex rs-breakout-scout | 565 | 0.411 | 0.972 | -0.032 | -0.809 | 1.370 | 0.371 | [-0.274, +0.206] | NO_EDGE_EVIDENCE |
| ex top 1% of picks (6) | 644 | - | - | -0.053 | - | - | - | - | NO_EDGE_EVIDENCE |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/etf_scan.py`.

Notes on the table:
- The per-symbol and per-strategy rows list only populations with n >= 30 (9 symbols, 6 strategies); the other 13 symbols and 45 strategies are INSUFFICIENT_N under G1 and are not printed with metrics.
- `wilson_hi` for the pooled population is **0.468** - the upper bound is also below 0.50.
- 6 picks are scratches (pnl == 0), not wins.

### DSR estimate

Deflated Sharpe over the per-trade PnL series via [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (Bailey & Lopez de Prado 2014), run read-only; `N` = distinct strategies in the population.

| population | Sharpe | SR variance | skew | excess kurtosis | n | N trials | DSR |
|---|---|---|---|---|---|---|---|
| pooled | +0.0170 | 0.001520 | +0.702 | +1.707 | 650 | 51 | 0.032 |
| dashboard | +0.0142 | 0.001580 | +0.672 | +1.803 | 627 | 45 | 0.030 |
| kimi_riseoftheclaw | -0.0014 | 0.001673 | +0.514 | +1.323 | 598 | 29 | 0.018 |
| ex kimi_riseoftheclaw | +0.1614 | 0.015915 | +1.104 | +0.893 | 52 | 22 | 0.254 |
| rs-breakout-scout | +0.2084 | - | - | - | 85 | 51 | 0.322 |
| adx-trend-scout | +0.2189 | - | - | - | 49 | 51 | 0.232 |
| trust >=5 (dashboard) | +0.1494 | - | - | - | 198 | 45 | 0.460 |
| dashboard score 50-65 | +0.2399 | - | - | - | 61 | 45 | 0.360 |
| symbols n>=30 pooled | +0.0348 | - | - | - | 542 | 51 | 0.072 |

Every DSR is far below the 0.95 threshold: no ETF slice's Sharpe is distinguishable from what 22-51 trials of noise would produce.

### Hypothesis verdicts

| hypothesis | cohort | comparison | verdict | why |
|---|---|---|---|---|
| H-T1: dead class (prior claim: ETF PF 0.19, n=20) | n=650, WR 0.429, PF 1.044, wilson upper bound 0.468 | prior claim PF 0.19 at n=20 | **FAIL** | the pre-registered rule needs n>=30 AND PF<1 AND wilson upper bound < 0.5. n and the upper bound clear it (0.468 < 0.5), but PF is 1.044, not < 1. So the class is **not dead** - and equally **not alive**: WR is below a coin flip with a 0.468 upper bound, the median pick loses 0.688, and the mean is +0.049 with boot CI straddling 0. The 0.19 PF claim is **not reproduced** (PF 1.044 at 32x the sample), and neither is the 0.19 claim's implied disaster. |
| H-T2: wrong strategies | 6 strategies with n>=30 | which produced the picks, any positive expectancy at n>=30 | **PASS (partially)** | `kimi_riseoftheclaw` produced 598 of 650 rows (92%) via 29 strategies: `intermarket-flow-scout` 106, `rs-breakout-scout` 85, `rsi-divergence-scout` 57, `adx-trend-scout` 49, `quality-minus-junk` 42, `momentum-factor` 34, ... One strategy has positive expectancy at n>=30: `rs-breakout-scout` n=85, WR 0.553, PF 1.636, avg +0.592, boot_lo +0.002 -> PASS(+expectancy) (wilson_lo 0.447, so the coin-flip gate is not cleared). `adx-trend-scout` n=49 is near-passing (boot [-0.071, +0.800]). The rest of the class is negative or flat: `rsi-divergence-scout` -0.156, `quality-minus-junk` -0.180. The class result is a strategy-mix result, not an ETF result. |
| H-T3: equity-beta masquerade | ETF mean +0.049 (n=650) | equity mean +0.758 (n=3307, from `updates/2026-12-03-extensive-scan-equity.md`) | **PASS (same sign) with caveat** | both means are positive, so the sign agrees - but the ETF mean is ~15x smaller and its boot CI straddles 0 while the equity one does not. **This is not a beta-adjusted test**: no market data was downloaded, no per-trade dates were aligned to benchmark returns, and the equity mean itself is produced almost entirely by a 12-month S&P-500 backtest over a rising market (SPY +29.34%). The observation is only that ETF PnL does not exceed equity PnL, which is what a diluted-beta explanation predicts, and that both are thin. A real beta test (regress per-trade PnL on SPY/QQQ/IWM/TLT returns over the holding window) is UNMEASURED. |

Multiple comparisons: 3 hypotheses + 22 symbols + 51 strategies + 5 score/trust slices were inspected, so every PASS above is **exploratory** and none is promoted on this evidence alone.

### Concentration

- Top symbol by abs PnL: `XLE` (11.5% share); top-3 `XLE` 11.5%, `XLK` 11.2%, `SOXX` 10.7%. Removing the top symbol leaves avg +0.011 (NO_EDGE_EVIDENCE).
- Top strategy by abs PnL: `intermarket-flow-scout` (16.3%); removing it leaves avg +0.053.
- **The real concentration is by source, not symbol**: `kimi_riseoftheclaw` is 598 of 650 rows (92%) and its mean is -0.004 (PF 0.997). Remove it and n=52, avg +0.661, PF 1.625, wilson_lo 0.248 - a much better mean on 8% of the sample, INSUFFICIENT_N at the class level.
- The mean is tail-driven: the median is -0.688 while the mean is +0.049; the top 1% of picks (6 rows) sum to +66.5 and hold **207% of net PnL** (i.e. without them the rest is net-negative, mean -0.053). Removing the 14 alpha_engine rows drops the pooled PF from 1.044 to 1.012.

## Passing sub-populations

- `rs-breakout-scout` - n=85 - WR 0.553 - wilson_lo 0.447 - gate=PASS(+expectancy) only (boot_lo +0.002, essentially at the boundary; seed 42 gives boot_lo -0.003, i.e. the gate is seed-sensitive) - [SRC: dashboard / kimi_riseoftheclaw]
- trust >=5 (dashboard) - n=198 - WR 0.515 - wilson_lo 0.446 - gate=PASS(+expectancy) - [SRC: dashboard]

No ETF symbol and no ETF-level population passes. There is no passing sub-population with both `>coinflip` and `+expectancy`.

## Weak/falsified populations

- all ETF pooled - n=650 - WR 0.429 - NO_EDGE_EVIDENCE: WR is below a coin flip (wilson upper bound 0.468) and the median pick loses 0.688 [SRC: pooled]
- `kimi_riseoftheclaw` - n=598 - WR 0.435 - PF 0.997, avg -0.004, DSR 0.018: the dominant source has no edge [SRC: dashboard]
- `SPY` - n=91 - WR 0.374 - PF 0.866, avg -0.094, the only n>=30 symbol with PF < 1 [SRC: pooled]
- `IWM` - n=65 - WR 0.354 - PF 0.576, avg -0.426, worst n>=30 symbol by mean [SRC: pooled]
- `institutional` - n=7 - WR 0.143 - avg -2.107 (INSUFFICIENT_N, but every one of the 7 is negative except XLE) [SRC: institutional]
- `rsi-divergence-scout` - n=57 - WR 0.386 - avg -0.156; `quality-minus-junk` - n=42 - WR 0.333 - avg -0.180 [SRC: dashboard]
- trust <3 - n=166 - WR 0.325 - avg -0.438, the monotone counterpart of the trust>=5 pass [SRC: dashboard]
- SHORT - n=4 - WR 0.000 - INSUFFICIENT_N by construction; the ETF scan says nothing about shorting [SRC: pooled]
- Prior claim "ETF PF 0.19" - **not reproduced**: PF 1.044 at n=650. Prior claim "ETF is a dead class" - **not supported and not refuted**: the class is not profitable, but PF >= 1 and wilson upper bound 0.468 mean it cannot be called dead by the pre-registered rule either. It is **no edge demonstrated**.

## Suggested variations with pre-registered tests

One variant per passing or near-passing sub-population. None was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| V1 `rs-breakout-scout` on ETFs, forward paper | the only positive-expectancy strategy at n>=30 holds out of sample | run the same strategy forward 90 days on the same ETF universe, resolve intrabar-true, 2x costs | n>=50 before declaring edge, wilson_lo>0.50, boot_lo>0, DSR>=0.95 |
| V2 dashboard trust>=5, forward paper | the trust tier predicts real ETF outcomes | 90 days of new dashboard closed ETF picks with trust>=5 | n>=50, wilson_lo>0.50, boot_lo>0, DSR>=0.95 |
| V3 `adx-trend-scout` (near-passing), forward paper | the 1.633 PF is not noise | same as V1 on that strategy | n>=50, wilson_lo>0.50, boot_lo>0 |
| V4 Bollinger mean-reversion on `SPY/QQQ/IWM/XLF/GLD/TLT` (pre-registered as requested) | ETF mean reversion beats the current breakout/flow-heavy mix | Bollinger(20,2) entry, time exit, forward paper 90 days | n>=50, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V5 RSI-2 pullback on broad ETFs (`SPY/QQQ/IWM/VTI/EEM`) | short-term oversold bounce is the right ETF edge | RSI(2)<10 long, exit on RSI>60 or 5 bars, forward paper 90 days | n>=50, wilson_lo>0.50, boot_lo>0 |
| V6 TLT as a bond proxy | the ETF class is hiding a duration trade, not an equity-beta trade | long TLT on 20-day drawdown, forward paper 90 days | n>=50, wilson_lo>0.50, boot_lo>0 |

Acceptance for every variant uses the protocol gates G1-G4 plus costs x2 and intrabar-true resolution, and a 90-day forward paper window before any promotion. V4-V6 are exploratory: the existing `TLT` population is n=35, WR 0.486, avg +0.101, NO_EDGE_EVIDENCE.

## Open questions

- **Intrabar-true vs ledger:** every number here is ledger-derived. Entry, TP, SL and exit prices are present in most sources, so TP-vs-SL-inside-one-bar ambiguity could be settled with OHLC bars - but no bars were downloaded (hard constraint), so every WR is a ledger WR. One dashboard row (`XBI`, EXPIRED, stale >2451h) carries `exit_price` 0.0 and PnL 0.0 and was kept as recorded.
- **Source concentration:** 92% of the pool is one producer (`kimi_riseoftheclaw`) inside one file (`dashboard_data.json`). Any class-level statement is really a statement about that producer. The remaining 52 rows are too few to speak for the class.
- **Equity-beta test:** H-T3 is a sign comparison only. A real beta-adjusted test needs per-trade holding windows aligned to SPY/QQQ/IWM/TLT returns - UNMEASURED here (no market data download allowed in this subtask).
- **Units:** `alpha_engine`, `multi_asset` and `institutional` store `pnl_pct` as a fraction. The x100 conversion matches entry/exit prices on every comparable row, but any consumer that reads the field as percent would understate those sources 100x.
- **multi_asset duplicates:** 9 rows are re-resolutions of the same entry with different PnL. Only the first is kept; the pooled metrics move by <0.01 either way at n=650.
- **Score and trust scales:** only dashboard rows carry the 0-100 `score` and the 1-6 `trust_score`; the score buckets and trust slices are dashboard-only statements.
- **Costs:** the ledger PnL is gross. No ETF slice has been re-scored net of commissions/slippage.
- **Short side:** only 4 SHORT picks exist, so the ETF scan says nothing about shorting - INSUFFICIENT_N by construction.
- **ETF-labelled rows inside the equity pool:** the dashboard has 1 `QQQ` row labelled EQUITY (excluded here, counted in the equity subtask) and 33 `TLT` rows labelled BOND (included here, since TLT is an ETF). A different classifiication convention would move 34 rows between the two reports, far too few to change either verdict.

## Least survivable number

**The pooled mean +0.049% (PF 1.044, boot CI [-0.168, +0.271]) [SRC: pooled ETF picks, trading_scan/etf_scan.py, 2026-12-03].** It is the only positive ETF-level number, it does not clear a gate, and it is produced by a handful of winners: the median pick loses 0.688%, 6 rows hold 207% of the net PnL, and removing the single dominant source (`kimi_riseoftheclaw`, 92% of rows) leaves a 52-row sample that cannot support a class claim. The only slice that clears a gate is `rs-breakout-scout` (n=85, boot_lo +0.002 - seed-sensitive) and trust>=5 (n=198); both are exploratory after 80+ inspected slices and neither has been re-scored net of costs or resolved intrabar-true. Treat the ETF class as **no edge demonstrated** until V1/V2 are run forward, intrabar-true, net of 2x costs.
