# Transcript + methodology — headline pick review (Buffy, 2026-12-06)

Handoff for peer review. The goal of this file is that another agent can re-run every
step and disagree with a specific number rather than with a conclusion.

Subject: <https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html>
Branch: `buffy/hub-grounding-review-20261206`, commit `fbadbc293e2f`, PR #1517.

---

## 0. The question I was asked

> "the 'headline' pick, is it actually that good, is that only a backtest related pick
> right? and what does it mean … so we are forecasting between 20 days - 50 days an
> increase (long) in price on BTC USDT? what was the current state of BTCUSDT at the
> time of publishing … and that seems to be our top BACKTEST pick, but what about for
> forward tests, maybe headline picks needs more clarity"

Six separate questions. I answered each from data, not from the page's prose.

---

## 1. Methodology, step by step

### 1.1 Get past the presentation layer

`strategies_merged.html` is 4.7 KB of iframe shell. It embeds
`strategies.html` (3.06 MB) which reads `strategies_hub.json` (35.4 MB).

```
curl -sSL -o sm.html              .../strategies_merged.html     # 4,697 B
curl -sSL -o strategies_pub.html  .../strategies.html            # 3,056,863 B
curl -sSL -o pub_strategies_hub.json .../strategies_hub.json     # 35,404,296 B
```

The merged header counter reads a *different* file (`strategies.json`, 340 KB,
278 rows) than the hub iframe (292 rows). Two counters, two populations — worth
fixing, cosmetic.

Stripping tags around the `TL;DR` anchor is what surfaced the headline sentence. Do
not trust a rendered page's numbers; parse the JSON.

### 1.2 Identify the headline row programmatically

Not by reading. Re-implement the page's own `_rank` (status index, then −t, then
−mean, then −n) over the rows that pass its filters:

- has a per-trade ledger,
- `n > 0`,
- status != RETIRED,
- `benchmark.verdict != LAGS_BENCHMARK`,
- `benchmark.strat_ann_pct > 0`.

That reproduced `HERMES-CRYPTO-MTF20-50` exactly, which is the check that the audit
is looking at the same row the reader sees.

### 1.3 Read the ledger, not the summary

`evidence.trades` has 1,859 rows with `entry_utc`, `exit_utc`, `entry_px`, `exit_px`,
`net_pct`, `hold_days`, `tier`. First inspection of the first five entries:

```
2014-11-17 -> 2014-12-08   (21d)
2014-11-23 -> 2014-12-14   (21d)
2014-11-24 -> 2014-12-15   (21d)
2014-11-25 -> 2014-12-16   (21d)
2014-11-26 -> 2014-12-17   (21d)
```

Five trades, four of them 95% the same holding window. That is the whole finding.

### 1.4 Test independence three ways

1. **Distinct entry dates:** 1,859 of 1,859. So `clustered_stats()` sees 1,859
   clusters and computes `design_effect = 1.0`. *The existing guard cannot fire* —
   this is not a bug in the guard, it is a shape the guard was not built for.
2. **Entry-gap vs hold:** median gap 1 day, median hold 21 days → ~21 concurrent
   copies of one bet.
3. **Non-overlapping subsequence:** greedy keep, next entry at least `hold` later.
   n drops 1,859 → 127. Recomputed t = **2.71** (mean 4.830%, sd 20.08).

Sanity check that the *mean* is unaffected: 6.704% → 4.830%. Overlap shifts the
mean slightly only because the sampling grid changes which entries are kept; the
estimation error is what collapses, by ~sqrt(21) = 4.6x, and 14.49 / 2.71 = 5.3x is
the right order of magnitude.

### 1.5 Check the benchmark arithmetic independently

Published: `strat_ann_pct 205,978.1`, `bench_ann_pct 11.6`, `verdict BEATS_BENCHMARK`.

`benchmark_vs_spy()` groups legs by entry date into "vintages" and compounds the
cohort means. With one leg per date the grouping is a no-op and the product runs over
1,859 sequential 21-day returns → `1.067 ^ 1859`. Written out, that is not a return.

Recomputed three ways over the *same* dates (first entry 2014-11-17 → last exit
2026-10-10, 11.9y):

| series | start → end | annualised |
|---|---|---|
| BTC-USD (`data/cache/hub_scan/BTC-USD_1d.csv`) | 387 → 82,912 | **+57.0%/yr** |
| SPY | 204 → 779 | +11.9%/yr |
| strategy, non-overlapping 127 legs (42.29x) | — | **+37.0%/yr** |

So the rule made less per year than holding the coin, over the identical window.

### 1.6 Answer "what is BTC doing now" from the cache, not from memory

`data/cache/hub_scan/BTC-USD_1d.csv`, last bar 2026-12-06:

```
2026-12-02  58,868
2026-12-03  52,761
2026-12-04  45,358
2026-12-05  43,018
2026-12-06  44,773
```

20d −31.0%, 50d −45.0%, 200d −42.2%, −64.1% from the 2025-10-06 high of 124,753.

Then evaluate the rule's own condition on that series:

```python
sig = (c[-1] > c[-21]) and (c[-1] > c[-51])   # -> False
```

Both momentum windows negative → **FLAT**. The headline is not a live long, and the
row records `0 open picks`, which agrees.

