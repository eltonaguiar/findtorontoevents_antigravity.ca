# Ten ENHANCED_STRATEGIES entries were dead on every call (F821: `pd` never imported)

**Date:** 2026-12-08
**Card:** t_112f90fe · **Issue:** #1551
**Base:** `origin/main` @ `e2cda92b5d29` (2026-12-08 06:26 UTC)

## What was broken

`alpha_engine/enhanced_strategies.py` called `pd.isna`, `pd.DataFrame` and
`pd.to_numeric` in executable code and never imported pandas. The module imports
`json`, `urllib.request`, `urllib.error`, `datetime`, `typing` and `numpy as np`
— no `import pandas`, no star import. pandas *is* a declared dependency
(`requirements.txt`: `pandas==2.1.4`), it was simply never bound in this module.

The registry it exports is merged into the **live** strategy set at
`alpha_engine/crypto_strategies.py:4384-4388`:

```python
try:
    from enhanced_strategies import ENHANCED_STRATEGIES
    CRYPTO_STRATEGIES.update(ENHANCED_STRATEGIES)
except ImportError:
    pass
```

That guard cannot fire for this defect: `from __future__ import annotations` keeps
the `pd.Series` parameters as strings, so the module imports cleanly and the merge
succeeds. Ten callables were registered for live scanning and every one of them was
broken at call time.

### It did not crash — it silently returned `[]`

Every strategy wraps its per-symbol body in `try/except Exception: continue`
(e.g. `enhanced_strategies.py:141-142`), so the `NameError` was swallowed per
symbol. The scanner's call site is `scanner.py:2321-2322`:

```python
elif "context" in sig.parameters:
    signals = func(data, context=context)
```

and the only thing it ever observed was an empty list, reported at
`scanner.py:2376` as `print(f"  [{name}] -> {len(signals)} signal(s)")`. The
scanner's own per-strategy `except Exception as e: print(f"  [{name}] ERROR: {e}")`
at `scanner.py:2377-2378` never fired, because nothing propagated.

**Answer to "was the scanner silently skipping or crashing": silently skipping.**
Measured, not inferred — a `sys.settrace` hook that records `exception` events
(including ones a handler swallows) saw **33 `NameError: name 'pd' is not defined`
events across five strategies** on stub frames before the fix, and each call
returned `[]` with `raised_to_caller = None`. After the fix: 0 events.

### Scope correction (the card overstated it)

The card said all ten raise NameError. Execution says **six of ten** have `pd` in
executable code:

| strategy | pd call sites | broken before fix |
|---|---|---|
| `rsi_mean_reversion_optimized` | 142, 156 | yes |
| `connors_rsi2` | 237, 243 | yes |
| `anti_confluence_contrarian` | 341 | yes |
| `keltner_chop_scalper` | 425 | yes |
| `star_symbol_tracker` | 624 | yes |
| `volatility_contraction_breakout` | 820, 844 | yes |
| `time_filtered_momentum` | annotations only | no |
| `fear_greed_roc_spike` | annotations only | no |
| `cme_gap_fill` | annotations only | no |
| `stop_hunt_reversal` | annotations only | no |

The other four carry `pd` only in deferred annotations, which is why a structural
check alone is not enough evidence: the behavioural tests added here separate the
two groups by running each callable and counting real `pd` attribute accesses.

### Coverage impact

No pick in the retained ledgers carries any of the ten names as its `strategy`:
0 of 29,689 rows in `alpha_engine/data/expired_picks_archive.json`, 0 of 502 in
`closed_picks.json`, 0 of 59 in `active_picks.json` (the eight raw-string hits for
`time_filtered_momentum` in the archive are `confluence_reason` metadata naming
other emitters, and the `connors_rsi2` hits are `futures_connors_rsi2` /
`connors_williams_hybrid`). The six pandas-dependent strategies produced no
signals at all, so no historical forward-test record was lost or biased — there
was never anything to record.

## Three more defects found in the same file (fixed here)

