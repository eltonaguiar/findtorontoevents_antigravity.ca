# Extensive scan - PREDICTION - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by
`trading_scan/asset_class_scan.py` (selftest PASSED) and the read-only
`trading_scan/prediction_market_scan.py` (selftest PASSED, 6 assertions). No scanner, trainer,
bot or server was run; no orders; no live calls to Polymarket or Kalshi. Every number below is
recomputed from a local file, tagged `[SRC: ...]`.

## Data sources

Prediction-market pick files searched (all of them):

- [`prediction_market_agents/data/`](prediction_market_agents/data) - `orchestrator_summary.json`,
  `pm_leadlag_report.json`, `pm_macro_overlay_signals.json`, `pm_odds_history.jsonl` (27,448 price
  points), `polymarket_strategy_audit.json`, `whale_alerts.json`, `whale_tracker.json` - all are
  signals, prices or wallet profiles; **0 closed picks with PnL** - [SRC: prediction_market_agents]
- [`copy_trader_intel/data/polymarket_picks.json`](copy_trader_intel/data/polymarket_picks.json) -
  5 open picks - [SRC: copy_trader_intel]
- [`copy_trader_intel/data/polymarket_trader_profiles.json`](copy_trader_intel/data/polymarket_trader_profiles.json) -
  20 qualified trader profiles, no per-pick outcomes - [SRC: copy_trader_intel]
- [`copy_trader_intel/data/closed_trades.json`](copy_trader_intel/data/closed_trades.json) - 336
  closed rows, **all `category: crypto`**, 0 prediction-market rows - [SRC: copy_trader_intel]
- [`alpha_engine/data/prediction_market_picks.json`](alpha_engine/data/prediction_market_picks.json) -
  1 pick, no PnL field - [SRC: alpha_engine]
- [`alpha_engine/data/prediction_market_whales.json`](alpha_engine/data/prediction_market_whales.json) -
  20 picks, no PnL field - [SRC: alpha_engine]
- [`alpha_engine/data/pm_macro_expansion_picks.json`](alpha_engine/data/pm_macro_expansion_picks.json) -
  5 picks, `status` present, no PnL field - [SRC: alpha_engine]
- [`alpha_engine/data/sports_prediction_market_signals.json`](alpha_engine/data/sports_prediction_market_signals.json) -
  15 signals with quotes, no outcomes - [SRC: alpha_engine]
- [`alpha_engine/data/pm_forward_test.json`](alpha_engine/data/pm_forward_test.json) - 6 positions,
  4 OPEN + 2 LOST. The 2 LOST rows are **BTC/ETH perps** traded off PM signals, not binary
  contracts, and they carry `realized_pnl_pct` - excluded from the PM population on purpose
  (they are crypto, and they are already inside the crypto scan) - [SRC: alpha_engine]
- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) - 93 rows
  labelled with a PM source. 89 are **crypto/equity/futures perp proxies** (e.g.
  `copy_pm_sharky6999::ETHUSDT`, `pm_kalshi_signals_BTCUSDT`, `TLT`, `QQQ`) whose entry prices are
  asset prices, not probabilities in 0-1. The 4 genuine binary contracts
  (`WILL-CHINAS-...`, `KXCPI-26NOV`, `KXGDP-27JAN28`, `KXFEDDECISION-26DEC`) are **all OPEN** with
  `pnl_pct: 0.0`. `resolved_closed_picks_net` contains 0 PM rows - [SRC: dashboard]
- [`predictions/data/`](predictions/data) - `leaderboard.json` (222 predictors with aggregate
  WR/avg PnL), `active_predictions.json` (empty), `kol_consensus_picks.json`, analyst files - no
  per-pick closed rows for PM contracts - [SRC: predictions]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389
  closed rows, asset classes only `crypto` (1,644) and `forex` (745), 0 prediction rows -
  [SRC: kimi]
- `reports/pm_forward.jsonl` (1,880 rows) and `reports/pm_shadow_log.jsonl` (3,792 rows) - venue
  snapshots with `gross_spread` / `net_spread_after_fee`; **no settlement, outcome or PnL field
  exists in either file** - [SRC: reports]

The one source with settled binary outcomes:

- [`reports/prediction_market_calibration/calibration.json`](reports/prediction_market_calibration/calibration.json) -
  **362 settled Polymarket binary markets**, each priced at a fixed **7-day lead** before
  resolution, produced by [`tools/prediction_market_calibration.py`](tools/prediction_market_calibration.py)
  from the public Gamma + CLOB endpoints (run 2026-11-22). It holds aggregates
  (`n_markets`, `lead_days`, `base_rate`, `brier`, `brier_skill`, per-bucket `n`/`mean_price`/
  `yes_rate`/`gap`/`ci`/`significant`), not per-market rows - [SRC: calibration]

