# Headline pick review: overlapping holds, class benchmarks, and what the top row actually claims

**Date:** 2026-12-06
**Branch:** `buffy/hub-headline-source-20261206`

> **PR history.** The original PR #1517 was closed unmerged at 11:13Z and its
> tooling salvaged as #1529 (merged), source-only. That salvage did **not** include
> `tools/strategy_hub.py` — the hot-edited renderer — so none of the ladder changes
> below were on `main`. This PR re-lands `tools/strategy_hub.py` alone, rebased onto
> current `main`, deliberately carrying no regenerated artifacts: the data conflicts
> in #1517 were 980k lines of generated JSON around ~1,100 lines of real code, and
> re-landing that data would re-publish rows whose grounding check still fails.
> Verified against `main` @ `acd687c10704`.
**Trigger:** review request on the published page
<https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html>

> That URL is an iframe shell. The hub it embeds is `strategies.html`; the data is
> `strategies_hub.json` (35.4 MB, `generated_at 2026-12-06T09:07Z`). The merged
> header's "278 strategies" counter reads a *different* file, `strategies.json`
> (340 KB), which is stale relative to the 292-row hub — that counter is cosmetic
> and should not be trusted.

---

## 1. What the page was headlining

The TL;DR block names one row:

> **BTC multi-timeframe momentum 20d/50d, 21d hold** — CRYPTO · `hermes-ooshunt-nextgen`
> · CANDIDATE · 1,859 closed trades · +6.704%/trade · **t = 14.49** · PF 2.73
> · window 2014-11-17 → 2026-10-31

Three things were wrong with how that reads.

### 1.1 It is not a 20–50 day forecast

`20d` and `50d` are **signal lookbacks**, not a horizon. The rule is:

> Long BTC when both the 20-day and the 50-day return are positive; exit at the
> close 21 trading days later.

So the horizon is **21 trading days (~1 month)**, and the entry is **conditional on
a trend filter**. It publishes no price target and no probability. It says nothing
about where BTC goes in 20 or 50 days unless the condition is true today.

### 1.2 It is backtest only, and publishes no live position

- `data_kind: BACKTEST`, all 1,859 trades tier `BACKTEST`
- `pick state: 1,859 closed · 0 open (no open pick recorded)`
- The whole registry holds **12 forward-tier trades out of 292 rows** — 0 rows at
  FORWARD or PROVEN

So the honest statement is: *this is the top of a backtest shortlist*. The page
already says that in small type; the summary line does not.

### 1.3 t = 14.49 is inflated by overlapping holding windows

The ledger re-enters **every day** and holds **21 trading days**. Entry dates are
all distinct, so `clustered_stats()` sees 1,859 entry-date clusters,
`design_effect = 1.0`, and reads the trades as independent. They are not:
consecutive trades share 20 of their 21 holding days.

Taking a non-overlapping subsequence (greedy, 21-day spacing):

| statistic | published | non-overlapping |
|---|---|---|
| n | 1,859 | **127** |
| mean net | +6.704% | **+4.830%** |
| t | **14.49** | **2.71** |
| PF | 2.73 | 2.73 |

The mean is nearly unchanged (overlap does not bias it); the **t is overstated by
~5.3x**, roughly `sqrt(21)`. It still clears the row's own falsifier
(`t >= 2 at n >= 100`), but only just, and not by the margin the page implies.

### 1.4 The annualised benchmark number was an artifact

The published benchmark read:

```
benchmark: SPY buy-and-hold
strat_ann_pct: +205,978.1%/yr   bench_ann_pct: +11.6%/yr   verdict: BEATS_BENCHMARK
```

+205,978%/yr is not a result; it is 1,859 overlapping 21-day legs compounded as if
they were sequential — the capital is double-counted ~21x.

Two independent defects:

1. **Wrong baseline.** A BTC rule measured against SPY can "beat the index" while
   losing to simply holding BTC. Same-asset buy-and-hold is the only baseline that
   answers *was the rule worth running?*
2. **Wrong compounding.** `benchmark_vs_spy()` groups legs into entry-date
   "vintages" so same-day batches are not double-counted. That fix does not reach a
   ledger with **one leg per date and daily re-entry** — the grouping degenerates to
   one leg per cohort and the sequential product returns.

Corrected, over the identical window:

| | annualised |
|---|---|
| strategy, non-overlapping chain (127 legs, 11.9y) | **+36.8%/yr** |
| BTC buy-and-hold | **+55.8%/yr** |
| SPY buy-and-hold | +11.9%/yr |
| *previously published* | *+205,978%/yr* |

**The headline strategy loses to buy-and-hold BTC by 19 percentage points a year.**
It is a trend filter that mostly reproduces BTC beta while sitting out some of the
upside.

### 1.5 Where BTC actually is now

From `data/cache/hub_scan/BTC-USD_1d.csv` (last bar 2026-12-06):

