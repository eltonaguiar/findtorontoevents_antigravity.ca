# 2026-12-11 - genome MagicMock poisons pytest collection (__spec__)

## What was broken

`tests/test_generate_picks_tier.py` replaced `sys.modules['genome']` with a
`MagicMock` at import time so `generate_picks` could load without pandas.
A later test (`tests/test_mega_mutation_kline_order.py`) does
`from genome.mega_mutation_live_tracker import _klines_from_raw`. Python 3.12
importlib then reads the parent package's `__spec__`. `MagicMock.__getattr__`
raises `AttributeError: __spec__`, collection aborts, CI Tests exits 2.

Seen on PR #2149 job 150007786196 (pin-floor PR does not touch this file;
the suite collects every test). OpenMausBot flagged the same annotation.

Giving the mock `__path__ = []` fixed "'genome' is not a package" but PR #2153
CI run 48794067676 then failed at runtime with:

`ModuleNotFoundError: No module named 'genome.mega_mutation_live_tracker'`

Cause: the `types.ModuleType('genome')` stub (with `__path__ = []`) stayed in
`sys.modules` for the rest of the pytest process. Importlib treated `genome` as
an empty namespace package and never searched the real `genome/` directory.

## What changed

1. Use `types.ModuleType('genome')` instead of `MagicMock` (real `__spec__`).
2. Load `generate_picks` inside `unittest.mock.patch.dict(sys.modules, …)` so
   the stub is restored when `exec_module` finishes — no manual `del` and no
   leaked fake package.

## How it was verified

- `python3 -m pytest tests/test_generate_picks_tier.py tests/test_mega_mutation_kline_order.py tests/test_super_mutation_live_price.py -q`
- `python3 -m pytest tests/ … --collect-only` (no `AttributeError: __spec__`).
- CI Tests on merge of #2153 (run 48797606175) green.

## Impact / rollback

Single-file. Revert if generate_picks tests start importing real genome
(they still load generate_picks.py via spec_from_file_location).