Deduplication: with n=0 PM ledger picks there is nothing to deduplicate. The calibration rows are
one aggregate per price bucket, so no market is counted twice.

**Pooled PM pick population: n = 0 closed binary-market picks with numeric PnL.**

## Metrics table

The CLI per source, for the record (`--asset prediction`):

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all PREDICTION picks (pooled) | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| `alpha_engine/data/pm_forward_test.json` | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |
| `alpha_engine/data/prediction_market_picks.json` | 0 | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | UNMEASURED | INSUFFICIENT_N |

Because there is no closed-PnL PM data, the population metrics (WR, PF, payoff, DSR, per-strategy
breakdown, YES/NO split of trades) are **UNMEASURED**. DSR over distinct strategies is
UNMEASURED too: there are no strategy return series to deflate.

What *is* measured is the market-level calibration, where a "trade" is defined per contract:
stake 1 at price `p`, settled at 1.0 or 0.0, so YES PnL = `(1-p)` on a win and `-p` on a loss and
NO PnL is the mirror. One bucket row per price bucket, all [SRC: calibration], recomputed with
G1 (n>=30) applied per row:

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| price 0.0-0.1, YES | 84 | 0.048 | 1.343 | +0.012 | - | UNMEASURED | 0.019 | UNMEASURED | NO_EDGE_EVIDENCE |
| price 0.1-0.2, YES | 42 | 0.119 | 0.814 | -0.023 | - | UNMEASURED | 0.052 | UNMEASURED | NO_EDGE_EVIDENCE |
| price 0.2-0.3, YES | 41 | 0.024 | 0.076 | -0.223 | - | UNMEASURED | 0.004 | [-0.247, -0.174] | NO_EDGE_EVIDENCE |
| price 0.2-0.3, NO | 41 | 0.976 | 13.1 | +0.223 | - | 40.0* | 0.874 | - | PASS(>coinflip) |
| price 0.3-0.4, YES | 19 | 0.474 | 1.679 | +0.125 | - | UNMEASURED | 0.273 | UNMEASURED | INSUFFICIENT_N |
| price 0.4-0.5, YES | 43 | 0.279 | 0.472 | -0.171 | - | UNMEASURED | 0.167 | [-0.311, -0.032] | NO_EDGE_EVIDENCE |
| price 0.4-0.5, NO | 43 | 0.721 | 1.549 | +0.171 | - | 2.58* | 0.573 | - | PASS(>coinflip) |
| price 0.5-0.6, YES | 42 | 0.476 | 0.823 | -0.049 | - | UNMEASURED | 0.334 | UNMEASURED | NO_EDGE_EVIDENCE |
| price 0.6-0.7, YES | 12 | 0.667 | 1.079 | +0.017 | - | UNMEASURED | 0.391 | UNMEASURED | INSUFFICIENT_N |
| price 0.7-0.8, YES | 13 | 0.846 | 1.830 | +0.096 | - | UNMEASURED | 0.578 | UNMEASURED | INSUFFICIENT_N |
| price 0.8-0.9, YES | 19 | 0.947 | 3.110 | +0.095 | - | UNMEASURED | 0.754 | [-0.011, +0.147] | INSUFFICIENT_N |
| price 0.9-1.0, YES | 47 | 0.979 | 1.746 | +0.015 | - | UNMEASURED | 0.889 | [-0.027, +0.037] | PASS(>coinflip) |

Notes on the table:
- `median` is UNMEASURED for every YES row because a binary contract's outcome is Bernoulli and
  the calibration file keeps only aggregates: the median of a 0/1 PnL population is the modal
  outcome, not a measurement, so it is not reported. `payoff` (avg win / |avg loss|) is reported
  only where both sides exist - the two NO rows - and is the per-trade ratio; PF is
  `gross win$ / gross loss$` and is **not** the payoff, because on a binary contract the win and
  loss sizes differ (`1-p` vs `p`). PF here is computed from the aggregate win count and mean
  price, so it is exact in expectation, not a per-trade distribution.
- The `boot CI` column is a bootstrap over `n` reconstructed Bernoulli markets resampled with seed
  42. It captures **process noise only** - the draws are exchangeable by construction, so it says
  nothing about market-to-market heterogeneity and is a **lower bound** on the true uncertainty.
  Two rows are significant on that basis (0.2-0.3 and 0.4-0.5), which matches the `significant`
  flag in the source file.