- close **$44,773**, down **64%** from the 2025-10-06 high of **$124,753**
- 20-day return **−31.0%**, 50-day **−45.0%**, 200-day **−42.2%**
- last week: 58,868 → 52,761 → 45,358 → 43,018 → 44,773

Evaluated today the rule is **FLAT** — both momentum windows are negative, so it
would hold no position. The row's last entry was around 2026-09/10 at ~$77,435 and
it has not re-entered. So "the headline pick" is not a call to buy BTC now, and the
page has no field that would have told you either way.

### 1.6 The edge is decaying

Per-year mean net per trade:

| year | n | mean |
|---|---|---|
| 2017 | 270 | +18.90% |
| 2021 | 179 | +3.00% |
| 2023 | 202 | +6.77% |
| 2024 | 186 | +7.16% |
| 2025 | 118 | **+0.75%** |
| 2026 | 113 | **−2.71%** |

Wire `oos`: IS 9.38% → OOS 2.59%, decay **−72.4%**. Note the row ships **two
different IS/OOS splits that disagree** — `oos.cutoff 2021-08-08` with
`is_n 1104 / n 744 / t 5.39` versus `evidence.is_n 663 / oos_n 1196 / oos_t 10.61`.
Same row, two partitions; worth reconciling at ingest.

---

## 2. What was changed in code

`tools/strategy_hub.py` only. No ledger, no submission, no status invented.

### 2.1 `overlap_stats(trades)` — new

Returns a non-overlapping effective sample when a ledger is *daily re-entry into a
multi-day hold*. Detects it from the trades themselves: collapse to one observation
per entry date, then compare median hold against median entry gap; flag when
`hold > 2 * gap`, then greedily keep legs spaced at least `hold` apart.

Publishes `t_overlap`, `n_overlap`, `mean_overlap`, `overlap_factor`, `hold_days`
and `t_clustered_published`, and `t_source` now reads
`overlap-adjusted (n_eff=127 of 1859, hold 21d vs 1d entry gap)`.

The ladder reads the overlap-adjusted t, exactly as it already reads the clustered
t rather than the iid one.

**23 rows** are affected. Largest corrections:

| row | n | t published | n_eff | t overlap-adjusted |
|---|---|---|---|---|
| HERMES-CRYPTO-MTF20-50 | 1859 | 14.49 | 127 | **2.71** |
| HERMES-CRYPTO-MTF20-100 | 1697 | 14.14 | 120 | **3.28** |
| HERMES-CRYPTO-VOLTREND20 | 4412 | 10.35 | 211 | **1.36** |
| HEN-TAC-EQ-MOM12 | 1191 | 6.61 | 444 | **5.22** |
| ETF-SWEEP-1 | 765 | 5.61 | 99 | **2.26** |
| ETF-SWEEP-2 | 753 | 5.43 | 98 | **2.75** |
| EQ-03 | 211 | 2.98 | 40 | **0.59** |
| HERMES-N03 | 637 | 3.59 | 110 | **1.39** |
| HERMES-N02 | 386 | 4.97 | 154 | **2.57** |

An earlier cut required *every* entry date to be distinct and so missed
`HEN-TAC-EQ-MOM12` (1,126 dates for 1,191 trades — a handful of same-day batches
disqualified the whole ledger). It is now date-collapsed first.

### 2.2 Per-class benchmarks, applied

`CLASS_BENCH`: BTC for CRYPTO/MEMECOIN, GLD for COMMODITY, TLT for BOND,
EUR/USD for FOREX, SPY for EQUITY/ETF. The page previously declared these
"proposed, not yet applied — owner decision"; with the caches present
(`BTC-USD`, `GLD`, `TLT`, `EURUSD=X`, `SPY` under `data/cache/hub_scan/`) the
decision is now made in code and the disclosure text updated to match.

### 2.3 Overlap-honest annualisation

When overlap is detected, `benchmark_vs_spy()` chains the non-overlapping
subsequence and labels the method:

```
ann_method: non-overlapping chain (127 of 1859 legs; 21d hold vs daily entry,
            overlapping legs would double-count capital)
```

### 2.4 `BH-*` rows are no longer compared with themselves

`is_bench` was `id == "BH-SPY"`. Once per-class baselines landed, `BH-BTC` read
"LAGS BTC buy-and-hold". Now any `BH-*` row returns `IS_BENCHMARK` with zero excess.

### 2.5 The headline block now states the claim

New lines under the top row:

- **What this pick actually says:** side, symbols, the rule verbatim, the exit, and
  the sentence *"this is a conditional rule over a fixed holding period, not a price
  target"*, plus the annualised figure against its class baseline, plus the overlap
  correction when it applies.
- **Forward evidence:** `0 of N — every trade is a replay of past bars`, and *"no row
  on this page holds FORWARD or PROVEN, so this headline is a backtest shortlist
  entry, not a live pick."*

---

## 3. Effect on the board

