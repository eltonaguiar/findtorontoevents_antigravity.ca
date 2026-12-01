# FX 1h edge: the bid-ask-bounce explanation is wrong, and my earlier claim was too

**Date:** 2026-12-01
**Tool:** `tools/research/fx_ablation.py` (new)
**Output:** `research/FX_ABLATION_2026-12-01.{json,md}`
**Backlog items closed:** 21, 22, 23, 24, 27, 31, 36 (FOREX)

## What was believed before this run

The 578-cell predictability matrix left FOREX as its strongest class, with
USDCHF 1h/1h at AUC 0.5542 and a Bonferroni p around 5e-17. `edge_economics.py`
then showed that cell earns nothing: the reversal it implies grosses +0.256 bps
per bar against a 2.3 bps round trip.

To explain "statistically real, economically dead", two things were written down
earlier in the day, and **both were wrong**:

1. The `edge_economics.py` docstring claimed the cell was "driven almost
   entirely by one feature — the bar's high-low range scores 0.5566 on its own".
2. The plan for this ablation assumed a **bid-ask bounce**: FX closes alternate
   bid/ask, so consecutive closes mean-revert mechanically, and a model can
   "predict" the bounce without being able to trade it.

## What the measurements say

### Claim 1 — range is the driver. Refuted.

| measurement | USDCHF | verdict |
|---|---|---|
| full model AUC | 0.5542 | reproduces the matrix exactly |
| model with `range` removed | 0.5522 | costs 0.0020 — nothing |
| `range` as the *only* input | 0.5122 | far from 0.5542 |
| `range` as a univariate score | 0.5229 | far from 0.5542 |

Across all eight pairs, removing `range` costs at most 0.0070 AUC and range as
the sole input never exceeds 0.5157. The 0.5566 figure in the old docstring
could not be reproduced by any of the four ways of measuring it. It was wrong,
and `edge_economics.py` now carries a correction block that states this and
points at this file.

### Claim 2 — bid-ask bounce explains the cell. Refuted.

Bounce makes two predictions, and neither holds:

| prediction if bounce were the mechanism | measured |
|---|---|
| close-to-close returns strongly negatively autocorrelated | **−0.0218** (mild) |
| fading the last bar is profitable gross | **+0.256 bps**, hit rate **0.5006** |
| mean absolute 1h move (the thing you'd need to beat) | 6.58 bps |

A hit rate of 0.5006 is a coin flip. If bounce drove a 5.5-point AUC lift, the
fade trade would be the profitable version of it — it is barely distinguishable
from zero and 9× too small to pay the spread.

### What the driver actually is: hour of day

Leave-one-out attribution names `hour` as the top contributor for USDCHF
(**Δ0.0284 AUC**, the largest single contribution in the whole set) and for
3 of 8 pairs. So the next test was the direct one, with no model at all: estimate
each hour's mean forward return on the first 55% of bars, then trade that sign in
the last 45%.

| pair | gross bps/trade | t | net after 2.3 bps |
|---|---|---|---|
| EURJPY_X | 0.487 | **5.15** | −1.81 |
| USDCHF_X | 0.450 | **4.32** | −1.85 |
| EURUSD_X | 0.308 | 3.68 | −1.99 |
| USDJPY_X | 0.295 | 2.70 | −2.01 |
| AUDUSD_X | 0.239 | 1.97 | −2.06 |
| USDCAD_X | 0.154 | 2.35 | −2.15 |
| NZDUSD_X | 0.151 | 1.22 | −2.15 |
| GBPUSD_X | 0.036 | 0.39 | −2.26 |

Holding longer amortises the spread, so horizons 1–24 were also tested. The best
combination anywhere is **USDCHF at a 4-hour hold: 1.01 bps gross, t = 4.91** —
still below the 2.3 bps round trip (−1.29 net). Every pair at every horizon nets
negative. The largest gross in the entire grid is 2.09 bps (NZDUSD, 24h), which
nets −0.21.

## The retraction

A `mid_target` variant was built to test bounce directly: keep the features, but
measure the forward return from `(high+low)/2` instead of the last price. It
returned AUC **0.74–0.78 on all eight pairs**, which is not a market effect but a
construction artifact, and the uniformity across eight independent currencies was
the tell.

Measured cause:

| series | lag-1 autocorr of log-diff | std of log-diff |
|---|---|---|
| `(high+low)/2` | **+0.2501** | 8.11 bps |
| `close` | −0.0218 | 9.97 bps |

Averaging a bar's two extremes smooths the price path, and a smoothed random walk
has positively autocorrelated increments by construction. The model was reading
+0.25 of manufactured momentum. The variant is now auto-invalidated by
`mid_diagnosis()` whenever |lag-1 autocorr| ≥ 0.10, reported as
`status: INVALID_SMOOTHING`, and excluded from every verdict. It is kept in the
output so the mistake stays auditable rather than being quietly deleted.

## Conclusion

The FOREX signal is **real but thin**: a session-of-day effect that is
statistically unambiguous (t up to 5.15 out of sample) and economically dead at
every horizon tested (best case 1.01 bps against a 2.3 bps spread). This is a
different, and more useful, finding than "it's an artifact" — an artifact would
be unfixable, whereas a 1 bps signal is a venue problem. It would need sub-1 bps
effective spread, i.e. prime-brokerage execution, to be worth anything, and even
then the margin is thinner than the model's own uncertainty.

## How it was verified

- `python3 tools/research/fx_ablation.py` → 8 pairs, 25.7 s, exit 0.
- The full-model AUC reproduces the matrix cell exactly (USDCHF 0.5542 = 0.5542),
  which is the harness's self-check: if the geometry drifted, that number would
  move.
- The mid-proxy invalidation is derived from measured autocorrelation, not
  asserted; the numbers above come from the same data the harness loads.
- Existing gate: `python3 -m pytest tests/test_edge_economics.py` (5 tests) still
  covers the cost harness this depends on.

## Not done / open

- No true bid/ask quotes exist in the cache, so bounce is tested by proxy and by
  its consequences only (backlog #31/#32 remain partially open).
- Backlog #34 (a second data source for the same pair) is the remaining decisive
  artifact test and has not been run.
- No cross-validation of the session effect against a different year; the cache
  covers 2024-02 to 2026-12 only.
