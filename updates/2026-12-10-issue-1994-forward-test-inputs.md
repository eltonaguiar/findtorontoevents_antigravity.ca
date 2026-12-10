# #1994: forward_test workflow passed inputs the backtest module ignores

## What was broken

`.github/workflows/forward_test.yml` passed `--strategy`, `--symbols`,
`--mode forward` and `--output` to `python -m alpha_engine.survivor_backtest`.
`survivor_backtest.main()` has no argument parser at all: it always fetches
`ALL_SYMBOLS`, runs every strategy, and writes
`alpha_engine/data/survivor_backtest_results.json`. So dispatch inputs did
nothing, the requested output path was ignored, and `--mode forward` did not
select any forward-testing code path.

## What changed

Resolved on the "remove unsupported inputs and label it a historical survivor
backtest" side of the issue (the alternative was implementing genuine forward
semantics, which is a separate feature):

- workflow renamed `Forward Test - Strategy Validation` -> `Historical Survivor Backtest`
- removed the `strategy` / `symbols` `workflow_dispatch` inputs and the env vars
- the run step is now plain `python -m alpha_engine.survivor_backtest`
- renamed the artifact and per-run copy from `forward_test_*` to `survivor_backtest_*`
- circuit-breaker glob and messages updated to match
- moved `import os` above its first use in the circuit-breaker snippet (the
  fallback branch would have raised `NameError` when no results file existed)

## Verification

- `yaml.safe_load` parses the edited workflow; job is `survivor-backtest`, no dispatch inputs.
- Extracted the circuit-breaker `python -c` snippet from the parsed YAML and ran it
  against a synthetic `results/survivor_backtest_1.json`: exit 0, "All circuit breakers passed".
- No `--strategy/--symbols/--mode/--output` references remain in the workflow.
