# transfer_entropy: mixed crypto/equity calendars left 2 of 15 tickers

**Date:** 2026-12-10 (follow-up to #1903)

## What happened after #1903

#1903 removed the `Adj Close` KeyError. The next real run (48481188231, dispatch of
worldclass-intelligence) showed the module still producing nothing, with a different message:

```
[transfer_entropy] INFO:   Fetching data for 15 tickers...
[transfer_entropy] INFO:   Got 364 days of returns for 2 tickers
[transfer_entropy] ERROR: Need at least 3 tickers with valid data
```

## Root cause

`yf.download()` unions the trading calendars. The basket is 2 crypto tickers (24/7) plus 13
equities/ETFs (weekdays only), so the frame index is all 365 days. On that index every equity
column is missing ~104 weekend rows ≈ 31% NaN, and the coverage filter

```python
valid = prices.columns[prices.notna().sum() > len(prices) * 0.8]
```

therefore discarded all 13 equities. Only the two crypto columns survived.

## Change

Restrict to business days **before** the coverage filter:

```python
if hasattr(prices.index, "dayofweek"):
    prices = prices[prices.index.dayofweek < 5]
```

This is the correct universe for a cross-asset daily analysis: it drops weekend rows (where
equities have no observation anyway) instead of dropping the equities.

## Verification

A synthetic frame reproducing the production shape — 2 crypto tickers on 365 calendar days
plus 13 equity tickers present only on business days — passed through the **real**
`run_transfer_entropy()` with `yf.download` stubbed:

```
Got 260 days of returns for 15 tickers
Tickers analyzed: 15
Pairs computed: 210
```

Against production's `2 tickers` + `Need at least 3 tickers with valid data`. `py_compile` clean.

## Note

No data is fabricated: weekend rows are removed, not forward-filled, so every observation fed
to the entropy calculation is a real one.
