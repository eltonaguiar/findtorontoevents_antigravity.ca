# Extensive scan - CROSS-ASSET SYNTHESIS - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. This document synthesizes the eight class
reports (`crypto`, `equity`, `forex`, `commodity`, `etf`, `futures`, `bond`, `prediction`) - it does
not re-run any scan and introduces no new number. Every figure below is quoted from a class report,
tagged with its source. No scanner, trainer, bot or server was run; no orders.

---

## Executive summary

**The single most honest sentence:** after eight asset classes and 11,695 closed picks with numeric
PnL (5,432 crypto + 3,307 equity + 650 ETF + 477 forex + 180 commodity + 45 bond + 14 futures + 0
prediction), exactly **one** population clears both the coin-flip and the expectancy gate on a
sample that is not carried by a single strategy or a single source - crypto `trust>=5` - and even
that one is ledger-derived, gross of costs, and has a bootstrap lower bound of +0.005, one tick from
zero. Everything else either fails a gate, is INSUFFICIENT_N, is a backtest, or collapses when its
top strategy is removed. **The system is a no-edge-demonstrated system today, with two thin,
fragile, exploratory positive slices worth a forward test and nothing worth allocating to.**

### Top 3 evidence-backed directions

1. **Quality gating on the trust tier (T1).** Trust>=5 passes or near-passes in three classes:
   crypto (n=170, WR 0.624, wilson_lo 0.549, boot [+0.005, +0.991], PASS both), forex (n=38,
   WR 0.684, wilson_lo 0.525, boot [+0.267, +0.773], PASS both), ETF (n=198, WR 0.515, wilson_lo
   0.446, boot [+0.042, +0.920], PASS(+expectancy)), with equity (n=305, PASS(+expectancy)) as a
   fourth directional hit. One consistent axis, four classes, same sign. [SRC: crypto/forex/etf/
   equity reports]
2. **Direction asymmetry as a diagnostic (T2) - with the sign flipping by class.** Crypto SHORT
   passes (n=652, WR 0.563, boot [+0.341, +0.842]); commodity SHORT is catastrophic (n=119,
   WR 0.017, 2 wins); forex SHORT is catastrophic (n=58, WR 0.069, PF 0.098); equity and ETF have
   too few shorts to speak (n=15, n=4). The direction that helps is whatever the class's
   population was on, and the loser is always the crowded side. That is usable as a *filter*, not
   as a standalone strategy. [SRC: crypto/commodity/forex/equity/etf reports]
3. **The S&P-500 multi-algorithm equity book as a forward test (not as evidence).** The only
   class-level PASS in the scan is the competition backtest (n=1,524, WR 0.561, boot
   [+1.239, +2.040]), and the same project's forward book is flat (n=976, avg +0.025, DSR 0.056).
   It is exactly the right thing to re-run forward, intrabar-true, vs SPY - not the right thing
   to believe yet. [SRC: equity report]

### Top 3 things to stop doing

1. **Stop quoting profit factors from no-loss denominators.** PF 25.9 (bond, n=8, one +5% trade),
   PF 51.85 (PF 0.66 on n=11 in the same audit trail), PF 0.08 (a futures *event threshold*, not a
   profit factor). Three of the five prior claims this scan falsified were PF artifacts.
2. **Stop trusting the confidence field as a quality signal.** Forex confidence correlation went
   from the claimed r=-0.198 to a measured +0.037 (nothing), and the repo-wide evidence already
   shows confidence anti-predictive at the top band in crypto. Trust separates; confidence and
   score do not (forex H-F3).
3. **Stop treating one strategy or one source as a class result.** SHORT drops from PASS to
   NO_EDGE without `luxalgo_confluence`; forex trust>=5 drops to n=16 INSUFFICIENT_N without
   `forex-rsi-ema-scout`; equity's class PASS disappears without the backtest; ETF is 92% one
   producer. Report the ex-top-strategy number or the result is not a result.

---

## Passing-population ranking

Every population whose gate verdict starts `PASS` in any class report, with the gate it actually
cleared. Ranked by evidence strength: n and CI width first, fragility last. `PASS(>coinflip)` alone
is weaker than `PASS(>coinflip,+expectancy)`; `PASS(+expectancy)` alone is weaker still.

