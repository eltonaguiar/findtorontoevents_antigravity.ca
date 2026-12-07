# `KeyError: 't_min'` — the gate-dialect rewrite lived in only one of the readers

**Date:** 2026-12-07
**File:** `tools/hub_prereg_forward.py`
**Symptom:** main red on both matrix legs, blocking every open PR:

```
FAILED tests/test_prereg_forward_closes.py::test_synthetic_forward_row_closes_trades
FAILED tests/test_prereg_forward_closes.py::test_forward_start_filter_is_strict
E   KeyError: 't_min'   tools/hub_prereg_forward.py:389
```

Observed on run `47864418262` (`test (3.11)` and `test (3.12)`), and reproduced on a clean
`origin/main` checkout — so it was main, not the branch under review.

## Cause

Registered rows were filed in two gate spellings:

- `min_closed_trades` / `min_t` / `min_pf` (what the runner originally read)
- `min_n` / `t_min` / `pf_min` (what the progress page and the audit read)

Commit `8e73af43441db` unified them — *"One dialect in memory, both accepted on the way in"* — by
rewriting the dict on load:

```python
g = dict(t.get("gate") or {})
if g.get("t_min") is None:
    g["t_min"] = g.get("min_t")
...
t["gate"] = g
```

That rewrite sits **inside the loader**. Anything that hands `measure()` a gate it did not get from
the loader still carries the old spelling, and `measure()` indexes `g['t_min']` directly:

```python
g = test['gate']
t_min = max(float(g['t_min']), bonferroni_t(trials))   # KeyError: 't_min'
```

`tests/test_prereg_forward_closes.py` builds a synthetic row with
`{"min_closed_trades": 1, "min_net_pct": 0, "min_t": 0.0, "min_pf": 0.0}` and calls `measure()`
directly — exactly the case the loader-only rewrite cannot cover.

This is the same shape as the TP/SL test fixed earlier today (#1548): **a compatibility shim applied
at one entry point while other entry points read the raw shape.**

## Fix

Extracted the rewrite into `normalize_gate(gate)` and called it from **every** reader:

| site | was | now |
|---|---|---|
| loader | inline 8-line rewrite | `g = normalize_gate(t.get("gate"))` |
| `_verdict` | `float(gate["t_min"])` | `gate = normalize_gate(gate)` then read |
| `measure` (L388) | `g = test['gate']` | `g = normalize_gate(test['gate'])` |
| `measure_kyt` (L443) | `g = test["gate"]` | `g = normalize_gate(test["gate"])` |
| family bar (L524) | `float(t['gate']['t_min'])` | `float(normalize_gate(t['gate'])['t_min'])` |

The function is idempotent, so double-normalising is harmless. `min_net_pct` defaulting to `0.0`
moved into it too, which removes a second way to be only half-normalised.

No threshold, gate value, or verdict rule changed.

## Verification

```bash
python3 -m pytest tests/test_prereg_forward_closes.py -q   # 2 passed (was 2 failed)
python3 -c "import py_compile; py_compile.compile('tools/hub_prereg_forward.py', doraise=True)"  # OK
```

Both tests are the ones that were red: the synthetic forward row must close at least one trade, and
a `forward_start` past every bar must leave zero closed trades.
