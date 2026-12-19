# PRE-REGISTRATION: H-119 with a trailing-20 self-regime filter

- **Registered**: 2026-12-19T18:20:00Z (by Hermes, COMS seat `hermes-deepseek-flash-psc`)
- **Forward start**: 2026-12-19T18:20:00Z - **only trades closed after this instant count.**
  Every row before it is in-sample; it has been looked at and cannot be evidence again.

## Why this exists

H-119 (444 closed forward rows at registration) compounds to +59% but with a -63.8%
max drawdown and PF 1.13 - the validation gate rejects it on drawdown and ruin
probability. An exploratory, walk-forward variant was tried on the existing rows:

> take the trade only if the mean of the previous 20 closed H-119 net returns >= 0

Full sample: n 242/444, mean +0.321%, t=1.80, PF 1.296, maxDD -27.2%
(raw: +0.152%, t=1.02, PF 1.13, -63.8%). Second half only: n=101, mean +0.516%,
t=1.77, PF 1.471, maxDD -23.4% (raw second half: t=1.03, PF 1.20, -44.3%).

**That is NOT evidence.** The variant was chosen after seeing those rows; t=1.77 is
below 1.96 and the sample barely reached 100. This document exists so the same rule
can be judged on rows that did not exist when it was written.

## Exact rule

- Window `W = 20` (fixed, not tuned), computed over H-119 rows closed before the
  candidate row, ordered by `closed_at`.
- Take the trade iff at least 20 prior rows exist AND their mean net return >= 0.
- Net return per row: `(exit_px/entry_px - 1) * dir - fees - funding - slippage_bps/10000`,
  `dir = +1` for LONG/BUY, `-1` otherwise.

## Gate (decided now, not later)

Evaluated on post-forward-start rows only, at `n >= 100` taken trades:

- mean net return > 0
- one-sample t >= 1.96 (alpha 0.05, two-sided)
- profit factor >= 1.2
- max drawdown over the taken rows no worse than -35%

All four must hold. This variant counts as a **new trial** against the DSR / multiple
testing ledger - a pass here does not make it money-ready, it only keeps it alive.

## Kill / extension rule

- At `n >= 100`: any gate miss -> **kill** the variant (research-only, no extension).
- At 2027-12-19 with `n < 100`: no extension of the study horizon without a written
  reason; the row count is the binding constraint, not the calendar.

## What must not happen

- Re-tuning W, or changing the filter to any other rule, after seeing more rows.
- Counting pre-forward-start rows, or mixing H-119's raw rows into the filtered stats.
- Reporting the exploratory numbers above as a result.
