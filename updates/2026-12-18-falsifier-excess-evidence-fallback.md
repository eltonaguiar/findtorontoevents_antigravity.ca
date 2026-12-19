# Fix: falsifier parser now reads excess from evidence when class leaderboard can't supply it

## What was broken

The `apply_falsifiers()` function in `tools/strategy_hub.py` evaluates each row's written falsifier clause. For rows whose falsifier contains an `excess <= 0 at n>=N` clause, the excess value is looked up from `class_leaderboard()` — a dict keyed by row id. If a row is missing from the leaderboard (because its `benchmark` field is a string instead of a dict, or its asset class has no entry in `CLASS_BASELINE`), `excess` resolves to `None`. The parser then reports `"excess clause not evaluable (no baseline for this class)"` and the row **survives** when it should be **eliminated**.

This affected CH-B1 (`tsmom_12_1_etf`, ETF class, excess = -2.01pp vs SPY, n=1268, t=3.284):
- Its `evidence.benchmark` is the string `"SPY"` (not a dict with `excess_ann_pct`).
- `class_leaderboard()` skips it because `(r.get("benchmark") or {}).get("strat_ann_pct")` returns `None` for a string benchmark.
- `class_excess.get("CH-B1")` → `None`.
- Falsifier clause `excess <= 0 at n>=100` never fires → CH-B1 stays `CANDIDATE` with net +0.616% and clustered t=3.28, despite negative excess vs its own class baseline.

Same pattern affects any row whose class lacks a `CLASS_BASELINE` entry (e.g. FOREX is missing from `CLASS_BASELINE`).

## What I changed

In `tools/strategy_hub.py`, `apply_falsifiers()` (around line 1122):

Added a fallback after the primary excess lookup: when `excess is None`, read it from the row's own `evidence` dict — `evidence.excess_1x_pp` or `evidence.excess_ann_pct`. Also hardened the `"spy" in _text` branch to handle a non-dict `benchmark` value (use `isinstance(b, dict)` guard instead of assuming `.get()` works).

```python
if "spy" in _text:
    b = s.get("benchmark")
    excess = b.get("excess_ann_pct") if isinstance(b, dict) else None
else:
    excess = class_excess.get(s["id"])
# Fallback: read the row's own declared excess from evidence
if excess is None:
    excess = ev.get("excess_1x_pp") or ev.get("excess_ann_pct")
```

## How it was verified

1. **Unit reproduction**: Called `falsifier_check()` directly with CH-B1's data:
   - `excess=-2.01` → `triggered=True`, `"excess -2.0%/yr <= 0"` ✅
   - `excess=None` (old behavior) → `triggered=False`, `"excess clause not evaluable"` ❌

2. **End-to-end via `apply_falsifiers()`**: Built a minimal rows list with CH-B1 + BH-SPY baseline. Before the fix, CH-B1 survived as CANDIDATE. After the fix:
   - `fired = [("CH-B1", "excess -2.0%/yr <= 0")]`
   - CH-B1 status → `ELIMINATED`
   - CH-B1 falsifier_state → `TRIGGERED`
   - CH-B1 falsifier_reason → `"excess -2.0%/yr <= 0"` ✅

3. **Regression**: All 64 existing tests pass:
   - `tests/test_benchmark_windows.py` (22 tests)
   - `tests/test_class_benchmark_gate.py` (29 tests)
   - `tests/test_active_picks_store.py` (13 tests)

## Related remaining work

- **FOREX missing from `CLASS_BASELINE`**: `CLASS_BASELINE` has CRYPTO, EQUITY, ETF, COMMODITY, MEMECOIN, BOND, FUTURES but not FOREX. CH-B3 (`tsmom_12_1_fx`, FOREX) can't get excess from the leaderboard. Its t-clause fires (`t=-0.601 < 2`), but the excess clause still can't. Consider adding a FOREX baseline entry.
- **`beats_class_baseline` is prose**: Clause 3 of CH-B1's falsifier (`"or the gate's beats_class_baseline check fails"`) is narrative, not machine-parseable. Clauses 1 and 2 now handle the kill, but clause 3 should be rewritten to machine terms.
- **`benchmark_vs_spy()` compounding**: Separate issue — overlapping positions get sequential compounding (6 IMPLAUSIBLE artifacts identified in the 2026-12-06 financial audit).
