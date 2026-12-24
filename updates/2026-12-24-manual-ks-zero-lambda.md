# The pure-Python KS p-value called identical samples maximally drifted

**Card:** Home-121 (`test_data_integrity_drift::test_main_no_drift is red`).

## What was broken

`_manual_ks_pvalue` in `tools/data_integrity/feature_drift.py` evaluates the asymptotic
Kolmogorov distribution as the alternating Smirnov series

```
p = 2 * sum_{k>=1} (-1)^(k-1) * exp(-2 * lam^2 * k^2)
```

with a fixed cap of 100 terms and an early exit on `abs(term) < 1e-10`.

That series is only conditionally convergent at small `lam`. When the two samples have the same
empirical CDF, `D = 0`, so `lam = 0` and **every** term is exactly `2.0` with alternating sign:
the partial sums only ever reach `0` or `2`, `abs(term) < 1e-10` is never true, the loop burns all
100 terms, and the function returns `0.0`. The true value is `1.0`. "Indistinguishable" was
reported as "maximally significant drift".

The defect is not limited to the exact `D = 0` case. The series needs roughly `k ~ 3.4/lam` terms
before it starts converging, so for `lam` below about `0.04` any fixed term count exhausts while
the partial sums are still `0` or `2`. A one-value difference in a 60-vs-60 sample gives
`D = 1/60`, `lam ~ 0.015` — squarely in that region.

Measured on `origin/main` before the fix, from this Windows box:

```
_manual_ks_pvalue([0.5]*60, [0.5]*60)                      -> 0.0    (must be 1.0)
_manual_ks_pvalue(two independent N(0,1) samples, n=200)   -> 0.9855 (correct, lam is large)
```

## Why CI was green and this box was not

`ks_pvalue()` prefers `scipy.stats.ks_2samp` and only falls back to the manual series when scipy
is unavailable. `requirements.txt` pins `scipy>=1.18.1` for Python 3.12, so CI never reaches the
fallback for `main()`; here, with no scipy installed, it always does. That is why the failure
looked environment-dependent: the *path* is environment-dependent, the *bug* is not.
`tests/test_data_integrity_drift.py::test_main_no_drift` calls `main()`, which is the only test
that reaches `ks_pvalue()` at all.

Blast radius: `tools/audit_fixes/enhanced_metrics.py` and `tools/strategy_prover/drift_monitor.py`
mention feature drift but neither calls `_manual_ks_pvalue` or `ks_pvalue`, so no shipped number
was wrong. The exposure was the fallback itself, on any host without scipy.

## What changed

`tools/data_integrity/feature_drift.py`:

- `d == 0.0` returns `1.0` before the series is evaluated.
- `lam < 0.755` uses the small-argument form
  `1 - sqrt(2*pi)/lam * sum_{k>=1} exp(-(2k-1)^2 * pi^2 / (8 * lam^2))`,
  which converges in a few terms there. The two forms agree to ~`1e-16` across `lam` 0.30-2.00
  (checked at 0.05 steps), so the branch point moves no existing value.
- `lam >= 0.755` keeps the original alternating series unchanged.

`tests/test_data_integrity_drift.py` gains three tests: identical samples must give exactly `1.0`;
a near-identical pair (`lam ~ 0.015`) must stay above `0.9`; and `p` must be non-increasing as the
shift grows, which spans both branches.

## Verification

```
$ python -m pytest tests/test_data_integrity_drift.py -q
8 passed

$ python -m pytest tests/test_data_integrity_drift.py tests/test_data_integrity_freshness.py \
      tests/test_data_integrity_ledger.py tests/test_data_integrity_wilson.py -q
22 passed
```

The new tests were proven to catch the defect: with only `tools/data_integrity/feature_drift.py`
reverted to `origin/main` and the tests kept,

```
$ python -m pytest tests/test_data_integrity_drift.py -q
3 failed, 5 passed        # test_main_no_drift, test_manual_ks_identical_samples_is_one,
                          # test_manual_ks_pvalue_is_monotonic_in_the_shift
```

`test_main_no_drift` failing on the unfixed source is the card's original symptom, reproduced
without CI.

Monotonicity sweep after the fix (`n=120`, shift 0 to 3.0): `1.000000, 0.999918, 0.984115,
0.673781, 0.165311, 0.001416, 0.0, 0.0, 0.0` — non-increasing throughout, `1.0` only at zero shift,
and fully disjoint samples still give `1.8e-14`, so the fix does not flatten real drift.