- `*` on a payoff cell: the row's avg win and avg loss are computed from the aggregate
  `(wins, mean_price)` pair, so the ratio is exact for the two NO rows - but it is a **thin**
  statistic (a loss side built from 1-12 contracts), which is why the PF column is the headline
  and payoff is annotated rather than trusted on its own.
- `PASS(>coinflip)` on a YES-side favourite or a NO-side longshot is a statement about the
  *outcome frequency beating 0.50*, not about profit: the expectancy gate G4 cannot be evaluated
  per bucket because the bootstrap above does not model price dispersion. Nothing here is
  promoted.
- Brier 0.1176 vs base-rate climatology 0.2331 -> skill +0.496 [SRC: calibration]. The market
  price is informative; the question is whether any bucket's gap exceeds its cost.

## Passing sub-populations

- none. No PM pick population exists (n=0), and no calibration bucket clears both G3 and G4 with
  a CI that models market dispersion.

(The two `PASS(>coinflip)` bucket rows above are outcome-frequency statements on reconstructed
Bernoulli markets; they are not tradable populations and are deliberately not listed here.)

## Weak/falsified populations

- **Favourite-longshot as a naive trade is falsified in the data that exists.** YES favourites
  0.9-1.0 win 97.9% at a mean price 0.963 - the gap is only +0.015, and they average +0.015 per
  contract before costs. Longshots 0.0-0.1 win 4.8% at price 0.036 - a gap of +0.012, and they
  average +0.012 before costs. Neither is a tradable edge once the spread (UNMEASURED) is paid.
- **Mid-range YES is the loser, not the longshot.** 0.2-0.3 YES averages -0.223 and 0.4-0.5 YES
  averages -0.171 per contract; both are significant at the source file's own gate. The mirror NO
  sides average +0.223 and +0.171 respectively. This is the opposite of the textbook
  longshot-fade shape in these two buckets: contracts priced 0.25 rarely resolve YES (2.4%) and
  contracts priced 0.45 rarely resolve YES (27.9%).
- **Favourites near 0.95+ cannot pay a taker.** At p=0.95 the zero-fee break-even WR is 0.950, and
  with a 6.3%-of-stake taker fee it is 1.013 - **above 100%**, i.e. unachievable. The 0.9-1.0
  bucket's measured YES rate is 0.979, so it clears the zero-fee bar but not a 6.3% fee at p=0.95.
- **No closed PM ledger exists**, so every claim about the deployed PM agents is unsupported:
  the dashboard's 4 binary contracts are OPEN, `pm_forward_test` holds perps, and the PM-labelled
  rows elsewhere are crypto/equity proxies.

## Suggested variations with pre-registered tests

One variant per plausible direction. None was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| V1 maker-only 0.85-0.95 YES favourites with Brier tracking | favourite YES at a 7d lead is calibrated, so a maker (no taker fee) earns the small positive carry without paying 3.5-6.3% | resolve new contracts from real history, record the 7d-lead price and the outcome, score Brier + per-trade net PnL after maker fees and measured half-spread | n>=100 resolved contracts, wilson_lo>0.50, bootstrap CI on mean net PnL excludes 0, Brier skill > 0 vs base rate |
| V2 NO-side on price 0.20-0.50 (the bucket that showed the gap) | low-mid YES prices over-resolve YES, so buying NO at 0.55-0.75 has positive expectancy | same harness, NO side, independent 90-day sample, half of the markets held out | n>=100, wilson_lo>0.50 on NO wins, mean net PnL boot_lo>0 after taker fees, and the effect reproduces in the held-out half |
| V3 PM odds as a probability oracle for equity/crypto meta-labeling | the calibrated 7d PM price is an exogenous probability feature that improves a meta-labeler on the underlying asset | build a meta-labeler on equity/crypto picks with the PM implied probability as a feature, purged 70/30 split | meta AUC > base AUC + 0.02 out-of-sample and the filtered book's expectancy CI excludes 0 |
| V4 taker vs maker A/B on identical signals | the ledger is taker today, so the fee is the whole difference | replay the same signal set twice, once crossing and once posting a limit, on a fresh sample | maker net expectancy - taker net expectancy > the modelled fee at n>=100 per arm |
| V5 spread-aware promotion gate | no bucket is tradable until the spread is measured | snapshot best bid/ask per market at entry time, recompute every gap net of half-spread | every promoted bucket has gap > half-spread at n>=30 |

