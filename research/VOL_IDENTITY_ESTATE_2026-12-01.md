# Volatility-model identity audit — the whole estate

Generated 2026-12-01T06:04:53+00:00  ·  step 10 bars  ·  instrument: `fc ~ 1 + b_known·RV(t-19..t) + b_fwd·RV(t+1..t+20)`

## The instrument

H-266's label bug was caught by a joint regression, and the same test then showed the HAR-3 overlay was 94.5% today's realised vol. This applies it to every volatility model in the repo.

Two things make it trustworthy this time:

1. **Disjoint windows.** The first pass regressed on `rv20[t]` vs `rv20[t+1]`, which share 19 of 20 returns — real split, unusable standard errors. Here `b_known` loads on `rv20[t]` (fully observed) and `b_fwd` on the vol over `t+1..t+20` (fully unobserved). No shared observations.
2. **Calibration at both ends.** `trailing_rv20` scores share 1.000 (must be 1.000) and `oracle_forward_rv` scores -0.000 (must be 0.000). **Calibration PASS** — the instrument loads on both axes.

`nowcast_share = b_known / (b_known + b_fwd)`. It is invariant to the forecast's units, so a model reporting daily vol where it claims annualised cannot launder a nowcast through the scale bug.

Verdict bands: **NOWCAST** ≥ 0.85 · **MOSTLY_NOWCAST** 0.60–0.85 · **MIXED** 0.40–0.60 · **FORECAST** < 0.40 · **UNINFORMATIVE** if R² < 0.02.

## Equity panel — ^GSPC daily, 20 years

`^GSPC` · 5,029 bars · 2006-12-01 → 2026-11-30 · corr(known, fwd) = 0.648

| model | b_known | b_fwd | t(b_fwd) | nowcast share | R² | n | verdict |
|---|---|---|---|---|---|---|---|
| `trailing_rv20` | +1.0000 | +0.0000 | exact | 1.000 | 1.000 | 4989 | **NOWCAST** |
| `oracle_forward_rv` | -0.0000 | +1.0000 | exact | -0.000 | 1.000 | 4989 | **FORECAST** |
| `ewma20_fallback` | +0.8262 | +0.0518 | 3.5 | 0.941 | 0.926 | 481 | **NOWCAST** |
| `garch_fixed_series` | +0.5225 | +0.0616 | 6.5 | 0.894 | 0.925 | 498 | **NOWCAST** |
| `garch_sigma_30` | +0.4953 | +0.0977 | 8.9 | 0.835 | 0.904 | 498 | **MOSTLY_NOWCAST** |
| `garch_proxy_ema30` | +0.8655 | +0.0501 | 13.6 | 0.945 | 0.954 | 4989 | **NOWCAST** |
| `garch_mle` | +0.7075 | +0.0471 | 2.2 | 0.938 | 0.901 | 119 | **NOWCAST** |
| `incubator_garch60` | +0.5303 | +0.0585 | 5.8 | 0.901 | 0.920 | 495 | **NOWCAST** |
| `har3_rv20` | +0.9943 | +0.0028 | 1.6 | 0.997 | 0.999 | 474 | **NOWCAST** |
| `h272_hgb_level` | +0.9490 | +0.0102 | 2.1 | 0.989 | 0.995 | 106 | **NOWCAST** |
| `h266_rf_direction` | +0.7961 | +0.0646 | 2.0 | 0.925 | 0.776 | 106 | **NOWCAST** |

**8 of 9 measured models are outright nowcasts**, and the remaining 1 (`garch_sigma_30`) sits just below the 0.85 line at 0.835. Every volatility model in the estate is at least 83% trailing information. **None forecasts.**

## Crypto panel — BTCUSDT daily (replication of the GARCH family)

`BTCUSDT` · 1,000 bars · 2024-03-06 → 2026-11-30 · corr(known, fwd) = 0.192

| model | b_known | b_fwd | t(b_fwd) | nowcast share | R² | n | verdict |
|---|---|---|---|---|---|---|---|
| `trailing_rv20` | +1.0000 | +0.0000 | exact | 1.000 | 1.000 | 960 | **NOWCAST** |
| `ewma20_fallback` | +0.6706 | -0.0008 | -0.0 | 1.001 | 0.827 | 78 | **NOWCAST** |
| `garch_fixed_series` | +0.6861 | +0.0545 | 1.1 | 0.926 | 0.693 | 95 | **NOWCAST** |
| `garch_mle` | +0.3761 | +0.0118 | 0.3 | 0.970 | 0.634 | 73 | **NOWCAST** |

## Reconciliation with the published HAR result

The first HAR pass used the overlapping instrument and reported `b_same = +0.9449`, `b_next = +0.0546`. The transcription in this harness must reproduce that on the same instrument, or the harness is not measuring the published model.

