# The pure-Python KS fallback inverted: identical samples scored p = 0.0

## What was broken

`tools/data_integrity/feature_drift.py` prefers `scipy.stats.ks_2samp` and falls back to a
hand-rolled `_manual_ks_pvalue` when scipy is absent. The fallback evaluated the alternating
Smirnov series

$$Q_{KS}(\lambda) = 2\sum_{k\ge1}(-1)^{k-1}e^{-2\lambda^2k^2}$$

at every $\lambda$. Each term is $\approx 2$ while $\lambda$ is small, so the sum cancels to
zero: $Q(0)$ came out as $0.0$ where it must be $1.0$. The verdict was inverted — **identical
distributions reported certain drift**, which is the one input where no drift is possible.

Measured on a box without scipy:

| input | fallback `p` before | after |
|---|---|---|
| identical samples | `0.0` | `1.0` |
| 1e-4 shift | `0.976` | `> 0.999` |
| complete separation | `0.011` | `< 0.05` (monotone below both) |

Consequence: `tests/test_data_integrity_drift.py::test_main_no_drift` failed (`assert 2 == 0`)
with `confidence/risk_reward/pnl_pct ks_p=0.0000 DRIFT` on any machine without scipy, while CI
(which installs scipy) stayed green. That is why the failure looked environment-dependent.

## Fix

`_kolmogorov_q(lam)` splits the evaluation at $\lambda = 1$:

- $\lambda < 1$: the Jacobi-theta form
  $Q = 1 - \frac{\sqrt{2\pi}}{\lambda}\sum_{k\ge1}e^{-(2k-1)^2\pi^2/(8\lambda^2)}$,
  whose terms vanish like $e^{-\pi^2/(8\lambda^2)}$ and which tends to $1$ as $\lambda\to0$.
- $\lambda \ge 1$: the alternating series above, where the terms decay fast enough to be stable.
- $\lambda \le 0$: returns $1.0$ exactly (identical samples, $D = 0$).

Both branches give $Q(1) = 0.2700$; the function stays monotone across the switch.

## Verification

`python -m pytest tests/test_data_integrity_drift.py -q` → **9 passed**. Proven red by reverting
only `feature_drift.py`: **3 failed, 6 passed**, naming the identical-samples case, the
separation ordering, and the missing `_kolmogorov_q`. No other file touched; scipy's path is
unchanged, so CI results do not move.
