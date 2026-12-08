# Ten live strategies were dead on every call, and the scanner printed success

**Date:** 2026-12-08
**Issues:** #1551
**Kanban:** `t_112f90fe`
**Files:** `tests/test_enhanced_strategies_registry_callable.py`,
`docs/review_2026-12-08/f821_pd_import_evidence.json`

## The defect, and why nothing saw it

`alpha_engine/enhanced_strategies.py` called `pd.isna` / `pd.DataFrame` / `pd.to_numeric`
**32 times** and imported `numpy as np`, which it used **0 times**. `ruff --select F401` had
been reporting `numpy imported but unused` on line 43 the whole time — the import was
*mis-named*, not missing. The module's ten strategies are merged into the live
`CRYPTO_STRATEGIES` registry at `alpha_engine/crypto_strategies.py:4384-4388` behind
`except ImportError: pass`, which a `NameError` can never reach; and it cannot fire at import
time either, because `from __future__ import annotations` keeps the `pd.Series` annotations
unevaluated.

The repair landed on main in `74f8efe18544` (PR #1628) together with the whole-tree
`ruff --select F821` gate. This note records the runtime measurement that PR did not, and
the regression test it did not ship.

## Measured, not inferred

`sys.settrace('exception')` records the `NameError`s each strategy's own
`except Exception: continue` eats. 260-bar stub frames × 12 symbols, at pre-fix main
(`f383dae39327`):

| import layout | swallowed `NameError` events | raised to caller |
|---|---|---|
| `import alpha_engine.enhanced_strategies` (what `crypto_strategies.py` does) | **40** across 5 strategies — `rsi`/`sma`/`ema`/`atr`/`adx`/`bollinger_bands` left unbound by the `ImportError` fallback | none |
| `cd alpha_engine && import enhanced_strategies` | **49** across 5 strategies — all `pd`, first at L142/L237/L425/L624/L820 | none |

After the fix: **0 in both layouts, 10/10 callables execute.**

## Silent skip, not a crash

Nothing propagated, so the scanner took its success branch:
`alpha_engine/scanner.py:2401` printed `[<name>] -> 0 signal(s)` for all ten; the
`except Exception as e: print(f"  [{name}] ERROR: {e}")` at L2402-2403 never ran, and the
`finally:` at L2404-2405 still recorded a timing entry, so `_n_strategies_run` counted the
dead strategies as strategies that ran. No counter, no artifact field, no failing run.

Coverage: **0 of 30,250 retained pick rows** (active 67, closed 494, expired 29,689) carry
any of the ten names as `strategy`. Nothing was lost — nothing was ever produced.

## What this PR adds

`tests/test_enhanced_strategies_registry_callable.py` pins the *resolved state* rather than
the import, because "it imports" was true the whole time this was broken:

* pandas is bound in the module and in every strategy's globals;
* `rsi`/`sma`/`ema`/`atr`/`adx`/`bollinger_bands`/`volume_ratio` are bound and
  `CRYPTO_SYMBOLS` is the config dict, not the old flat-layout list;
* the registry is exactly the ten documented strategies;
* no strategy raises `NameError` on four synthetic regimes, observed with `sys.settrace`
  so caught exceptions are visible;
* every strategy whose bytecode references `pd` actually executes a pandas attribute lookup
  — that is what separates the six real call sites from the annotation-only hits;
* at least one strategy still returns a signal, so "callable" cannot degrade into
  "silently empty".

It **fails on pre-fix main** (6 failed at `f383dae`) and passes on current main
(6 passed at `fb285e1`).

## Gate note

The gate that landed with `74f8efe` is zero-tolerance (exit 1 on any finding) and the tree
is at 0 findings, so the pinned-baseline variant this card proposed is no longer needed:
there is nothing left to pin.