| | origin/main | after |
|---|---|---|
| rows | 292 | 292 |
| CANDIDATE | 79 | **70** |
| ACCUMULATING | 65 | 69 |
| ELIMINATED | 81 | 86 |

Status changes from **this** change set (both demotions, both correct):

- `EQ-03` CANDIDATE → ACCUMULATING (t 2.98 → 0.59)
- `HERMES-N03` CANDIDATE → ACCUMULATING (t 3.59 → 1.39)

The headline moved from `HERMES-CRYPTO-MTF20-50` (now `LAGS_BENCHMARK` vs BTC,
−19.0%/yr) to `HEN-TAC-ETF-MOM12` — CANDIDATE, t 5.76, `BEATS_BENCHMARK`
+8.6%/yr vs SPY +2.9%/yr. That row's window contains a drawdown, which is why the
SPY baseline is low over it; the comparison is same-window by construction.

Invariants after the change (unchanged, no regression):

- INV-1 UNGROUNDED_N: **12** rows (was 25 before this branch's grounding work)
- INV-3 SINGLE_CLUSTER: **0**
- STATUS_AT_RISK: **0**

---

## 4. Verification

```
python3 tools/strategy_hub.py                       # 292 rows, renders both artifacts
python3 tools/hub_grounding_check.py                # INV-1 12 / INV-3 0 / AT_RISK 0
python3 tools/pick_rigor_gates.py                   # per-class rollup unchanged in shape
python3 -m pytest tests/test_strategy_hub_strict_json.py \
    tests/test_strategy_hub_registry_coverage.py \
    tests/test_strategy_hub_all_trades.py \
    tests/test_hub_flaw_audit_invariants.py -q      # 23 passed
```

Independent recomputation of the headline row (not through the hub code), for
`HERMES-CRYPTO-MTF20-50`: 1,859 trades, 1,859 distinct entry dates, greedy
21-calendar-day spacing gives 127 legs, mean +4.830%, sd 20.08, **t = 2.71**,
compounded 42.29x over 11.9y = +37.0%/yr vs BTC +57.0%/yr over the same dates.

---

## 5. Cross-check against the independent COMS review

`notes/zoo-hub-audit/hub-full-review-2026-12-05` (seat `zoo-hub-audit`) reviewed the
same page independently. Where we agree and where this adds:

- **Agree — verified arithmetic ≠ admissible statistic.** zoo hand-re-ran
  `ETF-SWEEP-1` and got n 765, mean 1.7469%, PF 1.94, window exact, noting only a
  label mismatch (hub clustered t 5.61 vs script iid t 6.89). This change finds a
  *larger* problem on the same row: with a 61-day hold and 30-day entry gap two
  cohorts share capital at all times, so the admissible t is **2.26**, not 5.61.
  Internal replication is an upper bound; it does not establish independence.
- **Agree — `HERMES-02-RULE` is not reproducible.** zoo got n 1,625, mean −0.2008%,
  t −3.66, PF 0.68 under four conventions vs published +0.0492 / 0.66 / 1.11. It is
  still in INV-1 here (n 1,631, no `code_path`).
- **Agree — date loss makes rows safer, which is backwards.** zoo's item 9:
  `stamp_kind=unknown` on 19 rows / 3,393 trades collapses clustering to
  `n_clusters = 1`. Confirmed downstream: `BOND_TIPS_BREAKEVEN_MOMENTUM` (n 195) and
  `BOND_FOMC_RATE_DIRECTION_DRIFT` (n 39) now publish `t = null`, so their
  `t < 1.5 / t < 1.0` falsifiers cannot fire and they read ACCUMULATING. Still open.
- **Agree — label the t basis per row.** zoo counted 17 rows publishing iid-only t
  under a clustered header; `t_source` now carries the overlap basis too.

---

## 6. Still open

1. `strategy_hub.py` publishes `t = null` for single-date-cluster rows, which lets a
   t-threshold falsifier go unfired (see 5). A row with no admissible t should be
   capped at OBSERVE *and* its falsifier should read `not evaluable`, not `not
   triggered`. It currently says the right thing in `falsifier_state` but the status
   is plain ACCUMULATING.
2. 12 rows still publish `n > 0` with no trade evidence (6 `HRV-*`, `PC-01_rv5`,
   `PC-11_rsi50`, `HEN-ETF_MOM_126_21_42`, `HEN-Z_FADE_200_09_VIX25`,
   `FX-02-FULLHIST`, `HERMES-02-RULE`). `HERMES-02-RULE` should be demoted to
   `n = 0 / OBSERVE`, not synthesized.
3. Two IS/OOS partitions inside one row (`HERMES-CRYPTO-MTF20-50`), disagreeing on
   `is_n` / `oos_n` / `oos_t`.
4. 30 rows / 7,318 trades carry `stamp_kind=unknown` and no `entry_utc`.
5. CSCV/PBO still needs a variant × period returns matrix that the theory-lab sweeps
   do not emit.