V1 and V2 test the same calibration sample that produced the gap, so both are **exploratory**
until they are confirmed on contracts resolved after 2026-12-03. k=5 variants are tested; the
protocol's multiple-comparison rule applies and no result is promoted on this document alone.

## Open questions

- **Spread / slippage is UNMEASURED.** The calibration tool states it explicitly ("spread is NOT
  measured here"), and `pm_forward.jsonl` / `pm_shadow_log.jsonl` carry book snapshots with
  `gross_spread` and `net_spread_after_fee` but no settlements. Settling those snapshots against
  real resolutions would turn every gross gap above into a net number - that is the single most
  valuable missing measurement.
- **The calibration sample is 362 markets over a short window.** The 0.8-0.9 bucket has n=19 and
  the 0.6-0.8 buckets have n=12-13, so the favourite side is still INSUFFICIENT_N at the protocol's
  G1. More resolved markets, ideally from several months, would settle H-P1.
- **The significant buckets are 2 of 10 at alpha .05**, which is exactly what multiple testing
  produces on average (expected false positives 0.5, so 2 is more than chance but not decisive).
  The source file already says this; the effect sizes (-0.223 and -0.171) are large enough to
  deserve replication.
- **Which side the ledger takes (maker or taker) is UNMEASURED** because no closed PM ledger
  exists. The 4 dashboard binary contracts are OPEN; once they resolve, their exit reasons will
  say whether they crossed or rested.
- **The `predictions/data/leaderboard.json` aggregates** (222 predictors with WR and avg PnL) are
  not PM-contract rows and were not folded in: mixing predictor-level aggregates with
  contract-level outcomes would violate the "never mix populations" rule.
- **H-P2 / H-P3 can only be PASS/FAIL once a taker- or maker-fee ledger exists.** The break-even
  math is done below; the measured WR that would settle them is not.

## Fee break-even math (for H-P2 / H-P3)

Stake = 1 contract at price `p`, settlement value 0 or 1, fee charged on the stake.

| fee model | fee at p=0.5 | break-even WR at p=0.5 |
|---|---|---|
| Polymarket maker (0 fee) | 0 | 0.500 |
| Polymarket maker with 25% rebate assumption | -0.0125 (rebate) | 0.4875 |
| Kalshi maker `0.0175 x P x (1-P)` | 0.004375 | 0.5044 |
| Kalshi taker `0.07 x P x (1-P)` | 0.0175 | 0.5175 |
| Polymarket taker 3.5% of stake | 0.035 | 0.535 |
| Polymarket taker 6.3% of stake | 0.063 | 0.563 |

At higher prices the fee is far more punishing because the win is small: at p=0.90 the zero-fee
break-even is 0.900, 3.5% stake fee raises it to 0.935 and 6.3% to 0.963; at p=0.95 the 6.3%
break-even is **1.013** - impossible. The measured mid-range YES WR is 0.376, well below every
break-even, which is *consistent* with fees binding but is not a test of them (the WR is an outcome
frequency at a 7-day lead, not a taker ledger).

## Hypothesis verdicts

| hypothesis | verdict | numbers |
|---|---|---|
| H-P1 favourite-longshot | **INSUFFICIENT_N** | favourite 0.85-0.95 YES n=19 WR 0.947; mid 0.40-0.60 YES n=85 WR 0.376; longshot <0.20 YES n=126 WR 0.071. Ordering holds (fav > mid > lon) but the favourite bucket is n=19 < 30. [SRC: calibration] |
| H-P2 taker fees destroy edge | **INSUFFICIENT_N** | break-even at p=0.5 is 0.535 (3.5%) / 0.563 (6.3%); measured mid YES WR 0.376 is below both. No taker ledger exists to test it. |
| H-P3 maker-only is the viable operation | **INSUFFICIENT_N** | maker break-evens 0.500 (Polymarket), 0.504 (Kalshi); the current ledger side is UNMEASURED (0 closed PM rows). |

## Least survivable number

**No measurable population.** There are 0 closed prediction-market picks with PnL, so no PM
number in this document survives a gate - the only real outcome data (362 settled markets at a
7-day lead) is a calibration sample, and its two significant buckets are 2 of 10 at alpha .05
with an unmeasured spread. The number most likely to disappear first is the 0.2-0.3 NO edge
(+0.223 per contract, wilson_lo 0.874): it rests on 41 markets, a reconstructed Bernoulli
bootstrap and no cost model. Treat every PM bucket as exploratory until a maker/taker-identified
ledger with measured spreads exists.
