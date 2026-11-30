# Paper book: vol-target sizing wired in, and what it did to Sharpe / MDD (2026-11-30)

## What was asked

Wire the vol-target sizing rule into the paper book (sizing, never pick selection) and
compare its paper Sharpe / MDD against the flat-size book.

This closes IT-33 in `research/ML_NEXT_TESTS_2026-11-30.md`.

## What changed

**`paper_trading/vol_sizing.py` (new).** Returns the multiplier the paper book applies to a
pick's notional:

    w = clip(expanding_median_HAR_forecast / forecast, 0.5, 1.5)

`forecast` is a causal HAR OLS on daily bars predicting next-day `|return|`, refit every 30
bars with a 1-bar purge — the same implementation that produced the vol-target overlay
numbers, imported from `tools/research/vol_target_overlay.py` rather than re-derived. Row
`t`'s weight is decided from data through the close of `t-1`, so a trade opened on day `t`
never sees day `t`'s close. Anything missing, short or stale returns **1.0**, never a
"risk signal": 11 of the paper book's 20 symbols have no cached price history and therefore
size neutrally. `PAPER_VOL_TARGET=0` kills the overlay.

**`paper_trading/portfolio_manager.py`.** `_try_open_position` multiplies `position_usd` (after
the 10 % symbol cap, before the cash check) by the multiplier, recomputes `shares`, logs the
prediction and stamps `vol_mult` on the entry event. Selection, direction, TP and SL are
untouched — only notional moves.

**`tools/research/vol_target_overlay.py`.** The weight path was extracted into a reusable
`causal_har(px, cost_bp, floor, cap)`; `overlay()` now calls it. Re-running the overlay
reproduces the earlier numbers digit-for-digit (SPY Sharpe +0.49→+0.60, MDD −59.6→−50.8 %;
BTC +0.55→+0.49, −88.6→−79.5 %), so the refactor is behaviour-preserving.

**`tools/research/paper_vol_target.py` (new).** Replays a trade log three ways — flat, vol-target,
and vol-target rescaled to the flat book's mean exposure (so the risk *shaping* is separated
from the change in average exposure). Capital base is peak concurrent notional, so the equity
curve is an unlevered book. Reports day-level block-bootstrap CIs and a placebo that shuffles
the multipliers across trades.

## The comparison

**Paper book itself** — 34 closed trades, 2026-03-05 → 2026-03-06, peak concurrent notional
$27,000, coverage 21/34 trades (61.8 %), multipliers 0.84–1.21 (mean 0.983):

| book | P&L |
|---|---|
| flat | −$1,244.45 |
| vol-target | −$1,243.35 |
| vol-target, exposure-matched | −$1,265.32 |

**No Sharpe or MDD exists for the paper book.** Its entire closed-trade log spans 33 hours, so
the daily return series has two observations and `perf()` correctly refuses to annualise them.
Sizing made no difference there (mean multiplier 0.98) because the book was not diversified in
time or symbol — it was 34 correlated crypto trades on one bad day.

**Forward ledger** — the statistically usable proxy for the same book:
`reports/forward_observations.jsonl`, 430 resolved trades, 164 calendar days,
2026-06-08 → 2026-11-18, peak concurrent notional $106,000, coverage 242/430 (56.3 %),
multipliers 0.60–1.50 (mean 1.068), 71 shrunk / 169 grown:

| book | ann. ret | vol | Sharpe | Sortino | MDD | Calmar |
|---|---|---|---|---|---|---|
| flat | +2.69 % | 1.21 % | **+2.20** | +4.34 | **−0.47 %** | +5.68 |
| vol-target | +3.22 % | 1.32 % | **+2.41** | +5.23 | **−0.44 %** | +7.34 |
| vol-target, exposure-matched | +3.01 % | 1.23 % | +2.41 | +5.23 | −0.41 % | +7.34 |

- **ΔSharpe +0.213** (exposure-matched identical — Sharpe is scale-free, so this is a
  weighting effect, not leverage). Bootstrap 95 % CI **[−0.012, +0.580]**, P(improves) = 0.97.
- **Placebo:** shuffling the multipliers across the same trades 500 times gives mean ΔSharpe
  −0.021 with p95 +0.190. The observed +0.213 beats 96 % of those draws (**p = 0.038**).
- **ΔMDD +0.04 pp**, bootstrap CI [−0.05, +0.09], P(shallower) = 0.52 — and chance alone moves
  this book's MDD by up to 0.19 pp under the placebo. **The MDD claim does not survive.**
- Where the money moved: calm tercile +$77, mid +$164, volatile **+$2**. The rule earns its
  keep by over-weighting quiet names, not by cutting exposure to loud ones.

## Verdict

**Sharpe: marginal improvement, fragile. MDD: no measurable improvement.**

The point estimate is positive and beats a shuffle placebo at p = 0.038, but the bootstrap CI
touches zero and the whole result rests on 242 covered trades in a ledger whose drawdown is
too shallow (−0.47 %) to test a drawdown claim. Sizing is therefore *plausibly* worth a few
hundredths of Sharpe in a diversified book; it is not proven.

**Why MDD does not improve here, when it did for SPY/QQQ.** Single-asset overlays hold
continuous exposure, so scaling it changes the drawdown path (SPY −59.6 → −50.8 %). Every
paper-book trade is a discrete bet with a hard stop and a take-profit, so its worst case is
bounded by its own SL (~1–3 %). Sizing changes the *size* of that bounded loss, not the shape
of the equity curve — the drawdown is set by how many stops fire on the same day, which a
per-trade vol multiplier cannot influence.

## Verification

- `python3 tools/research/vol_target_overlay.py` — reproduces prior overlay numbers exactly.
- `python3 tools/research/paper_vol_target.py` — produces the table above; 1.3 s.
- `pytest tests/test_paper_vol_sizing.py` — clamp, neutral fallback, kill switch,
  same-day weight stability, no-look-ahead, and the `portfolio_manager` wiring.
- `pytest tests/test_paper_portfolio.py` — 16 passed (pre-existing suite, unaffected).
- Smoke: BTCUSDT 2026-03-05 → 0.860x (pred 229.9 bp vs target 189.3 bp), KAVAUSDT → 1.0x
  (no history), BTCUSDT 2017-06-01 → 1.0x (insufficient priors), `PAPER_VOL_TARGET=0` → 1.0x.

## Limits

- The paper book cannot answer the question asked of it: 33 hours of closed trades is not a
  sample. All inferential weight sits on the forward ledger, which is a different (audit) book.
- 43.7 % of forward-ledger trades have no cached daily history and size at 1.0x.
- One day of overlap in a 164-day window is 0.6 % of the sample; a single regime cannot be
  excluded as the driver of the Sharpe gain.
