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

Giving the mock `__path__ = []` was not enough — that only fixed
"'genome' is not a package".

## What changed

Use `types.ModuleType('genome')` instead of `MagicMock` for the package
stub. ModuleType has a real `__spec__`. Names `generate_picks` needs are
still MagicMocks on that module.

## How it was verified

Local: after the patch, `from genome.mega_mutation_live_tracker import _klines_from_raw`
no longer raises AttributeError: __spec__. YAML/CI of #2149 unchanged.

## Impact / rollback

Single-file. Revert if generate_picks tests start importing real genome
(they still load generate_picks.py via spec_from_file_location).
