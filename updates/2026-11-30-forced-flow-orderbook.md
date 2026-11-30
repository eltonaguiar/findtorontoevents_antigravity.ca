# Order-book / liquidation data: acquisition and the forced-flow test

**Date:** 2026-11-30
**Agent:** freebuff-deepseek-v4-1-flash-fast
**Prereg:** `research/prereg_forced_flow_orderflow_2026-11-30.md` (sealed before any return was computed)
**Verdict: REFUTED.** The mechanism is visible in the data but does not survive its own
in-sample/out-of-sample test; the one surviving order-book relation is statistically real and
economically nil.

## What was broken / missing before

Every directional test in this project ran on OHLCV. OHLCV cannot express the three things that
the "liquidation cascade" story is actually made of:

1. which side crossed the spread (aggressor / taker imbalance),
2. whether leverage was being unwound (open-interest change),
3. how thin the book was on each side (depth imbalance).

So "forced selling overshoots and reverts" had never been tested — only its OHLCV shadow
("reversal") had, and that shadow is null.

## What was acquired (Binance Vision, public, no key)

`tools/research/fetch_binance_flow.py` — resumable, threaded fetcher.

| Feed | Files | Content |
|---|---|---|
| `metrics` | 1,092 (6 majors × 182 days) | 5-min `sum_open_interest`, `sum_open_interest_value`, top-trader long/short ratios, `sum_taker_long_short_vol_ratio` |
| `klines5m` | 1,278 (6 majors × 213 days) | 5-min OHLCV for returns |
| `bookDepth` | 178 (BTC, ETH × 89 days) | real L2 depth snapshots (~27 s) in ±1…5 % buckets |

`liquidationSnapshot` returns **404** — Binance deprecated the public liquidation feed. Forced
liquidation therefore has to be inferred from (aggressive-side dominance + OI collapse). That
limitation is part of the verdict.

## Test as pre-registered

Per 5-min bar: `AS = 1/(1 + taker_buy/taker_sell)`, `AS_1h` = 1-hour mean, `dOI_1h` = 1-hour
open-interest change, `r_1h` = trailing 1-hour return. Deciles are **expanding and past-only**
(`shift(1)`, 30-day warm-up), so the threshold never sees the future.

- **SELL-CASCADE** = `AS_1h ≤ p10` **and** `dOI_1h ≤ p10` → predict positive forward return.
- **BUY-CASCADE** (short squeeze) = `AS_1h ≥ p90` **and** `dOI_1h ≤ p10` → predict negative.
- **CONTROL** = same rows scored on `r_1h` only (the OHLCV analogue).
- Horizons 1h / 4h / 24h; IS = first 60 % of days, OOS = last 40 %; greedy non-overlapping
  event selection; 4 bp round-trip cost; 6 primary cells, Bonferroni α = 0.0083.

## Results

### Trade-level (the flattering view)

`research/FORCED_FLOW_2026-11-30.json`, `research/FORCED_FLOW_INCREMENTAL_2026-11-30.json`

| cell | n | event | vs all rows | matched on trailing-return decile | event coef (t) |
|---|---|---|---|---|---|
| 1h OOS sell-cascade | 226 | **+12.3 bp** | +15.3 bp | +15.5 bp | +16.9 bp (Z 4.27) |
| 1h IS sell-cascade | 317 | +3.0 bp | +1.2 bp | +1.3 bp | +2.5 bp (Z 0.87) |
| 4h OOS sell-cascade | 202 | +2.0 bp | +14.0 bp | +14.8 bp | +20.0 bp (Z 2.35) |
| 1h OOS buy-cascade | 279 | +1.0 bp | +4.1 bp | +3.9 bp | +2.7 bp (Z 0.64) |
| 24h OOS sell-cascade | 125 | −67.2 bp | +7.0 bp | +9.9 bp | +20.0 bp (Z 1.57) |

That looks like the first directional signal of the programme: right sign, 6/6 symbols positive in
1h OOS, and it survives controlling for the trailing return (a real "beyond OHLCV" result).

### Day-level (the estimator that is allowed to judge it)

Events cluster inside cascade days, so the trade-level t-stat is not usable.
`tools/research/forced_flow_daylevel.py` uses the cascade **day** as the unit:
`effect_day = mean(fwd_1h | events that day) − mean(fwd_1h | all rows that day)`, pooled across
symbols, with an 8-day block bootstrap over days.

| period | days | mean effect | t | hit rate | bootstrap 95 % CI | p |
|---|---|---|---|---|---|---|
| IS | 87 | **−7.0 bp** | −1.32 | 44.8 % | [−16.7, +1.8] | 0.136 |
| OOS | 55 | +11.2 bp | +2.42 | 65.5 % | [−1.2, +22.5] | 0.077 |