| model | overlap b_same | overlap b_next | overlap share | disjoint share |
|---|---|---|---|---|
| `trailing_rv20` | +1.0000 | -0.0000 | 1.000 | 1.000 |
| `oracle_forward_rv` | -1.3167 | +1.9744 | -2.002 | -0.000 |
| `ewma20_fallback` | +0.6722 | +0.1891 | 0.780 | 0.941 |
| `garch_fixed_series` | +0.0297 | +0.5361 | 0.053 | 0.894 |
| `garch_sigma_30` | -0.1090 | +0.6780 | -0.192 | 0.835 |
| `garch_proxy_ema30` | +0.7010 | +0.1982 | 0.780 | 0.945 |
| `garch_mle` | +0.0814 | +0.6611 | 0.110 | 0.938 |
| `incubator_garch60` | +0.1702 | +0.3995 | 0.299 | 0.901 |
| `har3_rv20` | +0.9513 | +0.0454 | 0.954 | 0.997 |
| `h272_hgb_level` | +0.8849 | +0.0707 | 0.926 | 0.989 |
| `h266_rf_direction` | +0.3435 | +0.4930 | 0.411 | 0.925 |

### Why the overlapping instrument disagrees with this one

For the one-day models the two instruments point in opposite directions, and the disjoint one is right. `rv20[t+1]` shares 19 of its 20 returns with `rv20[t]`, so a regression on the overlapping pair rewards a model for describing a window that is 95% already observed. `garch_fixed_series` scores b_next = +0.54 (looks like a forecast) under the overlapping pair and 0.895 nowcast under the disjoint one. HAR, whose forecast horizon is the same 20 days, is stable across both — which is what a real result looks like.

Anyone who re-runs the original overlapping test on a one-day vol model will conclude it forecasts. It does not; it is reading a window it has already seen.

### Reading b_fwd

No model here has b_fwd = 0. The forward component is small (typically 0.01–0.10 against a b_known of 0.5–1.0) but often statistically significant, so the honest statement is "about 90–99% nowcast with a thin forward edge", not "zero forward information". The exception is the crypto EWMA row (t = −0.02): there the forward term is pure noise.

### What R² means here

R² is the share of the FORECAST's variance explained by the known/unknown split — not forecast accuracy. A high R² means the two regressors fully account for the forecast, so the share is a complete description of it. It says nothing about whether the forecast predicts anything.

## Model sources and deviations

Every model is called through its own implementation. Where a model sits inside a function body or a script that runs on import, its source text is extracted with `ast` and executed, so the code under test is the code in the repo.

| model | implementation | note |
|---|---|---|
| `trailing_rv20` | baseline (persistence) | Calibration row. Must score share 1.000. |
| `oracle_forward_rv` | calibration (clairvoyant) | Calibration row. Must score share 0.000. |
| `ewma20_fallback` | risk_management/crypto_vol_forecaster.py::_compute_vol (EWMA branch) | Live path in this environment: `arch` is not installed, so the GARCH branch of that module never runs and this EWMA is what the crypto forecaster actually returns. |
| `garch_fixed_series` | alpha_engine/quant_algorithms.py::_garch_volatility | Fixed omega/alpha/beta, no estimation. Most-deployed 'GARCH' in the scanner stack. |
| `garch_sigma_30` | alpha_engine/quant_research_strategies.py::_garch_sigma | Same fixed params over the trailing 30 log returns. |
| `garch_proxy_ema30` | feature_store/build_features.py::compute_garch_proxy | Executed from source text; module logs to a relative path on import. |
| `garch_mle` | alpha_engine/garch_volatility.py::GARCHModel | The only model that estimates GARCH parameters (L-BFGS MLE). forecast() returns daily %, not the annualised % its docstring claims. |
| `incubator_garch60` | incubator/agents/web_ai/regime_switching_garch.py::_garch_forecast | Fixed params over the last 60 returns. |
| `har3_rv20` | tools/research/vol_direction_overlay.py::har_fc | The HAR-3 forecast behind the vol overlay. Transcription verified: at step 5 on the overlapping instrument it returns n=951, b_same=+0.9425, b_next=+0.0544 against the published +0.9449/+0.0546 (the 0.002 drift is one extra day of data). |
| `h272_hgb_level` | tools/ml_vol_level_forecast.py | Real feature builder; walk-forward loop re-expressed to expose per-point forecasts, hyperparameters copied verbatim. NOTE: its own feature filter (prefix 'rv') admits `rv20_today_bps`, the unshifted series the target is built from, so today's realised vol is literally an input. |
| `h266_rf_direction` | tools/ml_vol_forecast.py | Real feature/label builder. Probability mapped to vol scale the way ml_vol_forecast_protocol.h266_provider does. |
