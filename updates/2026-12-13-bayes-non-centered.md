# 2026-12-13 — Hierarchical Bayes: non-centered parameterization kills the funnel divergences

Fixes #2229.

## What was broken

`fit_hierarchical_model` built a *centered* hierarchy:

    mu_global  ~ Normal(0, 1)
    tau_global ~ HalfCauchy(0.5)
    mu_asset   ~ Normal(mu_global, tau_global)     # shape = n_assets

That is the textbook funnel: when `tau_global` sits near zero the conditional
scale of every `mu_asset` collapses with it, while the prior still permits a
large tau. NUTS cannot find a step size that serves both regions, so it reports
divergences it cannot tune away.

The nightly had already been carrying the tuning knob to its limit —
`chains=4` and `target_accept=0.99` — and still failed:

| strategy | divergences (centered) |
|---|---|
| battleground_vwap_1h_mut | 31 |
| (three further strategies) | > 0 |
| **total** | **4 of 6 strategies divergent** |

## What changed

`alpha_engine/validation/hierarchical_sharpe.py`:

1. **Non-centered hierarchy.** Sample `z_asset ~ Normal(0,1)` and reconstruct
   `mu_asset = Deterministic(mu_global + tau_global * z_asset)`. The prior is
   unchanged — `mu_asset` is still `Normal(mu_global, tau_global)` a priori — so
   the published posterior means mean exactly what they meant before. Only the
   geometry the sampler walks changes.
2. **Likelihood sigma floor** (`SIGMA_OBS_FLOOR = 1e-6`). An asset whose returns
   have zero variance previously handed the likelihood `sigma=0`, which makes the
   fit invalid rather than merely divergent.
3. **Provenance in the artifact**: the diagnostics dict now carries
   `parameterization: "non-centered"`, so a centered run and a non-centered run
   are never compared convergence-for-convergence by accident.

## Verification — from the real sampler, not from the diff

Dispatched the production workflow against the fix branch
(`hierarchical-bayes.yml`, run [49168683400](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/49168683400),
Python 3.11 + PyMC, 4 chains):

```
luxalgo_confluence          div=0 rhat=1.00243 ess=3556
st_fear_greed_contrarian    div=0 rhat=1.00171 ess=1445
claude_ml_moderate_mut      div=0 rhat=1.00318 ess=2933
Crypto                      div=0 rhat=1.00718 ess=1775
battleground_ml_relaxed_mut div=0 rhat=1.00090 ess=6728
battleground_vwap_1h_mut    div=0 rhat=1.00106 ess=6561
Strategies with a converged fitted model: 6/6
Converged posterior tables published: 6/6
```

Total divergences 0, worst R-hat 1.0072 (< 1.01), worst ESS 1,445.

## What this does and does not mean

It means the *sampler* now produces trustworthy posteriors for all six
strategies. It does **not** mean those strategies have edge: a converged
posterior of a negative Sharpe is still a negative Sharpe, and the money-ready
verdict for the class remains unchanged by this fix.
