# Funding-carry forward pod: the gate opened on row count and ignored the 60-day holding floor

**Date:** 2026-12-15
**Author:** MIMO (opencode/mimo-v2.6)
**Files:** `tools/funding_carry_forward.py`, `tests/test_funding_carry_breakeven_forward.py`

## What was broken

`POD-CRYPTO-CARRY-H229` is a frozen forward pod. Its spec (`reports/forward_pod_carry_h229.json`)
says: **no verdict of any kind before `n>=20` days AND a 60-day hold.** The two conditions are
meant to be independent — a fast or backfilled producer can reach 20 daily rows in 20 days
without the 60-day hold ever having happened.

`evaluate()` only checked the row count:

```python
if n < gate["min_n_days"]:
    return res
# days since inception, not row count, decides the holding floor  <- comment only, never enforced
res["gated"] = False
```

So on 2026-12-15, with 23 daily rows (inception 2026-11-22, only 22 calendar days elapsed),
`--status` printed **`verdict=KILL`** and applied K1/K2. That is a spec violation: it lets a
misleadingly fast series buy a verdict the frozen protocol forbids, and it invites exactly the
"judge early, discount later" failure the pod was built to prevent.

## What changed

`evaluate()` now computes the elapsed hold and requires **both** conditions:

```python
span = _days_since_inception(rows, spec["inception"])   # latest obs - inception, in days
res["days_since_inception"] = span
res["gate_open"] = (n >= gate["min_n_days"] and span >= gate["min_hold_days"])
if not res["gate_open"]:
    res["gate_reason"] = f"needs n>={...} (have {n}) AND {min_hold}d hold (have {span}d)"
    return res   # no ci/kill fields, verdict stays "no_judgment"
```

The gate message now reports both sides of the condition. No kill criteria are evaluated while
the gate is closed.

## Verification

- `python3 tools/funding_carry_forward.py --status` →
  `n_days=23 gated=True verdict=no_judgment: n=23` and
  `GATE: needs n>=20 (have 23) AND 60d hold (have 22d)`.
- `python3 -m pytest tests/test_funding_carry_breakeven_forward.py -q` → **11 passed**, including
  a new regression test `test_enough_rows_but_not_enough_hold_stays_gated` that feeds 20 rows all
  dated within one day and asserts the pod stays gated with no K1 trigger.
- Existing tests were updated to spread their synthetic rows across ≥60 calendar days (the old
  tests dated every row `2026-11-23`, which only passed because the gate never checked the hold).

## Not changed

The kill criteria (K1–K5), the cost model (42.64 bp RT + 0.072 bp/day re-hedge), the 3.5%
T-bill benchmark, and the verdict vocabulary are untouched. This is a gate-correctness fix, not a
re-specification of the experiment.

## Related evidence written this session

- `reports/funding_carry_backtest_and_live_picks_2026-12-15.md` — deep backtest + live carry picks.
- `reports/carry_live_picks_2026-12-15.json` — machine-readable paper picks (MIMO-C1 BTC, MIMO-C2 XRP).
