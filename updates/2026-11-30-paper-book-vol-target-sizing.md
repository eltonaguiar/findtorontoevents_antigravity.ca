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
$27,000, coverage 29/34 trades (85.3 %) after the `binance_1d` backfill, multipliers
0.50–1.16 (mean 1.007):

| book | P&L |
|---|---|
| flat | −$1,244.45 |
| vol-target | −$1,300.23 |
| vol-target, exposure-matched | −$1,291.56 |

Sizing made that one bad day $56 worse (0.2 pp of capital) — noise on a two-day sample, and
the opposite sign to the forward ledger. Coverage rose 61.8 % → 85.3 % (21 → 29 trades); the
remaining 5 are MANTRAUSDT and ROBOUSDT, which only listed on 2026-03-04 and so have no
priors on the trade date.

**No Sharpe or MDD exists for the paper book.** Its entire closed-trade log spans 33 hours, so
the daily return series has two observations and `perf()` correctly refuses to annualise them.
Sizing made no difference there (mean multiplier 0.98) because the book was not diversified in
time or symbol — it was 34 correlated crypto trades on one bad day.

**Forward ledger** — the statistically usable proxy for the same book:
`reports/forward_observations.jsonl`, 430 resolved trades, 164 calendar days,
2026-06-08 → 2026-11-18, peak concurrent notional $106,000, coverage **394/430 (91.6 %)** after
the `binance_1d` backfill, multipliers 0.60–1.50 (mean 1.098), 104 shrunk / 287 grown:

| book | ann. ret | vol | Sharpe | Sortino | MDD | Calmar |
|---|---|---|---|---|---|---|
| flat | +2.69 % | 1.21 % | **+2.20** | +4.34 | **−0.47 %** | +5.68 |
| vol-target | +3.59 % | 1.37 % | **+2.58** | +5.54 | **−0.45 %** | +8.04 |
| vol-target, exposure-matched | +3.26 % | 1.25 % | +2.58 | +5.54 | −0.41 % | +8.02 |

- **ΔSharpe +0.379** (exposure-matched identical — Sharpe is scale-free, so this is a
  weighting effect, not leverage). Bootstrap 95 % CI **[+0.060, +0.938]**, P(improves) = 0.99.
- **Placebo:** shuffling the multipliers across the same trades 500 times gives mean ΔSharpe
  −0.014 with p95 +0.222. The observed +0.379 beats 99.8 % of those draws (**p = 0.002**).
- **ΔMDD +0.03 pp**, bootstrap CI [−0.07, +0.14], P(shallower) = 0.52 — and chance alone moves
  this book's MDD by up to 0.24 pp under the placebo. **The MDD claim does not survive.**
- Where the money moved: calm tercile +$110, mid +$235, volatile +$72. The rule earns its keep
  by over-weighting quiet names, not by cutting exposure to loud ones.

At 56.3 % coverage (before the backfill) the same test gave ΔSharpe +0.213 with a CI that
touched zero (p = 0.038). Covering the missing 56 symbols raised coverage to 91.6 % and moved
the estimate to +0.379 with the CI clear of zero — so the earlier "fragile" caveat was mostly a
coverage artefact, while the MDD non-result was not.

## Verdict

**Sharpe: small but now significant improvement. MDD: no improvement, and structurally so.**

ΔSharpe +0.379 with a bootstrap CI of [+0.060, +0.938] and a shuffle placebo at p = 0.002, on
394 covered trades over 164 days. That is a real but modest gain — about 0.4 Sharpe on a book
already at 2.2, i.e. a better risk/reward shape rather than a new edge. The drawdown claim
fails in every version of the test (Δ+0.03 pp, CI straddling zero, placebo just as effective),
and the section below explains why that is structural rather than disappointing.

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
- 8.4 % of forward-ledger trades still have no cached daily history and size at 1.0x
  (was 43.7 % before the `data/cache/binance_1d` backfill of 90 symbols).
- One day of overlap in a 164-day window is 0.6 % of the sample; a single regime cannot be
  excluded as the driver of the Sharpe gain.
