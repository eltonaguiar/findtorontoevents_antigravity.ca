# statistical_validator: fix three misspecified checks (#2773)

Date: 2026-12-26

Workflow: `Statistical Rigor Validation - Thousands of Signals`
(`.github/workflows/statistical_validation.yml`), latest failing run
`51872309194` (2026-12-26T00:40:59Z, main `04d0b4d691`).

## What was wrong

Two separate things, one real finding and three code defects.

### 1. The real finding: the closed-trade book is negative

Measured directly from `alpha_engine/data/closed_picks.json`:

| Ledger | n | mean/trade | median | stdev | WR | Sharpe (ann.) |
|---|---|---|---|---|---|---|
| main `04d0b4d691` (run 51872309194) | 1781 | -0.958% | -2.000% | 2.555% | 23.53% | -5.954 |
| main `7753d3e5df06` | 501 | -1.290% | -2.000% | 2.370% | 18.16% | -8.641 |

All rows are fraction units after #2763 (`abs(pnl_pct) <= 1`, every row's
`pnl_pct` matches its price-implied return within 0.2pp), and every row is
consumed by `alpha_engine.pnl_units.to_fraction` as a fraction. The 1/4 and
the exit 1 are the gate working: PSR ~0, bootstrap 95% CI entirely negative,
Monte Carlo percentile ~50 (see defect 2). The workflow's fail-on-invalid
step is intentional (#2326).

### 2. Three checks were mathematically misspecified

These made the gate unable to report correctly either way:

- **PSR** (`StatisticalValidator.probabilistic_sharpe_ratio`): the caller
  passed the ANNUALIZED Sharpe (`mean/std * sqrt(252)`) while the Bailey &
  Lopez de Prado variance term expects the per-observation Sharpe; it also
  passed `scipy.stats.kurtosis()` (excess kurtosis, normal == 0) where the
  formula uses `((kurtosis - 1) / 4)` with PEARSON kurtosis (normal == 3).
  For a strongly positive edge the variance term went negative and the guard
  returned `0.5`, so `psr > 0.95` could never pass. Measured on synthetic
  returns of mean +1%/trade, sd 1%, n=500 (Sharpe +16.3 annualized): pre-fix
  PSR = 0.5, post-fix PSR = 1.0.
- **Monte Carlo** (`monte_carlo_simulation`): the "null" resampled the RAW
  returns, so every draw kept the observed mean and the Sharpe percentile was
  ~50 regardless of the edge (positive or negative). `sharpe_percentile > 95`
  could never pass. Fixed to resample returns centered at zero (H0: mean
  return = 0) and rank the observed Sharpe against that null. Positive
  synthetic: percentile 47.6 -> 100.
- **Minimum sample size** (`minimum_sample_size`): ignored `expected_sharpe`,
  used `se = 1/sqrt(252)` and returned `ceil((1.96 * 0.063 / 0.5)^2) == 1`
  for every input, so `n >= minimum_sample` always passed. Fixed to Lo's
  Sharpe standard error (`n >= (Z / precision)^2 * (252 + 0.5 * SR_ann^2)`),
  which gives 3873 at SR=0 and precision 0.5, 4446 at the observed
  Sharpe -8.641.

Also `checks_passed` was a numpy integer, serialized as the string `"0"` by
`json.dumps(..., default=str)`; now cast to `int`/`bool`.

## What changed

- `statistical_validator.py`:
  - `comprehensive_validation` computes `sharpe_per_trade` separately and
    passes it to `probabilistic_sharpe_ratio`; passes Pearson kurtosis
    (`stats.kurtosis(returns, fisher=False)`).
  - `monte_carlo_simulation` builds the Sharpe null from returns centered at
    the observed mean; cumulative / `prob_profit` still bootstrap the raw
    returns.
  - `minimum_sample_size` implements Lo's Sharpe variance formula.
  - `checks` are cast to `bool`, `checks_passed` to `int`.
- `tests/test_statistical_validator_checks.py` (new, 13 tests): PSR definition,
  PSR high for a strong positive edge, PSR low on the real ledger, minimum
  sample size non-trivial and sign-symmetric, Monte Carlo for positive /
  negative / zero-mean series, end-to-end 4/4 pass on a positive edge with
  n=6000, end-to-end 3/4 (sample-size check only) at n=500, and the real
  ledger staying `is_validated == False`.

## Verification

```
python -m pytest tests/test_statistical_validator_checks.py \
                    tests/test_pnl_units.py \
                    tests/test_statistical_rigor.py -q
# 47 passed
```

CLI on the failing run's ledger (1781 rows):

```
Loaded 1781 closed trades with pnl_pct from ...
  Sample size: 1781
  Sharpe ratio: -5.954
  Monte Carlo percentile: 0.0%
  Bootstrap 95% CI: [-6.965, -4.986]
  PSR (prob SR > 0): 0.000
  Validated: False
::error::returns failed statistical validation (0/4 checks)
```

CLI on current main's ledger (501 rows):

```
Loaded 501 closed trades with pnl_pct from alpha_engine/data/closed_picks.json
::error::only 501 signals, need 1000 (pass --min-signals to lower, not recommended)
```

The workflow stays red on the real book - no threshold was lowered and
`--allow-invalid` is not used.

## Related observation (not changed here)

`alpha_engine/forward_validator.py` caps the hot `closed_picks.json` at
`CLOSED_PICKS_RETENTION = 500` rows, while
`alpha_engine/outcome_resolver.py` re-merges `rapid_fire_data/closed_picks.json`
(1279 rows not in the hot file) back into it on its hourly schedule
(`outcome-resolver.yml`, cron `47 */1 * * *`). The file therefore oscillates
between ~501 and ~1781 rows, so the daily validator alternates between
`only 501 signals, need 1000` and the 4-check path. That retention value is a
capacity decision with many downstream consumers; left as is, documented on
issue #2773.
