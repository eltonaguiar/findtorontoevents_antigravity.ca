# 2026-12-15 — genome-daily-pipeline: honest, unbiased strategy sampling (#2297)

## What was broken

`.github/workflows/genome-daily-pipeline.yml` runs
`genome/dna_backtester.py --lookback 90d --symbols BTC,ETH,SOL`.

The CLI loaded all ~300,146 permutations from `results/permutations.json`,
then printed:

```
[INFO] Backtesting 300146 strategies on BTCUSDT...
```

but the loop actually evaluated only `strategies_to_test[:50]` — the first 50
entries in file order, the same deterministic prefix every run (150 of 300,146
= 0.05%). The log claimed full coverage while downstream registry/quality
scores were ranked on 150 rows.

## What changed

- `genome/dna_backtester.py`
  - New `sample_strategies(strategies, max_per_symbol=500, seed=42)` helper:
    when the cap is hit it draws a **seeded uniform random sample across the
    full candidate list** (`random.Random(seed).sample`) instead of taking the
    file-order prefix. Returns a `sampling` info dict with `total_available`,
    `evaluated`, `max_per_symbol`, `seed`, `policy`, `coverage_pct`.
  - New CLI flags `--max-strategies-per-symbol` (default 500; `<=0` means all)
    and `--sample-seed` (default 42).
  - Logs now report the truth: `Sampling policy: ... — evaluating 500 of 300146
    candidate strategies per symbol (seed=42, cap=500)`, per-symbol
    `Backtesting 500 of 300146 strategies on BTCUSDT (sampled seed=42)...`,
    and `Completed N backtests (N/attempted attempted, F failed) — basis: ...`.
  - `backtest_results.json` now records `total_permutations_available`,
    `evaluated_per_symbol`, `sampling`, `sampling_basis`, and
    `failed_backtests` alongside `total_backtests` (actual result count).
  - The CLI body moved into `main(argv=None)` so tests can call it directly.
- `genome/quality_engine.py`: `quality_scores.json` now carries
  `total_permutations_available`, `evaluated_per_symbol`, `sampling`, and
  `sampling_basis` copied from `backtest_results.json`, and prints
  `[INFO] Backtest basis: ...` while scoring.
- `genome/strategy_registry.py`: `--update-performance` prints the same
  `[INFO] Backtest basis: ...` line before saving results.
- `tests/test_genome_dna_backtester_sampling.py`: new regression tests
  (deterministic seeded sample across the full range, not the prefix;
  full-set policy under cap; CLI logs/JSON counts and basis; quality-score
  payload carries the basis).

## Why a cap stays

Evaluating all ~300k permutations × 3 symbols does not fit the 45-minute job
timeout (~0.034 s per backtest locally). A cap of 500 per symbol (1,500
backtests) is explicit, bounded, logged, seeded, and now samples uniformly
across all candidates instead of a fixed prefix.

## Verification

- `python -m py_compile genome/dna_backtester.py genome/quality_engine.py genome/strategy_registry.py` → OK.
- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_genome_dna_backtester_sampling.py tests/test_genome_price_integrity.py -q -p no:cacheprovider` → 14 passed.
- `.github/workflows/genome-daily-pipeline.yml` YAML parse → OK (workflow call unchanged; new defaults apply).
