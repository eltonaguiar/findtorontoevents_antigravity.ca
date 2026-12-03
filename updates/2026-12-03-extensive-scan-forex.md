# Extensive scan - FOREX - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/forex_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar (see Open questions).

Units: every source is converted to **percent** PnL before pooling. `dashboard_data.json`, `KIMI_RISEOFTHECLAW/data/closed_picks.json` and `alpha_engine/data/closed_picks.json` are already percent (verified: alpha_engine pnl matches a direction-aware (exit-entry)/entry recompute exactly, kimi 0/741 mismatches); `multi_asset/data/multi_asset_closed.json` and `multi_asset/data/institutional_closed.json` store `pnl_pct` as a **fraction** and were multiplied by 100 (verified: institutional `realized_pnl_pct` 1.1177 == `pnl_pct` 0.011177 x 100, matching entry/exit).

Universe rule: a row is FOREX when its symbol canonicalises to a six-letter G10 pair (`EURUSD`, `CADJPY`, ...) after stripping `=X`, `/`, `-`, `_`. This drops 4 dashboard rows with non-G10 symbols (`USDZAR=X`, `USDMXN=X`, `JPY=X`, `CHF=X`) - disclosed, not assumed.

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, 204 FOREX, 200 G10 kept; `generated_at` from the file, mtime 2026-11-22 [SRC: dashboard]
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, 161 forex with PnL - mtime 2026-11-20 [SRC: alpha_engine]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, 741 forex, 436 distinct entries once repeated emissions are collapsed (see below) - mtime 2026-11-20 [SRC: kimi]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, 31 forex (17 of them zero-PnL `entry == exit` rows, kept as scratches) - mtime 2026-11-19 [SRC: multi_asset]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, 5 forex - mtime 2026-11-19 [SRC: institutional]

Sources with **no usable forex closed picks**:

- `findforex2/` - contains only PHP API code (`api/*.php`, `portfolio/api/*.php`) and static HTML, no pick JSON - UNMEASURED
- [`copy_trader_intel/data/closed_trades.json`](copy_trader_intel/data/closed_trades.json) - 336 closed rows, zero forex - UNMEASURED
- `copy_trader_intel/data/zulutrade_picks.json`, `forex_trader_database.json` - empty - UNMEASURED
- [`copy_trader_intel/data/non_crypto_enhanced_picks.json`](copy_trader_intel/data/non_crypto_enhanced_picks.json) - 6 forex rows, all `OPEN` - UNMEASURED (marks, not outcomes)
- `copy_trader_intel/data/myfxbook_olivierdanvel_picks.json`, `scored_picks.json` - forex rows all `OPEN`/`PENDING` with no PnL - UNMEASURED
- [`KIMI_RISEOFTHECLAW/data/live_competition.json`](KIMI_RISEOFTHECLAW/data/live_competition.json) - 138 forex open positions with marks only - UNMEASURED
- [`KIMI_RISEOFTHECLAW/data/signal_tracking.json`](KIMI_RISEOFTHECLAW/data/signal_tracking.json) - same 436 distinct entries as `closed_picks.json`; **not loaded twice** (it would duplicate the whole kimi population)

Ledger defects quarantined or deduped (the EDGE_REVIEW_2026-11-19.md list):

- **Duplicate emissions:** kimi has 21 groups of rows sharing (symbol, entry price, entry time) but different exits - 626 extra rows. The protocol key `(symbol, direction, timestamp, source_system)` removes 661 rows in total across the pool (626 kimi repeated emissions + 35 cross-source rows the dashboard already carries from the same source systems). First row wins.
- **CADJPY 611.23 cross-vendor price error:** the known row (`entry 115.77`, `exit 611.23` in 31 minutes, +428%, status TP_HIT with exit_reason SL_HIT) is **not present** in any current forex ledger snapshot - it was already purged upstream (3,495 such FOREX rows were removed in an earlier cleanup per `groksstuff.txt`). Verified: no CADJPY row in any source holds a price above 300 (`CADJPY` entries are ~111-116). Excluded here: **0 rows**, because the guard (|pnl| <= 30%, exit/entry ratio in [0.5, 2.0]) rejects nothing in the current files - the guard is active in `forex_scan.py` so the defect cannot silently re-enter.
- **Date-only / EST timestamps:** 446 pooled rows carry explicit UTC, 29 carry ISO without a timezone (alpha_engine `entry_date` style), 2 have no timestamp. They were **not** dropped: the timestamp only enters the dedupe key, never a metric. The residual risk is that an EST-stamped duplicate of a UTC row would not dedupe; no such pair was found (dedupe removed exactly the repeated kimi emissions above).
- **Zero-PnL rows:** 118 scratches (pnl == 0, counted as neither win nor loss): alpha_engine 71 (72 FLAT), dashboard 39 (CLOSED/FLAT), multi_asset 17 (entry == exit), kimi 5 (LOST with 0 PnL).

