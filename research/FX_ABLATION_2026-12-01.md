# FX ablation — is the FOREX 1h edge a market effect or an artifact?

Generated 2026-12-01T08:36:08+00:00. Tool: `tools/research/fx_ablation.py`. Backlog items 21, 22, 23, 24, 31, 36.

## Answer first

- **Range is not the driver** in any pair: dropping it costs at most 0.0070 AUC, and range as the sole input scores 0.5027–0.5157.
- **Bid-ask bounce is not confirmed** anywhere. The mid-target test was auto-invalidated on 8/8 pairs because the mid proxy itself has positive increment autocorrelation.
- The consistent top leave-one-out driver is **hour, ret3**.
- Best fade-the-last-bar trade: **0.256 bps**/bar (USDCHF_X) gross vs a 2.3 bps spread; net positive anywhere: **False**.

## Per-pair ablation (1h horizon)

| pair | base AUC | no-range | range-only | mid-target (status) | range driver? | top LOO driver | gross fade bps | net after 2.3 | close autocorr |
|---|---|---|---|---|---|---|---|---|---|
| AUDUSD_X | 0.5241 | 0.5171 | 0.5029 | 0.7413 (INVALID) | no | range (0.007) | 0.111 | -2.189 | -0.0149 |
| EURJPY_X | 0.5313 | 0.5258 | 0.5117 | 0.7553 (INVALID) | no | hour (0.0161) | 0.107 | -2.193 | 0.0024 |
| EURUSD_X | 0.5234 | 0.5233 | 0.5031 | 0.7607 (INVALID) | no | ret3 (0.0037) | 0.163 | -2.137 | -0.0144 |
| GBPUSD_X | 0.5114 | 0.5109 | 0.5036 | 0.754 (INVALID) | no | ret20 (0.0088) | 0.202 | -2.098 | -0.0169 |
| NZDUSD_X | 0.5151 | 0.5145 | 0.5027 | 0.7619 (INVALID) | no | vol10 (0.0061) | 0.109 | -2.191 | -0.0138 |
| USDCAD_X | 0.532 | 0.5296 | 0.5054 | 0.7599 (INVALID) | no | ret3 (0.0088) | 0.158 | -2.142 | -0.031 |
| USDCHF_X | 0.5542 | 0.5522 | 0.5122 | 0.7766 (INVALID) | no | hour (0.0284) | 0.256 | -2.044 | -0.0218 |
| USDJPY_X | 0.5227 | 0.5223 | 0.5157 | 0.7552 (INVALID) | no | hour (0.0089) | 0.134 | -2.166 | 0.0031 |

## Retracted: the mid-target variant

The original plan used `(high+low)/2` as a bounce-free mid. That is invalid:

| series | lag-1 autocorr of log-diff | std of log-diff (bps) |
|---|---|---|
| `(high+low)/2` | +0.2501 | 8.11 |
| `close` | -0.0218 | 9.97 |

Averaging a bar's extremes smooths the path, and a smoothed random walk has positively autocorrelated increments by construction. The model scored on mid returns was therefore reading manufactured momentum and posted an implausibly uniform AUC (~0.75) across all eight independent pairs — the uniformity is the tell. The number is retained with `status: INVALID_SMOOTHING` so the error stays auditable, and excluded from every verdict.

## What this does and does not establish

**Established:** the strongest cell in the 578-cell matrix is not explained by the bar range, and not by bid-ask bounce as measured by close-price autocorrelation (-0.02, fade hit-rate 0.5006). Both of the cheap artifact explanations are ruled out. No FX pair is net-positive after a 2.3 bps round trip.

**Not established:** why the cell scores 0.55 at all. The leave-one-out table names the strongest single contributor per pair but does not prove the effect is causal or tradable; a feature that helps a tree model can still be untradeable at any holding period. The next test is the direct one: a single-feature rule from the top driver, priced with costs, without a model.

## Limits

The cache carries no bid/ask quotes, so bounce can only be tested by proxy and by its consequences. No cost is applied in this file; `edge_economics.py` owns profitability, and no AUC here is a profit claim.
