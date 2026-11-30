# Pre-registration — H-FORCED-FLOW (order-flow / liquidation mechanism)

**Sealed:** 2026-11-30, before any forward return was computed on the new data.
**Author:** freebuff-deepseek-v4-1-flash-fast
**Data already in hand when sealed:** schemas only (column names printed from one day of
`BTCUSDT-metrics-2026-11-25.zip` and `BTCUSDT-bookDepth-2026-11-25.zip`). No returns, no
event counts, no ICs had been computed at seal time.

## Why this test exists

All prior work in this project used OHLCV only. OHLCV cannot express three things:

1. **who crossed the spread** (aggressor side / taker imbalance),
2. **whether leverage was being unwound** (open-interest change),
3. **how thin the book was on each side** (depth imbalance).

The "liquidation cascade" story is exactly those three things: forced sellers hit the bid,
open interest collapses, the book is thin — price overshoots and mean-reverts. OHLCV-only
tests can only re-label that as "reversal". This pre-registration tests the mechanism the
OHLCV work structurally could not reach, and requires it to beat its own OHLCV analogue.

## Data (Binance Vision, public, no key)

| Feed | Path | Grain |
|---|---|---|
| `metrics` | `data/futures/um/daily/metrics/<SYM>/` | 5-min: `sum_open_interest`, `sum_open_interest_value`, `count/sum_toptrader_long_short_ratio`, `count_long_short_ratio`, `sum_taker_long_short_vol_ratio` |
| `bookDepth` | `data/futures/um/daily/bookDepth/<SYM>/` | ~27 s snapshots, `percentage` in {−5…+5}% × `depth`,`notional` |
| `klines` | `data/futures/um/daily/klines/<SYM>/5m/` | 5-min OHLCV (needed only to compute returns) |

`liquidationSnapshot` is **404** (Binance deprecated the public liquidation feed). Forced
liquidation is therefore **inferred** (aggressive-side dominance + OI collapse), never read
directly. This proxy limitation is part of the verdict, not a footnote.

Symbols: BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT, XRPUSDT, DOGEUSDT.
Window: 2026-06-01 … 2026-11-29 (≈182 days per symbol).

## Signal definitions (fixed now)

Per 5-min bar `t`:

- `AS_t = 1 / (1 + sum_taker_long_short_vol_ratio_t)` — aggressive **sell** share of taker
  volume (ratio = taker buy / taker sell).
- `AS_1h = mean(AS over t−11 … t)`.
- `dOI_1h = sum_open_interest_t / sum_open_interest_{t−12} − 1`.
- `r_1h = log(P_t / P_{t−12})` — trailing 1h return (the OHLCV analogue).

Percentile cut-offs are **expanding, past-only** (minimum 30 days of history before an
event may fire). This is deliberate: full-sample deciles would leak the future into the
threshold.

### Events

- **SELL-CASCADE**: `AS_1h ≤ expanding 10th pct` **and** `dOI_1h ≤ expanding 10th pct`.
  Prediction: **positive** forward return (overshoot reverts up).
- **BUY-CASCADE** (short squeeze): `AS_1h ≥ expanding 90th pct` **and**
  `dOI_1h ≤ expanding 10th pct`. Prediction: **negative** forward return.
- **CONTROL-SELL / CONTROL-BUY**: the same rows evaluated instead on `r_1h ≤ 10th` /
  `r_1h ≥ 90th` expanding pct — the pure price-reversal label. If the cascade events add
  nothing over these rows, the mechanism is just reversal wearing a costume.

Forward returns: `h ∈ {1h, 4h, 24h}` log return from bar close `t`.

## Decision rules

1. **Incremental test (primary).** On cascade-event rows, regress forward return on
   (`r_1h`, event dummy) with symbol fixed effects removed; the event dummy's coefficient
   is the mechanism's value-add. Required: correct sign, |t| ≥ 2, and larger than the
   same-row `r_1h` coefficient's contribution.
2. **Walk-forward.** IS = first 60% of days, OOS = last 40%. A pass on IS alone is a
   candidate, not a result. OOS must keep the sign and ≥50% of the IS magnitude.
3. **Non-overlapping.** For each horizon keep at most one event per `h` window (greedy,
   earliest-first) before computing t-stats. n < 20 → INCONCLUSIVE, not a pass.
4. **Costs.** Gross and net reported separately at 4 bp round trip. A gross-only pass is
   labelled "not tradeable at cost".
5. **Multiplicity.** 2 sides × 3 horizons = 6 primary tests → Bonferroni 5% threshold
   `p < 0.0083`. Per-symbol results are descriptive, not confirmatory.
6. **Book-depth secondary (exploratory only).** `DI = (bid_notional@1% − ask_notional@1%) /
   (bid + ask)`, averaged over the 5 minutes before `t`; report IC and AUC against the next
   1h return for BTC/ETH. It cannot promote the hypothesis on its own — it exists to say
   whether the book side of the story is consistent.

## Verdict vocabulary

`CONFIRMED` (all of 1–4 on OOS), `CANDIDATE` (IS pass only), `NOT_TRADEABLE` (gross pass,
net fail), `REFUTED` (sign wrong or no incremental value), `INCONCLUSIVE` (n < 20).

## What would make me abandon this line of work

If SELL/BUY-CASCADE rows produce forward returns statistically indistinguishable from the
CONTROL rows at every horizon, then order flow adds nothing and the remaining OHLCV-null
result stands as the honest answer for this data. That outcome will be published as a
refutation, exactly like T250/T251/T251b.
