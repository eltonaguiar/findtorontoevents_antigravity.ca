# Same `None` class, one spot missed: `p.get("exit_date", "")[:10]`

**Date:** 2026-12-10

## Context

#1978 fixed three `None`-unsafe spots in `institutional_scorecard.py`. The next live run
(48525907408, 10:31Z, on sha `968c34a9` **containing that fix**) still logged a traceback:

```
File "alpha_engine/institutional_scorecard.py", line 767, in run_scorecard
File "alpha_engine/institutional_scorecard.py", line 696, in compute_scorecard
File "alpha_engine/institutional_scorecard.py", line 473, in score_market_resilience
TypeError: 'NoneType' object is not subscriptable
CYCLE COMPLETE: 2/4 modules OK
```

Line 473:

```python
d = p.get("exit_date", "")[:10]
```

`.get(k, "")` returns the default only when the key is **absent**. A closed pick with
`exit_date: None` returns `None`, and `None[:10]` raises. Same class as #1978, one occurrence
that the earlier sweep did not cover: the earlier search looked for `.get(...).lower()` and for
`sorted(... key=.get(...))`, not for **slicing** a `.get()` result.

## Fix

```python
d = str(p.get("exit_date") or "")[:10]
```

A whole-file scan for `.get(...)[` now returns zero remaining occurrences, and for
`.get(...).method()` likewise.

## Verification

Extended `tests/test_institutional_scorecard_none_dates.py` (7 → 9 tests) with
`test_market_resilience_survives_none_exit_date[None|""]`.

- Against unpatched `origin/main`: **1 failed** with the identical production error at line 473.
- Against the patched module: **9 passed**.

## Why this pattern keeps recurring

`.get(key, default)` is read as "safe default", but it is only safe for a **missing** key. Four
occurrences in this one file have now been found the hard way. The general rule used here: if the
value is subsequently subscripted, sliced, or has a method called on it, coerce first —
`str(x or "")` for text, `float(x or 0)` for numbers.