| # | class | population | n | WR | wilson_lo | mean PnL | bootstrap CI | gate cleared | fragility note |
|---|---|---|---|---|---|---|---|---|---|
| 1 | equity | competition backtest (12 algos, S&P-500) | 1524 | 0.561 | 0.536 | +1.625 | [+1.239, +2.040] | >coinflip,+expectancy | **backtest-only**; SPY +29.34% over the same window, so beta confound; ex-competition the class is avg +0.018 |
| 2 | crypto | SHORT (all sources) | 652 | 0.563 | 0.525 | +0.593 | [+0.341, +0.842] | >coinflip,+expectancy | **single strategy**: 408/652 from `luxalgo_confluence`; ex-it n=217, wilson_lo 0.496, NO_EDGE |
| 3 | crypto | SHORT dashboard only | 495 | 0.600 | 0.556 | +1.067 | [+0.789, +1.342] | >coinflip,+expectancy | nested inside #2; one source; ex-dashboard SHORT is avg -0.902 |
| 4 | equity | LONG (all) | 3285 | 0.493 | 0.475 | +0.742 | [+0.513, +0.998] | +expectancy | not a coin-flip pass; carried by the backtest (ex it +0.018); median -0.077 |
| 5 | crypto | trust>=5 | 170 | 0.624 | 0.549 | +0.497 | [+0.005, +0.991] | >coinflip,+expectancy | **boundary**: boot_lo +0.005; ex top strategy n=127 clears only >coinflip (CI [-0.055, +1.191]); dashboard-only field |
| 6 | forex | trust>=5 | 38 | 0.684 | 0.525 | +0.516 | [+0.267, +0.773] | >coinflip,+expectancy | **fragile**: 22 of 38 are one strategy on AUDJPY; ex-strategy n=16, ex-AUDJPY n=20 WR 0.500; n is 8% of the pool |
| 7 | equity | AMD | 188 | 0.612 | 0.540 | +4.671 | not run | >coinflip,+expectancy | per-symbol slice of 36 inspected; beta/factor confound; 10.3% of abs PnL |
| 8 | equity | XOM | 202 | 0.569 | 0.500 | +1.826 | not run | >coinflip,+expectancy | wilson_lo 0.5004 - a hair above the boundary, i.e. seed/bin-boundary sensitive |
| 9 | etf | trust>=5 | 198 | 0.515 | 0.446 | +0.474 | [+0.042, +0.920] | +expectancy | not a coin-flip pass; DSR 0.460; dashboard-only field |
| 10 | equity | trust>=5 | 305 | 0.525 | 0.469 | +0.945 | [+0.251, +1.651] | +expectancy | not a coin-flip pass; dashboard-only field |
| 11 | etf | `rs-breakout-scout` | 85 | 0.553 | 0.447 | +0.592 | [+0.002, +1.178] | +expectancy | **boundary + backtest-source-ambiguous**: boot_lo +0.002; seed 42 gives -0.003 (the gate flips with the seed); one strategy in a class that is 92% one producer |
| 12 | crypto | score>=50 ex `luxalgo_confluence` | 108 | 0.667 | 0.573 | +0.972 | [+0.129, +1.780] | >coinflip,+expectancy | dashboard-only; post-hoc slice (ex-luxalgo), so exploratory |
| 13 | forex | trust>=3 | 62 | 0.597 | 0.473 | +0.268 | [+0.068, +0.462] | +expectancy | not a coin-flip pass; overlaps trust>=5 |
| 14 | crypto | mercury2 only | 466 | 0.395 | 0.352 | +0.407 | [+0.121, +0.708] | +expectancy | WR below a coin flip; one source; PF 1.406 |
| 15 | forex | `forex_rsi2_mean_reversion` | 101 | 0.238 | 0.165 | +0.167 | not run | +expectancy | WR 23.8% on PF 9.287 - a few large wins; the whole pass is the payoff tail |
| 16 | equity | `Reversal` | 475 | 0.535 | 0.490 | +0.427 | not run | +expectancy | not a coin-flip pass; backtest algorithm |
| 17 | crypto | score 50-59 | 231 | 0.554 | 0.490 | +0.677 | [+0.248, +1.135] | +expectancy | coin-flip gate not cleared; dashboard-only |
| 18 | crypto | trust>=5 ex top strategy | 127 | 0.638 | 0.551 | +0.613 | [-0.055, +1.191] | >coinflip | expectancy CI touches 0 |
| 19 | crypto | `clone_hl_copy_lb_None` | 32 | 0.750 | 0.579 | +0.534 | not run | >coinflip,+expectancy | n=32, one strategy, just over G1 |
| 20 | crypto | `strong consensus (alpha_engine, luxalgo_filters)` | 36 | 0.667 | 0.503 | +0.474 | not run | >coinflip | wilson_lo 0.503 - boundary; n=36 |