1. **Package-layout import left the indicators undefined.** The
   `except ImportError` fallback replaced `CRYPTO_SYMBOLS` with a hard-coded list
   and left `rsi`, `sma`, `ema`, `atr`, `adx`, `bollinger_bands`, `volume_ratio`
   unbound — so under `import alpha_engine.enhanced_strategies` (the path the
   acceptance command and this repo's tests use) every strategy died on `rsi`
   before it ever reached `pd`, again swallowed. The fallback now resolves
   `alpha_engine.config` / `alpha_engine.indicators`; if those are missing too,
   `ImportError` propagates so the `crypto_strategies.py` guard can actually fire
   instead of registering dead callables.
2. **`anti_confluence_contrarian` called `bollinger_bands(..., std_dev=2.0)`** but
   `alpha_engine/indicators.py` names the parameter `num_std` → `TypeError` on
   every symbol, swallowed. Fixed to `num_std=2.0`.
3. **…and then read `bb["mid"]`** while the indicator returns
   `upper/middle/lower/bandwidth/pct_b` → `KeyError`, swallowed. Fixed to
   `bb["middle"]`. Without 2 and 3 the strategy still returned `[]` after the
   pandas import — the `pd`-reach coverage test is what caught them.

## `alpha_engine/scanner.py`: 22 more undefined names (fixed)

| name | sites | consequence |
|---|---|---|
| `logger` | 3723, 3741, 3828, 4962, 5246 | undefined inside `except Exception: pass` blocks — the message was lost and the surrounding behaviour skipped |
| `log` | 3881, 3889 | same mistake, spelled differently (feed-hygiene skips) |
| `symbol` | 3801, 3830 | P3 regime position sizing never applied: `NameError` inside `try/except: pass` |
| `urllib` | 4554-4592 | never imported at module scope (only inside two functions); the crypto-feature fetch chain raised instead of fetching |
| `_HAS_STRATEGY_LEADERBOARD`, `_update_leaderboard`, `_apply_leaderboard` | 4914, 4919, 4927-4928 | the flag and both functions were never imported — and the `if` is **not** inside a try, so `main()` aborted at line 4914 before the hard-WR gate, the pick-score strip and `db.close()` |

Added: module-level `logger = logging.getLogger(__name__)`, `import urllib.error` /
`import urllib.request`, and the missing `strategy_leaderboard` import behind the
same `try/except ImportError → None/False` idiom the module already uses for its
other optional stages. `symbol` now comes from `signal.get("symbol", "")`.

## The gate: ruff F821 against a pinned baseline

`py_compile` passes this defect class (the file parses), the style gate only looks
at changed files, and the pytest suite never imported this module. F821 is the only
check in the repo that sees a name that is referenced but never bound, so:

* `tools/f821_gate.py` runs `ruff check --select F821` over the whole tree and
  compares findings against `.github/f821_baseline.json`, pinned by
  `(file, symbol)` **count** (line numbers churn, so they are not part of the key).
  A new pair or an increase fails; fixed findings print a `STALE` notice so the pin
  cannot rot. `--write-baseline` regenerates it.
* `ci.yml` runs it as a blocking step in the `lint` job (push to main), and
  `.github/workflows/f821-gate.yml` runs it on every PR that touches Python, so a
  new undefined name is caught before merge rather than after.
* `tests/test_f821_gate.py` pins the gate's three decisions (grouping, new vs
  stale, missing baseline).
* `tests/test_enhanced_strategies_registry_callable.py` (added to the Consistency
  Guards set) is the behavioural half: pandas bound, indicators bound, registry
  exactly ten, no NameError even when swallowed, every `pd`-referencing strategy
  reaches pandas, and at least one strategy still emits.

Findings in the repo: **224 → 170**, with all 170 pinned. `enhanced_strategies.py`
and `scanner.py` are now at **0 F821**.

## Verification (all run locally on the fixed worktree)

```
$ python -m pytest tests/test_enhanced_strategies_registry_callable.py -q
6 passed in 5.15s

$ python -m pytest tests/test_f821_gate.py -q
6 passed in 2.05s

$ python -c "import alpha_engine.enhanced_strategies"
import OK 10 strategies; pd is pandas: pandas

# production (flat) import path, all ten called with a stub frame:
flat import OK; indicators resolved: True
  rsi_mean_reversion_optimized -> 0   connors_rsi2 -> 2   anti_confluence_contrarian -> 0
  keltner_chop_scalper -> 0           time_filtered_momentum -> 0   star_symbol_tracker -> 0
  fear_greed_roc_spike -> 0           volatility_contraction_breakout -> 0
  cme_gap_fill -> 0                   stop_hunt_reversal -> 0
callables executed: 10

$ python tools/f821_gate.py --check
f821_gate: 170 finding(s) in 95 (file, name) pairs; baseline pins 170 across 95 pairs
f821_gate: OK -- no new undefined names
```

The new test was run against the unmodified `main` first and failed as required:

```
$ python -m pytest tests/test_enhanced_strategies_registry_callable.py -q   # before the fix
6 failed            # no pd, no indicators, no pd in globals, NameError raised,
                    # no pd access reached, and no strategy emitted a signal
```

Machine-readable evidence: `docs/review_2026-12-08/f821_pd_import_evidence.json`.

## Deliberately not done

* No `except NameError` anywhere — the names were undefined, not conditionally bound.
* F821 is **not** a zero-tolerance gate. 170 findings remain and ~21 of the
  `quality_gates.py` hits are annotation/scope artefacts; a gate that starts red
  gets disabled. The baseline is the triage threshold, and the stale-entry notice is
  what keeps it shrinking.
