# The pip wheel cache costs more than it saves on small installs — measured, then reverted

**Date:** 2026-12-10

I added wheel caches to 60 workflows across four batches (#1982, #2011, #2012, #2014) on the assumption that caching pip
always helps. Then I measured it. It does not, below a threshold.

## Measurement

Install-step durations from real runs (step timings via the API), 21 of the workflows touched:

| install seconds | workflows |
|---|---|
| 19 | `alpha-quant-stack`, `bond-agent` |
| 17 | `anti-overfit-gate`, `breakout-arena` |
| 15 | `eq-forward-tracker` |
| 14 | `daily-prices-yf-refresh` |
| 13 | `darwin-evolution`, `equities-agent`, `forex-agent` |
| 12 | `commodities-agent`, `etf-agent` |
| 11 | `crypto-intraday-sim`, `conviction-picks` |
| 10 | `ab_analysis` |
| 9 | `copytrader-tracker` |
| 7 | `dynamic-universe` |
| 5 | `cross-db-audit` |
| 4 | `feed-health` |
| 3 | `audit-hourly-update` |
| 1 | `coinglass-scanner`, `daily-feed-summary` |

Cache overhead, measured on the same runs: `Cache pip wheels` restore **3s**, `Post Cache pip wheels` save **2–3s**. So ~5–6s per run.

Before/after on the two workflows where both states exist:

| workflow | install before | install after | cache overhead | net |
|---|---|---|---|---|
| `obi-snapshot` | 7s | 4s | 3s + 3s | **−3s (worse)** |
| `dashboard-pick-trader` | 9s | 8s | 3s + 2s | **−4s (worse)** |

(Their total run times also grew slightly, though that is noisy.)

## What that means

Expected saving is bounded by the install duration, and the overhead is roughly constant at ~5–6s. So:

- install ≳ 15s → the cache wins (5–13s net per run);
- install ~10–14s → roughly break-even, worth keeping but not worth batching blindly;
- install ≤ 9s → **the cache loses**, and it adds two steps and a cache object for a negative return.

`pip install requests numpy` in 4 seconds was never going to be improved by a wheel cache.

## What this commit does

Removes the cache block from the five workflows whose install is ≤5s: `coinglass-scanner` (1s), `daily-feed-summary` (1s),
`audit-hourly-update` (3s), `feed-health` (4s), `cross-db-audit` (5s). YAML re-parsed, one job each, block removed exactly once per file.

## What it changes about the remaining rollout

Issue #1984 targets "176 workflows with uncached pip installs". **That target is wrong**, and I set it. The right target is the subset
whose install is long enough for the cache to pay — by this data, roughly ≥12s, which is a much smaller number. Remaining batches should
measure first and add second, not the other way round.

No gate was weakened and no workflow logic changed; only the cache steps were removed.
