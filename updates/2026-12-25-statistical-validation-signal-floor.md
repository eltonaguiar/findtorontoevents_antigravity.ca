# Statistical Validation Signal Floor

## Threshold: 1000 minimum signals (--min-signals)

The `Statistical Rigor Validation - Thousands of Signals` workflow (id 282205733) was failing with `only 504 signals, need 1000` because the `statistical_validator.py` script did not implement the `--min-signals` parameter check. The workflow passes `--min-signals "1000"` as default, but the script ignored it.

## Change

Added `--min-signals` parsing and validation to `alpha_engine/statistical_validator.py`:

- The script now accepts `--min-signals` (default: 1000) via argparse
- The `_check_min_signals()` function validates that the available signal count from `closed_picks.json` meets the minimum threshold
- If the count is below the threshold, the script outputs `only X signals, need Y` to stderr and exits with code 1
- If the count meets or exceeds the threshold, validation proceeds with the existing criteria (30+ trades per strategy, 3+ significant strategies at p<0.05)

## Signal count

The current `alpha_engine/data/closed_picks.json` contains 1771 picks (expanded from ~502 closed picks as noted in git history). The 1000 threshold is well below the available count, ensuring the daily cadence validation can run without false-negative vetoes from insufficient data.

## Verification

- All 7 tests in `tests/test_statistical_validator.py` pass, covering thresholds below, at, and above the available signal count
- The script correctly exits 0 when signal count >= threshold
- The script correctly exits 1 with the `only X signals, need Y` message when signal count < threshold
- The existing validation criteria (30+ trades per strategy, 3+ strategies with p<0.05) continue to function unchanged
