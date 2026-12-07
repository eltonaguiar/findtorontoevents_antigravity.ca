# `test_tpsl_policy` was asserting on data a scheduled job rewrites

**Date:** 2026-12-07
**File:** `tests/test_tpsl_policy.py`
**Symptom:** `CI Tests` went red on `main` with

```
FAILED tests/test_tpsl_policy.py::test_get_optimal_tp_sl_uses_policy_defaults_for_commodity
E   assert 102.65 == 106.25
```

on **both** `test (3.11)` and `test (3.12)` (run `47806510752`).

## What actually happened

No production code changed. `main`'s `CI Tests` was green at `4c6faab5`; bisecting the
commits after it:

| commit | result |
|---|---|
| `4c6faab5` (green CI) | 3 passed |
| `6ea277ba` Gainer Capture 10:44 | 3 passed |
| `fbddc800` DARWIN ENGINE 10:59 | **1 failed** |
| `488a624` | 1 failed |

`get_optimal_tp_sl()` resolves in a documented order — per-strategy edge, then
**per-symbol** levels at `MIN_TRADES_SYMBOL = 8` trades, then asset-class defaults. It reads
`alpha_engine/data/adaptive_tp_sl.json`, which scheduled jobs regenerate. At `fbddc800` that
file gained:

```json
"GC=F": {"optimal_tp_pct": 0.0265, "optimal_sl_pct": 0.020614, "sample_size": 9, ...}
```

`sample_size 9 >= 8`, so the per-symbol override correctly outranked the commodity default
(6.25 % / 3.75 %) and `tp` became `100 * 1.0265 = 102.65`. The function did the right thing;
the test had baked in the pre-override number.

This is the "stale input" failure class: a green-looking test whose assertion depends on a data
file that other workflows rewrite underneath it. It would have gone red again on any day the
sample crossed the threshold, so re-pinning the number was not an option.

## What changed

The two `get_optimal_tp_sl` tests now **pin the cache** via `monkeypatch` instead of reading the
shipped file, so each test is about the behaviour it names:

- `test_get_optimal_tp_sl_uses_policy_defaults_for_commodity` — empty cache -> commodity default
  (`106.25 / 96.25`).
- `test_get_optimal_tp_sl_honours_a_per_symbol_override` (**new**) — a `GC=F` row at
  `MIN_TRADES_SYMBOL` still wins (`102.65 / 97.9386`), so the fix cannot pass by deleting the
  behaviour under test.
- `test_get_optimal_tp_sl_ignores_a_thin_symbol_sample` (**new**) — the same row at
  `MIN_TRADES_SYMBOL - 1` falls back to the default.

No production code, threshold or policy value was changed.

## How it was verified

- `python3 -m pytest tests/test_tpsl_policy.py -q` -> **5 passed** (was 1 failed, 2 passed).
- The reproducer for the original break is the data file itself:

```bash
python3 -c "import json;from alpha_engine import adaptive_tp_sl as a;d=json.load(open(a.OUTPUT_PATH));print(d['per_symbol']['GC=F'])"
```