Plus per-symbol/per-strategy `PASS(+expectancy)`-only rows in the equity report (CVX, MRK, Quality,
PEAD, SafeBet, Trend, Momentum, ABBV, KO) and the crypto/ETF rows already listed.

**Corrections to the task brief's known-passer list:**
- **crypto score>=50** - the brief lists it as a passer. The class report's H-C1 row (n=255) has
  wilson_lo **0.499, just under 0.50**, so it is NOT a `PASS(>coinflip)`; only its expectancy
  side cleared, and the report itself flags that the coin-flip claim is not established. The
  version that DOES clear both gates is the post-hoc `score>=50 ex luxalgo_confluence` (n=108).
- **commodity trust>=5 (n=11)** - INSUFFICIENT_N, correctly excluded.
- **bond/others** - none, confirmed: bond and futures have no passing population and prediction
  has no measurable population at all (n=0).
- **ETF rs-breakout-scout** - confirmed PASS(+expectancy) only, but the report discloses that the
  gate is seed-sensitive (boot_lo +0.002 at the protocol seed, -0.003 at seed 42).
- **equity backtest cohort** - confirmed, and the beta confound is confirmed: SPY +29.34%.

---

## Theory scorecard

| theory | verdict | evidence (numbers from the reports) |
|---|---|---|
| **T1 quality gating (score/trust)** | **MIXED** (trust leans SUPPORTED, score NOT) | Trust>=5 clears both gates in crypto (n=170, WR 0.624) and forex (n=38, WR 0.684) and passes expectancy in equity (n=305) and ETF (n=198) - four classes, same sign, with monotone counterparts (crypto trust<3 WR 0.145; ETF trust<3 WR 0.325; forex trust<5 WR 0.264). But every one is dashboard-only, and none survives removing its top strategy at full strength. The **score** field is weaker: crypto score>=50 has wilson_lo 0.499 (not a coin-flip pass) and equity score 50-65 is n=51 NO_EDGE with score >=80 empty; forex score>=50 is n=19 INSUFFICIENT_N. Trust separates better than score in every class that has both. |
| **T2 direction bias** | **MIXED** | Crypto SHORT passes (n=652, WR 0.563, avg +0.593) but is one strategy deep (ex-luxalgo n=217, wilson_lo 0.496); commodity SHORT is catastrophic (n=119, WR 0.017) and forex SHORT is catastrophic (n=58, WR 0.069, PF 0.098). Bond is 44 long / 1 short (untestable); ETF 4 shorts and equity 15 shorts (INSUFFICIENT_N); futures 4/4. So the "SHORT helps" claim is true only in crypto and false in two classes that have real short samples. The consistent statement is narrower: **the crowded side of a class loses**, not "shorting wins". |
| **T3 multi-system consensus** | **UNTESTED at class level** | No class report tested a consensus population. The only consensus evidence is a per-strategy row in crypto: `strong consensus (alpha_engine, luxalgo_filters)` n=36, WR 0.667, wilson_lo 0.503 - PASS(>coinflip), boundary. Prior repo evidence points the other way (confluence was made a penalty at 34% WR; multi-agree consensus 18.1% vs 35% solo). Nothing in this scan settles it. |
| **T4 trend-following** | **MIXED** | Equity backtest trend algos pass (Trend n=91 avg +3.092; Breakout n=160 WR 0.613; Momentum n=103 avg +1.929) - but all are the S&P-500 backtest over a +29% SPY window, so trend and beta are inseparable. Commodity **contradicts** it: CL=F on the ledger is n=16, WR 0.188, PF 0.243 vs the tournament's 61.97% / PF 3.44 - different populations, and the ledger number is the one with real outcomes. ETF `adx-trend-scout` is near-passing (n=49, boot [-0.071, +0.800]) but not a pass. Bond is a 44/1 long-duration book, i.e. one trend bet, with DSR 0.056. |
| **T5 mean-reversion** | **UNTESTED** (no clean MR test) | The only MR-adjacent pass is forex `forex_rsi2_mean_reversion` (n=101, WR 0.238, PF 9.287) - a low-WR, fat-win profile, not a demonstrated MR edge. ETF `rs-breakout-scout` is a **breakout**, not MR. Equity `BB Revert` n=212 is NO_EDGE (avg +0.492, wilson_lo 0.461) and the pre-registered V6 Bollinger population in equity is n=73 NO_EDGE. Commodity's best MR candidate (GC=F, PF 2.34) is n=17. Bond's `rsi-divergence-scout` n=7 loses. No class ran a pre-registered MR test. |
| **T6 validation rigor** | **SUPPORTED** | It is the only thing in the scan that consistently *falsified* claims rather than producing them: bond PF 25.9 -> 1.094 (one +5% trade on n=8); futures PF 0.08 -> an event threshold in `tools/asset_class_edge_review.py:65` (PF 0.966 measured); ETF PF 0.19 -> 1.044 (not reproduced); equity "high WR + bad payoff" -> payoff 1.365 (the opposite asymmetry); forex confidence r=-0.198 -> +0.037; TRXUSDT 100% of PnL -> 15 picks. Five of the prior claims it touched did not survive. The DSR values (crypto 2.6e-25, equity forward 0.056, ETF 0.032, forex 0.009, commodity 0.0000, bond 0.056, futures 0.092) say the same thing quantitatively: no slice is distinguishable from noise. |

