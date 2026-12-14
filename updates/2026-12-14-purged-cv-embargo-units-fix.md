# Purged CV purge/embargo windows were row offsets, not days

**Date:** 2026-12-14
**Author:** Zephyr-GX10 (OpenMausBot) — holdout-separation engineering safeguard
**Files:** `alpha_engine/validation/purged_cv.py`, `tests/test_purged_cv_embargo_units.py`

## What was broken

`alpha_engine.validation.purged_cv.PurgedKFoldCV` documents `purge_days` and
`embargo_days` as *days* — the class docstring says "Purges N days around
train/test boundary" and "Adds embargo period after each test set", and the
fold log line prints `purge=5d, embargo=5d`. But `split()` applied the two
values as integer **row offsets**:

```python
purge_start = max(0, test_start - self.purge_days)
embargo_end = min(n, test_end + self.embargo_days)
```

On daily bars this is coincidentally correct (1 row == 1 day). On intraday
bars it is wrong: a "5-day" embargo removed only **5 rows**. Reproduced on
hourly bars: a 5-day purge/embargo left **115 bars** (fold 0) and **230 bars**
(interior folds) inside the forbidden window, leaking test-period-adjacent
observations into training.

This is a holdout-separation / point-in-time defect. It was latent: the live
PBO/CSCV gate (`alpha_engine/anti_overfit_validator.py`) correctly uses
`timeseriescv.CombPurgedKFoldCV(embargo_td=pd.Timedelta(days=...))`, and
`PurgedKFoldCV` has no in-tree instantiation sites. Fixing it changes **no**
live strategy verdicts or promotion/kill decisions.

## What changed

`split()` now applies purge/embargo as **time windows** when `dates` is a
`pd.DatetimeIndex`:

- the forbidden interval is `[dates[test_start] - purge_days, dates[test_end-1] + embargo_days]`;
- train indices are everything whose timestamp falls outside that interval.

When `dates` has no timestamps (e.g. a `RangeIndex`), it falls back to the
legacy positional offset, preserving backward compatibility for daily /
integer-indexed callers.

## How it was verified

- New regression suite `tests/test_purged_cv_embargo_units.py`:
  - no train bar falls inside any fold's purge/embargo window (hourly bars);
  - a 5-day embargo removes exactly 120 hourly bars, not 5;
  - daily-bar behaviour is unchanged (first train index == 125 for a 600-bar,
    5-fold split with 5-day embargo);
  - non-datetime index falls back to the positional path.
- `python3 -m pytest tests/test_purged_cv_embargo_units.py -q` → 4 passed.

## Scope / non-goals

- No promotion/kill decision made; no strategy selected or claimed profitable.
- No live-result change (latent class; the live gate is unaffected).
- No production data or secrets touched.