**Pooled population: n = 477 closed forex picks with numeric PnL, 13 distinct G10 pairs, 23 distinct strategies.**

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Both seeds are reported: protocol seed `20261203` gives [-0.0582, +0.0387]; the subtask seed `42` gives [-0.0584, +0.0396] - the seed changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all FOREX (pooled) | 477 | 0.298 | 0.942 | -0.0098 | 0.000 | 1.440 | 0.258 | [-0.058, +0.039] | NO_EDGE_EVIDENCE |
| dashboard | 200 | 0.345 | 1.095 | +0.0198 | 0.000 | 1.460 | 0.283 | [-0.060, +0.104] | NO_EDGE_EVIDENCE |
| alpha_engine | 161 | 0.186 | 0.170 | -0.0467 | 0.000 | 0.340 | 0.134 | [-0.075, -0.019] | NO_EDGE_EVIDENCE |
| kimi (deduped) | 741 rows -> 436 entries | 0.293 | 0.621 | -0.0408 | -0.0754 | 1.486 | 0.261 | [-0.060, -0.021] | NO_EDGE_EVIDENCE |
| multi_asset | 31 | 0.161 | 0.513 | -0.0179 | 0.000 | 0.924 | 0.071 | [-0.052, +0.017] | NO_EDGE_EVIDENCE |
| institutional | 5 | 0.400 | 0.245 | -1.3722 | -2.4398 | 0.367 | 0.118 | [-3.145, +0.401] | INSUFFICIENT_N |
| LONG (all) | 419 | 0.329 | 0.982 | -0.0033 | 0.000 | 1.452 | 0.286 | [-0.056, +0.051] | NO_EDGE_EVIDENCE |
| SHORT (all) | 58 | 0.069 | 0.098 | -0.0572 | 0.000 | 0.317 | 0.027 | [-0.151, -0.000] | NO_EDGE_EVIDENCE |
| score <50 | 193 | 0.347 | - | - | - | - | 0.284 | [-0.061, +0.105] | NO_EDGE_EVIDENCE |
| score 50-65 | 11 | 0.364 | - | - | - | - | 0.152 | [-0.162, +0.149] | INSUFFICIENT_N |
| score 65-80 | 8 | 0.125 | - | - | - | - | 0.022 | [-0.002, -0.001] | INSUFFICIENT_N |
| score >=80 | 0 | - | - | - | - | - | - | - | INSUFFICIENT_N |
| trust >=5 | 38 | 0.684 | 3.882 | +0.5163 | +0.7739 | 1.792 | 0.525 | [+0.267, +0.773] | PASS(>coinflip,+expectancy) |
| trust <5 | 439 | 0.264 | 0.674 | -0.0554 | 0.000 | 1.191 | 0.225 | [-0.098, -0.009] | NO_EDGE_EVIDENCE |
| trust >=3 | 62 | 0.597 | 2.175 | +0.2678 | +0.4895 | 1.469 | 0.473 | [+0.068, +0.462] | PASS(+expectancy) |
| trust <3 | 415 | 0.253 | 0.683 | -0.0513 | 0.000 | 1.249 | 0.214 | [-0.102, -0.007] | NO_EDGE_EVIDENCE |
| H-F1 noise-filtered (\|pnl\| >= 0.10%) | 280 | 0.418 | 0.950 | -0.0140 | - | - | - | - | NO_EDGE_EVIDENCE |
| ex top symbol (AUDJPY) | 408 | 0.277 | 0.798 | -0.0331 | 0.000 | 1.256 | 0.236 | [-0.083, +0.017] | NO_EDGE_EVIDENCE |
| ex top-5 symbols | 232 | 0.272 | 1.018 | +0.0020 | 0.000 | 1.535 | 0.218 | [-0.044, +0.048] | NO_EDGE_EVIDENCE |
| trust>=5 ex `forex-rsi-ema-scout` | 16 | 0.875 | 16.692 | +0.9807 | +1.0460 | 2.385 | 0.640 | [+0.656, +1.255] | INSUFFICIENT_N |
| trust>=5 ex `AUDJPY` | 20 | 0.500 | 1.279 | +0.0809 | +0.1026 | 1.279 | 0.299 | [-0.232, +0.391] | INSUFFICIENT_N |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/forex_scan.py`.

Note on the kimi row: the table row reports metrics over the 741 rows; after the protocol-key dedupe the pooled population holds the 436 distinct kimi entries (first row wins). The deduped-entry kimi metrics are the ones inside the pooled numbers; the row is kept at 741 to show the source's raw ledger size.

### Per-symbol (n >= 30)

| symbol | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| AUDJPY | 69 | 0.420 | 1.604 | +0.1277 | 0.311 | NO_EDGE_EVIDENCE |
| GBPUSD | 50 | 0.320 | 0.843 | -0.0250 | 0.208 | NO_EDGE_EVIDENCE |
| AUDUSD | 50 | 0.200 | 0.501 | -0.1275 | 0.112 | NO_EDGE_EVIDENCE |
| USDJPY | 48 | 0.396 | 1.481 | +0.0665 | 0.270 | NO_EDGE_EVIDENCE |
| EURUSD | 46 | 0.217 | 0.361 | -0.0958 | 0.123 | NO_EDGE_EVIDENCE |
| USDCHF | 43 | 0.302 | 0.529 | -0.1121 | 0.186 | NO_EDGE_EVIDENCE |
| EURJPY | 43 | 0.302 | 0.692 | -0.0404 | 0.186 | NO_EDGE_EVIDENCE |
| CADJPY | 38 | 0.132 | 3.098 | +0.0353 | 0.058 | NO_EDGE_EVIDENCE |
| NZDUSD | 35 | 0.229 | 0.463 | -0.1706 | 0.121 | NO_EDGE_EVIDENCE |

No pair passes a gate: not one of the 9 has `wilson_lo > 0.50`, and only AUDJPY (n=69) and USDJPY (n=48) have a positive mean, both with a bootstrap CI straddling 0. CADJPY is the extreme example of the 1bp-win problem: WR 0.132 but PF 3.098 - very few wins, each large.

### Per-strategy (n >= 30, 4 strategies qualify) - top 10 / bottom 10 by mean PnL

Only 4 strategies reach n>=30, so the top and bottom lists overlap completely:

| strategy | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| `forex_rsi2_mean_reversion` | 101 | 0.238 | 9.287 | +0.1670 | 0.165 | PASS(+expectancy) |
| `unknown` | 137 | 0.445 | 1.114 | +0.0232 | 0.365 | NO_EDGE_EVIDENCE |
| `london-breakout-scout` | 64 | 0.391 | 0.740 | -0.0637 | 0.281 | NO_EDGE_EVIDENCE |
| `forex_zscore_200d_fade` | 33 | 0.061 | 0.098 | -0.3736 | 0.017 | NO_EDGE_EVIDENCE |

`forex_rsi2_mean_reversion` is the best mean with only PASS(+expectancy): its WR is 23.8% and wilson_lo 0.165, so the positive mean rests on a few large wins (PF 9.287), not on a coin-flip edge. `forex_zscore_200d_fade` is the worst: 6.1% WR, boot CI entirely negative.

### DSR estimate

Deflated Sharpe over the pooled per-trade PnL series, using [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (`returns_stats`, `sharpe_variance`, `deflated_sharpe_ratio`; Bailey & Lopez de Prado 2014) run read-only:

- per-trade Sharpe -0.0183, SR variance 0.00206, skew -0.957, excess kurtosis +7.67, n = 477
- number of distinct strategies tested `N = 23` (the multiplicity count)
- **DSR probability = 0.009** - i.e. the pooled Sharpe is indistinguishable from what 23 trials of noise would produce. It is not evidence of edge; it is evidence against one.

### Hypothesis verdicts

| hypothesis | cohort hi | cohort lo | verdict | why |
|---|---|---|---|---|
| H-F1: the 1bp WIN threshold inflates WR | 25 wins with pnl < 0.10% (17.6% of all 142 wins, +0.374 PnL in total); WR with them counted as scratches = 0.245 | noise-filtered \|pnl\| >= 0.10%: n=280, WR 0.418, PF 0.950, avg -0.014 | **PASS (the mechanism is real) but it does not rescue the class** | The 1bp wins do inflate the headline: removing \|pnl\| < 0.10% rows lifts WR from 0.298 to 0.418 and the sweep is monotone (cut 0.25%: WR 0.449; cut 0.50%: WR 0.626, PF 1.44, avg +0.154). But the filtered population still fails both gates (PF < 1, avg < 0, boot CI straddles 0): the inflation explains the WR, not a positive edge. 118 scratches (pnl == 0) are independent of this and also deflate WR. |
| H-F2: confidence is anti-predictive | Pearson(confidence, pnl) = **+0.037** (n=344) | conf >= 0.75: n=114, WR 0.246, avg +0.052 vs conf < 0.75: n=230, WR 0.270, avg -0.040 | **FAIL** | The correlation is positive (barely) - not the predicted negative sign. The high-confidence cohort has a *lower* WR but a *higher* mean, so neither direction is established; both cohorts fail every gate. At conf >= 0.8 the high cohort flips to avg -0.343 on n=18 (INSUFFICIENT_N). There is no evidence that confidence is either predictive or anti-predictive for forex. |
| H-F3: trust-only gating beats score/confidence gating | trust >= 5: n=38, WR 0.684, PF 3.882, avg +0.516, wilson_lo 0.525, boot [+0.267, +0.773] - PASS(>coinflip,+expectancy) | trust < 5: n=439, WR 0.264, avg -0.055. Using score instead: score >= 50 n=19, wilson_lo 0.118, INSUFFICIENT_N; using confidence: conf >= 0.75 n=114, NO_EDGE_EVIDENCE | **PASS** | Trust separates winners from losers with both gates cleared, while score and confidence both fail to separate anything. The claim is stronger than a comparison: trust>=5 is the only cohort in the whole scan that clears G1-G4. Caveat: it rests on 2 strategies in 2 source systems (see Concentration) and n=38 is only 8% of the pool. |

## Passing sub-populations

- trust >=5 - n=38 - WR 0.684 - wilson_lo 0.525 - gate=PASS(>coinflip,+expectancy) - [SRC: dashboard 204 rows carry trust; the 38 are kimi_riseoftheclaw 22 + multi_asset_copytrader 16]
- trust >=3 - n=62 - WR 0.597 - wilson_lo 0.473 - gate=PASS(+expectancy) (coin-flip gate not cleared) - [SRC: dashboard]
- `forex_rsi2_mean_reversion` - n=101 - WR 0.238 - wilson_lo 0.165 - gate=PASS(+expectancy) (positive mean on a low WR / high PF profile) - [SRC: multi_asset_copytrader + alpha_engine]

Multiple comparisons: 3 hypotheses + 9 symbols + 4 strategies + 7 score/trust slices = 23 slices were inspected (the DSR multiplicity count), so every PASS above is **exploratory**. At ~23 slices a PASS(+expectancy) by chance is expected; only trust>=5 clears both gates.

## Weak/falsified populations

- all FOREX pooled - n=477 - WR 0.298 - class-level NO_EDGE_EVIDENCE; avg -0.0098 with bootstrap CI [-0.058, +0.039] straddling 0, DSR 0.009 [SRC: pooled]
- SHORT (all) - n=58 - WR 0.069 - PF 0.098, avg -0.057, boot CI [-0.151, -0.000]: shorts lose almost every time; the only near-gated negative mean is here [SRC: pooled]
- LONG (all) - n=419 - WR 0.329 - NO_EDGE_EVIDENCE, avg -0.003 [SRC: pooled]
- alpha_engine - n=161 - WR 0.186 - worst large source, boot CI [-0.075, -0.019] entirely below 0 [SRC: alpha_engine]
- kimi - n=741 rows - WR 0.293 - NO_EDGE_EVIDENCE, boot CI [-0.060, -0.021] below 0 [SRC: kimi]
- dashboard - n=200 - WR 0.345 - NO_EDGE_EVIDENCE, the only source with a positive mean (+0.020), CI straddles 0 [SRC: dashboard]
- multi_asset - n=31 - WR 0.161 - NO_EDGE_EVIDENCE [SRC: multi_asset]
- `forex_zscore_200d_fade` - n=33 - WR 0.061 - avg -0.374, boot CI [-0.477, -0.252] entirely below 0: the only strategy whose loss is statistically established [SRC: multi_asset_copytrader]
- `london-breakout-scout` - n=64 - WR 0.391 - avg -0.064, NO_EDGE_EVIDENCE [SRC: kimi]
- every G10 pair with n>=30 - all 9 fail (none has wilson_lo > 0.50) [SRC: pooled]
- score 65-80 - n=8 - WR 0.125 - INSUFFICIENT_N, but the direction is the opposite of "score trust" [SRC: dashboard]
- institutional - n=5 - avg -1.372 - INSUFFICIENT_N [SRC: institutional]
- Prior claim "confidence is anti-predictive for forex" - **not reproduced**: Pearson is +0.037, not negative [SRC: pooled]

## Suggested variations with pre-registered tests

One variant per passing or near-passing sub-population. None was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| V1 trust>=5 gated forex book, re-resolved by `swing_resolver` before any claim | trust>=5 predicts real outcomes rather than ledger luck | take the 38 existing trust>=5 picks plus any new trust>=5 picks, re-resolve each from real OHLC bars intrabar-true (TP/SL touched inside the bar), then recompute | n>=30 intrabar-true, wilson_lo>0.50, boot_lo>0, gate PASS(>coinflip,+expectancy) - and the same result must survive removing `forex-rsi-ema-scout` (n>=30 after removal) |
| V2 mean-reversion Bollinger on G10 majors | a mean-reversion entry (Bollinger(20,2) touch, time exit) beats the current breakout-heavy mix | forward paper on EURUSD/GBPUSD/USDJPY/AUDUSD/NZDUSD/USDCAD, Bollinger(20,2) entry, exit at mid-band or 5 days, 90 days | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V3 G10 carry with trend filter | carry (long high-yield vs low-yield) only works with a trend filter | rank the G10 by rate differential, hold long the top / short the bottom only when EMA50 > EMA200 on the pair, 90 days forward paper | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V4 SHORT book as a short-bias control | SHORT is the loss driver; going flat avoids it | forward paper the SHORT signals separately | boot_hi<0 confirms the falsification (or wilson_lo>0.50 overturns it) |
| V5 `forex_rsi2_mean_reversion` with a 1bp-win filter | its PASS(+expectancy) survives once near-zero wins are excluded | apply the H-F1 filter to its 101 picks and forward paper the remainder | n>=100 filtered, boot_lo>0, and PF stays >1 after 2x costs |

Acceptance for every variant uses the protocol gates G1-G4 plus costs x2 and intrabar-true resolution, and a 90-day forward paper window before any promotion.

## Open questions

- **Intrabar-true vs ledger:** every number here is ledger-derived. The sources carry entry, TP, SL and exit prices, but TP-vs-SL-inside-one-bar ambiguity cannot be settled without OHLC bars; no FX bar source was in scope for this subtask. Until V1 is run through `swing_resolver`, every WR is a ledger WR.
- **1bp wins:** 25 wins are under 0.10% and the whole WR moves from 0.298 to 0.418 when they are removed. Whether they are genuine fills or rounding is a property of the resolver, not of the market - the resolver's 1bp WIN threshold is the suspected source, but this scan only measures the effect.
- **Trust concentration:** trust>=5 is 38 picks from 2 strategies (`forex-rsi-ema-scout` 22, `forex_rsi2_mean_reversion` 16) in 2 source systems. Removing `forex-rsi-ema-scout` leaves n=16 (INSUFFICIENT_N); removing AUDJPY leaves n=20 (INSUFFICIENT_N). The PASS is real on the data but it is not yet a diversified result.
- **Score and confidence scales:** only dashboard rows carry the 0-100 `score` and `trust_score`; `confidence` is 0-1 on dashboard/alpha_engine/multi_asset but 0-100 on the kimi `signal_tracking` records. H-F2 uses the 0-1 rows only (n=344), so it is a statement about those sources, not the class.
- **Costs:** the ledger PnL is gross. FX spread + commission are the dominant cost per trade (typically 0.5-1.5 pips round trip); the protocol demands costs x2 before promotion and none of the PASS slices has been re-scored net of them.
- **Kimi duplicates:** 626 repeated emissions were removed. If each is a legitimate distinct trade the kimi population would be 1,367 rows instead of 741; kimi's WR/avg are near the no-edge line either way, but the class n would grow.
- **Short side:** only 58 SHORT picks exist, all with a near-zero WR. The scan says the short book is bad, not that shorting FX is bad - INSUFFICIENT_N for any constructive claim.
- **DSR plausibility:** with N=23 and a negative pooled Sharpe the DSR is ~0 by construction. A per-strategy DSR would need >=30-return series per strategy; only 4 strategies qualify and they were scored individually.
- **Date-only/EST timestamps:** 29 rows carry a timestamp without a timezone and 2 have none. They are kept (the timestamp only enters the dedupe key) but an EST-stamped duplicate of a UTC row would not have been collapsed - none was observed.

## Least survivable number

**The trust>=5 PASS - avg +0.516, WR 0.684, n=38.** It is the only cohort in the scan that clears both G3 and G4, and it is the number most likely to be an artifact: 38 picks, 2 strategies, 2 source systems, and 22 of them come from one strategy (`forex-rsi-ema-scout`) on one symbol (`AUDJPY`). Remove that strategy and it is n=16 (INSUFFICIENT_N); remove AUDJPY and it is n=20, WR 0.500, avg +0.081 with a CI straddling 0. It is also ledger-derived and gross of costs. Treat it as exploratory until V1 is re-resolved intrabar-true, net of 2x costs, on n>=30 forward paper picks after removing the top strategy.