---

## Contradictions resolved

| # | prior claim | this scan | more likely true | why |
|---|---|---|---|---|
| 1 | `QUANT_EDGE_ANALYSIS_PER_ASSET_CLASS.md`: "100% of total PnL (-23,187%) comes from a single symbol (TRXUSDT); removing it, overall PnL drops to -1.5%" | TRX family is **15 picks** across three sources, WR 0.600, avg +1.063, INSUFFICIENT_N; the top symbol by abs PnL is UUSDT (326 picks, all losses, 4.3% share); ex-top-5 the class is avg -0.543 | **the scan** | The prior figure was a *sum of trade percentages* dominated by a handful of corrupted extreme rows (repo history shows TRX rows with -18,779%, -10,064% and a resolver-bug question). The scan deduplicates on `(symbol, direction, timestamp, source_system)`, removes 9 + 441 in-file exact dupes, and pools 5,432 rows: TRX is 0.3% of the population. A claim that one symbol is 100% of PnL cannot survive a 15-pick recount. The prior doc's *recommendation* (cap per-symbol concentration) is still sound, but its *measurement* was an artifact. |
| 2 | Equity prior: "high WR but negative payoff asymmetry" | pooled WR 0.492, avg win +6.242, avg loss -4.573, **payoff 1.365** | **the scan** | The claim is falsified on both halves: WR is 49.2% (not >50%) and payoff is >1 (winners are larger). It was likely measured on a different, more filtered cohort. The scan's n=3,307 with an explicit unit normalisation (fraction -> percent per source) is the larger, better-specified measurement. |
| 3 | ETF prior: "PF 0.19, dead class (n=20)" | PF **1.044**, n=650, WR 0.429, wilson upper bound 0.468, boot [-0.168, +0.271] | **the scan, with a caveat** | n=650 is 32x the prior sample; the 0.19 was a small-n artifact. But "not dead" is not "alive": the upper Wilson bound is below 0.50, the median pick loses 0.688, and 92% of rows are one producer. The honest verdict is **no edge demonstrated**, which is neither claim. |
| 4 | FUTURES prior: "PF 0.08, WR 5.9%, n=18, dead as a class" | after reclassification PF **0.966** (n=35 labelled) / 1.260 (n=14 residual); `0.08` is an **event threshold** in `tools/asset_class_edge_review.py:65`, not a profit factor | **the scan** | The `0.08` is traceable to code as an 8% move-over-10-days threshold. The prior report's own row also carried a contradicting "PF 1.09, n=52 (insufficient)". Neither the population nor the metric of the 0.08 claim is recoverable. The class is still INSUFFICIENT_N (n=14 kept), so nothing is promoted either way. |
| 5 | BOND prior: "PF 25.9, WR 57%, n=8" | pooled PF **1.094**, n=45, WR 0.444, boot [-0.235, +0.341], DSR 0.056 | **the scan** | 25.9 came from `futures_momentum` on n=8 with one +5% trade and no losses in the denominator; the same audit trail already contradicts itself (PF 51.85 n=7 vs PF 0.66 n=11). At n=45 with 4 ZN=F re-resolutions deduplicated (they would have tripled the rate-future losses), the class is a coin flip. |
| 5b | FOREX prior: "confidence anti-predictive, r=-0.198" | Pearson(confidence, pnl) = **+0.037** (n=344); high-conf cohort WR 0.246 but avg +0.052 | **neither, with a nudge to the scan** | The sign flipped but +0.037 is indistinguishable from 0. The honest reading is that confidence is **not predictive in either direction** for forex on this pool. The prior -0.198 was likely measured on a resolver-contaminated pool (the report notes the old source was "resolver-clean" at best); the scan uses 118 zero-PnL scratches as scratches and the protocol dedupe. |