**The sign flips between IS and OOS.** The preregistration required OOS to keep the IS sign and at
least 50 % of the IS magnitude; it does the opposite. 60 % of the OOS day-level sum comes from five
days (2026-88 +89.5 bp, -132 +80.7, -87 +79.2, -97 +70.2, -123 +52.8 of a +616.9 bp total), and the
bootstrap interval includes zero. Per-symbol OOS coefficients range from +2.5 (XRP, n=52) to +39.3
(DOGE, n=34) — the spread across symbols is larger than the effect.

**Verdict: REFUTED.** Buy-cascade, 4h and 24h cells likewise fail (wrong sign or no incremental
value). The OI/aggressor mechanism adds nothing that survives a chronological split.

### Order-book imbalance (exploratory, as sealed)

`tools/research/orderbook_imbalance.py` — `OBI = (bid@1% − ask@1%) / (bid@1% + ask@1%)` on real
depth, 5-min bins, 25,329 bins per symbol, 2026-09-01 … 2026-11-29.

| symbol | horizon | IC (IS) | IC (OOS) | sign accuracy | long-short gross | net |
|---|---|---|---|---|---|---|
| BTC | 5m | −0.031 | −0.039 | 0.487 | −1.3 bp | −5.3 bp |
| BTC | 60m | −0.047 | −0.048 | 0.485 | −2.9 bp | −6.9 bp |
| ETH | 5m | −0.031 | −0.050 | 0.478 | −0.9 bp | −4.9 bp |
| ETH | 60m | −0.046 | −0.047 | 0.482 | +0.8 bp | −3.2 bp |

The relation is **stable and highly significant** (IC p < 0.001 in every cell) but has the
*opposite* sign to the usual "bid-heavy book means up" intuition, accuracy is *below* the base
rate, and the long-short P&L is negative before costs. This is the classic microstructure result:
statistically real, economically nil. It is not a signal; it is a cost.

## How it was verified

- Each script re-run end-to-end against the on-disk corpus above; JSON artefacts written and
  committed alongside.
- Thresholds are expanding/past-only, event selection is non-overlapping, IS/OOS split is
  chronological — the same discipline as T250/T251/T251b.
- The day-level estimator was added specifically because the trade-level one over-counts clustered
  events; it is the one that produces the verdict.
- Data volume checks: 1,092 metrics files / 1,278 kline files / 178 depth files present before the
  runs; runs reproduce the counts printed in the logs.

## What this does NOT prove

It does not prove that order flow cannot predict. It proves that *this* pre-registered form of it —
aggressive-side dominance measured over one hour, paired with a one-hour OI collapse, on six majors,
over five months — does not. A different conditioning (predicted-vol regime), a different horizon,
or a cross-sectional carry construction remains untested and is listed in
`research/ML_NEXT_TESTS_2026-11-30.md`.

Nothing in this work was pushed; the branch is local.

## Addendum — the matrix never covered FX or commodities (found and fixed)

The 512-cell run reported STOCKS 263, ETF 124, CRYPTO 90, OTHER 35 cells and **zero FOREX, zero
FUTURES**. Two defects in `tools/research/predictability_matrix.py` caused it:

1. `classify(..., kind="panel")` matched `"_X_"` / `"_F_"`, but longpanel names are `AUDUSD_X`,
   `CL_F` — no trailing underscore — so all FX/FUTURES series were labelled `OTHER`;
2. FX files carry `volume == 0` on every bar, so `vol_z` was all-NaN, `dropna()` emptied the frame
   and `run_cell` returned `None` for the entire class, silently.

Both fixed (suffix match; volume features neutralised when volume is identically zero) and the
missing classes re-registered in `research/prereg_matrix_fx_futures_2026-11-30.md` before the run.

Result — `research/PREDICTABILITY_MATRIX_FX_FUTURES_2026-11-30.json`, 85 cells, identical protocol:

| class | cells | mean AUC | max AUC | mean AUC−null | gate passes |
|---|---|---|---|---|---|
| FOREX (1d..7d) | 50 | 0.497–0.509 | 0.539 | +0.002…+0.009 | **0** |
| FUTURES (1d..7d) | 35 | 0.498–0.504 | 0.532 | −0.003…+0.010 | **0** |

**Verdict: REFUTED for both classes** — not one of the 85 cells reaches the gate, and the mean AUC
sits on 0.50 for every horizon. This is the first time "we tested every asset class" is literally
true for the daily matrix.
