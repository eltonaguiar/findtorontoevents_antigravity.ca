# A second leak, the first real forward test, and a stale-bundle guard

**Date:** 2026-12-01

## 1. `ml_composite_score` is a forward outcome by construction

Tracing the FOREX per-class AUC of 0.758 led to `alpha_engine/elite_scorer.py` Method C, which builds
`ml_composite_score` with this comment in the source:

```
# ── 1. Forward WR (40% weight, 0-40 points) — DOMINANT FACTOR ──
fwr = _get_strategy_forward_wr(pick, strategy_perf)
```

Forty percent of the column is the strategy's forward win rate. It is therefore a forward outcome, and
it was unmasked (index 2). It scored single-feature AUC 0.735 within FOREX and 0.933 within COMMODITY.

**Fixed:** index 2 added to `_LEAKAGE_FEATURE_INDICES`, which is now `(2, 5, 6, 7, 19, 30)`. Test
`test_composite_score_is_masked` added.

**Effect on the baseline** (`research/GATEKEEPER_CV_VERIFICATION_2026-12-01.md`, re-run):

| | before index 2 | after |
|---|---|---|
| pooled 5-fold AUC | 0.678 | **0.671** (CI 0.654-0.688) |
| logistic regression | 0.679 | **0.661** |
| time-ordered 70/30 | 0.620 | **0.594** |

This also corrects an earlier claim of mine: I had said a logistic regression matched the gradient-
boosted model, which implied the GBM added nothing. With the contaminated column masked the GBM is
ahead again (0.671 vs 0.661), so the tie was an artefact of the leak rather than evidence about the
model class.

**FOREX trace, resolved:** 0.736 shuffled versus 0.594 time-ordered on 204 picks. It is overfitting plus
leakage, not a real edge. With the leak masked the class is not trustworthy either way, and 204 rows is
too few to distinguish the two explanations.

## 2. The first genuine forward test — and it is a null

`tools/research/quick_forward_test.py`. A seal record is written with a sha256 over
`{seal_ts, horizon_min, instruments[]}`, where each instrument records its last 1-minute close, a
5-minute momentum sign, and a hashed coinflip control derived from `sha256(symbol + seal_ts)`. The
resolver reads only the seal record and re-fetches prices after the horizon, so it cannot see anything
the sealer did not.

Two rounds on 2026-12-01 (03:39Z and 03:42Z), 17 instruments open at the time (8 crypto, 5 FX, 4
futures), 4-minute horizon, 13 instruments resolvable per round:

| round | momentum | coinflip | n |
|---|---|---|---|
| 1 | 53.8% | 46.2% | 13 |
| 2 | 46.2% | 61.5% | 13 |
| **both** | **50.0%** | **50.0%** | **26** |

Binomial p against 50% = 1.0. A perfect null, which is what the daily work predicted and what a
13-observation correlated sample can only ever show.

This is the first result in this folder whose outcome did not exist when the prediction was written.

## 3. Stale-bundle guard (found by code review)

`dropped_feature_indices` was written into every bundle and **never read**. Scoring always extracts
features with the current global mask, so a bundle trained under a different mask is silently fed zeros
where it learned real values. Adding indices 2 and 7 made both on-disk bundles stale in exactly that
way.

**Fixed:** `score_active_picks_ab` now compares each bundle's recorded mask against the current one and
prints a loud warning on mismatch. The fix is a retrain, not a scoring-time workaround.

**Worse than that, discovered while verifying:** both on-disk bundles cannot be unpickled in this
environment at all (`ModuleNotFoundError: sklearn.ensemble._gb_losses` under sklearn 1.9.1), so the
A/B scoring path is already broken here and the warning is preventive for the next retrain.

## Verification

- `py_compile` clean on `ml_gatekeeper/gatekeeper.py` and both new scripts.
- `pytest tests/test_gatekeeper_leakage_list.py` — **8 passed**.
- `verify_gatekeeper_cv.py` re-run: 0.671 / 0.661 / 0.594 as above.
- Forward test: two seals, two resolutions, both exit 0; `--status` shows both RESOLVED.
- COMS multi-retrain tested: five durable messages coexist on one logical topic, none overwritten.

## Not done

- The retrain itself. It writes a production bundle and that is a deployment decision.
- COMMODITY / BOND / FUTURES gates are still registered. Measured cost of retiring them: 91 picks,
  2.60% of flow, base win rates 20.0% / 43.2% / 50.0%.