A sixth, softer contradiction worth recording: `QUANT_EDGE_ANALYSIS` claimed EQUITY score>=50 + trust>=3 gives PF 2.62. The equity scan measures that cohort at n=43, PF 1.269 - directionally better than the rest (WR 0.512 vs 0.455) but the 2.62 is **not reproduced**; at n=119 the prior sample was ~3x larger than what the dashboard holds today.

---

## Two pre-registered pods

Exactly two, chosen for best evidence-per-cost, respecting the two-concurrent-pod limit from the
prior external review. All scans are read-only and paper-only; neither pod may place an order.

### Pod A - `forward_trust_gate`

| field | value |
|---|---|
| **hypothesis** | The trust tier (trust>=5) is a real cross-class quality signal, not ledger luck or one strategy's artifact. It is the only axis that passes in two classes and passes expectancy in two more. |
| **asset class** | Crypto and forex (the two classes where it clears both gates), with ETF/equity as secondary monitoring only. |
| **universe** | Crypto: all dashboard-emitted crypto picks carrying `trust_score`, from all sources. Forex: all G10 pairs carrying `trust_score`. No symbol or strategy exclusions - the exclusions are computed as robustness slices. |
| **entry / exit** | No new entries - the pod monitors already-emitted picks. Entry is the ledger entry; exit is the existing resolver's TP/SL/time exit, re-resolved **intrabar-true** from real OHLC bars. |
| **position sizing** | Paper only, flat 1 unit per pick, no leverage, no compounding. The pod measures edge, not returns. |
| **data required** | `dashboard_data.json` closed picks with `trust_score`; real OHLC bars for re-resolution (`tools/crypto_bars.py` for crypto; a G10 FX bar source for forex - **currently absent**, see Open data gaps); cost model for 2x fees/slippage. |
| **acceptance gates** | (1) n >= 100 intrabar-true closed picks per class; (2) PnL after **costs x2**; (3) **1-bar execution delay**; (4) Wilson lower bound > 50%; (5) bootstrap CI on mean PnL excludes 0; (6) >= 90 days forward paper; (7) benchmark-relative information ratio positive (BTC for crypto, a G10 carry basket or USD index for forex). Robustness: the result must still pass with the top strategy removed. |
| **kill criteria** | Fewer than 60 intrabar-true closes by day 90, OR wilson_lo <= 0.50 with boot_hi < +0.10 at day 90, OR the ex-top-strategy slice is NO_EDGE at n>=50, OR net-of-2x-costs mean turns negative. Any one kills it. |
| **expected cost** | Compute: low - bars are already cached for crypto; re-resolution is a batch job. Data availability: crypto high, forex low (no FX bar source in scope; `findforex2` holds only PHP/HTML). That asymmetry is why forex is a monitored leg, not the driver. |
| **why this and not the others** | Highest cross-class replication of any theory (T1, four classes) with the cheapest incremental data need. It beats the pods that would need new bar sources (bond, commodity, futures), and it tests a *mechanism* rather than one strategy. |

### Pod B - `short_ex_luxalgo`