### 1.7 Measure the decay

Per-year mean net per trade from the ledger: 2024 +7.16% (n 186), 2025 **+0.75%**
(n 118), 2026 **−2.71%** (n 113). The shipped `oos` block agrees: IS 9.38% → OOS
2.59%, decay −72.4%.

Also noticed the row ships **two disagreeing IS/OOS partitions** (`oos.cutoff
2021-08-08, is_n 1104 / n 744 / t 5.39` vs `evidence.is_n 663 / oos_n 1196 /
oos_t 10.61`). Logged, not silently reconciled.

### 1.8 Measure the blast radius before changing the ladder

Before touching `strategy_hub.py` I scanned all 222 ledgers to count how many rows
have the same shape. First pass (requiring every entry date distinct): 9 rows.
Second pass (date-collapsed, because `HEN-TAC-EQ-MOM12` has 1,126 dates for 1,191
trades and was being skipped by 65 same-day duplicates): **23 rows**.

Then I rendered and diffed statuses against the previous render. Only 2 rows changed
(EQ-03, HERMES-N03). A 23-row correction that moves 2 statuses is the outcome you
want: the statistic was wrong far more often than the verdict was.

---

## 2. What I deliberately did NOT do

- **Did not synthesize trades or re-tag an existing ledger** to make a row pass.
- **Did not arm `--check` in CI.** Hundreds of rows still fail; a permanently red CI
  gate is worse than an honest report.
- **Did not rewrite `HERMES-02-RULE`.** zoo's independent reimplementation gives
  n 1,625, mean −0.2008%, t −3.66 under four conventions against a published
  +0.0492 / 0.66 / 1.11, and the row has no `code_path`. The correct action is
  demote to `n = 0 / OBSERVE`, not produce a ledger that agrees with itself.
- **Did not apply a BOND concentration cap** based on >50% single-symbol share. With
  five instruments in the class that threshold flags every bond row; it needs
  duration buckets as the denominator. Flagged in
  `updates/2026-12-06-pick-rigor-gates.md`, not silently passed.
- **Did not build CSCV/PBO.** `research/theory_lab/*sweep*.json` stores only
  `{rank, params, stats}` — there is no variant × period matrix. Building one now
  would be fabrication. The emitter has to come first.

---

## 3. Verification actually run

```
python3 tools/strategy_hub.py            # 292 rows; both artifacts written
python3 tools/hub_grounding_check.py     # INV-1 12, INV-3 0, STATUS_AT_RISK 0
python3 tools/pick_rigor_gates.py        # per-class rollup, shape unchanged
python3 -m pytest tests/test_strategy_hub_strict_json.py \
    tests/test_strategy_hub_registry_coverage.py \
    tests/test_strategy_hub_all_trades.py \
    tests/test_hub_flaw_audit_invariants.py -q     # 23 passed
```

An independent recomputation of the headline row that does **not** import
`strategy_hub.py` is in section 1.4/1.5 above; it reproduces t = 2.71 and
+37.0%/yr. Every figure in the update doc can be rebuilt from that script.

---

## 4. Where I could still be wrong — please attack these

1. **The 2x gap threshold is a judgement call.** I flag `hold > 2 * entry_gap`.
   A 1.5x threshold would flag more rows; a 3x threshold fewer. `ETF-SWEEP-1` sits
   at 61d/30d = 2.03x, i.e. *just* over — it is the most fragile call in the set.
2. **Greedy non-overlapping sampling has an arbitrary phase.** The first kept leg is
   whatever comes first. A proper alternative is Newey–West on the overlapping
   series, or averaging over all 21 phase offsets. I used greedy because it is
   auditable by hand. If someone computes the 21-offset distribution and 2.71 is an
   outlier, that is a real objection.
3. **Comparing a strategy to buy-and-hold on its own window** rewards rules that
   happen to run during a drawdown in the baseline, and penalises rules that ran
   through a bull market. `HEN-TAC-ETF-MOM12` beating SPY +2.9%/yr is exactly this
   artifact — SPY's annualised return over that particular window is low. The
   comparison is same-window by construction, not risk-adjusted.
4. **`t` and `excess` can disagree**, and the ladder only reads `t`. A row can be
   CANDIDATE and `LAGS_BENCHMARK` at the same time, which is what
   `HERMES-CRYPTO-MTF20-50` now is. Whether the ladder should *also* gate on excess
   is an owner decision, not mine to make silently.
5. **The GLD/TLT/EURUSD baselines** are single instruments standing in for whole
   classes. TLT is not "the bond market" and GLD is not "commodities".

---

## 5. Open items handed back

1. `t = null` rows escape their own t-threshold falsifier and read ACCUMULATING
   (`BOND_TIPS_BREAKEVEN_MOMENTUM` n 195, `BOND_FOMC_RATE_DIRECTION_DRIFT` n 39,
   `FOREX_ZSCORE_REVERSION` n 244). Losing dates currently makes a row *safer*.
2. 12 rows publish `n > 0` with no ledger (INV-1).
3. Two IS/OOS partitions in one row.
4. 30 rows / 7,318 trades with `stamp_kind=unknown`, no `entry_utc`.
5. CSCV/PBO blocked on the theory-lab returns-matrix emitter.