| field | value |
|---|---|
| **hypothesis** | The crypto SHORT edge survives removal of its dominant strategy (`luxalgo_confluence`, 408 of 652 SHORT picks) once resolved intrabar-true. If it does, direction bias is a real edge; if it does not, the largest positive number in the scan was one strategy. |
| **asset class** | Crypto. |
| **universe** | All SHORT crypto picks from all sources, excluding `luxalgo_confluence`. n=217 today (WR 0.562, wilson_lo 0.496, avg +0.103). Also track the unexcluded SHORT book as a control. |
| **entry / exit** | Existing ledger entries; exits re-resolved intrabar-true. |
| **position sizing** | Paper, flat 1 unit, no leverage. |
| **data required** | The pooled crypto ledger (already assembled in the crypto report) plus OHLC bars from `tools/crypto_bars.py`; a 2x-cost model including short-side slippage. |
| **acceptance gates** | (1) n >= 100 intrabar-true; (2) costs x2; (3) 1-bar delay; (4) wilson_lo > 50%; (5) bootstrap CI excludes 0; (6) >= 90 days forward paper; (7) positive IR vs BTC long. Robustness: the pass must hold with `BTCUSDT` removed too. |
| **kill criteria** | At n>=100 intrabar-true, wilson_lo <= 0.50, OR net mean <= 0, OR the edge reappears only when `luxalgo_confluence` is re-included (that would confirm the concentration rather than refute it). |
| **expected cost** | Compute: low. Data: high (crypto bars available). |
| **why this and not the others** | It is the single largest positive effect in the scan (avg +0.593) and the single most fragile (one strategy carries 63% of it). Either outcome is highly informative and it costs one batch re-resolution. It ranks above the ETF `rs-breakout-scout` pod because that one is seed-boundary (boot_lo +0.002 / -0.003) and inside a class that is 92% one producer - its evidence-per-cost is worse. |

**Not chosen:** the equity S&P-500 forward rerun (highest information, but needs a 90-day forward
window and per-trade benchmark alignment - expensive), the commodity metals MR test (needs a
bar source that does not exist for `=F`), bond carry (n too thin), prediction-market NO-side
(no settled ledger, spread unmeasured). They are recorded in the class reports as V1/V-M1/V-B3/V2.

---

## What to stop

1. **Stop reporting PF without the loss denominator.** PF 25.9, 51.85 and 0.08 were all quoted as
   edges or disasters and all three were artifacts (one trade, no losses, or an event threshold).
   A PF must carry n and the number of losing trades.
2. **Stop treating confidence and the 0-100 score as quality signals.** Forex: confidence r=+0.037
   (nothing) and score>=50 n=19; crypto: score>=50 wilson_lo 0.499; equity: score>=80 empty. Trust
   is the only tier with cross-class separation.
3. **Stop counting duplicates as trades.** 441 kimi dupes, 626 kimi repeated emissions, 4 ZN=F
   re-resolutions, 25 multi_asset re-resolutions, 30 alpha_engine commodity repeats. Every one
   changed a headline number when removed.
4. **Stop promoting a class result that is one strategy or one source.** SHORT / luxalgo, forex
   trust / `forex-rsi-ema-scout`, ETF / kimi_riseoftheclaw, equity / the backtest.
5. **Stop calling zero-PnL force-closes losses or wins.** 73 `futures_momentum` scratches, 92
   commodity scratches, 118 forex scratches. They are neither, and counting them either way moves
   WR by several points.

---

## Open data gaps

- **Intrabar-true resolution does not exist in any class.** Every WR in all eight reports is a
  ledger WR. Bars are needed for crypto/equity/ETF (available), forex (no source), commodity and
  futures (no `=F` rows in `reports/forward_observations.jsonl`), bond (no bond rows).
- **Costs.** Not one PASS has been re-scored net of 2x fees/slippage. This is the largest single
  unmeasured item and it can only *reduce* the passing list.
- **Benchmark-relative returns.** No class aligned per-trade holding windows to a benchmark, so
  every positive mean is indistinguishable from beta. Equity (SPY +29.34%) and ETF (H-T3) are the
  clearest cases.
- **Prediction markets have no settled pick ledger.** n=0 closed picks; the 362-market calibration
  sample has no spread, and the two significant buckets are 2 of 10 at alpha .05.
- **Bond and futures are structurally thin** (n=45 and n=14) and the bond book is 44 long / 1 short.
- **Score/trust/confidence scales are not comparable across sources**, which is why every
  gating claim is dashboard-only and cannot yet be a class-wide statement.
- **Trust is populated on a minority of rows** (e.g. 52 of 180 commodity rows, with exactly two
  values), so the trust curve is a two-point comparison, not a curve.

---

## Least survivable number

**The crypto `trust>=5` PASS - n=170, WR 0.624, boot_lo +0.005.** It is the only population that
clears both gates across a non-single strategy, and it clears the expectancy gate by five
thousandths. It is dashboard-only, ledger-derived, gross of costs, and its ex-top-strategy version
already fails expectancy (CI [-0.055, +1.191]). Treat it as exploratory until Pod A reports.

[SRC: `updates/2026-12-03-extensive-scan-protocol.md` and the eight class reports, all recomputed
2026-12-03]
